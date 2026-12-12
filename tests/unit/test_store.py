import io
import json
import os
import sqlite3
import tempfile
import unittest
from contextlib import redirect_stdout
from decimal import Decimal
from pathlib import Path
from unittest import mock

from rubberlab import cli
from rubberlab.domain.errors import RubberlabError
from rubberlab.reference import REFERENCE_FORMULATION_ID
from rubberlab.store import sqlite_store


class TestSqliteStore(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self._tmp.cleanup)
        self.db = Path(self._tmp.name) / "test.db"

    def test_migration_applied_once_only(self):
        first = sqlite_store.init_db(self.db)
        self.assertEqual(
            first["applied_migrations"],
            [
                "0001_init.sql",
                "0002_history_guards.sql",
                "0003_integrity_guards.sql",
                "0004_registry_guards.sql",
                "0005_document_link_guards.sql",
            ],
        )

        second = sqlite_store.init_db(self.db)
        self.assertEqual(second["applied_migrations"], [])

        con = sqlite3.connect(str(self.db))
        try:
            rows = con.execute("SELECT filename FROM schema_migration").fetchall()
        finally:
            con.close()
        self.assertEqual(
            [r[0] for r in rows],
            [
                "0001_init.sql",
                "0002_history_guards.sql",
                "0003_integrity_guards.sql",
                "0004_registry_guards.sql",
                "0005_document_link_guards.sql",
            ],
        )

    def test_turn1_db_upgrade_requires_init_db_and_preserves_data(self):
        # Simulate a turn-1 database with only 0001_init.sql applied and reference imported.
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as mig_tmp:
            mig_dir = Path(mig_tmp)
            src_0001 = sqlite_store.default_migrations_dir() / "0001_init.sql"
            (mig_dir / "0001_init.sql").write_text(
                src_0001.read_text(encoding="utf-8"), encoding="utf-8"
            )
            sqlite_store.init_db(self.db, migrations_dir=mig_dir)
            con = sqlite3.connect(str(self.db))
            try:
                con.execute("PRAGMA foreign_keys = ON")
                con.execute(
                    "INSERT INTO formulation (formulation_id, schema_version, created_at) "
                    "VALUES ('RL-EPDM-SBR-001', 'rubberlab.formulation/1.0', '2026-12-11T16:00:00+02:00')"
                )
                con.execute(
                    "INSERT INTO formulation_revision (formulation_id, revision, status, basis_type, "
                    "rubber_mass_kg, binder_mass_kg, total_mass_kg, binder_loading_phr, reason, created_at) "
                    "VALUES ('RL-EPDM-SBR-001', 1, 'UNVALIDATED', 'RUBBER_MASS', '100', '10', '110', '10', "
                    "'reference', '2026-12-11T16:00:00+02:00')"
                )
                rev_id = con.execute("SELECT revision_id FROM formulation_revision").fetchone()[0]
                for pos, (fam, mass) in enumerate(
                    [("EPDM", "65"), ("SBR", "20"), ("RECYCLED_RUBBER", "15"), ("PU_BINDER", "10")],
                    start=1,
                ):
                    con.execute(
                        "INSERT INTO formulation_ingredient (revision_id, position, family, grade_id, lot_id, mass_kg) "
                        "VALUES (?, ?, ?, NULL, NULL, ?)",
                        (rev_id, pos, fam, mass),
                    )
                con.execute(
                    "INSERT INTO audit_event (event_type, formulation_id, revision, at, reason) "
                    "VALUES ('IMPORT_REFERENCE', 'RL-EPDM-SBR-001', 1, '2026-12-11T16:00:00+02:00', 'reference')"
                )
                con.commit()
            finally:
                con.close()

        # Before upgrading with init-db, show must fail with DB_NOT_INITIALIZED.
        with self.assertRaises(RubberlabError) as ctx:
            sqlite_store.show_formulation(self.db, REFERENCE_FORMULATION_ID)
        self.assertEqual(ctx.exception.code, "DB_NOT_INITIALIZED")

        # Running init-db applies only 0002_history_guards.sql and preserves revision 1.
        upgraded = sqlite_store.init_db(self.db)
        self.assertEqual(
            upgraded["applied_migrations"],
            [
                "0002_history_guards.sql",
                "0003_integrity_guards.sql",
                "0004_registry_guards.sql",
                "0005_document_link_guards.sql",
            ],
        )
        rec = sqlite_store.show_formulation(self.db, REFERENCE_FORMULATION_ID)["formulation"]
        self.assertEqual(rec["revision"], 1)
        self.assertEqual(rec["calculated"]["total_mass_kg"], Decimal("110"))
        self.assertEqual(
            {i["family"]: i["mass_kg"] for i in rec["ingredients"]},
            {
                "EPDM": Decimal("65"),
                "SBR": Decimal("20"),
                "RECYCLED_RUBBER": Decimal("15"),
                "PU_BINDER": Decimal("10"),
            },
        )

    def test_failed_revise_leaves_no_partial_rows(self):
        sqlite_store.init_db(self.db)
        sqlite_store.import_reference(self.db)

        con = sqlite3.connect(str(self.db))
        try:
            rev_before = con.execute("SELECT COUNT(*) FROM formulation_revision").fetchone()[0]
            ing_before = con.execute("SELECT COUNT(*) FROM formulation_ingredient").fetchone()[0]
            aud_before = con.execute("SELECT COUNT(*) FROM audit_event").fetchone()[0]
        finally:
            con.close()

        with self.assertRaises(RubberlabError) as ctx:
            sqlite_store.revise_formulation(
                db_path=self.db,
                formulation_id=REFERENCE_FORMULATION_ID,
                set_specs=["PU_BINDER=12kg"],
                grade_specs=["EPDM=G-DOES-NOT-EXIST"],
                lot_specs=[],
                reason="should rollback completely",
            )
        self.assertEqual(ctx.exception.code, "UNKNOWN_GRADE")

        con = sqlite3.connect(str(self.db))
        try:
            rev_after = con.execute("SELECT COUNT(*) FROM formulation_revision").fetchone()[0]
            ing_after = con.execute("SELECT COUNT(*) FROM formulation_ingredient").fetchone()[0]
            aud_after = con.execute("SELECT COUNT(*) FROM audit_event").fetchone()[0]
        finally:
            con.close()

        self.assertEqual(rev_after, rev_before)
        self.assertEqual(ing_after, ing_before)
        self.assertEqual(aud_after, aud_before)

    def test_missing_required_flag_returns_json_exit_2(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = cli.main(["show", "--db", str(self.db)])
        self.assertEqual(rc, 2)
        body = json.loads(buf.getvalue())
        self.assertIs(body["ok"], False)
        self.assertEqual(body["error"]["code"], "INVALID_ARGUMENTS")

    def test_no_binder_formulation_has_null_binder_phr(self):
        sqlite_store.init_db(self.db)
        sqlite_store.create_formulation(
            self.db,
            {
                "formulation_id": "T-NOBINDER",
                "basis": {"type": "RUBBER_MASS"},
                "ingredients": [{"family": "EPDM", "amount": "100", "unit": "kg"}],
            },
        )
        rec = sqlite_store.show_formulation(self.db, "T-NOBINDER")["formulation"]
        self.assertIsNone(rec["basis"]["binder_loading_phr"])
        self.assertIsNone(rec["calculated"]["binder_phr"])
        self.assertEqual(rec["calculated"]["binder_mass_kg"], Decimal("0"))

    def test_grade_defaults_and_property_value_constraints(self):
        sqlite_store.init_db(self.db)
        doc_file = Path(self._tmp.name) / "tds.txt"
        doc_file.write_text("placeholder", encoding="utf-8")
        sqlite_store.add_document(
            self.db, "D1", "TDS", "TestSup", "Title", "1", doc_file
        )
        sqlite_store.add_grade(self.db, "G1", "EPDM", "TestSup", "CODE1", "D1")

        con = sqlite3.connect(str(self.db))
        try:
            row = con.execute(
                "SELECT approval_status, data_quality FROM material_grade WHERE grade_id = 'G1'"
            ).fetchone()
            self.assertEqual(row, ("QUARANTINED", "UNKNOWN"))
            con.execute("PRAGMA foreign_keys = ON")
            with self.assertRaises(sqlite3.IntegrityError):
                con.execute(
                    """
                    INSERT INTO material_property_value
                    (property_value_id, grade_id, property_name, value_text, unit, source_type, source_document_id, created_at)
                    VALUES ('P1', 'G1', 'density', '1.2', 'g/cm3', 'INVALID_SRC', 'D1', '2026-12-11T00:00:00+02:00')
                    """
                )
        finally:
            con.close()

    def test_unexpected_exception_gives_exit_3_internal_error_json(self):
        buf = io.StringIO()
        with mock.patch.object(
            sqlite_store, "list_audit_events", side_effect=RuntimeError("boom")
        ):
            with redirect_stdout(buf):
                rc = cli.main(["audit", "--db", str(self.db)])
        self.assertEqual(rc, 3)
        body = json.loads(buf.getvalue())
        self.assertIs(body["ok"], False)
        self.assertEqual(body["error"]["code"], "INTERNAL_ERROR")
        self.assertIn("RuntimeError", body["error"]["message"])
        self.assertIn("boom", body["error"]["message"])

    def test_duplicate_key_two_levels_deep_and_recursion_error_json(self):
        sqlite_store.init_db(self.db)
        dup_file = Path(self._tmp.name) / "dup.json"
        dup_file.write_text(
            '{"formulation_id":"T-DUP","basis":{"type":"RUBBER_MASS"},'
            '"ingredients":[{"family":"EPDM","amount":"100","amount":"50","unit":"kg"}]}',
            encoding="utf-8",
        )
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = cli.main(["create", "--db", str(self.db), "--file", str(dup_file)])
        self.assertEqual(rc, 2)
        body = json.loads(buf.getvalue())
        self.assertEqual(body["error"]["code"], "DUPLICATE_KEY")

        deep_file = Path(self._tmp.name) / "deep.json"
        deep_file.write_text("{" * 10 + "}" * 10, encoding="utf-8")
        buf2 = io.StringIO()
        with mock.patch("rubberlab.cli.json.loads", side_effect=RecursionError("max depth")):
            with redirect_stdout(buf2):
                rc2 = cli.main(["create", "--db", str(self.db), "--file", str(deep_file)])
        self.assertEqual(rc2, 2)
        body2 = json.loads(buf2.getvalue())
        self.assertEqual(body2["error"]["code"], "INVALID_JSON")

    def test_show_and_validate_reads_run_in_one_transaction(self):
        sqlite_store.init_db(self.db)
        sqlite_store.import_reference(self.db)

        real_connect = sqlite3.connect

        def run_and_observe(fn, *args):
            select_in_tx: list[tuple[str, bool]] = []
            begin_statements: list[str] = []

            class ObservingConnection(sqlite3.Connection):
                def execute(self, sql, *params):
                    upper = sql.strip().upper()
                    if upper.startswith("BEGIN"):
                        begin_statements.append(upper)
                    if upper.startswith("SELECT") and "SCHEMA_MIGRATION" not in upper and "SQLITE_MASTER" not in upper:
                        select_in_tx.append((upper, bool(self.in_transaction)))
                    return super().execute(sql, *params)

            def patched_connect(*c_args, **c_kwargs):
                c_kwargs["factory"] = ObservingConnection
                return real_connect(*c_args, **c_kwargs)

            with mock.patch.object(sqlite_store.sqlite3, "connect", side_effect=patched_connect):
                fn(*args)
            return begin_statements, select_in_tx

        for label, fn in (
            ("show", sqlite_store.show_formulation),
            ("validate", sqlite_store.validate_formulation),
        ):
            with self.subTest(cmd=label):
                begins, selects = run_and_observe(fn, self.db, REFERENCE_FORMULATION_ID)
                self.assertEqual(begins, ["BEGIN"])
                self.assertGreaterEqual(len(selects), 4)
                self.assertTrue(
                    all(in_tx for _sql, in_tx in selects),
                    f"{label} executed SELECT outside a transaction: {selects}",
                )

    def test_json_number_beyond_decimal_returns_invalid_amount(self):
        sqlite_store.init_db(self.db)
        big_file = Path(self._tmp.name) / "big.json"
        big_file.write_text(
            '{"formulation_id":"T-BIG","basis":{"type":"RUBBER_MASS"},'
            '"ingredients":[{"family":"EPDM","amount":1e1000000000000000000,"unit":"kg"}]}',
            encoding="utf-8",
        )
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = cli.main(["create", "--db", str(self.db), "--file", str(big_file)])
        self.assertEqual(rc, 2)
        body = json.loads(buf.getvalue())
        self.assertIs(body["ok"], False)
        self.assertEqual(body["error"]["code"], "INVALID_AMOUNT")

    def test_registry_tables_refuse_update_and_delete(self):
        sqlite_store.init_db(self.db)
        doc_file = Path(self._tmp.name) / "tds.pdf"
        doc_file.write_bytes(b"test tds")
        sqlite_store.add_document(self.db, "D1", "TDS", "SupA", "Sheet 1", "A", doc_file)
        sqlite_store.add_grade(self.db, "G1", "EPDM", "SupA", "X1", "D1")
        sqlite_store.add_lot(self.db, "L1", "G1", "LOT-1")

        attacks = [
            "UPDATE supplier SET name = 'Other'",
            "DELETE FROM supplier",
            "UPDATE supplier_document SET title = 'Changed'",
            "DELETE FROM supplier_document",
            "UPDATE material_grade SET family = 'SBR'",
            "DELETE FROM material_grade",
            "UPDATE material_lot SET supplier_lot = 'LOT-2'",
            "DELETE FROM material_lot",
        ]
        con = sqlite3.connect(str(self.db))
        try:
            for sql in attacks:
                with self.subTest(sql=sql):
                    with self.assertRaises(sqlite3.DatabaseError):
                        con.execute(sql)
                    con.rollback()
        finally:
            con.close()

    def test_duplicate_grade_and_duplicate_lot_rejected(self):
        sqlite_store.init_db(self.db)
        doc_file = Path(self._tmp.name) / "tds.pdf"
        doc_file.write_bytes(b"test tds")
        sqlite_store.add_document(self.db, "D1", "TDS", "SupA", "Sheet 1", "A", doc_file)
        sqlite_store.add_grade(self.db, "G1", "EPDM", "SupA", "X1", "D1")
        sqlite_store.add_lot(self.db, "L1", "G1", "LOT-1")

        with self.assertRaises(RubberlabError) as ctx_g:
            sqlite_store.add_grade(self.db, "G2", "SBR", "SupA", "X1", "D1")
        self.assertEqual(ctx_g.exception.code, "DUPLICATE_GRADE")

        with self.assertRaises(RubberlabError) as ctx_l:
            sqlite_store.add_lot(self.db, "L2", "G1", "LOT-1")
        self.assertEqual(ctx_l.exception.code, "DUPLICATE_LOT")

    def test_document_blank_title_rejected_and_relative_path_stored_absolute(self):
        sqlite_store.init_db(self.db)
        doc_file = Path(self._tmp.name) / "rel.pdf"
        doc_file.write_bytes(b"relative doc")

        with self.assertRaises(RubberlabError) as ctx:
            sqlite_store.add_document(self.db, "D-BAD", "TDS", "SupA", "   ", "A", doc_file)
        self.assertEqual(ctx.exception.code, "INVALID_ID")

        old_cwd = Path.cwd()
        try:
            os.chdir(self._tmp.name)
            sqlite_store.add_document(
                self.db, "D-REL", "TDS", "SupA", "Valid Title", "Rev 1", Path("rel.pdf")
            )
        finally:
            os.chdir(old_cwd)

        con = sqlite3.connect(str(self.db))
        try:
            stored = con.execute(
                "SELECT file_path FROM supplier_document WHERE document_id = 'D-REL'"
            ).fetchone()[0]
        finally:
            con.close()
        self.assertTrue(os.path.isabs(stored), f"Expected absolute path, got {stored!r}")
        self.assertTrue(os.path.samefile(stored, doc_file))

    def test_plain_sql_grade_with_wrong_tds_link_raises(self):
        sqlite_store.init_db(self.db)
        sds_file = Path(self._tmp.name) / "sds.pdf"
        sds_file.write_bytes(b"sds sheet")
        sqlite_store.add_document(self.db, "S1", "SDS", "SupA", "Safety Sheet", "A", sds_file)

        con = sqlite3.connect(str(self.db))
        try:
            sup_id = con.execute("SELECT supplier_id FROM supplier WHERE name = 'SupA'").fetchone()[0]
            with self.assertRaises(sqlite3.DatabaseError):
                con.execute(
                    "INSERT INTO material_grade "
                    "(grade_id, family, supplier_id, grade_code, tds_document_id, created_at) "
                    "VALUES ('G-BAD', 'EPDM', ?, 'X1', 'S1', '2026-12-12T12:00:00+02:00')",
                    (sup_id,),
                )
            con.rollback()
        finally:
            con.close()

    def test_sds_and_coa_links_stored_and_provenance_enforced(self):
        sqlite_store.init_db(self.db)
        f = Path(self._tmp.name) / "doc.pdf"
        f.write_bytes(b"doc bytes")
        sqlite_store.add_document(self.db, "T-A", "TDS", "SupA", "TDS A", "1", f)
        sqlite_store.add_document(self.db, "S-A", "SDS", "SupA", "SDS A", "1", f)
        sqlite_store.add_document(self.db, "C-A", "COA", "SupA", "COA A", "1", f)
        sqlite_store.add_document(self.db, "C-B", "COA", "SupB", "COA B", "1", f)

        sqlite_store.add_grade(self.db, "G1", "EPDM", "SupA", "X1", "T-A", sds_doc_id="S-A")
        sqlite_store.add_lot(self.db, "L1", "G1", "LOT-1", coa_doc_id="C-A")

        con = sqlite3.connect(str(self.db))
        try:
            g_sds = con.execute(
                "SELECT sds_document_id FROM material_grade WHERE grade_id = 'G1'"
            ).fetchone()[0]
            l_coa = con.execute(
                "SELECT coa_document_id FROM material_lot WHERE lot_id = 'L1'"
            ).fetchone()[0]
        finally:
            con.close()
        self.assertEqual(g_sds, "S-A")
        self.assertEqual(l_coa, "C-A")

        with self.assertRaises(RubberlabError) as ctx_sds:
            sqlite_store.add_grade(self.db, "G2", "EPDM", "SupA", "X2", "T-A", sds_doc_id="T-A")
        self.assertEqual(ctx_sds.exception.code, "DOCUMENT_TYPE_MISMATCH")

        with self.assertRaises(RubberlabError) as ctx_coa:
            sqlite_store.add_lot(self.db, "L2", "G1", "LOT-2", coa_doc_id="C-B")
        self.assertEqual(ctx_coa.exception.code, "SUPPLIER_MISMATCH")

    def test_verify_documents_reports_match_changed_and_missing(self):
        sqlite_store.init_db(self.db)
        f1 = Path(self._tmp.name) / "d1.pdf"
        f2 = Path(self._tmp.name) / "d2.pdf"
        f3 = Path(self._tmp.name) / "d3.pdf"
        f1.write_bytes(b"file one")
        f2.write_bytes(b"file two")
        f3.write_bytes(b"file three")
        sqlite_store.add_document(self.db, "D1", "TDS", "SupA", "T1", "1", f1)
        sqlite_store.add_document(self.db, "D2", "SDS", "SupA", "T2", "1", f2)
        sqlite_store.add_document(self.db, "D3", "COA", "SupA", "T3", "1", f3)

        f2.write_bytes(b"file two modified")
        f3.unlink()

        out = sqlite_store.verify_documents(self.db)
        statuses = {d["doc_id"]: d["status"] for d in out["documents"]}
        self.assertEqual(statuses, {"D1": "MATCH", "D2": "CHANGED", "D3": "MISSING"})
        self.assertEqual(out["counts"], {"MATCH": 1, "CHANGED": 1, "MISSING": 1})

    def test_reads_answer_while_write_transaction_is_open(self):
        sqlite_store.init_db(self.db)
        sqlite_store.import_reference(self.db)
        f1 = Path(self._tmp.name) / "d1.pdf"
        f1.write_bytes(b"file one")
        sqlite_store.add_document(self.db, "D1", "TDS", "SupA", "T1", "1", f1)

        writer = sqlite3.connect(str(self.db), isolation_level=None)
        try:
            writer.execute("BEGIN IMMEDIATE")
            writer.execute(
                "INSERT INTO supplier (supplier_id, name, created_at) "
                "VALUES ('S-UNCOMMITTED', 'Uncommitted', '2026-12-12T12:00:00+02:00')"
            )
            rec = sqlite_store.show_formulation(self.db, REFERENCE_FORMULATION_ID)["formulation"]
            self.assertEqual(rec["revision"], 1)
            val = sqlite_store.validate_formulation(self.db, REFERENCE_FORMULATION_ID)
            self.assertEqual(val["production_readiness"], "BLOCKED")
            events = sqlite_store.list_audit_events(self.db)["events"]
            self.assertEqual(len(events), 1)
            docs = sqlite_store.verify_documents(self.db)
            self.assertEqual(docs["counts"], {"MATCH": 1, "CHANGED": 0, "MISSING": 0})
            writer.execute("ROLLBACK")
        finally:
            writer.close()


if __name__ == "__main__":
    unittest.main()

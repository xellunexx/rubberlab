import io
import json
import sqlite3
import tempfile
import unittest
from contextlib import redirect_stdout
from decimal import Decimal
from pathlib import Path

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
        self.assertEqual(first["applied_migrations"], ["0001_init.sql"])

        second = sqlite_store.init_db(self.db)
        self.assertEqual(second["applied_migrations"], [])

        con = sqlite3.connect(str(self.db))
        try:
            rows = con.execute("SELECT filename FROM schema_migration").fetchall()
        finally:
            con.close()
        self.assertEqual([r[0] for r in rows], ["0001_init.sql"])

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


if __name__ == "__main__":
    unittest.main()

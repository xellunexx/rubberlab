"""RUBBERLAB P0 contract: acceptance oracle for the digital formulation core.

Owner: Jarvis (written before any product code existed). Lanes: READ-ONLY.
"never change an existing test to make it pass."

Black box: drives `python -m rubberlab <command> --db <file>` and inspects the
SQLite file. It imports nothing from the package. Every command prints exactly
one JSON object on stdout; exit 0 with "ok": true, or exit 2 with
{"ok": false, "error": {"code": "...", "message": "..."}}.

Source of the rules: RUBBERLAB-FULL-SPEC.md sections 0.2, 4.1-4.4, 17.1, 17.2.
"""
import hashlib
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REF = "RL-EPDM-SBR-001"
EPS = Decimal("0.000000001")
TABLES = {
    "supplier",
    "supplier_document",
    "material_grade",
    "material_lot",
    "material_property_value",
    "formulation",
    "formulation_revision",
    "formulation_ingredient",
    "audit_event",
}
GATES_REF = {
    "mass_balance": "PASS",
    "material_identity": "INCOMPLETE",
    "lot_traceability": "INCOMPLETE",
    "compatibility": "NOT_ESTABLISHED",
    "process_window": "UNKNOWN",
    "performance": "NOT_VALIDATED",
}
REF_MASSES = {"EPDM": 65, "SBR": 20, "RECYCLED_RUBBER": 15, "PU_BINDER": 10}
RUBBER_BASIS = {"type": "RUBBER_MASS"}


def cli(*args):
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1")
    proc = subprocess.run(
        [sys.executable, "-m", "rubberlab", *[str(a) for a in args]],
        cwd=str(ROOT),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=120,
    )
    try:
        body = json.loads(proc.stdout, parse_float=Decimal, parse_int=Decimal)
    except ValueError:
        body = None
    return proc.returncode, body, proc


class Contract(unittest.TestCase):
    maxDiff = None

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name)
        self.db = self.dir / "rubberlab.db"
        self._files = 0
        self.ok("init-db")

    # ---- helpers -----------------------------------------------------------
    def _where(self, cmd, args, rc, proc):
        return "%s %s -> exit %s\nstdout: %s\nstderr: %s" % (
            cmd, list(map(str, args)), rc, proc.stdout[:600], proc.stderr[:600])

    def ok(self, cmd, *args):
        rc, body, proc = cli(cmd, "--db", self.db, *args)
        where = self._where(cmd, args, rc, proc)
        self.assertEqual(rc, 0, where)
        self.assertIsInstance(body, dict, where)
        self.assertIs(body.get("ok"), True, where)
        return body

    def rejected(self, code, cmd, *args):
        rc, body, proc = cli(cmd, "--db", self.db, *args)
        where = self._where(cmd, args, rc, proc)
        self.assertEqual(rc, 2, where)
        self.assertIsInstance(body, dict, where)
        self.assertIs(body.get("ok"), False, where)
        self.assertEqual((body.get("error") or {}).get("code"), code, where)
        return body

    def show(self, fid=REF, revision=None):
        args = ["--formulation", fid]
        if revision is not None:
            args += ["--revision", revision]
        return self.ok("show", *args)["formulation"]

    def masses(self, rec):
        return {i["family"]: i["mass_kg"] for i in rec["ingredients"]}

    def audit_count(self):
        return len(self.ok("audit")["events"])

    def payload_file(self, payload):
        self._files += 1
        path = self.dir / ("in-%d.json" % self._files)
        path.write_text(json.dumps(payload), encoding="utf-8")
        return path

    def create_ok(self, payload):
        return self.ok("create", "--file", self.payload_file(payload))

    def create_rejected(self, code, payload):
        self.rejected(code, "create", "--file", self.payload_file(payload))
        self.rejected("NOT_FOUND", "show", "--formulation", payload["formulation_id"])

    def near(self, actual, expected):
        self.assertLess(abs(Decimal(actual) - Decimal(expected)), EPS, "%s vs %s" % (actual, expected))

    # ---- schema ------------------------------------------------------------
    def test_01_init_db_is_idempotent_and_creates_schema(self):
        self.ok("init-db")
        con = sqlite3.connect(str(self.db))
        try:
            names = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        finally:
            con.close()
        self.assertEqual(TABLES - names, set())

    # ---- reference batch (spec 0.2, 4.2, 4.4, 17.1) ------------------------
    def test_02_reference_batch_record(self):
        self.ok("import-reference")
        rec = self.show()
        self.assertEqual(rec["schema_version"], "rubberlab.formulation/1.0")
        self.assertEqual(rec["formulation_id"], REF)
        self.assertEqual(rec["revision"], 1)
        self.assertEqual(rec["status"], "UNVALIDATED")
        self.assertEqual(rec["basis"]["type"], "RUBBER_MASS")
        self.assertEqual(rec["basis"]["rubber_mass_kg"], 100)
        self.assertEqual(rec["basis"]["binder_loading_phr"], 10)
        self.assertEqual(self.masses(rec), REF_MASSES)
        for ing in rec["ingredients"]:
            self.assertIsNone(ing["grade_id"])
            self.assertIsNone(ing["lot_id"])
        calc = rec["calculated"]
        self.assertEqual(calc["rubber_mass_kg"], 100)
        self.assertEqual(calc["binder_mass_kg"], 10)
        self.assertEqual(calc["total_mass_kg"], 110)
        self.assertEqual(calc["binder_phr"], 10)
        self.assertEqual(set(calc["fraction_of_rubber"]), {"EPDM", "SBR", "RECYCLED_RUBBER"})
        self.near(calc["fraction_of_rubber"]["EPDM"], "0.65")
        self.near(calc["fraction_of_rubber"]["SBR"], "0.20")
        self.near(calc["fraction_of_rubber"]["RECYCLED_RUBBER"], "0.15")
        fot = calc["fraction_of_total"]
        self.assertEqual(set(fot), set(REF_MASSES))
        for family, mass in REF_MASSES.items():
            self.near(fot[family], Decimal(mass) / Decimal(110))
        self.near(sum(Decimal(v) for v in fot.values()), 1)
        # 10 phr on rubber mass is NOT 10 % of the 110 kg batch.
        self.assertGreater(abs(Decimal(fot["PU_BINDER"]) - Decimal("0.10")), Decimal("0.009"))
        self.assertEqual(rec["validation"], GATES_REF)

    def test_03_reference_import_never_overwrites(self):
        self.ok("import-reference")
        before = self.show()
        count = self.audit_count()
        self.rejected("ALREADY_EXISTS", "import-reference")
        self.assertEqual(self.show(), before)
        self.assertEqual(self.audit_count(), count)

    def test_04_reference_batch_is_blocked_for_production(self):
        self.ok("import-reference")
        out = self.ok("validate", "--formulation", REF)
        self.assertEqual(out["validation"], GATES_REF)
        self.assertEqual(out["production_readiness"], "BLOCKED")
        self.assertEqual(set(out["blocking"]), set(GATES_REF) - {"mass_balance"})

    # ---- immutable revisions and audit (spec 4.1, 4.3) ---------------------
    def test_05_revise_creates_new_revision_and_keeps_the_old_one(self):
        self.ok("import-reference")
        rev1 = self.show()
        count = self.audit_count()
        out = self.ok("revise", "--formulation", REF, "--set", "PU_BINDER=12kg",
                      "--reason", "binder loading trial")
        self.assertEqual(out["revision"], 2)
        rev2 = self.show()
        self.assertEqual(rev2["revision"], 2)
        self.assertEqual(self.masses(rev2), dict(REF_MASSES, PU_BINDER=12))
        self.assertEqual(rev2["calculated"]["total_mass_kg"], 112)
        self.assertEqual(rev2["calculated"]["binder_phr"], 12)
        self.assertEqual(self.show(revision=1), rev1)
        self.assertEqual(self.audit_count(), count + 1)

    def test_06_rejected_revise_changes_nothing(self):
        self.ok("import-reference")
        before = self.show()
        count = self.audit_count()
        cases = [
            ("REASON_REQUIRED", ["--set", "PU_BINDER=12kg"]),
            ("UNIT_REQUIRED", ["--set", "PU_BINDER=12", "--reason", "x"]),
            ("UNKNOWN_UNIT", ["--set", "PU_BINDER=12stone", "--reason", "x"]),
            ("INVALID_AMOUNT", ["--set", "PU_BINDER=-1kg", "--reason", "x"]),
            ("INVALID_AMOUNT", ["--set", "PU_BINDER=0kg", "--reason", "x"]),
            ("UNKNOWN_FAMILY", ["--set", "UNOBTAINIUM=1kg", "--reason", "x"]),
        ]
        for code, args in cases:
            with self.subTest(code=code, args=args):
                self.rejected(code, "revise", "--formulation", REF, *args)
        self.rejected("NOT_FOUND", "revise", "--formulation", "NO-SUCH", "--set", "EPDM=1kg",
                      "--reason", "x")
        after = self.show()
        self.assertEqual(after["revision"], 1)
        self.assertEqual(after, before)
        self.assertEqual(self.audit_count(), count)

    def test_07_history_is_immutable_at_database_level(self):
        self.ok("import-reference")
        before = self.show()
        count = self.audit_count()
        con = sqlite3.connect(str(self.db))
        try:
            cols = {r[1] for r in con.execute("PRAGMA table_info(formulation_ingredient)")}
            self.assertIn("mass_kg", cols)
            for table in ("formulation_ingredient", "formulation_revision", "audit_event"):
                rows = con.execute("SELECT COUNT(*) FROM %s" % table).fetchone()[0]
                self.assertGreater(rows, 0, table)
            for sql in (
                "UPDATE formulation_ingredient SET mass_kg = 999",
                "DELETE FROM formulation_ingredient",
                "DELETE FROM formulation_revision",
                "DELETE FROM audit_event",
            ):
                with self.subTest(sql=sql):
                    with self.assertRaises(sqlite3.DatabaseError):
                        con.execute(sql)
                        con.commit()
                    con.rollback()
        finally:
            con.close()
        self.assertEqual(self.show(), before)
        self.assertEqual(self.audit_count(), count)

    def test_08_audit_events_carry_type_and_zoned_time(self):
        self.ok("import-reference")
        events = self.ok("audit")["events"]
        self.assertGreaterEqual(len(events), 1)
        for event in events:
            self.assertIsInstance(event.get("type"), str)
            self.assertTrue(event["type"])
            self.assertIsNotNone(datetime.fromisoformat(event["at"]).tzinfo)

    # ---- unit-safe input (spec 4.1, 17.2) ----------------------------------
    def test_09_units_convert_exactly(self):
        out = self.create_ok({
            "formulation_id": "T-UNITS",
            "basis": RUBBER_BASIS,
            "ingredients": [
                {"family": "EPDM", "amount": "65000", "unit": "g"},
                {"family": "SBR", "amount": "0.02", "unit": "t"},
                {"family": "RECYCLED_RUBBER", "amount": "15", "unit": "kg"},
                {"family": "PU_BINDER", "amount": "10", "unit": "phr"},
            ],
        })
        self.assertEqual(out["revision"], 1)
        rec = self.show("T-UNITS")
        self.assertEqual(self.masses(rec), REF_MASSES)
        self.assertEqual(rec["calculated"]["total_mass_kg"], 110)
        self.assertEqual(rec["calculated"]["binder_phr"], 10)
        self.create_ok({
            "formulation_id": "T-LB",
            "basis": RUBBER_BASIS,
            "ingredients": [
                {"family": "EPDM", "amount": "100", "unit": "kg"},
                {"family": "PIGMENT", "amount": "1", "unit": "lb"},
            ],
        })
        rec = self.show("T-LB")
        self.assertEqual(self.masses(rec), {"EPDM": 100, "PIGMENT": Decimal("0.45359237")})
        self.assertEqual(rec["calculated"]["total_mass_kg"], Decimal("100.45359237"))

    def test_10_phr_needs_a_declared_basis(self):
        self.create_rejected("BASIS_REQUIRED", {
            "formulation_id": "T-NOBASIS",
            "ingredients": [
                {"family": "EPDM", "amount": "100", "unit": "kg"},
                {"family": "PU_BINDER", "amount": "10", "unit": "phr"},
            ],
        })

    def test_11_fractions_are_never_silently_normalized(self):
        def payload(fid, recycled, basis):
            return {
                "formulation_id": fid,
                "basis": basis,
                "ingredients": [
                    {"family": "EPDM", "amount": "0.65", "unit": "fraction_of_rubber"},
                    {"family": "SBR", "amount": "0.20", "unit": "fraction_of_rubber"},
                    {"family": "RECYCLED_RUBBER", "amount": recycled, "unit": "fraction_of_rubber"},
                    {"family": "PU_BINDER", "amount": "10", "unit": "phr"},
                ],
            }
        sized = {"type": "RUBBER_MASS", "rubber_mass_kg": "100"}
        self.create_ok(payload("T-FRAC-OK", "0.15", sized))
        self.assertEqual(self.masses(self.show("T-FRAC-OK")), REF_MASSES)
        self.create_rejected("FRACTIONS_NOT_NORMALIZED", payload("T-FRAC-BAD", "0.10", sized))
        self.create_rejected("BASIS_REQUIRED", payload("T-FRAC-NOSIZE", "0.15", RUBBER_BASIS))

    def test_12_bad_or_forbidden_input_is_rejected_and_stores_nothing(self):
        count = self.audit_count()

        def one(fid, ingredient=None, **top):
            base = {"formulation_id": fid, "basis": RUBBER_BASIS,
                    "ingredients": [{"family": "EPDM", "amount": "100", "unit": "kg"}]}
            if ingredient is not None:
                base["ingredients"] = [ingredient]
            base.update(top)
            return base

        cases = [
            ("UNIT_REQUIRED", one("T-B01", {"family": "EPDM", "amount": "100"})),
            ("UNKNOWN_UNIT", one("T-B02", {"family": "EPDM", "amount": "100", "unit": "stone"})),
            ("UNKNOWN_FAMILY", one("T-B03", {"family": "UNOBTAINIUM", "amount": "1", "unit": "kg"})),
            ("INVALID_AMOUNT", one("T-B04", {"family": "EPDM", "amount": "-5", "unit": "kg"})),
            ("INVALID_AMOUNT", one("T-B05", {"family": "EPDM", "amount": "0", "unit": "kg"})),
            ("INVALID_AMOUNT", one("T-B06", {"family": "EPDM", "amount": "abc", "unit": "kg"})),
            ("INVALID_AMOUNT", one("T-B07", {"family": "EPDM", "amount": "NaN", "unit": "kg"})),
            ("INVALID_AMOUNT", one("T-B08", {"family": "EPDM", "amount": "Infinity", "unit": "kg"})),
            ("NO_INGREDIENTS", one("T-B09", ingredients=[])),
            ("FORBIDDEN_FIELD", one("T-B10", status="APPROVED")),
            ("FORBIDDEN_FIELD", one("T-B11", validation={"compatibility": "PASS"})),
            ("FORBIDDEN_FIELD", one("T-B12", calculated={"total_mass_kg": 1})),
            ("UNKNOWN_GRADE", one("T-B13", {"family": "EPDM", "amount": "100", "unit": "kg",
                                            "grade_id": "G-NOPE"})),
            ("UNKNOWN_LOT", one("T-B14", {"family": "EPDM", "amount": "100", "unit": "kg",
                                          "lot_id": "L-NOPE"})),
        ]
        for code, payload in cases:
            with self.subTest(code=code, fid=payload["formulation_id"]):
                self.create_rejected(code, payload)
        self.assertEqual(self.audit_count(), count)

    # ---- material identity (spec 3.2, 4.1, 23) -----------------------------
    def _document(self, doc_id="DOC-1"):
        sheet = self.dir / (doc_id + ".txt")
        sheet.write_text("illustrative test sheet, not a real supplier TDS", encoding="utf-8")
        out = self.ok("add-document", "--doc-id", doc_id, "--type", "TDS",
                      "--supplier", "ACME Test Supplier", "--title", "Illustrative sheet",
                      "--revision", "A", "--file", sheet)
        self.assertEqual(out["sha256"], hashlib.sha256(sheet.read_bytes()).hexdigest())
        return doc_id

    def _grade_and_lot(self, n, family, doc_id):
        self.ok("add-grade", "--grade-id", "G-%d" % n, "--family", family,
                "--supplier", "ACME Test Supplier", "--grade-code", "X%d" % n, "--tds-doc", doc_id)
        self.ok("add-lot", "--lot-id", "L-%d" % n, "--grade-id", "G-%d" % n,
                "--supplier-lot", "S%d" % n)

    def test_13_full_identity_still_does_not_unlock_production(self):
        self.ok("import-reference")
        doc = self._document()
        args = []
        for n, family in enumerate(["EPDM", "SBR", "RECYCLED_RUBBER", "PU_BINDER"], 1):
            self._grade_and_lot(n, family, doc)
            args += ["--grade", "%s=G-%d" % (family, n), "--lot", "%s=L-%d" % (family, n)]
        out = self.ok("revise", "--formulation", REF, *args, "--reason", "identify materials")
        self.assertEqual(out["revision"], 2)
        rec = self.show()
        self.assertEqual(self.masses(rec), REF_MASSES)
        self.assertEqual({i["family"]: i["grade_id"] for i in rec["ingredients"]},
                         {"EPDM": "G-1", "SBR": "G-2", "RECYCLED_RUBBER": "G-3", "PU_BINDER": "G-4"})
        self.assertEqual({i["family"]: i["lot_id"] for i in rec["ingredients"]},
                         {"EPDM": "L-1", "SBR": "L-2", "RECYCLED_RUBBER": "L-3", "PU_BINDER": "L-4"})
        out = self.ok("validate", "--formulation", REF)
        self.assertEqual(out["validation"],
                         dict(GATES_REF, material_identity="COMPLETE", lot_traceability="COMPLETE"))
        self.assertEqual(out["production_readiness"], "BLOCKED")
        self.assertEqual(set(out["blocking"]), {"compatibility", "process_window", "performance"})

    def test_14_registry_refuses_unproven_identity(self):
        self.ok("import-reference")
        self.rejected("FILE_NOT_FOUND", "add-document", "--doc-id", "DOC-X", "--type", "TDS",
                      "--supplier", "ACME Test Supplier", "--title", "missing", "--revision", "A",
                      "--file", self.dir / "no-such-file.pdf")
        self.rejected("UNKNOWN_DOCUMENT", "add-grade", "--grade-id", "G-9", "--family", "EPDM",
                      "--supplier", "ACME Test Supplier", "--grade-code", "X9", "--tds-doc", "DOC-NOPE")
        self.rejected("UNKNOWN_GRADE", "add-lot", "--lot-id", "L-9", "--grade-id", "G-NOPE",
                      "--supplier-lot", "S9")
        doc = self._document()
        self._grade_and_lot(1, "EPDM", doc)
        self._grade_and_lot(2, "SBR", doc)
        self.rejected("ALREADY_EXISTS", "add-grade", "--grade-id", "G-1", "--family", "EPDM",
                      "--supplier", "ACME Test Supplier", "--grade-code", "X1", "--tds-doc", doc)
        self.rejected("FAMILY_MISMATCH", "revise", "--formulation", REF, "--grade", "SBR=G-1",
                      "--reason", "x")
        self.rejected("LOT_GRADE_MISMATCH", "revise", "--formulation", REF, "--grade", "EPDM=G-1",
                      "--lot", "EPDM=L-2", "--reason", "x")
        self.assertEqual(self.show()["revision"], 1)

    def test_15_unknown_records_are_not_found(self):
        self.ok("import-reference")
        self.rejected("NOT_FOUND", "show", "--formulation", "NO-SUCH")
        self.rejected("NOT_FOUND", "validate", "--formulation", "NO-SUCH")
        self.rejected("NOT_FOUND", "show", "--formulation", REF, "--revision", 99)


if __name__ == "__main__":
    unittest.main()

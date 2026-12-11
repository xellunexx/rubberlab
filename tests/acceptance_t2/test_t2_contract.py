"""RUBBERLAB hardening contract, turn 2. Owner: Jarvis. Lanes: READ-ONLY.

Written 2026-12-11 from Jarvis's own review probes of commit 035a96f, before any fix
existed. Every test drives the real command line in a temporary folder. Tests 06 and 07
are guards (already green on 035a96f); every other test is red there.
Never edit this file: a provably wrong assertion is a B row in QUESTIONS with proof.
Run from the project root:  C:\\Python312\\python.exe tests\\acceptance_t2\\run.py
"""
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

sys.dont_write_bytecode = True

ROOT = Path(__file__).resolve().parents[2]
REF = "RL-EPDM-SBR-001"
REF_MASSES = {"EPDM": 65, "SBR": 20, "RECYCLED_RUBBER": 15, "PU_BINDER": 10}
HISTORY = ("formulation_revision", "formulation_ingredient", "audit_event")
SUPPLIER = "ACME Test Supplier"
# Cyrillic, a check mark and two CJK characters: not all of it fits any single Windows code page.
WORDS = "\u0441\u043c\u044f\u043d\u0430 \u043d\u0430 \u0441\u0432\u044a\u0440\u0437\u0432\u0430\u0449\u043e\u0442\u043e \u2713 \u6a61\u80f6"


def base_env(**extra):
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONUTF8", "PYTHONIOENCODING")}
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env.update(extra)
    return env


def command(args):
    return [sys.executable, "-m", "rubberlab"] + [str(a) for a in args]


def parse(raw):
    """One JSON object in strict UTF-8, or None."""
    try:
        body = json.loads(raw.decode("utf-8"), parse_float=Decimal, parse_int=Decimal)
    except ValueError:
        return None
    return body if isinstance(body, dict) else None


class Hardening(unittest.TestCase):
    maxDiff = None

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name)
        self.db = self.dir / "rubberlab.db"
        self._files = 0
        self.ok("init-db")

    # ---- helpers -----------------------------------------------------------
    def run_cli(self, cmd, args, db=None, env=None):
        proc = subprocess.run(
            command([cmd, "--db", db if db is not None else self.db] + list(args)),
            cwd=str(ROOT), env=base_env(**(env or {})), capture_output=True, timeout=120)
        where = "%s %s -> exit %s\nstdout: %r\nstderr: %r" % (
            cmd, [str(a) for a in args], proc.returncode, proc.stdout[:600], proc.stderr[-600:])
        return proc, parse(proc.stdout), where

    def ok(self, cmd, *args, db=None, env=None):
        proc, body, where = self.run_cli(cmd, args, db, env)
        self.assertEqual(proc.returncode, 0, where)
        self.assertIsInstance(body, dict, where)
        self.assertIs(body.get("ok"), True, where)
        return body

    def rejected(self, code, cmd, *args, db=None, env=None):
        proc, body, where = self.run_cli(cmd, args, db, env)
        self.assertNotIn(b"Traceback", proc.stderr, where)
        self.assertEqual(proc.returncode, 2, where)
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

    def events(self):
        return self.ok("audit")["events"]

    def write(self, name, raw):
        path = self.dir / name
        path.write_bytes(raw)
        return path

    def payload_file(self, payload):
        self._files += 1
        return self.write("in-%d.json" % self._files, json.dumps(payload).encode("utf-8"))

    def payload(self, fid, ingredients=None, basis=None):
        return {
            "formulation_id": fid,
            "basis": basis if basis is not None else {"type": "RUBBER_MASS"},
            "ingredients": ingredients if ingredients is not None else [
                {"family": "EPDM", "amount": "100", "unit": "kg"}],
        }

    def create_ok(self, payload):
        return self.ok("create", "--file", self.payload_file(payload))

    def create_rejected(self, code, payload):
        self.rejected(code, "create", "--file", self.payload_file(payload))
        self.rejected("NOT_FOUND", "show", "--formulation", payload["formulation_id"])

    def sheet(self, name="sheet.txt"):
        return self.write(name, b"illustrative test sheet, not a real supplier document")

    def document(self, doc_id, doc_type="TDS", supplier=SUPPLIER):
        return self.ok("add-document", "--doc-id", doc_id, "--type", doc_type, "--supplier", supplier,
                       "--title", "Illustrative sheet", "--revision", "A", "--file", self.sheet())

    def count(self, table, where="1 = 1", params=()):
        con = sqlite3.connect(str(self.db))
        try:
            return con.execute("SELECT COUNT(*) FROM %s WHERE %s" % (table, where), params).fetchone()[0]
        finally:
            con.close()

    def refused(self, con, sql, params=()):
        try:
            with self.assertRaises(sqlite3.DatabaseError, msg=sql):
                con.execute(sql, params)
                con.commit()
        finally:
            con.rollback()

    # ---- history (spec 4.1, 4.3; goal: "immutable audited revisions") ------
    def test_01_history_cannot_be_replaced_or_extended(self):
        self.ok("import-reference")
        self.ok("revise", "--formulation", REF, "--set", "PU_BINDER=12kg", "--reason", "second revision")

        def snapshot():
            return (self.show(revision=1), self.show(revision=2), self.events(),
                    self.ok("validate", "--formulation", REF))

        before = snapshot()
        self.assertEqual(before[3]["validation"]["mass_balance"], "PASS")
        con = sqlite3.connect(str(self.db))
        try:
            for table in HISTORY:
                cols = [r[1] for r in con.execute("PRAGMA table_info(%s)" % table)]
                row = con.execute("SELECT * FROM %s ORDER BY rowid LIMIT 1" % table).fetchone()
                self.assertIsNotNone(row, table)
                names = ", ".join(cols)
                marks = ", ".join("?" for _ in cols)
                attacks = [
                    ("INSERT OR REPLACE INTO %s (%s) VALUES (%s)" % (table, names, marks), row),
                    ("REPLACE INTO %s (%s) VALUES (%s)" % (table, names, marks), row),
                    ("UPDATE OR REPLACE %s SET %s = %s" % (table, cols[0], cols[0]), ()),
                    ("UPDATE %s SET %s = %s" % (table, cols[0], cols[0]), ()),
                    ("DELETE FROM %s" % table, ()),
                ]
                for sql, params in attacks:
                    with self.subTest(sql=sql):
                        self.refused(con, sql, params)
            with self.subTest(sql="new ingredient row in a finished revision"):
                self.refused(con, "INSERT INTO formulation_ingredient "
                                  "(revision_id, position, family, grade_id, lot_id, mass_kg) "
                                  "SELECT revision_id, 99, 'TPU', NULL, NULL, '1' "
                                  "FROM formulation_revision WHERE revision = 1")
        finally:
            con.close()
        self.assertEqual(snapshot(), before)

    # ---- one JSON object, never a traceback (brief t1, CLI shape) ----------
    def test_02_missing_database_is_reported_and_never_created(self):
        payload = self.payload_file(self.payload("T-NODB"))
        sheet = self.sheet()
        commands = [
            ("show", "--formulation", REF),
            ("validate", "--formulation", REF),
            ("audit",),
            ("import-reference",),
            ("create", "--file", payload),
            ("revise", "--formulation", REF, "--set", "PU_BINDER=12kg", "--reason", "x"),
            ("add-document", "--doc-id", "D1", "--type", "TDS", "--supplier", SUPPLIER,
             "--title", "t", "--revision", "A", "--file", sheet),
            ("add-grade", "--grade-id", "G1", "--family", "EPDM", "--supplier", SUPPLIER,
             "--grade-code", "X1", "--tds-doc", "D1"),
            ("add-lot", "--lot-id", "L1", "--grade-id", "G1", "--supplier-lot", "S1"),
        ]
        absent = self.dir / "absent.db"
        empty = self.write("empty.db", b"")
        for args in commands:
            with self.subTest(command=args[0], db="absent"):
                self.rejected("DB_NOT_INITIALIZED", *args, db=absent)
                self.assertFalse(absent.exists(), "a rejected command created the database file")
            with self.subTest(command=args[0], db="empty"):
                self.rejected("DB_NOT_INITIALIZED", *args, db=empty)
                self.assertEqual(empty.read_bytes(), b"")

    def test_03_unusable_database_is_an_error_object(self):
        self.rejected("DB_ERROR", "init-db", db=self.dir)
        junk_bytes = b"this is not a database file\n" * 200
        junk = self.write("junk.db", junk_bytes)
        self.rejected("DB_ERROR", "show", "--formulation", REF, db=junk)
        self.rejected("DB_ERROR", "init-db", db=junk)
        self.assertEqual(junk.read_bytes(), junk_bytes)

    def test_04_input_file_problems_have_their_own_code(self):
        before = len(self.events())
        bad = {
            "not-utf8.json": b'{"formulation_id": "\xff\xfe"}',
            "broken.json": b'{"formulation_id": ',
            "array.json": b"[]",
            "empty.json": b"",
        }
        for name, raw in bad.items():
            with self.subTest(file=name):
                self.rejected("INVALID_JSON", "create", "--file", self.write(name, raw))
        self.assertEqual(len(self.events()), before)
        bom = self.write("bom.json", b"\xef\xbb\xbf" + json.dumps(self.payload("T-BOM")).encode("utf-8"))
        self.ok("create", "--file", bom)
        self.assertEqual(self.masses(self.show("T-BOM")), {"EPDM": 100})

    def test_05_output_is_utf8_whatever_the_console_encoding(self):
        self.ok("import-reference")
        for n, env in enumerate(({}, {"PYTHONIOENCODING": "cp1252"}, {"PYTHONIOENCODING": "ascii"})):
            with self.subTest(env=env):
                reason = "%s %d" % (WORDS, n)
                self.ok("revise", "--formulation", REF, "--set", "PU_BINDER=%dkg" % (20 + n),
                        "--reason", reason, env=env)
                events = self.ok("audit", env=env)["events"]
                self.assertEqual(events[-1]["reason"], reason)

    # ---- revise follows the same rules as create (spec 4.1, 4.2, 17.2) -----
    def test_06_revise_resolves_phr_on_the_new_rubber_mass(self):
        self.ok("import-reference")
        out = self.ok("revise", "--formulation", REF, "--set", "EPDM=165kg", "--set", "PU_BINDER=10phr",
                      "--reason", "double the rubber, keep 10 phr")
        self.assertEqual(out["revision"], 2)
        rec = self.show()
        self.assertEqual(self.masses(rec), {"EPDM": 165, "SBR": 20, "RECYCLED_RUBBER": 15, "PU_BINDER": 20})
        self.assertEqual(rec["calculated"]["total_mass_kg"], 220)
        self.assertEqual(rec["calculated"]["binder_phr"], 10)
        self.ok("revise", "--formulation", REF, "--set", "PU_BINDER=10phr", "--set", "EPDM=65kg",
                "--reason", "back, flags in the other order")
        self.assertEqual(self.masses(self.show()), REF_MASSES)
        self.rejected("INVALID_UNIT_FOR_FAMILY", "revise", "--formulation", REF, "--set", "EPDM=10phr",
                      "--reason", "x")
        self.rejected("INVALID_UNIT_FOR_FAMILY", "revise", "--formulation", REF,
                      "--set", "PU_BINDER=0.1fraction_of_rubber", "--reason", "x")
        self.assertEqual(self.show()["revision"], 3)

    def test_07_revise_by_fraction_is_never_silently_normalized(self):
        self.ok("import-reference")

        def fractions(epdm, sbr, recycled):
            return ["--set", "EPDM=%sfraction_of_rubber" % epdm, "--set", "SBR=%sfraction_of_rubber" % sbr,
                    "--set", "RECYCLED_RUBBER=%sfraction_of_rubber" % recycled]

        self.ok("revise", "--formulation", REF, *fractions("0.5", "0.3", "0.2"), "--reason", "new split")
        rec = self.show()
        self.assertEqual(self.masses(rec), {"EPDM": 50, "SBR": 30, "RECYCLED_RUBBER": 20, "PU_BINDER": 10})
        self.assertEqual(rec["calculated"]["rubber_mass_kg"], 100)
        self.rejected("FRACTIONS_NOT_NORMALIZED", "revise", "--formulation", REF,
                      *fractions("0.5", "0.3", "0.1"), "--reason", "x")
        self.rejected("MIXED_RUBBER_UNITS", "revise", "--formulation", REF,
                      "--set", "EPDM=0.6fraction_of_rubber", "--reason", "x")
        self.rejected("MIXED_RUBBER_UNITS", "revise", "--formulation", REF,
                      "--set", "EPDM=0.6fraction_of_rubber", "--set", "SBR=30kg",
                      "--set", "RECYCLED_RUBBER=0.1fraction_of_rubber", "--reason", "x")
        self.assertEqual(self.show()["revision"], 2)
        self.assertEqual(len(self.events()), 2)

    def test_08_revise_must_change_something_once(self):
        self.ok("import-reference")
        before = self.show()
        cases = [
            ("NO_CHANGES", []),
            ("NO_CHANGES", ["--set", "PU_BINDER=10kg"]),
            ("NO_CHANGES", ["--set", "PU_BINDER=10phr"]),
            ("DUPLICATE_FAMILY", ["--set", "PU_BINDER=11kg", "--set", "PU_BINDER=13kg"]),
        ]
        for code, args in cases:
            with self.subTest(code=code, args=args):
                self.rejected(code, "revise", "--formulation", REF, *args, "--reason", "x")
        self.assertEqual(self.show(), before)
        self.assertEqual(len(self.events()), 1)

    # ---- create refuses contradictions (spec 0.1, 4.1) ---------------------
    def test_09_create_refuses_contradictory_input(self):
        before = len(self.events())
        epdm = {"family": "EPDM", "amount": "100", "unit": "kg"}
        binder = {"family": "PU_BINDER", "amount": "10", "unit": "phr"}
        self.create_rejected("BASIS_MISMATCH", self.payload(
            "T-C01", [epdm, binder], {"type": "RUBBER_MASS", "rubber_mass_kg": "200"}))
        self.create_rejected("NO_RUBBER", self.payload(
            "T-C02", [{"family": "PU_BINDER", "amount": "10", "unit": "kg"}]))
        self.create_rejected("DUPLICATE_FAMILY", self.payload(
            "T-C03", [{"family": "EPDM", "amount": "50", "unit": "kg"},
                      {"family": "EPDM", "amount": "50", "unit": "kg"}]))
        self.assertEqual(len(self.events()), before)
        self.create_ok(self.payload(
            "T-C04", [{"family": "EPDM", "amount": "100000", "unit": "g"}, binder],
            {"type": "RUBBER_MASS", "rubber_mass_kg": "100"}))
        self.assertEqual(self.masses(self.show("T-C04")), {"EPDM": 100, "PU_BINDER": 10})

    def test_10_amounts_are_never_silently_rounded(self):
        before = len(self.events())
        self.create_rejected("PRECISION_EXCEEDED", self.payload(
            "T-P01", [{"family": "EPDM", "amount": "1.0000000000000000000000000000019", "unit": "kg"}]))
        self.create_rejected("PRECISION_EXCEEDED", self.payload(
            "T-P02", [{"family": "EPDM", "amount": "100", "unit": "kg"},
                      {"family": "PIGMENT", "amount": "0.1234567890123456789012345", "unit": "lb"}]))
        self.assertEqual(len(self.events()), before)
        exact = "1.000000000000000000000000001"
        self.create_ok(self.payload("T-P03", [{"family": "EPDM", "amount": exact, "unit": "kg"}]))
        rec = self.show("T-P03")
        self.assertEqual(self.masses(rec), {"EPDM": Decimal(exact)})
        self.assertEqual(rec["calculated"]["total_mass_kg"], Decimal(exact))
        self.rejected("PRECISION_EXCEEDED", "revise", "--formulation", "T-P03",
                      "--set", "EPDM=1.0000000000000000000000000000019kg", "--reason", "x")
        self.assertEqual(self.show("T-P03")["revision"], 1)

    # ---- identity records (spec 3.2, 23) -----------------------------------
    def test_11_blank_or_padded_ids_are_refused(self):
        before = len(self.events())
        for fid in (" ", "T-PAD ", " T-PAD"):
            with self.subTest(formulation_id=fid):
                self.rejected("INVALID_ID", "create", "--file", self.payload_file(self.payload(fid)))
        missing = self.payload("T-X")
        del missing["formulation_id"]
        self.rejected("INVALID_ID", "create", "--file", self.payload_file(missing))
        self.assertEqual(len(self.events()), before)
        self.assertEqual(self.count("formulation"), 0)

        def doc(doc_id, supplier):
            return ["--doc-id", doc_id, "--type", "TDS", "--supplier", supplier, "--title", "t",
                    "--revision", "A", "--file", self.sheet()]

        self.rejected("INVALID_ID", "add-document", *doc(" ", SUPPLIER))
        self.rejected("INVALID_ID", "add-document", *doc("D0", " "))
        self.document("D1")

        def grade(grade_id, code):
            return ["--grade-id", grade_id, "--family", "EPDM", "--supplier", SUPPLIER,
                    "--grade-code", code, "--tds-doc", "D1"]

        self.rejected("INVALID_ID", "add-grade", *grade(" ", "X1"))
        self.rejected("INVALID_ID", "add-grade", *grade("G0", " "))
        self.ok("add-grade", *grade("G1", "X1"))
        self.rejected("INVALID_ID", "add-lot", "--lot-id", " ", "--grade-id", "G1", "--supplier-lot", "S1")
        self.rejected("INVALID_ID", "add-lot", "--lot-id", "L0", "--grade-id", "G1", "--supplier-lot", " ")
        self.assertEqual(self.count("supplier_document"), 1)
        self.assertEqual(self.count("material_grade"), 1)
        self.assertEqual(self.count("material_lot"), 0)
        self.assertEqual(self.count("supplier"), 1)

    def test_12_a_grade_needs_a_tds_from_its_own_supplier(self):
        self.document("D-COA", "COA", "Supplier A")
        self.document("D-TDS", "TDS", "Supplier A")

        def grade(supplier, doc_id):
            return ["--grade-id", "G1", "--family", "EPDM", "--supplier", supplier,
                    "--grade-code", "X1", "--tds-doc", doc_id]

        self.rejected("DOCUMENT_TYPE_MISMATCH", "add-grade", *grade("Supplier A", "D-COA"))
        self.rejected("SUPPLIER_MISMATCH", "add-grade", *grade("Supplier B", "D-TDS"))
        self.assertEqual(self.count("material_grade"), 0)
        self.assertEqual(self.count("supplier", "name = ?", ("Supplier B",)), 0)
        self.ok("add-grade", *grade("Supplier A", "D-TDS"))
        self.assertEqual(self.count("material_grade"), 1)

    # ---- two writers at once ------------------------------------------------
    def test_13_concurrent_revisions_all_land(self):
        self.ok("import-reference")
        writers = 6
        procs = [
            subprocess.Popen(
                command(["revise", "--db", self.db, "--formulation", REF,
                         "--set", "PU_BINDER=%dkg" % (11 + i), "--reason", "parallel %d" % i]),
                cwd=str(ROOT), env=base_env(), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            for i in range(writers)
        ]
        revisions = []
        for proc in procs:
            out, err = proc.communicate(timeout=120)
            body = parse(out)
            where = "exit %s\nstdout: %r\nstderr: %r" % (proc.returncode, out[:300], err[-600:])
            self.assertEqual(proc.returncode, 0, where)
            self.assertIsInstance(body, dict, where)
            revisions.append(int(body["revision"]))
        self.assertEqual(sorted(revisions), list(range(2, 2 + writers)))
        self.assertEqual(self.show()["revision"], 1 + writers)
        self.assertEqual(len(self.events()), 1 + writers)


if __name__ == "__main__":
    unittest.main()

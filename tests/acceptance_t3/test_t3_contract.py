"""RUBBERLAB integrity contract, turn 3. Owner: Jarvis. Lanes: READ-ONLY.

Written 2026-12-11 from Jarvis's own attack probes of commit b9f6c96, before any fix
existed. Every test drives the real command line in a temporary folder. Every test is
red on b9f6c96.
Never edit this file: a provably wrong assertion is a B row in QUESTIONS with proof.
Run from the project root:  C:\\Python312\\python.exe tests\\acceptance_t3\\run.py
"""
import json
import os
import shutil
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
AT = "2020-01-01T00:00:00+02:00"
T2_MIGRATIONS = ("0001_init.sql", "0002_history_guards.sql")
INGREDIENT = '{"family":"EPDM","amount":"100","unit":"kg"}'
REVISION_SQL = (
    "INSERT INTO formulation_revision (formulation_id, revision, status, basis_type, rubber_mass_kg, "
    "binder_mass_kg, total_mass_kg, binder_loading_phr, reason, created_at) "
    "VALUES (?, ?, 'UNVALIDATED', 'RUBBER_MASS', '999', '0', '999', NULL, 'rogue', ?)")
INGREDIENT_SQL = (
    "INSERT INTO formulation_ingredient (revision_id, position, family, grade_id, lot_id, mass_kg) "
    "SELECT revision_id, 1, 'EPDM', NULL, NULL, '999' FROM formulation_revision "
    "WHERE formulation_id = ? AND revision = ?")
EVENT_SQL = ("INSERT INTO audit_event (event_type, formulation_id, revision, at, reason) "
             "VALUES (?, ?, ?, ?, 'forged')")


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


class Integrity(unittest.TestCase):
    maxDiff = None

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name)
        self.db = self.dir / "rubberlab.db"
        self._files = 0
        self.ok("init-db")

    # ---- helpers -----------------------------------------------------------
    def run_cli(self, cmd, args, db=None, root=None):
        proc = subprocess.run(
            command([cmd, "--db", db if db is not None else self.db] + list(args)),
            cwd=str(root if root is not None else ROOT), env=base_env(), capture_output=True, timeout=120)
        where = "%s %s -> exit %s\nstdout: %r\nstderr: %r" % (
            cmd, [str(a)[:80] for a in args], proc.returncode, proc.stdout[:600], proc.stderr[-600:])
        return proc, parse(proc.stdout), where

    def ok(self, cmd, *args, db=None, root=None):
        proc, body, where = self.run_cli(cmd, args, db, root)
        self.assertEqual(proc.returncode, 0, where)
        self.assertIsInstance(body, dict, where)
        self.assertIs(body.get("ok"), True, where)
        return body

    def rejected(self, code, cmd, *args, db=None, root=None):
        proc, body, where = self.run_cli(cmd, args, db, root)
        self.assertNotIn(b"Traceback", proc.stderr, where)
        self.assertEqual(proc.returncode, 2, where)
        self.assertIsInstance(body, dict, where)
        self.assertIs(body.get("ok"), False, where)
        self.assertEqual((body.get("error") or {}).get("code"), code, where)
        return body

    def show(self, fid=REF, revision=None, db=None, root=None):
        args = ["--formulation", fid]
        if revision is not None:
            args += ["--revision", revision]
        return self.ok("show", *args, db=db, root=root)["formulation"]

    def masses(self, rec):
        return {i["family"]: i["mass_kg"] for i in rec["ingredients"]}

    def events(self, db=None, root=None):
        return self.ok("audit", db=db, root=root)["events"]

    def snapshot(self, fid=REF):
        return (self.show(fid), self.events(), self.ok("validate", "--formulation", fid))

    def write(self, name, raw):
        path = self.dir / name
        path.write_bytes(raw)
        return path

    def raw_file(self, text):
        self._files += 1
        return self.write("in-%d.json" % self._files, text.encode("utf-8"))

    def payload(self, fid, ingredients=None, basis=None):
        return {
            "formulation_id": fid,
            "basis": basis if basis is not None else {"type": "RUBBER_MASS"},
            "ingredients": ingredients if ingredients is not None else [
                {"family": "EPDM", "amount": "100", "unit": "kg"}],
        }

    def create_ok(self, payload):
        return self.ok("create", "--file", self.raw_file(json.dumps(payload)))

    def create_rejected(self, code, payload):
        self.rejected(code, "create", "--file", self.raw_file(json.dumps(payload)))
        self.rejected("NOT_FOUND", "show", "--formulation", payload["formulation_id"])

    def one(self, fid, amount, unit="kg"):
        return self.payload(fid, [{"family": "EPDM", "amount": amount, "unit": unit}])

    def count(self, table, where="1 = 1", params=(), db=None):
        con = sqlite3.connect(str(db if db is not None else self.db))
        try:
            return con.execute("SELECT COUNT(*) FROM %s WHERE %s" % (table, where), params).fetchone()[0]
        finally:
            con.close()

    def connect(self, db=None, foreign_keys=False):
        con = sqlite3.connect(str(db if db is not None else self.db))
        if foreign_keys:
            con.execute("PRAGMA foreign_keys = ON")
        return con

    def refused(self, con, sql, params=()):
        try:
            with self.assertRaises(sqlite3.DatabaseError, msg=sql):
                con.execute(sql, params)
                con.commit()
        finally:
            con.rollback()

    def attempt(self, con, sql, params=()):
        """True when the database accepted the statement."""
        try:
            con.execute(sql, params)
            con.commit()
            return True
        except sqlite3.DatabaseError:
            con.rollback()
            return False

    # ---- the input file (spec 0.1: nothing is silently chosen) -------------
    def test_01_duplicate_json_keys_are_refused(self):
        before = len(self.events())
        cases = {
            "two formulation ids": '{"formulation_id":"T-D1A","formulation_id":"T-D1B",'
                                   '"basis":{"type":"RUBBER_MASS"},"ingredients":[%s]}' % INGREDIENT,
            "two amounts": '{"formulation_id":"T-D2","basis":{"type":"RUBBER_MASS"},"ingredients":'
                           '[{"family":"EPDM","amount":"100","amount":"50","unit":"kg"}]}',
            "two basis types, same value": '{"formulation_id":"T-D3","basis":{"type":"RUBBER_MASS",'
                                           '"type":"RUBBER_MASS"},"ingredients":[%s]}' % INGREDIENT,
            "two ingredient lists": '{"formulation_id":"T-D4","basis":{"type":"RUBBER_MASS"},'
                                    '"ingredients":[%s],"ingredients":[%s]}' % (INGREDIENT, INGREDIENT),
        }
        for name, text in cases.items():
            with self.subTest(case=name):
                self.rejected("DUPLICATE_KEY", "create", "--file", self.raw_file(text))
        for fid in ("T-D1A", "T-D1B", "T-D2", "T-D3", "T-D4"):
            self.rejected("NOT_FOUND", "show", "--formulation", fid)
        self.assertEqual(len(self.events()), before)
        self.assertEqual(self.count("formulation"), 0)
        self.create_ok(self.payload("T-D5"))
        self.assertEqual(self.masses(self.show("T-D5")), {"EPDM": 100})

    def test_02_input_too_deep_to_parse_is_invalid_json(self):
        before = len(self.events())
        head = '{"formulation_id":"T-DEEP","basis":{"type":"RUBBER_MASS"},"ingredients":'
        cases = {
            "open brackets": "[" * 100000,
            "balanced brackets": "[" * 100000 + "]" * 100000,
            "inside an object, open": head + "[" * 100000,
            "inside an object, balanced": head + "[" * 100000 + "]" * 100000 + "}",
        }
        for name, text in cases.items():
            with self.subTest(case=name):
                self.rejected("INVALID_JSON", "create", "--file", self.raw_file(text))
        self.rejected("NOT_FOUND", "show", "--formulation", "T-DEEP")
        self.assertEqual(len(self.events()), before)

    # ---- every stored mass m obeys 1E-28 <= m < 1E+28 kg --------------------
    def test_03_masses_outside_the_exact_range_are_refused(self):
        before = len(self.events())
        too_big_or_small = [
            ("T-R01", "1e999", "kg"),
            ("T-R02", "1e28", "kg"),
            ("T-R03", "10000000000000000000000000000", "kg"),
            ("T-R04", "1e999999999", "kg"),
            ("T-R05", "1e25", "t"),
            ("T-R06", "1e-29", "kg"),
            ("T-R07", "0.00000000000000000000000000001", "kg"),
            ("T-R08", "1e-999999999", "kg"),
            ("T-R09", "1e-26", "g"),
        ]
        for fid, amount, unit in too_big_or_small:
            with self.subTest(amount=amount, unit=unit):
                self.create_rejected("AMOUNT_OUT_OF_RANGE", self.one(fid, amount, unit))
        with self.subTest(case="a JSON number, not a string"):
            self.rejected("AMOUNT_OUT_OF_RANGE", "create", "--file", self.raw_file(
                '{"formulation_id":"T-R10","basis":{"type":"RUBBER_MASS"},"ingredients":'
                '[{"family":"EPDM","amount":1e999,"unit":"kg"}]}'))
            self.rejected("NOT_FOUND", "show", "--formulation", "T-R10")
        with self.subTest(case="binder by phr lands on 1E+28 kg"):
            self.create_rejected("AMOUNT_OUT_OF_RANGE", self.payload("T-R11", [
                {"family": "EPDM", "amount": "1e27", "unit": "kg"},
                {"family": "PU_BINDER", "amount": "1000", "unit": "phr"}]))
        with self.subTest(case="each row in range, the rubber sum is not"):
            self.create_rejected("AMOUNT_OUT_OF_RANGE", self.payload("T-R12", [
                {"family": "EPDM", "amount": "9e27", "unit": "kg"},
                {"family": "SBR", "amount": "9e27", "unit": "kg"}]))
        self.assertEqual(len(self.events()), before)
        self.assertEqual(self.count("formulation"), 0)

        largest = "9999999999999999999999999999"
        self.create_ok(self.one("T-R20", largest))
        rec = self.show("T-R20")
        self.assertEqual(self.masses(rec), {"EPDM": Decimal(largest)})
        self.assertEqual(rec["calculated"]["total_mass_kg"], Decimal(largest))
        self.create_ok(self.one("T-R21", "1e-28"))
        self.assertEqual(self.masses(self.show("T-R21")), {"EPDM": Decimal("1e-28")})
        self.create_ok(self.one("T-R22", "9e24", "t"))
        self.assertEqual(self.masses(self.show("T-R22")), {"EPDM": Decimal("9e27")})

        self.create_ok(self.one("T-R30", "100"))
        for spec in ("EPDM=1e999kg", "EPDM=1e28kg", "EPDM=1e-29kg", "EPDM=1e25t"):
            with self.subTest(revise=spec):
                self.rejected("AMOUNT_OUT_OF_RANGE", "revise", "--formulation", "T-R30",
                              "--set", spec, "--reason", "x")
        rec = self.show("T-R30")
        self.assertEqual(rec["revision"], 1)
        self.assertEqual(self.masses(rec), {"EPDM": 100})

    # ---- history through raw SQL (goal: "immutable audited revisions") -----
    def test_04_audit_events_cannot_be_forged_for_a_formulation(self):
        self.ok("import-reference")
        before = self.snapshot()
        con = self.connect()
        try:
            attacks = [
                ("a second event for a sealed revision", ("REVISE_FORMULATION", REF, 1, AT)),
                ("the same event type again", ("IMPORT_REFERENCE", REF, 1, AT)),
                ("an event for a revision that does not exist yet", ("REVISE_FORMULATION", REF, 2, AT)),
                ("an event for a formulation that does not exist", ("CREATE_FORMULATION", "T-GHOST", 1, AT)),
            ]
            for name, params in attacks:
                with self.subTest(attack=name):
                    self.refused(con, EVENT_SQL, params)
        finally:
            con.close()
        self.assertEqual(self.snapshot(), before)
        out = self.ok("revise", "--formulation", REF, "--set", "PU_BINDER=12kg", "--reason", "real")
        self.assertEqual(out["revision"], 2)
        self.assertEqual([(e["type"], e["revision"]) for e in self.events()],
                         [("IMPORT_REFERENCE", 1), ("REVISE_FORMULATION", 2)])
        con = self.connect()
        try:
            self.refused(con, EVENT_SQL, ("REVISE_FORMULATION", REF, 2, AT))
        finally:
            con.close()
        self.assertEqual(len(self.events()), 2)

    def test_05_a_revision_without_its_audit_event_is_never_trusted(self):
        self.ok("import-reference")
        self.create_ok(self.payload("T-OTHER"))
        before = self.snapshot()
        con = self.connect()
        try:
            with self.subTest(attack="revision number skips ahead"):
                self.refused(con, REVISION_SQL, (REF, 3, AT))
            with self.subTest(attack="revision of a formulation with no header row"):
                self.refused(con, REVISION_SQL, ("T-GHOST", 1, AT))
            self.assertEqual(self.snapshot(), before)
            # The next number in line is what the tool itself writes first, so SQLite may
            # accept it. Either the database refuses it, or the tool reports it.
            accepted = self.attempt(con, REVISION_SQL, (REF, 2, AT))
            if accepted:
                self.attempt(con, INGREDIENT_SQL, (REF, 2))
                with self.subTest(attack="a further revision on top of the unsealed one"):
                    self.refused(con, REVISION_SQL, (REF, 3, AT))
        finally:
            con.close()
        if accepted:
            self.rejected("HISTORY_INCONSISTENT", "show", "--formulation", REF)
            self.rejected("HISTORY_INCONSISTENT", "validate", "--formulation", REF)
            self.rejected("HISTORY_INCONSISTENT", "revise", "--formulation", REF,
                          "--set", "PU_BINDER=12kg", "--reason", "x")
            self.assertEqual(self.count("formulation_revision", "formulation_id = ?", (REF,)), 2)
        else:
            self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.events(), before[1])
        self.assertEqual(self.masses(self.show("T-OTHER")), {"EPDM": 100})
        out = self.ok("revise", "--formulation", "T-OTHER", "--set", "EPDM=101kg", "--reason", "untouched")
        self.assertEqual(out["revision"], 2)

    def test_06_the_formulation_header_is_immutable(self):
        self.ok("import-reference")
        before = self.snapshot()
        for foreign_keys in (False, True):
            con = self.connect(foreign_keys=foreign_keys)
            try:
                row = con.execute("SELECT formulation_id, schema_version, created_at FROM formulation").fetchone()
                attacks = [
                    ("UPDATE formulation SET created_at = '1999-01-01T00:00:00+00:00'", ()),
                    ("UPDATE formulation SET schema_version = schema_version", ()),
                    ("UPDATE formulation SET formulation_id = 'T-RENAMED'", ()),
                    ("UPDATE OR REPLACE formulation SET formulation_id = formulation_id", ()),
                    ("DELETE FROM formulation", ()),
                    ("INSERT OR REPLACE INTO formulation (formulation_id, schema_version, created_at) "
                     "VALUES (?, ?, ?)", row),
                    ("REPLACE INTO formulation (formulation_id, schema_version, created_at) "
                     "VALUES (?, ?, ?)", row),
                ]
                for sql, params in attacks:
                    with self.subTest(sql=sql, foreign_keys=foreign_keys):
                        self.refused(con, sql, params)
            finally:
                con.close()
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.count("formulation"), 1)
        self.create_ok(self.payload("T-NEW"))
        self.assertEqual(self.count("formulation"), 2)

    # ---- a database made before this turn -----------------------------------
    def test_07_an_older_database_is_refused_until_upgraded_and_keeps_its_data(self):
        names = sorted(p.name for p in (ROOT / "database" / "migrations").glob("*.sql"))
        self.assertEqual(names[:2], list(T2_MIGRATIONS))
        added = names[2:]
        self.assertTrue(added, "turn 3 adds its guards as a new migration; 0001 and 0002 are never edited")
        old_root = self.dir / "old-tree"
        shutil.copytree(ROOT, old_root, ignore=shutil.ignore_patterns(
            ".git", "__pycache__", "*.db", "tests", "*.pyc"))
        for path in (old_root / "database" / "migrations").iterdir():
            if path.name not in T2_MIGRATIONS:
                path.unlink()
        db = self.dir / "older.db"
        made = self.ok("init-db", db=db, root=old_root)
        self.assertEqual(made["applied_migrations"], list(T2_MIGRATIONS))
        self.ok("import-reference", db=db, root=old_root)
        self.ok("revise", "--formulation", REF, "--set", "PU_BINDER=12kg", "--reason", "made before the upgrade",
                db=db, root=old_root)
        old_view = (self.show(revision=1, db=db, root=old_root), self.show(revision=2, db=db, root=old_root),
                    self.events(db=db, root=old_root))
        raw = db.read_bytes()
        commands = [
            ("show", "--formulation", REF),
            ("validate", "--formulation", REF),
            ("audit",),
            ("import-reference",),
            ("create", "--file", self.raw_file(json.dumps(self.payload("T-OLD")))),
            ("revise", "--formulation", REF, "--set", "PU_BINDER=13kg", "--reason", "x"),
        ]
        for args in commands:
            with self.subTest(command=args[0]):
                self.rejected("DB_NOT_INITIALIZED", *args, db=db)
                self.assertEqual(db.read_bytes(), raw, "a refused command changed the database file")
        upgraded = self.ok("init-db", db=db)
        self.assertEqual(upgraded["applied_migrations"], added)
        self.assertEqual((self.show(revision=1, db=db), self.show(revision=2, db=db), self.events(db=db)), old_view)
        self.assertEqual(self.ok("init-db", db=db)["applied_migrations"], [])
        con = self.connect(db=db)
        try:
            self.refused(con, EVENT_SQL, ("REVISE_FORMULATION", REF, 1, AT))
            self.refused(con, "DELETE FROM formulation")
            self.refused(con, REVISION_SQL, (REF, 4, AT))
        finally:
            con.close()
        out = self.ok("revise", "--formulation", REF, "--set", "PU_BINDER=13kg", "--reason", "after the upgrade", db=db)
        self.assertEqual(out["revision"], 3)
        self.assertEqual(len(self.events(db=db)), 3)


if __name__ == "__main__":
    unittest.main()

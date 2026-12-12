"""RUBBERLAB material-registry contract, turn 5. Owner: Jarvis. Lanes: READ-ONLY.

Written 2026-12-12 from Jarvis's own probes of the turn-4 delivery (commit d9542ff), before any
fix existed. Every test drives the real command line in a temporary folder and attacks the
database file with plain SQL. All four tests are red on the turn-4 tree.
Never edit this file: a provably wrong assertion is a B row in QUESTIONS with proof.
Run from the project root:  C:\\Python312\\python.exe tests\\acceptance_t5\\run.py
"""
import hashlib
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
ACME, OTHER = "ACME Test Supplier", "Other Test Supplier"
AT = "2026-12-12T12:00:00+02:00"
ZEROS = "0" * 64
T4_MIGRATIONS = ("0001_init.sql", "0002_history_guards.sql", "0003_integrity_guards.sql")
REGISTRY = (("supplier", "supplier_id"), ("supplier_document", "document_id"),
            ("material_grade", "grade_id"), ("material_lot", "lot_id"))
GRADE_SQL = ("INSERT INTO material_grade (grade_id, family, supplier_id, grade_code, tds_document_id, created_at) "
             "VALUES (?, ?, ?, ?, ?, ?)")
LOT_SQL = "INSERT INTO material_lot (lot_id, grade_id, supplier_lot, created_at) VALUES (?, ?, ?, ?)"
DOC_SQL = ("INSERT INTO supplier_document (document_id, document_type, supplier_id, title, revision, file_path, "
           "sha256, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)")
SUPPLIER_SQL = "INSERT INTO supplier (supplier_id, name, created_at) VALUES (?, ?, ?)"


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


class MaterialRegistry(unittest.TestCase):
    maxDiff = None

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name)
        self.db = self.dir / "rubberlab.db"
        self.ok("init-db")

    # ---- helpers -----------------------------------------------------------
    def run_cli(self, cmd, args, db=None, root=None, cwd=None):
        """cwd: run the tool from another folder (the tree is then found through PYTHONPATH)."""
        tree = root if root is not None else ROOT
        env = base_env(PYTHONPATH=str(tree)) if cwd is not None else base_env()
        proc = subprocess.run(
            command([cmd, "--db", db if db is not None else self.db] + list(args)),
            cwd=str(cwd if cwd is not None else tree), env=env, capture_output=True, timeout=120)
        where = "%s %s -> exit %s\nstdout: %r\nstderr: %r" % (
            cmd, [str(a)[:80] for a in args], proc.returncode, proc.stdout[:600], proc.stderr[-600:])
        return proc, parse(proc.stdout), where

    def ok(self, cmd, *args, db=None, root=None, cwd=None):
        proc, body, where = self.run_cli(cmd, args, db, root, cwd)
        self.assertEqual(proc.returncode, 0, where)
        self.assertIsInstance(body, dict, where)
        self.assertIs(body.get("ok"), True, where)
        return body

    def rejected(self, code, cmd, *args, db=None, root=None, cwd=None):
        proc, body, where = self.run_cli(cmd, args, db, root, cwd)
        self.assertNotIn(b"Traceback", proc.stderr, where)
        self.assertEqual(proc.returncode, 2, where)
        self.assertIsInstance(body, dict, where)
        self.assertIs(body.get("ok"), False, where)
        self.assertEqual((body.get("error") or {}).get("code"), code, where)
        return body

    def show(self, db=None, root=None):
        return self.ok("show", "--formulation", REF, db=db, root=root)["formulation"]

    def events(self, db=None, root=None):
        return self.ok("audit", db=db, root=root)["events"]

    def sheet(self):
        path = self.dir / "sheet.pdf"
        if not path.exists():
            path.write_bytes(b"%PDF-1.4 illustrative sheet, not a real supplier document")
        return path

    def doc_args(self, doc_id, supplier=ACME, kind="TDS", title="Illustrative sheet", revision="A", file=None):
        return ["add-document", "--doc-id", doc_id, "--type", kind, "--supplier", supplier,
                "--title", title, "--revision", revision, "--file", file if file is not None else self.sheet()]

    def grade_args(self, grade_id, code, supplier=ACME, doc_id="D-A", family="EPDM"):
        return ["add-grade", "--grade-id", grade_id, "--family", family, "--supplier", supplier,
                "--grade-code", code, "--tds-doc", doc_id]

    def lot_args(self, lot_id, grade_id, supplier_lot):
        return ["add-lot", "--lot-id", lot_id, "--grade-id", grade_id, "--supplier-lot", supplier_lot]

    def connect(self, db=None, foreign_keys=False):
        con = sqlite3.connect(str(db if db is not None else self.db))
        if foreign_keys:
            con.execute("PRAGMA foreign_keys = ON")
        return con

    def registry(self, db=None):
        """Every row of the four registry tables."""
        con = self.connect(db)
        try:
            return {table: con.execute("SELECT * FROM %s ORDER BY %s" % (table, key)).fetchall()
                    for table, key in REGISTRY}
        finally:
            con.close()

    def supplier_id(self, name, db=None):
        con = self.connect(db)
        try:
            row = con.execute("SELECT supplier_id FROM supplier WHERE name = ?", (name,)).fetchone()
        finally:
            con.close()
        self.assertIsNotNone(row, "no supplier row for %r" % name)
        return row[0]

    def refused(self, con, sql, params=()):
        """The database itself must refuse the statement. An accepted one is rolled back, so one
        hole never hides the next."""
        accepted = True
        try:
            con.execute(sql, params)
        except sqlite3.DatabaseError:
            accepted = False
        finally:
            con.rollback()
        self.assertFalse(accepted, "the database accepted: %s %r" % (sql, params))

    def two_suppliers(self, db=None, root=None):
        """D-A, G-1 (code X1), L-1 (lot S1) at ACME; D-B, G-2 (code X1), L-2 (lot S1) at OTHER."""
        self.ok(*self.doc_args("D-A", ACME), db=db, root=root)
        self.ok(*self.doc_args("D-B", OTHER), db=db, root=root)
        self.ok(*self.grade_args("G-1", "X1"), db=db, root=root)
        self.ok(*self.grade_args("G-2", "X1", supplier=OTHER, doc_id="D-B"), db=db, root=root)
        self.ok(*self.lot_args("L-1", "G-1", "S1"), db=db, root=root)
        self.ok(*self.lot_args("L-2", "G-2", "S1"), db=db, root=root)

    # ---- one physical thing, one registry row --------------------------------
    def test_01_one_supplier_code_is_one_grade_and_one_supplier_lot_is_one_lot(self):
        """Allowed, and pinned by two_suppliers: the same grade code at another supplier, the same
        supplier lot number under another grade."""
        self.two_suppliers()
        self.ok(*self.grade_args("G-3", "X2"))
        self.ok(*self.lot_args("L-3", "G-1", "S2"))
        before = self.registry()
        with self.subTest(case="the same supplier and grade code under a second grade id"):
            self.rejected("DUPLICATE_GRADE", *self.grade_args("G-1B", "X1"))
        with self.subTest(case="the same supplier and grade code in another family"):
            self.rejected("DUPLICATE_GRADE", *self.grade_args("G-1C", "X1", family="SBR"))
        with self.subTest(case="the same grade and supplier lot under a second lot id"):
            self.rejected("DUPLICATE_LOT", *self.lot_args("L-1B", "G-1", "S1"))
        with self.subTest(case="precedence: a known id is ALREADY_EXISTS first"):
            self.rejected("ALREADY_EXISTS", *self.grade_args("G-1", "X1"))
            self.rejected("ALREADY_EXISTS", *self.lot_args("L-1", "G-1", "S1"))
        with self.subTest(case="precedence: SUPPLIER_MISMATCH before DUPLICATE_GRADE"):
            self.rejected("SUPPLIER_MISMATCH", *self.grade_args("G-9", "X1", supplier=OTHER, doc_id="D-A"))
        self.assertEqual(self.registry(), before)
        acme = self.supplier_id(ACME)
        for fk in (True, False):
            con = self.connect(foreign_keys=fk)
            try:
                with self.subTest(sql="a second grade row for the same supplier code", foreign_keys=fk):
                    self.refused(con, GRADE_SQL, ("G-SQL", "EPDM", acme, "X1", "D-A", AT))
                with self.subTest(sql="a second lot row for the same supplier lot", foreign_keys=fk):
                    self.refused(con, LOT_SQL, ("L-SQL", "G-1", "S1", AT))
            finally:
                con.close()
        self.assertEqual(self.registry(), before)
        self.ok(*self.grade_args("G-4", "X3"))
        self.ok(*self.lot_args("L-4", "G-4", "S1"))

    # ---- a document row says what it is and where it is ----------------------
    def test_02_a_document_needs_a_real_title_and_revision_and_keeps_an_absolute_path(self):
        before = self.registry()
        blanks = [("", "A"), ("   ", "A"), (" T", "A"), ("T ", "A"), ("T", ""), ("T", "  "), ("T", " A"), ("T", "A ")]
        for n, (title, revision) in enumerate(blanks):
            with self.subTest(title=title, revision=revision):
                self.rejected("INVALID_ID", *self.doc_args("D-%d" % n, title=title, revision=revision))
        self.assertEqual(self.registry(), before, "a refused document stored something (a supplier row counts)")

        self.ok(*self.doc_args("D-OK", title="Technical data sheet, rev 2 (EN)", revision="2026-01 A"))
        elsewhere = self.dir / "some other folder"
        elsewhere.mkdir()
        rel = elsewhere / "rel sheet.pdf"
        rel.write_bytes(b"%PDF-1.4 a file named relative to the folder the tool is run from")
        self.ok(*self.doc_args("D-REL", kind="SDS", file="rel sheet.pdf"), cwd=elsewhere)
        con = self.connect()
        try:
            rows = dict((r[0], (r[1], r[2])) for r in con.execute(
                "SELECT document_id, file_path, sha256 FROM supplier_document"))
        finally:
            con.close()
        self.assertEqual(set(rows), {"D-OK", "D-REL"})
        for doc_id, real in (("D-OK", self.sheet()), ("D-REL", rel)):
            with self.subTest(document=doc_id):
                stored, digest = rows[doc_id]
                self.assertTrue(os.path.isabs(stored), "stored path is not absolute: %r" % stored)
                self.assertTrue(os.path.samefile(stored, real), "stored path %r is not %s" % (stored, real))
                self.assertEqual(digest, hashlib.sha256(real.read_bytes()).hexdigest())

    # ---- the registry is as immutable as the history -------------------------
    def test_03_registry_rows_cannot_be_changed_deleted_or_replaced_with_sql(self):
        self.ok("import-reference")
        self.two_suppliers()
        self.ok("revise", "--formulation", REF, "--grade", "EPDM=G-1", "--lot", "EPDM=L-1",
                "--reason", "identify EPDM")
        before = (self.registry(), self.show(), self.ok("validate", "--formulation", REF))
        other = self.supplier_id(OTHER)
        attacks = [
            ("grade: family", "UPDATE material_grade SET family = 'SBR' WHERE grade_id = 'G-1'", ()),
            ("grade: approval", "UPDATE material_grade SET approval_status = 'APPROVED_FOR_PRODUCTION', "
                                "data_quality = 'VERIFIED' WHERE grade_id = 'G-1'", ()),
            ("grade: supplier", "UPDATE material_grade SET supplier_id = ? WHERE grade_id = 'G-1'", (other,)),
            ("grade: code", "UPDATE material_grade SET grade_code = 'ZZ' WHERE grade_id = 'G-1'", ()),
            ("grade: tds", "UPDATE material_grade SET tds_document_id = 'D-B' WHERE grade_id = 'G-1'", ()),
            ("lot: grade", "UPDATE material_lot SET grade_id = 'G-2' WHERE lot_id = 'L-1'", ()),
            ("lot: supplier lot", "UPDATE material_lot SET supplier_lot = 'ZZ' WHERE lot_id = 'L-2'", ()),
            ("document: hash", "UPDATE supplier_document SET sha256 = ? WHERE document_id = 'D-A'", (ZEROS,)),
            ("document: type", "UPDATE supplier_document SET document_type = 'COA' WHERE document_id = 'D-A'", ()),
            ("document: supplier", "UPDATE supplier_document SET supplier_id = ? WHERE document_id = 'D-A'", (other,)),
            ("document: path", "UPDATE supplier_document SET file_path = 'elsewhere.pdf' WHERE document_id = 'D-A'", ()),
            ("supplier: name", "UPDATE supplier SET name = 'Someone Else' WHERE name = ?", (ACME,)),
            ("delete: a lot a revision uses", "DELETE FROM material_lot WHERE lot_id = 'L-1'", ()),
            ("delete: a lot nothing uses", "DELETE FROM material_lot WHERE lot_id = 'L-2'", ()),
            ("delete: a grade a revision uses", "DELETE FROM material_grade WHERE grade_id = 'G-1'", ()),
            ("delete: a document", "DELETE FROM supplier_document WHERE document_id = 'D-A'", ()),
            ("delete: a supplier", "DELETE FROM supplier WHERE name = ?", (OTHER,)),
            ("replace: a grade", "INSERT OR REPLACE INTO material_grade (grade_id, family, supplier_id, grade_code, "
                                 "tds_document_id, created_at) VALUES ('G-1', 'SBR', ?, 'ZZ', 'D-B', ?)", (other, AT)),
            ("replace: a lot", "REPLACE INTO material_lot (lot_id, grade_id, supplier_lot, created_at) "
                               "VALUES ('L-1', 'G-2', 'ZZ', ?)", (AT,)),
            ("replace: a document", "INSERT OR REPLACE INTO supplier_document (document_id, document_type, supplier_id, "
                                    "title, revision, file_path, sha256, created_at) "
                                    "VALUES ('D-A', 'COA', ?, 'x', 'x', 'x', ?, ?)", (other, ZEROS, AT)),
            ("replace: a supplier, by name", "INSERT OR REPLACE INTO supplier (supplier_id, name, created_at) "
                                             "VALUES ('S-NEW', ?, ?)", (ACME, AT)),
            ("replace: a supplier, by id", "INSERT OR REPLACE INTO supplier (supplier_id, name, created_at) "
                                           "VALUES (?, 'Renamed', ?)", (other, AT)),
        ]
        for fk in (True, False):
            con = self.connect(foreign_keys=fk)
            try:
                for name, sql, params in attacks:
                    with self.subTest(attack=name, foreign_keys=fk):
                        self.refused(con, sql, params)
            finally:
                con.close()
        self.assertEqual((self.registry(), self.show(), self.ok("validate", "--formulation", REF)), before)
        # the tool itself still registers and uses new rows
        self.ok(*self.doc_args("D-C", kind="COA"))
        self.ok(*self.grade_args("G-3", "X2"))
        self.ok(*self.lot_args("L-3", "G-3", "S1"))
        out = self.ok("revise", "--formulation", REF, "--grade", "EPDM=G-3", "--lot", "EPDM=L-3",
                      "--reason", "another EPDM grade")
        self.assertEqual(out["revision"], 3)

    # ---- upgrade path ---------------------------------------------------------
    def test_04_a_turn_4_database_is_refused_until_upgraded_and_keeps_its_registry(self):
        names = sorted(p.name for p in (ROOT / "database" / "migrations").glob("*.sql"))
        self.assertEqual(names[:3], list(T4_MIGRATIONS))
        added = names[3:]
        self.assertTrue(added, "turn 5 adds its guards as a new migration; 0001 to 0003 are never edited")
        old_root = self.dir / "old-tree"
        shutil.copytree(ROOT, old_root, ignore=shutil.ignore_patterns(
            ".git", "__pycache__", "*.db", "tests", "*.pyc"))
        for path in (old_root / "database" / "migrations").iterdir():
            if path.name not in T4_MIGRATIONS:
                path.unlink()
        db = self.dir / "older.db"
        made = self.ok("init-db", db=db, root=old_root)
        self.assertEqual(made["applied_migrations"], list(T4_MIGRATIONS))
        self.ok("import-reference", db=db, root=old_root)
        self.two_suppliers(db=db, root=old_root)
        self.ok("revise", "--formulation", REF, "--grade", "EPDM=G-1", "--lot", "EPDM=L-1",
                "--reason", "made before the upgrade", db=db, root=old_root)
        # what the turn-4 tool could leave behind: a second grade for one supplier code, a second
        # lot for one supplier lot, a document with no title
        acme = self.supplier_id(ACME, db)
        con = self.connect(db)
        try:
            con.execute(GRADE_SQL, ("G-OLD", "EPDM", acme, "X1", "D-A", AT))
            con.execute(LOT_SQL, ("L-OLD", "G-1", "S1", AT))
            con.execute(DOC_SQL, ("D-OLD", "TDS", acme, "", "", "old.pdf", ZEROS, AT))
            con.commit()
        finally:
            con.close()
        old_view = (self.registry(db), self.show(db=db, root=old_root), self.events(db=db, root=old_root))
        raw = db.read_bytes()
        commands = [
            ("show", "--formulation", REF),
            ("validate", "--formulation", REF),
            ("audit",),
            tuple(self.doc_args("D-N")),
            tuple(self.grade_args("G-N", "X9")),
            tuple(self.lot_args("L-N", "G-1", "S9")),
            ("revise", "--formulation", REF, "--set", "PU_BINDER=13kg", "--reason", "x"),
        ]
        for args in commands:
            with self.subTest(command=args[0]):
                self.rejected("DB_NOT_INITIALIZED", *args, db=db)
                self.assertEqual(db.read_bytes(), raw, "a refused command changed the database file")
        upgraded = self.ok("init-db", db=db)
        self.assertEqual(upgraded["applied_migrations"], added)
        self.assertEqual((self.registry(db), self.show(db=db), self.events(db=db)), old_view,
                         "the upgrade keeps every row, the old duplicates and the untitled document included")
        self.assertEqual(self.ok("init-db", db=db)["applied_migrations"], [])
        con = self.connect(db)
        try:
            self.refused(con, "UPDATE material_grade SET family = 'SBR' WHERE grade_id = 'G-OLD'")
            self.refused(con, "DELETE FROM material_lot WHERE lot_id = 'L-OLD'")
            self.refused(con, "UPDATE supplier_document SET title = 'x' WHERE document_id = 'D-OLD'")
            self.refused(con, GRADE_SQL, ("G-SQL", "EPDM", acme, "X1", "D-A", AT))
        finally:
            con.close()
        self.rejected("DUPLICATE_GRADE", *self.grade_args("G-NEW", "X1"), db=db)
        self.rejected("DUPLICATE_LOT", *self.lot_args("L-NEW", "G-1", "S1"), db=db)
        self.ok(*self.grade_args("G-NEW", "X2"), db=db)
        self.ok(*self.lot_args("L-NEW", "G-NEW", "S1"), db=db)
        out = self.ok("revise", "--formulation", REF, "--grade", "EPDM=G-NEW", "--lot", "EPDM=L-NEW",
                      "--reason", "after the upgrade", db=db)
        self.assertEqual(out["revision"], 3)


if __name__ == "__main__":
    unittest.main()

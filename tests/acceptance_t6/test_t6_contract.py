"""RUBBERLAB evidence-chain contract, turn 6. Owner: Jarvis. Lanes: READ-ONLY.

Written 2026-12-12 from Jarvis's own reading and probes of the turn-5 delivery (commit 00fe006),
before any fix existed. Every test drives the real command line in a temporary folder and attacks
the database file with plain SQL. All five tests are red on the turn-5 tree.
Never edit this file: a provably wrong assertion is a B row in QUESTIONS with proof.
Run from the project root:  C:\\Python312\\python.exe tests\\acceptance_t6\\run.py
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
T5_MIGRATIONS = ("0001_init.sql", "0002_history_guards.sql", "0003_integrity_guards.sql",
                 "0004_registry_guards.sql")
REGISTRY = (("supplier", "supplier_id"), ("supplier_document", "document_id"),
            ("material_grade", "grade_id"), ("material_lot", "lot_id"))
GRADE_SQL = ("INSERT INTO material_grade (grade_id, family, supplier_id, grade_code, tds_document_id, "
             "sds_document_id, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)")
LOT_SQL = ("INSERT INTO material_lot (lot_id, grade_id, supplier_lot, coa_document_id, created_at) "
           "VALUES (?, ?, ?, ?, ?)")
DOC_SQL = ("INSERT INTO supplier_document (document_id, document_type, supplier_id, title, revision, file_path, "
           "sha256, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)")
DOC_KEYS = ("doc_id", "type", "supplier", "title", "revision", "file_path", "sha256")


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


class EvidenceChain(unittest.TestCase):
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

    def file(self, name):
        """An illustrative file, its content different for every name."""
        path = self.dir / name
        if not path.exists():
            path.write_bytes(("%%PDF-1.4 illustrative sheet %s, not a real supplier document" % name).encode("ascii"))
        return path

    def doc_args(self, doc_id, supplier=ACME, kind="TDS", title="Illustrative sheet", revision="A", file=None):
        return ["add-document", "--doc-id", doc_id, "--type", kind, "--supplier", supplier,
                "--title", title, "--revision", revision,
                "--file", file if file is not None else self.file(doc_id + ".pdf")]

    def grade_args(self, grade_id, code, supplier=ACME, tds="T-A", family="EPDM", sds=None):
        args = ["add-grade", "--grade-id", grade_id, "--family", family, "--supplier", supplier,
                "--grade-code", code, "--tds-doc", tds]
        return args + (["--sds-doc", sds] if sds is not None else [])

    def lot_args(self, lot_id, grade_id, supplier_lot, coa=None):
        args = ["add-lot", "--lot-id", lot_id, "--grade-id", grade_id, "--supplier-lot", supplier_lot]
        return args + (["--coa-doc", coa] if coa is not None else [])

    def six_documents(self, db=None, root=None):
        """T-A (TDS), S-A (SDS), C-A (COA) at ACME; T-B, S-B, C-B at OTHER."""
        for suffix, supplier in (("A", ACME), ("B", OTHER)):
            for letter, kind in (("T", "TDS"), ("S", "SDS"), ("C", "COA")):
                self.ok(*self.doc_args("%s-%s" % (letter, suffix), supplier, kind), db=db, root=root)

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

    def links(self, db=None):
        """grade id -> its SDS document, lot id -> its COA document."""
        con = self.connect(db)
        try:
            found = dict(con.execute("SELECT grade_id, sds_document_id FROM material_grade"))
            found.update(dict(con.execute("SELECT lot_id, coa_document_id FROM material_lot")))
            return found
        finally:
            con.close()

    def stored_documents(self, db=None):
        """What the database holds for every document, in the shape verify-documents must report."""
        con = self.connect(db)
        try:
            rows = con.execute(
                "SELECT d.document_id, d.document_type, s.name, d.title, d.revision, d.file_path, d.sha256 "
                "FROM supplier_document d JOIN supplier s ON s.supplier_id = d.supplier_id").fetchall()
        finally:
            con.close()
        return {row[0]: dict(zip(DOC_KEYS, row)) for row in rows}

    def expected_documents(self, statuses, db=None):
        stored = self.stored_documents(db)
        self.assertEqual(sorted(stored), sorted(statuses))
        return [dict(stored[doc_id], status=statuses[doc_id]) for doc_id in sorted(stored)]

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

    def accepted(self, con, sql, params=()):
        """An honest statement must still pass the guards. It is rolled back either way."""
        problem = None
        try:
            con.execute(sql, params)
        except sqlite3.DatabaseError as exc:
            problem = exc
        finally:
            con.rollback()
        self.assertIsNone(problem, "the database refused an honest row: %s %r" % (sql, params))

    # ---- a grade carries its safety sheet, a lot its certificate --------------
    def test_01_a_grade_can_carry_its_safety_sheet_and_a_lot_its_certificate(self):
        self.six_documents()
        self.ok(*self.grade_args("G-1", "X1", sds="S-A"))
        self.ok(*self.grade_args("G-2", "X2"))
        self.ok(*self.grade_args("G-B", "X1", supplier=OTHER, tds="T-B", sds="S-B"))
        self.ok(*self.lot_args("L-1", "G-1", "S1", coa="C-A"))
        self.ok(*self.lot_args("L-2", "G-1", "S2"))
        self.ok(*self.lot_args("L-B", "G-B", "S1", coa="C-B"))
        self.assertEqual(self.links(), {"G-1": "S-A", "G-2": None, "G-B": "S-B",
                                        "L-1": "C-A", "L-2": None, "L-B": "C-B"})
        before = self.registry()
        cases = [
            ("UNKNOWN_DOCUMENT", "an SDS that is not registered", self.grade_args("G-90", "Y0", sds="NOPE")),
            ("UNKNOWN_DOCUMENT", "a COA that is not registered", self.lot_args("L-90", "G-1", "Y0", coa="NOPE")),
            ("DOCUMENT_TYPE_MISMATCH", "a TDS given as the SDS", self.grade_args("G-91", "Y1", sds="T-A")),
            ("DOCUMENT_TYPE_MISMATCH", "a COA given as the SDS", self.grade_args("G-92", "Y2", sds="C-A")),
            ("DOCUMENT_TYPE_MISMATCH", "an SDS given as the COA", self.lot_args("L-91", "G-1", "Y1", coa="S-A")),
            ("DOCUMENT_TYPE_MISMATCH", "a TDS given as the COA", self.lot_args("L-92", "G-1", "Y2", coa="T-A")),
            ("SUPPLIER_MISMATCH", "the SDS of another supplier", self.grade_args("G-93", "Y3", sds="S-B")),
            ("SUPPLIER_MISMATCH", "the COA of another supplier", self.lot_args("L-93", "G-1", "Y3", coa="C-B")),
            ("INVALID_ID", "an empty SDS id", self.grade_args("G-94", "Y4", sds="")),
            ("INVALID_ID", "a padded SDS id", self.grade_args("G-95", "Y5", sds=" S-A")),
            ("INVALID_ID", "a blank SDS id", self.grade_args("G-96", "Y6", sds="  ")),
            ("INVALID_ID", "an empty COA id", self.lot_args("L-94", "G-1", "Y4", coa="")),
            ("INVALID_ID", "a padded COA id", self.lot_args("L-95", "G-1", "Y5", coa="C-A ")),
        ]
        for code, name, args in cases:
            with self.subTest(case=name):
                self.rejected(code, *args)
        self.assertEqual(self.registry(), before, "a refused grade or lot stored something")
        self.ok(*self.grade_args("G-90", "Y0", sds="S-A"))
        self.ok(*self.lot_args("L-90", "G-90", "Y0", coa="C-A"))

    # ---- the database refuses a row tied to the wrong document ---------------
    def test_02_the_database_refuses_a_grade_or_lot_tied_to_the_wrong_document(self):
        self.six_documents()
        self.ok(*self.grade_args("G-1", "X1"))
        self.ok(*self.lot_args("L-1", "G-1", "S1"))
        before = self.registry()
        acme = self.supplier_id(ACME)
        attacks = [
            ("grade: the TDS link points at an SDS", GRADE_SQL, ("G-S1", "EPDM", acme, "Y1", "S-A", None, AT)),
            ("grade: the TDS link points at a COA", GRADE_SQL, ("G-S2", "EPDM", acme, "Y2", "C-A", None, AT)),
            ("grade: the TDS of another supplier", GRADE_SQL, ("G-S3", "EPDM", acme, "Y3", "T-B", None, AT)),
            ("grade: a TDS that does not exist", GRADE_SQL, ("G-S4", "EPDM", acme, "Y4", "NOPE", None, AT)),
            ("grade: the SDS link points at a TDS", GRADE_SQL, ("G-S5", "EPDM", acme, "Y5", "T-A", "T-A", AT)),
            ("grade: the SDS link points at a COA", GRADE_SQL, ("G-S6", "EPDM", acme, "Y6", "T-A", "C-A", AT)),
            ("grade: the SDS of another supplier", GRADE_SQL, ("G-S7", "EPDM", acme, "Y7", "T-A", "S-B", AT)),
            ("grade: an SDS that does not exist", GRADE_SQL, ("G-S8", "EPDM", acme, "Y8", "T-A", "NOPE", AT)),
            ("lot: the COA link points at a TDS", LOT_SQL, ("L-S1", "G-1", "Z1", "T-A", AT)),
            ("lot: the COA link points at an SDS", LOT_SQL, ("L-S2", "G-1", "Z2", "S-A", AT)),
            ("lot: the COA of another supplier", LOT_SQL, ("L-S3", "G-1", "Z3", "C-B", AT)),
            ("lot: a COA that does not exist", LOT_SQL, ("L-S4", "G-1", "Z4", "NOPE", AT)),
        ]
        honest = [
            ("grade with its TDS and SDS", GRADE_SQL, ("G-V1", "EPDM", acme, "V1", "T-A", "S-A", AT)),
            ("grade with a TDS and no SDS", GRADE_SQL, ("G-V2", "SBR", acme, "V2", "T-A", None, AT)),
            ("lot with its COA", LOT_SQL, ("L-V1", "G-1", "V1", "C-A", AT)),
            ("lot with no COA", LOT_SQL, ("L-V2", "G-1", "V2", None, AT)),
        ]
        for fk in (True, False):
            con = self.connect(foreign_keys=fk)
            try:
                for name, sql, params in attacks:
                    with self.subTest(attack=name, foreign_keys=fk):
                        self.refused(con, sql, params)
                for name, sql, params in honest:
                    with self.subTest(honest=name, foreign_keys=fk):
                        self.accepted(con, sql, params)
            finally:
                con.close()
        self.assertEqual(self.registry(), before)
        self.ok(*self.grade_args("G-3", "X3"))
        self.ok(*self.lot_args("L-3", "G-3", "S1"))

    # ---- is the file still the one that was registered? ----------------------
    def test_03_verify_documents_tells_whether_each_file_is_still_the_registered_one(self):
        empty = self.ok("verify-documents")
        self.assertEqual(empty.get("documents"), [])
        self.assertEqual(empty.get("counts"), {"MATCH": 0, "CHANGED": 0, "MISSING": 0})
        files = dict((doc_id, self.file(doc_id + ".pdf")) for doc_id in ("D-1", "D-2", "D-3", "D-4"))
        self.ok(*self.doc_args("D-2"))
        self.ok(*self.doc_args("D-1", kind="SDS", title="Safety sheet (EN)", revision="2026-01 A"))
        self.ok(*self.doc_args("D-4", supplier=OTHER, kind="COA"))
        self.ok(*self.doc_args("D-3"))
        raw, events = self.db.read_bytes(), self.events()

        out = self.ok("verify-documents")
        self.assertEqual(out.get("documents"), self.expected_documents(
            {"D-1": "MATCH", "D-2": "MATCH", "D-3": "MATCH", "D-4": "MATCH"}))
        self.assertEqual(out.get("counts"), {"MATCH": 4, "CHANGED": 0, "MISSING": 0})
        for count in out["counts"].values():
            self.assertIsInstance(count, Decimal, "a count must be a JSON number")

        original = files["D-2"].read_bytes()
        files["D-2"].write_bytes(original[:-1] + (b"!" if original[-1:] != b"!" else b"?"))
        files["D-3"].unlink()
        files["D-4"].unlink()
        files["D-4"].mkdir()
        after = {"D-1": "MATCH", "D-2": "CHANGED", "D-3": "MISSING", "D-4": "MISSING"}
        out = self.ok("verify-documents")
        with self.subTest(case="one file changed, one deleted, one replaced by a folder"):
            self.assertEqual(out.get("documents"), self.expected_documents(after))
            self.assertEqual(out.get("counts"), {"MATCH": 1, "CHANGED": 1, "MISSING": 2})
        elsewhere = self.dir / "some other folder"
        elsewhere.mkdir()
        with self.subTest(case="the answer does not depend on the folder the tool is run from"):
            again = self.ok("verify-documents", cwd=elsewhere)
            self.assertEqual((again.get("documents"), again.get("counts")), (out.get("documents"), out.get("counts")))
        files["D-2"].write_bytes(original)
        with self.subTest(case="the original bytes are back"):
            back = self.ok("verify-documents")
            self.assertEqual(back.get("documents"), self.expected_documents(dict(after, **{"D-2": "MATCH"})))
            self.assertEqual(back.get("counts"), {"MATCH": 2, "CHANGED": 0, "MISSING": 2})
        self.assertEqual(self.db.read_bytes(), raw, "verify-documents changed the database file")
        self.assertEqual(self.events(), events)

    # ---- upgrade path ---------------------------------------------------------
    def test_04_a_turn_5_database_is_refused_until_upgraded_and_keeps_its_rows(self):
        names = sorted(p.name for p in (ROOT / "database" / "migrations").glob("*.sql"))
        self.assertEqual(names[:4], list(T5_MIGRATIONS))
        added = names[4:]
        self.assertTrue(added, "turn 6 adds its guards as a new migration; 0001 to 0004 are never edited")
        old_root = self.dir / "old-tree"
        shutil.copytree(ROOT, old_root, ignore=shutil.ignore_patterns(
            ".git", "__pycache__", "*.db", "tests", "*.pyc"))
        for path in (old_root / "database" / "migrations").iterdir():
            if path.name not in T5_MIGRATIONS:
                path.unlink()
        db = self.dir / "older.db"
        made = self.ok("init-db", db=db, root=old_root)
        self.assertEqual(made["applied_migrations"], list(T5_MIGRATIONS))
        self.ok("import-reference", db=db, root=old_root)
        self.six_documents(db=db, root=old_root)
        self.ok(*self.grade_args("G-1", "X1"), db=db, root=old_root)
        self.ok(*self.lot_args("L-1", "G-1", "S1"), db=db, root=old_root)
        self.ok("revise", "--formulation", REF, "--grade", "EPDM=G-1", "--lot", "EPDM=L-1",
                "--reason", "made before the upgrade", db=db, root=old_root)
        # what a turn-5 database could hold: a grade whose TDS link points at an SDS, a lot whose
        # COA link points at a TDS, and a document stored with a relative path
        elsewhere = self.dir / "some other folder"
        elsewhere.mkdir()
        rel = elsewhere / "rel sheet.pdf"
        rel.write_bytes(b"%PDF-1.4 a file named relative to the folder the tool is run from")
        acme = self.supplier_id(ACME, db)
        con = self.connect(db)
        try:
            con.execute(GRADE_SQL, ("G-OLD", "EPDM", acme, "OLD1", "S-A", None, AT))
            con.execute(LOT_SQL, ("L-OLD", "G-1", "OLD1", "T-A", AT))
            con.execute(DOC_SQL, ("D-REL", "TDS", acme, "Old sheet", "A", "rel sheet.pdf",
                                  hashlib.sha256(rel.read_bytes()).hexdigest(), AT))
            con.commit()
        finally:
            con.close()
        old_view = (self.registry(db), self.show(db=db, root=old_root), self.events(db=db, root=old_root))
        raw = db.read_bytes()
        commands = [
            ("show", "--formulation", REF),
            ("validate", "--formulation", REF),
            ("audit",),
            ("verify-documents",),
            tuple(self.doc_args("D-N")),
            tuple(self.grade_args("G-N", "X9", sds="S-A")),
            tuple(self.lot_args("L-N", "G-1", "S9", coa="C-A")),
            ("revise", "--formulation", REF, "--set", "PU_BINDER=13kg", "--reason", "x"),
        ]
        for args in commands:
            with self.subTest(command=args[0]):
                self.rejected("DB_NOT_INITIALIZED", *args, db=db)
                self.assertEqual(db.read_bytes(), raw, "a refused command changed the database file")
        upgraded = self.ok("init-db", db=db)
        self.assertEqual(upgraded["applied_migrations"], added)
        self.assertEqual((self.registry(db), self.show(db=db), self.events(db=db)), old_view,
                         "the upgrade keeps every row, the wrongly linked ones included")
        self.assertEqual(self.ok("init-db", db=db)["applied_migrations"], [])
        con = self.connect(db)
        try:
            self.refused(con, GRADE_SQL, ("G-SQL", "EPDM", acme, "Y1", "S-A", None, AT))
            self.refused(con, LOT_SQL, ("L-SQL", "G-1", "Z1", "T-A", AT))
            self.accepted(con, LOT_SQL, ("L-SQL", "G-OLD", "Z1", "C-A", AT))
        finally:
            con.close()
        statuses = dict((doc_id, "MATCH") for doc_id in ("T-A", "S-A", "C-A", "T-B", "S-B", "C-B"))
        statuses["D-REL"] = "MISSING"
        with self.subTest(case="a relative stored path is never looked up in the current folder"):
            out = self.ok("verify-documents", db=db, cwd=elsewhere)
            self.assertEqual(out.get("documents"), self.expected_documents(statuses, db))
            self.assertEqual(out.get("counts"), {"MATCH": 6, "CHANGED": 0, "MISSING": 1})
        self.rejected("DOCUMENT_TYPE_MISMATCH", *self.grade_args("G-NEW", "X2", sds="T-A"), db=db)
        self.ok(*self.grade_args("G-NEW", "X2", sds="S-A"), db=db)
        self.ok(*self.lot_args("L-NEW", "G-NEW", "S1", coa="C-A"), db=db)
        out = self.ok("revise", "--formulation", REF, "--grade", "EPDM=G-NEW", "--lot", "EPDM=L-NEW",
                      "--reason", "after the upgrade", db=db)
        self.assertEqual(out["revision"], 3)

    # ---- a read never waits for a writer --------------------------------------
    def test_05_every_read_answers_while_another_connection_holds_the_write_lock(self):
        self.ok("import-reference")
        self.ok(*self.doc_args("T-A"))
        reads = [
            ("show", "--formulation", REF),
            ("show", "--formulation", REF, "--revision", "1"),
            ("validate", "--formulation", REF),
            ("validate", "--formulation", REF, "--revision", "1"),
            ("audit",),
            ("verify-documents",),
        ]
        writer = sqlite3.connect(str(self.db), isolation_level=None)
        try:
            writer.execute("BEGIN IMMEDIATE")
            writer.execute("INSERT INTO supplier (supplier_id, name, created_at) VALUES ('S-LOCK', 'Not committed', ?)",
                           (AT,))
            locked = []
            for args in reads:
                with self.subTest(read=" ".join(args), lock="held"):
                    locked.append(self.ok(*args))
            writer.execute("ROLLBACK")
        finally:
            writer.close()
        self.assertEqual(len(locked), len(reads), "a read did not answer while the write lock was held")
        for args, seen in zip(reads, locked):
            with self.subTest(read=" ".join(args), lock="released"):
                self.assertEqual(self.ok(*args), seen, "the read saw a row that was never committed")


if __name__ == "__main__":
    unittest.main()

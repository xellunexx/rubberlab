"""RUBBERLAB read-consistency and edge contract, turn 4. Owner: Jarvis. Lanes: READ-ONLY.

Written 2026-12-11 from Jarvis's own probes of the turn-3 delivery, before any fix existed.
Every test drives the real command line in a temporary folder. Tests 01 and 02 are red on
the turn-3 tree; test 03 is green there and pins a rule the turn-3 contract did not reach.
Never edit this file: a provably wrong assertion is a B row in QUESTIONS with proof.
Run from the project root:  C:\\Python312\\python.exe tests\\acceptance_t4\\run.py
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
BIG = "1e1000000000000000000"   # one digit more than the decimal module can hold as an exponent
EPDM_100 = '{"family":"EPDM","amount":"100","unit":"kg"}'
WRITER_WAIT_SECONDS = 4
MAX_STATEMENTS = 60

# Runs one command of the tool in this process and starts one honest `revise` in a second
# process right before the tool's SQL statement number <at>. It knows nothing about the tool
# except that it talks to SQLite through the standard sqlite3 module.
HARNESS = r'''
import os
import runpy
import sqlite3
import subprocess
import sys

sys.dont_write_bytecode = True
at, wait, out_path, state_path, n_writer = int(sys.argv[1]), float(sys.argv[2]), sys.argv[3], sys.argv[4], int(sys.argv[5])
writer, reader = sys.argv[6:6 + n_writer], sys.argv[6 + n_writer:]
state = {"n": 0, "depth": 0, "proc": None, "out": None}


def tick():
    if state["depth"]:
        return
    state["n"] += 1
    if state["n"] == at:
        state["out"] = open(out_path, "wb")
        state["proc"] = subprocess.Popen(writer, stdin=subprocess.DEVNULL, stdout=state["out"],
                                         stderr=subprocess.DEVNULL)
        try:
            state["proc"].wait(timeout=wait)
        except subprocess.TimeoutExpired:
            pass


def counted(method):
    def run(self, *args, **kwargs):
        tick()
        state["depth"] += 1
        try:
            return method(self, *args, **kwargs)
        finally:
            state["depth"] -= 1
    return run


class Cursor(sqlite3.Cursor):
    execute = counted(sqlite3.Cursor.execute)
    executemany = counted(sqlite3.Cursor.executemany)
    executescript = counted(sqlite3.Cursor.executescript)


class Connection(sqlite3.Connection):
    execute = counted(sqlite3.Connection.execute)
    executemany = counted(sqlite3.Connection.executemany)
    executescript = counted(sqlite3.Connection.executescript)

    def cursor(self, factory=Cursor):
        return super().cursor(factory)


real_connect = sqlite3.connect


def connect(*args, **kwargs):
    kwargs.setdefault("factory", Connection)
    return real_connect(*args, **kwargs)


sqlite3.connect = connect
sqlite3.dbapi2.connect = connect
sys.path.insert(0, os.getcwd())
sys.argv = ["rubberlab"] + reader
code = 0
try:
    runpy.run_module("rubberlab", run_name="__main__", alter_sys=True)
except SystemExit as exc:
    code = exc.code if isinstance(exc.code, int) else (0 if exc.code is None else 1)
finally:
    sys.stdout.flush()
    if state["proc"] is not None:
        try:
            state["proc"].wait(timeout=120)
        except subprocess.TimeoutExpired:
            state["proc"].kill()
        state["out"].close()
    with open(state_path, "w", encoding="ascii") as fh:
        fh.write("%d %d" % (state["n"], 1 if state["proc"] is not None else 0))
sys.exit(code)
'''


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


class ReadsAndEdges(unittest.TestCase):
    maxDiff = None

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name)
        self.db = self.dir / "rubberlab.db"
        self._files = 0
        self.ok("init-db")

    # ---- helpers -----------------------------------------------------------
    def run_cli(self, cmd, args):
        proc = subprocess.run(command([cmd, "--db", self.db] + list(args)), cwd=str(ROOT), env=base_env(),
                              capture_output=True, timeout=120)
        where = "%s %s -> exit %s\nstdout: %r\nstderr: %r" % (
            cmd, [str(a)[:80] for a in args], proc.returncode, proc.stdout[:600], proc.stderr[-600:])
        return proc, parse(proc.stdout), where

    def ok(self, cmd, *args):
        proc, body, where = self.run_cli(cmd, args)
        self.assertEqual(proc.returncode, 0, where)
        self.assertIsInstance(body, dict, where)
        self.assertIs(body.get("ok"), True, where)
        return body

    def rejected(self, code, cmd, *args):
        proc, body, where = self.run_cli(cmd, args)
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

    def raw_file(self, text):
        self._files += 1
        path = self.dir / ("in-%d.json" % self._files)
        path.write_bytes(text.encode("utf-8"))
        return path

    def doc(self, fid, rows, basis='{"type":"RUBBER_MASS"}', extra=""):
        return '{"formulation_id":%s,"basis":%s,"ingredients":[%s]%s}' % (fid, basis, ",".join(rows), extra)

    def row(self, family, amount, unit):
        return '{"family":"%s","amount":"%s","unit":"%s"}' % (family, amount, unit)

    def count(self, table):
        con = sqlite3.connect(str(self.db))
        try:
            return con.execute("SELECT COUNT(*) FROM %s" % table).fetchone()[0]
        finally:
            con.close()

    # ---- an honest writer never makes a reader cry wolf ---------------------
    def test_01_a_read_during_an_honest_revise_never_reports_broken_history(self):
        """For every SQL statement a read command issues, one honest `revise` is committed by a
        second process right before that statement. The read must answer ok with one whole
        revision, old or new: never HISTORY_INCONSISTENT, never a mix."""
        self.ok("import-reference")
        harness = self.dir / "harness.py"
        harness.write_text(HARNESS, encoding="utf-8")
        binder = {1: self.masses(self.show())["PU_BINDER"]}
        latest = 1
        readers = [
            ("show", ("show", "--db", self.db, "--formulation", REF), None),
            ("validate", ("validate", "--db", self.db, "--formulation", REF), None),
            ("show --revision 1", ("show", "--db", self.db, "--formulation", REF, "--revision", "1"), 1),
        ]
        for label, reader, pinned in readers:
            statements = None
            for at in range(1, MAX_STATEMENTS + 1):
                value = 20 + latest
                out_path = self.dir / "writer.json"
                state_path = self.dir / "state.txt"
                for path in (out_path, state_path):
                    if path.exists():
                        path.unlink()
                writer = command(["revise", "--db", self.db, "--formulation", REF,
                                  "--set", "PU_BINDER=%dkg" % value, "--reason", "honest %d" % (latest + 1)])
                proc = subprocess.run(
                    [sys.executable, str(harness), str(at), str(WRITER_WAIT_SECONDS), str(out_path),
                     str(state_path), str(len(writer))] + writer + [str(a) for a in reader],
                    cwd=str(ROOT), env=base_env(), capture_output=True, timeout=300)
                where = "%s with an honest revise committed before its SQL statement %d -> exit %s\nstdout: %r\nstderr: %r" % (
                    label, at, proc.returncode, proc.stdout[:600], proc.stderr[-600:])
                self.assertTrue(state_path.is_file(), "the harness did not finish: " + where)
                seen, fired = (int(x) for x in state_path.read_text(encoding="ascii").split())
                body = parse(proc.stdout)
                with self.subTest(reader=label, before_statement=at):
                    self.assertEqual(proc.returncode, 0, where)
                    self.assertIsInstance(body, dict, where)
                    self.assertIs(body.get("ok"), True, where)
                    rec = body["formulation"] if "formulation" in body else body
                    allowed = (pinned,) if pinned else ((latest, latest + 1) if fired else (latest,))
                    self.assertIn(rec["revision"], allowed, where)
                    if "formulation" in body:
                        self.assertEqual(self.masses(rec)["PU_BINDER"],
                                         binder.get(rec["revision"], value), where)
                if not fired:
                    statements = seen
                    break
                wrote = parse(out_path.read_bytes())
                self.assertIsInstance(wrote, dict, "the honest revise printed no JSON: " + where)
                self.assertIs(wrote.get("ok"), True, "the honest revise itself failed: %r\n%s" % (wrote, where))
                latest += 1
                self.assertEqual(wrote.get("revision"), latest, where)
                binder[latest] = Decimal(value)
            self.assertIsNotNone(statements, "%s issued more than %d SQL statements" % (label, MAX_STATEMENTS))
            self.assertGreaterEqual(statements, 2, "the harness saw no SQL from %s: contract defect, B row" % label)
        rec = self.show()
        self.assertEqual(rec["revision"], latest)
        self.assertEqual(self.masses(rec)["PU_BINDER"], binder[latest])
        self.assertEqual([(e["type"], e["revision"]) for e in self.events()],
                         [("IMPORT_REFERENCE", 1)] + [("REVISE_FORMULATION", n) for n in range(2, latest + 1)])
        self.ok("validate", "--formulation", REF)

    # ---- a JSON number the decimal module cannot hold is still just a number -
    def test_02_a_json_number_beyond_decimal_gets_the_code_of_its_place(self):
        before = len(self.events())
        cases = [
            ("amount", "INVALID_AMOUNT",
             self.doc('"T-N1"', ['{"family":"EPDM","amount":%s,"unit":"kg"}' % BIG])),
            ("amount, negative", "INVALID_AMOUNT",
             self.doc('"T-N2"', ['{"family":"EPDM","amount":-%s,"unit":"kg"}' % BIG])),
            ("amount, E+ form", "INVALID_AMOUNT",
             self.doc('"T-N3"', ['{"family":"EPDM","amount":1E+1000000000000000000,"unit":"kg"}'])),
            ("amount, with a fraction", "INVALID_AMOUNT",
             self.doc('"T-N4"', ['{"family":"EPDM","amount":1.5e1000000000000000000,"unit":"kg"}'])),
            ("basis.rubber_mass_kg", "INVALID_AMOUNT",
             self.doc('"T-N5"', [EPDM_100], '{"type":"RUBBER_MASS","rubber_mass_kg":%s}' % BIG)),
            ("a field that is not allowed", "FORBIDDEN_FIELD",
             self.doc('"T-N6"', [EPDM_100], extra=',"note":%s' % BIG)),
            ("formulation_id", "INVALID_ID", self.doc(BIG, [EPDM_100])),
            ("family", "UNKNOWN_FAMILY",
             self.doc('"T-N7"', ['{"family":%s,"amount":"100","unit":"kg"}' % BIG])),
            ("the whole file", "INVALID_JSON", BIG),
        ]
        for name, code, text in cases:
            with self.subTest(place=name):
                self.rejected(code, "create", "--file", self.raw_file(text))
        for fid in ("T-N1", "T-N2", "T-N3", "T-N4", "T-N5", "T-N6", "T-N7"):
            self.rejected("NOT_FOUND", "show", "--formulation", fid)
        with self.subTest(case="unchanged: the same text as a string"):
            self.rejected("INVALID_AMOUNT", "create", "--file", self.raw_file(
                self.doc('"T-N8"', [self.row("EPDM", BIG, "kg")])))
        with self.subTest(case="unchanged: the largest exponent decimal can hold"):
            self.rejected("AMOUNT_OUT_OF_RANGE", "create", "--file", self.raw_file(
                self.doc('"T-N9"', ['{"family":"EPDM","amount":1e999999999999999999,"unit":"kg"}'])))
        with self.subTest(case="unchanged: a huge negative exponent"):
            self.rejected("AMOUNT_OUT_OF_RANGE", "create", "--file", self.raw_file(
                self.doc('"T-N10"', ['{"family":"EPDM","amount":1e-1000000000000000000,"unit":"kg"}'])))
        self.assertEqual(len(self.events()), before)
        self.assertEqual(self.count("formulation"), 0)
        self.ok("create", "--file", self.raw_file(self.doc('"T-N11"', [EPDM_100])))
        self.assertEqual(self.masses(self.show("T-N11")), {"EPDM": 100})

    # ---- a mass resolved from phr obeys 1E-28 <= m < 1E+28 kg on its own ----
    def test_03_a_phr_mass_below_the_range_is_refused_even_when_every_sum_fits(self):
        before = len(self.events())
        tiny_rubber = self.row("EPDM", "1e-20", "kg")
        for n, family in enumerate(("PIGMENT", "FILLER", "CATALYST", "ADDITIVE", "TPU", "PU_BINDER")):
            with self.subTest(family=family, case="1E-29 kg beside 1E-20 kg of rubber"):
                self.rejected("AMOUNT_OUT_OF_RANGE", "create", "--file", self.raw_file(
                    self.doc('"T-P0%d"' % n, [tiny_rubber, self.row(family, "1e-7", "phr")])))
                self.rejected("NOT_FOUND", "show", "--formulation", "T-P0%d" % n)
        with self.subTest(case="1E-29 kg beside 100 kg: range is judged before precision"):
            self.rejected("AMOUNT_OUT_OF_RANGE", "create", "--file", self.raw_file(
                self.doc('"T-P10"', [EPDM_100, self.row("PIGMENT", "1e-29", "phr")])))
        self.assertEqual(len(self.events()), before)
        self.assertEqual(self.count("formulation"), 0)

        self.ok("create", "--file", self.raw_file(
            self.doc('"T-P20"', [tiny_rubber, self.row("PIGMENT", "1e-6", "phr")])))
        self.assertEqual(self.masses(self.show("T-P20")),
                         {"EPDM": Decimal("1e-20"), "PIGMENT": Decimal("1e-28")})

        self.ok("create", "--file", self.raw_file(self.doc('"T-P30"', [tiny_rubber])))
        self.rejected("AMOUNT_OUT_OF_RANGE", "revise", "--formulation", "T-P30",
                      "--set", "PIGMENT=1e-7phr", "--reason", "x")
        rec = self.show("T-P30")
        self.assertEqual(rec["revision"], 1)
        self.assertEqual(self.masses(rec), {"EPDM": Decimal("1e-20")})
        out = self.ok("revise", "--formulation", "T-P30", "--set", "PIGMENT=1e-6phr", "--reason", "smallest")
        self.assertEqual(out["revision"], 2)
        self.assertEqual(self.masses(self.show("T-P30")),
                         {"EPDM": Decimal("1e-20"), "PIGMENT": Decimal("1e-28")})


if __name__ == "__main__":
    unittest.main()

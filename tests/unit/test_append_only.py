import sqlite3
import tempfile
import unittest
from pathlib import Path

from rubberlab.store import sqlite_store

# Written out on purpose: a list read from the triggers would miss the table whose trigger is gone.
APPEND_ONLY = [
    "audit_event",
    "compatibility_assessment",
    "cork_candidate",
    "cork_evidence",
    "cork_ledger_entry",
    "cork_ledger_setting",
    "cork_ledger_value",
    "cork_ledger_verdict",
    "formulation",
    "formulation_ingredient",
    "formulation_revision",
    "incoming_inspection",
    "laboratory_result",
    "laboratory_test",
    "material_grade",
    "material_lot",
    "material_property_value",
    "simulation_input_snapshot",
    "simulation_run",
    "supplier",
    "supplier_document",
]


class TestAppendOnlyTables(unittest.TestCase):
    """INSERT OR REPLACE must not overwrite a row in any table that has a no-delete trigger."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        db = Path(tmp.name) / "test.db"
        sqlite_store.init_db(db)
        self.con = sqlite_store._connect(db)
        self.addCleanup(self.con.close)

    def test_replace_cannot_overwrite_any_append_only_table(self):
        con = self.con
        triggers = con.execute(
            "SELECT name, tbl_name, upper(sql) AS sql FROM sqlite_master WHERE type = 'trigger'"
        ).fetchall()
        tables = sorted({t["tbl_name"] for t in triggers if "BEFORE DELETE" in t["sql"]})
        self.assertIn("laboratory_result", tables)

        # Synthetic rows, and no per-table insert guards: the delete trigger alone must hold.
        con.execute("PRAGMA foreign_keys = OFF")
        con.execute("PRAGMA ignore_check_constraints = ON")
        for t in triggers:
            if "BEFORE INSERT" in t["sql"]:
                con.execute(f"DROP TRIGGER {t['name']}")

        for table in tables:
            with self.subTest(table=table):
                info = con.execute(f"PRAGMA table_info({table})").fetchall()
                marks = ", ".join("?" for _ in info)
                original = [1 for _ in info]
                changed = [1 if col["pk"] else 2 for col in info]
                con.execute(f"INSERT INTO {table} VALUES ({marks})", original)
                before = [tuple(r) for r in con.execute(f"SELECT * FROM {table}")]

                with self.assertRaisesRegex(sqlite3.IntegrityError, "DELETE forbidden"):
                    con.execute(f"INSERT OR REPLACE INTO {table} VALUES ({marks})", changed)

                after = [tuple(r) for r in con.execute(f"SELECT * FROM {table}")]
                self.assertEqual(after, before)

    def test_every_history_table_refuses_update_and_delete(self):
        sql = {t["name"]: " ".join(t["sql"].upper().split()) for t in self.con.execute("SELECT name, sql FROM sqlite_master WHERE type = 'trigger'")}
        for table in APPEND_ONLY:
            for op in ("UPDATE", "DELETE"):
                with self.subTest(table=table, op=op):
                    self.assertTrue(any(f"BEFORE {op} ON {table.upper()} " in s for s in sql.values()))

    def test_negative_rowid_cannot_block_later_inserts(self):
        con = self.con
        con.execute("PRAGMA foreign_keys = OFF")
        con.execute("PRAGMA ignore_check_constraints = ON")
        for table in APPEND_ONLY:
            info = con.execute(f"PRAGMA table_info({table})").fetchall()
            if any(col["pk"] and col["type"] == "INTEGER" for col in info):
                continue
            names, marks = ", ".join(col["name"] for col in info), ", ".join("?" for _ in info)
            for t in con.execute("SELECT name FROM sqlite_master WHERE type = 'trigger' AND tbl_name = ? AND sql LIKE '%BEFORE INSERT%'", (table,)).fetchall():
                con.execute(f"DROP TRIGGER {t['name']}")
            with self.subTest(table=table), self.assertRaises(sqlite3.IntegrityError):
                con.execute(f"INSERT INTO {table} (rowid, {names}) VALUES (-1, {marks})", [1 for _ in info])

    def test_outside_program_cannot_overwrite_any_append_only_table(self):
        """Same promise without recursive_triggers, which is how other SQLite programs open the file."""
        con = self.con
        con.execute("PRAGMA recursive_triggers = OFF")
        con.execute("PRAGMA foreign_keys = OFF")
        con.execute("PRAGMA ignore_check_constraints = ON")
        triggers = con.execute(
            "SELECT name, tbl_name, sql FROM sqlite_master WHERE type = 'trigger'"
        ).fetchall()
        tables = APPEND_ONLY

        for table in tables:
            info = con.execute(f"PRAGMA table_info({table})").fetchall()
            names = [col["name"] for col in info]
            key = next(col["name"] for col in info if col["pk"])
            marks = ", ".join("?" for _ in info)
            inserts = [t for t in triggers if t["tbl_name"] == table and "BEFORE INSERT" in t["sql"].upper()]
            for t in inserts:
                con.execute(f"DROP TRIGGER {t['name']}")
            for n in (1, 2):
                con.execute(f"INSERT INTO {table} VALUES ({marks})", [n for _ in info])
            for t in inserts:
                # Only the guards come back: a rule about the row's content must not pass for protection.
                if "_no_overwrite" in t["name"] or "_no_replace" in t["name"]:
                    con.execute(t["sql"])
            before = [tuple(r) for r in con.execute(f"SELECT rowid, * FROM {table}")]

            attacks = {
                "same key": (
                    f"INSERT OR REPLACE INTO {table} VALUES ({marks})",
                    [1 if name == key else 9 for name in names],
                ),
                "same rowid": (
                    f"REPLACE INTO {table} (rowid, {', '.join(names)}) VALUES (1, {marks})",
                    [1 if name == key and col["type"] == "INTEGER" else 9 for name, col in zip(names, info)],
                ),
                "update onto another key": (f"UPDATE OR REPLACE {table} SET {key} = 1 WHERE {key} = 2", []),
                "update onto another rowid": (f"UPDATE OR REPLACE {table} SET rowid = 1 WHERE rowid = 2", []),
            }
            for name, (sql, args) in attacks.items():
                with self.subTest(table=table, attack=name):
                    con.execute("SAVEPOINT attack")
                    try:
                        with self.assertRaises(sqlite3.IntegrityError):
                            con.execute(sql, args)
                        after = [tuple(r) for r in con.execute(f"SELECT rowid, * FROM {table}")]
                        self.assertEqual(after, before)
                    finally:
                        con.execute("ROLLBACK TO attack")
                        con.execute("RELEASE attack")


if __name__ == "__main__":
    unittest.main()

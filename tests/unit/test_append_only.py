import sqlite3
import tempfile
import unittest
from pathlib import Path

from rubberlab.store import sqlite_store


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


if __name__ == "__main__":
    unittest.main()

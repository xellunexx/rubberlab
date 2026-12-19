# Changelog

## Unreleased

### Fixed

- `INSERT OR REPLACE` could overwrite rows in append-only tables through the store's connections, because SQLite
  skips delete triggers on `REPLACE` unless `recursive_triggers` is on. The store now turns it on for every writing
  connection. Six tables had no protection at all: `laboratory_result`, `material_property_value`,
  `compatibility_assessment`, `incoming_inspection`, `simulation_run`, `simulation_input_snapshot`. The other eight
  have `_no_replace` triggers, but those compare key columns only, so a `REPLACE` that names an existing `rowid` still
  got past several of them. No code in `rubberlab/` used `REPLACE` on these tables.

### Known limit

- The setting belongs to the connection. Another SQLite program that opens the database file can still overwrite
  append-only rows with `REPLACE` or `UPDATE OR REPLACE`, including in tables that have `_no_replace` triggers.

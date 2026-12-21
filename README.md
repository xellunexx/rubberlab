# RUBBERLAB — Digital Formulation Core (P0)

Local formulation core for rubber-flooring formulations (Python 3.12 stdlib + SQLite).
Stores immutable, audited revisions with exact 28-digit `Decimal` mass balance and unit-safe input.

## Commands

Run with `C:\Python312\python.exe -m rubberlab <command> --db <file> [...]`.
Every command emits one UTF-8 JSON object on stdout (`exit 0` on `"ok": true`; `exit 2` on rejected input/DB state; `exit 3` on `INTERNAL_ERROR`).

- `init-db --db <file>` — apply SQL migrations transactionally (idempotent).
- `import-reference --db <file>` — import `RL-EPDM-SBR-001` rev 1 (spec 0.2: 65 kg EPDM, 20 kg SBR, 15 kg recycled rubber, 10 kg PU binder; grades/lots `null`).
- `create --db <file> --file <json>` — create rev 1 from UTF-8 JSON (with or without BOM; `RUBBER_MASS` basis; units: `kg`, `g`, `t`, `lb`, `phr`, `fraction_of_rubber`).
- `show --db <file> --formulation <id> [--revision <n>]` — show latest or specified revision with recalculated mass balance and gates.
- `validate --db <file> --formulation <id> [--revision <n>]` — evaluate gates, `production_readiness`, and `blocking`.
- `revise --db <file> --formulation <id> [--set FAMILY=<num><unit>]... [--grade FAMILY=<id>]... [--lot FAMILY=<id>]... --reason <text>` — append a new revision and one audit event.
- `audit --db <file>` — list append-only audit events with local ISO 8601 timestamps.
- `add-document --db <file> --doc-id <id> --type TDS|SDS|COA --supplier <name> --title <t> --revision <r> --file <path>` — register a document with SHA-256 and its resolved absolute path.
- `add-grade --db <file> --grade-id <id> --family <fam> --supplier <name> --grade-code <code> --tds-doc <doc_id> [--sds-doc <doc_id>]` — register a grade (`QUARANTINED`, `UNKNOWN`) against a same-supplier TDS and optional SDS.
- `add-lot --db <file> --lot-id <id> --grade-id <id> --supplier-lot <lot> [--coa-doc <doc_id>]` — register a lot linked to a grade and optional same-supplier COA.
- `verify-documents --db <file>` — read-only check of all registered document files against stored SHA-256 (`MATCH`, `CHANGED`, `MISSING`).

### Cork ledger

Off unless `RUBBERLAB_ENABLE_CORK=1`. Run with `C:\Python312\python.exe -m rubberlab.cork <command> --db <file>`; same JSON and exit codes.

- `seed` — load the candidates and literature benchmarks (idempotent).
- `search --query <words>` — papers about the words, with DOI, year, and whether they are open or retracted (`null` is unknown). Needs no `--db`.
- `fetch --doi <doi> [--quote <text>]` — download an open paper, report where its text is stored and whether the quote is in it.
- `propose --agent <name> --file <json>` — add an entry. Every number needs evidence. Write it plainly (`250000`), or exactly as the source has it when it can be read in two ways (`1,037`). Name the source of a literature number in its sentence (`B03 reports 35.9 %`). Numbers we choose ourselves go in `settings`: `{"setting_code": "press_temperature", "value_text": "165", "unit": "°C"}` for a plan, plus `"batch_ref": "C9-1"` for what was really done (text in `tried`). Write the unit beside the number.
- `verdict --judge <name> --file <json>` — `ACCEPT`, `REJECT` or `NEEDS_EVIDENCE`, never on your own entry.
- `show [--pending | --entry <id>]` — accepted entries, ids waiting for a verdict, or one entry without its author. `number_labels` says for each number in the texts what it is: the tag, evidence, property and unit of its value row, or our setting, or that it has no value row (a target, a process fact or source text). A label with `check:` names what the judge should look at.

Research agents: start Claude Code in this folder with `RUBBERLAB_ENABLE_CORK=1` set and ask for a cork round (skill `cork-round`). The specialists only propose; the store checks the numbers, an independent `cork-judge` accepts or rejects, and people decide what costs money. `tests/cork_judge/exam.py` examines the judge; how is in the skill.

The web server has two read-only routes behind the same switch (404 when it is off; `cork_enabled` in `GET /api/v1/meta` tells a page without an error): `GET /api/v1/cork/ledger` gives the accepted entries as `show` does, and `GET /api/v1/cork/candidates` gives the candidates, targets, process facts and reviewed literature sources.

With the switch on, the web page has a tab "Корк" that shows these answers: what was tried, why it failed, what is next, ideas, and the targets with their sources. It only reads. Its browser test is `tests/ui/test_ui_cork.py` (needs Playwright).

For another page that shows them:

- Take what a number is from its row, not from the sentence in `number_labels`: `epistemic_tag` and `evidence.kind` in `values`. A literature number is `LITERATURE` and usually `PREDICTED`; only our own laboratory result is `MEASURED`. `settings` are our choices: planned without `batch_ref`, used with it. Targets are assumptions (`basis`).
- Show `number_labels` as a list under the text. They have no position, dashes are written as `-`, and those of `open_questions` are one list for all questions.
- A candidate has no state of its own; it follows from its accepted entries.
- `supersedes` names a corrected entry, which is no longer in the list.

## Hardening Error Codes

- `DB_NOT_INITIALIZED` — database file is missing, empty, or missing a migration (never creates or modifies the file).
- `DB_ERROR` — database path cannot be opened, is not a SQLite file, or timed out on lock.
- `INTERNAL_ERROR` — unexpected internal error (exit 3, JSON error object, no traceback on stderr).
- `INVALID_JSON` — unreadable, non-UTF-8, malformed, too deeply nested, or non-object JSON input file.
- `DUPLICATE_KEY` — any JSON object at any depth in `create --file` repeats a key.
- `INVALID_ID` — required or provided identifier (or document `--title` / `--revision`) is missing, empty, whitespace-only, or padded with whitespace.
- `INVALID_ARGUMENTS` — missing required CLI flag or invalid flag syntax/value.
- `DUPLICATE_FAMILY` — same family repeated in `create` ingredients or within `--set`, `--grade`, or `--lot`.
- `NO_CHANGES` — `revise` given no changes or producing ingredients equal to the latest revision.
- `BASIS_MISMATCH` — declared `basis.rubber_mass_kg` disagrees with the exact sum of mass-unit rubber rows.
- `NO_RUBBER` — formulation has no rubber-family row under a `RUBBER_MASS` basis.
- `AMOUNT_OUT_OF_RANGE` — any stored mass or mass sum is outside the exact range `1E-28 <= m < 1E+28` kg.
- `PRECISION_EXCEEDED` — a stored mass or mass sum cannot be represented exactly in 28 significant digits.
- `HISTORY_INCONSISTENT` — a formulation's revisions are not contiguous `1..N` or do not each have exactly one audit event.
- `DOCUMENT_TYPE_MISMATCH` — document referenced by `add-grade --tds-doc` is not of type `TDS`.
- `SUPPLIER_MISMATCH` — `--tds-doc` belongs to a different supplier than `add-grade --supplier`.
- `DUPLICATE_GRADE` — another grade already exists for the same supplier and `grade_code`.
- `DUPLICATE_LOT` — another lot already exists for the same `grade_id` and `supplier_lot`.

## What Is BLOCKED and Why

Every formulation reports `status: "UNVALIDATED"` and `production_readiness: "BLOCKED"`.
Even with `mass_balance: PASS`, `material_identity: COMPLETE`, and `lot_traceability: COMPLETE`, three gates stay fail-closed until Phase 0 engineering data exist:

- `compatibility: NOT_ESTABLISHED` — no real supplier grades, binder chemistry, or compatibility evidence.
- `process_window: UNKNOWN` — no real mixer, press, temperature, pressure, moisture, or curing parameters.
- `performance: NOT_VALIDATED` — no laboratory test results or validated mechanical models.

## Known Limits

- SQLite cannot prevent a user with direct file access from running `DROP TRIGGER` or `PRAGMA writable_schema`, and a user with SQL access who inserts a complete revision the way the tool does (revision row, ingredient rows, and audit event) cannot be told apart from the tool without a hash chain; cryptographic hash-chain tamper evidence is a later slice.
- A formulation header row inserted by raw SQL with no revision cannot be told apart by a trigger from the first half of an honest `create`; the tool answers `HISTORY_INCONSISTENT` for that id.
- Rows an older tool left behind (duplicate grades or lots, untitled documents) are kept as they are by the upgrade.
- A grade or lot registered without an SDS or COA keeps `null`, because registry rows are insert-only.
- `verify-documents` does not change any gate.
- One ingredient row per material family per formulation revision; multiple distinct grades of the same family in one batch is a later slice.

# RUBBERLAB — Digital Formulation Core (P0)

Local formulation core for rubber-flooring formulations (Python 3.12 standard library + SQLite).
Stores formulations as immutable, audited revisions with exact `Decimal` mass balance and unit-safe input.

## Commands

Run with `C:\Python312\python.exe -m rubberlab <command> --db <file> [...]`.
Every command writes one UTF-8 JSON object to stdout (`exit 0` with `"ok": true`; `exit 2` with `"ok": false` and `"error": {"code", "message"}`).

- `init-db --db <file>` — apply SQL migrations once inside transactions (idempotent).
- `import-reference --db <file>` — import `RL-EPDM-SBR-001` rev 1 (spec 0.2: 65 kg EPDM, 20 kg SBR, 15 kg recycled rubber, 10 kg PU binder; all grades/lots `null`).
- `create --db <file> --file <json>` — create rev 1 from a JSON payload (`RUBBER_MASS` basis; units: `kg`, `g`, `t`, `lb`, `phr`, `fraction_of_rubber`).
- `show --db <file> --formulation <id> [--revision <n>]` — show latest or specific revision with recalculated mass balance and gates.
- `validate --db <file> --formulation <id> [--revision <n>]` — evaluate validation gates, `production_readiness`, and `blocking` list.
- `revise --db <file> --formulation <id> [--set FAMILY=<num><unit>]... [--grade FAMILY=<id>]... [--lot FAMILY=<id>]... --reason <text>` — append a new revision and one audit event.
- `audit --db <file>` — list all append-only audit events with local ISO 8601 timestamps.
- `add-document --db <file> --doc-id <id> --type TDS|SDS|COA --supplier <name> --title <t> --revision <r> --file <path>` — register a document with its SHA-256 hash.
- `add-grade --db <file> --grade-id <id> --family <fam> --supplier <name> --grade-code <code> --tds-doc <doc_id>` — register a grade (`QUARANTINED`, `UNKNOWN`).
- `add-lot --db <file> --lot-id <id> --grade-id <id> --supplier-lot <lot>` — register a material lot linked to a grade.

## What Is BLOCKED and Why

Every formulation reports `status: "UNVALIDATED"` and `production_readiness: "BLOCKED"`.
Even when `mass_balance` is `PASS` and `material_identity` + `lot_traceability` are `COMPLETE`, three gates remain fail-closed:

- `compatibility`: `NOT_ESTABLISHED` — no real supplier grades, binder chemistry (NCO%, viscosity, cure kinetics), or compatibility test evidence exist yet.
- `process_window`: `UNKNOWN` — no real mixer, press, temperature, pressure, moisture, or curing equipment parameters exist yet.
- `performance`: `NOT_VALIDATED` — no laboratory test results or validated material/mechanical models exist yet.

All real grade, supplier, lot, binder chemistry, equipment, and process values remain `null` / `UNKNOWN` until provided by Phase 0 engineering data.

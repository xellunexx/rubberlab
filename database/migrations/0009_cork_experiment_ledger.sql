-- Migration 0009: cork experiment ledger (Slice 2).
-- Strictly additive. Append-only: a correction is a new entry that names the old one in `supersedes`.
-- Messages that start with a code ("JUDGE_IS_AUTHOR: ...") become that error code in rubberlab.cork.ledger.

CREATE TABLE cork_candidate (
    candidate_id  TEXT NOT NULL PRIMARY KEY CHECK (length(trim(candidate_id)) > 0),
    binder_family TEXT NOT NULL CHECK (length(trim(binder_family)) > 0),
    chemistry     TEXT NOT NULL CHECK (length(trim(chemistry)) > 0),
    created_at    TEXT NOT NULL
);

CREATE TABLE cork_evidence (
    evidence_id          TEXT NOT NULL PRIMARY KEY CHECK (length(trim(evidence_id)) > 0),
    kind                 TEXT NOT NULL CHECK (kind IN ('LITERATURE', 'SUPPLIER_DECLARED', 'LAB_RESULT', 'SIMULATION')),
    url                  TEXT,
    quote                TEXT, -- verbatim source text the number was read from
    context              TEXT, -- our own note on sample and conditions, not part of the quote
    read_level           TEXT CHECK (read_level IN ('FULL_TEXT_OPEN', 'ABSTRACT', 'DOCUMENT')),
    accessed_at          TEXT NOT NULL,
    laboratory_result_id TEXT REFERENCES laboratory_result(result_id),
    simulation_id        TEXT REFERENCES simulation_run(simulation_id),
    CHECK (kind NOT IN ('LITERATURE', 'SUPPLIER_DECLARED')
           OR (length(trim(coalesce(url, ''))) > 0 AND length(trim(coalesce(quote, ''))) > 0 AND read_level IS NOT NULL)),
    CHECK ((kind = 'LAB_RESULT') = (laboratory_result_id IS NOT NULL)),
    CHECK (kind IN ('LITERATURE', 'SUPPLIER_DECLARED') OR (url IS NULL AND quote IS NULL AND read_level IS NULL)),
    CHECK ((kind = 'SIMULATION') = (simulation_id IS NOT NULL))
);

CREATE TABLE cork_ledger_entry (
    entry_id       TEXT NOT NULL PRIMARY KEY CHECK (length(trim(entry_id)) > 0),
    candidate_id   TEXT NOT NULL REFERENCES cork_candidate(candidate_id),
    view           TEXT NOT NULL CHECK (view IN ('TRIED', 'FAILED', 'NEXT', 'IDEA')),
    hypothesis     TEXT NOT NULL CHECK (length(trim(hypothesis)) > 0),
    tried          TEXT,
    result         TEXT,
    why_failed     TEXT,
    next_step      TEXT,
    idea           TEXT,
    open_questions TEXT, -- JSON list of strings
    agent          TEXT NOT NULL CHECK (length(trim(agent)) > 0),
    supersedes     TEXT REFERENCES cork_ledger_entry(entry_id),
    created_at     TEXT NOT NULL,
    CHECK (view NOT IN ('TRIED', 'FAILED')
           OR (length(trim(coalesce(tried, ''))) > 0 AND length(trim(coalesce(result, ''))) > 0)),
    CHECK (view <> 'FAILED' OR length(trim(coalesce(why_failed, ''))) > 0),
    CHECK (view <> 'NEXT' OR length(trim(coalesce(next_step, ''))) > 0),
    CHECK (view <> 'IDEA' OR length(trim(coalesce(idea, ''))) > 0)
);

CREATE TABLE cork_ledger_value (
    value_id      TEXT NOT NULL PRIMARY KEY CHECK (length(trim(value_id)) > 0),
    entry_id      TEXT NOT NULL REFERENCES cork_ledger_entry(entry_id),
    property_code TEXT NOT NULL CHECK (length(trim(property_code)) > 0),
    value_text    TEXT,
    unit          TEXT,
    epistemic_tag TEXT NOT NULL CHECK (epistemic_tag IN ('MEASURED', 'CALCULATED', 'SIMULATED', 'PREDICTED', 'ILLUSTRATIVE', 'UNKNOWN')),
    calculation   TEXT,
    evidence_id   TEXT REFERENCES cork_evidence(evidence_id),
    created_at    TEXT NOT NULL,
    CHECK (CASE WHEN epistemic_tag = 'UNKNOWN'
                THEN value_text IS NULL AND unit IS NULL AND evidence_id IS NULL
                ELSE length(trim(coalesce(value_text, ''))) > 0 AND length(trim(coalesce(unit, ''))) > 0 AND evidence_id IS NOT NULL END),
    CHECK ((epistemic_tag = 'CALCULATED') = (calculation IS NOT NULL))
);

CREATE TABLE cork_ledger_verdict (
    verdict_id TEXT NOT NULL PRIMARY KEY CHECK (length(trim(verdict_id)) > 0),
    entry_id   TEXT NOT NULL REFERENCES cork_ledger_entry(entry_id),
    judge      TEXT NOT NULL CHECK (length(trim(judge)) > 0),
    verdict    TEXT NOT NULL CHECK (verdict IN ('ACCEPT', 'REJECT', 'NEEDS_EVIDENCE')),
    reason     TEXT NOT NULL CHECK (length(trim(reason)) > 0),
    created_at TEXT NOT NULL
);

CREATE INDEX idx_cork_value_entry ON cork_ledger_value(entry_id);
CREATE INDEX idx_cork_verdict_entry ON cork_ledger_verdict(entry_id);

-- MEASURED only through our own immutable laboratory_result: same property, number and unit, from a batch named <candidate>-...
CREATE TRIGGER trg_cork_ledger_value_measured_needs_lab
BEFORE INSERT ON cork_ledger_value
WHEN NEW.epistemic_tag = 'MEASURED' AND NOT EXISTS (
    SELECT 1
    FROM cork_evidence e
    JOIN laboratory_result r ON r.result_id = e.laboratory_result_id
    JOIN laboratory_test t ON t.test_id = r.test_id
    JOIN cork_ledger_entry l ON l.entry_id = NEW.entry_id
    WHERE e.evidence_id = NEW.evidence_id
      AND r.metric_name = NEW.property_code
      AND r.value_text = NEW.value_text
      AND r.unit = NEW.unit
      AND substr(t.batch_ref, 1, length(l.candidate_id) + 1) = l.candidate_id || '-'
)
BEGIN
    SELECT RAISE(ABORT, 'EPISTEMIC_VIOLATION: MEASURED needs our own laboratory_result with the same property, number and unit, from a batch named <candidate>-...');
END;

CREATE TRIGGER trg_cork_ledger_value_simulated_needs_run
BEFORE INSERT ON cork_ledger_value
WHEN NEW.epistemic_tag = 'SIMULATED' AND NOT EXISTS (
    SELECT 1 FROM cork_evidence e WHERE e.evidence_id = NEW.evidence_id AND e.kind = 'SIMULATION'
)
BEGIN
    SELECT RAISE(ABORT, 'EPISTEMIC_VIOLATION: SIMULATED needs a simulation run as evidence');
END;

-- The judge must have seen every value that is shown.
CREATE TRIGGER trg_cork_ledger_value_before_verdict
BEFORE INSERT ON cork_ledger_value
WHEN EXISTS (SELECT 1 FROM cork_ledger_verdict WHERE entry_id = NEW.entry_id)
BEGIN
    SELECT RAISE(ABORT, 'INVALID_ARGUMENTS: this entry was already judged; propose a correction');
END;

-- "Latest verdict" is the highest rowid, so verdicts must be numbered 1, 2, 3 ... without gaps.
CREATE TRIGGER trg_cork_ledger_verdict_in_order
AFTER INSERT ON cork_ledger_verdict
WHEN NEW.rowid <> 1 AND NOT EXISTS (SELECT 1 FROM cork_ledger_verdict WHERE rowid = NEW.rowid - 1)
BEGIN
    SELECT RAISE(ABORT, 'INVALID_ARGUMENTS: verdict is out of order');
END;

CREATE TRIGGER trg_cork_ledger_entry_same_candidate
BEFORE INSERT ON cork_ledger_entry
WHEN EXISTS (
    SELECT 1 FROM cork_ledger_entry WHERE entry_id = NEW.supersedes AND candidate_id <> NEW.candidate_id
)
BEGIN
    SELECT RAISE(ABORT, 'INVALID_ARGUMENTS: a correction must stay with the same candidate');
END;

CREATE TRIGGER trg_cork_ledger_verdict_not_self
BEFORE INSERT ON cork_ledger_verdict
WHEN EXISTS (
    SELECT 1 FROM cork_ledger_entry WHERE entry_id = NEW.entry_id AND lower(trim(agent)) = lower(trim(NEW.judge))
)
BEGIN
    SELECT RAISE(ABORT, 'JUDGE_IS_AUTHOR: an agent cannot judge its own entry');
END;

-- Latest verdict is ACCEPT and no accepted entry replaces it, directly or through a chain of corrections.
-- When a correction loses its ACCEPT, the original it replaced is shown again.
CREATE VIEW cork_ledger_visible AS
WITH RECURSIVE
latest AS (
    SELECT entry_id, verdict, judge, reason FROM cork_ledger_verdict v
    WHERE v.rowid = (SELECT max(w.rowid) FROM cork_ledger_verdict w WHERE w.entry_id = v.entry_id)
),
replaced(entry_id) AS (
    SELECT e.supersedes FROM cork_ledger_entry e JOIN latest l ON l.entry_id = e.entry_id AND l.verdict = 'ACCEPT'
    WHERE e.supersedes IS NOT NULL
    UNION
    SELECT e.supersedes FROM cork_ledger_entry e JOIN replaced r ON r.entry_id = e.entry_id
    WHERE e.supersedes IS NOT NULL
)
SELECT e.*, l.judge, l.reason AS verdict_reason
FROM cork_ledger_entry e JOIN latest l ON l.entry_id = e.entry_id AND l.verdict = 'ACCEPT'
WHERE e.entry_id NOT IN (SELECT entry_id FROM replaced);

-- Append-only guards. rowid is checked too: REPLACE can name it and skip a guard that looks only at the key.

CREATE TRIGGER trg_cork_candidate_no_update
BEFORE UPDATE ON cork_candidate
BEGIN
    SELECT RAISE(ABORT, 'cork_candidate is append-only: UPDATE forbidden');
END;

CREATE TRIGGER trg_cork_candidate_no_delete
BEFORE DELETE ON cork_candidate
BEGIN
    SELECT RAISE(ABORT, 'cork_candidate is append-only: DELETE forbidden');
END;

CREATE TRIGGER trg_cork_candidate_no_overwrite
BEFORE INSERT ON cork_candidate
WHEN EXISTS (SELECT 1 FROM cork_candidate WHERE rowid = NEW.rowid OR candidate_id = NEW.candidate_id)
BEGIN
    SELECT RAISE(ABORT, 'ALREADY_EXISTS: cork_candidate is append-only and this id is taken');
END;

CREATE TRIGGER trg_cork_evidence_no_update
BEFORE UPDATE ON cork_evidence
BEGIN
    SELECT RAISE(ABORT, 'cork_evidence is append-only: UPDATE forbidden');
END;

CREATE TRIGGER trg_cork_evidence_no_delete
BEFORE DELETE ON cork_evidence
BEGIN
    SELECT RAISE(ABORT, 'cork_evidence is append-only: DELETE forbidden');
END;

CREATE TRIGGER trg_cork_evidence_no_overwrite
BEFORE INSERT ON cork_evidence
WHEN EXISTS (SELECT 1 FROM cork_evidence WHERE rowid = NEW.rowid OR evidence_id = NEW.evidence_id)
BEGIN
    SELECT RAISE(ABORT, 'ALREADY_EXISTS: cork_evidence is append-only and this id is taken');
END;

CREATE TRIGGER trg_cork_ledger_entry_no_update
BEFORE UPDATE ON cork_ledger_entry
BEGIN
    SELECT RAISE(ABORT, 'cork_ledger_entry is append-only: UPDATE forbidden');
END;

CREATE TRIGGER trg_cork_ledger_entry_no_delete
BEFORE DELETE ON cork_ledger_entry
BEGIN
    SELECT RAISE(ABORT, 'cork_ledger_entry is append-only: DELETE forbidden');
END;

CREATE TRIGGER trg_cork_ledger_entry_no_overwrite
BEFORE INSERT ON cork_ledger_entry
WHEN EXISTS (SELECT 1 FROM cork_ledger_entry WHERE rowid = NEW.rowid OR entry_id = NEW.entry_id)
BEGIN
    SELECT RAISE(ABORT, 'ALREADY_EXISTS: cork_ledger_entry is append-only and this id is taken');
END;

CREATE TRIGGER trg_cork_ledger_value_no_update
BEFORE UPDATE ON cork_ledger_value
BEGIN
    SELECT RAISE(ABORT, 'cork_ledger_value is append-only: UPDATE forbidden');
END;

CREATE TRIGGER trg_cork_ledger_value_no_delete
BEFORE DELETE ON cork_ledger_value
BEGIN
    SELECT RAISE(ABORT, 'cork_ledger_value is append-only: DELETE forbidden');
END;

CREATE TRIGGER trg_cork_ledger_value_no_overwrite
BEFORE INSERT ON cork_ledger_value
WHEN EXISTS (SELECT 1 FROM cork_ledger_value WHERE rowid = NEW.rowid OR value_id = NEW.value_id)
BEGIN
    SELECT RAISE(ABORT, 'ALREADY_EXISTS: cork_ledger_value is append-only and this id is taken');
END;

CREATE TRIGGER trg_cork_ledger_verdict_no_update
BEFORE UPDATE ON cork_ledger_verdict
BEGIN
    SELECT RAISE(ABORT, 'cork_ledger_verdict is append-only: UPDATE forbidden');
END;

CREATE TRIGGER trg_cork_ledger_verdict_no_delete
BEFORE DELETE ON cork_ledger_verdict
BEGIN
    SELECT RAISE(ABORT, 'cork_ledger_verdict is append-only: DELETE forbidden');
END;

CREATE TRIGGER trg_cork_ledger_verdict_no_overwrite
BEFORE INSERT ON cork_ledger_verdict
WHEN EXISTS (SELECT 1 FROM cork_ledger_verdict WHERE rowid = NEW.rowid OR verdict_id = NEW.verdict_id)
BEGIN
    SELECT RAISE(ABORT, 'ALREADY_EXISTS: cork_ledger_verdict is append-only and this id is taken');
END;

-- SQLite shows NEW.rowid as -1 when none is given, so a row stored at -1 would make the guards above refuse every insert.
CREATE TRIGGER trg_cork_candidate_positive_rowid
AFTER INSERT ON cork_candidate
WHEN NEW.rowid < 1
BEGIN
    SELECT RAISE(ABORT, 'cork_candidate: rowid must be positive');
END;

CREATE TRIGGER trg_cork_evidence_positive_rowid
AFTER INSERT ON cork_evidence
WHEN NEW.rowid < 1
BEGIN
    SELECT RAISE(ABORT, 'cork_evidence: rowid must be positive');
END;

CREATE TRIGGER trg_cork_ledger_entry_positive_rowid
AFTER INSERT ON cork_ledger_entry
WHEN NEW.rowid < 1
BEGIN
    SELECT RAISE(ABORT, 'cork_ledger_entry: rowid must be positive');
END;

CREATE TRIGGER trg_cork_ledger_value_positive_rowid
AFTER INSERT ON cork_ledger_value
WHEN NEW.rowid < 1
BEGIN
    SELECT RAISE(ABORT, 'cork_ledger_value: rowid must be positive');
END;

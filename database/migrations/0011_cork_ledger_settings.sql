-- Migration 0011: settings we choose ourselves, beside the values of a ledger entry.
-- A setting is a choice, not a claim about the material, so it has no epistemic tag.
-- Without batch_ref it is planned; with batch_ref it was used for that batch.

CREATE TABLE cork_ledger_setting (
    setting_id   TEXT NOT NULL PRIMARY KEY CHECK (length(trim(setting_id)) > 0),
    entry_id     TEXT NOT NULL REFERENCES cork_ledger_entry(entry_id),
    setting_code TEXT NOT NULL CHECK (length(trim(setting_code)) > 0),
    value_text   TEXT NOT NULL CHECK (length(trim(value_text)) > 0),
    -- No plain %, kN/m or Shore: those are units of results.
    unit         TEXT NOT NULL CHECK (unit IN (
        '°C', 'MPa', 'bar', 'kN', 't', 's', 'min', 'h', 'days', 'µm', 'mm', 'cm', 'mm/min', 'm/s', '°C/min', 'rpm',
        'g', 'kg', 'g/m2', 'kg/m3', 'vol%', 'wt%', 'phr', '% RH', 'ratio', 'cycles', 'pieces'
    )),
    batch_ref    TEXT,
    created_at   TEXT NOT NULL
);

CREATE INDEX idx_cork_setting_entry ON cork_ledger_setting(entry_id);

CREATE TRIGGER trg_cork_ledger_setting_batch_exists
BEFORE INSERT ON cork_ledger_setting
WHEN NEW.batch_ref IS NOT NULL AND NOT EXISTS (
    SELECT 1
    FROM laboratory_test t
    JOIN cork_ledger_entry l ON l.entry_id = NEW.entry_id
    WHERE t.batch_ref = NEW.batch_ref
      AND substr(t.batch_ref, 1, length(l.candidate_id) + 1) = l.candidate_id || '-'
)
BEGIN
    SELECT RAISE(ABORT, 'INVALID_ARGUMENTS: batch_ref must name a batch of this candidate that has a laboratory_test; leave it out for a planned setting');
END;

-- The judge must have seen every setting that is shown.
CREATE TRIGGER trg_cork_ledger_setting_before_verdict
BEFORE INSERT ON cork_ledger_setting
WHEN EXISTS (SELECT 1 FROM cork_ledger_verdict WHERE entry_id = NEW.entry_id)
BEGIN
    SELECT RAISE(ABORT, 'INVALID_ARGUMENTS: this entry was already judged; propose a correction');
END;

CREATE TRIGGER trg_cork_ledger_setting_no_update
BEFORE UPDATE ON cork_ledger_setting
BEGIN
    SELECT RAISE(ABORT, 'cork_ledger_setting is append-only: UPDATE forbidden');
END;

CREATE TRIGGER trg_cork_ledger_setting_no_delete
BEFORE DELETE ON cork_ledger_setting
BEGIN
    SELECT RAISE(ABORT, 'cork_ledger_setting is append-only: DELETE forbidden');
END;

CREATE TRIGGER trg_cork_ledger_setting_no_overwrite
BEFORE INSERT ON cork_ledger_setting
WHEN EXISTS (SELECT 1 FROM cork_ledger_setting WHERE rowid = NEW.rowid OR setting_id = NEW.setting_id)
BEGIN
    SELECT RAISE(ABORT, 'ALREADY_EXISTS: cork_ledger_setting is append-only and this id is taken');
END;

CREATE TRIGGER trg_cork_ledger_setting_positive_rowid
AFTER INSERT ON cork_ledger_setting
WHEN NEW.rowid < 1
BEGIN
    SELECT RAISE(ABORT, 'cork_ledger_setting: rowid must be positive');
END;

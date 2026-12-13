-- RUBBERLAB Slice 5 (P5-Lab-Cal): laboratory tests, immutable measured results,
-- and batch-grouped calibration runs with applicability domain metadata.
-- Strictly additive: 0001..0007 remain untouched; BEFORE UPDATE/DELETE
-- triggers enforce immutability on laboratory_result rows.

CREATE TABLE IF NOT EXISTS laboratory_test (
    test_id TEXT PRIMARY KEY,
    formulation_id TEXT REFERENCES formulation(formulation_id),
    revision INTEGER CHECK (revision IS NULL OR revision >= 1),
    batch_ref TEXT NOT NULL,
    standard_code TEXT NOT NULL CHECK (
        standard_code IN (
            'ISO_37_2024',
            'ISO_7619_1',
            'ISO_815_1_2019',
            'ISO_4649_2024',
            'ASTM_D2240',
            'ASTM_D395',
            'EN_1177_HIC',
            'DSC_CURE',
            'RHEOMETER',
            'SIEVE_PSD',
            'MOISTURE_KF',
            'CUSTOM'
        )
    ),
    method_edition TEXT,
    equipment_asset_id TEXT REFERENCES equipment_asset(asset_id),
    conditioning_history TEXT,
    operator TEXT,
    raw_file_path TEXT,
    raw_file_sha256 TEXT,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_laboratory_test_formulation
    ON laboratory_test(formulation_id, revision);

CREATE INDEX IF NOT EXISTS idx_laboratory_test_batch_ref
    ON laboratory_test(batch_ref);

CREATE TABLE IF NOT EXISTS laboratory_result (
    result_id TEXT PRIMARY KEY,
    test_id TEXT NOT NULL REFERENCES laboratory_test(test_id),
    replicate_no INTEGER NOT NULL CHECK (replicate_no >= 1),
    specimen_location TEXT,
    metric_name TEXT NOT NULL,
    value_text TEXT NOT NULL,
    unit TEXT NOT NULL,
    uncertainty_text TEXT,
    epistemic_tag TEXT NOT NULL DEFAULT 'MEASURED' CHECK (epistemic_tag = 'MEASURED'),
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_laboratory_result_test_id
    ON laboratory_result(test_id, replicate_no);

CREATE TRIGGER trg_laboratory_result_no_update
BEFORE UPDATE ON laboratory_result
BEGIN
    SELECT RAISE(ABORT, 'laboratory_result is immutable: UPDATE forbidden');
END;

CREATE TRIGGER trg_laboratory_result_no_delete
BEFORE DELETE ON laboratory_result
BEGIN
    SELECT RAISE(ABORT, 'laboratory_result is immutable: DELETE forbidden');
END;

CREATE TABLE IF NOT EXISTS calibration_run (
    cal_id TEXT PRIMARY KEY,
    model_id TEXT NOT NULL REFERENCES model_version(model_id),
    dataset_hash TEXT NOT NULL,
    batch_split_json TEXT NOT NULL,
    fitted_params_json TEXT NOT NULL,
    metrics_json TEXT NOT NULL,
    residuals_json TEXT NOT NULL,
    applicability_domain_json TEXT NOT NULL,
    status TEXT NOT NULL CHECK (
        status IN (
            'NOT_CONFIGURED',
            'INPUT_INCOMPLETE',
            'UNCALIBRATED',
            'VERIFICATION_FAILED',
            'VERIFIED_NUMERICALLY',
            'CALIBRATED',
            'VALIDATED_WITHIN_DOMAIN',
            'OUT_OF_DOMAIN',
            'EXPIRED',
            'REJECTED'
        )
    ),
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_calibration_run_model_id
    ON calibration_run(model_id, created_at);

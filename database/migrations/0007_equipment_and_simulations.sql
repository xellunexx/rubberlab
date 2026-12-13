-- RUBBERLAB Slice 2 (P2-Engines-A): equipment master, model registry,
-- immutable simulation input snapshots, and simulation runs.
-- Strictly additive: 0001..0006 remain untouched; BEFORE UPDATE/DELETE
-- triggers enforce immutability on snapshots and terminal simulation runs.

CREATE TABLE IF NOT EXISTS equipment_asset (
    asset_id TEXT PRIMARY KEY,
    equipment_class TEXT NOT NULL CHECK (
        equipment_class IN (
            'MIXER_PADDLE',
            'MIXER_RIBBON',
            'MIXER_INTENSIVE',
            'MIXER_PLANETARY',
            'DOSING_SKID',
            'MOULD',
            'HYDRAULIC_PRESS',
            'THERMAL_UNIT',
            'LAB_INSTRUMENT'
        )
    ),
    manufacturer TEXT,
    model TEXT,
    serial_number TEXT,
    working_capacity_kg TEXT,
    rated_envelope_json TEXT,
    geometry_spec_json TEXT,
    oem_doc_id TEXT REFERENCES supplier_document(document_id),
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS model_version (
    model_id TEXT PRIMARY KEY,
    engine_name TEXT NOT NULL,
    model_name TEXT NOT NULL,
    version TEXT NOT NULL,
    mathematical_scope TEXT NOT NULL,
    citation_dois_json TEXT NOT NULL,
    calibration_status TEXT NOT NULL CHECK (
        calibration_status IN (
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
    applicability_domain_json TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS simulation_input_snapshot (
    snapshot_hash TEXT PRIMARY KEY,
    schema_version TEXT NOT NULL,
    formulation_id TEXT REFERENCES formulation(formulation_id),
    revision INTEGER CHECK (revision IS NULL OR revision >= 1),
    operating_mode TEXT NOT NULL CHECK (
        operating_mode IN ('EXPLORATION', 'ENGINEERING', 'LABORATORY')
    ),
    payload_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TRIGGER trg_simulation_input_snapshot_no_update
BEFORE UPDATE ON simulation_input_snapshot
BEGIN
    SELECT RAISE(ABORT, 'simulation_input_snapshot is immutable: UPDATE forbidden');
END;

CREATE TRIGGER trg_simulation_input_snapshot_no_delete
BEFORE DELETE ON simulation_input_snapshot
BEGIN
    SELECT RAISE(ABORT, 'simulation_input_snapshot is immutable: DELETE forbidden');
END;

CREATE TABLE IF NOT EXISTS simulation_run (
    simulation_id TEXT PRIMARY KEY,
    job_type TEXT NOT NULL,
    snapshot_hash TEXT NOT NULL REFERENCES simulation_input_snapshot(snapshot_hash),
    model_id TEXT NOT NULL REFERENCES model_version(model_id),
    status TEXT NOT NULL CHECK (
        status IN ('QUEUED', 'RUNNING', 'COMPLETED', 'FAILED', 'CANCELLED')
    ),
    epistemic_tag TEXT NOT NULL CHECK (
        epistemic_tag IN (
            'MEASURED',
            'CALCULATED',
            'SIMULATED',
            'PREDICTED',
            'ILLUSTRATIVE',
            'UNKNOWN'
        )
    ),
    calibration_status TEXT NOT NULL CHECK (
        calibration_status IN (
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
    seed INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    completed_at TEXT,
    result_json TEXT,
    uncertainty_json TEXT,
    warnings_json TEXT
);

CREATE TRIGGER trg_simulation_run_no_update_after_terminal
BEFORE UPDATE ON simulation_run
WHEN OLD.status IN ('COMPLETED', 'FAILED', 'CANCELLED')
BEGIN
    SELECT RAISE(ABORT, 'simulation_run is immutable once completed/terminal: UPDATE forbidden');
END;

CREATE TRIGGER trg_simulation_run_no_delete
BEFORE DELETE ON simulation_run
BEGIN
    SELECT RAISE(ABORT, 'simulation_run is immutable: DELETE forbidden');
END;

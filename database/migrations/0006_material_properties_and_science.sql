-- RUBBERLAB Slice 1 (P1-Core): additive scientific references, incoming lot
-- inspections, grade-chemical links, and compatibility assessments.
-- Strictly additive: 0001..0005 remain untouched; BEFORE INSERT/UPDATE/DELETE
-- triggers preserve legacy database upgrades.

CREATE TABLE IF NOT EXISTS chemical_reference (
    chem_key TEXT PRIMARY KEY,
    material_family TEXT NOT NULL,
    substance_name TEXT NOT NULL,
    engineering_role TEXT,
    pubchem_cid INTEGER NOT NULL UNIQUE,
    molecular_formula TEXT NOT NULL,
    molecular_weight_g_mol TEXT NOT NULL,
    canonical_smiles TEXT NOT NULL,
    iupac_name TEXT,
    inchikey TEXT,
    ghs_signal_word TEXT,
    ghs_h_codes_json TEXT NOT NULL,
    ghs_pictograms_json TEXT,
    pubchem_url TEXT NOT NULL,
    access_date TEXT NOT NULL,
    epistemic_tag TEXT NOT NULL DEFAULT 'CALCULATED' CHECK (epistemic_tag = 'CALCULATED')
);

CREATE TABLE IF NOT EXISTS literature_citation (
    citation_id TEXT PRIMARY KEY,
    topic TEXT NOT NULL,
    topic_label TEXT,
    doi TEXT NOT NULL UNIQUE,
    openalex_id TEXT NOT NULL,
    title TEXT NOT NULL,
    authors_json TEXT NOT NULL,
    publication_year INTEGER,
    venue TEXT,
    cited_by_count INTEGER,
    abstract_excerpt TEXT,
    access_date TEXT NOT NULL,
    spec_tier INTEGER NOT NULL DEFAULT 4 CHECK (spec_tier = 4)
);

CREATE TABLE IF NOT EXISTS grade_chemical_link (
    grade_id TEXT NOT NULL REFERENCES material_grade(grade_id),
    chem_key TEXT NOT NULL REFERENCES chemical_reference(chem_key),
    role_note TEXT,
    created_at TEXT NOT NULL,
    PRIMARY KEY (grade_id, chem_key)
);

CREATE TABLE IF NOT EXISTS incoming_inspection (
    inspection_id TEXT PRIMARY KEY,
    lot_id TEXT NOT NULL REFERENCES material_lot(lot_id),
    moisture_pct TEXT,
    bulk_density_kg_m3 TEXT,
    true_density_kg_m3 TEXT,
    psd_json TEXT,
    contamination_json TEXT,
    test_method TEXT,
    measured_at TEXT,
    inspector TEXT,
    disposition TEXT NOT NULL DEFAULT 'QUARANTINED' CHECK (
        disposition IN ('QUARANTINED', 'PASS', 'FAIL', 'HOLD')
    ),
    created_at TEXT NOT NULL
);

CREATE TRIGGER trg_incoming_inspection_no_update
BEFORE UPDATE ON incoming_inspection
BEGIN
    SELECT RAISE(ABORT, 'incoming_inspection is immutable: UPDATE forbidden');
END;

CREATE TRIGGER trg_incoming_inspection_no_delete
BEFORE DELETE ON incoming_inspection
BEGIN
    SELECT RAISE(ABORT, 'incoming_inspection is immutable: DELETE forbidden');
END;

CREATE TABLE IF NOT EXISTS compatibility_assessment (
    assessment_id TEXT PRIMARY KEY,
    formulation_id TEXT NOT NULL REFERENCES formulation(formulation_id),
    revision INTEGER NOT NULL CHECK (revision >= 1),
    binder_system_type TEXT NOT NULL CHECK (
        binder_system_type IN ('PU_1K_MOISTURE', 'PU_2K_NCO_OH', 'TPU_THERMOPLASTIC', 'UNKNOWN')
    ),
    verdict TEXT NOT NULL CHECK (
        verdict IN ('NOT_ESTABLISHED', 'COMPATIBLE_WITH_CONDITIONS', 'INCOMPATIBLE', 'HAZARD_BLOCKED')
    ),
    hazards_json TEXT NOT NULL,
    evidence_doc_ids_json TEXT NOT NULL,
    reviewer TEXT,
    created_at TEXT NOT NULL
);

CREATE TRIGGER trg_compatibility_assessment_no_update
BEFORE UPDATE ON compatibility_assessment
BEGIN
    SELECT RAISE(ABORT, 'compatibility_assessment is immutable: UPDATE forbidden');
END;

CREATE TRIGGER trg_compatibility_assessment_no_delete
BEFORE DELETE ON compatibility_assessment
BEGIN
    SELECT RAISE(ABORT, 'compatibility_assessment is immutable: DELETE forbidden');
END;

CREATE TRIGGER trg_material_property_require_target
BEFORE INSERT ON material_property_value
WHEN NEW.grade_id IS NULL AND NEW.lot_id IS NULL
BEGIN
    SELECT RAISE(ABORT, 'material_property_value requires grade_id or lot_id');
END;

CREATE TRIGGER trg_material_property_no_update
BEFORE UPDATE ON material_property_value
BEGIN
    SELECT RAISE(ABORT, 'material_property_value is immutable: UPDATE forbidden');
END;

CREATE TRIGGER trg_material_property_no_delete
BEFORE DELETE ON material_property_value
BEGIN
    SELECT RAISE(ABORT, 'material_property_value is immutable: DELETE forbidden');
END;

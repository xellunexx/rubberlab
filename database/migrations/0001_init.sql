-- RUBBERLAB P0 Digital Formulation Core initial schema.
-- Portable SQL subset; SQLite-specific trigger/autoincrement notes are documented in HANDOFF.

CREATE TABLE IF NOT EXISTS schema_migration (
    filename TEXT PRIMARY KEY,
    applied_at TEXT NOT NULL
);

CREATE TABLE supplier (
    supplier_id TEXT PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    created_at TEXT NOT NULL
);

CREATE TABLE supplier_document (
    document_id TEXT PRIMARY KEY,
    document_type TEXT NOT NULL CHECK (document_type IN ('TDS', 'SDS', 'COA')),
    supplier_id TEXT NOT NULL REFERENCES supplier(supplier_id),
    title TEXT NOT NULL,
    revision TEXT NOT NULL,
    file_path TEXT NOT NULL,
    sha256 TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE material_grade (
    grade_id TEXT PRIMARY KEY,
    family TEXT NOT NULL CHECK (
        family IN (
            'EPDM', 'SBR', 'RECYCLED_RUBBER',
            'PU_BINDER', 'TPU', 'PIGMENT', 'FILLER', 'CATALYST', 'ADDITIVE'
        )
    ),
    supplier_id TEXT NOT NULL REFERENCES supplier(supplier_id),
    grade_code TEXT NOT NULL,
    trade_name TEXT,
    revision TEXT,
    tds_document_id TEXT NOT NULL REFERENCES supplier_document(document_id),
    sds_document_id TEXT REFERENCES supplier_document(document_id),
    approval_status TEXT NOT NULL DEFAULT 'QUARANTINED' CHECK (
        approval_status IN (
            'QUARANTINED', 'REVIEW', 'APPROVED_FOR_TRIAL', 'APPROVED_FOR_PRODUCTION', 'REJECTED'
        )
    ),
    data_quality TEXT NOT NULL DEFAULT 'UNKNOWN' CHECK (
        data_quality IN ('UNKNOWN', 'PARTIAL', 'VERIFIED', 'EXPIRED')
    ),
    created_at TEXT NOT NULL
);

CREATE TABLE material_lot (
    lot_id TEXT PRIMARY KEY,
    grade_id TEXT NOT NULL REFERENCES material_grade(grade_id),
    supplier_lot TEXT NOT NULL,
    coa_document_id TEXT REFERENCES supplier_document(document_id),
    created_at TEXT NOT NULL
);

CREATE TABLE material_property_value (
    property_value_id TEXT PRIMARY KEY,
    grade_id TEXT REFERENCES material_grade(grade_id),
    lot_id TEXT REFERENCES material_lot(lot_id),
    property_name TEXT NOT NULL,
    value_text TEXT NOT NULL,
    unit TEXT NOT NULL,
    unit_system TEXT,
    test_method TEXT,
    test_conditions TEXT,
    source_type TEXT NOT NULL CHECK (
        source_type IN ('MEASURED', 'SUPPLIER_DECLARED', 'LITERATURE', 'INFERRED')
    ),
    source_document_id TEXT NOT NULL REFERENCES supplier_document(document_id),
    source_page TEXT,
    effective_date TEXT,
    expiry_date TEXT,
    uncertainty TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE formulation (
    formulation_id TEXT PRIMARY KEY,
    schema_version TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE formulation_revision (
    revision_id INTEGER PRIMARY KEY AUTOINCREMENT,
    formulation_id TEXT NOT NULL REFERENCES formulation(formulation_id),
    revision INTEGER NOT NULL CHECK (revision >= 1),
    status TEXT NOT NULL DEFAULT 'UNVALIDATED' CHECK (status = 'UNVALIDATED'),
    basis_type TEXT NOT NULL CHECK (basis_type = 'RUBBER_MASS'),
    rubber_mass_kg TEXT NOT NULL,
    binder_mass_kg TEXT NOT NULL,
    total_mass_kg TEXT NOT NULL,
    binder_loading_phr TEXT,
    reason TEXT,
    created_at TEXT NOT NULL,
    UNIQUE (formulation_id, revision)
);

CREATE TABLE formulation_ingredient (
    ingredient_id INTEGER PRIMARY KEY AUTOINCREMENT,
    revision_id INTEGER NOT NULL REFERENCES formulation_revision(revision_id),
    position INTEGER NOT NULL,
    family TEXT NOT NULL CHECK (
        family IN (
            'EPDM', 'SBR', 'RECYCLED_RUBBER',
            'PU_BINDER', 'TPU', 'PIGMENT', 'FILLER', 'CATALYST', 'ADDITIVE'
        )
    ),
    grade_id TEXT REFERENCES material_grade(grade_id),
    lot_id TEXT REFERENCES material_lot(lot_id),
    mass_kg TEXT NOT NULL,
    UNIQUE (revision_id, family)
);

CREATE TABLE audit_event (
    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
    event_type TEXT NOT NULL,
    formulation_id TEXT,
    revision INTEGER,
    at TEXT NOT NULL,
    reason TEXT
);

CREATE TRIGGER trg_formulation_revision_no_update
BEFORE UPDATE ON formulation_revision
BEGIN
    SELECT RAISE(ABORT, 'formulation_revision is immutable: UPDATE forbidden');
END;

CREATE TRIGGER trg_formulation_revision_no_delete
BEFORE DELETE ON formulation_revision
BEGIN
    SELECT RAISE(ABORT, 'formulation_revision is immutable: DELETE forbidden');
END;

CREATE TRIGGER trg_formulation_ingredient_no_update
BEFORE UPDATE ON formulation_ingredient
BEGIN
    SELECT RAISE(ABORT, 'formulation_ingredient is immutable: UPDATE forbidden');
END;

CREATE TRIGGER trg_formulation_ingredient_no_delete
BEFORE DELETE ON formulation_ingredient
BEGIN
    SELECT RAISE(ABORT, 'formulation_ingredient is immutable: DELETE forbidden');
END;

CREATE TRIGGER trg_audit_event_no_update
BEFORE UPDATE ON audit_event
BEGIN
    SELECT RAISE(ABORT, 'audit_event is immutable: UPDATE forbidden');
END;

CREATE TRIGGER trg_audit_event_no_delete
BEFORE DELETE ON audit_event
BEGIN
    SELECT RAISE(ABORT, 'audit_event is immutable: DELETE forbidden');
END;

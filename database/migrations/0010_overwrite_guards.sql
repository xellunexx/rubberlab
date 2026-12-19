-- Migration 0010: stop other SQLite programs from overwriting append-only rows.
-- The store sets recursive_triggers, so REPLACE hits the no-delete triggers there. Other programs open the file
-- without that setting, and the older _no_replace triggers compare only the key, not the rowid.

CREATE TRIGGER trg_material_property_value_no_overwrite
BEFORE INSERT ON material_property_value
WHEN EXISTS (SELECT 1 FROM material_property_value WHERE rowid = NEW.rowid OR property_value_id = NEW.property_value_id)
BEGIN
    SELECT RAISE(ABORT, 'material_property_value is append-only: overwrite forbidden');
END;

CREATE TRIGGER trg_compatibility_assessment_no_overwrite
BEFORE INSERT ON compatibility_assessment
WHEN EXISTS (SELECT 1 FROM compatibility_assessment WHERE rowid = NEW.rowid OR assessment_id = NEW.assessment_id)
BEGIN
    SELECT RAISE(ABORT, 'compatibility_assessment is append-only: overwrite forbidden');
END;

CREATE TRIGGER trg_incoming_inspection_no_overwrite
BEFORE INSERT ON incoming_inspection
WHEN EXISTS (SELECT 1 FROM incoming_inspection WHERE rowid = NEW.rowid OR inspection_id = NEW.inspection_id)
BEGIN
    SELECT RAISE(ABORT, 'incoming_inspection is append-only: overwrite forbidden');
END;

CREATE TRIGGER trg_simulation_input_snapshot_no_overwrite
BEFORE INSERT ON simulation_input_snapshot
WHEN EXISTS (SELECT 1 FROM simulation_input_snapshot WHERE rowid = NEW.rowid OR snapshot_hash = NEW.snapshot_hash)
BEGIN
    SELECT RAISE(ABORT, 'simulation_input_snapshot is append-only: overwrite forbidden');
END;

CREATE TRIGGER trg_simulation_run_no_overwrite
BEFORE INSERT ON simulation_run
WHEN EXISTS (SELECT 1 FROM simulation_run WHERE rowid = NEW.rowid OR simulation_id = NEW.simulation_id)
BEGIN
    SELECT RAISE(ABORT, 'simulation_run is append-only: overwrite forbidden');
END;

CREATE TRIGGER trg_laboratory_result_no_overwrite
BEFORE INSERT ON laboratory_result
WHEN EXISTS (SELECT 1 FROM laboratory_result WHERE rowid = NEW.rowid OR result_id = NEW.result_id)
BEGIN
    SELECT RAISE(ABORT, 'laboratory_result is append-only: overwrite forbidden');
END;

CREATE TRIGGER trg_formulation_no_overwrite
BEFORE INSERT ON formulation
WHEN EXISTS (SELECT 1 FROM formulation WHERE rowid = NEW.rowid)
BEGIN
    SELECT RAISE(ABORT, 'formulation is append-only: overwrite forbidden');
END;

CREATE TRIGGER trg_supplier_no_overwrite
BEFORE INSERT ON supplier
WHEN EXISTS (SELECT 1 FROM supplier WHERE rowid = NEW.rowid)
BEGIN
    SELECT RAISE(ABORT, 'supplier is append-only: overwrite forbidden');
END;

CREATE TRIGGER trg_supplier_document_no_overwrite
BEFORE INSERT ON supplier_document
WHEN EXISTS (SELECT 1 FROM supplier_document WHERE rowid = NEW.rowid)
BEGIN
    SELECT RAISE(ABORT, 'supplier_document is append-only: overwrite forbidden');
END;

CREATE TRIGGER trg_material_grade_no_overwrite
BEFORE INSERT ON material_grade
WHEN EXISTS (SELECT 1 FROM material_grade WHERE rowid = NEW.rowid)
BEGIN
    SELECT RAISE(ABORT, 'material_grade is append-only: overwrite forbidden');
END;

CREATE TRIGGER trg_material_lot_no_overwrite
BEFORE INSERT ON material_lot
WHEN EXISTS (SELECT 1 FROM material_lot WHERE rowid = NEW.rowid)
BEGIN
    SELECT RAISE(ABORT, 'material_lot is append-only: overwrite forbidden');
END;

-- A run may still change state, but UPDATE OR REPLACE must not move it onto another run.
CREATE TRIGGER trg_simulation_run_no_rekey
BEFORE UPDATE ON simulation_run
WHEN NEW.rowid <> OLD.rowid OR NEW.simulation_id IS NOT OLD.simulation_id
BEGIN
    SELECT RAISE(ABORT, 'simulation_run identity is immutable');
END;

-- A MEASURED value leans on the batch and method of its test, so the test is history too.
CREATE TRIGGER trg_laboratory_test_no_update
BEFORE UPDATE ON laboratory_test
BEGIN
    SELECT RAISE(ABORT, 'laboratory_test is immutable: UPDATE forbidden');
END;

CREATE TRIGGER trg_laboratory_test_no_delete
BEFORE DELETE ON laboratory_test
BEGIN
    SELECT RAISE(ABORT, 'laboratory_test is immutable: DELETE forbidden');
END;

CREATE TRIGGER trg_laboratory_test_no_overwrite
BEFORE INSERT ON laboratory_test
WHEN EXISTS (SELECT 1 FROM laboratory_test WHERE rowid = NEW.rowid OR test_id = NEW.test_id)
BEGIN
    SELECT RAISE(ABORT, 'laboratory_test is append-only: overwrite forbidden');
END;

-- SQLite shows NEW.rowid as -1 when none is given, so a row stored at -1 would make the guards above refuse every insert.
CREATE TRIGGER trg_material_property_value_positive_rowid
AFTER INSERT ON material_property_value
WHEN NEW.rowid < 1
BEGIN
    SELECT RAISE(ABORT, 'material_property_value: rowid must be positive');
END;

CREATE TRIGGER trg_compatibility_assessment_positive_rowid
AFTER INSERT ON compatibility_assessment
WHEN NEW.rowid < 1
BEGIN
    SELECT RAISE(ABORT, 'compatibility_assessment: rowid must be positive');
END;

CREATE TRIGGER trg_incoming_inspection_positive_rowid
AFTER INSERT ON incoming_inspection
WHEN NEW.rowid < 1
BEGIN
    SELECT RAISE(ABORT, 'incoming_inspection: rowid must be positive');
END;

CREATE TRIGGER trg_simulation_input_snapshot_positive_rowid
AFTER INSERT ON simulation_input_snapshot
WHEN NEW.rowid < 1
BEGIN
    SELECT RAISE(ABORT, 'simulation_input_snapshot: rowid must be positive');
END;

CREATE TRIGGER trg_simulation_run_positive_rowid
AFTER INSERT ON simulation_run
WHEN NEW.rowid < 1
BEGIN
    SELECT RAISE(ABORT, 'simulation_run: rowid must be positive');
END;

CREATE TRIGGER trg_laboratory_result_positive_rowid
AFTER INSERT ON laboratory_result
WHEN NEW.rowid < 1
BEGIN
    SELECT RAISE(ABORT, 'laboratory_result: rowid must be positive');
END;

CREATE TRIGGER trg_formulation_positive_rowid
AFTER INSERT ON formulation
WHEN NEW.rowid < 1
BEGIN
    SELECT RAISE(ABORT, 'formulation: rowid must be positive');
END;

CREATE TRIGGER trg_supplier_positive_rowid
AFTER INSERT ON supplier
WHEN NEW.rowid < 1
BEGIN
    SELECT RAISE(ABORT, 'supplier: rowid must be positive');
END;

CREATE TRIGGER trg_supplier_document_positive_rowid
AFTER INSERT ON supplier_document
WHEN NEW.rowid < 1
BEGIN
    SELECT RAISE(ABORT, 'supplier_document: rowid must be positive');
END;

CREATE TRIGGER trg_material_grade_positive_rowid
AFTER INSERT ON material_grade
WHEN NEW.rowid < 1
BEGIN
    SELECT RAISE(ABORT, 'material_grade: rowid must be positive');
END;

CREATE TRIGGER trg_material_lot_positive_rowid
AFTER INSERT ON material_lot
WHEN NEW.rowid < 1
BEGIN
    SELECT RAISE(ABORT, 'material_lot: rowid must be positive');
END;

CREATE TRIGGER trg_laboratory_test_positive_rowid
AFTER INSERT ON laboratory_test
WHEN NEW.rowid < 1
BEGIN
    SELECT RAISE(ABORT, 'laboratory_test: rowid must be positive');
END;

-- RUBBERLAB P0 Turn 5: insert-only and duplicate-prevention triggers for
-- the four material registry tables (supplier, supplier_document,
-- material_grade, material_lot). No unique indexes are added so upgrading
-- older databases keeps pre-existing rows intact.

CREATE TRIGGER trg_supplier_no_update
BEFORE UPDATE ON supplier
BEGIN
    SELECT RAISE(ABORT, 'supplier is immutable: UPDATE forbidden');
END;

CREATE TRIGGER trg_supplier_no_delete
BEFORE DELETE ON supplier
BEGIN
    SELECT RAISE(ABORT, 'supplier is immutable: DELETE forbidden');
END;

CREATE TRIGGER trg_supplier_no_replace
BEFORE INSERT ON supplier
WHEN EXISTS (
    SELECT 1
    FROM supplier
    WHERE supplier_id = NEW.supplier_id
       OR name = NEW.name
)
BEGIN
    SELECT RAISE(ABORT, 'supplier is immutable: INSERT/REPLACE of existing row forbidden');
END;

CREATE TRIGGER trg_supplier_document_no_update
BEFORE UPDATE ON supplier_document
BEGIN
    SELECT RAISE(ABORT, 'supplier_document is immutable: UPDATE forbidden');
END;

CREATE TRIGGER trg_supplier_document_no_delete
BEFORE DELETE ON supplier_document
BEGIN
    SELECT RAISE(ABORT, 'supplier_document is immutable: DELETE forbidden');
END;

CREATE TRIGGER trg_supplier_document_no_replace
BEFORE INSERT ON supplier_document
WHEN EXISTS (
    SELECT 1
    FROM supplier_document
    WHERE document_id = NEW.document_id
)
BEGIN
    SELECT RAISE(ABORT, 'supplier_document is immutable: INSERT/REPLACE of existing row forbidden');
END;

CREATE TRIGGER trg_material_grade_no_update
BEFORE UPDATE ON material_grade
BEGIN
    SELECT RAISE(ABORT, 'material_grade is immutable: UPDATE forbidden');
END;

CREATE TRIGGER trg_material_grade_no_delete
BEFORE DELETE ON material_grade
BEGIN
    SELECT RAISE(ABORT, 'material_grade is immutable: DELETE forbidden');
END;

CREATE TRIGGER trg_material_grade_no_replace_or_dup
BEFORE INSERT ON material_grade
WHEN EXISTS (
    SELECT 1
    FROM material_grade
    WHERE grade_id = NEW.grade_id
       OR (supplier_id = NEW.supplier_id AND grade_code = NEW.grade_code)
)
BEGIN
    SELECT RAISE(ABORT, 'material_grade is immutable and unique per supplier grade_code');
END;

CREATE TRIGGER trg_material_lot_no_update
BEFORE UPDATE ON material_lot
BEGIN
    SELECT RAISE(ABORT, 'material_lot is immutable: UPDATE forbidden');
END;

CREATE TRIGGER trg_material_lot_no_delete
BEFORE DELETE ON material_lot
BEGIN
    SELECT RAISE(ABORT, 'material_lot is immutable: DELETE forbidden');
END;

CREATE TRIGGER trg_material_lot_no_replace_or_dup
BEFORE INSERT ON material_lot
WHEN EXISTS (
    SELECT 1
    FROM material_lot
    WHERE lot_id = NEW.lot_id
       OR (grade_id = NEW.grade_id AND supplier_lot = NEW.supplier_lot)
)
BEGIN
    SELECT RAISE(ABORT, 'material_lot is immutable and unique per grade supplier_lot');
END;

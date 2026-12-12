-- RUBBERLAB P0 Turn 6: database-level document-link guards for material_grade
-- (TDS and optional SDS) and material_lot (optional COA). BEFORE INSERT only,
-- so upgrading older databases keeps pre-existing rows intact.

CREATE TRIGGER trg_material_grade_require_tds_link
BEFORE INSERT ON material_grade
WHEN NOT EXISTS (
    SELECT 1
    FROM supplier_document
    WHERE document_id = NEW.tds_document_id
      AND document_type = 'TDS'
      AND supplier_id = NEW.supplier_id
)
BEGIN
    SELECT RAISE(ABORT, 'material_grade requires a TDS document belonging to the same supplier');
END;

CREATE TRIGGER trg_material_grade_require_sds_link
BEFORE INSERT ON material_grade
WHEN NEW.sds_document_id IS NOT NULL
 AND NOT EXISTS (
     SELECT 1
     FROM supplier_document
     WHERE document_id = NEW.sds_document_id
       AND document_type = 'SDS'
       AND supplier_id = NEW.supplier_id
 )
BEGIN
    SELECT RAISE(ABORT, 'material_grade sds_document_id must reference an SDS document belonging to the same supplier');
END;

CREATE TRIGGER trg_material_lot_require_coa_link
BEFORE INSERT ON material_lot
WHEN NEW.coa_document_id IS NOT NULL
 AND NOT EXISTS (
     SELECT 1
     FROM material_grade g
     JOIN supplier_document d
       ON d.document_id = NEW.coa_document_id
      AND d.document_type = 'COA'
      AND d.supplier_id = g.supplier_id
     WHERE g.grade_id = NEW.grade_id
 )
BEGIN
    SELECT RAISE(ABORT, 'material_lot coa_document_id must reference a COA document belonging to the supplier of its grade');
END;

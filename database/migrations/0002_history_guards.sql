-- RUBBERLAB P0 Turn 2: database-level guards against INSERT OR REPLACE,
-- REPLACE INTO, and post-seal extension of formulation history.

CREATE TRIGGER trg_formulation_revision_no_replace
BEFORE INSERT ON formulation_revision
WHEN EXISTS (
    SELECT 1
    FROM formulation_revision
    WHERE revision_id = NEW.revision_id
       OR (formulation_id = NEW.formulation_id AND revision = NEW.revision)
)
BEGIN
    SELECT RAISE(ABORT, 'formulation_revision is immutable: INSERT/REPLACE of existing row forbidden');
END;

CREATE TRIGGER trg_formulation_ingredient_no_replace
BEFORE INSERT ON formulation_ingredient
WHEN EXISTS (
    SELECT 1
    FROM formulation_ingredient
    WHERE ingredient_id = NEW.ingredient_id
       OR (revision_id = NEW.revision_id AND family = NEW.family)
)
BEGIN
    SELECT RAISE(ABORT, 'formulation_ingredient is immutable: INSERT/REPLACE of existing row forbidden');
END;

CREATE TRIGGER trg_formulation_ingredient_no_extend_sealed
BEFORE INSERT ON formulation_ingredient
WHEN EXISTS (
    SELECT 1
    FROM formulation_revision r
    JOIN audit_event a
      ON a.formulation_id = r.formulation_id
     AND a.revision = r.revision
    WHERE r.revision_id = NEW.revision_id
)
BEGIN
    SELECT RAISE(ABORT, 'formulation_ingredient is sealed: cannot add rows to a finished revision');
END;

CREATE TRIGGER trg_audit_event_no_replace
BEFORE INSERT ON audit_event
WHEN EXISTS (
    SELECT 1
    FROM audit_event
    WHERE event_id = NEW.event_id
)
BEGIN
    SELECT RAISE(ABORT, 'audit_event is immutable: INSERT/REPLACE of existing row forbidden');
END;

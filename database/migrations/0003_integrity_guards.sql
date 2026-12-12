-- RUBBERLAB P0 Turn 3: database-level integrity guards for audit_event,
-- formulation headers, and contiguous sealed formulation_revision sequences.

CREATE TRIGGER trg_audit_event_require_unsealed_revision
BEFORE INSERT ON audit_event
WHEN NEW.formulation_id IS NOT NULL
 AND (
     NEW.revision IS NULL
     OR NOT EXISTS (
         SELECT 1
         FROM formulation_revision
         WHERE formulation_id = NEW.formulation_id
           AND revision = NEW.revision
     )
     OR EXISTS (
         SELECT 1
         FROM audit_event
         WHERE formulation_id = NEW.formulation_id
           AND revision = NEW.revision
     )
 )
BEGIN
    SELECT RAISE(ABORT, 'audit_event requires an existing unsealed formulation revision');
END;

CREATE TRIGGER trg_formulation_no_update
BEFORE UPDATE ON formulation
BEGIN
    SELECT RAISE(ABORT, 'formulation is immutable: UPDATE forbidden');
END;

CREATE TRIGGER trg_formulation_no_delete
BEFORE DELETE ON formulation
BEGIN
    SELECT RAISE(ABORT, 'formulation is immutable: DELETE forbidden');
END;

CREATE TRIGGER trg_formulation_no_replace
BEFORE INSERT ON formulation
WHEN EXISTS (
    SELECT 1
    FROM formulation
    WHERE formulation_id = NEW.formulation_id
)
BEGIN
    SELECT RAISE(ABORT, 'formulation is immutable: INSERT/REPLACE of existing row forbidden');
END;

CREATE TRIGGER trg_formulation_revision_require_header_and_sequence
BEFORE INSERT ON formulation_revision
WHEN NOT EXISTS (
    SELECT 1
    FROM formulation
    WHERE formulation_id = NEW.formulation_id
)
  OR NEW.revision != COALESCE(
      (SELECT MAX(revision) FROM formulation_revision WHERE formulation_id = NEW.formulation_id),
      0
  ) + 1
  OR (
      NEW.revision > 1
      AND NOT EXISTS (
          SELECT 1
          FROM audit_event
          WHERE formulation_id = NEW.formulation_id
            AND revision = NEW.revision - 1
      )
  )
BEGIN
    SELECT RAISE(ABORT, 'formulation_revision requires existing header, contiguous revision number, and sealed previous revision');
END;

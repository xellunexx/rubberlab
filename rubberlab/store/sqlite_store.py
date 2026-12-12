"""SQLite store with transactional migrations and append-only formulation history."""

import hashlib
import os
import re
import sqlite3
import uuid
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, Sequence

from rubberlab.domain.errors import RubberlabError
from rubberlab.domain.formulation import (
    SCHEMA_VERSION,
    ResolvedIngredient,
    calculate_mass_balance,
    resolve_ingredients,
    revise_ingredients,
    validate_create_payload,
)
from rubberlab.domain.units import (
    canonical_decimal_str,
    validate_family,
    validate_strict_id,
)
from rubberlab.domain.validation import (
    FIXED_STATUS,
    evaluate_readiness,
    evaluate_validation,
    is_history_consistent,
)
from rubberlab.reference import (
    REFERENCE_BASIS,
    REFERENCE_FORMULATION_ID,
    REFERENCE_INGREDIENTS,
)

_MIGRATION_NAME_RE = re.compile(r"^\d{4}_.+\.sql$")
_SQLITE_MAGIC = b"SQLite format 3\x00"
BUSY_TIMEOUT_MS = 10000
BUSY_TIMEOUT_SECONDS = 10


def _local_iso_now() -> str:
    return datetime.now().astimezone().isoformat()


def default_migrations_dir() -> Path:
    return Path(__file__).resolve().parents[2] / "database" / "migrations"


def _expected_migration_files(migrations_dir: Path | None = None) -> list[Path]:
    mig_dir = migrations_dir or default_migrations_dir()
    return sorted(
        p for p in mig_dir.iterdir() if p.is_file() and _MIGRATION_NAME_RE.match(p.name)
    )


def _check_sqlite_header(db_path: Path) -> None:
    try:
        with db_path.open("rb") as fh:
            header = fh.read(len(_SQLITE_MAGIC))
    except OSError as exc:
        raise RubberlabError("DB_ERROR", f"Cannot read database file: {exc}") from exc
    if header != _SQLITE_MAGIC:
        raise RubberlabError("DB_ERROR", f"File is not a valid SQLite database: {db_path}")


def _ensure_initialized(db_path: Path, migrations_dir: Path | None = None) -> None:
    if db_path.is_dir():
        raise RubberlabError("DB_ERROR", f"Database path is a directory: {db_path}")
    if not db_path.exists():
        raise RubberlabError("DB_NOT_INITIALIZED", f"Database does not exist: {db_path}")
    try:
        size = db_path.stat().st_size
    except OSError as exc:
        raise RubberlabError("DB_ERROR", f"Cannot stat database file: {exc}") from exc
    if size == 0:
        raise RubberlabError("DB_NOT_INITIALIZED", f"Database file is empty: {db_path}")
    _check_sqlite_header(db_path)

    expected = [p.name for p in _expected_migration_files(migrations_dir)]
    uri = db_path.resolve().as_uri() + "?mode=ro"
    con: sqlite3.Connection | None = None
    try:
        con = sqlite3.connect(uri, uri=True, timeout=BUSY_TIMEOUT_SECONDS, isolation_level=None)
        con.execute(f"PRAGMA busy_timeout = {BUSY_TIMEOUT_MS}")
        has_table = con.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'schema_migration'"
        ).fetchone()
        if has_table is None:
            raise RubberlabError(
                "DB_NOT_INITIALIZED",
                "Database has not been initialized (schema_migration table missing)",
            )
        applied = {row[0] for row in con.execute("SELECT filename FROM schema_migration").fetchall()}
    except RubberlabError:
        raise
    except sqlite3.Error as exc:
        raise RubberlabError("DB_ERROR", f"Database error: {exc}") from exc
    finally:
        if con is not None:
            con.close()

    missing = [name for name in expected if name not in applied]
    if missing:
        raise RubberlabError(
            "DB_NOT_INITIALIZED",
            f"Database is missing migrations: {', '.join(missing)}",
        )


def _connect(db_path: Path) -> sqlite3.Connection:
    try:
        con = sqlite3.connect(str(db_path), timeout=BUSY_TIMEOUT_SECONDS, isolation_level=None)
        con.row_factory = sqlite3.Row
        con.execute(f"PRAGMA busy_timeout = {BUSY_TIMEOUT_MS}")
        con.execute("PRAGMA foreign_keys = ON")
        return con
    except sqlite3.Error as exc:
        raise RubberlabError("DB_ERROR", f"Database connection failed: {exc}") from exc


def _split_sql_statements(sql_text: str) -> list[str]:
    statements: list[str] = []
    buffer_lines: list[str] = []
    for line in sql_text.splitlines():
        stripped = line.strip()
        if not buffer_lines and (not stripped or stripped.startswith("--")):
            continue
        buffer_lines.append(line)
        candidate = "\n".join(buffer_lines)
        if sqlite3.complete_statement(candidate):
            stmt = candidate.strip()
            if stmt:
                statements.append(stmt)
            buffer_lines = []
    leftover = "\n".join(buffer_lines).strip()
    if leftover:
        statements.append(leftover)
    return statements


def init_db(db_path: Path, migrations_dir: Path | None = None) -> dict[str, Any]:
    if db_path.is_dir():
        raise RubberlabError("DB_ERROR", f"Database path is a directory: {db_path}")
    if db_path.exists():
        try:
            size = db_path.stat().st_size
        except OSError as exc:
            raise RubberlabError("DB_ERROR", f"Cannot stat database file: {exc}") from exc
        if size > 0:
            _check_sqlite_header(db_path)

    migration_files = _expected_migration_files(migrations_dir)
    try:
        db_path.parent.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise RubberlabError("DB_ERROR", f"Cannot create database parent directory: {exc}") from exc

    con = _connect(db_path)
    applied_now: list[str] = []
    try:
        con.execute("BEGIN IMMEDIATE")
        try:
            con.execute(
                """
                CREATE TABLE IF NOT EXISTS schema_migration (
                    filename TEXT PRIMARY KEY,
                    applied_at TEXT NOT NULL
                )
                """
            )
            con.execute("COMMIT")
        except Exception:
            if con.in_transaction:
                con.execute("ROLLBACK")
            raise

        already = {
            row["filename"]
            for row in con.execute("SELECT filename FROM schema_migration").fetchall()
        }

        for mig_file in migration_files:
            if mig_file.name in already:
                continue
            sql_text = mig_file.read_text(encoding="utf-8")
            statements = _split_sql_statements(sql_text)
            con.execute("BEGIN IMMEDIATE")
            try:
                for stmt in statements:
                    con.execute(stmt)
                con.execute(
                    "INSERT INTO schema_migration (filename, applied_at) VALUES (?, ?)",
                    (mig_file.name, _local_iso_now()),
                )
                con.execute("COMMIT")
                applied_now.append(mig_file.name)
            except Exception:
                if con.in_transaction:
                    con.execute("ROLLBACK")
                raise
    except RubberlabError:
        raise
    except (sqlite3.Error, OSError) as exc:
        raise RubberlabError("DB_ERROR", f"Database migration error: {exc}") from exc
    finally:
        con.close()

    return {"db": str(db_path), "applied_migrations": applied_now}


def _insert_revision_and_audit(
    con: sqlite3.Connection,
    formulation_id: str,
    revision: int,
    ingredients: Sequence[ResolvedIngredient],
    event_type: str,
    reason: str | None,
    now_iso: str,
) -> None:
    calc = calculate_mass_balance(ingredients)
    binder_phr_text = (
        canonical_decimal_str(calc.binder_phr) if calc.binder_phr is not None else None
    )
    cur = con.execute(
        """
        INSERT INTO formulation_revision (
            formulation_id, revision, status, basis_type,
            rubber_mass_kg, binder_mass_kg, total_mass_kg,
            binder_loading_phr, reason, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            formulation_id,
            revision,
            FIXED_STATUS,
            "RUBBER_MASS",
            canonical_decimal_str(calc.rubber_mass_kg),
            canonical_decimal_str(calc.binder_mass_kg),
            canonical_decimal_str(calc.total_mass_kg),
            binder_phr_text,
            reason,
            now_iso,
        ),
    )
    revision_id = cur.lastrowid
    for pos, ing in enumerate(ingredients, start=1):
        con.execute(
            """
            INSERT INTO formulation_ingredient (
                revision_id, position, family, grade_id, lot_id, mass_kg
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                revision_id,
                pos,
                ing.family,
                ing.grade_id,
                ing.lot_id,
                canonical_decimal_str(ing.mass_kg),
            ),
        )
    con.execute(
        """
        INSERT INTO audit_event (event_type, formulation_id, revision, at, reason)
        VALUES (?, ?, ?, ?, ?)
        """,
        (event_type, formulation_id, revision, now_iso, reason),
    )


def _validate_ingredient_references(
    con: sqlite3.Connection, ingredients: Sequence[ResolvedIngredient]
) -> None:
    grades: dict[str, sqlite3.Row] = {}
    lots: dict[str, sqlite3.Row] = {}

    # Existence checks first.
    for ing in ingredients:
        if ing.grade_id is not None:
            row = con.execute(
                "SELECT grade_id, family FROM material_grade WHERE grade_id = ?",
                (ing.grade_id,),
            ).fetchone()
            if row is None:
                raise RubberlabError("UNKNOWN_GRADE", f"Unknown grade_id: {ing.grade_id}")
            grades[ing.grade_id] = row
        if ing.lot_id is not None:
            row = con.execute(
                "SELECT lot_id, grade_id FROM material_lot WHERE lot_id = ?",
                (ing.lot_id,),
            ).fetchone()
            if row is None:
                raise RubberlabError("UNKNOWN_LOT", f"Unknown lot_id: {ing.lot_id}")
            lots[ing.lot_id] = row

    # Relation checks second.
    for ing in ingredients:
        if ing.grade_id is not None:
            grade_row = grades[ing.grade_id]
            if grade_row["family"] != ing.family:
                raise RubberlabError(
                    "FAMILY_MISMATCH",
                    f"Grade {ing.grade_id} has family {grade_row['family']}, not {ing.family}",
                )
        if ing.lot_id is not None:
            lot_row = lots[ing.lot_id]
            if ing.grade_id is None or lot_row["grade_id"] != ing.grade_id:
                raise RubberlabError(
                    "LOT_GRADE_MISMATCH",
                    f"Lot {ing.lot_id} belongs to grade {lot_row['grade_id']}, not {ing.grade_id}",
                )


def create_formulation(db_path: Path, payload: Any) -> dict[str, Any]:
    _ensure_initialized(db_path)
    formulation_id, basis, raw_ingredients = validate_create_payload(payload)
    resolved = resolve_ingredients(basis, raw_ingredients)

    con = _connect(db_path)
    try:
        con.execute("BEGIN IMMEDIATE")
        try:
            existing = con.execute(
                "SELECT 1 FROM formulation WHERE formulation_id = ?",
                (formulation_id,),
            ).fetchone()
            if existing is not None:
                raise RubberlabError(
                    "ALREADY_EXISTS",
                    f"Formulation already exists: {formulation_id}",
                )
            _validate_ingredient_references(con, resolved)
            now_iso = _local_iso_now()
            con.execute(
                """
                INSERT INTO formulation (formulation_id, schema_version, created_at)
                VALUES (?, ?, ?)
                """,
                (formulation_id, SCHEMA_VERSION, now_iso),
            )
            _insert_revision_and_audit(
                con=con,
                formulation_id=formulation_id,
                revision=1,
                ingredients=resolved,
                event_type="CREATE_FORMULATION",
                reason="create formulation",
                now_iso=now_iso,
            )
            con.execute("COMMIT")
        except Exception:
            if con.in_transaction:
                con.execute("ROLLBACK")
            raise
    except RubberlabError:
        raise
    except sqlite3.Error as exc:
        raise RubberlabError("DB_ERROR", f"Database error: {exc}") from exc
    finally:
        con.close()

    return {"formulation_id": formulation_id, "revision": 1}


def import_reference(db_path: Path) -> dict[str, Any]:
    _ensure_initialized(db_path)
    resolved = resolve_ingredients(REFERENCE_BASIS, REFERENCE_INGREDIENTS)
    con = _connect(db_path)
    try:
        con.execute("BEGIN IMMEDIATE")
        try:
            existing = con.execute(
                "SELECT 1 FROM formulation WHERE formulation_id = ?",
                (REFERENCE_FORMULATION_ID,),
            ).fetchone()
            if existing is not None:
                raise RubberlabError(
                    "ALREADY_EXISTS",
                    f"Formulation already exists: {REFERENCE_FORMULATION_ID}",
                )
            now_iso = _local_iso_now()
            con.execute(
                """
                INSERT INTO formulation (formulation_id, schema_version, created_at)
                VALUES (?, ?, ?)
                """,
                (REFERENCE_FORMULATION_ID, SCHEMA_VERSION, now_iso),
            )
            _insert_revision_and_audit(
                con=con,
                formulation_id=REFERENCE_FORMULATION_ID,
                revision=1,
                ingredients=resolved,
                event_type="IMPORT_REFERENCE",
                reason="reference batch import (spec 0.2)",
                now_iso=now_iso,
            )
            con.execute("COMMIT")
        except Exception:
            if con.in_transaction:
                con.execute("ROLLBACK")
            raise
    except RubberlabError:
        raise
    except sqlite3.Error as exc:
        raise RubberlabError("DB_ERROR", f"Database error: {exc}") from exc
    finally:
        con.close()

    return {"formulation_id": REFERENCE_FORMULATION_ID, "revision": 1}


def revise_formulation(
    db_path: Path,
    formulation_id: str,
    set_specs: Sequence[str],
    grade_specs: Sequence[str],
    lot_specs: Sequence[str],
    reason: str | None,
) -> dict[str, Any]:
    if reason is None or not reason.strip():
        raise RubberlabError("REASON_REQUIRED", "A non-empty --reason is required")
    _ensure_initialized(db_path)

    con = _connect(db_path)
    try:
        con.execute("BEGIN IMMEDIATE")
        try:
            form_row = con.execute(
                "SELECT formulation_id FROM formulation WHERE formulation_id = ?",
                (formulation_id,),
            ).fetchone()
            if form_row is None:
                raise RubberlabError("NOT_FOUND", f"Formulation not found: {formulation_id}")
            _check_formulation_history_consistent(con, formulation_id)

            latest_rev = con.execute(
                """
                SELECT revision_id, revision, rubber_mass_kg
                FROM formulation_revision
                WHERE formulation_id = ?
                ORDER BY revision DESC
                LIMIT 1
                """,
                (formulation_id,),
            ).fetchone()
            if latest_rev is None:
                raise RubberlabError("NOT_FOUND", f"No revision found for: {formulation_id}")

            ing_rows = con.execute(
                """
                SELECT family, grade_id, lot_id, mass_kg
                FROM formulation_ingredient
                WHERE revision_id = ?
                ORDER BY position ASC
                """,
                (latest_rev["revision_id"],),
            ).fetchall()

            previous_ingredients = [
                ResolvedIngredient(
                    family=row["family"],
                    mass_kg=Decimal(row["mass_kg"]),
                    grade_id=row["grade_id"],
                    lot_id=row["lot_id"],
                )
                for row in ing_rows
            ]

            new_ingredients = revise_ingredients(
                previous_ingredients=previous_ingredients,
                set_specs=set_specs,
                grade_specs=grade_specs,
                lot_specs=lot_specs,
            )
            _validate_ingredient_references(con, new_ingredients)

            new_revision = int(latest_rev["revision"]) + 1
            now_iso = _local_iso_now()
            _insert_revision_and_audit(
                con=con,
                formulation_id=formulation_id,
                revision=new_revision,
                ingredients=new_ingredients,
                event_type="REVISE_FORMULATION",
                reason=reason.strip(),
                now_iso=now_iso,
            )
            con.execute("COMMIT")
        except Exception:
            if con.in_transaction:
                con.execute("ROLLBACK")
            raise
    except RubberlabError:
        raise
    except sqlite3.Error as exc:
        raise RubberlabError("DB_ERROR", f"Database error: {exc}") from exc
    finally:
        con.close()

    return {"formulation_id": formulation_id, "revision": new_revision}


def _check_formulation_history_consistent(
    con: sqlite3.Connection, formulation_id: str
) -> None:
    rev_rows = con.execute(
        "SELECT revision FROM formulation_revision WHERE formulation_id = ?",
        (formulation_id,),
    ).fetchall()
    event_rows = con.execute(
        "SELECT revision FROM audit_event WHERE formulation_id = ?",
        (formulation_id,),
    ).fetchall()
    revision_numbers = [int(row["revision"]) for row in rev_rows]
    event_revisions = [row["revision"] for row in event_rows]
    if not is_history_consistent(revision_numbers, event_revisions):
        raise RubberlabError(
            "HISTORY_INCONSISTENT",
            f"Formulation history is inconsistent for: {formulation_id}",
        )


def _load_revision_record(
    con: sqlite3.Connection, formulation_id: str, revision: int | None
) -> dict[str, Any]:
    form_row = con.execute(
        "SELECT formulation_id, schema_version FROM formulation WHERE formulation_id = ?",
        (formulation_id,),
    ).fetchone()
    if form_row is None:
        raise RubberlabError("NOT_FOUND", f"Formulation not found: {formulation_id}")
    _check_formulation_history_consistent(con, formulation_id)

    if revision is None:
        rev_row = con.execute(
            """
            SELECT * FROM formulation_revision
            WHERE formulation_id = ?
            ORDER BY revision DESC
            LIMIT 1
            """,
            (formulation_id,),
        ).fetchone()
    else:
        rev_row = con.execute(
            """
            SELECT * FROM formulation_revision
            WHERE formulation_id = ? AND revision = ?
            """,
            (formulation_id, revision),
        ).fetchone()

    if rev_row is None:
        raise RubberlabError(
            "NOT_FOUND",
            f"Formulation revision not found: {formulation_id} rev {revision}",
        )

    ing_rows = con.execute(
        """
        SELECT family, grade_id, lot_id, mass_kg
        FROM formulation_ingredient
        WHERE revision_id = ?
        ORDER BY position ASC
        """,
        (rev_row["revision_id"],),
    ).fetchall()

    ingredients = [
        ResolvedIngredient(
            family=row["family"],
            mass_kg=Decimal(row["mass_kg"]),
            grade_id=row["grade_id"],
            lot_id=row["lot_id"],
        )
        for row in ing_rows
    ]
    calc = calculate_mass_balance(ingredients)
    validation = evaluate_validation(
        ingredients=ingredients,
        stored_rubber_mass_kg=Decimal(rev_row["rubber_mass_kg"]),
        stored_total_mass_kg=Decimal(rev_row["total_mass_kg"]),
    )

    return {
        "schema_version": form_row["schema_version"],
        "formulation_id": form_row["formulation_id"],
        "revision": int(rev_row["revision"]),
        "status": FIXED_STATUS,
        "basis": {
            "type": rev_row["basis_type"],
            "rubber_mass_kg": calc.rubber_mass_kg,
            "binder_loading_phr": calc.binder_phr,
        },
        "ingredients": [
            {
                "family": ing.family,
                "grade_id": ing.grade_id,
                "lot_id": ing.lot_id,
                "mass_kg": ing.mass_kg,
            }
            for ing in ingredients
        ],
        "calculated": {
            "rubber_mass_kg": calc.rubber_mass_kg,
            "binder_mass_kg": calc.binder_mass_kg,
            "total_mass_kg": calc.total_mass_kg,
            "binder_phr": calc.binder_phr,
            "fraction_of_rubber": calc.fraction_of_rubber,
            "fraction_of_total": calc.fraction_of_total,
        },
        "validation": validation,
    }


def _read_revision_record(
    db_path: Path, formulation_id: str, revision: int | None = None
) -> dict[str, Any]:
    _ensure_initialized(db_path)
    con = _connect(db_path)
    try:
        con.execute("BEGIN")
        try:
            return _load_revision_record(con, formulation_id, revision)
        finally:
            if con.in_transaction:
                con.execute("ROLLBACK")
    except RubberlabError:
        raise
    except sqlite3.Error as exc:
        raise RubberlabError("DB_ERROR", f"Database error: {exc}") from exc
    finally:
        con.close()


def show_formulation(
    db_path: Path, formulation_id: str, revision: int | None = None
) -> dict[str, Any]:
    record = _read_revision_record(db_path, formulation_id, revision)
    return {"formulation": record}


def validate_formulation(
    db_path: Path, formulation_id: str, revision: int | None = None
) -> dict[str, Any]:
    record = _read_revision_record(db_path, formulation_id, revision)
    validation = record["validation"]
    readiness, blocking = evaluate_readiness(validation)
    return {
        "formulation_id": record["formulation_id"],
        "revision": record["revision"],
        "validation": validation,
        "production_readiness": readiness,
        "blocking": blocking,
    }


def list_audit_events(db_path: Path) -> dict[str, Any]:
    _ensure_initialized(db_path)
    con = _connect(db_path)
    try:
        rows = con.execute(
            """
            SELECT event_type, formulation_id, revision, at, reason
            FROM audit_event
            ORDER BY event_id ASC
            """
        ).fetchall()
    except RubberlabError:
        raise
    except sqlite3.Error as exc:
        raise RubberlabError("DB_ERROR", f"Database error: {exc}") from exc
    finally:
        con.close()
    events = [
        {
            "type": row["event_type"],
            "formulation_id": row["formulation_id"],
            "revision": row["revision"],
            "at": row["at"],
            "reason": row["reason"],
        }
        for row in rows
    ]
    return {"events": events}


_VALID_DOC_TYPES: frozenset[str] = frozenset({"TDS", "SDS", "COA"})


def _get_or_create_supplier(con: sqlite3.Connection, supplier_name: str, now_iso: str) -> str:
    name = validate_strict_id(supplier_name, "supplier")
    row = con.execute(
        "SELECT supplier_id FROM supplier WHERE name = ?",
        (name,),
    ).fetchone()
    if row is not None:
        return str(row["supplier_id"])
    supplier_id = str(uuid.uuid4())
    con.execute(
        "INSERT INTO supplier (supplier_id, name, created_at) VALUES (?, ?, ?)",
        (supplier_id, name, now_iso),
    )
    return supplier_id


def add_document(
    db_path: Path,
    doc_id: str,
    doc_type: str,
    supplier_name: str,
    title: str,
    revision: str,
    file_path: Path,
) -> dict[str, Any]:
    doc_id = validate_strict_id(doc_id, "doc_id")
    supplier_name = validate_strict_id(supplier_name, "supplier")
    title = validate_strict_id(title, "title")
    revision = validate_strict_id(revision, "revision")
    if doc_type not in _VALID_DOC_TYPES:
        raise RubberlabError(
            "INVALID_ARGUMENTS",
            f"Document type must be one of {sorted(_VALID_DOC_TYPES)}, got {doc_type!r}",
        )
    if not file_path.is_file():
        raise RubberlabError("FILE_NOT_FOUND", f"Document file not found: {file_path}")
    resolved_path = file_path.resolve()
    _ensure_initialized(db_path)
    sha256 = hashlib.sha256(resolved_path.read_bytes()).hexdigest()

    con = _connect(db_path)
    try:
        con.execute("BEGIN IMMEDIATE")
        try:
            existing = con.execute(
                "SELECT 1 FROM supplier_document WHERE document_id = ?",
                (doc_id,),
            ).fetchone()
            if existing is not None:
                raise RubberlabError("ALREADY_EXISTS", f"Document already exists: {doc_id}")
            now_iso = _local_iso_now()
            supplier_id = _get_or_create_supplier(con, supplier_name, now_iso)
            con.execute(
                """
                INSERT INTO supplier_document (
                    document_id, document_type, supplier_id,
                    title, revision, file_path, sha256, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    doc_id,
                    doc_type,
                    supplier_id,
                    title,
                    revision,
                    str(resolved_path),
                    sha256,
                    now_iso,
                ),
            )
            con.execute("COMMIT")
        except Exception:
            if con.in_transaction:
                con.execute("ROLLBACK")
            raise
    except RubberlabError:
        raise
    except sqlite3.Error as exc:
        raise RubberlabError("DB_ERROR", f"Database error: {exc}") from exc
    finally:
        con.close()

    return {"doc_id": doc_id, "sha256": sha256}


def add_grade(
    db_path: Path,
    grade_id: str,
    family: str,
    supplier_name: str,
    grade_code: str,
    tds_doc_id: str,
    sds_doc_id: str | None = None,
) -> dict[str, Any]:
    grade_id = validate_strict_id(grade_id, "grade_id")
    validated_family = validate_family(family)
    supplier_name = validate_strict_id(supplier_name, "supplier")
    grade_code = validate_strict_id(grade_code, "grade_code")
    tds_doc_id = validate_strict_id(tds_doc_id, "tds_doc")
    if sds_doc_id is not None:
        sds_doc_id = validate_strict_id(sds_doc_id, "sds_doc")
    _ensure_initialized(db_path)
    con = _connect(db_path)
    try:
        con.execute("BEGIN IMMEDIATE")
        try:
            doc_row = con.execute(
                """
                SELECT d.document_id, d.document_type, d.supplier_id, s.name AS supplier_name
                FROM supplier_document d
                JOIN supplier s ON s.supplier_id = d.supplier_id
                WHERE d.document_id = ?
                """,
                (tds_doc_id,),
            ).fetchone()
            if doc_row is None:
                raise RubberlabError("UNKNOWN_DOCUMENT", f"Unknown TDS document: {tds_doc_id}")

            existing = con.execute(
                "SELECT 1 FROM material_grade WHERE grade_id = ?",
                (grade_id,),
            ).fetchone()
            if existing is not None:
                raise RubberlabError("ALREADY_EXISTS", f"Grade already exists: {grade_id}")

            if doc_row["document_type"] != "TDS":
                raise RubberlabError(
                    "DOCUMENT_TYPE_MISMATCH",
                    f"Document {tds_doc_id} has type {doc_row['document_type']}, expected TDS",
                )

            if doc_row["supplier_name"] != supplier_name:
                raise RubberlabError(
                    "SUPPLIER_MISMATCH",
                    f"Document {tds_doc_id} belongs to supplier {doc_row['supplier_name']!r}, not {supplier_name!r}",
                )

            if sds_doc_id is not None:
                sds_row = con.execute(
                    """
                    SELECT d.document_id, d.document_type, d.supplier_id, s.name AS supplier_name
                    FROM supplier_document d
                    JOIN supplier s ON s.supplier_id = d.supplier_id
                    WHERE d.document_id = ?
                    """,
                    (sds_doc_id,),
                ).fetchone()
                if sds_row is None:
                    raise RubberlabError("UNKNOWN_DOCUMENT", f"Unknown SDS document: {sds_doc_id}")
                if sds_row["document_type"] != "SDS":
                    raise RubberlabError(
                        "DOCUMENT_TYPE_MISMATCH",
                        f"Document {sds_doc_id} has type {sds_row['document_type']}, expected SDS",
                    )
                if sds_row["supplier_id"] != doc_row["supplier_id"]:
                    raise RubberlabError(
                        "SUPPLIER_MISMATCH",
                        f"Document {sds_doc_id} belongs to supplier {sds_row['supplier_name']!r}, not {supplier_name!r}",
                    )

            dup_grade = con.execute(
                "SELECT 1 FROM material_grade WHERE supplier_id = ? AND grade_code = ?",
                (doc_row["supplier_id"], grade_code),
            ).fetchone()
            if dup_grade is not None:
                raise RubberlabError(
                    "DUPLICATE_GRADE",
                    f"Grade already registered for supplier {supplier_name!r} and code {grade_code!r}",
                )

            now_iso = _local_iso_now()
            con.execute(
                """
                INSERT INTO material_grade (
                    grade_id, family, supplier_id, grade_code,
                    tds_document_id, sds_document_id, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    grade_id,
                    validated_family,
                    doc_row["supplier_id"],
                    grade_code,
                    tds_doc_id,
                    sds_doc_id,
                    now_iso,
                ),
            )
            con.execute("COMMIT")
        except Exception:
            if con.in_transaction:
                con.execute("ROLLBACK")
            raise
    except RubberlabError:
        raise
    except sqlite3.Error as exc:
        raise RubberlabError("DB_ERROR", f"Database error: {exc}") from exc
    finally:
        con.close()

    return {
        "grade_id": grade_id,
        "approval_status": "QUARANTINED",
        "data_quality": "UNKNOWN",
    }


def add_lot(
    db_path: Path,
    lot_id: str,
    grade_id: str,
    supplier_lot: str,
    coa_doc_id: str | None = None,
) -> dict[str, Any]:
    lot_id = validate_strict_id(lot_id, "lot_id")
    grade_id = validate_strict_id(grade_id, "grade_id")
    supplier_lot = validate_strict_id(supplier_lot, "supplier_lot")
    if coa_doc_id is not None:
        coa_doc_id = validate_strict_id(coa_doc_id, "coa_doc")
    _ensure_initialized(db_path)
    con = _connect(db_path)
    try:
        con.execute("BEGIN IMMEDIATE")
        try:
            grade_row = con.execute(
                "SELECT grade_id, supplier_id FROM material_grade WHERE grade_id = ?",
                (grade_id,),
            ).fetchone()
            if grade_row is None:
                raise RubberlabError("UNKNOWN_GRADE", f"Unknown grade_id: {grade_id}")

            existing = con.execute(
                "SELECT 1 FROM material_lot WHERE lot_id = ?",
                (lot_id,),
            ).fetchone()
            if existing is not None:
                raise RubberlabError("ALREADY_EXISTS", f"Lot already exists: {lot_id}")

            if coa_doc_id is not None:
                coa_row = con.execute(
                    """
                    SELECT d.document_id, d.document_type, d.supplier_id, s.name AS supplier_name
                    FROM supplier_document d
                    JOIN supplier s ON s.supplier_id = d.supplier_id
                    WHERE d.document_id = ?
                    """,
                    (coa_doc_id,),
                ).fetchone()
                if coa_row is None:
                    raise RubberlabError("UNKNOWN_DOCUMENT", f"Unknown COA document: {coa_doc_id}")
                if coa_row["document_type"] != "COA":
                    raise RubberlabError(
                        "DOCUMENT_TYPE_MISMATCH",
                        f"Document {coa_doc_id} has type {coa_row['document_type']}, expected COA",
                    )
                if coa_row["supplier_id"] != grade_row["supplier_id"]:
                    raise RubberlabError(
                        "SUPPLIER_MISMATCH",
                        f"Document {coa_doc_id} belongs to supplier {coa_row['supplier_name']!r}, not the grade's supplier",
                    )

            dup_lot = con.execute(
                "SELECT 1 FROM material_lot WHERE grade_id = ? AND supplier_lot = ?",
                (grade_id, supplier_lot),
            ).fetchone()
            if dup_lot is not None:
                raise RubberlabError(
                    "DUPLICATE_LOT",
                    f"Lot {supplier_lot!r} already registered for grade {grade_id!r}",
                )

            now_iso = _local_iso_now()
            con.execute(
                """
                INSERT INTO material_lot (lot_id, grade_id, supplier_lot, coa_document_id, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (lot_id, grade_id, supplier_lot, coa_doc_id, now_iso),
            )
            con.execute("COMMIT")
        except Exception:
            if con.in_transaction:
                con.execute("ROLLBACK")
            raise
    except RubberlabError:
        raise
    except sqlite3.Error as exc:
        raise RubberlabError("DB_ERROR", f"Database error: {exc}") from exc
    finally:
        con.close()

    return {"lot_id": lot_id, "grade_id": grade_id}


def verify_documents(db_path: Path) -> dict[str, Any]:
    _ensure_initialized(db_path)
    con = _connect(db_path)
    try:
        con.execute("BEGIN")
        try:
            rows = con.execute(
                """
                SELECT d.document_id, d.document_type, s.name AS supplier_name,
                       d.title, d.revision, d.file_path, d.sha256
                FROM supplier_document d
                JOIN supplier s ON s.supplier_id = d.supplier_id
                ORDER BY d.document_id ASC
                """
            ).fetchall()
        finally:
            if con.in_transaction:
                con.execute("ROLLBACK")
    except RubberlabError:
        raise
    except sqlite3.Error as exc:
        raise RubberlabError("DB_ERROR", f"Database error: {exc}") from exc
    finally:
        con.close()

    counts = {"MATCH": 0, "CHANGED": 0, "MISSING": 0}
    documents: list[dict[str, Any]] = []
    for row in rows:
        stored_path = str(row["file_path"])
        stored_sha = str(row["sha256"])
        status = "MISSING"
        if os.path.isabs(stored_path):
            candidate = Path(stored_path)
            if candidate.is_file():
                try:
                    fresh_sha = hashlib.sha256(candidate.read_bytes()).hexdigest()
                except OSError:
                    status = "MISSING"
                else:
                    status = "MATCH" if fresh_sha == stored_sha else "CHANGED"
        counts[status] += 1
        documents.append(
            {
                "doc_id": str(row["document_id"]),
                "type": str(row["document_type"]),
                "supplier": str(row["supplier_name"]),
                "title": str(row["title"]),
                "revision": str(row["revision"]),
                "file_path": stored_path,
                "sha256": stored_sha,
                "status": status,
            }
        )

    return {"documents": documents, "counts": counts}


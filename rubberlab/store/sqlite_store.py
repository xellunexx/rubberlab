"""SQLite store with transactional migrations and append-only formulation history."""

import hashlib
import json
import os
import re
import sqlite3
import uuid
from datetime import datetime
from decimal import Decimal, InvalidOperation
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
        # REPLACE fires the no-delete triggers only with this on.
        con.execute("PRAGMA recursive_triggers = ON")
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


# ---------------------------------------------------------------------------
# Slice 1 (P1-Core) additive store helpers — pure Decimal, zero float
# ---------------------------------------------------------------------------

_VALID_PROPERTY_SOURCE_TYPES: frozenset[str] = frozenset(
    {"MEASURED", "SUPPLIER_DECLARED", "LITERATURE", "INFERRED"}
)
_VALID_INSPECTION_DISPOSITIONS: frozenset[str] = frozenset(
    {"QUARANTINED", "PASS", "FAIL", "HOLD"}
)
_VALID_TRACE_ENTITY_TYPES: frozenset[str] = frozenset(
    {"document", "supplier", "grade", "lot", "formulation"}
)


def _optional_decimal_text(value: Any, field_name: str) -> str | None:
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        raise RubberlabError("INVALID_ARGUMENTS", f"{field_name} must be a decimal number")
    try:
        dec = Decimal(str(value).strip())
    except InvalidOperation as exc:
        raise RubberlabError("INVALID_ARGUMENTS", f"{field_name} must be a valid decimal: {value!r}") from exc
    if not dec.is_finite() or dec < Decimal("0"):
        raise RubberlabError("INVALID_ARGUMENTS", f"{field_name} must be finite and non-negative")
    return canonical_decimal_str(dec)


def list_formulations(db_path: Path) -> dict[str, Any]:
    """List formulations with per-formulation history consistency verification."""
    _ensure_initialized(db_path)
    con = _connect(db_path)
    try:
        con.execute("BEGIN")
        try:
            form_rows = con.execute(
                """
                SELECT formulation_id, schema_version, created_at
                FROM formulation
                ORDER BY created_at DESC, formulation_id ASC
                """
            ).fetchall()

            items: list[dict[str, Any]] = []
            inconsistent_ids: list[str] = []
            for frow in form_rows:
                fid = str(frow["formulation_id"])
                history_status = "CONSISTENT"
                history_error: str | None = None
                try:
                    _check_formulation_history_consistent(con, fid)
                except RubberlabError as exc:
                    history_status = "INCONSISTENT"
                    history_error = exc.code
                    inconsistent_ids.append(fid)

                rev_count_row = con.execute(
                    "SELECT COUNT(*) AS cnt FROM formulation_revision WHERE formulation_id = ?",
                    (fid,),
                ).fetchone()
                rev_count = int(rev_count_row["cnt"]) if rev_count_row is not None else 0

                latest_row = con.execute(
                    """
                    SELECT revision, status, rubber_mass_kg, binder_mass_kg,
                           total_mass_kg, binder_loading_phr, reason, created_at
                    FROM formulation_revision
                    WHERE formulation_id = ?
                    ORDER BY revision DESC
                    LIMIT 1
                    """,
                    (fid,),
                ).fetchone()

                if latest_row is None or history_status != "CONSISTENT":
                    items.append(
                        {
                            "formulation_id": fid,
                            "schema_version": str(frow["schema_version"]),
                            "created_at": str(frow["created_at"]),
                            "history_status": history_status,
                            "history_error": history_error or "HISTORY_INCONSISTENT",
                            "latest_revision": int(latest_row["revision"]) if latest_row is not None else None,
                            "revision_count": rev_count,
                            "status": FIXED_STATUS,
                            "rubber_mass_kg": Decimal(latest_row["rubber_mass_kg"]) if latest_row is not None else None,
                            "binder_mass_kg": Decimal(latest_row["binder_mass_kg"]) if latest_row is not None else None,
                            "total_mass_kg": Decimal(latest_row["total_mass_kg"]) if latest_row is not None else None,
                            "binder_phr": (
                                Decimal(latest_row["binder_loading_phr"])
                                if latest_row is not None and latest_row["binder_loading_phr"] is not None
                                else None
                            ),
                        }
                    )
                else:
                    items.append(
                        {
                            "formulation_id": fid,
                            "schema_version": str(frow["schema_version"]),
                            "created_at": str(frow["created_at"]),
                            "updated_at": str(latest_row["created_at"]),
                            "history_status": "CONSISTENT",
                            "history_error": None,
                            "latest_revision": int(latest_row["revision"]),
                            "revision_count": rev_count,
                            "status": str(latest_row["status"]),
                            "rubber_mass_kg": Decimal(latest_row["rubber_mass_kg"]),
                            "binder_mass_kg": Decimal(latest_row["binder_mass_kg"]),
                            "total_mass_kg": Decimal(latest_row["total_mass_kg"]),
                            "binder_phr": (
                                Decimal(latest_row["binder_loading_phr"])
                                if latest_row["binder_loading_phr"] is not None
                                else None
                            ),
                            "reason": latest_row["reason"],
                        }
                    )
        finally:
            if con.in_transaction:
                con.execute("ROLLBACK")
    except RubberlabError:
        raise
    except sqlite3.Error as exc:
        raise RubberlabError("DB_ERROR", f"Database error: {exc}") from exc
    finally:
        con.close()

    return {
        "formulations": items,
        "has_inconsistent_history": bool(inconsistent_ids),
        "inconsistent_formulation_ids": inconsistent_ids,
    }


def get_formulation_detail_snapshot(
    db_path: Path, formulation_id: str, revision: int | None = None
) -> dict[str, Any]:
    """Read formulation + validation + readiness + revisions in ONE atomic transaction."""
    _ensure_initialized(db_path)
    con = _connect(db_path)
    try:
        con.execute("BEGIN")
        try:
            record = _load_revision_record(con, formulation_id, revision)
            validation = record["validation"]
            readiness, blocking = evaluate_readiness(validation)
            rev_rows = con.execute(
                """
                SELECT revision, created_at, reason, total_mass_kg, binder_loading_phr
                FROM formulation_revision
                WHERE formulation_id = ?
                ORDER BY revision ASC
                """,
                (formulation_id,),
            ).fetchall()
            revisions = [
                {
                    "revision": int(r["revision"]),
                    "created_at": str(r["created_at"]),
                    "reason": r["reason"],
                    "total_mass_kg": Decimal(r["total_mass_kg"]),
                    "binder_phr": (
                        Decimal(r["binder_loading_phr"])
                        if r["binder_loading_phr"] is not None
                        else None
                    ),
                }
                for r in rev_rows
            ]

            compat_row = con.execute(
                """
                SELECT assessment_id, binder_system_type, verdict, hazards_json,
                       evidence_doc_ids_json, reviewer, created_at
                FROM compatibility_assessment
                WHERE formulation_id = ? AND revision = ?
                ORDER BY created_at DESC
                LIMIT 1
                """,
                (formulation_id, record["revision"]),
            ).fetchone()
            compatibility_summary: dict[str, Any] | None = None
            if compat_row is not None:
                compatibility_summary = {
                    "assessment_id": str(compat_row["assessment_id"]),
                    "binder_system_type": str(compat_row["binder_system_type"]),
                    "verdict": str(compat_row["verdict"]),
                    "hazards": json.loads(compat_row["hazards_json"]),
                    "evidence_doc_ids": json.loads(compat_row["evidence_doc_ids_json"]),
                    "reviewer": compat_row["reviewer"],
                    "created_at": str(compat_row["created_at"]),
                }
        finally:
            if con.in_transaction:
                con.execute("ROLLBACK")
    except RubberlabError:
        raise
    except sqlite3.Error as exc:
        raise RubberlabError("DB_ERROR", f"Database error: {exc}") from exc
    finally:
        con.close()

    return {
        "formulation": record,
        "validation": validation,
        "production_readiness": readiness,
        "blocking": blocking,
        "revisions": revisions,
        "compatibility_summary": compatibility_summary,
    }


def list_registry(db_path: Path) -> dict[str, Any]:
    """Return suppliers, documents, grades, lots, properties, and incoming inspections atomically."""
    _ensure_initialized(db_path)
    con = _connect(db_path)
    try:
        con.execute("BEGIN")
        try:
            suppliers = [
                {
                    "supplier_id": str(r["supplier_id"]),
                    "name": str(r["name"]),
                    "created_at": str(r["created_at"]),
                }
                for r in con.execute(
                    "SELECT supplier_id, name, created_at FROM supplier ORDER BY name ASC"
                ).fetchall()
            ]
            documents = [
                {
                    "doc_id": str(r["document_id"]),
                    "type": str(r["document_type"]),
                    "supplier": str(r["supplier_name"]),
                    "title": str(r["title"]),
                    "revision": str(r["revision"]),
                    "file_path": str(r["file_path"]),
                    "sha256": str(r["sha256"]),
                    "created_at": str(r["created_at"]),
                }
                for r in con.execute(
                    """
                    SELECT d.document_id, d.document_type, s.name AS supplier_name,
                           d.title, d.revision, d.file_path, d.sha256, d.created_at
                    FROM supplier_document d
                    JOIN supplier s ON s.supplier_id = d.supplier_id
                    ORDER BY d.document_id ASC
                    """
                ).fetchall()
            ]
            grades = [
                {
                    "grade_id": str(r["grade_id"]),
                    "family": str(r["family"]),
                    "supplier": str(r["supplier_name"]),
                    "grade_code": str(r["grade_code"]),
                    "tds_doc_id": str(r["tds_document_id"]),
                    "sds_doc_id": str(r["sds_document_id"]) if r["sds_document_id"] is not None else None,
                    "approval_status": str(r["approval_status"]),
                    "data_quality": str(r["data_quality"]),
                    "created_at": str(r["created_at"]),
                }
                for r in con.execute(
                    """
                    SELECT g.grade_id, g.family, s.name AS supplier_name, g.grade_code,
                           g.tds_document_id, g.sds_document_id, g.approval_status,
                           g.data_quality, g.created_at
                    FROM material_grade g
                    JOIN supplier s ON s.supplier_id = g.supplier_id
                    ORDER BY g.grade_id ASC
                    """
                ).fetchall()
            ]
            lots = [
                {
                    "lot_id": str(r["lot_id"]),
                    "grade_id": str(r["grade_id"]),
                    "family": str(r["family"]),
                    "supplier_lot": str(r["supplier_lot"]),
                    "coa_doc_id": str(r["coa_document_id"]) if r["coa_document_id"] is not None else None,
                    "created_at": str(r["created_at"]),
                }
                for r in con.execute(
                    """
                    SELECT l.lot_id, l.grade_id, g.family, l.supplier_lot,
                           l.coa_document_id, l.created_at
                    FROM material_lot l
                    JOIN material_grade g ON g.grade_id = l.grade_id
                    ORDER BY l.lot_id ASC
                    """
                ).fetchall()
            ]
            properties = [
                {
                    "property_value_id": str(r["property_value_id"]),
                    "grade_id": r["grade_id"],
                    "lot_id": r["lot_id"],
                    "property_name": str(r["property_name"]),
                    "value_text": str(r["value_text"]),
                    "unit": str(r["unit"]),
                    "test_method": r["test_method"],
                    "source_type": str(r["source_type"]),
                    "source_document_id": str(r["source_document_id"]),
                    "created_at": str(r["created_at"]),
                }
                for r in con.execute(
                    """
                    SELECT property_value_id, grade_id, lot_id, property_name, value_text,
                           unit, test_method, source_type, source_document_id, created_at
                    FROM material_property_value
                    ORDER BY created_at DESC, property_value_id ASC
                    """
                ).fetchall()
            ]
            inspections = [
                {
                    "inspection_id": str(r["inspection_id"]),
                    "lot_id": str(r["lot_id"]),
                    "moisture_pct": r["moisture_pct"],
                    "bulk_density_kg_m3": r["bulk_density_kg_m3"],
                    "true_density_kg_m3": r["true_density_kg_m3"],
                    "psd": json.loads(r["psd_json"]) if r["psd_json"] else None,
                    "contamination": json.loads(r["contamination_json"]) if r["contamination_json"] else None,
                    "test_method": r["test_method"],
                    "measured_at": r["measured_at"],
                    "inspector": r["inspector"],
                    "disposition": str(r["disposition"]),
                    "created_at": str(r["created_at"]),
                }
                for r in con.execute(
                    """
                    SELECT inspection_id, lot_id, moisture_pct, bulk_density_kg_m3,
                           true_density_kg_m3, psd_json, contamination_json, test_method,
                           measured_at, inspector, disposition, created_at
                    FROM incoming_inspection
                    ORDER BY created_at DESC, inspection_id ASC
                    """
                ).fetchall()
            ]
        finally:
            if con.in_transaction:
                con.execute("ROLLBACK")
    except RubberlabError:
        raise
    except sqlite3.Error as exc:
        raise RubberlabError("DB_ERROR", f"Database error: {exc}") from exc
    finally:
        con.close()

    return {
        "suppliers": suppliers,
        "documents": documents,
        "grades": grades,
        "lots": lots,
        "material_properties": properties,
        "incoming_inspections": inspections,
    }


def seed_scientific_references(db_path: Path) -> dict[str, Any]:
    """Idempotently seed all 16 PubChem CIDs and 23 OpenAlex DOIs from offline seed_pack."""
    from rubberlab.science.seed_pack import OPENALEX_CITATIONS, PUBCHEM_COMPOUNDS

    _ensure_initialized(db_path)
    con = _connect(db_path)
    inserted_pubchem = 0
    inserted_openalex = 0
    try:
        con.execute("BEGIN IMMEDIATE")
        try:
            for item in PUBCHEM_COMPOUNDS:
                ghs = item.get("ghs_summary") or {}
                cur = con.execute(
                    """
                    INSERT OR IGNORE INTO chemical_reference (
                        chem_key, material_family, substance_name, engineering_role,
                        pubchem_cid, molecular_formula, molecular_weight_g_mol,
                        canonical_smiles, iupac_name, inchikey, ghs_signal_word,
                        ghs_h_codes_json, ghs_pictograms_json, pubchem_url,
                        access_date, epistemic_tag
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'CALCULATED')
                    """,
                    (
                        str(item["key"]),
                        str(item["material_family"]),
                        str(item["query_name"]),
                        item.get("engineering_role"),
                        int(item["cid"]),
                        str(item["molecular_formula"]),
                        str(item["molecular_weight_g_mol"]),
                        str(item["canonical_smiles"]),
                        item.get("iupac_name"),
                        item.get("inchikey"),
                        ghs.get("signal_word"),
                        json.dumps(ghs.get("h_codes") or [], ensure_ascii=False),
                        json.dumps(ghs.get("pictograms") or [], ensure_ascii=False),
                        str(item["pubchem_url"]),
                        str(item["access_date"]),
                    ),
                )
                if cur.rowcount > 0:
                    inserted_pubchem += 1

            for idx, cit in enumerate(OPENALEX_CITATIONS, start=1):
                cid_str = f"CIT-{idx:03d}"
                cur = con.execute(
                    """
                    INSERT OR IGNORE INTO literature_citation (
                        citation_id, topic, topic_label, doi, openalex_id,
                        title, authors_json, publication_year, venue,
                        cited_by_count, abstract_excerpt, access_date, spec_tier
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 4)
                    """,
                    (
                        cid_str,
                        str(cit["topic"]),
                        cit.get("topic_label"),
                        str(cit["doi"]),
                        str(cit["openalex_id"]),
                        str(cit["title"]),
                        json.dumps(cit.get("authors") or [], ensure_ascii=False),
                        int(cit["publication_year"]) if cit.get("publication_year") is not None else None,
                        cit.get("venue"),
                        int(cit["cited_by_count"]) if cit.get("cited_by_count") is not None else None,
                        cit.get("abstract_excerpt") or "",
                        str(cit["access_date"]),
                    ),
                )
                if cur.rowcount > 0:
                    inserted_openalex += 1

            pubchem_count = int(con.execute("SELECT COUNT(*) FROM chemical_reference").fetchone()[0])
            openalex_count = int(con.execute("SELECT COUNT(*) FROM literature_citation").fetchone()[0])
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
        "pubchem_count": pubchem_count,
        "openalex_count": openalex_count,
        "inserted_pubchem": inserted_pubchem,
        "inserted_openalex": inserted_openalex,
    }


def list_chemical_references(
    db_path: Path, material_family: str | None = None
) -> dict[str, Any]:
    _ensure_initialized(db_path)
    con = _connect(db_path)
    try:
        con.execute("BEGIN")
        try:
            if material_family:
                rows = con.execute(
                    """
                    SELECT * FROM chemical_reference
                    WHERE material_family = ?
                    ORDER BY material_family ASC, chem_key ASC
                    """,
                    (material_family.strip().upper(),),
                ).fetchall()
            else:
                rows = con.execute(
                    "SELECT * FROM chemical_reference ORDER BY material_family ASC, chem_key ASC"
                ).fetchall()
        finally:
            if con.in_transaction:
                con.execute("ROLLBACK")
    except sqlite3.Error as exc:
        raise RubberlabError("DB_ERROR", f"Database error: {exc}") from exc
    finally:
        con.close()

    substances = [
        {
            "chem_key": str(r["chem_key"]),
            "material_family": str(r["material_family"]),
            "substance_name": str(r["substance_name"]),
            "engineering_role": r["engineering_role"],
            "pubchem_cid": int(r["pubchem_cid"]),
            "molecular_formula": str(r["molecular_formula"]),
            "molecular_weight_g_mol": str(r["molecular_weight_g_mol"]),
            "canonical_smiles": str(r["canonical_smiles"]),
            "iupac_name": r["iupac_name"],
            "inchikey": r["inchikey"],
            "ghs_signal_word": r["ghs_signal_word"],
            "ghs_h_codes": json.loads(r["ghs_h_codes_json"]),
            "ghs_pictograms": json.loads(r["ghs_pictograms_json"]) if r["ghs_pictograms_json"] else [],
            "pubchem_url": str(r["pubchem_url"]),
            "access_date": str(r["access_date"]),
            "epistemic_tag": str(r["epistemic_tag"]),
        }
        for r in rows
    ]
    return {"substances": substances, "count": len(substances)}


def list_literature_citations(
    db_path: Path, topic: str | None = None
) -> dict[str, Any]:
    _ensure_initialized(db_path)
    con = _connect(db_path)
    try:
        con.execute("BEGIN")
        try:
            if topic:
                rows = con.execute(
                    """
                    SELECT * FROM literature_citation
                    WHERE topic = ?
                    ORDER BY cited_by_count DESC, citation_id ASC
                    """,
                    (topic.strip().upper(),),
                ).fetchall()
            else:
                rows = con.execute(
                    "SELECT * FROM literature_citation ORDER BY topic ASC, cited_by_count DESC, citation_id ASC"
                ).fetchall()
        finally:
            if con.in_transaction:
                con.execute("ROLLBACK")
    except sqlite3.Error as exc:
        raise RubberlabError("DB_ERROR", f"Database error: {exc}") from exc
    finally:
        con.close()

    citations = [
        {
            "citation_id": str(r["citation_id"]),
            "topic": str(r["topic"]),
            "topic_label": r["topic_label"],
            "doi": str(r["doi"]),
            "openalex_id": str(r["openalex_id"]),
            "title": str(r["title"]),
            "authors": json.loads(r["authors_json"]),
            "publication_year": r["publication_year"],
            "venue": r["venue"],
            "cited_by_count": r["cited_by_count"],
            "abstract_excerpt": r["abstract_excerpt"],
            "access_date": str(r["access_date"]),
            "spec_tier": int(r["spec_tier"]),
        }
        for r in rows
    ]
    return {"citations": citations, "count": len(citations)}


def add_material_property(
    db_path: Path,
    property_value_id: str,
    grade_id: str | None,
    lot_id: str | None,
    property_name: str,
    value_text: str,
    unit: str,
    source_type: str,
    source_document_id: str,
    unit_system: str | None = "SI",
    test_method: str | None = None,
    test_conditions: str | None = None,
    source_page: str | None = None,
    effective_date: str | None = None,
    expiry_date: str | None = None,
    uncertainty: str | None = None,
) -> dict[str, Any]:
    """Insert an immutable material_property_value with strict document provenance."""
    prop_id = validate_strict_id(property_value_id, "property_value_id")
    prop_name = validate_strict_id(property_name, "property_name")
    val_text = validate_strict_id(str(value_text), "value_text")
    unit_str = validate_strict_id(unit, "unit")
    if source_type not in _VALID_PROPERTY_SOURCE_TYPES:
        raise RubberlabError(
            "INVALID_ARGUMENTS",
            f"source_type must be one of {sorted(_VALID_PROPERTY_SOURCE_TYPES)}, got {source_type!r}",
        )
    if not source_document_id or not str(source_document_id).strip():
        raise RubberlabError(
            "MISSING_SOURCE_DOCUMENT",
            "source_document_id is required for every material_property_value (Spec 0.1 provenance)",
        )
    doc_id = validate_strict_id(source_document_id, "source_document_id")

    norm_grade = validate_strict_id(grade_id, "grade_id") if grade_id not in (None, "") else None
    norm_lot = validate_strict_id(lot_id, "lot_id") if lot_id not in (None, "") else None
    if norm_grade is None and norm_lot is None:
        raise RubberlabError(
            "INVALID_ARGUMENTS",
            "material_property_value requires at least grade_id or lot_id",
        )

    _ensure_initialized(db_path)
    con = _connect(db_path)
    try:
        con.execute("BEGIN IMMEDIATE")
        try:
            existing = con.execute(
                "SELECT 1 FROM material_property_value WHERE property_value_id = ?",
                (prop_id,),
            ).fetchone()
            if existing is not None:
                raise RubberlabError("ALREADY_EXISTS", f"Property value already exists: {prop_id}")

            doc_row = con.execute(
                "SELECT document_id FROM supplier_document WHERE document_id = ?",
                (doc_id,),
            ).fetchone()
            if doc_row is None:
                raise RubberlabError("UNKNOWN_DOCUMENT", f"Unknown source_document_id: {doc_id}")

            if norm_grade is not None:
                g_row = con.execute(
                    "SELECT grade_id FROM material_grade WHERE grade_id = ?",
                    (norm_grade,),
                ).fetchone()
                if g_row is None:
                    raise RubberlabError("UNKNOWN_GRADE", f"Unknown grade_id: {norm_grade}")

            if norm_lot is not None:
                l_row = con.execute(
                    "SELECT lot_id, grade_id FROM material_lot WHERE lot_id = ?",
                    (norm_lot,),
                ).fetchone()
                if l_row is None:
                    raise RubberlabError("UNKNOWN_LOT", f"Unknown lot_id: {norm_lot}")
                if norm_grade is not None and str(l_row["grade_id"]) != norm_grade:
                    raise RubberlabError(
                        "GRADE_LOT_MISMATCH",
                        f"Lot {norm_lot} belongs to grade {l_row['grade_id']}, not {norm_grade}",
                    )

            now_iso = _local_iso_now()
            con.execute(
                """
                INSERT INTO material_property_value (
                    property_value_id, grade_id, lot_id, property_name, value_text,
                    unit, unit_system, test_method, test_conditions, source_type,
                    source_document_id, source_page, effective_date, expiry_date,
                    uncertainty, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    prop_id,
                    norm_grade,
                    norm_lot,
                    prop_name,
                    val_text,
                    unit_str,
                    unit_system,
                    test_method,
                    test_conditions,
                    source_type,
                    doc_id,
                    source_page,
                    effective_date,
                    expiry_date,
                    uncertainty,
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
        "property_value_id": prop_id,
        "grade_id": norm_grade,
        "lot_id": norm_lot,
        "property_name": prop_name,
        "value_text": val_text,
        "unit": unit_str,
        "source_type": source_type,
        "source_document_id": doc_id,
        "created_at": now_iso,
    }


def list_material_properties(
    db_path: Path, grade_id: str | None = None, lot_id: str | None = None
) -> dict[str, Any]:
    _ensure_initialized(db_path)
    con = _connect(db_path)
    try:
        con.execute("BEGIN")
        try:
            clauses: list[str] = []
            params: list[Any] = []
            if grade_id:
                clauses.append("grade_id = ?")
                params.append(grade_id)
            if lot_id:
                clauses.append("lot_id = ?")
                params.append(lot_id)
            where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
            rows = con.execute(
                f"""
                SELECT property_value_id, grade_id, lot_id, property_name, value_text,
                       unit, unit_system, test_method, test_conditions, source_type,
                       source_document_id, source_page, effective_date, expiry_date,
                       uncertainty, created_at
                FROM material_property_value
                {where}
                ORDER BY created_at DESC, property_value_id ASC
                """,
                params,
            ).fetchall()
        finally:
            if con.in_transaction:
                con.execute("ROLLBACK")
    except sqlite3.Error as exc:
        raise RubberlabError("DB_ERROR", f"Database error: {exc}") from exc
    finally:
        con.close()

    props = [dict(r) for r in rows]
    return {"material_properties": props, "count": len(props)}


def add_incoming_inspection(
    db_path: Path,
    inspection_id: str,
    lot_id: str,
    moisture_pct: Any = None,
    bulk_density_kg_m3: Any = None,
    true_density_kg_m3: Any = None,
    psd: dict[str, Any] | list[Any] | None = None,
    contamination: dict[str, Any] | None = None,
    test_method: str | None = None,
    measured_at: str | None = None,
    inspector: str | None = None,
    disposition: str = "QUARANTINED",
) -> dict[str, Any]:
    """Insert an immutable incoming_inspection record for a registered material lot."""
    insp_id = validate_strict_id(inspection_id, "inspection_id")
    norm_lot = validate_strict_id(lot_id, "lot_id")
    if disposition not in _VALID_INSPECTION_DISPOSITIONS:
        raise RubberlabError(
            "INVALID_ARGUMENTS",
            f"disposition must be one of {sorted(_VALID_INSPECTION_DISPOSITIONS)}, got {disposition!r}",
        )
    moisture_text = _optional_decimal_text(moisture_pct, "moisture_pct")
    bulk_text = _optional_decimal_text(bulk_density_kg_m3, "bulk_density_kg_m3")
    true_text = _optional_decimal_text(true_density_kg_m3, "true_density_kg_m3")
    psd_json = json.dumps(psd, ensure_ascii=False) if psd is not None else None
    contam_json = json.dumps(contamination, ensure_ascii=False) if contamination is not None else None

    _ensure_initialized(db_path)
    con = _connect(db_path)
    try:
        con.execute("BEGIN IMMEDIATE")
        try:
            existing = con.execute(
                "SELECT 1 FROM incoming_inspection WHERE inspection_id = ?",
                (insp_id,),
            ).fetchone()
            if existing is not None:
                raise RubberlabError("ALREADY_EXISTS", f"Incoming inspection already exists: {insp_id}")

            lot_row = con.execute(
                "SELECT lot_id FROM material_lot WHERE lot_id = ?",
                (norm_lot,),
            ).fetchone()
            if lot_row is None:
                raise RubberlabError("UNKNOWN_LOT", f"Unknown lot_id: {norm_lot}")

            now_iso = _local_iso_now()
            con.execute(
                """
                INSERT INTO incoming_inspection (
                    inspection_id, lot_id, moisture_pct, bulk_density_kg_m3,
                    true_density_kg_m3, psd_json, contamination_json, test_method,
                    measured_at, inspector, disposition, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    insp_id,
                    norm_lot,
                    moisture_text,
                    bulk_text,
                    true_text,
                    psd_json,
                    contam_json,
                    test_method,
                    measured_at or now_iso,
                    inspector,
                    disposition,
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
        "inspection_id": insp_id,
        "lot_id": norm_lot,
        "moisture_pct": moisture_text,
        "bulk_density_kg_m3": bulk_text,
        "true_density_kg_m3": true_text,
        "psd": psd,
        "contamination": contamination,
        "test_method": test_method,
        "measured_at": measured_at or now_iso,
        "inspector": inspector,
        "disposition": disposition,
        "created_at": now_iso,
    }


def list_incoming_inspections(
    db_path: Path, lot_id: str | None = None
) -> dict[str, Any]:
    _ensure_initialized(db_path)
    con = _connect(db_path)
    try:
        con.execute("BEGIN")
        try:
            if lot_id:
                rows = con.execute(
                    """
                    SELECT * FROM incoming_inspection
                    WHERE lot_id = ?
                    ORDER BY created_at DESC, inspection_id ASC
                    """,
                    (lot_id,),
                ).fetchall()
            else:
                rows = con.execute(
                    "SELECT * FROM incoming_inspection ORDER BY created_at DESC, inspection_id ASC"
                ).fetchall()
        finally:
            if con.in_transaction:
                con.execute("ROLLBACK")
    except sqlite3.Error as exc:
        raise RubberlabError("DB_ERROR", f"Database error: {exc}") from exc
    finally:
        con.close()

    inspections = [
        {
            "inspection_id": str(r["inspection_id"]),
            "lot_id": str(r["lot_id"]),
            "moisture_pct": r["moisture_pct"],
            "bulk_density_kg_m3": r["bulk_density_kg_m3"],
            "true_density_kg_m3": r["true_density_kg_m3"],
            "psd": json.loads(r["psd_json"]) if r["psd_json"] else None,
            "contamination": json.loads(r["contamination_json"]) if r["contamination_json"] else None,
            "test_method": r["test_method"],
            "measured_at": r["measured_at"],
            "inspector": r["inspector"],
            "disposition": str(r["disposition"]),
            "created_at": str(r["created_at"]),
        }
        for r in rows
    ]
    return {"incoming_inspections": inspections, "count": len(inspections)}


def trace_entity(db_path: Path, entity_type: str, entity_id: str) -> dict[str, Any]:
    """Turn 7 forward/backward traceability and where-used lookup in one atomic read."""
    etype = (entity_type or "").strip().lower()
    if etype not in _VALID_TRACE_ENTITY_TYPES:
        raise RubberlabError(
            "INVALID_ARGUMENTS",
            f"entity_type must be one of {sorted(_VALID_TRACE_ENTITY_TYPES)}, got {entity_type!r}",
        )
    eid = validate_strict_id(entity_id, "entity_id")
    _ensure_initialized(db_path)
    con = _connect(db_path)
    try:
        con.execute("BEGIN")
        try:
            if etype == "document":
                doc = con.execute(
                    """
                    SELECT d.document_id, d.document_type, s.name AS supplier, d.title,
                           d.revision, d.file_path, d.sha256, d.created_at
                    FROM supplier_document d
                    JOIN supplier s ON s.supplier_id = d.supplier_id
                    WHERE d.document_id = ?
                    """,
                    (eid,),
                ).fetchone()
                if doc is None:
                    raise RubberlabError("NOT_FOUND", f"Document not found: {eid}")
                grades = [
                    dict(r)
                    for r in con.execute(
                        """
                        SELECT grade_id, family, grade_code, approval_status
                        FROM material_grade
                        WHERE tds_document_id = ? OR sds_document_id = ?
                        ORDER BY grade_id ASC
                        """,
                        (eid, eid),
                    ).fetchall()
                ]
                grade_ids = [g["grade_id"] for g in grades]
                lots = [
                    dict(r)
                    for r in con.execute(
                        """
                        SELECT lot_id, grade_id, supplier_lot, coa_document_id
                        FROM material_lot
                        WHERE coa_document_id = ?
                           OR grade_id IN (SELECT grade_id FROM material_grade WHERE tds_document_id = ? OR sds_document_id = ?)
                        ORDER BY lot_id ASC
                        """,
                        (eid, eid, eid),
                    ).fetchall()
                ]
                lot_ids = [l["lot_id"] for l in lots]
                props = [
                    dict(r)
                    for r in con.execute(
                        """
                        SELECT property_value_id, grade_id, lot_id, property_name, value_text, unit, source_type
                        FROM material_property_value
                        WHERE source_document_id = ?
                        ORDER BY property_value_id ASC
                        """,
                        (eid,),
                    ).fetchall()
                ]
                where_used = _query_where_used_formulations(con, grade_ids, lot_ids)
                result = {
                    "entity_type": "document",
                    "entity_id": eid,
                    "entity": dict(doc),
                    "grades": grades,
                    "lots": lots,
                    "material_properties": props,
                    "where_used": where_used,
                }
            elif etype == "grade":
                grade = con.execute(
                    """
                    SELECT g.grade_id, g.family, s.name AS supplier, g.grade_code,
                           g.tds_document_id, g.sds_document_id, g.approval_status, g.data_quality
                    FROM material_grade g
                    JOIN supplier s ON s.supplier_id = g.supplier_id
                    WHERE g.grade_id = ?
                    """,
                    (eid,),
                ).fetchone()
                if grade is None:
                    raise RubberlabError("NOT_FOUND", f"Grade not found: {eid}")
                doc_ids = [d for d in (grade["tds_document_id"], grade["sds_document_id"]) if d]
                docs = _query_docs_by_ids(con, doc_ids)
                lots = [
                    dict(r)
                    for r in con.execute(
                        "SELECT lot_id, supplier_lot, coa_document_id, created_at FROM material_lot WHERE grade_id = ? ORDER BY lot_id ASC",
                        (eid,),
                    ).fetchall()
                ]
                props = [
                    dict(r)
                    for r in con.execute(
                        "SELECT property_value_id, property_name, value_text, unit, source_type, source_document_id FROM material_property_value WHERE grade_id = ? ORDER BY property_value_id ASC",
                        (eid,),
                    ).fetchall()
                ]
                where_used = _query_where_used_formulations(con, [eid], [l["lot_id"] for l in lots])
                result = {
                    "entity_type": "grade",
                    "entity_id": eid,
                    "entity": dict(grade),
                    "documents": docs,
                    "lots": lots,
                    "material_properties": props,
                    "where_used": where_used,
                }
            elif etype == "lot":
                lot = con.execute(
                    """
                    SELECT l.lot_id, l.grade_id, g.family, l.supplier_lot, l.coa_document_id, l.created_at
                    FROM material_lot l
                    JOIN material_grade g ON g.grade_id = l.grade_id
                    WHERE l.lot_id = ?
                    """,
                    (eid,),
                ).fetchone()
                if lot is None:
                    raise RubberlabError("NOT_FOUND", f"Lot not found: {eid}")
                inspections = [
                    dict(r)
                    for r in con.execute(
                        "SELECT inspection_id, moisture_pct, bulk_density_kg_m3, true_density_kg_m3, disposition, measured_at FROM incoming_inspection WHERE lot_id = ? ORDER BY created_at DESC",
                        (eid,),
                    ).fetchall()
                ]
                props = [
                    dict(r)
                    for r in con.execute(
                        "SELECT property_value_id, property_name, value_text, unit, source_type, source_document_id FROM material_property_value WHERE lot_id = ? ORDER BY property_value_id ASC",
                        (eid,),
                    ).fetchall()
                ]
                where_used = _query_where_used_formulations(con, [], [eid])
                result = {
                    "entity_type": "lot",
                    "entity_id": eid,
                    "entity": dict(lot),
                    "incoming_inspections": inspections,
                    "material_properties": props,
                    "where_used": where_used,
                }
            elif etype == "supplier":
                sup = con.execute(
                    "SELECT supplier_id, name, created_at FROM supplier WHERE supplier_id = ? OR name = ?",
                    (eid, eid),
                ).fetchone()
                if sup is None:
                    raise RubberlabError("NOT_FOUND", f"Supplier not found: {eid}")
                docs = [
                    dict(r)
                    for r in con.execute(
                        "SELECT document_id, document_type, title, revision, sha256 FROM supplier_document WHERE supplier_id = ? ORDER BY document_id ASC",
                        (sup["supplier_id"],),
                    ).fetchall()
                ]
                grades = [
                    dict(r)
                    for r in con.execute(
                        "SELECT grade_id, family, grade_code, approval_status FROM material_grade WHERE supplier_id = ? ORDER BY grade_id ASC",
                        (sup["supplier_id"],),
                    ).fetchall()
                ]
                result = {
                    "entity_type": "supplier",
                    "entity_id": str(sup["supplier_id"]),
                    "entity": dict(sup),
                    "documents": docs,
                    "grades": grades,
                    "where_used": _query_where_used_formulations(con, [g["grade_id"] for g in grades], []),
                }
            else:  # formulation
                form = con.execute(
                    "SELECT formulation_id, schema_version, created_at FROM formulation WHERE formulation_id = ?",
                    (eid,),
                ).fetchone()
                if form is None:
                    raise RubberlabError("NOT_FOUND", f"Formulation not found: {eid}")
                revs = [
                    dict(r)
                    for r in con.execute(
                        """
                        SELECT revision_id, revision, total_mass_kg, binder_loading_phr, reason, created_at
                        FROM formulation_revision
                        WHERE formulation_id = ?
                        ORDER BY revision ASC
                        """,
                        (eid,),
                    ).fetchall()
                ]
                ing_rows = con.execute(
                    """
                    SELECT DISTINCT i.family, i.grade_id, i.lot_id
                    FROM formulation_ingredient i
                    JOIN formulation_revision r ON r.revision_id = i.revision_id
                    WHERE r.formulation_id = ?
                    """,
                    (eid,),
                ).fetchall()
                grade_ids = sorted({r["grade_id"] for r in ing_rows if r["grade_id"]})
                lot_ids = sorted({r["lot_id"] for r in ing_rows if r["lot_id"]})
                docs: list[dict[str, Any]] = []
                if grade_ids:
                    placeholders = ",".join("?" for _ in grade_ids)
                    doc_id_rows = con.execute(
                        f"SELECT tds_document_id, sds_document_id FROM material_grade WHERE grade_id IN ({placeholders})",
                        grade_ids,
                    ).fetchall()
                    doc_id_set = {
                        d
                        for r in doc_id_rows
                        for d in (r["tds_document_id"], r["sds_document_id"])
                        if d
                    }
                    if lot_ids:
                        l_placeholders = ",".join("?" for _ in lot_ids)
                        for r in con.execute(
                            f"SELECT coa_document_id FROM material_lot WHERE lot_id IN ({l_placeholders})",
                            lot_ids,
                        ).fetchall():
                            if r["coa_document_id"]:
                                doc_id_set.add(r["coa_document_id"])
                    docs = _query_docs_by_ids(con, sorted(doc_id_set))
                lab_tests = [
                    dict(r)
                    for r in con.execute(
                        """
                        SELECT test_id, revision, batch_ref, standard_code, method_edition,
                               operator, created_at
                        FROM laboratory_test
                        WHERE formulation_id = ?
                        ORDER BY created_at DESC
                        """,
                        (eid,),
                    ).fetchall()
                ]
                result = {
                    "entity_type": "formulation",
                    "entity_id": eid,
                    "entity": dict(form),
                    "revisions": [
                        {
                            "revision": int(r["revision"]),
                            "total_mass_kg": Decimal(r["total_mass_kg"]),
                            "binder_phr": Decimal(r["binder_loading_phr"]) if r["binder_loading_phr"] is not None else None,
                            "reason": r["reason"],
                            "created_at": str(r["created_at"]),
                        }
                        for r in revs
                    ],
                    "grade_ids": grade_ids,
                    "lot_ids": lot_ids,
                    "documents": docs,
                    "laboratory_tests": lab_tests,
                }
        finally:
            if con.in_transaction:
                con.execute("ROLLBACK")
    except RubberlabError:
        raise
    except sqlite3.Error as exc:
        raise RubberlabError("DB_ERROR", f"Database error: {exc}") from exc
    finally:
        con.close()

    return result


def _query_docs_by_ids(con: sqlite3.Connection, doc_ids: list[str]) -> list[dict[str, Any]]:
    if not doc_ids:
        return []
    placeholders = ",".join("?" for _ in doc_ids)
    rows = con.execute(
        f"""
        SELECT d.document_id, d.document_type, s.name AS supplier, d.title, d.revision, d.sha256
        FROM supplier_document d
        JOIN supplier s ON s.supplier_id = d.supplier_id
        WHERE d.document_id IN ({placeholders})
        ORDER BY d.document_id ASC
        """,
        doc_ids,
    ).fetchall()
    return [dict(r) for r in rows]


def _query_where_used_formulations(
    con: sqlite3.Connection, grade_ids: list[str], lot_ids: list[str]
) -> list[dict[str, Any]]:
    if not grade_ids and not lot_ids:
        return []
    clauses: list[str] = []
    params: list[Any] = []
    if grade_ids:
        clauses.append(f"i.grade_id IN ({','.join('?' for _ in grade_ids)})")
        params.extend(grade_ids)
    if lot_ids:
        clauses.append(f"i.lot_id IN ({','.join('?' for _ in lot_ids)})")
        params.extend(lot_ids)
    rows = con.execute(
        f"""
        SELECT DISTINCT r.formulation_id, r.revision, i.family, i.grade_id, i.lot_id
        FROM formulation_ingredient i
        JOIN formulation_revision r ON r.revision_id = i.revision_id
        WHERE {' OR '.join(clauses)}
        ORDER BY r.formulation_id ASC, r.revision ASC
        """,
        params,
    ).fetchall()
    return [
        {
            "formulation_id": str(r["formulation_id"]),
            "revision": int(r["revision"]),
            "family": str(r["family"]),
            "grade_id": r["grade_id"],
            "lot_id": r["lot_id"],
        }
        for r in rows
    ]


# ---------------------------------------------------------------------------
# Slice 2 (0007): Equipment Master, Model Registry & Simulation Snapshots/Runs
# Pure stdlib (sqlite3 + Decimal + json) — ZERO float or engine imports.
# ---------------------------------------------------------------------------

VALID_EQUIPMENT_CLASSES: frozenset[str] = frozenset(
    {
        "MIXER_PADDLE",
        "MIXER_RIBBON",
        "MIXER_INTENSIVE",
        "MIXER_PLANETARY",
        "DOSING_SKID",
        "MOULD",
        "HYDRAULIC_PRESS",
        "THERMAL_UNIT",
        "LAB_INSTRUMENT",
    }
)


def _json_decimal_default(obj: Any) -> Any:
    if isinstance(obj, Decimal):
        return canonical_decimal_str(obj)
    raise TypeError(f"Object of type {type(obj).__name__} is not JSON serializable")


def _validate_optional_decimal_text(value: Any, field_name: str) -> str | None:
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        raise RubberlabError("INVALID_ARGUMENTS", f"{field_name} must be a decimal value")
    try:
        dec = Decimal(str(value).strip())
    except InvalidOperation as exc:
        raise RubberlabError("INVALID_ARGUMENTS", f"{field_name} is not a valid decimal: {value!r}") from exc
    if not dec.is_finite() or dec < Decimal("0"):
        raise RubberlabError("INVALID_ARGUMENTS", f"{field_name} must be a finite non-negative decimal")
    return canonical_decimal_str(dec)


def add_equipment_asset(
    db_path: Path,
    *,
    asset_id: str,
    equipment_class: str,
    manufacturer: str | None = None,
    model: str | None = None,
    serial_number: str | None = None,
    working_capacity_kg: Any = None,
    rated_envelope: dict[str, Any] | None = None,
    geometry_spec: dict[str, Any] | None = None,
    oem_doc_id: str | None = None,
) -> dict[str, Any]:
    _ensure_initialized(db_path)
    aid = validate_strict_id(asset_id, "asset_id")
    eq_class = (equipment_class or "").strip().upper()
    if eq_class not in VALID_EQUIPMENT_CLASSES:
        raise RubberlabError(
            "INVALID_ARGUMENTS",
            f"equipment_class must be one of {sorted(VALID_EQUIPMENT_CLASSES)}, got {equipment_class!r}",
        )
    cap_text = _validate_optional_decimal_text(working_capacity_kg, "working_capacity_kg")
    rated_json = (
        json.dumps(rated_envelope, sort_keys=True, ensure_ascii=False, default=_json_decimal_default)
        if rated_envelope is not None
        else None
    )
    geom_json = (
        json.dumps(geometry_spec, sort_keys=True, ensure_ascii=False, default=_json_decimal_default)
        if geometry_spec is not None
        else None
    )
    now = _local_iso_now()

    con = _connect(db_path)
    try:
        con.execute("BEGIN IMMEDIATE")
        try:
            if oem_doc_id:
                doc_row = con.execute(
                    "SELECT document_id FROM supplier_document WHERE document_id = ?",
                    (oem_doc_id,),
                ).fetchone()
                if doc_row is None:
                    raise RubberlabError("NOT_FOUND", f"OEM document not found: {oem_doc_id}")
            con.execute(
                """
                INSERT INTO equipment_asset (
                    asset_id, equipment_class, manufacturer, model, serial_number,
                    working_capacity_kg, rated_envelope_json, geometry_spec_json, oem_doc_id, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    aid,
                    eq_class,
                    manufacturer,
                    model,
                    serial_number,
                    cap_text,
                    rated_json,
                    geom_json,
                    oem_doc_id or None,
                    now,
                ),
            )
            con.execute("COMMIT")
        except sqlite3.IntegrityError as exc:
            if con.in_transaction:
                con.execute("ROLLBACK")
            if "UNIQUE constraint failed: equipment_asset.asset_id" in str(exc) or "PRIMARY KEY" in str(exc):
                raise RubberlabError("ALREADY_EXISTS", f"Equipment asset already exists: {aid}") from exc
            raise RubberlabError("DB_ERROR", f"Equipment insert failed: {exc}") from exc
        except Exception:
            if con.in_transaction:
                con.execute("ROLLBACK")
            raise
    finally:
        con.close()

    return {
        "asset_id": aid,
        "equipment_class": eq_class,
        "manufacturer": manufacturer,
        "model": model,
        "serial_number": serial_number,
        "working_capacity_kg": cap_text,
        "rated_envelope": rated_envelope,
        "geometry_spec": geometry_spec,
        "oem_doc_id": oem_doc_id or None,
        "created_at": now,
    }


def list_equipment_assets(
    db_path: Path,
    equipment_class: str | None = None,
) -> dict[str, Any]:
    _ensure_initialized(db_path)
    con = _connect(db_path)
    try:
        if equipment_class:
            eq_class = equipment_class.strip().upper()
            rows = con.execute(
                "SELECT * FROM equipment_asset WHERE equipment_class = ? ORDER BY asset_id ASC",
                (eq_class,),
            ).fetchall()
        else:
            rows = con.execute("SELECT * FROM equipment_asset ORDER BY asset_id ASC").fetchall()
    except sqlite3.Error as exc:
        raise RubberlabError("DB_ERROR", f"Database error: {exc}") from exc
    finally:
        con.close()

    items: list[dict[str, Any]] = []
    for r in rows:
        items.append(
            {
                "asset_id": str(r["asset_id"]),
                "equipment_class": str(r["equipment_class"]),
                "manufacturer": r["manufacturer"],
                "model": r["model"],
                "serial_number": r["serial_number"],
                "working_capacity_kg": r["working_capacity_kg"],
                "rated_envelope": json.loads(r["rated_envelope_json"]) if r["rated_envelope_json"] else None,
                "geometry_spec": json.loads(r["geometry_spec_json"]) if r["geometry_spec_json"] else None,
                "oem_doc_id": r["oem_doc_id"],
                "created_at": str(r["created_at"]),
            }
        )
    return {"equipment": items, "count": len(items)}


def ensure_model_version(
    db_path: Path,
    *,
    model_id: str,
    engine_name: str,
    model_name: str,
    version: str,
    mathematical_scope: str,
    citation_dois: list[str],
    calibration_status: str = "VERIFIED_NUMERICALLY",
    applicability_domain: dict[str, Any] | None = None,
) -> dict[str, Any]:
    _ensure_initialized(db_path)
    now = _local_iso_now()
    con = _connect(db_path)
    try:
        con.execute("BEGIN IMMEDIATE")
        try:
            existing = con.execute(
                "SELECT model_id FROM model_version WHERE model_id = ?",
                (model_id,),
            ).fetchone()
            if existing is None:
                con.execute(
                    """
                    INSERT INTO model_version (
                        model_id, engine_name, model_name, version, mathematical_scope,
                        citation_dois_json, calibration_status, applicability_domain_json, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        model_id,
                        engine_name,
                        model_name,
                        version,
                        mathematical_scope,
                        json.dumps(citation_dois, ensure_ascii=False),
                        calibration_status,
                        json.dumps(applicability_domain, ensure_ascii=False) if applicability_domain is not None else None,
                        now,
                    ),
                )
            con.execute("COMMIT")
        except sqlite3.Error as exc:
            if con.in_transaction:
                con.execute("ROLLBACK")
            raise RubberlabError("DB_ERROR", f"Failed to register model_version: {exc}") from exc
    finally:
        con.close()
    return {"model_id": model_id, "engine_name": engine_name, "version": version}


def create_simulation_snapshot(
    db_path: Path,
    *,
    snapshot_hash: str,
    schema_version: str,
    formulation_id: str | None,
    revision: int | None,
    operating_mode: str,
    payload_json: str,
) -> dict[str, Any]:
    _ensure_initialized(db_path)
    now = _local_iso_now()
    con = _connect(db_path)
    try:
        con.execute("BEGIN IMMEDIATE")
        try:
            existing = con.execute(
                "SELECT snapshot_hash, payload_json FROM simulation_input_snapshot WHERE snapshot_hash = ?",
                (snapshot_hash,),
            ).fetchone()
            if existing is None:
                con.execute(
                    """
                    INSERT INTO simulation_input_snapshot (
                        snapshot_hash, schema_version, formulation_id, revision,
                        operating_mode, payload_json, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        snapshot_hash,
                        schema_version,
                        formulation_id,
                        revision,
                        operating_mode,
                        payload_json,
                        now,
                    ),
                )
            con.execute("COMMIT")
        except sqlite3.IntegrityError as exc:
            if con.in_transaction:
                con.execute("ROLLBACK")
            raise RubberlabError("INVALID_ARGUMENTS", f"Snapshot constraint failed: {exc}") from exc
        except sqlite3.Error as exc:
            if con.in_transaction:
                con.execute("ROLLBACK")
            raise RubberlabError("DB_ERROR", f"Snapshot write failed: {exc}") from exc
    finally:
        con.close()
    return {"snapshot_hash": snapshot_hash, "created_at": now}


def create_simulation_run(
    db_path: Path,
    *,
    simulation_id: str,
    job_type: str,
    snapshot_hash: str,
    model_id: str,
    status: str,
    epistemic_tag: str,
    calibration_status: str,
    seed: int = 0,
    result: dict[str, Any] | None = None,
    uncertainty: dict[str, Any] | None = None,
    warnings: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    _ensure_initialized(db_path)
    now = _local_iso_now()
    completed_at = now if status in ("COMPLETED", "FAILED", "CANCELLED") else None
    con = _connect(db_path)
    try:
        con.execute("BEGIN IMMEDIATE")
        try:
            con.execute(
                """
                INSERT INTO simulation_run (
                    simulation_id, job_type, snapshot_hash, model_id, status,
                    epistemic_tag, calibration_status, seed, created_at, completed_at,
                    result_json, uncertainty_json, warnings_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    simulation_id,
                    job_type,
                    snapshot_hash,
                    model_id,
                    status,
                    epistemic_tag,
                    calibration_status,
                    int(seed),
                    now,
                    completed_at,
                    json.dumps(result, ensure_ascii=False, default=_json_decimal_default) if result is not None else None,
                    json.dumps(uncertainty, ensure_ascii=False, default=_json_decimal_default) if uncertainty is not None else None,
                    json.dumps(warnings, ensure_ascii=False, default=_json_decimal_default) if warnings is not None else None,
                ),
            )
            con.execute("COMMIT")
        except sqlite3.Error as exc:
            if con.in_transaction:
                con.execute("ROLLBACK")
            raise RubberlabError("DB_ERROR", f"Simulation run insert failed: {exc}") from exc
    finally:
        con.close()
    return {"simulation_id": simulation_id, "status": status, "created_at": now, "completed_at": completed_at}


def _row_to_simulation_dict(r: sqlite3.Row) -> dict[str, Any]:
    return {
        "simulation_id": str(r["simulation_id"]),
        "job_type": str(r["job_type"]),
        "snapshot_hash": str(r["snapshot_hash"]),
        "model_id": str(r["model_id"]),
        "status": str(r["status"]),
        "epistemic_tag": str(r["epistemic_tag"]),
        "calibration_status": str(r["calibration_status"]),
        "seed": int(r["seed"]),
        "created_at": str(r["created_at"]),
        "completed_at": r["completed_at"],
        "result": json.loads(r["result_json"]) if r["result_json"] else None,
        "uncertainty": json.loads(r["uncertainty_json"]) if r["uncertainty_json"] else None,
        "warnings": json.loads(r["warnings_json"]) if r["warnings_json"] else [],
    }


def get_simulation_run(db_path: Path, simulation_id: str) -> dict[str, Any]:
    _ensure_initialized(db_path)
    con = _connect(db_path)
    try:
        row = con.execute(
            "SELECT * FROM simulation_run WHERE simulation_id = ?",
            (simulation_id,),
        ).fetchone()
        if row is None:
            raise RubberlabError("NOT_FOUND", f"Simulation run not found: {simulation_id}")
        snap = con.execute(
            "SELECT operating_mode, formulation_id, revision, created_at FROM simulation_input_snapshot WHERE snapshot_hash = ?",
            (row["snapshot_hash"],),
        ).fetchone()
    except RubberlabError:
        raise
    except sqlite3.Error as exc:
        raise RubberlabError("DB_ERROR", f"Database error: {exc}") from exc
    finally:
        con.close()

    sim = _row_to_simulation_dict(row)
    if snap is not None:
        sim["operating_mode"] = str(snap["operating_mode"])
        sim["formulation_id"] = snap["formulation_id"]
        sim["revision"] = snap["revision"]
    return {"simulation": sim}


def list_simulation_runs(
    db_path: Path,
    *,
    formulation_id: str | None = None,
    job_type: str | None = None,
    limit: int = 50,
) -> dict[str, Any]:
    _ensure_initialized(db_path)
    clauses: list[str] = []
    params: list[Any] = []
    if formulation_id:
        clauses.append("s.formulation_id = ?")
        params.append(formulation_id)
    if job_type:
        clauses.append("r.job_type = ?")
        params.append(job_type.strip().upper())
    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    params.append(max(1, min(int(limit), 200)))

    con = _connect(db_path)
    try:
        rows = con.execute(
            f"""
            SELECT r.*, s.operating_mode, s.formulation_id, s.revision
            FROM simulation_run r
            JOIN simulation_input_snapshot s ON s.snapshot_hash = r.snapshot_hash
            {where_sql}
            ORDER BY r.created_at DESC
            LIMIT ?
            """,
            params,
        ).fetchall()
    except sqlite3.Error as exc:
        raise RubberlabError("DB_ERROR", f"Database error: {exc}") from exc
    finally:
        con.close()

    items: list[dict[str, Any]] = []
    for r in rows:
        d = _row_to_simulation_dict(r)
        d["operating_mode"] = str(r["operating_mode"])
        d["formulation_id"] = r["formulation_id"]
        d["revision"] = r["revision"]
        items.append(d)
    return {"simulations": items, "count": len(items)}


def cancel_simulation_run(db_path: Path, simulation_id: str) -> dict[str, Any]:
    _ensure_initialized(db_path)
    now = _local_iso_now()
    con = _connect(db_path)
    try:
        con.execute("BEGIN IMMEDIATE")
        try:
            row = con.execute(
                "SELECT simulation_id, status FROM simulation_run WHERE simulation_id = ?",
                (simulation_id,),
            ).fetchone()
            if row is None:
                raise RubberlabError("NOT_FOUND", f"Simulation run not found: {simulation_id}")
            current_status = str(row["status"])
            if current_status in ("COMPLETED", "FAILED", "CANCELLED"):
                con.execute("ROLLBACK")
                return {
                    "simulation_id": simulation_id,
                    "status": current_status,
                    "cancelled": current_status == "CANCELLED",
                    "note": f"Simulation already in terminal state {current_status}",
                }
            con.execute(
                "UPDATE simulation_run SET status = 'CANCELLED', completed_at = ? WHERE simulation_id = ?",
                (now, simulation_id),
            )
            con.execute("COMMIT")
        except RubberlabError:
            if con.in_transaction:
                con.execute("ROLLBACK")
            raise
        except sqlite3.Error as exc:
            if con.in_transaction:
                con.execute("ROLLBACK")
            raise RubberlabError("DB_ERROR", f"Cancel simulation failed: {exc}") from exc
    finally:
        con.close()
    return {
        "simulation_id": simulation_id,
        "status": "CANCELLED",
        "cancelled": True,
        "completed_at": now,
    }


_VALID_LAB_STANDARD_CODES: frozenset[str] = frozenset(
    {
        "ISO_37_2024",
        "ISO_7619_1",
        "ISO_815_1_2019",
        "ISO_4649_2024",
        "ASTM_D2240",
        "ASTM_D395",
        "EN_1177_HIC",
        "DSC_CURE",
        "RHEOMETER",
        "SIEVE_PSD",
        "MOISTURE_KF",
        "CUSTOM",
    }
)

_VALID_CALIBRATION_STATUSES: frozenset[str] = frozenset(
    {
        "NOT_CONFIGURED",
        "INPUT_INCOMPLETE",
        "UNCALIBRATED",
        "VERIFICATION_FAILED",
        "VERIFIED_NUMERICALLY",
        "CALIBRATED",
        "VALIDATED_WITHIN_DOMAIN",
        "OUT_OF_DOMAIN",
        "EXPIRED",
        "REJECTED",
    }
)


def _row_to_lab_test_dict(r: sqlite3.Row) -> dict[str, Any]:
    return {
        "test_id": str(r["test_id"]),
        "formulation_id": r["formulation_id"],
        "revision": int(r["revision"]) if r["revision"] is not None else None,
        "batch_ref": str(r["batch_ref"]),
        "standard_code": str(r["standard_code"]),
        "method_edition": r["method_edition"],
        "equipment_asset_id": r["equipment_asset_id"],
        "conditioning_history": r["conditioning_history"],
        "operator": r["operator"],
        "raw_file_path": r["raw_file_path"],
        "raw_file_sha256": r["raw_file_sha256"],
        "created_at": str(r["created_at"]),
    }


def _row_to_lab_result_dict(r: sqlite3.Row) -> dict[str, Any]:
    return {
        "result_id": str(r["result_id"]),
        "test_id": str(r["test_id"]),
        "replicate_no": int(r["replicate_no"]),
        "specimen_location": r["specimen_location"],
        "metric_name": str(r["metric_name"]),
        "value_text": str(r["value_text"]),
        "unit": str(r["unit"]),
        "uncertainty_text": r["uncertainty_text"],
        "epistemic_tag": str(r["epistemic_tag"]),
        "created_at": str(r["created_at"]),
    }


def create_laboratory_test(
    db_path: Path,
    *,
    batch_ref: str,
    standard_code: str,
    formulation_id: str | None = None,
    revision: int | None = None,
    method_edition: str | None = None,
    equipment_asset_id: str | None = None,
    conditioning_history: str | None = None,
    operator: str | None = None,
    raw_file_path: str | None = None,
    raw_file_sha256: str | None = None,
    test_id: str | None = None,
    results: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    _ensure_initialized(db_path)
    bref = (batch_ref or "").strip()
    if not bref:
        raise RubberlabError("INVALID_ARGUMENTS", "batch_ref is required")
    scode = (standard_code or "").strip().upper()
    if scode not in _VALID_LAB_STANDARD_CODES:
        raise RubberlabError(
            "INVALID_ARGUMENTS",
            f"standard_code must be one of {sorted(_VALID_LAB_STANDARD_CODES)}, got {standard_code!r}",
        )
    tid = validate_strict_id(test_id, "test_id") if test_id else f"LAB-{uuid.uuid4().hex[:10].upper()}"
    rev_val: int | None = None
    if revision is not None:
        try:
            rev_val = int(revision)
        except (TypeError, ValueError) as exc:
            raise RubberlabError("INVALID_ARGUMENTS", "revision must be an integer >= 1") from exc
        if rev_val < 1:
            raise RubberlabError("INVALID_ARGUMENTS", "revision must be >= 1")

    parsed_results: list[dict[str, Any]] = []
    if results is not None:
        if not isinstance(results, list):
            raise RubberlabError("INVALID_ARGUMENTS", "results must be a list")
        for idx, item in enumerate(results, start=1):
            if not isinstance(item, dict):
                raise RubberlabError("INVALID_ARGUMENTS", f"results[{idx - 1}] must be an object")
            tag = str(item.get("epistemic_tag", "MEASURED")).strip().upper()
            if tag != "MEASURED":
                raise RubberlabError(
                    "EPISTEMIC_VIOLATION",
                    f"laboratory_result epistemic_tag must be MEASURED, got {tag!r}",
                )
            try:
                rep_no = int(item.get("replicate_no", idx))
            except (TypeError, ValueError) as exc:
                raise RubberlabError("INVALID_ARGUMENTS", "replicate_no must be an integer >= 1") from exc
            if rep_no < 1:
                raise RubberlabError("INVALID_ARGUMENTS", "replicate_no must be >= 1")
            mname = str(item.get("metric_name") or "").strip()
            vtext = str(item.get("value_text") if item.get("value_text") is not None else "").strip()
            unit_s = str(item.get("unit") or "").strip()
            if not mname or not vtext or not unit_s:
                raise RubberlabError(
                    "INVALID_ARGUMENTS",
                    "Each laboratory_result requires non-empty metric_name, value_text, and unit",
                )
            rid = (
                validate_strict_id(str(item["result_id"]), "result_id")
                if item.get("result_id")
                else f"RES-{uuid.uuid4().hex[:10].upper()}"
            )
            unc = item.get("uncertainty_text")
            parsed_results.append(
                {
                    "result_id": rid,
                    "replicate_no": rep_no,
                    "specimen_location": item.get("specimen_location"),
                    "metric_name": mname,
                    "value_text": vtext,
                    "unit": unit_s,
                    "uncertainty_text": str(unc) if unc is not None and str(unc).strip() != "" else None,
                    "epistemic_tag": "MEASURED",
                }
            )

    now = _local_iso_now()
    con = _connect(db_path)
    try:
        con.execute("BEGIN IMMEDIATE")
        try:
            con.execute(
                """
                INSERT INTO laboratory_test (
                    test_id, formulation_id, revision, batch_ref, standard_code,
                    method_edition, equipment_asset_id, conditioning_history, operator,
                    raw_file_path, raw_file_sha256, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    tid,
                    formulation_id or None,
                    rev_val,
                    bref,
                    scode,
                    method_edition or None,
                    equipment_asset_id or None,
                    conditioning_history or None,
                    operator or None,
                    raw_file_path or None,
                    raw_file_sha256 or None,
                    now,
                ),
            )
            inserted_results: list[dict[str, Any]] = []
            for r in parsed_results:
                con.execute(
                    """
                    INSERT INTO laboratory_result (
                        result_id, test_id, replicate_no, specimen_location, metric_name,
                        value_text, unit, uncertainty_text, epistemic_tag, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'MEASURED', ?)
                    """,
                    (
                        r["result_id"],
                        tid,
                        r["replicate_no"],
                        r["specimen_location"],
                        r["metric_name"],
                        r["value_text"],
                        r["unit"],
                        r["uncertainty_text"],
                        now,
                    ),
                )
                inserted_results.append({"test_id": tid, "created_at": now, **r})
            con.execute("COMMIT")
        except sqlite3.IntegrityError as exc:
            if con.in_transaction:
                con.execute("ROLLBACK")
            raise RubberlabError("INVALID_ARGUMENTS", f"Laboratory test constraint failed: {exc}") from exc
        except sqlite3.Error as exc:
            if con.in_transaction:
                con.execute("ROLLBACK")
            raise RubberlabError("DB_ERROR", f"Laboratory test write failed: {exc}") from exc
    finally:
        con.close()

    test_obj = {
        "test_id": tid,
        "formulation_id": formulation_id or None,
        "revision": rev_val,
        "batch_ref": bref,
        "standard_code": scode,
        "method_edition": method_edition or None,
        "equipment_asset_id": equipment_asset_id or None,
        "conditioning_history": conditioning_history or None,
        "operator": operator or None,
        "raw_file_path": raw_file_path or None,
        "raw_file_sha256": raw_file_sha256 or None,
        "created_at": now,
    }
    return {"laboratory_test": test_obj, "results": inserted_results}


def add_laboratory_result(
    db_path: Path,
    *,
    test_id: str,
    replicate_no: int,
    metric_name: str,
    value_text: str,
    unit: str,
    specimen_location: str | None = None,
    uncertainty_text: str | None = None,
    epistemic_tag: str = "MEASURED",
    result_id: str | None = None,
) -> dict[str, Any]:
    _ensure_initialized(db_path)
    tag = (epistemic_tag or "MEASURED").strip().upper()
    if tag != "MEASURED":
        raise RubberlabError(
            "EPISTEMIC_VIOLATION",
            f"laboratory_result epistemic_tag must be MEASURED, got {epistemic_tag!r}",
        )
    try:
        rep_no = int(replicate_no)
    except (TypeError, ValueError) as exc:
        raise RubberlabError("INVALID_ARGUMENTS", "replicate_no must be an integer >= 1") from exc
    if rep_no < 1:
        raise RubberlabError("INVALID_ARGUMENTS", "replicate_no must be >= 1")
    mname = (metric_name or "").strip()
    vtext = str(value_text if value_text is not None else "").strip()
    unit_s = (unit or "").strip()
    if not mname or not vtext or not unit_s:
        raise RubberlabError("INVALID_ARGUMENTS", "metric_name, value_text, and unit are required")

    rid = validate_strict_id(result_id, "result_id") if result_id else f"RES-{uuid.uuid4().hex[:10].upper()}"
    unc = str(uncertainty_text) if uncertainty_text is not None and str(uncertainty_text).strip() != "" else None
    now = _local_iso_now()

    con = _connect(db_path)
    try:
        con.execute("BEGIN IMMEDIATE")
        try:
            exists = con.execute(
                "SELECT test_id FROM laboratory_test WHERE test_id = ?",
                (test_id,),
            ).fetchone()
            if exists is None:
                raise RubberlabError("NOT_FOUND", f"Laboratory test not found: {test_id}")
            con.execute(
                """
                INSERT INTO laboratory_result (
                    result_id, test_id, replicate_no, specimen_location, metric_name,
                    value_text, unit, uncertainty_text, epistemic_tag, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'MEASURED', ?)
                """,
                (rid, test_id, rep_no, specimen_location, mname, vtext, unit_s, unc, now),
            )
            con.execute("COMMIT")
        except RubberlabError:
            if con.in_transaction:
                con.execute("ROLLBACK")
            raise
        except sqlite3.IntegrityError as exc:
            if con.in_transaction:
                con.execute("ROLLBACK")
            raise RubberlabError("INVALID_ARGUMENTS", f"Laboratory result constraint failed: {exc}") from exc
        except sqlite3.Error as exc:
            if con.in_transaction:
                con.execute("ROLLBACK")
            raise RubberlabError("DB_ERROR", f"Laboratory result write failed: {exc}") from exc
    finally:
        con.close()

    return {
        "result": {
            "result_id": rid,
            "test_id": test_id,
            "replicate_no": rep_no,
            "specimen_location": specimen_location,
            "metric_name": mname,
            "value_text": vtext,
            "unit": unit_s,
            "uncertainty_text": unc,
            "epistemic_tag": "MEASURED",
            "created_at": now,
        }
    }


def list_laboratory_tests(
    db_path: Path,
    *,
    formulation_id: str | None = None,
    batch_ref: str | None = None,
    standard_code: str | None = None,
    limit: int = 100,
) -> dict[str, Any]:
    _ensure_initialized(db_path)
    clauses: list[str] = []
    params: list[Any] = []
    if formulation_id:
        clauses.append("formulation_id = ?")
        params.append(formulation_id)
    if batch_ref:
        clauses.append("batch_ref = ?")
        params.append(batch_ref)
    if standard_code:
        clauses.append("standard_code = ?")
        params.append(standard_code.strip().upper())
    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    params.append(max(1, min(int(limit), 500)))

    con = _connect(db_path)
    try:
        rows = con.execute(
            f"SELECT * FROM laboratory_test {where_sql} ORDER BY created_at DESC LIMIT ?",
            params,
        ).fetchall()
        items: list[dict[str, Any]] = []
        for r in rows:
            t_obj = _row_to_lab_test_dict(r)
            res_rows = con.execute(
                "SELECT * FROM laboratory_result WHERE test_id = ? ORDER BY replicate_no ASC, created_at ASC",
                (t_obj["test_id"],),
            ).fetchall()
            t_obj["results"] = [_row_to_lab_result_dict(rr) for rr in res_rows]
            t_obj["results_count"] = len(t_obj["results"])
            items.append(t_obj)
    except sqlite3.Error as exc:
        raise RubberlabError("DB_ERROR", f"Database error: {exc}") from exc
    finally:
        con.close()

    return {"laboratory_tests": items, "count": len(items)}


def list_laboratory_results(db_path: Path, *, test_id: str) -> dict[str, Any]:
    _ensure_initialized(db_path)
    con = _connect(db_path)
    try:
        exists = con.execute(
            "SELECT test_id FROM laboratory_test WHERE test_id = ?",
            (test_id,),
        ).fetchone()
        if exists is None:
            raise RubberlabError("NOT_FOUND", f"Laboratory test not found: {test_id}")
        rows = con.execute(
            "SELECT * FROM laboratory_result WHERE test_id = ? ORDER BY replicate_no ASC, created_at ASC",
            (test_id,),
        ).fetchall()
    except RubberlabError:
        raise
    except sqlite3.Error as exc:
        raise RubberlabError("DB_ERROR", f"Database error: {exc}") from exc
    finally:
        con.close()

    items = [_row_to_lab_result_dict(r) for r in rows]
    return {"test_id": test_id, "results": items, "count": len(items)}


def _row_to_calibration_dict(r: sqlite3.Row) -> dict[str, Any]:
    return {
        "cal_id": str(r["cal_id"]),
        "model_id": str(r["model_id"]),
        "dataset_hash": str(r["dataset_hash"]),
        "batch_split": json.loads(r["batch_split_json"]),
        "fitted_params": json.loads(r["fitted_params_json"]),
        "metrics": json.loads(r["metrics_json"]),
        "residuals": json.loads(r["residuals_json"]),
        "applicability_domain": json.loads(r["applicability_domain_json"]),
        "status": str(r["status"]),
        "created_at": str(r["created_at"]),
    }


def create_calibration_run(
    db_path: Path,
    *,
    model_id: str,
    dataset_hash: str,
    batch_split: dict[str, Any],
    fitted_params: dict[str, Any],
    metrics: dict[str, Any],
    residuals: list[dict[str, Any]],
    applicability_domain: dict[str, Any],
    status: str,
    cal_id: str | None = None,
) -> dict[str, Any]:
    _ensure_initialized(db_path)
    st = (status or "").strip().upper()
    if st not in _VALID_CALIBRATION_STATUSES:
        raise RubberlabError(
            "INVALID_ARGUMENTS",
            f"status must be one of {sorted(_VALID_CALIBRATION_STATUSES)}, got {status!r}",
        )
    cid = validate_strict_id(cal_id, "cal_id") if cal_id else f"CAL-{uuid.uuid4().hex[:10].upper()}"
    now = _local_iso_now()

    con = _connect(db_path)
    try:
        con.execute("BEGIN IMMEDIATE")
        try:
            mv = con.execute(
                "SELECT model_id FROM model_version WHERE model_id = ?",
                (model_id,),
            ).fetchone()
            if mv is None:
                con.execute(
                    """
                    INSERT INTO model_version (
                        model_id, engine_name, model_name, version, mathematical_scope,
                        citation_dois_json, calibration_status, applicability_domain_json, created_at
                    ) VALUES (?, 'calibration', ?, '1.0.0', 'Engine 6 batch-grouped calibration', '[]', ?, ?, ?)
                    """,
                    (
                        model_id,
                        model_id,
                        st,
                        json.dumps(applicability_domain, ensure_ascii=False, default=_json_decimal_default),
                        now,
                    ),
                )
            else:
                con.execute(
                    """
                    UPDATE model_version
                    SET calibration_status = ?, applicability_domain_json = ?
                    WHERE model_id = ?
                    """,
                    (
                        st,
                        json.dumps(applicability_domain, ensure_ascii=False, default=_json_decimal_default),
                        model_id,
                    ),
                )
            con.execute(
                """
                INSERT INTO calibration_run (
                    cal_id, model_id, dataset_hash, batch_split_json,
                    fitted_params_json, metrics_json, residuals_json,
                    applicability_domain_json, status, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    cid,
                    model_id,
                    dataset_hash,
                    json.dumps(batch_split, ensure_ascii=False, default=_json_decimal_default),
                    json.dumps(fitted_params, ensure_ascii=False, default=_json_decimal_default),
                    json.dumps(metrics, ensure_ascii=False, default=_json_decimal_default),
                    json.dumps(residuals, ensure_ascii=False, default=_json_decimal_default),
                    json.dumps(applicability_domain, ensure_ascii=False, default=_json_decimal_default),
                    st,
                    now,
                ),
            )
            con.execute("COMMIT")
        except sqlite3.Error as exc:
            if con.in_transaction:
                con.execute("ROLLBACK")
            raise RubberlabError("DB_ERROR", f"Calibration run write failed: {exc}") from exc
    finally:
        con.close()

    return {
        "calibration_run": {
            "cal_id": cid,
            "model_id": model_id,
            "dataset_hash": dataset_hash,
            "batch_split": batch_split,
            "fitted_params": fitted_params,
            "metrics": metrics,
            "residuals": residuals,
            "applicability_domain": applicability_domain,
            "status": st,
            "created_at": now,
        }
    }


def get_calibration_run(db_path: Path, cal_id: str) -> dict[str, Any]:
    _ensure_initialized(db_path)
    con = _connect(db_path)
    try:
        row = con.execute(
            "SELECT * FROM calibration_run WHERE cal_id = ?",
            (cal_id,),
        ).fetchone()
        if row is None:
            raise RubberlabError("NOT_FOUND", f"Calibration run not found: {cal_id}")
    except RubberlabError:
        raise
    except sqlite3.Error as exc:
        raise RubberlabError("DB_ERROR", f"Database error: {exc}") from exc
    finally:
        con.close()
    return {"calibration_run": _row_to_calibration_dict(row)}


def list_calibration_runs(
    db_path: Path,
    *,
    model_id: str | None = None,
    limit: int = 50,
) -> dict[str, Any]:
    _ensure_initialized(db_path)
    clauses: list[str] = []
    params: list[Any] = []
    if model_id:
        clauses.append("model_id = ?")
        params.append(model_id)
    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    params.append(max(1, min(int(limit), 200)))

    con = _connect(db_path)
    try:
        rows = con.execute(
            f"SELECT * FROM calibration_run {where_sql} ORDER BY created_at DESC LIMIT ?",
            params,
        ).fetchall()
    except sqlite3.Error as exc:
        raise RubberlabError("DB_ERROR", f"Database error: {exc}") from exc
    finally:
        con.close()

    items = [_row_to_calibration_dict(r) for r in rows]
    return {"calibration_runs": items, "count": len(items)}





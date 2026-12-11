"""SQLite store with transactional migrations and append-only formulation history."""

import hashlib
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
    validate_create_payload,
)
from rubberlab.domain.units import (
    FRACTION_TOLERANCE,
    RUBBER_FAMILIES,
    canonical_decimal_str,
    parse_family_assignment,
    parse_set_spec,
    to_kg,
    validate_family,
)
from rubberlab.domain.validation import FIXED_STATUS, evaluate_readiness, evaluate_validation
from rubberlab.reference import (
    REFERENCE_BASIS,
    REFERENCE_FORMULATION_ID,
    REFERENCE_INGREDIENTS,
)

_MIGRATION_NAME_RE = re.compile(r"^\d{4}_.+\.sql$")


def _local_iso_now() -> str:
    return datetime.now().astimezone().isoformat()


def default_migrations_dir() -> Path:
    return Path(__file__).resolve().parents[2] / "database" / "migrations"


def _connect(db_path: Path) -> sqlite3.Connection:
    con = sqlite3.connect(str(db_path), isolation_level=None)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    return con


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
    mig_dir = migrations_dir or default_migrations_dir()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    con = _connect(db_path)
    applied_now: list[str] = []
    try:
        con.execute("BEGIN")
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
            con.execute("ROLLBACK")
            raise

        already = {
            row["filename"]
            for row in con.execute("SELECT filename FROM schema_migration").fetchall()
        }

        migration_files = sorted(
            p for p in mig_dir.iterdir() if p.is_file() and _MIGRATION_NAME_RE.match(p.name)
        )
        for mig_file in migration_files:
            if mig_file.name in already:
                continue
            sql_text = mig_file.read_text(encoding="utf-8")
            statements = _split_sql_statements(sql_text)
            con.execute("BEGIN")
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
                con.execute("ROLLBACK")
                raise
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
    formulation_id, basis, raw_ingredients = validate_create_payload(payload)
    resolved = resolve_ingredients(basis, raw_ingredients)

    con = _connect(db_path)
    try:
        con.execute("BEGIN")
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
            con.execute("ROLLBACK")
            raise
    finally:
        con.close()

    return {"formulation_id": formulation_id, "revision": 1}


def import_reference(db_path: Path) -> dict[str, Any]:
    resolved = resolve_ingredients(REFERENCE_BASIS, REFERENCE_INGREDIENTS)
    con = _connect(db_path)
    try:
        con.execute("BEGIN")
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
            con.execute("ROLLBACK")
            raise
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

    con = _connect(db_path)
    try:
        con.execute("BEGIN")
        try:
            form_row = con.execute(
                "SELECT formulation_id FROM formulation WHERE formulation_id = ?",
                (formulation_id,),
            ).fetchone()
            if form_row is None:
                raise RubberlabError("NOT_FOUND", f"Formulation not found: {formulation_id}")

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

            order: list[str] = []
            by_family: dict[str, dict[str, Any]] = {}
            for row in ing_rows:
                fam = row["family"]
                order.append(fam)
                by_family[fam] = {
                    "family": fam,
                    "mass_kg": Decimal(row["mass_kg"]),
                    "grade_id": row["grade_id"],
                    "lot_id": row["lot_id"],
                }

            parsed_sets = [parse_set_spec(spec) for spec in set_specs]
            parsed_grades = [parse_family_assignment(spec, "grade_id") for spec in grade_specs]
            parsed_lots = [parse_family_assignment(spec, "lot_id") for spec in lot_specs]

            # Ensure any new families introduced via --set appear in deterministic order.
            for fam, _amt, _unit in parsed_sets:
                if fam not in by_family:
                    order.append(fam)
                    by_family[fam] = {
                        "family": fam,
                        "mass_kg": Decimal("0"),
                        "grade_id": None,
                        "lot_id": None,
                    }

            rubber_sets = [item for item in parsed_sets if item[0] in RUBBER_FAMILIES]
            frac_sets = [item for item in rubber_sets if item[2] == "fraction_of_rubber"]
            if frac_sets:
                all_rubber_families = {f for f in order if f in RUBBER_FAMILIES}
                frac_families = {item[0] for item in frac_sets}
                if len(frac_sets) != len(rubber_sets) or frac_families != all_rubber_families:
                    raise RubberlabError(
                        "MIXED_RUBBER_UNITS",
                        "All rubber families must use fraction_of_rubber when revising by fraction",
                    )
                frac_sum = sum((item[1] for item in frac_sets), Decimal("0"))
                if abs(frac_sum - Decimal("1")) > FRACTION_TOLERANCE:
                    raise RubberlabError(
                        "FRACTIONS_NOT_NORMALIZED",
                        f"Rubber fractions must sum to 1 within {FRACTION_TOLERANCE}, got {frac_sum}",
                    )
                base_rubber_mass = Decimal(latest_rev["rubber_mass_kg"])
                if base_rubber_mass <= 0:
                    raise RubberlabError("BASIS_REQUIRED", "Positive rubber mass basis required")
                for fam, amt, _unit in frac_sets:
                    by_family[fam]["mass_kg"] = amt * base_rubber_mass
            else:
                for fam, amt, unit in rubber_sets:
                    by_family[fam]["mass_kg"] = to_kg(amt, unit)

            new_rubber_mass = sum(
                (by_family[f]["mass_kg"] for f in order if f in RUBBER_FAMILIES),
                Decimal("0"),
            )

            for fam, amt, unit in parsed_sets:
                if fam in RUBBER_FAMILIES:
                    continue
                if unit == "phr":
                    if new_rubber_mass <= 0:
                        raise RubberlabError(
                            "BASIS_REQUIRED",
                            "phr requires positive rubber mass",
                        )
                    by_family[fam]["mass_kg"] = (amt * new_rubber_mass) / Decimal("100")
                else:
                    by_family[fam]["mass_kg"] = to_kg(amt, unit)

            for fam, grade_id in parsed_grades:
                if fam not in by_family:
                    raise RubberlabError(
                        "NOT_FOUND",
                        f"Ingredient family {fam} not present in formulation {formulation_id}",
                    )
                by_family[fam]["grade_id"] = grade_id

            for fam, lot_id in parsed_lots:
                if fam not in by_family:
                    raise RubberlabError(
                        "NOT_FOUND",
                        f"Ingredient family {fam} not present in formulation {formulation_id}",
                    )
                by_family[fam]["lot_id"] = lot_id

            new_ingredients = [
                ResolvedIngredient(
                    family=by_family[f]["family"],
                    mass_kg=by_family[f]["mass_kg"],
                    grade_id=by_family[f]["grade_id"],
                    lot_id=by_family[f]["lot_id"],
                )
                for f in order
            ]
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
            con.execute("ROLLBACK")
            raise
    finally:
        con.close()

    return {"formulation_id": formulation_id, "revision": new_revision}


def _load_revision_record(
    con: sqlite3.Connection, formulation_id: str, revision: int | None
) -> dict[str, Any]:
    form_row = con.execute(
        "SELECT formulation_id, schema_version FROM formulation WHERE formulation_id = ?",
        (formulation_id,),
    ).fetchone()
    if form_row is None:
        raise RubberlabError("NOT_FOUND", f"Formulation not found: {formulation_id}")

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


def show_formulation(
    db_path: Path, formulation_id: str, revision: int | None = None
) -> dict[str, Any]:
    con = _connect(db_path)
    try:
        record = _load_revision_record(con, formulation_id, revision)
    finally:
        con.close()
    return {"formulation": record}


def validate_formulation(
    db_path: Path, formulation_id: str, revision: int | None = None
) -> dict[str, Any]:
    con = _connect(db_path)
    try:
        record = _load_revision_record(con, formulation_id, revision)
    finally:
        con.close()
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
    con = _connect(db_path)
    try:
        rows = con.execute(
            """
            SELECT event_type, formulation_id, revision, at, reason
            FROM audit_event
            ORDER BY event_id ASC
            """
        ).fetchall()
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
    name = supplier_name.strip()
    if not name:
        raise RubberlabError("INVALID_ARGUMENTS", "Supplier name must not be empty")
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
    if doc_type not in _VALID_DOC_TYPES:
        raise RubberlabError(
            "INVALID_ARGUMENTS",
            f"Document type must be one of {sorted(_VALID_DOC_TYPES)}, got {doc_type!r}",
        )
    if not file_path.is_file():
        raise RubberlabError("FILE_NOT_FOUND", f"Document file not found: {file_path}")
    sha256 = hashlib.sha256(file_path.read_bytes()).hexdigest()

    con = _connect(db_path)
    try:
        con.execute("BEGIN")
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
                    str(file_path),
                    sha256,
                    now_iso,
                ),
            )
            con.execute("COMMIT")
        except Exception:
            con.execute("ROLLBACK")
            raise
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
) -> dict[str, Any]:
    validated_family = validate_family(family)
    con = _connect(db_path)
    try:
        con.execute("BEGIN")
        try:
            doc_row = con.execute(
                "SELECT 1 FROM supplier_document WHERE document_id = ?",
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

            now_iso = _local_iso_now()
            supplier_id = _get_or_create_supplier(con, supplier_name, now_iso)
            con.execute(
                """
                INSERT INTO material_grade (
                    grade_id, family, supplier_id, grade_code,
                    tds_document_id, created_at
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    grade_id,
                    validated_family,
                    supplier_id,
                    grade_code,
                    tds_doc_id,
                    now_iso,
                ),
            )
            con.execute("COMMIT")
        except Exception:
            con.execute("ROLLBACK")
            raise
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
) -> dict[str, Any]:
    con = _connect(db_path)
    try:
        con.execute("BEGIN")
        try:
            grade_row = con.execute(
                "SELECT 1 FROM material_grade WHERE grade_id = ?",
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

            now_iso = _local_iso_now()
            con.execute(
                """
                INSERT INTO material_lot (lot_id, grade_id, supplier_lot, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (lot_id, grade_id, supplier_lot, now_iso),
            )
            con.execute("COMMIT")
        except Exception:
            con.execute("ROLLBACK")
            raise
    finally:
        con.close()

    return {"lot_id": lot_id, "grade_id": grade_id}


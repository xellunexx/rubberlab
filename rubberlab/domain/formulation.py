"""Pure formulation resolution and deterministic mass-balance calculations."""

from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Mapping, Sequence

from rubberlab.domain.errors import RubberlabError
from rubberlab.domain.units import (
    FRACTION_QUANTIZE,
    FRACTION_TOLERANCE,
    RUBBER_FAMILIES,
    exact_mass_context,
    parse_family_assignment,
    parse_positive_decimal,
    parse_set_spec,
    to_kg,
    validate_family,
    validate_strict_id,
    validate_unit,
    validate_unit_for_family,
)

SCHEMA_VERSION = "rubberlab.formulation/1.0"
ALLOWED_TOP_KEYS: frozenset[str] = frozenset({"formulation_id", "basis", "ingredients"})
ALLOWED_BASIS_KEYS: frozenset[str] = frozenset({"type", "rubber_mass_kg"})
ALLOWED_INGREDIENT_KEYS: frozenset[str] = frozenset(
    {"family", "amount", "unit", "grade_id", "lot_id"}
)


@dataclass(frozen=True)
class ResolvedIngredient:
    family: str
    mass_kg: Decimal
    grade_id: str | None = None
    lot_id: str | None = None


@dataclass(frozen=True)
class CalculatedBalance:
    rubber_mass_kg: Decimal
    binder_mass_kg: Decimal
    total_mass_kg: Decimal
    binder_phr: Decimal | None
    fraction_of_rubber: dict[str, Decimal]
    fraction_of_total: dict[str, Decimal]


def validate_create_payload(payload: Any) -> tuple[str, Mapping[str, Any], list[Mapping[str, Any]]]:
    if not isinstance(payload, dict):
        raise RubberlabError("INVALID_JSON", "Formulation payload must be a JSON object")

    unknown_top = set(payload) - ALLOWED_TOP_KEYS
    if unknown_top:
        raise RubberlabError(
            "FORBIDDEN_FIELD",
            f"Unsupported or forbidden top-level fields: {sorted(unknown_top)}",
        )

    formulation_id = validate_strict_id(payload.get("formulation_id"), "formulation_id")

    basis = payload.get("basis")
    if basis is None:
        raise RubberlabError("BASIS_REQUIRED", "basis is required")
    if not isinstance(basis, dict):
        raise RubberlabError("BASIS_REQUIRED", "basis must be an object")
    unknown_basis = set(basis) - ALLOWED_BASIS_KEYS
    if unknown_basis:
        raise RubberlabError(
            "FORBIDDEN_FIELD",
            f"Unsupported basis fields: {sorted(unknown_basis)}",
        )
    if basis.get("type") != "RUBBER_MASS":
        raise RubberlabError("BASIS_REQUIRED", "basis.type must be RUBBER_MASS")

    ingredients = payload.get("ingredients")
    if not isinstance(ingredients, list) or len(ingredients) == 0:
        raise RubberlabError("NO_INGREDIENTS", "At least one ingredient is required")

    return formulation_id, basis, ingredients


def _validate_optional_id(value: Any, field_name: str) -> str | None:
    if value is None:
        return None
    return validate_strict_id(value, field_name)


def resolve_ingredients(
    basis: Mapping[str, Any] | None,
    raw_ingredients: Sequence[Mapping[str, Any]],
) -> list[ResolvedIngredient]:
    if basis is None or not isinstance(basis, Mapping) or basis.get("type") != "RUBBER_MASS":
        raise RubberlabError("BASIS_REQUIRED", "basis with type RUBBER_MASS is required")

    unknown_basis = set(basis) - ALLOWED_BASIS_KEYS
    if unknown_basis:
        raise RubberlabError(
            "FORBIDDEN_FIELD",
            f"Unsupported basis fields: {sorted(unknown_basis)}",
        )

    if not raw_ingredients:
        raise RubberlabError("NO_INGREDIENTS", "At least one ingredient is required")

    declared_rubber_mass: Decimal | None = None
    if "rubber_mass_kg" in basis and basis["rubber_mass_kg"] is not None:
        declared_rubber_mass = parse_positive_decimal(basis["rubber_mass_kg"])

    parsed_rows: list[tuple[str, Decimal, str, str | None, str | None]] = []
    seen_families: set[str] = set()

    for raw in raw_ingredients:
        if not isinstance(raw, Mapping):
            raise RubberlabError("FORBIDDEN_FIELD", "Each ingredient must be an object")
        unknown_keys = set(raw) - ALLOWED_INGREDIENT_KEYS
        if unknown_keys:
            raise RubberlabError(
                "FORBIDDEN_FIELD",
                f"Unsupported ingredient fields: {sorted(unknown_keys)}",
            )
        family = validate_family(raw.get("family"))
        if family in seen_families:
            raise RubberlabError("DUPLICATE_FAMILY", f"Duplicate ingredient family: {family}")
        seen_families.add(family)

        unit = validate_unit(raw.get("unit"))
        validate_unit_for_family(family, unit)
        amount = parse_positive_decimal(raw.get("amount"))
        grade_id = _validate_optional_id(raw.get("grade_id"), "grade_id")
        lot_id = _validate_optional_id(raw.get("lot_id"), "lot_id")
        parsed_rows.append((family, amount, unit, grade_id, lot_id))

    rubber_rows = [row for row in parsed_rows if row[0] in RUBBER_FAMILIES]
    if not rubber_rows:
        raise RubberlabError(
            "NO_RUBBER",
            "At least one rubber-family ingredient is required under RUBBER_MASS basis",
        )
    rubber_uses_fraction = [row[2] == "fraction_of_rubber" for row in rubber_rows]

    if any(rubber_uses_fraction) and not all(rubber_uses_fraction):
        raise RubberlabError(
            "MIXED_RUBBER_UNITS",
            "Rubber ingredients must all use fraction_of_rubber or all use mass units",
        )

    rubber_masses: dict[str, Decimal] = {}
    if all(rubber_uses_fraction):
        if declared_rubber_mass is None:
            raise RubberlabError(
                "BASIS_REQUIRED",
                "basis.rubber_mass_kg is required when using fraction_of_rubber",
            )
        with exact_mass_context():
            fraction_sum = sum((row[1] for row in rubber_rows), Decimal("0"))
            diff = abs(fraction_sum - Decimal("1"))
        if diff > FRACTION_TOLERANCE:
            raise RubberlabError(
                "FRACTIONS_NOT_NORMALIZED",
                f"Rubber fractions must sum to 1 within {FRACTION_TOLERANCE}, got {fraction_sum}",
            )
        with exact_mass_context():
            for family, amount, _unit, _gid, _lid in rubber_rows:
                rubber_masses[family] = amount * declared_rubber_mass
            rubber_mass_kg = sum(rubber_masses.values(), Decimal("0"))
    else:
        for family, amount, unit, _gid, _lid in rubber_rows:
            rubber_masses[family] = to_kg(amount, unit)
        with exact_mass_context():
            rubber_mass_kg = sum(rubber_masses.values(), Decimal("0"))
        if declared_rubber_mass is not None and rubber_mass_kg != declared_rubber_mass:
            raise RubberlabError(
                "BASIS_MISMATCH",
                f"Declared basis.rubber_mass_kg ({declared_rubber_mass}) does not match rubber sum ({rubber_mass_kg})",
            )

    resolved: list[ResolvedIngredient] = []
    for family, amount, unit, grade_id, lot_id in parsed_rows:
        if family in RUBBER_FAMILIES:
            mass_kg = rubber_masses[family]
        elif unit == "phr":
            if rubber_mass_kg <= 0:
                raise RubberlabError(
                    "BASIS_REQUIRED",
                    "phr requires a positive rubber mass from rubber-family ingredients",
                )
            with exact_mass_context():
                mass_kg = (amount * rubber_mass_kg) / Decimal("100")
        else:
            mass_kg = to_kg(amount, unit)
        resolved.append(
            ResolvedIngredient(
                family=family,
                mass_kg=mass_kg,
                grade_id=grade_id,
                lot_id=lot_id,
            )
        )

    # Verify stored sums fit exactly within 28-digit precision.
    with exact_mass_context():
        _total_check = sum((ing.mass_kg for ing in resolved), Decimal("0"))
        _binder_check = sum(
            (ing.mass_kg for ing in resolved if ing.family == "PU_BINDER"),
            Decimal("0"),
        )

    return resolved


def revise_ingredients(
    previous_ingredients: Sequence[ResolvedIngredient],
    set_specs: Sequence[str],
    grade_specs: Sequence[str],
    lot_specs: Sequence[str],
) -> list[ResolvedIngredient]:
    parsed_sets: list[tuple[str, Decimal, str]] = []
    seen_sets: set[str] = set()
    for spec in set_specs:
        fam, amt, unit = parse_set_spec(spec)
        if fam in seen_sets:
            raise RubberlabError("DUPLICATE_FAMILY", f"Duplicate --set family: {fam}")
        seen_sets.add(fam)
        parsed_sets.append((fam, amt, unit))

    parsed_grades: list[tuple[str, str]] = []
    seen_grades: set[str] = set()
    for spec in grade_specs:
        fam, gid = parse_family_assignment(spec, "grade_id")
        if fam in seen_grades:
            raise RubberlabError("DUPLICATE_FAMILY", f"Duplicate --grade family: {fam}")
        seen_grades.add(fam)
        parsed_grades.append((fam, gid))

    parsed_lots: list[tuple[str, str]] = []
    seen_lots: set[str] = set()
    for spec in lot_specs:
        fam, lid = parse_family_assignment(spec, "lot_id")
        if fam in seen_lots:
            raise RubberlabError("DUPLICATE_FAMILY", f"Duplicate --lot family: {fam}")
        seen_lots.add(fam)
        parsed_lots.append((fam, lid))

    if not parsed_sets and not parsed_grades and not parsed_lots:
        raise RubberlabError("NO_CHANGES", "No changes specified for revision")

    order: list[str] = []
    raw_by_family: dict[str, dict[str, Any]] = {}
    for ing in previous_ingredients:
        order.append(ing.family)
        raw_by_family[ing.family] = {
            "family": ing.family,
            "amount": ing.mass_kg,
            "unit": "kg",
            "grade_id": ing.grade_id,
            "lot_id": ing.lot_id,
        }

    for fam, amt, unit in parsed_sets:
        if fam not in raw_by_family:
            order.append(fam)
            raw_by_family[fam] = {
                "family": fam,
                "amount": amt,
                "unit": unit,
                "grade_id": None,
                "lot_id": None,
            }
        else:
            raw_by_family[fam]["amount"] = amt
            raw_by_family[fam]["unit"] = unit

    for fam, gid in parsed_grades:
        if fam not in raw_by_family:
            raise RubberlabError(
                "NOT_FOUND",
                f"Ingredient family {fam} not present in formulation",
            )
        raw_by_family[fam]["grade_id"] = gid

    for fam, lid in parsed_lots:
        if fam not in raw_by_family:
            raise RubberlabError(
                "NOT_FOUND",
                f"Ingredient family {fam} not present in formulation",
            )
        raw_by_family[fam]["lot_id"] = lid

    raw_list = [raw_by_family[f] for f in order]
    any_rubber_fraction = any(
        entry["family"] in RUBBER_FAMILIES and entry["unit"] == "fraction_of_rubber"
        for entry in raw_list
    )
    if any_rubber_fraction:
        prev_rubber_mass = calculate_mass_balance(previous_ingredients).rubber_mass_kg
        basis: dict[str, Any] = {
            "type": "RUBBER_MASS",
            "rubber_mass_kg": prev_rubber_mass,
        }
    else:
        basis = {"type": "RUBBER_MASS"}

    resolved = resolve_ingredients(basis, raw_list)
    if resolved == list(previous_ingredients):
        raise RubberlabError(
            "NO_CHANGES",
            "Revision produces no changes from the latest revision",
        )
    return resolved


def calculate_mass_balance(ingredients: Sequence[ResolvedIngredient]) -> CalculatedBalance:
    with exact_mass_context():
        rubber_mass_kg = sum(
            (ing.mass_kg for ing in ingredients if ing.family in RUBBER_FAMILIES),
            Decimal("0"),
        )
        binder_mass_kg = sum(
            (ing.mass_kg for ing in ingredients if ing.family == "PU_BINDER"),
            Decimal("0"),
        )
        total_mass_kg = sum((ing.mass_kg for ing in ingredients), Decimal("0"))

    has_binder = any(ing.family == "PU_BINDER" for ing in ingredients)
    binder_phr: Decimal | None = None
    if has_binder and rubber_mass_kg > 0:
        binder_phr = (Decimal("100") * binder_mass_kg) / rubber_mass_kg

    fraction_of_rubber: dict[str, Decimal] = {}
    if rubber_mass_kg > 0:
        for ing in ingredients:
            if ing.family in RUBBER_FAMILIES:
                fraction_of_rubber[ing.family] = (ing.mass_kg / rubber_mass_kg).quantize(
                    FRACTION_QUANTIZE
                )

    fraction_of_total: dict[str, Decimal] = {}
    if total_mass_kg > 0:
        for ing in ingredients:
            fraction_of_total[ing.family] = (ing.mass_kg / total_mass_kg).quantize(
                FRACTION_QUANTIZE
            )

    return CalculatedBalance(
        rubber_mass_kg=rubber_mass_kg,
        binder_mass_kg=binder_mass_kg,
        total_mass_kg=total_mass_kg,
        binder_phr=binder_phr,
        fraction_of_rubber=fraction_of_rubber,
        fraction_of_total=fraction_of_total,
    )

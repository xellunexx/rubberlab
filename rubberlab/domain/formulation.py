"""Pure formulation resolution and deterministic mass-balance calculations."""

from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Mapping, Sequence

from rubberlab.domain.errors import RubberlabError
from rubberlab.domain.units import (
    FRACTION_QUANTIZE,
    FRACTION_TOLERANCE,
    RUBBER_FAMILIES,
    parse_positive_decimal,
    to_kg,
    validate_family,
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
        raise RubberlabError("FORBIDDEN_FIELD", "Formulation payload must be a JSON object")

    unknown_top = set(payload) - ALLOWED_TOP_KEYS
    if unknown_top:
        raise RubberlabError(
            "FORBIDDEN_FIELD",
            f"Unsupported or forbidden top-level fields: {sorted(unknown_top)}",
        )

    formulation_id = payload.get("formulation_id")
    if not isinstance(formulation_id, str) or not formulation_id.strip():
        raise RubberlabError("FORBIDDEN_FIELD", "formulation_id must be a non-empty string")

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

    return formulation_id.strip(), basis, ingredients


def _validate_optional_id(value: Any, field_name: str) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str) or not value.strip():
        raise RubberlabError("FORBIDDEN_FIELD", f"{field_name} must be a non-empty string or null")
    return value.strip()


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
            raise RubberlabError("FORBIDDEN_FIELD", f"Duplicate ingredient family: {family}")
        seen_families.add(family)

        unit = validate_unit(raw.get("unit"))
        validate_unit_for_family(family, unit)
        amount = parse_positive_decimal(raw.get("amount"))
        grade_id = _validate_optional_id(raw.get("grade_id"), "grade_id")
        lot_id = _validate_optional_id(raw.get("lot_id"), "lot_id")
        parsed_rows.append((family, amount, unit, grade_id, lot_id))

    rubber_rows = [row for row in parsed_rows if row[0] in RUBBER_FAMILIES]
    rubber_uses_fraction = [row[2] == "fraction_of_rubber" for row in rubber_rows]

    if any(rubber_uses_fraction) and not all(rubber_uses_fraction):
        raise RubberlabError(
            "MIXED_RUBBER_UNITS",
            "Rubber ingredients must all use fraction_of_rubber or all use mass units",
        )

    rubber_masses: dict[str, Decimal] = {}
    if rubber_rows and all(rubber_uses_fraction):
        if declared_rubber_mass is None:
            raise RubberlabError(
                "BASIS_REQUIRED",
                "basis.rubber_mass_kg is required when using fraction_of_rubber",
            )
        fraction_sum = sum((row[1] for row in rubber_rows), Decimal("0"))
        if abs(fraction_sum - Decimal("1")) > FRACTION_TOLERANCE:
            raise RubberlabError(
                "FRACTIONS_NOT_NORMALIZED",
                f"Rubber fractions must sum to 1 within {FRACTION_TOLERANCE}, got {fraction_sum}",
            )
        for family, amount, _unit, _gid, _lid in rubber_rows:
            rubber_masses[family] = amount * declared_rubber_mass
    else:
        for family, amount, unit, _gid, _lid in rubber_rows:
            rubber_masses[family] = to_kg(amount, unit)

    rubber_mass_kg = sum(rubber_masses.values(), Decimal("0"))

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

    return resolved


def calculate_mass_balance(ingredients: Sequence[ResolvedIngredient]) -> CalculatedBalance:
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

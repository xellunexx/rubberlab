"""Pure unit conversion, family validation, and decimal parsing rules."""

import re
from decimal import Decimal, InvalidOperation
from typing import Any

from rubberlab.domain.errors import RubberlabError

RUBBER_FAMILIES: frozenset[str] = frozenset({"EPDM", "SBR", "RECYCLED_RUBBER"})
NON_RUBBER_FAMILIES: frozenset[str] = frozenset(
    {"PU_BINDER", "TPU", "PIGMENT", "FILLER", "CATALYST", "ADDITIVE"}
)
VALID_FAMILIES: frozenset[str] = RUBBER_FAMILIES | NON_RUBBER_FAMILIES

# Exact SI and international avoirdupois conversion factors to kg.
MASS_UNIT_FACTORS_KG: dict[str, Decimal] = {
    "kg": Decimal("1"),
    "g": Decimal("0.001"),
    "t": Decimal("1000"),
    "lb": Decimal("0.45359237"),
}
VALID_UNITS: frozenset[str] = frozenset(MASS_UNIT_FACTORS_KG) | frozenset(
    {"phr", "fraction_of_rubber"}
)

FRACTION_TOLERANCE: Decimal = Decimal("1e-9")
FRACTION_QUANTIZE: Decimal = Decimal("0.000000000001")

_NUMBER_AND_UNIT_RE = re.compile(
    r"^\s*([+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?)\s*([A-Za-z_]*)\s*$"
)
_KNOWN_UNITS_BY_LEN: tuple[str, ...] = tuple(
    sorted(VALID_UNITS, key=len, reverse=True)
)


def validate_family(family: Any) -> str:
    if not isinstance(family, str) or family not in VALID_FAMILIES:
        raise RubberlabError("UNKNOWN_FAMILY", f"Unknown material family: {family!r}")
    return family


def validate_unit(unit: Any) -> str:
    if unit is None or (isinstance(unit, str) and not unit.strip()):
        raise RubberlabError("UNIT_REQUIRED", "Ingredient unit is required")
    if not isinstance(unit, str) or unit not in VALID_UNITS:
        raise RubberlabError("UNKNOWN_UNIT", f"Unknown unit: {unit!r}")
    return unit


def validate_unit_for_family(family: str, unit: str) -> None:
    if unit == "phr" and family in RUBBER_FAMILIES:
        raise RubberlabError(
            "INVALID_UNIT_FOR_FAMILY",
            f"Unit 'phr' is not allowed for rubber family {family}",
        )
    if unit == "fraction_of_rubber" and family not in RUBBER_FAMILIES:
        raise RubberlabError(
            "INVALID_UNIT_FOR_FAMILY",
            f"Unit 'fraction_of_rubber' is not allowed for non-rubber family {family}",
        )


def parse_positive_decimal(raw: Any) -> Decimal:
    if isinstance(raw, bool) or not isinstance(raw, (Decimal, int, str)):
        raise RubberlabError("INVALID_AMOUNT", f"Amount must be a positive finite number: {raw!r}")
    if isinstance(raw, Decimal):
        value = raw
    elif isinstance(raw, int):
        value = Decimal(raw)
    else:
        text = raw.strip()
        if not text:
            raise RubberlabError("INVALID_AMOUNT", "Amount must not be empty")
        try:
            value = Decimal(text)
        except InvalidOperation as exc:
            raise RubberlabError("INVALID_AMOUNT", f"Invalid numeric amount: {raw!r}") from exc
    if not value.is_finite() or value <= 0:
        raise RubberlabError(
            "INVALID_AMOUNT",
            f"Amount must be a finite number greater than zero: {raw!r}",
        )
    return value


def to_kg(amount: Decimal, unit: str) -> Decimal:
    if unit not in MASS_UNIT_FACTORS_KG:
        raise RubberlabError("UNKNOWN_UNIT", f"Not a direct mass unit: {unit!r}")
    return amount * MASS_UNIT_FACTORS_KG[unit]


def canonical_decimal_str(value: Decimal) -> str:
    if not value.is_finite():
        raise RubberlabError("INVALID_AMOUNT", f"Non-finite decimal value: {value!r}")
    if value == 0:
        return "0"
    text = format(value.normalize(), "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text


def parse_set_spec(spec: str) -> tuple[str, Decimal, str]:
    if "=" not in spec:
        raise RubberlabError("INVALID_AMOUNT", f"Expected FAMILY=<amount><unit>, got: {spec!r}")
    family_raw, rhs = spec.split("=", 1)
    family = validate_family(family_raw.strip())
    rhs = rhs.strip()
    if not rhs:
        raise RubberlabError("INVALID_AMOUNT", f"Missing amount for {family}")

    match = _NUMBER_AND_UNIT_RE.match(rhs)
    if match:
        num_str, unit_str = match.group(1), match.group(2)
        if not unit_str:
            raise RubberlabError("UNIT_REQUIRED", f"Unit is required for {family}: {rhs!r}")
        unit = validate_unit(unit_str)
        validate_unit_for_family(family, unit)
        amount = parse_positive_decimal(num_str)
        return family, amount, unit

    # Non-numeric prefix such as NaNkg or abckg: strip known unit suffix if present.
    for candidate in _KNOWN_UNITS_BY_LEN:
        if rhs.endswith(candidate):
            prefix = rhs[: -len(candidate)].strip()
            parse_positive_decimal(prefix)
    raise RubberlabError("INVALID_AMOUNT", f"Invalid amount/unit specification: {rhs!r}")


def parse_family_assignment(spec: str, field_name: str) -> tuple[str, str]:
    if "=" not in spec:
        raise RubberlabError(
            "INVALID_ARGUMENTS",
            f"Expected FAMILY=<{field_name}>, got: {spec!r}",
        )
    family_raw, value_raw = spec.split("=", 1)
    family = validate_family(family_raw.strip())
    value = value_raw.strip()
    if not value:
        raise RubberlabError("INVALID_ARGUMENTS", f"Missing {field_name} for {family}")
    return family, value


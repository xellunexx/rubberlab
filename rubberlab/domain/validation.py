"""Pure fail-closed validation gates and production readiness evaluation."""

from decimal import Decimal
from typing import Mapping, Sequence

from rubberlab.domain.formulation import ResolvedIngredient, calculate_mass_balance

FIXED_STATUS = "UNVALIDATED"
GATE_COMPATIBILITY = "NOT_ESTABLISHED"
GATE_PROCESS_WINDOW = "UNKNOWN"
GATE_PERFORMANCE = "NOT_VALIDATED"

PASSING_GATE_STATES: frozenset[str] = frozenset({"PASS", "COMPLETE"})


def evaluate_validation(
    ingredients: Sequence[ResolvedIngredient],
    stored_rubber_mass_kg: Decimal,
    stored_total_mass_kg: Decimal,
) -> dict[str, str]:
    mass_ok = False
    if ingredients and all(ing.mass_kg.is_finite() and ing.mass_kg > 0 for ing in ingredients):
        calc = calculate_mass_balance(ingredients)
        mass_ok = (
            calc.rubber_mass_kg == stored_rubber_mass_kg
            and calc.total_mass_kg == stored_total_mass_kg
        )

    material_identity = (
        "COMPLETE"
        if ingredients and all(ing.grade_id is not None for ing in ingredients)
        else "INCOMPLETE"
    )
    lot_traceability = (
        "COMPLETE"
        if ingredients and all(ing.lot_id is not None for ing in ingredients)
        else "INCOMPLETE"
    )

    return {
        "mass_balance": "PASS" if mass_ok else "FAIL",
        "material_identity": material_identity,
        "lot_traceability": lot_traceability,
        "compatibility": GATE_COMPATIBILITY,
        "process_window": GATE_PROCESS_WINDOW,
        "performance": GATE_PERFORMANCE,
    }


def evaluate_readiness(validation: Mapping[str, str]) -> tuple[str, list[str]]:
    blocking = [gate for gate, state in validation.items() if state not in PASSING_GATE_STATES]
    readiness = "READY" if not blocking else "BLOCKED"
    return readiness, blocking


def is_history_consistent(
    revision_numbers: Sequence[int],
    event_revisions: Sequence[int | None],
) -> bool:
    if not revision_numbers:
        return False
    expected = list(range(1, len(revision_numbers) + 1))
    if sorted(revision_numbers) != expected:
        return False
    if any(not isinstance(rev, int) or isinstance(rev, bool) for rev in event_revisions):
        return False
    return sorted(rev for rev in event_revisions if rev is not None) == expected

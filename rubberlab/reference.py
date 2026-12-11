"""Reference formulation constants (single source of truth).

Source: RUBBERLAB-FULL-SPEC.md section 0.2 (lines 44-60) and section 4.4 (lines 383-414).
All material grades and lots remain null/UNKNOWN until real supplier data exist.
"""

from decimal import Decimal

REFERENCE_FORMULATION_ID = "RL-EPDM-SBR-001"
REFERENCE_BASIS: dict[str, str] = {"type": "RUBBER_MASS"}

# Spec 0.2 arithmetic-only reference batch on a 100 kg rubber basis (110 kg total).
REFERENCE_INGREDIENTS: tuple[dict[str, object], ...] = (
    {"family": "EPDM", "amount": Decimal("65"), "unit": "kg", "grade_id": None, "lot_id": None},
    {"family": "SBR", "amount": Decimal("20"), "unit": "kg", "grade_id": None, "lot_id": None},
    {
        "family": "RECYCLED_RUBBER",
        "amount": Decimal("15"),
        "unit": "kg",
        "grade_id": None,
        "lot_id": None,
    },
    {
        "family": "PU_BINDER",
        "amount": Decimal("10"),
        "unit": "kg",
        "grade_id": None,
        "lot_id": None,
    },
)

import unittest
from decimal import Decimal

from rubberlab.domain.errors import RubberlabError
from rubberlab.domain.formulation import (
    calculate_mass_balance,
    resolve_ingredients,
    revise_ingredients,
    validate_create_payload,
    ResolvedIngredient,
)
from rubberlab.domain.units import parse_positive_decimal, to_kg, validate_unit_for_family
from rubberlab.domain.validation import (
    evaluate_readiness,
    evaluate_validation,
    is_history_consistent,
)


class TestUnits(unittest.TestCase):
    def test_mass_unit_factors_exact(self):
        self.assertEqual(to_kg(Decimal("65000"), "g"), Decimal("65"))
        self.assertEqual(to_kg(Decimal("0.02"), "t"), Decimal("20"))
        self.assertEqual(to_kg(Decimal("1"), "lb"), Decimal("0.45359237"))
        self.assertEqual(to_kg(Decimal("15"), "kg"), Decimal("15"))

    def test_invalid_unit_for_family(self):
        with self.assertRaises(RubberlabError) as ctx:
            validate_unit_for_family("EPDM", "phr")
        self.assertEqual(ctx.exception.code, "INVALID_UNIT_FOR_FAMILY")

        with self.assertRaises(RubberlabError) as ctx:
            validate_unit_for_family("PU_BINDER", "fraction_of_rubber")
        self.assertEqual(ctx.exception.code, "INVALID_UNIT_FOR_FAMILY")

    def test_rejects_non_positive_and_non_finite_amounts(self):
        for bad in ("0", "-1", "NaN", "Infinity", "-Infinity", "abc", "", True, False):
            with self.subTest(bad=bad):
                with self.assertRaises(RubberlabError) as ctx:
                    parse_positive_decimal(bad)
                self.assertEqual(ctx.exception.code, "INVALID_AMOUNT")


class TestFormulationDomain(unittest.TestCase):
    def test_mixed_rubber_units_rejected(self):
        basis = {"type": "RUBBER_MASS", "rubber_mass_kg": "100"}
        ingredients = [
            {"family": "EPDM", "amount": "0.65", "unit": "fraction_of_rubber"},
            {"family": "SBR", "amount": "20", "unit": "kg"},
        ]
        with self.assertRaises(RubberlabError) as ctx:
            resolve_ingredients(basis, ingredients)
        self.assertEqual(ctx.exception.code, "MIXED_RUBBER_UNITS")

    def test_fraction_tolerance_boundaries(self):
        basis = {"type": "RUBBER_MASS", "rubber_mass_kg": "100"}
        # Off by 5e-10 -> accepted
        ok_ings = [
            {"family": "EPDM", "amount": "0.65", "unit": "fraction_of_rubber"},
            {"family": "SBR", "amount": "0.20", "unit": "fraction_of_rubber"},
            {"family": "RECYCLED_RUBBER", "amount": "0.1500000005", "unit": "fraction_of_rubber"},
        ]
        resolved = resolve_ingredients(basis, ok_ings)
        self.assertEqual(len(resolved), 3)

        # Off by 2e-9 -> rejected
        bad_ings = [
            {"family": "EPDM", "amount": "0.65", "unit": "fraction_of_rubber"},
            {"family": "SBR", "amount": "0.20", "unit": "fraction_of_rubber"},
            {"family": "RECYCLED_RUBBER", "amount": "0.150000002", "unit": "fraction_of_rubber"},
        ]
        with self.assertRaises(RubberlabError) as ctx:
            resolve_ingredients(basis, bad_ings)
        self.assertEqual(ctx.exception.code, "FRACTIONS_NOT_NORMALIZED")

    def test_reference_mass_balance(self):
        ingredients = [
            ResolvedIngredient("EPDM", Decimal("65"), None, None),
            ResolvedIngredient("SBR", Decimal("20"), None, None),
            ResolvedIngredient("RECYCLED_RUBBER", Decimal("15"), None, None),
            ResolvedIngredient("PU_BINDER", Decimal("10"), None, None),
        ]
        calc = calculate_mass_balance(ingredients)
        self.assertEqual(calc.rubber_mass_kg, Decimal("100"))
        self.assertEqual(calc.binder_mass_kg, Decimal("10"))
        self.assertEqual(calc.total_mass_kg, Decimal("110"))
        self.assertEqual(calc.binder_phr, Decimal("10"))
        self.assertEqual(calc.fraction_of_rubber["EPDM"], Decimal("0.650000000000"))
        self.assertEqual(calc.fraction_of_total["PU_BINDER"], Decimal("0.090909090909"))

    def test_mass_balance_fail_on_corrupted_domain_data(self):
        ingredients = [
            ResolvedIngredient("EPDM", Decimal("65"), None, None),
            ResolvedIngredient("SBR", Decimal("20"), None, None),
            ResolvedIngredient("RECYCLED_RUBBER", Decimal("15"), None, None),
            ResolvedIngredient("PU_BINDER", Decimal("10"), None, None),
        ]
        # Stored total disagrees with recomputed sum (110 vs 999)
        gates = evaluate_validation(
            ingredients,
            stored_rubber_mass_kg=Decimal("100"),
            stored_total_mass_kg=Decimal("999"),
        )
        self.assertEqual(gates["mass_balance"], "FAIL")
        readiness, blocking = evaluate_readiness(gates)
        self.assertEqual(readiness, "BLOCKED")
        self.assertIn("mass_balance", blocking)

    def test_unknown_and_forbidden_top_level_keys_rejected(self):
        base = {
            "formulation_id": "T-KEYS",
            "basis": {"type": "RUBBER_MASS"},
            "ingredients": [{"family": "EPDM", "amount": "100", "unit": "kg"}],
        }
        for key, value in (
            ("status", "UNVALIDATED"),
            ("validation", {"compatibility": "PASS"}),
            ("calculated", {"total_mass_kg": "100"}),
            ("revision", 1),
            ("production_readiness", "READY"),
            ("extra_unknown_key", "anything"),
        ):
            with self.subTest(key=key):
                payload = dict(base)
                payload[key] = value
                with self.assertRaises(RubberlabError) as ctx:
                    validate_create_payload(payload)
                self.assertEqual(ctx.exception.code, "FORBIDDEN_FIELD")

    def test_pure_revise_phr_on_new_rubber_mass(self):
        prev = [
            ResolvedIngredient("EPDM", Decimal("65"), None, None),
            ResolvedIngredient("SBR", Decimal("20"), None, None),
            ResolvedIngredient("RECYCLED_RUBBER", Decimal("15"), None, None),
            ResolvedIngredient("PU_BINDER", Decimal("10"), None, None),
        ]
        updated = revise_ingredients(prev, ["PU_BINDER=10phr", "EPDM=165kg"], [], [])
        masses = {i.family: i.mass_kg for i in updated}
        self.assertEqual(
            masses,
            {
                "EPDM": Decimal("165"),
                "SBR": Decimal("20"),
                "RECYCLED_RUBBER": Decimal("15"),
                "PU_BINDER": Decimal("20"),
            },
        )

    def test_pure_revise_fraction_tolerance_and_no_changes(self):
        prev = [
            ResolvedIngredient("EPDM", Decimal("65"), None, None),
            ResolvedIngredient("SBR", Decimal("20"), None, None),
            ResolvedIngredient("RECYCLED_RUBBER", Decimal("15"), None, None),
            ResolvedIngredient("PU_BINDER", Decimal("10"), None, None),
        ]
        # Off by 5e-10 -> accepted
        ok_updated = revise_ingredients(
            prev,
            [
                "EPDM=0.50fraction_of_rubber",
                "SBR=0.30fraction_of_rubber",
                "RECYCLED_RUBBER=0.2000000005fraction_of_rubber",
            ],
            [],
            [],
        )
        self.assertEqual(ok_updated[0].mass_kg, Decimal("50"))

        # Off by 2e-9 -> rejected
        with self.assertRaises(RubberlabError) as ctx:
            revise_ingredients(
                prev,
                [
                    "EPDM=0.50fraction_of_rubber",
                    "SBR=0.30fraction_of_rubber",
                    "RECYCLED_RUBBER=0.200000002fraction_of_rubber",
                ],
                [],
                [],
            )
        self.assertEqual(ctx.exception.code, "FRACTIONS_NOT_NORMALIZED")

        # Equal input -> NO_CHANGES
        with self.assertRaises(RubberlabError) as ctx_eq:
            revise_ingredients(prev, ["PU_BINDER=10phr"], [], [])
        self.assertEqual(ctx_eq.exception.code, "NO_CHANGES")

        # Duplicate family in --set, --grade, --lot -> DUPLICATE_FAMILY
        with self.assertRaises(RubberlabError) as ctx_dup:
            revise_ingredients(prev, ["PU_BINDER=11kg", "PU_BINDER=12kg"], [], [])
        self.assertEqual(ctx_dup.exception.code, "DUPLICATE_FAMILY")

    def test_sum_needing_29_digits_raises_precision_exceeded(self):
        basis = {"type": "RUBBER_MASS"}
        # 1e27 + 0.1 requires 29 significant digits -> must not round silently
        ingredients = [
            {"family": "EPDM", "amount": "1000000000000000000000000000", "unit": "kg"},
            {"family": "SBR", "amount": "0.1", "unit": "kg"},
        ]
        with self.assertRaises(RubberlabError) as ctx:
            resolve_ingredients(basis, ingredients)
        self.assertEqual(ctx.exception.code, "PRECISION_EXCEEDED")

    def test_json_space_grade_id_raises_invalid_id(self):
        basis = {"type": "RUBBER_MASS"}
        ingredients = [
            {"family": "EPDM", "amount": "100", "unit": "kg", "grade_id": " "},
        ]
        with self.assertRaises(RubberlabError) as ctx:
            resolve_ingredients(basis, ingredients)
        self.assertEqual(ctx.exception.code, "INVALID_ID")

    def test_mass_range_bounds_exact(self):
        basis = {"type": "RUBBER_MASS"}
        # Lower bound inclusive: 1E-28 accepted; 9.9E-29 refused
        resolved_min = resolve_ingredients(
            basis, [{"family": "EPDM", "amount": "1E-28", "unit": "kg"}]
        )
        self.assertEqual(resolved_min[0].mass_kg, Decimal("1E-28"))
        with self.assertRaises(RubberlabError) as ctx_low:
            resolve_ingredients(basis, [{"family": "EPDM", "amount": "9.9E-29", "unit": "kg"}])
        self.assertEqual(ctx_low.exception.code, "AMOUNT_OUT_OF_RANGE")

        # Upper bound exclusive: 28 nines accepted; 1E+28 refused
        max_ok = "9" * 28
        resolved_max = resolve_ingredients(
            basis, [{"family": "EPDM", "amount": max_ok, "unit": "kg"}]
        )
        self.assertEqual(resolved_max[0].mass_kg, Decimal(max_ok))
        with self.assertRaises(RubberlabError) as ctx_high:
            resolve_ingredients(basis, [{"family": "EPDM", "amount": "1E+28", "unit": "kg"}])
        self.assertEqual(ctx_high.exception.code, "AMOUNT_OUT_OF_RANGE")

    def test_history_consistency_pure_function(self):
        self.assertTrue(is_history_consistent([1], [1]))
        self.assertTrue(is_history_consistent([1, 2, 3], [3, 1, 2]))
        # Gap in revision numbers
        self.assertFalse(is_history_consistent([1, 3], [1, 3]))
        # Revision with no audit event
        self.assertFalse(is_history_consistent([1, 2], [1]))
        # Revision with two audit events
        self.assertFalse(is_history_consistent([1], [1, 1]))
        # Empty or null event revision
        self.assertFalse(is_history_consistent([], []))
        self.assertFalse(is_history_consistent([1], [None]))

    def test_phr_mass_below_range_refused_and_at_lower_bound_accepted(self):
        basis = {"type": "RUBBER_MASS"}
        # 1E-7 phr on 1E-20 kg rubber = 1E-29 kg -> AMOUNT_OUT_OF_RANGE
        with self.assertRaises(RubberlabError) as ctx:
            resolve_ingredients(
                basis,
                [
                    {"family": "EPDM", "amount": "1E-20", "unit": "kg"},
                    {"family": "PIGMENT", "amount": "1E-7", "unit": "phr"},
                ],
            )
        self.assertEqual(ctx.exception.code, "AMOUNT_OUT_OF_RANGE")

        # 1E-6 phr on 1E-20 kg rubber = 1E-28 kg -> accepted
        resolved = resolve_ingredients(
            basis,
            [
                {"family": "EPDM", "amount": "1E-20", "unit": "kg"},
                {"family": "PIGMENT", "amount": "1E-6", "unit": "phr"},
            ],
        )
        masses = {ing.family: ing.mass_kg for ing in resolved}
        self.assertEqual(masses, {"EPDM": Decimal("1E-20"), "PIGMENT": Decimal("1E-28")})


if __name__ == "__main__":
    unittest.main()

"""Physics verification and adversarial tests for Bed Balance (Engine 1) and Coating (Engine 2)."""

from __future__ import annotations

import math
import unittest

from rubberlab.domain.errors import RubberlabError
from rubberlab.engines.bed_balance import BedBalanceAdapter
from rubberlab.engines.coating import CoatingWettingAdapter


class TestBedBalanceEngine(unittest.TestCase):
    def test_exact_mass_and_volume_conservation_engineering(self) -> None:
        adapter = BedBalanceAdapter()
        payload = {
            "ingredients": [
                {
                    "family": "EPDM",
                    "mass_kg": "80.0",
                    "true_density_kg_m3": "1250.0",
                    "bulk_density_kg_m3": "500.0",
                },
                {
                    "family": "SBR",
                    "mass_kg": "20.0",
                    "true_density_kg_m3": "1150.0",
                    "bulk_density_kg_m3": "460.0",
                },
                {
                    "family": "PU_BINDER",
                    "mass_kg": "12.0",
                    "true_density_kg_m3": "1100.0",
                },
            ]
        }
        adapter.validate_inputs(payload, "ENGINEERING")
        prepared = adapter.prepare(payload, "ENGINEERING")
        raw = adapter.run(prepared)
        env = adapter.collect_results(raw, prepared, "deadbeef")

        out = env["outputs"]
        self.assertEqual(env["epistemic_tag"], "CALCULATED")
        self.assertEqual(env["calibration_status"], "VERIFIED_NUMERICALLY")
        self.assertAlmostEqual(out["total_mass_kg"], 112.0, places=12)
        self.assertAlmostEqual(out["rubber_mass_kg"], 100.0, places=12)
        self.assertAlmostEqual(out["binder_mass_kg"], 12.0, places=12)
        self.assertAlmostEqual(out["mass_balance_residual_kg"], 0.0, places=12)

        expected_v_rub = 80.0 / 1250.0 + 20.0 / 1150.0
        expected_v_b = 12.0 / 1100.0
        self.assertAlmostEqual(out["rubber_solid_volume_m3"], expected_v_rub, places=12)
        self.assertAlmostEqual(out["binder_volume_m3"], expected_v_b, places=12)
        self.assertTrue(0.0 < out["loose_bed_void_fraction"] < 1.0)
        self.assertTrue(out["binder_to_void_fill_ratio"] > 0.0)

    def test_bed_balance_engineering_fails_closed_on_missing_density(self) -> None:
        adapter = BedBalanceAdapter()
        payload = {
            "ingredients": [
                {"family": "EPDM", "mass_kg": "100.0"},  # missing true_density_kg_m3 & bulk_density_kg_m3
                {"family": "PU_BINDER", "mass_kg": "10.0"},
            ]
        }
        with self.assertRaises(RubberlabError) as ctx:
            adapter.validate_inputs(payload, "ENGINEERING")
        self.assertEqual(ctx.exception.code, "INPUT_INCOMPLETE")

    def test_bed_balance_exploration_stamps_illustrative(self) -> None:
        adapter = BedBalanceAdapter()
        payload = {
            "ingredients": [
                {"family": "EPDM", "mass_kg": "100.0"},
                {"family": "PU_BINDER", "mass_kg": "10.0"},
            ]
        }
        adapter.validate_inputs(payload, "EXPLORATION")
        prepared = adapter.prepare(payload, "EXPLORATION")
        env = adapter.collect_results(adapter.run(prepared), prepared, "hash123")
        self.assertEqual(env["epistemic_tag"], "ILLUSTRATIVE")
        self.assertEqual(env["calibration_status"], "UNCALIBRATED")
        self.assertNotEqual(env["epistemic_tag"], "MEASURED")


class TestCoatingEngine(unittest.TestCase):
    def test_monodisperse_sphere_analytical_oracle_within_1e12(self) -> None:
        """Spec 17.3: h_mean = (m_b / rho_b) / (6 * m_r / (rho_r * d)) within 1e-12 relative error."""
        adapter = CoatingWettingAdapter()
        m_r = 100.0
        rho_r = 1200.0
        d_mm = 2.0
        d_m = d_mm / 1000.0
        m_b = 12.0
        rho_b = 1100.0

        expected_sm = 6.0 / (1.0 * rho_r * d_m)
        expected_h_m = (m_b / rho_b) / (m_r * expected_sm)

        payload = {
            "fidelity_level": 1,
            "rubber_fractions": [
                {
                    "family": "EPDM",
                    "mass_kg": m_r,
                    "true_density_kg_m3": rho_r,
                    "sphericity": 1.0,
                    "sieve_bins": [{"d_mm": d_mm, "weight_fraction": 1.0}],
                }
            ],
            "binder_mass_kg": m_b,
            "binder_density_kg_m3": rho_b,
        }
        adapter.validate_inputs(payload, "ENGINEERING")
        prepared = adapter.prepare(payload, "ENGINEERING")
        env = adapter.collect_results(adapter.run(prepared), prepared, "snap01")

        out = env["outputs"]
        rel_err_h = abs(out["h_mean_m"] - expected_h_m) / expected_h_m
        rel_err_sm = abs(out["total_surface_area_m2"] - (m_r * expected_sm)) / (m_r * expected_sm)
        self.assertLess(rel_err_h, 1e-12)
        self.assertLess(rel_err_sm, 1e-12)
        self.assertAlmostEqual(out["h_mean_um"], expected_h_m * 1e6, places=9)
        self.assertIn("does NOT prove uniform physical coverage", out["disclaimer"])
        self.assertGreater(env["uncertainty"]["h_mean_sigma_um"], 0.0)
        self.assertIn("10.1007/s10035-018-0792-3", env["citation_dois"])

    def test_monotonic_film_thickness_inverse_to_surface_area(self) -> None:
        """Halving particle diameter doubles surface area and halves h_mean."""
        adapter = CoatingWettingAdapter()
        base = {
            "fidelity_level": 1,
            "rubber_fractions": [
                {
                    "family": "SBR",
                    "mass_kg": 50.0,
                    "true_density_kg_m3": 1150.0,
                    "sphericity": 0.85,
                    "sieve_bins": [{"d_mm": 4.0, "weight_fraction": 1.0}],
                }
            ],
            "binder_mass_kg": 6.0,
            "binder_density_kg_m3": 1100.0,
        }
        fine = {
            **base,
            "rubber_fractions": [
                {
                    "family": "SBR",
                    "mass_kg": 50.0,
                    "true_density_kg_m3": 1150.0,
                    "sphericity": 0.85,
                    "sieve_bins": [{"d_mm": 2.0, "weight_fraction": 1.0}],
                }
            ],
        }
        env_coarse = adapter.collect_results(adapter.run(adapter.prepare(base, "ENGINEERING")), adapter.prepare(base, "ENGINEERING"), "a")
        env_fine = adapter.collect_results(adapter.run(adapter.prepare(fine, "ENGINEERING")), adapter.prepare(fine, "ENGINEERING"), "b")
        ratio = env_coarse["outputs"]["h_mean_m"] / env_fine["outputs"]["h_mean_m"]
        self.assertAlmostEqual(ratio, 2.0, places=12)

    def test_level2_wetting_capillary_and_recycled_warning(self) -> None:
        adapter = CoatingWettingAdapter()
        payload = {
            "fidelity_level": 2,
            "rubber_fractions": [
                {
                    "family": "RECYCLED_RUBBER",
                    "mass_kg": 100.0,
                    "true_density_kg_m3": 1180.0,
                    "sphericity": 0.72,
                    "sieve_bins": [
                        {"d_mm": 1.0, "weight_fraction": 0.3},
                        {"d_mm": 3.0, "weight_fraction": 0.7},
                    ],
                    "recycled_inspected": False,
                }
            ],
            "binder_mass_kg": 10.0,
            "binder_density_kg_m3": 1100.0,
            "viscosity_mpa_s": 1500.0,
            "surface_tension_n_m": 0.038,
            "contact_angle_deg": 42.0,
            "shear_rate_s1": 25.0,
        }
        adapter.validate_inputs(payload, "ENGINEERING")
        prepared = adapter.prepare(payload, "ENGINEERING")
        env = adapter.collect_results(adapter.run(prepared), prepared, "snap02")
        out = env["outputs"]
        self.assertEqual(env["epistemic_tag"], "SIMULATED")
        self.assertGreater(out["capillary_number"], 0.0)
        self.assertLess(out["spreading_parameter_n_m"], 0.0)
        self.assertIn("uncoated_area_risk_index", out)
        warning_codes = [w["code"] for w in env["warnings"]]
        self.assertIn("RECYCLED_SURFACE_ABSORPTION_UNCHARACTERIZED", warning_codes)

    def test_coating_engineering_fails_closed_on_missing_psd(self) -> None:
        adapter = CoatingWettingAdapter()
        payload = {
            "fidelity_level": 1,
            "rubber_fractions": [
                {"family": "EPDM", "mass_kg": 100.0, "true_density_kg_m3": 1200.0}
            ],
            "binder_mass_kg": 10.0,
            "binder_density_kg_m3": 1100.0,
        }
        with self.assertRaises(RubberlabError) as ctx:
            adapter.validate_inputs(payload, "ENGINEERING")
        self.assertEqual(ctx.exception.code, "INPUT_INCOMPLETE")


if __name__ == "__main__":
    unittest.main()

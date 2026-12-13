"""Physics verification & adversarial tests for Engine 3: PU Cure Kinetics, Chemorheology & CO2 Blister Hazard."""

from __future__ import annotations

import math
import unittest

from rubberlab.domain.errors import RubberlabError
from rubberlab.engines.cure_kinetics import PUCureKineticsAdapter


class TestPUCureKineticsEngine(unittest.TestCase):
    def test_isothermal_first_order_analytical_benchmark_max_err_lt_1e5(self) -> None:
        """Spec 17.3: Kamal-Sourour with A2=0, n=1, no diffusion ceiling matches alpha(t) = 1 - exp(-k*t) within 1e-5."""
        adapter = PUCureKineticsAdapter()
        T_C = 80.0
        T_K = T_C + 273.15
        R = 8.314462618
        A1 = 1.0e5
        Ea1 = 52000.0
        k1 = A1 * math.exp(-Ea1 / (R * T_K))

        payload = {
            "binder_system_type": "PU_2K_NCO_OH",
            "temperature_C": T_C,
            "duration_s": 1200.0,
            "n_output_points": 61,
            "A1_s1": A1,
            "Ea1_J_mol": Ea1,
            "A2_s1": 0.0,
            "Ea2_J_mol": 50000.0,
            "m_order": 1.0,
            "n_order": 1.0,
            "diffusion_control": False,
            "eta_inf_pa_s": 1.0e-5,
            "E_eta_J_mol": 32000.0,
            "alpha_gel": 0.65,
            "C1": 2.0,
            "C2": 1.0,
            "eta_work_max_pa_s": 50.0,
            "binder_mass_kg": 12.0,
            "binder_density_kg_m3": 1100.0,
            "nco_pct": 12.0,
            "granule_mass_kg": 100.0,
            "moisture_pct": 0.1,
            "mould_pressure_pa": 2.0e6,
            "has_sds": True,
        }
        adapter.validate_inputs(payload, "ENGINEERING")
        prepared = adapter.prepare(payload, "ENGINEERING")
        env = adapter.collect_results(adapter.run(prepared), prepared, "snap-cure-1")

        out = env["outputs"]
        self.assertEqual(env["epistemic_tag"], "SIMULATED")
        times = out["time_s"]
        alphas = out["alpha"]
        max_err = max(abs(a - (1.0 - math.exp(-k1 * t))) for t, a in zip(times, alphas))
        self.assertLess(max_err, 1e-5, f"Isothermal 1st-order max_err={max_err} >= 1e-5")
        self.assertIsNotNone(out["gel_time_s"])
        self.assertIsNotNone(out["pot_life_s"])
        self.assertLessEqual(out["pot_life_s"], out["gel_time_s"])

    def test_1k_moisture_cure_shows_surface_skin_over_vs_core_lag(self) -> None:
        """Thick 40mm 1K tile must show surface conversion ahead of core conversion during transient."""
        adapter = PUCureKineticsAdapter()
        payload = {
            "binder_system_type": "PU_1K_MOISTURE",
            "temperature_C": 40.0,
            "duration_s": 3600.0,
            "thickness_mm": 40.0,
            "ambient_rh_pct": 65.0,
            "binder_mass_kg": 12.0,
            "binder_density_kg_m3": 1100.0,
            "nco_pct": 8.0,
            "granule_mass_kg": 100.0,
            "moisture_pct": 0.25,
            "mould_pressure_pa": 1.5e6,
        }
        prepared = adapter.prepare(payload, "EXPLORATION")
        env = adapter.collect_results(adapter.run(prepared), prepared, "snap-1k")
        out = env["outputs"]
        self.assertEqual(env["epistemic_tag"], "ILLUSTRATIVE")
        self.assertGreater(out["surface_alpha_final"], out["core_alpha_final"])
        self.assertGreater(out["core_vs_surface_alpha_gap"], 0.05)

    def test_stoichiometric_co2_conservation_and_critical_blister_risk(self) -> None:
        """1 mol H2O -> 1 mol CO2 (limited by n_NCO / 2); high moisture triggers CRITICAL_BLISTER_RISK."""
        adapter = PUCureKineticsAdapter()
        # 100 kg granules @ 1.2% H2O => 1.2 kg H2O = 66.611 mol H2O
        # 12 kg binder @ 10% NCO => 1.2 kg NCO = 28.560 mol NCO => n_NCO / 2 = 14.280 mol CO2 max
        payload = {
            "binder_system_type": "PU_2K_NCO_OH",
            "temperature_C": 90.0,
            "duration_s": 600.0,
            "binder_mass_kg": 12.0,
            "binder_density_kg_m3": 1100.0,
            "nco_pct": 10.0,
            "granule_mass_kg": 100.0,
            "moisture_pct": 1.2,
            "mould_pressure_pa": 1.0e6,
        }
        prepared = adapter.prepare(payload, "EXPLORATION")
        env = adapter.collect_results(adapter.run(prepared), prepared, "snap-co2")
        co2 = env["outputs"]["co2_hazard"]

        expected_n_h2o = (100.0 * 0.012) / 0.018015
        expected_n_nco = (12.0 * 0.10) / 0.042017
        expected_n_co2 = min(expected_n_h2o, expected_n_nco / 2.0)
        expected_v_co2 = expected_n_co2 * 8.314462618 * (90.0 + 273.15) / 1.0e6

        self.assertAlmostEqual(co2["n_co2_max_mol"], expected_n_co2, places=6)
        self.assertAlmostEqual(co2["v_co2_m3"], expected_v_co2, places=6)
        self.assertEqual(co2["risk_level"], "CRITICAL_BLISTER_RISK")
        warn_codes = [w["code"] for w in env["warnings"]]
        self.assertIn("CRITICAL_BLISTER_RISK", warn_codes)
        self.assertIn("GHS_ISOCYANATE_SENSITIZER", warn_codes)
        self.assertIn("MISSING_SDS_WARNING", warn_codes)

    def test_tpu_rejected_with_wrong_process_route(self) -> None:
        adapter = PUCureKineticsAdapter()
        with self.assertRaises(RubberlabError) as ctx:
            adapter.validate_inputs(
                {"binder_system_type": "TPU_THERMOPLASTIC", "temperature_C": 160.0},
                "EXPLORATION",
            )
        self.assertEqual(ctx.exception.code, "WRONG_PROCESS_ROUTE")

    def test_catalyst_recommendation_rejected_with_forbidden_error(self) -> None:
        adapter = PUCureKineticsAdapter()
        with self.assertRaises(RubberlabError) as ctx:
            adapter.validate_inputs(
                {
                    "binder_system_type": "PU_2K_NCO_OH",
                    "temperature_C": 80.0,
                    "recommend_catalyst": True,
                },
                "EXPLORATION",
            )
        self.assertEqual(ctx.exception.code, "FORBIDDEN_CATALYST_RECOMMENDATION")

    def test_unknown_binder_blocked_in_engineering_mode(self) -> None:
        adapter = PUCureKineticsAdapter()
        with self.assertRaises(RubberlabError) as ctx:
            adapter.validate_inputs(
                {"binder_system_type": "UNKNOWN", "temperature_C": 80.0},
                "ENGINEERING",
            )
        self.assertEqual(ctx.exception.code, "INPUT_INCOMPLETE")


if __name__ == "__main__":
    unittest.main()

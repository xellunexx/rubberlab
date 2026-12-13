"""Physics verification & adversarial tests for Engine 4: 1D Thermal Conduction & Hydraulic Press Compaction."""

from __future__ import annotations

import math
import unittest

from rubberlab.domain.errors import RubberlabError
from rubberlab.engines.thermal_press import ThermalPressAdapter


def _analytical_slab_center_temp(T0: float, Ts: float, alpha_th: float, half_L: float, t: float) -> float:
    """Exact 1D Fourier series solution at slab center (z = L/2) for uniform T0 and constant boundary Ts."""
    if t <= 0.0:
        return T0
    Fo = alpha_th * t / (half_L * half_L)
    series = 0.0
    for n in range(50):
        lam = (2 * n + 1) * math.pi / 2.0
        term = (4.0 / math.pi) * (((-1.0) ** n) / (2 * n + 1)) * math.exp(-(lam * lam) * Fo)
        series += term
    return Ts + (T0 - Ts) * series


class TestThermalPressEngine(unittest.TestCase):
    def test_1d_analytical_thermal_conduction_and_grid_convergence(self) -> None:
        """Spec 17.3: Match exact 1D Fourier solution at slab core and verify monotonic grid convergence N=15->25->41."""
        adapter = ThermalPressAdapter()
        T0 = 25.0
        Ts = 140.0
        L_mm = 30.0
        half_L = (L_mm * 1e-3) / 2.0
        k_eff = 0.22  # W / (m K)
        rho = 950.0  # kg / m3
        cp = 1800.0  # J / (kg K)
        alpha_th = k_eff / (rho * cp)
        t_final = 900.0

        exact_core = _analytical_slab_center_temp(T0, Ts, alpha_th, half_L, t_final)

        errors: list[float] = []
        for n_nodes in (15, 25, 41):
            payload = {
                "heater_setpoint_C": Ts,
                "platen_temp_C": Ts,
                "initial_mix_temp_C": T0,
                "binder_pre_dose_temp_C": 25.0,
                "thickness_mm": L_mm,
                "duration_s": t_final,
                "k_eff_W_mK": k_eff,
                "rho_kg_m3": rho,
                "cp_J_kgK": cp,
                "R_contact_m2_K_W": 0.0,
                "mould_wall_thickness_mm": 0.0,
                "n_nodes": n_nodes,
                "hydraulic_pressure_bar": 150.0,
                "cylinder_area_m2": 0.08,
                "mould_area_eff_m2": 1.0,
                "exotherm_enabled": False,
            }
            prepared = adapter.prepare(payload, "ENGINEERING")
            env = adapter.collect_results(adapter.run(prepared), prepared, f"snap-th-{n_nodes}")
            core_final = env["outputs"]["temperatures"]["product_core_temp_C"][-1]
            errors.append(abs(core_final - exact_core))

        # Accurate to well within 0.25 C on N=41 and monotonically converging
        self.assertLess(errors[-1], 0.25, f"Thermal PDE error too large: {errors}")
        self.assertGreater(errors[0], errors[1])
        self.assertGreater(errors[1], errors[2])

    def test_six_mandatory_temperatures_and_platen_vs_core_lag(self) -> None:
        """Spec 11.2: All 6 temperatures must be reported and platen != core during transient."""
        adapter = ThermalPressAdapter()
        payload = {
            "heater_setpoint_C": 145.0,
            "platen_temp_C": 140.0,
            "initial_mix_temp_C": 22.0,
            "binder_pre_dose_temp_C": 24.0,
            "thickness_mm": 40.0,
            "duration_s": 480.0,
            "hydraulic_pressure_bar": 180.0,
            "cylinder_area_m2": 0.08,
            "mould_area_eff_m2": 1.0,
        }
        prepared = adapter.prepare(payload, "EXPLORATION")
        env = adapter.collect_results(adapter.run(prepared), prepared, "snap-6t")
        temps = env["outputs"]["temperatures"]
        for key in (
            "heater_setpoint_C",
            "platen_temp_C",
            "mould_wall_temp_C",
            "product_surface_temp_C",
            "product_core_temp_C",
            "binder_pre_dose_temp_C",
        ):
            self.assertIn(key, temps)

        # During transient of a 40mm rubber slab, core lags platen significantly
        self.assertGreater(temps["platen_temp_C"][-1] - temps["product_core_temp_C"][-1], 10.0)
        self.assertGreater(temps["product_surface_temp_C"][-1], temps["product_core_temp_C"][-1])

    def test_hydraulic_force_vs_nominal_tile_pressure_separation_and_kawakita(self) -> None:
        """Spec 6.6 / 11.3: P_nom_tile = P_hyd * A_cyl / A_mould_eff; NEVER equate P_hyd to P_nom_tile."""
        adapter = ThermalPressAdapter()
        # 200 bar = 20 MPa hydraulic; A_cyl = 0.08 m2 -> F_hyd = 1.6 MN; A_mould = 1.0 m2 -> P_nom_tile = 1.6 MPa
        payload = {
            "heater_setpoint_C": 130.0,
            "platen_temp_C": 128.0,
            "initial_mix_temp_C": 25.0,
            "binder_pre_dose_temp_C": 25.0,
            "thickness_mm": 25.0,
            "duration_s": 600.0,
            "hydraulic_pressure_bar": 200.0,
            "cylinder_area_m2": 0.08,
            "mould_area_eff_m2": 1.0,
            "initial_bulk_density_kg_m3": 500.0,
        }
        prepared = adapter.prepare(payload, "EXPLORATION")
        env = adapter.collect_results(adapter.run(prepared), prepared, "snap-press")
        press = env["outputs"]["press_mechanics"]
        comp = env["outputs"]["compaction"]

        self.assertAlmostEqual(press["hydraulic_pressure_mpa"], 20.0, places=9)
        self.assertAlmostEqual(press["hydraulic_force_kn"], 1600.0, places=9)
        self.assertAlmostEqual(press["nominal_tile_pressure_mpa"], 1.6, places=9)
        self.assertNotAlmostEqual(press["hydraulic_pressure_mpa"], press["nominal_tile_pressure_mpa"])
        self.assertEqual(press["epistemic_tag"], "CALCULATED")

        # Kawakita compaction reduces thickness and increases bulk density
        self.assertGreater(comp["compaction_strain_C"], 0.0)
        self.assertLess(comp["final_thickness_mm"], 25.0)
        self.assertGreater(comp["final_density_kg_m3"], 500.0)
        self.assertEqual(comp["epistemic_tag"], "ILLUSTRATIVE")


if __name__ == "__main__":
    unittest.main()

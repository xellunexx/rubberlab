"""Engine 4 — 1D Heated-Platen Thermal Conduction PDE, Hydraulic Press & Kawakita Compaction.

Scientific Grounding (Spec 6.6, 6.7, 7.7, 7.8, 11.2, 11.3):
- Broyer & Macosko (1976, AIChE J., 10.1002/aic.690220208)
- Barone & Caulk (1979, Int. J. Heat Mass Transfer, 10.1016/0017-9310(79)90175-3)
- Lee (1981, Polym. Eng. Sci., 10.1002/pen.760210808)
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np
from scipy.integrate import solve_ivp

from rubberlab.domain.errors import RubberlabError
from rubberlab.engines.base import (
    SimulationAdapter,
    build_result_envelope,
    check_catalyst_guardrail,
    parse_positive_float,
    require_operating_mode,
    resolve_epistemic_and_calibration,
)


class ThermalPressAdapter(SimulationAdapter):
    engine_name = "thermal_press"
    job_type = "THERMAL_PRESS"
    model_id = "thermal-press-1d-v1.0.0"
    model_name = "1D Heated-Platen Thermal Conduction PDE, Press Force & Kawakita Compaction"
    version = "1.0.0"
    mathematical_scope = (
        "1D finite-volume thermal conduction PDE across platen -> contact resistance -> mould steel -> "
        "rubber-PU composite slab (N nodes, BDF solver) outputting all 6 Spec 11.2 temperatures; "
        "exact hydraulic force vs nominal tile pressure separation; Kawakita compaction law."
    )
    citation_dois = (
        "10.1002/aic.690220208",
        "10.1016/0017-9310(79)90175-3",
        "10.1002/pen.760210808",
    )

    def validate_inputs(self, payload: dict[str, Any], operating_mode: str) -> None:
        check_catalyst_guardrail(payload)
        mode = require_operating_mode(operating_mode)
        if mode == "ENGINEERING":
            parse_positive_float(payload.get("heater_setpoint_C"), "heater_setpoint_C")
            parse_positive_float(payload.get("platen_temp_C"), "platen_temp_C")
            parse_positive_float(payload.get("initial_mix_temp_C"), "initial_mix_temp_C")
            parse_positive_float(payload.get("thickness_mm"), "thickness_mm")
            parse_positive_float(payload.get("duration_s"), "duration_s")
            parse_positive_float(payload.get("hydraulic_pressure_bar"), "hydraulic_pressure_bar")
            parse_positive_float(payload.get("cylinder_area_m2"), "cylinder_area_m2")
            parse_positive_float(payload.get("mould_area_eff_m2"), "mould_area_eff_m2")

    def prepare(self, payload: dict[str, Any], operating_mode: str) -> dict[str, Any]:
        mode = require_operating_mode(operating_mode)
        self.validate_inputs(payload, mode)
        used_defaults = False

        def _opt(key: str, default: float, allow_zero: bool = False, affects: bool = True) -> float:
            nonlocal used_defaults
            val = payload.get(key)
            if val is None or val == "":
                if affects:
                    used_defaults = True
                return default
            return parse_positive_float(val, key, allow_zero=allow_zero)

        heater_setpoint_C = _opt("heater_setpoint_C", 140.0)
        platen_temp_C = _opt("platen_temp_C", heater_setpoint_C - 3.0)
        initial_mix_temp_C = _opt("initial_mix_temp_C", 25.0)
        binder_pre_dose_temp_C = _opt("binder_pre_dose_temp_C", initial_mix_temp_C, affects=False)
        thickness_mm = _opt("thickness_mm", 30.0)
        duration_s = _opt("duration_s", 600.0)

        k_eff = _opt("k_eff_W_mK", 0.22, affects=(mode == "EXPLORATION"))
        rho = _opt("rho_kg_m3", 950.0, affects=(mode == "EXPLORATION"))
        cp = _opt("cp_J_kgK", 1800.0, affects=(mode == "EXPLORATION"))
        R_contact = _opt("R_contact_m2_K_W", 0.0015, allow_zero=True, affects=False)
        mould_wall_mm = _opt("mould_wall_thickness_mm", 12.0, allow_zero=True, affects=False)
        k_steel = _opt("k_steel_W_mK", 45.0, affects=False)

        n_nodes = max(9, min(int(payload.get("n_nodes", 25)), 101))
        n_points = max(11, min(int(payload.get("n_output_points", 61)), 501))

        # Press hydraulics & Kawakita compaction
        p_hyd_bar = _opt("hydraulic_pressure_bar", 180.0)
        a_cyl = _opt("cylinder_area_m2", 0.08)
        a_mould = _opt("mould_area_eff_m2", 1.0)
        initial_bulk_density = _opt("initial_bulk_density_kg_m3", 500.0, affects=False)
        kawakita_a = _opt("kawakita_a", 0.45, affects=False)
        kawakita_b_mpa = _opt("kawakita_b_inv_mpa", 1.2, affects=False)

        # Optional exothermic heat generation
        exotherm_enabled = bool(payload.get("exotherm_enabled", False))
        delta_H_J_kg = float(payload.get("delta_H_rxn_J_kg", 180000.0))
        binder_vol_frac = float(payload.get("binder_volume_fraction", 0.10))
        binder_rho = float(payload.get("binder_density_kg_m3", 1100.0))

        return {
            "operating_mode": mode,
            "used_illustrative_defaults": used_defaults,
            "heater_setpoint_C": heater_setpoint_C,
            "platen_temp_C": platen_temp_C,
            "initial_mix_temp_C": initial_mix_temp_C,
            "binder_pre_dose_temp_C": binder_pre_dose_temp_C,
            "thickness_mm": thickness_mm,
            "duration_s": duration_s,
            "k_eff_W_mK": k_eff,
            "rho_kg_m3": rho,
            "cp_J_kgK": cp,
            "R_contact_m2_K_W": R_contact,
            "mould_wall_thickness_mm": mould_wall_mm,
            "k_steel_W_mK": k_steel,
            "n_nodes": n_nodes,
            "n_output_points": n_points,
            "hydraulic_pressure_bar": p_hyd_bar,
            "cylinder_area_m2": a_cyl,
            "mould_area_eff_m2": a_mould,
            "initial_bulk_density_kg_m3": initial_bulk_density,
            "kawakita_a": kawakita_a,
            "kawakita_b_inv_mpa": kawakita_b_mpa,
            "exotherm_enabled": exotherm_enabled,
            "delta_H_rxn_J_kg": delta_H_J_kg,
            "binder_volume_fraction": binder_vol_frac,
            "binder_density_kg_m3": binder_rho,
        }

    def run(self, p: dict[str, Any]) -> dict[str, Any]:
        # 1. Exact Hydraulic Force vs Nominal Tile Pressure Separation (Spec 6.6 / 11.3)
        p_hyd_pa = p["hydraulic_pressure_bar"] * 1.0e5
        p_hyd_mpa = p_hyd_pa * 1.0e-6
        f_hyd_n = p_hyd_pa * p["cylinder_area_m2"]
        f_hyd_kn = f_hyd_n * 1.0e-3
        p_nom_tile_pa = f_hyd_n / p["mould_area_eff_m2"]
        p_nom_tile_mpa = p_nom_tile_pa * 1.0e-6

        # 2. Kawakita Compaction Law: C(P) = (a * b * P) / (1 + b * P)
        a_k = p["kawakita_a"]
        b_k = p["kawakita_b_inv_mpa"]
        compaction_C = (a_k * b_k * p_nom_tile_mpa) / (1.0 + b_k * p_nom_tile_mpa)
        compaction_C = min(max(compaction_C, 0.0), 0.75)
        final_thickness_mm = p["thickness_mm"] * (1.0 - compaction_C)
        final_density_kg_m3 = p["initial_bulk_density_kg_m3"] / (1.0 - compaction_C)

        # 3. 1D Symmetric Half-Slab Thermal Conduction PDE (z in [0, L/2])
        # z = 0 is product surface touching mould wall; z = L/2 is product core (dT/dz = 0).
        half_L = (p["thickness_mm"] * 1e-3) / 2.0
        N = p["n_nodes"]
        z = np.linspace(0.0, half_L, N)
        dz = z[1] - z[0]

        k_eff = p["k_eff_W_mK"]
        rho_cp = p["rho_kg_m3"] * p["cp_J_kgK"]
        alpha_th = k_eff / rho_cp

        R_mould_wall = (p["mould_wall_thickness_mm"] * 1e-3) / p["k_steel_W_mK"]
        R_total = p["R_contact_m2_K_W"] + R_mould_wall
        dirichlet_surface = R_total <= 1e-12
        h_eff = 0.0 if dirichlet_surface else (1.0 / R_total)

        T_platen = p["platen_temp_C"]
        T0 = p["initial_mix_temp_C"]

        y0 = np.full(N, T0, dtype=float)
        if dirichlet_surface:
            y0[0] = T_platen

        # Optional mild exothermic source term (first-order proxy when enabled)
        exo_enabled = p["exotherm_enabled"]
        q_exo_total = p["binder_density_kg_m3"] * p["binder_volume_fraction"] * p["delta_H_rxn_J_kg"]

        def rhs(t: float, T: np.ndarray) -> np.ndarray:
            dT = np.zeros(N, dtype=float)
            # Surface node i = 0
            if dirichlet_surface:
                dT[0] = 0.0
            else:
                # Half-cell finite volume at z = 0:
                # rho*cp*(dz/2) * dT0/dt = h_eff*(T_platen - T0) + k_eff*(T1 - T0)/dz
                q_in = h_eff * (T_platen - T[0])
                q_cond = k_eff * (T[1] - T[0]) / dz
                dT[0] = (q_in + q_cond) / (rho_cp * 0.5 * dz)

            # Interior nodes 1 .. N-2
            dT[1 : N - 1] = alpha_th * (T[2:N] - 2.0 * T[1 : N - 1] + T[0 : N - 2]) / (dz * dz)

            # Core symmetry plane i = N-1 (dT/dz = 0 => ghost T[N] = T[N-2])
            dT[N - 1] = alpha_th * 2.0 * (T[N - 2] - T[N - 1]) / (dz * dz)

            if exo_enabled:
                # Smooth exothermic release rate peaking around characteristic cure timescale
                tau = max(120.0, p["duration_s"] * 0.35)
                d_alpha_dt = math.exp(-t / tau) / tau
                dT += (q_exo_total * d_alpha_dt) / rho_cp
                if dirichlet_surface:
                    dT[0] = 0.0

            return dT

        t_eval = np.linspace(0.0, p["duration_s"], p["n_output_points"])
        sol = solve_ivp(
            rhs,
            (0.0, p["duration_s"]),
            y0,
            method="BDF",
            t_eval=t_eval,
            rtol=1e-7,
            atol=1e-9,
        )
        if not sol.success:
            raise RubberlabError("SOLVER_FAILED", f"1D thermal conduction PDE failed: {sol.message}")

        T_hist = sol.y  # shape (N, len(t_eval))
        T_surf = T_hist[0, :]
        T_core = T_hist[-1, :]
        platen_series = np.full(len(t_eval), T_platen, dtype=float)

        # Mould wall temperature sits between platen and product surface proportional to resistance ratio
        if dirichlet_surface:
            mould_wall_series = platen_series.copy()
        else:
            frac_mould = R_mould_wall / R_total if R_total > 0.0 else 0.0
            mould_wall_series = T_platen - frac_mould * (T_platen - T_surf)

        lag_final = float(T_platen - T_core[-1])

        return {
            "time_s": [float(x) for x in t_eval],
            "z_mm": [float(x * 1e3) for x in z],
            "final_temp_profile_C": [float(x) for x in T_hist[:, -1]],
            "temperatures": {
                "heater_setpoint_C": p["heater_setpoint_C"],
                "platen_temp_C": [float(x) for x in platen_series],
                "mould_wall_temp_C": [float(x) for x in mould_wall_series],
                "product_surface_temp_C": [float(x) for x in T_surf],
                "product_core_temp_C": [float(x) for x in T_core],
                "binder_pre_dose_temp_C": p["binder_pre_dose_temp_C"],
            },
            "platen_to_core_lag_C": lag_final,
            "press_mechanics": {
                "hydraulic_pressure_bar": p["hydraulic_pressure_bar"],
                "hydraulic_pressure_mpa": p_hyd_mpa,
                "cylinder_area_m2": p["cylinder_area_m2"],
                "hydraulic_force_n": f_hyd_n,
                "hydraulic_force_kn": f_hyd_kn,
                "mould_area_eff_m2": p["mould_area_eff_m2"],
                "nominal_tile_pressure_pa": p_nom_tile_pa,
                "nominal_tile_pressure_mpa": p_nom_tile_mpa,
                "epistemic_tag": "CALCULATED",
            },
            "compaction": {
                "initial_thickness_mm": p["thickness_mm"],
                "compaction_strain_C": compaction_C,
                "final_thickness_mm": final_thickness_mm,
                "initial_bulk_density_kg_m3": p["initial_bulk_density_kg_m3"],
                "final_density_kg_m3": final_density_kg_m3,
                "epistemic_tag": "ILLUSTRATIVE",
            },
        }

    def collect_results(
        self,
        raw_output: dict[str, Any],
        prepared: dict[str, Any],
        snapshot_hash: str,
    ) -> dict[str, Any]:
        epistemic, cal_status = resolve_epistemic_and_calibration(
            prepared["operating_mode"],
            engineering_epistemic_tag="SIMULATED",
            engineering_calibration_status="VERIFIED_NUMERICALLY",
            used_illustrative_defaults=prepared["used_illustrative_defaults"],
        )
        warnings: list[dict[str, Any]] = []
        if raw_output["platen_to_core_lag_C"] > 15.0:
            warnings.append(
                {
                    "code": "SIGNIFICANT_CORE_THERMAL_LAG",
                    "severity": "MEDIUM",
                    "message_en": f"Product core lags platen by {raw_output['platen_to_core_lag_C']:.1f} C at end of press cycle; verify core cure before demoulding.",
                    "message_bg": f"Ядрото на плочата изостава с {raw_output['platen_to_core_lag_C']:.1f} °C спрямо плочата на пресата; проверете втвърдяването преди демонтаж.",
                }
            )
        return build_result_envelope(
            input_snapshot_hash=snapshot_hash,
            engine_name=self.engine_name,
            model_id=self.model_id,
            model_name=self.model_name,
            model_version=self.version,
            operating_mode=prepared["operating_mode"],
            epistemic_tag=epistemic,
            calibration_status=cal_status,
            outputs=raw_output,
            uncertainty={"n_nodes": prepared["n_nodes"], "solver_rtol": 1e-7},
            warnings=warnings,
            citation_dois=list(self.citation_dois),
        )

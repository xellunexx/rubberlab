"""Engine 3 — Binder-Specific PU Cure Kinetics (1K & 2K), Chemorheology & CO2 Blister Hazard.

Scientific Grounding (Spec 7.5, 7.6, 12.2, 12.3):
- Vyazovkin et al. / ICTAC Kinetics Committee (2022, Thermochim. Acta, 10.1016/j.tca.2022.179243)
- Lipshitz & Macosko (1977, J. Appl. Polym. Sci., 10.1002/app.1977.070210803)
- Dimier, Sbirrazzuoli, Vergnes et al. (2004, Polym. Eng. Sci., 10.1002/pen.20046)
- Fernandez-d'Arlas et al. (2007, Thermochim. Acta, 10.1016/j.tca.2007.03.021)
- Chattopadhyay, Sreedhar & Raju (2005-2006, 10.1016/j.polymer.2006.03.092)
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

R_GAS = 8.314462618  # J / (mol K)
MW_H2O_KG_MOL = 0.018015  # PubChem CID 962
MW_NCO_KG_MOL = 0.042017  # -N=C=O group molar mass


def _first_crossing_time(times: np.ndarray, values: np.ndarray, threshold: float) -> float | None:
    idx = np.where(values >= threshold)[0]
    if len(idx) == 0:
        return None
    i = int(idx[0])
    if i == 0:
        return float(times[0])
    v0, v1 = float(values[i - 1]), float(values[i])
    t0, t1 = float(times[i - 1]), float(times[i])
    if abs(v1 - v0) < 1e-15:
        return t1
    frac = (threshold - v0) / (v1 - v0)
    return t0 + frac * (t1 - t0)


def compute_co2_blister_hazard(
    *,
    granule_mass_kg: float,
    moisture_pct: float,
    binder_mass_kg: float,
    binder_density_kg_m3: float,
    nco_pct: float,
    temperature_C: float,
    mould_pressure_pa: float,
) -> dict[str, Any]:
    """Spec 12.3 stoichiometric NCO + H2O -> CO2 blister hazard evaluator."""
    m_h2o_kg = granule_mass_kg * (moisture_pct / 100.0)
    n_h2o_mol = m_h2o_kg / MW_H2O_KG_MOL
    m_nco_kg = binder_mass_kg * (nco_pct / 100.0)
    n_nco_mol = m_nco_kg / MW_NCO_KG_MOL
    n_co2_max_mol = min(n_h2o_mol, n_nco_mol / 2.0)

    T_K = temperature_C + 273.15
    v_co2_m3 = (n_co2_max_mol * R_GAS * T_K) / mould_pressure_pa
    v_binder_m3 = binder_mass_kg / binder_density_kg_m3
    gamma_co2 = v_co2_m3 / v_binder_m3 if v_binder_m3 > 0.0 else 0.0

    if moisture_pct >= 1.0 or gamma_co2 >= 0.5:
        risk_level = "CRITICAL_BLISTER_RISK"
    elif moisture_pct > 0.5 or gamma_co2 >= 0.15:
        risk_level = "ELEVATED"
    else:
        risk_level = "LOW"

    return {
        "m_h2o_kg": m_h2o_kg,
        "n_h2o_mol": n_h2o_mol,
        "n_nco_mol": n_nco_mol,
        "n_co2_max_mol": n_co2_max_mol,
        "v_co2_m3": v_co2_m3,
        "v_binder_m3": v_binder_m3,
        "gamma_co2": gamma_co2,
        "moisture_pct": moisture_pct,
        "risk_level": risk_level,
    }


class PUCureKineticsAdapter(SimulationAdapter):
    engine_name = "cure_kinetics"
    job_type = "PU_CURE_KINETICS"
    model_id = "pu-cure-kinetics-v1.0.0"
    model_name = "PU 1K Moisture Diffusion-Reaction & 2K Kamal-Sourour / Castro-Macosko Solver"
    version = "1.0.0"
    mathematical_scope = (
        "2K NCO:OH Kamal-Sourour ODE (Radau) + Castro-Macosko chemorheology (pot-life & gel time); "
        "1K moisture-cure 1D half-thickness diffusion-reaction PDE exposing surface skin-over vs core lag; "
        "stoichiometric NCO+H2O->CO2 blister hazard evaluator; strict TPU route & catalyst guardrails."
    )
    citation_dois = (
        "10.1016/j.tca.2022.179243",
        "10.1002/app.1977.070210803",
        "10.1002/pen.20046",
        "10.1016/j.tca.2007.03.021",
        "10.1016/j.polymer.2006.03.092",
    )

    def _validate_binder_route(self, payload: dict[str, Any], mode: str) -> str:
        families = payload.get("families") or []
        norm_families = {str(f).strip().upper() for f in families if str(f).strip()}
        binder_type = str(payload.get("binder_system_type", "UNKNOWN")).strip().upper()

        if binder_type == "TPU_THERMOPLASTIC" or "TPU" in norm_families:
            raise RubberlabError(
                "WRONG_PROCESS_ROUTE",
                "TPU requires a thermoplastic thermal route and cannot run on the reactive PU cure solver (Spec 2.1, 3.7).",
            )
        if binder_type not in ("PU_1K_MOISTURE", "PU_2K_NCO_OH", "UNKNOWN"):
            raise RubberlabError(
                "INVALID_ARGUMENTS",
                f"Unsupported binder_system_type: {binder_type!r}",
            )
        if binder_type == "UNKNOWN":
            if mode == "ENGINEERING":
                raise RubberlabError(
                    "INPUT_INCOMPLETE",
                    "binder_system_type is UNKNOWN; ENGINEERING mode requires explicit PU_1K_MOISTURE or PU_2K_NCO_OH.",
                )
            binder_type = "PU_2K_NCO_OH"
        return binder_type

    def validate_inputs(self, payload: dict[str, Any], operating_mode: str) -> None:
        check_catalyst_guardrail(payload)
        mode = require_operating_mode(operating_mode)
        binder_type = self._validate_binder_route(payload, mode)

        if mode == "ENGINEERING":
            parse_positive_float(payload.get("temperature_C"), "temperature_C")
            parse_positive_float(payload.get("duration_s"), "duration_s")
            parse_positive_float(payload.get("binder_mass_kg"), "binder_mass_kg")
            parse_positive_float(payload.get("binder_density_kg_m3"), "binder_density_kg_m3")
            parse_positive_float(payload.get("nco_pct"), "nco_pct")
            parse_positive_float(payload.get("granule_mass_kg"), "granule_mass_kg")
            parse_positive_float(payload.get("moisture_pct"), "moisture_pct", allow_zero=True)
            parse_positive_float(payload.get("mould_pressure_pa"), "mould_pressure_pa")
            if binder_type == "PU_2K_NCO_OH":
                parse_positive_float(payload.get("A1_s1"), "A1_s1", allow_zero=True)
                parse_positive_float(payload.get("Ea1_J_mol"), "Ea1_J_mol")
            elif binder_type == "PU_1K_MOISTURE":
                parse_positive_float(payload.get("thickness_mm"), "thickness_mm")

    def prepare(self, payload: dict[str, Any], operating_mode: str) -> dict[str, Any]:
        mode = require_operating_mode(operating_mode)
        self.validate_inputs(payload, mode)
        raw_binder = str(payload.get("binder_system_type", "UNKNOWN")).strip().upper()
        binder_type = self._validate_binder_route(payload, mode)
        used_defaults = raw_binder == "UNKNOWN"

        def _opt_float(
            key: str,
            default: float,
            *,
            allow_zero: bool = False,
            affects_epistemic: bool = True,
        ) -> float:
            nonlocal used_defaults
            val = payload.get(key)
            if val is None or val == "":
                if affects_epistemic:
                    used_defaults = True
                return default
            return parse_positive_float(val, key, allow_zero=allow_zero)

        is_2k = binder_type == "PU_2K_NCO_OH"
        is_1k = binder_type == "PU_1K_MOISTURE"

        temp_C = _opt_float("temperature_C", 80.0 if is_2k else 40.0)
        duration_s = _opt_float("duration_s", 1200.0 if is_2k else 3600.0)
        n_points = max(11, min(int(payload.get("n_output_points", 61)), 501))

        # Common stoichiometry / CO2 inputs
        binder_mass_kg = _opt_float("binder_mass_kg", 12.0)
        binder_density_kg_m3 = _opt_float("binder_density_kg_m3", 1100.0)
        nco_pct = _opt_float("nco_pct", 10.0)
        granule_mass_kg = _opt_float("granule_mass_kg", 100.0)
        moisture_pct = _opt_float("moisture_pct", 0.25, allow_zero=True)
        mould_pressure_pa = _opt_float("mould_pressure_pa", 1.5e6)

        # 2K Kamal-Sourour + Castro-Macosko parameters
        A1_s1 = _opt_float("A1_s1", 2.5e4, allow_zero=True, affects_epistemic=is_2k)
        Ea1_J_mol = _opt_float("Ea1_J_mol", 50000.0, affects_epistemic=is_2k)
        A2_s1 = _opt_float("A2_s1", 1.5e5, allow_zero=True, affects_epistemic=is_2k)
        Ea2_J_mol = _opt_float("Ea2_J_mol", 52000.0, affects_epistemic=is_2k)
        m_order = _opt_float("m_order", 0.8, allow_zero=True, affects_epistemic=is_2k)
        n_order = _opt_float("n_order", 1.2, affects_epistemic=is_2k)
        diffusion_control = bool(payload.get("diffusion_control", True))
        alpha_max_diff = float(payload.get("alpha_max_diff", 0.96))
        diff_c = float(payload.get("diff_c", 25.0))

        eta_inf_pa_s = _opt_float("eta_inf_pa_s", 1.5e-5, affects_epistemic=is_2k)
        E_eta_J_mol = _opt_float("E_eta_J_mol", 32000.0, affects_epistemic=is_2k)
        alpha_gel = _opt_float("alpha_gel", 0.65, affects_epistemic=is_2k)
        C1 = _opt_float("C1", 2.0, allow_zero=True, affects_epistemic=is_2k)
        C2 = _opt_float("C2", 1.2, allow_zero=True, affects_epistemic=is_2k)
        eta_work_max_pa_s = _opt_float("eta_work_max_pa_s", 50.0, affects_epistemic=is_2k)

        # 1K Moisture-Cure PDE parameters
        thickness_mm = _opt_float("thickness_mm", 40.0, affects_epistemic=is_1k)
        ambient_rh_pct = _opt_float("ambient_rh_pct", 60.0, allow_zero=True, affects_epistemic=is_1k)
        D_w0_m2_s = _opt_float("D_w0_m2_s", 8.0e-9, affects_epistemic=is_1k)
        k_w0_m3_mol_s = _opt_float("k_w0_m3_mol_s", 1.2e-4, affects_epistemic=is_1k)
        n_nodes_1k = max(9, min(int(payload.get("n_nodes_1k", 21)), 81))

        return {
            "operating_mode": mode,
            "used_illustrative_defaults": used_defaults,
            "binder_system_type": binder_type,
            "has_sds": bool(payload.get("has_sds", False)),
            "temperature_C": temp_C,
            "duration_s": duration_s,
            "n_output_points": n_points,
            "binder_mass_kg": binder_mass_kg,
            "binder_density_kg_m3": binder_density_kg_m3,
            "nco_pct": nco_pct,
            "granule_mass_kg": granule_mass_kg,
            "moisture_pct": moisture_pct,
            "mould_pressure_pa": mould_pressure_pa,
            "A1_s1": A1_s1,
            "Ea1_J_mol": Ea1_J_mol,
            "A2_s1": A2_s1,
            "Ea2_J_mol": Ea2_J_mol,
            "m_order": m_order,
            "n_order": n_order,
            "diffusion_control": diffusion_control,
            "alpha_max_diff": alpha_max_diff,
            "diff_c": diff_c,
            "eta_inf_pa_s": eta_inf_pa_s,
            "E_eta_J_mol": E_eta_J_mol,
            "alpha_gel": alpha_gel,
            "C1": C1,
            "C2": C2,
            "eta_work_max_pa_s": eta_work_max_pa_s,
            "thickness_mm": thickness_mm,
            "ambient_rh_pct": ambient_rh_pct,
            "D_w0_m2_s": D_w0_m2_s,
            "k_w0_m3_mol_s": k_w0_m3_mol_s,
            "n_nodes_1k": n_nodes_1k,
        }

    def _run_2k(self, p: dict[str, Any]) -> dict[str, Any]:
        T_K = p["temperature_C"] + 273.15
        k1 = p["A1_s1"] * math.exp(-p["Ea1_J_mol"] / (R_GAS * T_K))
        k2 = p["A2_s1"] * math.exp(-p["Ea2_J_mol"] / (R_GAS * T_K))
        m_ord = p["m_order"]
        n_ord = p["n_order"]
        diff_ctrl = p["diffusion_control"]
        a_max = p["alpha_max_diff"]
        diff_c = p["diff_c"]

        def rhs(_t: float, y: np.ndarray) -> np.ndarray:
            a = float(np.clip(y[0], 0.0, 0.999999999))
            rate_chem = (k1 + (k2 * (a ** m_ord) if k2 > 0.0 else 0.0)) * ((1.0 - a) ** n_ord)
            if diff_ctrl:
                f_diff = 1.0 / (1.0 + math.exp(diff_c * (a - a_max)))
            else:
                f_diff = 1.0
            return np.array([rate_chem * f_diff], dtype=float)

        t_eval = np.linspace(0.0, p["duration_s"], p["n_output_points"])
        sol = solve_ivp(
            rhs,
            (0.0, p["duration_s"]),
            np.array([0.0], dtype=float),
            method="Radau",
            t_eval=t_eval,
            rtol=1e-9,
            atol=1e-11,
        )
        if not sol.success:
            raise RubberlabError("SOLVER_FAILED", f"2K cure ODE solver failed: {sol.message}")

        alphas = np.clip(sol.y[0], 0.0, 1.0)
        # Castro-Macosko chemorheology
        eta_0 = p["eta_inf_pa_s"] * math.exp(p["E_eta_J_mol"] / (R_GAS * T_K))
        ag = p["alpha_gel"]
        C1, C2 = p["C1"], p["C2"]
        viscosities: list[float] = []
        eta_cap = 1.0e6
        for a in alphas:
            if a >= ag * 0.999:
                viscosities.append(eta_cap)
            else:
                eta_val = eta_0 * ((ag / (ag - float(a))) ** (C1 + C2 * float(a)))
                viscosities.append(min(eta_val, eta_cap))
        visc_arr = np.array(viscosities, dtype=float)

        pot_life_s = _first_crossing_time(t_eval, visc_arr, p["eta_work_max_pa_s"])
        gel_time_s = _first_crossing_time(t_eval, alphas, ag)
        t85_s = _first_crossing_time(t_eval, alphas, 0.85)
        t90_s = _first_crossing_time(t_eval, alphas, 0.90)

        return {
            "binder_system_type": "PU_2K_NCO_OH",
            "temperature_C": p["temperature_C"],
            "time_s": [float(x) for x in t_eval],
            "alpha": [float(x) for x in alphas],
            "viscosity_pa_s": [float(x) for x in visc_arr],
            "initial_viscosity_pa_s": float(visc_arr[0]),
            "final_alpha": float(alphas[-1]),
            "pot_life_s": pot_life_s,
            "gel_time_s": gel_time_s,
            "time_to_85pct_cure_s": t85_s,
            "time_to_90pct_cure_s": t90_s,
        }

    def _run_1k(self, p: dict[str, Any]) -> dict[str, Any]:
        # 1D half-thickness z in [0, L/2]: surface at z=0, core symmetry plane at z=L/2
        half_L = (p["thickness_mm"] * 1e-3) / 2.0
        N = p["n_nodes_1k"]
        z = np.linspace(0.0, half_L, N)
        dz = z[1] - z[0]

        T_K = p["temperature_C"] + 273.15
        # Arrhenius temperature scaling around 298.15 K
        temp_scale_D = math.exp(-20000.0 / R_GAS * (1.0 / T_K - 1.0 / 298.15))
        temp_scale_k = math.exp(-42000.0 / R_GAS * (1.0 / T_K - 1.0 / 298.15))
        D_base = p["D_w0_m2_s"] * temp_scale_D
        k_w = p["k_w0_m3_mol_s"] * temp_scale_k

        # Initial NCO concentration in binder phase (mol/m3)
        C_nco_0 = (p["binder_density_kg_m3"] * (p["nco_pct"] / 100.0)) / MW_NCO_KG_MOL
        # Equilibrium moisture concentration at surface from ambient RH
        C_w_surf = max(5.0, 250.0 * (p["ambient_rh_pct"] / 100.0))
        # Initial dissolved moisture inside granule bed (small fraction of C_w_surf)
        C_w_init = min(C_w_surf * 0.15, (p["moisture_pct"] / 100.0) * 50.0)

        y0 = np.zeros(2 * N, dtype=float)
        y0[:N] = C_w_init
        y0[0] = C_w_surf
        y0[N:] = C_nco_0

        def rhs(_t: float, y: np.ndarray) -> np.ndarray:
            cw = np.maximum(y[:N], 0.0)
            cnco = np.maximum(y[N:], 0.0)
            alpha_loc = np.clip(1.0 - cnco / C_nco_0, 0.0, 1.0)
            # Diffusivity drops as cured polyurethane skin forms
            D_loc = D_base * np.exp(-2.5 * alpha_loc)

            dcw = np.zeros(N, dtype=float)
            dcnco = np.zeros(N, dtype=float)

            # Surface node z=0: fixed equilibrium C_w_surf, reacts with NCO
            dcw[0] = 0.0
            dcnco[0] = -2.0 * k_w * cnco[0] * C_w_surf

            # Interior nodes 1..N-2
            for i in range(1, N - 1):
                D_r = 0.5 * (D_loc[i] + D_loc[i + 1])
                D_l = 0.5 * (D_loc[i - 1] + D_loc[i])
                flux_diff = (D_r * (cw[i + 1] - cw[i]) - D_l * (cw[i] - cw[i - 1])) / (dz * dz)
                rxn = k_w * cnco[i] * cw[i]
                dcw[i] = flux_diff - rxn
                dcnco[i] = -2.0 * rxn

            # Core symmetry plane i = N-1: dCw/dz = 0 -> ghost node cw[N] = cw[N-2]
            D_l = 0.5 * (D_loc[N - 2] + D_loc[N - 1])
            flux_core = 2.0 * D_l * (cw[N - 2] - cw[N - 1]) / (dz * dz)
            rxn_core = k_w * cnco[N - 1] * cw[N - 1]
            dcw[N - 1] = flux_core - rxn_core
            dcnco[N - 1] = -2.0 * rxn_core

            return np.concatenate([dcw, dcnco])

        t_eval = np.linspace(0.0, p["duration_s"], p["n_output_points"])
        sol = solve_ivp(
            rhs,
            (0.0, p["duration_s"]),
            y0,
            method="BDF",
            t_eval=t_eval,
            rtol=1e-6,
            atol=1e-8,
        )
        if not sol.success:
            raise RubberlabError("SOLVER_FAILED", f"1K moisture-cure PDE solver failed: {sol.message}")

        cnco_hist = np.clip(sol.y[N:, :], 0.0, C_nco_0)
        alpha_hist = 1.0 - (cnco_hist / C_nco_0)
        surf_alpha = alpha_hist[0, :]
        core_alpha = alpha_hist[-1, :]
        mean_alpha = np.mean(alpha_hist, axis=0)
        gap = float(surf_alpha[-1] - core_alpha[-1])

        return {
            "binder_system_type": "PU_1K_MOISTURE",
            "temperature_C": p["temperature_C"],
            "thickness_mm": p["thickness_mm"],
            "time_s": [float(x) for x in t_eval],
            "z_mm": [float(x * 1e3) for x in z],
            "alpha": [float(x) for x in mean_alpha],
            "surface_alpha_series": [float(x) for x in surf_alpha],
            "core_alpha_series": [float(x) for x in core_alpha],
            "final_alpha_profile": [float(x) for x in alpha_hist[:, -1]],
            "surface_alpha_final": float(surf_alpha[-1]),
            "core_alpha_final": float(core_alpha[-1]),
            "final_alpha": float(mean_alpha[-1]),
            "core_vs_surface_alpha_gap": gap,
            "time_to_85pct_cure_s": _first_crossing_time(t_eval, core_alpha, 0.85),
            "time_to_90pct_cure_s": _first_crossing_time(t_eval, core_alpha, 0.90),
        }

    def run(self, prepared: dict[str, Any]) -> dict[str, Any]:
        if prepared["binder_system_type"] == "PU_1K_MOISTURE":
            out = self._run_1k(prepared)
        else:
            out = self._run_2k(prepared)

        out["co2_hazard"] = compute_co2_blister_hazard(
            granule_mass_kg=prepared["granule_mass_kg"],
            moisture_pct=prepared["moisture_pct"],
            binder_mass_kg=prepared["binder_mass_kg"],
            binder_density_kg_m3=prepared["binder_density_kg_m3"],
            nco_pct=prepared["nco_pct"],
            temperature_C=prepared["temperature_C"],
            mould_pressure_pa=prepared["mould_pressure_pa"],
        )
        return out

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
        warnings: list[dict[str, Any]] = [
            {
                "code": "GHS_ISOCYANATE_SENSITIZER",
                "severity": "HIGH",
                "message_en": "Reactive PU binder contains diisocyanates (MDI/HDI/IPDI): respiratory/skin sensitizer (GHS H334, H317, H330). Verify supplier SDS.",
                "message_bg": "Реактивната PU смола съдържа диизоцианати (MDI/HDI/IPDI): респираторен/кожен сенсибилизатор (GHS H334, H317, H330). Проверете SDS.",
            }
        ]
        if not prepared["has_sds"]:
            warnings.append(
                {
                    "code": "MISSING_SDS_WARNING",
                    "severity": "HIGH",
                    "message_en": "No linked supplier Safety Data Sheet (SDS) declared for reactive PU binder.",
                    "message_bg": "Няма прикачен информационен лист за безопасност (SDS) за реактивната PU смола.",
                }
            )
        co2_risk = raw_output["co2_hazard"]["risk_level"]
        if co2_risk == "CRITICAL_BLISTER_RISK":
            warnings.append(
                {
                    "code": "CRITICAL_BLISTER_RISK",
                    "severity": "CRITICAL",
                    "message_en": f"High moisture ({prepared['moisture_pct']}% H2O) yields CO2 gas expansion ratio {raw_output['co2_hazard']['gamma_co2']:.2f}: critical foaming/blister risk.",
                    "message_bg": f"Високата влага ({prepared['moisture_pct']}% H2O) генерира CO2 разширение {raw_output['co2_hazard']['gamma_co2']:.2f}: критичен риск от мехури.",
                }
            )
        elif co2_risk == "ELEVATED":
            warnings.append(
                {
                    "code": "ELEVATED_MOISTURE_CO2_RISK",
                    "severity": "MEDIUM",
                    "message_en": f"Elevated moisture ({prepared['moisture_pct']}% H2O): verify granule drying before dosing.",
                    "message_bg": f"Повишена влага ({prepared['moisture_pct']}% H2O): проверете изсушаването на гранулата.",
                }
            )
        if raw_output.get("core_vs_surface_alpha_gap", 0.0) > 0.15:
            warnings.append(
                {
                    "code": "CORE_UNDERCURE_LAG",
                    "severity": "MEDIUM",
                    "message_en": "1K moisture-cure surface skin-over exceeds core conversion by >15%; verify demould timing.",
                    "message_bg": "Повърхностната кора при 1K PU изпреварва втвърдяването в ядрото с >15%; проверете времето за демонтаж.",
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
            uncertainty={"solver_rtol": 1e-9 if prepared["binder_system_type"] == "PU_2K_NCO_OH" else 1e-6},
            warnings=warnings,
            citation_dois=list(self.citation_dois),
        )

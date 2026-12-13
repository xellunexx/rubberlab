"""Engine 2 — PSD Surface-Area & Binder Coating / Wetting Model (Spec 7.4).

Scientific Grounding:
- Schmelzle & Nirschl (2018, Granular Matter, 10.1007/s10035-018-0792-3)
- Jiang et al. (2021, Constr. Build. Mater., 10.1016/j.conbuildmat.2021.125169)
- Fazli & Rodrigue (2020, J. Compos. Sci., 10.3390/jcs4030103)
"""

from __future__ import annotations

import math
from typing import Any

from rubberlab.domain.errors import RubberlabError
from rubberlab.engines.base import (
    SimulationAdapter,
    build_result_envelope,
    check_catalyst_guardrail,
    parse_positive_float,
    require_operating_mode,
    resolve_epistemic_and_calibration,
)

COATING_DISCLAIMER = (
    "Mean mass-balance film estimate; does NOT prove uniform physical coverage."
)


def _compute_sauter_d32_m(fraction: dict[str, Any], mode: str) -> tuple[float, bool]:
    """Return (d32_in_meters, used_illustrative_default)."""
    bins = fraction.get("sieve_bins")
    if isinstance(bins, list) and bins:
        w_sum = 0.0
        inv_d_sum = 0.0
        for b in bins:
            d_mm = parse_positive_float(b.get("d_mm"), "sieve_bins[].d_mm")
            w = parse_positive_float(b.get("weight_fraction"), "sieve_bins[].weight_fraction")
            w_sum += w
            inv_d_sum += w / (d_mm * 1e-3)
        if w_sum <= 0.0:
            raise RubberlabError("INVALID_ARGUMENTS", "Sum of sieve_bins weight_fraction must be > 0")
        # Normalize weights in case they sum to 100 or slightly off 1.0
        d32_m = w_sum / inv_d_sum
        return d32_m, False

    d50_raw = fraction.get("d50_mm")
    d10_raw = fraction.get("d10_mm")
    d90_raw = fraction.get("d90_mm")
    if d50_raw is not None and d50_raw != "":
        d50 = parse_positive_float(d50_raw, "d50_mm")
        if d10_raw is not None and d90_raw is not None:
            d10 = parse_positive_float(d10_raw, "d10_mm")
            d90 = parse_positive_float(d90_raw, "d90_mm")
            if d10 > d50 or d50 > d90:
                raise RubberlabError("INVALID_ARGUMENTS", "Require d10_mm <= d50_mm <= d90_mm")
            if abs(d90 - d10) < 1e-12:
                return d50 * 1e-3, False
            # Log-normal geometric standard deviation: ln(d90/d10) = 2 * 1.2815515655 * sigma_ln
            sigma_ln = math.log(d90 / d10) / (2.0 * 1.2815515655)
            # For log-normal mass distribution, d32 = d50 * exp(-0.5 * sigma_ln^2)
            d32_mm = d50 * math.exp(-0.5 * sigma_ln * sigma_ln)
            return d32_mm * 1e-3, False
        return d50 * 1e-3, False

    if mode == "ENGINEERING":
        raise RubberlabError(
            "INPUT_INCOMPLETE",
            "Missing required PSD (sieve_bins or d10_mm/d50_mm/d90_mm) for ENGINEERING coating calculation.",
        )
    # Exploration illustrative default: 2.0 mm crumb
    return 2.0e-3, True


class CoatingWettingAdapter(SimulationAdapter):
    engine_name = "coating"
    job_type = "COATING_WETTING"
    model_id = "coating-wetting-v1.0.0"
    model_name = "PSD Surface-Area & Binder Coating / Wetting Model (Levels 0/1/2)"
    version = "1.0.0"
    mathematical_scope = (
        "Level 0: visual mass-ratio coloring; Level 1: Sauter mean diameter d32, "
        "specific surface area S_m = 6/(psi * rho * d32), mean film thickness h_mean with "
        "first-order uncertainty propagation; Level 2: Capillary number Ca, spreading parameter S, "
        "uncoated-area risk index, and pendular-to-funicular agglomeration warning."
    )
    citation_dois = (
        "10.1007/s10035-018-0792-3",
        "10.1016/j.conbuildmat.2021.125169",
        "10.3390/jcs4030103",
    )

    def validate_inputs(self, payload: dict[str, Any], operating_mode: str) -> None:
        check_catalyst_guardrail(payload)
        mode = require_operating_mode(operating_mode)
        level = int(payload.get("fidelity_level", 1))
        if level not in (0, 1, 2):
            raise RubberlabError("INVALID_ARGUMENTS", f"fidelity_level must be 0, 1, or 2, got {level}")

        fractions = payload.get("rubber_fractions")
        if not isinstance(fractions, list) or not fractions:
            raise RubberlabError("INPUT_INCOMPLETE", "rubber_fractions must be a non-empty list")

        parse_positive_float(payload.get("binder_mass_kg"), "binder_mass_kg")
        if mode == "ENGINEERING" and level >= 1:
            parse_positive_float(payload.get("binder_density_kg_m3"), "binder_density_kg_m3")

        for idx, frac in enumerate(fractions):
            if not isinstance(frac, dict):
                raise RubberlabError("INVALID_ARGUMENTS", f"rubber_fractions[{idx}] must be an object")
            parse_positive_float(frac.get("mass_kg"), f"rubber_fractions[{idx}].mass_kg")
            if level >= 1 and mode == "ENGINEERING":
                parse_positive_float(
                    frac.get("true_density_kg_m3"),
                    f"rubber_fractions[{idx}].true_density_kg_m3",
                )
                _compute_sauter_d32_m(frac, mode)
                psi = frac.get("sphericity")
                if psi is not None:
                    psi_val = parse_positive_float(psi, f"rubber_fractions[{idx}].sphericity")
                    if psi_val > 1.0:
                        raise RubberlabError("INVALID_ARGUMENTS", "sphericity must be in (0, 1]")

        if level == 2 and mode == "ENGINEERING":
            visc = payload.get("viscosity_pa_s")
            if visc is None:
                visc = payload.get("viscosity_mpa_s")
            parse_positive_float(visc, "viscosity_pa_s or viscosity_mpa_s")
            parse_positive_float(payload.get("surface_tension_n_m"), "surface_tension_n_m")
            parse_positive_float(payload.get("contact_angle_deg"), "contact_angle_deg", allow_zero=True)
            parse_positive_float(payload.get("shear_rate_s1"), "shear_rate_s1")

    def prepare(self, payload: dict[str, Any], operating_mode: str) -> dict[str, Any]:
        mode = require_operating_mode(operating_mode)
        self.validate_inputs(payload, mode)
        level = int(payload.get("fidelity_level", 1))
        used_defaults = level == 0

        binder_mass_kg = parse_positive_float(payload["binder_mass_kg"], "binder_mass_kg")
        raw_b_rho = payload.get("binder_density_kg_m3")
        if raw_b_rho is None or raw_b_rho == "":
            binder_rho = 1100.0
            used_defaults = True
        else:
            binder_rho = parse_positive_float(raw_b_rho, "binder_density_kg_m3")

        prep_fractions: list[dict[str, Any]] = []
        for idx, frac in enumerate(payload["rubber_fractions"]):
            family = str(frac.get("family", "EPDM")).strip().upper()
            mass_kg = parse_positive_float(frac["mass_kg"], f"rubber_fractions[{idx}].mass_kg")
            raw_rho = frac.get("true_density_kg_m3")
            if raw_rho is None or raw_rho == "":
                rho_t = 1200.0
                used_defaults = True
            else:
                rho_t = parse_positive_float(raw_rho, f"rubber_fractions[{idx}].true_density_kg_m3")

            raw_psi = frac.get("sphericity")
            if raw_psi is None or raw_psi == "":
                psi = 0.82
                if level >= 1 and mode == "EXPLORATION":
                    used_defaults = True
            else:
                psi = parse_positive_float(raw_psi, f"rubber_fractions[{idx}].sphericity")
                if psi > 1.0:
                    raise RubberlabError("INVALID_ARGUMENTS", "sphericity must be in (0, 1]")

            if level >= 1:
                d32_m, d_default = _compute_sauter_d32_m(frac, mode)
                if d_default:
                    used_defaults = True
            else:
                d32_m = 2.0e-3

            prep_fractions.append(
                {
                    "family": family,
                    "mass_kg": mass_kg,
                    "true_density_kg_m3": rho_t,
                    "sphericity": psi,
                    "d32_m": d32_m,
                    "recycled_inspected": bool(frac.get("recycled_inspected", False)),
                }
            )

        level2_params: dict[str, float] | None = None
        if level == 2:
            if payload.get("viscosity_pa_s") is not None:
                visc_pa_s = parse_positive_float(payload["viscosity_pa_s"], "viscosity_pa_s")
            elif payload.get("viscosity_mpa_s") is not None:
                visc_pa_s = parse_positive_float(payload["viscosity_mpa_s"], "viscosity_mpa_s") * 1e-3
            else:
                visc_pa_s = 1.5
                used_defaults = True

            if payload.get("surface_tension_n_m") is not None:
                gamma_lv = parse_positive_float(payload["surface_tension_n_m"], "surface_tension_n_m")
            else:
                gamma_lv = 0.038
                used_defaults = True

            if payload.get("contact_angle_deg") is not None:
                theta_deg = parse_positive_float(payload["contact_angle_deg"], "contact_angle_deg", allow_zero=True)
            else:
                theta_deg = 45.0
                used_defaults = True

            if payload.get("shear_rate_s1") is not None:
                shear_rate = parse_positive_float(payload["shear_rate_s1"], "shear_rate_s1")
            else:
                shear_rate = 20.0
                used_defaults = True

            level2_params = {
                "viscosity_pa_s": visc_pa_s,
                "surface_tension_n_m": gamma_lv,
                "contact_angle_deg": theta_deg,
                "shear_rate_s1": shear_rate,
            }

        return {
            "operating_mode": mode,
            "fidelity_level": level,
            "used_illustrative_defaults": used_defaults,
            "binder_mass_kg": binder_mass_kg,
            "binder_density_kg_m3": binder_rho,
            "rubber_fractions": prep_fractions,
            "level2_params": level2_params,
            "sphericity_rel_err": float(payload.get("sphericity_rel_err", 0.10)),
            "d32_rel_err": float(payload.get("d32_rel_err", 0.05)),
            "oil_absorption_rel_err": float(payload.get("oil_absorption_rel_err", 0.04)),
        }

    def run(self, prepared: dict[str, Any]) -> dict[str, Any]:
        level = prepared["fidelity_level"]
        fractions = prepared["rubber_fractions"]
        total_rubber_mass = sum(f["mass_kg"] for f in fractions)
        mass_ratios = {f["family"]: f["mass_kg"] / total_rubber_mass for f in fractions}

        if level == 0:
            return {
                "fidelity_level": 0,
                "mass_ratios": mass_ratios,
                "disclaimer": "Level 0 visual mass-ratio coloring only; no physical film coverage claim.",
            }

        binder_vol_m3 = prepared["binder_mass_kg"] / prepared["binder_density_kg_m3"]
        total_surface_area_m2 = 0.0
        fraction_details: list[dict[str, Any]] = []
        weighted_inv_d32 = 0.0

        for f in fractions:
            sm_m2_kg = 6.0 / (f["sphericity"] * f["true_density_kg_m3"] * f["d32_m"])
            area_m2 = f["mass_kg"] * sm_m2_kg
            total_surface_area_m2 += area_m2
            weighted_inv_d32 += (f["mass_kg"] / total_rubber_mass) / f["d32_m"]
            fraction_details.append(
                {
                    "family": f["family"],
                    "mass_kg": f["mass_kg"],
                    "d32_mm": f["d32_m"] * 1e3,
                    "specific_surface_area_m2_kg": sm_m2_kg,
                    "surface_area_m2": area_m2,
                }
            )

        effective_d32_m = 1.0 / weighted_inv_d32
        h_mean_m = binder_vol_m3 / total_surface_area_m2
        h_mean_um = h_mean_m * 1e6

        # First-order relative uncertainty propagation:
        # h_mean ~ psi * d32 / (1 + oil_absorption) -> rel_sigma = sqrt(e_psi^2 + e_d32^2 + e_oil^2)
        rel_sigma = math.sqrt(
            prepared["sphericity_rel_err"] ** 2
            + prepared["d32_rel_err"] ** 2
            + prepared["oil_absorption_rel_err"] ** 2
        )
        h_sigma_um = h_mean_um * rel_sigma

        result: dict[str, Any] = {
            "fidelity_level": level,
            "binder_volume_m3": binder_vol_m3,
            "total_rubber_mass_kg": total_rubber_mass,
            "effective_d32_mm": effective_d32_m * 1e3,
            "total_surface_area_m2": total_surface_area_m2,
            "mean_specific_surface_area_m2_kg": total_surface_area_m2 / total_rubber_mass,
            "h_mean_m": h_mean_m,
            "h_mean_um": h_mean_um,
            "h_mean_sigma_um": h_sigma_um,
            "film_to_diameter_ratio": h_mean_m / effective_d32_m,
            "fractions": fraction_details,
            "disclaimer": COATING_DISCLAIMER,
        }

        if level == 2 and prepared["level2_params"] is not None:
            l2 = prepared["level2_params"]
            mu = l2["viscosity_pa_s"]
            gamma_lv = l2["surface_tension_n_m"]
            theta_rad = math.radians(l2["contact_angle_deg"])
            shear = l2["shear_rate_s1"]

            ca = mu * shear * (effective_d32_m / 2.0) / gamma_lv
            spreading = gamma_lv * (math.cos(theta_rad) - 1.0)
            # Heuristic uncoated-area risk index in [0, 1]: increases with high Ca, high contact angle, and thin film
            wetting_penalty = max(0.0, 1.0 - math.cos(theta_rad))
            thin_film_penalty = math.exp(-h_mean_um / 25.0)
            ca_penalty = ca / (1.0 + ca)
            uncoated_risk = min(1.0, 0.45 * thin_film_penalty + 0.35 * wetting_penalty + 0.20 * ca_penalty)

            result.update(
                {
                    "capillary_number": ca,
                    "spreading_parameter_n_m": spreading,
                    "uncoated_area_risk_index": uncoated_risk,
                    "agglomeration_regime": (
                        "FUNICULAR_AGGLOMERATION_RISK"
                        if (h_mean_m / effective_d32_m) > 0.05
                        else "PENDULAR_COATING"
                    ),
                }
            )

        return result

    def collect_results(
        self,
        raw_output: dict[str, Any],
        prepared: dict[str, Any],
        snapshot_hash: str,
    ) -> dict[str, Any]:
        level = prepared["fidelity_level"]
        eng_tag = "ILLUSTRATIVE" if level == 0 else ("SIMULATED" if level == 2 else "CALCULATED")
        epistemic, cal_status = resolve_epistemic_and_calibration(
            prepared["operating_mode"],
            engineering_epistemic_tag=eng_tag,
            engineering_calibration_status="VERIFIED_NUMERICALLY",
            used_illustrative_defaults=prepared["used_illustrative_defaults"],
        )
        warnings: list[dict[str, Any]] = [
            {
                "code": "MEAN_FILM_DISCLAIMER",
                "severity": "INFO",
                "message_en": COATING_DISCLAIMER,
                "message_bg": "Средна оценка на филма по масов баланс; НЕ доказва равномерно физическо покритие.",
            }
        ]
        for f in prepared["rubber_fractions"]:
            if f["family"] == "RECYCLED_RUBBER" and not f["recycled_inspected"]:
                warnings.append(
                    {
                        "code": "RECYCLED_SURFACE_ABSORPTION_UNCHARACTERIZED",
                        "severity": "MEDIUM",
                        "message_en": "Recycled rubber textile/oil content is uncharacterized; binder absorption may reduce effective film thickness.",
                        "message_bg": "Рециклираният каучук няма измерен контрол за текстил/масла; възможна е абсорбция на смола.",
                    }
                )
                break
        if raw_output.get("agglomeration_regime") == "FUNICULAR_AGGLOMERATION_RISK":
            warnings.append(
                {
                    "code": "BINDER_AGGLOMERATION_RISK",
                    "severity": "MEDIUM",
                    "message_en": "h_mean / d32 exceeds pendular-to-funicular transition; binder-rich clumping risk.",
                    "message_bg": "Отношението h_mean / d32 надвишава прехода към фуникулярен режим; риск от слепване.",
                }
            )

        uncertainty = {
            "h_mean_sigma_um": raw_output.get("h_mean_sigma_um", 0.0),
            "sphericity_rel_err": prepared["sphericity_rel_err"],
            "d32_rel_err": prepared["d32_rel_err"],
            "oil_absorption_rel_err": prepared["oil_absorption_rel_err"],
        }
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
            uncertainty=uncertainty,
            warnings=warnings,
            citation_dois=list(self.citation_dois),
        )

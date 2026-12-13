"""Engine 5A — Reduced-Order Granular Mixing Dispersion, Shear Heating & Segregation Risk.

Scientific Grounding (Spec 6.2C, 7.1, 7.3):
- Hassanpour et al. (2010, Powder Technol., 10.1016/j.powtec.2010.07.025)
- Laurent & Cleary (2012, Powder Technol., 10.1016/j.powtec.2012.05.013)
- Marigo & Stitt (2015, KONA, 10.14356/kona.2015016)
- Yaraghi et al. (2018, Adv. Powder Technol., 10.1016/j.apt.2018.07.019)
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np

from rubberlab.domain.errors import RubberlabError
from rubberlab.engines.base import (
    SimulationAdapter,
    build_result_envelope,
    check_catalyst_guardrail,
    parse_positive_float,
    require_operating_mode,
)

_MIXER_RATE_FACTOR: dict[str, float] = {
    "MIXER_PADDLE": 1.0,
    "MIXER_RIBBON": 0.85,
    "MIXER_INTENSIVE": 1.65,
    "MIXER_PLANETARY": 1.35,
}
_MIXER_SHEAR_HEAT_FACTOR: dict[str, float] = {
    "MIXER_PADDLE": 0.25,
    "MIXER_RIBBON": 0.20,
    "MIXER_INTENSIVE": 1.35,
    "MIXER_PLANETARY": 0.65,
}


class GranularMixingAdapter(SimulationAdapter):
    engine_name = "mixing"
    job_type = "GRANULAR_MIXING"
    model_id = "granular-mixing-rom-v1.0.0"
    model_name = "Reduced-Order Lacey Mixing Index, Shear Heating & Segregation Risk"
    version = "1.0.0"
    mathematical_scope = (
        "Reduced-order Lacey mixing index M(t) = 1 - exp(-k_mix(RPM, f_fill, type) * t), "
        "shear heating delta_T_shear (HIGH_SHEAR_POTLIFE_RISK for intensive mixers), and "
        "particle size segregation risk when D50 ratio exceeds 2.0x. Always ILLUSTRATIVE until calibrated."
    )
    citation_dois = (
        "10.1016/j.powtec.2010.07.025",
        "10.1016/j.powtec.2012.05.013",
        "10.14356/kona.2015016",
        "10.1016/j.apt.2018.07.019",
    )

    def validate_inputs(self, payload: dict[str, Any], operating_mode: str) -> None:
        check_catalyst_guardrail(payload)
        require_operating_mode(operating_mode)
        mixer_class = str(payload.get("mixer_class", "MIXER_PADDLE")).strip().upper()
        if mixer_class not in _MIXER_RATE_FACTOR:
            raise RubberlabError(
                "INVALID_ARGUMENTS",
                f"mixer_class must be one of {sorted(_MIXER_RATE_FACTOR)}, got {mixer_class!r}",
            )

    def prepare(self, payload: dict[str, Any], operating_mode: str) -> dict[str, Any]:
        mode = require_operating_mode(operating_mode)
        self.validate_inputs(payload, mode)
        mixer_class = str(payload.get("mixer_class", "MIXER_PADDLE")).strip().upper()

        rpm = parse_positive_float(payload.get("rpm", 45.0), "rpm")
        duration_s = parse_positive_float(payload.get("duration_s", 180.0), "duration_s")
        fill_fraction = parse_positive_float(payload.get("fill_fraction", 0.60), "fill_fraction")
        if fill_fraction > 1.0:
            raise RubberlabError("INVALID_ARGUMENTS", "fill_fraction must be in (0, 1]")
        batch_mass_kg = parse_positive_float(payload.get("batch_mass_kg", 100.0), "batch_mass_kg")
        initial_temp_C = parse_positive_float(payload.get("initial_temp_C", 25.0), "initial_temp_C")
        n_points = max(11, min(int(payload.get("n_output_points", 41)), 201))

        d50_values: list[float] = []
        for frac in payload.get("rubber_fractions") or []:
            if isinstance(frac, dict) and frac.get("d50_mm") is not None:
                d50_values.append(parse_positive_float(frac["d50_mm"], "rubber_fractions[].d50_mm"))

        return {
            "operating_mode": mode,
            "mixer_class": mixer_class,
            "rpm": rpm,
            "duration_s": duration_s,
            "fill_fraction": fill_fraction,
            "batch_mass_kg": batch_mass_kg,
            "initial_temp_C": initial_temp_C,
            "n_output_points": n_points,
            "d50_values": d50_values,
        }

    def run(self, p: dict[str, Any]) -> dict[str, Any]:
        rate_factor = _MIXER_RATE_FACTOR[p["mixer_class"]]
        shear_factor = _MIXER_SHEAR_HEAT_FACTOR[p["mixer_class"]]

        # Fill-fraction efficiency peaks around 0.55..0.65 and drops near overfill
        fill_eff = max(0.35, 1.0 - 1.4 * abs(p["fill_fraction"] - 0.60))
        k_mix = 0.00035 * rate_factor * p["rpm"] * fill_eff  # 1/s

        t_eval = np.linspace(0.0, p["duration_s"], p["n_output_points"])
        lacey = 1.0 - np.exp(-k_mix * t_eval)

        # Reduced-order shear heating: scales with shear_factor * (RPM/60)^1.4 * duration_s / cp
        cp_mix = 1800.0
        specific_power_w_kg = 120.0 * shear_factor * ((p["rpm"] / 60.0) ** 1.4) * (0.5 + p["fill_fraction"])
        delta_T_shear = (specific_power_w_kg * p["duration_s"]) / cp_mix
        final_mix_temp_C = p["initial_temp_C"] + delta_T_shear

        d50_vals = p["d50_values"]
        d50_ratio = (max(d50_vals) / min(d50_vals)) if len(d50_vals) >= 2 else 1.0
        segregation_risk = d50_ratio > 2.0
        high_shear_risk = p["mixer_class"] == "MIXER_INTENSIVE" or delta_T_shear >= 10.0

        return {
            "mixer_class": p["mixer_class"],
            "rpm": p["rpm"],
            "fill_fraction": p["fill_fraction"],
            "k_mix_s1": k_mix,
            "time_s": [float(x) for x in t_eval],
            "lacey_index": [float(x) for x in lacey],
            "lacey_index_final": float(lacey[-1]),
            "initial_temp_C": p["initial_temp_C"],
            "delta_T_shear_C": delta_T_shear,
            "final_mix_temp_C": final_mix_temp_C,
            "d50_size_ratio": d50_ratio,
            "segregation_risk": segregation_risk,
            "high_shear_potlife_risk": high_shear_risk,
        }

    def collect_results(
        self,
        raw_output: dict[str, Any],
        prepared: dict[str, Any],
        snapshot_hash: str,
    ) -> dict[str, Any]:
        # Reduced-order mixing index is ALWAYS ILLUSTRATIVE / UNCALIBRATED until calibrated
        warnings: list[dict[str, Any]] = []
        if raw_output["high_shear_potlife_risk"]:
            warnings.append(
                {
                    "code": "HIGH_SHEAR_POTLIFE_RISK",
                    "severity": "HIGH",
                    "message_en": (
                        f"High-shear mixing ({prepared['mixer_class']}) raises batch temperature by "
                        f"+{raw_output['delta_T_shear_C']:.1f} C, accelerating PU reaction and shortening pot-life (Spec 6.2C)."
                    ),
                    "message_bg": (
                        f"Интензивното смесване ({prepared['mixer_class']}) загрява сместа с "
                        f"+{raw_output['delta_T_shear_C']:.1f} °C и съкращава работното време (pot-life)."
                    ),
                }
            )
        if raw_output["segregation_risk"]:
            warnings.append(
                {
                    "code": "SEGREGATION_RISK",
                    "severity": "MEDIUM",
                    "message_en": (
                        f"Rubber granule D50 size ratio ({raw_output['d50_size_ratio']:.2f}x) exceeds 2.0x; "
                        "fine/coarse percolation and segregation risk during discharge."
                    ),
                    "message_bg": (
                        f"Отношението на размерите D50 ({raw_output['d50_size_ratio']:.2f}x) надвишава 2.0x; "
                        "риск от сегрегация на фракциите."
                    ),
                }
            )

        return build_result_envelope(
            input_snapshot_hash=snapshot_hash,
            engine_name=self.engine_name,
            model_id=self.model_id,
            model_name=self.model_name,
            model_version=self.version,
            operating_mode=prepared["operating_mode"],
            epistemic_tag="ILLUSTRATIVE",
            calibration_status="UNCALIBRATED",
            outputs=raw_output,
            uncertainty={"note": "Reduced-order model uncalibrated against plant torque/sampling"},
            warnings=warnings,
            citation_dois=list(self.citation_dois),
        )

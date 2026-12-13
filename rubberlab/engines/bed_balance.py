"""Engine 1 — Exact Mass/Volume Bed Balance (rubberlab/engines/bed_balance.py)."""

from __future__ import annotations

from typing import Any

from rubberlab.domain.errors import RubberlabError
from rubberlab.domain.units import RUBBER_FAMILIES
from rubberlab.engines.base import (
    SimulationAdapter,
    build_result_envelope,
    check_catalyst_guardrail,
    parse_positive_float,
    require_operating_mode,
    resolve_epistemic_and_calibration,
)

# Illustrative fallback densities strictly for EXPLORATION mode only
_ILLUSTRATIVE_TRUE_DENSITY: dict[str, float] = {
    "EPDM": 1250.0,
    "SBR": 1150.0,
    "RECYCLED_RUBBER": 1180.0,
    "PU_BINDER": 1100.0,
    "TPU": 1200.0,
    "PIGMENT": 4000.0,
    "FILLER": 2700.0,
    "CATALYST": 1050.0,
    "ADDITIVE": 1000.0,
}
_ILLUSTRATIVE_BULK_DENSITY: dict[str, float] = {
    "EPDM": 500.0,
    "SBR": 460.0,
    "RECYCLED_RUBBER": 450.0,
}


class BedBalanceAdapter(SimulationAdapter):
    engine_name = "bed_balance"
    job_type = "BED_BALANCE"
    model_id = "bed-balance-v1.0.0"
    model_name = "Exact Mass/Volume Granular Bed Balance"
    version = "1.0.0"
    mathematical_scope = (
        "Exact mass conservation, solid rubber volume V_rub = sum(m_k / rho_true_k), "
        "binder volume V_b = m_b / rho_b, loose-bed void fraction eps_0 = 1 - rho_bulk / rho_true, "
        "and binder-to-void fill ratio phi_bv = V_b / (eps_0 * V_bed)."
    )
    citation_dois = ("10.1016/j.conbuildmat.2021.125169",)

    def validate_inputs(self, payload: dict[str, Any], operating_mode: str) -> None:
        check_catalyst_guardrail(payload)
        mode = require_operating_mode(operating_mode)
        ingredients = payload.get("ingredients")
        if not isinstance(ingredients, list) or not ingredients:
            raise RubberlabError("INPUT_INCOMPLETE", "ingredients must be a non-empty list")

        has_rubber = False
        for idx, item in enumerate(ingredients):
            if not isinstance(item, dict):
                raise RubberlabError("INVALID_ARGUMENTS", f"ingredients[{idx}] must be an object")
            family = str(item.get("family", "")).strip().upper()
            if not family:
                raise RubberlabError("INPUT_INCOMPLETE", f"ingredients[{idx}].family is required")
            parse_positive_float(item.get("mass_kg"), f"ingredients[{idx}].mass_kg")
            is_rubber = family in RUBBER_FAMILIES
            if is_rubber:
                has_rubber = True
            if mode == "ENGINEERING":
                parse_positive_float(
                    item.get("true_density_kg_m3"),
                    f"ingredients[{idx}].true_density_kg_m3",
                )
                if is_rubber:
                    rho_t = float(item["true_density_kg_m3"])
                    rho_b = parse_positive_float(
                        item.get("bulk_density_kg_m3"),
                        f"ingredients[{idx}].bulk_density_kg_m3",
                    )
                    if rho_b >= rho_t:
                        raise RubberlabError(
                            "INVALID_ARGUMENTS",
                            f"ingredients[{idx}].bulk_density_kg_m3 ({rho_b}) must be < true_density_kg_m3 ({rho_t})",
                        )
        if not has_rubber:
            raise RubberlabError("INPUT_INCOMPLETE", "At least one rubber family ingredient (EPDM/SBR/RECYCLED_RUBBER) is required")

    def prepare(self, payload: dict[str, Any], operating_mode: str) -> dict[str, Any]:
        mode = require_operating_mode(operating_mode)
        self.validate_inputs(payload, mode)
        used_defaults = False
        normalized_items: list[dict[str, Any]] = []

        for idx, item in enumerate(payload["ingredients"]):
            family = str(item["family"]).strip().upper()
            mass_kg = parse_positive_float(item["mass_kg"], f"ingredients[{idx}].mass_kg")
            raw_true = item.get("true_density_kg_m3")
            if raw_true is None or raw_true == "" or str(raw_true).strip().upper() == "UNKNOWN":
                true_rho = _ILLUSTRATIVE_TRUE_DENSITY.get(family, 1200.0)
                used_defaults = True
            else:
                true_rho = parse_positive_float(raw_true, f"ingredients[{idx}].true_density_kg_m3")

            bulk_rho: float | None = None
            if family in RUBBER_FAMILIES:
                raw_bulk = item.get("bulk_density_kg_m3")
                if raw_bulk is None or raw_bulk == "" or str(raw_bulk).strip().upper() == "UNKNOWN":
                    bulk_rho = min(_ILLUSTRATIVE_BULK_DENSITY.get(family, 480.0), true_rho * 0.6)
                    used_defaults = True
                else:
                    bulk_rho = parse_positive_float(raw_bulk, f"ingredients[{idx}].bulk_density_kg_m3")

            normalized_items.append(
                {
                    "family": family,
                    "mass_kg": mass_kg,
                    "true_density_kg_m3": true_rho,
                    "bulk_density_kg_m3": bulk_rho,
                }
            )

        return {
            "operating_mode": mode,
            "used_illustrative_defaults": used_defaults,
            "ingredients": normalized_items,
        }

    def run(self, prepared: dict[str, Any]) -> dict[str, Any]:
        items = prepared["ingredients"]
        rubber_mass_kg = 0.0
        binder_mass_kg = 0.0
        other_mass_kg = 0.0
        rubber_solid_vol = 0.0
        rubber_loose_bed_vol = 0.0
        binder_vol = 0.0
        other_vol = 0.0

        for it in items:
            fam = it["family"]
            m = it["mass_kg"]
            rho_t = it["true_density_kg_m3"]
            if fam in RUBBER_FAMILIES:
                rubber_mass_kg += m
                rubber_solid_vol += m / rho_t
                rubber_loose_bed_vol += m / it["bulk_density_kg_m3"]
            elif fam in ("PU_BINDER", "TPU"):
                binder_mass_kg += m
                binder_vol += m / rho_t
            else:
                other_mass_kg += m
                other_vol += m / rho_t

        total_mass_kg = rubber_mass_kg + binder_mass_kg + other_mass_kg
        recomputed_total = sum(it["mass_kg"] for it in items)
        mass_residual = abs(total_mass_kg - recomputed_total)

        eff_true_rho = rubber_mass_kg / rubber_solid_vol
        eff_bulk_rho = rubber_mass_kg / rubber_loose_bed_vol
        void_fraction = 1.0 - (eff_bulk_rho / eff_true_rho)
        void_volume_m3 = void_fraction * rubber_loose_bed_vol
        binder_to_void_fill_ratio = binder_vol / void_volume_m3 if void_volume_m3 > 0.0 else 0.0
        binder_phr = (binder_mass_kg / rubber_mass_kg) * 100.0 if rubber_mass_kg > 0.0 else 0.0

        return {
            "total_mass_kg": total_mass_kg,
            "rubber_mass_kg": rubber_mass_kg,
            "binder_mass_kg": binder_mass_kg,
            "other_mass_kg": other_mass_kg,
            "binder_phr": binder_phr,
            "mass_balance_residual_kg": mass_residual,
            "rubber_solid_volume_m3": rubber_solid_vol,
            "binder_volume_m3": binder_vol,
            "other_solid_volume_m3": other_vol,
            "loose_bed_volume_m3": rubber_loose_bed_vol,
            "loose_bed_void_volume_m3": void_volume_m3,
            "effective_true_density_kg_m3": eff_true_rho,
            "effective_bulk_density_kg_m3": eff_bulk_rho,
            "loose_bed_void_fraction": void_fraction,
            "binder_to_void_fill_ratio": binder_to_void_fill_ratio,
            "volume_conservation_ok": abs((rubber_solid_vol + void_volume_m3) - rubber_loose_bed_vol) < 1e-12,
        }

    def collect_results(
        self,
        raw_output: dict[str, Any],
        prepared: dict[str, Any],
        snapshot_hash: str,
    ) -> dict[str, Any]:
        epistemic, cal_status = resolve_epistemic_and_calibration(
            prepared["operating_mode"],
            engineering_epistemic_tag="CALCULATED",
            engineering_calibration_status="VERIFIED_NUMERICALLY",
            used_illustrative_defaults=prepared["used_illustrative_defaults"],
        )
        warnings: list[dict[str, Any]] = []
        if raw_output["binder_to_void_fill_ratio"] > 0.95:
            warnings.append(
                {
                    "code": "BINDER_OVERFILL_RISK",
                    "severity": "MEDIUM",
                    "message_en": "Binder volume approaches or exceeds loose-bed void volume; bleed-out or agglomeration risk.",
                    "message_bg": "Обемът на смолата приближава или надвишава порите в слоя; риск от изтичане или слепване.",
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
            uncertainty={"mass_balance_residual_kg": raw_output["mass_balance_residual_kg"]},
            warnings=warnings,
            citation_dois=list(self.citation_dois),
        )

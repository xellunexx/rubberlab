"""Simulation Orchestrator — Spec 7.2 registry, deterministic snapshots & COUPLED_PROCESS_PIPELINE."""

from __future__ import annotations

import os
import uuid
from pathlib import Path
from typing import Any

from rubberlab.domain.errors import RubberlabError
from rubberlab.domain.units import RUBBER_FAMILIES
from rubberlab.engines.base import (
    SCHEMA_VERSION,
    SimulationAdapter,
    build_result_envelope,
    canonical_snapshot_hash,
    check_catalyst_guardrail,
    require_operating_mode,
    resolve_epistemic_and_calibration,
)
from rubberlab.engines.bed_balance import BedBalanceAdapter
from rubberlab.engines.coating import CoatingWettingAdapter
from rubberlab.engines.cure_kinetics import PUCureKineticsAdapter
from rubberlab.engines.deme_adapter import DEMEAdapter
from rubberlab.engines.mixing import GranularMixingAdapter
from rubberlab.engines.thermal_press import ThermalPressAdapter
from rubberlab.store import sqlite_store


class CoupledProcessPipelineAdapter(SimulationAdapter):
    """End-to-end coupled solver chaining Engines 1 -> 2 -> 5 -> 4 -> 3."""

    engine_name = "coupled_process_pipeline"
    job_type = "COUPLED_PROCESS_PIPELINE"
    model_id = "coupled-process-pipeline-v1.0.0"
    model_name = "Coupled Granular Bed -> Coating -> Mixing -> 1D Thermal/Press -> PU Cure Pipeline"
    version = "1.0.0"
    mathematical_scope = (
        "Sequential multi-engine digital-twin pipeline coupling Bed Balance, PSD Coating/Wetting, "
        "Reduced-Order Mixing, 1D Heated-Platen Thermal Conduction & Press Compaction, and "
        "1K/2K PU Cure Kinetics + CO2 Blister Hazard."
    )
    citation_dois = (
        "10.1007/s10035-018-0792-3",
        "10.1016/j.tca.2022.179243",
        "10.1002/app.1977.070210803",
        "10.1002/aic.690220208",
        "10.1016/j.powtec.2010.07.025",
    )

    def __init__(self) -> None:
        super().__init__()
        self._bed = BedBalanceAdapter()
        self._coating = CoatingWettingAdapter()
        self._mixing = GranularMixingAdapter()
        self._thermal = ThermalPressAdapter()
        self._cure = PUCureKineticsAdapter()

    def _split_payloads(self, payload: dict[str, Any]) -> dict[str, dict[str, Any]]:
        ingredients = payload.get("ingredients") or [
            {"family": "EPDM", "mass_kg": 100.0, "true_density_kg_m3": 1250.0, "bulk_density_kg_m3": 500.0, "d50_mm": 2.0},
            {"family": "PU_BINDER", "mass_kg": 12.0, "true_density_kg_m3": 1100.0},
        ]
        rubber_fracs = [
            it for it in ingredients if str(it.get("family", "")).strip().upper() in RUBBER_FAMILIES
        ]
        binder_items = [
            it for it in ingredients if str(it.get("family", "")).strip().upper() in ("PU_BINDER", "TPU")
        ]
        binder_mass = sum(float(it.get("mass_kg", 0.0)) for it in binder_items) or float(payload.get("binder_mass_kg", 12.0))
        binder_rho = (
            float(binder_items[0].get("true_density_kg_m3", 1100.0))
            if binder_items and binder_items[0].get("true_density_kg_m3") is not None
            else float(payload.get("binder_density_kg_m3", 1100.0))
        )
        granule_mass = sum(float(it.get("mass_kg", 0.0)) for it in rubber_fracs) or 100.0
        families = [str(it.get("family", "")).strip().upper() for it in ingredients]

        bed_p = {"ingredients": ingredients}
        coating_p = {
            "fidelity_level": int(payload.get("fidelity_level", 1)),
            "rubber_fractions": rubber_fracs,
            "binder_mass_kg": binder_mass,
            "binder_density_kg_m3": binder_rho,
            "viscosity_mpa_s": payload.get("viscosity_mpa_s"),
            "surface_tension_n_m": payload.get("surface_tension_n_m"),
            "contact_angle_deg": payload.get("contact_angle_deg"),
            "shear_rate_s1": payload.get("shear_rate_s1"),
        }
        mixing_p = {
            "mixer_class": payload.get("mixer_class", "MIXER_PADDLE"),
            "rpm": payload.get("rpm", 45.0),
            "duration_s": payload.get("mixing_duration_s", 180.0),
            "fill_fraction": payload.get("fill_fraction", 0.60),
            "batch_mass_kg": granule_mass + binder_mass,
            "initial_temp_C": payload.get("initial_mix_temp_C", 25.0),
            "rubber_fractions": rubber_fracs,
        }
        thermal_p = {
            "heater_setpoint_C": payload.get("heater_setpoint_C", 135.0),
            "platen_temp_C": payload.get("platen_temp_C", 130.0),
            "initial_mix_temp_C": payload.get("initial_mix_temp_C", 25.0),
            "binder_pre_dose_temp_C": payload.get("binder_pre_dose_temp_C", 25.0),
            "thickness_mm": payload.get("thickness_mm", 30.0),
            "duration_s": payload.get("press_duration_s", 600.0),
            "hydraulic_pressure_bar": payload.get("hydraulic_pressure_bar", 180.0),
            "cylinder_area_m2": payload.get("cylinder_area_m2", 0.08),
            "mould_area_eff_m2": payload.get("mould_area_eff_m2", 1.0),
            "exotherm_enabled": bool(payload.get("exotherm_enabled", True)),
        }
        cure_p = {
            "families": families,
            "binder_system_type": payload.get("binder_system_type", "PU_2K_NCO_OH"),
            "temperature_C": payload.get("platen_temp_C", 80.0),
            "duration_s": payload.get("press_duration_s", 600.0),
            "thickness_mm": payload.get("thickness_mm", 30.0),
            "ambient_rh_pct": payload.get("ambient_rh_pct", 60.0),
            "binder_mass_kg": binder_mass,
            "binder_density_kg_m3": binder_rho,
            "nco_pct": payload.get("nco_pct", 10.0),
            "granule_mass_kg": granule_mass,
            "moisture_pct": payload.get("moisture_pct", 0.25),
            "mould_pressure_pa": payload.get("mould_pressure_pa", 1.5e6),
            "has_sds": bool(payload.get("has_sds", False)),
        }
        return {
            "bed": bed_p,
            "coating": coating_p,
            "mixing": mixing_p,
            "thermal": thermal_p,
            "cure": cure_p,
        }

    def validate_inputs(self, payload: dict[str, Any], operating_mode: str) -> None:
        check_catalyst_guardrail(payload)
        mode = require_operating_mode(operating_mode)
        sub = self._split_payloads(payload)
        self._bed.validate_inputs(sub["bed"], mode)
        self._coating.validate_inputs(sub["coating"], mode)
        self._mixing.validate_inputs(sub["mixing"], mode)
        self._thermal.validate_inputs(sub["thermal"], mode)
        self._cure.validate_inputs(sub["cure"], mode)

    def prepare(self, payload: dict[str, Any], operating_mode: str) -> dict[str, Any]:
        mode = require_operating_mode(operating_mode)
        self.validate_inputs(payload, mode)
        return {"operating_mode": mode, "sub_payloads": self._split_payloads(payload)}

    def run(self, prepared: dict[str, Any]) -> dict[str, Any]:
        mode = prepared["operating_mode"]
        sub = prepared["sub_payloads"]

        p_bed = self._bed.prepare(sub["bed"], mode)
        r_bed = self._bed.collect_results(self._bed.run(p_bed), p_bed, "stage-bed")

        p_coat = self._coating.prepare(sub["coating"], mode)
        r_coat = self._coating.collect_results(self._coating.run(p_coat), p_coat, "stage-coat")

        p_mix = self._mixing.prepare(sub["mixing"], mode)
        r_mix = self._mixing.collect_results(self._mixing.run(p_mix), p_mix, "stage-mix")

        # Couple post-mixing temperature into thermal press initial temperature
        thermal_in = dict(sub["thermal"])
        thermal_in["initial_mix_temp_C"] = r_mix["outputs"]["final_mix_temp_C"]
        thermal_in["initial_bulk_density_kg_m3"] = r_bed["outputs"]["effective_bulk_density_kg_m3"]
        p_therm = self._thermal.prepare(thermal_in, mode)
        r_therm = self._thermal.collect_results(self._thermal.run(p_therm), p_therm, "stage-therm")

        # Couple nominal tile pressure and mean core/surface temperature into cure kinetics
        cure_in = dict(sub["cure"])
        cure_in["mould_pressure_pa"] = r_therm["outputs"]["press_mechanics"]["nominal_tile_pressure_pa"]
        core_series = r_therm["outputs"]["temperatures"]["product_core_temp_C"]
        cure_in["temperature_C"] = float(sum(core_series) / len(core_series))
        p_cure = self._cure.prepare(cure_in, mode)
        r_cure = self._cure.collect_results(self._cure.run(p_cure), p_cure, "stage-cure")

        all_warnings: list[dict[str, Any]] = []
        seen_codes: set[str] = set()
        for stage_env in (r_bed, r_coat, r_mix, r_therm, r_cure):
            for w in stage_env["warnings"]:
                code = str(w.get("code", ""))
                if code not in seen_codes:
                    seen_codes.add(code)
                    all_warnings.append(w)

        kpi_summary = {
            "total_mass_kg": r_bed["outputs"]["total_mass_kg"],
            "binder_to_void_fill_ratio": r_bed["outputs"]["binder_to_void_fill_ratio"],
            "h_mean_um": r_coat["outputs"].get("h_mean_um", 0.0),
            "lacey_index_final": r_mix["outputs"]["lacey_index_final"],
            "post_mix_temp_C": r_mix["outputs"]["final_mix_temp_C"],
            "platen_temp_C": r_therm["outputs"]["temperatures"]["platen_temp_C"][-1],
            "product_core_temp_C": r_therm["outputs"]["temperatures"]["product_core_temp_C"][-1],
            "platen_to_core_lag_C": r_therm["outputs"]["platen_to_core_lag_C"],
            "hydraulic_pressure_mpa": r_therm["outputs"]["press_mechanics"]["hydraulic_pressure_mpa"],
            "nominal_tile_pressure_mpa": r_therm["outputs"]["press_mechanics"]["nominal_tile_pressure_mpa"],
            "pot_life_s": r_cure["outputs"].get("pot_life_s"),
            "gel_time_s": r_cure["outputs"].get("gel_time_s"),
            "final_alpha": r_cure["outputs"]["final_alpha"],
            "co2_risk_level": r_cure["outputs"]["co2_hazard"]["risk_level"],
        }

        return {
            "stages": {
                "bed_balance": r_bed,
                "coating": r_coat,
                "mixing": r_mix,
                "thermal_press": r_therm,
                "cure_kinetics": r_cure,
            },
            "kpi_summary": kpi_summary,
            "aggregated_warnings": all_warnings,
        }

    def collect_results(
        self,
        raw_output: dict[str, Any],
        prepared: dict[str, Any],
        snapshot_hash: str,
    ) -> dict[str, Any]:
        # Because reduced-order mixing & compaction are illustrative until calibrated,
        # pipeline inherits ILLUSTRATIVE in EXPLORATION and SIMULATED in ENGINEERING.
        epistemic, cal_status = resolve_epistemic_and_calibration(
            prepared["operating_mode"],
            engineering_epistemic_tag="SIMULATED",
            engineering_calibration_status="VERIFIED_NUMERICALLY",
        )
        warnings = raw_output.pop("aggregated_warnings", [])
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
            uncertainty={"pipeline_stages": 5},
            warnings=warnings,
            citation_dois=list(self.citation_dois),
        )


def engines_enabled() -> bool:
    return os.environ.get("RUBBERLAB_ENABLE_ENGINES", "1").strip() != "0"


def _build_registry() -> dict[str, SimulationAdapter]:
    adapters: list[SimulationAdapter] = [
        BedBalanceAdapter(),
        CoatingWettingAdapter(),
        PUCureKineticsAdapter(),
        ThermalPressAdapter(),
        GranularMixingAdapter(),
        DEMEAdapter(),
        CoupledProcessPipelineAdapter(),
    ]
    return {a.job_type: a for a in adapters}


ENGINE_REGISTRY: dict[str, SimulationAdapter] = _build_registry()


def register_adapter(adapter: SimulationAdapter) -> None:
    ENGINE_REGISTRY[adapter.job_type] = adapter


def list_registered_solvers() -> list[dict[str, Any]]:
    return [adapter.health() for adapter in ENGINE_REGISTRY.values()]


def get_adapter(job_type: str) -> SimulationAdapter:
    key = (job_type or "").strip().upper()
    adapter = ENGINE_REGISTRY.get(key)
    if adapter is None:
        raise RubberlabError(
            "UNKNOWN_JOB_TYPE",
            f"Unsupported simulation job_type: {job_type!r}. Available: {sorted(ENGINE_REGISTRY.keys())}",
        )
    return adapter


def run_simulation(
    db_path: Path,
    *,
    job_type: str,
    payload: dict[str, Any],
    operating_mode: str = "EXPLORATION",
    formulation_id: str | None = None,
    revision: int | None = None,
    seed: int = 0,
) -> dict[str, Any]:
    """Validate, snapshot, execute, and persist an immutable simulation run."""
    if not engines_enabled():
        raise RubberlabError("ENGINES_DISABLED", "Simulation engines are disabled via RUBBERLAB_ENABLE_ENGINES=0")

    if not isinstance(payload, dict):
        raise RubberlabError("INVALID_ARGUMENTS", "payload must be a JSON object")

    check_catalyst_guardrail(payload)
    mode = require_operating_mode(operating_mode)
    adapter = get_adapter(job_type)

    # Fail-closed validation BEFORE creating snapshot or run records
    adapter.validate_inputs(payload, mode)

    snapshot_envelope = {
        "schema_version": SCHEMA_VERSION,
        "job_type": adapter.job_type,
        "operating_mode": mode,
        "formulation_id": formulation_id,
        "revision": revision,
        "seed": int(seed),
        "payload": payload,
    }
    snapshot_hash, canonical_json = canonical_snapshot_hash(snapshot_envelope)

    # Ensure model_version & immutable input snapshot exist in SQLite
    sqlite_store.ensure_model_version(
        db_path=db_path,
        model_id=adapter.model_id,
        engine_name=adapter.engine_name,
        model_name=adapter.model_name,
        version=adapter.version,
        mathematical_scope=adapter.mathematical_scope,
        citation_dois=list(adapter.citation_dois),
        calibration_status="VERIFIED_NUMERICALLY",
    )
    sqlite_store.create_simulation_snapshot(
        db_path=db_path,
        snapshot_hash=snapshot_hash,
        schema_version=SCHEMA_VERSION,
        formulation_id=formulation_id,
        revision=revision,
        operating_mode=mode,
        payload_json=canonical_json,
    )

    sim_id = f"sim-{uuid.uuid4().hex[:12]}"
    prepared = adapter.prepare(payload, mode)
    raw = adapter.run(prepared)
    result_envelope = adapter.collect_results(raw, prepared, snapshot_hash)

    sqlite_store.create_simulation_run(
        db_path=db_path,
        simulation_id=sim_id,
        job_type=adapter.job_type,
        snapshot_hash=snapshot_hash,
        model_id=adapter.model_id,
        status="COMPLETED",
        epistemic_tag=result_envelope["epistemic_tag"],
        calibration_status=result_envelope["calibration_status"],
        seed=int(seed),
        result=result_envelope,
        uncertainty=result_envelope["uncertainty"],
        warnings=result_envelope["warnings"],
    )

    return {
        "simulation_id": sim_id,
        "job_type": adapter.job_type,
        "snapshot_hash": snapshot_hash,
        "model_id": adapter.model_id,
        "status": "COMPLETED",
        "operating_mode": mode,
        "epistemic_tag": result_envelope["epistemic_tag"],
        "calibration_status": result_envelope["calibration_status"],
        "result": result_envelope,
    }

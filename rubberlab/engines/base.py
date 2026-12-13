"""Spec 7.2 SimulationAdapter protocol, Spec 10.3 result envelopes, and epistemic gating."""

from __future__ import annotations

import hashlib
import json
from abc import ABC, abstractmethod
from decimal import Decimal
from typing import Any

from rubberlab.domain.errors import RubberlabError

SCHEMA_VERSION = "rubberlab.sim.v1"

VALID_OPERATING_MODES: frozenset[str] = frozenset(
    {"EXPLORATION", "ENGINEERING", "LABORATORY"}
)
VALID_EPISTEMIC_TAGS: frozenset[str] = frozenset(
    {"MEASURED", "CALCULATED", "SIMULATED", "PREDICTED", "ILLUSTRATIVE", "UNKNOWN"}
)
VALID_CALIBRATION_STATUSES: frozenset[str] = frozenset(
    {
        "NOT_CONFIGURED",
        "INPUT_INCOMPLETE",
        "UNCALIBRATED",
        "VERIFICATION_FAILED",
        "VERIFIED_NUMERICALLY",
        "CALIBRATED",
        "VALIDATED_WITHIN_DOMAIN",
        "OUT_OF_DOMAIN",
        "EXPIRED",
        "REJECTED",
    }
)


def _canonical_normalize(obj: Any) -> Any:
    if isinstance(obj, Decimal):
        return format(obj.normalize(), "f") if obj.is_finite() else str(obj)
    if isinstance(obj, dict):
        return {str(k): _canonical_normalize(v) for k, v in sorted(obj.items(), key=lambda kv: str(kv[0]))}
    if isinstance(obj, (list, tuple)):
        return [_canonical_normalize(v) for v in obj]
    return obj


def canonical_snapshot_hash(payload: dict[str, Any]) -> tuple[str, str]:
    """Return (sha256_hex, canonical_json_str) deterministically regardless of dict key order."""
    normalized = _canonical_normalize(payload)
    canonical_json = json.dumps(normalized, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    digest = hashlib.sha256(canonical_json.encode("utf-8")).hexdigest()
    return digest, canonical_json


def require_operating_mode(operating_mode: str) -> str:
    mode = (operating_mode or "").strip().upper()
    if mode not in VALID_OPERATING_MODES:
        raise RubberlabError(
            "INVALID_ARGUMENTS",
            f"operating_mode must be one of {sorted(VALID_OPERATING_MODES)}, got {operating_mode!r}",
        )
    return mode


def parse_positive_float(value: Any, field_name: str, *, allow_zero: bool = False) -> float:
    if value is None or value == "" or isinstance(value, bool):
        raise RubberlabError("INPUT_INCOMPLETE", f"Missing required numeric input: {field_name}")
    if isinstance(value, str) and value.strip().upper() == "UNKNOWN":
        raise RubberlabError("INPUT_INCOMPLETE", f"Required input is UNKNOWN: {field_name}")
    try:
        num = float(value)
    except (TypeError, ValueError) as exc:
        raise RubberlabError("INVALID_ARGUMENTS", f"{field_name} must be a finite number, got {value!r}") from exc
    if num != num or num in (float("inf"), float("-inf")):
        raise RubberlabError("INVALID_ARGUMENTS", f"{field_name} must be finite")
    if allow_zero:
        if num < 0.0:
            raise RubberlabError("INVALID_ARGUMENTS", f"{field_name} must be >= 0, got {num}")
    else:
        if num <= 0.0:
            raise RubberlabError("INVALID_ARGUMENTS", f"{field_name} must be > 0, got {num}")
    return num


def check_catalyst_guardrail(payload: dict[str, Any]) -> None:
    """Spec 6.8 / 12.2: Reject any request asking for catalyst recommendations or optimization."""
    if not isinstance(payload, dict):
        return
    if bool(payload.get("recommend_catalyst")) or bool(payload.get("optimize_catalyst")):
        raise RubberlabError(
            "FORBIDDEN_CATALYST_RECOMMENDATION",
            "RUBBERLAB never recommends catalyst species, substitutions, loadings, or reactive optimization (Spec 6.8, 12.2).",
        )


def resolve_epistemic_and_calibration(
    operating_mode: str,
    engineering_epistemic_tag: str,
    engineering_calibration_status: str = "VERIFIED_NUMERICALLY",
    used_illustrative_defaults: bool = False,
) -> tuple[str, str]:
    """Enforce Spec 0.1 & 1.4 Operating Mode Gating Matrix.

    EXPLORATION always stamps ILLUSTRATIVE / UNCALIBRATED and NEVER MEASURED.
    ENGINEERING preserves CALCULATED or SIMULATED (and never promotes to MEASURED).
    """
    mode = require_operating_mode(operating_mode)
    if mode == "EXPLORATION" or used_illustrative_defaults:
        return "ILLUSTRATIVE", "UNCALIBRATED"
    if engineering_epistemic_tag == "MEASURED":
        raise RubberlabError(
            "EPISTEMIC_VIOLATION",
            "Simulation solvers may never stamp outputs as MEASURED (Spec 0.1).",
        )
    return engineering_epistemic_tag, engineering_calibration_status


def build_result_envelope(
    *,
    input_snapshot_hash: str,
    engine_name: str,
    model_id: str,
    model_name: str,
    model_version: str,
    operating_mode: str,
    epistemic_tag: str,
    calibration_status: str,
    outputs: dict[str, Any],
    uncertainty: dict[str, Any],
    warnings: list[dict[str, Any]],
    citation_dois: list[str],
) -> dict[str, Any]:
    """Build Spec 10.3 standardized simulation result envelope."""
    if epistemic_tag not in VALID_EPISTEMIC_TAGS:
        raise RubberlabError("INTERNAL_ERROR", f"Invalid epistemic_tag: {epistemic_tag}")
    if calibration_status not in VALID_CALIBRATION_STATUSES:
        raise RubberlabError("INTERNAL_ERROR", f"Invalid calibration_status: {calibration_status}")

    final_warnings = list(warnings)
    notice = (
        "ILLUSTRATIVE — NOT FOR PRODUCTION (Exploration mode defaults used)"
        if epistemic_tag == "ILLUSTRATIVE"
        else f"{epistemic_tag} ({calibration_status}) — Tier-4 model output; commercial TDS/SDS/CoA & lab tests govern production."
    )
    if epistemic_tag == "ILLUSTRATIVE" and not any(w.get("code") == "ILLUSTRATIVE_MODE" for w in final_warnings):
        final_warnings.insert(
            0,
            {
                "code": "ILLUSTRATIVE_MODE",
                "severity": "INFO",
                "message_en": "Exploration mode output uses illustrative parameters and is NOT approved for production.",
                "message_bg": "Режим Изследване използва илюстративни параметри и НЕ е одобрен за производство.",
            },
        )

    return {
        "schema_version": SCHEMA_VERSION,
        "input_snapshot_hash": input_snapshot_hash,
        "engine_name": engine_name,
        "model_id": model_id,
        "model_name": model_name,
        "model_version": model_version,
        "operating_mode": operating_mode,
        "epistemic_tag": epistemic_tag,
        "calibration_status": calibration_status,
        "epistemic_notice": notice,
        "outputs": outputs,
        "uncertainty": uncertainty,
        "warnings": final_warnings,
        "citation_dois": list(citation_dois),
    }


class SimulationAdapter(ABC):
    """Spec 7.2 standardized adapter boundary for all physics/chemistry engines."""

    engine_name: str
    job_type: str
    model_id: str
    model_name: str
    version: str
    mathematical_scope: str
    citation_dois: tuple[str, ...]

    def __init__(self) -> None:
        self._cancelled_ids: set[str] = set()

    @abstractmethod
    def validate_inputs(self, payload: dict[str, Any], operating_mode: str) -> None:
        """Fail-closed validation in ENGINEERING mode; permissive with explicit defaults in EXPLORATION."""

    @abstractmethod
    def prepare(self, payload: dict[str, Any], operating_mode: str) -> dict[str, Any]:
        """Convert validated payload into clean numerical solver inputs."""

    @abstractmethod
    def run(self, prepared: dict[str, Any]) -> dict[str, Any]:
        """Execute numerical calculation / ODE / PDE solver."""

    @abstractmethod
    def collect_results(
        self,
        raw_output: dict[str, Any],
        prepared: dict[str, Any],
        snapshot_hash: str,
    ) -> dict[str, Any]:
        """Wrap raw solver output into a Spec 10.3 result envelope."""

    def cancel(self, simulation_id: str) -> dict[str, Any]:
        self._cancelled_ids.add(simulation_id)
        return {"simulation_id": simulation_id, "cancelled": True, "engine_name": self.engine_name}

    def health(self) -> dict[str, Any]:
        return {
            "engine_name": self.engine_name,
            "job_type": self.job_type,
            "model_id": self.model_id,
            "version": self.version,
            "status": "READY",
        }

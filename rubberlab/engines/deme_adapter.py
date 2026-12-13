"""Engine 5B — Project Chrono DEME Graduation Seam Adapter (Spec 7.1, 7.2, 7.3).

Exports standardized JSON job manifests for external Linux GPU Chrono DEME workers
and ingests decimated Float32 binary particle-cloud frames [x, y, z, family_id, coating_frac]
for Three.js InstancedMesh replay.
"""

from __future__ import annotations

import struct
from typing import Any

from rubberlab.domain.errors import RubberlabError
from rubberlab.engines.base import (
    SimulationAdapter,
    build_result_envelope,
    check_catalyst_guardrail,
    parse_positive_float,
    require_operating_mode,
)

FRAME_STRIDE_FLOATS = 5  # [x, y, z, family_id, coating_frac]
FRAME_STRIDE_BYTES = FRAME_STRIDE_FLOATS * 4  # Float32 little-endian


class DEMEAdapter(SimulationAdapter):
    engine_name = "deme_adapter"
    job_type = "DEME_EXPORT"
    model_id = "chrono-deme-seam-v1.0.0"
    model_name = "Project Chrono DEME Co-Simulation Export & Frame Ingest Seam"
    version = "1.0.0"
    mathematical_scope = (
        "Standardized JSON manifest export for external Chrono DEME GPU worker "
        "and Float32 [x, y, z, family_id, coating_frac] binary frame ingest."
    )
    citation_dois = (
        "10.1016/j.powtec.2010.07.025",
        "10.1016/j.powtec.2012.05.013",
    )

    def validate_inputs(self, payload: dict[str, Any], operating_mode: str) -> None:
        check_catalyst_guardrail(payload)
        require_operating_mode(operating_mode)
        geom = payload.get("mixer_geometry")
        if geom is not None and not isinstance(geom, dict):
            raise RubberlabError("INVALID_ARGUMENTS", "mixer_geometry must be a JSON object")

    def prepare(self, payload: dict[str, Any], operating_mode: str) -> dict[str, Any]:
        mode = require_operating_mode(operating_mode)
        self.validate_inputs(payload, mode)
        geom = payload.get("mixer_geometry") or {
            "type": "MIXER_PADDLE",
            "drum_diameter_m": 0.8,
            "drum_length_m": 1.2,
        }
        rpm = parse_positive_float(payload.get("rpm", 45.0), "rpm")
        duration_s = parse_positive_float(payload.get("duration_s", 120.0), "duration_s")
        particle_count = max(100, min(int(payload.get("particle_count", 5000)), 500000))
        psd_summary = payload.get("psd_summary") or {"d10_mm": 1.0, "d50_mm": 2.0, "d90_mm": 3.5}
        contact_params = payload.get("contact_params") or {
            "youngs_modulus_pa": 5.0e6,
            "poisson_ratio": 0.45,
            "restitution_coeff": 0.35,
            "static_friction": 0.65,
            "cohesion_j_m2": 0.08,
        }
        return {
            "operating_mode": mode,
            "mixer_geometry": geom,
            "rpm": rpm,
            "duration_s": duration_s,
            "particle_count": particle_count,
            "psd_summary": psd_summary,
            "contact_params": contact_params,
        }

    def run(self, p: dict[str, Any]) -> dict[str, Any]:
        manifest = {
            "worker_protocol": "rubberlab.deme.v1",
            "frame_format": "float32_le_5d",
            "frame_fields": ["x", "y", "z", "family_id", "coating_frac"],
            "frame_stride_bytes": FRAME_STRIDE_BYTES,
            "mixer_geometry": p["mixer_geometry"],
            "rpm": p["rpm"],
            "duration_s": p["duration_s"],
            "particle_count": p["particle_count"],
            "psd_summary": p["psd_summary"],
            "contact_params": p["contact_params"],
            "worker_dispatch_status": "MANIFEST_READY_OFFLINE",
        }
        return {"job_manifest": manifest}

    def ingest_frame_bytes(self, raw_bytes: bytes, *, expected_particles: int | None = None) -> dict[str, Any]:
        """Validate and summarize a decimated Float32 particle-cloud binary frame."""
        if len(raw_bytes) == 0 or len(raw_bytes) % FRAME_STRIDE_BYTES != 0:
            raise RubberlabError(
                "INVALID_FRAME",
                f"Binary frame byte length ({len(raw_bytes)}) must be a positive multiple of {FRAME_STRIDE_BYTES}",
            )
        count = len(raw_bytes) // FRAME_STRIDE_BYTES
        if expected_particles is not None and count != expected_particles:
            raise RubberlabError(
                "INVALID_FRAME",
                f"Expected {expected_particles} particles in frame, got {count}",
            )
        floats = struct.unpack(f"<{count * FRAME_STRIDE_FLOATS}f", raw_bytes)
        coating_sum = 0.0
        families: set[int] = set()
        for i in range(count):
            base = i * FRAME_STRIDE_FLOATS
            families.add(int(round(floats[base + 3])))
            coating_sum += floats[base + 4]
        return {
            "particle_count": count,
            "unique_family_ids": sorted(families),
            "mean_coating_frac": coating_sum / count,
            "frame_format": "float32_le_5d",
        }

    def collect_results(
        self,
        raw_output: dict[str, Any],
        prepared: dict[str, Any],
        snapshot_hash: str,
    ) -> dict[str, Any]:
        return build_result_envelope(
            input_snapshot_hash=snapshot_hash,
            engine_name=self.engine_name,
            model_id=self.model_id,
            model_name=self.model_name,
            model_version=self.version,
            operating_mode=prepared["operating_mode"],
            epistemic_tag="ILLUSTRATIVE",
            calibration_status="NOT_CONFIGURED",
            outputs=raw_output,
            uncertainty={"note": "External GPU Chrono DEME worker not attached; manifest exported"},
            warnings=[],
            citation_dois=list(self.citation_dois),
        )

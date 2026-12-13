"""Verification & adversarial tests for Engine 5 (Mixing + DEME seam) and Coupled Process Pipeline."""

from __future__ import annotations

import json
import struct
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from rubberlab.domain.errors import RubberlabError
from rubberlab.engines.deme_adapter import DEMEAdapter
from rubberlab.engines.mixing import GranularMixingAdapter
from rubberlab.store import sqlite_store
from rubberlab.web.server import create_server


class TestMixingAndDEME(unittest.TestCase):
    def test_lacey_mixing_index_high_shear_and_segregation_risk(self) -> None:
        adapter = GranularMixingAdapter()
        payload = {
            "mixer_class": "MIXER_INTENSIVE",
            "rpm": 120.0,
            "duration_s": 300.0,
            "fill_fraction": 0.65,
            "batch_mass_kg": 100.0,
            "initial_temp_C": 25.0,
            "rubber_fractions": [
                {"family": "EPDM", "d50_mm": 1.0, "mass_kg": 50.0},
                {"family": "SBR", "d50_mm": 3.5, "mass_kg": 50.0},
            ],
        }
        prepared = adapter.prepare(payload, "EXPLORATION")
        env = adapter.collect_results(adapter.run(prepared), prepared, "snap-mix")
        out = env["outputs"]

        self.assertEqual(env["epistemic_tag"], "ILLUSTRATIVE")
        self.assertEqual(env["calibration_status"], "UNCALIBRATED")
        self.assertGreater(out["lacey_index_final"], 0.8)
        self.assertLessEqual(out["lacey_index_final"], 1.0)
        self.assertGreater(out["delta_T_shear_C"], 5.0)
        self.assertAlmostEqual(out["d50_size_ratio"], 3.5, places=6)

        warn_codes = [w["code"] for w in env["warnings"]]
        self.assertIn("HIGH_SHEAR_POTLIFE_RISK", warn_codes)
        self.assertIn("SEGREGATION_RISK", warn_codes)

    def test_deme_adapter_export_and_binary_frame_ingest(self) -> None:
        adapter = DEMEAdapter()
        payload = {
            "mixer_geometry": {"type": "MIXER_PADDLE", "drum_diameter_m": 0.8, "drum_length_m": 1.2},
            "rpm": 45.0,
            "duration_s": 120.0,
            "particle_count": 5000,
            "psd_summary": {"d10_mm": 1.0, "d50_mm": 2.0, "d90_mm": 3.5},
        }
        prepared = adapter.prepare(payload, "EXPLORATION")
        env = adapter.collect_results(adapter.run(prepared), prepared, "snap-deme")
        manifest = env["outputs"]["job_manifest"]
        self.assertEqual(manifest["frame_format"], "float32_le_5d")
        self.assertEqual(manifest["frame_fields"], ["x", "y", "z", "family_id", "coating_frac"])
        self.assertEqual(manifest["particle_count"], 5000)

        # Test ingesting a 2-particle binary frame (2 * 5 * 4 = 40 bytes)
        raw_bytes = struct.pack(
            "<10f",
            0.1, 0.2, 0.3, 1.0, 0.85,
            -0.1, 0.0, 0.4, 2.0, 0.92,
        )
        parsed = adapter.ingest_frame_bytes(raw_bytes, expected_particles=2)
        self.assertEqual(parsed["particle_count"], 2)
        self.assertAlmostEqual(parsed["mean_coating_frac"], (0.85 + 0.92) / 2.0, places=5)


class TestCoupledPipelineHTTP(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmp.name) / "rubberlab_pipe.db"
        sqlite_store.init_db(self.db_path)
        self.server = create_server(self.db_path, host="127.0.0.1", port=0)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)
        self._tmp.cleanup()

    def _req(self, method: str, path: str, body: dict | None = None) -> tuple[int, dict]:
        url = f"http://127.0.0.1:{self.port}{path}"
        data = json.dumps(body).encode("utf-8") if body is not None else None
        headers = {"Content-Type": "application/json"} if data is not None else {}
        req = Request(url, data=data, headers=headers, method=method)
        try:
            with urlopen(req, timeout=15) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except HTTPError as err:
            return err.code, json.loads(err.read().decode("utf-8"))

    def test_coupled_process_pipeline_end_to_end_via_http(self) -> None:
        payload = {
            "binder_system_type": "PU_2K_NCO_OH",
            "ingredients": [
                {"family": "EPDM", "mass_kg": 80.0, "true_density_kg_m3": 1250.0, "bulk_density_kg_m3": 500.0, "d50_mm": 2.0},
                {"family": "SBR", "mass_kg": 20.0, "true_density_kg_m3": 1150.0, "bulk_density_kg_m3": 460.0, "d50_mm": 2.5},
                {"family": "PU_BINDER", "mass_kg": 12.0, "true_density_kg_m3": 1100.0},
            ],
            "mixer_class": "MIXER_PADDLE",
            "rpm": 45.0,
            "mixing_duration_s": 180.0,
            "heater_setpoint_C": 135.0,
            "platen_temp_C": 130.0,
            "initial_mix_temp_C": 25.0,
            "thickness_mm": 20.0,
            "press_duration_s": 600.0,
            "hydraulic_pressure_bar": 180.0,
            "cylinder_area_m2": 0.08,
            "mould_area_eff_m2": 1.0,
            "moisture_pct": 0.3,
            "nco_pct": 10.0,
        }
        status, res = self._req(
            "POST",
            "/api/v1/simulations",
            {
                "job_type": "COUPLED_PROCESS_PIPELINE",
                "operating_mode": "EXPLORATION",
                "payload": payload,
            },
        )
        self.assertEqual(status, 201, res)
        self.assertEqual(res["epistemic_tag"], "ILLUSTRATIVE")
        outputs = res["result"]["outputs"]
        for stage in ("bed_balance", "coating", "mixing", "thermal_press", "cure_kinetics"):
            self.assertIn(stage, outputs["stages"])
        kpi = outputs["kpi_summary"]
        self.assertGreater(kpi["h_mean_um"], 0.0)
        self.assertGreater(kpi["nominal_tile_pressure_mpa"], 0.0)
        self.assertGreater(kpi["product_core_temp_C"], 25.0)
        self.assertIn(kpi["co2_risk_level"], ("LOW", "ELEVATED", "CRITICAL_BLISTER_RISK"))

    def test_coupled_pipeline_rejects_catalyst_recommendation_via_http_400(self) -> None:
        status, res = self._req(
            "POST",
            "/api/v1/simulations",
            {
                "job_type": "COUPLED_PROCESS_PIPELINE",
                "operating_mode": "EXPLORATION",
                "payload": {"recommend_catalyst": True},
            },
        )
        self.assertEqual(status, 400, res)
        self.assertEqual(res["error"]["code"], "FORBIDDEN_CATALYST_RECOMMENDATION")


if __name__ == "__main__":
    unittest.main()

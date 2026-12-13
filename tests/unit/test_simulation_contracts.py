"""Contract, migration 0007 immutability, import-isolation, and HTTP API tests for Slice 2."""

from __future__ import annotations

import ast
import json
import sqlite3
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from rubberlab.store import sqlite_store
from rubberlab.web.server import create_server


class TestImportIsolation(unittest.TestCase):
    """Strict one-way import boundary: domain/ and store/ NEVER import engines, numpy, or scipy."""

    def test_domain_and_store_never_import_engines_numpy_or_scipy(self) -> None:
        repo_root = Path(__file__).resolve().parents[2]
        forbidden = {"numpy", "scipy", "rubberlab.engines"}
        checked = 0
        for pkg in ("domain", "store"):
            for py_file in (repo_root / "rubberlab" / pkg).rglob("*.py"):
                checked += 1
                tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
                for node in ast.walk(tree):
                    if isinstance(node, ast.Import):
                        for alias in node.names:
                            for bad in forbidden:
                                self.assertFalse(
                                    alias.name == bad or alias.name.startswith(bad + "."),
                                    f"Forbidden import {alias.name!r} in {py_file}",
                                )
                    elif isinstance(node, ast.ImportFrom) and node.module:
                        for bad in forbidden:
                            self.assertFalse(
                                node.module == bad or node.module.startswith(bad + "."),
                                f"Forbidden import from {node.module!r} in {py_file}",
                            )
        self.assertGreaterEqual(checked, 5)


class TestMigration0007AndSimulationHTTP(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmp.name) / "rubberlab_sim.db"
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
            with urlopen(req, timeout=10) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except HTTPError as err:
            return err.code, json.loads(err.read().decode("utf-8"))

    def test_migration_0007_tables_and_immutability_triggers(self) -> None:
        con = sqlite3.connect(str(self.db_path))
        try:
            tables = {
                row[0]
                for row in con.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                ).fetchall()
            }
            for expected in (
                "equipment_asset",
                "model_version",
                "simulation_input_snapshot",
                "simulation_run",
            ):
                self.assertIn(expected, tables)
        finally:
            con.close()

        # Submit an exploration simulation to populate snapshot & completed run
        status, res = self._req(
            "POST",
            "/api/v1/simulations",
            {
                "job_type": "BED_BALANCE",
                "operating_mode": "EXPLORATION",
                "payload": {
                    "ingredients": [
                        {"family": "EPDM", "mass_kg": "100"},
                        {"family": "PU_BINDER", "mass_kg": "12"},
                    ]
                },
            },
        )
        self.assertEqual(status, 201, res)
        sim_id = res["simulation_id"]
        snap_hash = res["snapshot_hash"]

        con = sqlite3.connect(str(self.db_path))
        try:
            with self.assertRaises(sqlite3.IntegrityError):
                con.execute(
                    "UPDATE simulation_input_snapshot SET operating_mode = 'ENGINEERING' WHERE snapshot_hash = ?",
                    (snap_hash,),
                )
            with self.assertRaises(sqlite3.IntegrityError):
                con.execute(
                    "DELETE FROM simulation_input_snapshot WHERE snapshot_hash = ?",
                    (snap_hash,),
                )
            with self.assertRaises(sqlite3.IntegrityError):
                con.execute(
                    "UPDATE simulation_run SET epistemic_tag = 'MEASURED' WHERE simulation_id = ?",
                    (sim_id,),
                )
            with self.assertRaises(sqlite3.IntegrityError):
                con.execute(
                    "DELETE FROM simulation_run WHERE simulation_id = ?",
                    (sim_id,),
                )
        finally:
            con.close()

    def test_equipment_crud_contract(self) -> None:
        status, created = self._req(
            "POST",
            "/api/v1/equipment",
            {
                "asset_id": "PRESS-01",
                "equipment_class": "HYDRAULIC_PRESS",
                "manufacturer": "KraussLab",
                "model": "HP-200T",
                "serial_number": "SN-2026-01",
                "working_capacity_kg": "45.0",
                "rated_envelope": {"max_hydraulic_bar": 250, "max_platen_C": 180},
                "geometry_spec": {"cylinder_area_m2": 0.08, "mould_area_m2": 1.0},
            },
        )
        self.assertEqual(status, 201, created)
        self.assertEqual(created["asset_id"], "PRESS-01")

        status, listed = self._req("GET", "/api/v1/equipment")
        self.assertEqual(status, 200)
        self.assertEqual(listed["count"], 1)
        self.assertEqual(listed["equipment"][0]["asset_id"], "PRESS-01")

    def test_deterministic_snapshot_hash_and_fail_closed_engineering_422(self) -> None:
        payload_a = {
            "fidelity_level": 1,
            "rubber_fractions": [
                {
                    "family": "EPDM",
                    "mass_kg": 100,
                    "true_density_kg_m3": 1200,
                    "sphericity": 0.9,
                    "sieve_bins": [{"d_mm": 2.0, "weight_fraction": 1.0}],
                }
            ],
            "binder_mass_kg": 12,
            "binder_density_kg_m3": 1100,
        }
        # Same payload with different key order must produce identical snapshot_hash
        payload_b = {
            "binder_density_kg_m3": 1100,
            "binder_mass_kg": 12,
            "fidelity_level": 1,
            "rubber_fractions": [
                {
                    "sieve_bins": [{"weight_fraction": 1.0, "d_mm": 2.0}],
                    "sphericity": 0.9,
                    "true_density_kg_m3": 1200,
                    "mass_kg": 100,
                    "family": "EPDM",
                }
            ],
        }
        s1, r1 = self._req(
            "POST",
            "/api/v1/simulations",
            {"job_type": "COATING_WETTING", "operating_mode": "ENGINEERING", "payload": payload_a},
        )
        s2, r2 = self._req(
            "POST",
            "/api/v1/simulations",
            {"job_type": "COATING_WETTING", "operating_mode": "ENGINEERING", "payload": payload_b},
        )
        self.assertEqual(s1, 201, r1)
        self.assertEqual(s2, 201, r2)
        self.assertEqual(r1["snapshot_hash"], r2["snapshot_hash"])
        self.assertEqual(len(r1["snapshot_hash"]), 64)

        # GET /api/v1/simulations/{id} returns full Spec 10.3 envelope
        s_get, r_get = self._req("GET", f"/api/v1/simulations/{r1['simulation_id']}")
        self.assertEqual(s_get, 200, r_get)
        self.assertEqual(r_get["simulation"]["status"], "COMPLETED")
        self.assertEqual(r_get["simulation"]["result"]["input_snapshot_hash"], r1["snapshot_hash"])

        # Fail-closed 422 INPUT_INCOMPLETE in ENGINEERING mode when PSD is missing
        s_bad, r_bad = self._req(
            "POST",
            "/api/v1/simulations",
            {
                "job_type": "COATING_WETTING",
                "operating_mode": "ENGINEERING",
                "payload": {
                    "fidelity_level": 1,
                    "rubber_fractions": [{"family": "EPDM", "mass_kg": 100}],
                    "binder_mass_kg": 12,
                },
            },
        )
        self.assertEqual(s_bad, 422, r_bad)
        self.assertEqual(r_bad["error"]["code"], "INPUT_INCOMPLETE")

        # EXPLORATION mode stamps ILLUSTRATIVE and never MEASURED
        s_exp, r_exp = self._req(
            "POST",
            "/api/v1/simulations",
            {
                "job_type": "COATING_WETTING",
                "operating_mode": "EXPLORATION",
                "payload": {
                    "fidelity_level": 1,
                    "rubber_fractions": [{"family": "EPDM", "mass_kg": 100}],
                    "binder_mass_kg": 12,
                },
            },
        )
        self.assertEqual(s_exp, 201, r_exp)
        self.assertEqual(r_exp["epistemic_tag"], "ILLUSTRATIVE")
        self.assertEqual(r_exp["calibration_status"], "UNCALIBRATED")

        # Cancel endpoint on completed simulation returns clean status
        s_can, r_can = self._req("POST", f"/api/v1/simulations/{r_exp['simulation_id']}/cancel", {})
        self.assertEqual(s_can, 200, r_can)
        self.assertIn("status", r_can)


if __name__ == "__main__":
    unittest.main()

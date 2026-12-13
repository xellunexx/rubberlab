"""Unit & adversarial tests for Slice 5: Migration 0008, Engine 6 Calibration, and Lab/Calibration REST API."""

from __future__ import annotations

import ast
import json
import math
import sqlite3
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

import numpy as np

from rubberlab.domain.errors import RubberlabError
from rubberlab.store import sqlite_store
from rubberlab.web.server import create_server


def _http_json(url: str, method: str = "GET", payload: dict | None = None) -> tuple[int, dict]:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"Content-Type": "application/json"} if payload is not None else {}
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        return err.code, json.loads(err.read().decode("utf-8"))


def _make_synthetic_dsc_observations(
    *,
    true_ea_j_mol: float = 52000.0,
    true_a_s: float = 1.8e5,
    m: float = 0.0,
    n: float = 1.0,
    seed: int = 123,
) -> list[dict]:
    """Generate synthetic isothermal/multi-T DSC cure rate measurements across 6 batches x 3 replicates."""
    rng = np.random.default_rng(seed)
    r_gas = 8.314462618
    batches = [
        ("B1", 10.0, "PU_2K", "EPDM"),
        ("B2", 11.5, "PU_2K", "EPDM"),
        ("B3", 12.0, "PU_2K", "EPDM"),
        ("B4", 13.0, "PU_2K", "EPDM"),
        ("B5", 14.0, "PU_2K", "EPDM"),
        ("B6", 15.0, "PU_2K", "EPDM"),
    ]
    temps_c = [80.0, 100.0, 120.0, 140.0]
    conversions = [0.15, 0.45, 0.75]
    obs: list[dict] = []
    for batch_ref, binder_phr, binder_chem, rubber_fam in batches:
        for rep in range(1, 4):
            temp_c = temps_c[(rep + len(obs)) % len(temps_c)]
            alpha = conversions[(rep - 1) % len(conversions)]
            t_k = temp_c + 273.15
            rate_true = true_a_s * math.exp(-true_ea_j_mol / (r_gas * t_k)) * (alpha**m) * ((1.0 - alpha) ** n)
            noisy_rate = rate_true * float(1.0 + rng.normal(0.0, 0.005))
            obs.append(
                {
                    "batch_ref": batch_ref,
                    "replicate_no": rep,
                    "temperature_C": temp_c,
                    "conversion": alpha,
                    "observed_rate_s": noisy_rate,
                    "features": {
                        "temperature_C": temp_c,
                        "binder_phr": binder_phr,
                        "moisture_pct": 0.25 + 0.02 * rep,
                    },
                    "categorical": {
                        "binder_chemistry": binder_chem,
                        "rubber_family": rubber_fam,
                    },
                }
            )
    return obs


class TestMigration0008AndStorePurity(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmp.name) / "rubberlab_cal.db"
        sqlite_store.init_db(self.db_path)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_migration_0008_applied_and_immutability_triggers_block_update_delete(self) -> None:
        con = sqlite3.connect(str(self.db_path))
        try:
            applied = {row[0] for row in con.execute("SELECT filename FROM schema_migration").fetchall()}
            self.assertIn("0008_lab_tests_and_calibration.sql", applied)

            tables = {
                row[0]
                for row in con.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()
            }
            self.assertTrue({"laboratory_test", "laboratory_result", "calibration_run"}.issubset(tables))

            con.execute(
                """
                INSERT INTO laboratory_test (
                    test_id, formulation_id, revision, batch_ref, standard_code,
                    method_edition, created_at
                ) VALUES ('LAB-1', NULL, NULL, 'B1', 'DSC_CURE', 'ISO 11357', '2026-12-13T21:00:00+02:00')
                """
            )
            con.execute(
                """
                INSERT INTO laboratory_result (
                    result_id, test_id, replicate_no, specimen_location, metric_name,
                    value_text, unit, uncertainty_text, epistemic_tag, created_at
                ) VALUES ('RES-1', 'LAB-1', 1, 'core', 'cure_rate_s', '0.0125', '1/s', '0.0005', 'MEASURED', '2026-12-13T21:00:00+02:00')
                """
            )
            con.commit()

            # Non-MEASURED epistemic_tag must be rejected by CHECK constraint
            with self.assertRaises(sqlite3.IntegrityError):
                con.execute(
                    """
                    INSERT INTO laboratory_result (
                        result_id, test_id, replicate_no, metric_name,
                        value_text, unit, epistemic_tag, created_at
                    ) VALUES ('RES-BAD', 'LAB-1', 2, 'cure_rate_s', '0.012', '1/s', 'ILLUSTRATIVE', '2026-12-13T21:00:00+02:00')
                    """
                )

            # UPDATE on laboratory_result must be blocked by immutability trigger
            with self.assertRaises(sqlite3.IntegrityError):
                con.execute("UPDATE laboratory_result SET value_text = '9.99' WHERE result_id = 'RES-1'")

            # DELETE on laboratory_result must be blocked by immutability trigger
            with self.assertRaises(sqlite3.IntegrityError):
                con.execute("DELETE FROM laboratory_result WHERE result_id = 'RES-1'")
        finally:
            con.close()

    def test_sqlite_store_has_zero_float_calls_or_literals(self) -> None:
        store_path = Path(sqlite_store.__file__).resolve()
        tree = ast.parse(store_path.read_text(encoding="utf-8"))
        float_calls: list[int] = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "float":
                float_calls.append(node.lineno)
            if isinstance(node, ast.Constant) and isinstance(node.value, float):
                float_calls.append(node.lineno)
        self.assertEqual(float_calls, [], f"float usage forbidden in sqlite_store.py (lines: {float_calls})")


class TestEngine6CalibrationAndOOD(unittest.TestCase):
    def test_synthetic_dsc_parameter_recovery_and_batch_grouping(self) -> None:
        from rubberlab.engines.calibration import (
            evaluate_applicability_domain,
            fit_calibration,
            split_by_batch_ref,
        )

        true_ea = 52000.0
        true_a = 1.8e5
        obs = _make_synthetic_dsc_observations(true_ea_j_mol=true_ea, true_a_s=true_a, seed=77)

        # 1. Verify strict batch-grouped split: zero replicate leakage across splits
        split = split_by_batch_ref(obs, seed=42, val_fraction=0.2, test_fraction=0.2)
        train_batches = {o["batch_ref"] for o in split["train"]}
        val_batches = {o["batch_ref"] for o in split["validation"]}
        test_batches = {o["batch_ref"] for o in split["test"]}
        self.assertEqual(train_batches & val_batches, set(), "Replicate leakage between train and validation!")
        self.assertEqual(train_batches & test_batches, set(), "Replicate leakage between train and test!")
        self.assertEqual(val_batches & test_batches, set(), "Replicate leakage between validation and test!")
        self.assertEqual(
            len(split["train"]) + len(split["validation"]) + len(split["test"]),
            len(obs),
        )
        # Specifically verify all replicates of B1 stay in exactly one split
        b1_splits = [
            name for name in ("train", "validation", "test")
            if any(o["batch_ref"] == "B1" for o in split[name])
        ]
        self.assertEqual(len(b1_splits), 1, f"batch_ref B1 leaked across splits: {b1_splits}")

        # 2. Fit Engine 6 and verify Ea & A recovered within 2% of ground truth
        cal = fit_calibration(
            observations=obs,
            model_type="dsc_arrhenius",
            seed=42,
            val_fraction=0.2,
            test_fraction=0.2,
        )
        self.assertEqual(cal["status"], "VALIDATED_WITHIN_DOMAIN")
        ea_fit = cal["fitted_params"]["Ea_J_mol"]
        a_fit = cal["fitted_params"]["A_s"]
        ea_rel_err = abs(ea_fit - true_ea) / true_ea
        a_rel_err = abs(a_fit - true_a) / true_a
        self.assertLess(ea_rel_err, 0.02, f"Ea recovery error {ea_rel_err:.4%} >= 2% (fit={ea_fit}, true={true_ea})")
        self.assertLess(a_rel_err, 0.02, f"A recovery error {a_rel_err:.4%} >= 2% (fit={a_fit}, true={true_a})")
        self.assertGreater(cal["metrics"]["train"]["r2"], 0.99)
        self.assertGreater(cal["metrics"]["validation"]["r2"], 0.99)
        self.assertIn("ci95", cal["fitted_params_uncertainty"])
        self.assertEqual(len(cal["residuals"]), len(obs))

        # 3. Applicability Domain Gate: in-domain vs unseen binder_chemistry vs +50% phr extrapolation
        domain = cal["applicability_domain"]

        in_dom = evaluate_applicability_domain(
            domain,
            {
                "features": {"temperature_C": 110.0, "binder_phr": 12.5, "moisture_pct": 0.28},
                "categorical": {"binder_chemistry": "PU_2K", "rubber_family": "EPDM"},
            },
            base_status=cal["status"],
        )
        self.assertTrue(in_dom["in_domain"], f"Expected in-domain, got {in_dom}")
        self.assertEqual(in_dom["calibration_status"], "VALIDATED_WITHIN_DOMAIN")

        ood_chem = evaluate_applicability_domain(
            domain,
            {
                "features": {"temperature_C": 110.0, "binder_phr": 12.5, "moisture_pct": 0.28},
                "categorical": {"binder_chemistry": "PU_1K_MOISTURE", "rubber_family": "EPDM"},
            },
            base_status=cal["status"],
        )
        self.assertFalse(ood_chem["in_domain"])
        self.assertEqual(ood_chem["calibration_status"], "OUT_OF_DOMAIN")
        self.assertTrue(any("binder_chemistry" in r for r in ood_chem["reasons"]))

        ood_phr = evaluate_applicability_domain(
            domain,
            {
                "features": {"temperature_C": 110.0, "binder_phr": 22.5, "moisture_pct": 0.28},
                "categorical": {"binder_chemistry": "PU_2K", "rubber_family": "EPDM"},
            },
            base_status=cal["status"],
        )
        self.assertFalse(ood_phr["in_domain"])
        self.assertEqual(ood_phr["calibration_status"], "OUT_OF_DOMAIN")
        self.assertTrue(any("binder_phr" in r for r in ood_phr["reasons"]))

    def test_catalyst_guardrail_rejected_in_calibration(self) -> None:
        from rubberlab.engines.calibration import fit_calibration

        obs = _make_synthetic_dsc_observations(seed=11)
        with self.assertRaises(RubberlabError) as ctx:
            fit_calibration(observations=obs, recommend_catalyst=True)
        self.assertEqual(ctx.exception.code, "FORBIDDEN_CATALYST_RECOMMENDATION")


class TestLabAndCalibrationRestAPI(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmp.name) / "rubberlab_api.db"
        sqlite_store.init_db(self.db_path)
        self.server = create_server(self.db_path, host="127.0.0.1", port=0)
        self.port = self.server.server_address[1]
        self.base_url = f"http://127.0.0.1:{self.port}"
        self._thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self._thread.start()

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self._thread.join(timeout=2)
        self._tmp.cleanup()

    def test_lab_tests_and_calibration_endpoints_round_trip(self) -> None:
        # 1. Create a laboratory test with inline MEASURED replicate results
        status, created = _http_json(
            f"{self.base_url}/api/v1/laboratory-tests",
            method="POST",
            payload={
                "batch_ref": "LAB-B1",
                "standard_code": "DSC_CURE",
                "method_edition": "ISO 11357-5",
                "operator": "Dr. Petrov",
                "conditioning_history": "23C / 50% RH / 24h",
                "results": [
                    {
                        "replicate_no": 1,
                        "specimen_location": "core",
                        "metric_name": "cure_rate_s",
                        "value_text": "0.0142",
                        "unit": "1/s",
                        "uncertainty_text": "0.0004",
                    },
                    {
                        "replicate_no": 2,
                        "specimen_location": "surface",
                        "metric_name": "cure_rate_s",
                        "value_text": "0.0148",
                        "unit": "1/s",
                        "uncertainty_text": "0.0004",
                    },
                ],
            },
        )
        self.assertEqual(status, 201, created)
        test_id = created["laboratory_test"]["test_id"]
        self.assertEqual(len(created["results"]), 2)
        self.assertTrue(all(r["epistemic_tag"] == "MEASURED" for r in created["results"]))

        # 2. Append another replicate via /api/v1/laboratory-tests/{id}/results
        status, appended = _http_json(
            f"{self.base_url}/api/v1/laboratory-tests/{test_id}/results",
            method="POST",
            payload={
                "replicate_no": 3,
                "specimen_location": "edge",
                "metric_name": "cure_rate_s",
                "value_text": "0.0145",
                "unit": "1/s",
            },
        )
        self.assertEqual(status, 201, appended)
        self.assertEqual(appended["result"]["epistemic_tag"], "MEASURED")

        # 3. List laboratory tests & results
        status, listed = _http_json(f"{self.base_url}/api/v1/laboratory-tests")
        self.assertEqual(status, 200, listed)
        self.assertGreaterEqual(listed["count"], 1)

        status, res_list = _http_json(f"{self.base_url}/api/v1/laboratory-tests/{test_id}/results")
        self.assertEqual(status, 200, res_list)
        self.assertEqual(res_list["count"], 3)

        # 4. Run calibration fit via POST /api/v1/calibration/fit
        obs = _make_synthetic_dsc_observations(seed=99)
        status, fit_resp = _http_json(
            f"{self.base_url}/api/v1/calibration/fit",
            method="POST",
            payload={
                "model_id": "pu-cure-kinetics-v1.0.0",
                "model_type": "dsc_arrhenius",
                "seed": 42,
                "observations": obs,
            },
        )
        self.assertEqual(status, 201, fit_resp)
        cal_run = fit_resp["calibration_run"]
        self.assertEqual(cal_run["status"], "VALIDATED_WITHIN_DOMAIN")
        cal_id = cal_run["cal_id"]

        # 5. Evaluate domain (in-domain vs out-of-domain)
        status, ood_resp = _http_json(
            f"{self.base_url}/api/v1/calibration/evaluate-domain",
            method="POST",
            payload={
                "cal_id": cal_id,
                "query": {
                    "features": {"temperature_C": 110.0, "binder_phr": 24.0, "moisture_pct": 0.3},
                    "categorical": {"binder_chemistry": "PU_1K_MOISTURE", "rubber_family": "EPDM"},
                },
            },
        )
        self.assertEqual(status, 200, ood_resp)
        self.assertEqual(ood_resp["evaluation"]["calibration_status"], "OUT_OF_DOMAIN")
        self.assertFalse(ood_resp["evaluation"]["in_domain"])

        # 6. List persisted calibration runs
        status, runs_resp = _http_json(f"{self.base_url}/api/v1/calibration/runs")
        self.assertEqual(status, 200, runs_resp)
        self.assertGreaterEqual(runs_resp["count"], 1)
        self.assertEqual(runs_resp["calibration_runs"][0]["cal_id"], cal_id)


if __name__ == "__main__":
    unittest.main()

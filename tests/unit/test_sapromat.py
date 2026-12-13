"""Unit tests for Engine 7 — Real Sapromat (Mechanics of Materials) & Innoflex Benchmarks."""

from __future__ import annotations

import unittest

from rubberlab.domain.errors import RubberlabError
from rubberlab.engines.sapromat import (
    CEMILUSTA_PRESSES,
    PROFILES,
    compute_press_machine_check,
    list_shopfloor_profiles,
    optimize_shopfloor_formula,
    simulate_shopfloor,
)


class TestSapromatEngine(unittest.TestCase):
    def test_all_six_innoflex_profiles_present(self) -> None:
        expected = {
            "slab_45_sbr",
            "slab_25_epdm",
            "livestock_mat_25",
            "lawn_grating_45",
            "edge_ramp_45",
            "design_vase_epdm",
        }
        self.assertEqual(set(PROFILES.keys()), expected)
        listed = list_shopfloor_profiles()
        self.assertEqual(len(listed["profiles"]), 6)
        for item in listed["profiles"]:
            self.assertIn(item["id"], expected)
            self.assertTrue(item["name_bg"])
            self.assertGreater(item["mold_l_mm"], 0)
            self.assertGreater(item["mold_w_mm"], 0)
            self.assertGreater(item["thickness_mm"], 0)
            self.assertIn("targets", item)

    def test_liters_to_kg_and_batch_yield_conversion(self) -> None:
        res = simulate_shopfloor(
            {
                "profile_id": "slab_45_sbr",
                "granule_sbr_kg": 68.0,
                "granule_epdm_kg": 0.0,
                "binder_liters": 6.2,
                "binder_density_kg_l": 1.10,
                "binder_type": "2K",
                "pigment_kg": 1.8,
                "filler_kg": 0.0,
                "moisture_level": "dry",
                "press_temp_c": 130.0,
                "press_pressure_bar": 160.0,
                "press_time_min": 17.0,
                "compare_times_min": [14, 17, 18],
            }
        )
        recipe = res["recipe_breakdown"]
        self.assertAlmostEqual(recipe["binder_kg"], 6.2 * 1.10, places=4)
        self.assertAlmostEqual(recipe["total_batch_kg"], 68.0 + 6.82 + 1.8, places=4)
        self.assertGreater(recipe["binder_wt_pct"], 5.0)
        self.assertGreater(res["production"]["piece_weight_kg"], 5.0)
        self.assertGreater(res["production"]["pieces_per_batch"], 1.0)
        self.assertGreater(res["production"]["eur_per_piece"], 0.0)
        self.assertEqual(len(res["time_comparison"]), 3)
        self.assertEqual([t["press_time_min"] for t in res["time_comparison"]], [14.0, 17.0, 18.0])
        # Epistemic tag must never be MEASURED
        self.assertNotEqual(res["epistemic_tag"], "MEASURED")
        self.assertGreaterEqual(len(res["citation_dois"]), 4)

    def test_monotonic_cure_and_tensile_vs_press_time(self) -> None:
        base = {
            "profile_id": "slab_45_sbr",
            "granule_sbr_kg": 68.0,
            "granule_epdm_kg": 0.0,
            "binder_liters": 6.5,
            "binder_type": "2K",
            "moisture_level": "dry",
            "press_temp_c": 122.0,
            "press_pressure_bar": 165.0,
        }
        r_short = simulate_shopfloor({**base, "press_time_min": 8.0, "compare_times_min": [8]})
        r_mid = simulate_shopfloor({**base, "press_time_min": 15.0, "compare_times_min": [15]})
        r_long = simulate_shopfloor({**base, "press_time_min": 22.0, "compare_times_min": [22]})

        self.assertLess(r_short["cure"]["alpha_core"], r_mid["cure"]["alpha_core"])
        self.assertLessEqual(r_mid["cure"]["alpha_core"], r_long["cure"]["alpha_core"])
        self.assertLess(
            r_short["sapromat"]["tensile_strength_mpa"],
            r_long["sapromat"]["tensile_strength_mpa"],
        )
        # Compression set improves (decreases) as core cures more completely
        self.assertGreater(
            r_short["sapromat"]["compression_set_pct"],
            r_long["sapromat"]["compression_set_pct"],
        )

    def test_monotonic_compaction_modulus_shore_and_permeability(self) -> None:
        base = {
            "profile_id": "slab_45_sbr",
            "granule_sbr_kg": 68.0,
            "granule_epdm_kg": 0.0,
            "binder_liters": 6.5,
            "binder_type": "2K",
            "moisture_level": "dry",
            "press_temp_c": 130.0,
            "press_time_min": 17.0,
            "compare_times_min": [17],
        }
        r_low = simulate_shopfloor({**base, "press_pressure_bar": 90.0})
        r_high = simulate_shopfloor({**base, "press_pressure_bar": 250.0})

        self.assertLess(
            r_low["sapromat"]["rho_compacted_kg_m3"],
            r_high["sapromat"]["rho_compacted_kg_m3"],
        )
        self.assertGreater(
            r_low["sapromat"]["open_porosity_pct"],
            r_high["sapromat"]["open_porosity_pct"],
        )
        self.assertLess(r_low["sapromat"]["E_eff_mpa"], r_high["sapromat"]["E_eff_mpa"])
        self.assertLess(r_low["sapromat"]["shore_a"], r_high["sapromat"]["shore_a"])
        self.assertGreater(
            r_low["sapromat"]["water_permeability_mm_s"],
            r_high["sapromat"]["water_permeability_mm_s"],
        )

    def test_moisture_co2_blister_and_filler_dilution_penalties(self) -> None:
        base = {
            "profile_id": "slab_45_sbr",
            "granule_sbr_kg": 68.0,
            "granule_epdm_kg": 0.0,
            "binder_liters": 6.5,
            "binder_type": "2K",
            "press_temp_c": 130.0,
            "press_pressure_bar": 170.0,
            "press_time_min": 17.0,
            "compare_times_min": [17],
        }
        r_dry = simulate_shopfloor({**base, "moisture_level": "dry"})
        r_wet = simulate_shopfloor({**base, "moisture_level": "wet"})
        self.assertGreater(
            r_dry["sapromat"]["tensile_strength_mpa"],
            r_wet["sapromat"]["tensile_strength_mpa"],
        )
        self.assertGreater(r_wet["cure"]["gamma_co2"], r_dry["cure"]["gamma_co2"])

        r_clean = simulate_shopfloor({**base, "moisture_level": "dry", "filler_kg": 0.0})
        r_diluted = simulate_shopfloor({**base, "moisture_level": "dry", "filler_kg": 14.0})
        self.assertGreater(
            r_clean["sapromat"]["tensile_strength_mpa"],
            r_diluted["sapromat"]["tensile_strength_mpa"],
        )

    def test_optimizer_finds_passing_recipe_and_enforces_catalyst_guardrail(self) -> None:
        opt = optimize_shopfloor_formula(
            {
                "profile_id": "slab_45_sbr",
                "moisture_level": "dry",
                "binder_type": "2K",
            }
        )
        self.assertEqual(opt["profile_id"], "slab_45_sbr")
        self.assertIn("best_recipe", opt)
        self.assertGreaterEqual(len(opt["pareto_alternatives"]), 1)
        best = opt["best_recipe"]
        self.assertGreaterEqual(best["sapromat_score"], 80.0)
        self.assertGreater(best["eur_per_piece"], 0.0)
        self.assertIn("evaluation", best)
        self.assertIn("press_time_min", best["inputs"])
        self.assertIn("binder_liters", best["inputs"])

        with self.assertRaises(RubberlabError) as ctx:
            optimize_shopfloor_formula({"profile_id": "slab_45_sbr", "recommend_catalyst": True})
        self.assertEqual(ctx.exception.code, "FORBIDDEN_CATALYST_RECOMMENDATION")

    def test_invalid_inputs_rejected(self) -> None:
        with self.assertRaises(RubberlabError):
            simulate_shopfloor({"profile_id": "slab_45_sbr", "granule_sbr_kg": 0.0, "granule_epdm_kg": 0.0})
        with self.assertRaises(RubberlabError):
            simulate_shopfloor({"profile_id": "unknown_profile_xyz"})
        with self.assertRaises(RubberlabError):
            simulate_shopfloor({"profile_id": "slab_45_sbr", "binder_liters": -1.0})

    def test_shopfloor_http_endpoints(self) -> None:
        import json
        import tempfile
        import threading
        import urllib.error
        import urllib.request
        from pathlib import Path
        from rubberlab.store import sqlite_store
        from rubberlab.web.server import create_server

        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "test_sf.sqlite3"
            sqlite_store.init_db(db_path)
            srv = create_server(db_path, host="127.0.0.1", port=0)
            port = srv.server_address[1]
            t = threading.Thread(target=srv.serve_forever, daemon=True)
            t.start()
            try:
                base = f"http://127.0.0.1:{port}"
                with urllib.request.urlopen(f"{base}/api/v1/shopfloor/profiles", timeout=5) as resp:
                    self.assertEqual(resp.status, 200)
                    data = json.loads(resp.read().decode("utf-8"))
                    self.assertTrue(data["ok"])
                    self.assertEqual(len(data["profiles"]), 6)

                req = urllib.request.Request(
                    f"{base}/api/v1/shopfloor/simulate",
                    data=json.dumps({"profile_id": "slab_45_sbr", "compare_times_min": [14, 17, 18]}).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=10) as resp:
                    self.assertEqual(resp.status, 200)
                    sim = json.loads(resp.read().decode("utf-8"))
                    self.assertTrue(sim["ok"])
                    self.assertEqual(len(sim["time_comparison"]), 3)
                    self.assertIn("shore_a", sim["sapromat"])

                opt_req = urllib.request.Request(
                    f"{base}/api/v1/shopfloor/optimize",
                    data=json.dumps({"profile_id": "slab_25_epdm"}).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(opt_req, timeout=15) as resp:
                    self.assertEqual(resp.status, 200)
                    opt = json.loads(resp.read().decode("utf-8"))
                    self.assertTrue(opt["ok"])
                    self.assertIn("best_recipe", opt)

                bad_req = urllib.request.Request(
                    f"{base}/api/v1/shopfloor/simulate",
                    data=json.dumps({"profile_id": "slab_45_sbr", "binder_liters": -5}).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with self.assertRaises(urllib.error.HTTPError) as herr:
                    urllib.request.urlopen(bad_req, timeout=5)
                self.assertEqual(herr.exception.code, 400)
            finally:
                srv.shutdown()
                srv.server_close()
                t.join(timeout=3)

    def test_all_nine_cemilusta_presses_and_physical_coupling(self) -> None:
        expected_presses = {
            "ssp_125_t",
            "ssp_180_t",
            "formmatic_160_7",
            "formmatic_230_10",
            "ssp_60",
            "ssp_80",
            "ssp_110",
            "ssp_140",
            "ssp_80_prm",
        }
        self.assertEqual(set(CEMILUSTA_PRESSES.keys()), expected_presses)
        listed = list_shopfloor_profiles()
        self.assertEqual(len(listed["presses"]), 9)

        # SSP-80: 2500x1300 useful fits 10x 500x500; partial 4 molds gives higher specific pressure than 10 molds
        c4 = compute_press_machine_check("ssp_80", 500.0, 500.0, 45.0, 4, 18.0, 150.0)
        c10 = compute_press_machine_check("ssp_80", 500.0, 500.0, 45.0, 10, 18.0, 150.0)
        self.assertEqual(c4["max_molds_fit"], 10)
        self.assertTrue(c4["fits_platen"])
        self.assertGreater(c4["actual_specific_kg_cm2"], c10["actual_specific_kg_cm2"])
        self.assertLess(c10["kwh_per_piece"], c4["kwh_per_piece"])

        # SSP-125T vs SSP-80 simulation produces higher compaction & modulus at 1 mold 500x500
        sim_80 = simulate_shopfloor(
            {"profile_id": "slab_45_sbr", "press_machine_id": "ssp_80", "molds_per_cycle": 10, "compare_times_min": [17]}
        )
        sim_125 = simulate_shopfloor(
            {"profile_id": "slab_45_sbr", "press_machine_id": "ssp_125_t", "molds_per_cycle": 1, "compare_times_min": [17]}
        )
        self.assertGreater(
            sim_125["sapromat"]["rho_compacted_kg_m3"],
            sim_80["sapromat"]["rho_compacted_kg_m3"],
        )
        self.assertTrue(sim_125["press_machine"]["fits_platen"])

        # Oversize check: 2 molds on SSP-125T (500x500 platen) fails platen fit
        c_over = compute_press_machine_check("ssp_125_t", 500.0, 500.0, 45.0, 2, 17.0, 150.0)
        self.assertFalse(c_over["fits_platen"])
        self.assertEqual(c_over["status"], "FAIL")

        # Cold press SSP-80 PRM warns and stays cold (under-cured vs hot press)
        sim_cold = simulate_shopfloor(
            {"profile_id": "slab_45_sbr", "press_machine_id": "ssp_80_prm", "molds_per_cycle": 4, "compare_times_min": [17]}
        )
        self.assertFalse(sim_cold["press_machine"]["hot_press"])
        self.assertEqual(sim_cold["press_machine"]["status"], "WARN")
        self.assertLess(sim_cold["cure"]["alpha_core"], sim_80["cure"]["alpha_core"])


if __name__ == "__main__":
    unittest.main()

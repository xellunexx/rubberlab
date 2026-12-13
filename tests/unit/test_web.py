import http.client
import json
import sqlite3
import tempfile
import threading
import unittest
from decimal import Decimal
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from rubberlab.store import sqlite_store
from rubberlab.web.server import MAX_BODY_BYTES, create_server


class TestRubberlabWebV1Hardened(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name)
        self.db = self.dir / "web.db"
        sqlite_store.init_db(self.db)
        self.server = create_server(self.db, host="127.0.0.1", port=0)
        self.port = self.server.server_address[1]
        self.base = f"http://127.0.0.1:{self.port}"
        self._thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self._thread.start()
        self.addCleanup(self._stop_server)

    def _stop_server(self):
        self.server.shutdown()
        self.server.server_close()
        self._thread.join(timeout=5)

    def _req(self, method: str, path: str, payload=None):
        data = None
        headers = {}
        if payload is not None:
            data = json.dumps(payload).encode("utf-8")
            headers["Content-Type"] = "application/json"
        req = Request(self.base + path, data=data, headers=headers, method=method)
        try:
            with urlopen(req, timeout=10) as resp:
                raw = resp.read()
                return resp.status, raw, json.loads(raw.decode("utf-8"), parse_float=Decimal, parse_int=Decimal)
        except HTTPError as exc:
            raw = exc.read()
            return exc.code, raw, json.loads(raw.decode("utf-8"), parse_float=Decimal, parse_int=Decimal)

    def test_static_path_traversal_blocked_404(self):
        # Use raw http.client so urllib does not normalize '..'
        for bad_path in (
            "/static/..%2F..%2Frubberlab.db",
            "/static/../../server.py",
            "/static/..%5C..%5Cserver.py",
            "/static/nested/../../../server.py",
        ):
            with self.subTest(bad_path=bad_path):
                conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
                try:
                    conn.request("GET", bad_path)
                    resp = conn.getresponse()
                    raw = resp.read()
                    self.assertEqual(resp.status, 404)
                    self.assertNotIn(b"RubberlabRequestHandler", raw)
                finally:
                    conn.close()

    def test_oversized_json_body_rejected_413(self):
        oversized = b'{"x":"' + (b"a" * (MAX_BODY_BYTES + 1024)) + b'"}'
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            conn.request(
                "POST",
                "/api/v1/formulations",
                body=oversized,
                headers={"Content-Type": "application/json", "Content-Length": str(len(oversized))},
            )
            resp = conn.getresponse()
            body = json.loads(resp.read().decode("utf-8"))
            self.assertEqual(resp.status, 413)
            self.assertIs(body["ok"], False)
            self.assertEqual(body["error"]["code"], "PAYLOAD_TOO_LARGE")
        finally:
            conn.close()

    def test_concurrent_detail_snapshot_atomicity_under_revise(self):
        status, _, _ = self._req("POST", "/api/v1/import-reference")
        self.assertEqual(status, 201)

        errors: list[str] = []
        stop_flag = threading.Event()

        def writer():
            for i in range(1, 12):
                st, _, res = self._req(
                    "POST",
                    "/api/v1/formulations/RL-EPDM-SBR-001/revise",
                    {"sets": [f"PU_BINDER={10 + i}kg"], "reason": f"concurrent trial {i}"},
                )
                if st != 201:
                    errors.append(f"writer rev {i}: status={st} res={res}")
                    break
            stop_flag.set()

        def reader():
            while not stop_flag.is_set():
                st, _, detail = self._req("GET", "/api/v1/formulations/RL-EPDM-SBR-001")
                if st != 200:
                    errors.append(f"reader status={st} detail={detail}")
                    break
                f_rev = detail["formulation"]["revision"]
                revs = detail["revisions"]
                if not revs or revs[-1]["revision"] != f_rev:
                    errors.append(f"snapshot tear: formulation.revision={f_rev} vs revisions[-1]={revs[-1]}")
                    break
                if detail["formulation"]["calculated"]["total_mass_kg"] != revs[-1]["total_mass_kg"]:
                    errors.append("snapshot tear: total_mass_kg mismatch between formulation and revisions")
                    break

        t_write = threading.Thread(target=writer)
        t_read = threading.Thread(target=reader)
        t_write.start()
        t_read.start()
        t_write.join(timeout=15)
        t_read.join(timeout=15)
        self.assertEqual(errors, [])

    def test_list_formulations_surfaces_history_inconsistent(self):
        # Insert an orphan formulation header without revisions or audit events
        con = sqlite3.connect(str(self.db))
        try:
            con.execute(
                "INSERT INTO formulation (formulation_id, schema_version, created_at) VALUES ('CORRUPT-001', '1.0', '2026-12-13T19:00:00+02:00')"
            )
            con.commit()
        finally:
            con.close()

        st, _, listed = self._req("GET", "/api/v1/formulations")
        self.assertEqual(st, 200)
        self.assertTrue(listed["has_inconsistent_history"])
        self.assertIn("CORRUPT-001", listed["inconsistent_formulation_ids"])
        corrupt = [f for f in listed["formulations"] if f["formulation_id"] == "CORRUPT-001"][0]
        self.assertEqual(corrupt["history_status"], "INCONSISTENT")
        self.assertEqual(corrupt["history_error"], "HISTORY_INCONSISTENT")
        self.assertIsNone(corrupt["latest_revision"])

    def test_v1_science_compatibility_properties_inspections_and_trace(self):
        # Science endpoints auto-seed 16 PubChem CIDs + 23 OpenAlex DOIs
        st, _, subs = self._req("GET", "/api/v1/science/substances")
        self.assertEqual(st, 200)
        self.assertEqual(subs["count"], 16)

        st, _, cits = self._req("GET", "/api/v1/science/citations")
        self.assertEqual(st, 200)
        self.assertEqual(cits["count"], 23)

        # Compatibility guardrails
        st, _, err_cat = self._req(
            "POST",
            "/api/v1/compatibility/evaluate",
            {"families": ["EPDM", "PU_BINDER"], "binder_system_type": "PU_2K_NCO_OH", "recommend_catalyst": True},
        )
        self.assertEqual(st, 400)
        self.assertEqual(err_cat["error"]["code"], "FORBIDDEN_CATALYST_RECOMMENDATION")

        st, _, err_tpu = self._req(
            "POST",
            "/api/v1/compatibility/evaluate",
            {"families": ["EPDM", "TPU"], "binder_system_type": "PU_2K_NCO_OH", "process_route": "PU_REACTIVE"},
        )
        self.assertEqual(st, 400)
        self.assertEqual(err_tpu["error"]["code"], "WRONG_PROCESS_ROUTE")

        st, _, compat = self._req(
            "POST",
            "/api/v1/compatibility/evaluate",
            {"families": ["EPDM", "PU_BINDER"], "binder_system_type": "PU_2K_NCO_OH", "moisture_pct": "1.2", "has_sds": False},
        )
        self.assertEqual(st, 200)
        self.assertEqual(compat["verdict"], "HAZARD_BLOCKED")

        # Document -> Grade -> Lot -> Material Property -> Incoming Inspection -> Formulation -> Trace
        tds_file = self.dir / "tds_epdm.pdf"
        tds_file.write_bytes(b"epdm tds pdf")
        st, _, _ = self._req(
            "POST",
            "/api/v1/documents",
            {
                "doc_id": "DOC-1",
                "type": "TDS",
                "supplier": "NordicRubber",
                "title": "EPDM 1-4mm TDS",
                "revision": "2.0",
                "file_path": str(tds_file),
            },
        )
        self.assertEqual(st, 201)

        st, _, _ = self._req(
            "POST",
            "/api/v1/grades",
            {
                "grade_id": "GR-EPDM-1",
                "family": "EPDM",
                "supplier": "NordicRubber",
                "grade_code": "NR-14",
                "tds_doc_id": "DOC-1",
            },
        )
        self.assertEqual(st, 201)

        st, _, _ = self._req(
            "POST",
            "/api/v1/lots",
            {"lot_id": "LOT-EPDM-1", "grade_id": "GR-EPDM-1", "supplier_lot": "B-2026-01"},
        )
        self.assertEqual(st, 201)

        # MEASURED without source_document_id rejected
        st, _, prop_err = self._req(
            "POST",
            "/api/v1/material-properties",
            {
                "property_value_id": "MP-BAD",
                "grade_id": "GR-EPDM-1",
                "property_name": "true_density_kg_m3",
                "value_text": "1160",
                "unit": "kg/m3",
                "source_type": "MEASURED",
                "source_document_id": "",
            },
        )
        self.assertEqual(st, 400)
        self.assertEqual(prop_err["error"]["code"], "MISSING_SOURCE_DOCUMENT")

        # Valid material property + incoming inspection
        st, _, prop_ok = self._req(
            "POST",
            "/api/v1/material-properties",
            {
                "property_value_id": "MP-1",
                "grade_id": "GR-EPDM-1",
                "property_name": "true_density_kg_m3",
                "value_text": "1160",
                "unit": "kg/m3",
                "source_type": "MEASURED",
                "source_document_id": "DOC-1",
                "test_method": "ISO 1183",
            },
        )
        self.assertEqual(st, 201)
        self.assertEqual(prop_ok["property_value_id"], "MP-1")

        st, _, insp_ok = self._req(
            "POST",
            "/api/v1/incoming-inspections",
            {
                "inspection_id": "INSP-01",
                "lot_id": "LOT-EPDM-1",
                "moisture_pct": "0.28",
                "bulk_density_kg_m3": "495",
                "true_density_kg_m3": "1160",
                "psd": {"d10_mm": "1.2", "d50_mm": "2.4", "d90_mm": "3.7"},
                "disposition": "PASS",
            },
        )
        self.assertEqual(st, 201)
        self.assertEqual(insp_ok["inspection_id"], "INSP-01")

        # Link grade & lot into formulation revision
        st, _, _ = self._req("POST", "/api/v1/import-reference")
        self.assertEqual(st, 201)
        st, _, _ = self._req(
            "POST",
            "/api/v1/formulations/RL-EPDM-SBR-001/revise",
            {
                "grades": ["EPDM=GR-EPDM-1"],
                "lots": ["EPDM=LOT-EPDM-1"],
                "reason": "Link traceable EPDM lot",
            },
        )
        self.assertEqual(st, 201)

        # Turn 7 trace endpoints
        st, _, tr_doc = self._req("GET", "/api/v1/trace/document/DOC-1")
        self.assertEqual(st, 200)
        self.assertEqual(len(tr_doc["grades"]), 1)
        self.assertEqual(len(tr_doc["where_used"]), 1)
        self.assertEqual(tr_doc["where_used"][0]["formulation_id"], "RL-EPDM-SBR-001")

        st, _, tr_lot = self._req("GET", "/api/v1/trace/lot/LOT-EPDM-1")
        self.assertEqual(st, 200)
        self.assertEqual(len(tr_lot["incoming_inspections"]), 1)
        self.assertEqual(len(tr_lot["where_used"]), 1)

        st, _, tr_form = self._req("GET", "/api/v1/trace/formulation/RL-EPDM-SBR-001")
        self.assertEqual(st, 200)
        self.assertIn("GR-EPDM-1", tr_form["grade_ids"])
        self.assertIn("LOT-EPDM-1", tr_form["lot_ids"])
        self.assertEqual(len(tr_form["documents"]), 1)

    def test_legacy_api_aliases_remain_compatible(self):
        st, _, meta = self._req("GET", "/api/meta")
        self.assertEqual(st, 200)
        self.assertIn("operating_modes", meta)

        st, _, imp = self._req("POST", "/api/import-reference")
        self.assertEqual(st, 201)
        self.assertEqual(imp["formulation_id"], "RL-EPDM-SBR-001")

        st, _, detail = self._req("GET", "/api/formulations/RL-EPDM-SBR-001")
        self.assertEqual(st, 200)
        self.assertEqual(detail["production_readiness"], "BLOCKED")
        self.assertEqual(detail["formulation"]["calculated"]["binder_phr"], Decimal("10"))

        st, _, reg = self._req("GET", "/api/registry")
        self.assertEqual(st, 200)
        self.assertIn("documents", reg)

        st, _, ver = self._req("GET", "/api/verify-documents")
        self.assertEqual(st, 200)
        self.assertIn("counts", ver)

        st, _, aud = self._req("GET", "/api/audit")
        self.assertEqual(st, 200)
        self.assertIn("events", aud)

    def test_static_bulgarian_lab_ui_and_zero_jarvis_references(self):
        for path, needle in (
            ("/", "EPDM 40mm 1K детска плоча".encode("utf-8")),
            ("/", "ИЛЮСТРАТИВНО".encode("utf-8")),
            ("/", b'data-mode="EXPLORATION"'),
            ("/", b'lang="bg"'),
            ("/static/styles.css", b"--bg:"),
            ("/static/app.js", b"PRESETS"),
            ("/static/process2d.js", b"renderProcess2D"),
            ("/static/process.js", b"RubberlabProcess"),
        ):
            with self.subTest(path=path):
                with urlopen(self.base + path, timeout=10) as resp:
                    self.assertEqual(resp.status, 200)
                    body = resp.read()
                    self.assertIn(needle, body)
                    self.assertNotIn(b"jarvis", body.lower())


if __name__ == "__main__":
    unittest.main()

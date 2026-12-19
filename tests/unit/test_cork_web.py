import json
import os
import socket
import sqlite3
import threading
from unittest import mock
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from rubberlab.cork import evidence, ledger
from rubberlab.store import sqlite_store
from rubberlab.web.server import create_server
from tests.unit.test_cork_ledger import CorkCase, value

ROUTES = ("/api/v1/cork/ledger", "/api/v1/cork/candidates")


class TestCorkWeb(CorkCase):
    def setUp(self):
        super().setUp()
        self.server = create_server(self.db, port=0)
        thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 5)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def ask(self, path, method="GET"):
        request = Request(f"http://127.0.0.1:{self.server.server_address[1]}{path}", data=b"{}" if method != "GET" else None, method=method)
        try:
            with urlopen(request, timeout=10) as answer:
                return answer.status, json.loads(answer.read())
        except HTTPError as exc:
            return exc.code, json.loads(exc.read())

    def get(self, path):
        status, body = self.ask(path)
        self.assertEqual((status, body["ok"]), (200, True), body)
        return body

    def judged(self, verdict="ACCEPT", **changes):
        entry = self.propose(**changes)
        ledger.verdict(self.db, "cork-judge", {"entry_id": entry, "verdict": verdict, "reason": "Checked against the quote."})
        return entry

    def test_flag_off_hides_both_routes_and_nothing_else(self):
        for flag in ("0", ""):
            with self.subTest(flag), mock.patch.dict(os.environ, {"RUBBERLAB_ENABLE_CORK": flag}):
                for path in ROUTES:
                    status, body = self.ask(path)
                    self.assertEqual((status, body["error"]["code"]), (404, "CORK_DISABLED"))
                self.get("/api/v1/formulations")

    def test_meta_tells_a_page_whether_the_flag_is_on(self):
        self.assertIs(self.get("/api/v1/meta")["cork_enabled"], True)
        with mock.patch.dict(os.environ, {"RUBBERLAB_ENABLE_CORK": "0"}):
            self.assertIs(self.get("/api/v1/meta")["cork_enabled"], False)

    def test_refused_post_with_a_body_always_gets_its_answer(self):
        for path in ("/api/v1/nothing", "/nothing"):
            with self.subTest(path):
                self.assertEqual({self.ask(path, "POST")[0] for _ in range(300)}, {404})

    def test_body_that_never_comes_delays_no_answer(self):
        for length in ("100", "9" * 5000):
            with self.subTest(len(length)), socket.create_connection(self.server.server_address, timeout=0.8) as con:
                con.sendall(f"POST /api/v1/nothing HTTP/1.1\r\nHost: x\r\nContent-Length: {length}\r\n\r\n".encode())
                self.assertIn(b" 404 ", con.recv(200))

    def test_ledger_shows_accepted_entries_only(self):
        accepted = self.judged()
        self.judged("REJECT")
        self.judged("NEEDS_EVIDENCE")
        self.propose()
        entries = self.get(ROUTES[0])["entries"]
        self.assertEqual([e["entry_id"] for e in entries], [accepted])
        self.assertEqual(entries[0]["why_failed"], "Cork does not bond to the TPU between layers.")
        source = entries[0]["values"][0]["evidence"]
        self.assertEqual(source["kind"], "LITERATURE")
        self.assertTrue(source["url"].startswith("https://doi.org/") and source["quote"])

    def test_literature_is_never_measured(self):
        self.judged()
        for path in ROUTES:
            text = json.dumps(self.get(path), ensure_ascii=False)
            self.assertNotIn("MEASURED", text)
            self.assertNotIn("измерен", text.lower())

        result = self.lab_result()
        own = {"evidence_id": "L1", "kind": "LAB_RESULT", "laboratory_result_id": result}
        self.judged(
            result="Elongation across the layers was 35.9 % in B03. Our C9-1 reached 155 %.",
            values=[value(), value(value_text="155", epistemic_tag="MEASURED", evidence_id="L1")],
            new_evidence=[own],
        )
        values = [v for e in self.get(ROUTES[0])["entries"] for v in e["values"]]
        self.assertEqual(
            sorted((v["epistemic_tag"], v["evidence"]["kind"]) for v in values),
            [("MEASURED", "LAB_RESULT"), ("PREDICTED", "LITERATURE"), ("PREDICTED", "LITERATURE")],
        )

    def test_candidates_come_with_targets_facts_and_their_sources(self):
        body = self.get(ROUTES[1])
        pack = evidence.load_pack()
        self.assertEqual([(c["candidate_id"], c["binder_family"], c["chemistry"]) for c in body["candidates"]], [(c["id"], c["family"], c["chemistry"]) for c in pack["candidates"]])
        self.assertEqual((body["cork_floor"], body["targets"], body["process_facts"]), (pack["cork_floor"], pack["targets"], pack["process_facts"]))
        sources = {s["evidence_id"]: s for s in body["literature"]}
        self.assertEqual({s["kind"] for s in sources.values()}, {"LITERATURE"})
        self.assertTrue(all(s["url"] and s["quote"] and s["context"] and s["read_level"] for s in sources.values()))
        self.assertLessEqual({b for t in body["targets"].values() for b in t["benchmarks"]}, set(sources))

    def test_evidence_of_a_proposal_is_not_among_the_reviewed_sources(self):
        before = self.get(ROUTES[1])
        own = {"evidence_id": "L1", "kind": "LAB_RESULT", "laboratory_result_id": self.lab_result()}
        self.propose(new_evidence=[own])
        con = sqlite3.connect(self.db)
        con.execute(
            "INSERT INTO cork_evidence (evidence_id, kind, url, quote, read_level, accessed_at)"
            " VALUES ('X1', 'LITERATURE', 'https://doi.org/10.1/x', 'not reviewed yet', 'ABSTRACT', '2026-12-19')"
        )
        con.commit()
        con.close()
        self.assertEqual(self.get(ROUTES[1]), before)

        pack = evidence.load_pack()
        pack["benchmarks"].append({**pack["benchmarks"][0], "id": "X1"})  # the pack takes the same id later
        with mock.patch.object(evidence, "load_pack", return_value=pack):
            self.assertEqual(self.get(ROUTES[1]), before)

    def test_routes_only_read(self):
        self.judged()

        def dump():
            con = sqlite3.connect(self.db)
            try:
                return list(con.iterdump())
            finally:
                con.close()

        before = dump()
        for path in ROUTES:
            self.get(path)
            self.assertEqual(self.ask(path, "POST")[0], 404)
        self.assertEqual(dump(), before)

    def test_database_without_tables_or_seed(self):
        self.server.db_path = self.db.with_name("missing.db")
        for path in ROUTES:
            status, body = self.ask(path)
            self.assertEqual((status, body["error"]["code"]), (503, "DB_NOT_INITIALIZED"))
        sqlite_store.init_db(self.server.db_path)
        self.assertEqual(self.get(ROUTES[0])["entries"], [])
        self.assertEqual((self.get(ROUTES[1])["candidates"], self.get(ROUTES[1])["literature"]), ([], []))

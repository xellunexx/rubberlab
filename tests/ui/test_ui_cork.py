"""The cork tab in a real browser. Run: python -X utf8 tests/ui/test_ui_cork.py"""

import json
import os
import sys
import threading
import unittest
from functools import partial
from pathlib import Path
from unittest import mock
from urllib.parse import urlparse

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from playwright.sync_api import expect, sync_playwright  # noqa: E402

from rubberlab.cork import evidence, ledger  # noqa: E402
from rubberlab.web.server import create_server  # noqa: E402
from tests.unit.test_cork_ledger import CorkCase, setting, value  # noqa: E402

LEDGER, CANDIDATES = "/api/v1/cork/ledger", "/api/v1/cork/candidates"
VIEWS = ("TRIED", "FAILED", "NEXT", "IDEA", "TARGETS")
MARKUP = '<img src="x" onerror="window.hacked=true"><script>window.hacked=true</script>'
# The page decides by these, so a poisoned text there only means "unknown".
CODES = {"view", "kind", "epistemic_tag", "candidate_id", "evidence_id", "url", "source", "benchmarks"}
FRAME = "document.querySelector('.cork-figure svg').innerHTML"
# Windows may hand out a port that Chromium refuses to open.
BLOCKED_PORTS = "1719,1720,1723,2049,3659,4045,4190,5060,5061,6000,6566,6665,6666,6667,6668,6669,6679,6697,10080"


def poisoned(x, key=""):
    if isinstance(x, dict):
        return {k: poisoned(v, k) for k, v in x.items()}
    if isinstance(x, list):
        return [poisoned(v, key) for v in x]
    return x + MARKUP if isinstance(x, str) and key not in CODES else x


def full(body):
    """The first entry with every part an entry can have."""
    entry = body["entries"][0]
    row = entry["values"][0]
    row["evidence"]["context"] = "Printed TPU"
    entry.update({f: f"Words of {f}." for f in ("hypothesis", "tried", "result", "why_failed", "next_step", "idea")})
    entry.update(open_questions=["Which binder?"], supersedes="L-OLD")
    entry["number_labels"] = {"result": [{"number": "35.9 %", "labels": ["PREDICTED, B03: elong, %"]}]}
    entry["settings"] = [setting("press_time", "20", "min"), setting("press_pressure", "5", "MPa", "C9-1")]
    entry["values"] += [
        {**row, "value_text": "50", "epistemic_tag": "CALCULATED", "calculation": "35.9 + 14.1"},
        {**row, "value_text": None, "epistemic_tag": "UNKNOWN", "evidence": None},
        {**row, "epistemic_tag": "ILLUSTRATIVE"},
    ]
    return body


def texts(locator):
    return [" ".join(x.split()) for x in locator.all_text_contents()]


class TestCorkTab(CorkCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        playwright = sync_playwright().start()
        cls.addClassCleanup(playwright.stop)
        cls.browser = playwright.chromium.launch(args=[f"--explicitly-allowed-ports={BLOCKED_PORTS}"])
        cls.addClassCleanup(cls.browser.close)

    def setUp(self):
        super().setUp()
        self.server = create_server(self.db, port=0)
        thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 5)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.problems = []

    def tearDown(self):
        self.assertEqual(self.problems, [])
        super().tearDown()

    def judged(self, verdict="ACCEPT", **changes):
        entry = self.propose(**changes)
        ledger.verdict(self.db, "cork-judge", {"entry_id": entry, "verdict": verdict, "reason": "Checked against the quote."})
        return entry

    def own_measurement(self):
        return self.judged(
            result="Elongation across the layers was 35.9 % in B03. Our C9-1 reached 155 %.",
            values=[value(), value(value_text="155", epistemic_tag="MEASURED", evidence_id="L1")],
            new_evidence=[{"evidence_id": "L1", "kind": "LAB_RESULT", "laboratory_result_id": self.lab_result()}],
        )

    def open(self, width=1440, height=900, routes=None, tab=True, clock=False, motion="reduce"):
        """A page with the cork tab in front. `routes` replaces answers: {path: function of the real body, or a status}."""
        ctx = self.browser.new_context(viewport={"width": width, "height": height}, locale="bg-BG", reduced_motion=motion)
        self.addCleanup(ctx.close)
        page = ctx.new_page()
        page.set_default_timeout(8000)
        self.requests = []
        page.on("request", lambda r: self.requests.append(r.url))
        page.on("pageerror", lambda e: self.problems.append(f"page error: {e}"))
        page.on("console", lambda m: self.problems.append(f"console: {m.text}") if m.type == "error" else None)
        if clock:
            page.clock.install()
        for path, change in (routes or {}).items():
            page.route(f"**{path}", partial(self.answer, change))
        page.goto(f"http://127.0.0.1:{self.server.server_address[1]}/")
        if tab:
            self.tab(page)
            page.wait_for_selector("#tab-cork .cork-views")
        return page

    @staticmethod
    def answer(change, route):
        if isinstance(change, int):
            route.fulfill(status=change, json={"ok": False, "error": {"code": "DB_BUSY", "message": f"Busy {MARKUP}"}})
        else:
            route.fulfill(json=change(route.fetch().json()))

    def hold(self, page, path):
        """Keeps the next answer back."""
        held = []
        page.route(f"**{path}", lambda route: held.append(route), times=1)
        return held

    def tab(self, page, name="cork"):
        page.click(f'.tab[data-tab="{name}"]')

    def view(self, page, name):
        page.click(f'#tab-cork .cork-views [data-view="{name}"]')
        return page.locator("#cork-list")

    def details(self, page):
        for summary in page.locator("#cork-list summary").all():
            summary.click()

    def chosen(self, page):
        return page.evaluate("document.querySelector('.cork-views [aria-selected=\"true\"]').dataset.view")

    # The switch

    def test_flag_off_hides_the_tab_and_asks_for_nothing(self):
        with mock.patch.dict(os.environ, {"RUBBERLAB_ENABLE_CORK": "0"}):
            page = self.open(tab=False)
            page.wait_for_function("document.getElementById('db-pill').textContent.includes('.db')")
            expect(page.locator('.tab[data-tab="cork"]')).to_be_hidden()
            expect(page.locator('.tab[data-tab="audit"]')).to_be_visible()
        self.assertFalse([u for u in self.requests if "/cork/" in u])

    def test_the_tab_stays_hidden_when_the_server_does_not_say(self):
        page = self.open(routes={"/api/v1/meta": 503}, tab=False)
        page.wait_for_load_state("networkidle")
        expect(page.locator('.tab[data-tab="cork"]')).to_be_hidden()
        self.problems.clear()  # the browser itself reports the 503

    def test_the_other_tabs_do_not_show_the_cork_panel(self):
        page = self.open()
        self.tab(page, "audit")
        expect(page.locator("#tab-cork")).to_be_hidden()

    # What an entry shows

    def test_only_accepted_entries_under_their_view(self):
        self.judged()
        self.judged(view="IDEA", idea="Press a sheet instead of printing it.")
        self.judged(view="IDEA", idea="Dry the cork first.", candidate_id="C1")
        self.judged(view="IDEA", idea="Grind the cork finer.", candidate_id="C1")
        self.judged("REJECT", hypothesis="This one was rejected.")
        self.propose(hypothesis="This one waits for the judge.")
        page = self.open()
        self.assertEqual(texts(page.locator(".cork-views button")), ["Опитано 0", "Защо не сработи 1", "Следва 0", "Идеи 3", "Цели и източници"])
        self.assertEqual(texts(self.view(page, "FAILED").locator("h3")), ["C9 TPU"])
        ideas = self.view(page, "IDEA").locator(".cork-candidate")
        self.assertEqual(texts(ideas.locator("h3")), ["C1 PU 1K", "C9 TPU"])
        expect(ideas.nth(0)).to_contain_text("Dry the cork first.")
        expect(ideas.nth(0)).to_contain_text("Grind the cork finer.")
        expect(ideas.nth(1)).to_contain_text("Press a sheet instead of printing it.")
        expect(self.view(page, "TRIED")).to_contain_text("Още няма приет запис")
        html = page.content()
        self.assertNotIn("This one was rejected.", html)
        self.assertNotIn("This one waits for the judge.", html)

    def test_every_part_of_an_entry(self):
        self.judged()
        page = self.open(routes={LEDGER: full})
        entry = self.view(page, "FAILED").locator(".cork-entry")
        self.details(page)
        self.assertEqual(
            texts(entry.locator("> div")),
            [
                "ХипотезаWords of hypothesis.",
                "ОпитаноWords of tried.",
                "РезултатWords of result.",
                "Защо не сработиWords of why_failed.",
                "Следваща стъпкаWords of next_step.",
                "ИдеяWords of idea.",
                "Отворени въпросиWhich binder?",
            ],
        )
        self.assertEqual(
            texts(entry.locator("tbody tr")),
            [
                "УдължениеPrinted TPU35.9 %ПРОГНОЗАB03",
                "УдължениеPrinted TPU50 %= 35.9 + 14.1ИЗЧИСЛЕНОB03",
                "УдължениенеизвестноНЕИЗВЕСТНО—",
                "УдължениеPrinted TPU35.9 %ИЛЮСТРАТИВНОB03",
            ],
        )
        self.assertEqual(entry.locator(".ep-measured").count(), 0)
        for words in (
            "press_time: 20 min (планирано)",
            "press_pressure: 5 MPa (използвано в партида C9-1)",
            "35.9 %: ПРОГНОЗА, B03: elong, %",
            "Съдия: cork-judge",
            "Checked against the quote.",
            "поправя L-OLD",
            "Автор: cork-chemist",
        ):
            expect(entry).to_contain_text(words)

    def test_the_kind_of_each_number_is_in_bulgarian(self):
        self.judged(
            view="NEXT",
            next_step="Press a sheet at 165 °C and stretch it to the target of 150 %.",
            settings=[setting()],
        )
        page = self.open()
        self.view(page, "NEXT")
        self.details(page)
        expect(page.locator("#cork-list")).to_contain_text("наша планирана настройка: press_temperature, °C")
        expect(page.locator("#cork-list")).to_contain_text("без ред със стойност")
        self.assertNotRegex(page.locator("#cork-list").inner_text(), "our planned|no value row|PREDICTED")

    def test_long_text_opens_and_closes(self):
        self.judged(tried="Others printed it. " * 60)
        page = self.open()
        self.view(page, "FAILED")
        text = page.locator(".cork-entry p", has_text="Others printed it.")
        low = text.bounding_box()["height"]
        page.get_by_role("button", name="Покажи целия текст").click()
        self.assertGreater(text.bounding_box()["height"], low)
        page.get_by_role("button", name="Свий текста").click()
        self.assertEqual(text.bounding_box()["height"], low)

    def test_the_words_above_a_view_fit_any_entry(self):
        page = self.open()
        for name, lead in (
            ("TRIED", "Опити на други или наши."),
            ("FAILED", "Какво се е провалило и защо."),
            ("NEXT", "Планирани опити."),
            ("IDEA", "Идеи, а не доказани решения."),
            ("TARGETS", "Целите са наши допускания"),
        ):
            expect(self.view(page, name).locator("p").first).to_contain_text(lead)
        self.assertNotIn("Още не са правени", page.content())
        expect(page.locator("#tab-cork")).to_contain_text("Числата от литературата са за чужди материали")

    # What is measured and what is not

    def test_literature_is_never_shown_as_measured(self):
        self.judged()
        page = self.open()
        for name in VIEWS:
            self.view(page, name)
            text = page.locator("#tab-cork").text_content()
            self.assertNotIn("измерено", text.lower())
            self.assertNotIn("MEASURED", text)
            self.assertEqual(page.locator("#tab-cork .ep-measured").count(), 0)
        self.assertEqual(texts(self.view(page, "FAILED").locator(".cork-entry > .ep-badge")), ["ЧИСЛАТА СА САМО ЧУЖДИ"])
        expect(page.locator("#cork-measured")).to_have_text("0")

    def test_our_own_result_is_the_only_measured_number(self):
        self.own_measurement()
        self.judged(result="Our C9-1 reached 155 %.", values=[value(value_text="155", epistemic_tag="MEASURED", evidence_id="L1")])
        self.judged(view="IDEA", idea="Press a sheet.", values=[], result=None)
        page = self.open()
        self.assertEqual(
            texts(page.locator(".cork-head dl > div")),
            ["наши измервания1", "приети записи3", f"числа и факти от литературата{self.source_count()}"],
        )
        self.assertEqual(texts(self.view(page, "IDEA").locator(".cork-entry > .ep-badge")), ["БЕЗ ЧИСЛА ОТ ИЗТОЧНИК"])
        entry = self.view(page, "FAILED").locator(".cork-entry").first
        self.assertEqual(texts(entry.locator("> .ep-badge")), ["ИМА НАШ РЕЗУЛТАТ"])
        entry.locator("summary").click()
        rows = entry.locator(".cork-values tbody tr")
        expect(rows.filter(has_text="155")).to_contain_text("ИЗМЕРЕНО")
        expect(rows.filter(has_text="35.9")).to_contain_text("ПРОГНОЗА")
        expect(rows.filter(has_text="35.9")).not_to_contain_text("ИЗМЕРЕНО")

    def test_a_number_worked_out_from_our_result_is_ours_but_not_measured(self):
        self.own_measurement()

        def worked_out(body):
            for row in body["entries"][0]["values"]:
                row["epistemic_tag"] = "CALCULATED"
            return body

        page = self.open(routes={LEDGER: worked_out})
        entry = self.view(page, "FAILED").locator(".cork-entry")
        self.assertEqual(texts(entry.locator("> .ep-badge")), ["ИМА НАШ РЕЗУЛТАТ"])
        expect(page.locator("#cork-measured")).to_have_text("1")
        self.assertEqual(texts(entry.locator("tbody .ep-badge")), ["ИЗЧИСЛЕНО"] * 2)

    def test_measured_tag_without_our_laboratory_is_not_believed(self):
        self.judged()

        def lie(body):
            body["entries"][0]["values"][0]["epistemic_tag"] = "MEASURED"
            return body

        page = self.open(routes={LEDGER: lie})
        self.view(page, "FAILED")
        self.details(page)
        expect(page.locator(".cork-values tbody tr")).to_contain_text("БЕЗ ДОКАЗАТЕЛСТВО")
        self.assertNotIn("измерено", page.locator("#tab-cork").inner_text().lower())
        expect(page.locator("#cork-measured")).to_have_text("0")

    # Sources

    @staticmethod
    def source_count():
        pack = evidence.load_pack()
        return len(pack["benchmarks"]) + len(pack["process_facts"])

    def test_the_source_window(self):
        self.own_measurement()
        page = self.open()
        self.view(page, "FAILED")
        self.details(page)
        dialog = page.locator("#tab-cork dialog")
        page.locator(".cork-entry .cork-source", has_text="B03").click()
        for words in ("Цитат", "35.9 ± 22.3", "Прочетенопълен текст", "Числото е за чужд материал, а не за нашия."):
            expect(dialog).to_contain_text(words)
        expect(dialog.locator("a")).to_have_attribute("href", "https://doi.org/10.3390/polym15153291")
        dialog.locator("button").click()
        expect(dialog).to_be_hidden()
        page.locator(".cork-entry .cork-source", has_text="L1").click()
        for words in ("Наша партидаC9-1", "elong: 155 %", "Неопределеностнеизвестно"):
            expect(dialog).to_contain_text(words)
        expect(dialog).not_to_contain_text("чужд")
        page.keyboard.press("Escape")
        self.view(page, "TARGETS").locator(".cork-targets .cork-source", has_text="B22").click()
        expect(dialog).to_contain_text("само резюме")

    def test_only_a_click_outside_closes_the_source_window(self):
        page = self.open()
        self.view(page, "TARGETS").locator(".cork-source").first.click()
        dialog = page.locator("#tab-cork dialog")
        box = dialog.bounding_box()
        page.mouse.click(box["x"] + box["width"] / 2, box["y"] + 8)
        expect(dialog).to_be_visible()
        page.mouse.click(box["x"] - 40, box["y"])
        expect(dialog).to_be_hidden()

    def test_a_paper_that_came_with_an_entry_is_among_all_sources(self):
        self.judged()

        def new_paper(body):
            body["entries"][0]["values"][0]["evidence"].update(evidence_id="LIT-X1", context=None)
            return body

        page = self.open(routes={LEDGER: new_paper})
        rows = self.view(page, "TARGETS").locator(".cork-sources tbody tr")
        expect(rows).to_have_count(self.source_count() + 1)
        self.assertRegex(texts(rows)[-1], r"^LIT-X1.*35\.9")

    def test_a_source_link_opens_only_https(self):
        self.judged()

        def script_links(body):
            return json.loads(json.dumps(body).replace("https://doi.org/", "javascript:window.hacked=true//"))

        page = self.open(routes={LEDGER: script_links})
        self.view(page, "FAILED")
        self.details(page)
        page.locator(".cork-entry .cork-source").first.click()
        expect(page.locator("#tab-cork dialog")).to_be_visible()
        self.assertEqual(page.locator("#tab-cork dialog a").count(), 0)

    def test_markup_in_any_text_stays_text(self):
        self.judged()
        page = self.open(routes={LEDGER: lambda b: poisoned(full(b)), CANDIDATES: poisoned})
        for name in ("FAILED", "TARGETS"):
            self.view(page, name)
            self.details(page)
            page.locator("#cork-list .cork-source").first.click()
            expect(page.locator("#tab-cork dialog")).to_contain_text("<img")
            page.keyboard.press("Escape")
            self.assertEqual(page.locator("#tab-cork img, #tab-cork script").count(), 0)
        expect(page.locator("#cork-list")).to_contain_text("<script>")
        self.assertIsNone(page.evaluate("window.hacked ?? null"))

    # Targets

    def test_empty_ledger_says_so_and_still_shows_the_targets(self):
        page = self.open()
        self.assertEqual(self.chosen(page), "TARGETS")
        expect(self.view(page, "FAILED")).to_contain_text("Още няма приет запис")
        targets = self.view(page, "TARGETS")
        pack = evidence.load_pack()
        expect(targets.locator(".cork-targets tbody tr")).to_have_count(len(pack["targets"]))
        expect(targets.locator(".cork-candidates tbody tr")).to_have_count(len(pack["candidates"]))
        expect(targets.locator(".cork-sources tbody tr")).to_have_count(self.source_count())

    def test_targets_say_what_they_rest_on(self):
        self.judged()
        self.judged(view="IDEA", idea="Dry the cork first.", candidate_id="C1")

        def other_basis(body):
            body["targets"]["hard"]["basis"] = "STANDARD"
            return body

        page = self.open(routes={CANDIDATES: other_basis})
        targets = self.view(page, "TARGETS")
        rows = targets.locator(".cork-targets tbody tr")
        for wanted in ("Удължение≥ 150 %", "Остатъчна деформация≤ 25 %", "Твърдост50–70 Shore A"):
            self.assertTrue(any(r.startswith(wanted) for r in texts(rows)), (wanted, texts(rows)))
        pack = evidence.load_pack()
        self.assertEqual([r.locator(".cork-source").all_text_contents() for r in rows.all()], [t["benchmarks"] for t in pack["targets"].values()])
        self.assertEqual(texts(rows.locator(".ep-badge")).count("ДОПУСКАНЕ"), len(pack["targets"]) - 1)
        expect(rows.first).to_contain_text(pack["targets"]["elong"]["why"])
        expect(targets).to_contain_text(pack["cork_floor"])
        counts = [r.locator("td").last.text_content() for r in targets.locator(".cork-candidates tbody tr").all()]
        self.assertEqual(counts, ["1" if c["id"] in ("C1", "C9") else "0" for c in pack["candidates"]])

    # Loading

    def test_opens_where_there_is_something_to_read(self):
        self.judged()
        self.assertEqual(self.chosen(self.open()), "FAILED")

    def test_failed_request_is_told_and_the_next_opening_recovers(self):
        self.judged()
        page = self.open(routes={LEDGER: 503}, tab=False)
        self.tab(page)
        expect(page.locator("#tab-cork [role=alert]")).to_contain_text("DB_BUSY: Busy <img")
        self.assertEqual(page.locator("#tab-cork .cork-views, #tab-cork img").count(), 0)
        page.unroute(f"**{LEDGER}")
        self.tab(page, "audit")
        self.tab(page)
        expect(self.view(page, "FAILED").locator(".cork-entry")).to_have_count(1)
        self.assertEqual(len(self.problems), 1, self.problems)  # the browser itself reports the 503
        self.problems.clear()

    def test_every_opening_asks_again_and_never_keeps_old_entries_after_an_error(self):
        self.judged()
        page = self.open()
        self.judged()
        self.tab(page)
        expect(page.locator(".cork-entry")).to_have_count(2)
        page.route(f"**{LEDGER}", partial(self.answer, 503))
        self.tab(page)
        expect(page.locator("#tab-cork [role=alert]")).to_be_visible()
        self.assertEqual(page.locator(".cork-entry").count(), 0)
        self.problems.clear()

    def test_a_late_answer_does_not_replace_a_newer_one(self):
        self.judged()
        page = self.open(tab=False)
        held = self.hold(page, LEDGER)
        with page.expect_request(f"**{LEDGER}"):
            self.tab(page)
        self.tab(page)
        expect(page.locator(".cork-entry")).to_have_count(1)
        with page.expect_response(f"**{LEDGER}"):
            held[0].fulfill(json={"ok": True, "entries": []})
        page.wait_for_timeout(100)
        expect(page.locator(".cork-entry")).to_have_count(1)

    def test_a_refresh_without_news_leaves_the_reader_alone(self):
        self.judged()
        page = self.open()
        self.details(page)
        page.locator(".cork-entry .cork-source").first.click()
        with page.expect_response(f"**{LEDGER}"):
            page.evaluate("""document.querySelector('.tab[data-tab="cork"]').click()""")
        page.wait_for_timeout(100)
        expect(page.locator("#tab-cork dialog")).to_be_visible()
        expect(page.locator(".cork-entry details")).to_have_attribute("open", "")

    def test_language_change_while_loading(self):
        page = self.open(routes={LEDGER: 503}, tab=False)
        self.tab(page)
        expect(page.locator("#tab-cork [role=alert]")).to_be_visible()
        page.unroute(f"**{LEDGER}")
        held = self.hold(page, LEDGER)
        self.tab(page)
        expect(page.locator("#tab-cork")).to_have_text("Зареждане…")
        page.click("#btn-lang-toggle")
        expect(page.locator("#tab-cork")).to_have_text("Loading…")
        held[0].continue_()
        expect(page.locator(".cork-views")).to_be_visible()
        self.problems.clear()

    # The drawing

    def test_figure_shows_every_stage_with_its_sources(self):
        page = self.open()
        expect(page.locator(".cork-figure")).to_contain_text("Схема, не е в мащаб")
        marks = {
            "C1": ("филм от смола", "мехурче CO₂", "скъсан мост"),
            "C7": ("каучук", "серен мост", "непрекъсната гума"),
            "C9": ("стопилка", "твърд домейн", "непрекъсната фаза"),
        }
        sources = {"C1": ([], [], ["B24"]), "C7": ([], ["P3", "B40"], ["B08"]), "C9": (["P5", "P11"], [], ["B02", "B03"])}
        notes = set()
        for mech in marks:
            page.click(f'[data-mech="{mech}"]')
            expect(page.locator(".cork-figure h3")).to_contain_text(mech)
            self.assertEqual(page.locator('[data-mech][aria-checked="true"]').get_attribute("data-mech"), mech)
            for i in range(3):
                page.click(f'[data-stage="{i}"]')
                with self.subTest((mech, i)):
                    self.assertEqual(page.locator('[data-stage][aria-current="step"]').get_attribute("data-stage"), str(i))
                    self.assertEqual(page.locator(".cork-note .cork-source").all_text_contents(), sources[mech][i])
                    self.assertEqual(page.locator(".cork-figure svg text").all_text_contents(), [marks[mech][i], "коркова гранула"])
                    expect(page.locator(".cork-model .ep-badge")).to_have_text("МОДЕЛ")
                    note = page.locator(".cork-model").inner_text()
                    self.assertNotRegex(note.replace("CO₂", ""), r"\d")
                    notes.add(note)
            # The arrows of the pull are inside the picture.
            ends = page.locator('.cork-figure svg path[stroke="#e6eef8"]').evaluate_all("all => all.map(p => p.getBBox()).map(b => [b.x, b.x + b.width])")
            self.assertEqual(len(ends), 2)
            self.assertTrue(all(0 <= a < b <= 640 for a, b in ends), ends)
        self.assertEqual(len(notes), 9)
        known = {b["id"] for b in evidence.load_pack()["benchmarks"]} | set(evidence.load_pack()["process_facts"])
        self.assertLessEqual({s for stages in sources.values() for stage in stages for s in stage}, known)

    def test_the_film_label_points_at_the_film(self):
        page = self.open()
        page.click('[data-stage="0"]')
        on_film = page.evaluate("""() => {
            const svg = document.querySelector('.cork-figure svg');
            const [x, y] = svg.querySelector('text').previousElementSibling.getAttribute('d').match(/[\\d.]+/g).map(Number);
            const point = Object.assign(svg.createSVGPoint(), { x, y });
            return [...svg.querySelectorAll('path[fill="url(#cork-cells)"]')].some(p => p.isPointInStroke(point));
        }""")
        self.assertTrue(on_film)

    def test_figure_plays_every_stage_and_names_only_what_is_drawn(self):
        page = self.open(motion="no-preference", clock=True)
        expect(page.locator(".cork-play")).to_have_text("Пауза")
        seen = []
        for _ in range(60):
            page.clock.run_for(250)
            stage, words, cracks = page.evaluate("""() => [
                document.querySelector('[data-stage][aria-current="step"]').dataset.stage,
                [...document.querySelectorAll('.cork-figure svg text')].map(t => t.textContent),
                document.querySelectorAll('.cork-figure svg path[stroke="#fb7185"]').length]""")
            seen.append(stage)
            self.assertEqual("скъсан мост" in words, cracks > 0, (stage, words, cracks))
        self.assertEqual(set(seen), {"0", "1", "2"})

    def test_figure_moves_only_when_seen_and_allowed(self):
        still = self.open()
        before = still.evaluate(FRAME)
        still.wait_for_timeout(300)
        self.assertEqual(still.evaluate(FRAME), before)
        expect(still.locator(".cork-play")).to_have_text("Пусни")

        page = self.open(motion="no-preference")
        before = page.evaluate(FRAME)
        page.wait_for_function(f"(old) => {FRAME} !== old", arg=before)
        page.click(".cork-play")
        before = page.evaluate(FRAME)
        page.wait_for_timeout(300)
        self.assertEqual(page.evaluate(FRAME), before)
        page.click(".cork-play")
        self.tab(page, "audit")
        page.wait_for_timeout(100)
        before = page.evaluate(FRAME)
        page.wait_for_timeout(300)
        self.assertEqual(page.evaluate(FRAME), before)
        held = self.hold(page, LEDGER)  # it moves again at once, not when the answer comes
        self.tab(page)
        page.wait_for_function(f"(old) => {FRAME} !== old", arg=before)
        held[0].continue_()

    def test_figure_waits_while_somebody_reads_its_source(self):
        page = self.open(motion="no-preference", clock=True)
        page.clock.run_for(5000)
        for _ in range(60):
            if page.locator(".cork-note .cork-source").count():
                break
            page.clock.run_for(250)
        page.locator(".cork-note .cork-source").first.focus()
        page.clock.run_for(6000)
        self.assertEqual(page.evaluate("document.activeElement.className"), "cork-source")

    # People

    def test_keyboard(self):
        page = self.open()
        page.focus('[data-view="TRIED"]')
        page.keyboard.press("ArrowRight")
        self.assertEqual(page.evaluate("document.activeElement.dataset.view"), "FAILED")
        expect(page.locator('[data-view="FAILED"]')).to_have_attribute("aria-selected", "true")
        page.keyboard.press("ArrowLeft")
        page.keyboard.press("ArrowLeft")
        self.assertEqual(page.evaluate("document.activeElement.dataset.view"), "TARGETS")
        page.keyboard.press("ArrowDown")
        self.assertEqual(page.evaluate("document.activeElement.dataset.view"), "TARGETS")
        page.focus('[data-mech="C1"]')
        for key, wanted in (("ArrowDown", "C7"), ("ArrowRight", "C9"), ("ArrowUp", "C7")):
            page.keyboard.press(key)
            self.assertEqual(page.evaluate("document.activeElement.dataset.mech"), wanted)

    def test_stored_english_is_marked_as_english(self):
        self.judged(tried="Others printed it. " * 60, open_questions=["Which binder?"])
        page = self.open()
        self.view(page, "FAILED")
        self.details(page)
        page.locator(".cork-entry .cork-source").first.click()
        for words in ("Others printed it.", "Which binder?", "Checked against the quote.", "35.9 ± 22.3"):
            lang = page.locator("#tab-cork").get_by_text(words).last.evaluate("e => e.closest('[lang]').lang")
            self.assertEqual(lang, "en", words)

    def test_english_and_back(self):
        self.judged()
        page = self.open(routes={LEDGER: full})
        self.view(page, "FAILED")
        page.click("#btn-lang-toggle")
        expect(page.locator('.tab[data-tab="cork"]')).to_have_text("Cork")
        self.assertEqual(self.chosen(page), "FAILED")
        for name in VIEWS:
            self.view(page, name)
            self.assertNotRegex(page.locator("#tab-cork").text_content(), "[А-Яа-я]")
        for mech in page.locator("[data-mech]").all():
            mech.click()
            for stage in page.locator("[data-stage]").all():
                stage.click()
                self.assertNotRegex(page.locator(".cork-figure").text_content(), "[А-Яа-я]")
        page.click("#btn-lang-toggle")
        expect(page.locator('.tab[data-tab="cork"]')).to_have_text("Корк")
        expect(page.locator("#tab-cork h2")).to_have_text("Корк, който се държи като гума")

    def test_language_change_stays_on_the_tab_in_every_mode(self):
        page = self.open()
        for mode in ("LABORATORY", "ENGINEERING", "EXPLORATION"):
            page.click(f'[data-set-mode="{mode}"]')
            for tab in ("cork", "registry"):
                self.tab(page, tab)
                page.click("#btn-lang-toggle")
                expect(page.locator(f'.tab[data-tab="{tab}"]')).to_have_attribute("aria-selected", "true")
        page.click('[data-set-mode="LABORATORY"]')
        expect(page.locator('.tab[data-tab="calibration"]')).to_have_attribute("aria-selected", "true")

    def test_a_number_is_never_split_over_two_lines(self):
        self.own_measurement()
        page = self.open(width=390)
        for view, cells in (("TARGETS", ".cork-targets strong"), ("FAILED", ".cork-values .cork-number")):
            self.view(page, view)
            self.details(page)
            lines = page.locator(cells).evaluate_all("all => all.map(e => [e.textContent, e.getClientRects().length])")
            self.assertTrue(lines)
            self.assertEqual([x for x in lines if x[1] != 1], [])

    def test_a_finger_and_an_eye_can_use_it(self):
        page = self.open(width=390)
        small = page.locator("#tab-cork button").evaluate_all("all => all.filter(b => b.checkVisibility() && b.offsetHeight < 24).map(b => b.textContent)")
        self.assertEqual(small, [])
        page.click('[data-mech="C9"]')
        tops = set()
        for i in range(3):
            page.click(f'[data-stage="{i}"]')
            tops.add(page.locator("#cork-list").evaluate("e => e.offsetTop"))
        self.assertEqual(len(tops), 1, "the list under the drawing must not jump")
        for width in (1001, 1180, 390):
            page.set_viewport_size({"width": width, "height": 900})
            size = page.evaluate("""() => { const s = document.querySelector('.cork-figure svg');
                return parseFloat(getComputedStyle(s.querySelector('text')).fontSize) * s.getBoundingClientRect().width / 640 }""")
            self.assertGreaterEqual(size, 11, width)

    def test_nothing_is_wider_than_the_screen_and_nothing_comes_from_outside(self):
        self.own_measurement()
        for width in (1440, 1280, 390):
            page = self.open(width=width)
            for name in ("FAILED", "TARGETS"):
                self.view(page, name)
                self.details(page)
                with self.subTest((width, name)):
                    box = page.locator("#tab-cork").evaluate("e => [e.scrollWidth, e.clientWidth]")
                    self.assertLessEqual(*box)
                    self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), width)
            self.assertEqual({urlparse(u).hostname for u in self.requests if not u.startswith(("data:", "blob:"))}, {"127.0.0.1"})


if __name__ == "__main__":
    unittest.main()

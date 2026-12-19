import http.client
import json
import os
import tempfile
import unittest
import urllib.error
from decimal import Decimal
from email.message import Message
from pathlib import Path
from unittest import mock
from urllib.request import Request

from rubberlab.cork import fetch
from rubberlab.cork.reading import numbers_in
from rubberlab.domain.errors import RubberlabError

DOI = "10.1234/cork.1"
OPENALEX = {
    "doi": "https://doi.org/" + DOI,
    "is_retracted": False,
    "abstract_inverted_index": {"Pressed": [0], "cork": [1], "stretched": [2], "35.9": [3], "%": [4]},
}
PMC = (
    "<pmc-articleset><article><front><article-meta><article-id pub-id-type='doi'>{doi}</article-id></article-meta></front>"
    "<body><p>The tear strength was 12.5 kN/m.</p><table-wrap><table><tr><td>Dry</td><td>60.7</td></tr></table></table-wrap></body>"
    "</article></pmc-articleset>"
)


class FakeWeb:
    """Stands in for the network only. Everything above the socket is the real code."""

    def __init__(self, work=OPENALEX, pmc_ids=(), xml=""):
        self.work, self.xml, self.urls = work, xml, []
        self.search = {"esearchresult": {"idlist": list(pmc_ids)}}

    def __call__(self, url):
        self.urls.append(url)
        if "api.openalex.org" in url:
            return json.dumps(self.work).encode()
        if "esearch" in url:
            return json.dumps(self.search).encode()
        if "efetch" in url:
            return self.xml.encode()
        raise AssertionError(url)


class TestFetch(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.cache = Path(tmp.name) / "cache"

    def read(self, web, **kwargs):
        with mock.patch.object(fetch, "_http_get", web):
            return fetch.source_text(DOI, self.cache, **kwargs)

    def assertCode(self, code, call, *args, **kwargs):
        with self.assertRaises(RubberlabError) as caught:
            call(*args, **kwargs)
        self.assertEqual(caught.exception.code, code, caught.exception.message)

    def test_abstract_only_source(self):
        source = self.read(FakeWeb())
        self.assertEqual((source.read_level, source.text), ("ABSTRACT", "Pressed cork stretched 35.9 %"))

    def test_open_full_text_with_tables(self):
        source = self.read(FakeWeb(pmc_ids=["77"], xml=PMC.format(doi=DOI)))
        self.assertEqual(source.read_level, "FULL_TEXT_OPEN")
        self.assertIn("12.5 kN/m", source.text)
        self.assertIn("Dry | 60.7", source.text)

    def test_powers_and_footnote_marks_do_not_merge_into_numbers(self):
        xml = PMC.format(doi=DOI).replace("12.5 kN/m", "1.75 × 10<sup>8</sup> Pa at 35.9<sup>12</sup> %")
        source = self.read(FakeWeb(pmc_ids=["77"], xml=xml))
        self.assertIn("1.75 × 10^8 Pa at 35.9^12 %", source.text)

    def body(self, inner):
        return self.read(FakeWeb(pmc_ids=["77"], xml=PMC.format(doi=DOI).replace("<body>", "<body>" + inner))).text

    def test_separate_cells_items_and_lines_do_not_merge_into_numbers(self):
        text = self.body(
            "<p>See<table-wrap><table><tr><td>wet cork</td><td>12</td><td>5.9</td></tr></table></table-wrap></p>"
            "<p>was<list><list-item><p>35</p></list-item><list-item><p>950</p></list-item></list></p>"
            "<table-wrap><table><tr><td>36.9<break/>22.3</td></tr></table></table-wrap>"
        )
        for wrong in ("125.9", "12 5.9", "35950", "35 950", "36.922"):
            self.assertNotIn(wrong, text)
        self.assertIn("36.9 | 22.3", text)

    def test_notes_and_references_do_not_merge_into_numbers(self):
        text = self.body("<p>was 35.9<xref>12</xref> % at 10<sup>8</sup>5 and T<sub>g</sub> and CO<sub>2</sub> and 35<sub>2</sub></p>")
        self.assertIn("was 35.9 ; 12 % at 10^8 ; 5 and Tg and CO2 and 35 ; 2", text)

    def test_formulas_keep_powers_and_fractions(self):
        m = 'xmlns:mml="http://www.w3.org/1998/Math/MathML"'
        text = self.body(
            f"<p>was <inline-formula><alternatives><tex-math>junk 999</tex-math><mml:math {m}><mml:mn>1.75</mml:mn><mml:mo>×</mml:mo>"
            "<mml:msup><mml:mn>10</mml:mn><mml:mn>8</mml:mn></mml:msup></mml:math></alternatives></inline-formula> Pa or "
            f"<mml:math {m}><mml:mfrac><mml:mn>3</mml:mn><mml:mn>4</mml:mn></mml:mfrac></mml:math> of it</p>"
        )
        self.assertIn("was 1.75×10^8 Pa or 3/4 of it", text)

    def test_formula_without_readable_text_leaves_a_mark(self):
        m = 'xmlns:mml="http://www.w3.org/1998/Math/MathML"'
        text = self.body(
            "<p>was 1.75 <inline-formula><tex-math>$\\times 10^{8}$</tex-math></inline-formula> Pa, then "
            "<inline-formula><alternatives><tex-math>$-$</tex-math><inline-graphic/></alternatives></inline-formula>47 °C, then "
            f"<inline-formula><alternatives><tex-math>$-$</tex-math><mml:math {m}><mml:mo>-</mml:mo></mml:math><inline-graphic/></alternatives></inline-formula>52 °C</p>"
        )
        self.assertIn("was 1.75 [formula] Pa, then [formula] 47 °C, then -52 °C", text)

    def test_text_around_a_list_stays_apart(self):
        text = self.body("<p>was 35<list><list-item>9.5</list-item></list>7 x</p>")
        self.assertIn("was 35 | 9.5 | 7 x", text)

    def test_power_may_stand_apart_in_the_markup(self):
        text = self.body("<p>was 1.75 × 10 <sup>\n 8\n</sup> Pa</p>")
        self.assertEqual(numbers_in(text.split("\n")[0]), {Decimal("1.75e8")})

    def test_abstract_and_captions_are_kept_sentence_by_sentence(self):
        xml = PMC.format(doi=DOI).replace(
            "</article-meta>", "<abstract><sec><title>Results</title><p>It was 5.2 MPa.</p></sec></abstract></article-meta>"
        ).replace("</article>", "<floats-group><fig><caption><p>Cork gave 41.5 %.</p></caption></fig></floats-group></article>")
        lines = self.read(FakeWeb(pmc_ids=["77"], xml=xml)).text.split("\n")
        self.assertIn("It was 5.2 MPa.", lines)
        self.assertIn("Cork gave 41.5 %.", lines)

    def test_index_answer_about_another_paper_is_refused(self):
        self.assertCode("SOURCE_UNAVAILABLE", self.read, FakeWeb(work={**OPENALEX, "doi": "https://doi.org/10.9999/other"}))

    def test_copy_is_dropped_when_the_paper_is_retracted_later(self):
        self.read(FakeWeb())
        self.assertCode("RETRACTED_SOURCE", self.read, FakeWeb(work={**OPENALEX, "is_retracted": True}))
        self.assertCode("RETRACTED_SOURCE", self.read, FakeWeb(), offline=True)

    @unittest.skipUnless(os.name == "nt", "only Windows locks open files")
    def test_open_copy_neither_hides_a_retraction_nor_crashes_a_fetch(self):
        self.read(FakeWeb())
        with fetch.cache_file(DOI, self.cache).open(encoding="utf-8"), mock.patch.object(fetch.time, "sleep"):
            self.assertCode("SOURCE_UNAVAILABLE", self.read, FakeWeb())
            self.assertCode("RETRACTED_SOURCE", self.read, FakeWeb(work={**OPENALEX, "is_retracted": True}))
            self.assertCode("RETRACTED_SOURCE", self.read, FakeWeb(), offline=True)

    def test_failed_search_does_not_replace_full_text_with_the_abstract(self):
        self.read(FakeWeb(pmc_ids=["77"], xml=PMC.format(doi=DOI)))
        for answer in ({"esearchresult": {"ERROR": "Search Backend failed"}}, {"esearchresult": None}, {"esearchresult": {"idlist": None}}, {}):
            with self.subTest(answer):
                web = FakeWeb()
                web.search = answer
                self.assertCode("SOURCE_UNAVAILABLE", self.read, web)
                self.assertEqual(self.read(web, offline=True).read_level, "FULL_TEXT_OPEN")

    def test_cut_connection_is_reported(self):
        with mock.patch.object(fetch.time, "sleep"):
            self.assertCode("SOURCE_UNAVAILABLE", self.read, mock.Mock(side_effect=http.client.IncompleteRead(b"x")))

    def test_damaged_copy_is_reported(self):
        self.read(FakeWeb())
        fetch.cache_file(DOI, self.cache).write_text('{"doi": "10.12', encoding="utf-8")
        self.assertCode("QUOTE_NOT_VERIFIED", self.read, FakeWeb(), offline=True)

    def test_old_doi_with_brackets_is_accepted(self):
        doi = "10.1002/(SICI)1097-4628(19960620)60:12<2219::AID-APP11>3.0.CO;2-2"
        web = FakeWeb(work={**OPENALEX, "doi": "https://doi.org/" + doi.lower()})
        with mock.patch.object(fetch, "_http_get", web):
            self.assertEqual(fetch.source_text(doi, self.cache).read_level, "ABSTRACT")
        self.assertFalse([u for u in web.urls if "<" in u or ">" in u])

    def test_full_text_of_another_paper_is_ignored(self):
        source = self.read(FakeWeb(pmc_ids=["77"], xml=PMC.format(doi="10.9999/other")))
        self.assertEqual(source.read_level, "ABSTRACT")
        self.assertNotIn("12.5", source.text)

    def test_second_read_uses_the_cache(self):
        self.read(FakeWeb())
        again = FakeWeb()
        self.assertEqual(self.read(again, offline=True).read_level, "ABSTRACT")
        self.assertEqual(again.urls, [])

    def test_offline_without_cache_is_refused(self):
        self.assertCode("QUOTE_NOT_VERIFIED", self.read, FakeWeb(), offline=True)

    def test_retracted_paper_is_refused(self):
        self.assertCode("RETRACTED_SOURCE", self.read, FakeWeb(work={**OPENALEX, "is_retracted": True}))

    def test_xml_entities_are_refused(self):
        bomb = '<!DOCTYPE a [<!ENTITY x "xx">]>' + PMC.format(doi=DOI)
        self.assertCode("SOURCE_UNAVAILABLE", self.read, FakeWeb(pmc_ids=["77"], xml=bomb))

    def test_unavailable_source_is_reported(self):
        down = mock.Mock(side_effect=urllib.error.URLError("down"))
        with mock.patch.object(fetch.time, "sleep"):
            self.assertCode("SOURCE_UNAVAILABLE", self.read, down)

    def test_bad_doi_is_refused_before_any_request(self):
        web = FakeWeb()
        with mock.patch.object(fetch, "_http_get", web):
            for doi in ("", "cork", "10.1/x&filter=y", "10.1234/../../etc"):
                with self.subTest(doi):
                    self.assertCode("INVALID_ARGUMENTS", fetch.source_text, doi, self.cache)
        self.assertEqual(web.urls, [])

    def test_hosts_outside_the_list_are_refused_before_the_request(self):
        web = mock.Mock(side_effect=AssertionError("request sent"))
        with mock.patch.object(fetch, "_http_get", web):
            for url in (
                "https://example.com/x",
                "http://api.openalex.org/works",
                "https://api.openalex.org@example.com/",
                "https://api.openalex.org.example.com/",
                "https://api.openalex.org:8443/",
                "file:///C:/Windows/win.ini",
            ):
                with self.subTest(url):
                    self.assertCode("HOST_NOT_ALLOWED", fetch.get, url)

    def test_redirect_off_the_list_is_refused(self):
        guard = fetch._SameListRedirects()
        req = Request("https://api.openalex.org/works")
        self.assertCode("HOST_NOT_ALLOWED", guard.redirect_request, req, None, 302, "Found", Message(), "https://example.com/")


class TestQuote(unittest.TestCase):
    TEXT = "Across the layers the elongation fell to 35.9 % in the\nprinted cork − TPU sample."

    def test_quote_matches_across_line_breaks_and_dash_styles(self):
        self.assertTrue(fetch.quote_in_text("fell to 35.9 % in the printed cork - TPU sample", self.TEXT))

    def test_quote_must_not_start_or_end_inside_a_number_or_word(self):
        for part in ("5.9 % in the printed cork", "the elongation fell to 35", "the elongation fell to 35.", "ross the layers the elongation"):
            with self.subTest(part):
                self.assertFalse(fetch.quote_in_text(part, self.TEXT))

    def test_quote_must_not_cut_a_number_from_its_power_sign_or_thousands(self):
        text = "Its storage modulus was 1.75 × 10^8 Pa after 100 000 cycles at − 47 °C in dry air."
        for part in ("storage modulus was 1.75", "storage modulus was 1.75 × 10", "8 Pa after 100 000 cycles",
                     "8 Pa after 100", "10^8 Pa after 100", "000 cycles at − 47 °C", "47 °C in dry air."):
            with self.subTest(part):
                self.assertFalse(fetch.quote_in_text(part, text))
        self.assertTrue(fetch.quote_in_text("modulus was 1.75 × 10^8 Pa after 100 000 cycles", text))
        for whole, part in (
            ("it was 35.9 % in the printed cork", "9 % in the printed cork"),
            ("it was −47 °C in the printed cork", "47 °C in the printed cork"),
            ("it was 1.75 × 10^8 Pa in the printed cork", "10^8 Pa in the printed cork"),
            ("then the cork survived 100 000 cycles", "the cork survived 100"),
            ("The storage modulus was 1.75 × 10⁸ Pa in air", "The storage modulus was 1.75"),
            ("The storage modulus was 1.75 × 10⁸ Pa in air", "The storage modulus was 1.75 ×"),
            ("The storage modulus was (1.75 ± 0.2) × 10^8 Pa", "The storage modulus was (1.75 ± 0.2"),
            ("had a strength of .85 MPa and broke cleanly", "85 MPa and broke cleanly"),
            ("it survived 150 k cycles", "then it survived 150"),
            ("it was [formula] 47 °C in the printed cork", "47 °C in the printed cork"),
            ("the printed thickness was 5 mm", "the printed thickness was 5 m"),
            ("the printed density was 5 g/cm^3", "the printed density was 5 g/cm"),
        ):
            with self.subTest(part):
                self.assertFalse(fetch.quote_in_text(part, whole))

    def test_table_row_is_not_mixed_with_the_rows_around_it(self):
        table = "1-1 | 48 | 17.6 | 740\n1-2 | 51 | 17.3 | 732\n1-3 | 52 | 16.9 | 711"
        self.assertEqual(fetch.find_quote("| 51 | 17.3 | 732", table), "| 51 | 17.3 | 732")
        self.assertIsNone(fetch.find_quote("| 51 | 17.3 | 73", table))
        for wanted in ("17.6 | 740 1-2 | 51 | 17.3", "17.6 | 740 | 1-2 | 51 | 17.3"):
            self.assertEqual(fetch.find_quote(wanted, table), "17.6 | 740 | 1-2 | 51 | 17.3")

    def test_sentence_after_a_full_stop_on_the_line_before(self):
        text = "The boards were dried in an oven.\n20 mm thick boards were then tested."
        self.assertTrue(fetch.quote_in_text("20 mm thick boards were then tested.", text))

    def test_retyped_quote_matches_and_keeps_the_wording_of_the_paper(self):
        text = "The Young’s modulus of cork was 1.75 × 10^8 Pa at −47 °C."
        self.assertEqual(fetch.find_quote("The Young's modulus of cork was 1.75 × 10⁸ Pa at -47 °C", text), "The Young’s modulus of cork was 1.75 × 10^8 Pa at −47 °C")

    def test_short_quote_is_refused(self):
        self.assertFalse(fetch.quote_in_text("35.9 %", self.TEXT))


if __name__ == "__main__":
    unittest.main()

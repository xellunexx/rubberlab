import itertools
import time
import unittest
from decimal import Decimal

from rubberlab.cork.reading import expressions, numbers_in


def read(text):
    return {format(n.normalize(), "f") for n in numbers_in(text)}


class TestClearNumbers(unittest.TestCase):
    CASES = {
        "fell from 166.2 to 35,9 %": {"166.2", "35.9"},
        "0.4-0.5 MPa": {"0.4", "0.5"},
        "35.9 ± 22.3 %": {"35.9", "22.3"},
        "5MPa": {"5"},
        "1.75 × 10⁸ Pa": {"175000000"},
        "1.75 × 10^8 Pa": {"175000000"},
        "1.75⋅10 ^ 8 Pa": {"175000000"},
        "1.75 x 10^+8 Pa": {"175000000"},
        "(1.75 ± 0.2) × 10^8 Pa": {"175000000", "20000000"},
        "2.5 × 10^–3 and −2.1 × 10^−3": {"0.0025", "-0.0021"},
        "1.75e8 Pa": {"175000000"},
        "from 20 to −10 °C": {"20", "-10"},
        "Tg was –47 °C, then ≈−40 °C": {"-47", "-40"},
        "at − 20 °C": {"-20"},
        "Tg is minus 47 °C": {"-47"},
        "−60–−40 °C": {"-60", "-40"},
        "35.9 – 22.3 and 0.4 − 0.5": {"35.9", "22.3", "0.4", "0.5"},
        "5%-10% at 20°C-50°C": {"5", "10", "20", "50"},
        "100 000 цикъла, 100,000 cycles, 1,500,000 cycles": {"100000", "1500000"},
        "0,125 and .85 MPa": {"0.125", "0.85"},
        "226.3K, 35.9k cycles": {"226.3", "35900"},
        "35.9^12 %": {"35.9"},
        "dry | 60.7 | 44.4": {"60.7", "44.4"},
        "20 x 20 x 2 mm": {"20", "2"},
        "Shore A85, then D40": {"85", "40"},
        "TPU70/Cork30": {"70", "30"},
        "x512 and at₅₁₂": {"512"},
        "2 h–4 h at 5 mm-3 mm": {"2", "4", "5", "3"},
        "abrasion DIN 120 mm3, EN 45 %, after 2K cycles": {"120", "45"},
        "$1.75 \\times 10^{8}$ Pa": {"175000000"},
        "(−1.75 ± 0.2) × 10^8 Pa": {"-175000000", "20000000"},
        "35.9 +-22.3 %, 35.9 +/- 22.3 %": {"35.9", "22.3"},
        "25 ℃–80 ℃, 0˚–90˚, 500 rpm–1000 rpm, 35 Shore A–85 Shore A": {"25", "80", "0", "90", "500", "1000", "35", "85"},
        "1.75∗10^8 Pa": {"175000000"},
        "33.3÷43.3 °C, −37÷−11 °C, 0.4～0.5 MPa, 20 ÷ 30 %": {"33.3", "43.3", "-37", "-11", "0.4", "0.5", "20", "30"},
        "27.0^b,c MPa, 94.7^† phr, ˂ 35.9 GPa": {"27", "94.7", "35.9"},
        "kept 1012, {683}, [465] MPa": {"1012", "683", "465"},
        "0.4~0.5 MPa, rose from 20 -> 35 MPa": {"0.4", "0.5", "20", "35"},
        "12 500 cycles and 1 250 000 цикъла": {"12500", "1250000"},
        "Якостта е 1,75 MPa, после 10,5 %": {"1.75", "10.5"},
        "35.9* | 22.3 ** | (17), \"5\" [3] 24-h, 3-point, 50/50, 1:1": {"35.9", "22.3", "17", "5", "3", "24", "50", "1"},
    }
    NAMES = (
        "C7 with N330, CO2 and PU 1K by ISO 34-1:2022, ASTM D624",
        "3D printed, 2K PU",
        "кг/м3, g/dm3, g cm-3, kg m−3",
        "1,4-butanediol and 4,4'-MDI",
        "ISO 37 type 2, ASTM D 412, DIN 53504",
        "batch C9-1, entry CE-0123456789AB",
    )

    def test_clear_numbers(self):
        for text, want in self.CASES.items():
            with self.subTest(text):
                self.assertEqual(read(text), want)

    def test_names_and_units_are_not_numbers(self):
        for text in self.NAMES:
            with self.subTest(text):
                self.assertEqual([e.text for e in expressions(text)], [])


class TestUnclearNumbers(unittest.TestCase):
    """Unclear writing gives no number at all, and stays one whole expression."""

    CASES = {
        "was – 47 °C": "- 47",
        "was - 47 °C": "- 47",
        "1,037 g/cm3": "1,037",
        "10.000 cycles": "10.000",
        "1.500.000 cycles": "1.500.000",
        "1'500 cycles": "1'500",
        "35.9,22.3 %": "35.9,22.3",
        "Shore A 85 512 %": "85 512",
        "1.75 × 108 Pa": "1.75 × 108",
        "1.75 × 10−3 S/m": "1.75 × 10−3",
        "1.75 × 10 −3 S/m": "1.75 × 10 −3",
        "10−3 S/m": "10−3",
        "1.2–1.5 × 10^6 Pa": "1.2-1.5 × 10^6",
        "1.2 to 1.5 × 10^6 Pa": "1.2 to 1.5 × 10^6",
        "1.2, 1.3 and 1.5 × 10^6 Pa": "1.2, 1.3 and 1.5 × 10^6",
        "150 k cycles": "150 k",
        "150 к цикъла": "150 к",
        "331K cycles": "331K",
        "20M cycles": "20M",
        "3 million cycles": "3 million",
        "100 to 150 хил. цикъла": "100 to 150 хил",
        "was 1.75 [formula] Pa": "1.75 [formula]",
        "was [formula] 47 °C": "[formula] 47",
        "20 −40 °C": "20 −40",
        "1.75 x 10(8) Pa": "1.75 x 10(8)",
        "1.75 × 10^(8) Pa": "1.75 × 10^(8)",
        "1.75 * 10**8 Pa": "1.75 * 10**8",
        "1.75 x 10**-3 Pa": "1.75 x 10**-3",
        "500 W/(m·K) –16 W/(m·K)": "-16",
        "полимер с 1,4-бутандиол": "1,4",
        "1.75 × 10ˆ8 Pa": "1.75 × 10ˆ8",
        "1.2 × 10^−^3 S/m": "1.2 × 10^−^3",
        "5 x 10E6 cycles": "5 x 10E6",
        "2.10⁶ cycles": "2.10^6",
        "47 E8 Pa": "47 E8",
        "47 Pa × 10^8": "47 Pa × 10^8",
        "[formula] × 47 Pa": "[formula] × 47",
        "47 ± 0.2 × 10^6 Pa": "47 ± 0.2 × 10^6",
        "0·85 MPa": "0·85",
        "9.2%1.9%": "9.2%1.9",
        "2 millions of cycles": "2 millions",
        "A 3-million cycle test": "3-million",
        "5-хилядни": "5-хилядни",
        "47 хиляди цикъла": "47 хиляди",
        "47 hundred": "47 hundred",
        "47 thousand": "47 thousand",
        "47 billion": "47 billion",
        "47 mln": "47 mln",
        "47 млн": "47 млн",
        "47 милиона": "47 милиона",
        "47 милиарда": "47 милиарда",
        "1.500 цикъла": "1.500",
        "1.500 cycles": "1.500",
        "12.000 MPa": "12.000",
        "10,20, and 30 wt%": "10,20",
        "10,20 wt%": "10,20",
        "as before [9,32].": "9,32",
        "poly(1,4-butylene adipate)": "1,4",
        "500 rpmx –1000 rpm": "-1000",
        "35.9 [formula] 1.75 (×10^8 Pa)": "35.9 [formula] 1.75 (×10^8",
    }

    def test_unclear_expressions(self):
        for text, whole in self.CASES.items():
            with self.subTest(text):
                unclear = [e.text for e in expressions(text) if not e.numbers]
                self.assertEqual(unclear, [whole])
                self.assertLessEqual(read(text), {"30", "500", "100000000"} if len(expressions(text)) > 1 else set())

    def test_unknown_surroundings_make_a_number_unclear(self):
        for text in ("was −(5.2 ± 0.3) kJ/mol", "was x{5.2} MPa", "was 5.2 (×10^8 Pa)", "was 5.2\\foo", "was 5.2qq", "approx.85 MPa", "x_5 ^18"):
            with self.subTest(text):
                self.assertEqual(numbers_in(text) - {Decimal("0.3")}, set())
                self.assertFalse({"5.2", "85", "5", "18"} & {e.text for e in expressions(text)} - {"85"})

    def test_unclear_cell_leaves_the_next_cell_alone(self):
        self.assertEqual([(e.text, bool(e.numbers)) for e in expressions("1# | 74.3 | 5 ¤ | 9")], [("1#", False), ("74.3", True), ("5 ¤", False), ("9", True)])

    def test_minus_word_and_limit_signs(self):
        self.assertEqual(read("е минус 47 °C"), {"-47"})
        for sign, meaning in {">=": "≥", "≧": "≥", "≦": "≤", "＜": "<", "＞": ">", "~": "≈", ">": ">", "≤": "≤", "->": "", "=>": ""}.items():
            with self.subTest(sign):
                self.assertEqual([e.limit for e in expressions(f"was {sign} 47 MPa")], [meaning])

    def test_odd_exponent_does_not_crash(self):
        self.assertEqual(read("1.75 × 10^+ 8 Pa"), {"175000000"})

    def test_one_value_has_no_list_comma(self):
        self.assertEqual([e.numbers for e in expressions("1,75", single=True)], [(Decimal("1.75"),)])
        self.assertEqual([e.numbers for e in expressions("1,037", single=True)], [()])

    def test_a_line_break_parts_numbers(self):
        self.assertEqual(read("3.05 | 732\n1-3 | Ch"), {"3.05", "732", "1", "3"})
        self.assertEqual(read("dried in an oven.\n20 mm | −\n50 phr"), {"20", "50"})

    def test_list_with_tight_commas_is_unclear(self):
        self.assertEqual(read("10,20 and 30 wt%"), {"30"})
        self.assertEqual(read("35,9 и 22,3 %"), {"35.9", "22.3"})

    def test_invisible_characters_change_nothing(self):
        self.assertEqual(read("was −\u200b47 °C and −\u206040"), {"-47", "-40"})


class TestSweep(unittest.TestCase):
    """Thousands of ways to write known numbers. The reader may stay silent but must never return a false number."""

    def test_never_a_false_number(self):
        dashes = ("-", "\u2010", "\u2011", "\u2012", "–", "—", "−")
        spaces = ("", " ", "\u00a0", "\u2009", "\u202f")
        times = ("×", "x", "X", "х", "·", "⋅", "∙", "*", "✕")
        leads = ("was ", "= ", "(", "от ", "| ", "≈", "> ", "", "cork: ")
        tails = (" Pa", "Pa", " %", ")", ".", ", dry", " | 7", "")
        digits = ("47", "1.75", "0.85", "1,75", "350")
        checked = 0

        def check(text, truth, extra=()):
            nonlocal checked
            checked += 1
            false = numbers_in(text) - {Decimal(t) for t in (truth, *extra)}
            if false:
                self.fail(f"{text!r} was read as {sorted(map(str, false))}, truth {truth}")

        for lead, dash, space, number, tail in itertools.product(leads, dashes, spaces, digits, tails):
            extra = ("7",) if "7" in tail else ()
            check(f"{lead}{dash}{space}{number}{tail}", "-" + number.replace(",", "."), extra)
        sup = str.maketrans("-0123456789", "⁻⁰¹²³⁴⁵⁶⁷⁸⁹")
        for lead, sign, time, space, power, tail in itertools.product(
            leads[:6], ("", "−"), times, spaces, ("8", "-3", "12"), tails
        ):
            truth = f"{'-' if sign else ''}1.75E{power}"
            extra = ("7",) if "7" in tail else ()
            for shown in (f"10^{power}", f"10^ {power}", f"10 ^{power}", "10" + power.translate(sup), f"10{power}", f"10 {power}"):
                check(f"{lead}{sign}1.75{space}{time}{space}{shown}{tail}", truth, extra)
        codes = (*range(0x21, 0x30), *range(0x3A, 0x41), *range(0x5B, 0x61), *range(0x7B, 0x7F), *range(0xA1, 0xC0), *range(0x2190, 0x2400, 7))
        parting = set("!&,-./:;<=>?|~+±%°¦→")  # two numbers may stand on both sides of these
        symbols = [chr(c) for c in codes if not chr(c).isalnum() and chr(c) not in parting | {chr(0xAD)}] + list("∗✖″′‴⁎⁕＊＾ˆˇ∘★⊗") + ["**", "^^"]
        signs_of_times = set("*×·∗✖⁎＊⊗")
        for before, odd, after, tail in itertools.product(("", " "), symbols, ("", " "), (" Pa", ") Pa", "} Pa")):
            if odd not in signs_of_times:
                check(f"was 1.75 × 10{before}{odd}{after}8{tail}", "1.75e8", ("8",))
            check(f"was 1.75{before}{odd}{after}10^8{tail}", "1.75e8")
        for odd in ("^(", "^{", "^[", "e", "E", "EE", "е", "Е", "^-^", "^+", " e", "E "):
            check(f"was 1.75 × 10{odd}8 Pa", "1.75e8", ("8",))
        self.assertGreater(checked, 10_000)


class TestNoFalseNumber(unittest.TestCase):
    """Writings whose plain digits are not the number that is meant."""

    CASES = {
        # a factor that also belongs to the numbers before it
        "was 1.2–1.5 × 106 Pa at 25 °C": ("1.2", "1.5"),
        "was 1.2 ± 0.3 × 108 Pa": ("1.2", "0.3"),
        "was 2.5, 3.1 and 4.2 × 104 g/mol": ("2.5", "3.1", "4.2"),
        "was 1,2–1,5 × 106 Pa при 23 °C": ("1.2", "1.5"),
        "life was 1.2 vs. 1.5 × 10^6 cycles": ("1.2",),
        "life was 1.2 & 1.5 × 10^6 Pa": ("1.2",),
        "from ~1.2 to ~1.5 × 10^6 Pa": ("1.2",),
        "was ≥1.2 and ≤1.5 × 10^6 Pa": ("1.2",),
        "was +1.2 to +1.5 × 10^6 Pa": ("1.2",),
        "was 1.2 up to 1.5 million cycles": ("1.2",),
        "between about 1.2 and about 1.5 million cycles": ("1.2",),
        "от 1,2 до около 1,5 млн. цикъла": ("1.2",),
        "was 2.5, 3.1 versus 4.2 × 10^4 g/mol": ("2.5", "3.1"),
        "Издържа 5 мил. цикъла при 10 Hz": ("5",),
        "It survived 5 mil. cycles": ("5",),
        "It survived 1.5 Mio. cycles": ("1.5",),
        # lists
        "held at 120,130,140 °C for": ("120130140", "120", "140"),
        "run at 250,500,750 rpm and": ("250500750", "250", "750"),
        "след 100,200,300 цикъла при": ("100200300", "100", "300"),
        "seen in cork composites15,7 and others": ("15.7", "15", "7"),
        # one number in two pieces
        "diameter of 2 ½ inch": ("2",),
        "diameter of 1 ⅓ mm": ("1",),
        "stayed at 0. 85 MPa after": ("0", "85"),
        "was 1. 75 MPa in": ("1", "75"),
        "was 0∙85 MPa": ("0", "85"),
        "was 0•85 MPa": ("0", "85"),
        "was 10⁶⁻⁷ Ω cm": ("7", "1000000"),
        "was 10^3–5 Pa": ("5", "1000"),
        "Плътност 1.250 kg/m3 и якост 1,75 MPa": ("1.25", "1250"),
        "heated to 298k for 10 min": ("298000", "298"),
        # a dash that may only part a name from its value
        "Твърдост -60 Шор А": ("60",),
        "Време на пресоване -10 мин": ("10",),
        "Density -350 kg/m3": ("350",),
        # flattened exponents
        "conductivity of 4.5 10-4 S/cm": ("4", "4.5"),
        "was 1.75.10-8 m2/s": ("8", "1.75"),
        "was 1.75 (×10-8) m2/s": ("8", "1.75"),
        "was 5.10-3 S/cm": ("3", "5.1"),
        "density of 0.35 g/cm 3 and hardness": ("3",),
        "area of 120 m 2 /g": ("2",),
        "energy of 2.5 kJ/m 2 at": ("2",),
        "плътност 350 кг/м 3": ("3",),
        "was 0.3–030% in": ("30",),
        # 1.2 may share the later power of ten
        "R = 0.1 for 2 × 10⁶ cycles": ("0.1",),
        "was 1.2 for neat PU and 1.5 × 10⁶ Pa for": ("1.2",),
        "E1 = 1.2 and E2 = 1.5 × 10^6 Pa": ("1.2",),
        "was 1.2 [12] versus 1.5 × 10^6 Pa": ("1.2",),
        "was 1.2 (neat) − 1.5 × 10^6 Pa": ("1.2",),
        "was 1.2 for PU and 2.5 million cycles": ("1.2",),
        "about 35.9k in all": ("35900", "35.9"),
    }

    def test_digits_that_are_not_the_number_cannot_be_used(self):
        for text, false in self.CASES.items():
            with self.subTest(text):
                self.assertEqual(read(text) & set(false), set())
                self.assertEqual({e.text for e in expressions(text)} & {*false, *(n.replace(".", ",") for n in false)}, set())

    def test_no_number_is_hidden_by_a_name_or_a_unit(self):
        for text in (
            "It survived 2K pulls.", "cracked after 2K pulses", "passed 2K puncture tests", "Издържа 2К пулсации.",
            "15 N/cm 3 weeks later", "5 kN/m 3 times in a row", "15 N/cm 3 samples failed", "10 mm 3/4 inch",
        ):
            with self.subTest(text):
                found = " ".join(e.text for e in expressions(text))
                self.assertRegex(found, "2" if "2" in text else "3")

    def test_unclear_dashes_and_commas_give_no_number(self):
        for text in ("Твърдост -60 Шор А", "Време на пресоване -10 мин", "Density -350 kg/m3", "variable η∈(0,1] is"):
            with self.subTest(text):
                self.assertEqual(read(text), set())
        for text in ("Pressure 5 MPa and temperature -160 °C were", "Налягане 5 МПа и температура -160 °C"):
            with self.subTest(text):
                self.assertEqual(read(text), {"5"})
        self.assertEqual(read("fillers at 0,5 and 10 phr"), {"10"})

    def test_numbers_beside_them_stay_clear(self):
        for text, want in {
            "1,200,000 cycles and 12,345,000 g/mol": {"1200000", "12345000"},
            "from 10^6 to 10^7 Ω, or 10^6–10^7 Ω": {"1000000", "10000000"},
            "from 1.2 × 10^6-1.8 × 10^6 Pa": {"1200000", "1800000"},
            "at 25 °C it was 1.5 × 10^6 Pa": {"25", "1500000"},
            "held 35.9 %. 12 samples broke": {"35.9", "12"},
            "lasted 100k cycles": {"100000"},
            "R² = 0.98 and k = 2.1 × 10⁻³ s⁻¹": {"0.98", "0.0021"},
            "Poisson's ratio 0.3 and E = 2 × 10⁶ Pa": {"0.3", "2000000"},
            "y = −4.75 + 0.058 ρ − 3.64 × 10^−4 T": {"-4.75"},
            "from 0.10-1 % and Tg -62 °C": {"0.1", "1", "-62"},
            "the range [48], i.e., 10^−3 s": {"48", "0.001"},
            "плака от 2К система и 1K prepolymer, 5 %": {"5"},
        }.items():
            with self.subTest(text):
                self.assertEqual(read(text), want)

    def test_two_limit_signs_are_unclear(self):
        for text in ("was <~5 % after", "was ≥∼5 %", "was ≤ ~5 %", "was > = 5 %", "was =<5 %", "was < or = 5 %", "was &lt;~5 %"):
            with self.subTest(text):
                self.assertEqual([e.numbers for e in expressions(text)], [()])
                self.assertNotIn("5", [e.text for e in expressions(text)])

    def test_html_entities_are_signs(self):
        self.assertEqual([(e.limit, *map(str, e.numbers)) for e in expressions("&minus;5 °C; &lt;7 %; &gt; 8 MPa")], [("", "-5"), ("<", "7"), (">", "8")])

    def test_long_rows_are_read_quickly(self):
        start = time.perf_counter()
        for text in ("Compound 4 " + "phr " * 60 + "Cork 10 20 30", "Batch 1 " + "MPa % kN/m mm3 g/cm3 % " * 9 + "Batch 3", "(" + "1" * 99_999, "(see " + "was 1.75 MPa and 35.9 % in air, " * 1500, "EN " * 33_333):
            expressions(text)
        self.assertLess(time.perf_counter() - start, 15)


if __name__ == "__main__":
    unittest.main()

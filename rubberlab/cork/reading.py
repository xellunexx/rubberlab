"""Reads numbers in text, and never guesses.

A number counts only when its own writing has one meaning and what stands on both sides of it is known. All other
writing (1,037; "- 47"; 1.75 × 108; 1.75 x 10(8)) is one whole unclear expression: it can be repeated exactly as
written, but no number can be taken from it, nor from a part of it.
"""

import html
import re
import unicodedata
from dataclasses import dataclass, replace
from decimal import Decimal
from typing import Iterable

FORMULA = "[formula]"  # stands in a text for a formula that could not be read

_INVISIBLE = dict.fromkeys([0x00AD, 0x200B, 0x200C, 0x200D, 0x2060, 0xFEFF])
_SUPERSCRIPT = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹⁻⁺", "0123456789-+")
_SUBSCRIPT = str.maketrans("₀₁₂₃₄₅₆₇₈₉", "0123456789")
_TEX = {r"\\(?:times|cdot)\b": "×", r"\\pm\b": "±", r"\^\{\s*([-−+]?\s*\d+)\s*\}": r"^\1", r"\$([^$]*)\$": r"\1"}
# Only − surely is a sign. Hyphens and short dashes are one thing; a long dash is mostly punctuation.
_SAME_DASH = dict.fromkeys(range(0x2010, 0x2014), "-") | {0x2015: "—"}
# Marks like ˆ and numbers like ½ and ①, which Python takes for letters
_ODD = dict.fromkeys({*range(0x02B0, 0x0300)} - {0x02C2, 0x02C3, 0x02DA}, "\x04")
_ODD |= {c: "\x04" for c in range(0xB0, 0x3400) if unicodedata.category(chr(c)) == "No"}
_D = "\\-—−"  # for use inside [...]

# Masks keep the length of the text, so that positions stay true.
_UNIT_MASK, _NAME_MASK = "\x02", "\x03"
_DEGREE = "°℃℉˚º"
_CYCLES = r"\s*(?:cycles?|цик(?:ъл|л)\w*)\b"
_ONE_UNIT = (
    rf"(?:[%‰Å]|[{_DEGREE}](?:\s?[CFС])?|\x02++|(?:[kMGTmcdnµμ]?(?:Pa|N|J|W|V|A|Hz|g|m|s|L|l|mol|cal|eV)|h|hrs?|min|sec|days?|d|K|rpm"
    r"|phr|ppm|ppb|dB|wt\.?|vol\.?|pts?|bar|psi|Shore(?:\s?[AD])?|cycles?|цик(?:ъл|л)\w*"
    r"|[кМГмсд]?(?:Па|Н|Дж|г|м|с|л)|ч|час\w{0,2}|мин|дни|ден|об\.?|тегл\.?|Шор)(?![^\W\d_]))"
)
UNIT = rf"{_ONE_UNIT}(?:(?:\s?[/·]\s?|\s)?{_ONE_UNIT})*"
_UNITS = re.compile(
    r"(?<![^\W\d_])(?:[cdkmnµμ]?m|[сдкм]?м)\^?[23](?!\w)"  # m2
    rf"|(?<=[^\W\d_])\^[{_D}]?\^?\d{{1,2}}(?!\w)"  # cm^-3, and a footnote mark after a word
)
_SPLIT_UNIT = re.compile(  # g/cm 3, m 2 /g; but also "15 N/cm 3 weeks later"
    r"(?:[^\W\d_]+/(?:[cdkm]?m|[сдк]?м) (?=[23](?![\w]|[.,]\d))|(?<![^\W\d_])[cdkm]?m (?=[23] ?/[^\W\d_]))"
)
_UNIT_POWER = re.compile(rf"(?<![^\W\d_])(?:[cdkmnµμ]?m|k?g|s|h|min|K|mol)[{_D}][1-4](?![\w]|[.,]\d)")  # cm-3
_CARBON_BLACK = "110|115|121|220|234|326|330|339|347|375|539|550|650|660|762|772|774|990"
_NO_UNIT = rf"(?!\d|[.,:]\d|\s*{_ONE_UNIT})"
_NAMES = re.compile(
    r"\b(?:(?:(?:EN|DIN|BS|БДС)[ /]){0,3}(?:ISO|IEC)(?:[ /](?:IEC|TR|TS|PAS))?[ -]?\d{2,6}"
    r"|(?:(?:DIN|BS|БДС) )?(?:EN|DIN|BS|БДС) ?\d{4,6})"  # shorter ones look like "DIN 120", an abrasion
    rf"(?:-\d{{1,2}})?(?::(?:19|20)\d\d)?(?:,? (?:type|тип) \d\b)?{_NO_UNIT}"
    rf"|\bASTM [A-Z] ?\d{{1,5}}(?:-\d\d(?:\d\d)?[a-z]?)?{_NO_UNIT}"
    rf"|\bC(?:1[0-5]|[1-9])(?:-\d{{1,3}})?(?!\w){_NO_UNIT}"  # a candidate or its batch
    r"|\b(?:CE|CV|CJ)-[0-9A-F]{12}\b"
    rf"|\bN(?:{_CARBON_BLACK})\b"
    r"|\b(?:CO2|H2O|SiO2|TiO2|NH3|CaCO3|Al2O3)\b"
    r"|(?<![\w.,])[23][DД]\b"
    r"|(?<=PU )[12][KК]\b|(?<![\w.,])[12][KК](?=[ -](?:PUR?|ПУ)\b|[ -](?i:polyurethan|полиуретан|system|plaque|prepolymer|binder|adhesive|систем|плак|преполимер|свързв|лепил))"
    r"|(?<![\w.,])\d'?(?:,\d'?)+-(?=butan|pentan|hexan|propan|benz|naphth|phen|diphen|tolu|MDI|TDI|HDI|NDI|BDO)"
)
_PLUS_MINUS = re.compile(r"\+/?[-−]")
_ARROW = re.compile("->|=>")

_T = r"(?:[×·⋅∙•*✕⨯∗＊]|(?<![^\W\d_])[xXхХ](?![^\W\d_]))"  # multiplication signs
_PLAIN = r"(?>\d+(?:[.,'’]\d+)*|(?<![\w.,])\.\d+)"
_N = _PLAIN.replace("[.,'’]", r"(?:[.,'’]|[·⋅∙•](?!10(?!\d)))")  # 0·85 has a raised decimal point, 1.75·10 a multiplication
_POWER = rf"10\s*\^\s*(?P<p%d>[+{_D}]?\s?\d{{1,3}})(?!\d|[.,]\d|[{_D}]\d{{1,2}}(?!\d|[.,]\d|\s*{_T}|\s*\^))"  # not 10^6-7
_ATOM = re.compile(
    "|".join(
        (
            rf"\(\s*(?P<a>[{_D}]?{_PLAIN})\s*(?:(?:±|-|to|до)\s*(?P<b>{_PLAIN})\s*)?\)\s*{_T}\s*{_POWER % 1}",
            rf"(?P<odd>\([^()|]{{0,80}}\d[^()|]{{0,80}}\)\s*{_T}\s*10(?!0)[\s^+{_D}]*\d{{1,3}}(?:[.,]\d+)*)",
            rf"(?P<mark>{re.escape(FORMULA)})",
            rf"(?P<m>{_PLAIN})\s*{_T}\s*{_POWER % 2}",
            _POWER % 3,
            r"(?P<group>[1-9]\d{0,2}(?:\s0\d\d)+(?!\d|[.,]\d))",
            rf"(?P<cycles>(?:[1-9]\d{{1,2}}|[1-9]\d{{0,2}}\s\d{{3}})(?:\s\d{{3}})+(?={_CYCLES}))",  # not "sample 3 250 cycles"
            rf"(?P<n>{_N})(?P<e>[eE][+{_D}]?\d{{1,3}}(?!\w))?(?P<k>k(?!\w))?(?P<note>\s*\^\s*[+{_D}]?\d+(?:[.,{_D}]\d+)*)?",
        )
    )
)
_MULTIPLIER = re.compile(
    r"[\s-]*(?:hundred|thousand|million|billion|trillion|dozen|милион|милиард|хиляд|стотиц)\w*|\s*(?:mln|bn|млн|млрд|хил)\b"
    rf"|\s*(?i:mill?|mio|мил)\b\.?(?={_CYCLES})|\s+k\b|\s*к\b|[MМ]\b|\s*[KКMМ](?={_CYCLES})"
)
_LIMIT = re.compile(r"(<=|>=|[<>≤≥⩽⩾≦≧≲≳˂˃＜＞~∼≈])\s*$")
_SAME_LIMIT = dict.fromkeys(("<=", "⩽", "≦", "≲"), "≤") | dict.fromkeys((">=", "⩾", "≧", "≳"), "≥")
_SAME_LIMIT |= {"˂": "<", "＜": "<", "˃": ">", "＞": ">", "~": "≈", "∼": "≈"}

_LAST_DASH = re.compile(rf"([{_D}])(\s*)$")
_AFTER_NUMBER = re.compile(rf"\s*(?:{UNIT}\s*)?")
_AFTER_NUMBER_AND_DASH = re.compile(rf"\s*(?:{UNIT}\s*)?[{_D}]\s*")
_LIST = re.compile(rf"\s*(?:[{_D}]|±|to|до|/|;|,?\s*(?:and|or|и|или)|,)\s*[{_D}]?\s*")
_TIMES = re.compile(rf"\s*{_T}\s*")
_LOST_POWER = re.compile(r"10[1-9]\d?")  # in 1.75 × 108
_NO_SHARED_FACTOR = re.compile(rf"[|;]|\s\+\s|[.!?]\s+[A-ZА-Я]|(?<![^\W\d_]){_ONE_UNIT}")
_EQUATION = re.compile(rf"([^\W\d_]*)\d*\s*(?<![<>])=\s*[+{_D}]?\s*$")
_BESIDE_FORMULA = re.compile(rf"[\s{_D}±]*(?:{_T}\s*)?")

# The closed lists of what may stand beside a number
_FOOTNOTE = r"(?:[*†‡§]+|\^(?:[a-z]|[*†‡§])(?:,[a-z])*)(?=[\s|,.;:)\]]|$)"
_CLOSERS = rf"(?:[)\]}}\"'”’»]|\s?{_FOOTNOTE})*"
_PARTING = r"(?:[,;:/=&+|<>≤≥≈→…±]|[.!?](?=\s|$))"
_SYMBOLS_BETWEEN = re.compile(rf"{_CLOSERS}(?:\s|{_PARTING}|[{_D})\]}}])+(?:[(\[{{\"'“„«]\s*)*(?:[<>≤≥≈˂˃]\s*)?[+{_D}]?\s*")
_WORD_OR_SIGN = rf"(?:[^\W_]|[\x02\x03%‰{_DEGREE}Å(\[{{\"'“„«|<>≤≥≈˂˃~=±+/&→…,;:.!?)\]{_D}])"
_RIGHT = re.compile(
    rf"\s?{UNIT}|[AD](?!\w)|(?:st|nd|rd|th)\b|[{_D}/:=±→]\s*{_WORD_OR_SIGN}"
    rf"|\s*{_T}\s*[(+{_D}]?\s*\d"
    rf"|{_CLOSERS}[.,;:!?…]*(?:$|[|)\]{_D}/]|\s+(?:$|{_WORD_OR_SIGN}))"
)
_FACTOR_AFTER = re.compile(rf"\s*(?:{UNIT})?\s*[(\[]\s*(?:{_T}|10\s*\^)")  # 1.75 (×10^8 Pa)
_LEFT = re.compile(
    rf"(?:^|[^\W\d_]|[\"'“„«|:;,=/±+→&{_D}\x02\x03]|(?<![\d{_D}])[(\[]|(?:^|\s)\{{|\d\s*{_T}\s*"
    rf"|(?:^|[^\W_]|[\x02\x03%‰{_DEGREE}Å)\]\"'”’».,;:!?…|(\[“„«=±+/&→†‡§*×{_D}])\s+)$"
)
_SPLIT_LIMIT = re.compile(r"[<>]\s*(?:(?:or|или)\s)?\s*=\s*$")  # > = 5, < or = 5
_OPENER = re.compile(r"(?:^|[(\[\"'“„«|:;,=/<>≤≥≈~±+→])\s*$")
_BEFORE_MINUS = re.compile(  # "Hardness -60" may only part a name from its value
    r"\b(?:Tg|Tm|to|from|of|at|is|was|were|are|and|or|than|by|about|approximately|near|around|below|above|with|between|until"
    r"|до|от|при|е|беше|бе|са|бяха|около|на|и|или|под|над|между|с|със)\s+$",
    re.I,
)


@dataclass(frozen=True)
class Expression:
    """One number, or one piece of unclear writing. `numbers` is empty when it is unclear."""

    text: str
    numbers: tuple[Decimal, ...]
    limit: str  # ≤ < > ≥ ≈ or nothing
    start: int  # place in clean(text), with the limit sign
    end: int


@dataclass(frozen=True)
class _Item:
    start: int
    end: int
    gap: str  # what stands between the item before and this one
    numbers: tuple[Decimal, ...] = ()
    raw: str = ""  # digits of a plain number, else empty
    scaled: bool = False  # has a power of ten or a word like million, which may also belong to the numbers before it
    mark: bool = False
    ten: bool = False  # ends in a 10 that may have lost an exponent: 10-3, 4.5 10-3


def clean(text: str) -> str:
    """10⁸ becomes 10^8, CO₂ becomes CO2, simple TeX and HTML signs become text, and invisible characters go."""
    text = re.sub(r"&(?:#\w+|[a-zA-Z]+);", lambda m: html.unescape(m[0]), text)
    text = text.translate(_INVISIBLE).translate(_SUBSCRIPT)
    if "\\" in text or "^{" in text:
        for pattern, plain in _TEX.items():
            text = re.sub(pattern, plain, text)
    return re.sub("[⁰¹²³⁴-⁹⁻⁺]+", lambda m: "^" + m[0].translate(_SUPERSCRIPT), text)


def same_dashes(text: str) -> str:
    return text.translate(_SAME_DASH)


def _masked(text: str, names: list[str]) -> str:
    def hide(char: str):
        return lambda m: char * len(m[0])

    def unit_power(m: re.Match[str]) -> str:
        before = m.string[max(0, m.start() - 2) : m.start()]
        is_range = re.search(r"\d\s?$", before) and re.match(rf"\s*{_ONE_UNIT}", m.string[m.end() :])
        return m[0] if is_range else hide(_UNIT_MASK)(m)  # "2 h-4 h" against "g cm-3"

    text = text.translate(_ODD)
    if names:
        text = re.sub(rf"(?<!\w)(?:{'|'.join(names)})(?!\w)", hide(_NAME_MASK), text)
    text = _PLUS_MINUS.sub(lambda m: "±".rjust(len(m[0])), text)
    text = _ARROW.sub(" →", text)
    text = re.sub(rf"(?<=\d)( ?)[~∼～÷]\1(?=[{_D}]?\d)", r"\1-\1", text)  # 0.4~0.5, 20÷30
    text = re.sub(r"\b(?:minus|минус)\s+(?=\d)", lambda m: "−".rjust(len(m[0])), text, flags=re.I)
    text = _UNIT_POWER.sub(unit_power, _UNITS.sub(hide(_UNIT_MASK), text))
    return _NAMES.sub(hide(_NAME_MASK), text)


def _value(raw: str, before: str, rest: str, decimal_comma: bool) -> Decimal | None:
    """A plain number; None when the marks in it can mean two things."""
    counted = re.match(_CYCLES, rest)  # cycles are whole, so 100,000 cycles has no decimals
    if re.fullmatch(r"0\d\d+", raw):
        return None  # 030 may have lost its decimal point
    if re.fullmatch(r"\d*\.?\d+", raw):
        unclear = re.fullmatch(r"[1-9]\d{0,2}\.\d{3}", raw) and (counted or raw.endswith("000"))
        return None if unclear else Decimal(raw)
    if re.fullmatch(r"[1-9]\d{0,2}(?:,\d{3})+(?:\.\d+)?", raw):
        in_list = re.fullmatch(r"\d{3},.*(?<!,000)", raw) and "." not in raw  # 120,130,140 °C
        return Decimal(raw.replace(",", "")) if not in_list and (counted or re.search(r",.*[,.]", raw)) else None
    if not re.fullmatch(r"\d+,\d+", raw):
        return None
    whole, part = raw.split(",")
    in_list = not (decimal_comma and whole[0] == "0") and re.match(r"\s*(?:,\s*)?(?:,|&|and|or|и|или)\s*\d+(?![.,]?\d)", rest)  # 10,20 and 30
    cited = before[-1:] in ("[", "^") or re.match(r"-[^\W\d_]", rest)  # [9,32], 1,4-butane
    cited = cited or not decimal_comma and re.search(r"[^\W\d_]{2}$", before)  # composites15,7
    cited = cited or not decimal_comma and before[-1:] == "(" and rest[:1] in ("]", ")") and len(part) == 1  # (0,1]
    falls = int(part) < int(whole) and part[-1] != "0"  # lists and 1,4-butane rise, so 35,9 is no list
    return None if in_list or cited or not (decimal_comma or whole == "0" or falls) else Decimal(raw.replace(",", "."))


def _power(text: str) -> int:
    return int(re.sub(r"\s", "", re.sub(f"[{_D}]", "-", text)))


def _item(m: re.Match[str], gap: str, decimal_comma: bool) -> _Item:
    text, rest = m.string, m.string[m.end() : m.end() + 60]
    item = _Item(m.start(), m.end(), gap)
    if m["mark"]:
        return replace(item, mark=True)
    if m["odd"]:
        return replace(item, scaled=True)
    for power in ("p1", "p2", "p3"):
        if m[power]:
            parts = [re.sub(rf"^[{_D}]", "-", p) for p in (m["a"], m["b"], m["m"]) if p] or ["1"]
            found = [_value(p.lstrip("-"), "", "", decimal_comma) for p in parts]
            if None in found:
                return replace(item, scaled=True)
            signed = (-v if p[0] == "-" else v for v, p in zip(found, parts))
            return replace(item, numbers=tuple(v.scaleb(_power(m[power])) for v in signed), scaled=True)
    if m["group"] or m["cycles"]:
        return replace(item, numbers=(Decimal(re.sub(r"\s", "", m[0])),))
    before = text[max(0, m.start() - 2) : m.start()]
    after_word = re.search(r"[^\W\d_]\.$", before)  # "approx.85" is 85 or .85
    lost_power = m["note"] and re.search(r"(?:^|\D)10$", m["n"]) or m["e"] and (m["note"] or m["n"] == "10")  # 2.10^6, 10E6
    kelvin = m["k"] and not re.match(rf"\s*{_ONE_UNIT}", rest)  # 298k
    dotted = re.fullmatch(r"[1-9]\d{0,2}\.\d{3}", m["n"]) and decimal_comma and re.search(r"\d,\d{1,2}(?!\d)", text)  # 1.250 beside 1,75
    number = None if after_word or lost_power or kelvin or dotted else _value(m["n"], before, rest, decimal_comma)
    if number is not None:
        number = number.scaleb((_power(m["e"][1:]) if m["e"] else 0) + (3 if m["k"] else 0))
    item = replace(item, numbers=() if number is None else (number,), scaled=bool(m["e"] or m["k"]))
    many = None if m["k"] else _MULTIPLIER.match(text, m.end())
    if many:
        return replace(item, end=many.end(), numbers=(), scaled=True)
    ten = bool(re.search(r"(?:^|\D)10$", m["n"])) and not re.match(r"0?[.,]", m["n"])
    return item if m["e"] or m["k"] else replace(item, raw=m["n"], ten=ten)


def _joined(before: _Item, item: _Item, lone_power: bool) -> bool:
    """Whether two neighbours are one unclear expression."""
    gap = item.gap
    if "|" in gap:
        return False  # two table cells
    if before.mark or item.mark:
        return bool(_BESIDE_FORMULA.fullmatch(gap))
    if not gap.strip() or re.fullmatch(rf"\s*[eEеЕ]\s*[+{_D}]?\s*", gap):  # 85 512
        return True
    if re.fullmatch(r"\.\s+", gap) and before.raw.isdigit():  # 0. 85
        return True
    dash = _LAST_DASH.search(gap)
    if dash and _AFTER_NUMBER.fullmatch(gap[: dash.start()]):
        if before.ten and not gap[: dash.start()].strip() and re.fullmatch(r"1?\d", item.raw):
            return True  # 10-3 may be a power that lost its superscript
        return gap[: dash.start()][-1:].isspace() and not dash[2]  # 20 -40
    if _TIMES.fullmatch(gap):
        return before.scaled or not before.numbers or not item.numbers or bool(_LOST_POWER.fullmatch(item.raw))
    if re.fullmatch(rf"\s?{UNIT}", gap):  # 9.2%1.9% of two table cells
        return True
    if re.search(rf"[^\W_]|[\x02\x03%‰{_DEGREE}Å]", gap):
        return False  # words or units stand between them
    if not _SYMBOLS_BETWEEN.fullmatch(gap):  # 10(8), 10ˆ8, 10**8
        return True
    after_times = before.raw == "10" and _TIMES.fullmatch(before.gap)
    return (lone_power or bool(after_times)) and not re.search(rf"{_PARTING}|[{_D}]", gap)


def _signed(item: _Item, has_before: bool) -> _Item:
    """The item with its own sign, or without numbers when the sign is unclear."""
    dash = _LAST_DASH.search(item.gap)
    if not dash:
        return item
    left = item.gap[: dash.start()]
    if has_before and _AFTER_NUMBER.fullmatch(left):
        return item  # 0.4-0.5
    after_range = has_before and _AFTER_NUMBER_AND_DASH.fullmatch(left)  # the second dash of -60–-40
    in_clause = has_before and not re.search(r"[,;:|]|\.\s+[A-ZА-Я]", left)  # 500 rpmx –1000 is hardly a minus
    named = _BEFORE_MINUS.search(left) or dash[1] == "−" and not in_clause
    place = after_range or _OPENER.search(left) or left[-1:].isspace() and named
    sure = place and (dash[1] == "−" or dash[1] == "-" and not dash[2])
    start = item.start - len(dash[0])
    if not sure or not item.numbers:
        return replace(item, start=start, numbers=(), raw="")
    return replace(item, start=start, numbers=(-item.numbers[0], *item.numbers[1:]), raw="")


def _merged(before: _Item, item: _Item, scaled: bool) -> _Item:
    return replace(before, end=item.end, numbers=(), raw="", scaled=scaled, mark=before.mark and item.mark, ten=item.ten)


def _share_factor(text: str, items: list[_Item], item: _Item) -> None:
    """In "1.2 vs. 1.5 × 10^6" the factor may belong to 1.2 too, whatever word stands between them."""
    gap = item.gap
    own = _EQUATION.search(text[max(0, item.start - 40) : item.start])
    for i in range(len(items) - 1, -1, -1):
        before = items[i]
        if before.gap.endswith("[") and gap.startswith("]"):  # a citation: 1.2 [12] versus 1.5 × 10^6
            gap = before.gap + gap
            continue
        if own and len(own[0]) > item.start - before.end:  # the 2 of E2 = 1.5 × 10^6
            gap = before.gap + gap
            continue
        other = _EQUATION.search(text[max(0, before.start - 40) : before.start])
        if "=" in gap and not (own and own[1] and other and own[1] == other[1]):  # E1 = 1.2 and E2 = 1.5 × 10^6 may share it
            return
        if before.scaled or before.mark or len(gap) > 25 or _NO_SHARED_FACTOR.search(gap):
            return
        items[i] = replace(before, end=before.end + re.match(r"\s*\S*", gap).end(), numbers=(), raw="")
        gap = before.gap


def _widened(text: str, start: int, end: int) -> tuple[int, int]:
    """The place of a number, widened over its surroundings where they are not known."""
    right = text[end : end + 40]
    if not _RIGHT.match(right) or _FACTOR_AFTER.match(right):
        end += re.match(r"\s*[^\s|]*", right).end()
    left = text[max(0, start - 40) : start]
    if not _LEFT.search(left) or _SPLIT_LIMIT.search(left) or left[-1:] == "=" and text[start] in "<>":
        start -= len(re.search(r"[^\s|]*\s*$", left)[0])
    return start, end


def _split_unit(text: str, start: int) -> int:
    """Length of the unit whose exponent this digit may be."""
    for m in _SPLIT_UNIT.finditer(text, max(0, start - 20), start + 4):
        if m.end() == start:
            return len(m[0])
    return 0


def _line(line: str, masked: str, decimal_comma: bool) -> list[Expression]:
    items: list[_Item] = []
    for m in _ATOM.finditer(masked):
        item = _item(m, masked[items[-1].end if items else 0 : m.start()], decimal_comma)
        lone_power = bool(m["p3"])
        split_unit = item.raw in ("2", "3") and _split_unit(masked, item.start)
        if split_unit:
            item = replace(item, start=item.start - split_unit, numbers=(), raw="")
        if items and _joined(items[-1], item, lone_power):
            lost_power = _TIMES.fullmatch(item.gap) and _LOST_POWER.fullmatch(item.raw)
            item = _merged(items.pop(), item, item.scaled or bool(lost_power))
        elif lone_power and re.search(rf"{_T}\s*$", item.gap):  # 1.75 Pa × 10^8
            near = items and len(item.gap) < 15 and not re.search(r"[|;]", item.gap)
            item = _merged(items.pop(), item, True) if near else replace(item, numbers=())
        else:
            item = _signed(item, bool(items))
        if not item.numbers and items and masked.startswith("10", item.start) and _TIMES.fullmatch(item.gap):
            item = _merged(items.pop(), item, True)  # 1.75 × 10 -3
        while item.scaled and items and not items[-1].scaled and not items[-1].mark and _LIST.fullmatch(item.gap):
            item = _merged(items.pop(), item, True)  # 1.2-1.5 × 10^6
        if item.scaled:
            _share_factor(masked, items, item)
        items.append(item)

    found: list[Expression] = []
    for item in items:
        if item.mark:
            continue
        start, end, numbers = item.start, item.end, item.numbers
        limit = _LIMIT.search(masked[max(0, start - 4) : start])
        outer = start - len(limit[0]) if limit else start
        sign = _SAME_LIMIT.get(limit[1], limit[1]) if limit else ""
        if numbers:
            wide = _widened(masked, outer, end)
            if wide != (outer, end):
                (start, end), numbers, sign = wide, (), ""
                outer = start
                if found and _TIMES.fullmatch(item.gap):  # 1.75 × 10^n
                    start = outer = found.pop().start
        else:
            for opener, closer in ("()", "{}", "[]"):
                if masked.count(opener, start, end) > masked.count(closer, start, end) and masked.startswith(closer, end):
                    end += 1  # 10(8)
            word = re.search(r"[^\W\d_]{2,}$", masked[max(0, start - 40) : start])  # composites15,7
            start -= len(word[0]) if word else 0
        shown = "".join(char if char > "\x04" else line[i] for i, char in enumerate(masked[start:end], start))
        found.append(Expression(" ".join(shown.split()), numbers, sign, outer, end))
    return found


def expressions(text: str, names: Iterable[str] = (), single: bool = False) -> list[Expression]:
    """Every number and every unclear piece of writing, in order.

    `names` are known names that may hold digits. `single`: the text is one value, so a comma in it parts no list.
    """
    known = sorted((re.escape(same_dashes(n)) for n in names if re.match(r"[^\W\d_]", n)), key=len, reverse=True)
    found, offset = [], 0
    for line in same_dashes(clean(text)).split("\n"):  # a new line is a new paragraph or table row
        decimal_comma = single or bool(re.search("[а-яА-Я]{2}", line))
        found += [replace(e, start=e.start + offset, end=e.end + offset) for e in _line(line, _masked(line, known), decimal_comma)]
        offset += len(line) + 1
    return found


def numbers_in(text: str) -> set[Decimal]:
    return {number for expression in expressions(text) for number in expression.numbers}

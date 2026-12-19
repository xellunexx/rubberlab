"""Append-only experiment ledger. The database refuses what it can check; this module checks numbers against quotes.

Not caught here, so the judge must look: numbers written as words, a right number quoted for the wrong property or unit,
and a factor that stands only in a table heading.
"""

import ast
import json
import re
import sqlite3
import unicodedata
import uuid
from bisect import bisect_right
from collections import Counter
from contextlib import contextmanager
from dataclasses import dataclass, replace
from decimal import Decimal, DecimalException
from functools import lru_cache
from pathlib import Path
from typing import Any, Iterable, Iterator

from rubberlab.cork import evidence, fetch
from rubberlab.cork.reading import UNIT, Expression, clean, expressions, same_dashes
from rubberlab.domain.errors import RubberlabError
from rubberlab.store import sqlite_store

TEXT_FIELDS = ("hypothesis", "tried", "result", "why_failed", "next_step", "idea")
PLAN_FIELDS = ("hypothesis", "next_step", "idea", "open_questions")
ENTRY_KEYS = {"candidate_id", "view", "supersedes", "open_questions", "values", "settings", "new_evidence", *TEXT_FIELDS}
VALUE_KEYS = {"property_code", "value_text", "unit", "epistemic_tag", "calculation", "evidence_id"}
SETTING_KEYS = {"setting_code", "value_text", "unit", "batch_ref"}
EVIDENCE_KEYS = {"evidence_id", "kind", "url", "quote", "read_level", "laboratory_result_id"}

# Units of settings, as in migration 0011, with their writing in texts. No plain %, kN/m or Shore: those are units of results.
_SHARE = (  # 18 % binder by weight, but not "18 % strength by weight"
    r"%\s?(?:(?:cork|binder|granul\w*|fillers?|rubber|prepolymer|polyol|latex|resin|solvent|catalyst|plasti[cs]i[sz]er|crosslinker|additive|PU"
    r"|корк\w*|свързващо|гранул\w*|пълнител|каучук|преполимер|полиол|латекс|смола|разтворител|катализатор|пластификатор|омрежител|добавка|ПУ) ){0,2}"
)
_KIND = (
    r"(?:(?:freeze[- ]thaw|thermal|heating|flex(?:ing)?|fatigue|bending|compression|tensile|tear|test|cork|dumbbell|round|square|new|fresh|aged"
    r"|пробни|опитни|нови|коркови|тънки) )?"
)
SETTING_UNITS = {
    "°C": r"(?:°\s?[CС]|℃|degrees? C(?:elsius)?|градуса? (?:[CС]|по Целзий))", "MPa": "(?:MPa|МПа)", "bar": "(?:bar|бара?)", "kN": "(?:kN|кН)",
    "t": r"(?:t|tonnes?|т(?!\.\s?е)|тона?)", "s": r"(?:s|sec|seconds?|сек|секунд\w*)", "min": r"(?:min|minutes?|мин|минут\w*)",
    "h": r"(?:h|hrs?|hours?|ч|час\w*)", "days": "(?:d|days?|ден|дни|дена)", "µm": "(?:[µμ]m|мкм)", "mm": "(?:mm|мм)", "cm": "(?:cm|см)",
    "mm/min": r"(?:mm\s?/\s?min|мм\s?/\s?мин)", "m/s": r"(?:m\s?/\s?s|м\s?/\s?с)", "°C/min": r"°\s?[CС]\s?/\s?(?:min|мин)",
    "rpm": r"(?:rpm|r\s?/\s?min|об\.?\s?/\s?мин|оборота(?:\s?/\s?мин| в минута))", "g": "(?:g|grams?|г|грама?)", "kg": "(?:kg|kilograms?|кг|килограма?)",
    "g/m2": r"(?:g\s?/\s?m\^?2|г\s?/\s?м\^?2)", "kg/m3": r"(?:kg\s?/\s?m\^?3|кг\s?/\s?м\^?3)",
    "vol%": rf"(?:(?:vol|об)\.?\s?%|{_SHARE}(?:by volume|vol|об|по обем))", "wt%": rf"(?:(?:wt|тегл)\.?\s?%|{_SHARE}(?:by weight|by mass|wt|тегл|по маса|по тегло))",
    "phr": "phr", "% RH": r"%\s?(?:RH|relative humidity|(?:относителна )?влажност)", "ratio": "",
    "cycles": rf"{_KIND}(?:cycles?|цик(?:ъл|л)\w*)",
    "pieces": rf"{_KIND}(?:pieces|specimens|samples|strips|plaques|sheets|layers|dumbbells|проби|образеца|образци|ленти|плаки|листа|слоя|лопатки|тела)",
}
# 160-170 °C; 5, 10 and 20 min. Then the unit, which must not go on: 5 kN is not 5 kN/m, nor mm^3, nor min-1
_MORE_NUMBERS = r"(?P<more>(?:[ \t]*(?:[-—−±/,]|,?[ \t]*\b(?:to|до|and|и|or|или)\b)[ \t]*\d+(?:[.,]\d+)?){0,8})"
_UNIT_ENDS = (
    r"(?![^\W_]|\^|\s?[/·⋅*]\s?[^\W\d_]|[-−]\d|\s?[%‰√]|\.[^\W\d_]| (?:per|cubed|squared|loss|change|swelling)\b"
    r"| на (?:квадратен |кубичен )?(?:милиметър|сантиметър|метър|мм|см|м|минута|час|секунда)\b)"
)
_SETTING_AFTER = {unit: re.compile(rf"{_MORE_NUMBERS}[ \t]?-?{writing}{_UNIT_ENDS}") for unit, writing in SETTING_UNITS.items() if unit != "ratio"}
_SETTING_AFTER["ratio"] = re.compile(rf"(?P<more>)(?!\s?{UNIT}|\s?[-—−±/:]\s?\d)")
_PLAIN_PERCENT = re.compile(rf"{_MORE_NUMBERS}[ \t]?%{_UNIT_ENDS}")
_HUMIDITY_BEFORE = re.compile(r"(?:\bhumidity|\bRH|\bвлажност(?:та)?)(?: (?:at|of|to|is|was|от|е|на|до))?[\s:=]*$", re.I)
_RATIO_BEFORE = re.compile(
    r"\b(?:(?:NCO(?:\s?[/:]\s?OH)?|isocyanate|mix(?:ing)?)[ -](?:ratio|index)|(?:изоцианатен|NCO) индекс|съотношение(?:то)? (?:на )?(?:NCO\s?[/:]\s?OH|смесване))"
    r"(?: (?:of|at|to|is|was|от|е|на))?[\s:=]*$",
    re.I,
)

_AGENT = re.compile(r"[a-z][a-z0-9]*(-[a-z0-9]+)*")
_EVIDENCE_ID = re.compile(r"[A-Z][A-Z0-9-]*")
_PROPERTY = re.compile(r"[a-z][a-z_]*")
# Wording that presents a number as our own result. This only helps the author: `show` labels every number by its value row.
_MEASURING = re.compile(r"\b(?:re)?measur(?:e[ds]?|ing|ements?)\b|\b(?:измер|премер|замер(?!з|ъз))\w*", re.I)
_SURELY_OURS = re.compile(r"\b(?:MEASURED|ИЗМЕР\w*)\b|\b(?i:(?:измер|премер|замер)(?:их|ихме|вам|ваме))\b")
_OWN = re.compile(
    r"(?<!\bnot )(?<!\bnot by )\b(?:we|our|ours|us|I|my|in-house|(?:in the|the) lab|ние|наш\w*|нас|мо[йяе]|лаборатор\w*)\b", re.I
)
_RESULT = re.compile(
    r"\b(?:reached|gave|got|obtained|recorded|tested|broke|kept|showed|achieved|found|saw|observed|survived|held|yielded|withstood|lasted"
    r"|(?:получ|отчет|изпит|достиг|постиг|издърж|скъса|показа|запаз|устоя)\w*)\b",
    re.I,
)
_OUR_RESULT = re.compile(r"\b(?:получ|отчет|изпит|достиг|постиг|установ)\w*хме\b", re.I)
_CONDITION = re.compile(r"tested|held|kept|изпит\w*", re.I)  # "we held it at 165 °C" tells what we did, not what came out
_SOURCE = re.compile(
    r"\b(?:B\d{2}|literature|papers?|articles?|authors?|others|published|report(?:s|ed)?|sources?|et al"
    r"|литератур\w*|стати\w*|автор\w*|други|публик\w*|източни\w*)\b",
    re.I,
)
_NO_SOURCE = re.compile(  # words of _SOURCE that mean something else in a recipe
    r"\b(?:release|sand|abrasive|filter|baking|silicone)[- ]?papers?\b|\b(?:heat|power|light|UV) sources?\b|\bстатичн\w*"
    r"|\breport (?:the |their )?(?:mean|average|median|spread|result)s?\b",
    re.I,
)
_SETTING_SENTENCE_END = re.compile(r"\n|(?<!\bal)(?<!\bref)(?<!\bet)(?<!\bDr)(?<!\bProf)(?<!\bд-р)(?<!\bпроф)[.!?]\s+(?=[A-ZА-Я])")
_DENIAL = re.compile(
    r"(?:\b(?:not|never|no|none|nothing|neither|nor|without|instead of|rather than|не|няма\w*|без|вместо|нито|нищо)|n't)"
    r"(?: (?:a|an|any|the|of|it|this|that|is|are|was|were|been|be|to|as|yet|here|have|has|our|own|value|values|number|numbers|label|claim|claimed"
    r"|tagged|labelled|marked|shown|presented|е|са|беше|бяха|още|все|има|като|наш\w*|представен[ао]?|представени|отбелязан[ао]?|стойност|стойности))*\s*$",
    re.I,
)
# In plans: words that make the claim a wish, and words that do so only in a clause without numbers
_WISH = re.compile(
    r"\b(?:must|should|shall|will|if|whether|to be|needs?|трябва|ще|да|ако|дали)\b|\bto\s*$"
    r"|^\W*(?:make|repeat|get|take|find|replace|направ\w*|повтор\w*|нужн\w*)\b",
    re.I,
)
_WISH_AFTER = re.compile(r"^[^\d]{0,40}\b(?:must|should|shall|will|needs? to|has to|трябва|ще)\b", re.I)
_WISH_VERB = re.compile(r"(?:re)?measur(?:e|ing)|измер(?:и|им|я|ете)", re.I)
_LATER = re.compile(r"\b(?:after|before|once|until|when|compare|след като|преди|когато|сравн\w*)\b", re.I)
_CLAUSE = re.compile(r"[,;:](?!\d)")
_SENTENCE_END = re.compile(r"(?<!\bacc)(?<!\bca)(?<!\bapprox)(?<!\bfig)(?<!\bок)(?<!\bприбл)(?<!\bсъгл)[.!?]\s+(?=[A-ZА-Я])", re.I)
_JOINER = re.compile(rf"(?:\s?{UNIT})?\s*(?:(?P<spread>±|\+/?[-−])|[-—−~∼～÷]|to|до|(?P<both>and|и))\s*[-−]?\s*")
_UNIT_AFTER = re.compile(rf"\s?({UNIT})")
_TARGET_BEFORE = re.compile(r"\b(?:target|цел(?:та)?)(?:\s+(?:of|is|was|от|е|беше))?(?:\s+(?:at least|at most|поне|най-много))?[\s(:]*$", re.I)
_TARGET_AFTER = re.compile(rf"\s*(?:{UNIT}\s*)?(?i:target|цел)\b")
_FACTORS = {Decimal(10), Decimal(1000), Decimal(10**6)}  # for units, as kPa to MPa


def _key(e: Expression) -> Any:
    return e.numbers or e.text


def _pairs(text: str, found: list[Expression]) -> set[tuple]:
    """Two numbers joined as a range or as a mean with its spread."""
    text = same_dashes(clean(text))
    pairs = {((e.numbers[0],), bool(re.search(r"±|\+/?[-−]", e.text)), (e.numbers[1],)) for e in found if len(e.numbers) == 2}
    for a, b in zip(found, found[1:]):
        joiner = _JOINER.fullmatch(text[a.end : b.start])
        units = [_UNIT_AFTER.match(text, e.end) for e in (a, b)]
        if units[0] and not (units[1] and units[0][1] == units[1][1]) or re.search(r"±\s*$", text[: a.start]):
            continue  # 12 MPa ± 5 %; 20 ± 2 °C to 50 °C
        if joiner and (not joiner["both"] or re.search(r"\b(?:between|между)\s*$", text[: a.start], re.I)):
            pairs.add((_key(a), bool(joiner["spread"]), _key(b)))
    return pairs


@dataclass(frozen=True)
class _Facts:
    """What may be used: numbers with their limit sign, pairs, and unclear writing, which may only be repeated."""

    numbers: frozenset[tuple[str, Decimal]] = frozenset()
    unclear: frozenset[tuple[str, str]] = frozenset()
    pairs: frozenset[tuple] = frozenset()

    @classmethod
    def of(cls, *texts: str, names: Iterable[str] = (), single: bool = False, any_limit: bool = False) -> "_Facts":
        read = [(text, expressions(text, names, single)) for text in texts]
        found = [e for _, part in read for e in part]
        return cls(
            # ≈ may be left out, and a plan may name the number of a limit
            frozenset((limit, n) for e in found for n in e.numbers for limit in {e.limit, "" if any_limit else e.limit.replace("≈", "")}),
            frozenset((e.limit, e.text) for e in found if not e.numbers),
            frozenset(pair for text, part in read for pair in _pairs(text, part)),
        )

    def __or__(self, other: "_Facts") -> "_Facts":
        return _Facts(self.numbers | other.numbers, self.unclear | other.unclear, self.pairs | other.pairs)

    def __bool__(self) -> bool:
        return bool(self.numbers or self.unclear)

    def operands(self) -> frozenset[Decimal]:
        return frozenset(n for limit, n in self.numbers if not limit)

    def has(self, e: Expression) -> bool:
        if (e.limit, e.text) in self.unclear and not (e.numbers and re.match(r"[-—−](?!\d+,)|[-—]", e.text)):  # "–80" reads -80 only when alone
            return True
        return bool(e.numbers) and all((e.limit, n) in self.numbers for n in e.numbers)

    def settles(self, e: Expression) -> bool:
        """A value row settles what 1,940 or 1,75 means in the text beside it."""
        comma = not e.numbers and re.fullmatch(r"([-−]?\d+),(\d{1,3})", e.text)
        meanings = {comma[1] + "." + comma[2], comma[1] + comma[2] if len(comma[2]) == 3 else "0"} if comma else ()
        return any((e.limit, Decimal(n.replace("−", "-"))) in self.numbers for n in meanings)

    def missing(self, found: Iterable[Expression]) -> list[str]:
        return [e.limit + e.text for e in found if not self.has(e) and not self.settles(e)]


def _bad(message: str) -> RubberlabError:
    return RubberlabError("INVALID_ARGUMENTS", message)


@contextmanager
def writing(db_path: Path) -> Iterator[sqlite3.Connection]:
    """One transaction. Leaving it by an error stores nothing."""
    sqlite_store._ensure_initialized(db_path)
    con = sqlite_store._connect(db_path)
    try:
        con.execute("BEGIN IMMEDIATE")
        yield con
        con.execute("COMMIT")
    except sqlite3.IntegrityError as exc:
        code = re.match(r"([A-Z]+(?:_[A-Z]+)+): ", str(exc))
        raise RubberlabError(code[1] if code else "INVALID_ARGUMENTS", str(exc)) from exc
    except sqlite3.Error as exc:
        raise RubberlabError("DB_ERROR", f"Cork ledger write failed: {exc}") from exc
    finally:
        con.close()


def _texts(body: Any, allowed: set[str], what: str) -> dict[str, str | None]:
    """Known keys with text or null only; blank text becomes null."""
    if not isinstance(body, dict) or set(body) - allowed:
        raise _bad(f"{what} must be an object with only these keys: {', '.join(sorted(allowed))}")
    if any(v is not None and not isinstance(v, str) for v in body.values()):
        raise _bad(f"Every field of {what} must be text, numbers too")
    if any("\ud800" <= char <= "\udfff" for v in body.values() for char in v or ""):
        raise _bad(f"{what} has broken characters")
    return {key: (body.get(key) or "").strip() or None for key in allowed}


def _objects(body: dict[str, Any], key: str) -> list[Any]:
    items = body.get(key) or []
    if not isinstance(items, list):
        raise _bad(f"{key} must be a list")
    return items


def _name(agent: str) -> str:
    if not _AGENT.fullmatch(agent):
        raise _bad(f"Agent name must be lower-case Latin letters, digits and single dashes: {agent!r}")
    return agent


def _checked_evidence(db_path: Path, raw: Any) -> dict[str, str | None]:
    ev = _texts(raw, EVIDENCE_KEYS, "new_evidence")
    if not _EVIDENCE_ID.fullmatch(ev["evidence_id"] or ""):
        raise _bad(f"evidence_id must be capital Latin letters, digits and dashes, like LIT-1: {ev['evidence_id']!r}")
    ev["accessed_at"] = sqlite_store._local_iso_now()
    if ev["kind"] == "LAB_RESULT":
        if ev["url"] or ev["quote"] or ev["read_level"]:
            raise _bad("LAB_RESULT takes its number from the laboratory row; leave out url, quote and read_level")
        return ev
    if ev["kind"] != "LITERATURE":
        raise _bad("New evidence must be LITERATURE or LAB_RESULT")
    prefix = "https://doi.org/"
    if not (ev["url"] or "").startswith(prefix):
        raise _bad(f"Literature needs a url that starts with {prefix}")
    if len(ev["quote"] or "") < fetch.MIN_QUOTE:
        raise _bad(f"A quote needs at least {fetch.MIN_QUOTE} characters")
    doi = fetch.normalize_doi(ev["url"][len(prefix):])
    source = fetch.source_text(doi, fetch.cache_dir(db_path), offline=True)
    exact = fetch.find_quote(ev["quote"], source.text)
    if exact is None:
        raise RubberlabError("QUOTE_NOT_VERIFIED", f"This quote is not in the downloaded text of {ev['url']}, or it cuts a number. Copy it exactly from text_file")
    if ev["read_level"] != source.read_level:
        raise _bad(f"read_level of {ev['url']} is {source.read_level}")
    return {**ev, "url": prefix + doi, "quote": exact, "accessed_at": source.accessed}


def _evidence(con: sqlite3.Connection, evidence_id: str) -> dict[str, Any]:
    row = con.execute("SELECT * FROM cork_evidence WHERE evidence_id = ?", (evidence_id,)).fetchone()
    if row is None:
        raise RubberlabError("NOT_FOUND", f"Evidence not found: {evidence_id}")
    ev = {k: row[k] for k in row.keys() if row[k] is not None}
    if row["laboratory_result_id"]:
        lab = con.execute(
            "SELECT r.result_id, r.metric_name, r.value_text, r.unit, r.replicate_no, t.batch_ref, t.standard_code, t.method_edition"
            " FROM laboratory_result r JOIN laboratory_test t ON t.test_id = r.test_id WHERE r.result_id = ?",
            (row["laboratory_result_id"],),
        ).fetchone()
        ev["laboratory_result"] = dict(lab)
    return ev


def _sourced(ev: dict[str, Any]) -> _Facts:
    if "laboratory_result" in ev:
        return _Facts.of(ev["laboratory_result"]["value_text"], single=True)
    return _Facts.of(ev.get("quote", ""))


def _evaluate(node: ast.AST) -> Decimal:
    match node:
        case ast.Constant(value=int() | float() as number) if not isinstance(number, bool):
            return Decimal(repr(number))
        case ast.BinOp(left=left, op=ast.Add(), right=right):
            return _evaluate(left) + _evaluate(right)
        case ast.BinOp(left=left, op=ast.Sub(), right=right):
            return _evaluate(left) - _evaluate(right)
        case ast.BinOp(left=left, op=ast.Mult(), right=right):
            return _evaluate(left) * _evaluate(right)
        case ast.BinOp(left=left, op=ast.Div(), right=right):
            return _evaluate(left) / _evaluate(right)
        case ast.UnaryOp(op=ast.USub(), operand=operand):
            return -_evaluate(operand)
    raise _bad("A calculation may use only numbers, + - * / and brackets")


def _number(node: ast.AST) -> Decimal | None:
    """The number with its own sign: -34 - (-47) has -34 and -47."""
    if isinstance(node, ast.Constant) or isinstance(node, ast.UnaryOp) and isinstance(node.operand, ast.Constant):
        return _evaluate(node)
    return None


def _terms(node: ast.AST) -> list[ast.AST]:
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        return _terms(node.left) + _terms(node.right)
    return [node]


def _operands(node: ast.AST) -> list[Decimal]:
    """Numbers that need a source. A mean may divide by its number of terms, and a unit factor is free."""
    number = _number(node)
    if number is not None:
        return [number]
    if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Mult, ast.Div)):
        right = _number(node.right)
        terms = _terms(node.left)
        if right in _FACTORS or isinstance(node.op, ast.Div) and len(terms) > 1 and right == len(terms):
            return _operands(node.left)
    return [n for child in ast.iter_child_nodes(node) for n in _operands(child)]


def _check_calculation(expression: str, value: Decimal, own: frozenset[Decimal], others: frozenset[Decimal]) -> None:
    """The result must follow from sourced numbers, at least one of them from its own evidence. 1 and 100 are free twice each, for ratios and percentages."""
    plain = re.sub("[—−]", "-", same_dashes(expression)).translate(str.maketrans("×·÷", "**/"))
    if len(plain) > 200 or not re.fullmatch(r"[\d\s.+\-*/()]+", plain):
        raise _bad("A calculation may use only numbers, + - * / and brackets, at most 200 characters")
    try:
        tree = ast.parse(plain, mode="eval").body
        result = _evaluate(tree)
        operands = _operands(tree)
    except (SyntaxError, ValueError, DecimalException) as exc:
        raise _bad(f"Cannot compute {expression!r}: {exc}") from exc
    free = Counter(n for n in operands if n not in own | others)
    refused = [n for n, times in free.items() if n not in (1, 100) or times > 2]
    if refused or free.total() == len(operands):
        raise RubberlabError(
            "UNSOURCED_NUMBER",
            f"{expression}: {', '.join(map(str, refused or free))} is neither quoted nor another value of this entry that was quoted or measured"
            " (write a calculated one out in full; a limit like > 5 cannot be used). Free are 1 and 100 (twice each), the number of"
            " terms of a mean, and * or / by 10, 1000 or 1000000",
        )
    if own.isdisjoint(operands):
        raise RubberlabError("UNSOURCED_NUMBER", f"{expression} uses no number of its evidence; give the evidence_id of one of its numbers")
    error = abs(result - value)
    if error * 2 > Decimal(1).scaleb(value.as_tuple().exponent) or error * 20 > abs(result):  # 683 is not 1e3
        raise RubberlabError("UNSOURCED_NUMBER", f"{expression} gives {result:.6g}, not {value}")


def _stated(value_text: str) -> list[Expression]:
    """The one number or range that a value row states."""
    found = expressions(value_text, single=True)
    text = same_dashes(clean(value_text))
    whole = found and not text[: found[0].start].strip() and not text[found[-1].end :].strip()
    alone = len(found) == 1 or len(found) == 2 and _pairs(value_text, found)
    if not whole or not alone or any(re.search(r"\d\s\d", e.text) and not e.numbers for e in found):
        raise _bad(f"Write one number or range without other words, like 35.9, -47, 0.4-0.5 or 35.9 ± 22.3, not {value_text!r}")
    return found


def _check_stated(value_text: str, unit: str, evidence_id: str, sourced: _Facts) -> None:
    stated = _stated(value_text)
    missing = [e for e in stated if not sourced.has(e)]
    there = {text for _, text in sourced.unclear} | {n for _, n in sourced.numbers}
    if any(not e.numbers and e.text not in there for e in missing):
        with_unit = expressions(f"{value_text} {unit}", single=True)
        plain = f"write {with_unit[0].numbers[0]}" if len(with_unit) == 1 and with_unit[0].numbers else "write it plainly"
        raise _bad(f"{value_text!r} can be read in two ways; {plain}, or exactly as {evidence_id} has it")
    as_there = [replace(e, numbers=()) if (e.limit, e.text) in sourced.unclear else e for e in stated]
    if not missing and _pairs(value_text, as_there) <= sourced.pairs:
        return
    hint = ""
    if not missing:
        hint = ". These two numbers do not stand there as one range or as one mean ± spread"
    elif any(e.text in there or not there.isdisjoint(e.numbers) for e in missing):
        hint = ". The sign < > ≤ ≥ ≈ must be the same as there"
    elif sourced.unclear:
        hint = f". Unclear there, so usable only exactly as written, or not at all: {', '.join(sorted(a + b for a, b in sourced.unclear))}"
    raise RubberlabError("UNSOURCED_NUMBER", f"Not in the source text of {evidence_id}: {value_text}{hint}")


def _checked_values(con: sqlite3.Connection, raw_values: list[Any]) -> list[dict[str, Any]]:
    """Value rows, each with its evidence under "evidence" and its usable numbers under "facts"."""
    values = [_texts(raw, VALUE_KEYS, "values") for raw in raw_values]
    quoted: frozenset[Decimal] = frozenset()
    for val in values:
        val["facts"] = _Facts()
        measured = val["epistemic_tag"] == "MEASURED"  # the database compares such a row with the laboratory row itself
        if not measured and not _PROPERTY.fullmatch(val["property_code"] or ""):
            raise _bad(f"property_code must be lower-case letters and underscores: {val['property_code']!r}")
        if not measured and (_MEASURING.search(val["property_code"].replace("_", " ")) or "izmer" in val["property_code"]):
            raise RubberlabError("EPISTEMIC_VIOLATION", f"property_code says measured, but the value is not MEASURED: {val['property_code']}")
        if val["value_text"] is None:
            continue  # the database accepts this only as UNKNOWN
        if val["evidence_id"] is None:
            raise RubberlabError("UNSOURCED_NUMBER", f"{val['value_text']} has no evidence")
        val["evidence"] = _evidence(con, val["evidence_id"])
        sourced = _sourced(val["evidence"])
        if not measured:
            _check_text("unit", val["unit"] or "", sourced, (), ())
            if val["epistemic_tag"] != "CALCULATED":
                _check_stated(val["value_text"], val["unit"] or "", val["evidence_id"], sourced)
        if val["epistemic_tag"] != "CALCULATED":
            own = expressions(val["value_text"], single=True)
            val["facts"] = _Facts(
                _Facts.of(val["value_text"], single=True).numbers & sourced.numbers,
                sourced.unclear & {(e.limit, e.text) for e in own},
                sourced.pairs,
            )
            quoted |= val["facts"].operands()
    for val in values:
        if val["epistemic_tag"] == "CALCULATED" and val["value_text"]:
            if val["calculation"] is None:
                raise RubberlabError("UNSOURCED_NUMBER", f"{val['value_text']} is CALCULATED but shows no calculation")
            stated = _stated(val["value_text"])
            if len(stated) != 1 or len(stated[0].numbers) != 1 or stated[0].limit:
                raise _bad("A calculated value must be one plain number")
            _check_calculation(val["calculation"], stated[0].numbers[0], _sourced(val["evidence"]).operands(), quoted)
            val["facts"] = _Facts.of(val["value_text"], single=True)
    return values


def _targets() -> _Facts:
    return _Facts.of(*(f"{t['op']} {t['target']}" for t in evidence.load_pack()["targets"].values()), any_limit=True)


def _is_named_target(text: str, e: Expression) -> bool:
    """The target of 150 %, or the 150 % target; not a result that happens to be 150 %."""
    text = same_dashes(clean(text))
    return _targets().has(e) and bool(_TARGET_BEFORE.search(text[: e.start]) or _TARGET_AFTER.match(text, e.end))


def _planned() -> _Facts:
    """Numbers of the accepted targets and process facts, for plans."""
    pack = evidence.load_pack()
    texts = [pack["cork_floor"], *(fact["text"] for fact in pack["process_facts"].values())]
    texts += [t[key] for t in pack["targets"].values() for key in ("unit", "condition", "why")]
    return _targets() | _Facts.of(*texts, names=[b["id"] for b in pack["benchmarks"]], any_limit=True)


def _names_of(values: list[dict[str, Any]], *entry_ids: str | None) -> set[str]:
    """Names that may hold digits without being numbers."""
    names = {entry_id or "" for entry_id in entry_ids}
    for ev in (val["evidence"] for val in values if val.get("evidence")):
        lab = ev.get("laboratory_result", {})
        names |= {ev["evidence_id"], lab.get("batch_ref", ""), lab.get("result_id", "")}
    return {name for name in names if re.fullmatch(r"[\w.-]*", name)}  # "C9-1 gave 155 %" is no name


_FROM_TEN = re.compile(r"^10\s*-\s*(?=\d)")


def _setting_facts(value_text: str) -> _Facts:
    """The author knows that 10-15 is no 10^-15, so both writings of that range may be used."""
    plain = same_dashes(clean(value_text))
    return _Facts.of(plain, single=True) | _Facts.of(_FROM_TEN.sub("10 to ", plain), single=True)


def _checked_settings(raw_settings: list[Any]) -> list[dict[str, Any]]:
    """What we chose ourselves, each with its usable numbers under "facts"."""
    settings = [_texts(raw, SETTING_KEYS, "settings") for raw in raw_settings]
    for s in settings:
        code = s["setting_code"] or ""
        if not _PROPERTY.fullmatch(code) or _MEASURING.search(code.replace("_", " ")) or code in evidence.load_pack()["targets"]:
            raise _bad(f"setting_code must be lower-case letters and underscores, like press_temperature, and no property of the material: {code!r}")
        if s["unit"] not in SETTING_UNITS:
            raise _bad(f"The unit of a setting must be one of {', '.join(SETTING_UNITS)}, not {s['unit']!r}; results go in values")
        if not all(e.numbers for e in _stated(_FROM_TEN.sub("10 to ", same_dashes(s["value_text"] or "")))):
            raise _bad(f"Write the setting plainly, like 165, 0.5, 10-15 or 70 ± 2, not {s['value_text']!r}")
        s["facts"] = _setting_facts(s["value_text"])
    return settings


def _usable(settings: list[dict[str, Any]], field: str) -> list[dict[str, Any]]:
    """A plan may name every setting, `tried` only those of a batch, and other texts none."""
    return [s for s in settings if field in PLAN_FIELDS or field == "tried" and s["batch_ref"]]


@lru_cache(maxsize=256)
def _plain(text: str) -> str:
    """The text as positions of expressions count it."""
    return same_dashes(clean(text))


def _settings_at(text: str, e: Expression, settings: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The settings this number can be: the same number with its unit beside it, also inside a range or list of the same setting."""
    found = []
    for s in settings:
        if s["facts"].missing([e]):
            continue
        plain, unit = _plain(text), s["unit"]
        before = plain[max(0, e.start - 60) : e.start]
        after = _SETTING_AFTER[unit].match(plain, e.end)
        if unit == "% RH" and not after and _HUMIDITY_BEFORE.search(before):
            after = _PLAIN_PERCENT.match(plain, e.end)
        if not after or unit == "ratio" and not _RATIO_BEFORE.search(before):
            continue
        more = after["more"]  # the two ends of a range may be two settings: size_min and size_max
        ends = re.match(r"[ \t]*(?:[-—−]|(?:to|до)\b)", more) or re.match(r"[ \t]*(?:and|и)\b", more) and re.search(r"\b(?:between|между)\s*$", before, re.I)
        same = {abs(n) for o in settings if o["unit"] == unit and (ends or o["setting_code"] == s["setting_code"]) for _, n in o["facts"].numbers}
        if all(Decimal(n.replace(",", ".")) in same for n in re.findall(r"\d+(?:[.,]\d+)?", more)):
            found.append(s)
    return found


@lru_cache(maxsize=16)
def _sentence_starts(text: str) -> list[int]:
    return [0, *(m.end() for m in _SETTING_SENTENCE_END.finditer(text)), len(text)]


def _source_word(text: str, at: int) -> str:
    """The word that makes the sentence at this place one about a source, or nothing."""
    plain = _plain(text)
    starts = _sentence_starts(plain)
    i = max(1, bisect_right(starts, at, hi=len(starts) - 1))
    word = _SOURCE.search(_NO_SOURCE.sub(lambda m: " " * len(m[0]), plain[starts[i - 1] : starts[i]]))
    return word[0] if word else ""


def _check_text(
    field: str, text: str, known: _Facts, values: Iterable[dict[str, Any]], names: Iterable[str], settings: Iterable[dict[str, Any]] = ()
) -> None:
    """Every number in free text must be known, and only our own results may be called so."""
    if any(unicodedata.category(char) == "No" for char in clean(text)):
        raise _bad(f"{field}: write fractions and circled numbers as plain decimals")
    found = expressions(text, names)
    chosen = _usable(list(settings), field)
    open_numbers = [
        e for e in found
        if known.missing([e])
        and not (field == "why_failed" and _is_named_target(text, e))
        and not (_settings_at(text, e, chosen) and not _source_word(text, e.start))
    ]
    if open_numbers:
        missing = [e.limit + e.text for e in open_numbers]
        for e in open_numbers:
            same = [s for s in chosen if not s["facts"].missing([e])]
            if same and _settings_at(text, e, chosen):
                word = _source_word(text, e.start)
                raise RubberlabError("UNSOURCED_NUMBER", f"{field}: {e.text} is in settings, but its sentence names a source ({word!r}). Tell what we choose in a sentence of its own")
            if same:
                unit = same[0]["unit"]
                how = "ratio needs the words NCO/OH ratio, isocyanate index or mixing ratio before it" if unit == "ratio" else f"write {e.text} {unit}"
                raise RubberlabError("UNSOURCED_NUMBER", f"{field}: {e.text} is in settings as {unit}, but that unit does not stand beside it: {how}")
        if field in PLAN_FIELDS:
            hint = "Accepted targets and process facts are allowed here. Any other number needs a value row"
        elif field == "why_failed":
            hint = "An accepted target may stand here only as such, like: below the target of 150 %. Any other number needs a value row"
        elif field == "reason":
            hint = "Use only numbers of the entry and its quotes, and name a target or a setting without its number"
        else:
            hint = "Add a value row with evidence, and name a target without its number"
        raise RubberlabError(
            "UNSOURCED_NUMBER",
            f"{field} has numbers without a value row: {', '.join(missing)}. {hint}. Numbers that we choose ourselves go in settings: they"
            " may stand in plans, and with the batch_ref of a tested batch also in tried, with the unit beside each (165 °C) and in a sentence"
            " that names no source",
        )
    for s in chosen:
        known |= _Facts(pairs=s["facts"].pairs)
    for a, spread, b in _pairs(text, found) - known.pairs:
        if spread or not known.pairs.isdisjoint({(a, True, b), (b, True, a)}):
            raise RubberlabError("UNSOURCED_NUMBER", f"{field} joins two numbers that do not stand so in the source, as a range or as a mean ± spread")
    _check_claims(field, text, values, names, chosen)


def _check_claims(field: str, text: str, values: Iterable[dict[str, Any]], names: Iterable[str], settings: list[dict[str, Any]]) -> None:
    measured = _Facts.of(*(v["value_text"] for v in values if v["epistemic_tag"] == "MEASURED"), single=True)
    ours = measured | _Facts.of(
        *(v["value_text"] for v in values if v["epistemic_tag"] == "CALCULATED" and "laboratory_result" in (v["evidence"] or {})), single=True
    )
    sentences = _SENTENCE_END.split(text)
    numbers = [expressions(sentence, names) for sentence in sentences]
    for i, sentence in enumerate(sentences):
        claim, sure, result = _claim(sentence, field in PLAN_FIELDS, names)
        if not claim:
            continue
        sure = sure or field == "unit"
        about = numbers[i]
        if result and all(_CONDITION.fullmatch(m[0]) for m in _RESULT.finditer(sentence)):
            about = [e for e in about if not _settings_at(sentence, e, settings)]
            if numbers[i] and not about:
                continue
        if not about and (sure or field not in PLAN_FIELDS):  # then it speaks of the numbers around it
            near = [j for j in range(i + 1, len(sentences)) if numbers[j]][:1] + [j for j in (i - 1,) if j >= 0]
            about = [e for j in near if not _SOURCE.search(sentences[j]) for e in numbers[j] if not _settings_at(sentences[j], e, settings)]
        allowed = ours if result else measured
        other = allowed.missing(about)
        ours_chosen = [e.text for e in numbers[i] if _settings_at(sentence, e, settings)]
        if other and ours_chosen:
            raise RubberlabError(
                "EPISTEMIC_VIOLATION",
                f"{field} says {claim!r}, as of our own result, but {', '.join(ours_chosen)} {'are settings' if ours_chosen[1:] else 'is a setting'}. Tell what was done in a sentence without"
                f" {claim!r} (We pressed at 110 °C. The sheet broke.)",
            )
        if other or sure and not allowed:
            raise RubberlabError(
                "EPISTEMIC_VIOLATION",
                f"{field} says {claim!r}, as of our own result, but {', '.join(other) + ' is not' if other else 'nothing is'} MEASURED in this"
                " entry. Give every other number a sentence of its own: a literature number with its source (B03 reports 35.9 %), and a"
                " calculated one without such words (That is 80 % of it)",
            )


def _claim(sentence: str, plan: bool, names: Iterable[str]) -> tuple[str, bool, bool]:
    """The words that present something as our own result, whether that is sure, and whether they say less than "measured"."""
    own, sourced = _OWN.search(sentence), _SOURCE.search(sentence)
    claims = [(m, True, False) for m in _SURELY_OURS.finditer(sentence)]
    if own or not sourced:
        claims += [(m, bool(own), False) for m in _MEASURING.finditer(sentence)]
    if not sourced:
        claims += [(m, False, True) for m in (_RESULT if own else _OUR_RESULT).finditer(sentence)]
    for m, sure, result in claims:
        before = _CLAUSE.split(sentence[: m.start()])[-1]
        after = _CLAUSE.split(sentence[m.end() :])[0]
        wish = _WISH.search(before) or _WISH_AFTER.search(after) or _WISH_VERB.fullmatch(m[0])
        wish = wish or _LATER.search(before) and not expressions(before + m[0] + after, names)
        if not _DENIAL.search(sentence[: m.start()]) and not (plan and wish):
            return m[0], sure, result
    return "", False, False


def propose(db_path: Path, agent: str, body: dict[str, Any]) -> dict[str, Any]:
    _name(agent)
    if set(body) - ENTRY_KEYS:
        raise _bad(f"Unknown keys: {', '.join(sorted(set(body) - ENTRY_KEYS))}")
    lists = ("open_questions", "values", "settings", "new_evidence")
    entry = _texts({k: v for k, v in body.items() if k not in lists}, ENTRY_KEYS - set(lists), "entry")
    questions = _objects(body, "open_questions")
    if not all(isinstance(q, str) and q.strip() for q in questions):
        raise _bad("open_questions must be a list of texts")
    asked = _texts({"open_questions": "\n".join(questions)}, {"open_questions"}, "entry")
    if entry["candidate_id"] is None:
        raise _bad("candidate_id is required")
    settings = _checked_settings(_objects(body, "settings"))
    new_evidence = [_checked_evidence(db_path, raw) for raw in _objects(body, "new_evidence")]
    entry_id = f"CE-{uuid.uuid4().hex[:12].upper()}"
    now = sqlite_store._local_iso_now()

    with writing(db_path) as con:
        if not con.execute("SELECT 1 FROM cork_candidate WHERE candidate_id = ?", (entry["candidate_id"],)).fetchone():
            raise RubberlabError("NOT_FOUND", f"Candidate not found: {entry['candidate_id']} (run `seed` on a new database)")
        if entry["supersedes"] and not con.execute(
            "SELECT 1 FROM cork_ledger_entry WHERE entry_id = ?", (entry["supersedes"],)
        ).fetchone():
            raise RubberlabError("NOT_FOUND", f"supersedes names an entry that does not exist: {entry['supersedes']}")
        for ev in new_evidence:
            con.execute(
                "INSERT INTO cork_evidence (evidence_id, kind, url, quote, read_level, laboratory_result_id, accessed_at)"
                " VALUES (:evidence_id, :kind, :url, :quote, :read_level, :laboratory_result_id, :accessed_at)",
                ev,
            )
        values = _checked_values(con, _objects(body, "values"))
        known = _Facts()
        for val in values:
            known |= val["facts"]
        names = _names_of(values, entry["supersedes"], *(s["batch_ref"] for s in settings))
        for field, text in {**{f: entry[f] for f in TEXT_FIELDS}, **asked}.items():
            _check_text(field, text or "", known | _planned() if field in PLAN_FIELDS else known, values, names, settings)
        con.execute(
            "INSERT INTO cork_ledger_entry (entry_id, candidate_id, view, hypothesis, tried, result, why_failed, next_step,"
            " idea, open_questions, agent, supersedes, created_at) VALUES (:entry_id, :candidate_id, :view, :hypothesis,"
            " :tried, :result, :why_failed, :next_step, :idea, :open_questions, :agent, :supersedes, :created_at)",
            {
                **entry,
                "entry_id": entry_id,
                "open_questions": json.dumps(questions, ensure_ascii=False) if questions else None,
                "agent": agent,
                "created_at": now,
            },
        )
        for val in values:
            con.execute(
                "INSERT INTO cork_ledger_value (value_id, entry_id, property_code, value_text, unit, epistemic_tag,"
                " calculation, evidence_id, created_at) VALUES (:value_id, :entry_id, :property_code, :value_text, :unit,"
                " :epistemic_tag, :calculation, :evidence_id, :created_at)",
                {**{key: val[key] for key in VALUE_KEYS}, "value_id": f"CV-{uuid.uuid4().hex[:12].upper()}", "entry_id": entry_id, "created_at": now},
            )
        for s in settings:
            con.execute(
                "INSERT INTO cork_ledger_setting (setting_id, entry_id, setting_code, value_text, unit, batch_ref, created_at)"
                " VALUES (:setting_id, :entry_id, :setting_code, :value_text, :unit, :batch_ref, :created_at)",
                {**{key: s[key] for key in SETTING_KEYS}, "setting_id": f"CS-{uuid.uuid4().hex[:12].upper()}", "entry_id": entry_id, "created_at": now},
            )
    return {"entry_id": entry_id}


def verdict(db_path: Path, judge: str, body: dict[str, Any]) -> dict[str, Any]:
    _name(judge)
    ruling = _texts(body, {"entry_id", "verdict", "reason"}, "verdict")
    verdict_id = f"CJ-{uuid.uuid4().hex[:12].upper()}"
    if ruling["entry_id"] is None:
        raise _bad("entry_id is required")
    with writing(db_path) as con:
        row = con.execute("SELECT * FROM cork_ledger_entry WHERE entry_id = ?", (ruling["entry_id"],)).fetchone()
        if row is None:
            raise RubberlabError("NOT_FOUND", f"Entry not found: {ruling['entry_id']}")
        if ruling["verdict"] == "ACCEPT":  # this reason is published with the entry; others may name the wrong number
            entry = _full_entry(con, row)
            values = entry["values"]
            seen = _Facts()
            for val in values:
                ev = val["evidence"] or {}
                seen |= _Facts.of(val["value_text"] or "", single=True) | _Facts.of(ev.get("context", "")) | _sourced(ev)
            names = _names_of(values, row["entry_id"], row["supersedes"], *(s["batch_ref"] for s in entry["settings"]))
            _check_text("reason", ruling["reason"] or "", seen, values, names)
        con.execute(
            "INSERT INTO cork_ledger_verdict (verdict_id, entry_id, judge, verdict, reason, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (verdict_id, ruling["entry_id"], judge, ruling["verdict"], ruling["reason"], sqlite_store._local_iso_now()),
        )
    return {"verdict_id": verdict_id}


def _full_entry(con: sqlite3.Connection, row: sqlite3.Row) -> dict[str, Any]:
    entry = dict(row)
    entry["open_questions"] = json.loads(entry["open_questions"] or "[]")
    entry["values"] = [dict(v) for v in con.execute("SELECT * FROM cork_ledger_value WHERE entry_id = ? ORDER BY rowid", (row["entry_id"],))]
    for val in entry["values"]:
        val["evidence"] = _evidence(con, val["evidence_id"]) if val["evidence_id"] else None
    entry["settings"] = [dict(s) for s in con.execute("SELECT * FROM cork_ledger_setting WHERE entry_id = ? ORDER BY rowid", (row["entry_id"],))]
    entry["number_labels"] = _number_labels(entry)
    return entry


def _no_row_label(e: Expression, settings: list[dict[str, Any]]) -> str:
    same = [s["label"] for s in settings if not s["facts"].missing([e])]
    return "no value row: a target, a process fact or source text" + (f"; the same number as {', '.join(same)}" if same else "")


def _number_labels(entry: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    """Each number in the texts with the label of its value row or setting, so that no wording can change what it is."""
    facts = [(_Facts.of(v["value_text"], single=True), f"{v['epistemic_tag']}, {v['evidence_id']}: {v['property_code']}, {v['unit']}") for v in entry["values"] if v["value_text"]]
    settings = [
        {
            **s,
            "facts": _setting_facts(s["value_text"]),
            "label": f"our {'setting for batch ' + s['batch_ref'] if s['batch_ref'] else 'planned setting'}: {s['setting_code']}, {s['unit']}",
        }
        for s in entry["settings"]
    ]
    names = _names_of(entry["values"], entry["entry_id"], entry["supersedes"], *(s["batch_ref"] for s in settings))
    labels = {}
    for field in (*TEXT_FIELDS, "open_questions", "verdict_reason"):
        text = entry.get(field) or ""
        text = text if isinstance(text, str) else "\n".join(text)
        found = expressions(text, names)
        if found:
            labels[field] = [
                {
                    "number": e.limit + e.text,
                    "labels": [label for fact, label in facts if not fact.missing([e])]
                    + [s["label"] for s in _settings_at(text, e, _usable(settings, field))]
                    or [_no_row_label(e, _usable(settings, field))],
                }
                for e in found
            ]
    return labels


def show(db_path: Path, entry_id: str | None = None, pending: bool = False) -> dict[str, Any]:
    """Accepted entries; or the ids that wait for a first verdict; or one entry as the judge sees it, without its author."""
    sqlite_store._ensure_initialized(db_path)
    con = sqlite_store._connect(db_path)
    try:
        if pending:
            waiting = con.execute(
                "SELECT entry_id FROM cork_ledger_entry WHERE entry_id NOT IN (SELECT entry_id FROM cork_ledger_verdict) ORDER BY rowid"
            )
            return {"pending": [row[0] for row in waiting]}
        if entry_id:
            row = con.execute("SELECT * FROM cork_ledger_entry WHERE entry_id = ?", (entry_id,)).fetchone()
            if row is None:
                raise RubberlabError("NOT_FOUND", f"Entry not found: {entry_id}")
            entry = _full_entry(con, row)
            del entry["agent"]
            return {"entry": entry}
        rows = con.execute("SELECT * FROM cork_ledger_visible ORDER BY created_at, entry_id").fetchall()
        return {"entries": [_full_entry(con, row) for row in rows]}
    except sqlite3.Error as exc:
        raise RubberlabError("DB_ERROR", f"Cork ledger read failed: {exc}") from exc
    finally:
        con.close()

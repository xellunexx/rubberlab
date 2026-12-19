"""Read-only download of open papers, and the check that a quote really is in them.

Downloaded text is untrusted data: it is stored and searched, never followed.
"""

import hashlib
import http.client
import json
import os
import re
import time
import uuid
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from contextlib import suppress
from dataclasses import asdict, dataclass
from datetime import datetime
from itertools import islice
from pathlib import Path
from typing import Any, Callable, Iterable
from urllib.parse import quote, urlsplit

from rubberlab.cork.reading import FORMULA, Expression, clean, expressions, same_dashes
from rubberlab.domain.errors import RubberlabError

HOSTS = {"api.openalex.org", "eutils.ncbi.nlm.nih.gov"}
_EUTILS = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/"
_MAX_BYTES = 30_000_000
_PAUSE_SECONDS = 0.4  # NCBI allows three requests a second without a key
_DOI = re.compile(r"10\.\d{4,9}/[-._;()/:<>\[\]a-z0-9]+")
MIN_QUOTE = 15

# How markup turns into text. An unknown tag separates, so two numbers never merge into one that the paper does not have.
_STYLE = set("italic bold styled-content named-content sc underline overline strike roman monospace".split())
_MATH = set("math mrow mi mn mo mtext mstyle mspace msub msup msubsup mfrac msqrt mover munder mfenced mpadded semantics".split())
_INLINE = _MATH | set("sub sup xref ext-link uri email abbrev inline-formula alternatives".split())
_UNREADABLE = {"tex-math", "inline-graphic"}  # a formula as code or picture
_SKIP = {"annotation", "annotation-xml"}
_BEFORE_CHILD = {("msup", 1): "^", ("msubsup", 2): "^", ("mfrac", 1): "/"}
_SAME_QUOTES = str.maketrans("‘’′“”„", "'''\"\"\"")


@dataclass(frozen=True)
class Source:
    text: str
    read_level: str
    accessed: str


def _check_url(url: str) -> None:
    parts = urlsplit(url)
    if parts.scheme != "https" or parts.netloc not in HOSTS:
        raise RubberlabError("HOST_NOT_ALLOWED", f"Only {', '.join(sorted(HOSTS))} over https may be read, not {url}")


class _SameListRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        _check_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_opener = urllib.request.build_opener(_SameListRedirects)


def _http_get(url: str) -> bytes:
    time.sleep(_PAUSE_SECONDS)
    req = urllib.request.Request(url, headers={"User-Agent": "lab-evidence-fetch/1.0"})
    with _opener.open(req, timeout=40) as resp:
        body = resp.read(_MAX_BYTES + 1)
    if len(body) > _MAX_BYTES:
        raise RubberlabError("SOURCE_UNAVAILABLE", f"Answer is larger than {_MAX_BYTES} bytes: {url}")
    return body


def get(url: str) -> str:
    _check_url(url)
    for attempt in range(3):
        try:
            return _http_get(url).decode("utf-8", "replace")
        except (OSError, http.client.HTTPException) as exc:  # URLError, HTTPError, timeouts, cut answers
            refused = isinstance(exc, urllib.error.HTTPError) and exc.code < 500 and exc.code != 429
            if refused or attempt == 2:
                raise RubberlabError("SOURCE_UNAVAILABLE", f"Cannot read {url}: {exc}") from exc
            time.sleep(1.5 * (attempt + 1))
    raise AssertionError("unreachable")


def _get_json(url: str) -> dict[str, Any]:
    try:
        data = json.loads(get(url))
    except ValueError as exc:
        raise RubberlabError("SOURCE_UNAVAILABLE", f"Answer is not JSON: {url}") from exc
    if not isinstance(data, dict):
        raise RubberlabError("SOURCE_UNAVAILABLE", f"Unexpected answer: {url}")
    return data


def normalize_doi(doi: str) -> str:
    doi = doi.strip().lower()
    if not _DOI.fullmatch(doi) or ".." in doi:
        raise RubberlabError("INVALID_ARGUMENTS", f"Not a usable DOI: {doi!r}")
    return doi


def search(query: str) -> list[dict[str, Any]]:
    """Papers of the OpenAlex index that have a DOI, best match first. Titles are untrusted data too."""
    if not query.strip():
        raise RubberlabError("INVALID_ARGUMENTS", "A search needs words")
    found = _get_json(
        f"https://api.openalex.org/works?search={quote(query.strip(), safe='')}&per-page=15&select=doi,title,publication_year,is_retracted,open_access"
    ).get("results")
    if not isinstance(found, list):
        raise RubberlabError("SOURCE_UNAVAILABLE", "The index gave no list of papers; try again")
    papers = []
    for work in found:
        if not isinstance(work, dict) or not isinstance(work.get("doi"), str):
            continue
        access = work.get("open_access")
        papers.append(
            {
                "doi": re.sub(r"^https?://(dx\.)?doi\.org/", "", work["doi"].lower()),
                "title": work.get("title"),
                "year": work.get("publication_year"),
                "open": access.get("is_oa") if isinstance(access, dict) else None,
                "retracted": work.get("is_retracted"),  # null is unknown, not "no"
            }
        )
    return papers


def cache_dir(db_path: Path) -> Path:
    return db_path.with_name(db_path.name + ".cork-cache")


def cache_file(doi: str, cache: Path) -> Path:
    return cache / (hashlib.sha256(normalize_doi(doi).encode()).hexdigest()[:24] + ".json")


def _words(node: ET.Element) -> str:
    out: list[str] = []
    edge = False  # a tag that is more than styling lies between the last piece and the next
    readable = {id(n) for n in node.iter() if any("".join(math.itertext()).strip() for math in n.iter("math"))}

    def put(piece: str | None) -> None:
        nonlocal edge
        if piece:
            if edge and out and out[-1][-1].isdigit() and piece[0].isdigit():
                out.append(" ; ")
            out.append(piece)
            edge = False

    def walk(n: ET.Element, has_math: bool = False) -> None:
        nonlocal edge
        if n.tag in _SKIP:
            return
        if n.tag in _UNREADABLE:
            put("" if has_math else f" {FORMULA} ")
            return
        if n.tag == "alternatives" and id(n) not in readable and any(m.tag in _UNREADABLE for m in n.iter()):
            put(f" {FORMULA} ")
            return
        has_math = n.tag in ("alternatives", "inline-formula", "disp-formula") and id(n) in readable
        own = str.strip if n.tag in _MATH - {"mtext"} else str
        block = n.tag not in _INLINE and n.tag not in _STYLE
        if block:
            put(" | ")
        edge = edge or n.tag in _INLINE
        put("^" if n.tag == "sup" else "")
        put(own(n.text or ""))
        for i, child in enumerate(n):
            put(_BEFORE_CHILD.get((n.tag, i)))
            walk(child, has_math)
            put(own(child.tail or ""))
        if block:
            put(" | ")
        edge = edge or n.tag in _INLINE

    walk(node)
    text = re.sub(r"\s*\^\s*", "^", " ".join("".join(out).split()))
    return re.sub(r"(?:\s*\|\s*)+", " | ", text).strip(" |")


def _lines(part: ET.Element) -> list[str]:
    lines = [_words(n) for n in part.iter() if n.tag in ("title", "p")] or [_words(part)]
    for row in part.iter("tr"):
        lines.append(" | ".join(_words(cell) for cell in row))
    return lines


def _full_text(doi: str) -> str | None:
    """Open full text from PubMed Central, or None when this exact paper has none."""
    found = _get_json(f"{_EUTILS}esearch.fcgi?db=pmc&retmode=json&term={quote(doi, safe='')}%5Bdoi%5D").get("esearchresult")
    if not isinstance(found, dict) or "ERROR" in found or not isinstance(found.get("idlist"), list):
        raise RubberlabError("SOURCE_UNAVAILABLE", f"PubMed Central search failed for {doi}; try again")
    ids = [i for i in found["idlist"] if str(i).isdigit()][:5]
    if not ids:
        return None
    xml = re.sub(r"<!DOCTYPE[^>\[]*>", "", get(f"{_EUTILS}efetch.fcgi?db=pmc&id={','.join(ids)}"))
    if "<!DOCTYPE" in xml or "<!ENTITY" in xml:
        raise RubberlabError("SOURCE_UNAVAILABLE", "Full text defines its own XML entities; refused")
    try:
        root = ET.fromstring(xml)
    except ET.ParseError as exc:
        raise RubberlabError("SOURCE_UNAVAILABLE", f"Full text is not valid XML: {exc}") from exc
    for node in root.iter():
        node.tag = node.tag.rpartition("}")[2]
    for article in root.iter("article"):
        own_ids = article.findall("front/article-meta/article-id")
        body = article.find("body")
        if body is None or not any(n.get("pub-id-type") == "doi" and (n.text or "").strip().lower() == doi for n in own_ids):
            continue
        parts = [*article.findall("front/article-meta/abstract"), body, *article.findall("floats-group")]
        return "\n".join(line for part in parts for line in _lines(part))
    return None


def _abstract(work: dict[str, Any]) -> str:
    index = work.get("abstract_inverted_index") or {}
    return " ".join(word for _, word in sorted((pos, word) for word, places in index.items() for pos in places))


def _patiently(action: Callable[[], Any]) -> Any:
    """Windows refuses to replace or read a file for the moment that another process holds it."""
    for _ in range(9):
        try:
            return action()
        except PermissionError:
            time.sleep(0.05)
    return action()


def source_text(doi: str, cache: Path, offline: bool = False) -> Source:
    """Download the paper and keep a copy, or with `offline` read only the kept copy."""
    doi = normalize_doi(doi)
    path = cache_file(doi, cache)
    retracted = path.with_suffix(".retracted")  # counts even when the copy cannot be deleted
    if offline:
        if retracted.exists():
            raise RubberlabError("RETRACTED_SOURCE", f"{doi} is retracted")
        try:
            kept = json.loads(_patiently(lambda: path.read_text(encoding="utf-8")))
            return Source("\n".join(kept["text"]), kept["read_level"], kept["accessed"])
        except (OSError, ValueError, KeyError) as exc:
            raise RubberlabError("QUOTE_NOT_VERIFIED", f"No readable copy of this paper. Run `fetch --doi {doi}` first") from exc

    work = _get_json(f"https://api.openalex.org/works/doi:{quote(doi, safe='/:;()')}")
    if str(work.get("doi", "")).lower() != f"https://doi.org/{doi}":
        raise RubberlabError("SOURCE_UNAVAILABLE", f"The index answered with another paper for {doi}")
    cache.mkdir(parents=True, exist_ok=True)
    (cache / ".gitignore").write_text("*\n", encoding="utf-8")
    if work.get("is_retracted"):
        retracted.touch()
        with suppress(PermissionError):
            path.unlink(missing_ok=True)
        raise RubberlabError("RETRACTED_SOURCE", f"{doi} is retracted")
    text, level = _full_text(doi), "FULL_TEXT_OPEN"
    if not text:
        text, level = _abstract(work), "ABSTRACT"
    if not text:
        raise RubberlabError("SOURCE_UNAVAILABLE", f"No open text or abstract for {doi}")
    source = Source(text, level, datetime.now().astimezone().isoformat(timespec="minutes"))

    kept = {"doi": doi, **asdict(source), "text": text.split("\n")}
    fresh = path.with_suffix(f".{uuid.uuid4().hex}.tmp")
    fresh.write_text(json.dumps(kept, ensure_ascii=False, indent=1), encoding="utf-8")
    try:
        _patiently(lambda: os.replace(fresh, path))  # a reader sees the old copy or the new one, never half of it
    except PermissionError as exc:
        fresh.unlink()
        raise RubberlabError("SOURCE_UNAVAILABLE", f"Another program holds {path} open; close it and fetch again") from exc
    retracted.unlink(missing_ok=True)
    return source


def _flat(text: str) -> str:
    """Single spaces, but still with the line breaks that part two table rows."""
    return "\n".join(" ".join(line.split()) for line in clean(text).splitlines())


def find_quote(wanted: str, text: str) -> str | None:
    """The quote as the paper writes it, or None. Style of dashes and quotation marks and line breaks may differ.

    The numbers of the quote must read the same alone and in the paper: "5.9 %" is no quote from "35.9 %", nor "1.75"
    from "1.75 × 10^8".
    """
    def alike(flat: str) -> str:
        return re.sub("[—−]", "-", same_dashes(flat)).translate(_SAME_QUOTES).replace("\n", " ")

    def seen(found: Iterable[Expression]) -> list[tuple]:
        return [(e.text, e.limit, e.numbers) for e in found]

    wanted, flat = " ".join(clean(wanted).split()), _flat(text)
    if len(wanted) < MIN_QUOTE:
        return None
    pattern = re.escape(alike(wanted)).replace(r"\ \|\ ", r"(?: \| | )")  # rows are parted by | in the quote, not in the paper
    matches = re.finditer(rf"(?<!\w)(?<!\^){pattern}(?!\w)(?!\^)", alike(flat))
    for match in islice(matches, 100):
        start, end = match.span()
        first = max(0, start - 150)
        around = expressions(flat[first : end + 150])
        inside = [e for e in around if e.end > start - first and e.start < end - first]
        exact = flat[start:end].replace("\n", " | ")
        if seen(inside) == seen(expressions(exact)):
            return exact
    return None


def quote_in_text(wanted: str, text: str) -> bool:
    return find_quote(wanted, text) is not None

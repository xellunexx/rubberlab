"""Commands: `python -m rubberlab.cork seed|search|fetch|propose|verdict|show`. Same JSON and exit codes as `python -m rubberlab`."""

import argparse
import sys
from pathlib import Path
from typing import Any, Sequence

from rubberlab.cli import _JsonArgumentParser, _read_json_file, run
from rubberlab.cork import evidence, fetch, ledger, require_enabled
from rubberlab.domain.errors import RubberlabError


def _build_parser() -> _JsonArgumentParser:
    parser = _JsonArgumentParser(prog="rubberlab.cork", add_help=False)
    sub = parser.add_subparsers(dest="command")
    cmd = {name: sub.add_parser(name, add_help=False) for name in ("seed", "fetch", "propose", "verdict", "show")}
    for p in cmd.values():
        p.add_argument("--db", required=True)
    cmd["search"] = sub.add_parser("search", add_help=False)
    cmd["search"].add_argument("--query", required=True)
    cmd["fetch"].add_argument("--doi", required=True)
    cmd["fetch"].add_argument("--quote")
    cmd["propose"].add_argument("--agent", required=True)
    cmd["propose"].add_argument("--file", required=True)
    cmd["verdict"].add_argument("--judge", required=True)
    cmd["verdict"].add_argument("--file", required=True)
    cmd["show"].add_argument("--entry")
    cmd["show"].add_argument("--pending", action="store_true")
    return parser


def _dispatch(args: argparse.Namespace) -> dict[str, Any]:
    if not args.command:
        raise RubberlabError("INVALID_ARGUMENTS", "A command is required")
    require_enabled()
    if args.command == "search":
        return {"papers": fetch.search(args.query)}
    db_path = Path(args.db)
    if args.command == "seed":
        return evidence.seed(db_path)
    if args.command == "propose":
        return ledger.propose(db_path, args.agent, _read_json_file(Path(args.file)))
    if args.command == "verdict":
        return ledger.verdict(db_path, args.judge, _read_json_file(Path(args.file)))
    if args.command == "show":
        return ledger.show(db_path, entry_id=args.entry, pending=args.pending)

    if args.quote is not None and len(args.quote) < fetch.MIN_QUOTE:
        raise RubberlabError("INVALID_ARGUMENTS", f"A quote needs at least {fetch.MIN_QUOTE} characters")
    cache = fetch.cache_dir(db_path)
    source = fetch.source_text(args.doi, cache)
    found = {
        "url": f"https://doi.org/{fetch.normalize_doi(args.doi)}",
        "read_level": source.read_level,
        "accessed": source.accessed,
        "text_file": str(fetch.cache_file(args.doi, cache)),
    }
    if args.quote is not None:
        found["quote_found"] = fetch.quote_in_text(args.quote, source.text)
    return found


def main(argv: Sequence[str] | None = None) -> int:
    return run(_build_parser, _dispatch, argv)


if __name__ == "__main__":
    sys.exit(main())

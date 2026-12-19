"""Command-line interface for RUBBERLAB digital formulation core.

Every invocation prints exactly one UTF-8 JSON object to stdout:
- exit 0 with {"ok": true, ...}
- exit 2 with {"ok": false, "error": {"code": "...", "message": "..."}}
"""

import argparse
import json
import sys
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Callable, NoReturn, Sequence

from rubberlab.domain.errors import RubberlabError
from rubberlab.domain.units import canonical_decimal_str
from rubberlab.store import sqlite_store


class _JsonArgumentParser(argparse.ArgumentParser):
    """ArgumentParser that never prints usage text; raises RubberlabError instead."""

    def error(self, message: str) -> NoReturn:
        raise RubberlabError("INVALID_ARGUMENTS", message)

    def exit(self, status: int = 0, message: str | None = None) -> NoReturn:
        raise RubberlabError("INVALID_ARGUMENTS", message or "Invalid command arguments")


def _render_json(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, Decimal):
        return canonical_decimal_str(value)
    if isinstance(value, int):
        return str(value)
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, (list, tuple)):
        return "[" + ", ".join(_render_json(item) for item in value) + "]"
    if isinstance(value, dict):
        parts = [
            f"{json.dumps(str(k), ensure_ascii=False)}: {_render_json(v)}"
            for k, v in value.items()
        ]
        return "{" + ", ".join(parts) + "}"
    raise TypeError(f"Unsupported JSON value type: {type(value).__name__}")


class _UnrepresentableJsonNumber:
    """Marker for a valid JSON number whose exponent exceeds decimal limits."""

    def __init__(self, raw: str) -> None:
        self.raw = raw


def _parse_json_number(raw: str) -> Decimal | _UnrepresentableJsonNumber:
    try:
        return Decimal(raw)
    except InvalidOperation:
        return _UnrepresentableJsonNumber(raw)


def _reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    obj: dict[str, Any] = {}
    for key, val in pairs:
        if key in obj:
            raise RubberlabError("DUPLICATE_KEY", f"Duplicate JSON key: {key!r}")
        obj[key] = val
    return obj


def _parse_json_object(raw_text: str) -> dict[str, Any]:
    try:
        payload = json.loads(
            raw_text,
            parse_float=_parse_json_number,
            parse_int=_parse_json_number,
            object_pairs_hook=_reject_duplicate_keys,
        )
    except (json.JSONDecodeError, RecursionError) as exc:
        raise RubberlabError("INVALID_JSON", f"Invalid JSON input: {exc}") from exc
    if not isinstance(payload, dict):
        raise RubberlabError("INVALID_JSON", "Formulation payload must be a JSON object")
    return payload


def _read_json_file(file_path: Path) -> dict[str, Any]:
    if not file_path.exists():
        raise RubberlabError("FILE_NOT_FOUND", f"Input file not found: {file_path}")
    if not file_path.is_file():
        raise RubberlabError("INVALID_JSON", f"Input path is not a file: {file_path}")
    try:
        raw_text = file_path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as exc:
        raise RubberlabError("INVALID_JSON", f"Invalid JSON input: {exc}") from exc
    return _parse_json_object(raw_text)


def _emit(payload: dict[str, Any]) -> None:
    text = _render_json(payload) + "\n"
    raw_buf = getattr(sys.stdout, "buffer", None)
    if raw_buf is not None:
        raw_buf.write(text.encode("utf-8"))
        raw_buf.flush()
    else:
        sys.stdout.write(text)
        sys.stdout.flush()


def _parse_int_flag(raw: str | None, name: str) -> int | None:
    if raw is None:
        return None
    try:
        val = int(raw)
    except ValueError as exc:
        raise RubberlabError("INVALID_ARGUMENTS", f"{name} must be an integer") from exc
    if val < 1:
        raise RubberlabError("INVALID_ARGUMENTS", f"{name} must be >= 1")
    return val


def _build_parser() -> _JsonArgumentParser:
    parser = _JsonArgumentParser(prog="rubberlab", add_help=False)
    sub = parser.add_subparsers(dest="command")

    def add_db_cmd(name: str) -> _JsonArgumentParser:
        p = sub.add_parser(name, add_help=False)
        p.add_argument("--db", required=True)
        return p

    add_db_cmd("init-db")
    add_db_cmd("import-reference")

    p_create = add_db_cmd("create")
    p_create.add_argument("--file", required=True)

    p_show = add_db_cmd("show")
    p_show.add_argument("--formulation", required=True)
    p_show.add_argument("--revision", default=None)

    p_val = add_db_cmd("validate")
    p_val.add_argument("--formulation", required=True)
    p_val.add_argument("--revision", default=None)

    p_rev = add_db_cmd("revise")
    p_rev.add_argument("--formulation", required=True)
    p_rev.add_argument("--set", dest="sets", action="append", default=[])
    p_rev.add_argument("--grade", dest="grades", action="append", default=[])
    p_rev.add_argument("--lot", dest="lots", action="append", default=[])
    p_rev.add_argument("--reason", default=None)

    add_db_cmd("audit")
    add_db_cmd("verify-documents")

    p_doc = add_db_cmd("add-document")
    p_doc.add_argument("--doc-id", required=True)
    p_doc.add_argument("--type", dest="doc_type", required=True)
    p_doc.add_argument("--supplier", required=True)
    p_doc.add_argument("--title", required=True)
    p_doc.add_argument("--revision", required=True)
    p_doc.add_argument("--file", required=True)

    p_grade = add_db_cmd("add-grade")
    p_grade.add_argument("--grade-id", required=True)
    p_grade.add_argument("--family", required=True)
    p_grade.add_argument("--supplier", required=True)
    p_grade.add_argument("--grade-code", required=True)
    p_grade.add_argument("--tds-doc", required=True)
    p_grade.add_argument("--sds-doc", default=None)

    p_lot = add_db_cmd("add-lot")
    p_lot.add_argument("--lot-id", required=True)
    p_lot.add_argument("--grade-id", required=True)
    p_lot.add_argument("--supplier-lot", required=True)
    p_lot.add_argument("--coa-doc", default=None)

    return parser


def _dispatch(args: argparse.Namespace) -> dict[str, Any]:
    cmd = args.command
    if not cmd:
        raise RubberlabError("INVALID_ARGUMENTS", "A command is required")
    db_path = Path(args.db)

    if cmd == "init-db":
        return sqlite_store.init_db(db_path)
    if cmd == "import-reference":
        return sqlite_store.import_reference(db_path)
    if cmd == "create":
        return sqlite_store.create_formulation(db_path, _read_json_file(Path(args.file)))
    if cmd == "show":
        rev = _parse_int_flag(args.revision, "--revision")
        return sqlite_store.show_formulation(db_path, args.formulation, rev)
    if cmd == "validate":
        rev = _parse_int_flag(args.revision, "--revision")
        return sqlite_store.validate_formulation(db_path, args.formulation, rev)
    if cmd == "revise":
        return sqlite_store.revise_formulation(
            db_path=db_path,
            formulation_id=args.formulation,
            set_specs=args.sets,
            grade_specs=args.grades,
            lot_specs=args.lots,
            reason=args.reason,
        )
    if cmd == "audit":
        return sqlite_store.list_audit_events(db_path)
    if cmd == "verify-documents":
        return sqlite_store.verify_documents(db_path)
    if cmd == "add-document":
        return sqlite_store.add_document(
            db_path=db_path,
            doc_id=args.doc_id,
            doc_type=args.doc_type,
            supplier_name=args.supplier,
            title=args.title,
            revision=args.revision,
            file_path=Path(args.file),
        )
    if cmd == "add-grade":
        return sqlite_store.add_grade(
            db_path=db_path,
            grade_id=args.grade_id,
            family=args.family,
            supplier_name=args.supplier,
            grade_code=args.grade_code,
            tds_doc_id=args.tds_doc,
            sds_doc_id=args.sds_doc,
        )
    if cmd == "add-lot":
        return sqlite_store.add_lot(
            db_path=db_path,
            lot_id=args.lot_id,
            grade_id=args.grade_id,
            supplier_lot=args.supplier_lot,
            coa_doc_id=args.coa_doc,
        )

    raise RubberlabError("INVALID_ARGUMENTS", f"Unknown command: {cmd}")


def main(argv: Sequence[str] | None = None) -> int:
    return run(_build_parser, _dispatch, argv)


def run(
    build_parser: Callable[[], _JsonArgumentParser],
    dispatch: Callable[[argparse.Namespace], dict[str, Any]],
    argv: Sequence[str] | None,
) -> int:
    try:
        args = build_parser().parse_args(list(argv) if argv is not None else sys.argv[1:])
        result = dispatch(args)
        _emit({"ok": True, **result})
        return 0
    except RubberlabError as exc:
        _emit({"ok": False, "error": {"code": exc.code, "message": exc.message}})
        return 2
    except Exception as exc:
        _emit(
            {
                "ok": False,
                "error": {
                    "code": "INTERNAL_ERROR",
                    "message": f"{type(exc).__name__}: {exc}",
                },
            }
        )
        return 3

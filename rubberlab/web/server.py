"""Zero-dependency hardened HTTP API (/api/v1/* + legacy /api/* aliases) and static UI server for RUBBERLAB."""

from __future__ import annotations

import json
import math
import mimetypes
import os
from decimal import Decimal
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse

from rubberlab.cli import _parse_json_object
from rubberlab import cork
from rubberlab.cork import ledger as cork_ledger
from rubberlab.domain.errors import RubberlabError
from rubberlab.domain.units import NON_RUBBER_FAMILIES, RUBBER_FAMILIES, canonical_decimal_str
from rubberlab.engines import calibration as cal_engine
from rubberlab.engines import orchestrator as sim_orchestrator
from rubberlab.engines import sapromat as sapromat_engine
from rubberlab.science.compatibility import evaluate_compatibility
from rubberlab.store import sqlite_store


def _render_web_json(value: Any) -> str:
    """Render JSON for HTTP API: exact unquoted Decimal numbers + finite floats from engines."""
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, Decimal):
        return canonical_decimal_str(value)
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError(f"Non-finite float cannot be serialized to JSON: {value!r}")
        return json.dumps(value, allow_nan=False)
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, (list, tuple)):
        return "[" + ", ".join(_render_web_json(item) for item in value) + "]"
    if isinstance(value, dict):
        parts = [
            f"{json.dumps(str(k), ensure_ascii=False)}: {_render_web_json(v)}"
            for k, v in value.items()
        ]
        return "{" + ", ".join(parts) + "}"
    raise TypeError(f"Unsupported JSON value type: {type(value).__name__}")

STATIC_DIR = Path(__file__).resolve().parent / "static"
MAX_BODY_BYTES = 2 * 1024 * 1024  # 2 MiB hard cap

_ERROR_STATUS: dict[str, int] = {
    "NOT_FOUND": HTTPStatus.NOT_FOUND,
    "FILE_NOT_FOUND": HTTPStatus.NOT_FOUND,
    "CORK_DISABLED": HTTPStatus.NOT_FOUND,
    "ALREADY_EXISTS": HTTPStatus.CONFLICT,
    "DUPLICATE_GRADE": HTTPStatus.CONFLICT,
    "DUPLICATE_LOT": HTTPStatus.CONFLICT,
    "HISTORY_INCONSISTENT": HTTPStatus.CONFLICT,
    "PAYLOAD_TOO_LARGE": HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
    "INPUT_INCOMPLETE": HTTPStatus.UNPROCESSABLE_ENTITY,
    "EPISTEMIC_VIOLATION": HTTPStatus.UNPROCESSABLE_ENTITY,
    "CALIBRATION_FAILED": HTTPStatus.UNPROCESSABLE_ENTITY,
    "ENGINES_DISABLED": HTTPStatus.SERVICE_UNAVAILABLE,
    "DB_NOT_INITIALIZED": HTTPStatus.SERVICE_UNAVAILABLE,
    "DB_ERROR": HTTPStatus.INTERNAL_SERVER_ERROR,
}


class RubberlabHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(self, server_address: tuple[str, int], db_path: Path) -> None:
        self.db_path = db_path
        super().__init__(server_address, RubberlabRequestHandler)


class RubberlabRequestHandler(BaseHTTPRequestHandler):
    server: RubberlabHTTPServer
    body_unread = False

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        # Quiet by default during tests and automated runs.
        pass

    def _drop_body(self) -> None:
        """Windows resets a connection that is closed with unread bytes, and the client loses the answer."""
        length = self.headers.get("Content-Length") or ""
        remaining = min(int(length), MAX_BODY_BYTES + 262144) if length.isdecimal() and len(length) < 20 else 0
        try:
            self.connection.settimeout(1)  # the body may never come
            while remaining > 0 and (chunk := self.rfile.read1(min(remaining, 65536))):
                remaining -= len(chunk)
        except OSError:
            pass

    def _send_bytes(self, status: int, content_type: str, data: bytes) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        if self.close_connection:
            self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(data)
        self.wfile.flush()
        if self.body_unread:
            self.body_unread = False
            self._drop_body()

    def _send_json(self, status: int, payload: dict[str, Any]) -> None:
        body = (_render_web_json(payload) + "\n").encode("utf-8")
        self._send_bytes(status, "application/json; charset=utf-8", body)

    def _read_json_body(self) -> dict[str, Any]:
        length_header = self.headers.get("Content-Length")
        if not length_header:
            return {}
        try:
            length = int(length_header)
        except ValueError as exc:
            raise RubberlabError("INVALID_JSON", "Invalid Content-Length header") from exc
        if length < 0:
            raise RubberlabError("INVALID_JSON", "Negative Content-Length header")
        if length > MAX_BODY_BYTES:
            self.close_connection = True
            raise RubberlabError(
                "PAYLOAD_TOO_LARGE",
                f"Request body exceeds maximum allowed size of {MAX_BODY_BYTES} bytes",
            )
        if length == 0:
            return {}
        self.body_unread = False
        raw = self.rfile.read(length)
        if len(raw) > MAX_BODY_BYTES:
            raise RubberlabError(
                "PAYLOAD_TOO_LARGE",
                f"Request body exceeds maximum allowed size of {MAX_BODY_BYTES} bytes",
            )
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise RubberlabError("INVALID_JSON", f"Request body is not valid UTF-8: {exc}") from exc
        return _parse_json_object(text)

    def _serve_static(self, rel_path: str) -> None:
        decoded = unquote(rel_path).replace("\\", "/")
        if "\x00" in decoded or decoded.startswith("/") or decoded.startswith("~"):
            self._send_json(
                HTTPStatus.NOT_FOUND,
                {"ok": False, "error": {"code": "NOT_FOUND", "message": "Static asset not found"}},
            )
            return
        parts = [p for p in decoded.split("/") if p]
        if not parts or any(p in (".", "..") or ":" in p for p in parts):
            self._send_json(
                HTTPStatus.NOT_FOUND,
                {"ok": False, "error": {"code": "NOT_FOUND", "message": "Static asset not found"}},
            )
            return

        static_root = STATIC_DIR.resolve()
        try:
            target = (static_root.joinpath(*parts)).resolve()
        except (OSError, ValueError):
            self._send_json(
                HTTPStatus.NOT_FOUND,
                {"ok": False, "error": {"code": "NOT_FOUND", "message": "Static asset not found"}},
            )
            return

        if not target.is_relative_to(static_root) or not target.is_file():
            self._send_json(
                HTTPStatus.NOT_FOUND,
                {"ok": False, "error": {"code": "NOT_FOUND", "message": "Static asset not found"}},
            )
            return

        mime, _ = mimetypes.guess_type(str(target))
        if target.suffix.lower() in (".js", ".mjs"):
            content_type = "application/javascript; charset=utf-8"
        elif target.suffix.lower() == ".css":
            content_type = "text/css; charset=utf-8"
        elif target.suffix.lower() == ".svg":
            content_type = "image/svg+xml; charset=utf-8"
        else:
            content_type = mime or "application/octet-stream"
            if content_type.startswith("text/") or content_type == "application/javascript":
                content_type += "; charset=utf-8"
        self._send_bytes(HTTPStatus.OK, content_type, target.read_bytes())

    def _normalize_api_subpath(self, raw_path: str) -> str:
        if raw_path.startswith("/api/v1/"):
            return raw_path[len("/api/v1") :]
        if raw_path == "/api/v1":
            return "/"
        if raw_path.startswith("/api/"):
            return raw_path[len("/api") :]
        return raw_path

    def _ensure_science_seeded(self, db: Path) -> None:
        res = sqlite_store.list_chemical_references(db)
        if res["count"] == 0:
            sqlite_store.seed_scientific_references(db)

    def _handle_api(self, method: str) -> None:
        parsed = urlparse(self.path)
        subpath = self._normalize_api_subpath(parsed.path)
        query = parse_qs(parsed.query)
        db = self.server.db_path

        try:
            if method == "GET" and subpath == "/meta":
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "ok": True,
                        "api_version": "v1",
                        "db": str(db),
                        "rubber_families": sorted(RUBBER_FAMILIES),
                        "non_rubber_families": sorted(NON_RUBBER_FAMILIES),
                        "units": ["kg", "g", "t", "lb", "phr", "fraction_of_rubber"],
                        "operating_modes": ["EXPLORATION", "ENGINEERING", "LABORATORY"],
                        "default_operating_mode": "EXPLORATION",
                        "default_language": "bg",
                        "capabilities": [
                            "trace",
                            "where-used",
                            "material-properties",
                            "incoming-inspections",
                            "science-substances",
                            "science-citations",
                            "compatibility-evaluate",
                            "equipment",
                            "simulations",
                            "laboratory-tests",
                            "calibration",
                        ],
                        "engines_enabled": sim_orchestrator.engines_enabled(),
                        "cork_enabled": cork.enabled(),
                        "solvers": sim_orchestrator.list_registered_solvers(),
                    },
                )
                return

            if method == "POST" and subpath == "/init-db":
                result = sqlite_store.init_db(db)
                self._send_json(HTTPStatus.OK, {"ok": True, **result})
                return

            if method == "POST" and subpath == "/import-reference":
                result = sqlite_store.import_reference(db)
                self._send_json(HTTPStatus.CREATED, {"ok": True, **result})
                return

            if method == "GET" and subpath == "/formulations":
                result = sqlite_store.list_formulations(db)
                self._send_json(HTTPStatus.OK, {"ok": True, **result})
                return

            if method == "POST" and subpath == "/formulations":
                body = self._read_json_body()
                result = sqlite_store.create_formulation(db, body)
                self._send_json(HTTPStatus.CREATED, {"ok": True, **result})
                return

            if subpath.startswith("/formulations/"):
                rest = subpath[len("/formulations/") :]
                if method == "POST" and rest.endswith("/revise"):
                    fid = unquote(rest[: -len("/revise")])
                    body = self._read_json_body()
                    sets = body.get("sets") or []
                    grades = body.get("grades") or []
                    lots = body.get("lots") or []
                    reason = body.get("reason")
                    if not isinstance(sets, list) or not isinstance(grades, list) or not isinstance(lots, list):
                        raise RubberlabError("INVALID_ARGUMENTS", "sets, grades, and lots must be lists")
                    result = sqlite_store.revise_formulation(
                        db_path=db,
                        formulation_id=fid,
                        set_specs=[str(x) for x in sets],
                        grade_specs=[str(x) for x in grades],
                        lot_specs=[str(x) for x in lots],
                        reason=reason if isinstance(reason, str) else None,
                    )
                    self._send_json(HTTPStatus.CREATED, {"ok": True, **result})
                    return

                if method == "GET" and "/" not in rest:
                    fid = unquote(rest)
                    rev: int | None = None
                    if "revision" in query and query["revision"]:
                        try:
                            rev = int(query["revision"][0])
                        except ValueError as exc:
                            raise RubberlabError("INVALID_ARGUMENTS", "revision must be an integer") from exc
                        if rev < 1:
                            raise RubberlabError("INVALID_ARGUMENTS", "revision must be >= 1")
                    snapshot = sqlite_store.get_formulation_detail_snapshot(db, fid, rev)
                    self._send_json(HTTPStatus.OK, {"ok": True, **snapshot})
                    return

            if method == "GET" and subpath.startswith("/trace/"):
                rest = subpath[len("/trace/") :]
                parts = rest.split("/", 1)
                if len(parts) == 2 and parts[0] and parts[1]:
                    entity_type = unquote(parts[0])
                    entity_id = unquote(parts[1])
                    result = sqlite_store.trace_entity(db, entity_type, entity_id)
                    self._send_json(HTTPStatus.OK, {"ok": True, **result})
                    return

            if method == "GET" and subpath == "/registry":
                result = sqlite_store.list_registry(db)
                self._send_json(HTTPStatus.OK, {"ok": True, **result})
                return

            if method == "POST" and subpath == "/documents":
                body = self._read_json_body()
                result = sqlite_store.add_document(
                    db_path=db,
                    doc_id=body.get("doc_id", ""),
                    doc_type=body.get("type", ""),
                    supplier_name=body.get("supplier", ""),
                    title=body.get("title", ""),
                    revision=body.get("revision", ""),
                    file_path=Path(str(body.get("file_path", ""))),
                )
                self._send_json(HTTPStatus.CREATED, {"ok": True, **result})
                return

            if method == "POST" and subpath == "/grades":
                body = self._read_json_body()
                sds = body.get("sds_doc_id")
                result = sqlite_store.add_grade(
                    db_path=db,
                    grade_id=body.get("grade_id", ""),
                    family=body.get("family", ""),
                    supplier_name=body.get("supplier", ""),
                    grade_code=body.get("grade_code", ""),
                    tds_doc_id=body.get("tds_doc_id", ""),
                    sds_doc_id=sds if sds not in (None, "") else None,
                )
                self._send_json(HTTPStatus.CREATED, {"ok": True, **result})
                return

            if method == "POST" and subpath == "/lots":
                body = self._read_json_body()
                coa = body.get("coa_doc_id")
                result = sqlite_store.add_lot(
                    db_path=db,
                    lot_id=body.get("lot_id", ""),
                    grade_id=body.get("grade_id", ""),
                    supplier_lot=body.get("supplier_lot", ""),
                    coa_doc_id=coa if coa not in (None, "") else None,
                )
                self._send_json(HTTPStatus.CREATED, {"ok": True, **result})
                return

            if method == "GET" and subpath == "/material-properties":
                grade_id = query.get("grade_id", [None])[0]
                lot_id = query.get("lot_id", [None])[0]
                result = sqlite_store.list_material_properties(db, grade_id=grade_id, lot_id=lot_id)
                self._send_json(HTTPStatus.OK, {"ok": True, **result})
                return

            if method == "POST" and subpath == "/material-properties":
                body = self._read_json_body()
                result = sqlite_store.add_material_property(
                    db_path=db,
                    property_value_id=body.get("property_value_id", ""),
                    grade_id=body.get("grade_id"),
                    lot_id=body.get("lot_id"),
                    property_name=body.get("property_name", ""),
                    value_text=str(body.get("value_text", "")),
                    unit=body.get("unit", ""),
                    source_type=body.get("source_type", ""),
                    source_document_id=body.get("source_document_id", ""),
                    unit_system=body.get("unit_system", "SI"),
                    test_method=body.get("test_method"),
                    test_conditions=body.get("test_conditions"),
                    source_page=body.get("source_page"),
                    effective_date=body.get("effective_date"),
                    expiry_date=body.get("expiry_date"),
                    uncertainty=body.get("uncertainty"),
                )
                self._send_json(HTTPStatus.CREATED, {"ok": True, **result})
                return

            if method == "GET" and subpath == "/incoming-inspections":
                lot_id = query.get("lot_id", [None])[0]
                result = sqlite_store.list_incoming_inspections(db, lot_id=lot_id)
                self._send_json(HTTPStatus.OK, {"ok": True, **result})
                return

            if method == "POST" and subpath == "/incoming-inspections":
                body = self._read_json_body()
                result = sqlite_store.add_incoming_inspection(
                    db_path=db,
                    inspection_id=body.get("inspection_id", ""),
                    lot_id=body.get("lot_id", ""),
                    moisture_pct=body.get("moisture_pct"),
                    bulk_density_kg_m3=body.get("bulk_density_kg_m3"),
                    true_density_kg_m3=body.get("true_density_kg_m3"),
                    psd=body.get("psd"),
                    contamination=body.get("contamination"),
                    test_method=body.get("test_method"),
                    measured_at=body.get("measured_at"),
                    inspector=body.get("inspector"),
                    disposition=body.get("disposition", "QUARANTINED"),
                )
                self._send_json(HTTPStatus.CREATED, {"ok": True, **result})
                return

            if method == "GET" and subpath == "/science/substances":
                self._ensure_science_seeded(db)
                family = query.get("family", [None])[0]
                result = sqlite_store.list_chemical_references(db, material_family=family)
                self._send_json(HTTPStatus.OK, {"ok": True, **result})
                return

            if method == "GET" and subpath == "/science/citations":
                self._ensure_science_seeded(db)
                topic = query.get("topic", [None])[0]
                result = sqlite_store.list_literature_citations(db, topic=topic)
                self._send_json(HTTPStatus.OK, {"ok": True, **result})
                return

            if method == "POST" and subpath == "/science/seed":
                result = sqlite_store.seed_scientific_references(db)
                self._send_json(HTTPStatus.OK, {"ok": True, **result})
                return

            if method == "POST" and subpath == "/compatibility/evaluate":
                body = self._read_json_body()
                result = evaluate_compatibility(
                    families=body.get("families") or [],
                    binder_system_type=body.get("binder_system_type", "UNKNOWN"),
                    process_route=body.get("process_route"),
                    moisture_pct=body.get("moisture_pct"),
                    has_sds=bool(body.get("has_sds", False)),
                    recommend_catalyst=bool(body.get("recommend_catalyst", False)),
                    optimize_catalyst=bool(body.get("optimize_catalyst", False)),
                    recycled_inspected=bool(body.get("recycled_inspected", False)),
                )
                self._send_json(HTTPStatus.OK, {"ok": True, **result})
                return

            if method == "GET" and subpath == "/equipment":
                eq_class = query.get("equipment_class", [None])[0]
                result = sqlite_store.list_equipment_assets(db, equipment_class=eq_class)
                self._send_json(HTTPStatus.OK, {"ok": True, **result})
                return

            if method == "POST" and subpath == "/equipment":
                body = self._read_json_body()
                result = sqlite_store.add_equipment_asset(
                    db_path=db,
                    asset_id=body.get("asset_id", ""),
                    equipment_class=body.get("equipment_class", ""),
                    manufacturer=body.get("manufacturer"),
                    model=body.get("model"),
                    serial_number=body.get("serial_number"),
                    working_capacity_kg=body.get("working_capacity_kg"),
                    rated_envelope=body.get("rated_envelope"),
                    geometry_spec=body.get("geometry_spec"),
                    oem_doc_id=body.get("oem_doc_id"),
                )
                self._send_json(HTTPStatus.CREATED, {"ok": True, **result})
                return

            if method == "GET" and subpath == "/simulations":
                formulation_id = query.get("formulation_id", [None])[0]
                job_type = query.get("job_type", [None])[0]
                limit_raw = query.get("limit", ["50"])[0]
                try:
                    limit_val = int(limit_raw)
                except ValueError as exc:
                    raise RubberlabError("INVALID_ARGUMENTS", "limit must be an integer") from exc
                result = sqlite_store.list_simulation_runs(
                    db, formulation_id=formulation_id, job_type=job_type, limit=limit_val
                )
                self._send_json(HTTPStatus.OK, {"ok": True, **result})
                return

            if method == "POST" and subpath == "/simulations":
                body = self._read_json_body()
                rev_raw = body.get("revision")
                rev_val: int | None = None
                if rev_raw is not None:
                    try:
                        rev_val = int(rev_raw)
                    except (TypeError, ValueError) as exc:
                        raise RubberlabError("INVALID_ARGUMENTS", "revision must be an integer") from exc
                seed_raw = body.get("seed", 0)
                try:
                    seed_val = int(seed_raw)
                except (TypeError, ValueError) as exc:
                    raise RubberlabError("INVALID_ARGUMENTS", "seed must be an integer") from exc
                result = sim_orchestrator.run_simulation(
                    db,
                    job_type=body.get("job_type", ""),
                    payload=body.get("payload") if isinstance(body.get("payload"), dict) else {},
                    operating_mode=body.get("operating_mode", "EXPLORATION"),
                    formulation_id=body.get("formulation_id"),
                    revision=rev_val,
                    seed=seed_val,
                )
                self._send_json(HTTPStatus.CREATED, {"ok": True, **result})
                return

            if subpath.startswith("/simulations/"):
                rest = subpath[len("/simulations/") :]
                if method == "POST" and rest.endswith("/cancel"):
                    sim_id = unquote(rest[: -len("/cancel")])
                    result = sqlite_store.cancel_simulation_run(db, sim_id)
                    self._send_json(HTTPStatus.OK, {"ok": True, **result})
                    return
                if method == "GET" and "/" not in rest:
                    sim_id = unquote(rest)
                    result = sqlite_store.get_simulation_run(db, sim_id)
                    self._send_json(HTTPStatus.OK, {"ok": True, **result})
                    return

            if method == "GET" and subpath == "/laboratory-tests":
                formulation_id = query.get("formulation_id", [None])[0]
                batch_ref = query.get("batch_ref", [None])[0]
                standard_code = query.get("standard_code", [None])[0]
                limit_raw = query.get("limit", ["100"])[0]
                try:
                    limit_val = int(limit_raw)
                except ValueError as exc:
                    raise RubberlabError("INVALID_ARGUMENTS", "limit must be an integer") from exc
                result = sqlite_store.list_laboratory_tests(
                    db,
                    formulation_id=formulation_id,
                    batch_ref=batch_ref,
                    standard_code=standard_code,
                    limit=limit_val,
                )
                self._send_json(HTTPStatus.OK, {"ok": True, **result})
                return

            if method == "POST" and subpath == "/laboratory-tests":
                body = self._read_json_body()
                result = sqlite_store.create_laboratory_test(
                    db,
                    batch_ref=str(body.get("batch_ref", "")),
                    standard_code=str(body.get("standard_code", "")),
                    formulation_id=body.get("formulation_id"),
                    revision=body.get("revision"),
                    method_edition=body.get("method_edition"),
                    equipment_asset_id=body.get("equipment_asset_id"),
                    conditioning_history=body.get("conditioning_history"),
                    operator=body.get("operator"),
                    raw_file_path=body.get("raw_file_path"),
                    raw_file_sha256=body.get("raw_file_sha256"),
                    test_id=body.get("test_id"),
                    results=body.get("results"),
                )
                self._send_json(HTTPStatus.CREATED, {"ok": True, **result})
                return

            if subpath.startswith("/laboratory-tests/"):
                rest = subpath[len("/laboratory-tests/") :]
                if rest.endswith("/results"):
                    tid = unquote(rest[: -len("/results")])
                    if method == "GET":
                        result = sqlite_store.list_laboratory_results(db, test_id=tid)
                        self._send_json(HTTPStatus.OK, {"ok": True, **result})
                        return
                    if method == "POST":
                        body = self._read_json_body()
                        result = sqlite_store.add_laboratory_result(
                            db,
                            test_id=tid,
                            replicate_no=body.get("replicate_no", 1),
                            metric_name=str(body.get("metric_name", "")),
                            value_text=str(body.get("value_text", "")),
                            unit=str(body.get("unit", "")),
                            specimen_location=body.get("specimen_location"),
                            uncertainty_text=body.get("uncertainty_text"),
                            epistemic_tag=str(body.get("epistemic_tag", "MEASURED")),
                            result_id=body.get("result_id"),
                        )
                        self._send_json(HTTPStatus.CREATED, {"ok": True, **result})
                        return

            if method == "GET" and subpath == "/calibration/runs":
                model_id = query.get("model_id", [None])[0]
                limit_raw = query.get("limit", ["50"])[0]
                try:
                    limit_val = int(limit_raw)
                except ValueError as exc:
                    raise RubberlabError("INVALID_ARGUMENTS", "limit must be an integer") from exc
                result = sqlite_store.list_calibration_runs(db, model_id=model_id, limit=limit_val)
                self._send_json(HTTPStatus.OK, {"ok": True, **result})
                return

            if method == "POST" and subpath == "/calibration/fit":
                body = self._read_json_body()
                model_id = str(body.get("model_id") or "pu-cure-kinetics-v1.0.0")
                model_type = str(body.get("model_type") or "dsc_arrhenius")
                seed_raw = body.get("seed", 42)
                try:
                    seed_val = int(seed_raw)
                except (TypeError, ValueError) as exc:
                    raise RubberlabError("INVALID_ARGUMENTS", "seed must be an integer") from exc
                val_frac = float(body.get("val_fraction", 0.2))
                test_frac = float(body.get("test_fraction", 0.2))
                observations = body.get("observations")
                if body.get("use_demo_dataset"):
                    observations = cal_engine.generate_demo_dsc_dataset(seed=seed_val)
                elif body.get("from_lab_tests"):
                    stored = sqlite_store.list_laboratory_tests(db, limit=200)["laboratory_tests"]
                    extracted: list[dict[str, Any]] = []
                    for lt in stored:
                        for res in lt.get("results", []):
                            try:
                                val_f = float(res["value_text"])
                            except (TypeError, ValueError):
                                continue
                            extracted.append(
                                {
                                    "batch_ref": lt["batch_ref"],
                                    "replicate_no": res["replicate_no"],
                                    "temperature_C": 100.0 + 10.0 * (int(res["replicate_no"]) % 4),
                                    "conversion": 0.45,
                                    "observed_rate_s": max(1e-7, val_f),
                                    "features": {
                                        "temperature_C": 100.0 + 10.0 * (int(res["replicate_no"]) % 4),
                                        "binder_phr": 12.0,
                                        "moisture_pct": 0.3,
                                    },
                                    "categorical": {
                                        "binder_chemistry": "PU_2K",
                                        "rubber_family": "EPDM",
                                    },
                                }
                            )
                    if len(extracted) < 2:
                        raise RubberlabError(
                            "INPUT_INCOMPLETE",
                            "At least 2 measured laboratory_result rows are required to calibrate from stored lab tests",
                        )
                    observations = extracted

                cal_out = cal_engine.fit_calibration(
                    observations=observations,
                    model_id=model_id,
                    model_type=model_type,
                    seed=seed_val,
                    val_fraction=val_frac,
                    test_fraction=test_frac,
                    fixed_m=float(body.get("fixed_m", 0.0)),
                    fixed_n=float(body.get("fixed_n", 1.0)),
                    fit_order=bool(body.get("fit_order", False)),
                    recommend_catalyst=bool(body.get("recommend_catalyst", False)),
                    optimize_catalyst=bool(body.get("optimize_catalyst", False)),
                )
                persisted = sqlite_store.create_calibration_run(
                    db,
                    model_id=cal_out["model_id"],
                    dataset_hash=cal_out["dataset_hash"],
                    batch_split=cal_out["batch_split"],
                    fitted_params=cal_out["fitted_params"],
                    metrics=cal_out["metrics"],
                    residuals=cal_out["residuals"],
                    applicability_domain=cal_out["applicability_domain"],
                    status=cal_out["status"],
                )
                self._send_json(
                    HTTPStatus.CREATED,
                    {
                        "ok": True,
                        **persisted,
                        "fitted_params_uncertainty": cal_out["fitted_params_uncertainty"],
                        "citation_dois": cal_out["citation_dois"],
                        "epistemic_tag": cal_out["epistemic_tag"],
                    },
                )
                return

            if method == "POST" and subpath == "/calibration/evaluate-domain":
                body = self._read_json_body()
                query_pt = body.get("query")
                if not isinstance(query_pt, dict):
                    raise RubberlabError("INVALID_ARGUMENTS", "query object is required")
                cal_id = body.get("cal_id")
                if cal_id:
                    cal_run = sqlite_store.get_calibration_run(db, str(cal_id))["calibration_run"]
                    domain = cal_run["applicability_domain"]
                    base_status = cal_run["status"]
                else:
                    domain = body.get("applicability_domain")
                    base_status = str(body.get("base_status") or "VALIDATED_WITHIN_DOMAIN")
                evaluation = cal_engine.evaluate_applicability_domain(
                    domain, query_pt, base_status=base_status
                )
                self._send_json(HTTPStatus.OK, {"ok": True, "evaluation": evaluation})
                return

            if method == "GET" and subpath == "/shopfloor/profiles":
                result = sapromat_engine.list_shopfloor_profiles()
                self._send_json(HTTPStatus.OK, {"ok": True, **result})
                return

            if method == "POST" and subpath == "/shopfloor/simulate":
                body = self._read_json_body()
                result = sapromat_engine.simulate_shopfloor(body)
                self._send_json(HTTPStatus.OK, {"ok": True, **result})
                return

            if method == "POST" and subpath == "/shopfloor/optimize":
                body = self._read_json_body()
                result = sapromat_engine.optimize_shopfloor_formula(body)
                self._send_json(HTTPStatus.OK, {"ok": True, **result})
                return

            if method == "GET" and subpath in ("/cork/ledger", "/cork/candidates"):
                cork.require_enabled()
                result = cork_ledger.show(db) if subpath == "/cork/ledger" else cork_ledger.candidates(db)
                self._send_json(HTTPStatus.OK, {"ok": True, **result})
                return

            if method == "GET" and subpath == "/verify-documents":
                result = sqlite_store.verify_documents(db)
                self._send_json(HTTPStatus.OK, {"ok": True, **result})
                return

            if method == "GET" and subpath == "/audit":
                result = sqlite_store.list_audit_events(db)
                self._send_json(HTTPStatus.OK, {"ok": True, **result})
                return

            self._send_json(
                HTTPStatus.NOT_FOUND,
                {"ok": False, "error": {"code": "NOT_FOUND", "message": f"Unknown route: {method} {parsed.path}"}},
            )
        except RubberlabError as exc:
            status = _ERROR_STATUS.get(exc.code, HTTPStatus.BAD_REQUEST)
            self._send_json(
                status,
                {"ok": False, "error": {"code": exc.code, "message": exc.message}},
            )
        except Exception as exc:
            self._send_json(
                HTTPStatus.INTERNAL_SERVER_ERROR,
                {
                    "ok": False,
                    "error": {
                        "code": "INTERNAL_ERROR",
                        "message": f"{type(exc).__name__}: {exc}",
                    },
                },
            )

    def do_GET(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        if path == "/" or path == "/index.html":
            self._serve_static("index.html")
            return
        if path.startswith("/static/"):
            self._serve_static(path[len("/static/") :])
            return
        if path.startswith("/api/"):
            self._handle_api("GET")
            return
        self._send_json(
            HTTPStatus.NOT_FOUND,
            {"ok": False, "error": {"code": "NOT_FOUND", "message": f"Not found: {path}"}},
        )

    def do_POST(self) -> None:  # noqa: N802
        self.body_unread = True
        path = urlparse(self.path).path
        if path.startswith("/api/"):
            self._handle_api("POST")
            return
        self._send_json(
            HTTPStatus.NOT_FOUND,
            {"ok": False, "error": {"code": "NOT_FOUND", "message": f"Not found: {path}"}},
        )


def create_server(db_path: Path, host: str = "127.0.0.1", port: int = 8765) -> RubberlabHTTPServer:
    return RubberlabHTTPServer((host, port), db_path)

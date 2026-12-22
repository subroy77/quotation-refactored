"""Driving Adapter: Engineering Quotation HTTP Server & REST API Bridge (`src/adapters/driving/web_api/server.py`).

Serves the Engineering Quotation Workbench (`web/index.html`) and JSON REST endpoints via
`QuotationWorkbenchUseCasePort` (`0` `src.adapters.driven` imports, `0` `src.bootstrap` imports).
"""

from __future__ import annotations

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
from urllib.parse import parse_qs, urlparse

from src.core.ports.driving.quotation_driving_ports import QuotationWorkbenchUseCasePort

REPO_ROOT = Path(__file__).resolve().parents[4]
WEB_INDEX_PATH = REPO_ROOT / "web" / "index.html"


def dispatch_workbench_http_request(
    service: QuotationWorkbenchUseCasePort,
    method: str,
    raw_url_path: str,
    body_bytes: bytes = b"{}",
) -> tuple[int, str, bytes]:
    """Dispatches an HTTP request (`GET` / `POST`) against `QuotationWorkbenchUseCasePort`."""
    parsed = urlparse(raw_url_path)
    path = parsed.path.rstrip("/") or "/"
    query = parse_qs(parsed.query)
    method_up = method.strip().upper()

    def _json_resp(code: int, payload: dict[str, object]) -> tuple[int, str, bytes]:
        return (
            code,
            "application/json; charset=utf-8",
            json.dumps(payload, indent=2).encode("utf-8"),
        )

    try:
        if method_up == "GET":
            if path in ("/", "/index.html"):
                return (200, "text/html; charset=utf-8", WEB_INDEX_PATH.read_bytes())

            if path == "/api/summary":
                return _json_resp(200, service.get_system_summary_json())

            if path == "/api/operations":
                return _json_resp(200, service.get_system_operations_and_finops_summary())

            if path == "/api/uat/run":
                partition = (query.get("partition") or ["DEV_55"])[0].strip().upper()
                if partition != "DEV_55":
                    return _json_resp(
                        403,
                        {
                            "error": (
                                "WALL5_HOLDOUT_AIRLOCK_BLOCKED: Local workbench server only serves "
                                "DEV_55 dry-runs; airlocked holdout runs execute via POST /api/v1/uat/runs."
                            )
                        },
                    )
                return _json_resp(200, service.run_batch_uat_suite(partition_filter=partition))

            m_dl = re.match(r"^/api/cases/([A-Za-z0-9_-]+)/download/(docx|pdf|xlsx)$", path, re.I)
            if m_dl:
                cid = m_dl.group(1)
                fmt = m_dl.group(2).lower()
                state = service.process_enquiry_case(cid)
                if state.proposal_artifact.rendered_bundle is None:
                    return _json_resp(
                        409,
                        {
                            "error": (
                                "PROPOSAL_NOT_SEALED: Issue the frozen quote via "
                                "POST /api/v1/quotes/cases/{case_uuid}/revisions/{rev}/issue-frozen-quote first."
                            )
                        },
                    )
                bundle = state.proposal_artifact.rendered_bundle

                if fmt == "docx":
                    f_path = Path(bundle.docx_blob_uri)
                    mime = (
                        "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
                    )
                elif fmt == "pdf":
                    f_path = Path(bundle.pdf_offer_and_datasheets_uri)
                    mime = "application/pdf"
                else:
                    f_path = Path(bundle.xlsx_schedule_and_cq_uri)
                    mime = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

                return (200, mime, f_path.read_bytes())

            m_val = re.match(r"^/api/cases/([A-Za-z0-9_-]+)/valuation$", path)
            if m_val:
                cid = m_val.group(1)
                return _json_resp(200, service.get_case_commercial_valuation_dossier(cid))

            m_case = re.match(r"^/api/cases/([A-Za-z0-9_-]+)$", path)
            if m_case:
                cid = m_case.group(1)
                return _json_resp(200, service.serialize_case_for_ui(cid))

            return _json_resp(404, {"error": f"Route not found: {path}"})

        if method_up == "POST":
            try:
                body_json = json.loads(body_bytes.decode("utf-8") or "{}")
            except Exception:
                return _json_resp(400, {"error": "INVALID_JSON_BODY: request body is not valid JSON."})
            if not isinstance(body_json, dict):
                return _json_resp(400, {"error": "INVALID_JSON_BODY: request body must be a JSON object."})

            if path == "/api/operations/promote-overrides":
                return _json_resp(
                    200,
                    service.evaluate_shadow_nursery_and_canary_promotion(run_live_uat=True),
                )

            if path == "/api/operations/calibrate-isotonic":
                return _json_resp(
                    410,
                    {
                        "error": (
                            "LEGACY_ROUTE_RETIRED: Use authenticated step-up endpoint "
                            "POST /api/v1/uat/calibration-maps/fit."
                        )
                    },
                )

            if path == "/api/operations/kill-switch":
                return _json_resp(
                    410,
                    {
                        "error": (
                            "LEGACY_ROUTE_RETIRED: Use authenticated step-up endpoint "
                            "POST /api/v1/governance/demand/kill-switches."
                        )
                    },
                )

            m_seal = re.match(r"^/api/cases/([A-Za-z0-9_-]+)/seal$", path)
            if m_seal:
                return _json_resp(
                    410,
                    {
                        "error": (
                            "LEGACY_ROUTE_RETIRED: Use authenticated step-up endpoint "
                            "POST /api/v1/quotes/cases/{case_uuid}/revisions/{rev}/issue-frozen-quote."
                        )
                    },
                )

            m_ovr = re.match(r"^/api/cases/([A-Za-z0-9_-]+)/override$", path)
            if m_ovr:
                cid = m_ovr.group(1)
                # No defaults: an override names exactly what is changed and who changed it.
                required = ("cluster_id", "slot_id", "new_code_token", "engineer_id")
                missing = [
                    key
                    for key in required
                    if not isinstance(body_json.get(key), str) or not body_json[key].strip()
                ]
                if missing:
                    return _json_resp(
                        400,
                        {"error": f"OVERRIDE_FIELDS_REQUIRED: missing or empty {', '.join(missing)}."},
                    )
                updated_state = service.apply_slot_override(
                    canonical_case_id=cid,
                    cluster_id=body_json["cluster_id"].strip(),
                    slot_id=body_json["slot_id"].strip(),
                    new_code_token=body_json["new_code_token"].strip(),
                    engineer_id=body_json["engineer_id"].strip(),
                    correction_scope=str(
                        body_json.get("correction_scope", "ONE_OFF_DEAL_OVERRIDE")
                    ),
                    rationale_note=str(
                        body_json.get("rationale_note", "Engineer workbench override")
                    ),
                )
                return _json_resp(
                    200, service.serialize_case_for_ui(updated_state.canonical_case_id)
                )

            return _json_resp(404, {"error": f"POST route not found: {path}"})

        return _json_resp(405, {"error": f"Method not allowed: {method_up}"})
    except Exception as exc:
        return _json_resp(500, {"error": str(exc), "type": type(exc).__name__})


def create_engineering_quotation_http_server(
    host: str = "127.0.0.1",
    port: int = 8080,
    service: QuotationWorkbenchUseCasePort | None = None,
) -> ThreadingHTTPServer:
    """Creates a `ThreadingHTTPServer` bound to an injected `QuotationWorkbenchUseCasePort`."""
    if service is None:
        raise ValueError(
            "service (QuotationWorkbenchUseCasePort) must be injected by the Composition Root."
        )
    app_service = service

    class EngineeringQuotationRequestHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: object) -> None:
            del format, args

        def _dispatch(self, method: str) -> None:
            content_len = int(self.headers.get("Content-Length", "0") or "0")
            raw_body = self.rfile.read(content_len) if content_len > 0 else b"{}"
            status_code, content_type, body = dispatch_workbench_http_request(
                service=app_service,
                method=method,
                raw_url_path=self.path,
                body_bytes=raw_body,
            )
            self.send_response(status_code)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            self._dispatch("GET")

        def do_POST(self) -> None:
            self._dispatch("POST")

    return ThreadingHTTPServer((host, port), EngineeringQuotationRequestHandler)


create_workbench_http_server = create_engineering_quotation_http_server

__all__ = [
    "create_engineering_quotation_http_server",
    "create_workbench_http_server",
    "dispatch_workbench_http_request",
]

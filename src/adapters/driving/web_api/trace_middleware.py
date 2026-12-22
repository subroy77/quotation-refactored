"""ASGI Workflow Flight Recorder Middleware (`src/adapters/driving/web_api/trace_middleware.py`).

Sits strictly INSIDE `SecurityHeadersAsgiMiddleware` (`LIFO`: GZip -> WorkflowTrace -> SecurityHeaders)
so every request — including 401/403/422/500 responses — carries:
  * Strict W3C `traceparent` parsing (`00-<32hex>-<16hex>-0[01]`, rejecting all-zero IDs)
  * Server-minted `w3c_span_id`, allowlisted `X-UI-Action-Id`, and `X-Trace-Id` / `X-Wal-Lsn` headers
  * Fail-open bounded span flush (`<= 256` spans/request) to `workflow_trace_spans` (`0` business errors)
"""

from __future__ import annotations

from datetime import datetime, timezone
import logging
import os
import time
from typing import Any

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from src.core.shared_kernel.workflow_trace_contracts import (
    RingLayerKind,
    TraceDetailLevel,
    TracePropagationContext,
    WorkflowSpanEnvelope,
    bind_active_span_buffer,
    bind_active_trace_context,
    bind_observed_wal_lsn,
    build_span_envelope_from_context,
    format_w3c_traceparent,
    get_active_trace_context,
    get_observed_wal_lsn,
    mint_random_span_id,
    mint_random_trace_id,
    parse_w3c_traceparent,
    record_span_in_active_buffer,
    reset_active_span_buffer,
    reset_active_trace_context,
    reset_observed_wal_lsn,
    sanitize_ui_action_id,
)

_LOGGER = logging.getLogger(__name__)


def _extract_header(scope: Scope, target_name: bytes) -> str | None:
    for raw_k, raw_v in scope.get("headers") or ():
        if raw_k.lower() == target_name:
            return raw_v.decode("latin-1", errors="ignore").strip()
    return None


class WorkflowTraceAsgiMiddleware:
    """Pure ASGI middleware binding W3C trace ContextVars and fail-open span flush."""

    def __init__(self, app: ASGIApp, *, service_name: str = "workbench-gateway") -> None:
        self._app = app
        self._service_name = service_name

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope.get("type") != "http":
            await self._app(scope, receive, send)
            return

        parsed_tp = parse_w3c_traceparent(_extract_header(scope, b"traceparent"))
        if parsed_tp is not None:
            trace_id, parent_span_id, _sampled = parsed_tp
        else:
            trace_id = mint_random_trace_id()
            parent_span_id = None

        root_span_id = mint_random_span_id()
        ui_action_id = sanitize_ui_action_id(_extract_header(scope, b"x-ui-action-id"))
        build_git_sha = (os.getenv("BUILD_GIT_SHA") or "local-dev").strip()[:64] or "local-dev"

        root_ctx = TracePropagationContext(
            w3c_traceparent=format_w3c_traceparent(trace_id, root_span_id),
            w3c_trace_id=trace_id,
            w3c_span_id=root_span_id,
            parent_span_id=parent_span_id,
            ui_action_id=ui_action_id,
            tenant_id=None,
            actor_oid=None,
            build_git_sha=build_git_sha,
            trace_detail_level=TraceDetailLevel.FULL_DIFFS,
        )

        span_buf: list[WorkflowSpanEnvelope] = []
        ctx_tok = bind_active_trace_context(root_ctx)
        buf_tok = bind_active_span_buffer(span_buf)
        lsn_tok = bind_observed_wal_lsn(None)

        started_at = datetime.now(timezone.utc)
        t0_ns = time.monotonic_ns()
        response_status = 500
        path_str = str(scope.get("path") or "/")
        method_str = str(scope.get("method") or "GET").upper()

        async def _send_with_trace_headers(message: Message) -> None:
            nonlocal response_status
            if message.get("type") == "http.response.start":
                response_status = int(message.get("status") or 200)
                headers = list(message.get("headers") or ())
                existing_keys = {k.lower() for k, _ in headers}
                if b"x-trace-id" not in existing_keys:
                    headers.append((b"x-trace-id", trace_id.encode("ascii")))
                if b"traceparent" not in existing_keys:
                    headers.append((b"traceparent", root_ctx.w3c_traceparent.encode("ascii")))
                wal_lsn = get_observed_wal_lsn()
                if wal_lsn and b"x-wal-lsn" not in existing_keys:
                    headers.append((b"x-wal-lsn", wal_lsn.encode("ascii")))
                message = {**message, "headers": headers}
            await send(message)

        try:
            await self._app(scope, receive, _send_with_trace_headers)
        finally:
            duration_us = max(0, (time.monotonic_ns() - t0_ns) // 1000)
            final_ctx = get_active_trace_context() or root_ctx
            wal_lsn = get_observed_wal_lsn()
            span_status = (
                "CONFLICT_409"
                if response_status == 409
                else ("RATE_LIMITED" if response_status == 429 else ("ERROR" if response_status >= 500 else "OK"))
            )
            root_span = build_span_envelope_from_context(
                final_ctx,
                service_name=self._service_name,
                ring_layer=RingLayerKind.API_GATEWAY,
                port_or_stage="http_gateway",
                operation_name=f"{method_str} {path_str[:140]}",
                status_code=span_status,
                started_at_utc=started_at,
                duration_us=duration_us,
                wal_lsn_after=wal_lsn,
                input_summary={"method": method_str, "path": path_str, "ui_action_id": ui_action_id},
                output_summary={"http_status": response_status},
                error_code=f"HTTP_{response_status}" if response_status >= 400 else None,
            )
            if root_span is not None:
                record_span_in_active_buffer(root_span)

            app_obj: Any = scope.get("app")
            recorder = (
                getattr(getattr(app_obj, "state", None), "workflow_trace_recorder_port", None)
                if app_obj is not None
                else None
            )
            if recorder is not None and span_buf and final_ctx.tenant_id is not None:
                try:
                    if final_ctx.trace_detail_level is TraceDetailLevel.MINIMAL_ERRORS:
                        to_flush = tuple(s for s in span_buf if s.status_code != "OK")
                    else:
                        to_flush = tuple(span_buf)
                    if to_flush:
                        await recorder.record_span_batch_async(
                            tenant_id=final_ctx.tenant_id,
                            spans=to_flush,
                        )
                except Exception as exc:
                    _LOGGER.warning("Fail-open trace span flush skipped (%s)", type(exc).__name__)

            reset_observed_wal_lsn(lsn_tok)
            reset_active_span_buffer(buf_tok)
            reset_active_trace_context(ctx_tok)


__all__: tuple[str, ...] = ("WorkflowTraceAsgiMiddleware",)

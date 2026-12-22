"""Lean OpenTelemetry W3C `traceparent` Propagator, Noise Filter & Drain-Exit Flush (`Q-S1P-23`).

Coordinates (`RULE-03`):
- [Row 4: System of Analysis x Col 5: Azure Application Insights (`<= 5 GB/mo` Free Tier) / Structured Local Traces]
- Is It a Sidecar?: NO (`0` collector sidecar containers; in-process `opentelemetry-sdk` with explicit
  `/healthz` & HTTP `304` poll exclusion + mandatory `force_flush(3000)` before scale-to-zero job exit).
"""

from __future__ import annotations

import json
import logging
import os
import re
import secrets
import sys
from typing import Any, TextIO

_SENSITIVE_QUERY_PARAM_RE = re.compile(
    r"(?i)((?:^|[?&])(?:code|state|session_state|sig|skoid|access_token|id_token)=)[^&\s\"']+"
)


def redact_sensitive_query_in_path(raw_text: str) -> str:
    """Scrubs OAuth PKCE `?code=` / `?state=` and Azure SAS `?sig=` tokens from HTTP access log strings."""
    if "?" not in raw_text and "code=" not in raw_text and "sig=" not in raw_text:
        return raw_text
    return _SENSITIVE_QUERY_PARAM_RE.sub(r"\1[REDACTED]", raw_text)


class SensitiveQueryRedactingAccessFilter(logging.Filter):
    """Idempotent `uvicorn.access` log filter preventing OAuth/SAS query secrets from entering cloud logs."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.args, tuple) and len(record.args) >= 3:
            mutated = list(record.args)
            changed = False
            for idx, item in enumerate(mutated):
                if isinstance(item, str):
                    scrubbed = redact_sensitive_query_in_path(item)
                    if scrubbed != item:
                        mutated[idx] = scrubbed
                        changed = True
            if changed:
                record.args = tuple(mutated)
        if isinstance(record.msg, str):
            record.msg = redact_sensitive_query_in_path(record.msg)
        return True


def install_uvicorn_access_query_scrubber() -> None:
    access_logger = logging.getLogger("uvicorn.access")
    if not any(isinstance(f, SensitiveQueryRedactingAccessFilter) for f in access_logger.filters):
        access_logger.addFilter(SensitiveQueryRedactingAccessFilter())

_W3C_TRACEPARENT_RE = re.compile(
    r"^[0-9a-f]{2}-([0-9a-f]{32})-([0-9a-f]{16})-([0-9a-f]{2})$",
    re.IGNORECASE,
)

EXCLUDED_NOISE_PATHS: frozenset[str] = frozenset(
    {
        "/api/v1/healthz",
        "/healthz",
        "/favicon.ico",
    }
)


def should_sample_http_span(path: str, status_code: int) -> bool:
    """Suppresses `/healthz` liveness pings and HTTP `304 Not Modified` ETag polls (`Q-S1P-12` / `Q-S1P-23`)."""
    norm_path = path.split("?", 1)[0].strip()
    if norm_path in EXCLUDED_NOISE_PATHS:
        return False
    if status_code == 304:
        return False
    return True


def generate_w3c_traceparent(*, sampled: bool = True) -> tuple[str, str, str]:
    """Generates `(traceparent, trace_id_32hex, span_id_16hex)` with non-zero cryptographic entropy."""
    trace_id = secrets.token_hex(16)
    span_id = secrets.token_hex(8)
    flags = "01" if sampled else "00"
    return f"00-{trace_id}-{span_id}-{flags}", trace_id, span_id


def parse_or_mint_w3c_trace_ids(w3c_traceparent: str | None) -> tuple[str, str, str]:
    """Parses incoming W3C `traceparent` header or mints fresh `(traceparent, trace_id_32hex, span_id_16hex)`."""
    if w3c_traceparent:
        m = _W3C_TRACEPARENT_RE.match(w3c_traceparent.strip())
        if m:
            trace_id = m.group(1).lower()
            span_id = m.group(2).lower()
            flags = m.group(3).lower()
            if trace_id != ("0" * 32) and span_id != ("0" * 16):
                return f"00-{trace_id}-{span_id}-{flags}", trace_id, span_id
    return generate_w3c_traceparent()


def extract_job_parent_context(w3c_traceparent: str | None) -> Any:
    """Extracts OpenTelemetry `Context` from a PostgreSQL queue/outbox `w3c_traceparent` column."""
    if not w3c_traceparent:
        return None
    from opentelemetry.propagate import extract

    return extract({"traceparent": w3c_traceparent.strip()})


def configure_otel_tracer_provider(
    *,
    service_name: str = "quotation-engine",
    app_insights_connection_string: str | None = None,
) -> Any:
    """Initializes lean `TracerProvider` (attaching `AzureMonitorTraceExporter` iff connection string is set)."""
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor

    provider = TracerProvider(resource=Resource.create({"service.name": service_name}))
    conn_str = (
        app_insights_connection_string
        if app_insights_connection_string is not None
        else os.getenv("APPLICATIONINSIGHTS_CONNECTION_STRING", "")
    ).strip()

    if conn_str:
        from azure.monitor.opentelemetry.exporter import AzureMonitorTraceExporter

        exporter = AzureMonitorTraceExporter.from_connection_string(conn_str)
        # 2s incremental batch cadence so hard SIGKILL preemption risks <= 2s of diagnostic spans
        provider.add_span_processor(BatchSpanProcessor(exporter, schedule_delay_millis=2000))

    return provider


def flush_and_shutdown_otel_before_job_exit(
    provider: Any,
    *,
    timeout_millis: int = 2500,
    w3c_trace_id: str | None = None,
    jobs_processed: int = 0,
    fallback_stream: TextIO | None = None,
) -> bool:
    """CRITICAL (`Q-S1P-01` / `Q-S1P-23` / `G-Test 3`): Fail-open flush + `stdout` JSONL fallback on exit.

    Telemetry export failures (`503`, DNS blip, preempted socket) must NEVER raise or turn a completed
    worker batch into a non-zero exit code; instead, un-flushed state is emitted to kernel-piped `stdout` JSONL.
    """
    if provider is None:
        return True

    flushed = True
    error_reason: str | None = None

    force_flush = getattr(provider, "force_flush", None)
    if callable(force_flush):
        try:
            flushed = bool(force_flush(timeout_millis=timeout_millis))
            if not flushed:
                error_reason = f"FORCE_FLUSH_TIMEOUT_{timeout_millis}MS"
        except Exception as exc:
            flushed = False
            error_reason = f"FORCE_FLUSH_EXCEPTION:{type(exc).__name__}:{exc}"

    shutdown = getattr(provider, "shutdown", None)
    if callable(shutdown):
        try:
            shutdown()
        except Exception as exc:
            if error_reason is None:
                error_reason = f"SHUTDOWN_EXCEPTION:{type(exc).__name__}:{exc}"

    if not flushed or error_reason is not None:
        out = fallback_stream if fallback_stream is not None else sys.stdout
        fallback_record = {
            "event": "OTEL_FLUSH_FALLBACK",
            "flushed": False,
            "w3c_trace_id": w3c_trace_id or "none",
            "jobs_processed": int(jobs_processed),
            "reason": error_reason or "UNKNOWN_FLUSH_FAILURE",
        }
        try:
            out.write(json.dumps(fallback_record, sort_keys=True) + "\n")
            out.flush()
        except Exception:
            pass

    return flushed

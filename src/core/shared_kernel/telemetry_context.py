"""Ring 0 Shared Kernel W3C `traceparent` Telemetry Context Parser & Generator (`Q-S1P-23`).

Pure Python stdlib `re` + `secrets` (`0` OpenTelemetry SDK imports, `0` floats, `0` `Any`), allowing
Driving HTTP routers, Workers, and Core Use Cases to propagate W3C trace IDs without importing Driven adapters.
"""

from __future__ import annotations

import re
import secrets

# Version 00 only, as in `workflow_trace_contracts.parse_w3c_traceparent`. `ff` is invalid by
# the W3C spec and other versions are not understood here.
_W3C_TRACEPARENT_RE = re.compile(
    r"\A00-([0-9a-f]{32})-([0-9a-f]{16})-([0-9a-f]{2})\Z",
    re.ASCII,
)


def generate_w3c_traceparent(*, sampled: bool = True) -> tuple[str, str, str]:
    """Generates `(traceparent, trace_id_32hex, span_id_16hex)` with non-zero cryptographic entropy."""
    trace_id = secrets.token_hex(16)
    span_id = secrets.token_hex(8)
    flags = "01" if sampled else "00"
    return f"00-{trace_id}-{span_id}-{flags}", trace_id, span_id


def parse_or_mint_w3c_trace_ids(w3c_traceparent: str | None) -> tuple[str, str, str]:
    """Parses incoming W3C `traceparent` header or mints fresh `(traceparent, trace_id_32hex, span_id_16hex)`."""
    if w3c_traceparent:
        m = _W3C_TRACEPARENT_RE.match(w3c_traceparent.strip().lower())
        if m:
            trace_id = m.group(1)
            span_id = m.group(2)
            # Only the sampled bit is defined; other flag bits from the caller are not passed on.
            flags = "01" if int(m.group(3), 16) & 0x01 else "00"
            if trace_id != ("0" * 32) and span_id != ("0" * 16):
                return f"00-{trace_id}-{span_id}-{flags}", trace_id, span_id
    return generate_w3c_traceparent()

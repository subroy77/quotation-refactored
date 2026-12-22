"""Ring 0 Pure Contracts & ContextVar Spine for Platform Workflow Flight Recorder (`066.sql`).

Pure Python 3.12 stdlib leaf (`0` floats, `0` `Any`, `0` SDKs, `0` tenant nouns).
Defines W3C `traceparent` parsing/minting, bounded span & cognitive witness DTOs,
`RC-01..RC-07` root-cause taxonomy, and PgBouncer-safe transaction GUC context propagation.
"""

from __future__ import annotations

from collections.abc import Mapping
from contextvars import ContextVar, Token
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import StrEnum
import re
import secrets
from uuid import UUID

from src.core.shared_kernel.nda_pii_scrubber import redact_structural_summary_json

_W3C_TRACEPARENT_RE = re.compile(
    r"\A00-([0-9a-f]{32})-([0-9a-f]{16})-(0[01])\Z",
    re.ASCII,
)
_HEX32_RE = re.compile(r"\A[0-9a-f]{32}\Z", re.ASCII)
_HEX16_RE = re.compile(r"\A[0-9a-f]{16}\Z", re.ASCII)
_UI_ACTION_ID_RE = re.compile(r"\A[a-z][a-z0-9._\-]{1,95}\Z", re.ASCII)

ZERO_TRACE_ID: str = "0" * 32
ZERO_SPAN_ID: str = "0" * 16
MAX_SPANS_PER_REQUEST: int = 256
MAX_SPANS_PER_TRACE: int = 2000


class RingLayerKind(StrEnum):
    BROWSER_UI = "BROWSER_UI"
    API_GATEWAY = "API_GATEWAY"
    RING_3A_DRIVING_PORT = "RING_3A_DRIVING_PORT"
    RING_3B_USE_CASE = "RING_3B_USE_CASE"
    RING_3A_DRIVEN_PORT = "RING_3A_DRIVEN_PORT"
    PG16_SQL = "PG16_SQL"
    KEDA_WORKER = "KEDA_WORKER"
    AI_FOUNDRY = "AI_FOUNDRY"
    BLOB_VAULT = "BLOB_VAULT"
    WORM_NOTARY = "WORM_NOTARY"
    SYNC_DAEMON = "SYNC_DAEMON"


class MutationOpKind(StrEnum):
    INSERT = "INSERT"
    UPDATE = "UPDATE"
    DELETE = "DELETE"


class TraceDetailLevel(StrEnum):
    FULL_DIFFS = "FULL_DIFFS"
    SPANS_ONLY = "SPANS_ONLY"
    MINIMAL_ERRORS = "MINIMAL_ERRORS"


class RootCauseCategory(StrEnum):
    RC_01_OPTICAL_OCR_TABLE_FIDELITY = "RC_01_OPTICAL_OCR_TABLE_FIDELITY"
    RC_02_RAG_RETRIEVAL_RANKING = "RC_02_RAG_RETRIEVAL_RANKING"
    RC_03_SYNONYM_LEXICON_GAP = "RC_03_SYNONYM_LEXICON_GAP"
    RC_04_SEMANTIC_LIFTING_PROMPT = "RC_04_SEMANTIC_LIFTING_PROMPT"
    RC_05_ONTOLOGY_PHYSICS_RULE = "RC_05_ONTOLOGY_PHYSICS_RULE"
    RC_06_CALIBRATION_ABSTENTION = "RC_06_CALIBRATION_ABSTENTION"
    RC_07_CONCURRENCY_WIRING_STATE = "RC_07_CONCURRENCY_WIRING_STATE"


def mint_random_trace_id() -> str:
    """Mints a non-zero 32-hex lowercase W3C trace ID."""
    while True:
        candidate = secrets.token_hex(16)
        if candidate != ZERO_TRACE_ID:
            return candidate


def mint_random_span_id() -> str:
    """Mints a non-zero 16-hex lowercase W3C span ID."""
    while True:
        candidate = secrets.token_hex(8)
        if candidate != ZERO_SPAN_ID:
            return candidate


def format_w3c_traceparent(trace_id: str, span_id: str, *, sampled: bool = True) -> str:
    """Formats canonical `00-<32hex>-<16hex>-01` W3C traceparent header."""
    tid = trace_id.strip().lower()
    sid = span_id.strip().lower()
    if not _HEX32_RE.fullmatch(tid) or tid == ZERO_TRACE_ID:
        raise ValueError("INVALID_W3C_TRACE_ID")
    if not _HEX16_RE.fullmatch(sid) or sid == ZERO_SPAN_ID:
        raise ValueError("INVALID_W3C_SPAN_ID")
    flags = "01" if sampled else "00"
    return f"00-{tid}-{sid}-{flags}"


def parse_w3c_traceparent(raw_header: str | None) -> tuple[str, str, bool] | None:
    """Strict W3C `traceparent` parser rejecting malformed or all-zero IDs."""
    if not raw_header:
        return None
    m = _W3C_TRACEPARENT_RE.fullmatch(raw_header.strip().lower())
    if m is None:
        return None
    tid, sid, flags = m.group(1), m.group(2), m.group(3)
    if tid == ZERO_TRACE_ID or sid == ZERO_SPAN_ID:
        return None
    return tid, sid, (flags == "01")


def sanitize_ui_action_id(raw_action: str | None, *, default: str = "http.request") -> str:
    """Allowlists `X-UI-Action-Id` to safe lowercase dotted identifiers (`<= 96` chars)."""
    if not raw_action:
        return default
    cleaned = raw_action.strip().lower()
    if _UI_ACTION_ID_RE.fullmatch(cleaned):
        return cleaned
    return default


@dataclass(frozen=True, slots=True)
class TracePropagationContext:
    """Immutable active request/worker trace propagation envelope."""

    w3c_traceparent: str
    w3c_trace_id: str
    w3c_span_id: str
    parent_span_id: str | None
    ui_action_id: str
    tenant_id: UUID | None = None
    actor_oid: UUID | None = None
    build_git_sha: str = "unknown"
    cartridge_epoch_sha: str | None = None
    trace_detail_level: TraceDetailLevel = TraceDetailLevel.FULL_DIFFS

    def child_context(
        self,
        *,
        tenant_id: UUID | None = None,
        actor_oid: UUID | None = None,
        ui_action_id: str | None = None,
        trace_detail_level: TraceDetailLevel | None = None,
    ) -> TracePropagationContext:
        child_span = mint_random_span_id()
        return TracePropagationContext(
            w3c_traceparent=format_w3c_traceparent(self.w3c_trace_id, child_span),
            w3c_trace_id=self.w3c_trace_id,
            w3c_span_id=child_span,
            parent_span_id=self.w3c_span_id,
            ui_action_id=ui_action_id or self.ui_action_id,
            tenant_id=tenant_id if tenant_id is not None else self.tenant_id,
            actor_oid=actor_oid if actor_oid is not None else self.actor_oid,
            build_git_sha=self.build_git_sha,
            cartridge_epoch_sha=self.cartridge_epoch_sha,
            trace_detail_level=trace_detail_level or self.trace_detail_level,
        )


@dataclass(frozen=True, slots=True)
class WorkflowSpanEnvelope:
    """Exact row projection for `066.sql` `workflow_trace_spans` (`0` floats)."""

    tenant_id: UUID
    w3c_trace_id: str
    w3c_span_id: str
    parent_span_id: str | None
    service_name: str
    ring_layer: RingLayerKind
    port_or_stage: str
    operation_name: str
    ui_action_id: str
    actor_oid: UUID | None
    status_code: str
    started_at_utc: datetime
    duration_us: int
    wal_lsn_after: str | None = None
    input_summary_json: str = "{}"
    output_summary_json: str = "{}"
    error_code: str | None = None
    cartridge_epoch_sha: str | None = None
    build_git_sha: str = "unknown"

    def __post_init__(self) -> None:
        if isinstance(self.duration_us, bool) or self.duration_us < 0:
            raise ValueError("duration_us must be a non-negative integer.")
        if self.status_code not in {"OK", "ERROR", "ABSTAINED", "CONFLICT_409", "RATE_LIMITED"}:
            raise ValueError(f"INVALID_SPAN_STATUS_CODE:{self.status_code!r}")


@dataclass(frozen=True, slots=True)
class MutationDiffRecord:
    """Exact row projection for `066.sql` `workflow_mutation_diffs`."""

    diff_seq_id: int
    tenant_id: UUID
    w3c_trace_id: str
    w3c_span_id: str | None
    tx_id: int
    wal_lsn: str
    table_name: str
    op_kind: MutationOpKind
    row_pk_json: str
    changed_fields_json: str
    redacted_columns: tuple[str, ...]
    truncated: bool
    recorded_at_utc: datetime


@dataclass(frozen=True, slots=True)
class RagCandidateTraceItem:
    """Integer-BPS Dual-Graph RAG ranking trace item (`0` floats)."""

    rank: int
    chunk_or_family_id: str
    bm25_score_bps: int
    vector_sim_bps: int
    rrf_score_bps: int
    selected_into_context: bool
    exclusion_reason: str | None = None


@dataclass(frozen=True, slots=True)
class CognitiveAccuracyWitness:
    """Exact row projection for `066.sql` `workflow_cognitive_witnesses`."""

    witness_id: UUID
    tenant_id: UUID
    w3c_trace_id: str
    w3c_span_id: str
    specialist_stage: str
    model_slot: str
    model_deployment: str
    cartridge_epoch_sha: str | None
    cognitive_prefix_sha256: str | None
    rag_candidates: tuple[RagCandidateTraceItem, ...]
    symbolic_verdict: str
    pre_pava_confidence_bps: int | None
    post_pava_confidence_bps: int | None
    physics_proof_summary_json: str
    prompt_claim_blob_uri: str | None
    prompt_claim_sha256: str | None
    micro_inr_cost: int
    recorded_at_utc: datetime


_TRACE_CTX_VAR: ContextVar[TracePropagationContext | None] = ContextVar(
    "platform_active_trace_context",
    default=None,
)
_SPAN_BUFFER_VAR: ContextVar[list[WorkflowSpanEnvelope] | None] = ContextVar(
    "platform_active_span_buffer",
    default=None,
)
_WAL_LSN_VAR: ContextVar[str | None] = ContextVar(
    "platform_active_wal_lsn",
    default=None,
)


def get_active_trace_context() -> TracePropagationContext | None:
    return _TRACE_CTX_VAR.get()


def bind_active_trace_context(
    ctx: TracePropagationContext | None,
) -> Token[TracePropagationContext | None]:
    return _TRACE_CTX_VAR.set(ctx)


def reset_active_trace_context(token: Token[TracePropagationContext | None]) -> None:
    _TRACE_CTX_VAR.reset(token)


def bind_active_span_buffer(
    buf: list[WorkflowSpanEnvelope] | None,
) -> Token[list[WorkflowSpanEnvelope] | None]:
    return _SPAN_BUFFER_VAR.set(buf)


def reset_active_span_buffer(token: Token[list[WorkflowSpanEnvelope] | None]) -> None:
    _SPAN_BUFFER_VAR.reset(token)


def record_span_in_active_buffer(span: WorkflowSpanEnvelope) -> bool:
    """Appends a span into the active request/worker bounded buffer (`<= 256` spans)."""
    buf = _SPAN_BUFFER_VAR.get()
    if buf is None or len(buf) >= MAX_SPANS_PER_REQUEST:
        return False
    buf.append(span)
    return True


def record_observed_wal_lsn(lsn: str | None) -> None:
    if lsn and "/" in lsn:
        _WAL_LSN_VAR.set(lsn.strip())


def get_observed_wal_lsn() -> str | None:
    return _WAL_LSN_VAR.get()


def bind_observed_wal_lsn(lsn: str | None) -> Token[str | None]:
    return _WAL_LSN_VAR.set(lsn)


def reset_observed_wal_lsn(token: Token[str | None]) -> None:
    _WAL_LSN_VAR.reset(token)


def build_span_envelope_from_context(
    ctx: TracePropagationContext,
    *,
    service_name: str,
    ring_layer: RingLayerKind,
    port_or_stage: str,
    operation_name: str,
    status_code: str,
    started_at_utc: datetime | None = None,
    duration_us: int = 0,
    wal_lsn_after: str | None = None,
    input_summary: Mapping[str, object] | None = None,
    output_summary: Mapping[str, object] | None = None,
    error_code: str | None = None,
) -> WorkflowSpanEnvelope | None:
    if ctx.tenant_id is None:
        return None
    return WorkflowSpanEnvelope(
        tenant_id=ctx.tenant_id,
        w3c_trace_id=ctx.w3c_trace_id,
        w3c_span_id=ctx.w3c_span_id,
        parent_span_id=ctx.parent_span_id,
        service_name=service_name[:80],
        ring_layer=ring_layer,
        port_or_stage=port_or_stage[:128],
        operation_name=operation_name[:160],
        ui_action_id=ctx.ui_action_id[:96],
        actor_oid=ctx.actor_oid,
        status_code=status_code,
        started_at_utc=started_at_utc or datetime.now(timezone.utc),
        duration_us=max(0, int(duration_us)),
        wal_lsn_after=wal_lsn_after,
        input_summary_json=redact_structural_summary_json(input_summary, max_bytes=8192),
        output_summary_json=redact_structural_summary_json(output_summary, max_bytes=8192),
        error_code=error_code[:128] if error_code else None,
        cartridge_epoch_sha=ctx.cartridge_epoch_sha,
        build_git_sha=ctx.build_git_sha[:64],
    )


__all__: tuple[str, ...] = (
    "CognitiveAccuracyWitness",
    "MAX_SPANS_PER_REQUEST",
    "MAX_SPANS_PER_TRACE",
    "MutationDiffRecord",
    "MutationOpKind",
    "RagCandidateTraceItem",
    "RingLayerKind",
    "RootCauseCategory",
    "TraceDetailLevel",
    "TracePropagationContext",
    "WorkflowSpanEnvelope",
    "ZERO_SPAN_ID",
    "ZERO_TRACE_ID",
    "bind_active_span_buffer",
    "bind_active_trace_context",
    "bind_observed_wal_lsn",
    "build_span_envelope_from_context",
    "format_w3c_traceparent",
    "get_active_trace_context",
    "get_observed_wal_lsn",
    "mint_random_span_id",
    "mint_random_trace_id",
    "parse_w3c_traceparent",
    "record_observed_wal_lsn",
    "record_span_in_active_buffer",
    "reset_active_span_buffer",
    "reset_active_trace_context",
    "reset_observed_wal_lsn",
    "sanitize_ui_action_id",
)

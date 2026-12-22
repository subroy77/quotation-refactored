"""Independent Pydantic v2 Wire Contracts, Wall-1 P-53 Guards, CSRF & WAL-LSN Dependencies.

Single-owner Supply + Bridge gateway wire layer (`0` imports from `quotation_wire_contracts.py`,
`0` imports from `src.core.ports.driven.*`, `0` `typing.Any`, `0` `SupplyWireJsonDict`,
`0` `float` fields, `0` OpenAPI lookarounds, `extra="forbid"` on all request & response models,
and `0` `-Input`/`-Output` split schemas).
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import asdict, is_dataclass
from datetime import datetime, timezone
from decimal import Decimal
import json
from typing import Annotated
from urllib.parse import urlparse
from uuid import UUID

from fastapi import Header, HTTPException, Query, Request, status
from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    PlainSerializer,
    StrictBool,
    StrictInt,
    WithJsonSchema,
    field_validator,
    model_validator,
)

from src.adapters.driving.web_api.auth_entra_oidc import (
    CSRF_CUSTOM_HEADER_NAME,
    CSRF_CUSTOM_HEADER_VALUE,
    HTTPS_SESSION_COOKIE_NAME,
    LOCAL_HTTP_SESSION_COOKIE_NAME,
)
from src.core.shared_kernel.supply.supply_auth_stepup_wire_contracts import (
    PG_BIGINT_MAX,
    PG_BIGINT_MIN,
    SUPPLY_COMMITTED_WAL_LSN_HEADER_NAME,
    SupplyCsrfEnforcementMode,
    SupplyCsrfEvaluationInput,
    SupplyWireWalLsnMode,
    evaluate_supply_csrf_gate,
    resolve_supply_wire_wal_lsn_headers,
)
from src.core.shared_kernel.supply.supply_overlay_and_studio_contracts import (
    Wall1CurrencyLeakViolationError,
)
from src.core.shared_kernel.supply.supply_sql_closure_contracts import (
    SupplyWalLsnFormatError,
    parse_canonical_supply_wal_lsn,
)
from src.core.shared_kernel.supply.supply_wire_openapi_contracts import (
    evaluate_supply_wire_wall1_text,
    validate_supply_wire_decimal_string,
)

# ---------------------------------------------------------------------------
# 1. Clean OpenAPI 3.1.0 Paired WithJsonSchema Types (0 Floats, 0 Lookarounds)
# ---------------------------------------------------------------------------

_DECIMAL_JSON_SCHEMA: dict[str, object] = {
    "type": "string",
    "pattern": "^-?[0-9]+(?:\\.[0-9]+)?$",
    "minLength": 1,
    "maxLength": 64,
}
_WAL_LSN_JSON_SCHEMA: dict[str, object] = {
    "type": "string",
    "pattern": "^(?:0|[1-9A-F][0-9A-F]{0,7})/(?:0|[1-9A-F][0-9A-F]{0,7})$",
    "minLength": 3,
    "maxLength": 17,
}
_WALL1_SINGLE_LINE_JSON_SCHEMA: dict[str, object] = {
    "type": "string",
    "maxLength": 4096,
}
_WALL1_MULTILINE_JSON_SCHEMA: dict[str, object] = {
    "type": "string",
    "maxLength": 32768,
}

MAX_DECIMAL_ADJUSTED_EXPONENT: int = 12


def _validate_exact_decimal_input(raw_value: object) -> Decimal:
    if isinstance(raw_value, Decimal):
        dec = validate_supply_wire_decimal_string(str(raw_value))
    else:
        dec = validate_supply_wire_decimal_string(raw_value)
    if abs(dec.adjusted()) > MAX_DECIMAL_ADJUSTED_EXPONENT:
        raise ValueError(
            f"Decimal magnitude exponent exceeds +/-{MAX_DECIMAL_ADJUSTED_EXPONENT}."
        )
    return dec


def _validate_wal_lsn_wire(raw_value: object) -> str:
    if not isinstance(raw_value, str):
        raise SupplyWalLsnFormatError("WAL-LSN value must be a string.")
    return parse_canonical_supply_wal_lsn(raw_value).canonical_str


def _validate_wall1_single_line(raw_value: str) -> str:
    ok, hit = evaluate_supply_wire_wall1_text(raw_value, allow_multiline=False)
    if not ok:
        raise Wall1CurrencyLeakViolationError(
            f"WALL1_CURRENCY_LEAK_VIOLATION: Forbidden commercial currency token {hit!r} in Supply text."
        )
    return raw_value


def _validate_wall1_multiline(raw_value: str) -> str:
    ok, hit = evaluate_supply_wire_wall1_text(raw_value, allow_multiline=True)
    if not ok:
        raise Wall1CurrencyLeakViolationError(
            f"WALL1_CURRENCY_LEAK_VIOLATION: Forbidden commercial currency token {hit!r} in Supply markdown."
        )
    return raw_value


StrictBigIntWire = Annotated[int, StrictInt, Field(ge=PG_BIGINT_MIN, le=PG_BIGINT_MAX)]
StrictNonNegIntWire = Annotated[int, StrictInt, Field(ge=0, le=PG_BIGINT_MAX)]
StrictPosIntWire = Annotated[int, StrictInt, Field(ge=1, le=PG_BIGINT_MAX)]
StrictBoolWire = Annotated[bool, StrictBool]

ExactDecimalWire = Annotated[
    Decimal,
    BeforeValidator(_validate_exact_decimal_input),
    PlainSerializer(lambda v: str(v), return_type=str, when_used="json"),
    WithJsonSchema(_DECIMAL_JSON_SCHEMA, mode="validation"),
    WithJsonSchema(_DECIMAL_JSON_SCHEMA, mode="serialization"),
]

WalLsnWire = Annotated[
    str,
    AfterValidator(_validate_wal_lsn_wire),
    WithJsonSchema(_WAL_LSN_JSON_SCHEMA, mode="validation"),
    WithJsonSchema(_WAL_LSN_JSON_SCHEMA, mode="serialization"),
]

Wall1TechnicalTextWire = Annotated[
    str,
    AfterValidator(_validate_wall1_single_line),
    WithJsonSchema(_WALL1_SINGLE_LINE_JSON_SCHEMA, mode="validation"),
    WithJsonSchema(_WALL1_SINGLE_LINE_JSON_SCHEMA, mode="serialization"),
]

Wall1MultilineMarkdownWire = Annotated[
    str,
    AfterValidator(_validate_wall1_multiline),
    WithJsonSchema(_WALL1_MULTILINE_JSON_SCHEMA, mode="validation"),
    WithJsonSchema(_WALL1_MULTILINE_JSON_SCHEMA, mode="serialization"),
]


def to_json_safe_dict(value: object) -> dict[str, object]:
    """Converts dataclasses/mappings/UUID/Decimal cleanly to JSON-serializable dict."""
    if is_dataclass(value) and not isinstance(value, type):
        raw = asdict(value)
    elif isinstance(value, BaseModel):
        raw = value.model_dump(exclude_none=True, mode="json")
    elif isinstance(value, dict):
        raw = value
    else:
        raw = dict(value)  # type: ignore[arg-type]
    return json.loads(json.dumps(raw, default=str))


def to_json_safe_list(items: object) -> list[dict[str, object]]:
    if items is None:
        return []
    out: list[dict[str, object]] = []
    for item in items:  # type: ignore[attr-defined]
        out.append(to_json_safe_dict(item))
    return out


# ---------------------------------------------------------------------------
# 2. Shared FastAPI CSRF & Frame 2B WAL-LSN Wire Dependencies
# ---------------------------------------------------------------------------


def _origin_same_origin(request: Request) -> bool:
    origin_raw = (request.headers.get("Origin") or request.headers.get("Referer") or "").strip()
    if not origin_raw:
        return True
    origin_host = (urlparse(origin_raw).hostname or "").lower()
    req_host = (request.url.hostname or "").lower()
    if origin_host and req_host and origin_host != req_host:
        return False
    return True


def require_cookie_or_valid_csrf_header(request: Request) -> None:
    """Cookie-conditional CSRF dependency (`test_ca05`-safe for pure Bearer, blocks forged headers)."""
    csrf_hdr = (request.headers.get(CSRF_CUSTOM_HEADER_NAME) or "").strip()
    auth_hdr = (request.headers.get("Authorization") or "").strip()
    has_bearer = auth_hdr.lower().startswith("bearer ") and bool(auth_hdr[7:].strip())
    cookie_tok = (
        request.cookies.get(HTTPS_SESSION_COOKIE_NAME)
        or request.cookies.get(LOCAL_HTTP_SESSION_COOKIE_NAME)
        or ""
    ).strip()
    receipt = evaluate_supply_csrf_gate(
        SupplyCsrfEvaluationInput(
            http_method=request.method.upper(),
            enforcement_mode=SupplyCsrfEnforcementMode.COOKIE_CONDITIONAL_OR_VALID_HEADER,
            has_session_cookie=bool(cookie_tok),
            has_bearer_authorization=has_bearer,
            x_requested_with_value=csrf_hdr if csrf_hdr else None,
            origin_or_referer_same_origin=_origin_same_origin(request),
            evaluated_at_utc_iso=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        )
    )
    if receipt.http_status_code != 200:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"{receipt.error_code}: CSRF validation failed.",
        )


def require_unconditional_csrf_header(request: Request) -> None:
    """Unconditional `X-Requested-With: QuotationWorkbench` guard for 7+1 Supply/Bridge routers."""
    csrf_hdr = (request.headers.get(CSRF_CUSTOM_HEADER_NAME) or "").strip()
    auth_hdr = (request.headers.get("Authorization") or "").strip()
    has_bearer = auth_hdr.lower().startswith("bearer ") and bool(auth_hdr[7:].strip())
    cookie_tok = (
        request.cookies.get(HTTPS_SESSION_COOKIE_NAME)
        or request.cookies.get(LOCAL_HTTP_SESSION_COOKIE_NAME)
        or ""
    ).strip()
    receipt = evaluate_supply_csrf_gate(
        SupplyCsrfEvaluationInput(
            http_method=request.method.upper(),
            enforcement_mode=SupplyCsrfEnforcementMode.UNCONDITIONAL_CUSTOM_HEADER,
            has_session_cookie=bool(cookie_tok),
            has_bearer_authorization=has_bearer,
            x_requested_with_value=csrf_hdr if csrf_hdr else None,
            origin_or_referer_same_origin=_origin_same_origin(request),
            evaluated_at_utc_iso=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        )
    )
    if receipt.http_status_code != 200:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                f"CSRF_HEADER_REQUIRED: Expected '{CSRF_CUSTOM_HEADER_NAME}: "
                f"{CSRF_CUSTOM_HEADER_VALUE}'."
            ),
        )


async def resolve_supply_wal_lsn_fence_dep(
    request: Request,
    min_wal_lsn: str | None = Query(default=None),
    x_min_wal_lsn: str | None = Header(default=None, alias="X-Min-Wal-Lsn"),
) -> str | None:
    """Validates `min_wal_lsn` / `X-Min-Wal-Lsn`, merges via max(), and fences standby reads."""
    if min_wal_lsn is None and x_min_wal_lsn is None:
        return None
    if min_wal_lsn is not None:
        parse_canonical_supply_wal_lsn(min_wal_lsn)
    if x_min_wal_lsn is not None:
        parse_canonical_supply_wal_lsn(x_min_wal_lsn)
    try:
        fence_port = request.app.state.supply_wal_fence_port
    except AttributeError:
        fence_port = None
    standby_ok = True
    if fence_port is not None:
        merged_preview = resolve_supply_wire_wal_lsn_headers(
            wal_lsn_mode=SupplyWireWalLsnMode.READ_FENCE_MIN_WAL_LSN,
            query_min_wal_lsn=min_wal_lsn,
            header_min_wal_lsn=x_min_wal_lsn,
            committed_header_name=SUPPLY_COMMITTED_WAL_LSN_HEADER_NAME,
            standby_fence_available=True,
        )
        if merged_preview.effective_min_wal_lsn is not None:
            standby_ok = await fence_port.fence_min_wal_lsn(
                merged_preview.effective_min_wal_lsn
            )
    receipt = resolve_supply_wire_wal_lsn_headers(
        wal_lsn_mode=SupplyWireWalLsnMode.READ_FENCE_MIN_WAL_LSN,
        query_min_wal_lsn=min_wal_lsn,
        header_min_wal_lsn=x_min_wal_lsn,
        committed_header_name=SUPPLY_COMMITTED_WAL_LSN_HEADER_NAME,
        standby_fence_available=standby_ok,
    )
    if receipt.http_status_code == 503:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="READ_REPLICA_WAL_LSN_FENCE_UNAVAILABLE",
            headers={"Retry-After": str(receipt.retry_after_seconds or 1)},
        )
    return receipt.effective_min_wal_lsn


async def resolve_supply_static_wal_lsn_dep(
    min_wal_lsn: str | None = Query(default=None),
    x_min_wal_lsn: str | None = Header(default=None, alias="X-Min-Wal-Lsn"),
) -> str | None:
    """Syntax-validates optional WAL-LSN parameters on static non-DB downloads (`0` DB round-trips)."""
    if min_wal_lsn is None and x_min_wal_lsn is None:
        return None
    if min_wal_lsn is not None:
        parse_canonical_supply_wal_lsn(min_wal_lsn)
    if x_min_wal_lsn is not None:
        parse_canonical_supply_wal_lsn(x_min_wal_lsn)
    receipt = resolve_supply_wire_wal_lsn_headers(
        wal_lsn_mode=SupplyWireWalLsnMode.STATIC_NO_DB_READ,
        query_min_wal_lsn=min_wal_lsn,
        header_min_wal_lsn=x_min_wal_lsn,
        committed_header_name=SUPPLY_COMMITTED_WAL_LSN_HEADER_NAME,
        standby_fence_available=True,
    )
    return receipt.effective_min_wal_lsn


async def stamp_committed_wal_lsn_headers(
    request: Request,
    *,
    committed_wal_lsn: str | None = None,
    traceparent: str | None = None,
) -> tuple[str, dict[str, str]]:
    """Resolves canonical `X-Committed-Wal-Lsn` header and response dict value for all POST ops."""
    eff_lsn = (committed_wal_lsn or "").strip()
    if not eff_lsn:
        try:
            fence_port = request.app.state.supply_wal_fence_port
        except AttributeError:
            fence_port = None
        if fence_port is not None:
            eff_lsn = await fence_port.read_current_committed_wal_lsn()
    if not eff_lsn:
        eff_lsn = "0/0"
    else:
        parse_canonical_supply_wal_lsn(eff_lsn)
    headers: dict[str, str] = {
        SUPPLY_COMMITTED_WAL_LSN_HEADER_NAME: eff_lsn,
        "Cache-Control": "no-store",
    }
    if traceparent:
        headers["traceparent"] = traceparent
    return eff_lsn, headers


# ---------------------------------------------------------------------------
# 3. Base Wire Request & Response Models (`extra="forbid"` on Both!)
# ---------------------------------------------------------------------------


class SupplyWireModel(BaseModel):
    """Strict zero-drift Supply/Bridge HTTP request base (`extra="forbid"`, `frozen=True`)."""

    model_config = ConfigDict(extra="forbid", frozen=True, str_strip_whitespace=False)


class SupplyTypedItemRequestModel(SupplyWireModel):
    """Strict `extra="forbid"` request item model yielding clean non-null dict entries to domain parsers."""

    def to_clean_dict(self) -> dict[str, object]:
        return self.model_dump(exclude_none=True, mode="json")

    def __iter__(self) -> Iterator[tuple[str, object]]:  # type: ignore[override]
        return iter(self.to_clean_dict().items())

    def __getitem__(self, key: str) -> object:
        return self.to_clean_dict()[key]

    def get(self, key: str, default: object = None) -> object:
        return self.to_clean_dict().get(key, default)

    def keys(self) -> tuple[str, ...]:
        return tuple(self.to_clean_dict().keys())

    def items(self) -> tuple[tuple[str, object], ...]:
        return tuple(self.to_clean_dict().items())


class SupplyWireResponseModel(BaseModel):
    """Strict zero-drift Supply/Bridge HTTP JSON response base (`extra="forbid"`, `frozen=True`)."""

    model_config = ConfigDict(extra="forbid", frozen=True)


class SupplyEmptyBodyRequest(SupplyWireModel):
    """Strict empty request body rejecting unknown forged keys while allowing empty `{}`."""


class SupplyGenericActionResponse(SupplyWireResponseModel):
    """Generic typed response envelope stamped with canonical `committed_wal_lsn`."""

    committed_wal_lsn: str = ""


# ---------------------------------------------------------------------------
# 4. Upload & Optical Studio Contracts (`catalog_upload_router.py` — 16 ops)
# ---------------------------------------------------------------------------


class CheckUploadHashCandidateItem(SupplyWireModel):
    client_sha256: str
    byte_size: StrictNonNegIntWire
    relative_path: str = ""
    filename: str | None = None
    artifact_class: str | None = None
    declared_mime_type: str | None = None

    @model_validator(mode="after")
    def _ensure_path_or_filename(self) -> CheckUploadHashCandidateItem:
        if not (self.relative_path.strip() or (self.filename or "").strip()):
            raise ValueError("relative_path or filename is required.")
        return self


class CheckSupplyUploadHashesRequest(SupplyWireModel):
    door_kind: str = "D1_WEB_WORKBENCH_DROP"
    batch_label: str = "Supply Upload Batch"
    reextract_mode: str = "NONE_SKIP_DUPLICATE"
    candidates: list[CheckUploadHashCandidateItem]
    # A drop of more files than one request may carry is sent in several requests. Passing the
    # batch id returned by the first one keeps the whole drop in a single batch.
    append_to_batch_id: UUID | None = None


class UploadPreflightItemWire(SupplyWireResponseModel):
    job_id: str = ""
    client_sha256: str = ""
    byte_size: StrictNonNegIntWire = 0
    relative_path: str = ""
    artifact_class: str = ""
    disposition: str = ""
    upload_lane: str = ""
    existing_artifact_id: str | None = None


class UploadPreflightPlanWire(SupplyWireResponseModel):
    batch_id: str = ""
    tenant_id: str = ""
    door_kind: str = ""
    batch_label: str = ""
    reextract_mode: str = ""
    total_candidates: StrictNonNegIntWire = 0
    dedup_skipped_count: StrictNonNegIntWire = 0
    upload_required_count: StrictNonNegIntWire = 0
    items: list[UploadPreflightItemWire] = Field(default_factory=list)


class SupplySourceArtifactWire(SupplyWireResponseModel):
    artifact_id: str = ""
    tenant_id: str = ""
    original_filename: str = ""
    relative_folder_path: str = ""
    file_sha256: str = ""
    byte_size: StrictNonNegIntWire = 0
    declared_mime_type: str = ""
    artifact_class: str = ""
    artifact_status: str = ""
    quarantine_blob_uri: str | None = None
    sanitized_blob_uri: str | None = None
    page_count: StrictNonNegIntWire = 0
    active_extraction_gen: StrictNonNegIntWire = 0
    active_extractor_version: str = ""
    created_at_utc: str = ""


class SupplyIngestionJobWire(SupplyWireResponseModel):
    job_id: str = ""
    batch_id: str = ""
    tenant_id: str = ""
    artifact_id: str | None = None
    relative_path: str = ""
    byte_size: StrictNonNegIntWire = 0
    job_status: str = ""
    error_code: str | None = None
    created_at_utc: str = ""


class QuarantineSasGrantWire(SupplyWireResponseModel):
    upload_id: str = ""
    staging_blob_name: str = ""
    sas_upload_url: str = ""
    expires_at_utc_iso: str = ""
    required_headers: dict[str, str] = Field(default_factory=dict)


class QuarantineScanReportWire(SupplyWireResponseModel):
    verified_head_byte_size: StrictNonNegIntWire = 0
    scan_enqueued: StrictBoolWire = False
    claimed_count: StrictNonNegIntWire = 0
    verified_count: StrictNonNegIntWire = 0
    quarantined_mismatch_count: StrictNonNegIntWire = 0


class SupplyBatchProgressSnapshotWire(SupplyWireResponseModel):
    batch_id: str = ""
    tenant_id: str = ""
    batch_label: str = ""
    batch_status: str = ""
    total_jobs_count: StrictNonNegIntWire = 0
    completed_jobs_count: StrictNonNegIntWire = 0
    failed_jobs_count: StrictNonNegIntWire = 0
    in_flight_jobs_count: StrictNonNegIntWire = 0
    weak_etag: str = ""
    jobs: list[SupplyIngestionJobWire] = Field(default_factory=list)


class OpticalExtractionDrainReportWire(SupplyWireResponseModel):
    claimed_jobs_count: StrictNonNegIntWire = 0
    completed_jobs_count: StrictNonNegIntWire = 0
    halted_jobs_count: StrictNonNegIntWire = 0
    billed_pages_count: StrictNonNegIntWire = 0
    cache_hit_pages_count: StrictNonNegIntWire = 0
    renormalized_pages_count: StrictNonNegIntWire = 0
    billed_micro_inr: StrictNonNegIntWire = 0
    avoided_micro_inr: StrictNonNegIntWire = 0


class NormalizedBBoxBpsWire(SupplyWireResponseModel):
    x0_bps: StrictNonNegIntWire = 0
    y0_bps: StrictNonNegIntWire = 0
    x1_bps: StrictNonNegIntWire = 10000
    y1_bps: StrictNonNegIntWire = 10000
    poly8_bps: list[StrictNonNegIntWire] | None = None


class OpticalAnchorBlockWire(SupplyWireResponseModel):
    anchor_id: str = ""
    unit_index: StrictPosIntWire = 1
    block_lexorank: str = ""
    block_kind: str = ""
    markdown_preview: str = ""
    html_table_preview: str | None = None
    confidence_bps: StrictNonNegIntWire = 0
    bbox_bps: NormalizedBBoxBpsWire | None = None
    heading_level: StrictNonNegIntWire | None = None
    is_visual_figure: StrictBoolWire = False
    footnote_markers: list[str] = Field(default_factory=list)
    dual_witness_conflicts: list[str] = Field(default_factory=list)


class OpticalPageSummaryWire(SupplyWireResponseModel):
    unit_index: StrictPosIntWire = 1
    unit_sha256: str = ""
    width_px: StrictNonNegIntWire = 0
    height_px: StrictNonNegIntWire = 0
    anchor_count: StrictNonNegIntWire = 0
    routing_disposition: str = ""
    anchors_blob_uri: str | None = None
    page_png_blob_uri: str | None = None


class ArtifactOpticalManifestWire(SupplyWireResponseModel):
    tenant_id: str = ""
    artifact_id: str = ""
    original_filename: str = ""
    file_sha256: str = ""
    artifact_status: str = ""
    extraction_gen: StrictNonNegIntWire = 0
    active_extractor_version: str = ""
    page_count: StrictNonNegIntWire = 0
    total_pages: StrictNonNegIntWire = 0
    sanitized_blob_uri: str | None = None
    billed_pages_count: StrictNonNegIntWire = 0
    cache_avoided_pages_count: StrictNonNegIntWire = 0
    billed_micro_inr: StrictNonNegIntWire = 0
    avoided_micro_inr: StrictNonNegIntWire = 0
    formatted_billed_inr: str = "0.00"
    formatted_avoided_inr: str = "0.00"
    pages: list[OpticalPageSummaryWire] = Field(default_factory=list)
    anchors_by_page: dict[str, list[OpticalAnchorBlockWire]] = Field(default_factory=dict)


class CheckSupplyUploadHashesResponse(SupplyWireResponseModel):
    plan: UploadPreflightPlanWire
    ignored_os_noise_count: StrictNonNegIntWire = 0
    snapshot: SupplyBatchProgressSnapshotWire | None = None
    committed_wal_lsn: str = ""


class UploadInlineVerifiedStreamResponse(SupplyWireResponseModel):
    artifact: SupplySourceArtifactWire
    job: SupplyIngestionJobWire
    reused_by_dedup: StrictBoolWire = False
    committed_wal_lsn: str = ""


class InitQuarantineSasUploadRequest(SupplyWireModel):
    batch_id: UUID
    job_id: UUID | None = None
    door_kind: str = "D1_WEB_WORKBENCH_DROP"
    artifact_class: str = "PDF_BROCHURE_C1"
    relative_path: str
    declared_mime_type: str = "application/pdf"
    declared_byte_size: StrictNonNegIntWire
    client_sha256: str


class InitQuarantineSasUploadResponse(SupplyWireResponseModel):
    sas_session: QuarantineSasGrantWire
    committed_wal_lsn: str = ""


class CommitQuarantineSasUploadRequest(SupplyWireModel):
    upload_id: UUID
    wait_for_quarantine_scan: StrictBoolWire = False
    defer_quarantine_scan_worker: StrictBoolWire = False
    wait_for_verification: StrictBoolWire | None = None
    defer_verification_worker: StrictBoolWire | None = None


class CommitQuarantineSasUploadResponse(SupplyWireResponseModel):
    upload_id: str
    verified_head_byte_size: StrictNonNegIntWire
    enqueued_job: SupplyIngestionJobWire
    quarantine_scan_report: QuarantineScanReportWire | None = None
    snapshot: SupplyBatchProgressSnapshotWire | None = None
    committed_wal_lsn: str = ""


class CancelPendingSupplyBatchResponse(SupplyWireResponseModel):
    batch_id: str
    cancelled_jobs_count: StrictNonNegIntWire
    snapshot: SupplyBatchProgressSnapshotWire | None = None
    committed_wal_lsn: str = ""


class LatestSupplyUploadBatchResponse(SupplyWireResponseModel):
    latest_batch_id: str | None = None
    snapshot: SupplyBatchProgressSnapshotWire | None = None


class SupplyBatchProgressResponse(SupplyWireResponseModel):
    batch_id: str
    weak_etag: str = ""
    snapshot: SupplyBatchProgressSnapshotWire | None = None


class SupplyArtifactsListResponse(SupplyWireResponseModel):
    limit: StrictNonNegIntWire
    offset: StrictNonNegIntWire
    total_count: StrictNonNegIntWire = 0
    studio_ready_count: StrictNonNegIntWire = 0
    folders: list[str] = Field(default_factory=list)
    artifacts: list[SupplySourceArtifactWire] = Field(default_factory=list)


class TriggerOpticalExtractionRequest(SupplyWireModel):
    """Exact 6-field optional defaulted request preserving RO `test_ca05` empty `{}`."""

    execution_mode: str = "INSTANT_DRAIN"
    reextract_mode: str = "NONE_SKIP_DUPLICATE"
    wait_for_drain: StrictBoolWire | None = None
    batch_cap_micro_inr: StrictNonNegIntWire | None = None
    max_jobs_cap: StrictNonNegIntWire | None = None
    only_below_algo_rev: StrictNonNegIntWire | None = None


class TriggerOpticalExtractionResponse(SupplyWireResponseModel):
    execution_mode: str = "INSTANT_DRAIN"
    enqueued_optical_jobs_count: StrictNonNegIntWire = 0
    optical_extraction_report: OpticalExtractionDrainReportWire | None = None
    manifest: ArtifactOpticalManifestWire | None = None
    committed_wal_lsn: str = ""


class UnlockPdfPassphraseRequest(SupplyWireModel):
    """Preserves RO `test_ca05:1764` contract with strict `extra="forbid"`."""

    passphrase: str
    wait_for_drain: StrictBoolWire = False


class UnlockPdfPassphraseResponse(SupplyWireResponseModel):
    artifact_id: str
    unlocked_sanitized_uri: str
    page_count: StrictNonNegIntWire
    reset_jobs_count: StrictNonNegIntWire
    optical_extraction_report: OpticalExtractionDrainReportWire | None = None
    manifest: ArtifactOpticalManifestWire | None = None
    committed_wal_lsn: str = ""


class SupplyArtifactOpticalPagesResponse(SupplyWireResponseModel):
    artifact_id: str
    total_pages: StrictNonNegIntWire = 0
    pages: list[OpticalPageSummaryWire] = Field(default_factory=list)
    anchors_by_page: dict[str, list[OpticalAnchorBlockWire]] = Field(default_factory=dict)


class SupplyArtifactSinglePageAnchorsResponse(SupplyWireResponseModel):
    artifact_id: str
    page_number: StrictPosIntWire
    anchors: list[OpticalAnchorBlockWire] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# 5. Corpus Triage Contracts (`catalog_triage_router.py` — 9 ops)
# ---------------------------------------------------------------------------


class SixDomainAuthorityVectorInputWire(SupplyTypedItemRequestModel):
    t_grammar: str = "NONE"
    t_physics: str = "NONE"
    t_statutory: str = "NONE"
    t_accessories: str = "NONE"
    t_marketing: str = "NONE"
    t_enclosure: str = "NONE"


class GenerativeSlotDensityScoreInputWire(SupplyTypedItemRequestModel):
    has_ordering_box: StrictBoolWire = False
    slot_count: StrictNonNegIntWire = 0
    total_option_token_chars: StrictNonNegIntWire = 0
    cad_formula_count: StrictNonNegIntWire = 0
    spec_table_count: StrictNonNegIntWire = 0


class ProposedArtifactSliceInputWire(SupplyTypedItemRequestModel):
    target_family_code: str
    slice_role: str
    slice_topology: str
    unit_indices: list[StrictNonNegIntWire]
    authority_vector: SixDomainAuthorityVectorInputWire = Field(
        default_factory=SixDomainAuthorityVectorInputWire
    )
    density_score: GenerativeSlotDensityScoreInputWire = Field(
        default_factory=GenerativeSlotDensityScoreInputWire
    )
    variant_partition_key: str = "ROOT"
    family_selector_hint: str | None = None
    market_scope_tags: list[str] = Field(default_factory=lambda: ["GLOBAL_ALL"])
    cited_block_lexoranks: list[str] = Field(default_factory=list)
    supersedes_artifact_id: str | None = None
    rationale_summary: str = ""
    suggested_variant_partition_key: str | None = None
    cousin_taxonomy_edge_hint: dict[str, str] | None = None


class RunCorpusTriageRequest(SupplyWireModel):
    batch_id: UUID | None = None
    artifact_ids: list[UUID] | None = None
    include_already_triaged: StrictBoolWire = False
    include_green: StrictBoolWire = True
    max_items: StrictPosIntWire = Field(default=100, ge=1, le=500)
    execution_mode: str = "AUTO"


class CorpusTriagePassReportWire(SupplyWireResponseModel):
    evaluated_count: StrictNonNegIntWire = 0
    green_auto_staged_count: StrictNonNegIntWire = 0
    amber_parked_count: StrictNonNegIntWire = 0
    overlap_cluster_count: StrictNonNegIntWire = 0
    stp_committed_count: StrictNonNegIntWire = 0
    outbox_rows_emitted_count: StrictNonNegIntWire = 0


class RunCorpusTriageResponse(SupplyWireResponseModel):
    report: CorpusTriagePassReportWire | None = None
    escalated_to_keda: StrictBoolWire = False
    committed_wal_lsn: str = ""


class StewardTriageResolutionItemRequest(SupplyWireModel):
    job_id: UUID
    artifact_id: UUID
    extraction_gen: StrictPosIntWire = 1
    slices: list[ProposedArtifactSliceInputWire]


class ResolveStewardTriageRequest(SupplyWireModel):
    resolution_mode: str
    items: list[StewardTriageResolutionItemRequest]
    expected_family_epochs: dict[str, StrictNonNegIntWire] = Field(default_factory=dict)
    superseded_slice_ids: list[UUID] = Field(default_factory=list)
    steward_note: Wall1TechnicalTextWire = ""


class CommittedSliceSummaryWire(SupplyWireResponseModel):
    slice_id: str = ""
    artifact_id: str = ""
    target_family_code: str = ""
    variant_partition_key: str = "ROOT"
    slice_role: str = ""
    new_family_epoch: StrictNonNegIntWire = 1


class StewardTriageResolutionOutcomeWire(SupplyWireResponseModel):
    resolution_mode: str = ""
    committed_slices: list[CommittedSliceSummaryWire] = Field(default_factory=list)
    superseded_slice_ids: list[str] = Field(default_factory=list)
    outbox_rows_emitted_count: StrictNonNegIntWire = 0


class ResolveStewardTriageResponse(SupplyWireResponseModel):
    outcome: StewardTriageResolutionOutcomeWire
    committed_wal_lsn: str = ""


class TriageQueueItemWire(SupplyWireResponseModel):
    job_id: str = ""
    artifact_id: str = ""
    original_filename: str = ""
    triage_band: str = ""
    confidence_bps: StrictNonNegIntWire = 0
    target_family_code: str = ""
    variant_partition_key: str = "ROOT"
    slice_role: str = ""
    page_count: StrictNonNegIntWire = 0
    rationale_summary: str = ""


class TriageQueueCountsWire(SupplyWireResponseModel):
    total_count: StrictNonNegIntWire = 0
    green_count: StrictNonNegIntWire = 0
    amber_count: StrictNonNegIntWire = 0
    overlap_cluster_count: StrictNonNegIntWire = 0
    outbox_rows_emitted_count: StrictNonNegIntWire = 0


class TriageQueueResponse(SupplyWireResponseModel):
    items: list[TriageQueueItemWire] = Field(default_factory=list)
    counts: TriageQueueCountsWire = Field(default_factory=TriageQueueCountsWire)


class ReadyTriagePageResponse(SupplyWireResponseModel):
    items: list[TriageQueueItemWire] = Field(default_factory=list)
    total_count: StrictNonNegIntWire = 0
    limit: StrictPosIntWire = 50
    offset: StrictNonNegIntWire = 0
    has_more: StrictBoolWire = False


class TriggerTriageReanalysisRequest(SupplyWireModel):
    batch_id: UUID | None = None
    artifact_ids: list[UUID] = Field(default_factory=list)
    min_confidence_bps: StrictNonNegIntWire | None = Field(default=None, ge=0, le=10_000)
    include_already_triaged: StrictBoolWire = True
    rationale: Wall1TechnicalTextWire = "Steward triggered corpus triage reanalysis."


class TriggerTriageReanalysisResponse(SupplyWireResponseModel):
    reanalysis_run_id: str
    status: str
    target_artifact_count: StrictNonNegIntWire
    committed_wal_lsn: str = ""


class TriageReanalysisDiffSummaryWire(SupplyWireResponseModel):
    reanalysis_run_id: str = ""
    status: str = ""
    total_candidates_count: StrictNonNegIntWire = 0
    changed_family_count: StrictNonNegIntWire = 0
    unchanged_count: StrictNonNegIntWire = 0


class TriageReanalysisCandidateDiffWire(SupplyWireResponseModel):
    candidate_id: str = ""
    artifact_id: str = ""
    prior_family_code: str | None = None
    proposed_family_code: str = ""
    proposed_variant_partition_key: str = "ROOT"
    proposed_confidence_bps: StrictNonNegIntWire = 0
    diff_status: str = ""


class TriageReanalysisDiffResponse(SupplyWireResponseModel):
    summary: TriageReanalysisDiffSummaryWire
    candidate_diffs: list[TriageReanalysisCandidateDiffWire] = Field(default_factory=list)


class CommitTriageReanalysisRequest(SupplyWireModel):
    accepted_candidate_ids: list[UUID] = Field(default_factory=list)
    rejected_candidate_ids: list[UUID] = Field(default_factory=list)
    steward_note: Wall1TechnicalTextWire = "Steward committed corpus triage reanalysis candidates."


class CommitTriageReanalysisResponse(SupplyWireResponseModel):
    reanalysis_run_id: str
    committed_count: StrictNonNegIntWire
    rejected_count: StrictNonNegIntWire
    outcome: StewardTriageResolutionOutcomeWire | None = None
    committed_wal_lsn: str = ""


class SixDomainAuthorityVectorWire(SupplyWireResponseModel):
    t_grammar: str = "NONE"
    t_physics: str = "NONE"
    t_statutory: str = "NONE"
    t_accessories: str = "NONE"
    t_marketing: str = "NONE"
    t_enclosure: str = "NONE"


class GenerativeSlotDensityScoreWire(SupplyWireResponseModel):
    has_ordering_box: StrictBoolWire = False
    slot_count: StrictNonNegIntWire = 0
    total_option_token_chars: StrictNonNegIntWire = 0
    cad_formula_count: StrictNonNegIntWire = 0
    spec_table_count: StrictNonNegIntWire = 0
    score_points: StrictNonNegIntWire = 0


class ProposedArtifactSliceWire(SupplyWireResponseModel):
    target_family_code: str
    variant_partition_key: str = "ROOT"
    slice_role: str
    slice_topology: str
    unit_indices: list[StrictPosIntWire] = Field(default_factory=list)
    unit_start: StrictNonNegIntWire = 0
    unit_end: StrictNonNegIntWire = 0
    family_selector_hint: str | None = None
    market_scope_tags: list[str] = Field(default_factory=lambda: ["GLOBAL_ALL"])
    authority_vector: SixDomainAuthorityVectorWire = Field(
        default_factory=SixDomainAuthorityVectorWire
    )
    density_score: GenerativeSlotDensityScoreWire = Field(
        default_factory=GenerativeSlotDensityScoreWire
    )
    cited_block_lexoranks: list[str] = Field(default_factory=list)
    supersedes_artifact_id: str | None = None
    rationale_summary: str = ""
    suggested_variant_partition_key: str | None = None
    cousin_taxonomy_edge_hint: dict[str, str] | None = None


class StewardTriageAskReproposeRequest(SupplyWireModel):
    job_id: UUID
    steward_instruction: Wall1TechnicalTextWire = Field(min_length=3, max_length=1200)


class StewardTriageAskReproposeResponse(SupplyWireResponseModel):
    advisory_event_id: str
    job_id: str
    artifact_id: str
    triage_tier: str
    model_slot_used: str
    model_deployment_name: str | None = None
    answer_summary: str
    triage_rationale_summary: str
    evidence_band: str
    is_multi_family_compendium_split: StrictBoolWire = False
    has_lexical_typo_correction: StrictBoolWire = False
    has_authority_conflict_with_existing: StrictBoolWire = False
    proposed_slices: list[ProposedArtifactSliceWire] = Field(default_factory=list)
    zero_auto_write_attested: StrictBoolWire = True
    w3c_trace_id: str = ""
    prompt_tokens: StrictNonNegIntWire = 0
    completion_tokens: StrictNonNegIntWire = 0
    committed_wal_lsn: str = ""


# ---------------------------------------------------------------------------
# 6. Cohort & Discovery Contracts (`catalog_cohort_discovery_router.py` — 10 ops)
# ---------------------------------------------------------------------------


class CohortBarrierStatusWire(SupplyWireResponseModel):
    tenant_id: str = ""
    batch_id: str | None = None
    cohort_etag: str = ""
    is_ready_to_ratify: StrictBoolWire = False
    in_flight_count: StrictNonNegIntWire = 0
    awaiting_triage_count: StrictNonNegIntWire = 0
    unexcluded_error_count: StrictNonNegIntWire = 0
    staged_ready_count: StrictNonNegIntWire = 0
    ratified_outbox_emitted_count: StrictNonNegIntWire = 0


class CohortBarrierStatusResponse(SupplyWireResponseModel):
    tenant_id: str = ""
    batch_id: str | None = None
    cohort_etag: str = ""
    is_ready_to_ratify: StrictBoolWire = False
    in_flight_count: StrictNonNegIntWire = 0
    awaiting_triage_count: StrictNonNegIntWire = 0
    unexcluded_error_count: StrictNonNegIntWire = 0
    staged_ready_count: StrictNonNegIntWire = 0


class RatifyCohortBarrierRequest(SupplyWireModel):
    expected_cohort_etag: str | None = None
    steward_note: Wall1TechnicalTextWire = ""


class CohortRatificationOutcomeWire(SupplyWireResponseModel):
    ratified: StrictBoolWire = True
    cohort_etag: str = ""
    emitted_outbox_events_count: StrictNonNegIntWire = 0
    ratified_slice_count: StrictNonNegIntWire = 0
    worm_event_id: str | None = None


class RatifyCohortBarrierResponse(SupplyWireResponseModel):
    outcome: CohortRatificationOutcomeWire
    barrier_status: CohortBarrierStatusWire | None = None
    committed_wal_lsn: str = ""


class ExcludeRejectedJobRequest(SupplyWireModel):
    reason_code: str = "CORRUPT_UNRECOVERABLE_SOURCE"


class JobExclusionOutcomeWire(SupplyWireResponseModel):
    job_id: str = ""
    excluded: StrictBoolWire = True
    reason_code: str = ""
    worm_event_id: str | None = None


class ExcludeRejectedJobResponse(SupplyWireResponseModel):
    exclusion: JobExclusionOutcomeWire
    barrier_status: CohortBarrierStatusWire | None = None
    committed_wal_lsn: str = ""


class SupplyOutboxEventWire(SupplyWireResponseModel):
    outbox_seq: StrictNonNegIntWire = 0
    event_id: str = ""
    event_type: str = ""
    slice_id: str | None = None
    family_code: str = ""
    delivery_status: str = ""
    created_at_utc: str = ""


class SupplyOutboxSummaryResponse(SupplyWireResponseModel):
    pending_count: StrictNonNegIntWire = 0
    delivered_count: StrictNonNegIntWire = 0
    total_count: StrictNonNegIntWire = 0
    events: list[SupplyOutboxEventWire] = Field(default_factory=list)


class ExternalDiscoveryConnectorWire(SupplyWireResponseModel):
    connector_id: str = ""
    tenant_id: str = ""
    connector_kind: str = ""
    connector_display_name: str = ""
    remote_scope_locator: str = ""
    default_artifact_class: str = ""
    is_enabled: StrictBoolWire = True
    last_polled_at_utc: str | None = None
    last_delta_cursor: str | None = None


class DiscoveredExternalCandidateWire(SupplyWireResponseModel):
    candidate_id: str = ""
    connector_id: str = ""
    tenant_id: str = ""
    remote_item_id: str = ""
    remote_version_fingerprint: str = ""
    relative_folder_path: str = ""
    original_filename: str = ""
    declared_byte_size: StrictNonNegIntWire = 0
    stability_state: str = ""
    admitted_job_id: str | None = None
    remote_last_modified_utc: str = ""


class DiscoveryPollReportWire(SupplyWireResponseModel):
    connectors_polled_count: StrictNonNegIntWire = 0
    observed_count: StrictNonNegIntWire = 0
    discovered_count: StrictNonNegIntWire = 0
    ready_count: StrictNonNegIntWire = 0
    flagged_draft_count: StrictNonNegIntWire = 0
    cooling_down_count: StrictNonNegIntWire = 0
    ignored_os_noise_count: StrictNonNegIntWire = 0
    errors: list[str] = Field(default_factory=list)


class DiscoveryAdmissionSummaryWire(SupplyWireResponseModel):
    batch_id: str = ""
    admitted_count: StrictNonNegIntWire = 0
    admitted_job_ids: list[str] = Field(default_factory=list)
    admitted_candidate_ids: list[str] = Field(default_factory=list)


class DiscoveryTrayResponse(SupplyWireResponseModel):
    tenant_id: str = ""
    default_drop_zone_locator: str = ""
    candidates: list[DiscoveredExternalCandidateWire] = Field(default_factory=list)
    connectors: list[ExternalDiscoveryConnectorWire] = Field(default_factory=list)
    summary: dict[str, StrictNonNegIntWire] = Field(default_factory=dict)
    filtered_count: StrictNonNegIntWire = 0
    limit: StrictPosIntWire = 200
    offset: StrictNonNegIntWire = 0
    has_more: StrictBoolWire = False


class UpsertDiscoveryConnectorRequest(SupplyWireModel):
    connector_kind: str
    connector_display_name: str
    remote_scope_locator: str
    default_artifact_class: str = "PDF_BROCHURE_C1"
    is_enabled: StrictBoolWire = True


class UpsertDiscoveryConnectorResponse(SupplyWireResponseModel):
    connector: ExternalDiscoveryConnectorWire
    committed_wal_lsn: str = ""


class PollDiscoveryConnectorsRequest(SupplyWireModel):
    connector_id: UUID | None = None
    include_resolved: StrictBoolWire = False


class PollDiscoveryConnectorsResponse(SupplyWireResponseModel):
    tenant_id: str = ""
    default_drop_zone_locator: str = ""
    report: DiscoveryPollReportWire | None = None
    discovered_count: StrictNonNegIntWire = 0
    connectors: list[ExternalDiscoveryConnectorWire] = Field(default_factory=list)
    candidates: list[DiscoveredExternalCandidateWire] = Field(default_factory=list)
    summary: dict[str, StrictNonNegIntWire] = Field(default_factory=dict)
    committed_wal_lsn: str = ""


class AdmitDiscoveredCandidatesRequest(SupplyWireModel):
    candidate_ids: list[UUID]
    allow_draft_override: StrictBoolWire = False


class AdmitDiscoveredCandidatesResponse(SupplyWireResponseModel):
    admitted: list[DiscoveredExternalCandidateWire] = Field(default_factory=list)
    admission: DiscoveryAdmissionSummaryWire | None = None
    committed_wal_lsn: str = ""


class DismissDiscoveredCandidateRequest(SupplyWireModel):
    candidate_id: UUID
    dismiss_reason: Wall1TechnicalTextWire = "NOT_ENGINEERING_CATALOG_MATERIAL"


class DismissDiscoveredCandidateResponse(SupplyWireResponseModel):
    candidate: DiscoveredExternalCandidateWire
    committed_wal_lsn: str = ""


# ---------------------------------------------------------------------------
# 7. Proposal Template Contracts (`catalog_template_router.py` — 7 ops)
# ---------------------------------------------------------------------------


class CorporateTemplateAssetWire(SupplyWireResponseModel):
    template_asset_id: str = ""
    tenant_id: str = ""
    template_slot_role: str = ""
    market_profile_scope: str = "ALL_MARKETS"
    original_filename: str = ""
    asset_sha256: str = ""
    byte_size: StrictNonNegIntWire = 0
    tier_kind: str = ""
    detected_anchor_slots: list[str] = Field(default_factory=list)
    coalesced_placeholders: list[str] = Field(default_factory=list)
    worm_blob_uri: str = ""
    created_at_utc: str = ""


class TemplatePackBindingWire(SupplyWireResponseModel):
    tenant_id: str = ""
    market_profile_scope: str = "ALL_MARKETS"
    pack_sha256: str = ""
    bound_slots: dict[str, str] = Field(default_factory=dict)
    updated_at_utc: str = ""


class WeasyPrintProbeWire(SupplyWireResponseModel):
    native_available: StrictBoolWire = False
    detail: str = ""


class StationeryStudioOverviewResponse(SupplyWireResponseModel):
    binding: TemplatePackBindingWire = Field(default_factory=TemplatePackBindingWire)
    active_pack: TemplatePackBindingWire | None = None
    assets: list[CorporateTemplateAssetWire] = Field(default_factory=list)
    uploaded_assets: list[CorporateTemplateAssetWire] = Field(default_factory=list)
    parked_slots: list[str] = Field(default_factory=list)
    weasyprint_available: StrictBoolWire = False
    weasyprint_probe: WeasyPrintProbeWire | None = None
    can_manage_templates: StrictBoolWire = False


class UploadTemplateAssetResponse(SupplyWireResponseModel):
    asset: CorporateTemplateAssetWire
    binding: TemplatePackBindingWire | None = None
    active_pack: TemplatePackBindingWire | None = None
    coalesced_split_runs_count: StrictNonNegIntWire = 0
    ocr_spend_rupees: StrictNonNegIntWire = 0
    committed_wal_lsn: str = ""


class BindActiveTemplateSlotRequest(SupplyWireModel):
    template_slot_role: str
    template_asset_id: UUID | None = None
    market_profile_scope: str = "ALL_MARKETS"
    expected_pack_sha256: str | None = None


class BindActiveTemplateSlotResponse(SupplyWireResponseModel):
    binding: TemplatePackBindingWire
    active_pack: TemplatePackBindingWire | None = None
    committed_wal_lsn: str = ""


class RenderStationeryPreviewRequest(SupplyWireModel):
    market_profile_scope: str = "ALL_MARKETS"
    tag_count: StrictPosIntWire = Field(default=6, ge=1, le=50)
    max_pdf_pages: StrictPosIntWire = Field(default=12, ge=1, le=40)


class RenderStationeryPreviewResponse(SupplyWireResponseModel):
    preview_id: str
    total_pages: StrictNonNegIntWire
    page_count: StrictNonNegIntWire = 0
    etag: str = ""
    zero_truncation_verified: StrictBoolWire = True
    active_docx_tier: str = ""
    page_image_urls: list[str] = Field(default_factory=list)
    download_urls: dict[str, str] = Field(default_factory=dict)
    committed_wal_lsn: str = ""


# ---------------------------------------------------------------------------
# 8. Compiler, Safety, Release & PAVA (`catalog_compiler_router.py` — 39 ops)
# ---------------------------------------------------------------------------


class CatalogStudioStageReadinessWire(SupplyWireResponseModel):
    vertical_pack_bound: StrictBoolWire = False
    active_pack_ref: str | None = None
    all_packs_ratified: StrictBoolWire = False
    stationery_c8_passed: StrictBoolWire = True
    stationery_verified_anchors: StrictNonNegIntWire = 6
    stationery_required_anchors: StrictNonNegIntWire = 6
    statutory_cert_count: StrictNonNegIntWire = 0
    expired_or_revoked_cert_count: StrictNonNegIntWire = 0
    expiring_soon_cert_count: StrictNonNegIntWire = 0
    safety_red_queue_count: StrictNonNegIntWire = 0
    steward_amber_queue_count: StrictNonNegIntWire = 0
    pending_pack_proposal_count: StrictNonNegIntWire = 0
    pending_normative_draft_count: StrictNonNegIntWire = 0
    unpinned_hydrotest_count: StrictNonNegIntWire = 0
    open_safety_conflict_count: StrictNonNegIntWire = 0
    unsigned_safety_envelope_count: StrictNonNegIntWire = 0
    open_diagnostic_count: StrictNonNegIntWire = 0
    open_brochure_gap_count: StrictNonNegIntWire = 0
    material_pick_order_preview: list[str] = Field(default_factory=list)


class CadGeometryCapabilitiesWire(SupplyWireResponseModel):
    has_affine_span: StrictBoolWire = False
    has_pad_tiler: StrictBoolWire = False
    has_chamber_split: StrictBoolWire = False
    has_coupled_stackup: StrictBoolWire = False


class RollingBuildWorkspaceSummaryWire(SupplyWireResponseModel):
    tenant_id: str = ""
    build_id: str = ""
    build_state: str = ""
    compiled_family_count: StrictNonNegIntWire = 0
    gate_g2_verified_count: StrictNonNegIntWire = 0
    oem_tuple_row_count: StrictNonNegIntWire = 0
    open_red_conflict_count: StrictNonNegIntWire = 0
    open_amber_conflict_count: StrictNonNegIntWire = 0
    updated_at_utc: str = ""
    stage_readiness: CatalogStudioStageReadinessWire = Field(
        default_factory=CatalogStudioStageReadinessWire
    )


class CompilerDrainRunReportWire(SupplyWireResponseModel):
    build_id: str = ""
    consumer_group: str = ""
    outbox_events_claimed: StrictNonNegIntWire = 0
    outbox_events_applied: StrictNonNegIntWire = 0
    outbox_events_skipped_idempotent: StrictNonNegIntWire = 0
    bootstrap_seeded_slices: StrictNonNegIntWire = 0
    dirty_families_lowered: StrictNonNegIntWire = 0
    compiled_family_count: StrictNonNegIntWire = 0
    gate_g2_verified_count: StrictNonNegIntWire = 0
    oem_tuple_row_count: StrictNonNegIntWire = 0
    open_red_conflict_count: StrictNonNegIntWire = 0


class CompiledFamilyExplorerCardWire(SupplyWireResponseModel):
    family_code: str = ""
    variant_partition_key: str = "ROOT"
    display_title: str = ""
    printed_prefix_token: str = ""
    morphology_archetype: str = ""
    authority_tier: str = ""
    slot_count: StrictNonNegIntWire = 0
    oem_tuple_count: StrictNonNegIntWire = 0
    gate_g2_passed: StrictBoolWire = True
    proposer_entra_oid: str | None = None


class MorphologySlotOptionWire(SupplyWireResponseModel):
    token: str = ""
    display_label: str = ""
    is_default: StrictBoolWire = False


class MorphologySlotSpecWire(SupplyWireResponseModel):
    slot_id: str = ""
    display_label: str = ""
    delimiter_before: str = ""
    is_optional: StrictBoolWire = False
    options: list[MorphologySlotOptionWire] = Field(default_factory=list)


class OemOperatingTupleWire(SupplyWireResponseModel):
    tuple_id: str = ""
    model_prefix: str = ""
    max_pressure_bar_g: str = "0"
    min_temp_c: str = "0"
    max_temp_c: str = "0"
    min_sg: str | None = None
    hazardous_area_approved: StrictBoolWire = False
    rejection_reason: str | None = None


class CompiledFamilyExplorerDetailWire(SupplyWireResponseModel):
    build_id: str = ""
    family_code: str = ""
    variant_partition_key: str = "ROOT"
    display_title: str = ""
    printed_prefix_token: str = ""
    morphology_archetype: str = ""
    authority_tier: str = ""
    slots: list[MorphologySlotSpecWire] = Field(default_factory=list)
    oem_tuples: list[OemOperatingTupleWire] = Field(default_factory=list)
    gate_g2_passed: StrictBoolWire = True
    cited_pages: list[str] = Field(default_factory=list)
    proposer_entra_oid: str | None = None
    cad_geometry_capabilities: CadGeometryCapabilitiesWire | None = None


class CompilerConflictTicketWire(SupplyWireResponseModel):
    ticket_id: str = ""
    build_id: str = ""
    family_code: str = ""
    variant_partition_key: str = "ROOT"
    authority_domain: str = ""
    field_key: str = ""
    conflict_code: str = ""
    severity: str = ""
    status: str = ""
    resolution_note: str | None = None


class CompilerWorkspaceOverviewResponse(SupplyWireResponseModel):
    workspace: RollingBuildWorkspaceSummaryWire
    stage_readiness: CatalogStudioStageReadinessWire = Field(
        default_factory=CatalogStudioStageReadinessWire
    )


class TriggerCompilerRunRequest(SupplyWireModel):
    bootstrap_if_empty: StrictBoolWire = True
    force_reextract_active_slices: StrictBoolWire = False
    max_outbox_events: StrictPosIntWire = Field(default=500, ge=1, le=1000)


class TriggerCompilerRunResponse(SupplyWireResponseModel):
    report: CompilerDrainRunReportWire
    workspace: RollingBuildWorkspaceSummaryWire
    committed_wal_lsn: str = ""


class CompiledFamiliesListResponse(SupplyWireResponseModel):
    workspace: RollingBuildWorkspaceSummaryWire
    families: list[CompiledFamilyExplorerCardWire] = Field(default_factory=list)
    stage_readiness: CatalogStudioStageReadinessWire = Field(
        default_factory=CatalogStudioStageReadinessWire
    )


class CompiledFamilyDetailResponse(SupplyWireResponseModel):
    detail: CompiledFamilyExplorerDetailWire = Field(
        default_factory=CompiledFamilyExplorerDetailWire
    )
    family_code: str = ""


class EvaluateFamilyOemDutyPointRequest(SupplyWireModel):
    pressure_bar_g: ExactDecimalWire = Decimal("0")
    temp_c: ExactDecimalWire = Decimal("25")
    sg: ExactDecimalWire | None = None
    hazardous_area_required: StrictBoolWire = False


class EvaluateFamilyOemDutyPointResponse(SupplyWireResponseModel):
    admissible_matches: list[OemOperatingTupleWire] = Field(default_factory=list)
    rejected_candidates: list[OemOperatingTupleWire] = Field(default_factory=list)
    family_code: str = ""
    committed_wal_lsn: str = ""


class DecodeOrEncodeFamilyModelCodeRequest(SupplyWireModel):
    model_code: str | None = Field(default=None, max_length=256)
    assignment: dict[str, str] | None = None
    expected_model_code: str | None = Field(default=None, max_length=256)


class DecodeOrEncodeFamilyModelCodeResponse(SupplyWireResponseModel):
    valid: StrictBoolWire
    family_code: str
    encoded_model_code: str = ""
    parsed_assignment: dict[str, str] = Field(default_factory=dict)
    matched_expected: StrictBoolWire = True
    committed_wal_lsn: str = ""


class CompilerConflictsListResponse(SupplyWireResponseModel):
    conflicts: list[CompilerConflictTicketWire] = Field(default_factory=list)


class HydrotestDivisorPinWire(SupplyWireResponseModel):
    family_code: str = ""
    scope_tuple_key: str = "ALL_SCOPES"
    variant_partition_key: str = "ROOT"
    test_to_mawp_divisor: str = "1.5"
    override_p_max_bar_g: str | None = None
    rationale: str = ""
    pinned_by_oid: str = ""


class StatutoryCertificateWire(SupplyWireResponseModel):
    cert_id: str = ""
    cert_number: str = ""
    jurisdiction_code: str = ""
    issuing_notified_body: str = ""
    covered_families: list[str] = Field(default_factory=list)
    valid_from_date: str = ""
    valid_until_date: str | None = None
    lifecycle_status: str = "ACTIVE"
    scope_summary: str = ""
    worm_governance_event_id: str | None = None


class NormativePackStatusWire(SupplyWireResponseModel):
    pack_code: str = ""
    pack_version: str = ""
    ratified: StrictBoolWire = False
    ratified_at_utc: str | None = None


class ChemicalSpeciesRefWire(SupplyWireResponseModel):
    species_id: str = ""
    canonical_name: str = ""
    cas_registry_number: str = ""
    regime_flags: list[str] = Field(default_factory=list)


class SafetyStudioOverviewWire(SupplyWireResponseModel):
    tenant_id: str = ""
    lowered_family_partitions: StrictNonNegIntWire = 0
    unpinned_hydrotest_count: StrictNonNegIntWire = 0
    open_safety_conflict_count: StrictNonNegIntWire = 0
    ratified_packs: list[NormativePackStatusWire] = Field(default_factory=list)
    hydrotest_pins: list[HydrotestDivisorPinWire] = Field(default_factory=list)
    certificates: list[StatutoryCertificateWire] = Field(default_factory=list)
    conflicts: list[CompilerConflictTicketWire] = Field(default_factory=list)
    available_species: list[ChemicalSpeciesRefWire] = Field(default_factory=list)


class SafetyStudioOverviewResponse(SupplyWireResponseModel):
    overview: SafetyStudioOverviewWire = Field(default_factory=SafetyStudioOverviewWire)


class RatifyStratumBetaPacksRequest(SupplyWireModel):
    pack_codes: list[str] | None = None
    rationale: Wall1TechnicalTextWire = (
        "Steward ratified Stratum-B normative safety & formula packs."
    )


class RatifyStratumBetaPacksResponse(SupplyWireResponseModel):
    ratified: list[NormativePackStatusWire] = Field(default_factory=list)
    overview: SafetyStudioOverviewWire = Field(default_factory=SafetyStudioOverviewWire)
    committed_wal_lsn: str = ""


class PinHydrotestDivisorRequest(SupplyWireModel):
    family_code: str
    scope_tuple_key: str | None = None
    variant_partition_key: str | None = None
    test_to_mawp_divisor: ExactDecimalWire = Decimal("1.5")
    override_p_max_bar_g: ExactDecimalWire | None = None
    premise_bbox_sha256: str | None = None
    rationale: Wall1TechnicalTextWire = (
        "Safety Approver ratified physical hydrotest MAWP divisor."
    )


class PinHydrotestDivisorResponse(SupplyWireResponseModel):
    pin: HydrotestDivisorPinWire | None = None
    overview: SafetyStudioOverviewWire = Field(default_factory=SafetyStudioOverviewWire)
    committed_wal_lsn: str = ""


class ResolveSafetyConflictRequest(SupplyWireModel):
    ticket_id: str
    chosen_t_max_c: ExactDecimalWire | None = None
    rationale: Wall1TechnicalTextWire = (
        "Safety Approver resolved physics conflict conservatively."
    )


class ResolveSafetyConflictResponse(SupplyWireResponseModel):
    resolved_ticket: CompilerConflictTicketWire | None = None
    overview: SafetyStudioOverviewWire = Field(default_factory=SafetyStudioOverviewWire)
    committed_wal_lsn: str = ""


class UpsertStatutoryCertificateRequest(SupplyWireModel):
    cert_number: str
    jurisdiction_code: str = "IN_PESO_CEX"
    issuing_notified_body: str = "PESO_NAGPUR"
    covered_families: list[str] = Field(default_factory=list)
    valid_from_date: str
    valid_until_date: str | None = None
    lifecycle_status: str = "ACTIVE"
    scope_summary: Wall1TechnicalTextWire = ""


class UpsertStatutoryCertificateResponse(SupplyWireResponseModel):
    certificate: StatutoryCertificateWire | None = None
    overview: SafetyStudioOverviewWire = Field(default_factory=SafetyStudioOverviewWire)
    committed_wal_lsn: str = ""


class EvaluateSafetyWhatIfRequest(SupplyWireModel):
    mode: str = "PT_ENVELOPE"
    family_code: str | None = None
    scope_tuple_key: str | None = None
    variant_partition_key: str | None = None
    operating_pressure_bar_g: ExactDecimalWire | None = None
    operating_temp_c: ExactDecimalWire | None = None
    concentration_pct: ExactDecimalWire | None = None
    liner_thickness_mm: ExactDecimalWire | None = None
    halide_ppm: ExactDecimalWire | None = None
    h2s_partial_kpa: ExactDecimalWire | None = None
    operating_sg: ExactDecimalWire | None = None
    override_insertion_od_mm: ExactDecimalWire | None = None
    ambient_temp_c: ExactDecimalWire | None = None
    process_neck_temp_c: ExactDecimalWire | None = None
    species_id: str | None = None
    primary_material_code: str | None = None
    primary_material: str | None = None
    window_shield_code: str | None = None
    liner_material: str | None = None
    nominal_dn: StrictNonNegIntWire | None = None
    buyer_norm_standard: str | None = None
    buyer_rating_code: str | None = None
    instrument_norm_standard: str | None = None
    instrument_rating_code: str | None = None
    connection_kind: str | None = None
    facing_or_thread_form: str | None = None
    option_code: str | None = None
    schedule_code: str | None = None
    requires_statutory_approval: StrictBoolWire | None = None
    jurisdiction_code: str | None = None
    atmosphere_medium: str | None = None
    named_gas_code: str | None = None
    required_epl_zone: str | None = None
    required_ignition_group: str | None = None
    required_temp_class: str | None = None
    service_regime: str | None = None
    has_neck_standoff_extension: StrictBoolWire | None = None
    has_temperature_standoff: StrictBoolWire | None = None


class EvaluateSafetyWhatIfResponse(SupplyWireResponseModel):
    verdict: str = ""
    admissible: StrictBoolWire = True
    reasons: list[str] = Field(default_factory=list)
    committed_wal_lsn: str = ""


class MaterialCostTierWire(SupplyWireResponseModel):
    material_code: str = ""
    display_label: str = ""
    material_track_group: str = ""
    cost_proxy_rank: StrictPosIntWire = 1
    lead_time_tier: str = "MEDIUM"
    material_lexorank: str = "0|hzzzzz:"
    v2_material_multiplier_key: str | None = None


class SlotOptionPreferenceWire(SupplyWireResponseModel):
    family_code: str = ""
    variant_partition_key: str = "ROOT"
    slot_id: str = ""
    option_code_token: str = ""
    cost_proxy_rank: StrictPosIntWire = 1
    lead_time_tier: str = "MEDIUM"
    option_lexorank: str = "0|hzzzzz:"
    sku_cost_code: str | None = None
    adder_formula_hook_id: str | None = None


class PreferencesOverviewWire(SupplyWireResponseModel):
    tenant_id: str = ""
    material_tiers: list[MaterialCostTierWire] = Field(default_factory=list)
    slot_preferences: list[SlotOptionPreferenceWire] = Field(default_factory=list)
    drg_total_unique_states: StrictNonNegIntWire = 0


class PreferencesOverviewResponse(SupplyWireResponseModel):
    overview: PreferencesOverviewWire = Field(default_factory=PreferencesOverviewWire)


class UpdateMaterialCostTierRequest(SupplyWireModel):
    material_code: str
    cost_proxy_rank: StrictPosIntWire
    lead_time_tier: str = "MEDIUM"
    material_lexorank: str = "0|hzzzzz:"
    v2_material_multiplier_key: str | None = None
    rationale: Wall1TechnicalTextWire = "Updated material cost-tier LexoRank."


class UpdateMaterialCostTierResponse(SupplyWireResponseModel):
    material_tier: MaterialCostTierWire | None = None
    overview: PreferencesOverviewWire = Field(default_factory=PreferencesOverviewWire)
    committed_wal_lsn: str = ""


class UpdateSlotOptionPreferenceRequest(SupplyWireModel):
    family_code: str
    variant_partition_key: str = "ROOT"
    slot_id: str
    option_code_token: str
    cost_proxy_rank: StrictPosIntWire
    lead_time_tier: str = "MEDIUM"
    option_lexorank: str = "0|hzzzzz:"
    sku_cost_code: str | None = None
    adder_formula_hook_id: str | None = None
    rationale: Wall1TechnicalTextWire = "Updated slot option LexoRank preference."


class UpdateSlotOptionPreferenceResponse(SupplyWireResponseModel):
    preference: SlotOptionPreferenceWire | None = None
    overview: PreferencesOverviewWire = Field(default_factory=PreferencesOverviewWire)
    committed_wal_lsn: str = ""


class EvaluatePreferencesWhatIfRequest(SupplyWireModel):
    mode: str | None = None
    humility_mode: str | None = None
    quote_mode: str | None = None
    family_code: str | None = None
    raw_fluid_text: Wall1TechnicalTextWire | None = None
    buyer_fluid_text: Wall1TechnicalTextWire | None = None
    stated_conc_pct: ExactDecimalWire | None = None
    concentration_pct: ExactDecimalWire | None = None
    operating_temp_c: ExactDecimalWire | None = None
    operating_sg: ExactDecimalWire | None = None
    primary_buyer_moc: str | None = None
    include_optical_window: StrictBoolWire | None = None
    corrosive_vetoes_standard_metals: StrictBoolWire | None = None
    buyer_requested_polymer_or_lined: StrictBoolWire | None = None
    media_physical_flags: list[str] = Field(default_factory=list)


class EvaluatePreferencesWhatIfResponse(SupplyWireResponseModel):
    chosen_material_code: str | None = None
    verdict: str = ""
    notes: list[str] = Field(default_factory=list)
    committed_wal_lsn: str = ""


class LinkerCheckReceiptWire(SupplyWireResponseModel):
    gate_code: str = ""
    passed: StrictBoolWire = True
    summary: str = ""
    blocking_diagnostics: list[str] = Field(default_factory=list)


class EpochSealReceiptWire(SupplyWireResponseModel):
    epoch_id: str = ""
    epoch_code: str = ""
    build_id: str = ""
    merkle_root_sha256: str = ""
    bundle_sha256: str = ""
    worm_bundle_blob_uri: str = ""
    sealed_at_utc: str = ""
    leaf_digests: dict[str, str] = Field(default_factory=dict)


class EpochReleaseOverviewWire(SupplyWireResponseModel):
    tenant_id: str = ""
    candidate_build_id: str | None = None
    active_epoch_code: str | None = None
    active_merkle_root_sha256: str | None = None
    all_gates_passed: StrictBoolWire = False
    safety_approver_cosigned: StrictBoolWire = False
    quarantined_graphic_families: list[str] = Field(default_factory=list)
    gate_checks: list[LinkerCheckReceiptWire] = Field(default_factory=list)


class EpochReleaseOverviewResponse(SupplyWireResponseModel):
    overview: EpochReleaseOverviewWire = Field(default_factory=EpochReleaseOverviewWire)


class QuarantineGraphicHoldsRequest(SupplyWireModel):
    rationale: Wall1TechnicalTextWire = (
        "Quarantined graphic-only candidate families to manual hold."
    )


class QuarantineGraphicHoldsReceiptWire(SupplyWireResponseModel):
    quarantined_families: list[str] = Field(default_factory=list)
    quarantined_count: StrictNonNegIntWire = 0


class QuarantineGraphicHoldsResponse(SupplyWireResponseModel):
    quarantine_receipt: QuarantineGraphicHoldsReceiptWire | None = None
    overview: EpochReleaseOverviewWire = Field(default_factory=EpochReleaseOverviewWire)
    committed_wal_lsn: str = ""


class ResolveGrammarConflictRequest(SupplyWireModel):
    ticket_id: str
    rationale: Wall1TechnicalTextWire = "Resolved steward grammar conflict ticket."


class GrammarConflictResolutionReceiptWire(SupplyWireResponseModel):
    ticket_id: str = ""
    status: str = "RESOLVED_BY_STEWARD"
    rationale: str = ""


class ResolveGrammarConflictResponse(SupplyWireResponseModel):
    resolved_receipt: GrammarConflictResolutionReceiptWire | None = None
    overview: EpochReleaseOverviewWire = Field(default_factory=EpochReleaseOverviewWire)
    committed_wal_lsn: str = ""


class VerifyCandidateBuildResponse(SupplyWireResponseModel):
    overview: EpochReleaseOverviewWire = Field(default_factory=EpochReleaseOverviewWire)
    committed_wal_lsn: str = ""


class CosignSafetyApproverRequest(SupplyWireModel):
    rationale: Wall1TechnicalTextWire = (
        "Safety Approver co-signed candidate build for Epoch seal."
    )


class SafetyCosignReceiptWire(SupplyWireResponseModel):
    build_id: str = ""
    actor_oid: str = ""
    cosigned_at_utc: str = ""
    rationale: str = ""


class CosignSafetyApproverResponse(SupplyWireResponseModel):
    cosign_receipt: SafetyCosignReceiptWire | None = None
    overview: EpochReleaseOverviewWire = Field(default_factory=EpochReleaseOverviewWire)
    committed_wal_lsn: str = ""


class SealBaselineEpochRequest(SupplyWireModel):
    epoch_code: str | None = None
    rationale: Wall1TechnicalTextWire = (
        "Sealed 5-Leaf Merkle Baseline Epoch E0 after C1..C15 linker pass."
    )


class SealBaselineEpochResponse(SupplyWireResponseModel):
    seal_receipt: EpochSealReceiptWire | None = None
    overview: EpochReleaseOverviewWire = Field(default_factory=EpochReleaseOverviewWire)
    committed_wal_lsn: str = ""


class EvalSplitsSeedReceiptWire(SupplyWireResponseModel):
    dev_case_count: StrictNonNegIntWire = 0
    blind_holdout_case_count: StrictNonNegIntWire = 0
    split_manifest_sha256: str = ""


class SeedEvalSplitsResponse(SupplyWireResponseModel):
    seeded: EvalSplitsSeedReceiptWire | None = None
    overview: EpochReleaseOverviewWire = Field(default_factory=EpochReleaseOverviewWire)
    committed_wal_lsn: str = ""


class DialectCandidateWire(SupplyWireResponseModel):
    dialect_candidate_id: str = ""
    raw_buyer_phrase: str = ""
    proposed_family_code: str = ""
    review_status: str = ""
    support_count: StrictNonNegIntWire = 0


class BrochureGapTicketWire(SupplyWireResponseModel):
    gap_ticket_id: str = ""
    family_code: str = ""
    gap_summary: str = ""
    disposition: str = ""


class PrecedentsInboxOverviewWire(SupplyWireResponseModel):
    tenant_id: str = ""
    dialect_candidates: list[DialectCandidateWire] = Field(default_factory=list)
    brochure_gap_tickets: list[BrochureGapTicketWire] = Field(default_factory=list)
    last_canary_pass: StrictBoolWire | None = None


class PrecedentsInboxOverviewResponse(SupplyWireResponseModel):
    overview: PrecedentsInboxOverviewWire = Field(default_factory=PrecedentsInboxOverviewWire)


class RunPrecedentMinerRequest(SupplyWireModel):
    additional_archive_paths_probe: list[str] = Field(default_factory=list)


class PrecedentMiningRunReceiptWire(SupplyWireResponseModel):
    run_id: str = ""
    mined_cases_count: StrictNonNegIntWire = 0
    new_dialect_candidates_count: StrictNonNegIntWire = 0
    new_gap_tickets_count: StrictNonNegIntWire = 0


class RunPrecedentMinerResponse(SupplyWireResponseModel):
    mining_run: PrecedentMiningRunReceiptWire | None = None
    overview: PrecedentsInboxOverviewWire = Field(default_factory=PrecedentsInboxOverviewWire)
    committed_wal_lsn: str = ""


class ReviewDialectCandidateRequest(SupplyWireModel):
    dialect_candidate_id: str
    decision: str = "APPROVE"
    rationale: Wall1TechnicalTextWire = (
        "Catalog Steward reviewed buyer dialect candidate."
    )


class ReviewDialectCandidateResponse(SupplyWireResponseModel):
    review_receipt: DialectCandidateWire | None = None
    overview: PrecedentsInboxOverviewWire = Field(default_factory=PrecedentsInboxOverviewWire)
    committed_wal_lsn: str = ""


class ResolveBrochureGapRequest(SupplyWireModel):
    gap_ticket_id: str
    disposition: str = "RESOLVED"
    resolution_note: Wall1TechnicalTextWire = "Reviewed brochure gap ticket."


class ResolveBrochureGapResponse(SupplyWireResponseModel):
    gap_receipt: BrochureGapTicketWire | None = None
    overview: PrecedentsInboxOverviewWire = Field(default_factory=PrecedentsInboxOverviewWire)
    committed_wal_lsn: str = ""


class RebasePageFingerprintInputWire(SupplyWireModel):
    page_number: StrictPosIntWire
    page_fingerprint: str

    def __getitem__(self, idx: int) -> object:
        return (self.page_number, self.page_fingerprint)[idx]


class RebasePriorAnchorInputWire(SupplyWireModel):
    anchor_id: str
    page_number: StrictPosIntWire
    anchor_fingerprint: str

    def __getitem__(self, idx: int) -> object:
        return (self.anchor_id, self.page_number, self.anchor_fingerprint)[idx]


class RebaseShiftedAnchorsRequest(SupplyWireModel):
    family_code: str
    prior_pages: list[RebasePageFingerprintInputWire] = Field(default_factory=list)
    updated_pages: list[RebasePageFingerprintInputWire] = Field(default_factory=list)
    prior_anchors: list[RebasePriorAnchorInputWire] = Field(default_factory=list)


class AnchorShiftRebaseReportWire(SupplyWireResponseModel):
    family_code: str = ""
    detected_page_offset: StrictBigIntWire = 0
    auto_rebound_count: StrictNonNegIntWire = 0
    stale_flagged_count: StrictNonNegIntWire = 0


class RebaseShiftedAnchorsResponse(SupplyWireResponseModel):
    rebase_report: AnchorShiftRebaseReportWire
    committed_wal_lsn: str = ""


class RunAirlockedCanaryRequest(SupplyWireModel):
    canary_mode: str = "MODE_B1_SYMBOLIC_ONLY_ZERO_LLM"


class CanaryEvaluationReceiptWire(SupplyWireResponseModel):
    evaluation_id: str = ""
    canary_mode: str = ""
    passed: StrictBoolWire = False
    dev55_exact_match_bps: StrictNonNegIntWire = 0
    holdout_non_regression_verified: StrictBoolWire = False


class RunAirlockedCanaryResponse(SupplyWireResponseModel):
    canary_receipt: CanaryEvaluationReceiptWire | None = None
    overview: PrecedentsInboxOverviewWire = Field(default_factory=PrecedentsInboxOverviewWire)
    committed_wal_lsn: str = ""


class PromoteCanaryEpochRequest(SupplyWireModel):
    epoch_code: str | None = None
    canary_mode: str = "MODE_B1_SYMBOLIC_ONLY_ZERO_LLM"
    rationale: Wall1TechnicalTextWire = (
        "Promoted Canary-Verified Epoch E1 after masked BLIND_HOLDOUT_30 >= 0.00% proof."
    )


class PromoteCanaryEpochResponse(SupplyWireResponseModel):
    canary_receipt: CanaryEvaluationReceiptWire | None = None
    overview: PrecedentsInboxOverviewWire = Field(default_factory=PrecedentsInboxOverviewWire)
    committed_wal_lsn: str = ""


class ToggleFamilyHoldbackRequest(SupplyWireModel):
    family_code: str
    variant_partition_key: str = "ROOT"
    hold_back_to_prior_epoch: StrictBoolWire = True


class FamilyHoldbackReceiptWire(SupplyWireResponseModel):
    family_code: str = ""
    variant_partition_key: str = "ROOT"
    hold_back_to_prior_epoch: StrictBoolWire = True


class ToggleFamilyHoldbackResponse(SupplyWireResponseModel):
    holdback_receipt: FamilyHoldbackReceiptWire
    overview: PrecedentsInboxOverviewWire
    committed_wal_lsn: str = ""


class EmergencySafetyHotfixForkRequest(SupplyWireModel):
    """Purged vertical default (`family_code` is strictly explicit)."""

    family_code: str
    scope_tuple_key: str = "ALL_SCOPES"
    test_to_mawp_divisor: ExactDecimalWire = Decimal("2.0")
    rationale: Wall1TechnicalTextWire = (
        "EMERGENCY_SAFETY_HOTFIX_FORK: Immediate safety-divisor tightening on live epoch."
    )


class EmergencyHotfixForkReceiptWire(SupplyWireResponseModel):
    fork_epoch_code: str = ""
    family_code: str = ""
    scope_tuple_key: str = ""
    test_to_mawp_divisor: str = "2.0"
    merkle_root_sha256: str = ""


class EmergencySafetyHotfixForkResponse(SupplyWireResponseModel):
    hotfix_receipt: EmergencyHotfixForkReceiptWire | None = None
    overview: PrecedentsInboxOverviewWire = Field(default_factory=PrecedentsInboxOverviewWire)
    committed_wal_lsn: str = ""


class CompilerDiagnosticProposalWire(SupplyWireResponseModel):
    proposal_id: str = ""
    build_id: str = ""
    gate_code: str = ""
    severity: str = ""
    diagnostic_code: str = ""
    family_code: str = ""
    headline: str = ""
    evidence_page: StrictPosIntWire | None = None
    proposed_overlay_kind: str = ""
    proposed_patch_op: str = ""
    proposed_payload_json: str = "{}"
    diagnostic_fingerprint: str = ""
    expected_family_epoch: StrictNonNegIntWire = 0
    status: str = "OPEN"
    auto_fix_eligible: StrictBoolWire = False
    human_signoff_required: StrictBoolWire = True
    resolved_overlay_id: str | None = None


class CompilerDiagnosticProposalsResponse(SupplyWireResponseModel):
    proposals: list[CompilerDiagnosticProposalWire] = Field(default_factory=list)
    total_count: StrictNonNegIntWire = 0


class AcceptDiagnosticProposalRequest(SupplyWireModel):
    expected_family_epoch: StrictNonNegIntWire
    rationale: Wall1TechnicalTextWire = (
        "Accepted compiler diagnostic proposal into Steward Rule Studio overlay."
    )
    human_witness_confirmed: StrictBoolWire = False


class AcceptDiagnosticProposalResponse(SupplyWireResponseModel):
    proposal_id: str
    outcome_status: str
    created_overlay_id: str
    committed_wal_lsn: str = ""


class RecallBlastRadiusPreviewResponse(SupplyWireResponseModel):
    build_id: str
    impacted_family_count: StrictNonNegIntWire = 0
    impacted_open_quotes_count: StrictNonNegIntWire = 0
    affected_families: list[str] = Field(default_factory=list)


class SupplyPavaKnotWire(SupplyWireResponseModel):
    raw_confidence_bps: StrictNonNegIntWire = 0
    calibrated_probability_bps: StrictNonNegIntWire = 0
    svg_x: StrictNonNegIntWire = 0
    svg_y: StrictNonNegIntWire = 0


class SupplyPavaCalibrationCardWire(SupplyWireResponseModel):
    calibration_map_id: str = ""
    calibration_stage: str = ""
    sample_count: StrictNonNegIntWire = 0
    ece_before_bps: StrictNonNegIntWire = 0
    ece_after_bps: StrictNonNegIntWire = 0
    knots: list[SupplyPavaKnotWire] = Field(default_factory=list)
    fitted_at_utc: str = ""


class SupplyPavaCalibrationOverviewResponse(SupplyWireResponseModel):
    active_map: SupplyPavaCalibrationCardWire | None = None
    history: list[SupplyPavaCalibrationCardWire] = Field(default_factory=list)


class PavaSamplePairInputWire(SupplyWireModel):
    raw_confidence_bps: StrictNonNegIntWire = Field(ge=0, le=10_000)
    observed_correct: StrictBoolWire


class FitSupplyPavaCalibrationRequest(SupplyWireModel):
    min_sample_count: StrictPosIntWire | None = None
    sample_pairs: list[PavaSamplePairInputWire] = Field(default_factory=list)
    rationale: Wall1TechnicalTextWire = "Fitted isotonic PAVA calibration map."


class FitSupplyPavaCalibrationResponse(SupplyWireResponseModel):
    fitted_map: SupplyPavaCalibrationCardWire
    committed_wal_lsn: str = ""


class SupplyDagNodeWire(SupplyWireResponseModel):
    node_id: str = ""
    column_kind: str = ""
    label: str = ""
    confidence_bps: StrictNonNegIntWire = 0
    source_artifact_id: str | None = None
    source_page_number: StrictPosIntWire | None = None
    bbox_clickable: StrictBoolWire = False
    merkle_leaf_code: str | None = None


class SupplyDagEdgeWire(SupplyWireResponseModel):
    edge_id: str = ""
    source_node_id: str = ""
    target_node_id: str = ""
    gate_or_step_ref: str = ""


class SupplyDagCausalProofWire(SupplyWireResponseModel):
    family_code: str = ""
    route_path: str = ""
    rendered_at_utc_iso: str = ""
    nodes: list[SupplyDagNodeWire] = Field(default_factory=list)
    edges: list[SupplyDagEdgeWire] = Field(default_factory=list)
    svg_attributes_used: list[str] = Field(default_factory=list)
    raw_receipt_json_toggle_enabled: StrictBoolWire = True
    bbox_spotlight_callback_wired: StrictBoolWire = True
    verdict: str = "PASS"


class FamilyCausalProofDagResponse(SupplyWireResponseModel):
    family_code: str
    variant_partition_key: str
    dag: SupplyDagCausalProofWire


# ---------------------------------------------------------------------------
# 9. Guild & Join Lifecycle (`catalog_guild_router.py` — 13 ops)
# ---------------------------------------------------------------------------


class ModelSlotBindingWire(SupplyWireResponseModel):
    slot_code: str = ""
    deployment_name: str = ""
    model_family: str = ""
    pinned_model_version: str = ""
    azure_region: str = ""
    deployment_sku: str = ""
    plane_quota_pool: str = ""
    tpm_quota_limit: StrictNonNegIntWire = 0
    rpm_quota_limit: StrictNonNegIntWire = 0
    is_india_regional: StrictBoolWire = True


class ModelResidencyDetailWire(SupplyWireResponseModel):
    tenant_id: str = ""
    all_supply_slots_india_regional: StrictBoolWire = True
    all_india_regional_standard: StrictBoolWire = True
    binding_count: StrictNonNegIntWire = 0
    supply_batch_binding_count: StrictNonNegIntWire = 0
    demand_live_binding_count: StrictNonNegIntWire = 0
    supply_batch_tpm_total: StrictNonNegIntWire = 0
    demand_live_tpm_total: StrictNonNegIntWire = 0
    slot_bindings: list[ModelSlotBindingWire] = Field(default_factory=list)
    bindings: list[ModelSlotBindingWire] = Field(default_factory=list)


class ModelResidencyOverviewResponse(SupplyWireResponseModel):
    residency: ModelResidencyDetailWire = Field(default_factory=ModelResidencyDetailWire)
    tenant_id: str = ""
    all_supply_slots_india_regional: StrictBoolWire = True
    all_india_regional_standard: StrictBoolWire = True
    binding_count: StrictNonNegIntWire = 0
    supply_batch_binding_count: StrictNonNegIntWire = 0
    demand_live_binding_count: StrictNonNegIntWire = 0
    supply_batch_tpm_total: StrictNonNegIntWire = 0
    demand_live_tpm_total: StrictNonNegIntWire = 0
    slot_bindings: list[ModelSlotBindingWire] = Field(default_factory=list)
    bindings: list[ModelSlotBindingWire] = Field(default_factory=list)


class ModelResidencySelfTestResponse(SupplyWireResponseModel):
    passed: StrictBoolWire = True
    checked_slot_count: StrictNonNegIntWire = 0
    committed_wal_lsn: str = ""


class CrossSliceJoinEdgeWire(SupplyWireResponseModel):
    edge_id: str = ""
    host_family_code: str = ""
    host_variant_partition_key: str = "ROOT"
    target_family_code: str = ""
    target_variant_partition_key: str = "ROOT"
    link_mode: str = ""
    attachment_policy: str = ""
    physics_boundary_kind: str = ""
    link_status: str = ""
    mount_slot_lexorank: str | None = None


class GuildAnchorRefWire(SupplyWireResponseModel):
    anchor_id: str = ""
    unit_index: StrictNonNegIntWire = 0
    bbox_bps: dict[str, StrictNonNegIntWire] = Field(default_factory=dict)


class GuildStepCheckpointViewWire(SupplyWireResponseModel):
    step_code: str = ""
    step_status: str = ""
    cegar_turns_used: StrictNonNegIntWire = 0
    completed_at_utc: str | None = None
    step_summary: dict[str, object] = Field(default_factory=dict)


class GuildStageStepTelemetryWire(SupplyWireResponseModel):
    step_code: str = ""
    status: str = "IDLE"
    completed_slices: StrictNonNegIntWire = 0
    active_slices: StrictNonNegIntWire = 0
    failed_slices: StrictNonNegIntWire = 0
    last_updated_utc: str | None = None


class FamilyGuildTraceSummaryWire(SupplyWireResponseModel):
    family_code: str = ""
    variant_partition_key: str = "ROOT"
    slice_id: str = ""
    engine_provenance: str = ""
    run_status: str = ""
    trace_id: str | None = None
    cegar_turns_total: StrictNonNegIntWire = 0
    steps: list[GuildStepCheckpointViewWire] = Field(default_factory=list)
    anchor_refs: list[GuildAnchorRefWire] = Field(default_factory=list)


class GuildStudioOverviewWire(SupplyWireResponseModel):
    tenant_id: str = ""
    consumer_group: str = ""
    compiled_slice_count: StrictNonNegIntWire = 0
    pending_join_count: StrictNonNegIntWire = 0
    confirmed_join_count: StrictNonNegIntWire = 0
    joins: list[CrossSliceJoinEdgeWire] = Field(default_factory=list)
    cross_slice_joins: list[CrossSliceJoinEdgeWire] = Field(default_factory=list)
    join_dag_c1_c2_passed: StrictBoolWire = True
    join_dag_errors: list[str] = Field(default_factory=list)
    composite_gate_g2_passed: StrictBoolWire = False
    composite_gate_g2_samples: StrictNonNegIntWire = 0
    safety_envelope_approvals: list[dict[str, object]] = Field(default_factory=list)
    active_overlays: list[dict[str, object]] = Field(default_factory=list)
    stage_telemetry: list[GuildStageStepTelemetryWire] = Field(default_factory=list)
    family_traces: list[FamilyGuildTraceSummaryWire] = Field(default_factory=list)


class GuildStudioOverviewResponse(SupplyWireResponseModel):
    overview: GuildStudioOverviewWire = Field(default_factory=GuildStudioOverviewWire)


class SimulateCadPadRequest(SupplyWireModel):
    """Purged vertical defaults (`family_code` & `valve_slot_token` explicit)."""

    family_code: str
    cc_mm: ExactDecimalWire = Decimal("1450")
    valve_slot_token: str
    alarm_setpoints_mm: list[ExactDecimalWire] = Field(default_factory=list)
    nozzle_standout_mm: ExactDecimalWire = Decimal("150")
    tw_immersion_u_mm: ExactDecimalWire = Decimal("350")
    tw_extension_h_mm: ExactDecimalWire = Decimal("75")
    sensor_extension_el_mm: ExactDecimalWire = Decimal("50")


class SimulateCadPadResponse(SupplyWireResponseModel):
    admissible: StrictBoolWire = True
    pad_count: StrictNonNegIntWire = 0
    visible_length_mm: str = "0"
    notes: list[str] = Field(default_factory=list)
    family_code: str = ""
    pad_tiling: dict[str, object] | None = None
    affine_span: dict[str, object] | None = None
    chamber_split: dict[str, object] | None = None
    coupled_tw_stackup: dict[str, object] | None = None
    v2_cost_driver_vector: dict[str, object] | None = None
    c3_c8_errors: list[str] = Field(default_factory=list)
    committed_wal_lsn: str = ""


class ConfirmCrossSliceJoinRequest(SupplyWireModel):
    """Purged vertical defaults."""

    host_family_code: str
    target_family_code: str
    link_mode: str = "G1_INLINE_SUBGRAMMAR_GRAFT"


class ConfirmCrossSliceJoinResponse(SupplyWireResponseModel):
    confirmed_edge: CrossSliceJoinEdgeWire
    overview: GuildStudioOverviewWire
    committed_wal_lsn: str = ""


class CosignFamilySafetyEnvelopeRequest(SupplyWireModel):
    """Purged vertical default."""

    family_code: str
    variant_partition_key: str = "ROOT"


class FamilySafetyEnvelopeApprovalWire(SupplyWireResponseModel):
    family_code: str = ""
    variant_partition_key: str = "ROOT"
    approved_by_oid: str = ""
    approved_at_utc: str = ""


class CosignFamilySafetyEnvelopeResponse(SupplyWireResponseModel):
    approval: FamilySafetyEnvelopeApprovalWire
    overview: GuildStudioOverviewWire
    committed_wal_lsn: str = ""


class PromotePrecedentBackfillEpochRequest(SupplyWireModel):
    epoch_code: str = "EPOCH-E2-GUILD"


class PromotePrecedentBackfillEpochResponse(SupplyWireResponseModel):
    overview: GuildStudioOverviewWire = Field(default_factory=GuildStudioOverviewWire)
    committed_wal_lsn: str = ""


class EvaluateCustomEngineeringSandboxRequest(SupplyWireModel):
    """Purged vertical defaults."""

    family_code: str
    requested_feature: str
    substrate_token: str
    operating_temp_c: ExactDecimalWire = Decimal("60")
    has_ratified_rnd_signoff: StrictBoolWire = False


class EvaluateCustomEngineeringSandboxResponse(SupplyWireResponseModel):
    disposition: str = ""
    admissible: StrictBoolWire = False
    reasons: list[str] = Field(default_factory=list)
    committed_wal_lsn: str = ""


class SignCustomEngineeringRndHoldRequest(SupplyWireModel):
    """Purged vertical default."""

    family_code: str
    rationale: Wall1TechnicalTextWire = "R&D feasibility verified for invited custom execution."


class CustomEngineeringRndSignoffWire(SupplyWireResponseModel):
    signoff_id: str = ""
    family_code: str = ""
    signed_by_oid: str = ""
    rationale: str = ""
    signed_at_utc: str = ""


class SignCustomEngineeringRndHoldResponse(SupplyWireResponseModel):
    signoff: CustomEngineeringRndSignoffWire
    committed_wal_lsn: str = ""


class EnqueueFamilyGuildReanalysisRequest(SupplyWireModel):
    family_code: str
    slice_id: UUID
    expected_family_epoch: StrictPosIntWire = 1
    variant_partition_key: str = "ROOT"
    rationale: Wall1TechnicalTextWire = "Enqueued single-family Guild reanalysis."
    force_full_slice_reextract: StrictBoolWire = True


class FamilyGuildReanalysisReceiptWire(SupplyWireResponseModel):
    reanalysis_job_id: str = ""
    reanalysis_run_id: str = ""
    tenant_id: str = ""
    outbox_seq: StrictNonNegIntWire = 0
    family_code: str = ""
    slice_id: str = ""
    variant_partition_key: str = "ROOT"
    previous_family_epoch: StrictNonNegIntWire = 0
    new_family_epoch: StrictPosIntWire = 2
    extraction_gen: StrictPosIntWire = 1
    job_kind: str = ""
    quota_pool: str = "BATCH_25"
    arm_wakeup_dispatched: StrictBoolWire = False
    committed_wal_lsn: str = ""
    ocr_reused_zero_cost: StrictBoolWire = True
    enqueued_by_oid: str = ""
    queued_at_utc: str = ""
    status: str = "QUEUED"


class EnqueueFamilyGuildReanalysisResponse(SupplyWireResponseModel):
    receipt: FamilyGuildReanalysisReceiptWire
    committed_wal_lsn: str = ""


class DryRunCrossSliceJoinRequest(SupplyWireModel):
    host_family_code: str
    target_family_code: str
    link_mode: str = "G1_INLINE_SUBGRAMMAR_GRAFT"
    attachment_policy: str = "MAY_JOIN"
    physics_boundary_kind: str = "DIRECT_SHARED_WETTED_PROCESS"
    host_variant_partition_key: str = "ROOT"
    target_variant_partition_key: str = "ROOT"
    mount_slot_lexorank: str | None = None
    join_slot_id: str | None = None


class CrossSliceJoinDryRunResultWire(SupplyWireResponseModel):
    admissible: StrictBoolWire = True
    host_family_code: str = ""
    target_family_code: str = ""
    link_mode: str = ""
    requires_dual_key_z1: StrictBoolWire = False
    diagnostics: list[str] = Field(default_factory=list)


class DryRunCrossSliceJoinResponse(SupplyWireResponseModel):
    result: CrossSliceJoinDryRunResultWire
    committed_wal_lsn: str = ""


class ProposeCrossSliceJoinRequest(SupplyWireModel):
    host_family_code: str
    target_family_code: str
    link_mode: str = "G1_INLINE_SUBGRAMMAR_GRAFT"
    attachment_policy: str = "MAY_JOIN"
    physics_boundary_kind: str = "DIRECT_SHARED_WETTED_PROCESS"
    host_anchor_id: UUID
    target_anchor_id: UUID
    host_premise_bbox_sha256: str
    target_premise_bbox_sha256: str
    proposed_by_slice_id: UUID | None = None
    host_variant_partition_key: str = "ROOT"
    target_variant_partition_key: str = "ROOT"
    mount_slot_lexorank: str | None = None
    join_slot_id: str | None = None
    rationale: Wall1TechnicalTextWire = "Proposed cross-slice join edge."


class ProposeCrossSliceJoinResponse(SupplyWireResponseModel):
    edge: CrossSliceJoinEdgeWire
    committed_wal_lsn: str = ""


class RevokeCrossSliceJoinRequest(SupplyWireModel):
    expected_current_status: str = "CONFIRMED_ACTIVE"
    reason_code: str = "SAFETY_SUPERSEDED"
    rationale: Wall1TechnicalTextWire = "Dual-key safety revocation of cross-slice join edge."
    proposer_authority_role: str = "CATALOG_STEWARD_PROPOSER"


class CrossSliceJoinRevocationReceiptWire(SupplyWireResponseModel):
    edge_id: str = ""
    previous_status: str = ""
    new_status: str = "REVOKED_SUPERSEDED"
    revocation_worm_event_id: str = ""
    revoked_at_utc: str = ""


class RevokeCrossSliceJoinResponse(SupplyWireResponseModel):
    receipt: CrossSliceJoinRevocationReceiptWire
    committed_wal_lsn: str = ""


# ---------------------------------------------------------------------------
# 10. Studio & Reference Desk (`catalog_studio_router.py` — 17 ops)
# ---------------------------------------------------------------------------


class ReferencePackEnvelopeWire(SupplyWireResponseModel):
    tenant_id: str = ""
    active_epoch_seq: StrictNonNegIntWire = 0
    merkle_root_sha256: str = ""
    weak_etag: str = ""
    contains_commercial_rates: StrictBoolWire = False
    contains_holdout_eval_cases: StrictBoolWire = False
    payload_gzip_bytes_len: StrictNonNegIntWire = 0


class ReferencePackFamilySummaryWire(SupplyWireResponseModel):
    family_id: str = ""
    display_title: str = ""
    authority_tier: str = ""
    morphology_archetype: str = ""
    cited_pages: list[str] = Field(default_factory=list)


class PartnerProfileWire(SupplyWireResponseModel):
    partner_profile_id: str = ""
    profile_scope_kind: str = ""
    canonical_partner_code: str = ""
    partner_display_name: str = ""
    surface_match_aliases: list[str] = Field(default_factory=list)
    preference_overrides: dict[str, str] = Field(default_factory=dict)


class LegacyTransducerWire(SupplyWireResponseModel):
    mapping_granularity: str = ""
    legacy_family_prefix: str = ""
    lifecycle_state: str = ""
    target_modern_family_code: str | None = None
    interchangeability_class: str = ""
    legacy_slot_id: str | None = None
    legacy_token_code: str | None = None
    fitment_delta_warning_note: str = ""


class ConsumableSpareKitWire(SupplyWireResponseModel):
    host_family_code: str = ""
    spare_kit_category: str = ""
    kit_code_template: str = ""
    kit_description_template: str = ""
    sizing_parameters_required: list[str] = Field(default_factory=list)


class StewardOverlayRecordWire(SupplyWireResponseModel):
    overlay_id: str = ""
    authoring_receipt_id: str | None = None
    family_code: str = ""
    variant_partition_key: str = "ROOT"
    authority_domain: str = ""
    overlay_domain: str = ""
    lifecycle_state: str = ""
    routed_governance_lane: str = ""
    proposer_entra_oid: str = ""
    rationale: str = ""


class ReferencePackPayloadWire(SupplyWireResponseModel):
    epoch_code: str = ""
    merkle_root_sha256: str = ""
    active_families: list[ReferencePackFamilySummaryWire] = Field(default_factory=list)
    partner_profiles: list[PartnerProfileWire] = Field(default_factory=list)
    legacy_transducers: list[LegacyTransducerWire] = Field(default_factory=list)
    consumable_spare_kits: list[ConsumableSpareKitWire] = Field(default_factory=list)
    active_steward_overlays: list[StewardOverlayRecordWire] = Field(default_factory=list)


class ActiveReferencePackResponse(SupplyWireResponseModel):
    envelope: ReferencePackEnvelopeWire
    pack: ReferencePackPayloadWire | None = None


class SolveReferenceDeskRequest(SupplyWireModel):
    """Purged vertical default (`query` explicit)."""

    query: Wall1TechnicalTextWire
    mode_strict_rfq: StrictBoolWire = True
    market_channel_code: str = "DOMESTIC_DEFAULT"
    consultant_code: str | None = None
    buyer_account_code: str | None = None
    brownfield_intent: str = "FULL_INSTRUMENT_REPLACEMENT"
    hazardous_area: StrictBoolWire = False
    steam_or_boiler: StrictBoolWire = False


class ReferenceDeskChannelDefaultsWire(SupplyWireResponseModel):
    channel_code: str = "DOMESTIC_DEFAULT"
    packing_spec_code: str = ""
    inspection_plan_code: str = ""
    warranty_months: StrictNonNegIntWire = 12
    statutory_regime_codes: list[str] = Field(default_factory=list)


class ReferenceDeskProgressivePanelsWire(SupplyWireResponseModel):
    morphology_kind: str = ""
    show_hazardous_ex_controls_l0: StrictBoolWire = False
    show_ibr_cousin_banner_l0: StrictBoolWire = False
    show_glass_pad_tiler_l2: StrictBoolWire = False
    show_multi_section_split_l2: StrictBoolWire = False
    show_coupled_tw_stackup_l2: StrictBoolWire = False
    show_oem_mandatory_relay_badge_l0: StrictBoolWire = False


class BrownfieldTransductionOutcomeWire(SupplyWireResponseModel):
    legacy_family_prefix: str = ""
    target_modern_family_code: str | None = None
    interchangeability_class: str = ""
    remapped_slots: dict[str, str] = Field(default_factory=dict)
    resolved_spare_kit_code: str | None = None
    fitment_delta_warning_note: str = ""


class SolveReferenceDeskResponse(SupplyWireResponseModel):
    chosen_family_code: str = ""
    solved_model_code: str = ""
    verdict_level: str = ""
    mode_strict_rfq: StrictBoolWire = True
    market_channel_code: str = "DOMESTIC_DEFAULT"
    channel_defaults: ReferenceDeskChannelDefaultsWire = Field(
        default_factory=ReferenceDeskChannelDefaultsWire
    )
    effective_slots: dict[str, str] = Field(default_factory=dict)
    attached_companions: list[str] = Field(default_factory=list)
    split_summary: str | None = None
    warnings_and_notes: list[str] = Field(default_factory=list)
    cited_brochure_pages: list[str] = Field(default_factory=list)
    brownfield_resolution: BrownfieldTransductionOutcomeWire | None = None
    progressive_panels: ReferenceDeskProgressivePanelsWire = Field(
        default_factory=ReferenceDeskProgressivePanelsWire
    )
    top_greenfield_candidates: list[str] = Field(default_factory=list)
    active_epoch_sha256: str = ""
    pinned_activation_seq: StrictNonNegIntWire = 0
    committed_wal_lsn: str = ""


class BuildReferenceSnippetRequest(SupplyWireModel):
    verdict_level: str = "GREEN"
    solved_model_summary: Wall1TechnicalTextWire = ""
    cited_brochure_pages: list[str] = Field(default_factory=list)


class BuildReferenceSnippetResponse(SupplyWireResponseModel):
    snippet: str
    committed_wal_lsn: str = ""


class SubmitFeedbackNoteRequest(SupplyWireModel):
    """Purged vertical default (`family_code` explicit)."""

    family_code: str
    feedback_kind: str = "SUGGEST_BUYER_SYNONYM"
    note_summary: Wall1TechnicalTextWire
    deep_link_state_hash: str | None = None


class CatalogFeedbackNoteWire(SupplyWireResponseModel):
    feedback_note_id: str = ""
    family_code: str = ""
    feedback_kind: str = ""
    note_summary: str = ""
    deep_link_state_hash: str | None = None
    submitted_by_entra_oid: str = ""
    submitted_by_display: str = ""
    triage_status: str = "OPEN_IN_STEWARD_INBOX"
    resolved_overlay_id: str | None = None
    triage_rationale: str | None = None
    created_at_utc: str = ""


class SubmitFeedbackNoteResponse(SupplyWireResponseModel):
    feedback_note: CatalogFeedbackNoteWire
    committed_wal_lsn: str = ""


class OverrideNominationWire(SupplyWireResponseModel):
    nomination_id: str = ""
    family_code: str = ""
    reason_chip: str = ""
    override_summary: str = ""
    review_status: str = ""
    target_promotion_scope: str | None = None
    partner_code: str | None = None
    slot_overrides: dict[str, str] = Field(default_factory=dict)


class RosterPersonaWire(SupplyWireResponseModel):
    entra_oid: str = ""
    display_name: str = ""
    upn: str = ""
    roles: list[str] = Field(default_factory=list)


class BackupPoolRosterWire(SupplyWireResponseModel):
    active_steward_count: StrictNonNegIntWire = 0
    active_safety_approver_count: StrictNonNegIntWire = 0
    healthy_two_key_continuity: StrictBoolWire = False
    warnings: list[str] = Field(default_factory=list)
    personas: list[RosterPersonaWire] = Field(default_factory=list)


class EpochPromotionProposalSummaryWire(SupplyWireResponseModel):
    proposal_id: str = ""
    governance_lane: str = ""
    proposal_status: str = ""
    proposer_oid: str | None = None
    promoted_merkle_root_sha256: str = ""


class StudioOverviewDetailWire(SupplyWireResponseModel):
    tenant_id: str = ""
    zero_inbox_healthy: StrictBoolWire = True
    safety_red_queue_count: StrictNonNegIntWire = 0
    steward_amber_queue_count: StrictNonNegIntWire = 0
    pending_safety_overlays: list[StewardOverlayRecordWire] = Field(default_factory=list)
    pending_epoch_proposal: EpochPromotionProposalSummaryWire | None = None
    active_overlays: list[StewardOverlayRecordWire] = Field(default_factory=list)
    open_field_nominations: list[OverrideNominationWire] = Field(default_factory=list)
    open_feedback_notes: list[CatalogFeedbackNoteWire] = Field(default_factory=list)
    partner_profiles: list[PartnerProfileWire] = Field(default_factory=list)
    legacy_transducers: list[LegacyTransducerWire] = Field(default_factory=list)
    consumable_spare_kits: list[ConsumableSpareKitWire] = Field(default_factory=list)
    check_c9_passed: StrictBoolWire = True
    check_c9_errors: list[str] = Field(default_factory=list)
    fg09_seed_retirement_passed: StrictBoolWire = True
    client_reference_pack: ReferencePackEnvelopeWire = Field(
        default_factory=ReferencePackEnvelopeWire
    )
    backup_pool_roster: BackupPoolRosterWire = Field(default_factory=BackupPoolRosterWire)
    promotion_seals: list[EpochPromotionProposalSummaryWire] = Field(default_factory=list)


class StudioOverviewResponse(SupplyWireResponseModel):
    tenant_id: str = ""
    zero_inbox_healthy: StrictBoolWire = True
    safety_red_queue_count: StrictNonNegIntWire = 0
    steward_amber_queue_count: StrictNonNegIntWire = 0
    pending_safety_overlays: list[StewardOverlayRecordWire] = Field(default_factory=list)
    pending_epoch_proposal: EpochPromotionProposalSummaryWire | None = None
    active_overlays: list[StewardOverlayRecordWire] = Field(default_factory=list)
    open_field_nominations: list[OverrideNominationWire] = Field(default_factory=list)
    open_feedback_notes: list[CatalogFeedbackNoteWire] = Field(default_factory=list)
    partner_profiles: list[PartnerProfileWire] = Field(default_factory=list)
    legacy_transducers: list[LegacyTransducerWire] = Field(default_factory=list)
    consumable_spare_kits: list[ConsumableSpareKitWire] = Field(default_factory=list)
    check_c9_passed: StrictBoolWire = True
    check_c9_errors: list[str] = Field(default_factory=list)
    fg09_seed_retirement_passed: StrictBoolWire = True
    client_reference_pack: ReferencePackEnvelopeWire = Field(
        default_factory=ReferencePackEnvelopeWire
    )
    backup_pool_roster: BackupPoolRosterWire = Field(default_factory=BackupPoolRosterWire)
    promotion_seals: list[EpochPromotionProposalSummaryWire] = Field(default_factory=list)


class CopilotDraftPillsRequest(SupplyWireModel):
    """Purged vertical defaults."""

    family_code: str
    instruction: Wall1TechnicalTextWire
    closed_slot_domains: dict[str, list[str]] = Field(default_factory=dict)


class DiscreteSlotConditionPillResponseWire(SupplyWireResponseModel):
    slot_id: str = ""
    is_negated_except: StrictBoolWire = False
    selected_tokens: list[str] = Field(default_factory=list)


class ContinuousThresholdConditionPillResponseWire(SupplyWireResponseModel):
    source_var_key: str = ""
    operator: str = ""
    threshold_value: str = "0"
    unit_symbol: str = ""


class RuleSentencePillResponseWire(SupplyWireResponseModel):
    family_code: str = ""
    intent_kind: str = ""
    slot_conditions: list[DiscreteSlotConditionPillResponseWire] = Field(default_factory=list)
    threshold_conditions: list[ContinuousThresholdConditionPillResponseWire] = Field(
        default_factory=list
    )
    consequent_note_or_token: str = ""
    target_or_blame_slot_ids: list[str] = Field(default_factory=list)
    eligible_substrate_tokens: list[str] = Field(default_factory=list)
    adds_mandatory_slot_token: StrictBoolWire = False


class BoundaryWitnessCaseWire(SupplyWireResponseModel):
    witness_label: str = ""
    fires_rule: StrictBoolWire = False
    sample_inputs: dict[str, str] = Field(default_factory=dict)
    explanation: str = ""


class CopilotDraftPillsResponse(SupplyWireResponseModel):
    pill: RuleSentencePillResponseWire
    witnesses: list[BoundaryWitnessCaseWire] = Field(default_factory=list)
    committed_wal_lsn: str = ""


class DiscreteSlotConditionPillWire(SupplyWireModel):
    slot_id: str
    is_negated_except: StrictBoolWire = False
    selected_tokens: list[str]


class ContinuousThresholdConditionPillWire(SupplyWireModel):
    source_var_key: str
    operator: str
    threshold_value: ExactDecimalWire
    unit_symbol: str = ""


class StageStewardRulePillRequest(SupplyWireModel):
    family_code: str
    intent_kind: str
    slot_conditions: list[DiscreteSlotConditionPillWire] = Field(default_factory=list)
    threshold_conditions: list[ContinuousThresholdConditionPillWire] = Field(default_factory=list)
    consequent_note_or_token: Wall1TechnicalTextWire
    target_or_blame_slot_ids: list[str] = Field(default_factory=list)
    eligible_substrate_tokens: list[str] = Field(default_factory=list)
    adds_mandatory_slot_token: StrictBoolWire = False


class StageStewardRuleRequest(SupplyWireModel):
    pill: StageStewardRulePillRequest
    authored_via_mode: str = "DIRECT_PILL_BUILDER_RS0"
    human_witness_confirmed: StrictBoolWire = False
    resolved_clause_ticket_id: UUID | None = None
    closed_slot_domains: dict[str, list[str]] | None = None


class StageStewardRuleResponse(SupplyWireResponseModel):
    overlay: StewardOverlayRecordWire
    overview: StudioOverviewDetailWire
    committed_wal_lsn: str = ""


class CountersignPendingOverlayResponse(SupplyWireResponseModel):
    overlay: StewardOverlayRecordWire
    overview: StudioOverviewDetailWire
    committed_wal_lsn: str = ""


class PromoteNominationRequest(SupplyWireModel):
    target_scope: str = "CONSULTANT_SPEC_STANDARD"
    partner_code: str | None = None
    slot_overrides: dict[str, str] | None = None


class PromoteNominationResponse(SupplyWireResponseModel):
    nomination: OverrideNominationWire
    overview: StudioOverviewDetailWire
    committed_wal_lsn: str = ""


class SealThreeLaneEpochRequest(SupplyWireModel):
    seal_event_kind: str = "PROMOTE_NEW_EPOCH"
    lane2_action: str = "AUTO"
    expected_candidate_state_sha256: str | None = None
    safety_or_escape_drg_changed: StrictBoolWire | None = None
    single_executive_break_glass_enabled: StrictBoolWire | None = None
    is_emergency_revocation_or_hotfix: StrictBoolWire | None = None
    is_monotone_safety_tightening_only: StrictBoolWire | None = None
    in_flight_quote_mode: str = "BENIGN_ROUTINE_PIN_PRESERVING"
    rationale: Wall1TechnicalTextWire | None = None


class SealThreeLaneEpochResponse(SupplyWireResponseModel):
    status: str = ""
    required_lane: str = ""
    promoted_merkle_root_sha256: str | None = None
    overview: StudioOverviewDetailWire = Field(default_factory=StudioOverviewDetailWire)
    committed_wal_lsn: str = ""


class AnswerGroundedAdvisoryRequest(SupplyWireModel):
    family_code: str
    question_text: Wall1TechnicalTextWire
    advisory_mode: str = "BROCHURE_IDENTITY_AND_LEXICON_AUDIT"
    actor_role: str | None = None
    expected_family_epoch: StrictPosIntWire = 1
    include_critic_verification: StrictBoolWire = False


class AdvisoryCitationSpanWire(SupplyWireResponseModel):
    citation_kind: str = ""
    source_id: str = ""
    page_number: StrictPosIntWire = 1
    excerpt: str = ""


class SupplyAdvisoryResponseWire(SupplyWireResponseModel):
    advisory_event_id: str = ""
    grounding_status: str = ""
    answer_markdown: str = ""
    citations: list[AdvisoryCitationSpanWire] = Field(default_factory=list)
    model_slot_used: str = ""
    critic_slot_used: str | None = None
    prompt_tokens: StrictNonNegIntWire = 0
    completion_tokens: StrictNonNegIntWire = 0
    zero_auto_write_attested: StrictBoolWire = True


class AnswerGroundedAdvisoryResponse(SupplyWireResponseModel):
    advisory: SupplyAdvisoryResponseWire
    committed_wal_lsn: str = ""


class TriageFeedbackNoteRequest(SupplyWireModel):
    family_code: str
    disposition: str = "PROMOTE_TO_BUYER_SYNONYM_OVERLAY"
    triage_rationale: Wall1TechnicalTextWire = "Triaged catalog feedback note."
    expected_family_epoch: StrictPosIntWire = 1
    proposed_synonym_phrase: Wall1TechnicalTextWire | None = None
    linked_diagnostic_proposal_id: UUID | None = None
    target_overlay_domain: str | None = None


class TriageFeedbackNoteResponse(SupplyWireResponseModel):
    feedback_note_id: str
    triage_status: str
    created_overlay_id: str | None = None
    committed_wal_lsn: str = ""


class OverlayRebaseReceiptWire(SupplyWireResponseModel):
    rebase_receipt_id: str = ""
    tenant_id: str = ""
    build_id: str = ""
    overlay_id: str = ""
    family_code: str = ""
    variant_partition_key: str = "ROOT"
    rebase_verdict: str = ""
    prior_semantic_premise_sha256: str = ""
    new_semantic_premise_sha256: str | None = None
    rebound_hover_anchor_id: str | None = None
    requires_safety_approver: StrictBoolWire = False
    safety_precedence_override_triggered: StrictBoolWire = False
    resolved_by_overlay_id: str | None = None
    evaluated_at_utc: str = ""


class OverlayRebaseReceiptsResponse(SupplyWireResponseModel):
    build_id: str | None = None
    receipts: list[OverlayRebaseReceiptWire] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# 11. Manual Draft Bridge Contracts (`manual_draft_bridge_router.py` — 3 ops)
# ---------------------------------------------------------------------------


class ManualDraftLineItemInputWire(SupplyTypedItemRequestModel):
    tag: str | None = None
    tag_number: str | None = None
    line_number: StrictPosIntWire | None = None
    family_code: str | None = None
    model_code: str | None = None
    quantity: StrictPosIntWire | None = None
    description: str | None = None
    notes: str | None = None
    commercial_override_note: str | None = None
    selected_slots: dict[str, str] | None = None


class CreateManualDraftFromReferenceRequest(SupplyWireModel):
    root_enquiry_id: str = ""
    line_items: list[ManualDraftLineItemInputWire]
    market_channel_code: str = "DOMESTIC_DEFAULT"
    consultant_profile_id: UUID | None = None
    buyer_account_profile_id: UUID | None = None

    @field_validator("line_items")
    @classmethod
    def _validate_non_empty_line_items(
        cls, value: list[ManualDraftLineItemInputWire]
    ) -> list[ManualDraftLineItemInputWire]:
        if not value:
            raise ValueError("line_items must be a non-empty array.")
        return value


class ManualQuoteDraftLineResponseWire(SupplyWireResponseModel):
    tag: str | None = None
    tag_number: str | None = None
    line_number: StrictPosIntWire | None = None
    family_code: str | None = None
    model_code: str | None = None
    quantity: StrictPosIntWire | None = None
    description: str | None = None
    notes: str | None = None
    commercial_override_note: str | None = None
    selected_slots: dict[str, str] | None = None


class ManualQuoteDraftWire(SupplyWireResponseModel):
    draft_quote_id: str = ""
    tenant_id: str = ""
    root_enquiry_id: str = ""
    revision_seq: StrictNonNegIntWire = 0
    is_latest_active_revision: StrictBoolWire = True
    pinned_epoch_sha256: str = ""
    pinned_activation_seq: StrictNonNegIntWire = 0
    valid_until_date: str = ""
    provenance_origin: str = ""
    market_channel_code: str = "DOMESTIC_DEFAULT"
    consultant_profile_id: str | None = None
    buyer_account_profile_id: str | None = None
    quote_lifecycle_stage: str = ""
    line_items_and_deltas_json: list[ManualQuoteDraftLineResponseWire] = Field(
        default_factory=list
    )
    offer_deviation_clauses: list[str] = Field(default_factory=list)
    engineer_entra_oid: str = ""
    settled_worm_sig_hex: str | None = None
    settled_at_utc: str | None = None
    created_at_utc: str = ""


class CreateManualDraftFromReferenceResponse(SupplyWireResponseModel):
    draft: ManualQuoteDraftWire
    committed_wal_lsn: str = ""


class QuoteDraftsListResponse(SupplyWireResponseModel):
    drafts: list[ManualQuoteDraftWire] = Field(default_factory=list)
    commercial_overrides_masked: StrictBoolWire = False


class QuoteOverridePayloadInputWire(SupplyTypedItemRequestModel):
    reason_chip: str | None = None
    family_code: str | None = None
    override_summary: Wall1TechnicalTextWire | None = None
    target_promotion_scope: str | None = None
    partner_code: str | None = None
    slot_overrides: dict[str, str] | None = None
    commercial_override_note: str | None = None


class OverrideAndSettleQuoteRequest(SupplyWireModel):
    reason_chip: str | None = None
    family_code: str | None = None
    override_summary: Wall1TechnicalTextWire | None = None
    target_promotion_scope: str | None = None
    partner_code: str | None = None
    target_stage: str = "STAGE_S8_ISSUED_WORM"
    override_payload: QuoteOverridePayloadInputWire | None = None


class OverrideAndSettleQuoteResponse(SupplyWireResponseModel):
    draft: ManualQuoteDraftWire | None = None
    staged_nomination: OverrideNominationWire | None = None
    committed_wal_lsn: str = ""


# ---------------------------------------------------------------------------
# 12. Tenant Governance, FinOps & Brake (`tenant_governance_router.py` — 15 ops)
# ---------------------------------------------------------------------------


class WarmRingSlotStatusWire(SupplyWireResponseModel):
    cartridge_epoch_id: str = ""
    epoch_sha256: str = ""
    activation_seq: StrictNonNegIntWire = 0
    is_active: StrictBoolWire = False
    partition_attached: StrictBoolWire = True
    has_active_safety_recall: StrictBoolWire = False
    open_quote_draft_refcount: StrictNonNegIntWire = 0
    worm_bundle_blob_uri: str = ""


class ClosureOverviewWire(SupplyWireResponseModel):
    tenant_id: str = ""
    tenant_slug: str = ""
    display_name: str = ""
    mount_healthy: StrictBoolWire = True
    warm_ring: list[WarmRingSlotStatusWire] = Field(default_factory=list)
    mtd_settled_spend_micro_inr: StrictNonNegIntWire = 0
    monthly_ceiling_micro_inr: StrictNonNegIntWire = 0


class ClosureOverviewResponse(SupplyWireResponseModel):
    overview: ClosureOverviewWire = Field(default_factory=ClosureOverviewWire)


class WarmRollbackRequest(SupplyWireModel):
    target_epoch_id: str
    emergency_safety_brake: StrictBoolWire = False
    lane2_action: str = "AUTO"


class WarmRollbackResponse(SupplyWireResponseModel):
    allowed: StrictBoolWire = True
    target_epoch_id: str = ""
    next_activation_seq: StrictNonNegIntWire = 0
    committed_wal_lsn: str = ""


class KeyringTransitionRequest(SupplyWireModel):
    key_id: str
    new_state: str
    rationale: Wall1TechnicalTextWire = "Keyring lifecycle transition."


class KeyringTransitionResponse(SupplyWireResponseModel):
    key_id: str
    lifecycle_state: str
    environment_issuer_id: str = ""
    committed_wal_lsn: str = ""


class FinOpsBatchEstimateRequest(SupplyWireModel):
    uncached_ocr_page_count: StrictNonNegIntWire = 0
    cached_ocr_page_count: StrictNonNegIntWire = 0
    vision_sieve_triggered_slice_count: StrictNonNegIntWire = 0
    guild_cegar_slice_count: StrictNonNegIntWire = 0
    is_lane3_emergency_safety_hotfix: StrictBoolWire = False


class FinOpsBatchEstimateResponse(SupplyWireResponseModel):
    admitted: StrictBoolWire
    band: str
    max_worker_concurrency: StrictNonNegIntWire
    estimated_batch_cost_micro_inr: StrictNonNegIntWire
    remaining_standard_monthly_micro_inr: StrictNonNegIntWire
    used_emergency_safety_reserve: StrictBoolWire
    quote_plane_unaffected: StrictBoolWire
    rejection_code: str | None = None
    committed_wal_lsn: str = ""


class FinOpsTopUpRequest(SupplyWireModel):
    """Hard Wall-4 <= 50B ceiling (`INV-SR-11F`) enforced as HTTP 422."""

    new_monthly_ceiling_micro_inr: StrictPosIntWire
    reason: str = Field(..., min_length=3)

    @field_validator("new_monthly_ceiling_micro_inr")
    @classmethod
    def _enforce_wall4_50b_ceiling(cls, value: int) -> int:
        if value > 50_000_000_000:
            raise ValueError(
                "WALL4_MONTHLY_CEILING_EXCEEDED: Monthly FinOps ceiling cannot exceed 50,000,000,000 micro-INR (Rs. 50,000)."
            )
        return value


class FinOpsTopUpResponse(SupplyWireResponseModel):
    new_monthly_ceiling_micro_inr: StrictNonNegIntWire = 0
    worm_event_id: str = ""
    committed_wal_lsn: str = ""


class QuoteCommitFenceLineInputWire(SupplyTypedItemRequestModel):
    line_number: StrictPosIntWire
    tag_number: str
    family_code: str
    selected_option_tokens: list[str] = Field(default_factory=list)


class QuoteCommitFenceRequest(SupplyWireModel):
    quote_pinned_activation_seq: StrictNonNegIntWire
    lines: list[QuoteCommitFenceLineInputWire]


class QuoteCommitLineDispositionWire(SupplyWireResponseModel):
    line_number: StrictNonNegIntWire
    tag_number: str
    action: str
    badge_code: str
    remedy_hint: str = ""


class QuoteCommitFenceResponse(SupplyWireResponseModel):
    export_commit_allowed: StrictBoolWire
    fast_path_seq_matched: StrictBoolWire
    blocked_line_numbers: list[StrictNonNegIntWire] = Field(default_factory=list)
    warning_line_numbers: list[StrictNonNegIntWire] = Field(default_factory=list)
    line_dispositions: list[QuoteCommitLineDispositionWire] = Field(default_factory=list)
    committed_wal_lsn: str = ""


class HybridRetrievalQueryRequest(SupplyWireModel):
    query_text: Wall1TechnicalTextWire
    market_channel_code: str | None = None
    top_k: StrictPosIntWire = Field(default=5, ge=1, le=20)


class HybridRetrievalCandidateWire(SupplyWireResponseModel):
    family_code: str = ""
    channel_model_prefix: str = ""
    fused_score_scaled_int: StrictNonNegIntWire = 0
    retrieval_mode: str = ""
    winning_facet: str = ""


class HybridRetrievalQueryResponse(SupplyWireResponseModel):
    candidates: list[HybridRetrievalCandidateWire] = Field(default_factory=list)
    committed_wal_lsn: str = ""


class TenantOnboardingLensInputWire(SupplyTypedItemRequestModel):
    channel_code: str
    display_label: str | None = None
    allowed_family_codes: list[str] = Field(default_factory=lambda: ["*"])
    excluded_family_codes: list[str] = Field(default_factory=list)
    default_packing_spec_code: str = "STANDARD"
    default_inspection_plan_code: str = "INTERNAL_QAP"
    default_warranty_months: StrictPosIntWire = 12
    default_statutory_regime_codes: list[str] = Field(default_factory=list)
    partner_rebrand_prefix_map: list[list[str]] = Field(default_factory=list)
    is_default_channel: StrictBoolWire = False


class TenantOnboardingRequest(SupplyWireModel):
    """Strict 6-field zero-synthetic SaaS identity onboarding lock (`extra='forbid'`, `0` `tenant_id` override)."""

    tenant_slug: str
    display_name: str
    home_jurisdiction_code: str = "IN"
    default_market_channel_code: str = "DOMESTIC_DEFAULT"
    corporate_letterhead_title: str = ""
    lenses: list[TenantOnboardingLensInputWire] = Field(default_factory=list)


class TenantOnboardingResponse(SupplyWireResponseModel):
    tenant_id: str = ""
    tenant_slug: str = ""
    display_name: str = ""
    committed_wal_lsn: str = ""


class BandBPolicyPayloadInputWire(SupplyTypedItemRequestModel):
    company_title: str | None = None
    page_size: str | None = None
    margins_mm: StrictNonNegIntWire | None = None
    primary_hex: str | None = None
    accent_hex: str | None = None
    font_family: str | None = None
    logo_asset_sha256: str | None = None
    explicit_stem_typo_flags: list[str] | None = None
    variant_partition_patterns: dict[str, str] | None = None
    noise_terms: list[str] | None = None
    monthly_ceiling_inr: StrictNonNegIntWire | None = None
    daily_soft_cap_micro_inr: StrictNonNegIntWire | None = None
    per_batch_cap_micro_inr: StrictNonNegIntWire | None = None
    lane3_reserve_micro_inr: StrictNonNegIntWire | None = None
    default_wetted_moc: str | None = None
    default_cable_gland: str | None = None
    default_tag_plate_moc: str | None = None
    recalled_families: list[str] | None = None
    family_code: str | None = None
    family_codes: list[str] | None = None
    bad_epoch_id: str | None = None
    recall_reason: str | None = None
    studio_eager_sidecar_hydrate_max_pages: StrictPosIntWire | None = None
    max_rpm_sub_cap: StrictPosIntWire | None = None
    max_tpm_sub_cap: StrictPosIntWire | None = None
    watermark_text: str | None = None
    cover_noise_phrases: list[str] | None = None
    unit_synonyms: dict[str, str] | None = None
    preferred_slot_tokens: dict[str, str] | None = None


class UpsertBandBPolicyRequest(SupplyWireModel):
    policy_domain: str
    market_profile_scope: str = "ALL_MARKETS"
    policy_payload: BandBPolicyPayloadInputWire


class UpsertBandBPolicyResponse(SupplyWireResponseModel):
    policy_domain: str = ""
    policy_sha256: str = ""
    leaf_policy_sha256: str = ""
    committed_wal_lsn: str = ""


class UpsertSkillPlaybookRequest(SupplyWireModel):
    """Canonical anti-corruption wire fields `manifest_summary` / `hoare_sop_markdown`."""

    skill_slug: str
    display_title: str
    target_guild_cell: str = "TECHNICAL_ENGINEERING"
    applicable_family_codes: list[str]
    manifest_summary: Wall1TechnicalTextWire
    hoare_sop_markdown: Wall1MultilineMarkdownWire
    allowed_capability_ports: list[str]
    guaranteed_output_slots: list[str] = Field(default_factory=list)
    invoked_child_skill_slugs: list[str] = Field(default_factory=list)
    max_reasoning_cycles: StrictPosIntWire = Field(default=2, ge=1, le=10)
    provenance_anchor_ids: list[str]


class SkillPlaybookVerificationCheckWire(SupplyWireResponseModel):
    passed: StrictBoolWire = True
    diagnostics: list[str] = Field(default_factory=list)


class UpsertSkillPlaybookResponse(SupplyWireResponseModel):
    skill_slug: str = ""
    check_c11: SkillPlaybookVerificationCheckWire = Field(
        default_factory=SkillPlaybookVerificationCheckWire
    )
    committed_wal_lsn: str = ""


class FormulaVariableInputWire(SupplyTypedItemRequestModel):
    var_key: str
    unit_symbol: str
    si_exponents: list[StrictBigIntWire]
    min_domain_value: ExactDecimalWire | None = None
    max_domain_value: ExactDecimalWire | None = None


class FormulaAstNodeInputWire(SupplyTypedItemRequestModel):
    op: str
    var_key: str | None = None
    const_value: ExactDecimalWire | None = None
    const_si_exponents: list[StrictBigIntWire] | None = None
    int_exponent: StrictBigIntWire | None = None
    cond_op: str | None = None
    children: list[FormulaAstNodeInputWire] = Field(default_factory=list)


class RegisterFormulaExpressionRequest(SupplyWireModel):
    family_code: str
    formula_code: str
    display_label: Wall1TechnicalTextWire
    output_var_key: str
    output_unit_symbol: str
    output_si_exponents: list[StrictBigIntWire]
    variables: list[FormulaVariableInputWire]
    root: FormulaAstNodeInputWire
    provenance_anchor_id: str
    source_equation_excerpt: str = ""
    witness_verified_by_human: StrictBoolWire = True


class RegisterFormulaExpressionResponse(SupplyWireResponseModel):
    status: str = ""
    formula_code: str = ""
    committed_wal_lsn: str = ""


class StratumBetaPackPinWire(SupplyWireResponseModel):
    tenant_id: str = ""
    pack_code: str = ""
    pack_version: str = ""
    bound_by_oid: str = ""
    secondary_proposer_oid: str | None = None
    worm_event_id: str = ""
    bound_at_utc: str = ""


class AvailableVerticalPackDescriptorWire(SupplyWireResponseModel):
    pack_code: str = ""
    pack_version: str = ""
    vertical_slug: str = ""
    pack_semver: str = ""
    display_name: str = ""
    title: str = ""
    jcs_sha256: str = ""
    pack_jcs_sha256: str = ""
    signer_key_id: str = ""
    source_layer: str = "CONTAINER_BASE"


class AvailableVerticalPacksResponse(SupplyWireResponseModel):
    packs: list[AvailableVerticalPackDescriptorWire] = Field(default_factory=list)
    available_vertical_packs: list[AvailableVerticalPackDescriptorWire] = Field(default_factory=list)


class VerticalPackBindingsResponse(SupplyWireResponseModel):
    bindings: list[StratumBetaPackPinWire] = Field(default_factory=list)


class BindVerticalPackDualKeyRequest(SupplyWireModel):
    pack_code: str
    pack_version: str
    rationale: Wall1TechnicalTextWire = "Dual-key Stratum-B vertical pack binding."


class BindVerticalPackDualKeyResponse(SupplyWireResponseModel):
    binding: StratumBetaPackPinWire
    committed_wal_lsn: str = ""


class MutateSupplyCompilationBrakeRequest(SupplyWireModel):
    engaged: StrictBoolWire
    reason_code: str
    rationale: Wall1TechnicalTextWire = "Supply compilation emergency brake update."


class MutateSupplyCompilationBrakeResponse(SupplyWireResponseModel):
    engaged: StrictBoolWire
    committed_wal_lsn: str = ""


class CalibratedRateCardInputWire(SupplyTypedItemRequestModel):
    rate_card_id: str
    provider: str
    model_or_sku: str
    price_per_1k_pages_micro_usd: StrictNonNegIntWire = 0
    price_per_1m_in_uncached_micro_usd: StrictNonNegIntWire = 0
    price_per_1m_in_cached_micro_usd: StrictNonNegIntWire = 0
    price_per_1m_out_micro_usd: StrictNonNegIntWire = 0


class RetailPayloadOverrideInputWire(SupplyTypedItemRequestModel):
    rate_cards: list[CalibratedRateCardInputWire] = Field(default_factory=list)
    usd_to_inr_reference: ExactDecimalWire | None = None


class CalibrateSupplyFinOpsRequest(SupplyWireModel):
    billing_period_yyyymm: str
    cost_management_billed_total_inr: ExactDecimalWire | None = None
    next_version_number: StrictPosIntWire = 2
    retail_payload_override: RetailPayloadOverrideInputWire | None = None

    @model_validator(mode="after")
    def _validate_yyyymm(self) -> CalibrateSupplyFinOpsRequest:
        cleaned = self.billing_period_yyyymm.strip()
        if len(cleaned) != 6 or not cleaned.isdigit():
            raise ValueError("billing_period_yyyymm must be 6-digit YYYYMM.")
        return self


class FinOpsRetailCalibrationReceiptWire(SupplyWireResponseModel):
    tenant_id: str = ""
    billing_period_yyyymm: str = ""
    version_number: StrictPosIntWire = 2
    calibrated_meter_count: StrictNonNegIntWire = 0
    calibration_payload_sha256: str = ""


class CalibrateSupplyFinOpsResponse(SupplyWireResponseModel):
    receipt: FinOpsRetailCalibrationReceiptWire
    committed_wal_lsn: str = ""


class DraftReferencePackPreviewResponse(SupplyWireResponseModel):
    preview_mode: str = "UNSEALED_PURPLE_DRAFT_PREVIEW"
    export_locked: StrictBoolWire = True
    base_epoch_seq: StrictNonNegIntWire = 0
    base_merkle_root_sha256: str = ""
    pending_overlays: list[StewardOverlayRecordWire] = Field(default_factory=list)
    pack: ReferencePackPayloadWire = Field(default_factory=ReferencePackPayloadWire)


class BuildVetoAdvisoryRequest(SupplyWireModel):
    family_code: str
    veto_reason_summary: Wall1TechnicalTextWire
    cited_brochure_pages: list[str] = Field(default_factory=list)


class BuildVetoAdvisoryResponse(SupplyWireResponseModel):
    verdict_level: str = "RED_VETO_ADVISORY_ONLY"
    contains_orderable_model_code: StrictBoolWire = False
    wall1_zero_currency_verified: StrictBoolWire = True
    family_code: str = ""
    advisory_text: str = ""
    cited_brochure_pages: list[str] = Field(default_factory=list)
    epoch_seq: StrictNonNegIntWire = 0
    committed_wal_lsn: str = ""


class MyFeedbackNotesResponse(SupplyWireResponseModel):
    feedback_notes: list[CatalogFeedbackNoteWire] = Field(default_factory=list)


class PreviewFeedbackNoteFixRequest(SupplyWireModel):
    proposed_rule_summary: Wall1TechnicalTextWire


class PreviewFeedbackNoteFixResponse(SupplyWireResponseModel):
    feedback_note_id: str
    family_code: str
    note_found: StrictBoolWire = False
    proposed_rule_summary: str = ""
    preview_sha256: str = ""
    requires_safety_countersign: StrictBoolWire = False
    dry_run_only: StrictBoolWire = True
    committed_wal_lsn: str = ""


class BrochureLifecycleRowWire(SupplyWireResponseModel):
    artifact_id: str = ""
    original_filename: str = ""
    artifact_status: str = ""
    active_slice_count: StrictNonNegIntWire = 0
    superseded_slice_count: StrictNonNegIntWire = 0
    created_at_utc: str = ""


class BrochuresLifecycleResponse(SupplyWireResponseModel):
    brochures: list[BrochureLifecycleRowWire] = Field(default_factory=list)


class SupplyGovernanceProposalWire(SupplyWireResponseModel):
    proposal_id: str = ""
    tenant_id: str = ""
    proposal_kind: str = ""
    target_ref: str = ""
    premise_state_sha256: str = ""
    payload_json: str = "{}"
    proposer_oid: str = ""
    proposer_roles: list[str] = Field(default_factory=list)
    justification: str = ""
    status: str = "PENDING"
    countersigner_oid: str | None = None
    countersign_note: str | None = None
    worm_event_id: str | None = None
    created_at_utc: str = ""
    expires_at_utc: str = ""
    decided_at_utc: str | None = None


class SupplyGovernanceProposalsListResponse(SupplyWireResponseModel):
    proposals: list[SupplyGovernanceProposalWire] = Field(default_factory=list)


class CreateSupplyGovernanceProposalRequest(SupplyWireModel):
    proposal_kind: str
    target_ref: str = Field(..., min_length=2, max_length=256)
    premise_state_sha256: str = Field(..., min_length=64, max_length=64)
    payload_json: Wall1MultilineMarkdownWire = "{}"
    justification: Wall1TechnicalTextWire = Field(..., min_length=6, max_length=600)
    ttl_hours: StrictPosIntWire = Field(default=24, ge=1, le=72)


class CreateSupplyGovernanceProposalResponse(SupplyWireResponseModel):
    proposal: SupplyGovernanceProposalWire
    committed_wal_lsn: str = ""


class CountersignSupplyGovernanceProposalRequest(SupplyWireModel):
    expected_premise_state_sha256: str = Field(..., min_length=64, max_length=64)
    countersign_note: Wall1TechnicalTextWire = ""


class CountersignSupplyGovernanceProposalResponse(SupplyWireResponseModel):
    proposal: SupplyGovernanceProposalWire
    committed_wal_lsn: str = ""


class RejectSupplyGovernanceProposalRequest(SupplyWireModel):
    reject_reason: Wall1TechnicalTextWire = Field(..., min_length=3, max_length=400)


class RejectSupplyGovernanceProposalResponse(SupplyWireResponseModel):
    proposal: SupplyGovernanceProposalWire
    committed_wal_lsn: str = ""


FormulaAstNodeInputWire.model_rebuild()


__all__: tuple[str, ...] = (
    "AcceptDiagnosticProposalRequest",
    "AcceptDiagnosticProposalResponse",
    "ActiveReferencePackResponse",
    "AdmitDiscoveredCandidatesRequest",
    "AdmitDiscoveredCandidatesResponse",
    "AnswerGroundedAdvisoryRequest",
    "AnswerGroundedAdvisoryResponse",
    "AvailableVerticalPackDescriptorWire",
    "AvailableVerticalPacksResponse",
    "BindActiveTemplateSlotRequest",
    "BindActiveTemplateSlotResponse",
    "BindVerticalPackDualKeyRequest",
    "BindVerticalPackDualKeyResponse",
    "BrochuresLifecycleResponse",
    "BuildReferenceSnippetRequest",
    "BuildReferenceSnippetResponse",
    "BuildVetoAdvisoryRequest",
    "BuildVetoAdvisoryResponse",
    "CalibrateSupplyFinOpsRequest",
    "CalibrateSupplyFinOpsResponse",
    "CancelPendingSupplyBatchResponse",
    "CheckSupplyUploadHashesRequest",
    "CheckSupplyUploadHashesResponse",
    "CheckUploadHashCandidateItem",
    "ClosureOverviewResponse",
    "CohortBarrierStatusResponse",
    "CommitQuarantineSasUploadRequest",
    "CommitQuarantineSasUploadResponse",
    "CommitTriageReanalysisRequest",
    "CommitTriageReanalysisResponse",
    "CompiledFamiliesListResponse",
    "CompiledFamilyDetailResponse",
    "CompilerConflictsListResponse",
    "CompilerDiagnosticProposalsResponse",
    "CompilerWorkspaceOverviewResponse",
    "ConfirmCrossSliceJoinRequest",
    "ConfirmCrossSliceJoinResponse",
    "ContinuousThresholdConditionPillWire",
    "CopilotDraftPillsRequest",
    "CopilotDraftPillsResponse",
    "CosignFamilySafetyEnvelopeRequest",
    "CosignFamilySafetyEnvelopeResponse",
    "CosignSafetyApproverRequest",
    "CosignSafetyApproverResponse",
    "CountersignPendingOverlayResponse",
    "CountersignSupplyGovernanceProposalRequest",
    "CountersignSupplyGovernanceProposalResponse",
    "CreateManualDraftFromReferenceRequest",
    "CreateManualDraftFromReferenceResponse",
    "CreateSupplyGovernanceProposalRequest",
    "CreateSupplyGovernanceProposalResponse",
    "DecodeOrEncodeFamilyModelCodeRequest",
    "DecodeOrEncodeFamilyModelCodeResponse",
    "DiscoveryTrayResponse",
    "DiscreteSlotConditionPillWire",
    "DismissDiscoveredCandidateRequest",
    "DismissDiscoveredCandidateResponse",
    "DraftReferencePackPreviewResponse",
    "DryRunCrossSliceJoinRequest",
    "DryRunCrossSliceJoinResponse",
    "EmergencySafetyHotfixForkRequest",
    "EmergencySafetyHotfixForkResponse",
    "EnqueueFamilyGuildReanalysisRequest",
    "EnqueueFamilyGuildReanalysisResponse",
    "EpochReleaseOverviewResponse",
    "EvaluateCustomEngineeringSandboxRequest",
    "EvaluateCustomEngineeringSandboxResponse",
    "EvaluateFamilyOemDutyPointRequest",
    "EvaluateFamilyOemDutyPointResponse",
    "EvaluatePreferencesWhatIfRequest",
    "EvaluatePreferencesWhatIfResponse",
    "EvaluateSafetyWhatIfRequest",
    "EvaluateSafetyWhatIfResponse",
    "ExactDecimalWire",
    "ExcludeRejectedJobRequest",
    "ExcludeRejectedJobResponse",
    "FamilyCausalProofDagResponse",
    "FinOpsBatchEstimateRequest",
    "FinOpsBatchEstimateResponse",
    "FinOpsTopUpRequest",
    "FinOpsTopUpResponse",
    "FitSupplyPavaCalibrationRequest",
    "FitSupplyPavaCalibrationResponse",
    "GuildStudioOverviewResponse",
    "HybridRetrievalQueryRequest",
    "HybridRetrievalQueryResponse",
    "InitQuarantineSasUploadRequest",
    "InitQuarantineSasUploadResponse",
    "KeyringTransitionRequest",
    "KeyringTransitionResponse",
    "LatestSupplyUploadBatchResponse",
    "ModelResidencyOverviewResponse",
    "ModelResidencySelfTestResponse",
    "MutateSupplyCompilationBrakeRequest",
    "MutateSupplyCompilationBrakeResponse",
    "MyFeedbackNotesResponse",
    "OverlayRebaseReceiptsResponse",
    "OverrideAndSettleQuoteRequest",
    "OverrideAndSettleQuoteResponse",
    "PinHydrotestDivisorRequest",
    "PinHydrotestDivisorResponse",
    "PollDiscoveryConnectorsRequest",
    "PollDiscoveryConnectorsResponse",
    "PrecedentsInboxOverviewResponse",
    "PreferencesOverviewResponse",
    "PreviewFeedbackNoteFixRequest",
    "PreviewFeedbackNoteFixResponse",
    "PromoteCanaryEpochRequest",
    "PromoteCanaryEpochResponse",
    "PromoteNominationRequest",
    "PromoteNominationResponse",
    "PromotePrecedentBackfillEpochRequest",
    "PromotePrecedentBackfillEpochResponse",
    "ProposeCrossSliceJoinRequest",
    "ProposeCrossSliceJoinResponse",
    "QuarantineGraphicHoldsRequest",
    "QuarantineGraphicHoldsResponse",
    "QuoteCommitFenceRequest",
    "QuoteCommitFenceResponse",
    "QuoteDraftsListResponse",
    "RatifyCohortBarrierRequest",
    "RatifyCohortBarrierResponse",
    "RatifyStratumBetaPacksRequest",
    "RatifyStratumBetaPacksResponse",
    "ReadyTriagePageResponse",
    "RebaseShiftedAnchorsRequest",
    "RebaseShiftedAnchorsResponse",
    "RecallBlastRadiusPreviewResponse",
    "RegisterFormulaExpressionRequest",
    "RegisterFormulaExpressionResponse",
    "RejectSupplyGovernanceProposalRequest",
    "RejectSupplyGovernanceProposalResponse",
    "RenderStationeryPreviewRequest",
    "RenderStationeryPreviewResponse",
    "ResolveBrochureGapRequest",
    "ResolveBrochureGapResponse",
    "ResolveGrammarConflictRequest",
    "ResolveGrammarConflictResponse",
    "ResolveSafetyConflictRequest",
    "ResolveSafetyConflictResponse",
    "ResolveStewardTriageRequest",
    "ResolveStewardTriageResponse",
    "ReviewDialectCandidateRequest",
    "ReviewDialectCandidateResponse",
    "RevokeCrossSliceJoinRequest",
    "RevokeCrossSliceJoinResponse",
    "RunAirlockedCanaryRequest",
    "RunAirlockedCanaryResponse",
    "RunCorpusTriageRequest",
    "RunCorpusTriageResponse",
    "RunPrecedentMinerRequest",
    "RunPrecedentMinerResponse",
    "SafetyStudioOverviewResponse",
    "SealBaselineEpochRequest",
    "SealBaselineEpochResponse",
    "SealThreeLaneEpochRequest",
    "SealThreeLaneEpochResponse",
    "SeedEvalSplitsResponse",
    "SignCustomEngineeringRndHoldRequest",
    "SignCustomEngineeringRndHoldResponse",
    "SimulateCadPadRequest",
    "SimulateCadPadResponse",
    "SolveReferenceDeskRequest",
    "SolveReferenceDeskResponse",
    "StageStewardRulePillRequest",
    "StageStewardRuleRequest",
    "StageStewardRuleResponse",
    "StationeryStudioOverviewResponse",
    "StewardTriageAskReproposeRequest",
    "StewardTriageAskReproposeResponse",
    "StewardTriageResolutionItemRequest",
    "StrictBigIntWire",
    "StrictBoolWire",
    "StrictNonNegIntWire",
    "StrictPosIntWire",
    "StudioOverviewResponse",
    "SubmitFeedbackNoteRequest",
    "SubmitFeedbackNoteResponse",
    "SupplyArtifactOpticalPagesResponse",
    "SupplyArtifactSinglePageAnchorsResponse",
    "SupplyArtifactsListResponse",
    "SupplyBatchProgressResponse",
    "SupplyEmptyBodyRequest",
    "SupplyGenericActionResponse",
    "SupplyGovernanceProposalsListResponse",
    "SupplyOutboxSummaryResponse",
    "SupplyPavaCalibrationOverviewResponse",
    "SupplyTypedItemRequestModel",
    "SupplyWireModel",
    "SupplyWireResponseModel",
    "TenantOnboardingRequest",
    "TenantOnboardingResponse",
    "ToggleFamilyHoldbackRequest",
    "ToggleFamilyHoldbackResponse",
    "TriageFeedbackNoteRequest",
    "TriageFeedbackNoteResponse",
    "TriageQueueResponse",
    "TriageReanalysisDiffResponse",
    "TriggerCompilerRunRequest",
    "TriggerCompilerRunResponse",
    "TriggerOpticalExtractionRequest",
    "TriggerOpticalExtractionResponse",
    "TriggerTriageReanalysisRequest",
    "TriggerTriageReanalysisResponse",
    "UnlockPdfPassphraseRequest",
    "UnlockPdfPassphraseResponse",
    "UpdateMaterialCostTierRequest",
    "UpdateMaterialCostTierResponse",
    "UpdateSlotOptionPreferenceRequest",
    "UpdateSlotOptionPreferenceResponse",
    "UploadInlineVerifiedStreamResponse",
    "UploadTemplateAssetResponse",
    "UpsertBandBPolicyRequest",
    "UpsertBandBPolicyResponse",
    "UpsertDiscoveryConnectorRequest",
    "UpsertDiscoveryConnectorResponse",
    "UpsertSkillPlaybookRequest",
    "UpsertSkillPlaybookResponse",
    "UpsertStatutoryCertificateRequest",
    "UpsertStatutoryCertificateResponse",
    "VerifyCandidateBuildResponse",
    "VerticalPackBindingsResponse",
    "WalLsnWire",
    "Wall1MultilineMarkdownWire",
    "Wall1TechnicalTextWire",
    "WarmRollbackRequest",
    "WarmRollbackResponse",
    "require_cookie_or_valid_csrf_header",
    "require_unconditional_csrf_header",
    "resolve_supply_static_wal_lsn_dep",
    "resolve_supply_wal_lsn_fence_dep",
    "stamp_committed_wal_lsn_headers",
    "to_json_safe_dict",
    "to_json_safe_list",
)

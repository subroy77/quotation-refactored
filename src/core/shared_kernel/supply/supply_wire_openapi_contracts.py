"""Ring-0 Supply Wire, OpenAPI 3.1.0 Lockstep, Driving-Port Closure & Stream GZip/ETag Contracts.

Single-owner SW-0 shared-kernel leaf module (#21, Q-SS-62) registered in
`src/core/shared_kernel/__init__.py` (expanding Supply barrel exports 20 -> 25).

Strict Layer-0 Purity Guarantees (00C INV-2.1, RULE-11, SP-01..SP-56):
- Pure Python 3.12 stdlib ONLY (0 upward or lateral `src.*` imports -> |SCC| == 1).
- 0 `typing.Any`, 0 `float`, 0 `math`, 0 `getattr`/`hasattr`/`setattr`, 0 bare `assert`.
- 0 mutable dataclass fields; 0 embedded test/proof drivers in module or `__all__`.
- 0 live `hb02` coordinate-wart symbols; 0 class-name collisions across all 460 Supply classes.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation
from enum import StrEnum
import re
from typing import Final

# ---------------------------------------------------------------------------
# 1. Exact Arithmetic Bounds, Compiled Regexes & Canonical Registries
# ---------------------------------------------------------------------------

PG_BIGINT_MIN: Final[int] = -9_223_372_036_854_775_808
PG_BIGINT_MAX: Final[int] = 9_223_372_036_854_775_807
MAX_REL_POSIX_PATH_LEN: Final[int] = 176  # 64-char repo root + 176 == 240 Win32 safe
MAX_HTTP_ROUTE_PATH_LEN: Final[int] = 256

CANONICAL_OPENAPI_VERSION: Final[str] = "3.1.0"
CANONICAL_SUPPLY_OP_COUNT: Final[int] = 133
CANONICAL_SUPPLY_GET_COUNT: Final[int] = 40
CANONICAL_SUPPLY_POST_COUNT: Final[int] = 93
CANONICAL_MANUAL_DRAFT_BRIDGE_OP_COUNT: Final[int] = 3
CANONICAL_MANUAL_DRAFT_BRIDGE_GET_COUNT: Final[int] = 1
CANONICAL_MANUAL_DRAFT_BRIDGE_POST_COUNT: Final[int] = 2
CANONICAL_COMBINED_OPENAPI_OP_COUNT: Final[int] = 136
CANONICAL_COMBINED_GET_COUNT: Final[int] = 41
CANONICAL_COMBINED_POST_COUNT: Final[int] = 95
CANONICAL_GATEWAY_TOTAL_ROUTE_COUNT: Final[int] = 170
CANONICAL_CLOSED_ROUTER_COUNT: Final[int] = 9
CANONICAL_NET_NEW_SUPPLY_ROUTE_COUNT: Final[int] = 20
CANONICAL_LOCKED_OPTICAL_HTTP_ENDPOINT_COUNT: Final[int] = 11
CANONICAL_SPA_STATIC_MOUNT_OWNER_SHARD: Final[str] = "SW-4"
CANONICAL_SUPPLY_SHARED_KERNEL_BARREL_MODULE_COUNT: Final[int] = 25

CANONICAL_ALLOWED_STATIC_MOUNT_OWNER_SHARDS: Final[tuple[str, ...]] = (
    "SW-0",
    "SW-1",
    "SW-2",
    "SW-3",
    "SW-4",
    "SW-5",
    "SW-6",
)

CANONICAL_FORBIDDEN_OPENAPI_LOOKAROUND_TOKENS: Final[tuple[str, ...]] = (
    "(?=",
    "(?!",
    "(?<=",
    "(?<!",
)

# Runtime-only Wall-1 currency guard admitting RS 485 / RS 232 / RS 422 serial bus identifiers.
# NEVER emit this pattern into OpenAPI JSON Schema `pattern` (run strictly in Pydantic AfterValidator!).
CANONICAL_SUPPLY_WALL1_CURRENCY_RUNTIME_PATTERN: Final[str] = (
    r"(?i)(\bINR\b|\bUSD\b|\bEUR\b|\bGBP\b|\bAED\b"
    r"|\bRs\.\s*[0-9]"
    r"|\bRs\s+(?!(?:485|232|422)\b)[0-9]"
    r"|₹|€|£|\$\s*[0-9])"
)
_WALL1_CURRENCY_RE: Final[re.Pattern[str]] = re.compile(CANONICAL_SUPPLY_WALL1_CURRENCY_RUNTIME_PATTERN)

# Combined OpenAPI meta-coordinate scan regex covering manifest + Wave-3 hb02 [-_] paths,
# operationIds, and Q-SS-59 Bind-Once wire surfaces (incl. stage_w\d+, MANUAL_DESK_5C, get_cluster_c).
CANONICAL_SUPPLY_OPENAPI_META_COORDINATE_PATTERN: Final[str] = (
    r"(?:Q_?SS_?\d+|QSs\d+|MODE_5[ABC]|Mode5[ABC]|MANUAL_DESK_5C|get_cluster_c"
    r"|triage[-_]w5|backfill[-_]and[-_]promote[-_]e2|screen2[-_]sandbox"
    r"|dev55_precedent"
    r"|stage1_|stage2_|Stage1\b|Stage2\b|stage_w\d+|StageW\d+"
    r"|Cluster[ABCD]|Screen\d+|Screen5[A-Z])"
)
_OPENAPI_META_COORDINATE_RE: Final[re.Pattern[str]] = re.compile(
    CANONICAL_SUPPLY_OPENAPI_META_COORDINATE_PATTERN,
    re.ASCII,
)
_OPENAPI_IEEE754_NUMBER_RE: Final[re.Pattern[str]] = re.compile(r'"type"\s*:\s*"number"')

_CONTROL_OR_LINE_SEP_RE: Final[re.Pattern[str]] = re.compile(r"[\x00-\x1f\x7f\xa0\u2028\u2029]")
_CONTROL_OR_LINE_SEP_MULTILINE_RE: Final[re.Pattern[str]] = re.compile(
    r"[\x00-\x08\x0b-\x1f\x7f\xa0\u2028\u2029]"
)
_STRICT_DECIMAL_WIRE_RE: Final[re.Pattern[str]] = re.compile(r"^-?[0-9]+(?:\.[0-9]+)?$")
_SEMVER_RE: Final[re.Pattern[str]] = re.compile(r"^[0-9]+\.[0-9]+\.[0-9]+$")
_ISO_UTC_RE: Final[re.Pattern[str]] = re.compile(
    r"^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,6})?(?:Z|\+00:00)$"
)
_REL_POSIX_PATH_RE: Final[re.Pattern[str]] = re.compile(
    r"^(?:\.adlc/)?[a-zA-Z0-9][a-zA-Z0-9_./-]{0,175}$"
)
_HTTP_ROUTE_PATH_RE: Final[re.Pattern[str]] = re.compile(r"^/api/v1/[a-zA-Z0-9_./{}-]{1,248}$")
_GZIP_SUFFIX_RE: Final[re.Pattern[str]] = re.compile(r"^\.[a-z0-9]{1,12}$")
_GZIP_PREFIX_RE: Final[re.Pattern[str]] = re.compile(r"^/[a-z0-9_./-]{1,127}$")
_GZIP_SUBSTRING_RE: Final[re.Pattern[str]] = re.compile(r"^/[a-z0-9_./-]{2,127}$")
_IDENTIFIER_RE: Final[re.Pattern[str]] = re.compile(r"^[a-zA-Z_][a-zA-Z0-9_]{1,159}$")
_ROUTE_ID_RE: Final[re.Pattern[str]] = re.compile(r"^N(?:0[1-9]|1[0-9]|20)$")

CANONICAL_NET_NEW_SUPPLY_ROUTE_IDS: Final[tuple[str, ...]] = (
    "N01",
    "N02",
    "N03",
    "N04",
    "N05",
    "N06",
    "N07",
    "N08",
    "N09",
    "N10",
    "N11",
    "N12",
    "N13",
    "N14",
    "N15",
    "N16",
    "N17",
    "N18",
    "N19",
    "N20",
)

CANONICAL_COMPANION_DRIVING_PORT_PROTOCOLS: Final[tuple[str, ...]] = (
    "CatalogCompilerExplorerDrivingPort",
    "CatalogIngestionAndOpticalDrivingPort",
    "CohortAndDiscoveryDrivingPort",
    "ProposalTemplateStudioDrivingPort",
)

CANONICAL_EXTENDED_EXISTING_DRIVING_PORTS: Final[tuple[str, ...]] = (
    "CatalogStudioUseCasePort",
    "EpochReleaseUseCasePort",
    "GuildCompilationUseCasePort",
    "TenantGovernanceAndFinOpsUseCasePort",
)

CANONICAL_SUPPLY_BINARY_GET_MEDIA_TYPES: Final[tuple[tuple[str, str], ...]] = (
    ("/api/v1/supply/cache/pages/{unit_sha256}/image.png", "image/png"),
    ("/api/v1/supply/templates/preview/{preview_id}/download/{fmt}", "application/octet-stream"),
    ("/api/v1/supply/templates/preview/{preview_id}/pages/{page_num}.png", "image/png"),
    ("/api/v1/supply/templates/starter/{slot_role}", "application/octet-stream"),
)

CANONICAL_SUPPLY_STREAM_POST_PATHS: Final[tuple[str, ...]] = (
    "/api/v1/supply/templates/upload",
    "/api/v1/supply/uploads/multipart-stream",
)

CANONICAL_SUPPLY_ETAG_304_GET_PATHS: Final[tuple[str, ...]] = (
    "/api/v1/supply/batches/{batch_id}/progress",
    "/api/v1/supply/cache/pages/{unit_sha256}/image.png",
    "/api/v1/supply/cohort/barrier-status",
    "/api/v1/supply/reference-pack/active",
)

CANONICAL_REQUIRED_SUFFIXLESS_GZIP_MARKERS: Final[tuple[str, ...]] = (
    "/api/v1/branding/",
    "/api/v1/supply/templates/starter/",
    "/api/v1/supply/templates/upload",
    "/download/",
)

CANONICAL_LOCKED_OPTICAL_HTTP_ENDPOINTS: Final[tuple[str, ...]] = (
    "GET /api/v1/auth/me",
    "GET /api/v1/supply/artifacts",
    "GET /api/v1/supply/artifacts/{artifact_id}/pages",
    "GET /api/v1/supply/cache/pages/{unit_sha256}/image.png",
    "POST /api/v1/auth/dev-token",
    "POST /api/v1/auth/logout",
    "POST /api/v1/auth/session",
    "POST /api/v1/supply/artifacts/{artifact_id}/extract-optical",
    "POST /api/v1/supply/artifacts/{artifact_id}/unlock-passphrase",
    "POST /api/v1/supply/uploads/check-hashes",
    "POST /api/v1/supply/uploads/multipart-stream",
)


# ---------------------------------------------------------------------------
# 2. Closed Canonical StrEnums (7 Enums — Pure Ubiquitous Language)
# ---------------------------------------------------------------------------


class SupplyWireErrorCode(StrEnum):
    """Fail-closed machine-readable error codes for Supply wire/OpenAPI/Driving-Port contracts."""

    INVALID_INTEGER_OR_BOOL = "INVALID_INTEGER_OR_BOOL"
    INVALID_DECIMAL_WIRE = "INVALID_DECIMAL_WIRE"
    INVALID_STRING_OR_CONTROL_CHAR = "INVALID_STRING_OR_CONTROL_CHAR"
    INVALID_TIMESTAMP_ISO8601 = "INVALID_TIMESTAMP_ISO8601"
    INVALID_POSIX_PATH = "INVALID_POSIX_PATH"
    ROUTE_PARTITION_MISMATCH = "ROUTE_PARTITION_MISMATCH"
    COORDINATE_SLUG_LEAK = "COORDINATE_SLUG_LEAK"
    LOOKAROUND_IN_OPENAPI = "LOOKAROUND_IN_OPENAPI"
    IEEE754_NUMBER_LEAK = "IEEE754_NUMBER_LEAK"
    SPLIT_SCHEMA_LEAK = "SPLIT_SCHEMA_LEAK"
    MISSING_ADDITIONAL_PROPERTIES_FALSE = "MISSING_ADDITIONAL_PROPERTIES_FALSE"
    BINARY_OR_ETAG_DRIFT = "BINARY_OR_ETAG_DRIFT"
    DRIVING_PORT_BYPASS = "DRIVING_PORT_BYPASS"
    GZIP_BYPASS_MISSING = "GZIP_BYPASS_MISSING"
    LOCKED_OPTICAL_HTTP_VIOLATION = "LOCKED_OPTICAL_HTTP_VIOLATION"
    WAL_LSN_OR_ETAG_INVALID = "WAL_LSN_OR_ETAG_INVALID"


class SupplyWireGateVerdict(StrEnum):
    """Binary fail-closed gate verdict for Supply wire/OpenAPI/port/GZip audits."""

    PASS = "PASS"
    FAIL = "FAIL"


class SupplyWireRouterId(StrEnum):
    """Canonical disjoint roster of the 8 Supply routers plus 1 Manual-Draft Bridge router."""

    CATALOG_UPLOAD = "CATALOG_UPLOAD"
    CATALOG_TRIAGE = "CATALOG_TRIAGE"
    CATALOG_COHORT_DISCOVERY = "CATALOG_COHORT_DISCOVERY"
    CATALOG_TEMPLATE = "CATALOG_TEMPLATE"
    CATALOG_COMPILER = "CATALOG_COMPILER"
    CATALOG_GUILD = "CATALOG_GUILD"
    CATALOG_STUDIO = "CATALOG_STUDIO"
    TENANT_GOVERNANCE = "TENANT_GOVERNANCE"
    MANUAL_DRAFT_BRIDGE = "MANUAL_DRAFT_BRIDGE"


class SupplyOpenApiMediaExpectationKind(StrEnum):
    """Canonical OpenAPI 3.1.0 media-type and conditional-GET response classes."""

    BINARY_IMAGE_PNG = "BINARY_IMAGE_PNG"
    BINARY_TEXT_PYTHON = "BINARY_TEXT_PYTHON"
    BINARY_OCTET_STREAM = "BINARY_OCTET_STREAM"
    STREAM_REQUEST_OCTET_STREAM = "STREAM_REQUEST_OCTET_STREAM"
    ETAG_304_JSON = "ETAG_304_JSON"
    ETAG_304_BINARY_PNG = "ETAG_304_BINARY_PNG"


class SupplyDrivingPortOwnershipKind(StrEnum):
    """Classification of Wave-1 Driving-Port closure ownership for each router."""

    NET_NEW_COMPANION_PROTOCOL = "NET_NEW_COMPANION_PROTOCOL"
    EXISTING_PROTOCOL_ADDITIVE_METHODS = "EXISTING_PROTOCOL_ADDITIVE_METHODS"
    EXISTING_PROTOCOL_EXTENDED_PRIOR_TURN = "EXISTING_PROTOCOL_EXTENDED_PRIOR_TURN"
    BRIDGE_DELEGATED_EXISTING_PROTOCOL = "BRIDGE_DELEGATED_EXISTING_PROTOCOL"


class SupplyStreamGzipBypassReason(StrEnum):
    """Deterministic classification of why ASGI GZip middleware bypasses or compresses a path."""

    PRECOMPRESSED_SUFFIX = "PRECOMPRESSED_SUFFIX"
    EXACT_ROUTE_PREFIX = "EXACT_ROUTE_PREFIX"
    PATH_SUBSTRING_SEGMENT = "PATH_SUBSTRING_SEGMENT"
    TEXT_OR_JSON_COMPRESSIBLE = "TEXT_OR_JSON_COMPRESSIBLE"


class SupplyWireHttpMethod(StrEnum):
    """Allowed HTTP methods across the 125 Supply+Bridge operations."""

    GET = "GET"
    POST = "POST"


# ---------------------------------------------------------------------------
# 3. Domain Exception Hierarchy (4 Typed Exceptions)
# ---------------------------------------------------------------------------


class SupplyWireContractError(ValueError):
    """Base fail-closed Ring-0 contract violation for Supply HTTP wire and OpenAPI lockstep."""

    def __init__(self, error_code: SupplyWireErrorCode, message: str) -> None:
        if not isinstance(error_code, SupplyWireErrorCode):
            raise TypeError("error_code must be a SupplyWireErrorCode instance.")
        self.error_code: Final[SupplyWireErrorCode] = error_code
        super().__init__(f"[{error_code.value}] {message}")


class SupplyOpenApiInvariantError(SupplyWireContractError):
    """Raised when an OpenAPI 3.1.0 audit specification or report violates structural invariants."""


class SupplyDrivingPortClosureError(SupplyWireContractError):
    """Raised when Driving-Port closure input or report violates hexagonal invariance."""


class SupplyStreamGzipPolicyError(SupplyWireContractError):
    """Raised when GZip bypass rules, ETag normalization, or static mount policies are malformed."""


# ---------------------------------------------------------------------------
# 4. Strict Primitive, Path & Timestamp Validators (Private Helpers)
# ---------------------------------------------------------------------------


def _require_strict_int(
    value: object,
    *,
    field_name: str,
    minimum: int = 0,
    maximum: int = PG_BIGINT_MAX,
    err_cls: type[SupplyWireContractError] = SupplyWireContractError,
) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise err_cls(
            SupplyWireErrorCode.INVALID_INTEGER_OR_BOOL,
            f"{field_name} must be a strict non-bool int.",
        )
    if value < minimum or value > maximum:
        raise err_cls(
            SupplyWireErrorCode.INVALID_INTEGER_OR_BOOL,
            f"{field_name}={value} outside [{minimum}, {maximum}].",
        )
    return value


def _require_strict_bool(
    value: object,
    *,
    field_name: str,
    err_cls: type[SupplyWireContractError] = SupplyWireContractError,
) -> bool:
    if not isinstance(value, bool):
        raise err_cls(
            SupplyWireErrorCode.INVALID_INTEGER_OR_BOOL,
            f"{field_name} must be a strict bool.",
        )
    return value


def _require_clean_str(
    value: object,
    *,
    field_name: str,
    min_len: int = 1,
    max_len: int = 256,
    err_cls: type[SupplyWireContractError] = SupplyWireContractError,
) -> str:
    if not isinstance(value, str):
        raise err_cls(
            SupplyWireErrorCode.INVALID_STRING_OR_CONTROL_CHAR,
            f"{field_name} must be a str.",
        )
    if _CONTROL_OR_LINE_SEP_RE.search(value) is not None:
        raise err_cls(
            SupplyWireErrorCode.INVALID_STRING_OR_CONTROL_CHAR,
            f"{field_name} contains forbidden control or line-separator characters.",
        )
    if len(value) < min_len or len(value) > max_len or value != value.strip():
        raise err_cls(
            SupplyWireErrorCode.INVALID_STRING_OR_CONTROL_CHAR,
            f"{field_name} violates trimmed length bounds [{min_len}, {max_len}].",
        )
    return value


def _require_utc_iso_timestamp(
    value: object,
    *,
    field_name: str,
    err_cls: type[SupplyWireContractError] = SupplyWireContractError,
) -> str:
    cleaned = _require_clean_str(value, field_name=field_name, min_len=20, max_len=40, err_cls=err_cls)
    if _ISO_UTC_RE.fullmatch(cleaned) is None:
        raise err_cls(
            SupplyWireErrorCode.INVALID_TIMESTAMP_ISO8601,
            f"{field_name} must be an ISO-8601 UTC timestamp.",
        )
    try:
        parsed = datetime.fromisoformat(cleaned)
    except ValueError as exc:
        raise err_cls(
            SupplyWireErrorCode.INVALID_TIMESTAMP_ISO8601,
            f"{field_name} is not a valid calendar date-time: {exc}",
        ) from exc
    if parsed.tzinfo is None or parsed.utcoffset() != timedelta(0):
        raise err_cls(
            SupplyWireErrorCode.INVALID_TIMESTAMP_ISO8601,
            f"{field_name} must have explicit UTC (+00:00 / Z) offset.",
        )
    return cleaned


def _require_rel_posix_path(
    value: object,
    *,
    field_name: str,
    err_cls: type[SupplyWireContractError] = SupplyWireContractError,
) -> str:
    cleaned = _require_clean_str(
        value, field_name=field_name, min_len=1, max_len=MAX_REL_POSIX_PATH_LEN, err_cls=err_cls
    )
    if (
        cleaned.startswith("/")
        or cleaned.endswith("/")
        or "//" in cleaned
        or "\\" in cleaned
        or _REL_POSIX_PATH_RE.fullmatch(cleaned) is None
    ):
        raise err_cls(
            SupplyWireErrorCode.INVALID_POSIX_PATH,
            f"{field_name} is not a safe relative POSIX path: {cleaned!r}",
        )
    segments = cleaned.split("/")
    if any(seg in ("", ".", "..") for seg in segments):
        raise err_cls(
            SupplyWireErrorCode.INVALID_POSIX_PATH,
            f"{field_name} contains forbidden traversal segment: {cleaned!r}",
        )
    return cleaned


def _require_http_route_path(
    value: object,
    *,
    field_name: str,
    err_cls: type[SupplyWireContractError] = SupplyWireContractError,
) -> str:
    cleaned = _require_clean_str(
        value, field_name=field_name, min_len=9, max_len=MAX_HTTP_ROUTE_PATH_LEN, err_cls=err_cls
    )
    if (
        cleaned.endswith("/")
        or "//" in cleaned
        or "\\" in cleaned
        or _HTTP_ROUTE_PATH_RE.fullmatch(cleaned) is None
    ):
        raise err_cls(
            SupplyWireErrorCode.INVALID_POSIX_PATH,
            f"{field_name} is not a canonical /api/v1/* HTTP route path: {cleaned!r}",
        )
    segments = cleaned.split("/")[1:]
    if any(seg in ("", ".", "..") for seg in segments):
        raise err_cls(
            SupplyWireErrorCode.INVALID_POSIX_PATH,
            f"{field_name} contains forbidden route traversal segment: {cleaned!r}",
        )
    return cleaned


def _require_sorted_unique_str_tuple(
    value: object,
    *,
    field_name: str,
    item_validator: str = "clean",
    max_item_len: int = 256,
    err_cls: type[SupplyWireContractError] = SupplyWireContractError,
) -> tuple[str, ...]:
    if not isinstance(value, tuple):
        raise err_cls(
            SupplyWireErrorCode.INVALID_STRING_OR_CONTROL_CHAR,
            f"{field_name} must be an immutable tuple.",
        )
    validated: list[str] = []
    for idx, item in enumerate(value):
        sub_name = f"{field_name}[{idx}]"
        if item_validator == "rel_posix":
            validated.append(_require_rel_posix_path(item, field_name=sub_name, err_cls=err_cls))
        elif item_validator == "http_route":
            validated.append(_require_http_route_path(item, field_name=sub_name, err_cls=err_cls))
        elif item_validator == "identifier":
            s = _require_clean_str(item, field_name=sub_name, min_len=2, max_len=160, err_cls=err_cls)
            if _IDENTIFIER_RE.fullmatch(s) is None:
                raise err_cls(
                    SupplyWireErrorCode.INVALID_STRING_OR_CONTROL_CHAR,
                    f"{sub_name} must be a valid Python identifier: {s!r}",
                )
            validated.append(s)
        elif item_validator == "route_id":
            s = _require_clean_str(item, field_name=sub_name, min_len=3, max_len=3, err_cls=err_cls)
            if _ROUTE_ID_RE.fullmatch(s) is None:
                raise err_cls(
                    SupplyWireErrorCode.ROUTE_PARTITION_MISMATCH,
                    f"{sub_name} must match N01..N20: {s!r}",
                )
            validated.append(s)
        else:
            validated.append(
                _require_clean_str(item, field_name=sub_name, min_len=1, max_len=max_item_len, err_cls=err_cls)
            )
    if tuple(sorted(set(validated))) != tuple(validated):
        raise err_cls(
            SupplyWireErrorCode.INVALID_STRING_OR_CONTROL_CHAR,
            f"{field_name} must be strictly ascending unique ASCII order.",
        )
    return tuple(validated)


def _count_covered_suffixless_families(paths: tuple[str, ...]) -> int:
    lowered = tuple(p.lower() for p in paths)
    covered = 0
    for marker in CANONICAL_REQUIRED_SUFFIXLESS_GZIP_MARKERS:
        if marker == "/download/":
            if any(marker in p for p in lowered):
                covered += 1
        elif any(p.startswith(marker) for p in lowered):
            covered += 1
    return covered


# ---------------------------------------------------------------------------
# 5. Deeply Immutable Frozen Ring-0 Value Records (9 Dataclasses)
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class SupplyWireRouterQuotaSpec:
    """Exact per-router route arithmetic & Driving-Port ownership specification (`PRE-ARB-S5-01`)."""

    router_id: SupplyWireRouterId
    module_relpath: str
    live_get_count: int
    live_post_count: int
    retired_or_relocated_get_count: int
    retired_or_relocated_post_count: int
    renamed_in_place_count: int
    net_new_get_count: int
    net_new_post_count: int
    target_get_count: int
    target_post_count: int
    driving_port_protocol_name: str
    driving_port_ownership_kind: SupplyDrivingPortOwnershipKind

    def __post_init__(self) -> None:
        if not isinstance(self.router_id, SupplyWireRouterId):
            raise SupplyWireContractError(
                SupplyWireErrorCode.ROUTE_PARTITION_MISMATCH,
                "router_id must be a SupplyWireRouterId.",
            )
        if not isinstance(self.driving_port_ownership_kind, SupplyDrivingPortOwnershipKind):
            raise SupplyWireContractError(
                SupplyWireErrorCode.DRIVING_PORT_BYPASS,
                "driving_port_ownership_kind must be a SupplyDrivingPortOwnershipKind.",
            )
        _require_rel_posix_path(self.module_relpath, field_name="module_relpath")
        proto = _require_clean_str(self.driving_port_protocol_name, field_name="driving_port_protocol_name", max_len=160)
        if _IDENTIFIER_RE.fullmatch(proto) is None:
            raise SupplyWireContractError(
                SupplyWireErrorCode.DRIVING_PORT_BYPASS,
                f"Invalid driving_port_protocol_name: {proto!r}",
            )
        lg = _require_strict_int(self.live_get_count, field_name="live_get_count", maximum=256)
        lp = _require_strict_int(self.live_post_count, field_name="live_post_count", maximum=256)
        rg = _require_strict_int(self.retired_or_relocated_get_count, field_name="retired_or_relocated_get_count", maximum=256)
        rp = _require_strict_int(self.retired_or_relocated_post_count, field_name="retired_or_relocated_post_count", maximum=256)
        _require_strict_int(self.renamed_in_place_count, field_name="renamed_in_place_count", maximum=256)
        ng = _require_strict_int(self.net_new_get_count, field_name="net_new_get_count", maximum=256)
        np = _require_strict_int(self.net_new_post_count, field_name="net_new_post_count", maximum=256)
        tg = _require_strict_int(self.target_get_count, field_name="target_get_count", maximum=256)
        tp = _require_strict_int(self.target_post_count, field_name="target_post_count", maximum=256)
        if rg > lg or rp > lp:
            raise SupplyWireContractError(
                SupplyWireErrorCode.ROUTE_PARTITION_MISMATCH,
                f"Router {self.router_id.value} retired/relocated count cannot exceed live count.",
            )
        if lg - rg + ng != tg or lp - rp + np != tp:
            raise SupplyWireContractError(
                SupplyWireErrorCode.ROUTE_PARTITION_MISMATCH,
                f"Router {self.router_id.value} route arithmetic mismatch.",
            )

    @property
    def target_total_count(self) -> int:
        return self.target_get_count + self.target_post_count


@dataclass(frozen=True, slots=True)
class SupplyWireRouteRenameSpec:
    """Canonical specification for a coordinate URL slug or operationId rename (`PRE-ARB-S5-02`)."""

    router_id: SupplyWireRouterId
    http_method: SupplyWireHttpMethod
    legacy_path: str
    canonical_path: str
    legacy_operation_id: str
    canonical_operation_id: str

    def __post_init__(self) -> None:
        if not isinstance(self.router_id, SupplyWireRouterId):
            raise SupplyWireContractError(
                SupplyWireErrorCode.COORDINATE_SLUG_LEAK, "router_id must be a SupplyWireRouterId."
            )
        if not isinstance(self.http_method, SupplyWireHttpMethod):
            raise SupplyWireContractError(
                SupplyWireErrorCode.COORDINATE_SLUG_LEAK, "http_method must be a SupplyWireHttpMethod."
            )
        leg_p = _require_http_route_path(self.legacy_path, field_name="legacy_path")
        canon_p = _require_http_route_path(self.canonical_path, field_name="canonical_path")
        leg_op = _require_clean_str(self.legacy_operation_id, field_name="legacy_operation_id", min_len=2, max_len=160)
        if _IDENTIFIER_RE.fullmatch(leg_op) is None:
            raise SupplyWireContractError(
                SupplyWireErrorCode.COORDINATE_SLUG_LEAK,
                f"legacy_operation_id must be a valid identifier: {leg_op!r}",
            )
        canon_op = _require_clean_str(self.canonical_operation_id, field_name="canonical_operation_id", min_len=2, max_len=160)
        if _IDENTIFIER_RE.fullmatch(canon_op) is None:
            raise SupplyWireContractError(
                SupplyWireErrorCode.COORDINATE_SLUG_LEAK,
                f"canonical_operation_id must be a valid identifier: {canon_op!r}",
            )
        if leg_p == canon_p and leg_op == canon_op:
            raise SupplyWireContractError(
                SupplyWireErrorCode.COORDINATE_SLUG_LEAK,
                "Route rename spec cannot be a no-op (path or operation_id must change).",
            )
        if _OPENAPI_META_COORDINATE_RE.search(canon_p) or _OPENAPI_META_COORDINATE_RE.search(canon_op):
            raise SupplyWireContractError(
                SupplyWireErrorCode.COORDINATE_SLUG_LEAK,
                f"Canonical rename still leaks meta-coordinate token: {canon_p!r} / {canon_op!r}",
            )


@dataclass(frozen=True, slots=True)
class SupplyWireFieldAntiCorruptionSpec:
    """Anti-corruption mapping renaming meta-coordinate wire fields while preserving sealed SQL."""

    wire_model_name: str
    legacy_field_name: str
    canonical_wire_field_name: str
    internal_persisted_column_name: str
    preserves_sealed_history_and_demand: bool

    def __post_init__(self) -> None:
        for fname, val in (
            ("wire_model_name", self.wire_model_name),
            ("legacy_field_name", self.legacy_field_name),
            ("canonical_wire_field_name", self.canonical_wire_field_name),
            ("internal_persisted_column_name", self.internal_persisted_column_name),
        ):
            s = _require_clean_str(val, field_name=fname, min_len=2, max_len=160)
            if _IDENTIFIER_RE.fullmatch(s) is None:
                raise SupplyWireContractError(
                    SupplyWireErrorCode.COORDINATE_SLUG_LEAK, f"{fname} must be a valid identifier."
                )
        if self.legacy_field_name == self.canonical_wire_field_name:
            raise SupplyWireContractError(
                SupplyWireErrorCode.COORDINATE_SLUG_LEAK,
                "Wire field anti-corruption spec cannot be a no-op.",
            )
        if _OPENAPI_META_COORDINATE_RE.search(self.canonical_wire_field_name):
            raise SupplyWireContractError(
                SupplyWireErrorCode.COORDINATE_SLUG_LEAK,
                f"canonical_wire_field_name leaks meta-coordinate: {self.canonical_wire_field_name!r}",
            )
        _require_strict_bool(
            self.preserves_sealed_history_and_demand,
            field_name="preserves_sealed_history_and_demand",
        )


@dataclass(frozen=True, slots=True)
class SupplyOpenApiOperationAuditInput:
    """Normalized operation record extracted from an OpenAPI 3.1.0 document for pure Ring-0 auditing."""

    router_id: SupplyWireRouterId
    http_method: SupplyWireHttpMethod
    path: str
    operation_id: str
    has_response_model: bool
    has_304_response: bool
    response_media_types: tuple[str, ...]
    request_body_media_types: tuple[str, ...]
    request_schema_additional_properties_false: bool

    def __post_init__(self) -> None:
        if not isinstance(self.router_id, SupplyWireRouterId):
            raise SupplyOpenApiInvariantError(
                SupplyWireErrorCode.ROUTE_PARTITION_MISMATCH, "router_id must be SupplyWireRouterId."
            )
        if not isinstance(self.http_method, SupplyWireHttpMethod):
            raise SupplyOpenApiInvariantError(
                SupplyWireErrorCode.ROUTE_PARTITION_MISMATCH, "http_method must be SupplyWireHttpMethod."
            )
        _require_http_route_path(self.path, field_name="path", err_cls=SupplyOpenApiInvariantError)
        op_id = _require_clean_str(
            self.operation_id, field_name="operation_id", min_len=2, max_len=160, err_cls=SupplyOpenApiInvariantError
        )
        if _IDENTIFIER_RE.fullmatch(op_id) is None:
            raise SupplyOpenApiInvariantError(
                SupplyWireErrorCode.INVALID_STRING_OR_CONTROL_CHAR,
                f"operation_id must be a valid identifier: {op_id!r}",
            )
        _require_strict_bool(self.has_response_model, field_name="has_response_model", err_cls=SupplyOpenApiInvariantError)
        _require_strict_bool(self.has_304_response, field_name="has_304_response", err_cls=SupplyOpenApiInvariantError)
        _require_sorted_unique_str_tuple(
            self.response_media_types, field_name="response_media_types", err_cls=SupplyOpenApiInvariantError
        )
        _require_sorted_unique_str_tuple(
            self.request_body_media_types, field_name="request_body_media_types", err_cls=SupplyOpenApiInvariantError
        )
        _require_strict_bool(
            self.request_schema_additional_properties_false,
            field_name="request_schema_additional_properties_false",
            err_cls=SupplyOpenApiInvariantError,
        )


@dataclass(frozen=True, slots=True)
class SupplyOpenApiLockstepAuditReport:
    """1:1 Draft 2020-12 JSON Schema bijection report for `tools/export_supply_openapi.py --check`."""

    openapi_version: str
    audited_at_utc_iso: str
    supply_router_op_count: int
    supply_get_op_count: int
    supply_post_op_count: int
    manual_draft_bridge_op_count: int
    manual_draft_bridge_get_op_count: int
    manual_draft_bridge_post_op_count: int
    total_exported_op_count: int
    input_output_split_schema_count: int
    ieee754_number_leak_count: int
    lookaround_pattern_leak_count: int
    missing_additional_properties_false_count: int
    missing_response_model_count: int
    cross_plane_prefix_violation_count: int
    meta_coordinate_leak_tokens: tuple[str, ...]
    missing_etag_304_paths: tuple[str, ...]
    binary_media_drift_paths: tuple[str, ...]
    missing_stream_request_body_paths: tuple[str, ...]
    verdict: SupplyWireGateVerdict

    def __post_init__(self) -> None:
        ver = _require_clean_str(
            self.openapi_version, field_name="openapi_version", min_len=5, max_len=16, err_cls=SupplyOpenApiInvariantError
        )
        if _SEMVER_RE.fullmatch(ver) is None:
            raise SupplyOpenApiInvariantError(
                SupplyWireErrorCode.ROUTE_PARTITION_MISMATCH,
                f"openapi_version must match semver X.Y.Z: {ver!r}",
            )
        _require_utc_iso_timestamp(
            self.audited_at_utc_iso, field_name="audited_at_utc_iso", err_cls=SupplyOpenApiInvariantError
        )
        s_ops = _require_strict_int(self.supply_router_op_count, field_name="supply_router_op_count", maximum=1024, err_cls=SupplyOpenApiInvariantError)
        s_get = _require_strict_int(self.supply_get_op_count, field_name="supply_get_op_count", maximum=1024, err_cls=SupplyOpenApiInvariantError)
        s_post = _require_strict_int(self.supply_post_op_count, field_name="supply_post_op_count", maximum=1024, err_cls=SupplyOpenApiInvariantError)
        b_ops = _require_strict_int(self.manual_draft_bridge_op_count, field_name="manual_draft_bridge_op_count", maximum=64, err_cls=SupplyOpenApiInvariantError)
        b_get = _require_strict_int(self.manual_draft_bridge_get_op_count, field_name="manual_draft_bridge_get_op_count", maximum=64, err_cls=SupplyOpenApiInvariantError)
        b_post = _require_strict_int(self.manual_draft_bridge_post_op_count, field_name="manual_draft_bridge_post_op_count", maximum=64, err_cls=SupplyOpenApiInvariantError)
        t_ops = _require_strict_int(self.total_exported_op_count, field_name="total_exported_op_count", maximum=1088, err_cls=SupplyOpenApiInvariantError)
        splits = _require_strict_int(self.input_output_split_schema_count, field_name="input_output_split_schema_count", maximum=1024, err_cls=SupplyOpenApiInvariantError)
        nums = _require_strict_int(self.ieee754_number_leak_count, field_name="ieee754_number_leak_count", maximum=10000, err_cls=SupplyOpenApiInvariantError)
        looks = _require_strict_int(self.lookaround_pattern_leak_count, field_name="lookaround_pattern_leak_count", maximum=10000, err_cls=SupplyOpenApiInvariantError)
        no_ap = _require_strict_int(self.missing_additional_properties_false_count, field_name="missing_additional_properties_false_count", maximum=1088, err_cls=SupplyOpenApiInvariantError)
        no_rm = _require_strict_int(self.missing_response_model_count, field_name="missing_response_model_count", maximum=1088, err_cls=SupplyOpenApiInvariantError)
        pfx_v = _require_strict_int(self.cross_plane_prefix_violation_count, field_name="cross_plane_prefix_violation_count", maximum=1088, err_cls=SupplyOpenApiInvariantError)
        meta_toks = _require_sorted_unique_str_tuple(
            self.meta_coordinate_leak_tokens,
            field_name="meta_coordinate_leak_tokens",
            max_item_len=128,
            err_cls=SupplyOpenApiInvariantError,
        )
        miss_304 = _require_sorted_unique_str_tuple(
            self.missing_etag_304_paths,
            field_name="missing_etag_304_paths",
            item_validator="http_route",
            err_cls=SupplyOpenApiInvariantError,
        )
        bin_drift = _require_sorted_unique_str_tuple(
            self.binary_media_drift_paths,
            field_name="binary_media_drift_paths",
            item_validator="http_route",
            err_cls=SupplyOpenApiInvariantError,
        )
        miss_stream = _require_sorted_unique_str_tuple(
            self.missing_stream_request_body_paths,
            field_name="missing_stream_request_body_paths",
            item_validator="http_route",
            err_cls=SupplyOpenApiInvariantError,
        )
        if not isinstance(self.verdict, SupplyWireGateVerdict):
            raise SupplyOpenApiInvariantError(
                SupplyWireErrorCode.ROUTE_PARTITION_MISMATCH, "verdict must be SupplyWireGateVerdict."
            )
        if s_get + s_post != s_ops or b_get + b_post != b_ops or s_ops + b_ops != t_ops:
            raise SupplyOpenApiInvariantError(
                SupplyWireErrorCode.ROUTE_PARTITION_MISMATCH,
                "OpenAPI operation partition arithmetic mismatch.",
            )
        if no_rm > t_ops or pfx_v > t_ops or no_ap > t_ops:
            raise SupplyOpenApiInvariantError(
                SupplyWireErrorCode.ROUTE_PARTITION_MISMATCH,
                "Per-operation violation count cannot exceed total_exported_op_count.",
            )
        expected_pass = (
            ver == CANONICAL_OPENAPI_VERSION
            and s_ops == CANONICAL_SUPPLY_OP_COUNT
            and s_get == CANONICAL_SUPPLY_GET_COUNT
            and s_post == CANONICAL_SUPPLY_POST_COUNT
            and b_ops == CANONICAL_MANUAL_DRAFT_BRIDGE_OP_COUNT
            and b_get == CANONICAL_MANUAL_DRAFT_BRIDGE_GET_COUNT
            and b_post == CANONICAL_MANUAL_DRAFT_BRIDGE_POST_COUNT
            and t_ops == CANONICAL_COMBINED_OPENAPI_OP_COUNT
            and splits == 0
            and nums == 0
            and looks == 0
            and no_ap == 0
            and no_rm == 0
            and pfx_v == 0
            and len(meta_toks) == 0
            and len(miss_304) == 0
            and len(bin_drift) == 0
            and len(miss_stream) == 0
        )
        if expected_pass and self.verdict is not SupplyWireGateVerdict.PASS:
            raise SupplyOpenApiInvariantError(
                SupplyWireErrorCode.ROUTE_PARTITION_MISMATCH,
                "All OpenAPI invariants passed; verdict must be PASS.",
            )
        if not expected_pass and self.verdict is SupplyWireGateVerdict.PASS:
            raise SupplyOpenApiInvariantError(
                SupplyWireErrorCode.ROUTE_PARTITION_MISMATCH,
                "OpenAPI invariant violation detected; verdict cannot be PASS.",
            )


@dataclass(frozen=True, slots=True)
class SupplyDrivingPortClosureInput:
    """Per-router AST audit input verifying 9/9 Driving-Port closure and detox purity."""

    router_id: SupplyWireRouterId
    router_relpath: str
    imported_driving_ports: tuple[str, ...]
    imported_driven_ports: tuple[str, ...]
    direct_pg_pool_call_count: int
    app_state_fn_hook_count: int
    getattr_call_count: int
    maybe_await_count: int
    banned_del_count: int
    preserved_passphrase_wipe_del_count: int
    stratum_beta_default_literal_count: int
    quotes_route_literal_count: int
    implemented_net_new_route_ids: tuple[str, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.router_id, SupplyWireRouterId):
            raise SupplyDrivingPortClosureError(
                SupplyWireErrorCode.DRIVING_PORT_BYPASS, "router_id must be SupplyWireRouterId."
            )
        _require_rel_posix_path(self.router_relpath, field_name="router_relpath", err_cls=SupplyDrivingPortClosureError)
        _require_sorted_unique_str_tuple(
            self.imported_driving_ports,
            field_name="imported_driving_ports",
            item_validator="identifier",
            err_cls=SupplyDrivingPortClosureError,
        )
        _require_sorted_unique_str_tuple(
            self.imported_driven_ports,
            field_name="imported_driven_ports",
            item_validator="identifier",
            err_cls=SupplyDrivingPortClosureError,
        )
        for fname, val in (
            ("direct_pg_pool_call_count", self.direct_pg_pool_call_count),
            ("app_state_fn_hook_count", self.app_state_fn_hook_count),
            ("getattr_call_count", self.getattr_call_count),
            ("maybe_await_count", self.maybe_await_count),
            ("banned_del_count", self.banned_del_count),
            ("preserved_passphrase_wipe_del_count", self.preserved_passphrase_wipe_del_count),
            ("stratum_beta_default_literal_count", self.stratum_beta_default_literal_count),
            ("quotes_route_literal_count", self.quotes_route_literal_count),
        ):
            _require_strict_int(val, field_name=fname, maximum=1024, err_cls=SupplyDrivingPortClosureError)
        _require_sorted_unique_str_tuple(
            self.implemented_net_new_route_ids,
            field_name="implemented_net_new_route_ids",
            item_validator="route_id",
            err_cls=SupplyDrivingPortClosureError,
        )


@dataclass(frozen=True, slots=True)
class SupplyDrivingPortClosureReport:
    """1:1 Draft 2020-12 JSON Schema bijection report proving 9/9 Driving-Port closure."""

    audited_at_utc_iso: str
    closed_router_count: int
    expected_router_count: int
    net_new_companion_protocols_declared: tuple[str, ...]
    extended_existing_protocols_verified: tuple[str, ...]
    covered_net_new_route_count: int
    expected_net_new_route_count: int
    driven_port_leak_routers: tuple[str, ...]
    catalog_studio_quotes_literal_count: int
    manual_draft_bridge_route_count: int
    residual_detox_defect_count: int
    verdict: SupplyWireGateVerdict

    def __post_init__(self) -> None:
        _require_utc_iso_timestamp(
            self.audited_at_utc_iso, field_name="audited_at_utc_iso", err_cls=SupplyDrivingPortClosureError
        )
        closed_n = _require_strict_int(self.closed_router_count, field_name="closed_router_count", maximum=64, err_cls=SupplyDrivingPortClosureError)
        exp_n = _require_strict_int(self.expected_router_count, field_name="expected_router_count", minimum=1, maximum=64, err_cls=SupplyDrivingPortClosureError)
        if closed_n > exp_n:
            raise SupplyDrivingPortClosureError(
                SupplyWireErrorCode.DRIVING_PORT_BYPASS,
                "closed_router_count cannot exceed expected_router_count.",
            )
        comp = _require_sorted_unique_str_tuple(
            self.net_new_companion_protocols_declared,
            field_name="net_new_companion_protocols_declared",
            item_validator="identifier",
            err_cls=SupplyDrivingPortClosureError,
        )
        ext = _require_sorted_unique_str_tuple(
            self.extended_existing_protocols_verified,
            field_name="extended_existing_protocols_verified",
            item_validator="identifier",
            err_cls=SupplyDrivingPortClosureError,
        )
        cov_new = _require_strict_int(self.covered_net_new_route_count, field_name="covered_net_new_route_count", maximum=256, err_cls=SupplyDrivingPortClosureError)
        exp_new = _require_strict_int(self.expected_net_new_route_count, field_name="expected_net_new_route_count", minimum=1, maximum=256, err_cls=SupplyDrivingPortClosureError)
        if cov_new > exp_new:
            raise SupplyDrivingPortClosureError(
                SupplyWireErrorCode.ROUTE_PARTITION_MISMATCH,
                "covered_net_new_route_count cannot exceed expected_net_new_route_count.",
            )
        leaks = _require_sorted_unique_str_tuple(
            self.driven_port_leak_routers,
            field_name="driven_port_leak_routers",
            item_validator="rel_posix",
            err_cls=SupplyDrivingPortClosureError,
        )
        studio_q = _require_strict_int(self.catalog_studio_quotes_literal_count, field_name="catalog_studio_quotes_literal_count", maximum=1024, err_cls=SupplyDrivingPortClosureError)
        bridge_n = _require_strict_int(self.manual_draft_bridge_route_count, field_name="manual_draft_bridge_route_count", maximum=64, err_cls=SupplyDrivingPortClosureError)
        detox_n = _require_strict_int(self.residual_detox_defect_count, field_name="residual_detox_defect_count", maximum=65536, err_cls=SupplyDrivingPortClosureError)
        if not isinstance(self.verdict, SupplyWireGateVerdict):
            raise SupplyDrivingPortClosureError(
                SupplyWireErrorCode.DRIVING_PORT_BYPASS, "verdict must be SupplyWireGateVerdict."
            )
        expected_pass = (
            closed_n == CANONICAL_CLOSED_ROUTER_COUNT
            and exp_n == CANONICAL_CLOSED_ROUTER_COUNT
            and comp == CANONICAL_COMPANION_DRIVING_PORT_PROTOCOLS
            and ext == CANONICAL_EXTENDED_EXISTING_DRIVING_PORTS
            and cov_new == CANONICAL_NET_NEW_SUPPLY_ROUTE_COUNT
            and exp_new == CANONICAL_NET_NEW_SUPPLY_ROUTE_COUNT
            and len(leaks) == 0
            and studio_q == 0
            and bridge_n == CANONICAL_MANUAL_DRAFT_BRIDGE_OP_COUNT
            and detox_n == 0
        )
        if expected_pass and self.verdict is not SupplyWireGateVerdict.PASS:
            raise SupplyDrivingPortClosureError(
                SupplyWireErrorCode.DRIVING_PORT_BYPASS,
                "All Driving-Port closure invariants passed; verdict must be PASS.",
            )
        if not expected_pass and self.verdict is SupplyWireGateVerdict.PASS:
            raise SupplyDrivingPortClosureError(
                SupplyWireErrorCode.DRIVING_PORT_BYPASS,
                "Driving-Port closure defect detected; verdict cannot be PASS.",
            )


@dataclass(frozen=True, slots=True)
class SupplyStreamGzipRouteSpec:
    """Declarative suffix-less GZip bypass and `/favicon.svg` CSP sandbox specification (`SLM-84`)."""

    precompressed_binary_suffixes: tuple[str, ...]
    exact_bypass_prefixes: tuple[str, ...]
    bypass_path_substrings: tuple[str, ...]
    dead_local_suffix_constant_removed: bool
    favicon_svg_csp_sandbox_enabled: bool

    def __post_init__(self) -> None:
        sufs = _require_sorted_unique_str_tuple(
            self.precompressed_binary_suffixes,
            field_name="precompressed_binary_suffixes",
            err_cls=SupplyStreamGzipPolicyError,
        )
        if not sufs or any(_GZIP_SUFFIX_RE.fullmatch(s) is None for s in sufs):
            raise SupplyStreamGzipPolicyError(
                SupplyWireErrorCode.GZIP_BYPASS_MISSING,
                "precompressed_binary_suffixes must be non-empty lowercase .ext tokens.",
            )
        prefs = _require_sorted_unique_str_tuple(
            self.exact_bypass_prefixes,
            field_name="exact_bypass_prefixes",
            err_cls=SupplyStreamGzipPolicyError,
        )
        if not prefs or any(
            _GZIP_PREFIX_RE.fullmatch(p) is None
            or "//" in p
            or ".." in p
            or "\\" in p
            or any(seg in (".", "..") for seg in p.strip("/").split("/"))
            for p in prefs
        ):
            raise SupplyStreamGzipPolicyError(
                SupplyWireErrorCode.GZIP_BYPASS_MISSING,
                "exact_bypass_prefixes must be non-empty lowercase non-root traversal-free /prefixes.",
            )
        subs = _require_sorted_unique_str_tuple(
            self.bypass_path_substrings,
            field_name="bypass_path_substrings",
            err_cls=SupplyStreamGzipPolicyError,
        )
        if not subs or any(
            _GZIP_SUBSTRING_RE.fullmatch(s) is None
            or "//" in s
            or ".." in s
            or "\\" in s
            or any(seg in (".", "..") for seg in s.strip("/").split("/"))
            for s in subs
        ):
            raise SupplyStreamGzipPolicyError(
                SupplyWireErrorCode.GZIP_BYPASS_MISSING,
                "bypass_path_substrings must be non-empty lowercase leading-slash path substrings (len >= 3, no traversal).",
            )
        _require_strict_bool(
            self.dead_local_suffix_constant_removed,
            field_name="dead_local_suffix_constant_removed",
            err_cls=SupplyStreamGzipPolicyError,
        )
        _require_strict_bool(
            self.favicon_svg_csp_sandbox_enabled,
            field_name="favicon_svg_csp_sandbox_enabled",
            err_cls=SupplyStreamGzipPolicyError,
        )


@dataclass(frozen=True, slots=True)
class SupplyStreamGzipAndEtagAuditReceipt:
    """1:1 Draft 2020-12 JSON Schema bijection receipt for suffix-less GZip, ETag & optical HTTP locks."""

    audited_at_utc_iso: str
    spa_static_mount_owner_shard: str
    evaluated_path_count: int
    bypassed_binary_or_stream_paths: tuple[str, ...]
    double_compressed_defect_paths: tuple[str, ...]
    mandatory_suffixless_families_covered_count: int
    dead_suffix_tuple_removed: bool
    favicon_svg_csp_sandbox_enabled: bool
    weak_etag_w_prefix_normalized: bool
    barrier_status_304_enabled: bool
    locked_optical_http_endpoint_count: int
    verdict: SupplyWireGateVerdict

    def __post_init__(self) -> None:
        _require_utc_iso_timestamp(
            self.audited_at_utc_iso, field_name="audited_at_utc_iso", err_cls=SupplyStreamGzipPolicyError
        )
        owner = _require_clean_str(
            self.spa_static_mount_owner_shard,
            field_name="spa_static_mount_owner_shard",
            min_len=4,
            max_len=4,
            err_cls=SupplyStreamGzipPolicyError,
        )
        if owner not in CANONICAL_ALLOWED_STATIC_MOUNT_OWNER_SHARDS:
            raise SupplyStreamGzipPolicyError(
                SupplyWireErrorCode.GZIP_BYPASS_MISSING,
                f"spa_static_mount_owner_shard must be one of {CANONICAL_ALLOWED_STATIC_MOUNT_OWNER_SHARDS}: {owner!r}",
            )
        eval_n = _require_strict_int(
            self.evaluated_path_count, field_name="evaluated_path_count", minimum=0, maximum=1024, err_cls=SupplyStreamGzipPolicyError
        )
        bypassed = _require_sorted_unique_str_tuple(
            self.bypassed_binary_or_stream_paths,
            field_name="bypassed_binary_or_stream_paths",
            item_validator="http_route",
            err_cls=SupplyStreamGzipPolicyError,
        )
        defects = _require_sorted_unique_str_tuple(
            self.double_compressed_defect_paths,
            field_name="double_compressed_defect_paths",
            item_validator="http_route",
            err_cls=SupplyStreamGzipPolicyError,
        )
        if len(bypassed) + len(defects) > eval_n:
            raise SupplyStreamGzipPolicyError(
                SupplyWireErrorCode.GZIP_BYPASS_MISSING,
                "bypassed + defects cannot exceed evaluated_path_count.",
            )
        if set(bypassed) & set(defects):
            raise SupplyStreamGzipPolicyError(
                SupplyWireErrorCode.GZIP_BYPASS_MISSING,
                "bypassed_binary_or_stream_paths and double_compressed_defect_paths must be disjoint.",
            )
        fam_cov = _require_strict_int(
            self.mandatory_suffixless_families_covered_count,
            field_name="mandatory_suffixless_families_covered_count",
            minimum=0,
            maximum=len(CANONICAL_REQUIRED_SUFFIXLESS_GZIP_MARKERS),
            err_cls=SupplyStreamGzipPolicyError,
        )
        actual_fam_cov = _count_covered_suffixless_families(bypassed)
        if fam_cov != actual_fam_cov:
            raise SupplyStreamGzipPolicyError(
                SupplyWireErrorCode.GZIP_BYPASS_MISSING,
                f"mandatory_suffixless_families_covered_count={fam_cov} disagrees with bypassed coverage={actual_fam_cov}.",
            )
        dead_rm = _require_strict_bool(self.dead_suffix_tuple_removed, field_name="dead_suffix_tuple_removed", err_cls=SupplyStreamGzipPolicyError)
        csp_ok = _require_strict_bool(self.favicon_svg_csp_sandbox_enabled, field_name="favicon_svg_csp_sandbox_enabled", err_cls=SupplyStreamGzipPolicyError)
        weak_ok = _require_strict_bool(self.weak_etag_w_prefix_normalized, field_name="weak_etag_w_prefix_normalized", err_cls=SupplyStreamGzipPolicyError)
        bar_304 = _require_strict_bool(self.barrier_status_304_enabled, field_name="barrier_status_304_enabled", err_cls=SupplyStreamGzipPolicyError)
        locked_n = _require_strict_int(
            self.locked_optical_http_endpoint_count, field_name="locked_optical_http_endpoint_count", maximum=64, err_cls=SupplyStreamGzipPolicyError
        )
        if not isinstance(self.verdict, SupplyWireGateVerdict):
            raise SupplyStreamGzipPolicyError(
                SupplyWireErrorCode.GZIP_BYPASS_MISSING, "verdict must be SupplyWireGateVerdict."
            )
        expected_pass = (
            owner == CANONICAL_SPA_STATIC_MOUNT_OWNER_SHARD
            and eval_n >= 7
            and len(bypassed) >= 7
            and len(defects) == 0
            and fam_cov == len(CANONICAL_REQUIRED_SUFFIXLESS_GZIP_MARKERS)
            and dead_rm
            and csp_ok
            and weak_ok
            and bar_304
            and locked_n == CANONICAL_LOCKED_OPTICAL_HTTP_ENDPOINT_COUNT
        )
        if expected_pass and self.verdict is not SupplyWireGateVerdict.PASS:
            raise SupplyStreamGzipPolicyError(
                SupplyWireErrorCode.GZIP_BYPASS_MISSING,
                "All GZip/ETag/optical-lock invariants passed; verdict must be PASS.",
            )
        if not expected_pass and self.verdict is SupplyWireGateVerdict.PASS:
            raise SupplyStreamGzipPolicyError(
                SupplyWireErrorCode.GZIP_BYPASS_MISSING,
                "GZip/ETag/optical-lock violation detected; verdict cannot be PASS.",
            )


# ---------------------------------------------------------------------------
# 6. Frozen Authoritative Registries (Constructed From Dataclasses Above)
# ---------------------------------------------------------------------------

CANONICAL_SUPPLY_ROUTER_QUOTAS: Final[tuple[SupplyWireRouterQuotaSpec, ...]] = (
    SupplyWireRouterQuotaSpec(
        router_id=SupplyWireRouterId.CATALOG_UPLOAD,
        module_relpath="src/adapters/driving/web_api/catalog_upload_router.py",
        live_get_count=8,
        live_post_count=10,
        retired_or_relocated_get_count=2,
        retired_or_relocated_post_count=1,
        renamed_in_place_count=0,
        net_new_get_count=0,
        net_new_post_count=3,
        target_get_count=6,
        target_post_count=12,
        driving_port_protocol_name="CatalogIngestionAndOpticalDrivingPort",
        driving_port_ownership_kind=SupplyDrivingPortOwnershipKind.NET_NEW_COMPANION_PROTOCOL,
    ),
    SupplyWireRouterQuotaSpec(
        router_id=SupplyWireRouterId.CATALOG_TRIAGE,
        module_relpath="src/adapters/driving/web_api/catalog_triage_router.py",
        live_get_count=3,
        live_post_count=3,
        retired_or_relocated_get_count=0,
        retired_or_relocated_post_count=0,
        renamed_in_place_count=2,
        net_new_get_count=1,
        net_new_post_count=2,
        target_get_count=4,
        target_post_count=5,
        driving_port_protocol_name="ExtendedCorpusTriageUseCasePortContract",
        driving_port_ownership_kind=SupplyDrivingPortOwnershipKind.EXISTING_PROTOCOL_EXTENDED_PRIOR_TURN,
    ),
    SupplyWireRouterQuotaSpec(
        router_id=SupplyWireRouterId.CATALOG_COHORT_DISCOVERY,
        module_relpath="src/adapters/driving/web_api/catalog_cohort_discovery_router.py",
        live_get_count=3,
        live_post_count=7,
        retired_or_relocated_get_count=0,
        retired_or_relocated_post_count=0,
        renamed_in_place_count=0,
        net_new_get_count=0,
        net_new_post_count=0,
        target_get_count=3,
        target_post_count=7,
        driving_port_protocol_name="CohortAndDiscoveryDrivingPort",
        driving_port_ownership_kind=SupplyDrivingPortOwnershipKind.NET_NEW_COMPANION_PROTOCOL,
    ),
    SupplyWireRouterQuotaSpec(
        router_id=SupplyWireRouterId.CATALOG_TEMPLATE,
        module_relpath="src/adapters/driving/web_api/catalog_template_router.py",
        live_get_count=4,
        live_post_count=3,
        retired_or_relocated_get_count=0,
        retired_or_relocated_post_count=0,
        renamed_in_place_count=0,
        net_new_get_count=0,
        net_new_post_count=0,
        target_get_count=4,
        target_post_count=3,
        driving_port_protocol_name="ProposalTemplateStudioDrivingPort",
        driving_port_ownership_kind=SupplyDrivingPortOwnershipKind.NET_NEW_COMPANION_PROTOCOL,
    ),
    SupplyWireRouterQuotaSpec(
        router_id=SupplyWireRouterId.CATALOG_COMPILER,
        module_relpath="src/adapters/driving/web_api/catalog_compiler_router.py",
        live_get_count=8,
        live_post_count=25,
        retired_or_relocated_get_count=0,
        retired_or_relocated_post_count=0,
        renamed_in_place_count=0,
        net_new_get_count=4,
        net_new_post_count=2,
        target_get_count=12,
        target_post_count=27,
        driving_port_protocol_name="CatalogCompilerExplorerDrivingPort",
        driving_port_ownership_kind=SupplyDrivingPortOwnershipKind.NET_NEW_COMPANION_PROTOCOL,
    ),
    SupplyWireRouterQuotaSpec(
        router_id=SupplyWireRouterId.CATALOG_GUILD,
        module_relpath="src/adapters/driving/web_api/catalog_guild_router.py",
        live_get_count=2,
        live_post_count=8,
        retired_or_relocated_get_count=0,
        retired_or_relocated_post_count=1,
        renamed_in_place_count=3,
        net_new_get_count=0,
        net_new_post_count=4,
        target_get_count=2,
        target_post_count=11,
        driving_port_protocol_name="GuildCompilationUseCasePort",
        driving_port_ownership_kind=SupplyDrivingPortOwnershipKind.EXISTING_PROTOCOL_ADDITIVE_METHODS,
    ),
    SupplyWireRouterQuotaSpec(
        router_id=SupplyWireRouterId.CATALOG_STUDIO,
        module_relpath="src/adapters/driving/web_api/catalog_studio_router.py",
        live_get_count=3,
        live_post_count=11,
        retired_or_relocated_get_count=1,
        retired_or_relocated_post_count=3,
        renamed_in_place_count=0,
        net_new_get_count=5,
        net_new_post_count=7,
        target_get_count=7,
        target_post_count=15,
        driving_port_protocol_name="CatalogStudioUseCasePort",
        driving_port_ownership_kind=SupplyDrivingPortOwnershipKind.EXISTING_PROTOCOL_ADDITIVE_METHODS,
    ),
    SupplyWireRouterQuotaSpec(
        router_id=SupplyWireRouterId.TENANT_GOVERNANCE,
        module_relpath="src/adapters/driving/web_api/tenant_governance_router.py",
        live_get_count=1,
        live_post_count=10,
        retired_or_relocated_get_count=0,
        retired_or_relocated_post_count=0,
        renamed_in_place_count=0,
        net_new_get_count=1,
        net_new_post_count=3,
        target_get_count=2,
        target_post_count=13,
        driving_port_protocol_name="TenantGovernanceAndFinOpsUseCasePort",
        driving_port_ownership_kind=SupplyDrivingPortOwnershipKind.EXISTING_PROTOCOL_ADDITIVE_METHODS,
    ),
    SupplyWireRouterQuotaSpec(
        router_id=SupplyWireRouterId.MANUAL_DRAFT_BRIDGE,
        module_relpath="src/adapters/driving/web_api/manual_draft_bridge_router.py",
        live_get_count=0,
        live_post_count=0,
        retired_or_relocated_get_count=0,
        retired_or_relocated_post_count=0,
        renamed_in_place_count=0,
        net_new_get_count=1,
        net_new_post_count=2,
        target_get_count=1,
        target_post_count=2,
        driving_port_protocol_name="CatalogStudioUseCasePort",
        driving_port_ownership_kind=SupplyDrivingPortOwnershipKind.BRIDGE_DELEGATED_EXISTING_PROTOCOL,
    ),
)

CANONICAL_SUPPLY_COORDINATE_SLUG_RENAMES: Final[tuple[SupplyWireRouteRenameSpec, ...]] = (
    SupplyWireRouteRenameSpec(
        router_id=SupplyWireRouterId.CATALOG_TRIAGE,
        http_method=SupplyWireHttpMethod.POST,
        legacy_path="/api/v1/supply/triage-w5/run",
        canonical_path="/api/v1/supply/corpus-triage/run",
        legacy_operation_id="post_run_corpus_triage_api_v1_supply_triage_w5_run_post",
        canonical_operation_id="post_run_corpus_triage_endpoint",
    ),
    SupplyWireRouteRenameSpec(
        router_id=SupplyWireRouterId.CATALOG_TRIAGE,
        http_method=SupplyWireHttpMethod.POST,
        legacy_path="/api/v1/supply/batches/{batch_id}/triage-w5",
        canonical_path="/api/v1/supply/batches/{batch_id}/corpus-triage",
        legacy_operation_id="post_run_batch_corpus_triage_api_v1_supply_batches__batch_id__triage_w5_post",
        canonical_operation_id="post_run_batch_corpus_triage_endpoint",
    ),
    SupplyWireRouteRenameSpec(
        router_id=SupplyWireRouterId.CATALOG_GUILD,
        http_method=SupplyWireHttpMethod.POST,
        legacy_path="/api/v1/supply/guild/backfill-and-promote-e2",
        canonical_path="/api/v1/supply/guild/precedent-backfill/promote",
        legacy_operation_id="post_backfill_guild_and_promote_epoch_endpoint_api_v1_supply_guild_backfill_and_promote_e2_post",
        canonical_operation_id="post_promote_precedent_backfill_epoch_endpoint",
    ),
    SupplyWireRouteRenameSpec(
        router_id=SupplyWireRouterId.CATALOG_GUILD,
        http_method=SupplyWireHttpMethod.POST,
        legacy_path="/api/v1/supply/guild/screen2-sandbox/evaluate",
        canonical_path="/api/v1/supply/guild/custom-engineering-sandbox/evaluate",
        legacy_operation_id="post_evaluate_workbench_quote_sandbox_endpoint_api_v1_supply_guild_screen2_sandbox_evaluate_post",
        canonical_operation_id="post_evaluate_custom_engineering_sandbox_endpoint",
    ),
    SupplyWireRouteRenameSpec(
        router_id=SupplyWireRouterId.CATALOG_GUILD,
        http_method=SupplyWireHttpMethod.POST,
        legacy_path="/api/v1/supply/guild/screen2-sandbox/sign-rnd-hold",
        canonical_path="/api/v1/supply/guild/custom-engineering-sandbox/sign-rnd-hold",
        legacy_operation_id="post_sign_workbench_rnd_hold_endpoint_api_v1_supply_guild_screen2_sandbox_sign_rnd_hold_post",
        canonical_operation_id="post_sign_custom_engineering_rnd_hold_endpoint",
    ),
    SupplyWireRouteRenameSpec(
        router_id=SupplyWireRouterId.CATALOG_COMPILER,
        http_method=SupplyWireHttpMethod.POST,
        legacy_path="/api/v1/supply/compiler/precedents/mine",
        canonical_path="/api/v1/supply/compiler/precedents/mine",
        legacy_operation_id="post_run_dev55_precedent_miner_endpoint_api_v1_supply_compiler_precedents_mine_post",
        canonical_operation_id="post_run_precedent_miner_endpoint",
    ),
)

CANONICAL_SUPPLY_WIRE_ANTI_CORRUPTION_RENAMES: Final[tuple[SupplyWireFieldAntiCorruptionSpec, ...]] = (
    SupplyWireFieldAntiCorruptionSpec(
        wire_model_name="UpsertSkillPlaybookRequest",
        legacy_field_name="stage1_manifest_summary",
        canonical_wire_field_name="manifest_summary",
        internal_persisted_column_name="stage1_manifest_summary",
        preserves_sealed_history_and_demand=True,
    ),
    SupplyWireFieldAntiCorruptionSpec(
        wire_model_name="UpsertSkillPlaybookRequest",
        legacy_field_name="stage2_hoare_sop_markdown",
        canonical_wire_field_name="hoare_sop_markdown",
        internal_persisted_column_name="stage2_hoare_sop_markdown",
        preserves_sealed_history_and_demand=True,
    ),
    SupplyWireFieldAntiCorruptionSpec(
        wire_model_name="CommitQuarantineSasUploadRequest",
        legacy_field_name="wait_for_stage_w2",
        canonical_wire_field_name="wait_for_quarantine_scan",
        internal_persisted_column_name="wait_for_quarantine_scan",
        preserves_sealed_history_and_demand=True,
    ),
    SupplyWireFieldAntiCorruptionSpec(
        wire_model_name="CommitQuarantineSasUploadRequest",
        legacy_field_name="defer_stage_w2_worker",
        canonical_wire_field_name="defer_quarantine_scan_worker",
        internal_persisted_column_name="defer_quarantine_scan_worker",
        preserves_sealed_history_and_demand=True,
    ),
    SupplyWireFieldAntiCorruptionSpec(
        wire_model_name="CommitQuarantineSasUploadResponse",
        legacy_field_name="stage_w2_report",
        canonical_wire_field_name="quarantine_scan_report",
        internal_persisted_column_name="quarantine_scan_report",
        preserves_sealed_history_and_demand=True,
    ),
    SupplyWireFieldAntiCorruptionSpec(
        wire_model_name="TriggerOpticalExtractionResponse",
        legacy_field_name="stage_w4_report",
        canonical_wire_field_name="optical_extraction_report",
        internal_persisted_column_name="optical_extraction_report",
        preserves_sealed_history_and_demand=True,
    ),
    SupplyWireFieldAntiCorruptionSpec(
        wire_model_name="TriggerOpticalExtractionResponse",
        legacy_field_name="enqueued_w4_jobs_count",
        canonical_wire_field_name="enqueued_optical_jobs_count",
        internal_persisted_column_name="enqueued_optical_jobs_count",
        preserves_sealed_history_and_demand=True,
    ),
)

CANONICAL_NET_NEW_ROUTE_OWNERS: Final[tuple[tuple[str, SupplyWireRouterId], ...]] = (
    ("N01", SupplyWireRouterId.CATALOG_TRIAGE),
    ("N02", SupplyWireRouterId.CATALOG_TRIAGE),
    ("N03", SupplyWireRouterId.CATALOG_TRIAGE),
    ("N04", SupplyWireRouterId.CATALOG_GUILD),
    ("N05", SupplyWireRouterId.CATALOG_GUILD),
    ("N06", SupplyWireRouterId.CATALOG_GUILD),
    ("N07", SupplyWireRouterId.CATALOG_GUILD),
    ("N08", SupplyWireRouterId.CATALOG_COMPILER),
    ("N09", SupplyWireRouterId.CATALOG_COMPILER),
    ("N10", SupplyWireRouterId.CATALOG_COMPILER),
    ("N11", SupplyWireRouterId.CATALOG_COMPILER),
    ("N12", SupplyWireRouterId.CATALOG_COMPILER),
    ("N13", SupplyWireRouterId.CATALOG_STUDIO),
    ("N14", SupplyWireRouterId.CATALOG_STUDIO),
    ("N15", SupplyWireRouterId.CATALOG_STUDIO),
    ("N16", SupplyWireRouterId.TENANT_GOVERNANCE),
    ("N17", SupplyWireRouterId.TENANT_GOVERNANCE),
    ("N18", SupplyWireRouterId.TENANT_GOVERNANCE),
    ("N19", SupplyWireRouterId.TENANT_GOVERNANCE),
    ("N20", SupplyWireRouterId.CATALOG_COMPILER),
)

CANONICAL_SUPPLY_OPENAPI_MEDIA_EXPECTATIONS: Final[
    tuple[tuple[SupplyWireHttpMethod, str, SupplyOpenApiMediaExpectationKind], ...]
] = (
    (
        SupplyWireHttpMethod.GET,
        "/api/v1/supply/batches/{batch_id}/progress",
        SupplyOpenApiMediaExpectationKind.ETAG_304_JSON,
    ),
    (
        SupplyWireHttpMethod.GET,
        "/api/v1/supply/cache/pages/{unit_sha256}/image.png",
        SupplyOpenApiMediaExpectationKind.ETAG_304_BINARY_PNG,
    ),
    (
        SupplyWireHttpMethod.GET,
        "/api/v1/supply/cohort/barrier-status",
        SupplyOpenApiMediaExpectationKind.ETAG_304_JSON,
    ),
    (
        SupplyWireHttpMethod.GET,
        "/api/v1/supply/reference-pack/active",
        SupplyOpenApiMediaExpectationKind.ETAG_304_JSON,
    ),
    (
        SupplyWireHttpMethod.GET,
        "/api/v1/supply/templates/preview/{preview_id}/download/{fmt}",
        SupplyOpenApiMediaExpectationKind.BINARY_OCTET_STREAM,
    ),
    (
        SupplyWireHttpMethod.GET,
        "/api/v1/supply/templates/preview/{preview_id}/pages/{page_num}.png",
        SupplyOpenApiMediaExpectationKind.BINARY_IMAGE_PNG,
    ),
    (
        SupplyWireHttpMethod.GET,
        "/api/v1/supply/templates/starter/{slot_role}",
        SupplyOpenApiMediaExpectationKind.BINARY_OCTET_STREAM,
    ),
    (
        SupplyWireHttpMethod.POST,
        "/api/v1/supply/templates/upload",
        SupplyOpenApiMediaExpectationKind.STREAM_REQUEST_OCTET_STREAM,
    ),
    (
        SupplyWireHttpMethod.POST,
        "/api/v1/supply/uploads/multipart-stream",
        SupplyOpenApiMediaExpectationKind.STREAM_REQUEST_OCTET_STREAM,
    ),
)

CANONICAL_SUPPLY_STREAM_GZIP_SPEC: Final[SupplyStreamGzipRouteSpec] = SupplyStreamGzipRouteSpec(
    precompressed_binary_suffixes=(
        ".docx",
        ".gz",
        ".jpeg",
        ".jpg",
        ".pdf",
        ".png",
        ".webp",
        ".xlsx",
        ".zip",
        ".zst",
    ),
    exact_bypass_prefixes=(
        "/api/v1/branding/",
        "/api/v1/quotes/pages/",
        "/api/v1/supply/templates/starter/",
        "/api/v1/supply/templates/upload",
        "/api/v1/supply/uploads/multipart",
    ),
    bypass_path_substrings=(
        "/artifacts/stream",
        "/download/",
        "/exports/",
    ),
    dead_local_suffix_constant_removed=True,
    favicon_svg_csp_sandbox_enabled=True,
)


# ---------------------------------------------------------------------------
# 7. Pure Deterministic Ring-0 Evaluators (7 Public Functions, 0 Proof Drivers)
# ---------------------------------------------------------------------------


def normalize_supply_etag_if_none_match_tokens(raw_header_value: str) -> tuple[str, ...]:
    """RFC 9110 § 13.1.2 ETag parser stripping weak `W/` prefixes and surrounding quotes safely."""
    if not isinstance(raw_header_value, str):
        raise SupplyStreamGzipPolicyError(
            SupplyWireErrorCode.WAL_LSN_OR_ETAG_INVALID,
            "raw_header_value must be a str.",
        )
    if _CONTROL_OR_LINE_SEP_RE.search(raw_header_value) is not None:
        raise SupplyStreamGzipPolicyError(
            SupplyWireErrorCode.WAL_LSN_OR_ETAG_INVALID,
            "If-None-Match header contains forbidden control characters.",
        )
    stripped = raw_header_value.strip()
    if not stripped:
        return ()
    tokens: list[str] = []
    for part in stripped.split(","):
        tok = part.strip()
        if not tok:
            continue
        if tok == "*":
            tokens.append("*")
            continue
        if tok.startswith(("W/", "w/")):
            tok = tok[2:].strip()
        if len(tok) >= 2 and tok[0] == '"' and tok[-1] == '"':
            tok = tok[1:-1]
        if tok:
            tokens.append(tok.lower())
    return tuple(sorted(set(tokens)))


def evaluate_supply_stream_gzip_bypass(
    request_path: str,
    *,
    spec: SupplyStreamGzipRouteSpec = CANONICAL_SUPPLY_STREAM_GZIP_SPEC,
) -> tuple[bool, SupplyStreamGzipBypassReason]:
    """Pure Ring-0 evaluator deciding ASGI GZip bypass for suffix-less binary & stream routes."""
    if not isinstance(spec, SupplyStreamGzipRouteSpec):
        raise SupplyStreamGzipPolicyError(
            SupplyWireErrorCode.GZIP_BYPASS_MISSING,
            "spec must be a SupplyStreamGzipRouteSpec.",
        )
    cleaned = _require_clean_str(
        request_path, field_name="request_path", min_len=2, max_len=MAX_HTTP_ROUTE_PATH_LEN, err_cls=SupplyStreamGzipPolicyError
    )
    if (
        not cleaned.startswith("/")
        or "//" in cleaned
        or "\\" in cleaned
        or any(seg in (".", "..") for seg in cleaned.split("/")[1:])
    ):
        raise SupplyStreamGzipPolicyError(
            SupplyWireErrorCode.INVALID_POSIX_PATH,
            f"request_path must be a canonical leading-slash traversal-free HTTP path: {cleaned!r}",
        )
    normalized = cleaned.lower()
    if normalized.endswith(spec.precompressed_binary_suffixes):
        return True, SupplyStreamGzipBypassReason.PRECOMPRESSED_SUFFIX
    if any(normalized.startswith(prefix) for prefix in spec.exact_bypass_prefixes):
        return True, SupplyStreamGzipBypassReason.EXACT_ROUTE_PREFIX
    if any(segment in normalized for segment in spec.bypass_path_substrings):
        return True, SupplyStreamGzipBypassReason.PATH_SUBSTRING_SEGMENT
    return False, SupplyStreamGzipBypassReason.TEXT_OR_JSON_COMPRESSIBLE


def validate_supply_wire_decimal_string(raw_value: object) -> Decimal:
    """Single-scale, representation-invariant decimal wire parser rejecting bool/float/NaN/Inf."""
    if isinstance(raw_value, bool) or not isinstance(raw_value, str):
        raise SupplyWireContractError(
            SupplyWireErrorCode.INVALID_DECIMAL_WIRE,
            "ExactDecimalWire requires a canonical decimal string (bool/float/int rejected).",
        )
    cleaned = _require_clean_str(raw_value, field_name="decimal_wire", min_len=1, max_len=64)
    if _STRICT_DECIMAL_WIRE_RE.fullmatch(cleaned) is None:
        raise SupplyWireContractError(
            SupplyWireErrorCode.INVALID_DECIMAL_WIRE,
            f"Malformed canonical decimal wire literal: {cleaned!r}",
        )
    try:
        dec = Decimal(cleaned)
    except InvalidOperation as exc:
        raise SupplyWireContractError(
            SupplyWireErrorCode.INVALID_DECIMAL_WIRE,
            f"Decimal parsing failed: {exc}",
        ) from exc
    if not dec.is_finite():
        raise SupplyWireContractError(
            SupplyWireErrorCode.INVALID_DECIMAL_WIRE,
            "Non-finite decimal rejected.",
        )
    return dec


def evaluate_supply_wire_wall1_text(
    raw_text: object,
    *,
    allow_multiline: bool = False,
) -> tuple[bool, str | None]:
    """Runtime-only Wall-1 currency guard admitting RS 485 / RS 232 / RS 422 (with optional multiline Markdown)."""
    _require_strict_bool(allow_multiline, field_name="allow_multiline")
    if not isinstance(raw_text, str):
        raise SupplyWireContractError(
            SupplyWireErrorCode.INVALID_STRING_OR_CONTROL_CHAR,
            "Wall-1 technical text must be a str.",
        )
    ctrl_re = _CONTROL_OR_LINE_SEP_MULTILINE_RE if allow_multiline else _CONTROL_OR_LINE_SEP_RE
    if ctrl_re.search(raw_text) is not None:
        raise SupplyWireContractError(
            SupplyWireErrorCode.INVALID_STRING_OR_CONTROL_CHAR,
            "Wall-1 technical text contains forbidden control or line-separator characters.",
        )
    hit = _WALL1_CURRENCY_RE.search(raw_text)
    if hit is not None:
        return False, hit.group(0)
    return True, None


def audit_supply_openapi_lockstep(
    *,
    openapi_version: str,
    audited_at_utc_iso: str,
    operations: tuple[SupplyOpenApiOperationAuditInput, ...],
    schema_names: tuple[str, ...],
    raw_openapi_json: str,
    ieee754_number_leak_count: int = 0,
    lookaround_pattern_leak_count: int = 0,
) -> SupplyOpenApiLockstepAuditReport:
    """Evaluates complete OpenAPI 3.1.0 lockstep invariants across the 125 Supply+Bridge operations."""
    if not isinstance(operations, tuple):
        raise SupplyOpenApiInvariantError(
            SupplyWireErrorCode.ROUTE_PARTITION_MISMATCH, "operations must be a tuple."
        )
    if len(operations) > 1088:
        raise SupplyOpenApiInvariantError(
            SupplyWireErrorCode.ROUTE_PARTITION_MISMATCH, "operations count exceeds audit ceiling 1088."
        )
    if not isinstance(schema_names, tuple):
        raise SupplyOpenApiInvariantError(
            SupplyWireErrorCode.SPLIT_SCHEMA_LEAK, "schema_names must be a tuple."
        )
    if len(schema_names) > 1024:
        raise SupplyOpenApiInvariantError(
            SupplyWireErrorCode.SPLIT_SCHEMA_LEAK, "schema_names count exceeds audit ceiling 1024."
        )
    if not isinstance(raw_openapi_json, str):
        raise SupplyOpenApiInvariantError(
            SupplyWireErrorCode.INVALID_STRING_OR_CONTROL_CHAR, "raw_openapi_json must be a str."
        )
    caller_nums = _require_strict_int(
        ieee754_number_leak_count, field_name="ieee754_number_leak_count", maximum=10000, err_cls=SupplyOpenApiInvariantError
    )
    caller_looks = _require_strict_int(
        lookaround_pattern_leak_count, field_name="lookaround_pattern_leak_count", maximum=10000, err_cls=SupplyOpenApiInvariantError
    )

    supply_get = 0
    supply_post = 0
    bridge_get = 0
    bridge_post = 0
    missing_ap = 0
    missing_resp = 0
    prefix_viols = 0
    op_by_method_path: dict[tuple[SupplyWireHttpMethod, str], SupplyOpenApiOperationAuditInput] = {}
    for op in operations:
        if not isinstance(op, SupplyOpenApiOperationAuditInput):
            raise SupplyOpenApiInvariantError(
                SupplyWireErrorCode.ROUTE_PARTITION_MISMATCH,
                "All operations must be SupplyOpenApiOperationAuditInput instances.",
            )
        op_key = (op.http_method, op.path)
        if op_key in op_by_method_path:
            raise SupplyOpenApiInvariantError(
                SupplyWireErrorCode.ROUTE_PARTITION_MISMATCH,
                f"Duplicate OpenAPI operation key detected: {op.http_method.value} {op.path}",
            )
        op_by_method_path[op_key] = op
        if op.router_id is SupplyWireRouterId.MANUAL_DRAFT_BRIDGE:
            if op.http_method is SupplyWireHttpMethod.GET:
                bridge_get += 1
            else:
                bridge_post += 1
            if not op.path.startswith("/api/v1/quotes/"):
                prefix_viols += 1
        else:
            if op.http_method is SupplyWireHttpMethod.GET:
                supply_get += 1
            else:
                supply_post += 1
            if not op.path.startswith("/api/v1/supply/"):
                prefix_viols += 1
        if not op.has_response_model:
            missing_resp += 1
        if op.http_method is SupplyWireHttpMethod.POST and not op.request_schema_additional_properties_false:
            missing_ap += 1

    split_count = sum(
        1
        for s_name in schema_names
        if _require_clean_str(s_name, field_name="schema_name", err_cls=SupplyOpenApiInvariantError).endswith(
            ("-Input", "-Output")
        )
    )

    raw_look_hits = sum(raw_openapi_json.count(tok) for tok in CANONICAL_FORBIDDEN_OPENAPI_LOOKAROUND_TOKENS)
    raw_num_hits = len(_OPENAPI_IEEE754_NUMBER_RE.findall(raw_openapi_json))
    nums = min(10000, max(caller_nums, raw_num_hits))
    looks = min(10000, max(caller_looks, raw_look_hits))

    meta_hits = tuple(sorted({m.group(0)[:128] for m in _OPENAPI_META_COORDINATE_RE.finditer(raw_openapi_json)}))

    missing_304: list[str] = []
    binary_drift: list[str] = []
    missing_stream: list[str] = []
    for method, path, exp_kind in CANONICAL_SUPPLY_OPENAPI_MEDIA_EXPECTATIONS:
        op = op_by_method_path.get((method, path))
        if exp_kind is SupplyOpenApiMediaExpectationKind.ETAG_304_JSON:
            if op is None or not op.has_304_response:
                missing_304.append(path)
        elif exp_kind is SupplyOpenApiMediaExpectationKind.ETAG_304_BINARY_PNG:
            if op is None or not op.has_304_response:
                missing_304.append(path)
            if op is None or "image/png" not in op.response_media_types or "application/json" in op.response_media_types:
                binary_drift.append(path)
        elif exp_kind is SupplyOpenApiMediaExpectationKind.BINARY_IMAGE_PNG:
            if op is None or "image/png" not in op.response_media_types or "application/json" in op.response_media_types:
                binary_drift.append(path)
        elif exp_kind is SupplyOpenApiMediaExpectationKind.BINARY_TEXT_PYTHON:
            if op is None or "text/x-python" not in op.response_media_types or "application/json" in op.response_media_types:
                binary_drift.append(path)
        elif exp_kind is SupplyOpenApiMediaExpectationKind.BINARY_OCTET_STREAM:
            if op is None or "application/octet-stream" not in op.response_media_types or "application/json" in op.response_media_types:
                binary_drift.append(path)
        elif exp_kind is SupplyOpenApiMediaExpectationKind.STREAM_REQUEST_OCTET_STREAM:
            if op is None or "application/octet-stream" not in op.request_body_media_types:
                missing_stream.append(path)

    supply_total = supply_get + supply_post
    bridge_ops = bridge_get + bridge_post
    total_exported = supply_total + bridge_ops
    passed = (
        openapi_version == CANONICAL_OPENAPI_VERSION
        and supply_total == CANONICAL_SUPPLY_OP_COUNT
        and supply_get == CANONICAL_SUPPLY_GET_COUNT
        and supply_post == CANONICAL_SUPPLY_POST_COUNT
        and bridge_ops == CANONICAL_MANUAL_DRAFT_BRIDGE_OP_COUNT
        and bridge_get == CANONICAL_MANUAL_DRAFT_BRIDGE_GET_COUNT
        and bridge_post == CANONICAL_MANUAL_DRAFT_BRIDGE_POST_COUNT
        and total_exported == CANONICAL_COMBINED_OPENAPI_OP_COUNT
        and split_count == 0
        and nums == 0
        and looks == 0
        and missing_ap == 0
        and missing_resp == 0
        and prefix_viols == 0
        and len(meta_hits) == 0
        and len(missing_304) == 0
        and len(binary_drift) == 0
        and len(missing_stream) == 0
    )
    return SupplyOpenApiLockstepAuditReport(
        openapi_version=openapi_version,
        audited_at_utc_iso=audited_at_utc_iso,
        supply_router_op_count=supply_total,
        supply_get_op_count=supply_get,
        supply_post_op_count=supply_post,
        manual_draft_bridge_op_count=bridge_ops,
        manual_draft_bridge_get_op_count=bridge_get,
        manual_draft_bridge_post_op_count=bridge_post,
        total_exported_op_count=total_exported,
        input_output_split_schema_count=split_count,
        ieee754_number_leak_count=nums,
        lookaround_pattern_leak_count=looks,
        missing_additional_properties_false_count=missing_ap,
        missing_response_model_count=missing_resp,
        cross_plane_prefix_violation_count=prefix_viols,
        meta_coordinate_leak_tokens=meta_hits,
        missing_etag_304_paths=tuple(sorted(set(missing_304))),
        binary_media_drift_paths=tuple(sorted(set(binary_drift))),
        missing_stream_request_body_paths=tuple(sorted(set(missing_stream))),
        verdict=SupplyWireGateVerdict.PASS if passed else SupplyWireGateVerdict.FAIL,
    )


def audit_supply_driving_port_closure(
    *,
    audited_at_utc_iso: str,
    router_inputs: tuple[SupplyDrivingPortClosureInput, ...],
    declared_companion_protocols: tuple[str, ...],
    verified_extended_protocols: tuple[str, ...],
    manual_draft_bridge_route_count: int = CANONICAL_MANUAL_DRAFT_BRIDGE_OP_COUNT,
) -> SupplyDrivingPortClosureReport:
    """Evaluates 9/9 Driving-Port hexagonal closure, 20 net-new routes, and router detox purity."""
    if not isinstance(router_inputs, tuple):
        raise SupplyDrivingPortClosureError(
            SupplyWireErrorCode.DRIVING_PORT_BYPASS, "router_inputs must be a tuple."
        )
    if len(router_inputs) > 64:
        raise SupplyDrivingPortClosureError(
            SupplyWireErrorCode.ROUTE_PARTITION_MISMATCH, "router_inputs exceeds audit ceiling 64."
        )
    comp = _require_sorted_unique_str_tuple(
        declared_companion_protocols,
        field_name="declared_companion_protocols",
        item_validator="identifier",
        err_cls=SupplyDrivingPortClosureError,
    )
    ext = _require_sorted_unique_str_tuple(
        verified_extended_protocols,
        field_name="verified_extended_protocols",
        item_validator="identifier",
        err_cls=SupplyDrivingPortClosureError,
    )
    bridge_n = _require_strict_int(
        manual_draft_bridge_route_count,
        field_name="manual_draft_bridge_route_count",
        maximum=64,
        err_cls=SupplyDrivingPortClosureError,
    )

    quota_by_id: dict[SupplyWireRouterId, SupplyWireRouterQuotaSpec] = {
        q.router_id: q for q in CANONICAL_SUPPLY_ROUTER_QUOTAS
    }
    owner_by_route_id: dict[str, SupplyWireRouterId] = dict(CANONICAL_NET_NEW_ROUTE_OWNERS)

    seen_ids: set[SupplyWireRouterId] = set()
    closed_count = 0
    leak_routers: list[str] = []
    studio_quotes_count = 0
    residual_detox = 0
    covered_new_ids: set[str] = set()

    for r_in in router_inputs:
        if not isinstance(r_in, SupplyDrivingPortClosureInput):
            raise SupplyDrivingPortClosureError(
                SupplyWireErrorCode.DRIVING_PORT_BYPASS,
                "All router_inputs must be SupplyDrivingPortClosureInput instances.",
            )
        if r_in.router_id in seen_ids:
            raise SupplyDrivingPortClosureError(
                SupplyWireErrorCode.ROUTE_PARTITION_MISMATCH,
                f"Duplicate router_id in audit input: {r_in.router_id.value}",
            )
        seen_ids.add(r_in.router_id)
        expected_quota = quota_by_id[r_in.router_id]

        for rid in r_in.implemented_net_new_route_ids:
            if owner_by_route_id.get(rid) is r_in.router_id:
                covered_new_ids.add(rid)
            else:
                residual_detox += 1

        has_wrong_port_or_path = (
            r_in.router_relpath != expected_quota.module_relpath
            or expected_quota.driving_port_protocol_name not in r_in.imported_driving_ports
        )
        non_bridge_quotes_leak = (
            r_in.router_id is not SupplyWireRouterId.MANUAL_DRAFT_BRIDGE
            and r_in.quotes_route_literal_count > 0
        )
        has_bypass = (
            len(r_in.imported_driving_ports) == 0
            or len(r_in.imported_driven_ports) > 0
            or r_in.direct_pg_pool_call_count > 0
            or r_in.app_state_fn_hook_count > 0
            or has_wrong_port_or_path
            or non_bridge_quotes_leak
        )
        if has_bypass:
            leak_routers.append(r_in.router_relpath)
        else:
            closed_count += 1

        if r_in.router_id is SupplyWireRouterId.CATALOG_STUDIO:
            studio_quotes_count += r_in.quotes_route_literal_count
        elif r_in.router_id is not SupplyWireRouterId.MANUAL_DRAFT_BRIDGE:
            residual_detox += r_in.quotes_route_literal_count

        if r_in.router_id is SupplyWireRouterId.CATALOG_UPLOAD and r_in.preserved_passphrase_wipe_del_count != 4:
            residual_detox += abs(4 - r_in.preserved_passphrase_wipe_del_count)
        residual_detox += (
            r_in.getattr_call_count
            + r_in.maybe_await_count
            + r_in.banned_del_count
            + r_in.stratum_beta_default_literal_count
        )

    passed = (
        closed_count == CANONICAL_CLOSED_ROUTER_COUNT
        and len(seen_ids) == CANONICAL_CLOSED_ROUTER_COUNT
        and comp == CANONICAL_COMPANION_DRIVING_PORT_PROTOCOLS
        and ext == CANONICAL_EXTENDED_EXISTING_DRIVING_PORTS
        and len(covered_new_ids) == CANONICAL_NET_NEW_SUPPLY_ROUTE_COUNT
        and len(leak_routers) == 0
        and studio_quotes_count == 0
        and bridge_n == CANONICAL_MANUAL_DRAFT_BRIDGE_OP_COUNT
        and residual_detox == 0
    )
    return SupplyDrivingPortClosureReport(
        audited_at_utc_iso=audited_at_utc_iso,
        closed_router_count=closed_count,
        expected_router_count=CANONICAL_CLOSED_ROUTER_COUNT,
        net_new_companion_protocols_declared=comp,
        extended_existing_protocols_verified=ext,
        covered_net_new_route_count=len(covered_new_ids),
        expected_net_new_route_count=CANONICAL_NET_NEW_SUPPLY_ROUTE_COUNT,
        driven_port_leak_routers=tuple(sorted(set(leak_routers))),
        catalog_studio_quotes_literal_count=studio_quotes_count,
        manual_draft_bridge_route_count=bridge_n,
        residual_detox_defect_count=residual_detox,
        verdict=SupplyWireGateVerdict.PASS if passed else SupplyWireGateVerdict.FAIL,
    )


def audit_supply_stream_gzip_and_etag_closure(
    *,
    audited_at_utc_iso: str,
    spa_static_mount_owner_shard: str,
    binary_and_stream_paths: tuple[str, ...],
    compressible_text_paths: tuple[str, ...],
    spec: SupplyStreamGzipRouteSpec = CANONICAL_SUPPLY_STREAM_GZIP_SPEC,
    weak_etag_w_prefix_normalized: bool = True,
    barrier_status_304_enabled: bool = True,
    locked_optical_http_endpoint_count: int = CANONICAL_LOCKED_OPTICAL_HTTP_ENDPOINT_COUNT,
) -> SupplyStreamGzipAndEtagAuditReceipt:
    """Audits suffix-less GZip bypass coverage, dead-code removal, `/favicon.svg` CSP, ETag & optical locks."""
    bin_paths = _require_sorted_unique_str_tuple(
        binary_and_stream_paths,
        field_name="binary_and_stream_paths",
        item_validator="http_route",
        err_cls=SupplyStreamGzipPolicyError,
    )
    txt_paths = _require_sorted_unique_str_tuple(
        compressible_text_paths,
        field_name="compressible_text_paths",
        item_validator="http_route",
        err_cls=SupplyStreamGzipPolicyError,
    )
    if len(bin_paths) + len(txt_paths) > 1024:
        raise SupplyStreamGzipPolicyError(
            SupplyWireErrorCode.GZIP_BYPASS_MISSING,
            "Total evaluated path count exceeds ceiling 1024.",
        )
    if set(bin_paths) & set(txt_paths):
        raise SupplyStreamGzipPolicyError(
            SupplyWireErrorCode.GZIP_BYPASS_MISSING,
            "binary_and_stream_paths and compressible_text_paths must be disjoint.",
        )
    if not isinstance(spec, SupplyStreamGzipRouteSpec):
        raise SupplyStreamGzipPolicyError(
            SupplyWireErrorCode.GZIP_BYPASS_MISSING, "spec must be SupplyStreamGzipRouteSpec."
        )
    weak_ok = _require_strict_bool(
        weak_etag_w_prefix_normalized, field_name="weak_etag_w_prefix_normalized", err_cls=SupplyStreamGzipPolicyError
    )
    bar_304 = _require_strict_bool(
        barrier_status_304_enabled, field_name="barrier_status_304_enabled", err_cls=SupplyStreamGzipPolicyError
    )
    locked_n = _require_strict_int(
        locked_optical_http_endpoint_count, field_name="locked_optical_http_endpoint_count", maximum=64, err_cls=SupplyStreamGzipPolicyError
    )

    bypassed: list[str] = []
    defects: list[str] = []
    for p in bin_paths:
        is_bypassed, _reason = evaluate_supply_stream_gzip_bypass(p, spec=spec)
        if is_bypassed:
            bypassed.append(p)
        else:
            defects.append(p)
    for p in txt_paths:
        is_bypassed, _reason = evaluate_supply_stream_gzip_bypass(p, spec=spec)
        if is_bypassed:
            defects.append(p)

    bypassed_tuple = tuple(sorted(set(bypassed)))
    defects_tuple = tuple(sorted(set(defects)))
    fam_cov = _count_covered_suffixless_families(bypassed_tuple)
    eval_count = len(bin_paths) + len(txt_paths)
    passed = (
        spa_static_mount_owner_shard == CANONICAL_SPA_STATIC_MOUNT_OWNER_SHARD
        and eval_count >= 7
        and len(bypassed_tuple) >= 7
        and len(defects_tuple) == 0
        and fam_cov == len(CANONICAL_REQUIRED_SUFFIXLESS_GZIP_MARKERS)
        and spec.dead_local_suffix_constant_removed
        and spec.favicon_svg_csp_sandbox_enabled
        and weak_ok
        and bar_304
        and locked_n == CANONICAL_LOCKED_OPTICAL_HTTP_ENDPOINT_COUNT
    )
    return SupplyStreamGzipAndEtagAuditReceipt(
        audited_at_utc_iso=audited_at_utc_iso,
        spa_static_mount_owner_shard=spa_static_mount_owner_shard,
        evaluated_path_count=eval_count,
        bypassed_binary_or_stream_paths=bypassed_tuple,
        double_compressed_defect_paths=defects_tuple,
        mandatory_suffixless_families_covered_count=fam_cov,
        dead_suffix_tuple_removed=spec.dead_local_suffix_constant_removed,
        favicon_svg_csp_sandbox_enabled=spec.favicon_svg_csp_sandbox_enabled,
        weak_etag_w_prefix_normalized=weak_ok,
        barrier_status_304_enabled=bar_304,
        locked_optical_http_endpoint_count=locked_n,
        verdict=SupplyWireGateVerdict.PASS if passed else SupplyWireGateVerdict.FAIL,
    )


__all__: tuple[str, ...] = (
    "CANONICAL_ALLOWED_STATIC_MOUNT_OWNER_SHARDS",
    "CANONICAL_CLOSED_ROUTER_COUNT",
    "CANONICAL_COMBINED_GET_COUNT",
    "CANONICAL_COMBINED_OPENAPI_OP_COUNT",
    "CANONICAL_COMBINED_POST_COUNT",
    "CANONICAL_COMPANION_DRIVING_PORT_PROTOCOLS",
    "CANONICAL_EXTENDED_EXISTING_DRIVING_PORTS",
    "CANONICAL_FORBIDDEN_OPENAPI_LOOKAROUND_TOKENS",
    "CANONICAL_GATEWAY_TOTAL_ROUTE_COUNT",
    "CANONICAL_LOCKED_OPTICAL_HTTP_ENDPOINTS",
    "CANONICAL_LOCKED_OPTICAL_HTTP_ENDPOINT_COUNT",
    "CANONICAL_MANUAL_DRAFT_BRIDGE_GET_COUNT",
    "CANONICAL_MANUAL_DRAFT_BRIDGE_OP_COUNT",
    "CANONICAL_MANUAL_DRAFT_BRIDGE_POST_COUNT",
    "CANONICAL_NET_NEW_ROUTE_OWNERS",
    "CANONICAL_NET_NEW_SUPPLY_ROUTE_COUNT",
    "CANONICAL_NET_NEW_SUPPLY_ROUTE_IDS",
    "CANONICAL_OPENAPI_VERSION",
    "CANONICAL_REQUIRED_SUFFIXLESS_GZIP_MARKERS",
    "CANONICAL_SPA_STATIC_MOUNT_OWNER_SHARD",
    "CANONICAL_SUPPLY_BINARY_GET_MEDIA_TYPES",
    "CANONICAL_SUPPLY_COORDINATE_SLUG_RENAMES",
    "CANONICAL_SUPPLY_ETAG_304_GET_PATHS",
    "CANONICAL_SUPPLY_GET_COUNT",
    "CANONICAL_SUPPLY_OPENAPI_MEDIA_EXPECTATIONS",
    "CANONICAL_SUPPLY_OPENAPI_META_COORDINATE_PATTERN",
    "CANONICAL_SUPPLY_OP_COUNT",
    "CANONICAL_SUPPLY_POST_COUNT",
    "CANONICAL_SUPPLY_ROUTER_QUOTAS",
    "CANONICAL_SUPPLY_SHARED_KERNEL_BARREL_MODULE_COUNT",
    "CANONICAL_SUPPLY_STREAM_GZIP_SPEC",
    "CANONICAL_SUPPLY_STREAM_POST_PATHS",
    "CANONICAL_SUPPLY_WALL1_CURRENCY_RUNTIME_PATTERN",
    "CANONICAL_SUPPLY_WIRE_ANTI_CORRUPTION_RENAMES",
    "MAX_HTTP_ROUTE_PATH_LEN",
    "MAX_REL_POSIX_PATH_LEN",
    "PG_BIGINT_MAX",
    "PG_BIGINT_MIN",
    "SupplyDrivingPortClosureError",
    "SupplyDrivingPortClosureInput",
    "SupplyDrivingPortClosureReport",
    "SupplyDrivingPortOwnershipKind",
    "SupplyOpenApiInvariantError",
    "SupplyOpenApiLockstepAuditReport",
    "SupplyOpenApiMediaExpectationKind",
    "SupplyOpenApiOperationAuditInput",
    "SupplyStreamGzipAndEtagAuditReceipt",
    "SupplyStreamGzipBypassReason",
    "SupplyStreamGzipPolicyError",
    "SupplyStreamGzipRouteSpec",
    "SupplyWireContractError",
    "SupplyWireErrorCode",
    "SupplyWireFieldAntiCorruptionSpec",
    "SupplyWireGateVerdict",
    "SupplyWireHttpMethod",
    "SupplyWireRouteRenameSpec",
    "SupplyWireRouterId",
    "SupplyWireRouterQuotaSpec",
    "audit_supply_driving_port_closure",
    "audit_supply_openapi_lockstep",
    "audit_supply_stream_gzip_and_etag_closure",
    "evaluate_supply_stream_gzip_bypass",
    "evaluate_supply_wire_wall1_text",
    "normalize_supply_etag_if_none_match_tokens",
    "validate_supply_wire_decimal_string",
)

"""Pure Layer-0 contracts for Supply high-trust auth, declarative step-up, CSRF,
dual-key X-Proposer-Authorization, Frame 2B WAL-LSN wire headers, stateless router
hygiene, and unified SPA client transport (Q-SS-63, SW-0 Ring-0 Module #22).

Invariants enforced:
- INV-SR-07D: Declarative RBAC, test_ca05-safe cookie-conditional vs unconditional
  CSRF, declarative step-up (<= 900s / <= 3600s brake) preceding body parsing,
  zero 403-swallow of StepUpReauthRequiredError across all 9 PermissionError sites,
  and RS256 X-Proposer-Authorization (same tenant_id & entra_tid, distinct OID/UTI).
- INV-SR-07E: Zero cross-tenant req.tenant_id override, zero unauthenticated
  /api/v1/auth/config pod-RAM epoch leak, auth_entra_oidc.__all__ parity
  (NON_CLOUD_APP_ENVS), and production-active monotone-narrowing X-Active-Role-Filter.
- INV-SR-07F: 100% Frame 2B WAL-LSN wire closure (37+1 GET, 85+2 POST = 125 ops,
  canonical X-Committed-Wal-Lsn, single-owner SupplyWalLsnFenceUnavailableError),
  stateless multi-replica router hygiene (preserving 4 PDF passphrase wipe deletes
  while purging 6 param-drop deletes, 107 getattr, 13 _maybe_await), and unified
  client.ts 401/503/WAL-LSN classification preserving 10 client.ts / 29 core-5 /
  46 full shared RO Demand exports.

Pure Python 3.12 standard library only (0 src.* imports, 0 Any, 0 float, 0 math,
0 getattr/hasattr/setattr, 0 bare assert, 0 mutable dataclass fields).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
import re
from typing import Final

# ---------------------------------------------------------------------------
# Public Constants (47)
# ---------------------------------------------------------------------------

PG_BIGINT_MIN: Final[int] = -9_223_372_036_854_775_808
PG_BIGINT_MAX: Final[int] = 9_223_372_036_854_775_807

SUPPLY_STEP_UP_STRICT_MAX_AGE_SECONDS: Final[int] = 900
SUPPLY_EMERGENCY_BRAKE_ENGAGE_MAX_AGE_SECONDS: Final[int] = 3600
SUPPLY_EMERGENCY_BRAKE_RESUME_MAX_AGE_SECONDS: Final[int] = 900

SUPPLY_CSRF_HEADER_NAME: Final[str] = "X-Requested-With"
SUPPLY_CSRF_HEADER_CANONICAL_VALUE: Final[str] = "QuotationWorkbench"
SUPPLY_PROPOSER_AUTH_HEADER_NAME: Final[str] = "X-Proposer-Authorization"
SUPPLY_COUNTERSIGNER_AUTH_HEADER_NAME: Final[str] = "X-Countersigner-Authorization"
SUPPLY_ROLE_FILTER_HEADER_NAME: Final[str] = "X-Active-Role-Filter"

SUPPLY_MIN_WAL_LSN_QUERY_PARAM: Final[str] = "min_wal_lsn"
SUPPLY_MIN_WAL_LSN_HEADER_NAME: Final[str] = "X-Min-Wal-Lsn"
SUPPLY_COMMITTED_WAL_LSN_HEADER_NAME: Final[str] = "X-Committed-Wal-Lsn"
SUPPLY_LEGACY_DRIFTED_WAL_LSN_HEADER_NAME: Final[str] = "X-Supply-Committed-Wal-Lsn"
SUPPLY_WAL_LSN_RETRY_AFTER_SECONDS: Final[int] = 1

SUPPLY_STEP_UP_ERROR_CODE: Final[str] = "STEP_UP_REAUTH_REQUIRED"
SUPPLY_SECONDARY_BEARER_ERROR_CODE: Final[str] = "SECONDARY_BEARER_HEADER_REQUIRED"
SUPPLY_REVOCATION_UNAVAILABLE_ERROR_CODE: Final[str] = "AUTH_REVOCATION_STORE_UNAVAILABLE"
SUPPLY_STEP_UP_WWW_AUTHENTICATE: Final[str] = (
    'Bearer error="invalid_token", error_description="STEP_UP_REAUTH_REQUIRED"'
)
SUPPLY_SECONDARY_BEARER_WWW_AUTHENTICATE: Final[str] = "Bearer"

SUPPLY_TARGET_GET_ROUTE_COUNT: Final[int] = 37
SUPPLY_BRIDGE_GET_ROUTE_COUNT: Final[int] = 1
SUPPLY_TARGET_POST_ROUTE_COUNT: Final[int] = 85
SUPPLY_BRIDGE_POST_ROUTE_COUNT: Final[int] = 2
SUPPLY_TOTAL_WIRE_OPS_COUNT: Final[int] = 125

SUPPLY_BARE_PRINCIPAL_UPLOAD_POST_COUNT: Final[int] = 10
SUPPLY_BARE_PRINCIPAL_DISCOVERY_POST_COUNT: Final[int] = 4
SUPPLY_BARE_PRINCIPAL_TOTAL_POST_COUNT: Final[int] = 14
SUPPLY_STEP_UP_403_SWALLOW_SITE_COUNT: Final[int] = 4
SUPPLY_UNGUARDED_PERMISSION_ERROR_SITE_COUNT: Final[int] = 9

SUPPLY_PRESERVED_PASSPHRASE_WIPE_DELETE_COUNT: Final[int] = 4
SUPPLY_PURGED_PARAM_DROP_DELETE_COUNT: Final[int] = 6
SUPPLY_PURGED_ROUTER_GETATTR_COUNT: Final[int] = 107
SUPPLY_PURGED_ROUTER_MAYBE_AWAIT_COUNT: Final[int] = 13

SUPPLY_CLIENT_TS_DIRECT_BACKEND_FETCH_COUNT: Final[int] = 10
SUPPLY_CLIENT_TS_401_WIPE_BUG_COUNT: Final[int] = 5
SUPPLY_CLIENT_TS_RO_DEMAND_FROZEN_EXPORT_COUNT: Final[int] = 10
SUPPLY_CORE_FIVE_FILE_RO_DEMAND_EXPORT_COUNT: Final[int] = 29
SUPPLY_TOTAL_SHARED_RO_DEMAND_FROZEN_EXPORT_COUNT: Final[int] = 46
SUPPLY_SHARED_KERNEL_BARREL_TARGET_COUNT: Final[int] = 25

CANONICAL_SUPPLY_AUTH_ENTRA_EXPORT_NAME: Final[str] = "NON_CLOUD_APP_ENVS"
FORBIDDEN_SUPPLY_AUTH_ENTRA_EXPORT_NAME: Final[str] = "NON_CLOUD_ALLOWED_APP_ENVS"

CANONICAL_SUPPLY_403_SWALLOW_SITES: Final[tuple[tuple[str, int], ...]] = (
    ("src/adapters/driving/web_api/catalog_compiler_router.py", 1579),
    ("src/adapters/driving/web_api/catalog_compiler_router.py", 1675),
    ("src/adapters/driving/web_api/catalog_guild_router.py", 234),
    ("src/adapters/driving/web_api/catalog_guild_router.py", 283),
)
CANONICAL_SUPPLY_DEFENSE_IN_DEPTH_PERMISSION_ERROR_SITES: Final[
    tuple[tuple[str, int], ...]
] = (
    ("src/adapters/driving/web_api/catalog_cohort_discovery_router.py", 524),
    ("src/adapters/driving/web_api/catalog_compiler_router.py", 1173),
    ("src/adapters/driving/web_api/catalog_guild_router.py", 204),
    ("src/adapters/driving/web_api/catalog_studio_router.py", 312),
    ("src/adapters/driving/web_api/catalog_upload_router.py", 625),
)
CANONICAL_SUPPLY_PASSPHRASE_WIPE_LINES: Final[tuple[int, ...]] = (1279, 1296, 1301, 1318)
CANONICAL_SUPPLY_CLIENT_TS_401_WIPE_LINES: Final[tuple[int, ...]] = (
    639,
    725,
    1055,
    1557,
    1666,
)
CANONICAL_SUPPLY_APP_EXCEPTION_HANDLERS: Final[tuple[tuple[str, int, str], ...]] = (
    ("StepUpReauthRequiredError", 401, "STEP_UP_REAUTH_REQUIRED"),
    ("SupplyWalLsnFormatError", 422, "SUPPLY_WAL_LSN_MALFORMED"),
    ("SupplyWalLsnFenceUnavailableError", 503, "WAL_LSN_FENCE_UNAVAILABLE"),
    ("Wall1CurrencyLeakViolationError", 422, "WALL1_CURRENCY_LEAK_VIOLATION"),
)

# ---------------------------------------------------------------------------
# Private Regexes & Validators (Never Exported in __all__)
# ---------------------------------------------------------------------------

_CONTROL_OR_LINE_SEP_RE: Final[re.Pattern[str]] = re.compile(
    r"[\x00-\x1f\x7f\u00a0\u2028\u2029]"
)
_CANONICAL_WAL_LSN_RE: Final[re.Pattern[str]] = re.compile(
    r"^(?:0|[1-9A-F][0-9A-F]{0,7})/(?:0|[1-9A-F][0-9A-F]{0,7})\Z"
)
_ISO_UTC_TIMESTAMP_RE: Final[re.Pattern[str]] = re.compile(
    r"^[0-9]{4}-(?:0[1-9]|1[0-2])-(?:0[1-9]|[12][0-9]|3[01])"
    r"T(?:[01][0-9]|2[0-3]):[0-5][0-9]:[0-5][0-9](?:\.[0-9]{1,6})?Z\Z"
)
_SAFE_ROUTE_PATH_RE: Final[re.Pattern[str]] = re.compile(
    r"^/api/v1/[a-z0-9][a-z0-9_./{}-]{1,151}\Z"
)
_ROLE_TOKEN_RE: Final[re.Pattern[str]] = re.compile(r"^[A-Z][A-Z0-9_]{1,63}\Z")
_SHA256_HEX_RE: Final[re.Pattern[str]] = re.compile(r"^[0-9a-f]{64}\Z")
_ACTOR_ID_RE: Final[re.Pattern[str]] = re.compile(r"^[A-Za-z0-9._:@-]{3,128}\Z")
_ALLOWED_HTTP_METHODS: Final[frozenset[str]] = frozenset({"GET", "POST", "PUT", "PATCH", "DELETE"})
_MUTATING_HTTP_METHODS: Final[frozenset[str]] = frozenset({"POST", "PUT", "PATCH", "DELETE"})


# ---------------------------------------------------------------------------
# Closed StrEnums (8)
# ---------------------------------------------------------------------------


class SupplyAuthErrorCode(StrEnum):
    """Canonical error codes for Q-SS-63 high-trust auth, CSRF, step-up & wire contracts."""

    INVALID_CONTRACT_FIELD = "INVALID_CONTRACT_FIELD"
    BARE_PRINCIPAL_MUTATOR_FORBIDDEN = "BARE_PRINCIPAL_MUTATOR_FORBIDDEN"
    CSRF_HEADER_MISSING_OR_INVALID = "CSRF_HEADER_MISSING_OR_INVALID"
    STEP_UP_REAUTH_REQUIRED = "STEP_UP_REAUTH_REQUIRED"
    SECONDARY_BEARER_HEADER_REQUIRED = "SECONDARY_BEARER_HEADER_REQUIRED"
    STEP_UP_403_SWALLOW_DETECTED = "STEP_UP_403_SWALLOW_DETECTED"
    DUAL_PERSON_SEPARATION_VIOLATION = "DUAL_PERSON_SEPARATION_VIOLATION"
    CROSS_TENANT_BODY_OVERRIDE_FORBIDDEN = "CROSS_TENANT_BODY_OVERRIDE_FORBIDDEN"
    PUBLIC_CONFIG_EPOCH_LEAK_DETECTED = "PUBLIC_CONFIG_EPOCH_LEAK_DETECTED"
    ROLE_FILTER_ESCALATION_FORBIDDEN = "ROLE_FILTER_ESCALATION_FORBIDDEN"
    WAL_LSN_FORMAT_INVALID = "WAL_LSN_FORMAT_INVALID"
    WAL_LSN_HEADER_DRIFT_DETECTED = "WAL_LSN_HEADER_DRIFT_DETECTED"
    ROUTER_RUNTIME_HYGIENE_VIOLATION = "ROUTER_RUNTIME_HYGIENE_VIOLATION"
    CLIENT_WIRE_AUTH_BYPASS_DETECTED = "CLIENT_WIRE_AUTH_BYPASS_DETECTED"


class SupplyCsrfEnforcementMode(StrEnum):
    """CSRF enforcement posture per Supply/Bridge HTTP route."""

    NONE_SAFE_READ = "NONE_SAFE_READ"
    COOKIE_CONDITIONAL_OR_VALID_HEADER = "COOKIE_CONDITIONAL_OR_VALID_HEADER"
    UNCONDITIONAL_CUSTOM_HEADER = "UNCONDITIONAL_CUSTOM_HEADER"


class SupplyStepUpTierKind(StrEnum):
    """Step-up authentication freshness tier for Supply mutators."""

    NONE = "NONE"
    DECLARATIVE_900S_STRICT = "DECLARATIVE_900S_STRICT"
    CONDITIONAL_LANE23_900S = "CONDITIONAL_LANE23_900S"
    ASYMMETRIC_BRAKE_3600S_ENGAGE_900S_RESUME = "ASYMMETRIC_BRAKE_3600S_ENGAGE_900S_RESUME"


class SupplyAuthDualActorMode(StrEnum):
    """Dual-human separation posture on Supply mutating endpoints."""

    SINGLE_ACTOR = "SINGLE_ACTOR"
    REQUIRED_PROPOSER_HEADER_SINGLE_RTT = "REQUIRED_PROPOSER_HEADER_SINGLE_RTT"
    TWO_TOUCH_CAS_OR_OPTIONAL_SECONDARY_HEADER = "TWO_TOUCH_CAS_OR_OPTIONAL_SECONDARY_HEADER"


class SupplyWireWalLsnMode(StrEnum):
    """Frame 2B WAL-LSN wire posture across Supply + Bridge operations."""

    READ_FENCE_MIN_WAL_LSN = "READ_FENCE_MIN_WAL_LSN"
    WRITE_STAMP_COMMITTED_WAL_LSN = "WRITE_STAMP_COMMITTED_WAL_LSN"
    READ_ONLY_POST_FENCE = "READ_ONLY_POST_FENCE"
    STATIC_NO_DB_READ = "STATIC_NO_DB_READ"


class SupplyAuthGateVerdict(StrEnum):
    """Binary fail-closed verdict across Q-SS-63 evaluators."""

    PASS = "PASS"
    FAIL = "FAIL"


class SupplyRouterHygieneDefectKind(StrEnum):
    """Closed taxonomy of Supply router runtime hygiene defects (SLM-88)."""

    POD_RAM_PREVIEW_CACHE = "POD_RAM_PREVIEW_CACHE"
    GATEWAY_CREATE_TASK_DRAIN = "GATEWAY_CREATE_TASK_DRAIN"
    FAIL_OPEN_ADVISORY_LOCK = "FAIL_OPEN_ADVISORY_LOCK"
    CLOUD_ENV_TOPOLOGY_BRANCH = "CLOUD_ENV_TOPOLOGY_BRANCH"
    SILENT_BROAD_EXCEPT_PASS = "SILENT_BROAD_EXCEPT_PASS"
    HTTP200_INTERNAL_ERROR_MASK = "HTTP200_INTERNAL_ERROR_MASK"
    BOOL_AS_INT_COERCION = "BOOL_AS_INT_COERCION"
    FLOAT_WALL_CLOCK_LITERAL = "FLOAT_WALL_CLOCK_LITERAL"
    PARAM_DROP_DELETE_STATEMENT = "PARAM_DROP_DELETE_STATEMENT"
    REFLECTIVE_GETATTR_OR_MAYBE_AWAIT = "REFLECTIVE_GETATTR_OR_MAYBE_AWAIT"
    PASSWORD_WIPE_MISSING = "PASSWORD_WIPE_MISSING"
    WAL_LSN_COVERAGE_INCOMPLETE = "WAL_LSN_COVERAGE_INCOMPLETE"
    CLIENT_TS_FETCH_OR_EXPORT_DRIFT = "CLIENT_TS_FETCH_OR_EXPORT_DRIFT"


class SupplyAuthClientFetchAction(StrEnum):
    """Deterministic client.ts HTTP error-classification actions (SLM-89 wire half)."""

    PRESERVE_SESSION_TRIGGER_STEP_UP = "PRESERVE_SESSION_TRIGGER_STEP_UP"
    FAIL_CLOSED_NO_RETRY_503 = "FAIL_CLOSED_NO_RETRY_503"
    CLEAR_SESSION_UNAUTHENTICATED_401 = "CLEAR_SESSION_UNAUTHENTICATED_401"
    RETRY_TRANSIENT_COLD_WAKE = "RETRY_TRANSIENT_COLD_WAKE"
    SURFACE_HTTP_ERROR = "SURFACE_HTTP_ERROR"


# ---------------------------------------------------------------------------
# Typed Exceptions (5)
# ---------------------------------------------------------------------------


class SupplyAuthWireContractError(ValueError):
    """Base fail-closed exception for Q-SS-63 auth, CSRF, step-up & wire contracts."""

    def __init__(self, error_code: SupplyAuthErrorCode, message: str) -> None:
        if not isinstance(error_code, SupplyAuthErrorCode):
            raise TypeError("error_code must be a SupplyAuthErrorCode member")
        if (
            not isinstance(message, str)
            or not message.strip()
            or _CONTROL_OR_LINE_SEP_RE.search(message) is not None
        ):
            raise ValueError(
                "message must be a non-empty string without control or line-separator characters"
            )
        self.error_code: Final[SupplyAuthErrorCode] = error_code
        self.message: Final[str] = message
        super().__init__(f"[{error_code.value}] {message}")


class SupplyStepUpPolicyError(SupplyAuthWireContractError):
    """Raised on malformed step-up policy, 403-swallow defect, or dual-key contract error."""


class SupplyCsrfPolicyError(SupplyAuthWireContractError):
    """Raised on invalid CSRF policy configuration or malformed CSRF evaluation payload."""


class SupplyWireWalLsnContractError(SupplyAuthWireContractError):
    """Raised on malformed WAL-LSN wire input, header drift, or router hygiene schema error."""


class SupplyWalLsnFenceUnavailableError(SupplyWireWalLsnContractError):
    """Single-owner exception raised when PG16 standby/primary fails to satisfy a WAL-LSN fence.

    Registered globally in `app.py` (`SW-4`) to emit deterministic HTTP 503 with
    `error_code="WAL_LSN_FENCE_UNAVAILABLE"` and `Retry-After: 1` (ARB-S5-06).
    """


# ---------------------------------------------------------------------------
# Private Pure Field-Validation & Shared Classification Helpers (0 Any, 0 float)
# ---------------------------------------------------------------------------


def _require_bool(value: object, field_name: str, exc_cls: type[SupplyAuthWireContractError]) -> bool:
    if type(value) is not bool:
        raise exc_cls(
            SupplyAuthErrorCode.INVALID_CONTRACT_FIELD,
            f"{field_name} must be a strict bool.",
        )
    return value


def _require_int(
    value: object,
    field_name: str,
    minimum: int,
    maximum: int,
    exc_cls: type[SupplyAuthWireContractError],
) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise exc_cls(
            SupplyAuthErrorCode.INVALID_CONTRACT_FIELD,
            f"{field_name} must be a non-bool int.",
        )
    if value < PG_BIGINT_MIN or value > PG_BIGINT_MAX:
        raise exc_cls(
            SupplyAuthErrorCode.INVALID_CONTRACT_FIELD,
            f"{field_name} exceeds PG BIGINT bounds.",
        )
    if value < minimum or value > maximum:
        raise exc_cls(
            SupplyAuthErrorCode.INVALID_CONTRACT_FIELD,
            f"{field_name} must be within [{minimum}, {maximum}].",
        )
    return value


def _require_clean_str(
    value: object,
    field_name: str,
    *,
    allow_empty: bool,
    max_length: int,
    exc_cls: type[SupplyAuthWireContractError],
) -> str:
    if not isinstance(value, str):
        raise exc_cls(
            SupplyAuthErrorCode.INVALID_CONTRACT_FIELD,
            f"{field_name} must be a str.",
        )
    if len(value) > max_length:
        raise exc_cls(
            SupplyAuthErrorCode.INVALID_CONTRACT_FIELD,
            f"{field_name} exceeds max length {max_length}.",
        )
    if _CONTROL_OR_LINE_SEP_RE.search(value) is not None:
        raise exc_cls(
            SupplyAuthErrorCode.INVALID_CONTRACT_FIELD,
            f"{field_name} contains forbidden control or line-separator characters.",
        )
    if not allow_empty and not value.strip():
        raise exc_cls(
            SupplyAuthErrorCode.INVALID_CONTRACT_FIELD,
            f"{field_name} must be non-empty.",
        )
    return value


def _require_iso_utc_timestamp(
    value: object, field_name: str, exc_cls: type[SupplyAuthWireContractError]
) -> str:
    text = _require_clean_str(
        value, field_name, allow_empty=False, max_length=32, exc_cls=exc_cls
    )
    if _ISO_UTC_TIMESTAMP_RE.match(text) is None:
        raise exc_cls(
            SupplyAuthErrorCode.INVALID_CONTRACT_FIELD,
            f"{field_name} must be strict RFC 3339 UTC timestamp ending in 'Z'.",
        )
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError as err:
        raise exc_cls(
            SupplyAuthErrorCode.INVALID_CONTRACT_FIELD,
            f"{field_name} is not a valid calendar date-time.",
        ) from err
    if parsed.tzinfo is None:
        raise exc_cls(
            SupplyAuthErrorCode.INVALID_CONTRACT_FIELD,
            f"{field_name} must carry explicit UTC timezone.",
        )
    offset = parsed.utcoffset()
    if offset is None or offset.days != 0 or offset.seconds != 0 or offset.microseconds != 0:
        raise exc_cls(
            SupplyAuthErrorCode.INVALID_CONTRACT_FIELD,
            f"{field_name} must have zero UTC offset.",
        )
    return text


def _require_safe_route_path(
    value: object, field_name: str, exc_cls: type[SupplyAuthWireContractError]
) -> str:
    text = _require_clean_str(
        value, field_name, allow_empty=False, max_length=160, exc_cls=exc_cls
    )
    if "//" in text or ".." in text or "/./" in text or text.endswith("/") or text.endswith("/."):
        raise exc_cls(
            SupplyAuthErrorCode.INVALID_CONTRACT_FIELD,
            f"{field_name} contains forbidden path traversal or trailing slash.",
        )
    if _SAFE_ROUTE_PATH_RE.match(text) is None:
        raise exc_cls(
            SupplyAuthErrorCode.INVALID_CONTRACT_FIELD,
            f"{field_name} must be a canonical /api/v1/... route path.",
        )
    return text


def _parse_canonical_wal_lsn_to_uint64(raw_value: object) -> int:
    if not isinstance(raw_value, str):
        raise SupplyWireWalLsnContractError(
            SupplyAuthErrorCode.WAL_LSN_FORMAT_INVALID,
            "WAL-LSN must be a string.",
        )
    if _CONTROL_OR_LINE_SEP_RE.search(raw_value) is not None:
        raise SupplyWireWalLsnContractError(
            SupplyAuthErrorCode.WAL_LSN_FORMAT_INVALID,
            "WAL-LSN contains control characters or newlines.",
        )
    if _CANONICAL_WAL_LSN_RE.match(raw_value) is None:
        raise SupplyWireWalLsnContractError(
            SupplyAuthErrorCode.WAL_LSN_FORMAT_INVALID,
            f"Malformed canonical uppercase WAL-LSN: {raw_value!r}.",
        )
    hi_hex, lo_hex = raw_value.split("/", 1)
    return (int(hi_hex, 16) << 32) | int(lo_hex, 16)


def _format_uint64_to_wal_lsn(value: int) -> str:
    hi = (value >> 32) & 0xFFFFFFFF
    lo = value & 0xFFFFFFFF
    return f"{hi:X}/{lo:X}"


def _compute_effective_wal_lsn(
    query_min_wal_lsn: str | None,
    header_min_wal_lsn: str | None,
) -> str | None:
    q_val: int | None = None
    h_val: int | None = None
    if query_min_wal_lsn is not None:
        q_val = _parse_canonical_wal_lsn_to_uint64(query_min_wal_lsn)
    if header_min_wal_lsn is not None:
        h_val = _parse_canonical_wal_lsn_to_uint64(header_min_wal_lsn)
    if q_val is not None and h_val is not None:
        return _format_uint64_to_wal_lsn(q_val if q_val >= h_val else h_val)
    if q_val is not None:
        return _format_uint64_to_wal_lsn(q_val)
    if h_val is not None:
        return _format_uint64_to_wal_lsn(h_val)
    return None


def _require_role_tuple(
    value: object,
    field_name: str,
    *,
    require_sorted_unique: bool,
    exc_cls: type[SupplyAuthWireContractError],
) -> tuple[str, ...]:
    if not isinstance(value, tuple):
        raise exc_cls(
            SupplyAuthErrorCode.INVALID_CONTRACT_FIELD,
            f"{field_name} must be a tuple of canonical role tokens.",
        )
    seen: set[str] = set()
    prev: str | None = None
    for item in value:
        tok = _require_clean_str(
            item, f"{field_name}[]", allow_empty=False, max_length=64, exc_cls=exc_cls
        )
        if _ROLE_TOKEN_RE.match(tok) is None:
            raise exc_cls(
                SupplyAuthErrorCode.INVALID_CONTRACT_FIELD,
                f"{field_name} contains invalid role token {tok!r}.",
            )
        if tok in seen:
            raise exc_cls(
                SupplyAuthErrorCode.INVALID_CONTRACT_FIELD,
                f"{field_name} contains duplicate role token {tok!r}.",
            )
        if require_sorted_unique and prev is not None and tok < prev:
            raise exc_cls(
                SupplyAuthErrorCode.INVALID_CONTRACT_FIELD,
                f"{field_name} must be sorted in ascending ASCII order.",
            )
        seen.add(tok)
        prev = tok
    return value


def _allowed_max_ages_for_step_up_tier(tier: SupplyStepUpTierKind) -> tuple[int, ...]:
    if tier is SupplyStepUpTierKind.NONE:
        return (0,)
    if tier is SupplyStepUpTierKind.DECLARATIVE_900S_STRICT:
        return (SUPPLY_STEP_UP_STRICT_MAX_AGE_SECONDS,)
    if tier is SupplyStepUpTierKind.CONDITIONAL_LANE23_900S:
        return (0, SUPPLY_STEP_UP_STRICT_MAX_AGE_SECONDS)
    return (
        SUPPLY_EMERGENCY_BRAKE_RESUME_MAX_AGE_SECONDS,
        SUPPLY_EMERGENCY_BRAKE_ENGAGE_MAX_AGE_SECONDS,
    )


def _compute_router_hygiene_defects(
    *,
    sg: int,
    bg: int,
    sp: int,
    bp: int,
    w_read: int,
    w_write: int,
    wipes: int,
    drops: int,
    g_cnt: int,
    ma_cnt: int,
    ct_cnt: int,
    ram_cache: bool,
    fail_open: bool,
    cloud_br: bool,
    sil_exc: int,
    mask_200: bool,
    bool_int: int,
    flt_cnt: int,
    cli_uni: int,
    cli_ro_exp: int,
    shared_ro_exp: int,
) -> tuple[SupplyRouterHygieneDefectKind, ...]:
    defects: set[SupplyRouterHygieneDefectKind] = set()
    if (
        sg != SUPPLY_TARGET_GET_ROUTE_COUNT
        or bg != SUPPLY_BRIDGE_GET_ROUTE_COUNT
        or sp != SUPPLY_TARGET_POST_ROUTE_COUNT
        or bp != SUPPLY_BRIDGE_POST_ROUTE_COUNT
        or w_read != SUPPLY_TARGET_GET_ROUTE_COUNT + SUPPLY_BRIDGE_GET_ROUTE_COUNT
        or w_write != SUPPLY_TARGET_POST_ROUTE_COUNT + SUPPLY_BRIDGE_POST_ROUTE_COUNT
    ):
        defects.add(SupplyRouterHygieneDefectKind.WAL_LSN_COVERAGE_INCOMPLETE)
    if wipes != SUPPLY_PRESERVED_PASSPHRASE_WIPE_DELETE_COUNT:
        defects.add(SupplyRouterHygieneDefectKind.PASSWORD_WIPE_MISSING)
    if drops > 0:
        defects.add(SupplyRouterHygieneDefectKind.PARAM_DROP_DELETE_STATEMENT)
    if g_cnt > 0 or ma_cnt > 0:
        defects.add(SupplyRouterHygieneDefectKind.REFLECTIVE_GETATTR_OR_MAYBE_AWAIT)
    if ct_cnt > 0:
        defects.add(SupplyRouterHygieneDefectKind.GATEWAY_CREATE_TASK_DRAIN)
    if ram_cache:
        defects.add(SupplyRouterHygieneDefectKind.POD_RAM_PREVIEW_CACHE)
    if fail_open:
        defects.add(SupplyRouterHygieneDefectKind.FAIL_OPEN_ADVISORY_LOCK)
    if cloud_br:
        defects.add(SupplyRouterHygieneDefectKind.CLOUD_ENV_TOPOLOGY_BRANCH)
    if sil_exc > 0:
        defects.add(SupplyRouterHygieneDefectKind.SILENT_BROAD_EXCEPT_PASS)
    if mask_200:
        defects.add(SupplyRouterHygieneDefectKind.HTTP200_INTERNAL_ERROR_MASK)
    if bool_int > 0:
        defects.add(SupplyRouterHygieneDefectKind.BOOL_AS_INT_COERCION)
    if flt_cnt > 0:
        defects.add(SupplyRouterHygieneDefectKind.FLOAT_WALL_CLOCK_LITERAL)
    if (
        cli_uni != SUPPLY_CLIENT_TS_DIRECT_BACKEND_FETCH_COUNT
        or cli_ro_exp != SUPPLY_CLIENT_TS_RO_DEMAND_FROZEN_EXPORT_COUNT
        or shared_ro_exp != SUPPLY_TOTAL_SHARED_RO_DEMAND_FROZEN_EXPORT_COUNT
    ):
        defects.add(SupplyRouterHygieneDefectKind.CLIENT_TS_FETCH_OR_EXPORT_DRIFT)
    return tuple(sorted(defects, key=lambda d: d.value))


def _classify_client_fetch_tuple(
    *,
    http_status_code: int,
    normalized_error_code: str,
    has_in_memory_bearer: bool,
    attempt_number: int,
    max_attempts: int,
) -> tuple[SupplyAuthClientFetchAction, bool, bool]:
    if (
        http_status_code == 503
        and normalized_error_code == SUPPLY_REVOCATION_UNAVAILABLE_ERROR_CODE
    ):
        return (SupplyAuthClientFetchAction.FAIL_CLOSED_NO_RETRY_503, False, False)
    if http_status_code == 401 and normalized_error_code == SUPPLY_STEP_UP_ERROR_CODE:
        return (SupplyAuthClientFetchAction.PRESERVE_SESSION_TRIGGER_STEP_UP, False, False)
    if http_status_code == 401:
        return (
            SupplyAuthClientFetchAction.CLEAR_SESSION_UNAUTHENTICATED_401,
            not has_in_memory_bearer,
            False,
        )
    if http_status_code in (502, 503, 504) and attempt_number < max_attempts:
        return (SupplyAuthClientFetchAction.RETRY_TRANSIENT_COLD_WAKE, False, True)
    return (SupplyAuthClientFetchAction.SURFACE_HTTP_ERROR, False, False)


# ---------------------------------------------------------------------------
# Frozen Layer-0 Dataclasses (9)
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class SupplyCsrfEvaluationInput:
    """Pure input record for evaluating Supply/Bridge CSRF compliance (SLM-85)."""

    http_method: str
    enforcement_mode: SupplyCsrfEnforcementMode
    has_session_cookie: bool
    has_bearer_authorization: bool
    x_requested_with_value: str | None
    origin_or_referer_same_origin: bool
    evaluated_at_utc_iso: str

    def __post_init__(self) -> None:
        method = _require_clean_str(
            self.http_method,
            "http_method",
            allow_empty=False,
            max_length=16,
            exc_cls=SupplyCsrfPolicyError,
        )
        if method not in _ALLOWED_HTTP_METHODS:
            raise SupplyCsrfPolicyError(
                SupplyAuthErrorCode.INVALID_CONTRACT_FIELD,
                f"http_method must be one of {sorted(_ALLOWED_HTTP_METHODS)}.",
            )
        if not isinstance(self.enforcement_mode, SupplyCsrfEnforcementMode):
            raise SupplyCsrfPolicyError(
                SupplyAuthErrorCode.INVALID_CONTRACT_FIELD,
                "enforcement_mode must be a SupplyCsrfEnforcementMode member.",
            )
        if (
            method in _MUTATING_HTTP_METHODS
            and self.enforcement_mode is SupplyCsrfEnforcementMode.NONE_SAFE_READ
        ):
            raise SupplyCsrfPolicyError(
                SupplyAuthErrorCode.INVALID_CONTRACT_FIELD,
                "Mutating HTTP methods cannot use NONE_SAFE_READ CSRF enforcement.",
            )
        _require_bool(self.has_session_cookie, "has_session_cookie", SupplyCsrfPolicyError)
        _require_bool(
            self.has_bearer_authorization, "has_bearer_authorization", SupplyCsrfPolicyError
        )
        if self.x_requested_with_value is not None:
            _require_clean_str(
                self.x_requested_with_value,
                "x_requested_with_value",
                allow_empty=True,
                max_length=128,
                exc_cls=SupplyCsrfPolicyError,
            )
        _require_bool(
            self.origin_or_referer_same_origin,
            "origin_or_referer_same_origin",
            SupplyCsrfPolicyError,
        )
        _require_iso_utc_timestamp(
            self.evaluated_at_utc_iso, "evaluated_at_utc_iso", SupplyCsrfPolicyError
        )


@dataclass(frozen=True, slots=True)
class SupplyCsrfEvaluationReceipt:
    """Immutable receipt proving CSRF soundness & pure-Bearer upload compatibility (Schema #1).

    Preserves strictly read-only `test_ca05:1557-1770` & `test_ca04:457-512` pure-Bearer
    upload POSTs while neutralizing 100% of cookie-ambient browser CSRF (`PRE-ARB-S5-04`).
    """

    http_method: str
    enforcement_mode: SupplyCsrfEnforcementMode
    cookie_authenticated: bool
    bearer_authenticated: bool
    custom_header_valid: bool
    origin_same_origin: bool
    http_status_code: int
    error_code: str
    bearer_without_custom_header_compatible: bool
    evaluated_at_utc_iso: str
    verdict: SupplyAuthGateVerdict

    def __post_init__(self) -> None:
        method = _require_clean_str(
            self.http_method,
            "http_method",
            allow_empty=False,
            max_length=16,
            exc_cls=SupplyCsrfPolicyError,
        )
        if method not in _ALLOWED_HTTP_METHODS:
            raise SupplyCsrfPolicyError(
                SupplyAuthErrorCode.INVALID_CONTRACT_FIELD,
                "http_method is not an allowed HTTP verb.",
            )
        if not isinstance(self.enforcement_mode, SupplyCsrfEnforcementMode):
            raise SupplyCsrfPolicyError(
                SupplyAuthErrorCode.INVALID_CONTRACT_FIELD,
                "enforcement_mode must be a SupplyCsrfEnforcementMode member.",
            )
        if (
            method in _MUTATING_HTTP_METHODS
            and self.enforcement_mode is SupplyCsrfEnforcementMode.NONE_SAFE_READ
        ):
            raise SupplyCsrfPolicyError(
                SupplyAuthErrorCode.INVALID_CONTRACT_FIELD,
                "Mutating HTTP methods cannot use NONE_SAFE_READ CSRF enforcement.",
            )
        cookie_auth = _require_bool(
            self.cookie_authenticated, "cookie_authenticated", SupplyCsrfPolicyError
        )
        bearer_auth = _require_bool(
            self.bearer_authenticated, "bearer_authenticated", SupplyCsrfPolicyError
        )
        hdr_valid = _require_bool(
            self.custom_header_valid, "custom_header_valid", SupplyCsrfPolicyError
        )
        same_origin = _require_bool(
            self.origin_same_origin, "origin_same_origin", SupplyCsrfPolicyError
        )
        code = _require_int(
            self.http_status_code, "http_status_code", 200, 403, SupplyCsrfPolicyError
        )
        if code not in (200, 403):
            raise SupplyCsrfPolicyError(
                SupplyAuthErrorCode.INVALID_CONTRACT_FIELD,
                "http_status_code must be 200 or 403.",
            )
        err = _require_clean_str(
            self.error_code,
            "error_code",
            allow_empty=True,
            max_length=64,
            exc_cls=SupplyCsrfPolicyError,
        )
        compat = _require_bool(
            self.bearer_without_custom_header_compatible,
            "bearer_without_custom_header_compatible",
            SupplyCsrfPolicyError,
        )
        _require_iso_utc_timestamp(
            self.evaluated_at_utc_iso, "evaluated_at_utc_iso", SupplyCsrfPolicyError
        )
        if not isinstance(self.verdict, SupplyAuthGateVerdict):
            raise SupplyCsrfPolicyError(
                SupplyAuthErrorCode.INVALID_CONTRACT_FIELD,
                "verdict must be a SupplyAuthGateVerdict member.",
            )
        expected_compat = self.enforcement_mode in (
            SupplyCsrfEnforcementMode.NONE_SAFE_READ,
            SupplyCsrfEnforcementMode.COOKIE_CONDITIONAL_OR_VALID_HEADER,
        )
        if compat is not expected_compat:
            raise SupplyCsrfPolicyError(
                SupplyAuthErrorCode.INVALID_CONTRACT_FIELD,
                "bearer_without_custom_header_compatible disagrees with enforcement_mode.",
            )
        if self.verdict is SupplyAuthGateVerdict.PASS:
            if code != 200 or err != "":
                raise SupplyCsrfPolicyError(
                    SupplyAuthErrorCode.INVALID_CONTRACT_FIELD,
                    "PASS CSRF receipt requires http_status_code=200 and empty error_code.",
                )
        else:
            if code != 403 or err != SupplyAuthErrorCode.CSRF_HEADER_MISSING_OR_INVALID.value:
                raise SupplyCsrfPolicyError(
                    SupplyAuthErrorCode.INVALID_CONTRACT_FIELD,
                    "FAIL CSRF receipt requires http_status_code=403 and CSRF_HEADER_MISSING_OR_INVALID.",
                )
        cookie_only = cookie_auth and not bearer_auth
        if self.enforcement_mode is SupplyCsrfEnforcementMode.NONE_SAFE_READ:
            if self.verdict is not SupplyAuthGateVerdict.PASS:
                raise SupplyCsrfPolicyError(
                    SupplyAuthErrorCode.INVALID_CONTRACT_FIELD,
                    "NONE_SAFE_READ CSRF receipt must always have verdict PASS.",
                )
        elif self.enforcement_mode is SupplyCsrfEnforcementMode.COOKIE_CONDITIONAL_OR_VALID_HEADER:
            if cookie_only:
                expected_v = (
                    SupplyAuthGateVerdict.PASS
                    if (hdr_valid and same_origin)
                    else SupplyAuthGateVerdict.FAIL
                )
                if self.verdict is not expected_v:
                    raise SupplyCsrfPolicyError(
                        SupplyAuthErrorCode.CSRF_HEADER_MISSING_OR_INVALID,
                        "Cookie-only CSRF verdict disagrees with custom_header_valid and origin_same_origin.",
                    )
            elif hdr_valid and self.verdict is not SupplyAuthGateVerdict.PASS:
                raise SupplyCsrfPolicyError(
                    SupplyAuthErrorCode.INVALID_CONTRACT_FIELD,
                    "Non-cookie-only request with valid canonical CSRF header must PASS.",
                )
        else:
            expected_uncond_pass = (hdr_valid and same_origin) if cookie_only else hdr_valid
            expected_v = (
                SupplyAuthGateVerdict.PASS if expected_uncond_pass else SupplyAuthGateVerdict.FAIL
            )
            if self.verdict is not expected_v:
                raise SupplyCsrfPolicyError(
                    SupplyAuthErrorCode.CSRF_HEADER_MISSING_OR_INVALID,
                    "UNCONDITIONAL_CUSTOM_HEADER verdict disagrees with header/origin predicates.",
                )


@dataclass(frozen=True, slots=True)
class SupplyStepUpEvaluationInput:
    """Pure input record for declarative step-up & RS256 dual-actor evaluation (SLM-86)."""

    route_path: str
    step_up_tier: SupplyStepUpTierKind
    dual_actor_mode: SupplyAuthDualActorMode
    is_brake_resume_action: bool
    is_lane2_or_3_action: bool
    primary_auth_age_seconds: int
    primary_tenant_id: str
    primary_entra_tid: str
    primary_entra_oid: str
    primary_token_uti_sha256: str
    secondary_header_present: bool
    secondary_auth_age_seconds: int | None
    secondary_tenant_id: str | None
    secondary_entra_tid: str | None
    secondary_entra_oid: str | None
    secondary_token_uti_sha256: str | None
    secondary_has_required_permission: bool
    evaluated_at_utc_iso: str

    def __post_init__(self) -> None:
        _require_safe_route_path(self.route_path, "route_path", SupplyStepUpPolicyError)
        if not isinstance(self.step_up_tier, SupplyStepUpTierKind):
            raise SupplyStepUpPolicyError(
                SupplyAuthErrorCode.INVALID_CONTRACT_FIELD,
                "step_up_tier must be a SupplyStepUpTierKind member.",
            )
        if not isinstance(self.dual_actor_mode, SupplyAuthDualActorMode):
            raise SupplyStepUpPolicyError(
                SupplyAuthErrorCode.INVALID_CONTRACT_FIELD,
                "dual_actor_mode must be a SupplyAuthDualActorMode member.",
            )
        is_resume = _require_bool(
            self.is_brake_resume_action, "is_brake_resume_action", SupplyStepUpPolicyError
        )
        if (
            is_resume
            and self.step_up_tier
            is not SupplyStepUpTierKind.ASYMMETRIC_BRAKE_3600S_ENGAGE_900S_RESUME
        ):
            raise SupplyStepUpPolicyError(
                SupplyAuthErrorCode.INVALID_CONTRACT_FIELD,
                "is_brake_resume_action=True is only valid for ASYMMETRIC_BRAKE_3600S_ENGAGE_900S_RESUME.",
            )
        _require_bool(self.is_lane2_or_3_action, "is_lane2_or_3_action", SupplyStepUpPolicyError)
        _require_int(
            self.primary_auth_age_seconds,
            "primary_auth_age_seconds",
            0,
            86_400_000,
            SupplyStepUpPolicyError,
        )
        for field_name, val in (
            ("primary_tenant_id", self.primary_tenant_id),
            ("primary_entra_tid", self.primary_entra_tid),
            ("primary_entra_oid", self.primary_entra_oid),
        ):
            clean = _require_clean_str(
                val, field_name, allow_empty=False, max_length=128, exc_cls=SupplyStepUpPolicyError
            )
            if _ACTOR_ID_RE.match(clean) is None:
                raise SupplyStepUpPolicyError(
                    SupplyAuthErrorCode.INVALID_CONTRACT_FIELD,
                    f"{field_name} has invalid identifier syntax.",
                )
        uti = _require_clean_str(
            self.primary_token_uti_sha256,
            "primary_token_uti_sha256",
            allow_empty=False,
            max_length=64,
            exc_cls=SupplyStepUpPolicyError,
        )
        if _SHA256_HEX_RE.match(uti) is None:
            raise SupplyStepUpPolicyError(
                SupplyAuthErrorCode.INVALID_CONTRACT_FIELD,
                "primary_token_uti_sha256 must be lowercase 64-hex SHA-256.",
            )
        sec_present = _require_bool(
            self.secondary_header_present, "secondary_header_present", SupplyStepUpPolicyError
        )
        sec_perm = _require_bool(
            self.secondary_has_required_permission,
            "secondary_has_required_permission",
            SupplyStepUpPolicyError,
        )
        if self.dual_actor_mode is SupplyAuthDualActorMode.SINGLE_ACTOR and sec_present:
            raise SupplyStepUpPolicyError(
                SupplyAuthErrorCode.INVALID_CONTRACT_FIELD,
                "SINGLE_ACTOR route cannot carry secondary_header_present=True.",
            )
        if sec_present:
            _require_int(
                self.secondary_auth_age_seconds,
                "secondary_auth_age_seconds",
                0,
                86_400_000,
                SupplyStepUpPolicyError,
            )
            for field_name, val in (
                ("secondary_tenant_id", self.secondary_tenant_id),
                ("secondary_entra_tid", self.secondary_entra_tid),
                ("secondary_entra_oid", self.secondary_entra_oid),
            ):
                clean_s = _require_clean_str(
                    val,
                    field_name,
                    allow_empty=False,
                    max_length=128,
                    exc_cls=SupplyStepUpPolicyError,
                )
                if _ACTOR_ID_RE.match(clean_s) is None:
                    raise SupplyStepUpPolicyError(
                        SupplyAuthErrorCode.INVALID_CONTRACT_FIELD,
                        f"{field_name} has invalid identifier syntax.",
                    )
            sec_uti = _require_clean_str(
                self.secondary_token_uti_sha256,
                "secondary_token_uti_sha256",
                allow_empty=False,
                max_length=64,
                exc_cls=SupplyStepUpPolicyError,
            )
            if _SHA256_HEX_RE.match(sec_uti) is None:
                raise SupplyStepUpPolicyError(
                    SupplyAuthErrorCode.INVALID_CONTRACT_FIELD,
                    "secondary_token_uti_sha256 must be lowercase 64-hex SHA-256.",
                )
        else:
            if (
                self.secondary_auth_age_seconds is not None
                or self.secondary_tenant_id is not None
                or self.secondary_entra_tid is not None
                or self.secondary_entra_oid is not None
                or self.secondary_token_uti_sha256 is not None
                or sec_perm
            ):
                raise SupplyStepUpPolicyError(
                    SupplyAuthErrorCode.INVALID_CONTRACT_FIELD,
                    "Secondary actor fields must be None and permission False when secondary_header_present is False.",
                )
        _require_iso_utc_timestamp(
            self.evaluated_at_utc_iso, "evaluated_at_utc_iso", SupplyStepUpPolicyError
        )


@dataclass(frozen=True, slots=True)
class SupplyStepUpEvaluationReceipt:
    """Immutable receipt proving step-up <= 900s/<= 3600s & dual-key soundness (Schema #2)."""

    route_path: str
    step_up_tier: SupplyStepUpTierKind
    dual_actor_mode: SupplyAuthDualActorMode
    required_max_auth_age_seconds: int
    primary_auth_age_seconds: int
    http_status_code: int
    error_code: str
    www_authenticate_header: str
    preserves_session_cookie: bool
    dual_actor_verified: bool
    evaluated_at_utc_iso: str
    verdict: SupplyAuthGateVerdict

    def __post_init__(self) -> None:
        _require_safe_route_path(self.route_path, "route_path", SupplyStepUpPolicyError)
        if not isinstance(self.step_up_tier, SupplyStepUpTierKind):
            raise SupplyStepUpPolicyError(
                SupplyAuthErrorCode.INVALID_CONTRACT_FIELD,
                "step_up_tier must be a SupplyStepUpTierKind member.",
            )
        if not isinstance(self.dual_actor_mode, SupplyAuthDualActorMode):
            raise SupplyStepUpPolicyError(
                SupplyAuthErrorCode.INVALID_CONTRACT_FIELD,
                "dual_actor_mode must be a SupplyAuthDualActorMode member.",
            )
        req_age = _require_int(
            self.required_max_auth_age_seconds,
            "required_max_auth_age_seconds",
            0,
            3600,
            SupplyStepUpPolicyError,
        )
        if req_age not in _allowed_max_ages_for_step_up_tier(self.step_up_tier):
            raise SupplyStepUpPolicyError(
                SupplyAuthErrorCode.INVALID_CONTRACT_FIELD,
                f"required_max_auth_age_seconds={req_age} is invalid for step_up_tier={self.step_up_tier.value}.",
            )
        pri_age = _require_int(
            self.primary_auth_age_seconds,
            "primary_auth_age_seconds",
            0,
            86_400_000,
            SupplyStepUpPolicyError,
        )
        status_code = _require_int(
            self.http_status_code, "http_status_code", 200, 403, SupplyStepUpPolicyError
        )
        if status_code not in (200, 401, 403):
            raise SupplyStepUpPolicyError(
                SupplyAuthErrorCode.INVALID_CONTRACT_FIELD,
                "http_status_code must be 200, 401, or 403.",
            )
        err = _require_clean_str(
            self.error_code,
            "error_code",
            allow_empty=True,
            max_length=64,
            exc_cls=SupplyStepUpPolicyError,
        )
        www_hdr = _require_clean_str(
            self.www_authenticate_header,
            "www_authenticate_header",
            allow_empty=True,
            max_length=160,
            exc_cls=SupplyStepUpPolicyError,
        )
        keep_cookie = _require_bool(
            self.preserves_session_cookie, "preserves_session_cookie", SupplyStepUpPolicyError
        )
        dual_ok = _require_bool(
            self.dual_actor_verified, "dual_actor_verified", SupplyStepUpPolicyError
        )
        _require_iso_utc_timestamp(
            self.evaluated_at_utc_iso, "evaluated_at_utc_iso", SupplyStepUpPolicyError
        )
        if not isinstance(self.verdict, SupplyAuthGateVerdict):
            raise SupplyStepUpPolicyError(
                SupplyAuthErrorCode.INVALID_CONTRACT_FIELD,
                "verdict must be a SupplyAuthGateVerdict member.",
            )
        if not keep_cookie:
            raise SupplyStepUpPolicyError(
                SupplyAuthErrorCode.INVALID_CONTRACT_FIELD,
                "Step-up and dual-key evaluation MUST always preserve session cookies.",
            )
        if self.dual_actor_mode is SupplyAuthDualActorMode.SINGLE_ACTOR and dual_ok:
            raise SupplyStepUpPolicyError(
                SupplyAuthErrorCode.INVALID_CONTRACT_FIELD,
                "SINGLE_ACTOR receipt cannot set dual_actor_verified=True.",
            )
        if self.verdict is SupplyAuthGateVerdict.PASS:
            if status_code != 200 or err != "" or www_hdr != "":
                raise SupplyStepUpPolicyError(
                    SupplyAuthErrorCode.INVALID_CONTRACT_FIELD,
                    "PASS step-up receipt requires status 200 and empty error/WWW-Authenticate.",
                )
            if req_age > 0 and pri_age > req_age:
                raise SupplyStepUpPolicyError(
                    SupplyAuthErrorCode.STEP_UP_REAUTH_REQUIRED,
                    "PASS step-up receipt cannot have primary_auth_age_seconds > required_max_auth_age_seconds.",
                )
            if (
                self.dual_actor_mode
                is SupplyAuthDualActorMode.REQUIRED_PROPOSER_HEADER_SINGLE_RTT
                and not dual_ok
            ):
                raise SupplyStepUpPolicyError(
                    SupplyAuthErrorCode.DUAL_PERSON_SEPARATION_VIOLATION,
                    "Single-RTT dual-actor PASS requires dual_actor_verified=True.",
                )
        elif status_code == 401:
            if dual_ok:
                raise SupplyStepUpPolicyError(
                    SupplyAuthErrorCode.INVALID_CONTRACT_FIELD,
                    "401 FAIL receipt requires dual_actor_verified=False.",
                )
            is_step_up_401 = (
                err == SUPPLY_STEP_UP_ERROR_CODE
                and www_hdr == SUPPLY_STEP_UP_WWW_AUTHENTICATE
                and not (req_age == 0 and self.dual_actor_mode is SupplyAuthDualActorMode.SINGLE_ACTOR)
            )
            is_missing_sec_401 = (
                self.dual_actor_mode
                is SupplyAuthDualActorMode.REQUIRED_PROPOSER_HEADER_SINGLE_RTT
                and err == SUPPLY_SECONDARY_BEARER_ERROR_CODE
                and www_hdr == SUPPLY_SECONDARY_BEARER_WWW_AUTHENTICATE
            )
            if not (is_step_up_401 or is_missing_sec_401):
                raise SupplyStepUpPolicyError(
                    SupplyAuthErrorCode.INVALID_CONTRACT_FIELD,
                    "401 FAIL receipt requires either STEP_UP_REAUTH_REQUIRED or single-RTT SECONDARY_BEARER_HEADER_REQUIRED.",
                )
        elif status_code == 403:
            if (
                self.dual_actor_mode is SupplyAuthDualActorMode.SINGLE_ACTOR
                or err != SupplyAuthErrorCode.DUAL_PERSON_SEPARATION_VIOLATION.value
                or www_hdr != ""
                or dual_ok
            ):
                raise SupplyStepUpPolicyError(
                    SupplyAuthErrorCode.INVALID_CONTRACT_FIELD,
                    "403 dual-actor FAIL requires non-SINGLE_ACTOR mode, DUAL_PERSON_SEPARATION_VIOLATION, empty WWW-Authenticate, and dual_actor_verified=False.",
                )
        else:
            raise SupplyStepUpPolicyError(
                SupplyAuthErrorCode.INVALID_CONTRACT_FIELD,
                "FAIL step-up receipt cannot have http_status_code=200.",
            )


@dataclass(frozen=True, slots=True)
class SupplyAuthRoleFilterReceipt:
    """Monotone-narrowing X-Active-Role-Filter verification receipt (SLM-87)."""

    granted_roles: tuple[str, ...]
    requested_filter_roles: tuple[str, ...]
    effective_roles: tuple[str, ...]
    applies_to_secondary_actor: bool
    http_status_code: int
    verdict: SupplyAuthGateVerdict

    def __post_init__(self) -> None:
        granted = _require_role_tuple(
            self.granted_roles,
            "granted_roles",
            require_sorted_unique=True,
            exc_cls=SupplyAuthWireContractError,
        )
        requested = _require_role_tuple(
            self.requested_filter_roles,
            "requested_filter_roles",
            require_sorted_unique=True,
            exc_cls=SupplyAuthWireContractError,
        )
        effective = _require_role_tuple(
            self.effective_roles,
            "effective_roles",
            require_sorted_unique=True,
            exc_cls=SupplyAuthWireContractError,
        )
        sec_apply = _require_bool(
            self.applies_to_secondary_actor,
            "applies_to_secondary_actor",
            SupplyAuthWireContractError,
        )
        if sec_apply:
            raise SupplyAuthWireContractError(
                SupplyAuthErrorCode.ROLE_FILTER_ESCALATION_FORBIDDEN,
                "X-Active-Role-Filter MUST NEVER apply to secondary X-Proposer-Authorization actors.",
            )
        status_code = _require_int(
            self.http_status_code, "http_status_code", 200, 403, SupplyAuthWireContractError
        )
        if status_code not in (200, 403):
            raise SupplyAuthWireContractError(
                SupplyAuthErrorCode.INVALID_CONTRACT_FIELD,
                "http_status_code must be 200 or 403.",
            )
        if not isinstance(self.verdict, SupplyAuthGateVerdict):
            raise SupplyAuthWireContractError(
                SupplyAuthErrorCode.INVALID_CONTRACT_FIELD,
                "verdict must be a SupplyAuthGateVerdict member.",
            )
        if not set(effective).issubset(set(granted)):
            raise SupplyAuthWireContractError(
                SupplyAuthErrorCode.ROLE_FILTER_ESCALATION_FORBIDDEN,
                "effective_roles must be a subset of granted_roles.",
            )
        if self.verdict is SupplyAuthGateVerdict.PASS:
            expected_eff = requested if requested else granted
            if (
                status_code != 200
                or (requested and not set(requested).issubset(set(granted)))
                or effective != expected_eff
            ):
                raise SupplyAuthWireContractError(
                    SupplyAuthErrorCode.ROLE_FILTER_ESCALATION_FORBIDDEN,
                    "PASS role-filter receipt requires status 200, requested <= granted, and exact monotone effective_roles.",
                )
        else:
            if status_code != 403 or len(effective) != 0:
                raise SupplyAuthWireContractError(
                    SupplyAuthErrorCode.ROLE_FILTER_ESCALATION_FORBIDDEN,
                    "FAIL role-filter receipt requires status 403 and empty effective_roles.",
                )
            if requested and set(requested).issubset(set(granted)):
                raise SupplyAuthWireContractError(
                    SupplyAuthErrorCode.INVALID_CONTRACT_FIELD,
                    "FAIL role-filter receipt cannot carry non-empty requested_filter_roles <= granted_roles.",
                )


@dataclass(frozen=True, slots=True)
class SupplyAuthTenantIsolationReceipt:
    """Tenant IDOR, public /auth/config leak & auth_entra_oidc.__all__ audit receipt (SLM-87)."""

    req_tenant_id_field_absent: bool
    global_epoch_header_state_removed: bool
    dead_supply_epoch_service_typo_removed: bool
    auth_me_hosts_tenant_epoch_metadata: bool
    auth_entra_oidc_exports_non_cloud_app_envs: bool
    forbidden_duplicate_export_absent: bool
    verdict: SupplyAuthGateVerdict

    def __post_init__(self) -> None:
        flags = (
            _require_bool(
                self.req_tenant_id_field_absent,
                "req_tenant_id_field_absent",
                SupplyAuthWireContractError,
            ),
            _require_bool(
                self.global_epoch_header_state_removed,
                "global_epoch_header_state_removed",
                SupplyAuthWireContractError,
            ),
            _require_bool(
                self.dead_supply_epoch_service_typo_removed,
                "dead_supply_epoch_service_typo_removed",
                SupplyAuthWireContractError,
            ),
            _require_bool(
                self.auth_me_hosts_tenant_epoch_metadata,
                "auth_me_hosts_tenant_epoch_metadata",
                SupplyAuthWireContractError,
            ),
            _require_bool(
                self.auth_entra_oidc_exports_non_cloud_app_envs,
                "auth_entra_oidc_exports_non_cloud_app_envs",
                SupplyAuthWireContractError,
            ),
            _require_bool(
                self.forbidden_duplicate_export_absent,
                "forbidden_duplicate_export_absent",
                SupplyAuthWireContractError,
            ),
        )
        if not isinstance(self.verdict, SupplyAuthGateVerdict):
            raise SupplyAuthWireContractError(
                SupplyAuthErrorCode.INVALID_CONTRACT_FIELD,
                "verdict must be a SupplyAuthGateVerdict member.",
            )
        expected = SupplyAuthGateVerdict.PASS if all(flags) else SupplyAuthGateVerdict.FAIL
        if self.verdict is not expected:
            raise SupplyAuthWireContractError(
                SupplyAuthErrorCode.INVALID_CONTRACT_FIELD,
                "verdict disagrees with tenant-isolation closure flags.",
            )


@dataclass(frozen=True, slots=True)
class SupplyWireWalLsnMergeReceipt:
    """Frame 2B WAL-LSN query/header merge & canonical header verification receipt (SLM-88)."""

    wal_lsn_mode: SupplyWireWalLsnMode
    query_min_wal_lsn: str | None
    header_min_wal_lsn: str | None
    effective_min_wal_lsn: str | None
    committed_header_name: str
    is_read_route: bool
    http_status_code: int
    retry_after_seconds: int | None
    verdict: SupplyAuthGateVerdict

    def __post_init__(self) -> None:
        if not isinstance(self.wal_lsn_mode, SupplyWireWalLsnMode):
            raise SupplyWireWalLsnContractError(
                SupplyAuthErrorCode.INVALID_CONTRACT_FIELD,
                "wal_lsn_mode must be a SupplyWireWalLsnMode member.",
            )
        expected_eff = _compute_effective_wal_lsn(
            self.query_min_wal_lsn, self.header_min_wal_lsn
        )
        if self.effective_min_wal_lsn is not None:
            _parse_canonical_wal_lsn_to_uint64(self.effective_min_wal_lsn)
        if self.effective_min_wal_lsn != expected_eff:
            raise SupplyWireWalLsnContractError(
                SupplyAuthErrorCode.WAL_LSN_FORMAT_INVALID,
                "effective_min_wal_lsn must equal unsigned 64-bit max(query_min_wal_lsn, header_min_wal_lsn).",
            )
        hdr_name = _require_clean_str(
            self.committed_header_name,
            "committed_header_name",
            allow_empty=False,
            max_length=64,
            exc_cls=SupplyWireWalLsnContractError,
        )
        is_read = _require_bool(
            self.is_read_route, "is_read_route", SupplyWireWalLsnContractError
        )
        expected_read = self.wal_lsn_mode is not SupplyWireWalLsnMode.WRITE_STAMP_COMMITTED_WAL_LSN
        if is_read is not expected_read:
            raise SupplyWireWalLsnContractError(
                SupplyAuthErrorCode.INVALID_CONTRACT_FIELD,
                "is_read_route disagrees with wal_lsn_mode.",
            )
        code = _require_int(
            self.http_status_code,
            "http_status_code",
            200,
            503,
            SupplyWireWalLsnContractError,
        )
        if code not in (200, 422, 503):
            raise SupplyWireWalLsnContractError(
                SupplyAuthErrorCode.INVALID_CONTRACT_FIELD,
                "http_status_code must be 200, 422, or 503.",
            )
        if self.retry_after_seconds is not None:
            _require_int(
                self.retry_after_seconds,
                "retry_after_seconds",
                1,
                60,
                SupplyWireWalLsnContractError,
            )
        if not isinstance(self.verdict, SupplyAuthGateVerdict):
            raise SupplyWireWalLsnContractError(
                SupplyAuthErrorCode.INVALID_CONTRACT_FIELD,
                "verdict must be a SupplyAuthGateVerdict member.",
            )
        if self.verdict is SupplyAuthGateVerdict.PASS:
            if (
                code != 200
                or hdr_name != SUPPLY_COMMITTED_WAL_LSN_HEADER_NAME
                or self.retry_after_seconds is not None
            ):
                raise SupplyWireWalLsnContractError(
                    SupplyAuthErrorCode.WAL_LSN_HEADER_DRIFT_DETECTED,
                    "PASS WAL-LSN receipt requires status 200, canonical X-Committed-Wal-Lsn, and no Retry-After.",
                )
        elif code == 422:
            if hdr_name == SUPPLY_COMMITTED_WAL_LSN_HEADER_NAME or self.retry_after_seconds is not None:
                raise SupplyWireWalLsnContractError(
                    SupplyAuthErrorCode.INVALID_CONTRACT_FIELD,
                    "422 WAL-LSN FAIL receipt requires non-canonical header drift and retry_after_seconds=None.",
                )
        elif code == 503:
            if (
                hdr_name != SUPPLY_COMMITTED_WAL_LSN_HEADER_NAME
                or self.wal_lsn_mode
                not in (
                    SupplyWireWalLsnMode.READ_FENCE_MIN_WAL_LSN,
                    SupplyWireWalLsnMode.READ_ONLY_POST_FENCE,
                )
                or self.effective_min_wal_lsn is None
                or self.retry_after_seconds != SUPPLY_WAL_LSN_RETRY_AFTER_SECONDS
            ):
                raise SupplyWireWalLsnContractError(
                    SupplyAuthErrorCode.INVALID_CONTRACT_FIELD,
                    "503 WAL-LSN standby lag receipt requires DB read-fence mode, effective_min_wal_lsn, canonical header, and retry_after_seconds=1.",
                )
        else:
            raise SupplyWireWalLsnContractError(
                SupplyAuthErrorCode.INVALID_CONTRACT_FIELD,
                "FAIL WAL-LSN receipt cannot have http_status_code=200.",
            )


@dataclass(frozen=True, slots=True)
class SupplyRouterHygieneAuditReceipt:
    """Whole-gateway WAL-LSN (125 ops), stateless router hygiene & client.ts receipt (Schema #3)."""

    supply_get_route_count: int
    bridge_get_route_count: int
    supply_post_route_count: int
    bridge_post_route_count: int
    total_wire_ops_count: int
    wal_lsn_read_covered_count: int
    wal_lsn_write_covered_count: int
    preserved_passphrase_wipe_delete_count: int
    banned_param_drop_delete_count: int
    getattr_call_count: int
    maybe_await_site_count: int
    gateway_create_task_count: int
    pod_ram_preview_cache_present: bool
    fail_open_advisory_lock_present: bool
    cloud_env_topology_branch_present: bool
    silent_except_pass_count: int
    http200_error_mask_present: bool
    bool_as_int_coercion_count: int
    float_literal_count: int
    client_ts_direct_fetch_unified_count: int
    client_ts_ro_demand_exports_preserved_count: int
    shared_ro_demand_exports_preserved_count: int
    detected_defects: tuple[SupplyRouterHygieneDefectKind, ...]
    audited_at_utc_iso: str
    verdict: SupplyAuthGateVerdict

    def __post_init__(self) -> None:
        sg = _require_int(
            self.supply_get_route_count,
            "supply_get_route_count",
            0,
            512,
            SupplyWireWalLsnContractError,
        )
        bg = _require_int(
            self.bridge_get_route_count,
            "bridge_get_route_count",
            0,
            64,
            SupplyWireWalLsnContractError,
        )
        sp = _require_int(
            self.supply_post_route_count,
            "supply_post_route_count",
            0,
            512,
            SupplyWireWalLsnContractError,
        )
        bp = _require_int(
            self.bridge_post_route_count,
            "bridge_post_route_count",
            0,
            64,
            SupplyWireWalLsnContractError,
        )
        tot = _require_int(
            self.total_wire_ops_count,
            "total_wire_ops_count",
            0,
            1024,
            SupplyWireWalLsnContractError,
        )
        if sg + bg + sp + bp != tot:
            raise SupplyWireWalLsnContractError(
                SupplyAuthErrorCode.INVALID_CONTRACT_FIELD,
                "Route counts must sum exactly to total_wire_ops_count.",
            )
        w_read = _require_int(
            self.wal_lsn_read_covered_count,
            "wal_lsn_read_covered_count",
            0,
            576,
            SupplyWireWalLsnContractError,
        )
        w_write = _require_int(
            self.wal_lsn_write_covered_count,
            "wal_lsn_write_covered_count",
            0,
            576,
            SupplyWireWalLsnContractError,
        )
        if w_read > sg + bg or w_write > sp + bp:
            raise SupplyWireWalLsnContractError(
                SupplyAuthErrorCode.INVALID_CONTRACT_FIELD,
                "WAL-LSN covered counts cannot exceed total GET or POST route counts.",
            )
        wipes = _require_int(
            self.preserved_passphrase_wipe_delete_count,
            "preserved_passphrase_wipe_delete_count",
            0,
            32,
            SupplyWireWalLsnContractError,
        )
        drops = _require_int(
            self.banned_param_drop_delete_count,
            "banned_param_drop_delete_count",
            0,
            256,
            SupplyWireWalLsnContractError,
        )
        g_cnt = _require_int(
            self.getattr_call_count,
            "getattr_call_count",
            0,
            1024,
            SupplyWireWalLsnContractError,
        )
        ma_cnt = _require_int(
            self.maybe_await_site_count,
            "maybe_await_site_count",
            0,
            256,
            SupplyWireWalLsnContractError,
        )
        ct_cnt = _require_int(
            self.gateway_create_task_count,
            "gateway_create_task_count",
            0,
            256,
            SupplyWireWalLsnContractError,
        )
        ram_cache = _require_bool(
            self.pod_ram_preview_cache_present,
            "pod_ram_preview_cache_present",
            SupplyWireWalLsnContractError,
        )
        fail_open = _require_bool(
            self.fail_open_advisory_lock_present,
            "fail_open_advisory_lock_present",
            SupplyWireWalLsnContractError,
        )
        cloud_br = _require_bool(
            self.cloud_env_topology_branch_present,
            "cloud_env_topology_branch_present",
            SupplyWireWalLsnContractError,
        )
        sil_exc = _require_int(
            self.silent_except_pass_count,
            "silent_except_pass_count",
            0,
            256,
            SupplyWireWalLsnContractError,
        )
        mask_200 = _require_bool(
            self.http200_error_mask_present,
            "http200_error_mask_present",
            SupplyWireWalLsnContractError,
        )
        bool_int = _require_int(
            self.bool_as_int_coercion_count,
            "bool_as_int_coercion_count",
            0,
            256,
            SupplyWireWalLsnContractError,
        )
        flt_cnt = _require_int(
            self.float_literal_count,
            "float_literal_count",
            0,
            256,
            SupplyWireWalLsnContractError,
        )
        cli_uni = _require_int(
            self.client_ts_direct_fetch_unified_count,
            "client_ts_direct_fetch_unified_count",
            0,
            64,
            SupplyWireWalLsnContractError,
        )
        cli_ro_exp = _require_int(
            self.client_ts_ro_demand_exports_preserved_count,
            "client_ts_ro_demand_exports_preserved_count",
            0,
            64,
            SupplyWireWalLsnContractError,
        )
        shared_ro_exp = _require_int(
            self.shared_ro_demand_exports_preserved_count,
            "shared_ro_demand_exports_preserved_count",
            0,
            128,
            SupplyWireWalLsnContractError,
        )
        if not isinstance(self.detected_defects, tuple):
            raise SupplyWireWalLsnContractError(
                SupplyAuthErrorCode.INVALID_CONTRACT_FIELD,
                "detected_defects must be a sorted tuple of SupplyRouterHygieneDefectKind.",
            )
        seen: set[SupplyRouterHygieneDefectKind] = set()
        prev_val: str | None = None
        for d in self.detected_defects:
            if not isinstance(d, SupplyRouterHygieneDefectKind):
                raise SupplyWireWalLsnContractError(
                    SupplyAuthErrorCode.INVALID_CONTRACT_FIELD,
                    "detected_defects elements must be SupplyRouterHygieneDefectKind members.",
                )
            if d in seen:
                raise SupplyWireWalLsnContractError(
                    SupplyAuthErrorCode.INVALID_CONTRACT_FIELD,
                    f"Duplicate defect {d.value} in detected_defects.",
                )
            if prev_val is not None and d.value < prev_val:
                raise SupplyWireWalLsnContractError(
                    SupplyAuthErrorCode.INVALID_CONTRACT_FIELD,
                    "detected_defects must be sorted in ascending ASCII order.",
                )
            seen.add(d)
            prev_val = d.value
        _require_iso_utc_timestamp(
            self.audited_at_utc_iso, "audited_at_utc_iso", SupplyWireWalLsnContractError
        )
        if not isinstance(self.verdict, SupplyAuthGateVerdict):
            raise SupplyWireWalLsnContractError(
                SupplyAuthErrorCode.INVALID_CONTRACT_FIELD,
                "verdict must be a SupplyAuthGateVerdict member.",
            )
        expected_defects = _compute_router_hygiene_defects(
            sg=sg,
            bg=bg,
            sp=sp,
            bp=bp,
            w_read=w_read,
            w_write=w_write,
            wipes=wipes,
            drops=drops,
            g_cnt=g_cnt,
            ma_cnt=ma_cnt,
            ct_cnt=ct_cnt,
            ram_cache=ram_cache,
            fail_open=fail_open,
            cloud_br=cloud_br,
            sil_exc=sil_exc,
            mask_200=mask_200,
            bool_int=bool_int,
            flt_cnt=flt_cnt,
            cli_uni=cli_uni,
            cli_ro_exp=cli_ro_exp,
            shared_ro_exp=shared_ro_exp,
        )
        if self.detected_defects != expected_defects:
            raise SupplyWireWalLsnContractError(
                SupplyAuthErrorCode.ROUTER_RUNTIME_HYGIENE_VIOLATION,
                "detected_defects must exactly match the deterministic defect set implied by hygiene metrics.",
            )
        expected_verdict = (
            SupplyAuthGateVerdict.PASS if not expected_defects else SupplyAuthGateVerdict.FAIL
        )
        if self.verdict is not expected_verdict:
            raise SupplyWireWalLsnContractError(
                SupplyAuthErrorCode.ROUTER_RUNTIME_HYGIENE_VIOLATION,
                "verdict disagrees with computed router hygiene defects.",
            )


@dataclass(frozen=True, slots=True)
class SupplyAuthClientFetchClassification:
    """Deterministic error classification for web/src/api/client.ts direct fetch() helpers."""

    http_status_code: int
    parsed_error_code: str
    has_in_memory_bearer: bool
    attempt_number: int
    max_attempts: int
    action: SupplyAuthClientFetchAction
    clear_session_cookie: bool
    allow_retry: bool

    def __post_init__(self) -> None:
        code = _require_int(
            self.http_status_code, "http_status_code", 400, 599, SupplyAuthWireContractError
        )
        err_code = _require_clean_str(
            self.parsed_error_code,
            "parsed_error_code",
            allow_empty=True,
            max_length=96,
            exc_cls=SupplyAuthWireContractError,
        )
        if err_code != err_code.strip().upper():
            raise SupplyAuthWireContractError(
                SupplyAuthErrorCode.INVALID_CONTRACT_FIELD,
                "parsed_error_code must be normalized stripped uppercase.",
            )
        has_bearer = _require_bool(
            self.has_in_memory_bearer, "has_in_memory_bearer", SupplyAuthWireContractError
        )
        att = _require_int(
            self.attempt_number, "attempt_number", 1, 16, SupplyAuthWireContractError
        )
        mx = _require_int(self.max_attempts, "max_attempts", 1, 16, SupplyAuthWireContractError)
        if att > mx:
            raise SupplyAuthWireContractError(
                SupplyAuthErrorCode.INVALID_CONTRACT_FIELD,
                "attempt_number cannot exceed max_attempts.",
            )
        if not isinstance(self.action, SupplyAuthClientFetchAction):
            raise SupplyAuthWireContractError(
                SupplyAuthErrorCode.INVALID_CONTRACT_FIELD,
                "action must be a SupplyAuthClientFetchAction member.",
            )
        clr = _require_bool(
            self.clear_session_cookie, "clear_session_cookie", SupplyAuthWireContractError
        )
        rty = _require_bool(self.allow_retry, "allow_retry", SupplyAuthWireContractError)
        expected_action, expected_clr, expected_rty = _classify_client_fetch_tuple(
            http_status_code=code,
            normalized_error_code=err_code,
            has_in_memory_bearer=has_bearer,
            attempt_number=att,
            max_attempts=mx,
        )
        if (self.action, clr, rty) != (expected_action, expected_clr, expected_rty):
            raise SupplyAuthWireContractError(
                SupplyAuthErrorCode.CLIENT_WIRE_AUTH_BYPASS_DETECTED,
                "action/clear_session_cookie/allow_retry disagrees with canonical client.ts error classification.",
            )


# ---------------------------------------------------------------------------
# Pure Deterministic Ring-0 Evaluators (7 — 0 Embedded Proof Drivers)
# ---------------------------------------------------------------------------


def evaluate_supply_csrf_gate(req: SupplyCsrfEvaluationInput) -> SupplyCsrfEvaluationReceipt:
    """Evaluates cookie-conditional (upload, test_ca05-safe) vs unconditional Supply CSRF."""
    if not isinstance(req, SupplyCsrfEvaluationInput):
        raise SupplyCsrfPolicyError(
            SupplyAuthErrorCode.INVALID_CONTRACT_FIELD,
            "req must be a SupplyCsrfEvaluationInput.",
        )
    raw_hdr = req.x_requested_with_value
    hdr_stripped = raw_hdr.strip() if raw_hdr is not None else ""
    hdr_present = bool(hdr_stripped)
    hdr_valid = hdr_stripped == SUPPLY_CSRF_HEADER_CANONICAL_VALUE
    bearer_compat = req.enforcement_mode in (
        SupplyCsrfEnforcementMode.NONE_SAFE_READ,
        SupplyCsrfEnforcementMode.COOKIE_CONDITIONAL_OR_VALID_HEADER,
    )

    if req.enforcement_mode is SupplyCsrfEnforcementMode.NONE_SAFE_READ:
        passed = True
    elif req.enforcement_mode is SupplyCsrfEnforcementMode.COOKIE_CONDITIONAL_OR_VALID_HEADER:
        # Matches app.py:233-252: cookie w/o bearer MUST have valid header + same-origin;
        # any explicitly sent non-canonical header ALWAYS fails 403 even on Bearer.
        if req.has_session_cookie and not req.has_bearer_authorization:
            passed = hdr_valid and req.origin_or_referer_same_origin
        elif hdr_present and not hdr_valid:
            passed = False
        else:
            passed = True
    else:
        # UNCONDITIONAL_CUSTOM_HEADER (other 7 Supply routers + manual_draft_bridge_router)
        if req.has_session_cookie and not req.has_bearer_authorization:
            passed = hdr_valid and req.origin_or_referer_same_origin
        else:
            passed = hdr_valid

    return SupplyCsrfEvaluationReceipt(
        http_method=req.http_method,
        enforcement_mode=req.enforcement_mode,
        cookie_authenticated=req.has_session_cookie,
        bearer_authenticated=req.has_bearer_authorization,
        custom_header_valid=hdr_valid,
        origin_same_origin=req.origin_or_referer_same_origin,
        http_status_code=200 if passed else 403,
        error_code="" if passed else SupplyAuthErrorCode.CSRF_HEADER_MISSING_OR_INVALID.value,
        bearer_without_custom_header_compatible=bearer_compat,
        evaluated_at_utc_iso=req.evaluated_at_utc_iso,
        verdict=SupplyAuthGateVerdict.PASS if passed else SupplyAuthGateVerdict.FAIL,
    )


def evaluate_supply_step_up_and_dual_actor(
    req: SupplyStepUpEvaluationInput,
) -> SupplyStepUpEvaluationReceipt:
    """Evaluates declarative <= 900s / <= 3600s step-up and RS256 dual-actor separation."""
    if not isinstance(req, SupplyStepUpEvaluationInput):
        raise SupplyStepUpPolicyError(
            SupplyAuthErrorCode.INVALID_CONTRACT_FIELD,
            "req must be a SupplyStepUpEvaluationInput.",
        )

    if req.step_up_tier is SupplyStepUpTierKind.NONE:
        max_age = 0
    elif req.step_up_tier is SupplyStepUpTierKind.DECLARATIVE_900S_STRICT:
        max_age = SUPPLY_STEP_UP_STRICT_MAX_AGE_SECONDS
    elif req.step_up_tier is SupplyStepUpTierKind.CONDITIONAL_LANE23_900S:
        max_age = SUPPLY_STEP_UP_STRICT_MAX_AGE_SECONDS if req.is_lane2_or_3_action else 0
    else:
        max_age = (
            SUPPLY_EMERGENCY_BRAKE_RESUME_MAX_AGE_SECONDS
            if req.is_brake_resume_action
            else SUPPLY_EMERGENCY_BRAKE_ENGAGE_MAX_AGE_SECONDS
        )

    # 1. Primary step-up check executes strictly BEFORE body/dual-actor checks (401 beats 422)
    if max_age > 0 and req.primary_auth_age_seconds > max_age:
        return SupplyStepUpEvaluationReceipt(
            route_path=req.route_path,
            step_up_tier=req.step_up_tier,
            dual_actor_mode=req.dual_actor_mode,
            required_max_auth_age_seconds=max_age,
            primary_auth_age_seconds=req.primary_auth_age_seconds,
            http_status_code=401,
            error_code=SUPPLY_STEP_UP_ERROR_CODE,
            www_authenticate_header=SUPPLY_STEP_UP_WWW_AUTHENTICATE,
            preserves_session_cookie=True,
            dual_actor_verified=False,
            evaluated_at_utc_iso=req.evaluated_at_utc_iso,
            verdict=SupplyAuthGateVerdict.FAIL,
        )

    # 2. Dual-actor cryptographic verification (parity with auth_entra_oidc.py:809-916)
    needs_secondary = (
        req.dual_actor_mode is SupplyAuthDualActorMode.REQUIRED_PROPOSER_HEADER_SINGLE_RTT
        or (
            req.dual_actor_mode
            is SupplyAuthDualActorMode.TWO_TOUCH_CAS_OR_OPTIONAL_SECONDARY_HEADER
            and req.secondary_header_present
        )
    )
    if not needs_secondary:
        return SupplyStepUpEvaluationReceipt(
            route_path=req.route_path,
            step_up_tier=req.step_up_tier,
            dual_actor_mode=req.dual_actor_mode,
            required_max_auth_age_seconds=max_age,
            primary_auth_age_seconds=req.primary_auth_age_seconds,
            http_status_code=200,
            error_code="",
            www_authenticate_header="",
            preserves_session_cookie=True,
            dual_actor_verified=False,
            evaluated_at_utc_iso=req.evaluated_at_utc_iso,
            verdict=SupplyAuthGateVerdict.PASS,
        )

    if not req.secondary_header_present:
        return SupplyStepUpEvaluationReceipt(
            route_path=req.route_path,
            step_up_tier=req.step_up_tier,
            dual_actor_mode=req.dual_actor_mode,
            required_max_auth_age_seconds=max_age,
            primary_auth_age_seconds=req.primary_auth_age_seconds,
            http_status_code=401,
            error_code=SUPPLY_SECONDARY_BEARER_ERROR_CODE,
            www_authenticate_header=SUPPLY_SECONDARY_BEARER_WWW_AUTHENTICATE,
            preserves_session_cookie=True,
            dual_actor_verified=False,
            evaluated_at_utc_iso=req.evaluated_at_utc_iso,
            verdict=SupplyAuthGateVerdict.FAIL,
        )

    sec_age = req.secondary_auth_age_seconds
    if sec_age is None or sec_age > SUPPLY_STEP_UP_STRICT_MAX_AGE_SECONDS:
        return SupplyStepUpEvaluationReceipt(
            route_path=req.route_path,
            step_up_tier=req.step_up_tier,
            dual_actor_mode=req.dual_actor_mode,
            required_max_auth_age_seconds=max_age,
            primary_auth_age_seconds=req.primary_auth_age_seconds,
            http_status_code=401,
            error_code=SUPPLY_STEP_UP_ERROR_CODE,
            www_authenticate_header=SUPPLY_STEP_UP_WWW_AUTHENTICATE,
            preserves_session_cookie=True,
            dual_actor_verified=False,
            evaluated_at_utc_iso=req.evaluated_at_utc_iso,
            verdict=SupplyAuthGateVerdict.FAIL,
        )

    dual_separation_ok = (
        req.secondary_tenant_id == req.primary_tenant_id
        and req.secondary_entra_tid == req.primary_entra_tid
        and req.secondary_entra_oid != req.primary_entra_oid
        and req.secondary_token_uti_sha256 != req.primary_token_uti_sha256
        and req.secondary_has_required_permission
    )
    if not dual_separation_ok:
        return SupplyStepUpEvaluationReceipt(
            route_path=req.route_path,
            step_up_tier=req.step_up_tier,
            dual_actor_mode=req.dual_actor_mode,
            required_max_auth_age_seconds=max_age,
            primary_auth_age_seconds=req.primary_auth_age_seconds,
            http_status_code=403,
            error_code=SupplyAuthErrorCode.DUAL_PERSON_SEPARATION_VIOLATION.value,
            www_authenticate_header="",
            preserves_session_cookie=True,
            dual_actor_verified=False,
            evaluated_at_utc_iso=req.evaluated_at_utc_iso,
            verdict=SupplyAuthGateVerdict.FAIL,
        )

    return SupplyStepUpEvaluationReceipt(
        route_path=req.route_path,
        step_up_tier=req.step_up_tier,
        dual_actor_mode=req.dual_actor_mode,
        required_max_auth_age_seconds=max_age,
        primary_auth_age_seconds=req.primary_auth_age_seconds,
        http_status_code=200,
        error_code="",
        www_authenticate_header="",
        preserves_session_cookie=True,
        dual_actor_verified=True,
        evaluated_at_utc_iso=req.evaluated_at_utc_iso,
        verdict=SupplyAuthGateVerdict.PASS,
    )


def evaluate_supply_role_filter_narrowing(
    *,
    granted_roles: tuple[str, ...],
    requested_filter_header: str | None,
) -> SupplyAuthRoleFilterReceipt:
    """Enforces production-active monotone narrowing of X-Active-Role-Filter (SLM-87)."""
    granted_sorted = tuple(
        sorted(
            _require_role_tuple(
                granted_roles,
                "granted_roles",
                require_sorted_unique=False,
                exc_cls=SupplyAuthWireContractError,
            )
        )
    )
    if requested_filter_header is None:
        return SupplyAuthRoleFilterReceipt(
            granted_roles=granted_sorted,
            requested_filter_roles=(),
            effective_roles=granted_sorted,
            applies_to_secondary_actor=False,
            http_status_code=200,
            verdict=SupplyAuthGateVerdict.PASS,
        )
    cleaned = _require_clean_str(
        requested_filter_header,
        "requested_filter_header",
        allow_empty=True,
        max_length=256,
        exc_cls=SupplyAuthWireContractError,
    ).strip()
    if not cleaned or cleaned.upper() == "ALL":
        return SupplyAuthRoleFilterReceipt(
            granted_roles=granted_sorted,
            requested_filter_roles=(),
            effective_roles=granted_sorted,
            applies_to_secondary_actor=False,
            http_status_code=200,
            verdict=SupplyAuthGateVerdict.PASS,
        )

    parsed_tokens: list[str] = []
    for raw_tok in cleaned.split(","):
        tok = raw_tok.strip().upper()
        if not tok:
            continue
        if _ROLE_TOKEN_RE.match(tok) is None:
            return SupplyAuthRoleFilterReceipt(
                granted_roles=granted_sorted,
                requested_filter_roles=(),
                effective_roles=(),
                applies_to_secondary_actor=False,
                http_status_code=403,
                verdict=SupplyAuthGateVerdict.FAIL,
            )
        parsed_tokens.append(tok)

    requested_sorted = tuple(sorted(set(parsed_tokens)))
    if not requested_sorted:
        return SupplyAuthRoleFilterReceipt(
            granted_roles=granted_sorted,
            requested_filter_roles=(),
            effective_roles=granted_sorted,
            applies_to_secondary_actor=False,
            http_status_code=200,
            verdict=SupplyAuthGateVerdict.PASS,
        )
    if not set(requested_sorted).issubset(set(granted_sorted)):
        return SupplyAuthRoleFilterReceipt(
            granted_roles=granted_sorted,
            requested_filter_roles=requested_sorted,
            effective_roles=(),
            applies_to_secondary_actor=False,
            http_status_code=403,
            verdict=SupplyAuthGateVerdict.FAIL,
        )
    return SupplyAuthRoleFilterReceipt(
        granted_roles=granted_sorted,
        requested_filter_roles=requested_sorted,
        effective_roles=requested_sorted,
        applies_to_secondary_actor=False,
        http_status_code=200,
        verdict=SupplyAuthGateVerdict.PASS,
    )


def audit_supply_tenant_isolation_and_auth_config(
    *,
    req_tenant_id_field_absent: bool,
    global_epoch_header_state_removed: bool,
    dead_supply_epoch_service_typo_removed: bool,
    auth_me_hosts_tenant_epoch_metadata: bool,
    auth_entra_oidc_all_exports: tuple[str, ...],
) -> SupplyAuthTenantIsolationReceipt:
    """Verifies SLM-87 zero-IDOR, public /auth/config purge & auth_entra_oidc.__all__ parity."""
    if not isinstance(auth_entra_oidc_all_exports, tuple):
        raise SupplyAuthWireContractError(
            SupplyAuthErrorCode.INVALID_CONTRACT_FIELD,
            "auth_entra_oidc_all_exports must be a tuple[str, ...].",
        )
    cleaned_exports: set[str] = set()
    for sym in auth_entra_oidc_all_exports:
        cleaned_exports.add(
            _require_clean_str(
                sym,
                "auth_entra_oidc_all_exports[]",
                allow_empty=False,
                max_length=128,
                exc_cls=SupplyAuthWireContractError,
            )
        )
    has_canonical = CANONICAL_SUPPLY_AUTH_ENTRA_EXPORT_NAME in cleaned_exports
    lacks_forbidden = FORBIDDEN_SUPPLY_AUTH_ENTRA_EXPORT_NAME not in cleaned_exports
    all_ok = (
        _require_bool(
            req_tenant_id_field_absent,
            "req_tenant_id_field_absent",
            SupplyAuthWireContractError,
        )
        and _require_bool(
            global_epoch_header_state_removed,
            "global_epoch_header_state_removed",
            SupplyAuthWireContractError,
        )
        and _require_bool(
            dead_supply_epoch_service_typo_removed,
            "dead_supply_epoch_service_typo_removed",
            SupplyAuthWireContractError,
        )
        and _require_bool(
            auth_me_hosts_tenant_epoch_metadata,
            "auth_me_hosts_tenant_epoch_metadata",
            SupplyAuthWireContractError,
        )
        and has_canonical
        and lacks_forbidden
    )
    return SupplyAuthTenantIsolationReceipt(
        req_tenant_id_field_absent=req_tenant_id_field_absent,
        global_epoch_header_state_removed=global_epoch_header_state_removed,
        dead_supply_epoch_service_typo_removed=dead_supply_epoch_service_typo_removed,
        auth_me_hosts_tenant_epoch_metadata=auth_me_hosts_tenant_epoch_metadata,
        auth_entra_oidc_exports_non_cloud_app_envs=has_canonical,
        forbidden_duplicate_export_absent=lacks_forbidden,
        verdict=SupplyAuthGateVerdict.PASS if all_ok else SupplyAuthGateVerdict.FAIL,
    )


def resolve_supply_wire_wal_lsn_headers(
    *,
    wal_lsn_mode: SupplyWireWalLsnMode,
    query_min_wal_lsn: str | None,
    header_min_wal_lsn: str | None,
    committed_header_name: str,
    standby_fence_available: bool = True,
) -> SupplyWireWalLsnMergeReceipt:
    """Merges query/header WAL-LSN (max-LSN) and enforces canonical X-Committed-Wal-Lsn."""
    if not isinstance(wal_lsn_mode, SupplyWireWalLsnMode):
        raise SupplyWireWalLsnContractError(
            SupplyAuthErrorCode.INVALID_CONTRACT_FIELD,
            "wal_lsn_mode must be a SupplyWireWalLsnMode member.",
        )
    _require_bool(
        standby_fence_available, "standby_fence_available", SupplyWireWalLsnContractError
    )
    hdr_name = _require_clean_str(
        committed_header_name,
        "committed_header_name",
        allow_empty=False,
        max_length=64,
        exc_cls=SupplyWireWalLsnContractError,
    )
    is_read_route = wal_lsn_mode is not SupplyWireWalLsnMode.WRITE_STAMP_COMMITTED_WAL_LSN
    eff_lsn = _compute_effective_wal_lsn(query_min_wal_lsn, header_min_wal_lsn)

    if hdr_name != SUPPLY_COMMITTED_WAL_LSN_HEADER_NAME:
        return SupplyWireWalLsnMergeReceipt(
            wal_lsn_mode=wal_lsn_mode,
            query_min_wal_lsn=query_min_wal_lsn,
            header_min_wal_lsn=header_min_wal_lsn,
            effective_min_wal_lsn=eff_lsn,
            committed_header_name=hdr_name,
            is_read_route=is_read_route,
            http_status_code=422,
            retry_after_seconds=None,
            verdict=SupplyAuthGateVerdict.FAIL,
        )

    uses_db_fence = wal_lsn_mode in (
        SupplyWireWalLsnMode.READ_FENCE_MIN_WAL_LSN,
        SupplyWireWalLsnMode.READ_ONLY_POST_FENCE,
    )
    if uses_db_fence and eff_lsn is not None and not standby_fence_available:
        return SupplyWireWalLsnMergeReceipt(
            wal_lsn_mode=wal_lsn_mode,
            query_min_wal_lsn=query_min_wal_lsn,
            header_min_wal_lsn=header_min_wal_lsn,
            effective_min_wal_lsn=eff_lsn,
            committed_header_name=hdr_name,
            is_read_route=is_read_route,
            http_status_code=503,
            retry_after_seconds=SUPPLY_WAL_LSN_RETRY_AFTER_SECONDS,
            verdict=SupplyAuthGateVerdict.FAIL,
        )

    return SupplyWireWalLsnMergeReceipt(
        wal_lsn_mode=wal_lsn_mode,
        query_min_wal_lsn=query_min_wal_lsn,
        header_min_wal_lsn=header_min_wal_lsn,
        effective_min_wal_lsn=eff_lsn,
        committed_header_name=hdr_name,
        is_read_route=is_read_route,
        http_status_code=200,
        retry_after_seconds=None,
        verdict=SupplyAuthGateVerdict.PASS,
    )


def audit_supply_router_runtime_hygiene(
    *,
    supply_get_route_count: int,
    bridge_get_route_count: int,
    supply_post_route_count: int,
    bridge_post_route_count: int,
    wal_lsn_read_covered_count: int,
    wal_lsn_write_covered_count: int,
    preserved_passphrase_wipe_delete_count: int,
    banned_param_drop_delete_count: int,
    getattr_call_count: int,
    maybe_await_site_count: int,
    gateway_create_task_count: int,
    pod_ram_preview_cache_present: bool,
    fail_open_advisory_lock_present: bool,
    cloud_env_topology_branch_present: bool,
    silent_except_pass_count: int,
    http200_error_mask_present: bool,
    bool_as_int_coercion_count: int,
    float_literal_count: int,
    client_ts_direct_fetch_unified_count: int,
    client_ts_ro_demand_exports_preserved_count: int,
    shared_ro_demand_exports_preserved_count: int,
    audited_at_utc_iso: str,
) -> SupplyRouterHygieneAuditReceipt:
    """Evaluates whole-gateway WAL-LSN (125 ops), stateless hygiene & client.ts closure."""
    sg = _require_int(
        supply_get_route_count, "supply_get_route_count", 0, 512, SupplyWireWalLsnContractError
    )
    bg = _require_int(
        bridge_get_route_count, "bridge_get_route_count", 0, 64, SupplyWireWalLsnContractError
    )
    sp = _require_int(
        supply_post_route_count,
        "supply_post_route_count",
        0,
        512,
        SupplyWireWalLsnContractError,
    )
    bp = _require_int(
        bridge_post_route_count, "bridge_post_route_count", 0, 64, SupplyWireWalLsnContractError
    )
    w_read = _require_int(
        wal_lsn_read_covered_count,
        "wal_lsn_read_covered_count",
        0,
        576,
        SupplyWireWalLsnContractError,
    )
    w_write = _require_int(
        wal_lsn_write_covered_count,
        "wal_lsn_write_covered_count",
        0,
        576,
        SupplyWireWalLsnContractError,
    )
    if w_read > sg + bg or w_write > sp + bp:
        raise SupplyWireWalLsnContractError(
            SupplyAuthErrorCode.INVALID_CONTRACT_FIELD,
            "WAL-LSN covered counts cannot exceed total GET or POST route counts.",
        )
    wipes = _require_int(
        preserved_passphrase_wipe_delete_count,
        "preserved_passphrase_wipe_delete_count",
        0,
        32,
        SupplyWireWalLsnContractError,
    )
    drops = _require_int(
        banned_param_drop_delete_count,
        "banned_param_drop_delete_count",
        0,
        256,
        SupplyWireWalLsnContractError,
    )
    g_cnt = _require_int(
        getattr_call_count, "getattr_call_count", 0, 1024, SupplyWireWalLsnContractError
    )
    ma_cnt = _require_int(
        maybe_await_site_count, "maybe_await_site_count", 0, 256, SupplyWireWalLsnContractError
    )
    ct_cnt = _require_int(
        gateway_create_task_count,
        "gateway_create_task_count",
        0,
        256,
        SupplyWireWalLsnContractError,
    )
    ram_cache = _require_bool(
        pod_ram_preview_cache_present,
        "pod_ram_preview_cache_present",
        SupplyWireWalLsnContractError,
    )
    fail_open = _require_bool(
        fail_open_advisory_lock_present,
        "fail_open_advisory_lock_present",
        SupplyWireWalLsnContractError,
    )
    cloud_br = _require_bool(
        cloud_env_topology_branch_present,
        "cloud_env_topology_branch_present",
        SupplyWireWalLsnContractError,
    )
    sil_exc = _require_int(
        silent_except_pass_count,
        "silent_except_pass_count",
        0,
        256,
        SupplyWireWalLsnContractError,
    )
    mask_200 = _require_bool(
        http200_error_mask_present,
        "http200_error_mask_present",
        SupplyWireWalLsnContractError,
    )
    bool_int = _require_int(
        bool_as_int_coercion_count,
        "bool_as_int_coercion_count",
        0,
        256,
        SupplyWireWalLsnContractError,
    )
    flt_cnt = _require_int(
        float_literal_count, "float_literal_count", 0, 256, SupplyWireWalLsnContractError
    )
    cli_uni = _require_int(
        client_ts_direct_fetch_unified_count,
        "client_ts_direct_fetch_unified_count",
        0,
        64,
        SupplyWireWalLsnContractError,
    )
    cli_ro_exp = _require_int(
        client_ts_ro_demand_exports_preserved_count,
        "client_ts_ro_demand_exports_preserved_count",
        0,
        64,
        SupplyWireWalLsnContractError,
    )
    shared_ro_exp = _require_int(
        shared_ro_demand_exports_preserved_count,
        "shared_ro_demand_exports_preserved_count",
        0,
        128,
        SupplyWireWalLsnContractError,
    )
    ts = _require_iso_utc_timestamp(
        audited_at_utc_iso, "audited_at_utc_iso", SupplyWireWalLsnContractError
    )

    sorted_defects = _compute_router_hygiene_defects(
        sg=sg,
        bg=bg,
        sp=sp,
        bp=bp,
        w_read=w_read,
        w_write=w_write,
        wipes=wipes,
        drops=drops,
        g_cnt=g_cnt,
        ma_cnt=ma_cnt,
        ct_cnt=ct_cnt,
        ram_cache=ram_cache,
        fail_open=fail_open,
        cloud_br=cloud_br,
        sil_exc=sil_exc,
        mask_200=mask_200,
        bool_int=bool_int,
        flt_cnt=flt_cnt,
        cli_uni=cli_uni,
        cli_ro_exp=cli_ro_exp,
        shared_ro_exp=shared_ro_exp,
    )
    return SupplyRouterHygieneAuditReceipt(
        supply_get_route_count=sg,
        bridge_get_route_count=bg,
        supply_post_route_count=sp,
        bridge_post_route_count=bp,
        total_wire_ops_count=sg + bg + sp + bp,
        wal_lsn_read_covered_count=w_read,
        wal_lsn_write_covered_count=w_write,
        preserved_passphrase_wipe_delete_count=wipes,
        banned_param_drop_delete_count=drops,
        getattr_call_count=g_cnt,
        maybe_await_site_count=ma_cnt,
        gateway_create_task_count=ct_cnt,
        pod_ram_preview_cache_present=ram_cache,
        fail_open_advisory_lock_present=fail_open,
        cloud_env_topology_branch_present=cloud_br,
        silent_except_pass_count=sil_exc,
        http200_error_mask_present=mask_200,
        bool_as_int_coercion_count=bool_int,
        float_literal_count=flt_cnt,
        client_ts_direct_fetch_unified_count=cli_uni,
        client_ts_ro_demand_exports_preserved_count=cli_ro_exp,
        shared_ro_demand_exports_preserved_count=shared_ro_exp,
        detected_defects=sorted_defects,
        audited_at_utc_iso=ts,
        verdict=(
            SupplyAuthGateVerdict.PASS
            if len(sorted_defects) == 0
            else SupplyAuthGateVerdict.FAIL
        ),
    )


def classify_supply_client_fetch_response(
    *,
    http_status_code: int,
    parsed_error_code: str | None,
    has_in_memory_bearer: bool,
    attempt_number: int,
    max_attempts: int,
) -> SupplyAuthClientFetchClassification:
    """Canonical Ring-0 specification of web/src/api/client.ts classifyAuthAndRevocationError()."""
    code = _require_int(
        http_status_code, "http_status_code", 400, 599, SupplyAuthWireContractError
    )
    err_code = (
        _require_clean_str(
            parsed_error_code,
            "parsed_error_code",
            allow_empty=True,
            max_length=96,
            exc_cls=SupplyAuthWireContractError,
        )
        .strip()
        .upper()
        if parsed_error_code is not None
        else ""
    )
    has_bearer = _require_bool(
        has_in_memory_bearer, "has_in_memory_bearer", SupplyAuthWireContractError
    )
    att = _require_int(attempt_number, "attempt_number", 1, 16, SupplyAuthWireContractError)
    mx = _require_int(max_attempts, "max_attempts", 1, 16, SupplyAuthWireContractError)
    if att > mx:
        raise SupplyAuthWireContractError(
            SupplyAuthErrorCode.INVALID_CONTRACT_FIELD,
            "attempt_number cannot exceed max_attempts.",
        )
    action, clr, rty = _classify_client_fetch_tuple(
        http_status_code=code,
        normalized_error_code=err_code,
        has_in_memory_bearer=has_bearer,
        attempt_number=att,
        max_attempts=mx,
    )
    return SupplyAuthClientFetchClassification(
        http_status_code=code,
        parsed_error_code=err_code,
        has_in_memory_bearer=has_bearer,
        attempt_number=att,
        max_attempts=mx,
        action=action,
        clear_session_cookie=clr,
        allow_retry=rty,
    )


__all__: Final[tuple[str, ...]] = (
    "CANONICAL_SUPPLY_403_SWALLOW_SITES",
    "CANONICAL_SUPPLY_APP_EXCEPTION_HANDLERS",
    "CANONICAL_SUPPLY_AUTH_ENTRA_EXPORT_NAME",
    "CANONICAL_SUPPLY_CLIENT_TS_401_WIPE_LINES",
    "CANONICAL_SUPPLY_DEFENSE_IN_DEPTH_PERMISSION_ERROR_SITES",
    "CANONICAL_SUPPLY_PASSPHRASE_WIPE_LINES",
    "FORBIDDEN_SUPPLY_AUTH_ENTRA_EXPORT_NAME",
    "PG_BIGINT_MAX",
    "PG_BIGINT_MIN",
    "SUPPLY_BARE_PRINCIPAL_DISCOVERY_POST_COUNT",
    "SUPPLY_BARE_PRINCIPAL_TOTAL_POST_COUNT",
    "SUPPLY_BARE_PRINCIPAL_UPLOAD_POST_COUNT",
    "SUPPLY_BRIDGE_GET_ROUTE_COUNT",
    "SUPPLY_BRIDGE_POST_ROUTE_COUNT",
    "SUPPLY_CLIENT_TS_401_WIPE_BUG_COUNT",
    "SUPPLY_CLIENT_TS_DIRECT_BACKEND_FETCH_COUNT",
    "SUPPLY_CLIENT_TS_RO_DEMAND_FROZEN_EXPORT_COUNT",
    "SUPPLY_COMMITTED_WAL_LSN_HEADER_NAME",
    "SUPPLY_CORE_FIVE_FILE_RO_DEMAND_EXPORT_COUNT",
    "SUPPLY_COUNTERSIGNER_AUTH_HEADER_NAME",
    "SUPPLY_CSRF_HEADER_CANONICAL_VALUE",
    "SUPPLY_CSRF_HEADER_NAME",
    "SUPPLY_EMERGENCY_BRAKE_ENGAGE_MAX_AGE_SECONDS",
    "SUPPLY_EMERGENCY_BRAKE_RESUME_MAX_AGE_SECONDS",
    "SUPPLY_LEGACY_DRIFTED_WAL_LSN_HEADER_NAME",
    "SUPPLY_MIN_WAL_LSN_HEADER_NAME",
    "SUPPLY_MIN_WAL_LSN_QUERY_PARAM",
    "SUPPLY_PRESERVED_PASSPHRASE_WIPE_DELETE_COUNT",
    "SUPPLY_PROPOSER_AUTH_HEADER_NAME",
    "SUPPLY_PURGED_PARAM_DROP_DELETE_COUNT",
    "SUPPLY_PURGED_ROUTER_GETATTR_COUNT",
    "SUPPLY_PURGED_ROUTER_MAYBE_AWAIT_COUNT",
    "SUPPLY_REVOCATION_UNAVAILABLE_ERROR_CODE",
    "SUPPLY_ROLE_FILTER_HEADER_NAME",
    "SUPPLY_SECONDARY_BEARER_ERROR_CODE",
    "SUPPLY_SECONDARY_BEARER_WWW_AUTHENTICATE",
    "SUPPLY_SHARED_KERNEL_BARREL_TARGET_COUNT",
    "SUPPLY_STEP_UP_403_SWALLOW_SITE_COUNT",
    "SUPPLY_STEP_UP_ERROR_CODE",
    "SUPPLY_STEP_UP_STRICT_MAX_AGE_SECONDS",
    "SUPPLY_STEP_UP_WWW_AUTHENTICATE",
    "SUPPLY_TARGET_GET_ROUTE_COUNT",
    "SUPPLY_TARGET_POST_ROUTE_COUNT",
    "SUPPLY_TOTAL_SHARED_RO_DEMAND_FROZEN_EXPORT_COUNT",
    "SUPPLY_TOTAL_WIRE_OPS_COUNT",
    "SUPPLY_UNGUARDED_PERMISSION_ERROR_SITE_COUNT",
    "SUPPLY_WAL_LSN_RETRY_AFTER_SECONDS",
    "SupplyAuthClientFetchAction",
    "SupplyAuthClientFetchClassification",
    "SupplyAuthDualActorMode",
    "SupplyAuthErrorCode",
    "SupplyAuthGateVerdict",
    "SupplyAuthRoleFilterReceipt",
    "SupplyAuthTenantIsolationReceipt",
    "SupplyAuthWireContractError",
    "SupplyCsrfEnforcementMode",
    "SupplyCsrfEvaluationInput",
    "SupplyCsrfEvaluationReceipt",
    "SupplyCsrfPolicyError",
    "SupplyRouterHygieneAuditReceipt",
    "SupplyRouterHygieneDefectKind",
    "SupplyStepUpEvaluationInput",
    "SupplyStepUpEvaluationReceipt",
    "SupplyStepUpPolicyError",
    "SupplyStepUpTierKind",
    "SupplyWalLsnFenceUnavailableError",
    "SupplyWireWalLsnContractError",
    "SupplyWireWalLsnMergeReceipt",
    "SupplyWireWalLsnMode",
    "audit_supply_router_runtime_hygiene",
    "audit_supply_tenant_isolation_and_auth_config",
    "classify_supply_client_fetch_response",
    "evaluate_supply_csrf_gate",
    "evaluate_supply_role_filter_narrowing",
    "evaluate_supply_step_up_and_dual_actor",
    "resolve_supply_wire_wal_lsn_headers",
)

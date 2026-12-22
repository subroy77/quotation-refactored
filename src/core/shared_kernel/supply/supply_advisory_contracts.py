"""Ring 0 Shared Kernel Contracts for the Dual-Role 3-Mode Glassbox Advisory Copilot (`Q-SS-52`)."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from enum import StrEnum
import json
import re
from typing import Final, TypeVar
from uuid import UUID

from src.core.shared_kernel.identity_and_governance import SystemRole
from src.core.shared_kernel.spatial import BPS_MAX, NormalizedBBoxBps

_E = TypeVar("_E", bound=StrEnum)

INTERACTIVE_LIVE_75_PCT_POOL_CODE: Final[str] = "INTERACTIVE_LIVE_75_PCT"
LIVE_DEMAND_PLANE_QUOTA_POOL_NAME: Final[str] = "DEMAND_LIVE_75PCT_POOL"
FORBIDDEN_BATCH_PLANE_QUOTA_POOL_NAMES: Final[frozenset[str]] = frozenset(
    {"SUPPLY_BATCH_25PCT_POOL", "BATCH_25_PCT", "FOUNDRY_SUPPLY_BATCH"}
)
ORTHOGONAL_CRITIC_MODEL_SLOT: Final[str] = "SLOT_5_ORTHOGONAL_CLEAN_ROOM_CRITIC"
ALLOWED_COPILOT_MODEL_SLOTS: Final[frozenset[str]] = frozenset(
    {"SLOT_3_FRONTIER_GRAMMAR_PRIMARY", ORTHOGONAL_CRITIC_MODEL_SLOT}
)

MIN_COPILOT_TPM_SHARE_BPS: Final[int] = 100
MAX_COPILOT_TPM_SHARE_BPS: Final[int] = 1_500
DEFAULT_COPILOT_TPM_SHARE_BPS: Final[int] = 1_000
MIN_COPILOT_RPM_CAP: Final[int] = 1
MAX_COPILOT_RPM_CAP: Final[int] = 60
MIN_COPILOT_PROMPT_TOKENS_CAP: Final[int] = 1_024
MAX_COPILOT_PROMPT_TOKENS_CAP: Final[int] = 16_384
MIN_COPILOT_COMPLETION_TOKENS_CAP: Final[int] = 256
MAX_COPILOT_COMPLETION_TOKENS_CAP: Final[int] = 4_096

MIN_QUESTION_CHARS: Final[int] = 3
MAX_QUESTION_CHARS: Final[int] = 2_000
MAX_ANSWER_SUMMARY_CHARS: Final[int] = 4_000
MAX_VERBATIM_EXCERPT_CHARS: Final[int] = 600
MAX_CITATIONS_PER_RESPONSE: Final[int] = 32
MAX_NORMATIVE_CITATIONS_PER_RESPONSE: Final[int] = 16
MAX_SUGGESTED_DRAFT_JSON_BYTES: Final[int] = 16_384
MAX_WHAT_IF_PREFILL_JSON_BYTES: Final[int] = 8_192
MAX_PAGE_NUMBER: Final[int] = 2_000
MAX_FAMILY_EPOCH: Final[int] = 1_000_000
MIN_NOMINAL_DN: Final[int] = 1
MAX_NOMINAL_DN: Final[int] = 3_000

COPILOT_BAND_C_IMMUTABLE_KEYS: Final[frozenset[str]] = frozenset(
    {
        "copilot_bypass_citation_gate",
        "copilot_auto_write_enabled",
        "copilot_use_batch_pool",
        "copilot_tpm_share_bps_ceiling_override",
    }
)
ABSTAINED_UNVERIFIED_SUMMARY: Final[str] = (
    "ABSTAINED_UNVERIFIED_CITATION: Insufficient verified spatial or normative anchor "
    "evidence to issue a grounded advisory answer."
)

_UUID_RE = re.compile(r"\A[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\Z", re.ASCII)
_FAMILY_RE = re.compile(r"\A[A-Z0-9][A-Z0-9_-]{0,63}\Z", re.ASCII)
_UPPER_RE = re.compile(r"\A[A-Z0-9][A-Z0-9_.-]{0,63}\Z", re.ASCII)
_DOC_ID_RE = re.compile(r"\A(?!.*\.\.)[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}\Z", re.ASCII)
_SLUG_RE = re.compile(r"\A[a-z][a-z0-9_]{2,63}\Z", re.ASCII)
_SEMVER_RE = re.compile(r"\A(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\Z", re.ASCII)
_SHA256_RE = re.compile(r"\A[0-9a-f]{64}\Z", re.ASCII)
_COMP_JSON_RE = re.compile(r"\A[a-z][a-z0-9_]{1,90}\.json\Z", re.ASCII)
_TRACE_RE = re.compile(r"\A00-[0-9a-f]{32}-[0-9a-f]{16}-[0-9a-f]{2}\Z", re.ASCII)
_SPACE_RE = re.compile(r"\s+")
# RS485/RS232/RS422/RS0-safe Wall-1 commercial currency guard (aligned with Demand P-53)
_WALL1_RE = re.compile(
    r"(?i)(\bINR\b|\bUSD\b|\bEUR\b|\bGBP\b|\bAED\b|\bRs\.\s*[0-9]"
    r"|\bRs\s+(?!(?:485|232|422)\b)[0-9]|₹|€|£|\$\s*[0-9])"
)


class SupplyAdvisoryMode(StrEnum):
    BROCHURE_IDENTITY_AND_LEXICON_AUDIT = "BROCHURE_IDENTITY_AND_LEXICON_AUDIT"
    JOIN_AND_OVERLAY_REBASE_AUDIT = "JOIN_AND_OVERLAY_REBASE_AUDIT"
    SAFETY_ENVELOPE_AND_STANDARDS_AUDIT = "SAFETY_ENVELOPE_AND_STANDARDS_AUDIT"
    TRIAGE_STEWARD_REPROPOSAL_AUDIT = "TRIAGE_STEWARD_REPROPOSAL_AUDIT"


class AdvisoryGroundingStatus(StrEnum):
    GROUNDED_CITED = "GROUNDED_CITED"
    UNVERIFIED_ABSTAIN = "UNVERIFIED_ABSTAIN"


class AdvisoryActorRole(StrEnum):
    CATALOG_STEWARD = "CATALOG_STEWARD"
    SAFETY_ENGINEER = "SAFETY_ENGINEER"


class AdvisoryQuotaPoolCode(StrEnum):
    INTERACTIVE_LIVE_75_PCT = INTERACTIVE_LIVE_75_PCT_POOL_CODE


class AdvisoryModelSlotCode(StrEnum):
    SLOT_3_FRONTIER_GRAMMAR_PRIMARY = "SLOT_3_FRONTIER_GRAMMAR_PRIMARY"
    SLOT_5_ORTHOGONAL_CLEAN_ROOM_CRITIC = ORTHOGONAL_CRITIC_MODEL_SLOT


class SafetyWhatIfSimulationMode(StrEnum):
    ALL = "ALL"
    PT_ENVELOPE = "PT_ENVELOPE"
    CORROSION = "CORROSION"
    BORE_AND_FLANGE = "BORE_AND_FLANGE"
    STATUTORY_COMPLIANCE = "STATUTORY_COMPLIANCE"


class AdvisoryContractErrorCode(StrEnum):
    ROLE_MODE_AUTHORIZATION_DENIED = "ROLE_MODE_AUTHORIZATION_DENIED"
    BATCH_POOL_CROSS_GRANT_FORBIDDEN = "BATCH_POOL_CROSS_GRANT_FORBIDDEN"
    UNALLOWED_MODEL_SLOT = "UNALLOWED_MODEL_SLOT"
    QUOTA_SUB_CAP_EXCEEDED = "QUOTA_SUB_CAP_EXCEEDED"
    GROUNDED_CITATION_REQUIRED = "GROUNDED_CITATION_REQUIRED"
    AUTO_WRITE_FORBIDDEN = "AUTO_WRITE_FORBIDDEN"
    INVALID_BOUND_OR_TYPE = "INVALID_BOUND_OR_TYPE"
    WALL1_COMMERCIAL_TOKEN_FORBIDDEN = "WALL1_COMMERCIAL_TOKEN_FORBIDDEN"


class AdvisoryContractValidationError(ValueError):
    """Raised when an advisory DTO violates bounds, schema, or Wall-1/Wall-3 rules."""


class AdvisoryRoleAuthorizationError(PermissionError):
    """Raised when a principal or advisory role requests a forbidden advisory mode or draft."""


class AdvisoryPoolBulkheadViolationError(PermissionError):
    """Raised when a Copilot call targets 25% batch pool or an unapproved model slot."""


class AdvisoryQuotaSubCapExceededError(RuntimeError):
    """Raised when a tenant exceeds its Band-B TPM/RPM/token sub-cap on the 75% live pool."""


def _fail(code: AdvisoryContractErrorCode, msg: str) -> AdvisoryContractValidationError:
    return AdvisoryContractValidationError(f"{code}: {msg}")


def _req_int(val: object, name: str, lo: int, hi: int) -> int:
    if isinstance(val, bool) or not isinstance(val, int) or val < lo or val > hi:
        raise _fail(AdvisoryContractErrorCode.INVALID_BOUND_OR_TYPE, f"{name} must be int in [{lo}, {hi}]")
    return val


def _req_uuid(val: object, name: str) -> UUID:
    if isinstance(val, UUID):
        return val
    if isinstance(val, str) and _UUID_RE.match(val):
        return UUID(val)
    raise _fail(AdvisoryContractErrorCode.INVALID_BOUND_OR_TYPE, f"{name} invalid UUID")


def _req_str(val: object, name: str, lo: int, hi: int) -> str:
    if not isinstance(val, str) or len(val) < lo or len(val) > hi or not val.strip():
        raise _fail(AdvisoryContractErrorCode.INVALID_BOUND_OR_TYPE, f"{name} invalid str")
    return val


def _req_re(val: object, pat: re.Pattern[str], name: str) -> str:
    if not isinstance(val, str) or not pat.match(val):
        raise _fail(AdvisoryContractErrorCode.INVALID_BOUND_OR_TYPE, f"invalid {name}")
    return val


def _coerce_enum(val: object, cls: type[_E], err_cls: type[Exception], code: AdvisoryContractErrorCode) -> _E:
    if isinstance(val, cls):
        return val
    if isinstance(val, str):
        try:
            return cls(val)
        except ValueError as exc:
            raise err_cls(f"{code}: invalid {cls.__name__}={val!r}") from exc
    raise err_cls(f"{code}: invalid {cls.__name__}")


def _req_opt_dec(val: object, name: str, lo_inc: Decimal | None, lo_exc: Decimal | None, hi_inc: Decimal) -> str | None:
    if val is None:
        return None
    if not isinstance(val, str) or not val or len(val) > 40 or val != val.strip() or "\r" in val or "\n" in val:
        raise _fail(AdvisoryContractErrorCode.INVALID_BOUND_OR_TYPE, f"{name} must be canonical Decimal str")
    try:
        dec = Decimal(val)
    except InvalidOperation as exc:
        raise _fail(AdvisoryContractErrorCode.INVALID_BOUND_OR_TYPE, f"{name} invalid Decimal") from exc
    if not dec.is_finite() or dec > hi_inc or (lo_inc is not None and dec < lo_inc) or (lo_exc is not None and dec <= lo_exc):
        raise _fail(AdvisoryContractErrorCode.INVALID_BOUND_OR_TYPE, f"{name} out of domain")
    return val


def _norm_text(text: str) -> str:
    return _SPACE_RE.sub(" ", text).strip().casefold()


def _has_wall1(text: str | None) -> bool:
    return bool(text) and _WALL1_RE.search(text) is not None


def _parse_clean_json_obj(raw: str, name: str, max_bytes: int) -> dict[str, object]:
    _req_str(raw, name, 2, max_bytes)
    if len(raw.encode("utf-8")) > max_bytes:
        raise _fail(AdvisoryContractErrorCode.INVALID_BOUND_OR_TYPE, f"{name} byte cap exceeded")
    if _has_wall1(raw):
        raise _fail(AdvisoryContractErrorCode.WALL1_COMMERCIAL_TOKEN_FORBIDDEN, f"currency in {name}")
    try:
        parsed = json.loads(raw)
    except ValueError as exc:
        raise _fail(AdvisoryContractErrorCode.INVALID_BOUND_OR_TYPE, f"{name} invalid JSON") from exc
    if not isinstance(parsed, dict):
        raise _fail(AdvisoryContractErrorCode.INVALID_BOUND_OR_TYPE, f"{name} must be JSON object")
    return parsed


def _coerce_bbox(raw: object) -> NormalizedBBoxBps:
    if isinstance(raw, NormalizedBBoxBps):
        x0 = _req_int(raw.x0_bps, "x0_bps", 0, BPS_MAX)
        y0 = _req_int(raw.y0_bps, "y0_bps", 0, BPS_MAX)
        x1 = _req_int(raw.x1_bps, "x1_bps", 0, BPS_MAX)
        y1 = _req_int(raw.y1_bps, "y1_bps", 0, BPS_MAX)
        if x0 > x1 or y0 > y1:
            raise _fail(AdvisoryContractErrorCode.INVALID_BOUND_OR_TYPE, "bbox_bps inverted bounds")
        if raw.poly8_bps is not None:
            if not isinstance(raw.poly8_bps, tuple) or len(raw.poly8_bps) != 8:
                raise _fail(AdvisoryContractErrorCode.INVALID_BOUND_OR_TYPE, "poly8_bps requires 8 ints")
            for p in raw.poly8_bps:
                _req_int(p, "poly8_bps[]", 0, BPS_MAX)
        return raw
    if isinstance(raw, dict):
        req_k, opt_k = {"x0_bps", "y0_bps", "x1_bps", "y1_bps"}, {"poly8_bps"}
        if not req_k.issubset(raw) or not set(raw).issubset(req_k | opt_k):
            raise _fail(AdvisoryContractErrorCode.INVALID_BOUND_OR_TYPE, "bbox_bps keys invalid")
        x0, y0 = _req_int(raw["x0_bps"], "x0_bps", 0, BPS_MAX), _req_int(raw["y0_bps"], "y0_bps", 0, BPS_MAX)
        x1, y1 = _req_int(raw["x1_bps"], "x1_bps", 0, BPS_MAX), _req_int(raw["y1_bps"], "y1_bps", 0, BPS_MAX)
        pr, poly = raw.get("poly8_bps"), None
        if pr is not None:
            if not isinstance(pr, (list, tuple)) or len(pr) != 8:
                raise _fail(AdvisoryContractErrorCode.INVALID_BOUND_OR_TYPE, "poly8_bps requires 8 ints")
            v = tuple(_req_int(p, "poly8_bps[]", 0, BPS_MAX) for p in pr)
            poly = (v[0], v[1], v[2], v[3], v[4], v[5], v[6], v[7])
        try:
            return NormalizedBBoxBps(x0_bps=x0, y0_bps=y0, x1_bps=x1, y1_bps=y1, poly8_bps=poly)
        except ValueError as exc:
            raise _fail(AdvisoryContractErrorCode.INVALID_BOUND_OR_TYPE, str(exc)) from exc
    raise _fail(AdvisoryContractErrorCode.INVALID_BOUND_OR_TYPE, "bbox_bps must be NormalizedBBoxBps or dict")


def assert_role_allowed_for_advisory_mode(actor_role: AdvisoryActorRole, advisory_mode: SupplyAdvisoryMode) -> None:
    """Enforces chiral dual-role authorization across all 3 advisory modes (INV-EP-06B)."""
    if not isinstance(actor_role, AdvisoryActorRole) or not isinstance(advisory_mode, SupplyAdvisoryMode):
        raise AdvisoryRoleAuthorizationError(f"{AdvisoryContractErrorCode.ROLE_MODE_AUTHORIZATION_DENIED}: invalid enum")
    if actor_role is AdvisoryActorRole.CATALOG_STEWARD and advisory_mode is SupplyAdvisoryMode.SAFETY_ENVELOPE_AND_STANDARDS_AUDIT:
        raise AdvisoryRoleAuthorizationError(
            f"{AdvisoryContractErrorCode.ROLE_MODE_AUTHORIZATION_DENIED}: CATALOG_STEWARD blocked from safety mode."
        )


def resolve_advisory_actor_role_from_system_roles(
    effective_roles: frozenset[SystemRole],
    advisory_mode: SupplyAdvisoryMode,
) -> AdvisoryActorRole:
    """Projects verified Entra SystemRole claims onto AdvisoryActorRole with fail-closed RBAC."""
    if not isinstance(advisory_mode, SupplyAdvisoryMode):
        raise AdvisoryRoleAuthorizationError(f"{AdvisoryContractErrorCode.ROLE_MODE_AUTHORIZATION_DENIED}: invalid mode")
    if not isinstance(effective_roles, frozenset) or not all(isinstance(r, SystemRole) for r in effective_roles):
        raise AdvisoryRoleAuthorizationError(
            f"{AdvisoryContractErrorCode.ROLE_MODE_AUTHORIZATION_DENIED}: effective_roles must be frozenset[SystemRole]"
        )
    if advisory_mode is SupplyAdvisoryMode.SAFETY_ENVELOPE_AND_STANDARDS_AUDIT:
        if SystemRole.SAFETY_APPROVER in effective_roles:
            return AdvisoryActorRole.SAFETY_ENGINEER
        raise AdvisoryRoleAuthorizationError(f"{AdvisoryContractErrorCode.ROLE_MODE_AUTHORIZATION_DENIED}: requires SAFETY_APPROVER")
    if SystemRole.CATALOG_STEWARD in effective_roles:
        return AdvisoryActorRole.CATALOG_STEWARD
    if SystemRole.SAFETY_APPROVER in effective_roles:
        return AdvisoryActorRole.SAFETY_ENGINEER
    raise AdvisoryRoleAuthorizationError(f"{AdvisoryContractErrorCode.ROLE_MODE_AUTHORIZATION_DENIED}: unauthorized role")


def assert_zero_batch_pool_cross_grant(
    *,
    quota_pool: AdvisoryQuotaPoolCode | str,
    plane_quota_pool_code: str,
    model_slot_used: str,
) -> None:
    """Hard-blocks any Copilot call targeting 25% foundrySupplyBatch or non-interactive slots."""
    if not isinstance(quota_pool, (AdvisoryQuotaPoolCode, str)):
        raise AdvisoryPoolBulkheadViolationError(f"{AdvisoryContractErrorCode.BATCH_POOL_CROSS_GRANT_FORBIDDEN}: quota_pool must be str/enum")
    pv = quota_pool.value if isinstance(quota_pool, AdvisoryQuotaPoolCode) else quota_pool
    if pv != INTERACTIVE_LIVE_75_PCT_POOL_CODE:
        raise AdvisoryPoolBulkheadViolationError(f"{AdvisoryContractErrorCode.BATCH_POOL_CROSS_GRANT_FORBIDDEN}: quota_pool={pv!r}")
    if (
        not isinstance(plane_quota_pool_code, str)
        or plane_quota_pool_code in FORBIDDEN_BATCH_PLANE_QUOTA_POOL_NAMES
        or plane_quota_pool_code != LIVE_DEMAND_PLANE_QUOTA_POOL_NAME
    ):
        raise AdvisoryPoolBulkheadViolationError(f"{AdvisoryContractErrorCode.BATCH_POOL_CROSS_GRANT_FORBIDDEN}: plane={plane_quota_pool_code!r}")
    if not isinstance(model_slot_used, str) or model_slot_used not in ALLOWED_COPILOT_MODEL_SLOTS:
        raise AdvisoryPoolBulkheadViolationError(f"{AdvisoryContractErrorCode.UNALLOWED_MODEL_SLOT}: slot={model_slot_used!r}")


def _assert_orthogonal_critic(model_slot_used: str, critic_slot_used: str | None) -> None:
    if critic_slot_used is not None and (
        not isinstance(critic_slot_used, str)
        or critic_slot_used != ORTHOGONAL_CRITIC_MODEL_SLOT
        or critic_slot_used == model_slot_used
    ):
        raise AdvisoryPoolBulkheadViolationError(f"{AdvisoryContractErrorCode.UNALLOWED_MODEL_SLOT}: critic must be orthogonal SLOT_5")


@dataclass(frozen=True, slots=True)
class SupplySpatialCitationDto:
    """Verified page-and-bbox spatial anchor citation grounding an advisory claim (Wall 3)."""

    source_document_id: str
    page_number: int
    bbox_bps: NormalizedBBoxBps
    verbatim_excerpt: str
    normative_pack_ref: str | None = None

    def __post_init__(self) -> None:
        _req_re(self.source_document_id, _DOC_ID_RE, "source_document_id")
        if _has_wall1(self.source_document_id):
            raise _fail(AdvisoryContractErrorCode.WALL1_COMMERCIAL_TOKEN_FORBIDDEN, "currency in source_document_id")
        _req_int(self.page_number, "page_number", 1, MAX_PAGE_NUMBER)
        object.__setattr__(self, "bbox_bps", _coerce_bbox(self.bbox_bps))
        _req_str(self.verbatim_excerpt, "verbatim_excerpt", 1, MAX_VERBATIM_EXCERPT_CHARS)
        if _has_wall1(self.verbatim_excerpt):
            raise _fail(AdvisoryContractErrorCode.WALL1_COMMERCIAL_TOKEN_FORBIDDEN, "currency in verbatim_excerpt")
        if self.normative_pack_ref is not None:
            _req_str(self.normative_pack_ref, "normative_pack_ref", 3, 160)
            if _has_wall1(self.normative_pack_ref):
                raise _fail(AdvisoryContractErrorCode.WALL1_COMMERCIAL_TOKEN_FORBIDDEN, "currency in normative_pack_ref")


@dataclass(frozen=True, slots=True)
class AdvisoryNormativeCitationDto:
    """Verified pinned Stratum-beta normative pack clause citation required for safety audits."""

    vertical_slug: str
    pack_semver: str
    pack_jcs_sha256: str
    component_file: str
    clause_ref: str
    verbatim_clause_excerpt: str

    def __post_init__(self) -> None:
        _req_re(self.vertical_slug, _SLUG_RE, "vertical_slug")
        _req_re(self.pack_semver, _SEMVER_RE, "pack_semver")
        _req_re(self.pack_jcs_sha256, _SHA256_RE, "pack_jcs_sha256")
        _req_re(self.component_file, _COMP_JSON_RE, "component_file")
        _req_str(self.clause_ref, "clause_ref", 1, 160)
        if _has_wall1(self.clause_ref):
            raise _fail(AdvisoryContractErrorCode.WALL1_COMMERCIAL_TOKEN_FORBIDDEN, "currency in clause_ref")
        _req_str(self.verbatim_clause_excerpt, "verbatim_clause_excerpt", 1, MAX_VERBATIM_EXCERPT_CHARS)
        if _has_wall1(self.verbatim_clause_excerpt):
            raise _fail(AdvisoryContractErrorCode.WALL1_COMMERCIAL_TOKEN_FORBIDDEN, "currency in verbatim_clause_excerpt")


@dataclass(frozen=True, slots=True)
class SafetyWhatIfPrefillDto:
    """Read-only prefill targeting live POST /api/v1/supply/compiler/safety/what-if (0 auto-writes)."""

    family_code: str
    variant_partition_key: str = "ROOT"
    simulation_mode: SafetyWhatIfSimulationMode = SafetyWhatIfSimulationMode.ALL
    operating_pressure_bar_g: str | None = None
    operating_temp_c: str | None = None
    ambient_temp_c: str | None = None
    operating_sg: str | None = None
    service_regime: str | None = None
    scope_tuple_key: str | None = None
    species_id: str | None = None
    primary_material_code: str | None = None
    concentration_pct: str | None = None
    buyer_norm_standard: str | None = None
    nominal_dn: int | None = None
    buyer_rating_code: str | None = None
    jurisdiction_code: str | None = None
    required_epl_zone: str | None = None
    requires_human_execution: bool = True

    def __post_init__(self) -> None:
        _req_re(self.family_code, _FAMILY_RE, "family_code")
        _req_re(self.variant_partition_key, _FAMILY_RE, "variant_partition_key")
        object.__setattr__(self, "simulation_mode", _coerce_enum(self.simulation_mode, SafetyWhatIfSimulationMode, AdvisoryContractValidationError, AdvisoryContractErrorCode.INVALID_BOUND_OR_TYPE))
        object.__setattr__(self, "operating_pressure_bar_g", _req_opt_dec(self.operating_pressure_bar_g, "operating_pressure_bar_g", Decimal("-1"), None, Decimal("2000")))
        object.__setattr__(self, "operating_temp_c", _req_opt_dec(self.operating_temp_c, "operating_temp_c", Decimal("-273.15"), None, Decimal("2000")))
        object.__setattr__(self, "ambient_temp_c", _req_opt_dec(self.ambient_temp_c, "ambient_temp_c", Decimal("-100"), None, Decimal("200")))
        object.__setattr__(self, "operating_sg", _req_opt_dec(self.operating_sg, "operating_sg", None, Decimal("0"), Decimal("25")))
        object.__setattr__(self, "concentration_pct", _req_opt_dec(self.concentration_pct, "concentration_pct", Decimal("0"), None, Decimal("100")))
        for fname, val in (
            ("service_regime", self.service_regime),
            ("species_id", self.species_id),
            ("primary_material_code", self.primary_material_code),
            ("jurisdiction_code", self.jurisdiction_code),
        ):
            if val is not None:
                _req_re(val, _UPPER_RE, fname)
        for fname, val, max_l in (
            ("scope_tuple_key", self.scope_tuple_key, 128),
            ("buyer_norm_standard", self.buyer_norm_standard, 64),
            ("buyer_rating_code", self.buyer_rating_code, 64),
            ("required_epl_zone", self.required_epl_zone, 64),
        ):
            if val is not None:
                _req_str(val, fname, 1, max_l)
        if self.nominal_dn is not None:
            _req_int(self.nominal_dn, "nominal_dn", MIN_NOMINAL_DN, MAX_NOMINAL_DN)
        if self.requires_human_execution is not True:
            raise _fail(AdvisoryContractErrorCode.AUTO_WRITE_FORBIDDEN, "requires_human_execution must remain True")


@dataclass(frozen=True, slots=True)
class SupplyAdvisoryRequestDto:
    """Validated read-only request entering SupplyGlassboxAdvisoryPort."""

    tenant_id: UUID
    actor_role: AdvisoryActorRole
    advisory_mode: SupplyAdvisoryMode
    family_code: str
    question_text: str
    expected_family_epoch: int
    include_critic_verification: bool = False
    w3c_traceparent: str | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "tenant_id", _req_uuid(self.tenant_id, "tenant_id"))
        object.__setattr__(self, "actor_role", _coerce_enum(self.actor_role, AdvisoryActorRole, AdvisoryRoleAuthorizationError, AdvisoryContractErrorCode.ROLE_MODE_AUTHORIZATION_DENIED))
        object.__setattr__(self, "advisory_mode", _coerce_enum(self.advisory_mode, SupplyAdvisoryMode, AdvisoryRoleAuthorizationError, AdvisoryContractErrorCode.ROLE_MODE_AUTHORIZATION_DENIED))
        assert_role_allowed_for_advisory_mode(self.actor_role, self.advisory_mode)
        _req_re(self.family_code, _FAMILY_RE, "family_code")
        _req_str(self.question_text, "question_text", MIN_QUESTION_CHARS, MAX_QUESTION_CHARS)
        if _has_wall1(self.question_text):
            raise _fail(AdvisoryContractErrorCode.WALL1_COMMERCIAL_TOKEN_FORBIDDEN, "currency in question_text")
        _req_int(self.expected_family_epoch, "expected_family_epoch", 0, MAX_FAMILY_EPOCH)
        if not isinstance(self.include_critic_verification, bool):
            raise _fail(AdvisoryContractErrorCode.INVALID_BOUND_OR_TYPE, "include_critic_verification must be bool")
        if self.w3c_traceparent is not None:
            _req_re(self.w3c_traceparent, _TRACE_RE, "w3c_traceparent")


@dataclass(frozen=True, slots=True)
class SupplyAdvisoryResponseDto:
    """Zero-auto-write response from the 75% Dual-Role Glassbox Advisory Copilot."""

    advisory_event_id: UUID
    advisory_mode: SupplyAdvisoryMode
    grounding_status: AdvisoryGroundingStatus
    answer_summary: str
    citations: tuple[SupplySpatialCitationDto, ...]
    suggested_overlay_draft_json: str | None = None
    what_if_prefill_json: str | None = None
    model_slot_used: str = AdvisoryModelSlotCode.SLOT_3_FRONTIER_GRAMMAR_PRIMARY.value
    actor_role: AdvisoryActorRole = AdvisoryActorRole.CATALOG_STEWARD
    quota_pool: AdvisoryQuotaPoolCode = AdvisoryQuotaPoolCode.INTERACTIVE_LIVE_75_PCT
    normative_citations: tuple[AdvisoryNormativeCitationDto, ...] = ()
    critic_slot_used: str | None = None
    zero_auto_write_attested: bool = True

    def __post_init__(self) -> None:
        object.__setattr__(self, "advisory_event_id", _req_uuid(self.advisory_event_id, "advisory_event_id"))
        object.__setattr__(self, "advisory_mode", _coerce_enum(self.advisory_mode, SupplyAdvisoryMode, AdvisoryContractValidationError, AdvisoryContractErrorCode.INVALID_BOUND_OR_TYPE))
        object.__setattr__(self, "grounding_status", _coerce_enum(self.grounding_status, AdvisoryGroundingStatus, AdvisoryContractValidationError, AdvisoryContractErrorCode.INVALID_BOUND_OR_TYPE))
        object.__setattr__(self, "actor_role", _coerce_enum(self.actor_role, AdvisoryActorRole, AdvisoryRoleAuthorizationError, AdvisoryContractErrorCode.ROLE_MODE_AUTHORIZATION_DENIED))
        object.__setattr__(self, "quota_pool", _coerce_enum(self.quota_pool, AdvisoryQuotaPoolCode, AdvisoryPoolBulkheadViolationError, AdvisoryContractErrorCode.BATCH_POOL_CROSS_GRANT_FORBIDDEN))
        assert_role_allowed_for_advisory_mode(self.actor_role, self.advisory_mode)
        assert_zero_batch_pool_cross_grant(quota_pool=self.quota_pool, plane_quota_pool_code=LIVE_DEMAND_PLANE_QUOTA_POOL_NAME, model_slot_used=self.model_slot_used)
        _assert_orthogonal_critic(self.model_slot_used, self.critic_slot_used)
        if self.zero_auto_write_attested is not True:
            raise _fail(AdvisoryContractErrorCode.AUTO_WRITE_FORBIDDEN, "zero_auto_write_attested must be True")
        _req_str(self.answer_summary, "answer_summary", 1, MAX_ANSWER_SUMMARY_CHARS)
        if _has_wall1(self.answer_summary):
            raise _fail(AdvisoryContractErrorCode.WALL1_COMMERCIAL_TOKEN_FORBIDDEN, "currency in answer_summary")

        if isinstance(self.citations, (str, bytes, dict)) or not isinstance(self.citations, (tuple, list)):
            raise _fail(AdvisoryContractErrorCode.INVALID_BOUND_OR_TYPE, "citations must be sequence")
        sp_items: list[SupplySpatialCitationDto] = []
        for c in self.citations:
            if isinstance(c, SupplySpatialCitationDto):
                sp_items.append(c)
            elif isinstance(c, dict):
                try:
                    sp_items.append(SupplySpatialCitationDto(**c))
                except TypeError as exc:
                    raise _fail(AdvisoryContractErrorCode.INVALID_BOUND_OR_TYPE, "invalid SupplySpatialCitationDto keys") from exc
            else:
                raise _fail(AdvisoryContractErrorCode.INVALID_BOUND_OR_TYPE, "citation item must be SupplySpatialCitationDto or dict")
        sp = tuple(sp_items)
        if len(sp) > MAX_CITATIONS_PER_RESPONSE:
            raise _fail(AdvisoryContractErrorCode.INVALID_BOUND_OR_TYPE, "citations limit exceeded")
        object.__setattr__(self, "citations", sp)

        if isinstance(self.normative_citations, (str, bytes, dict)) or not isinstance(self.normative_citations, (tuple, list)):
            raise _fail(AdvisoryContractErrorCode.INVALID_BOUND_OR_TYPE, "normative_citations must be sequence")
        nm_items: list[AdvisoryNormativeCitationDto] = []
        for n in self.normative_citations:
            if isinstance(n, AdvisoryNormativeCitationDto):
                nm_items.append(n)
            elif isinstance(n, dict):
                try:
                    nm_items.append(AdvisoryNormativeCitationDto(**n))
                except TypeError as exc:
                    raise _fail(AdvisoryContractErrorCode.INVALID_BOUND_OR_TYPE, "invalid AdvisoryNormativeCitationDto keys") from exc
            else:
                raise _fail(AdvisoryContractErrorCode.INVALID_BOUND_OR_TYPE, "normative_citation item must be AdvisoryNormativeCitationDto or dict")
        nm = tuple(nm_items)
        if len(nm) > MAX_NORMATIVE_CITATIONS_PER_RESPONSE:
            raise _fail(AdvisoryContractErrorCode.INVALID_BOUND_OR_TYPE, "normative_citations limit exceeded")
        object.__setattr__(self, "normative_citations", nm)

        if self.suggested_overlay_draft_json is not None:
            _parse_clean_json_obj(self.suggested_overlay_draft_json, "suggested_overlay_draft_json", MAX_SUGGESTED_DRAFT_JSON_BYTES)
            if self.actor_role is AdvisoryActorRole.SAFETY_ENGINEER and self.advisory_mode is not SupplyAdvisoryMode.SAFETY_ENVELOPE_AND_STANDARDS_AUDIT:
                raise AdvisoryRoleAuthorizationError(f"{AdvisoryContractErrorCode.ROLE_MODE_AUTHORIZATION_DENIED}: SAFETY_ENGINEER read-only in brochure/join modes")

        if self.what_if_prefill_json is not None:
            if self.advisory_mode is not SupplyAdvisoryMode.SAFETY_ENVELOPE_AND_STANDARDS_AUDIT or self.actor_role is not AdvisoryActorRole.SAFETY_ENGINEER:
                raise AdvisoryRoleAuthorizationError(f"{AdvisoryContractErrorCode.ROLE_MODE_AUTHORIZATION_DENIED}: prefill restricted to SAFETY_ENGINEER safety audit")
            parsed_pf = _parse_clean_json_obj(self.what_if_prefill_json, "what_if_prefill_json", MAX_WHAT_IF_PREFILL_JSON_BYTES)
            try:
                SafetyWhatIfPrefillDto(**parsed_pf)
            except TypeError as exc:
                raise _fail(AdvisoryContractErrorCode.INVALID_BOUND_OR_TYPE, "invalid SafetyWhatIfPrefillDto keys") from exc

        if self.grounding_status is AdvisoryGroundingStatus.GROUNDED_CITED:
            if len(self.citations) < 1:
                raise _fail(AdvisoryContractErrorCode.GROUNDED_CITATION_REQUIRED, "GROUNDED_CITED requires >= 1 spatial citation")
            if self.advisory_mode is SupplyAdvisoryMode.SAFETY_ENVELOPE_AND_STANDARDS_AUDIT and len(self.normative_citations) < 1:
                raise _fail(AdvisoryContractErrorCode.GROUNDED_CITATION_REQUIRED, "safety mode requires >= 1 normative citation")
        elif self.suggested_overlay_draft_json is not None or self.what_if_prefill_json is not None:
            raise _fail(AdvisoryContractErrorCode.GROUNDED_CITATION_REQUIRED, "UNVERIFIED_ABSTAIN must clear draft and prefill")


@dataclass(frozen=True, slots=True)
class CopilotQuotaSubCapPolicy:
    """Band-B Domain #15 (`COPILOT_QUOTA_AND_LEXICON_CAP`) sub-cap protecting Demand 75% headroom."""

    copilot_max_tpm_share_bps: int = DEFAULT_COPILOT_TPM_SHARE_BPS
    copilot_max_rpm_per_tenant: int = 12
    copilot_max_prompt_tokens: int = 8_192
    copilot_max_completion_tokens: int = 1_536
    allow_orthogonal_critic_pass: bool = True
    quota_pool: AdvisoryQuotaPoolCode = AdvisoryQuotaPoolCode.INTERACTIVE_LIVE_75_PCT

    def __post_init__(self) -> None:
        _req_int(self.copilot_max_tpm_share_bps, "copilot_max_tpm_share_bps", MIN_COPILOT_TPM_SHARE_BPS, MAX_COPILOT_TPM_SHARE_BPS)
        _req_int(self.copilot_max_rpm_per_tenant, "copilot_max_rpm_per_tenant", MIN_COPILOT_RPM_CAP, MAX_COPILOT_RPM_CAP)
        _req_int(self.copilot_max_prompt_tokens, "copilot_max_prompt_tokens", MIN_COPILOT_PROMPT_TOKENS_CAP, MAX_COPILOT_PROMPT_TOKENS_CAP)
        _req_int(self.copilot_max_completion_tokens, "copilot_max_completion_tokens", MIN_COPILOT_COMPLETION_TOKENS_CAP, MAX_COPILOT_COMPLETION_TOKENS_CAP)
        if not isinstance(self.allow_orthogonal_critic_pass, bool):
            raise _fail(AdvisoryContractErrorCode.INVALID_BOUND_OR_TYPE, "allow_orthogonal_critic_pass must be bool")
        object.__setattr__(
            self,
            "quota_pool",
            _coerce_enum(
                self.quota_pool,
                AdvisoryQuotaPoolCode,
                AdvisoryPoolBulkheadViolationError,
                AdvisoryContractErrorCode.BATCH_POOL_CROSS_GRANT_FORBIDDEN,
            ),
        )
        if self.quota_pool is not AdvisoryQuotaPoolCode.INTERACTIVE_LIVE_75_PCT:
            raise AdvisoryPoolBulkheadViolationError(f"{AdvisoryContractErrorCode.BATCH_POOL_CROSS_GRANT_FORBIDDEN}: locked to 75% pool")

    def compute_allowed_tpm_ceiling(self, live_pool_total_tpm: int) -> int:
        return (_req_int(live_pool_total_tpm, "live_pool_total_tpm", 1, 10_000_000) * self.copilot_max_tpm_share_bps) // BPS_MAX

    def assert_within_sub_cap(
        self,
        *,
        requested_prompt_tokens: int,
        requested_completion_tokens: int,
        current_window_tpm_used: int,
        current_window_rpm_used: int,
        live_pool_total_tpm: int,
    ) -> None:
        rp = _req_int(requested_prompt_tokens, "requested_prompt_tokens", 1, 1_000_000)
        rc = _req_int(requested_completion_tokens, "requested_completion_tokens", 1, 1_000_000)
        ut = _req_int(current_window_tpm_used, "current_window_tpm_used", 0, 10_000_000)
        ur = _req_int(current_window_rpm_used, "current_window_rpm_used", 0, 10_000)
        if rp > self.copilot_max_prompt_tokens or rc > self.copilot_max_completion_tokens:
            raise AdvisoryQuotaSubCapExceededError(f"{AdvisoryContractErrorCode.QUOTA_SUB_CAP_EXCEEDED}: per-turn token cap exceeded.")
        if ur + 1 > self.copilot_max_rpm_per_tenant:
            raise AdvisoryQuotaSubCapExceededError(f"{AdvisoryContractErrorCode.QUOTA_SUB_CAP_EXCEEDED}: rpm cap exceeded.")
        if ut + rp + rc > self.compute_allowed_tpm_ceiling(live_pool_total_tpm):
            raise AdvisoryQuotaSubCapExceededError(f"{AdvisoryContractErrorCode.QUOTA_SUB_CAP_EXCEEDED}: 75% live tpm share exceeded.")


@dataclass(frozen=True, slots=True)
class CopilotAdvisoryAuditRecord:
    """Append-only WORM audit row persisted to PG16 supply_advisory_audit_events."""

    advisory_event_id: UUID
    tenant_id: UUID
    actor_entra_oid: UUID
    actor_role: AdvisoryActorRole
    advisory_mode: SupplyAdvisoryMode
    family_code: str
    expected_family_epoch: int
    grounding_status: AdvisoryGroundingStatus
    quota_pool: AdvisoryQuotaPoolCode
    model_slot_used: str
    critic_slot_used: str | None
    citation_count: int
    normative_citation_count: int
    prompt_tokens: int
    completion_tokens: int
    question_sha256: str
    response_jcs_sha256: str
    zero_auto_write_attested: bool = True
    w3c_traceparent: str | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "advisory_event_id", _req_uuid(self.advisory_event_id, "advisory_event_id"))
        object.__setattr__(self, "tenant_id", _req_uuid(self.tenant_id, "tenant_id"))
        object.__setattr__(self, "actor_entra_oid", _req_uuid(self.actor_entra_oid, "actor_entra_oid"))
        object.__setattr__(self, "actor_role", _coerce_enum(self.actor_role, AdvisoryActorRole, AdvisoryRoleAuthorizationError, AdvisoryContractErrorCode.ROLE_MODE_AUTHORIZATION_DENIED))
        object.__setattr__(self, "advisory_mode", _coerce_enum(self.advisory_mode, SupplyAdvisoryMode, AdvisoryRoleAuthorizationError, AdvisoryContractErrorCode.ROLE_MODE_AUTHORIZATION_DENIED))
        object.__setattr__(self, "grounding_status", _coerce_enum(self.grounding_status, AdvisoryGroundingStatus, AdvisoryContractValidationError, AdvisoryContractErrorCode.INVALID_BOUND_OR_TYPE))
        object.__setattr__(self, "quota_pool", _coerce_enum(self.quota_pool, AdvisoryQuotaPoolCode, AdvisoryPoolBulkheadViolationError, AdvisoryContractErrorCode.BATCH_POOL_CROSS_GRANT_FORBIDDEN))
        assert_role_allowed_for_advisory_mode(self.actor_role, self.advisory_mode)
        assert_zero_batch_pool_cross_grant(quota_pool=self.quota_pool, plane_quota_pool_code=LIVE_DEMAND_PLANE_QUOTA_POOL_NAME, model_slot_used=self.model_slot_used)
        _assert_orthogonal_critic(self.model_slot_used, self.critic_slot_used)
        _req_re(self.family_code, _FAMILY_RE, "family_code")
        _req_int(self.expected_family_epoch, "expected_family_epoch", 0, MAX_FAMILY_EPOCH)
        _req_int(self.citation_count, "citation_count", 0, MAX_CITATIONS_PER_RESPONSE)
        _req_int(self.normative_citation_count, "normative_citation_count", 0, MAX_NORMATIVE_CITATIONS_PER_RESPONSE)
        _req_int(self.prompt_tokens, "prompt_tokens", 0, 1_000_000)
        _req_int(self.completion_tokens, "completion_tokens", 0, 1_000_000)
        _req_re(self.question_sha256, _SHA256_RE, "question_sha256")
        _req_re(self.response_jcs_sha256, _SHA256_RE, "response_jcs_sha256")
        if self.zero_auto_write_attested is not True:
            raise _fail(AdvisoryContractErrorCode.AUTO_WRITE_FORBIDDEN, "zero_auto_write_attested must be True")
        if self.grounding_status is AdvisoryGroundingStatus.GROUNDED_CITED:
            if self.citation_count < 1:
                raise _fail(AdvisoryContractErrorCode.GROUNDED_CITATION_REQUIRED, "citation_count >= 1 required")
            if self.advisory_mode is SupplyAdvisoryMode.SAFETY_ENVELOPE_AND_STANDARDS_AUDIT and self.normative_citation_count < 1:
                raise _fail(AdvisoryContractErrorCode.GROUNDED_CITATION_REQUIRED, "normative_citation_count >= 1 required")
        if self.w3c_traceparent is not None:
            _req_re(self.w3c_traceparent, _TRACE_RE, "w3c_traceparent")


def _spatial_ok(c: SupplySpatialCitationDto, snap: tuple[SupplySpatialCitationDto, ...]) -> bool:
    cn = _norm_text(c.verbatim_excerpt)
    return bool(cn) and any(
        c.source_document_id == a.source_document_id and c.page_number == a.page_number
        and c.bbox_bps == a.bbox_bps and cn in _norm_text(a.verbatim_excerpt) for a in snap
    )


def _normative_ok(n: AdvisoryNormativeCitationDto, snap: tuple[AdvisoryNormativeCitationDto, ...]) -> bool:
    cn = _norm_text(n.verbatim_clause_excerpt)
    return bool(cn) and any(
        n.vertical_slug == r.vertical_slug and n.pack_semver == r.pack_semver
        and n.pack_jcs_sha256 == r.pack_jcs_sha256 and n.component_file == r.component_file
        and n.clause_ref == r.clause_ref and cn in _norm_text(r.verbatim_clause_excerpt) for r in snap
    )


def enforce_advisory_grounding_and_abstain(
    *,
    advisory_event_id: UUID,
    actor_role: AdvisoryActorRole,
    advisory_mode: SupplyAdvisoryMode,
    answer_summary: str,
    candidate_citations: tuple[SupplySpatialCitationDto, ...],
    hydrated_anchor_snapshot: tuple[SupplySpatialCitationDto, ...],
    candidate_normative_citations: tuple[AdvisoryNormativeCitationDto, ...] = (),
    hydrated_normative_snapshot: tuple[AdvisoryNormativeCitationDto, ...] = (),
    suggested_overlay_draft_json: str | None = None,
    what_if_prefill_json: str | None = None,
    model_slot_used: str = AdvisoryModelSlotCode.SLOT_3_FRONTIER_GRAMMAR_PRIMARY.value,
    critic_slot_used: str | None = None,
    quota_pool: AdvisoryQuotaPoolCode = AdvisoryQuotaPoolCode.INTERACTIVE_LIVE_75_PCT,
    plane_quota_pool_code: str = LIVE_DEMAND_PLANE_QUOTA_POOL_NAME,
) -> SupplyAdvisoryResponseDto:
    """Fail-closed Wall-3 citation gate: clamps missing/unverified/malformed/Wall-1 LLM output to UNVERIFIED_ABSTAIN."""
    assert_role_allowed_for_advisory_mode(actor_role, advisory_mode)
    assert_zero_batch_pool_cross_grant(quota_pool=quota_pool, plane_quota_pool_code=plane_quota_pool_code, model_slot_used=model_slot_used)
    _assert_orthogonal_critic(model_slot_used, critic_slot_used)
    if not isinstance(candidate_citations, tuple) or not all(isinstance(c, SupplySpatialCitationDto) for c in candidate_citations):
        raise _fail(AdvisoryContractErrorCode.INVALID_BOUND_OR_TYPE, "candidate_citations must be tuple[SupplySpatialCitationDto, ...]")
    if not isinstance(hydrated_anchor_snapshot, tuple) or not all(isinstance(a, SupplySpatialCitationDto) for a in hydrated_anchor_snapshot):
        raise _fail(AdvisoryContractErrorCode.INVALID_BOUND_OR_TYPE, "hydrated_anchor_snapshot must be tuple[SupplySpatialCitationDto, ...]")
    if not isinstance(candidate_normative_citations, tuple) or not all(isinstance(n, AdvisoryNormativeCitationDto) for n in candidate_normative_citations):
        raise _fail(AdvisoryContractErrorCode.INVALID_BOUND_OR_TYPE, "candidate_normative_citations must be tuple[AdvisoryNormativeCitationDto, ...]")
    if not isinstance(hydrated_normative_snapshot, tuple) or not all(isinstance(r, AdvisoryNormativeCitationDto) for r in hydrated_normative_snapshot):
        raise _fail(AdvisoryContractErrorCode.INVALID_BOUND_OR_TYPE, "hydrated_normative_snapshot must be tuple[AdvisoryNormativeCitationDto, ...]")
    v_sp = tuple(c for c in candidate_citations if _spatial_ok(c, hydrated_anchor_snapshot))
    v_nm = tuple(n for n in candidate_normative_citations if _normative_ok(n, hydrated_normative_snapshot))

    sp_ok = 1 <= len(candidate_citations) <= MAX_CITATIONS_PER_RESPONSE and len(v_sp) == len(candidate_citations)
    nm_ok = len(candidate_normative_citations) <= MAX_NORMATIVE_CITATIONS_PER_RESPONSE and len(v_nm) == len(candidate_normative_citations)
    safety_ok = advisory_mode is not SupplyAdvisoryMode.SAFETY_ENVELOPE_AND_STANDARDS_AUDIT or len(v_nm) >= 1
    summary_ok = (
        isinstance(answer_summary, str)
        and 1 <= len(answer_summary) <= MAX_ANSWER_SUMMARY_CHARS
        and bool(answer_summary.strip())
    )
    w1_ok = not (
        (isinstance(answer_summary, str) and _has_wall1(answer_summary))
        or (isinstance(suggested_overlay_draft_json, str) and _has_wall1(suggested_overlay_draft_json))
        or (isinstance(what_if_prefill_json, str) and _has_wall1(what_if_prefill_json))
    )

    eff_draft, eff_prefill = suggested_overlay_draft_json, what_if_prefill_json
    if advisory_mode is not SupplyAdvisoryMode.SAFETY_ENVELOPE_AND_STANDARDS_AUDIT:
        eff_prefill = None
        if actor_role is AdvisoryActorRole.SAFETY_ENGINEER:
            eff_draft = None

    draft_ok = True
    if eff_draft is not None:
        if not isinstance(eff_draft, str):
            draft_ok = False
        else:
            try:
                _parse_clean_json_obj(eff_draft, "suggested_overlay_draft_json", MAX_SUGGESTED_DRAFT_JSON_BYTES)
            except AdvisoryContractValidationError:
                draft_ok = False

    prefill_ok = True
    if eff_prefill is not None:
        if not isinstance(eff_prefill, str):
            prefill_ok = False
        else:
            try:
                parsed_pf = _parse_clean_json_obj(eff_prefill, "what_if_prefill_json", MAX_WHAT_IF_PREFILL_JSON_BYTES)
                SafetyWhatIfPrefillDto(**parsed_pf)
            except (AdvisoryContractValidationError, TypeError):
                prefill_ok = False

    if not (sp_ok and nm_ok and safety_ok and summary_ok and draft_ok and prefill_ok and w1_ok):
        return SupplyAdvisoryResponseDto(
            advisory_event_id=advisory_event_id, advisory_mode=advisory_mode,
            grounding_status=AdvisoryGroundingStatus.UNVERIFIED_ABSTAIN, answer_summary=ABSTAINED_UNVERIFIED_SUMMARY,
            citations=v_sp[:MAX_CITATIONS_PER_RESPONSE], suggested_overlay_draft_json=None, what_if_prefill_json=None,
            model_slot_used=model_slot_used, actor_role=actor_role, quota_pool=quota_pool,
            normative_citations=v_nm[:MAX_NORMATIVE_CITATIONS_PER_RESPONSE], critic_slot_used=critic_slot_used, zero_auto_write_attested=True,
        )

    return SupplyAdvisoryResponseDto(
        advisory_event_id=advisory_event_id, advisory_mode=advisory_mode,
        grounding_status=AdvisoryGroundingStatus.GROUNDED_CITED, answer_summary=answer_summary,
        citations=v_sp, suggested_overlay_draft_json=eff_draft, what_if_prefill_json=eff_prefill,
        model_slot_used=model_slot_used, actor_role=actor_role, quota_pool=quota_pool,
        normative_citations=v_nm, critic_slot_used=critic_slot_used, zero_auto_write_attested=True,
    )

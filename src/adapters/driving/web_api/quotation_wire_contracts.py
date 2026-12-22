"""Frozen Pydantic v2 wire schemas for all 30 Demand-Side FastAPI routes.

Enforces exact ASCII-string decimal transport, canonical uppercase WAL-LSN strings,
strict non-boolean integer basis points, seven-key version vector serialization,
non-forged Ed25519 signatures, and Wall-1 currency fencing safe for RS485/RS-485.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from enum import IntEnum, StrEnum
import re
from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    BaseModel,
    BeforeValidator,
    AfterValidator,
    ConfigDict,
    Field,
    PlainSerializer,
    WithJsonSchema,
    model_validator,
)

# =============================================================================
# 1. Exact Wire Primitives & Regex Validators (Zero float, Zero Any, Zero Split)
# =============================================================================

IMMUTABLE_RING0_CONFIDENCE_THRESHOLDS_BPS: tuple[int, int, int] = (9800, 9500, 8500)
MAX_WALL4_MONTHLY_CEILING_MICRO_INR: int = 50_000_000_000
MAX_DEMAND_AIMD_WORKERS: int = 4
MIN_QOS_P0_WEIGHT_BPS: int = 4000
MIN_QOS_P1_WEIGHT_BPS: int = 2500
MIN_QOS_P2_WEIGHT_BPS: int = 500
QOS_TOTAL_WEIGHT_BPS: int = 10_000

_EXACT_DECIMAL_STR_RE: re.Pattern[str] = re.compile(r"\A-?[0-9]+(?:\.[0-9]+)?\Z", re.ASCII)
_WAL_LSN_RE: re.Pattern[str] = re.compile(r"\A([0-9A-Fa-f]{1,8})/([0-9A-Fa-f]{1,8})\Z", re.ASCII)
_HEX64_RE: re.Pattern[str] = re.compile(r"\A[0-9a-f]{64}\Z", re.ASCII)
_HEX40_RE: re.Pattern[str] = re.compile(r"\A[0-9a-f]{40}\Z", re.ASCII)
_HEX128_RE: re.Pattern[str] = re.compile(r"\A[0-9a-f]{128}\Z", re.ASCII)
_REV_LABEL_RE: re.Pattern[str] = re.compile(r"\AR[0-9]{1,4}\Z", re.ASCII)
_MARKET_SCOPE_RE: re.Pattern[str] = re.compile(r"\A[A-Z0-9][A-Z0-9_]{1,47}\Z", re.ASCII)
_SLOT_NAME_RE: re.Pattern[str] = re.compile(r"\A[A-Z0-9][A-Z0-9_]{1,63}\Z", re.ASCII)
_IF_MATCH_TOKEN_RE: re.Pattern[str] = re.compile(
    r'\A(?:"v:([0-9]+)\.([0-9]+)\.([0-9]+)\.([0-9]+)\.([0-9]+)\.([0-9]+)\.([0-9]+):t:([0-9]+)"'
    r'|v:([0-9]+)\.([0-9]+)\.([0-9]+)\.([0-9]+)\.([0-9]+)\.([0-9]+)\.([0-9]+):t:([0-9]+))\Z',
    re.ASCII,
)
_WEAK_ETAG_RE: re.Pattern[str] = re.compile(r'\AW/"[^\r\n"]+"\Z', re.ASCII)
_BLOB_URI_RE: re.Pattern[str] = re.compile(
    r"\Ablob://[a-z0-9][a-z0-9-]{2,62}/[^\s]+\Z",
    re.ASCII,
)
_QUARANTINE_STAGING_URI_RE: re.Pattern[str] = re.compile(
    r"\Ablob://demand-rfq-quarantine/staging/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/[^\s]+\Z",
    re.ASCII,
)
_HOLDOUT_VAULT_URI_PREFIX: str = "blob://eval-blind-holdout-vault/"

from src.core.shared_kernel.wall1_commercial_scrubber import (
    WALL1_FORBIDDEN_COMMERCIAL_RE,
    assert_wall1_commercial_free,
)

# Wall-1 technical-text currency guard admitting industrial RS485/RS-485/RS 485/RS232/RS422
WALL_ONE_CURRENCY_WIRE_RE: re.Pattern[str] = WALL1_FORBIDDEN_COMMERCIAL_RE


def validate_wall_one_technical_text(value: str, field_name: str = "text") -> str:
    """Reject commercial currency literals while allowing RS485/RS-485/RS 485/RS232/RS422."""
    return assert_wall1_commercial_free(value, field_name=field_name)


Wall1SafeTextWire = Annotated[
    str,
    AfterValidator(validate_wall_one_technical_text),
]


def _validate_exact_decimal_bounds(parsed: Decimal) -> Decimal:
    if not parsed.is_finite():
        raise ValueError("EXACT_DECIMAL_MUST_BE_FINITE")
    if len(parsed.as_tuple().digits) > 38 or abs(parsed.adjusted()) > 38:
        raise ValueError("EXACT_DECIMAL_PRECISION_OR_SCALE_EXCEEDS_38")
    return parsed


def _parse_exact_decimal_wire(val: object) -> Decimal:
    if isinstance(val, Decimal):
        return _validate_exact_decimal_bounds(val)
    if not isinstance(val, str) or len(val) > 64 or not _EXACT_DECIMAL_STR_RE.match(val):
        raise ValueError("EXACT_DECIMAL_REQUIRES_CANONICAL_ASCII_STRING_MAX_64")
    parsed = Decimal(val)
    return _validate_exact_decimal_bounds(parsed)


def _parse_wal_lsn_wire(val: object) -> str:
    if not isinstance(val, str):
        raise ValueError("WAL_LSN_REQUIRES_STRING")
    match = _WAL_LSN_RE.match(val)
    if match is None:
        raise ValueError("WAL_LSN_INVALID_HEX_FORMAT")
    hi = int(match.group(1), 16)
    lo = int(match.group(2), 16)
    return f"{hi:X}/{lo:X}"


def _require_strict_int(val: object) -> int:
    if isinstance(val, bool) or not isinstance(val, int):
        raise ValueError("STRICT_INT_REQUIRED_NO_BOOL_OR_FLOAT")
    return val


def _require_strict_non_neg_int(val: object) -> int:
    parsed = _require_strict_int(val)
    if parsed < 0:
        raise ValueError("NON_NEGATIVE_INT_REQUIRED")
    return parsed


def _require_strict_pos_int(val: object) -> int:
    parsed = _require_strict_int(val)
    if parsed < 1:
        raise ValueError("POSITIVE_INT_REQUIRED")
    return parsed


def _require_strict_bps_int(val: object) -> int:
    parsed = _require_strict_int(val)
    if not (0 <= parsed <= 10_000):
        raise ValueError("BPS_INT_MUST_BE_BETWEEN_0_AND_10000")
    return parsed


def _parse_sha256_hex(val: object) -> str:
    if not isinstance(val, str) or not _HEX64_RE.match(val):
        raise ValueError("SHA256_MUST_BE_64_LOWER_HEX")
    return val


def _parse_ed25519_sig_hex(val: object) -> str:
    if not isinstance(val, str) or not _HEX128_RE.match(val):
        raise ValueError("ED25519_SIG_MUST_BE_128_LOWER_HEX")
    if val[:64] == val[64:]:
        raise ValueError("FORGED_DOUBLED_SHA256_SIGNATURE_REJECTED")
    return val


def _parse_revision_label(val: object) -> str:
    if not isinstance(val, str) or not _REV_LABEL_RE.match(val):
        raise ValueError("REVISION_LABEL_MUST_MATCH_R_DIGITS")
    return val


def _parse_market_profile_scope(val: object) -> str:
    if not isinstance(val, str) or not _MARKET_SCOPE_RE.match(val):
        raise ValueError("MARKET_PROFILE_SCOPE_INVALID")
    return val


def _parse_if_match_header(val: object) -> str:
    if not isinstance(val, str) or not _IF_MATCH_TOKEN_RE.match(val):
        raise ValueError("INVALID_IF_MATCH_CONCURRENCY_TOKEN")
    return val


def _parse_weak_etag(val: object) -> str:
    if not isinstance(val, str) or not _WEAK_ETAG_RE.match(val):
        raise ValueError("INVALID_WEAK_ETAG_HEADER")
    return val


def _parse_blob_uri(val: object) -> str:
    if not isinstance(val, str) or ".." in val or not _BLOB_URI_RE.match(val):
        raise ValueError("INVALID_BLOB_URI")
    if val.startswith(_HOLDOUT_VAULT_URI_PREFIX):
        raise ValueError("HOLDOUT_VAULT_URI_FORBIDDEN_ON_GATEWAY_WIRE")
    return val


def _parse_tz_aware_datetime(val: object) -> datetime:
    if isinstance(val, datetime):
        if val.tzinfo is None or val.utcoffset() is None:
            raise ValueError("NAIVE_DATETIME_FORBIDDEN")
        return val
    if isinstance(val, str):
        parsed = datetime.fromisoformat(val.replace("Z", "+00:00"))
        if parsed.tzinfo is None or parsed.utcoffset() is None:
            raise ValueError("NAIVE_DATETIME_FORBIDDEN")
        return parsed
    raise ValueError("INVALID_DATETIME_VALUE")


ExactDecimalWire = Annotated[
    Decimal,
    BeforeValidator(_parse_exact_decimal_wire),
    PlainSerializer(lambda v: format(v, "f"), return_type=str, when_used="json"),
    WithJsonSchema(
        {"type": "string", "pattern": r"^-?[0-9]+(?:\.[0-9]+)?$", "maxLength": 64},
        mode="validation",
    ),
    WithJsonSchema(
        {"type": "string", "pattern": r"^-?[0-9]+(?:\.[0-9]+)?$", "maxLength": 64},
        mode="serialization",
    ),
]

WalLsnWire = Annotated[
    str,
    BeforeValidator(_parse_wal_lsn_wire),
    WithJsonSchema({"type": "string", "pattern": r"^[0-9A-F]{1,8}/[0-9A-F]{1,8}$"}, mode="validation"),
    WithJsonSchema({"type": "string", "pattern": r"^[0-9A-F]{1,8}/[0-9A-F]{1,8}$"}, mode="serialization"),
]

StrictInt = Annotated[
    int,
    BeforeValidator(_require_strict_int),
    WithJsonSchema({"type": "integer"}, mode="validation"),
    WithJsonSchema({"type": "integer"}, mode="serialization"),
]

StrictNonNegInt = Annotated[
    int,
    BeforeValidator(_require_strict_non_neg_int),
    WithJsonSchema({"type": "integer", "minimum": 0}, mode="validation"),
    WithJsonSchema({"type": "integer", "minimum": 0}, mode="serialization"),
]

StrictPosInt = Annotated[
    int,
    BeforeValidator(_require_strict_pos_int),
    WithJsonSchema({"type": "integer", "minimum": 1}, mode="validation"),
    WithJsonSchema({"type": "integer", "minimum": 1}, mode="serialization"),
]

StrictBpsInt = Annotated[
    int,
    BeforeValidator(_require_strict_bps_int),
    WithJsonSchema({"type": "integer", "minimum": 0, "maximum": 10000}, mode="validation"),
    WithJsonSchema({"type": "integer", "minimum": 0, "maximum": 10000}, mode="serialization"),
]

Sha256HexWire = Annotated[
    str,
    BeforeValidator(_parse_sha256_hex),
    WithJsonSchema({"type": "string", "pattern": r"^[0-9a-f]{64}$"}, mode="validation"),
    WithJsonSchema({"type": "string", "pattern": r"^[0-9a-f]{64}$"}, mode="serialization"),
]

Ed25519SigHexWire = Annotated[
    str,
    BeforeValidator(_parse_ed25519_sig_hex),
    WithJsonSchema({"type": "string", "pattern": r"^[0-9a-f]{128}$"}, mode="validation"),
    WithJsonSchema({"type": "string", "pattern": r"^[0-9a-f]{128}$"}, mode="serialization"),
]

RevisionLabelWire = Annotated[
    str,
    BeforeValidator(_parse_revision_label),
    WithJsonSchema({"type": "string", "pattern": r"^R[0-9]{1,4}$"}, mode="validation"),
    WithJsonSchema({"type": "string", "pattern": r"^R[0-9]{1,4}$"}, mode="serialization"),
]

MarketProfileScopeWire = Annotated[
    str,
    BeforeValidator(_parse_market_profile_scope),
    WithJsonSchema({"type": "string", "pattern": r"^[A-Z0-9][A-Z0-9_]{1,47}$"}, mode="validation"),
    WithJsonSchema({"type": "string", "pattern": r"^[A-Z0-9][A-Z0-9_]{1,47}$"}, mode="serialization"),
]

IfMatchHeaderWire = Annotated[
    str,
    BeforeValidator(_parse_if_match_header),
    WithJsonSchema(
        {
            "type": "string",
            "pattern": r'^(?:"v:[0-9]+(\.[0-9]+){6}:t:[0-9]+"|v:[0-9]+(\.[0-9]+){6}:t:[0-9]+)$',
        },
        mode="validation",
    ),
    WithJsonSchema(
        {
            "type": "string",
            "pattern": r'^(?:"v:[0-9]+(\.[0-9]+){6}:t:[0-9]+"|v:[0-9]+(\.[0-9]+){6}:t:[0-9]+)$',
        },
        mode="serialization",
    ),
]

WeakEtagWire = Annotated[
    str,
    BeforeValidator(_parse_weak_etag),
    WithJsonSchema({"type": "string", "pattern": r'^W/"[^\r\n"]+"$'}, mode="validation"),
    WithJsonSchema({"type": "string", "pattern": r'^W/"[^\r\n"]+"$'}, mode="serialization"),
]

BlobUriWire = Annotated[
    str,
    BeforeValidator(_parse_blob_uri),
    WithJsonSchema({"type": "string", "pattern": r"^blob://[a-z0-9][a-z0-9-]{2,62}/[^\s]+$"}, mode="validation"),
    WithJsonSchema({"type": "string", "pattern": r"^blob://[a-z0-9][a-z0-9-]{2,62}/[^\s]+$"}, mode="serialization"),
]

TzAwareDatetimeWire = Annotated[
    datetime,
    BeforeValidator(_parse_tz_aware_datetime),
    WithJsonSchema({"type": "string", "format": "date-time"}, mode="validation"),
    WithJsonSchema({"type": "string", "format": "date-time"}, mode="serialization"),
]


class DemandWireModel(BaseModel):
    """Strict immutable base model for every Demand FastAPI request and response."""

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        str_strip_whitespace=False,
    )


# =============================================================================
# 2. Canonical Lockstep Enums (1-to-1 Parity With Shared Kernel & Ports)
# =============================================================================

class LifecycleStage(StrEnum):
    S1_ENQUIRY_INGESTED = "S1_ENQUIRY_INGESTED"
    S2_CLASSIFIED_AND_TRIAGED = "S2_CLASSIFIED_AND_TRIAGED"
    S3_BUYER_RFI_HOLD = "S3_BUYER_RFI_HOLD"
    S4_TECHNICAL_SYNTHESIS_DRAFT = "S4_TECHNICAL_SYNTHESIS_DRAFT"
    S5_SOURCING_LEADTIME_RESOLVED = "S5_SOURCING_LEADTIME_RESOLVED"
    S6_VALUATION_AND_TERMS_RESOLVED = "S6_VALUATION_AND_TERMS_RESOLVED"
    S7_ENGINEER_WORKBENCH_REVIEW = "S7_ENGINEER_WORKBENCH_REVIEW"
    S8_FROZEN_PROPOSAL_ISSUED = "S8_FROZEN_PROPOSAL_ISSUED"
    S9_ADDENDUM_REVISION_FORK = "S9_ADDENDUM_REVISION_FORK"
    S10_CLOSED_WON_PO_RECONCILED = "S10_CLOSED_WON_PO_RECONCILED"


class TurnExecutionStatus(StrEnum):
    QUEUED = "QUEUED"
    RUNNING_GUILD = "RUNNING_GUILD"
    AWAITING_ENGINEER_ASSIST = "AWAITING_ENGINEER_ASSIST"
    READY_FOR_REVIEW = "READY_FOR_REVIEW"
    ISSUED_FROZEN = "ISSUED_FROZEN"
    SUPERSEDED_IN_FLIGHT = "SUPERSEDED_IN_FLIGHT"
    FAILED_RECOVERABLE = "FAILED_RECOVERABLE"


class CopilotPaceMode(StrEnum):
    GUIDED_COPILOT = "GUIDED_COPILOT"
    EXPRESS_AUTO_ADVANCE = "EXPRESS_AUTO_ADVANCE"


class AirlockDisposition(StrEnum):
    ADMIT_TECHNICAL_EVIDENCE = "ADMIT_TECHNICAL_EVIDENCE"
    CHIRAL_TURNAROUND_SCHEDULE = "CHIRAL_TURNAROUND_SCHEDULE"
    ADMIT_BUYER_ANNOTATED_REVISION = "ADMIT_BUYER_ANNOTATED_REVISION"
    ADMIT_SUBVENDOR_TECHNICAL_OFFER = "ADMIT_SUBVENDOR_TECHNICAL_OFFER"
    QUARANTINE_INTERNAL_COSTING = "QUARANTINE_INTERNAL_COSTING"
    QUARANTINE_CURRENT_QUOTE_OUTPUT = "QUARANTINE_CURRENT_QUOTE_OUTPUT"
    QUARANTINE_CROSS_CASE_MISFILE = "QUARANTINE_CROSS_CASE_MISFILE"
    QUARANTINE_OS_NOISE = "QUARANTINE_OS_NOISE"
    REJECT_UNSAFE_OR_UNSUPPORTED = "REJECT_UNSAFE_OR_UNSUPPORTED"


class PostOcrVerificationState(StrEnum):
    NOT_REQUIRED = "NOT_REQUIRED"
    PENDING_POST_OCR_VERIFICATION = "PENDING_POST_OCR_VERIFICATION"
    VERIFIED_ADMITTED = "VERIFIED_ADMITTED"
    VERIFIED_QUARANTINED = "VERIFIED_QUARANTINED"


class UploadLaneKind(StrEnum):
    NONE = "NONE"
    H1A_GATEWAY_MULTIPART = "H1A_GATEWAY_MULTIPART"
    H1B_PRESIGNED_BLOB_SAS = "H1B_PRESIGNED_BLOB_SAS"


class DemandPreflightDisposition(StrEnum):
    SKIP_ALREADY_COMMITTED = "SKIP_ALREADY_COMMITTED"
    DEDUP_ALIAS_LINKED_NO_UPLOAD = "DEDUP_ALIAS_LINKED_NO_UPLOAD"
    ATTACH_IN_FLIGHT_JOB = "ATTACH_IN_FLIGHT_JOB"
    BLOCKED_PREVIOUSLY_SECURITY_REJECTED = "BLOCKED_PREVIOUSLY_SECURITY_REJECTED"
    UPLOAD_REQUIRED = "UPLOAD_REQUIRED"


class AuthorityTier(IntEnum):
    T1_BUYER_RFI_OR_ADDENDUM = 1
    T2_LINE_DATASHEET_OR_EMAIL = 2
    T3A_PROJECT_SPEC_BOQ_GAD = 3
    T3B_REF_PRIOR_PO_OR_COMPETITOR = 4
    T4_GENERAL_TENDER_GTC = 5
    T5_INDUSTRY_BASELINE_CODE = 6


class CommercialScopeMode(StrEnum):
    TECHNICAL_ONLY_QUOTED_SEPARATELY = "TECHNICAL_ONLY_QUOTED_SEPARATELY"
    COMMERCIAL_PRICED_ACTIVE = "COMMERCIAL_PRICED_ACTIVE"


class EvidenceSourceKind(StrEnum):
    BUYER_ARTIFACT = "BUYER_ARTIFACT"
    CATALOG_BROCHURE = "CATALOG_BROCHURE"


class PhysicsConstraintDomain(StrEnum):
    BUOYANCY_COLLAPSE = "BUOYANCY_COLLAPSE"
    PT_DERATING = "PT_DERATING"
    CORROSION_FIVE_ROLE = "CORROSION_FIVE_ROLE"
    STEAM_MICA = "STEAM_MICA"
    SECTION_SPLIT = "SECTION_SPLIT"


class FeedbackAttributionKind(StrEnum):
    SKILL_PLAYBOOK = "SKILL_PLAYBOOK"
    STEWARD_OVERLAY = "STEWARD_OVERLAY"
    PLANT_EPISODE = "PLANT_EPISODE"
    CHANNEL_LENS = "CHANNEL_LENS"
    PARTNER_PROFILE = "PARTNER_PROFILE"


class AttributionControlState(StrEnum):
    KEPT_APPLIED = "KEPT_APPLIED"
    EXCLUDED_FOR_THIS_ENQUIRY = "EXCLUDED_FOR_THIS_ENQUIRY"


class ProseGateStatus(StrEnum):
    DETERMINISTIC_TEMPLATE_ONLY = "DETERMINISTIC_TEMPLATE_ONLY"
    VERIFIED_FACT_BOUND_PROSE = "VERIFIED_FACT_BOUND_PROSE"
    FALLBACK_TO_DETERMINISTIC_TEMPLATE = "FALLBACK_TO_DETERMINISTIC_TEMPLATE"


class AssistReasonKind(StrEnum):
    SAME_TIER_CONFLICT = "SAME_TIER_CONFLICT"
    LOW_CONF_BBOX_CROP = "LOW_CONF_BBOX_CROP"
    MISSING_MANDATORY_FACT = "MISSING_MANDATORY_FACT"
    OPEN_WORLD_ESCAPE = "OPEN_WORLD_ESCAPE"
    AMBIGUOUS_PORTFOLIO_ROUTING = "AMBIGUOUS_PORTFOLIO_ROUTING"
    LOOP_A_SCHEDULE_PARETO_TRADEOFF = "LOOP_A_SCHEDULE_PARETO_TRADEOFF"
    UNVERIFIED_VERBAL_ASSERTION = "UNVERIFIED_VERBAL_ASSERTION"
    CRITICAL_BLIND_SPOT_VETO = "CRITICAL_BLIND_SPOT_VETO"


class BlindSpotProbeCode(StrEnum):
    UNCONSUMED_SPAN = "UNCONSUMED_SPAN"
    RASTER_CAP_OVERFLOW = "RASTER_CAP_OVERFLOW"
    MISSING_REFERENCED_SPEC = "MISSING_REFERENCED_SPEC"
    SITE_EMAIL_COUPLING = "SITE_EMAIL_COUPLING"
    NEAR_MARGIN_ASSUMPTION = "NEAR_MARGIN_ASSUMPTION"
    COMMERCIAL_GTC_HANDOFF = "COMMERCIAL_GTC_HANDOFF"


class BlindSpotSeverity(StrEnum):
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    INFO = "INFO"


class SteeringCommandKind(StrEnum):
    EXCLUDE_OUT_OF_PORTFOLIO_GROUPS = "EXCLUDE_OUT_OF_PORTFOLIO_GROUPS"
    APPLY_PARTNER_SPEC_PROFILE = "APPLY_PARTNER_SPEC_PROFILE"
    SET_GROUP_MATERIAL_PREFERENCE = "SET_GROUP_MATERIAL_PREFERENCE"
    SPLIT_STALLED_GROUPS_TO_SEPARATE_LOT = "SPLIT_STALLED_GROUPS_TO_SEPARATE_LOT"
    EXCLUDE_PRECEDENT_FOR_ENQUIRY = "EXCLUDE_PRECEDENT_FOR_ENQUIRY"
    SET_PACE_MODE = "SET_PACE_MODE"


class QuoteOverrideReasonKind(StrEnum):
    ONE_OFF_CUSTOMER_OR_PRICE_CONCESSION = "ONE_OFF_CUSTOMER_OR_PRICE_CONCESSION"
    SHOP_STOCK_OR_LEADTIME_WORKAROUND = "SHOP_STOCK_OR_LEADTIME_WORKAROUND"
    BROWNFIELD_EXISTING_SITE_HARDWARE = "BROWNFIELD_EXISTING_SITE_HARDWARE"
    NOMINATE_REUSABLE_CATALOG_OR_SPEC_RULE = "NOMINATE_REUSABLE_CATALOG_OR_SPEC_RULE"


class OverridePromotionScope(StrEnum):
    GLOBAL_TENANT_CATALOG = "GLOBAL_TENANT_CATALOG"
    CONSULTANT_SPEC_STANDARD = "CONSULTANT_SPEC_STANDARD"
    BUYER_OR_END_USER_ACCOUNT = "BUYER_OR_END_USER_ACCOUNT"


class OverridePrecedenceRank(StrEnum):
    T0_SAFETY_PHYSICS_INVARIANT = "T0_SAFETY_PHYSICS_INVARIANT"
    HUMAN_LOCKED_OVERRIDE = "HUMAN_LOCKED_OVERRIDE"
    BUYER_AUTHORITY_LATTICE = "BUYER_AUTHORITY_LATTICE"


class QuoteAutonomyTier(StrEnum):
    MANUAL_ONLY_T0 = "MANUAL_ONLY_T0"
    ASSISTED_DRAFT_T1 = "ASSISTED_DRAFT_T1"
    SUPERVISED_AUTOPILOT_T2 = "SUPERVISED_AUTOPILOT_T2"


class NurseryRolloutStage(StrEnum):
    SHADOW_OBSERVATION_ONLY = "SHADOW_OBSERVATION_ONLY"
    CANARY_ASSISTED_PILOT = "CANARY_ASSISTED_PILOT"
    GRADUATED_CO_PILOT = "GRADUATED_CO_PILOT"


class DemandKillSwitchActionKind(StrEnum):
    KILL_SWITCH_ENGAGED = "KILL_SWITCH_ENGAGED"
    KILL_SWITCH_RELEASED = "KILL_SWITCH_RELEASED"
    AUTONOMY_TIER_CHANGED = "AUTONOMY_TIER_CHANGED"
    NURSERY_STAGE_CHANGED = "NURSERY_STAGE_CHANGED"
    QOS_POLICY_UPDATED = "QOS_POLICY_UPDATED"


class DemandUatRunScope(StrEnum):
    DEV_55_DRY_RUN = "DEV_55_DRY_RUN"
    RELEASE_GATE_BLIND_HOLDOUT = "RELEASE_GATE_BLIND_HOLDOUT"


class DemandUatExecutionStatus(StrEnum):
    QUEUED_FOR_CANARY_JOB = "QUEUED_FOR_CANARY_JOB"
    RUNNING_IN_AIRLOCK = "RUNNING_IN_AIRLOCK"
    COMPLETED_PASS = "COMPLETED_PASS"
    COMPLETED_GATE_BLOCKED = "COMPLETED_GATE_BLOCKED"
    FAILED_AIRLOCK_ABORT = "FAILED_AIRLOCK_ABORT"


class SafetyExceptionClass(StrEnum):
    SILENT_EX_DOWNGRADE_VETO = "SILENT_EX_DOWNGRADE_VETO"
    LAWFUL_IS_BARRIER_WP_EXEMPTION = "LAWFUL_IS_BARRIER_WP_EXEMPTION"
    FLUID_PHASE_MISMATCH_VETO = "FLUID_PHASE_MISMATCH_VETO"
    NEGATIVE_PRESSURE_VACUUM_SIGN_LOSS = "NEGATIVE_PRESSURE_VACUUM_SIGN_LOSS"
    CROSS_SHEET_SG_OR_TAG_DROP = "CROSS_SHEET_SG_OR_TAG_DROP"
    SILENT_TEMP_OR_RANGE_DERATING = "SILENT_TEMP_OR_RANGE_DERATING"
    SILENT_WETTED_MOC_SUBSTITUTION = "SILENT_WETTED_MOC_SUBSTITUTION"
    QUANTITY_OR_SIZE_COLLAPSE = "QUANTITY_OR_SIZE_COLLAPSE"
    LEGAL_KYC_TAX_OR_WARRANTY_DRIFT = "LEGAL_KYC_TAX_OR_WARRANTY_DRIFT"
    TOXIC_CORRUPT_DATASHEET_ANOMALY = "TOXIC_CORRUPT_DATASHEET_ANOMALY"


class SafetyExceptionAdjudicationStatus(StrEnum):
    RATIFIED_ACTIVE = "RATIFIED_ACTIVE"
    SUPERSEDED = "SUPERSEDED"
    REVOKED = "REVOKED"


class PoReconciliationVerdictKind(StrEnum):
    CLOSED_WON_VERIFIED = "CLOSED_WON_VERIFIED"
    BLOCKED_EPOCH_SAFETY_RECALL = "BLOCKED_EPOCH_SAFETY_RECALL"
    BLOCKED_OPEN_CONDITIONAL_HOLDS = "BLOCKED_OPEN_CONDITIONAL_HOLDS"
    REJECTED_PO_TECHNICAL_DRIFT_REQUIRES_ADDENDUM_FORK = (
        "REJECTED_PO_TECHNICAL_DRIFT_REQUIRES_ADDENDUM_FORK"
    )
    REJECTED_WAIVER_STRIPPED_BY_PO = "REJECTED_WAIVER_STRIPPED_BY_PO"
    REJECTED_PO_GTC_CLAUSE_MISALIGNED = "REJECTED_PO_GTC_CLAUSE_MISALIGNED"
    REJECTED_TAG_OR_LOT_CONSERVATION_MISMATCH = (
        "REJECTED_TAG_OR_LOT_CONSERVATION_MISMATCH"
    )


class PoCommercialSeverabilityMode(StrEnum):
    DEFERRED_WALL1_V1 = "DEFERRED_WALL1_V1"
    COMMERCIAL_V2_ACTIVE = "COMMERCIAL_V2_ACTIVE"


class PdfAnchorKindCode(StrEnum):
    PDF_ORDERING_BOX = "PDF_ORDERING_BOX"
    PDF_SPEC_TABLE = "PDF_SPEC_TABLE"
    PDF_FIGURE_CALLOUT = "PDF_FIGURE_CALLOUT"
    PDF_PROSE_BLOCK = "PDF_PROSE_BLOCK"


class NotaryKeyLifecycleState(StrEnum):
    ACTIVE = "ACTIVE"
    RETIRED_VALID_FOR_HISTORY = "RETIRED_VALID_FOR_HISTORY"
    COMPROMISED_REVOKED = "COMPROMISED_REVOKED"


class ExportArtifactKind(StrEnum):
    OFFER_DOCX = "OFFER_DOCX"
    OFFER_PDF = "OFFER_PDF"
    SCHEDULE_XLSX = "SCHEDULE_XLSX"
    TURNAROUND_XLSX = "TURNAROUND_XLSX"
    TURNAROUND_CSV = "TURNAROUND_CSV"
    RFI_PACK_DOCX = "RFI_PACK_DOCX"
    RFI_PACK_PDF = "RFI_PACK_PDF"
    RFI_PACK_XLSX = "RFI_PACK_XLSX"


class OccConflictCode(StrEnum):
    OCC_TURN_CONFLICT = "OCC_TURN_CONFLICT"
    PREEMPTION_EPOCH_SUPERSEDED = "PREEMPTION_EPOCH_SUPERSEDED"
    STALE_SCREEN_LSN_FENCE = "STALE_SCREEN_LSN_FENCE"
    REVISION_ALREADY_FROZEN = "REVISION_ALREADY_FROZEN"


class RevisionTriggerRegime(StrEnum):
    INITIAL_INTAKE = "INITIAL_INTAKE"
    IN_FLIGHT_PRE_S8 = "IN_FLIGHT_PRE_S8"
    POST_S8_FORK = "POST_S8_FORK"


class CalibrationCohortProvenanceKind(StrEnum):
    DEV_55_EXOGENOUS_GOLD = "DEV_55_EXOGENOUS_GOLD"
    SETTLED_S10_HUMAN_VERIFIED = "SETTLED_S10_HUMAN_VERIFIED"
    COMBINED_EXOGENOUS_VERIFIED = "COMBINED_EXOGENOUS_VERIFIED"


class DemandAuthModeWire(StrEnum):
    ENTRA_OIDC_V2 = "ENTRA_OIDC_V2"
    EPHEMERAL_OIDC_RS256 = "EPHEMERAL_OIDC_RS256"


class ApprovalPinKind(StrEnum):
    SLOT_OVERRIDE = "SLOT_OVERRIDE"
    OPEN_WORLD_CUSTOM_ESCAPE_O = "OPEN_WORLD_CUSTOM_ESCAPE_O"
    STATUTORY_WAIVER_PIN = "STATUTORY_WAIVER_PIN"
    CONFLICT_RESOLUTION = "CONFLICT_RESOLUTION"
    VERBAL_ASSERTION_CONFIRM = "VERBAL_ASSERTION_CONFIRM"


# =============================================================================
# 3. Shared Wire Primitives (Seven-Key v_live, BBox, Glassbox, OCC & Step-Up)
# =============================================================================

class CompositeVersionVectorDto(DemandWireModel):
    """Canonical seven-slot version vector serialized strictly as a named JSON object."""

    v_intake: StrictNonNegInt
    v_compliance: StrictNonNegInt
    v_bom: StrictNonNegInt
    v_sourcing: StrictNonNegInt
    v_pricing: StrictNonNegInt
    v_terms: StrictNonNegInt
    v_proposal: StrictNonNegInt

    def to_etag(self, turn_seq: int) -> str:
        slots = ".".join(
            str(v)
            for v in (
                self.v_intake,
                self.v_compliance,
                self.v_bom,
                self.v_sourcing,
                self.v_pricing,
                self.v_terms,
                self.v_proposal,
            )
        )
        return f'"v:{slots}:t:{turn_seq}"'


class NormalizedBBoxBpsDto(DemandWireModel):
    x0_bps: StrictBpsInt
    y0_bps: StrictBpsInt
    x1_bps: StrictBpsInt
    y1_bps: StrictBpsInt
    poly8_bps: tuple[
        StrictBpsInt,
        StrictBpsInt,
        StrictBpsInt,
        StrictBpsInt,
        StrictBpsInt,
        StrictBpsInt,
        StrictBpsInt,
        StrictBpsInt,
    ] | None = None

    @model_validator(mode="after")
    def _validate_bounds(self) -> NormalizedBBoxBpsDto:
        if self.x0_bps > self.x1_bps or self.y0_bps > self.y1_bps:
            raise ValueError("BBOX_BPS_MIN_EXCEEDS_MAX")
        return self


class SpatialEvidenceCitationDto(DemandWireModel):
    source_kind: EvidenceSourceKind
    document_id: str = Field(min_length=1, max_length=128)
    document_label: str = Field(min_length=1, max_length=256)
    authority_tier: AuthorityTier | None = None
    page_number: StrictPosInt
    bbox_bps: NormalizedBBoxBpsDto
    verbatim_excerpt: str = Field(max_length=1024)
    calibrated_conf_bps: StrictBpsInt


class PhysicsProofWitnessDto(DemandWireModel):
    rule_or_formula_id: str = Field(min_length=1, max_length=128)
    constraint_domain: PhysicsConstraintDomain
    lhs_expression: str = Field(min_length=1, max_length=256)
    lhs_value: ExactDecimalWire
    comparator: Literal["<", "<=", "==", ">=", ">", "!="]
    rhs_value: ExactDecimalWire
    satisfied: bool
    human_summary: str = Field(min_length=1, max_length=1024)


class OverlayCitationBadgeDto(DemandWireModel):
    overlay_id: UUID
    family_code: str = Field(min_length=1, max_length=64)
    target_field_path: str = Field(min_length=1, max_length=256)
    brochure_hover_anchor_id: UUID | None = None
    steward_role_badge: str = Field(min_length=1, max_length=64)
    rationale_summary: str = Field(min_length=1, max_length=512)
    ed25519_sig_prefix16: str = Field(min_length=16, max_length=16)


class AppliedFeedbackAttributionDto(DemandWireModel):
    attribution_kind: FeedbackAttributionKind
    source_record_id: str = Field(min_length=1, max_length=128)
    digest_sha256: Sha256HexWire
    title: str = Field(min_length=1, max_length=256)
    effect_summary: str = Field(min_length=1, max_length=1024)
    engineer_exclusion_allowed: bool
    control_state: AttributionControlState = AttributionControlState.KEPT_APPLIED
    affected_spec_group_ids: tuple[str, ...] = ()
    overlay_badge: OverlayCitationBadgeDto | None = None


class EngineerAssistPromptCardDto(DemandWireModel):
    prompt_id: UUID
    spec_group_id: str = Field(min_length=1, max_length=128)
    affected_tag_numbers: tuple[str, ...]
    unblocking_tag_count: StrictPosInt
    reason_kind: AssistReasonKind
    question_headline: str = Field(min_length=1, max_length=512)
    engineering_context: str = Field(min_length=1, max_length=2048)
    candidate_choices: tuple[str, ...]
    citations: tuple[SpatialEvidenceCitationDto, ...]
    allow_promote_to_buyer_rfi: bool
    is_safety_or_conflict_blocker: bool = False
    confidence_deficit_bps: StrictBpsInt = 0
    lexorank_order: str = Field(default="0|hzzzzz:", min_length=1, max_length=64)


class BlindSpotRadarItemDto(DemandWireModel):
    probe_code: BlindSpotProbeCode
    severity: BlindSpotSeverity
    headline: str = Field(min_length=1, max_length=512)
    detail: str = Field(min_length=1, max_length=2048)
    citations: tuple[SpatialEvidenceCitationDto, ...]
    affected_spec_group_ids: tuple[str, ...] = ()
    blocks_frozen_issuance: bool = False


class MaskedColumnFingerprintDto(DemandWireModel):
    column_id: str = Field(min_length=1, max_length=128)
    column_coord: str = Field(min_length=1, max_length=128)
    header_text: str = Field(max_length=256)
    left_neighbor_header: str | None = None
    right_neighbor_header: str | None = None
    excel_number_format: str = Field(max_length=128)
    non_null_row_count: StrictNonNegInt
    magnitude_band: str = Field(min_length=1, max_length=64)
    zero_or_fifty_paise_ratio_bps: StrictBpsInt
    masked_shape_samples: tuple[str, ...] = Field(max_length=5)
    tainted_formula_count: StrictNonNegInt
    break_glass_available: Literal[False] = False


class ArtifactAirlockSummaryDto(DemandWireModel):
    artifact_id: UUID
    original_filename: str = Field(min_length=1, max_length=256)
    normalized_relative_path: str = Field(min_length=1, max_length=512)
    sha256: Sha256HexWire
    authority_tier: AuthorityTier | None = None
    airlock_disposition: AirlockDisposition
    post_ocr_verification_state: PostOcrVerificationState
    page_count: StrictNonNegInt


class OccTurnConflictDetailDto(DemandWireModel):
    quote_case_uuid: UUID
    revision_label: RevisionLabelWire
    conflict_code: OccConflictCode
    client_expected_v_live: CompositeVersionVectorDto
    client_expected_turn_seq: StrictNonNegInt
    server_v_live: CompositeVersionVectorDto
    server_turn_seq: StrictNonNegInt
    server_preemption_epoch: StrictPosInt
    server_wal_lsn: WalLsnWire | None = None
    conflicting_spec_group_ids: tuple[str, ...]
    server_mutated_spec_group_ids: tuple[str, ...]
    disjoint_rebase_eligible: bool


class ClaimCheckOverflowReceiptDto(DemandWireModel):
    tenant_id: UUID
    quote_case_uuid: UUID
    container_name: str = Field(min_length=3, max_length=63)
    blob_key: str = Field(min_length=1, max_length=221)
    compressed_sha256: Sha256HexWire
    uncompressed_byte_length: StrictPosInt
    compressed_byte_length: StrictPosInt


class StepUpAttestationDto(DemandWireModel):
    """Read-only server-emitted OIDC RS256 attestation receipt (NEVER accepted in client JSON bodies)."""

    tenant_id: UUID
    entra_tid: UUID
    entra_oid: UUID
    auth_scheme: DemandAuthModeWire
    token_uti_sha256: Sha256HexWire
    auth_age_seconds: StrictNonNegInt
    effective_roles: tuple[str, ...] = Field(min_length=1)
    revocation_checked_fail_closed: Literal[True] = True

    @model_validator(mode="after")
    def _validate_freshness(self) -> StepUpAttestationDto:
        if self.auth_age_seconds > 900:
            raise ValueError("STEP_UP_AUTH_AGE_EXCEEDS_900_SECONDS")
        return self


# =============================================================================
# 4. Cases, Dual-Lane Airlock & Turn-D1 Case Action DTOs (Routes #1-#6, #19-#20)
# =============================================================================

class CreateQuoteCaseRequestDto(DemandWireModel):
    external_case_ref: str = Field(min_length=1, max_length=128)
    enquiry_title: str = Field(min_length=1, max_length=512)
    customer_name_display: str = Field(min_length=1, max_length=256)
    pace_mode: CopilotPaceMode = CopilotPaceMode.GUIDED_COPILOT
    market_channel_lens_code: MarketProfileScopeWire | None = None
    buyer_account_id: UUID | None = None
    consultant_profile_id: UUID | None = None
    valid_until_date: date | None = None
    source_sandbox_draft_id: UUID | None = None

    @model_validator(mode="after")
    def _validate_wall1_fields(self) -> CreateQuoteCaseRequestDto:
        validate_wall_one_technical_text(self.enquiry_title, "enquiry_title")
        return self


class QuoteCaseHeadDto(DemandWireModel):
    tenant_id: UUID
    quote_case_uuid: UUID
    external_case_ref: str = Field(min_length=1, max_length=128)
    enquiry_title: str = Field(max_length=512)
    customer_name_display: str = Field(max_length=256)
    revision_label: RevisionLabelWire
    lifecycle_stage: LifecycleStage
    turn_exec_status: TurnExecutionStatus
    pace_mode: CopilotPaceMode
    commercial_scope_mode: CommercialScopeMode = CommercialScopeMode.TECHNICAL_ONLY_QUOTED_SEPARATELY
    v_live: CompositeVersionVectorDto
    turn_seq: StrictNonNegInt
    preemption_epoch: StrictPosInt
    committed_wal_lsn: WalLsnWire
    created_at_utc: TzAwareDatetimeWire


class QuoteCaseListResponseDto(DemandWireModel):
    items: tuple[QuoteCaseHeadDto, ...]
    total_count: StrictNonNegInt
    weak_etag: WeakEtagWire


class CheckHashesCandidateDto(DemandWireModel):
    client_sha256: Sha256HexWire
    byte_size: StrictPosInt
    normalized_relative_path: str = Field(min_length=1, max_length=512)
    declared_mime_type: str = Field(min_length=3, max_length=128)

    @model_validator(mode="after")
    def _validate_limits(self) -> CheckHashesCandidateDto:
        if self.byte_size > 262_144_000:
            raise ValueError("BYTE_SIZE_EXCEEDS_250_MIB")
        if ".." in self.normalized_relative_path:
            raise ValueError("PATH_TRAVERSAL_FORBIDDEN")
        return self


class CheckHashesRequestDto(DemandWireModel):
    candidates: tuple[CheckHashesCandidateDto, ...] = Field(min_length=1, max_length=500)


class CheckHashesItemDecisionDto(DemandWireModel):
    client_sha256: Sha256HexWire
    normalized_relative_path: str = Field(min_length=1, max_length=512)
    disposition: DemandPreflightDisposition
    recommended_lane: UploadLaneKind
    existing_artifact_id: UUID | None = None
    existing_job_id: UUID | None = None


class CheckHashesResponseDto(DemandWireModel):
    decisions: tuple[CheckHashesItemDecisionDto, ...]


class SasMintRequestDto(DemandWireModel):
    client_sha256: Sha256HexWire
    original_filename: str = Field(min_length=1, max_length=256)
    normalized_relative_path: str = Field(min_length=1, max_length=512)
    declared_mime_type: str = Field(min_length=3, max_length=128)
    declared_byte_size: StrictPosInt

    @model_validator(mode="after")
    def _validate_size_and_path(self) -> SasMintRequestDto:
        if self.declared_byte_size > 262_144_000:
            raise ValueError("DECLARED_BYTE_SIZE_EXCEEDS_250_MIB")
        if ".." in self.normalized_relative_path:
            raise ValueError("PATH_TRAVERSAL_FORBIDDEN")
        return self


class SasMintResponseDto(DemandWireModel):
    upload_session_id: UUID
    staging_blob_name: str = Field(min_length=1, max_length=221)
    upload_sas_url: str = Field(min_length=12, max_length=2048)
    expires_at_utc: TzAwareDatetimeWire
    max_block_bytes: StrictPosInt = 4_194_304


class UploadedArtifactDescriptorDto(DemandWireModel):
    upload_id: UUID
    original_filename: str = Field(min_length=1, max_length=256)
    normalized_relative_path: str = Field(min_length=1, max_length=512)
    declared_mime_type: str = Field(min_length=3, max_length=128)
    declared_byte_size: StrictPosInt
    sha256: Sha256HexWire
    quarantine_blob_uri: BlobUriWire

    @model_validator(mode="after")
    def _validate_quarantine_uri(self) -> UploadedArtifactDescriptorDto:
        if self.declared_byte_size > 262_144_000:
            raise ValueError("DECLARED_BYTE_SIZE_EXCEEDS_250_MIB")
        if ".." in self.normalized_relative_path:
            raise ValueError("PATH_TRAVERSAL_FORBIDDEN")
        if ".." in self.quarantine_blob_uri or not _QUARANTINE_STAGING_URI_RE.match(
            self.quarantine_blob_uri
        ):
            raise ValueError(
                "QUARANTINE_URI_MUST_MATCH_TENANT_UUID_STAGING_PREFIX"
            )
        return self


class SasCommitRequestDto(DemandWireModel):
    upload_session_id: UUID
    artifacts: tuple[UploadedArtifactDescriptorDto, ...] = Field(min_length=1, max_length=100)
    is_buyer_rfi_trickle_reply: bool = False


class ArtifactDispositionEntryDto(DemandWireModel):
    normalized_relative_path: str = Field(min_length=1, max_length=512)
    airlock_disposition: AirlockDisposition
    post_ocr_verification_state: PostOcrVerificationState


class PacketAdmissionReceiptDto(DemandWireModel):
    quote_case_uuid: UUID
    revision_label: RevisionLabelWire
    admitted_count: StrictNonNegInt
    quarantined_count: StrictNonNegInt
    dedup_alias_count: StrictNonNegInt
    artifact_dispositions: tuple[ArtifactDispositionEntryDto, ...]
    enqueued_job_id: UUID | None = None
    committed_wal_lsn: WalLsnWire


class OverrideArtifactMisfileRequestDto(DemandWireModel):
    target_disposition: Literal[
        AirlockDisposition.ADMIT_TECHNICAL_EVIDENCE,
        AirlockDisposition.ADMIT_BUYER_ANNOTATED_REVISION,
        AirlockDisposition.ADMIT_SUBVENDOR_TECHNICAL_OFFER,
    ]
    justification_note: str = Field(min_length=8, max_length=1024)

    @model_validator(mode="after")
    def _validate_wall1(self) -> OverrideArtifactMisfileRequestDto:
        validate_wall_one_technical_text(self.justification_note, "justification_note")
        return self


class OverrideArtifactMisfileResponseDto(DemandWireModel):
    quote_case_uuid: UUID
    revision_label: RevisionLabelWire
    artifact_id: UUID
    previous_disposition: AirlockDisposition
    new_disposition: AirlockDisposition
    committed_wal_lsn: WalLsnWire


class ApproveOcrOverflowRequestDto(DemandWireModel):
    artifact_id: UUID
    approved_page_indices: tuple[StrictNonNegInt, ...] = Field(min_length=1, max_length=500)
    estimated_micro_inr: StrictNonNegInt


class RasterOverflowApprovalGrantDto(DemandWireModel):
    quote_case_uuid: UUID
    tenant_id: UUID
    artifact_id: UUID
    approved_by_oid: UUID
    approved_role: str = Field(min_length=1, max_length=64)
    approved_page_indices: tuple[StrictNonNegInt, ...]
    estimated_micro_inr: StrictNonNegInt
    enqueued_job_id: UUID | None = None


# =============================================================================
# 5. Optical Page Manifest & Anchor DTOs (Routes #7-#9 — BpsCanvasViewport Parity)
# =============================================================================

class SubWordAmberHaloSpanDto(DemandWireModel):
    token_text: str = Field(min_length=1, max_length=256)
    native_witness_token: str | None = None
    reason_code: str = Field(min_length=1, max_length=128)
    bbox_bps: NormalizedBBoxBpsDto
    word_conf_bps: StrictBpsInt


class TokenCalloutRefDto(DemandWireModel):
    host_span: str = Field(min_length=1, max_length=256)
    clean_token: str = Field(min_length=1, max_length=256)
    marker: str = Field(min_length=1, max_length=32)
    position: Literal["INLINE", "TRAILING", "LEADING"]
    bbox_bps: NormalizedBBoxBpsDto | None = None


class TableSpannedCellSidecarDto(DemandWireModel):
    row_idx: StrictNonNegInt
    col_idx: StrictNonNegInt
    row_span: StrictPosInt = 1
    col_span: StrictPosInt = 1
    content: str = Field(max_length=4096)
    clean_content: str | None = None
    is_header: bool = False
    spanned_from: tuple[StrictNonNegInt, StrictNonNegInt] | None = None
    bbox_bps: NormalizedBBoxBpsDto


class PdfSpatialAnchorDto(DemandWireModel):
    anchor_id: str = Field(min_length=1, max_length=128)
    block_lexorank: str = Field(min_length=1, max_length=64)
    anchor_kind: PdfAnchorKindCode
    bbox_bps: NormalizedBBoxBpsDto
    optical_conf_bps: StrictBpsInt
    content_angle_cdeg: StrictInt
    span_angle_cdeg: StrictInt
    markdown_preview: str = Field(max_length=4096)
    glyph_premise_sha256: Sha256HexWire
    row_count: StrictNonNegInt
    col_count: StrictNonNegInt
    has_merged_spans: bool
    primary_archetype: str | None = None
    table_facets: tuple[str, ...] = ()
    table_label: str | None = None
    continuation_candidate: bool = False
    is_engineering_footnote: bool = False
    is_shared_legend: bool = False
    is_visual_figure: bool = False
    heading_level: StrictNonNegInt | None = None
    footnote_markers: tuple[str, ...] = ()
    unresolved_callout_markers: tuple[str, ...] = ()
    cross_ref_hints: tuple[str, ...] = ()
    watermark_flags: tuple[str, ...] = ()
    dual_witness_conflicts: tuple[str, ...] = ()
    amber_halo_spans: tuple[SubWordAmberHaloSpanDto, ...] = ()
    callout_refs: tuple[TokenCalloutRefDto, ...] = ()
    html_table_preview: str | None = None
    cells: tuple[TableSpannedCellSidecarDto, ...] = ()


class PageExtractionCacheSummaryDto(DemandWireModel):
    unit_index: StrictPosInt
    unit_sha256: Sha256HexWire
    engine_fingerprint: str = Field(min_length=1, max_length=128)
    normalizer_version: StrictPosInt
    normalizer_algo_rev: StrictPosInt = 1
    extractor_version: str = Field(min_length=1, max_length=128)
    png_blob_uri: BlobUriWire
    raw_engine_blob_uri: BlobUriWire
    anchors_blob_uri: BlobUriWire
    width_px: StrictPosInt
    height_px: StrictPosInt
    effective_dpi: StrictPosInt
    content_angle_cdeg: StrictInt
    text_layer_corrupt: bool
    gibberish_ratio_bps: StrictBpsInt
    triggered_signals: tuple[str, ...] = ()
    optical_conf_bps: StrictBpsInt
    anchor_count: StrictNonNegInt
    word_coverage_bps: StrictBpsInt = 0
    cache_disposition: str = Field(min_length=1, max_length=64)
    status_watermarks: tuple[str, ...] = ()


class SpotlightTargetDto(DemandWireModel):
    unit_index: StrictPosInt
    anchor_id: str = Field(min_length=1, max_length=128)
    sub_span_ref: str = Field(max_length=256)
    bbox_bps: NormalizedBBoxBpsDto


class ArtifactOpticalManifestDto(DemandWireModel):
    tenant_id: UUID
    artifact_id: UUID
    original_filename: str = Field(min_length=1, max_length=256)
    file_sha256: Sha256HexWire
    artifact_status: str = Field(min_length=1, max_length=64)
    extraction_gen: StrictPosInt
    active_extractor_version: str = Field(min_length=1, max_length=128)
    page_count: StrictNonNegInt
    billed_pages_count: StrictNonNegInt
    cache_avoided_pages_count: StrictNonNegInt
    billed_micro_inr: StrictNonNegInt
    avoided_micro_inr: StrictNonNegInt
    formatted_billed_inr: str = Field(min_length=1, max_length=64)
    formatted_avoided_inr: str = Field(min_length=1, max_length=64)
    pages: tuple[PageExtractionCacheSummaryDto, ...]
    anchors_by_page: dict[str, tuple[PdfSpatialAnchorDto, ...]]
    hydrated_sidecar_pages: tuple[StrictPosInt, ...] = ()
    spotlight_target: SpotlightTargetDto | None = None


class SinglePageOpticalAnchorsDto(DemandWireModel):
    tenant_id: UUID
    artifact_id: UUID
    extraction_gen: StrictPosInt
    unit_index: StrictPosInt
    page: PageExtractionCacheSummaryDto
    anchors: tuple[PdfSpatialAnchorDto, ...]
    hydrated_sidecar: bool
    spotlight_target: SpotlightTargetDto | None = None


# =============================================================================
# 6. Glassbox, Progress, Turns, Fork & Frozen Issuance DTOs (Routes #10-#14)
# =============================================================================

class TurnGlassboxEnvelopeDto(DemandWireModel):
    quote_case_uuid: UUID
    revision_label: RevisionLabelWire
    turn_seq: StrictNonNegInt
    v_live: CompositeVersionVectorDto
    turn_status: TurnExecutionStatus
    commercial_scope_mode: CommercialScopeMode = CommercialScopeMode.TECHNICAL_ONLY_QUOTED_SEPARATELY
    what_agent_just_did: tuple[str, ...]
    causal_citations: tuple[SpatialEvidenceCitationDto, ...]
    physics_proofs: tuple[PhysicsProofWitnessDto, ...]
    applied_feedback_learnings: tuple[AppliedFeedbackAttributionDto, ...]
    what_agent_plans_next: str = Field(max_length=2048)
    prioritized_human_actions: tuple[EngineerAssistPromptCardDto, ...]
    blind_spot_radar: tuple[BlindSpotRadarItemDto, ...]
    committed_wal_lsn: WalLsnWire | None = None
    prose_gate_status: ProseGateStatus = ProseGateStatus.DETERMINISTIC_TEMPLATE_ONLY
    ungrounded_tokens_rejected: tuple[str, ...] = ()


class GlassboxReadResponseDto(DemandWireModel):
    """Read-only Glassbox response folding artifact airlock and chiral fingerprints."""

    not_modified_304: bool
    weak_etag: WeakEtagWire
    strong_etag: IfMatchHeaderWire
    committed_wal_lsn: WalLsnWire
    preemption_epoch: StrictPosInt
    lifecycle_stage: LifecycleStage
    pace_mode: CopilotPaceMode
    envelope: TurnGlassboxEnvelopeDto | None = None
    artifact_airlock_summaries: tuple[ArtifactAirlockSummaryDto, ...] = ()
    chiral_column_fingerprints: tuple[MaskedColumnFingerprintDto, ...] = ()


class JobProgressResponseDto(DemandWireModel):
    quote_case_uuid: UUID
    revision_label: RevisionLabelWire
    latest_progress_seq: StrictNonNegInt
    weak_etag: WeakEtagWire | None = None
    quiescent: bool
    events: tuple[str, ...]


class EngineerTurnActionRequestDto(DemandWireModel):
    command_type: Literal["ENGINEER_TURN_ACTION"] = "ENGINEER_TURN_ACTION"
    action_id: UUID
    idempotency_key: str = Field(min_length=8, max_length=128)
    expected_preemption_epoch: StrictPosInt
    directive_kind: SteeringCommandKind | None = None
    target_assist_prompt_id: UUID | None = None
    target_spec_group_ids: tuple[str, ...] = ()
    selected_choice_value: str | None = None
    promote_to_buyer_rfi: bool = False
    excluded_attribution_id: str | None = None
    amber_selection_mark_id: str | None = Field(default=None, min_length=1, max_length=128)
    amber_selection_state: Literal["SELECTED", "UNSELECTED"] | None = None
    engineer_note: str = Field(default="", max_length=2048)

    @model_validator(mode="after")
    def _validate_wall1_and_action_target(self) -> EngineerTurnActionRequestDto:
        if self.engineer_note:
            validate_wall_one_technical_text(self.engineer_note, "engineer_note")
        if self.selected_choice_value:
            validate_wall_one_technical_text(self.selected_choice_value, "selected_choice_value")
        if (self.amber_selection_mark_id is None) != (self.amber_selection_state is None):
            raise ValueError("AMBER_SELECTION_MARK_ID_AND_STATE_MUST_BE_PAIRED")
        if (
            self.directive_kind is None
            and self.target_assist_prompt_id is None
            and self.amber_selection_mark_id is None
            and self.excluded_attribution_id is None
        ):
            raise ValueError("TURN_ACTION_REQUIRES_DIRECTIVE_OR_TARGET_PROMPT_OR_MARK_OR_ATTRIBUTION")
        return self


class OverrideReSolveRequestDto(DemandWireModel):
    command_type: Literal["OVERRIDE_RESOLVE"] = "OVERRIDE_RESOLVE"
    idempotency_key: str = Field(min_length=8, max_length=128)
    expected_preemption_epoch: StrictPosInt
    spec_group_id: str = Field(min_length=1, max_length=128)
    slot_id: str = Field(min_length=1, max_length=128)
    override_value: str = Field(min_length=1, max_length=512)
    reason_chip: QuoteOverrideReasonKind
    promotion_scope: OverridePromotionScope | None = None
    justification_note: str = Field(min_length=8, max_length=2048)

    @model_validator(mode="after")
    def _validate_override_rules(self) -> OverrideReSolveRequestDto:
        validate_wall_one_technical_text(self.override_value, "override_value")
        validate_wall_one_technical_text(self.justification_note, "justification_note")
        if (
            self.reason_chip is QuoteOverrideReasonKind.NOMINATE_REUSABLE_CATALOG_OR_SPEC_RULE
            and self.promotion_scope is None
        ):
            raise ValueError("PROMOTION_SCOPE_REQUIRED_FOR_REUSABLE_RULE_NOMINATION")
        return self


TurnActionRequestUnion = Annotated[
    EngineerTurnActionRequestDto | OverrideReSolveRequestDto,
    Field(discriminator="command_type"),
]


class CommittedTurnReceiptDto(DemandWireModel):
    committed: bool
    conflict_code: OccConflictCode | None = None
    quote_case_uuid: UUID
    revision_label: RevisionLabelWire
    committed_turn_seq: StrictNonNegInt
    v_live: CompositeVersionVectorDto
    strong_etag: IfMatchHeaderWire
    turn_status: TurnExecutionStatus
    committed_wal_lsn: WalLsnWire | None = None
    worm_row_chain_sha256: Sha256HexWire | None = None
    idempotent_replay: bool = False
    claim_check_overflow: ClaimCheckOverflowReceiptDto | None = None


class ForkQuoteRevisionRequestDto(DemandWireModel):
    addendum_artifacts: tuple[UploadedArtifactDescriptorDto, ...] = Field(min_length=1, max_length=100)
    fork_rationale: str = Field(default="", max_length=1024)

    @model_validator(mode="after")
    def _validate_wall1(self) -> ForkQuoteRevisionRequestDto:
        if self.fork_rationale:
            validate_wall_one_technical_text(self.fork_rationale, "fork_rationale")
        return self


class RevisionForkReceiptDto(DemandWireModel):
    quote_case_uuid: UUID
    source_revision_label: RevisionLabelWire
    target_revision_label: RevisionLabelWire
    trigger_regime: Literal[
        RevisionTriggerRegime.IN_FLIGHT_PRE_S8,
        RevisionTriggerRegime.POST_S8_FORK,
    ]
    new_preemption_epoch: StrictPosInt
    carried_forward_group_ids: tuple[str, ...]
    invalidated_group_ids: tuple[str, ...]
    committed_wal_lsn: WalLsnWire
    created_at_utc: TzAwareDatetimeWire


class AuthorityApprovalPinRequestDto(DemandWireModel):
    pin_id: UUID
    pin_kind: ApprovalPinKind
    precedence_rank: OverridePrecedenceRank
    target_spec_group_id: str | None = None
    premise_constraint_hash: Sha256HexWire
    rationale_text: str = Field(min_length=4, max_length=1024)

    @model_validator(mode="after")
    def _validate_wall1(self) -> AuthorityApprovalPinRequestDto:
        validate_wall_one_technical_text(self.rationale_text, "rationale_text")
        return self


class IssueFrozenQuoteRequestDto(DemandWireModel):
    """Inbound S7->S8 issuance payload (optional 2-person countersigner arrives ONLY via verified X-Countersigner-Authorization RS256 Bearer header)."""

    idempotency_key: str = Field(min_length=8, max_length=128)
    expected_preemption_epoch: StrictPosInt
    client_view_lsn: WalLsnWire
    approval_pins: tuple[AuthorityApprovalPinRequestDto, ...] = ()


class FrozenQuoteIssuanceReceiptDto(DemandWireModel):
    snapshot_id: UUID
    quote_case_uuid: UUID
    revision_label: RevisionLabelWire
    committed_turn_seq: StrictPosInt
    v_live_sealed: CompositeVersionVectorDto
    reproducibility_vector_sha256: Sha256HexWire
    worm_chain_sha256: Sha256HexWire
    notary_key_id: str = Field(min_length=1, max_length=128)
    committed_wal_lsn: WalLsnWire
    outbox_event_id: UUID
    issued_at_utc: TzAwareDatetimeWire


# =============================================================================
# 7. PO Reconciliation, Offline Replay & Recall Radar DTOs (Routes #15-#18)
# =============================================================================

class ReconcilePoRequestDto(DemandWireModel):
    po_reference_no: str = Field(min_length=1, max_length=128)
    po_artifact_ids: tuple[UUID, ...] = Field(min_length=1, max_length=50)


class PoReconciliationHyperedgeResultDto(DemandWireModel):
    reconciliation_id: UUID
    quote_case_uuid: UUID
    revision_label: RevisionLabelWire
    po_reference_no: str = Field(min_length=1, max_length=128)
    verdict: PoReconciliationVerdictKind
    p1_technical_containment_passed: bool
    p2_waiver_survival_passed: bool
    p3_gtc_and_zero_holds_passed: bool
    p4_physical_lot_conservation_passed: bool
    commercial_severability_mode: PoCommercialSeverabilityMode
    epoch_fence_passed: bool
    mismatch_details: tuple[str, ...]
    episodic_eligible_slot_ids: tuple[str, ...]


class PostCommitRevokeNoticeDto(DemandWireModel):
    revoked_epoch_sha256: Sha256HexWire
    revoked_at_utc: TzAwareDatetimeWire
    affected_spec_group_ids: tuple[str, ...]
    advisory_summary: str = Field(min_length=1, max_length=1024)


class OfflineReplayVerificationReportDto(DemandWireModel):
    snapshot_id: str = Field(min_length=1, max_length=128)
    notary_key_id: str = Field(min_length=1, max_length=128)
    notary_key_state: NotaryKeyLifecycleState | None = None
    signature_valid: bool
    worm_chain_valid: bool
    lifted_envelope_hash_valid: bool
    calibration_map_hash_valid: bool
    deterministic_cpu_replay_exact: bool
    legal_compliance_as_of_issuance: bool
    post_commit_revoke_notices: tuple[PostCommitRevokeNoticeDto, ...]
    elapsed_ms_int: StrictNonNegInt


class RecallRadarItemDto(DemandWireModel):
    quote_case_uuid: UUID
    external_case_ref: str = Field(min_length=1, max_length=128)
    revision_label: RevisionLabelWire
    pinned_epoch_sha256: Sha256HexWire
    revoked_at_utc: TzAwareDatetimeWire
    affected_spec_group_ids: tuple[str, ...]
    days_since_issuance: StrictNonNegInt


class RecallRadarResponseDto(DemandWireModel):
    window_days: StrictPosInt = 120
    items: tuple[RecallRadarItemDto, ...]
    weak_etag: WeakEtagWire


# =============================================================================
# 8. Demand Governance Control Room DTOs (Routes #21-#24)
# =============================================================================

class DemandFinOpsEnvelopeDto(DemandWireModel):
    tenant_id: UUID
    monthly_demand_ceiling_micro_inr: StrictPosInt
    daily_demand_soft_cap_micro_inr: StrictPosInt
    per_quote_hard_cap_micro_inr: StrictPosInt
    shadow_canary_monthly_cap_micro_inr: StrictNonNegInt
    tranche_lease_ttl_seconds: StrictPosInt
    engineer_assist_attention_value_micro_inr: StrictPosInt

    @model_validator(mode="after")
    def _validate_envelope_bounds(self) -> DemandFinOpsEnvelopeDto:
        if self.monthly_demand_ceiling_micro_inr > MAX_WALL4_MONTHLY_CEILING_MICRO_INR:
            raise ValueError("DEMAND_MONTHLY_CEILING_EXCEEDS_WALL4")
        if self.daily_demand_soft_cap_micro_inr > self.monthly_demand_ceiling_micro_inr:
            raise ValueError("DEMAND_DAILY_SOFT_CAP_OUT_OF_RANGE")
        if self.per_quote_hard_cap_micro_inr > self.daily_demand_soft_cap_micro_inr:
            raise ValueError("DEMAND_PER_QUOTE_HARD_CAP_OUT_OF_RANGE")
        if self.shadow_canary_monthly_cap_micro_inr > self.monthly_demand_ceiling_micro_inr:
            raise ValueError("DEMAND_SHADOW_CANARY_SUBCAP_OUT_OF_RANGE")
        if not (10 <= self.tranche_lease_ttl_seconds <= 120):
            raise ValueError("DEMAND_TRANCHE_TTL_OUT_OF_RANGE")
        return self


class DemandQosPolicyDto(DemandWireModel):
    p0_weight_bps: StrictBpsInt = 5500
    p1_weight_bps: StrictBpsInt = 3500
    p2_weight_bps: StrictBpsInt = 1000
    aimd_max_demand_workers: StrictNonNegInt = MAX_DEMAND_AIMD_WORKERS
    queue_depth_shed_p2_threshold: StrictPosInt = 8

    @model_validator(mode="after")
    def _validate_wfq_and_aimd(self) -> DemandQosPolicyDto:
        if (self.p0_weight_bps + self.p1_weight_bps + self.p2_weight_bps) != QOS_TOTAL_WEIGHT_BPS:
            raise ValueError("QOS_WEIGHT_SUM_MUST_EQUAL_10000_BPS")
        if (
            self.p0_weight_bps < MIN_QOS_P0_WEIGHT_BPS
            or self.p1_weight_bps < MIN_QOS_P1_WEIGHT_BPS
            or self.p2_weight_bps < MIN_QOS_P2_WEIGHT_BPS
        ):
            raise ValueError("QOS_LANE_WEIGHT_BELOW_CONSTITUTIONAL_FLOOR")
        if self.aimd_max_demand_workers > MAX_DEMAND_AIMD_WORKERS:
            raise ValueError("AIMD_MAX_DEMAND_WORKERS_OUT_OF_RANGE")
        return self


class DemandAutonomyKillSwitchStateDto(DemandWireModel):
    tenant_id: UUID
    configured_autonomy_tier: QuoteAutonomyTier
    effective_autonomy_tier: QuoteAutonomyTier
    nursery_rollout_stage: NurseryRolloutStage
    emergency_kill_switch_engaged: bool
    kill_switch_reason: str = Field(max_length=1024)
    qos_policy: DemandQosPolicyDto
    last_audit_event_id: UUID | None = None
    updated_by_oid: UUID
    updated_at_utc: TzAwareDatetimeWire

    @model_validator(mode="after")
    def _validate_effective_tier(self) -> DemandAutonomyKillSwitchStateDto:
        expected = (
            QuoteAutonomyTier.MANUAL_ONLY_T0
            if self.emergency_kill_switch_engaged
            else self.configured_autonomy_tier
        )
        if self.effective_autonomy_tier is not expected:
            raise ValueError("EFFECTIVE_AUTONOMY_TIER_KILL_SWITCH_MISMATCH")
        return self


class DemandKillSwitchAuditEventDto(DemandWireModel):
    audit_event_id: UUID
    tenant_id: UUID
    audit_seq: StrictPosInt
    action_kind: DemandKillSwitchActionKind
    previous_autonomy_tier: QuoteAutonomyTier
    new_autonomy_tier: QuoteAutonomyTier
    previous_nursery_stage: NurseryRolloutStage
    new_nursery_stage: NurseryRolloutStage
    emergency_kill_switch_engaged: bool
    qos_policy: DemandQosPolicyDto
    reason_text: str = Field(min_length=4, max_length=1024)
    actor_entra_oid: UUID
    actor_auth_mode: DemandAuthModeWire
    actor_token_uti_sha256: Sha256HexWire
    actor_auth_age_seconds: StrictNonNegInt
    notary_key_id: str = Field(min_length=1, max_length=128)
    notary_key_role_scope: Literal["WORKBENCH_GOVERNANCE"] = "WORKBENCH_GOVERNANCE"
    notary_ed25519_sig_hex: Ed25519SigHexWire
    prev_chain_sha256: Sha256HexWire
    row_chain_sha256: Sha256HexWire
    recorded_at_utc: TzAwareDatetimeWire


class DemandModelSlotBindingViewDto(DemandWireModel):
    binding_id: UUID
    tenant_id: UUID
    plane_quota_pool: str = Field(min_length=1, max_length=64)
    logical_slot_code: str = Field(min_length=1, max_length=64)
    provider_vendor: str = Field(min_length=1, max_length=64)
    azure_region: str = Field(min_length=1, max_length=64)
    azure_geography: str = Field(min_length=1, max_length=64)
    deployment_sku: str = Field(min_length=1, max_length=64)
    deployment_name: str = Field(min_length=1, max_length=128)
    model_family_lineage: str = Field(min_length=1, max_length=64)
    pinned_model_version: str = Field(min_length=1, max_length=64)
    embedding_dimensions: StrictPosInt | None = None
    zdr_abuse_opt_out_enabled: bool
    tpm_quota_limit: StrictNonNegInt
    rate_card_id: str = Field(min_length=1, max_length=128)
    is_active: bool
    created_at_utc: TzAwareDatetimeWire


class DemandControlRoomOverviewResponseDto(DemandWireModel):
    tenant_id: UUID
    finops_envelope: DemandFinOpsEnvelopeDto
    mtd_demand_settled_micro_inr: StrictNonNegInt
    daily_demand_settled_micro_inr: StrictNonNegInt
    mtd_shadow_settled_micro_inr: StrictNonNegInt
    active_tranche_leased_micro_inr: StrictNonNegInt
    active_tranche_count: StrictNonNegInt
    autonomy_state: DemandAutonomyKillSwitchStateDto
    live_model_slots: tuple[DemandModelSlotBindingViewDto, ...]
    recent_kill_switch_audit_events: tuple[DemandKillSwitchAuditEventDto, ...]
    audit_chain_valid: bool
    snapshot_etag_seed: str = Field(min_length=1, max_length=128)
    weak_etag: WeakEtagWire


class MutateKillSwitchRequestDto(DemandWireModel):
    action_kind: DemandKillSwitchActionKind
    new_autonomy_tier: QuoteAutonomyTier
    new_nursery_stage: NurseryRolloutStage
    emergency_kill_switch_engaged: bool
    reason_text: str = Field(min_length=8, max_length=1024)

    @model_validator(mode="after")
    def _validate_wall1(self) -> MutateKillSwitchRequestDto:
        validate_wall_one_technical_text(self.reason_text, "reason_text")
        return self


class MutateKillSwitchResponseDto(DemandWireModel):
    autonomy_state: DemandAutonomyKillSwitchStateDto
    audit_event: DemandKillSwitchAuditEventDto


class UpdateFinOpsEnvelopeRequestDto(DemandWireModel):
    envelope: DemandFinOpsEnvelopeDto
    reason_text: str = Field(min_length=8, max_length=1024)


class UpdateQosPolicyRequestDto(DemandWireModel):
    qos_policy: DemandQosPolicyDto
    reason_text: str = Field(min_length=8, max_length=1024)


# =============================================================================
# 9. Airlocked UAT, DEV-55 Safety Overlays & PAVA Calibration DTOs (Routes #25-#30)
# =============================================================================

class EnqueueDemandUatRunRequestDto(DemandWireModel):
    run_scope: DemandUatRunScope
    cartridge_epoch_sha256: Sha256HexWire
    calibration_map_sha256: Sha256HexWire
    overlay_bundle_sha256: Sha256HexWire


class DemandUatEvaluationRequestDto(DemandWireModel):
    request_id: UUID
    tenant_id: UUID
    run_scope: DemandUatRunScope
    cartridge_epoch_sha256: Sha256HexWire
    calibration_map_sha256: Sha256HexWire
    overlay_bundle_sha256: Sha256HexWire
    requested_by_entra_oid: UUID
    requested_auth_mode: DemandAuthModeWire
    status: DemandUatExecutionStatus
    azure_job_execution_name: str | None = None
    created_at_utc: TzAwareDatetimeWire
    worker_execution_id: str | None = None
    updated_at_utc: TzAwareDatetimeWire | None = None


class DemandUatAggregateScorecardDto(DemandWireModel):
    """Aggregate WORM scorecard carrying zero holdout case IDs or holdout text."""

    uat_run_id: UUID
    request_id: UUID
    tenant_id: UUID
    run_scope: DemandUatRunScope
    cartridge_epoch_sha256: Sha256HexWire
    calibration_map_sha256: Sha256HexWire
    overlay_bundle_sha256: Sha256HexWire
    dev55_case_count: StrictPosInt
    dev55_w_exact_bps: StrictBpsInt
    dev55_w_cone_bps: StrictBpsInt
    dev55_w_abstain_bps: StrictBpsInt
    dev55_weighted_3warrant_bps: StrictBpsInt
    holdout_case_count: StrictNonNegInt
    holdout_weighted_3warrant_bps: StrictBpsInt | None = None
    delta_gen_bps: StrictBpsInt
    i_safe_passed: bool
    i_prose_passed: bool
    ppi_prose_lcb95_bps: StrictBpsInt
    pass_k_rate_bps: StrictBpsInt
    calibration_ece_post_bps: StrictBpsInt
    multiplicative_gate_passed: bool
    blocking_reason_codes: tuple[str, ...] = Field(max_length=32)
    dev55_scorecard_detail_blob_uri: BlobUriWire | None = None
    notary_key_id: str = Field(min_length=1, max_length=128)
    notary_key_role_scope: Literal["WORKBENCH_GOVERNANCE", "CANARY_HOLDOUT_VERIFIER"]
    notary_ed25519_sig_hex: Ed25519SigHexWire
    created_at_utc: TzAwareDatetimeWire

    @model_validator(mode="after")
    def _validate_scorecard_uri(self) -> DemandUatAggregateScorecardDto:
        if (
            self.dev55_scorecard_detail_blob_uri is not None
            and self.dev55_scorecard_detail_blob_uri.startswith(_HOLDOUT_VAULT_URI_PREFIX)
        ):
            raise ValueError("HOLDOUT_VAULT_URI_FORBIDDEN_ON_DEV55_SCORECARD")
        return self


class DemandUatRunsListResponseDto(DemandWireModel):
    requests: tuple[DemandUatEvaluationRequestDto, ...]
    scorecards: tuple[DemandUatAggregateScorecardDto, ...]
    weak_etag: WeakEtagWire


class CreateDev55OverlayRequestDto(DemandWireModel):
    """Inbound DEV-55 overlay payload (proposer identity arrives ONLY via required X-Proposer-Authorization RS256 Bearer header)."""

    eval_partition: Literal["DEV_55"] = "DEV_55"
    case_id: str = Field(min_length=1, max_length=32)
    item_tag_or_slot_key: str = Field(min_length=1, max_length=128)
    exception_class: SafetyExceptionClass
    historical_offer_defect_summary: str = Field(min_length=8, max_length=1024)
    expected_safe_system_verdict: str = Field(min_length=8, max_length=1024)
    buyer_clause_evidence_sha256: Sha256HexWire
    buyer_clause_evidence_blob_uri: BlobUriWire | None = None
    adjudication_status: SafetyExceptionAdjudicationStatus = (
        SafetyExceptionAdjudicationStatus.RATIFIED_ACTIVE
    )
    supersedes_overlay_id: UUID | None = None

    @model_validator(mode="after")
    def _validate_overlay_request(self) -> CreateDev55OverlayRequestDto:
        validate_wall_one_technical_text(
            self.historical_offer_defect_summary, "historical_offer_defect_summary"
        )
        validate_wall_one_technical_text(
            self.expected_safe_system_verdict, "expected_safe_system_verdict"
        )
        if (
            self.buyer_clause_evidence_blob_uri is not None
            and self.buyer_clause_evidence_blob_uri.startswith(_HOLDOUT_VAULT_URI_PREFIX)
        ):
            raise ValueError("HOLDOUT_VAULT_URI_FORBIDDEN_ON_DEV55_OVERLAY")
        if (
            self.adjudication_status is not SafetyExceptionAdjudicationStatus.RATIFIED_ACTIVE
            and self.supersedes_overlay_id is None
        ):
            raise ValueError("NON_ACTIVE_OVERLAY_MUST_SUPERSEDE_TARGET")
        return self


class Dev55SafetyExceptionOverlayDto(DemandWireModel):
    overlay_id: UUID
    tenant_id: UUID
    eval_partition: Literal["DEV_55"] = "DEV_55"
    case_id: str = Field(min_length=1, max_length=32)
    item_tag_or_slot_key: str = Field(min_length=1, max_length=128)
    exception_class: SafetyExceptionClass
    historical_offer_defect_summary: str = Field(min_length=8, max_length=1024)
    expected_safe_system_verdict: str = Field(min_length=8, max_length=1024)
    buyer_clause_evidence_sha256: Sha256HexWire
    buyer_clause_evidence_blob_uri: BlobUriWire | None = None
    adjudication_status: SafetyExceptionAdjudicationStatus
    supersedes_overlay_id: UUID | None = None
    proposer_entra_oid: UUID
    proposer_auth_mode: DemandAuthModeWire
    proposer_token_uti_sha256: Sha256HexWire
    proposer_auth_age_seconds: StrictNonNegInt
    approver_entra_oid: UUID
    approver_auth_mode: DemandAuthModeWire
    approver_token_uti_sha256: Sha256HexWire
    approver_auth_age_seconds: StrictNonNegInt
    notary_key_id: str = Field(min_length=1, max_length=128)
    notary_key_role_scope: Literal["WORKBENCH_GOVERNANCE"] = "WORKBENCH_GOVERNANCE"
    notary_ed25519_sig_hex: Ed25519SigHexWire
    created_at_utc: TzAwareDatetimeWire

    @model_validator(mode="after")
    def _validate_two_person_signoff(self) -> Dev55SafetyExceptionOverlayDto:
        if (
            self.buyer_clause_evidence_blob_uri is not None
            and self.buyer_clause_evidence_blob_uri.startswith(_HOLDOUT_VAULT_URI_PREFIX)
        ):
            raise ValueError("HOLDOUT_VAULT_URI_FORBIDDEN_ON_DEV55_OVERLAY")
        if self.proposer_entra_oid == self.approver_entra_oid:
            raise ValueError("SAFETY_EXCEPTION_OVERLAY_REQUIRES_TWO_DISTINCT_HUMANS")
        if self.proposer_token_uti_sha256 == self.approver_token_uti_sha256:
            raise ValueError("SAFETY_EXCEPTION_OVERLAY_REQUIRES_DISTINCT_TOKEN_UTIS")
        if self.proposer_auth_age_seconds < 0 or self.approver_auth_age_seconds > 900:
            raise ValueError("SAFETY_EXCEPTION_OVERLAY_STEP_UP_AUTH_EXPIRED")
        return self


class Dev55OverlaysListResponseDto(DemandWireModel):
    overlays: tuple[Dev55SafetyExceptionOverlayDto, ...]
    overlay_bundle_sha256: Sha256HexWire
    weak_etag: WeakEtagWire


class ExactBpsCalibrationKnotDto(DemandWireModel):
    raw_min_bps: StrictBpsInt
    raw_max_bps: StrictBpsInt
    calibrated_bps: StrictBpsInt
    sample_count: StrictPosInt

    @model_validator(mode="after")
    def _validate_knot_order(self) -> ExactBpsCalibrationKnotDto:
        if self.raw_min_bps > self.raw_max_bps:
            raise ValueError("CALIBRATION_KNOT_RAW_RANGE_INVALID")
        return self


class FitCalibrationMapRequestDto(DemandWireModel):
    model_slot_name: str = Field(min_length=2, max_length=64)
    model_weight_epoch: str = Field(min_length=1, max_length=128)
    cohort_provenance_kind: CalibrationCohortProvenanceKind
    calibration_cohort_manifest_blob_uri: BlobUriWire | None = None

    @model_validator(mode="after")
    def _validate_slot_and_uri(self) -> FitCalibrationMapRequestDto:
        if not _SLOT_NAME_RE.match(self.model_slot_name):
            raise ValueError("CALIBRATION_MODEL_SLOT_NAME_INVALID")
        if (
            self.calibration_cohort_manifest_blob_uri is not None
            and self.calibration_cohort_manifest_blob_uri.startswith("blob://eval-blind-holdout-vault/")
        ):
            raise ValueError("HOLDOUT_VAULT_FORBIDDEN_FOR_CALIBRATION")
        return self


class ExactBpsIsotonicCalibrationMapDto(DemandWireModel):
    calibration_map_id: UUID
    tenant_id: UUID
    model_slot_name: str = Field(min_length=2, max_length=64)
    model_weight_epoch: str = Field(min_length=1, max_length=128)
    cohort_provenance_kind: CalibrationCohortProvenanceKind
    ring0_thresholds_bps: tuple[StrictBpsInt, StrictBpsInt, StrictBpsInt] = (
        IMMUTABLE_RING0_CONFIDENCE_THRESHOLDS_BPS
    )
    knots: tuple[ExactBpsCalibrationKnotDto, ...] = Field(min_length=1)
    sample_count: StrictPosInt
    ece_pre_bps: StrictBpsInt
    ece_post_bps: StrictBpsInt
    brier_pre_bps: StrictBpsInt
    brier_post_bps: StrictBpsInt
    calibration_gate_passed: bool
    calibration_map_sha256: Sha256HexWire
    calibration_cohort_manifest_blob_uri: BlobUriWire | None = None
    notary_key_id: str = Field(min_length=1, max_length=128)
    notary_key_role_scope: Literal["WORKBENCH_GOVERNANCE"] = "WORKBENCH_GOVERNANCE"
    notary_ed25519_sig_hex: Ed25519SigHexWire
    created_at_utc: TzAwareDatetimeWire

    @model_validator(mode="after")
    def _validate_ring0_and_monotone_knots(self) -> ExactBpsIsotonicCalibrationMapDto:
        if (
            self.calibration_cohort_manifest_blob_uri is not None
            and self.calibration_cohort_manifest_blob_uri.startswith(_HOLDOUT_VAULT_URI_PREFIX)
        ):
            raise ValueError("HOLDOUT_VAULT_FORBIDDEN_FOR_CALIBRATION")
        if self.ring0_thresholds_bps != IMMUTABLE_RING0_CONFIDENCE_THRESHOLDS_BPS:
            raise ValueError("RING0_THRESHOLDS_IMMUTABILITY_VIOLATION")
        for idx in range(len(self.knots) - 1):
            if self.knots[idx].calibrated_bps > self.knots[idx + 1].calibrated_bps:
                raise ValueError("CALIBRATION_KNOTS_NOT_MONOTONE_NON_DECREASING")
        return self


class CalibrationMapsListResponseDto(DemandWireModel):
    calibration_maps: tuple[ExactBpsIsotonicCalibrationMapDto, ...]
    weak_etag: WeakEtagWire


# =============================================================================
# 9B. Extended Demand Triage, Daemon Ingest, Forks, 2-Touch Pins & Safety Cockpit DTOs
# =============================================================================

class AssignCaseRequestDto(DemandWireModel):
    assignee_entra_oid: UUID | None = None
    expected_assignment_version: StrictNonNegInt = 0
    reason_note: Wall1SafeTextWire = ""


class CaseAssignmentReceiptDto(DemandWireModel):
    quote_case_uuid: UUID
    assignee_entra_oid: UUID | None = None
    assignment_version: StrictPosInt
    updated_by_oid: UUID
    updated_at_utc: TzAwareDatetimeWire


class SetCasePriorityRequestDto(DemandWireModel):
    priority_tier: Literal[
        "P0_SAFETY_RECALL",
        "P0_URGENT_MANUAL",
        "P1_HIGH",
        "P2_STANDARD",
        "P3_BULK_BUDGETARY",
    ]
    expected_assignment_version: StrictNonNegInt = 0
    justification_note: Wall1SafeTextWire = ""


class CasePriorityReceiptDto(DemandWireModel):
    quote_case_uuid: UUID
    priority_tier: str = Field(min_length=1, max_length=64)
    job_priority_band: StrictNonNegInt
    assignment_version: StrictPosInt
    priority_expires_at_utc: TzAwareDatetimeWire | None = None
    updated_at_utc: TzAwareDatetimeWire


class CreateCallNoteRequestDto(DemandWireModel):
    note_text: Wall1SafeTextWire = Field(min_length=1, max_length=2000)
    caller_channel: Literal["PHONE", "EMAIL", "WHATSAPP", "MEETING"] = "PHONE"


class CallNoteRecordDto(DemandWireModel):
    note_id: UUID
    quote_case_uuid: UUID
    author_entra_oid: UUID
    author_display_name: str = Field(min_length=1, max_length=128)
    caller_channel: str = Field(min_length=1, max_length=32)
    note_text: str = Field(min_length=1, max_length=2000)
    created_at_utc: TzAwareDatetimeWire


class CallNotesListResponseDto(DemandWireModel):
    quote_case_uuid: UUID
    notes: tuple[CallNoteRecordDto, ...]


class DaemonIngestCandidateFileDto(DemandWireModel):
    original_filename: str = Field(min_length=1, max_length=256)
    normalized_relative_path: str = Field(min_length=1, max_length=512)
    declared_mime_type: str = Field(min_length=1, max_length=128)
    declared_byte_size: StrictPosInt
    client_sha256: Sha256HexWire


class DaemonIngestPreflightRequestDto(DemandWireModel):
    packet_idempotency_key: str = Field(min_length=8, max_length=128)
    external_case_ref: str | None = Field(default=None, max_length=64)
    enquiry_title: Wall1SafeTextWire = ""
    customer_name_display: Wall1SafeTextWire = ""
    first_mail_received_at_utc: TzAwareDatetimeWire | None = None
    files: tuple[DaemonIngestCandidateFileDto, ...] = Field(min_length=1, max_length=200)


class DaemonIngestPreflightResponseDto(DemandWireModel):
    packet_idempotency_key: str = Field(min_length=8, max_length=128)
    quote_case_uuid: UUID
    external_case_ref: str = Field(min_length=1, max_length=64)
    revision_label: RevisionLabelWire
    skipped_sha256s: tuple[Sha256HexWire, ...] = ()
    required_upload_sha256s: tuple[Sha256HexWire, ...] = ()


class DaemonSasMintRequestDto(DemandWireModel):
    quote_case_uuid: UUID
    revision_label: RevisionLabelWire = "R0"
    original_filename: str = Field(min_length=1, max_length=256)
    normalized_relative_path: str = Field(min_length=1, max_length=512)
    declared_mime_type: str = Field(min_length=1, max_length=128)
    declared_byte_size: StrictPosInt
    client_sha256: Sha256HexWire


class DaemonSasMintResponseDto(DemandWireModel):
    upload_session_id: UUID
    staging_blob_name: str = Field(min_length=1, max_length=512)
    upload_sas_url: str = Field(min_length=1, max_length=2048)
    expires_at_utc: TzAwareDatetimeWire
    max_block_bytes: StrictPosInt


class DaemonStreamIngestResponseDto(DemandWireModel):
    quote_case_uuid: UUID
    revision_label: RevisionLabelWire
    upload_session_id: UUID
    verified_sha256: Sha256HexWire
    verified_byte_size: StrictPosInt
    accepted_at_utc: TzAwareDatetimeWire


class DaemonSasCommitRequestDto(DemandWireModel):
    quote_case_uuid: UUID
    revision_label: RevisionLabelWire = "R0"
    upload_session_id: UUID
    expected_sha256: Sha256HexWire
    packet_idempotency_key: str = Field(min_length=8, max_length=128)


class DaemonSasCommitResponseDto(DemandWireModel):
    quote_case_uuid: UUID
    revision_label: RevisionLabelWire
    upload_session_id: UUID
    verified_sha256: Sha256HexWire
    parked_pre_e0: bool
    enqueued_job_id: UUID | None = None
    committed_at_utc: TzAwareDatetimeWire


class IncomingAddendumItemDto(DemandWireModel):
    addendum_id: UUID
    quote_case_uuid: UUID
    source_filename: str = Field(min_length=1, max_length=256)
    sha256: Sha256HexWire
    status: Literal["STAGED_PENDING", "APPLIED_PRE_S8", "FORKED_POST_S8", "DISMISSED"]
    received_at_utc: TzAwareDatetimeWire


class IncomingAddendaListResponseDto(DemandWireModel):
    quote_case_uuid: UUID
    addenda: tuple[IncomingAddendumItemDto, ...]


class ResolveAddendumRequestDto(DemandWireModel):
    resolution_action: Literal["APPLY_PRE_S8", "FORK_POST_S8", "DISMISS"]
    rationale_note: Wall1SafeTextWire = ""


class ResolveAddendumReceiptDto(DemandWireModel):
    addendum_id: UUID
    quote_case_uuid: UUID
    resolution_action: str = Field(min_length=1, max_length=32)
    target_revision_label: RevisionLabelWire
    resolved_at_utc: TzAwareDatetimeWire


class ArtifactRescueRequestDto(DemandWireModel):
    rescue_action: Literal["RETRY_OCR", "REPLACE_CLEAN_COPY", "MARK_NON_BLOCKING_COVER"]
    rationale_note: Wall1SafeTextWire = ""


class ArtifactRescueReceiptDto(DemandWireModel):
    quote_case_uuid: UUID
    revision_label: RevisionLabelWire
    artifact_id: UUID
    rescue_action: str = Field(min_length=1, max_length=64)
    new_disposition: AirlockDisposition
    updated_at_utc: TzAwareDatetimeWire


class TocPageRangeRequestDto(DemandWireModel):
    selected_pages: tuple[StrictPosInt, ...] = Field(min_length=1, max_length=200)


class TocPageRangeReceiptDto(DemandWireModel):
    quote_case_uuid: UUID
    revision_label: RevisionLabelWire
    artifact_id: UUID
    selected_pages: tuple[StrictPosInt, ...]
    estimated_micro_inr: StrictNonNegInt = 0


class EngineerAvailabilityRequestDto(DemandWireModel):
    is_available: bool
    ooo_note: Wall1SafeTextWire = ""


class EngineerAvailabilityReceiptDto(DemandWireModel):
    engineer_entra_oid: UUID
    is_available: bool
    ooo_note: str = Field(max_length=256)
    updated_at_utc: TzAwareDatetimeWire


class EscalateCaseRequestDto(DemandWireModel):
    reason_text: Wall1SafeTextWire = Field(min_length=3, max_length=1000)
    target_senior_oid: UUID | None = None
    active_artifact_id: UUID | None = None
    active_page_number: StrictPosInt | None = None


class EscalateCaseReceiptDto(DemandWireModel):
    quote_case_uuid: UUID
    escalated_by_oid: UUID
    target_senior_oid: UUID | None = None
    senior_review_required: bool = True
    escalated_at_utc: TzAwareDatetimeWire


class BulkTriageRequestDto(DemandWireModel):
    case_uuids: tuple[UUID, ...] = Field(min_length=1, max_length=50)
    action: Literal["CLAIM", "REASSIGN", "PARK_P3"]
    target_assignee_oid: UUID | None = None
    reason_note: Wall1SafeTextWire = ""


class BulkTriageReceiptDto(DemandWireModel):
    action: str = Field(min_length=1, max_length=32)
    updated_case_uuids: tuple[UUID, ...]
    skipped_case_uuids: tuple[UUID, ...] = ()
    processed_at_utc: TzAwareDatetimeWire


class RevisionSummaryItemDto(DemandWireModel):
    revision_label: RevisionLabelWire
    parent_revision_label: RevisionLabelWire | None = None
    lifecycle_stage: LifecycleStage
    preemption_epoch: StrictPosInt
    turn_seq: StrictNonNegInt
    is_frozen: bool
    created_at_utc: TzAwareDatetimeWire


class CaseRevisionsListResponseDto(DemandWireModel):
    quote_case_uuid: UUID
    latest_revision_label: RevisionLabelWire
    revisions: tuple[RevisionSummaryItemDto, ...]


class ForkPreviewRequestDto(DemandWireModel):
    fork_rationale: Wall1SafeTextWire = ""
    keep_parent_epoch: bool = False
    staged_addendum_ids: tuple[UUID, ...] = ()


class ForkPreviewResponseDto(DemandWireModel):
    quote_case_uuid: UUID
    source_revision_label: RevisionLabelWire
    projected_target_revision_label: RevisionLabelWire
    trigger_regime: RevisionTriggerRegime
    safety_rebase_required: bool
    keep_parent_epoch_allowed: bool
    recalled_families: tuple[str, ...] = ()
    revoked_cert_families: tuple[str, ...] = ()
    discontinued_families: tuple[str, ...] = ()
    carried_forward_group_ids: tuple[str, ...] = ()
    invalidated_group_ids: tuple[str, ...] = ()
    senior_review_pin_stripped: bool = True
    all_safety_pins_stripped: bool = False


class ProposeAuthorityPinRequestDto(DemandWireModel):
    pin_kind: Literal[
        "SAFETY_WAIVER_PIN",
        "STATUTORY_DEVIATION_PIN",
        "SENIOR_TECHNICAL_REVIEW_PIN",
        "COMMERCIAL_HOLD_PIN",
    ]
    target_spec_group_id: str | None = Field(default=None, max_length=64)
    premise_constraint_hash: Sha256HexWire
    rationale_text: Wall1SafeTextWire = Field(min_length=5, max_length=1000)


class CountersignAuthorityPinRequestDto(DemandWireModel):
    expected_premise_constraint_hash: Sha256HexWire
    countersign_note: Wall1SafeTextWire = ""


class RejectAuthorityPinRequestDto(DemandWireModel):
    reject_reason: Wall1SafeTextWire = Field(min_length=3, max_length=1000)


class AuthorityPinRecordDto(DemandWireModel):
    pin_id: UUID
    quote_case_uuid: UUID
    revision_label: RevisionLabelWire
    pin_kind: str = Field(min_length=1, max_length=64)
    pin_status: Literal["PENDING_PEER_COUNTERSIGN", "RATIFIED_ACTIVE", "REJECTED", "INVALIDATED_DRIFT"]
    target_spec_group_id: str | None = None
    premise_constraint_hash: Sha256HexWire
    rationale_text: str = Field(max_length=1000)
    proposer_oid: UUID
    proposer_display_name: str = Field(min_length=1, max_length=128)
    countersigner_oid: UUID | None = None
    countersigner_display_name: str | None = None
    created_at_utc: TzAwareDatetimeWire
    resolved_at_utc: TzAwareDatetimeWire | None = None


class AuthorityPinsListResponseDto(DemandWireModel):
    quote_case_uuid: UUID
    revision_label: RevisionLabelWire
    pins: tuple[AuthorityPinRecordDto, ...]
    current_premise_constraint_hash: Sha256HexWire | None = None
    group_premise_hashes: tuple[tuple[str, Sha256HexWire], ...] = ()


class PoUploadAndRedactResponseDto(DemandWireModel):
    quote_case_uuid: UUID
    revision_label: RevisionLabelWire
    artifact_id: UUID
    po_reference_no: str = Field(min_length=1, max_length=128)
    sanitized_sha256: Sha256HexWire
    redacted_commercial_tokens_count: StrictNonNegInt
    airlock_disposition: AirlockDisposition
    uploaded_at_utc: TzAwareDatetimeWire


class RequestBudgetExtensionRequestDto(DemandWireModel):
    justification_note: Wall1SafeTextWire = Field(min_length=5, max_length=1000)
    requested_tier: Literal["STANDARD_TOPUP", "COMPLEX_EPC_TOPUP"] = "STANDARD_TOPUP"


class RequestBudgetExtensionReceiptDto(DemandWireModel):
    request_id: UUID
    quote_case_uuid: UUID
    status: Literal["PENDING_FINOPS_APPROVAL"]
    requested_at_utc: TzAwareDatetimeWire


class UnifiedSafetyCockpitItemDto(DemandWireModel):
    item_id: UUID
    domain_plane: Literal["DEMAND", "SUPPLY"]
    item_kind: str = Field(min_length=1, max_length=64)
    title: str = Field(min_length=1, max_length=256)
    priority_sort_key: StrictNonNegInt
    blocks_urgent_quote: bool
    proposer_oid: UUID
    proposer_display_name: str = Field(min_length=1, max_length=128)
    is_awaiting_peer_for_self: bool
    target_ref: str = Field(min_length=1, max_length=256)
    premise_state_sha256: Sha256HexWire
    created_at_utc: TzAwareDatetimeWire


class UnifiedSafetyCockpitResponseDto(DemandWireModel):
    tenant_id: UUID
    actionable_items: tuple[UnifiedSafetyCockpitItemDto, ...]
    awaiting_peer_items: tuple[UnifiedSafetyCockpitItemDto, ...]
    supply_brake_engaged: bool
    safety_revocation_seq: StrictNonNegInt
    computed_at_utc: TzAwareDatetimeWire


class DemandQueueTelemetryResponseDto(DemandWireModel):
    tenant_id: UUID
    queued_jobs_count: StrictNonNegInt
    running_jobs_count: StrictNonNegInt
    p0_share_bps: StrictBpsInt
    p0_anomaly_alert: bool
    oldest_queued_age_seconds: StrictNonNegInt
    aimd_max_demand_workers: StrictPosInt
    computed_at_utc: TzAwareDatetimeWire


class ProposeDev55OverlayRequestDto(DemandWireModel):
    case_id: str = Field(min_length=1, max_length=128)
    item_tag_or_slot_key: str = Field(min_length=1, max_length=128)
    exception_class: SafetyExceptionClass
    historical_offer_defect_summary: Wall1SafeTextWire = Field(min_length=5, max_length=1000)
    expected_safe_system_verdict: Wall1SafeTextWire = Field(min_length=5, max_length=1000)
    buyer_clause_evidence_sha256: Sha256HexWire
    buyer_clause_evidence_blob_uri: BlobUriWire | None = None
    supersedes_overlay_id: UUID | None = None


class AdjudicateDev55OverlayRequestDto(DemandWireModel):
    decision: Literal["RATIFY_ACTIVE", "REJECT"]
    adjudication_note: Wall1SafeTextWire = ""


class Dev55OverlayProposalDto(DemandWireModel):
    proposal_id: UUID
    tenant_id: UUID
    case_id: str = Field(min_length=1, max_length=128)
    item_tag_or_slot_key: str = Field(min_length=1, max_length=128)
    exception_class: SafetyExceptionClass
    status: Literal["PENDING_PEER_ADJUDICATION", "RATIFIED_ACTIVE", "REJECTED"]
    proposer_oid: UUID
    proposer_display_name: str = Field(min_length=1, max_length=128)
    adjudicator_oid: UUID | None = None
    created_at_utc: TzAwareDatetimeWire
    resolved_at_utc: TzAwareDatetimeWire | None = None


# =============================================================================
# 10. Inbound Wire Exception Types (Mapped to Deterministic HTTP Statuses)
# =============================================================================

class OccTurnConflictError(RuntimeError):
    """Typed HTTP 409 OCC / preemption / LSN-fence conflict carrying OccTurnConflictDetailDto."""

    def __init__(self, detail: OccTurnConflictDetailDto) -> None:
        self.detail: OccTurnConflictDetailDto = detail
        super().__init__(
            f"{detail.conflict_code.value}:{detail.quote_case_uuid}:{detail.revision_label}"
        )

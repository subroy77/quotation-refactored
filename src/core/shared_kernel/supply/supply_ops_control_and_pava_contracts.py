"""Ring-0 Shared Kernel Supply Ops Control Plane, Emergency Brake, Pre-Seal Recall Blast-Radius,
Pure-Integer PAVA UI, Governance Distillation Status & Disjoint SW-0..SW-6 Expansion Contracts (`Q-SS-66`).

Single-owner SW-0 Module #25 (`src/core/shared_kernel/supply/supply_ops_control_and_pava_contracts.py`).
Pure Python 3.12 stdlib leaf (`0` src.* imports, `0` Any, `0` float, `0` math, `0` reflection, `0` bare assert, `0` hb02 hits).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
import re
from typing import Final

# ---------------------------------------------------------------------------
# 1. Canonical Integer Bounds, Metrology Thresholds & Disjoint Shard Rosters
# ---------------------------------------------------------------------------

PG_BIGINT_MIN: Final[int] = -9_223_372_036_854_775_808
PG_BIGINT_MAX: Final[int] = 9_223_372_036_854_775_807
JS_MAX_SAFE_INTEGER: Final[int] = 9_007_199_254_740_991
MICRO_INR_PER_INR: Final[int] = 1_000_000
SUPPLY_MIN_FINOPS_TOPUP_MICRO_INR: Final[int] = 1_000_000_000
SUPPLY_MAX_MONTHLY_WALL4_MICRO_INR: Final[int] = 50_000_000_000
SUPPLY_AZURE_DI_OCR_MONTHLY_SUB_CAP_MICRO_INR: Final[int] = 1_500_000_000
SUPPLY_BRAKE_ENGAGE_MAX_AUTH_AGE_SECONDS: Final[int] = 3600
SUPPLY_BRAKE_RESUME_MAX_AUTH_AGE_SECONDS: Final[int] = 900
SUPPLY_BRAKE_MIN_RATIONALE_CHARS: Final[int] = 8
SUPPLY_BRAKE_MAX_RATIONALE_CHARS: Final[int] = 500
SUPPLY_RECALL_BLAST_WINDOW_DAYS: Final[int] = 120
SUPPLY_RECALL_CRITICAL_QUOTE_THRESHOLD: Final[int] = 10
SUPPLY_PAVA_RING0_IMMUTABLE_THRESHOLDS_BPS: Final[tuple[int, int, int]] = (9800, 9500, 8500)
SUPPLY_PAVA_MAX_ECE_POST_BPS: Final[int] = 200
SUPPLY_PAVA_MIN_SAMPLE_COUNT: Final[int] = 30
SUPPLY_PAVA_MAX_KNOT_COUNT: Final[int] = 256
SUPPLY_PAVA_SVG_X_MIN_PX: Final[int] = 42
SUPPLY_PAVA_SVG_X_SPAN_PX: Final[int] = 300
SUPPLY_PAVA_SVG_Y_BASE_PX: Final[int] = 158
SUPPLY_PAVA_SVG_Y_SPAN_PX: Final[int] = 140
SUPPLY_MODEL_RESIDENCY_SLOT_COUNT: Final[int] = 6
SUPPLY_OPS_WORKBENCH_ERROR_CALLER_LINES: Final[tuple[int, int, int, int]] = (235, 523, 610, 648)
SUPPLY_OPS_WORKBENCH_QUIET_FETCH_COUNT: Final[int] = 3
CANONICAL_WORKSPACE_PREFIX_CHARS: Final[int] = 64
MAX_WIN32_RELPATH_CHARS: Final[int] = 175

CANONICAL_SW0_SUPPLY_CONTRACT_MODULES_25: Final[tuple[str, ...]] = (
    "supply_advisory_contracts",
    "supply_assembly_kernel_contracts",
    "supply_auth_stepup_wire_contracts",
    "supply_behavioral_double_contracts",
    "supply_connector_and_repo_hygiene_contracts",
    "supply_cover_noise_contracts",
    "supply_distillation_contracts",
    "supply_genome_contracts",
    "supply_glassbox_ux_contracts",
    "supply_guild_contracts",
    "supply_join_contracts",
    "supply_lexicon_contracts",
    "supply_linker_diagnostic_contracts",
    "supply_migration_commutativity_contracts",
    "supply_ops_control_and_pava_contracts",
    "supply_overlay_and_studio_contracts",
    "supply_port_detox_contracts",
    "supply_seam_plan_critique_contracts",
    "supply_spa_purity_and_occ_contracts",
    "supply_sql_closure_contracts",
    "supply_swappable_port_and_naming_contracts",
    "supply_triage_contracts",
    "supply_variability_contracts",
    "supply_vertical_pack_contracts",
    "supply_wire_openapi_contracts",
)

CANONICAL_SW0_DRIVING_PORT_OVERLAY_4: Final[tuple[str, ...]] = (
    "CatalogCompilerExplorerDrivingPort",
    "CatalogIngestionAndOpticalDrivingPort",
    "CohortAndDiscoveryDrivingPort",
    "ProposalTemplateStudioDrivingPort",
)

CANONICAL_SW0_GZIP_BYPASS_ADDITIONS: Final[tuple[str, ...]] = (
    "/api/v1/branding/",
    "/api/v1/supply/templates/starter/",
    "/api/v1/supply/templates/upload",
    "/download/",
)

CANONICAL_SW5_PURE_GUARD_MODULE: Final[str] = "web/src/types/supplyPureGuards.ts"

CANONICAL_SW5_NEW_BW03_PANELS_9: Final[tuple[str, ...]] = (
    "web/src/screens/Screen5SupplyStudio/panels/CatalogReTriageControlsPanel.tsx",
    "web/src/screens/Screen5SupplyStudio/panels/CompilerDiagnosticsInboxPanel.tsx",
    "web/src/screens/Screen5SupplyStudio/panels/CrossSliceJoinLifecyclePanel.tsx",
    "web/src/screens/Screen5SupplyStudio/panels/PreSealRecallBlastRadiusBanner.tsx",
    "web/src/screens/Screen5SupplyStudio/panels/SupplyAdvisoryCopilotDrawer.tsx",
    "web/src/screens/Screen5SupplyStudio/panels/SupplyCausalProofDagPanel.tsx",
    "web/src/screens/Screen5SupplyStudio/panels/SupplyOccRebaseBanner.tsx",
    "web/src/screens/Screen5SupplyStudio/panels/SupplyOperationsControlPanel.tsx",
    "web/src/screens/Screen5SupplyStudio/panels/SupplyPavaCalibrationCard.tsx",
)

CANONICAL_SW5_DEMAND_READONLY_FILES_23: Final[tuple[str, ...]] = (
    "web/src/api/demandGovernanceApi.ts",
    "web/src/api/demandRfqApi.ts",
    "web/src/screens/demand/DemandControlRoomSection.tsx",
    "web/src/screens/demand/DemandProgressPoller.tsx",
    "web/src/screens/demand/DemandUatCrucibleSection.tsx",
    "web/src/screens/demand/EnquiryInboxWorkspace.tsx",
    "web/src/screens/demand/ProposalReleaseGateWorkspace.tsx",
    "web/src/screens/demand/QuotationCopilotWorkspace.tsx",
    "web/src/screens/demand/demandFolderPreflight.ts",
    "web/src/screens/demand/panels/ActionQueueAndBlindSpotPanel.tsx",
    "web/src/screens/demand/panels/DemandAutonomyKillSwitchPanel.tsx",
    "web/src/screens/demand/panels/DemandFinOpsBurnPanel.tsx",
    "web/src/screens/demand/panels/DemandQosAndModelSlotsPanel.tsx",
    "web/src/screens/demand/panels/DemandRecallRadarPanel.tsx",
    "web/src/screens/demand/panels/PavaCalibrationPanel.tsx",
    "web/src/screens/demand/panels/ReasoningGraphExplorerPanel.tsx",
    "web/src/screens/demand/panels/RfiAndExportReleasePanel.tsx",
    "web/src/screens/demand/panels/SafetyExceptionAdjudicationDrawer.tsx",
    "web/src/screens/demand/panels/SpecGroupConfigAndOverrideDrawer.tsx",
    "web/src/screens/demand/panels/TurnNarrativeAndSteeringPanel.tsx",
    "web/src/screens/demand/panels/UatScorecardPanel.tsx",
    "web/src/types/demandGlassbox.ts",
    "web/src/types/generatedDemandApi.ts",
)

CANONICAL_SW6_WIRE_SPA_UNIT_SUITES_5: Final[tuple[str, ...]] = (
    "tests/unit/supply_redo/test_supply_auth_stepup_wire_contracts.py",
    "tests/unit/supply_redo/test_supply_glassbox_ux_contracts.py",
    "tests/unit/supply_redo/test_supply_ops_control_and_pava_contracts.py",
    "tests/unit/supply_redo/test_supply_spa_purity_and_occ_contracts.py",
    "tests/unit/supply_redo/test_supply_wire_openapi_contracts.py",
)

CANONICAL_SW6_ALIGNED_FITNESS_SUITES_8: Final[tuple[str, ...]] = (
    "tests/fitness/test_bug01_029_partition_and_mode5c_gates.py",
    "tests/fitness/test_bug04_sec01_dual_key_stepup_rbac_gates.py",
    "tests/fitness/test_ca06_triage_and_slices.py",
    "tests/fitness/test_ca11_humility_preferences_linker_epoch_e0.py",
    "tests/fitness/test_cb15_19_m4_guild_gates.py",
    "tests/fitness/test_cc20_23_m5_studio_lifecycle_gates.py",
    "tests/fitness/test_fs_sweep_gates.py",
    "tests/fitness/test_phase3b_pg16_azurite_and_adapter_parity.py",
)

# Exact 4 pair-keyed authorized cross-wave WRITABLE handoffs (artifacts/supply-openapi.json is
# strictly single-writer SW-4 -> SW-5 read-only and MUST NOT appear in multi-writer handoffs).
CANONICAL_CROSS_WAVE_WRITABLE_HANDOFF_PAIRS: Final[tuple[tuple[str, str, str], ...]] = (
    ("SW-0", "SW-3", "src/adapters/driving/connectors/external_discovery_connectors.py"),
    ("SW-0", "SW-6", ".adlc/manifest.json"),
    ("SW-0", "SW-6", "architecture_manifest.json"),
    ("SW-0", "SW-6", "tests/fitness/test_phase3b_pg16_azurite_and_adapter_parity.py"),
)

CANONICAL_STRICT_READONLY_FENCE_PATHS: Final[tuple[str, ...]] = tuple(
    sorted(
        {
            "src/adapters/driven/blob_vault/azure_blob_vault_adapter.py",
            "src/adapters/driven/db/__init__.py",
            "src/adapters/driven/db/migrate.py",
            "tests/fakes/demand_control_room_fake.py",
            "tests/fitness/architecture_sensor_engine.py",
            "tests/fitness/test_ca05_seccomp_pdfium_ocr_and_bbox_gates.py",
            "web/index.html",
            *CANONICAL_SW5_DEMAND_READONLY_FILES_23,
        }
    )
)

# ---------------------------------------------------------------------------
# 2. Internal Compiled Regexes (Zero Exported Regex Objects)
# ---------------------------------------------------------------------------

_CONTROL_CHAR_RE: Final[re.Pattern[str]] = re.compile(r"[\x00-\x1f\x7f\u00a0\u2028\u2029]")
_INR_DECIMAL_RE: Final[re.Pattern[str]] = re.compile(r"\A[0-9]+(?:\.[0-9]{1,6})?\Z", re.ASCII)
_UUID_RE: Final[re.Pattern[str]] = re.compile(
    r"\A[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\Z",
    re.ASCII,
)
_HEX_64_RE: Final[re.Pattern[str]] = re.compile(r"\A[0-9a-f]{64}\Z", re.ASCII)
_FAMILY_CODE_RE: Final[re.Pattern[str]] = re.compile(r"\A[A-Z0-9][A-Z0-9_-]{0,63}\Z", re.ASCII)
_PYTHON_IDENT_RE: Final[re.Pattern[str]] = re.compile(r"\A[a-zA-Z_][a-zA-Z0-9_]{0,127}\Z", re.ASCII)
_SLOT_NAME_RE: Final[re.Pattern[str]] = re.compile(r"\ASLOT_[1-6]_[A-Z0-9_]{2,56}\Z", re.ASCII)
_ISO_UTC_RE: Final[re.Pattern[str]] = re.compile(
    r"\A[0-9]{4}-(?:0[1-9]|1[0-2])-(?:0[1-9]|[12][0-9]|3[01])"
    r"T(?:[01][0-9]|2[0-3]):[0-5][0-9]:[0-5][0-9]"
    r"(?:\.[0-9]{1,6})?(?:Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])\Z",
    re.ASCII,
)
_POSIX_RELPATH_RE: Final[re.Pattern[str]] = re.compile(
    r"\A(?:\.(?:adlc|github)/)?[a-zA-Z0-9][a-zA-Z0-9_./-]{0,174}\Z",
    re.ASCII,
)
_WEB_JS_TEST_RE: Final[re.Pattern[str]] = re.compile(r"\Aweb/.*\.test\.tsx?\Z", re.ASCII)
_SEALED_MIGRATION_RE: Final[re.Pattern[str]] = re.compile(
    r"\Amigrations/(?:0[0-5][0-9]|060)_.*\.sql\Z",
    re.ASCII,
)
_WALL1_CURRENCY_RE: Final[re.Pattern[str]] = re.compile(
    r"(?i)(?:"
    r"\b(?:INR|USD|EUR|GBP|AED|unit_price|total_price|extended_amount|currency)\b"
    r"|\bRs\.\s*[0-9]"
    r"|\bRs\s+(?!(?:485|232|422)(?!(?:\.\d|,\d{3}|/-))\b)[0-9]"
    r"|\$\s*[0-9]"
    r"|[₹€£]"
    r")"
)


# ---------------------------------------------------------------------------
# 3. Closed Enums & Typed Exceptions (Pure Ubiquitous Namespace — 0 hb02 Hits)
# ---------------------------------------------------------------------------


class SupplyOpsControlErrorCode(StrEnum):
    INVALID_TYPE = "INVALID_TYPE"
    INT_OUT_OF_BOUNDS = "INT_OUT_OF_BOUNDS"
    DECIMAL_STRING_MALFORMED = "DECIMAL_STRING_MALFORMED"
    DECIMAL_SCALE_EXCEEDED = "DECIMAL_SCALE_EXCEEDED"
    BRAKE_STEP_UP_EXPIRED = "BRAKE_STEP_UP_EXPIRED"
    BRAKE_RATIONALE_INVALID = "BRAKE_RATIONALE_INVALID"
    WALL1_CURRENCY_DETECTED = "WALL1_CURRENCY_DETECTED"
    DISTILLATION_AUTO_MUTATION_FORBIDDEN = "DISTILLATION_AUTO_MUTATION_FORBIDDEN"
    DISTILLATION_NDA_TAINT_BLOCKED = "DISTILLATION_NDA_TAINT_BLOCKED"
    RECALL_ACK_REQUIRED = "RECALL_ACK_REQUIRED"
    PAVA_RING0_THRESHOLD_MUTATION = "PAVA_RING0_THRESHOLD_MUTATION"
    PAVA_KNOTS_NON_MONOTONE = "PAVA_KNOTS_NON_MONOTONE"
    PAVA_ECE_GATE_FAILED = "PAVA_ECE_GATE_FAILED"
    WORKBENCH_BRAND_OR_BANNER_DEFECT = "WORKBENCH_BRAND_OR_BANNER_DEFECT"
    SHARD_OVERLAP_DETECTED = "SHARD_OVERLAP_DETECTED"
    SHARD_READONLY_BREACH = "SHARD_READONLY_BREACH"
    SHARD_BARREL_INCOMPLETE = "SHARD_BARREL_INCOMPLETE"
    SHARD_PATH_TOO_LONG = "SHARD_PATH_TOO_LONG"


class SupplyOpsControlContractError(ValueError):
    """Base fail-closed typed exception for Supply Ops Control, Recall, PAVA & shard lease contracts."""

    def __init__(self, error_code: SupplyOpsControlErrorCode, detail: str) -> None:
        if not isinstance(error_code, SupplyOpsControlErrorCode):
            raise TypeError("error_code must be SupplyOpsControlErrorCode")
        self.error_code = error_code
        self.detail = detail
        super().__init__(f"{error_code.value}: {detail}")


class SupplyBrakeStepUpViolationError(SupplyOpsControlContractError):
    """Raised on asymmetric emergency brake step-up expiration or Wall-1 rationale violation."""


class SupplyPavaUiThresholdViolationError(SupplyOpsControlContractError):
    """Raised on Ring-0 threshold tampering, non-monotone PAVA knots, or ECE/Brier gate failure."""


class SupplyOpsShardDisjointnessError(SupplyOpsControlContractError):
    """Raised on Wave-2 overlap, cross-wave non-handoff overlap, RO fence breach, or barrel drift."""


class SupplyBrakeActionKind(StrEnum):
    ENGAGE_EMERGENCY_BRAKE = "ENGAGE_EMERGENCY_BRAKE"
    RESUME_SUPPLY_COMPILATION = "RESUME_SUPPLY_COMPILATION"


class SupplyBrakeStatusKind(StrEnum):
    DISENGAGED_COMPILING = "DISENGAGED_COMPILING"
    ENGAGED_COMPILATION_HALTED = "ENGAGED_COMPILATION_HALTED"


class SupplyDistillationOptInStatus(StrEnum):
    OPTED_OUT_DEFAULT_DENY = "OPTED_OUT_DEFAULT_DENY"
    OPTED_IN_EXPLICIT_CONSENT = "OPTED_IN_EXPLICIT_CONSENT"
    BLOCKED_NDA_PARTNER = "BLOCKED_NDA_PARTNER"


class SupplyRecallBlastSeverityKind(StrEnum):
    CLEAR_ZERO_IMPACT = "CLEAR_ZERO_IMPACT"
    WARNING_OPEN_QUOTES_IMPACTED = "WARNING_OPEN_QUOTES_IMPACTED"
    CRITICAL_SAFETY_RECALL_BLAST = "CRITICAL_SAFETY_RECALL_BLAST"


class SupplyPavaUiCalibrationStage(StrEnum):
    CORPUS_TRIAGE_STAGE = "STAGE_W5_CORPUS_TRIAGE"
    LIVE_GUILD_EXTRACTION = "LIVE_GUILD_EXTRACTION"
    RETRIAGE_CANDIDATE_REVIEW = "RETRIAGE_CANDIDATE_REVIEW"


class SupplyOpsHttpFailureKind(StrEnum):
    NONE = "NONE"
    STEP_UP_REAUTH_401 = "STEP_UP_REAUTH_401"
    REVOCATION_FAIL_CLOSED_503 = "REVOCATION_FAIL_CLOSED_503"
    GENERIC_ACTION_ERROR = "GENERIC_ACTION_ERROR"


class SupplyOpsShardId(StrEnum):
    SW_0 = "SW-0"
    SW_1 = "SW-1"
    SW_2 = "SW-2"
    SW_3 = "SW-3"
    SW_4 = "SW-4"
    SW_5 = "SW-5"
    SW_6 = "SW-6"


# ---------------------------------------------------------------------------
# 4. Internal Strict Validation Primitives (0 Any, 0 float, 0 reflection)
# ---------------------------------------------------------------------------


def _require_strict_int(
    value: object,
    field_name: str,
    *,
    min_value: int = PG_BIGINT_MIN,
    max_value: int = PG_BIGINT_MAX,
) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise SupplyOpsControlContractError(
            SupplyOpsControlErrorCode.INVALID_TYPE,
            f"{field_name} must be strict non-bool int",
        )
    if value < min_value or value > max_value:
        raise SupplyOpsControlContractError(
            SupplyOpsControlErrorCode.INT_OUT_OF_BOUNDS,
            f"{field_name}={value} outside [{min_value}, {max_value}]",
        )
    return value


def _require_strict_bool(value: object, field_name: str) -> bool:
    if not isinstance(value, bool):
        raise SupplyOpsControlContractError(
            SupplyOpsControlErrorCode.INVALID_TYPE,
            f"{field_name} must be strict bool",
        )
    return value


def _require_clean_text(
    value: object,
    field_name: str,
    *,
    min_len: int = 1,
    max_len: int = 256,
    enforce_wall1: bool = False,
) -> str:
    if not isinstance(value, str):
        raise SupplyOpsControlContractError(
            SupplyOpsControlErrorCode.INVALID_TYPE,
            f"{field_name} must be str",
        )
    if _CONTROL_CHAR_RE.search(value) is not None:
        raise SupplyOpsControlContractError(
            SupplyOpsControlErrorCode.INVALID_TYPE,
            f"{field_name} contains forbidden control or separator character",
        )
    if value != value.strip():
        raise SupplyOpsControlContractError(
            SupplyOpsControlErrorCode.BRAKE_RATIONALE_INVALID,
            f"{field_name} must not have leading or trailing whitespace",
        )
    if len(value) < min_len or len(value) > max_len:
        raise SupplyOpsControlContractError(
            SupplyOpsControlErrorCode.BRAKE_RATIONALE_INVALID,
            f"{field_name} length must be within [{min_len}, {max_len}]",
        )
    if enforce_wall1 and _WALL1_CURRENCY_RE.search(value) is not None:
        raise SupplyBrakeStepUpViolationError(
            SupplyOpsControlErrorCode.WALL1_CURRENCY_DETECTED,
            f"{field_name} violates Wall-1 currency/commercial firewall",
        )
    return value


def _require_iso_utc_timestamp(value: object, field_name: str) -> str:
    text = _require_clean_text(value, field_name, min_len=20, max_len=40)
    if _ISO_UTC_RE.fullmatch(text) is None:
        raise SupplyOpsControlContractError(
            SupplyOpsControlErrorCode.INVALID_TYPE,
            f"{field_name} must be RFC-3339 / ISO-8601 UTC timestamp",
        )
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError as exc:
        raise SupplyOpsControlContractError(
            SupplyOpsControlErrorCode.INVALID_TYPE,
            f"{field_name} is not a valid calendar date-time: {exc}",
        ) from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise SupplyOpsControlContractError(
            SupplyOpsControlErrorCode.INVALID_TYPE,
            f"{field_name} must be timezone-aware",
        )
    return text


def _require_uuid_str(value: object, field_name: str) -> str:
    text = _require_clean_text(value, field_name, min_len=36, max_len=36)
    if _UUID_RE.fullmatch(text) is None:
        raise SupplyOpsControlContractError(
            SupplyOpsControlErrorCode.INVALID_TYPE,
            f"{field_name} must be canonical lowercase UUID",
        )
    return text


def _require_sha256_hex(value: object, field_name: str) -> str:
    text = _require_clean_text(value, field_name, min_len=64, max_len=64)
    if _HEX_64_RE.fullmatch(text) is None:
        raise SupplyOpsControlContractError(
            SupplyOpsControlErrorCode.INVALID_TYPE,
            f"{field_name} must be 64-char lowercase hex SHA-256",
        )
    return text


def _require_posix_relpath(value: object, field_name: str) -> str:
    text = _require_clean_text(value, field_name, min_len=1, max_len=MAX_WIN32_RELPATH_CHARS)
    if (
        "\\" in text
        or "//" in text
        or text.startswith("/")
        or text.endswith("/")
        or _POSIX_RELPATH_RE.fullmatch(text) is None
    ):
        raise SupplyOpsShardDisjointnessError(
            SupplyOpsControlErrorCode.INVALID_TYPE,
            f"{field_name} is not a canonical POSIX relative path: {text!r}",
        )
    segments = text.split("/")
    if any(seg in ("", ".", "..") for seg in segments):
        raise SupplyOpsShardDisjointnessError(
            SupplyOpsControlErrorCode.INVALID_TYPE,
            f"{field_name} contains path traversal segment: {text!r}",
        )
    if CANONICAL_WORKSPACE_PREFIX_CHARS + len(text) >= 240:
        raise SupplyOpsShardDisjointnessError(
            SupplyOpsControlErrorCode.SHARD_PATH_TOO_LONG,
            f"{field_name} exceeds Win32 240-char path ceiling",
        )
    return text


def _require_sorted_unique_str_tuple(
    values: object,
    field_name: str,
    *,
    validator_kind: str = "clean",
    require_sorted: bool = True,
) -> tuple[str, ...]:
    if not isinstance(values, tuple):
        raise SupplyOpsControlContractError(
            SupplyOpsControlErrorCode.INVALID_TYPE,
            f"{field_name} must be tuple[str, ...]",
        )
    seen: set[str] = set()
    prev: str | None = None
    for item in values:
        if validator_kind == "path":
            validated = _require_posix_relpath(item, field_name)
        elif validator_kind == "family":
            validated = _require_clean_text(item, field_name, min_len=1, max_len=64)
            if _FAMILY_CODE_RE.fullmatch(validated) is None:
                raise SupplyOpsControlContractError(
                    SupplyOpsControlErrorCode.INVALID_TYPE,
                    f"{field_name} contains invalid family_code: {validated!r}",
                )
        elif validator_kind == "ident":
            validated = _require_clean_text(item, field_name, min_len=1, max_len=128)
            if _PYTHON_IDENT_RE.fullmatch(validated) is None:
                raise SupplyOpsShardDisjointnessError(
                    SupplyOpsControlErrorCode.INVALID_TYPE,
                    f"{field_name} contains invalid identifier: {validated!r}",
                )
        elif validator_kind == "shard":
            validated = _require_clean_text(item, field_name, min_len=4, max_len=4)
            if validated not in {member.value for member in SupplyOpsShardId}:
                raise SupplyOpsShardDisjointnessError(
                    SupplyOpsControlErrorCode.INVALID_TYPE,
                    f"{field_name} contains unknown shard_id: {validated!r}",
                )
        elif validator_kind == "chip":
            validated = _require_clean_text(item, field_name, min_len=1, max_len=64, enforce_wall1=True)
        else:
            validated = _require_clean_text(item, field_name, min_len=1, max_len=128, enforce_wall1=True)
        if require_sorted:
            if prev is not None and validated <= prev:
                raise SupplyOpsControlContractError(
                    SupplyOpsControlErrorCode.INVALID_TYPE,
                    f"{field_name} must be strictly ascending unique ASCII tuple",
                )
            prev = validated
        else:
            if validated in seen:
                raise SupplyOpsControlContractError(
                    SupplyOpsControlErrorCode.INVALID_TYPE,
                    f"{field_name} contains duplicate entry: {validated!r}",
                )
            seen.add(validated)
    return values


# ---------------------------------------------------------------------------
# 5. Frozen Layer-0 Value Records (`9` Dataclasses, `0` Mutable Fields)
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class SupplyBrakeMutationSpec:
    """Asymmetric Emergency Supply Compilation Brake mutation contract (UPG-05 Axis 5)."""

    action_kind: SupplyBrakeActionKind
    actor_auth_age_seconds: int
    audit_rationale: str
    prior_brake_status: SupplyBrakeStatusKind
    resulting_brake_status: SupplyBrakeStatusKind
    required_step_up_max_age_seconds: int
    step_up_satisfied: bool
    evaluated_at_utc: str

    def __post_init__(self) -> None:
        if not isinstance(self.action_kind, SupplyBrakeActionKind):
            raise SupplyBrakeStepUpViolationError(
                SupplyOpsControlErrorCode.INVALID_TYPE,
                "action_kind must be SupplyBrakeActionKind",
            )
        if not isinstance(self.prior_brake_status, SupplyBrakeStatusKind):
            raise SupplyBrakeStepUpViolationError(
                SupplyOpsControlErrorCode.INVALID_TYPE,
                "prior_brake_status must be SupplyBrakeStatusKind",
            )
        if not isinstance(self.resulting_brake_status, SupplyBrakeStatusKind):
            raise SupplyBrakeStepUpViolationError(
                SupplyOpsControlErrorCode.INVALID_TYPE,
                "resulting_brake_status must be SupplyBrakeStatusKind",
            )
        _require_strict_int(self.actor_auth_age_seconds, "actor_auth_age_seconds", min_value=0, max_value=86400)
        _require_clean_text(
            self.audit_rationale,
            "audit_rationale",
            min_len=SUPPLY_BRAKE_MIN_RATIONALE_CHARS,
            max_len=SUPPLY_BRAKE_MAX_RATIONALE_CHARS,
            enforce_wall1=True,
        )
        expected_max = (
            86400
            if self.action_kind is SupplyBrakeActionKind.ENGAGE_EMERGENCY_BRAKE
            else SUPPLY_BRAKE_RESUME_MAX_AUTH_AGE_SECONDS
        )
        req_age = _require_strict_int(
            self.required_step_up_max_age_seconds,
            "required_step_up_max_age_seconds",
            min_value=900,
            max_value=86400,
        )
        if req_age != expected_max:
            raise SupplyBrakeStepUpViolationError(
                SupplyOpsControlErrorCode.BRAKE_STEP_UP_EXPIRED,
                f"required_step_up_max_age_seconds must be {expected_max} for {self.action_kind.value}",
            )
        satisfied = _require_strict_bool(self.step_up_satisfied, "step_up_satisfied")
        expected_satisfied = self.actor_auth_age_seconds <= expected_max
        if satisfied != expected_satisfied:
            raise SupplyBrakeStepUpViolationError(
                SupplyOpsControlErrorCode.BRAKE_STEP_UP_EXPIRED,
                "step_up_satisfied biconditional mismatch against actor_auth_age_seconds",
            )
        expected_result = (
            self.prior_brake_status
            if not satisfied
            else (
                SupplyBrakeStatusKind.ENGAGED_COMPILATION_HALTED
                if self.action_kind is SupplyBrakeActionKind.ENGAGE_EMERGENCY_BRAKE
                else SupplyBrakeStatusKind.DISENGAGED_COMPILING
            )
        )
        if self.resulting_brake_status is not expected_result:
            raise SupplyBrakeStepUpViolationError(
                SupplyOpsControlErrorCode.BRAKE_STEP_UP_EXPIRED,
                f"resulting_brake_status must be {expected_result.value}",
            )
        _require_iso_utc_timestamp(self.evaluated_at_utc, "evaluated_at_utc")


@dataclass(frozen=True, slots=True)
class SupplyOpsFinOpsOcrBurnState:
    """Supply Ops 25% Batch, Azure DI OCR micro-INR sub-cap & read-only distillation consent snapshot."""

    supply_batch_mtd_micro_inr: int
    supply_batch_cap_micro_inr: int
    azure_di_ocr_mtd_micro_inr: int
    azure_di_ocr_sub_cap_micro_inr: int
    slot_residency_count: int
    active_vertical_pack_binding_count: int
    distillation_opt_in_status: SupplyDistillationOptInStatus
    distillation_candidate_pack_jcs_sha256: str | None
    distillation_runtime_auto_mutation_allowed: bool = False

    def __post_init__(self) -> None:
        _require_strict_int(
            self.supply_batch_mtd_micro_inr,
            "supply_batch_mtd_micro_inr",
            min_value=0,
            max_value=JS_MAX_SAFE_INTEGER,
        )
        _require_strict_int(
            self.supply_batch_cap_micro_inr,
            "supply_batch_cap_micro_inr",
            min_value=1,
            max_value=SUPPLY_MAX_MONTHLY_WALL4_MICRO_INR,
        )
        _require_strict_int(
            self.azure_di_ocr_mtd_micro_inr,
            "azure_di_ocr_mtd_micro_inr",
            min_value=0,
            max_value=JS_MAX_SAFE_INTEGER,
        )
        _require_strict_int(
            self.azure_di_ocr_sub_cap_micro_inr,
            "azure_di_ocr_sub_cap_micro_inr",
            min_value=1,
            max_value=SUPPLY_AZURE_DI_OCR_MONTHLY_SUB_CAP_MICRO_INR,
        )
        slots = _require_strict_int(self.slot_residency_count, "slot_residency_count", min_value=1, max_value=16)
        if slots != SUPPLY_MODEL_RESIDENCY_SLOT_COUNT:
            raise SupplyOpsControlContractError(
                SupplyOpsControlErrorCode.INT_OUT_OF_BOUNDS,
                f"slot_residency_count must equal {SUPPLY_MODEL_RESIDENCY_SLOT_COUNT} (SLOT_1..SLOT_6)",
            )
        _require_strict_int(
            self.active_vertical_pack_binding_count,
            "active_vertical_pack_binding_count",
            min_value=0,
            max_value=64,
        )
        if not isinstance(self.distillation_opt_in_status, SupplyDistillationOptInStatus):
            raise SupplyOpsControlContractError(
                SupplyOpsControlErrorCode.INVALID_TYPE,
                "distillation_opt_in_status must be SupplyDistillationOptInStatus",
            )
        if self.distillation_candidate_pack_jcs_sha256 is not None:
            _require_sha256_hex(
                self.distillation_candidate_pack_jcs_sha256,
                "distillation_candidate_pack_jcs_sha256",
            )
        auto_mut = _require_strict_bool(
            self.distillation_runtime_auto_mutation_allowed,
            "distillation_runtime_auto_mutation_allowed",
        )
        if auto_mut is not False:
            raise SupplyOpsControlContractError(
                SupplyOpsControlErrorCode.DISTILLATION_AUTO_MUTATION_FORBIDDEN,
                "Upward distillation runtime auto-mutation is permanently forbidden (0 auto-mutation)",
            )


@dataclass(frozen=True, slots=True)
class SupplyOpsWorkbenchRemediationAuditDto:
    """Audit verdict proving complete SLM-94 closure in WorkbenchScreens.tsx."""

    error_banner_hoisted_above_return_l990: bool
    ops_error_caller_lines: tuple[int, ...]
    quiet_console_overview_fetches_surfaced_count: int
    tenant_brand_hardcodes_remaining_count: int
    float_money_multiply_sites_remaining_count: int
    step_up_cta_and_503_banner_wired: bool
    supply_ops_panel_mounted_above_demand_control_room: bool
    demand_control_room_readonly_preserved: bool
    last_http_failure_kind: SupplyOpsHttpFailureKind
    all_remediations_passed: bool

    def __post_init__(self) -> None:
        b_hoisted = _require_strict_bool(
            self.error_banner_hoisted_above_return_l990,
            "error_banner_hoisted_above_return_l990",
        )
        if not isinstance(self.ops_error_caller_lines, tuple):
            raise SupplyOpsControlContractError(
                SupplyOpsControlErrorCode.INVALID_TYPE,
                "ops_error_caller_lines must be tuple[int, ...]",
            )
        prev_ln = 0
        for ln in self.ops_error_caller_lines:
            val = _require_strict_int(ln, "ops_error_caller_lines[]", min_value=1, max_value=100000)
            if val <= prev_ln:
                raise SupplyOpsControlContractError(
                    SupplyOpsControlErrorCode.INVALID_TYPE,
                    "ops_error_caller_lines must be strictly ascending",
                )
            prev_ln = val
        surfaced = _require_strict_int(
            self.quiet_console_overview_fetches_surfaced_count,
            "quiet_console_overview_fetches_surfaced_count",
            min_value=0,
            max_value=SUPPLY_OPS_WORKBENCH_QUIET_FETCH_COUNT,
        )
        brands = _require_strict_int(
            self.tenant_brand_hardcodes_remaining_count,
            "tenant_brand_hardcodes_remaining_count",
            min_value=0,
            max_value=100,
        )
        floats = _require_strict_int(
            self.float_money_multiply_sites_remaining_count,
            "float_money_multiply_sites_remaining_count",
            min_value=0,
            max_value=100,
        )
        b_stepup = _require_strict_bool(self.step_up_cta_and_503_banner_wired, "step_up_cta_and_503_banner_wired")
        b_mounted = _require_strict_bool(
            self.supply_ops_panel_mounted_above_demand_control_room,
            "supply_ops_panel_mounted_above_demand_control_room",
        )
        b_demand_ro = _require_strict_bool(
            self.demand_control_room_readonly_preserved,
            "demand_control_room_readonly_preserved",
        )
        if not isinstance(self.last_http_failure_kind, SupplyOpsHttpFailureKind):
            raise SupplyOpsControlContractError(
                SupplyOpsControlErrorCode.INVALID_TYPE,
                "last_http_failure_kind must be SupplyOpsHttpFailureKind",
            )
        passed = _require_strict_bool(self.all_remediations_passed, "all_remediations_passed")
        expected_passed = (
            b_hoisted
            and self.ops_error_caller_lines == SUPPLY_OPS_WORKBENCH_ERROR_CALLER_LINES
            and surfaced == SUPPLY_OPS_WORKBENCH_QUIET_FETCH_COUNT
            and brands == 0
            and floats == 0
            and b_stepup
            and b_mounted
            and b_demand_ro
        )
        if passed != expected_passed:
            raise SupplyOpsControlContractError(
                SupplyOpsControlErrorCode.WORKBENCH_BRAND_OR_BANNER_DEFECT,
                "all_remediations_passed biconditional mismatch",
            )


@dataclass(frozen=True, slots=True)
class SupplyRecallBlastRadiusItemDto:
    """Single 120-day open Demand quote impacted by a candidate Supply build or safety change."""

    quote_case_uuid: str
    revision_label: str
    external_case_ref: str
    days_since_issuance: int
    impacted_family_codes: tuple[str, ...]
    customer_impact_tag: str

    def __post_init__(self) -> None:
        _require_uuid_str(self.quote_case_uuid, "quote_case_uuid")
        _require_clean_text(self.revision_label, "revision_label", min_len=1, max_len=24, enforce_wall1=True)
        _require_clean_text(self.external_case_ref, "external_case_ref", min_len=1, max_len=96, enforce_wall1=True)
        _require_strict_int(
            self.days_since_issuance,
            "days_since_issuance",
            min_value=0,
            max_value=SUPPLY_RECALL_BLAST_WINDOW_DAYS,
        )
        fams = _require_sorted_unique_str_tuple(
            self.impacted_family_codes,
            "impacted_family_codes",
            validator_kind="family",
        )
        if not fams:
            raise SupplyOpsControlContractError(
                SupplyOpsControlErrorCode.INVALID_TYPE,
                "impacted_family_codes must be non-empty",
            )
        _require_clean_text(self.customer_impact_tag, "customer_impact_tag", min_len=1, max_len=64, enforce_wall1=True)


@dataclass(frozen=True, slots=True)
class SupplyRecallBlastRadiusReportDto:
    """Pre-seal 120-day recall blast-radius report (UPG-05 Axis 6 / N10)."""

    build_id: str
    recall_window_days: int
    impacted_open_quote_count: int
    affected_family_codes: tuple[str, ...]
    customer_tag_impact_chips: tuple[str, ...]
    severity: SupplyRecallBlastSeverityKind
    operator_acknowledgement_required: bool
    operator_acknowledged: bool
    seal_or_tighten_permitted: bool
    previewed_at_utc: str

    def __post_init__(self) -> None:
        _require_uuid_str(self.build_id, "build_id")
        win = _require_strict_int(self.recall_window_days, "recall_window_days", min_value=1, max_value=365)
        if win != SUPPLY_RECALL_BLAST_WINDOW_DAYS:
            raise SupplyOpsControlContractError(
                SupplyOpsControlErrorCode.INT_OUT_OF_BOUNDS,
                f"recall_window_days must be {SUPPLY_RECALL_BLAST_WINDOW_DAYS}",
            )
        count = _require_strict_int(
            self.impacted_open_quote_count,
            "impacted_open_quote_count",
            min_value=0,
            max_value=100_000,
        )
        fams = _require_sorted_unique_str_tuple(
            self.affected_family_codes,
            "affected_family_codes",
            validator_kind="family",
        )
        chips = _require_sorted_unique_str_tuple(
            self.customer_tag_impact_chips,
            "customer_tag_impact_chips",
            validator_kind="chip",
        )
        if not isinstance(self.severity, SupplyRecallBlastSeverityKind):
            raise SupplyOpsControlContractError(
                SupplyOpsControlErrorCode.INVALID_TYPE,
                "severity must be SupplyRecallBlastSeverityKind",
            )
        ack_req = _require_strict_bool(self.operator_acknowledgement_required, "operator_acknowledgement_required")
        acked = _require_strict_bool(self.operator_acknowledged, "operator_acknowledged")
        permitted = _require_strict_bool(self.seal_or_tighten_permitted, "seal_or_tighten_permitted")
        if count == 0:
            if (
                self.severity is not SupplyRecallBlastSeverityKind.CLEAR_ZERO_IMPACT
                or fams
                or chips
                or ack_req is not False
                or permitted is not True
            ):
                raise SupplyOpsControlContractError(
                    SupplyOpsControlErrorCode.RECALL_ACK_REQUIRED,
                    "Zero impacted open quotes must be CLEAR_ZERO_IMPACT with empty chips and permitted=True",
                )
        else:
            if (
                self.severity is SupplyRecallBlastSeverityKind.CLEAR_ZERO_IMPACT
                or not fams
                or not chips
                or ack_req is not True
            ):
                raise SupplyOpsControlContractError(
                    SupplyOpsControlErrorCode.RECALL_ACK_REQUIRED,
                    "Positive impacted quote count requires non-clear severity, non-empty chips, and ack_req=True",
                )
            if (
                count >= SUPPLY_RECALL_CRITICAL_QUOTE_THRESHOLD
                and self.severity is not SupplyRecallBlastSeverityKind.CRITICAL_SAFETY_RECALL_BLAST
            ):
                raise SupplyOpsControlContractError(
                    SupplyOpsControlErrorCode.RECALL_ACK_REQUIRED,
                    f"impacted_open_quote_count >= {SUPPLY_RECALL_CRITICAL_QUOTE_THRESHOLD} requires CRITICAL_SAFETY_RECALL_BLAST",
                )
            if permitted != acked:
                raise SupplyOpsControlContractError(
                    SupplyOpsControlErrorCode.RECALL_ACK_REQUIRED,
                    "seal_or_tighten_permitted must equal operator_acknowledged when open quotes are impacted",
                )
        _require_iso_utc_timestamp(self.previewed_at_utc, "previewed_at_utc")


@dataclass(frozen=True, slots=True)
class SupplyPavaUiKnotDto:
    """Single pure-integer basis-point PAVA reliability knot and SVG pixel point."""

    raw_min_bps: int
    raw_max_bps: int
    calibrated_bps: int
    sample_count: int
    svg_x_px: int
    svg_y_px: int

    def __post_init__(self) -> None:
        r_min = _require_strict_int(self.raw_min_bps, "raw_min_bps", min_value=0, max_value=10000)
        r_max = _require_strict_int(self.raw_max_bps, "raw_max_bps", min_value=0, max_value=10000)
        cal = _require_strict_int(self.calibrated_bps, "calibrated_bps", min_value=0, max_value=10000)
        _require_strict_int(self.sample_count, "sample_count", min_value=1, max_value=10_000_000)
        if r_min > r_max:
            raise SupplyPavaUiThresholdViolationError(
                SupplyOpsControlErrorCode.PAVA_KNOTS_NON_MONOTONE,
                f"raw_min_bps ({r_min}) > raw_max_bps ({r_max})",
            )
        sx = _require_strict_int(
            self.svg_x_px,
            "svg_x_px",
            min_value=SUPPLY_PAVA_SVG_X_MIN_PX,
            max_value=SUPPLY_PAVA_SVG_X_MIN_PX + SUPPLY_PAVA_SVG_X_SPAN_PX,
        )
        sy = _require_strict_int(
            self.svg_y_px,
            "svg_y_px",
            min_value=SUPPLY_PAVA_SVG_Y_BASE_PX - SUPPLY_PAVA_SVG_Y_SPAN_PX,
            max_value=SUPPLY_PAVA_SVG_Y_BASE_PX,
        )
        mid_raw = (r_min + r_max) // 2
        exp_x, exp_y = project_bps_to_pava_svg_point(mid_raw, cal)
        if sx != exp_x or sy != exp_y:
            raise SupplyPavaUiThresholdViolationError(
                SupplyOpsControlErrorCode.INT_OUT_OF_BOUNDS,
                f"SVG point ({sx}, {sy}) diverges from exact integer projection ({exp_x}, {exp_y})",
            )


@dataclass(frozen=True, slots=True)
class SupplyPavaUiCalibrationCardDto:
    """Supply pure-integer PAVA calibration card & immutable Ring-0 threshold contract (N11/N12)."""

    calibration_stage: SupplyPavaUiCalibrationStage
    model_slot_name: str
    model_weight_epoch: str
    ring0_thresholds_bps: tuple[int, int, int]
    sample_count: int
    ece_pre_bps: int
    ece_post_bps: int
    brier_pre_bps: int
    brier_post_bps: int
    brier_non_degraded: bool
    steward_triage_override_rate_bps: int
    dialect_rejection_rate_bps: int
    knots: tuple[SupplyPavaUiKnotDto, ...]
    calibration_gate_passed: bool
    autonomous_threshold_mutation_allowed: bool
    calibration_map_sha256: str
    fitted_at_utc: str

    def __post_init__(self) -> None:
        if not isinstance(self.calibration_stage, SupplyPavaUiCalibrationStage):
            raise SupplyPavaUiThresholdViolationError(
                SupplyOpsControlErrorCode.INVALID_TYPE,
                "calibration_stage must be SupplyPavaUiCalibrationStage",
            )
        slot = _require_clean_text(self.model_slot_name, "model_slot_name", min_len=9, max_len=63)
        if _SLOT_NAME_RE.fullmatch(slot) is None:
            raise SupplyPavaUiThresholdViolationError(
                SupplyOpsControlErrorCode.INVALID_TYPE,
                f"model_slot_name must match SLOT_1..SLOT_6 pattern (9..63 chars): {slot!r}",
            )
        _require_clean_text(self.model_weight_epoch, "model_weight_epoch", min_len=1, max_len=128)
        if (
            not isinstance(self.ring0_thresholds_bps, tuple)
            or len(self.ring0_thresholds_bps) != 3
            or any(isinstance(t, bool) or not isinstance(t, int) for t in self.ring0_thresholds_bps)
            or self.ring0_thresholds_bps != SUPPLY_PAVA_RING0_IMMUTABLE_THRESHOLDS_BPS
        ):
            raise SupplyPavaUiThresholdViolationError(
                SupplyOpsControlErrorCode.PAVA_RING0_THRESHOLD_MUTATION,
                "ring0_thresholds_bps MUST equal immutable (9800, 9500, 8500)",
            )
        n_samples = _require_strict_int(
            self.sample_count,
            "sample_count",
            min_value=SUPPLY_PAVA_MIN_SAMPLE_COUNT,
            max_value=10_000_000,
        )
        _require_strict_int(self.ece_pre_bps, "ece_pre_bps", min_value=0, max_value=10000)
        ece_post = _require_strict_int(self.ece_post_bps, "ece_post_bps", min_value=0, max_value=10000)
        brier_pre = _require_strict_int(self.brier_pre_bps, "brier_pre_bps", min_value=0, max_value=10000)
        brier_post = _require_strict_int(self.brier_post_bps, "brier_post_bps", min_value=0, max_value=10000)
        b_non_deg = _require_strict_bool(self.brier_non_degraded, "brier_non_degraded")
        if b_non_deg != (brier_post <= brier_pre):
            raise SupplyPavaUiThresholdViolationError(
                SupplyOpsControlErrorCode.PAVA_ECE_GATE_FAILED,
                "brier_non_degraded biconditional mismatch",
            )
        _require_strict_int(
            self.steward_triage_override_rate_bps,
            "steward_triage_override_rate_bps",
            min_value=0,
            max_value=10000,
        )
        _require_strict_int(
            self.dialect_rejection_rate_bps,
            "dialect_rejection_rate_bps",
            min_value=0,
            max_value=10000,
        )
        if (
            not isinstance(self.knots, tuple)
            or not self.knots
            or len(self.knots) > SUPPLY_PAVA_MAX_KNOT_COUNT
            or any(not isinstance(k, SupplyPavaUiKnotDto) for k in self.knots)
        ):
            raise SupplyPavaUiThresholdViolationError(
                SupplyOpsControlErrorCode.PAVA_KNOTS_NON_MONOTONE,
                f"knots must be tuple[SupplyPavaUiKnotDto, ...] with 1..{SUPPLY_PAVA_MAX_KNOT_COUNT} entries",
            )
        total_k_samples = 0
        for idx, knot in enumerate(self.knots):
            total_k_samples += knot.sample_count
            if idx > 0:
                prev = self.knots[idx - 1]
                if prev.raw_max_bps >= knot.raw_min_bps:
                    raise SupplyPavaUiThresholdViolationError(
                        SupplyOpsControlErrorCode.PAVA_KNOTS_NON_MONOTONE,
                        "PAVA knots must have strictly ascending disjoint raw_bps intervals",
                    )
                if prev.calibrated_bps > knot.calibrated_bps:
                    raise SupplyPavaUiThresholdViolationError(
                        SupplyOpsControlErrorCode.PAVA_KNOTS_NON_MONOTONE,
                        "PAVA calibrated_bps must be monotone non-decreasing",
                    )
        if total_k_samples != n_samples:
            raise SupplyPavaUiThresholdViolationError(
                SupplyOpsControlErrorCode.INT_OUT_OF_BOUNDS,
                f"knot sample sum ({total_k_samples}) != sample_count ({n_samples})",
            )
        gate_passed = _require_strict_bool(self.calibration_gate_passed, "calibration_gate_passed")
        expected_gate = (ece_post <= SUPPLY_PAVA_MAX_ECE_POST_BPS) and b_non_deg
        if gate_passed != expected_gate:
            raise SupplyPavaUiThresholdViolationError(
                SupplyOpsControlErrorCode.PAVA_ECE_GATE_FAILED,
                "calibration_gate_passed must equal (ece_post_bps <= 200 and brier_non_degraded)",
            )
        auto_mut = _require_strict_bool(
            self.autonomous_threshold_mutation_allowed,
            "autonomous_threshold_mutation_allowed",
        )
        if auto_mut is not False:
            raise SupplyPavaUiThresholdViolationError(
                SupplyOpsControlErrorCode.PAVA_RING0_THRESHOLD_MUTATION,
                "autonomous_threshold_mutation_allowed is permanently False",
            )
        _require_sha256_hex(self.calibration_map_sha256, "calibration_map_sha256")
        _require_iso_utc_timestamp(self.fitted_at_utc, "fitted_at_utc")


@dataclass(frozen=True, slots=True)
class SupplyOpsShardLeaseEntry:
    """Single SW-0..SW-6 shard file-lease assignment for Supply wire & SPA disjointness proof."""

    shard_id: SupplyOpsShardId
    wave_number: int
    writable_paths: tuple[str, ...]
    readonly_fenced_paths: tuple[str, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.shard_id, SupplyOpsShardId):
            raise SupplyOpsShardDisjointnessError(
                SupplyOpsControlErrorCode.INVALID_TYPE,
                "shard_id must be SupplyOpsShardId",
            )
        wave = _require_strict_int(self.wave_number, "wave_number", min_value=1, max_value=3)
        expected_wave = 1 if self.shard_id is SupplyOpsShardId.SW_0 else (3 if self.shard_id is SupplyOpsShardId.SW_6 else 2)
        if wave != expected_wave:
            raise SupplyOpsShardDisjointnessError(
                SupplyOpsControlErrorCode.INVALID_TYPE,
                f"{self.shard_id.value} must reside in Wave {expected_wave}, got {wave}",
            )
        w_paths = _require_sorted_unique_str_tuple(self.writable_paths, "writable_paths", validator_kind="path")
        r_paths = _require_sorted_unique_str_tuple(
            self.readonly_fenced_paths,
            "readonly_fenced_paths",
            validator_kind="path",
        )
        if set(w_paths) & set(r_paths):
            raise SupplyOpsShardDisjointnessError(
                SupplyOpsControlErrorCode.SHARD_READONLY_BREACH,
                f"{self.shard_id.value} writable_paths overlaps its own readonly_fenced_paths",
            )


@dataclass(frozen=True, slots=True)
class SupplyOpsShardExpansionProofDto:
    """Formal disjoint SW-0..SW-6 lease, 25-module barrel, 8-fitness & 5-unit expansion receipt."""

    wave2_pair_count_checked: int
    wave2_overlap_paths: tuple[str, ...]
    cross_wave_non_handoff_overlap_paths: tuple[str, ...]
    readonly_breach_paths: tuple[str, ...]
    empty_writable_shard_ids: tuple[str, ...]
    missing_lease_coverage_paths: tuple[str, ...]
    sw0_barrel_module_count: int
    sw0_driving_port_overlay_count: int
    sw5_new_bw03_panel_count: int
    sw5_demand_readonly_file_count: int
    sw5_forbidden_js_test_count: int
    sw5_forbidden_dxf_preflight_hits: int
    sw6_wire_spa_unit_suite_count: int
    sw6_aligned_fitness_suite_count: int
    all_leases_disjoint_and_valid: bool

    def __post_init__(self) -> None:
        pairs = _require_strict_int(self.wave2_pair_count_checked, "wave2_pair_count_checked", min_value=0, max_value=10)
        w2_ov = _require_sorted_unique_str_tuple(self.wave2_overlap_paths, "wave2_overlap_paths", validator_kind="path")
        cw_ov = _require_sorted_unique_str_tuple(
            self.cross_wave_non_handoff_overlap_paths,
            "cross_wave_non_handoff_overlap_paths",
            validator_kind="path",
        )
        ro_br = _require_sorted_unique_str_tuple(self.readonly_breach_paths, "readonly_breach_paths", validator_kind="path")
        empty_sh = _require_sorted_unique_str_tuple(
            self.empty_writable_shard_ids,
            "empty_writable_shard_ids",
            validator_kind="shard",
        )
        miss_cov = _require_sorted_unique_str_tuple(
            self.missing_lease_coverage_paths,
            "missing_lease_coverage_paths",
            validator_kind="path",
        )
        b_cnt = _require_strict_int(self.sw0_barrel_module_count, "sw0_barrel_module_count", min_value=0, max_value=256)
        p_cnt = _require_strict_int(self.sw0_driving_port_overlay_count, "sw0_driving_port_overlay_count", min_value=0, max_value=64)
        pan_cnt = _require_strict_int(self.sw5_new_bw03_panel_count, "sw5_new_bw03_panel_count", min_value=0, max_value=64)
        dem_cnt = _require_strict_int(self.sw5_demand_readonly_file_count, "sw5_demand_readonly_file_count", min_value=0, max_value=128)
        js_cnt = _require_strict_int(self.sw5_forbidden_js_test_count, "sw5_forbidden_js_test_count", min_value=0, max_value=10_000)
        dxf_cnt = _require_strict_int(self.sw5_forbidden_dxf_preflight_hits, "sw5_forbidden_dxf_preflight_hits", min_value=0, max_value=1000)
        u_cnt = _require_strict_int(self.sw6_wire_spa_unit_suite_count, "sw6_wire_spa_unit_suite_count", min_value=0, max_value=64)
        f_cnt = _require_strict_int(self.sw6_aligned_fitness_suite_count, "sw6_aligned_fitness_suite_count", min_value=0, max_value=64)
        valid = _require_strict_bool(self.all_leases_disjoint_and_valid, "all_leases_disjoint_and_valid")
        expected_valid = (
            pairs == 10
            and not w2_ov
            and not cw_ov
            and not ro_br
            and not empty_sh
            and not miss_cov
            and b_cnt == 25
            and p_cnt == 4
            and pan_cnt == 9
            and dem_cnt == 23
            and js_cnt == 0
            and dxf_cnt == 0
            and u_cnt == 5
            and f_cnt == 8
        )
        if valid != expected_valid:
            raise SupplyOpsShardDisjointnessError(
                SupplyOpsControlErrorCode.SHARD_OVERLAP_DETECTED,
                "all_leases_disjoint_and_valid biconditional mismatch",
            )


# ---------------------------------------------------------------------------
# 6. Pure Deterministic Ring-0 Evaluators (`8` Public Functions, `0` Drivers)
# ---------------------------------------------------------------------------


def parse_inr_string_to_micro_inr(
    raw_inr: str,
    *,
    min_micro_inr: int = SUPPLY_MIN_FINOPS_TOPUP_MICRO_INR,
    max_micro_inr: int = JS_MAX_SAFE_INTEGER,
) -> int:
    """Pure integer decimal-string parser converting INR string -> exact micro-INR (0 float, 0 strip)."""
    if not isinstance(raw_inr, str):
        raise SupplyOpsControlContractError(
            SupplyOpsControlErrorCode.INVALID_TYPE,
            "raw_inr must be str",
        )
    if _CONTROL_CHAR_RE.search(raw_inr) is not None:
        raise SupplyOpsControlContractError(
            SupplyOpsControlErrorCode.DECIMAL_STRING_MALFORMED,
            "raw_inr contains forbidden control or separator character",
        )
    if raw_inr != raw_inr.strip():
        raise SupplyOpsControlContractError(
            SupplyOpsControlErrorCode.DECIMAL_STRING_MALFORMED,
            "raw_inr must not contain leading or trailing whitespace",
        )
    min_bound = _require_strict_int(min_micro_inr, "min_micro_inr", min_value=0, max_value=PG_BIGINT_MAX)
    max_bound = _require_strict_int(max_micro_inr, "max_micro_inr", min_value=min_bound, max_value=PG_BIGINT_MAX)
    if "." in raw_inr:
        parts = raw_inr.split(".")
        if (
            len(parts) == 2
            and parts[0].isascii()
            and parts[0].isdigit()
            and parts[1].isascii()
            and parts[1].isdigit()
            and len(parts[1]) > 6
        ):
            raise SupplyOpsControlContractError(
                SupplyOpsControlErrorCode.DECIMAL_SCALE_EXCEEDED,
                "raw_inr exceeds maximum 6 fractional decimal places",
            )
    if _INR_DECIMAL_RE.fullmatch(raw_inr) is None:
        raise SupplyOpsControlContractError(
            SupplyOpsControlErrorCode.DECIMAL_STRING_MALFORMED,
            f"raw_inr must match strict non-negative ASCII decimal (<=6 dp, no whitespace/sci-notation): {raw_inr!r}",
        )
    if "." in raw_inr:
        whole_str, frac_str = raw_inr.split(".", 1)
    else:
        whole_str, frac_str = raw_inr, ""
    micro_inr = int(whole_str) * MICRO_INR_PER_INR + int(frac_str.ljust(6, "0"))
    if micro_inr < min_bound or micro_inr > max_bound:
        raise SupplyOpsControlContractError(
            SupplyOpsControlErrorCode.INT_OUT_OF_BOUNDS,
            f"parsed micro_inr={micro_inr} outside [{min_bound}, {max_bound}]",
        )
    return micro_inr


def evaluate_supply_emergency_brake_mutation(
    *,
    action_kind: SupplyBrakeActionKind,
    prior_brake_status: SupplyBrakeStatusKind,
    actor_auth_age_seconds: int,
    audit_rationale: str,
    evaluated_at_utc: str,
    raise_on_stale: bool = True,
) -> SupplyBrakeMutationSpec:
    """Enforces asymmetric Supply Emergency Brake step-up (Tier-0 >=0 engage / <=900s resume)."""
    if not isinstance(action_kind, SupplyBrakeActionKind):
        raise SupplyBrakeStepUpViolationError(
            SupplyOpsControlErrorCode.INVALID_TYPE,
            "action_kind must be SupplyBrakeActionKind",
        )
    if not isinstance(prior_brake_status, SupplyBrakeStatusKind):
        raise SupplyBrakeStepUpViolationError(
            SupplyOpsControlErrorCode.INVALID_TYPE,
            "prior_brake_status must be SupplyBrakeStatusKind",
        )
    strict_raise = _require_strict_bool(raise_on_stale, "raise_on_stale")
    age = _require_strict_int(actor_auth_age_seconds, "actor_auth_age_seconds", min_value=0, max_value=86400)
    required_max = (
        86400
        if action_kind is SupplyBrakeActionKind.ENGAGE_EMERGENCY_BRAKE
        else SUPPLY_BRAKE_RESUME_MAX_AUTH_AGE_SECONDS
    )
    satisfied = age <= required_max
    resulting = (
        prior_brake_status
        if not satisfied
        else (
            SupplyBrakeStatusKind.ENGAGED_COMPILATION_HALTED
            if action_kind is SupplyBrakeActionKind.ENGAGE_EMERGENCY_BRAKE
            else SupplyBrakeStatusKind.DISENGAGED_COMPILING
        )
    )
    spec = SupplyBrakeMutationSpec(
        action_kind=action_kind,
        actor_auth_age_seconds=age,
        audit_rationale=audit_rationale,
        prior_brake_status=prior_brake_status,
        resulting_brake_status=resulting,
        required_step_up_max_age_seconds=required_max,
        step_up_satisfied=satisfied,
        evaluated_at_utc=evaluated_at_utc,
    )
    if strict_raise and not satisfied:
        raise SupplyBrakeStepUpViolationError(
            SupplyOpsControlErrorCode.BRAKE_STEP_UP_EXPIRED,
            f"STEP_UP_REAUTH_REQUIRED: age={age}s exceeds max={required_max}s for {action_kind.value}",
        )
    return spec


def evaluate_distillation_opt_in_and_pack_diff(
    *,
    tenant_opted_in: bool,
    is_nda_partner: bool,
    current_pack_jcs_sha256: str,
    candidate_pack_jcs_sha256: str,
    dual_human_platform_ratified: bool,
    tenant_dual_key_ratified: bool,
) -> tuple[SupplyDistillationOptInStatus, bool]:
    """Determines Q-SS-57 read-only distillation consent status & explicit non-autonomous pack binding eligibility."""
    opt_in = _require_strict_bool(tenant_opted_in, "tenant_opted_in")
    nda = _require_strict_bool(is_nda_partner, "is_nda_partner")
    cur_sha = _require_sha256_hex(current_pack_jcs_sha256, "current_pack_jcs_sha256")
    cand_sha = _require_sha256_hex(candidate_pack_jcs_sha256, "candidate_pack_jcs_sha256")
    plat_ok = _require_strict_bool(dual_human_platform_ratified, "dual_human_platform_ratified")
    tenant_ok = _require_strict_bool(tenant_dual_key_ratified, "tenant_dual_key_ratified")
    if nda:
        consent = SupplyDistillationOptInStatus.BLOCKED_NDA_PARTNER
    elif opt_in:
        consent = SupplyDistillationOptInStatus.OPTED_IN_EXPLICIT_CONSENT
    else:
        consent = SupplyDistillationOptInStatus.OPTED_OUT_DEFAULT_DENY
    can_bind_candidate = (cur_sha != cand_sha) and plat_ok and tenant_ok
    return consent, can_bind_candidate


def project_pre_seal_recall_blast_radius(
    *,
    build_id: str,
    impacted_items: tuple[SupplyRecallBlastRadiusItemDto, ...],
    operator_acknowledged: bool,
    previewed_at_utc: str,
    is_safety_envelope_tightening: bool = False,
) -> SupplyRecallBlastRadiusReportDto:
    """Projects N10 pre-seal 120-day open Demand quote blast radius & acknowledgement gate."""
    if not isinstance(impacted_items, tuple) or any(
        not isinstance(item, SupplyRecallBlastRadiusItemDto) for item in impacted_items
    ):
        raise SupplyOpsControlContractError(
            SupplyOpsControlErrorCode.INVALID_TYPE,
            "impacted_items must be tuple[SupplyRecallBlastRadiusItemDto, ...]",
        )
    if len(impacted_items) > 100_000:
        raise SupplyOpsControlContractError(
            SupplyOpsControlErrorCode.INT_OUT_OF_BOUNDS,
            "impacted_items length exceeds maximum 100_000",
        )
    seen_uuids: set[str] = set()
    for item in impacted_items:
        if item.quote_case_uuid in seen_uuids:
            raise SupplyOpsControlContractError(
                SupplyOpsControlErrorCode.INVALID_TYPE,
                f"duplicate quote_case_uuid in impacted_items: {item.quote_case_uuid}",
            )
        seen_uuids.add(item.quote_case_uuid)
    acked = _require_strict_bool(operator_acknowledged, "operator_acknowledged")
    safety_tighten = _require_strict_bool(is_safety_envelope_tightening, "is_safety_envelope_tightening")
    count = len(impacted_items)
    fams = tuple(sorted({fam for item in impacted_items for fam in item.impacted_family_codes}))
    chips = tuple(sorted({item.customer_impact_tag for item in impacted_items}))
    if count == 0:
        severity = SupplyRecallBlastSeverityKind.CLEAR_ZERO_IMPACT
        ack_required = False
        permitted = True
    else:
        severity = (
            SupplyRecallBlastSeverityKind.CRITICAL_SAFETY_RECALL_BLAST
            if (safety_tighten or count >= SUPPLY_RECALL_CRITICAL_QUOTE_THRESHOLD)
            else SupplyRecallBlastSeverityKind.WARNING_OPEN_QUOTES_IMPACTED
        )
        ack_required = True
        permitted = acked
    return SupplyRecallBlastRadiusReportDto(
        build_id=build_id,
        recall_window_days=SUPPLY_RECALL_BLAST_WINDOW_DAYS,
        impacted_open_quote_count=count,
        affected_family_codes=fams,
        customer_tag_impact_chips=chips,
        severity=severity,
        operator_acknowledgement_required=ack_required,
        operator_acknowledged=acked,
        seal_or_tighten_permitted=permitted,
        previewed_at_utc=previewed_at_utc,
    )


def project_bps_to_pava_svg_point(raw_bps: int, calibrated_bps: int) -> tuple[int, int]:
    """Pure-integer half-up SVG projection mapping (0..10000) bps -> (42..342, 18..158) px."""
    raw = _require_strict_int(raw_bps, "raw_bps", min_value=0, max_value=10000)
    cal = _require_strict_int(calibrated_bps, "calibrated_bps", min_value=0, max_value=10000)
    x_px = SUPPLY_PAVA_SVG_X_MIN_PX + (raw * SUPPLY_PAVA_SVG_X_SPAN_PX + 5000) // 10000
    y_px = SUPPLY_PAVA_SVG_Y_BASE_PX - (cal * SUPPLY_PAVA_SVG_Y_SPAN_PX + 5000) // 10000
    return x_px, y_px


def validate_supply_pava_ui_card(card: SupplyPavaUiCalibrationCardDto) -> SupplyPavaUiCalibrationCardDto:
    """Validates SupplyPavaCalibrationCard DTO invariants & enforces calibration gate pass."""
    if not isinstance(card, SupplyPavaUiCalibrationCardDto):
        raise SupplyPavaUiThresholdViolationError(
            SupplyOpsControlErrorCode.INVALID_TYPE,
            "card must be SupplyPavaUiCalibrationCardDto",
        )
    if not card.calibration_gate_passed:
        raise SupplyPavaUiThresholdViolationError(
            SupplyOpsControlErrorCode.PAVA_ECE_GATE_FAILED,
            f"PAVA calibration gate blocked: ece_post_bps={card.ece_post_bps}, brier_non_degraded={card.brier_non_degraded}",
        )
    return card


def evaluate_supply_ops_workbench_remediation(
    *,
    error_banner_hoisted_above_return_l990: bool,
    ops_error_caller_lines: tuple[int, ...],
    quiet_console_overview_fetches_surfaced_count: int,
    tenant_brand_hardcodes_remaining_count: int,
    float_money_multiply_sites_remaining_count: int,
    step_up_cta_and_503_banner_wired: bool,
    supply_ops_panel_mounted_above_demand_control_room: bool,
    demand_control_room_readonly_preserved: bool,
    last_http_failure_kind: SupplyOpsHttpFailureKind = SupplyOpsHttpFailureKind.NONE,
) -> SupplyOpsWorkbenchRemediationAuditDto:
    """Computes fail-closed SLM-94 remediation audit verdict for web/src/screens/WorkbenchScreens.tsx."""
    b_hoisted = _require_strict_bool(error_banner_hoisted_above_return_l990, "error_banner_hoisted_above_return_l990")
    surfaced = _require_strict_int(
        quiet_console_overview_fetches_surfaced_count,
        "quiet_console_overview_fetches_surfaced_count",
        min_value=0,
        max_value=SUPPLY_OPS_WORKBENCH_QUIET_FETCH_COUNT,
    )
    brands = _require_strict_int(
        tenant_brand_hardcodes_remaining_count,
        "tenant_brand_hardcodes_remaining_count",
        min_value=0,
        max_value=100,
    )
    floats = _require_strict_int(
        float_money_multiply_sites_remaining_count,
        "float_money_multiply_sites_remaining_count",
        min_value=0,
        max_value=100,
    )
    b_stepup = _require_strict_bool(step_up_cta_and_503_banner_wired, "step_up_cta_and_503_banner_wired")
    b_mounted = _require_strict_bool(
        supply_ops_panel_mounted_above_demand_control_room,
        "supply_ops_panel_mounted_above_demand_control_room",
    )
    b_demand_ro = _require_strict_bool(
        demand_control_room_readonly_preserved,
        "demand_control_room_readonly_preserved",
    )
    passed = (
        b_hoisted
        and ops_error_caller_lines == SUPPLY_OPS_WORKBENCH_ERROR_CALLER_LINES
        and surfaced == SUPPLY_OPS_WORKBENCH_QUIET_FETCH_COUNT
        and brands == 0
        and floats == 0
        and b_stepup
        and b_mounted
        and b_demand_ro
    )
    return SupplyOpsWorkbenchRemediationAuditDto(
        error_banner_hoisted_above_return_l990=b_hoisted,
        ops_error_caller_lines=ops_error_caller_lines,
        quiet_console_overview_fetches_surfaced_count=surfaced,
        tenant_brand_hardcodes_remaining_count=brands,
        float_money_multiply_sites_remaining_count=floats,
        step_up_cta_and_503_banner_wired=b_stepup,
        supply_ops_panel_mounted_above_demand_control_room=b_mounted,
        demand_control_room_readonly_preserved=b_demand_ro,
        last_http_failure_kind=last_http_failure_kind,
        all_remediations_passed=passed,
    )


def _validate_handoff_pairs(
    raw_handoffs: object,
) -> frozenset[tuple[frozenset[str], str]]:
    if not isinstance(raw_handoffs, tuple):
        raise SupplyOpsShardDisjointnessError(
            SupplyOpsControlErrorCode.INVALID_TYPE,
            "authorized_cross_wave_handoffs must be tuple[tuple[str, str, str], ...]",
        )
    valid_shards = {member.value for member in SupplyOpsShardId}
    result: set[tuple[frozenset[str], str]] = set()
    for entry in raw_handoffs:
        if not isinstance(entry, tuple) or len(entry) != 3:
            raise SupplyOpsShardDisjointnessError(
                SupplyOpsControlErrorCode.INVALID_TYPE,
                "each handoff pair must be (shard_a, shard_b, path)",
            )
        sh_a, sh_b, path_raw = entry
        if not isinstance(sh_a, str) or not isinstance(sh_b, str) or sh_a not in valid_shards or sh_b not in valid_shards or sh_a == sh_b:
            raise SupplyOpsShardDisjointnessError(
                SupplyOpsControlErrorCode.INVALID_TYPE,
                f"invalid handoff shard pair: {(sh_a, sh_b)!r}",
            )
        rel = _require_posix_relpath(path_raw, "authorized_cross_wave_handoffs[].path")
        key = (frozenset({sh_a, sh_b}), rel)
        if key in result:
            raise SupplyOpsShardDisjointnessError(
                SupplyOpsControlErrorCode.INVALID_TYPE,
                f"duplicate handoff pair entry: {entry!r}",
            )
        result.add(key)
    return frozenset(result)


def prove_supply_wire_and_spa_disjoint_shard_expansion(
    *,
    shard_leases: tuple[SupplyOpsShardLeaseEntry, ...],
    sw0_barrel_modules: tuple[str, ...],
    sw0_driving_port_overlay_names: tuple[str, ...],
    sw5_new_bw03_panels: tuple[str, ...],
    sw5_demand_readonly_files: tuple[str, ...],
    sw5_forbidden_js_test_files: tuple[str, ...],
    sw5_dxf_preflight_hits: int,
    sw6_wire_spa_unit_suites: tuple[str, ...],
    sw6_aligned_fitness_suites: tuple[str, ...],
    authorized_cross_wave_handoffs: tuple[tuple[str, str, str], ...] = CANONICAL_CROSS_WAVE_WRITABLE_HANDOFF_PAIRS,
    raise_on_failure: bool = True,
) -> SupplyOpsShardExpansionProofDto:
    """Formally verifies all 10 Wave-2 pairs, pair-keyed cross-wave handoffs, 25-module barrel, 8 fitness & RO airlocks."""
    if not isinstance(shard_leases, tuple) or any(
        not isinstance(entry, SupplyOpsShardLeaseEntry) for entry in shard_leases
    ):
        raise SupplyOpsShardDisjointnessError(
            SupplyOpsControlErrorCode.INVALID_TYPE,
            "shard_leases must be tuple[SupplyOpsShardLeaseEntry, ...]",
        )
    strict_raise = _require_strict_bool(raise_on_failure, "raise_on_failure")
    dxf_hits = _require_strict_int(sw5_dxf_preflight_hits, "sw5_dxf_preflight_hits", min_value=0, max_value=1000)

    barrel_mods = _require_sorted_unique_str_tuple(
        sw0_barrel_modules,
        "sw0_barrel_modules",
        validator_kind="ident",
        require_sorted=False,
    )
    overlay_names = _require_sorted_unique_str_tuple(
        sw0_driving_port_overlay_names,
        "sw0_driving_port_overlay_names",
        validator_kind="ident",
        require_sorted=False,
    )
    new_panels = _require_sorted_unique_str_tuple(
        sw5_new_bw03_panels,
        "sw5_new_bw03_panels",
        validator_kind="path",
        require_sorted=False,
    )
    demand_ro = _require_sorted_unique_str_tuple(
        sw5_demand_readonly_files,
        "sw5_demand_readonly_files",
        validator_kind="path",
        require_sorted=False,
    )
    js_test_paths = _require_sorted_unique_str_tuple(
        sw5_forbidden_js_test_files,
        "sw5_forbidden_js_test_files",
        validator_kind="path",
    )
    unit_suites = _require_sorted_unique_str_tuple(
        sw6_wire_spa_unit_suites,
        "sw6_wire_spa_unit_suites",
        validator_kind="path",
        require_sorted=False,
    )
    fitness_suites = _require_sorted_unique_str_tuple(
        sw6_aligned_fitness_suites,
        "sw6_aligned_fitness_suites",
        validator_kind="path",
        require_sorted=False,
    )
    handoff_pairs = _validate_handoff_pairs(authorized_cross_wave_handoffs)

    by_id: dict[SupplyOpsShardId, SupplyOpsShardLeaseEntry] = {}
    for entry in shard_leases:
        if entry.shard_id in by_id:
            raise SupplyOpsShardDisjointnessError(
                SupplyOpsControlErrorCode.SHARD_OVERLAP_DETECTED,
                f"Duplicate shard lease entry: {entry.shard_id.value}",
            )
        by_id[entry.shard_id] = entry

    expected_shards = (
        SupplyOpsShardId.SW_0,
        SupplyOpsShardId.SW_1,
        SupplyOpsShardId.SW_2,
        SupplyOpsShardId.SW_3,
        SupplyOpsShardId.SW_4,
        SupplyOpsShardId.SW_5,
        SupplyOpsShardId.SW_6,
    )
    if set(by_id.keys()) != set(expected_shards):
        raise SupplyOpsShardDisjointnessError(
            SupplyOpsControlErrorCode.SHARD_BARREL_INCOMPLETE,
            "shard_leases must cover exact 7 shards SW-0..SW-6",
        )

    wave2_ids = (
        SupplyOpsShardId.SW_1,
        SupplyOpsShardId.SW_2,
        SupplyOpsShardId.SW_3,
        SupplyOpsShardId.SW_4,
        SupplyOpsShardId.SW_5,
    )
    wave2_pairs_checked = 0
    wave2_overlaps: set[str] = set()
    for i in range(len(wave2_ids)):
        for j in range(i + 1, len(wave2_ids)):
            wave2_pairs_checked += 1
            overlap = set(by_id[wave2_ids[i]].writable_paths) & set(by_id[wave2_ids[j]].writable_paths)
            wave2_overlaps.update(overlap)

    cross_wave_overlaps: set[str] = set()
    for i in range(len(expected_shards)):
        for j in range(i + 1, len(expected_shards)):
            s_a = by_id[expected_shards[i]]
            s_b = by_id[expected_shards[j]]
            if s_a.wave_number == s_b.wave_number:
                continue
            pair_key = frozenset({s_a.shard_id.value, s_b.shard_id.value})
            for shared_path in set(s_a.writable_paths) & set(s_b.writable_paths):
                if (pair_key, shared_path) not in handoff_pairs:
                    cross_wave_overlaps.add(shared_path)

    ro_fence_set = set(CANONICAL_STRICT_READONLY_FENCE_PATHS)
    ro_breaches: set[str] = set()
    js_test_set: set[str] = set(js_test_paths)
    empty_shards: set[str] = set()
    for entry in shard_leases:
        if not entry.writable_paths:
            empty_shards.add(entry.shard_id.value)
        for path in entry.writable_paths:
            if path in ro_fence_set or _SEALED_MIGRATION_RE.fullmatch(path) is not None:
                ro_breaches.add(path)
            if _WEB_JS_TEST_RE.fullmatch(path) is not None:
                js_test_set.add(path)

    sw5_w = set(by_id[SupplyOpsShardId.SW_5].writable_paths)
    sw6_w = set(by_id[SupplyOpsShardId.SW_6].writable_paths)
    missing_coverage: set[str] = set()
    missing_coverage.update(set(new_panels) - sw5_w)
    if CANONICAL_SW5_PURE_GUARD_MODULE not in sw5_w:
        missing_coverage.add(CANONICAL_SW5_PURE_GUARD_MODULE)
    missing_coverage.update(set(unit_suites) - sw6_w)
    missing_coverage.update(set(fitness_suites) - sw6_w)

    barrel_ok = tuple(sorted(barrel_mods)) == CANONICAL_SW0_SUPPLY_CONTRACT_MODULES_25
    overlay_ok = tuple(sorted(overlay_names)) == CANONICAL_SW0_DRIVING_PORT_OVERLAY_4
    panels_ok = tuple(sorted(new_panels)) == CANONICAL_SW5_NEW_BW03_PANELS_9
    demand_ro_ok = tuple(sorted(demand_ro)) == CANONICAL_SW5_DEMAND_READONLY_FILES_23
    units_ok = tuple(sorted(unit_suites)) == CANONICAL_SW6_WIRE_SPA_UNIT_SUITES_5
    fitness_ok = tuple(sorted(fitness_suites)) == CANONICAL_SW6_ALIGNED_FITNESS_SUITES_8

    matched_barrel_count = 25 if barrel_ok else min(len(set(barrel_mods) & set(CANONICAL_SW0_SUPPLY_CONTRACT_MODULES_25)), 24)
    matched_overlay_count = 4 if overlay_ok else min(len(set(overlay_names) & set(CANONICAL_SW0_DRIVING_PORT_OVERLAY_4)), 3)
    matched_panels_count = 9 if panels_ok else min(len(set(new_panels) & set(CANONICAL_SW5_NEW_BW03_PANELS_9)), 8)
    matched_demand_ro_count = 23 if demand_ro_ok else min(len(set(demand_ro) & set(CANONICAL_SW5_DEMAND_READONLY_FILES_23)), 22)
    matched_units_count = 5 if units_ok else min(len(set(unit_suites) & set(CANONICAL_SW6_WIRE_SPA_UNIT_SUITES_5)), 4)
    matched_fitness_count = 8 if fitness_ok else min(len(set(fitness_suites) & set(CANONICAL_SW6_ALIGNED_FITNESS_SUITES_8)), 7)

    all_ok = (
        wave2_pairs_checked == 10
        and not wave2_overlaps
        and not cross_wave_overlaps
        and not ro_breaches
        and not empty_shards
        and not missing_coverage
        and matched_barrel_count == 25
        and matched_overlay_count == 4
        and matched_panels_count == 9
        and matched_demand_ro_count == 23
        and len(js_test_set) == 0
        and dxf_hits == 0
        and matched_units_count == 5
        and matched_fitness_count == 8
    )
    receipt = SupplyOpsShardExpansionProofDto(
        wave2_pair_count_checked=wave2_pairs_checked,
        wave2_overlap_paths=tuple(sorted(wave2_overlaps)),
        cross_wave_non_handoff_overlap_paths=tuple(sorted(cross_wave_overlaps)),
        readonly_breach_paths=tuple(sorted(ro_breaches)),
        empty_writable_shard_ids=tuple(sorted(empty_shards)),
        missing_lease_coverage_paths=tuple(sorted(missing_coverage)),
        sw0_barrel_module_count=matched_barrel_count,
        sw0_driving_port_overlay_count=matched_overlay_count,
        sw5_new_bw03_panel_count=matched_panels_count,
        sw5_demand_readonly_file_count=matched_demand_ro_count,
        sw5_forbidden_js_test_count=len(js_test_set),
        sw5_forbidden_dxf_preflight_hits=dxf_hits,
        sw6_wire_spa_unit_suite_count=matched_units_count,
        sw6_aligned_fitness_suite_count=matched_fitness_count,
        all_leases_disjoint_and_valid=all_ok,
    )
    if strict_raise and not all_ok:
        if ro_breaches:
            raise SupplyOpsShardDisjointnessError(
                SupplyOpsControlErrorCode.SHARD_READONLY_BREACH,
                f"Read-only airlock breached: {receipt.readonly_breach_paths}",
            )
        if wave2_overlaps or cross_wave_overlaps:
            raise SupplyOpsShardDisjointnessError(
                SupplyOpsControlErrorCode.SHARD_OVERLAP_DETECTED,
                f"Shard overlap detected: w2={receipt.wave2_overlap_paths}, cw={receipt.cross_wave_non_handoff_overlap_paths}",
            )
        raise SupplyOpsShardDisjointnessError(
            SupplyOpsControlErrorCode.SHARD_BARREL_INCOMPLETE,
            (
                "Disjoint expansion requirements incomplete: "
                f"empty={receipt.empty_writable_shard_ids}, missing_cov={receipt.missing_lease_coverage_paths}"
            ),
        )
    return receipt


__all__: tuple[str, ...] = (
    "CANONICAL_CROSS_WAVE_WRITABLE_HANDOFF_PAIRS",
    "CANONICAL_STRICT_READONLY_FENCE_PATHS",
    "CANONICAL_SW0_DRIVING_PORT_OVERLAY_4",
    "CANONICAL_SW0_GZIP_BYPASS_ADDITIONS",
    "CANONICAL_SW0_SUPPLY_CONTRACT_MODULES_25",
    "CANONICAL_SW5_DEMAND_READONLY_FILES_23",
    "CANONICAL_SW5_NEW_BW03_PANELS_9",
    "CANONICAL_SW5_PURE_GUARD_MODULE",
    "CANONICAL_SW6_ALIGNED_FITNESS_SUITES_8",
    "CANONICAL_SW6_WIRE_SPA_UNIT_SUITES_5",
    "CANONICAL_WORKSPACE_PREFIX_CHARS",
    "JS_MAX_SAFE_INTEGER",
    "MAX_WIN32_RELPATH_CHARS",
    "MICRO_INR_PER_INR",
    "PG_BIGINT_MAX",
    "PG_BIGINT_MIN",
    "SUPPLY_AZURE_DI_OCR_MONTHLY_SUB_CAP_MICRO_INR",
    "SUPPLY_BRAKE_ENGAGE_MAX_AUTH_AGE_SECONDS",
    "SUPPLY_BRAKE_MAX_RATIONALE_CHARS",
    "SUPPLY_BRAKE_MIN_RATIONALE_CHARS",
    "SUPPLY_BRAKE_RESUME_MAX_AUTH_AGE_SECONDS",
    "SUPPLY_MAX_MONTHLY_WALL4_MICRO_INR",
    "SUPPLY_MIN_FINOPS_TOPUP_MICRO_INR",
    "SUPPLY_MODEL_RESIDENCY_SLOT_COUNT",
    "SUPPLY_OPS_WORKBENCH_ERROR_CALLER_LINES",
    "SUPPLY_OPS_WORKBENCH_QUIET_FETCH_COUNT",
    "SUPPLY_PAVA_MAX_ECE_POST_BPS",
    "SUPPLY_PAVA_MAX_KNOT_COUNT",
    "SUPPLY_PAVA_MIN_SAMPLE_COUNT",
    "SUPPLY_PAVA_RING0_IMMUTABLE_THRESHOLDS_BPS",
    "SUPPLY_PAVA_SVG_X_MIN_PX",
    "SUPPLY_PAVA_SVG_X_SPAN_PX",
    "SUPPLY_PAVA_SVG_Y_BASE_PX",
    "SUPPLY_PAVA_SVG_Y_SPAN_PX",
    "SUPPLY_RECALL_BLAST_WINDOW_DAYS",
    "SUPPLY_RECALL_CRITICAL_QUOTE_THRESHOLD",
    "SupplyBrakeActionKind",
    "SupplyBrakeMutationSpec",
    "SupplyBrakeStatusKind",
    "SupplyBrakeStepUpViolationError",
    "SupplyDistillationOptInStatus",
    "SupplyOpsControlContractError",
    "SupplyOpsControlErrorCode",
    "SupplyOpsFinOpsOcrBurnState",
    "SupplyOpsHttpFailureKind",
    "SupplyOpsShardDisjointnessError",
    "SupplyOpsShardExpansionProofDto",
    "SupplyOpsShardId",
    "SupplyOpsShardLeaseEntry",
    "SupplyOpsWorkbenchRemediationAuditDto",
    "SupplyPavaUiCalibrationCardDto",
    "SupplyPavaUiCalibrationStage",
    "SupplyPavaUiKnotDto",
    "SupplyPavaUiThresholdViolationError",
    "SupplyRecallBlastRadiusItemDto",
    "SupplyRecallBlastRadiusReportDto",
    "SupplyRecallBlastSeverityKind",
    "evaluate_distillation_opt_in_and_pack_diff",
    "evaluate_supply_emergency_brake_mutation",
    "evaluate_supply_ops_workbench_remediation",
    "parse_inr_string_to_micro_inr",
    "project_bps_to_pava_svg_point",
    "project_pre_seal_recall_blast_radius",
    "prove_supply_wire_and_spa_disjoint_shard_expansion",
    "validate_supply_pava_ui_card",
)

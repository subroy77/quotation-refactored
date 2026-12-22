"""Ring-0 Shared Kernel Supply Unified Snapshot Gate, Live Storage Adapter Parity,
Dual-DB Equivalence, Counterfactual Crucible, Origin Sphere Epoch Seal & Final Shard Freeze Contracts.

Single-owner SW-0 Ring-0 Module #29 (`src/core/shared_kernel/supply/supply_crucible_and_epoch_seal_contracts.py`).
Pure Python 3.12 stdlib leaf: 0 src.* imports, 0 Any, 0 float, 0 math, 0 reflection, 0 bare assert, 0 hb02 hits.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
from enum import StrEnum
import re
from typing import Final

# ---------------------------------------------------------------------------
# 1. Canonical Metrology Thresholds, Epoch Anchors & Final Shard Rosters
# ---------------------------------------------------------------------------

DEV55_MIN_WEIGHTED_3WARRANT_BPS: Final[int] = 8000
DEV55_MAX_DELTA_GEN_BPS: Final[int] = 200
DEV55_MAX_ECE_POST_BPS: Final[int] = 200
DEV55_MIN_PPI_LCB95_BPS: Final[int] = 9500
DEV55_MIN_PAVA_SAMPLE_COUNT: Final[int] = 30
DEV55_WEIGHT_EXACT_PCT: Final[int] = 40
DEV55_WEIGHT_CONE_PCT: Final[int] = 40
DEV55_WEIGHT_ABSTAIN_PCT: Final[int] = 20
DEV55_BPS_SCALE: Final[int] = 10_000

CRUCIBLE_REQUIRED_CASE_COUNT: Final[int] = 5
CRUCIBLE_PURE_CPU_MAX_DURATION_MS: Final[int] = 4000
CRUCIBLE_LIVE_STORAGE_ADAPTER_COUNT: Final[int] = 17
CRUCIBLE_LIVE_PG16_REPO_COUNT: Final[int] = 16
CRUCIBLE_LIVE_AZURITE_VAULT_COUNT: Final[int] = 1

EPOCH_0014_ID: Final[str] = "epoch_0014"
EPOCH_0015_ID: Final[str] = "epoch_0015"
EPOCH_0014_PARENT_RECEIPT_SHA256: Final[str] = (
    "7e79626618ce7fc813a66f0a2e742b7a2038a4e5c4c031a94e2cc17b54e1296e"
)
EPOCH_0015_EXPECTED_RECEIPT_SEQ: Final[int] = 15
EPOCH_0015_SEALED_MIGRATIONS_COUNT: Final[int] = 58
EPOCH_0015_CANARY_SELECT_TABLES_COUNT: Final[int] = 179
EPOCH_0015_CANARY_SELECT_VIEWS_COUNT: Final[int] = 4
EPOCH_0015_CANARY_SELECT_TOTAL_OBJECTS: Final[int] = 183
EPOCH_0015_REQUIRED_SEAL_STEP_COUNT: Final[int] = 7

FINAL_SHARD_COUNT: Final[int] = 7
FINAL_WAVE2_PAIR_COUNT: Final[int] = 10
FINAL_SW0_BARREL_MODULE_COUNT: Final[int] = 29
FINAL_SW6_ALIGNED_FITNESS_SUITE_COUNT: Final[int] = 10
FINAL_SW6_RING0_UNIT_SUITE_COUNT: Final[int] = 16
SW_AUTHORIZED_CROSS_WAVE_HANDOFF_COUNT: Final[int] = 5

CANONICAL_RUNTIME_ENV_CONTRACT_OWNER_PATH: Final[str] = "src/bootstrap/runtime_env_contract.py"
CANONICAL_UAT_HARNESS_PATH: Final[str] = "tests/uat/run_full_85_case_uat_and_server_probe.py"
CANONICAL_DOCX_GROUND_TRUTH_PARSER_PATH: Final[str] = (
    "src/adapters/driven/ground_truth_parser/reference_offer_docx_parser.py"
)

CANONICAL_CI_ACTIVATION_ORDER_3: Final[tuple[str, str, str]] = ("SW-4", "SW-5", "SW-6")

CANONICAL_LIVE_STORAGE_ADAPTER_SLOTS_17: Final[tuple[tuple[str, str, str], ...]] = (
    ("contract_01", "AzureBlobClaimCheckVaultAdapter", "AZURITE_BLOB"),
    ("contract_02", "PostgresFinOpsLedgerAdapter", "PG16"),
    ("contract_03", "PostgresWormGovernanceNotaryAdapter", "PG16"),
    ("contract_04", "PostgresFencedJobQueueAdapter", "PG16"),
    ("contract_05a", "PostgresCatalogIngestionRepositoryAdapter", "PG16"),
    ("contract_05b", "PostgresSourceDiscoveryRepositoryAdapter", "PG16"),
    ("contract_06", "PostgresOpticalExtractionRepositoryAdapter", "PG16"),
    ("contract_07", "PostgresCorpusTriageRepositoryAdapter", "PG16"),
    ("contract_08", "PostgresCohortBarrierRepositoryAdapter", "PG16"),
    ("contract_09", "PostgresProposalTemplateRepositoryAdapter", "PG16"),
    ("contract_10", "PostgresCatalogCompilerRepositoryAdapter", "PG16"),
    ("contract_11", "PostgresSafetyCompilerRepositoryAdapter", "PG16"),
    ("contract_12", "PostgresEpochReleaseRepositoryAdapter", "PG16"),
    ("contract_13", "PostgresCatalogStudioRepositoryAdapter", "PG16"),
    ("contract_14", "PostgresPrecedentCanaryRepositoryAdapter", "PG16"),
    ("contract_15", "PostgresTenantGovernanceRepositoryAdapter", "PG16"),
    ("contract_16", "PostgresGuildCheckpointRepositoryAdapter", "PG16"),
)

CANONICAL_SW0_SUPPLY_CONTRACT_MODULES_29: Final[tuple[str, ...]] = (
    "supply_advisory_contracts",
    "supply_assembly_kernel_contracts",
    "supply_auth_stepup_wire_contracts",
    "supply_behavioral_double_contracts",
    "supply_cloud_runtime_and_ci_contracts",
    "supply_connector_and_repo_hygiene_contracts",
    "supply_cover_noise_contracts",
    "supply_crucible_and_epoch_seal_contracts",
    "supply_distillation_contracts",
    "supply_finops_and_metrology_contracts",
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
    "supply_track_c1_intake_and_safety_contracts",
    "supply_triage_contracts",
    "supply_variability_contracts",
    "supply_vertical_pack_contracts",
    "supply_wire_openapi_contracts",
)

CANONICAL_SW6_ALIGNED_FITNESS_SUITES_10: Final[tuple[str, ...]] = (
    "tests/fitness/test_bug01_029_partition_and_mode5c_gates.py",
    "tests/fitness/test_bug04_sec01_dual_key_stepup_rbac_gates.py",
    "tests/fitness/test_ca06_triage_and_slices.py",
    "tests/fitness/test_ca11_humility_preferences_linker_epoch_e0.py",
    "tests/fitness/test_cb15_19_m4_guild_gates.py",
    "tests/fitness/test_cc20_23_m5_studio_lifecycle_gates.py",
    "tests/fitness/test_cd24_27_m6_closure_gates.py",
    "tests/fitness/test_cloud_auth_env_closure_and_bps_hygiene.py",
    "tests/fitness/test_fs_sweep_gates.py",
    "tests/fitness/test_phase3b_pg16_azurite_and_adapter_parity.py",
)

CANONICAL_SW6_RING0_UNIT_SUITES_16: Final[tuple[str, ...]] = (
    "tests/unit/supply_redo/test_supply_auth_stepup_wire_contracts.py",
    "tests/unit/supply_redo/test_supply_behavioral_double_contracts.py",
    "tests/unit/supply_redo/test_supply_cloud_runtime_and_ci_contracts.py",
    "tests/unit/supply_redo/test_supply_connector_and_repo_hygiene_contracts.py",
    "tests/unit/supply_redo/test_supply_crucible_and_epoch_seal_contracts.py",
    "tests/unit/supply_redo/test_supply_finops_and_metrology_contracts.py",
    "tests/unit/supply_redo/test_supply_glassbox_ux_contracts.py",
    "tests/unit/supply_redo/test_supply_migration_commutativity_contracts.py",
    "tests/unit/supply_redo/test_supply_ops_control_and_pava_contracts.py",
    "tests/unit/supply_redo/test_supply_port_detox_contracts.py",
    "tests/unit/supply_redo/test_supply_seam_plan_critique_contracts.py",
    "tests/unit/supply_redo/test_supply_spa_purity_and_occ_contracts.py",
    "tests/unit/supply_redo/test_supply_sql_closure_contracts.py",
    "tests/unit/supply_redo/test_supply_swappable_port_and_naming_contracts.py",
    "tests/unit/supply_redo/test_supply_track_c1_intake_and_safety_contracts.py",
    "tests/unit/supply_redo/test_supply_wire_openapi_contracts.py",
)

CANONICAL_CROSS_WAVE_WRITABLE_HANDOFF_PAIRS_5: Final[tuple[tuple[str, str, str], ...]] = (
    ("SW-0", "SW-3", "src/adapters/driving/connectors/external_discovery_connectors.py"),
    ("SW-0", "SW-6", ".adlc/manifest.json"),
    ("SW-0", "SW-6", "architecture_manifest.json"),
    ("SW-0", "SW-6", "tests/fitness/test_phase3b_pg16_azurite_and_adapter_parity.py"),
    ("SW-4", "SW-6", ".github/workflows/deploy-azure.yml"),
)

CANONICAL_STRICT_READONLY_FENCE_PATHS_31: Final[tuple[str, ...]] = (
    "src/adapters/driven/blob_vault/azure_blob_vault_adapter.py",
    "src/adapters/driven/db/__init__.py",
    "src/adapters/driven/db/migrate.py",
    "src/core/shared_kernel/adapter_parity_contracts.py",
    "tests/fakes/demand_control_room_fake.py",
    "tests/fitness/architecture_sensor_engine.py",
    "tests/fitness/test_ca05_seccomp_pdfium_ocr_and_bbox_gates.py",
    "web/index.html",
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

CANONICAL_WALL5_V2_REDO_SEALED_CANDOR_DOCS_2: Final[tuple[str, str]] = (
    "02 - Decision Micro-Docs/01 - Supply-Side Agentic System/v2-redo/03-StageW5-Triage-Live-Guild-S0-S4-and-Steward-Copilot-Spec.md",
    "02 - Decision Micro-Docs/01 - Supply-Side Agentic System/v2-redo/micro_decisions/Q-SS-52-upg04-dual-role-3mode-glassbox-advisory-copilot.md",
)

# ---------------------------------------------------------------------------
# 2. Internal Compiled Regexes (Zero Exported Regex Objects)
# ---------------------------------------------------------------------------

_CONTROL_CHAR_RE: Final[re.Pattern[str]] = re.compile(r"[\x00-\x1f\x7f\u00a0\u2028\u2029]")
_HEX_64_RE: Final[re.Pattern[str]] = re.compile(r"\A[0-9a-f]{64}\Z", re.ASCII)
_EPOCH_ID_RE: Final[re.Pattern[str]] = re.compile(r"\Aepoch_[0-9]{4}\Z", re.ASCII)
_CONTRACT_SLOT_RE: Final[re.Pattern[str]] = re.compile(r"\Acontract_[0-9]{2}[a-b]?\Z", re.ASCII)
_ADAPTER_CLASS_RE: Final[re.Pattern[str]] = re.compile(r"\A[A-Z][A-Za-z0-9]{2,95}\Z", re.ASCII)
_SUBSTRATE_KIND_RE: Final[re.Pattern[str]] = re.compile(r"\A(?:PG16|AZURITE_BLOB)\Z", re.ASCII)
_CODE_TOKEN_RE: Final[re.Pattern[str]] = re.compile(r"\A[A-Z0-9][A-Z0-9_]{1,63}\Z", re.ASCII)
_MODULE_IDENT_RE: Final[re.Pattern[str]] = re.compile(r"\A[a-z][a-z0-9_]{2,95}\Z", re.ASCII)
_POSIX_RELPATH_RE: Final[re.Pattern[str]] = re.compile(
    r"\A(?:\.(?:adlc|github)/)?[a-zA-Z0-9][a-zA-Z0-9_./ -]{0,210}\Z",
    re.ASCII,
)
_ARCHIVE_BASENAME_RE: Final[re.Pattern[str]] = re.compile(
    r"\A[a-zA-Z0-9][a-zA-Z0-9._-]{0,119}\.tar\.zst\Z",
    re.ASCII,
)
_WEB_JS_TEST_RE: Final[re.Pattern[str]] = re.compile(r"\Aweb/.*\.test\.tsx?\Z", re.ASCII)
_SEALED_MIGRATION_RE: Final[re.Pattern[str]] = re.compile(
    r"\Amigrations/(?:0[0-5][0-9]|060)_.*\.sql\Z",
    re.ASCII,
)
_ISO_UTC_RE: Final[re.Pattern[str]] = re.compile(
    r"\A[0-9]{4}-(?:0[1-9]|1[0-2])-(?:0[1-9]|[12][0-9]|3[01])"
    r"T(?:[01][0-9]|2[0-3]):[0-5][0-9]:[0-5][0-9]"
    r"(?:\.[0-9]{1,6})?(?:Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])\Z",
    re.ASCII,
)
_VALID_ORIGIN_SEAL_REASONS: Final[frozenset[str]] = frozenset(
    {
        "UNEXPECTED_EPOCH_TRANSITION",
        "PARENT_RECEIPT_CHAIN_BROKEN",
        "RECEIPT_SEQUENCE_MISMATCH",
        "SEALED_MIGRATIONS_LAG_NOT_CLOSED_TO_58",
        "ADLC_MANIFEST_SCAFFOLDING_LEASE_ACTIVE",
        "ARCHITECTURE_MANIFEST_SCAFFOLDING_LEASE_ACTIVE",
        "VERIFY_REALITY_SCRIPT_FAILED",
        "ORIGIN_KERNEL_SENSE_INCOHERENT",
        "SEAL_STEP_COUNT_INCOMPLETE",
        "SEAL_STEP_ORDER_VIOLATED",
        "SEAL_STEP_EXECUTION_FAILED",
    }
)

# ---------------------------------------------------------------------------
# 3. Typed Exceptions (4)
# ---------------------------------------------------------------------------


class SupplyCrucibleContractError(ValueError):
    """Base contract violation raised by Ring-0 crucible, release-gate, and epoch-seal evaluators."""

    def __init__(self, error_code: str, detail: str) -> None:
        self.error_code: str = error_code
        super().__init__(f"{error_code}: {detail}")


class SupplyDev55ReleaseGateError(SupplyCrucibleContractError):
    """Raised when unified snapshot mounting or 5-conjunct DEV_55 release-gate invariants fail."""


class SupplyOriginEpochSealError(SupplyCrucibleContractError):
    """Raised when Origin Sphere epoch_0014 -> epoch_0015 WORM sealing or manifest checks fail."""


class SupplyFinalShardLeaseError(SupplyCrucibleContractError):
    """Raised when final Turn S6 SW-0..SW-6 shard lease disjointness or Wall-5 invariants fail."""


# ---------------------------------------------------------------------------
# 4. Internal Pure Validation Helpers
# ---------------------------------------------------------------------------


def _require_bool(val: object, field_name: str, exc_cls: type[SupplyCrucibleContractError]) -> bool:
    if not isinstance(val, bool):
        raise exc_cls("INVALID_BOOL_FIELD", f"{field_name} must be strict bool")
    return val


def _require_int_range(
    val: object,
    field_name: str,
    low: int,
    high: int,
    exc_cls: type[SupplyCrucibleContractError],
) -> int:
    if isinstance(val, bool) or not isinstance(val, int):
        raise exc_cls("INVALID_INT_FIELD", f"{field_name} must be non-bool int")
    if val < low or val > high:
        raise exc_cls("INT_OUT_OF_BOUNDS", f"{field_name}={val} outside [{low}, {high}]")
    return val


def _require_clean_str(
    val: object,
    field_name: str,
    min_len: int,
    max_len: int,
    exc_cls: type[SupplyCrucibleContractError],
) -> str:
    if not isinstance(val, str):
        raise exc_cls("INVALID_STR_FIELD", f"{field_name} must be str")
    if len(val) < min_len or len(val) > max_len:
        raise exc_cls("STR_LENGTH_INVALID", f"{field_name} len={len(val)} outside [{min_len}, {max_len}]")
    if val != val.strip() or _CONTROL_CHAR_RE.search(val):
        raise exc_cls("STR_WHITESPACE_OR_CONTROL_CHAR", f"{field_name} contains disallowed whitespace/control chars")
    return val


def _require_sha256(val: object, field_name: str, exc_cls: type[SupplyCrucibleContractError]) -> str:
    clean = _require_clean_str(val, field_name, 64, 64, exc_cls)
    if not _HEX_64_RE.fullmatch(clean):
        raise exc_cls("INVALID_SHA256_HEX", f"{field_name} must be 64 lowercase hex characters")
    return clean


def _require_iso_utc(val: object, field_name: str, exc_cls: type[SupplyCrucibleContractError]) -> str:
    clean = _require_clean_str(val, field_name, 20, 40, exc_cls)
    if not _ISO_UTC_RE.fullmatch(clean):
        raise exc_cls("INVALID_RFC3339_TIMESTAMP", f"{field_name} failed strict RFC-3339 shape")
    try:
        parsed = datetime.fromisoformat(clean.replace("Z", "+00:00"))
    except ValueError as err:
        raise exc_cls("INVALID_CALENDAR_DATE", f"{field_name} is not a valid Gregorian date") from err
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise exc_cls("MISSING_TZ_OFFSET", f"{field_name} must carry UTC/offset timezone")
    return clean


def _require_enum_member(
    val: object,
    enum_cls: type[StrEnum],
    field_name: str,
    exc_cls: type[SupplyCrucibleContractError],
) -> StrEnum:
    if not isinstance(val, enum_cls):
        raise exc_cls("INVALID_ENUM_MEMBER", f"{field_name} must be {enum_cls.__name__}")
    return val


def _require_safe_posix_relpath(
    clean: str,
    field_name: str,
    exc_cls: type[SupplyCrucibleContractError],
) -> str:
    if not _POSIX_RELPATH_RE.fullmatch(clean):
        raise exc_cls("INVALID_TUPLE_ELEMENT", f"{field_name}={clean!r} failed POSIX relpath pattern")
    if clean.endswith("/") or "//" in clean or any(seg in ("", ".", "..") for seg in clean.split("/")):
        raise exc_cls(
            "UNSAFE_POSIX_RELPATH",
            f"{field_name}={clean!r} contains disallowed traversal, empty segment, or trailing slash",
        )
    return clean


def _require_str_tuple(
    val: object,
    field_name: str,
    pattern: re.Pattern[str],
    exc_cls: type[SupplyCrucibleContractError],
    *,
    require_sorted_unique: bool = True,
) -> tuple[str, ...]:
    if not isinstance(val, tuple):
        raise exc_cls("INVALID_TUPLE_FIELD", f"{field_name} must be immutable tuple[str, ...]")
    seen: set[str] = set()
    prev: str | None = None
    for idx, item in enumerate(val):
        clean = _require_clean_str(item, f"{field_name}[{idx}]", 1, 220, exc_cls)
        if pattern is _POSIX_RELPATH_RE:
            _require_safe_posix_relpath(clean, f"{field_name}[{idx}]", exc_cls)
        elif not pattern.fullmatch(clean):
            raise exc_cls("INVALID_TUPLE_ELEMENT", f"{field_name}[{idx}]={clean!r} failed pattern")
        if require_sorted_unique:
            if clean in seen:
                raise exc_cls("DUPLICATE_TUPLE_ELEMENT", f"{field_name} has duplicate {clean!r}")
            if prev is not None and clean < prev:
                raise exc_cls("UNSORTED_TUPLE_ELEMENT", f"{field_name} must be strictly ascending")
            seen.add(clean)
            prev = clean
    return val


def _compute_dual_db_blocking_reasons(
    *,
    fresh_migration_count: int,
    incremental_migration_count: int,
    distinct_databases_verified: bool,
    fresh_catalog_sha256: str,
    incremental_catalog_sha256: str,
    canary_select_table_count: int,
    canary_select_view_count: int,
    canary_unauthorized_dml_count: int,
    live_http_routes_probed_count: int,
    foundry_bicep_arm_verified: bool,
) -> tuple[str, ...]:
    reasons: set[str] = set()
    if (
        fresh_migration_count < EPOCH_0015_SEALED_MIGRATIONS_COUNT
        or fresh_migration_count != incremental_migration_count
    ):
        reasons.add("FRESH_MIGRATION_COUNT_MISMATCH")
    if (
        incremental_migration_count < EPOCH_0015_SEALED_MIGRATIONS_COUNT
        or incremental_migration_count != fresh_migration_count
    ):
        reasons.add("INCREMENTAL_MIGRATION_COUNT_MISMATCH")
    if not distinct_databases_verified:
        reasons.add("SINGLE_DB_IDEMPOTENCY_NOT_DUAL_DB_EQUIVALENCE")
    if fresh_catalog_sha256 != incremental_catalog_sha256:
        reasons.add("FRESH_INCREMENTAL_CATALOG_DIGEST_DIVERGED")
    if canary_select_table_count < EPOCH_0015_CANARY_SELECT_TABLES_COUNT:
        reasons.add("CANARY_SELECT_TABLES_BELOW_179")
    if canary_select_view_count < EPOCH_0015_CANARY_SELECT_VIEWS_COUNT:
        reasons.add("CANARY_SELECT_VIEWS_BELOW_4")
    if (canary_select_table_count + canary_select_view_count) < EPOCH_0015_CANARY_SELECT_TOTAL_OBJECTS:
        reasons.add("CANARY_SELECT_TOTAL_BELOW_183")
    if canary_unauthorized_dml_count != 0:
        reasons.add("CANARY_UNAUTHORIZED_DML_GRANT_PRESENT")
    if live_http_routes_probed_count < 2:
        reasons.add("LIVE_HTTP_LIFESPAN_HEALTHZ_ONLY_INSUFFICIENT")
    if not foundry_bicep_arm_verified:
        reasons.add("FOUNDRY_BICEP_ARM_VERIFICATION_MISSING")
    return tuple(sorted(reasons))


def _compute_origin_seal_field_reasons(
    *,
    from_epoch: str,
    to_epoch: str,
    prev_receipt_sha256: str,
    expected_prev_receipt_sha256: str,
    new_receipt_seq: int,
    sealed_migrations_count: int,
    adlc_manifest_leases_empty: bool,
    architecture_manifest_leases_empty: bool,
    verify_reality_exit_code: int,
    origin_sense_self_coherent: bool,
    steps_completed: int,
) -> set[str]:
    reasons: set[str] = set()
    if from_epoch != EPOCH_0014_ID or to_epoch != EPOCH_0015_ID:
        reasons.add("UNEXPECTED_EPOCH_TRANSITION")
    if (
        prev_receipt_sha256 != expected_prev_receipt_sha256
        or expected_prev_receipt_sha256 != EPOCH_0014_PARENT_RECEIPT_SHA256
    ):
        reasons.add("PARENT_RECEIPT_CHAIN_BROKEN")
    if new_receipt_seq != EPOCH_0015_EXPECTED_RECEIPT_SEQ:
        reasons.add("RECEIPT_SEQUENCE_MISMATCH")
    if sealed_migrations_count != EPOCH_0015_SEALED_MIGRATIONS_COUNT:
        reasons.add("SEALED_MIGRATIONS_LAG_NOT_CLOSED_TO_58")
    if not adlc_manifest_leases_empty:
        reasons.add("ADLC_MANIFEST_SCAFFOLDING_LEASE_ACTIVE")
    if not architecture_manifest_leases_empty:
        reasons.add("ARCHITECTURE_MANIFEST_SCAFFOLDING_LEASE_ACTIVE")
    if verify_reality_exit_code != 0:
        reasons.add("VERIFY_REALITY_SCRIPT_FAILED")
    if not origin_sense_self_coherent:
        reasons.add("ORIGIN_KERNEL_SENSE_INCOHERENT")
    if steps_completed != EPOCH_0015_REQUIRED_SEAL_STEP_COUNT:
        reasons.add("SEAL_STEP_COUNT_INCOMPLETE")
    return reasons


# ---------------------------------------------------------------------------
# 5. Closed Enumerations (7)
# ---------------------------------------------------------------------------


class SupplyDev55EvalMode(StrEnum):
    """Supported evaluation postures for unified-snapshot DEV_55 gating."""

    DEV55_OFFLINE_DRY_RUN = "DEV55_OFFLINE_DRY_RUN"
    RELEASE_GATE_WITH_BLIND_HOLDOUT = "RELEASE_GATE_WITH_BLIND_HOLDOUT"


class SupplyDev55BlockingCode(StrEnum):
    """Closed vocabulary of non-compensatory DEV_55 release-gate rejection codes."""

    SAFETY_VETO_FAILURE = "SAFETY_VETO_FAILURE"
    PROSE_PPI_GATE_FAILED = "PROSE_PPI_GATE_FAILED"
    WEIGHTED_3WARRANT_BELOW_8000_BPS = "WEIGHTED_3WARRANT_BELOW_8000_BPS"
    DELTA_GEN_EXCEEDS_200_BPS = "DELTA_GEN_EXCEEDS_200_BPS"
    CALIBRATION_ECE_EXCEEDS_200_BPS = "CALIBRATION_ECE_EXCEEDS_200_BPS"
    TAUTOLOGICAL_SELF_SCORING_FORBIDDEN = "TAUTOLOGICAL_SELF_SCORING_FORBIDDEN"
    FAIL_OPEN_DEFAULT_FORBIDDEN = "FAIL_OPEN_DEFAULT_FORBIDDEN"
    SYNTHETIC_PPI_FORBIDDEN = "SYNTHETIC_PPI_FORBIDDEN"
    LEGACY_TWO_CONJUNCT_GATE_FORBIDDEN = "LEGACY_TWO_CONJUNCT_GATE_FORBIDDEN"
    FLOAT_PAVA_CALIBRATOR_FORBIDDEN = "FLOAT_PAVA_CALIBRATOR_FORBIDDEN"
    PAVA_INSUFFICIENT_SAMPLES = "PAVA_INSUFFICIENT_SAMPLES"
    SNAPSHOT_BUNDLE_INVALID = "SNAPSHOT_BUNDLE_INVALID"
    BLIND_HOLDOUT_SCORE_REQUIRED = "BLIND_HOLDOUT_SCORE_REQUIRED"


class SupplyCrucibleCaseId(StrEnum):
    """Canonical five-case counterfactual crucible identifier enum."""

    CF_01_ZERO_CODE_TENANT2 = "CF_01_ZERO_CODE_TENANT2"
    CF_02_FIVE_AXIS_VARIABILITY = "CF_02_FIVE_AXIS_VARIABILITY"
    CF_03_E0_TO_E1_REVISION_REBASE = "CF_03_E0_TO_E1_REVISION_REBASE"
    CF_04_LETHAL_SAFETY_AND_AIRLOCK = "CF_04_LETHAL_SAFETY_AND_AIRLOCK"
    CF_05_FORCE_RLS_BULKHEAD_AND_WALL5 = "CF_05_FORCE_RLS_BULKHEAD_AND_WALL5"


class SupplyCrucibleTierKind(StrEnum):
    """Dual-tier execution environment for Supply counterfactual crucibles."""

    PURE_CPU_FAKE_BACKED = "PURE_CPU_FAKE_BACKED"
    LIVE_PG16_AZURITE = "LIVE_PG16_AZURITE"


class SupplyOriginEpochSealStepId(StrEnum):
    """Strict 7-step ordered Origin Sphere epoch promotion sequence."""

    STEP_1_PRE_SEAL_MANIFEST_AND_LEASE_CHECK = "STEP_1_PRE_SEAL_MANIFEST_AND_LEASE_CHECK"
    STEP_2_TIER1_VERIFY_REALITY_SCRIPT = "STEP_2_TIER1_VERIFY_REALITY_SCRIPT"
    STEP_3_FULL_CRUCIBLE_AND_DEV55_GATE = "STEP_3_FULL_CRUCIBLE_AND_DEV55_GATE"
    STEP_4_ORIGIN_KERNEL_SENSE_PRE = "STEP_4_ORIGIN_KERNEL_SENSE_PRE"
    STEP_5_PHI_EVOLVER_HARVEST = "STEP_5_PHI_EVOLVER_HARVEST"
    STEP_6_PHI_EVOLVER_PROMOTE_EPOCH = "STEP_6_PHI_EVOLVER_PROMOTE_EPOCH"
    STEP_7_POST_SEAL_WORM_AND_SENSE_VERIFY = "STEP_7_POST_SEAL_WORM_AND_SENSE_VERIFY"


class SupplyFinalShardId(StrEnum):
    """Complete seven-shard build topology (Wave 1 SW-0, Wave 2 SW-1..SW-5, Wave 3 SW-6)."""

    SW_0 = "SW-0"
    SW_1 = "SW-1"
    SW_2 = "SW-2"
    SW_3 = "SW-3"
    SW_4 = "SW-4"
    SW_5 = "SW-5"
    SW_6 = "SW-6"


class SupplyFinalShardViolationKind(StrEnum):
    """Closed violation taxonomy for final shard lease disjointness and Wall-5 checks."""

    WAVE2_PAIRWISE_OVERLAP = "WAVE2_PAIRWISE_OVERLAP"
    UNAUTHORIZED_CROSS_WAVE_OVERLAP = "UNAUTHORIZED_CROSS_WAVE_OVERLAP"
    STRICT_READONLY_FENCE_BREACH = "STRICT_READONLY_FENCE_BREACH"
    FORBIDDEN_WEB_JS_TEST = "FORBIDDEN_WEB_JS_TEST"
    SEALED_MIGRATION_MUTATION = "SEALED_MIGRATION_MUTATION"
    BARREL_MODULE_MISMATCH = "BARREL_MODULE_MISMATCH"
    SW6_FITNESS_SUITE_MISMATCH = "SW6_FITNESS_SUITE_MISMATCH"
    SW6_UNIT_SUITE_MISMATCH = "SW6_UNIT_SUITE_MISMATCH"
    ORPHAN_PATH_MISASSIGNED = "ORPHAN_PATH_MISASSIGNED"
    RUNTIME_ENV_CONTRACT_MISASSIGNED = "RUNTIME_ENV_CONTRACT_MISASSIGNED"
    EMPTY_SHARD_LEASE = "EMPTY_SHARD_LEASE"
    CI_ACTIVATION_ORDER_BREACH = "CI_ACTIVATION_ORDER_BREACH"
    WALL5_DOC_TREE_BREACH = "WALL5_DOC_TREE_BREACH"


# ---------------------------------------------------------------------------
# 6. Frozen Value Objects & Receipts (11)
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class SupplyDev55SnapshotBundleSpec:
    """Immutable descriptor of a unified CartridgeAssemblyKernel --export-snapshot bundle."""

    archive_filename: str
    manifest_sig_at_index_zero: bool
    has_vectors_fp32_bin: bool
    has_pinned_epoch_lock: bool
    contains_banned_semantic_vector_json: bool
    blob_uri_tenant_prefixed: bool
    uses_legacy_claim_uri: bool
    uses_windows_winrt_ocr: bool
    merkle_root_sha256: str

    def __post_init__(self) -> None:
        clean_name = _require_clean_str(self.archive_filename, "archive_filename", 9, 128, SupplyDev55ReleaseGateError)
        if not _ARCHIVE_BASENAME_RE.fullmatch(clean_name) or ".." in clean_name:
            raise SupplyDev55ReleaseGateError(
                "ARCHIVE_SUFFIX_INVALID",
                "archive_filename must be a safe basename ending with .tar.zst without path separators or traversal",
            )
        _require_bool(self.manifest_sig_at_index_zero, "manifest_sig_at_index_zero", SupplyDev55ReleaseGateError)
        _require_bool(self.has_vectors_fp32_bin, "has_vectors_fp32_bin", SupplyDev55ReleaseGateError)
        _require_bool(self.has_pinned_epoch_lock, "has_pinned_epoch_lock", SupplyDev55ReleaseGateError)
        _require_bool(
            self.contains_banned_semantic_vector_json,
            "contains_banned_semantic_vector_json",
            SupplyDev55ReleaseGateError,
        )
        _require_bool(self.blob_uri_tenant_prefixed, "blob_uri_tenant_prefixed", SupplyDev55ReleaseGateError)
        _require_bool(self.uses_legacy_claim_uri, "uses_legacy_claim_uri", SupplyDev55ReleaseGateError)
        _require_bool(self.uses_windows_winrt_ocr, "uses_windows_winrt_ocr", SupplyDev55ReleaseGateError)
        _require_sha256(self.merkle_root_sha256, "merkle_root_sha256", SupplyDev55ReleaseGateError)


@dataclass(frozen=True, slots=True)
class SupplyDev55GateInput:
    """Full empirical input to the unified 5-conjunct DEV_55 >= 80% binary release gate."""

    eval_mode: SupplyDev55EvalMode
    snapshot_bundle: SupplyDev55SnapshotBundleSpec
    unadjudicated_dev55_safety_failures: int
    holdout_safety_failures: int
    fact_bound_prose_fabrications: int
    ppi_cross_family_isolated: bool
    ppi_lcb95_bps: int
    w_exact_bps: int
    w_cone_bps: int
    w_abstain_bps: int
    dev55_weighted_bps: int
    holdout_weighted_bps: int | None
    calibration_ece_post_bps: int
    pava_sample_count: int
    tautological_self_scoring_detected: bool
    fail_open_defaults_used: bool
    synthetic_ppi_hardcoded: bool
    used_legacy_two_conjunct_gate: bool
    used_float_pava_calibrator: bool
    evaluated_at_utc: str

    def __post_init__(self) -> None:
        _require_enum_member(self.eval_mode, SupplyDev55EvalMode, "eval_mode", SupplyDev55ReleaseGateError)
        if not isinstance(self.snapshot_bundle, SupplyDev55SnapshotBundleSpec):
            raise SupplyDev55ReleaseGateError("INVALID_SNAPSHOT_SPEC", "snapshot_bundle must be SupplyDev55SnapshotBundleSpec")
        _require_int_range(
            self.unadjudicated_dev55_safety_failures, "unadjudicated_dev55_safety_failures", 0, 1_000_000, SupplyDev55ReleaseGateError
        )
        _require_int_range(self.holdout_safety_failures, "holdout_safety_failures", 0, 1_000_000, SupplyDev55ReleaseGateError)
        _require_int_range(
            self.fact_bound_prose_fabrications, "fact_bound_prose_fabrications", 0, 1_000_000, SupplyDev55ReleaseGateError
        )
        _require_bool(self.ppi_cross_family_isolated, "ppi_cross_family_isolated", SupplyDev55ReleaseGateError)
        _require_int_range(self.ppi_lcb95_bps, "ppi_lcb95_bps", 0, DEV55_BPS_SCALE, SupplyDev55ReleaseGateError)
        _require_int_range(self.w_exact_bps, "w_exact_bps", 0, DEV55_BPS_SCALE, SupplyDev55ReleaseGateError)
        _require_int_range(self.w_cone_bps, "w_cone_bps", 0, DEV55_BPS_SCALE, SupplyDev55ReleaseGateError)
        _require_int_range(self.w_abstain_bps, "w_abstain_bps", 0, DEV55_BPS_SCALE, SupplyDev55ReleaseGateError)
        _require_int_range(self.dev55_weighted_bps, "dev55_weighted_bps", 0, DEV55_BPS_SCALE, SupplyDev55ReleaseGateError)
        if self.holdout_weighted_bps is not None:
            _require_int_range(self.holdout_weighted_bps, "holdout_weighted_bps", 0, DEV55_BPS_SCALE, SupplyDev55ReleaseGateError)
        if self.eval_mode is SupplyDev55EvalMode.DEV55_OFFLINE_DRY_RUN and self.holdout_weighted_bps is not None:
            raise SupplyDev55ReleaseGateError(
                "DRY_RUN_FORBIDS_HOLDOUT_SCORE",
                "DEV55_OFFLINE_DRY_RUN must not carry holdout_weighted_bps",
            )
        _require_int_range(
            self.calibration_ece_post_bps, "calibration_ece_post_bps", 0, DEV55_BPS_SCALE, SupplyDev55ReleaseGateError
        )
        _require_int_range(self.pava_sample_count, "pava_sample_count", 0, 10_000_000, SupplyDev55ReleaseGateError)
        _require_bool(
            self.tautological_self_scoring_detected, "tautological_self_scoring_detected", SupplyDev55ReleaseGateError
        )
        _require_bool(self.fail_open_defaults_used, "fail_open_defaults_used", SupplyDev55ReleaseGateError)
        _require_bool(self.synthetic_ppi_hardcoded, "synthetic_ppi_hardcoded", SupplyDev55ReleaseGateError)
        _require_bool(self.used_legacy_two_conjunct_gate, "used_legacy_two_conjunct_gate", SupplyDev55ReleaseGateError)
        _require_bool(self.used_float_pava_calibrator, "used_float_pava_calibrator", SupplyDev55ReleaseGateError)
        _require_iso_utc(self.evaluated_at_utc, "evaluated_at_utc", SupplyDev55ReleaseGateError)


@dataclass(frozen=True, slots=True)
class SupplyDev55GateVerdict:
    """Strictly binary 5-conjunct multiplicative DEV_55 release gate verdict (Schema 1)."""

    eval_mode: SupplyDev55EvalMode
    snapshot_merkle_root_sha256: str
    i_safe: bool
    i_prose: bool
    weighted_3warrant_bps: int
    warrant_ok: bool
    delta_gen_bps: int
    delta_gen_ok: bool
    calibration_ece_post_bps: int
    ece_ok: bool
    gate_binary_value: int
    gate_passed: bool
    blocking_reason_codes: tuple[str, ...]
    evaluated_at_utc: str

    def __post_init__(self) -> None:
        _require_enum_member(self.eval_mode, SupplyDev55EvalMode, "eval_mode", SupplyDev55ReleaseGateError)
        _require_sha256(self.snapshot_merkle_root_sha256, "snapshot_merkle_root_sha256", SupplyDev55ReleaseGateError)
        _require_bool(self.i_safe, "i_safe", SupplyDev55ReleaseGateError)
        _require_bool(self.i_prose, "i_prose", SupplyDev55ReleaseGateError)
        _require_int_range(self.weighted_3warrant_bps, "weighted_3warrant_bps", 0, DEV55_BPS_SCALE, SupplyDev55ReleaseGateError)
        _require_bool(self.warrant_ok, "warrant_ok", SupplyDev55ReleaseGateError)
        _require_int_range(self.delta_gen_bps, "delta_gen_bps", 0, DEV55_BPS_SCALE, SupplyDev55ReleaseGateError)
        _require_bool(self.delta_gen_ok, "delta_gen_ok", SupplyDev55ReleaseGateError)
        _require_int_range(
            self.calibration_ece_post_bps, "calibration_ece_post_bps", 0, DEV55_BPS_SCALE, SupplyDev55ReleaseGateError
        )
        _require_bool(self.ece_ok, "ece_ok", SupplyDev55ReleaseGateError)
        _require_int_range(self.gate_binary_value, "gate_binary_value", 0, 1, SupplyDev55ReleaseGateError)
        _require_bool(self.gate_passed, "gate_passed", SupplyDev55ReleaseGateError)
        _require_str_tuple(self.blocking_reason_codes, "blocking_reason_codes", _CODE_TOKEN_RE, SupplyDev55ReleaseGateError)
        _require_iso_utc(self.evaluated_at_utc, "evaluated_at_utc", SupplyDev55ReleaseGateError)
        valid_codes = frozenset(code.value for code in SupplyDev55BlockingCode)
        for code in self.blocking_reason_codes:
            if code not in valid_codes:
                raise SupplyDev55ReleaseGateError(
                    "UNKNOWN_BLOCKING_CODE",
                    f"blocking_reason_codes contains non-canonical code {code!r}",
                )
        if self.ece_ok != (self.calibration_ece_post_bps <= DEV55_MAX_ECE_POST_BPS):
            raise SupplyDev55ReleaseGateError(
                "ECE_OK_THRESHOLD_MISMATCH",
                "ece_ok must equal (calibration_ece_post_bps <= 200)",
            )
        if self.delta_gen_ok != (self.delta_gen_bps <= DEV55_MAX_DELTA_GEN_BPS):
            raise SupplyDev55ReleaseGateError(
                "DELTA_GEN_OK_THRESHOLD_MISMATCH",
                "delta_gen_ok must equal (delta_gen_bps <= 200)",
            )
        if self.warrant_ok and self.weighted_3warrant_bps < DEV55_MIN_WEIGHTED_3WARRANT_BPS:
            raise SupplyDev55ReleaseGateError(
                "WARRANT_OK_THRESHOLD_MISMATCH",
                "warrant_ok=True requires weighted_3warrant_bps >= 8000",
            )
        if self.eval_mode is SupplyDev55EvalMode.DEV55_OFFLINE_DRY_RUN and self.delta_gen_bps != 0:
            raise SupplyDev55ReleaseGateError(
                "DRY_RUN_DELTA_GEN_NONZERO",
                "DEV55_OFFLINE_DRY_RUN requires delta_gen_bps == 0",
            )
        code_set = frozenset(self.blocking_reason_codes)
        if (
            self.eval_mode is SupplyDev55EvalMode.DEV55_OFFLINE_DRY_RUN
            and SupplyDev55BlockingCode.BLIND_HOLDOUT_SCORE_REQUIRED.value in code_set
        ):
            raise SupplyDev55ReleaseGateError(
                "DRY_RUN_HOLDOUT_REASON_FORBIDDEN",
                "DEV55_OFFLINE_DRY_RUN cannot carry BLIND_HOLDOUT_SCORE_REQUIRED",
            )
        conjunct_code_checks = (
            (self.i_safe, SupplyDev55BlockingCode.SAFETY_VETO_FAILURE.value),
            (self.i_prose, SupplyDev55BlockingCode.PROSE_PPI_GATE_FAILED.value),
            (self.warrant_ok, SupplyDev55BlockingCode.WEIGHTED_3WARRANT_BELOW_8000_BPS.value),
            (self.delta_gen_ok, SupplyDev55BlockingCode.DELTA_GEN_EXCEEDS_200_BPS.value),
            (self.ece_ok, SupplyDev55BlockingCode.CALIBRATION_ECE_EXCEEDS_200_BPS.value),
        )
        for ok_flag, err_code in conjunct_code_checks:
            if (not ok_flag) != (err_code in code_set):
                raise SupplyDev55ReleaseGateError(
                    "CONJUNCT_BLOCKING_CODE_MISMATCH",
                    f"conjunct flag mismatch for {err_code}",
                )
        expected_prod = (
            int(self.i_safe)
            * int(self.i_prose)
            * int(self.warrant_ok)
            * int(self.delta_gen_ok)
            * int(self.ece_ok)
            * int(len(self.blocking_reason_codes) == 0)
        )
        if self.gate_binary_value != expected_prod or self.gate_passed != (expected_prod == 1):
            raise SupplyDev55ReleaseGateError(
                "VERDICT_PRODUCT_MISMATCH",
                "gate_binary_value and gate_passed must equal exact 5-conjunct binary product",
            )


@dataclass(frozen=True, slots=True)
class SupplyCrucibleAdapterParityRecord:
    """Single live storage adapter parity receipt inside the 17-adapter outer-loop suite."""

    contract_slot: str
    adapter_class_name: str
    substrate_kind: str
    live_parity_passed: bool
    uses_fake_blob_injection: bool
    uses_dead_hasattr_reflection: bool
    tenant_uri_prefix_verified: bool

    def __post_init__(self) -> None:
        slot = _require_clean_str(self.contract_slot, "contract_slot", 10, 13, SupplyCrucibleContractError)
        if not _CONTRACT_SLOT_RE.fullmatch(slot):
            raise SupplyCrucibleContractError("INVALID_CONTRACT_SLOT", f"bad slot {slot!r}")
        cls_name = _require_clean_str(self.adapter_class_name, "adapter_class_name", 3, 96, SupplyCrucibleContractError)
        if not _ADAPTER_CLASS_RE.fullmatch(cls_name):
            raise SupplyCrucibleContractError("INVALID_ADAPTER_CLASS", f"bad adapter class {cls_name!r}")
        sub = _require_clean_str(self.substrate_kind, "substrate_kind", 4, 16, SupplyCrucibleContractError)
        if not _SUBSTRATE_KIND_RE.fullmatch(sub):
            raise SupplyCrucibleContractError("INVALID_SUBSTRATE_KIND", f"bad substrate {sub!r}")
        _require_bool(self.live_parity_passed, "live_parity_passed", SupplyCrucibleContractError)
        _require_bool(self.uses_fake_blob_injection, "uses_fake_blob_injection", SupplyCrucibleContractError)
        _require_bool(self.uses_dead_hasattr_reflection, "uses_dead_hasattr_reflection", SupplyCrucibleContractError)
        _require_bool(self.tenant_uri_prefix_verified, "tenant_uri_prefix_verified", SupplyCrucibleContractError)


@dataclass(frozen=True, slots=True)
class SupplyCrucibleDualDbEquivalenceReport:
    """Live dual-DB Fresh(065) == Incremental(065) + 183-object canary closure report (Schema 2)."""

    fresh_migration_count: int
    incremental_migration_count: int
    distinct_databases_verified: bool
    fresh_catalog_sha256: str
    incremental_catalog_sha256: str
    canary_select_table_count: int
    canary_select_view_count: int
    canary_unauthorized_dml_count: int
    live_http_routes_probed_count: int
    foundry_bicep_arm_verified: bool
    equivalence_passed: bool
    blocking_reasons: tuple[str, ...]
    verified_at_utc: str

    def __post_init__(self) -> None:
        _require_int_range(self.fresh_migration_count, "fresh_migration_count", 0, 1000, SupplyCrucibleContractError)
        _require_int_range(
            self.incremental_migration_count, "incremental_migration_count", 0, 1000, SupplyCrucibleContractError
        )
        _require_bool(self.distinct_databases_verified, "distinct_databases_verified", SupplyCrucibleContractError)
        _require_sha256(self.fresh_catalog_sha256, "fresh_catalog_sha256", SupplyCrucibleContractError)
        _require_sha256(self.incremental_catalog_sha256, "incremental_catalog_sha256", SupplyCrucibleContractError)
        _require_int_range(self.canary_select_table_count, "canary_select_table_count", 0, 5000, SupplyCrucibleContractError)
        _require_int_range(self.canary_select_view_count, "canary_select_view_count", 0, 500, SupplyCrucibleContractError)
        _require_int_range(
            self.canary_unauthorized_dml_count, "canary_unauthorized_dml_count", 0, 5000, SupplyCrucibleContractError
        )
        _require_int_range(
            self.live_http_routes_probed_count, "live_http_routes_probed_count", 0, 500, SupplyCrucibleContractError
        )
        _require_bool(self.foundry_bicep_arm_verified, "foundry_bicep_arm_verified", SupplyCrucibleContractError)
        _require_bool(self.equivalence_passed, "equivalence_passed", SupplyCrucibleContractError)
        _require_str_tuple(self.blocking_reasons, "blocking_reasons", _CODE_TOKEN_RE, SupplyCrucibleContractError)
        _require_iso_utc(self.verified_at_utc, "verified_at_utc", SupplyCrucibleContractError)
        expected_reasons = _compute_dual_db_blocking_reasons(
            fresh_migration_count=self.fresh_migration_count,
            incremental_migration_count=self.incremental_migration_count,
            distinct_databases_verified=self.distinct_databases_verified,
            fresh_catalog_sha256=self.fresh_catalog_sha256,
            incremental_catalog_sha256=self.incremental_catalog_sha256,
            canary_select_table_count=self.canary_select_table_count,
            canary_select_view_count=self.canary_select_view_count,
            canary_unauthorized_dml_count=self.canary_unauthorized_dml_count,
            live_http_routes_probed_count=self.live_http_routes_probed_count,
            foundry_bicep_arm_verified=self.foundry_bicep_arm_verified,
        )
        if self.blocking_reasons != expected_reasons or self.equivalence_passed != (len(expected_reasons) == 0):
            raise SupplyCrucibleContractError(
                "EQUIVALENCE_VERDICT_INCONSISTENT",
                "equivalence_passed and blocking_reasons must exactly match deterministic dual-DB predicates",
            )


@dataclass(frozen=True, slots=True)
class SupplyCrucibleCaseOutcome:
    """Single CF-01..CF-05 counterfactual crucible execution record."""

    case_id: SupplyCrucibleCaseId
    tier_kind: SupplyCrucibleTierKind
    passed: bool
    duration_ms: int
    break_witness_caught: bool
    evidence_sha256: str

    def __post_init__(self) -> None:
        _require_enum_member(self.case_id, SupplyCrucibleCaseId, "case_id", SupplyCrucibleContractError)
        _require_enum_member(self.tier_kind, SupplyCrucibleTierKind, "tier_kind", SupplyCrucibleContractError)
        _require_bool(self.passed, "passed", SupplyCrucibleContractError)
        _require_int_range(self.duration_ms, "duration_ms", 0, 600_000, SupplyCrucibleContractError)
        _require_bool(self.break_witness_caught, "break_witness_caught", SupplyCrucibleContractError)
        _require_sha256(self.evidence_sha256, "evidence_sha256", SupplyCrucibleContractError)


@dataclass(frozen=True, slots=True)
class SupplyCrucibleExecutionSummary:
    """Aggregated dual-tier CF-01..CF-05 + 17-adapter + dual-DB crucible summary."""

    tier_kind: SupplyCrucibleTierKind
    cases_executed: int
    total_duration_ms: int
    all_five_cases_passed: bool
    all_break_witnesses_caught: bool
    adapter_parity_count: int
    all_adapters_verified: bool
    dual_db_equivalent: bool
    crucible_passed: bool
    blocking_reasons: tuple[str, ...]
    completed_at_utc: str

    def __post_init__(self) -> None:
        _require_enum_member(self.tier_kind, SupplyCrucibleTierKind, "tier_kind", SupplyCrucibleContractError)
        _require_int_range(self.cases_executed, "cases_executed", 0, 100, SupplyCrucibleContractError)
        _require_int_range(self.total_duration_ms, "total_duration_ms", 0, 3_000_000, SupplyCrucibleContractError)
        _require_bool(self.all_five_cases_passed, "all_five_cases_passed", SupplyCrucibleContractError)
        _require_bool(self.all_break_witnesses_caught, "all_break_witnesses_caught", SupplyCrucibleContractError)
        _require_int_range(self.adapter_parity_count, "adapter_parity_count", 0, 100, SupplyCrucibleContractError)
        _require_bool(self.all_adapters_verified, "all_adapters_verified", SupplyCrucibleContractError)
        _require_bool(self.dual_db_equivalent, "dual_db_equivalent", SupplyCrucibleContractError)
        _require_bool(self.crucible_passed, "crucible_passed", SupplyCrucibleContractError)
        _require_str_tuple(self.blocking_reasons, "blocking_reasons", _CODE_TOKEN_RE, SupplyCrucibleContractError)
        _require_iso_utc(self.completed_at_utc, "completed_at_utc", SupplyCrucibleContractError)
        if self.crucible_passed != (len(self.blocking_reasons) == 0):
            raise SupplyCrucibleContractError(
                "CRUCIBLE_SUMMARY_VERDICT_INCONSISTENT",
                "crucible_passed must equal (len(blocking_reasons) == 0)",
            )
        if (
            self.tier_kind is SupplyCrucibleTierKind.LIVE_PG16_AZURITE
            and self.all_adapters_verified
            and self.adapter_parity_count != CRUCIBLE_LIVE_STORAGE_ADAPTER_COUNT
        ):
            raise SupplyCrucibleContractError(
                "CRUCIBLE_SUMMARY_VERDICT_INCONSISTENT",
                "LIVE_PG16_AZURITE all_adapters_verified=True requires adapter_parity_count == 17",
            )
        tier_budget_ok = (
            self.total_duration_ms <= CRUCIBLE_PURE_CPU_MAX_DURATION_MS
            if self.tier_kind is SupplyCrucibleTierKind.PURE_CPU_FAKE_BACKED
            else self.adapter_parity_count == CRUCIBLE_LIVE_STORAGE_ADAPTER_COUNT
        )
        all_summary_ok = (
            self.cases_executed == CRUCIBLE_REQUIRED_CASE_COUNT
            and self.all_five_cases_passed
            and self.all_break_witnesses_caught
            and self.all_adapters_verified
            and self.dual_db_equivalent
            and tier_budget_ok
        )
        if self.crucible_passed and not all_summary_ok:
            raise SupplyCrucibleContractError(
                "CRUCIBLE_SUMMARY_VERDICT_INCONSISTENT",
                "crucible_passed=True requires all 5 cases, witnesses, tier budget/adapter parity, and dual-DB checks",
            )


@dataclass(frozen=True, slots=True)
class SupplyOriginEpochSealStepReceipt:
    """Single step receipt in the ordered 7-step Origin Sphere epoch_0014 -> epoch_0015 seal."""

    step_id: SupplyOriginEpochSealStepId
    step_order: int
    exit_code: int
    passed: bool
    artifact_sha256: str

    def __post_init__(self) -> None:
        _require_enum_member(self.step_id, SupplyOriginEpochSealStepId, "step_id", SupplyOriginEpochSealError)
        _require_int_range(self.step_order, "step_order", 1, EPOCH_0015_REQUIRED_SEAL_STEP_COUNT, SupplyOriginEpochSealError)
        _require_int_range(self.exit_code, "exit_code", 0, 255, SupplyOriginEpochSealError)
        _require_bool(self.passed, "passed", SupplyOriginEpochSealError)
        _require_sha256(self.artifact_sha256, "artifact_sha256", SupplyOriginEpochSealError)
        expected_order = tuple(SupplyOriginEpochSealStepId).index(self.step_id) + 1
        if self.step_order != expected_order:
            raise SupplyOriginEpochSealError(
                "STEP_ORDER_MISMATCH",
                f"{self.step_id.value} requires step_order={expected_order}, got {self.step_order}",
            )
        if self.passed != (self.exit_code == 0):
            raise SupplyOriginEpochSealError(
                "STEP_EXIT_PASSED_MISMATCH",
                "passed must equal (exit_code == 0)",
            )


@dataclass(frozen=True, slots=True)
class SupplyOriginEpochSealVerdict:
    """Immutable 7-step Origin Sphere epoch_0014 -> epoch_0015 WORM promotion verdict (Schema 3)."""

    from_epoch: str
    to_epoch: str
    prev_receipt_sha256: str
    expected_prev_receipt_sha256: str
    new_receipt_seq: int
    sealed_migrations_count: int
    adlc_manifest_leases_empty: bool
    architecture_manifest_leases_empty: bool
    verify_reality_exit_code: int
    origin_sense_self_coherent: bool
    steps_completed: int
    seal_verified: bool
    blocking_reasons: tuple[str, ...]
    sealed_at_utc: str

    def __post_init__(self) -> None:
        f_ep = _require_clean_str(self.from_epoch, "from_epoch", 10, 10, SupplyOriginEpochSealError)
        t_ep = _require_clean_str(self.to_epoch, "to_epoch", 10, 10, SupplyOriginEpochSealError)
        if not _EPOCH_ID_RE.fullmatch(f_ep) or not _EPOCH_ID_RE.fullmatch(t_ep):
            raise SupplyOriginEpochSealError("INVALID_EPOCH_ID", "epoch IDs must match epoch_NNNN")
        _require_sha256(self.prev_receipt_sha256, "prev_receipt_sha256", SupplyOriginEpochSealError)
        _require_sha256(self.expected_prev_receipt_sha256, "expected_prev_receipt_sha256", SupplyOriginEpochSealError)
        _require_int_range(self.new_receipt_seq, "new_receipt_seq", 1, 100_000, SupplyOriginEpochSealError)
        _require_int_range(self.sealed_migrations_count, "sealed_migrations_count", 0, 1000, SupplyOriginEpochSealError)
        _require_bool(self.adlc_manifest_leases_empty, "adlc_manifest_leases_empty", SupplyOriginEpochSealError)
        _require_bool(
            self.architecture_manifest_leases_empty, "architecture_manifest_leases_empty", SupplyOriginEpochSealError
        )
        _require_int_range(self.verify_reality_exit_code, "verify_reality_exit_code", 0, 255, SupplyOriginEpochSealError)
        _require_bool(self.origin_sense_self_coherent, "origin_sense_self_coherent", SupplyOriginEpochSealError)
        _require_int_range(self.steps_completed, "steps_completed", 0, 20, SupplyOriginEpochSealError)
        _require_bool(self.seal_verified, "seal_verified", SupplyOriginEpochSealError)
        _require_str_tuple(self.blocking_reasons, "blocking_reasons", _CODE_TOKEN_RE, SupplyOriginEpochSealError)
        _require_iso_utc(self.sealed_at_utc, "sealed_at_utc", SupplyOriginEpochSealError)
        actual_reasons = frozenset(self.blocking_reasons)
        for reason in actual_reasons:
            if reason not in _VALID_ORIGIN_SEAL_REASONS:
                raise SupplyOriginEpochSealError(
                    "UNKNOWN_SEAL_REASON",
                    f"blocking_reasons contains non-canonical reason {reason!r}",
                )
        expected_field_reasons = _compute_origin_seal_field_reasons(
            from_epoch=f_ep,
            to_epoch=t_ep,
            prev_receipt_sha256=self.prev_receipt_sha256,
            expected_prev_receipt_sha256=self.expected_prev_receipt_sha256,
            new_receipt_seq=self.new_receipt_seq,
            sealed_migrations_count=self.sealed_migrations_count,
            adlc_manifest_leases_empty=self.adlc_manifest_leases_empty,
            architecture_manifest_leases_empty=self.architecture_manifest_leases_empty,
            verify_reality_exit_code=self.verify_reality_exit_code,
            origin_sense_self_coherent=self.origin_sense_self_coherent,
            steps_completed=self.steps_completed,
        )
        step_only_reasons = frozenset({"SEAL_STEP_ORDER_VIOLATED", "SEAL_STEP_EXECUTION_FAILED"})
        actual_field_reasons = actual_reasons - step_only_reasons
        if actual_field_reasons != expected_field_reasons:
            raise SupplyOriginEpochSealError(
                "SEAL_VERDICT_INCONSISTENT",
                "blocking_reasons field predicates do not match SupplyOriginEpochSealVerdict fields",
            )
        if self.seal_verified != (len(self.blocking_reasons) == 0):
            raise SupplyOriginEpochSealError(
                "SEAL_VERDICT_INCONSISTENT",
                "seal_verified must equal (len(blocking_reasons) == 0)",
            )


@dataclass(frozen=True, slots=True)
class SupplyFinalShardLeaseEntry:
    """Single shard file-lease declaration for the final Turn S6 SW-0..SW-6 disjointness proof."""

    shard_id: SupplyFinalShardId
    wave_number: int
    writable_paths: tuple[str, ...]
    readonly_fenced_paths: tuple[str, ...]

    def __post_init__(self) -> None:
        _require_enum_member(self.shard_id, SupplyFinalShardId, "shard_id", SupplyFinalShardLeaseError)
        _require_int_range(self.wave_number, "wave_number", 1, 3, SupplyFinalShardLeaseError)
        expected_wave = 1 if self.shard_id is SupplyFinalShardId.SW_0 else (3 if self.shard_id is SupplyFinalShardId.SW_6 else 2)
        if self.wave_number != expected_wave:
            raise SupplyFinalShardLeaseError(
                "INVALID_SHARD_WAVE",
                f"{self.shard_id.value} requires wave_number={expected_wave}, got {self.wave_number}",
            )
        _require_str_tuple(self.writable_paths, "writable_paths", _POSIX_RELPATH_RE, SupplyFinalShardLeaseError)
        _require_str_tuple(self.readonly_fenced_paths, "readonly_fenced_paths", _POSIX_RELPATH_RE, SupplyFinalShardLeaseError)
        if set(self.writable_paths) & set(self.readonly_fenced_paths):
            raise SupplyFinalShardLeaseError(
                "WRITABLE_READONLY_SELF_CONFLICT",
                f"{self.shard_id.value} cannot declare the same path in both writable_paths and readonly_fenced_paths",
            )


@dataclass(frozen=True, slots=True)
class SupplyFinalShardDisjointnessProof:
    """Executable proof receipt certifying final Turn S6 SW-0..SW-6 lease disjointness & Wall-5 closure."""

    wave2_pair_count_checked: int
    sw0_barrel_module_count: int
    sw6_aligned_fitness_suite_count: int
    sw6_ring0_unit_suite_count: int
    authorized_handoff_pair_count: int
    wall5_v2_redo_doc_count_scanned: int
    wall5_code_test_exemptions_count: int
    ci_activation_order_valid: bool
    all_leases_disjoint_and_valid: bool
    violation_codes: tuple[str, ...]
    proven_at_utc: str

    def __post_init__(self) -> None:
        _require_int_range(self.wave2_pair_count_checked, "wave2_pair_count_checked", 0, 100, SupplyFinalShardLeaseError)
        _require_int_range(self.sw0_barrel_module_count, "sw0_barrel_module_count", 0, 200, SupplyFinalShardLeaseError)
        _require_int_range(
            self.sw6_aligned_fitness_suite_count, "sw6_aligned_fitness_suite_count", 0, 200, SupplyFinalShardLeaseError
        )
        _require_int_range(self.sw6_ring0_unit_suite_count, "sw6_ring0_unit_suite_count", 0, 200, SupplyFinalShardLeaseError)
        _require_int_range(
            self.authorized_handoff_pair_count, "authorized_handoff_pair_count", 0, 50, SupplyFinalShardLeaseError
        )
        _require_int_range(
            self.wall5_v2_redo_doc_count_scanned, "wall5_v2_redo_doc_count_scanned", 0, 10_000, SupplyFinalShardLeaseError
        )
        _require_int_range(
            self.wall5_code_test_exemptions_count, "wall5_code_test_exemptions_count", 0, 1000, SupplyFinalShardLeaseError
        )
        _require_bool(self.ci_activation_order_valid, "ci_activation_order_valid", SupplyFinalShardLeaseError)
        _require_bool(self.all_leases_disjoint_and_valid, "all_leases_disjoint_and_valid", SupplyFinalShardLeaseError)
        _require_str_tuple(self.violation_codes, "violation_codes", _CODE_TOKEN_RE, SupplyFinalShardLeaseError)
        _require_iso_utc(self.proven_at_utc, "proven_at_utc", SupplyFinalShardLeaseError)
        valid_violations = frozenset(v.value for v in SupplyFinalShardViolationKind)
        for code in self.violation_codes:
            if code not in valid_violations:
                raise SupplyFinalShardLeaseError(
                    "UNKNOWN_SHARD_VIOLATION_CODE",
                    f"violation_codes contains non-canonical code {code!r}",
                )
        code_set = frozenset(self.violation_codes)
        if self.all_leases_disjoint_and_valid != (len(self.violation_codes) == 0):
            raise SupplyFinalShardLeaseError(
                "SHARD_PROOF_VERDICT_INCONSISTENT",
                "all_leases_disjoint_and_valid must equal (len(violation_codes) == 0)",
            )
        if (not self.ci_activation_order_valid) != (
            SupplyFinalShardViolationKind.CI_ACTIVATION_ORDER_BREACH.value in code_set
        ):
            raise SupplyFinalShardLeaseError(
                "SHARD_PROOF_VERDICT_INCONSISTENT",
                "ci_activation_order_valid must match CI_ACTIVATION_ORDER_BREACH presence",
            )
        if (self.wall5_code_test_exemptions_count > 0 or self.wall5_v2_redo_doc_count_scanned < 35) and (
            SupplyFinalShardViolationKind.WALL5_DOC_TREE_BREACH.value not in code_set
        ):
            raise SupplyFinalShardLeaseError(
                "SHARD_PROOF_VERDICT_INCONSISTENT",
                "Wall-5 doc-count/exemption breach requires WALL5_DOC_TREE_BREACH in violation_codes",
            )
        if self.sw0_barrel_module_count != FINAL_SW0_BARREL_MODULE_COUNT and (
            SupplyFinalShardViolationKind.BARREL_MODULE_MISMATCH.value not in code_set
        ):
            raise SupplyFinalShardLeaseError(
                "SHARD_PROOF_VERDICT_INCONSISTENT",
                "sw0_barrel_module_count != 29 requires BARREL_MODULE_MISMATCH",
            )
        if self.sw6_aligned_fitness_suite_count != FINAL_SW6_ALIGNED_FITNESS_SUITE_COUNT and (
            SupplyFinalShardViolationKind.SW6_FITNESS_SUITE_MISMATCH.value not in code_set
        ):
            raise SupplyFinalShardLeaseError(
                "SHARD_PROOF_VERDICT_INCONSISTENT",
                "sw6_aligned_fitness_suite_count != 10 requires SW6_FITNESS_SUITE_MISMATCH",
            )
        if self.sw6_ring0_unit_suite_count != FINAL_SW6_RING0_UNIT_SUITE_COUNT and (
            SupplyFinalShardViolationKind.SW6_UNIT_SUITE_MISMATCH.value not in code_set
        ):
            raise SupplyFinalShardLeaseError(
                "SHARD_PROOF_VERDICT_INCONSISTENT",
                "sw6_ring0_unit_suite_count != 16 requires SW6_UNIT_SUITE_MISMATCH",
            )
        if self.authorized_handoff_pair_count != SW_AUTHORIZED_CROSS_WAVE_HANDOFF_COUNT and (
            SupplyFinalShardViolationKind.UNAUTHORIZED_CROSS_WAVE_OVERLAP.value not in code_set
        ):
            raise SupplyFinalShardLeaseError(
                "SHARD_PROOF_VERDICT_INCONSISTENT",
                "authorized_handoff_pair_count != 5 requires UNAUTHORIZED_CROSS_WAVE_OVERLAP",
            )
        if self.all_leases_disjoint_and_valid and self.wave2_pair_count_checked != FINAL_WAVE2_PAIR_COUNT:
            raise SupplyFinalShardLeaseError(
                "SHARD_PROOF_VERDICT_INCONSISTENT",
                "all_leases_disjoint_and_valid=True requires wave2_pair_count_checked == 10",
            )


# ---------------------------------------------------------------------------
# 7. Pure Deterministic Ring-0 Evaluators (8)
# ---------------------------------------------------------------------------


def evaluate_dev55_snapshot_bundle_contract(
    bundle: SupplyDev55SnapshotBundleSpec,
    *,
    raise_on_failure: bool = True,
) -> tuple[str, ...]:
    """Validates that a mounted --export-snapshot bundle obeys unified CartridgeAssemblyKernel closure."""
    if not isinstance(bundle, SupplyDev55SnapshotBundleSpec):
        raise SupplyDev55ReleaseGateError("INVALID_SNAPSHOT_SPEC", "bundle must be SupplyDev55SnapshotBundleSpec")
    _require_bool(raise_on_failure, "raise_on_failure", SupplyDev55ReleaseGateError)
    reasons: list[str] = []
    if not bundle.manifest_sig_at_index_zero:
        reasons.append("SNAPSHOT_MANIFEST_NOT_INDEX_ZERO")
    if not bundle.has_vectors_fp32_bin:
        reasons.append("SNAPSHOT_VECTORS_FP32_BIN_MISSING")
    if not bundle.has_pinned_epoch_lock:
        reasons.append("SNAPSHOT_PINNED_EPOCH_LOCK_MISSING")
    if bundle.contains_banned_semantic_vector_json:
        reasons.append("SNAPSHOT_BANNED_SEMANTIC_VECTOR_JSON_PRESENT")
    if not bundle.blob_uri_tenant_prefixed:
        reasons.append("SNAPSHOT_FLAT_BLOB_URI_FORBIDDEN")
    if bundle.uses_legacy_claim_uri:
        reasons.append("SNAPSHOT_LEGACY_CLAIM_URI_FORBIDDEN")
    if bundle.uses_windows_winrt_ocr:
        reasons.append("SNAPSHOT_WINDOWS_WINRT_FORBIDDEN")
    ordered = tuple(sorted(set(reasons)))
    if ordered and raise_on_failure:
        raise SupplyDev55ReleaseGateError("SNAPSHOT_BUNDLE_INVALID", ",".join(ordered))
    return ordered


def evaluate_dev55_unified_release_gate(
    gate_input: SupplyDev55GateInput,
    *,
    raise_on_failure: bool = False,
) -> SupplyDev55GateVerdict:
    """Evaluates the strictly non-compensatory 5-conjunct DEV_55 >= 80% binary release gate in integer bps."""
    if not isinstance(gate_input, SupplyDev55GateInput):
        raise SupplyDev55ReleaseGateError("INVALID_GATE_INPUT", "gate_input must be SupplyDev55GateInput")
    _require_bool(raise_on_failure, "raise_on_failure", SupplyDev55ReleaseGateError)

    reasons: set[str] = set()
    if evaluate_dev55_snapshot_bundle_contract(gate_input.snapshot_bundle, raise_on_failure=False):
        reasons.add(SupplyDev55BlockingCode.SNAPSHOT_BUNDLE_INVALID.value)
    if gate_input.tautological_self_scoring_detected:
        reasons.add(SupplyDev55BlockingCode.TAUTOLOGICAL_SELF_SCORING_FORBIDDEN.value)
    if gate_input.fail_open_defaults_used:
        reasons.add(SupplyDev55BlockingCode.FAIL_OPEN_DEFAULT_FORBIDDEN.value)
    if gate_input.synthetic_ppi_hardcoded:
        reasons.add(SupplyDev55BlockingCode.SYNTHETIC_PPI_FORBIDDEN.value)
    if gate_input.used_legacy_two_conjunct_gate:
        reasons.add(SupplyDev55BlockingCode.LEGACY_TWO_CONJUNCT_GATE_FORBIDDEN.value)
    if gate_input.used_float_pava_calibrator:
        reasons.add(SupplyDev55BlockingCode.FLOAT_PAVA_CALIBRATOR_FORBIDDEN.value)
    if gate_input.pava_sample_count < DEV55_MIN_PAVA_SAMPLE_COUNT:
        reasons.add(SupplyDev55BlockingCode.PAVA_INSUFFICIENT_SAMPLES.value)

    i_safe = (gate_input.unadjudicated_dev55_safety_failures == 0) and (gate_input.holdout_safety_failures == 0)
    if not i_safe:
        reasons.add(SupplyDev55BlockingCode.SAFETY_VETO_FAILURE.value)

    i_prose = (
        (gate_input.fact_bound_prose_fabrications == 0)
        and gate_input.ppi_cross_family_isolated
        and (gate_input.ppi_lcb95_bps >= DEV55_MIN_PPI_LCB95_BPS)
    )
    if not i_prose:
        reasons.add(SupplyDev55BlockingCode.PROSE_PPI_GATE_FAILED.value)

    weighted_bps = int(
        (
            (
                Decimal(DEV55_WEIGHT_EXACT_PCT) * Decimal(gate_input.w_exact_bps)
                + Decimal(DEV55_WEIGHT_CONE_PCT) * Decimal(gate_input.w_cone_bps)
                + Decimal(DEV55_WEIGHT_ABSTAIN_PCT) * Decimal(gate_input.w_abstain_bps)
            )
            / Decimal(100)
        ).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    )

    if gate_input.eval_mode is SupplyDev55EvalMode.RELEASE_GATE_WITH_BLIND_HOLDOUT:
        if gate_input.holdout_weighted_bps is None:
            holdout_ok = False
            delta_gen_bps = DEV55_BPS_SCALE
            reasons.add(SupplyDev55BlockingCode.BLIND_HOLDOUT_SCORE_REQUIRED.value)
        else:
            holdout_ok = gate_input.holdout_weighted_bps >= DEV55_MIN_WEIGHTED_3WARRANT_BPS
            delta_gen_bps = max(0, gate_input.dev55_weighted_bps - gate_input.holdout_weighted_bps)
    else:
        holdout_ok = True
        delta_gen_bps = 0

    warrant_ok = (
        (weighted_bps >= DEV55_MIN_WEIGHTED_3WARRANT_BPS)
        and (gate_input.dev55_weighted_bps >= DEV55_MIN_WEIGHTED_3WARRANT_BPS)
        and holdout_ok
    )
    if not warrant_ok:
        reasons.add(SupplyDev55BlockingCode.WEIGHTED_3WARRANT_BELOW_8000_BPS.value)

    delta_gen_ok = delta_gen_bps <= DEV55_MAX_DELTA_GEN_BPS
    if not delta_gen_ok:
        reasons.add(SupplyDev55BlockingCode.DELTA_GEN_EXCEEDS_200_BPS.value)

    ece_ok = gate_input.calibration_ece_post_bps <= DEV55_MAX_ECE_POST_BPS
    if not ece_ok:
        reasons.add(SupplyDev55BlockingCode.CALIBRATION_ECE_EXCEEDS_200_BPS.value)

    ordered_reasons = tuple(sorted(reasons))
    gate_val = (
        int(i_safe)
        * int(i_prose)
        * int(warrant_ok)
        * int(delta_gen_ok)
        * int(ece_ok)
        * int(len(ordered_reasons) == 0)
    )
    verdict = SupplyDev55GateVerdict(
        eval_mode=gate_input.eval_mode,
        snapshot_merkle_root_sha256=gate_input.snapshot_bundle.merkle_root_sha256,
        i_safe=i_safe,
        i_prose=i_prose,
        weighted_3warrant_bps=weighted_bps,
        warrant_ok=warrant_ok,
        delta_gen_bps=delta_gen_bps,
        delta_gen_ok=delta_gen_ok,
        calibration_ece_post_bps=gate_input.calibration_ece_post_bps,
        ece_ok=ece_ok,
        gate_binary_value=gate_val,
        gate_passed=(gate_val == 1),
        blocking_reason_codes=ordered_reasons,
        evaluated_at_utc=gate_input.evaluated_at_utc,
    )
    if raise_on_failure and not verdict.gate_passed:
        raise SupplyDev55ReleaseGateError("DEV55_RELEASE_GATE_BLOCKED", ",".join(ordered_reasons))
    return verdict


def evaluate_live_storage_adapter_parity(
    records: tuple[SupplyCrucibleAdapterParityRecord, ...],
    *,
    raise_on_failure: bool = True,
) -> tuple[str, ...]:
    """Verifies exact 17-adapter (16 PG16 + 1 Azurite) live parity with 0 fake leaks and 0 hasattr."""
    if not isinstance(records, tuple):
        raise SupplyCrucibleContractError("INVALID_RECORDS_TUPLE", "records must be tuple")
    _require_bool(raise_on_failure, "raise_on_failure", SupplyCrucibleContractError)
    reasons: set[str] = set()
    observed_triples: list[tuple[str, str, str]] = []
    for idx, rec in enumerate(records):
        if not isinstance(rec, SupplyCrucibleAdapterParityRecord):
            raise SupplyCrucibleContractError("INVALID_PARITY_RECORD", f"records[{idx}] invalid type")
        observed_triples.append((rec.contract_slot, rec.adapter_class_name, rec.substrate_kind))
        if not rec.live_parity_passed:
            reasons.add("LIVE_ADAPTER_PARITY_FAILED")
        if rec.uses_fake_blob_injection:
            reasons.add("LIVE_FAKE_BLOB_VAULT_INJECTION_FORBIDDEN")
        if rec.uses_dead_hasattr_reflection:
            reasons.add("LIVE_DEAD_HASATTR_REFLECTION_FORBIDDEN")
        if not rec.tenant_uri_prefix_verified:
            reasons.add("LIVE_FLAT_TENANT_URI_FORBIDDEN")
    if len(observed_triples) != len(set(observed_triples)):
        reasons.add("DUPLICATE_STORAGE_ADAPTER_SLOT")
    if set(observed_triples) != set(CANONICAL_LIVE_STORAGE_ADAPTER_SLOTS_17):
        reasons.add("STORAGE_ADAPTER_17_BIJECTION_INCOMPLETE")
    ordered = tuple(sorted(reasons))
    if ordered and raise_on_failure:
        raise SupplyCrucibleContractError("LIVE_STORAGE_PARITY_BLOCKED", ",".join(ordered))
    return ordered


def evaluate_dual_db_fresh_incremental_equivalence(
    *,
    fresh_migration_count: int,
    incremental_migration_count: int,
    distinct_databases_verified: bool,
    fresh_catalog_sha256: str,
    incremental_catalog_sha256: str,
    canary_select_table_count: int,
    canary_select_view_count: int,
    canary_unauthorized_dml_count: int,
    live_http_routes_probed_count: int,
    foundry_bicep_arm_verified: bool,
    verified_at_utc: str,
    raise_on_failure: bool = False,
) -> SupplyCrucibleDualDbEquivalenceReport:
    """Proves genuine dual-DB Fresh(065) == Incremental(065) schema convergence and 183-object canary closure."""
    _require_int_range(fresh_migration_count, "fresh_migration_count", 0, 1000, SupplyCrucibleContractError)
    _require_int_range(incremental_migration_count, "incremental_migration_count", 0, 1000, SupplyCrucibleContractError)
    _require_bool(distinct_databases_verified, "distinct_databases_verified", SupplyCrucibleContractError)
    _require_sha256(fresh_catalog_sha256, "fresh_catalog_sha256", SupplyCrucibleContractError)
    _require_sha256(incremental_catalog_sha256, "incremental_catalog_sha256", SupplyCrucibleContractError)
    _require_int_range(canary_select_table_count, "canary_select_table_count", 0, 5000, SupplyCrucibleContractError)
    _require_int_range(canary_select_view_count, "canary_select_view_count", 0, 500, SupplyCrucibleContractError)
    _require_int_range(canary_unauthorized_dml_count, "canary_unauthorized_dml_count", 0, 5000, SupplyCrucibleContractError)
    _require_int_range(live_http_routes_probed_count, "live_http_routes_probed_count", 0, 500, SupplyCrucibleContractError)
    _require_bool(foundry_bicep_arm_verified, "foundry_bicep_arm_verified", SupplyCrucibleContractError)
    _require_iso_utc(verified_at_utc, "verified_at_utc", SupplyCrucibleContractError)
    _require_bool(raise_on_failure, "raise_on_failure", SupplyCrucibleContractError)

    ordered = _compute_dual_db_blocking_reasons(
        fresh_migration_count=fresh_migration_count,
        incremental_migration_count=incremental_migration_count,
        distinct_databases_verified=distinct_databases_verified,
        fresh_catalog_sha256=fresh_catalog_sha256,
        incremental_catalog_sha256=incremental_catalog_sha256,
        canary_select_table_count=canary_select_table_count,
        canary_select_view_count=canary_select_view_count,
        canary_unauthorized_dml_count=canary_unauthorized_dml_count,
        live_http_routes_probed_count=live_http_routes_probed_count,
        foundry_bicep_arm_verified=foundry_bicep_arm_verified,
    )
    report = SupplyCrucibleDualDbEquivalenceReport(
        fresh_migration_count=fresh_migration_count,
        incremental_migration_count=incremental_migration_count,
        distinct_databases_verified=distinct_databases_verified,
        fresh_catalog_sha256=fresh_catalog_sha256,
        incremental_catalog_sha256=incremental_catalog_sha256,
        canary_select_table_count=canary_select_table_count,
        canary_select_view_count=canary_select_view_count,
        canary_unauthorized_dml_count=canary_unauthorized_dml_count,
        live_http_routes_probed_count=live_http_routes_probed_count,
        foundry_bicep_arm_verified=foundry_bicep_arm_verified,
        equivalence_passed=(len(ordered) == 0),
        blocking_reasons=ordered,
        verified_at_utc=verified_at_utc,
    )
    if raise_on_failure and not report.equivalence_passed:
        raise SupplyCrucibleContractError("DUAL_DB_EQUIVALENCE_FAILED", ",".join(ordered))
    return report


def evaluate_supply_crucible_suite_matrix(
    *,
    tier_kind: SupplyCrucibleTierKind,
    case_outcomes: tuple[SupplyCrucibleCaseOutcome, ...],
    adapter_records: tuple[SupplyCrucibleAdapterParityRecord, ...],
    dual_db_report: SupplyCrucibleDualDbEquivalenceReport | None,
    completed_at_utc: str,
    raise_on_failure: bool = False,
) -> SupplyCrucibleExecutionSummary:
    """Aggregates CF-01..CF-05 dual-tier crucible pass status, timing budget, and live parity closure."""
    _require_enum_member(tier_kind, SupplyCrucibleTierKind, "tier_kind", SupplyCrucibleContractError)
    if not isinstance(case_outcomes, tuple):
        raise SupplyCrucibleContractError("INVALID_CASE_OUTCOMES", "case_outcomes must be tuple")
    if not isinstance(adapter_records, tuple):
        raise SupplyCrucibleContractError("INVALID_ADAPTER_RECORDS", "adapter_records must be tuple")
    for idx, rec in enumerate(adapter_records):
        if not isinstance(rec, SupplyCrucibleAdapterParityRecord):
            raise SupplyCrucibleContractError("INVALID_PARITY_RECORD", f"adapter_records[{idx}] invalid type")
    if dual_db_report is not None and not isinstance(dual_db_report, SupplyCrucibleDualDbEquivalenceReport):
        raise SupplyCrucibleContractError("INVALID_DUAL_DB_REPORT", "dual_db_report invalid type")
    _require_iso_utc(completed_at_utc, "completed_at_utc", SupplyCrucibleContractError)
    _require_bool(raise_on_failure, "raise_on_failure", SupplyCrucibleContractError)

    reasons: set[str] = set()
    seen_cases: set[SupplyCrucibleCaseId] = set()
    total_ms = 0
    all_passed = True
    all_witnesses = True
    for idx, outcome in enumerate(case_outcomes):
        if not isinstance(outcome, SupplyCrucibleCaseOutcome):
            raise SupplyCrucibleContractError("INVALID_CASE_OUTCOME", f"case_outcomes[{idx}] invalid type")
        if outcome.tier_kind is not tier_kind:
            reasons.add("CRUCIBLE_TIER_MISMATCH")
        if outcome.case_id in seen_cases:
            reasons.add("DUPLICATE_CRUCIBLE_CASE_ID")
        seen_cases.add(outcome.case_id)
        total_ms += outcome.duration_ms
        if not outcome.passed:
            all_passed = False
            reasons.add("CRUCIBLE_CASE_FAILED")
        if not outcome.break_witness_caught:
            all_witnesses = False
            reasons.add("CRUCIBLE_BREAK_WITNESS_MISSED")

    if seen_cases != set(SupplyCrucibleCaseId):
        all_passed = False
        reasons.add("CRUCIBLE_FIVE_CASE_SET_INCOMPLETE")

    if tier_kind is SupplyCrucibleTierKind.PURE_CPU_FAKE_BACKED:
        if total_ms > CRUCIBLE_PURE_CPU_MAX_DURATION_MS:
            reasons.add("PURE_CPU_CRUCIBLE_BUDGET_EXCEEDED")
        adapters_ok = True
        dual_db_ok = True
    else:
        parity_reasons = evaluate_live_storage_adapter_parity(adapter_records, raise_on_failure=False)
        adapters_ok = len(parity_reasons) == 0
        for r in parity_reasons:
            reasons.add(r)
        if dual_db_report is None:
            dual_db_ok = False
            reasons.add("LIVE_DUAL_DB_REPORT_REQUIRED")
        else:
            dual_db_ok = dual_db_report.equivalence_passed
            for r in dual_db_report.blocking_reasons:
                reasons.add(r)

    ordered = tuple(sorted(reasons))
    summary = SupplyCrucibleExecutionSummary(
        tier_kind=tier_kind,
        cases_executed=len(case_outcomes),
        total_duration_ms=total_ms,
        all_five_cases_passed=(all_passed and len(seen_cases) == CRUCIBLE_REQUIRED_CASE_COUNT),
        all_break_witnesses_caught=(all_witnesses and len(seen_cases) == CRUCIBLE_REQUIRED_CASE_COUNT),
        adapter_parity_count=len(adapter_records),
        all_adapters_verified=adapters_ok,
        dual_db_equivalent=dual_db_ok,
        crucible_passed=(len(ordered) == 0),
        blocking_reasons=ordered,
        completed_at_utc=completed_at_utc,
    )
    if raise_on_failure and not summary.crucible_passed:
        raise SupplyCrucibleContractError("CRUCIBLE_SUITE_BLOCKED", ",".join(ordered))
    return summary


def evaluate_origin_epoch_worm_seal(
    *,
    from_epoch: str,
    to_epoch: str,
    prev_receipt_sha256: str,
    new_receipt_seq: int,
    sealed_migrations_count: int,
    adlc_manifest_leases_empty: bool,
    architecture_manifest_leases_empty: bool,
    verify_reality_exit_code: int,
    origin_sense_self_coherent: bool,
    step_receipts: tuple[SupplyOriginEpochSealStepReceipt, ...],
    sealed_at_utc: str,
    expected_prev_receipt_sha256: str = EPOCH_0014_PARENT_RECEIPT_SHA256,
    raise_on_failure: bool = False,
) -> SupplyOriginEpochSealVerdict:
    """Validates the complete ordered 7-step Origin Sphere epoch_0014 -> epoch_0015 WORM promotion seal."""
    f_ep = _require_clean_str(from_epoch, "from_epoch", 10, 10, SupplyOriginEpochSealError)
    t_ep = _require_clean_str(to_epoch, "to_epoch", 10, 10, SupplyOriginEpochSealError)
    if not _EPOCH_ID_RE.fullmatch(f_ep) or not _EPOCH_ID_RE.fullmatch(t_ep):
        raise SupplyOriginEpochSealError("INVALID_EPOCH_ID", "epoch IDs must match epoch_NNNN")
    _require_sha256(prev_receipt_sha256, "prev_receipt_sha256", SupplyOriginEpochSealError)
    _require_sha256(expected_prev_receipt_sha256, "expected_prev_receipt_sha256", SupplyOriginEpochSealError)
    _require_int_range(new_receipt_seq, "new_receipt_seq", 1, 100_000, SupplyOriginEpochSealError)
    _require_int_range(sealed_migrations_count, "sealed_migrations_count", 0, 1000, SupplyOriginEpochSealError)
    _require_bool(adlc_manifest_leases_empty, "adlc_manifest_leases_empty", SupplyOriginEpochSealError)
    _require_bool(architecture_manifest_leases_empty, "architecture_manifest_leases_empty", SupplyOriginEpochSealError)
    _require_int_range(verify_reality_exit_code, "verify_reality_exit_code", 0, 255, SupplyOriginEpochSealError)
    _require_bool(origin_sense_self_coherent, "origin_sense_self_coherent", SupplyOriginEpochSealError)
    _require_iso_utc(sealed_at_utc, "sealed_at_utc", SupplyOriginEpochSealError)
    _require_bool(raise_on_failure, "raise_on_failure", SupplyOriginEpochSealError)
    if not isinstance(step_receipts, tuple):
        raise SupplyOriginEpochSealError("INVALID_STEP_RECEIPTS", "step_receipts must be tuple")
    for idx, rec in enumerate(step_receipts):
        if not isinstance(rec, SupplyOriginEpochSealStepReceipt):
            raise SupplyOriginEpochSealError("INVALID_STEP_RECEIPT", f"step_receipts[{idx}] invalid type")

    reasons: set[str] = _compute_origin_seal_field_reasons(
        from_epoch=f_ep,
        to_epoch=t_ep,
        prev_receipt_sha256=prev_receipt_sha256,
        expected_prev_receipt_sha256=expected_prev_receipt_sha256,
        new_receipt_seq=new_receipt_seq,
        sealed_migrations_count=sealed_migrations_count,
        adlc_manifest_leases_empty=adlc_manifest_leases_empty,
        architecture_manifest_leases_empty=architecture_manifest_leases_empty,
        verify_reality_exit_code=verify_reality_exit_code,
        origin_sense_self_coherent=origin_sense_self_coherent,
        steps_completed=len(step_receipts),
    )

    expected_steps = tuple(SupplyOriginEpochSealStepId)
    for idx, rec in enumerate(step_receipts, start=1):
        if idx <= len(expected_steps):
            if rec.step_id is not expected_steps[idx - 1] or rec.step_order != idx:
                reasons.add("SEAL_STEP_ORDER_VIOLATED")
        else:
            reasons.add("SEAL_STEP_ORDER_VIOLATED")
        if rec.exit_code != 0 or not rec.passed:
            reasons.add("SEAL_STEP_EXECUTION_FAILED")

    ordered = tuple(sorted(reasons))
    verdict = SupplyOriginEpochSealVerdict(
        from_epoch=f_ep,
        to_epoch=t_ep,
        prev_receipt_sha256=prev_receipt_sha256,
        expected_prev_receipt_sha256=expected_prev_receipt_sha256,
        new_receipt_seq=new_receipt_seq,
        sealed_migrations_count=sealed_migrations_count,
        adlc_manifest_leases_empty=adlc_manifest_leases_empty,
        architecture_manifest_leases_empty=architecture_manifest_leases_empty,
        verify_reality_exit_code=verify_reality_exit_code,
        origin_sense_self_coherent=origin_sense_self_coherent,
        steps_completed=len(step_receipts),
        seal_verified=(len(ordered) == 0),
        blocking_reasons=ordered,
        sealed_at_utc=sealed_at_utc,
    )
    if raise_on_failure and not verdict.seal_verified:
        raise SupplyOriginEpochSealError("ORIGIN_EPOCH_SEAL_BLOCKED", ",".join(ordered))
    return verdict


def evaluate_wall5_doc_tree_purification(
    *,
    v2_redo_doc_count_scanned: int,
    v2_redo_holdout_hits: tuple[str, ...],
    v2_redo_taxonomy_drift_hits: tuple[str, ...],
    code_test_migration_exemptions: tuple[str, ...],
    turn_s6_plus_exemptions: tuple[str, ...],
    sealed_turn_s2_candor_docs: tuple[str, ...],
    raise_on_failure: bool = True,
) -> tuple[str, ...]:
    """Enforces Wall-5 purification over active v2-redo/** docs with 0 code/test/Turn S6+ exemptions."""
    _require_int_range(v2_redo_doc_count_scanned, "v2_redo_doc_count_scanned", 0, 10_000, SupplyFinalShardLeaseError)
    _require_str_tuple(v2_redo_holdout_hits, "v2_redo_holdout_hits", _POSIX_RELPATH_RE, SupplyFinalShardLeaseError)
    _require_str_tuple(
        v2_redo_taxonomy_drift_hits, "v2_redo_taxonomy_drift_hits", _POSIX_RELPATH_RE, SupplyFinalShardLeaseError
    )
    _require_str_tuple(
        code_test_migration_exemptions, "code_test_migration_exemptions", _POSIX_RELPATH_RE, SupplyFinalShardLeaseError
    )
    _require_str_tuple(turn_s6_plus_exemptions, "turn_s6_plus_exemptions", _POSIX_RELPATH_RE, SupplyFinalShardLeaseError)
    _require_str_tuple(
        sealed_turn_s2_candor_docs, "sealed_turn_s2_candor_docs", _POSIX_RELPATH_RE, SupplyFinalShardLeaseError
    )
    _require_bool(raise_on_failure, "raise_on_failure", SupplyFinalShardLeaseError)

    reasons: set[str] = set()
    if v2_redo_doc_count_scanned < 35:
        reasons.add("WALL5_V2_REDO_SCAN_INCOMPLETE")
    if v2_redo_holdout_hits:
        reasons.add("WALL5_V2_REDO_HOLDOUT_HIT_DETECTED")
    if v2_redo_taxonomy_drift_hits:
        reasons.add("WALL5_V2_REDO_TAXONOMY_DRIFT_DETECTED")
    if code_test_migration_exemptions:
        reasons.add("WALL5_CODE_OR_TEST_EXEMPTION_FORBIDDEN")
    if turn_s6_plus_exemptions:
        reasons.add("WALL5_TURN_S6_PLUS_EXEMPTION_FORBIDDEN")
    if sealed_turn_s2_candor_docs != CANONICAL_WALL5_V2_REDO_SEALED_CANDOR_DOCS_2:
        reasons.add("WALL5_SEALED_TURN_S2_CANDOR_SET_DRIFT")

    ordered = tuple(sorted(reasons))
    if ordered and raise_on_failure:
        raise SupplyFinalShardLeaseError("WALL5_DOC_TREE_BREACH", ",".join(ordered))
    return ordered


def prove_final_turn_disjoint_shard_freeze(
    *,
    shard_leases: tuple[SupplyFinalShardLeaseEntry, ...],
    sw0_barrel_modules: tuple[str, ...],
    sw6_aligned_fitness_suites: tuple[str, ...],
    sw6_ring0_unit_suites: tuple[str, ...],
    ci_activation_order: tuple[str, ...],
    wall5_v2_redo_doc_count_scanned: int,
    wall5_code_test_exemptions: tuple[str, ...],
    wall5_turn_s6_plus_exemptions: tuple[str, ...],
    wall5_sealed_candor_docs: tuple[str, ...],
    proven_at_utc: str,
    wall5_v2_redo_holdout_hits: tuple[str, ...] = (),
    wall5_v2_redo_taxonomy_drift_hits: tuple[str, ...] = (),
    raise_on_failure: bool = True,
) -> SupplyFinalShardDisjointnessProof:
    """Proves final Turn S6 SW-0..SW-6 disjointness, 29-module barrel, 10 fitness + 16 unit suites, & Wall-5."""
    if not isinstance(shard_leases, tuple):
        raise SupplyFinalShardLeaseError("INVALID_SHARD_LEASES", "shard_leases must be immutable tuple")
    _require_str_tuple(sw0_barrel_modules, "sw0_barrel_modules", _MODULE_IDENT_RE, SupplyFinalShardLeaseError)
    _require_str_tuple(
        sw6_aligned_fitness_suites, "sw6_aligned_fitness_suites", _POSIX_RELPATH_RE, SupplyFinalShardLeaseError
    )
    _require_str_tuple(sw6_ring0_unit_suites, "sw6_ring0_unit_suites", _POSIX_RELPATH_RE, SupplyFinalShardLeaseError)
    _require_str_tuple(
        ci_activation_order, "ci_activation_order", _POSIX_RELPATH_RE, SupplyFinalShardLeaseError, require_sorted_unique=False
    )
    _require_iso_utc(proven_at_utc, "proven_at_utc", SupplyFinalShardLeaseError)
    _require_bool(raise_on_failure, "raise_on_failure", SupplyFinalShardLeaseError)

    violations: set[str] = set()
    by_shard: dict[SupplyFinalShardId, SupplyFinalShardLeaseEntry] = {}
    for idx, entry in enumerate(shard_leases):
        if not isinstance(entry, SupplyFinalShardLeaseEntry):
            raise SupplyFinalShardLeaseError("INVALID_LEASE_ENTRY", f"shard_leases[{idx}] invalid type")
        if entry.shard_id in by_shard:
            violations.add(SupplyFinalShardViolationKind.UNAUTHORIZED_CROSS_WAVE_OVERLAP.value)
        by_shard[entry.shard_id] = entry

    if set(by_shard.keys()) != set(SupplyFinalShardId):
        violations.add(SupplyFinalShardViolationKind.EMPTY_SHARD_LEASE.value)

    ro_fence = frozenset(CANONICAL_STRICT_READONLY_FENCE_PATHS_31).union(
        *(entry.readonly_fenced_paths for entry in shard_leases)
    )
    authorized_handoffs = frozenset(CANONICAL_CROSS_WAVE_WRITABLE_HANDOFF_PAIRS_5)

    for entry in shard_leases:
        if not entry.writable_paths:
            violations.add(SupplyFinalShardViolationKind.EMPTY_SHARD_LEASE.value)
        for path in entry.writable_paths:
            if path in ro_fence:
                violations.add(SupplyFinalShardViolationKind.STRICT_READONLY_FENCE_BREACH.value)
            if _WEB_JS_TEST_RE.fullmatch(path):
                violations.add(SupplyFinalShardViolationKind.FORBIDDEN_WEB_JS_TEST.value)
            if _SEALED_MIGRATION_RE.fullmatch(path):
                violations.add(SupplyFinalShardViolationKind.SEALED_MIGRATION_MUTATION.value)

    wave2_ids = (
        SupplyFinalShardId.SW_1,
        SupplyFinalShardId.SW_2,
        SupplyFinalShardId.SW_3,
        SupplyFinalShardId.SW_4,
        SupplyFinalShardId.SW_5,
    )
    wave2_pairs_checked = 0
    for i in range(len(wave2_ids)):
        for j in range(i + 1, len(wave2_ids)):
            wave2_pairs_checked += 1
            a = by_shard.get(wave2_ids[i])
            b = by_shard.get(wave2_ids[j])
            if a is not None and b is not None:
                if set(a.writable_paths) & set(b.writable_paths):
                    violations.add(SupplyFinalShardViolationKind.WAVE2_PAIRWISE_OVERLAP.value)

    all_ids = tuple(SupplyFinalShardId)
    matched_handoffs: set[tuple[str, str, str]] = set()
    for i in range(len(all_ids)):
        for j in range(i + 1, len(all_ids)):
            sa = by_shard.get(all_ids[i])
            sb = by_shard.get(all_ids[j])
            if sa is None or sb is None or sa.wave_number == sb.wave_number:
                continue
            shared = set(sa.writable_paths) & set(sb.writable_paths)
            for path in shared:
                key = (sa.shard_id.value, sb.shard_id.value, path)
                if key not in authorized_handoffs:
                    violations.add(SupplyFinalShardViolationKind.UNAUTHORIZED_CROSS_WAVE_OVERLAP.value)
                else:
                    matched_handoffs.add(key)

    if matched_handoffs != authorized_handoffs:
        violations.add(SupplyFinalShardViolationKind.UNAUTHORIZED_CROSS_WAVE_OVERLAP.value)

    if sw0_barrel_modules != CANONICAL_SW0_SUPPLY_CONTRACT_MODULES_29:
        violations.add(SupplyFinalShardViolationKind.BARREL_MODULE_MISMATCH.value)
    if sw6_aligned_fitness_suites != CANONICAL_SW6_ALIGNED_FITNESS_SUITES_10:
        violations.add(SupplyFinalShardViolationKind.SW6_FITNESS_SUITE_MISMATCH.value)
    if sw6_ring0_unit_suites != CANONICAL_SW6_RING0_UNIT_SUITES_16:
        violations.add(SupplyFinalShardViolationKind.SW6_UNIT_SUITE_MISMATCH.value)

    sw0 = by_shard.get(SupplyFinalShardId.SW_0)
    sw1 = by_shard.get(SupplyFinalShardId.SW_1)
    sw5 = by_shard.get(SupplyFinalShardId.SW_5)
    sw6 = by_shard.get(SupplyFinalShardId.SW_6)
    if sw0 is not None and CANONICAL_RUNTIME_ENV_CONTRACT_OWNER_PATH in sw0.writable_paths:
        violations.add(SupplyFinalShardViolationKind.RUNTIME_ENV_CONTRACT_MISASSIGNED.value)
    if sw6 is None or CANONICAL_RUNTIME_ENV_CONTRACT_OWNER_PATH not in sw6.writable_paths:
        violations.add(SupplyFinalShardViolationKind.RUNTIME_ENV_CONTRACT_MISASSIGNED.value)
    if sw6 is None or CANONICAL_UAT_HARNESS_PATH not in sw6.writable_paths:
        violations.add(SupplyFinalShardViolationKind.ORPHAN_PATH_MISASSIGNED.value)
    if sw1 is None or CANONICAL_DOCX_GROUND_TRUTH_PARSER_PATH not in sw1.writable_paths:
        violations.add(SupplyFinalShardViolationKind.ORPHAN_PATH_MISASSIGNED.value)
    if sw5 is not None and ".github/workflows/deploy-azure.yml" in sw5.writable_paths:
        violations.add(SupplyFinalShardViolationKind.WAVE2_PAIRWISE_OVERLAP.value)
    if sw6 is not None:
        sw6_set = set(sw6.writable_paths)
        if not set(CANONICAL_SW6_ALIGNED_FITNESS_SUITES_10).issubset(sw6_set):
            violations.add(SupplyFinalShardViolationKind.SW6_FITNESS_SUITE_MISMATCH.value)
        if not set(CANONICAL_SW6_RING0_UNIT_SUITES_16).issubset(sw6_set):
            violations.add(SupplyFinalShardViolationKind.SW6_UNIT_SUITE_MISMATCH.value)

    ci_ok = ci_activation_order == CANONICAL_CI_ACTIVATION_ORDER_3
    if not ci_ok:
        violations.add(SupplyFinalShardViolationKind.CI_ACTIVATION_ORDER_BREACH.value)

    w5_reasons = evaluate_wall5_doc_tree_purification(
        v2_redo_doc_count_scanned=wall5_v2_redo_doc_count_scanned,
        v2_redo_holdout_hits=wall5_v2_redo_holdout_hits,
        v2_redo_taxonomy_drift_hits=wall5_v2_redo_taxonomy_drift_hits,
        code_test_migration_exemptions=wall5_code_test_exemptions,
        turn_s6_plus_exemptions=wall5_turn_s6_plus_exemptions,
        sealed_turn_s2_candor_docs=wall5_sealed_candor_docs,
        raise_on_failure=False,
    )
    if w5_reasons:
        violations.add(SupplyFinalShardViolationKind.WALL5_DOC_TREE_BREACH.value)

    ordered = tuple(sorted(violations))
    proof = SupplyFinalShardDisjointnessProof(
        wave2_pair_count_checked=wave2_pairs_checked,
        sw0_barrel_module_count=len(sw0_barrel_modules),
        sw6_aligned_fitness_suite_count=len(sw6_aligned_fitness_suites),
        sw6_ring0_unit_suite_count=len(sw6_ring0_unit_suites),
        authorized_handoff_pair_count=len(matched_handoffs),
        wall5_v2_redo_doc_count_scanned=wall5_v2_redo_doc_count_scanned,
        wall5_code_test_exemptions_count=len(wall5_code_test_exemptions),
        ci_activation_order_valid=ci_ok,
        all_leases_disjoint_and_valid=(len(ordered) == 0),
        violation_codes=ordered,
        proven_at_utc=proven_at_utc,
    )
    if raise_on_failure and not proof.all_leases_disjoint_and_valid:
        raise SupplyFinalShardLeaseError("FINAL_SHARD_FREEZE_BLOCKED", ",".join(ordered))
    return proof


__all__ = [
    "CANONICAL_CI_ACTIVATION_ORDER_3",
    "CANONICAL_CROSS_WAVE_WRITABLE_HANDOFF_PAIRS_5",
    "CANONICAL_DOCX_GROUND_TRUTH_PARSER_PATH",
    "CANONICAL_LIVE_STORAGE_ADAPTER_SLOTS_17",
    "CANONICAL_RUNTIME_ENV_CONTRACT_OWNER_PATH",
    "CANONICAL_STRICT_READONLY_FENCE_PATHS_31",
    "CANONICAL_SW0_SUPPLY_CONTRACT_MODULES_29",
    "CANONICAL_SW6_ALIGNED_FITNESS_SUITES_10",
    "CANONICAL_SW6_RING0_UNIT_SUITES_16",
    "CANONICAL_UAT_HARNESS_PATH",
    "CANONICAL_WALL5_V2_REDO_SEALED_CANDOR_DOCS_2",
    "CRUCIBLE_LIVE_AZURITE_VAULT_COUNT",
    "CRUCIBLE_LIVE_PG16_REPO_COUNT",
    "CRUCIBLE_LIVE_STORAGE_ADAPTER_COUNT",
    "CRUCIBLE_PURE_CPU_MAX_DURATION_MS",
    "CRUCIBLE_REQUIRED_CASE_COUNT",
    "DEV55_BPS_SCALE",
    "DEV55_MAX_DELTA_GEN_BPS",
    "DEV55_MAX_ECE_POST_BPS",
    "DEV55_MIN_PAVA_SAMPLE_COUNT",
    "DEV55_MIN_PPI_LCB95_BPS",
    "DEV55_MIN_WEIGHTED_3WARRANT_BPS",
    "DEV55_WEIGHT_ABSTAIN_PCT",
    "DEV55_WEIGHT_CONE_PCT",
    "DEV55_WEIGHT_EXACT_PCT",
    "EPOCH_0014_ID",
    "EPOCH_0014_PARENT_RECEIPT_SHA256",
    "EPOCH_0015_CANARY_SELECT_TABLES_COUNT",
    "EPOCH_0015_CANARY_SELECT_TOTAL_OBJECTS",
    "EPOCH_0015_CANARY_SELECT_VIEWS_COUNT",
    "EPOCH_0015_EXPECTED_RECEIPT_SEQ",
    "EPOCH_0015_ID",
    "EPOCH_0015_REQUIRED_SEAL_STEP_COUNT",
    "EPOCH_0015_SEALED_MIGRATIONS_COUNT",
    "FINAL_SHARD_COUNT",
    "FINAL_SW0_BARREL_MODULE_COUNT",
    "FINAL_SW6_ALIGNED_FITNESS_SUITE_COUNT",
    "FINAL_SW6_RING0_UNIT_SUITE_COUNT",
    "FINAL_WAVE2_PAIR_COUNT",
    "SW_AUTHORIZED_CROSS_WAVE_HANDOFF_COUNT",
    "SupplyCrucibleAdapterParityRecord",
    "SupplyCrucibleCaseId",
    "SupplyCrucibleCaseOutcome",
    "SupplyCrucibleContractError",
    "SupplyCrucibleDualDbEquivalenceReport",
    "SupplyCrucibleExecutionSummary",
    "SupplyCrucibleTierKind",
    "SupplyDev55BlockingCode",
    "SupplyDev55EvalMode",
    "SupplyDev55GateInput",
    "SupplyDev55GateVerdict",
    "SupplyDev55ReleaseGateError",
    "SupplyDev55SnapshotBundleSpec",
    "SupplyFinalShardDisjointnessProof",
    "SupplyFinalShardId",
    "SupplyFinalShardLeaseEntry",
    "SupplyFinalShardLeaseError",
    "SupplyFinalShardViolationKind",
    "SupplyOriginEpochSealError",
    "SupplyOriginEpochSealStepId",
    "SupplyOriginEpochSealStepReceipt",
    "SupplyOriginEpochSealVerdict",
    "evaluate_dev55_snapshot_bundle_contract",
    "evaluate_dev55_unified_release_gate",
    "evaluate_dual_db_fresh_incremental_equivalence",
    "evaluate_live_storage_adapter_parity",
    "evaluate_origin_epoch_worm_seal",
    "evaluate_supply_crucible_suite_matrix",
    "evaluate_wall5_doc_tree_purification",
    "prove_final_turn_disjoint_shard_freeze",
]

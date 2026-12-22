"""Pure Layer-0 cloud IaC, least-privilege IAM, worker boot, runtime env & CI contracts.

Pure Python 3.12 stdlib leaf module for the Supply cloud deployment perimeter.
Zero upward imports, zero floating-point arithmetic, zero reflection, zero I/O,
and strictly immutable value records for deterministic architectural verification.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
import re
from typing import Final

SUPPLY_CLOUD_PG_BIGINT_MIN: Final[int] = -(2**63)
SUPPLY_CLOUD_PG_BIGINT_MAX: Final[int] = (2**63) - 1
SUPPLY_CLOUD_RING0_MODULE_SLOT: Final[int] = 26
SUPPLY_CLOUD_B2SV2_HARD_CEILING: Final[int] = 78
SUPPLY_CLOUD_B2SV2_STEADY_STATE_BUDGET: Final[int] = 64
SUPPLY_CLOUD_KEDA_SCALER_SLOTS: Final[int] = 3
SUPPLY_CLOUD_PG_ADMIN_RESERVE_SLOTS: Final[int] = 3
SUPPLY_CLOUD_CANARY_PARALLELISM: Final[int] = 2
SUPPLY_CLOUD_HOLDOUT_SP_READER_GRANTS: Final[int] = 1
SUPPLY_CLOUD_SW6_ALIGNED_FITNESS_SUITE_COUNT: Final[int] = 10
SUPPLY_CLOUD_COMPANION_DRIVING_PORT_COUNT: Final[int] = 4
SUPPLY_CLOUD_CANONICAL_TRIAGE_DEPLOYMENT: Final[str] = "dep-supply-batch-gpt41-mini-southindia"

SUPPLY_BICEP_CANONICAL_INFRA_FILES: Final[tuple[str, ...]] = (
    "container-apps.bicep",
    "container-apps.prod.bicepparam",
    "foundry-southindia.bicep",
)
SUPPLY_BICEP_PROD_PARAM_REQUIRED_ENV_VARS: Final[tuple[str, ...]] = (
    "AZURE_ENV_NAME",
    "CANARY_NOTARY_ED25519_SEED_HEX",
    "NOTARY_ED25519_SEED_HEX",
    "POSTGRES_ADMIN_PASSWORD",
    "POSTGRES_CANARY_RUNTIME_PASSWORD",
    "POSTGRES_RUNTIME_PASSWORD",
)
SUPPLY_BICEP_MIGRATOR_FORBIDDEN_SECRETS: Final[tuple[str, ...]] = (
    "blob-cache-sas-url",
    "blob-dev55-readonly-sas-url",
    "blob-dev55-readwrite-sas-url",
    "blob-holdout-readonly-sas-url",
    "blob-quarantine-sas-url",
    "blob-sanitized-sas-url",
    "blob-templates-readonly-sas-url",
    "blob-templates-sas-url",
    "doc-intel-key",
)
SUPPLY_RUNTIME_ENV_DEMAND_ENDPOINT_KEY: Final[str] = "AZURE_FOUNDRY_DEMAND_ENDPOINT"
SUPPLY_RUNTIME_ENV_SUPPLY_ENDPOINT_KEY: Final[str] = "AZURE_FOUNDRY_SUPPLY_ENDPOINT"
SUPPLY_RUNTIME_ENV_TRIAGE_ALIAS_KEY: Final[str] = "AZURE_FOUNDRY_TRIAGE_ENDPOINT"
SUPPLY_RUNTIME_ENV_TRIAGE_API_KEY: Final[str] = "AZURE_FOUNDRY_TRIAGE_API_KEY"
SUPPLY_RUNTIME_ENV_DIRECT_MIGRATION_DSN_KEY: Final[str] = "DATABASE_DIRECT_MIGRATION_DSN"
SUPPLY_RUNTIME_ENV_LOCAL_ONLY_REQUIRED_KEYS: Final[tuple[str, ...]] = (
    "AZURE_ARM_BEARER_TOKEN",
    "AZURE_FOUNDRY_TRIAGE_API_KEY",
    "SHAREPOINT_GRAPH_BEARER_TOKEN",
)
SUPPLY_CI_CANONICAL_SW6_ALIGNED_FITNESS_SUITES: Final[tuple[str, ...]] = (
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

_CONTROL_OR_SEP_RE: Final[re.Pattern[str]] = re.compile(r"[\x00-\x1f\x7f\u00a0\u2028\u2029]")
_ENV_KEY_RE: Final[re.Pattern[str]] = re.compile(r"\A[A-Z][A-Z0-9_]{1,95}\Z")
_SECRET_REF_RE: Final[re.Pattern[str]] = re.compile(r"\A[a-z][a-z0-9-]{1,95}\Z")
_FILENAME_RE: Final[re.Pattern[str]] = re.compile(r"\A[A-Za-z0-9._/-]{1,160}\Z")
_TOKEN_RE: Final[re.Pattern[str]] = re.compile(r"\A\S(?:.*\S)?\Z")
_VIOLATION_CODE_RE: Final[re.Pattern[str]] = re.compile(r"\A[A-Z][A-Z0-9_]{2,95}\Z")
_UTC_ISO_RE: Final[re.Pattern[str]] = re.compile(
    r"\A[0-9]{4}-(?:0[1-9]|1[0-2])-(?:0[1-9]|[12][0-9]|3[01])T"
    r"(?:[01][0-9]|2[0-3]):[0-5][0-9]:[0-5][0-9](?:\.[0-9]{1,6})?"
    r"(?:Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])\Z"
)
_DEPLOYMENT_NAME_RE: Final[re.Pattern[str]] = re.compile(r"\A[a-z0-9][a-z0-9-]{2,63}\Z")
_GATE_ID_RE: Final[re.Pattern[str]] = re.compile(r"\A[a-z0-9][a-z0-9_-]{2,63}\Z")
_HTTPS_URL_RE: Final[re.Pattern[str]] = re.compile(
    r"\Ahttps://[A-Za-z0-9](?:[A-Za-z0-9.-]{0,251}[A-Za-z0-9])?(?::[0-9]{1,5})?(?:/[^\s]*)?\Z"
)


class SupplyCloudContractError(ValueError):
    """Base typed contract error for Supply cloud IaC, worker boot, and CI contracts."""


class SupplyBicepTopologyViolationError(SupplyCloudContractError):
    """Raised when Bicep IaC topology, IAM, or pool inputs violate strict value invariants."""


class SupplyWorkerBootContractError(SupplyCloudContractError):
    """Raised when cloud runtime env resolution or worker boot contracts fail closed."""


class SupplyCiAndCompositionClosureError(SupplyCloudContractError):
    """Raised when CI gate ordering or composition-root wiring specs are malformed."""


class SupplyBicepWorkloadId(StrEnum):
    WORKBENCH_GATEWAY = "workbenchGateway"
    SCHEMA_MIGRATOR_JOB = "schemaMigratorJob"
    SUPPLY_INGESTION_JOB = "supplyIngestionJob"
    SUPPLY_COMPILER_JOB = "supplyCompilerJob"
    DEMAND_RFQ_JOB = "demandRfqJob"
    CANARY_EVAL_JOB = "canaryEvalJob"


class SupplyCloudIdentityId(StrEnum):
    ID_WORKBENCH_SUPPLY = "idWorkbenchSupply"
    ID_SUPPLY_INGESTION = "idSupplyIngestion"
    ID_COMPILER = "idCompiler"
    ID_CANARY_HOLDOUT = "idCanaryHoldout"
    ID_DEMAND_RFQ = "idDemandRfq"


class SupplyCloudFoundryPool(StrEnum):
    DEMAND_LIVE_75PCT = "DEMAND_LIVE_75PCT"
    SUPPLY_BATCH_25PCT = "SUPPLY_BATCH_25PCT"
    NONE_MIGRATOR_ONLY = "NONE_MIGRATOR_ONLY"


class SupplyCloudBlobAccessMode(StrEnum):
    AZURE_RBAC_MANAGED_IDENTITY = "AZURE_RBAC_MANAGED_IDENTITY"
    CONTRIBUTOR_CONTAINER_SAS = "CONTRIBUTOR_CONTAINER_SAS"
    LOCAL_AZURITE_DEV = "LOCAL_AZURITE_DEV"


class SupplyRuntimeEnvCategory(StrEnum):
    REQUIRED_CLOUD = "REQUIRED_CLOUD"
    CONDITIONAL_CLOUD = "CONDITIONAL_CLOUD"
    OPTIONAL_CLOUD = "OPTIONAL_CLOUD"
    FALLBACK_ALIAS = "FALLBACK_ALIAS"
    WORKSTATION_ONLY = "WORKSTATION_ONLY"


class SupplyWorkerKind(StrEnum):
    CATALOG_INGESTION = "CATALOG_INGESTION"
    CATALOG_COMPILER = "CATALOG_COMPILER"
    CANARY_EVAL = "CANARY_EVAL"
    DEMAND_RFQ = "DEMAND_RFQ"


class SupplyWorkerBootOutcome(StrEnum):
    READY_EXECUTED = "READY_EXECUTED"
    FAILED_CLOSED_MISSING_ENV = "FAILED_CLOSED_MISSING_ENV"
    FAILED_CLOSED_UNWIRED_FACTORY = "FAILED_CLOSED_UNWIRED_FACTORY"
    FAILED_CLOSED_PROHIBITED_OVERRIDE = "FAILED_CLOSED_PROHIBITED_OVERRIDE"
    LOCAL_OFFLINE_SKIP = "LOCAL_OFFLINE_SKIP"


class SupplyCiActivationWave(StrEnum):
    WAVE_2A_BACKEND_IAC = "WAVE_2A_BACKEND_IAC"
    WAVE_2B_GLASSBOX_SPA = "WAVE_2B_GLASSBOX_SPA"
    WAVE_3_FINAL_SEAL = "WAVE_3_FINAL_SEAL"


def _check_int(
    value: int,
    *,
    field_name: str,
    min_value: int = SUPPLY_CLOUD_PG_BIGINT_MIN,
    max_value: int = SUPPLY_CLOUD_PG_BIGINT_MAX,
    exc_cls: type[SupplyCloudContractError] = SupplyCloudContractError,
) -> int:
    if not isinstance(value, int) or isinstance(value, bool):
        raise exc_cls(f"INVALID_INT:{field_name}")
    if value < min_value or value > max_value:
        raise exc_cls(f"INT_OUT_OF_RANGE:{field_name}:{value}")
    return value


def _check_bool(
    value: bool,
    *,
    field_name: str,
    exc_cls: type[SupplyCloudContractError] = SupplyCloudContractError,
) -> bool:
    if not isinstance(value, bool):
        raise exc_cls(f"INVALID_BOOL:{field_name}")
    return value


def _check_str(
    value: str,
    *,
    field_name: str,
    pattern: re.Pattern[str],
    max_len: int,
    exc_cls: type[SupplyCloudContractError] = SupplyCloudContractError,
) -> str:
    if not isinstance(value, str):
        raise exc_cls(f"INVALID_STR:{field_name}")
    if len(value) == 0 or len(value) > max_len:
        raise exc_cls(f"STR_LENGTH_OUT_OF_RANGE:{field_name}")
    if _CONTROL_OR_SEP_RE.search(value) is not None:
        raise exc_cls(f"CONTROL_CHAR_FORBIDDEN:{field_name}")
    if pattern.fullmatch(value) is None:
        raise exc_cls(f"STR_PATTERN_MISMATCH:{field_name}")
    return value


def _check_str_tuple(
    values: tuple[str, ...],
    *,
    field_name: str,
    pattern: re.Pattern[str],
    max_len: int,
    min_items: int = 0,
    require_unique: bool = True,
    exc_cls: type[SupplyCloudContractError] = SupplyCloudContractError,
) -> tuple[str, ...]:
    if not isinstance(values, tuple):
        raise exc_cls(f"INVALID_TUPLE:{field_name}")
    if len(values) < min_items:
        raise exc_cls(f"TUPLE_TOO_SHORT:{field_name}")
    seen: set[str] = set()
    for item in values:
        _check_str(item, field_name=field_name, pattern=pattern, max_len=max_len, exc_cls=exc_cls)
        if require_unique:
            if item in seen:
                raise exc_cls(f"DUPLICATE_ITEM:{field_name}:{item}")
            seen.add(item)
    return values


def _check_relpath_tuple(
    values: tuple[str, ...],
    *,
    field_name: str,
    max_len: int = 160,
    min_items: int = 0,
    exc_cls: type[SupplyCloudContractError] = SupplyCloudContractError,
) -> tuple[str, ...]:
    _check_str_tuple(
        values,
        field_name=field_name,
        pattern=_FILENAME_RE,
        max_len=max_len,
        min_items=min_items,
        exc_cls=exc_cls,
    )
    for item in values:
        if item.startswith("/") or item.endswith("/") or "//" in item:
            raise exc_cls(f"PATH_TRAVERSAL_FORBIDDEN:{field_name}:{item}")
        for seg in item.split("/"):
            if seg in ("", ".", ".."):
                raise exc_cls(f"PATH_TRAVERSAL_FORBIDDEN:{field_name}:{item}")
    return values


def validate_strict_utc_timestamp(value: str, *, field_name: str = "audited_at_utc") -> str:
    """Validates a strict ISO-8601 UTC timestamp including real calendar date checks."""
    _check_str(
        value,
        field_name=field_name,
        pattern=_UTC_ISO_RE,
        max_len=40,
        exc_cls=SupplyCloudContractError,
    )
    iso_norm = f"{value[:-1]}+00:00" if value.endswith("Z") else value
    try:
        parsed = datetime.fromisoformat(iso_norm)
    except ValueError as exc:
        raise SupplyCloudContractError(f"INVALID_CALENDAR_TIMESTAMP:{field_name}:{value}") from exc
    if parsed.tzinfo is None:
        raise SupplyCloudContractError(f"NAIVE_TIMESTAMP_FORBIDDEN:{field_name}")
    return value


@dataclass(frozen=True, slots=True)
class SupplyBicepWorkloadContractSpec:
    """Immutable declarative view of one ACA workload provisioned by container-apps.bicep."""

    workload_id: SupplyBicepWorkloadId
    identity_id: SupplyCloudIdentityId
    foundry_pool: SupplyCloudFoundryPool
    max_concurrent_pods: int
    pg_pool_max_size: int
    uses_keda_scaler: bool
    declared_env_keys: tuple[str, ...]
    declared_secret_refs: tuple[str, ...]
    command_tokens: tuple[str, ...]
    direct_migration_dsn_permitted: bool

    def __post_init__(self) -> None:
        if not isinstance(self.workload_id, SupplyBicepWorkloadId):
            raise SupplyBicepTopologyViolationError("INVALID_WORKLOAD_ID")
        if not isinstance(self.identity_id, SupplyCloudIdentityId):
            raise SupplyBicepTopologyViolationError("INVALID_IDENTITY_ID")
        if not isinstance(self.foundry_pool, SupplyCloudFoundryPool):
            raise SupplyBicepTopologyViolationError("INVALID_FOUNDRY_POOL")
        _check_int(
            self.max_concurrent_pods,
            field_name="max_concurrent_pods",
            min_value=1,
            max_value=16,
            exc_cls=SupplyBicepTopologyViolationError,
        )
        _check_int(
            self.pg_pool_max_size,
            field_name="pg_pool_max_size",
            min_value=0,
            max_value=16,
            exc_cls=SupplyBicepTopologyViolationError,
        )
        _check_bool(
            self.uses_keda_scaler,
            field_name="uses_keda_scaler",
            exc_cls=SupplyBicepTopologyViolationError,
        )
        _check_str_tuple(
            self.declared_env_keys,
            field_name="declared_env_keys",
            pattern=_ENV_KEY_RE,
            max_len=96,
            min_items=1,
            exc_cls=SupplyBicepTopologyViolationError,
        )
        _check_str_tuple(
            self.declared_secret_refs,
            field_name="declared_secret_refs",
            pattern=_SECRET_REF_RE,
            max_len=96,
            exc_cls=SupplyBicepTopologyViolationError,
        )
        _check_str_tuple(
            self.command_tokens,
            field_name="command_tokens",
            pattern=_TOKEN_RE,
            max_len=160,
            min_items=1,
            require_unique=False,
            exc_cls=SupplyBicepTopologyViolationError,
        )
        _check_bool(
            self.direct_migration_dsn_permitted,
            field_name="direct_migration_dsn_permitted",
            exc_cls=SupplyBicepTopologyViolationError,
        )


@dataclass(frozen=True, slots=True)
class SupplyBicepIamAndFoundryAuditInput:
    """Complete Bicep, 5-identity IAM, Foundry split-pool, and PG pool audit snapshot."""

    infra_filenames: tuple[str, ...]
    prod_bicepparam_env_vars: tuple[str, ...]
    workloads: tuple[SupplyBicepWorkloadContractSpec, ...]
    keda_scaler_slots: int
    pg_admin_reserve_slots: int
    pg_b2sv2_hard_ceiling: int
    holdout_sp_reader_grant_count: int
    canary_dev55_rbac_is_contributor: bool
    canary_dev55_depends_on_wired: bool
    canary_dev55_sas_isolated_on_canary_kv: bool
    supply_dev55_sas_remains_readonly: bool
    foundry_duplicate_ingestion_identity_present: bool
    foundry_unused_primary_location_present: bool
    foundry_orphan_ingestion_outputs_count: int
    bicep_warning_count: int
    bicep_error_count: int
    audited_at_utc: str

    def __post_init__(self) -> None:
        _check_relpath_tuple(
            self.infra_filenames,
            field_name="infra_filenames",
            max_len=160,
            exc_cls=SupplyBicepTopologyViolationError,
        )
        _check_str_tuple(
            self.prod_bicepparam_env_vars,
            field_name="prod_bicepparam_env_vars",
            pattern=_ENV_KEY_RE,
            max_len=96,
            exc_cls=SupplyBicepTopologyViolationError,
        )
        if not isinstance(self.workloads, tuple) or len(self.workloads) == 0:
            raise SupplyBicepTopologyViolationError("EMPTY_WORKLOADS")
        seen_wids: set[SupplyBicepWorkloadId] = set()
        for wl in self.workloads:
            if not isinstance(wl, SupplyBicepWorkloadContractSpec):
                raise SupplyBicepTopologyViolationError("INVALID_WORKLOAD_SPEC")
            if wl.workload_id in seen_wids:
                raise SupplyBicepTopologyViolationError(f"DUPLICATE_WORKLOAD:{wl.workload_id}")
            seen_wids.add(wl.workload_id)
        _check_int(
            self.keda_scaler_slots,
            field_name="keda_scaler_slots",
            min_value=0,
            max_value=16,
            exc_cls=SupplyBicepTopologyViolationError,
        )
        _check_int(
            self.pg_admin_reserve_slots,
            field_name="pg_admin_reserve_slots",
            min_value=0,
            max_value=16,
            exc_cls=SupplyBicepTopologyViolationError,
        )
        _check_int(
            self.pg_b2sv2_hard_ceiling,
            field_name="pg_b2sv2_hard_ceiling",
            min_value=1,
            max_value=1024,
            exc_cls=SupplyBicepTopologyViolationError,
        )
        _check_int(
            self.holdout_sp_reader_grant_count,
            field_name="holdout_sp_reader_grant_count",
            min_value=0,
            max_value=32,
            exc_cls=SupplyBicepTopologyViolationError,
        )
        for bname, bval in (
            ("canary_dev55_rbac_is_contributor", self.canary_dev55_rbac_is_contributor),
            ("canary_dev55_depends_on_wired", self.canary_dev55_depends_on_wired),
            ("canary_dev55_sas_isolated_on_canary_kv", self.canary_dev55_sas_isolated_on_canary_kv),
            ("supply_dev55_sas_remains_readonly", self.supply_dev55_sas_remains_readonly),
            ("foundry_duplicate_ingestion_identity_present", self.foundry_duplicate_ingestion_identity_present),
            ("foundry_unused_primary_location_present", self.foundry_unused_primary_location_present),
        ):
            _check_bool(bval, field_name=bname, exc_cls=SupplyBicepTopologyViolationError)
        _check_int(
            self.foundry_orphan_ingestion_outputs_count,
            field_name="foundry_orphan_ingestion_outputs_count",
            min_value=0,
            max_value=64,
            exc_cls=SupplyBicepTopologyViolationError,
        )
        _check_int(
            self.bicep_warning_count,
            field_name="bicep_warning_count",
            min_value=0,
            max_value=10000,
            exc_cls=SupplyBicepTopologyViolationError,
        )
        _check_int(
            self.bicep_error_count,
            field_name="bicep_error_count",
            min_value=0,
            max_value=10000,
            exc_cls=SupplyBicepTopologyViolationError,
        )
        validate_strict_utc_timestamp(self.audited_at_utc, field_name="audited_at_utc")


@dataclass(frozen=True, slots=True)
class SupplyBicepIamAndFoundryAuditReceipt:
    """Deterministic audit verdict over Bicep IaC, 5-identity IAM, Foundry split-pool & PG pool."""

    passed: bool
    violation_codes: tuple[str, ...]
    infra_file_count: int
    prod_bicepparam_env_var_count: int
    steady_state_pg_connections: int
    pg_b2sv2_hard_ceiling: int
    holdout_sp_reader_grant_count: int
    foundry_pool_isolation_verified: bool
    canary_triple_fix_verified: bool
    migrator_secrets_narrowed: bool
    compiler_direct_dsn_excluded: bool
    zero_bicep_warnings_verified: bool
    audited_at_utc: str

    def __post_init__(self) -> None:
        _check_bool(self.passed, field_name="passed", exc_cls=SupplyBicepTopologyViolationError)
        _check_str_tuple(
            self.violation_codes,
            field_name="violation_codes",
            pattern=_VIOLATION_CODE_RE,
            max_len=96,
            exc_cls=SupplyBicepTopologyViolationError,
        )
        _check_int(self.infra_file_count, field_name="infra_file_count", min_value=0, max_value=32, exc_cls=SupplyBicepTopologyViolationError)
        _check_int(self.prod_bicepparam_env_var_count, field_name="prod_bicepparam_env_var_count", min_value=0, max_value=32, exc_cls=SupplyBicepTopologyViolationError)
        _check_int(self.steady_state_pg_connections, field_name="steady_state_pg_connections", min_value=0, max_value=1024, exc_cls=SupplyBicepTopologyViolationError)
        _check_int(self.pg_b2sv2_hard_ceiling, field_name="pg_b2sv2_hard_ceiling", min_value=1, max_value=1024, exc_cls=SupplyBicepTopologyViolationError)
        _check_int(self.holdout_sp_reader_grant_count, field_name="holdout_sp_reader_grant_count", min_value=0, max_value=32, exc_cls=SupplyBicepTopologyViolationError)
        for bname, bval in (
            ("foundry_pool_isolation_verified", self.foundry_pool_isolation_verified),
            ("canary_triple_fix_verified", self.canary_triple_fix_verified),
            ("migrator_secrets_narrowed", self.migrator_secrets_narrowed),
            ("compiler_direct_dsn_excluded", self.compiler_direct_dsn_excluded),
            ("zero_bicep_warnings_verified", self.zero_bicep_warnings_verified),
        ):
            _check_bool(bval, field_name=bname, exc_cls=SupplyBicepTopologyViolationError)
        validate_strict_utc_timestamp(self.audited_at_utc, field_name="audited_at_utc")
        if self.passed:
            if len(self.violation_codes) != 0:
                raise SupplyBicepTopologyViolationError("PASSED_RECEIPT_HAS_VIOLATIONS")
            if (
                self.infra_file_count != len(SUPPLY_BICEP_CANONICAL_INFRA_FILES)
                or self.prod_bicepparam_env_var_count != len(SUPPLY_BICEP_PROD_PARAM_REQUIRED_ENV_VARS)
                or self.steady_state_pg_connections != SUPPLY_CLOUD_B2SV2_STEADY_STATE_BUDGET
                or self.pg_b2sv2_hard_ceiling != SUPPLY_CLOUD_B2SV2_HARD_CEILING
                or self.holdout_sp_reader_grant_count != SUPPLY_CLOUD_HOLDOUT_SP_READER_GRANTS
                or not self.foundry_pool_isolation_verified
                or not self.canary_triple_fix_verified
                or not self.migrator_secrets_narrowed
                or not self.compiler_direct_dsn_excluded
                or not self.zero_bicep_warnings_verified
            ):
                raise SupplyBicepTopologyViolationError("PASSED_RECEIPT_INCOMPLETE_VERIFICATION")
        elif len(self.violation_codes) == 0:
            raise SupplyBicepTopologyViolationError("FAILED_RECEIPT_MISSING_VIOLATIONS")


@dataclass(frozen=True, slots=True)
class SupplyRuntimeEnvClassificationEntry:
    """Single declarative classification record inside the cloud runtime env contract."""

    env_key: str
    category: SupplyRuntimeEnvCategory
    target_workloads: tuple[SupplyBicepWorkloadId, ...]
    canonical_alias_target: str | None = None

    def __post_init__(self) -> None:
        _check_str(self.env_key, field_name="env_key", pattern=_ENV_KEY_RE, max_len=96, exc_cls=SupplyWorkerBootContractError)
        if not isinstance(self.category, SupplyRuntimeEnvCategory):
            raise SupplyWorkerBootContractError("INVALID_ENV_CATEGORY")
        if not isinstance(self.target_workloads, tuple):
            raise SupplyWorkerBootContractError("INVALID_TARGET_WORKLOADS")
        seen_w: set[SupplyBicepWorkloadId] = set()
        for w in self.target_workloads:
            if not isinstance(w, SupplyBicepWorkloadId):
                raise SupplyWorkerBootContractError("INVALID_WORKLOAD_MEMBER")
            if w in seen_w:
                raise SupplyWorkerBootContractError(f"DUPLICATE_WORKLOAD_MEMBER:{w}")
            seen_w.add(w)
        if self.category is SupplyRuntimeEnvCategory.REQUIRED_CLOUD and len(self.target_workloads) == 0:
            raise SupplyWorkerBootContractError(f"REQUIRED_CLOUD_NEEDS_WORKLOAD:{self.env_key}")
        if self.category is not SupplyRuntimeEnvCategory.REQUIRED_CLOUD and len(self.target_workloads) != 0:
            raise SupplyWorkerBootContractError(f"NON_REQUIRED_HAS_WORKLOADS:{self.env_key}")
        if self.category is SupplyRuntimeEnvCategory.FALLBACK_ALIAS:
            if self.canonical_alias_target is None:
                raise SupplyWorkerBootContractError(f"ALIAS_TARGET_REQUIRED:{self.env_key}")
            _check_str(
                self.canonical_alias_target,
                field_name="canonical_alias_target",
                pattern=_ENV_KEY_RE,
                max_len=96,
                exc_cls=SupplyWorkerBootContractError,
            )
            if self.canonical_alias_target == self.env_key:
                raise SupplyWorkerBootContractError(f"SELF_ALIAS_FORBIDDEN:{self.env_key}")
        elif self.canonical_alias_target is not None:
            raise SupplyWorkerBootContractError(f"NON_ALIAS_HAS_TARGET:{self.env_key}")


@dataclass(frozen=True, slots=True)
class SupplyWorkerBootCheckSpec:
    """Observed startup and fail-closed posture for one ACA worker runtime."""

    worker_kind: SupplyWorkerKind
    workload_id: SupplyBicepWorkloadId
    is_cloud_environment: bool
    env_validator_invoked_at_boot: bool
    missing_required_env_keys: tuple[str, ...]
    runtime_factory_registered: bool
    post_predicate_stage_override_present: bool
    broad_exception_exit_zero_swallow_count: int
    legacy_triage_cli_alias_present: bool
    canary_multi_tenant_discovery_enabled: bool
    canary_parallelism_advisory_fence_enabled: bool
    blob_access_mode: SupplyCloudBlobAccessMode
    contributor_sas_client_wired: bool
    exit_code: int

    def __post_init__(self) -> None:
        if not isinstance(self.worker_kind, SupplyWorkerKind):
            raise SupplyWorkerBootContractError("INVALID_WORKER_KIND")
        if not isinstance(self.workload_id, SupplyBicepWorkloadId):
            raise SupplyWorkerBootContractError("INVALID_WORKLOAD_ID")
        expected_workload = {
            SupplyWorkerKind.CATALOG_INGESTION: SupplyBicepWorkloadId.SUPPLY_INGESTION_JOB,
            SupplyWorkerKind.CATALOG_COMPILER: SupplyBicepWorkloadId.SUPPLY_COMPILER_JOB,
            SupplyWorkerKind.CANARY_EVAL: SupplyBicepWorkloadId.CANARY_EVAL_JOB,
            SupplyWorkerKind.DEMAND_RFQ: SupplyBicepWorkloadId.DEMAND_RFQ_JOB,
        }[self.worker_kind]
        if self.workload_id is not expected_workload:
            raise SupplyWorkerBootContractError(
                f"WORKER_WORKLOAD_MISMATCH:{self.worker_kind}:{self.workload_id}"
            )
        if not isinstance(self.blob_access_mode, SupplyCloudBlobAccessMode):
            raise SupplyWorkerBootContractError("INVALID_BLOB_ACCESS_MODE")
        for bname, bval in (
            ("is_cloud_environment", self.is_cloud_environment),
            ("env_validator_invoked_at_boot", self.env_validator_invoked_at_boot),
            ("runtime_factory_registered", self.runtime_factory_registered),
            ("post_predicate_stage_override_present", self.post_predicate_stage_override_present),
            ("legacy_triage_cli_alias_present", self.legacy_triage_cli_alias_present),
            ("canary_multi_tenant_discovery_enabled", self.canary_multi_tenant_discovery_enabled),
            ("canary_parallelism_advisory_fence_enabled", self.canary_parallelism_advisory_fence_enabled),
            ("contributor_sas_client_wired", self.contributor_sas_client_wired),
        ):
            _check_bool(bval, field_name=bname, exc_cls=SupplyWorkerBootContractError)
        _check_str_tuple(
            self.missing_required_env_keys,
            field_name="missing_required_env_keys",
            pattern=_ENV_KEY_RE,
            max_len=96,
            exc_cls=SupplyWorkerBootContractError,
        )
        _check_int(
            self.broad_exception_exit_zero_swallow_count,
            field_name="broad_exception_exit_zero_swallow_count",
            min_value=0,
            max_value=1000,
            exc_cls=SupplyWorkerBootContractError,
        )
        _check_int(
            self.exit_code,
            field_name="exit_code",
            min_value=0,
            max_value=255,
            exc_cls=SupplyWorkerBootContractError,
        )


@dataclass(frozen=True, slots=True)
class SupplyWorkerAndEnvClosureAuditReceipt:
    """Deterministic audit verdict over runtime_env_contract bijection and 4-worker fail-closed boot."""

    passed: bool
    violation_codes: tuple[str, ...]
    workload_count_audited: int
    worker_count_audited: int
    unclassified_env_key_count: int
    stale_contract_env_key_count: int
    bicep_env_subset_missing_count: int
    triage_alias_preserved: bool
    triage_default_deployment_canonical: bool
    all_workers_fail_closed_in_cloud: bool
    canary_multitenant_and_fenced: bool
    contributor_sas_mode_wired: bool
    audited_at_utc: str

    def __post_init__(self) -> None:
        _check_bool(self.passed, field_name="passed", exc_cls=SupplyWorkerBootContractError)
        _check_str_tuple(
            self.violation_codes,
            field_name="violation_codes",
            pattern=_VIOLATION_CODE_RE,
            max_len=96,
            exc_cls=SupplyWorkerBootContractError,
        )
        for iname, ival in (
            ("workload_count_audited", self.workload_count_audited),
            ("worker_count_audited", self.worker_count_audited),
            ("unclassified_env_key_count", self.unclassified_env_key_count),
            ("stale_contract_env_key_count", self.stale_contract_env_key_count),
            ("bicep_env_subset_missing_count", self.bicep_env_subset_missing_count),
        ):
            _check_int(ival, field_name=iname, min_value=0, max_value=10000, exc_cls=SupplyWorkerBootContractError)
        for bname, bval in (
            ("triage_alias_preserved", self.triage_alias_preserved),
            ("triage_default_deployment_canonical", self.triage_default_deployment_canonical),
            ("all_workers_fail_closed_in_cloud", self.all_workers_fail_closed_in_cloud),
            ("canary_multitenant_and_fenced", self.canary_multitenant_and_fenced),
            ("contributor_sas_mode_wired", self.contributor_sas_mode_wired),
        ):
            _check_bool(bval, field_name=bname, exc_cls=SupplyWorkerBootContractError)
        validate_strict_utc_timestamp(self.audited_at_utc, field_name="audited_at_utc")
        if self.passed:
            if len(self.violation_codes) != 0:
                raise SupplyWorkerBootContractError("PASSED_RECEIPT_HAS_VIOLATIONS")
            if (
                self.workload_count_audited != 5
                or self.worker_count_audited != 4
                or self.unclassified_env_key_count != 0
                or self.stale_contract_env_key_count != 0
                or self.bicep_env_subset_missing_count != 0
                or not self.triage_alias_preserved
                or not self.triage_default_deployment_canonical
                or not self.all_workers_fail_closed_in_cloud
                or not self.canary_multitenant_and_fenced
                or not self.contributor_sas_mode_wired
            ):
                raise SupplyWorkerBootContractError("PASSED_RECEIPT_INCOMPLETE_VERIFICATION")
        elif len(self.violation_codes) == 0:
            raise SupplyWorkerBootContractError("FAILED_RECEIPT_MISSING_VIOLATIONS")


@dataclass(frozen=True, slots=True)
class SupplyCiGateSpec:
    """Declarative CI gate entry pinned to an activation wave and execution order."""

    gate_id: str
    ci_job_name: str
    activation_wave: SupplyCiActivationWave
    command_token: str
    present_in_workflow: bool
    order_rank: int

    def __post_init__(self) -> None:
        _check_str(self.gate_id, field_name="gate_id", pattern=_GATE_ID_RE, max_len=64, exc_cls=SupplyCiAndCompositionClosureError)
        _check_str(self.ci_job_name, field_name="ci_job_name", pattern=_GATE_ID_RE, max_len=64, exc_cls=SupplyCiAndCompositionClosureError)
        if not isinstance(self.activation_wave, SupplyCiActivationWave):
            raise SupplyCiAndCompositionClosureError("INVALID_ACTIVATION_WAVE")
        _check_str(self.command_token, field_name="command_token", pattern=_TOKEN_RE, max_len=240, exc_cls=SupplyCiAndCompositionClosureError)
        _check_bool(self.present_in_workflow, field_name="present_in_workflow", exc_cls=SupplyCiAndCompositionClosureError)
        _check_int(self.order_rank, field_name="order_rank", min_value=1, max_value=1000, exc_cls=SupplyCiAndCompositionClosureError)


@dataclass(frozen=True, slots=True)
class SupplyCloudCompositionWiringSpec:
    """Declarative reachability & DI closure checklist for container.py and app.py."""

    gateway_env_validator_wired: bool
    gateway_healthz_returns_503_on_cloud_unconfigured_db: bool
    gateway_cors_localhost_default_removed_in_cloud: bool
    gateway_coord_extractor_mandatory_in_cloud: bool
    cartridge_assembly_use_case_wired_count: int
    foundry_embedding_adapter_wired_count: int
    foundry_guild_specialists_wired_count: int
    companion_driving_ports_wired_count: int
    singleton_azure_credential_shared: bool
    job_wakeup_port_wired_count: int
    demand_rfq_factory_registered: bool
    demand_uat_factory_registered: bool
    compiler_direct_migration_dsn_read_retired: bool
    triage_default_deployment: str
    triage_endpoint_reads_supply_first: bool
    triage_cloud_silent_fallback_removed: bool
    llm_triage_raw_openai_bypass_retired: bool

    def __post_init__(self) -> None:
        for bname, bval in (
            ("gateway_env_validator_wired", self.gateway_env_validator_wired),
            ("gateway_healthz_returns_503_on_cloud_unconfigured_db", self.gateway_healthz_returns_503_on_cloud_unconfigured_db),
            ("gateway_cors_localhost_default_removed_in_cloud", self.gateway_cors_localhost_default_removed_in_cloud),
            ("gateway_coord_extractor_mandatory_in_cloud", self.gateway_coord_extractor_mandatory_in_cloud),
            ("singleton_azure_credential_shared", self.singleton_azure_credential_shared),
            ("demand_rfq_factory_registered", self.demand_rfq_factory_registered),
            ("demand_uat_factory_registered", self.demand_uat_factory_registered),
            ("compiler_direct_migration_dsn_read_retired", self.compiler_direct_migration_dsn_read_retired),
            ("triage_endpoint_reads_supply_first", self.triage_endpoint_reads_supply_first),
            ("triage_cloud_silent_fallback_removed", self.triage_cloud_silent_fallback_removed),
            ("llm_triage_raw_openai_bypass_retired", self.llm_triage_raw_openai_bypass_retired),
        ):
            _check_bool(bval, field_name=bname, exc_cls=SupplyCiAndCompositionClosureError)
        for iname, ival in (
            ("cartridge_assembly_use_case_wired_count", self.cartridge_assembly_use_case_wired_count),
            ("foundry_embedding_adapter_wired_count", self.foundry_embedding_adapter_wired_count),
            ("foundry_guild_specialists_wired_count", self.foundry_guild_specialists_wired_count),
            ("companion_driving_ports_wired_count", self.companion_driving_ports_wired_count),
            ("job_wakeup_port_wired_count", self.job_wakeup_port_wired_count),
        ):
            _check_int(ival, field_name=iname, min_value=0, max_value=64, exc_cls=SupplyCiAndCompositionClosureError)
        _check_str(
            self.triage_default_deployment,
            field_name="triage_default_deployment",
            pattern=_DEPLOYMENT_NAME_RE,
            max_len=64,
            exc_cls=SupplyCiAndCompositionClosureError,
        )


@dataclass(frozen=True, slots=True)
class SupplyCiAndCompositionClosureReceipt:
    """Deterministic audit verdict over deploy-azure.yml CI gates and container.py DI closure."""

    passed: bool
    violation_codes: tuple[str, ...]
    active_wave: SupplyCiActivationWave
    static_gate_count: int
    integration_gate_count: int
    sha_pinned_actions_verified: bool
    migrator_before_rollout_verified: bool
    dual_db_fresh_equals_incremental_verified: bool
    iac_deploy_runbook_documented: bool
    composition_wiring_closure_verified: bool
    sw6_aligned_fitness_suite_count: int
    audited_at_utc: str

    def __post_init__(self) -> None:
        _check_bool(self.passed, field_name="passed", exc_cls=SupplyCiAndCompositionClosureError)
        _check_str_tuple(
            self.violation_codes,
            field_name="violation_codes",
            pattern=_VIOLATION_CODE_RE,
            max_len=96,
            exc_cls=SupplyCiAndCompositionClosureError,
        )
        if not isinstance(self.active_wave, SupplyCiActivationWave):
            raise SupplyCiAndCompositionClosureError("INVALID_ACTIVE_WAVE")
        _check_int(self.static_gate_count, field_name="static_gate_count", min_value=0, max_value=128, exc_cls=SupplyCiAndCompositionClosureError)
        _check_int(self.integration_gate_count, field_name="integration_gate_count", min_value=0, max_value=128, exc_cls=SupplyCiAndCompositionClosureError)
        _check_int(self.sw6_aligned_fitness_suite_count, field_name="sw6_aligned_fitness_suite_count", min_value=0, max_value=128, exc_cls=SupplyCiAndCompositionClosureError)
        for bname, bval in (
            ("sha_pinned_actions_verified", self.sha_pinned_actions_verified),
            ("migrator_before_rollout_verified", self.migrator_before_rollout_verified),
            ("dual_db_fresh_equals_incremental_verified", self.dual_db_fresh_equals_incremental_verified),
            ("iac_deploy_runbook_documented", self.iac_deploy_runbook_documented),
            ("composition_wiring_closure_verified", self.composition_wiring_closure_verified),
        ):
            _check_bool(bval, field_name=bname, exc_cls=SupplyCiAndCompositionClosureError)
        validate_strict_utc_timestamp(self.audited_at_utc, field_name="audited_at_utc")
        if self.passed:
            if len(self.violation_codes) != 0:
                raise SupplyCiAndCompositionClosureError("PASSED_RECEIPT_HAS_VIOLATIONS")
            if (
                not self.sha_pinned_actions_verified
                or not self.migrator_before_rollout_verified
                or not self.dual_db_fresh_equals_incremental_verified
                or not self.iac_deploy_runbook_documented
                or not self.composition_wiring_closure_verified
                or self.sw6_aligned_fitness_suite_count != SUPPLY_CLOUD_SW6_ALIGNED_FITNESS_SUITE_COUNT
            ):
                raise SupplyCiAndCompositionClosureError("PASSED_RECEIPT_INCOMPLETE_VERIFICATION")
        elif len(self.violation_codes) == 0:
            raise SupplyCiAndCompositionClosureError("FAILED_RECEIPT_MISSING_VIOLATIONS")


@dataclass(frozen=True, slots=True)
class SupplyCloudClosureSummaryRecord:
    """Consolidated 3-gate closure summary for Ring-0 module slot 26."""

    bicep_receipt: SupplyBicepIamAndFoundryAuditReceipt
    worker_env_receipt: SupplyWorkerAndEnvClosureAuditReceipt
    ci_composition_receipt: SupplyCiAndCompositionClosureReceipt
    all_gates_passed: bool
    total_violation_count: int
    ring0_module_slot: int

    def __post_init__(self) -> None:
        if not isinstance(self.bicep_receipt, SupplyBicepIamAndFoundryAuditReceipt):
            raise SupplyCloudContractError("INVALID_BICEP_RECEIPT")
        if not isinstance(self.worker_env_receipt, SupplyWorkerAndEnvClosureAuditReceipt):
            raise SupplyCloudContractError("INVALID_WORKER_ENV_RECEIPT")
        if not isinstance(self.ci_composition_receipt, SupplyCiAndCompositionClosureReceipt):
            raise SupplyCloudContractError("INVALID_CI_COMPOSITION_RECEIPT")
        _check_bool(self.all_gates_passed, field_name="all_gates_passed")
        _check_int(self.total_violation_count, field_name="total_violation_count", min_value=0, max_value=10000)
        _check_int(
            self.ring0_module_slot,
            field_name="ring0_module_slot",
            min_value=SUPPLY_CLOUD_RING0_MODULE_SLOT,
            max_value=SUPPLY_CLOUD_RING0_MODULE_SLOT,
        )
        expected_passed = (
            self.bicep_receipt.passed
            and self.worker_env_receipt.passed
            and self.ci_composition_receipt.passed
        )
        if self.all_gates_passed is not expected_passed:
            raise SupplyCloudContractError("SUMMARY_ALL_GATES_PASSED_MISMATCH")
        expected_total = (
            len(self.bicep_receipt.violation_codes)
            + len(self.worker_env_receipt.violation_codes)
            + len(self.ci_composition_receipt.violation_codes)
        )
        if self.total_violation_count != expected_total:
            raise SupplyCloudContractError("SUMMARY_TOTAL_VIOLATION_COUNT_MISMATCH")


def compute_supply_b2sv2_steady_state_connections(
    *,
    workloads: tuple[SupplyBicepWorkloadContractSpec, ...],
    keda_scaler_slots: int = SUPPLY_CLOUD_KEDA_SCALER_SLOTS,
    pg_admin_reserve_slots: int = SUPPLY_CLOUD_PG_ADMIN_RESERVE_SLOTS,
) -> int:
    """Computes exact integer PG16 steady-state connection consumption across all ACA workloads."""
    if not isinstance(workloads, tuple) or len(workloads) == 0:
        raise SupplyBicepTopologyViolationError("EMPTY_WORKLOADS")
    _check_int(keda_scaler_slots, field_name="keda_scaler_slots", min_value=0, max_value=16, exc_cls=SupplyBicepTopologyViolationError)
    _check_int(pg_admin_reserve_slots, field_name="pg_admin_reserve_slots", min_value=0, max_value=16, exc_cls=SupplyBicepTopologyViolationError)
    runtime_sum = 0
    for wl in workloads:
        if not isinstance(wl, SupplyBicepWorkloadContractSpec):
            raise SupplyBicepTopologyViolationError("INVALID_WORKLOAD_SPEC")
        runtime_sum += wl.max_concurrent_pods * wl.pg_pool_max_size
    return runtime_sum + keda_scaler_slots + pg_admin_reserve_slots


def resolve_supply_triage_endpoint_with_alias(
    env_entries: tuple[tuple[str, str], ...],
    *,
    is_cloud: bool,
) -> str:
    """Resolves Supply triage Foundry endpoint preferring SUPPLY over TRIAGE alias and failing closed in cloud."""
    _check_bool(is_cloud, field_name="is_cloud", exc_cls=SupplyWorkerBootContractError)
    if not isinstance(env_entries, tuple):
        raise SupplyWorkerBootContractError("INVALID_ENV_ENTRIES")
    env_map: dict[str, str] = {}
    for pair in env_entries:
        if not isinstance(pair, tuple) or len(pair) != 2:
            raise SupplyWorkerBootContractError("INVALID_ENV_PAIR")
        key, raw_val = pair
        _check_str(key, field_name="env_key", pattern=_ENV_KEY_RE, max_len=96, exc_cls=SupplyWorkerBootContractError)
        if key in env_map:
            raise SupplyWorkerBootContractError(f"DUPLICATE_ENV_KEY:{key}")
        if not isinstance(raw_val, str):
            raise SupplyWorkerBootContractError(f"INVALID_ENV_VALUE:{key}")
        if _CONTROL_OR_SEP_RE.search(raw_val) is not None:
            raise SupplyWorkerBootContractError(f"CONTROL_CHAR_FORBIDDEN:{key}")
        env_map[key] = raw_val.strip()

    api_key = env_map.get(SUPPLY_RUNTIME_ENV_TRIAGE_API_KEY, "")
    if is_cloud and api_key:
        raise SupplyWorkerBootContractError("FATAL_SECURITY_FUSE_STATIC_TRIAGE_API_KEY_FORBIDDEN_IN_CLOUD")

    primary = env_map.get(SUPPLY_RUNTIME_ENV_SUPPLY_ENDPOINT_KEY, "")
    alias = env_map.get(SUPPLY_RUNTIME_ENV_TRIAGE_ALIAS_KEY, "")
    resolved = primary or alias
    if not resolved:
        if is_cloud:
            raise SupplyWorkerBootContractError("FATAL_CLOUD_CONFIG_MISSING_SUPPLY_TRIAGE_ENDPOINT")
        return ""
    if len(resolved) > 512 or _HTTPS_URL_RE.fullmatch(resolved) is None:
        raise SupplyWorkerBootContractError("NON_HTTPS_FOUNDRY_ENDPOINT_FORBIDDEN")
    return resolved


def classify_supply_worker_boot_outcome(check: SupplyWorkerBootCheckSpec) -> SupplyWorkerBootOutcome:
    """Deterministically classifies one ACA worker boot observation."""
    if not isinstance(check, SupplyWorkerBootCheckSpec):
        raise SupplyWorkerBootContractError("INVALID_WORKER_BOOT_CHECK")
    if check.post_predicate_stage_override_present:
        return SupplyWorkerBootOutcome.FAILED_CLOSED_PROHIBITED_OVERRIDE
    if check.is_cloud_environment:
        if len(check.missing_required_env_keys) > 0:
            return SupplyWorkerBootOutcome.FAILED_CLOSED_MISSING_ENV
        if not check.runtime_factory_registered:
            return SupplyWorkerBootOutcome.FAILED_CLOSED_UNWIRED_FACTORY
        return SupplyWorkerBootOutcome.READY_EXECUTED
    if len(check.missing_required_env_keys) > 0 or not check.runtime_factory_registered:
        return SupplyWorkerBootOutcome.LOCAL_OFFLINE_SKIP
    return SupplyWorkerBootOutcome.READY_EXECUTED


def evaluate_supply_bicep_iam_and_foundry_topology(
    audit: SupplyBicepIamAndFoundryAuditInput,
) -> SupplyBicepIamAndFoundryAuditReceipt:
    """Evaluates Bicep 5-identity IAM, 75%/25% Foundry split, PG 64<=78 budget, and canary triple fix."""
    if not isinstance(audit, SupplyBicepIamAndFoundryAuditInput):
        raise SupplyBicepTopologyViolationError("INVALID_AUDIT_INPUT")

    violations: list[str] = []
    if tuple(sorted(audit.infra_filenames)) != SUPPLY_BICEP_CANONICAL_INFRA_FILES:
        violations.append("BICEP_INFRA_FILE_ROSTER_DRIFT")
    if tuple(sorted(audit.prod_bicepparam_env_vars)) != SUPPLY_BICEP_PROD_PARAM_REQUIRED_ENV_VARS:
        violations.append("BICEPPARAM_REQUIRED_ENV_DRIFT")

    by_id: dict[SupplyBicepWorkloadId, SupplyBicepWorkloadContractSpec] = {
        wl.workload_id: wl for wl in audit.workloads
    }
    expected_identity_map: dict[SupplyBicepWorkloadId, SupplyCloudIdentityId] = {
        SupplyBicepWorkloadId.WORKBENCH_GATEWAY: SupplyCloudIdentityId.ID_WORKBENCH_SUPPLY,
        SupplyBicepWorkloadId.SCHEMA_MIGRATOR_JOB: SupplyCloudIdentityId.ID_WORKBENCH_SUPPLY,
        SupplyBicepWorkloadId.SUPPLY_INGESTION_JOB: SupplyCloudIdentityId.ID_SUPPLY_INGESTION,
        SupplyBicepWorkloadId.SUPPLY_COMPILER_JOB: SupplyCloudIdentityId.ID_COMPILER,
        SupplyBicepWorkloadId.DEMAND_RFQ_JOB: SupplyCloudIdentityId.ID_DEMAND_RFQ,
        SupplyBicepWorkloadId.CANARY_EVAL_JOB: SupplyCloudIdentityId.ID_CANARY_HOLDOUT,
    }
    expected_pool_map: dict[SupplyBicepWorkloadId, SupplyCloudFoundryPool] = {
        SupplyBicepWorkloadId.WORKBENCH_GATEWAY: SupplyCloudFoundryPool.DEMAND_LIVE_75PCT,
        SupplyBicepWorkloadId.SCHEMA_MIGRATOR_JOB: SupplyCloudFoundryPool.NONE_MIGRATOR_ONLY,
        SupplyBicepWorkloadId.SUPPLY_INGESTION_JOB: SupplyCloudFoundryPool.SUPPLY_BATCH_25PCT,
        SupplyBicepWorkloadId.SUPPLY_COMPILER_JOB: SupplyCloudFoundryPool.SUPPLY_BATCH_25PCT,
        SupplyBicepWorkloadId.DEMAND_RFQ_JOB: SupplyCloudFoundryPool.DEMAND_LIVE_75PCT,
        SupplyBicepWorkloadId.CANARY_EVAL_JOB: SupplyCloudFoundryPool.SUPPLY_BATCH_25PCT,
    }

    if set(by_id.keys()) != set(expected_identity_map.keys()):
        violations.append("BICEP_WORKLOAD_SET_INCOMPLETE")

    foundry_pool_ok = True
    for wid, exp_id in expected_identity_map.items():
        wl = by_id.get(wid)
        if wl is None:
            foundry_pool_ok = False
            continue
        if wl.identity_id is not exp_id:
            violations.append(f"IDENTITY_MISMATCH_{wid.name}")
        exp_pool = expected_pool_map[wid]
        if wl.foundry_pool is not exp_pool:
            foundry_pool_ok = False
            violations.append(f"FOUNDRY_POOL_MISMATCH_{wid.name}")
        env_set = set(wl.declared_env_keys)
        if exp_pool is SupplyCloudFoundryPool.DEMAND_LIVE_75PCT:
            if SUPPLY_RUNTIME_ENV_DEMAND_ENDPOINT_KEY not in env_set:
                foundry_pool_ok = False
                violations.append(f"MISSING_DEMAND_ENDPOINT_{wid.name}")
            if SUPPLY_RUNTIME_ENV_SUPPLY_ENDPOINT_KEY in env_set:
                foundry_pool_ok = False
                violations.append(f"CROSS_POOL_SUPPLY_LEAK_{wid.name}")
        elif exp_pool is SupplyCloudFoundryPool.SUPPLY_BATCH_25PCT:
            if SUPPLY_RUNTIME_ENV_SUPPLY_ENDPOINT_KEY not in env_set:
                foundry_pool_ok = False
                violations.append(f"MISSING_SUPPLY_ENDPOINT_{wid.name}")
            if SUPPLY_RUNTIME_ENV_DEMAND_ENDPOINT_KEY in env_set:
                foundry_pool_ok = False
                violations.append(f"CROSS_POOL_DEMAND_LEAK_{wid.name}")
        else:
            if (
                SUPPLY_RUNTIME_ENV_DEMAND_ENDPOINT_KEY in env_set
                or SUPPLY_RUNTIME_ENV_SUPPLY_ENDPOINT_KEY in env_set
            ):
                foundry_pool_ok = False
                violations.append("MIGRATOR_FOUNDRY_ENDPOINT_FORBIDDEN")

    steady_pg = compute_supply_b2sv2_steady_state_connections(
        workloads=audit.workloads,
        keda_scaler_slots=audit.keda_scaler_slots,
        pg_admin_reserve_slots=audit.pg_admin_reserve_slots,
    )
    if steady_pg > audit.pg_b2sv2_hard_ceiling or audit.pg_b2sv2_hard_ceiling != SUPPLY_CLOUD_B2SV2_HARD_CEILING:
        violations.append("PG_B2SV2_CONNECTION_CEILING_EXCEEDED")
    if steady_pg != SUPPLY_CLOUD_B2SV2_STEADY_STATE_BUDGET:
        violations.append("PG_B2SV2_BUDGET_DRIFT_FROM_64")

    if audit.holdout_sp_reader_grant_count != SUPPLY_CLOUD_HOLDOUT_SP_READER_GRANTS:
        violations.append("HOLDOUT_SP_READER_GRANT_COUNT_BREACH")

    canary_wl = by_id.get(SupplyBicepWorkloadId.CANARY_EVAL_JOB)
    canary_cmd_ok = False
    canary_parallelism_ok = False
    if canary_wl is not None:
        toks = canary_wl.command_tokens
        for idx in range(len(toks) - 1):
            if toks[idx] == "--worker-mode" and toks[idx + 1] == "all":
                canary_cmd_ok = True
                break
        canary_parallelism_ok = canary_wl.max_concurrent_pods == SUPPLY_CLOUD_CANARY_PARALLELISM

    canary_triple_ok = (
        audit.canary_dev55_rbac_is_contributor
        and audit.canary_dev55_depends_on_wired
        and audit.canary_dev55_sas_isolated_on_canary_kv
        and audit.supply_dev55_sas_remains_readonly
        and canary_cmd_ok
        and canary_parallelism_ok
    )
    if not audit.canary_dev55_rbac_is_contributor:
        violations.append("CANARY_DEV55_RBAC_NOT_CONTRIBUTOR")
    if not audit.canary_dev55_depends_on_wired:
        violations.append("CANARY_DEV55_DEPENDS_ON_MISSING")
    if not audit.canary_dev55_sas_isolated_on_canary_kv:
        violations.append("CANARY_DEV55_SAS_NOT_ISOLATED")
    if not audit.supply_dev55_sas_remains_readonly:
        violations.append("SUPPLY_DEV55_SAS_PRIVILEGE_ESCALATION")
    if not canary_cmd_ok:
        violations.append("CANARY_WORKER_MODE_ALL_MISSING")
    if not canary_parallelism_ok:
        violations.append("CANARY_PARALLELISM_DRIFT")

    migrator_wl = by_id.get(SupplyBicepWorkloadId.SCHEMA_MIGRATOR_JOB)
    migrator_narrowed = False
    if migrator_wl is not None:
        forbidden_attached = set(migrator_wl.declared_secret_refs) & set(SUPPLY_BICEP_MIGRATOR_FORBIDDEN_SECRETS)
        migrator_narrowed = (
            len(forbidden_attached) == 0
            and migrator_wl.direct_migration_dsn_permitted
            and SUPPLY_RUNTIME_ENV_DIRECT_MIGRATION_DSN_KEY in migrator_wl.declared_env_keys
        )
    if not migrator_narrowed:
        violations.append("MIGRATOR_SECRETS_OVER_SCOPED")

    compiler_wl = by_id.get(SupplyBicepWorkloadId.SUPPLY_COMPILER_JOB)
    compiler_dsn_excluded = (
        compiler_wl is not None
        and (not compiler_wl.direct_migration_dsn_permitted)
        and (SUPPLY_RUNTIME_ENV_DIRECT_MIGRATION_DSN_KEY not in compiler_wl.declared_env_keys)
    )
    if not compiler_dsn_excluded:
        violations.append("COMPILER_DIRECT_MIGRATION_DSN_LEAK")

    for non_migrator in (
        SupplyBicepWorkloadId.WORKBENCH_GATEWAY,
        SupplyBicepWorkloadId.SUPPLY_INGESTION_JOB,
        SupplyBicepWorkloadId.DEMAND_RFQ_JOB,
        SupplyBicepWorkloadId.CANARY_EVAL_JOB,
    ):
        wl_nm = by_id.get(non_migrator)
        if wl_nm is not None and (
            wl_nm.direct_migration_dsn_permitted
            or SUPPLY_RUNTIME_ENV_DIRECT_MIGRATION_DSN_KEY in wl_nm.declared_env_keys
        ):
            violations.append(f"NON_MIGRATOR_DIRECT_DSN_LEAK_{non_migrator.name}")

    zero_warnings_ok = (
        (not audit.foundry_duplicate_ingestion_identity_present)
        and (not audit.foundry_unused_primary_location_present)
        and audit.foundry_orphan_ingestion_outputs_count == 0
        and audit.bicep_warning_count == 0
        and audit.bicep_error_count == 0
    )
    if audit.foundry_duplicate_ingestion_identity_present:
        violations.append("FOUNDRY_DUPLICATE_INGESTION_IDENTITY")
    if audit.foundry_unused_primary_location_present:
        violations.append("FOUNDRY_UNUSED_PRIMARY_LOCATION_WARNING")
    if audit.foundry_orphan_ingestion_outputs_count != 0:
        violations.append("FOUNDRY_ORPHAN_INGESTION_OUTPUTS")
    if audit.bicep_warning_count != 0 or audit.bicep_error_count != 0:
        violations.append("BICEP_COMPILE_WARNINGS_OR_ERRORS")

    unique_violations = tuple(sorted(set(violations)))
    return SupplyBicepIamAndFoundryAuditReceipt(
        passed=len(unique_violations) == 0,
        violation_codes=unique_violations,
        infra_file_count=len(audit.infra_filenames),
        prod_bicepparam_env_var_count=len(audit.prod_bicepparam_env_vars),
        steady_state_pg_connections=steady_pg,
        pg_b2sv2_hard_ceiling=audit.pg_b2sv2_hard_ceiling,
        holdout_sp_reader_grant_count=audit.holdout_sp_reader_grant_count,
        foundry_pool_isolation_verified=foundry_pool_ok,
        canary_triple_fix_verified=canary_triple_ok,
        migrator_secrets_narrowed=migrator_narrowed,
        compiler_direct_dsn_excluded=compiler_dsn_excluded,
        zero_bicep_warnings_verified=zero_warnings_ok,
        audited_at_utc=audit.audited_at_utc,
    )


def evaluate_supply_runtime_env_and_worker_closure(
    *,
    entries: tuple[SupplyRuntimeEnvClassificationEntry, ...],
    ast_read_env_keys: tuple[str, ...],
    bicep_declared_by_workload: tuple[tuple[SupplyBicepWorkloadId, tuple[str, ...]], ...],
    worker_checks: tuple[SupplyWorkerBootCheckSpec, ...],
    triage_default_deployment: str,
    audited_at_utc: str,
) -> SupplyWorkerAndEnvClosureAuditReceipt:
    """Evaluates runtime_env_contract bijection, Bicep subset closure, triage alias, and 4-worker fail-closed boot."""
    if not isinstance(entries, tuple) or len(entries) == 0:
        raise SupplyWorkerBootContractError("EMPTY_ENV_CONTRACT_ENTRIES")
    _check_str_tuple(ast_read_env_keys, field_name="ast_read_env_keys", pattern=_ENV_KEY_RE, max_len=96, exc_cls=SupplyWorkerBootContractError)
    if not isinstance(bicep_declared_by_workload, tuple) or len(bicep_declared_by_workload) == 0:
        raise SupplyWorkerBootContractError("EMPTY_BICEP_WORKLOAD_MAP")
    if not isinstance(worker_checks, tuple) or len(worker_checks) == 0:
        raise SupplyWorkerBootContractError("EMPTY_WORKER_CHECKS")
    _check_str(triage_default_deployment, field_name="triage_default_deployment", pattern=_DEPLOYMENT_NAME_RE, max_len=64, exc_cls=SupplyWorkerBootContractError)
    validate_strict_utc_timestamp(audited_at_utc, field_name="audited_at_utc")

    violations: list[str] = []
    classified_keys: set[str] = set()
    required_by_workload: dict[SupplyBicepWorkloadId, set[str]] = {}
    local_only_keys: set[str] = set()
    triage_alias_preserved = False

    for entry in entries:
        if not isinstance(entry, SupplyRuntimeEnvClassificationEntry):
            raise SupplyWorkerBootContractError("INVALID_ENV_ENTRY")
        if entry.env_key in classified_keys:
            violations.append("DUPLICATE_ENV_CLASSIFICATION")
        classified_keys.add(entry.env_key)
        if entry.category is SupplyRuntimeEnvCategory.REQUIRED_CLOUD:
            for wid in entry.target_workloads:
                required_by_workload.setdefault(wid, set()).add(entry.env_key)
        elif entry.category is SupplyRuntimeEnvCategory.WORKSTATION_ONLY:
            local_only_keys.add(entry.env_key)
        elif entry.category is SupplyRuntimeEnvCategory.FALLBACK_ALIAS:
            if (
                entry.env_key == SUPPLY_RUNTIME_ENV_TRIAGE_ALIAS_KEY
                and entry.canonical_alias_target == SUPPLY_RUNTIME_ENV_SUPPLY_ENDPOINT_KEY
            ):
                triage_alias_preserved = True

    ast_key_set = set(ast_read_env_keys)
    unclassified = sorted(ast_key_set - classified_keys)
    stale = sorted(classified_keys - ast_key_set)
    if unclassified:
        violations.append("UNCLASSIFIED_RUNTIME_ENV_KEYS")
    if stale:
        violations.append("STALE_RUNTIME_ENV_CONTRACT_KEYS")

    if not triage_alias_preserved:
        violations.append("TRIAGE_FALLBACK_ALIAS_MISSING")

    for req_local in SUPPLY_RUNTIME_ENV_LOCAL_ONLY_REQUIRED_KEYS:
        if req_local not in local_only_keys:
            violations.append("LOCAL_DEV_ONLY_KEY_MISCLASSIFIED")
            break

    triage_deploy_ok = triage_default_deployment == SUPPLY_CLOUD_CANONICAL_TRIAGE_DEPLOYMENT
    if not triage_deploy_ok:
        violations.append("TRIAGE_DEFAULT_DEPLOYMENT_NON_CANONICAL")

    bicep_map: dict[SupplyBicepWorkloadId, set[str]] = {}
    for pair in bicep_declared_by_workload:
        if not isinstance(pair, tuple) or len(pair) != 2:
            raise SupplyWorkerBootContractError("INVALID_BICEP_ENV_PAIR")
        wid, keys = pair
        if not isinstance(wid, SupplyBicepWorkloadId):
            raise SupplyWorkerBootContractError("INVALID_BICEP_WORKLOAD_ID")
        _check_str_tuple(keys, field_name="bicep_keys", pattern=_ENV_KEY_RE, max_len=96, exc_cls=SupplyWorkerBootContractError)
        if wid in bicep_map:
            raise SupplyWorkerBootContractError(f"DUPLICATE_BICEP_WORKLOAD:{wid}")
        bicep_map[wid] = set(keys)

    expected_runtime_workloads: set[SupplyBicepWorkloadId] = {
        SupplyBicepWorkloadId.WORKBENCH_GATEWAY,
        SupplyBicepWorkloadId.DEMAND_RFQ_JOB,
        SupplyBicepWorkloadId.SUPPLY_INGESTION_JOB,
        SupplyBicepWorkloadId.SUPPLY_COMPILER_JOB,
        SupplyBicepWorkloadId.CANARY_EVAL_JOB,
    }
    if set(bicep_map.keys()) != expected_runtime_workloads:
        violations.append("RUNTIME_WORKLOAD_COVERAGE_INCOMPLETE")

    bicep_missing_count = 0
    for wid, req_keys in required_by_workload.items():
        declared = bicep_map.get(wid)
        if declared is None:
            bicep_missing_count += len(req_keys)
            violations.append(f"BICEP_WORKLOAD_MISSING_{wid.name}")
            continue
        missing = req_keys - declared
        if missing:
            bicep_missing_count += len(missing)
            violations.append(f"BICEP_ENV_SUBSET_GAP_{wid.name}")

    expected_workers: set[SupplyWorkerKind] = {
        SupplyWorkerKind.CATALOG_INGESTION,
        SupplyWorkerKind.CATALOG_COMPILER,
        SupplyWorkerKind.CANARY_EVAL,
        SupplyWorkerKind.DEMAND_RFQ,
    }
    seen_workers: set[SupplyWorkerKind] = set()
    all_workers_fail_closed = True
    canary_seen = False
    canary_multitenant_ok = True
    contributor_sas_ok = True

    for check in worker_checks:
        if not isinstance(check, SupplyWorkerBootCheckSpec):
            raise SupplyWorkerBootContractError("INVALID_WORKER_CHECK")
        if check.worker_kind in seen_workers:
            all_workers_fail_closed = False
            violations.append("DUPLICATE_WORKER_BOOT_CHECK")
        seen_workers.add(check.worker_kind)
        if not check.is_cloud_environment:
            all_workers_fail_closed = False
            violations.append(f"WORKER_NOT_AUDITED_IN_CLOUD_{check.worker_kind.name}")
        if not check.env_validator_invoked_at_boot:
            all_workers_fail_closed = False
            violations.append(f"ENV_VALIDATOR_UNINVOKED_{check.worker_kind.name}")
        if check.post_predicate_stage_override_present:
            all_workers_fail_closed = False
            violations.append(f"DEPLOYMENT_STAGE_OVERRIDE_{check.worker_kind.name}")
        if check.broad_exception_exit_zero_swallow_count > 0:
            all_workers_fail_closed = False
            violations.append(f"DRAIN_EXCEPTION_SWALLOW_{check.worker_kind.name}")
        if check.legacy_triage_cli_alias_present:
            all_workers_fail_closed = False
            violations.append(f"LEGACY_TRIAGE_CLI_ALIAS_{check.worker_kind.name}")
        if check.is_cloud_environment:
            if (len(check.missing_required_env_keys) > 0 or not check.runtime_factory_registered) and check.exit_code == 0:
                all_workers_fail_closed = False
                violations.append(f"CLOUD_SILENT_EXIT_ZERO_{check.worker_kind.name}")
        if check.worker_kind is SupplyWorkerKind.CANARY_EVAL:
            canary_seen = True
            if not (
                check.canary_multi_tenant_discovery_enabled
                and check.canary_parallelism_advisory_fence_enabled
            ):
                canary_multitenant_ok = False
                violations.append("CANARY_MULTITENANT_OR_FENCE_MISSING")
        if check.blob_access_mode is SupplyCloudBlobAccessMode.CONTRIBUTOR_CONTAINER_SAS:
            if not check.contributor_sas_client_wired:
                contributor_sas_ok = False
                violations.append(f"CONTRIBUTOR_SAS_UNWIRED_{check.worker_kind.name}")

    if not canary_seen:
        canary_multitenant_ok = False
    if seen_workers != expected_workers:
        all_workers_fail_closed = False
        violations.append("WORKER_BOOT_COVERAGE_INCOMPLETE")

    unique_violations = tuple(sorted(set(violations)))
    return SupplyWorkerAndEnvClosureAuditReceipt(
        passed=len(unique_violations) == 0,
        violation_codes=unique_violations,
        workload_count_audited=len(bicep_map),
        worker_count_audited=len(seen_workers),
        unclassified_env_key_count=len(unclassified),
        stale_contract_env_key_count=len(stale),
        bicep_env_subset_missing_count=bicep_missing_count,
        triage_alias_preserved=triage_alias_preserved,
        triage_default_deployment_canonical=triage_deploy_ok,
        all_workers_fail_closed_in_cloud=all_workers_fail_closed,
        canary_multitenant_and_fenced=canary_multitenant_ok,
        contributor_sas_mode_wired=contributor_sas_ok,
        audited_at_utc=audited_at_utc,
    )


def evaluate_supply_ci_and_composition_closure(
    *,
    active_wave: SupplyCiActivationWave,
    gates: tuple[SupplyCiGateSpec, ...],
    sha_pinned_actions_verified: bool,
    migrator_before_rollout_verified: bool,
    dual_db_fresh_equals_incremental_verified: bool,
    iac_deploy_runbook_documented: bool,
    composition_wiring: SupplyCloudCompositionWiringSpec,
    sw6_aligned_fitness_suites: tuple[str, ...],
    audited_at_utc: str,
) -> SupplyCiAndCompositionClosureReceipt:
    """Evaluates wave-ordered CI gate activation and full SW-6 composition-root DI closure."""
    if not isinstance(active_wave, SupplyCiActivationWave):
        raise SupplyCiAndCompositionClosureError("INVALID_ACTIVE_WAVE")
    if not isinstance(gates, tuple) or len(gates) == 0:
        raise SupplyCiAndCompositionClosureError("EMPTY_CI_GATES")
    for bname, bval in (
        ("sha_pinned_actions_verified", sha_pinned_actions_verified),
        ("migrator_before_rollout_verified", migrator_before_rollout_verified),
        ("dual_db_fresh_equals_incremental_verified", dual_db_fresh_equals_incremental_verified),
        ("iac_deploy_runbook_documented", iac_deploy_runbook_documented),
    ):
        _check_bool(bval, field_name=bname, exc_cls=SupplyCiAndCompositionClosureError)
    if not isinstance(composition_wiring, SupplyCloudCompositionWiringSpec):
        raise SupplyCiAndCompositionClosureError("INVALID_COMPOSITION_WIRING_SPEC")
    _check_relpath_tuple(
        sw6_aligned_fitness_suites,
        field_name="sw6_aligned_fitness_suites",
        max_len=160,
        exc_cls=SupplyCiAndCompositionClosureError,
    )
    validate_strict_utc_timestamp(audited_at_utc, field_name="audited_at_utc")

    wave_rank: dict[SupplyCiActivationWave, int] = {
        SupplyCiActivationWave.WAVE_2A_BACKEND_IAC: 1,
        SupplyCiActivationWave.WAVE_2B_GLASSBOX_SPA: 2,
        SupplyCiActivationWave.WAVE_3_FINAL_SEAL: 3,
    }
    cur_rank = wave_rank[active_wave]

    violations: list[str] = []
    by_gate_id: dict[str, SupplyCiGateSpec] = {}
    static_count = 0
    integ_count = 0
    for gate in gates:
        if not isinstance(gate, SupplyCiGateSpec):
            raise SupplyCiAndCompositionClosureError("INVALID_CI_GATE")
        if gate.gate_id in by_gate_id:
            violations.append("DUPLICATE_CI_GATE_ID")
        by_gate_id[gate.gate_id] = gate
        if gate.present_in_workflow:
            if "static" in gate.ci_job_name:
                static_count += 1
            elif "integration" in gate.ci_job_name:
                integ_count += 1
        if wave_rank[gate.activation_wave] <= cur_rank and not gate.present_in_workflow:
            violations.append(f"MISSING_ACTIVE_CI_GATE_{gate.gate_id.upper().replace('-', '_')}")

    mandatory_2a = (
        "export_demand_openapi",
        "export_supply_openapi",
        "supply_wire_bicep_iam_fitness",
        "wall5_holdout_purification",
        "worker_boot_smoke_4",
        "npm_check_openapi",
        "npm_build",
        "dual_db_fresh_eq_incremental",
        "supply_unit_integration_e2e_discovery",
    )
    for req_id in mandatory_2a:
        if req_id not in by_gate_id or not by_gate_id[req_id].present_in_workflow:
            violations.append(f"REQUIRED_GATE_ABSENT_{req_id.upper()}")

    g_dem = by_gate_id.get("npm_check_openapi")
    g_bld = by_gate_id.get("npm_build")
    if g_dem is not None and g_bld is not None and not (g_dem.order_rank < g_bld.order_rank):
        violations.append("NPM_CHECK_OPENAPI_ORDER_VIOLATION")

    if cur_rank >= 3:
        g_sup = by_gate_id.get("npm_check_supply_openapi")
        if g_sup is None or not g_sup.present_in_workflow:
            violations.append("WAVE_3_SUPPLY_OPENAPI_NPM_CHECK_MISSING")
        elif g_dem is not None and g_bld is not None:
            if not (g_dem.order_rank < g_sup.order_rank < g_bld.order_rank):
                violations.append("NPM_CHECK_SUPPLY_OPENAPI_ORDER_VIOLATION")
        g_inv = by_gate_id.get("supply_redo_invariants_static")
        if g_inv is None or not g_inv.present_in_workflow:
            violations.append("WAVE_3_SUPPLY_INVARIANTS_GATE_MISSING")

    if not sha_pinned_actions_verified:
        violations.append("CI_UNPINNED_GITHUB_ACTIONS")
    if not migrator_before_rollout_verified:
        violations.append("CI_MIGRATOR_BARRIER_VIOLATION")
    if not dual_db_fresh_equals_incremental_verified:
        violations.append("CI_DUAL_DB_COMMUTATIVITY_MISSING")
    if not iac_deploy_runbook_documented:
        violations.append("IAC_DEPLOY_RUNBOOK_MISSING")

    w = composition_wiring
    wiring_ok = (
        w.gateway_env_validator_wired
        and w.gateway_healthz_returns_503_on_cloud_unconfigured_db
        and w.gateway_cors_localhost_default_removed_in_cloud
        and w.gateway_coord_extractor_mandatory_in_cloud
        and w.cartridge_assembly_use_case_wired_count >= 3
        and w.foundry_embedding_adapter_wired_count >= 4
        and w.foundry_guild_specialists_wired_count >= 2
        and w.companion_driving_ports_wired_count == SUPPLY_CLOUD_COMPANION_DRIVING_PORT_COUNT
        and w.singleton_azure_credential_shared
        and w.job_wakeup_port_wired_count >= 4
        and w.demand_rfq_factory_registered
        and w.demand_uat_factory_registered
        and w.compiler_direct_migration_dsn_read_retired
        and w.triage_default_deployment == SUPPLY_CLOUD_CANONICAL_TRIAGE_DEPLOYMENT
        and w.triage_endpoint_reads_supply_first
        and w.triage_cloud_silent_fallback_removed
        and w.llm_triage_raw_openai_bypass_retired
    )
    if not wiring_ok:
        violations.append("COMPOSITION_ROOT_WIRING_INCOMPLETE")

    if tuple(sorted(sw6_aligned_fitness_suites)) != SUPPLY_CI_CANONICAL_SW6_ALIGNED_FITNESS_SUITES:
        violations.append("SW6_ALIGNED_FITNESS_SUITE_ROSTER_DRIFT")

    unique_violations = tuple(sorted(set(violations)))
    return SupplyCiAndCompositionClosureReceipt(
        passed=len(unique_violations) == 0,
        violation_codes=unique_violations,
        active_wave=active_wave,
        static_gate_count=static_count,
        integration_gate_count=integ_count,
        sha_pinned_actions_verified=sha_pinned_actions_verified,
        migrator_before_rollout_verified=migrator_before_rollout_verified,
        dual_db_fresh_equals_incremental_verified=dual_db_fresh_equals_incremental_verified,
        iac_deploy_runbook_documented=iac_deploy_runbook_documented,
        composition_wiring_closure_verified=wiring_ok,
        sw6_aligned_fitness_suite_count=len(sw6_aligned_fitness_suites),
        audited_at_utc=audited_at_utc,
    )


def assemble_supply_cloud_closure_summary(
    *,
    bicep_receipt: SupplyBicepIamAndFoundryAuditReceipt,
    worker_env_receipt: SupplyWorkerAndEnvClosureAuditReceipt,
    ci_composition_receipt: SupplyCiAndCompositionClosureReceipt,
) -> SupplyCloudClosureSummaryRecord:
    """Assembles all 3 Ring-0 #26 audit receipts into one consolidated summary record."""
    if not isinstance(bicep_receipt, SupplyBicepIamAndFoundryAuditReceipt):
        raise SupplyCloudContractError("INVALID_BICEP_RECEIPT")
    if not isinstance(worker_env_receipt, SupplyWorkerAndEnvClosureAuditReceipt):
        raise SupplyCloudContractError("INVALID_WORKER_ENV_RECEIPT")
    if not isinstance(ci_composition_receipt, SupplyCiAndCompositionClosureReceipt):
        raise SupplyCloudContractError("INVALID_CI_COMPOSITION_RECEIPT")
    total_v = (
        len(bicep_receipt.violation_codes)
        + len(worker_env_receipt.violation_codes)
        + len(ci_composition_receipt.violation_codes)
    )
    return SupplyCloudClosureSummaryRecord(
        bicep_receipt=bicep_receipt,
        worker_env_receipt=worker_env_receipt,
        ci_composition_receipt=ci_composition_receipt,
        all_gates_passed=(
            bicep_receipt.passed and worker_env_receipt.passed and ci_composition_receipt.passed
        ),
        total_violation_count=total_v,
        ring0_module_slot=SUPPLY_CLOUD_RING0_MODULE_SLOT,
    )


__all__: tuple[str, ...] = (
    "SUPPLY_BICEP_CANONICAL_INFRA_FILES",
    "SUPPLY_BICEP_MIGRATOR_FORBIDDEN_SECRETS",
    "SUPPLY_BICEP_PROD_PARAM_REQUIRED_ENV_VARS",
    "SUPPLY_CI_CANONICAL_SW6_ALIGNED_FITNESS_SUITES",
    "SUPPLY_CLOUD_B2SV2_HARD_CEILING",
    "SUPPLY_CLOUD_B2SV2_STEADY_STATE_BUDGET",
    "SUPPLY_CLOUD_CANARY_PARALLELISM",
    "SUPPLY_CLOUD_CANONICAL_TRIAGE_DEPLOYMENT",
    "SUPPLY_CLOUD_COMPANION_DRIVING_PORT_COUNT",
    "SUPPLY_CLOUD_HOLDOUT_SP_READER_GRANTS",
    "SUPPLY_CLOUD_KEDA_SCALER_SLOTS",
    "SUPPLY_CLOUD_PG_ADMIN_RESERVE_SLOTS",
    "SUPPLY_CLOUD_PG_BIGINT_MAX",
    "SUPPLY_CLOUD_PG_BIGINT_MIN",
    "SUPPLY_CLOUD_RING0_MODULE_SLOT",
    "SUPPLY_CLOUD_SW6_ALIGNED_FITNESS_SUITE_COUNT",
    "SUPPLY_RUNTIME_ENV_DEMAND_ENDPOINT_KEY",
    "SUPPLY_RUNTIME_ENV_DIRECT_MIGRATION_DSN_KEY",
    "SUPPLY_RUNTIME_ENV_LOCAL_ONLY_REQUIRED_KEYS",
    "SUPPLY_RUNTIME_ENV_SUPPLY_ENDPOINT_KEY",
    "SUPPLY_RUNTIME_ENV_TRIAGE_ALIAS_KEY",
    "SUPPLY_RUNTIME_ENV_TRIAGE_API_KEY",
    "SupplyBicepIamAndFoundryAuditInput",
    "SupplyBicepIamAndFoundryAuditReceipt",
    "SupplyBicepTopologyViolationError",
    "SupplyBicepWorkloadContractSpec",
    "SupplyBicepWorkloadId",
    "SupplyCiActivationWave",
    "SupplyCiAndCompositionClosureError",
    "SupplyCiAndCompositionClosureReceipt",
    "SupplyCiGateSpec",
    "SupplyCloudBlobAccessMode",
    "SupplyCloudClosureSummaryRecord",
    "SupplyCloudCompositionWiringSpec",
    "SupplyCloudContractError",
    "SupplyCloudFoundryPool",
    "SupplyCloudIdentityId",
    "SupplyRuntimeEnvCategory",
    "SupplyRuntimeEnvClassificationEntry",
    "SupplyWorkerAndEnvClosureAuditReceipt",
    "SupplyWorkerBootCheckSpec",
    "SupplyWorkerBootContractError",
    "SupplyWorkerBootOutcome",
    "SupplyWorkerKind",
    "assemble_supply_cloud_closure_summary",
    "classify_supply_worker_boot_outcome",
    "compute_supply_b2sv2_steady_state_connections",
    "evaluate_supply_bicep_iam_and_foundry_topology",
    "evaluate_supply_ci_and_composition_closure",
    "evaluate_supply_runtime_env_and_worker_closure",
    "resolve_supply_triage_endpoint_with_alias",
    "validate_strict_utc_timestamp",
)

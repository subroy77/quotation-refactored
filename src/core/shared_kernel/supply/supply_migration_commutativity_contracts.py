"""Single-owner Ring-0 contracts for Additive Migrations 061..065 Commutativity,
Critical 061..064 Hardening, Exhaustive P-53 RS485, Per-Column Blob URI & NOT VALID Closure.

Layer 0 (`shared_kernel`): imports strictly Python 3.12 stdlib (`0` upward imports,
`0` Any, `0` float, `0` I/O, `0` getattr/hasattr, `0` mutable collection fields).
Coordinates (`RULE-03`): [Row 1 + Row 5 x Col 1 Pure In-Process Ring-0 Core]; Sidecar: NO.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
import hmac
import re
from types import MappingProxyType
from typing import Final

SUPPLY_MIGRATION_COMMUTATIVITY_SCHEMA_VERSION: Final[str] = "supply-migration-commutativity/v1"
BLOB_URI_CHECK_AUDIT_SCHEMA_VERSION: Final[str] = "supply-blob-uri-check-audit/v1"

SEALED_MIGRATION_COUNT_BASELINE: Final[int] = 53
ADDITIVE_MIGRATION_COUNT_TARGET: Final[int] = 5
TARGET_MIGRATION_COUNT_ADDITIVE: Final[int] = 58
SEALED_TABLE_COUNT_BASELINE: Final[int] = 170
ADDITIVE_NET_NEW_TABLE_COUNT: Final[int] = 9
TARGET_TABLE_COUNT_TOTAL: Final[int] = 179

RESERVED_DEMAND_HEADROOM_SLOTS: Final[tuple[int, ...]] = (43, 44, 45, 46, 47, 48, 49)
ADDITIVE_SUPPLY_REDO_SLOTS: Final[tuple[int, ...]] = (61, 62, 63, 64, 65)
CANONICAL_LOCKSTEP_SLOT_SEQUENCE: Final[tuple[int, ...]] = (
    tuple(range(1, 43)) + tuple(range(50, 66))
)
ADDITIVE_TABLE_COUNT_BY_SLOT: Final[tuple[tuple[int, int], ...]] = (
    (61, 3),
    (62, 3),
    (63, 1),
    (64, 2),
    (65, 0),
)

PG_BIGINT_MAX: Final[int] = 9_223_372_036_854_775_807
MAX_BLOB_URI_CHAR_LENGTH: Final[int] = 254
MAX_MIGRATION_SLOT_NUM: Final[int] = 999
MAX_LOCKSTEP_SUITES: Final[int] = 16

P53_CANONICAL_PG16_POSIX_ARE: Final[str] = (
    r"(\mINR\M|\mUSD\M|\mEUR\M|\mGBP\M|\mAED\M|"
    r"\mRs\.\s*[0-9]|\mRs\s+(?!(?:485|232|422)\M)[0-9]|"
    r"₹|€|£|\$\s*[0-9])"
)
P53_CANONICAL_PYTHON_RE: Final[re.Pattern[str]] = re.compile(
    r"(?i)(\bINR\b|\bUSD\b|\bEUR\b|\bGBP\b|\bAED\b|"
    r"\bRs\.\s*[0-9]|\bRs\s+(?!(?:485|232|422)\b)[0-9]|"
    r"₹|€|£|\$\s*[0-9])"
)

P53_EXPECTED_SQL_CONSTRAINT_COUNT: Final[int] = 7
P53_EXPECTED_SQL_PREDICATE_COUNT: Final[int] = 9
BLOB_URI_UNCONSTRAINED_SUPPLY_COUNT: Final[int] = 13
BLOB_URI_UNCONSTRAINED_DEMAND_COUNT: Final[int] = 1
BLOB_URI_UNCONSTRAINED_TOTAL_COUNT: Final[int] = 14
NOT_VALID_CONSTRAINTS_TOTAL_COUNT: Final[int] = 12
COMPOSITE_UNIQUE_PREREQ_COUNT: Final[int] = 5
ANTI_DOUBLED_SHA256_NEW_SIG_COUNT: Final[int] = 8
RING0_CALIBRATION_THRESHOLDS_BPS: Final[tuple[int, int, int]] = (9800, 9500, 8500)

REGIME6_CANONICAL_FUNCTION_NAMES: Final[tuple[str, ...]] = (
    "stage_detached_regime6_epoch_tables",
    "finalize_detached_regime6_epoch_tables",
    "attach_regime6_epoch_partition",
    "ensure_regime6_epoch_partition_for_sealed_epoch",
    "prepare_sealed_regime6_staging_for_tenant",
    "finalize_and_attach_sealed_regime6_for_tenant",
)

PROVISIONED_AZURE_BLOB_CONTAINERS: Final[frozenset[str]] = frozenset(
    {
        "supply-airlock-quarantine",
        "supply-sources-sanitized",
        "supply-extraction-cache",
        "supply-worm-templates",
        "eval-dev55-vault",
        "eval-blind-holdout-vault",
        "demand-rfq-quarantine",
        "demand-rfq-sanitized",
        "demand-issued-worm-offers",
        "supply-v2-commercial-vault",
    }
)

PHANTOM_FORBIDDEN_BLOB_CONTAINERS: Final[frozenset[str]] = frozenset(
    {
        "supply-quarantine-inbound",
        "supply-worm-epochs",
        "supply-worm-cartridges",
    }
)

REQUIRED_LOCKSTEP_TEST_SUITES: Final[frozenset[str]] = frozenset(
    {
        "tests/fitness/test_demand_sql_closure_and_commutativity.py",
        "tests/fitness/test_phase3b_pg16_azurite_and_adapter_parity.py",
        "tests/fitness/test_bug01_029_partition_and_mode5c_gates.py",
    }
)

_HEX_64_RE: Final[re.Pattern[str]] = re.compile(r"\A[0-9a-f]{64}\Z", re.ASCII)
_UUID_LOWER_RE: Final[re.Pattern[str]] = re.compile(
    r"\A[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\Z",
    re.ASCII,
)
_MIGRATION_FILENAME_RE: Final[re.Pattern[str]] = re.compile(
    r"\A(\d{3})_([a-z0-9_]+)\.sql\Z",
    re.ASCII,
)
_PG_IDENTIFIER_RE: Final[re.Pattern[str]] = re.compile(r"\A[a-z][a-z0-9_]{1,62}\Z", re.ASCII)
_BLOB_CONTAINER_RE: Final[re.Pattern[str]] = re.compile(r"\A[a-z0-9][a-z0-9-]{2,62}\Z", re.ASCII)
_ISO_UTC_RE: Final[re.Pattern[str]] = re.compile(
    r"\A\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?Z\Z",
    re.ASCII,
)
_LOCKSTEP_SUITE_PATH_RE: Final[re.Pattern[str]] = re.compile(
    r"\A[a-zA-Z0-9._/-]+\.py\Z",
    re.ASCII,
)
_HOLDOUT_URI_RE: Final[re.Pattern[str]] = re.compile(
    r"(?i)(holdout|blind_holdout|unpaired)"
)
_TENANT_SEG4_URI_RE: Final[re.Pattern[str]] = re.compile(
    r"\Ablob://([a-z0-9][a-z0-9-]{2,62})/([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})/[^\s]+\Z",
    re.ASCII,
)
_QUARANTINE_DUAL_URI_RE: Final[re.Pattern[str]] = re.compile(
    r"\Ablob://(supply-airlock-quarantine|supply-sources-sanitized)/"
    r"(?:staging/([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})/[^\s]+"
    r"|([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})/[^\s]+"
    r"|([0-9a-f]{64}))\Z",
    re.ASCII,
)
_WORM_TEMPLATE_URI_RE: Final[re.Pattern[str]] = re.compile(
    r"\Ablob://(supply-worm-templates)/"
    r"(?:([0-9a-f]{64})|([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})/[^\s]+)\Z",
    re.ASCII,
)
_CLAIM_OR_BLOB_004_URI_RE: Final[re.Pattern[str]] = re.compile(
    r"\A(?:claim://([a-z0-9][a-z0-9_-]{1,62})/([0-9a-f]{64})"
    r"|blob://([a-z0-9][a-z0-9-]{2,62})/(?:([0-9a-f]{64})|([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})/[^\s]+))\Z",
    re.ASCII,
)
_LOOKBEHIND_RE: Final[re.Pattern[str]] = re.compile(r"\(\?<[=!]")


class SupplyMigrationCommutativityError(ValueError):
    """Raised when migration slot topology, immutability, or commutativity invariants fail."""


class BlobUriCheckViolationError(ValueError):
    """Raised when a URI violates its per-column container, tenant-UUID, or airlock fence."""


class P53SqlCheckParityError(ValueError):
    """Raised when a PG16 POSIX ARE regex breaks zero-lookbehind or P-53 canonical parity."""


class SupplyMigrationSlotBand(StrEnum):
    """Canonical slot allocation bands across the 58-migration catalog."""

    SHARED_PLATFORM_001_004 = "SHARED_PLATFORM_001_004"
    SUPPLY_LEGACY_005_029 = "SUPPLY_LEGACY_005_029"
    DEMAND_CORE_030_042 = "DEMAND_CORE_030_042"
    DEMAND_RESERVED_HEADROOM_043_049 = "DEMAND_RESERVED_HEADROOM_043_049"
    POST_DEPLOY_CLOSURE_050_060 = "POST_DEPLOY_CLOSURE_050_060"
    SUPPLY_REDO_ADDITIVE_061_065 = "SUPPLY_REDO_ADDITIVE_061_065"


class MigrationCommutativityVerdict(StrEnum):
    """Deterministic convergence verdicts for dual-trajectory Fresh vs Incremental checks."""

    CONVERGENT_COMMUTATIVE_PASS = "CONVERGENT_COMMUTATIVE_PASS"
    SEALED_CHECKSUM_TAMPER_FAIL = "SEALED_CHECKSUM_TAMPER_FAIL"
    HEADROOM_SLOT_VIOLATION_FAIL = "HEADROOM_SLOT_VIOLATION_FAIL"
    CASCADE_OR_NO_TX_FORBIDDEN_FAIL = "CASCADE_OR_NO_TX_FORBIDDEN_FAIL"
    CATALOG_DIGEST_DIVERGENCE_FAIL = "CATALOG_DIGEST_DIVERGENCE_FAIL"
    LOCKSTEP_COUNT_DRIFT_FAIL = "LOCKSTEP_COUNT_DRIFT_FAIL"


class BlobUriCheckShapeKind(StrEnum):
    """Live-verified URI path shapes across Supply, Platform, and Demand blob columns."""

    TENANT_SEG4_STRICT = "TENANT_SEG4_STRICT"
    DUAL_LANE_QUARANTINE_STAGING_OR_FLAT = "DUAL_LANE_QUARANTINE_STAGING_OR_FLAT"
    WORM_TEMPLATE_FLAT_OR_TENANT_SEG4 = "WORM_TEMPLATE_FLAT_OR_TENANT_SEG4"
    GOVERNANCE_CLAIM_OR_TENANT_BLOB = "GOVERNANCE_CLAIM_OR_TENANT_BLOB"


class NotValidConstraintOriginKind(StrEnum):
    """Exact provenance classification of the 12 unvalidated NOT VALID constraints in 001..060."""

    SAFETY_OVERLAY_DUAL_APPROVER_029 = "SAFETY_OVERLAY_DUAL_APPROVER_029"
    EVAL_SPLIT_BLOB_URI_060 = "EVAL_SPLIT_BLOB_URI_060"
    ANTI_DOUBLED_SHA256_SIG_060 = "ANTI_DOUBLED_SHA256_SIG_060"
    MARKET_LENS_BINDING_CODE_060 = "MARKET_LENS_BINDING_CODE_060"


class P53SqlCheckMigrationOrigin(StrEnum):
    """Exact sealed migrations containing the 7 RS485-breaking SQL CHECK constraints (9 predicates)."""

    MIGRATION_016_PREFERENCES_HOOKS = "MIGRATION_016_PREFERENCES_HOOKS"
    MIGRATION_025_CAD_FORMULAS = "MIGRATION_025_CAD_FORMULAS"
    MIGRATION_028_CURATION_OVERLAYS = "MIGRATION_028_CURATION_OVERLAYS"
    MIGRATION_029_RULE_RECEIPTS = "MIGRATION_029_RULE_RECEIPTS"


class Regime6HelperOwnerMode(StrEnum):
    """Single-owner lifecycle posture for the 6 Regime 6 partition helper functions in 064."""

    SINGLE_OWNER_064_TWO_STEP_ACTIVE = "SINGLE_OWNER_064_TWO_STEP_ACTIVE"
    RETIRED_056_FAIL_CLOSED_DENIED = "RETIRED_056_FAIL_CLOSED_DENIED"


ALL_MIGRATION_SLOT_BANDS: Final[frozenset[SupplyMigrationSlotBand]] = frozenset(
    SupplyMigrationSlotBand
)
ALL_COMMUTATIVITY_VERDICTS: Final[frozenset[MigrationCommutativityVerdict]] = frozenset(
    MigrationCommutativityVerdict
)
ALL_BLOB_URI_SHAPE_KINDS: Final[frozenset[BlobUriCheckShapeKind]] = frozenset(
    BlobUriCheckShapeKind
)
ALL_NOT_VALID_ORIGIN_KINDS: Final[frozenset[NotValidConstraintOriginKind]] = frozenset(
    NotValidConstraintOriginKind
)
ALL_P53_SQL_ORIGINS: Final[frozenset[P53SqlCheckMigrationOrigin]] = frozenset(
    P53SqlCheckMigrationOrigin
)
ALL_REGIME6_OWNER_MODES: Final[frozenset[Regime6HelperOwnerMode]] = frozenset(
    Regime6HelperOwnerMode
)

_ADDITIVE_TABLE_COUNT_MAP: Final[Mapping[int, int]] = MappingProxyType(dict(ADDITIVE_TABLE_COUNT_BY_SLOT))
_NOT_VALID_SLOT_TO_KINDS: Final[Mapping[int, frozenset[NotValidConstraintOriginKind]]] = MappingProxyType(
    {
        29: frozenset({NotValidConstraintOriginKind.SAFETY_OVERLAY_DUAL_APPROVER_029}),
        60: frozenset(
            {
                NotValidConstraintOriginKind.EVAL_SPLIT_BLOB_URI_060,
                NotValidConstraintOriginKind.ANTI_DOUBLED_SHA256_SIG_060,
                NotValidConstraintOriginKind.MARKET_LENS_BINDING_CODE_060,
            }
        ),
    }
)
_P53_SLOT_TO_ORIGIN: Final[Mapping[int, P53SqlCheckMigrationOrigin]] = MappingProxyType(
    {
        16: P53SqlCheckMigrationOrigin.MIGRATION_016_PREFERENCES_HOOKS,
        25: P53SqlCheckMigrationOrigin.MIGRATION_025_CAD_FORMULAS,
        28: P53SqlCheckMigrationOrigin.MIGRATION_028_CURATION_OVERLAYS,
        29: P53SqlCheckMigrationOrigin.MIGRATION_029_RULE_RECEIPTS,
    }
)
_COMMUTATIVITY_VERDICT_BY_VALUE: Final[Mapping[str, MigrationCommutativityVerdict]] = MappingProxyType(
    {member.value: member for member in MigrationCommutativityVerdict}
)
_COMMUTATIVITY_PROOF_FIELDS: Final[frozenset[str]] = frozenset(
    {
        "schema_version",
        "sealed_migration_count",
        "additive_migration_count",
        "total_migration_count",
        "manifest_migration_count",
        "demand_headroom_slots_occupied",
        "sealed_table_count",
        "additive_new_table_count",
        "total_table_count",
        "additive_on_delete_cascade_count",
        "additive_no_transaction_count",
        "fresh_catalog_digest_sha256",
        "incremental_catalog_digest_sha256",
        "catalog_digests_match",
        "sealed_prefix_checksums_intact",
        "force_rls_unforced_table_count",
        "non_superuser_slot5_rows_updated",
        "composite_unique_prereqs_present",
        "lockstep_test_suites_updated",
        "verdict",
        "computed_at_utc",
    }
)
_BLOB_AUDIT_RECEIPT_FIELDS: Final[frozenset[str]] = frozenset(
    {
        "schema_version",
        "closed_supply_blob_uri_columns",
        "closed_demand_blob_uri_columns",
        "total_closed_blob_uri_columns",
        "claim_check_uri_004_widened",
        "anti_doubled_sha256_sig_columns_closed",
        "p53_sql_constraints_replaced",
        "p53_sql_predicates_replaced",
        "not_valid_constraints_validated",
        "regime6_functions_owned_in_064",
        "regime6_post_dml_wal_lsn_enforced",
        "regime6_no_action_fk_parity_preserved",
        "sw2_ingestion_uri_remediated",
        "sw3_studio_worm_uri_remediated",
        "all_closure_gates_passed",
        "audited_at_utc",
    }
)


def validate_strict_non_bool_int(
    value: int,
    field_name: str,
    *,
    minimum: int,
    maximum: int = PG_BIGINT_MAX,
) -> int:
    """Reject bool-as-int coercion and enforce closed [minimum, maximum] integer bounds."""
    if isinstance(value, bool) or not isinstance(value, int):
        raise SupplyMigrationCommutativityError(f"INVALID_NON_BOOL_INT:{field_name}")
    if value < minimum or value > maximum:
        raise SupplyMigrationCommutativityError(
            f"INT_OUT_OF_BOUNDS:{field_name}:{value} not in [{minimum},{maximum}]"
        )
    return value


def validate_strict_bool(value: bool, field_name: str) -> bool:
    """Reject int-as-bool coercion; require exact Python bool instance."""
    if type(value) is not bool:
        raise SupplyMigrationCommutativityError(f"INVALID_STRICT_BOOL:{field_name}")
    return value


def _assert_sha256_hex(value: str, field_name: str) -> str:
    if not isinstance(value, str) or not _HEX_64_RE.fullmatch(value):
        raise SupplyMigrationCommutativityError(f"INVALID_SHA256_HEX:{field_name}")
    return value


def _assert_iso_utc(value: str, field_name: str) -> str:
    if not isinstance(value, str) or "\n" in value or "\r" in value or not _ISO_UTC_RE.fullmatch(value):
        raise SupplyMigrationCommutativityError(f"INVALID_ISO_UTC:{field_name}")
    try:
        datetime.fromisoformat(f"{value[:-1]}+00:00")
    except ValueError as exc:
        raise SupplyMigrationCommutativityError(f"INVALID_ISO_UTC_CALENDAR:{field_name}") from exc
    return value


def _assert_pg_identifier(value: str, field_name: str) -> str:
    if not isinstance(value, str) or not _PG_IDENTIFIER_RE.fullmatch(value):
        raise SupplyMigrationCommutativityError(f"INVALID_PG_IDENTIFIER:{field_name}")
    return value


def _validate_lockstep_suites_tuple(suites: tuple[str, ...]) -> set[str]:
    if not isinstance(suites, tuple):
        raise SupplyMigrationCommutativityError("INVALID_IMMUTABLE_TUPLE:lockstep_test_suites_updated")
    if len(suites) > MAX_LOCKSTEP_SUITES:
        raise SupplyMigrationCommutativityError("TOO_MANY_LOCKSTEP_SUITES")
    seen_suites: set[str] = set()
    for suite in suites:
        if (
            not isinstance(suite, str)
            or len(suite) < 5
            or len(suite) > 200
            or not _LOCKSTEP_SUITE_PATH_RE.fullmatch(suite)
            or suite in seen_suites
        ):
            raise SupplyMigrationCommutativityError(f"INVALID_LOCKSTEP_SUITE:{suite!r}")
        seen_suites.add(suite)
    return seen_suites


def _compute_expected_commutativity_verdict(
    *,
    sealed_migration_count: int,
    additive_migration_count: int,
    total_migration_count: int,
    manifest_migration_count: int,
    demand_headroom_slots_occupied: int,
    sealed_table_count: int,
    additive_new_table_count: int,
    total_table_count: int,
    additive_on_delete_cascade_count: int,
    additive_no_transaction_count: int,
    catalog_digests_match: bool,
    sealed_prefix_checksums_intact: bool,
    force_rls_unforced_table_count: int,
    non_superuser_slot5_rows_updated: int,
    composite_unique_prereqs_present: int,
    seen_suites: set[str],
) -> MigrationCommutativityVerdict:
    if not sealed_prefix_checksums_intact:
        return MigrationCommutativityVerdict.SEALED_CHECKSUM_TAMPER_FAIL
    if demand_headroom_slots_occupied > 0:
        return MigrationCommutativityVerdict.HEADROOM_SLOT_VIOLATION_FAIL
    if additive_on_delete_cascade_count > 0 or additive_no_transaction_count > 0:
        return MigrationCommutativityVerdict.CASCADE_OR_NO_TX_FORBIDDEN_FAIL
    if not catalog_digests_match:
        return MigrationCommutativityVerdict.CATALOG_DIGEST_DIVERGENCE_FAIL
    lockstep_complete = (
        sealed_migration_count == SEALED_MIGRATION_COUNT_BASELINE
        and additive_migration_count == ADDITIVE_MIGRATION_COUNT_TARGET
        and total_migration_count == TARGET_MIGRATION_COUNT_ADDITIVE
        and manifest_migration_count == TARGET_MIGRATION_COUNT_ADDITIVE
        and sealed_table_count == SEALED_TABLE_COUNT_BASELINE
        and additive_new_table_count == ADDITIVE_NET_NEW_TABLE_COUNT
        and total_table_count == TARGET_TABLE_COUNT_TOTAL
        and force_rls_unforced_table_count == 0
        and non_superuser_slot5_rows_updated >= 1
        and composite_unique_prereqs_present == COMPOSITE_UNIQUE_PREREQ_COUNT
        and REQUIRED_LOCKSTEP_TEST_SUITES.issubset(seen_suites)
    )
    if not lockstep_complete:
        return MigrationCommutativityVerdict.LOCKSTEP_COUNT_DRIFT_FAIL
    return MigrationCommutativityVerdict.CONVERGENT_COMMUTATIVE_PASS


def classify_supply_migration_band(slot_num: int) -> SupplyMigrationSlotBand:
    """Map a 1..999 migration slot number to its canonical governance band."""
    slot = validate_strict_non_bool_int(slot_num, "slot_num", minimum=1, maximum=MAX_MIGRATION_SLOT_NUM)
    if 1 <= slot <= 4:
        return SupplyMigrationSlotBand.SHARED_PLATFORM_001_004
    if 5 <= slot <= 29:
        return SupplyMigrationSlotBand.SUPPLY_LEGACY_005_029
    if 30 <= slot <= 42:
        return SupplyMigrationSlotBand.DEMAND_CORE_030_042
    if 43 <= slot <= 49:
        return SupplyMigrationSlotBand.DEMAND_RESERVED_HEADROOM_043_049
    if 50 <= slot <= 60:
        return SupplyMigrationSlotBand.POST_DEPLOY_CLOSURE_050_060
    if 61 <= slot <= 65:
        return SupplyMigrationSlotBand.SUPPLY_REDO_ADDITIVE_061_065
    raise SupplyMigrationCommutativityError(f"UNALLOCATED_MIGRATION_SLOT:{slot}")


@dataclass(frozen=True, slots=True)
class SupplyMigrationSlotSpec:
    """Immutable metadata record for one PostgreSQL 16 migration file."""

    slot_num: int
    filename: str
    band: SupplyMigrationSlotBand
    canonical_sha256: str
    net_new_table_count: int
    uses_no_transaction_directive: bool
    on_delete_cascade_count: int
    is_sealed_immutable: bool

    def __post_init__(self) -> None:
        validate_strict_non_bool_int(self.slot_num, "slot_num", minimum=1, maximum=65)
        if not isinstance(self.filename, str) or "\n" in self.filename or "\r" in self.filename:
            raise SupplyMigrationCommutativityError("INVALID_MIGRATION_FILENAME")
        match = _MIGRATION_FILENAME_RE.fullmatch(self.filename)
        if match is None or int(match.group(1)) != self.slot_num:
            raise SupplyMigrationCommutativityError(f"MIGRATION_FILENAME_SLOT_MISMATCH:{self.filename}")
        if not isinstance(self.band, SupplyMigrationSlotBand) or self.band not in ALL_MIGRATION_SLOT_BANDS:
            raise SupplyMigrationCommutativityError("INVALID_MIGRATION_SLOT_BAND")
        expected_band = classify_supply_migration_band(self.slot_num)
        if self.band is not expected_band:
            raise SupplyMigrationCommutativityError("MIGRATION_BAND_MISMATCH")
        if self.band is SupplyMigrationSlotBand.DEMAND_RESERVED_HEADROOM_043_049:
            raise SupplyMigrationCommutativityError("DEMAND_HEADROOM_043_049_MUST_REMAIN_EMPTY")
        _assert_sha256_hex(self.canonical_sha256, "canonical_sha256")
        validate_strict_non_bool_int(self.net_new_table_count, "net_new_table_count", minimum=0, maximum=100)
        validate_strict_bool(self.uses_no_transaction_directive, "uses_no_transaction_directive")
        validate_strict_non_bool_int(self.on_delete_cascade_count, "on_delete_cascade_count", minimum=0, maximum=10)
        validate_strict_bool(self.is_sealed_immutable, "is_sealed_immutable")
        if self.slot_num <= 60 and not self.is_sealed_immutable:
            raise SupplyMigrationCommutativityError("SEALED_MIGRATION_MUST_BE_IMMUTABLE")
        if self.slot_num >= 61:
            if self.is_sealed_immutable:
                raise SupplyMigrationCommutativityError("ADDITIVE_061_065_NOT_PRE_SEALED")
            if self.uses_no_transaction_directive:
                raise SupplyMigrationCommutativityError("ADDITIVE_061_065_FORBIDS_NO_TRANSACTION")
            if self.on_delete_cascade_count != 0:
                raise SupplyMigrationCommutativityError("ADDITIVE_061_065_FORBIDS_ON_DELETE_CASCADE")
            if self.net_new_table_count != _ADDITIVE_TABLE_COUNT_MAP[self.slot_num]:
                raise SupplyMigrationCommutativityError(
                    f"ADDITIVE_SLOT_TABLE_COUNT_MISMATCH:{self.slot_num}:{self.net_new_table_count}"
                )


@dataclass(frozen=True, slots=True)
class MigrationCommutativityProofDto:
    """Frozen, JSON-Schema-bijective proof of Fresh(065) == Incremental(065) convergence."""

    schema_version: str
    sealed_migration_count: int
    additive_migration_count: int
    total_migration_count: int
    manifest_migration_count: int
    demand_headroom_slots_occupied: int
    sealed_table_count: int
    additive_new_table_count: int
    total_table_count: int
    additive_on_delete_cascade_count: int
    additive_no_transaction_count: int
    fresh_catalog_digest_sha256: str
    incremental_catalog_digest_sha256: str
    catalog_digests_match: bool
    sealed_prefix_checksums_intact: bool
    force_rls_unforced_table_count: int
    non_superuser_slot5_rows_updated: int
    composite_unique_prereqs_present: int
    lockstep_test_suites_updated: tuple[str, ...]
    verdict: MigrationCommutativityVerdict
    computed_at_utc: str

    def __post_init__(self) -> None:
        if self.schema_version != SUPPLY_MIGRATION_COMMUTATIVITY_SCHEMA_VERSION:
            raise SupplyMigrationCommutativityError("INVALID_SCHEMA_VERSION")
        validate_strict_non_bool_int(self.sealed_migration_count, "sealed_migration_count", minimum=1, maximum=200)
        validate_strict_non_bool_int(self.additive_migration_count, "additive_migration_count", minimum=0, maximum=50)
        validate_strict_non_bool_int(self.total_migration_count, "total_migration_count", minimum=1, maximum=250)
        validate_strict_non_bool_int(self.manifest_migration_count, "manifest_migration_count", minimum=1, maximum=250)
        validate_strict_non_bool_int(self.demand_headroom_slots_occupied, "demand_headroom_slots_occupied", minimum=0, maximum=7)
        validate_strict_non_bool_int(self.sealed_table_count, "sealed_table_count", minimum=1, maximum=1000)
        validate_strict_non_bool_int(self.additive_new_table_count, "additive_new_table_count", minimum=0, maximum=200)
        validate_strict_non_bool_int(self.total_table_count, "total_table_count", minimum=1, maximum=1200)
        validate_strict_non_bool_int(self.additive_on_delete_cascade_count, "additive_on_delete_cascade_count", minimum=0, maximum=100)
        validate_strict_non_bool_int(self.additive_no_transaction_count, "additive_no_transaction_count", minimum=0, maximum=50)
        _assert_sha256_hex(self.fresh_catalog_digest_sha256, "fresh_catalog_digest_sha256")
        _assert_sha256_hex(self.incremental_catalog_digest_sha256, "incremental_catalog_digest_sha256")
        validate_strict_bool(self.catalog_digests_match, "catalog_digests_match")
        validate_strict_bool(self.sealed_prefix_checksums_intact, "sealed_prefix_checksums_intact")
        validate_strict_non_bool_int(self.force_rls_unforced_table_count, "force_rls_unforced_table_count", minimum=0, maximum=500)
        validate_strict_non_bool_int(self.non_superuser_slot5_rows_updated, "non_superuser_slot5_rows_updated", minimum=0, maximum=1_000_000)
        validate_strict_non_bool_int(self.composite_unique_prereqs_present, "composite_unique_prereqs_present", minimum=0, maximum=COMPOSITE_UNIQUE_PREREQ_COUNT)
        seen_suites = _validate_lockstep_suites_tuple(self.lockstep_test_suites_updated)
        if not isinstance(self.verdict, MigrationCommutativityVerdict) or self.verdict not in ALL_COMMUTATIVITY_VERDICTS:
            raise SupplyMigrationCommutativityError("INVALID_COMMUTATIVITY_VERDICT")
        _assert_iso_utc(self.computed_at_utc, "computed_at_utc")

        if self.total_migration_count != self.sealed_migration_count + self.additive_migration_count:
            raise SupplyMigrationCommutativityError("MIGRATION_COUNT_SUM_MISMATCH")
        if self.total_table_count != self.sealed_table_count + self.additive_new_table_count:
            raise SupplyMigrationCommutativityError("TABLE_COUNT_SUM_MISMATCH")

        digests_equal = hmac.compare_digest(
            self.fresh_catalog_digest_sha256,
            self.incremental_catalog_digest_sha256,
        )
        if self.catalog_digests_match != digests_equal:
            raise SupplyMigrationCommutativityError("CATALOG_DIGESTS_MATCH_FLAG_MISMATCH")
        expected_verdict = _compute_expected_commutativity_verdict(
            sealed_migration_count=self.sealed_migration_count,
            additive_migration_count=self.additive_migration_count,
            total_migration_count=self.total_migration_count,
            manifest_migration_count=self.manifest_migration_count,
            demand_headroom_slots_occupied=self.demand_headroom_slots_occupied,
            sealed_table_count=self.sealed_table_count,
            additive_new_table_count=self.additive_new_table_count,
            total_table_count=self.total_table_count,
            additive_on_delete_cascade_count=self.additive_on_delete_cascade_count,
            additive_no_transaction_count=self.additive_no_transaction_count,
            catalog_digests_match=self.catalog_digests_match,
            sealed_prefix_checksums_intact=self.sealed_prefix_checksums_intact,
            force_rls_unforced_table_count=self.force_rls_unforced_table_count,
            non_superuser_slot5_rows_updated=self.non_superuser_slot5_rows_updated,
            composite_unique_prereqs_present=self.composite_unique_prereqs_present,
            seen_suites=seen_suites,
        )
        if self.verdict is not expected_verdict:
            raise SupplyMigrationCommutativityError(
                f"COMMUTATIVITY_VERDICT_PRECEDENCE_MISMATCH:{self.verdict.value}!={expected_verdict.value}"
            )

    @classmethod
    def from_canonical_dict(cls, payload: Mapping[str, object]) -> MigrationCommutativityProofDto:
        """Deserialize a Draft 2020-12 JSON object strictly into a frozen proof DTO (0 Any)."""
        if not isinstance(payload, Mapping):
            raise SupplyMigrationCommutativityError("INVALID_CANONICAL_PAYLOAD_MAPPING")
        if frozenset(payload.keys()) != _COMMUTATIVITY_PROOF_FIELDS:
            raise SupplyMigrationCommutativityError("CANONICAL_PAYLOAD_KEY_MISMATCH")
        raw_suites = payload["lockstep_test_suites_updated"]
        if not isinstance(raw_suites, list):
            raise SupplyMigrationCommutativityError("INVALID_JSON_ARRAY:lockstep_test_suites_updated")
        raw_verdict = payload["verdict"]
        if not isinstance(raw_verdict, str) or raw_verdict not in _COMMUTATIVITY_VERDICT_BY_VALUE:
            raise SupplyMigrationCommutativityError("INVALID_JSON_VERDICT")
        return cls(
            schema_version=payload["schema_version"],  # type: ignore[arg-type]
            sealed_migration_count=payload["sealed_migration_count"],  # type: ignore[arg-type]
            additive_migration_count=payload["additive_migration_count"],  # type: ignore[arg-type]
            total_migration_count=payload["total_migration_count"],  # type: ignore[arg-type]
            manifest_migration_count=payload["manifest_migration_count"],  # type: ignore[arg-type]
            demand_headroom_slots_occupied=payload["demand_headroom_slots_occupied"],  # type: ignore[arg-type]
            sealed_table_count=payload["sealed_table_count"],  # type: ignore[arg-type]
            additive_new_table_count=payload["additive_new_table_count"],  # type: ignore[arg-type]
            total_table_count=payload["total_table_count"],  # type: ignore[arg-type]
            additive_on_delete_cascade_count=payload["additive_on_delete_cascade_count"],  # type: ignore[arg-type]
            additive_no_transaction_count=payload["additive_no_transaction_count"],  # type: ignore[arg-type]
            fresh_catalog_digest_sha256=payload["fresh_catalog_digest_sha256"],  # type: ignore[arg-type]
            incremental_catalog_digest_sha256=payload["incremental_catalog_digest_sha256"],  # type: ignore[arg-type]
            catalog_digests_match=payload["catalog_digests_match"],  # type: ignore[arg-type]
            sealed_prefix_checksums_intact=payload["sealed_prefix_checksums_intact"],  # type: ignore[arg-type]
            force_rls_unforced_table_count=payload["force_rls_unforced_table_count"],  # type: ignore[arg-type]
            non_superuser_slot5_rows_updated=payload["non_superuser_slot5_rows_updated"],  # type: ignore[arg-type]
            composite_unique_prereqs_present=payload["composite_unique_prereqs_present"],  # type: ignore[arg-type]
            lockstep_test_suites_updated=tuple(raw_suites),  # type: ignore[arg-type]
            verdict=_COMMUTATIVITY_VERDICT_BY_VALUE[raw_verdict],
            computed_at_utc=payload["computed_at_utc"],  # type: ignore[arg-type]
        )

    def to_canonical_dict(self) -> dict[str, str | int | bool | list[str]]:
        """Serialize to JSON-Schema-compliant primitive dict."""
        return {
            "schema_version": self.schema_version,
            "sealed_migration_count": self.sealed_migration_count,
            "additive_migration_count": self.additive_migration_count,
            "total_migration_count": self.total_migration_count,
            "manifest_migration_count": self.manifest_migration_count,
            "demand_headroom_slots_occupied": self.demand_headroom_slots_occupied,
            "sealed_table_count": self.sealed_table_count,
            "additive_new_table_count": self.additive_new_table_count,
            "total_table_count": self.total_table_count,
            "additive_on_delete_cascade_count": self.additive_on_delete_cascade_count,
            "additive_no_transaction_count": self.additive_no_transaction_count,
            "fresh_catalog_digest_sha256": self.fresh_catalog_digest_sha256,
            "incremental_catalog_digest_sha256": self.incremental_catalog_digest_sha256,
            "catalog_digests_match": self.catalog_digests_match,
            "sealed_prefix_checksums_intact": self.sealed_prefix_checksums_intact,
            "force_rls_unforced_table_count": self.force_rls_unforced_table_count,
            "non_superuser_slot5_rows_updated": self.non_superuser_slot5_rows_updated,
            "composite_unique_prereqs_present": self.composite_unique_prereqs_present,
            "lockstep_test_suites_updated": list(self.lockstep_test_suites_updated),
            "verdict": self.verdict.value,
            "computed_at_utc": self.computed_at_utc,
        }


@dataclass(frozen=True, slots=True)
class BlobUriCheckColumnSpec:
    """Immutable specification of one 064 per-column *_blob_uri or 004:37 claim_check_uri CHECK."""

    migration_slot: int
    line_number: int
    table_name: str
    column_name: str
    is_nullable: bool
    is_demand_plane: bool
    shape_kind: BlobUriCheckShapeKind
    allowed_containers: tuple[str, ...]
    requires_tenant_seg4_match: bool
    requires_anti_traversal_and_anti_holdout: bool
    pg16_check_constraint_name: str

    def __post_init__(self) -> None:
        validate_strict_non_bool_int(self.migration_slot, "migration_slot", minimum=1, maximum=65)
        validate_strict_non_bool_int(self.line_number, "line_number", minimum=1, maximum=5000)
        _assert_pg_identifier(self.table_name, "table_name")
        _assert_pg_identifier(self.column_name, "column_name")
        validate_strict_bool(self.is_nullable, "is_nullable")
        validate_strict_bool(self.is_demand_plane, "is_demand_plane")
        if not isinstance(self.shape_kind, BlobUriCheckShapeKind) or self.shape_kind not in ALL_BLOB_URI_SHAPE_KINDS:
            raise BlobUriCheckViolationError("INVALID_BLOB_URI_SHAPE_KIND")
        if not isinstance(self.allowed_containers, tuple) or len(self.allowed_containers) == 0:
            raise BlobUriCheckViolationError("ALLOWED_CONTAINERS_NON_EMPTY_TUPLE_REQUIRED")
        seen: set[str] = set()
        for container in self.allowed_containers:
            if not isinstance(container, str):
                raise BlobUriCheckViolationError(f"ILLEGAL_BLOB_CONTAINER:{container!r}")
            if (
                not _BLOB_CONTAINER_RE.fullmatch(container)
                or container in PHANTOM_FORBIDDEN_BLOB_CONTAINERS
                or container == "eval-blind-holdout-vault"
                or container not in PROVISIONED_AZURE_BLOB_CONTAINERS
                or container in seen
            ):
                raise BlobUriCheckViolationError(f"ILLEGAL_BLOB_CONTAINER:{container!r}")
            seen.add(container)
        validate_strict_bool(self.requires_tenant_seg4_match, "requires_tenant_seg4_match")
        validate_strict_bool(
            self.requires_anti_traversal_and_anti_holdout,
            "requires_anti_traversal_and_anti_holdout",
        )
        if not self.requires_anti_traversal_and_anti_holdout:
            raise BlobUriCheckViolationError("ANTI_TRAVERSAL_AND_ANTI_HOLDOUT_MANDATORY")
        if self.shape_kind is BlobUriCheckShapeKind.TENANT_SEG4_STRICT and not self.requires_tenant_seg4_match:
            raise BlobUriCheckViolationError("STRICT_SEG4_SHAPE_REQUIRES_TENANT_MATCH")
        if self.shape_kind is not BlobUriCheckShapeKind.TENANT_SEG4_STRICT and self.requires_tenant_seg4_match:
            raise BlobUriCheckViolationError("NON_SEG4_SHAPE_CANNOT_FORCE_UNCONDITIONAL_SEG4_MATCH")
        _assert_pg_identifier(self.pg16_check_constraint_name, "pg16_check_constraint_name")


@dataclass(frozen=True, slots=True)
class BlobUriCheckAuditReceiptDto:
    """Frozen, JSON-Schema-bijective receipt proving exhaustive 064 constraint closure."""

    schema_version: str
    closed_supply_blob_uri_columns: int
    closed_demand_blob_uri_columns: int
    total_closed_blob_uri_columns: int
    claim_check_uri_004_widened: bool
    anti_doubled_sha256_sig_columns_closed: int
    p53_sql_constraints_replaced: int
    p53_sql_predicates_replaced: int
    not_valid_constraints_validated: int
    regime6_functions_owned_in_064: int
    regime6_post_dml_wal_lsn_enforced: bool
    regime6_no_action_fk_parity_preserved: bool
    sw2_ingestion_uri_remediated: bool
    sw3_studio_worm_uri_remediated: bool
    all_closure_gates_passed: bool
    audited_at_utc: str

    def __post_init__(self) -> None:
        if self.schema_version != BLOB_URI_CHECK_AUDIT_SCHEMA_VERSION:
            raise BlobUriCheckViolationError("INVALID_AUDIT_SCHEMA_VERSION")
        validate_strict_non_bool_int(self.closed_supply_blob_uri_columns, "closed_supply_blob_uri_columns", minimum=0, maximum=64)
        validate_strict_non_bool_int(self.closed_demand_blob_uri_columns, "closed_demand_blob_uri_columns", minimum=0, maximum=64)
        validate_strict_non_bool_int(self.total_closed_blob_uri_columns, "total_closed_blob_uri_columns", minimum=0, maximum=128)
        validate_strict_bool(self.claim_check_uri_004_widened, "claim_check_uri_004_widened")
        validate_strict_non_bool_int(self.anti_doubled_sha256_sig_columns_closed, "anti_doubled_sha256_sig_columns_closed", minimum=0, maximum=32)
        validate_strict_non_bool_int(self.p53_sql_constraints_replaced, "p53_sql_constraints_replaced", minimum=0, maximum=32)
        validate_strict_non_bool_int(self.p53_sql_predicates_replaced, "p53_sql_predicates_replaced", minimum=0, maximum=64)
        validate_strict_non_bool_int(self.not_valid_constraints_validated, "not_valid_constraints_validated", minimum=0, maximum=32)
        validate_strict_non_bool_int(self.regime6_functions_owned_in_064, "regime6_functions_owned_in_064", minimum=0, maximum=16)
        validate_strict_bool(self.regime6_post_dml_wal_lsn_enforced, "regime6_post_dml_wal_lsn_enforced")
        validate_strict_bool(self.regime6_no_action_fk_parity_preserved, "regime6_no_action_fk_parity_preserved")
        validate_strict_bool(self.sw2_ingestion_uri_remediated, "sw2_ingestion_uri_remediated")
        validate_strict_bool(self.sw3_studio_worm_uri_remediated, "sw3_studio_worm_uri_remediated")
        validate_strict_bool(self.all_closure_gates_passed, "all_closure_gates_passed")
        _assert_iso_utc(self.audited_at_utc, "audited_at_utc")

        if self.total_closed_blob_uri_columns != self.closed_supply_blob_uri_columns + self.closed_demand_blob_uri_columns:
            raise BlobUriCheckViolationError("BLOB_URI_COLUMN_SUM_MISMATCH")

        expected_pass = (
            self.closed_supply_blob_uri_columns == BLOB_URI_UNCONSTRAINED_SUPPLY_COUNT
            and self.closed_demand_blob_uri_columns == BLOB_URI_UNCONSTRAINED_DEMAND_COUNT
            and self.total_closed_blob_uri_columns == BLOB_URI_UNCONSTRAINED_TOTAL_COUNT
            and self.claim_check_uri_004_widened
            and self.anti_doubled_sha256_sig_columns_closed == ANTI_DOUBLED_SHA256_NEW_SIG_COUNT
            and self.p53_sql_constraints_replaced == P53_EXPECTED_SQL_CONSTRAINT_COUNT
            and self.p53_sql_predicates_replaced == P53_EXPECTED_SQL_PREDICATE_COUNT
            and self.not_valid_constraints_validated == NOT_VALID_CONSTRAINTS_TOTAL_COUNT
            and self.regime6_functions_owned_in_064 == len(REGIME6_CANONICAL_FUNCTION_NAMES)
            and self.regime6_post_dml_wal_lsn_enforced
            and self.regime6_no_action_fk_parity_preserved
            and self.sw2_ingestion_uri_remediated
            and self.sw3_studio_worm_uri_remediated
        )
        if self.all_closure_gates_passed != expected_pass:
            raise BlobUriCheckViolationError("ALL_CLOSURE_GATES_PASSED_BICONDITIONAL_VIOLATION")

    @classmethod
    def from_canonical_dict(cls, payload: Mapping[str, object]) -> BlobUriCheckAuditReceiptDto:
        """Deserialize a Draft 2020-12 JSON object strictly into a frozen audit receipt DTO (0 Any)."""
        if not isinstance(payload, Mapping):
            raise BlobUriCheckViolationError("INVALID_AUDIT_PAYLOAD_MAPPING")
        if frozenset(payload.keys()) != _BLOB_AUDIT_RECEIPT_FIELDS:
            raise BlobUriCheckViolationError("AUDIT_PAYLOAD_KEY_MISMATCH")
        return cls(
            schema_version=payload["schema_version"],  # type: ignore[arg-type]
            closed_supply_blob_uri_columns=payload["closed_supply_blob_uri_columns"],  # type: ignore[arg-type]
            closed_demand_blob_uri_columns=payload["closed_demand_blob_uri_columns"],  # type: ignore[arg-type]
            total_closed_blob_uri_columns=payload["total_closed_blob_uri_columns"],  # type: ignore[arg-type]
            claim_check_uri_004_widened=payload["claim_check_uri_004_widened"],  # type: ignore[arg-type]
            anti_doubled_sha256_sig_columns_closed=payload["anti_doubled_sha256_sig_columns_closed"],  # type: ignore[arg-type]
            p53_sql_constraints_replaced=payload["p53_sql_constraints_replaced"],  # type: ignore[arg-type]
            p53_sql_predicates_replaced=payload["p53_sql_predicates_replaced"],  # type: ignore[arg-type]
            not_valid_constraints_validated=payload["not_valid_constraints_validated"],  # type: ignore[arg-type]
            regime6_functions_owned_in_064=payload["regime6_functions_owned_in_064"],  # type: ignore[arg-type]
            regime6_post_dml_wal_lsn_enforced=payload["regime6_post_dml_wal_lsn_enforced"],  # type: ignore[arg-type]
            regime6_no_action_fk_parity_preserved=payload["regime6_no_action_fk_parity_preserved"],  # type: ignore[arg-type]
            sw2_ingestion_uri_remediated=payload["sw2_ingestion_uri_remediated"],  # type: ignore[arg-type]
            sw3_studio_worm_uri_remediated=payload["sw3_studio_worm_uri_remediated"],  # type: ignore[arg-type]
            all_closure_gates_passed=payload["all_closure_gates_passed"],  # type: ignore[arg-type]
            audited_at_utc=payload["audited_at_utc"],  # type: ignore[arg-type]
        )

    def to_canonical_dict(self) -> dict[str, str | int | bool]:
        """Serialize to JSON-Schema-compliant primitive dict."""
        return {
            "schema_version": self.schema_version,
            "closed_supply_blob_uri_columns": self.closed_supply_blob_uri_columns,
            "closed_demand_blob_uri_columns": self.closed_demand_blob_uri_columns,
            "total_closed_blob_uri_columns": self.total_closed_blob_uri_columns,
            "claim_check_uri_004_widened": self.claim_check_uri_004_widened,
            "anti_doubled_sha256_sig_columns_closed": self.anti_doubled_sha256_sig_columns_closed,
            "p53_sql_constraints_replaced": self.p53_sql_constraints_replaced,
            "p53_sql_predicates_replaced": self.p53_sql_predicates_replaced,
            "not_valid_constraints_validated": self.not_valid_constraints_validated,
            "regime6_functions_owned_in_064": self.regime6_functions_owned_in_064,
            "regime6_post_dml_wal_lsn_enforced": self.regime6_post_dml_wal_lsn_enforced,
            "regime6_no_action_fk_parity_preserved": self.regime6_no_action_fk_parity_preserved,
            "sw2_ingestion_uri_remediated": self.sw2_ingestion_uri_remediated,
            "sw3_studio_worm_uri_remediated": self.sw3_studio_worm_uri_remediated,
            "all_closure_gates_passed": self.all_closure_gates_passed,
            "audited_at_utc": self.audited_at_utc,
        }


@dataclass(frozen=True, slots=True)
class NotValidConstraintSpec:
    """Immutable descriptor of one of the 12 NOT VALID constraints validated in 064."""

    origin_migration_slot: int
    origin_line_number: int
    table_name: str
    constraint_name: str
    origin_kind: NotValidConstraintOriginKind
    seeded_row_count_in_001_060: int
    validated_in_slot: int

    def __post_init__(self) -> None:
        validate_strict_non_bool_int(self.origin_migration_slot, "origin_migration_slot", minimum=1, maximum=60)
        if self.origin_migration_slot not in (29, 60):
            raise SupplyMigrationCommutativityError("UNEXPECTED_NOT_VALID_ORIGIN_SLOT")
        validate_strict_non_bool_int(self.origin_line_number, "origin_line_number", minimum=1, maximum=2000)
        _assert_pg_identifier(self.table_name, "table_name")
        _assert_pg_identifier(self.constraint_name, "constraint_name")
        if (
            not isinstance(self.origin_kind, NotValidConstraintOriginKind)
            or self.origin_kind not in ALL_NOT_VALID_ORIGIN_KINDS
        ):
            raise SupplyMigrationCommutativityError("INVALID_NOT_VALID_ORIGIN_KIND")
        if self.origin_kind not in _NOT_VALID_SLOT_TO_KINDS[self.origin_migration_slot]:
            raise SupplyMigrationCommutativityError(
                f"NOT_VALID_SLOT_ORIGIN_MISMATCH:{self.origin_migration_slot}:{self.origin_kind.value}"
            )
        validate_strict_non_bool_int(self.seeded_row_count_in_001_060, "seeded_row_count_in_001_060", minimum=0, maximum=0)
        validate_strict_non_bool_int(self.validated_in_slot, "validated_in_slot", minimum=64, maximum=64)


@dataclass(frozen=True, slots=True)
class P53SqlCheckTargetSpec:
    """Immutable descriptor of one RS485-breaking SQL CHECK constraint replaced in 064."""

    origin_migration_slot: int
    origin_kind: P53SqlCheckMigrationOrigin
    table_name: str
    constraint_name: str
    checked_columns: tuple[str, ...]
    replacement_slot: int
    uses_zero_lookbehind_posix_are: bool

    def __post_init__(self) -> None:
        validate_strict_non_bool_int(self.origin_migration_slot, "origin_migration_slot", minimum=16, maximum=29)
        if self.origin_migration_slot not in (16, 25, 28, 29):
            raise P53SqlCheckParityError("UNEXPECTED_P53_ORIGIN_SLOT")
        if not isinstance(self.origin_kind, P53SqlCheckMigrationOrigin) or self.origin_kind not in ALL_P53_SQL_ORIGINS:
            raise P53SqlCheckParityError("INVALID_P53_SQL_ORIGIN")
        if self.origin_kind is not _P53_SLOT_TO_ORIGIN[self.origin_migration_slot]:
            raise P53SqlCheckParityError(
                f"P53_SLOT_ORIGIN_MISMATCH:{self.origin_migration_slot}:{self.origin_kind.value}"
            )
        _assert_pg_identifier(self.table_name, "table_name")
        _assert_pg_identifier(self.constraint_name, "constraint_name")
        if not isinstance(self.checked_columns, tuple) or not (1 <= len(self.checked_columns) <= 2):
            raise P53SqlCheckParityError("INVALID_P53_CHECKED_COLUMNS_TUPLE")
        seen_cols: set[str] = set()
        for col in self.checked_columns:
            if not isinstance(col, str) or not _PG_IDENTIFIER_RE.fullmatch(col):
                raise P53SqlCheckParityError(f"INVALID_P53_CHECKED_COLUMN:{col!r}")
            if col in seen_cols:
                raise P53SqlCheckParityError("DUPLICATE_P53_CHECKED_COLUMN")
            seen_cols.add(col)
        validate_strict_non_bool_int(self.replacement_slot, "replacement_slot", minimum=64, maximum=64)
        validate_strict_bool(self.uses_zero_lookbehind_posix_are, "uses_zero_lookbehind_posix_are")
        if not self.uses_zero_lookbehind_posix_are:
            raise P53SqlCheckParityError("PG16_POSIX_ARE_ZERO_LOOKBEHIND_REQUIRED")


@dataclass(frozen=True, slots=True)
class Regime6HelperContractSpec:
    """Single-owner contract specification for each of the 6 Regime 6 SQL functions in 064."""

    function_name: str
    sole_owner_slot: int
    owner_mode: Regime6HelperOwnerMode
    uses_security_definer: bool
    sets_explicit_search_path: bool
    enforces_to_regclass_42p01_guard: bool
    enforces_post_dml_wal_lsn: bool
    preserves_no_action_parent_fk_parity: bool
    enforces_5col_synonym_unique_lockstep: bool

    def __post_init__(self) -> None:
        _assert_pg_identifier(self.function_name, "function_name")
        if self.function_name not in REGIME6_CANONICAL_FUNCTION_NAMES:
            raise SupplyMigrationCommutativityError(f"UNKNOWN_REGIME6_FUNCTION:{self.function_name}")
        validate_strict_non_bool_int(self.sole_owner_slot, "sole_owner_slot", minimum=64, maximum=64)
        if not isinstance(self.owner_mode, Regime6HelperOwnerMode) or self.owner_mode not in ALL_REGIME6_OWNER_MODES:
            raise SupplyMigrationCommutativityError("INVALID_REGIME6_OWNER_MODE")
        validate_strict_bool(self.uses_security_definer, "uses_security_definer")
        validate_strict_bool(self.sets_explicit_search_path, "sets_explicit_search_path")
        if not self.sets_explicit_search_path:
            raise SupplyMigrationCommutativityError("EXPLICIT_SEARCH_PATH_MANDATORY")
        validate_strict_bool(self.enforces_to_regclass_42p01_guard, "enforces_to_regclass_42p01_guard")
        validate_strict_bool(self.enforces_post_dml_wal_lsn, "enforces_post_dml_wal_lsn")
        validate_strict_bool(
            self.preserves_no_action_parent_fk_parity,
            "preserves_no_action_parent_fk_parity",
        )
        validate_strict_bool(
            self.enforces_5col_synonym_unique_lockstep,
            "enforces_5col_synonym_unique_lockstep",
        )


def evaluate_migration_commutativity_proof(
    *,
    sealed_migration_count: int,
    additive_migration_count: int,
    manifest_migration_count: int,
    demand_headroom_slots_occupied: int,
    sealed_table_count: int,
    additive_new_table_count: int,
    additive_on_delete_cascade_count: int,
    additive_no_transaction_count: int,
    fresh_catalog_digest_sha256: str,
    incremental_catalog_digest_sha256: str,
    sealed_prefix_checksums_intact: bool,
    force_rls_unforced_table_count: int,
    non_superuser_slot5_rows_updated: int,
    composite_unique_prereqs_present: int,
    lockstep_test_suites_updated: tuple[str, ...],
    computed_at_utc: str,
) -> MigrationCommutativityProofDto:
    """Compute a fail-closed, deterministic Fresh(065) == Incremental(065) proof receipt."""
    sealed_migs = validate_strict_non_bool_int(sealed_migration_count, "sealed_migration_count", minimum=1, maximum=200)
    additive_migs = validate_strict_non_bool_int(additive_migration_count, "additive_migration_count", minimum=0, maximum=50)
    manifest_migs = validate_strict_non_bool_int(manifest_migration_count, "manifest_migration_count", minimum=1, maximum=250)
    headroom = validate_strict_non_bool_int(demand_headroom_slots_occupied, "demand_headroom_slots_occupied", minimum=0, maximum=7)
    sealed_tbls = validate_strict_non_bool_int(sealed_table_count, "sealed_table_count", minimum=1, maximum=1000)
    additive_tbls = validate_strict_non_bool_int(additive_new_table_count, "additive_new_table_count", minimum=0, maximum=200)
    cascades = validate_strict_non_bool_int(additive_on_delete_cascade_count, "additive_on_delete_cascade_count", minimum=0, maximum=100)
    no_tx = validate_strict_non_bool_int(additive_no_transaction_count, "additive_no_transaction_count", minimum=0, maximum=50)
    _assert_sha256_hex(fresh_catalog_digest_sha256, "fresh_catalog_digest_sha256")
    _assert_sha256_hex(incremental_catalog_digest_sha256, "incremental_catalog_digest_sha256")
    prefix_intact = validate_strict_bool(sealed_prefix_checksums_intact, "sealed_prefix_checksums_intact")
    unforced_rls = validate_strict_non_bool_int(force_rls_unforced_table_count, "force_rls_unforced_table_count", minimum=0, maximum=500)
    slot5_rows = validate_strict_non_bool_int(non_superuser_slot5_rows_updated, "non_superuser_slot5_rows_updated", minimum=0, maximum=1_000_000)
    prereqs = validate_strict_non_bool_int(
        composite_unique_prereqs_present,
        "composite_unique_prereqs_present",
        minimum=0,
        maximum=COMPOSITE_UNIQUE_PREREQ_COUNT,
    )
    seen_suites = _validate_lockstep_suites_tuple(lockstep_test_suites_updated)
    _assert_iso_utc(computed_at_utc, "computed_at_utc")

    total_migs = sealed_migs + additive_migs
    total_tables = sealed_tbls + additive_tbls
    digests_match = hmac.compare_digest(
        fresh_catalog_digest_sha256,
        incremental_catalog_digest_sha256,
    )
    verdict = _compute_expected_commutativity_verdict(
        sealed_migration_count=sealed_migs,
        additive_migration_count=additive_migs,
        total_migration_count=total_migs,
        manifest_migration_count=manifest_migs,
        demand_headroom_slots_occupied=headroom,
        sealed_table_count=sealed_tbls,
        additive_new_table_count=additive_tbls,
        total_table_count=total_tables,
        additive_on_delete_cascade_count=cascades,
        additive_no_transaction_count=no_tx,
        catalog_digests_match=digests_match,
        sealed_prefix_checksums_intact=prefix_intact,
        force_rls_unforced_table_count=unforced_rls,
        non_superuser_slot5_rows_updated=slot5_rows,
        composite_unique_prereqs_present=prereqs,
        seen_suites=seen_suites,
    )

    return MigrationCommutativityProofDto(
        schema_version=SUPPLY_MIGRATION_COMMUTATIVITY_SCHEMA_VERSION,
        sealed_migration_count=sealed_migs,
        additive_migration_count=additive_migs,
        total_migration_count=total_migs,
        manifest_migration_count=manifest_migs,
        demand_headroom_slots_occupied=headroom,
        sealed_table_count=sealed_tbls,
        additive_new_table_count=additive_tbls,
        total_table_count=total_tables,
        additive_on_delete_cascade_count=cascades,
        additive_no_transaction_count=no_tx,
        fresh_catalog_digest_sha256=fresh_catalog_digest_sha256,
        incremental_catalog_digest_sha256=incremental_catalog_digest_sha256,
        catalog_digests_match=digests_match,
        sealed_prefix_checksums_intact=prefix_intact,
        force_rls_unforced_table_count=unforced_rls,
        non_superuser_slot5_rows_updated=slot5_rows,
        composite_unique_prereqs_present=prereqs,
        lockstep_test_suites_updated=lockstep_test_suites_updated,
        verdict=verdict,
        computed_at_utc=computed_at_utc,
    )


def validate_blob_uri_against_column_shape(
    uri: str | None,
    *,
    tenant_id: str,
    spec: BlobUriCheckColumnSpec,
) -> str | None:
    """Enforce exact Ring-0 parity with 064 per-column PG16 *_blob_uri & 004:37 CHECKs."""
    if not isinstance(spec, BlobUriCheckColumnSpec):
        raise BlobUriCheckViolationError("INVALID_BLOB_URI_COLUMN_SPEC")
    if not isinstance(tenant_id, str) or not _UUID_LOWER_RE.fullmatch(tenant_id):
        raise BlobUriCheckViolationError("INVALID_LOWERCASE_TENANT_UUID")
    if uri is None:
        if spec.is_nullable:
            return None
        raise BlobUriCheckViolationError(f"NULL_URI_FORBIDDEN:{spec.table_name}.{spec.column_name}")
    if not isinstance(uri, str) or len(uri) == 0 or len(uri) > MAX_BLOB_URI_CHAR_LENGTH:
        raise BlobUriCheckViolationError(f"URI_LENGTH_OUT_OF_BOUNDS:{spec.table_name}.{spec.column_name}")
    if any(ord(ch) < 33 or ord(ch) > 126 for ch in uri) or ".." in uri or "\\" in uri:
        raise BlobUriCheckViolationError(f"URI_TRAVERSAL_OR_CONTROL_CHAR_FORBIDDEN:{uri!r}")
    if uri.startswith("blob://eval-blind-holdout-vault/") or _HOLDOUT_URI_RE.search(uri) is not None:
        raise BlobUriCheckViolationError(f"URI_WALL5_HOLDOUT_LEAK_FORBIDDEN:{uri!r}")

    if spec.shape_kind is BlobUriCheckShapeKind.TENANT_SEG4_STRICT:
        m = _TENANT_SEG4_URI_RE.fullmatch(uri)
        if m is None or m.group(1) not in spec.allowed_containers:
            raise BlobUriCheckViolationError(f"URI_STRICT_SEG4_SHAPE_MISMATCH:{uri!r}")
        if not hmac.compare_digest(m.group(2), tenant_id):
            raise BlobUriCheckViolationError(f"URI_CROSS_TENANT_UUID_MISMATCH:{m.group(2)}!={tenant_id}")
        return uri

    if spec.shape_kind is BlobUriCheckShapeKind.DUAL_LANE_QUARANTINE_STAGING_OR_FLAT:
        m = _QUARANTINE_DUAL_URI_RE.fullmatch(uri)
        if m is None or m.group(1) not in spec.allowed_containers:
            raise BlobUriCheckViolationError(f"URI_QUARANTINE_SHAPE_MISMATCH:{uri!r}")
        seg_uuid = m.group(2) or m.group(3)
        if seg_uuid is not None and not hmac.compare_digest(seg_uuid, tenant_id):
            raise BlobUriCheckViolationError(f"URI_QUARANTINE_CROSS_TENANT_UUID:{seg_uuid}!={tenant_id}")
        return uri

    if spec.shape_kind is BlobUriCheckShapeKind.WORM_TEMPLATE_FLAT_OR_TENANT_SEG4:
        m = _WORM_TEMPLATE_URI_RE.fullmatch(uri)
        if m is None or m.group(1) not in spec.allowed_containers:
            raise BlobUriCheckViolationError(f"URI_WORM_TEMPLATE_SHAPE_MISMATCH:{uri!r}")
        seg_uuid = m.group(3)
        if seg_uuid is not None and not hmac.compare_digest(seg_uuid, tenant_id):
            raise BlobUriCheckViolationError(f"URI_WORM_TEMPLATE_CROSS_TENANT_UUID:{seg_uuid}!={tenant_id}")
        return uri

    if spec.shape_kind is BlobUriCheckShapeKind.GOVERNANCE_CLAIM_OR_TENANT_BLOB:
        m = _CLAIM_OR_BLOB_004_URI_RE.fullmatch(uri)
        if m is None:
            raise BlobUriCheckViolationError(f"URI_004_GOVERNANCE_SHAPE_MISMATCH:{uri!r}")
        if m.group(1) is not None:
            claim_bucket = m.group(1)
            if claim_bucket in PHANTOM_FORBIDDEN_BLOB_CONTAINERS or claim_bucket == "eval-blind-holdout-vault":
                raise BlobUriCheckViolationError(f"URI_004_CLAIM_BUCKET_FORBIDDEN:{claim_bucket!r}")
        if m.group(3) is not None:
            container = m.group(3)
            if container not in spec.allowed_containers:
                raise BlobUriCheckViolationError(f"URI_004_BLOB_CONTAINER_FORBIDDEN:{container!r}")
            seg_uuid = m.group(5)
            if seg_uuid is not None and not hmac.compare_digest(seg_uuid, tenant_id):
                raise BlobUriCheckViolationError(f"URI_004_CROSS_TENANT_UUID:{seg_uuid}!={tenant_id}")
        return uri

    raise BlobUriCheckViolationError(f"UNSUPPORTED_BLOB_URI_SHAPE_KIND:{spec.shape_kind!r}")


def verify_p53_pg16_posix_are_zero_lookbehind(sql_regex: str) -> None:
    """Assert PG16 POSIX ARE regex uses zero lookbehinds and matches canonical P-53 byte-for-byte."""
    if not isinstance(sql_regex, str) or _LOOKBEHIND_RE.search(sql_regex) is not None:
        raise P53SqlCheckParityError("PG16_POSIX_ARE_LOOKBEHIND_FORBIDDEN")
    if sql_regex != P53_CANONICAL_PG16_POSIX_ARE:
        raise P53SqlCheckParityError("PG16_POSIX_ARE_DRIFT_FROM_CANONICAL_P53")


def assert_p53_sql_and_python_regex_parity(sample_text: str) -> bool:
    """Return True iff sample_text triggers the canonical Wall-1 currency guard (RS485-safe)."""
    if not isinstance(sample_text, str):
        raise P53SqlCheckParityError("SAMPLE_TEXT_MUST_BE_STR")
    return P53_CANONICAL_PYTHON_RE.search(sample_text) is not None


def build_canonical_p53_sql_check_registry() -> tuple[P53SqlCheckTargetSpec, ...]:
    """Return the exact 7 named RS485-breaking SQL CHECK constraints (9 predicates) replaced in 064."""
    return (
        P53SqlCheckTargetSpec(16, P53SqlCheckMigrationOrigin.MIGRATION_016_PREFERENCES_HOOKS, "supply_application_family_ranks", "chk_qss10_no_currency_in_fam_hook", ("base_sku_cost_code", "per_100mm_span_hook_code"), 64, True),
        P53SqlCheckTargetSpec(16, P53SqlCheckMigrationOrigin.MIGRATION_016_PREFERENCES_HOOKS, "supply_material_cost_proxy_tiers", "chk_qss10_no_currency_in_mat_hook", ("v2_material_multiplier_key",), 64, True),
        P53SqlCheckTargetSpec(16, P53SqlCheckMigrationOrigin.MIGRATION_016_PREFERENCES_HOOKS, "supply_slot_option_preferences_and_hooks", "chk_qss10_no_currency_in_slot_hooks", ("sku_cost_code", "adder_formula_hook_id"), 64, True),
        P53SqlCheckTargetSpec(25, P53SqlCheckMigrationOrigin.MIGRATION_025_CAD_FORMULAS, "supply_family_cad_fabrication_irs", "chk_cad_ir_zero_v1_currency", ("operator_payload_json",), 64, True),
        P53SqlCheckTargetSpec(25, P53SqlCheckMigrationOrigin.MIGRATION_025_CAD_FORMULAS, "supply_compiled_cad_fabrication_asts", "chk_compiled_cad_zero_currency", ("ast_payload_json",), 64, True),
        P53SqlCheckTargetSpec(28, P53SqlCheckMigrationOrigin.MIGRATION_028_CURATION_OVERLAYS, "supply_steward_curation_overlays", "chk_overlay_zero_v1_currency_val", ("steward_patched_canonical_val",), 64, True),
        P53SqlCheckTargetSpec(29, P53SqlCheckMigrationOrigin.MIGRATION_029_RULE_RECEIPTS, "supply_steward_rule_authoring_receipts", "chk_q_ss_25_zero_v1_currency", ("sentence_pill_json",), 64, True),
    )


def build_canonical_not_valid_closure_registry() -> tuple[NotValidConstraintSpec, ...]:
    """Return the exact 12 NOT VALID constraints from 029 & 060 validated in 064."""
    return (
        NotValidConstraintSpec(29, 48, "supply_steward_curation_overlays", "chk_active_safety_overlay_requires_distinct_safety_approver", NotValidConstraintOriginKind.SAFETY_OVERLAY_DUAL_APPROVER_029, 0, 64),
        NotValidConstraintSpec(60, 239, "supply_eval_split_manifest", "chk_supply_eval_split_manifest_canonical_blob_uri", NotValidConstraintOriginKind.EVAL_SPLIT_BLOB_URI_060, 0, 64),
        NotValidConstraintSpec(60, 430, "supply_steward_curation_overlays", "chk_overlay_notary_sig_not_doubled_sha256", NotValidConstraintOriginKind.ANTI_DOUBLED_SHA256_SIG_060, 0, 64),
        NotValidConstraintSpec(60, 431, "supply_steward_curation_overlays", "chk_overlay_safety_sig_not_doubled_sha256", NotValidConstraintOriginKind.ANTI_DOUBLED_SHA256_SIG_060, 0, 64),
        NotValidConstraintSpec(60, 432, "supply_epoch_promotion_seals", "chk_epoch_seal_proposer_sig_not_doubled_sha256", NotValidConstraintOriginKind.ANTI_DOUBLED_SHA256_SIG_060, 0, 64),
        NotValidConstraintSpec(60, 433, "supply_epoch_promotion_seals", "chk_epoch_seal_safety_sig_not_doubled_sha256", NotValidConstraintOriginKind.ANTI_DOUBLED_SHA256_SIG_060, 0, 64),
        NotValidConstraintSpec(60, 434, "supply_epoch_safety_cosigns", "chk_epoch_safety_cosign_sig_not_doubled_sha256", NotValidConstraintOriginKind.ANTI_DOUBLED_SHA256_SIG_060, 0, 64),
        NotValidConstraintSpec(60, 435, "supply_statutory_cert_artifacts", "chk_statutory_cert_sig_not_doubled_sha256", NotValidConstraintOriginKind.ANTI_DOUBLED_SHA256_SIG_060, 0, 64),
        NotValidConstraintSpec(60, 436, "supply_canary_eval_requests", "chk_canary_req_sig_not_doubled_sha256", NotValidConstraintOriginKind.ANTI_DOUBLED_SHA256_SIG_060, 0, 64),
        NotValidConstraintSpec(60, 437, "supply_family_safety_envelope_approvals", "chk_family_envelope_sig_not_doubled_sha256", NotValidConstraintOriginKind.ANTI_DOUBLED_SHA256_SIG_060, 0, 64),
        NotValidConstraintSpec(60, 438, "supply_finops_budget_envelopes", "chk_finops_envelope_sig_not_doubled_sha256", NotValidConstraintOriginKind.ANTI_DOUBLED_SHA256_SIG_060, 0, 64),
        NotValidConstraintSpec(60, 457, "supply_market_channel_lenses", "chk_market_lens_binding_code_canonical", NotValidConstraintOriginKind.MARKET_LENS_BINDING_CODE_060, 0, 64),
    )


def build_canonical_blob_uri_closure_registry() -> tuple[BlobUriCheckColumnSpec, ...]:
    """Return the exact 14 unconstrained *_blob_uri columns (13 Supply + 1 Demand 058:127) closed in 064."""
    return (
        BlobUriCheckColumnSpec(5, 99, "supply_source_artifacts", "quarantine_blob_uri", True, False, BlobUriCheckShapeKind.DUAL_LANE_QUARANTINE_STAGING_OR_FLAT, ("supply-airlock-quarantine", "supply-sources-sanitized"), False, True, "chk_ssa_quarantine_blob_uri_canonical"),
        BlobUriCheckColumnSpec(5, 100, "supply_source_artifacts", "sanitized_blob_uri", True, False, BlobUriCheckShapeKind.TENANT_SEG4_STRICT, ("supply-sources-sanitized",), True, True, "chk_ssa_sanitized_blob_uri_canonical"),
        BlobUriCheckColumnSpec(5, 171, "supply_ingestion_jobs", "quarantine_blob_uri", True, False, BlobUriCheckShapeKind.DUAL_LANE_QUARANTINE_STAGING_OR_FLAT, ("supply-airlock-quarantine", "supply-sources-sanitized"), False, True, "chk_sij_quarantine_blob_uri_canonical"),
        BlobUriCheckColumnSpec(5, 322, "supply_page_extraction_cache", "png_blob_uri", True, False, BlobUriCheckShapeKind.TENANT_SEG4_STRICT, ("supply-extraction-cache",), True, True, "chk_spec_png_blob_uri_canonical"),
        BlobUriCheckColumnSpec(5, 323, "supply_page_extraction_cache", "raw_engine_blob_uri", False, False, BlobUriCheckShapeKind.TENANT_SEG4_STRICT, ("supply-extraction-cache",), True, True, "chk_spec_raw_engine_blob_uri_canonical"),
        BlobUriCheckColumnSpec(5, 324, "supply_page_extraction_cache", "anchors_blob_uri", False, False, BlobUriCheckShapeKind.TENANT_SEG4_STRICT, ("supply-extraction-cache",), True, True, "chk_spec_anchors_blob_uri_canonical"),
        BlobUriCheckColumnSpec(5, 452, "supply_source_slices", "manifest_blob_uri", True, False, BlobUriCheckShapeKind.TENANT_SEG4_STRICT, ("supply-sources-sanitized",), True, True, "chk_sss_manifest_blob_uri_canonical"),
        BlobUriCheckColumnSpec(20, 50, "supply_vision_region_cache", "vlm_blob_uri", False, False, BlobUriCheckShapeKind.TENANT_SEG4_STRICT, ("supply-extraction-cache",), True, True, "chk_svrc_vlm_blob_uri_canonical"),
        BlobUriCheckColumnSpec(21, 68, "supply_safety_consensus_receipts", "critic_cache_blob_uri", False, False, BlobUriCheckShapeKind.TENANT_SEG4_STRICT, ("supply-extraction-cache",), True, True, "chk_sscr_critic_cache_blob_uri_canonical"),
        BlobUriCheckColumnSpec(26, 70, "supply_slice_guild_step_checkpoints", "claim_check_blob_uri", True, False, BlobUriCheckShapeKind.TENANT_SEG4_STRICT, ("supply-extraction-cache",), True, True, "chk_ssgsc_claim_check_blob_uri_canonical"),
        BlobUriCheckColumnSpec(29, 103, "supply_epoch_promotion_seals", "worm_bundle_blob_uri", True, False, BlobUriCheckShapeKind.WORM_TEMPLATE_FLAT_OR_TENANT_SEG4, ("supply-worm-templates",), False, True, "chk_seps_worm_bundle_blob_uri_canonical"),
        BlobUriCheckColumnSpec(58, 79, "supply_manual_and_sandbox_quote_drafts", "line_items_claim_check_blob_uri", True, False, BlobUriCheckShapeKind.TENANT_SEG4_STRICT, ("demand-rfq-sanitized", "supply-extraction-cache", "supply-sources-sanitized"), True, True, "chk_smsqd_line_items_blob_uri_canonical"),
        BlobUriCheckColumnSpec(58, 94, "supply_steward_rule_authoring_receipts", "witness_cases_claim_check_blob_uri", True, False, BlobUriCheckShapeKind.TENANT_SEG4_STRICT, ("supply-extraction-cache", "supply-sources-sanitized"), True, True, "chk_ssrar_witness_cases_blob_uri_canonical"),
        BlobUriCheckColumnSpec(58, 127, "demand_technical_quote_turns", "claim_check_blob_uri", True, True, BlobUriCheckShapeKind.TENANT_SEG4_STRICT, ("demand-rfq-sanitized",), True, True, "chk_dtqt_claim_check_blob_uri_canonical"),
    )


def build_canonical_regime6_helper_registry() -> tuple[Regime6HelperContractSpec, ...]:
    """Return the exact 6 Regime 6 SQL functions consolidated under single-owner migration 064."""
    return (
        Regime6HelperContractSpec("stage_detached_regime6_epoch_tables", 64, Regime6HelperOwnerMode.SINGLE_OWNER_064_TWO_STEP_ACTIVE, False, True, False, False, False, True),
        Regime6HelperContractSpec("finalize_detached_regime6_epoch_tables", 64, Regime6HelperOwnerMode.SINGLE_OWNER_064_TWO_STEP_ACTIVE, False, True, True, False, True, True),
        Regime6HelperContractSpec("attach_regime6_epoch_partition", 64, Regime6HelperOwnerMode.SINGLE_OWNER_064_TWO_STEP_ACTIVE, False, True, True, False, True, False),
        Regime6HelperContractSpec("ensure_regime6_epoch_partition_for_sealed_epoch", 64, Regime6HelperOwnerMode.RETIRED_056_FAIL_CLOSED_DENIED, True, True, False, False, False, False),
        Regime6HelperContractSpec("prepare_sealed_regime6_staging_for_tenant", 64, Regime6HelperOwnerMode.SINGLE_OWNER_064_TWO_STEP_ACTIVE, True, True, False, False, False, True),
        Regime6HelperContractSpec("finalize_and_attach_sealed_regime6_for_tenant", 64, Regime6HelperOwnerMode.SINGLE_OWNER_064_TWO_STEP_ACTIVE, True, True, True, True, True, True),
    )

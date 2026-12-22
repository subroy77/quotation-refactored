"""Ring 0 Shared Kernel Commutative SQL Migration & Chiral Grant Closure Contracts (`Q-DS-31`).

Pure Python stdlib frozen value objects and evaluator (`0` upward imports, `0` floats, `0` `Any`, `0` math).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
import re

_SQL_IDENT_RE = re.compile(r"\A[a-z][a-z0-9_]{1,62}\Z", re.ASCII)

_MIGRATION_FILE_RE = re.compile(r"\Amigrations/([0-9]{3})_([a-z0-9_]+)\.sql\Z", re.ASCII)

_SHA256_LOWER_RE = re.compile(r"\A[0-9a-f]{64}\Z", re.ASCII)

CANONICAL_DEMAND_TABLE_COUNT: int = 53

CANONICAL_DEMAND_MUTABLE_TABLE_COUNT: int = 38

CANONICAL_DEMAND_WORM_TABLE_COUNT: int = 15

CANONICAL_CANARY_CLOSURE_TABLE_COUNT: int = 55

CANONICAL_SEALED_PRE_DEMAND_MIGRATION_COUNT: int = 39

CANONICAL_COMMIT_COPILOT_TURN_ARITY: int = 29


def _require_non_negative_int(value: int, field_name: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"INVALID_NON_NEGATIVE_INT:{field_name}")


class DemandMigrationTableAccessKind(StrEnum):
    """Exact runtime & chiral write-privilege tier enforced across all 53 Demand tables."""

    MUTABLE_RUNTIME_RW = "MUTABLE_RUNTIME_RW"
    MUTABLE_CHIRAL_CANARY_QUEUE = "MUTABLE_CHIRAL_CANARY_QUEUE"
    APPEND_ONLY_RUNTIME_WORM = "APPEND_ONLY_RUNTIME_WORM"
    APPEND_ONLY_CANARY_WORM = "APPEND_ONLY_CANARY_WORM"
    SECURITY_DEFINER_ONLY_WORM = "SECURITY_DEFINER_ONLY_WORM"


_WORM_ACCESS_KINDS: frozenset[DemandMigrationTableAccessKind] = frozenset(
    {
        DemandMigrationTableAccessKind.APPEND_ONLY_RUNTIME_WORM,
        DemandMigrationTableAccessKind.APPEND_ONLY_CANARY_WORM,
        DemandMigrationTableAccessKind.SECURITY_DEFINER_ONLY_WORM,
    }
)


@dataclass(frozen=True, slots=True)
class DemandMigrationTableSpec:
    """Immutable declarative specification for one PostgreSQL 16 Demand-Side table."""

    migration_slot: int
    migration_relpath: str
    table_name: str
    access_kind: DemandMigrationTableAccessKind
    requires_worm_triggers: bool
    requires_chiral_notary_trigger: bool
    blob_uri_columns: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if (
            isinstance(self.migration_slot, bool)
            or not isinstance(self.migration_slot, int)
            or not (30 <= self.migration_slot <= 42)
        ):
            raise ValueError(f"DEMAND_TABLE_SLOT_OUT_OF_RANGE:{self.migration_slot}")
        relpath_match = _MIGRATION_FILE_RE.fullmatch(self.migration_relpath)
        if relpath_match is None:
            raise ValueError(f"INVALID_MIGRATION_RELPATH:{self.migration_relpath}")
        if int(relpath_match.group(1)) != self.migration_slot:
            raise ValueError(
                f"MIGRATION_SLOT_RELPATH_MISMATCH:{self.migration_slot}:{self.migration_relpath}"
            )
        if not _SQL_IDENT_RE.fullmatch(self.table_name):
            raise ValueError(f"INVALID_SQL_TABLE_NAME:{self.table_name}")
        if not isinstance(self.requires_worm_triggers, bool) or not isinstance(
            self.requires_chiral_notary_trigger, bool
        ):
            raise ValueError(f"INVALID_TRIGGER_BOOL_FLAG:{self.table_name}")
        is_worm = self.access_kind in _WORM_ACCESS_KINDS
        if is_worm and not self.requires_worm_triggers:
            raise ValueError(f"WORM_TABLE_MISSING_TRIGGERS:{self.table_name}")
        for col in self.blob_uri_columns:
            if not _SQL_IDENT_RE.fullmatch(col):
                raise ValueError(f"INVALID_BLOB_URI_COLUMN:{col}")
        if len(self.blob_uri_columns) != len(set(self.blob_uri_columns)):
            raise ValueError(f"DUPLICATE_BLOB_URI_COLUMN:{self.table_name}")


@dataclass(frozen=True, slots=True)
class CommutativeMigrationVerificationReceipt:
    """Cryptographic proof that Fresh and Incremental PG16 migration trajectories converged identically."""

    fresh_catalog_digest_sha256: str
    incremental_catalog_digest_sha256: str
    demand_table_count: int
    worm_table_count: int
    canary_closure_table_count: int
    sealed_pre_demand_migration_count: int
    commit_function_grant_arity: int
    cascade_fk_count: int
    unprotected_blob_uri_column_count: int
    forward_050_to_059_ref_count_in_030_042: int
    isomorphic_convergence_passed: bool

    def __post_init__(self) -> None:
        if not _SHA256_LOWER_RE.fullmatch(self.fresh_catalog_digest_sha256):
            raise ValueError("INVALID_FRESH_CATALOG_DIGEST")
        if not _SHA256_LOWER_RE.fullmatch(self.incremental_catalog_digest_sha256):
            raise ValueError("INVALID_INCREMENTAL_CATALOG_DIGEST")
        for field_name, val in (
            ("demand_table_count", self.demand_table_count),
            ("worm_table_count", self.worm_table_count),
            ("canary_closure_table_count", self.canary_closure_table_count),
            ("sealed_pre_demand_migration_count", self.sealed_pre_demand_migration_count),
            ("commit_function_grant_arity", self.commit_function_grant_arity),
            ("cascade_fk_count", self.cascade_fk_count),
            ("unprotected_blob_uri_column_count", self.unprotected_blob_uri_column_count),
            ("forward_050_to_059_ref_count_in_030_042", self.forward_050_to_059_ref_count_in_030_042),
        ):
            _require_non_negative_int(val, field_name)
        if self.worm_table_count > self.demand_table_count:
            raise ValueError("WORM_COUNT_EXCEEDS_DEMAND_TABLE_COUNT")
        if not isinstance(self.isomorphic_convergence_passed, bool):
            raise ValueError("INVALID_ISOMORPHIC_CONVERGENCE_BOOL")
        expected_passed = (
            self.fresh_catalog_digest_sha256 == self.incremental_catalog_digest_sha256
            and self.demand_table_count == CANONICAL_DEMAND_TABLE_COUNT
            and self.worm_table_count == CANONICAL_DEMAND_WORM_TABLE_COUNT
            and self.canary_closure_table_count == CANONICAL_CANARY_CLOSURE_TABLE_COUNT
            and self.sealed_pre_demand_migration_count == CANONICAL_SEALED_PRE_DEMAND_MIGRATION_COUNT
            and self.commit_function_grant_arity == CANONICAL_COMMIT_COPILOT_TURN_ARITY
            and self.cascade_fk_count == 0
            and self.unprotected_blob_uri_column_count == 0
            and self.forward_050_to_059_ref_count_in_030_042 == 0
        )
        if self.isomorphic_convergence_passed is not expected_passed:
            raise ValueError("INCONSISTENT_ISOMORPHIC_CONVERGENCE_RECEIPT")


def evaluate_commutative_migration_closure(
    *,
    specs: tuple[DemandMigrationTableSpec, ...],
    fresh_catalog_digest_sha256: str,
    incremental_catalog_digest_sha256: str,
    canary_closure_table_count: int,
    sealed_pre_demand_migration_count: int,
    commit_function_grant_arity: int,
    cascade_fk_count: int,
    unprotected_blob_uri_column_count: int,
    forward_050_to_059_ref_count_in_030_042: int,
) -> CommutativeMigrationVerificationReceipt:
    """Verifies exact 53-table inventory, 55-table canary closure, 39/39 seal, and Fresh == Incremental parity."""
    names = tuple(spec.table_name for spec in specs)
    if len(names) != len(set(names)):
        raise ValueError("DUPLICATE_DEMAND_TABLE_NAME_IN_REGISTRY")
    worm_count = sum(1 for spec in specs if spec.access_kind in _WORM_ACCESS_KINDS)
    passed = (
        fresh_catalog_digest_sha256 == incremental_catalog_digest_sha256
        and len(specs) == CANONICAL_DEMAND_TABLE_COUNT
        and worm_count == CANONICAL_DEMAND_WORM_TABLE_COUNT
        and canary_closure_table_count == CANONICAL_CANARY_CLOSURE_TABLE_COUNT
        and sealed_pre_demand_migration_count == CANONICAL_SEALED_PRE_DEMAND_MIGRATION_COUNT
        and commit_function_grant_arity == CANONICAL_COMMIT_COPILOT_TURN_ARITY
        and cascade_fk_count == 0
        and unprotected_blob_uri_column_count == 0
        and forward_050_to_059_ref_count_in_030_042 == 0
    )
    return CommutativeMigrationVerificationReceipt(
        fresh_catalog_digest_sha256=fresh_catalog_digest_sha256,
        incremental_catalog_digest_sha256=incremental_catalog_digest_sha256,
        demand_table_count=len(specs),
        worm_table_count=worm_count,
        canary_closure_table_count=canary_closure_table_count,
        sealed_pre_demand_migration_count=sealed_pre_demand_migration_count,
        commit_function_grant_arity=commit_function_grant_arity,
        cascade_fk_count=cascade_fk_count,
        unprotected_blob_uri_column_count=unprotected_blob_uri_column_count,
        forward_050_to_059_ref_count_in_030_042=forward_050_to_059_ref_count_in_030_042,
        isomorphic_convergence_passed=passed,
    )


__all__: tuple[str, ...] = (
    "CANONICAL_CANARY_CLOSURE_TABLE_COUNT",
    "CANONICAL_COMMIT_COPILOT_TURN_ARITY",
    "CANONICAL_DEMAND_MUTABLE_TABLE_COUNT",
    "CANONICAL_DEMAND_TABLE_COUNT",
    "CANONICAL_DEMAND_WORM_TABLE_COUNT",
    "CANONICAL_SEALED_PRE_DEMAND_MIGRATION_COUNT",
    "CommutativeMigrationVerificationReceipt",
    "DemandMigrationTableAccessKind",
    "DemandMigrationTableSpec",
    "evaluate_commutative_migration_closure",
)

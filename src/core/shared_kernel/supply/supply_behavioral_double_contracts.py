"""Single-owner Ring-0 contracts for Supply Behavioral Double Registry,
3-Way Protocol-to-Fake-to-LiveAdapter Signature & Async-Generator Parity,
3-Tenant Isolation Crucible Verification, Cache-Erase Equivalence, and
Read-Only Fitness & Demand Boundary Protection.

Layer: src/core/shared_kernel (Layer 0 — pure Python 3.12 stdlib ONLY;
21 classes, 6 public pure functions, 29 public / 38 non-dunder constants,
56 sorted __all__ exports; 0 upward imports, 0 Any, 0 float, 0 math, 0 I/O,
0 getattr/hasattr/setattr, 0 bare assert, 0 mutable fields, 0 companion fake classes).
Owner: Q-SS-60 (SW-0, Ring-0 Module #19).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
import re
from typing import TypeVar

# ---------------------------------------------------------------------------
# 1. Canonical Constants & Locked Registry Bounds (Zero Floats, Zero Verticals)
# ---------------------------------------------------------------------------

PG_BIGINT_MAX: int = 9_223_372_036_854_775_807
SWAPPABLE_ADAPTER_PORTS_LEGACY_COUNT: int = 16
SWAPPABLE_ADAPTER_PORTS_CANONICAL_COUNT: int = 28
NEW_SUPPLY_FAKE_MODULES_COUNT: int = 6
UPGRADED_EXISTING_SUPPLY_FAKE_FILES_COUNT: int = 14
LIVE_SUBSTRATE_PARITY_STORAGE_ADAPTERS_TARGET: int = 16
SUPPLY_SHARED_DRIVEN_PROTOCOLS_MIN_COUNT: int = 66
MODEL_SLOT_ROUTER_FROZEN_METHOD_COUNT: int = 2
DISCOVERY_FITNESS_MIGRATED_CALL_COUNT_MIN: int = 14
MAX_REGISTRY_TUPLE_ITEMS: int = 64
MAX_TOKEN_LEN: int = 160
SHA256_HEX_LEN: int = 64

DEMAND_CONTROL_ROOM_FAKE_FROZEN_PATH: str = "tests/fakes/demand_control_room_fake.py"
OPTICAL_SANDBOX_FITNESS_FROZEN_PATH: str = (
    "tests/fitness/test_ca05_seccomp_pdfium_ocr_and_bbox_gates.py"
)
RESIDENCY_INSPECTION_DOUBLE_MODULE_CANONICAL: str = (
    "tests/fakes/supply_guild_cassette_fakes.py"
)
RESIDENCY_INSPECTION_DOUBLE_CLASS_CANONICAL: str = "InMemorySupplyModelResidencyFake"

# Preserved optical/sandbox fake symbols: 3 directly invoked by RO optical sandbox fitness
# (call_count, fast_synthetic_mode, _page_cache) + 5 preserved public fake helper symbols.
REQUIRED_PRESERVED_OPTICAL_FITNESS_SYMBOLS: frozenset[str] = frozenset(
    {
        "call_count",
        "extracted_unit_hashes",
        "seed_selection_marks_for_unit",
        "fast_synthetic_mode",
        "seed_synthetic_annotations",
        "_page_cache",
        "set_optical_policy_for_test",
        "record_finops_artifact_delta",
    }
)

CANONICAL_SWAPPABLE_ADAPTER_PORT_SLOTS: tuple[tuple[int, str], ...] = (
    (1, "CatalogCoordinateExtractorPort"),
    (2, "CatalogCorpusTriagePort"),
    (3, "DocumentLayoutExtractionPort"),
    (4, "ProposalDocumentRendererPort"),
    (5, "CatalogRetrievalPort"),
    (6, "CPQRuleGraphPort"),
    (7, "SandboxedMediaParserPort"),
    (8, "CatalogModelSlotRouterPort"),
    (9, "CommercialValuationPort"),
    (10, "VendorSourcingPort"),
    (11, "InstalledBaseHistoryPort"),
    (12, "BlindSpotSafetyCriticPort"),
    (13, "DemandVisionInspectionPort"),
    (14, "ProposalBundleProjectorPort"),
    (15, "DemandSemanticLifterPort"),
    (16, "BuyerPacketExtractionPort"),
    (17, "CatalogVisionSpecialistPort"),
    (18, "GrammarSynthesizerAgentPort"),
    (19, "SymbolicConstraintCompilerPort"),
    (20, "CatalogSafetyCriticPort"),
    (21, "StewardRuleCopilotPort"),
    (22, "SupplyGlassboxAdvisoryPort"),
    (23, "NormativeStandardsPackPort"),
    (24, "CartridgeBundleArchivePort"),
    (25, "EmbeddingBatchProviderPort"),
    (26, "DirectCatalogJobWakeupPort"),
    (27, "ExternalSourceDiscoveryPort"),
    (28, "CatalogSliceExtractorPort"),
)

CANONICAL_SWAPPABLE_PORT_SLOT_BY_NAME: tuple[tuple[str, int], ...] = tuple(
    (name, slot) for slot, name in CANONICAL_SWAPPABLE_ADAPTER_PORT_SLOTS
)

FORBIDDEN_PG_REPO_POD_RAM_CACHE_ATTRS: frozenset[str] = frozenset(
    {
        "_pack_cache",
        "_rate_cache",
        "_chain_cache",
        "_policy_cache",
        "_memo",
    }
)

CANONICAL_NEW_SUPPLY_FAKE_MODULE_PATHS: frozenset[str] = frozenset(
    {
        "tests/fakes/external_discovery_fake.py",
        "tests/fakes/normative_pack_fake.py",
        "tests/fakes/supply_advisory_fake.py",
        "tests/fakes/supply_guild_cassette_fakes.py",
        "tests/fakes/supply_embedding_and_archive_fakes.py",
        "tests/fakes/supply_triage_and_wakeup_fakes.py",
    }
)

_IDENTIFIER_RE: re.Pattern[str] = re.compile(
    r"\A[A-Za-z_][A-Za-z0-9_]{1,127}\Z",
    re.ASCII,
)
_PASCAL_CLASS_RE: re.Pattern[str] = re.compile(
    r"\A[A-Z][A-Za-z0-9]{2,127}\Z",
    re.ASCII,
)
_REPO_REL_PATH_RE: re.Pattern[str] = re.compile(
    r"\A(?:[A-Za-z0-9_][A-Za-z0-9_-]*/)+[A-Za-z_][A-Za-z0-9_]*\.[A-Za-z0-9]+\Z",
    re.ASCII,
)
_FAKE_MODULE_PATH_RE: re.Pattern[str] = re.compile(
    r"\Atests/fakes/(?:[A-Za-z_][A-Za-z0-9_]*/)*[A-Za-z_][A-Za-z0-9_]*\.py\Z",
    re.ASCII,
)
_REASON_CODE_RE: re.Pattern[str] = re.compile(
    r"\A[A-Z][A-Z0-9_]{2,63}\Z",
    re.ASCII,
)
_UUID_LOWER_RE: re.Pattern[str] = re.compile(
    r"\A[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\Z",
    re.ASCII,
)
_SHA256_LOWER_RE: re.Pattern[str] = re.compile(
    r"\A[0-9a-f]{64}\Z",
    re.ASCII,
)
_FORBIDDEN_CONTROL_OR_SPACE_RE: re.Pattern[str] = re.compile(
    r"[\x00-\x1f\x7f\u00a0\u2028\u2029]"
)

# ---------------------------------------------------------------------------
# 2. Typed Exception Hierarchy (5 Classes)
# ---------------------------------------------------------------------------


class SupplyFakeContractError(ValueError):
    """Base contract validation error for Supply behavioral double parity rules."""


class BehavioralDoubleParityViolationError(SupplyFakeContractError):
    """Raised when Protocol, BehavioralDouble, or LiveAdapter parity drifts."""


class TenantIsolationCrucibleError(SupplyFakeContractError):
    """Raised when a behavioral double violates 3-tenant isolation or WalLsn monotonicity."""


class BehavioralDoubleCacheEraseViolationError(SupplyFakeContractError):
    """Raised when Cache-Erase Equivalence or swappable-port registration fails."""


class BehavioralDoubleFidelityViolationError(SupplyFakeContractError):
    """Raised when read-only fitness boundaries or freeze invariants are breached."""


# ---------------------------------------------------------------------------
# 3. Canonical StrEnums (8 Classes)
# ---------------------------------------------------------------------------


class BehavioralDoubleDispositionKind(StrEnum):
    NEW_MODULE = "NEW_MODULE"
    UPGRADE_EXISTING_MODULE = "UPGRADE_EXISTING_MODULE"
    READ_ONLY_FROZEN_BOUNDARY = "READ_ONLY_FROZEN_BOUNDARY"
    RETIRED_CONCRETE_SHIM = "RETIRED_CONCRETE_SHIM"


class ThreeWayParityDriftKind(StrEnum):
    ASYNC_GENERATOR_SCHISM = "ASYNC_GENERATOR_SCHISM"
    CALLABLE_SHAPE_MISMATCH = "CALLABLE_SHAPE_MISMATCH"
    UNPORTED_LIVE_METHOD = "UNPORTED_LIVE_METHOD"
    UNPORTED_FAKE_SYNC_METHOD = "UNPORTED_FAKE_SYNC_METHOD"
    EXTRA_KWARG_DRIFT = "EXTRA_KWARG_DRIFT"
    RETURN_ANNOTATION_DRIFT = "RETURN_ANNOTATION_DRIFT"
    PRODUCTION_TEST_HOOK = "PRODUCTION_TEST_HOOK"
    CONCRETE_ISINSTANCE_COUPLING = "CONCRETE_ISINSTANCE_COUPLING"
    PRIVATE_ADAPTER_IMPORT = "PRIVATE_ADAPTER_IMPORT"
    DEAD_PG_POOL_IMPORT = "DEAD_PG_POOL_IMPORT"


class ThreeWayCallableShapeKind(StrEnum):
    SYNC_FUNCTION = "SYNC_FUNCTION"
    ASYNC_COROUTINE = "ASYNC_COROUTINE"
    ASYNC_GENERATOR = "ASYNC_GENERATOR"
    ASYNC_CONTEXT_MANAGER = "ASYNC_CONTEXT_MANAGER"


class TenantIsolationProbeOutcome(StrEnum):
    ISOLATED_PASS = "ISOLATED_PASS"
    CROSS_TENANT_DATA_LEAK = "CROSS_TENANT_DATA_LEAK"
    UNINITIALIZED_FALLBACK_LEAK = "UNINITIALIZED_FALLBACK_LEAK"
    NULL_TENANT_NOT_REJECTED = "NULL_TENANT_NOT_REJECTED"
    SHARED_MUTABLE_STATE_BLEED = "SHARED_MUTABLE_STATE_BLEED"
    WAL_LSN_NON_MONOTONIC = "WAL_LSN_NON_MONOTONIC"


class BehavioralDoubleCachePolicyKind(StrEnum):
    STATELESS_NO_CACHE = "STATELESS_NO_CACHE"
    SWAPPABLE_PORT_CACHE_ERASE_EQUIVALENT = "SWAPPABLE_PORT_CACHE_ERASE_EQUIVALENT"
    FORBIDDEN_PG_REPO_POD_RAM_CACHE = "FORBIDDEN_PG_REPO_POD_RAM_CACHE"
    IN_MEMORY_TABLE_STORE_ONLY = "IN_MEMORY_TABLE_STORE_ONLY"


class BehavioralDoubleSqlFidelityKind(StrEnum):
    """Canonical sensor taxonomy for SQL/WORM/P-53 behavioral-double fidelity gates."""

    WORM_IMMUTABLE_INSERT_ONLY = "WORM_IMMUTABLE_INSERT_ONLY"
    ENUM_CHECK_SCHEMA_PARITY = "ENUM_CHECK_SCHEMA_PARITY"
    MULTI_FORMAT_NON_PDF_PARITY = "MULTI_FORMAT_NON_PDF_PARITY"
    CANONICAL_RING0_CURRENCY_GUARD = "CANONICAL_RING0_CURRENCY_GUARD"
    ADDITIVE_SCHEMA_SEMANTIC_PARITY = "ADDITIVE_SCHEMA_SEMANTIC_PARITY"
    STEP_UP_AND_DUAL_KEY_PARITY = "STEP_UP_AND_DUAL_KEY_PARITY"


class SupplyFakeLiveParityTier(StrEnum):
    VERIFIED_LIVE_SUBSTRATE_PARITY = "VERIFIED_LIVE_SUBSTRATE_PARITY"
    TARGET_FULL_LIVE_SUBSTRATE_PARITY = "TARGET_FULL_LIVE_SUBSTRATE_PARITY"
    UNIT_CASSETTE_DETERMINISTIC_ONLY = "UNIT_CASSETTE_DETERMINISTIC_ONLY"


class BehavioralDoubleReadOnlyGuardKind(StrEnum):
    """Canonical sensor taxonomy for read-only Demand fake and fitness suite fences."""

    DEMAND_CONTROL_ROOM_FAKE_FROZEN = "DEMAND_CONTROL_ROOM_FAKE_FROZEN"
    OPTICAL_SANDBOX_FITNESS_SUITE_FROZEN = "OPTICAL_SANDBOX_FITNESS_SUITE_FROZEN"
    DISCOVERY_FITNESS_ATOMIC_MIGRATION = "DISCOVERY_FITNESS_ATOMIC_MIGRATION"


ALL_DISPOSITION_KINDS: frozenset[BehavioralDoubleDispositionKind] = frozenset(
    BehavioralDoubleDispositionKind
)
ALL_PARITY_DRIFT_KINDS: frozenset[ThreeWayParityDriftKind] = frozenset(
    ThreeWayParityDriftKind
)
ALL_CALLABLE_SHAPE_KINDS: frozenset[ThreeWayCallableShapeKind] = frozenset(
    ThreeWayCallableShapeKind
)
ALL_ISOLATION_OUTCOMES: frozenset[TenantIsolationProbeOutcome] = frozenset(
    TenantIsolationProbeOutcome
)
ALL_CACHE_POLICY_KINDS: frozenset[BehavioralDoubleCachePolicyKind] = frozenset(
    BehavioralDoubleCachePolicyKind
)
ALL_SQL_FIDELITY_KINDS: frozenset[BehavioralDoubleSqlFidelityKind] = frozenset(
    BehavioralDoubleSqlFidelityKind
)
ALL_LIVE_PARITY_TIERS: frozenset[SupplyFakeLiveParityTier] = frozenset(
    SupplyFakeLiveParityTier
)
ALL_READONLY_GUARD_KINDS: frozenset[BehavioralDoubleReadOnlyGuardKind] = frozenset(
    BehavioralDoubleReadOnlyGuardKind
)

_EnumT = TypeVar("_EnumT", bound=StrEnum)

# ---------------------------------------------------------------------------
# 4. Internal Fail-Closed Validation Helpers (Zero Any, Zero Float, Zero Assert)
# ---------------------------------------------------------------------------


def _require_strict_bool(
    value: object,
    field_name: str,
    err_cls: type[SupplyFakeContractError] = SupplyFakeContractError,
) -> bool:
    if type(value) is not bool:
        raise err_cls(f"{field_name} must be a strict bool")
    return value


def _require_strict_int(
    value: object,
    field_name: str,
    *,
    min_value: int = 0,
    max_value: int = PG_BIGINT_MAX,
    err_cls: type[SupplyFakeContractError] = SupplyFakeContractError,
) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise err_cls(f"{field_name} must be a strict non-bool int")
    if value < min_value or value > max_value:
        raise err_cls(
            f"{field_name} out of bounds: expected {min_value}..{max_value}, got {value}"
        )
    return value


def _require_enum_member(
    value: object,
    enum_cls: type[_EnumT],
    allowed: frozenset[_EnumT],
    field_name: str,
    err_cls: type[SupplyFakeContractError] = SupplyFakeContractError,
) -> _EnumT:
    if not isinstance(value, enum_cls) or value not in allowed:
        raise err_cls(f"{field_name} must be a canonical {enum_cls.__name__} member")
    return value


def _require_clean_token(
    value: object,
    field_name: str,
    pattern: re.Pattern[str],
    *,
    max_len: int = MAX_TOKEN_LEN,
    err_cls: type[SupplyFakeContractError] = SupplyFakeContractError,
) -> str:
    if not isinstance(value, str):
        raise err_cls(f"{field_name} must be a str")
    if len(value) == 0 or len(value) > max_len:
        raise err_cls(f"{field_name} length must be 1..{max_len}")
    if _FORBIDDEN_CONTROL_OR_SPACE_RE.search(value) is not None:
        raise err_cls(f"{field_name} contains forbidden control or unicode-space characters")
    if value != value.strip():
        raise err_cls(f"{field_name} must not have leading or trailing whitespace")
    if pattern.fullmatch(value) is None:
        raise err_cls(f"{field_name} failed canonical format validation: {value!r}")
    return value


def _require_clean_repo_path(
    value: object,
    field_name: str,
    err_cls: type[SupplyFakeContractError] = SupplyFakeContractError,
) -> str:
    path = _require_clean_token(value, field_name, _REPO_REL_PATH_RE, max_len=200, err_cls=err_cls)
    for seg in path.split("/"):
        if seg in ("", ".", ".."):
            raise err_cls(f"{field_name} contains illegal path traversal segment: {path!r}")
    return path


def _require_clean_fake_module_path(
    value: object,
    field_name: str,
    err_cls: type[SupplyFakeContractError] = SupplyFakeContractError,
) -> str:
    path = _require_clean_token(
        value, field_name, _FAKE_MODULE_PATH_RE, max_len=200, err_cls=err_cls
    )
    if len(path) < 16:
        raise err_cls(f"{field_name} must be a valid Python module under tests/fakes/: {path!r}")
    return path


def _require_token_tuple(
    value: object,
    field_name: str,
    pattern: re.Pattern[str],
    *,
    min_items: int = 0,
    max_items: int = MAX_REGISTRY_TUPLE_ITEMS,
    require_unique: bool = True,
    err_cls: type[SupplyFakeContractError] = SupplyFakeContractError,
) -> tuple[str, ...]:
    if not isinstance(value, tuple):
        raise err_cls(f"{field_name} must be an immutable tuple")
    if len(value) < min_items or len(value) > max_items:
        raise err_cls(
            f"{field_name} length must be {min_items}..{max_items}, got {len(value)}"
        )
    validated: list[str] = []
    seen: set[str] = set()
    for idx, item in enumerate(value):
        clean = _require_clean_token(item, f"{field_name}[{idx}]", pattern, err_cls=err_cls)
        if require_unique and clean in seen:
            raise err_cls(f"{field_name} contains duplicate token: {clean!r}")
        seen.add(clean)
        validated.append(clean)
    return tuple(validated)


def _require_enum_tuple(
    value: object,
    enum_cls: type[_EnumT],
    allowed: frozenset[_EnumT],
    field_name: str,
    *,
    min_items: int = 0,
    max_items: int = MAX_REGISTRY_TUPLE_ITEMS,
    require_unique: bool = True,
    err_cls: type[SupplyFakeContractError] = SupplyFakeContractError,
) -> tuple[_EnumT, ...]:
    if not isinstance(value, tuple):
        raise err_cls(f"{field_name} must be an immutable tuple")
    if len(value) < min_items or len(value) > max_items:
        raise err_cls(
            f"{field_name} length must be {min_items}..{max_items}, got {len(value)}"
        )
    validated: list[_EnumT] = []
    seen: set[_EnumT] = set()
    for idx, item in enumerate(value):
        member = _require_enum_member(
            item, enum_cls, allowed, f"{field_name}[{idx}]", err_cls=err_cls
        )
        if require_unique and member in seen:
            raise err_cls(f"{field_name} contains duplicate enum member: {member.value!r}")
        seen.add(member)
        validated.append(member)
    return tuple(validated)


# ---------------------------------------------------------------------------
# 5. Frozen Immutable Ring-0 Value Records (8 Classes)
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class BehavioralDoubleRegistryEntryDto:
    """Canonical registry entry for one Supply or Shared behavioral double."""

    double_class_name: str
    module_path: str
    disposition: BehavioralDoubleDispositionKind
    implemented_port_names: tuple[str, ...]
    paired_live_adapter_names: tuple[str, ...]
    swappable_port_slot: int | None
    cache_policy: BehavioralDoubleCachePolicyKind
    tracks_monotonic_wal_lsn: bool
    fail_closed_null_tenant: bool
    live_parity_tier: SupplyFakeLiveParityTier
    private_adapter_import_count: int
    dead_pg_pool_import_count: int

    def __post_init__(self) -> None:
        _require_clean_token(self.double_class_name, "double_class_name", _PASCAL_CLASS_RE)
        path = _require_clean_fake_module_path(self.module_path, "module_path")
        disp = _require_enum_member(
            self.disposition,
            BehavioralDoubleDispositionKind,
            ALL_DISPOSITION_KINDS,
            "disposition",
        )
        ports = _require_token_tuple(
            self.implemented_port_names,
            "implemented_port_names",
            _PASCAL_CLASS_RE,
            min_items=1,
            max_items=8,
        )
        _require_token_tuple(
            self.paired_live_adapter_names,
            "paired_live_adapter_names",
            _PASCAL_CLASS_RE,
            min_items=0,
            max_items=8,
        )
        if self.swappable_port_slot is not None:
            slot_num = _require_strict_int(
                self.swappable_port_slot,
                "swappable_port_slot",
                min_value=1,
                max_value=SWAPPABLE_ADAPTER_PORTS_CANONICAL_COUNT,
            )
            canonical_port = dict(CANONICAL_SWAPPABLE_ADAPTER_PORT_SLOTS)[slot_num]
            if canonical_port not in ports:
                raise BehavioralDoubleCacheEraseViolationError(
                    f"swappable_port_slot={slot_num} ({canonical_port}) must be listed in implemented_port_names"
                )
        policy = _require_enum_member(
            self.cache_policy,
            BehavioralDoubleCachePolicyKind,
            ALL_CACHE_POLICY_KINDS,
            "cache_policy",
        )
        if policy is BehavioralDoubleCachePolicyKind.FORBIDDEN_PG_REPO_POD_RAM_CACHE:
            raise BehavioralDoubleCacheEraseViolationError(
                "Registered behavioral double must never retain FORBIDDEN_PG_REPO_POD_RAM_CACHE"
            )
        if (
            policy is BehavioralDoubleCachePolicyKind.SWAPPABLE_PORT_CACHE_ERASE_EQUIVALENT
            and self.swappable_port_slot is None
        ):
            raise BehavioralDoubleCacheEraseViolationError(
                "SWAPPABLE_PORT_CACHE_ERASE_EQUIVALENT requires a valid swappable_port_slot (1..28)"
            )
        _require_strict_bool(self.tracks_monotonic_wal_lsn, "tracks_monotonic_wal_lsn")
        fail_closed = _require_strict_bool(
            self.fail_closed_null_tenant, "fail_closed_null_tenant"
        )
        _require_enum_member(
            self.live_parity_tier,
            SupplyFakeLiveParityTier,
            ALL_LIVE_PARITY_TIERS,
            "live_parity_tier",
        )
        priv_cnt = _require_strict_int(
            self.private_adapter_import_count,
            "private_adapter_import_count",
            min_value=0,
            max_value=1024,
        )
        dead_pg = _require_strict_int(
            self.dead_pg_pool_import_count,
            "dead_pg_pool_import_count",
            min_value=0,
            max_value=1024,
        )
        if (
            path == DEMAND_CONTROL_ROOM_FAKE_FROZEN_PATH
            and disp is not BehavioralDoubleDispositionKind.READ_ONLY_FROZEN_BOUNDARY
        ):
            raise BehavioralDoubleFidelityViolationError(
                "demand_control_room_fake.py is READ_ONLY_FROZEN_BOUNDARY and cannot be modified or retired"
            )
        if disp in (
            BehavioralDoubleDispositionKind.NEW_MODULE,
            BehavioralDoubleDispositionKind.UPGRADE_EXISTING_MODULE,
        ):
            if not fail_closed:
                raise TenantIsolationCrucibleError(
                    "Active behavioral double must enforce fail_closed_null_tenant=True"
                )
            if priv_cnt != 0 or dead_pg != 0:
                raise BehavioralDoubleParityViolationError(
                    "Active behavioral double must have 0 private adapter imports and 0 dead pg_pool imports"
                )


@dataclass(frozen=True, slots=True)
class ThreeWayMethodSignatureSpecDto:
    """3-way callable shape and signature comparison record across (Protocol, Fake, LiveAdapter)."""

    port_name: str
    method_name: str
    protocol_shape: ThreeWayCallableShapeKind
    fake_shape: ThreeWayCallableShapeKind
    live_adapter_shape: ThreeWayCallableShapeKind
    protocol_param_names: tuple[str, ...]
    fake_param_names: tuple[str, ...]
    live_adapter_param_names: tuple[str, ...]
    is_declared_on_protocol: bool
    has_production_test_hook_param: bool
    return_annotation_matches: bool

    def __post_init__(self) -> None:
        _require_clean_token(self.port_name, "port_name", _PASCAL_CLASS_RE)
        _require_clean_token(self.method_name, "method_name", _IDENTIFIER_RE)
        _require_enum_member(
            self.protocol_shape,
            ThreeWayCallableShapeKind,
            ALL_CALLABLE_SHAPE_KINDS,
            "protocol_shape",
        )
        _require_enum_member(
            self.fake_shape,
            ThreeWayCallableShapeKind,
            ALL_CALLABLE_SHAPE_KINDS,
            "fake_shape",
        )
        _require_enum_member(
            self.live_adapter_shape,
            ThreeWayCallableShapeKind,
            ALL_CALLABLE_SHAPE_KINDS,
            "live_adapter_shape",
        )
        _require_token_tuple(
            self.protocol_param_names, "protocol_param_names", _IDENTIFIER_RE, min_items=0, max_items=32
        )
        _require_token_tuple(
            self.fake_param_names, "fake_param_names", _IDENTIFIER_RE, min_items=0, max_items=32
        )
        _require_token_tuple(
            self.live_adapter_param_names,
            "live_adapter_param_names",
            _IDENTIFIER_RE,
            min_items=0,
            max_items=32,
        )
        _require_strict_bool(self.is_declared_on_protocol, "is_declared_on_protocol")
        _require_strict_bool(self.has_production_test_hook_param, "has_production_test_hook_param")
        _require_strict_bool(self.return_annotation_matches, "return_annotation_matches")


@dataclass(frozen=True, slots=True)
class ThreeWayParityAuditReceiptDto:
    """Immutable 3-way parity evaluation verdict."""

    port_name: str
    method_name: str
    is_parity_clean: bool
    detected_drifts: tuple[ThreeWayParityDriftKind, ...]
    reason_code: str

    def __post_init__(self) -> None:
        _require_clean_token(self.port_name, "port_name", _PASCAL_CLASS_RE)
        _require_clean_token(self.method_name, "method_name", _IDENTIFIER_RE)
        clean = _require_strict_bool(self.is_parity_clean, "is_parity_clean")
        drifts = _require_enum_tuple(
            self.detected_drifts,
            ThreeWayParityDriftKind,
            ALL_PARITY_DRIFT_KINDS,
            "detected_drifts",
            min_items=0,
            max_items=len(ALL_PARITY_DRIFT_KINDS),
        )
        _require_clean_token(self.reason_code, "reason_code", _REASON_CODE_RE, max_len=64)
        if clean and len(drifts) != 0:
            raise BehavioralDoubleParityViolationError(
                "is_parity_clean=True is contradictory when detected_drifts is non-empty"
            )
        if not clean and len(drifts) == 0:
            raise BehavioralDoubleParityViolationError(
                "is_parity_clean=False requires at least one detected_drifts entry"
            )


@dataclass(frozen=True, slots=True)
class TenantIsolationCrucibleObservationDto:
    """Observed 3-tenant isolation crucible telemetry (Uninitialized _|_ Tenant_A _|_ Tenant_B)."""

    double_class_name: str
    operation_name: str
    tenant_a_uuid: str
    tenant_b_uuid: str
    null_tenant_raised_permission_error: bool
    uninitialized_returned_empty_or_neutral: bool
    tenant_b_saw_tenant_a_data: bool
    tenant_b_mutated_by_tenant_a_flag: bool
    tenant_a_wal_lsn_before: int
    tenant_a_wal_lsn_after: int
    tenant_b_wal_lsn_unchanged: bool
    is_mutating_operation: bool

    def __post_init__(self) -> None:
        _require_clean_token(
            self.double_class_name,
            "double_class_name",
            _PASCAL_CLASS_RE,
            err_cls=TenantIsolationCrucibleError,
        )
        _require_clean_token(
            self.operation_name,
            "operation_name",
            _IDENTIFIER_RE,
            err_cls=TenantIsolationCrucibleError,
        )
        tid_a = _require_clean_token(
            self.tenant_a_uuid,
            "tenant_a_uuid",
            _UUID_LOWER_RE,
            max_len=36,
            err_cls=TenantIsolationCrucibleError,
        )
        tid_b = _require_clean_token(
            self.tenant_b_uuid,
            "tenant_b_uuid",
            _UUID_LOWER_RE,
            max_len=36,
            err_cls=TenantIsolationCrucibleError,
        )
        if tid_a == tid_b:
            raise TenantIsolationCrucibleError(
                "tenant_a_uuid and tenant_b_uuid must be distinct tenant UUIDs"
            )
        _require_strict_bool(
            self.null_tenant_raised_permission_error,
            "null_tenant_raised_permission_error",
            err_cls=TenantIsolationCrucibleError,
        )
        _require_strict_bool(
            self.uninitialized_returned_empty_or_neutral,
            "uninitialized_returned_empty_or_neutral",
            err_cls=TenantIsolationCrucibleError,
        )
        _require_strict_bool(
            self.tenant_b_saw_tenant_a_data,
            "tenant_b_saw_tenant_a_data",
            err_cls=TenantIsolationCrucibleError,
        )
        _require_strict_bool(
            self.tenant_b_mutated_by_tenant_a_flag,
            "tenant_b_mutated_by_tenant_a_flag",
            err_cls=TenantIsolationCrucibleError,
        )
        _require_strict_int(
            self.tenant_a_wal_lsn_before,
            "tenant_a_wal_lsn_before",
            min_value=0,
            max_value=PG_BIGINT_MAX,
            err_cls=TenantIsolationCrucibleError,
        )
        _require_strict_int(
            self.tenant_a_wal_lsn_after,
            "tenant_a_wal_lsn_after",
            min_value=0,
            max_value=PG_BIGINT_MAX,
            err_cls=TenantIsolationCrucibleError,
        )
        _require_strict_bool(
            self.tenant_b_wal_lsn_unchanged,
            "tenant_b_wal_lsn_unchanged",
            err_cls=TenantIsolationCrucibleError,
        )
        _require_strict_bool(
            self.is_mutating_operation,
            "is_mutating_operation",
            err_cls=TenantIsolationCrucibleError,
        )


@dataclass(frozen=True, slots=True)
class TenantIsolationCrucibleVerdictDto:
    """Immutable 3-tenant isolation crucible evaluation verdict."""

    double_class_name: str
    operation_name: str
    is_isolated: bool
    outcomes: tuple[TenantIsolationProbeOutcome, ...]
    wal_lsn_delta: int

    def __post_init__(self) -> None:
        _require_clean_token(
            self.double_class_name,
            "double_class_name",
            _PASCAL_CLASS_RE,
            err_cls=TenantIsolationCrucibleError,
        )
        _require_clean_token(
            self.operation_name,
            "operation_name",
            _IDENTIFIER_RE,
            err_cls=TenantIsolationCrucibleError,
        )
        isolated = _require_strict_bool(
            self.is_isolated, "is_isolated", err_cls=TenantIsolationCrucibleError
        )
        outs = _require_enum_tuple(
            self.outcomes,
            TenantIsolationProbeOutcome,
            ALL_ISOLATION_OUTCOMES,
            "outcomes",
            min_items=1,
            max_items=len(ALL_ISOLATION_OUTCOMES),
            err_cls=TenantIsolationCrucibleError,
        )
        delta = _require_strict_int(
            self.wal_lsn_delta,
            "wal_lsn_delta",
            min_value=-PG_BIGINT_MAX,
            max_value=PG_BIGINT_MAX,
            err_cls=TenantIsolationCrucibleError,
        )
        if isolated:
            if outs != (TenantIsolationProbeOutcome.ISOLATED_PASS,):
                raise TenantIsolationCrucibleError(
                    "is_isolated=True requires outcomes == (ISOLATED_PASS,)"
                )
            if delta < 0:
                raise TenantIsolationCrucibleError(
                    "is_isolated=True cannot carry a negative wal_lsn_delta"
                )
        else:
            if TenantIsolationProbeOutcome.ISOLATED_PASS in outs:
                raise TenantIsolationCrucibleError(
                    "is_isolated=False must not include ISOLATED_PASS in outcomes"
                )


@dataclass(frozen=True, slots=True)
class BehavioralDoubleCacheEraseProofDto:
    """Proof witness record verifying Cache-Erase Equivalence f(x) == (clear_cache(); f(x))."""

    port_name: str
    adapter_or_double_class: str
    swappable_port_slot: int | None
    cache_policy: BehavioralDoubleCachePolicyKind
    registered_in_swappable_ports: bool
    exposes_clear_cache: bool
    pre_clear_result_sha256: str
    post_clear_result_sha256: str
    post_mutation_stale_detected: bool
    retained_active_state_after_clear: bool

    def __post_init__(self) -> None:
        _require_clean_token(
            self.port_name,
            "port_name",
            _PASCAL_CLASS_RE,
            err_cls=BehavioralDoubleCacheEraseViolationError,
        )
        _require_clean_token(
            self.adapter_or_double_class,
            "adapter_or_double_class",
            _PASCAL_CLASS_RE,
            err_cls=BehavioralDoubleCacheEraseViolationError,
        )
        reg = _require_strict_bool(
            self.registered_in_swappable_ports,
            "registered_in_swappable_ports",
            err_cls=BehavioralDoubleCacheEraseViolationError,
        )
        if self.swappable_port_slot is not None:
            _require_strict_int(
                self.swappable_port_slot,
                "swappable_port_slot",
                min_value=1,
                max_value=SWAPPABLE_ADAPTER_PORTS_CANONICAL_COUNT,
                err_cls=BehavioralDoubleCacheEraseViolationError,
            )
        if reg and self.swappable_port_slot is None:
            raise BehavioralDoubleCacheEraseViolationError(
                "registered_in_swappable_ports=True requires a non-null swappable_port_slot (1..28)"
            )
        if not reg and self.swappable_port_slot is not None:
            raise BehavioralDoubleCacheEraseViolationError(
                "registered_in_swappable_ports=False must have swappable_port_slot=None"
            )
        _require_enum_member(
            self.cache_policy,
            BehavioralDoubleCachePolicyKind,
            ALL_CACHE_POLICY_KINDS,
            "cache_policy",
            err_cls=BehavioralDoubleCacheEraseViolationError,
        )
        _require_strict_bool(
            self.exposes_clear_cache,
            "exposes_clear_cache",
            err_cls=BehavioralDoubleCacheEraseViolationError,
        )
        _require_clean_token(
            self.pre_clear_result_sha256,
            "pre_clear_result_sha256",
            _SHA256_LOWER_RE,
            max_len=SHA256_HEX_LEN,
            err_cls=BehavioralDoubleCacheEraseViolationError,
        )
        _require_clean_token(
            self.post_clear_result_sha256,
            "post_clear_result_sha256",
            _SHA256_LOWER_RE,
            max_len=SHA256_HEX_LEN,
            err_cls=BehavioralDoubleCacheEraseViolationError,
        )
        _require_strict_bool(
            self.post_mutation_stale_detected,
            "post_mutation_stale_detected",
            err_cls=BehavioralDoubleCacheEraseViolationError,
        )
        _require_strict_bool(
            self.retained_active_state_after_clear,
            "retained_active_state_after_clear",
            err_cls=BehavioralDoubleCacheEraseViolationError,
        )


@dataclass(frozen=True, slots=True)
class SupplyFakeReadOnlyBoundaryAuditDto:
    """Verification receipt locking read-only Demand fake and fitness suite boundaries."""

    demand_control_room_fake_edit_count: int
    optical_sandbox_fitness_edit_count: int
    model_slot_router_method_count: int
    residency_inspection_double_module: str
    residency_inspection_double_class: str
    preserved_optical_fitness_symbols: tuple[str, ...]
    discovery_fitness_streaming_guard_intact: bool
    discovery_fitness_migrated_call_count: int

    def __post_init__(self) -> None:
        _require_strict_int(
            self.demand_control_room_fake_edit_count,
            "demand_control_room_fake_edit_count",
            min_value=0,
            max_value=1024,
            err_cls=BehavioralDoubleFidelityViolationError,
        )
        _require_strict_int(
            self.optical_sandbox_fitness_edit_count,
            "optical_sandbox_fitness_edit_count",
            min_value=0,
            max_value=1024,
            err_cls=BehavioralDoubleFidelityViolationError,
        )
        _require_strict_int(
            self.model_slot_router_method_count,
            "model_slot_router_method_count",
            min_value=1,
            max_value=64,
            err_cls=BehavioralDoubleFidelityViolationError,
        )
        _require_clean_fake_module_path(
            self.residency_inspection_double_module,
            "residency_inspection_double_module",
            err_cls=BehavioralDoubleFidelityViolationError,
        )
        _require_clean_token(
            self.residency_inspection_double_class,
            "residency_inspection_double_class",
            _PASCAL_CLASS_RE,
            err_cls=BehavioralDoubleFidelityViolationError,
        )
        _require_token_tuple(
            self.preserved_optical_fitness_symbols,
            "preserved_optical_fitness_symbols",
            _IDENTIFIER_RE,
            min_items=1,
            max_items=32,
            err_cls=BehavioralDoubleFidelityViolationError,
        )
        _require_strict_bool(
            self.discovery_fitness_streaming_guard_intact,
            "discovery_fitness_streaming_guard_intact",
            err_cls=BehavioralDoubleFidelityViolationError,
        )
        _require_strict_int(
            self.discovery_fitness_migrated_call_count,
            "discovery_fitness_migrated_call_count",
            min_value=0,
            max_value=1024,
            err_cls=BehavioralDoubleFidelityViolationError,
        )


@dataclass(frozen=True, slots=True)
class SupplyFakeFreezeSummaryDto:
    """Top-level behavioral double architecture freeze certification record."""

    new_fake_modules_count: int
    upgraded_existing_fake_files_count: int
    swappable_ports_total_count: int
    covered_supply_driven_ports_count: int
    uncovered_supply_driven_ports_count: int
    private_adapter_imports_remaining: int
    dead_pg_pool_imports_remaining: int
    pg_repo_pod_ram_caches_remaining: int
    live_substrate_parity_target_count: int
    demand_control_room_fake_edits: int
    optical_sandbox_fitness_edits: int

    def __post_init__(self) -> None:
        for fname, val, hi in (
            ("new_fake_modules_count", self.new_fake_modules_count, 64),
            ("upgraded_existing_fake_files_count", self.upgraded_existing_fake_files_count, 128),
            ("swappable_ports_total_count", self.swappable_ports_total_count, 128),
            ("covered_supply_driven_ports_count", self.covered_supply_driven_ports_count, 256),
            ("uncovered_supply_driven_ports_count", self.uncovered_supply_driven_ports_count, 256),
            ("private_adapter_imports_remaining", self.private_adapter_imports_remaining, 1024),
            ("dead_pg_pool_imports_remaining", self.dead_pg_pool_imports_remaining, 1024),
            ("pg_repo_pod_ram_caches_remaining", self.pg_repo_pod_ram_caches_remaining, 128),
            ("live_substrate_parity_target_count", self.live_substrate_parity_target_count, 128),
            ("demand_control_room_fake_edits", self.demand_control_room_fake_edits, 128),
            ("optical_sandbox_fitness_edits", self.optical_sandbox_fitness_edits, 128),
        ):
            _require_strict_int(val, fname, min_value=0, max_value=hi)


# ---------------------------------------------------------------------------
# 6. Pure Ring-0 Verification Functions (6 Public Functions)
# ---------------------------------------------------------------------------


def evaluate_three_way_method_parity(
    spec: ThreeWayMethodSignatureSpecDto,
) -> ThreeWayParityAuditReceiptDto:
    """Evaluates exact 3-way callable shape, parameter, return, and test-hook parity."""
    if not isinstance(spec, ThreeWayMethodSignatureSpecDto):
        raise BehavioralDoubleParityViolationError(
            "spec must be a ThreeWayMethodSignatureSpecDto"
        )
    drifts: list[ThreeWayParityDriftKind] = []
    if not spec.is_declared_on_protocol:
        if spec.method_name.endswith("_sync"):
            drifts.append(ThreeWayParityDriftKind.UNPORTED_FAKE_SYNC_METHOD)
        else:
            drifts.append(ThreeWayParityDriftKind.UNPORTED_LIVE_METHOD)
    if (
        spec.protocol_shape is not spec.fake_shape
        or spec.protocol_shape is not spec.live_adapter_shape
    ):
        if ThreeWayCallableShapeKind.ASYNC_GENERATOR in (
            spec.protocol_shape,
            spec.fake_shape,
            spec.live_adapter_shape,
        ):
            drifts.append(ThreeWayParityDriftKind.ASYNC_GENERATOR_SCHISM)
        else:
            drifts.append(ThreeWayParityDriftKind.CALLABLE_SHAPE_MISMATCH)
    if (
        spec.protocol_param_names != spec.fake_param_names
        or spec.protocol_param_names != spec.live_adapter_param_names
    ):
        drifts.append(ThreeWayParityDriftKind.EXTRA_KWARG_DRIFT)
    if spec.has_production_test_hook_param:
        drifts.append(ThreeWayParityDriftKind.PRODUCTION_TEST_HOOK)
    if not spec.return_annotation_matches:
        drifts.append(ThreeWayParityDriftKind.RETURN_ANNOTATION_DRIFT)

    if len(drifts) == 0:
        return ThreeWayParityAuditReceiptDto(
            port_name=spec.port_name,
            method_name=spec.method_name,
            is_parity_clean=True,
            detected_drifts=(),
            reason_code="THREE_WAY_PARITY_VERIFIED",
        )
    return ThreeWayParityAuditReceiptDto(
        port_name=spec.port_name,
        method_name=spec.method_name,
        is_parity_clean=False,
        detected_drifts=tuple(drifts),
        reason_code="THREE_WAY_PARITY_DRIFT_DETECTED",
    )


def evaluate_tenant_isolation_crucible(
    obs: TenantIsolationCrucibleObservationDto,
) -> TenantIsolationCrucibleVerdictDto:
    """Evaluates 3-tenant isolation (Uninitialized _|_ Tenant_A _|_ Tenant_B) and WalLsn monotonicity."""
    if not isinstance(obs, TenantIsolationCrucibleObservationDto):
        raise TenantIsolationCrucibleError(
            "obs must be a TenantIsolationCrucibleObservationDto"
        )
    outcomes: list[TenantIsolationProbeOutcome] = []
    if not obs.null_tenant_raised_permission_error:
        outcomes.append(TenantIsolationProbeOutcome.NULL_TENANT_NOT_REJECTED)
    if not obs.uninitialized_returned_empty_or_neutral:
        outcomes.append(TenantIsolationProbeOutcome.UNINITIALIZED_FALLBACK_LEAK)
    if obs.tenant_b_saw_tenant_a_data:
        outcomes.append(TenantIsolationProbeOutcome.CROSS_TENANT_DATA_LEAK)
    if obs.tenant_b_mutated_by_tenant_a_flag or not obs.tenant_b_wal_lsn_unchanged:
        outcomes.append(TenantIsolationProbeOutcome.SHARED_MUTABLE_STATE_BLEED)

    delta = obs.tenant_a_wal_lsn_after - obs.tenant_a_wal_lsn_before
    if obs.is_mutating_operation:
        if delta <= 0:
            outcomes.append(TenantIsolationProbeOutcome.WAL_LSN_NON_MONOTONIC)
    else:
        if delta != 0:
            outcomes.append(TenantIsolationProbeOutcome.WAL_LSN_NON_MONOTONIC)

    if len(outcomes) == 0:
        return TenantIsolationCrucibleVerdictDto(
            double_class_name=obs.double_class_name,
            operation_name=obs.operation_name,
            is_isolated=True,
            outcomes=(TenantIsolationProbeOutcome.ISOLATED_PASS,),
            wal_lsn_delta=delta,
        )
    return TenantIsolationCrucibleVerdictDto(
        double_class_name=obs.double_class_name,
        operation_name=obs.operation_name,
        is_isolated=False,
        outcomes=tuple(outcomes),
        wal_lsn_delta=delta,
    )


def verify_behavioral_double_cache_erase_equivalence(
    proof: BehavioralDoubleCacheEraseProofDto,
) -> bool:
    """Enforces Cache-Erase Equivalence f(x) == (clear_cache(); f(x)) and #01..#28 bijection."""
    if not isinstance(proof, BehavioralDoubleCacheEraseProofDto):
        raise BehavioralDoubleCacheEraseViolationError(
            "proof must be a BehavioralDoubleCacheEraseProofDto"
        )
    if proof.cache_policy is BehavioralDoubleCachePolicyKind.FORBIDDEN_PG_REPO_POD_RAM_CACHE:
        raise BehavioralDoubleCacheEraseViolationError(
            f"PG16 repository pod-RAM cache is forbidden on {proof.adapter_or_double_class}"
        )
    expected_slot = dict(CANONICAL_SWAPPABLE_PORT_SLOT_BY_NAME).get(proof.port_name)
    if proof.registered_in_swappable_ports:
        if expected_slot is None or expected_slot != proof.swappable_port_slot:
            raise BehavioralDoubleCacheEraseViolationError(
                f"{proof.port_name} slot mismatch: expected {expected_slot}, got {proof.swappable_port_slot}"
            )
    else:
        if expected_slot is not None:
            raise BehavioralDoubleCacheEraseViolationError(
                f"{proof.port_name} is canonical swappable slot #{expected_slot} and cannot claim registered_in_swappable_ports=False"
            )
    if proof.cache_policy is BehavioralDoubleCachePolicyKind.SWAPPABLE_PORT_CACHE_ERASE_EQUIVALENT:
        if not proof.registered_in_swappable_ports or proof.swappable_port_slot is None:
            raise BehavioralDoubleCacheEraseViolationError(
                f"{proof.port_name} must be registered in swappable_adapter_ports (#01..#28)"
            )
        if not proof.exposes_clear_cache:
            raise BehavioralDoubleCacheEraseViolationError(
                f"Swappable cached adapter {proof.adapter_or_double_class} must expose clear_cache()"
            )
    elif proof.cache_policy in (
        BehavioralDoubleCachePolicyKind.STATELESS_NO_CACHE,
        BehavioralDoubleCachePolicyKind.IN_MEMORY_TABLE_STORE_ONLY,
    ):
        pass
    else:
        raise BehavioralDoubleCacheEraseViolationError(
            f"Unhandled cache_policy: {proof.cache_policy!r}"
        )

    if proof.post_mutation_stale_detected:
        raise BehavioralDoubleCacheEraseViolationError(
            f"Stale post-mutation read detected on {proof.adapter_or_double_class}"
        )
    if not proof.retained_active_state_after_clear:
        raise BehavioralDoubleCacheEraseViolationError(
            f"Clearing cache destroyed active mounted state on {proof.adapter_or_double_class}"
        )
    if proof.pre_clear_result_sha256 != proof.post_clear_result_sha256:
        raise BehavioralDoubleCacheEraseViolationError(
            f"Cache-Erase Equivalence digest mismatch on {proof.adapter_or_double_class}"
        )
    return True


def verify_swappable_port_registry_lockstep(
    port_slots: tuple[tuple[int, str], ...],
) -> bool:
    """Verifies exact 1..28 swappable_adapter_ports slot-to-Protocol bijection."""
    if not isinstance(port_slots, tuple):
        raise BehavioralDoubleCacheEraseViolationError(
            "port_slots must be an immutable tuple of (slot, port_name) pairs"
        )
    if len(port_slots) != SWAPPABLE_ADAPTER_PORTS_CANONICAL_COUNT:
        raise BehavioralDoubleCacheEraseViolationError(
            f"Expected exact {SWAPPABLE_ADAPTER_PORTS_CANONICAL_COUNT} swappable ports, got {len(port_slots)}"
        )
    validated: list[tuple[int, str]] = []
    for idx, entry in enumerate(port_slots):
        if not isinstance(entry, tuple) or len(entry) != 2:
            raise BehavioralDoubleCacheEraseViolationError(
                f"port_slots[{idx}] must be a 2-tuple (slot_index, port_name)"
            )
        slot_num = _require_strict_int(
            entry[0],
            f"port_slots[{idx}][0]",
            min_value=1,
            max_value=SWAPPABLE_ADAPTER_PORTS_CANONICAL_COUNT,
            err_cls=BehavioralDoubleCacheEraseViolationError,
        )
        port_name = _require_clean_token(
            entry[1],
            f"port_slots[{idx}][1]",
            _PASCAL_CLASS_RE,
            err_cls=BehavioralDoubleCacheEraseViolationError,
        )
        validated.append((slot_num, port_name))
    if tuple(validated) != CANONICAL_SWAPPABLE_ADAPTER_PORT_SLOTS:
        raise BehavioralDoubleCacheEraseViolationError(
            "swappable_adapter_ports diverged from canonical #01..#28 lockstep registry"
        )
    return True


def verify_readonly_fitness_and_demand_boundary(
    audit: SupplyFakeReadOnlyBoundaryAuditDto,
) -> bool:
    """Enforces zero-edit read-only boundaries on Demand control-room fake and optical fitness suite."""
    if not isinstance(audit, SupplyFakeReadOnlyBoundaryAuditDto):
        raise BehavioralDoubleFidelityViolationError(
            "audit must be a SupplyFakeReadOnlyBoundaryAuditDto"
        )
    if audit.demand_control_room_fake_edit_count != 0:
        raise BehavioralDoubleFidelityViolationError(
            "Read-only Demand control-room fake boundary forbids edits (0 edits permitted)"
        )
    if audit.optical_sandbox_fitness_edit_count != 0:
        raise BehavioralDoubleFidelityViolationError(
            "Read-only optical sandbox fitness suite boundary forbids edits (0 edits permitted)"
        )
    if audit.model_slot_router_method_count != MODEL_SLOT_ROUTER_FROZEN_METHOD_COUNT:
        raise BehavioralDoubleFidelityViolationError(
            f"CatalogModelSlotRouterPort must remain frozen at {MODEL_SLOT_ROUTER_FROZEN_METHOD_COUNT} methods"
        )
    if audit.residency_inspection_double_module != RESIDENCY_INSPECTION_DOUBLE_MODULE_CANONICAL:
        raise BehavioralDoubleFidelityViolationError(
            "CatalogModelResidencyInspectionPort fake must live in tests/fakes/supply_guild_cassette_fakes.py"
        )
    if audit.residency_inspection_double_class != RESIDENCY_INSPECTION_DOUBLE_CLASS_CANONICAL:
        raise BehavioralDoubleFidelityViolationError(
            "CatalogModelResidencyInspectionPort fake must be InMemorySupplyModelResidencyFake"
        )
    missing_syms = REQUIRED_PRESERVED_OPTICAL_FITNESS_SYMBOLS - frozenset(
        audit.preserved_optical_fitness_symbols
    )
    if len(missing_syms) != 0:
        raise BehavioralDoubleFidelityViolationError(
            f"Missing required preserved optical fitness fake symbols: {sorted(missing_syms)}"
        )
    if not audit.discovery_fitness_streaming_guard_intact:
        raise BehavioralDoubleFidelityViolationError(
            "Discovery fitness streaming chunk guard must remain intact"
        )
    if audit.discovery_fitness_migrated_call_count < DISCOVERY_FITNESS_MIGRATED_CALL_COUNT_MIN:
        raise BehavioralDoubleFidelityViolationError(
            f"Expected >= {DISCOVERY_FITNESS_MIGRATED_CALL_COUNT_MIN} migrated drop-zone fake calls in discovery fitness suite"
        )
    return True


def verify_behavioral_double_freeze_readiness(
    summary: SupplyFakeFreezeSummaryDto,
    entries: tuple[BehavioralDoubleRegistryEntryDto, ...],
) -> bool:
    """Certifies complete behavioral double freeze readiness before parallel build fan-out."""
    if not isinstance(summary, SupplyFakeFreezeSummaryDto):
        raise BehavioralDoubleFidelityViolationError(
            "summary must be a SupplyFakeFreezeSummaryDto"
        )
    if (
        not isinstance(entries, tuple)
        or len(entries) == 0
        or len(entries) > MAX_REGISTRY_TUPLE_ITEMS
    ):
        raise BehavioralDoubleFidelityViolationError(
            f"entries must be a non-empty tuple of 1..{MAX_REGISTRY_TUPLE_ITEMS} BehavioralDoubleRegistryEntryDto items"
        )
    seen_classes: set[str] = set()
    new_modules_present: set[str] = set()
    for idx, entry in enumerate(entries):
        if not isinstance(entry, BehavioralDoubleRegistryEntryDto):
            raise BehavioralDoubleFidelityViolationError(
                f"entries[{idx}] must be a BehavioralDoubleRegistryEntryDto"
            )
        if entry.double_class_name in seen_classes:
            raise BehavioralDoubleFidelityViolationError(
                f"Duplicate behavioral double class in registry: {entry.double_class_name}"
            )
        seen_classes.add(entry.double_class_name)
        if entry.disposition is BehavioralDoubleDispositionKind.NEW_MODULE:
            new_modules_present.add(entry.module_path)
    missing_new = CANONICAL_NEW_SUPPLY_FAKE_MODULE_PATHS - new_modules_present
    if len(missing_new) != 0:
        raise BehavioralDoubleFidelityViolationError(
            f"Missing required new Supply fake module entries: {sorted(missing_new)}"
        )
    unexpected_new = new_modules_present - CANONICAL_NEW_SUPPLY_FAKE_MODULE_PATHS
    if len(unexpected_new) != 0:
        raise BehavioralDoubleFidelityViolationError(
            f"Unexpected unapproved new Supply fake module entries: {sorted(unexpected_new)}"
        )
    if summary.new_fake_modules_count != NEW_SUPPLY_FAKE_MODULES_COUNT:
        raise BehavioralDoubleFidelityViolationError(
            f"new_fake_modules_count must equal {NEW_SUPPLY_FAKE_MODULES_COUNT}"
        )
    if summary.upgraded_existing_fake_files_count != UPGRADED_EXISTING_SUPPLY_FAKE_FILES_COUNT:
        raise BehavioralDoubleFidelityViolationError(
            f"upgraded_existing_fake_files_count must equal {UPGRADED_EXISTING_SUPPLY_FAKE_FILES_COUNT}"
        )
    if summary.swappable_ports_total_count != SWAPPABLE_ADAPTER_PORTS_CANONICAL_COUNT:
        raise BehavioralDoubleFidelityViolationError(
            f"swappable_ports_total_count must equal {SWAPPABLE_ADAPTER_PORTS_CANONICAL_COUNT}"
        )
    if (
        summary.covered_supply_driven_ports_count < SUPPLY_SHARED_DRIVEN_PROTOCOLS_MIN_COUNT
        or summary.uncovered_supply_driven_ports_count != 0
    ):
        raise BehavioralDoubleFidelityViolationError(
            f"Freeze requires >= {SUPPLY_SHARED_DRIVEN_PROTOCOLS_MIN_COUNT} covered Supply Driven Ports and exact 0 uncovered Supply Driven Ports"
        )
    if summary.private_adapter_imports_remaining != 0 or summary.dead_pg_pool_imports_remaining != 0:
        raise BehavioralDoubleFidelityViolationError(
            "Freeze requires 0 private adapter imports and 0 dead pg_pool imports in tests/fakes/"
        )
    if summary.pg_repo_pod_ram_caches_remaining != 0:
        raise BehavioralDoubleFidelityViolationError(
            "Freeze requires 0 remaining PG16 repository pod-RAM caches"
        )
    if summary.live_substrate_parity_target_count != LIVE_SUBSTRATE_PARITY_STORAGE_ADAPTERS_TARGET:
        raise BehavioralDoubleFidelityViolationError(
            f"live_substrate_parity_target_count must equal {LIVE_SUBSTRATE_PARITY_STORAGE_ADAPTERS_TARGET}"
        )
    if summary.demand_control_room_fake_edits != 0 or summary.optical_sandbox_fitness_edits != 0:
        raise BehavioralDoubleFidelityViolationError(
            "Freeze requires 0 edits to read-only Demand control-room fake and optical sandbox fitness suite"
        )
    return True


__all__: tuple[str, ...] = (
    "ALL_CACHE_POLICY_KINDS",
    "ALL_CALLABLE_SHAPE_KINDS",
    "ALL_DISPOSITION_KINDS",
    "ALL_ISOLATION_OUTCOMES",
    "ALL_LIVE_PARITY_TIERS",
    "ALL_PARITY_DRIFT_KINDS",
    "ALL_READONLY_GUARD_KINDS",
    "ALL_SQL_FIDELITY_KINDS",
    "BehavioralDoubleCacheEraseProofDto",
    "BehavioralDoubleCacheEraseViolationError",
    "BehavioralDoubleCachePolicyKind",
    "BehavioralDoubleDispositionKind",
    "BehavioralDoubleFidelityViolationError",
    "BehavioralDoubleParityViolationError",
    "BehavioralDoubleReadOnlyGuardKind",
    "BehavioralDoubleRegistryEntryDto",
    "BehavioralDoubleSqlFidelityKind",
    "CANONICAL_NEW_SUPPLY_FAKE_MODULE_PATHS",
    "CANONICAL_SWAPPABLE_ADAPTER_PORT_SLOTS",
    "CANONICAL_SWAPPABLE_PORT_SLOT_BY_NAME",
    "DEMAND_CONTROL_ROOM_FAKE_FROZEN_PATH",
    "DISCOVERY_FITNESS_MIGRATED_CALL_COUNT_MIN",
    "FORBIDDEN_PG_REPO_POD_RAM_CACHE_ATTRS",
    "LIVE_SUBSTRATE_PARITY_STORAGE_ADAPTERS_TARGET",
    "MAX_REGISTRY_TUPLE_ITEMS",
    "MAX_TOKEN_LEN",
    "MODEL_SLOT_ROUTER_FROZEN_METHOD_COUNT",
    "NEW_SUPPLY_FAKE_MODULES_COUNT",
    "OPTICAL_SANDBOX_FITNESS_FROZEN_PATH",
    "PG_BIGINT_MAX",
    "REQUIRED_PRESERVED_OPTICAL_FITNESS_SYMBOLS",
    "RESIDENCY_INSPECTION_DOUBLE_CLASS_CANONICAL",
    "RESIDENCY_INSPECTION_DOUBLE_MODULE_CANONICAL",
    "SHA256_HEX_LEN",
    "SUPPLY_SHARED_DRIVEN_PROTOCOLS_MIN_COUNT",
    "SWAPPABLE_ADAPTER_PORTS_CANONICAL_COUNT",
    "SWAPPABLE_ADAPTER_PORTS_LEGACY_COUNT",
    "SupplyFakeContractError",
    "SupplyFakeFreezeSummaryDto",
    "SupplyFakeLiveParityTier",
    "SupplyFakeReadOnlyBoundaryAuditDto",
    "TenantIsolationCrucibleError",
    "TenantIsolationCrucibleObservationDto",
    "TenantIsolationCrucibleVerdictDto",
    "TenantIsolationProbeOutcome",
    "ThreeWayCallableShapeKind",
    "ThreeWayMethodSignatureSpecDto",
    "ThreeWayParityAuditReceiptDto",
    "ThreeWayParityDriftKind",
    "UPGRADED_EXISTING_SUPPLY_FAKE_FILES_COUNT",
    "evaluate_tenant_isolation_crucible",
    "evaluate_three_way_method_parity",
    "verify_behavioral_double_cache_erase_equivalence",
    "verify_behavioral_double_freeze_readiness",
    "verify_readonly_fitness_and_demand_boundary",
    "verify_swappable_port_registry_lockstep",
)

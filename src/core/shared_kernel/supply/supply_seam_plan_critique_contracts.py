"""Ring-0 Supply Seam Plan Critique, Barrel Reachability & Migrator Airlock Contracts.

Single-owner SW-0 Layer-0 leaf module (Module #20) freezing pure deterministic
contracts and evaluators for:
1. SW-0 shared-kernel barrel reachability closure (`hb03`, P-36 parity) across all
   20 Supply contract modules plus SW-6 composition-root wiring targets;
2. `migrator-runtime` (`hb06`) zero-import airlock on `src/adapters/driven/db/__init__.py`,
   read-only `src/adapters/driven/db/migrate.py`, and exact stage-envelope closure;
3. 8-layer / 9-subscope `hb01` poset validation across all 27 net-new `src/` modules,
   6 preserved `catalog_stewardship -> systems` shims, and 5 non-Supply watchpoints;
4. Disjoint `SW-0..SW-6` shard file-ownership closure (including SW-3 assignment of
   unowned `proposal_renderer` files, cross-wave non-handoff overlap detection, read-only
   path protection, 6 net-new SW-0 fakes, swappable-port target count 28, and authorized
   3-file sequential SW-0 -> SW-6 handoff per ARB-S4-02).

Pure Python 3.12 stdlib only: 0 upward imports, 0 Any, 0 float, 0 math, 0 getattr/hasattr,
0 bare assert, 0 mutable dataclass fields, 0 I/O, 0 embedded test proof drivers.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
import re
from typing import Final

# ---------------------------------------------------------------------------
# 1. Canonical Arithmetic Bounds, Regexes & Closed Constants (0 float, 0 Any)
# ---------------------------------------------------------------------------

PG_BIGINT_MAX: Final[int] = 9_223_372_036_854_775_807
WIN32_MAX_PATH_CHARS: Final[int] = 240
CANONICAL_WORKSPACE_PREFIX_CHARS: Final[int] = 64
PRE_ARB_SWAPPABLE_PORT_TARGET: Final[int] = 28
CANONICAL_SW0_CONTRACT_MODULE_COUNT: Final[int] = 20
CANONICAL_NET_NEW_SRC_MODULE_COUNT: Final[int] = 27
CANONICAL_SW0_NEW_FAKE_MODULE_COUNT: Final[int] = 6
CANONICAL_CONTEXT_SUBSCOPE_COUNT: Final[int] = 9
CANONICAL_SYSTEMS_SHIM_COUNT: Final[int] = 6
CANONICAL_NON_SUPPLY_WATCHPOINT_COUNT: Final[int] = 5

_CONTROL_OR_UNICODE_SEP_RE: Final[re.Pattern[str]] = re.compile(
    r"[\x00-\x1f\x7f\u00a0\u2028\u2029]"
)
_SNAKE_MODULE_RE: Final[re.Pattern[str]] = re.compile(
    r"\A[a-z][a-z0-9_]{2,95}\Z",
    re.ASCII,
)
_REL_POSIX_PATH_RE: Final[re.Pattern[str]] = re.compile(
    r"\A(?:\.adlc/)?[a-zA-Z0-9][a-zA-Z0-9_./-]{0,175}\Z",
    re.ASCII,
)
_DOTTED_IMPORT_RE: Final[re.Pattern[str]] = re.compile(
    r"\A[a-zA-Z_][a-zA-Z0-9_]*(?:\.[a-zA-Z_][a-zA-Z0-9_]*)*\Z",
    re.ASCII,
)
_TURN_ORIGIN_RE: Final[re.Pattern[str]] = re.compile(
    r"\AS[1-6]\Z",
    re.ASCII,
)

CANONICAL_SW0_SUPPLY_CONTRACT_MODULES: Final[tuple[str, ...]] = (
    "supply_advisory_contracts",
    "supply_assembly_kernel_contracts",
    "supply_behavioral_double_contracts",
    "supply_connector_and_repo_hygiene_contracts",
    "supply_cover_noise_contracts",
    "supply_distillation_contracts",
    "supply_genome_contracts",
    "supply_guild_contracts",
    "supply_join_contracts",
    "supply_lexicon_contracts",
    "supply_linker_diagnostic_contracts",
    "supply_migration_commutativity_contracts",
    "supply_overlay_and_studio_contracts",
    "supply_port_detox_contracts",
    "supply_seam_plan_critique_contracts",
    "supply_sql_closure_contracts",
    "supply_swappable_port_and_naming_contracts",
    "supply_triage_contracts",
    "supply_variability_contracts",
    "supply_vertical_pack_contracts",
)
CANONICAL_SW0_SUPPLY_CONTRACT_MODULE_SET: Final[frozenset[str]] = frozenset(
    CANONICAL_SW0_SUPPLY_CONTRACT_MODULES
)

CANONICAL_SW6_CONTAINER_WIRING_NEW_MODULES: Final[tuple[str, ...]] = (
    "src/adapters/driven/cartridge_store/azure_foundry_embedding_adapter.py",
    "src/adapters/driven/catalog_guild/foundry_guild_specialists_adapter.py",
    "src/core/use_cases/catalog_stewardship/cartridge_assembly_use_case.py",
)

CANONICAL_MIGRATOR_RUNTIME_ENTRY_GLOBS: Final[tuple[str, ...]] = (
    "src/__init__.py",
    "src/adapters/__init__.py",
    "src/adapters/driven/__init__.py",
    "src/adapters/driven/db/__init__.py",
    "src/adapters/driven/db/migrate.py",
)
CANONICAL_MIGRATOR_ALLOWED_PREFIXES: Final[tuple[str, ...]] = (
    "src.adapters.driven.db",
)

CANONICAL_NINE_CONTEXT_SUBSCOPES: Final[frozenset[str]] = frozenset(
    {
        "catalog_stewardship",
        "commercial_pricing",
        "commercial_terms_risk",
        "intake_triage",
        "platform_operations",
        "proposal_closure",
        "requirements_compliance",
        "sourcing_costing",
        "technical_engineering",
    }
)

CANONICAL_SIX_SYSTEMS_SHIMS: Final[tuple[str, ...]] = (
    "src/core/contexts/catalog_stewardship/epoch_release/bitemporal_epoch_switchgear.py",
    "src/core/contexts/catalog_stewardship/ontology_and_morphology/cross_pdf_grafting.py",
    "src/core/contexts/catalog_stewardship/ontology_and_morphology/legacy_obsolescence_mapper.py",
    "src/core/contexts/catalog_stewardship/safety_engineering/cad_fabrication_formulas.py",
    "src/core/contexts/catalog_stewardship/safety_engineering/open_world_escape_drg.py",
    "src/core/contexts/catalog_stewardship/studio_curation/preference_tiebreaker.py",
)

# bundle_archive_adapter.py is the canonical representative path for the 3-file
# cartridge_store group (alongside catalog_cartridge_adapter.py & pg_partition_retrieval_adapter.py).
CANONICAL_NON_SUPPLY_IMPORTER_WATCHPOINTS: Final[tuple[str, ...]] = (
    "src/adapters/driven/blob_vault/azure_blob_vault_adapter.py",
    "src/adapters/driven/cartridge_store/bundle_archive_adapter.py",
    "src/adapters/driven/document_intake/multimodal_extractor.py",
    "src/adapters/driven/ground_truth_parser/reference_offer_docx_parser.py",
    "src/core/ports/driven/quotation_driven_ports.py",
)

CANONICAL_PROPOSAL_RENDERER_SW3_CLOSURE_FILES: Final[tuple[str, ...]] = (
    "src/adapters/driven/proposal_renderer/canonical_template_pack_builder.py",
    "src/adapters/driven/proposal_renderer/stationery_preview_adapter.py",
)

CANONICAL_SW0_NEW_FAKE_MODULES: Final[tuple[str, ...]] = (
    "tests/fakes/external_discovery_fake.py",
    "tests/fakes/normative_pack_fake.py",
    "tests/fakes/supply_advisory_fake.py",
    "tests/fakes/supply_embedding_and_archive_fakes.py",
    "tests/fakes/supply_guild_cassette_fakes.py",
    "tests/fakes/supply_triage_and_wakeup_fakes.py",
)

CANONICAL_FORBIDDEN_RO_PATHS: Final[frozenset[str]] = frozenset(
    {
        "src/adapters/driven/blob_vault/azure_blob_vault_adapter.py",
        "src/adapters/driven/db/migrate.py",
        "tests/fakes/demand_control_room_fake.py",
        "tests/fitness/test_ca05_seccomp_pdfium_ocr_and_bbox_gates.py",
    }
)

CANONICAL_SEQUENTIAL_MANIFEST_HANDOFF_PATHS: Final[frozenset[str]] = frozenset(
    {
        ".adlc/manifest.json",
        "architecture_manifest.json",
    }
)

CANONICAL_SEQUENTIAL_WAVE1_TO_WAVE3_HANDOFF_PATHS: Final[frozenset[str]] = frozenset(
    {
        ".adlc/manifest.json",
        "architecture_manifest.json",
        "tests/fitness/test_phase3b_pg16_azurite_and_adapter_parity.py",
    }
)

CANONICAL_NET_NEW_SRC_27_MODULES: Final[tuple[str, ...]] = tuple(
    sorted(
        tuple(
            f"src/core/shared_kernel/supply/{mod}.py"
            for mod in CANONICAL_SW0_SUPPLY_CONTRACT_MODULES
        )
        + (
            "src/adapters/driven/cartridge_store/azure_foundry_embedding_adapter.py",
            "src/adapters/driven/catalog_guild/foundry_guild_specialists_adapter.py",
            "src/adapters/driving/web_api/supply_wire_contracts.py",
            "src/core/contexts/catalog_stewardship/ingestion/brand_watermark_policy.py",
            "src/core/contexts/catalog_stewardship/ingestion/orthogonal_bbox_projector.py",
            "src/core/contexts/catalog_stewardship/ontology_and_morphology/weighted_lexicon_builder.py",
            "src/core/use_cases/catalog_stewardship/cartridge_assembly_use_case.py",
        )
    )
)

# ---------------------------------------------------------------------------
# 2. Closed StrEnums & Allowlist Frozensets (SP-35 Exact-Enum Guarded)
# ---------------------------------------------------------------------------


class SeamCritiqueErrorCode(StrEnum):
    INVALID_IDENTIFIER = "INVALID_IDENTIFIER"
    INVALID_INTEGER_BOUND = "INVALID_INTEGER_BOUND"
    CONTROL_CHAR_FORBIDDEN = "CONTROL_CHAR_FORBIDDEN"
    BARREL_MISSING_MODULE = "BARREL_MISSING_MODULE"
    BARREL_UNSORTED_OR_DUPLICATE_EXPORT = "BARREL_UNSORTED_OR_DUPLICATE_EXPORT"
    ENTRYPOINT_UNREACHABLE_MODULE = "ENTRYPOINT_UNREACHABLE_MODULE"
    MIGRATOR_INIT_NONZERO_IMPORTS = "MIGRATOR_INIT_NONZERO_IMPORTS"
    MIGRATOR_OUT_OF_STAGE_IMPORT = "MIGRATOR_OUT_OF_STAGE_IMPORT"
    POSET_LAYER_UNCLASSIFIED = "POSET_LAYER_UNCLASSIFIED"
    POSET_CYCLE_DETECTED = "POSET_CYCLE_DETECTED"
    POSET_LATERAL_SUBSCOPE_IMPORT = "POSET_LATERAL_SUBSCOPE_IMPORT"
    POSET_MISSING_COMPAT_REEXPORT = "POSET_MISSING_COMPAT_REEXPORT"
    SHARD_WAVE2_OVERLAP = "SHARD_WAVE2_OVERLAP"
    SHARD_UNOWNED_TARGET_FILE = "SHARD_UNOWNED_TARGET_FILE"
    SHARD_FORBIDDEN_PATH_WRITE = "SHARD_FORBIDDEN_PATH_WRITE"
    MANIFEST_HANDOFF_WAVE_VIOLATION = "MANIFEST_HANDOFF_WAVE_VIOLATION"


ALL_SEAM_CRITIQUE_ERROR_CODES: Final[frozenset[SeamCritiqueErrorCode]] = frozenset(
    SeamCritiqueErrorCode
)


class SupplyBarrelTargetKind(StrEnum):
    # The supply contract modules live in the kernel's `supply` subpackage; its `__init__` is
    # their barrel.
    SHARED_KERNEL_INIT = "src/core/shared_kernel/supply/__init__.py"
    DRIVEN_PORTS_INIT = "src/core/ports/driven/__init__.py"
    DRIVING_PORTS_INIT = "src/core/ports/driving/__init__.py"
    COMPOSITION_ROOT_CONTAINER = "src/bootstrap/container.py"


ALL_SUPPLY_BARREL_TARGET_KINDS: Final[frozenset[SupplyBarrelTargetKind]] = frozenset(
    SupplyBarrelTargetKind
)


class SupplyBuildShardId(StrEnum):
    SW_0 = "SW-0"
    SW_1 = "SW-1"
    SW_2 = "SW-2"
    SW_3 = "SW-3"
    SW_4 = "SW-4"
    SW_5 = "SW-5"
    SW_6 = "SW-6"


ALL_SUPPLY_BUILD_SHARD_IDS: Final[frozenset[SupplyBuildShardId]] = frozenset(
    SupplyBuildShardId
)
WAVE_2_SHARD_IDS: Final[frozenset[SupplyBuildShardId]] = frozenset(
    {
        SupplyBuildShardId.SW_1,
        SupplyBuildShardId.SW_2,
        SupplyBuildShardId.SW_3,
        SupplyBuildShardId.SW_4,
        SupplyBuildShardId.SW_5,
    }
)


class SupplyBuildWaveKind(StrEnum):
    WAVE_1_BARRIER = "WAVE_1_BARRIER"
    WAVE_2A_PARALLEL = "WAVE_2A_PARALLEL"
    WAVE_2B_POST_M0 = "WAVE_2B_POST_M0"
    WAVE_3_INTEGRATION_SEAL = "WAVE_3_INTEGRATION_SEAL"


ALL_SUPPLY_BUILD_WAVE_KINDS: Final[frozenset[SupplyBuildWaveKind]] = frozenset(
    SupplyBuildWaveKind
)


class PosetLayerId(StrEnum):
    SHARED_KERNEL = "shared_kernel"
    SYSTEMS = "systems"
    CONTEXTS = "contexts"
    PORTS = "ports"
    USE_CASES = "use_cases"
    INBOUND_ADAPTERS = "inbound_adapters"
    OUTBOUND_ADAPTERS = "outbound_adapters"
    COMPOSITION_ROOT = "composition_root"


ALL_POSET_LAYER_IDS: Final[frozenset[PosetLayerId]] = frozenset(PosetLayerId)

LAYER_PREFIX_MAP: Final[tuple[tuple[str, PosetLayerId], ...]] = (
    ("src/core/shared_kernel/", PosetLayerId.SHARED_KERNEL),
    ("src/core/systems/", PosetLayerId.SYSTEMS),
    ("src/core/contexts/", PosetLayerId.CONTEXTS),
    ("src/core/ports/", PosetLayerId.PORTS),
    ("src/core/use_cases/", PosetLayerId.USE_CASES),
    ("src/adapters/driving/", PosetLayerId.INBOUND_ADAPTERS),
    ("src/adapters/driven/", PosetLayerId.OUTBOUND_ADAPTERS),
    ("src/bootstrap/", PosetLayerId.COMPOSITION_ROOT),
)


class MigratorAirlockVerdictKind(StrEnum):
    PASS_ZERO_IMPORT_AIRLOCK = "PASS_ZERO_IMPORT_AIRLOCK"
    FAIL_DB_INIT_IMPORT_LEAK = "FAIL_DB_INIT_IMPORT_LEAK"
    FAIL_MIGRATE_OUT_OF_STAGE_IMPORT = "FAIL_MIGRATE_OUT_OF_STAGE_IMPORT"
    FAIL_STAGE_PREFIX_ESCAPE = "FAIL_STAGE_PREFIX_ESCAPE"


ALL_MIGRATOR_AIRLOCK_VERDICTS: Final[frozenset[MigratorAirlockVerdictKind]] = frozenset(
    MigratorAirlockVerdictKind
)


class SeamCritiqueGateStatus(StrEnum):
    PASS = "PASS"
    FAIL = "FAIL"


ALL_SEAM_CRITIQUE_GATE_STATUSES: Final[frozenset[SeamCritiqueGateStatus]] = frozenset(
    SeamCritiqueGateStatus
)

# ---------------------------------------------------------------------------
# 3. Reachable Typed Domain Exceptions (SP-20)
# ---------------------------------------------------------------------------


class SeamCritiqueContractError(ValueError):
    """Base typed exception for Ring-0 seam plan critique contract violations."""

    def __init__(self, code: SeamCritiqueErrorCode, detail: str) -> None:
        if not isinstance(code, SeamCritiqueErrorCode) or code not in ALL_SEAM_CRITIQUE_ERROR_CODES:
            raise ValueError("SeamCritiqueContractError requires a valid SeamCritiqueErrorCode")
        if not isinstance(detail, str) or not detail.strip() or _CONTROL_OR_UNICODE_SEP_RE.search(detail):
            raise ValueError("SeamCritiqueContractError detail must be a clean non-empty string")
        self.code: SeamCritiqueErrorCode = code
        self.detail: str = detail
        super().__init__(f"{code.value}: {detail}")


class SupplyBarrelReachabilityError(SeamCritiqueContractError):
    """Raised when SW-0 shared-kernel or port barrels fail hb03 reachability closure."""


class MigratorAirlockViolationError(SeamCritiqueContractError):
    """Raised when migrator-runtime violates the 0-import db/__init__.py airlock."""


class ShardOwnershipConflictError(SeamCritiqueContractError):
    """Raised when SW-0..SW-6 shard ownership exhibits overlap, orphan, or RO violations."""


# ---------------------------------------------------------------------------
# 4. Strict Pure-Stdlib Primitive Validators (SP-24/25/31/32/35/36/39/42)
# ---------------------------------------------------------------------------


def _require_strict_bool(value: object, field_name: str) -> bool:
    if type(value) is not bool:
        raise SeamCritiqueContractError(
            SeamCritiqueErrorCode.INVALID_IDENTIFIER,
            f"{field_name} must be a strict bool",
        )
    return value


def _require_strict_int(
    value: object,
    field_name: str,
    *,
    min_value: int = 0,
    max_value: int = PG_BIGINT_MAX,
) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise SeamCritiqueContractError(
            SeamCritiqueErrorCode.INVALID_INTEGER_BOUND,
            f"{field_name} must be a strict non-bool int",
        )
    if value < min_value or value > max_value:
        raise SeamCritiqueContractError(
            SeamCritiqueErrorCode.INVALID_INTEGER_BOUND,
            f"{field_name} out of bounds [{min_value}, {max_value}]: {value}",
        )
    return value


def _require_clean_str(
    value: object,
    field_name: str,
    *,
    pattern: re.Pattern[str] | None = None,
    allow_empty: bool = False,
    max_len: int = 239,
) -> str:
    if not isinstance(value, str):
        raise SeamCritiqueContractError(
            SeamCritiqueErrorCode.INVALID_IDENTIFIER,
            f"{field_name} must be a str",
        )
    if _CONTROL_OR_UNICODE_SEP_RE.search(value):
        raise SeamCritiqueContractError(
            SeamCritiqueErrorCode.CONTROL_CHAR_FORBIDDEN,
            f"{field_name} contains forbidden control or Unicode separator character",
        )
    if not allow_empty and not value:
        raise SeamCritiqueContractError(
            SeamCritiqueErrorCode.INVALID_IDENTIFIER,
            f"{field_name} must be non-empty",
        )
    if value != value.strip():
        raise SeamCritiqueContractError(
            SeamCritiqueErrorCode.INVALID_IDENTIFIER,
            f"{field_name} must not have leading or trailing whitespace",
        )
    if len(value) > max_len:
        raise SeamCritiqueContractError(
            SeamCritiqueErrorCode.INVALID_IDENTIFIER,
            f"{field_name} exceeds max length {max_len}",
        )
    if pattern is not None and value and not pattern.fullmatch(value):
        raise SeamCritiqueContractError(
            SeamCritiqueErrorCode.INVALID_IDENTIFIER,
            f"{field_name} failed canonical pattern validation: {value}",
        )
    return value


def _require_clean_rel_path(value: object, field_name: str) -> str:
    path_str = _require_clean_str(value, field_name, pattern=_REL_POSIX_PATH_RE, max_len=176)
    segments = path_str.split("/")
    if (
        ".." in segments
        or "." in segments
        or "//" in path_str
        or "\\" in path_str
        or path_str.startswith("/")
        or path_str.endswith("/")
    ):
        raise SeamCritiqueContractError(
            SeamCritiqueErrorCode.INVALID_IDENTIFIER,
            f"{field_name} must be a normalized relative POSIX path without traversal: {path_str}",
        )
    return path_str


def _require_clean_str_tuple(
    values: object,
    field_name: str,
    *,
    pattern: re.Pattern[str] | None = None,
    rel_path_mode: bool = False,
    require_sorted_unique: bool = False,
) -> tuple[str, ...]:
    if not isinstance(values, tuple):
        raise SeamCritiqueContractError(
            SeamCritiqueErrorCode.INVALID_IDENTIFIER,
            f"{field_name} must be an immutable tuple[str, ...]",
        )
    validated: list[str] = []
    seen: set[str] = set()
    for idx, item in enumerate(values):
        elem = (
            _require_clean_rel_path(item, f"{field_name}[{idx}]")
            if rel_path_mode
            else _require_clean_str(item, f"{field_name}[{idx}]", pattern=pattern)
        )
        if require_sorted_unique and elem in seen:
            raise SeamCritiqueContractError(
                SeamCritiqueErrorCode.BARREL_UNSORTED_OR_DUPLICATE_EXPORT,
                f"{field_name} contains duplicate entry: {elem}",
            )
        seen.add(elem)
        validated.append(elem)
    if require_sorted_unique and validated != sorted(validated):
        raise SeamCritiqueContractError(
            SeamCritiqueErrorCode.BARREL_UNSORTED_OR_DUPLICATE_EXPORT,
            f"{field_name} must be strictly sorted in ascending ASCII order",
        )
    return tuple(validated)


def _require_enum_member(
    value: object,
    enum_cls: type[StrEnum],
    allowed: frozenset[StrEnum],
    field_name: str,
) -> StrEnum:
    if not isinstance(value, enum_cls) or value not in allowed:
        raise SeamCritiqueContractError(
            SeamCritiqueErrorCode.INVALID_IDENTIFIER,
            f"{field_name} must be a canonical {enum_cls.__name__} member",
        )
    return value


def _classify_poset_layer_for_path(rel_posix_path: str) -> PosetLayerId:
    for prefix, layer_id in LAYER_PREFIX_MAP:
        if rel_posix_path.startswith(prefix):
            return layer_id
    raise SeamCritiqueContractError(
        SeamCritiqueErrorCode.POSET_LAYER_UNCLASSIFIED,
        f"Path does not match any canonical 8-layer manifest prefix: {rel_posix_path}",
    )


# ---------------------------------------------------------------------------
# 5. Frozen Ring-0 Value Records (8 Pure DTOs — 0 Mutable Fields, 0 assert)
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class SupplyBarrelModuleEntry:
    module_name: str
    rel_posix_path: str
    turn_origin: str
    barrel_target: SupplyBarrelTargetKind
    exported_in_all: bool
    imported_in_barrel: bool
    has_direct_runtime_importer: bool

    def __post_init__(self) -> None:
        mod = _require_clean_str(self.module_name, "module_name", pattern=_SNAKE_MODULE_RE)
        rel = _require_clean_rel_path(self.rel_posix_path, "rel_posix_path")
        _require_clean_str(self.turn_origin, "turn_origin", pattern=_TURN_ORIGIN_RE)
        target = _require_enum_member(
            self.barrel_target,
            SupplyBarrelTargetKind,
            ALL_SUPPLY_BARREL_TARGET_KINDS,
            "barrel_target",
        )
        _require_strict_bool(self.exported_in_all, "exported_in_all")
        _require_strict_bool(self.imported_in_barrel, "imported_in_barrel")
        _require_strict_bool(self.has_direct_runtime_importer, "has_direct_runtime_importer")
        if target is SupplyBarrelTargetKind.SHARED_KERNEL_INIT:
            expected_path = f"src/core/shared_kernel/supply/{mod}.py"
            if rel != expected_path:
                raise SeamCritiqueContractError(
                    SeamCritiqueErrorCode.INVALID_IDENTIFIER,
                    f"rel_posix_path mismatch for shared_kernel barrel entry: expected {expected_path}",
                )
        elif target is SupplyBarrelTargetKind.DRIVEN_PORTS_INIT:
            expected_path = f"src/core/ports/driven/{mod}.py"
            if rel != expected_path:
                raise SeamCritiqueContractError(
                    SeamCritiqueErrorCode.INVALID_IDENTIFIER,
                    f"rel_posix_path mismatch for driven ports barrel entry: expected {expected_path}",
                )
        elif target is SupplyBarrelTargetKind.DRIVING_PORTS_INIT:
            expected_path = f"src/core/ports/driving/{mod}.py"
            if rel != expected_path:
                raise SeamCritiqueContractError(
                    SeamCritiqueErrorCode.INVALID_IDENTIFIER,
                    f"rel_posix_path mismatch for driving ports barrel entry: expected {expected_path}",
                )
        elif target is SupplyBarrelTargetKind.COMPOSITION_ROOT_CONTAINER:
            if not rel.startswith("src/") or not rel.endswith(f"/{mod}.py"):
                raise SeamCritiqueContractError(
                    SeamCritiqueErrorCode.INVALID_IDENTIFIER,
                    f"rel_posix_path mismatch for container wiring entry: must be src/.../{mod}.py",
                )


@dataclass(frozen=True, slots=True)
class SupplyBarrelReachabilityReport:
    barrel_path: str
    required_contract_module_count: int
    verified_exported_count: int
    offline_only_barrel_rescued_modules: tuple[str, ...]
    missing_from_barrel: tuple[str, ...]
    unsorted_or_duplicate_exports: tuple[str, ...]
    sw6_entrypoint_wiring_targets: tuple[str, ...]
    sw0_hb03_gate_enabled: bool
    verdict: SeamCritiqueGateStatus

    def __post_init__(self) -> None:
        barrel = _require_clean_rel_path(self.barrel_path, "barrel_path")
        if barrel != SupplyBarrelTargetKind.SHARED_KERNEL_INIT.value:
            raise SupplyBarrelReachabilityError(
                SeamCritiqueErrorCode.INVALID_IDENTIFIER,
                f"barrel_path must be {SupplyBarrelTargetKind.SHARED_KERNEL_INIT.value}",
            )
        req_count = _require_strict_int(
            self.required_contract_module_count,
            "required_contract_module_count",
            min_value=1,
            max_value=256,
        )
        exp_count = _require_strict_int(
            self.verified_exported_count,
            "verified_exported_count",
            min_value=0,
            max_value=req_count,
        )
        rescued = _require_clean_str_tuple(
            self.offline_only_barrel_rescued_modules,
            "offline_only_barrel_rescued_modules",
            pattern=_SNAKE_MODULE_RE,
            require_sorted_unique=True,
        )
        missing = _require_clean_str_tuple(
            self.missing_from_barrel,
            "missing_from_barrel",
            pattern=_SNAKE_MODULE_RE,
            require_sorted_unique=True,
        )
        unsorted = _require_clean_str_tuple(
            self.unsorted_or_duplicate_exports,
            "unsorted_or_duplicate_exports",
            pattern=_SNAKE_MODULE_RE,
            require_sorted_unique=True,
        )
        sw6_targets = _require_clean_str_tuple(
            self.sw6_entrypoint_wiring_targets,
            "sw6_entrypoint_wiring_targets",
            rel_path_mode=True,
            require_sorted_unique=True,
        )
        hb03_on = _require_strict_bool(self.sw0_hb03_gate_enabled, "sw0_hb03_gate_enabled")
        verdict = _require_enum_member(
            self.verdict,
            SeamCritiqueGateStatus,
            ALL_SEAM_CRITIQUE_GATE_STATUSES,
            "verdict",
        )
        if exp_count + len(missing) != req_count:
            raise SupplyBarrelReachabilityError(
                SeamCritiqueErrorCode.BARREL_MISSING_MODULE,
                "verified_exported_count + len(missing_from_barrel) must equal required_contract_module_count",
            )
        if len(rescued) > exp_count:
            raise SupplyBarrelReachabilityError(
                SeamCritiqueErrorCode.INVALID_INTEGER_BOUND,
                "len(offline_only_barrel_rescued_modules) must not exceed verified_exported_count",
            )
        if not set(rescued).isdisjoint(missing):
            raise SupplyBarrelReachabilityError(
                SeamCritiqueErrorCode.BARREL_MISSING_MODULE,
                "offline_only_barrel_rescued_modules must be disjoint from missing_from_barrel",
            )
        expected_pass = (
            len(missing) == 0
            and len(unsorted) == 0
            and hb03_on
            and sw6_targets == CANONICAL_SW6_CONTAINER_WIRING_NEW_MODULES
        )
        if expected_pass and verdict is not SeamCritiqueGateStatus.PASS:
            raise SupplyBarrelReachabilityError(
                SeamCritiqueErrorCode.INVALID_IDENTIFIER,
                "All barrel closure conditions hold; verdict must be PASS",
            )
        if not expected_pass and verdict is not SeamCritiqueGateStatus.FAIL:
            raise SupplyBarrelReachabilityError(
                SeamCritiqueErrorCode.BARREL_MISSING_MODULE,
                "Incomplete barrel closure or disabled hb03 gate requires verdict FAIL",
            )


@dataclass(frozen=True, slots=True)
class MigratorAirlockStageSnapshot:
    stage_name: str
    allowed_internal_prefixes: tuple[str, ...]
    copied_entry_globs: tuple[str, ...]
    db_init_import_count: int
    migrate_py_src_imports: tuple[str, ...]
    pg_pool_out_of_stage_imports: tuple[str, ...]
    standalone_cli_stdlib_only: bool

    def __post_init__(self) -> None:
        stage = _require_clean_str(self.stage_name, "stage_name", max_len=64)
        if stage != "migrator-runtime":
            raise MigratorAirlockViolationError(
                SeamCritiqueErrorCode.INVALID_IDENTIFIER,
                f"stage_name must be 'migrator-runtime', got {stage}",
            )
        prefixes = _require_clean_str_tuple(
            self.allowed_internal_prefixes,
            "allowed_internal_prefixes",
            pattern=_DOTTED_IMPORT_RE,
            require_sorted_unique=True,
        )
        if not prefixes:
            raise MigratorAirlockViolationError(
                SeamCritiqueErrorCode.INVALID_IDENTIFIER,
                "allowed_internal_prefixes must be non-empty",
            )
        globs = _require_clean_str_tuple(
            self.copied_entry_globs,
            "copied_entry_globs",
            rel_path_mode=True,
            require_sorted_unique=True,
        )
        if not globs:
            raise MigratorAirlockViolationError(
                SeamCritiqueErrorCode.INVALID_IDENTIFIER,
                "copied_entry_globs must be non-empty",
            )
        _require_strict_int(self.db_init_import_count, "db_init_import_count", min_value=0, max_value=10_000)
        _require_clean_str_tuple(
            self.migrate_py_src_imports,
            "migrate_py_src_imports",
            pattern=_DOTTED_IMPORT_RE,
            require_sorted_unique=True,
        )
        _require_clean_str_tuple(
            self.pg_pool_out_of_stage_imports,
            "pg_pool_out_of_stage_imports",
            pattern=_DOTTED_IMPORT_RE,
            require_sorted_unique=True,
        )
        _require_strict_bool(self.standalone_cli_stdlib_only, "standalone_cli_stdlib_only")


@dataclass(frozen=True, slots=True)
class MigratorAirlockAuditReceipt:
    stage_name: str
    db_init_path: str
    db_init_import_count: int
    migrate_py_readonly_preserved: bool
    stage_envelope_valid: bool
    out_of_stage_imports_detected: tuple[str, ...]
    verdict: MigratorAirlockVerdictKind
    gate_status: SeamCritiqueGateStatus

    def __post_init__(self) -> None:
        stage = _require_clean_str(self.stage_name, "stage_name", max_len=64)
        if stage != "migrator-runtime":
            raise MigratorAirlockViolationError(
                SeamCritiqueErrorCode.INVALID_IDENTIFIER,
                f"stage_name must be 'migrator-runtime', got {stage}",
            )
        db_init = _require_clean_rel_path(self.db_init_path, "db_init_path")
        if db_init != "src/adapters/driven/db/__init__.py":
            raise MigratorAirlockViolationError(
                SeamCritiqueErrorCode.INVALID_IDENTIFIER,
                "db_init_path must be 'src/adapters/driven/db/__init__.py'",
            )
        imp_count = _require_strict_int(
            self.db_init_import_count, "db_init_import_count", min_value=0, max_value=10_000
        )
        mig_ro = _require_strict_bool(
            self.migrate_py_readonly_preserved, "migrate_py_readonly_preserved"
        )
        env_ok = _require_strict_bool(self.stage_envelope_valid, "stage_envelope_valid")
        leaks = _require_clean_str_tuple(
            self.out_of_stage_imports_detected,
            "out_of_stage_imports_detected",
            pattern=_DOTTED_IMPORT_RE,
            require_sorted_unique=True,
        )
        verdict = _require_enum_member(
            self.verdict,
            MigratorAirlockVerdictKind,
            ALL_MIGRATOR_AIRLOCK_VERDICTS,
            "verdict",
        )
        status = _require_enum_member(
            self.gate_status,
            SeamCritiqueGateStatus,
            ALL_SEAM_CRITIQUE_GATE_STATUSES,
            "gate_status",
        )
        expected_verdict: MigratorAirlockVerdictKind
        expected_status: SeamCritiqueGateStatus
        if imp_count > 0:
            expected_verdict = MigratorAirlockVerdictKind.FAIL_DB_INIT_IMPORT_LEAK
            expected_status = SeamCritiqueGateStatus.FAIL
        elif not mig_ro or len(leaks) > 0:
            expected_verdict = MigratorAirlockVerdictKind.FAIL_MIGRATE_OUT_OF_STAGE_IMPORT
            expected_status = SeamCritiqueGateStatus.FAIL
        elif not env_ok:
            expected_verdict = MigratorAirlockVerdictKind.FAIL_STAGE_PREFIX_ESCAPE
            expected_status = SeamCritiqueGateStatus.FAIL
        else:
            expected_verdict = MigratorAirlockVerdictKind.PASS_ZERO_IMPORT_AIRLOCK
            expected_status = SeamCritiqueGateStatus.PASS
        if verdict is not expected_verdict or status is not expected_status:
            raise MigratorAirlockViolationError(
                SeamCritiqueErrorCode.MIGRATOR_OUT_OF_STAGE_IMPORT
                if expected_status is SeamCritiqueGateStatus.FAIL
                else SeamCritiqueErrorCode.INVALID_IDENTIFIER,
                f"Migrator airlock verdict/status mismatch: expected ({expected_verdict.value}, {expected_status.value}), got ({verdict.value}, {status.value})",
            )


@dataclass(frozen=True, slots=True)
class PosetBoundaryModuleSpec:
    rel_posix_path: str
    owning_shard: SupplyBuildShardId
    target_layer: PosetLayerId
    context_subscope: str
    is_net_new: bool
    win32_full_path_chars: int
    matches_hb02_forbidden_regex: bool
    requires_sw6_container_wiring: bool

    def __post_init__(self) -> None:
        rel = _require_clean_rel_path(self.rel_posix_path, "rel_posix_path")
        if not rel.endswith(".py"):
            raise SeamCritiqueContractError(
                SeamCritiqueErrorCode.INVALID_IDENTIFIER,
                f"rel_posix_path must target a Python module (.py): {rel}",
            )
        _require_enum_member(
            self.owning_shard,
            SupplyBuildShardId,
            ALL_SUPPLY_BUILD_SHARD_IDS,
            "owning_shard",
        )
        layer = _require_enum_member(
            self.target_layer,
            PosetLayerId,
            ALL_POSET_LAYER_IDS,
            "target_layer",
        )
        inferred_layer = _classify_poset_layer_for_path(rel)
        if inferred_layer is not layer:
            raise SeamCritiqueContractError(
                SeamCritiqueErrorCode.POSET_LAYER_UNCLASSIFIED,
                f"Layer mismatch for {rel}: declared {layer.value} != inferred {inferred_layer.value}",
            )
        subscope = _require_clean_str(self.context_subscope, "context_subscope", allow_empty=True, max_len=64)
        if layer is PosetLayerId.CONTEXTS:
            if subscope not in CANONICAL_NINE_CONTEXT_SUBSCOPES:
                raise SeamCritiqueContractError(
                    SeamCritiqueErrorCode.POSET_LATERAL_SUBSCOPE_IMPORT,
                    f"contexts module requires one of 9 canonical subscopes, got '{subscope}'",
                )
            expected_prefix = f"src/core/contexts/{subscope}/"
            if not rel.startswith(expected_prefix):
                raise SeamCritiqueContractError(
                    SeamCritiqueErrorCode.POSET_LATERAL_SUBSCOPE_IMPORT,
                    f"contexts path {rel} does not belong to declared subscope '{subscope}'",
                )
        elif subscope != "":
            raise SeamCritiqueContractError(
                SeamCritiqueErrorCode.INVALID_IDENTIFIER,
                "context_subscope must be empty outside contexts layer",
            )
        _require_strict_bool(self.is_net_new, "is_net_new")
        _require_strict_int(
            self.win32_full_path_chars,
            "win32_full_path_chars",
            min_value=len(rel),
            max_value=WIN32_MAX_PATH_CHARS - 1,
        )
        _require_strict_bool(self.matches_hb02_forbidden_regex, "matches_hb02_forbidden_regex")
        _require_strict_bool(self.requires_sw6_container_wiring, "requires_sw6_container_wiring")


@dataclass(frozen=True, slots=True)
class PosetBoundaryCritiqueReport:
    package_dag_node_count: int
    package_dag_edge_count: int
    max_scc_size: int
    context_subscope_count: int
    lateral_cross_subscope_edge_count: int
    net_new_src_module_count: int
    validated_net_new_modules: tuple[str, ...]
    hb02_forbidden_regex_hit_count: int
    preserved_systems_shim_count: int
    all_canonical_shims_preserved: bool
    non_supply_importer_watchpoints: tuple[str, ...]
    verdict: SeamCritiqueGateStatus

    def __post_init__(self) -> None:
        nodes = _require_strict_int(self.package_dag_node_count, "package_dag_node_count", min_value=1, max_value=10_000)
        _require_strict_int(self.package_dag_edge_count, "package_dag_edge_count", min_value=0, max_value=1_000_000)
        max_scc = _require_strict_int(self.max_scc_size, "max_scc_size", min_value=1, max_value=nodes)
        subscopes = _require_strict_int(
            self.context_subscope_count, "context_subscope_count", min_value=1, max_value=64
        )
        lateral = _require_strict_int(
            self.lateral_cross_subscope_edge_count,
            "lateral_cross_subscope_edge_count",
            min_value=0,
            max_value=10_000,
        )
        new_count = _require_strict_int(
            self.net_new_src_module_count, "net_new_src_module_count", min_value=0, max_value=256
        )
        mods = _require_clean_str_tuple(
            self.validated_net_new_modules,
            "validated_net_new_modules",
            rel_path_mode=True,
            require_sorted_unique=True,
        )
        hb02_hits = _require_strict_int(
            self.hb02_forbidden_regex_hit_count,
            "hb02_forbidden_regex_hit_count",
            min_value=0,
            max_value=new_count,
        )
        shims = _require_strict_int(
            self.preserved_systems_shim_count, "preserved_systems_shim_count", min_value=0, max_value=64
        )
        all_shims_ok = _require_strict_bool(
            self.all_canonical_shims_preserved, "all_canonical_shims_preserved"
        )
        watchpoints = _require_clean_str_tuple(
            self.non_supply_importer_watchpoints,
            "non_supply_importer_watchpoints",
            rel_path_mode=True,
            require_sorted_unique=True,
        )
        verdict = _require_enum_member(
            self.verdict,
            SeamCritiqueGateStatus,
            ALL_SEAM_CRITIQUE_GATE_STATUSES,
            "verdict",
        )
        if len(mods) != new_count:
            raise SeamCritiqueContractError(
                SeamCritiqueErrorCode.INVALID_INTEGER_BOUND,
                "len(validated_net_new_modules) must equal net_new_src_module_count",
            )
        if all_shims_ok and shims != CANONICAL_SYSTEMS_SHIM_COUNT:
            raise SeamCritiqueContractError(
                SeamCritiqueErrorCode.POSET_MISSING_COMPAT_REEXPORT,
                "all_canonical_shims_preserved=True requires preserved_systems_shim_count == 6",
            )
        is_clean = (
            max_scc == 1
            and subscopes == CANONICAL_CONTEXT_SUBSCOPE_COUNT
            and lateral == 0
            and new_count == CANONICAL_NET_NEW_SRC_MODULE_COUNT
            and mods == CANONICAL_NET_NEW_SRC_27_MODULES
            and hb02_hits == 0
            and shims == CANONICAL_SYSTEMS_SHIM_COUNT
            and all_shims_ok
            and watchpoints == CANONICAL_NON_SUPPLY_IMPORTER_WATCHPOINTS
        )
        if is_clean and verdict is not SeamCritiqueGateStatus.PASS:
            raise SeamCritiqueContractError(
                SeamCritiqueErrorCode.INVALID_IDENTIFIER,
                "Clean poset critique report must carry PASS verdict",
            )
        if not is_clean and verdict is not SeamCritiqueGateStatus.FAIL:
            raise SeamCritiqueContractError(
                SeamCritiqueErrorCode.POSET_CYCLE_DETECTED,
                "Poset violation requires FAIL verdict",
            )


@dataclass(frozen=True, slots=True)
class ShardOwnershipAssignment:
    shard_id: SupplyBuildShardId
    wave_kind: SupplyBuildWaveKind
    rel_posix_path: str
    is_net_new: bool
    is_sequential_manifest_handoff: bool

    def __post_init__(self) -> None:
        shard = _require_enum_member(
            self.shard_id,
            SupplyBuildShardId,
            ALL_SUPPLY_BUILD_SHARD_IDS,
            "shard_id",
        )
        wave = _require_enum_member(
            self.wave_kind,
            SupplyBuildWaveKind,
            ALL_SUPPLY_BUILD_WAVE_KINDS,
            "wave_kind",
        )
        rel = _require_clean_rel_path(self.rel_posix_path, "rel_posix_path")
        _require_strict_bool(self.is_net_new, "is_net_new")
        handoff = _require_strict_bool(
            self.is_sequential_manifest_handoff, "is_sequential_manifest_handoff"
        )
        expected_wave: SupplyBuildWaveKind
        if shard is SupplyBuildShardId.SW_0:
            expected_wave = SupplyBuildWaveKind.WAVE_1_BARRIER
        elif shard in (
            SupplyBuildShardId.SW_1,
            SupplyBuildShardId.SW_2,
            SupplyBuildShardId.SW_3,
            SupplyBuildShardId.SW_4,
        ):
            expected_wave = SupplyBuildWaveKind.WAVE_2A_PARALLEL
        elif shard is SupplyBuildShardId.SW_5:
            expected_wave = SupplyBuildWaveKind.WAVE_2B_POST_M0
        elif shard is SupplyBuildShardId.SW_6:
            expected_wave = SupplyBuildWaveKind.WAVE_3_INTEGRATION_SEAL
        else:
            raise ShardOwnershipConflictError(
                SeamCritiqueErrorCode.INVALID_IDENTIFIER,
                f"Unhandled shard_id: {shard}",
            )
        if wave is not expected_wave:
            raise ShardOwnershipConflictError(
                SeamCritiqueErrorCode.MANIFEST_HANDOFF_WAVE_VIOLATION,
                f"Shard {shard.value} must execute in {expected_wave.value}, not {wave.value}",
            )
        in_handoff_set = rel in CANONICAL_SEQUENTIAL_WAVE1_TO_WAVE3_HANDOFF_PATHS
        if handoff != in_handoff_set:
            raise ShardOwnershipConflictError(
                SeamCritiqueErrorCode.MANIFEST_HANDOFF_WAVE_VIOLATION,
                f"is_sequential_manifest_handoff={handoff} mismatches sequential Wave-1->Wave-3 path membership for {rel}",
            )
        if in_handoff_set and shard not in (SupplyBuildShardId.SW_0, SupplyBuildShardId.SW_6):
            raise ShardOwnershipConflictError(
                SeamCritiqueErrorCode.MANIFEST_HANDOFF_WAVE_VIOLATION,
                f"Wave-2 shard {shard.value} is forbidden from writing sequential Wave-1->Wave-3 handoff path: {rel}",
            )


@dataclass(frozen=True, slots=True)
class ShardOwnershipClosureReport:
    total_assigned_paths: int
    wave2_overlap_paths: tuple[str, ...]
    cross_wave_overlap_paths: tuple[str, ...]
    unowned_required_paths: tuple[str, ...]
    forbidden_path_violations: tuple[str, ...]
    proposal_renderer_assigned_to_sw3: bool
    swappable_ports_locked_count: int
    sw0_new_fake_module_count: int
    sequential_manifest_handoff_valid: bool
    verdict: SeamCritiqueGateStatus

    def __post_init__(self) -> None:
        total_assigned = _require_strict_int(
            self.total_assigned_paths, "total_assigned_paths", min_value=0, max_value=10_000
        )
        overlaps = _require_clean_str_tuple(
            self.wave2_overlap_paths, "wave2_overlap_paths", rel_path_mode=True, require_sorted_unique=True
        )
        cross_overlaps = _require_clean_str_tuple(
            self.cross_wave_overlap_paths,
            "cross_wave_overlap_paths",
            rel_path_mode=True,
            require_sorted_unique=True,
        )
        unowned = _require_clean_str_tuple(
            self.unowned_required_paths, "unowned_required_paths", rel_path_mode=True, require_sorted_unique=True
        )
        forbidden = _require_clean_str_tuple(
            self.forbidden_path_violations, "forbidden_path_violations", rel_path_mode=True, require_sorted_unique=True
        )
        pr_sw3 = _require_strict_bool(
            self.proposal_renderer_assigned_to_sw3, "proposal_renderer_assigned_to_sw3"
        )
        swap_count = _require_strict_int(
            self.swappable_ports_locked_count, "swappable_ports_locked_count", min_value=16, max_value=64
        )
        fake_count = _require_strict_int(
            self.sw0_new_fake_module_count, "sw0_new_fake_module_count", min_value=0, max_value=64
        )
        handoff_ok = _require_strict_bool(
            self.sequential_manifest_handoff_valid, "sequential_manifest_handoff_valid"
        )
        verdict = _require_enum_member(
            self.verdict,
            SeamCritiqueGateStatus,
            ALL_SEAM_CRITIQUE_GATE_STATUSES,
            "verdict",
        )
        min_expected_assigned = (
            fake_count
            + (len(CANONICAL_PROPOSAL_RENDERER_SW3_CLOSURE_FILES) if pr_sw3 else 0)
            + (len(CANONICAL_SEQUENTIAL_WAVE1_TO_WAVE3_HANDOFF_PATHS) if handoff_ok else 0)
        )
        if total_assigned < min_expected_assigned:
            raise ShardOwnershipConflictError(
                SeamCritiqueErrorCode.INVALID_INTEGER_BOUND,
                f"total_assigned_paths ({total_assigned}) must be >= implied assigned floor ({min_expected_assigned})",
            )
        is_clean = (
            len(overlaps) == 0
            and len(cross_overlaps) == 0
            and len(unowned) == 0
            and len(forbidden) == 0
            and pr_sw3
            and swap_count == PRE_ARB_SWAPPABLE_PORT_TARGET
            and fake_count == CANONICAL_SW0_NEW_FAKE_MODULE_COUNT
            and handoff_ok
        )
        if is_clean and verdict is not SeamCritiqueGateStatus.PASS:
            raise ShardOwnershipConflictError(
                SeamCritiqueErrorCode.INVALID_IDENTIFIER,
                "Clean shard ownership report must carry PASS verdict",
            )
        if not is_clean and verdict is not SeamCritiqueGateStatus.FAIL:
            raise ShardOwnershipConflictError(
                SeamCritiqueErrorCode.SHARD_WAVE2_OVERLAP,
                "Shard ownership violation requires FAIL verdict",
            )


# ---------------------------------------------------------------------------
# 6. Pure Deterministic Evaluators (6 Ring-0 Functions — 0 I/O, 0 Any, 0 assert)
# ---------------------------------------------------------------------------


def validate_supply_shared_kernel_barrel_closure(
    *,
    barrel_imported_modules: tuple[str, ...],
    barrel_all_exports: tuple[str, ...],
    direct_runtime_importers_by_module: tuple[tuple[str, bool], ...],
    sw6_wired_new_modules: tuple[str, ...],
    sw0_hb03_gate_enabled: bool,
    required_modules: tuple[str, ...] = CANONICAL_SW0_SUPPLY_CONTRACT_MODULES,
) -> SupplyBarrelReachabilityReport:
    """Verify P-36 SW-0 shared-kernel barrel closure and SW-6 container reachability."""
    hb03_flag = _require_strict_bool(sw0_hb03_gate_enabled, "sw0_hb03_gate_enabled")
    req_mods = _require_clean_str_tuple(
        required_modules,
        "required_modules",
        pattern=_SNAKE_MODULE_RE,
        require_sorted_unique=True,
    )
    if not req_mods:
        raise SupplyBarrelReachabilityError(
            SeamCritiqueErrorCode.BARREL_MISSING_MODULE,
            "required_modules must contain at least one contract module",
        )
    if not isinstance(barrel_imported_modules, tuple):
        raise SupplyBarrelReachabilityError(
            SeamCritiqueErrorCode.INVALID_IDENTIFIER,
            "barrel_imported_modules must be a tuple[str, ...]",
        )
    if not isinstance(barrel_all_exports, tuple):
        raise SupplyBarrelReachabilityError(
            SeamCritiqueErrorCode.INVALID_IDENTIFIER,
            "barrel_all_exports must be a tuple[str, ...]",
        )
    if not isinstance(direct_runtime_importers_by_module, tuple):
        raise SupplyBarrelReachabilityError(
            SeamCritiqueErrorCode.INVALID_IDENTIFIER,
            "direct_runtime_importers_by_module must be a tuple[tuple[str, bool], ...]",
        )
    sw6_wired = _require_clean_str_tuple(
        sw6_wired_new_modules,
        "sw6_wired_new_modules",
        rel_path_mode=True,
        require_sorted_unique=True,
    )

    imported_clean: list[str] = []
    for idx, item in enumerate(barrel_imported_modules):
        imported_clean.append(
            _require_clean_str(item, f"barrel_imported_modules[{idx}]", pattern=_SNAKE_MODULE_RE)
        )
    imported_set: set[str] = set(imported_clean)

    all_clean: list[str] = []
    seen_all: set[str] = set()
    unsorted_or_dup: set[str] = set()
    prev_all: str | None = None
    for idx, item in enumerate(barrel_all_exports):
        mod_name = _require_clean_str(item, f"barrel_all_exports[{idx}]", pattern=_SNAKE_MODULE_RE)
        if mod_name in seen_all:
            unsorted_or_dup.add(mod_name)
        if prev_all is not None and mod_name < prev_all:
            unsorted_or_dup.add(mod_name)
        seen_all.add(mod_name)
        prev_all = mod_name
        all_clean.append(mod_name)

    runtime_map: dict[str, bool] = {}
    for idx, pair in enumerate(direct_runtime_importers_by_module):
        if not isinstance(pair, tuple) or len(pair) != 2:
            raise SupplyBarrelReachabilityError(
                SeamCritiqueErrorCode.INVALID_IDENTIFIER,
                f"direct_runtime_importers_by_module[{idx}] must be a 2-tuple (str, bool)",
            )
        m_name = _require_clean_str(pair[0], f"direct_runtime_importers_by_module[{idx}][0]", pattern=_SNAKE_MODULE_RE)
        has_imp = _require_strict_bool(pair[1], f"direct_runtime_importers_by_module[{idx}][1]")
        if m_name in runtime_map:
            raise SupplyBarrelReachabilityError(
                SeamCritiqueErrorCode.BARREL_UNSORTED_OR_DUPLICATE_EXPORT,
                f"Duplicate module entry in direct_runtime_importers_by_module: {m_name}",
            )
        runtime_map[m_name] = has_imp

    missing: list[str] = []
    rescued: list[str] = []
    for mod in req_mods:
        in_both = mod in imported_set and mod in seen_all
        if not in_both:
            missing.append(mod)
        elif not runtime_map.get(mod, False):
            rescued.append(mod)

    missing_tuple = tuple(sorted(missing))
    unsorted_tuple = tuple(sorted(unsorted_or_dup))
    rescued_tuple = tuple(sorted(rescued))
    verified_count = len(req_mods) - len(missing_tuple)
    passed = (
        len(missing_tuple) == 0
        and len(unsorted_tuple) == 0
        and hb03_flag
        and sw6_wired == CANONICAL_SW6_CONTAINER_WIRING_NEW_MODULES
    )
    return SupplyBarrelReachabilityReport(
        barrel_path=SupplyBarrelTargetKind.SHARED_KERNEL_INIT.value,
        required_contract_module_count=len(req_mods),
        verified_exported_count=verified_count,
        offline_only_barrel_rescued_modules=rescued_tuple,
        missing_from_barrel=missing_tuple,
        unsorted_or_duplicate_exports=unsorted_tuple,
        sw6_entrypoint_wiring_targets=sw6_wired,
        sw0_hb03_gate_enabled=hb03_flag,
        verdict=SeamCritiqueGateStatus.PASS if passed else SeamCritiqueGateStatus.FAIL,
    )


def evaluate_migrator_runtime_airlock(
    snapshot: MigratorAirlockStageSnapshot,
    *,
    migrate_py_readonly_preserved: bool,
) -> MigratorAirlockAuditReceipt:
    """Evaluate hb06 migrator-runtime zero-import airlock on db/__init__.py, migrate.py, and stage envelope."""
    if not isinstance(snapshot, MigratorAirlockStageSnapshot):
        raise MigratorAirlockViolationError(
            SeamCritiqueErrorCode.INVALID_IDENTIFIER,
            "snapshot must be a MigratorAirlockStageSnapshot",
        )
    mig_ro = _require_strict_bool(migrate_py_readonly_preserved, "migrate_py_readonly_preserved")

    canonical_globs = tuple(sorted(CANONICAL_MIGRATOR_RUNTIME_ENTRY_GLOBS))
    stage_envelope_ok = (
        snapshot.allowed_internal_prefixes == CANONICAL_MIGRATOR_ALLOWED_PREFIXES
        and snapshot.copied_entry_globs == canonical_globs
        and snapshot.standalone_cli_stdlib_only
    )

    out_of_stage: list[str] = []
    for imp in snapshot.migrate_py_src_imports:
        out_of_stage.append(imp)
        if imp == "src.adapters.driven.db.pg_pool" or imp.startswith("src.adapters.driven.db.pg_pool."):
            out_of_stage.extend(snapshot.pg_pool_out_of_stage_imports)

    if snapshot.db_init_import_count > 0:
        out_of_stage.extend(snapshot.pg_pool_out_of_stage_imports)

    leaks = tuple(sorted(set(out_of_stage)))
    if snapshot.db_init_import_count > 0:
        verdict = MigratorAirlockVerdictKind.FAIL_DB_INIT_IMPORT_LEAK
        status = SeamCritiqueGateStatus.FAIL
    elif not mig_ro or len(leaks) > 0:
        verdict = MigratorAirlockVerdictKind.FAIL_MIGRATE_OUT_OF_STAGE_IMPORT
        status = SeamCritiqueGateStatus.FAIL
    elif not stage_envelope_ok:
        verdict = MigratorAirlockVerdictKind.FAIL_STAGE_PREFIX_ESCAPE
        status = SeamCritiqueGateStatus.FAIL
    else:
        verdict = MigratorAirlockVerdictKind.PASS_ZERO_IMPORT_AIRLOCK
        status = SeamCritiqueGateStatus.PASS

    return MigratorAirlockAuditReceipt(
        stage_name=snapshot.stage_name,
        db_init_path="src/adapters/driven/db/__init__.py",
        db_init_import_count=snapshot.db_init_import_count,
        migrate_py_readonly_preserved=mig_ro,
        stage_envelope_valid=stage_envelope_ok,
        out_of_stage_imports_detected=leaks,
        verdict=verdict,
        gate_status=status,
    )


def validate_poset_and_net_new_module_inventory(
    *,
    package_dag_node_count: int,
    package_dag_edge_count: int,
    max_scc_size: int,
    context_subscope_count: int,
    lateral_cross_subscope_edge_count: int,
    net_new_module_specs: tuple[PosetBoundaryModuleSpec, ...],
    preserved_systems_shims: tuple[str, ...] = CANONICAL_SIX_SYSTEMS_SHIMS,
    non_supply_watchpoints: tuple[str, ...] = CANONICAL_NON_SUPPLY_IMPORTER_WATCHPOINTS,
) -> PosetBoundaryCritiqueReport:
    """Validate 8-layer / 9-subscope poset metrics and all 27 net-new src/ modules."""
    nodes = _require_strict_int(package_dag_node_count, "package_dag_node_count", min_value=1, max_value=10_000)
    edges = _require_strict_int(package_dag_edge_count, "package_dag_edge_count", min_value=0, max_value=1_000_000)
    scc = _require_strict_int(max_scc_size, "max_scc_size", min_value=1, max_value=nodes)
    subscopes = _require_strict_int(context_subscope_count, "context_subscope_count", min_value=1, max_value=64)
    lateral = _require_strict_int(
        lateral_cross_subscope_edge_count, "lateral_cross_subscope_edge_count", min_value=0, max_value=10_000
    )
    if not isinstance(net_new_module_specs, tuple):
        raise SeamCritiqueContractError(
            SeamCritiqueErrorCode.INVALID_IDENTIFIER,
            "net_new_module_specs must be a tuple[PosetBoundaryModuleSpec, ...]",
        )
    shims = _require_clean_str_tuple(
        preserved_systems_shims, "preserved_systems_shims", rel_path_mode=True, require_sorted_unique=True
    )
    watchpoints = _require_clean_str_tuple(
        non_supply_watchpoints, "non_supply_watchpoints", rel_path_mode=True, require_sorted_unique=True
    )

    paths: list[str] = []
    seen_paths: set[str] = set()
    hb02_hits = 0
    for idx, spec in enumerate(net_new_module_specs):
        if not isinstance(spec, PosetBoundaryModuleSpec):
            raise SeamCritiqueContractError(
                SeamCritiqueErrorCode.INVALID_IDENTIFIER,
                f"net_new_module_specs[{idx}] must be a PosetBoundaryModuleSpec",
            )
        if not spec.is_net_new:
            raise SeamCritiqueContractError(
                SeamCritiqueErrorCode.INVALID_IDENTIFIER,
                f"net_new_module_specs[{idx}] must have is_net_new=True",
            )
        if spec.rel_posix_path in seen_paths:
            raise SeamCritiqueContractError(
                SeamCritiqueErrorCode.BARREL_UNSORTED_OR_DUPLICATE_EXPORT,
                f"Duplicate net-new module path: {spec.rel_posix_path}",
            )
        if spec.matches_hb02_forbidden_regex:
            hb02_hits += 1
        seen_paths.add(spec.rel_posix_path)
        paths.append(spec.rel_posix_path)

    sorted_paths = tuple(sorted(paths))
    all_shims_ok = shims == CANONICAL_SIX_SYSTEMS_SHIMS
    passed = (
        scc == 1
        and subscopes == CANONICAL_CONTEXT_SUBSCOPE_COUNT
        and lateral == 0
        and len(sorted_paths) == CANONICAL_NET_NEW_SRC_MODULE_COUNT
        and sorted_paths == CANONICAL_NET_NEW_SRC_27_MODULES
        and hb02_hits == 0
        and len(shims) == CANONICAL_SYSTEMS_SHIM_COUNT
        and all_shims_ok
        and watchpoints == CANONICAL_NON_SUPPLY_IMPORTER_WATCHPOINTS
    )
    return PosetBoundaryCritiqueReport(
        package_dag_node_count=nodes,
        package_dag_edge_count=edges,
        max_scc_size=scc,
        context_subscope_count=subscopes,
        lateral_cross_subscope_edge_count=lateral,
        net_new_src_module_count=len(sorted_paths),
        validated_net_new_modules=sorted_paths,
        hb02_forbidden_regex_hit_count=hb02_hits,
        preserved_systems_shim_count=len(shims),
        all_canonical_shims_preserved=all_shims_ok,
        non_supply_importer_watchpoints=watchpoints,
        verdict=SeamCritiqueGateStatus.PASS if passed else SeamCritiqueGateStatus.FAIL,
    )


def audit_disjoint_shard_ownership_and_manifest_handoff(
    assignments: tuple[ShardOwnershipAssignment, ...],
    *,
    required_paths: tuple[str, ...],
    swappable_ports_locked_count: int = PRE_ARB_SWAPPABLE_PORT_TARGET,
    forbidden_ro_paths: frozenset[str] = CANONICAL_FORBIDDEN_RO_PATHS,
) -> ShardOwnershipClosureReport:
    """Audit pairwise Wave-2 & cross-wave disjointness, RO locks, proposal_renderer SW-3 closure & 3-file sequential handoff."""
    if not isinstance(assignments, tuple):
        raise ShardOwnershipConflictError(
            SeamCritiqueErrorCode.INVALID_IDENTIFIER,
            "assignments must be a tuple[ShardOwnershipAssignment, ...]",
        )
    req_tuple = _require_clean_str_tuple(
        required_paths, "required_paths", rel_path_mode=True, require_sorted_unique=True
    )
    swap_count = _require_strict_int(
        swappable_ports_locked_count, "swappable_ports_locked_count", min_value=16, max_value=64
    )
    if not isinstance(forbidden_ro_paths, frozenset):
        raise ShardOwnershipConflictError(
            SeamCritiqueErrorCode.INVALID_IDENTIFIER,
            "forbidden_ro_paths must be a frozenset[str]",
        )
    for ro_p in forbidden_ro_paths:
        _require_clean_rel_path(ro_p, "forbidden_ro_paths[]")
    if not CANONICAL_FORBIDDEN_RO_PATHS.issubset(forbidden_ro_paths):
        raise ShardOwnershipConflictError(
            SeamCritiqueErrorCode.SHARD_FORBIDDEN_PATH_WRITE,
            "forbidden_ro_paths must include all canonical read-only protected paths",
        )

    owners_by_path: dict[str, set[SupplyBuildShardId]] = {}
    wave2_owners_by_path: dict[str, set[SupplyBuildShardId]] = {}
    seen_pairs: set[tuple[SupplyBuildShardId, str]] = set()
    forbidden_hits: set[str] = set()
    sw0_new_fakes: set[str] = set()
    manifest_handoff_valid = True

    for idx, asg in enumerate(assignments):
        if not isinstance(asg, ShardOwnershipAssignment):
            raise ShardOwnershipConflictError(
                SeamCritiqueErrorCode.INVALID_IDENTIFIER,
                f"assignments[{idx}] must be a ShardOwnershipAssignment",
            )
        p = asg.rel_posix_path
        pair = (asg.shard_id, p)
        if pair in seen_pairs:
            raise ShardOwnershipConflictError(
                SeamCritiqueErrorCode.BARREL_UNSORTED_OR_DUPLICATE_EXPORT,
                f"Duplicate shard assignment for ({asg.shard_id.value}, {p})",
            )
        seen_pairs.add(pair)
        owners_by_path.setdefault(p, set()).add(asg.shard_id)
        if asg.shard_id in WAVE_2_SHARD_IDS:
            wave2_owners_by_path.setdefault(p, set()).add(asg.shard_id)
        if p in forbidden_ro_paths:
            forbidden_hits.add(p)
        if p in CANONICAL_SEQUENTIAL_WAVE1_TO_WAVE3_HANDOFF_PATHS:
            if asg.shard_id in WAVE_2_SHARD_IDS or not asg.is_sequential_manifest_handoff:
                manifest_handoff_valid = False
        if (
            asg.shard_id is SupplyBuildShardId.SW_0
            and asg.is_net_new
            and p in CANONICAL_SW0_NEW_FAKE_MODULES
        ):
            sw0_new_fakes.add(p)

    for m_path in CANONICAL_SEQUENTIAL_WAVE1_TO_WAVE3_HANDOFF_PATHS:
        m_owners = owners_by_path.get(m_path, set())
        if m_owners != {SupplyBuildShardId.SW_0, SupplyBuildShardId.SW_6}:
            manifest_handoff_valid = False

    wave2_overlaps = tuple(
        sorted(p for p, shards in wave2_owners_by_path.items() if len(shards) > 1)
    )
    cross_wave_overlaps = tuple(
        sorted(
            p
            for p, shards in owners_by_path.items()
            if p not in CANONICAL_SEQUENTIAL_WAVE1_TO_WAVE3_HANDOFF_PATHS
            and len(shards) > 1
            and not shards.issubset(WAVE_2_SHARD_IDS)
        )
    )
    unowned = tuple(sorted(p for p in req_tuple if p not in owners_by_path))
    forbidden_tuple = tuple(sorted(forbidden_hits))
    pr_sw3 = all(
        owners_by_path.get(pr_file) == {SupplyBuildShardId.SW_3}
        for pr_file in CANONICAL_PROPOSAL_RENDERER_SW3_CLOSURE_FILES
    )
    passed = (
        len(wave2_overlaps) == 0
        and len(cross_wave_overlaps) == 0
        and len(unowned) == 0
        and len(forbidden_tuple) == 0
        and pr_sw3
        and swap_count == PRE_ARB_SWAPPABLE_PORT_TARGET
        and len(sw0_new_fakes) == CANONICAL_SW0_NEW_FAKE_MODULE_COUNT
        and manifest_handoff_valid
    )
    return ShardOwnershipClosureReport(
        total_assigned_paths=len(owners_by_path),
        wave2_overlap_paths=wave2_overlaps,
        cross_wave_overlap_paths=cross_wave_overlaps,
        unowned_required_paths=unowned,
        forbidden_path_violations=forbidden_tuple,
        proposal_renderer_assigned_to_sw3=pr_sw3,
        swappable_ports_locked_count=swap_count,
        sw0_new_fake_module_count=len(sw0_new_fakes),
        sequential_manifest_handoff_valid=manifest_handoff_valid,
        verdict=SeamCritiqueGateStatus.PASS if passed else SeamCritiqueGateStatus.FAIL,
    )


def check_downward_promotion_reexport_safety(
    *,
    promoted_origin_modules: tuple[str, ...],
    reexported_origin_modules: tuple[str, ...],
    protected_watchpoint_dependencies: tuple[tuple[str, str], ...],
) -> tuple[str, ...]:
    """Return sorted watchpoint paths broken by missing backwards-compatible re-exports."""
    promoted = _require_clean_str_tuple(
        promoted_origin_modules, "promoted_origin_modules", rel_path_mode=True, require_sorted_unique=True
    )
    reexported = _require_clean_str_tuple(
        reexported_origin_modules, "reexported_origin_modules", rel_path_mode=True, require_sorted_unique=True
    )
    if not isinstance(protected_watchpoint_dependencies, tuple):
        raise SeamCritiqueContractError(
            SeamCritiqueErrorCode.INVALID_IDENTIFIER,
            "protected_watchpoint_dependencies must be a tuple[tuple[str, str], ...]",
        )
    promoted_set = set(promoted)
    reexported_set = set(reexported)
    broken: set[str] = set()
    for idx, edge in enumerate(protected_watchpoint_dependencies):
        if not isinstance(edge, tuple) or len(edge) != 2:
            raise SeamCritiqueContractError(
                SeamCritiqueErrorCode.INVALID_IDENTIFIER,
                f"protected_watchpoint_dependencies[{idx}] must be a 2-tuple (importer, origin)",
            )
        importer = _require_clean_rel_path(edge[0], f"protected_watchpoint_dependencies[{idx}][0]")
        origin = _require_clean_rel_path(edge[1], f"protected_watchpoint_dependencies[{idx}][1]")
        if origin in promoted_set and origin not in reexported_set:
            broken.add(importer)
    return tuple(sorted(broken))


def validate_sw0_wave1_readiness_gate(
    *,
    barrel_report: SupplyBarrelReachabilityReport,
    airlock_receipt: MigratorAirlockAuditReceipt,
    poset_report: PosetBoundaryCritiqueReport,
    ownership_report: ShardOwnershipClosureReport,
    broken_watchpoint_importers: tuple[str, ...],
) -> SeamCritiqueGateStatus:
    """Aggregate all five INV-EP-07 seam critique invariants into one fail-closed SW-0 gate."""
    if not isinstance(barrel_report, SupplyBarrelReachabilityReport):
        raise SeamCritiqueContractError(
            SeamCritiqueErrorCode.INVALID_IDENTIFIER,
            "barrel_report must be a SupplyBarrelReachabilityReport",
        )
    if not isinstance(airlock_receipt, MigratorAirlockAuditReceipt):
        raise SeamCritiqueContractError(
            SeamCritiqueErrorCode.INVALID_IDENTIFIER,
            "airlock_receipt must be a MigratorAirlockAuditReceipt",
        )
    if not isinstance(poset_report, PosetBoundaryCritiqueReport):
        raise SeamCritiqueContractError(
            SeamCritiqueErrorCode.INVALID_IDENTIFIER,
            "poset_report must be a PosetBoundaryCritiqueReport",
        )
    if not isinstance(ownership_report, ShardOwnershipClosureReport):
        raise SeamCritiqueContractError(
            SeamCritiqueErrorCode.INVALID_IDENTIFIER,
            "ownership_report must be a ShardOwnershipClosureReport",
        )
    broken = _require_clean_str_tuple(
        broken_watchpoint_importers,
        "broken_watchpoint_importers",
        rel_path_mode=True,
        require_sorted_unique=True,
    )
    if (
        barrel_report.verdict is SeamCritiqueGateStatus.PASS
        and airlock_receipt.gate_status is SeamCritiqueGateStatus.PASS
        and poset_report.verdict is SeamCritiqueGateStatus.PASS
        and ownership_report.verdict is SeamCritiqueGateStatus.PASS
        and len(broken) == 0
    ):
        return SeamCritiqueGateStatus.PASS
    return SeamCritiqueGateStatus.FAIL


__all__: Final[tuple[str, ...]] = (
    "ALL_MIGRATOR_AIRLOCK_VERDICTS",
    "ALL_POSET_LAYER_IDS",
    "ALL_SEAM_CRITIQUE_ERROR_CODES",
    "ALL_SEAM_CRITIQUE_GATE_STATUSES",
    "ALL_SUPPLY_BARREL_TARGET_KINDS",
    "ALL_SUPPLY_BUILD_SHARD_IDS",
    "ALL_SUPPLY_BUILD_WAVE_KINDS",
    "CANONICAL_CONTEXT_SUBSCOPE_COUNT",
    "CANONICAL_FORBIDDEN_RO_PATHS",
    "CANONICAL_MIGRATOR_ALLOWED_PREFIXES",
    "CANONICAL_MIGRATOR_RUNTIME_ENTRY_GLOBS",
    "CANONICAL_NET_NEW_SRC_27_MODULES",
    "CANONICAL_NET_NEW_SRC_MODULE_COUNT",
    "CANONICAL_NINE_CONTEXT_SUBSCOPES",
    "CANONICAL_NON_SUPPLY_IMPORTER_WATCHPOINTS",
    "CANONICAL_NON_SUPPLY_WATCHPOINT_COUNT",
    "CANONICAL_PROPOSAL_RENDERER_SW3_CLOSURE_FILES",
    "CANONICAL_SEQUENTIAL_MANIFEST_HANDOFF_PATHS",
    "CANONICAL_SEQUENTIAL_WAVE1_TO_WAVE3_HANDOFF_PATHS",
    "CANONICAL_SIX_SYSTEMS_SHIMS",
    "CANONICAL_SW0_CONTRACT_MODULE_COUNT",
    "CANONICAL_SW0_NEW_FAKE_MODULES",
    "CANONICAL_SW0_NEW_FAKE_MODULE_COUNT",
    "CANONICAL_SW0_SUPPLY_CONTRACT_MODULES",
    "CANONICAL_SW0_SUPPLY_CONTRACT_MODULE_SET",
    "CANONICAL_SW6_CONTAINER_WIRING_NEW_MODULES",
    "CANONICAL_SYSTEMS_SHIM_COUNT",
    "CANONICAL_WORKSPACE_PREFIX_CHARS",
    "LAYER_PREFIX_MAP",
    "MigratorAirlockAuditReceipt",
    "MigratorAirlockStageSnapshot",
    "MigratorAirlockVerdictKind",
    "MigratorAirlockViolationError",
    "PG_BIGINT_MAX",
    "PRE_ARB_SWAPPABLE_PORT_TARGET",
    "PosetBoundaryCritiqueReport",
    "PosetBoundaryModuleSpec",
    "PosetLayerId",
    "SeamCritiqueContractError",
    "SeamCritiqueErrorCode",
    "SeamCritiqueGateStatus",
    "ShardOwnershipAssignment",
    "ShardOwnershipClosureReport",
    "ShardOwnershipConflictError",
    "SupplyBarrelModuleEntry",
    "SupplyBarrelReachabilityError",
    "SupplyBarrelReachabilityReport",
    "SupplyBarrelTargetKind",
    "SupplyBuildShardId",
    "SupplyBuildWaveKind",
    "WAVE_2_SHARD_IDS",
    "WIN32_MAX_PATH_CHARS",
    "audit_disjoint_shard_ownership_and_manifest_handoff",
    "check_downward_promotion_reexport_safety",
    "evaluate_migrator_runtime_airlock",
    "validate_poset_and_net_new_module_inventory",
    "validate_supply_shared_kernel_barrel_closure",
    "validate_sw0_wave1_readiness_gate",
)

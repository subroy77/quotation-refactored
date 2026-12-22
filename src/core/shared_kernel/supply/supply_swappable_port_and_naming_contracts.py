"""Ring 0 Shared Kernel Swappable 28-Port Bijection, Cache-Erase & Two-Stage hb02 Contracts (Q-SS-59).

Pure Python 3.12 stdlib frozen value objects and evaluators (0 upward imports, 0 Any,
0 float, 0 math, 0 getattr/hasattr/setattr, 0 bare assert, 0 mutable dataclass fields).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
import re
from typing import TypeVar

PG_BIGINT_MAX: int = 9_223_372_036_854_775_807

_FORBIDDEN_CONTROL_OR_UNICODE_WS_RE = re.compile(
    r"[\x00-\x1f\x7f-\x9f\u00a0\u1680\u2000-\u200f\u2028-\u202f\u205f\u3000\ufeff]"
)
_POSIX_RELPATH_RE = re.compile(r"\A[A-Za-z0-9_./-]{1,240}\Z", re.ASCII)
_PORT_IDENTIFIER_RE = re.compile(r"\A[A-Z][A-Za-z0-9]{2,95}Port\Z", re.ASCII)
_PYTHON_IDENT_RE = re.compile(r"\A[A-Za-z_][A-Za-z0-9_]{0,127}\Z", re.ASCII)
_SHA256_HEX_RE = re.compile(r"\A[0-9a-f]{64}\Z", re.ASCII)
_EPOCH_TAG_RE = re.compile(r"\Aepoch_([0-9]{4})\Z", re.ASCII)
_SHARD_TAG_RE = re.compile(r"\ASW-[0-6]\Z", re.ASCII)
_LEASE_ID_RE = re.compile(r"\ALEASE-[A-Z0-9][A-Z0-9-]{2,78}\Z", re.ASCII)

CANONICAL_SWAPPABLE_ADAPTER_PORTS_28: tuple[str, ...] = (
    # #01..#16 — Existing live ports verbatim from architecture_manifest.json:113-130
    "CatalogCoordinateExtractorPort",
    "CatalogCorpusTriagePort",
    "DocumentLayoutExtractionPort",
    "ProposalDocumentRendererPort",
    "CatalogRetrievalPort",
    "CPQRuleGraphPort",
    "SandboxedMediaParserPort",
    "CatalogModelSlotRouterPort",
    "CommercialValuationPort",
    "VendorSourcingPort",
    "InstalledBaseHistoryPort",
    "BlindSpotSafetyCriticPort",
    "DemandVisionInspectionPort",
    "ProposalBundleProjectorPort",
    "DemandSemanticLifterPort",
    "BuyerPacketExtractionPort",
    # #17..#28 — Locked PRE-ARB-S4-01 Supply expansion (0 PG CRUD repos, 0 aliases)
    "CatalogVisionSpecialistPort",
    "GrammarSynthesizerAgentPort",
    "SymbolicConstraintCompilerPort",
    "CatalogSafetyCriticPort",
    "StewardRuleCopilotPort",
    "SupplyGlassboxAdvisoryPort",
    "NormativeStandardsPackPort",
    "CartridgeBundleArchivePort",
    "EmbeddingBatchProviderPort",
    "DirectCatalogJobWakeupPort",
    "ExternalSourceDiscoveryPort",
    "CatalogSliceExtractorPort",
)

CANONICAL_PORT_MODULE_BY_PROTOCOL_28: tuple[tuple[str, str], ...] = (
    ("CatalogCoordinateExtractorPort", "src/core/ports/driven/optical_extraction_ports.py"),
    ("CatalogCorpusTriagePort", "src/core/ports/driven/corpus_triage_ports.py"),
    ("DocumentLayoutExtractionPort", "src/core/ports/driven/quotation_driven_ports.py"),
    ("ProposalDocumentRendererPort", "src/core/ports/driven/quotation_driven_ports.py"),
    ("CatalogRetrievalPort", "src/core/ports/driven/bundle_and_retrieval_ports.py"),
    ("CPQRuleGraphPort", "src/core/ports/driven/rule_graph_ports.py"),
    ("SandboxedMediaParserPort", "src/core/ports/driven/pdf_sandbox_ports.py"),
    ("CatalogModelSlotRouterPort", "src/core/ports/driven/guild_specialist_ports.py"),
    ("CommercialValuationPort", "src/core/ports/driven/sourcing_and_valuation_ports.py"),
    ("VendorSourcingPort", "src/core/ports/driven/sourcing_and_valuation_ports.py"),
    ("InstalledBaseHistoryPort", "src/core/ports/driven/installed_base_ports.py"),
    ("BlindSpotSafetyCriticPort", "src/core/ports/driven/demand_critic_and_turn_ports.py"),
    ("DemandVisionInspectionPort", "src/core/ports/driven/demand_vision_ports.py"),
    ("ProposalBundleProjectorPort", "src/core/ports/driven/proposal_release_ports.py"),
    ("DemandSemanticLifterPort", "src/core/ports/driven/demand_semantic_lifter_port.py"),
    ("BuyerPacketExtractionPort", "src/core/ports/driven/buyer_packet_extraction_port.py"),
    ("CatalogVisionSpecialistPort", "src/core/ports/driven/guild_specialist_ports.py"),
    ("GrammarSynthesizerAgentPort", "src/core/ports/driven/guild_specialist_ports.py"),
    ("SymbolicConstraintCompilerPort", "src/core/ports/driven/guild_specialist_ports.py"),
    ("CatalogSafetyCriticPort", "src/core/ports/driven/guild_specialist_ports.py"),
    ("StewardRuleCopilotPort", "src/core/ports/driven/studio_lifecycle_ports.py"),
    ("SupplyGlassboxAdvisoryPort", "src/core/ports/driven/studio_lifecycle_ports.py"),
    ("NormativeStandardsPackPort", "src/core/ports/driven/unit_of_work_and_security_ports.py"),
    ("CartridgeBundleArchivePort", "src/core/ports/driven/bundle_and_retrieval_ports.py"),
    ("EmbeddingBatchProviderPort", "src/core/ports/driven/bundle_and_retrieval_ports.py"),
    ("DirectCatalogJobWakeupPort", "src/core/ports/driven/bundle_and_retrieval_ports.py"),
    ("ExternalSourceDiscoveryPort", "src/core/ports/driven/cohort_discovery_ports.py"),
    ("CatalogSliceExtractorPort", "src/core/ports/driven/slice_extractor_ports.py"),
)

CANONICAL_SWAPPABLE_PORT_COUNT: int = 28
CANONICAL_SW0_SEALED_MIGRATION_COUNT: int = 58
CANONICAL_SW0_EPOCH_PIN: str = "epoch_0014"
CANONICAL_SW6_EPOCH_PIN: str = "epoch_0015"
CANONICAL_SW0_TO_SW6_HANDOFF_PATHS: tuple[str, ...] = (
    "architecture_manifest.json",
    ".adlc/manifest.json",
)
CANONICAL_SEQUENTIAL_TEST_HANDOFF_PATHS: tuple[str, ...] = (
    "tests/fitness/test_phase3b_pg16_azurite_and_adapter_parity.py",
)

FORBIDDEN_ALIAS_PORT_NAMES: frozenset[str] = frozenset(
    {
        "BatchBackgroundJobKickPort",
        "CatalogCartridgeRegistryPort",
        "CatalogHybridRetrievalPort",
        "CatalogRuleGraphPort",
        "ClaimCheckBlobVaultPort",
        "CommercialV1StubPort",
        "ComplianceNotaryPort",
        "DirectSupplyJobWakeupPort",
        "FencedJobQueueRepositoryPort",
        "FinOpsTelemetryRepositoryPort",
        "FourGateAirlockPort",
        "HybridCatalogRetrievalPort",
        "QuotationStateRepositoryPort",
        "ReferenceOfferParserPort",
        "SealedEpochBundleBlobStorePort",
        "StructuredSemanticSlotLifterPort",
        "SupplyBlobVaultPort",
        "SupplyCohortBarrierRepositoryPort",
        "SupplyCompilerRepositoryPort",
        "SupplyCoordinateExtractorPort",
        "SupplyCorpusTriagePort",
        "SupplyDiscoveryRepositoryPort",
        "SupplyHybridRetrievalPort",
        "SupplyIntakeRepositoryPort",
        "SupplyLifecycleGovernanceRepositoryPort",
        "SupplyMacroOrchestratorPort",
        "SupplyModelSlotRouterPort",
        "SupplyOpticalExtractionRepositoryPort",
        "SupplyOutputTemplateRepositoryPort",
        "SupplySafetyCriticPort",
        "SupplySliceExtractorPort",
        "SupplySliceGuildRunnerPort",
        "SupplyTriageRepositoryPort",
        "SupplyVisionSpecialistPort",
        "TechnicalProposalExporterPort",
        "WormGovernanceNotaryPort",
        "ZeroHistoryFamilyCruciblePort",
    }
)

FORBIDDEN_PG_CRUD_REPOSITORY_PORTS: frozenset[str] = frozenset(
    {
        "CatalogCompilerRepositoryPort",
        "CatalogIngestionRepositoryPort",
        "CatalogStudioRepositoryPort",
        "CohortBarrierRepositoryPort",
        "CorpusTriageRepositoryPort",
        "EpochReleaseRepositoryPort",
        "FinOpsTelemetryPort",
        "GovernanceWormNotaryPort",
        "GuildCheckpointRepositoryPort",
        "OpticalExtractionRepositoryPort",
        "PlatformFencedJobQueuePort",
        "PrecedentCanaryRepositoryPort",
        "ProposalTemplateRepositoryPort",
        "SafetyCompilerRepositoryPort",
        "SourceDiscoveryRepositoryPort",
        "TenantGovernanceRepositoryPort",
        "TokenRevocationRepositoryPort",
        "ZeroHistoryCrucibleRunnerPort",
    }
)

CANONICAL_AUTH_TRANSPORT_CREDENTIAL_CACHE_PATH: str = (
    "src/adapters/driven/blob_vault/azure_blob_vault_adapter.py"
)
CANONICAL_AUTH_TRANSPORT_CREDENTIAL_CACHE_SYMBOLS: frozenset[str] = frozenset(
    {
        "_cached_udk",
        "_cached_udk_refresh_after",
    }
)
CANONICAL_TIER2_BUILTIN_TEMPLATE_CACHE_PATH: str = (
    "src/adapters/driven/proposal_renderer/canonical_template_pack_builder.py"
)
CANONICAL_TIER2_BUILTIN_TEMPLATE_CACHE_SYMBOL: str = "_CACHED_TIER2_PACK_BYTES"
CANONICAL_TIER2_BUILTIN_TEMPLATE_CLEAR_METHOD: str = "clear_tier2_template_pack_cache"
CANONICAL_BUNDLE_ARCHIVE_ADAPTER_PATH: str = (
    "src/adapters/driven/cartridge_store/bundle_archive_adapter.py"
)
CANONICAL_CONNECTOR_BRIDGE_PORT_NAME: str = "ExternalSourceDiscoveryPort"
CANONICAL_CONNECTOR_BRIDGE_PREFIX: str = "src/adapters/driving/connectors/"

CANONICAL_LOCKED_LEGACY_SPA_FILENAMES: frozenset[str] = frozenset(
    {
        "ClusterDClosureAndWarmRingPanel.tsx",
        "Screen5ADiscoveryTray.tsx",
        "Screen5ASourceDropDrawer.tsx",
        "Screen5ATriageStudio.tsx",
        "Screen5BCompilerShell.tsx",
        "Screen5BStationeryStudio.tsx",
    }
)

SEALED_SQL_STAGE_W_ALLOWED_PATHS: frozenset[str] = frozenset(
    {
        "src/core/contexts/catalog_stewardship/ingestion/source_ingestion_contracts.py",
        "src/core/contexts/catalog_stewardship/studio_curation/tenant_policy_plane.py",
    }
)

SEALED_SQL_STAGE_W_CHECK_LITERALS: frozenset[str] = frozenset(
    {
        "ADMITTED_TO_STAGE_W1",
        "STAGE_W2_OPENXML_TEMPLATE_FASTPATH_ZERO_OCR",
        "STAGE_W4_OPTICAL_AND_METROLOGY",
        "STAGE_W4_PDF_LAYOUT_AND_TRIAGE",
        "STAGE_W5_CORPUS_TRIAGE_LEXICON",
        "STAGE_W5_STATUTORY_CERT_WITH_SAFETY_COUNTERSIGN",
        "STAGE_W6_NORMATIVE_SEED_SAFETY_RATIFICATION",
    }
)

SUPPLY_WAVE1_HB02_SYMBOL_REGEX: str = (
    r"(?:^BC\d|Cluster[ABCD]|Screen\d+|Stage\d+(?:Partial|Po)|Mode\d+Tenant|"
    r"onboard_mode\d+|StageW\d+|NullCommercialV\d+|QDs\d+|Q_?DS_?\d*|"
    r"(?:^|_)q_?ds(?:_|\d|$)|(?:^|_)CAP_?\d+|(?:^|_)cap_?\d+|D1[AB]|"
    r"(?:^|_)d_?1[ab](?:_|$)|AgentD\d+|StageS?\d+|(?:^|_)stage_?s?\d+(?:_|$)|"
    r"(?:^|_)phase_?\d+(?:_|$)|Phase\d+|QSs\d+|Mode5[ABC])"
)

SUPPLY_WAVE3_FINAL_HB02_SYMBOL_REGEX: str = (
    r"(?:^BC\d|Cluster[ABCD]|Screen\d+|Stage\d+(?:Partial|Po)|Mode\d+Tenant|"
    r"onboard_mode\d+|StageW\d+|NullCommercialV\d+|QDs\d+|Q_?DS_?\d*|"
    r"(?:^|_)q_?ds(?:_|\d|$)|(?:^|_)CAP_?\d+|(?:^|_)cap_?\d+|D1[AB]|"
    r"(?:^|_)d_?1[ab](?:_|$)|AgentD\d+|StageS?\d+|(?:^|_)stage_?s?\d+(?:_|$)|"
    r"(?:^|_)phase_?\d+(?:_|$)|Phase\d+|QSs\d+|Mode5[ABC]|Q_?SS_?\d*|MODE_5[ABC])"
)

SUPPLY_SCOPED_BIND_ONCE_SURFACE_REGEX: str = (
    r"(?:QSs\d+|Q_?SS_?\d+|MODE_5[A-Z]|Mode5[A-Z]|MANUAL_DESK_5C|"
    r"get_cluster_c|triage[-_]w5|backfill-and-promote-e2|screen2-sandbox|"
    r"stage_w\d+|Screen5[A-Z]|Cluster[CD])"
)


class SwappablePortNamingErrorCode(StrEnum):
    """Closed machine-readable error taxonomy for Q-SS-59 Ring-0 contract validation."""

    INVALID_TYPE_OR_BOOL_COERCION = "INVALID_TYPE_OR_BOOL_COERCION"
    INTEGER_OUT_OF_PG_BIGINT_RANGE = "INTEGER_OUT_OF_PG_BIGINT_RANGE"
    CONTROL_OR_NON_ASCII_CHAR_FORBIDDEN = "CONTROL_OR_NON_ASCII_CHAR_FORBIDDEN"
    INVALID_POSIX_RELPATH = "INVALID_POSIX_RELPATH"
    INVALID_SHA256_DIGEST = "INVALID_SHA256_DIGEST"
    INVALID_EPOCH_TAG = "INVALID_EPOCH_TAG"
    UNKNOWN_ENUM_MEMBER = "UNKNOWN_ENUM_MEMBER"
    ALIAS_PORT_REGISTRATION_FORBIDDEN = "ALIAS_PORT_REGISTRATION_FORBIDDEN"
    PG_CRUD_REPO_REGISTRATION_FORBIDDEN = "PG_CRUD_REPO_REGISTRATION_FORBIDDEN"
    SWAPPABLE_PORT_COUNT_MISMATCH = "SWAPPABLE_PORT_COUNT_MISMATCH"
    SWAPPABLE_PORT_SLOT_OR_ORDER_DRIFT = "SWAPPABLE_PORT_SLOT_OR_ORDER_DRIFT"
    ADAPTER_PATH_LAYER_FORBIDDEN = "ADAPTER_PATH_LAYER_FORBIDDEN"
    UNREGISTERED_ADAPTER_CACHE_FORBIDDEN = "UNREGISTERED_ADAPTER_CACHE_FORBIDDEN"
    MISSING_CLEAR_CACHE_METHOD = "MISSING_CLEAR_CACHE_METHOD"
    CACHE_ERASE_EQUIVALENCE_DRIFT = "CACHE_ERASE_EQUIVALENCE_DRIFT"
    UNLAWFUL_AUTH_CACHE_MISCLASSIFICATION = "UNLAWFUL_AUTH_CACHE_MISCLASSIFICATION"
    SUPPLY_HB02_COORDINATE_LEAK = "SUPPLY_HB02_COORDINATE_LEAK"
    LEGACY_SPA_LOCK_BREACH = "LEGACY_SPA_LOCK_BREACH"
    SEALED_SQL_LITERAL_FALSE_POSITIVE = "SEALED_SQL_LITERAL_FALSE_POSITIVE"
    MANIFEST_HANDOFF_STAGE_VIOLATION = "MANIFEST_HANDOFF_STAGE_VIOLATION"
    STALE_HB04_LEASE_OR_ALLOWLIST = "STALE_HB04_LEASE_OR_ALLOWLIST"
    REGEX_COMPILATION_FAILED = "REGEX_COMPILATION_FAILED"
    CONTRADICTORY_VERDICT_STATE = "CONTRADICTORY_VERDICT_STATE"


class SupplySwappableNamingError(ValueError):
    """Base domain exception wrapping all Ring-0 validation failures with typed error codes."""

    def __init__(self, error_code: SwappablePortNamingErrorCode, detail: str) -> None:
        if not isinstance(error_code, SwappablePortNamingErrorCode) or error_code not in ALL_ERROR_CODES:
            raise SupplySwappableNamingError(
                SwappablePortNamingErrorCode.UNKNOWN_ENUM_MEMBER,
                "error_code must be exact SwappablePortNamingErrorCode member",
            )
        if (
            not isinstance(detail, str)
            or not detail
            or detail != detail.strip()
            or not detail.isascii()
            or _FORBIDDEN_CONTROL_OR_UNICODE_WS_RE.search(detail) is not None
        ):
            raise SupplySwappableNamingError(
                SwappablePortNamingErrorCode.CONTROL_OR_NON_ASCII_CHAR_FORBIDDEN,
                "detail must be non-empty trimmed ASCII str",
            )
        self.error_code = error_code
        self.detail = detail
        super().__init__(f"{error_code.value}:{detail}")


class SwappablePortRegistryError(SupplySwappableNamingError):
    """Raised when swappable_adapter_ports bijection, adapter role, or alias/CRUD guard fails."""


class CacheEraseEquivalenceError(SupplySwappableNamingError):
    """Raised when an adapter cache violates Cache-Erase Equivalence or PG-repo cache deletion."""


class SupplyHb02RatchetError(SupplySwappableNamingError):
    """Raised when hb02 ratchet staging, Supply Bind-Once scanning, or manifest handoff fails."""


class SwappablePortAdapterRoleKind(StrEnum):
    """Distinguishes standard driven adapters from the sole locked ExternalSourceDiscoveryPort connector bridge."""

    DRIVEN_ADAPTER = "DRIVEN_ADAPTER"
    CONNECTOR_BRIDGE = "CONNECTOR_BRIDGE"


class SwappablePortSubstrateTier(StrEnum):
    """Deployment evolution tiers matching Stages 1..4 without numeric coordinate tokens."""

    TIER_ONE_LOCAL_DOCKER = "TIER_ONE_LOCAL_DOCKER"
    TIER_TWO_CLOUD_NATIVE_PG = "TIER_TWO_CLOUD_NATIVE_PG"
    TIER_THREE_ENTERPRISE_DEDICATED = "TIER_THREE_ENTERPRISE_DEDICATED"
    TIER_FOUR_MULTI_REGION_FEDERATED = "TIER_FOUR_MULTI_REGION_FEDERATED"


class CacheEraseDispositionKind(StrEnum):
    """Total 4-way partition of every adapter cache under INV-EP-01 Cache-Erase Equivalence."""

    STATELESS_NO_CACHE = "STATELESS_NO_CACHE"
    REGISTERED_CLEARABLE_CACHE = "REGISTERED_CLEARABLE_CACHE"
    AUTH_TRANSPORT_CREDENTIAL_CACHE = "AUTH_TRANSPORT_CREDENTIAL_CACHE"
    MANDATORY_DELETE_PG_REPO_CACHE = "MANDATORY_DELETE_PG_REPO_CACHE"


class SupplyHb02RatchetStage(StrEnum):
    """Two-stage Wave-1-safe Supply meta-coordinate tightening lifecycle closing SLM-75."""

    WAVE_ONE_PRE_CLEANUP = "WAVE_ONE_PRE_CLEANUP"
    WAVE_THREE_FINAL_CLOSED = "WAVE_THREE_FINAL_CLOSED"


class SupplyHb02ScanSurfaceKind(StrEnum):
    """Supply AST, route, CLI, and net-new SPA surfaces invisible to hb02 L1592."""

    ENUM_MEMBER_ASSIGN = "ENUM_MEMBER_ASSIGN"
    MODULE_OR_CLASS_ALIAS_ASSIGN = "MODULE_OR_CLASS_ALIAS_ASSIGN"
    ERROR_CODE_STRING = "ERROR_CODE_STRING"
    CLI_FLAG_STRING = "CLI_FLAG_STRING"
    FASTAPI_ROUTE_PATH = "FASTAPI_ROUTE_PATH"
    NET_NEW_SPA_FILENAME = "NET_NEW_SPA_FILENAME"


class ManifestHandoffStageKind(StrEnum):
    """Authorized sequential Wave-1 (SW-0) to Wave-3 (SW-6) manifest handoff stages."""

    SW0_WAVE_ONE_FOUNDATION_FREEZE = "SW0_WAVE_ONE_FOUNDATION_FREEZE"
    SW6_WAVE_THREE_FINAL_EPOCH_SEAL = "SW6_WAVE_THREE_FINAL_EPOCH_SEAL"


ALL_ERROR_CODES: frozenset[SwappablePortNamingErrorCode] = frozenset(SwappablePortNamingErrorCode)
ALL_ADAPTER_ROLE_KINDS: frozenset[SwappablePortAdapterRoleKind] = frozenset(SwappablePortAdapterRoleKind)
ALL_SUBSTRATE_TIERS: frozenset[SwappablePortSubstrateTier] = frozenset(SwappablePortSubstrateTier)
ALL_CACHE_DISPOSITIONS: frozenset[CacheEraseDispositionKind] = frozenset(CacheEraseDispositionKind)
ALL_RATCHET_STAGES: frozenset[SupplyHb02RatchetStage] = frozenset(SupplyHb02RatchetStage)
ALL_SCAN_SURFACES: frozenset[SupplyHb02ScanSurfaceKind] = frozenset(SupplyHb02ScanSurfaceKind)
ALL_HANDOFF_STAGES: frozenset[ManifestHandoffStageKind] = frozenset(ManifestHandoffStageKind)

_EnumT = TypeVar("_EnumT", bound=StrEnum)


def _require_strict_int(
    value: object,
    *,
    field_name: str,
    min_value: int = 0,
    max_value: int = PG_BIGINT_MAX,
    err_cls: type[SupplySwappableNamingError] = SupplySwappableNamingError,
) -> int:
    if not isinstance(value, int) or isinstance(value, bool):
        raise err_cls(
            SwappablePortNamingErrorCode.INVALID_TYPE_OR_BOOL_COERCION,
            f"{field_name} must be strict int (not bool)",
        )
    if value < min_value or value > max_value:
        raise err_cls(
            SwappablePortNamingErrorCode.INTEGER_OUT_OF_PG_BIGINT_RANGE,
            f"{field_name}={value} outside [{min_value}, {max_value}]",
        )
    return value


def _require_strict_bool(
    value: object,
    *,
    field_name: str,
    err_cls: type[SupplySwappableNamingError] = SupplySwappableNamingError,
) -> bool:
    if not isinstance(value, bool):
        raise err_cls(
            SwappablePortNamingErrorCode.INVALID_TYPE_OR_BOOL_COERCION,
            f"{field_name} must be strict bool",
        )
    return value


def _require_enum(
    value: object,
    enum_cls: type[_EnumT],
    allowed: frozenset[_EnumT],
    *,
    field_name: str,
    err_cls: type[SupplySwappableNamingError] = SupplySwappableNamingError,
) -> _EnumT:
    if not isinstance(value, enum_cls) or value not in allowed:
        raise err_cls(
            SwappablePortNamingErrorCode.UNKNOWN_ENUM_MEMBER,
            f"{field_name} must be exact {enum_cls.__name__} member",
        )
    return value


def _require_clean_str(
    value: object,
    *,
    field_name: str,
    max_len: int = 512,
    err_cls: type[SupplySwappableNamingError] = SupplySwappableNamingError,
) -> str:
    if not isinstance(value, str):
        raise err_cls(
            SwappablePortNamingErrorCode.INVALID_TYPE_OR_BOOL_COERCION,
            f"{field_name} must be str",
        )
    if not value or value != value.strip() or len(value) > max_len:
        raise err_cls(
            SwappablePortNamingErrorCode.CONTROL_OR_NON_ASCII_CHAR_FORBIDDEN,
            f"{field_name} must be non-empty trimmed ASCII str <= {max_len} chars",
        )
    if not value.isascii() or _FORBIDDEN_CONTROL_OR_UNICODE_WS_RE.search(value) is not None:
        raise err_cls(
            SwappablePortNamingErrorCode.CONTROL_OR_NON_ASCII_CHAR_FORBIDDEN,
            f"{field_name} contains forbidden control, non-ASCII, or unicode whitespace char",
        )
    return value


def _require_posix_relpath(
    value: object,
    *,
    field_name: str,
    err_cls: type[SupplySwappableNamingError] = SupplySwappableNamingError,
) -> str:
    clean = _require_clean_str(value, field_name=field_name, max_len=240, err_cls=err_cls)
    segments = clean.split("/")
    if (
        "\\" in clean
        or ".." in clean
        or clean.startswith("/")
        or clean.endswith("/")
        or "//" in clean
        or any(seg in {"", ".", ".."} for seg in segments)
        or _POSIX_RELPATH_RE.fullmatch(clean) is None
    ):
        raise err_cls(
            SwappablePortNamingErrorCode.INVALID_POSIX_RELPATH,
            f"{field_name}={clean!r} is not a clean POSIX relpath",
        )
    return clean


def _require_compiled_regex(
    value: object,
    *,
    field_name: str,
    max_len: int = 1024,
    err_cls: type[SupplySwappableNamingError] = SupplyHb02RatchetError,
) -> str:
    clean = _require_clean_str(value, field_name=field_name, max_len=max_len, err_cls=err_cls)
    try:
        re.compile(clean, re.ASCII)
    except re.error as exc:
        raise err_cls(
            SwappablePortNamingErrorCode.REGEX_COMPILATION_FAILED,
            f"{field_name} failed regex compilation: {exc}",
        ) from exc
    return clean


def _require_sha256_hex(
    value: object,
    *,
    field_name: str,
    err_cls: type[SupplySwappableNamingError] = CacheEraseEquivalenceError,
) -> str:
    clean = _require_clean_str(value, field_name=field_name, max_len=64, err_cls=err_cls)
    if _SHA256_HEX_RE.fullmatch(clean) is None:
        raise err_cls(
            SwappablePortNamingErrorCode.INVALID_SHA256_DIGEST,
            f"{field_name} must be lowercase 64-hex SHA-256",
        )
    return clean


def _require_epoch_tag(
    value: object,
    *,
    field_name: str,
    err_cls: type[SupplySwappableNamingError] = SupplyHb02RatchetError,
) -> str:
    clean = _require_clean_str(value, field_name=field_name, max_len=16, err_cls=err_cls)
    if _EPOCH_TAG_RE.fullmatch(clean) is None:
        raise err_cls(
            SwappablePortNamingErrorCode.INVALID_EPOCH_TAG,
            f"{field_name}={clean!r} must match epoch_NNNN",
        )
    return clean


def _require_str_tuple(
    value: object,
    *,
    field_name: str,
    allow_empty: bool = True,
    max_item_len: int = 512,
    err_cls: type[SupplySwappableNamingError] = SupplySwappableNamingError,
) -> tuple[str, ...]:
    if not isinstance(value, tuple):
        raise err_cls(
            SwappablePortNamingErrorCode.INVALID_TYPE_OR_BOOL_COERCION,
            f"{field_name} must be tuple[str, ...]",
        )
    if not allow_empty and len(value) == 0:
        raise err_cls(
            SwappablePortNamingErrorCode.INVALID_TYPE_OR_BOOL_COERCION,
            f"{field_name} must be non-empty tuple",
        )
    for idx, item in enumerate(value):
        _require_clean_str(
            item,
            field_name=f"{field_name}[{idx}]",
            max_len=max_item_len,
            err_cls=err_cls,
        )
    return value


def _require_port_identifier(
    value: object,
    *,
    field_name: str,
    err_cls: type[SupplySwappableNamingError] = SwappablePortRegistryError,
) -> str:
    clean = _require_clean_str(value, field_name=field_name, max_len=100, err_cls=err_cls)
    if _PORT_IDENTIFIER_RE.fullmatch(clean) is None:
        raise err_cls(
            SwappablePortNamingErrorCode.SWAPPABLE_PORT_SLOT_OR_ORDER_DRIFT,
            f"{field_name}={clean!r} must be PascalCase ending in 'Port'",
        )
    return clean


@dataclass(frozen=True, slots=True)
class SwappablePortBindingSpec:
    """Declarative binding for one of the 28 canonical swappable_adapter_ports (#01..#28)."""

    slot_index: int
    port_protocol_name: str
    port_module_path: str
    adapter_role_kind: SwappablePortAdapterRoleKind
    default_adapter_class_path: str
    enterprise_adapter_class_paths: tuple[str, ...]
    behavioral_fake_module_path: str
    default_substrate_tier: SwappablePortSubstrateTier
    enterprise_substrate_tier: SwappablePortSubstrateTier
    cache_disposition: CacheEraseDispositionKind
    clear_cache_method_name: str | None = None
    single_mode_substrate_required: bool = True
    is_new_protocol_in_sw0: bool = False

    def __post_init__(self) -> None:
        slot = _require_strict_int(
            self.slot_index,
            field_name="slot_index",
            min_value=1,
            max_value=CANONICAL_SWAPPABLE_PORT_COUNT,
            err_cls=SwappablePortRegistryError,
        )
        port_name = _require_port_identifier(
            self.port_protocol_name,
            field_name="port_protocol_name",
            err_cls=SwappablePortRegistryError,
        )
        if port_name in FORBIDDEN_ALIAS_PORT_NAMES:
            raise SwappablePortRegistryError(
                SwappablePortNamingErrorCode.ALIAS_PORT_REGISTRATION_FORBIDDEN,
                f"{port_name} is a compatibility alias, never register aliases",
            )
        if port_name in FORBIDDEN_PG_CRUD_REPOSITORY_PORTS:
            raise SwappablePortRegistryError(
                SwappablePortNamingErrorCode.PG_CRUD_REPO_REGISTRATION_FORBIDDEN,
                f"{port_name} is a PG16 repository/ledger port, never swappable",
            )
        expected_port = CANONICAL_SWAPPABLE_ADAPTER_PORTS_28[slot - 1]
        if port_name != expected_port:
            raise SwappablePortRegistryError(
                SwappablePortNamingErrorCode.SWAPPABLE_PORT_SLOT_OR_ORDER_DRIFT,
                f"slot #{slot:02d} requires {expected_port}, got {port_name}",
            )
        port_mod = _require_posix_relpath(
            self.port_module_path,
            field_name="port_module_path",
            err_cls=SwappablePortRegistryError,
        )
        if not port_mod.startswith("src/core/ports/driven/") or not port_mod.endswith(".py"):
            raise SwappablePortRegistryError(
                SwappablePortNamingErrorCode.ADAPTER_PATH_LAYER_FORBIDDEN,
                f"port_module_path must live under src/core/ports/driven/*.py: {port_mod}",
            )
        role = _require_enum(
            self.adapter_role_kind,
            SwappablePortAdapterRoleKind,
            ALL_ADAPTER_ROLE_KINDS,
            field_name="adapter_role_kind",
            err_cls=SwappablePortRegistryError,
        )
        default_adapter = _require_posix_relpath(
            self.default_adapter_class_path,
            field_name="default_adapter_class_path",
            err_cls=SwappablePortRegistryError,
        )
        if not default_adapter.endswith(".py"):
            raise SwappablePortRegistryError(
                SwappablePortNamingErrorCode.ADAPTER_PATH_LAYER_FORBIDDEN,
                f"default_adapter_class_path must be a .py module path: {default_adapter}",
            )
        if role == SwappablePortAdapterRoleKind.DRIVEN_ADAPTER:
            if port_name == CANONICAL_CONNECTOR_BRIDGE_PORT_NAME:
                raise SwappablePortRegistryError(
                    SwappablePortNamingErrorCode.ADAPTER_PATH_LAYER_FORBIDDEN,
                    f"{CANONICAL_CONNECTOR_BRIDGE_PORT_NAME} requires adapter_role_kind=CONNECTOR_BRIDGE",
                )
            if not default_adapter.startswith("src/adapters/driven/"):
                raise SwappablePortRegistryError(
                    SwappablePortNamingErrorCode.ADAPTER_PATH_LAYER_FORBIDDEN,
                    f"DRIVEN_ADAPTER must live under src/adapters/driven/: {default_adapter}",
                )
        elif role == SwappablePortAdapterRoleKind.CONNECTOR_BRIDGE:
            if port_name != CANONICAL_CONNECTOR_BRIDGE_PORT_NAME:
                raise SwappablePortRegistryError(
                    SwappablePortNamingErrorCode.ADAPTER_PATH_LAYER_FORBIDDEN,
                    f"CONNECTOR_BRIDGE reserved strictly for {CANONICAL_CONNECTOR_BRIDGE_PORT_NAME}",
                )
            if not default_adapter.startswith(CANONICAL_CONNECTOR_BRIDGE_PREFIX):
                raise SwappablePortRegistryError(
                    SwappablePortNamingErrorCode.ADAPTER_PATH_LAYER_FORBIDDEN,
                    f"CONNECTOR_BRIDGE must live under {CANONICAL_CONNECTOR_BRIDGE_PREFIX}",
                )
        else:
            raise SwappablePortRegistryError(
                SwappablePortNamingErrorCode.UNKNOWN_ENUM_MEMBER,
                f"unhandled adapter_role_kind={role!r}",
            )
        ent_paths = _require_str_tuple(
            self.enterprise_adapter_class_paths,
            field_name="enterprise_adapter_class_paths",
            allow_empty=False,
            max_item_len=240,
            err_cls=SwappablePortRegistryError,
        )
        seen_ent: set[str] = set()
        for idx, ent_path in enumerate(ent_paths):
            norm_ent = _require_posix_relpath(
                ent_path,
                field_name=f"enterprise_adapter_class_paths[{idx}]",
                err_cls=SwappablePortRegistryError,
            )
            if not norm_ent.endswith(".py"):
                raise SwappablePortRegistryError(
                    SwappablePortNamingErrorCode.ADAPTER_PATH_LAYER_FORBIDDEN,
                    f"enterprise_adapter_class_paths[{idx}] must end with .py: {norm_ent}",
                )
            if norm_ent in seen_ent:
                raise SwappablePortRegistryError(
                    SwappablePortNamingErrorCode.SWAPPABLE_PORT_SLOT_OR_ORDER_DRIFT,
                    f"duplicate enterprise_adapter_class_paths entry: {norm_ent}",
                )
            seen_ent.add(norm_ent)
            allowed_prefix = (
                CANONICAL_CONNECTOR_BRIDGE_PREFIX
                if role == SwappablePortAdapterRoleKind.CONNECTOR_BRIDGE
                else "src/adapters/driven/"
            )
            if not norm_ent.startswith(allowed_prefix):
                raise SwappablePortRegistryError(
                    SwappablePortNamingErrorCode.ADAPTER_PATH_LAYER_FORBIDDEN,
                    f"enterprise adapter path must start with {allowed_prefix}: {norm_ent}",
                )
        fake_mod = _require_posix_relpath(
            self.behavioral_fake_module_path,
            field_name="behavioral_fake_module_path",
            err_cls=SwappablePortRegistryError,
        )
        if not fake_mod.startswith("tests/fakes/") or not fake_mod.endswith(".py"):
            raise SwappablePortRegistryError(
                SwappablePortNamingErrorCode.ADAPTER_PATH_LAYER_FORBIDDEN,
                f"behavioral_fake_module_path must live under tests/fakes/*.py: {fake_mod}",
            )
        _require_enum(
            self.default_substrate_tier,
            SwappablePortSubstrateTier,
            ALL_SUBSTRATE_TIERS,
            field_name="default_substrate_tier",
            err_cls=SwappablePortRegistryError,
        )
        _require_enum(
            self.enterprise_substrate_tier,
            SwappablePortSubstrateTier,
            ALL_SUBSTRATE_TIERS,
            field_name="enterprise_substrate_tier",
            err_cls=SwappablePortRegistryError,
        )
        disp = _require_enum(
            self.cache_disposition,
            CacheEraseDispositionKind,
            ALL_CACHE_DISPOSITIONS,
            field_name="cache_disposition",
            err_cls=SwappablePortRegistryError,
        )
        if disp == CacheEraseDispositionKind.MANDATORY_DELETE_PG_REPO_CACHE:
            raise SwappablePortRegistryError(
                SwappablePortNamingErrorCode.PG_CRUD_REPO_REGISTRATION_FORBIDDEN,
                "swappable port binding cannot carry MANDATORY_DELETE_PG_REPO_CACHE",
            )
        if disp == CacheEraseDispositionKind.AUTH_TRANSPORT_CREDENTIAL_CACHE:
            raise SwappablePortRegistryError(
                SwappablePortNamingErrorCode.UNLAWFUL_AUTH_CACHE_MISCLASSIFICATION,
                "AUTH_TRANSPORT_CREDENTIAL_CACHE is exclusively for read-only blob vault UDK",
            )
        if disp == CacheEraseDispositionKind.REGISTERED_CLEARABLE_CACHE:
            if type(self.clear_cache_method_name) is not str or self.clear_cache_method_name != "clear_cache":
                raise SwappablePortRegistryError(
                    SwappablePortNamingErrorCode.MISSING_CLEAR_CACHE_METHOD,
                    "REGISTERED_CLEARABLE_CACHE requires clear_cache_method_name='clear_cache'",
                )
        elif disp == CacheEraseDispositionKind.STATELESS_NO_CACHE:
            if self.clear_cache_method_name is not None:
                if type(self.clear_cache_method_name) is not str or self.clear_cache_method_name != "clear_cache":
                    raise SwappablePortRegistryError(
                        SwappablePortNamingErrorCode.MISSING_CLEAR_CACHE_METHOD,
                        "STATELESS_NO_CACHE allows clear_cache_method_name=None or 'clear_cache' only",
                    )
        else:
            raise SwappablePortRegistryError(
                SwappablePortNamingErrorCode.UNKNOWN_ENUM_MEMBER,
                f"unhandled cache_disposition={disp!r}",
            )
        single_mode = _require_strict_bool(
            self.single_mode_substrate_required,
            field_name="single_mode_substrate_required",
            err_cls=SwappablePortRegistryError,
        )
        if not single_mode:
            raise SwappablePortRegistryError(
                SwappablePortNamingErrorCode.ADAPTER_PATH_LAYER_FORBIDDEN,
                "single_mode_substrate_required must be True (INV-EP-01)",
            )
        is_new_sw0 = _require_strict_bool(
            self.is_new_protocol_in_sw0,
            field_name="is_new_protocol_in_sw0",
            err_cls=SwappablePortRegistryError,
        )
        expected_is_new_sw0 = port_name == "SupplyGlassboxAdvisoryPort"
        if is_new_sw0 != expected_is_new_sw0:
            raise SwappablePortRegistryError(
                SwappablePortNamingErrorCode.SWAPPABLE_PORT_SLOT_OR_ORDER_DRIFT,
                f"is_new_protocol_in_sw0 must be {expected_is_new_sw0} for {port_name}",
            )


@dataclass(frozen=True, slots=True)
class SwappablePortRegistryAuditReceipt:
    """Immutable receipt proving exact 16 -> 28 swappable_adapter_ports bijection (INV-SR-04I)."""

    expected_port_count: int
    observed_manifest_port_count: int
    bound_port_count: int
    connector_bridge_ports: tuple[str, ...]
    violations: tuple[str, ...] = ()
    passed: bool = True

    def __post_init__(self) -> None:
        _require_strict_int(
            self.expected_port_count,
            field_name="expected_port_count",
            min_value=1,
            err_cls=SwappablePortRegistryError,
        )
        _require_strict_int(
            self.observed_manifest_port_count,
            field_name="observed_manifest_port_count",
            min_value=0,
            err_cls=SwappablePortRegistryError,
        )
        _require_strict_int(
            self.bound_port_count,
            field_name="bound_port_count",
            min_value=0,
            err_cls=SwappablePortRegistryError,
        )
        bridges = _require_str_tuple(
            self.connector_bridge_ports,
            field_name="connector_bridge_ports",
            err_cls=SwappablePortRegistryError,
        )
        seen_bridges: set[str] = set()
        for idx, bport in enumerate(bridges):
            _require_port_identifier(
                bport,
                field_name=f"connector_bridge_ports[{idx}]",
                err_cls=SwappablePortRegistryError,
            )
            if bport in seen_bridges:
                raise SwappablePortRegistryError(
                    SwappablePortNamingErrorCode.CONTRADICTORY_VERDICT_STATE,
                    f"duplicate connector_bridge_ports entry: {bport}",
                )
            seen_bridges.add(bport)
        _require_str_tuple(
            self.violations,
            field_name="violations",
            err_cls=SwappablePortRegistryError,
        )
        passed_flag = _require_strict_bool(
            self.passed,
            field_name="passed",
            err_cls=SwappablePortRegistryError,
        )
        if passed_flag and (
            len(self.violations) > 0
            or self.expected_port_count != CANONICAL_SWAPPABLE_PORT_COUNT
            or self.observed_manifest_port_count != CANONICAL_SWAPPABLE_PORT_COUNT
            or self.bound_port_count != CANONICAL_SWAPPABLE_PORT_COUNT
            or self.connector_bridge_ports != (CANONICAL_CONNECTOR_BRIDGE_PORT_NAME,)
        ):
            raise SwappablePortRegistryError(
                SwappablePortNamingErrorCode.CONTRADICTORY_VERDICT_STATE,
                "passed=True contradicts canonical 28-port counts, bridge lock, or non-empty violations",
            )
        if not passed_flag and len(self.violations) == 0:
            raise SwappablePortRegistryError(
                SwappablePortNamingErrorCode.CONTRADICTORY_VERDICT_STATE,
                "passed=False requires at least one violation detail",
            )


@dataclass(frozen=True, slots=True)
class CacheEraseAdapterAuditRecord:
    """Immutable Cache-Erase Equivalence audit entry for one in-process adapter cache symbol."""

    adapter_module_path: str
    cache_symbol_name: str
    port_protocol_name: str | None
    disposition: CacheEraseDispositionKind
    is_registered_swappable_port: bool
    exposes_clear_cache: bool
    preserves_legacy_warm_ring_alias: bool
    target_shard: str
    pre_clear_output_sha256: str | None = None
    post_clear_output_sha256: str | None = None

    def __post_init__(self) -> None:
        mod_path = _require_posix_relpath(
            self.adapter_module_path,
            field_name="adapter_module_path",
            err_cls=CacheEraseEquivalenceError,
        )
        if not (
            mod_path.startswith("src/adapters/") or mod_path.startswith("tests/fakes/")
        ) or not mod_path.endswith(".py"):
            raise CacheEraseEquivalenceError(
                SwappablePortNamingErrorCode.ADAPTER_PATH_LAYER_FORBIDDEN,
                f"adapter_module_path must live under src/adapters/ or tests/fakes/: {mod_path}",
            )
        sym = _require_clean_str(
            self.cache_symbol_name,
            field_name="cache_symbol_name",
            max_len=128,
            err_cls=CacheEraseEquivalenceError,
        )
        if _PYTHON_IDENT_RE.fullmatch(sym) is None:
            raise CacheEraseEquivalenceError(
                SwappablePortNamingErrorCode.CONTROL_OR_NON_ASCII_CHAR_FORBIDDEN,
                f"cache_symbol_name={sym!r} must be a valid Python identifier",
            )
        if self.port_protocol_name is not None:
            _require_port_identifier(
                self.port_protocol_name,
                field_name="port_protocol_name",
                err_cls=CacheEraseEquivalenceError,
            )
        disp = _require_enum(
            self.disposition,
            CacheEraseDispositionKind,
            ALL_CACHE_DISPOSITIONS,
            field_name="disposition",
            err_cls=CacheEraseEquivalenceError,
        )
        _require_strict_bool(
            self.is_registered_swappable_port,
            field_name="is_registered_swappable_port",
            err_cls=CacheEraseEquivalenceError,
        )
        _require_strict_bool(
            self.exposes_clear_cache,
            field_name="exposes_clear_cache",
            err_cls=CacheEraseEquivalenceError,
        )
        _require_strict_bool(
            self.preserves_legacy_warm_ring_alias,
            field_name="preserves_legacy_warm_ring_alias",
            err_cls=CacheEraseEquivalenceError,
        )
        shard = _require_clean_str(
            self.target_shard,
            field_name="target_shard",
            max_len=8,
            err_cls=CacheEraseEquivalenceError,
        )
        if _SHARD_TAG_RE.fullmatch(shard) is None:
            raise CacheEraseEquivalenceError(
                SwappablePortNamingErrorCode.CONTROL_OR_NON_ASCII_CHAR_FORBIDDEN,
                f"target_shard={shard!r} must match SW-0..SW-6",
            )
        if self.pre_clear_output_sha256 is not None:
            _require_sha256_hex(
                self.pre_clear_output_sha256,
                field_name="pre_clear_output_sha256",
                err_cls=CacheEraseEquivalenceError,
            )
        if self.post_clear_output_sha256 is not None:
            _require_sha256_hex(
                self.post_clear_output_sha256,
                field_name="post_clear_output_sha256",
                err_cls=CacheEraseEquivalenceError,
            )
        if (self.pre_clear_output_sha256 is None) != (self.post_clear_output_sha256 is None):
            raise CacheEraseEquivalenceError(
                SwappablePortNamingErrorCode.CACHE_ERASE_EQUIVALENCE_DRIFT,
                "pre_clear_output_sha256 and post_clear_output_sha256 must both be present or both None",
            )
        if disp == CacheEraseDispositionKind.AUTH_TRANSPORT_CREDENTIAL_CACHE:
            if (
                mod_path != CANONICAL_AUTH_TRANSPORT_CREDENTIAL_CACHE_PATH
                or sym not in CANONICAL_AUTH_TRANSPORT_CREDENTIAL_CACHE_SYMBOLS
                or self.port_protocol_name is not None
                or self.is_registered_swappable_port
                or self.exposes_clear_cache
                or self.preserves_legacy_warm_ring_alias
            ):
                raise CacheEraseEquivalenceError(
                    SwappablePortNamingErrorCode.UNLAWFUL_AUTH_CACHE_MISCLASSIFICATION,
                    f"AUTH_TRANSPORT_CREDENTIAL_CACHE strictly limited to read-only {CANONICAL_AUTH_TRANSPORT_CREDENTIAL_CACHE_PATH}:_cached_udk* with port=None and flags=False",
                )


@dataclass(frozen=True, slots=True)
class CacheEraseEquivalenceVerdictDto:
    """Immutable verdict summarizing INV-EP-01 Cache-Erase compliance across src/adapters/**."""

    evaluated_cache_count: int
    registered_clearable_count: int
    auth_credential_cache_count: int
    deleted_or_banned_violations: tuple[str, ...] = ()
    equivalence_drift_violations: tuple[str, ...] = ()
    passed: bool = True

    def __post_init__(self) -> None:
        eval_cnt = _require_strict_int(
            self.evaluated_cache_count,
            field_name="evaluated_cache_count",
            min_value=0,
            err_cls=CacheEraseEquivalenceError,
        )
        reg_cnt = _require_strict_int(
            self.registered_clearable_count,
            field_name="registered_clearable_count",
            min_value=0,
            err_cls=CacheEraseEquivalenceError,
        )
        auth_cnt = _require_strict_int(
            self.auth_credential_cache_count,
            field_name="auth_credential_cache_count",
            min_value=0,
            err_cls=CacheEraseEquivalenceError,
        )
        if reg_cnt + auth_cnt > eval_cnt:
            raise CacheEraseEquivalenceError(
                SwappablePortNamingErrorCode.CONTRADICTORY_VERDICT_STATE,
                "registered_clearable_count + auth_credential_cache_count exceeds evaluated_cache_count",
            )
        _require_str_tuple(
            self.deleted_or_banned_violations,
            field_name="deleted_or_banned_violations",
            err_cls=CacheEraseEquivalenceError,
        )
        _require_str_tuple(
            self.equivalence_drift_violations,
            field_name="equivalence_drift_violations",
            err_cls=CacheEraseEquivalenceError,
        )
        passed_flag = _require_strict_bool(
            self.passed,
            field_name="passed",
            err_cls=CacheEraseEquivalenceError,
        )
        has_errors = bool(self.deleted_or_banned_violations or self.equivalence_drift_violations)
        if passed_flag and (has_errors or eval_cnt == 0):
            raise CacheEraseEquivalenceError(
                SwappablePortNamingErrorCode.CONTRADICTORY_VERDICT_STATE,
                "passed=True contradicts zero evaluated caches or non-empty Cache-Erase violations",
            )
        if not passed_flag and not has_errors:
            raise CacheEraseEquivalenceError(
                SwappablePortNamingErrorCode.CONTRADICTORY_VERDICT_STATE,
                "passed=False requires at least one Cache-Erase violation",
            )


@dataclass(frozen=True, slots=True)
class SupplyHb02SurfaceCandidate:
    """Immutable Supply AST, error-code, CLI, route, or SPA surface candidate for INV-SR-04H."""

    source_relpath: str
    surface_kind: SupplyHb02ScanSurfaceKind
    symbol_or_literal: str
    line_number: int
    is_sealed_sql_check_literal: bool = False
    is_locked_legacy_spa_file: bool = False

    def __post_init__(self) -> None:
        _require_posix_relpath(
            self.source_relpath,
            field_name="source_relpath",
            err_cls=SupplyHb02RatchetError,
        )
        _require_enum(
            self.surface_kind,
            SupplyHb02ScanSurfaceKind,
            ALL_SCAN_SURFACES,
            field_name="surface_kind",
            err_cls=SupplyHb02RatchetError,
        )
        _require_clean_str(
            self.symbol_or_literal,
            field_name="symbol_or_literal",
            max_len=256,
            err_cls=SupplyHb02RatchetError,
        )
        _require_strict_int(
            self.line_number,
            field_name="line_number",
            min_value=1,
            err_cls=SupplyHb02RatchetError,
        )
        sealed_flag = _require_strict_bool(
            self.is_sealed_sql_check_literal,
            field_name="is_sealed_sql_check_literal",
            err_cls=SupplyHb02RatchetError,
        )
        spa_flag = _require_strict_bool(
            self.is_locked_legacy_spa_file,
            field_name="is_locked_legacy_spa_file",
            err_cls=SupplyHb02RatchetError,
        )
        if sealed_flag and spa_flag:
            raise SupplyHb02RatchetError(
                SwappablePortNamingErrorCode.CONTRADICTORY_VERDICT_STATE,
                "is_sealed_sql_check_literal and is_locked_legacy_spa_file cannot both be True",
            )


@dataclass(frozen=True, slots=True)
class SupplyHb02AuditReceiptDto:
    """Immutable audit receipt produced by Supply-scoped INV-SR-04H Bind-Once surface scan."""

    ratchet_stage: SupplyHb02RatchetStage
    active_manifest_symbol_regex: str
    scanned_candidate_count: int
    preserved_sealed_sql_count: int
    preserved_legacy_spa_count: int
    violations: tuple[str, ...] = ()
    passed: bool = True

    def __post_init__(self) -> None:
        _require_enum(
            self.ratchet_stage,
            SupplyHb02RatchetStage,
            ALL_RATCHET_STAGES,
            field_name="ratchet_stage",
            err_cls=SupplyHb02RatchetError,
        )
        _require_compiled_regex(
            self.active_manifest_symbol_regex,
            field_name="active_manifest_symbol_regex",
            max_len=1024,
            err_cls=SupplyHb02RatchetError,
        )
        scanned_cnt = _require_strict_int(
            self.scanned_candidate_count,
            field_name="scanned_candidate_count",
            min_value=0,
            err_cls=SupplyHb02RatchetError,
        )
        sealed_cnt = _require_strict_int(
            self.preserved_sealed_sql_count,
            field_name="preserved_sealed_sql_count",
            min_value=0,
            err_cls=SupplyHb02RatchetError,
        )
        spa_cnt = _require_strict_int(
            self.preserved_legacy_spa_count,
            field_name="preserved_legacy_spa_count",
            min_value=0,
            err_cls=SupplyHb02RatchetError,
        )
        if sealed_cnt + spa_cnt > scanned_cnt:
            raise SupplyHb02RatchetError(
                SwappablePortNamingErrorCode.CONTRADICTORY_VERDICT_STATE,
                "preserved_sealed_sql_count + preserved_legacy_spa_count exceeds scanned_candidate_count",
            )
        _require_str_tuple(
            self.violations,
            field_name="violations",
            err_cls=SupplyHb02RatchetError,
        )
        passed_flag = _require_strict_bool(
            self.passed,
            field_name="passed",
            err_cls=SupplyHb02RatchetError,
        )
        if passed_flag and (len(self.violations) > 0 or scanned_cnt == 0):
            raise SupplyHb02RatchetError(
                SwappablePortNamingErrorCode.CONTRADICTORY_VERDICT_STATE,
                "passed=True contradicts zero scanned candidates or non-empty Supply hb02 violations",
            )
        if not passed_flag and len(self.violations) == 0:
            raise SupplyHb02RatchetError(
                SwappablePortNamingErrorCode.CONTRADICTORY_VERDICT_STATE,
                "passed=False requires at least one Supply hb02 violation",
            )


@dataclass(frozen=True, slots=True)
class ManifestHandoffSnapshotDto:
    """Declarative snapshot of architecture_manifest.json, .adlc/manifest.json & hb04 allowlist."""

    handoff_stage: ManifestHandoffStageKind
    swappable_adapter_ports: tuple[str, ...]
    meta_coordinate_symbol_regex: str
    scaffolding_lease_ids: tuple[str, ...]
    reserved_hb04_allowlist_paths: tuple[str, ...]
    sealed_migration_count: int
    epoch_pin: str
    authorized_handoff_paths: tuple[str, ...] = CANONICAL_SW0_TO_SW6_HANDOFF_PATHS

    def __post_init__(self) -> None:
        _require_enum(
            self.handoff_stage,
            ManifestHandoffStageKind,
            ALL_HANDOFF_STAGES,
            field_name="handoff_stage",
            err_cls=SupplyHb02RatchetError,
        )
        ports = _require_str_tuple(
            self.swappable_adapter_ports,
            field_name="swappable_adapter_ports",
            allow_empty=False,
            max_item_len=100,
            err_cls=SupplyHb02RatchetError,
        )
        for idx, pname in enumerate(ports):
            _require_port_identifier(
                pname,
                field_name=f"swappable_adapter_ports[{idx}]",
                err_cls=SupplyHb02RatchetError,
            )
        _require_compiled_regex(
            self.meta_coordinate_symbol_regex,
            field_name="meta_coordinate_symbol_regex",
            max_len=1024,
            err_cls=SupplyHb02RatchetError,
        )
        leases = _require_str_tuple(
            self.scaffolding_lease_ids,
            field_name="scaffolding_lease_ids",
            allow_empty=True,
            max_item_len=80,
            err_cls=SupplyHb02RatchetError,
        )
        for idx, lease_id in enumerate(leases):
            if _LEASE_ID_RE.fullmatch(lease_id) is None:
                raise SupplyHb02RatchetError(
                    SwappablePortNamingErrorCode.STALE_HB04_LEASE_OR_ALLOWLIST,
                    f"scaffolding_lease_ids[{idx}]={lease_id!r} invalid lease id",
                )
        allowlist = _require_str_tuple(
            self.reserved_hb04_allowlist_paths,
            field_name="reserved_hb04_allowlist_paths",
            allow_empty=True,
            max_item_len=240,
            err_cls=SupplyHb02RatchetError,
        )
        for idx, relpath in enumerate(allowlist):
            _require_posix_relpath(
                relpath,
                field_name=f"reserved_hb04_allowlist_paths[{idx}]",
                err_cls=SupplyHb02RatchetError,
            )
        _require_strict_int(
            self.sealed_migration_count,
            field_name="sealed_migration_count",
            min_value=1,
            err_cls=SupplyHb02RatchetError,
        )
        _require_epoch_tag(
            self.epoch_pin,
            field_name="epoch_pin",
            err_cls=SupplyHb02RatchetError,
        )
        handoff_paths = _require_str_tuple(
            self.authorized_handoff_paths,
            field_name="authorized_handoff_paths",
            allow_empty=False,
            max_item_len=240,
            err_cls=SupplyHb02RatchetError,
        )
        seen_handoffs: set[str] = set()
        for idx, hpath in enumerate(handoff_paths):
            norm_hp = _require_posix_relpath(
                hpath,
                field_name=f"authorized_handoff_paths[{idx}]",
                err_cls=SupplyHb02RatchetError,
            )
            if norm_hp in seen_handoffs:
                raise SupplyHb02RatchetError(
                    SwappablePortNamingErrorCode.MANIFEST_HANDOFF_STAGE_VIOLATION,
                    f"duplicate authorized_handoff_paths entry: {norm_hp}",
                )
            seen_handoffs.add(norm_hp)


@dataclass(frozen=True, slots=True)
class ManifestHandoffVerificationReceipt:
    """Immutable receipt verifying sequential SW-0 -> SW-6 manifest handoff integrity (INV-SR-04J)."""

    handoff_stage: ManifestHandoffStageKind
    swappable_port_count: int
    sealed_migration_count: int
    epoch_pin: str
    violations: tuple[str, ...] = ()
    passed: bool = True

    def __post_init__(self) -> None:
        stage = _require_enum(
            self.handoff_stage,
            ManifestHandoffStageKind,
            ALL_HANDOFF_STAGES,
            field_name="handoff_stage",
            err_cls=SupplyHb02RatchetError,
        )
        port_cnt = _require_strict_int(
            self.swappable_port_count,
            field_name="swappable_port_count",
            min_value=0,
            err_cls=SupplyHb02RatchetError,
        )
        mig_cnt = _require_strict_int(
            self.sealed_migration_count,
            field_name="sealed_migration_count",
            min_value=0,
            err_cls=SupplyHb02RatchetError,
        )
        ep = _require_epoch_tag(
            self.epoch_pin,
            field_name="epoch_pin",
            err_cls=SupplyHb02RatchetError,
        )
        _require_str_tuple(
            self.violations,
            field_name="violations",
            err_cls=SupplyHb02RatchetError,
        )
        passed_flag = _require_strict_bool(
            self.passed,
            field_name="passed",
            err_cls=SupplyHb02RatchetError,
        )
        expected_ep = (
            CANONICAL_SW0_EPOCH_PIN
            if stage == ManifestHandoffStageKind.SW0_WAVE_ONE_FOUNDATION_FREEZE
            else CANONICAL_SW6_EPOCH_PIN
        )
        if passed_flag and (
            len(self.violations) > 0
            or port_cnt != CANONICAL_SWAPPABLE_PORT_COUNT
            or mig_cnt != CANONICAL_SW0_SEALED_MIGRATION_COUNT
            or ep != expected_ep
        ):
            raise SupplyHb02RatchetError(
                SwappablePortNamingErrorCode.CONTRADICTORY_VERDICT_STATE,
                "passed=True contradicts canonical 28-port count, 58-migration count, stage epoch, or non-empty violations",
            )
        if not passed_flag and len(self.violations) == 0:
            raise SupplyHb02RatchetError(
                SwappablePortNamingErrorCode.CONTRADICTORY_VERDICT_STATE,
                "passed=False requires at least one manifest handoff violation",
            )


def active_supply_hb02_symbol_regex(ratchet_stage: SupplyHb02RatchetStage) -> str:
    """Returns the exact case-sensitive hb02 manifest regex locked for SW-0 (Wave-1) or SW-6 (Wave-3)."""
    stage = _require_enum(
        ratchet_stage,
        SupplyHb02RatchetStage,
        ALL_RATCHET_STAGES,
        field_name="ratchet_stage",
        err_cls=SupplyHb02RatchetError,
    )
    if stage == SupplyHb02RatchetStage.WAVE_ONE_PRE_CLEANUP:
        return SUPPLY_WAVE1_HB02_SYMBOL_REGEX
    if stage == SupplyHb02RatchetStage.WAVE_THREE_FINAL_CLOSED:
        return SUPPLY_WAVE3_FINAL_HB02_SYMBOL_REGEX
    raise SupplyHb02RatchetError(
        SwappablePortNamingErrorCode.UNKNOWN_ENUM_MEMBER,
        f"unhandled ratchet_stage={stage!r}",
    )


def validate_swappable_port_binding(
    binding: SwappablePortBindingSpec,
) -> SwappablePortBindingSpec:
    """Validates a single swappable-port binding record and enforces canonical port-module bijection."""
    if not isinstance(binding, SwappablePortBindingSpec):
        raise SwappablePortRegistryError(
            SwappablePortNamingErrorCode.INVALID_TYPE_OR_BOOL_COERCION,
            "binding must be SwappablePortBindingSpec",
        )
    expected_module = dict(CANONICAL_PORT_MODULE_BY_PROTOCOL_28).get(binding.port_protocol_name)
    if expected_module is None or binding.port_module_path != expected_module:
        raise SwappablePortRegistryError(
            SwappablePortNamingErrorCode.ADAPTER_PATH_LAYER_FORBIDDEN,
            f"{binding.port_protocol_name} must resolve to {expected_module}, got {binding.port_module_path}",
        )
    return binding


def evaluate_swappable_port_registry(
    *,
    manifest_ports: tuple[str, ...],
    bindings: tuple[SwappablePortBindingSpec, ...],
    known_driven_protocol_names: frozenset[str],
) -> SwappablePortRegistryAuditReceipt:
    """Verifies exact 16 -> 28 bijection, 0 aliases, 0 PG CRUD repos, and 100% Protocol resolution."""
    _require_str_tuple(
        manifest_ports,
        field_name="manifest_ports",
        allow_empty=False,
        max_item_len=100,
        err_cls=SwappablePortRegistryError,
    )
    if not isinstance(bindings, tuple):
        raise SwappablePortRegistryError(
            SwappablePortNamingErrorCode.INVALID_TYPE_OR_BOOL_COERCION,
            "bindings must be tuple[SwappablePortBindingSpec, ...]",
        )
    for idx, b in enumerate(bindings):
        if not isinstance(b, SwappablePortBindingSpec):
            raise SwappablePortRegistryError(
                SwappablePortNamingErrorCode.INVALID_TYPE_OR_BOOL_COERCION,
                f"bindings[{idx}] must be SwappablePortBindingSpec",
            )
    if not isinstance(known_driven_protocol_names, frozenset):
        raise SwappablePortRegistryError(
            SwappablePortNamingErrorCode.INVALID_TYPE_OR_BOOL_COERCION,
            "known_driven_protocol_names must be frozenset[str]",
        )
    for kname in known_driven_protocol_names:
        _require_clean_str(
            kname,
            field_name="known_driven_protocol_names",
            max_len=100,
            err_cls=SwappablePortRegistryError,
        )

    violations: list[str] = []
    if len(manifest_ports) != CANONICAL_SWAPPABLE_PORT_COUNT:
        violations.append(
            f"SWAPPABLE_PORT_COUNT_MISMATCH:expected={CANONICAL_SWAPPABLE_PORT_COUNT}:got={len(manifest_ports)}"
        )

    seen_manifest: set[str] = set()
    for idx, pname in enumerate(manifest_ports, start=1):
        if pname in seen_manifest:
            violations.append(f"DUPLICATE_MANIFEST_PORT:{pname}")
        seen_manifest.add(pname)
        if pname in FORBIDDEN_ALIAS_PORT_NAMES:
            violations.append(f"ALIAS_PORT_FORBIDDEN:{pname}")
        if pname in FORBIDDEN_PG_CRUD_REPOSITORY_PORTS:
            violations.append(f"PG_CRUD_REPO_FORBIDDEN:{pname}")
        if pname not in known_driven_protocol_names:
            violations.append(f"UNRESOLVED_DRIVEN_PROTOCOL:{pname}")
        if idx <= CANONICAL_SWAPPABLE_PORT_COUNT:
            expected_name = CANONICAL_SWAPPABLE_ADAPTER_PORTS_28[idx - 1]
            if pname != expected_name:
                violations.append(
                    f"SLOT_ORDER_MISMATCH:slot={idx:02d}:expected={expected_name}:got={pname}"
                )

    seen_binding_slots: set[int] = set()
    seen_binding_ports: set[str] = set()
    bridge_ports: set[str] = set()
    for binding in bindings:
        validate_swappable_port_binding(binding)
        if binding.slot_index in seen_binding_slots:
            violations.append(f"DUPLICATE_BINDING_SLOT:{binding.slot_index:02d}")
        seen_binding_slots.add(binding.slot_index)
        if binding.port_protocol_name in seen_binding_ports:
            violations.append(f"DUPLICATE_BINDING_PORT:{binding.port_protocol_name}")
        seen_binding_ports.add(binding.port_protocol_name)
        if binding.adapter_role_kind == SwappablePortAdapterRoleKind.CONNECTOR_BRIDGE:
            bridge_ports.add(binding.port_protocol_name)

    missing_bindings = sorted(set(CANONICAL_SWAPPABLE_ADAPTER_PORTS_28) - seen_binding_ports)
    for missing in missing_bindings:
        violations.append(f"MISSING_BINDING_FOR_PORT:{missing}")

    ordered_bridges = tuple(sorted(bridge_ports))
    if ordered_bridges != (CANONICAL_CONNECTOR_BRIDGE_PORT_NAME,):
        violations.append(f"CONNECTOR_BRIDGE_LOCK_MISMATCH:{','.join(ordered_bridges) or 'NONE'}")

    ordered_violations = tuple(sorted(violations))
    return SwappablePortRegistryAuditReceipt(
        expected_port_count=CANONICAL_SWAPPABLE_PORT_COUNT,
        observed_manifest_port_count=len(manifest_ports),
        bound_port_count=len(seen_binding_ports),
        connector_bridge_ports=ordered_bridges,
        violations=ordered_violations,
        passed=(len(ordered_violations) == 0),
    )


def evaluate_cache_erase_equivalence_audit(
    *,
    records: tuple[CacheEraseAdapterAuditRecord, ...],
    registered_swappable_ports: frozenset[str],
) -> CacheEraseEquivalenceVerdictDto:
    """Enforces INV-EP-01 Cache-Erase Equivalence across all in-process caches in src/adapters/**."""
    if not isinstance(records, tuple) or len(records) == 0:
        raise CacheEraseEquivalenceError(
            SwappablePortNamingErrorCode.INVALID_TYPE_OR_BOOL_COERCION,
            "records must be non-empty tuple[CacheEraseAdapterAuditRecord, ...]",
        )
    for idx, rec in enumerate(records):
        if not isinstance(rec, CacheEraseAdapterAuditRecord):
            raise CacheEraseEquivalenceError(
                SwappablePortNamingErrorCode.INVALID_TYPE_OR_BOOL_COERCION,
                f"records[{idx}] must be CacheEraseAdapterAuditRecord",
            )
    if not isinstance(registered_swappable_ports, frozenset) or len(registered_swappable_ports) == 0:
        raise CacheEraseEquivalenceError(
            SwappablePortNamingErrorCode.INVALID_TYPE_OR_BOOL_COERCION,
            "registered_swappable_ports must be non-empty frozenset[str]",
        )
    canonical_port_set = frozenset(CANONICAL_SWAPPABLE_ADAPTER_PORTS_28)
    for pname in registered_swappable_ports:
        clean_p = _require_port_identifier(
            pname,
            field_name="registered_swappable_ports",
            err_cls=CacheEraseEquivalenceError,
        )
        if clean_p in FORBIDDEN_ALIAS_PORT_NAMES:
            raise CacheEraseEquivalenceError(
                SwappablePortNamingErrorCode.ALIAS_PORT_REGISTRATION_FORBIDDEN,
                f"registered_swappable_ports cannot contain alias {clean_p}",
            )
        if clean_p in FORBIDDEN_PG_CRUD_REPOSITORY_PORTS:
            raise CacheEraseEquivalenceError(
                SwappablePortNamingErrorCode.PG_CRUD_REPO_REGISTRATION_FORBIDDEN,
                f"registered_swappable_ports cannot contain PG CRUD port {clean_p}",
            )
        if clean_p not in canonical_port_set:
            raise CacheEraseEquivalenceError(
                SwappablePortNamingErrorCode.SWAPPABLE_PORT_SLOT_OR_ORDER_DRIFT,
                f"registered_swappable_ports contains non-canonical port {clean_p}",
            )

    banned_violations: list[str] = []
    drift_violations: list[str] = []
    registered_clearable_count = 0
    auth_credential_cache_count = 0

    for rec in records:
        tag = f"{rec.adapter_module_path}:{rec.cache_symbol_name}"
        if rec.disposition == CacheEraseDispositionKind.MANDATORY_DELETE_PG_REPO_CACHE:
            banned_violations.append(f"BANNED_PG_OR_GLOBAL_CACHE_STILL_PRESENT:{tag}")
        elif rec.disposition == CacheEraseDispositionKind.AUTH_TRANSPORT_CREDENTIAL_CACHE:
            auth_credential_cache_count += 1
        elif rec.disposition == CacheEraseDispositionKind.REGISTERED_CLEARABLE_CACHE:
            registered_clearable_count += 1
            is_tier2_builtin = (
                rec.adapter_module_path == CANONICAL_TIER2_BUILTIN_TEMPLATE_CACHE_PATH
                and rec.cache_symbol_name == CANONICAL_TIER2_BUILTIN_TEMPLATE_CACHE_SYMBOL
            )
            if not is_tier2_builtin:
                if (
                    not rec.is_registered_swappable_port
                    or rec.port_protocol_name is None
                    or rec.port_protocol_name not in registered_swappable_ports
                ):
                    banned_violations.append(f"UNREGISTERED_ADAPTER_CACHE:{tag}")
            if not rec.exposes_clear_cache:
                if is_tier2_builtin:
                    drift_violations.append(
                        f"MISSING_CLEAR_CACHE:{tag}:{CANONICAL_TIER2_BUILTIN_TEMPLATE_CLEAR_METHOD}"
                    )
                else:
                    drift_violations.append(f"MISSING_CLEAR_CACHE:{tag}")
            if (
                rec.adapter_module_path == CANONICAL_BUNDLE_ARCHIVE_ADAPTER_PATH
                and not rec.preserves_legacy_warm_ring_alias
            ):
                drift_violations.append(
                    f"MISSING_TEST_MODE_A1_WARM_RING_ALIAS:{tag}"
                )
            if rec.pre_clear_output_sha256 is None or rec.post_clear_output_sha256 is None:
                drift_violations.append(f"MISSING_CACHE_ERASE_DIGEST_WITNESS:{tag}")
            elif rec.pre_clear_output_sha256 != rec.post_clear_output_sha256:
                drift_violations.append(
                    f"CACHE_ERASE_DIGEST_MISMATCH:{tag}:{rec.pre_clear_output_sha256}!={rec.post_clear_output_sha256}"
                )
        elif rec.disposition == CacheEraseDispositionKind.STATELESS_NO_CACHE:
            if (
                rec.pre_clear_output_sha256 is not None
                and rec.pre_clear_output_sha256 != rec.post_clear_output_sha256
            ):
                drift_violations.append(f"STATELESS_DIGEST_MISMATCH:{tag}")
        else:
            raise CacheEraseEquivalenceError(
                SwappablePortNamingErrorCode.UNKNOWN_ENUM_MEMBER,
                f"unhandled disposition={rec.disposition!r}",
            )

    ordered_banned = tuple(sorted(banned_violations))
    ordered_drift = tuple(sorted(drift_violations))
    return CacheEraseEquivalenceVerdictDto(
        evaluated_cache_count=len(records),
        registered_clearable_count=registered_clearable_count,
        auth_credential_cache_count=auth_credential_cache_count,
        deleted_or_banned_violations=ordered_banned,
        equivalence_drift_violations=ordered_drift,
        passed=(len(ordered_banned) == 0 and len(ordered_drift) == 0),
    )


def evaluate_supply_hb02_surface_audit(
    *,
    ratchet_stage: SupplyHb02RatchetStage,
    candidates: tuple[SupplyHb02SurfaceCandidate, ...],
) -> SupplyHb02AuditReceiptDto:
    """Evaluates Supply-scoped Enum, Alias, Error-Code, CLI, Route & Net-New SPA surfaces (INV-SR-04H)."""
    stage = _require_enum(
        ratchet_stage,
        SupplyHb02RatchetStage,
        ALL_RATCHET_STAGES,
        field_name="ratchet_stage",
        err_cls=SupplyHb02RatchetError,
    )
    if not isinstance(candidates, tuple) or len(candidates) == 0:
        raise SupplyHb02RatchetError(
            SwappablePortNamingErrorCode.INVALID_TYPE_OR_BOOL_COERCION,
            "candidates must be non-empty tuple[SupplyHb02SurfaceCandidate, ...]",
        )
    for idx, cand in enumerate(candidates):
        if not isinstance(cand, SupplyHb02SurfaceCandidate):
            raise SupplyHb02RatchetError(
                SwappablePortNamingErrorCode.INVALID_TYPE_OR_BOOL_COERCION,
                f"candidates[{idx}] must be SupplyHb02SurfaceCandidate",
            )

    active_manifest_re = active_supply_hb02_symbol_regex(stage)
    try:
        manifest_compiled = re.compile(active_manifest_re, re.ASCII)
        surface_compiled = re.compile(SUPPLY_SCOPED_BIND_ONCE_SURFACE_REGEX, re.ASCII)
    except re.error as exc:
        raise SupplyHb02RatchetError(
            SwappablePortNamingErrorCode.REGEX_COMPILATION_FAILED,
            f"failed to compile Supply hb02 regex: {exc}",
        ) from exc

    preserved_sealed_sql = 0
    preserved_legacy_spa = 0
    violations: list[str] = []

    for cand in candidates:
        if cand.is_sealed_sql_check_literal:
            if (
                cand.surface_kind == SupplyHb02ScanSurfaceKind.ENUM_MEMBER_ASSIGN
                and cand.source_relpath in SEALED_SQL_STAGE_W_ALLOWED_PATHS
                and cand.symbol_or_literal in SEALED_SQL_STAGE_W_CHECK_LITERALS
            ):
                preserved_sealed_sql += 1
                continue
            violations.append(
                f"INVALID_SEALED_SQL_EXEMPTION:{cand.surface_kind.value}:{cand.source_relpath}:{cand.line_number}:{cand.symbol_or_literal}"
            )
            continue

        if cand.surface_kind == SupplyHb02ScanSurfaceKind.NET_NEW_SPA_FILENAME:
            basename = cand.source_relpath.rsplit("/", 1)[-1]
            in_web_root = cand.source_relpath.startswith("web/src/")
            if cand.is_locked_legacy_spa_file:
                if (
                    in_web_root
                    and basename in CANONICAL_LOCKED_LEGACY_SPA_FILENAMES
                    and cand.symbol_or_literal == basename
                ):
                    preserved_legacy_spa += 1
                    continue
                violations.append(
                    f"UNAPPROVED_LEGACY_SPA_EXEMPTION:{cand.source_relpath}:{cand.line_number}:{cand.symbol_or_literal}"
                )
                continue
            if not in_web_root:
                violations.append(
                    f"NON_WEB_ROOT_SPA_SURFACE:{cand.source_relpath}:{cand.line_number}"
                )
                continue
            if (
                surface_compiled.search(basename) is not None
                or manifest_compiled.search(basename) is not None
                or surface_compiled.search(cand.symbol_or_literal) is not None
                or manifest_compiled.search(cand.symbol_or_literal) is not None
            ):
                violations.append(
                    f"NET_NEW_SPA_COORDINATE_LEAK:{cand.source_relpath}:{cand.line_number}:{basename}:{cand.symbol_or_literal}"
                )
            continue

        if cand.is_locked_legacy_spa_file:
            violations.append(
                f"LEGACY_SPA_FLAG_ON_NON_SPA_SURFACE:{cand.source_relpath}:{cand.line_number}"
            )
            continue

        if stage == SupplyHb02RatchetStage.WAVE_ONE_PRE_CLEANUP:
            if manifest_compiled.search(cand.symbol_or_literal) is not None:
                violations.append(
                    f"WAVE1_COORDINATE_LEAK:{cand.surface_kind.value}:{cand.source_relpath}:{cand.line_number}:{cand.symbol_or_literal}"
                )
        elif stage == SupplyHb02RatchetStage.WAVE_THREE_FINAL_CLOSED:
            if (
                manifest_compiled.search(cand.symbol_or_literal) is not None
                or surface_compiled.search(cand.symbol_or_literal) is not None
            ):
                violations.append(
                    f"WAVE3_COORDINATE_LEAK:{cand.surface_kind.value}:{cand.source_relpath}:{cand.line_number}:{cand.symbol_or_literal}"
                )
        else:
            raise SupplyHb02RatchetError(
                SwappablePortNamingErrorCode.UNKNOWN_ENUM_MEMBER,
                f"unhandled stage={stage!r}",
            )

    ordered_violations = tuple(sorted(violations))
    return SupplyHb02AuditReceiptDto(
        ratchet_stage=stage,
        active_manifest_symbol_regex=active_manifest_re,
        scanned_candidate_count=len(candidates),
        preserved_sealed_sql_count=preserved_sealed_sql,
        preserved_legacy_spa_count=preserved_legacy_spa,
        violations=ordered_violations,
        passed=(len(ordered_violations) == 0),
    )


def verify_sequential_manifest_handoff(
    snapshot: ManifestHandoffSnapshotDto,
) -> ManifestHandoffVerificationReceipt:
    """Verifies architecture_manifest.json, .adlc/manifest.json & hb04 allowlist at SW-0 or SW-6 (INV-SR-04J)."""
    if not isinstance(snapshot, ManifestHandoffSnapshotDto):
        raise SupplyHb02RatchetError(
            SwappablePortNamingErrorCode.INVALID_TYPE_OR_BOOL_COERCION,
            "snapshot must be ManifestHandoffSnapshotDto",
        )

    violations: list[str] = []
    if snapshot.swappable_adapter_ports != CANONICAL_SWAPPABLE_ADAPTER_PORTS_28:
        violations.append(
            f"SWAPPABLE_PORTS_28_MISMATCH:count={len(snapshot.swappable_adapter_ports)}"
        )
    if len(snapshot.scaffolding_lease_ids) != 0:
        violations.append(
            f"ACTIVE_SCAFFOLDING_LEASES_FORBIDDEN:{','.join(snapshot.scaffolding_lease_ids)}"
        )
    if len(snapshot.reserved_hb04_allowlist_paths) != 0:
        violations.append(
            f"STALE_HB04_ALLOWLIST_NON_EMPTY:{','.join(snapshot.reserved_hb04_allowlist_paths)}"
        )
    if snapshot.sealed_migration_count != CANONICAL_SW0_SEALED_MIGRATION_COUNT:
        violations.append(
            f"SEALED_MIGRATION_COUNT_MISMATCH:expected={CANONICAL_SW0_SEALED_MIGRATION_COUNT}:got={snapshot.sealed_migration_count}"
        )
    if (
        len(snapshot.authorized_handoff_paths) != len(CANONICAL_SW0_TO_SW6_HANDOFF_PATHS)
        or set(snapshot.authorized_handoff_paths) != set(CANONICAL_SW0_TO_SW6_HANDOFF_PATHS)
    ):
        violations.append("UNAUTHORIZED_MANIFEST_HANDOFF_PATH_SET")

    if snapshot.handoff_stage == ManifestHandoffStageKind.SW0_WAVE_ONE_FOUNDATION_FREEZE:
        if snapshot.meta_coordinate_symbol_regex != SUPPLY_WAVE1_HB02_SYMBOL_REGEX:
            violations.append("SW0_MUST_LOCK_WAVE1_HB02_SYMBOL_REGEX")
        if snapshot.epoch_pin != CANONICAL_SW0_EPOCH_PIN:
            violations.append(
                f"SW0_MUST_PRESERVE_EPOCH_0014:got={snapshot.epoch_pin}"
            )
    elif snapshot.handoff_stage == ManifestHandoffStageKind.SW6_WAVE_THREE_FINAL_EPOCH_SEAL:
        if snapshot.meta_coordinate_symbol_regex != SUPPLY_WAVE3_FINAL_HB02_SYMBOL_REGEX:
            violations.append("SW6_MUST_LOCK_WAVE3_FINAL_HB02_SYMBOL_REGEX")
        if snapshot.epoch_pin != CANONICAL_SW6_EPOCH_PIN:
            violations.append(
                f"SW6_MUST_SEAL_EPOCH_0015:got={snapshot.epoch_pin}"
            )
    else:
        raise SupplyHb02RatchetError(
            SwappablePortNamingErrorCode.UNKNOWN_ENUM_MEMBER,
            f"unhandled handoff_stage={snapshot.handoff_stage!r}",
        )

    ordered_violations = tuple(sorted(violations))
    return ManifestHandoffVerificationReceipt(
        handoff_stage=snapshot.handoff_stage,
        swappable_port_count=len(snapshot.swappable_adapter_ports),
        sealed_migration_count=snapshot.sealed_migration_count,
        epoch_pin=snapshot.epoch_pin,
        violations=ordered_violations,
        passed=(len(ordered_violations) == 0),
    )


def verify_sw0_to_sw6_manifest_transition(
    *,
    sw0_snapshot: ManifestHandoffSnapshotDto,
    sw6_snapshot: ManifestHandoffSnapshotDto,
) -> ManifestHandoffVerificationReceipt:
    """Proves monotonic SW-0 -> SW-6 manifest transition (exact 28 ports preserved, epoch 0014 -> 0015)."""
    if not isinstance(sw0_snapshot, ManifestHandoffSnapshotDto):
        raise SupplyHb02RatchetError(
            SwappablePortNamingErrorCode.INVALID_TYPE_OR_BOOL_COERCION,
            "sw0_snapshot must be ManifestHandoffSnapshotDto",
        )
    if not isinstance(sw6_snapshot, ManifestHandoffSnapshotDto):
        raise SupplyHb02RatchetError(
            SwappablePortNamingErrorCode.INVALID_TYPE_OR_BOOL_COERCION,
            "sw6_snapshot must be ManifestHandoffSnapshotDto",
        )

    violations: list[str] = []
    if sw0_snapshot.handoff_stage != ManifestHandoffStageKind.SW0_WAVE_ONE_FOUNDATION_FREEZE:
        violations.append("SW0_SNAPSHOT_WRONG_STAGE")
    if sw6_snapshot.handoff_stage != ManifestHandoffStageKind.SW6_WAVE_THREE_FINAL_EPOCH_SEAL:
        violations.append("SW6_SNAPSHOT_WRONG_STAGE")

    rec0 = verify_sequential_manifest_handoff(sw0_snapshot)
    rec6 = verify_sequential_manifest_handoff(sw6_snapshot)
    violations.extend(f"SW0:{v}" for v in rec0.violations)
    violations.extend(f"SW6:{v}" for v in rec6.violations)

    if sw0_snapshot.swappable_adapter_ports != sw6_snapshot.swappable_adapter_ports:
        violations.append("SWAPPABLE_PORTS_MUTATED_BETWEEN_SW0_AND_SW6")
    if sw6_snapshot.sealed_migration_count < sw0_snapshot.sealed_migration_count:
        violations.append("SEALED_MIGRATION_COUNT_REGRESSED")

    m0 = _EPOCH_TAG_RE.fullmatch(sw0_snapshot.epoch_pin)
    m6 = _EPOCH_TAG_RE.fullmatch(sw6_snapshot.epoch_pin)
    if m0 is None or m6 is None or int(m6.group(1)) != int(m0.group(1)) + 1:
        violations.append(
            f"NON_MONOTONIC_EPOCH_STEP:{sw0_snapshot.epoch_pin}->{sw6_snapshot.epoch_pin}"
        )

    ordered_violations = tuple(sorted(violations))
    return ManifestHandoffVerificationReceipt(
        handoff_stage=sw6_snapshot.handoff_stage,
        swappable_port_count=len(sw6_snapshot.swappable_adapter_ports),
        sealed_migration_count=sw6_snapshot.sealed_migration_count,
        epoch_pin=sw6_snapshot.epoch_pin,
        violations=ordered_violations,
        passed=(len(ordered_violations) == 0),
    )


__all__: tuple[str, ...] = (
    "ALL_ADAPTER_ROLE_KINDS",
    "ALL_CACHE_DISPOSITIONS",
    "ALL_ERROR_CODES",
    "ALL_HANDOFF_STAGES",
    "ALL_RATCHET_STAGES",
    "ALL_SCAN_SURFACES",
    "ALL_SUBSTRATE_TIERS",
    "CANONICAL_AUTH_TRANSPORT_CREDENTIAL_CACHE_PATH",
    "CANONICAL_AUTH_TRANSPORT_CREDENTIAL_CACHE_SYMBOLS",
    "CANONICAL_BUNDLE_ARCHIVE_ADAPTER_PATH",
    "CANONICAL_CONNECTOR_BRIDGE_PORT_NAME",
    "CANONICAL_CONNECTOR_BRIDGE_PREFIX",
    "CANONICAL_LOCKED_LEGACY_SPA_FILENAMES",
    "CANONICAL_PORT_MODULE_BY_PROTOCOL_28",
    "CANONICAL_SEQUENTIAL_TEST_HANDOFF_PATHS",
    "CANONICAL_SW0_EPOCH_PIN",
    "CANONICAL_SW0_SEALED_MIGRATION_COUNT",
    "CANONICAL_SW0_TO_SW6_HANDOFF_PATHS",
    "CANONICAL_SW6_EPOCH_PIN",
    "CANONICAL_SWAPPABLE_ADAPTER_PORTS_28",
    "CANONICAL_SWAPPABLE_PORT_COUNT",
    "CANONICAL_TIER2_BUILTIN_TEMPLATE_CACHE_PATH",
    "CANONICAL_TIER2_BUILTIN_TEMPLATE_CACHE_SYMBOL",
    "CANONICAL_TIER2_BUILTIN_TEMPLATE_CLEAR_METHOD",
    "CacheEraseAdapterAuditRecord",
    "CacheEraseDispositionKind",
    "CacheEraseEquivalenceError",
    "CacheEraseEquivalenceVerdictDto",
    "FORBIDDEN_ALIAS_PORT_NAMES",
    "FORBIDDEN_PG_CRUD_REPOSITORY_PORTS",
    "ManifestHandoffSnapshotDto",
    "ManifestHandoffStageKind",
    "ManifestHandoffVerificationReceipt",
    "PG_BIGINT_MAX",
    "SEALED_SQL_STAGE_W_ALLOWED_PATHS",
    "SEALED_SQL_STAGE_W_CHECK_LITERALS",
    "SUPPLY_SCOPED_BIND_ONCE_SURFACE_REGEX",
    "SUPPLY_WAVE1_HB02_SYMBOL_REGEX",
    "SUPPLY_WAVE3_FINAL_HB02_SYMBOL_REGEX",
    "SupplyHb02AuditReceiptDto",
    "SupplyHb02RatchetError",
    "SupplyHb02RatchetStage",
    "SupplyHb02ScanSurfaceKind",
    "SupplyHb02SurfaceCandidate",
    "SupplySwappableNamingError",
    "SwappablePortAdapterRoleKind",
    "SwappablePortBindingSpec",
    "SwappablePortNamingErrorCode",
    "SwappablePortRegistryAuditReceipt",
    "SwappablePortRegistryError",
    "SwappablePortSubstrateTier",
    "active_supply_hb02_symbol_regex",
    "evaluate_cache_erase_equivalence_audit",
    "evaluate_supply_hb02_surface_audit",
    "evaluate_swappable_port_registry",
    "validate_swappable_port_binding",
    "verify_sequential_manifest_handoff",
    "verify_sw0_to_sw6_manifest_transition",
)

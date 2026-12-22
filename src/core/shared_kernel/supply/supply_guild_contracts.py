"""Single-owner Ring-0 contracts for Neuro-Symbolic Guild execution, residency & UPG-03 re-run."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
import hashlib
import re
from types import MappingProxyType
from typing import Literal, TypeVar
from uuid import UUID

from src.core.shared_kernel.primitives import JsonObject, JsonValue, TenantId, WalLsn
from src.core.shared_kernel.spatial import NormalizedBBoxBps, coerce_bps_from_bps
from src.core.shared_kernel.supply.supply_genome_contracts import StratumBetaPackPin
from src.core.shared_kernel.supply.supply_triage_contracts import SupplyReanalysisJobKind
from src.core.shared_kernel.supply.supply_variability_contracts import CoPrintedFamilyDiscriminator

_E = TypeVar("_E", bound=StrEnum)

GUILD_CHECKPOINT_INLINE_SUMMARY_MAX_BYTES: int = 16_384
GUILD_MAX_CEGAR_TURNS: int = 3
GUILD_CANONICAL_COMPRESSION_CODEC: str = "ZSTD_LEVEL_3"
GUILD_SUPPLY_BATCH_QUOTA_POOL: str = "SUPPLY_BATCH_25PCT_POOL"
GUILD_DEMAND_LIVE_QUOTA_POOL: str = "DEMAND_LIVE_75PCT_POOL"
GUILD_REQUIRED_EMBEDDING_DIMENSIONS: int = 1_536
GUILD_MAX_FAMILY_EPOCH: int = 1_000_000_000
GUILD_MAX_UNIT_INDEX: int = 10_000
GUILD_MAX_DIRTY_UNIT_ENTRIES: int = 500
GUILD_MAX_REASON_NOTE_LEN: int = 512
GUILD_MIN_TPM_QUOTA_LIMIT: int = 1_000
GUILD_MAX_TPM_QUOTA_LIMIT: int = 10_000_000
GUILD_MAX_SLOT_BINDINGS_COUNT: int = 32

CANONICAL_GUILD_STEP_SEQUENCE: tuple[str, ...] = (
    "S0_SIEVE", "S1_VISION_2A_2B", "S2_GRAMMAR_AGENT_3", "S3_COMPILER_AGENT_4", "S4_CRITIC_AGENT_5",
)
VALID_GUILD_STEP_STATUS_CODES: frozenset[str] = frozenset({"COMPLETED", "SKIPPED_NOT_APPLICABLE", "QUARANTINED_STEP_FALLBACK"})
VALID_QUOTA_POOL_CODES: frozenset[str] = frozenset({GUILD_SUPPLY_BATCH_QUOTA_POOL, GUILD_DEMAND_LIVE_QUOTA_POOL})
VALID_LOGICAL_SLOT_CODES: frozenset[str] = frozenset({
    "SLOT_1_FAST_INTAKE_TRIAGE", "SLOT_2_FRONTIER_VISION_PRIMARY", "SLOT_3_FRONTIER_GRAMMAR_PRIMARY",
    "SLOT_4_PROACTIVE_REASONING_COMPILER", "SLOT_4B_REASONING_ESCALATION",
    "SLOT_5_ORTHOGONAL_CLEAN_ROOM_CRITIC", "SLOT_6_CONFIDENTIAL_PRECEDENT_MINER", "SLOT_EMBEDDING_INDEX_1536D",
})
VALID_CRITIC_DIVERSITY_TIERS: frozenset[str] = frozenset({
    "CROSS_VENDOR_TIER1", "DISTINCT_LINEAGE_TIER2_PLUS_AZURE_DI_VIT", "BLOCKED_CORRELATED_CRITIC",
})
ALLOWED_PRODUCTION_GEOGRAPHIES: frozenset[str] = frozenset({"INDIA"})
ALLOWED_PRODUCTION_SKUS: frozenset[str] = frozenset({"REGIONAL_STANDARD", "REGIONAL_PROVISIONED"})
C4_COMPENDIUM_TIER_CODES: frozenset[str] = frozenset({"C4", "C4_MARKET_COMPENDIUM", "TIER_C4_OVERVIEW_COMPENDIUM"})

_UUID_RE = re.compile(r"\A[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\Z")
_FAM_RE = re.compile(r"\A[A-Z0-9][A-Z0-9_-]{1,63}\Z")
_VAR_RE = re.compile(r"\A[A-Z0-9][A-Z0-9_.:-]{0,63}\Z")
_SHA_RE = re.compile(r"\A[0-9a-f]{64}\Z")
_BLOB_RE = re.compile(r"\Ablob://[a-z0-9][a-z0-9-]{2,62}/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/[A-Za-z0-9._/-]{1,256}\Z")
_MORPH_RE = re.compile(r"\AM[1-7]_[A-Z0-9_]{3,60}\Z")
_WAL_LSN_RE = re.compile(r"\A[0-9A-F]{1,8}/[0-9A-F]{1,8}\Z")


class StaleLeaseFencedError(PermissionError):
    """Single canonical lease-fencing exception (`INV-3.2`, re-exported by contexts)."""


class GuildContractViolationCode(StrEnum):
    INVALID_FAMILY_CODE = "INVALID_FAMILY_CODE"
    INVALID_VARIANT_PARTITION_KEY = "INVALID_VARIANT_PARTITION_KEY"
    INVALID_SHA256_HEX = "INVALID_SHA256_HEX"
    INVALID_UNIT_INDEX = "INVALID_UNIT_INDEX"
    INVALID_FAMILY_EPOCH = "INVALID_FAMILY_EPOCH"
    INVALID_WAL_LSN = "INVALID_WAL_LSN"
    INVALID_CONFIDENCE_BPS = "INVALID_CONFIDENCE_BPS"
    INVALID_CEGAR_TURNS = "INVALID_CEGAR_TURNS"
    INVALID_SUMMARY_BYTES = "INVALID_SUMMARY_BYTES"
    INVALID_CLAIM_CHECK_URI = "INVALID_CLAIM_CHECK_URI"
    INVALID_JOB_KIND = "INVALID_JOB_KIND"
    PRODUCTION_DOUBLE_FORBIDDEN = "PRODUCTION_DOUBLE_FORBIDDEN"
    NON_INDIA_RESIDENCY_FORBIDDEN = "NON_INDIA_RESIDENCY_FORBIDDEN"
    QUOTA_POOL_MISMATCH = "QUOTA_POOL_MISMATCH"
    CORRELATED_CRITIC_LINEAGE_FORBIDDEN = "CORRELATED_CRITIC_LINEAGE_FORBIDDEN"
    DIRTY_UNIT_HASH_MALFORMED = "DIRTY_UNIT_HASH_MALFORMED"
    EMPTY_SLICE_UNITS = "EMPTY_SLICE_UNITS"
    INVALID_RATIO_OR_COUNT = "INVALID_RATIO_OR_COUNT"
    EMPTY_AST_OR_RULE_SPEC = "EMPTY_AST_OR_RULE_SPEC"
    SLOT_BINDING_CONTRACT_VIOLATION = "SLOT_BINDING_CONTRACT_VIOLATION"


class GuildModelSlotResidencyState(StrEnum):
    VERIFIED_INDIA_REGIONAL = "VERIFIED_INDIA_REGIONAL"
    DEGRADED_SLOT_MISLABELED = "DEGRADED_SLOT_MISLABELED"
    BLOCKED_RESIDENCY_VIOLATION = "BLOCKED_RESIDENCY_VIOLATION"
    BLOCKED_CORRELATED_CRITIC = "BLOCKED_CORRELATED_CRITIC"
    LOCAL_CI_DETERMINISTIC_ONLY = "LOCAL_CI_DETERMINISTIC_ONLY"


class GuildExecutionMode(StrEnum):
    LIVE_FOUNDRY_SPECIALISTS = "LIVE_FOUNDRY_SPECIALISTS"
    CI_DETERMINISTIC_BEHAVIORAL_DOUBLE = "CI_DETERMINISTIC_BEHAVIORAL_DOUBLE"


class GuildCriticSeverity(StrEnum):
    INFO_NOTE = "INFO_NOTE"
    AMBER_WARNING = "AMBER_WARNING"
    RED_SAFETY_BLOCKER = "RED_SAFETY_BLOCKER"


class GuildCriticOverallVerdict(StrEnum):
    CLEAN_ROOM_VERIFIED = "CLEAN_ROOM_VERIFIED"
    AMBER_ESCALATED_FOR_STEWARD = "AMBER_ESCALATED_FOR_STEWARD"
    RED_SAFETY_QUARANTINED = "RED_SAFETY_QUARANTINED"


def _req_int(v: object, k: str, lo: int, hi: int, ec: GuildContractViolationCode) -> int:
    if isinstance(v, bool) or not isinstance(v, int) or v < lo or v > hi:
        raise ValueError(f"{ec}: {k}={v!r} outside [{lo}, {hi}].")
    return v


def _req_bool(v: object, k: str, ec: GuildContractViolationCode) -> bool:
    if not isinstance(v, bool):
        raise ValueError(f"{ec}: {k} must be bool.")
    return v


def _req_str(v: object, k: str, hi: int, ec: GuildContractViolationCode) -> str:
    if not isinstance(v, str) or not v.strip() or len(v) > hi or "\n" in v or "\r" in v:
        raise ValueError(f"{ec}: {k} must be 1..{hi} single-line non-blank chars.")
    return v


def _req_sha(v: object, k: str) -> str:
    if not isinstance(v, str) or not _SHA_RE.fullmatch(v):
        raise ValueError(f"{GuildContractViolationCode.INVALID_SHA256_HEX}: {k}={v!r}.")
    return v


def _req_uuid(v: object, k: str, ec: GuildContractViolationCode) -> UUID:
    if isinstance(v, UUID):
        return v
    if isinstance(v, str) and _UUID_RE.fullmatch(v):
        return UUID(v)
    raise ValueError(f"{ec}: invalid lowercase UUID for {k}={v!r}.")


def _req_tid(v: object, ec: GuildContractViolationCode) -> TenantId:
    return v if isinstance(v, TenantId) else TenantId(value=_req_uuid(v, "tenant_id", ec))


def _req_enum(v: object, enum_cls: type[_E]) -> _E:
    return v if isinstance(v, enum_cls) else enum_cls(str(v))


def _req_tuple(v: object, k: str, ec: GuildContractViolationCode) -> tuple[object, ...]:
    if not isinstance(v, tuple):
        raise ValueError(f"{ec}: {k} must be immutable tuple, got {type(v).__name__}.")
    return v


def _req_bbox(v: object, k: str, ec: GuildContractViolationCode) -> NormalizedBBoxBps:
    if not isinstance(v, NormalizedBBoxBps):
        raise TypeError(f"{k} must be NormalizedBBoxBps.")
    coords: tuple[object, ...] = (v.x0_bps, v.y0_bps, v.x1_bps, v.y1_bps) + (v.poly8_bps or ())
    if any(isinstance(c, bool) or not isinstance(c, int) for c in coords):
        raise ValueError(f"{ec}: {k} contains non-int or bool coordinate.")
    return v


@dataclass(frozen=True, slots=True)
class DirtyUnitHashEntry:
    unit_index: int
    unit_sha256: str

    def __post_init__(self) -> None:
        _req_int(self.unit_index, "unit_index", 1, GUILD_MAX_UNIT_INDEX, GuildContractViolationCode.INVALID_UNIT_INDEX)
        _req_sha(self.unit_sha256, "unit_sha256")


@dataclass(frozen=True, slots=True)
class ModelSlotResidencyEntryDto:
    plane_quota_pool: str
    logical_slot_code: str
    provider_vendor: str
    azure_region: str
    azure_geography: str
    deployment_sku: str
    deployment_name: str
    model_family_lineage: str
    pinned_model_version: str
    tpm_quota_limit: int
    rate_card_id: str
    embedding_dimensions: int | None
    residency_state: GuildModelSlotResidencyState
    bicep_deployment_truth_verified: bool

    def __post_init__(self) -> None:
        ec = GuildContractViolationCode.SLOT_BINDING_CONTRACT_VIOLATION
        if self.plane_quota_pool not in VALID_QUOTA_POOL_CODES:
            raise ValueError(f"{GuildContractViolationCode.QUOTA_POOL_MISMATCH}: {self.plane_quota_pool!r}.")
        if self.logical_slot_code not in VALID_LOGICAL_SLOT_CODES:
            raise ValueError(f"{ec}: unknown logical_slot_code={self.logical_slot_code!r}.")
        for k, v in (
            ("provider_vendor", self.provider_vendor), ("azure_region", self.azure_region),
            ("azure_geography", self.azure_geography), ("deployment_sku", self.deployment_sku),
            ("deployment_name", self.deployment_name), ("model_family_lineage", self.model_family_lineage),
            ("pinned_model_version", self.pinned_model_version), ("rate_card_id", self.rate_card_id),
        ):
            _req_str(v, k, 128, ec)
        _req_int(self.tpm_quota_limit, "tpm_quota_limit", GUILD_MIN_TPM_QUOTA_LIMIT, GUILD_MAX_TPM_QUOTA_LIMIT, ec)
        if self.logical_slot_code == "SLOT_EMBEDDING_INDEX_1536D":
            _req_int(self.embedding_dimensions, "embedding_dimensions", GUILD_REQUIRED_EMBEDDING_DIMENSIONS, GUILD_REQUIRED_EMBEDDING_DIMENSIONS, ec)
        elif self.embedding_dimensions is not None:
            raise ValueError(f"{ec}: non-embedding slot requires embedding_dimensions=None.")
        object.__setattr__(self, "residency_state", _req_enum(self.residency_state, GuildModelSlotResidencyState))
        _req_bool(self.bicep_deployment_truth_verified, "bicep_deployment_truth_verified", ec)


@dataclass(frozen=True, slots=True)
class ModelResidencyOverviewDto:
    tenant_id: TenantId
    execution_mode: GuildExecutionMode
    sealed_embedding_space_id: str
    critic_diversity_tier: str
    all_supply_slots_india_regional: bool
    critic_orthogonal_to_all_extractors: bool
    slot_bindings: tuple[ModelSlotResidencyEntryDto, ...]
    residency_state: GuildModelSlotResidencyState

    def __post_init__(self) -> None:
        ec = GuildContractViolationCode.SLOT_BINDING_CONTRACT_VIOLATION
        object.__setattr__(self, "tenant_id", _req_tid(self.tenant_id, ec))
        object.__setattr__(self, "execution_mode", _req_enum(self.execution_mode, GuildExecutionMode))
        _req_sha(self.sealed_embedding_space_id, "sealed_embedding_space_id")
        if self.critic_diversity_tier not in VALID_CRITIC_DIVERSITY_TIERS:
            raise ValueError(f"{ec}: critic_diversity_tier={self.critic_diversity_tier!r}.")
        _req_bool(self.all_supply_slots_india_regional, "all_supply_slots_india_regional", ec)
        _req_bool(self.critic_orthogonal_to_all_extractors, "critic_orthogonal_to_all_extractors", ec)
        if not isinstance(self.slot_bindings, (tuple, list)):
            raise ValueError(f"{ec}: slot_bindings must be sequence.")
        parsed_slots: list[ModelSlotResidencyEntryDto] = []
        for s in self.slot_bindings:
            if isinstance(s, ModelSlotResidencyEntryDto):
                parsed_slots.append(s)
            elif isinstance(s, Mapping):
                parsed_slots.append(ModelSlotResidencyEntryDto(**s))
            else:
                raise ValueError(f"{ec}: slot_bindings entry must be ModelSlotResidencyEntryDto or Mapping, got {type(s).__name__}.")
        slots = tuple(parsed_slots)
        if not (1 <= len(slots) <= GUILD_MAX_SLOT_BINDINGS_COUNT):
            raise ValueError(f"{ec}: slot_bindings len={len(slots)} outside [1, {GUILD_MAX_SLOT_BINDINGS_COUNT}].")
        keys = [(s.plane_quota_pool, s.logical_slot_code) for s in slots]
        if len(set(keys)) != len(keys):
            raise ValueError(f"{ec}: duplicate (plane_quota_pool, logical_slot_code).")
        object.__setattr__(self, "slot_bindings", slots)
        object.__setattr__(self, "residency_state", _req_enum(self.residency_state, GuildModelSlotResidencyState))


@dataclass(frozen=True, slots=True)
class SingleFamilyReanalysisRequestDto:
    tenant_id: TenantId
    family_code: str
    slice_id: UUID
    expected_family_epoch: int
    variant_partition_key: str = "ROOT"
    job_kind: SupplyReanalysisJobKind = SupplyReanalysisJobKind.SINGLE_FAMILY_GUILD_REANALYZE
    reason_note: str = ""
    dirty_unit_hashes: tuple[DirtyUnitHashEntry, ...] = ()
    force_full_slice_reextract: bool = True

    def __post_init__(self) -> None:
        ec = GuildContractViolationCode
        object.__setattr__(self, "tenant_id", _req_tid(self.tenant_id, ec.INVALID_FAMILY_CODE))
        if not isinstance(self.family_code, str) or not _FAM_RE.fullmatch(self.family_code):
            raise ValueError(f"{ec.INVALID_FAMILY_CODE}: {self.family_code!r}.")
        object.__setattr__(self, "slice_id", _req_uuid(self.slice_id, "slice_id", ec.INVALID_FAMILY_CODE))
        _req_int(self.expected_family_epoch, "expected_family_epoch", 1, GUILD_MAX_FAMILY_EPOCH, ec.INVALID_FAMILY_EPOCH)
        if not isinstance(self.variant_partition_key, str) or not _VAR_RE.fullmatch(self.variant_partition_key):
            raise ValueError(f"{ec.INVALID_VARIANT_PARTITION_KEY}: {self.variant_partition_key!r}.")
        kind = _req_enum(self.job_kind, SupplyReanalysisJobKind)
        if kind is not SupplyReanalysisJobKind.SINGLE_FAMILY_GUILD_REANALYZE:
            raise ValueError(f"{ec.INVALID_JOB_KIND}: expected SINGLE_FAMILY_GUILD_REANALYZE, got {kind.value}.")
        object.__setattr__(self, "job_kind", kind)
        if not isinstance(self.reason_note, str) or len(self.reason_note) > GUILD_MAX_REASON_NOTE_LEN or "\n" in self.reason_note or "\r" in self.reason_note:
            raise ValueError(f"{ec.INVALID_SUMMARY_BYTES}: reason_note invalid or > {GUILD_MAX_REASON_NOTE_LEN}.")
        if not isinstance(self.dirty_unit_hashes, (tuple, list)):
            raise ValueError(f"{ec.DIRTY_UNIT_HASH_MALFORMED}: dirty_unit_hashes must be sequence.")
        object.__setattr__(self, "dirty_unit_hashes", validate_dirty_unit_hashes_canonical(tuple(self.dirty_unit_hashes)))
        _req_bool(self.force_full_slice_reextract, "force_full_slice_reextract", ec.INVALID_JOB_KIND)


@dataclass(frozen=True, slots=True)
class SingleFamilyReanalysisReceiptDto:
    reanalysis_job_id: UUID
    tenant_id: TenantId
    outbox_seq: int
    slice_id: UUID
    family_code: str
    variant_partition_key: str
    previous_family_epoch: int
    new_family_epoch: int
    extraction_gen: int
    job_kind: SupplyReanalysisJobKind
    quota_pool: str
    arm_wakeup_dispatched: bool
    committed_wal_lsn: str
    ocr_reused_zero_cost: bool = True

    def __post_init__(self) -> None:
        ec = GuildContractViolationCode
        object.__setattr__(self, "reanalysis_job_id", _req_uuid(self.reanalysis_job_id, "reanalysis_job_id", ec.INVALID_JOB_KIND))
        object.__setattr__(self, "tenant_id", _req_tid(self.tenant_id, ec.INVALID_FAMILY_CODE))
        object.__setattr__(self, "slice_id", _req_uuid(self.slice_id, "slice_id", ec.INVALID_FAMILY_CODE))
        if not isinstance(self.family_code, str) or not _FAM_RE.fullmatch(self.family_code):
            raise ValueError(f"{ec.INVALID_FAMILY_CODE}: {self.family_code!r}.")
        if not isinstance(self.variant_partition_key, str) or not _VAR_RE.fullmatch(self.variant_partition_key):
            raise ValueError(f"{ec.INVALID_VARIANT_PARTITION_KEY}: {self.variant_partition_key!r}.")
        _req_int(self.outbox_seq, "outbox_seq", 1, GUILD_MAX_FAMILY_EPOCH, ec.INVALID_RATIO_OR_COUNT)
        _req_int(self.previous_family_epoch, "previous_family_epoch", 1, GUILD_MAX_FAMILY_EPOCH, ec.INVALID_FAMILY_EPOCH)
        _req_int(self.new_family_epoch, "new_family_epoch", 2, GUILD_MAX_FAMILY_EPOCH + 1, ec.INVALID_FAMILY_EPOCH)
        if self.new_family_epoch != self.previous_family_epoch + 1:
            raise ValueError(f"{ec.INVALID_FAMILY_EPOCH}: new_family_epoch != previous + 1.")
        _req_int(self.extraction_gen, "extraction_gen", 1, GUILD_MAX_FAMILY_EPOCH, ec.INVALID_RATIO_OR_COUNT)
        if self.job_kind is not SupplyReanalysisJobKind.SINGLE_FAMILY_GUILD_REANALYZE:
            raise ValueError(f"{ec.INVALID_JOB_KIND}: {self.job_kind!r}.")
        if self.quota_pool != GUILD_SUPPLY_BATCH_QUOTA_POOL:
            raise ValueError(f"{ec.QUOTA_POOL_MISMATCH}: re-run requires {GUILD_SUPPLY_BATCH_QUOTA_POOL}.")
        _req_bool(self.arm_wakeup_dispatched, "arm_wakeup_dispatched", ec.INVALID_JOB_KIND)
        if not _req_bool(self.ocr_reused_zero_cost, "ocr_reused_zero_cost", ec.INVALID_JOB_KIND):
            raise ValueError(f"{ec.INVALID_JOB_KIND}: UPG-03 requires ocr_reused_zero_cost=True.")
        if not isinstance(self.committed_wal_lsn, str) or not _WAL_LSN_RE.fullmatch(self.committed_wal_lsn):
            raise ValueError(f"{ec.INVALID_WAL_LSN}: {self.committed_wal_lsn!r}.")
        try:
            object.__setattr__(self, "committed_wal_lsn", WalLsn.parse(self.committed_wal_lsn).canonical_str)
        except ValueError as exc:
            raise ValueError(f"{ec.INVALID_WAL_LSN}: {self.committed_wal_lsn!r}.") from exc


@dataclass(frozen=True, slots=True)
class GuildStepCheckpointSummaryDto:
    tenant_id: TenantId
    slice_id: UUID
    extraction_gen: int
    family_epoch: int
    step_code: str
    step_status: str
    claim_check_blob_uri: str | None
    blob_payload_sha256: str | None
    compression_codec: str
    cegar_turns_used: int
    fenced_by_lease_token: int
    inline_summary_json: str
    inline_summary_bytes: int

    def __post_init__(self) -> None:
        ec = GuildContractViolationCode
        object.__setattr__(self, "tenant_id", _req_tid(self.tenant_id, ec.INVALID_FAMILY_CODE))
        object.__setattr__(self, "slice_id", _req_uuid(self.slice_id, "slice_id", ec.INVALID_FAMILY_CODE))
        _req_int(self.extraction_gen, "extraction_gen", 1, GUILD_MAX_FAMILY_EPOCH, ec.INVALID_RATIO_OR_COUNT)
        _req_int(self.family_epoch, "family_epoch", 1, GUILD_MAX_FAMILY_EPOCH, ec.INVALID_FAMILY_EPOCH)
        if self.step_code not in CANONICAL_GUILD_STEP_SEQUENCE or self.step_status not in VALID_GUILD_STEP_STATUS_CODES:
            raise ValueError(f"{ec.INVALID_JOB_KIND}: invalid step_code={self.step_code!r}/step_status={self.step_status!r}.")
        if self.compression_codec != GUILD_CANONICAL_COMPRESSION_CODEC:
            raise ValueError(f"{ec.INVALID_CLAIM_CHECK_URI}: codec must be {GUILD_CANONICAL_COMPRESSION_CODEC}.")
        if self.claim_check_blob_uri is not None:
            if not isinstance(self.claim_check_blob_uri, str) or not _BLOB_RE.fullmatch(self.claim_check_blob_uri):
                raise ValueError(f"{ec.INVALID_CLAIM_CHECK_URI}: {self.claim_check_blob_uri!r}.")
            _req_sha(self.blob_payload_sha256, "blob_payload_sha256")
        elif self.blob_payload_sha256 is not None:
            raise ValueError(f"{ec.INVALID_CLAIM_CHECK_URI}: digest set without claim_check_blob_uri.")
        _req_int(self.cegar_turns_used, "cegar_turns_used", 0, GUILD_MAX_CEGAR_TURNS, ec.INVALID_CEGAR_TURNS)
        _req_int(self.fenced_by_lease_token, "fenced_by_lease_token", 1, GUILD_MAX_FAMILY_EPOCH, ec.INVALID_RATIO_OR_COUNT)
        _req_int(self.inline_summary_bytes, "inline_summary_bytes", 0, GUILD_CHECKPOINT_INLINE_SUMMARY_MAX_BYTES, ec.INVALID_SUMMARY_BYTES)
        if not isinstance(self.inline_summary_json, str):
            raise ValueError(f"{ec.INVALID_SUMMARY_BYTES}: inline_summary_json must be str.")
        actual = len(self.inline_summary_json.encode("utf-8"))
        if actual > GUILD_CHECKPOINT_INLINE_SUMMARY_MAX_BYTES or actual != self.inline_summary_bytes:
            raise ValueError(f"{ec.INVALID_SUMMARY_BYTES}: actual={actual}, declared={self.inline_summary_bytes}.")


@dataclass(frozen=True, slots=True)
class SynthesizedSliceGrammarBundle:
    tenant_id: TenantId
    slice_id: UUID
    target_family_code: str
    variant_partition_key: str
    morphology_archetype_code: str
    grammar_ast_jcs_json: str
    slot_domains: tuple[tuple[str, tuple[str, ...]], ...]
    dependency_edges: tuple[tuple[str, str, str, str], ...]
    co_print_discriminator: CoPrintedFamilyDiscriminator | None = None
    source_anchor_ids: tuple[UUID, ...] = ()
    bundle_sha256: str = ""

    def __post_init__(self) -> None:
        ec = GuildContractViolationCode
        object.__setattr__(self, "tenant_id", _req_tid(self.tenant_id, ec.INVALID_FAMILY_CODE))
        object.__setattr__(self, "slice_id", _req_uuid(self.slice_id, "slice_id", ec.INVALID_FAMILY_CODE))
        if not isinstance(self.target_family_code, str) or not _FAM_RE.fullmatch(self.target_family_code):
            raise ValueError(f"{ec.INVALID_FAMILY_CODE}: {self.target_family_code!r}.")
        if not isinstance(self.variant_partition_key, str) or not _VAR_RE.fullmatch(self.variant_partition_key):
            raise ValueError(f"{ec.INVALID_VARIANT_PARTITION_KEY}: {self.variant_partition_key!r}.")
        if not isinstance(self.morphology_archetype_code, str) or not _MORPH_RE.fullmatch(self.morphology_archetype_code) or not isinstance(self.grammar_ast_jcs_json, str) or not self.grammar_ast_jcs_json.strip():
            raise ValueError(f"{ec.EMPTY_AST_OR_RULE_SPEC}: invalid archetype/AST.")
        for pair in _req_tuple(self.slot_domains, "slot_domains", ec.EMPTY_AST_OR_RULE_SPEC):
            if not isinstance(pair, tuple) or len(pair) != 2:
                raise ValueError(f"{ec.EMPTY_AST_OR_RULE_SPEC}: slot_domains requires immutable (str, tuple[str,...]).")
            _req_str(pair[0], "slot_domains.slot_name", 128, ec.EMPTY_AST_OR_RULE_SPEC)
            for dom_val in _req_tuple(pair[1], "slot_domains.values", ec.EMPTY_AST_OR_RULE_SPEC):
                _req_str(dom_val, "slot_domains.value", 256, ec.EMPTY_AST_OR_RULE_SPEC)
        for edge in _req_tuple(self.dependency_edges, "dependency_edges", ec.EMPTY_AST_OR_RULE_SPEC):
            if not isinstance(edge, tuple) or len(edge) != 4:
                raise ValueError(f"{ec.EMPTY_AST_OR_RULE_SPEC}: dependency_edges requires 4-tuples.")
            for edge_tok in edge:
                _req_str(edge_tok, "dependency_edges.item", 256, ec.EMPTY_AST_OR_RULE_SPEC)
        if self.co_print_discriminator is not None and not isinstance(self.co_print_discriminator, CoPrintedFamilyDiscriminator):
            raise TypeError(f"co_print_discriminator must be CoPrintedFamilyDiscriminator or None, got {type(self.co_print_discriminator).__name__}.")
        for aid in _req_tuple(self.source_anchor_ids, "source_anchor_ids", ec.EMPTY_AST_OR_RULE_SPEC):
            if not isinstance(aid, UUID):
                raise ValueError(f"{ec.EMPTY_AST_OR_RULE_SPEC}: source_anchor_ids requires UUID items.")
        if not isinstance(self.bundle_sha256, str):
            raise ValueError(f"{ec.INVALID_SHA256_HEX}: bundle_sha256 must be str.")
        digest = self.bundle_sha256 or hashlib.sha256(self.grammar_ast_jcs_json.encode("utf-8")).hexdigest()
        _req_sha(digest, "bundle_sha256")
        object.__setattr__(self, "bundle_sha256", digest)


@dataclass(frozen=True, slots=True)
class CompiledSafetyDrgBundle:
    tenant_id: TenantId
    slice_id: UUID
    family_code: str
    variant_partition_key: str
    bound_pack_pin: StratumBetaPackPin
    decision_table_asts_jcs_json: tuple[str, ...]
    formula_expression_specs_jcs_json: tuple[str, ...]
    vertical_extension_specs: tuple[tuple[str, str], ...]
    unparseable_clause_refs: tuple[tuple[UUID, str, str], ...]
    candidate_claim_count: int
    cegar_turns_used: int
    compiler_slot_used: str
    bundle_sha256: str

    def __post_init__(self) -> None:
        ec = GuildContractViolationCode
        object.__setattr__(self, "tenant_id", _req_tid(self.tenant_id, ec.INVALID_FAMILY_CODE))
        object.__setattr__(self, "slice_id", _req_uuid(self.slice_id, "slice_id", ec.INVALID_FAMILY_CODE))
        if not isinstance(self.family_code, str) or not _FAM_RE.fullmatch(self.family_code):
            raise ValueError(f"{ec.INVALID_FAMILY_CODE}: {self.family_code!r}.")
        if not isinstance(self.variant_partition_key, str) or not _VAR_RE.fullmatch(self.variant_partition_key):
            raise ValueError(f"{ec.INVALID_VARIANT_PARTITION_KEY}: {self.variant_partition_key!r}.")
        if not isinstance(self.bound_pack_pin, StratumBetaPackPin):
            raise TypeError("bound_pack_pin must be StratumBetaPackPin.")
        for ast_json in _req_tuple(self.decision_table_asts_jcs_json, "decision_table_asts_jcs_json", ec.EMPTY_AST_OR_RULE_SPEC):
            if not isinstance(ast_json, str) or not ast_json.strip():
                raise ValueError(f"{ec.EMPTY_AST_OR_RULE_SPEC}: decision_table_asts_jcs_json requires non-blank str items.")
        for formula_json in _req_tuple(self.formula_expression_specs_jcs_json, "formula_expression_specs_jcs_json", ec.EMPTY_AST_OR_RULE_SPEC):
            if not isinstance(formula_json, str) or not formula_json.strip():
                raise ValueError(f"{ec.EMPTY_AST_OR_RULE_SPEC}: formula_expression_specs_jcs_json requires non-blank str items.")
        for ext in _req_tuple(self.vertical_extension_specs, "vertical_extension_specs", ec.EMPTY_AST_OR_RULE_SPEC):
            if (
                not isinstance(ext, tuple) or len(ext) != 2
                or not isinstance(ext[0], str) or not ext[0].strip()
                or not isinstance(ext[1], str) or not ext[1].strip()
            ):
                raise ValueError(f"{ec.EMPTY_AST_OR_RULE_SPEC}: vertical_extension_specs requires immutable (str, str) pairs.")
        for ref in _req_tuple(self.unparseable_clause_refs, "unparseable_clause_refs", ec.EMPTY_AST_OR_RULE_SPEC):
            if (
                not isinstance(ref, tuple) or len(ref) != 3
                or not isinstance(ref[0], UUID)
                or not isinstance(ref[1], str) or not ref[1].strip()
                or not isinstance(ref[2], str) or not ref[2].strip()
            ):
                raise ValueError(f"{ec.EMPTY_AST_OR_RULE_SPEC}: unparseable_clause_refs requires immutable (UUID, str, str) triples.")
        if self.compiler_slot_used not in {"SLOT_4_PROACTIVE_REASONING_COMPILER", "SLOT_4B_REASONING_ESCALATION"}:
            raise ValueError(f"{ec.SLOT_BINDING_CONTRACT_VIOLATION}: {self.compiler_slot_used!r}.")
        _req_int(self.candidate_claim_count, "candidate_claim_count", 0, 100_000, ec.INVALID_RATIO_OR_COUNT)
        _req_int(self.cegar_turns_used, "cegar_turns_used", 1, GUILD_MAX_CEGAR_TURNS, ec.INVALID_CEGAR_TURNS)
        _req_sha(self.bundle_sha256, "bundle_sha256")


@dataclass(frozen=True, slots=True)
class GuildCriticAuditFindingDto:
    finding_id: UUID
    claim_id: UUID
    safety_domain: str
    severity: GuildCriticSeverity
    anchor_id: UUID
    aperture_bbox_bps: NormalizedBBoxBps
    blind_critic_value_repr: str
    compiler_value_repr: str
    optical_confidence_bps: int
    critic_slot_fingerprint: str
    diagnostic_code: str

    def __post_init__(self) -> None:
        ec = GuildContractViolationCode
        object.__setattr__(self, "finding_id", _req_uuid(self.finding_id, "finding_id", ec.EMPTY_AST_OR_RULE_SPEC))
        object.__setattr__(self, "claim_id", _req_uuid(self.claim_id, "claim_id", ec.EMPTY_AST_OR_RULE_SPEC))
        object.__setattr__(self, "anchor_id", _req_uuid(self.anchor_id, "anchor_id", ec.EMPTY_AST_OR_RULE_SPEC))
        object.__setattr__(self, "severity", _req_enum(self.severity, GuildCriticSeverity))
        _req_bbox(self.aperture_bbox_bps, "aperture_bbox_bps", ec.INVALID_CONFIDENCE_BPS)
        for k, v, hi in (
            ("safety_domain", self.safety_domain, 128), ("blind_critic_value_repr", self.blind_critic_value_repr, 256),
            ("compiler_value_repr", self.compiler_value_repr, 256), ("diagnostic_code", self.diagnostic_code, 128),
        ):
            _req_str(v, k, hi, ec.EMPTY_AST_OR_RULE_SPEC)
        _req_str(self.critic_slot_fingerprint, "critic_slot_fingerprint", 256, ec.SLOT_BINDING_CONTRACT_VIOLATION)
        _req_int(self.optical_confidence_bps, "optical_confidence_bps", 0, 10_000, ec.INVALID_CONFIDENCE_BPS)
        try:
            bps = coerce_bps_from_bps(self.optical_confidence_bps, field_name="optical_confidence_bps")
        except ValueError as exc:
            raise ValueError(f"{ec.INVALID_CONFIDENCE_BPS}: {exc}") from exc
        object.__setattr__(self, "optical_confidence_bps", bps)


@dataclass(frozen=True, slots=True)
class GuildCriticAuditReport:
    tenant_id: TenantId
    slice_id: UUID
    extraction_gen: int
    family_epoch: int
    critic_model_fingerprint: str
    critic_diversity_tier: str
    overall_verdict: GuildCriticOverallVerdict
    total_claims_audited: int
    blind_agreements: int
    blind_discrepancies: int
    counterfactual_probes_passed: int
    counterfactual_probes_failed: int
    findings: tuple[GuildCriticAuditFindingDto, ...] = ()

    def __post_init__(self) -> None:
        ec = GuildContractViolationCode
        object.__setattr__(self, "tenant_id", _req_tid(self.tenant_id, ec.INVALID_FAMILY_CODE))
        object.__setattr__(self, "slice_id", _req_uuid(self.slice_id, "slice_id", ec.INVALID_FAMILY_CODE))
        _req_int(self.extraction_gen, "extraction_gen", 1, GUILD_MAX_FAMILY_EPOCH, ec.INVALID_RATIO_OR_COUNT)
        _req_int(self.family_epoch, "family_epoch", 1, GUILD_MAX_FAMILY_EPOCH, ec.INVALID_FAMILY_EPOCH)
        _req_str(self.critic_model_fingerprint, "critic_model_fingerprint", 256, ec.SLOT_BINDING_CONTRACT_VIOLATION)
        object.__setattr__(self, "overall_verdict", _req_enum(self.overall_verdict, GuildCriticOverallVerdict))
        if self.critic_diversity_tier not in VALID_CRITIC_DIVERSITY_TIERS or self.critic_diversity_tier == "BLOCKED_CORRELATED_CRITIC":
            raise ValueError(f"{ec.CORRELATED_CRITIC_LINEAGE_FORBIDDEN}: {self.critic_diversity_tier!r}.")
        for k, v in (
            ("total_claims_audited", self.total_claims_audited), ("blind_agreements", self.blind_agreements),
            ("blind_discrepancies", self.blind_discrepancies),
            ("counterfactual_probes_passed", self.counterfactual_probes_passed),
            ("counterfactual_probes_failed", self.counterfactual_probes_failed),
        ):
            _req_int(v, k, 0, 100_000, ec.INVALID_RATIO_OR_COUNT)
        for item in _req_tuple(self.findings, "findings", ec.EMPTY_AST_OR_RULE_SPEC):
            if not isinstance(item, GuildCriticAuditFindingDto):
                raise TypeError("findings entries must be GuildCriticAuditFindingDto.")
        if self.blind_agreements + self.blind_discrepancies != self.total_claims_audited:
            raise ValueError(f"{ec.INVALID_RATIO_OR_COUNT}: agreements + discrepancies != total_claims_audited.")
        if self.blind_discrepancies > 0 and self.overall_verdict is GuildCriticOverallVerdict.CLEAN_ROOM_VERIFIED:
            raise ValueError(f"{ec.INVALID_RATIO_OR_COUNT}: CLEAN_ROOM_VERIFIED forbidden when discrepancies > 0.")


def validate_dirty_unit_hashes_canonical(raw_entries: tuple[object, ...]) -> tuple[DirtyUnitHashEntry, ...]:
    """Parses outbox `dirty_added_or_modified_units` safely, rejecting dict-stringification (`SLM-44`)."""
    ec = GuildContractViolationCode.DIRTY_UNIT_HASH_MALFORMED
    entries = _req_tuple(raw_entries, "raw_entries", ec)
    if len(entries) > GUILD_MAX_DIRTY_UNIT_ENTRIES:
        raise ValueError(f"{ec}: count {len(entries)} > {GUILD_MAX_DIRTY_UNIT_ENTRIES}.")
    deduped: dict[tuple[int, str], DirtyUnitHashEntry] = {}
    for item in entries:
        if isinstance(item, DirtyUnitHashEntry):
            entry = item
        elif isinstance(item, Mapping) and set(item.keys()) == {"unit_index", "unit_sha256"}:
            entry = DirtyUnitHashEntry(unit_index=item["unit_index"], unit_sha256=item["unit_sha256"])  # type: ignore[arg-type]
        else:
            raise ValueError(f"{ec}: invalid entry {type(item).__name__}.")
        deduped[(entry.unit_index, entry.unit_sha256)] = entry
    return tuple(deduped[k] for k in sorted(deduped.keys()))


def evaluate_s0_sieve_execution_plan(
    *,
    c_tier: str,
    reordered_only: bool,
    all_slice_unit_indices: tuple[int, ...],
    dirty_unit_hashes: tuple[DirtyUnitHashEntry, ...],
    force_full_slice_reextract: bool,
    completed_step_codes: frozenset[str] = frozenset(),
) -> tuple[str, ...]:
    """Pure S0_SIEVE step planner fixing `SLM-44` false-positive `reordered_only` bootstrap skip."""
    ec = GuildContractViolationCode
    if not isinstance(c_tier, str) or not c_tier.strip():
        raise ValueError(f"{ec.INVALID_JOB_KIND}: c_tier must be non-blank str.")
    _req_bool(reordered_only, "reordered_only", ec.INVALID_JOB_KIND)
    _req_bool(force_full_slice_reextract, "force_full_slice_reextract", ec.INVALID_JOB_KIND)
    unit_indices = _req_tuple(all_slice_unit_indices, "all_slice_unit_indices", ec.INVALID_UNIT_INDEX)
    if not unit_indices:
        raise ValueError(f"{ec.EMPTY_SLICE_UNITS}: slice requires >= 1 unit index.")
    for idx in unit_indices:
        _req_int(idx, "all_slice_unit_indices", 1, GUILD_MAX_UNIT_INDEX, ec.INVALID_UNIT_INDEX)
    dirty_entries = _req_tuple(dirty_unit_hashes, "dirty_unit_hashes", ec.DIRTY_UNIT_HASH_MALFORMED)
    for entry in dirty_entries:
        if not isinstance(entry, DirtyUnitHashEntry):
            raise ValueError(f"{ec.DIRTY_UNIT_HASH_MALFORMED}: dirty_unit_hashes requires DirtyUnitHashEntry items.")
    if not isinstance(completed_step_codes, frozenset):
        raise ValueError(f"{ec.INVALID_JOB_KIND}: completed_step_codes must be immutable frozenset.")
    for step in completed_step_codes:
        if not isinstance(step, str) or step not in CANONICAL_GUILD_STEP_SEQUENCE:
            raise ValueError(f"{ec.INVALID_JOB_KIND}: unknown completed step {step!r}.")
    if c_tier.strip().upper() in C4_COMPENDIUM_TIER_CODES:
        return ()
    if reordered_only and not force_full_slice_reextract and not dirty_entries:
        return ()
    return tuple(step for step in CANONICAL_GUILD_STEP_SEQUENCE if step not in completed_step_codes)


def assert_strict_production_live_guild_residency(
    *,
    overview: ModelResidencyOverviewDto,
    is_production_runtime: bool,
) -> None:
    """Fail-closed gate banning CI doubles, mislabeled slots, non-India SKUs, or correlated critics in prod."""
    ec = GuildContractViolationCode
    if not isinstance(overview, ModelResidencyOverviewDto):
        raise TypeError(f"overview must be ModelResidencyOverviewDto, got {type(overview).__name__}.")
    _req_bool(is_production_runtime, "is_production_runtime", ec.SLOT_BINDING_CONTRACT_VIOLATION)
    if not overview.critic_orthogonal_to_all_extractors or overview.critic_diversity_tier == "BLOCKED_CORRELATED_CRITIC":
        raise ValueError(f"{ec.CORRELATED_CRITIC_LINEAGE_FORBIDDEN}: SLOT_5 must be orthogonal to SLOT_2/3/4/4B.")
    if not is_production_runtime:
        return
    if overview.execution_mode is not GuildExecutionMode.LIVE_FOUNDRY_SPECIALISTS:
        raise ValueError(f"{ec.PRODUCTION_DOUBLE_FORBIDDEN}: prod forbids {overview.execution_mode.value}.")
    if overview.residency_state is not GuildModelSlotResidencyState.VERIFIED_INDIA_REGIONAL or not overview.all_supply_slots_india_regional:
        raise ValueError(f"{ec.NON_INDIA_RESIDENCY_FORBIDDEN}: state={overview.residency_state.value}.")
    supply_slots = tuple(s for s in overview.slot_bindings if s.plane_quota_pool == GUILD_SUPPLY_BATCH_QUOTA_POOL)
    if not supply_slots:
        raise ValueError(f"{ec.QUOTA_POOL_MISMATCH}: missing SUPPLY_BATCH_25PCT_POOL bindings.")
    for slot in supply_slots:
        if (
            slot.azure_geography not in ALLOWED_PRODUCTION_GEOGRAPHIES
            or slot.deployment_sku not in ALLOWED_PRODUCTION_SKUS
            or slot.residency_state is not GuildModelSlotResidencyState.VERIFIED_INDIA_REGIONAL
            or not slot.bicep_deployment_truth_verified
        ):
            raise ValueError(f"{ec.NON_INDIA_RESIDENCY_FORBIDDEN}: slot={slot.logical_slot_code}.")


@dataclass(frozen=True, slots=True)
class GuildStepCheckpointViewDto:
    """Read projection of one Guild checkpoint (`S0..S4`) for `✦` provenance popovers."""

    step_code: str
    step_status: str
    cegar_turns_used: int
    completed_at_utc: str | None
    step_summary: Mapping[str, JsonValue]

    def __post_init__(self) -> None:
        if not isinstance(self.step_summary, MappingProxyType):
            object.__setattr__(self, "step_summary", MappingProxyType(dict(self.step_summary)))

    def to_dict(self) -> dict[str, JsonValue]:
        return {
            "step_code": self.step_code,
            "step_status": self.step_status,
            "cegar_turns_used": self.cegar_turns_used,
            "completed_at_utc": self.completed_at_utc,
            "step_summary": dict(self.step_summary),
        }


@dataclass(frozen=True, slots=True)
class GuildStageStepTelemetryDto:
    """Aggregate live status across all active slices for one Guild pipeline step (`S0..S4`)."""

    step_code: str
    status: Literal["IDLE", "QUEUED", "RUNNING", "VERIFIED", "BLOCKED"]
    completed_slices: int
    active_slices: int
    failed_slices: int
    last_updated_utc: str | None = None

    def to_dict(self) -> dict[str, JsonValue]:
        return {
            "step_code": self.step_code,
            "status": self.status,
            "completed_slices": self.completed_slices,
            "active_slices": self.active_slices,
            "failed_slices": self.failed_slices,
            "last_updated_utc": self.last_updated_utc,
        }


@dataclass(frozen=True, slots=True)
class FamilyGuildTraceSummaryDto:
    """Per-family Guild execution trace & `✦` provenance summary."""

    family_code: str
    variant_partition_key: str
    slice_id: str
    engine_provenance: str
    run_status: str
    trace_id: str | None
    cegar_turns_total: int
    steps: tuple[GuildStepCheckpointViewDto, ...]
    anchor_refs: tuple[JsonObject, ...]

    def to_dict(self) -> dict[str, JsonValue]:
        return {
            "family_code": self.family_code,
            "variant_partition_key": self.variant_partition_key,
            "slice_id": self.slice_id,
            "engine_provenance": self.engine_provenance,
            "run_status": self.run_status,
            "trace_id": self.trace_id,
            "cegar_turns_total": self.cegar_turns_total,
            "steps": [s.to_dict() for s in self.steps],
            "anchor_refs": [dict(a) for a in self.anchor_refs],
        }


@dataclass(frozen=True, slots=True)
class TenantGuildTelemetryDto:
    """Tenant-wide live telemetry for `GET /api/v1/supply/guild/overview`."""

    stage_telemetry: tuple[GuildStageStepTelemetryDto, ...]
    family_traces: tuple[FamilyGuildTraceSummaryDto, ...]

    def to_dict(self) -> dict[str, JsonValue]:
        return {
            "stage_telemetry": [s.to_dict() for s in self.stage_telemetry],
            "family_traces": [f.to_dict() for f in self.family_traces],
        }


__all__: tuple[str, ...] = (
    "ALLOWED_PRODUCTION_GEOGRAPHIES", "ALLOWED_PRODUCTION_SKUS", "C4_COMPENDIUM_TIER_CODES",
    "CANONICAL_GUILD_STEP_SEQUENCE", "CompiledSafetyDrgBundle", "DirtyUnitHashEntry",
    "FamilyGuildTraceSummaryDto",
    "GUILD_CANONICAL_COMPRESSION_CODEC", "GUILD_CHECKPOINT_INLINE_SUMMARY_MAX_BYTES",
    "GUILD_DEMAND_LIVE_QUOTA_POOL", "GUILD_MAX_CEGAR_TURNS", "GUILD_MAX_DIRTY_UNIT_ENTRIES",
    "GUILD_MAX_FAMILY_EPOCH", "GUILD_MAX_REASON_NOTE_LEN", "GUILD_MAX_SLOT_BINDINGS_COUNT",
    "GUILD_MAX_TPM_QUOTA_LIMIT", "GUILD_MAX_UNIT_INDEX", "GUILD_MIN_TPM_QUOTA_LIMIT",
    "GUILD_REQUIRED_EMBEDDING_DIMENSIONS", "GUILD_SUPPLY_BATCH_QUOTA_POOL",
    "GuildContractViolationCode", "GuildCriticAuditFindingDto", "GuildCriticAuditReport",
    "GuildCriticOverallVerdict", "GuildCriticSeverity", "GuildExecutionMode",
    "GuildModelSlotResidencyState", "GuildStageStepTelemetryDto", "GuildStepCheckpointSummaryDto",
    "GuildStepCheckpointViewDto", "ModelResidencyOverviewDto",
    "ModelSlotResidencyEntryDto", "SingleFamilyReanalysisReceiptDto", "SingleFamilyReanalysisRequestDto",
    "StaleLeaseFencedError", "SynthesizedSliceGrammarBundle", "TenantGuildTelemetryDto",
    "VALID_CRITIC_DIVERSITY_TIERS",
    "VALID_GUILD_STEP_STATUS_CODES", "VALID_LOGICAL_SLOT_CODES", "VALID_QUOTA_POOL_CODES",
    "assert_strict_production_live_guild_residency", "evaluate_s0_sieve_execution_plan",
    "validate_dirty_unit_hashes_canonical",
)

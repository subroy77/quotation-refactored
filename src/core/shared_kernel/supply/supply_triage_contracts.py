from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from typing import Final
from uuid import UUID

from src.core.shared_kernel.spatial import BPS_MAX, BPS_MIN, NormalizedBBoxBps
from src.core.shared_kernel.supply.supply_cover_noise_contracts import (
    AnchorCitedFamilyIdentity,
    CoverTitleResolutionResult,
    LOGO_ONLY_AMBER_CLAMP_BPS,
)
from src.core.shared_kernel.supply.supply_variability_contracts import (
    BILINGUAL_SAFETY_AMBER_CLAMP_BPS,
    CoPrintedFamilyDiscriminator,
    TranslationProvenanceKind,
)

CANONICAL_TRIAGE_PROPOSAL_BLOB_CONTAINER: Final[str] = "supply-extraction-cache"
TRIAGE_PROPOSAL_INLINE_MAX_BYTES: Final[int] = 12_288
TRIAGE_AMBER_HARD_CLAMP_BPS: Final[int] = 8_800
MIN_ENGLISH_ROUTING_PHRASES: Final[int] = 3
MAX_ENGLISH_ROUTING_PHRASES: Final[int] = 8
MIN_CO_PRINTED_SELECTOR_HINT_CHARS: Final[int] = 8
MIN_LEASE_TTL_SECONDS: Final[int] = 30
MAX_LEASE_TTL_SECONDS: Final[int] = 3_600
MAX_TARGETED_REANALYSIS_ARTIFACTS: Final[int] = 500
MAX_PROPOSED_SLICES_PER_ARTIFACT: Final[int] = 64
MAX_RATIONALE_SUMMARY_CHARS: Final[int] = 1_200
MAX_EVIDENCE_ITEMS_PER_PROPOSAL: Final[int] = 64
MAX_DETECTED_LANGUAGES: Final[int] = 12
ARM_WAKEUP_HISTORY_RING_CAPACITY: Final[int] = 64
PG_INT4_MAX: Final[int] = 2_147_483_647
PG_BIGINT_MAX: Final[int] = 9_223_372_036_854_775_807

VALID_MORPHOLOGY_ARCHETYPES: Final[frozenset[str]] = frozenset(
    {
        "M1_HYPHENATED_POSITIONAL_CODE",
        "M2_DISCRETE_SKU_TABLE",
        "M3_ENGINEERED_TO_ORDER_FIELDS",
        "M4_MIXED_CODE_AND_ACCESSORY_TABLE",
        "M5_MULTI_SECTION_SPEC_MATRIX",
        "M6_MODULAR_ASSEMBLY_CONFIGURATOR",
        "M7_TABULAR_MATRIX_SELECTOR",
    }
)

VALID_SLICE_AUTHORITY_ROLES: Final[frozenset[str]] = frozenset(
    {
        "C1_GENERATIVE_MASTER",
        "C1_SUMMARY_COMPANION",
        "C2_EXTENSION_SUPPLEMENT",
        "C3_PARTNER_OEM_MASTER",
        "C4_MARKET_COMPENDIUM",
        "S1_2_IOM_MANUAL",
        "S1_3_SIZING_WORKBOOK",
        "S1_4_ERP_MASTER",
        "S1_5_CAD_GA",
        "S1_6_STATUTORY_CERT",
        "S1_7_ECN_BULLETIN",
    }
)

VALID_SLICE_TOPOLOGIES: Final[frozenset[str]] = frozenset(
    {
        "FULL_ARTIFACT",
        "CONTIGUOUS_RANGE",
        "SPARSE_PAGE_SET",
        "CO_PRINTED_SHARED_PAGES",
    }
)

VALID_EVIDENCE_BANDS: Final[frozenset[str]] = frozenset(
    {
        "EXACT_TITLE_AND_CODE_MATCH",
        "STRONG_STRUCTURAL_MATCH",
        "INFERRED_OR_FUZZY_MATCH",
        "AMBIGUOUS_OR_CONFLICT",
    }
)

VALID_MARKET_SCOPE_TAGS: Final[frozenset[str]] = frozenset(
    {
        "GLOBAL_ALL",
        "DOMESTIC_HOME",
        "OVERSEAS_EXPORT",
        "PARTNER_CHANNEL",
    }
)

_SHA256_HEX_RE: Final[re.Pattern[str]] = re.compile(r"\A[0-9a-f]{64}\Z")
_ISO_LANG_RE: Final[re.Pattern[str]] = re.compile(r"\A[a-z]{2,3}(?:-[A-Za-z0-9]{2,8})*\Z")
_WAL_LSN_RE: Final[re.Pattern[str]] = re.compile(r"\A[0-9A-F]{1,8}/[0-9A-F]{1,8}\Z")
_CANONICAL_SPILL_URI_RE: Final[re.Pattern[str]] = re.compile(
    r"\Ablob://supply-extraction-cache/"
    r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/"
    r"triage-proposals/[0-9a-f]{64}\.json\Z"
)


class SupplyReanalysisJobKind(StrEnum):
    """Single-owner enum for async 202 fenced PG16 re-analysis jobs on 25% batch pool."""

    CORPUS_TRIAGE_REANALYZE = "CORPUS_TRIAGE_REANALYZE"
    SINGLE_FAMILY_GUILD_REANALYZE = "SINGLE_FAMILY_GUILD_REANALYZE"


class TriageReanalysisRunStatus(StrEnum):
    """Lifecycle status of a non-destructive corpus triage re-analysis run (`062`)."""

    QUEUED = "QUEUED"
    CLAIMED = "CLAIMED"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    COMMITTED_BY_STEWARD = "COMMITTED_BY_STEWARD"
    DISMISSED_BY_STEWARD = "DISMISSED_BY_STEWARD"


class TriageReanalysisCandidateDisposition(StrEnum):
    """Per-candidate diff classification surfaced for Steward OCC confirmation."""

    UNCHANGED = "UNCHANGED"
    SLICE_ADDED = "SLICE_ADDED"
    SLICE_REMOVED = "SLICE_REMOVED"
    SLICE_MODIFIED = "SLICE_MODIFIED"
    IDENTITY_OR_PREFIX_CHANGED = "IDENTITY_OR_PREFIX_CHANGED"
    QUARANTINED_CANDIDATE = "QUARANTINED_CANDIDATE"


class DirectWakeupJobKind(StrEnum):
    """Canonical ACA job kinds accepted by DirectCatalogJobWakeupPort (`container-apps.bicep`)."""

    INGESTION = "INGESTION"
    CORPUS_TRIAGE_REANALYZE = "CORPUS_TRIAGE_REANALYZE"
    COMPILER = "COMPILER"
    GUILD_SLICE_REANALYZE = "GUILD_SLICE_REANALYZE"
    CANARY = "CANARY"
    CANARY_EMERGENCY_LANE3 = "CANARY_EMERGENCY_LANE3"
    DEMAND_RFQ = "DEMAND_RFQ"


class TriageAmberClampReason(StrEnum):
    """Deterministic Band-C reasons clamping proposal confidence to <= 8800 bps."""

    BILINGUAL_OR_TRANSLATED_CONTENT = "BILINGUAL_OR_TRANSLATED_CONTENT"
    ROTATED_TABLE_PAGE = "ROTATED_TABLE_PAGE"
    LOGO_ONLY_OR_WATERMARK_AMBIGUOUS = "LOGO_ONLY_OR_WATERMARK_AMBIGUOUS"
    SPARSE_TABULAR_MATRIX_SELECTOR = "SPARSE_TABULAR_MATRIX_SELECTOR"
    LEXICAL_TYPO_CORRECTION = "LEXICAL_TYPO_CORRECTION"
    MULTI_FAMILY_OR_MULTI_SLICE_SPLIT = "MULTI_FAMILY_OR_MULTI_SLICE_SPLIT"
    ACTIVE_MASTER_CONFLICT = "ACTIVE_MASTER_CONFLICT"
    NON_FULL_ARTIFACT_TOPOLOGY = "NON_FULL_ARTIFACT_TOPOLOGY"
    CONCURRENT_FAMILY_EPOCH_RACE = "CONCURRENT_FAMILY_EPOCH_RACE"
    OPTICAL_SCAN_UNREADABLE = "OPTICAL_SCAN_UNREADABLE"


class CorpusReTriageScope(StrEnum):
    """Cohort scope selector for corpus triage and UPG-02 non-destructive re-triage."""

    NEW_UPLOADS_ONLY = "NEW_UPLOADS_ONLY"
    RETRIAGE_EXISTING_CATALOG = "RETRIAGE_EXISTING_CATALOG"
    TARGETED_ARTIFACTS = "TARGETED_ARTIFACTS"


class TriageExecutionDispatchMode(StrEnum):
    """Explicit execution dispatch mode for corpus triage requests."""

    AUTO = "AUTO"
    SYNC_LOCAL_WAVE = "SYNC_LOCAL_WAVE"
    ASYNC_WORKER_JOB = "ASYNC_WORKER_JOB"


class TriageBlobSpillStatus(StrEnum):
    """Storage representation of a serialized corpus triage proposal."""

    INLINE_JSON = "INLINE_JSON"
    SPILLED_CLAIM_CHECK_BLOB = "SPILLED_CLAIM_CHECK_BLOB"


class CorpusTriageContractErrorCode(StrEnum):
    """Fail-closed error codes raised by corpus triage and re-triage contract validators."""

    INVALID_INTEGER_FIELD = "INVALID_INTEGER_FIELD"
    INVALID_DECIMAL_FIELD = "INVALID_DECIMAL_FIELD"
    INVALID_SPILL_URI = "INVALID_SPILL_URI"
    INVALID_SHA256_HEX = "INVALID_SHA256_HEX"
    INVALID_WAL_LSN = "INVALID_WAL_LSN"
    INVALID_ENUM_LITERAL = "INVALID_ENUM_LITERAL"
    INVALID_UNIT_SEQUENCE = "INVALID_UNIT_SEQUENCE"
    INVALID_ROUTING_PHRASE_COUNT = "INVALID_ROUTING_PHRASE_COUNT"
    AMBER_CLAMP_FLOOR_BREACH = "AMBER_CLAMP_FLOOR_BREACH"
    COPRINT_DISCRIMINATOR_REQUIRED = "COPRINT_DISCRIMINATOR_REQUIRED"
    EMPTY_TARGETED_ARTIFACTS = "EMPTY_TARGETED_ARTIFACTS"
    TARGETED_ARTIFACTS_LIMIT_EXCEEDED = "TARGETED_ARTIFACTS_LIMIT_EXCEEDED"
    INVALID_HTTP_DISPATCH_STATUS = "INVALID_HTTP_DISPATCH_STATUS"
    INVALID_LEASE_PARAMETERS = "INVALID_LEASE_PARAMETERS"
    EMPTY_REQUIRED_TEXT = "EMPTY_REQUIRED_TEXT"
    EMPTY_PROPOSED_SLICES = "EMPTY_PROPOSED_SLICES"
    INVALID_FAMILY_EPOCH = "INVALID_FAMILY_EPOCH"
    INVALID_LANGUAGE_TAG = "INVALID_LANGUAGE_TAG"


class CorpusTriageContractError(ValueError):
    """Typed contract error emitted by pure Ring-0 triage contract validators."""

    def __init__(self, code: CorpusTriageContractErrorCode, message: str) -> None:
        super().__init__(f"[{code.value}] {message}")
        self.code = code


def _require_strict_int(
    value: int,
    *,
    field_name: str,
    min_value: int | None = None,
    max_value: int = PG_BIGINT_MAX,
) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise CorpusTriageContractError(
            CorpusTriageContractErrorCode.INVALID_INTEGER_FIELD,
            f"{field_name} must be a strict int (not bool)",
        )
    if min_value is not None and value < min_value:
        raise CorpusTriageContractError(
            CorpusTriageContractErrorCode.INVALID_INTEGER_FIELD,
            f"{field_name}={value} < min {min_value}",
        )
    if value > max_value:
        raise CorpusTriageContractError(
            CorpusTriageContractErrorCode.INVALID_INTEGER_FIELD,
            f"{field_name}={value} > max {max_value}",
        )
    return value


def _require_immutable_tuple(value: tuple[object, ...], *, field_name: str) -> tuple[object, ...]:
    if not isinstance(value, tuple):
        raise CorpusTriageContractError(
            CorpusTriageContractErrorCode.INVALID_INTEGER_FIELD,
            f"{field_name} must be an immutable tuple (not mutable sequence)",
        )
    return value


def _require_uuid(value: UUID, *, field_name: str) -> UUID:
    if not isinstance(value, UUID):
        raise CorpusTriageContractError(
            CorpusTriageContractErrorCode.INVALID_LEASE_PARAMETERS,
            f"{field_name} must be a UUID instance",
        )
    return value


def _require_optional_uuid(value: UUID | None, *, field_name: str) -> UUID | None:
    if value is None:
        return None
    return _require_uuid(value, field_name=field_name)


def _require_uuid_tuple(values: tuple[UUID, ...], *, field_name: str) -> tuple[UUID, ...]:
    _require_immutable_tuple(values, field_name=field_name)
    for idx, item in enumerate(values):
        _require_uuid(item, field_name=f"{field_name}[{idx}]")
    return values


def _require_enum(value: object, enum_cls: type[StrEnum], *, field_name: str) -> StrEnum:
    if not isinstance(value, enum_cls):
        raise CorpusTriageContractError(
            CorpusTriageContractErrorCode.INVALID_ENUM_LITERAL,
            f"{field_name} must be a {enum_cls.__name__} member",
        )
    return value


def _require_non_empty_text(value: str, *, field_name: str, max_len: int) -> str:
    if not isinstance(value, str) or not value.strip():
        raise CorpusTriageContractError(
            CorpusTriageContractErrorCode.EMPTY_REQUIRED_TEXT,
            f"{field_name} must be a non-empty string",
        )
    if len(value) > max_len:
        raise CorpusTriageContractError(
            CorpusTriageContractErrorCode.EMPTY_REQUIRED_TEXT,
            f"{field_name} length {len(value)} exceeds max {max_len}",
        )
    return value


def _validate_optional_bounded_text(value: str | None, *, field_name: str, max_len: int) -> None:
    if value is None:
        return
    if not isinstance(value, str) or len(value) > max_len:
        raise CorpusTriageContractError(
            CorpusTriageContractErrorCode.EMPTY_REQUIRED_TEXT,
            f"{field_name} must be a string with length <= {max_len}",
        )


def _validate_bbox_non_bool(bbox: NormalizedBBoxBps, *, field_name: str) -> None:
    if not isinstance(bbox, NormalizedBBoxBps):
        raise CorpusTriageContractError(
            CorpusTriageContractErrorCode.INVALID_INTEGER_FIELD,
            f"{field_name} must be NormalizedBBoxBps",
        )
    for coord_name, coord_val in (
        ("x0_bps", bbox.x0_bps),
        ("y0_bps", bbox.y0_bps),
        ("x1_bps", bbox.x1_bps),
        ("y1_bps", bbox.y1_bps),
    ):
        _require_strict_int(
            coord_val,
            field_name=f"{field_name}.{coord_name}",
            min_value=BPS_MIN,
            max_value=BPS_MAX,
        )
    if bbox.poly8_bps is not None:
        for idx, pt in enumerate(bbox.poly8_bps):
            _require_strict_int(
                pt,
                field_name=f"{field_name}.poly8_bps[{idx}]",
                min_value=BPS_MIN,
                max_value=BPS_MAX,
            )


def _require_strictly_increasing_units(units: tuple[int, ...], *, field_name: str) -> None:
    if not isinstance(units, tuple) or not units:
        raise CorpusTriageContractError(
            CorpusTriageContractErrorCode.INVALID_UNIT_SEQUENCE,
            f"{field_name} must be a non-empty tuple of strictly increasing page/unit ints",
        )
    prev = 0
    for idx, u in enumerate(units):
        val = _require_strict_int(u, field_name=f"{field_name}[{idx}]", min_value=1, max_value=32_767)
        if val <= prev:
            raise CorpusTriageContractError(
                CorpusTriageContractErrorCode.INVALID_UNIT_SEQUENCE,
                f"{field_name} must be strictly increasing (got {val} after {prev})",
            )
        prev = val


def _require_optional_strictly_increasing_units(units: tuple[int, ...], *, field_name: str) -> None:
    if not isinstance(units, tuple):
        raise CorpusTriageContractError(
            CorpusTriageContractErrorCode.INVALID_UNIT_SEQUENCE,
            f"{field_name} must be an immutable tuple of ints",
        )
    if units:
        _require_strictly_increasing_units(units, field_name=field_name)


def _validate_optional_wal_lsn(wal_lsn: str | None) -> None:
    if wal_lsn is not None and not _WAL_LSN_RE.match(wal_lsn):
        raise CorpusTriageContractError(
            CorpusTriageContractErrorCode.INVALID_WAL_LSN,
            f"committed_wal_lsn '{wal_lsn}' must match canonical uppercase X/Y hex format",
        )


def _validate_family_epoch_pairs(
    pairs: tuple[tuple[str, int], ...],
    *,
    field_name: str,
) -> None:
    if not isinstance(pairs, tuple):
        raise CorpusTriageContractError(
            CorpusTriageContractErrorCode.INVALID_FAMILY_EPOCH,
            f"{field_name} must be an immutable tuple of (family_code, epoch) pairs",
        )
    seen: set[str] = set()
    for idx, pair in enumerate(pairs):
        if not isinstance(pair, tuple) or len(pair) != 2:
            raise CorpusTriageContractError(
                CorpusTriageContractErrorCode.INVALID_FAMILY_EPOCH,
                f"{field_name}[{idx}] must be a 2-element immutable (family_code, epoch) tuple",
            )
        fam, ep = pair
        _require_non_empty_text(fam, field_name=f"{field_name}.family_code", max_len=64)
        _require_strict_int(ep, field_name=f"{field_name}[{fam}]", min_value=1, max_value=PG_BIGINT_MAX)
        if fam in seen:
            raise CorpusTriageContractError(
                CorpusTriageContractErrorCode.INVALID_FAMILY_EPOCH,
                f"{field_name} contains duplicate family_code '{fam}'",
            )
        seen.add(fam)


def compute_triage_proposal_blob_key(
    tenant_id: UUID,
    proposal_sha256: str,
) -> tuple[str, str]:
    """Builds canonical tenant-prefixed Blob name & URI inside live `supply-extraction-cache`."""
    if not isinstance(tenant_id, UUID):
        raise CorpusTriageContractError(
            CorpusTriageContractErrorCode.INVALID_SPILL_URI,
            "tenant_id must be a UUID",
        )
    if not isinstance(proposal_sha256, str) or not _SHA256_HEX_RE.match(proposal_sha256):
        raise CorpusTriageContractError(
            CorpusTriageContractErrorCode.INVALID_SHA256_HEX,
            "proposal_sha256 must be 64 lowercase hexadecimal characters",
        )
    blob_name = f"{tenant_id}/triage-proposals/{proposal_sha256}.json"
    claim_check_uri = f"blob://{CANONICAL_TRIAGE_PROPOSAL_BLOB_CONTAINER}/{blob_name}"
    return blob_name, claim_check_uri


def compute_effective_triage_confidence_bps(
    raw_confidence_bps: int,
    clamp_reasons: tuple[TriageAmberClampReason, ...],
) -> int:
    """Enforces immutable Band-C AMBER <= 8800 bps ceiling whenever any clamp reason holds."""
    validated_raw = _require_strict_int(
        raw_confidence_bps,
        field_name="raw_confidence_bps",
        min_value=BPS_MIN,
        max_value=BPS_MAX,
    )
    _require_immutable_tuple(clamp_reasons, field_name="clamp_reasons")
    for idx, reason in enumerate(clamp_reasons):
        _require_enum(reason, TriageAmberClampReason, field_name=f"clamp_reasons[{idx}]")
    if not clamp_reasons:
        return validated_raw
    hard_cap = min(
        TRIAGE_AMBER_HARD_CLAMP_BPS,
        BILINGUAL_SAFETY_AMBER_CLAMP_BPS,
        LOGO_ONLY_AMBER_CLAMP_BPS,
    )
    return min(validated_raw, hard_cap)


@dataclass(frozen=True, slots=True)
class TriageLeaseClaimToken:
    """Atomic FOR UPDATE SKIP LOCKED lease token fencing KEDA worker pods (`SLM-39`)."""

    tenant_id: UUID
    worker_id: str
    lease_token: int
    claimed_job_ids: tuple[UUID, ...]
    claimed_reanalysis_run_id: UUID | None
    lease_expires_at_iso: str
    lease_ttl_seconds: int

    def __post_init__(self) -> None:
        _require_uuid(self.tenant_id, field_name="tenant_id")
        _require_non_empty_text(self.worker_id, field_name="worker_id", max_len=128)
        _require_strict_int(self.lease_token, field_name="lease_token", min_value=1, max_value=PG_BIGINT_MAX)
        _require_uuid_tuple(self.claimed_job_ids, field_name="claimed_job_ids")
        _require_optional_uuid(self.claimed_reanalysis_run_id, field_name="claimed_reanalysis_run_id")
        _require_strict_int(
            self.lease_ttl_seconds,
            field_name="lease_ttl_seconds",
            min_value=MIN_LEASE_TTL_SECONDS,
            max_value=MAX_LEASE_TTL_SECONDS,
        )
        _require_non_empty_text(self.lease_expires_at_iso, field_name="lease_expires_at_iso", max_len=64)
        if not self.claimed_job_ids and self.claimed_reanalysis_run_id is None:
            raise CorpusTriageContractError(
                CorpusTriageContractErrorCode.INVALID_LEASE_PARAMETERS,
                "Lease token must claim >= 1 ingestion job or a reanalysis_run_id",
            )


@dataclass(frozen=True, slots=True)
class TriageEvidenceAnchorDto:
    """Single anchor-cited visual proof item rendered inside the Steward Rationale Drawer."""

    anchor_id: str
    unit_index: int
    bbox_bps: NormalizedBBoxBps
    signal_kind: str
    summary_text: str

    def __post_init__(self) -> None:
        _require_non_empty_text(self.anchor_id, field_name="anchor_id", max_len=128)
        _require_strict_int(self.unit_index, field_name="unit_index", min_value=1, max_value=32_767)
        _validate_bbox_non_bool(self.bbox_bps, field_name="bbox_bps")
        _require_non_empty_text(self.signal_kind, field_name="signal_kind", max_len=64)
        _require_non_empty_text(self.summary_text, field_name="summary_text", max_len=320)


@dataclass(frozen=True, slots=True)
class BrochureSliceDraftDto:
    """Anchor-cited virtual slice proposal emitted by upgraded WIRE_TRIAGE_SCHEMA (`W5-01..06`)."""

    family_code: str
    variant_partition_key: str
    slice_role: str
    slice_topology: str
    unit_indices: tuple[int, ...]
    display_title: str | None
    title_anchor_id: str | None
    title_bbox_bps: NormalizedBBoxBps | None
    detected_morphology_archetype: str
    english_routing_phrases: tuple[str, ...]
    prefix_alignment_candidates: tuple[str, ...]
    coprint_discriminators: tuple[CoPrintedFamilyDiscriminator, ...]
    co_printed_selector_hint: str | None
    market_scope_tags: tuple[str, ...]
    cited_block_lexoranks: tuple[str, ...]
    supersedes_artifact_id: UUID | None
    cousin_parent_family_code: str | None
    cousin_relation_kind: str | None
    rationale_note: str

    def __post_init__(self) -> None:
        _require_non_empty_text(self.family_code, field_name="family_code", max_len=64)
        _require_non_empty_text(self.variant_partition_key, field_name="variant_partition_key", max_len=64)
        if self.slice_role not in VALID_SLICE_AUTHORITY_ROLES:
            raise CorpusTriageContractError(
                CorpusTriageContractErrorCode.INVALID_ENUM_LITERAL,
                f"Unknown slice_role '{self.slice_role}'",
            )
        if self.slice_topology not in VALID_SLICE_TOPOLOGIES:
            raise CorpusTriageContractError(
                CorpusTriageContractErrorCode.INVALID_ENUM_LITERAL,
                f"Unknown slice_topology '{self.slice_topology}'",
            )
        _require_strictly_increasing_units(self.unit_indices, field_name="unit_indices")
        if self.detected_morphology_archetype not in VALID_MORPHOLOGY_ARCHETYPES:
            raise CorpusTriageContractError(
                CorpusTriageContractErrorCode.INVALID_ENUM_LITERAL,
                f"Unknown detected_morphology_archetype '{self.detected_morphology_archetype}'",
            )
        _require_immutable_tuple(self.english_routing_phrases, field_name="english_routing_phrases")
        phrase_count = len(self.english_routing_phrases)
        if not (MIN_ENGLISH_ROUTING_PHRASES <= phrase_count <= MAX_ENGLISH_ROUTING_PHRASES):
            raise CorpusTriageContractError(
                CorpusTriageContractErrorCode.INVALID_ROUTING_PHRASE_COUNT,
                f"english_routing_phrases count {phrase_count} outside [{MIN_ENGLISH_ROUTING_PHRASES}, {MAX_ENGLISH_ROUTING_PHRASES}]",
            )
        for idx, phrase in enumerate(self.english_routing_phrases):
            _require_non_empty_text(phrase, field_name=f"english_routing_phrases[{idx}]", max_len=140)
        _require_immutable_tuple(self.prefix_alignment_candidates, field_name="prefix_alignment_candidates")
        for idx, cand in enumerate(self.prefix_alignment_candidates):
            _require_non_empty_text(cand, field_name=f"prefix_alignment_candidates[{idx}]", max_len=64)
        _require_immutable_tuple(self.cited_block_lexoranks, field_name="cited_block_lexoranks")
        for idx, lex in enumerate(self.cited_block_lexoranks):
            _require_non_empty_text(lex, field_name=f"cited_block_lexoranks[{idx}]", max_len=64)
        if self.title_anchor_id is not None:
            _require_non_empty_text(self.title_anchor_id, field_name="title_anchor_id", max_len=128)
        if self.title_bbox_bps is not None:
            _validate_bbox_non_bool(self.title_bbox_bps, field_name="title_bbox_bps")
        if self.display_title is not None:
            _require_non_empty_text(self.display_title, field_name="display_title", max_len=140)
            if self.title_anchor_id is None or self.title_bbox_bps is None:
                raise CorpusTriageContractError(
                    CorpusTriageContractErrorCode.EMPTY_REQUIRED_TEXT,
                    "Non-null display_title requires both title_anchor_id and title_bbox_bps",
                )
        _validate_optional_bounded_text(
            self.co_printed_selector_hint,
            field_name="co_printed_selector_hint",
            max_len=256,
        )
        _require_optional_uuid(self.supersedes_artifact_id, field_name="supersedes_artifact_id")
        _validate_optional_bounded_text(
            self.cousin_parent_family_code,
            field_name="cousin_parent_family_code",
            max_len=64,
        )
        _validate_optional_bounded_text(
            self.cousin_relation_kind,
            field_name="cousin_relation_kind",
            max_len=64,
        )
        _require_immutable_tuple(self.coprint_discriminators, field_name="coprint_discriminators")
        for idx, disc in enumerate(self.coprint_discriminators):
            if not isinstance(disc, CoPrintedFamilyDiscriminator):
                raise CorpusTriageContractError(
                    CorpusTriageContractErrorCode.COPRINT_DISCRIMINATOR_REQUIRED,
                    f"coprint_discriminators[{idx}] must be CoPrintedFamilyDiscriminator",
                )
            _require_strict_int(
                disc.page_number,
                field_name=f"coprint_discriminators[{idx}].page_number",
                min_value=1,
                max_value=32_767,
            )
            if disc.discriminator_bbox_bps is not None:
                _validate_bbox_non_bool(
                    disc.discriminator_bbox_bps,
                    field_name=f"coprint_discriminators[{idx}].discriminator_bbox_bps",
                )
        if self.slice_topology == "CO_PRINTED_SHARED_PAGES":
            raw_hint = self.co_printed_selector_hint or ""
            hint = raw_hint.strip()
            if (
                "\n" in raw_hint
                or "\r" in raw_hint
                or len(hint) < MIN_CO_PRINTED_SELECTOR_HINT_CHARS
                or not self.coprint_discriminators
            ):
                raise CorpusTriageContractError(
                    CorpusTriageContractErrorCode.COPRINT_DISCRIMINATOR_REQUIRED,
                    "CO_PRINTED_SHARED_PAGES requires single-line selector_hint >= 8 chars and >= 1 CoPrintedFamilyDiscriminator",
                )
        _require_immutable_tuple(self.market_scope_tags, field_name="market_scope_tags")
        for tag in self.market_scope_tags:
            if tag not in VALID_MARKET_SCOPE_TAGS:
                raise CorpusTriageContractError(
                    CorpusTriageContractErrorCode.INVALID_ENUM_LITERAL,
                    f"Unknown market_scope_tag '{tag}'",
                )
        _require_non_empty_text(self.rationale_note, field_name="rationale_note", max_len=480)


@dataclass(frozen=True, slots=True)
class CorpusTriageProposalDto:
    """Complete upgraded anchor-cited corpus triage proposal (`WIRE_TRIAGE_SCHEMA` v2)."""

    artifact_id: UUID
    evidence_band: str
    has_lexical_typo_correction: bool
    is_multi_family_compendium_split: bool
    has_authority_conflict_with_existing: bool
    detected_languages: tuple[str, ...]
    translation_provenance: TranslationProvenanceKind
    proposed_slices: tuple[BrochureSliceDraftDto, ...]
    family_identity: AnchorCitedFamilyIdentity | None
    cover_title_resolution: CoverTitleResolutionResult | None
    clamp_reasons: tuple[TriageAmberClampReason, ...]
    effective_confidence_bps: int
    triage_rationale_summary: str
    rationale_evidence_items: tuple[TriageEvidenceAnchorDto, ...]
    adapter_name: str
    wire_schema_sha256: str

    def __post_init__(self) -> None:
        _require_uuid(self.artifact_id, field_name="artifact_id")
        if self.evidence_band not in VALID_EVIDENCE_BANDS:
            raise CorpusTriageContractError(
                CorpusTriageContractErrorCode.INVALID_ENUM_LITERAL,
                f"Unknown evidence_band '{self.evidence_band}'",
            )
        for flag_name, flag_val in (
            ("has_lexical_typo_correction", self.has_lexical_typo_correction),
            ("is_multi_family_compendium_split", self.is_multi_family_compendium_split),
            ("has_authority_conflict_with_existing", self.has_authority_conflict_with_existing),
        ):
            if not isinstance(flag_val, bool):
                raise CorpusTriageContractError(
                    CorpusTriageContractErrorCode.INVALID_INTEGER_FIELD,
                    f"{flag_name} must be bool",
                )
        _require_enum(self.translation_provenance, TranslationProvenanceKind, field_name="translation_provenance")
        _require_immutable_tuple(self.proposed_slices, field_name="proposed_slices")
        if not (1 <= len(self.proposed_slices) <= MAX_PROPOSED_SLICES_PER_ARTIFACT):
            raise CorpusTriageContractError(
                CorpusTriageContractErrorCode.EMPTY_PROPOSED_SLICES,
                f"proposed_slices count {len(self.proposed_slices)} outside [1, {MAX_PROPOSED_SLICES_PER_ARTIFACT}]",
            )
        for idx, sl_item in enumerate(self.proposed_slices):
            if not isinstance(sl_item, BrochureSliceDraftDto):
                raise CorpusTriageContractError(
                    CorpusTriageContractErrorCode.EMPTY_PROPOSED_SLICES,
                    f"proposed_slices[{idx}] must be BrochureSliceDraftDto",
                )
        if self.family_identity is not None and not isinstance(self.family_identity, AnchorCitedFamilyIdentity):
            raise CorpusTriageContractError(
                CorpusTriageContractErrorCode.INVALID_ENUM_LITERAL,
                "family_identity must be AnchorCitedFamilyIdentity or None",
            )
        if self.cover_title_resolution is not None and not isinstance(
            self.cover_title_resolution, CoverTitleResolutionResult
        ):
            raise CorpusTriageContractError(
                CorpusTriageContractErrorCode.INVALID_ENUM_LITERAL,
                "cover_title_resolution must be CoverTitleResolutionResult or None",
            )
        _require_immutable_tuple(self.detected_languages, field_name="detected_languages")
        if not (1 <= len(self.detected_languages) <= MAX_DETECTED_LANGUAGES):
            raise CorpusTriageContractError(
                CorpusTriageContractErrorCode.INVALID_LANGUAGE_TAG,
                f"detected_languages count {len(self.detected_languages)} outside [1, {MAX_DETECTED_LANGUAGES}]",
            )
        for lang in self.detected_languages:
            if not isinstance(lang, str) or not _ISO_LANG_RE.match(lang):
                raise CorpusTriageContractError(
                    CorpusTriageContractErrorCode.INVALID_LANGUAGE_TAG,
                    f"Invalid BCP-47 language tag '{lang}'",
                )
        _require_immutable_tuple(self.clamp_reasons, field_name="clamp_reasons")
        for idx, reason in enumerate(self.clamp_reasons):
            _require_enum(reason, TriageAmberClampReason, field_name=f"clamp_reasons[{idx}]")
        conf = _require_strict_int(
            self.effective_confidence_bps,
            field_name="effective_confidence_bps",
            min_value=BPS_MIN,
            max_value=BPS_MAX,
        )
        hard_cap = compute_effective_triage_confidence_bps(BPS_MAX, self.clamp_reasons)
        if self.clamp_reasons and conf > hard_cap:
            raise CorpusTriageContractError(
                CorpusTriageContractErrorCode.AMBER_CLAMP_FLOOR_BREACH,
                f"effective_confidence_bps={conf} breaches Band-C clamp ceiling {hard_cap}",
            )
        _require_non_empty_text(
            self.triage_rationale_summary,
            field_name="triage_rationale_summary",
            max_len=MAX_RATIONALE_SUMMARY_CHARS,
        )
        _require_immutable_tuple(self.rationale_evidence_items, field_name="rationale_evidence_items")
        if len(self.rationale_evidence_items) > MAX_EVIDENCE_ITEMS_PER_PROPOSAL:
            raise CorpusTriageContractError(
                CorpusTriageContractErrorCode.INVALID_INTEGER_FIELD,
                f"rationale_evidence_items exceeds {MAX_EVIDENCE_ITEMS_PER_PROPOSAL}",
            )
        for idx, ev in enumerate(self.rationale_evidence_items):
            if not isinstance(ev, TriageEvidenceAnchorDto):
                raise CorpusTriageContractError(
                    CorpusTriageContractErrorCode.INVALID_INTEGER_FIELD,
                    f"rationale_evidence_items[{idx}] must be TriageEvidenceAnchorDto",
                )
        _require_non_empty_text(self.adapter_name, field_name="adapter_name", max_len=128)
        if not isinstance(self.wire_schema_sha256, str) or not _SHA256_HEX_RE.match(self.wire_schema_sha256):
            raise CorpusTriageContractError(
                CorpusTriageContractErrorCode.INVALID_SHA256_HEX,
                "wire_schema_sha256 must be 64 lowercase hex chars",
            )


@dataclass(frozen=True, slots=True)
class TriageProposalBlobClaimCheckRef:
    """Canonical claim-check reference for spilled large triage proposals (`> 12288` B)."""

    container_name: str
    blob_name: str
    claim_check_uri: str
    proposal_sha256: str
    original_byte_length: int
    spill_status: TriageBlobSpillStatus = TriageBlobSpillStatus.SPILLED_CLAIM_CHECK_BLOB

    def __post_init__(self) -> None:
        if self.container_name != CANONICAL_TRIAGE_PROPOSAL_BLOB_CONTAINER:
            raise CorpusTriageContractError(
                CorpusTriageContractErrorCode.INVALID_SPILL_URI,
                f"container_name must be '{CANONICAL_TRIAGE_PROPOSAL_BLOB_CONTAINER}'",
            )
        if not _SHA256_HEX_RE.match(self.proposal_sha256):
            raise CorpusTriageContractError(
                CorpusTriageContractErrorCode.INVALID_SHA256_HEX,
                "proposal_sha256 must be 64 lowercase hex chars",
            )
        if not _CANONICAL_SPILL_URI_RE.match(self.claim_check_uri):
            raise CorpusTriageContractError(
                CorpusTriageContractErrorCode.INVALID_SPILL_URI,
                f"claim_check_uri '{self.claim_check_uri}' fails canonical tenant-prefixed check",
            )
        expected_uri = f"blob://{self.container_name}/{self.blob_name}"
        if self.claim_check_uri != expected_uri:
            raise CorpusTriageContractError(
                CorpusTriageContractErrorCode.INVALID_SPILL_URI,
                f"claim_check_uri mismatch: expected '{expected_uri}'",
            )
        _require_strict_int(
            self.original_byte_length,
            field_name="original_byte_length",
            min_value=TRIAGE_PROPOSAL_INLINE_MAX_BYTES + 1,
            max_value=PG_BIGINT_MAX,
        )
        _require_enum(self.spill_status, TriageBlobSpillStatus, field_name="spill_status")


@dataclass(frozen=True, slots=True)
class DirectArmWakeupRequestDto:
    """Typed debounced empty-body `{}` ARM job-start request (`DirectCatalogJobWakeupPort`)."""

    tenant_id: UUID
    job_kind: DirectWakeupJobKind
    monotonic_now_seconds: Decimal
    reason_code: str

    def __post_init__(self) -> None:
        _require_uuid(self.tenant_id, field_name="tenant_id")
        _require_enum(self.job_kind, DirectWakeupJobKind, field_name="job_kind")
        if not isinstance(self.monotonic_now_seconds, Decimal) or not self.monotonic_now_seconds.is_finite():
            raise CorpusTriageContractError(
                CorpusTriageContractErrorCode.INVALID_DECIMAL_FIELD,
                "monotonic_now_seconds must be a finite Decimal",
            )
        if self.monotonic_now_seconds < Decimal("0"):
            raise CorpusTriageContractError(
                CorpusTriageContractErrorCode.INVALID_DECIMAL_FIELD,
                "monotonic_now_seconds must be >= 0",
            )
        _require_non_empty_text(self.reason_code, field_name="reason_code", max_len=64)


@dataclass(frozen=True, slots=True)
class DirectArmWakeupReceiptDto:
    """Typed outcome of a debounced ARM job-start wakeup dispatch."""

    tenant_id: UUID
    job_kind: DirectWakeupJobKind
    dispatched: bool
    debounced: bool
    target_resource_id: str | None
    http_status_code: int | None

    def __post_init__(self) -> None:
        _require_uuid(self.tenant_id, field_name="tenant_id")
        _require_enum(self.job_kind, DirectWakeupJobKind, field_name="job_kind")
        if not isinstance(self.dispatched, bool) or not isinstance(self.debounced, bool):
            raise CorpusTriageContractError(
                CorpusTriageContractErrorCode.INVALID_HTTP_DISPATCH_STATUS,
                "dispatched and debounced must be strict bool values",
            )
        if self.dispatched and self.debounced:
            raise CorpusTriageContractError(
                CorpusTriageContractErrorCode.INVALID_HTTP_DISPATCH_STATUS,
                "Wakeup receipt cannot be simultaneously dispatched and debounced",
            )
        if self.http_status_code is not None:
            _require_strict_int(
                self.http_status_code,
                field_name="http_status_code",
                min_value=100,
                max_value=599,
            )


@dataclass(frozen=True, slots=True)
class TriageReanalysisRequestDto:
    """Typed request for cohort-wide or targeted UPG-02 non-destructive re-triage (`Rs. 0` OCR)."""

    tenant_id: UUID
    scope: CorpusReTriageScope
    batch_id: UUID | None = None
    artifact_ids: tuple[UUID, ...] = ()
    expected_family_epochs: tuple[tuple[str, int], ...] = ()
    dispatch_mode: TriageExecutionDispatchMode = TriageExecutionDispatchMode.ASYNC_WORKER_JOB
    job_kind: SupplyReanalysisJobKind = SupplyReanalysisJobKind.CORPUS_TRIAGE_REANALYZE
    non_destructive_diff_only: bool = True

    def __post_init__(self) -> None:
        _require_uuid(self.tenant_id, field_name="tenant_id")
        _require_optional_uuid(self.batch_id, field_name="batch_id")
        _require_enum(self.scope, CorpusReTriageScope, field_name="scope")
        _require_enum(self.dispatch_mode, TriageExecutionDispatchMode, field_name="dispatch_mode")
        _require_enum(self.job_kind, SupplyReanalysisJobKind, field_name="job_kind")
        if not isinstance(self.non_destructive_diff_only, bool):
            raise CorpusTriageContractError(
                CorpusTriageContractErrorCode.INVALID_ENUM_LITERAL,
                "non_destructive_diff_only must be a strict bool",
            )
        _require_uuid_tuple(self.artifact_ids, field_name="artifact_ids")
        if len(self.artifact_ids) > MAX_TARGETED_REANALYSIS_ARTIFACTS:
            raise CorpusTriageContractError(
                CorpusTriageContractErrorCode.TARGETED_ARTIFACTS_LIMIT_EXCEEDED,
                f"artifact_ids length {len(self.artifact_ids)} exceeds {MAX_TARGETED_REANALYSIS_ARTIFACTS}",
            )
        if self.scope == CorpusReTriageScope.TARGETED_ARTIFACTS and not self.artifact_ids:
            raise CorpusTriageContractError(
                CorpusTriageContractErrorCode.EMPTY_TARGETED_ARTIFACTS,
                "TARGETED_ARTIFACTS scope requires >= 1 artifact_id",
            )
        _validate_family_epoch_pairs(self.expected_family_epochs, field_name="expected_family_epochs")


@dataclass(frozen=True, slots=True)
class TriageReanalysisRunReceiptDto:
    """Typed HTTP 202 / 200 receipt returned after fenced 062 enqueue + ARM wakeup."""

    reanalysis_run_id: UUID
    tenant_id: UUID
    scope: CorpusReTriageScope
    job_kind: SupplyReanalysisJobKind
    status: TriageReanalysisRunStatus
    http_status_code: int
    enqueued_artifact_count: int
    affected_batch_ids: tuple[UUID, ...]
    arm_wakeup_receipt: DirectArmWakeupReceiptDto
    committed_wal_lsn: str | None = None

    def __post_init__(self) -> None:
        _require_uuid(self.reanalysis_run_id, field_name="reanalysis_run_id")
        _require_uuid(self.tenant_id, field_name="tenant_id")
        _require_enum(self.scope, CorpusReTriageScope, field_name="scope")
        _require_enum(self.job_kind, SupplyReanalysisJobKind, field_name="job_kind")
        _require_enum(self.status, TriageReanalysisRunStatus, field_name="status")
        status_code = _require_strict_int(self.http_status_code, field_name="http_status_code")
        if status_code not in (200, 202):
            raise CorpusTriageContractError(
                CorpusTriageContractErrorCode.INVALID_HTTP_DISPATCH_STATUS,
                f"http_status_code must be 200 or 202, got {status_code}",
            )
        _require_strict_int(
            self.enqueued_artifact_count,
            field_name="enqueued_artifact_count",
            min_value=0,
            max_value=PG_INT4_MAX,
        )
        _require_uuid_tuple(self.affected_batch_ids, field_name="affected_batch_ids")
        if not isinstance(self.arm_wakeup_receipt, DirectArmWakeupReceiptDto):
            raise CorpusTriageContractError(
                CorpusTriageContractErrorCode.INVALID_HTTP_DISPATCH_STATUS,
                "arm_wakeup_receipt must be DirectArmWakeupReceiptDto",
            )
        _validate_optional_wal_lsn(self.committed_wal_lsn)


@dataclass(frozen=True, slots=True)
class TriageReanalysisCandidateDiffDto:
    """Isolated before/after candidate diff row persisted in `supply_triage_reanalysis_candidates`."""

    candidate_id: UUID
    reanalysis_run_id: UUID
    artifact_id: UUID
    disposition: TriageReanalysisCandidateDisposition
    family_code: str
    variant_partition_key: str
    before_role: str | None
    after_role: str | None
    before_units: tuple[int, ...]
    after_units: tuple[int, ...]
    before_display_title: str | None
    after_display_title: str | None
    before_confidence_bps: int | None
    after_confidence_bps: int
    proposal_spill_ref: TriageProposalBlobClaimCheckRef | None
    summary_note: str

    def __post_init__(self) -> None:
        _require_uuid(self.candidate_id, field_name="candidate_id")
        _require_uuid(self.reanalysis_run_id, field_name="reanalysis_run_id")
        _require_uuid(self.artifact_id, field_name="artifact_id")
        _require_enum(self.disposition, TriageReanalysisCandidateDisposition, field_name="disposition")
        _require_non_empty_text(self.family_code, field_name="family_code", max_len=64)
        _require_non_empty_text(self.variant_partition_key, field_name="variant_partition_key", max_len=64)
        if self.before_role is not None and self.before_role not in VALID_SLICE_AUTHORITY_ROLES:
            raise CorpusTriageContractError(
                CorpusTriageContractErrorCode.INVALID_ENUM_LITERAL,
                f"Unknown before_role '{self.before_role}'",
            )
        if self.after_role is not None and self.after_role not in VALID_SLICE_AUTHORITY_ROLES:
            raise CorpusTriageContractError(
                CorpusTriageContractErrorCode.INVALID_ENUM_LITERAL,
                f"Unknown after_role '{self.after_role}'",
            )
        _require_optional_strictly_increasing_units(self.before_units, field_name="before_units")
        _require_optional_strictly_increasing_units(self.after_units, field_name="after_units")
        if self.before_confidence_bps is not None:
            _require_strict_int(
                self.before_confidence_bps,
                field_name="before_confidence_bps",
                min_value=BPS_MIN,
                max_value=BPS_MAX,
            )
        _require_strict_int(
            self.after_confidence_bps,
            field_name="after_confidence_bps",
            min_value=BPS_MIN,
            max_value=BPS_MAX,
        )
        if self.proposal_spill_ref is not None and not isinstance(
            self.proposal_spill_ref, TriageProposalBlobClaimCheckRef
        ):
            raise CorpusTriageContractError(
                CorpusTriageContractErrorCode.INVALID_SPILL_URI,
                "proposal_spill_ref must be TriageProposalBlobClaimCheckRef or None",
            )
        _require_non_empty_text(self.summary_note, field_name="summary_note", max_len=480)


@dataclass(frozen=True, slots=True)
class TriageReanalysisDiffSummaryDto:
    """Deterministic aggregate summary of a non-destructive UPG-02 re-triage run."""

    reanalysis_run_id: UUID
    tenant_id: UUID
    total_candidates: int
    unchanged_count: int
    added_count: int
    removed_count: int
    modified_count: int
    identity_or_prefix_changed_count: int
    quarantined_count: int
    requires_steward_confirmation: bool
    expected_family_epochs: tuple[tuple[str, int], ...]

    def __post_init__(self) -> None:
        _require_uuid(self.reanalysis_run_id, field_name="reanalysis_run_id")
        _require_uuid(self.tenant_id, field_name="tenant_id")
        counts = (
            _require_strict_int(self.unchanged_count, field_name="unchanged_count", min_value=0, max_value=PG_INT4_MAX),
            _require_strict_int(self.added_count, field_name="added_count", min_value=0, max_value=PG_INT4_MAX),
            _require_strict_int(self.removed_count, field_name="removed_count", min_value=0, max_value=PG_INT4_MAX),
            _require_strict_int(self.modified_count, field_name="modified_count", min_value=0, max_value=PG_INT4_MAX),
            _require_strict_int(
                self.identity_or_prefix_changed_count,
                field_name="identity_or_prefix_changed_count",
                min_value=0,
                max_value=PG_INT4_MAX,
            ),
            _require_strict_int(self.quarantined_count, field_name="quarantined_count", min_value=0, max_value=PG_INT4_MAX),
        )
        total = _require_strict_int(
            self.total_candidates,
            field_name="total_candidates",
            min_value=0,
            max_value=PG_INT4_MAX,
        )
        if total != sum(counts):
            raise CorpusTriageContractError(
                CorpusTriageContractErrorCode.INVALID_INTEGER_FIELD,
                f"total_candidates={total} != sum(disposition_counts)={sum(counts)}",
            )
        if not isinstance(self.requires_steward_confirmation, bool):
            raise CorpusTriageContractError(
                CorpusTriageContractErrorCode.INVALID_INTEGER_FIELD,
                "requires_steward_confirmation must be bool",
            )
        _validate_family_epoch_pairs(self.expected_family_epochs, field_name="expected_family_epochs")


@dataclass(frozen=True, slots=True)
class TriageReanalysisCommitRequestDto:
    """Steward explicit OCC confirmation payload applying selected 062 candidates to live slices."""

    tenant_id: UUID
    reanalysis_run_id: UUID
    approved_candidate_ids: tuple[UUID, ...]
    expected_family_epochs: tuple[tuple[str, int], ...]
    steward_rationale: str

    def __post_init__(self) -> None:
        _require_uuid(self.tenant_id, field_name="tenant_id")
        _require_uuid(self.reanalysis_run_id, field_name="reanalysis_run_id")
        _require_uuid_tuple(self.approved_candidate_ids, field_name="approved_candidate_ids")
        if not self.approved_candidate_ids:
            raise CorpusTriageContractError(
                CorpusTriageContractErrorCode.EMPTY_TARGETED_ARTIFACTS,
                "approved_candidate_ids must contain >= 1 candidate_id",
            )
        _validate_family_epoch_pairs(self.expected_family_epochs, field_name="expected_family_epochs")
        _require_non_empty_text(self.steward_rationale, field_name="steward_rationale", max_len=600)


@dataclass(frozen=True, slots=True)
class CorpusTriageRunSummaryDto:
    """Typed Ring-1 replacement for untyped JsonObject on CorpusTriageUseCasePort."""

    tenant_id: UUID
    batch_id: UUID | None
    scope: CorpusReTriageScope
    evaluated_count: int
    green_staged_count: int
    amber_parked_count: int
    quarantined_count: int
    cas_conflict_demoted_count: int
    spilled_proposal_count: int
    adapter_name: str
    committed_wal_lsn: str | None = None

    def __post_init__(self) -> None:
        _require_uuid(self.tenant_id, field_name="tenant_id")
        _require_optional_uuid(self.batch_id, field_name="batch_id")
        _require_enum(self.scope, CorpusReTriageScope, field_name="scope")
        _require_strict_int(self.evaluated_count, field_name="evaluated_count", min_value=0, max_value=PG_INT4_MAX)
        _require_strict_int(self.green_staged_count, field_name="green_staged_count", min_value=0, max_value=PG_INT4_MAX)
        _require_strict_int(self.amber_parked_count, field_name="amber_parked_count", min_value=0, max_value=PG_INT4_MAX)
        _require_strict_int(self.quarantined_count, field_name="quarantined_count", min_value=0, max_value=PG_INT4_MAX)
        _require_strict_int(
            self.cas_conflict_demoted_count,
            field_name="cas_conflict_demoted_count",
            min_value=0,
            max_value=PG_INT4_MAX,
        )
        _require_strict_int(
            self.spilled_proposal_count,
            field_name="spilled_proposal_count",
            min_value=0,
            max_value=PG_INT4_MAX,
        )
        _require_non_empty_text(self.adapter_name, field_name="adapter_name", max_len=128)
        _validate_optional_wal_lsn(self.committed_wal_lsn)


def validate_reanalysis_commit_cas(
    expected_family_epochs: tuple[tuple[str, int], ...],
    live_family_epochs: tuple[tuple[str, int], ...],
) -> tuple[bool, tuple[str, ...]]:
    """Pure deterministic OCC CAS comparison returning `(cas_ok, sorted_stale_family_codes)`."""
    _validate_family_epoch_pairs(expected_family_epochs, field_name="expected_family_epochs")
    _validate_family_epoch_pairs(live_family_epochs, field_name="live_family_epochs")
    live_map = dict(live_family_epochs)
    stale: list[str] = []
    for fam, expected_ep in sorted(expected_family_epochs, key=lambda pair: pair[0]):
        actual_ep = live_map.get(fam)
        if actual_ep is None or actual_ep != expected_ep:
            stale.append(fam)
    return (len(stale) == 0, tuple(stale))


def build_triage_reanalysis_diff_summary(
    *,
    reanalysis_run_id: UUID,
    tenant_id: UUID,
    candidates: tuple[TriageReanalysisCandidateDiffDto, ...],
    expected_family_epochs: tuple[tuple[str, int], ...],
) -> TriageReanalysisDiffSummaryDto:
    """Aggregates isolated candidate diffs into a Steward-ready summary record."""
    _require_uuid(reanalysis_run_id, field_name="reanalysis_run_id")
    _require_uuid(tenant_id, field_name="tenant_id")
    _require_immutable_tuple(candidates, field_name="candidates")
    unchanged = 0
    added = 0
    removed = 0
    modified = 0
    identity_changed = 0
    quarantined = 0
    for idx, item in enumerate(candidates):
        if not isinstance(item, TriageReanalysisCandidateDiffDto):
            raise CorpusTriageContractError(
                CorpusTriageContractErrorCode.INVALID_LEASE_PARAMETERS,
                f"candidates[{idx}] must be TriageReanalysisCandidateDiffDto",
            )
        if item.reanalysis_run_id != reanalysis_run_id:
            raise CorpusTriageContractError(
                CorpusTriageContractErrorCode.INVALID_LEASE_PARAMETERS,
                f"Candidate {item.candidate_id} belongs to run {item.reanalysis_run_id}, expected {reanalysis_run_id}",
            )
        if item.disposition == TriageReanalysisCandidateDisposition.UNCHANGED:
            unchanged += 1
        elif item.disposition == TriageReanalysisCandidateDisposition.SLICE_ADDED:
            added += 1
        elif item.disposition == TriageReanalysisCandidateDisposition.SLICE_REMOVED:
            removed += 1
        elif item.disposition == TriageReanalysisCandidateDisposition.SLICE_MODIFIED:
            modified += 1
        elif item.disposition == TriageReanalysisCandidateDisposition.IDENTITY_OR_PREFIX_CHANGED:
            identity_changed += 1
        else:
            quarantined += 1
    total = len(candidates)
    return TriageReanalysisDiffSummaryDto(
        reanalysis_run_id=reanalysis_run_id,
        tenant_id=tenant_id,
        total_candidates=total,
        unchanged_count=unchanged,
        added_count=added,
        removed_count=removed,
        modified_count=modified,
        identity_or_prefix_changed_count=identity_changed,
        quarantined_count=quarantined,
        requires_steward_confirmation=(total > unchanged),
        expected_family_epochs=expected_family_epochs,
    )

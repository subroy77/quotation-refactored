"""Ring 3A Driven Ports for Cartridge Bundle Archive, Zero-History Crucible, Job Wakeup, Retrieval & FinOps Meters.

Pure Python 3.12 Protocols (`0` SDK/I/O imports, `0` `typing.Any`, `0` floats, `0` coordinate warts).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_EVEN
from enum import StrEnum
from typing import Protocol, runtime_checkable
from uuid import UUID

from src.core.contexts.catalog_stewardship.epoch_release.epoch_seal_verifier import (
    NotaryKeyRecord,
    TwoLinkMountVerificationResult,
)
from src.core.contexts.catalog_stewardship.epoch_release.zero_history_family_crucible import (
    ZeroHistoryFamilyCrucibleScorecard,
)
from src.core.contexts.catalog_stewardship.ontology_and_morphology.hybrid_retrieval_contract import (
    HybridRetrievalMode,
    RetrievalCardFacetKind,
)
from src.core.contexts.catalog_stewardship.studio_curation.market_channel_lens import (
    MarketChannelLensSpec,
)
from src.core.contexts.platform_operations.finops_calculator import MICRO_UNITS_PER_RUPEE
from src.core.shared_kernel.primitives import JsonObject
from src.core.shared_kernel.supply.supply_assembly_kernel_contracts import EmbeddingSpaceContract


class RetrievalExecutionMode(StrEnum):
    HYBRID_1536D_RRF = "HYBRID_1536D_RRF"            # 4000 dense / 3500 lexical / 2500 graph (HEAD lock)
    OFFLINE_LEXICAL_GRAPH_RRF = "OFFLINE_LEXICAL_GRAPH_RRF"  # 5500 lexical / 4500 graph (HEAD lock)
    MMAP_WORM_BUNDLE_REPLAY = "MMAP_WORM_BUNDLE_REPLAY"      # Cache-Erase Equivalent .tar.zst replay


class AliasMatchScope(StrEnum):
    PARTNER_SCOPED = "PARTNER_SCOPED"
    TIER0_PREFIX_NORMALIZED = "TIER0_PREFIX_NORMALIZED"
    GLOBAL_CARTRIDGE = "GLOBAL_CARTRIDGE"
    NONE = "NONE"


@dataclass(frozen=True, slots=True)
class CatalogRetrievalQuery:
    tenant_id: UUID
    cartridge_epoch_sha: str            # CHAR(64) LIST partition pruning key (029_...sql:515)
    pinned_activation_seq: int          # Monotonic rollback/cutover lineage (demand_quote_revisions)
    query_text: str
    normalized_tokens: tuple[str, ...] = ()
    raw_model_hint: str | None = None
    phase_hint: str | None = None
    market_channel_code: str | None = None   # MarketChannelLensSpec visibility filter (market_channel_lens.py:27, Q-SS-38)
    partner_profile_id: UUID | None = None   # None => fail-closed 0-row skip on partner_scoped_lexical_aliases
    dense_query_vector: tuple[Decimal, ...] | None = None
    expected_embedding_space_id: str | None = None
    top_k: int = 5


@dataclass(frozen=True, slots=True)
class RankedCatalogCandidate:
    family_code: str
    model_prefix: str | None
    fused_score_scaled_int: int         # Exact micro-point score from hybrid_retrieval_contract.py (0..16,393)
    rrf_score_bps: int                  # Deterministic integer norm: (fused_score_scaled_int * 10_000) // max_possible_rrf_int (0..10000)
    best_dense_rank: int | None
    best_lexical_rank: int | None
    best_graph_rank: int | None
    winning_facet: RetrievalCardFacetKind
    matched_alias_scope: AliasMatchScope
    matched_alias_id: UUID | None = None


@dataclass(frozen=True, slots=True)
class CatalogRetrievalResult:
    candidates: tuple[RankedCatalogCandidate, ...]
    execution_mode: RetrievalExecutionMode
    rrf_profile: HybridRetrievalMode
    elapsed_ms: int
    fallback_reason: str | None = None  # Logged into Q-DS-34 Glassbox receipt when degraded


@dataclass(frozen=True, slots=True)
class ArmSkuUsageHoursSample:
    """CSP `ARM SKU x hours` fallback sample when subscription-level CostManagement API is restricted."""

    resource_label: str
    arm_sku_name: str
    hours_elapsed: Decimal
    unit_rate_inr_per_hour: Decimal

    @property
    def total_micro_inr(self) -> int:
        raw = (self.hours_elapsed * self.unit_rate_inr_per_hour * Decimal(MICRO_UNITS_PER_RUPEE)).quantize(
            Decimal("1"),
            rounding=ROUND_HALF_EVEN,
        )
        return int(raw)


@runtime_checkable
class CartridgeBundleArchivePort(Protocol):
    """Driven Port (#24): Unidirectional `.tar.zst` cartridge bundle assembly, verification & warm-ring mount (`Q-SS-34`, `Q-SS-51`)."""

    @property
    def expected_environment_issuer_id(self) -> str: ...

    @property
    def expected_issuer_id(self) -> str: ...

    def register_notary_key(
        self,
        record: NotaryKeyRecord,
        *,
        tenant_id: UUID | None = None,
    ) -> None: ...

    def transition_notary_key_state(
        self,
        key_id: str,
        new_state: str,
        *,
        tenant_id: UUID | None = None,
    ) -> NotaryKeyRecord: ...

    async def transition_notary_key_state_async(
        self,
        key_id: str,
        new_state: str,
        *,
        tenant_id: UUID | None = None,
    ) -> NotaryKeyRecord: ...

    def list_keyring(
        self,
        tenant_id: UUID | None = None,
    ) -> tuple[NotaryKeyRecord, ...]: ...

    def get_tenant_mount_health(
        self,
        tenant_id: UUID,
    ) -> TwoLinkMountVerificationResult: ...

    def assemble_and_seal_tar_zst_bundle(
        self,
        *,
        tenant_id: UUID,
        cartridge_epoch_id: str,
        entries_by_path: Mapping[str, bytes],
    ) -> tuple[str, str, bytes]: ...

    def verify_and_extract_bundle(
        self,
        *,
        bundle_bytes: bytes,
        expected_bundle_sha256: str,
        expected_environment_issuer_id: str | None = None,
        expected_tenant_id: UUID | None = None,
    ) -> Mapping[str, bytes]: ...

    def mount_bundle_into_warm_ring(
        self,
        *,
        tenant_id: UUID,
        blob_uri: str,
        bundle_bytes: bytes,
        expected_bundle_sha256: str,
        open_quote_draft_refcount: int = 0,
        has_active_safety_recall: bool = False,
    ) -> object: ...

    def mark_epoch_safety_recalled(
        self,
        tenant_id: UUID,
        epoch_id: str,
    ) -> None: ...

    def list_warm_ring_status(
        self,
        tenant_id: UUID,
    ) -> Sequence[JsonObject]: ...

    def clear_warm_ring_for_cache_erase_equivalence(
        self,
        tenant_id: UUID | None = None,
    ) -> None: ...

    def get_active_retriever_for_tenant(
        self,
        tenant_id: UUID,
        *,
        lenses_by_code: Mapping[str, MarketChannelLensSpec] | None = None,
    ) -> CatalogRetrievalPort | None: ...

    async def persist_worm_bundle_to_blob_vault_async(
        self,
        *,
        tenant_id: UUID,
        blob_uri: str,
        bundle_bytes: bytes,
        retention_years: int = 7,
    ) -> str: ...


@runtime_checkable
class ZeroHistoryCrucibleRunnerPort(Protocol):
    """Driven Port: Executes the 20-probe 4-stratum synthetic crucible for `< 3`-history families (`Q-SS-33`)."""

    def evaluate_family_crucible(
        self,
        *,
        tenant_id: UUID,
        build_id: UUID,
        family_code: str,
        precedent_case_count: int,
    ) -> ZeroHistoryFamilyCrucibleScorecard: ...


@runtime_checkable
class DirectCatalogJobWakeupPort(Protocol):
    """Driven Port: Emits debounced (`10s`), empty-body `{}` ARM job-start wakeups to scale-to-zero ACA jobs (`Q-SS-37`)."""

    def request_debounced_job_start(
        self,
        *,
        tenant_id: UUID,
        job_kind: str,
        monotonic_now_seconds: Decimal,
    ) -> bool: ...

    async def request_debounced_job_start_async(
        self,
        *,
        tenant_id: UUID,
        job_kind: str,
        monotonic_now_seconds: Decimal,
    ) -> bool: ...


@runtime_checkable
class CatalogRetrievalPort(Protocol):
    """Driven Port: Unified PG16 `HNSW + GIN` & local `.tar.zst` `mmap` family retrieval (`Q-SS-35`, `Q-DS-09`)."""

    async def retrieve_candidates(
        self,
        query: CatalogRetrievalQuery,
    ) -> CatalogRetrievalResult: ...


@runtime_checkable
class EmbeddingBatchProviderPort(Protocol):
    """Driven Port (#25): Batch vector embedding provider for 4-facet family retrieval cards."""

    @property
    def embedding_space_id(self) -> str: ...

    @property
    def embedding_dimensions(self) -> int: ...

    def get_embedding_space_contract(self) -> EmbeddingSpaceContract: ...

    async def embed_texts_batch(
        self,
        *,
        tenant_id: UUID,
        texts: Sequence[str],
    ) -> tuple[tuple[Decimal, ...], ...]: ...


@runtime_checkable
class PricingRetailMetersPort(Protocol):
    """Driven Port: Fetches public INR retail rate cards for FinOps rate-card calibration."""

    async def fetch_retail_prices_inr(self) -> JsonObject: ...


@runtime_checkable
class CostManagementActualsPort(Protocol):
    """Driven Port: Queries billed INR actuals or CSP `ARM SKU x hours` samples."""

    async def query_billing_period_actuals_inr(
        self,
        *,
        billing_period_yyyymm: str,
    ) -> Decimal | None: ...


class EmbeddingRateLimitError(RuntimeError):
    """The embedding provider answered HTTP 429 (rate limited). Callers may fall back to lexical retrieval."""


class EmbeddingTransportUnavailableError(RuntimeError):
    """The embedding provider could not be reached, timed out, or answered a transient 5xx."""


__all__: tuple[str, ...] = (
    "AliasMatchScope",
    "EmbeddingRateLimitError",
    "EmbeddingTransportUnavailableError",
    "ArmSkuUsageHoursSample",
    "CartridgeBundleArchivePort",
    "CatalogRetrievalPort",
    "CatalogRetrievalQuery",
    "CatalogRetrievalResult",
    "CostManagementActualsPort",
    "DirectCatalogJobWakeupPort",
    "EmbeddingBatchProviderPort",
    "PricingRetailMetersPort",
    "RankedCatalogCandidate",
    "RetrievalExecutionMode",
    "ZeroHistoryCrucibleRunnerPort",
)

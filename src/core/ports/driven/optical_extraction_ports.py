"""Ring 3A Driven Ports for Optical Layout Extraction & Two-Tier Page Cache (`Q-S1P-02, 08, 09, 21`).

Pure Python 3.12 Typing Protocols and frozen DTOs (`0` Cloud/DB SDK imports, `0` floats, `0` `Any`).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType
from typing import Protocol, runtime_checkable
from uuid import UUID

from src.core.contexts.catalog_stewardship.ingestion.optical_metrology_policy import (
    SupplyOpticalPolicyProfile,
)
from src.core.contexts.catalog_stewardship.ingestion.spatial_anchors import (
    PageExtractionCacheSummary,
    PdfSpatialAnchorRecord,
)
from src.core.contexts.catalog_stewardship.ingestion.upload_contracts import ReExtractMode
from src.core.ports.driven.pdf_sandbox_ports import SandboxedRenderedPageUnit


@dataclass(frozen=True, slots=True)
class ExtractedUnitRawPayload:
    """Raw layout OCR payload compressed as `.raw.json.zst` per `unit_sha256` (`Q-S1P-09` Tier 1)."""

    unit_index: int
    unit_sha256: str
    engine_fingerprint: str
    rate_card_id: str
    raw_vendor_json_zst: bytes
    input_modality: str
    http_status_code: int = 200
    latency_ms: int = 1
    attempt_seq: int = 1


@dataclass(frozen=True, slots=True)
class CachedPageLookupHit:
    """Existing page extraction cache entry returned by pre-filter."""

    unit_sha256: str
    engine_fingerprint: str
    normalizer_version: int
    extractor_version: str
    png_blob_uri: str | None
    raw_engine_blob_uri: str
    anchors_blob_uri: str
    structural_digest_json: str
    anchor_count: int
    optical_conf_bps: int


@dataclass(frozen=True, slots=True)
class ClaimedOpticalExtractionJob:
    """Leased `EXTRACTING_COORDINATES` job row ready for `N = 5` fenced optical extraction."""

    job_id: str
    batch_id: str
    tenant_id: str
    artifact_id: str
    original_filename: str
    relative_path: str
    artifact_class: str
    file_sha256: str
    source_blob_uri: str
    extraction_gen: int
    reextract_mode: ReExtractMode
    lease_token: int
    completed_units: int
    total_units: int
    w3c_traceparent: str


@dataclass(frozen=True, slots=True)
class PersistedUnitCheckpointInput:
    """Per-page payload committed inside an `N <= 5` fenced optical extraction checkpoint."""

    unit_index: int
    unit_sha256: str
    engine_fingerprint: str
    normalizer_version: int
    png_blob_uri: str
    raw_engine_blob_uri: str
    anchors_blob_uri: str
    structural_digest_json: str
    optical_signal_flags_json: str
    optical_conf_bps: int
    anchors: tuple[PdfSpatialAnchorRecord, ...]
    inline_coord_payloads_json: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class SinglePageOpticalAnchorsSnapshot:
    """Single-page lazy optical summary & SQL anchors (`GET /artifacts/{id}/pages/{page}/anchors`, `< 1 ms`)."""

    tenant_id: str
    artifact_id: str
    extraction_gen: int
    page_summary: PageExtractionCacheSummary
    anchors: tuple[PdfSpatialAnchorRecord, ...]


@dataclass(frozen=True, slots=True)
class ArtifactOpticalStudioManifest:
    """Complete per-artifact page + anchor provenance payload served to Catalog Studio & Quotation Workbench."""

    tenant_id: str
    artifact_id: str
    original_filename: str
    file_sha256: str
    artifact_status: str
    extraction_gen: int
    active_extractor_version: str
    page_count: int
    billed_pages_count: int
    cache_avoided_pages_count: int
    billed_micro_inr: int
    avoided_micro_inr: int
    formatted_billed_inr: str
    formatted_avoided_inr: str
    pages: tuple[PageExtractionCacheSummary, ...]
    anchors_by_page: Mapping[int, tuple[PdfSpatialAnchorRecord, ...]]

    def __post_init__(self) -> None:
        if not isinstance(self.anchors_by_page, MappingProxyType):
            object.__setattr__(
                self,
                "anchors_by_page",
                MappingProxyType({int(k): tuple(v) for k, v in self.anchors_by_page.items()}),
            )


@runtime_checkable
class CatalogCoordinateExtractorPort(Protocol):
    """Driven Port (`Q-S1P-21`): Unified `Azure DI S0`, `[offline]` `Docling`, & Fake OCR Port."""

    @property
    def engine_fingerprint(self) -> str: ...

    @property
    def rate_card_id(self) -> str: ...

    async def extract_uncached_batch(
        self,
        *,
        fontless_raster_pdf_bytes: bytes | None,
        units: Sequence[SandboxedRenderedPageUnit],
    ) -> Sequence[ExtractedUnitRawPayload]: ...


@runtime_checkable
class OpticalExtractionRepositoryPort(Protocol):
    """Driven Port (`Q-S1P-02, 08, 09`): Two-Tier Page Cache, `N = 5` Fenced Checkpointing & Studio Read Port."""

    async def enqueue_optical_extraction(
        self,
        *,
        tenant_id: UUID,
        batch_id: UUID | None = None,
        artifact_id: UUID | None = None,
        reextract_mode: ReExtractMode = ReExtractMode.NONE_SKIP_DUPLICATE,
        wake_keda_background: bool = False,
        only_below_algo_rev: int | None = None,
    ) -> int: ...

    async def claim_next_optical_job(
        self,
        tenant_id: UUID,
        *,
        worker_id: str,
        lease_ttl_seconds: int = 90,
        batch_id_filter: UUID | None = None,
        artifact_id_filter: UUID | None = None,
    ) -> ClaimedOpticalExtractionJob | None: ...

    async def lookup_cached_units(
        self,
        tenant_id: UUID,
        *,
        engine_fingerprint: str,
        unit_hashes: tuple[str, ...],
    ) -> Mapping[str, tuple[CachedPageLookupHit, ...]]: ...

    async def checkpoint_optical_subbatch(
        self,
        *,
        tenant_id: UUID,
        job_id: UUID,
        artifact_id: UUID,
        extraction_gen: int,
        lease_token: int,
        lease_ttl_seconds: int,
        completed_units: int,
        total_units: int,
        units: tuple[PersistedUnitCheckpointInput, ...],
    ) -> None: ...

    async def complete_optical_job_quiescent(
        self,
        *,
        tenant_id: UUID,
        job_id: UUID,
        artifact_id: UUID,
        extraction_gen: int,
        lease_token: int,
        page_count: int,
        extractor_version: str,
    ) -> None: ...

    async def halt_optical_job_deterministic(
        self,
        *,
        tenant_id: UUID,
        job_id: UUID,
        lease_token: int,
        target_status: str,
        error_code: str,
    ) -> None: ...

    async def record_ephemeral_unlocked_derivative(
        self,
        *,
        tenant_id: UUID,
        artifact_id: UUID,
        sanitized_blob_uri: str,
        page_count: int,
    ) -> int: ...

    async def get_artifact_optical_manifest(
        self,
        tenant_id: UUID,
        *,
        artifact_id: UUID,
        focus_page_only: int | None = None,
    ) -> ArtifactOpticalStudioManifest | None: ...

    async def get_artifact_single_page_anchors(
        self,
        tenant_id: UUID,
        *,
        artifact_id: UUID,
        unit_index: int,
    ) -> SinglePageOpticalAnchorsSnapshot | None: ...

    async def find_active_optical_batch_ids(
        self,
        tenant_id: UUID,
        *,
        artifact_id: UUID | None = None,
    ) -> tuple[str, ...]: ...

    async def escalate_queued_optical_to_keda(
        self,
        tenant_id: UUID,
        *,
        batch_id: UUID | None = None,
        artifact_id: UUID | None = None,
    ) -> int: ...

    async def get_cached_page_png_uri(
        self,
        tenant_id: UUID,
        *,
        unit_sha256: str,
    ) -> str | None: ...

    async def get_active_optical_policy(
        self,
        tenant_id: UUID,
    ) -> SupplyOpticalPolicyProfile: ...


SupplyCoordinateExtractorPort = CatalogCoordinateExtractorPort
SupplyOpticalExtractionRepositoryPort = OpticalExtractionRepositoryPort

__all__: tuple[str, ...] = (
    "ArtifactOpticalStudioManifest",
    "CachedPageLookupHit",
    "CatalogCoordinateExtractorPort",
    "ClaimedOpticalExtractionJob",
    "ExtractedUnitRawPayload",
    "OpticalExtractionRepositoryPort",
    "PersistedUnitCheckpointInput",
    "SinglePageOpticalAnchorsSnapshot",
    "SupplyCoordinateExtractorPort",
    "SupplyOpticalExtractionRepositoryPort",
)

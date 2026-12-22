"""Ring 3A Driving Ports for Catalog Source Upload, Corpus Triage, Discovery & Proposal Templates.

Pure Python 3.12 Typing Protocols (`0` external SDKs, `0` floats, `0` `Any`).
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Mapping, Sequence
from typing import Protocol, runtime_checkable
from uuid import UUID

from src.core.contexts.catalog_stewardship.ingestion.corpus_triage_policy import (
    BatchTriageQueueSnapshot,
    ReadyTriagePageSnapshot,
    StewardTriageReproposalResult,
    StewardTriageResolutionCommand,
)
from src.core.contexts.catalog_stewardship.ingestion.ingestion_outbox_events import (
    CohortBarrierStatusSnapshot,
    CohortRatificationOutcome,
    DiscoveredExternalCandidateRecord,
    ExternalConnectorKind,
    ExternalConnectorRecord,
    JobExclusionOutcome,
    OutboxSummarySnapshot,
)
from src.core.contexts.catalog_stewardship.ingestion.source_ingestion_contracts import (
    SupplyArtifactClass,
    SupplyIngestionDoorKind,
)
from src.core.contexts.catalog_stewardship.ingestion.upload_contracts import (
    CandidateFileHashCheck,
    PreFlightBatchPlan,
    ReExtractMode,
    SupplyBatchProgressSnapshot,
    SupplyIngestionJobSummary,
    SupplySourceArtifactRecord,
)
from src.core.contexts.proposal_closure.output_template_contracts import (
    BuyerTurnaroundCellMapping,
    BuyerTurnaroundFillReport,
    CorporateTemplateAssetDescriptor,
    MarketProfileScope,
    TemplateArtifactSlot,
    TemplatePackBindingRecord,
)
from src.core.ports.driven.catalog_ingestion_ports import QuarantineSasGrant
from src.core.ports.driven.corpus_triage_ports import StewardTriageResolutionOutcome
from src.core.ports.driven.optical_extraction_ports import (
    ArtifactOpticalStudioManifest,
    SinglePageOpticalAnchorsSnapshot,
)
from src.core.shared_kernel.identity_and_governance import AuthenticatedPrincipal
from src.core.shared_kernel.primitives import JsonObject
from src.core.shared_kernel.supply.supply_triage_contracts import (
    CorpusTriageRunSummaryDto,
    TriageReanalysisCandidateDiffDto,
    TriageReanalysisCommitRequestDto,
    TriageReanalysisDiffSummaryDto,
    TriageReanalysisRequestDto,
    TriageReanalysisRunReceiptDto,
)


@runtime_checkable
class SourceUploadUseCasePort(Protocol):
    """Inbound Driving Port for 3-Door Catalog Source Arrival, Quarantine SAS & Optical Manifests."""

    async def preflight_upload_batch(
        self,
        principal: AuthenticatedPrincipal,
        *,
        door_kind: SupplyIngestionDoorKind,
        batch_label: str,
        reextract_mode: ReExtractMode,
        w3c_traceparent: str,
        candidates: tuple[CandidateFileHashCheck, ...],
    ) -> PreFlightBatchPlan: ...

    async def upload_inline_quarantine_file(
        self,
        principal: AuthenticatedPrincipal,
        *,
        batch_id: UUID,
        job_id: UUID | None,
        door_kind: SupplyIngestionDoorKind,
        relative_path: str,
        declared_mime_type: str,
        expected_sha256_hex: str,
        max_bytes: int,
        chunk_iter: AsyncIterator[bytes],
        explicit_artifact_class: SupplyArtifactClass | None = None,
        w3c_traceparent: str = "",
    ) -> tuple[SupplySourceArtifactRecord, SupplyIngestionJobSummary]: ...

    async def mint_sas_upload_session(
        self,
        principal: AuthenticatedPrincipal,
        *,
        batch_id: UUID,
        job_id: UUID | None,
        door_kind: SupplyIngestionDoorKind,
        artifact_class: SupplyArtifactClass,
        relative_path: str,
        declared_mime_type: str,
        declared_byte_size: int,
        client_claimed_sha256: str,
    ) -> QuarantineSasGrant: ...

    async def commit_sas_upload_session(
        self,
        principal: AuthenticatedPrincipal,
        *,
        upload_id: UUID,
        w3c_traceparent: str,
    ) -> SupplyIngestionJobSummary: ...

    async def cancel_abandoned_uploads(
        self,
        principal: AuthenticatedPrincipal,
        *,
        batch_id: UUID,
    ) -> int: ...

    async def get_batch_progress(
        self,
        tenant_id: UUID,
        *,
        batch_id: UUID,
        since_seq: int = 0,
        if_none_match: str | None = None,
    ) -> SupplyBatchProgressSnapshot | None: ...

    async def list_source_artifacts(
        self,
        tenant_id: UUID,
        *,
        limit: int = 200,
        offset: int = 0,
        search_query: str | None = None,
        status_filter: str | None = None,
        sort: str = "recent",
        folder_filter: str | None = None,
    ) -> tuple[tuple[SupplySourceArtifactRecord, ...], JsonObject]: ...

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

    async def trigger_optical_reextraction(
        self,
        principal: AuthenticatedPrincipal,
        *,
        batch_id: UUID | None = None,
        artifact_id: UUID | None = None,
        reextract_mode: ReExtractMode = ReExtractMode.RENORMALIZE_FROM_RAW_CACHE,
    ) -> int: ...


@runtime_checkable
class CorpusTriageUseCasePort(Protocol):
    """Inbound Driving Port for Catalog Corpus Triage & Signed Steward Slice Resolution."""

    async def run_corpus_triage_pass(
        self,
        tenant_id: UUID,
        *,
        batch_id: UUID | None = None,
        artifact_ids: Sequence[UUID] | None = None,
        include_already_triaged: bool = False,
        max_items: int | None = None,
    ) -> CorpusTriageRunSummaryDto | JsonObject: ...

    async def enqueue_triage_reanalysis_async(
        self,
        principal: AuthenticatedPrincipal,
        *,
        request: TriageReanalysisRequestDto,
    ) -> TriageReanalysisRunReceiptDto: ...

    async def get_triage_reanalysis_diff_summary_async(
        self,
        principal: AuthenticatedPrincipal,
        *,
        reanalysis_run_id: UUID,
    ) -> tuple[TriageReanalysisDiffSummaryDto, tuple[TriageReanalysisCandidateDiffDto, ...]]: ...

    async def commit_triage_reanalysis_candidates_async(
        self,
        principal: AuthenticatedPrincipal,
        *,
        command: TriageReanalysisCommitRequestDto,
    ) -> StewardTriageResolutionOutcome: ...

    async def get_batch_triage_queue(
        self,
        tenant_id: UUID,
        *,
        batch_id: UUID | None = None,
        include_green: bool = True,
    ) -> BatchTriageQueueSnapshot: ...

    async def list_ready_triage_page(
        self,
        tenant_id: UUID,
        *,
        batch_id: UUID | None = None,
        limit: int = 50,
        offset: int = 0,
        search_query: str | None = None,
        status_filter: str = "all",
        role_filter: str | None = None,
        group_by: str = "family",
    ) -> ReadyTriagePageSnapshot: ...

    async def resolve_steward_triage(
        self,
        principal: AuthenticatedPrincipal,
        *,
        command: StewardTriageResolutionCommand,
    ) -> StewardTriageResolutionOutcome: ...

    async def enqueue_corpus_triage_job(
        self,
        tenant_id: UUID,
        *,
        batch_id: UUID | None = None,
    ) -> tuple[int, tuple[str, ...]]: ...

    async def ask_or_repropose_steward_triage(
        self,
        principal: AuthenticatedPrincipal,
        *,
        job_id: UUID,
        steward_instruction: str,
        w3c_traceparent: str | None = None,
    ) -> StewardTriageReproposalResult: ...


@runtime_checkable
class CohortDiscoveryUseCasePort(Protocol):
    """Inbound Driving Port for Cohort Barrier Ratification, Outbox Inspection & External Discovery."""

    async def get_cohort_barrier_status(
        self,
        tenant_id: UUID,
        *,
        batch_id: UUID | None = None,
    ) -> CohortBarrierStatusSnapshot: ...

    async def ratify_cohort_barrier(
        self,
        principal: AuthenticatedPrincipal,
        *,
        batch_id: UUID | None = None,
        expected_cohort_etag: str | None = None,
        steward_note: str = "",
    ) -> CohortRatificationOutcome: ...

    async def exclude_rejected_job(
        self,
        principal: AuthenticatedPrincipal,
        *,
        job_id: UUID,
        reason_code: str,
    ) -> JobExclusionOutcome: ...

    async def get_outbox_summary(
        self,
        tenant_id: UUID,
        *,
        limit: int = 25,
        offset: int = 0,
        event_type: str | None = None,
        status_filter: str | None = None,
        search_query: str | None = None,
    ) -> OutboxSummarySnapshot: ...

    async def list_connectors(
        self,
        tenant_id: UUID,
    ) -> tuple[ExternalConnectorRecord, ...]: ...

    async def upsert_connector(
        self,
        principal: AuthenticatedPrincipal,
        *,
        connector_kind: ExternalConnectorKind,
        connector_display_name: str,
        remote_scope_locator: str,
        default_artifact_class: SupplyArtifactClass = SupplyArtifactClass.CATALOG_OR_IOM_PDF,
        is_enabled: bool = True,
    ) -> ExternalConnectorRecord: ...

    async def poll_connector_changes(
        self,
        principal: AuthenticatedPrincipal,
        *,
        connector_id: UUID,
    ) -> dict[str, int]: ...

    async def list_discovery_tray(
        self,
        tenant_id: UUID,
        *,
        include_resolved: bool = False,
        limit: int = 200,
        offset: int = 0,
        search_query: str | None = None,
        state_filter: str | None = None,
        connector_id: UUID | None = None,
    ) -> tuple[tuple[DiscoveredExternalCandidateRecord, ...], dict[str, int]]: ...

    async def admit_discovered_candidate(
        self,
        principal: AuthenticatedPrincipal,
        *,
        candidate_id: UUID,
        allow_draft_override: bool = False,
    ) -> DiscoveredExternalCandidateRecord: ...

    async def dismiss_discovered_candidate(
        self,
        principal: AuthenticatedPrincipal,
        *,
        candidate_id: UUID,
        dismiss_reason: str,
    ) -> DiscoveredExternalCandidateRecord: ...


@runtime_checkable
class ProposalTemplateUseCasePort(Protocol):
    """Inbound Driving Port for Corporate Proposal Stationery Assets & Buyer Turnaround Sheets."""

    async def list_template_assets(
        self,
        tenant_id: UUID,
        *,
        slot_role: TemplateArtifactSlot | None = None,
    ) -> tuple[CorporateTemplateAssetDescriptor, ...]: ...

    async def get_active_pack_binding(
        self,
        tenant_id: UUID,
        *,
        market_profile_scope: MarketProfileScope = MarketProfileScope.ALL_MARKETS,
    ) -> TemplatePackBindingRecord: ...

    async def upload_and_sanitize_template_asset(
        self,
        principal: AuthenticatedPrincipal,
        *,
        raw_bytes: bytes,
        filename: str,
        template_slot_role: TemplateArtifactSlot,
        market_profile_scope: MarketProfileScope = MarketProfileScope.ALL_MARKETS,
        auto_bind_active_pack: bool = True,
        expected_pack_sha256: str | None = None,
    ) -> tuple[CorporateTemplateAssetDescriptor, TemplatePackBindingRecord]: ...

    async def bind_active_template_pack_slot(
        self,
        principal: AuthenticatedPrincipal,
        *,
        template_slot_role: TemplateArtifactSlot,
        template_asset_id: UUID | None,
        market_profile_scope: MarketProfileScope = MarketProfileScope.ALL_MARKETS,
        expected_pack_sha256: str | None = None,
    ) -> TemplatePackBindingRecord: ...

    async def download_template_asset_bytes(
        self,
        tenant_id: UUID,
        *,
        template_slot_role: TemplateArtifactSlot,
        asset_sha256: str,
    ) -> bytes: ...

    def fill_buyer_turnaround_workbook(
        self,
        buyer_xlsx_bytes: bytes,
        cell_mappings: Sequence[BuyerTurnaroundCellMapping],
    ) -> tuple[bytes, BuyerTurnaroundFillReport]: ...


@runtime_checkable
class CatalogIngestionAndOpticalDrivingPort(Protocol):
    """Complete Driving Port for all 16 canonical routes in `catalog_upload_router.py` (`Q-SS-62`)."""

    async def check_upload_hashes_async(
        self,
        tenant_id: UUID,
        actor_oid: str,
        *,
        door_kind: str,
        batch_label: str,
        reextract_mode: ReExtractMode,
        w3c_traceparent: str,
        candidates: tuple[CandidateFileHashCheck, ...],
        force_sas_lane: bool = False,
        append_to_batch_id: UUID | None = None,
    ) -> tuple[PreFlightBatchPlan, str]: ...

    async def upload_inline_verified_stream_async(
        self,
        tenant_id: UUID,
        actor_oid: str,
        *,
        batch_id: UUID,
        job_id: UUID | None,
        door_kind: str,
        relative_path: str,
        declared_mime_type: str,
        expected_sha256_hex: str,
        declared_byte_size: int,
        chunk_iter: AsyncIterator[bytes],
        explicit_artifact_class: str | None = None,
        w3c_traceparent: str = "",
    ) -> tuple[SupplySourceArtifactRecord, SupplyIngestionJobSummary, str]: ...

    async def init_quarantine_sas_upload_async(
        self,
        tenant_id: UUID,
        actor_oid: str,
        *,
        batch_id: UUID,
        job_id: UUID | None,
        door_kind: str,
        artifact_class: str,
        relative_path: str,
        declared_mime_type: str,
        declared_byte_size: int,
        client_claimed_sha256: str,
    ) -> tuple[QuarantineSasGrant, str]: ...

    async def commit_quarantine_sas_upload_async(
        self,
        tenant_id: UUID,
        actor_oid: str,
        *,
        upload_id: UUID,
        wait_for_quarantine_scan: bool = False,
        defer_quarantine_scan_worker: bool = False,
        w3c_traceparent: str = "",
    ) -> tuple[SupplyIngestionJobSummary, Mapping[str, str | int | bool], str]: ...

    async def cancel_pending_batch_uploads_async(
        self,
        tenant_id: UUID,
        actor_oid: str,
        *,
        batch_id: UUID,
    ) -> tuple[int, str]: ...

    async def get_latest_upload_batch_async(
        self,
        tenant_id: UUID,
        *,
        min_wal_lsn: str | None = None,
    ) -> SupplyBatchProgressSnapshot | None: ...

    async def get_batch_progress_async(
        self,
        tenant_id: UUID,
        *,
        batch_id: UUID,
        since_seq: int = 0,
        if_none_match_tokens: tuple[str, ...] = (),
        min_wal_lsn: str | None = None,
    ) -> tuple[SupplyBatchProgressSnapshot | None, str, bool]: ...

    async def list_registered_artifacts_async(
        self,
        tenant_id: UUID,
        *,
        limit: int = 200,
        offset: int = 0,
        search_query: str | None = None,
        status_filter: str | None = None,
        sort: str = "recent",
        folder_filter: str | None = None,
        min_wal_lsn: str | None = None,
    ) -> tuple[tuple[SupplySourceArtifactRecord, ...], Mapping[str, int]]: ...

    async def trigger_optical_extraction_async(
        self,
        tenant_id: UUID,
        actor_oid: str,
        *,
        batch_id: UUID | None = None,
        artifact_id: UUID | None = None,
        execution_mode: str = "INSTANT_DRAIN",
        reextract_mode: ReExtractMode | str = "NONE_SKIP_DUPLICATE",
        wait_for_drain: bool | None = None,
        batch_cap_micro_inr: int | None = None,
        max_jobs_cap: int | None = None,
        only_below_algo_rev: int | None = None,
    ) -> tuple[ArtifactOpticalStudioManifest | None, int, Mapping[str, str | int | bool], str, bool]: ...

    async def unlock_password_protected_pdf_ephemeral_async(
        self,
        tenant_id: UUID,
        actor_oid: str,
        *,
        artifact_id: UUID,
        passphrase: str,
        wait_for_drain: bool = False,
    ) -> tuple[ArtifactOpticalStudioManifest, str]: ...

    async def get_artifact_optical_pages_async(
        self,
        tenant_id: UUID,
        *,
        artifact_id: UUID,
        focus_page: int | None = None,
        sub_span_ref: str | None = None,
        progressive: bool = False,
        min_wal_lsn: str | None = None,
    ) -> ArtifactOpticalStudioManifest | None: ...

    async def get_artifact_single_page_anchors_async(
        self,
        tenant_id: UUID,
        *,
        artifact_id: UUID,
        page_number: int,
        min_wal_lsn: str | None = None,
    ) -> SinglePageOpticalAnchorsSnapshot | None: ...

    async def get_cached_page_png_bytes_async(
        self,
        tenant_id: UUID,
        *,
        unit_sha256: str,
        if_none_match_tokens: tuple[str, ...] = (),
        min_wal_lsn: str | None = None,
    ) -> tuple[bytes | None, str, bool]: ...


@runtime_checkable
class CohortAndDiscoveryDrivingPort(Protocol):
    """Complete Driving Port for all 10 routes in `catalog_cohort_discovery_router.py` (`Q-SS-62`)."""

    async def get_cohort_barrier_status_async(
        self,
        tenant_id: UUID,
        *,
        batch_id: UUID | None = None,
        if_none_match_tokens: tuple[str, ...] = (),
        min_wal_lsn: str | None = None,
    ) -> tuple[CohortBarrierStatusSnapshot | None, str, bool]: ...

    async def ratify_cohort_barrier_async(
        self,
        tenant_id: UUID,
        actor_oid: str,
        *,
        batch_id: UUID | None = None,
        expected_cohort_etag: str | None = None,
        steward_note: str = "",
        principal: AuthenticatedPrincipal,
    ) -> tuple[CohortRatificationOutcome, str]: ...

    async def exclude_rejected_job_async(
        self,
        tenant_id: UUID,
        actor_oid: str,
        *,
        job_id: UUID,
        reason_code: str,
        principal: AuthenticatedPrincipal,
    ) -> tuple[JobExclusionOutcome, str]: ...

    async def get_outbox_summary_async(
        self,
        tenant_id: UUID,
        *,
        limit: int = 25,
        offset: int = 0,
        event_type: str | None = None,
        status_filter: str | None = None,
        search_query: str | None = None,
        min_wal_lsn: str | None = None,
    ) -> OutboxSummarySnapshot: ...

    async def get_discovery_tray_async(
        self,
        tenant_id: UUID,
        *,
        include_resolved: bool = False,
        limit: int = 200,
        offset: int = 0,
        search_query: str | None = None,
        state_filter: str | None = None,
        connector_id: UUID | None = None,
        min_wal_lsn: str | None = None,
    ) -> tuple[
        tuple[DiscoveredExternalCandidateRecord, ...],
        tuple[ExternalConnectorRecord, ...],
        Mapping[str, int],
    ]: ...

    async def upsert_discovery_connector_async(
        self,
        tenant_id: UUID,
        actor_oid: str,
        *,
        connector_kind: str,
        connector_display_name: str,
        remote_scope_locator: str,
        default_artifact_class: str,
        is_enabled: bool = True,
        principal: AuthenticatedPrincipal,
    ) -> tuple[ExternalConnectorRecord, str]: ...

    async def poll_discovery_connectors_async(
        self,
        tenant_id: UUID,
        actor_oid: str,
        *,
        connector_id: UUID | None = None,
        principal: AuthenticatedPrincipal,
    ) -> tuple[Mapping[str, int], str]: ...

    async def admit_discovered_candidates_async(
        self,
        tenant_id: UUID,
        actor_oid: str,
        *,
        candidate_ids: tuple[UUID, ...],
        allow_draft_override: bool = False,
        principal: AuthenticatedPrincipal,
    ) -> tuple[tuple[DiscoveredExternalCandidateRecord, ...], str]: ...

    async def dismiss_discovered_candidate_async(
        self,
        tenant_id: UUID,
        actor_oid: str,
        *,
        candidate_id: UUID,
        dismiss_reason: str,
        principal: AuthenticatedPrincipal,
    ) -> tuple[DiscoveredExternalCandidateRecord, str]: ...


@runtime_checkable
class ProposalTemplateStudioDrivingPort(Protocol):
    """Complete Driving Port for all 7 routes in `catalog_template_router.py` (`Q-SS-62`)."""

    async def get_stationery_studio_overview_async(
        self,
        tenant_id: UUID,
        *,
        market_profile_scope: str = "ALL_MARKETS",
        min_wal_lsn: str | None = None,
    ) -> tuple[TemplatePackBindingRecord, tuple[CorporateTemplateAssetDescriptor, ...], bool, str]: ...

    async def upload_and_sanitize_template_stream_async(
        self,
        tenant_id: UUID,
        actor_oid: str,
        *,
        filename: str,
        template_slot_role: str,
        market_profile_scope: str,
        auto_bind_active_pack: bool,
        expected_pack_sha256: str | None,
        chunk_iter: AsyncIterator[bytes],
        principal: AuthenticatedPrincipal,
    ) -> tuple[CorporateTemplateAssetDescriptor, TemplatePackBindingRecord, str]: ...

    async def bind_active_template_slot_async(
        self,
        tenant_id: UUID,
        actor_oid: str,
        *,
        template_slot_role: str,
        template_asset_id: UUID | None,
        market_profile_scope: str,
        expected_pack_sha256: str | None,
        principal: AuthenticatedPrincipal,
    ) -> tuple[TemplatePackBindingRecord, str]: ...

    async def download_clean_starter_template_async(
        self,
        tenant_id: UUID,
        *,
        slot_role: str,
    ) -> tuple[bytes, str, str]: ...

    async def render_stationery_preview_bundle_async(
        self,
        tenant_id: UUID,
        actor_oid: str,
        *,
        market_profile_scope: str,
        include_isa20_datasheet: bool = True,
        min_wal_lsn: str | None = None,
        principal: AuthenticatedPrincipal,
    ) -> tuple[UUID, int, str, str]: ...

    async def get_preview_pdf_page_png_async(
        self,
        tenant_id: UUID,
        *,
        preview_id: UUID,
        page_number: int,
        if_none_match_tokens: tuple[str, ...] = (),
        min_wal_lsn: str | None = None,
    ) -> tuple[bytes | None, str, bool]: ...

    async def download_preview_rendered_artifact_async(
        self,
        tenant_id: UUID,
        *,
        preview_id: UUID,
        artifact_format: str,
        min_wal_lsn: str | None = None,
    ) -> tuple[bytes, str, str]: ...

    async def get_preview_render_summary_async(
        self,
        tenant_id: UUID,
        *,
        preview_id: UUID,
    ) -> Mapping[str, object]: ...


__all__ = [
    "CatalogIngestionAndOpticalDrivingPort",
    "CohortAndDiscoveryDrivingPort",
    "CohortDiscoveryUseCasePort",
    "CorpusTriageUseCasePort",
    "ProposalTemplateStudioDrivingPort",
    "ProposalTemplateUseCasePort",
    "SourceUploadUseCasePort",
]

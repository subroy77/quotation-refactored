"""Ring 3B Stateless Use Cases: Source Upload, Cohort Discovery, Compiler, Templates & Session Revocation.

Implements `CatalogCompilerUseCasePort`, `SourceUploadUseCasePort`,
`CohortDiscoveryUseCasePort`, `ProposalTemplateUseCasePort`, and `TokenRevocationUseCasePort`
(`0` SQL, `0` adapter imports, `0` floats, `0` in-memory state).
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Mapping, Sequence
from datetime import datetime, timezone
from uuid import UUID, uuid4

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
    DiscoveryStabilityState,
    SupplyArtifactClass,
    SupplyIngestionDoorKind,
    can_principal_upload_artifact_class,
    infer_supply_artifact_class,
    verify_artifact_magic_header_bytes,
)
from src.core.contexts.catalog_stewardship.ingestion.upload_contracts import (
    CandidateFileHashCheck,
    DIRECT_SAS_HARD_MAX_BYTES,
    PreFlightBatchPlan,
    ReExtractMode,
    SupplyBatchProgressSnapshot,
    SupplyIngestionJobSummary,
    SupplySourceArtifactRecord,
)
from src.core.contexts.catalog_stewardship.ontology_and_morphology.semilattice_reducer import (
    ReconciliationConflictTicket,
)
from src.core.contexts.proposal_closure.output_template_contracts import (
    BuyerTurnaroundCellMapping,
    BuyerTurnaroundFillReport,
    CorporateTemplateAssetDescriptor,
    MarketProfileScope,
    TemplateArtifactSlot,
    TemplatePackBindingRecord,
    verify_single_template_asset_check_c8,
)
from src.core.ports.driven.catalog_ingestion_ports import (
    CatalogIngestionRepositoryPort,
    QuarantineSasGrant,
    QuarantineUploadVaultPort,
)
from src.core.ports.driven.cohort_discovery_ports import (
    CandidateCoolingDownError,
    CohortBarrierRepositoryPort,
    DraftOverrideRequiredError,
    ExternalSourceDiscoveryPort,
    RemoteSourceNotFoundError,
    SourceDiscoveryRepositoryPort,
)
from src.core.ports.driven.optical_extraction_ports import (
    ArtifactOpticalStudioManifest,
    OpticalExtractionRepositoryPort,
    SinglePageOpticalAnchorsSnapshot,
)
from src.core.ports.driven.proposal_template_ports import (
    BuyerTurnaroundSheetFillerPort,
    CheckC8SafetyAnchorError,
    OpenXmlTemplateSanitizerPort,
    ProposalTemplateRepositoryPort,
    TemplateSecurityRejectedError,
)
from src.core.ports.driven.slice_extractor_ports import (
    CatalogCompilerRepositoryPort,
    CatalogSliceExtractorPort,
    CompiledFamilyExplorerCard,
    CompiledFamilyExplorerDetail,
    CompilerDrainRunReport,
    RollingBuildWorkspaceSummary,
)
from src.core.ports.driven.unit_of_work_and_security_ports import TokenRevocationRepositoryPort
from src.core.ports.driving.catalog_compilation_driving_ports import CatalogCompilerUseCasePort
from src.core.ports.driving.catalog_ingestion_driving_ports import (
    CohortDiscoveryUseCasePort,
    ProposalTemplateUseCasePort,
    SourceUploadUseCasePort,
)
from src.core.ports.driving.session_security_driving_ports import TokenRevocationUseCasePort
from src.core.shared_kernel.identity_and_governance import (
    AuthenticatedPrincipal,
    SystemPermission,
)
from src.core.shared_kernel.primitives import JsonObject


class CatalogCompilerUseCase(CatalogCompilerUseCasePort):
    """Stateless orchestrator for rolling Salsa catalog compilation & family explorer queries."""

    def __init__(
        self,
        *,
        compiler_repo: CatalogCompilerRepositoryPort,
        extractor_port: CatalogSliceExtractorPort,
    ) -> None:
        self._compiler_repo = compiler_repo
        self._extractor_port = extractor_port

    async def get_rolling_build_summary(
        self,
        tenant_id: UUID,
        *,
        build_id: UUID | None = None,
    ) -> RollingBuildWorkspaceSummary:
        return await self._compiler_repo.get_rolling_build_summary_readonly(
            tenant_id,
            build_id=build_id,
        )

    async def run_compiler_drain(
        self,
        tenant_id: UUID,
        *,
        worker_id: str = "compiler-worker",
        bootstrap_from_active_slices_if_empty: bool = True,
        force_reextract_active_slices: bool = False,
        max_outbox_events: int = 250,
    ) -> CompilerDrainRunReport:
        return await self._compiler_repo.run_salsa_compiler_drain(
            tenant_id,
            extractor_port=self._extractor_port,
            worker_id=worker_id,
            bootstrap_from_active_slices_if_empty=bootstrap_from_active_slices_if_empty,
            force_reextract_active_slices=force_reextract_active_slices,
            max_outbox_events=max_outbox_events,
        )

    async def list_compiled_families(
        self,
        tenant_id: UUID,
        *,
        build_id: UUID | None = None,
        morphology_filter: str | None = None,
        tier_filter: str | None = None,
        query_text: str | None = None,
    ) -> tuple[RollingBuildWorkspaceSummary, tuple[CompiledFamilyExplorerCard, ...]]:
        return await self._compiler_repo.list_compiled_families(
            tenant_id,
            build_id=build_id,
            morphology_filter=morphology_filter,
            tier_filter=tier_filter,
            query_text=query_text,
        )

    async def get_compiled_family_detail(
        self,
        tenant_id: UUID,
        *,
        family_code: str,
        variant_partition_key: str = "ROOT",
        build_id: UUID | None = None,
    ) -> CompiledFamilyExplorerDetail | None:
        return await self._compiler_repo.get_compiled_family_detail(
            tenant_id,
            family_code=family_code,
            variant_partition_key=variant_partition_key,
            build_id=build_id,
        )

    async def list_conflict_tickets(
        self,
        tenant_id: UUID,
        *,
        build_id: UUID | None = None,
        only_open: bool = False,
    ) -> tuple[ReconciliationConflictTicket, ...]:
        return await self._compiler_repo.list_conflict_tickets(
            tenant_id,
            build_id=build_id,
            only_open=only_open,
        )


class SourceUploadUseCase(SourceUploadUseCasePort):
    """Stateless orchestrator for 3-Door catalog source arrival, SAS sessions & optical manifests."""

    def __init__(
        self,
        *,
        ingestion_repo: CatalogIngestionRepositoryPort,
        quarantine_vault: QuarantineUploadVaultPort,
        optical_repo: OpticalExtractionRepositoryPort,
    ) -> None:
        self._ingestion_repo = ingestion_repo
        self._quarantine_vault = quarantine_vault
        self._optical_repo = optical_repo

    async def preflight_upload_batch(
        self,
        principal: AuthenticatedPrincipal,
        *,
        door_kind: SupplyIngestionDoorKind,
        batch_label: str,
        reextract_mode: ReExtractMode,
        w3c_traceparent: str,
        candidates: tuple[CandidateFileHashCheck, ...],
        append_to_batch_id: UUID | None = None,
    ) -> PreFlightBatchPlan:
        return await self._ingestion_repo.create_preflight_batch_and_classify(
            tenant_id=principal.tenant_id,
            actor_oid=principal.entra_oid,
            actor_display=principal.display_name,
            door_kind=door_kind,
            batch_label=batch_label,
            reextract_mode=reextract_mode,
            w3c_traceparent=w3c_traceparent,
            candidates=candidates,
            append_to_batch_id=append_to_batch_id,
        )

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
    ) -> tuple[SupplySourceArtifactRecord, SupplyIngestionJobSummary]:
        eff_class = explicit_artifact_class or infer_supply_artifact_class(relative_path)
        role_codes = frozenset(r.value for r in principal.effective_roles)
        if not can_principal_upload_artifact_class(role_codes, eff_class):
            raise PermissionError(f"Insufficient role to upload artifact class {eff_class.value}.")

        receipt, magic_prefix = await self._quarantine_vault.stream_quarantine_blob_verified(
            tenant_id=principal.tenant_id,
            expected_sha256_hex=expected_sha256_hex,
            max_bytes=max_bytes,
            content_type=declared_mime_type,
            chunk_iter=chunk_iter,
        )
        if not verify_artifact_magic_header_bytes(relative_path, magic_prefix):
            await self._ingestion_repo.reject_arrival_corrupt_or_mismatch(
                tenant_id=principal.tenant_id,
                batch_id=batch_id,
                job_id=job_id,
                error_code="MAGIC_HEADER_MISMATCH",
                quarantine_mismatch=True,
                verified_sha256_hex=receipt.sha256_hex,
            )
            raise ValueError(f"MAGIC_HEADER_MISMATCH for '{relative_path}'.")

        return await self._ingestion_repo.record_inline_verified_arrival(
            tenant_id=principal.tenant_id,
            batch_id=batch_id,
            job_id=job_id,
            actor_oid=principal.entra_oid,
            actor_display=principal.display_name,
            door_kind=door_kind,
            relative_path=relative_path,
            declared_mime_type=declared_mime_type,
            byte_size=receipt.byte_length,
            verified_sha256_hex=receipt.sha256_hex,
            quarantine_blob_uri=receipt.claim_check_uri,
            explicit_artifact_class=eff_class,
            w3c_traceparent=w3c_traceparent,
        )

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
    ) -> QuarantineSasGrant:
        role_codes = frozenset(r.value for r in principal.effective_roles)
        if not can_principal_upload_artifact_class(role_codes, artifact_class):
            raise PermissionError(f"Insufficient role to mint SAS upload for {artifact_class.value}.")
        upload_id = uuid4()
        grant = await self._quarantine_vault.mint_quarantine_upload_sas(
            tenant_id=principal.tenant_id,
            upload_id=upload_id,
            client_sha256_hex=client_claimed_sha256,
        )
        await self._ingestion_repo.create_quarantine_sas_session(
            upload_id=upload_id,
            tenant_id=principal.tenant_id,
            batch_id=batch_id,
            job_id=job_id,
            actor_oid=principal.entra_oid,
            door_kind=door_kind,
            artifact_class=artifact_class,
            relative_path=relative_path,
            declared_mime_type=declared_mime_type,
            declared_byte_size=declared_byte_size,
            client_claimed_sha256=client_claimed_sha256,
            staging_blob_path=grant.staging_blob_name,
            sas_expires_at_utc_iso=grant.expires_at_utc_iso,
        )
        return grant

    async def commit_sas_upload_session(
        self,
        principal: AuthenticatedPrincipal,
        *,
        upload_id: UUID,
        w3c_traceparent: str,
    ) -> SupplyIngestionJobSummary:
        sess = await self._ingestion_repo.get_upload_session(principal.tenant_id, upload_id=upload_id)
        if sess is None:
            raise LookupError(f"Upload session {upload_id} not found.")
        await self._quarantine_vault.verify_quarantine_staging_head_size(
            staging_blob_name=sess.staging_blob_path,
            declared_byte_size=sess.declared_byte_size,
            hard_max_bytes=DIRECT_SAS_HARD_MAX_BYTES,
        )
        return await self._ingestion_repo.commit_quarantine_sas_session_enqueued(
            tenant_id=principal.tenant_id,
            upload_id=upload_id,
            quarantine_blob_uri=f"claim://supply-quarantine-inbound/{sess.staging_blob_path}",
            w3c_traceparent=w3c_traceparent,
        )

    async def cancel_abandoned_uploads(
        self,
        principal: AuthenticatedPrincipal,
        *,
        batch_id: UUID,
    ) -> int:
        return await self._ingestion_repo.cancel_abandoned_batch_uploads(
            tenant_id=principal.tenant_id,
            batch_id=batch_id,
            actor_oid=principal.entra_oid,
        )

    async def get_batch_progress(
        self,
        tenant_id: UUID,
        *,
        batch_id: UUID,
        since_seq: int = 0,
        if_none_match: str | None = None,
    ) -> SupplyBatchProgressSnapshot | None:
        return await self._ingestion_repo.query_supply_batch_progress(
            tenant_id,
            batch_id=batch_id,
            since_seq=since_seq,
            if_none_match=if_none_match,
        )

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
    ) -> tuple[tuple[SupplySourceArtifactRecord, ...], JsonObject]:
        rows = await self._ingestion_repo.list_supply_source_artifacts(
            tenant_id,
            limit=limit,
            offset=offset,
            search_query=search_query,
            status_filter=status_filter,
            sort=sort,
            folder_filter=folder_filter,
        )
        summary = await self._ingestion_repo.count_supply_source_artifacts_summary(
            tenant_id,
            search_query=search_query,
            status_filter=status_filter,
            folder_filter=folder_filter,
            include_folders=True,
        )
        return rows, summary

    async def get_artifact_optical_manifest(
        self,
        tenant_id: UUID,
        *,
        artifact_id: UUID,
        focus_page_only: int | None = None,
    ) -> ArtifactOpticalStudioManifest | None:
        return await self._optical_repo.get_artifact_optical_manifest(
            tenant_id,
            artifact_id=artifact_id,
            focus_page_only=focus_page_only,
        )

    async def get_artifact_single_page_anchors(
        self,
        tenant_id: UUID,
        *,
        artifact_id: UUID,
        unit_index: int,
    ) -> SinglePageOpticalAnchorsSnapshot | None:
        return await self._optical_repo.get_artifact_single_page_anchors(
            tenant_id,
            artifact_id=artifact_id,
            unit_index=unit_index,
        )

    async def trigger_optical_reextraction(
        self,
        principal: AuthenticatedPrincipal,
        *,
        batch_id: UUID | None = None,
        artifact_id: UUID | None = None,
        reextract_mode: ReExtractMode = ReExtractMode.RENORMALIZE_FROM_RAW_CACHE,
    ) -> int:
        if not principal.has_permission(SystemPermission.CURATE_GRAMMAR_PREFERENCES_AND_TEMPLATES):
            raise PermissionError("CATALOG_STEWARD permission required to trigger optical re-extraction.")
        return await self._optical_repo.enqueue_optical_extraction(
            tenant_id=principal.tenant_id,
            batch_id=batch_id,
            artifact_id=artifact_id,
            reextract_mode=reextract_mode,
            wake_keda_background=True,
        )


class CohortDiscoveryUseCase(CohortDiscoveryUseCasePort):
    """Stateless orchestrator for Cohort Barrier ratification, Outbox & External Source Discovery."""

    def __init__(
        self,
        *,
        barrier_repo: CohortBarrierRepositoryPort,
        discovery_repo: SourceDiscoveryRepositoryPort,
        connectors_by_kind: Mapping[ExternalConnectorKind, ExternalSourceDiscoveryPort] | None = None,
    ) -> None:
        self._barrier_repo = barrier_repo
        self._discovery_repo = discovery_repo
        self._connectors = dict(connectors_by_kind or {})

    async def get_cohort_barrier_status(
        self,
        tenant_id: UUID,
        *,
        batch_id: UUID | None = None,
    ) -> CohortBarrierStatusSnapshot:
        return await self._barrier_repo.get_cohort_barrier_status(
            tenant_id,
            batch_id=batch_id,
        )

    async def ratify_cohort_barrier(
        self,
        principal: AuthenticatedPrincipal,
        *,
        batch_id: UUID | None = None,
        expected_cohort_etag: str | None = None,
        steward_note: str = "",
    ) -> CohortRatificationOutcome:
        if not principal.has_permission(SystemPermission.CURATE_GRAMMAR_PREFERENCES_AND_TEMPLATES):
            raise PermissionError("CATALOG_STEWARD permission required to ratify cohort barrier.")
        return await self._barrier_repo.ratify_cohort_barrier(
            tenant_id=principal.tenant_id,
            steward_oid=principal.entra_oid,
            steward_display=principal.display_name,
            roles_exercised=tuple(sorted(r.value for r in principal.effective_roles)),
            batch_id=batch_id,
            expected_cohort_etag=expected_cohort_etag,
            steward_note=steward_note,
        )

    async def exclude_rejected_job(
        self,
        principal: AuthenticatedPrincipal,
        *,
        job_id: UUID,
        reason_code: str,
    ) -> JobExclusionOutcome:
        return await self._barrier_repo.exclude_corrupt_or_rejected_job(
            tenant_id=principal.tenant_id,
            job_id=job_id,
            steward_oid=principal.entra_oid,
            steward_display=principal.display_name,
            entra_tid=principal.entra_tid,
            roles_exercised=tuple(sorted(r.value for r in principal.effective_roles)),
            token_uti=principal.token_uti,
            auth_mode=principal.auth_mode.value,
            reason_code=reason_code,
        )

    async def get_outbox_summary(
        self,
        tenant_id: UUID,
        *,
        limit: int = 25,
        offset: int = 0,
        event_type: str | None = None,
        status_filter: str | None = None,
        search_query: str | None = None,
    ) -> OutboxSummarySnapshot:
        return await self._barrier_repo.get_outbox_summary(
            tenant_id,
            limit=limit,
            offset=offset,
            event_type=event_type,
            status_filter=status_filter,
            search_query=search_query,
        )

    async def list_connectors(
        self,
        tenant_id: UUID,
    ) -> tuple[ExternalConnectorRecord, ...]:
        return await self._discovery_repo.list_connectors(tenant_id)

    async def upsert_connector(
        self,
        principal: AuthenticatedPrincipal,
        *,
        connector_kind: ExternalConnectorKind,
        connector_display_name: str,
        remote_scope_locator: str,
        default_artifact_class: SupplyArtifactClass = SupplyArtifactClass.CATALOG_OR_IOM_PDF,
        is_enabled: bool = True,
    ) -> ExternalConnectorRecord:
        if not principal.has_permission(SystemPermission.CURATE_GRAMMAR_PREFERENCES_AND_TEMPLATES):
            raise PermissionError("CATALOG_STEWARD permission required to configure external connectors.")
        return await self._discovery_repo.upsert_connector(
            tenant_id=principal.tenant_id,
            connector_kind=connector_kind,
            connector_display_name=connector_display_name,
            remote_scope_locator=remote_scope_locator,
            default_artifact_class=default_artifact_class,
            is_enabled=is_enabled,
        )

    async def poll_connector_changes(
        self,
        principal: AuthenticatedPrincipal,
        *,
        connector_id: UUID,
    ) -> dict[str, int]:
        connectors = await self._discovery_repo.list_connectors(principal.tenant_id)
        conn_rec = next((c for c in connectors if UUID(str(c.connector_id)) == connector_id), None)
        if conn_rec is None:
            raise RemoteSourceNotFoundError(f"Connector {connector_id} not found.")
        adapter = self._connectors.get(conn_rec.connector_kind)
        if adapter is None:
            return {"polled_count": 0}
        files, next_cursor = await adapter.poll_remote_changes(conn_rec)
        return await self._discovery_repo.record_polled_candidates(
            tenant_id=principal.tenant_id,
            connector_id=connector_id,
            remote_files=files,
            next_delta_cursor_token=next_cursor,
            observed_at_utc=datetime.now(timezone.utc),
        )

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
    ) -> tuple[tuple[DiscoveredExternalCandidateRecord, ...], dict[str, int]]:
        now_utc = datetime.now(timezone.utc)
        rows = await self._discovery_repo.list_discovery_tray(
            tenant_id,
            observed_at_utc=now_utc,
            include_resolved=include_resolved,
            limit=limit,
            offset=offset,
            search_query=search_query,
            state_filter=state_filter,
            connector_id=connector_id,
        )
        summary = await self._discovery_repo.get_discovery_tray_summary(
            tenant_id,
            observed_at_utc=now_utc,
        )
        return rows, summary

    async def admit_discovered_candidate(
        self,
        principal: AuthenticatedPrincipal,
        *,
        candidate_id: UUID,
        allow_draft_override: bool = False,
    ) -> DiscoveredExternalCandidateRecord:
        now_utc = datetime.now(timezone.utc)
        pair = await self._discovery_repo.get_candidate(
            principal.tenant_id,
            candidate_id=candidate_id,
            observed_at_utc=now_utc,
        )
        if pair is None:
            raise RemoteSourceNotFoundError(f"Discovered candidate {candidate_id} not found.")
        _conn_rec, cand = pair
        if cand.stability_state is DiscoveryStabilityState.COOLING_DOWN_ACTIVE_EDIT:
            raise CandidateCoolingDownError(f"Candidate {candidate_id} is still within quiet window.")
        if cand.stability_state is DiscoveryStabilityState.DRAFT_WARNING_REQUIRE_OVERRIDE and not allow_draft_override:
            raise DraftOverrideRequiredError(f"Candidate {candidate_id} requires explicit draft override.")
        return await self._discovery_repo.mark_candidate_admitted(
            tenant_id=principal.tenant_id,
            candidate_id=candidate_id,
            admitted_by_entra_oid=principal.entra_oid,
            admitted_job_id=uuid4(),
        )

    async def dismiss_discovered_candidate(
        self,
        principal: AuthenticatedPrincipal,
        *,
        candidate_id: UUID,
        dismiss_reason: str,
    ) -> DiscoveredExternalCandidateRecord:
        return await self._discovery_repo.dismiss_candidate(
            tenant_id=principal.tenant_id,
            candidate_id=candidate_id,
            dismissed_by_entra_oid=principal.entra_oid,
            dismiss_reason=dismiss_reason,
        )


class ProposalTemplateUseCase(ProposalTemplateUseCasePort):
    """Stateless orchestrator for corporate proposal stationery assets & buyer turnaround workbooks."""

    def __init__(
        self,
        *,
        template_repo: ProposalTemplateRepositoryPort,
        sanitizer: OpenXmlTemplateSanitizerPort,
        sheet_filler: BuyerTurnaroundSheetFillerPort,
    ) -> None:
        self._template_repo = template_repo
        self._sanitizer = sanitizer
        self._sheet_filler = sheet_filler

    async def list_template_assets(
        self,
        tenant_id: UUID,
        *,
        slot_role: TemplateArtifactSlot | None = None,
    ) -> tuple[CorporateTemplateAssetDescriptor, ...]:
        return await self._template_repo.list_template_assets(tenant_id, slot_role=slot_role)

    async def get_active_pack_binding(
        self,
        tenant_id: UUID,
        *,
        market_profile_scope: MarketProfileScope = MarketProfileScope.ALL_MARKETS,
    ) -> TemplatePackBindingRecord:
        return await self._template_repo.get_active_pack_binding(
            tenant_id,
            market_profile_scope=market_profile_scope,
        )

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
    ) -> tuple[CorporateTemplateAssetDescriptor, TemplatePackBindingRecord]:
        if not principal.has_permission(SystemPermission.CURATE_GRAMMAR_PREFERENCES_AND_TEMPLATES):
            raise PermissionError("CATALOG_STEWARD permission required to upload corporate templates.")
        verdict = await asyncio.to_thread(
            self._sanitizer.sanitize_and_coalesce_template,
            raw_bytes,
            filename=filename,
            template_slot_role=template_slot_role,
        )
        if not verdict.is_safe or verdict.sanitized_bytes is None or not verdict.asset_sha256:
            raise TemplateSecurityRejectedError(verdict.rejection_reasons)
        c8_single = verify_single_template_asset_check_c8(
            verdict.template_slot_role,
            verdict.detected_anchor_slots,
            verdict.hidden_anchor_violations,
        )
        if not c8_single.passed:
            raise CheckC8SafetyAnchorError(c8_single)

        return await self._template_repo.register_sanitized_template_asset(
            tenant_id=principal.tenant_id,
            verdict=verdict,
            original_filename=filename,
            market_profile_scope=market_profile_scope,
            actor_entra_tid=principal.entra_tid,
            actor_entra_oid=principal.entra_oid,
            actor_display=principal.display_name,
            roles_exercised=tuple(sorted(r.value for r in principal.effective_roles)),
            token_uti=principal.token_uti,
            auth_mode=principal.auth_mode.value,
            auto_bind_active_pack=auto_bind_active_pack,
            expected_pack_sha256=expected_pack_sha256,
        )

    async def bind_active_template_pack_slot(
        self,
        principal: AuthenticatedPrincipal,
        *,
        template_slot_role: TemplateArtifactSlot,
        template_asset_id: UUID | None,
        market_profile_scope: MarketProfileScope = MarketProfileScope.ALL_MARKETS,
        expected_pack_sha256: str | None = None,
    ) -> TemplatePackBindingRecord:
        if not principal.has_permission(SystemPermission.CURATE_GRAMMAR_PREFERENCES_AND_TEMPLATES):
            raise PermissionError("CATALOG_STEWARD permission required to bind corporate template slots.")
        return await self._template_repo.bind_active_template_pack_slot(
            tenant_id=principal.tenant_id,
            template_slot_role=template_slot_role,
            template_asset_id=template_asset_id,
            market_profile_scope=market_profile_scope,
            actor_entra_tid=principal.entra_tid,
            actor_entra_oid=principal.entra_oid,
            actor_display=principal.display_name,
            roles_exercised=tuple(sorted(r.value for r in principal.effective_roles)),
            token_uti=principal.token_uti,
            auth_mode=principal.auth_mode.value,
            expected_pack_sha256=expected_pack_sha256,
        )

    async def download_template_asset_bytes(
        self,
        tenant_id: UUID,
        *,
        template_slot_role: TemplateArtifactSlot,
        asset_sha256: str,
    ) -> bytes:
        return await self._template_repo.get_template_asset_bytes(
            tenant_id,
            template_slot_role=template_slot_role,
            asset_sha256=asset_sha256,
        )

    def fill_buyer_turnaround_workbook(
        self,
        buyer_xlsx_bytes: bytes,
        cell_mappings: Sequence[BuyerTurnaroundCellMapping],
    ) -> tuple[bytes, BuyerTurnaroundFillReport]:
        return self._sheet_filler.fill_buyer_turnaround_workbook(buyer_xlsx_bytes, cell_mappings)


class TokenRevocationUseCase(TokenRevocationUseCasePort):
    """Stateless orchestrator for JWT `uti` session revocation and verification."""

    def __init__(
        self,
        *,
        revocation_repo: TokenRevocationRepositoryPort,
    ) -> None:
        self._revocation_repo = revocation_repo

    async def revoke_principal_token(
        self,
        principal: AuthenticatedPrincipal,
        *,
        expires_at_epoch_seconds: int,
        reason_code: str = "USER_SIGN_OUT",
    ) -> None:
        await self._revocation_repo.revoke_token_uti(
            tenant_id=principal.tenant_id,
            token_uti=principal.token_uti,
            revoked_by_oid=principal.entra_oid,
            expires_at_epoch_seconds=expires_at_epoch_seconds,
            reason_code=reason_code,
        )

    async def is_token_revoked(
        self,
        *,
        tenant_id: UUID,
        token_uti: str,
    ) -> bool:
        return await self._revocation_repo.is_token_uti_revoked(
            tenant_id=tenant_id,
            token_uti=token_uti,
        )

    async def purge_expired_revocations(
        self,
        *,
        now_epoch_seconds: int,
    ) -> int:
        return await self._revocation_repo.purge_expired_revocations(
            now_epoch_seconds=now_epoch_seconds,
        )


__all__ = [
    "CatalogCompilerUseCase",
    "CohortDiscoveryUseCase",
    "ProposalTemplateUseCase",
    "SourceUploadUseCase",
    "TokenRevocationUseCase",
]

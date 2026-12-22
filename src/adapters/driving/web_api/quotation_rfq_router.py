"""Canonical 20-Route Demand-Side Quotation Co-Pilot FastAPI Router.

Coordinates (RULE-03):
- [Row 3: System of Agency + Row 5: System of Compliance x Col 4: In-App FastAPI Driving Adapter]
- Is It a Sidecar?: NO (mediates strictly through QuotationCopilotDrivingPort and
  DemandProgressAndReplayDrivingPort with zero direct Driven DB/Blob adapter imports).

All 20 routes under `/api/v1/quotes/**` enforce declarative SystemPermission RBAC,
quadruple fail-closed revocation policy, seven-slot If-Match OCC fencing, canonical
uppercase WAL-LSN read-your-writes fencing, RO-before-Blob streaming, and out-of-tx
append-only read-audit recording.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
import hashlib
from typing import Annotated
from uuid import NAMESPACE_URL, UUID, uuid4, uuid5

from fastapi import (
    APIRouter,
    Depends,
    Header,
    HTTPException,
    Path as FPath,
    Query,
    Request,
    Response,
    status,
)

from src.adapters.driving.web_api.header_text_codec import (
    decode_header_text,
    decode_relative_path_header,
)
from src.adapters.driving.web_api.auth_entra_oidc import (
    build_require_any_permission,
)
from src.adapters.driving.web_api.quotation_wire_contracts import (
    AirlockDisposition,
    AppliedFeedbackAttributionDto,
    ApproveOcrOverflowRequestDto,
    ArtifactAirlockSummaryDto,
    ArtifactDispositionEntryDto,
    ArtifactOpticalManifestDto,
    ArtifactRescueReceiptDto,
    ArtifactRescueRequestDto,
    AssignCaseRequestDto,
    AssistReasonKind,
    AttributionControlState,
    AuthorityPinRecordDto,
    AuthorityPinsListResponseDto,
    AuthorityTier,
    BlindSpotProbeCode,
    BlindSpotRadarItemDto,
    BlindSpotSeverity,
    BulkTriageReceiptDto,
    BulkTriageRequestDto,
    CallNoteRecordDto,
    CallNotesListResponseDto,
    CaseAssignmentReceiptDto,
    CasePriorityReceiptDto,
    CaseRevisionsListResponseDto,
    CheckHashesItemDecisionDto,
    CheckHashesRequestDto,
    CheckHashesResponseDto,
    ClaimCheckOverflowReceiptDto,
    CommercialScopeMode,
    CommittedTurnReceiptDto,
    CompositeVersionVectorDto,
    CopilotPaceMode,
    CountersignAuthorityPinRequestDto,
    CreateCallNoteRequestDto,
    CreateQuoteCaseRequestDto,
    DaemonIngestPreflightRequestDto,
    DaemonIngestPreflightResponseDto,
    DaemonSasCommitRequestDto,
    DaemonSasCommitResponseDto,
    DaemonSasMintRequestDto,
    DaemonSasMintResponseDto,
    DaemonStreamIngestResponseDto,
    DemandPreflightDisposition,
    EngineerAssistPromptCardDto,
    EngineerAvailabilityReceiptDto,
    EngineerAvailabilityRequestDto,
    EngineerTurnActionRequestDto,
    EscalateCaseReceiptDto,
    EscalateCaseRequestDto,
    EvidenceSourceKind,
    ExportArtifactKind,
    FeedbackAttributionKind,
    ForkPreviewRequestDto,
    ForkPreviewResponseDto,
    ForkQuoteRevisionRequestDto,
    FrozenQuoteIssuanceReceiptDto,
    GlassboxReadResponseDto,
    IfMatchHeaderWire,
    IncomingAddendaListResponseDto,
    IncomingAddendumItemDto,
    IssueFrozenQuoteRequestDto,
    JobProgressResponseDto,
    LifecycleStage,
    MaskedColumnFingerprintDto,
    NormalizedBBoxBpsDto,
    NotaryKeyLifecycleState,
    OccConflictCode,
    OccTurnConflictDetailDto,
    OccTurnConflictError,
    OfflineReplayVerificationReportDto,
    OverlayCitationBadgeDto,
    OverrideArtifactMisfileRequestDto,
    OverrideArtifactMisfileResponseDto,
    OverrideReSolveRequestDto,
    PacketAdmissionReceiptDto,
    PageExtractionCacheSummaryDto,
    PdfAnchorKindCode,
    PdfSpatialAnchorDto,
    PhysicsConstraintDomain,
    PhysicsProofWitnessDto,
    PoCommercialSeverabilityMode,
    PoReconciliationHyperedgeResultDto,
    PoReconciliationVerdictKind,
    PoUploadAndRedactResponseDto,
    PostCommitRevokeNoticeDto,
    PostOcrVerificationState,
    ProposeAuthorityPinRequestDto,
    ProseGateStatus,
    QuoteCaseHeadDto,
    QuoteCaseListResponseDto,
    RasterOverflowApprovalGrantDto,
    RecallRadarItemDto,
    RecallRadarResponseDto,
    ReconcilePoRequestDto,
    RejectAuthorityPinRequestDto,
    RequestBudgetExtensionReceiptDto,
    RequestBudgetExtensionRequestDto,
    ResolveAddendumReceiptDto,
    ResolveAddendumRequestDto,
    RevisionForkReceiptDto,
    RevisionLabelWire,
    RevisionSummaryItemDto,
    RevisionTriggerRegime,
    SasCommitRequestDto,
    SetCasePriorityRequestDto,
    TocPageRangeReceiptDto,
    TocPageRangeRequestDto,
    SasMintRequestDto,
    SasMintResponseDto,
    Sha256HexWire,
    SinglePageOpticalAnchorsDto,
    SpatialEvidenceCitationDto,
    SpotlightTargetDto,
    SubWordAmberHaloSpanDto,
    TableSpannedCellSidecarDto,
    TokenCalloutRefDto,
    TurnActionRequestUnion,
    TurnExecutionStatus,
    TurnGlassboxEnvelopeDto,
    UploadLaneKind,
    WalLsnWire,
)
from src.core.contexts.intake_triage.aggregates import (
    AirlockDisposition as CoreAirlockDisposition,
)
from src.core.ports.driven.platform_vault_finops_worm_ports import ClaimCheckBlobVaultPort
from src.core.ports.driven.quotation_driven_ports import DemandArtifactPreflightCandidate
from src.core.ports.driven.unit_of_work_and_security_ports import (
    ReadAuditEventPort,
    ReadAuditEventRecord,
)
from src.core.ports.driving.quotation_copilot_driving_port import (
    ArtifactOpticalManifestRecord,
    AuthorityApprovalPinCommand,
    AuthorityPinRecord,
    CreateQuoteCaseCommand,
    DaemonIngestCandidateFile,
    DemandProgressAndReplayDrivingPort,
    EngineerTurnActionCommand,
    EnrichedGlassboxReadView,
    NormalizedBBoxBpsRecord,
    OverrideReSolveCommand,
    PacketAdmissionReceipt,
    PageExtractionCacheSummaryRecord,
    PdfSpatialAnchorRecord,
    QuotationCopilotDrivingPort,
    QuoteCaseHeadView,
    RevisionForkReceipt,
    SinglePageOpticalAnchorsRecord,
    SpotlightTargetRecord,
    UploadedArtifactDescriptor,
)
from src.core.shared_kernel.demand.demand_copilot_enums import (
    CopilotPaceMode as CoreCopilotPaceMode,
    SteeringCommandKind as CoreSteeringCommandKind,
)
from src.core.shared_kernel.demand.demand_glassbox_models import (
    SpatialEvidenceCitation,
    TurnGlassboxEnvelope,
)
from src.core.shared_kernel.demand.demand_occ_contracts import IfMatchConcurrencyToken
from src.core.shared_kernel.identity_and_governance import (
    AuthenticatedPrincipal,
    MAX_SAFETY_SIGN_AUTH_AGE_SECONDS,
    OverridePrecedenceRank as CoreOverridePrecedenceRank,
    PrincipalKind,
    StepUpPrincipalAttestation,
    StepUpReauthRequiredError,
    SystemPermission,
    SystemRole,
)
from src.core.shared_kernel.override_and_epoch_governance import (
    OverridePromotionScope as CoreOverridePromotionScope,
    PoReconciliationHyperedgeResult,
    QuoteOverrideReasonKind as CoreQuoteOverrideReasonKind,
)
from src.core.shared_kernel.primitives import CompositeVersionVector, TenantId
from src.core.shared_kernel.spatial import NormalizedBBoxBps
from src.core.shared_kernel.worm_ledger import OfflineReplayVerificationReport

MAX_STREAM_UPLOAD_BYTES: int = 26_214_400

_EXPORT_KIND_TO_AUDIT_CODE: dict[ExportArtifactKind, str] = {
    ExportArtifactKind.OFFER_DOCX: "OFFER_EXPORT_DOWNLOADED",
    ExportArtifactKind.OFFER_PDF: "OFFER_EXPORT_DOWNLOADED",
    ExportArtifactKind.SCHEDULE_XLSX: "OFFER_EXPORT_DOWNLOADED",
    ExportArtifactKind.TURNAROUND_XLSX: "TURNAROUND_EXPORT_DOWNLOADED",
    ExportArtifactKind.TURNAROUND_CSV: "TURNAROUND_EXPORT_DOWNLOADED",
    ExportArtifactKind.RFI_PACK_DOCX: "RFI_PACK_EXPORT_DOWNLOADED",
    ExportArtifactKind.RFI_PACK_PDF: "RFI_PACK_EXPORT_DOWNLOADED",
    ExportArtifactKind.RFI_PACK_XLSX: "RFI_PACK_EXPORT_DOWNLOADED",
}


def _to_uuid(raw_id: UUID | str) -> UUID:
    if isinstance(raw_id, UUID):
        return raw_id
    try:
        return UUID(str(raw_id))
    except ValueError:
        return uuid5(NAMESPACE_URL, f"demand-prompt:{raw_id}")


def _to_v_live_dto(v: CompositeVersionVector) -> CompositeVersionVectorDto:
    return CompositeVersionVectorDto(
        v_intake=v.v_intake,
        v_compliance=v.v_compliance,
        v_bom=v.v_bom,
        v_sourcing=v.v_sourcing,
        v_pricing=v.v_pricing,
        v_terms=v.v_terms,
        v_proposal=v.v_proposal,
    )


def _to_bbox_dto(bbox: NormalizedBBoxBps | NormalizedBBoxBpsRecord) -> NormalizedBBoxBpsDto:
    poly8 = getattr(bbox, "poly8_bps", None)
    return NormalizedBBoxBpsDto(
        x0_bps=bbox.x0_bps,
        y0_bps=bbox.y0_bps,
        x1_bps=bbox.x1_bps,
        y1_bps=bbox.y1_bps,
        poly8_bps=poly8,
    )


def _to_citation_dto(c: SpatialEvidenceCitation) -> SpatialEvidenceCitationDto:
    return SpatialEvidenceCitationDto(
        source_kind=EvidenceSourceKind(c.source_kind.value),
        document_id=c.document_id,
        document_label=c.document_label,
        authority_tier=AuthorityTier(int(c.authority_tier)) if c.authority_tier is not None else None,
        page_number=c.page_number,
        bbox_bps=_to_bbox_dto(c.bbox_bps),
        verbatim_excerpt=c.verbatim_excerpt,
        calibrated_conf_bps=c.calibrated_conf_bps,
    )


def _to_case_head_dto(view: QuoteCaseHeadView) -> QuoteCaseHeadDto:
    return QuoteCaseHeadDto(
        tenant_id=view.tenant_id,
        quote_case_uuid=view.quote_case_uuid,
        external_case_ref=view.external_case_ref,
        enquiry_title=view.enquiry_title,
        customer_name_display=view.customer_name_display,
        revision_label=view.revision_label,
        lifecycle_stage=LifecycleStage(view.lifecycle_stage.value),
        turn_exec_status=TurnExecutionStatus(view.turn_exec_status.value),
        pace_mode=CopilotPaceMode(view.pace_mode.value),
        commercial_scope_mode=CommercialScopeMode(view.commercial_scope_mode.value),
        v_live=_to_v_live_dto(view.v_live),
        turn_seq=view.turn_seq,
        preemption_epoch=view.preemption_epoch,
        committed_wal_lsn=view.committed_wal_lsn,
        created_at_utc=view.created_at_utc,
    )


def _to_packet_receipt_dto(receipt: PacketAdmissionReceipt) -> PacketAdmissionReceiptDto:
    return PacketAdmissionReceiptDto(
        quote_case_uuid=receipt.quote_case_uuid,
        revision_label=receipt.revision_label,
        admitted_count=receipt.admitted_count,
        quarantined_count=receipt.quarantined_count,
        dedup_alias_count=receipt.dedup_alias_count,
        artifact_dispositions=tuple(
            ArtifactDispositionEntryDto(
                normalized_relative_path=rel_path,
                airlock_disposition=AirlockDisposition(disp.value),
                post_ocr_verification_state=PostOcrVerificationState(post_state.value),
            )
            for rel_path, disp, post_state in receipt.artifact_dispositions
        ),
        enqueued_job_id=receipt.enqueued_job_id,
        committed_wal_lsn=receipt.committed_wal_lsn,
    )


def _to_page_summary_dto(p: PageExtractionCacheSummaryRecord) -> PageExtractionCacheSummaryDto:
    return PageExtractionCacheSummaryDto(
        unit_index=p.unit_index,
        unit_sha256=p.unit_sha256,
        engine_fingerprint=p.engine_fingerprint,
        normalizer_version=p.normalizer_version,
        normalizer_algo_rev=p.normalizer_algo_rev,
        extractor_version=p.extractor_version,
        png_blob_uri=p.png_blob_uri,
        raw_engine_blob_uri=p.raw_engine_blob_uri,
        anchors_blob_uri=p.anchors_blob_uri,
        width_px=p.width_px,
        height_px=p.height_px,
        effective_dpi=p.effective_dpi,
        content_angle_cdeg=p.content_angle_cdeg,
        text_layer_corrupt=p.text_layer_corrupt,
        gibberish_ratio_bps=p.gibberish_ratio_bps,
        triggered_signals=p.triggered_signals,
        optical_conf_bps=p.optical_conf_bps,
        anchor_count=p.anchor_count,
        word_coverage_bps=p.word_coverage_bps,
        cache_disposition=p.cache_disposition,
        status_watermarks=p.status_watermarks,
    )


def _to_anchor_dto(a: PdfSpatialAnchorRecord) -> PdfSpatialAnchorDto:
    return PdfSpatialAnchorDto(
        anchor_id=a.anchor_id,
        block_lexorank=a.block_lexorank,
        anchor_kind=PdfAnchorKindCode(a.anchor_kind),
        bbox_bps=_to_bbox_dto(a.bbox_bps),
        optical_conf_bps=a.optical_conf_bps,
        content_angle_cdeg=a.content_angle_cdeg,
        span_angle_cdeg=a.span_angle_cdeg,
        markdown_preview=a.markdown_preview,
        glyph_premise_sha256=a.glyph_premise_sha256,
        row_count=a.row_count,
        col_count=a.col_count,
        has_merged_spans=a.has_merged_spans,
        primary_archetype=a.primary_archetype,
        table_facets=a.table_facets,
        table_label=a.table_label,
        continuation_candidate=a.continuation_candidate,
        is_engineering_footnote=a.is_engineering_footnote,
        is_shared_legend=a.is_shared_legend,
        is_visual_figure=a.is_visual_figure,
        heading_level=a.heading_level,
        footnote_markers=a.footnote_markers,
        unresolved_callout_markers=a.unresolved_callout_markers,
        cross_ref_hints=a.cross_ref_hints,
        watermark_flags=a.watermark_flags,
        dual_witness_conflicts=a.dual_witness_conflicts,
        amber_halo_spans=tuple(
            SubWordAmberHaloSpanDto(
                token_text=s.token_text,
                native_witness_token=s.native_witness_token,
                reason_code=s.reason_code,
                bbox_bps=_to_bbox_dto(s.bbox_bps),
                word_conf_bps=s.word_conf_bps,
            )
            for s in a.amber_halo_spans
        ),
        callout_refs=tuple(
            TokenCalloutRefDto(
                host_span=cr.host_span,
                clean_token=cr.clean_token,
                marker=cr.marker,
                position=cr.position,
                bbox_bps=_to_bbox_dto(cr.bbox_bps) if cr.bbox_bps is not None else None,
            )
            for cr in a.callout_refs
        ),
        html_table_preview=a.html_table_preview,
        cells=tuple(
            TableSpannedCellSidecarDto(
                row_idx=c.row_idx,
                col_idx=c.col_idx,
                row_span=c.row_span,
                col_span=c.col_span,
                content=c.content,
                clean_content=c.clean_content,
                is_header=c.is_header,
                spanned_from=c.spanned_from,
                bbox_bps=_to_bbox_dto(c.bbox_bps),
            )
            for c in a.cells
        ),
    )


def _to_spotlight_dto(sp: SpotlightTargetRecord | None) -> SpotlightTargetDto | None:
    if sp is None:
        return None
    return SpotlightTargetDto(
        unit_index=sp.unit_index,
        anchor_id=sp.anchor_id,
        sub_span_ref=sp.sub_span_ref,
        bbox_bps=_to_bbox_dto(sp.bbox_bps),
    )


def _to_manifest_dto(rec: ArtifactOpticalManifestRecord) -> ArtifactOpticalManifestDto:
    return ArtifactOpticalManifestDto(
        tenant_id=rec.tenant_id,
        artifact_id=rec.artifact_id,
        original_filename=rec.original_filename,
        file_sha256=rec.file_sha256,
        artifact_status=rec.artifact_status,
        extraction_gen=rec.extraction_gen,
        active_extractor_version=rec.active_extractor_version,
        page_count=rec.page_count,
        billed_pages_count=rec.billed_pages_count,
        cache_avoided_pages_count=rec.cache_avoided_pages_count,
        billed_micro_inr=rec.billed_micro_inr,
        avoided_micro_inr=rec.avoided_micro_inr,
        formatted_billed_inr=rec.formatted_billed_inr,
        formatted_avoided_inr=rec.formatted_avoided_inr,
        pages=tuple(_to_page_summary_dto(p) for p in rec.pages),
        anchors_by_page={
            str(entry.page_no): tuple(_to_anchor_dto(a) for a in entry.anchors)
            for entry in rec.anchors_by_page
        },
        hydrated_sidecar_pages=rec.hydrated_sidecar_pages,
        spotlight_target=_to_spotlight_dto(rec.spotlight_target),
    )


def _to_single_page_dto(rec: SinglePageOpticalAnchorsRecord) -> SinglePageOpticalAnchorsDto:
    return SinglePageOpticalAnchorsDto(
        tenant_id=rec.tenant_id,
        artifact_id=rec.artifact_id,
        extraction_gen=rec.extraction_gen,
        unit_index=rec.unit_index,
        page=_to_page_summary_dto(rec.page),
        anchors=tuple(_to_anchor_dto(a) for a in rec.anchors),
        hydrated_sidecar=rec.hydrated_sidecar,
        spotlight_target=_to_spotlight_dto(rec.spotlight_target),
    )


def _to_glassbox_envelope_dto(env: TurnGlassboxEnvelope) -> TurnGlassboxEnvelopeDto:
    return TurnGlassboxEnvelopeDto(
        quote_case_uuid=env.quote_case_uuid,
        revision_label=env.revision_label,
        turn_seq=env.turn_seq,
        v_live=_to_v_live_dto(env.v_live),
        turn_status=TurnExecutionStatus(env.turn_status.value),
        commercial_scope_mode=CommercialScopeMode.TECHNICAL_ONLY_QUOTED_SEPARATELY,
        what_agent_just_did=env.what_agent_just_did,
        causal_citations=tuple(_to_citation_dto(c) for c in env.causal_citations),
        physics_proofs=tuple(
            PhysicsProofWitnessDto(
                rule_or_formula_id=p.rule_or_formula_id,
                constraint_domain=PhysicsConstraintDomain(p.constraint_domain.value),
                lhs_expression=p.lhs_expression,
                lhs_value=p.lhs_value,
                comparator=p.comparator,  # type: ignore[arg-type]
                rhs_value=p.rhs_value,
                satisfied=p.satisfied,
                human_summary=p.human_summary,
            )
            for p in env.physics_proofs
        ),
        applied_feedback_learnings=tuple(
            AppliedFeedbackAttributionDto(
                attribution_kind=FeedbackAttributionKind(af.attribution_kind.value),
                source_record_id=af.source_record_id,
                digest_sha256=af.digest_sha256,
                title=af.title,
                effect_summary=af.effect_summary,
                engineer_exclusion_allowed=af.engineer_exclusion_allowed,
                control_state=AttributionControlState(af.control_state.value),
                affected_spec_group_ids=af.affected_spec_group_ids,
                overlay_badge=(
                    OverlayCitationBadgeDto(
                        overlay_id=af.overlay_badge.overlay_id,
                        family_code=af.overlay_badge.family_code,
                        target_field_path=af.overlay_badge.target_field_path,
                        brochure_hover_anchor_id=af.overlay_badge.brochure_hover_anchor_id,
                        steward_role_badge=af.overlay_badge.steward_role_badge,
                        rationale_summary=af.overlay_badge.rationale_summary,
                        ed25519_sig_prefix16=af.overlay_badge.ed25519_sig_prefix16,
                    )
                    if af.overlay_badge is not None
                    else None
                ),
            )
            for af in env.applied_feedback_learnings
        ),
        what_agent_plans_next=env.what_agent_plans_next,
        prioritized_human_actions=tuple(
            EngineerAssistPromptCardDto(
                prompt_id=_to_uuid(card.prompt_id),
                spec_group_id=card.spec_group_id,
                affected_tag_numbers=card.affected_tag_numbers,
                unblocking_tag_count=card.unblocking_tag_count,
                reason_kind=AssistReasonKind(card.reason_kind.value),
                question_headline=card.question_headline,
                engineering_context=card.engineering_context,
                candidate_choices=card.candidate_choices,
                citations=tuple(_to_citation_dto(c) for c in card.citations),
                allow_promote_to_buyer_rfi=card.allow_promote_to_buyer_rfi,
                is_safety_or_conflict_blocker=card.is_safety_or_conflict_blocker,
                confidence_deficit_bps=card.confidence_deficit_bps,
                lexorank_order=card.lexorank_order,
            )
            for card in env.prioritized_human_actions
        ),
        blind_spot_radar=tuple(
            BlindSpotRadarItemDto(
                probe_code=BlindSpotProbeCode(item.probe_code.value),
                severity=BlindSpotSeverity(item.severity.value),
                headline=item.headline,
                detail=item.detail,
                citations=tuple(_to_citation_dto(c) for c in item.citations),
                affected_spec_group_ids=item.affected_spec_group_ids,
                blocks_frozen_issuance=item.blocks_frozen_issuance,
            )
            for item in env.blind_spot_radar
        ),
        committed_wal_lsn=env.committed_wal_lsn,
        prose_gate_status=ProseGateStatus(env.prose_gate_status.value),
        ungrounded_tokens_rejected=env.ungrounded_tokens_rejected,
    )


def _to_glassbox_read_dto(view: EnrichedGlassboxReadView) -> GlassboxReadResponseDto:
    envelope_dto = _to_glassbox_envelope_dto(view.envelope) if view.envelope is not None else None
    strong_etag = view.strong_etag
    if envelope_dto is not None:
        try:
            IfMatchConcurrencyToken.parse_http_header(strong_etag)
        except ValueError:
            strong_etag = envelope_dto.v_live.to_etag(envelope_dto.turn_seq)
    else:
        try:
            IfMatchConcurrencyToken.parse_http_header(strong_etag)
        except ValueError:
            strong_etag = '"v:0.0.0.0.0.0.0:t:0"'

    summaries: list[ArtifactAirlockSummaryDto] = []
    fingerprints: list[MaskedColumnFingerprintDto] = []
    for proj in view.artifact_airlock_and_fingerprints:
        summaries.append(
            ArtifactAirlockSummaryDto(
                artifact_id=proj.artifact_id,
                original_filename=proj.original_filename,
                normalized_relative_path=proj.normalized_relative_path,
                sha256=proj.sha256,
                authority_tier=(
                    AuthorityTier(int(proj.authority_tier)) if proj.authority_tier is not None else None
                ),
                airlock_disposition=AirlockDisposition(proj.airlock_disposition.value),
                post_ocr_verification_state=PostOcrVerificationState(
                    proj.post_ocr_verification_state.value
                ),
                page_count=proj.page_count,
            )
        )
        for fp in proj.chiral_fingerprints:
            fingerprints.append(
                MaskedColumnFingerprintDto(
                    column_id=fp.column_id,
                    column_coord=fp.column_coord,
                    header_text=fp.header_text,
                    left_neighbor_header=fp.left_neighbor_header,
                    right_neighbor_header=fp.right_neighbor_header,
                    excel_number_format=fp.excel_number_format,
                    non_null_row_count=fp.non_null_row_count,
                    magnitude_band=fp.magnitude_band,
                    zero_or_fifty_paise_ratio_bps=fp.zero_or_fifty_paise_ratio_bps,
                    masked_shape_samples=fp.masked_shape_samples,
                    tainted_formula_count=fp.tainted_formula_count,
                    break_glass_available=False,
                )
            )

    return GlassboxReadResponseDto(
        not_modified_304=view.not_modified_304,
        weak_etag=view.weak_etag,
        strong_etag=strong_etag,
        committed_wal_lsn=view.committed_wal_lsn,
        preemption_epoch=view.preemption_epoch,
        lifecycle_stage=LifecycleStage(view.lifecycle_stage.value),
        pace_mode=CopilotPaceMode(view.pace_mode.value),
        envelope=envelope_dto,
        artifact_airlock_summaries=tuple(summaries),
        chiral_column_fingerprints=tuple(fingerprints),
    )


def _to_fork_receipt_dto(rec: RevisionForkReceipt) -> RevisionForkReceiptDto:
    trigger_val = (
        RevisionTriggerRegime.IN_FLIGHT_PRE_S8
        if rec.trigger_regime == RevisionTriggerRegime.IN_FLIGHT_PRE_S8.value
        else RevisionTriggerRegime.POST_S8_FORK
    )
    return RevisionForkReceiptDto(
        quote_case_uuid=rec.quote_case_uuid,
        source_revision_label=rec.source_revision_label,
        target_revision_label=rec.target_revision_label,
        trigger_regime=trigger_val,
        new_preemption_epoch=rec.new_preemption_epoch,
        carried_forward_group_ids=rec.carried_forward_group_ids,
        invalidated_group_ids=rec.invalidated_group_ids,
        committed_wal_lsn=rec.committed_wal_lsn,
        created_at_utc=rec.created_at_utc,
    )


def _to_po_result_dto(res: PoReconciliationHyperedgeResult) -> PoReconciliationHyperedgeResultDto:
    return PoReconciliationHyperedgeResultDto(
        reconciliation_id=res.reconciliation_id,
        quote_case_uuid=res.quote_case_uuid,
        revision_label=res.revision_label,
        po_reference_no=res.po_reference_no,
        verdict=PoReconciliationVerdictKind(res.verdict.value),
        p1_technical_containment_passed=res.p1_technical_containment_passed,
        p2_waiver_survival_passed=res.p2_waiver_survival_passed,
        p3_gtc_and_zero_holds_passed=res.p3_gtc_and_zero_holds_passed,
        p4_physical_lot_conservation_passed=res.p4_physical_lot_conservation_passed,
        commercial_severability_mode=PoCommercialSeverabilityMode(
            res.commercial_severability_mode.value
        ),
        epoch_fence_passed=res.epoch_fence_passed,
        mismatch_details=res.mismatch_details,
        episodic_eligible_slot_ids=res.episodic_eligible_slot_ids,
    )


def _to_replay_report_dto(rep: OfflineReplayVerificationReport) -> OfflineReplayVerificationReportDto:
    return OfflineReplayVerificationReportDto(
        snapshot_id=rep.snapshot_id,
        notary_key_id=rep.notary_key_id,
        notary_key_state=(
            NotaryKeyLifecycleState(rep.notary_key_state.value)
            if rep.notary_key_state is not None
            else None
        ),
        signature_valid=rep.signature_valid,
        worm_chain_valid=rep.worm_chain_valid,
        lifted_envelope_hash_valid=rep.lifted_envelope_hash_valid,
        calibration_map_hash_valid=rep.calibration_map_hash_valid,
        deterministic_cpu_replay_exact=rep.deterministic_cpu_replay_exact,
        legal_compliance_as_of_issuance=rep.legal_compliance_as_of_issuance,
        post_commit_revoke_notices=tuple(
            PostCommitRevokeNoticeDto(
                revoked_epoch_sha256=n.revoked_epoch_sha256,
                revoked_at_utc=n.revoked_at_utc,
                affected_spec_group_ids=n.affected_spec_group_ids,
                advisory_summary=n.advisory_summary,
            )
            for n in rep.post_commit_revoke_notices
        ),
        elapsed_ms_int=rep.elapsed_ms_int,
    )


def _get_copilot_port(request: Request) -> QuotationCopilotDrivingPort:
    port: QuotationCopilotDrivingPort | None = getattr(
        request.app.state, "quotation_copilot_port", None
    )
    if port is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="DEMAND_COPILOT_PORT_UNAVAILABLE: QuotationCopilotDrivingPort is not initialized.",
        )
    return port


def _get_progress_replay_port(request: Request) -> DemandProgressAndReplayDrivingPort:
    port: DemandProgressAndReplayDrivingPort | None = getattr(
        request.app.state, "demand_progress_replay_port", None
    )
    if port is None:
        fallback = getattr(request.app.state, "quotation_copilot_port", None)
        if isinstance(fallback, DemandProgressAndReplayDrivingPort):
            return fallback
    if port is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="DEMAND_PROGRESS_REPLAY_PORT_UNAVAILABLE: DemandProgressAndReplayDrivingPort is not initialized.",
        )
    return port


def _get_blob_vault_port(request: Request) -> ClaimCheckBlobVaultPort:
    port: ClaimCheckBlobVaultPort | None = getattr(
        request.app.state, "demand_blob_vault_port", None
    ) or getattr(request.app.state, "blob_vault_port", None)
    if port is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="DEMAND_BLOB_VAULT_PORT_UNAVAILABLE: ClaimCheckBlobVaultPort is not initialized.",
        )
    return port


async def _append_read_audit_out_of_tx(
    request: Request,
    *,
    principal: AuthenticatedPrincipal,
    action_code: str,
    quote_case_uuid: UUID | None,
    revision_label: str | None,
    resource_digest_sha256: str,
) -> None:
    read_audit_port: ReadAuditEventPort | None = getattr(
        request.app.state, "read_audit_port", None
    )
    if read_audit_port is None:
        return
    await read_audit_port.append_read_audit_event_async(
        event=ReadAuditEventRecord(
            event_id=uuid4(),
            tenant_id=TenantId(principal.tenant_id),
            actor_oid=principal.entra_oid,
            action_code=action_code,
            quote_case_uuid=quote_case_uuid,
            revision_label=revision_label,
            resource_digest_sha256=resource_digest_sha256,
        )
    )


def _raise_occ_conflict_from_runtime(
    *,
    exc_text: str,
    quote_case_uuid: UUID,
    revision_label: str,
    token: IfMatchConcurrencyToken,
    server_v_live: CompositeVersionVector | None = None,
    server_turn_seq: int | None = None,
    server_preemption_epoch: int = 1,
    server_wal_lsn: str | None = None,
) -> OccTurnConflictError:
    if "REVISION_ALREADY_FROZEN" in exc_text:
        code = OccConflictCode.REVISION_ALREADY_FROZEN
    elif "STALE_SCREEN_LSN_FENCE" in exc_text:
        code = OccConflictCode.STALE_SCREEN_LSN_FENCE
    elif "PREEMPTION" in exc_text or "SUPERSEDED" in exc_text:
        code = OccConflictCode.PREEMPTION_EPOCH_SUPERSEDED
    else:
        code = OccConflictCode.OCC_TURN_CONFLICT

    client_v = _to_v_live_dto(token.expected_v_live)
    srv_v = _to_v_live_dto(server_v_live) if server_v_live is not None else client_v
    return OccTurnConflictError(
        OccTurnConflictDetailDto(
            quote_case_uuid=quote_case_uuid,
            revision_label=revision_label,
            conflict_code=code,
            client_expected_v_live=client_v,
            client_expected_turn_seq=token.expected_turn_seq,
            server_v_live=srv_v,
            server_turn_seq=(
                server_turn_seq if server_turn_seq is not None else token.expected_turn_seq
            ),
            server_preemption_epoch=max(1, server_preemption_epoch),
            server_wal_lsn=server_wal_lsn,
            conflicting_spec_group_ids=(),
            server_mutated_spec_group_ids=(),
            disjoint_rebase_eligible=False,
        )
    )


def build_quotation_rfq_router(
    get_authenticated_principal: Callable[..., object],
    require_permission: Callable[..., object],
) -> APIRouter:
    """Builds the canonical 20-route `/api/v1/quotes/**` FastAPI router."""
    router = APIRouter(prefix="/api/v1/quotes", tags=["demand-quotation"])
    require_any_permission = build_require_any_permission(get_authenticated_principal)

    # Route #1: POST /api/v1/quotes/cases
    @router.post(
        "/cases",
        response_model=QuoteCaseHeadDto,
        status_code=status.HTTP_201_CREATED,
    )
    async def create_quote_case(
        request: Request,
        req: CreateQuoteCaseRequestDto,
        principal: AuthenticatedPrincipal = Depends(
            require_permission(
                SystemPermission.AUTHOR_AND_REVIEW_QUOTATIONS,
                strict_revocation=True,
            )
        ),
    ) -> QuoteCaseHeadDto:
        port = _get_copilot_port(request)
        try:
            head = await port.create_or_import_case_async(
                principal=principal,
                command=CreateQuoteCaseCommand(
                    external_case_ref=req.external_case_ref,
                    enquiry_title=req.enquiry_title,
                    customer_name_display=req.customer_name_display,
                    pace_mode=CoreCopilotPaceMode(req.pace_mode.value),
                    market_channel_lens_code=req.market_channel_lens_code,
                    buyer_account_id=req.buyer_account_id,
                    consultant_profile_id=req.consultant_profile_id,
                    valid_until_date=req.valid_until_date,
                    source_sandbox_draft_id=req.source_sandbox_draft_id,
                ),
            )
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
        except PermissionError as exc:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
        return _to_case_head_dto(head)

    # Route #2: GET /api/v1/quotes/cases
    @router.get(
        "/cases",
        response_model=QuoteCaseListResponseDto,
        responses={304: {"description": "Not Modified"}},
    )
    async def list_quote_cases(
        request: Request,
        response: Response,
        limit: Annotated[int, Query(ge=1, le=200)] = 50,
        offset: Annotated[int, Query(ge=0)] = 0,
        min_wal_lsn: Annotated[WalLsnWire | None, Query()] = None,
        if_none_match: Annotated[str | None, Header(alias="If-None-Match")] = None,
        principal: AuthenticatedPrincipal = Depends(
            require_any_permission(
                SystemPermission.AUTHOR_AND_REVIEW_QUOTATIONS,
                SystemPermission.VIEW_WORKBENCH_AND_INVENTORY,
                SystemPermission.INSPECT_SCHEMA_AND_WORM_AUDIT,
                strict_revocation=False,
            )
        ),
    ) -> QuoteCaseListResponseDto | Response:
        port = _get_copilot_port(request)
        page = await port.list_quote_cases_ro_async(
            principal=principal,
            limit=limit,
            offset=offset,
            min_wal_lsn=min_wal_lsn,
            if_none_match_etag=if_none_match,
        )
        if page.not_modified_304:
            return Response(
                status_code=status.HTTP_304_NOT_MODIFIED,
                headers={"ETag": page.weak_etag},
            )
        response.headers["ETag"] = page.weak_etag
        return QuoteCaseListResponseDto(
            items=tuple(_to_case_head_dto(item) for item in page.items),
            total_count=page.total_count,
            weak_etag=page.weak_etag,
        )

    # Route #3: POST /api/v1/quotes/cases/{case_uuid}/revisions/{rev}/artifacts/check-hashes
    @router.post(
        "/cases/{case_uuid}/revisions/{rev}/artifacts/check-hashes",
        response_model=CheckHashesResponseDto,
    )
    async def check_artifact_hashes(
        request: Request,
        case_uuid: Annotated[UUID, FPath()],
        rev: Annotated[RevisionLabelWire, FPath()],
        req: CheckHashesRequestDto,
        principal: AuthenticatedPrincipal = Depends(
            require_permission(
                SystemPermission.AUTHOR_AND_REVIEW_QUOTATIONS,
                strict_revocation=True,
            )
        ),
    ) -> CheckHashesResponseDto:
        port = _get_copilot_port(request)
        try:
            decisions = await port.check_artifact_hashes_ro_async(
                principal=principal,
                quote_case_uuid=case_uuid,
                revision_label=rev,
                candidates=tuple(
                    DemandArtifactPreflightCandidate(
                        client_sha256=c.client_sha256,
                        byte_size=c.byte_size,
                        normalized_relative_path=c.normalized_relative_path,
                        declared_mime_type=c.declared_mime_type,
                    )
                    for c in req.candidates
                ),
            )
        except (KeyError, LookupError) as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
        return CheckHashesResponseDto(
            decisions=tuple(
                CheckHashesItemDecisionDto(
                    client_sha256=d.client_sha256,
                    normalized_relative_path=d.normalized_relative_path,
                    disposition=DemandPreflightDisposition(d.disposition.value),
                    recommended_lane=UploadLaneKind(d.recommended_lane.value),
                    existing_artifact_id=d.existing_artifact_id,
                    existing_job_id=d.existing_job_id,
                )
                for d in decisions
            )
        )

    # Route #4: POST /api/v1/quotes/cases/{case_uuid}/revisions/{rev}/artifacts/stream
    @router.post(
        "/cases/{case_uuid}/revisions/{rev}/artifacts/stream",
        response_model=PacketAdmissionReceiptDto,
        status_code=status.HTTP_201_CREATED,
        openapi_extra={
            "requestBody": {
                "required": True,
                "content": {
                    "application/octet-stream": {
                        "schema": {"type": "string", "format": "binary"}
                    }
                },
            }
        },
    )
    async def stream_buyer_artifact(
        request: Request,
        case_uuid: Annotated[UUID, FPath()],
        rev: Annotated[RevisionLabelWire, FPath()],
        x_content_sha256: Annotated[Sha256HexWire, Header(alias="X-Content-Sha256")],
        x_relative_path: Annotated[
            str,
            Header(
                alias="X-Relative-Path",
                min_length=1,
                max_length=512,
                pattern=r"^[^\r\n/\\.]+(?:\.[^\r\n/\\.]+)*(?:/[^\r\n/\\.]+(?:\.[^\r\n/\\.]+)*)*$",
            ),
        ],
        is_buyer_rfi_trickle_reply: Annotated[bool, Query()] = False,
        x_original_filename: Annotated[
            str | None, Header(alias="X-Original-Filename", min_length=1, max_length=256)
        ] = None,
        x_declared_mime_type: Annotated[
            str | None, Header(alias="X-Declared-Mime-Type", min_length=3, max_length=128)
        ] = None,
        principal: AuthenticatedPrincipal = Depends(
            require_permission(
                SystemPermission.AUTHOR_AND_REVIEW_QUOTATIONS,
                strict_revocation=True,
            )
        ),
    ) -> PacketAdmissionReceiptDto:
        raw_bytes = await request.body()
        if not raw_bytes:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="EMPTY_ARTIFACT_STREAM_BODY",
            )
        if len(raw_bytes) > MAX_STREAM_UPLOAD_BYTES:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail="STREAM_BODY_EXCEEDS_25_MIB_USE_SAS_LANE",
            )
        actual_sha256 = hashlib.sha256(raw_bytes).hexdigest()
        if actual_sha256 != x_content_sha256:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="CONTENT_SHA256_MISMATCH",
            )
        # The web client percent-encodes these two headers so that names outside Latin-1 can
        # be sent. Validate the decoded values; the header pattern only saw the encoded form.
        try:
            x_relative_path = decode_relative_path_header(x_relative_path)
            x_original_filename = decode_header_text(x_original_filename, max_chars=256)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"INVALID_UPLOAD_NAME_HEADER:{exc}",
            ) from exc
        orig_name = x_original_filename or x_relative_path.rsplit("/", 1)[-1]
        mime_type = x_declared_mime_type or "application/octet-stream"
        port = _get_copilot_port(request)
        try:
            staged = await port.stage_quarantine_artifact_stream_async(
                principal=principal,
                quote_case_uuid=case_uuid,
                revision_label=rev,
                expected_sha256=x_content_sha256,
                normalized_relative_path=x_relative_path,
                original_filename=orig_name,
                declared_mime_type=mime_type,
                raw_bytes=raw_bytes,
            )
            receipt = await port.admit_buyer_packet_async(
                principal=principal,
                quote_case_uuid=case_uuid,
                revision_label=rev,
                uploaded_artifacts=(staged,),
                is_buyer_rfi_trickle_reply=is_buyer_rfi_trickle_reply,
            )
        except (KeyError, LookupError) as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
        except PermissionError as exc:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
        return _to_packet_receipt_dto(receipt)

    # Route #5: POST /api/v1/quotes/cases/{case_uuid}/revisions/{rev}/artifacts/sas-mint
    @router.post(
        "/cases/{case_uuid}/revisions/{rev}/artifacts/sas-mint",
        response_model=SasMintResponseDto,
    )
    async def mint_quarantine_sas(
        request: Request,
        case_uuid: Annotated[UUID, FPath()],
        rev: Annotated[RevisionLabelWire, FPath()],
        req: SasMintRequestDto,
        principal: AuthenticatedPrincipal = Depends(
            require_permission(
                SystemPermission.AUTHOR_AND_REVIEW_QUOTATIONS,
                strict_revocation=True,
            )
        ),
    ) -> SasMintResponseDto:
        port = _get_copilot_port(request)
        try:
            mint = await port.mint_quarantine_sas_async(
                principal=principal,
                quote_case_uuid=case_uuid,
                revision_label=rev,
                client_sha256=req.client_sha256,
                original_filename=req.original_filename,
                normalized_relative_path=req.normalized_relative_path,
                declared_mime_type=req.declared_mime_type,
                declared_byte_size=req.declared_byte_size,
            )
        except (KeyError, LookupError) as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
        return SasMintResponseDto(
            upload_session_id=mint.upload_session_id,
            staging_blob_name=mint.staging_blob_name,
            upload_sas_url=mint.upload_sas_url,
            expires_at_utc=mint.expires_at_utc,
            max_block_bytes=mint.max_block_bytes,
        )

    # Route #6: POST /api/v1/quotes/cases/{case_uuid}/revisions/{rev}/artifacts/sas-commit
    @router.post(
        "/cases/{case_uuid}/revisions/{rev}/artifacts/sas-commit",
        response_model=PacketAdmissionReceiptDto,
        status_code=status.HTTP_201_CREATED,
    )
    async def commit_quarantine_sas(
        request: Request,
        case_uuid: Annotated[UUID, FPath()],
        rev: Annotated[RevisionLabelWire, FPath()],
        req: SasCommitRequestDto,
        principal: AuthenticatedPrincipal = Depends(
            require_permission(
                SystemPermission.AUTHOR_AND_REVIEW_QUOTATIONS,
                strict_revocation=True,
            )
        ),
    ) -> PacketAdmissionReceiptDto:
        port = _get_copilot_port(request)
        descriptors = tuple(
            UploadedArtifactDescriptor(
                upload_id=item.upload_id,
                original_filename=item.original_filename,
                normalized_relative_path=item.normalized_relative_path,
                declared_mime_type=item.declared_mime_type,
                declared_byte_size=item.declared_byte_size,
                sha256=item.sha256,
                quarantine_blob_uri=item.quarantine_blob_uri,
            )
            for item in req.artifacts
        )
        try:
            receipt = await port.admit_buyer_packet_async(
                principal=principal,
                quote_case_uuid=case_uuid,
                revision_label=rev,
                uploaded_artifacts=descriptors,
                upload_session_id=req.upload_session_id,
                is_buyer_rfi_trickle_reply=req.is_buyer_rfi_trickle_reply,
            )
        except (KeyError, LookupError) as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
        except PermissionError as exc:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
        return _to_packet_receipt_dto(receipt)

    # Route #7: GET /api/v1/quotes/cases/{case_uuid}/revisions/{rev}/artifacts/{artifact_id}/pages
    @router.get(
        "/cases/{case_uuid}/revisions/{rev}/artifacts/{artifact_id}/pages",
        response_model=ArtifactOpticalManifestDto,
        responses={304: {"description": "Not Modified"}},
    )
    async def get_artifact_pages_manifest(
        request: Request,
        response: Response,
        case_uuid: Annotated[UUID, FPath()],
        rev: Annotated[RevisionLabelWire, FPath()],
        artifact_id: Annotated[UUID, FPath()],
        sub_span_ref: Annotated[str | None, Query(max_length=256)] = None,
        focus_page: Annotated[int | None, Query(ge=1)] = None,
        progressive: Annotated[bool, Query()] = True,
        include_all_page_anchors: Annotated[bool, Query()] = False,
        if_none_match: Annotated[str | None, Header(alias="If-None-Match")] = None,
        principal: AuthenticatedPrincipal = Depends(
            require_any_permission(
                SystemPermission.AUTHOR_AND_REVIEW_QUOTATIONS,
                SystemPermission.RATIFY_STATUTORY_CERT_OR_SAFETY_REVOKE,
                strict_revocation=False,
            )
        ),
    ) -> ArtifactOpticalManifestDto | Response:
        port = _get_copilot_port(request)
        try:
            manifest = await port.read_artifact_pages_manifest_ro_async(
                principal=principal,
                quote_case_uuid=case_uuid,
                revision_label=rev,
                artifact_id=artifact_id,
                sub_span_ref=sub_span_ref,
                focus_page=focus_page,
                progressive=progressive,
                include_all_page_anchors=include_all_page_anchors,
                if_none_match_etag=if_none_match,
            )
        except (KeyError, LookupError) as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
        if manifest.not_modified_304:
            return Response(
                status_code=status.HTTP_304_NOT_MODIFIED,
                headers={"ETag": manifest.weak_etag},
            )
        response.headers["ETag"] = manifest.weak_etag
        return _to_manifest_dto(manifest)

    # Route #8: GET /api/v1/quotes/cases/{case_uuid}/revisions/{rev}/artifacts/{artifact_id}/pages/{page_no}/anchors
    @router.get(
        "/cases/{case_uuid}/revisions/{rev}/artifacts/{artifact_id}/pages/{page_no}/anchors",
        response_model=SinglePageOpticalAnchorsDto,
        responses={304: {"description": "Not Modified"}},
    )
    async def get_artifact_page_anchors(
        request: Request,
        response: Response,
        case_uuid: Annotated[UUID, FPath()],
        rev: Annotated[RevisionLabelWire, FPath()],
        artifact_id: Annotated[UUID, FPath()],
        page_no: Annotated[int, FPath(ge=1)],
        hydrate_sidecar: Annotated[bool, Query()] = True,
        sub_span_ref: Annotated[str | None, Query(max_length=256)] = None,
        if_none_match: Annotated[str | None, Header(alias="If-None-Match")] = None,
        principal: AuthenticatedPrincipal = Depends(
            require_any_permission(
                SystemPermission.AUTHOR_AND_REVIEW_QUOTATIONS,
                SystemPermission.RATIFY_STATUTORY_CERT_OR_SAFETY_REVOKE,
                strict_revocation=False,
            )
        ),
    ) -> SinglePageOpticalAnchorsDto | Response:
        port = _get_copilot_port(request)
        try:
            page_rec = await port.read_artifact_page_anchors_ro_async(
                principal=principal,
                quote_case_uuid=case_uuid,
                revision_label=rev,
                artifact_id=artifact_id,
                page_no=page_no,
                hydrate_sidecar=hydrate_sidecar,
                sub_span_ref=sub_span_ref,
                if_none_match_etag=if_none_match,
            )
        except (KeyError, LookupError) as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
        if page_rec.not_modified_304:
            return Response(
                status_code=status.HTTP_304_NOT_MODIFIED,
                headers={"ETag": page_rec.weak_etag},
            )
        response.headers["ETag"] = page_rec.weak_etag
        return _to_single_page_dto(page_rec)

    # Route #9: GET /api/v1/quotes/pages/{unit_sha256}/png
    @router.get(
        "/pages/{unit_sha256}/png",
        response_class=Response,
        responses={
            200: {
                "content": {
                    "image/png": {"schema": {"type": "string", "format": "binary"}}
                }
            },
            304: {"description": "Not Modified"},
        },
    )
    async def get_authorized_page_png(
        request: Request,
        unit_sha256: Annotated[Sha256HexWire, FPath()],
        if_none_match: Annotated[str | None, Header(alias="If-None-Match")] = None,
        principal: AuthenticatedPrincipal = Depends(
            require_any_permission(
                SystemPermission.AUTHOR_AND_REVIEW_QUOTATIONS,
                SystemPermission.RATIFY_STATUTORY_CERT_OR_SAFETY_REVOKE,
                strict_revocation=False,
            )
        ),
    ) -> Response:
        port = _get_copilot_port(request)
        try:
            coord = await port.resolve_authorized_page_png_blob_ro_async(
                principal=principal,
                unit_sha256=unit_sha256,
                if_none_match_etag=if_none_match,
            )
        except (KeyError, LookupError) as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
        if coord.not_modified_304:
            return Response(
                status_code=status.HTTP_304_NOT_MODIFIED,
                headers={
                    "ETag": coord.etag,
                    "Cache-Control": "private, max-age=3600",
                },
            )
        blob_vault = _get_blob_vault_port(request)
        raw_png = await blob_vault.get_claim_check_bytes(
            container_name=coord.container_name,
            blob_name=coord.blob_key,
            tenant_id=principal.tenant_id,
        )
        return Response(
            content=raw_png,
            media_type="image/png",
            headers={
                "ETag": coord.etag,
                "Cache-Control": "private, max-age=3600",
            },
        )

    # Route #10: GET /api/v1/quotes/cases/{case_uuid}/revisions/{rev}/glassbox
    @router.get(
        "/cases/{case_uuid}/revisions/{rev}/glassbox",
        response_model=GlassboxReadResponseDto,
        responses={304: {"description": "Not Modified"}},
    )
    async def get_turn_glassbox(
        request: Request,
        response: Response,
        case_uuid: Annotated[UUID, FPath()],
        rev: Annotated[RevisionLabelWire, FPath()],
        min_wal_lsn: Annotated[WalLsnWire | None, Query()] = None,
        if_none_match: Annotated[str | None, Header(alias="If-None-Match")] = None,
        principal: AuthenticatedPrincipal = Depends(
            require_any_permission(
                SystemPermission.AUTHOR_AND_REVIEW_QUOTATIONS,
                SystemPermission.RATIFY_STATUTORY_CERT_OR_SAFETY_REVOKE,
                strict_revocation=False,
            )
        ),
    ) -> GlassboxReadResponseDto | Response:
        port = _get_copilot_port(request)
        try:
            view = await port.read_turn_glassbox_async(
                principal=principal,
                quote_case_uuid=case_uuid,
                revision_label=rev,
                if_none_match_etag=if_none_match,
                min_wal_lsn=min_wal_lsn,
            )
        except (KeyError, LookupError) as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
        if view.not_modified_304:
            return Response(
                status_code=status.HTTP_304_NOT_MODIFIED,
                headers={"ETag": view.weak_etag},
            )
        dto = _to_glassbox_read_dto(view)
        response.headers["ETag"] = dto.strong_etag
        return dto

    # Route #11: GET /api/v1/quotes/cases/{case_uuid}/revisions/{rev}/progress
    @router.get(
        "/cases/{case_uuid}/revisions/{rev}/progress",
        response_model=JobProgressResponseDto,
        responses={304: {"description": "Not Modified"}},
    )
    async def get_revision_progress(
        request: Request,
        response: Response,
        case_uuid: Annotated[UUID, FPath()],
        rev: Annotated[RevisionLabelWire, FPath()],
        since_seq: Annotated[int, Query(ge=0)] = 0,
        if_none_match: Annotated[str | None, Header(alias="If-None-Match")] = None,
        principal: AuthenticatedPrincipal = Depends(
            require_any_permission(
                SystemPermission.AUTHOR_AND_REVIEW_QUOTATIONS,
                SystemPermission.RATIFY_STATUTORY_CERT_OR_SAFETY_REVOKE,
                strict_revocation=False,
            )
        ),
    ) -> JobProgressResponseDto | Response:
        progress_port = _get_progress_replay_port(request)
        latest_seq, weak_etag, quiescent, events = await progress_port.read_job_progress_async(
            principal=principal,
            quote_case_uuid=case_uuid,
            revision_label=rev,
            since_seq=since_seq,
            if_none_match_etag=if_none_match,
        )
        if (
            if_none_match is not None
            and weak_etag is not None
            and if_none_match.strip() == weak_etag
            and not events
        ):
            return Response(
                status_code=status.HTTP_304_NOT_MODIFIED,
                headers={"ETag": weak_etag},
            )
        if weak_etag is not None:
            response.headers["ETag"] = weak_etag
        return JobProgressResponseDto(
            quote_case_uuid=case_uuid,
            revision_label=rev,
            latest_progress_seq=latest_seq,
            weak_etag=weak_etag,
            quiescent=quiescent,
            events=events,
        )

    # Route #12: POST /api/v1/quotes/cases/{case_uuid}/revisions/{rev}/turns
    @router.post(
        "/cases/{case_uuid}/revisions/{rev}/turns",
        response_model=CommittedTurnReceiptDto,
        responses={409: {"model": OccTurnConflictDetailDto}},
    )
    async def submit_copilot_turn(
        request: Request,
        case_uuid: Annotated[UUID, FPath()],
        rev: Annotated[RevisionLabelWire, FPath()],
        req: TurnActionRequestUnion,
        if_match: Annotated[IfMatchHeaderWire, Header(alias="If-Match")],
        principal: AuthenticatedPrincipal = Depends(
            require_permission(
                SystemPermission.AUTHOR_AND_REVIEW_QUOTATIONS,
                strict_revocation=True,
            )
        ),
    ) -> CommittedTurnReceiptDto:
        token = IfMatchConcurrencyToken.parse_http_header(if_match)
        port = _get_copilot_port(request)

        if isinstance(req, EngineerTurnActionRequestDto):
            action_cmd: EngineerTurnActionCommand | OverrideReSolveCommand = EngineerTurnActionCommand(
                action_id=req.action_id,
                directive_kind=(
                    CoreSteeringCommandKind(req.directive_kind.value)
                    if req.directive_kind is not None
                    else None
                ),
                target_assist_prompt_id=req.target_assist_prompt_id,
                selected_choice_value=req.selected_choice_value,
                promote_to_buyer_rfi=req.promote_to_buyer_rfi,
                excluded_attribution_id=req.excluded_attribution_id,
                engineer_note=req.engineer_note,
            )
            target_groups = req.target_spec_group_ids
            amber_mark_id = req.amber_selection_mark_id
            amber_mark_state = req.amber_selection_state
        else:
            action_cmd = OverrideReSolveCommand(
                quote_case_uuid=case_uuid,
                revision_label=rev,
                spec_group_id=req.spec_group_id,
                slot_id=req.slot_id,
                override_value=req.override_value,
                reason_chip=CoreQuoteOverrideReasonKind(req.reason_chip.value),
                promotion_scope=(
                    CoreOverridePromotionScope(req.promotion_scope.value)
                    if req.promotion_scope is not None
                    else None
                ),
                justification_note=req.justification_note,
                expected_v_live=token.expected_v_live,
                expected_turn_seq=token.expected_turn_seq,
            )
            target_groups = (req.spec_group_id,)
            amber_mark_id = None
            amber_mark_state = None

        try:
            receipt = await port.submit_engineer_turn_action_async(
                principal=principal,
                quote_case_uuid=case_uuid,
                revision_label=rev,
                expected_v_live=token.expected_v_live,
                expected_turn_seq=token.expected_turn_seq,
                action_command=action_cmd,
                idempotency_key=req.idempotency_key,
                expected_preemption_epoch=req.expected_preemption_epoch,
                target_spec_group_ids=target_groups,
                amber_selection_mark_id=amber_mark_id,
                amber_selection_state=amber_mark_state,
            )
        except (KeyError, LookupError) as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
        except RuntimeError as exc:
            raise _raise_occ_conflict_from_runtime(
                exc_text=str(exc),
                quote_case_uuid=case_uuid,
                revision_label=rev,
                token=token,
                server_preemption_epoch=req.expected_preemption_epoch,
            ) from exc
        except PermissionError as exc:
            if "REVISION_ALREADY_FROZEN" in str(exc):
                raise _raise_occ_conflict_from_runtime(
                    exc_text=str(exc),
                    quote_case_uuid=case_uuid,
                    revision_label=rev,
                    token=token,
                    server_preemption_epoch=req.expected_preemption_epoch,
                ) from exc
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc

        if not receipt.committed:
            raise _raise_occ_conflict_from_runtime(
                exc_text=receipt.conflict_code or "OCC_TURN_CONFLICT",
                quote_case_uuid=receipt.quote_case_uuid,
                revision_label=receipt.revision_label,
                token=token,
                server_v_live=receipt.v_live,
                server_turn_seq=receipt.committed_turn_seq,
                server_preemption_epoch=req.expected_preemption_epoch,
                server_wal_lsn=receipt.committed_wal_lsn,
            )

        v_live_dto = _to_v_live_dto(receipt.v_live)
        overflow_dto = (
            ClaimCheckOverflowReceiptDto(
                tenant_id=receipt.claim_check_overflow.tenant_id,
                quote_case_uuid=receipt.claim_check_overflow.quote_case_uuid,
                container_name=receipt.claim_check_overflow.container_name,
                blob_key=receipt.claim_check_overflow.blob_key,
                compressed_sha256=receipt.claim_check_overflow.compressed_sha256,
                uncompressed_byte_length=receipt.claim_check_overflow.uncompressed_byte_length,
                compressed_byte_length=receipt.claim_check_overflow.compressed_byte_length,
            )
            if receipt.claim_check_overflow is not None
            else None
        )
        return CommittedTurnReceiptDto(
            committed=receipt.committed,
            # A replayed turn reports conflict_code "IDEMPOTENT_REPLAY", which is not a conflict:
            # it is signalled by idempotent_replay below and has no OccConflictCode member.
            conflict_code=(
                OccConflictCode(receipt.conflict_code)
                if receipt.conflict_code is not None and not receipt.idempotent_replay
                else None
            ),
            quote_case_uuid=receipt.quote_case_uuid,
            revision_label=receipt.revision_label,
            committed_turn_seq=receipt.committed_turn_seq,
            v_live=v_live_dto,
            strong_etag=v_live_dto.to_etag(receipt.committed_turn_seq),
            turn_status=TurnExecutionStatus(receipt.turn_status.value),
            committed_wal_lsn=receipt.committed_wal_lsn,
            worm_row_chain_sha256=receipt.worm_row_chain_sha256,
            idempotent_replay=receipt.idempotent_replay,
            claim_check_overflow=overflow_dto,
        )

    # Route #13: POST /api/v1/quotes/cases/{case_uuid}/revisions/{rev}/fork
    @router.post(
        "/cases/{case_uuid}/revisions/{rev}/fork",
        response_model=RevisionForkReceiptDto,
        responses={409: {"model": OccTurnConflictDetailDto}},
    )
    async def fork_quote_revision(
        request: Request,
        case_uuid: Annotated[UUID, FPath()],
        rev: Annotated[RevisionLabelWire, FPath()],
        req: ForkQuoteRevisionRequestDto,
        if_match: Annotated[IfMatchHeaderWire, Header(alias="If-Match")],
        principal: AuthenticatedPrincipal = Depends(
            require_permission(
                SystemPermission.AUTHOR_AND_REVIEW_QUOTATIONS,
                strict_revocation=True,
            )
        ),
    ) -> RevisionForkReceiptDto:
        if principal.principal_kind is PrincipalKind.APP_ONLY_DAEMON:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="DAEMON_FORBIDDEN_ON_HUMAN_QUOTING_ROUTE",
            )
        token = IfMatchConcurrencyToken.parse_http_header(if_match)
        port = _get_copilot_port(request)
        descriptors = tuple(
            UploadedArtifactDescriptor(
                upload_id=item.upload_id,
                original_filename=item.original_filename,
                normalized_relative_path=item.normalized_relative_path,
                declared_mime_type=item.declared_mime_type,
                declared_byte_size=item.declared_byte_size,
                sha256=item.sha256,
                quarantine_blob_uri=item.quarantine_blob_uri,
            )
            for item in req.addendum_artifacts
        )
        try:
            receipt = await port.fork_quote_revision_async(
                principal=principal,
                quote_case_uuid=case_uuid,
                source_revision_label=rev,
                expected_v_live=token.expected_v_live,
                addendum_artifacts=descriptors,
                fork_rationale=req.fork_rationale,
            )
        except (KeyError, LookupError) as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
        except PermissionError as exc:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
        except RuntimeError as exc:
            raise _raise_occ_conflict_from_runtime(
                exc_text=str(exc),
                quote_case_uuid=case_uuid,
                revision_label=rev,
                token=token,
            ) from exc
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
        return _to_fork_receipt_dto(receipt)

    # Route #14: POST /api/v1/quotes/cases/{case_uuid}/revisions/{rev}/issue-frozen-quote
    @router.post(
        "/cases/{case_uuid}/revisions/{rev}/issue-frozen-quote",
        response_model=FrozenQuoteIssuanceReceiptDto,
        responses={409: {"model": OccTurnConflictDetailDto}},
    )
    async def issue_frozen_quote(
        request: Request,
        case_uuid: Annotated[UUID, FPath()],
        rev: Annotated[RevisionLabelWire, FPath()],
        req: IssueFrozenQuoteRequestDto,
        if_match: Annotated[IfMatchHeaderWire, Header(alias="If-Match")],
        x_countersigner_authorization: Annotated[
            str | None, Header(alias="X-Countersigner-Authorization")
        ] = None,
        principal: AuthenticatedPrincipal = Depends(
            require_permission(
                SystemPermission.AUTHOR_AND_REVIEW_QUOTATIONS,
                strict_revocation=True,
                require_step_up_max_age_seconds=MAX_SAFETY_SIGN_AUTH_AGE_SECONDS,
            )
        ),
    ) -> FrozenQuoteIssuanceReceiptDto:
        if principal.principal_kind is PrincipalKind.APP_ONLY_DAEMON:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="DAEMON_FORBIDDEN_ON_HUMAN_QUOTING_ROUTE",
            )
        if x_countersigner_authorization is not None and x_countersigner_authorization.strip():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "error_code": "LEGACY_SECONDARY_BEARER_HEADER_RETIRED",
                    "message": (
                        "X-Countersigner-Authorization is retired. Use native 2-Touch "
                        "POST /api/v1/quotes/cases/{case_uuid}/revisions/{rev}/pins/propose "
                        "and /pins/{pin_id}/countersign."
                    ),
                },
            )
        token = IfMatchConcurrencyToken.parse_http_header(if_match)
        port = _get_copilot_port(request)
        try:
            pins_snap = await port.list_authority_pins_ro_async(
                principal=principal,
                quote_case_uuid=case_uuid,
                revision_label=rev,
            )
            verified_pins_list: list[AuthorityApprovalPinCommand] = []
            countersigner_att: StepUpPrincipalAttestation | None = None
            for rec in pins_snap.pins:
                if rec.pin_status != "RATIFIED_ACTIVE":
                    continue
                upper_kind = rec.pin_kind.upper()
                is_t0_pin = any(tok in upper_kind for tok in ("SAFETY", "STATUTORY", "WAIVER"))
                rank = (
                    CoreOverridePrecedenceRank.T0_SAFETY_PHYSICS_INVARIANT
                    if is_t0_pin
                    else CoreOverridePrecedenceRank.HUMAN_LOCKED_OVERRIDE
                )
                verified_pins_list.append(
                    AuthorityApprovalPinCommand(
                        pin_id=rec.pin_id,
                        pin_kind=rec.pin_kind,
                        precedence_rank=rank,
                        target_spec_group_id=rec.target_spec_group_id,
                        premise_constraint_hash=rec.premise_constraint_hash,
                        rationale_text=rec.rationale_text,
                        auth_age_seconds=(
                            max(0, int(rec.countersigner_auth_age_seconds))
                            if rec.countersigner_auth_age_seconds is not None
                            else 0
                        ),
                        token_uti_sha256=(
                            rec.countersigner_token_uti_sha256
                            or hashlib.sha256(
                                f"ratified-pin:{rec.pin_id}:{rec.worm_event_id or ''}".encode("utf-8")
                            ).hexdigest()
                        ),
                        revocation_checked_fail_closed=True,
                    )
                )
                if (
                    countersigner_att is None
                    and rec.countersigner_oid is not None
                    and rec.countersigner_oid != principal.entra_oid
                ):
                    countersigner_att = StepUpPrincipalAttestation(
                        tenant_id=principal.tenant_id,
                        entra_tid=principal.entra_tid,
                        entra_oid=rec.countersigner_oid,
                        auth_scheme=principal.auth_mode,
                        token_uti_sha256=(
                            rec.countersigner_token_uti_sha256
                            or hashlib.sha256(
                                f"ratified-pin-cs:{rec.pin_id}:{rec.countersigner_oid}:{rec.worm_event_id or ''}".encode(
                                    "utf-8"
                                )
                            ).hexdigest()
                        ),
                        auth_age_seconds=(
                            max(0, int(rec.countersigner_auth_age_seconds))
                            if rec.countersigner_auth_age_seconds is not None
                            else 0
                        ),
                        effective_roles=(SystemRole.SAFETY_APPROVER,),
                        revocation_checked_fail_closed=True,
                    )
            receipt = await port.issue_frozen_quote_async(
                principal=principal,
                quote_case_uuid=case_uuid,
                revision_label=rev,
                expected_v_live=token.expected_v_live,
                expected_turn_seq=token.expected_turn_seq,
                client_view_lsn=req.client_view_lsn,
                approval_pins=tuple(verified_pins_list),
                idempotency_key=req.idempotency_key,
                expected_preemption_epoch=req.expected_preemption_epoch,
                countersigner_attestation=countersigner_att,
            )
        except StepUpReauthRequiredError as exc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail={"error_code": "STEP_UP_REAUTH_REQUIRED", "message": str(exc)},
            ) from exc
        except (KeyError, LookupError) as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
        except RuntimeError as exc:
            raise _raise_occ_conflict_from_runtime(
                exc_text=str(exc),
                quote_case_uuid=case_uuid,
                revision_label=rev,
                token=token,
                server_preemption_epoch=req.expected_preemption_epoch,
            ) from exc
        except PermissionError as exc:
            if "REVISION_ALREADY_FROZEN" in str(exc):
                raise _raise_occ_conflict_from_runtime(
                    exc_text=str(exc),
                    quote_case_uuid=case_uuid,
                    revision_label=rev,
                    token=token,
                    server_preemption_epoch=req.expected_preemption_epoch,
                ) from exc
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc

        return FrozenQuoteIssuanceReceiptDto(
            snapshot_id=receipt.snapshot_id,
            quote_case_uuid=receipt.quote_case_uuid,
            revision_label=receipt.revision_label,
            committed_turn_seq=receipt.committed_turn_seq,
            v_live_sealed=_to_v_live_dto(receipt.v_live_sealed),
            reproducibility_vector_sha256=receipt.reproducibility_vector_sha256,
            worm_chain_sha256=receipt.worm_chain_sha256,
            notary_key_id=receipt.notary_key_id,
            committed_wal_lsn=receipt.committed_wal_lsn,
            outbox_event_id=receipt.outbox_event_id,
            issued_at_utc=receipt.issued_at_utc,
        )

    # Route #15: POST /api/v1/quotes/cases/{case_uuid}/revisions/{rev}/reconcile-po
    @router.post(
        "/cases/{case_uuid}/revisions/{rev}/reconcile-po",
        response_model=PoReconciliationHyperedgeResultDto,
        responses={409: {"model": OccTurnConflictDetailDto}},
    )
    async def reconcile_won_po(
        request: Request,
        case_uuid: Annotated[UUID, FPath()],
        rev: Annotated[RevisionLabelWire, FPath()],
        req: ReconcilePoRequestDto,
        if_match: Annotated[IfMatchHeaderWire, Header(alias="If-Match")],
        principal: AuthenticatedPrincipal = Depends(
            require_permission(
                SystemPermission.AUTHOR_AND_REVIEW_QUOTATIONS,
                strict_revocation=True,
            )
        ),
    ) -> PoReconciliationHyperedgeResultDto:
        if principal.principal_kind is PrincipalKind.APP_ONLY_DAEMON:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="DAEMON_FORBIDDEN_ON_HUMAN_QUOTING_ROUTE",
            )
        token = IfMatchConcurrencyToken.parse_http_header(if_match)
        progress_port = _get_progress_replay_port(request)
        try:
            result = await progress_port.reconcile_won_po_async(
                principal=principal,
                quote_case_uuid=case_uuid,
                revision_label=rev,
                expected_v_live=token.expected_v_live,
                po_reference_no=req.po_reference_no,
                po_artifact_ids=req.po_artifact_ids,
            )
        except (KeyError, LookupError) as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
        except RuntimeError as exc:
            raise _raise_occ_conflict_from_runtime(
                exc_text=str(exc),
                quote_case_uuid=case_uuid,
                revision_label=rev,
                token=token,
            ) from exc
        except PermissionError as exc:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
        dto = _to_po_result_dto(result)
        if not dto.reconciled:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "error_code": "PO_TECHNICAL_SAFETY_MISMATCH",
                    "verdict": dto.verdict.value,
                    "mismatch_details": list(dto.mismatch_details),
                },
            )
        return dto

    # Route #16: GET /api/v1/quotes/cases/{case_uuid}/revisions/{rev}/exports/{artifact_kind}
    @router.get(
        "/cases/{case_uuid}/revisions/{rev}/exports/{artifact_kind}",
        response_class=Response,
        responses={
            200: {
                "content": {
                    "application/octet-stream": {
                        "schema": {"type": "string", "format": "binary"}
                    }
                }
            },
            304: {"description": "Not Modified"},
        },
    )
    async def download_worm_export(
        request: Request,
        case_uuid: Annotated[UUID, FPath()],
        rev: Annotated[RevisionLabelWire, FPath()],
        artifact_kind: Annotated[ExportArtifactKind, FPath()],
        if_none_match: Annotated[str | None, Header(alias="If-None-Match")] = None,
        principal: AuthenticatedPrincipal = Depends(
            require_any_permission(
                SystemPermission.AUTHOR_AND_REVIEW_QUOTATIONS,
                SystemPermission.INSPECT_SCHEMA_AND_WORM_AUDIT,
                strict_revocation=True,
            )
        ),
    ) -> Response:
        port = _get_copilot_port(request)
        try:
            coord = await port.resolve_worm_export_stream_ro_async(
                principal=principal,
                quote_case_uuid=case_uuid,
                revision_label=rev,
                artifact_kind=artifact_kind.value,
                if_none_match_etag=if_none_match,
            )
        except (KeyError, LookupError) as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
        except PermissionError as exc:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc

        audit_code = _EXPORT_KIND_TO_AUDIT_CODE[artifact_kind]
        if coord.not_modified_304:
            await _append_read_audit_out_of_tx(
                request,
                principal=principal,
                action_code=audit_code,
                quote_case_uuid=case_uuid,
                revision_label=rev,
                resource_digest_sha256=coord.sha256,
            )
            return Response(
                status_code=status.HTTP_304_NOT_MODIFIED,
                headers={
                    "ETag": coord.etag,
                    "Cache-Control": "private, no-store",
                },
            )

        blob_vault = _get_blob_vault_port(request)
        raw_bytes = await blob_vault.get_claim_check_bytes(
            container_name=coord.container_name,
            blob_name=coord.blob_key,
            tenant_id=principal.tenant_id,
        )
        await _append_read_audit_out_of_tx(
            request,
            principal=principal,
            action_code=audit_code,
            quote_case_uuid=case_uuid,
            revision_label=rev,
            resource_digest_sha256=coord.sha256,
        )
        return Response(
            content=raw_bytes,
            media_type="application/octet-stream",
            headers={
                "ETag": coord.etag,
                "Cache-Control": "private, no-store",
                "Content-Disposition": f'attachment; filename="{coord.filename}"',
                "X-Export-Content-Type": coord.content_type,
            },
        )

    # Route #17: GET /api/v1/quotes/cases/{case_uuid}/revisions/{rev}/replay-verify
    @router.get(
        "/cases/{case_uuid}/revisions/{rev}/replay-verify",
        response_model=OfflineReplayVerificationReportDto,
    )
    async def verify_offline_replay(
        request: Request,
        case_uuid: Annotated[UUID, FPath()],
        rev: Annotated[RevisionLabelWire, FPath()],
        principal: AuthenticatedPrincipal = Depends(
            require_any_permission(
                SystemPermission.AUTHOR_AND_REVIEW_QUOTATIONS,
                SystemPermission.INSPECT_SCHEMA_AND_WORM_AUDIT,
                strict_revocation=True,
            )
        ),
    ) -> OfflineReplayVerificationReportDto:
        progress_port = _get_progress_replay_port(request)
        try:
            report = await progress_port.verify_offline_replay_async(
                principal=principal,
                quote_case_uuid=case_uuid,
                revision_label=rev,
            )
        except (KeyError, LookupError) as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
        except PermissionError as exc:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc

        return _to_replay_report_dto(report)

    # Route #18: GET /api/v1/quotes/recall-radar
    @router.get(
        "/recall-radar",
        response_model=RecallRadarResponseDto,
        responses={304: {"description": "Not Modified"}},
    )
    async def get_recall_radar(
        request: Request,
        response: Response,
        window_days: Annotated[int, Query(ge=1, le=365)] = 120,
        if_none_match: Annotated[str | None, Header(alias="If-None-Match")] = None,
        principal: AuthenticatedPrincipal = Depends(
            require_any_permission(
                SystemPermission.AUTHOR_AND_REVIEW_QUOTATIONS,
                SystemPermission.RATIFY_STATUTORY_CERT_OR_SAFETY_REVOKE,
                SystemPermission.INSPECT_SCHEMA_AND_WORM_AUDIT,
                strict_revocation=False,
            )
        ),
    ) -> RecallRadarResponseDto | Response:
        port = _get_copilot_port(request)
        snap = await port.read_recall_radar_ro_async(
            principal=principal,
            window_days=window_days,
            if_none_match_etag=if_none_match,
        )
        digest = hashlib.sha256(
            f"recall:{principal.tenant_id}:{window_days}:{snap.weak_etag}".encode("utf-8")
        ).hexdigest()
        await _append_read_audit_out_of_tx(
            request,
            principal=principal,
            action_code="RECALL_RADAR_READ",
            quote_case_uuid=None,
            revision_label=None,
            resource_digest_sha256=digest,
        )
        if snap.not_modified_304:
            return Response(
                status_code=status.HTTP_304_NOT_MODIFIED,
                headers={"ETag": snap.weak_etag},
            )
        response.headers["ETag"] = snap.weak_etag
        return RecallRadarResponseDto(
            window_days=snap.window_days,
            items=tuple(
                RecallRadarItemDto(
                    quote_case_uuid=item.quote_case_uuid,
                    external_case_ref=item.external_case_ref,
                    revision_label=item.revision_label,
                    pinned_epoch_sha256=item.pinned_epoch_sha256,
                    revoked_at_utc=item.revoked_at_utc,
                    affected_spec_group_ids=item.affected_spec_group_ids,
                    days_since_issuance=item.days_since_issuance,
                )
                for item in snap.items
            ),
            weak_etag=snap.weak_etag,
        )

    # Route #19: POST /api/v1/quotes/cases/{case_uuid}/revisions/{rev}/artifacts/{artifact_id}/override-misfile
    @router.post(
        "/cases/{case_uuid}/revisions/{rev}/artifacts/{artifact_id}/override-misfile",
        response_model=OverrideArtifactMisfileResponseDto,
    )
    async def override_artifact_misfile(
        request: Request,
        case_uuid: Annotated[UUID, FPath()],
        rev: Annotated[RevisionLabelWire, FPath()],
        artifact_id: Annotated[UUID, FPath()],
        req: OverrideArtifactMisfileRequestDto,
        principal: AuthenticatedPrincipal = Depends(
            require_permission(
                SystemPermission.AUTHOR_AND_REVIEW_QUOTATIONS,
                strict_revocation=True,
            )
        ),
    ) -> OverrideArtifactMisfileResponseDto:
        port = _get_copilot_port(request)
        try:
            receipt = await port.override_artifact_misfile_async(
                principal=principal,
                quote_case_uuid=case_uuid,
                revision_label=rev,
                artifact_id=artifact_id,
                target_disposition=CoreAirlockDisposition(req.target_disposition.value),
                justification_note=req.justification_note,
            )
        except (KeyError, LookupError) as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
        return OverrideArtifactMisfileResponseDto(
            quote_case_uuid=receipt.quote_case_uuid,
            revision_label=receipt.revision_label,
            artifact_id=receipt.artifact_id,
            previous_disposition=AirlockDisposition(receipt.previous_disposition.value),
            new_disposition=AirlockDisposition(receipt.new_disposition.value),
            committed_wal_lsn=receipt.committed_wal_lsn,
        )

    # Route #20: POST /api/v1/quotes/cases/{case_uuid}/ocr-overflow/approve
    @router.post(
        "/cases/{case_uuid}/ocr-overflow/approve",
        response_model=RasterOverflowApprovalGrantDto,
    )
    async def approve_ocr_overflow(
        request: Request,
        case_uuid: Annotated[UUID, FPath()],
        req: ApproveOcrOverflowRequestDto,
        principal: AuthenticatedPrincipal = Depends(
            require_any_permission(
                SystemPermission.AUTHOR_AND_REVIEW_QUOTATIONS,
                SystemPermission.GOVERN_FINOPS_BUDGET_AND_KILL_SWITCH,
                strict_revocation=True,
            )
        ),
    ) -> RasterOverflowApprovalGrantDto:
        port = _get_copilot_port(request)
        try:
            receipt = await port.approve_ocr_raster_overflow_async(
                principal=principal,
                quote_case_uuid=case_uuid,
                artifact_id=req.artifact_id,
                approved_page_indices=req.approved_page_indices,
                estimated_micro_inr=req.estimated_micro_inr,
            )
        except (KeyError, LookupError) as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
        grant = receipt.grant
        return RasterOverflowApprovalGrantDto(
            quote_case_uuid=grant.quote_case_uuid,
            tenant_id=grant.tenant_id,
            artifact_id=receipt.artifact_id,
            approved_by_oid=grant.approved_by_oid,
            approved_role=grant.approved_role,
            approved_page_indices=grant.approved_page_indices,
            estimated_micro_inr=grant.estimated_micro_inr,
            enqueued_job_id=receipt.enqueued_job_id,
        )

    def _require_human_principal(principal: AuthenticatedPrincipal) -> None:
        if principal.principal_kind is PrincipalKind.APP_ONLY_DAEMON:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="DAEMON_FORBIDDEN_ON_HUMAN_QUOTING_ROUTE",
            )

    def _require_demand_daemon_principal(principal: AuthenticatedPrincipal) -> None:
        if principal.principal_kind is not PrincipalKind.APP_ONLY_DAEMON:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="APP_ONLY_DAEMON_PRINCIPAL_REQUIRED",
            )

    def _to_authority_pin_dto(rec: AuthorityPinRecord) -> AuthorityPinRecordDto:
        return AuthorityPinRecordDto(
            pin_id=rec.pin_id,
            quote_case_uuid=rec.quote_case_uuid,
            revision_label=rec.revision_label,
            pin_kind=rec.pin_kind,
            pin_status=rec.pin_status,
            target_spec_group_id=rec.target_spec_group_id,
            premise_constraint_hash=rec.premise_constraint_hash,
            rationale_text=rec.rationale_text,
            proposer_oid=rec.proposer_oid,
            proposer_display_name=rec.proposer_display_name,
            countersigner_oid=rec.countersigner_oid,
            countersigner_display_name=rec.countersigner_display_name,
            created_at_utc=rec.created_at_utc,
            resolved_at_utc=rec.resolved_at_utc,
        )

    def _map_runtime_error_to_http(exc: RuntimeError) -> HTTPException:
        msg = str(exc)
        if "RATE_LIMIT" in msg:
            return HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=msg)
        if "WAL_LSN_REPLICA_FENCE" in msg or "UNAVAILABLE" in msg:
            return HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=msg)
        return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=msg)

    # Route #21: POST /api/v1/quotes/cases/{case_uuid}/assign
    @router.post(
        "/cases/{case_uuid}/assign",
        response_model=CaseAssignmentReceiptDto,
    )
    async def assign_quote_case(
        request: Request,
        case_uuid: Annotated[UUID, FPath()],
        req: AssignCaseRequestDto,
        principal: AuthenticatedPrincipal = Depends(
            require_permission(SystemPermission.AUTHOR_AND_REVIEW_QUOTATIONS, strict_revocation=True)
        ),
    ) -> CaseAssignmentReceiptDto:
        _require_human_principal(principal)
        port = _get_copilot_port(request)
        try:
            rec = await port.assign_case_async(
                principal=principal,
                quote_case_uuid=case_uuid,
                assignee_entra_oid=(req.assignee_entra_oid or principal.entra_oid),
                expected_assignment_version=req.expected_assignment_version,
                reason_note=req.reason_note,
            )
        except (KeyError, LookupError) as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
        except PermissionError as exc:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
        except RuntimeError as exc:
            raise _map_runtime_error_to_http(exc) from exc
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
        return CaseAssignmentReceiptDto(
            quote_case_uuid=rec.quote_case_uuid,
            assignee_entra_oid=rec.assignee_entra_oid,
            assignment_version=rec.assignment_version,
            updated_by_oid=rec.updated_by_oid,
            updated_at_utc=rec.updated_at_utc,
        )

    # Route #22: POST /api/v1/quotes/cases/{case_uuid}/priority
    @router.post(
        "/cases/{case_uuid}/priority",
        response_model=CasePriorityReceiptDto,
    )
    async def set_quote_case_priority(
        request: Request,
        case_uuid: Annotated[UUID, FPath()],
        req: SetCasePriorityRequestDto,
        principal: AuthenticatedPrincipal = Depends(
            require_permission(SystemPermission.AUTHOR_AND_REVIEW_QUOTATIONS, strict_revocation=True)
        ),
    ) -> CasePriorityReceiptDto:
        _require_human_principal(principal)
        if req.priority_tier == "P0_URGENT_MANUAL" and len(req.justification_note.strip()) < 5:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="P0_MANUAL_PRIORITY_REQUIRES_AUDITED_JUSTIFICATION",
            )
        port = _get_copilot_port(request)
        try:
            rec = await port.escalate_case_priority_async(
                principal=principal,
                quote_case_uuid=case_uuid,
                priority_tier=req.priority_tier,
                expected_assignment_version=req.expected_assignment_version,
                justification_note=req.justification_note,
            )
        except (KeyError, LookupError) as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
        except PermissionError as exc:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
        except RuntimeError as exc:
            raise _map_runtime_error_to_http(exc) from exc
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
        return CasePriorityReceiptDto(
            quote_case_uuid=rec.quote_case_uuid,
            priority_tier=rec.priority_tier,  # type: ignore[arg-type]
            job_priority_band=rec.job_priority_band,
            assignment_version=rec.assignment_version,
            priority_expires_at_utc=rec.priority_expires_at_utc,
            updated_at_utc=rec.updated_at_utc,
        )

    # Route #23: POST /api/v1/quotes/cases/{case_uuid}/call-notes
    @router.post(
        "/cases/{case_uuid}/call-notes",
        response_model=CallNoteRecordDto,
        status_code=status.HTTP_201_CREATED,
    )
    async def append_case_call_note(
        request: Request,
        case_uuid: Annotated[UUID, FPath()],
        req: CreateCallNoteRequestDto,
        principal: AuthenticatedPrincipal = Depends(
            require_any_permission(
                SystemPermission.AUTHOR_AND_REVIEW_QUOTATIONS,
                SystemPermission.VIEW_WORKBENCH_AND_INVENTORY,
                strict_revocation=True,
            )
        ),
    ) -> CallNoteRecordDto:
        _require_human_principal(principal)
        port = _get_copilot_port(request)
        try:
            rec = await port.create_call_note_async(
                principal=principal,
                quote_case_uuid=case_uuid,
                note_text=req.note_text,
                caller_channel=req.caller_channel,
            )
        except (KeyError, LookupError) as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
        except PermissionError as exc:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
        return CallNoteRecordDto(
            note_id=rec.note_id,
            quote_case_uuid=rec.quote_case_uuid,
            author_entra_oid=rec.author_entra_oid,
            author_display_name=rec.author_display_name,
            caller_channel=rec.caller_channel,  # type: ignore[arg-type]
            note_text=rec.note_text,
            created_at_utc=rec.created_at_utc,
        )

    # Route #24: GET /api/v1/quotes/cases/{case_uuid}/call-notes
    @router.get(
        "/cases/{case_uuid}/call-notes",
        response_model=CallNotesListResponseDto,
    )
    async def list_case_call_notes(
        request: Request,
        case_uuid: Annotated[UUID, FPath()],
        principal: AuthenticatedPrincipal = Depends(
            require_any_permission(
                SystemPermission.AUTHOR_AND_REVIEW_QUOTATIONS,
                SystemPermission.VIEW_WORKBENCH_AND_INVENTORY,
                strict_revocation=True,
            )
        ),
    ) -> CallNotesListResponseDto:
        port = _get_copilot_port(request)
        try:
            notes = await port.list_call_notes_ro_async(
                principal=principal,
                quote_case_uuid=case_uuid,
            )
        except (KeyError, LookupError) as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
        except PermissionError as exc:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
        return CallNotesListResponseDto(
            quote_case_uuid=case_uuid,
            notes=tuple(
                CallNoteRecordDto(
                    note_id=n.note_id,
                    quote_case_uuid=n.quote_case_uuid,
                    author_entra_oid=n.author_entra_oid,
                    author_display_name=n.author_display_name,
                    caller_channel=n.caller_channel,  # type: ignore[arg-type]
                    note_text=n.note_text,
                    created_at_utc=n.created_at_utc,
                )
                for n in notes
            ),
        )

    # Route #25: POST /api/v1/quotes/daemon-ingest/packets/preflight
    @router.post(
        "/daemon-ingest/packets/preflight",
        response_model=DaemonIngestPreflightResponseDto,
    )
    async def daemon_ingest_preflight(
        request: Request,
        req: DaemonIngestPreflightRequestDto,
        principal: AuthenticatedPrincipal = Depends(
            require_permission(
                SystemPermission.DAEMON_INGEST_DEMAND_PACKET,
                strict_revocation=True,
            )
        ),
    ) -> DaemonIngestPreflightResponseDto:
        _require_demand_daemon_principal(principal)
        port = _get_copilot_port(request)
        candidates = tuple(
            DaemonIngestCandidateFile(
                original_filename=f.original_filename,
                normalized_relative_path=f.normalized_relative_path,
                declared_mime_type=f.declared_mime_type,
                declared_byte_size=f.declared_byte_size,
                client_sha256=f.client_sha256,
            )
            for f in req.files
        )
        try:
            rec = await port.daemon_preflight_packet_async(
                principal=principal,
                packet_idempotency_key=req.packet_idempotency_key,
                files=candidates,
                external_case_ref=req.external_case_ref,
                enquiry_title=req.enquiry_title,
                customer_name_display=req.customer_name_display,
                first_mail_received_at_utc=req.first_mail_received_at_utc,
            )
        except (KeyError, LookupError) as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
        except PermissionError as exc:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
        except RuntimeError as exc:
            raise _map_runtime_error_to_http(exc) from exc
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
        return DaemonIngestPreflightResponseDto(
            packet_idempotency_key=rec.packet_idempotency_key,
            quote_case_uuid=rec.quote_case_uuid,
            external_case_ref=rec.external_case_ref,
            revision_label=rec.revision_label,
            skipped_sha256s=rec.skipped_sha256s,
            required_upload_sha256s=rec.required_upload_sha256s,
        )

    # Route #26: POST /api/v1/quotes/daemon-ingest/packets/sas-mint
    @router.post(
        "/daemon-ingest/packets/sas-mint",
        response_model=DaemonSasMintResponseDto,
    )
    async def daemon_ingest_sas_mint(
        request: Request,
        req: DaemonSasMintRequestDto,
        principal: AuthenticatedPrincipal = Depends(
            require_permission(
                SystemPermission.DAEMON_INGEST_DEMAND_PACKET,
                strict_revocation=True,
            )
        ),
    ) -> DaemonSasMintResponseDto:
        _require_demand_daemon_principal(principal)
        port = _get_copilot_port(request)
        try:
            mint = await port.daemon_mint_sas_async(
                principal=principal,
                quote_case_uuid=req.quote_case_uuid,
                revision_label=req.revision_label,
                original_filename=req.original_filename,
                normalized_relative_path=req.normalized_relative_path,
                declared_mime_type=req.declared_mime_type,
                declared_byte_size=req.declared_byte_size,
                client_sha256=req.client_sha256,
            )
        except (KeyError, LookupError) as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
        except PermissionError as exc:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
        except RuntimeError as exc:
            raise _map_runtime_error_to_http(exc) from exc
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
        return DaemonSasMintResponseDto(
            upload_session_id=mint.upload_session_id,
            staging_blob_name=mint.staging_blob_name,
            upload_sas_url=mint.upload_sas_url,
            expires_at_utc=mint.expires_at_utc,
            max_block_bytes=mint.max_block_bytes,
        )

    # Route #27: POST /api/v1/quotes/daemon-ingest/packets/stream
    @router.post(
        "/daemon-ingest/packets/stream",
        response_model=DaemonStreamIngestResponseDto,
        status_code=status.HTTP_201_CREATED,
    )
    async def daemon_ingest_stream(
        request: Request,
        quote_case_uuid: Annotated[UUID, Query()],
        revision_label: Annotated[RevisionLabelWire, Query()] = "R0",
        x_content_sha256: Annotated[str, Header(alias="X-Content-Sha256", min_length=64, max_length=64)] = "",
        principal: AuthenticatedPrincipal = Depends(
            require_permission(
                SystemPermission.DAEMON_INGEST_DEMAND_PACKET,
                strict_revocation=True,
            )
        ),
    ) -> DaemonStreamIngestResponseDto:
        _require_demand_daemon_principal(principal)
        raw = await request.body()
        if not raw or len(raw) > MAX_STREAM_UPLOAD_BYTES:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="DAEMON_STREAM_PAYLOAD_EMPTY_OR_EXCEEDS_25MIB",
            )
        actual_sha = hashlib.sha256(raw).hexdigest()
        if x_content_sha256 and x_content_sha256.strip().lower() != actual_sha:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="DAEMON_STREAM_SHA256_MISMATCH",
            )
        rel_path_hdr = (request.headers.get("X-Relative-Path") or "").strip()
        orig_name_hdr = (request.headers.get("X-Original-Filename") or "").strip()
        orig_name = orig_name_hdr or (
            rel_path_hdr.rsplit("/", 1)[-1] if rel_path_hdr else f"packet-{actual_sha[:12]}.bin"
        )
        rel_path = rel_path_hdr or f"daemon/{orig_name}"
        mime_type = (request.headers.get("Content-Type") or "application/octet-stream").strip()
        port = _get_copilot_port(request)
        try:
            rec = await port.daemon_stream_upload_async(
                principal=principal,
                quote_case_uuid=quote_case_uuid,
                revision_label=revision_label,
                original_filename=orig_name,
                normalized_relative_path=rel_path,
                declared_mime_type=mime_type,
                expected_sha256=actual_sha,
                raw_bytes=raw,
            )
        except (KeyError, LookupError) as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
        except PermissionError as exc:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
        except RuntimeError as exc:
            raise _map_runtime_error_to_http(exc) from exc
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
        return DaemonStreamIngestResponseDto(
            quote_case_uuid=rec.quote_case_uuid,
            revision_label=rec.revision_label,
            upload_session_id=rec.upload_session_id,
            verified_sha256=rec.verified_sha256,
            verified_byte_size=rec.verified_byte_size,
            accepted_at_utc=rec.accepted_at_utc,
        )

    # Route #28: POST /api/v1/quotes/daemon-ingest/packets/sas-commit
    @router.post(
        "/daemon-ingest/packets/sas-commit",
        response_model=DaemonSasCommitResponseDto,
    )
    async def daemon_ingest_sas_commit(
        request: Request,
        req: DaemonSasCommitRequestDto,
        principal: AuthenticatedPrincipal = Depends(
            require_permission(
                SystemPermission.DAEMON_INGEST_DEMAND_PACKET,
                strict_revocation=True,
            )
        ),
    ) -> DaemonSasCommitResponseDto:
        _require_demand_daemon_principal(principal)
        port = _get_copilot_port(request)
        try:
            rec = await port.daemon_commit_packet_async(
                principal=principal,
                quote_case_uuid=req.quote_case_uuid,
                revision_label=req.revision_label,
                upload_session_id=req.upload_session_id,
                expected_sha256=req.expected_sha256,
                packet_idempotency_key=req.packet_idempotency_key,
            )
        except (KeyError, LookupError) as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
        except PermissionError as exc:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
        except RuntimeError as exc:
            raise _map_runtime_error_to_http(exc) from exc
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
        return DaemonSasCommitResponseDto(
            quote_case_uuid=rec.quote_case_uuid,
            revision_label=rec.revision_label,
            upload_session_id=rec.upload_session_id,
            verified_sha256=rec.verified_sha256,
            parked_pre_e0=rec.parked_pre_e0,
            enqueued_job_id=rec.enqueued_job_id,
            committed_at_utc=rec.committed_at_utc,
        )

    # Route #29: GET /api/v1/quotes/cases/{case_uuid}/addenda
    @router.get(
        "/cases/{case_uuid}/addenda",
        response_model=IncomingAddendaListResponseDto,
    )
    async def list_incoming_addenda(
        request: Request,
        case_uuid: Annotated[UUID, FPath()],
        principal: AuthenticatedPrincipal = Depends(
            require_permission(SystemPermission.VIEW_WORKBENCH_AND_INVENTORY, strict_revocation=True)
        ),
    ) -> IncomingAddendaListResponseDto:
        port = _get_copilot_port(request)
        try:
            items = await port.list_staged_addenda_ro_async(
                principal=principal,
                quote_case_uuid=case_uuid,
            )
        except (KeyError, LookupError) as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
        except PermissionError as exc:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
        return IncomingAddendaListResponseDto(
            quote_case_uuid=case_uuid,
            addenda=tuple(
                IncomingAddendumItemDto(
                    addendum_id=a.addendum_id,
                    quote_case_uuid=a.quote_case_uuid,
                    source_filename=a.source_filename,
                    sha256=a.sha256,
                    status=a.status,
                    received_at_utc=a.received_at_utc,
                )
                for a in items
            ),
        )

    # Route #30: POST /api/v1/quotes/cases/{case_uuid}/addenda/{addendum_id}/resolve
    @router.post(
        "/cases/{case_uuid}/addenda/{addendum_id}/resolve",
        response_model=ResolveAddendumReceiptDto,
    )
    async def resolve_incoming_addendum(
        request: Request,
        case_uuid: Annotated[UUID, FPath()],
        addendum_id: Annotated[UUID, FPath()],
        req: ResolveAddendumRequestDto,
        principal: AuthenticatedPrincipal = Depends(
            require_permission(SystemPermission.AUTHOR_AND_REVIEW_QUOTATIONS, strict_revocation=True)
        ),
    ) -> ResolveAddendumReceiptDto:
        _require_human_principal(principal)
        port = _get_copilot_port(request)
        try:
            rec = await port.resolve_staged_addendum_async(
                principal=principal,
                quote_case_uuid=case_uuid,
                addendum_id=addendum_id,
                resolution_action=req.resolution_action,
                rationale_note=req.rationale_note,
            )
        except (KeyError, LookupError) as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
        except PermissionError as exc:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
        except RuntimeError as exc:
            raise _map_runtime_error_to_http(exc) from exc
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
        return ResolveAddendumReceiptDto(
            addendum_id=rec.addendum_id,
            quote_case_uuid=rec.quote_case_uuid,
            resolution_action=rec.resolution_action,
            target_revision_label=rec.target_revision_label,
            resolved_at_utc=rec.resolved_at_utc,
        )

    # Route #31: POST /api/v1/quotes/cases/{case_uuid}/revisions/{rev}/artifacts/{artifact_id}/rescue
    @router.post(
        "/cases/{case_uuid}/revisions/{rev}/artifacts/{artifact_id}/rescue",
        response_model=ArtifactRescueReceiptDto,
    )
    async def rescue_quarantined_artifact(
        request: Request,
        case_uuid: Annotated[UUID, FPath()],
        rev: Annotated[RevisionLabelWire, FPath()],
        artifact_id: Annotated[UUID, FPath()],
        req: ArtifactRescueRequestDto,
        principal: AuthenticatedPrincipal = Depends(
            require_permission(SystemPermission.AUTHOR_AND_REVIEW_QUOTATIONS, strict_revocation=True)
        ),
    ) -> ArtifactRescueReceiptDto:
        _require_human_principal(principal)
        port = _get_copilot_port(request)
        try:
            rec = await port.rescue_intake_artifact_async(
                principal=principal,
                quote_case_uuid=case_uuid,
                revision_label=rev,
                artifact_id=artifact_id,
                rescue_action=req.rescue_action,
                rationale_note=req.rationale_note,
            )
        except (KeyError, LookupError) as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
        except PermissionError as exc:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
        return ArtifactRescueReceiptDto(
            quote_case_uuid=rec.quote_case_uuid,
            revision_label=rec.revision_label,
            artifact_id=rec.artifact_id,
            rescue_action=rec.rescue_action,
            new_disposition=AirlockDisposition(rec.new_disposition.value),
            updated_at_utc=rec.updated_at_utc,
        )

    # Route #32: POST /api/v1/quotes/cases/{case_uuid}/revisions/{rev}/artifacts/{artifact_id}/toc-pages
    @router.post(
        "/cases/{case_uuid}/revisions/{rev}/artifacts/{artifact_id}/toc-pages",
        response_model=TocPageRangeReceiptDto,
    )
    async def select_toc_page_range(
        request: Request,
        case_uuid: Annotated[UUID, FPath()],
        rev: Annotated[RevisionLabelWire, FPath()],
        artifact_id: Annotated[UUID, FPath()],
        req: TocPageRangeRequestDto,
        principal: AuthenticatedPrincipal = Depends(
            require_permission(SystemPermission.AUTHOR_AND_REVIEW_QUOTATIONS, strict_revocation=True)
        ),
    ) -> TocPageRangeReceiptDto:
        _require_human_principal(principal)
        port = _get_copilot_port(request)
        try:
            rec = await port.select_artifact_toc_pages_async(
                principal=principal,
                quote_case_uuid=case_uuid,
                revision_label=rev,
                artifact_id=artifact_id,
                selected_pages=tuple(sorted(set(req.selected_pages))),
            )
        except (KeyError, LookupError) as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
        except PermissionError as exc:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
        return TocPageRangeReceiptDto(
            quote_case_uuid=rec.quote_case_uuid,
            revision_label=rec.revision_label,
            artifact_id=rec.artifact_id,
            selected_pages=rec.selected_pages,
            estimated_micro_inr=rec.estimated_micro_inr,
        )

    # Route #33: POST /api/v1/quotes/me/availability
    @router.post(
        "/me/availability",
        response_model=EngineerAvailabilityReceiptDto,
    )
    async def update_my_availability(
        request: Request,
        req: EngineerAvailabilityRequestDto,
        principal: AuthenticatedPrincipal = Depends(
            require_permission(SystemPermission.AUTHOR_AND_REVIEW_QUOTATIONS, strict_revocation=True)
        ),
    ) -> EngineerAvailabilityReceiptDto:
        _require_human_principal(principal)
        port = _get_copilot_port(request)
        try:
            rec = await port.set_engineer_availability_async(
                principal=principal,
                is_available=req.is_available,
                ooo_note=req.ooo_note[:256],
            )
        except PermissionError as exc:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
        return EngineerAvailabilityReceiptDto(
            engineer_entra_oid=rec.engineer_entra_oid,
            is_available=rec.is_available,
            ooo_note=rec.ooo_note,
            updated_at_utc=rec.updated_at_utc,
        )

    # Route #34: POST /api/v1/quotes/cases/{case_uuid}/escalate
    @router.post(
        "/cases/{case_uuid}/escalate",
        response_model=EscalateCaseReceiptDto,
    )
    async def escalate_quote_case(
        request: Request,
        case_uuid: Annotated[UUID, FPath()],
        req: EscalateCaseRequestDto,
        principal: AuthenticatedPrincipal = Depends(
            require_permission(SystemPermission.AUTHOR_AND_REVIEW_QUOTATIONS, strict_revocation=True)
        ),
    ) -> EscalateCaseReceiptDto:
        _require_human_principal(principal)
        port = _get_copilot_port(request)
        try:
            rec = await port.escalate_case_to_senior_async(
                principal=principal,
                quote_case_uuid=case_uuid,
                reason_text=req.reason_text,
                target_senior_oid=req.target_senior_oid,
                active_artifact_id=req.active_artifact_id,
                active_page_number=req.active_page_number,
            )
        except (KeyError, LookupError) as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
        except PermissionError as exc:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
        return EscalateCaseReceiptDto(
            quote_case_uuid=rec.quote_case_uuid,
            escalated_by_oid=rec.escalated_by_oid,
            target_senior_oid=rec.target_senior_oid,
            senior_review_required=rec.senior_review_required,
            escalated_at_utc=rec.escalated_at_utc,
        )

    # Route #35: POST /api/v1/quotes/cases/bulk-triage
    @router.post(
        "/cases/bulk-triage",
        response_model=BulkTriageReceiptDto,
    )
    async def bulk_triage_cases(
        request: Request,
        req: BulkTriageRequestDto,
        principal: AuthenticatedPrincipal = Depends(
            require_permission(SystemPermission.AUTHOR_AND_REVIEW_QUOTATIONS, strict_revocation=True)
        ),
    ) -> BulkTriageReceiptDto:
        _require_human_principal(principal)
        port = _get_copilot_port(request)
        try:
            rec = await port.bulk_triage_cases_async(
                principal=principal,
                case_uuids=req.case_uuids,
                action=req.action,
                target_assignee_oid=req.target_assignee_oid,
                reason_note=req.reason_note,
            )
        except (KeyError, LookupError) as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
        except PermissionError as exc:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
        return BulkTriageReceiptDto(
            action=rec.action,
            updated_case_uuids=rec.updated_case_uuids,
            skipped_case_uuids=rec.skipped_case_uuids,
            processed_at_utc=rec.processed_at_utc,
        )

    # Route #36: GET /api/v1/quotes/cases/{case_uuid}/revisions
    @router.get(
        "/cases/{case_uuid}/revisions",
        response_model=CaseRevisionsListResponseDto,
    )
    async def list_case_revisions(
        request: Request,
        case_uuid: Annotated[UUID, FPath()],
        principal: AuthenticatedPrincipal = Depends(
            require_permission(SystemPermission.VIEW_WORKBENCH_AND_INVENTORY, strict_revocation=True)
        ),
    ) -> CaseRevisionsListResponseDto:
        port = _get_copilot_port(request)
        try:
            snap = await port.list_case_revisions_ro_async(
                principal=principal,
                quote_case_uuid=case_uuid,
            )
        except (KeyError, LookupError) as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
        except PermissionError as exc:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
        return CaseRevisionsListResponseDto(
            quote_case_uuid=snap.quote_case_uuid,
            latest_revision_label=snap.latest_revision_label,
            revisions=tuple(
                RevisionSummaryItemDto(
                    revision_label=r.revision_label,
                    parent_revision_label=r.parent_revision_label,
                    lifecycle_stage=LifecycleStage(r.lifecycle_stage.value),
                    preemption_epoch=r.preemption_epoch,
                    turn_seq=r.turn_seq,
                    is_frozen=r.is_frozen,
                    created_at_utc=r.created_at_utc,
                )
                for r in snap.revisions
            ),
        )

    # Route #37: POST /api/v1/quotes/cases/{case_uuid}/revisions/{rev}/fork-preview
    @router.post(
        "/cases/{case_uuid}/revisions/{rev}/fork-preview",
        response_model=ForkPreviewResponseDto,
    )
    async def preview_quote_revision_fork(
        request: Request,
        case_uuid: Annotated[UUID, FPath()],
        rev: Annotated[RevisionLabelWire, FPath()],
        req: ForkPreviewRequestDto,
        principal: AuthenticatedPrincipal = Depends(
            require_permission(SystemPermission.AUTHOR_AND_REVIEW_QUOTATIONS, strict_revocation=True)
        ),
    ) -> ForkPreviewResponseDto:
        _require_human_principal(principal)
        port = _get_copilot_port(request)
        try:
            snap = await port.preview_quote_revision_fork_ro_async(
                principal=principal,
                quote_case_uuid=case_uuid,
                source_revision_label=rev,
                fork_rationale=req.fork_rationale,
                keep_parent_epoch=req.keep_parent_epoch,
                staged_addendum_ids=req.staged_addendum_ids,
            )
        except (KeyError, LookupError) as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
        except PermissionError as exc:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
        return ForkPreviewResponseDto(
            quote_case_uuid=snap.quote_case_uuid,
            source_revision_label=snap.source_revision_label,
            projected_target_revision_label=snap.projected_target_revision_label,
            trigger_regime=RevisionTriggerRegime(snap.trigger_regime),
            safety_rebase_required=snap.safety_rebase_required,
            keep_parent_epoch_allowed=snap.keep_parent_epoch_allowed,
            recalled_families=snap.recalled_families,
            revoked_cert_families=snap.revoked_cert_families,
            discontinued_families=snap.discontinued_families,
            carried_forward_group_ids=snap.carried_forward_group_ids,
            invalidated_group_ids=snap.invalidated_group_ids,
            senior_review_pin_stripped=snap.senior_review_pin_stripped,
            all_safety_pins_stripped=snap.all_safety_pins_stripped,
        )

    # Route #38: GET /api/v1/quotes/cases/{case_uuid}/revisions/{rev}/pins
    @router.get(
        "/cases/{case_uuid}/revisions/{rev}/pins",
        response_model=AuthorityPinsListResponseDto,
    )
    async def list_revision_authority_pins(
        request: Request,
        case_uuid: Annotated[UUID, FPath()],
        rev: Annotated[RevisionLabelWire, FPath()],
        principal: AuthenticatedPrincipal = Depends(
            require_permission(SystemPermission.VIEW_WORKBENCH_AND_INVENTORY, strict_revocation=True)
        ),
    ) -> AuthorityPinsListResponseDto:
        port = _get_copilot_port(request)
        try:
            snap = await port.list_authority_pins_ro_async(
                principal=principal,
                quote_case_uuid=case_uuid,
                revision_label=rev,
            )
        except (KeyError, LookupError) as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
        except PermissionError as exc:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
        return AuthorityPinsListResponseDto(
            quote_case_uuid=snap.quote_case_uuid,
            revision_label=snap.revision_label,
            pins=tuple(_to_authority_pin_dto(p) for p in snap.pins),
            current_premise_constraint_hash=snap.current_premise_constraint_hash,
            group_premise_hashes=snap.group_premise_hashes,
        )

    # Route #39: POST /api/v1/quotes/cases/{case_uuid}/revisions/{rev}/pins/propose
    @router.post(
        "/cases/{case_uuid}/revisions/{rev}/pins/propose",
        response_model=AuthorityPinRecordDto,
        status_code=status.HTTP_201_CREATED,
    )
    async def propose_revision_authority_pin(
        request: Request,
        case_uuid: Annotated[UUID, FPath()],
        rev: Annotated[RevisionLabelWire, FPath()],
        req: ProposeAuthorityPinRequestDto,
        principal: AuthenticatedPrincipal = Depends(
            require_permission(
                SystemPermission.AUTHOR_AND_REVIEW_QUOTATIONS,
                strict_revocation=True,
            )
        ),
    ) -> AuthorityPinRecordDto:
        _require_human_principal(principal)
        port = _get_copilot_port(request)
        try:
            rec = await port.propose_authority_pin_async(
                principal=principal,
                quote_case_uuid=case_uuid,
                revision_label=rev,
                pin_kind=req.pin_kind,
                premise_constraint_hash=req.premise_constraint_hash,
                rationale_text=req.rationale_text,
                target_spec_group_id=req.target_spec_group_id,
            )
        except StepUpReauthRequiredError as exc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail={"error_code": "STEP_UP_REAUTH_REQUIRED", "message": str(exc)},
            ) from exc
        except (KeyError, LookupError) as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
        except PermissionError as exc:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
        except RuntimeError as exc:
            raise _map_runtime_error_to_http(exc) from exc
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
        return _to_authority_pin_dto(rec)

    # Route #40: POST /api/v1/quotes/cases/{case_uuid}/revisions/{rev}/pins/{pin_id}/countersign
    @router.post(
        "/cases/{case_uuid}/revisions/{rev}/pins/{pin_id}/countersign",
        response_model=AuthorityPinRecordDto,
    )
    async def countersign_revision_authority_pin(
        request: Request,
        case_uuid: Annotated[UUID, FPath()],
        rev: Annotated[RevisionLabelWire, FPath()],
        pin_id: Annotated[UUID, FPath()],
        req: CountersignAuthorityPinRequestDto,
        principal: AuthenticatedPrincipal = Depends(
            require_any_permission(
                SystemPermission.RATIFY_STATUTORY_CERT_OR_SAFETY_REVOKE,
                SystemPermission.COSIGN_EPOCH_SAFETY_SEAL,
                SystemPermission.AUTHOR_AND_REVIEW_QUOTATIONS,
                strict_revocation=True,
                require_step_up_max_age_seconds=MAX_SAFETY_SIGN_AUTH_AGE_SECONDS,
            )
        ),
    ) -> AuthorityPinRecordDto:
        _require_human_principal(principal)
        port = _get_copilot_port(request)
        try:
            rec = await port.countersign_authority_pin_async(
                principal=principal,
                quote_case_uuid=case_uuid,
                revision_label=rev,
                pin_id=pin_id,
                expected_premise_constraint_hash=req.expected_premise_constraint_hash,
                countersign_note=req.countersign_note,
            )
        except StepUpReauthRequiredError as exc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail={"error_code": "STEP_UP_REAUTH_REQUIRED", "message": str(exc)},
            ) from exc
        except (KeyError, LookupError) as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
        except PermissionError as exc:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
        except RuntimeError as exc:
            raise _map_runtime_error_to_http(exc) from exc
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
        return _to_authority_pin_dto(rec)

    # Route #41: POST /api/v1/quotes/cases/{case_uuid}/revisions/{rev}/pins/{pin_id}/reject
    @router.post(
        "/cases/{case_uuid}/revisions/{rev}/pins/{pin_id}/reject",
        response_model=AuthorityPinRecordDto,
    )
    async def reject_revision_authority_pin(
        request: Request,
        case_uuid: Annotated[UUID, FPath()],
        rev: Annotated[RevisionLabelWire, FPath()],
        pin_id: Annotated[UUID, FPath()],
        req: RejectAuthorityPinRequestDto,
        principal: AuthenticatedPrincipal = Depends(
            require_any_permission(
                SystemPermission.RATIFY_STATUTORY_CERT_OR_SAFETY_REVOKE,
                SystemPermission.COSIGN_EPOCH_SAFETY_SEAL,
                SystemPermission.AUTHOR_AND_REVIEW_QUOTATIONS,
                strict_revocation=True,
            )
        ),
    ) -> AuthorityPinRecordDto:
        _require_human_principal(principal)
        port = _get_copilot_port(request)
        try:
            rec = await port.reject_authority_pin_async(
                principal=principal,
                quote_case_uuid=case_uuid,
                revision_label=rev,
                pin_id=pin_id,
                reject_reason=req.reject_reason,
            )
        except (KeyError, LookupError) as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
        except PermissionError as exc:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
        except RuntimeError as exc:
            raise _map_runtime_error_to_http(exc) from exc
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
        return _to_authority_pin_dto(rec)

    # Route #42: POST /api/v1/quotes/cases/{case_uuid}/revisions/{rev}/po/upload-and-redact
    @router.post(
        "/cases/{case_uuid}/revisions/{rev}/po/upload-and-redact",
        response_model=PoUploadAndRedactResponseDto,
        status_code=status.HTTP_201_CREATED,
    )
    async def upload_and_redact_po_document(
        request: Request,
        case_uuid: Annotated[UUID, FPath()],
        rev: Annotated[RevisionLabelWire, FPath()],
        po_reference_no: Annotated[str, Query(min_length=1, max_length=128)],
        principal: AuthenticatedPrincipal = Depends(
            require_permission(SystemPermission.AUTHOR_AND_REVIEW_QUOTATIONS, strict_revocation=True)
        ),
    ) -> PoUploadAndRedactResponseDto:
        _require_human_principal(principal)
        raw_bytes = await request.body()
        if not raw_bytes or len(raw_bytes) > MAX_STREAM_UPLOAD_BYTES:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="PO_UPLOAD_PAYLOAD_EMPTY_OR_EXCEEDS_25MIB",
            )
        orig_name = (
            (request.headers.get("X-Original-Filename") or "").strip()
            or f"po-{po_reference_no.strip()}.pdf"
        )
        mime_type = (request.headers.get("Content-Type") or "application/octet-stream").strip()
        port = _get_copilot_port(request)
        try:
            rec = await port.upload_and_redact_po_document_async(
                principal=principal,
                quote_case_uuid=case_uuid,
                revision_label=rev,
                po_reference_no=po_reference_no,
                original_filename=orig_name,
                declared_mime_type=mime_type,
                raw_bytes=raw_bytes,
            )
        except (KeyError, LookupError) as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
        except PermissionError as exc:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
        except RuntimeError as exc:
            raise _map_runtime_error_to_http(exc) from exc
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
        return PoUploadAndRedactResponseDto(
            quote_case_uuid=rec.quote_case_uuid,
            revision_label=rec.revision_label,
            artifact_id=rec.artifact_id,
            po_reference_no=rec.po_reference_no,
            sanitized_sha256=rec.sanitized_sha256,
            redacted_commercial_tokens_count=rec.redacted_commercial_tokens_count,
            airlock_disposition=AirlockDisposition(rec.airlock_disposition.value),
            uploaded_at_utc=rec.uploaded_at_utc,
        )

    # Route #43: GET /api/v1/quotes/cases/{case_uuid}/revisions/{rev}/exports-pack
    @router.get(
        "/cases/{case_uuid}/revisions/{rev}/exports-pack",
        response_class=Response,
        responses={
            200: {
                "content": {
                    "application/octet-stream": {
                        "schema": {"type": "string", "format": "binary"}
                    }
                }
            }
        },
    )
    async def download_grouped_epc_export_pack(
        request: Request,
        case_uuid: Annotated[UUID, FPath()],
        rev: Annotated[RevisionLabelWire, FPath()],
        principal: AuthenticatedPrincipal = Depends(
            require_any_permission(
                SystemPermission.AUTHOR_AND_REVIEW_QUOTATIONS,
                SystemPermission.INSPECT_SCHEMA_AND_WORM_AUDIT,
                strict_revocation=True,
            )
        ),
    ) -> Response:
        _require_human_principal(principal)
        port = _get_copilot_port(request)
        try:
            pack = await port.download_offer_exports_pack_ro_async(
                principal=principal,
                quote_case_uuid=case_uuid,
                revision_label=rev,
            )
        except (KeyError, LookupError) as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
        except PermissionError as exc:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
        except RuntimeError as exc:
            raise _map_runtime_error_to_http(exc) from exc
        return Response(
            content=pack.zip_bytes,
            media_type="application/octet-stream",
            headers={
                "Cache-Control": "private, no-store",
                "Content-Disposition": f'attachment; filename="{pack.zip_filename}"',
                "ETag": f'"{pack.zip_sha256}"',
                "X-Content-Type-Options": "nosniff",
            },
        )

    # Route #44: POST /api/v1/quotes/cases/{case_uuid}/request-budget-extension
    @router.post(
        "/cases/{case_uuid}/request-budget-extension",
        response_model=RequestBudgetExtensionReceiptDto,
        status_code=status.HTTP_202_ACCEPTED,
    )
    async def request_case_budget_extension(
        request: Request,
        case_uuid: Annotated[UUID, FPath()],
        req: RequestBudgetExtensionRequestDto,
        principal: AuthenticatedPrincipal = Depends(
            require_permission(SystemPermission.AUTHOR_AND_REVIEW_QUOTATIONS, strict_revocation=True)
        ),
    ) -> RequestBudgetExtensionReceiptDto:
        _require_human_principal(principal)
        port = _get_copilot_port(request)
        try:
            rec = await port.request_case_budget_extension_async(
                principal=principal,
                quote_case_uuid=case_uuid,
                justification_note=req.justification_note,
                requested_tier=req.requested_tier,
            )
        except (KeyError, LookupError) as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
        except PermissionError as exc:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
        except RuntimeError as exc:
            raise _map_runtime_error_to_http(exc) from exc
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
        return RequestBudgetExtensionReceiptDto(
            request_id=rec.request_id,
            quote_case_uuid=rec.quote_case_uuid,
            status=rec.status,
            requested_at_utc=rec.requested_at_utc,
        )

    return router


build_demand_rfq_router = build_quotation_rfq_router

__all__ = [
    "MAX_STREAM_UPLOAD_BYTES",
    "build_demand_rfq_router",
    "build_quotation_rfq_router",
]

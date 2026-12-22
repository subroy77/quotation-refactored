"""Ring 3A Driving Ports for Demand-Side Glassbox Quotation Co-Pilot, Progress & Offline Replay (`Q-DS-19`, `Q-DS-25`, `D-05`, `D-06 § 3.2`).

Pure Python 3.12 Protocols and frozen DTOs (`0` external SDKs, `0` floats, `0` `Any`, `0` mutable fields).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
import re
from typing import Literal, Protocol, runtime_checkable
from uuid import UUID

from src.core.contexts.intake_triage.aggregates import (
    AirlockDisposition,
    MaskedColumnFingerprint,
    PostOcrVerificationState,
)
from src.core.ports.driven.demand_optical_ports import RasterOverflowApprovalGrant
from src.core.ports.driven.demand_projection_dtos import (
    ArtifactAirlockAndFingerprintProjection as ArtifactAirlockAndFingerprintProjection,
    ArtifactMisfileOverrideReceipt as ArtifactMisfileOverrideReceipt,
    ArtifactOpticalManifestRecord as ArtifactOpticalManifestRecord,
    ArtifactRescueReceipt as ArtifactRescueReceipt,
    AuthorityApprovalPinCommand as AuthorityApprovalPinCommand,
    AuthorityPinRecord as AuthorityPinRecord,
    AuthorityPinsSnapshot as AuthorityPinsSnapshot,
    AuthorizedPagePngBlobCoord as AuthorizedPagePngBlobCoord,
    BulkTriageReceipt as BulkTriageReceipt,
    CallNoteRecord as CallNoteRecord,
    CaseAssignmentReceipt as CaseAssignmentReceipt,
    CaseBudgetExtensionReceipt as CaseBudgetExtensionReceipt,
    CasePriorityReceipt as CasePriorityReceipt,
    CaseRevisionsSnapshot as CaseRevisionsSnapshot,
    DaemonIngestCandidateFile as DaemonIngestCandidateFile,
    DaemonIngestPreflightReceipt as DaemonIngestPreflightReceipt,
    DaemonSasCommitReceipt as DaemonSasCommitReceipt,
    DaemonStreamIngestReceipt as DaemonStreamIngestReceipt,
    EngineerAvailabilityReceipt as EngineerAvailabilityReceipt,
    EscalateCaseReceipt as EscalateCaseReceipt,
    ForkPreviewSnapshot as ForkPreviewSnapshot,
    IncomingAddendumItemRecord as IncomingAddendumItemRecord,
    NormalizedBBoxBpsRecord as NormalizedBBoxBpsRecord,
    OfferExportsPackPayload as OfferExportsPackPayload,
    PageAnchorsEntryRecord as PageAnchorsEntryRecord,
    PageExtractionCacheSummaryRecord as PageExtractionCacheSummaryRecord,
    PdfAnchorKindLiteral as PdfAnchorKindLiteral,
    PdfSpatialAnchorRecord as PdfSpatialAnchorRecord,
    PoUploadAndRedactReceipt as PoUploadAndRedactReceipt,
    QuarantineSasMintReceipt as QuarantineSasMintReceipt,
    QuoteCaseHeadView as QuoteCaseHeadView,
    ResolveAddendumReceipt as ResolveAddendumReceipt,
    RevisionSummaryItemRecord as RevisionSummaryItemRecord,
    SinglePageOpticalAnchorsRecord as SinglePageOpticalAnchorsRecord,
    SpotlightTargetRecord as SpotlightTargetRecord,
    SubWordAmberHaloSpanRecord as SubWordAmberHaloSpanRecord,
    TableSpannedCellSidecarRecord as TableSpannedCellSidecarRecord,
    TocPageRangeReceipt as TocPageRangeReceipt,
    TokenCalloutRefRecord as TokenCalloutRefRecord,
)
from src.core.ports.driven.demand_quote_case_repository_port import (
    CommittedTurnReceipt,
    FrozenQuoteIssuanceReceipt,
)
from src.core.ports.driven.quotation_driven_ports import (
    DemandArtifactPreflightCandidate,
    DemandArtifactPreflightDecision,
)
from src.core.shared_kernel.compliance_precedence_contracts import AuthorityTier
from src.core.shared_kernel.demand.demand_copilot_enums import (
    CopilotPaceMode,
    SteeringCommandKind,
    TurnExecutionStatus,
)
from src.core.shared_kernel.demand.demand_glassbox_models import TurnGlassboxEnvelope
from src.core.shared_kernel.identity_and_governance import (
    AuthenticatedPrincipal,
    OverridePrecedenceRank,
    StepUpPrincipalAttestation,
)
from src.core.shared_kernel.override_and_epoch_governance import (
    OverridePromotionScope,
    PoReconciliationHyperedgeResult,
    QuoteOverrideReasonKind,
)
from src.core.shared_kernel.primitives import CompositeVersionVector, WalLsn
from src.core.shared_kernel.sourcing_and_valuation_models import CommercialScopeMode
from src.core.shared_kernel.worm_ledger import OfflineReplayVerificationReport
from src.core.systems.quotation_lifecycle_engine import LifecycleStage

_HEX64_RE = re.compile(r"\A[0-9a-f]{64}\Z", re.ASCII)

_REV_LABEL_RE = re.compile(r"\AR[0-9]{1,4}\Z", re.ASCII)

_QUARANTINE_URI_RE = re.compile(
    r"\Ablob://demand-rfq-quarantine/staging/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/[^\s]+\Z",
    re.ASCII,
)


def _require_strict_int(val: object, field_name: str, minimum: int = 0) -> None:
    if not isinstance(val, int) or isinstance(val, bool) or val < minimum:
        raise ValueError(f"{field_name} must be strict int >= {minimum}")


@dataclass(frozen=True, slots=True)
class OverrideReSolveCommand:
    """Mandatory async full-physics and CEGAR slot-override command replacing LM-04 string concatenation."""

    quote_case_uuid: UUID
    revision_label: str
    spec_group_id: str
    slot_id: str
    override_value: str
    reason_chip: QuoteOverrideReasonKind
    promotion_scope: OverridePromotionScope | None
    justification_note: str
    expected_v_live: CompositeVersionVector
    expected_turn_seq: int


@dataclass(frozen=True, slots=True)
class UploadedArtifactDescriptor:
    """Descriptor for an inbound buyer packet file staged in demand-rfq-quarantine."""

    upload_id: UUID
    original_filename: str
    normalized_relative_path: str
    declared_mime_type: str
    declared_byte_size: int
    sha256: str
    quarantine_blob_uri: str

    def __post_init__(self) -> None:
        if not self.original_filename.strip() or ".." in self.normalized_relative_path:
            raise ValueError("invalid filename or traversal in normalized_relative_path")
        _require_strict_int(self.declared_byte_size, "declared_byte_size", 1)
        if self.declared_byte_size > 262_144_000:
            raise ValueError("declared_byte_size exceeds 250 MiB limit")
        if not _HEX64_RE.match(self.sha256):
            raise ValueError("sha256 must be 64 lower-hex")
        if ".." in self.quarantine_blob_uri or not _QUARANTINE_URI_RE.match(self.quarantine_blob_uri):
            raise ValueError("quarantine_blob_uri must match blob://demand-rfq-quarantine/staging/{tenant_id}/...")


@dataclass(frozen=True, slots=True)
class PacketAdmissionReceipt:
    """Returned after Gate-0 admission + KEDA/direct wakeup job enqueue."""

    quote_case_uuid: UUID
    revision_label: str
    admitted_count: int
    quarantined_count: int
    dedup_alias_count: int
    artifact_dispositions: tuple[tuple[str, AirlockDisposition, PostOcrVerificationState], ...]
    enqueued_job_id: UUID | None
    committed_wal_lsn: str

    def __post_init__(self) -> None:
        if not _REV_LABEL_RE.match(self.revision_label):
            raise ValueError("invalid revision_label")
        _require_strict_int(self.admitted_count, "admitted_count", 0)
        _require_strict_int(self.quarantined_count, "quarantined_count", 0)
        _require_strict_int(self.dedup_alias_count, "dedup_alias_count", 0)
        WalLsn.parse(self.committed_wal_lsn)


@dataclass(frozen=True, slots=True)
class GlassboxReadResponse:
    """Read-only Glassbox response supporting Weak-ETag 304 short-circuiting."""

    not_modified_304: bool
    weak_etag: str
    committed_wal_lsn: str
    envelope: TurnGlassboxEnvelope | None

    def __post_init__(self) -> None:
        if not self.weak_etag.startswith('W/"') or not self.weak_etag.endswith('"'):
            raise ValueError('weak_etag must use W/"..." format')
        WalLsn.parse(self.committed_wal_lsn)
        if not self.not_modified_304 and self.envelope is None:
            raise ValueError("envelope is required when not_modified_304 is False")


@dataclass(frozen=True, slots=True)
class EngineerTurnActionCommand:
    """Inbound engineer assist resolution, steering directive, or buyer-RFI promotion action."""

    action_id: UUID
    directive_kind: SteeringCommandKind | None = None
    target_assist_prompt_id: UUID | None = None
    selected_choice_value: str | None = None
    promote_to_buyer_rfi: bool = False
    excluded_attribution_id: str | None = None
    engineer_note: str = ""

    def __post_init__(self) -> None:
        if len(self.engineer_note) > 2048:
            raise ValueError("engineer_note exceeds 2048 chars")


@dataclass(frozen=True, slots=True)
class RevisionForkReceipt:
    """Returned after IN_FLIGHT_PRE_S8 preemption or POST_S8_FORK R(n) creation."""

    quote_case_uuid: UUID
    source_revision_label: str
    target_revision_label: str
    trigger_regime: str
    new_preemption_epoch: int
    carried_forward_group_ids: tuple[str, ...]
    invalidated_group_ids: tuple[str, ...]
    committed_wal_lsn: str
    created_at_utc: datetime

    def __post_init__(self) -> None:
        if not _REV_LABEL_RE.match(self.source_revision_label) or not _REV_LABEL_RE.match(self.target_revision_label):
            raise ValueError("invalid revision label")
        if self.trigger_regime not in ("IN_FLIGHT_PRE_S8", "POST_S8_FORK"):
            raise ValueError(f"invalid fork trigger_regime: {self.trigger_regime!r}")
        _require_strict_int(self.new_preemption_epoch, "new_preemption_epoch", 1)
        WalLsn.parse(self.committed_wal_lsn)
        if self.created_at_utc.tzinfo is None or self.created_at_utc.utcoffset() is None:
            raise ValueError("created_at_utc must be timezone-aware")


@dataclass(frozen=True, slots=True)
class CreateQuoteCaseCommand:
    """Inbound case-creation payload; Driving Port resolves active sealed epoch_pin internally."""

    external_case_ref: str
    enquiry_title: str
    customer_name_display: str
    pace_mode: CopilotPaceMode = CopilotPaceMode.GUIDED_COPILOT
    market_channel_lens_code: str | None = None
    buyer_account_id: UUID | None = None
    consultant_profile_id: UUID | None = None
    valid_until_date: date | None = None
    source_sandbox_draft_id: UUID | None = None


@dataclass(frozen=True, slots=True)
class QuoteCaseListPage:
    """Read-only paginated case head listing fenced under tenant_scoped_read_tx."""

    items: tuple[QuoteCaseHeadView, ...]
    total_count: int
    weak_etag: str
    not_modified_304: bool = False


@dataclass(frozen=True, slots=True)
class WormExportStreamCoord:
    """Post-RO immutable WORM export stream coordinate and mandatory 039/060 read-audit code."""

    artifact_kind: str
    read_audit_action_code: str
    container_name: str
    blob_key: str
    content_type: str
    filename: str
    sha256: str
    etag: str
    not_modified_304: bool = False


@dataclass(frozen=True, slots=True)
class RecallRadarHitRecord:
    """Single 120-day unconverted open-quote recall hit derived via NOT EXISTS on PO table."""

    quote_case_uuid: UUID
    external_case_ref: str
    revision_label: str
    pinned_epoch_sha256: str
    revoked_at_utc: datetime
    affected_spec_group_ids: tuple[str, ...]
    days_since_issuance: int


@dataclass(frozen=True, slots=True)
class RecallRadarSnapshot:
    """Read-only 120-day Recall Radar projection."""

    window_days: int
    items: tuple[RecallRadarHitRecord, ...]
    weak_etag: str
    not_modified_304: bool = False


@dataclass(frozen=True, slots=True)
class RasterOverflowApprovalReceipt:
    """Driving-port wrapper pairing D-05 RasterOverflowApprovalGrant with artifact and job IDs."""

    grant: RasterOverflowApprovalGrant
    artifact_id: UUID
    enqueued_job_id: UUID | None = None


@dataclass(frozen=True, slots=True)
class EnrichedGlassboxReadView:
    """Complete Route #10 read projection wiring ArtifactAirlockAndFingerprintProjection."""

    not_modified_304: bool
    weak_etag: str
    strong_etag: str
    committed_wal_lsn: str
    preemption_epoch: int
    lifecycle_stage: LifecycleStage
    pace_mode: CopilotPaceMode
    envelope: TurnGlassboxEnvelope | None
    artifact_airlock_and_fingerprints: tuple[ArtifactAirlockAndFingerprintProjection, ...] = ()

    def __post_init__(self) -> None:
        WalLsn.parse(self.committed_wal_lsn)


@runtime_checkable
class DemandProgressAndReplayDrivingPort(Protocol):
    """Async driving methods for monotonic progress polling, PO reconciliation, and offline replay."""

    async def read_job_progress_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        quote_case_uuid: UUID,
        revision_label: str,
        since_seq: int,
        if_none_match_etag: str | None = None,
    ) -> tuple[int, str | None, bool, tuple[str, ...]]: ...

    async def reconcile_won_po_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        quote_case_uuid: UUID,
        revision_label: str,
        expected_v_live: CompositeVersionVector,
        po_reference_no: str,
        po_artifact_ids: tuple[UUID, ...],
    ) -> PoReconciliationHyperedgeResult: ...

    async def verify_offline_replay_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        quote_case_uuid: UUID,
        revision_label: str,
    ) -> OfflineReplayVerificationReport: ...


@runtime_checkable
class QuotationCopilotDrivingPort(Protocol):
    """Canonical inbound async driving port for Co-Pilot workbench turns and complete 20-route closure (D-00 § 11.3, D-06 § 3.2)."""

    async def create_or_import_case_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        command: CreateQuoteCaseCommand,
    ) -> QuoteCaseHeadView: ...

    async def list_quote_cases_ro_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        limit: int = 50,
        offset: int = 0,
        min_wal_lsn: str | None = None,
        if_none_match_etag: str | None = None,
    ) -> QuoteCaseListPage: ...

    async def check_artifact_hashes_ro_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        quote_case_uuid: UUID,
        revision_label: str,
        candidates: tuple[DemandArtifactPreflightCandidate, ...],
    ) -> tuple[DemandArtifactPreflightDecision, ...]: ...

    async def stage_quarantine_artifact_stream_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        quote_case_uuid: UUID,
        revision_label: str,
        expected_sha256: str,
        normalized_relative_path: str,
        original_filename: str,
        declared_mime_type: str,
        raw_bytes: bytes,
    ) -> UploadedArtifactDescriptor: ...

    async def admit_buyer_packet_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        quote_case_uuid: UUID,
        revision_label: str,
        uploaded_artifacts: tuple[UploadedArtifactDescriptor, ...],
        upload_session_id: UUID | None = None,
        is_buyer_rfi_trickle_reply: bool = False,
    ) -> PacketAdmissionReceipt: ...

    async def mint_quarantine_sas_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        quote_case_uuid: UUID,
        revision_label: str,
        client_sha256: str,
        original_filename: str,
        normalized_relative_path: str,
        declared_mime_type: str,
        declared_byte_size: int,
    ) -> QuarantineSasMintReceipt: ...

    async def read_artifact_pages_manifest_ro_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        quote_case_uuid: UUID,
        revision_label: str,
        artifact_id: UUID,
        sub_span_ref: str | None = None,
        focus_page: int | None = None,
        progressive: bool = True,
        include_all_page_anchors: bool = False,
        if_none_match_etag: str | None = None,
    ) -> ArtifactOpticalManifestRecord: ...

    async def read_artifact_page_anchors_ro_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        quote_case_uuid: UUID,
        revision_label: str,
        artifact_id: UUID,
        page_no: int,
        hydrate_sidecar: bool = True,
        sub_span_ref: str | None = None,
        if_none_match_etag: str | None = None,
    ) -> SinglePageOpticalAnchorsRecord: ...

    async def resolve_authorized_page_png_blob_ro_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        unit_sha256: str,
        if_none_match_etag: str | None = None,
    ) -> AuthorizedPagePngBlobCoord: ...

    async def read_turn_glassbox_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        quote_case_uuid: UUID,
        revision_label: str,
        if_none_match_etag: str | None = None,
        min_wal_lsn: str | None = None,
    ) -> EnrichedGlassboxReadView: ...

    async def submit_engineer_turn_action_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        quote_case_uuid: UUID,
        revision_label: str,
        expected_v_live: CompositeVersionVector,
        expected_turn_seq: int,
        action_command: EngineerTurnActionCommand | OverrideReSolveCommand,
        idempotency_key: str | None = None,
        expected_preemption_epoch: int | None = None,
        target_spec_group_ids: tuple[str, ...] = (),
        amber_selection_mark_id: str | None = None,
        amber_selection_state: Literal["SELECTED", "UNSELECTED"] | None = None,
    ) -> CommittedTurnReceipt: ...

    async def fork_quote_revision_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        quote_case_uuid: UUID,
        source_revision_label: str,
        expected_v_live: CompositeVersionVector,
        addendum_artifacts: tuple[UploadedArtifactDescriptor, ...],
        fork_rationale: str = "",
    ) -> RevisionForkReceipt: ...

    async def issue_frozen_quote_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        quote_case_uuid: UUID,
        revision_label: str,
        expected_v_live: CompositeVersionVector,
        expected_turn_seq: int,
        client_view_lsn: str,
        approval_pins: tuple[AuthorityApprovalPinCommand, ...],
        idempotency_key: str | None = None,
        expected_preemption_epoch: int | None = None,
        countersigner_attestation: StepUpPrincipalAttestation | None = None,
    ) -> FrozenQuoteIssuanceReceipt: ...

    async def resolve_worm_export_stream_ro_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        quote_case_uuid: UUID,
        revision_label: str,
        artifact_kind: str,
        if_none_match_etag: str | None = None,
    ) -> WormExportStreamCoord: ...

    async def read_recall_radar_ro_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        window_days: int = 120,
        if_none_match_etag: str | None = None,
    ) -> RecallRadarSnapshot: ...

    async def override_artifact_misfile_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        quote_case_uuid: UUID,
        revision_label: str,
        artifact_id: UUID,
        target_disposition: AirlockDisposition,
        justification_note: str,
    ) -> ArtifactMisfileOverrideReceipt: ...

    async def approve_ocr_raster_overflow_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        quote_case_uuid: UUID,
        artifact_id: UUID,
        approved_page_indices: tuple[int, ...],
        estimated_micro_inr: int,
    ) -> RasterOverflowApprovalReceipt: ...

    async def assign_case_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        quote_case_uuid: UUID,
        assignee_entra_oid: UUID | None = None,
        expected_assignment_version: int = 0,
        reason_note: str = "",
    ) -> CaseAssignmentReceipt: ...

    async def escalate_case_priority_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        quote_case_uuid: UUID,
        priority_tier: str,
        expected_assignment_version: int = 0,
        justification_note: str = "",
    ) -> CasePriorityReceipt: ...

    async def create_call_note_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        quote_case_uuid: UUID,
        note_text: str,
        caller_channel: str = "PHONE",
    ) -> CallNoteRecord: ...

    async def list_call_notes_ro_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        quote_case_uuid: UUID,
    ) -> tuple[CallNoteRecord, ...]: ...

    async def daemon_preflight_packet_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        packet_idempotency_key: str,
        files: tuple[DaemonIngestCandidateFile, ...],
        external_case_ref: str | None = None,
        enquiry_title: str = "",
        customer_name_display: str = "",
        first_mail_received_at_utc: datetime | None = None,
    ) -> DaemonIngestPreflightReceipt: ...

    async def daemon_mint_sas_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        quote_case_uuid: UUID,
        revision_label: str,
        original_filename: str,
        normalized_relative_path: str,
        declared_mime_type: str,
        declared_byte_size: int,
        client_sha256: str,
    ) -> QuarantineSasMintReceipt: ...

    async def daemon_stream_upload_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        quote_case_uuid: UUID,
        revision_label: str,
        original_filename: str,
        normalized_relative_path: str,
        declared_mime_type: str,
        expected_sha256: str,
        raw_bytes: bytes,
    ) -> DaemonStreamIngestReceipt: ...

    async def daemon_commit_packet_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        quote_case_uuid: UUID,
        revision_label: str,
        upload_session_id: UUID,
        expected_sha256: str,
        packet_idempotency_key: str,
    ) -> DaemonSasCommitReceipt: ...

    async def list_staged_addenda_ro_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        quote_case_uuid: UUID,
    ) -> tuple[IncomingAddendumItemRecord, ...]: ...

    async def resolve_staged_addendum_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        quote_case_uuid: UUID,
        addendum_id: UUID,
        resolution_action: Literal["APPLY_PRE_S8", "FORK_POST_S8", "DISMISS"],
        rationale_note: str = "",
    ) -> ResolveAddendumReceipt: ...

    async def rescue_intake_artifact_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        quote_case_uuid: UUID,
        revision_label: str,
        artifact_id: UUID,
        rescue_action: Literal["RETRY_OCR", "REPLACE_CLEAN_COPY", "MARK_NON_BLOCKING_COVER"],
        rationale_note: str = "",
    ) -> ArtifactRescueReceipt: ...

    async def select_artifact_toc_pages_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        quote_case_uuid: UUID,
        revision_label: str,
        artifact_id: UUID,
        selected_pages: tuple[int, ...],
    ) -> TocPageRangeReceipt: ...

    async def set_engineer_availability_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        is_available: bool,
        ooo_note: str = "",
    ) -> EngineerAvailabilityReceipt: ...

    async def escalate_case_to_senior_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        quote_case_uuid: UUID,
        reason_text: str,
        target_senior_oid: UUID | None = None,
        active_artifact_id: UUID | None = None,
        active_page_number: int | None = None,
    ) -> EscalateCaseReceipt: ...

    async def bulk_triage_cases_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        case_uuids: tuple[UUID, ...],
        action: Literal["CLAIM", "REASSIGN", "PARK_P3"],
        target_assignee_oid: UUID | None = None,
        reason_note: str = "",
    ) -> BulkTriageReceipt: ...

    async def list_case_revisions_ro_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        quote_case_uuid: UUID,
    ) -> CaseRevisionsSnapshot: ...

    async def preview_quote_revision_fork_ro_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        quote_case_uuid: UUID,
        source_revision_label: str,
        fork_rationale: str = "",
        keep_parent_epoch: bool = False,
        staged_addendum_ids: tuple[UUID, ...] = (),
    ) -> ForkPreviewSnapshot: ...

    async def list_authority_pins_ro_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        quote_case_uuid: UUID,
        revision_label: str,
    ) -> AuthorityPinsSnapshot: ...

    async def propose_authority_pin_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        quote_case_uuid: UUID,
        revision_label: str,
        pin_kind: str,
        premise_constraint_hash: str,
        rationale_text: str,
        target_spec_group_id: str | None = None,
    ) -> AuthorityPinRecord: ...

    async def countersign_authority_pin_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        quote_case_uuid: UUID,
        revision_label: str,
        pin_id: UUID,
        expected_premise_constraint_hash: str,
        countersign_note: str = "",
    ) -> AuthorityPinRecord: ...

    async def reject_authority_pin_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        quote_case_uuid: UUID,
        revision_label: str,
        pin_id: UUID,
        reject_reason: str,
    ) -> AuthorityPinRecord: ...

    async def upload_and_redact_po_document_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        quote_case_uuid: UUID,
        revision_label: str,
        po_reference_no: str,
        original_filename: str,
        declared_mime_type: str,
        raw_bytes: bytes,
    ) -> PoUploadAndRedactReceipt: ...

    async def download_offer_exports_pack_ro_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        quote_case_uuid: UUID,
        revision_label: str,
    ) -> OfferExportsPackPayload: ...

    async def request_case_budget_extension_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        quote_case_uuid: UUID,
        justification_note: str,
        requested_tier: Literal["STANDARD_TOPUP", "COMPLEX_EPC_TOPUP"] = "STANDARD_TOPUP",
        revision_label: str = "R0",
    ) -> CaseBudgetExtensionReceipt: ...


DaemonSasMintReceipt = QuarantineSasMintReceipt

__all__: tuple[str, ...] = (
    "ArtifactAirlockAndFingerprintProjection",
    "ArtifactMisfileOverrideReceipt",
    "ArtifactOpticalManifestRecord",
    "ArtifactRescueReceipt",
    "AuthorityApprovalPinCommand",
    "AuthorityPinRecord",
    "AuthorityPinsSnapshot",
    "AuthorizedPagePngBlobCoord",
    "BulkTriageReceipt",
    "CallNoteRecord",
    "CaseAssignmentReceipt",
    "CaseBudgetExtensionReceipt",
    "CasePriorityReceipt",
    "CaseRevisionsSnapshot",
    "CreateQuoteCaseCommand",
    "DaemonIngestCandidateFile",
    "DaemonIngestPreflightReceipt",
    "DaemonSasCommitReceipt",
    "DaemonSasMintReceipt",
    "DaemonStreamIngestReceipt",
    "DemandProgressAndReplayDrivingPort",
    "EngineerAvailabilityReceipt",
    "EngineerTurnActionCommand",
    "EnrichedGlassboxReadView",
    "EscalateCaseReceipt",
    "ForkPreviewSnapshot",
    "GlassboxReadResponse",
    "IncomingAddendumItemRecord",
    "NormalizedBBoxBpsRecord",
    "OfferExportsPackPayload",
    "OverrideReSolveCommand",
    "PacketAdmissionReceipt",
    "PageAnchorsEntryRecord",
    "PageExtractionCacheSummaryRecord",
    "PdfAnchorKindLiteral",
    "PdfSpatialAnchorRecord",
    "PoUploadAndRedactReceipt",
    "QuarantineSasMintReceipt",
    "QuotationCopilotDrivingPort",
    "QuoteCaseHeadView",
    "QuoteCaseListPage",
    "RasterOverflowApprovalReceipt",
    "RecallRadarHitRecord",
    "RecallRadarSnapshot",
    "ResolveAddendumReceipt",
    "RevisionForkReceipt",
    "RevisionSummaryItemRecord",
    "SinglePageOpticalAnchorsRecord",
    "SpotlightTargetRecord",
    "SubWordAmberHaloSpanRecord",
    "TableSpannedCellSidecarRecord",
    "TocPageRangeReceipt",
    "TokenCalloutRefRecord",
    "UploadedArtifactDescriptor",
    "WormExportStreamCoord",
)

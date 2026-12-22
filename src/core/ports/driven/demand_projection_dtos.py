"""Driven-layer immutable projection DTOs shared by Demand PG16 adapters and Driving Ports (`INV-EP-07`).

Pure Python 3.12 frozen dataclasses (`0` external SDKs, `0` floats, `0` `Any`, `0` mutable fields).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import re
from typing import Literal
from uuid import UUID

from src.core.contexts.intake_triage.aggregates import (
    AirlockDisposition,
    MaskedColumnFingerprint,
    PostOcrVerificationState,
)
from src.core.shared_kernel.compliance_precedence_contracts import AuthorityTier
from src.core.shared_kernel.demand.demand_copilot_enums import (
    CopilotPaceMode,
    TurnExecutionStatus,
)
from src.core.shared_kernel.demand.demand_uat_gate_contracts import SafetyExceptionClass
from src.core.shared_kernel.identity_and_governance import OverridePrecedenceRank
from src.core.shared_kernel.primitives import CompositeVersionVector, WalLsn
from src.core.shared_kernel.sourcing_and_valuation_models import CommercialScopeMode
from src.core.systems.quotation_lifecycle_engine import LifecycleStage

_HEX64_DTO_RE = re.compile(r"\A[0-9a-f]{64}\Z", re.ASCII)

PdfAnchorKindLiteral = Literal[
    "PDF_ORDERING_BOX",
    "PDF_SPEC_TABLE",
    "PDF_FIGURE_CALLOUT",
    "PDF_PROSE_BLOCK",
]

CalibrationCohortProvenanceLiteral = Literal[
    "DEV_55_EXOGENOUS_GOLD",
    "SETTLED_S10_HUMAN_VERIFIED",
    "COMBINED_EXOGENOUS_VERIFIED",
]


@dataclass(frozen=True, slots=True)
class QuoteCaseHeadView:
    """Complete 15-field read/create projection matching QuoteCaseHeadDto 1-to-1."""

    tenant_id: UUID
    quote_case_uuid: UUID
    external_case_ref: str
    enquiry_title: str
    customer_name_display: str
    revision_label: str
    lifecycle_stage: LifecycleStage
    turn_exec_status: TurnExecutionStatus
    pace_mode: CopilotPaceMode
    commercial_scope_mode: CommercialScopeMode
    v_live: CompositeVersionVector
    turn_seq: int
    preemption_epoch: int
    committed_wal_lsn: str
    created_at_utc: datetime

    def __post_init__(self) -> None:
        WalLsn.parse(self.committed_wal_lsn)


@dataclass(frozen=True, slots=True)
class QuarantineSasMintReceipt:
    """Short-lived 15-minute sp=cw User Delegation SAS coordinate for > 25..250 MiB uploads."""

    upload_session_id: UUID
    staging_blob_name: str
    upload_sas_url: str
    expires_at_utc: datetime
    max_block_bytes: int


@dataclass(frozen=True, slots=True)
class AuthorizedPagePngBlobCoord:
    """Post-allowlist RO Blob coordinate returned prior to closing tenant_scoped_read_tx."""

    unit_sha256: str
    container_name: str
    blob_key: str
    etag: str
    byte_length: int
    not_modified_304: bool = False


@dataclass(frozen=True, slots=True)
class ArtifactMisfileOverrideReceipt:
    """Audit receipt returned after lawful cross-case misfile override."""

    quote_case_uuid: UUID
    revision_label: str
    artifact_id: UUID
    previous_disposition: AirlockDisposition
    new_disposition: AirlockDisposition
    committed_wal_lsn: str

    def __post_init__(self) -> None:
        WalLsn.parse(self.committed_wal_lsn)


@dataclass(frozen=True, slots=True)
class NormalizedBBoxBpsRecord:
    """Immutable 0..10000 basis-point bounding box record (zero opaque JSON tunnels)."""

    x0_bps: int
    y0_bps: int
    x1_bps: int
    y1_bps: int
    poly8_bps: tuple[int, int, int, int, int, int, int, int] | None = None


@dataclass(frozen=True, slots=True)
class SubWordAmberHaloSpanRecord:
    """Sub-word amber halo token span for optical uncertainty highlighting."""

    token_text: str
    native_witness_token: str | None
    reason_code: str
    bbox_bps: NormalizedBBoxBpsRecord
    word_conf_bps: int


@dataclass(frozen=True, slots=True)
class TokenCalloutRefRecord:
    """Footnote or inline callout marker anchor attached to a token span."""

    host_span: str
    clean_token: str
    marker: str
    position: Literal["INLINE", "TRAILING", "LEADING"]
    bbox_bps: NormalizedBBoxBpsRecord | None = None


@dataclass(frozen=True, slots=True)
class TableSpannedCellSidecarRecord:
    """Table cell sidecar geometry with merged row/column span metadata."""

    row_idx: int
    col_idx: int
    row_span: int
    col_span: int
    content: str
    clean_content: str | None
    is_header: bool
    spanned_from: tuple[int, int] | None
    bbox_bps: NormalizedBBoxBpsRecord


@dataclass(frozen=True, slots=True)
class PdfSpatialAnchorRecord:
    """Immutable buyer-artifact spatial anchor projected onto the driving port."""

    anchor_id: str
    block_lexorank: str
    anchor_kind: PdfAnchorKindLiteral
    bbox_bps: NormalizedBBoxBpsRecord
    optical_conf_bps: int
    content_angle_cdeg: int
    span_angle_cdeg: int
    markdown_preview: str
    glyph_premise_sha256: str
    row_count: int
    col_count: int
    has_merged_spans: bool
    primary_archetype: str | None = None
    table_facets: tuple[str, ...] = ()
    table_label: str | None = None
    continuation_candidate: bool = False
    is_engineering_footnote: bool = False
    is_shared_legend: bool = False
    is_visual_figure: bool = False
    heading_level: int | None = None
    footnote_markers: tuple[str, ...] = ()
    unresolved_callout_markers: tuple[str, ...] = ()
    cross_ref_hints: tuple[str, ...] = ()
    watermark_flags: tuple[str, ...] = ()
    dual_witness_conflicts: tuple[str, ...] = ()
    amber_halo_spans: tuple[SubWordAmberHaloSpanRecord, ...] = ()
    callout_refs: tuple[TokenCalloutRefRecord, ...] = ()
    html_table_preview: str | None = None
    cells: tuple[TableSpannedCellSidecarRecord, ...] = ()


@dataclass(frozen=True, slots=True)
class PageExtractionCacheSummaryRecord:
    """Per-page optical extraction summary projected onto the driving port."""

    unit_index: int
    unit_sha256: str
    engine_fingerprint: str
    normalizer_version: int
    normalizer_algo_rev: int
    extractor_version: str
    png_blob_uri: str
    raw_engine_blob_uri: str
    anchors_blob_uri: str
    width_px: int
    height_px: int
    effective_dpi: int
    content_angle_cdeg: int
    text_layer_corrupt: bool
    gibberish_ratio_bps: int
    triggered_signals: tuple[str, ...]
    optical_conf_bps: int
    anchor_count: int
    word_coverage_bps: int
    cache_disposition: str
    status_watermarks: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class SpotlightTargetRecord:
    """Deep-link spotlight coordinate inside an artifact optical viewport."""

    unit_index: int
    anchor_id: str
    sub_span_ref: str
    bbox_bps: NormalizedBBoxBpsRecord


@dataclass(frozen=True, slots=True)
class PageAnchorsEntryRecord:
    """Immutable page-to-anchors tuple entry avoiding mutable dict on frozen port records."""

    page_no: int
    anchors: tuple[PdfSpatialAnchorRecord, ...]


@dataclass(frozen=True, slots=True)
class ArtifactOpticalManifestRecord:
    """Typed immutable buyer-artifact optical manifest projected after RO allowlist check."""

    tenant_id: UUID
    artifact_id: UUID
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
    pages: tuple[PageExtractionCacheSummaryRecord, ...]
    anchors_by_page: tuple[PageAnchorsEntryRecord, ...]
    hydrated_sidecar_pages: tuple[int, ...]
    spotlight_target: SpotlightTargetRecord | None
    weak_etag: str
    not_modified_304: bool = False


@dataclass(frozen=True, slots=True)
class SinglePageOpticalAnchorsRecord:
    """Typed immutable single-page anchor payload projected after RO allowlist check."""

    tenant_id: UUID
    artifact_id: UUID
    extraction_gen: int
    unit_index: int
    page: PageExtractionCacheSummaryRecord
    anchors: tuple[PdfSpatialAnchorRecord, ...]
    hydrated_sidecar: bool
    spotlight_target: SpotlightTargetRecord | None
    weak_etag: str
    not_modified_304: bool = False


@dataclass(frozen=True, slots=True)
class ArtifactAirlockAndFingerprintProjection:
    """Folded artifact airlock status and chiral column fingerprint projection for glassbox read."""

    artifact_id: UUID
    original_filename: str
    normalized_relative_path: str
    sha256: str
    authority_tier: AuthorityTier | None
    airlock_disposition: AirlockDisposition
    post_ocr_verification_state: PostOcrVerificationState
    page_count: int
    chiral_fingerprints: tuple[MaskedColumnFingerprint, ...] = ()


@dataclass(frozen=True, slots=True)
class CaseAssignmentReceipt:
    """CAS case assignment receipt (`067.sql` `demand_quote_cases` + `demand_case_triage_audit_events`)."""

    quote_case_uuid: UUID
    assignee_entra_oid: UUID | None
    assignment_version: int
    updated_by_oid: UUID
    updated_at_utc: datetime


@dataclass(frozen=True, slots=True)
class CasePriorityReceipt:
    """CAS priority escalation receipt (`067.sql` `demand_quote_cases` + `039` `demand_rfq_jobs`)."""

    quote_case_uuid: UUID
    priority_tier: str
    job_priority_band: int
    assignment_version: int
    priority_expires_at_utc: datetime | None
    updated_at_utc: datetime


@dataclass(frozen=True, slots=True)
class CallNoteRecord:
    """Append-only call note projection (`067.sql` `demand_case_call_notes`)."""

    note_id: UUID
    quote_case_uuid: UUID
    author_entra_oid: UUID
    author_display_name: str
    caller_channel: str
    note_text: str
    created_at_utc: datetime


@dataclass(frozen=True, slots=True)
class DaemonIngestCandidateFile:
    """Unattended Demand Sync Daemon preflight file descriptor."""

    original_filename: str
    normalized_relative_path: str
    declared_mime_type: str
    declared_byte_size: int
    client_sha256: str


@dataclass(frozen=True, slots=True)
class DaemonIngestPreflightReceipt:
    """Idempotent daemon packet preflight receipt."""

    packet_idempotency_key: str
    quote_case_uuid: UUID
    external_case_ref: str
    revision_label: str
    skipped_sha256s: tuple[str, ...] = ()
    required_upload_sha256s: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class DaemonStreamIngestReceipt:
    """<= 25 MiB direct daemon upload receipt."""

    quote_case_uuid: UUID
    revision_label: str
    upload_session_id: UUID
    verified_sha256: str
    verified_byte_size: int
    accepted_at_utc: datetime


@dataclass(frozen=True, slots=True)
class DaemonSasCommitReceipt:
    """Daemon packet commit & job-enqueue receipt (`parked_pre_e0=True` when pre-E0)."""

    quote_case_uuid: UUID
    revision_label: str
    upload_session_id: UUID
    verified_sha256: str
    parked_pre_e0: bool
    enqueued_job_id: UUID | None
    committed_at_utc: datetime


@dataclass(frozen=True, slots=True)
class IncomingAddendumItemRecord:
    """Staged addendum item (`067.sql` `demand_incoming_addendum_staging`)."""

    addendum_id: UUID
    quote_case_uuid: UUID
    source_filename: str
    sha256: str
    status: Literal["STAGED_PENDING", "APPLIED_PRE_S8", "FORKED_POST_S8", "DISMISSED"]
    received_at_utc: datetime
    quarantine_blob_uri: str | None = None


@dataclass(frozen=True, slots=True)
class ResolveAddendumReceipt:
    """Addendum adjudication receipt."""

    addendum_id: UUID
    quote_case_uuid: UUID
    resolution_action: str
    target_revision_label: str
    resolved_at_utc: datetime


@dataclass(frozen=True, slots=True)
class ArtifactRescueReceipt:
    """Intake artifact rescue receipt."""

    quote_case_uuid: UUID
    revision_label: str
    artifact_id: UUID
    rescue_action: str
    new_disposition: AirlockDisposition
    updated_at_utc: datetime


@dataclass(frozen=True, slots=True)
class TocPageRangeReceipt:
    """TOC page-range extraction selection receipt."""

    quote_case_uuid: UUID
    revision_label: str
    artifact_id: UUID
    selected_pages: tuple[int, ...]
    estimated_micro_inr: int = 0


@dataclass(frozen=True, slots=True)
class EngineerAvailabilityReceipt:
    """Engineer roster availability receipt (`067.sql` `tenant_engineer_routing_roster`)."""

    engineer_entra_oid: UUID
    is_available: bool
    ooo_note: str
    updated_at_utc: datetime


@dataclass(frozen=True, slots=True)
class EscalateCaseReceipt:
    """Senior review escalation receipt (`067.sql` `demand_quote_cases`)."""

    quote_case_uuid: UUID
    escalated_by_oid: UUID
    target_senior_oid: UUID | None
    senior_review_required: bool
    escalated_at_utc: datetime


@dataclass(frozen=True, slots=True)
class BulkTriageReceipt:
    """Bulk queue claim/reassign/park receipt (`067.sql` `demand_quote_cases`)."""

    action: str
    updated_case_uuids: tuple[UUID, ...]
    skipped_case_uuids: tuple[UUID, ...]
    processed_at_utc: datetime


@dataclass(frozen=True, slots=True)
class RevisionSummaryItemRecord:
    """Per-revision lineage summary row."""

    revision_label: str
    parent_revision_label: str | None
    lifecycle_stage: LifecycleStage
    preemption_epoch: int
    turn_seq: int
    is_frozen: bool
    created_at_utc: datetime


@dataclass(frozen=True, slots=True)
class CaseRevisionsSnapshot:
    """Complete revision lineage for a quote case."""

    quote_case_uuid: UUID
    latest_revision_label: str
    revisions: tuple[RevisionSummaryItemRecord, ...]


@dataclass(frozen=True, slots=True)
class ForkPreviewSnapshot:
    """Dry-run `R0 -> R1` fork preview (`SupplyEpochSafetyDeltaPort` + recall fence)."""

    quote_case_uuid: UUID
    source_revision_label: str
    projected_target_revision_label: str
    trigger_regime: str
    safety_rebase_required: bool
    keep_parent_epoch_allowed: bool
    recalled_families: tuple[str, ...] = ()
    revoked_cert_families: tuple[str, ...] = ()
    discontinued_families: tuple[str, ...] = ()
    carried_forward_group_ids: tuple[str, ...] = ()
    invalidated_group_ids: tuple[str, ...] = ()
    senior_review_pin_stripped: bool = True
    all_safety_pins_stripped: bool = False


@dataclass(frozen=True, slots=True)
class AuthorityPinRecord:
    """Native PG16 2-Touch authority pin (`067.sql` `demand_authority_pins`)."""

    pin_id: UUID
    quote_case_uuid: UUID
    revision_label: str
    pin_kind: str
    pin_status: Literal[
        "PENDING_PEER_COUNTERSIGN",
        "RATIFIED_ACTIVE",
        "REJECTED",
        "INVALIDATED_DRIFT",
    ]
    target_spec_group_id: str | None
    premise_constraint_hash: str
    rationale_text: str
    proposer_oid: UUID
    proposer_display_name: str
    countersigner_oid: UUID | None
    countersigner_display_name: str | None
    created_at_utc: datetime
    resolved_at_utc: datetime | None = None
    worm_event_id: UUID | None = None
    countersigner_auth_age_seconds: int | None = None
    countersigner_token_uti_sha256: str | None = None


@dataclass(frozen=True, slots=True)
class AuthorityPinsSnapshot:
    """Authority pins + server-computed `64`-hex premise hash (`BUG-29` Ruling #6)."""

    quote_case_uuid: UUID
    revision_label: str
    pins: tuple[AuthorityPinRecord, ...]
    current_premise_constraint_hash: str
    group_premise_hashes: tuple[tuple[str, str], ...] = ()


@dataclass(frozen=True, slots=True)
class PoUploadAndRedactReceipt:
    """Chiral PO upload, commercial redaction & `038` `demand_po_reconciliations` WORM receipt."""

    quote_case_uuid: UUID
    revision_label: str
    artifact_id: UUID
    po_reference_no: str
    sanitized_sha256: str
    redacted_commercial_tokens_count: int
    airlock_disposition: AirlockDisposition
    uploaded_at_utc: datetime
    reconciliation_id: UUID | None = None


@dataclass(frozen=True, slots=True)
class OfferExportsPackPayload:
    """Deterministic in-memory `.zip` bundle over `038` `demand_rendered_proposals` WORM blobs."""

    quote_case_uuid: UUID
    revision_label: str
    zip_filename: str
    zip_bytes: bytes
    zip_sha256: str


@dataclass(frozen=True, slots=True)
class CaseBudgetExtensionReceipt:
    """Single-case Wall-4 FinOps extension request receipt (`067.sql`)."""

    request_id: UUID
    quote_case_uuid: UUID
    status: Literal["PENDING_FINOPS_APPROVAL"]
    requested_at_utc: datetime


@dataclass(frozen=True, slots=True)
class UnifiedSafetyCockpitItemRecord:
    """Cross-plane (`DEMAND` + `SUPPLY`) pending 2-Touch safety approval item."""

    item_id: UUID
    domain_plane: Literal["DEMAND", "SUPPLY"]
    item_kind: str
    title: str
    priority_sort_key: int
    blocks_urgent_quote: bool
    proposer_oid: UUID
    proposer_display_name: str
    is_awaiting_peer_for_self: bool
    target_ref: str
    premise_state_sha256: str
    created_at_utc: datetime


@dataclass(frozen=True, slots=True)
class UnifiedSafetyCockpitSnapshot:
    """Unified Safety Approver Cockpit read projection."""

    tenant_id: UUID
    actionable_items: tuple[UnifiedSafetyCockpitItemRecord, ...]
    awaiting_peer_items: tuple[UnifiedSafetyCockpitItemRecord, ...]
    supply_brake_engaged: bool
    safety_revocation_seq: int
    computed_at_utc: datetime


@dataclass(frozen=True, slots=True)
class DemandQueueTelemetrySnapshot:
    """Live `039` `demand_rfq_jobs` + `041` AIMD worker cap telemetry projection."""

    tenant_id: UUID
    queued_jobs_count: int
    running_jobs_count: int
    p0_share_bps: int
    p0_anomaly_alert: bool
    oldest_queued_age_seconds: int
    aimd_max_demand_workers: int
    computed_at_utc: datetime


@dataclass(frozen=True, slots=True)
class Dev55OverlayProposalRecord:
    """Native PG16 2-Touch `067.sql` `demand_dev55_overlay_proposals` record."""

    proposal_id: UUID
    tenant_id: UUID
    case_id: str
    item_tag_or_slot_key: str
    exception_class: SafetyExceptionClass
    historical_offer_defect_summary: str
    expected_safe_system_verdict: str
    buyer_clause_evidence_sha256: str
    buyer_clause_evidence_blob_uri: str | None
    supersedes_overlay_id: UUID | None
    status: Literal["PENDING_PEER_ADJUDICATION", "RATIFIED_ACTIVE", "REJECTED"]
    proposer_oid: UUID
    proposer_entra_tid: UUID
    proposer_display_name: str
    proposer_auth_mode: str
    proposer_effective_roles: tuple[str, ...]
    proposer_token_uti_sha256: str
    proposer_auth_age_seconds: int
    adjudicator_oid: UUID | None
    created_at_utc: datetime
    resolved_at_utc: datetime | None = None
    adjudication_note: str = ""


@dataclass(frozen=True, slots=True)
class AuthorityApprovalPinCommand:
    """Inbound Entra RS256 step-up approval pin command verified at S7 -> S8 issuance."""

    pin_id: UUID
    pin_kind: str
    precedence_rank: OverridePrecedenceRank
    target_spec_group_id: str | None
    premise_constraint_hash: str
    rationale_text: str
    auth_age_seconds: int
    token_uti_sha256: str
    revocation_checked_fail_closed: bool

    def __post_init__(self) -> None:
        if not self.pin_kind.strip():
            raise ValueError("pin_kind must be non-blank")
        if not _HEX64_DTO_RE.match(self.premise_constraint_hash) or not _HEX64_DTO_RE.match(
            self.token_uti_sha256
        ):
            raise ValueError("hashes must be 64 lower-hex")
        if not self.rationale_text.strip():
            raise ValueError("rationale_text must be non-blank")
        if (
            not isinstance(self.auth_age_seconds, int)
            or isinstance(self.auth_age_seconds, bool)
            or self.auth_age_seconds < 0
        ):
            raise ValueError("auth_age_seconds must be strict int >= 0")
        if self.auth_age_seconds > 900:
            raise ValueError("auth_age_seconds exceeds 900s Entra RS256 step-up ceiling")
        if not self.revocation_checked_fail_closed:
            raise ValueError("revocation_checked_fail_closed must be True (Q-DS-50)")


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
    "CalibrationCohortProvenanceLiteral",
    "CallNoteRecord",
    "CaseAssignmentReceipt",
    "CaseBudgetExtensionReceipt",
    "CasePriorityReceipt",
    "CaseRevisionsSnapshot",
    "DaemonIngestCandidateFile",
    "DaemonIngestPreflightReceipt",
    "DaemonSasCommitReceipt",
    "DaemonStreamIngestReceipt",
    "DemandQueueTelemetrySnapshot",
    "Dev55OverlayProposalRecord",
    "EngineerAvailabilityReceipt",
    "EscalateCaseReceipt",
    "ForkPreviewSnapshot",
    "IncomingAddendumItemRecord",
    "NormalizedBBoxBpsRecord",
    "OfferExportsPackPayload",
    "PageAnchorsEntryRecord",
    "PageExtractionCacheSummaryRecord",
    "PdfAnchorKindLiteral",
    "PdfSpatialAnchorRecord",
    "PoUploadAndRedactReceipt",
    "QuarantineSasMintReceipt",
    "QuoteCaseHeadView",
    "ResolveAddendumReceipt",
    "RevisionSummaryItemRecord",
    "SinglePageOpticalAnchorsRecord",
    "SpotlightTargetRecord",
    "SubWordAmberHaloSpanRecord",
    "TableSpannedCellSidecarRecord",
    "TocPageRangeReceipt",
    "TokenCalloutRefRecord",
    "UnifiedSafetyCockpitItemRecord",
    "UnifiedSafetyCockpitSnapshot",
)

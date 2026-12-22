"""Ring 3A Driven Extension Ports Promoted out of Demand Use Cases (`INV-EP-08`, `Slice B.5`).

Pure Python 3.12 Protocols and immutable DTOs (`0` external SDKs, `0` floats, `0` `Any`, `0` tenant nouns).
Re-exported by the originating `src/core/use_cases/quotation/*` modules for 100% caller compatibility.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
import hashlib
from typing import Literal, Protocol, runtime_checkable
from uuid import UUID

from src.core.contexts.intake_triage.aggregates import (
    AirlockDisposition,
    PostOcrVerificationState,
    PreOcrArtifactClassification,
)
from src.core.contexts.proposal_closure.bilateral_deviation_compiler import (
    EngineerOverrideDeviationInput,
)
from src.core.contexts.proposal_closure.rfi_pack_synthesizer import RfiCandidateGap
from src.core.ports.driven.demand_optical_ports import RasterOverflowApprovalGrant
from src.core.ports.driven.demand_projection_dtos import (
    ArtifactAirlockAndFingerprintProjection,
    ArtifactMisfileOverrideReceipt,
    ArtifactOpticalManifestRecord,
    ArtifactRescueReceipt,
    AuthorityPinRecord,
    AuthorityPinsSnapshot,
    AuthorizedPagePngBlobCoord,
    BulkTriageReceipt,
    CalibrationCohortProvenanceLiteral,
    CallNoteRecord,
    CaseAssignmentReceipt,
    CasePriorityReceipt,
    CaseRevisionsSnapshot,
    EngineerAvailabilityReceipt,
    EscalateCaseReceipt,
    IncomingAddendumItemRecord,
    PoUploadAndRedactReceipt,
    QuarantineSasMintReceipt,
    QuoteCaseHeadView,
    ResolveAddendumReceipt,
    SinglePageOpticalAnchorsRecord,
    TocPageRangeReceipt,
)
from src.core.ports.driven.quotation_driven_ports import DemandPreflightDisposition
from src.core.shared_kernel.demand_pava_calibration_contracts import (
    ExactBpsIsotonicCalibrationMap,
)
from src.core.shared_kernel.demand.demand_uat_airlock_contracts import DemandUatEvaluationRequest
from src.core.shared_kernel.epoch_dependency_pin import (
    FamilyLeafDependencyDigest,
    HybridEpochDependencyPin,
)
from src.core.shared_kernel.override_and_epoch_governance import (
    OverridePromotionScope,
    PoCommercialSeverabilityMode,
    QuoteOverrideReasonKind,
)
from src.core.shared_kernel.primitives import TenantId
from src.core.shared_kernel.proposal_release_contracts import (
    SoRKycProfile,
    TaxIdValidationRule,
    TaxRegimeDetermination,
    WarrantyClauseSelection,
)
from src.core.shared_kernel.schedule_quotient_models import VerbalSalesAssertionReceipt
from src.core.systems.bitemporal_epoch_switchgear import QuoteLineActiveEpochCheck
from src.core.systems.specification_compliance_engine import DeonticComplianceVerdict

DEFAULT_TEMPLATE_PACK_SHA256: str = hashlib.sha256(b"DEFAULT_TEMPLATE_PACK_V1").hexdigest()
DEFAULT_CALIBRATION_MAP_SHA256: str = hashlib.sha256(b"DEFAULT_PAVA_CALIBRATION_MAP_V1").hexdigest()


@dataclass(frozen=True, slots=True)
class ArtifactAirlockGuardMeta:
    """Read-only airlock metadata checked prior to serving optical manifests, anchors, or PNG blobs."""

    artifact_id: UUID
    quote_case_uuid: UUID
    revision_label: str
    disposition: AirlockDisposition
    post_ocr_state: PostOcrVerificationState
    redacted_projection_blob_uri: str | None = None


@dataclass(frozen=True, slots=True)
class ArtifactPreflightLookupHit:
    """Existing tenant-scoped artifact metadata returned during read-only hash preflight."""

    client_sha256: str
    disposition: DemandPreflightDisposition
    existing_artifact_id: UUID | None = None
    existing_job_id: UUID | None = None


@dataclass(frozen=True, slots=True)
class RecallRadarCandidateRow:
    """Read-only issued unconverted S8 quote row filtered by the 120-day Recall Radar window."""

    quote_case_uuid: UUID
    external_case_ref: str
    revision_label: str
    pinned_epoch_sha256: str
    issued_date: date
    valid_until_date: date | None
    revoked_at_utc: datetime
    affected_spec_group_ids: tuple[str, ...]
    already_converted_to_s10_po: bool = False


@dataclass(frozen=True, slots=True)
class ActiveEpochFenceContext:
    """Read-only active tenant epoch state used by `< 2 ms` commit-time fence verification."""

    active_tenant_activation_seq: int
    active_epoch_pin: HybridEpochDependencyPin | None = None
    recalled_families: frozenset[str] = frozenset()
    recalled_family_tokens: frozenset[tuple[str, str]] = frozenset()
    recalled_family_leaf_digests: frozenset[tuple[str, str]] = frozenset()
    discontinued_families: frozenset[str] = frozenset()
    supersession_remedy_pairs: tuple[tuple[str, str], ...] = ()
    quote_validity_expired: bool = False
    line_checks: tuple[QuoteLineActiveEpochCheck, ...] = ()
    line_leaf_digests: tuple[tuple[int, FamilyLeafDependencyDigest], ...] = ()


@dataclass(frozen=True, slots=True)
class QuoteIssuanceReleaseContext:
    """Read-only domain context assembled prior to S7 -> S8 pre-commit release gate verification."""

    active_tenant_activation_seq: int
    line_checks: tuple[QuoteLineActiveEpochCheck, ...] = ()
    line_leaf_digests: tuple[tuple[int, FamilyLeafDependencyDigest], ...] = ()
    recalled_families: frozenset[str] = frozenset()
    recalled_family_tokens: frozenset[tuple[str, str]] = frozenset()
    recalled_family_leaf_digests: frozenset[tuple[str, str]] = frozenset()
    discontinued_families: frozenset[str] = frozenset()
    supersession_remedy_pairs: tuple[tuple[str, str], ...] = ()
    quote_validity_expired: bool = False
    override_inputs: tuple[EngineerOverrideDeviationInput, ...] = ()
    compliance_verdicts: tuple[DeonticComplianceVerdict, ...] = ()
    verbal_assertions: tuple[VerbalSalesAssertionReceipt, ...] = ()
    require_explicit_deviation_table_copy: bool = False
    buyer_schedule_mirrored_deviation_ids: frozenset[str] = frozenset()
    line_scope_dispositions: frozenset[str] = frozenset({"IN_HOUSE_CATALOG"})
    warranty_selections: tuple[WarrantyClauseSelection, ...] = ()
    tax_regime: TaxRegimeDetermination | None = None
    suppress_local_agent_footer: bool = False
    local_agent_footer_scheduled: bool = False
    kyc_profile: SoRKycProfile | None = None
    tax_validation_rules: tuple[TaxIdValidationRule, ...] = ()
    expected_tag_quantities: tuple[tuple[str, Decimal], ...] = ()
    compiled_tag_quantities: tuple[tuple[str, Decimal], ...] = ()
    rfi_candidates: tuple[RfiCandidateGap, ...] = ()
    channel_binding_code: str = "DIRECT_DOMESTIC"
    template_pack_sha256: str = DEFAULT_TEMPLATE_PACK_SHA256
    quote_reference_no: str | None = None
    validity_days: int = 30
    include_qap_annexure: bool = False
    include_regret_schedule: bool = False
    conditional_holds_count: int = 0
    unratified_red_holds_count: int = 0
    requires_safety_escalation: bool = False
    requires_statutory_waiver: bool = False
    demand_evidence_merkle_root: str | None = None
    compliance_and_scope_envelope_sha256: str | None = None
    model_slot_name: str = "DEMAND_LIFTER_PRIMARY"
    model_weight_epoch: str = "EPOCH_DEFAULT"


@dataclass(frozen=True, slots=True)
class PoReconciliationEvidenceContext:
    """Read-only PO hyperedge evidence loaded prior to S8 -> S10 reconciliation verification."""

    active_tenant_activation_seq: int
    line_checks: tuple[QuoteLineActiveEpochCheck, ...] = ()
    line_leaf_digests: tuple[tuple[int, FamilyLeafDependencyDigest], ...] = ()
    recalled_families: frozenset[str] = frozenset()
    recalled_family_tokens: frozenset[tuple[str, str]] = frozenset()
    recalled_family_leaf_digests: frozenset[tuple[str, str]] = frozenset()
    discontinued_families: frozenset[str] = frozenset()
    quote_validity_expired: bool = False
    open_conditional_holds_count: int = 0
    p1_technical_containment_passed: bool = True
    p2_waiver_survival_passed: bool = True
    p3_gtc_clauses_aligned: bool = True
    p4_physical_lot_conservation_passed: bool = True
    mismatch_details: tuple[str, ...] = ()
    candidate_episodic_slot_records: tuple[
        tuple[
            str,
            str,
            QuoteOverrideReasonKind | None,
            OverridePromotionScope | None,
            bool,
        ],
        ...,
    ] = ()
    commercial_severability_mode: PoCommercialSeverabilityMode = (
        PoCommercialSeverabilityMode.DEFERRED_WALL1_V1
    )


@runtime_checkable
class ActiveEpochPinProviderPort(Protocol):
    """Read-only driven provider resolving the tenant's active sealed `HybridEpochDependencyPin` (or `None` pre-E0)."""

    async def get_active_sealed_epoch_pin_async(
        self,
        *,
        tenant_id: TenantId,
    ) -> HybridEpochDependencyPin | None: ...


@runtime_checkable
class DemandIntakeCatalogReadPort(Protocol):
    """Read-only driven port listing quote case heads and serving allowlist-checked optical views."""

    async def list_quote_cases_ro_async(
        self,
        *,
        tenant_id: TenantId,
        limit: int,
        offset: int,
        min_wal_lsn: str | None = None,
    ) -> tuple[tuple[QuoteCaseHeadView, ...], int, str]: ...

    async def get_artifact_airlock_meta_ro_async(
        self,
        *,
        tenant_id: TenantId,
        quote_case_uuid: UUID,
        revision_label: str,
        artifact_id: UUID,
    ) -> ArtifactAirlockGuardMeta | None: ...

    async def get_artifact_airlock_meta_by_unit_sha_ro_async(
        self,
        *,
        tenant_id: TenantId,
        unit_sha256: str,
    ) -> ArtifactAirlockGuardMeta | None: ...

    async def read_artifact_pages_manifest_ro_async(
        self,
        *,
        tenant_id: TenantId,
        quote_case_uuid: UUID,
        revision_label: str,
        artifact_id: UUID,
        sub_span_ref: str | None = None,
        focus_page: int | None = None,
        progressive: bool = True,
        include_all_page_anchors: bool = False,
    ) -> ArtifactOpticalManifestRecord | None: ...

    async def read_artifact_page_anchors_ro_async(
        self,
        *,
        tenant_id: TenantId,
        quote_case_uuid: UUID,
        revision_label: str,
        artifact_id: UUID,
        page_no: int,
        hydrate_sidecar: bool = True,
        sub_span_ref: str | None = None,
    ) -> SinglePageOpticalAnchorsRecord | None: ...

    async def resolve_page_png_blob_coord_ro_async(
        self,
        *,
        tenant_id: TenantId,
        unit_sha256: str,
    ) -> AuthorizedPagePngBlobCoord | None: ...


@runtime_checkable
class DemandArtifactStagingPort(Protocol):
    """Driven port for preflight hash lookups, SAS minting, packet admission persistence, and overrides."""

    async def lookup_artifact_hashes_ro_async(
        self,
        *,
        tenant_id: TenantId,
        quote_case_uuid: UUID,
        revision_label: str,
        sha256_list: tuple[str, ...],
    ) -> tuple[ArtifactPreflightLookupHit, ...]: ...

    async def mint_quarantine_sas_async(
        self,
        *,
        tenant_id: TenantId,
        quote_case_uuid: UUID,
        revision_label: str,
        client_sha256: str,
        original_filename: str,
        normalized_relative_path: str,
        declared_mime_type: str,
        declared_byte_size: int,
    ) -> QuarantineSasMintReceipt: ...

    async def record_packet_admission_async(
        self,
        *,
        tenant_id: TenantId,
        quote_case_uuid: UUID,
        revision_label: str,
        classifications: tuple[PreOcrArtifactClassification, ...],
        upload_session_id: UUID | None,
        is_buyer_rfi_trickle_reply: bool,
    ) -> tuple[int, str]: ...

    async def override_artifact_misfile_async(
        self,
        *,
        tenant_id: TenantId,
        quote_case_uuid: UUID,
        revision_label: str,
        artifact_id: UUID,
        target_disposition: AirlockDisposition,
        justification_note: str,
        actor_oid: UUID,
    ) -> ArtifactMisfileOverrideReceipt: ...

    async def record_raster_overflow_grant_async(
        self,
        *,
        grant: RasterOverflowApprovalGrant,
        artifact_id: UUID,
    ) -> UUID | None: ...


@runtime_checkable
class CalibrationCohortSamplesReadPort(Protocol):
    """Read-only port supplying exogenous `(raw_bps, outcome_01)` pairs for PAVA fitting."""

    async def load_exogenous_calibration_samples_ro_async(
        self,
        *,
        tenant_id: UUID,
        model_slot_name: str,
        model_weight_epoch: str,
        cohort_provenance_kind: CalibrationCohortProvenanceLiteral,
        calibration_cohort_manifest_blob_uri: str | None,
    ) -> tuple[tuple[int, int], ...]: ...


@runtime_checkable
class DemandUatAndCalibrationReadExtensionPort(Protocol):
    """Read-only listing port for queued UAT requests and historical calibration maps."""

    async def list_demand_uat_requests_ro_async(
        self,
        *,
        tenant_id: UUID,
        limit: int = 50,
    ) -> tuple[DemandUatEvaluationRequest, ...]: ...

    async def list_calibration_maps_ro_async(
        self,
        *,
        tenant_id: UUID,
    ) -> tuple[ExactBpsIsotonicCalibrationMap, ...]: ...


@runtime_checkable
class DemandReadProjectionPort(Protocol):
    """Read-only driven port serving Glassbox fingerprints, job-batch links & recall rows."""

    async def list_artifact_airlock_projections_ro_async(
        self,
        *,
        tenant_id: TenantId,
        quote_case_uuid: UUID,
        revision_label: str,
    ) -> tuple[ArtifactAirlockAndFingerprintProjection, ...]: ...

    async def resolve_latest_batch_id_for_case_ro_async(
        self,
        *,
        tenant_id: TenantId,
        quote_case_uuid: UUID,
        revision_label: str,
    ) -> UUID | None: ...

    async def list_recall_radar_candidates_ro_async(
        self,
        *,
        tenant_id: TenantId,
        window_days: int,
    ) -> tuple[RecallRadarCandidateRow, ...]: ...


@runtime_checkable
class ForkEpochFenceReadPort(Protocol):
    """Read-only driven port resolving active epoch recall/deprecation fence inputs."""

    async def load_active_epoch_fence_context_ro_async(
        self,
        *,
        tenant_id: TenantId,
        quote_case_uuid: UUID,
        revision_label: str,
    ) -> ActiveEpochFenceContext: ...


@runtime_checkable
class IssuanceReleaseContextReadPort(Protocol):
    """Read-only port supplying release-gate and PO-reconciliation context."""

    async def load_issuance_release_context_ro_async(
        self,
        *,
        tenant_id: TenantId,
        quote_case_uuid: UUID,
        revision_label: str,
    ) -> QuoteIssuanceReleaseContext: ...

    async def load_po_reconciliation_context_ro_async(
        self,
        *,
        tenant_id: TenantId,
        quote_case_uuid: UUID,
        revision_label: str,
        po_reference_no: str,
        po_artifact_ids: tuple[UUID, ...],
    ) -> PoReconciliationEvidenceContext: ...


@dataclass(frozen=True, slots=True)
class K3GapClusterRecord:
    """Persisted `036.sql` `demand_k3_gap_clusters` nomination row."""

    gap_cluster_id: UUID
    tenant_id: UUID
    quote_case_uuid: UUID
    revision_label: str
    family_code: str
    gap_signature_sha256: str
    summary_text: str
    occurrence_count: int
    recorded_at_utc: datetime


@runtime_checkable
class DemandTriageAndReleaseClosurePort(Protocol):
    """Driven PG16 repository contract for `036/038/067` Demand triage, addenda, 2-Touch pins & PO closure (`BUG-01..06, 28, 29`)."""

    async def assign_case_cas_async(
        self,
        *,
        tenant_id: TenantId,
        quote_case_uuid: UUID,
        assignee_entra_oid: UUID | None,
        expected_assignment_version: int,
        actor_oid: UUID,
        reason_note: str = "",
    ) -> CaseAssignmentReceipt: ...

    async def escalate_case_priority_cas_async(
        self,
        *,
        tenant_id: TenantId,
        quote_case_uuid: UUID,
        priority_tier: str,
        expected_assignment_version: int,
        actor_oid: UUID,
        justification_note: str = "",
    ) -> CasePriorityReceipt: ...

    async def append_call_note_async(
        self,
        *,
        tenant_id: TenantId,
        quote_case_uuid: UUID,
        author_entra_oid: UUID,
        author_display_name: str,
        caller_channel: str,
        note_text: str,
    ) -> CallNoteRecord: ...

    async def list_call_notes_ro_async(
        self,
        *,
        tenant_id: TenantId,
        quote_case_uuid: UUID,
    ) -> tuple[CallNoteRecord, ...]: ...

    async def stage_incoming_addendum_async(
        self,
        *,
        tenant_id: TenantId,
        quote_case_uuid: UUID,
        source_filename: str,
        sha256: str,
        quarantine_blob_uri: str | None = None,
    ) -> IncomingAddendumItemRecord: ...

    async def list_staged_addenda_ro_async(
        self,
        *,
        tenant_id: TenantId,
        quote_case_uuid: UUID,
    ) -> tuple[IncomingAddendumItemRecord, ...]: ...

    async def resolve_staged_addendum_async(
        self,
        *,
        tenant_id: TenantId,
        quote_case_uuid: UUID,
        addendum_id: UUID,
        resolution_action: Literal["APPLY_PRE_S8", "FORK_POST_S8", "DISMISS"],
        target_revision_label: str,
        actor_oid: UUID,
        rationale_note: str = "",
    ) -> ResolveAddendumReceipt: ...

    async def rescue_intake_artifact_async(
        self,
        *,
        tenant_id: TenantId,
        quote_case_uuid: UUID,
        revision_label: str,
        artifact_id: UUID,
        rescue_action: Literal["RETRY_OCR", "REPLACE_CLEAN_COPY", "MARK_NON_BLOCKING_COVER"],
        actor_oid: UUID,
        rationale_note: str = "",
    ) -> ArtifactRescueReceipt: ...

    async def select_artifact_toc_pages_async(
        self,
        *,
        tenant_id: TenantId,
        quote_case_uuid: UUID,
        revision_label: str,
        artifact_id: UUID,
        selected_pages: tuple[int, ...],
        actor_oid: UUID,
    ) -> TocPageRangeReceipt: ...

    async def set_engineer_availability_async(
        self,
        *,
        tenant_id: TenantId,
        engineer_entra_oid: UUID,
        engineer_display_name: str,
        is_available: bool,
        ooo_note: str = "",
    ) -> EngineerAvailabilityReceipt: ...

    async def escalate_case_to_senior_async(
        self,
        *,
        tenant_id: TenantId,
        quote_case_uuid: UUID,
        escalated_by_oid: UUID,
        reason_text: str,
        target_senior_oid: UUID | None = None,
        active_artifact_id: UUID | None = None,
        active_page_number: int | None = None,
    ) -> EscalateCaseReceipt: ...

    async def bulk_triage_cases_async(
        self,
        *,
        tenant_id: TenantId,
        case_uuids: tuple[UUID, ...],
        action: Literal["CLAIM", "REASSIGN", "PARK_P3"],
        actor_oid: UUID,
        target_assignee_oid: UUID | None = None,
        reason_note: str = "",
    ) -> BulkTriageReceipt: ...

    async def list_case_revisions_ro_async(
        self,
        *,
        tenant_id: TenantId,
        quote_case_uuid: UUID,
    ) -> CaseRevisionsSnapshot: ...

    async def list_authority_pins_ro_async(
        self,
        *,
        tenant_id: TenantId,
        quote_case_uuid: UUID,
        revision_label: str,
    ) -> AuthorityPinsSnapshot: ...

    async def list_pending_authority_pins_for_tenant_ro_async(
        self,
        *,
        tenant_id: TenantId,
        limit: int = 100,
    ) -> tuple[AuthorityPinRecord, ...]: ...

    async def propose_authority_pin_async(
        self,
        *,
        tenant_id: TenantId,
        quote_case_uuid: UUID,
        revision_label: str,
        pin_kind: str,
        target_spec_group_id: str | None,
        premise_constraint_hash: str,
        rationale_text: str,
        proposer_oid: UUID,
        proposer_display_name: str,
        proposer_roles: tuple[str, ...],
        proposer_uti_sha256: str,
        proposer_auth_age_seconds: int,
    ) -> AuthorityPinRecord: ...

    async def countersign_authority_pin_async(
        self,
        *,
        tenant_id: TenantId,
        quote_case_uuid: UUID,
        revision_label: str,
        pin_id: UUID,
        expected_premise_constraint_hash: str,
        countersigner_oid: UUID,
        countersigner_display_name: str,
        countersigner_roles: tuple[str, ...],
        countersigner_uti_sha256: str,
        countersigner_auth_age_seconds: int,
        countersign_note: str = "",
        worm_event_id: UUID | None = None,
    ) -> AuthorityPinRecord: ...

    async def reject_authority_pin_async(
        self,
        *,
        tenant_id: TenantId,
        quote_case_uuid: UUID,
        revision_label: str,
        pin_id: UUID,
        rejector_oid: UUID,
        reject_reason: str,
    ) -> AuthorityPinRecord: ...

    async def invalidate_drifted_authority_pins_async(
        self,
        *,
        tenant_id: TenantId,
        quote_case_uuid: UUID,
        revision_label: str,
        current_premise_constraint_hash: str,
    ) -> int: ...

    async def record_po_reconciliation_worm_async(
        self,
        *,
        tenant_id: TenantId,
        quote_case_uuid: UUID,
        revision_label: str,
        artifact_id: UUID,
        po_reference_no: str,
        sanitized_sha256: str,
        sanitized_blob_uri: str,
        redacted_commercial_tokens_count: int,
        airlock_disposition: AirlockDisposition,
        actor_oid: UUID,
        worm_event_id: UUID | None = None,
    ) -> PoUploadAndRedactReceipt: ...

    async def record_k3_gap_cluster_async(
        self,
        *,
        record: K3GapClusterRecord,
    ) -> K3GapClusterRecord: ...


__all__: tuple[str, ...] = (
    "ActiveEpochFenceContext",
    "ActiveEpochPinProviderPort",
    "ArtifactAirlockGuardMeta",
    "ArtifactPreflightLookupHit",
    "ArtifactRescueReceipt",
    "AuthorityPinRecord",
    "AuthorityPinsSnapshot",
    "BulkTriageReceipt",
    "CalibrationCohortSamplesReadPort",
    "CallNoteRecord",
    "CaseAssignmentReceipt",
    "CasePriorityReceipt",
    "CaseRevisionsSnapshot",
    "DEFAULT_CALIBRATION_MAP_SHA256",
    "DEFAULT_TEMPLATE_PACK_SHA256",
    "DemandArtifactStagingPort",
    "DemandIntakeCatalogReadPort",
    "DemandReadProjectionPort",
    "DemandTriageAndReleaseClosurePort",
    "DemandUatAndCalibrationReadExtensionPort",
    "EngineerAvailabilityReceipt",
    "EscalateCaseReceipt",
    "ForkEpochFenceReadPort",
    "IncomingAddendumItemRecord",
    "IssuanceReleaseContextReadPort",
    "K3GapClusterRecord",
    "PoReconciliationEvidenceContext",
    "PoUploadAndRedactReceipt",
    "QuoteIssuanceReleaseContext",
    "RecallRadarCandidateRow",
    "ResolveAddendumReceipt",
    "TocPageRangeReceipt",
)

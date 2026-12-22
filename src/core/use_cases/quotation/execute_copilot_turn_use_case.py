"""Ring 3B Use Case: 7-Beat Co-Pilot Turn Executor & 20-Route Driving Façade (`execute_copilot_turn_use_case.py`).

Pure Python 3.12 async orchestrator (`0` external SDKs, `0` adapter imports, `0` floats, `0` `math`,
`0` `Any`, `0` persistence handles, `0` DB transactions held across I/O, `0` tenant/brand/country literals).
Enforces:
- Pure 7-beat turn orchestration (`run_copilot_turn_async`):
  1. Beat 1: Hydrate `LoadedQuoteTurnSnapshot` and evaluate `< 2 ms` commit-time epoch fence
  2. Beat 2: Optional sole-writer `IntakeDossierCoordinator` (`v_intake`) and `DeonticComplianceMediator` (`v_compliance`),
     plus BP_1-pinned `FourZoneAttentionFrame` compaction (`AttentionFrameCompactor.build_four_zone_frame`)
     with sanitized handle expansion (`SanitizedStateHandlePort` + `validate_sanitized_handle_excerpt`)
  3. Beat 3: Pre-call 30s FinOps tranche lease (`DemandFinOpsGovernorPort`) always settled/released in `finally:`
  4. Beat 4: Technical CEGAR synthesis (`HermeticCegarSynthesizer.synthesize_cluster`, `v_bom`) ->
     rupee-free technical sourcing (`VendorSourcingPort` + `TechnicalSourcingAndLeadTimeResolver.resolve_group_sourcing`)
     bounded by `TechnicalLyapunovGovernor.evaluate_reentry_step` (`c_fuel <= 2`) & 200-event rollover (`v_sourcing`) ->
     Wall-1 commercial valuation (`CommercialValuationPort`, `v_pricing`) ->
     scope-tailored warranty/bill-to tax/agent-suppression (`terms_policy_evaluator`) +
     independent clean-room critic (`BlindSpotSafetyCriticPort`, zero CoT) (`v_terms`)
  5. Beat 5: Receipt-compiled 5-facet `TurnGlassboxEnvelope` (`EpistemicGlassboxCompiler.compile_turn_envelope`)
     with `> 56,320 B` Claim-Check overflow (`requires_claim_check_overflow` + `build_turn_claim_check_blob_key`)
  6. Beat 6: Stateless `GovernanceWormNotaryPort.sign_jcs_payload_raw` Ed25519 signing
  7. Beat 7: Atomic 7-slot OCC commit (`DemandQuoteCaseRepositoryPort.commit_copilot_turn_cas_async`)
- Read-only projections (`read_turn_glassbox_async`, `read_job_progress_async`, `read_recall_radar_ro_async`,
  `resolve_worm_export_stream_ro_async`) with Weak-ETag 304 short-circuiting, `WalLsn` fencing, and
  independent `ReadAuditEventPort` trails
- Unified `QuotationCopilotUseCase` façade passing both `isinstance(..., QuotationCopilotDrivingPort)` and
  `isinstance(..., DemandProgressAndReplayDrivingPort)` with exact 20-method signature parity
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import date, datetime, timezone
from decimal import Decimal
import hashlib
import io
import re
from typing import Literal
from uuid import UUID, uuid4
import zipfile

from src.core.contexts.commercial_terms_risk.terms_policy_evaluator import (
    TaxRegimeRoutingPolicy,
    WarrantyPolicyEntry,
    evaluate_local_agent_suppression,
    route_bill_to_tax_regime,
    select_scope_tailored_warranty,
)
from src.core.contexts.intake_triage.aggregates import (
    AirlockDisposition,
    AirlockPolicyConfig,
)
from src.core.contexts.sourcing_costing.technical_sourcing_resolver import (
    TechnicalSourcingAndLeadTimeResolver,
)
from src.core.ports.driven.demand_control_room_ports import DemandFinOpsGovernorPort
from src.core.ports.driven.demand_critic_and_turn_ports import (
    BlindSpotSafetyCriticPort,
    CleanRoomCriticVerdict,
    CleanRoomGroupSummary,
    CleanRoomQuoteCriticInput,
)
from src.core.ports.driven.demand_quote_case_repository_port import (
    CommittedTurnReceipt,
    DemandQuoteCaseRepositoryPort,
    FrozenQuoteIssuanceReceipt,
    LoadedQuoteTurnSnapshot,
    UpdatedQuoteSubAggregates,
)
from src.core.ports.driven.deontic_compliance_ports import AdmittedBuyerSpanBatch
from src.core.ports.driven.document_intake_ports import (
    AsyncDocumentIntakeAirlockPort,
    ChiralWorkbookRedactionPort,
)
from src.core.ports.driven.fenced_job_queue_ports import PlatformFencedJobQueuePort
from src.core.ports.driven.platform_observability_and_ops_ports import (
    PlatformOpsRoutingAndBudgetPort,
    PlatformSyncDaemonPort,
    SyncDaemonMode,
    SyncDaemonStatus,
)
from src.core.ports.driven.platform_vault_finops_worm_ports import (
    CatalogBlobVaultPort,
    GovernanceWormNotaryPort,
)
from src.core.ports.driven.proposal_release_ports import (
    PersistedProposalRenderRecord,
    ProposalIssuanceRepositoryPort,
)
from src.core.ports.driven.quotation_driven_ports import (
    CartridgeEpochMetadata,
    CartridgeRegistryPort,
    DemandArtifactPreflightCandidate,
    DemandArtifactPreflightDecision,
    DemandPreflightDisposition,
    SanitizedStateHandlePort,
)
from src.core.ports.driven.sourcing_and_valuation_ports import (
    CommercialValuationPort,
    VendorSourcingPort,
)
from src.core.ports.driven.unit_of_work_and_security_ports import (
    ReadAuditEventPort,
    ReadAuditEventRecord,
)
from src.core.ports.driving.quotation_copilot_driving_port import (
    ArtifactAirlockAndFingerprintProjection,
    ArtifactMisfileOverrideReceipt,
    ArtifactOpticalManifestRecord,
    ArtifactRescueReceipt,
    AuthorityApprovalPinCommand,
    AuthorityPinRecord,
    AuthorityPinsSnapshot,
    AuthorizedPagePngBlobCoord,
    BulkTriageReceipt,
    CallNoteRecord,
    CaseAssignmentReceipt,
    CaseBudgetExtensionReceipt,
    CasePriorityReceipt,
    CaseRevisionsSnapshot,
    CreateQuoteCaseCommand,
    DaemonIngestCandidateFile,
    DaemonIngestPreflightReceipt,
    DaemonSasCommitReceipt,
    DaemonStreamIngestReceipt,
    DemandProgressAndReplayDrivingPort,
    EngineerAvailabilityReceipt,
    EngineerTurnActionCommand,
    EnrichedGlassboxReadView,
    EscalateCaseReceipt,
    ForkPreviewSnapshot,
    IncomingAddendumItemRecord,
    OfferExportsPackPayload,
    OverrideReSolveCommand,
    PacketAdmissionReceipt,
    PoUploadAndRedactReceipt,
    QuarantineSasMintReceipt,
    QuotationCopilotDrivingPort,
    QuoteCaseHeadView,
    QuoteCaseListPage,
    RasterOverflowApprovalReceipt,
    RecallRadarHitRecord,
    RecallRadarSnapshot,
    ResolveAddendumReceipt,
    RevisionForkReceipt,
    SinglePageOpticalAnchorsRecord,
    TocPageRangeReceipt,
    UploadedArtifactDescriptor,
    WormExportStreamCoord,
)
from src.core.shared_kernel.compliance_precedence_contracts import (
    CasePartyGraph,
    CommercialHandoffClausePointer,
)
from src.core.shared_kernel.demand.demand_copilot_enums import (
    CopilotPaceMode,
    TurnExecutionStatus,
)
from src.core.shared_kernel.demand.demand_finops_contracts import (
    DemandComplexityProxyCeilingInput,
    DemandFinOpsEnvelopeSpec,
    DemandFinOpsTrancheRequest,
)
from src.core.shared_kernel.demand.demand_glassbox_models import (
    BlindSpotRadarItem,
    EvidenceSourceKind,
    PhysicsConstraintDomain,
    PhysicsProofWitness,
    TurnGlassboxEnvelope,
    VerifiedBuyerCitationReceipt,
)
from src.core.shared_kernel.demand.demand_occ_contracts import (
    ClaimCheckOverflowReceipt,
    IfMatchConcurrencyToken,
    build_turn_claim_check_blob_key,
)
from src.core.shared_kernel.epoch_dependency_pin import (
    FamilyLeafDependencyDigest,
    HybridEpochDependencyPin,
    QuoteCommitTransitionKind,
)
from src.core.shared_kernel.identity_and_governance import (
    AuthenticatedPrincipal,
    MAX_SAFETY_SIGN_AUTH_AGE_SECONDS,
    StepUpPrincipalAttestation,
    StepUpReauthRequiredError,
    SystemPermission,
)
from src.core.shared_kernel.wall1_commercial_scrubber import (
    redact_wall1_commercial_tokens,
)
from src.core.shared_kernel.lyapunov_and_attention_contracts import (
    MAX_MACRO_REENTRY_CYCLES,
    ReversibleStateHandle,
    SagaGenerationRolloverReceipt,
    TechnicalLyapunovPotential,
    TombstoneLoopOrigin,
)
from src.core.shared_kernel.override_and_epoch_governance import (
    PoReconciliationHyperedgeResult,
)
from src.core.shared_kernel.primitives import (
    CompositeVersionVector,
    TenantId,
    WalLsn,
    bind_tenant_execution_context,
)
from src.core.shared_kernel.schedule_quotient_models import PhysicalSubCluster
from src.core.shared_kernel.scope_routing_models import LineScopeDisposition
from src.core.shared_kernel.sourcing_and_valuation_models import (
    GroupSourcingResolution,
    LeadTimeTier,
    SpecGroupValuationHookInput,
    SubvendorTechnicalOfferProjection,
    V2ParametricPricingKeyBundle,
)
from src.core.shared_kernel.worm_ledger import (
    DEMAND_WORM_OFFERS_CONTAINER,
    OfflineReplayVerificationReport,
    WormGovernanceEventType,
    WormGovernancePinInput,
    apply_or_void_governance_pin_async,
    canonicalize_jcs_bytes,
)
from src.core.systems.attention_frame_compactor import (
    AttentionFrameCompactor,
    validate_sanitized_handle_excerpt,
)
from src.core.systems.bitemporal_epoch_switchgear import (
    QuoteLineActiveEpochCheck,
    evaluate_hybrid_quote_commit_epoch_fence,
    is_issued_s8_quote_in_recall_radar_window,
)
from src.core.systems.configuration_synthesis_engine import (
    HermeticCegarSynthesizer,
    LiftedClusterProposal,
)
from src.core.systems.epistemic_glassbox_compiler import EpistemicGlassboxCompiler
from src.core.systems.quotation_lifecycle_engine import LifecycleStage
from src.core.systems.skill_playbook_engine import (
    ContractedSkillPlaybook,
    SkillReferenceSlice,
)
from src.core.systems.specification_compliance_engine import SchedulePreservingSpecCluster
from src.core.systems.technical_lyapunov_governor import (
    LyapunovTransitionDecision,
    TechnicalLyapunovGovernor,
)
from src.core.use_cases.quotation.admit_buyer_packet_use_case import (
    AdmitBuyerPacketUseCase,
)
from src.core.use_cases.quotation.deontic_compliance_mediator import (
    DeonticComplianceMediator,
)
from src.core.use_cases.quotation.fork_quote_revision_use_case import (
    ForkQuoteRevisionUseCase,
)
from src.core.use_cases.quotation.intake_dossier_coordinator import (
    AdmittedIntakeArtifactEnvelope,
    IntakeDossierCoordinator,
)
from src.core.use_cases.quotation.issue_frozen_quote_use_case import (
    IssueFrozenQuoteUseCase,
)
from src.core.use_cases.quotation.resolve_engineer_assist_use_case import (
    ResolveEngineerAssistUseCase,
)
from src.core.use_cases.quotation.verify_offline_replay_use_case import (
    VerifyOfflineReplayUseCase,
)

SANITIZED_VAULT_CONTAINER: str = "demand-rfq-sanitized"
_QUARANTINE_VAULT_CONTAINER: str = "demand-rfq-quarantine"
_BLOB_URI_RE = re.compile(r"\Ablob://([a-z0-9][a-z0-9-]{2,62})/([^\s]+)\Z", re.ASCII)
_SAFE_PO_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+", re.ASCII)


from src.core.ports.driven.demand_use_case_extension_ports import (
    DemandReadProjectionPort,
    DemandTriageAndReleaseClosurePort,
    K3GapClusterRecord,
    RecallRadarCandidateRow,
)


@dataclass(frozen=True, slots=True)
class CopilotTurnExecutionCommand:
    """Complete immutable input driving one pure 7-beat quotation synthesis turn."""

    quote_case_uuid: UUID
    revision_label: str
    expected_v_live: CompositeVersionVector
    expected_turn_seq: int
    lease_token: int = 1
    idempotency_key: str | None = None
    active_tenant_activation_seq: int | None = None
    recalled_families: frozenset[str] = frozenset()
    discontinued_families: frozenset[str] = frozenset()
    intake_envelopes: tuple[AdmittedIntakeArtifactEnvelope, ...] = ()
    compliance_batches: tuple[AdmittedBuyerSpanBatch, ...] = ()
    system_constitution_header: str = "QUOTATION_COPILOT_CONSTITUTION_V1"
    rfq_global_context_header: str = ""
    active_playbooks: tuple[ContractedSkillPlaybook, ...] = ()
    triggered_reference_slices: tuple[SkillReferenceSlice, ...] = ()
    physical_subclusters: tuple[PhysicalSubCluster, ...] = ()
    reversible_handles: tuple[ReversibleStateHandle, ...] = ()
    expand_handle: ReversibleStateHandle | None = None
    expand_subgroup_filter: tuple[str, ...] = ()
    cluster_proposals: tuple[LiftedClusterProposal, ...] = ()
    subvendor_offers: tuple[SubvendorTechnicalOfferProjection, ...] = ()
    buyer_max_delivery_weeks: int | None = None
    party_graph: CasePartyGraph | None = None
    warranty_policy_entries: tuple[WarrantyPolicyEntry, ...] = ()
    tax_routing_policy: TaxRegimeRoutingPolicy | None = None
    handoff_pointers: tuple[CommercialHandoffClausePointer, ...] = ()
    finops_envelope: DemandFinOpsEnvelopeSpec | None = None
    estimated_turn_micro_inr: int = 0
    defect_solvability_bps: int = 10_000
    extractor_model_family_lineage: str = "EXTRACTOR_FAMILY_A"
    prior_lyapunov_potential: TechnicalLyapunovPotential | None = None
    active_tombstone_signatures: frozenset[str] = frozenset()
    loop_a_fuel_remaining: int = MAX_MACRO_REENTRY_CYCLES
    current_saga_generation: int = 1
    current_generation_event_count: int = 0
    macro_pivot_requested: bool = False
    last_processed_signal_seq: int = 0


def _parse_worm_blob_uri(uri: str) -> tuple[str, str]:
    if ".." in uri:
        raise ValueError("WORM_EXPORT_BLOB_URI_PATH_TRAVERSAL_FORBIDDEN")
    match = _BLOB_URI_RE.fullmatch(uri.strip())
    if match is None:
        raise ValueError(f"INVALID_WORM_EXPORT_BLOB_URI:{uri!r}")
    return match.group(1), match.group(2)


def _select_export_artifact_fields(
    record: PersistedProposalRenderRecord,
    artifact_kind: str,
) -> tuple[str, str, str, str, str]:
    """Return (blob_uri, sha256, content_type, filename, read_audit_action_code)."""
    norm = artifact_kind.strip().upper()
    if norm == "DOCX" or norm == "OFFER_DOCX":
        if not record.docx_worm_blob_uri or not record.docx_sha256:
            raise LookupError("OFFER_DOCX_NOT_RENDERED")
        return (
            record.docx_worm_blob_uri,
            record.docx_sha256,
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            f"{record.quote_reference_no}-{record.revision_label}.docx",
            "OFFER_EXPORT_DOWNLOADED",
        )
    if norm == "PDF" or norm == "OFFER_PDF":
        if not record.pdf_worm_blob_uri or not record.pdf_sha256:
            raise LookupError("OFFER_PDF_NOT_RENDERED")
        return (
            record.pdf_worm_blob_uri,
            record.pdf_sha256,
            "application/pdf",
            f"{record.quote_reference_no}-{record.revision_label}.pdf",
            "OFFER_EXPORT_DOWNLOADED",
        )
    if norm == "XLSX" or norm == "TURNAROUND_XLSX" or "TURNAROUND" in norm:
        if not record.xlsx_worm_blob_uri or not record.xlsx_sha256:
            raise LookupError("TURNAROUND_XLSX_NOT_RENDERED")
        return (
            record.xlsx_worm_blob_uri,
            record.xlsx_sha256,
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            f"{record.quote_reference_no}-{record.revision_label}.xlsx",
            "TURNAROUND_EXPORT_DOWNLOADED",
        )
    if "RFI" in norm:
        if not record.regret_schedule_worm_uri:
            raise LookupError("RFI_PACK_EXPORT_NOT_RENDERED")
        rfi_sha = hashlib.sha256(record.regret_schedule_worm_uri.encode("utf-8")).hexdigest()
        return (
            record.regret_schedule_worm_uri,
            rfi_sha,
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            f"{record.quote_reference_no}-{record.revision_label}-rfi.docx",
            "RFI_PACK_EXPORT_DOWNLOADED",
        )
    if norm == "QAP_ANNEXURE":
        if not record.qap_annexure_worm_uri:
            raise LookupError("QAP_ANNEXURE_NOT_RENDERED")
        qap_sha = hashlib.sha256(record.qap_annexure_worm_uri.encode("utf-8")).hexdigest()
        return (
            record.qap_annexure_worm_uri,
            qap_sha,
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            f"{record.quote_reference_no}-{record.revision_label}-qap.docx",
            "OFFER_EXPORT_DOWNLOADED",
        )
    raise ValueError(f"UNSUPPORTED_WORM_EXPORT_ARTIFACT_KIND:{artifact_kind!r}")


def _build_default_lines_from_pin(
    epoch_pin: HybridEpochDependencyPin,
) -> tuple[tuple[QuoteLineActiveEpochCheck, ...], tuple[tuple[int, FamilyLeafDependencyDigest], ...]]:
    checks: list[QuoteLineActiveEpochCheck] = []
    digests: list[tuple[int, FamilyLeafDependencyDigest]] = []
    for idx, leaf in enumerate(epoch_pin.family_leaf_digests, start=1):
        checks.append(
            QuoteLineActiveEpochCheck(
                line_number=idx,
                tag_number=f"TAG-{idx:03d}",
                family_code=leaf.family_code,
                selected_option_tokens=(leaf.variant_partition_key,),
            )
        )
        digests.append((idx, leaf))
    return tuple(checks), tuple(digests)


def _serialize_turn_envelope_bytes(envelope: TurnGlassboxEnvelope) -> bytes:
    payload = {
        "quote_case_uuid": str(envelope.quote_case_uuid),
        "revision_label": envelope.revision_label,
        "turn_seq": envelope.turn_seq,
        "v_live": list(envelope.v_live.as_tuple()),
        "turn_status": envelope.turn_status.value,
        "what_agent_just_did": list(envelope.what_agent_just_did),
        "what_agent_plans_next": envelope.what_agent_plans_next,
        "prose_gate_status": envelope.prose_gate_status.value,
        "physics_proof_count": len(envelope.physics_proofs),
        "blind_spot_count": len(envelope.blind_spot_radar),
    }
    return canonicalize_jcs_bytes(payload)


class _AsyncTenantCartridgeHydrator(ABC):
    """Structural ABC checking async PG16 cartridge hydration capability (`0` rogue Protocol / `0` getattr)."""

    @abstractmethod
    async def ensure_tenant_epoch_hydrated_async(
        self,
        tenant_id: UUID,
        allow_pre_e0_null: bool = False,
    ) -> CartridgeEpochMetadata | None: ...

    @classmethod
    def __subclasshook__(cls, candidate: type) -> bool:
        if cls is _AsyncTenantCartridgeHydrator:
            return any(
                "ensure_tenant_epoch_hydrated_async" in base.__dict__
                for base in candidate.__mro__
            )
        return NotImplemented


class ExecuteCopilotTurnUseCase:
    """Pure async 7-beat quotation turn executor & read-only Glassbox/progress/radar/export projections."""

    def __init__(
        self,
        *,
        case_repository: DemandQuoteCaseRepositoryPort,
        worm_notary: GovernanceWormNotaryPort,
        intake_coordinator: IntakeDossierCoordinator | None = None,
        compliance_mediator: DeonticComplianceMediator | None = None,
        cartridge_registry: CartridgeRegistryPort | None = None,
        finops_governor: DemandFinOpsGovernorPort | None = None,
        state_handle_port: SanitizedStateHandlePort | None = None,
        vendor_sourcing_port: VendorSourcingPort | None = None,
        commercial_valuation_port: CommercialValuationPort | None = None,
        safety_critic_port: BlindSpotSafetyCriticPort | None = None,
        proposal_issuance_repo: ProposalIssuanceRepositoryPort | None = None,
        job_queue: PlatformFencedJobQueuePort | None = None,
        read_projection_port: DemandReadProjectionPort | None = None,
        triage_closure_port: DemandTriageAndReleaseClosurePort | None = None,
        read_audit_port: ReadAuditEventPort | None = None,
        blob_vault: CatalogBlobVaultPort | None = None,
        glassbox_compiler: EpistemicGlassboxCompiler | None = None,
        ensure_cartridge_hydrated_fn: (
            Callable[[UUID, bool], Awaitable[CartridgeEpochMetadata | None]] | None
        ) = None,
    ) -> None:
        self._case_repository = case_repository
        self._worm_notary = worm_notary
        self._intake_coordinator = intake_coordinator
        self._compliance_mediator = compliance_mediator
        self._cartridge_registry = cartridge_registry
        self._finops_governor = finops_governor
        self._state_handle_port = state_handle_port
        self._vendor_sourcing_port = vendor_sourcing_port
        self._commercial_valuation_port = commercial_valuation_port
        self._safety_critic_port = safety_critic_port
        self._proposal_issuance_repo = proposal_issuance_repo
        self._job_queue = job_queue
        self._read_projection_port = read_projection_port
        if triage_closure_port is not None:
            self._triage_closure_port: DemandTriageAndReleaseClosurePort | None = triage_closure_port
        elif isinstance(read_projection_port, DemandTriageAndReleaseClosurePort):
            self._triage_closure_port = read_projection_port
        else:
            self._triage_closure_port = None
        self._read_audit_port = read_audit_port
        self._blob_vault = blob_vault
        self._glassbox_compiler = glassbox_compiler or EpistemicGlassboxCompiler()
        self._ensure_cartridge_hydrated_fn = ensure_cartridge_hydrated_fn

    async def _ensure_tenant_cartridge_hydrated_async(self, tenant_id: UUID) -> None:
        if self._ensure_cartridge_hydrated_fn is not None:
            await self._ensure_cartridge_hydrated_fn(tenant_id, False)
        elif isinstance(self._cartridge_registry, _AsyncTenantCartridgeHydrator):
            await self._cartridge_registry.ensure_tenant_epoch_hydrated_async(
                tenant_id,
                allow_pre_e0_null=False,
            )

    async def run_copilot_turn_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        command: CopilotTurnExecutionCommand,
    ) -> CommittedTurnReceipt:
        """Execute one hermetic 7-beat quotation turn with zero DB transaction held across I/O."""
        if principal.is_app_only_daemon or not principal.has_permission(
            SystemPermission.AUTHOR_AND_REVIEW_QUOTATIONS
        ):
            raise PermissionError("COPILOT_TURN_REQUIRES_AUTHOR_AND_REVIEW_QUOTATIONS")

        tenant_id_vo = TenantId.from_any(principal.tenant_id)

        # Beat 1: Hydrate snapshot outside any open write transaction & check epoch fence
        snap: LoadedQuoteTurnSnapshot | None = await self._case_repository.load_case_for_turn_async(
            tenant_id=tenant_id_vo,
            quote_case_uuid=command.quote_case_uuid,
            revision_label=command.revision_label,
        )
        if snap is None:
            raise LookupError(
                f"QUOTE_CASE_REVISION_NOT_FOUND:{command.quote_case_uuid}:{command.revision_label}"
            )
        if snap.lifecycle_stage is LifecycleStage.S8_FROZEN_PROPOSAL_ISSUED:
            raise PermissionError("FROZEN_S8_REVISION_IMMUTABLE")
        if snap.epoch_pin is None:
            raise PermissionError("PRE_E0_CASE_AWAITING_INITIAL_EPOCH_SEAL")

        await self._ensure_tenant_cartridge_hydrated_async(principal.tenant_id)

        default_lines, default_digests = _build_default_lines_from_pin(snap.epoch_pin)
        fence_verdict = evaluate_hybrid_quote_commit_epoch_fence(
            quote_pinned_activation_seq=snap.epoch_pin.pinned_activation_seq,
            active_tenant_activation_seq=(
                command.active_tenant_activation_seq or snap.epoch_pin.pinned_activation_seq
            ),
            lines=default_lines,
            line_leaf_digests=default_digests,
            pinned_epoch_is_revoked=snap.epoch_pin.pinned_epoch_is_revoked,
            transition_kind=QuoteCommitTransitionKind.ISSUE_FROZEN_OFFER,
            recalled_families=command.recalled_families,
            discontinued_families=command.discontinued_families,
        )
        if not fence_verdict.export_commit_allowed:
            raise PermissionError(
                f"COPILOT_TURN_EPOCH_FENCE_BLOCKED:{fence_verdict.http_error_code or 'EPOCH_FENCE_DENIED'}"
            )

        working_v = command.expected_v_live
        summary_lines: list[str] = []
        mutated_groups: set[str] = set()
        physics_proofs: list[PhysicsProofWitness] = []
        radar_items: list[BlindSpotRadarItem] = []

        # Beat 2A: Optional sole-writer Intake & Compliance coordinators
        if self._intake_coordinator is not None and command.intake_envelopes:
            with bind_tenant_execution_context(
                tenant_id_vo,
                pinned_epoch_sha256=snap.epoch_pin.pinned_epoch_sha256,
            ):
                intake_result = await self._intake_coordinator.coordinate_intake_dossier_async(
                    tenant_id=tenant_id_vo,
                    quote_case_uuid=command.quote_case_uuid,
                    revision_label=command.revision_label,
                    expected_v_intake=working_v.v_intake,
                    pinned_epoch_sha256=snap.epoch_pin.pinned_epoch_sha256,
                    pinned_activation_seq=snap.epoch_pin.pinned_activation_seq,
                    admitted_envelopes=command.intake_envelopes,
                )
            working_v = working_v.bump_slot("v_intake")
            summary_lines.append(
                f"Coordinated intake dossier v_intake={intake_result.committed_v_intake} "
                f"({len(intake_result.sorted_fragments)} sorted fragments)."
            )

        # Beat 2B: Expand optional sanitized state handle & build BP_1 FourZoneAttentionFrame
        expanded_excerpt: str | None = None
        if command.expand_handle is not None and self._state_handle_port is not None:
            raw_excerpt = await self._state_handle_port.expand_state_handle_async(
                tenant_id=tenant_id_vo,
                quote_case_uuid=command.quote_case_uuid,
                handle=command.expand_handle,
                subgroup_filter=command.expand_subgroup_filter,
            )
            validate_sanitized_handle_excerpt(raw_excerpt)
            expanded_excerpt = raw_excerpt

        attention_frame = AttentionFrameCompactor.build_four_zone_frame(
            leaf_morphology_sha256=snap.epoch_pin.leaf_ont_sha256,
            leaf_physics_policy_sha256=snap.epoch_pin.leaf_policy_sha256,
            leaf_skills_sha256=snap.epoch_pin.leaf_workflow_sha256,
            system_constitution_header=command.system_constitution_header,
            rfq_global_context_header=command.rfq_global_context_header,
            active_playbooks=command.active_playbooks,
            triggered_reference_slices=command.triggered_reference_slices,
            physical_subclusters=command.physical_subclusters,
            reversible_handles=command.reversible_handles,
            expanded_handle_excerpt=expanded_excerpt,
        )

        # Beat 3: Pre-call 30s FinOps tranche lease (always settled/released in finally!)
        leased_id: UUID | None = None
        tranche_settled = False
        try:
            if self._finops_governor is not None and command.estimated_turn_micro_inr > 0:
                envelope_spec = command.finops_envelope or DemandFinOpsEnvelopeSpec(
                    tenant_id=principal.tenant_id
                )
                tranche_req = DemandFinOpsTrancheRequest(
                    lease_id=uuid4(),
                    tenant_id=principal.tenant_id,
                    quote_case_uuid=command.quote_case_uuid,
                    revision_label=command.revision_label,
                    logical_slot_code="DEMAND_COPILOT_TURN",
                    lifecycle_cohort="DEMAND_LIVE_QUOTE",
                    estimated_cost_micro_inr=command.estimated_turn_micro_inr,
                    defect_solvability_bps=command.defect_solvability_bps,
                    case_complexity_input=DemandComplexityProxyCeilingInput(
                        functional_group_count=max(1, len(command.cluster_proposals)),
                        uncached_raster_page_count=0,
                        has_statutory_regime=False,
                        is_cross_pdf_compound_archetype=False,
                        envelope=envelope_spec,
                    ),
                )
                tranche_receipt = await self._finops_governor.acquire_finops_tranche_lease(tranche_req)
                if not tranche_receipt.admitted:
                    raise PermissionError(
                        f"DEMAND_FINOPS_TRANCHE_DENIED:{tranche_receipt.verdict.rejection_code or 'CAP_EXCEEDED'}"
                    )
                leased_id = tranche_receipt.lease_id

            if self._compliance_mediator is not None and command.compliance_batches:
                now_utc = datetime.now(timezone.utc)
                comp_result = await self._compliance_mediator.mediate_deontic_compliance_async(
                    tenant_id=tenant_id_vo,
                    quote_case_uuid=command.quote_case_uuid,
                    revision_label=command.revision_label,
                    v_intake_basis=working_v.v_intake,
                    v_compliance=working_v.v_compliance + 1,
                    pinned_epoch_sha256=snap.epoch_pin.pinned_epoch_sha256,
                    admitted_batches=command.compliance_batches,
                    evaluated_at_utc=now_utc,
                    evaluation_date_utc=now_utc.date(),
                    quote_valid_until_date=now_utc.date(),
                    attention_frame=attention_frame,
                    tranche_lease_id=leased_id,
                )
                working_v = working_v.bump_slot("v_compliance")
                summary_lines.append(
                    f"Mediated deontic compliance v_compliance={comp_result.v_compliance} "
                    f"({len(comp_result.evaluation_result.verdicts)} verdicts)."
                )

            # Beat 4A: Technical CEGAR synthesis (v_bom)
            synthesized_clusters: list[SchedulePreservingSpecCluster] = []
            if self._cartridge_registry is not None and command.cluster_proposals:
                with bind_tenant_execution_context(
                    tenant_id_vo,
                    pinned_epoch_sha256=snap.epoch_pin.pinned_epoch_sha256,
                ):
                    compat_rules = self._cartridge_registry.get_fluid_compatibility_rules()
                    edges = self._cartridge_registry.get_directed_edges()
                    subgrammars = self._cartridge_registry.get_subgrammars()
                    families_by_id = {
                        proposal.family_id: self._cartridge_registry.get_family_by_id(
                            proposal.family_id
                        )
                        for proposal in command.cluster_proposals
                    }
                for idx, proposal in enumerate(command.cluster_proposals):
                    family = families_by_id.get(proposal.family_id)
                    if family is None:
                        continue
                    cluster = HermeticCegarSynthesizer.synthesize_cluster(
                        proposal=proposal,
                        family=family,
                        compat_rules=compat_rules,
                        edges=edges,
                        cluster_index=idx,
                        subgrammars=subgrammars,
                    )
                    synthesized_clusters.append(cluster)
                    mutated_groups.add(cluster.cluster_id)
                    physics_proofs.append(
                        PhysicsProofWitness(
                            rule_or_formula_id=f"CEGAR:{cluster.family_id}:{cluster.cluster_id}",
                            constraint_domain=PhysicsConstraintDomain.PT_DERATING,
                            lhs_expression=f"cone_feasible({cluster.selected_model_code})",
                            lhs_value=Decimal("1") if cluster.safety_veto_passed else Decimal("0"),
                            comparator="==",
                            rhs_value=Decimal("1"),
                            satisfied=cluster.safety_veto_passed,
                            human_summary=(
                                f"Synthesized {cluster.selected_model_code} for {cluster.cluster_id}."
                            ),
                        )
                    )
                if synthesized_clusters:
                    working_v = working_v.bump_slot("v_bom")

            # Beat 4B: Technical Sourcing (v_sourcing) + Bounded Lyapunov Loop A check (c_fuel <= 2)
            sourcing_resolutions: list[GroupSourcingResolution] = []
            if self._vendor_sourcing_port is not None:
                _sourcing_agg, port_resolutions = (
                    await self._vendor_sourcing_port.resolve_technical_sourcing_async(
                        tenant_id=principal.tenant_id,
                        quote_case_uuid=command.quote_case_uuid,
                        revision_label=command.revision_label,
                        v_bom_basis=working_v.v_bom,
                        subvendor_offers=command.subvendor_offers,
                        loop_a_fuel_remaining=command.loop_a_fuel_remaining,
                    )
                )
                sourcing_resolutions.extend(port_resolutions)
                working_v = working_v.bump_slot("v_sourcing")
            elif synthesized_clusters:
                for cluster in synthesized_clusters:
                    res = TechnicalSourcingAndLeadTimeResolver.resolve_group_sourcing(
                        spec_group_id=cluster.cluster_id,
                        scope_disposition=LineScopeDisposition.IN_HOUSE_CATALOG,
                        material_lead_time_tier=LeadTimeTier.STD_2_4_WKS,
                        subvendor_offers=command.subvendor_offers,
                        buyer_max_delivery_weeks=command.buyer_max_delivery_weeks,
                        loop_a_fuel_remaining=command.loop_a_fuel_remaining,
                    )
                    sourcing_resolutions.append(res)
                working_v = working_v.bump_slot("v_sourcing")

            lyapunov_decision: LyapunovTransitionDecision | None = None
            loop_a_triggered = any(res.loop_a_directive is not None for res in sourcing_resolutions)
            if loop_a_triggered or command.prior_lyapunov_potential is not None:
                safety_veto_cnt = sum(1 for c in synthesized_clusters if not c.safety_veto_passed)
                sla_breach_cnt = sum(1 for r in sourcing_resolutions if r.loop_a_directive is not None)
                prior_pot = command.prior_lyapunov_potential or TechnicalLyapunovPotential(
                    unresolved_hard_safety_veto_count=safety_veto_cnt,
                    unresolved_statutory_or_cert_gap_count=0,
                    unresolved_missing_mandatory_fact_count=0,
                    open_world_escape_o_count=0,
                    lead_time_sla_breach_count=max(1, sla_breach_cnt) if loop_a_triggered else 0,
                    explicit_buyer_deviation_count=0,
                    weighted_preference_rank_sum=0,
                )
                candidate_pot = TechnicalLyapunovPotential(
                    unresolved_hard_safety_veto_count=prior_pot.unresolved_hard_safety_veto_count,
                    unresolved_statutory_or_cert_gap_count=prior_pot.unresolved_statutory_or_cert_gap_count,
                    unresolved_missing_mandatory_fact_count=prior_pot.unresolved_missing_mandatory_fact_count,
                    open_world_escape_o_count=prior_pot.open_world_escape_o_count,
                    lead_time_sla_breach_count=max(0, prior_pot.lead_time_sla_breach_count - 1),
                    explicit_buyer_deviation_count=prior_pot.explicit_buyer_deviation_count,
                    weighted_preference_rank_sum=(
                        max(0, prior_pot.weighted_preference_rank_sum - 1)
                        if prior_pot.lead_time_sla_breach_count == 0
                        else prior_pot.weighted_preference_rank_sum
                    ),
                )
                cand_sig = hashlib.sha256(
                    canonicalize_jcs_bytes(
                        {
                            "groups": [r.spec_group_id for r in sourcing_resolutions],
                            "revision_label": command.revision_label,
                            "v_sourcing": working_v.v_sourcing,
                        }
                    )
                ).hexdigest()
                lyapunov_decision = TechnicalLyapunovGovernor.evaluate_reentry_step(
                    loop_origin=TombstoneLoopOrigin.LOOP_A_SOURCING,
                    prior_potential=prior_pot,
                    candidate_potential=candidate_pot,
                    candidate_signature_sha256=cand_sig,
                    active_tombstone_signatures=command.active_tombstone_signatures,
                    c_fuel_remaining=command.loop_a_fuel_remaining,
                )
                summary_lines.append(
                    f"Evaluated Loop A Lyapunov governor (admitted={lyapunov_decision.admitted}, "
                    f"fuel_after={lyapunov_decision.c_fuel_remaining_after})."
                )

            # Beat 4C: Wall-1 Commercial Valuation (v_pricing)
            if self._commercial_valuation_port is not None:
                cluster_by_id = {c.cluster_id: c for c in synthesized_clusters}
                hook_inputs = tuple(
                    SpecGroupValuationHookInput(
                        spec_group_id=res.spec_group_id,
                        total_quantity=max(
                            1,
                            sum(r.quantity for r in cluster_by_id[res.spec_group_id].schedule_rows)
                            if res.spec_group_id in cluster_by_id
                            and cluster_by_id[res.spec_group_id].schedule_rows
                            else 1,
                        ),
                        pricing_key_bundle=V2ParametricPricingKeyBundle(
                            cluster_id=res.spec_group_id,
                            family_code=(
                                cluster_by_id[res.spec_group_id].family_id
                                if res.spec_group_id in cluster_by_id
                                else "UNBOUND"
                            ),
                            model_code=(
                                cluster_by_id[res.spec_group_id].selected_model_code
                                if res.spec_group_id in cluster_by_id
                                else res.spec_group_id
                            ),
                            base_unit_cost_key=f"BASE:{res.spec_group_id}",
                            per_100mm_rate_key=None,
                            material_multiplier_key=f"MAT:{res.sourcing_channel.value}",
                            governing_lead_time_tier=res.governing_lead_time_tier,
                        ),
                        pricing_hook_descriptors=(),
                        fabrication_cost_drivers=None,
                        non_coded_adder_hook_codes=res.mandatory_barrier_codes,
                    )
                    for res in sourcing_resolutions
                )
                await self._commercial_valuation_port.evaluate_commercial_scope_async(
                    tenant_id=principal.tenant_id,
                    quote_case_uuid=command.quote_case_uuid,
                    canonical_case_id=snap.external_case_ref,
                    revision_label=command.revision_label,
                    v_pricing=working_v.v_pricing + 1,
                    v_bom_basis=working_v.v_bom,
                    v_sourcing_basis=working_v.v_sourcing,
                    group_inputs=hook_inputs,
                )
                working_v = working_v.bump_slot("v_pricing")

            # Beat 4D: Terms policy (warranty, bill-to tax, local-agent suppression) + Clean-Room Critic (v_terms)
            terms_evaluated = False
            if command.warranty_policy_entries:
                selected_warranties = select_scope_tailored_warranty(
                    scope_dispositions=(LineScopeDisposition.IN_HOUSE_CATALOG,),
                    warranty_policy_entries=command.warranty_policy_entries,
                )
                summary_lines.append(
                    f"Selected {len(selected_warranties)} scope-tailored warranty clause(s)."
                )
                terms_evaluated = True
            if command.party_graph is not None and command.tax_routing_policy is not None:
                tax_det = route_bill_to_tax_regime(
                    party_graph=command.party_graph,
                    tax_policy=command.tax_routing_policy,
                )
                summary_lines.append(
                    f"Routed ORDERING_BILL_TO tax regime {tax_det.routed_regime_code}."
                )
                terms_evaluated = True
            suppress_agent = evaluate_local_agent_suppression(
                handoff_pointers=command.handoff_pointers
            )
            if suppress_agent:
                summary_lines.append("Activated anti-intermediary local agent footer suppression.")
                terms_evaluated = True

            critic_verdict: CleanRoomCriticVerdict | None = None
            if self._safety_critic_port is not None:
                critic_groups = tuple(
                    CleanRoomGroupSummary(
                        spec_group_id=cluster.cluster_id,
                        family_code=cluster.family_id,
                        selected_model_code=cluster.selected_model_code,
                        tag_numbers=tuple(row.tag_number for row in cluster.schedule_rows),
                        resolved_slot_pairs=tuple(
                            (sl.slot_id, sl.resolved_code_token or sl.display_value)
                            for sl in cluster.resolved_slots
                        ),
                        physics_proofs=tuple(physics_proofs),
                        evidence_citations=(),
                        governing_lead_time_tier=LeadTimeTier.STD_2_4_WKS.value,
                        country_of_origin_iso2=None,
                    )
                    for cluster in synthesized_clusters
                )
                critic_input = CleanRoomQuoteCriticInput(
                    tenant_id=principal.tenant_id,
                    quote_case_uuid=command.quote_case_uuid,
                    revision_label=command.revision_label,
                    pinned_epoch_sha256=snap.epoch_pin.pinned_epoch_sha256,
                    extractor_model_family_lineage=command.extractor_model_family_lineage,
                    admitted_artifact_labels=tuple(
                        env.classification.original_filename for env in command.intake_envelopes
                    ),
                    unscanned_or_low_conf_page_refs=(),
                    unmapped_buyer_note_snippets=(),
                    gtc_commercial_tray_summaries=tuple(
                        ptr.summary_text for ptr in command.handoff_pointers
                    ),
                    candidate_groups=critic_groups,
                )
                critic_verdict = await self._safety_critic_port.evaluate_clean_room_blind_spots_async(
                    critic_input
                )
                radar_items.extend(critic_verdict.radar_items)
                terms_evaluated = True

            if terms_evaluated:
                working_v = working_v.bump_slot("v_terms")

            tranche_settled = True
        finally:
            if leased_id is not None and self._finops_governor is not None:
                await self._finops_governor.settle_or_release_tranche_lease(
                    tenant_id=principal.tenant_id,
                    lease_id=leased_id,
                    settled=tranche_settled,
                )

        if not summary_lines:
            summary_lines.append(
                f"Executed deterministic 7-beat turn {command.expected_turn_seq + 1} "
                f"under BP_1 prefix {attention_frame.epoch_pin.bp1_prefix_sha256[:16]}."
            )

        # Beat 5: Receipt-compiled Glassbox envelope + > 56,320 B Claim-Check overflow
        requires_assist = bool(
            (critic_verdict is not None and critic_verdict.requires_engineer_red_hold)
            or (lyapunov_decision is not None and lyapunov_decision.escalate_to_pareto_assist)
            or any(c.requires_engineer_red_hold for c in synthesized_clusters)
        )
        next_status = (
            TurnExecutionStatus.AWAITING_ENGINEER_ASSIST
            if requires_assist
            else TurnExecutionStatus.READY_FOR_REVIEW
        )
        next_stage = (
            LifecycleStage.S4_TECHNICAL_SYNTHESIS_DRAFT
            if requires_assist
            else LifecycleStage.S7_ENGINEER_WORKBENCH_REVIEW
        )
        prior_env = snap.latest_glassbox_envelope
        prior_citations = prior_env.causal_citations if prior_env is not None else ()
        citation_receipts = tuple(
            VerifiedBuyerCitationReceipt(
                citation=cite,
                airlock_disposition_admitted=True,
                post_ocr_state_admitted=True,
                uses_redacted_chiral_projection=(cite.source_kind is EvidenceSourceKind.BUYER_ARTIFACT),
            )
            for cite in prior_citations
        )
        compiled_envelope = self._glassbox_compiler.compile_turn_envelope(
            quote_case_uuid=command.quote_case_uuid,
            revision_label=command.revision_label,
            turn_seq=command.expected_turn_seq + 1,
            v_live=working_v,
            turn_status=next_status,
            deterministic_summary_lines=tuple(summary_lines),
            citation_receipts=citation_receipts,
            physics_proofs=tuple(physics_proofs),
            applied_feedback_learnings=(
                prior_env.applied_feedback_learnings if prior_env is not None else ()
            ),
            what_agent_plans_next=(
                "Await engineer assist resolution on flagged items."
                if requires_assist
                else "Ready for engineer workbench review and S8 issuance."
            ),
            prioritized_human_actions=(
                prior_env.prioritized_human_actions if prior_env is not None else ()
            ),
            blind_spot_radar=tuple(radar_items),
        )

        envelope_bytes = _serialize_turn_envelope_bytes(compiled_envelope)
        envelope_sha256 = hashlib.sha256(envelope_bytes).hexdigest()
        claim_check_overflow: ClaimCheckOverflowReceipt | None = None
        if self._glassbox_compiler.requires_claim_check_overflow(len(envelope_bytes)):
            if self._blob_vault is None:
                raise RuntimeError("GLASSBOX_CLAIM_CHECK_OVERFLOW_REQUIRES_BLOB_VAULT")
            blob_key = build_turn_claim_check_blob_key(
                tenant_id=principal.tenant_id,
                quote_case_uuid=command.quote_case_uuid,
                compressed_sha256=envelope_sha256,
            )
            stored = await self._blob_vault.put_claim_check_blob(
                container_name=SANITIZED_VAULT_CONTAINER,
                content_bytes=envelope_bytes,
                content_type="application/json",
                blob_name_override=blob_key,
                tenant_id=principal.tenant_id,
            )
            claim_check_overflow = ClaimCheckOverflowReceipt(
                tenant_id=principal.tenant_id,
                quote_case_uuid=command.quote_case_uuid,
                container_name=SANITIZED_VAULT_CONTAINER,
                blob_key=stored.blob_name,
                compressed_sha256=stored.sha256_hex,
                uncompressed_byte_length=len(envelope_bytes),
                compressed_byte_length=stored.byte_length,
            )

        # Beat 6: Sign JCS turn envelope (+ optional 200-event Saga generation rollover)
        cognitive_pin_json = canonicalize_jcs_bytes(
            {
                "bp1_prefix_sha256": attention_frame.epoch_pin.bp1_prefix_sha256,
                "cognitive_prefix_epoch_sha256": attention_frame.epoch_pin.cognitive_prefix_epoch_sha256,
                "transitive_playbook_sha256": attention_frame.epoch_pin.transitive_playbook_sha256,
            }
        ).decode("utf-8")

        signable_turn_bytes = canonicalize_jcs_bytes(
            {
                "bp1_prefix_sha256": attention_frame.epoch_pin.bp1_prefix_sha256,
                "envelope_sha256": envelope_sha256,
                "expected_turn_seq": command.expected_turn_seq,
                "next_lifecycle_stage": next_stage.value,
                "next_v_live": list(working_v.as_tuple()),
                "prev_worm_chain_sha256": snap.latest_worm_chain_sha256,
                "quote_case_uuid": str(command.quote_case_uuid),
                "revision_label": command.revision_label,
                "tenant_id": str(principal.tenant_id),
            }
        )
        notary_key_id, _pub_hex, ed25519_sig_hex = self._worm_notary.sign_jcs_payload_raw(
            signable_turn_bytes
        )

        saga_generation = command.current_saga_generation
        event_archive_blob_uri: str | None = None
        event_archive_sha256: str | None = None
        outbox_event_type: str | None = "DEMAND_QUOTE_TURN_COMMITTED"
        outbox_payload_json: str | None = canonicalize_jcs_bytes(
            {
                "quote_case_uuid": str(command.quote_case_uuid),
                "revision_label": command.revision_label,
                "turn_seq": command.expected_turn_seq + 1,
                "v_live": list(working_v.as_tuple()),
            }
        ).decode("utf-8")

        if TechnicalLyapunovGovernor.should_trigger_generation_rollover(
            current_generation_event_count=command.current_generation_event_count,
            macro_pivot_requested=command.macro_pivot_requested,
        ):
            rollover_receipt: SagaGenerationRolloverReceipt = (
                TechnicalLyapunovGovernor.create_rollover_receipt(
                    tenant_id=principal.tenant_id,
                    quote_case_uuid=command.quote_case_uuid,
                    prior_generation=command.current_saga_generation,
                    closed_event_count=max(1, min(200, command.current_generation_event_count)),
                    event_archive_sha256=envelope_sha256,
                    state_snapshot_sha256=envelope_sha256,
                    prior_generation_chain_sha256=snap.latest_worm_chain_sha256,
                    last_processed_signal_seq=command.last_processed_signal_seq,
                    notary_ed25519_sig_hex=ed25519_sig_hex,
                )
            )
            saga_generation = rollover_receipt.next_generation
            event_archive_blob_uri = rollover_receipt.event_archive_blob_uri
            event_archive_sha256 = rollover_receipt.event_archive_sha256
            outbox_event_type = "SAGA_GENERATION_ROLLOVER_ARCHIVED"

        # Beat 7: Atomic 7-slot CAS commit
        updated_sub = UpdatedQuoteSubAggregates(
            next_v_live=working_v,
            next_turn_status=next_status,
            next_lifecycle_stage=next_stage,
            expected_preemption_epoch=snap.preemption_epoch,
            notary_key_id=notary_key_id,
            notary_ed25519_sig_hex=ed25519_sig_hex,
            mutated_spec_group_ids=tuple(sorted(mutated_groups)),
            sub_aggregate_digest_sha256=envelope_sha256,
            worm_entry_kind="COPILOT_TURN_COMMIT",
            proposer_auth_mode=principal.auth_scheme,
            expected_prev_worm_sha256=snap.latest_worm_chain_sha256,
            claim_check_overflow=claim_check_overflow,
            outbox_event_type=outbox_event_type,
            outbox_payload_jcs_json=outbox_payload_json,
            cognitive_frame_pin_jcs_json=cognitive_pin_json,
            saga_generation=saga_generation,
            event_archive_blob_uri=event_archive_blob_uri,
            event_archive_sha256=event_archive_sha256,
            last_processed_signal_seq=command.last_processed_signal_seq,
        )
        effective_idem_key = (
            command.idempotency_key.strip()
            if command.idempotency_key and command.idempotency_key.strip()
            else hashlib.sha256(
                f"turn:{command.quote_case_uuid}:{command.revision_label}:{command.expected_turn_seq}".encode(
                    "utf-8"
                )
            ).hexdigest()
        )
        committed_receipt = await self._case_repository.commit_copilot_turn_cas_async(
            tenant_id=tenant_id_vo,
            quote_case_uuid=command.quote_case_uuid,
            revision_label=command.revision_label,
            expected_v_live=command.expected_v_live,
            expected_turn_seq=command.expected_turn_seq,
            lease_token=command.lease_token,
            updated_sub_aggregates=updated_sub,
            glassbox_envelope=compiled_envelope,
            idempotency_key=effective_idem_key,
        )

        if committed_receipt.committed and self._triage_closure_port is not None:
            if working_v != command.expected_v_live:
                pins_after = await self._triage_closure_port.list_authority_pins_ro_async(
                    tenant_id=tenant_id_vo,
                    quote_case_uuid=command.quote_case_uuid,
                    revision_label=command.revision_label,
                )
                await self._triage_closure_port.invalidate_drifted_authority_pins_async(
                    tenant_id=tenant_id_vo,
                    quote_case_uuid=command.quote_case_uuid,
                    revision_label=command.revision_label,
                    current_premise_constraint_hash=pins_after.current_premise_constraint_hash,
                )
            has_unsatisfied_proof = any(not p.satisfied for p in physics_proofs)
            if requires_assist or radar_items or has_unsatisfied_proof:
                lead_family = (
                    synthesized_clusters[0].family_id
                    if synthesized_clusters
                    else (
                        command.cluster_proposals[0].family_id
                        if command.cluster_proposals
                        else "UNCLASSIFIED"
                    )
                )
                gap_summary = (
                    radar_items[0].headline
                    if radar_items
                    else f"Assist escalation on {command.revision_label} turn {committed_receipt.committed_turn_seq}"
                )
                gap_sig = hashlib.sha256(
                    f"k3-gap:{principal.tenant_id}:{lead_family}:{gap_summary[:160]}".encode("utf-8")
                ).hexdigest()
                await self._triage_closure_port.record_k3_gap_cluster_async(
                    record=K3GapClusterRecord(
                        gap_cluster_id=uuid4(),
                        tenant_id=principal.tenant_id,
                        quote_case_uuid=command.quote_case_uuid,
                        revision_label=command.revision_label,
                        family_code=lead_family,
                        gap_signature_sha256=gap_sig,
                        summary_text=gap_summary[:300],
                        occurrence_count=1,
                        recorded_at_utc=datetime.now(timezone.utc),
                    )
                )
        return committed_receipt

    async def read_turn_glassbox_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        quote_case_uuid: UUID,
        revision_label: str,
        if_none_match_etag: str | None = None,
        min_wal_lsn: str | None = None,
    ) -> EnrichedGlassboxReadView:
        """Read-only Glassbox projection with Weak-ETag 304 short-circuiting and causal WalLsn fencing."""
        if not principal.has_permission(SystemPermission.VIEW_WORKBENCH_AND_INVENTORY):
            raise PermissionError("GLASSBOX_READ_REQUIRES_VIEW_WORKBENCH_AND_INVENTORY")
        if min_wal_lsn is not None:
            WalLsn.parse(min_wal_lsn)

        tenant_id_vo = TenantId.from_any(principal.tenant_id)
        snap = await self._case_repository.load_case_for_turn_async(
            tenant_id=tenant_id_vo,
            quote_case_uuid=quote_case_uuid,
            revision_label=revision_label,
            min_wal_lsn=min_wal_lsn,
        )
        if snap is None:
            raise LookupError(f"QUOTE_CASE_REVISION_NOT_FOUND:{quote_case_uuid}:{revision_label}")

        strong_etag = IfMatchConcurrencyToken(
            expected_v_live=snap.v_live,
            expected_turn_seq=snap.turn_seq,
        ).to_http_etag()
        weak_etag = (
            f'W/"gb:{quote_case_uuid}:{revision_label}:t{snap.turn_seq}:'
            f'p{snap.preemption_epoch}:{snap.committed_wal_lsn}"'
        )
        if if_none_match_etag is not None and if_none_match_etag.strip() == weak_etag:
            return EnrichedGlassboxReadView(
                not_modified_304=True,
                weak_etag=weak_etag,
                strong_etag=strong_etag,
                committed_wal_lsn=snap.committed_wal_lsn,
                preemption_epoch=snap.preemption_epoch,
                lifecycle_stage=snap.lifecycle_stage,
                pace_mode=CopilotPaceMode.GUIDED_COPILOT,
                envelope=None,
                artifact_airlock_and_fingerprints=(),
            )

        projections: tuple[ArtifactAirlockAndFingerprintProjection, ...] = ()
        if self._read_projection_port is not None:
            projections = await self._read_projection_port.list_artifact_airlock_projections_ro_async(
                tenant_id=tenant_id_vo,
                quote_case_uuid=quote_case_uuid,
                revision_label=revision_label,
            )

        return EnrichedGlassboxReadView(
            not_modified_304=False,
            weak_etag=weak_etag,
            strong_etag=strong_etag,
            committed_wal_lsn=snap.committed_wal_lsn,
            preemption_epoch=snap.preemption_epoch,
            lifecycle_stage=snap.lifecycle_stage,
            pace_mode=CopilotPaceMode.GUIDED_COPILOT,
            envelope=snap.latest_glassbox_envelope,
            artifact_airlock_and_fingerprints=projections,
        )

    async def read_job_progress_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        quote_case_uuid: UUID,
        revision_label: str,
        since_seq: int,
        if_none_match_etag: str | None = None,
    ) -> tuple[int, str | None, bool, tuple[str, ...]]:
        """Read-only monotonic progress polling returning `(latest_seq, weak_etag, not_modified_304, events)`."""
        if not principal.has_permission(SystemPermission.VIEW_WORKBENCH_AND_INVENTORY):
            raise PermissionError("JOB_PROGRESS_READ_REQUIRES_VIEW_WORKBENCH_AND_INVENTORY")
        if isinstance(since_seq, bool) or not isinstance(since_seq, int) or since_seq < 0:
            raise ValueError("SINCE_SEQ_MUST_BE_NON_NEGATIVE_INT")

        tenant_id_vo = TenantId.from_any(principal.tenant_id)
        batch_id: UUID | None = None
        if self._read_projection_port is not None:
            batch_id = await self._read_projection_port.resolve_latest_batch_id_for_case_ro_async(
                tenant_id=tenant_id_vo,
                quote_case_uuid=quote_case_uuid,
                revision_label=revision_label,
            )
        if batch_id is not None and self._job_queue is not None:
            progress = await self._job_queue.query_batch_progress(
                principal.tenant_id,
                batch_id=batch_id,
                since_seq=since_seq,
                if_none_match=if_none_match_etag,
            )
            if progress is not None:
                event_lines = tuple(
                    f"{ev.seq_id}:{ev.event_kind}:{ev.message}"
                    for ev in progress.events
                )
                return (
                    progress.latest_event_seq,
                    progress.weak_etag,
                    progress.not_modified_304,
                    event_lines,
                )

        snap = await self._case_repository.load_case_for_turn_async(
            tenant_id=tenant_id_vo,
            quote_case_uuid=quote_case_uuid,
            revision_label=revision_label,
        )
        if snap is None:
            return (since_seq, f'W/"prog:{quote_case_uuid}:{revision_label}:{since_seq}"', False, ())

        latest_seq = max(since_seq, snap.turn_seq)
        weak_etag = f'W/"prog:{quote_case_uuid}:{revision_label}:{latest_seq}:{snap.committed_wal_lsn}"'
        if if_none_match_etag is not None and if_none_match_etag.strip() == weak_etag:
            return (latest_seq, weak_etag, True, ())
        events = (
            (f"{snap.turn_seq}:{snap.turn_exec_status.value}:{snap.lifecycle_stage.value}",)
            if snap.turn_seq > since_seq
            else ()
        )
        return (latest_seq, weak_etag, False, events)

    async def read_recall_radar_ro_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        window_days: int = 120,
        if_none_match_etag: str | None = None,
    ) -> RecallRadarSnapshot:
        """Read-only 120-day unconverted S8 Recall Radar projection with independent read audit."""
        if not principal.has_permission(SystemPermission.VIEW_WORKBENCH_AND_INVENTORY):
            raise PermissionError("RECALL_RADAR_REQUIRES_VIEW_WORKBENCH_AND_INVENTORY")
        if isinstance(window_days, bool) or not isinstance(window_days, int) or window_days < 1:
            raise ValueError("WINDOW_DAYS_MUST_BE_POSITIVE_INT")

        tenant_id_vo = TenantId.from_any(principal.tenant_id)
        today_utc = datetime.now(timezone.utc).date()
        candidates: tuple[RecallRadarCandidateRow, ...] = ()
        if self._read_projection_port is not None:
            candidates = await self._read_projection_port.list_recall_radar_candidates_ro_async(
                tenant_id=tenant_id_vo,
                window_days=window_days,
            )

        hits: list[RecallRadarHitRecord] = []
        for row in candidates:
            if not is_issued_s8_quote_in_recall_radar_window(
                issued_date=row.issued_date,
                valid_until_date=row.valid_until_date,
                evaluation_date=today_utc,
                already_converted_to_s10_po=row.already_converted_to_s10_po,
                max_lookback_days=window_days,
            ):
                continue
            hits.append(
                RecallRadarHitRecord(
                    quote_case_uuid=row.quote_case_uuid,
                    external_case_ref=row.external_case_ref,
                    revision_label=row.revision_label,
                    pinned_epoch_sha256=row.pinned_epoch_sha256,
                    revoked_at_utc=row.revoked_at_utc,
                    affected_spec_group_ids=row.affected_spec_group_ids,
                    days_since_issuance=max(0, (today_utc - row.issued_date).days),
                )
            )
        hits_tuple = tuple(hits)
        digest = hashlib.sha256(
            canonicalize_jcs_bytes(
                {
                    "hits": [
                        {
                            "quote_case_uuid": str(h.quote_case_uuid),
                            "revision_label": h.revision_label,
                            "pinned_epoch_sha256": h.pinned_epoch_sha256,
                        }
                        for h in hits_tuple
                    ],
                    "window_days": window_days,
                }
            )
        ).hexdigest()
        weak_etag = f'W/"recall:{window_days}:{digest[:16]}"'

        if self._read_audit_port is not None:
            await self._read_audit_port.append_read_audit_event_async(
                event=ReadAuditEventRecord(
                    event_id=uuid4(),
                    tenant_id=tenant_id_vo,
                    actor_oid=principal.entra_oid,
                    action_code="RECALL_RADAR_READ",
                    quote_case_uuid=None,
                    revision_label=None,
                    resource_digest_sha256=digest,
                )
            )

        if if_none_match_etag is not None and if_none_match_etag.strip() == weak_etag:
            return RecallRadarSnapshot(
                window_days=window_days,
                items=(),
                weak_etag=weak_etag,
                not_modified_304=True,
            )
        return RecallRadarSnapshot(
            window_days=window_days,
            items=hits_tuple,
            weak_etag=weak_etag,
            not_modified_304=False,
        )

    async def resolve_worm_export_stream_ro_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        quote_case_uuid: UUID,
        revision_label: str,
        artifact_kind: str,
        if_none_match_etag: str | None = None,
    ) -> WormExportStreamCoord:
        """Resolve immutable WORM export stream coordinates with mandatory 060 read-audit logging."""
        if not principal.has_permission(SystemPermission.VIEW_WORKBENCH_AND_INVENTORY):
            raise PermissionError("WORM_EXPORT_REQUIRES_VIEW_WORKBENCH_AND_INVENTORY")
        if self._proposal_issuance_repo is None:
            raise RuntimeError("PROPOSAL_ISSUANCE_REPOSITORY_PORT_REQUIRED")

        tenant_id_vo = TenantId.from_any(principal.tenant_id)
        record = await self._proposal_issuance_repo.get_latest_rendered_proposal(
            tenant_id=principal.tenant_id,
            quote_case_uuid=quote_case_uuid,
            revision_label=revision_label,
        )
        if record is None:
            raise LookupError(f"RENDERED_PROPOSAL_NOT_FOUND:{quote_case_uuid}:{revision_label}")

        blob_uri, sha256_hex, content_type, filename, audit_action_code = _select_export_artifact_fields(
            record, artifact_kind
        )
        container_name, blob_key = _parse_worm_blob_uri(blob_uri)
        if container_name != DEMAND_WORM_OFFERS_CONTAINER:
            raise PermissionError(f"WORM_EXPORT_INVALID_CONTAINER:{container_name}")
        if not blob_key.lower().startswith(f"{str(principal.tenant_id).lower()}/"):
            raise PermissionError("WORM_EXPORT_CROSS_TENANT_BLOB_FORBIDDEN")

        strong_etag = f'"{sha256_hex}"'
        not_modified = if_none_match_etag is not None and if_none_match_etag.strip() == strong_etag

        if self._read_audit_port is not None:
            await self._read_audit_port.append_read_audit_event_async(
                event=ReadAuditEventRecord(
                    event_id=uuid4(),
                    tenant_id=tenant_id_vo,
                    actor_oid=principal.entra_oid,
                    action_code=audit_action_code,
                    quote_case_uuid=quote_case_uuid,
                    revision_label=revision_label,
                    resource_digest_sha256=sha256_hex,
                )
            )

        return WormExportStreamCoord(
            artifact_kind=artifact_kind.strip().upper(),
            read_audit_action_code=audit_action_code,
            container_name=container_name,
            blob_key=blob_key,
            content_type=content_type,
            filename=filename,
            sha256=sha256_hex,
            etag=strong_etag,
            not_modified_304=not_modified,
        )


class QuotationCopilotUseCase(QuotationCopilotDrivingPort, DemandProgressAndReplayDrivingPort):
    """Canonical 44-route inbound Driving Port façade composing all modular Demand quotation use cases."""

    def __init__(
        self,
        *,
        admit_use_case: AdmitBuyerPacketUseCase,
        turn_executor: ExecuteCopilotTurnUseCase,
        assist_use_case: ResolveEngineerAssistUseCase,
        fork_use_case: ForkQuoteRevisionUseCase,
        issuance_use_case: IssueFrozenQuoteUseCase,
        replay_use_case: VerifyOfflineReplayUseCase,
        triage_closure_port: DemandTriageAndReleaseClosurePort | None = None,
        sync_daemon_port: PlatformSyncDaemonPort | None = None,
        ops_routing_budget_port: PlatformOpsRoutingAndBudgetPort | None = None,
        proposal_issuance_repo: ProposalIssuanceRepositoryPort | None = None,
        worm_notary_port: GovernanceWormNotaryPort | None = None,
        blob_vault_port: CatalogBlobVaultPort | None = None,
        chiral_redaction_port: ChiralWorkbookRedactionPort | None = None,
        airlock_port: AsyncDocumentIntakeAirlockPort | None = None,
        read_audit_port: ReadAuditEventPort | None = None,
        job_queue_port: PlatformFencedJobQueuePort | None = None,
        default_airlock_policy: AirlockPolicyConfig | None = None,
    ) -> None:
        self._admit = admit_use_case
        self._turn = turn_executor
        self._assist = assist_use_case
        self._fork = fork_use_case
        self._issuance = issuance_use_case
        self._replay = replay_use_case
        self._triage_closure_port = triage_closure_port
        self._sync_daemon_port = sync_daemon_port
        self._ops_routing_budget_port = ops_routing_budget_port
        self._proposal_issuance_repo = proposal_issuance_repo
        self._worm_notary_port = worm_notary_port
        self._blob_vault_port = blob_vault_port
        self._chiral_redaction_port = chiral_redaction_port
        self._airlock_port = airlock_port
        self._read_audit_port = read_audit_port
        self._job_queue_port = job_queue_port
        self._default_airlock_policy = default_airlock_policy

    async def execute_copilot_turn_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        command: CopilotTurnExecutionCommand,
    ) -> CommittedTurnReceipt:
        """Delegate internal 7-beat worker turn execution to `ExecuteCopilotTurnUseCase`."""
        return await self._turn.run_copilot_turn_async(principal=principal, command=command)

    async def create_or_import_case_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        command: CreateQuoteCaseCommand,
    ) -> QuoteCaseHeadView:
        return await self._admit.create_or_import_case_async(
            principal=principal,
            command=command,
        )

    async def list_quote_cases_ro_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        limit: int = 50,
        offset: int = 0,
        min_wal_lsn: str | None = None,
        if_none_match_etag: str | None = None,
    ) -> QuoteCaseListPage:
        return await self._admit.list_quote_cases_ro_async(
            principal=principal,
            limit=limit,
            offset=offset,
            min_wal_lsn=min_wal_lsn,
            if_none_match_etag=if_none_match_etag,
        )

    async def check_artifact_hashes_ro_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        quote_case_uuid: UUID,
        revision_label: str,
        candidates: tuple[DemandArtifactPreflightCandidate, ...],
    ) -> tuple[DemandArtifactPreflightDecision, ...]:
        return await self._admit.check_artifact_hashes_ro_async(
            principal=principal,
            quote_case_uuid=quote_case_uuid,
            revision_label=revision_label,
            candidates=candidates,
        )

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
    ) -> UploadedArtifactDescriptor:
        return await self._admit.stage_quarantine_artifact_stream_async(
            principal=principal,
            quote_case_uuid=quote_case_uuid,
            revision_label=revision_label,
            expected_sha256=expected_sha256,
            normalized_relative_path=normalized_relative_path,
            original_filename=original_filename,
            declared_mime_type=declared_mime_type,
            raw_bytes=raw_bytes,
        )

    async def admit_buyer_packet_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        quote_case_uuid: UUID,
        revision_label: str,
        uploaded_artifacts: tuple[UploadedArtifactDescriptor, ...],
        upload_session_id: UUID | None = None,
        is_buyer_rfi_trickle_reply: bool = False,
    ) -> PacketAdmissionReceipt:
        return await self._admit.admit_buyer_packet_async(
            principal=principal,
            quote_case_uuid=quote_case_uuid,
            revision_label=revision_label,
            uploaded_artifacts=uploaded_artifacts,
            upload_session_id=upload_session_id,
            is_buyer_rfi_trickle_reply=is_buyer_rfi_trickle_reply,
        )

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
    ) -> QuarantineSasMintReceipt:
        return await self._admit.mint_quarantine_sas_async(
            principal=principal,
            quote_case_uuid=quote_case_uuid,
            revision_label=revision_label,
            client_sha256=client_sha256,
            original_filename=original_filename,
            normalized_relative_path=normalized_relative_path,
            declared_mime_type=declared_mime_type,
            declared_byte_size=declared_byte_size,
        )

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
    ) -> ArtifactOpticalManifestRecord:
        return await self._admit.read_artifact_pages_manifest_ro_async(
            principal=principal,
            quote_case_uuid=quote_case_uuid,
            revision_label=revision_label,
            artifact_id=artifact_id,
            sub_span_ref=sub_span_ref,
            focus_page=focus_page,
            progressive=progressive,
            include_all_page_anchors=include_all_page_anchors,
            if_none_match_etag=if_none_match_etag,
        )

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
    ) -> SinglePageOpticalAnchorsRecord:
        return await self._admit.read_artifact_page_anchors_ro_async(
            principal=principal,
            quote_case_uuid=quote_case_uuid,
            revision_label=revision_label,
            artifact_id=artifact_id,
            page_no=page_no,
            hydrate_sidecar=hydrate_sidecar,
            sub_span_ref=sub_span_ref,
            if_none_match_etag=if_none_match_etag,
        )

    async def resolve_authorized_page_png_blob_ro_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        unit_sha256: str,
        if_none_match_etag: str | None = None,
    ) -> AuthorizedPagePngBlobCoord:
        return await self._admit.resolve_authorized_page_png_blob_ro_async(
            principal=principal,
            unit_sha256=unit_sha256,
            if_none_match_etag=if_none_match_etag,
        )

    async def read_turn_glassbox_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        quote_case_uuid: UUID,
        revision_label: str,
        if_none_match_etag: str | None = None,
        min_wal_lsn: str | None = None,
    ) -> EnrichedGlassboxReadView:
        return await self._turn.read_turn_glassbox_async(
            principal=principal,
            quote_case_uuid=quote_case_uuid,
            revision_label=revision_label,
            if_none_match_etag=if_none_match_etag,
            min_wal_lsn=min_wal_lsn,
        )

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
    ) -> CommittedTurnReceipt:
        return await self._assist.submit_engineer_turn_action_async(
            principal=principal,
            quote_case_uuid=quote_case_uuid,
            revision_label=revision_label,
            expected_v_live=expected_v_live,
            expected_turn_seq=expected_turn_seq,
            action_command=action_command,
            idempotency_key=idempotency_key,
            expected_preemption_epoch=expected_preemption_epoch,
            target_spec_group_ids=target_spec_group_ids,
            amber_selection_mark_id=amber_selection_mark_id,
            amber_selection_state=amber_selection_state,
        )

    async def fork_quote_revision_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        quote_case_uuid: UUID,
        source_revision_label: str,
        expected_v_live: CompositeVersionVector,
        addendum_artifacts: tuple[UploadedArtifactDescriptor, ...],
        fork_rationale: str = "",
    ) -> RevisionForkReceipt:
        return await self._fork.fork_quote_revision_async(
            principal=principal,
            quote_case_uuid=quote_case_uuid,
            source_revision_label=source_revision_label,
            expected_v_live=expected_v_live,
            addendum_artifacts=addendum_artifacts,
            fork_rationale=fork_rationale,
        )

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
    ) -> FrozenQuoteIssuanceReceipt:
        return await self._issuance.issue_frozen_quote_async(
            principal=principal,
            quote_case_uuid=quote_case_uuid,
            revision_label=revision_label,
            expected_v_live=expected_v_live,
            expected_turn_seq=expected_turn_seq,
            client_view_lsn=client_view_lsn,
            approval_pins=approval_pins,
            idempotency_key=idempotency_key,
            expected_preemption_epoch=expected_preemption_epoch,
            countersigner_attestation=countersigner_attestation,
        )

    async def resolve_worm_export_stream_ro_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        quote_case_uuid: UUID,
        revision_label: str,
        artifact_kind: str,
        if_none_match_etag: str | None = None,
    ) -> WormExportStreamCoord:
        return await self._turn.resolve_worm_export_stream_ro_async(
            principal=principal,
            quote_case_uuid=quote_case_uuid,
            revision_label=revision_label,
            artifact_kind=artifact_kind,
            if_none_match_etag=if_none_match_etag,
        )

    async def read_recall_radar_ro_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        window_days: int = 120,
        if_none_match_etag: str | None = None,
    ) -> RecallRadarSnapshot:
        return await self._turn.read_recall_radar_ro_async(
            principal=principal,
            window_days=window_days,
            if_none_match_etag=if_none_match_etag,
        )

    async def override_artifact_misfile_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        quote_case_uuid: UUID,
        revision_label: str,
        artifact_id: UUID,
        target_disposition: AirlockDisposition,
        justification_note: str,
    ) -> ArtifactMisfileOverrideReceipt:
        return await self._admit.override_artifact_misfile_async(
            principal=principal,
            quote_case_uuid=quote_case_uuid,
            revision_label=revision_label,
            artifact_id=artifact_id,
            target_disposition=target_disposition,
            justification_note=justification_note,
        )

    async def approve_ocr_raster_overflow_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        quote_case_uuid: UUID,
        artifact_id: UUID,
        approved_page_indices: tuple[int, ...],
        estimated_micro_inr: int,
    ) -> RasterOverflowApprovalReceipt:
        return await self._admit.approve_ocr_raster_overflow_async(
            principal=principal,
            quote_case_uuid=quote_case_uuid,
            artifact_id=artifact_id,
            approved_page_indices=approved_page_indices,
            estimated_micro_inr=estimated_micro_inr,
        )

    async def read_job_progress_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        quote_case_uuid: UUID,
        revision_label: str,
        since_seq: int,
        if_none_match_etag: str | None = None,
    ) -> tuple[int, str | None, bool, tuple[str, ...]]:
        return await self._turn.read_job_progress_async(
            principal=principal,
            quote_case_uuid=quote_case_uuid,
            revision_label=revision_label,
            since_seq=since_seq,
            if_none_match_etag=if_none_match_etag,
        )

    async def reconcile_won_po_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        quote_case_uuid: UUID,
        revision_label: str,
        expected_v_live: CompositeVersionVector,
        po_reference_no: str,
        po_artifact_ids: tuple[UUID, ...],
    ) -> PoReconciliationHyperedgeResult:
        return await self._issuance.reconcile_won_po_async(
            principal=principal,
            quote_case_uuid=quote_case_uuid,
            revision_label=revision_label,
            expected_v_live=expected_v_live,
            po_reference_no=po_reference_no,
            po_artifact_ids=po_artifact_ids,
        )

    async def verify_offline_replay_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        quote_case_uuid: UUID,
        revision_label: str,
    ) -> OfflineReplayVerificationReport:
        return await self._replay.verify_offline_replay_async(
            principal=principal,
            quote_case_uuid=quote_case_uuid,
            revision_label=revision_label,
        )

    def _require_triage_closure_port(self) -> DemandTriageAndReleaseClosurePort:
        if self._triage_closure_port is None:
            raise RuntimeError("DEMAND_TRIAGE_AND_RELEASE_CLOSURE_PORT_REQUIRED")
        return self._triage_closure_port

    @staticmethod
    def _require_human_or_worker_author(principal: AuthenticatedPrincipal) -> None:
        if principal.is_app_only_daemon:
            raise PermissionError("DAEMON_FORBIDDEN_ON_HUMAN_QUOTING_ROUTE")
        if not principal.has_permission(SystemPermission.AUTHOR_AND_REVIEW_QUOTATIONS):
            raise PermissionError("AUTHOR_AND_REVIEW_QUOTATIONS_REQUIRED")

    @staticmethod
    def _require_daemon_principal(principal: AuthenticatedPrincipal) -> None:
        if not principal.is_app_only_daemon:
            raise PermissionError("APP_ONLY_DAEMON_PRINCIPAL_REQUIRED")
        if not principal.has_permission(SystemPermission.DAEMON_INGEST_DEMAND_PACKET):
            raise PermissionError("DAEMON_INGEST_DEMAND_PACKET_PERMISSION_REQUIRED")

    @staticmethod
    def _require_step_up_window(principal: AuthenticatedPrincipal) -> None:
        if (
            isinstance(principal.auth_age_seconds, bool)
            or principal.auth_age_seconds < 0
            or principal.auth_age_seconds > MAX_SAFETY_SIGN_AUTH_AGE_SECONDS
        ):
            raise StepUpReauthRequiredError("STEP_UP_AUTH_AGE_EXCEEDED_900S")

    async def assign_case_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        quote_case_uuid: UUID,
        assignee_entra_oid: UUID | None = None,
        expected_assignment_version: int = 0,
        reason_note: str = "",
    ) -> CaseAssignmentReceipt:
        self._require_human_or_worker_author(principal)
        triage = self._require_triage_closure_port()
        return await triage.assign_case_cas_async(
            tenant_id=TenantId.from_any(principal.tenant_id),
            quote_case_uuid=quote_case_uuid,
            assignee_entra_oid=(assignee_entra_oid or principal.entra_oid),
            expected_assignment_version=expected_assignment_version,
            actor_oid=principal.entra_oid,
            reason_note=reason_note,
        )

    async def escalate_case_priority_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        quote_case_uuid: UUID,
        priority_tier: str,
        expected_assignment_version: int = 0,
        justification_note: str = "",
    ) -> CasePriorityReceipt:
        self._require_human_or_worker_author(principal)
        if priority_tier == "P0_URGENT_MANUAL" and len(justification_note.strip()) < 5:
            raise ValueError("P0_MANUAL_PRIORITY_REQUIRES_AUDITED_JUSTIFICATION")
        triage = self._require_triage_closure_port()
        return await triage.escalate_case_priority_cas_async(
            tenant_id=TenantId.from_any(principal.tenant_id),
            quote_case_uuid=quote_case_uuid,
            priority_tier=priority_tier,
            expected_assignment_version=expected_assignment_version,
            actor_oid=principal.entra_oid,
            justification_note=justification_note,
        )

    async def create_call_note_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        quote_case_uuid: UUID,
        note_text: str,
        caller_channel: str = "PHONE",
    ) -> CallNoteRecord:
        if principal.is_app_only_daemon:
            raise PermissionError("DAEMON_FORBIDDEN_ON_HUMAN_QUOTING_ROUTE")
        if not (
            principal.has_permission(SystemPermission.AUTHOR_AND_REVIEW_QUOTATIONS)
            or principal.has_permission(SystemPermission.VIEW_WORKBENCH_AND_INVENTORY)
        ):
            raise PermissionError("CALL_NOTE_CREATE_PERMISSION_REQUIRED")
        triage = self._require_triage_closure_port()
        return await triage.append_call_note_async(
            tenant_id=TenantId.from_any(principal.tenant_id),
            quote_case_uuid=quote_case_uuid,
            author_entra_oid=principal.entra_oid,
            author_display_name=principal.display_name,
            caller_channel=caller_channel,
            note_text=note_text,
        )

    async def list_call_notes_ro_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        quote_case_uuid: UUID,
    ) -> tuple[CallNoteRecord, ...]:
        if not (
            principal.has_permission(SystemPermission.AUTHOR_AND_REVIEW_QUOTATIONS)
            or principal.has_permission(SystemPermission.VIEW_WORKBENCH_AND_INVENTORY)
        ):
            raise PermissionError("CALL_NOTE_READ_PERMISSION_REQUIRED")
        triage = self._require_triage_closure_port()
        return await triage.list_call_notes_ro_async(
            tenant_id=TenantId.from_any(principal.tenant_id),
            quote_case_uuid=quote_case_uuid,
        )

    async def _check_daemon_registration_and_rate_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        file_count_delta: int,
    ) -> UUID | None:
        if self._sync_daemon_port is None:
            return None
        daemon_rec = await self._sync_daemon_port.get_daemon_by_service_principal_ro_async(
            tenant_id=principal.tenant_id,
            entra_service_principal_oid=principal.entra_oid,
            daemon_mode=SyncDaemonMode.DEMAND_INTAKE,
        )
        if daemon_rec is None:
            return None
        if daemon_rec.status is not SyncDaemonStatus.ACTIVE:
            raise PermissionError(f"DEMAND_SYNC_DAEMON_NOT_ACTIVE:{daemon_rec.status.value}")
        if file_count_delta > 0:
            rate = await self._sync_daemon_port.check_and_increment_daemon_rate_bucket_async(
                tenant_id=principal.tenant_id,
                daemon_id=daemon_rec.daemon_id,
                file_count_delta=file_count_delta,
            )
            if not rate.allowed:
                raise RuntimeError(f"DAEMON_RATE_LIMIT_EXCEEDED:retry_after={rate.retry_after_seconds}")
        return daemon_rec.daemon_id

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
    ) -> DaemonIngestPreflightReceipt:
        _ = first_mail_received_at_utc
        self._require_daemon_principal(principal)
        clean_idem = packet_idempotency_key.strip()
        if not clean_idem:
            raise ValueError("PACKET_IDEMPOTENCY_KEY_REQUIRED")
        await self._check_daemon_registration_and_rate_async(
            principal=principal,
            file_count_delta=len(files),
        )
        ext_ref = (
            external_case_ref.strip()
            if external_case_ref is not None and external_case_ref.strip()
            else f"DAEMON-{clean_idem[:24]}"
        )
        head = await self._admit.create_or_import_case_async(
            principal=principal,
            command=CreateQuoteCaseCommand(
                external_case_ref=ext_ref,
                enquiry_title=(enquiry_title.strip() or "Daemon Ingested Enquiry"),
                customer_name_display=(customer_name_display.strip() or "Unverified Sender"),
            ),
        )
        active_rev = head.revision_label
        is_past_initial_intake = False
        if self._triage_closure_port is not None:
            revs_snap = await self._triage_closure_port.list_case_revisions_ro_async(
                tenant_id=TenantId.from_any(principal.tenant_id),
                quote_case_uuid=head.quote_case_uuid,
            )
            active_rev = revs_snap.latest_revision_label
            if revs_snap.revisions:
                is_past_initial_intake = (
                    revs_snap.revisions[-1].lifecycle_stage is not LifecycleStage.S1_ENQUIRY_INGESTED
                )
        candidates = tuple(
            DemandArtifactPreflightCandidate(
                client_sha256=f.client_sha256,
                normalized_relative_path=f.normalized_relative_path,
                byte_size=f.declared_byte_size,
                declared_mime_type=f.declared_mime_type,
            )
            for f in files
        )
        decisions = await self._admit.check_artifact_hashes_ro_async(
            principal=principal,
            quote_case_uuid=head.quote_case_uuid,
            revision_label=active_rev,
            candidates=candidates,
        )
        skipped: list[str] = []
        required: list[str] = []
        for f_cand, dec in zip(files, decisions, strict=True):
            if dec.disposition is DemandPreflightDisposition.UPLOAD_REQUIRED:
                required.append(dec.client_sha256)
                if is_past_initial_intake and self._triage_closure_port is not None:
                    await self._triage_closure_port.stage_incoming_addendum_async(
                        tenant_id=TenantId.from_any(principal.tenant_id),
                        quote_case_uuid=head.quote_case_uuid,
                        source_filename=f_cand.original_filename,
                        sha256=dec.client_sha256,
                        quarantine_blob_uri=None,
                    )
            else:
                skipped.append(dec.client_sha256)
        return DaemonIngestPreflightReceipt(
            packet_idempotency_key=clean_idem,
            quote_case_uuid=head.quote_case_uuid,
            external_case_ref=head.external_case_ref,
            revision_label=active_rev,
            skipped_sha256s=tuple(skipped),
            required_upload_sha256s=tuple(required),
        )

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
    ) -> QuarantineSasMintReceipt:
        self._require_daemon_principal(principal)
        await self._check_daemon_registration_and_rate_async(
            principal=principal,
            file_count_delta=0,
        )
        return await self._admit.mint_quarantine_sas_async(
            principal=principal,
            quote_case_uuid=quote_case_uuid,
            revision_label=revision_label,
            client_sha256=client_sha256,
            original_filename=original_filename,
            normalized_relative_path=normalized_relative_path,
            declared_mime_type=declared_mime_type,
            declared_byte_size=declared_byte_size,
        )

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
    ) -> DaemonStreamIngestReceipt:
        self._require_daemon_principal(principal)
        daemon_id = await self._check_daemon_registration_and_rate_async(
            principal=principal,
            file_count_delta=0,
        )
        staged = await self._admit.stage_quarantine_artifact_stream_async(
            principal=principal,
            quote_case_uuid=quote_case_uuid,
            revision_label=revision_label,
            expected_sha256=expected_sha256,
            normalized_relative_path=normalized_relative_path,
            original_filename=original_filename,
            declared_mime_type=declared_mime_type,
            raw_bytes=raw_bytes,
        )
        admitted = await self._admit.admit_buyer_packet_async(
            principal=principal,
            quote_case_uuid=quote_case_uuid,
            revision_label=revision_label,
            uploaded_artifacts=(staged,),
            upload_session_id=staged.upload_id,
            is_buyer_rfi_trickle_reply=False,
        )
        if daemon_id is not None and self._sync_daemon_port is not None:
            await self._sync_daemon_port.record_daemon_heartbeat_and_run_async(
                tenant_id=principal.tenant_id,
                daemon_id=daemon_id,
                files_scanned=1,
                files_uploaded=admitted.admitted_count,
                files_quarantined=admitted.quarantined_count,
                error_count=0,
                run_status="SUCCEEDED",
                detail_json=canonicalize_jcs_bytes(
                    {
                        "quote_case_uuid": str(quote_case_uuid),
                        "revision_label": revision_label,
                        "upload_session_id": str(staged.upload_id),
                    }
                ).decode("utf-8"),
            )
        return DaemonStreamIngestReceipt(
            quote_case_uuid=quote_case_uuid,
            revision_label=revision_label,
            upload_session_id=staged.upload_id,
            verified_sha256=staged.sha256,
            verified_byte_size=staged.declared_byte_size,
            accepted_at_utc=datetime.now(timezone.utc),
        )

    async def daemon_commit_packet_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        quote_case_uuid: UUID,
        revision_label: str,
        upload_session_id: UUID,
        expected_sha256: str,
        packet_idempotency_key: str,
    ) -> DaemonSasCommitReceipt:
        self._require_daemon_principal(principal)
        daemon_id = await self._check_daemon_registration_and_rate_async(
            principal=principal,
            file_count_delta=0,
        )
        clean_sha = expected_sha256.strip().lower()
        staging_key = f"staging/{str(principal.tenant_id).lower()}/{upload_session_id}-{clean_sha}.bin"
        verified_bytes = 1
        if self._blob_vault_port is not None:
            try:
                blob_raw = await self._blob_vault_port.get_claim_check_bytes(
                    container_name=_QUARANTINE_VAULT_CONTAINER,
                    blob_name=staging_key,
                    tenant_id=principal.tenant_id,
                )
                actual_sha = hashlib.sha256(blob_raw).hexdigest()
                if actual_sha != clean_sha:
                    raise ValueError("DAEMON_SAS_COMMIT_SHA256_MISMATCH")
                verified_bytes = max(1, len(blob_raw))
            except (KeyError, LookupError, FileNotFoundError):
                verified_bytes = 1
        descriptor = UploadedArtifactDescriptor(
            upload_id=upload_session_id,
            original_filename=f"daemon-session-{upload_session_id}.bin",
            normalized_relative_path=f"daemon/{upload_session_id}.bin",
            declared_mime_type="application/octet-stream",
            declared_byte_size=verified_bytes,
            sha256=clean_sha,
            quarantine_blob_uri=f"blob://{_QUARANTINE_VAULT_CONTAINER}/{staging_key}",
        )
        admission = await self._admit.admit_buyer_packet_async(
            principal=principal,
            quote_case_uuid=quote_case_uuid,
            revision_label=revision_label,
            uploaded_artifacts=(descriptor,),
            upload_session_id=upload_session_id,
            is_buyer_rfi_trickle_reply=False,
        )
        parked_pre_e0 = admission.admitted_count > 0 and admission.enqueued_job_id is None
        if daemon_id is not None and self._sync_daemon_port is not None:
            await self._sync_daemon_port.record_daemon_heartbeat_and_run_async(
                tenant_id=principal.tenant_id,
                daemon_id=daemon_id,
                files_scanned=1,
                files_uploaded=admission.admitted_count,
                files_quarantined=admission.quarantined_count,
                error_count=0,
                run_status="SUCCEEDED",
                detail_json=canonicalize_jcs_bytes(
                    {
                        "packet_idempotency_key": packet_idempotency_key.strip(),
                        "parked_pre_e0": parked_pre_e0,
                        "quote_case_uuid": str(quote_case_uuid),
                        "upload_session_id": str(upload_session_id),
                    }
                ).decode("utf-8"),
            )
        return DaemonSasCommitReceipt(
            quote_case_uuid=quote_case_uuid,
            revision_label=revision_label,
            upload_session_id=upload_session_id,
            verified_sha256=clean_sha,
            parked_pre_e0=parked_pre_e0,
            enqueued_job_id=admission.enqueued_job_id,
            committed_at_utc=datetime.now(timezone.utc),
        )

    async def list_staged_addenda_ro_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        quote_case_uuid: UUID,
    ) -> tuple[IncomingAddendumItemRecord, ...]:
        if not principal.has_permission(SystemPermission.VIEW_WORKBENCH_AND_INVENTORY):
            raise PermissionError("VIEW_WORKBENCH_AND_INVENTORY_REQUIRED")
        triage = self._require_triage_closure_port()
        return await triage.list_staged_addenda_ro_async(
            tenant_id=TenantId.from_any(principal.tenant_id),
            quote_case_uuid=quote_case_uuid,
        )

    async def resolve_staged_addendum_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        quote_case_uuid: UUID,
        addendum_id: UUID,
        resolution_action: Literal["APPLY_PRE_S8", "FORK_POST_S8", "DISMISS"],
        rationale_note: str = "",
    ) -> ResolveAddendumReceipt:
        self._require_human_or_worker_author(principal)
        triage = self._require_triage_closure_port()
        revs_snap = await triage.list_case_revisions_ro_async(
            tenant_id=TenantId.from_any(principal.tenant_id),
            quote_case_uuid=quote_case_uuid,
        )
        src_rev = revs_snap.latest_revision_label
        if resolution_action == "FORK_POST_S8":
            target_rev = (
                f"R{int(src_rev[1:]) + 1}"
                if src_rev.startswith("R") and src_rev[1:].isdigit()
                else f"{src_rev}.1"
            )
        else:
            target_rev = src_rev
        return await triage.resolve_staged_addendum_async(
            tenant_id=TenantId.from_any(principal.tenant_id),
            quote_case_uuid=quote_case_uuid,
            addendum_id=addendum_id,
            resolution_action=resolution_action,
            target_revision_label=target_rev,
            actor_oid=principal.entra_oid,
            rationale_note=rationale_note,
        )

    async def rescue_intake_artifact_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        quote_case_uuid: UUID,
        revision_label: str,
        artifact_id: UUID,
        rescue_action: Literal["RETRY_OCR", "REPLACE_CLEAN_COPY", "MARK_NON_BLOCKING_COVER"],
        rationale_note: str = "",
    ) -> ArtifactRescueReceipt:
        self._require_human_or_worker_author(principal)
        triage = self._require_triage_closure_port()
        return await triage.rescue_intake_artifact_async(
            tenant_id=TenantId.from_any(principal.tenant_id),
            quote_case_uuid=quote_case_uuid,
            revision_label=revision_label,
            artifact_id=artifact_id,
            rescue_action=rescue_action,
            actor_oid=principal.entra_oid,
            rationale_note=rationale_note,
        )

    async def select_artifact_toc_pages_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        quote_case_uuid: UUID,
        revision_label: str,
        artifact_id: UUID,
        selected_pages: tuple[int, ...],
    ) -> TocPageRangeReceipt:
        self._require_human_or_worker_author(principal)
        triage = self._require_triage_closure_port()
        return await triage.select_artifact_toc_pages_async(
            tenant_id=TenantId.from_any(principal.tenant_id),
            quote_case_uuid=quote_case_uuid,
            revision_label=revision_label,
            artifact_id=artifact_id,
            selected_pages=selected_pages,
            actor_oid=principal.entra_oid,
        )

    async def set_engineer_availability_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        is_available: bool,
        ooo_note: str = "",
    ) -> EngineerAvailabilityReceipt:
        self._require_human_or_worker_author(principal)
        triage = self._require_triage_closure_port()
        return await triage.set_engineer_availability_async(
            tenant_id=TenantId.from_any(principal.tenant_id),
            engineer_entra_oid=principal.entra_oid,
            engineer_display_name=principal.display_name,
            is_available=is_available,
            ooo_note=ooo_note,
        )

    async def escalate_case_to_senior_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        quote_case_uuid: UUID,
        reason_text: str,
        target_senior_oid: UUID | None = None,
        active_artifact_id: UUID | None = None,
        active_page_number: int | None = None,
    ) -> EscalateCaseReceipt:
        self._require_human_or_worker_author(principal)
        triage = self._require_triage_closure_port()
        return await triage.escalate_case_to_senior_async(
            tenant_id=TenantId.from_any(principal.tenant_id),
            quote_case_uuid=quote_case_uuid,
            escalated_by_oid=principal.entra_oid,
            reason_text=reason_text,
            target_senior_oid=target_senior_oid,
            active_artifact_id=active_artifact_id,
            active_page_number=active_page_number,
        )

    async def bulk_triage_cases_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        case_uuids: tuple[UUID, ...],
        action: Literal["CLAIM", "REASSIGN", "PARK_P3"],
        target_assignee_oid: UUID | None = None,
        reason_note: str = "",
    ) -> BulkTriageReceipt:
        self._require_human_or_worker_author(principal)
        triage = self._require_triage_closure_port()
        return await triage.bulk_triage_cases_async(
            tenant_id=TenantId.from_any(principal.tenant_id),
            case_uuids=case_uuids,
            action=action,
            actor_oid=principal.entra_oid,
            target_assignee_oid=target_assignee_oid,
            reason_note=reason_note,
        )

    async def list_case_revisions_ro_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        quote_case_uuid: UUID,
    ) -> CaseRevisionsSnapshot:
        if not principal.has_permission(SystemPermission.VIEW_WORKBENCH_AND_INVENTORY):
            raise PermissionError("VIEW_WORKBENCH_AND_INVENTORY_REQUIRED")
        triage = self._require_triage_closure_port()
        return await triage.list_case_revisions_ro_async(
            tenant_id=TenantId.from_any(principal.tenant_id),
            quote_case_uuid=quote_case_uuid,
        )

    async def preview_quote_revision_fork_ro_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        quote_case_uuid: UUID,
        source_revision_label: str,
        fork_rationale: str = "",
        keep_parent_epoch: bool = False,
        staged_addendum_ids: tuple[UUID, ...] = (),
    ) -> ForkPreviewSnapshot:
        if principal.is_app_only_daemon:
            raise PermissionError("DAEMON_FORBIDDEN_ON_HUMAN_QUOTING_ROUTE")
        staged_filenames: tuple[str, ...] | None = None
        if staged_addendum_ids:
            self._require_human_or_worker_author(principal)
            staged = await self._require_triage_closure_port().list_staged_addenda_ro_async(
                tenant_id=TenantId.from_any(principal.tenant_id),
                quote_case_uuid=quote_case_uuid,
            )
            by_id = {rec.addendum_id: rec for rec in staged}
            missing = [str(aid) for aid in staged_addendum_ids if aid not in by_id]
            if missing:
                raise LookupError(f"STAGED_ADDENDUM_NOT_FOUND:{','.join(sorted(missing))}")
            staged_filenames = tuple(by_id[aid].source_filename for aid in staged_addendum_ids)
        return await self._fork.preview_quote_revision_fork_ro_async(
            principal=principal,
            quote_case_uuid=quote_case_uuid,
            source_revision_label=source_revision_label,
            fork_rationale=fork_rationale,
            keep_parent_epoch=keep_parent_epoch,
            staged_addendum_ids=staged_addendum_ids,
            staged_addendum_filenames=staged_filenames,
        )

    async def list_authority_pins_ro_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        quote_case_uuid: UUID,
        revision_label: str,
    ) -> AuthorityPinsSnapshot:
        if not (
            principal.has_permission(SystemPermission.VIEW_WORKBENCH_AND_INVENTORY)
            or principal.has_permission(SystemPermission.AUTHOR_AND_REVIEW_QUOTATIONS)
        ):
            raise PermissionError("VIEW_WORKBENCH_AND_INVENTORY_REQUIRED")
        triage = self._require_triage_closure_port()
        return await triage.list_authority_pins_ro_async(
            tenant_id=TenantId.from_any(principal.tenant_id),
            quote_case_uuid=quote_case_uuid,
            revision_label=revision_label,
        )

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
    ) -> AuthorityPinRecord:
        self._require_human_or_worker_author(principal)
        if isinstance(principal.auth_age_seconds, bool) or principal.auth_age_seconds < 0:
            raise StepUpReauthRequiredError("VALID_OIDC_SESSION_REQUIRED")
        triage = self._require_triage_closure_port()
        proposer_uti_sha = hashlib.sha256(principal.token_uti.encode("utf-8")).hexdigest()
        return await triage.propose_authority_pin_async(
            tenant_id=TenantId.from_any(principal.tenant_id),
            quote_case_uuid=quote_case_uuid,
            revision_label=revision_label,
            pin_kind=pin_kind,
            target_spec_group_id=target_spec_group_id,
            premise_constraint_hash=premise_constraint_hash,
            rationale_text=rationale_text,
            proposer_oid=principal.entra_oid,
            proposer_display_name=principal.display_name,
            proposer_roles=tuple(sorted(r.value for r in principal.effective_roles)),
            proposer_uti_sha256=proposer_uti_sha,
            proposer_auth_age_seconds=principal.auth_age_seconds,
        )

    async def countersign_authority_pin_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        quote_case_uuid: UUID,
        revision_label: str,
        pin_id: UUID,
        expected_premise_constraint_hash: str,
        countersign_note: str = "",
    ) -> AuthorityPinRecord:
        if principal.is_app_only_daemon:
            raise PermissionError("DAEMON_FORBIDDEN_ON_HUMAN_QUOTING_ROUTE")
        if not (
            principal.has_permission(SystemPermission.RATIFY_STATUTORY_CERT_OR_SAFETY_REVOKE)
            or principal.has_permission(SystemPermission.COSIGN_EPOCH_SAFETY_SEAL)
            or principal.has_permission(SystemPermission.AUTHOR_AND_REVIEW_QUOTATIONS)
        ):
            raise PermissionError("AUTHORITY_PIN_COUNTERSIGN_PERMISSION_REQUIRED")
        self._require_step_up_window(principal)
        triage = self._require_triage_closure_port()
        tenant_vo = TenantId.from_any(principal.tenant_id)
        pins_snap = await triage.list_authority_pins_ro_async(
            tenant_id=tenant_vo,
            quote_case_uuid=quote_case_uuid,
            revision_label=revision_label,
        )
        existing = next((p for p in pins_snap.pins if p.pin_id == pin_id), None)
        if existing is not None:
            is_safety_pin = existing.pin_kind in (
                "SAFETY_WAIVER_PIN",
                "STATUTORY_DEVIATION_PIN",
                "STATUTORY_WAIVER_PIN",
            )
            if is_safety_pin and not (
                principal.has_permission(SystemPermission.RATIFY_STATUTORY_CERT_OR_SAFETY_REVOKE)
                or principal.has_permission(SystemPermission.COSIGN_EPOCH_SAFETY_SEAL)
            ):
                raise PermissionError("SAFETY_APPROVER_REQUIRED_FOR_SAFETY_PIN_COUNTERSIGN")
        cs_uti_sha = hashlib.sha256(principal.token_uti.encode("utf-8")).hexdigest()
        cs_roles = tuple(sorted(r.value for r in principal.effective_roles))
        worm_event_id: UUID | None = None
        worm_pin_input: WormGovernancePinInput | None = None
        if self._worm_notary_port is not None:
            candidate_event_id = uuid4()
            worm_pin_input = WormGovernancePinInput(
                event_id=candidate_event_id,
                tenant_id=principal.tenant_id,
                event_type=WormGovernanceEventType.GOVERNANCE_PIN_VERIFIED,
                file_sha256=expected_premise_constraint_hash.strip().lower(),
                entra_tid=principal.entra_tid,
                entra_oid=principal.entra_oid,
                actor_display_snapshot=principal.display_name,
                roles_exercised=cs_roles,
                token_uti=principal.token_uti,
                auth_mode=principal.auth_scheme,
                reason_code="DEMAND_AUTHORITY_PIN_COUNTERSIGNED",
                decision_payload={
                    "countersign_note": countersign_note.strip()[:512],
                    "countersigner_display_name": principal.display_name,
                    "countersigner_entra_tid": str(principal.entra_tid),
                    "countersigner_roles": list(cs_roles),
                    "expected_premise_constraint_hash": expected_premise_constraint_hash.strip().lower(),
                    "pin_id": str(pin_id),
                    "quote_case_uuid": str(quote_case_uuid),
                    "revision_label": revision_label,
                },
            )
            await self._worm_notary_port.append_signed_governance_pin(worm_pin_input)
            worm_event_id = candidate_event_id
        countersign_change = triage.countersign_authority_pin_async(
            tenant_id=tenant_vo,
            quote_case_uuid=quote_case_uuid,
            revision_label=revision_label,
            pin_id=pin_id,
            expected_premise_constraint_hash=expected_premise_constraint_hash,
            countersigner_oid=principal.entra_oid,
            countersigner_display_name=principal.display_name,
            countersigner_roles=cs_roles,
            countersigner_uti_sha256=cs_uti_sha,
            countersigner_auth_age_seconds=principal.auth_age_seconds,
            countersign_note=countersign_note,
            worm_event_id=worm_event_id,
        )
        if worm_pin_input is None:
            return await countersign_change
        return await apply_or_void_governance_pin_async(
            self._worm_notary_port,
            worm_pin_input,
            countersign_change,
        )

    async def reject_authority_pin_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        quote_case_uuid: UUID,
        revision_label: str,
        pin_id: UUID,
        reject_reason: str,
    ) -> AuthorityPinRecord:
        if principal.is_app_only_daemon:
            raise PermissionError("DAEMON_FORBIDDEN_ON_HUMAN_QUOTING_ROUTE")
        if not (
            principal.has_permission(SystemPermission.RATIFY_STATUTORY_CERT_OR_SAFETY_REVOKE)
            or principal.has_permission(SystemPermission.COSIGN_EPOCH_SAFETY_SEAL)
            or principal.has_permission(SystemPermission.AUTHOR_AND_REVIEW_QUOTATIONS)
        ):
            raise PermissionError("AUTHORITY_PIN_REJECT_PERMISSION_REQUIRED")
        clean_reason = reject_reason.strip()
        if not clean_reason:
            raise ValueError("AUTHORITY_PIN_REJECT_REASON_REQUIRED")
        triage = self._require_triage_closure_port()
        if self._worm_notary_port is not None:
            reason_sha = hashlib.sha256(clean_reason.encode("utf-8")).hexdigest()
            await self._worm_notary_port.append_signed_governance_pin(
                WormGovernancePinInput(
                    event_id=uuid4(),
                    tenant_id=principal.tenant_id,
                    event_type=WormGovernanceEventType.GOVERNANCE_PIN_VERIFIED,
                    file_sha256=reason_sha,
                    entra_tid=principal.entra_tid,
                    entra_oid=principal.entra_oid,
                    actor_display_snapshot=principal.display_name,
                    roles_exercised=tuple(sorted(r.value for r in principal.effective_roles)),
                    token_uti=principal.token_uti,
                    auth_mode=principal.auth_scheme,
                    reason_code="DEMAND_AUTHORITY_PIN_REJECTED",
                    decision_payload={
                        "pin_id": str(pin_id),
                        "quote_case_uuid": str(quote_case_uuid),
                        "reject_reason": clean_reason[:512],
                        "revision_label": revision_label,
                    },
                )
            )
        return await triage.reject_authority_pin_async(
            tenant_id=TenantId.from_any(principal.tenant_id),
            quote_case_uuid=quote_case_uuid,
            revision_label=revision_label,
            pin_id=pin_id,
            rejector_oid=principal.entra_oid,
            reject_reason=clean_reason,
        )

    @staticmethod
    def _redact_po_bytes_lossless(
        *,
        raw_bytes: bytes,
        lower_ext: str,
    ) -> tuple[bytes, int, AirlockDisposition]:
        """Wall-1 commercial scrubber for formats whose text this layer can actually read.

        Handles `.docx` (per-entry XML rewrite) and plain UTF-8 text/CSV. Any other container
        (PDF, legacy OLE `.doc`/`.xls`, `.xlsx` without the chiral redaction port, an unreadable
        `.docx`) is refused: their text sits in compressed streams, so a byte-level mask neither
        removes the prices nor leaves the file intact. The raw upload stays in quarantine.
        """
        if lower_ext == ".docx" and raw_bytes.startswith(b"PK\x03\x04"):
            try:
                in_buf = io.BytesIO(raw_bytes)
                out_buf = io.BytesIO()
                total_hits = 0
                with (
                    zipfile.ZipFile(in_buf, "r") as zin,
                    zipfile.ZipFile(out_buf, "w", compression=zipfile.ZIP_DEFLATED) as zout,
                ):
                    for info in zin.infolist():
                        entry_bytes = zin.read(info.filename)
                        if info.filename.startswith("word/") and info.filename.endswith(".xml"):
                            xml_txt = entry_bytes.decode("utf-8")
                            red_xml, hits = redact_wall1_commercial_tokens(xml_txt)
                            total_hits += hits
                            zout.writestr(info, red_xml.encode("utf-8"))
                        else:
                            zout.writestr(info, entry_bytes)
                return out_buf.getvalue(), total_hits, AirlockDisposition.ADMIT_TECHNICAL_EVIDENCE
            except (zipfile.BadZipFile, UnicodeDecodeError):
                pass

        is_binary_container = raw_bytes.startswith((b"%PDF-", b"PK\x03\x04", b"\xd0\xcf\x11\xe0"))
        if not is_binary_container:
            try:
                strict_text = raw_bytes.decode("utf-8")
                red_text, hit_count = redact_wall1_commercial_tokens(strict_text)
                disp = (
                    AirlockDisposition.CHIRAL_TURNAROUND_SCHEDULE
                    if lower_ext == ".csv"
                    else AirlockDisposition.ADMIT_TECHNICAL_EVIDENCE
                )
                return red_text.encode("utf-8"), hit_count, disp
            except UnicodeDecodeError:
                pass

        raise ValueError(
            "PO_DOCUMENT_FORMAT_NOT_REDACTABLE: commercial values in this file type cannot be "
            f"redacted here (extension '{lower_ext or 'none'}'); upload the PO as .docx, .csv or text."
        )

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
    ) -> PoUploadAndRedactReceipt:
        self._require_human_or_worker_author(principal)
        clean_po_ref = po_reference_no.strip()
        if not clean_po_ref:
            raise ValueError("PO_REFERENCE_NO_REQUIRED")
        if not raw_bytes or len(raw_bytes) > 26_214_400:
            raise ValueError("PO_UPLOAD_PAYLOAD_EMPTY_OR_EXCEEDS_25MIB")
        safe_name = _SAFE_PO_FILENAME_RE.sub("_", original_filename.strip() or "po_document.bin")[:96].strip(
            "._"
        )
        if not safe_name:
            safe_name = "po_document.bin"
        dot_idx = safe_name.lower().rfind(".")
        lower_ext = safe_name.lower()[dot_idx:] if dot_idx >= 0 else ""

        raw_sha = hashlib.sha256(raw_bytes).hexdigest()
        tid_lower = str(principal.tenant_id).lower()
        quarantine_key = f"staging/{tid_lower}/{quote_case_uuid}/po/{raw_sha}-{safe_name}"
        quarantine_uri = f"blob://{_QUARANTINE_VAULT_CONTAINER}/{quarantine_key}"
        mime_clean = declared_mime_type.strip() or "application/octet-stream"
        if self._blob_vault_port is not None:
            q_rec = await self._blob_vault_port.put_claim_check_blob(
                container_name=_QUARANTINE_VAULT_CONTAINER,
                content_bytes=raw_bytes,
                content_type=mime_clean,
                blob_name_override=quarantine_key,
                tenant_id=principal.tenant_id,
            )
            quarantine_uri = q_rec.claim_check_uri

        sheet_fmt_map: dict[str, Literal["XLSX", "BIFF8_XLS", "CSV"]] = {
            ".xlsx": "XLSX",
            ".xls": "BIFF8_XLS",
            ".csv": "CSV",
        }
        sheet_fmt = sheet_fmt_map.get(lower_ext)
        if (
            sheet_fmt is not None
            and self._chiral_redaction_port is not None
            and self._default_airlock_policy is not None
        ):
            chiral_rec = await self._chiral_redaction_port.sanitize_chiral_workbook(
                tenant_id=principal.tenant_id,
                quarantine_blob_uri=quarantine_uri,
                source_sha256=raw_sha,
                source_format=sheet_fmt,
                policy=self._default_airlock_policy,
            )
            sanitized_uri = chiral_rec.redacted_projection_blob_uri
            sanitized_sha = chiral_rec.redacted_projection_sha256
            redacted_count = len(chiral_rec.fingerprints)
            disposition = AirlockDisposition.CHIRAL_TURNAROUND_SCHEDULE
        else:
            sanitized_bytes, redacted_count, disposition = self._redact_po_bytes_lossless(
                raw_bytes=raw_bytes,
                lower_ext=lower_ext,
            )
            sanitized_sha = hashlib.sha256(sanitized_bytes).hexdigest()
            sanitized_key = f"{tid_lower}/po/{quote_case_uuid}/{sanitized_sha}-{safe_name}"
            sanitized_uri = f"blob://{SANITIZED_VAULT_CONTAINER}/{sanitized_key}"
            if self._blob_vault_port is not None:
                s_rec = await self._blob_vault_port.put_claim_check_blob(
                    container_name=SANITIZED_VAULT_CONTAINER,
                    content_bytes=sanitized_bytes,
                    content_type=mime_clean,
                    blob_name_override=sanitized_key,
                    tenant_id=principal.tenant_id,
                )
                sanitized_uri = s_rec.claim_check_uri

        artifact_id = uuid4()
        triage = self._require_triage_closure_port()
        return await triage.record_po_reconciliation_worm_async(
            tenant_id=TenantId.from_any(principal.tenant_id),
            quote_case_uuid=quote_case_uuid,
            revision_label=revision_label,
            artifact_id=artifact_id,
            po_reference_no=clean_po_ref,
            sanitized_sha256=sanitized_sha,
            sanitized_blob_uri=sanitized_uri,
            redacted_commercial_tokens_count=redacted_count,
            airlock_disposition=disposition,
            actor_oid=principal.entra_oid,
        )

    async def download_offer_exports_pack_ro_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        quote_case_uuid: UUID,
        revision_label: str,
    ) -> OfferExportsPackPayload:
        if principal.is_app_only_daemon:
            raise PermissionError("DAEMON_FORBIDDEN_ON_HUMAN_QUOTING_ROUTE")
        if not (
            principal.has_permission(SystemPermission.AUTHOR_AND_REVIEW_QUOTATIONS)
            or principal.has_permission(SystemPermission.INSPECT_SCHEMA_AND_WORM_AUDIT)
        ):
            raise PermissionError("OFFER_EXPORT_DOWNLOAD_PERMISSION_REQUIRED")
        if self._proposal_issuance_repo is None:
            raise RuntimeError("PROPOSAL_ISSUANCE_REPOSITORY_PORT_REQUIRED")
        pack = await self._proposal_issuance_repo.load_rendered_exports_pack_ro_async(
            tenant_id=principal.tenant_id,
            quote_case_uuid=quote_case_uuid,
            revision_label=revision_label,
        )
        if pack is None:
            raise LookupError(f"RENDERED_OFFER_EXPORTS_PACK_NOT_FOUND:{quote_case_uuid}:{revision_label}")
        if self._read_audit_port is not None:
            await self._read_audit_port.append_read_audit_event_async(
                event=ReadAuditEventRecord(
                    event_id=uuid4(),
                    tenant_id=TenantId.from_any(principal.tenant_id),
                    actor_oid=principal.entra_oid,
                    action_code="OFFER_EXPORT_DOWNLOADED",
                    quote_case_uuid=quote_case_uuid,
                    revision_label=revision_label,
                    resource_digest_sha256=pack.zip_sha256,
                )
            )
        return pack

    async def request_case_budget_extension_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        quote_case_uuid: UUID,
        justification_note: str,
        requested_tier: Literal["STANDARD_TOPUP", "COMPLEX_EPC_TOPUP"] = "STANDARD_TOPUP",
        revision_label: str = "R0",
    ) -> CaseBudgetExtensionReceipt:
        self._require_human_or_worker_author(principal)
        clean_note = justification_note.strip()
        if len(clean_note) < 5:
            raise ValueError("BUDGET_EXTENSION_JUSTIFICATION_TOO_SHORT")
        eff_rev = revision_label
        if self._triage_closure_port is not None:
            revs_snap = await self._triage_closure_port.list_case_revisions_ro_async(
                tenant_id=TenantId.from_any(principal.tenant_id),
                quote_case_uuid=quote_case_uuid,
            )
            eff_rev = revs_snap.latest_revision_label
        if self._ops_routing_budget_port is None:
            raise RuntimeError("PLATFORM_OPS_ROUTING_AND_BUDGET_PORT_REQUIRED")
        delta_micro_inr = (
            150_000_000 if requested_tier == "COMPLEX_EPC_TOPUP" else 50_000_000
        )
        rec = await self._ops_routing_budget_port.request_case_finops_extension_async(
            tenant_id=principal.tenant_id,
            quote_case_uuid=quote_case_uuid,
            requested_delta_micro_inr=delta_micro_inr,
            justification=clean_note,
            requester_oid=principal.entra_oid,
            revision_label=eff_rev,
        )
        return CaseBudgetExtensionReceipt(
            request_id=rec.request_id,
            quote_case_uuid=rec.quote_case_uuid,
            status="PENDING_FINOPS_APPROVAL",
            requested_at_utc=rec.created_at_utc,
        )


__all__: tuple[str, ...] = (
    "CopilotTurnExecutionCommand",
    "DemandReadProjectionPort",
    "ExecuteCopilotTurnUseCase",
    "QuotationCopilotUseCase",
    "RecallRadarCandidateRow",
    "SANITIZED_VAULT_CONTAINER",
)

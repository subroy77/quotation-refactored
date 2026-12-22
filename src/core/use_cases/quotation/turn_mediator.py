"""Ring 3B Use Case: Stateless 7-Beat Quotation Synthesis Turn Mediator (`turn_mediator.py`).

Orchestrates the Bounded-Context Aggregates across the 7-Slot `CompositeVersionVector`
with zero external SDKs, zero adapter imports, zero floats, and zero tenant literals.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
import hashlib
import json
from uuid import UUID

from src.core.contexts.intake_triage.aggregates import (
    AirlockDisposition,
    PostOcrVerificationState,
)
from src.core.contexts.proposal_closure.aggregates import (
    ProposalArtifactAggregate,
    RenderedArtifactBundle,
    WholeQuoteAggregateState,
)
from src.core.contexts.requirements_compliance.aggregates import (
    RequirementsComplianceAggregate,
)
from src.core.contexts.technical_engineering.aggregates import (
    TechnicalConfigurationAggregate,
)
from src.core.ports.driven.demand_quote_case_repository_port import (
    CommittedTurnReceipt,
    DemandQuoteCaseRepositoryPort,
    UpdatedQuoteSubAggregates,
)
from src.core.ports.driven.quotation_driven_ports import (
    CartridgeRegistryPort,
    DeferredCommercialScopePort,
    DocumentLayoutExtractionPort,
    DualGraphRetrievalPort,
    GuardrailNotarySidecarPort,
    ProposalDocumentRendererPort,
    QuoteStateRepositoryPort,
)
from src.core.ports.driven.unit_of_work_and_security_ports import (
    VerifiedQuoteTurnCommitPort,
)
from src.core.shared_kernel.constitutional_walls import Wall1QuarantineBypassError
from src.core.shared_kernel.demand.demand_copilot_enums import (
    InstantDrainActionKind,
    MediatorTurnDispatchDecision,
    TurnExecutionStatus,
)
from src.core.shared_kernel.demand.demand_glassbox_models import (
    AppliedFeedbackAttribution,
    BlindSpotRadarItem,
    EngineerAssistPromptCard,
    PhysicsProofWitness,
    TurnGlassboxEnvelope,
    VerifiedBuyerCitationReceipt,
)
from src.core.shared_kernel.lyapunov_and_attention_contracts import (
    TechnicalLyapunovPotential,
    TombstoneLoopOrigin,
)
from src.core.shared_kernel.primitives import (
    ApprovalGrant,
    CausalBasisReceipt,
    CompositeVersionVector,
    FrozenQuoteSnapshot,
    RatifiedConditionalHold,
    SlotEpistemicModality,
    TenantId,
    TrafficLightAttention,
    WalLsn,
)
from src.core.systems.attention_frame_compactor import AttentionFrameCompactor
from src.core.systems.epistemic_glassbox_compiler import EpistemicGlassboxCompiler
from src.core.systems.instant_drain_admission_guard import (
    InstantDrainAdmissionRequest,
    evaluate_instant_drain_admission,
)
from src.core.systems.quotation_lifecycle_engine import (
    HarelLifecycleStatechart,
    LifecycleStage,
)
from src.core.systems.specification_compliance_engine import (
    DeonticComplianceVerdict,
    EpistemicSlotValue,
    SchedulePreservingSpecCluster,
)
from src.core.systems.technical_lyapunov_governor import TechnicalLyapunovGovernor

_RATIFIABLE_CONDITIONAL_HOLD_MODALITIES: frozenset[SlotEpistemicModality] = frozenset(
    {
        SlotEpistemicModality.UNKNOWN_ABSTAINED_SPECIFY,
        SlotEpistemicModality.REGIME_III_OPEN_WORLD_O,
    }
)
_ADMITTED_POST_OCR_STATES: frozenset[PostOcrVerificationState] = frozenset(
    {
        PostOcrVerificationState.NOT_REQUIRED,
        PostOcrVerificationState.VERIFIED_ADMITTED,
    }
)


def assert_subvendor_technical_handoff_admitted(
    *,
    airlock_disposition: AirlockDisposition | None,
    post_ocr_state: PostOcrVerificationState | None,
) -> None:
    """Conjunctive P-15 positive allowlist for sub-vendor technical handoff (`Q-DS-16` § 4.1)."""
    if (
        airlock_disposition is AirlockDisposition.ADMIT_SUBVENDOR_TECHNICAL_OFFER
        and post_ocr_state in _ADMITTED_POST_OCR_STATES
    ):
        return
    raise Wall1QuarantineBypassError(
        "WALL_1_SUBVENDOR_HANDOFF_DENIED: requires "
        "ADMIT_SUBVENDOR_TECHNICAL_OFFER and NOT_REQUIRED/VERIFIED_ADMITTED post-OCR state."
    )


class ApplicationTurnMediator:
    """Stateless 7-Beat Application Turn Mediator (`0` external SDKs, `0` floats, `0` tenant nouns)."""

    def __init__(
        self,
        cartridge_port: CartridgeRegistryPort,
        dual_graph_port: DualGraphRetrievalPort,
        intake_port: DocumentLayoutExtractionPort,
        deferred_commercial_port: DeferredCommercialScopePort | None = None,
        notary_port: GuardrailNotarySidecarPort | None = None,
        state_repo_port: QuoteStateRepositoryPort | None = None,
        renderer_port: ProposalDocumentRendererPort | None = None,
        *,
        commercial_stub_port: DeferredCommercialScopePort | None = None,
        verified_turn_commit_port: VerifiedQuoteTurnCommitPort | None = None,
        approval_signer_fn: Callable[..., ApprovalGrant] | None = None,
        demand_case_repo_port: DemandQuoteCaseRepositoryPort | None = None,
    ) -> None:
        resolved_commercial = deferred_commercial_port or commercial_stub_port
        if resolved_commercial is None:
            raise ValueError("ApplicationTurnMediator requires deferred_commercial_port.")
        if notary_port is None or state_repo_port is None or renderer_port is None:
            raise ValueError("ApplicationTurnMediator requires notary_port, state_repo_port, and renderer_port.")

        self._cartridge = cartridge_port
        self._dual_graph = dual_graph_port
        self._intake = intake_port
        self._deferred_commercial = resolved_commercial
        self._notary = notary_port
        self._repo = state_repo_port
        self._renderer = renderer_port
        self._verified_commit = verified_turn_commit_port
        self._approval_signer_fn = approval_signer_fn
        self._demand_case_repo = demand_case_repo_port

    def load_quote_state(self, canonical_case_id: str) -> WholeQuoteAggregateState | None:
        """Loads persisted draft or committed quote state from `QuoteStateRepositoryPort`."""
        return self._repo.load_quote_state(canonical_case_id)

    def execute_synthesis_turn(
        self,
        canonical_case_id: str,
        file_paths: tuple[str, ...],
        synthesized_clusters: tuple[SchedulePreservingSpecCluster, ...],
        verdicts: tuple[DeonticComplianceVerdict, ...],
        quote_reference_prefix: str = "QUOTE",
        quote_reference_template: str = "{prefix}/{padded_id}{rev_suffix}",
        case_id_pad_width: int = 5,
        initial_revision_labels: tuple[str, ...] = ("", "R0"),
    ) -> WholeQuoteAggregateState:
        """Executes Beats 1..5 to advance an enquiry to Stage S7 Engineer Workbench Review."""
        epoch_meta = self._cartridge.get_active_epoch_metadata()
        intake_agg = self._intake.ingest_case_packet(
            canonical_case_id=canonical_case_id,
            pinned_cartridge_sha256=epoch_meta.merkle_root_sha256,
            file_paths=file_paths,
        )
        intake_agg = replace(
            intake_agg,
            eval_partition=self._cartridge.get_eval_split_partition(canonical_case_id),
        )

        v_live = CompositeVersionVector(
            v_intake=intake_agg.v_intake,
            v_compliance=1,
            v_bom=1,
            v_sourcing=1,
            v_pricing=1,
            v_terms=1,
            v_proposal=0,
        )

        compliance_agg = RequirementsComplianceAggregate(
            canonical_case_id=canonical_case_id,
            v_compliance=v_live.v_compliance,
            v_intake_basis=v_live.v_intake,
            verdicts=verdicts,
            deferred_commercial_clauses_count=len(intake_agg.quarantined_artifacts),
            requires_buyer_rfi=any(not c.safety_veto_passed for c in synthesized_clusters),
        )
        config_agg = TechnicalConfigurationAggregate(
            canonical_case_id=canonical_case_id,
            v_bom=v_live.v_bom,
            v_intake_basis=v_live.v_intake,
            v_compliance_basis=v_live.v_compliance,
            spec_clusters=synthesized_clusters,
        )

        sourcing_agg, pricing_agg, terms_agg = self._deferred_commercial.evaluate_deferred_commercial_scope(
            canonical_case_id=canonical_case_id,
            v_live=v_live,
            clusters=synthesized_clusters,
        )

        basis = CausalBasisReceipt.aligned_with(v_live)
        if not basis.is_coherent_with(v_live):
            raise ValueError("7-Slot CausalBasisReceipt failed coherence check.")

        rev_suffix = (
            ""
            if intake_agg.active_revision_label in initial_revision_labels
            else intake_agg.active_revision_label
        )
        padded_id = canonical_case_id.zfill(case_id_pad_width)
        ref_no = quote_reference_template.format(
            prefix=quote_reference_prefix,
            padded_id=padded_id,
            rev_suffix=rev_suffix,
        )

        proposal_agg = ProposalArtifactAggregate(
            canonical_case_id=canonical_case_id,
            v_proposal=v_live.v_proposal,
            quote_reference_no=ref_no,
        )

        target_stage = LifecycleStage.S7_ENGINEER_WORKBENCH_REVIEW
        state = WholeQuoteAggregateState(
            canonical_case_id=canonical_case_id,
            lifecycle_stage=target_stage,
            v_live=v_live,
            lsn_watermark=1,
            enquiry_intake=intake_agg,
            requirements_compliance=compliance_agg,
            technical_configuration=config_agg,
            vendor_sourcing=sourcing_agg,
            commercial_pricing=pricing_agg,
            commercial_terms=terms_agg,
            proposal_artifact=proposal_agg,
            ratified_holds=(),
        )
        return self._repo.save_draft_turn_state(state)

    def ratify_holds_and_commit_proposal(
        self,
        state: WholeQuoteAggregateState,
        engineer_id: str,
        rationale_note: str = "Ratified conditional holds in Workbench",
        *,
        external_approval_grant: ApprovalGrant | None = None,
        approval_signer_fn: Callable[..., ApprovalGrant] | None = None,
    ) -> tuple[WholeQuoteAggregateState, FrozenQuoteSnapshot, RenderedArtifactBundle]:
        """Executes conditional hold ratification -> Beat 6 Notary Grant -> Beat 7 WORM Seal -> Proposal Export.

        Enforces `LM-12` (`T0_SAFETY` non-ratifiability): any cluster with `not cluster.safety_veto_passed`
        or any `RED` slot that is not a lawful conditional hold (`UNKNOWN_ABSTAINED_SPECIFY` /
        `REGIME_III_OPEN_WORLD_O`) keeps `requires_engineer_red_hold=True` and fails closed with
        `ValueError("SAFETY_VETO_UNRATIFIABLE_REQUIRES_PHYSICS_RESOLVE")`.
        """
        holds: list[RatifiedConditionalHold] = list(state.ratified_holds)
        existing_keys = {(h.cluster_id, h.slot_id) for h in holds}

        updated_clusters: list[SchedulePreservingSpecCluster] = []
        for cluster in state.technical_configuration.spec_clusters:
            if not cluster.safety_veto_passed:
                updated_clusters.append(replace(cluster, requires_engineer_red_hold=True))
                raise ValueError("SAFETY_VETO_UNRATIFIABLE_REQUIRES_PHYSICS_RESOLVE")

            new_slots: list[EpistemicSlotValue] = []
            for slot in cluster.resolved_slots:
                if slot.modality in _RATIFIABLE_CONDITIONAL_HOLD_MODALITIES:
                    if (cluster.cluster_id, slot.slot_id) not in existing_keys:
                        origin = (
                            "REGIME_III_CUSTOM_OTHERS"
                            if slot.modality == SlotEpistemicModality.REGIME_III_OPEN_WORLD_O
                            else "UNOBSERVABLE_MANDATORY_SLOT"
                        )
                        holds.append(
                            RatifiedConditionalHold(
                                hold_id=f"HOLD-{cluster.cluster_id}-{slot.slot_id}",
                                cluster_id=cluster.cluster_id,
                                slot_id=slot.slot_id,
                                hold_origin=origin,
                                rendered_proposal_token=slot.display_value,
                                premise_constraint_hash=cluster.premise_constraint_hash,
                                engineer_id=engineer_id,
                                rationale_note=rationale_note,
                            )
                        )
                        existing_keys.add((cluster.cluster_id, slot.slot_id))
                    new_slots.append(
                        replace(
                            slot,
                            modality=SlotEpistemicModality.CONDITIONAL_BUYER_SPECIFY_HOLD,
                            attention=TrafficLightAttention.AMBER_RATIFIED_HOLD,
                        )
                    )
                elif slot.attention == TrafficLightAttention.RED:
                    updated_clusters.append(replace(cluster, requires_engineer_red_hold=True))
                    raise ValueError("SAFETY_VETO_UNRATIFIABLE_REQUIRES_PHYSICS_RESOLVE")
                else:
                    new_slots.append(slot)
            updated_clusters.append(
                replace(
                    cluster,
                    resolved_slots=tuple(new_slots),
                    requires_engineer_red_hold=False,
                )
            )

        updated_config = replace(state.technical_configuration, spec_clusters=tuple(updated_clusters))
        ratified_state = replace(
            state,
            technical_configuration=updated_config,
            ratified_holds=tuple(holds),
        )

        payload_dict = {
            "canonical_case_id": ratified_state.canonical_case_id,
            "revision_label": ratified_state.enquiry_intake.active_revision_label,
            "quote_reference_no": ratified_state.proposal_artifact.quote_reference_no,
            "pinned_cartridge_sha256": ratified_state.enquiry_intake.pinned_cartridge_sha256,
            "v_live": ratified_state.v_live.as_tuple(),
            "clusters": [
                {
                    "cluster_id": c.cluster_id,
                    "item_letter_label": c.item_letter_label,
                    "family_id": c.family_id,
                    "family_display_title": c.family_display_title,
                    "leaflet_enclosure_code": c.leaflet_enclosure_code,
                    "selected_model_code": c.selected_model_code,
                    "safety_veto_passed": c.safety_veto_passed,
                    "premise_constraint_hash": c.premise_constraint_hash,
                    "synonym_translation_trace": list(c.synonym_translation_trace),
                    "edge_relaxation_trace": [
                        {
                            "edge_id": step.edge_id,
                            "source": step.source_node,
                            "target": step.target_node,
                            "rigidity": step.rigidity.value,
                            "alpha": str(step.fidelity_alpha),
                            "justification": step.justification,
                        }
                        for step in c.edge_relaxation_trace
                    ],
                    "slots": [
                        {
                            "slot_id": s.slot_id,
                            "label": s.label_in_offer_block,
                            "code": s.resolved_code_token,
                            "value": s.display_value,
                            "modality": s.modality.value,
                        }
                        for s in c.resolved_slots
                    ],
                    "schedule_rows": [
                        {
                            "tag_number": r.tag_number,
                            "service": r.service_description,
                            "quantity": r.quantity,
                            "input_dims_mm": {k: str(v) for k, v in r.continuous_input_dims_mm.items()},
                            "derived_dims_mm": {k: str(v) for k, v in r.derived_output_dims_mm.items()},
                            "split_remark": r.split_remark,
                        }
                        for r in c.schedule_rows
                    ],
                }
                for c in ratified_state.technical_configuration.spec_clusters
            ],
            "ratified_holds": [
                {
                    "hold_id": h.hold_id,
                    "cluster_id": h.cluster_id,
                    "slot_id": h.slot_id,
                    "rendered_proposal_token": h.rendered_proposal_token,
                    "premise_constraint_hash": h.premise_constraint_hash,
                }
                for h in ratified_state.ratified_holds
            ],
        }
        snapshot_json = json.dumps(payload_dict, sort_keys=True, separators=(",", ":"))
        snapshot_sha256 = hashlib.sha256(snapshot_json.encode("utf-8")).hexdigest()

        eff_signer = approval_signer_fn or self._approval_signer_fn
        if external_approval_grant is not None:
            approval_grant = external_approval_grant
        elif eff_signer is not None:
            approval_grant = eff_signer(
                canonical_case_id=ratified_state.canonical_case_id,
                revision_label=ratified_state.enquiry_intake.active_revision_label,
                engineer_id=engineer_id,
                client_view_lsn=ratified_state.lsn_watermark,
                expected_v_live=ratified_state.v_live,
                ratified_holds=ratified_state.ratified_holds,
            )
        else:
            approval_grant = self._notary.sign_engineer_approval_grant(
                canonical_case_id=ratified_state.canonical_case_id,
                revision_label=ratified_state.enquiry_intake.active_revision_label,
                engineer_id=engineer_id,
                client_view_lsn=ratified_state.lsn_watermark,
                expected_v_live=ratified_state.v_live,
                ratified_holds=ratified_state.ratified_holds,
            )

        commit_grant = self._notary.verify_and_issue_commit_grant(
            state=ratified_state,
            approval_grant=approval_grant,
            snapshot_sha256=snapshot_sha256,
        )

        next_stage = HarelLifecycleStatechart.validate_transition(
            current_stage=ratified_state.lifecycle_stage,
            target_stage=LifecycleStage.S8_FROZEN_PROPOSAL_ISSUED,
            safety_veto_passed=ratified_state.technical_configuration.all_clusters_safe,
            unratified_red_holds_count=ratified_state.unratified_red_holds_count(),
            notary_commit_grant=commit_grant,
            conditional_holds_count=len(ratified_state.ratified_holds),
        )

        # This seal is synchronous. An async-only commit adapter (the PostgreSQL one declares
        # `supports_sync_commit = False`) cannot serve it, so seal through the synchronous state
        # repository; the caller persists the frozen snapshot through the async port afterwards.
        if self._verified_commit is not None and getattr(
            self._verified_commit, "supports_sync_commit", True
        ):
            commit_port = self._verified_commit
        else:
            commit_port = self._repo
        snapshot = commit_port.commit_verified_quote_turn(
            state=ratified_state,
            commit_grant=commit_grant,
            snapshot_payload_json=snapshot_json,
        )

        sealed_v_live = CompositeVersionVector.from_tuple(commit_grant.next_v_live)
        next_lsn = (
            WalLsn.from_uint64(ratified_state.lsn_watermark.uint64_value + 1)
            if isinstance(ratified_state.lsn_watermark, WalLsn)
            else ratified_state.lsn_watermark + 1
        )
        sealed_state = replace(
            ratified_state,
            lifecycle_stage=next_stage,
            v_live=sealed_v_live,
            lsn_watermark=next_lsn,
        )

        bundle = self._renderer.render_proposal_bundle(snapshot=snapshot, state=sealed_state)
        final_proposal = replace(
            sealed_state.proposal_artifact,
            v_proposal=sealed_v_live.v_proposal,
            latest_snapshot_id=snapshot.snapshot_id,
            rendered_bundle=bundle,
        )
        final_state = replace(sealed_state, proposal_artifact=final_proposal)
        self._repo.save_draft_turn_state(final_state)
        return final_state, snapshot, bundle

    async def execute_copilot_turn_async(
        self,
        *,
        tenant_id: TenantId,
        quote_case_uuid: UUID,
        revision_label: str,
        idempotency_key: str,
        lease_token: int,
        notary_key_id: str,
        notary_ed25519_sig_hex: str,
        expected_v_live: CompositeVersionVector | None = None,
        min_wal_lsn: str | None = None,
        action_kind: InstantDrainActionKind | None = InstantDrainActionKind.APPLY_SLOT_OVERRIDE_CEGAR,
        affected_group_count: int = 1,
        requires_subprocess_or_ocr: bool = False,
        requires_llm_or_critic: bool = False,
        requires_document_render: bool = False,
        mutated_spec_group_ids: tuple[str, ...] = (),
        bumping_slots: tuple[str, ...] = ("v_bom",),
        target_lifecycle_stage: LifecycleStage = LifecycleStage.S4_TECHNICAL_SYNTHESIS_DRAFT,
        target_turn_status: TurnExecutionStatus = TurnExecutionStatus.READY_FOR_REVIEW,
        deterministic_summary_lines: tuple[str, ...] = ("Completed deterministic 7-beat copilot turn.",),
        citation_receipts: tuple[VerifiedBuyerCitationReceipt, ...] = (),
        physics_proofs: tuple[PhysicsProofWitness, ...] = (),
        applied_feedback_learnings: tuple[AppliedFeedbackAttribution, ...] = (),
        what_agent_plans_next: str = "Await engineer review or next steering directive.",
        prioritized_human_actions: tuple[EngineerAssistPromptCard, ...] = (),
        blind_spot_radar: tuple[BlindSpotRadarItem, ...] = (),
        optional_polished_lines: tuple[str, ...] | None = None,
        prior_potential: TechnicalLyapunovPotential | None = None,
        candidate_potential: TechnicalLyapunovPotential | None = None,
        loop_origin: TombstoneLoopOrigin = TombstoneLoopOrigin.MICRO_CEGAR,
        active_tombstone_signatures: frozenset[str] = frozenset(),
        c_fuel_remaining: int = 2,
        system_constitution_header: str = "TECHNICAL_SCOPE_ONLY_V1",
        rfq_global_context_header: str = "",
        proposer_auth_mode: str = "ENTRA_OIDC_V2",
        demand_case_repo: DemandQuoteCaseRepositoryPort | None = None,
    ) -> tuple[MediatorTurnDispatchDecision, CommittedTurnReceipt, TurnGlassboxEnvelope]:
        """Pure async 7-beat copilot turn (`0` `asyncio.run()`, `0` held DB connections across I/O)."""
        repo = demand_case_repo or self._demand_case_repo
        if repo is None:
            raise RuntimeError("DEMAND_QUOTE_CASE_REPOSITORY_PORT_REQUIRED")

        # Beat 1: Read-only WalLsn-fenced hydration (closed immediately before Beat 2..6 work).
        snapshot = await repo.load_case_for_turn_async(
            tenant_id=tenant_id,
            quote_case_uuid=quote_case_uuid,
            revision_label=revision_label,
            min_wal_lsn=min_wal_lsn,
        )
        if snapshot is None:
            raise LookupError(f"QUOTE_REVISION_NOT_FOUND:{quote_case_uuid}:{revision_label}")

        if snapshot.epoch_pin is None:
            raise PermissionError("PRE_E0_CASE_AWAITING_INITIAL_EPOCH_SEAL")

        observed_lsn = WalLsn.parse(snapshot.committed_wal_lsn)
        eff_expected_v = expected_v_live or snapshot.v_live

        # Beat 2: Instant-Drain admission + 4-Zone Attention Frame compaction.
        dispatch = evaluate_instant_drain_admission(
            InstantDrainAdmissionRequest(
                action_kind=action_kind,
                affected_group_count=affected_group_count,
                requires_subprocess_or_ocr=requires_subprocess_or_ocr,
                requires_llm_or_critic=requires_llm_or_critic,
                requires_document_render=requires_document_render,
                expected_v_live=eff_expected_v,
                observed_wal_lsn=observed_lsn,
            )
        )
        attention_frame = AttentionFrameCompactor.build_four_zone_frame(
            leaf_morphology_sha256=snapshot.epoch_pin.leaf_ont_sha256,
            leaf_physics_policy_sha256=snapshot.epoch_pin.leaf_policy_sha256,
            system_constitution_header=system_constitution_header,
            rfq_global_context_header=(
                rfq_global_context_header or f"CASE:{snapshot.external_case_ref} REV:{snapshot.revision_label}"
            ),
        )

        # Beat 3: Bounded Lyapunov convergence check (Q-DS-40) & status resolution.
        eff_turn_status = target_turn_status
        eff_summary_lines = list(deterministic_summary_lines)
        if prior_potential is not None and candidate_potential is not None:
            candidate_sig = hashlib.sha256(
                json.dumps(
                    {
                        "quote_case_uuid": str(quote_case_uuid),
                        "revision_label": revision_label,
                        "groups": list(mutated_spec_group_ids),
                        "bp1_prefix_sha256": attention_frame.epoch_pin.bp1_prefix_sha256,
                    },
                    sort_keys=True,
                    separators=(",", ":"),
                ).encode("utf-8")
            ).hexdigest()
            lyap_decision = TechnicalLyapunovGovernor.evaluate_reentry_step(
                loop_origin=loop_origin,
                prior_potential=prior_potential,
                candidate_potential=candidate_potential,
                candidate_signature_sha256=candidate_sig,
                active_tombstone_signatures=active_tombstone_signatures,
                c_fuel_remaining=c_fuel_remaining,
            )
            # Any candidate the governor does not admit goes to an engineer, including a
            # tombstoned candidate with fuel left (rejected, but not flagged for escalation).
            if not lyap_decision.admitted or lyap_decision.escalate_to_pareto_assist:
                eff_turn_status = TurnExecutionStatus.AWAITING_ENGINEER_ASSIST
                eff_summary_lines.append(
                    f"Lyapunov escalation ({lyap_decision.rejection_reason or 'FUEL_EXHAUSTED'})."
                )
        if prioritized_human_actions and eff_turn_status is TurnExecutionStatus.READY_FOR_REVIEW:
            eff_turn_status = TurnExecutionStatus.AWAITING_ENGINEER_ASSIST

        # Beats 4-5: Bump 7-slot vector & compile receipt-grounded 5-facet Glassbox envelope.
        next_v_live = snapshot.v_live
        for slot_name in bumping_slots:
            next_v_live = next_v_live.bump_slot(slot_name)

        glassbox_envelope = EpistemicGlassboxCompiler().compile_turn_envelope(
            quote_case_uuid=quote_case_uuid,
            revision_label=revision_label,
            turn_seq=snapshot.turn_seq + 1,
            v_live=next_v_live,
            turn_status=eff_turn_status,
            deterministic_summary_lines=tuple(eff_summary_lines),
            citation_receipts=citation_receipts,
            physics_proofs=physics_proofs,
            applied_feedback_learnings=applied_feedback_learnings,
            what_agent_plans_next=what_agent_plans_next,
            prioritized_human_actions=prioritized_human_actions,
            blind_spot_radar=blind_spot_radar,
            optional_polished_lines=optional_polished_lines,
        )

        # Beat 6: Deterministic cognitive pin & sub-aggregate digest.
        cognitive_pin_json = json.dumps(
            {
                "bp1_prefix_sha256": attention_frame.epoch_pin.bp1_prefix_sha256,
                "cognitive_prefix_epoch_sha256": attention_frame.epoch_pin.cognitive_prefix_epoch_sha256,
                "transitive_playbook_sha256": attention_frame.epoch_pin.transitive_playbook_sha256,
            },
            sort_keys=True,
            separators=(",", ":"),
        )
        sub_agg_digest = hashlib.sha256(
            json.dumps(
                {
                    "quote_case_uuid": str(quote_case_uuid),
                    "revision_label": revision_label,
                    "mutated_spec_group_ids": list(mutated_spec_group_ids),
                    "next_v_live": list(next_v_live.as_tuple()),
                    "bp1_prefix_sha256": attention_frame.epoch_pin.bp1_prefix_sha256,
                },
                sort_keys=True,
                separators=(",", ":"),
            ).encode("utf-8")
        ).hexdigest()

        # Beat 7: Atomic CAS commit via DemandQuoteCaseRepositoryPort.
        updated_sub = UpdatedQuoteSubAggregates(
            next_v_live=next_v_live,
            next_turn_status=eff_turn_status,
            next_lifecycle_stage=target_lifecycle_stage,
            expected_preemption_epoch=snapshot.preemption_epoch,
            notary_key_id=notary_key_id,
            notary_ed25519_sig_hex=notary_ed25519_sig_hex,
            mutated_spec_group_ids=mutated_spec_group_ids,
            sub_aggregate_digest_sha256=sub_agg_digest,
            proposer_auth_mode=proposer_auth_mode,
            expected_prev_worm_sha256=snapshot.latest_worm_chain_sha256,
            cognitive_frame_pin_jcs_json=cognitive_pin_json,
        )
        receipt = await repo.commit_copilot_turn_cas_async(
            tenant_id=tenant_id,
            quote_case_uuid=quote_case_uuid,
            revision_label=revision_label,
            expected_v_live=eff_expected_v,
            expected_turn_seq=snapshot.turn_seq,
            lease_token=lease_token,
            updated_sub_aggregates=updated_sub,
            glassbox_envelope=glassbox_envelope,
            idempotency_key=idempotency_key,
        )
        return dispatch, receipt, glassbox_envelope


QuotationSynthesisTurnMediator = ApplicationTurnMediator

__all__ = [
    "ApplicationTurnMediator",
    "QuotationSynthesisTurnMediator",
    "assert_subvendor_technical_handoff_admitted",
]

"""Ring 3B Use Case: Engineer Assist Resolution, Steering & Override Re-Solve (`resolve_engineer_assist_use_case.py`).

Pure Python 3.12 async orchestrator (`0` external SDKs, `0` adapter imports, `0` floats,
`0` `Any`, `0` persistence handles, `0` tenant/brand/country literals). Enforces:
- Instant-drain positive allowlist (`evaluate_instant_drain_admission`) protecting interactive gateway memory
- Precedent exclusion gate (`EpistemicGlassboxCompiler.assert_exclusion_allowed` -> `SafetyAttributionImmutableError`)
- Structured steering directives (`EngineerSteeringDirective`) and buyer-RFI promotion (`synthesize_consolidated_rfi_questions`)
- Full-physics CEGAR slot-override re-solve (`HermeticCegarSynthesizer.synthesize_cluster`) under
  `T0_SAFETY_PHYSICS_INVARIANT > HUMAN_LOCKED_OVERRIDE > BUYER_AUTHORITY_LATTICE` with slot-bound
  `PremiseConstraintHash.compute_slot_bound` and protective deviation notes
- Deep-History sibling group preservation, Beat-6 Notary signing, Beat-7 CAS commit, and disjoint-rebase eligibility
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, replace
from decimal import Decimal
import hashlib
import time
from typing import Literal
from uuid import NAMESPACE_URL, UUID, uuid4, uuid5

from src.core.contexts.platform_operations.fenced_job_lease_policy import (
    BatchExecutionMode,
    EnqueueBatchInput,
    NewFencedJobItemInput,
)
from src.core.contexts.proposal_closure.rfi_pack_synthesizer import (
    RfiCandidateGap,
    RfiTrickleUnblockResult,
    SynthesizedRfiQuestionSpec,
    evaluate_trickle_reply_unblocking,
    synthesize_consolidated_rfi_questions,
)
from src.core.ports.driven.bundle_and_retrieval_ports import DirectCatalogJobWakeupPort
from src.core.ports.driven.demand_quote_case_repository_port import (
    CommittedTurnReceipt,
    DemandQuoteCaseRepositoryPort,
    LoadedQuoteTurnSnapshot,
    UpdatedQuoteSubAggregates,
)
from src.core.ports.driven.fenced_job_queue_ports import PlatformFencedJobQueuePort
from src.core.ports.driven.platform_vault_finops_worm_ports import (
    CatalogBlobVaultPort,
    GovernanceWormNotaryPort,
)
from src.core.ports.driven.proposal_outbox_renderer_port import (
    ConsolidatedRfiQuestionItem,
    RfiClarificationPackRendererPort,
    RfiExportFormat,
    RfiItemStatus,
    build_rfi_draft_blob_key,
)
from src.core.ports.driven.quotation_driven_ports import (
    CartridgeEpochMetadata,
    CartridgeRegistryPort,
)
from src.core.ports.driving.quotation_copilot_driving_port import (
    EngineerTurnActionCommand,
    OverrideReSolveCommand,
)
from src.core.shared_kernel.demand.demand_copilot_enums import (
    CopilotPaceMode,
    EngineerSteeringDirective,
    InstantDrainActionKind,
    MediatorTurnDispatchDecision,
    SteeringCommandKind,
    TurnExecutionStatus,
)
from src.core.shared_kernel.demand.demand_glassbox_models import (
    AppliedFeedbackAttribution,
    AttributionControlState,
    EngineerAssistPromptCard,
    EvidenceSourceKind,
    PhysicsConstraintDomain,
    PhysicsProofWitness,
    TurnGlassboxEnvelope,
    VerifiedBuyerCitationReceipt,
)
from src.core.shared_kernel.demand.demand_occ_contracts import (
    ClaimCheckOverflowReceipt,
    OccTurnConflictDetail,
    build_turn_claim_check_blob_key,
    evaluate_disjoint_rebase_eligibility,
)
from src.core.shared_kernel.identity_and_governance import (
    AuthenticatedPrincipal,
    OverridePrecedenceRank,
    SystemPermission,
)
from src.core.shared_kernel.override_and_epoch_governance import (
    render_protective_offer_deviation_clause,
)
from src.core.shared_kernel.supply.supply_triage_contracts import DirectWakeupJobKind
from src.core.shared_kernel.primitives import (
    CompositeVersionVector,
    PremiseConstraintHash,
    SlotSemanticRole,
    TenantId,
    WalLsn,
    bind_tenant_execution_context,
)
from src.core.shared_kernel.schedule_quotient_models import TriOrganSeverabilityVerdict
from src.core.shared_kernel.worm_ledger import canonicalize_jcs_bytes
from src.core.systems.configuration_synthesis_engine import (
    CognitiveAttentionPolicy,
    HermeticCegarSynthesizer,
    LiftedClusterProposal,
)
from src.core.systems.epistemic_glassbox_compiler import EpistemicGlassboxCompiler
from src.core.systems.instant_drain_admission_guard import (
    InstantDrainAdmissionRequest,
    evaluate_instant_drain_admission,
)
from src.core.systems.quotation_lifecycle_engine import LifecycleStage
from src.core.systems.specification_compliance_engine import (
    CoupledPhysicsConeEvaluator,
    SideACoupledPhysicsSolver,
)

SANITIZED_VAULT_CONTAINER: str = "demand-rfq-sanitized"


@dataclass(frozen=True, slots=True)
class OverrideReSolveEvaluationReceipt:
    """Deterministic symbolic re-solve outcome for a single overridden specification slot."""

    spec_group_id: str
    slot_id: str
    override_value: str
    precedence_rank: OverridePrecedenceRank
    premise_constraint_hash: str
    protective_deviation_clause: str | None
    synthesized_model_code: str | None
    t0_safety_veto_triggered: bool
    physics_proofs: tuple[PhysicsProofWitness, ...]


def _classify_instant_drain_action(
    action_command: EngineerTurnActionCommand | OverrideReSolveCommand,
) -> InstantDrainActionKind:
    if isinstance(action_command, OverrideReSolveCommand):
        return InstantDrainActionKind.APPLY_SLOT_OVERRIDE_CEGAR
    if action_command.promote_to_buyer_rfi:
        return InstantDrainActionKind.PROMOTE_ASSIST_TO_BUYER_RFI
    if action_command.excluded_attribution_id is not None:
        return InstantDrainActionKind.TOGGLE_PRECEDENT_EXCLUSION
    if action_command.directive_kind is SteeringCommandKind.SET_PACE_MODE:
        return InstantDrainActionKind.CHANGE_PACE_MODE
    if action_command.directive_kind is not None:
        return InstantDrainActionKind.APPLY_STEERING_DIRECTIVE
    return InstantDrainActionKind.RESOLVE_ASSIST_CARD


def _build_default_idempotency_key(
    *,
    quote_case_uuid: UUID,
    revision_label: str,
    expected_turn_seq: int,
    action_command: EngineerTurnActionCommand | OverrideReSolveCommand,
) -> str:
    if isinstance(action_command, OverrideReSolveCommand):
        seed = (
            f"override:{quote_case_uuid}:{revision_label}:{expected_turn_seq}:"
            f"{action_command.spec_group_id}:{action_command.slot_id}:{action_command.override_value}"
        )
    else:
        seed = (
            f"assist:{quote_case_uuid}:{revision_label}:{expected_turn_seq}:"
            f"{action_command.action_id}"
        )
    return hashlib.sha256(seed.encode("utf-8")).hexdigest()


def _serialize_glassbox_summary_bytes(envelope: TurnGlassboxEnvelope) -> bytes:
    payload = {
        "quote_case_uuid": str(envelope.quote_case_uuid),
        "revision_label": envelope.revision_label,
        "turn_seq": envelope.turn_seq,
        "v_live": list(envelope.v_live.as_tuple()),
        "turn_status": envelope.turn_status.value,
        "what_agent_just_did": list(envelope.what_agent_just_did),
        "what_agent_plans_next": envelope.what_agent_plans_next,
        "prose_gate_status": envelope.prose_gate_status.value,
        "prioritized_human_actions": [
            {
                "prompt_id": card.prompt_id,
                "spec_group_id": card.spec_group_id,
                "reason_kind": card.reason_kind.value,
                "question_headline": card.question_headline,
            }
            for card in envelope.prioritized_human_actions
        ],
        "applied_feedback_learnings": [
            {
                "kind": attr.attribution_kind.value,
                "source_record_id": attr.source_record_id,
                "control_state": attr.control_state.value,
                "digest_sha256": attr.digest_sha256,
            }
            for attr in envelope.applied_feedback_learnings
        ],
        "physics_proofs": [
            {
                "rule_or_formula_id": pf.rule_or_formula_id,
                "domain": pf.constraint_domain.value,
                "lhs_value": str(pf.lhs_value),
                "rhs_value": str(pf.rhs_value),
                "satisfied": pf.satisfied,
            }
            for pf in envelope.physics_proofs
        ],
    }
    return canonicalize_jcs_bytes(payload)


def _compute_next_lifecycle_stage(
    *,
    current_stage: LifecycleStage,
    promote_to_rfi: bool,
    remaining_cards_count: int,
) -> LifecycleStage:
    if promote_to_rfi:
        return LifecycleStage.S3_BUYER_RFI_HOLD
    if current_stage in (
        LifecycleStage.S1_ENQUIRY_INGESTED,
        LifecycleStage.S2_CLASSIFIED_AND_TRIAGED,
        LifecycleStage.S3_BUYER_RFI_HOLD,
        LifecycleStage.S9_ADDENDUM_REVISION_FORK,
    ):
        return LifecycleStage.S4_TECHNICAL_SYNTHESIS_DRAFT
    if remaining_cards_count == 0 and current_stage in (
        LifecycleStage.S4_TECHNICAL_SYNTHESIS_DRAFT,
        LifecycleStage.S5_SOURCING_LEADTIME_RESOLVED,
        LifecycleStage.S6_VALUATION_AND_TERMS_RESOLVED,
    ):
        return LifecycleStage.S7_ENGINEER_WORKBENCH_REVIEW
    return current_stage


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


class ResolveEngineerAssistUseCase:
    """Async use case for interactive engineer assist resolution, steering, RFI promotion & CEGAR override."""

    def __init__(
        self,
        *,
        case_repository: DemandQuoteCaseRepositoryPort,
        worm_notary: GovernanceWormNotaryPort,
        cartridge_registry: CartridgeRegistryPort | None = None,
        job_queue: PlatformFencedJobQueuePort | None = None,
        job_wakeup: DirectCatalogJobWakeupPort | None = None,
        rfi_renderer: RfiClarificationPackRendererPort | None = None,
        blob_vault: CatalogBlobVaultPort | None = None,
        glassbox_compiler: EpistemicGlassboxCompiler | None = None,
        default_lease_token: int = 1,
        base_proposals_by_group: Mapping[str, LiftedClusterProposal] | None = None,
        ensure_cartridge_hydrated_fn: (
            Callable[[UUID, bool], Awaitable[CartridgeEpochMetadata | None]] | None
        ) = None,
    ) -> None:
        if isinstance(default_lease_token, bool) or not isinstance(default_lease_token, int) or default_lease_token < 1:
            raise ValueError("DEFAULT_LEASE_TOKEN_MUST_BE_POSITIVE_INT")
        self._case_repository = case_repository
        self._worm_notary = worm_notary
        self._cartridge_registry = cartridge_registry
        self._job_queue = job_queue
        self._job_wakeup = job_wakeup
        self._rfi_renderer = rfi_renderer
        self._blob_vault = blob_vault
        self._glassbox_compiler = glassbox_compiler or EpistemicGlassboxCompiler()
        self._default_lease_token = default_lease_token
        self._base_proposals_by_group: dict[str, LiftedClusterProposal] = (
            dict(base_proposals_by_group) if base_proposals_by_group is not None else {}
        )
        self._ensure_cartridge_hydrated_fn = ensure_cartridge_hydrated_fn

    async def _ensure_tenant_cartridge_hydrated_async(self, tenant_id: UUID) -> None:
        if self._ensure_cartridge_hydrated_fn is not None:
            await self._ensure_cartridge_hydrated_fn(tenant_id, False)
        elif isinstance(self._cartridge_registry, _AsyncTenantCartridgeHydrator):
            await self._cartridge_registry.ensure_tenant_epoch_hydrated_async(
                tenant_id,
                allow_pre_e0_null=False,
            )

    @staticmethod
    def _assert_author_permission(principal: AuthenticatedPrincipal) -> None:
        if not principal.has_permission(SystemPermission.AUTHOR_AND_REVIEW_QUOTATIONS):
            raise PermissionError("ENGINEER_TURN_ACTION_REQUIRES_AUTHOR_AND_REVIEW_QUOTATIONS")

    @staticmethod
    def evaluate_occ_conflict_rebase_detail(
        *,
        quote_case_uuid: UUID,
        revision_label: str,
        conflict_code: str,
        client_expected_v_live: CompositeVersionVector,
        client_expected_turn_seq: int,
        server_snapshot: LoadedQuoteTurnSnapshot,
        human_target_spec_group_ids: tuple[str, ...],
        server_mutated_spec_group_ids: tuple[str, ...],
        expected_epoch_sha256: str,
    ) -> OccTurnConflictDetail:
        """Build structured 409 OCC detail with deterministic disjoint-rebase eligibility."""
        eligible, overlap = evaluate_disjoint_rebase_eligibility(
            human_target_spec_group_ids=human_target_spec_group_ids,
            server_mutated_spec_group_ids=server_mutated_spec_group_ids,
            expected_v_intake=client_expected_v_live.v_intake,
            server_v_intake=server_snapshot.v_live.v_intake,
            expected_epoch_sha256=expected_epoch_sha256,
            server_epoch_sha256=server_snapshot.epoch_pin.pinned_epoch_sha256,
        )
        return OccTurnConflictDetail(
            quote_case_uuid=quote_case_uuid,
            revision_label=revision_label,
            conflict_code=conflict_code,
            client_expected_v_live=client_expected_v_live,
            client_expected_turn_seq=client_expected_turn_seq,
            server_v_live=server_snapshot.v_live,
            server_turn_seq=server_snapshot.turn_seq,
            server_preemption_epoch=server_snapshot.preemption_epoch,
            server_wal_lsn=WalLsn.parse(server_snapshot.committed_wal_lsn),
            conflicting_spec_group_ids=overlap,
            server_mutated_spec_group_ids=tuple(sorted(set(server_mutated_spec_group_ids))),
            disjoint_rebase_eligible=eligible,
        )

    @staticmethod
    def evaluate_buyer_rfi_trickle_reply(
        *,
        open_items: tuple[SynthesizedRfiQuestionSpec, ...],
        answered_rfi_codes: frozenset[str] | tuple[str, ...],
        severability_verdict: TriOrganSeverabilityVerdict,
        airlock_disposition: str,
        post_ocr_state: str,
    ) -> RfiTrickleUnblockResult:
        """Apply P-15-gated selective group unblocking on partial buyer RFI trickle replies."""
        return evaluate_trickle_reply_unblocking(
            open_items=open_items,
            answered_rfi_codes=answered_rfi_codes,
            severability_verdict=severability_verdict,
            airlock_disposition=airlock_disposition,
            post_ocr_state=post_ocr_state,
        )

    def _run_override_cegar_resolve(
        self,
        *,
        command: OverrideReSolveCommand,
        pinned_epoch_sha256: str,
        family_id_hint: str | None = None,
        base_proposal: LiftedClusterProposal | None = None,
        fluid_name: str | None = None,
        operating_temp_c: Decimal | None = None,
        operating_pressure_bar: Decimal | None = None,
        fluid_sg: Decimal | None = None,
        requires_hazardous_exd: bool | None = None,
    ) -> OverrideReSolveEvaluationReceipt:
        """Execute full-physics CEGAR slot-override re-solve under T0 > HUMAN_LOCKED_OVERRIDE > T1..T5."""
        if not command.spec_group_id.strip():
            raise ValueError("OVERRIDE_SPEC_GROUP_ID_REQUIRED")
        if not command.slot_id.strip():
            raise ValueError("OVERRIDE_SLOT_ID_REQUIRED")
        if not command.override_value.strip():
            raise ValueError("OVERRIDE_VALUE_REQUIRED")

        protective_clause = render_protective_offer_deviation_clause(command.reason_chip)
        effective_base = base_proposal or self._base_proposals_by_group.get(command.spec_group_id)
        selected_family_id = (
            family_id_hint
            or (effective_base.family_id if effective_base is not None else "")
            or ""
        ).strip()
        eff_fluid = (
            fluid_name
            if fluid_name is not None
            else (effective_base.fluid_name if effective_base is not None else "")
        )
        eff_temp = (
            operating_temp_c
            if operating_temp_c is not None
            else (effective_base.operating_temp_c if effective_base is not None else None)
        )
        eff_press = (
            operating_pressure_bar
            if operating_pressure_bar is not None
            else (effective_base.operating_pressure_bar if effective_base is not None else None)
        )
        eff_sg = (
            fluid_sg
            if fluid_sg is not None
            else (effective_base.fluid_sg if effective_base is not None else None)
        )
        eff_req_exd = (
            requires_hazardous_exd
            if requires_hazardous_exd is not None
            else (effective_base.requires_hazardous_exd if effective_base is not None else False)
        )

        synthesized_model_code: str | None = None
        t0_veto_triggered = False
        proofs: list[PhysicsProofWitness] = []
        max_temp_cap_str = "UNSPECIFIED"
        max_press_cap_str = "UNSPECIFIED"
        wetted_moc = command.override_value

        if self._cartridge_registry is not None:
            all_families = self._cartridge_registry.get_all_families()
            family = (
                self._cartridge_registry.get_family_by_id(selected_family_id)
                if selected_family_id
                else None
            )
            if family is None and not selected_family_id:
                slot_matches = [
                    fam
                    for fam in all_families
                    if any(sl.slot_id == command.slot_id for sl in fam.host_slots)
                ]
                if len(slot_matches) == 1:
                    family = slot_matches[0]
                elif len(all_families) == 1:
                    family = all_families[0]
            if family is not None:
                selected_family_id = family.family_id
                merged_tokens = (
                    dict(effective_base.proposed_slot_tokens) if effective_base is not None else {}
                )
                merged_tokens[command.slot_id] = command.override_value
                explicit_slots = tuple(
                    dict.fromkeys(
                        (
                            *(effective_base.explicit_buyer_slots if effective_base is not None else ()),
                            command.slot_id,
                        )
                    )
                )
                abstained_slots = tuple(
                    s
                    for s in (effective_base.abstained_specify_slots if effective_base is not None else ())
                    if s != command.slot_id
                )
                dims_mm = (
                    dict(effective_base.continuous_dims_mm)
                    if effective_base is not None and effective_base.continuous_dims_mm
                    else {}
                )
                proposal = LiftedClusterProposal(
                    cluster_id=command.spec_group_id,
                    family_id=family.family_id,
                    proposed_slot_tokens=merged_tokens,
                    explicit_buyer_slots=explicit_slots,
                    abstained_specify_slots=abstained_slots,
                    open_world_o_descriptions=(
                        dict(effective_base.open_world_o_descriptions)
                        if effective_base is not None and effective_base.open_world_o_descriptions
                        else {}
                    ),
                    fluid_name=eff_fluid,
                    operating_temp_c=eff_temp,
                    operating_pressure_bar=eff_press,
                    fluid_sg=eff_sg,
                    requires_hazardous_exd=eff_req_exd,
                    continuous_dims_mm=dims_mm,
                    tag_numbers=effective_base.tag_numbers if effective_base is not None else (),
                    total_quantity=effective_base.total_quantity if effective_base is not None else 1,
                    coupled_peer_family_id=(
                        effective_base.coupled_peer_family_id if effective_base is not None else None
                    ),
                    coupled_peer_slot_tokens=(
                        dict(effective_base.coupled_peer_slot_tokens or {})
                        if effective_base is not None
                        else {}
                    ),
                )
                compat_rules = self._cartridge_registry.get_fluid_compatibility_rules()
                edges = self._cartridge_registry.get_directed_edges()
                subgrammars = self._cartridge_registry.get_subgrammars()
                mat_nodes = self._cartridge_registry.get_material_nodes()
                physics_env = self._cartridge_registry.get_physics_envelope()

                resolved_moc = ""
                for sl in family.host_slots:
                    if sl.semantic_role in (
                        SlotSemanticRole.WETTED_MATERIAL_ROLE,
                        SlotSemanticRole.CHAMBER_MATERIAL_ROLE,
                        SlotSemanticRole.FLOAT_DISPLACER_ROLE,
                    ):
                        tok = merged_tokens.get(sl.slot_id)
                        if tok:
                            opt = next((o for o in sl.options if o.code_token == tok), None)
                            resolved_moc = (
                                opt.material_tag
                                if opt is not None and opt.material_tag
                                else tok
                            )
                            break
                if resolved_moc:
                    wetted_moc = resolved_moc
                mat_node = mat_nodes.get(wetted_moc) or SideACoupledPhysicsSolver.get_material_node(wetted_moc)
                is_polymer_breach = bool(
                    mat_node is not None
                    and mat_node.structural_class.upper().startswith("POLYMER")
                    and mat_node.max_operating_temp_c is not None
                    and eff_temp is not None
                    and eff_temp > mat_node.max_operating_temp_c
                )
                is_flat_glass = any("VISIBLE" in r.derived_output_slot.upper() for r in family.dimensional_rules)
                is_mag_float = family.min_float_sg is not None
                cc_mm = dims_mm.get("center_to_center_mm")
                if cc_mm is None and dims_mm:
                    cc_mm = next(iter(dims_mm.values()))

                phys_eval = SideACoupledPhysicsSolver.evaluate_coupled_vessel_physics(
                    is_steam_service=SideACoupledPhysicsSolver.is_vapor_saturation_coupled(eff_fluid),
                    is_flat_glass_gauge=is_flat_glass,
                    is_magnetic_float_gauge=is_mag_float,
                    is_unknown_proprietary_fluid=False,
                    is_polymer_thermal_breach=is_polymer_breach,
                    operating_pressure_bar=eff_press,
                    operating_temp_c=eff_temp,
                    fluid_sg=eff_sg,
                    center_to_center_mm=cc_mm,
                    physics=physics_env,
                )
                haz_flag = CognitiveAttentionPolicy().hazardous_capability_flag
                eff_exd_needed = eff_req_exd and HermeticCegarSynthesizer._assembly_has_enclosure_role(
                    family, merged_tokens, subgrammars, haz_flag
                )
                cand_has_exd = HermeticCegarSynthesizer._candidate_has_capability(
                    family, merged_tokens, haz_flag, subgrammars=subgrammars
                )
                direct_cone = CoupledPhysicsConeEvaluator.evaluate(
                    family=family,
                    candidate_model_code=f"{family.prefix_token or family.family_id}-{command.override_value}",
                    wetted_material=wetted_moc,
                    fluid_name=eff_fluid,
                    operating_temp_c=eff_temp if eff_temp is not None else phys_eval.derived_saturation_temp_c,
                    operating_pressure_bar=eff_press,
                    fluid_sg=eff_sg if eff_sg is not None else phys_eval.derived_fluid_sg,
                    requires_hazardous_exd=eff_exd_needed,
                    candidate_has_exd=cand_has_exd,
                    coupled_peer_ok=True,
                    compat_rules=compat_rules,
                    edges=edges,
                )
                synthesized = HermeticCegarSynthesizer.synthesize_cluster(
                    proposal=proposal,
                    family=family,
                    compat_rules=compat_rules,
                    edges=edges,
                    subgrammars=subgrammars,
                )
                synthesized_model_code = synthesized.selected_model_code
                t0_veto_triggered = (
                    phys_eval.requires_rfi_quarantine
                    or (not direct_cone.feasible_in_cone)
                    or (not synthesized.safety_veto_passed)
                )
                if family.max_family_temp_c is not None:
                    max_temp_cap_str = str(family.max_family_temp_c)
                if family.max_family_pressure_bar is not None:
                    max_press_cap_str = str(family.max_family_pressure_bar)
                proofs.append(
                    PhysicsProofWitness(
                        rule_or_formula_id=f"CEGAR_OVERRIDE:{family.family_id}:{command.slot_id}",
                        constraint_domain=PhysicsConstraintDomain.PT_DERATING,
                        lhs_expression=f"override({command.slot_id}={command.override_value})",
                        lhs_value=Decimal("0") if t0_veto_triggered else Decimal("1"),
                        comparator="==",
                        rhs_value=Decimal("1"),
                        satisfied=(not t0_veto_triggered),
                        human_summary=(
                            f"Full-physics CEGAR re-solve for {command.spec_group_id} slot "
                            f"{command.slot_id}={command.override_value} yielded {synthesized_model_code}."
                        ),
                    )
                )

        effective_family_id = selected_family_id or "UNBOUND_FAMILY"
        premise_hash = PremiseConstraintHash.compute_slot_bound(
            slot_id=command.slot_id,
            pinned_epoch_sha256=pinned_epoch_sha256,
            family_id=effective_family_id,
            wetted_material_code=wetted_moc,
            fluid_regime=eff_fluid or "OVERRIDE_SPECIFIED",
            max_temp_cap_c=max_temp_cap_str,
            max_pressure_cap_bar=max_press_cap_str,
        )
        return OverrideReSolveEvaluationReceipt(
            spec_group_id=command.spec_group_id,
            slot_id=command.slot_id,
            override_value=command.override_value,
            precedence_rank=(
                OverridePrecedenceRank.T0_SAFETY_PHYSICS_INVARIANT
                if t0_veto_triggered
                else OverridePrecedenceRank.HUMAN_LOCKED_OVERRIDE
            ),
            premise_constraint_hash=premise_hash.digest_hex,
            protective_deviation_clause=protective_clause,
            synthesized_model_code=synthesized_model_code,
            t0_safety_veto_triggered=t0_veto_triggered,
            physics_proofs=tuple(proofs),
        )

    async def _enqueue_deferred_batch_turn_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        quote_case_uuid: UUID,
        revision_label: str,
        action_kind: InstantDrainActionKind,
        rejection_reason: str,
        target_groups: tuple[str, ...],
        idempotency_key: str,
    ) -> UUID | None:
        if self._job_queue is None:
            # Nothing can pick the action up, so the caller must not be told it is queued.
            raise RuntimeError("DEFERRED_ENGINEER_ACTION_REQUIRES_JOB_QUEUE")
        trace_id_hex = uuid4().hex
        action_sha256 = hashlib.sha256(
            f"{principal.tenant_id}:{quote_case_uuid}:{revision_label}:{idempotency_key}:{rejection_reason}".encode(
                "utf-8"
            )
        ).hexdigest()
        batch_input = EnqueueBatchInput(
            batch_id=quote_case_uuid,
            tenant_id=principal.tenant_id,
            created_by_oid=principal.entra_oid,
            created_by_display=principal.display_name,
            batch_label=f"demand-turn-action:{quote_case_uuid}:{revision_label}",
            execution_mode=BatchExecutionMode.KEDA_ACA_JOB,
            w3c_traceparent=f"00-{trace_id_hex}-0000000000000001-01",
            batch_kind="DEMAND_RFQ_TURN",
            items=(
                NewFencedJobItemInput(
                    item_index=0,
                    item_label=f"{action_kind.value}:{rejection_reason}",
                    source_kind="COPILOT_SYNTHESIS_TURN",
                    file_sha256=action_sha256,
                    total_units=max(1, len(target_groups)),
                    priority=0,
                    claim_check_uri=None,
                ),
            ),
        )
        _batch_str, jobs = await self._job_queue.enqueue_batch(batch_input)
        enqueued_job_id = UUID(jobs[0].job_id) if jobs else None
        if self._job_wakeup is not None:
            mono_dec = Decimal(time.monotonic_ns()) / Decimal(1_000_000_000)
            await self._job_wakeup.request_debounced_job_start_async(
                tenant_id=principal.tenant_id,
                job_kind=DirectWakeupJobKind.DEMAND_RFQ.value,
                monotonic_now_seconds=mono_dec,
            )
        return enqueued_job_id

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
        override_base_proposal: LiftedClusterProposal | None = None,
    ) -> CommittedTurnReceipt:
        """Resolve an engineer assist card, directive, RFI promotion, or CEGAR override with 7-slot CAS."""
        self._assert_author_permission(principal)
        if (amber_selection_mark_id is None) != (amber_selection_state is None):
            raise ValueError("AMBER_SELECTION_MARK_AND_STATE_MUST_PAIR")
        if amber_selection_mark_id is not None and not amber_selection_mark_id.strip():
            raise ValueError("AMBER_SELECTION_MARK_ID_BLANK")

        tenant_id_vo = TenantId.from_any(principal.tenant_id)
        snap = await self._case_repository.load_case_for_turn_async(
            tenant_id=tenant_id_vo,
            quote_case_uuid=quote_case_uuid,
            revision_label=revision_label,
        )
        if snap is None:
            raise LookupError(f"QUOTE_CASE_REVISION_NOT_FOUND:{quote_case_uuid}:{revision_label}")

        if snap.lifecycle_stage is LifecycleStage.S8_FROZEN_PROPOSAL_ISSUED:
            raise PermissionError("FROZEN_S8_REVISION_IMMUTABLE_USE_FORK_QUOTE_REVISION")
        if snap.epoch_pin is None:
            raise LookupError(f"ACTIVE_CARTRIDGE_EPOCH_REQUIRED:{principal.tenant_id}")

        await self._ensure_tenant_cartridge_hydrated_async(principal.tenant_id)

        if expected_preemption_epoch is not None and expected_preemption_epoch != snap.preemption_epoch:
            return CommittedTurnReceipt(
                committed=False,
                conflict_code="PREEMPTION_EPOCH_MISMATCH",
                quote_case_uuid=quote_case_uuid,
                revision_label=revision_label,
                committed_turn_seq=snap.turn_seq,
                v_live=snap.v_live,
                turn_status=snap.turn_exec_status,
                committed_wal_lsn=snap.committed_wal_lsn,
                worm_row_chain_sha256=snap.latest_worm_chain_sha256,
                idempotent_replay=False,
            )

        if isinstance(action_command, OverrideReSolveCommand):
            if action_command.quote_case_uuid != quote_case_uuid or action_command.revision_label != revision_label:
                raise ValueError("OVERRIDE_COMMAND_CASE_OR_REVISION_MISMATCH")
            resolved_targets: tuple[str, ...] = tuple(
                sorted({*target_spec_group_ids, action_command.spec_group_id})
            )
        else:
            resolved_targets = tuple(sorted(g.strip() for g in target_spec_group_ids if g.strip()))

        action_kind = _classify_instant_drain_action(action_command)
        effective_idem_key = (
            idempotency_key.strip()
            if idempotency_key and idempotency_key.strip()
            else _build_default_idempotency_key(
                quote_case_uuid=quote_case_uuid,
                revision_label=revision_label,
                expected_turn_seq=expected_turn_seq,
                action_command=action_command,
            )
        )

        dispatch_decision: MediatorTurnDispatchDecision = evaluate_instant_drain_admission(
            InstantDrainAdmissionRequest(
                action_kind=action_kind,
                affected_group_count=len(resolved_targets),
                requires_subprocess_or_ocr=False,
                requires_llm_or_critic=False,
                requires_document_render=False,
                expected_v_live=expected_v_live,
                observed_wal_lsn=WalLsn.parse(snap.committed_wal_lsn),
            )
        )
        if not dispatch_decision.use_instant_drain:
            reason = dispatch_decision.rejection_reason_if_queued or "DEFERRED_TO_ASYNC_WORKER"
            await self._enqueue_deferred_batch_turn_async(
                principal=principal,
                quote_case_uuid=quote_case_uuid,
                revision_label=revision_label,
                action_kind=action_kind,
                rejection_reason=reason,
                target_groups=resolved_targets,
                idempotency_key=effective_idem_key,
            )
            return CommittedTurnReceipt(
                committed=False,
                conflict_code=reason,
                quote_case_uuid=quote_case_uuid,
                revision_label=revision_label,
                committed_turn_seq=snap.turn_seq,
                v_live=snap.v_live,
                turn_status=TurnExecutionStatus.QUEUED,
                committed_wal_lsn=snap.committed_wal_lsn,
                worm_row_chain_sha256=snap.latest_worm_chain_sha256,
                idempotent_replay=False,
            )

        prior_env = snap.latest_glassbox_envelope
        prior_cards: tuple[EngineerAssistPromptCard, ...] = (
            prior_env.prioritized_human_actions if prior_env is not None else ()
        )
        prior_attrs: tuple[AppliedFeedbackAttribution, ...] = (
            prior_env.applied_feedback_learnings if prior_env is not None else ()
        )
        prior_proofs: tuple[PhysicsProofWitness, ...] = (
            prior_env.physics_proofs if prior_env is not None else ()
        )
        prior_radar = prior_env.blind_spot_radar if prior_env is not None else ()
        prior_citations = prior_env.causal_citations if prior_env is not None else ()

        summary_lines: list[str] = []
        updated_cards: list[EngineerAssistPromptCard] = list(prior_cards)
        updated_attrs: list[AppliedFeedbackAttribution] = list(prior_attrs)
        updated_proofs: list[PhysicsProofWitness] = list(prior_proofs)
        mutated_groups: set[str] = set(resolved_targets)
        outbox_event_type: str | None = None
        outbox_payload_obj: dict[str, object] | None = None
        worm_entry_kind = "ENGINEER_ASSIST_TURN_COMMIT"
        next_v_live = expected_v_live.bump_slot("v_bom")
        promote_to_rfi = False
        next_plan = "Continue engineer review toward frozen proposal issuance."

        if isinstance(action_command, OverrideReSolveCommand):
            worm_entry_kind = "ENGINEER_OVERRIDE_RESOLVE_COMMIT"
            with bind_tenant_execution_context(
                tenant_id_vo,
                pinned_epoch_sha256=snap.epoch_pin.pinned_epoch_sha256,
            ):
                override_receipt = self._run_override_cegar_resolve(
                    command=action_command,
                    pinned_epoch_sha256=snap.epoch_pin.pinned_epoch_sha256,
                    base_proposal=override_base_proposal,
                )
            if override_receipt.t0_safety_veto_triggered:
                raise PermissionError(
                    f"T0_SAFETY_PHYSICS_INVARIANT_BLOCKS_OVERRIDE:{action_command.spec_group_id}:{action_command.slot_id}"
                )
            updated_proofs.extend(override_receipt.physics_proofs)
            mutated_groups.add(action_command.spec_group_id)
            summary_lines.append(
                f"Applied CEGAR override {action_command.slot_id}={action_command.override_value} on "
                f"{action_command.spec_group_id} (H_premise={override_receipt.premise_constraint_hash[:16]})."
            )
            if override_receipt.protective_deviation_clause is not None:
                summary_lines.append(override_receipt.protective_deviation_clause)
            updated_cards = [
                card
                for card in updated_cards
                if card.spec_group_id != action_command.spec_group_id
            ]
        else:
            if action_command.excluded_attribution_id is not None:
                target_attr_id = action_command.excluded_attribution_id.strip()
                matched_idx: int | None = None
                for idx, attr in enumerate(updated_attrs):
                    if attr.source_record_id == target_attr_id:
                        matched_idx = idx
                        break
                if matched_idx is not None:
                    target_attr = updated_attrs[matched_idx]
                    self._glassbox_compiler.assert_exclusion_allowed(target_attr)
                    updated_attrs[matched_idx] = replace(
                        target_attr,
                        control_state=AttributionControlState.EXCLUDED_FOR_THIS_ENQUIRY,
                    )
                    mutated_groups.update(target_attr.affected_spec_group_ids)
                    summary_lines.append(
                        f"Excluded non-safety attribution {target_attr_id} strictly for this enquiry."
                    )
                else:
                    summary_lines.append(
                        f"Recorded enquiry-local exclusion preference for attribution {target_attr_id}."
                    )
                worm_entry_kind = "ENGINEER_PRECEDENT_EXCLUSION_COMMIT"

            if action_command.directive_kind is not None:
                scalar_arg = (action_command.selected_choice_value or action_command.engineer_note or "").strip()
                directive_targets = (
                    ()
                    if action_command.directive_kind is SteeringCommandKind.SET_PACE_MODE
                    else resolved_targets
                )
                if action_command.directive_kind is SteeringCommandKind.SET_PACE_MODE and not scalar_arg:
                    scalar_arg = CopilotPaceMode.GUIDED_COPILOT.value
                directive = EngineerSteeringDirective(
                    directive_id=action_command.action_id,
                    command_kind=action_command.directive_kind,
                    target_spec_group_ids=directive_targets,
                    scalar_argument=scalar_arg,
                    issued_by_oid=principal.entra_oid,
                )
                mutated_groups.update(directive.target_spec_group_ids)
                next_v_live = expected_v_live.bump_slot("v_compliance")
                summary_lines.append(
                    f"Applied structured steering directive {directive.command_kind.value} "
                    f"(arg={directive.scalar_argument or 'NONE'})."
                )
                worm_entry_kind = "ENGINEER_STEERING_DIRECTIVE_COMMIT"

            if action_command.promote_to_buyer_rfi:
                promote_to_rfi = True
                target_prompt_str = (
                    str(action_command.target_assist_prompt_id)
                    if action_command.target_assist_prompt_id is not None
                    else None
                )
                rfi_cards = tuple(
                    card
                    for card in updated_cards
                    if (target_prompt_str is None or card.prompt_id == target_prompt_str)
                    and card.allow_promote_to_buyer_rfi
                )
                candidates: list[RfiCandidateGap] = []
                for card in rfi_cards:
                    tags = card.affected_tag_numbers or ("UNASSIGNED-TAG",)
                    for tag in tags:
                        candidates.append(
                            RfiCandidateGap(
                                spec_group_id=card.spec_group_id,
                                topic_code=card.reason_kind.value,
                                missing_or_conflicting_slot_id=card.prompt_id,
                                tag_number=tag,
                                quantity=1,
                                question_text=card.question_headline,
                                engineering_impact_note=card.engineering_context,
                                source_doc_citation=(
                                    card.citations[0].document_label if card.citations else "BUYER_RFQ"
                                ),
                            )
                        )
                if not candidates:
                    fallback_group = resolved_targets[0] if resolved_targets else "GROUP-GENERAL"
                    candidates.append(
                        RfiCandidateGap(
                            spec_group_id=fallback_group,
                            topic_code="MISSING_MANDATORY_FACT",
                            missing_or_conflicting_slot_id=str(action_command.action_id),
                            tag_number="GENERAL",
                            quantity=1,
                            question_text=action_command.engineer_note.strip()
                            or "Please clarify open technical specification requirement.",
                            engineering_impact_note="Required prior to final quotation release.",
                            source_doc_citation="BUYER_RFQ",
                        )
                    )
                synthesized_rfi = synthesize_consolidated_rfi_questions(tuple(candidates))
                rfi_items = tuple(
                    ConsolidatedRfiQuestionItem(
                        rfi_item_id=uuid5(NAMESPACE_URL, f"{quote_case_uuid}:{revision_label}:{q.rfi_code}"),
                        rfi_code=q.rfi_code,
                        spec_group_id=q.spec_group_id,
                        affected_tag_numbers=q.affected_tag_numbers,
                        affected_quantity_total=q.affected_quantity_total,
                        topic_code=q.topic_code,
                        missing_or_conflicting_slot_id=q.missing_or_conflicting_slot_id,
                        question_text=q.question_text,
                        engineering_impact_note=q.engineering_impact_note,
                        source_doc_citation=q.source_doc_citation,
                        status=RfiItemStatus.OPEN_AWAITING_BUYER,
                    )
                    for q in synthesized_rfi
                )
                rfi_draft_blob_uri: str | None = None
                if self._rfi_renderer is not None and self._blob_vault is not None:
                    rendered_pack = self._rfi_renderer.render_rfi_pack_bytes(
                        rfi_pack_id=action_command.action_id,
                        rfi_pack_seq=1,
                        quote_reference_code=snap.external_case_ref,
                        buyer_display_name="BUYER",
                        items=rfi_items,
                        export_format=RfiExportFormat.DOCX,
                    )
                    draft_key = build_rfi_draft_blob_key(
                        tenant_id=principal.tenant_id,
                        quote_case_uuid=quote_case_uuid,
                        content_sha256=rendered_pack.content_sha256,
                        export_format=RfiExportFormat.DOCX,
                    )
                    receipt_blob = await self._blob_vault.put_claim_check_blob(
                        container_name=SANITIZED_VAULT_CONTAINER,
                        content_bytes=rendered_pack.content_bytes,
                        content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                        blob_name_override=draft_key,
                        tenant_id=principal.tenant_id,
                    )
                    rfi_draft_blob_uri = receipt_blob.claim_check_uri

                outbox_event_type = "RFI_PACK_RENDER_REQUESTED"
                outbox_payload_obj = {
                    "quote_case_uuid": str(quote_case_uuid),
                    "revision_label": revision_label,
                    "rfi_codes": [q.rfi_code for q in synthesized_rfi],
                    "rfi_draft_blob_uri": rfi_draft_blob_uri,
                }
                next_v_live = expected_v_live.bump_slot("v_compliance")
                summary_lines.append(
                    f"Promoted {len(synthesized_rfi)} deduplicated buyer RFI question(s) to clarification pack."
                )
                next_plan = "Await P-15-admitted buyer RFI reply to unblock stalled specification groups."
                worm_entry_kind = "ENGINEER_PROMOTE_BUYER_RFI_COMMIT"

            if action_command.target_assist_prompt_id is not None:
                prompt_id_str = str(action_command.target_assist_prompt_id)
                retained_cards: list[EngineerAssistPromptCard] = []
                resolved_card: EngineerAssistPromptCard | None = None
                for card in updated_cards:
                    if card.prompt_id == prompt_id_str:
                        resolved_card = card
                    else:
                        retained_cards.append(card)
                if resolved_card is None:
                    # Nothing is signed or committed for a prompt that is not on the current turn.
                    raise LookupError(f"ENGINEER_ASSIST_PROMPT_NOT_FOUND:{prompt_id_str}")
                updated_cards = retained_cards
                mutated_groups.add(resolved_card.spec_group_id)
                choice_label = action_command.selected_choice_value or "CONFIRMED"
                summary_lines.append(
                    f"Resolved engineer assist prompt {prompt_id_str} with selection {choice_label}."
                )

            if amber_selection_mark_id is not None and amber_selection_state is not None:
                summary_lines.append(
                    f"Recorded amber visual selection mark {amber_selection_mark_id}={amber_selection_state}."
                )

            if not summary_lines:
                summary_lines.append(
                    f"Committed engineer turn action {action_command.action_id} preserving untouched sibling groups."
                )

        next_turn_seq = expected_turn_seq + 1
        next_status = (
            TurnExecutionStatus.AWAITING_ENGINEER_ASSIST
            if (updated_cards or promote_to_rfi)
            else TurnExecutionStatus.READY_FOR_REVIEW
        )
        next_lifecycle_stage = _compute_next_lifecycle_stage(
            current_stage=snap.lifecycle_stage,
            promote_to_rfi=promote_to_rfi,
            remaining_cards_count=len(updated_cards),
        )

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
            quote_case_uuid=quote_case_uuid,
            revision_label=revision_label,
            turn_seq=next_turn_seq,
            v_live=next_v_live,
            turn_status=next_status,
            deterministic_summary_lines=tuple(summary_lines),
            citation_receipts=citation_receipts,
            physics_proofs=tuple(updated_proofs),
            applied_feedback_learnings=tuple(updated_attrs),
            what_agent_plans_next=next_plan,
            prioritized_human_actions=tuple(updated_cards),
            blind_spot_radar=prior_radar,
        )

        envelope_bytes = _serialize_glassbox_summary_bytes(compiled_envelope)
        envelope_sha256 = hashlib.sha256(envelope_bytes).hexdigest()
        claim_check_overflow: ClaimCheckOverflowReceipt | None = None
        if self._glassbox_compiler.requires_claim_check_overflow(len(envelope_bytes)):
            if self._blob_vault is None:
                raise RuntimeError("GLASSBOX_CLAIM_CHECK_OVERFLOW_REQUIRES_BLOB_VAULT")
            blob_key = build_turn_claim_check_blob_key(
                tenant_id=principal.tenant_id,
                quote_case_uuid=quote_case_uuid,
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
                quote_case_uuid=quote_case_uuid,
                container_name=SANITIZED_VAULT_CONTAINER,
                blob_key=stored.blob_name,
                compressed_sha256=stored.sha256_hex,
                uncompressed_byte_length=len(envelope_bytes),
                compressed_byte_length=stored.byte_length,
            )

        signable_payload = canonicalize_jcs_bytes(
            {
                "actor_entra_oid": str(principal.entra_oid),
                "envelope_sha256": envelope_sha256,
                "expected_turn_seq": expected_turn_seq,
                "idempotency_key": effective_idem_key,
                "mutated_spec_group_ids": sorted(mutated_groups),
                "next_lifecycle_stage": next_lifecycle_stage.value,
                "next_v_live": list(next_v_live.as_tuple()),
                "prev_worm_chain_sha256": snap.latest_worm_chain_sha256,
                "quote_case_uuid": str(quote_case_uuid),
                "revision_label": revision_label,
                "tenant_id": str(principal.tenant_id),
                "worm_entry_kind": worm_entry_kind,
            }
        )
        notary_key_id, _pub_hex, ed25519_sig_hex = self._worm_notary.sign_jcs_payload_raw(
            signable_payload
        )

        outbox_json = (
            canonicalize_jcs_bytes(outbox_payload_obj).decode("utf-8")
            if outbox_payload_obj is not None
            else None
        )
        updated_sub = UpdatedQuoteSubAggregates(
            next_v_live=next_v_live,
            next_turn_status=next_status,
            next_lifecycle_stage=next_lifecycle_stage,
            expected_preemption_epoch=snap.preemption_epoch,
            notary_key_id=notary_key_id,
            notary_ed25519_sig_hex=ed25519_sig_hex,
            mutated_spec_group_ids=tuple(sorted(mutated_groups)),
            sub_aggregate_digest_sha256=envelope_sha256,
            worm_entry_kind=worm_entry_kind,
            proposer_auth_mode=principal.auth_scheme,
            expected_prev_worm_sha256=snap.latest_worm_chain_sha256,
            claim_check_overflow=claim_check_overflow,
            outbox_event_type=outbox_event_type,
            outbox_payload_jcs_json=outbox_json,
        )

        return await self._case_repository.commit_copilot_turn_cas_async(
            tenant_id=tenant_id_vo,
            quote_case_uuid=quote_case_uuid,
            revision_label=revision_label,
            expected_v_live=expected_v_live,
            expected_turn_seq=expected_turn_seq,
            lease_token=self._default_lease_token,
            updated_sub_aggregates=updated_sub,
            glassbox_envelope=compiled_envelope,
            idempotency_key=effective_idem_key,
        )


__all__: tuple[str, ...] = (
    "OverrideReSolveEvaluationReceipt",
    "ResolveEngineerAssistUseCase",
    "SANITIZED_VAULT_CONTAINER",
)

"""Ring 3B Use Case: Multi-Line Customer RFQ Intake & Synthesis (`demand_rfq_intake.py`).

Orchestrates multi-line customer technical RFQ specifications through:
- `ContractedSkillPlaybook` (Hoare-contracted skill header)
- `PrefixInvariantAttentionFrame` (4-Zone prompt-cache frame)
- `SideACoupledPhysicsSolver` (coupled steam/pad/buoyancy/collapse/quarantine physics)
- `HermeticCegarSynthesizer` (`SemiringPathResolver` counterexample-guided cone synthesis)
- `ApplicationTurnMediator` (7-Beat synthesis turn + Beat-6/7 Notary/WORM commit)
- `VerifiedQuoteTurnCommitPort` & `BuyerTurnaroundSheetFillerPort` (`0` adapter imports)
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from decimal import Decimal
import hashlib
import json
import re
from uuid import UUID

from src.core.contexts.proposal_closure.aggregates import (
    RenderedArtifactBundle,
    WholeQuoteAggregateState,
)
from src.core.contexts.proposal_closure.output_template_contracts import (
    BuyerTurnaroundCellMapping,
    BuyerTurnaroundFillReport,
)
from src.core.ports.driven.proposal_template_ports import BuyerTurnaroundSheetFillerPort
from src.core.ports.driven.quotation_driven_ports import (
    CartridgeRegistryPort,
    DualGraphRetrievalPort,
    GuardrailNotarySidecarPort,
)
from src.core.ports.driven.unit_of_work_and_security_ports import (
    VerifiedQuoteTurnCommitPort,
)
from src.core.ports.driving.quotation_driving_ports import (
    DemandRfqIntakeUseCasePort,
    DemandRfqLineEvaluation,
    DemandRfqLineInput,
    DemandRfqLineRequest,
    DemandRfqTurnOutcome,
)
from src.core.shared_kernel.constitutional_walls import WALL_1_COMMERCIAL_SCOPE_NOTICE
from src.core.shared_kernel.identity_and_governance import (
    MAX_SAFETY_SIGN_AUTH_AGE_SECONDS,
    StepUpPrincipalAttestation,
    SystemRole,
)
from src.core.shared_kernel.primitives import (
    ApprovalGrant,
    FrozenQuoteSnapshot,
    JsonObject,
    SlotEpistemicModality,
    SlotSemanticRole,
)
from src.core.systems.catalog_ontology_engine import FamilyOntologySchema
from src.core.systems.configuration_synthesis_engine import (
    HermeticCegarSynthesizer,
    InstrumentTagScheduleCompactor,
    LiftedClusterProposal,
    PrefixInvariantAttentionFrame,
    PrunedDualGraphSlice,
    RawTagRequirement,
)
from src.core.systems.quotation_lifecycle_engine import (
    LifecycleStage,
    QuotationLifecycleStateMachine,
)
from src.core.systems.skill_playbook_engine import ContractedSkillPlaybook
from src.core.systems.specification_compliance_engine import (
    ComplianceRegime,
    DeonticComplianceVerdict,
    DeonticModality,
    LineItemSpecificationCluster,
    SideACoupledPhysicsSolver,
    VerdictState,
)
from src.core.use_cases.quotation.turn_mediator import ApplicationTurnMediator


def build_default_demand_rfq_playbook(applicable_families: Sequence[str]) -> ContractedSkillPlaybook:
    """Constructs the Hoare-contracted skill playbook header for Demand-Side RFQ synthesis."""
    fam_tuple = tuple(sorted({f.strip().upper() for f in applicable_families if f.strip()})) or ("*",)
    return ContractedSkillPlaybook(
        skill_slug="demand-rfq-technical-synthesis",
        display_title="Demand-Side Technical RFQ Synthesis Playbook",
        target_guild_cell="TECHNICAL_ENGINEERING_SYNTHESIS",
        applicable_family_codes=fam_tuple,
        stage1_manifest_summary="Lift customer RFQ duty into cartridge slot assignments under coupled physics cone.",
        stage2_hoare_sop_markdown=(
            "PRE: Admitted technical RFQ lines bound to sealed cartridge epoch.\n"
            "STEP 1: Evaluate coupled vessel physics and quarantine unmapped fluids.\n"
            "STEP 2: Synthesize admissible model codes via counterexample-guided cone.\n"
            "POST: Emit verified technical clusters with deferred commercial abstention."
        ),
        allowed_capability_ports=("cpq_rule_graph.read", "cartridge_retrieval.search"),
        precondition_predicates=("cartridge_epoch_pinned", "technical_scope_only_v1"),
        guaranteed_output_slots=("selected_model_code", "premise_constraint_hash"),
        max_reasoning_cycles=2,
        allow_live_self_mutation=False,
    )


class DemandRfqIntakeUseCase(DemandRfqIntakeUseCasePort):
    """Stateless Use Case driving `ApplicationTurnMediator`, `VerifiedQuoteTurnCommitPort` & `BuyerTurnaroundSheetFillerPort`."""

    def __init__(
        self,
        *,
        cartridge_port: CartridgeRegistryPort,
        dual_graph_port: DualGraphRetrievalPort,
        mediator: ApplicationTurnMediator,
        verified_turn_commit_port: VerifiedQuoteTurnCommitPort | None = None,
        turnaround_sheet_filler_port: BuyerTurnaroundSheetFillerPort | None = None,
        notary_port: GuardrailNotarySidecarPort | None = None,
    ) -> None:
        self._cartridge = cartridge_port
        self._dual_graph = dual_graph_port
        self._mediator = mediator
        self._verified_commit = verified_turn_commit_port
        self._sheet_filler = turnaround_sheet_filler_port
        self._notary = notary_port

    def _select_family_for_line(self, line: DemandRfqLineInput) -> FamilyOntologySchema:
        all_families = self._cartridge.get_all_families()
        if not all_families:
            raise ValueError("Active cartridge ontology contains zero product families.")
        if line.family_id:
            explicit = self._cartridge.get_family_by_id(line.family_id.strip().upper())
            if explicit is not None:
                return explicit
        raw_upper = line.raw_specification.upper()
        for fam in sorted(all_families, key=lambda item: (-len(item.family_id), item.family_id)):
            pattern = rf"(?<![A-Z0-9]){re.escape(fam.family_id.upper())}(?![A-Z0-9])"
            if re.search(pattern, raw_upper):
                return fam
        lattice = self._cartridge.get_lexical_lattice()
        canon_fam, _, _ = lattice.resolve_canonical_concept(line.raw_specification, namespace="FAMILY")
        if canon_fam:
            resolved = self._cartridge.get_family_by_id(canon_fam)
            if resolved is not None:
                return resolved
        raise ValueError(f"AMBIGUOUS_OR_UNKNOWN_PRODUCT_FAMILY:{line.line_id}")

    def _resolve_line_material(self, line: DemandRfqLineInput, family: FamilyOntologySchema) -> str:
        lattice = self._cartridge.get_lexical_lattice()
        if line.wetted_material.strip():
            canon_moc, _, _ = lattice.resolve_canonical_concept(line.wetted_material, namespace="MATERIAL")
            return canon_moc or line.wetted_material.strip().upper()
        for slot_node in family.host_slots:
            if slot_node.semantic_role is SlotSemanticRole.WETTED_MATERIAL_ROLE:
                chosen_tok = line.proposed_slot_tokens.get(slot_node.slot_id) or slot_node.default_code_token
                for opt in slot_node.options:
                    if opt.code_token == chosen_tok and opt.material_tag:
                        return opt.material_tag
        return ""

    def execute_rfq_intake_turn(
        self,
        *,
        quote_case_id: str,
        lines: Sequence[DemandRfqLineInput],
        engineer_id: str = "ENG-RFQ-01",
        commit_stage8: bool = False,
        playbook: ContractedSkillPlaybook | None = None,
        approval_signer_fn: Callable[..., ApprovalGrant] | None = None,
        stepup_attestation: StepUpPrincipalAttestation | None = None,
    ) -> DemandRfqTurnOutcome:
        if not lines:
            raise ValueError("RFQ intake requires at least one technical line item.")
        if commit_stage8:
            # Sealing a frozen proposal needs a fresh, revocation-checked step-up by a real
            # quotation engineer; the signer identity comes from that attestation.
            if stepup_attestation is None:
                raise PermissionError("STEP_UP_ATTESTATION_REQUIRED_FOR_STAGE8_COMMIT")
            if not stepup_attestation.revocation_checked_fail_closed:
                raise PermissionError("STEP_UP_REVOCATION_CHECK_REQUIRED_FOR_STAGE8_COMMIT")
            if (
                isinstance(stepup_attestation.auth_age_seconds, bool)
                or not isinstance(stepup_attestation.auth_age_seconds, int)
                or not 0 <= stepup_attestation.auth_age_seconds <= MAX_SAFETY_SIGN_AUTH_AGE_SECONDS
            ):
                raise PermissionError("STEP_UP_EXPIRED_FOR_STAGE8_COMMIT")
            if SystemRole.QUOTATION_ENGINEER not in stepup_attestation.effective_roles:
                raise PermissionError("QUOTATION_ENGINEER_ROLE_REQUIRED_FOR_STAGE8_COMMIT")
            engineer_id = str(stepup_attestation.entra_oid)

        stage_s1 = LifecycleStage.S1_ENQUIRY_INGESTED
        stage_s2 = QuotationLifecycleStateMachine.validate_transition(
            stage_s1,
            LifecycleStage.S2_CLASSIFIED_AND_TRIAGED,
        )
        stage_s4 = QuotationLifecycleStateMachine.validate_transition(
            stage_s2,
            LifecycleStage.S4_TECHNICAL_SYNTHESIS_DRAFT,
        )
        visited: list[LifecycleStage] = [stage_s1, stage_s2, stage_s4]

        epoch_meta = self._cartridge.get_active_epoch_metadata()
        all_families = self._cartridge.get_all_families()
        eff_playbook = playbook or build_default_demand_rfq_playbook([f.family_id for f in all_families[:8]])
        compat_rules = self._cartridge.get_fluid_compatibility_rules()
        edges = self._cartridge.get_directed_edges()
        subgrammars = self._cartridge.get_subgrammars()
        physics_env = self._cartridge.get_physics_envelope()
        mat_nodes = self._cartridge.get_material_nodes()

        clusters: list[LineItemSpecificationCluster] = []
        verdicts: list[DeonticComplianceVerdict] = []
        evaluations: list[DemandRfqLineEvaluation] = []

        for idx, line in enumerate(lines):
            fam = self._select_family_for_line(line)
            wetted_moc = self._resolve_line_material(line, fam)
            mat_node = mat_nodes.get(wetted_moc)
            is_polymer_breach = bool(
                mat_node is not None
                and mat_node.structural_class.upper().startswith("POLYMER")
                and mat_node.max_operating_temp_c is not None
                and line.operating_temp_c is not None
                and line.operating_temp_c > mat_node.max_operating_temp_c
            )
            is_flat_glass = any("VISIBLE" in r.derived_output_slot.upper() for r in fam.dimensional_rules)
            is_mag_float = fam.min_float_sg is not None

            phys_eval = SideACoupledPhysicsSolver.evaluate_coupled_vessel_physics(
                is_steam_service=line.steam_service,
                is_flat_glass_gauge=is_flat_glass,
                is_magnetic_float_gauge=is_mag_float,
                is_unknown_proprietary_fluid=line.unknown_proprietary_fluid,
                is_polymer_thermal_breach=is_polymer_breach,
                operating_pressure_bar=line.operating_pressure_bar,
                operating_temp_c=line.operating_temp_c,
                fluid_sg=line.fluid_sg,
                center_to_center_mm=line.center_to_center_mm,
                physics=physics_env,
            )

            dims_mm: dict[str, Decimal] = {}
            if line.center_to_center_mm is not None:
                dims_mm["center_to_center_mm"] = line.center_to_center_mm
                for d_rule in fam.dimensional_rules:
                    dims_mm.setdefault(d_rule.input_dim_slot, line.center_to_center_mm)

            eff_temp = (
                line.operating_temp_c
                if line.operating_temp_c is not None
                else phys_eval.derived_saturation_temp_c
            )
            eff_sg = line.fluid_sg if line.fluid_sg is not None else phys_eval.derived_fluid_sg

            letter = chr(65 + (idx % 26))
            tags = line.tag_numbers or (f"TAG-{letter}-01",)
            span_id = f"SPAN-{quote_case_id}-{idx + 1:02d}"
            proposal = LiftedClusterProposal(
                cluster_id=f"SC-{idx + 1}",
                family_id=fam.family_id,
                proposed_slot_tokens=dict(line.proposed_slot_tokens),
                explicit_buyer_slots=tuple(line.proposed_slot_tokens.keys()),
                abstained_specify_slots=(),
                open_world_o_descriptions=(
                    {"rfi_quarantine": "; ".join(phys_eval.quarantine_reasons)}
                    if phys_eval.requires_rfi_quarantine
                    else {}
                ),
                fluid_name=line.fluid_name or "",
                operating_temp_c=eff_temp,
                operating_pressure_bar=line.operating_pressure_bar,
                fluid_sg=eff_sg,
                requires_hazardous_exd=line.requires_hazardous_exd,
                continuous_dims_mm=dims_mm,
                tag_numbers=tags,
                total_quantity=max(1, int(line.quantity)),
            )

            dual_slice: PrunedDualGraphSlice = self._dual_graph.retrieve_pruned_neighborhood(
                query_text=line.raw_specification,
                explicit_family_hint=fam.family_id,
            )
            att_frame = PrefixInvariantAttentionFrame.build(
                dual_graph_slice=dual_slice,
                cluster_context=proposal,
                skill_header=f"{eff_playbook.skill_slug}:{eff_playbook.playbook_sha256[:16]}",
            )

            raw_rows = tuple(
                RawTagRequirement(
                    tag_number=t_str,
                    service_description=line.raw_specification[:120] or fam.display_title,
                    family_id=fam.family_id,
                    quantity=max(1, int(line.quantity) // max(1, len(tags))),
                    wetted_moc=wetted_moc,
                    continuous_dims_mm=dict(dims_mm),
                    source_span_ids=(span_id,),
                )
                for t_str in tags
            )
            sched_rows = InstrumentTagScheduleCompactor.build_schedule_subrows(
                raw_tags=raw_rows,
                family=fam,
                wetted_moc=wetted_moc,
            )
            cluster = HermeticCegarSynthesizer.synthesize_cluster(
                proposal=proposal,
                family=fam,
                compat_rules=compat_rules,
                edges=edges,
                schedule_rows=sched_rows,
                item_letter_label=letter,
                cluster_index=idx,
                subgrammars=subgrammars,
            )

            if phys_eval.requires_rfi_quarantine or not cluster.safety_veto_passed:
                v_state = VerdictState.VIOLATED
                c_regime = ComplianceRegime.REGIME_III
                ce_detail: str | None = "; ".join(
                    list(phys_eval.quarantine_reasons)
                    + [f"{t.kind.value}: {t.violated_inequality}" for t in cluster.cegar_tombstones]
                ) or "RFI safety/physics quarantine"
                summary_txt = f"Line {line.line_id} ({fam.family_id}): RFI/Safety hold ({ce_detail})."
            elif cluster.requires_engineer_red_hold or any(
                s.modality is SlotEpistemicModality.REGIME_III_OPEN_WORLD_O for s in cluster.resolved_slots
            ):
                v_state = VerdictState.CONDITIONALLY_SATISFIED
                c_regime = ComplianceRegime.REGIME_II
                ce_detail = None
                summary_txt = (
                    f"Line {line.line_id} ({fam.family_id}): {cluster.selected_model_code} "
                    "conditionally satisfied pending engineer hold review."
                )
            else:
                v_state = VerdictState.SATISFIED
                c_regime = ComplianceRegime.REGIME_I
                ce_detail = None
                summary_txt = (
                    f"Line {line.line_id} ({fam.family_id}): {cluster.selected_model_code} "
                    f"verified in epoch {epoch_meta.cartridge_epoch_id} feasibility cone."
                )

            verdict = DeonticComplianceVerdict(
                verdict_id=f"VRD-{quote_case_id}-{letter}",
                clause_domain="TECHNICAL_ACTIVE_V1",
                deontic_modality=DeonticModality.SHALL,
                authority_stratum="T3",
                compliance_regime=c_regime,
                verdict_state=v_state,
                summary_text=summary_txt,
                source_span_ids=(span_id,),
                counterexample_detail=ce_detail,
            )
            clusters.append(cluster)
            verdicts.append(verdict)
            evaluations.append(
                DemandRfqLineEvaluation(
                    line_id=line.line_id,
                    family_id=fam.family_id,
                    selected_model_code=cluster.selected_model_code,
                    attention_frame_sha256=att_frame.frame_sha256,
                    prefix_sha256=att_frame.prefix_sha256,
                    coupled_physics=phys_eval,
                    cluster=cluster,
                    verdict=verdict,
                )
            )

        verdicts.append(
            DeonticComplianceVerdict(
                verdict_id=f"VRD-{quote_case_id}-WALL1",
                clause_domain="COMMERCIAL_DEFERRED_V1",
                deontic_modality=DeonticModality.MAY,
                authority_stratum="T4",
                compliance_regime=ComplianceRegime.REGIME_I,
                verdict_state=VerdictState.ABSTAINED_UNBOUND,
                summary_text=WALL_1_COMMERCIAL_SCOPE_NOTICE,
                source_span_ids=(),
                counterexample_detail=None,
            )
        )

        any_rfi_quarantine = any(ev.coupled_physics.requires_rfi_quarantine for ev in evaluations)
        state = self._mediator.execute_synthesis_turn(
            canonical_case_id=quote_case_id,
            file_paths=(),
            synthesized_clusters=tuple(clusters),
            verdicts=tuple(verdicts),
        )

        if any_rfi_quarantine:
            stage_rfi = QuotationLifecycleStateMachine.validate_transition(
                stage_s4,
                LifecycleStage.S3_BUYER_RFI_HOLD,
            )
            visited.append(stage_rfi)
            return DemandRfqTurnOutcome(
                quote_case_id=quote_case_id,
                revision_label=state.enquiry_intake.active_revision_label or "R0",
                lifecycle_stage=stage_rfi,
                visited_stages=tuple(visited),
                playbook_sha256=eff_playbook.playbook_sha256,
                commercial_scope_notice=WALL_1_COMMERCIAL_SCOPE_NOTICE,
                state=state,
                line_evaluations=tuple(evaluations),
            )

        stage_s7 = QuotationLifecycleStateMachine.validate_transition(
            stage_s4,
            LifecycleStage.S7_ENGINEER_WORKBENCH_REVIEW,
        )
        visited.append(stage_s7)

        frozen_snap: FrozenQuoteSnapshot | None = None
        rendered_bundle: RenderedArtifactBundle | None = None
        final_stage = stage_s7

        if commit_stage8 and all(c.safety_veto_passed for c in clusters):
            case_digest = hashlib.sha256(quote_case_id.encode("utf-8")).hexdigest()[:8]
            state, frozen_snap, rendered_bundle = self._mediator.ratify_holds_and_commit_proposal(
                state=state,
                engineer_id=engineer_id,
                rationale_note=f"RFQ intake turn committed ({case_digest})",
                approval_signer_fn=approval_signer_fn,
            )
            final_stage = LifecycleStage.S8_FROZEN_PROPOSAL_ISSUED
            visited.append(final_stage)

        return DemandRfqTurnOutcome(
            quote_case_id=quote_case_id,
            revision_label=state.enquiry_intake.active_revision_label or "R0",
            lifecycle_stage=final_stage,
            visited_stages=tuple(visited),
            playbook_sha256=eff_playbook.playbook_sha256,
            commercial_scope_notice=WALL_1_COMMERCIAL_SCOPE_NOTICE,
            state=state,
            line_evaluations=tuple(evaluations),
            frozen_snapshot=frozen_snap,
            rendered_bundle=rendered_bundle,
        )

    async def submit_rfq_intake(
        self,
        *,
        quote_case_id: str,
        lines: Sequence[DemandRfqLineInput],
        tenant_id: UUID | None = None,
        engineer_id: str = "ENG-RFQ-01",
        commit_stage8: bool = False,
        playbook: ContractedSkillPlaybook | None = None,
        approval_signer_fn: Callable[..., ApprovalGrant] | None = None,
        stepup_attestation: StepUpPrincipalAttestation | None = None,
        buyer_xlsx_bytes: bytes | None = None,
        cell_mappings: Sequence[BuyerTurnaroundCellMapping] = (),
    ) -> tuple[DemandRfqTurnOutcome, str | None, tuple[bytes, BuyerTurnaroundFillReport] | None]:
        """Async RFQ intake entrypoint orchestrating synthesis, optional PG16 turn commit, and turnaround sheet fill."""
        outcome = self.execute_rfq_intake_turn(
            quote_case_id=quote_case_id,
            lines=lines,
            engineer_id=engineer_id,
            commit_stage8=commit_stage8,
            playbook=playbook,
            approval_signer_fn=approval_signer_fn,
            stepup_attestation=stepup_attestation,
        )

        wal_lsn: str | None = None
        if (
            tenant_id is not None
            and isinstance(self._verified_commit, VerifiedQuoteTurnCommitPort)
            and outcome.frozen_snapshot is not None
        ):
            summary_payload = {
                "quote_case_id": outcome.quote_case_id,
                "revision_label": outcome.revision_label,
                "lifecycle_stage": outcome.lifecycle_stage.value,
                "playbook_sha256": outcome.playbook_sha256,
                "commercial_scope_notice": outcome.commercial_scope_notice,
                "lines": [
                    {
                        "line_id": ev.line_id,
                        "family_id": ev.family_id,
                        "selected_model_code": ev.selected_model_code,
                        "verdict_state": ev.verdict.verdict_state.value,
                        "requires_rfi_quarantine": ev.coupled_physics.requires_rfi_quarantine,
                    }
                    for ev in outcome.line_evaluations
                ],
            }
            committed_lsn = await self._verified_commit.commit_verified_quote_turn_async(
                tenant_id=tenant_id,
                state=outcome.state,
                snapshot=outcome.frozen_snapshot,
                state_summary_json=json.dumps(summary_payload, sort_keys=True),
            )
            wal_lsn = str(committed_lsn)

        filled_sheet: tuple[bytes, BuyerTurnaroundFillReport] | None = None
        if buyer_xlsx_bytes is not None and self._sheet_filler is not None:
            eff_mappings = list(cell_mappings)
            if not eff_mappings:
                for idx, ev in enumerate(outcome.line_evaluations, start=2):
                    eff_mappings.append(
                        BuyerTurnaroundCellMapping(
                            sheet_name="RFQ",
                            cell_coord=f"C{idx}",
                            value_text=ev.selected_model_code,
                        )
                    )
            filled_sheet = self._sheet_filler.fill_buyer_turnaround_workbook(
                buyer_xlsx_bytes=buyer_xlsx_bytes,
                cell_mappings=tuple(eff_mappings),
            )

        return outcome, wal_lsn, filled_sheet

    async def get_rfq_intake_turn(
        self,
        *,
        quote_case_id: str,
        tenant_id: UUID | None = None,
        revision_label: str = "R0",
        min_wal_lsn: str | None = None,
    ) -> JsonObject | WholeQuoteAggregateState | None:
        """Reads committed or draft RFQ turn state with optional WAL LSN causal read-your-writes fence."""
        if tenant_id is not None and isinstance(self._verified_commit, VerifiedQuoteTurnCommitPort):
            row = await self._verified_commit.get_committed_quote_turn_async(
                tenant_id=tenant_id,
                quote_case_id=quote_case_id,
                revision_label=revision_label,
                min_wal_lsn=min_wal_lsn,
            )
            if row is not None:
                return row
        draft = self._mediator.load_quote_state(quote_case_id)
        if draft is None or tenant_id is None:
            return draft
        # The draft store is keyed by case id alone, so a tenant-scoped read must not hand back
        # another tenant's draft: return it only when the draft itself names this tenant.
        draft_tenant = str(getattr(draft.enquiry_intake, "tenant_id", "") or "").strip().lower()
        if draft_tenant != str(tenant_id).lower():
            return None
        return draft


DemandRfqIntakeCoordinator = DemandRfqIntakeUseCase

__all__ = [
    "DemandRfqIntakeCoordinator",
    "DemandRfqIntakeUseCase",
    "DemandRfqLineEvaluation",
    "DemandRfqLineInput",
    "DemandRfqLineRequest",
    "DemandRfqTurnOutcome",
    "WALL_1_COMMERCIAL_SCOPE_NOTICE",
    "build_default_demand_rfq_playbook",
]

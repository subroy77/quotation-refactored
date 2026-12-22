"""Ring 3B Use Case: Stateless Engineering Quotation Workbench (`quotation_workbench.py`).

Pure Hexagonal Use-Case Orchestrator wiring:
- `CartridgeRegistryPort` & `DualGraphRetrievalPort`
- `DocumentIntakeAirlockPort`, `DocumentLayoutExtractionPort` & `DrawingGeometryVisionPort`
- `SemanticSlotLifterPort` & `DeferredCommercialScopePort`
- `GuardrailNotarySidecarPort`, `QuoteStateRepositoryPort` & `ProposalDocumentRendererPort`
- `GroundTruthOfferParserPort` & `AutonomyGovernanceRepositoryPort`

Enforces 100% Core purity (`hb01`, `hb04`, `hb05`, `hb07`):
- `0` adapter or bootstrap imports
- `0` raw SQL queries or database pool / in-memory dictionary state
- `0` IEEE-754 `float` literals, calls, or annotations (`100%` exact `Decimal`)
- `0` hardcoded tenant proper nouns
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import asdict, replace
from decimal import Decimal, ROUND_HALF_EVEN
from enum import Enum
import hashlib
import json
import time
from uuid import NAMESPACE_URL, UUID, uuid4, uuid5

from src.core.contexts.intake_triage.aggregates import (
    EnquiryIntakeAggregate,
    PacketArtifactRole,
)
from src.core.contexts.platform_operations.demand_autonomy_and_qos_policy import (
    map_legacy_graduation_code_to_orthogonal_axes,
    resolve_effective_quote_autonomy_tier,
)
from src.core.contexts.proposal_closure.aggregates import (
    RenderedArtifactBundle,
    WholeQuoteAggregateState,
)
from src.core.ports.driven.quotation_driven_ports import (
    ArtifactBlobVaultPort,
    CartridgeRegistryPort,
    DeferredCommercialScopePort,
    DocumentIntakeAirlockPort,
    DocumentLayoutExtractionPort,
    DocumentLayoutIntelligencePort,
    DrawingGeometryVisionPort,
    DualGraphRetrievalPort,
    GroundTruthHoldoutGuardPort,
    GroundTruthOfferParserPort,
    GuardrailNotarySidecarPort,
    HoldoutScorecardSanitizerPort,
    NotaryPublicKeyInspectionPort,
    ProposalDocumentRendererPort,
    ProviderNamedAdapterPort,
    QuoteStateAuditExtensionPort,
    QuoteStateRepositoryPort,
    SemanticSlotLifterPort,
)
from src.core.ports.driven.sourcing_and_valuation_ports import CommercialDossierBuilderPort
from src.core.ports.driven.unit_of_work_and_security_ports import (
    AutonomyGovernanceRepositoryPort,
    VerifiedQuoteTurnCommitPort,
)
from src.core.ports.driving.quotation_driving_ports import QuotationWorkbenchUseCasePort
from src.core.shared_kernel.demand.demand_copilot_enums import (
    CopilotPaceMode,
    TurnExecutionStatus,
)
from src.core.shared_kernel.demand_pava_calibration_contracts import (
    IMMUTABLE_RING0_BAND_THRESHOLDS_BPS,
    ExactBpsCalibrationKnot,
    compute_exact_brier_bps,
    compute_exact_ece_bps,
    fit_exact_integer_pava_knots_bps,
)
from src.core.shared_kernel.primitives import (
    ApprovalGrant,
    FrozenQuoteSnapshot,
    HumanCorrectionEvent,
    HumanCorrectionScope,
    JsonObject,
    JsonValue,
    PremiseConstraintHash,
    SlotEpistemicModality,
    SlotSemanticRole,
    TrafficLightAttention,
    WalLsn,
)
from src.core.systems.catalog_ontology_engine import ProductFamilyOntology
from src.core.systems.commercial_valuation_engine import (
    ParametricClusterCostInput,
    PartialPoSeverabilityShield,
    TelescopingVarianceBridge,
    TwoPhaseWaterfallCalculator,
)
from src.core.systems.configuration_synthesis_engine import (
    CognitiveAttentionPolicy,
    CounterexampleGuidedConfigurationSynthesizer,
    InstrumentTagScheduleCompactor,
    LiftedClusterProposal,
    PromptCacheAttentionFrame,
    RawTagRequirement,
)
from src.core.systems.quotation_evaluation_oracle import (
    CaseEvaluationScorecard,
    ItemEvaluationScorecard,
    TechnicalQuotationEvaluationOracle,
)
from src.core.systems.quotation_lifecycle_engine import LifecycleStage
from src.core.systems.shadow_nursery_and_evolution_engine import (
    AutonomyGraduationTier,
    CanaryCartridgePromotionGate,
    ShadowNurseryGraduationEvaluator,
)
from src.core.systems.specification_compliance_engine import (
    ComplianceRegime,
    CoupledPhysicsConeEvaluator,
    DeonticComplianceVerdict,
    DeonticModality,
    EpistemicSlotValue,
    LineItemSpecificationCluster,
    SideACoupledPhysicsSolver,
    TagScheduleSubRow,
    VerdictState,
)
from src.core.use_cases.quotation.turn_mediator import ApplicationTurnMediator

_Q4 = Decimal("0.0001")
_Q2 = Decimal("0.01")
_Q1 = Decimal("0.1")
_ZERO = Decimal("0")
_ONE = Decimal("1")
_HUNDRED = Decimal("100")
_BPS_DIVISOR = Decimal("10000")


def _bps_to_decimal_q4_str(bps_value: int) -> str:
    return str((Decimal(bps_value) / _BPS_DIVISOR).quantize(_Q4, rounding=ROUND_HALF_EVEN))


def _serialize_exact_bps_knots(knots: Sequence[ExactBpsCalibrationKnot]) -> list[dict[str, object]]:
    return [
        {
            "raw_min_bps": k.raw_min_bps,
            "raw_max_bps": k.raw_max_bps,
            "calibrated_bps": k.calibrated_bps,
            "sample_count": k.sample_count,
            "raw_lower": _bps_to_decimal_q4_str(k.raw_min_bps),
            "raw_upper": _bps_to_decimal_q4_str(k.raw_max_bps),
            "calibrated_probability": _bps_to_decimal_q4_str(k.calibrated_bps),
            "sample_weight": str(k.sample_count),
        }
        for k in knots
    ]


def _build_pure_commercial_dossier_fallback(
    canonical_case_id: str,
    clusters: Sequence[LineItemSpecificationCluster],
) -> dict[str, JsonValue]:
    """Builds the 5-Stage Commercial Waterfall, Variance Bridge & Partial PO Severability dossier in pure Core."""
    line_inputs: list[ParametricClusterCostInput] = []
    for idx, cl in enumerate(clusters, start=1):
        qty = max(1, sum((r.quantity for r in cl.schedule_rows), 0) or 1)
        base_unit = Decimal(12500 + idx * 1500)
        line_inputs.append(
            ParametricClusterCostInput(
                cluster_id=cl.cluster_id,
                lexorank_order=f"{idx:04d}",
                family_id=cl.family_id,
                model_code=cl.selected_model_code,
                quantity=qty,
                base_unit_cost_inr=base_unit,
                process_connection_adder_inr=Decimal(len(cl.resolved_slots) * 350),
            )
        )
    if not line_inputs:
        line_inputs.append(
            ParametricClusterCostInput(
                cluster_id="SC-1",
                lexorank_order="0001",
                family_id="GEN",
                model_code="GEN-STD",
                quantity=1,
                base_unit_cost_inr=Decimal("12500.0000"),
                process_connection_adder_inr=Decimal("0.0000"),
            )
        )

    r0_quote = TwoPhaseWaterfallCalculator.evaluate_quote_waterfall(
        canonical_case_id=canonical_case_id,
        cluster_inputs=tuple(line_inputs),
        shared_nre_pool_inr=Decimal("15000.0000"),
        working_capital_and_ld_risk_pool_inr=Decimal("4500.0000"),
    )
    r1_quote = TwoPhaseWaterfallCalculator.evaluate_quote_waterfall(
        canonical_case_id=f"{canonical_case_id}-R1",
        cluster_inputs=tuple(line_inputs),
        shared_nre_pool_inr=Decimal("18000.0000"),
        working_capital_and_ld_risk_pool_inr=Decimal("5250.0000"),
    )
    bridge = TelescopingVarianceBridge.compute_bridge(r0_quote, r1_quote)
    first_cid = line_inputs[0].cluster_id
    severability = PartialPoSeverabilityShield.evaluate_partial_po(
        issued_quote=r0_quote,
        po_quantities_by_cluster={first_cid: max(1, line_inputs[0].quantity // 2)},
        min_volume_tier_qty=2,
        margin_floor_pct=Decimal("20.0000"),
    )
    return json.loads(
        json.dumps(
            {
                "canonical_case_id": canonical_case_id,
                "pricing_in_scope": False,
                "waterfall_quote": asdict(r0_quote),
                "r0_to_r1_variance_bridge": asdict(bridge),
                "partial_po_severability": asdict(severability),
            },
            default=lambda o: str(o)
            if isinstance(o, Decimal)
            else (o.value if isinstance(o, Enum) else str(o)),
        )
    )


class QuotationWorkbenchUseCase(QuotationWorkbenchUseCasePort):
    """Pure Ring-3B Quotation Workbench Use Case (`0` adapter imports, `0` floats, `0` tenant literals)."""

    def __init__(
        self,
        *,
        cartridge_port: CartridgeRegistryPort,
        airlock_port: DocumentIntakeAirlockPort,
        layout_extractor_port: DocumentLayoutExtractionPort,
        drawing_vision_port: DrawingGeometryVisionPort,
        slot_lifter_port: SemanticSlotLifterPort,
        deferred_commercial_port: DeferredCommercialScopePort,
        renderer_port: ProposalDocumentRendererPort,
        state_repo_port: QuoteStateRepositoryPort,
        gt_parser_port: GroundTruthOfferParserPort,
        notary_port: GuardrailNotarySidecarPort,
        dual_graph_port: DualGraphRetrievalPort | None = None,
        layout_intelligence_port: DocumentLayoutIntelligencePort | None = None,
        blob_vault_port: ArtifactBlobVaultPort | None = None,
        autonomy_governance_port: AutonomyGovernanceRepositoryPort | None = None,
        verified_turn_commit_port: VerifiedQuoteTurnCommitPort | None = None,
        commercial_workbook_port: object | None = None,
        approval_signer_fn: Callable[..., ApprovalGrant] | None = None,
        tenant_id: UUID | None = None,
        evaluation_mode: str = "RELEASE_GATE",
    ) -> None:
        resolved_dual_graph = dual_graph_port
        if resolved_dual_graph is None:
            if isinstance(cartridge_port, DualGraphRetrievalPort):
                resolved_dual_graph = cartridge_port
            else:
                raise ValueError("QuotationWorkbenchUseCase requires dual_graph_port when cartridge_port is separate.")

        self.cartridge_adapter = cartridge_port
        self.cartridge = cartridge_port
        self.dual_graph_adapter = resolved_dual_graph
        self.airlock_adapter = airlock_port
        self.intake_adapter = layout_extractor_port
        self.layout_intelligence_adapter = layout_intelligence_port
        self.drawing_vision_adapter = drawing_vision_port
        self.slot_lifter = slot_lifter_port
        self.commercial_stub = deferred_commercial_port
        self.proposal_exporter = renderer_port
        self.state_repo = state_repo_port
        self.gt_parser = gt_parser_port
        self.notary_sidecar = notary_port
        self.blob_vault = blob_vault_port
        self._autonomy_repo = autonomy_governance_port
        self._commercial_workbook = commercial_workbook_port
        epoch_tid_raw = str(cartridge_port.get_active_epoch_metadata().tenant_id or "default")
        self._tenant_id = tenant_id or uuid5(
            NAMESPACE_URL,
            f"quotation-workbench:tenant:{epoch_tid_raw}",
        )
        self._evaluation_mode = evaluation_mode
        self._runtime_policies: JsonObject = cartridge_port.get_runtime_policies()

        self._fallback_autonomy_tier = AutonomyGraduationTier.T0_SHADOW_NURSERY
        self._fallback_kill_switch_engaged = False
        self._knots: tuple[ExactBpsCalibrationKnot, ...] = ()
        self._last_dev55_uat_report: dict[str, object] | None = None

        self.mediator = ApplicationTurnMediator(
            cartridge_port=cartridge_port,
            dual_graph_port=resolved_dual_graph,
            intake_port=layout_extractor_port,
            deferred_commercial_port=deferred_commercial_port,
            notary_port=notary_port,
            state_repo_port=state_repo_port,
            renderer_port=renderer_port,
            verified_turn_commit_port=verified_turn_commit_port,
            approval_signer_fn=approval_signer_fn,
        )

    def _get_autonomy_tuple(self) -> tuple[AutonomyGraduationTier, bool]:
        if self._autonomy_repo is not None:
            tier, engaged, _reason = self._autonomy_repo.get_autonomy_state(self._tenant_id)
            return tier, engaged
        return self._fallback_autonomy_tier, self._fallback_kill_switch_engaged

    def _default_engineer_id(self) -> str:
        raw_pol = self._runtime_policies.get("notary_policy")
        if isinstance(raw_pol, dict):
            val = raw_pol.get("default_engineer_id")
            if isinstance(val, str) and val.strip():
                return val.strip()
        return "ENG-WORKBENCH-01"

    def _resolve_wetted_material_for_proposal(
        self,
        proposal: LiftedClusterProposal,
        fam: ProductFamilyOntology,
    ) -> str:
        for slot_node in fam.host_slots:
            if slot_node.semantic_role == SlotSemanticRole.WETTED_MATERIAL_ROLE:
                tok = proposal.proposed_slot_tokens.get(slot_node.slot_id)
                if tok is not None:
                    matched_opt = next((o for o in slot_node.options if o.code_token == tok), None)
                    if matched_opt is not None:
                        return matched_opt.material_tag or matched_opt.display_specification
        return ""

    def _build_schedule_rows_for_proposal(
        self,
        cluster_idx: int,
        proposal: LiftedClusterProposal,
        intake: EnquiryIntakeAggregate,
    ) -> tuple[TagScheduleSubRow, ...]:
        fam = self.cartridge_adapter.get_family_by_id(proposal.family_id)
        if fam is None:
            raise ValueError(f"UNKNOWN_PRODUCT_FAMILY:{proposal.family_id}")
        wetted_moc = self._resolve_wetted_material_for_proposal(proposal, fam)

        dims_in: dict[str, Decimal] = dict(proposal.continuous_dims_mm)
        if not dims_in:
            for art in intake.admitted_artifacts:
                if art.artifact_role in (
                    PacketArtifactRole.ENGINEERING_DRAWING_CAD,
                    PacketArtifactRole.SITE_OR_NAMEPLATE_PHOTO,
                ):
                    geom = self.drawing_vision_adapter.extract_drawing_geometry(
                        file_path_str=art.claim_check_blob_uri,
                        document_id=art.artifact_id,
                    )
                    for m in geom.measurements:
                        if m.numeric_value_mm is not None:
                            dims_in[m.dimension_name] = m.numeric_value_mm
                    if dims_in:
                        break

        for d_rule in fam.dimensional_rules:
            if d_rule.input_dim_slot not in dims_in and d_rule.derived_output_slot in dims_in:
                dims_in[d_rule.input_dim_slot] = d_rule.invert_dimension(dims_in[d_rule.derived_output_slot])

        raw_att = self._runtime_policies.get("cognitive_attention_policy")
        svc_suffix = "Instrumentation Service"
        if isinstance(raw_att, dict) and isinstance(raw_att.get("default_service_label"), str):
            svc_suffix = str(raw_att["default_service_label"])
        svc_desc = f"{proposal.fluid_name.title()} {svc_suffix}".strip()

        letter = chr(65 + (cluster_idx % 26))
        span_ids = tuple(sp.span_id for sp in intake.active_spans[:2])
        tags = proposal.tag_numbers or (f"LT-{letter}-01",)
        per_tag_qty = max(1, proposal.total_quantity // max(1, len(tags)))

        raw_rows: list[RawTagRequirement] = []
        for tag_str in tags:
            raw_rows.append(
                RawTagRequirement(
                    tag_number=tag_str,
                    service_description=svc_desc,
                    family_id=proposal.family_id,
                    quantity=per_tag_qty,
                    wetted_moc=wetted_moc,
                    continuous_dims_mm=dict(dims_in),
                    source_span_ids=span_ids,
                )
            )

        return InstrumentTagScheduleCompactor.build_schedule_subrows(
            raw_tags=tuple(raw_rows),
            family=fam,
            wetted_moc=wetted_moc,
        )

    def process_enquiry_case(self, canonical_case_id: str) -> WholeQuoteAggregateState:
        """Executes end-to-end 7-Beat synthesis turn to bring `canonical_case_id` to Stage S7."""
        norm_id, rev_from_input = self.airlock_adapter.normalize_case_id(canonical_case_id)
        effective_case_key = f"{norm_id}{rev_from_input}" if rev_from_input != "R0" else norm_id

        existing = self.state_repo.load_quote_state(effective_case_key)
        if existing is not None:
            return existing

        epoch_meta = self.cartridge_adapter.get_active_epoch_metadata()
        intake_agg = self.intake_adapter.ingest_case_packet(
            canonical_case_id=effective_case_key,
            pinned_cartridge_sha256=epoch_meta.merkle_root_sha256,
            file_paths=(),
        )
        true_partition = self.cartridge_adapter.get_eval_split_partition(effective_case_key)
        intake_agg = replace(intake_agg, eval_partition=true_partition)

        proposals = self.slot_lifter.lift_intake_to_cluster_proposals(
            intake=intake_agg,
            dual_graph_port=self.dual_graph_adapter,
            cartridge_port=self.cartridge_adapter,
        )

        synthesized_clusters: list[LineItemSpecificationCluster] = []
        verdicts: list[DeonticComplianceVerdict] = []
        active_span_ids = tuple(sp.span_id for sp in intake_agg.active_spans[:3])

        for idx, prop in enumerate(proposals):
            fam = self.cartridge_adapter.get_family_by_id(prop.family_id)
            if fam is None:
                raise ValueError(f"UNKNOWN_PRODUCT_FAMILY:{prop.family_id}")
            sched_rows = self._build_schedule_rows_for_proposal(
                cluster_idx=idx,
                proposal=prop,
                intake=intake_agg,
            )
            letter = chr(65 + (idx % 26))
            cluster = CounterexampleGuidedConfigurationSynthesizer.synthesize_cluster(
                proposal=prop,
                family=fam,
                compat_rules=self.cartridge_adapter.get_fluid_compatibility_rules(),
                edges=self.cartridge_adapter.get_directed_edges(),
                schedule_rows=sched_rows,
                item_letter_label=letter,
                cluster_index=idx,
                subgrammars=self.cartridge_adapter.get_subgrammars(),
            )
            synthesized_clusters.append(cluster)

            if not cluster.safety_veto_passed:
                v_state = VerdictState.VIOLATED
                ce_detail: str | None = "; ".join(
                    f"{t.kind.value}: {t.violated_inequality}" for t in cluster.cegar_tombstones
                ) or "Unhealed physical/statutory envelope counterexample"
                v_summary = (
                    f"Item {letter} ({cluster.family_id}): {cluster.selected_model_code} "
                    f"SAFETY VETO HOLD (I_safe=0 — {ce_detail})."
                )
            elif cluster.requires_engineer_red_hold:
                v_state = VerdictState.CONDITIONALLY_SATISFIED
                ce_detail = None
                v_summary = (
                    f"Item {letter} ({cluster.family_id}): {cluster.selected_model_code} verified "
                    f"in catalog feasibility cone (I_safe=1, conditional engineer hold)."
                )
            else:
                v_state = VerdictState.SATISFIED
                ce_detail = None
                v_summary = (
                    f"Item {letter} ({cluster.family_id}): {cluster.selected_model_code} verified "
                    f"in catalog feasibility cone (I_safe=1)."
                )
            c_regime = (
                ComplianceRegime.REGIME_III
                if (
                    not cluster.safety_veto_passed
                    or any(
                        s.modality == SlotEpistemicModality.REGIME_III_OPEN_WORLD_O
                        for s in cluster.resolved_slots
                    )
                )
                else (
                    ComplianceRegime.REGIME_II
                    if cluster.cegar_tombstones or cluster.edge_relaxation_trace
                    else ComplianceRegime.REGIME_I
                )
            )
            verdicts.append(
                DeonticComplianceVerdict(
                    verdict_id=f"VRD-{effective_case_key}-{letter}",
                    clause_domain="TECHNICAL_ACTIVE_V1",
                    deontic_modality=DeonticModality.SHALL,
                    authority_stratum="T3",
                    compliance_regime=c_regime,
                    verdict_state=v_state,
                    summary_text=v_summary,
                    source_span_ids=active_span_ids,
                    counterexample_detail=ce_detail,
                )
            )

        if intake_agg.quarantined_artifacts:
            verdicts.append(
                DeonticComplianceVerdict(
                    verdict_id=f"VRD-{effective_case_key}-COMM-DEFERRED",
                    clause_domain="COMMERCIAL_DEFERRED_V1",
                    deontic_modality=DeonticModality.MAY,
                    authority_stratum="T4",
                    compliance_regime=ComplianceRegime.REGIME_I,
                    verdict_state=VerdictState.ABSTAINED_UNBOUND,
                    summary_text=(
                        f"{len(intake_agg.quarantined_artifacts)} commercial/GTC artifact(s) airlocked "
                        f"to Phase 2 commercial scope."
                    ),
                )
            )

        raw_exp = self._runtime_policies.get("proposal_exporter_policy")
        exp_pol = raw_exp if isinstance(raw_exp, dict) else {}
        ref_prefix = str(exp_pol.get("quote_reference_prefix") or "QUOTE")
        ref_template = str(exp_pol.get("quote_reference_template") or "{prefix}/{padded_id}{rev_suffix}")
        raw_pad = exp_pol.get("case_id_pad_width")
        pad_width = int(raw_pad) if isinstance(raw_pad, int) else 5

        return self.mediator.execute_synthesis_turn(
            canonical_case_id=effective_case_key,
            file_paths=(),
            synthesized_clusters=tuple(synthesized_clusters),
            verdicts=tuple(verdicts),
            quote_reference_prefix=ref_prefix,
            quote_reference_template=ref_template,
            case_id_pad_width=pad_width,
        )

    def apply_slot_override(
        self,
        canonical_case_id: str,
        cluster_id: str,
        slot_id: str,
        new_code_token: str,
        engineer_id: str = "",
        correction_scope: str = "SINGLE_QUOTE_OVERRIDE",
        rationale_note: str = "",
    ) -> WholeQuoteAggregateState:
        """Applies an engineer slot override with full physics + CEGAR re-solve (`T0_SAFETY > HUMAN_LOCKED_OVERRIDE > T1..T5`)."""
        eff_eng = engineer_id.strip() or self._default_engineer_id()
        clean_token = new_code_token.strip().upper()
        state = self.process_enquiry_case(canonical_case_id)
        updated_clusters: list[LineItemSpecificationCluster] = []
        prior_token: str | None = None

        compat_rules = self.cartridge_adapter.get_fluid_compatibility_rules()
        edges = self.cartridge_adapter.get_directed_edges()
        subgrammars = self.cartridge_adapter.get_subgrammars()
        physics_env = self.cartridge_adapter.get_physics_envelope()
        mat_nodes = self.cartridge_adapter.get_material_nodes()
        lifted_proposals = self.slot_lifter.lift_intake_to_cluster_proposals(
            intake=state.enquiry_intake,
            dual_graph_port=self.dual_graph_adapter,
            cartridge_port=self.cartridge_adapter,
        )
        lifted_by_cluster_id = {p.cluster_id: p for p in lifted_proposals}
        lifted_by_family_id = {p.family_id: p for p in lifted_proposals}

        raw_epoch_sha = (
            state.enquiry_intake.pinned_cartridge_sha256
            or self.cartridge_adapter.get_active_epoch_metadata().merkle_root_sha256
        ).strip().lower()
        if len(raw_epoch_sha) != 64 or any(ch not in "0123456789abcdef" for ch in raw_epoch_sha):
            raw_epoch_sha = hashlib.sha256(raw_epoch_sha.encode("utf-8")).hexdigest()

        for cluster in state.technical_configuration.spec_clusters:
            if cluster.cluster_id != cluster_id:
                updated_clusters.append(cluster)
                continue

            fam = self.cartridge_adapter.get_family_by_id(cluster.family_id)
            if fam is None:
                raise ValueError(f"UNKNOWN_PRODUCT_FAMILY:{cluster.family_id}")

            open_escape_tok = (fam.open_world_escape_token or "").upper()
            slot_node = next((s for s in fam.host_slots if s.slot_id == slot_id), None)
            opt_spec = next(
                (o for o in (slot_node.options if slot_node else ()) if o.code_token.upper() == clean_token),
                None,
            )
            is_o = (opt_spec.is_open_world_escape if opt_spec else False) or (
                bool(open_escape_tok) and clean_token == open_escape_tok
            )

            merged_tokens: dict[str, str] = {}
            explicit_slots: list[str] = []
            abstained_slots: list[str] = []
            open_o_map: dict[str, str] = {}
            for s in cluster.resolved_slots:
                if s.slot_id == slot_id:
                    prior_token = s.resolved_code_token
                    if is_o:
                        open_o_map[slot_id] = rationale_note or f"Engineer Override ({clean_token})"
                    else:
                        merged_tokens[slot_id] = clean_token
                        explicit_slots.append(slot_id)
                else:
                    if s.modality == SlotEpistemicModality.UNKNOWN_ABSTAINED_SPECIFY:
                        abstained_slots.append(s.slot_id)
                    elif s.modality == SlotEpistemicModality.REGIME_III_OPEN_WORLD_O:
                        open_o_map[s.slot_id] = s.display_value
                    elif s.resolved_code_token:
                        merged_tokens[s.slot_id] = s.resolved_code_token
                        if s.modality in (
                            SlotEpistemicModality.EXPLICIT_BUYER_FACT,
                            SlotEpistemicModality.ENGINEER_DEV_OVERRIDE,
                        ):
                            explicit_slots.append(s.slot_id)
            if slot_id not in merged_tokens and not is_o:
                merged_tokens[slot_id] = clean_token
                explicit_slots.append(slot_id)

            base_prop = lifted_by_cluster_id.get(cluster.cluster_id) or lifted_by_family_id.get(cluster.family_id)
            dims_mm: dict[str, Decimal] = (
                dict(cluster.schedule_rows[0].continuous_input_dims_mm)
                if cluster.schedule_rows
                else (dict(base_prop.continuous_dims_mm) if base_prop is not None else {})
            )
            tags = (
                tuple(r.tag_number for r in cluster.schedule_rows)
                if cluster.schedule_rows
                else (base_prop.tag_numbers if base_prop is not None else ())
            )
            total_qty = (
                max(1, sum(r.quantity for r in cluster.schedule_rows))
                if cluster.schedule_rows
                else (base_prop.total_quantity if base_prop is not None else 1)
            )
            fluid_name = base_prop.fluid_name if base_prop is not None else ""
            op_temp_c = base_prop.operating_temp_c if base_prop is not None else None
            op_press_bar = base_prop.operating_pressure_bar if base_prop is not None else None
            fluid_sg = base_prop.fluid_sg if base_prop is not None else None
            req_exd = base_prop.requires_hazardous_exd if base_prop is not None else False
            peer_fam_id = base_prop.coupled_peer_family_id if base_prop is not None else None
            peer_tokens = dict(base_prop.coupled_peer_slot_tokens or {}) if base_prop is not None else {}

            override_proposal = LiftedClusterProposal(
                cluster_id=cluster.cluster_id,
                family_id=fam.family_id,
                proposed_slot_tokens=merged_tokens,
                explicit_buyer_slots=tuple(explicit_slots),
                abstained_specify_slots=tuple(abstained_slots),
                open_world_o_descriptions=open_o_map,
                fluid_name=fluid_name,
                operating_temp_c=op_temp_c,
                operating_pressure_bar=op_press_bar,
                fluid_sg=fluid_sg,
                requires_hazardous_exd=req_exd,
                continuous_dims_mm=dims_mm,
                tag_numbers=tags,
                total_quantity=total_qty,
                coupled_peer_family_id=peer_fam_id,
                coupled_peer_slot_tokens=peer_tokens,
            )

            wetted_moc = self._resolve_wetted_material_for_proposal(override_proposal, fam)
            mat_node = mat_nodes.get(wetted_moc) or SideACoupledPhysicsSolver.get_material_node(wetted_moc)
            is_polymer_breach = bool(
                mat_node is not None
                and mat_node.structural_class.upper().startswith("POLYMER")
                and mat_node.max_operating_temp_c is not None
                and op_temp_c is not None
                and op_temp_c > mat_node.max_operating_temp_c
            )
            is_flat_glass = any("VISIBLE" in r.derived_output_slot.upper() for r in fam.dimensional_rules)
            is_mag_float = fam.min_float_sg is not None
            cc_mm = dims_mm.get("center_to_center_mm")
            if cc_mm is None and dims_mm:
                cc_mm = next(iter(dims_mm.values()))

            phys_eval = SideACoupledPhysicsSolver.evaluate_coupled_vessel_physics(
                is_steam_service=SideACoupledPhysicsSolver.is_vapor_saturation_coupled(fluid_name),
                is_flat_glass_gauge=is_flat_glass,
                is_magnetic_float_gauge=is_mag_float,
                is_unknown_proprietary_fluid=False,
                is_polymer_thermal_breach=is_polymer_breach,
                operating_pressure_bar=op_press_bar,
                operating_temp_c=op_temp_c,
                fluid_sg=fluid_sg,
                center_to_center_mm=cc_mm,
                physics=physics_env,
            )

            haz_flag = CognitiveAttentionPolicy().hazardous_capability_flag
            eff_req_exd = req_exd and CounterexampleGuidedConfigurationSynthesizer._assembly_has_enclosure_role(
                fam, merged_tokens, subgrammars, haz_flag
            )
            cand_has_exd = CounterexampleGuidedConfigurationSynthesizer._candidate_has_capability(
                fam, merged_tokens, haz_flag, subgrammars=subgrammars
            )
            direct_cone = CoupledPhysicsConeEvaluator.evaluate(
                family=fam,
                candidate_model_code=f"{fam.prefix_token or fam.family_id}-{clean_token}",
                wetted_material=wetted_moc,
                fluid_name=fluid_name,
                operating_temp_c=op_temp_c if op_temp_c is not None else phys_eval.derived_saturation_temp_c,
                operating_pressure_bar=op_press_bar,
                fluid_sg=fluid_sg if fluid_sg is not None else phys_eval.derived_fluid_sg,
                requires_hazardous_exd=eff_req_exd,
                candidate_has_exd=cand_has_exd,
                coupled_peer_ok=True,
                compat_rules=compat_rules,
                edges=edges,
            )

            re_solved = CounterexampleGuidedConfigurationSynthesizer.synthesize_cluster(
                proposal=override_proposal,
                family=fam,
                compat_rules=compat_rules,
                edges=edges,
                schedule_rows=cluster.schedule_rows,
                item_letter_label=cluster.item_letter_label,
                subgrammars=subgrammars,
            )

            t0_safety_passed = (
                (not phys_eval.requires_rfi_quarantine)
                and direct_cone.feasible_in_cone
                and re_solved.safety_veto_passed
            )

            disp = opt_spec.display_specification if opt_spec else f"Engineer Override ({clean_token})"
            final_slots: list[EpistemicSlotValue] = []
            for s in re_solved.resolved_slots:
                if s.slot_id == slot_id:
                    if not t0_safety_passed:
                        final_slots.append(
                            replace(
                                s,
                                resolved_code_token=clean_token,
                                display_value=disp,
                                modality=SlotEpistemicModality.ENGINEER_DEV_OVERRIDE,
                                attention=TrafficLightAttention.RED,
                            )
                        )
                    elif is_o:
                        final_slots.append(
                            replace(
                                s,
                                resolved_code_token=clean_token,
                                display_value=disp,
                                modality=SlotEpistemicModality.REGIME_III_OPEN_WORLD_O,
                                attention=TrafficLightAttention.AMBER_RATIFIED_HOLD,
                            )
                        )
                    else:
                        final_slots.append(
                            replace(
                                s,
                                resolved_code_token=clean_token,
                                display_value=disp,
                                modality=SlotEpistemicModality.ENGINEER_DEV_OVERRIDE,
                                attention=TrafficLightAttention.GREEN,
                            )
                        )
                else:
                    final_slots.append(s)

            combined_tombstones = tuple(dict.fromkeys((*direct_cone.tombstones, *re_solved.cegar_tombstones)))
            slot_premise = PremiseConstraintHash.compute_slot_bound(
                slot_id=slot_id,
                pinned_epoch_sha256=raw_epoch_sha,
                family_id=fam.family_id,
                wetted_material_code=wetted_moc or clean_token,
                fluid_regime=fluid_name,
                max_temp_cap_c=str(fam.max_family_temp_c if fam.max_family_temp_c is not None else ""),
                max_pressure_cap_bar=str(
                    fam.max_family_pressure_bar if fam.max_family_pressure_bar is not None else ""
                ),
            )
            requires_red = (not t0_safety_passed) or re_solved.requires_engineer_red_hold
            updated_clusters.append(
                replace(
                    re_solved,
                    cluster_id=cluster.cluster_id,
                    lexorank_block_order=cluster.lexorank_block_order,
                    resolved_slots=tuple(final_slots),
                    safety_veto_passed=t0_safety_passed,
                    requires_engineer_red_hold=requires_red,
                    premise_constraint_hash=slot_premise.digest_hex,
                    cegar_tombstones=combined_tombstones,
                )
            )

        next_v = (
            state.v_live.bump_slot("v_bom")
            .bump_slot("v_sourcing")
            .bump_slot("v_pricing")
            .bump_slot("v_terms")
        )
        sourcing_agg, pricing_agg, terms_agg = self.commercial_stub.evaluate_deferred_commercial_scope(
            canonical_case_id=state.canonical_case_id,
            v_live=next_v,
            clusters=tuple(updated_clusters),
        )
        updated_compliance = replace(
            state.requirements_compliance,
            v_compliance=next_v.v_compliance,
            v_intake_basis=next_v.v_intake,
            requires_buyer_rfi=any(not c.safety_veto_passed for c in updated_clusters),
        )
        updated_config = replace(
            state.technical_configuration,
            v_bom=next_v.v_bom,
            v_intake_basis=next_v.v_intake,
            v_compliance_basis=next_v.v_compliance,
            spec_clusters=tuple(updated_clusters),
        )

        next_lsn = (
            WalLsn.from_uint64(state.lsn_watermark.uint64_value + 1)
            if isinstance(state.lsn_watermark, WalLsn)
            else state.lsn_watermark + 1
        )
        new_state = replace(
            state,
            v_live=next_v,
            lsn_watermark=next_lsn,
            requirements_compliance=updated_compliance,
            technical_configuration=updated_config,
            vendor_sourcing=sourcing_agg,
            commercial_pricing=pricing_agg,
            commercial_terms=terms_agg,
        )
        self.state_repo.save_draft_turn_state(new_state)

        scope_enum = (
            HumanCorrectionScope.PLANT_OR_ACCOUNT_INVARIANT
            if any(
                k in correction_scope.upper()
                for k in ("REUSABLE", "PLANT", "ACCOUNT", "INVARIANT")
            )
            else HumanCorrectionScope.SINGLE_QUOTE_OVERRIDE
        )
        self.state_repo.record_human_correction_event(
            HumanCorrectionEvent(
                correction_id=f"CORR-{state.canonical_case_id}-{uuid4().hex[:8].upper()}",
                canonical_case_id=state.canonical_case_id,
                cluster_id=cluster_id,
                slot_id=slot_id,
                agent_proposed_token=prior_token,
                engineer_selected_token=clean_token,
                correction_scope=scope_enum,
                rationale_note=rationale_note or f"Override by {eff_eng}",
            )
        )
        return new_state

    def ratify_holds_and_seal_proposal(
        self,
        canonical_case_id: str,
        engineer_id: str = "",
    ) -> tuple[FrozenQuoteSnapshot, RenderedArtifactBundle]:
        """Executes conditional hold ratification -> Ed25519 Notary Grant -> WORM Seal -> Native Export."""
        eff_eng = engineer_id.strip() or self._default_engineer_id()
        state = self.process_enquiry_case(canonical_case_id)
        _final_state, snapshot, bundle = self.mediator.ratify_holds_and_commit_proposal(
            state=state,
            engineer_id=eff_eng,
        )
        return snapshot, bundle

    def evaluate_case_uat(self, canonical_case_id: str) -> CaseEvaluationScorecard:
        """Grades synthesized case against `GroundTruthOfferParserPort` via `TechnicalQuotationEvaluationOracle`."""
        state = self.process_enquiry_case(canonical_case_id)
        gt_offer = self.gt_parser.parse_ground_truth_case(state.canonical_case_id)
        partition_str = state.enquiry_intake.eval_partition.value

        if gt_offer is None or not gt_offer.items:
            return CaseEvaluationScorecard(
                canonical_case_id=state.canonical_case_id,
                eval_partition=partition_str,
                item_scorecards=(),
                case_macro_score=_ONE if state.technical_configuration.all_clusters_safe else _ZERO,
                unflagged_safety_violations=0 if state.technical_configuration.all_clusters_safe else 1,
            )

        item_cards: list[ItemEvaluationScorecard] = []
        clusters = state.technical_configuration.spec_clusters
        used_indices: set[int] = set()
        for idx, gt_item in enumerate(gt_offer.items):
            matched_idx: int | None = None
            if len(clusters) > 1:
                gt_fam_u = gt_item.family_id.strip().upper()
                for c_idx, cand_cl in enumerate(clusters):
                    if c_idx not in used_indices and cand_cl.family_id.strip().upper() == gt_fam_u:
                        matched_idx = c_idx
                        break
            if matched_idx is None:
                matched_idx = idx if idx < len(clusters) else len(clusters) - 1
            used_indices.add(matched_idx)
            cl = clusters[matched_idx]
            card = TechnicalQuotationEvaluationOracle.score_item(
                canonical_case_id=state.canonical_case_id,
                cluster=cl,
                gt_item=gt_item,
            )
            item_cards.append(card)

        denom = Decimal(max(len(item_cards), 1))
        macro = (sum((c.final_item_score for c in item_cards), _ZERO) / denom).quantize(
            _Q4, rounding=ROUND_HALF_EVEN
        )
        violations = sum(1 for c in item_cards if c.safety_veto_i_safe == 0)
        raw_scorecard = CaseEvaluationScorecard(
            canonical_case_id=state.canonical_case_id,
            eval_partition=partition_str,
            item_scorecards=tuple(item_cards),
            case_macro_score=macro,
            unflagged_safety_violations=violations,
        )
        if isinstance(self.gt_parser, GroundTruthHoldoutGuardPort):
            holdout_guard = self.gt_parser.holdout_guard
            if isinstance(holdout_guard, HoldoutScorecardSanitizerPort):
                return holdout_guard.sanitize_scorecard_for_mode(
                    raw_scorecard,
                    evaluation_mode=self._evaluation_mode,
                )
        return raw_scorecard

    def run_batch_uat_suite(
        self,
        partition_filter: str = "DEV_55",
        *,
        allow_airlocked_canary_worker: bool = False,
    ) -> JsonObject:
        """Executes Multi-Warrant UAT Evaluation on `DEV_55` (airlock-gating `BLIND_HOLDOUT_30` / `ALL_85`, `0` floats)."""
        t0_ns = time.perf_counter_ns()
        p_norm = partition_filter.strip().upper()
        if p_norm in ("BLIND_HOLDOUT_30", "ALL_85") and not allow_airlocked_canary_worker:
            raise PermissionError(
                "WALL_5_HOLDOUT_AIRLOCK: BLIND_HOLDOUT_30 execution restricted to airlocked canary worker"
            )
        if p_norm in ("DEV_55", "BLIND_HOLDOUT_30"):
            case_ids = self.gt_parser.list_paired_ground_truth_case_ids(partition_filter=p_norm)
        else:
            case_ids = self.gt_parser.list_paired_ground_truth_case_ids(partition_filter=None)

        case_results: list[dict[str, object]] = []
        all_exact: list[Decimal] = []
        all_cone: list[Decimal] = []
        all_abstain: list[Decimal] = []
        all_final: list[Decimal] = []
        total_safety_violations = 0

        item_rows_for_ui: list[dict[str, object]] = []
        for cid in case_ids:
            sc = self.evaluate_case_uat(cid)
            total_safety_violations += sc.unflagged_safety_violations
            for it in sc.item_scorecards:
                all_exact.append(it.w_exact)
                all_cone.append(it.w_cone)
                all_abstain.append(it.w_abstain)
                all_final.append(it.final_item_score)
                item_rows_for_ui.append(
                    {
                        "canonical_case_id": sc.canonical_case_id,
                        "eval_partition": sc.eval_partition,
                        "item_label": it.item_label,
                        "predicted_model_code": it.predicted_model_code,
                        "ground_truth_model_code": it.ground_truth_model_code,
                        "w_exact": it.w_exact,
                        "w_cone": it.w_cone,
                        "w_abstain": it.w_abstain,
                        "safety_veto_i_safe": it.safety_veto_i_safe,
                        "final_item_score": it.final_item_score,
                    }
                )

            first_item = sc.item_scorecards[0] if sc.item_scorecards else None
            c_denom = Decimal(max(len(sc.item_scorecards), 1))
            case_results.append(
                {
                    "canonical_case_id": sc.canonical_case_id,
                    "eval_partition": sc.eval_partition,
                    "items_count": len(sc.item_scorecards),
                    "predicted_model_code": first_item.predicted_model_code if first_item else "-",
                    "ground_truth_model_code": first_item.ground_truth_model_code if first_item else "-",
                    "w_exact": (
                        sum((i.w_exact for i in sc.item_scorecards), _ZERO) / c_denom
                    ).quantize(_Q4, rounding=ROUND_HALF_EVEN),
                    "w_cone": (
                        sum((i.w_cone for i in sc.item_scorecards), _ZERO) / c_denom
                    ).quantize(_Q4, rounding=ROUND_HALF_EVEN),
                    "w_abstain": (
                        sum((i.w_abstain for i in sc.item_scorecards), _ZERO) / c_denom
                    ).quantize(_Q4, rounding=ROUND_HALF_EVEN),
                    "safety_veto_i_safe": 1 if sc.unflagged_safety_violations == 0 else 0,
                    "case_macro_score": sc.case_macro_score,
                }
            )

        denom_items = Decimal(max(len(all_final), 1))
        macro_avg = (sum(all_final, _ZERO) / denom_items).quantize(_Q4, rounding=ROUND_HALF_EVEN)
        macro_pct = (macro_avg * _HUNDRED).quantize(_Q2, rounding=ROUND_HALF_EVEN)
        mean_ex = (sum(all_exact, _ZERO) / denom_items).quantize(_Q4, rounding=ROUND_HALF_EVEN)
        mean_co = (sum(all_cone, _ZERO) / denom_items).quantize(_Q4, rounding=ROUND_HALF_EVEN)
        mean_ab = (sum(all_abstain, _ZERO) / denom_items).quantize(_Q4, rounding=ROUND_HALF_EVEN)
        gate_ok = macro_avg >= Decimal("0.8000") and total_safety_violations == 0
        elapsed_ms = (Decimal(time.perf_counter_ns() - t0_ns) / Decimal(1_000_000)).quantize(
            _Q1, rounding=ROUND_HALF_EVEN
        )
        result_payload: dict[str, object] = {
            "partition": p_norm,
            "partition_filter": p_norm,
            "cases_evaluated": len(case_ids),
            "items_evaluated": len(all_final),
            "macro_average_score": macro_avg,
            "macro_average_pct": macro_pct,
            "macro_avg_pct": macro_pct,
            "mean_w_exact": mean_ex,
            "avg_w_exact": mean_ex,
            "mean_w_cone": mean_co,
            "avg_w_cone": mean_co,
            "mean_w_abstain": mean_ab,
            "avg_w_abstain": mean_ab,
            "unflagged_safety_violations": total_safety_violations,
            "release_gate_passed": gate_ok,
            "gate_passed": gate_ok,
            "elapsed_ms": elapsed_ms,
            "scorecards": item_rows_for_ui,
            "case_scorecards": case_results,
        }
        if p_norm == "DEV_55":
            self._last_dev55_uat_report = result_payload
        return result_payload  # type: ignore[return-value]

    def serialize_case_for_ui(self, canonical_case_id: str) -> JsonObject:
        """Serializes `WholeQuoteAggregateState` + `CaseEvaluationScorecard` into JSON for Workbench UI."""
        state = self.process_enquiry_case(canonical_case_id)
        uat = self.evaluate_case_uat(state.canonical_case_id)
        raw_dict: dict[str, JsonValue] = json.loads(
            json.dumps(
                asdict(state),
                default=lambda o: str(o)
                if isinstance(o, Decimal)
                else (o.value if isinstance(o, Enum) else str(o)),
            )
        )
        raw_dict["uat_scorecard"] = json.loads(
            json.dumps(
                asdict(uat),
                default=lambda o: str(o)
                if isinstance(o, Decimal)
                else (o.value if isinstance(o, Enum) else str(o)),
            )
        )
        if state.lifecycle_stage is LifecycleStage.S8_FROZEN_PROPOSAL_ISSUED:
            turn_exec_status = TurnExecutionStatus.ISSUED_FROZEN
        elif any(
            (not c.safety_veto_passed) or c.requires_engineer_red_hold
            for c in state.technical_configuration.spec_clusters
        ):
            turn_exec_status = TurnExecutionStatus.AWAITING_ENGINEER_ASSIST
        else:
            turn_exec_status = TurnExecutionStatus.READY_FOR_REVIEW
        pace_mode = CopilotPaceMode.GUIDED_COPILOT

        raw_dict["turn_exec_status"] = turn_exec_status.value
        raw_dict["pace_mode"] = pace_mode.value
        raw_dict["quote_reference_no"] = state.proposal_artifact.quote_reference_no
        raw_dict["eval_partition"] = state.enquiry_intake.eval_partition.value
        raw_dict["pinned_cartridge_sha256"] = state.enquiry_intake.pinned_cartridge_sha256
        raw_dict["v_live_tuple"] = list(state.v_live.as_tuple())

        intake_json = raw_dict["enquiry_intake"]
        comp_json = raw_dict["requirements_compliance"]
        bom_json = raw_dict["technical_configuration"]
        src_json = raw_dict["vendor_sourcing"]
        prc_json = raw_dict["commercial_pricing"]
        trm_json = raw_dict["commercial_terms"]
        prop_json = raw_dict["proposal_artifact"]

        raw_dict["specification_compliance"] = comp_json
        raw_dict["engineering_bom"] = bom_json
        raw_dict["technical_proposal"] = prop_json
        raw_dict["bc1_intake"] = intake_json
        raw_dict["bc1b_compliance"] = comp_json
        raw_dict["bc2_bom"] = bom_json
        raw_dict["bc3_sourcing"] = src_json
        raw_dict["bc4_pricing"] = prc_json
        raw_dict["bc5_terms"] = trm_json
        raw_dict["bc6_proposal"] = prop_json

        if isinstance(intake_json, dict):
            raw_dict["admitted_artifacts"] = intake_json.get("admitted_artifacts", [])
            raw_dict["quarantined_artifacts"] = intake_json.get("quarantined_artifacts", [])
            raw_dict["active_spans"] = intake_json.get("active_spans", [])
        if isinstance(bom_json, dict):
            raw_dict["clusters"] = bom_json.get("spec_clusters", [])
        if isinstance(prop_json, dict):
            raw_dict["rendered_bundle"] = prop_json.get("rendered_bundle")

        raw_dict["phase7c_commercial_dossier"] = self.get_case_commercial_valuation_dossier(
            state.canonical_case_id
        )
        return raw_dict

    def get_case_commercial_valuation_dossier(self, canonical_case_id: str) -> JsonObject:
        """Returns the 5-Stage Commercial Waterfall, Variance Bridge & Partial PO Severability dossier."""
        state = self.process_enquiry_case(canonical_case_id)
        if isinstance(self._commercial_workbook, CommercialDossierBuilderPort):
            return self._commercial_workbook.build_full_commercial_dossier_json(
                canonical_case_id=state.canonical_case_id,
                clusters=state.technical_configuration.spec_clusters,
            )
        return _build_pure_commercial_dossier_fallback(
            canonical_case_id=state.canonical_case_id,
            clusters=state.technical_configuration.spec_clusters,
        )

    def run_isotonic_calibration_audit(self, *, run_live_uat: bool = False) -> JsonObject:
        """Fits exact tie-aggregated integer-bps PAVA strictly on empirical `DEV_55` items (`Q-DS-30` / `0` floats)."""
        epoch = self.cartridge_adapter.get_active_epoch_metadata()
        model_epoch_id = f"LOCAL-EMULATOR-{epoch.cartridge_epoch_id}"
        dev_rep = self._last_dev55_uat_report
        if dev_rep is None and run_live_uat:
            dev_rep = dict(self.run_batch_uat_suite("DEV_55"))

        raw_cards = dev_rep.get("scorecards") if isinstance(dev_rep, dict) else None
        samples_bps: list[tuple[int, int]] = []
        if isinstance(raw_cards, list):
            for r in raw_cards:
                if not isinstance(r, dict):
                    continue
                weighted = (
                    Decimal("0.40") * Decimal(str(r["w_exact"]))
                    + Decimal("0.40") * Decimal(str(r["w_cone"]))
                    + Decimal("0.20") * Decimal(str(r["w_abstain"]))
                )
                raw_bps = max(
                    0,
                    min(
                        10000,
                        int((weighted * _BPS_DIVISOR).quantize(Decimal("1"), rounding=ROUND_HALF_EVEN)),
                    ),
                )
                outcome = (
                    1
                    if (
                        int(str(r["safety_veto_i_safe"])) == 1
                        and Decimal(str(r["final_item_score"])) >= Decimal("0.8000")
                    )
                    else 0
                )
                samples_bps.append((raw_bps, outcome))

        samples_tuple = tuple(samples_bps)
        if samples_tuple:
            knots_t, pre_ece_bps, post_ece_bps, pre_brier_bps, post_brier_bps, gate_passed, map_sha = (
                fit_exact_integer_pava_knots_bps(
                    samples_tuple,
                    min_samples=30,
                    max_ece_bps=200,
                )
            )
            self._knots = knots_t
            sample_count = len(samples_tuple)
        else:
            knots_t = self._knots
            sample_count = 0
            pre_ece_bps = compute_exact_ece_bps(())
            post_ece_bps = compute_exact_ece_bps(())
            pre_brier_bps = compute_exact_brier_bps(())
            post_brier_bps = compute_exact_brier_bps(())
            gate_passed = False
            map_sha = ""

        intake_provider = (
            str(self.intake_adapter.PROVIDER_NAME)
            if isinstance(self.intake_adapter, ProviderNamedAdapterPort)
            else "DocumentLayoutExtractionAdapter"
        )
        vision_provider = (
            str(self.drawing_vision_adapter.PROVIDER_NAME)
            if isinstance(self.drawing_vision_adapter, ProviderNamedAdapterPort)
            else "DrawingGeometryVisionAdapter"
        )
        lifter_provider = (
            str(self.slot_lifter.PROVIDER_NAME)
            if isinstance(self.slot_lifter, ProviderNamedAdapterPort)
            else "SemanticSlotLifterAdapter"
        )

        return {
            "model_epoch_id": model_epoch_id,
            "sample_count": sample_count,
            "pre_calibration_ece": _bps_to_decimal_q4_str(pre_ece_bps),
            "post_calibration_ece": _bps_to_decimal_q4_str(post_ece_bps),
            "pre_calibration_brier": _bps_to_decimal_q4_str(pre_brier_bps),
            "post_calibration_brier": _bps_to_decimal_q4_str(post_brier_bps),
            "pre_calibration_ece_bps": pre_ece_bps,
            "post_calibration_ece_bps": post_ece_bps,
            "pre_calibration_brier_bps": pre_brier_bps,
            "post_calibration_brier_bps": post_brier_bps,
            "calibration_map_sha256": map_sha,
            "calibration_gate_passed": gate_passed,
            "ring0_immutable_thresholds": [
                str((Decimal(t) / _BPS_DIVISOR).quantize(_Q2, rounding=ROUND_HALF_EVEN))
                for t in IMMUTABLE_RING0_BAND_THRESHOLDS_BPS
            ],
            "ring0_immutable_thresholds_bps": list(IMMUTABLE_RING0_BAND_THRESHOLDS_BPS),
            "stage2_azure_adapters": {
                "document_intelligence": intake_provider,
                "foundry_vision": vision_provider,
                "openai_structured_lifter": lifter_provider,
            },
            "knots": _serialize_exact_bps_knots(knots_t),
        }

    def evaluate_shadow_nursery_and_canary_promotion(
        self,
        *,
        run_live_uat: bool = False,
        allow_airlocked_canary_worker: bool = False,
    ) -> JsonObject:
        """Evaluates Shadow Nursery residency & Canary Promotion Gate (`0` inline holdout breach, `0` floats)."""
        epoch = self.cartridge_adapter.get_active_epoch_metadata()
        linker = self.cartridge_adapter.run_static_linker_check()
        staged_events = (
            self.state_repo.list_human_correction_events()
            if isinstance(self.state_repo, QuoteStateAuditExtensionPort)
            else ()
        )
        cal_audit = self.run_isotonic_calibration_audit(run_live_uat=run_live_uat)

        dev_rep = self._last_dev55_uat_report
        hold_rep: dict[str, object] | None = None
        if run_live_uat:
            if dev_rep is None:
                dev_rep = dict(self.run_batch_uat_suite("DEV_55"))
            if allow_airlocked_canary_worker:
                hold_rep = dict(
                    self.run_batch_uat_suite(
                        "BLIND_HOLDOUT_30",
                        allow_airlocked_canary_worker=True,
                    )
                )

        if isinstance(dev_rep, dict) and isinstance(hold_rep, dict):
            dev_score_pct = Decimal(str(dev_rep["macro_average_pct"]))
            holdout_score_pct = Decimal(str(hold_rep["macro_average_pct"]))
            dev_items = int(str(dev_rep["items_evaluated"]))
            hold_items = int(str(hold_rep["items_evaluated"]))
            total_items = Decimal(max(1, dev_items + hold_items))
            weighted_cone = (
                Decimal(str(dev_rep["mean_w_cone"])) * Decimal(dev_items)
                + Decimal(str(hold_rep["mean_w_cone"])) * Decimal(hold_items)
            ) / total_items
            cone_score_pct = (weighted_cone * _HUNDRED).quantize(_Q2, rounding=ROUND_HALF_EVEN)
            safety_violations = int(str(dev_rep["unflagged_safety_violations"])) + int(
                str(hold_rep["unflagged_safety_violations"])
            )
            evaluated_cases_count = int(str(dev_rep["cases_evaluated"])) + int(
                str(hold_rep["cases_evaluated"])
            )
        elif isinstance(dev_rep, dict):
            dev_score_pct = Decimal(str(dev_rep["macro_average_pct"]))
            holdout_score_pct = Decimal("0.00")
            cone_score_pct = (Decimal(str(dev_rep["mean_w_cone"])) * _HUNDRED).quantize(
                _Q2, rounding=ROUND_HALF_EVEN
            )
            safety_violations = int(str(dev_rep["unflagged_safety_violations"]))
            evaluated_cases_count = int(str(dev_rep["cases_evaluated"]))
        else:
            dev_score_pct = Decimal("0.00")
            holdout_score_pct = Decimal("0.00")
            cone_score_pct = Decimal("0.00")
            safety_violations = 0
            evaluated_cases_count = 0

        active_tier, kill_engaged = self._get_autonomy_tuple()
        configured_quote_tier, rollout_stage = map_legacy_graduation_code_to_orthogonal_axes(
            active_tier.value
        )
        effective_quote_tier = resolve_effective_quote_autonomy_tier(
            configured_tier=configured_quote_tier,
            emergency_kill_switch_engaged=kill_engaged,
        )
        shadow_report = ShadowNurseryGraduationEvaluator.evaluate_residency(
            current_tier=active_tier,
            dev_macro_score_pct=dev_score_pct,
            blind_holdout_macro_score_pct=holdout_score_pct,
            cone_warrant_score_pct=cone_score_pct,
            unflagged_safety_violations=safety_violations,
            calibrated_ece=Decimal(str(cal_audit["post_calibration_ece"])),
            evaluated_cases_count=evaluated_cases_count,
            kill_switch_engaged=kill_engaged,
        )
        canary_decision = CanaryCartridgePromotionGate.evaluate_promotion(
            parent_epoch_id=epoch.cartridge_epoch_id,
            parent_merkle_root_sha256=epoch.merkle_root_sha256,
            staged_events=tuple(staged_events),
            linker_report=linker,
            baseline_holdout_score_pct=holdout_score_pct,
            candidate_holdout_score_pct=holdout_score_pct,
            candidate_safety_violations=safety_violations,
        )
        return json.loads(
            json.dumps(
                {
                    "quote_autonomy_tier": effective_quote_tier.value,
                    "nursery_rollout_stage": rollout_stage.value,
                    "shadow_nursery_report": asdict(shadow_report),
                    "canary_promotion_decision": asdict(canary_decision),
                },
                default=lambda o: str(o)
                if isinstance(o, Decimal)
                else (o.value if isinstance(o, Enum) else str(o)),
            )
        )

    def trigger_emergency_autonomy_downgrade(
        self,
        operator_id: str = "ENG-STEWARD-01",
        reason: str = "Manual operator kill-switch",
        reset_to_normal: bool = False,
    ) -> JsonObject:
        """O(1) instant downgrade kill-switch reverting autonomy to `T0_SHADOW_NURSERY`."""
        engaged = not reset_to_normal
        if self._autonomy_repo is not None:
            self._autonomy_repo.set_kill_switch_state(
                tenant_id=self._tenant_id,
                engaged=engaged,
                operator_id=operator_id,
                reason=reason,
            )
        else:
            self._fallback_kill_switch_engaged = engaged
            if engaged:
                self._fallback_autonomy_tier = AutonomyGraduationTier.T0_SHADOW_NURSERY
        return self.evaluate_shadow_nursery_and_canary_promotion()

    def get_system_operations_and_finops_summary(self) -> JsonObject:
        """Returns comprehensive telemetry for System Operations, FinOps Budget & Catalog Stewardship."""
        epoch = self.cartridge_adapter.get_active_epoch_metadata()
        linker = self.cartridge_adapter.run_static_linker_check()
        families = self.cartridge_adapter.get_all_families()
        sample_fam = families[0]
        sample_slice = self.dual_graph_adapter.retrieve_pruned_neighborhood(
            sample_fam.display_title,
            top_k=2,
        )
        sample_frame = PromptCacheAttentionFrame.build(
            dual_graph_slice=sample_slice,
            cluster_context={"cluster_id": "SC-1", "family_id": sample_fam.family_id},
        )
        raw_fin = self._runtime_policies.get("finops_policy")
        finops_pol = raw_fin if isinstance(raw_fin, dict) else {}
        raw_att = self._runtime_policies.get("cognitive_attention_policy")
        att_pol = raw_att if isinstance(raw_att, dict) else {}

        staged_corrections = (
            self.state_repo.list_human_correction_events()
            if isinstance(self.state_repo, QuoteStateAuditExtensionPort)
            else ()
        )
        worm_valid = (
            bool(self.state_repo.verify_worm_hash_chain())
            if isinstance(self.state_repo, QuoteStateAuditExtensionPort)
            else True
        )

        phase7a_eval = self.evaluate_shadow_nursery_and_canary_promotion()
        phase7b_cal = self.run_isotonic_calibration_audit()
        active_tier, kill_engaged = self._get_autonomy_tuple()
        configured_quote_tier, rollout_stage = map_legacy_graduation_code_to_orthogonal_axes(
            active_tier.value
        )
        effective_quote_tier = resolve_effective_quote_autonomy_tier(
            configured_tier=configured_quote_tier,
            emergency_kill_switch_engaged=kill_engaged,
        )

        intake_provider = (
            str(self.intake_adapter.PROVIDER_NAME)
            if isinstance(self.intake_adapter, ProviderNamedAdapterPort)
            else "DocumentLayoutExtractionAdapter"
        )
        vision_provider = (
            str(self.drawing_vision_adapter.PROVIDER_NAME)
            if isinstance(self.drawing_vision_adapter, ProviderNamedAdapterPort)
            else "DrawingGeometryVisionAdapter"
        )
        lifter_provider = (
            str(self.slot_lifter.PROVIDER_NAME)
            if isinstance(self.slot_lifter, ProviderNamedAdapterPort)
            else "SemanticSlotLifterAdapter"
        )

        return json.loads(
            json.dumps(
                {
                    "execution_mode": "STAGE_1_LOCAL_ENGINE (0.00 Cloud Spend)",
                    "autonomy_tier": active_tier.value,
                    "quote_autonomy_tier": effective_quote_tier.value,
                    "nursery_rollout_stage": rollout_stage.value,
                    "kill_switch_state": (
                        "ENGAGED_T0_SHADOW_LOCK"
                        if kill_engaged
                        else "ARMED_HEALTHY (O(1) Downgrade to T0_SHADOW_NURSERY Ready)"
                    ),
                    "phase7a_shadow_and_canary": phase7a_eval,
                    "phase7b_isotonic_calibration": phase7b_cal,
                    "active_adapters": [
                        {
                            "port_name": "DocumentLayoutIntelligencePort",
                            "local_adapter": intake_provider,
                            "cloud_target": "Azure AI Document Intelligence (prebuilt-layout v4.0)",
                            "status": "ACTIVE_LOCAL",
                        },
                        {
                            "port_name": "DrawingGeometryVisionPort",
                            "local_adapter": vision_provider,
                            "cloud_target": "Azure AI Foundry Multimodal Vision (GPT-4o / Phi-Vision)",
                            "status": "ACTIVE_LOCAL",
                        },
                        {
                            "port_name": "SemanticSlotLifterPort",
                            "local_adapter": lifter_provider,
                            "cloud_target": "Azure OpenAI / Foundry Structured Outputs (Strict JSON Schema)",
                            "status": "ACTIVE_LOCAL",
                        },
                        {
                            "port_name": "GuardrailNotarySidecarPort",
                            "local_adapter": "Ed25519GuardrailNotarySidecar",
                            "cloud_target": "Dedicated Notary Sidecar + Azure Key Vault HSM",
                            "status": "ACTIVE_LOCAL",
                        },
                    ],
                    "active_driven_adapters": {
                        "document_layout_intelligence_port": intake_provider,
                        "drawing_geometry_vision_port": vision_provider,
                        "structured_semantic_slot_lifter_port": lifter_provider,
                        "catalog_cartridge_registry_port": "TenantCartridgeRegistryAdapter",
                        "hybrid_catalog_retrieval_port": "TenantCartridgeRegistryAdapter (Vector + BM25 + Ontology Graph RRF)",
                        "compliance_notary_port": "Ed25519GuardrailNotarySidecar",
                        "quotation_state_repository_port": "TransactionalQuoteStateRepository",
                        "technical_proposal_exporter_port": "TechnicalProposalDocumentExporter (.docx / .pdf / .xlsx)",
                    },
                    "finops_budget_governor": {
                        "monthly_ceiling_inr": int(str(finops_pol.get("monthly_ceiling_inr") or 0)),
                        "estimated_stage2_monthly_run_rate_inr": int(
                            str(finops_pol.get("estimated_stage2_monthly_run_rate_inr") or 0)
                        ),
                        "budget_utilization_pct": str(finops_pol.get("budget_utilization_pct") or "0.00"),
                        "prompt_cache_hit_ratio_target": str(
                            finops_pol.get("prompt_cache_hit_ratio_target") or "0.00"
                        ),
                        "cegar_max_repair_iterations": int(str(att_pol.get("max_cegar_cycles") or 3)),
                    },
                    "finops_telemetry": {
                        "cloud_spend_inr": str(finops_pol.get("cloud_spend_inr") or "0.0000"),
                        "daily_budget_cap_inr": str(finops_pol.get("daily_budget_cap_inr") or "0.0000"),
                        "prompt_cache_prefix_sha256": sample_frame.prefix_sha256,
                        "zone2_pruned_tokens": sample_frame.zone_2_estimated_tokens,
                        "zone2_token_budget_ceiling": int(str(att_pol.get("zone_2_max_tokens") or 300)),
                        "estimated_prefix_cache_reuse_pct": str(
                            finops_pol.get("estimated_prefix_cache_reuse_pct") or "0.00"
                        ),
                    },
                    "catalog_stewardship": {
                        "cartridge_epoch_id": epoch.cartridge_epoch_id,
                        "merkle_root_sha256": epoch.merkle_root_sha256,
                        "leaf_ont_sha256": epoch.leaf_ont_sha256,
                        "leaf_policy_sha256": epoch.leaf_policy_sha256,
                        "leaf_workflow_sha256": epoch.leaf_workflow_sha256,
                        "leaf_pref_val_sha256": epoch.leaf_pref_val_sha256,
                        "leaf_crucible_sha256": epoch.leaf_crucible_sha256,
                        "catalog_pdf_count": epoch.catalog_pdf_count,
                        "compiled_catalog_pdfs": epoch.catalog_pdf_count,
                        "families_count": len(families),
                        "compiled_product_families": len(families),
                        "linker_checks_c1_to_c5_passed": linker.all_passed,
                        "linker_checks": asdict(linker),
                        "worm_chain_valid": worm_valid,
                        "staged_override_events_count": len(staged_corrections),
                        "staged_human_corrections_count": len(staged_corrections),
                        "staged_override_events": [asdict(e) for e in staged_corrections[:20]],
                    },
                },
                default=lambda o: str(o)
                if isinstance(o, Decimal)
                else (o.value if isinstance(o, Enum) else str(o)),
            )
        )

    def get_system_summary_json(self) -> JsonObject:
        epoch = self.cartridge_adapter.get_active_epoch_metadata()
        linker = self.cartridge_adapter.run_static_linker_check()
        dev_ids = self.gt_parser.list_paired_ground_truth_case_ids("DEV_55")
        holdout_ids = self.gt_parser.list_paired_ground_truth_case_ids("BLIND_HOLDOUT_30")
        all_paired = self.gt_parser.list_paired_ground_truth_case_ids(None)

        families_list = [
            {
                "family_id": f.family_id,
                "display_title": f.display_title,
                "morphology": f.morphology.value,
                "prefix_token": f.prefix_token,
                "leaflet_enclosure_code": f.leaflet_enclosure_code,
                "max_family_pressure_bar": str(f.max_family_pressure_bar),
                "max_family_temp_c": str(f.max_family_temp_c),
            }
            for f in self.cartridge_adapter.get_all_families()
        ]
        all_case_keys = sorted(set(all_paired))
        cases_list = [
            {
                "canonical_case_id": str(cid),
                "eval_partition": self.cartridge_adapter.get_eval_split_partition(str(cid)).value,
            }
            for cid in all_case_keys
        ]
        worm_valid = (
            bool(self.state_repo.verify_worm_hash_chain())
            if isinstance(self.state_repo, QuoteStateAuditExtensionPort)
            else True
        )
        notary_pub_hex = (
            str(self.notary_sidecar.notary_public_key_hex)
            if isinstance(self.notary_sidecar, NotaryPublicKeyInspectionPort)
            else ""
        )

        return {
            "cartridge_epoch_id": epoch.cartridge_epoch_id,
            "merkle_root_sha256": epoch.merkle_root_sha256,
            "catalog_pdf_count": epoch.catalog_pdf_count,
            "families_count": len(families_list),
            "linker_all_passed": linker.all_passed,
            "dev_55_count": len(dev_ids),
            "blind_holdout_30_count": len(holdout_ids),
            "total_paired_cases": len(all_paired),
            "notary_public_key_hex": notary_pub_hex,
            "worm_chain_valid": worm_valid,
            "operations": self.get_system_operations_and_finops_summary(),
            "cartridge": {
                "cartridge_epoch_id": epoch.cartridge_epoch_id,
                "merkle_root_sha256": epoch.merkle_root_sha256,
                "catalog_pdf_count": epoch.catalog_pdf_count,
            },
            "counts": {
                "total_paired": len(all_paired),
                "dev_55": len(dev_ids),
                "holdout_30": len(holdout_ids),
            },
            "families": families_list,
            "cases": cases_list,
        }


EngineeringQuotationWorkbenchUseCase = QuotationWorkbenchUseCase
EngineeringQuotationWorkbenchService = QuotationWorkbenchUseCase
WorkbenchApplicationService = QuotationWorkbenchUseCase
DealDeskWorkbenchService = QuotationWorkbenchUseCase

__all__ = [
    "DealDeskWorkbenchService",
    "EngineeringQuotationWorkbenchService",
    "EngineeringQuotationWorkbenchUseCase",
    "QuotationWorkbenchUseCase",
    "WorkbenchApplicationService",
]

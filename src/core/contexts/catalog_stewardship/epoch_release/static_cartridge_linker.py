"""Pure Core Unified 15-Gate `StaticCartridgeLinker` (`C1..C15`), `5`-Leaf Merkle Seal & Epoch Promotion Gate (`Q-SS-50`).

Coordinates (`RULE-03`):
- [Row 5: System of Compliance x Col 1: Pure Symbolic Verification Kernel]
- Is It a Sidecar?: NO (`0` external SDKs, `0` binary floats, `0` `Any`, `0` hardcoded tenant/vertical literals).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from enum import StrEnum
from types import MappingProxyType
from uuid import UUID

from src.core.contexts.catalog_stewardship.epoch_release.epoch_seal_verifier import (
    recompute_five_leaf_merkle_root,
)
from src.core.contexts.catalog_stewardship.epoch_release.release_rollout_gate import (
    verify_check_c10_market_channel_lens_closure,
)
from src.core.contexts.catalog_stewardship.ontology_and_morphology.legacy_obsolescence_mapper import (
    CatalogLifecycleState,
    LegacyToModernTransducerSpec,
)
from src.core.contexts.catalog_stewardship.ontology_and_morphology.morphology_ast import (
    CompiledFamilyMorphologyAst,
    GateG2BijectiveProofReport,
)
from src.core.contexts.catalog_stewardship.ontology_and_morphology.oem_tuple_matrix import (
    CompiledOemOperatingTuple,
)
from src.core.contexts.catalog_stewardship.safety_engineering.connection_clearance_evaluator import (
    ClearancePolicyDefaults,
    DT04_NOZZLE_CLEARANCE_TABLE,
    FamilyInsertionClearanceSpec,
    InsertionDirectionKind,
    MechanicalConnectionSpec,
    MountingTopologyKind,
    NormativeFlangeDrillingRow,
    PipeScheduleBoreSpec,
    ThreadGeometrySpec,
    evaluate_connection_and_bore_clearance,
)
from src.core.contexts.catalog_stewardship.safety_engineering.fluid_humility_evaluator import (
    DT01_WETTED_ROLE_MODALITY_TABLE,
    DT02_FLUID_FOG_TQ_TABLE,
    DT03_PROCESS_FOULING_GUARD_TABLE,
)
from src.core.contexts.catalog_stewardship.safety_engineering.pt_envelope_evaluator import (
    CompiledFamilyPTEnvelopeAST,
)
from src.core.contexts.catalog_stewardship.safety_engineering.statutory_cert_evaluator import (
    CompiledStatutoryHypergraphAST,
    DT05_STATUTORY_MODALITY_TABLE,
)
from src.core.contexts.catalog_stewardship.studio_curation.market_channel_lens import (
    MarketChannelLensSpec,
)
from src.core.contexts.catalog_stewardship.studio_curation.preference_tiebreaker import (
    ApplicationFamilyRankEntry,
    DT06_HOUSE_MATERIAL_TRACK_TABLE,
    MaterialCostProxyTier,
    SlotOptionPreferenceEntry,
    verify_check_c7_preferences_and_v1_firewall,
)
from src.core.contexts.catalog_stewardship.studio_curation.studio_lifecycle_gate import (
    ConsumableSpareKitClosureEntry,
    verify_check_c9_legacy_transducer_and_spare_closure,
)
from src.core.shared_kernel.demand.demand_supply_seam_receipts import (
    SkillPlaybookVerificationSummary,
    build_skill_playbook_verification_summary,
)
from src.core.shared_kernel.primitives import JsonValue, is_binary_float_value
from src.core.shared_kernel.supply.supply_linker_diagnostic_contracts import (
    CANONICAL_LINKER_GATE_ORDER,
    CompilerDiagnosticProposalDto,
    ConsumableSpareRequirementSpec,
    DiagnosticProposalStatus,
    DiagnosticSeverity,
    DrgTableStateCountEntry,
    GateC12IdentityAndCoprintInput,
    GateC13LexiconAndPrefixInput,
    GateC14IsolationAndPackInput,
    GateC15CompletenessAndMerkleInput,
    ProposedPatchOpKind,
    SpecialistStepAttestationInput,
    StaticCartridgeLinkerReportDto,
    StaticLinkerGateCode,
    StaticLinkerGateOutcomeDto,
    aggregate_15gate_linker_report,
    canonicalize_linker_jcs_str,
    compute_deterministic_proposal_uuid,
    compute_diagnostic_fingerprint,
    evaluate_gate_c12_identity_and_coprint,
    evaluate_gate_c13_lexicon_and_prefix,
    evaluate_gate_c14_tenant_vertical_isolation,
    evaluate_gate_c15_completeness_and_merkle,
)
from src.core.systems.decision_table_engine import (
    DecisionTableVerificationError,
    DeclarativeDecisionTableAST,
    verify_decision_table_completeness_and_safety,
)
from src.core.systems.skill_playbook_engine import (
    ContractedSkillPlaybook,
    verify_check_c11_hoare_skill_subtyping_closure,
)


class CompilationBuildKind(StrEnum):
    COLD_START_WAVE1_BROCHURE_E0 = "COLD_START_WAVE1_BROCHURE_E0"
    COLD_START_WAVE2_PRECEDENT_E1 = "COLD_START_WAVE2_PRECEDENT_E1"
    ROLLING_STEADY_STATE_DRAFT = "ROLLING_STEADY_STATE_DRAFT"
    EMERGENCY_SAFETY_HOTFIX_FORK = "EMERGENCY_SAFETY_HOTFIX_FORK"


class FamilyBuildDisposition(StrEnum):
    PROMOTE_CANDIDATE_DELTA = "PROMOTE_CANDIDATE_DELTA"
    CARRY_FORWARD_PRIOR_EPOCH = "CARRY_FORWARD_PRIOR_EPOCH"
    COMPILED_QUARANTINED_MANUAL_HOLD = "COMPILED_QUARANTINED_MANUAL_HOLD"
    RETIRED_IN_BUILD = "RETIRED_IN_BUILD"


class CanaryExecutionMode(StrEnum):
    MODE_B1_SYMBOLIC_ONLY_ZERO_LLM = "MODE_B1_SYMBOLIC_ONLY_ZERO_LLM"
    MODE_B2_NEURAL_LIFT_PLUS_SYMBOLIC = "MODE_B2_NEURAL_LIFT_PLUS_SYMBOLIC"


@dataclass(frozen=True, slots=True)
class CanonicalFiveLeafMerkleDigests:
    """Canonical `5`-Leaf Merkle Seal digests."""

    leaf_c1_ontology_and_lexical_sha256: str
    leaf_c2_physics_and_standards_sha256: str
    leaf_c3_verified_drg_and_gates_sha256: str
    leaf_c4_preferences_hooks_templates_sha256: str
    leaf_c5_provenance_worm_crucible_sha256: str

    def merkle_root_sha256(self) -> str:
        """Delegates directly to single-owner `recompute_five_leaf_merkle_root`."""
        return recompute_five_leaf_merkle_root(
            leaf_ont_sha256=self.leaf_c1_ontology_and_lexical_sha256,
            leaf_policy_sha256=self.leaf_c2_physics_and_standards_sha256,
            leaf_workflow_sha256=self.leaf_c3_verified_drg_and_gates_sha256,
            leaf_pref_val_sha256=self.leaf_c4_preferences_hooks_templates_sha256,
            leaf_crucible_sha256=self.leaf_c5_provenance_worm_crucible_sha256,
        )

    def to_dict(self) -> dict[str, str]:
        return {
            "merkle_root_sha256": self.merkle_root_sha256(),
            "leaf_c1_ontology_and_lexical_sha256": self.leaf_c1_ontology_and_lexical_sha256,
            "leaf_c2_physics_and_standards_sha256": self.leaf_c2_physics_and_standards_sha256,
            "leaf_c3_verified_drg_and_gates_sha256": self.leaf_c3_verified_drg_and_gates_sha256,
            "leaf_c4_preferences_hooks_templates_sha256": self.leaf_c4_preferences_hooks_templates_sha256,
            "leaf_c5_provenance_worm_crucible_sha256": self.leaf_c5_provenance_worm_crucible_sha256,
        }


def select_canary_execution_mode(
    prior_epoch: CanonicalFiveLeafMerkleDigests | None,
    candidate_build: CanonicalFiveLeafMerkleDigests,
) -> CanaryExecutionMode:
    """Skip neural re-lifting whenever `Leaf C1` is unchanged."""
    if (
        prior_epoch is not None
        and prior_epoch.leaf_c1_ontology_and_lexical_sha256
        == candidate_build.leaf_c1_ontology_and_lexical_sha256
    ):
        return CanaryExecutionMode.MODE_B1_SYMBOLIC_ONLY_ZERO_LLM
    return CanaryExecutionMode.MODE_B2_NEURAL_LIFT_PLUS_SYMBOLIC


def requires_safety_approver_cosignature(
    prior_epoch: CanonicalFiveLeafMerkleDigests | None,
    candidate_build: CanonicalFiveLeafMerkleDigests,
    *,
    touched_dt01_through_dt05: bool = False,
    touched_t1_cert_or_t3_normative_pack: bool = False,
    is_emergency_safety_revocation: bool = False,
) -> bool:
    """Requires `SAFETY_APPROVER` co-sign on baseline `Epoch E0` or any `Leaf C2` / `DT-01..05` safety delta."""
    if prior_epoch is None or is_emergency_safety_revocation:
        return True
    if touched_dt01_through_dt05 or touched_t1_cert_or_t3_normative_pack:
        return True
    return (
        prior_epoch.leaf_c2_physics_and_standards_sha256
        != candidate_build.leaf_c2_physics_and_standards_sha256
    )


@dataclass(frozen=True, slots=True)
class EpochPromotionGateInput:
    build_id: UUID
    build_kind: CompilationBuildKind
    static_linker_checks_c1_to_c15_passed: bool
    zero_history_gate_g2_passed: bool
    unresolved_red_tickets_in_promoted_families: int
    stale_unconfirmed_overlays_in_promoted_families: int
    unflagged_canary_safety_violations: int
    masked_holdout_delta_pct: Decimal
    catalog_steward_signed: bool
    safety_approver_signed: bool
    safety_cosign_required: bool
    static_linker_checks_c1_to_c8_passed: bool | None = None


def evaluate_epoch_promotion_readiness(gate: EpochPromotionGateInput) -> tuple[bool, tuple[str, ...]]:
    """Deterministic `Stage W10` Epoch-Seal Gate requiring full `C1..C15` pass."""
    blockers: list[str] = []
    if not gate.static_linker_checks_c1_to_c15_passed or gate.static_linker_checks_c1_to_c8_passed is False:
        blockers.append("STATIC_LINKER_C1_TO_C15_FAILED")
    if not gate.zero_history_gate_g2_passed:
        blockers.append("ZERO_HISTORY_BIJECTIVE_GATE_G2_FAILED")
    if gate.unresolved_red_tickets_in_promoted_families > 0:
        blockers.append("UNRESOLVED_RED_CONFLICT_TICKETS_PRESENT")
    if gate.stale_unconfirmed_overlays_in_promoted_families > 0:
        blockers.append("STALE_PREMISE_STEWARD_OVERLAY_UNCONFIRMED")
    if gate.unflagged_canary_safety_violations > 0:
        blockers.append("CANARY_UNFLAGGED_SAFETY_VIOLATION")
    if gate.masked_holdout_delta_pct < Decimal("0.00"):
        blockers.append(f"HOLDOUT_REGRESSION_BELOW_ZERO:{gate.masked_holdout_delta_pct}")
    if (
        not gate.catalog_steward_signed
        and gate.build_kind is not CompilationBuildKind.EMERGENCY_SAFETY_HOTFIX_FORK
    ):
        blockers.append("MISSING_CATALOG_STEWARD_SIGNATURE")
    if gate.safety_cosign_required and not gate.safety_approver_signed:
        blockers.append("MISSING_SAFETY_APPROVER_COSIGNATURE")
    return (len(blockers) == 0, tuple(blockers))


@dataclass(frozen=True, slots=True)
class CandidateFamilyLinkerInput:
    """Per-family bundle fed into unified `StaticCartridgeLinker` (`C1..C15`)."""

    family_code: str
    variant_partition_key: str
    disposition: FamilyBuildDisposition
    authority_tier: str
    morphology_ast: CompiledFamilyMorphologyAst
    gate_g2_report: GateG2BijectiveProofReport
    oem_tuples: tuple[CompiledOemOperatingTuple, ...]
    dependency_edges: tuple[tuple[str, str, str], ...]
    pt_ast: CompiledFamilyPTEnvelopeAST | None
    statutory_ast: CompiledStatutoryHypergraphAST | None
    open_red_conflict_count: int
    stale_overlay_count: int = 0


@dataclass(frozen=True, slots=True)
class DisjointConnectionProbePair:
    """Pair of distinct mechanical standards that `Check C3` proves never silently equate."""

    probe_label: str
    buyer_conn: MechanicalConnectionSpec
    instrument_conn: MechanicalConnectionSpec


@dataclass(frozen=True, slots=True)
class TemplateCheckC8SummaryInput:
    """Summary of active corporate template pack fed into `Check C8`."""

    pack_sha256: str
    passed: bool
    verified_anchor_count: int
    required_anchor_count: int
    pricing_in_scope: bool
    diagnostics: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class LinkerCheckResult:
    """Single check verdict in legacy/diagnostic summaries."""

    check_code: str
    title: str
    passed: bool
    summary: str
    diagnostics: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, JsonValue]:
        return {
            "check_code": self.check_code,
            "title": self.title,
            "passed": self.passed,
            "summary": self.summary,
            "diagnostics": list(self.diagnostics),
        }


@dataclass(frozen=True, slots=True)
class StaticCartridgeLinkerReport:
    """Compatibility summary view over `StaticCartridgeLinkerReportDto`."""

    all_passed: bool
    gate_g2_all_promoted_passed: bool
    promoted_family_count: int
    quarantined_hold_family_count: int
    total_drg_verified_states: int
    drg_states_by_table: Mapping[str, int]
    checks: tuple[LinkerCheckResult, ...]
    merkle_digests: CanonicalFiveLeafMerkleDigests
    recommended_canary_mode: CanaryExecutionMode
    safety_cosign_required: bool
    skill_playbook_summary: SkillPlaybookVerificationSummary | None = None
    linker_dto: StaticCartridgeLinkerReportDto | None = None

    def to_dict(self) -> dict[str, JsonValue]:
        out: dict[str, JsonValue] = {
            "all_passed": self.all_passed,
            "gate_g2_all_promoted_passed": self.gate_g2_all_promoted_passed,
            "promoted_family_count": self.promoted_family_count,
            "quarantined_hold_family_count": self.quarantined_hold_family_count,
            "total_drg_verified_states": self.total_drg_verified_states,
            "drg_states_by_table": dict(self.drg_states_by_table),
            "checks": [c.to_dict() for c in self.checks],
            "merkle_digests": self.merkle_digests.to_dict(),
            "recommended_canary_mode": self.recommended_canary_mode.value,
            "safety_cosign_required": self.safety_cosign_required,
        }
        if self.skill_playbook_summary is not None:
            out["skill_playbook_summary"] = {
                "verified_playbook_count": self.skill_playbook_summary.verified_playbook_count,
                "total_reference_slice_count": self.skill_playbook_summary.total_reference_slice_count,
                "leaf_skills_sha256": self.skill_playbook_summary.leaf_skills_sha256,
                "subtyping_closed": self.skill_playbook_summary.subtyping_closed,
                "diagnostics": list(self.skill_playbook_summary.diagnostics),
            }
        if self.linker_dto is not None:
            out["report_sha256"] = self.linker_dto.report_sha256
            out["all_gates_c1_to_c15_passed"] = self.linker_dto.all_gates_c1_to_c15_passed
            out["c11_leaf_skills_sha256"] = self.linker_dto.c11_leaf_skills_sha256
        return out


def _has_cycle(edges: Sequence[tuple[str, str]]) -> bool:
    adj: dict[str, set[str]] = {}
    nodes: set[str] = set()
    for u, v in edges:
        uu, vv = u.strip().upper(), v.strip().upper()
        if uu == vv:
            return True
        adj.setdefault(uu, set()).add(vv)
        nodes.add(uu)
        nodes.add(vv)
    state: dict[str, int] = {n: 0 for n in nodes}

    def _visit(cur: str) -> bool:
        state[cur] = 1
        for nxt in adj.get(cur, ()):
            st = state.get(nxt, 0)
            if st == 1 or (st == 0 and _visit(nxt)):
                return True
        state[cur] = 2
        return False

    return any(state[n] == 0 and _visit(n) for n in sorted(nodes))


def _assert_finite_decimal(val: object, label: str, out_diags: list[str]) -> None:
    if val is None:
        return
    if is_binary_float_value(val):
        out_diags.append(f"C3_FLOAT_VIOLATION:{label}")
        return
    try:
        dec = val if isinstance(val, Decimal) else Decimal(str(val))
        if not dec.is_finite():
            out_diags.append(f"C3_NON_FINITE_DECIMAL:{label}")
    except (InvalidOperation, ValueError, TypeError):
        out_diags.append(f"C3_UNPARSEABLE_DECIMAL:{label}")


def _emit_gate_outcome_and_proposals(
    *,
    tenant_id: UUID,
    build_id: UUID,
    gate_code: StaticLinkerGateCode,
    title: str,
    passed_summary: str,
    failed_summary: str,
    evaluated_count: int,
    violations: Sequence[tuple[str, str, str, ProposedPatchOpKind, dict[str, JsonValue]]],
    proposals_out: list[CompilerDiagnosticProposalDto],
    overlay_kind: str = "PATCH_FAMILY_IDENTITY_AND_LEXICON",
) -> StaticLinkerGateOutcomeDto:
    if not violations:
        return StaticLinkerGateOutcomeDto(
            gate_code=gate_code,
            title=title[:160],
            passed=True,
            severity_if_failed=DiagnosticSeverity.HARD_BLOCK,
            summary=passed_summary[:1000],
            diagnostic_codes=(),
            evaluated_item_count=evaluated_count,
            failed_item_count=0,
        )
    diag_codes: list[str] = []
    for dcode, fam, headline, op, payload in violations:
        diag_codes.append(dcode)
        pj = canonicalize_linker_jcs_str(payload)
        fp = compute_diagnostic_fingerprint(
            tenant_id=tenant_id,
            build_id=build_id,
            gate_code=gate_code,
            family_code=fam,
            diagnostic_code=dcode,
            proposed_patch_op=op,
            proposed_payload_json=pj,
        )
        pid = compute_deterministic_proposal_uuid(
            tenant_id=tenant_id,
            build_id=build_id,
            gate_code=gate_code,
            family_code=fam,
            diagnostic_fingerprint=fp,
        )
        proposals_out.append(
            CompilerDiagnosticProposalDto(
                proposal_id=pid,
                tenant_id=tenant_id,
                build_id=build_id,
                gate_code=gate_code,
                severity=DiagnosticSeverity.HARD_BLOCK,
                diagnostic_code=dcode,
                family_code=fam,
                headline=headline[:240],
                evidence_page=None,
                evidence_bbox_bps=None,
                proposed_overlay_kind=overlay_kind,
                proposed_patch_op=op,
                proposed_payload_json=pj,
                diagnostic_fingerprint=fp,
                expected_family_epoch=0,
                status=DiagnosticProposalStatus.OPEN,
                auto_fix_eligible=False,
                human_signoff_required=True,
            )
        )
    return StaticLinkerGateOutcomeDto(
        gate_code=gate_code,
        title=title[:160],
        passed=False,
        severity_if_failed=DiagnosticSeverity.HARD_BLOCK,
        summary=failed_summary[:1000],
        diagnostic_codes=tuple(diag_codes[:256]),
        evaluated_item_count=evaluated_count,
        failed_item_count=len(violations),
    )


def run_static_cartridge_linker_c1_to_c15(
    *,
    tenant_id: UUID,
    build_id: UUID,
    families: Sequence[CandidateFamilyLinkerInput],
    known_curve_ids: frozenset[str],
    known_certificate_ids: frozenset[str],
    all_standards_ratified: bool,
    committed_cohort_slice_count: int,
    uncommitted_staged_slice_count: int,
    material_tiers: Sequence[MaterialCostProxyTier],
    application_ranks: Sequence[ApplicationFamilyRankEntry],
    slot_preferences: Sequence[SlotOptionPreferenceEntry],
    upgrade_directed_edges: Sequence[tuple[str, str]],
    flange_table: Mapping[tuple[str, int, str], NormativeFlangeDrillingRow],
    schedules_by_dn: Mapping[int, tuple[PipeScheduleBoreSpec, ...]],
    thread_table: Mapping[tuple[str, str], ThreadGeometrySpec],
    clearance_policy: ClearancePolicyDefaults,
    disjoint_connection_probes: Sequence[DisjointConnectionProbePair],
    template_c8: TemplateCheckC8SummaryInput,
    c12_input: GateC12IdentityAndCoprintInput,
    c13_input: GateC13LexiconAndPrefixInput,
    c14_input: GateC14IsolationAndPackInput,
    leaf_c1_sha256: str,
    leaf_c2_sha256: str,
    leaf_c3_sha256: str,
    leaf_c4_sha256: str,
    leaf_c5_pre_linker_sha256: str,
    c11_folded_into_leaf_c3: bool,
    production_mode: bool = True,
    specialist_attestations: Sequence[SpecialistStepAttestationInput] = (),
    ungrounded_override_ids: Sequence[str] = (),
    disjoint_probe_insertion_spec: FamilyInsertionClearanceSpec | None = None,
    dev55_sha256_set: frozenset[str] = frozenset(),
    holdout30_sha256_set: frozenset[str] = frozenset(),
    e0_cold_start_split_waiver: bool = False,
    drg_tables: Sequence[tuple[DeclarativeDecisionTableAST, int | None, str | None]] | None = None,
    expected_total_drg_states: int | None = None,
    transducers: Sequence[LegacyToModernTransducerSpec] = (),
    spare_kits: Sequence[ConsumableSpareKitClosureEntry] = (),
    spare_requirements: Sequence[ConsumableSpareRequirementSpec] = (),
    family_lifecycle_states: Mapping[str, CatalogLifecycleState] = MappingProxyType({}),
    family_capability_tags: Mapping[str, frozenset[str]] = MappingProxyType({}),
    required_cad_profile_by_spare_category: Mapping[str, str] = MappingProxyType({}),
    family_cad_profile_codes: Mapping[str, frozenset[str]] = MappingProxyType({}),
    lenses: Sequence[MarketChannelLensSpec] = (),
    known_statutory_regime_codes: frozenset[str] = frozenset(),
    skill_playbooks: Sequence[ContractedSkillPlaybook] = (),
) -> StaticCartridgeLinkerReportDto:
    """Single canonical zero-bypass 15-Gate StaticCartridgeLinker (`C1..C15`) returning tamper-evident DTO."""
    proposals: list[CompilerDiagnosticProposalDto] = []
    active_families = [
        f for f in families if f.disposition is not FamilyBuildDisposition.RETIRED_IN_BUILD
    ]
    promoted_families = [
        f
        for f in active_families
        if f.disposition
        in (FamilyBuildDisposition.PROMOTE_CANDIDATE_DELTA, FamilyBuildDisposition.CARRY_FORWARD_PRIOR_EPOCH)
    ]
    quarantined_families = [
        f for f in active_families if f.disposition is FamilyBuildDisposition.COMPILED_QUARANTINED_MANUAL_HOLD
    ]
    known_family_codes: set[str] = {f.family_code.strip().upper() for f in active_families}
    for fam in active_families:
        ast_f = fam.morphology_ast
        if ast_f.printed_prefix_token and (ast_f.slots or ast_f.discrete_skus or ast_f.eto_fields):
            pref_up = ast_f.printed_prefix_token.strip().upper()
            known_family_codes.add(pref_up)
            if ast_f.slots:
                delim = ast_f.slot_delimiter or "-"
                for opt in ast_f.slots[0].options:
                    tok_up = opt.code_token.strip().upper()
                    if tok_up:
                        known_family_codes.add(f"{pref_up}{delim}{tok_up}")
        if ast_f.peer_family_code and ast_f.peer_slots:
            known_family_codes.add(ast_f.peer_family_code.strip().upper())

    # --- C1: Referential Closure ---
    c1_viols: list[tuple[str, str, str, ProposedPatchOpKind, dict[str, JsonValue]]] = []
    if not promoted_families:
        c1_viols.append(
            (
                "C1_ZERO_PROMOTED_FAMILIES",
                "GLOBAL_BUILD",
                "Zero promoted families present in candidate build",
                ProposedPatchOpKind.MANUAL_STEWARD_ACTION,
                {"promoted_family_count": 0},
            )
        )
    if not all_standards_ratified:
        c1_viols.append(
            (
                "C1_STRATUM_BETA_UNRATIFIED",
                "GLOBAL_BUILD",
                "Stratum-beta normative standards packs are not all Ed25519-ratified",
                ProposedPatchOpKind.RATIFY_STRATUM_BETA_PACK,
                {"all_standards_ratified": False},
            )
        )
    for fam in promoted_families:
        fu = fam.family_code.strip().upper()
        peer = fam.morphology_ast.peer_family_code
        if peer and peer.strip().upper() not in known_family_codes:
            c1_viols.append(
                (
                    "C1_DANGLING_PEER_FAMILY",
                    fu,
                    f"Dangling peer_family_code '{peer}' on {fu}",
                    ProposedPatchOpKind.MANUAL_STEWARD_ACTION,
                    {"family_code": fu, "peer_family_code": peer},
                )
            )
        for src_f, dst_f, kind in fam.dependency_edges:
            if src_f.strip().upper() not in known_family_codes or dst_f.strip().upper() not in known_family_codes:
                c1_viols.append(
                    (
                        "C1_DANGLING_DEPENDENCY_EDGE",
                        fu,
                        f"Dangling dependency edge {src_f}->{dst_f} ({kind})",
                        ProposedPatchOpKind.MANUAL_STEWARD_ACTION,
                        {"from_family": src_f, "to_family": dst_f, "kind": kind},
                    )
                )
        if fam.pt_ast is not None:
            for c_id in fam.pt_ast.referenced_curves:
                if c_id not in known_curve_ids:
                    c1_viols.append(
                        (
                            "C1_DANGLING_PT_CURVE",
                            fu,
                            f"Dangling P-T curve_id '{c_id}' on {fu}",
                            ProposedPatchOpKind.RATIFY_STRATUM_BETA_PACK,
                            {"family_code": fu, "curve_id": c_id},
                        )
                    )
        if fam.statutory_ast is not None:
            for gr in fam.statutory_ast.grants:
                if gr.evidence_tier == "T1_VERIFIED_CERT_PDF":
                    if not gr.cert_id or gr.cert_id not in known_certificate_ids:
                        c1_viols.append(
                            (
                                "C1_DANGLING_T1_CERT",
                                fu,
                                f"Dangling T1 cert_id '{gr.cert_id}' on {fu}",
                                ProposedPatchOpKind.MANUAL_STEWARD_ACTION,
                               {"family_code": fu, "cert_id": str(gr.cert_id or "")},
                            )
                        )
    out_c1 = _emit_gate_outcome_and_proposals(
        tenant_id=tenant_id,
        build_id=build_id,
        gate_code=StaticLinkerGateCode.C1_MORPHOLOGY_AND_G2,
        title="Referential Closure (Curves, Certificates, Peers & Dependency Edges)",
        passed_summary=f"Verified {len(promoted_families)} promoted families with 0 dangling references.",
        failed_summary=f"{len(c1_viols)} referential closure violation(s) found.",
        evaluated_count=max(1, len(promoted_families)),
        violations=c1_viols,
        proposals_out=proposals,
    )

    # --- C2: DAG Acyclicity & Tier C4 Non-Orderable Fence ---
    c2_viols: list[tuple[str, str, str, ProposedPatchOpKind, dict[str, JsonValue]]] = []
    directed_tax_edges: list[tuple[str, str]] = []
    for fam in active_families:
        fu = fam.family_code.strip().upper()
        if fam.disposition is FamilyBuildDisposition.PROMOTE_CANDIDATE_DELTA and "C4" in fam.authority_tier.upper():
            c2_viols.append(
                (
                    "C2_TIER_C4_ORDERABLE_VIOLATION",
                    fu,
                    f"Compendium family {fu} ({fam.authority_tier}) cannot be orderable",
                    ProposedPatchOpKind.MANUAL_STEWARD_ACTION,
                    {"family_code": fu, "authority_tier": fam.authority_tier},
                )
            )
        for src_f, dst_f, kind in fam.dependency_edges:
            if kind == "C2_ACCESSORY_TO_C1_HOST":
                directed_tax_edges.append((src_f, dst_f))
    if _has_cycle(directed_tax_edges):
        c2_viols.append(
            (
                "C2_DEPENDENCY_DAG_CYCLE",
                "GLOBAL_BUILD",
                "Cycle detected in C2_ACCESSORY_TO_C1_HOST dependency DAG",
                ProposedPatchOpKind.MANUAL_STEWARD_ACTION,
                {"edge_count": len(directed_tax_edges)},
            )
        )
    if _has_cycle(upgrade_directed_edges):
        c2_viols.append(
            (
                "C2_UPGRADE_DAG_CYCLE",
                "GLOBAL_BUILD",
                "Cycle detected in material upgrade preorder DAG",
                ProposedPatchOpKind.MANUAL_STEWARD_ACTION,
                {"edge_count": len(upgrade_directed_edges)},
            )
        )
    out_c2 = _emit_gate_outcome_and_proposals(
        tenant_id=tenant_id,
        build_id=build_id,
        gate_code=StaticLinkerGateCode.C2_JOIN_ACYCLICITY,
        title="DAG Acyclicity & Tier C4 Non-Orderable Compendium Fence",
        passed_summary="0 cycles across accessory/upgrade DAGs and 0 orderable Tier C4 compendia.",
        failed_summary=f"{len(c2_viols)} DAG or Tier C4 violation(s).",
        evaluated_count=max(1, len(active_families) + len(upgrade_directed_edges)),
        violations=c2_viols,
        proposals_out=proposals,
    )

    # --- C3: Exact Decimal Parseability & Cross-Standard Disjointness ---
    c3_viols: list[tuple[str, str, str, ProposedPatchOpKind, dict[str, JsonValue]]] = []
    c3_raw_diags: list[str] = []
    for fam in promoted_families:
        fu = fam.family_code.strip().upper()
        for oem in fam.oem_tuples:
            fam_diags: list[str] = []
            _assert_finite_decimal(oem.p_min_bar_g, f"{fu}.{oem.oem_model_code}.p_min", fam_diags)
            _assert_finite_decimal(oem.p_max_bar_g, f"{fu}.{oem.oem_model_code}.p_max", fam_diags)
            _assert_finite_decimal(oem.t_min_c, f"{fu}.{oem.oem_model_code}.t_min", fam_diags)
            _assert_finite_decimal(oem.t_max_c, f"{fu}.{oem.oem_model_code}.t_max", fam_diags)
            if fam_diags:
                c3_raw_diags.extend(fam_diags)
                c3_viols.append(
                    (
                        "C3_INVALID_DECIMAL_BOUND",
                        fu,
                        f"Invalid Decimal numeric envelope on {fu}.{oem.oem_model_code}",
                        ProposedPatchOpKind.MANUAL_STEWARD_ACTION,
                        {"family_code": fu, "model_code": oem.oem_model_code, "detail": fam_diags[0]},
                    )
                )
        if fam.pt_ast is not None:
            for cell in fam.pt_ast.step_cells:
                cell_diags: list[str] = []
                _assert_finite_decimal(cell.p_max_bar_g, f"{fu}.{cell.scope_tuple_key}.p_max", cell_diags)
                _assert_finite_decimal(cell.t_max_c, f"{fu}.{cell.scope_tuple_key}.t_max", cell_diags)
                if cell_diags:
                    c3_raw_diags.extend(cell_diags)
                    c3_viols.append(
                        (
                            "C3_INVALID_DECIMAL_BOUND",
                            fu,
                            f"Invalid P-T Decimal bound on {fu}.{cell.scope_tuple_key}",
                            ProposedPatchOpKind.MANUAL_STEWARD_ACTION,
                            {"family_code": fu, "scope_tuple_key": cell.scope_tuple_key},
                        )
                    )

    if disjoint_connection_probes:
        probe_ins = disjoint_probe_insertion_spec or FamilyInsertionClearanceSpec(
            option_code="LINKER_DISJOINT_PROBE",
            mounting_topology=MountingTopologyKind.T1_DIRECT_THROAT_INSERTION,
            insertion_direction=InsertionDirectionKind.FROM_OUTSIDE_THROUGH_NOZZLE,
            rigid_insertion_od_mm=clearance_policy.default_min_radial_clearance_mm,
        )
        for probe in disjoint_connection_probes:
            v_disj = evaluate_connection_and_bore_clearance(
                buyer_conn=probe.buyer_conn,
                instrument_conn=probe.instrument_conn,
                insertion_spec=probe_ins,
                flange_table=flange_table,
                schedules_by_dn=schedules_by_dn,
                thread_table=thread_table,
                policy=clearance_policy,
            )
            if v_disj.passed:
                c3_viols.append(
                    (
                        "C3_CROSS_STANDARD_CONFLATION",
                        "GLOBAL_BUILD",
                        f"Cross-standard conflation: '{probe.probe_label}' illegally passed",
                        ProposedPatchOpKind.RATIFY_STRATUM_BETA_PACK,
                        {"probe_label": probe.probe_label},
                    )
                )
    out_c3 = _emit_gate_outcome_and_proposals(
        tenant_id=tenant_id,
        build_id=build_id,
        gate_code=StaticLinkerGateCode.C3_PHYSICS_SATISFIABILITY,
        title="Exact Decimal Parseability & Cross-Standard Disjointness",
        passed_summary=(
            f"All numeric envelopes finite Decimal; {len(disjoint_connection_probes)} cross-standard probe(s) verified."
        ),
        failed_summary=f"{len(c3_viols)} Decimal or cross-standard violation(s).",
        evaluated_count=max(1, len(promoted_families) + len(disjoint_connection_probes)),
        violations=c3_viols,
        proposals_out=proposals,
    )

    # --- C4: Non-Empty Family Feasibility & Gate G2 Bijection ---
    c4_viols: list[tuple[str, str, str, ProposedPatchOpKind, dict[str, JsonValue]]] = []
    for fam in promoted_families:
        fu = fam.family_code.strip().upper()
        ast = fam.morphology_ast
        has_options = bool(ast.slots or ast.discrete_skus or ast.eto_fields or fam.oem_tuples)
        if not has_options:
            c4_viols.append(
                (
                    "C4_EMPTY_FAMILY_OPTIONS",
                    fu,
                    f"Promoted family {fu}:{fam.variant_partition_key} has 0 valid options",
                    ProposedPatchOpKind.MANUAL_STEWARD_ACTION,
                    {"family_code": fu, "variant_partition_key": fam.variant_partition_key},
                )
            )
        if not fam.gate_g2_report.passed:
            c4_viols.append(
                (
                    "C4_GATE_G2_BIJECTION_FAILED",
                    fu,
                    (
                        f"Gate G2 failed on {fu}:{fam.variant_partition_key} "
                        f"({fam.gate_g2_report.passed_samples}/{fam.gate_g2_report.total_samples})"
                    ),
                    ProposedPatchOpKind.REPAIR_M7_MATRIX_BIJECTION,
                    {
                        "family_code": fu,
                        "passed_samples": fam.gate_g2_report.passed_samples,
                        "total_samples": fam.gate_g2_report.total_samples,
                    },
                )
            )
    out_c4 = _emit_gate_outcome_and_proposals(
        tenant_id=tenant_id,
        build_id=build_id,
        gate_code=StaticLinkerGateCode.C4_CORROSION_COHERENCE,
        title="Non-Empty Family Feasibility & Gate G2 Bijective Round-Trip",
        passed_summary=f"{len(promoted_families)}/{len(promoted_families)} promoted families feasible & Gate G2 verified.",
        failed_summary=f"{len(c4_viols)} family feasibility or Gate G2 failure(s).",
        evaluated_count=max(1, len(promoted_families)),
        violations=c4_viols,
        proposals_out=proposals,
    )

    # --- C5: DEV vs BLIND_HOLDOUT Airlock Split Disjointness ---
    c5_viols: list[tuple[str, str, str, ProposedPatchOpKind, dict[str, JsonValue]]] = []
    overlap = dev55_sha256_set.intersection(holdout30_sha256_set)
    if overlap:
        c5_viols.append(
            (
                "C5_WALL5_HOLDOUT_AIRLOCK_BREACH",
                "GLOBAL_BUILD",
                f"Wall 5 airlock breach: {len(overlap)} SHA-256 file(s) in both DEV and HOLDOUT",
                ProposedPatchOpKind.MANUAL_STEWARD_ACTION,
                {"overlap_count": len(overlap)},
            )
        )
    if not dev55_sha256_set and not holdout30_sha256_set and not e0_cold_start_split_waiver:
        c5_viols.append(
            (
                "C5_EMPTY_EVALUATION_SPLIT_UNWAIVED",
                "GLOBAL_BUILD",
                "EvaluationSplitManifest empty without explicit cold-start E0 waiver",
                ProposedPatchOpKind.MANUAL_STEWARD_ACTION,
                {"dev_count": 0, "holdout_count": 0, "e0_cold_start_split_waiver": False},
            )
        )
    out_c5 = _emit_gate_outcome_and_proposals(
        tenant_id=tenant_id,
        build_id=build_id,
        gate_code=StaticLinkerGateCode.C5_CRUCIBLE_REGRESSION,
        title="Evaluation Split Airlock Disjointness",
        passed_summary=(
            f"Evaluation split verified (dev={len(dev55_sha256_set)}, holdout={len(holdout30_sha256_set)}, 0 overlap)."
        ),
        failed_summary=f"{len(c5_viols)} evaluation split airlock violation(s).",
        evaluated_count=max(1, len(dev55_sha256_set) + len(holdout30_sha256_set)),
        violations=c5_viols,
        proposals_out=proposals,
    )

    # --- C6: [bbox] Provenance Closure, Anti-Cheat & CS-1 Cohort Fence ---
    c6_viols: list[tuple[str, str, str, ProposedPatchOpKind, dict[str, JsonValue]]] = []
    if uncommitted_staged_slice_count > 0:
        c6_viols.append(
            (
                "C6_UNCOMMITTED_STAGED_SLICES",
                "GLOBAL_BUILD",
                f"{uncommitted_staged_slice_count} staged slice(s) not ratified to COMMITTED_REGIME_1",
                ProposedPatchOpKind.MANUAL_STEWARD_ACTION,
                {"uncommitted_staged_slice_count": uncommitted_staged_slice_count},
            )
        )
    if committed_cohort_slice_count <= 0:
        c6_viols.append(
            (
                "C6_ZERO_COMMITTED_SLICES",
                "GLOBAL_BUILD",
                "Zero COMMITTED_REGIME_1 slices registered for candidate build",
                ProposedPatchOpKind.MANUAL_STEWARD_ACTION,
                {"committed_cohort_slice_count": committed_cohort_slice_count},
            )
        )
    for fam in promoted_families:
        fu = fam.family_code.strip().upper()
        ast = fam.morphology_ast
        if ast.use_common_host_slots or ast.fallback_text_synth_enabled:
            c6_viols.append(
                (
                    "C6_ANTI_CHEAT_HOST_SYNTH_ENABLED",
                    fu,
                    f"Shared host slots or fallback synthesis enabled on {fu}",
                    ProposedPatchOpKind.MANUAL_STEWARD_ACTION,
                    {"family_code": fu},
                )
            )
        prov = ast.primary_provenance
        if prov is None or not prov.filename.strip() or not prov.premise_sha256.strip():
            c6_viols.append(
                (
                    "C6_PROVENANCE_ANCHOR_MISSING",
                    fu,
                    f"Missing primary provenance anchor on {fu}",
                    ProposedPatchOpKind.MANUAL_STEWARD_ACTION,
                    {"family_code": fu},
                )
            )
        if fam.pt_ast is not None and fam.pt_ast.unconverted_hydrotest_scopes:
            c6_viols.append(
                (
                    "C6_UNPINNED_HYDROTEST_DIVISOR",
                    fu,
                    f"Unpinned hydrotest divisor scopes on {fu}",
                    ProposedPatchOpKind.MANUAL_STEWARD_ACTION,
                    {"family_code": fu, "scopes": list(fam.pt_ast.unconverted_hydrotest_scopes)},
                )
            )
        if fam.open_red_conflict_count > 0:
            c6_viols.append(
                (
                    "C6_OPEN_RED_CONFLICT_TICKETS",
                    fu,
                    f"{fam.open_red_conflict_count} open RED conflict ticket(s) on {fu}",
                    ProposedPatchOpKind.MANUAL_STEWARD_ACTION,
                    {"family_code": fu, "open_red_conflict_count": fam.open_red_conflict_count},
                )
            )
        if fam.stale_overlay_count > 0:
            c6_viols.append(
                (
                    "C6_STALE_PREMISE_OVERLAY",
                    fu,
                    f"{fam.stale_overlay_count} stale unconfirmed overlay(s) on {fu}",
                    ProposedPatchOpKind.MANUAL_STEWARD_ACTION,
                    {"family_code": fu, "stale_overlay_count": fam.stale_overlay_count},
                )
            )
    out_c6 = _emit_gate_outcome_and_proposals(
        tenant_id=tenant_id,
        build_id=build_id,
        gate_code=StaticLinkerGateCode.C6_OPEN_WORLD_ESCAPE,
        title="Provenance Closure, CS-1 Cohort Seal & Zero Open RED/Stale Overlays",
        passed_summary=f"CS-1 verified ({committed_cohort_slice_count} committed slices, 0 stale overlays).",
        failed_summary=f"{len(c6_viols)} provenance, CS-1, divisor, stale-overlay, or RED violation(s).",
        evaluated_count=max(1, len(promoted_families) + 2),
        violations=c6_viols,
        proposals_out=proposals,
    )

    # --- C7: Strict Preference Total Order, Data-Driven DRG Proof & Wall-1 Firewall ---
    c7_ok, c7_pref_diags = verify_check_c7_preferences_and_v1_firewall(
        material_tiers=material_tiers,
        application_ranks=application_ranks,
        slot_preferences=slot_preferences,
        upgrade_directed_edges=upgrade_directed_edges,
    )
    c7_viols: list[tuple[str, str, str, ProposedPatchOpKind, dict[str, JsonValue]]] = []
    if not c7_ok or c7_pref_diags:
        for idx, pdiag in enumerate(c7_pref_diags):
            c7_viols.append(
                (
                    "C7_PREFERENCE_OR_WALL1_VIOLATION",
                    "GLOBAL_BUILD",
                    f"Preference/Wall-1 check failed: {pdiag[:160]}",
                    ProposedPatchOpKind.MANUAL_STEWARD_ACTION,
                    {"index": idx, "detail": pdiag},
                )
            )
    effective_drgs: Sequence[tuple[DeclarativeDecisionTableAST, int | None, str | None]] = (
        drg_tables
        if drg_tables is not None
        else (
            (DT01_WETTED_ROLE_MODALITY_TABLE, 1, "TRUE"),
            (DT02_FLUID_FOG_TQ_TABLE, None, None),
            (DT03_PROCESS_FOULING_GUARD_TABLE, None, None),
            (DT04_NOZZLE_CLEARANCE_TABLE, None, None),
            (DT05_STATUTORY_MODALITY_TABLE, None, None),
            (DT06_HOUSE_MATERIAL_TRACK_TABLE, None, None),
        )
    )
    drg_entries: list[DrgTableStateCountEntry] = []
    total_drg_states = 0
    for tbl, veto_idx, veto_tok in effective_drgs:
        try:
            cnt = verify_decision_table_completeness_and_safety(
                tbl,
                safety_veto_axis_index=veto_idx,
                safety_veto_token=veto_tok,
            )
            drg_entries.append(DrgTableStateCountEntry(table_id=tbl.table_id, verified_state_count=cnt))
            total_drg_states += cnt
        except (DecisionTableVerificationError, ValueError, TypeError) as exc:
            c7_viols.append(
                (
                    "C7_DRG_VERIFICATION_FAILED",
                    "GLOBAL_BUILD",
                    f"DRG completeness/safety failure in {tbl.table_id}: {exc}",
                    ProposedPatchOpKind.RATIFY_STRATUM_BETA_PACK,
                    {"table_id": tbl.table_id, "error": str(exc)},
                )
            )
    if expected_total_drg_states is not None and total_drg_states != expected_total_drg_states:
        c7_viols.append(
            (
                "C7_DRG_STATE_COUNT_MISMATCH",
                "GLOBAL_BUILD",
                f"DRG state count {total_drg_states} != expected {expected_total_drg_states}",
                ProposedPatchOpKind.RATIFY_STRATUM_BETA_PACK,
                {"actual": total_drg_states, "expected": expected_total_drg_states},
            )
        )
    out_c7 = _emit_gate_outcome_and_proposals(
        tenant_id=tenant_id,
        build_id=build_id,
        gate_code=StaticLinkerGateCode.C7_FABRICATION_BOUNDS,
        title="Preference Total Order, DRG Proof & Wall-1 Commercial Firewall",
        passed_summary=(
            f"Verified {len(slot_preferences)} slot preference(s), {total_drg_states} DRG states, 0 Wall-1 leaks."
        ),
        failed_summary=f"{len(c7_viols)} preference, DRG, or Wall-1 violation(s).",
        evaluated_count=max(1, len(slot_preferences) + len(effective_drgs)),
        violations=c7_viols,
        proposals_out=proposals,
    )

    # --- C8: Corporate Output Template 6-Anchor Closure ---
    c8_viols: list[tuple[str, str, str, ProposedPatchOpKind, dict[str, JsonValue]]] = []
    if not template_c8.passed or template_c8.verified_anchor_count < template_c8.required_anchor_count:
        c8_viols.append(
            (
                "C8_TEMPLATE_SAFETY_ANCHOR_GAP",
                "GLOBAL_BUILD",
                (
                    f"Template safety anchor gap: {template_c8.verified_anchor_count}/"
                    f"{template_c8.required_anchor_count} anchors verified"
                ),
                ProposedPatchOpKind.REBIND_TEMPLATE_SAFETY_ANCHOR,
                {
                    "verified_anchor_count": template_c8.verified_anchor_count,
                    "required_anchor_count": template_c8.required_anchor_count,
                    "pack_sha256": template_c8.pack_sha256,
                },
            )
        )
    if template_c8.pricing_in_scope:
        c8_viols.append(
            (
                "C8_WALL1_PRICING_IN_SCOPE_FORBIDDEN",
                "GLOBAL_BUILD",
                "Wall 1 violation: template pricing_in_scope must remain False",
                ProposedPatchOpKind.REBIND_TEMPLATE_SAFETY_ANCHOR,
                {"pricing_in_scope": True},
            )
        )
    out_c8 = _emit_gate_outcome_and_proposals(
        tenant_id=tenant_id,
        build_id=build_id,
        gate_code=StaticLinkerGateCode.C8_ANCHOR_AND_TEMPLATE,
        title="Corporate Stationery 6-Slot Visible Safety Anchor Closure",
        passed_summary=(
            f"{template_c8.verified_anchor_count}/{template_c8.required_anchor_count} template safety anchors verified."
        ),
        failed_summary=f"{len(c8_viols)} corporate template safety anchor issue(s).",
        evaluated_count=max(1, template_c8.required_anchor_count),
        violations=c8_viols,
        proposals_out=proposals,
    )

    # --- C9: Legacy Transducer & Vertical-Pure Consumable Spare Closure ---
    eff_lifecycle: dict[str, CatalogLifecycleState] = dict(family_lifecycle_states)
    active_slot_tokens: dict[str, frozenset[tuple[str, str]]] = {}
    for fam in active_families:
        fu = fam.family_code.strip().upper()
        if fu not in eff_lifecycle and fam.disposition in (
            FamilyBuildDisposition.PROMOTE_CANDIDATE_DELTA,
            FamilyBuildDisposition.CARRY_FORWARD_PRIOR_EPOCH,
        ):
            eff_lifecycle[fu] = CatalogLifecycleState.ACTIVE_FOR_NEW_SYNTHESIS
        pairs = {
            (s.slot_id, opt.code_token)
            for s in fam.morphology_ast.slots
            for opt in s.options
        }
        active_slot_tokens[fu] = active_slot_tokens.get(fu, frozenset()) | frozenset(pairs)
    c9_ok, c9_errors = verify_check_c9_legacy_transducer_and_spare_closure(
        transducers=tuple(transducers),
        spare_kits=tuple(spare_kits),
        family_lifecycle_states=eff_lifecycle,
        active_family_slot_tokens=active_slot_tokens,
        required_cad_profile_by_spare_category=required_cad_profile_by_spare_category,
        family_cad_profile_codes=family_cad_profile_codes,
        spare_requirements=spare_requirements,
        family_capability_tags=family_capability_tags,
    )
    c9_viols: list[tuple[str, str, str, ProposedPatchOpKind, dict[str, JsonValue]]] = []
    if not c9_ok:
        for err in c9_errors:
            dcode = err.split(":", 1)[0] if err and ":" in err else "C9_LEGACY_OR_SPARE_CLOSURE_FAILED"
            c9_viols.append(
                (
                    dcode,
                    "GLOBAL_BUILD",
                    f"Gate C9 violation: {err[:180]}",
                    ProposedPatchOpKind.PIN_CONSUMABLE_SPARE_CLOSURE,
                    {"detail": err},
                )
            )
    out_c9 = _emit_gate_outcome_and_proposals(
        tenant_id=tenant_id,
        build_id=build_id,
        gate_code=StaticLinkerGateCode.C9_LEGACY_AND_SPARES,
        title="Legacy Transducer & Consumable Spare Capability Closure",
        passed_summary=(
            f"Verified {len(transducers)} transducer(s) and {len(spare_requirements)} spare requirement(s)."
        ),
        failed_summary=f"{len(c9_viols)} legacy transducer or spare capability violation(s).",
        evaluated_count=max(1, len(transducers) + len(spare_kits) + len(spare_requirements)),
        violations=c9_viols,
        proposals_out=proposals,
    )

    # --- C10: Market Channel Lens Closure, Disjointness & Cross-Lens Prefix Collision ---
    promoted_codes = frozenset(f.family_code.strip().upper() for f in promoted_families)
    c10_rep = verify_check_c10_market_channel_lens_closure(
        lenses=tuple(lenses),
        promoted_family_codes=promoted_codes,
        known_statutory_regime_codes=known_statutory_regime_codes,
    )
    c10_viols: list[tuple[str, str, str, ProposedPatchOpKind, dict[str, JsonValue]]] = []
    if not c10_rep.passed:
        if c10_rep.default_channel_count != 1:
            c10_viols.append(
                (
                    "C10_DEFAULT_CHANNEL_COUNT_INVALID",
                    "GLOBAL_BUILD",
                    f"Expected exactly 1 default MarketChannelLens, found {c10_rep.default_channel_count}",
                    ProposedPatchOpKind.RESOLVE_MARKET_LENS_COLLISION,
                    {"default_channel_count": c10_rep.default_channel_count},
                )
            )
        if c10_rep.unknown_family_refs:
            c10_viols.append(
                (
                    "C10_UNKNOWN_FAMILY_REF",
                    "GLOBAL_BUILD",
                    f"MarketChannelLens references unknown families: {list(c10_rep.unknown_family_refs[:5])}",
                    ProposedPatchOpKind.RESOLVE_MARKET_LENS_COLLISION,
                    {"unknown_family_refs": list(c10_rep.unknown_family_refs)},
                )
            )
        if c10_rep.unknown_statutory_refs:
            c10_viols.append(
                (
                    "C10_UNKNOWN_STATUTORY_REF",
                    "GLOBAL_BUILD",
                    f"MarketChannelLens references unknown statutory regimes: {list(c10_rep.unknown_statutory_refs[:5])}",
                    ProposedPatchOpKind.RESOLVE_MARKET_LENS_COLLISION,
                    {"unknown_statutory_refs": list(c10_rep.unknown_statutory_refs)},
                )
            )
        if c10_rep.colliding_partner_prefixes or c10_rep.cross_lens_prefix_collisions:
            c10_viols.append(
                (
                    "C10_PARTNER_PREFIX_COLLISION",
                    "GLOBAL_BUILD",
                    "Partner rebrand prefix collides with promoted family or another channel lens",
                    ProposedPatchOpKind.RESOLVE_MARKET_LENS_COLLISION,
                    {
                        "colliding_partner_prefixes": list(c10_rep.colliding_partner_prefixes),
                        "cross_lens_prefix_collisions": list(c10_rep.cross_lens_prefix_collisions),
                    },
                )
            )
        if c10_rep.overlapping_allowed_excluded_families:
            c10_viols.append(
                (
                    "C10_ALLOWED_EXCLUDED_OVERLAP",
                    "GLOBAL_BUILD",
                    "MarketChannelLens allowed_family_codes overlaps excluded_family_codes",
                    ProposedPatchOpKind.RESOLVE_MARKET_LENS_COLLISION,
                    {"overlaps": list(c10_rep.overlapping_allowed_excluded_families)},
                )
            )
    out_c10 = _emit_gate_outcome_and_proposals(
        tenant_id=tenant_id,
        build_id=build_id,
        gate_code=StaticLinkerGateCode.C10_MARKET_CHANNEL_LENS,
        title="Market Channel Lens Closure & Prefix Non-Collision",
        passed_summary=f"Verified {len(lenses)} market channel lens(es) with 1 default and 0 collisions.",
        failed_summary=f"{len(c10_viols)} market channel lens closure violation(s).",
        evaluated_count=max(1, len(lenses)),
        violations=c10_viols,
        proposals_out=proposals,
    )

    # --- C11: Contracted Skill Playbooks Hoare Subtyping (Pre-Merkle Leaf C3) ---
    known_slot_ids_by_family: dict[str, frozenset[str]] = {}
    for fam in active_families:
        fam_key = fam.family_code.strip().upper()
        slot_ids = {s.slot_id for s in fam.morphology_ast.slots if s.slot_id}
        slot_ids.update(f.field_id for f in fam.morphology_ast.eto_fields if f.field_id)
        known_slot_ids_by_family[fam_key] = known_slot_ids_by_family.get(fam_key, frozenset()) | frozenset(slot_ids)

    c11_report = verify_check_c11_hoare_skill_subtyping_closure(
        skill_playbooks,
        known_family_codes=frozenset(known_family_codes),
        known_slot_ids_by_family=known_slot_ids_by_family,
    )
    c11_viols: list[tuple[str, str, str, ProposedPatchOpKind, dict[str, JsonValue]]] = []
    if not c11_report.passed:
        for diag in c11_report.diagnostics:
            dcode = diag.split(":", 1)[0] if ":" in diag else "C11_SKILL_SUBTYPING_FAILED"
            c11_viols.append(
                (
                    dcode,
                    "GLOBAL_BUILD",
                    f"Gate C11 skill playbook violation: {diag[:180]}",
                    ProposedPatchOpKind.MANUAL_STEWARD_ACTION,
                    {"detail": diag},
                )
            )
    out_c11 = _emit_gate_outcome_and_proposals(
        tenant_id=tenant_id,
        build_id=build_id,
        gate_code=StaticLinkerGateCode.C11_SKILL_PLAYBOOKS,
        title="Contracted Skill Playbook Hoare Subtyping & Pre-Merkle C11 Closure",
        passed_summary=(
            f"Verified {c11_report.verified_playbook_count} skill playbook(s) "
            f"(c11_leaf_skills_sha256={c11_report.leaf_skills_sha256[:12]})."
        ),
        failed_summary=f"{len(c11_viols)} skill playbook Hoare subtyping violation(s).",
        evaluated_count=max(1, len(skill_playbooks)),
        violations=c11_viols,
        proposals_out=proposals,
    )

    # --- C12..C14: Layer-0 Pure Evaluators ---
    out_c12, props_c12 = evaluate_gate_c12_identity_and_coprint(c12_input)
    out_c13, props_c13 = evaluate_gate_c13_lexicon_and_prefix(c13_input)
    out_c14, props_c14 = evaluate_gate_c14_tenant_vertical_isolation(c14_input)
    proposals.extend(props_c12)
    proposals.extend(props_c13)
    proposals.extend(props_c14)

    upstream_c1_to_c14 = (
        out_c1,
        out_c2,
        out_c3,
        out_c4,
        out_c5,
        out_c6,
        out_c7,
        out_c8,
        out_c9,
        out_c10,
        out_c11,
        out_c12,
        out_c13,
        out_c14,
    )

    # --- C15: Live Specialist Completeness & Unified Merkle Pre-Seal Lock ---
    c15_in = GateC15CompletenessAndMerkleInput(
        tenant_id=tenant_id,
        build_id=build_id,
        production_mode=production_mode,
        specialist_attestations=tuple(specialist_attestations),
        ungrounded_override_ids=tuple(ungrounded_override_ids),
        leaf_c1_sha256=leaf_c1_sha256,
        leaf_c2_sha256=leaf_c2_sha256,
        leaf_c3_sha256=leaf_c3_sha256,
        leaf_c4_sha256=leaf_c4_sha256,
        leaf_c5_pre_linker_sha256=leaf_c5_pre_linker_sha256,
        c11_leaf_skills_sha256=c11_report.leaf_skills_sha256,
        c11_folded_into_leaf_c3=c11_folded_into_leaf_c3,
        upstream_c1_to_c14_outcomes=upstream_c1_to_c14,
    )
    out_c15, props_c15 = evaluate_gate_c15_completeness_and_merkle(c15_in)
    proposals.extend(props_c15)

    return aggregate_15gate_linker_report(
        tenant_id=tenant_id,
        build_id=build_id,
        promoted_family_count=len(promoted_families),
        quarantined_hold_family_count=len(quarantined_families),
        drg_table_counts=drg_entries,
        c11_leaf_skills_sha256=c11_report.leaf_skills_sha256,
        gate_outcomes=(*upstream_c1_to_c14, out_c15),
        diagnostic_proposals=proposals,
    )


def build_legacy_report_adapter(
    dto: StaticCartridgeLinkerReportDto,
    *,
    families: Sequence[CandidateFamilyLinkerInput],
    merkle_digests: CanonicalFiveLeafMerkleDigests,
    prior_epoch_digests: CanonicalFiveLeafMerkleDigests | None = None,
    c11_summary: SkillPlaybookVerificationSummary | None = None,
) -> StaticCartridgeLinkerReport:
    """Projects canonical 15-Gate `StaticCartridgeLinkerReportDto` into `StaticCartridgeLinkerReport` for UI consumers."""
    promoted = [
        f
        for f in families
        if f.disposition
        in (FamilyBuildDisposition.PROMOTE_CANDIDATE_DELTA, FamilyBuildDisposition.CARRY_FORWARD_PRIOR_EPOCH)
    ]
    g2_ok = all(f.gate_g2_report.passed for f in promoted) if promoted else False
    checks = tuple(
        LinkerCheckResult(
            check_code=out.gate_code.value,
            title=out.title,
            passed=out.passed,
            summary=out.summary,
            diagnostics=out.diagnostic_codes,
        )
        for out in dto.gate_outcomes
    )
    return StaticCartridgeLinkerReport(
        all_passed=dto.all_gates_c1_to_c15_passed,
        gate_g2_all_promoted_passed=g2_ok,
        promoted_family_count=dto.promoted_family_count,
        quarantined_hold_family_count=dto.quarantined_hold_family_count,
        total_drg_verified_states=dto.total_drg_verified_states,
        drg_states_by_table={d.table_id: d.verified_state_count for d in dto.drg_table_counts},
        checks=checks,
        merkle_digests=merkle_digests,
        recommended_canary_mode=select_canary_execution_mode(prior_epoch_digests, merkle_digests),
        safety_cosign_required=requires_safety_approver_cosignature(prior_epoch_digests, merkle_digests),
        skill_playbook_summary=c11_summary,
        linker_dto=dto,
    )


__all__: tuple[str, ...] = tuple(
    sorted(
        {
            "CanaryExecutionMode",
            "CandidateFamilyLinkerInput",
            "CanonicalFiveLeafMerkleDigests",
            "CompilationBuildKind",
            "DisjointConnectionProbePair",
            "EpochPromotionGateInput",
            "FamilyBuildDisposition",
            "LinkerCheckResult",
            "StaticCartridgeLinkerReport",
            "StaticCartridgeLinkerReportDto",
            "TemplateCheckC8SummaryInput",
            "build_legacy_report_adapter",
            "evaluate_epoch_promotion_readiness",
            "requires_safety_approver_cosignature",
            "run_static_cartridge_linker_c1_to_c15",
            "select_canary_execution_mode",
        }
    )
)

"""Pure Ring-2 Co-Printed Discriminator, Graphic-Chute `Gate G2` Verifier & Product-Space Coverage Prover (`FR-03 NS-1`).

Coordinates (`RULE-03`):
- [Row 2: System of Intelligence + Row 5: System of Compliance x Col 1: Pure Python Symbolic Prover (`₹0` CPU)]
- Is It a Sidecar?: NO (`0` external SDKs, `0` `src.core.ports` imports, `0` binary floats, `0` instance-pack nouns).

Implements `FR-03 § 3.4 NS-1`:
1. Co-printed multi-family table discriminator & `SoM` graphic ordering-chute slot proposal verification via
   `verify_coprint_sibling_distinctness` and `prove_morphology_bijection_gate_g2` (`Gate G2` bijective AST disjointness).
2. `₹0` pure-CPU `M1..M7` product-space witness generator exposing pairwise rule contradictions and uncovered
   `(Pressure, Temperature, Fluid)` duty cells prior to epoch seal.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
import hashlib
import json

from src.core.contexts.catalog_stewardship.ontology_and_morphology.morphology_ast import (
    CompiledFamilyMorphologyAst,
    CoPrintSiblingProjection,
    CorpusMorphologyArchetype,
    GateG2BijectiveProofReport,
    M7MatrixGateG2AuditReport,
    MorphologyAntiCheatViolationError,
    prove_morphology_bijection_gate_g2,
    verify_coprint_sibling_distinctness,
    verify_m7_matrix_gate_g2,
)
from src.core.contexts.catalog_stewardship.safety_engineering.corrosion_evaluator import (
    CompiledCorrosionMatrixAST,
    CorrosionVerdictState,
    FluidOperatingDemand,
    evaluate_wetted_vector_corrosion,
)
from src.core.contexts.catalog_stewardship.safety_engineering.pt_envelope_evaluator import (
    CompiledFamilyPTEnvelopeAST,
    EnvelopeVerdictStatus,
    ProcessDutyEnvelopeDemand,
    evaluate_pt_envelope_admissibility,
)
from src.core.shared_kernel.primitives import is_binary_float_value
from src.core.shared_kernel.spatial import NormalizedBBoxBps
from src.core.shared_kernel.supply.supply_variability_contracts import (
    CoPrintedFamilyDiscriminator,
    TabularMatrixSelectorAst,
)


def _require_exact_decimal(val: Decimal | int | str, *, label: str) -> Decimal:
    if isinstance(val, bool) or is_binary_float_value(val):
        raise TypeError(f"Exact Decimal required for {label}, got {type(val).__name__}.")
    dec = val if isinstance(val, Decimal) else Decimal(str(val))
    if not dec.is_finite():
        raise ValueError(f"Non-finite Decimal forbidden for {label}.")
    return dec


def _compute_ast_option_fingerprint(ast_obj: CompiledFamilyMorphologyAst) -> str:
    payload = ast_obj.to_dict()
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


@dataclass(frozen=True, slots=True)
class CoPrintedGraphicSiblingCandidate:
    """1-shot `[bbox]`-cropped co-printed sibling or 300-DPI `SoM` graphic ordering-chute AST candidate (`NS-1a`)."""

    family_code: str
    source_artifact_sha256: str
    display_title: str
    morphology_ast: CompiledFamilyMorphologyAst
    discriminator: CoPrintedFamilyDiscriminator | None = None
    graphic_chute_bbox_bps: NormalizedBBoxBps | None = None
    m7_tabular_matrix: TabularMatrixSelectorAst | None = None


@dataclass(frozen=True, slots=True)
class CoprintAndGraphicChuteGateG2Receipt:
    """Immutable `Gate G2` verification receipt for co-printed & graphic-chute AST proposals (`NS-1a`)."""

    passed: bool
    coprint_distinctness_passed: bool
    bijective_proofs: tuple[GateG2BijectiveProofReport, ...]
    m7_matrix_audits: tuple[M7MatrixGateG2AuditReport, ...]
    violation_codes: tuple[str, ...]


def verify_coprinted_and_graphic_chute_proposals_gate_g2(
    candidates: Sequence[CoPrintedGraphicSiblingCandidate],
    *,
    sample_target: int = 20,
) -> CoprintAndGraphicChuteGateG2Receipt:
    """Verifies `[bbox]` co-printed table discriminators & `SoM` graphic ordering-chute ASTs via `Gate G2` (`NS-1a`)."""
    if not candidates:
        return CoprintAndGraphicChuteGateG2Receipt(
            passed=False,
            coprint_distinctness_passed=False,
            bijective_proofs=(),
            m7_matrix_audits=(),
            violation_codes=("EMPTY_CANDIDATE_COHORT",),
        )

    violations: list[str] = []
    projections: list[CoPrintSiblingProjection] = []
    bijective_reports: list[GateG2BijectiveProofReport] = []
    m7_reports: list[M7MatrixGateG2AuditReport] = []

    for cand in candidates:
        ast_obj = cand.morphology_ast
        if ast_obj.use_common_host_slots or ast_obj.fallback_text_synth_enabled:
            raise MorphologyAntiCheatViolationError(
                f"ANTI_CHEAT_VIOLATION:{cand.family_code}:use_common_host_slots and fallback_text_synth_enabled are forbidden."
            )
        if cand.graphic_chute_bbox_bps is not None:
            box = cand.graphic_chute_bbox_bps
            if not (0 <= box.x0_bps < box.x1_bps <= 10_000 and 0 <= box.y0_bps < box.y1_bps <= 10_000):
                violations.append(f"INVALID_GRAPHIC_CHUTE_BBOX:{cand.family_code}")

        opt_fp = _compute_ast_option_fingerprint(ast_obj)
        projections.append(
            CoPrintSiblingProjection(
                family_code=cand.family_code,
                source_artifact_sha256=cand.source_artifact_sha256,
                display_title=cand.display_title,
                option_fingerprint_sha256=opt_fp,
                discriminator=cand.discriminator,
            )
        )

        g2_rep = prove_morphology_bijection_gate_g2(ast_obj, sample_target=sample_target)
        bijective_reports.append(g2_rep)
        if not g2_rep.passed:
            violations.append(
                f"GATE_G2_BIJECTION_FAILED:{cand.family_code}:{g2_rep.passed_samples}/{g2_rep.total_samples}"
            )

        if (
            ast_obj.morphology_archetype is CorpusMorphologyArchetype.M7_TABULAR_MATRIX_SELECTOR
            and cand.m7_tabular_matrix is not None
        ):
            m7_rep = verify_m7_matrix_gate_g2(cand.m7_tabular_matrix, sample_target=sample_target)
            m7_reports.append(m7_rep)
            if not m7_rep.passed:
                violations.extend(f"M7_GATE_G2:{cand.family_code}:{code}" for code in m7_rep.failure_codes)

    coprint_ok, coprint_errs = verify_coprint_sibling_distinctness(tuple(projections))
    if not coprint_ok:
        violations.extend(coprint_errs)

    return CoprintAndGraphicChuteGateG2Receipt(
        passed=(len(violations) == 0),
        coprint_distinctness_passed=coprint_ok,
        bijective_proofs=tuple(bijective_reports),
        m7_matrix_audits=tuple(m7_reports),
        violation_codes=tuple(violations),
    )


@dataclass(frozen=True, slots=True)
class SymbolicSlotRuleConstraint:
    """Declarative slot/envelope rule over an `M1..M7` family product space (`NS-1b`)."""

    rule_id: str
    family_code: str
    guard_condition_key: str
    guard_condition_value: str
    target_slot_id: str
    allowed_option_tokens: frozenset[str] = frozenset()
    forbidden_option_tokens: frozenset[str] = frozenset()
    min_pressure_bar_g: Decimal | None = None
    max_pressure_bar_g: Decimal | None = None
    min_temp_c: Decimal | None = None
    max_temp_c: Decimal | None = None

    def __post_init__(self) -> None:
        if self.min_pressure_bar_g is not None:
            _require_exact_decimal(self.min_pressure_bar_g, label="min_pressure_bar_g")
        if self.max_pressure_bar_g is not None:
            _require_exact_decimal(self.max_pressure_bar_g, label="max_pressure_bar_g")
        if self.min_temp_c is not None:
            _require_exact_decimal(self.min_temp_c, label="min_temp_c")
        if self.max_temp_c is not None:
            _require_exact_decimal(self.max_temp_c, label="max_temp_c")


@dataclass(frozen=True, slots=True)
class PairwiseRuleContradictionWitness:
    """Counterexample witness proving two simultaneously active rules collapse a slot or P-T interval to empty (`NS-1b`)."""

    family_code: str
    left_rule_id: str
    right_rule_id: str
    target_slot_id: str
    contradiction_kind: str
    witness_detail: str


@dataclass(frozen=True, slots=True)
class ProductDutyGridCell:
    """Exact-`Decimal` `(Pressure, Temperature, Fluid)` operating cell probed across the candidate catalog (`NS-1b`)."""

    pressure_bar_g: Decimal
    temperature_c: Decimal
    species_id: str
    concentration_pct: Decimal = Decimal("100")

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "pressure_bar_g",
            _require_exact_decimal(self.pressure_bar_g, label="pressure_bar_g"),
        )
        object.__setattr__(
            self,
            "temperature_c",
            _require_exact_decimal(self.temperature_c, label="temperature_c"),
        )
        object.__setattr__(
            self,
            "concentration_pct",
            _require_exact_decimal(self.concentration_pct, label="concentration_pct"),
        )


@dataclass(frozen=True, slots=True)
class FamilyProductSpaceEnvelopeInput:
    """Candidate `M1..M7` family AST + lowered P-T and corrosion ASTs for pure-CPU product-space coverage analysis."""

    family_code: str
    morphology_ast: CompiledFamilyMorphologyAst
    pt_envelope_ast: CompiledFamilyPTEnvelopeAST | None = None
    corrosion_matrix_ast: CompiledCorrosionMatrixAST | None = None
    slot_rules: tuple[SymbolicSlotRuleConstraint, ...] = ()


@dataclass(frozen=True, slots=True)
class UncoveredDutyCellWitness:
    """Pure-CPU witness of an uncovered `(P, T, Fluid)` cell across all candidate families prior to epoch seal (`NS-1b`)."""

    cell: ProductDutyGridCell
    uncovered_reason_code: str
    blocking_family_reasons: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class ProductSpaceCoverageProofReport:
    """Complete `₹0` pure-CPU `M1..M7` contradiction and `(P, T, Fluid)` coverage report (`NS-1b`)."""

    evaluated_family_count: int
    evaluated_cell_count: int
    covered_cell_count: int
    contradiction_witnesses: tuple[PairwiseRuleContradictionWitness, ...]
    uncovered_cell_witnesses: tuple[UncoveredDutyCellWitness, ...]
    zero_contradictions: bool
    full_grid_covered: bool


def _collect_slot_universe_tokens(ast_obj: CompiledFamilyMorphologyAst) -> Mapping[str, frozenset[str]]:
    universe: dict[str, set[str]] = {}
    for slot in ast_obj.slots:
        universe.setdefault(slot.slot_id, set()).update(o.code_token for o in slot.options)
        if slot.is_branch_discriminator:
            for tail_slots in slot.branch_tail_slots.values():
                for tslot in tail_slots:
                    universe.setdefault(tslot.slot_id, set()).update(o.code_token for o in tslot.options)
    for pslot in ast_obj.peer_slots:
        universe.setdefault(pslot.slot_id, set()).update(o.code_token for o in pslot.options)
    if ast_obj.discrete_skus:
        universe.setdefault("discrete_sku", set()).update(s.sku_code for s in ast_obj.discrete_skus)
    for efield in ast_obj.eto_fields:
        universe.setdefault(efield.field_id, set()).update(efield.allowed_values)
    return {k: frozenset(v) for k, v in universe.items()}


def _detect_pairwise_rule_contradictions(
    fam_input: FamilyProductSpaceEnvelopeInput,
) -> tuple[PairwiseRuleContradictionWitness, ...]:
    slot_universe = _collect_slot_universe_tokens(fam_input.morphology_ast)
    rules = fam_input.slot_rules
    contradictions: list[PairwiseRuleContradictionWitness] = []

    for i in range(len(rules)):
        r_a = rules[i]
        for j in range(i + 1, len(rules)):
            r_b = rules[j]
            # Rules with mutually-exclusive guards on the same guard key cannot fire simultaneously.
            if (
                r_a.guard_condition_key == r_b.guard_condition_key
                and r_a.guard_condition_value != r_b.guard_condition_value
                and r_a.guard_condition_value != "*"
                and r_b.guard_condition_value != "*"
            ):
                continue

            if r_a.target_slot_id == r_b.target_slot_id:
                base_tokens = slot_universe.get(r_a.target_slot_id, frozenset())
                eff_a = (base_tokens & r_a.allowed_option_tokens) if r_a.allowed_option_tokens else set(base_tokens)
                if not base_tokens and r_a.allowed_option_tokens:
                    eff_a = set(r_a.allowed_option_tokens)
                eff_a = set(eff_a) - set(r_a.forbidden_option_tokens)

                eff_b = (base_tokens & r_b.allowed_option_tokens) if r_b.allowed_option_tokens else set(base_tokens)
                if not base_tokens and r_b.allowed_option_tokens:
                    eff_b = set(r_b.allowed_option_tokens)
                eff_b = set(eff_b) - set(r_b.forbidden_option_tokens)

                joint_tokens = eff_a & eff_b
                has_token_constraints = bool(
                    r_a.allowed_option_tokens
                    or r_a.forbidden_option_tokens
                    or r_b.allowed_option_tokens
                    or r_b.forbidden_option_tokens
                    or base_tokens
                )
                if has_token_constraints and not joint_tokens:
                    contradictions.append(
                        PairwiseRuleContradictionWitness(
                            family_code=fam_input.family_code,
                            left_rule_id=r_a.rule_id,
                            right_rule_id=r_b.rule_id,
                            target_slot_id=r_a.target_slot_id,
                            contradiction_kind="EMPTY_SLOT_TOKEN_INTERSECTION",
                            witness_detail=(
                                f"Joint activation of '{r_a.rule_id}' and '{r_b.rule_id}' leaves 0 admissible "
                                f"option tokens on slot '{r_a.target_slot_id}'."
                            ),
                        )
                    )

            low_p_candidates = [x for x in (r_a.min_pressure_bar_g, r_b.min_pressure_bar_g) if x is not None]
            high_p_candidates = [x for x in (r_a.max_pressure_bar_g, r_b.max_pressure_bar_g) if x is not None]
            if low_p_candidates and high_p_candidates and max(low_p_candidates) > min(high_p_candidates):
                contradictions.append(
                    PairwiseRuleContradictionWitness(
                        family_code=fam_input.family_code,
                        left_rule_id=r_a.rule_id,
                        right_rule_id=r_b.rule_id,
                        target_slot_id=r_a.target_slot_id,
                        contradiction_kind="EMPTY_PRESSURE_INTERVAL",
                        witness_detail=(
                            f"Joint pressure lower bound {max(low_p_candidates)} bar exceeds "
                            f"upper bound {min(high_p_candidates)} bar."
                        ),
                    )
                )

            low_t_candidates = [x for x in (r_a.min_temp_c, r_b.min_temp_c) if x is not None]
            high_t_candidates = [x for x in (r_a.max_temp_c, r_b.max_temp_c) if x is not None]
            if low_t_candidates and high_t_candidates and max(low_t_candidates) > min(high_t_candidates):
                contradictions.append(
                    PairwiseRuleContradictionWitness(
                        family_code=fam_input.family_code,
                        left_rule_id=r_a.rule_id,
                        right_rule_id=r_b.rule_id,
                        target_slot_id=r_a.target_slot_id,
                        contradiction_kind="EMPTY_TEMPERATURE_INTERVAL",
                        witness_detail=(
                            f"Joint temperature lower bound {max(low_t_candidates)} C exceeds "
                            f"upper bound {min(high_t_candidates)} C."
                        ),
                    )
                )

    return tuple(contradictions)


def _family_covers_duty_cell(
    fam_input: FamilyProductSpaceEnvelopeInput,
    cell: ProductDutyGridCell,
) -> tuple[bool, str]:
    if fam_input.pt_envelope_ast is not None:
        pt_verdict = evaluate_pt_envelope_admissibility(
            fam_input.pt_envelope_ast,
            ProcessDutyEnvelopeDemand(
                scope_tuple_key="*",
                service_regime="*",
                operating_pressure_bar_g=cell.pressure_bar_g,
                operating_temp_c=cell.temperature_c,
            ),
        )
        if pt_verdict.status in (
            EnvelopeVerdictStatus.VETO_OUTSIDE_ENVELOPE,
            EnvelopeVerdictStatus.ABSTAIN_MISSING_DUTY_OR_UNPINNED_HYDROTEST,
        ):
            return (False, f"{fam_input.family_code}:PT_{pt_verdict.status.value}")

    if fam_input.corrosion_matrix_ast is not None:
        corr_verdict = evaluate_wetted_vector_corrosion(
            fam_input.corrosion_matrix_ast,
            FluidOperatingDemand(
                species_id=cell.species_id,
                concentration_pct=cell.concentration_pct,
                operating_temp_c=cell.temperature_c,
            ),
        )
        if corr_verdict.overall_verdict is CorrosionVerdictState.INCOMPATIBLE_VETO:
            return (False, f"{fam_input.family_code}:CORROSION_INCOMPATIBLE_VETO")
        if corr_verdict.overall_verdict is CorrosionVerdictState.UNLISTED_ABSTAIN:
            return (False, f"{fam_input.family_code}:CORROSION_UNLISTED_ABSTAIN")

    return (True, f"{fam_input.family_code}:COVERED")


def prove_product_space_coverage_and_contradictions(
    families: Sequence[FamilyProductSpaceEnvelopeInput],
    duty_grid: Sequence[ProductDutyGridCell],
) -> ProductSpaceCoverageProofReport:
    """Runs `₹0` pure-CPU pairwise contradiction & `(P, T, Fluid)` product-space coverage verification (`NS-1b`)."""
    all_contradictions: list[PairwiseRuleContradictionWitness] = []
    for fam in families:
        all_contradictions.extend(_detect_pairwise_rule_contradictions(fam))

    uncovered: list[UncoveredDutyCellWitness] = []
    covered_cnt = 0
    for cell in duty_grid:
        if not families:
            uncovered.append(
                UncoveredDutyCellWitness(
                    cell=cell,
                    uncovered_reason_code="ZERO_CANDIDATE_FAMILIES",
                    blocking_family_reasons=(),
                )
            )
            continue

        cell_covered = False
        reasons: list[str] = []
        for fam in families:
            ok, reason = _family_covers_duty_cell(fam, cell)
            if ok:
                cell_covered = True
                break
            reasons.append(reason)

        if cell_covered:
            covered_cnt += 1
        else:
            uncovered.append(
                UncoveredDutyCellWitness(
                    cell=cell,
                    uncovered_reason_code="UNCOVERED_PT_OR_FLUID_CELL",
                    blocking_family_reasons=tuple(reasons),
                )
            )

    return ProductSpaceCoverageProofReport(
        evaluated_family_count=len(families),
        evaluated_cell_count=len(duty_grid),
        covered_cell_count=covered_cnt,
        contradiction_witnesses=tuple(all_contradictions),
        uncovered_cell_witnesses=tuple(uncovered),
        zero_contradictions=(len(all_contradictions) == 0),
        full_grid_covered=(len(uncovered) == 0),
    )


__all__: tuple[str, ...] = (
    "CoPrintedGraphicSiblingCandidate",
    "CoprintAndGraphicChuteGateG2Receipt",
    "FamilyProductSpaceEnvelopeInput",
    "PairwiseRuleContradictionWitness",
    "ProductDutyGridCell",
    "ProductSpaceCoverageProofReport",
    "SymbolicSlotRuleConstraint",
    "UncoveredDutyCellWitness",
    "prove_product_space_coverage_and_contradictions",
    "verify_coprinted_and_graphic_chute_proposals_gate_g2",
)

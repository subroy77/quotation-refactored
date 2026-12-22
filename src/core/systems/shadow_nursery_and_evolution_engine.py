"""Station 6 & Station 7 (Phase 7A): Day-0 Shadow Nursery Graduation & Canary Cartridge Evolution Engine.

Implements:
1. `AutonomyGraduationTier` (`T0_SHADOW_NURSERY`, `T1_ASSISTED_COPILOT`, `T2_GOVERNED_AUTONOMOUS`)
2. `ShadowNurseryGraduationEvaluator` (evaluates shadow-twin concordance across DEV_55 & BLIND_HOLDOUT_30
   warrants + O(1) instant downgrade kill-switch per PRIN-5.3 / uDoc-08)
3. `CanaryCartridgePromotionGate` (filters staged `HumanCorrectionEvent` records for
   `PLANT_OR_ACCOUNT_INVARIANT` scope, verifies C1..C5 static linker integrity and zero regression
   on `BLIND_HOLDOUT_30` before atomic Merkle epoch promotion)

Clean-Room Ring 1 module: zero external SDK imports, zero float literals, zero tenant strings (FG-01 / FG-09).
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
import hashlib

from src.core.shared_kernel.primitives import HumanCorrectionEvent, HumanCorrectionScope
from src.core.systems.catalog_ontology_engine import LinkerVerificationReport


class AutonomyGraduationTier(StrEnum):
    """Progressive autonomy residency tiers (Station 6 / Phase 7A)."""

    T0_SHADOW_NURSERY = "T0_SHADOW_NURSERY"
    T1_ASSISTED_COPILOT = "T1_ASSISTED_COPILOT"
    T2_GOVERNED_AUTONOMOUS = "T2_GOVERNED_AUTONOMOUS"


class CanaryPromotionDisposition(StrEnum):
    """Verdict of the BC-7 / CAP-00 Canary Cartridge Promotion Gate."""

    PROMOTED_TO_ACTIVE_EPOCH = "PROMOTED_TO_ACTIVE_EPOCH"
    REJECTED_NO_INVARIANT_OVERRIDES = "REJECTED_NO_INVARIANT_OVERRIDES"
    REJECTED_LINKER_VIOLATION = "REJECTED_LINKER_VIOLATION"
    REJECTED_HOLDOUT_REGRESSION = "REJECTED_HOLDOUT_REGRESSION"
    REJECTED_SAFETY_VETO = "REJECTED_SAFETY_VETO"
    REJECTED_MULTIPLICATIVE_UAT_GATE = "REJECTED_MULTIPLICATIVE_UAT_GATE"


@dataclass(frozen=True, slots=True)
class ShadowGraduationPolicySpec:
    """Declarative graduation thresholds injected from Cartridge policy manifest (zero magic floats)."""

    min_dev_macro_pct: Decimal = Decimal("80.00")
    min_holdout_macro_pct: Decimal = Decimal("80.00")
    min_cone_warrant_pct: Decimal = Decimal("98.00")
    min_t2_holdout_macro_pct: Decimal = Decimal("85.00")
    max_ece_calibrated: Decimal = Decimal("0.0200")
    min_shadow_cases_evaluated: int = 85


@dataclass(frozen=True, slots=True)
class ShadowTwinDivergenceReport:
    """Immutable evaluation of Shadow-Twin residency vs. human reference offers."""

    current_tier: AutonomyGraduationTier
    recommended_tier: AutonomyGraduationTier
    dev_macro_score_pct: Decimal
    blind_holdout_macro_score_pct: Decimal
    cone_warrant_score_pct: Decimal
    unflagged_safety_violations: int
    calibrated_ece: Decimal
    evaluated_cases_count: int
    kill_switch_engaged: bool
    graduation_eligible: bool
    governance_rationale: str


class ShadowNurseryGraduationEvaluator:
    """Evaluates T0 -> T1 -> T2 graduation eligibility and enforces O(1) instant downgrade."""

    @staticmethod
    def evaluate_residency(
        current_tier: AutonomyGraduationTier,
        dev_macro_score_pct: Decimal,
        blind_holdout_macro_score_pct: Decimal,
        cone_warrant_score_pct: Decimal,
        unflagged_safety_violations: int,
        calibrated_ece: Decimal,
        evaluated_cases_count: int,
        kill_switch_engaged: bool = False,
        policy: ShadowGraduationPolicySpec | None = None,
    ) -> ShadowTwinDivergenceReport:
        spec = policy or ShadowGraduationPolicySpec()

        if kill_switch_engaged:
            return ShadowTwinDivergenceReport(
                current_tier=current_tier,
                recommended_tier=AutonomyGraduationTier.T0_SHADOW_NURSERY,
                dev_macro_score_pct=dev_macro_score_pct,
                blind_holdout_macro_score_pct=blind_holdout_macro_score_pct,
                cone_warrant_score_pct=cone_warrant_score_pct,
                unflagged_safety_violations=unflagged_safety_violations,
                calibrated_ece=calibrated_ece,
                evaluated_cases_count=evaluated_cases_count,
                kill_switch_engaged=True,
                graduation_eligible=False,
                governance_rationale="O(1) Emergency Kill-Switch engaged: reverted immediately to T0_SHADOW_NURSERY.",
            )

        if unflagged_safety_violations > 0:
            return ShadowTwinDivergenceReport(
                current_tier=current_tier,
                recommended_tier=AutonomyGraduationTier.T0_SHADOW_NURSERY,
                dev_macro_score_pct=dev_macro_score_pct,
                blind_holdout_macro_score_pct=blind_holdout_macro_score_pct,
                cone_warrant_score_pct=cone_warrant_score_pct,
                unflagged_safety_violations=unflagged_safety_violations,
                calibrated_ece=calibrated_ece,
                evaluated_cases_count=evaluated_cases_count,
                kill_switch_engaged=False,
                graduation_eligible=False,
                governance_rationale=(
                    f"Safety veto triggered ({unflagged_safety_violations} unflagged violations): "
                    "clamped to T0_SHADOW_NURSERY."
                ),
            )

        meets_t1 = (
            evaluated_cases_count >= spec.min_shadow_cases_evaluated
            and dev_macro_score_pct >= spec.min_dev_macro_pct
            and blind_holdout_macro_score_pct >= spec.min_holdout_macro_pct
            and cone_warrant_score_pct >= spec.min_cone_warrant_pct
            and calibrated_ece <= spec.max_ece_calibrated
        )
        if not meets_t1:
            return ShadowTwinDivergenceReport(
                current_tier=current_tier,
                recommended_tier=AutonomyGraduationTier.T0_SHADOW_NURSERY,
                dev_macro_score_pct=dev_macro_score_pct,
                blind_holdout_macro_score_pct=blind_holdout_macro_score_pct,
                cone_warrant_score_pct=cone_warrant_score_pct,
                unflagged_safety_violations=0,
                calibrated_ece=calibrated_ece,
                evaluated_cases_count=evaluated_cases_count,
                kill_switch_engaged=False,
                graduation_eligible=False,
                governance_rationale=(
                    "Remains in T0_SHADOW_NURSERY until Dev/Holdout/Cone/ECE gates are jointly satisfied."
                ),
            )

        if blind_holdout_macro_score_pct >= spec.min_t2_holdout_macro_pct:
            recommended = AutonomyGraduationTier.T2_GOVERNED_AUTONOMOUS
            rationale = (
                f"Graduated to T2_GOVERNED_AUTONOMOUS (Holdout {blind_holdout_macro_score_pct}% >= "
                f"{spec.min_t2_holdout_macro_pct}%, Cone {cone_warrant_score_pct}%, 0 safety violations)."
            )
        else:
            recommended = AutonomyGraduationTier.T1_ASSISTED_COPILOT
            rationale = (
                f"Graduated from T0_SHADOW_NURSERY to T1_ASSISTED_COPILOT (Dev {dev_macro_score_pct}% >= "
                f"{spec.min_dev_macro_pct}%, Holdout {blind_holdout_macro_score_pct}% >= "
                f"{spec.min_holdout_macro_pct}%, Cone {cone_warrant_score_pct}%, 0 safety violations)."
            )

        return ShadowTwinDivergenceReport(
            current_tier=current_tier,
            recommended_tier=recommended,
            dev_macro_score_pct=dev_macro_score_pct,
            blind_holdout_macro_score_pct=blind_holdout_macro_score_pct,
            cone_warrant_score_pct=cone_warrant_score_pct,
            unflagged_safety_violations=0,
            calibrated_ece=calibrated_ece,
            evaluated_cases_count=evaluated_cases_count,
            kill_switch_engaged=False,
            graduation_eligible=True,
            governance_rationale=rationale,
        )

    @staticmethod
    def trigger_emergency_autonomy_downgrade(
        current_report: ShadowTwinDivergenceReport,
        operator_id: str,
        reason: str,
    ) -> ShadowTwinDivergenceReport:
        """O(1) instant downgrade to T0_SHADOW_NURSERY without restarting workers."""
        return ShadowTwinDivergenceReport(
            current_tier=current_report.recommended_tier,
            recommended_tier=AutonomyGraduationTier.T0_SHADOW_NURSERY,
            dev_macro_score_pct=current_report.dev_macro_score_pct,
            blind_holdout_macro_score_pct=current_report.blind_holdout_macro_score_pct,
            cone_warrant_score_pct=current_report.cone_warrant_score_pct,
            unflagged_safety_violations=current_report.unflagged_safety_violations,
            calibrated_ece=current_report.calibrated_ece,
            evaluated_cases_count=current_report.evaluated_cases_count,
            kill_switch_engaged=True,
            graduation_eligible=False,
            governance_rationale=f"O(1) Kill-Switch by {operator_id}: {reason}",
        )


@dataclass(frozen=True, slots=True)
class CandidateOverridePromotionSpec:
    """Distilled plant/account-invariant override candidate for Cartridge Epoch N+1."""

    slot_id: str
    from_token: str | None
    promoted_token: str
    supporting_case_ids: tuple[str, ...]
    rationale_summary: str


@dataclass(frozen=True, slots=True)
class CanaryCartridgePromotionDecision:
    """Result of evaluating a candidate Cartridge Epoch N+1 via CanaryCartridgePromotionGate."""

    parent_epoch_id: str
    candidate_epoch_id: str
    candidate_merkle_root_sha256: str
    disposition: CanaryPromotionDisposition
    promoted_overrides: tuple[CandidateOverridePromotionSpec, ...]
    quarantined_single_quote_overrides_count: int
    linker_passed: bool
    baseline_holdout_score_pct: Decimal
    candidate_holdout_score_pct: Decimal
    holdout_delta_pct: Decimal
    candidate_safety_violations: int
    audit_note: str

    @property
    def Quarantined_single_quote_overrides_count(self) -> int:
        """Compatibility alias tracked under LEASE-QDS29-ORACLE-IMMUTABILITY-AND-CANARY-FIELD."""
        return self.quarantined_single_quote_overrides_count


def _require_strict_int_range(label: str, value: int, lo: int, hi: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not (lo <= value <= hi):
        raise ValueError(f"CANARY_GATE_INVALID_INT_RANGE:{label}={value!r}")
    return value


class CanaryCartridgePromotionGate:
    """Canary Promotion Flywheel enforcing anti-autophagy, 5-conjunct UAT gate & holdout non-regression."""

    @staticmethod
    def evaluate_promotion(
        parent_epoch_id: str,
        parent_merkle_root_sha256: str,
        staged_events: tuple[HumanCorrectionEvent, ...],
        linker_report: LinkerVerificationReport,
        baseline_holdout_score_pct: Decimal,
        candidate_holdout_score_pct: Decimal,
        candidate_safety_violations: int,
        *,
        dev55_weighted_bps: int | None = None,
        holdout_weighted_bps: int | None = None,
        ppi_prose_passed: bool | None = None,
        ece_post_bps: int | None = None,
        max_delta_gen_bps: int = 200,
        min_weighted_bps: int = 8000,
        max_ece_bps: int = 200,
    ) -> CanaryCartridgePromotionDecision:
        _require_strict_int_range("max_delta_gen_bps", max_delta_gen_bps, 0, 200)
        _require_strict_int_range("min_weighted_bps", min_weighted_bps, 8000, 10_000)
        _require_strict_int_range("max_ece_bps", max_ece_bps, 0, 200)
        if dev55_weighted_bps is not None:
            _require_strict_int_range("dev55_weighted_bps", dev55_weighted_bps, 0, 10_000)
        if holdout_weighted_bps is not None:
            _require_strict_int_range("holdout_weighted_bps", holdout_weighted_bps, 0, 10_000)
        if ece_post_bps is not None:
            _require_strict_int_range("ece_post_bps", ece_post_bps, 0, 10_000)
        if ppi_prose_passed is not None and not isinstance(ppi_prose_passed, bool):
            raise ValueError("CANARY_GATE_PPI_PROSE_PASSED_MUST_BE_BOOL")

        invariant_events = tuple(
            ev
            for ev in staged_events
            if ev.correction_scope == HumanCorrectionScope.PLANT_OR_ACCOUNT_INVARIANT
        )
        single_quote_count = sum(
            1
            for ev in staged_events
            if ev.correction_scope == HumanCorrectionScope.SINGLE_QUOTE_OVERRIDE
        )

        grouped: dict[tuple[str, str | None, str], list[HumanCorrectionEvent]] = {}
        for ev in invariant_events:
            key = (ev.slot_id, ev.agent_proposed_token, ev.engineer_selected_token)
            grouped.setdefault(key, []).append(ev)

        promoted_specs: list[CandidateOverridePromotionSpec] = []
        for (slot_id, from_tok, to_tok), ev_list in sorted(grouped.items()):
            case_ids = tuple(sorted({e.canonical_case_id for e in ev_list}))
            promoted_specs.append(
                CandidateOverridePromotionSpec(
                    slot_id=slot_id,
                    from_token=from_tok,
                    promoted_token=to_tok,
                    supporting_case_ids=case_ids,
                    rationale_summary=ev_list[0].rationale_note,
                )
            )

        delta_pct = candidate_holdout_score_pct - baseline_holdout_score_pct
        hasher = hashlib.sha256()
        hasher.update(parent_merkle_root_sha256.encode("utf-8"))
        for spec in promoted_specs:
            hasher.update(f"|{spec.slot_id}:{spec.from_token}->{spec.promoted_token}".encode("utf-8"))
        candidate_merkle = hasher.hexdigest()
        candidate_epoch_id = f"{parent_epoch_id}-CANARY-{candidate_merkle[:8].upper()}"

        if not promoted_specs:
            return CanaryCartridgePromotionDecision(
                parent_epoch_id=parent_epoch_id,
                candidate_epoch_id=candidate_epoch_id,
                candidate_merkle_root_sha256=parent_merkle_root_sha256,
                disposition=CanaryPromotionDisposition.REJECTED_NO_INVARIANT_OVERRIDES,
                promoted_overrides=(),
                quarantined_single_quote_overrides_count=single_quote_count,
                linker_passed=linker_report.all_passed,
                baseline_holdout_score_pct=baseline_holdout_score_pct,
                candidate_holdout_score_pct=candidate_holdout_score_pct,
                holdout_delta_pct=delta_pct,
                candidate_safety_violations=candidate_safety_violations,
                audit_note=(
                    f"Quarantined {single_quote_count} SINGLE_QUOTE_OVERRIDE exception(s); "
                    "0 PLANT_OR_ACCOUNT_INVARIANT rules staged for promotion."
                ),
            )

        if not linker_report.all_passed:
            return CanaryCartridgePromotionDecision(
                parent_epoch_id=parent_epoch_id,
                candidate_epoch_id=candidate_epoch_id,
                candidate_merkle_root_sha256=candidate_merkle,
                disposition=CanaryPromotionDisposition.REJECTED_LINKER_VIOLATION,
                promoted_overrides=tuple(promoted_specs),
                quarantined_single_quote_overrides_count=single_quote_count,
                linker_passed=False,
                baseline_holdout_score_pct=baseline_holdout_score_pct,
                candidate_holdout_score_pct=candidate_holdout_score_pct,
                holdout_delta_pct=delta_pct,
                candidate_safety_violations=candidate_safety_violations,
                audit_note=f"Blocked by StaticCartridgeLinker C1..C5 failure: {linker_report.diagnostics}",
            )

        if candidate_safety_violations > 0:
            return CanaryCartridgePromotionDecision(
                parent_epoch_id=parent_epoch_id,
                candidate_epoch_id=candidate_epoch_id,
                candidate_merkle_root_sha256=candidate_merkle,
                disposition=CanaryPromotionDisposition.REJECTED_SAFETY_VETO,
                promoted_overrides=tuple(promoted_specs),
                quarantined_single_quote_overrides_count=single_quote_count,
                linker_passed=True,
                baseline_holdout_score_pct=baseline_holdout_score_pct,
                candidate_holdout_score_pct=candidate_holdout_score_pct,
                holdout_delta_pct=delta_pct,
                candidate_safety_violations=candidate_safety_violations,
                audit_note=(
                    f"Blocked by safety veto: candidate epoch introduced {candidate_safety_violations} "
                    "safety violation(s) on BLIND_HOLDOUT_30."
                ),
            )

        if delta_pct < Decimal("0.00"):
            return CanaryCartridgePromotionDecision(
                parent_epoch_id=parent_epoch_id,
                candidate_epoch_id=candidate_epoch_id,
                candidate_merkle_root_sha256=candidate_merkle,
                disposition=CanaryPromotionDisposition.REJECTED_HOLDOUT_REGRESSION,
                promoted_overrides=tuple(promoted_specs),
                quarantined_single_quote_overrides_count=single_quote_count,
                linker_passed=True,
                baseline_holdout_score_pct=baseline_holdout_score_pct,
                candidate_holdout_score_pct=candidate_holdout_score_pct,
                holdout_delta_pct=delta_pct,
                candidate_safety_violations=0,
                audit_note=(
                    f"Blocked by BLIND_HOLDOUT_30 regression (delta {delta_pct}% < 0.00%)."
                ),
            )

        # Enforce 5-conjunct multiplicative UAT release gate whenever supplied (Q-DS-29 / Q-DS-30 / D-07 § 6.2).
        multiplicative_blocks: list[str] = []
        if ppi_prose_passed is False:
            multiplicative_blocks.append("PPI_PROSE_GATE_FAILED")
        if dev55_weighted_bps is not None and dev55_weighted_bps < min_weighted_bps:
            multiplicative_blocks.append(f"DEV55_WEIGHTED_BELOW_FLOOR:{dev55_weighted_bps}<{min_weighted_bps}")
        if holdout_weighted_bps is not None and holdout_weighted_bps < min_weighted_bps:
            multiplicative_blocks.append(
                f"HOLDOUT_WEIGHTED_BELOW_FLOOR:{holdout_weighted_bps}<{min_weighted_bps}"
            )
        if dev55_weighted_bps is not None and holdout_weighted_bps is not None:
            delta_gen_bps = max(0, dev55_weighted_bps - holdout_weighted_bps)
            if delta_gen_bps > max_delta_gen_bps:
                multiplicative_blocks.append(
                    f"DELTA_GEN_EXCEEDS_CEILING:{delta_gen_bps}>{max_delta_gen_bps}"
                )
        if ece_post_bps is not None and ece_post_bps > max_ece_bps:
            multiplicative_blocks.append(
                f"CALIBRATION_ECE_EXCEEDS_CEILING:{ece_post_bps}>{max_ece_bps}"
            )

        if multiplicative_blocks:
            return CanaryCartridgePromotionDecision(
                parent_epoch_id=parent_epoch_id,
                candidate_epoch_id=candidate_epoch_id,
                candidate_merkle_root_sha256=candidate_merkle,
                disposition=CanaryPromotionDisposition.REJECTED_MULTIPLICATIVE_UAT_GATE,
                promoted_overrides=tuple(promoted_specs),
                quarantined_single_quote_overrides_count=single_quote_count,
                linker_passed=True,
                baseline_holdout_score_pct=baseline_holdout_score_pct,
                candidate_holdout_score_pct=candidate_holdout_score_pct,
                holdout_delta_pct=delta_pct,
                candidate_safety_violations=0,
                audit_note=(
                    "Blocked by 5-conjunct multiplicative UAT gate: "
                    + ", ".join(multiplicative_blocks)
                    + "."
                ),
            )

        return CanaryCartridgePromotionDecision(
            parent_epoch_id=parent_epoch_id,
            candidate_epoch_id=candidate_epoch_id,
            candidate_merkle_root_sha256=candidate_merkle,
            disposition=CanaryPromotionDisposition.PROMOTED_TO_ACTIVE_EPOCH,
            promoted_overrides=tuple(promoted_specs),
            quarantined_single_quote_overrides_count=single_quote_count,
            linker_passed=True,
            baseline_holdout_score_pct=baseline_holdout_score_pct,
            candidate_holdout_score_pct=candidate_holdout_score_pct,
            holdout_delta_pct=delta_pct,
            candidate_safety_violations=0,
            audit_note=(
                f"Promoted {len(promoted_specs)} PLANT_OR_ACCOUNT_INVARIANT rule(s) into {candidate_epoch_id} "
                f"(C1..C5 PASS, Holdout delta +{delta_pct}%, {single_quote_count} one-off override(s) isolated)."
            ),
        )


__all__: tuple[str, ...] = (
    "AutonomyGraduationTier",
    "CanaryCartridgePromotionDecision",
    "CanaryCartridgePromotionGate",
    "CanaryPromotionDisposition",
    "CandidateOverridePromotionSpec",
    "ShadowGraduationPolicySpec",
    "ShadowNurseryGraduationEvaluator",
    "ShadowTwinDivergenceReport",
)

"""Ring 1 Non-Compensatory Multiplicative UAT Gate, Cross-Family PPI Rectifier & Wald SPRT Engine (`Q-DS-29`).

Pure Python stdlib + `shared_kernel` exact arithmetic engine (`0` floats, `0` `math`, `0` `Any`,
`0` upward imports into `contexts` or `ports`). Uses native `Decimal.sqrt()` and `Decimal.ln()`
with integer basis-point outputs (`0..10000`, `ROUND_HALF_UP`) in strict `1:1` parity with the
non-compensatory 5-conjunct binary multiplicative UAT gate.
"""

from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
import hashlib
import re
from uuid import UUID

from src.core.shared_kernel.demand.demand_uat_gate_contracts import (
    Dev55SafetyExceptionOverlayRecord,
    MultiplicativeUatGateVerdict,
    PassKReliabilitySummary,
    PpiProseRectificationInput,
    PpiProseRectificationVerdict,
    SafetyExceptionAdjudicationStatus,
)
from src.core.shared_kernel.worm_ledger import canonicalize_jcs_bytes

_SHA256_LOWER_RE = re.compile(r"\A[0-9a-f]{64}\Z", re.ASCII)


def _require_non_bool_int_range(label: str, val: int, lo: int, hi: int) -> int:
    if isinstance(val, bool) or not isinstance(val, int) or not (lo <= val <= hi):
        raise ValueError(f"INVALID_GATE_INT_RANGE:{label}={val!r}")
    return val


def compute_dev55_overlay_bundle_sha256(
    overlays: tuple[Dev55SafetyExceptionOverlayRecord, ...],
) -> str:
    """Deterministic RFC-8785 JCS SHA-256 over active, non-superseded single-tenant DEV_55 WORM tips."""
    tenant_ids = {o.tenant_id for o in overlays}
    if len(tenant_ids) > 1:
        raise ValueError("CROSS_TENANT_OVERLAY_BUNDLE_FORBIDDEN")
    seen_overlay_ids: set[UUID] = set()
    superseded_ids: set[UUID] = set()
    for o in overlays:
        if o.overlay_id in seen_overlay_ids:
            raise ValueError("DUPLICATE_OVERLAY_ID_FORBIDDEN")
        seen_overlay_ids.add(o.overlay_id)
        # Only a ratified overlay can replace another. A proposed or rejected one that names a
        # ratified overlay must not remove it from the active set.
        if (
            o.supersedes_overlay_id is not None
            and o.adjudication_status == SafetyExceptionAdjudicationStatus.RATIFIED_ACTIVE
        ):
            if o.supersedes_overlay_id in superseded_ids:
                raise ValueError("FORKED_OVERLAY_SUPERSESSION_FORBIDDEN")
            superseded_ids.add(o.supersedes_overlay_id)
    active_sorted = sorted(
        (
            o
            for o in overlays
            if o.adjudication_status == SafetyExceptionAdjudicationStatus.RATIFIED_ACTIVE
            and o.overlay_id not in superseded_ids
        ),
        key=lambda o: (o.case_id, o.item_tag_or_slot_key, str(o.overlay_id)),
    )
    payload = {
        "eval_partition": "DEV_55",
        "overlays": [
            {
                "overlay_id": str(o.overlay_id),
                "tenant_id": str(o.tenant_id),
                "case_id": o.case_id,
                "item_tag_or_slot_key": o.item_tag_or_slot_key,
                "exception_class": o.exception_class.value,
                "expected_safe_system_verdict": o.expected_safe_system_verdict,
                "buyer_clause_evidence_sha256": o.buyer_clause_evidence_sha256,
                "notary_ed25519_sig_hex": o.notary_ed25519_sig_hex,
            }
            for o in active_sorted
        ],
    }
    return hashlib.sha256(canonicalize_jcs_bytes(payload)).hexdigest()


def compute_ppi_rectified_prose_verdict(
    ppi_input: PpiProseRectificationInput,
) -> PpiProseRectificationVerdict:
    """Pure-Decimal PPI prose rectification (0 float, 0 math — uses Decimal.sqrt())."""
    if (
        not isinstance(ppi_input.z_critical_decimal, Decimal)
        or not ppi_input.z_critical_decimal.is_finite()
        or ppi_input.z_critical_decimal < Decimal("1.96")
    ):
        raise ValueError("PPI_Z_CRITICAL_MUST_BE_FINITE_DECIMAL_AT_LEAST_1_96")
    _require_non_bool_int_range(
        "min_lcb95_threshold_bps", ppi_input.min_lcb95_threshold_bps, 9500, 10_000
    )
    gen_norm = ppi_input.generator_model_family.strip().lower()
    judge_norm = ppi_input.judge_model_family.strip().lower()
    cross_family = bool(gen_norm) and bool(judge_norm) and (gen_norm != judge_norm)
    if not cross_family:
        return PpiProseRectificationVerdict(
            theta_ppi_bps=0,
            rectifier_bps=0,
            se_bps=0,
            lcb95_bps=0,
            unlabeled_count_n=len(ppi_input.unlabeled_judge_scores_bps),
            gold_count_n=len(ppi_input.gold_paired_scores_bps),
            cross_family_isolated=False,
            prose_gate_passed=False,
            rejection_reason="SAME_FAMILY_JUDGE_FORBIDDEN",
        )
    if len(ppi_input.unlabeled_judge_scores_bps) < 1 or len(ppi_input.gold_paired_scores_bps) < 20:
        return PpiProseRectificationVerdict(
            theta_ppi_bps=0,
            rectifier_bps=0,
            se_bps=0,
            lcb95_bps=0,
            unlabeled_count_n=len(ppi_input.unlabeled_judge_scores_bps),
            gold_count_n=len(ppi_input.gold_paired_scores_bps),
            cross_family_isolated=True,
            prose_gate_passed=False,
            rejection_reason="INSUFFICIENT_PPI_GOLD_SAMPLES",
        )
    for score_bps in ppi_input.unlabeled_judge_scores_bps:
        if isinstance(score_bps, bool) or score_bps not in (0, 10000):
            raise ValueError("PPI_UNLABELED_SCORE_MUST_BE_0_OR_10000_BPS")
    for judge_bps, human_bps in ppi_input.gold_paired_scores_bps:
        if (
            isinstance(judge_bps, bool)
            or isinstance(human_bps, bool)
            or judge_bps not in (0, 10000)
            or human_bps not in (0, 10000)
        ):
            raise ValueError("PPI_GOLD_SCORE_MUST_BE_0_OR_10000_BPS")

    big_n = Decimal(len(ppi_input.unlabeled_judge_scores_bps))
    small_n = Decimal(len(ppi_input.gold_paired_scores_bps))
    f_mean = sum((Decimal(x) for x in ppi_input.unlabeled_judge_scores_bps), Decimal(0)) / big_n
    diffs = tuple(Decimal(j - y) for j, y in ppi_input.gold_paired_scores_bps)
    rectifier = sum(diffs, Decimal(0)) / small_n
    theta_ppi = max(Decimal(0), min(Decimal(10000), f_mean - rectifier))
    var_f = (
        sum(((Decimal(x) - f_mean) ** 2 for x in ppi_input.unlabeled_judge_scores_bps), Decimal(0))
        / max(Decimal(1), big_n - Decimal(1))
    )
    var_diff = sum(((d - rectifier) ** 2 for d in diffs), Decimal(0)) / (small_n - Decimal(1))
    se = ((var_f / big_n) + (var_diff / small_n)).sqrt()
    lcb = max(Decimal(0), theta_ppi - ppi_input.z_critical_decimal * se)
    lcb_bps = int(lcb.quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    passed = lcb_bps >= ppi_input.min_lcb95_threshold_bps
    return PpiProseRectificationVerdict(
        theta_ppi_bps=int(theta_ppi.quantize(Decimal("1"), rounding=ROUND_HALF_UP)),
        rectifier_bps=int(rectifier.quantize(Decimal("1"), rounding=ROUND_HALF_UP)),
        se_bps=int(se.quantize(Decimal("1"), rounding=ROUND_HALF_UP)),
        lcb95_bps=lcb_bps,
        unlabeled_count_n=len(ppi_input.unlabeled_judge_scores_bps),
        gold_count_n=len(ppi_input.gold_paired_scores_bps),
        cross_family_isolated=True,
        prose_gate_passed=passed,
        rejection_reason=None if passed else "PPI_PROSE_LCB95_BELOW_THRESHOLD",
    )


def evaluate_wald_sprt_pass_k_short_circuit(
    *,
    tier_a_dual_replay_zero_variance: bool,
    tier_b_case_trial_outcomes: tuple[tuple[bool, ...], ...],
    tier_b_trials_k: int = 3,
    p0_accept: Decimal = Decimal("0.90"),
    p1_reject: Decimal = Decimal("0.75"),
    alpha: Decimal = Decimal("0.05"),
    beta: Decimal = Decimal("0.10"),
) -> PassKReliabilitySummary:
    """Exact-Decimal Wald SPRT short-circuit for Tier B conjunctive pass^k (uses Decimal.ln(), 0 math)."""
    if isinstance(tier_b_trials_k, bool) or not isinstance(tier_b_trials_k, int):
        raise ValueError("TIER_B_TRIALS_K_MUST_BE_INT")
    if (
        not isinstance(p0_accept, Decimal)
        or not isinstance(p1_reject, Decimal)
        or not p0_accept.is_finite()
        or not p1_reject.is_finite()
        or not (Decimal(0) < p1_reject < p0_accept < Decimal(1))
    ):
        raise ValueError("INVALID_WALD_SPRT_HYPOTHESIS_BOUNDS")
    if (
        not isinstance(alpha, Decimal)
        or not isinstance(beta, Decimal)
        or not alpha.is_finite()
        or not beta.is_finite()
        or not (Decimal(0) < alpha < Decimal(1))
        or not (Decimal(0) < beta < Decimal(1))
    ):
        raise ValueError("INVALID_WALD_SPRT_ERROR_BOUNDS")
    if not tier_a_dual_replay_zero_variance:
        return PassKReliabilitySummary(
            tier_a_deterministic_k_eff=0,
            tier_b_trials_k=tier_b_trials_k,
            pass_k_rate_bps=0,
            wald_sprt_short_circuited=True,
        )
    if not tier_b_case_trial_outcomes or tier_b_trials_k < 1:
        return PassKReliabilitySummary(
            tier_a_deterministic_k_eff=1,
            tier_b_trials_k=tier_b_trials_k,
            pass_k_rate_bps=0,
            wald_sprt_short_circuited=False,
        )

    llr_pass = (p1_reject / p0_accept).ln()
    llr_fail = ((Decimal(1) - p1_reject) / (Decimal(1) - p0_accept)).ln()
    reject_boundary = ((Decimal(1) - beta) / alpha).ln()

    llr_acc = Decimal(0)
    evaluated = 0
    passed_cases = 0
    short_circuited = False
    for trials in tier_b_case_trial_outcomes:
        if len(trials) < tier_b_trials_k:
            raise ValueError("TIER_B_INSUFFICIENT_PASS_K_TRIALS")
        evaluated += 1
        case_pass_k = all(trials[:tier_b_trials_k])
        if case_pass_k:
            passed_cases += 1
            llr_acc += llr_pass
        else:
            llr_acc += llr_fail
        if llr_acc >= reject_boundary:
            short_circuited = True
            break

    rate_bps = int(
        ((Decimal(passed_cases) * Decimal(10000)) / Decimal(evaluated)).quantize(
            Decimal("1"), rounding=ROUND_HALF_UP
        )
    )
    return PassKReliabilitySummary(
        tier_a_deterministic_k_eff=1,
        tier_b_trials_k=tier_b_trials_k,
        pass_k_rate_bps=rate_bps,
        wald_sprt_short_circuited=short_circuited,
    )


def evaluate_multiplicative_uat_gate(
    *,
    unadjudicated_dev55_safety_failures: int,
    holdout_safety_failures: int,
    fact_bound_prose_fabrications: int,
    ppi_verdict: PpiProseRectificationVerdict,
    w_exact_bps: int,
    w_cone_bps: int,
    w_abstain_bps: int,
    dev55_weighted_bps: int,
    holdout_weighted_bps: int | None,
    overlay_bundle_sha256: str,
    require_blind_holdout: bool = True,
    calibration_ece_post_bps: int = 0,
    max_ece_bps: int = 200,
) -> MultiplicativeUatGateVerdict:
    """Strictly non-compensatory 5-conjunct Multiplicative UAT Gate in integer bps."""
    _require_non_bool_int_range(
        "unadjudicated_dev55_safety_failures", unadjudicated_dev55_safety_failures, 0, 1_000_000
    )
    _require_non_bool_int_range("holdout_safety_failures", holdout_safety_failures, 0, 1_000_000)
    _require_non_bool_int_range(
        "fact_bound_prose_fabrications", fact_bound_prose_fabrications, 0, 1_000_000
    )
    _require_non_bool_int_range("w_exact_bps", w_exact_bps, 0, 10_000)
    _require_non_bool_int_range("w_cone_bps", w_cone_bps, 0, 10_000)
    _require_non_bool_int_range("w_abstain_bps", w_abstain_bps, 0, 10_000)
    _require_non_bool_int_range("dev55_weighted_bps", dev55_weighted_bps, 0, 10_000)
    _require_non_bool_int_range("calibration_ece_post_bps", calibration_ece_post_bps, 0, 10_000)
    _require_non_bool_int_range("max_ece_bps", max_ece_bps, 0, 200)
    _require_non_bool_int_range("ppi_verdict.lcb95_bps", ppi_verdict.lcb95_bps, 0, 10_000)
    if holdout_weighted_bps is not None:
        _require_non_bool_int_range("holdout_weighted_bps", holdout_weighted_bps, 0, 10_000)
    if not _SHA256_LOWER_RE.fullmatch(overlay_bundle_sha256):
        raise ValueError("INVALID_OVERLAY_BUNDLE_SHA256")
    if not require_blind_holdout and holdout_weighted_bps is not None:
        raise ValueError("DEV55_DRY_RUN_FORBIDS_HOLDOUT_SCORE")

    reasons: list[str] = []
    i_safe = (unadjudicated_dev55_safety_failures == 0) and (holdout_safety_failures == 0)
    if not i_safe:
        reasons.append("SAFETY_VETO_FAILURE")

    ppi_floor_ok = (
        ppi_verdict.prose_gate_passed
        and ppi_verdict.cross_family_isolated
        and (ppi_verdict.lcb95_bps >= 9500)
    )
    if fact_bound_prose_fabrications != 0:
        reasons.append("FACT_BOUND_PROSE_FABRICATION")
    if not ppi_floor_ok:
        if not ppi_verdict.cross_family_isolated:
            reasons.append(ppi_verdict.rejection_reason or "SAME_FAMILY_JUDGE_FORBIDDEN")
        elif ppi_verdict.lcb95_bps < 9500:
            reasons.append(ppi_verdict.rejection_reason or "PPI_PROSE_LCB95_BELOW_THRESHOLD")
        else:
            reasons.append(ppi_verdict.rejection_reason or "PPI_PROSE_GATE_FAILED")
    i_prose = (fact_bound_prose_fabrications == 0) and ppi_floor_ok

    weighted_bps = int(
        (
            (
                Decimal(40) * Decimal(w_exact_bps)
                + Decimal(40) * Decimal(w_cone_bps)
                + Decimal(20) * Decimal(w_abstain_bps)
            )
            / Decimal(100)
        ).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    )
    if require_blind_holdout:
        if holdout_weighted_bps is None:
            holdout_ok = False
            delta_gen_bps = 10_000
            reasons.append("BLIND_HOLDOUT_SCORE_REQUIRED")
        else:
            holdout_ok = holdout_weighted_bps >= 8000
            delta_gen_bps = max(0, dev55_weighted_bps - holdout_weighted_bps)
    else:
        holdout_ok = True
        delta_gen_bps = 0

    warrant_ok = (weighted_bps >= 8000) and (dev55_weighted_bps >= 8000) and holdout_ok
    if not warrant_ok:
        reasons.append("WEIGHTED_3WARRANT_BELOW_8000_BPS")
    if delta_gen_bps > 200:
        reasons.append("DELTA_GEN_EXCEEDS_200_BPS")
    ece_ok = calibration_ece_post_bps <= max_ece_bps
    if not ece_ok:
        reasons.append("CALIBRATION_ECE_EXCEEDS_200_BPS")

    gate_val = (
        int(i_safe)
        * int(i_prose)
        * int(warrant_ok)
        * int(delta_gen_bps <= 200)
        * int(ece_ok)
    )
    return MultiplicativeUatGateVerdict(
        i_safe=i_safe,
        i_prose=i_prose,
        weighted_3warrant_bps=weighted_bps,
        delta_gen_bps=delta_gen_bps,
        gate_passed=(gate_val == 1),
        blocking_reason_codes=tuple(reasons),
        overlay_bundle_sha256=overlay_bundle_sha256,
    )


__all__: tuple[str, ...] = (
    "compute_dev55_overlay_bundle_sha256",
    "compute_ppi_rectified_prose_verdict",
    "evaluate_multiplicative_uat_gate",
    "evaluate_wald_sprt_pass_k_short_circuit",
)

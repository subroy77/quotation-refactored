"""Pure C-F01 complexity-proxy ceiling & Joint Wald Rs. 0 short-circuit evaluator (`Q-DS-26`).

Coordinates (`RULE-03`):
- [Row 5: System of Compliance + Row 7: Platform Operations x Col 1: Pure Python 3.12 Integer Micro-INR Governor]
- Is It a Sidecar?: NO (`0` SDKs, `0` floats, `0` math, `0` Any, `0` lateral context imports).
"""

from __future__ import annotations

from src.core.shared_kernel.demand.demand_finops_contracts import (
    DEFAULT_COMPLEXITY_ARCHETYPE_B_BONUS_MICRO_INR,
    DEFAULT_COMPLEXITY_BASE_MICRO_INR,
    DEFAULT_COMPLEXITY_PER_GROUP_MICRO_INR,
    DEFAULT_COMPLEXITY_PER_RASTER_PAGE_MICRO_INR,
    DEFAULT_COMPLEXITY_STATUTORY_BONUS_MICRO_INR,
    DEMAND_THROTTLE_SOFT_BAND_BPS,
    MAX_PROXY_GROUP_COUNT,
    MAX_PROXY_RASTER_PAGE_COUNT,
    DemandComplexityProxyCeilingInput,
    DemandComplexityProxyCeilingVerdict,
    DemandFinOpsBand,
    DemandFinOpsTrancheRequest,
)


def compute_complexity_proxy_case_ceiling_micro_inr(
    inp: DemandComplexityProxyCeilingInput,
) -> int:
    """Computes `C-F01` non-monetary per-quote micro-INR ceiling (`0` floats, `Wall 1` compliant)."""
    groups = min(MAX_PROXY_GROUP_COUNT, max(1, inp.functional_group_count))
    raster_pages = min(MAX_PROXY_RASTER_PAGE_COUNT, max(0, inp.uncached_raster_page_count))
    raw_ceiling = (
        DEFAULT_COMPLEXITY_BASE_MICRO_INR
        + groups * DEFAULT_COMPLEXITY_PER_GROUP_MICRO_INR
        + raster_pages * DEFAULT_COMPLEXITY_PER_RASTER_PAGE_MICRO_INR
        + (DEFAULT_COMPLEXITY_STATUTORY_BONUS_MICRO_INR if inp.has_statutory_regime else 0)
        + (DEFAULT_COMPLEXITY_ARCHETYPE_B_BONUS_MICRO_INR if inp.is_cross_pdf_compound_archetype else 0)
    )
    return min(max(1, inp.envelope.per_quote_hard_cap_micro_inr), raw_ceiling)


def evaluate_demand_finops_tranche_gate(
    *,
    request: DemandFinOpsTrancheRequest,
    case_settled_and_leased_micro_inr: int,
    tenant_mtd_demand_settled_and_leased_micro_inr: int,
    tenant_daily_demand_settled_and_leased_micro_inr: int,
    tenant_mtd_shadow_settled_and_leased_micro_inr: int,
) -> DemandComplexityProxyCeilingVerdict:
    """Evaluates Joint Wald Rs. 0 short-circuit + C-F01 case cap + Wall 4 monthly DEMAND_SIDE envelope.

    `tenant_mtd_demand_settled_and_leased_micro_inr` aggregates all `economic_plane = 'DEMAND_SIDE'`
    cohorts (`DEMAND_LIVE_QUOTE` + `DEMAND_SHADOW_CANARY`) so `shadow_canary_monthly_cap_micro_inr`
    acts strictly as an inner sub-cap inside `monthly_demand_ceiling_micro_inr <= 50_000_000_000`.
    """
    if (
        case_settled_and_leased_micro_inr < 0
        or tenant_mtd_demand_settled_and_leased_micro_inr < 0
        or tenant_daily_demand_settled_and_leased_micro_inr < 0
        or tenant_mtd_shadow_settled_and_leased_micro_inr < 0
    ):
        raise ValueError("FINOPS_SPEND_COUNTERS_CANNOT_BE_NEGATIVE")

    env = request.case_complexity_input.envelope
    case_cap = compute_complexity_proxy_case_ceiling_micro_inr(request.case_complexity_input)
    est = max(0, request.estimated_cost_micro_inr)
    solv_bps = min(10_000, max(0, request.defect_solvability_bps))
    rem_case = max(0, case_cap - case_settled_and_leased_micro_inr)
    rem_monthly = max(
        0, env.monthly_demand_ceiling_micro_inr - tenant_mtd_demand_settled_and_leased_micro_inr
    )

    # Gate 1: Joint Wald Solvability Short-Circuit (0 micro-INR on missing external buyer facts)
    expected_attention_saved_micro_inr = (
        solv_bps * max(0, env.engineer_assist_attention_value_micro_inr)
    ) // 10_000
    if solv_bps == 0 or (est > 0 and est >= expected_attention_saved_micro_inr):
        return DemandComplexityProxyCeilingVerdict(
            case_ceiling_micro_inr=case_cap,
            wald_solvability_passed=False,
            wald_short_circuit_zero_rupee=True,
            admitted=False,
            band=DemandFinOpsBand.NOMINAL_ALL_LANES,
            shed_p2_background_lane=False,
            remaining_case_micro_inr=rem_case,
            remaining_monthly_demand_micro_inr=rem_monthly,
            rejection_code="WALD_SOLVABILITY_ZERO_RUPEE_SHORT_CIRCUIT",
        )

    # Gate 2: Dedicated P2 Shadow/Canary Sub-Cap
    if request.lifecycle_cohort == "DEMAND_SHADOW_CANARY":
        if (tenant_mtd_shadow_settled_and_leased_micro_inr + est) > env.shadow_canary_monthly_cap_micro_inr:
            return DemandComplexityProxyCeilingVerdict(
                case_ceiling_micro_inr=case_cap,
                wald_solvability_passed=True,
                wald_short_circuit_zero_rupee=False,
                admitted=False,
                band=DemandFinOpsBand.SHADOW_CANARY_SUBCAP_EXHAUSTED,
                shed_p2_background_lane=True,
                remaining_case_micro_inr=rem_case,
                remaining_monthly_demand_micro_inr=rem_monthly,
                rejection_code="DEMAND_SHADOW_CANARY_SUBCAP_EXCEEDED",
            )

    # Gate 3: Per-Quote C-F01 Complexity-Proxy Ceiling
    if (case_settled_and_leased_micro_inr + est) > case_cap:
        return DemandComplexityProxyCeilingVerdict(
            case_ceiling_micro_inr=case_cap,
            wald_solvability_passed=True,
            wald_short_circuit_zero_rupee=False,
            admitted=False,
            band=DemandFinOpsBand.HARD_CAP_100PCT_DETERMINISTIC_ONLY,
            shed_p2_background_lane=True,
            remaining_case_micro_inr=rem_case,
            remaining_monthly_demand_micro_inr=rem_monthly,
            rejection_code="DEMAND_CASE_COMPLEXITY_PROXY_CAP_EXCEEDED",
        )

    # Gate 4: Monthly Tenant Demand Ceiling & 85% / Daily P2 Shedding Band
    projected_mtd = tenant_mtd_demand_settled_and_leased_micro_inr + est
    if projected_mtd > env.monthly_demand_ceiling_micro_inr:
        return DemandComplexityProxyCeilingVerdict(
            case_ceiling_micro_inr=case_cap,
            wald_solvability_passed=True,
            wald_short_circuit_zero_rupee=False,
            admitted=False,
            band=DemandFinOpsBand.HARD_CAP_100PCT_DETERMINISTIC_ONLY,
            shed_p2_background_lane=True,
            remaining_case_micro_inr=rem_case,
            remaining_monthly_demand_micro_inr=rem_monthly,
            rejection_code="DEMAND_MONTHLY_ENVELOPE_CAP_EXCEEDED",
        )

    util_bps = (
        (projected_mtd * 10_000) // env.monthly_demand_ceiling_micro_inr
        if env.monthly_demand_ceiling_micro_inr > 0
        else 10_000
    )
    daily_exceeded = (
        tenant_daily_demand_settled_and_leased_micro_inr + est
    ) > env.daily_demand_soft_cap_micro_inr
    if util_bps >= DEMAND_THROTTLE_SOFT_BAND_BPS or daily_exceeded:
        if request.lifecycle_cohort == "DEMAND_SHADOW_CANARY":
            return DemandComplexityProxyCeilingVerdict(
                case_ceiling_micro_inr=case_cap,
                wald_solvability_passed=True,
                wald_short_circuit_zero_rupee=False,
                admitted=False,
                band=DemandFinOpsBand.THROTTLED_85PCT_DEGRADE_P2,
                shed_p2_background_lane=True,
                remaining_case_micro_inr=rem_case,
                remaining_monthly_demand_micro_inr=rem_monthly,
                rejection_code="DEMAND_85PCT_BAND_SHEDS_P2_SHADOW_LANE",
            )
        return DemandComplexityProxyCeilingVerdict(
            case_ceiling_micro_inr=case_cap,
            wald_solvability_passed=True,
            wald_short_circuit_zero_rupee=False,
            admitted=True,
            band=DemandFinOpsBand.THROTTLED_85PCT_DEGRADE_P2,
            shed_p2_background_lane=True,
            remaining_case_micro_inr=max(0, case_cap - (case_settled_and_leased_micro_inr + est)),
            remaining_monthly_demand_micro_inr=max(
                0, env.monthly_demand_ceiling_micro_inr - projected_mtd
            ),
            rejection_code=None,
        )

    return DemandComplexityProxyCeilingVerdict(
        case_ceiling_micro_inr=case_cap,
        wald_solvability_passed=True,
        wald_short_circuit_zero_rupee=False,
        admitted=True,
        band=DemandFinOpsBand.NOMINAL_ALL_LANES,
        shed_p2_background_lane=False,
        remaining_case_micro_inr=max(0, case_cap - (case_settled_and_leased_micro_inr + est)),
        remaining_monthly_demand_micro_inr=max(
            0, env.monthly_demand_ceiling_micro_inr - projected_mtd
        ),
        rejection_code=None,
    )


__all__ = [
    "compute_complexity_proxy_case_ceiling_micro_inr",
    "evaluate_demand_finops_tranche_gate",
]

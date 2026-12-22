"""Pure Core Supply FinOps `4`-Envelope Rupee Governor & Graceful Drain (`src/core/domain/supply_finops_budget_governor.py` — Q-SS-36).

Coordinates (`RULE-03`):
- [Row 4: System of Analysis + Row 5: System of Compliance x Col 1: In-Engine Pure Symbolic Core]
- Is It a Sidecar?: NO (`0` SDKs, `0` floats, `0` tenant/domain strings; exact `BIGINT` micro-INR math, `1 INR = 1_000_000` micro-INR).
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
from enum import StrEnum

from src.core.shared_kernel.primitives import FinOpsAdmissionVerdictLike

MICRO_INR_PER_INR: int = 1_000_000
DEFAULT_MONTHLY_CEILING_MICRO_INR: int = 1_500 * MICRO_INR_PER_INR
DEFAULT_LANE3_SAFETY_RESERVE_MICRO_INR: int = 250 * MICRO_INR_PER_INR
_ONE_MILLION_DEC: Decimal = Decimal("1000000")
THROTTLE_SOFT_BAND_BPS: int = 8500
HARD_DRAIN_BAND_BPS: int = 10000


class SupplyBudgetEnvelopeKind(StrEnum):
    """Four hierarchical Rupee envelopes governing supply-side batch AI/OCR spend (`Q-SS-36 § 2.1`)."""

    MONTHLY_TENANT_CEILING_INR = "MONTHLY_TENANT_CEILING_INR"
    DAILY_TENANT_SOFT_CAP_INR = "DAILY_TENANT_SOFT_CAP_INR"
    PER_BATCH_ADMISSION_CAP_INR = "PER_BATCH_ADMISSION_CAP_INR"
    EMERGENCY_LANE3_SAFETY_RESERVE_INR = "EMERGENCY_LANE3_SAFETY_RESERVE_INR"


class SupplyFinOpsBand(StrEnum):
    """Graceful-drain operational state (`0` impact on `Screens 1..3 / 5C` quoting!)."""

    NOMINAL_FULL_CONCURRENCY = "NOMINAL_FULL_CONCURRENCY"
    THROTTLED_85PCT_SINGLE_WORKER = "THROTTLED_85PCT_SINGLE_WORKER"
    HARD_DRAIN_100PCT_NEW_BATCHES_PAUSED = "HARD_DRAIN_100PCT_NEW_BATCHES_PAUSED"
    EMERGENCY_RESERVE_LANE3_ONLY = "EMERGENCY_RESERVE_LANE3_ONLY"


@dataclass(frozen=True, slots=True)
class SupplyFinOpsGateVerdict(FinOpsAdmissionVerdictLike):
    """Pre-admission and worker-concurrency decision returned by `evaluate_supply_finops_gate`."""

    admitted: bool
    band: SupplyFinOpsBand
    max_worker_concurrency: int
    estimated_batch_cost_micro_inr: int
    remaining_standard_monthly_micro_inr: int
    remaining_safety_reserve_micro_inr: int
    used_emergency_safety_reserve: bool
    quote_plane_unaffected: bool
    rejection_code: str | None


def estimate_batch_admission_cost_micro_inr(
    *,
    uncached_ocr_page_count: int,
    cached_ocr_page_count: int,
    vision_sieve_triggered_slice_count: int,
    guild_cegar_slice_count: int,
    ocr_cost_per_page_micro_inr: int = 865_000,
    vision_cost_per_slice_micro_inr: int = 1_565_650,
    guild_cost_per_slice_micro_inr: int = 3_424_894,
    triage_brochure_count: int = 0,
    triage_cost_per_brochure_micro_inr: int = 217_980,
    embedding_token_count: int = 0,
    embedding_cost_per_1m_tokens_micro_inr: int = 11_245_000,
) -> int:
    """Computes Pre-Admission Rupee Estimate (`cached_ocr_page_count` always bills `0` micro-INR!)."""
    _ = cached_ocr_page_count  # Explicitly Rs. 0 forever via unit_sha256 cache!
    u_pages = max(0, uncached_ocr_page_count)
    v_slices = max(0, vision_sieve_triggered_slice_count)
    g_slices = max(0, guild_cegar_slice_count)
    t_brochures = max(0, triage_brochure_count)
    e_tokens = max(0, embedding_token_count)
    embed_micro_inr = int(
        (
            (Decimal(e_tokens) * Decimal(max(0, embedding_cost_per_1m_tokens_micro_inr)))
            / _ONE_MILLION_DEC
        ).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    )
    return (
        u_pages * max(0, ocr_cost_per_page_micro_inr)
        + v_slices * max(0, vision_cost_per_slice_micro_inr)
        + g_slices * max(0, guild_cost_per_slice_micro_inr)
        + t_brochures * max(0, triage_cost_per_brochure_micro_inr)
        + embed_micro_inr
    )


def evaluate_supply_finops_gate(
    *,
    mtd_settled_spend_micro_inr: int,
    daily_settled_spend_micro_inr: int,
    estimated_batch_cost_micro_inr: int,
    monthly_ceiling_micro_inr: int = DEFAULT_MONTHLY_CEILING_MICRO_INR,
    daily_soft_cap_micro_inr: int = 300 * MICRO_INR_PER_INR,
    per_batch_cap_micro_inr: int = 500 * MICRO_INR_PER_INR,
    lane3_emergency_reserve_micro_inr: int = DEFAULT_LANE3_SAFETY_RESERVE_MICRO_INR,
    nominal_max_concurrency: int = 4,
    is_lane3_emergency_safety_hotfix: bool = False,
) -> SupplyFinOpsGateVerdict:
    """Enforces `85%` `concurrency=1` throttle, `100%` Graceful Drain, and `+Rs. 250` `Lane 3` safety reserve (`Q-SS-36 § 3`)."""
    est = max(0, estimated_batch_cost_micro_inr)
    rem_monthly = max(0, monthly_ceiling_micro_inr - mtd_settled_spend_micro_inr)

    if not is_lane3_emergency_safety_hotfix and est > per_batch_cap_micro_inr:
        return SupplyFinOpsGateVerdict(
            admitted=False,
            band=SupplyFinOpsBand.HARD_DRAIN_100PCT_NEW_BATCHES_PAUSED,
            max_worker_concurrency=0,
            estimated_batch_cost_micro_inr=est,
            remaining_standard_monthly_micro_inr=rem_monthly,
            remaining_safety_reserve_micro_inr=lane3_emergency_reserve_micro_inr,
            used_emergency_safety_reserve=False,
            quote_plane_unaffected=True,
            rejection_code="FINOPS_PER_BATCH_CAP_EXCEEDED",
        )

    projected_mtd = mtd_settled_spend_micro_inr + est
    utilization_bps = (
        (projected_mtd * 10000) // monthly_ceiling_micro_inr if monthly_ceiling_micro_inr > 0 else 10000
    )

    if projected_mtd > monthly_ceiling_micro_inr:
        if is_lane3_emergency_safety_hotfix and projected_mtd <= (
            monthly_ceiling_micro_inr + lane3_emergency_reserve_micro_inr
        ):
            overage = projected_mtd - monthly_ceiling_micro_inr
            return SupplyFinOpsGateVerdict(
                admitted=True,
                band=SupplyFinOpsBand.EMERGENCY_RESERVE_LANE3_ONLY,
                max_worker_concurrency=1,
                estimated_batch_cost_micro_inr=est,
                remaining_standard_monthly_micro_inr=0,
                remaining_safety_reserve_micro_inr=max(0, lane3_emergency_reserve_micro_inr - overage),
                used_emergency_safety_reserve=True,
                quote_plane_unaffected=True,
                rejection_code=None,
            )
        return SupplyFinOpsGateVerdict(
            admitted=False,
            band=SupplyFinOpsBand.HARD_DRAIN_100PCT_NEW_BATCHES_PAUSED,
            max_worker_concurrency=0,
            estimated_batch_cost_micro_inr=est,
            remaining_standard_monthly_micro_inr=rem_monthly,
            remaining_safety_reserve_micro_inr=lane3_emergency_reserve_micro_inr,
            used_emergency_safety_reserve=False,
            quote_plane_unaffected=True,
            rejection_code="FINOPS_MONTHLY_CEILING_GRACEFUL_DRAIN_PAUSED",
        )

    daily_exceeded = (daily_settled_spend_micro_inr + est) > daily_soft_cap_micro_inr
    if utilization_bps >= THROTTLE_SOFT_BAND_BPS or daily_exceeded:
        return SupplyFinOpsGateVerdict(
            admitted=True,
            band=SupplyFinOpsBand.THROTTLED_85PCT_SINGLE_WORKER,
            max_worker_concurrency=1,
            estimated_batch_cost_micro_inr=est,
            remaining_standard_monthly_micro_inr=max(0, monthly_ceiling_micro_inr - projected_mtd),
            remaining_safety_reserve_micro_inr=lane3_emergency_reserve_micro_inr,
            used_emergency_safety_reserve=False,
            quote_plane_unaffected=True,
            rejection_code=None,
        )

    return SupplyFinOpsGateVerdict(
        admitted=True,
        band=SupplyFinOpsBand.NOMINAL_FULL_CONCURRENCY,
        max_worker_concurrency=max(1, nominal_max_concurrency),
        estimated_batch_cost_micro_inr=est,
        remaining_standard_monthly_micro_inr=max(0, monthly_ceiling_micro_inr - projected_mtd),
        remaining_safety_reserve_micro_inr=lane3_emergency_reserve_micro_inr,
        used_emergency_safety_reserve=False,
        quote_plane_unaffected=True,
        rejection_code=None,
    )

"""Pure Core Micro-Rupee & Micro-USD FinOps Calculator and Envelope Rollups (Q-S1P-23 / Q-SS-36).

Coordinates (`RULE-03`):
- [Row 4: System of Analysis + Row 5: System of Compliance x Col 1: Pure In-Engine Symbolic Kernel]
- Is It a Sidecar?: NO (`100%` pure Python stdlib `Decimal` + `int` arithmetic; `0` floats, `0` SDKs, `0` tenant nouns).

Core Invariants:
1. Exact Decimal-to-Micros Arithmetic (`INV-5.1`): Every cloud page or token charge computes exact
   integer micro-USD (`10^-6` USD) and micro-INR (`10^-6` INR) using `Decimal` `ROUND_HALF_UP`.
2. Three-Axis Cost Attribution (`Q-S1P-23`): Separates `SUPPLY_COLD_START_SEED` (`Rs. 3,500` one-time seed),
   `SUPPLY_MONTHLY_DELTA` (`Rs. 1,500/mo` delta), and `DEMAND_LIVE_QUOTE` inside the `Rs. 50,000/mo` wall,
   alongside `CACHE_HIT_AVOIDED` savings.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
from enum import StrEnum
from uuid import UUID

ONE_THOUSAND = Decimal("1000")
ONE_MILLION = Decimal("1000000")
BPS_SCALE = Decimal("10000")
MICRO_UNITS_PER_RUPEE = 1_000_000
MICRO_RUPEE_DECIMAL = Decimal("1000000")

# Canonical Q-SS-36 / Wall-4 Envelope Ceilings in Integer Micro-Rupees (`10^-6` INR)
DEFAULT_MONTHLY_WALL_CAP_MICRO_INR: int = 50_000 * MICRO_UNITS_PER_RUPEE
DEFAULT_COLD_START_SEED_CAP_MICRO_INR: int = 3_500 * MICRO_UNITS_PER_RUPEE
DEFAULT_SUPPLY_MONTHLY_DELTA_CAP_MICRO_INR: int = 1_500 * MICRO_UNITS_PER_RUPEE
DEFAULT_SUPPLY_SAFETY_RESERVE_CAP_MICRO_INR: int = 250 * MICRO_UNITS_PER_RUPEE


class FinOpsEconomicPlane(StrEnum):
    """Axis 1 (`economic_plane`) in `finops_usage_ledger`."""

    SUPPLY_SIDE = "SUPPLY_SIDE"
    DEMAND_SIDE = "DEMAND_SIDE"
    GOVERNANCE_AUDIT = "GOVERNANCE_AUDIT"


class FinOpsLifecycleCohort(StrEnum):
    """Axis 2 (`lifecycle_cohort`) in `finops_usage_ledger`."""

    SUPPLY_COLD_START_SEED = "SUPPLY_COLD_START_SEED"
    SUPPLY_MONTHLY_DELTA = "SUPPLY_MONTHLY_DELTA"
    SUPPLY_REEXTRACT_UPGRADE = "SUPPLY_REEXTRACT_UPGRADE"
    DEMAND_LIVE_QUOTE = "DEMAND_LIVE_QUOTE"
    DEMAND_SHADOW_CANARY = "DEMAND_SHADOW_CANARY"


class FinOpsCacheDisposition(StrEnum):
    """Axis 3 (`cache_disposition`) in `finops_usage_ledger`."""

    BILLED_CLOUD_CALL = "BILLED_CLOUD_CALL"
    CACHE_HIT_AVOIDED = "CACHE_HIT_AVOIDED"


@dataclass(frozen=True, slots=True)
class RateCardSnapshot:
    """Immutable snapshot of a `finops_rate_cards` row (`0` floats)."""

    rate_card_id: str
    provider: str
    model_or_sku: str
    price_per_1k_pages_micro_usd: int
    price_per_1m_in_uncached_micro_usd: int
    price_per_1m_in_cached_micro_usd: int
    price_per_1m_out_micro_usd: int
    usd_to_inr_bps: int


@dataclass(frozen=True, slots=True)
class FinOpsUsagePulseInput:
    """Pre-validation cloud usage pulse recorded via independent autocommit transaction."""

    usage_event_id: UUID
    tenant_id: UUID
    idempotency_call_key: str
    economic_plane: FinOpsEconomicPlane
    lifecycle_cohort: FinOpsLifecycleCohort
    operation_stage: str
    cache_disposition: FinOpsCacheDisposition
    w3c_trace_id: str
    w3c_span_id: str
    rate_card_id: str
    http_status_code: int
    latency_ms: int
    attempt_seq: int = 1
    ocr_pages_count: int = 0
    input_tokens_uncached: int = 0
    input_tokens_cached: int = 0
    output_tokens: int = 0
    supply_batch_id: UUID | None = None
    supply_job_id: UUID | None = None
    supply_artifact_id: UUID | None = None
    demand_rfq_id: UUID | None = None
    demand_quote_ver_id: UUID | None = None


@dataclass(frozen=True, slots=True)
class FinOpsUsageLedgerRecord:
    """Persisted `finops_usage_ledger` row with computed integer micro-USD and micro-INR."""

    usage_event_id: str
    tenant_id: str
    idempotency_call_key: str
    recorded_at_utc: str
    economic_plane: str
    lifecycle_cohort: str
    operation_stage: str
    cache_disposition: str
    w3c_trace_id: str
    w3c_span_id: str
    rate_card_id: str
    attempt_seq: int
    http_status_code: int
    latency_ms: int
    ocr_pages_count: int
    input_tokens_uncached: int
    input_tokens_cached: int
    output_tokens: int
    billed_cost_micro_usd: int
    billed_cost_micro_inr: int
    avoided_cost_micro_inr: int


@dataclass(frozen=True, slots=True)
class FinOpsSummaryRollup:
    """Screen 4 & TopTelemetryBar real-time FinOps rollup (`BIGINT` micro-INR + pre-formatted Rupee strings)."""

    tenant_id: str
    monthly_wall_cap_micro_inr: int
    cold_start_seed_cap_micro_inr: int
    supply_monthly_delta_cap_micro_inr: int
    safety_reserve_cap_micro_inr: int
    total_billed_micro_inr: int
    total_avoided_micro_inr: int
    cold_start_seed_billed_micro_inr: int
    supply_monthly_delta_billed_micro_inr: int
    demand_live_quote_billed_micro_inr: int
    billed_call_count: int
    cache_hit_avoided_count: int
    total_ocr_pages: int
    total_tokens: int
    formatted_total_billed_inr: str
    formatted_monthly_wall_cap_inr: str
    formatted_cold_start_billed_inr: str
    formatted_cold_start_cap_inr: str
    formatted_supply_delta_billed_inr: str
    formatted_supply_delta_cap_inr: str
    formatted_demand_billed_inr: str
    formatted_cache_avoided_inr: str
    governance_audit_billed_micro_inr: int = 0
    formatted_governance_audit_billed_inr: str = "0.00"


def compute_call_cost_micros(
    rate: RateCardSnapshot,
    *,
    ocr_pages: int = 0,
    in_uncached_tokens: int = 0,
    in_cached_tokens: int = 0,
    out_tokens: int = 0,
) -> tuple[int, int]:
    """Computes exact `(cost_micro_usd, cost_micro_inr)` using Cowlishaw `Decimal` (`0` floats)."""
    if ocr_pages < 0 or in_uncached_tokens < 0 or in_cached_tokens < 0 or out_tokens < 0:
        raise ValueError("Usage counts for FinOps cost calculation must be non-negative integers.")
    if rate.usd_to_inr_bps <= 0:
        raise ValueError("RateCardSnapshot.usd_to_inr_bps must be strictly positive.")

    micro_usd = (
        (Decimal(ocr_pages) * Decimal(rate.price_per_1k_pages_micro_usd)) / ONE_THOUSAND
        + (Decimal(in_uncached_tokens) * Decimal(rate.price_per_1m_in_uncached_micro_usd)) / ONE_MILLION
        + (Decimal(in_cached_tokens) * Decimal(rate.price_per_1m_in_cached_micro_usd)) / ONE_MILLION
        + (Decimal(out_tokens) * Decimal(rate.price_per_1m_out_micro_usd)) / ONE_MILLION
    )
    rounded_micro_usd = int(micro_usd.quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    fx_rate = Decimal(rate.usd_to_inr_bps) / BPS_SCALE
    rounded_micro_inr = int(
        (Decimal(rounded_micro_usd) * fx_rate).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    )
    return rounded_micro_usd, rounded_micro_inr


def format_micro_inr_as_rupees(micro_inr: int, *, places: int = 2) -> str:
    """Formats integer `micro_inr` (`10^-6` INR) as exact Rupee decimal string (`e.g. '8.65'`, `0` floats)."""
    quant_str = "1" if places <= 0 else ("0." + ("0" * places))
    rupees = (Decimal(micro_inr) / MICRO_RUPEE_DECIMAL).quantize(
        Decimal(quant_str),
        rounding=ROUND_HALF_UP,
    )
    return f"{rupees:,}"


def summarize_finops_records(
    tenant_id: UUID,
    records: tuple[FinOpsUsageLedgerRecord, ...],
    *,
    monthly_wall_cap_micro_inr: int = DEFAULT_MONTHLY_WALL_CAP_MICRO_INR,
    cold_start_seed_cap_micro_inr: int = DEFAULT_COLD_START_SEED_CAP_MICRO_INR,
    supply_monthly_delta_cap_micro_inr: int = DEFAULT_SUPPLY_MONTHLY_DELTA_CAP_MICRO_INR,
    safety_reserve_cap_micro_inr: int = DEFAULT_SUPPLY_SAFETY_RESERVE_CAP_MICRO_INR,
) -> FinOpsSummaryRollup:
    """Pure in-memory aggregator producing identical rollup structure to PostgreSQL SQL grouping."""
    total_billed = 0
    total_avoided = 0
    seed_billed = 0
    delta_billed = 0
    demand_billed = 0
    governance_audit_billed = 0
    billed_count = 0
    avoided_count = 0
    pages_sum = 0
    tokens_sum = 0

    delta_cohorts = {
        FinOpsLifecycleCohort.SUPPLY_MONTHLY_DELTA.value,
        FinOpsLifecycleCohort.SUPPLY_REEXTRACT_UPGRADE.value,
    }
    demand_cohorts = {
        FinOpsLifecycleCohort.DEMAND_LIVE_QUOTE.value,
        FinOpsLifecycleCohort.DEMAND_SHADOW_CANARY.value,
    }

    for rec in records:
        total_billed += rec.billed_cost_micro_inr
        total_avoided += rec.avoided_cost_micro_inr
        pages_sum += rec.ocr_pages_count
        tokens_sum += rec.input_tokens_uncached + rec.input_tokens_cached + rec.output_tokens

        if rec.cache_disposition == FinOpsCacheDisposition.BILLED_CLOUD_CALL.value:
            billed_count += 1
        else:
            avoided_count += 1

        if rec.economic_plane == FinOpsEconomicPlane.GOVERNANCE_AUDIT.value:
            governance_audit_billed += rec.billed_cost_micro_inr
        elif rec.lifecycle_cohort == FinOpsLifecycleCohort.SUPPLY_COLD_START_SEED.value:
            seed_billed += rec.billed_cost_micro_inr
        elif rec.lifecycle_cohort in delta_cohorts:
            delta_billed += rec.billed_cost_micro_inr
        elif rec.lifecycle_cohort in demand_cohorts:
            demand_billed += rec.billed_cost_micro_inr

    return FinOpsSummaryRollup(
        tenant_id=str(tenant_id),
        monthly_wall_cap_micro_inr=monthly_wall_cap_micro_inr,
        cold_start_seed_cap_micro_inr=cold_start_seed_cap_micro_inr,
        supply_monthly_delta_cap_micro_inr=supply_monthly_delta_cap_micro_inr,
        safety_reserve_cap_micro_inr=safety_reserve_cap_micro_inr,
        total_billed_micro_inr=total_billed,
        total_avoided_micro_inr=total_avoided,
        cold_start_seed_billed_micro_inr=seed_billed,
        supply_monthly_delta_billed_micro_inr=delta_billed,
        demand_live_quote_billed_micro_inr=demand_billed,
        billed_call_count=billed_count,
        cache_hit_avoided_count=avoided_count,
        total_ocr_pages=pages_sum,
        total_tokens=tokens_sum,
        formatted_total_billed_inr=format_micro_inr_as_rupees(total_billed, places=2),
        formatted_monthly_wall_cap_inr=format_micro_inr_as_rupees(monthly_wall_cap_micro_inr, places=0),
        formatted_cold_start_billed_inr=format_micro_inr_as_rupees(seed_billed, places=2),
        formatted_cold_start_cap_inr=format_micro_inr_as_rupees(cold_start_seed_cap_micro_inr, places=0),
        formatted_supply_delta_billed_inr=format_micro_inr_as_rupees(delta_billed, places=2),
        formatted_supply_delta_cap_inr=format_micro_inr_as_rupees(supply_monthly_delta_cap_micro_inr, places=0),
        formatted_demand_billed_inr=format_micro_inr_as_rupees(demand_billed, places=2),
        formatted_cache_avoided_inr=format_micro_inr_as_rupees(total_avoided, places=2),
        governance_audit_billed_micro_inr=governance_audit_billed,
        formatted_governance_audit_billed_inr=format_micro_inr_as_rupees(governance_audit_billed, places=2),
    )

"""Ring 0 Shared Kernel Demand FinOps Envelopes, Complexity Ceilings & Tranche Leases (`Q-DS-26`).

Pure Python stdlib frozen value objects and constants (`0` upward imports, `0` floats, `0` `Any`, `0` math).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from uuid import UUID

DEMAND_MICRO_INR_PER_INR: int = 1_000_000

DEFAULT_DEMAND_MONTHLY_CEILING_MICRO_INR: int = 35_000 * DEMAND_MICRO_INR_PER_INR

MAX_WALL4_MONTHLY_CEILING_MICRO_INR: int = 50_000 * DEMAND_MICRO_INR_PER_INR

DEFAULT_DEMAND_DAILY_SOFT_CAP_MICRO_INR: int = 2_500 * DEMAND_MICRO_INR_PER_INR

DEFAULT_DEMAND_PER_QUOTE_HARD_CAP_MICRO_INR: int = 35 * DEMAND_MICRO_INR_PER_INR

DEFAULT_DEMAND_SHADOW_CANARY_MONTHLY_CAP_MICRO_INR: int = 1_500 * DEMAND_MICRO_INR_PER_INR

DEFAULT_DEMAND_TRANCHE_LEASE_TTL_SECONDS: int = 30

DEFAULT_COMPLEXITY_BASE_MICRO_INR: int = 3_500_000

DEFAULT_COMPLEXITY_PER_GROUP_MICRO_INR: int = 1_500_000

DEFAULT_COMPLEXITY_PER_RASTER_PAGE_MICRO_INR: int = 900_000

DEFAULT_COMPLEXITY_STATUTORY_BONUS_MICRO_INR: int = 2_500_000

DEFAULT_COMPLEXITY_ARCHETYPE_B_BONUS_MICRO_INR: int = 2_000_000

DEFAULT_ENGINEER_ASSIST_ATTENTION_VALUE_MICRO_INR: int = 45_000_000

DEMAND_THROTTLE_SOFT_BAND_BPS: int = 8500

DEMAND_HARD_CAP_BAND_BPS: int = 10000

MAX_PROXY_GROUP_COUNT: int = 12

MAX_PROXY_RASTER_PAGE_COUNT: int = 25


class DemandFinOpsBand(StrEnum):
    """Operational spend band for Demand-side quoting (`Wall 4` / `Q-DS-26`)."""

    NOMINAL_ALL_LANES = "NOMINAL_ALL_LANES"
    THROTTLED_85PCT_DEGRADE_P2 = "THROTTLED_85PCT_DEGRADE_P2"
    HARD_CAP_100PCT_DETERMINISTIC_ONLY = "HARD_CAP_100PCT_DETERMINISTIC_ONLY"
    SHADOW_CANARY_SUBCAP_EXHAUSTED = "SHADOW_CANARY_SUBCAP_EXHAUSTED"


class DemandTrancheLeaseStatus(StrEnum):
    """Lifecycle states of a 30s pre-call Demand FinOps micro-INR tranche lease."""

    ACTIVE_LEASED = "ACTIVE_LEASED"
    SETTLED = "SETTLED"
    RELEASED = "RELEASED"
    EXPIRED_RECLAIMED = "EXPIRED_RECLAIMED"


@dataclass(frozen=True, slots=True)
class DemandFinOpsEnvelopeSpec:
    """Tenant-scoped Demand FinOps ceilings persisted in `041` `demand_finops_envelopes`."""

    tenant_id: UUID
    monthly_demand_ceiling_micro_inr: int = DEFAULT_DEMAND_MONTHLY_CEILING_MICRO_INR
    daily_demand_soft_cap_micro_inr: int = DEFAULT_DEMAND_DAILY_SOFT_CAP_MICRO_INR
    per_quote_hard_cap_micro_inr: int = DEFAULT_DEMAND_PER_QUOTE_HARD_CAP_MICRO_INR
    shadow_canary_monthly_cap_micro_inr: int = DEFAULT_DEMAND_SHADOW_CANARY_MONTHLY_CAP_MICRO_INR
    tranche_lease_ttl_seconds: int = DEFAULT_DEMAND_TRANCHE_LEASE_TTL_SECONDS
    engineer_assist_attention_value_micro_inr: int = DEFAULT_ENGINEER_ASSIST_ATTENTION_VALUE_MICRO_INR

    def __post_init__(self) -> None:
        if any(
            isinstance(v, bool) or not isinstance(v, int)
            for v in (
                self.monthly_demand_ceiling_micro_inr,
                self.daily_demand_soft_cap_micro_inr,
                self.per_quote_hard_cap_micro_inr,
                self.shadow_canary_monthly_cap_micro_inr,
                self.tranche_lease_ttl_seconds,
                self.engineer_assist_attention_value_micro_inr,
            )
        ):
            raise ValueError("DEMAND_FINOPS_INTEGER_FIELD_REJECTS_BOOL")
        if not (0 < self.monthly_demand_ceiling_micro_inr <= MAX_WALL4_MONTHLY_CEILING_MICRO_INR):
            raise ValueError("DEMAND_MONTHLY_CEILING_EXCEEDS_WALL4")
        if not (0 < self.daily_demand_soft_cap_micro_inr <= self.monthly_demand_ceiling_micro_inr):
            raise ValueError("DEMAND_DAILY_SOFT_CAP_OUT_OF_RANGE")
        if not (0 < self.per_quote_hard_cap_micro_inr <= self.daily_demand_soft_cap_micro_inr):
            raise ValueError("DEMAND_PER_QUOTE_HARD_CAP_OUT_OF_RANGE")
        if not (0 <= self.shadow_canary_monthly_cap_micro_inr <= self.monthly_demand_ceiling_micro_inr):
            raise ValueError("DEMAND_SHADOW_CANARY_SUBCAP_OUT_OF_RANGE")
        if not (10 <= self.tranche_lease_ttl_seconds <= 120):
            raise ValueError("DEMAND_TRANCHE_TTL_OUT_OF_RANGE")
        if self.engineer_assist_attention_value_micro_inr <= 0:
            raise ValueError("ENGINEER_ASSIST_ATTENTION_VALUE_MUST_BE_POSITIVE")


@dataclass(frozen=True, slots=True)
class DemandComplexityProxyCeilingInput:
    """Non-monetary (`Wall 1` / `C-F01`) structural inputs for per-quote micro-INR ceiling."""

    functional_group_count: int
    uncached_raster_page_count: int
    has_statutory_regime: bool
    is_cross_pdf_compound_archetype: bool
    envelope: DemandFinOpsEnvelopeSpec


@dataclass(frozen=True, slots=True)
class DemandComplexityProxyCeilingVerdict:
    """Deterministic `C-F01` per-quote ceiling and Joint Wald short-circuit decision."""

    case_ceiling_micro_inr: int
    wald_solvability_passed: bool
    wald_short_circuit_zero_rupee: bool
    admitted: bool
    band: DemandFinOpsBand
    shed_p2_background_lane: bool
    remaining_case_micro_inr: int
    remaining_monthly_demand_micro_inr: int
    rejection_code: str | None


@dataclass(frozen=True, slots=True)
class DemandFinOpsTrancheRequest:
    """Pre-call reservation input for `30s` TTL tranche leasing (`INV-4.3`)."""

    lease_id: UUID
    tenant_id: UUID
    quote_case_uuid: UUID
    revision_label: str
    logical_slot_code: str
    lifecycle_cohort: str
    estimated_cost_micro_inr: int
    defect_solvability_bps: int
    case_complexity_input: DemandComplexityProxyCeilingInput

    def __post_init__(self) -> None:
        if self.tenant_id != self.case_complexity_input.envelope.tenant_id:
            raise ValueError("DEMAND_FINOPS_TRANCHE_TENANT_MISMATCH")
        if not self.revision_label.strip():
            raise ValueError("DEMAND_FINOPS_REVISION_LABEL_REQUIRED")
        if not self.logical_slot_code.strip():
            raise ValueError("DEMAND_FINOPS_LOGICAL_SLOT_CODE_REQUIRED")
        if self.lifecycle_cohort not in ("DEMAND_LIVE_QUOTE", "DEMAND_SHADOW_CANARY"):
            raise ValueError(f"INVALID_DEMAND_FINOPS_COHORT:{self.lifecycle_cohort}")
        if (
            isinstance(self.estimated_cost_micro_inr, bool)
            or not isinstance(self.estimated_cost_micro_inr, int)
            or self.estimated_cost_micro_inr < 0
        ):
            raise ValueError("ESTIMATED_COST_MICRO_INR_CANNOT_BE_NEGATIVE")
        if (
            isinstance(self.defect_solvability_bps, bool)
            or not isinstance(self.defect_solvability_bps, int)
            or not (0 <= self.defect_solvability_bps <= 10_000)
        ):
            raise ValueError("DEFECT_SOLVABILITY_BPS_OUT_OF_RANGE")


@dataclass(frozen=True, slots=True)
class DemandFinOpsTrancheReceipt:
    """Outcome of atomic pre-call `30s` tranche reservation."""

    admitted: bool
    lease_id: UUID | None
    lease_status: DemandTrancheLeaseStatus | None
    reserved_micro_inr: int
    lease_expires_at_utc: str | None
    verdict: DemandComplexityProxyCeilingVerdict


@dataclass(frozen=True, slots=True)
class DemandModelSlotBindingView:
    """Read-only 17-column projection of `v_demand_live_model_slot_bindings` (`027:48-95`/`060` exact columns)."""

    binding_id: UUID
    tenant_id: UUID
    plane_quota_pool: str
    logical_slot_code: str
    provider_vendor: str
    azure_region: str
    azure_geography: str
    deployment_sku: str
    deployment_name: str
    model_family_lineage: str
    pinned_model_version: str
    embedding_dimensions: int | None
    zdr_abuse_opt_out_enabled: bool
    tpm_quota_limit: int
    rate_card_id: str
    is_active: bool
    created_at_utc: str


__all__: tuple[str, ...] = (
    "DEFAULT_COMPLEXITY_ARCHETYPE_B_BONUS_MICRO_INR",
    "DEFAULT_COMPLEXITY_BASE_MICRO_INR",
    "DEFAULT_COMPLEXITY_PER_GROUP_MICRO_INR",
    "DEFAULT_COMPLEXITY_PER_RASTER_PAGE_MICRO_INR",
    "DEFAULT_COMPLEXITY_STATUTORY_BONUS_MICRO_INR",
    "DEFAULT_DEMAND_DAILY_SOFT_CAP_MICRO_INR",
    "DEFAULT_DEMAND_MONTHLY_CEILING_MICRO_INR",
    "DEFAULT_DEMAND_PER_QUOTE_HARD_CAP_MICRO_INR",
    "DEFAULT_DEMAND_SHADOW_CANARY_MONTHLY_CAP_MICRO_INR",
    "DEFAULT_DEMAND_TRANCHE_LEASE_TTL_SECONDS",
    "DEFAULT_ENGINEER_ASSIST_ATTENTION_VALUE_MICRO_INR",
    "DEMAND_HARD_CAP_BAND_BPS",
    "DEMAND_MICRO_INR_PER_INR",
    "DEMAND_THROTTLE_SOFT_BAND_BPS",
    "DemandComplexityProxyCeilingInput",
    "DemandComplexityProxyCeilingVerdict",
    "DemandFinOpsBand",
    "DemandFinOpsEnvelopeSpec",
    "DemandFinOpsTrancheReceipt",
    "DemandFinOpsTrancheRequest",
    "DemandModelSlotBindingView",
    "DemandTrancheLeaseStatus",
    "MAX_PROXY_GROUP_COUNT",
    "MAX_PROXY_RASTER_PAGE_COUNT",
    "MAX_WALL4_MONTHLY_CEILING_MICRO_INR",
)

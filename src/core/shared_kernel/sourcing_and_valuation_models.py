"""Ring 0 Shared Kernel Rupee-Free Sourcing, Lead-Time & v2 Valuation Hook Contracts (`Q-DS-16`, `Q-DS-17`, `Q-DS-49`).

Pure Python stdlib frozen value objects and Wall-1 guards (`0` upward imports, `0` floats, `0` `Any`, `0` math).
Enforces `P-53` `RS485`-safe `_WALL_ONE_CURRENCY_RE` admitting serial interfaces (`RS485`/`RS-485`/`RS232`/`RS422`)
while blocking currency literals (`Rs. 500`, `Rs 500`, `INR`, `₹`, `$100`).
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
import re
from uuid import UUID

from src.core.shared_kernel.lyapunov_and_attention_contracts import MAX_MACRO_REENTRY_CYCLES
from src.core.shared_kernel.primitives import AbsorbingBottomDecimal, ScopeStatus
from src.core.shared_kernel.wall1_commercial_scrubber import WALL1_FORBIDDEN_COMMERCIAL_RE


class CostDriverKind(StrEnum):
    """Canonical cost-driver taxonomy promoted from preference_tiebreaker.py:51-59."""

    INCLUDED_IN_BASE = "INCLUDED_IN_BASE"
    BASE_FAMILY_UNIT = "BASE_FAMILY_UNIT"
    PER_100MM_SPAN_RATE = "PER_100MM_SPAN_RATE"
    MATERIAL_MULTIPLIER = "MATERIAL_MULTIPLIER"
    CONNECTION_FIXED_ADDER = "CONNECTION_FIXED_ADDER"
    COMPLIANCE_OR_TEST_ADDER = "COMPLIANCE_OR_TEST_ADDER"
    SECTION_SPLIT_COUPLER_ADDER = "SECTION_SPLIT_COUPLER_ADDER"
    COMPANION_ASSEMBLY_ADDER = "COMPANION_ASSEMBLY_ADDER"


class LeadTimeTier(StrEnum):
    """Canonical Leaf C4 lead-time tier promoted from preference_tiebreaker.py:62-65 (aligned with 016 SQL)."""

    STD_2_4_WKS = "STD_2_4_WKS"
    EXT_4_6_WKS = "EXT_4_6_WKS"
    EXOTIC_8_12_WKS = "EXOTIC_8_12_WKS"


@dataclass(frozen=True, slots=True)
class PricingHookDescriptor:
    """Rupee-free symbolic v2 pricing descriptor promoted from preference_tiebreaker.py:73-89 (0 Any)."""

    sku_cost_code: str
    cost_driver_kind: CostDriverKind
    length_step_mm: int | None = None
    adder_formula_hook_id: str | None = None
    lead_time_tier: LeadTimeTier = LeadTimeTier.STD_2_4_WKS

    def to_dict(self) -> dict[str, str | int | None]:
        return {
            "sku_cost_code": self.sku_cost_code,
            "cost_driver_kind": self.cost_driver_kind.value,
            "length_step_mm": self.length_step_mm,
            "adder_formula_hook_id": self.adder_formula_hook_id,
            "lead_time_tier": self.lead_time_tier.value,
        }


@dataclass(frozen=True, slots=True)
class V2ParametricPricingKeyBundle:
    """Rupee-free symbolic key bundle promoted from preference_tiebreaker.py:93-117 (0 Any)."""

    cluster_id: str
    family_code: str
    model_code: str
    base_unit_cost_key: str
    per_100mm_rate_key: str | None
    material_multiplier_key: str
    connection_adder_keys: tuple[str, ...] = ()
    compliance_and_kit_adder_keys: tuple[str, ...] = ()
    governing_lead_time_tier: LeadTimeTier = LeadTimeTier.STD_2_4_WKS

    def to_dict(self) -> dict[str, str | list[str] | None]:
        return {
            "cluster_id": self.cluster_id,
            "family_code": self.family_code,
            "model_code": self.model_code,
            "base_unit_cost_key": self.base_unit_cost_key,
            "per_100mm_rate_key": self.per_100mm_rate_key,
            "material_multiplier_key": self.material_multiplier_key,
            "connection_adder_keys": list(self.connection_adder_keys),
            "compliance_and_kit_adder_keys": list(self.compliance_and_kit_adder_keys),
            "governing_lead_time_tier": self.governing_lead_time_tier.value,
        }


@dataclass(frozen=True, slots=True)
class FabricationCostDriverVector:
    """Rupee-free 7-field CAD cost-driver vector promoted from cad_fabrication_formulas.py:137-157 (0 Any)."""

    governing_length_mm: Decimal
    billable_step_count: int
    section_count: int
    intermediate_coupler_joints: int
    support_bracket_count: int
    glass_pad_size_code: str | None
    glass_pad_total_qty: int

    def to_dict(self) -> dict[str, str | int | None]:
        return {
            "governing_length_mm": str(self.governing_length_mm),
            "billable_step_count": self.billable_step_count,
            "section_count": self.section_count,
            "intermediate_coupler_joints": self.intermediate_coupler_joints,
            "support_bracket_count": self.support_bracket_count,
            "glass_pad_size_code": self.glass_pad_size_code,
            "glass_pad_total_qty": self.glass_pad_total_qty,
        }


# The single canonical Wall-1 pattern: it admits `RS 485` / `RS 232` / `RS 422` and also covers
# `total_price`, `GBP` and `AED`, which the private copy that used to live here did not.
_WALL_ONE_CURRENCY_RE: re.Pattern[str] = WALL1_FORBIDDEN_COMMERCIAL_RE


def _assert_wall_one_rupee_free(field_name: str, text_value: str) -> None:
    if _WALL_ONE_CURRENCY_RE.search(text_value) is not None:
        raise ValueError(f"WALL1_CURRENCY_LITERAL_FORBIDDEN_IN_{field_name.upper()}")


class SourcingChannelKind(StrEnum):
    """Canonical rupee-free technical sourcing channel classification for v_sourcing."""

    IN_HOUSE_MANUFACTURED = "IN_HOUSE_MANUFACTURED"
    BOUGHT_OUT_OEM_PARTNER = "BOUGHT_OUT_OEM_PARTNER"
    FOREIGN_OEM_RMA_SERVICE = "FOREIGN_OEM_RMA_SERVICE"
    AFTERMARKET_SPARE_PART = "AFTERMARKET_SPARE_PART"
    OUT_OF_SCOPE_REGRET = "OUT_OF_SCOPE_REGRET"


@dataclass(frozen=True, slots=True)
class SubvendorTechnicalOfferProjection:
    """Strict 1-set handoff from v_intake (ADMIT_SUBVENDOR_TECHNICAL_OFFER only; 0 currency fields)."""

    artifact_id: UUID
    subvendor_reference_code: str
    quoted_model_codes: tuple[str, ...]
    stated_delivery_weeks_min: int | None
    stated_delivery_weeks_max: int | None
    technical_notes: tuple[str, ...]

    def __post_init__(self) -> None:
        if not self.subvendor_reference_code.strip():
            raise ValueError("SUBVENDOR_REFERENCE_CODE_REQUIRED")
        if self.stated_delivery_weeks_min is not None and self.stated_delivery_weeks_min < 0:
            raise ValueError("SUBVENDOR_DELIVERY_WEEKS_NEGATIVE")
        if self.stated_delivery_weeks_max is not None and self.stated_delivery_weeks_max < 0:
            raise ValueError("SUBVENDOR_DELIVERY_WEEKS_NEGATIVE")
        if (
            self.stated_delivery_weeks_min is not None
            and self.stated_delivery_weeks_max is not None
            and self.stated_delivery_weeks_min > self.stated_delivery_weeks_max
        ):
            raise ValueError("SUBVENDOR_DELIVERY_WEEKS_INVERTED")
        for note in self.technical_notes:
            _assert_wall_one_rupee_free("subvendor_notes", note)


@dataclass(frozen=True, slots=True)
class ScheduleCollisionBacktrackDirective:
    """Bounded Loop A signal (0 <= remaining_fuel < MAX_MACRO_REENTRY_CYCLES) emitted to mediator."""

    spec_group_id: str
    buyer_max_delivery_weeks: int
    computed_min_weeks: int
    offending_slot_id: str
    offending_token: str
    remaining_fuel: int

    def __post_init__(self) -> None:
        if not (0 <= self.remaining_fuel < MAX_MACRO_REENTRY_CYCLES):
            raise ValueError("LOOP_A_REMAINING_FUEL_OUT_OF_BOUNDS")
        if self.buyer_max_delivery_weeks <= 0 or self.computed_min_weeks <= self.buyer_max_delivery_weeks:
            raise ValueError("SCHEDULE_COLLISION_REQUIRES_MIN_WEEKS_EXCEEDING_BUYER_MAX")


@dataclass(frozen=True, slots=True)
class GroupSourcingResolution:
    """Rupee-free deterministic v_sourcing resolution for one SpecGroup using promoted LeadTimeTier."""

    spec_group_id: str
    sourcing_channel: SourcingChannelKind
    governing_lead_time_tier: LeadTimeTier
    governing_min_weeks: int
    governing_max_weeks: int
    statutory_witness_adder_weeks: int
    oem_origin_iso2: str | None
    oem_cert_expiry_warning: str | None
    mandatory_barrier_codes: tuple[str, ...]
    matched_subvendor_artifact_ids: tuple[UUID, ...]
    rma_rtb_notice: str | None = None
    loop_a_directive: ScheduleCollisionBacktrackDirective | None = None
    # True when the lead time still exceeds the buyer's date and no retry is left to fix it.
    schedule_collision_unresolved: bool = False

    def __post_init__(self) -> None:
        if self.governing_min_weeks < 0 or self.governing_max_weeks < self.governing_min_weeks:
            raise ValueError("GOVERNING_LEAD_TIME_WEEKS_INVALID")
        if self.statutory_witness_adder_weeks < 0:
            raise ValueError("STATUTORY_WITNESS_ADDER_NEGATIVE")
        if self.oem_cert_expiry_warning is not None:
            _assert_wall_one_rupee_free("oem_cert_expiry_warning", self.oem_cert_expiry_warning)
        if self.rma_rtb_notice is not None:
            _assert_wall_one_rupee_free("rma_rtb_notice", self.rma_rtb_notice)
        if self.sourcing_channel is SourcingChannelKind.FOREIGN_OEM_RMA_SERVICE and (
            self.rma_rtb_notice is None or not self.rma_rtb_notice.strip()
        ):
            raise ValueError("FOREIGN_RMA_REQUIRES_RTB_NOTICE")


def _assert_wall_one_free_text(raw_value: str | None, field_name: str) -> None:
    if raw_value and _WALL_ONE_CURRENCY_RE.search(raw_value):
        raise ValueError(f"WALL1_VIOLATION:CURRENCY_LITERAL_FORBIDDEN_IN_V2_HOOK:{field_name}")


class CommercialScopeMode(StrEnum):
    """Canonical commercial scope state synchronized across Python, SQL, and TypeScript."""

    TECHNICAL_ONLY_QUOTED_SEPARATELY = "TECHNICAL_ONLY_QUOTED_SEPARATELY"
    COMMERCIAL_PRICED_ACTIVE = "COMMERCIAL_PRICED_ACTIVE"


@dataclass(frozen=True, slots=True)
class SpecGroupValuationHookInput:
    """Frozen Beat-3 per-group v_bom hook input passed to CommercialValuationPort (0 DB I/O, 0 currency)."""

    spec_group_id: str
    total_quantity: int
    pricing_key_bundle: V2ParametricPricingKeyBundle
    pricing_hook_descriptors: tuple[PricingHookDescriptor, ...]
    fabrication_cost_drivers: FabricationCostDriverVector | None
    non_coded_adder_hook_codes: tuple[str, ...]

    def __post_init__(self) -> None:
        if not self.spec_group_id.strip():
            raise ValueError("SPEC_GROUP_ID_REQUIRED")
        if self.total_quantity <= 0:
            raise ValueError("TOTAL_QUANTITY_MUST_BE_POSITIVE")


@dataclass(frozen=True, slots=True)
class RupeeFreeV2ValuationHookSnapshot:
    """Rupee-free v2 parametric pricing hook snapshot persisted alongside v1 absorbing-bottom valuation."""

    spec_group_id: str
    scope_mode: CommercialScopeMode
    unit_price_basis: AbsorbingBottomDecimal
    extended_price_basis: AbsorbingBottomDecimal
    pricing_key_bundle: V2ParametricPricingKeyBundle
    pricing_hook_descriptors: tuple[PricingHookDescriptor, ...]
    fabrication_cost_drivers: FabricationCostDriverVector | None
    non_coded_adder_hook_codes: tuple[str, ...]

    def __post_init__(self) -> None:
        if self.scope_mode is CommercialScopeMode.TECHNICAL_ONLY_QUOTED_SEPARATELY:
            if (
                not self.unit_price_basis.is_bottom
                or self.unit_price_basis.amount is not None
                or self.unit_price_basis.scope_status is not ScopeStatus.OUT_OF_SCOPE_V1_TECHNICAL_ONLY
                or not self.extended_price_basis.is_bottom
                or self.extended_price_basis.amount is not None
                or self.extended_price_basis.scope_status is not ScopeStatus.OUT_OF_SCOPE_V1_TECHNICAL_ONLY
            ):
                raise ValueError("WALL1_VIOLATION:TECHNICAL_ONLY_REQUIRES_ABSORBING_BOTTOM_NULL")
            _assert_wall_one_free_text(self.pricing_key_bundle.base_unit_cost_key, "base_unit_cost_key")
            _assert_wall_one_free_text(self.pricing_key_bundle.per_100mm_rate_key, "per_100mm_rate_key")
            _assert_wall_one_free_text(self.pricing_key_bundle.material_multiplier_key, "material_multiplier_key")
            for adder_key in self.pricing_key_bundle.connection_adder_keys:
                _assert_wall_one_free_text(adder_key, "connection_adder_keys")
            for kit_key in self.pricing_key_bundle.compliance_and_kit_adder_keys:
                _assert_wall_one_free_text(kit_key, "compliance_and_kit_adder_keys")
            for desc in self.pricing_hook_descriptors:
                _assert_wall_one_free_text(desc.sku_cost_code, "sku_cost_code")
                _assert_wall_one_free_text(desc.adder_formula_hook_id, "adder_formula_hook_id")
            if self.fabrication_cost_drivers is not None:
                _assert_wall_one_free_text(
                    self.fabrication_cost_drivers.glass_pad_size_code,
                    "glass_pad_size_code",
                )
            for hook_code in self.non_coded_adder_hook_codes:
                _assert_wall_one_free_text(hook_code, "non_coded_adder_hook_codes")


__all__: tuple[str, ...] = (
    "CommercialScopeMode",
    "CostDriverKind",
    "FabricationCostDriverVector",
    "GroupSourcingResolution",
    "LeadTimeTier",
    "PricingHookDescriptor",
    "RupeeFreeV2ValuationHookSnapshot",
    "ScheduleCollisionBacktrackDirective",
    "SourcingChannelKind",
    "SpecGroupValuationHookInput",
    "SubvendorTechnicalOfferProjection",
    "V2ParametricPricingKeyBundle",
)

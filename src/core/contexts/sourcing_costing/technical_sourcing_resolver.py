"""Ring 2 Bounded Context: Rupee-Free Technical Sourcing & Lead-Time Lattice Resolver (`Q-DS-16`).

Pure Layer 3 symbolic resolver (`0` I/O, `0` `ports` imports, `0` lateral `contexts/*` imports,
`0` floats, `0` `Any`, `0` currency values under Wall 1, `0` tenant/OEM nouns).
"""

from __future__ import annotations

from types import MappingProxyType

from src.core.shared_kernel.compliance_precedence_contracts import CertificateValidityStatus
from src.core.shared_kernel.lyapunov_and_attention_contracts import MAX_MACRO_REENTRY_CYCLES
from src.core.shared_kernel.scope_routing_models import LineScopeDisposition
from src.core.shared_kernel.sourcing_and_valuation_models import (
    GroupSourcingResolution,
    LeadTimeTier,
    ScheduleCollisionBacktrackDirective,
    SourcingChannelKind,
    SubvendorTechnicalOfferProjection,
)

LEAD_TIME_TIER_WEEKS: MappingProxyType[LeadTimeTier, tuple[int, int]] = MappingProxyType(
    {
        LeadTimeTier.STD_2_4_WKS: (2, 4),
        LeadTimeTier.EXT_4_6_WKS: (4, 6),
        LeadTimeTier.EXOTIC_8_12_WKS: (8, 12),
    }
)

LEAD_TIME_TIER_RANK: MappingProxyType[LeadTimeTier, int] = MappingProxyType(
    {
        LeadTimeTier.STD_2_4_WKS: 1,
        LeadTimeTier.EXT_4_6_WKS: 2,
        LeadTimeTier.EXOTIC_8_12_WKS: 3,
    }
)

STATUTORY_WITNESS_ADDER_WEEKS: int = 2

_DISPOSITION_TO_CHANNEL: MappingProxyType[LineScopeDisposition, SourcingChannelKind] = MappingProxyType(
    {
        LineScopeDisposition.IN_HOUSE_CATALOG: SourcingChannelKind.IN_HOUSE_MANUFACTURED,
        LineScopeDisposition.BOUGHT_OUT_VENDOR_RFQ: SourcingChannelKind.BOUGHT_OUT_OEM_PARTNER,
        LineScopeDisposition.FOREIGN_RMA_REPAIR: SourcingChannelKind.FOREIGN_OEM_RMA_SERVICE,
        LineScopeDisposition.AFTERMARKET_SPARES: SourcingChannelKind.AFTERMARKET_SPARE_PART,
        LineScopeDisposition.OUT_OF_SCOPE_REGRET: SourcingChannelKind.OUT_OF_SCOPE_REGRET,
    }
)

_DEFAULT_FOREIGN_RMA_RTB_NOTICE: str = (
    "Return-to-base foreign repair service: 90-day workmanship warranty limited to "
    "repaired or replaced sub-assemblies; export and re-import customs transit included in lead time."
)

_WARNING_CERT_STATUSES: frozenset[CertificateValidityStatus] = frozenset(
    {
        CertificateValidityStatus.AMBER_EXPIRING_SOON,
        CertificateValidityStatus.RED_EXPIRES_BEFORE_QUOTE_VALIDITY,
        CertificateValidityStatus.RED_EXPIRED_OR_MISSING,
    }
)


def _require_strict_int_range(field_name: str, value: int, lo: int, hi: int | None = None) -> None:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"STRICT_INT_REQUIRED:{field_name}")
    if value < lo or (hi is not None and value > hi):
        raise ValueError(f"INT_OUT_OF_RANGE:{field_name}={value}")


class TechnicalSourcingAndLeadTimeResolver:
    """Deterministic sole-logic evaluator for `v_sourcing` lead-time lattice and bounded Loop A."""

    @staticmethod
    def resolve_group_sourcing(
        *,
        spec_group_id: str,
        scope_disposition: LineScopeDisposition,
        material_lead_time_tier: LeadTimeTier = LeadTimeTier.STD_2_4_WKS,
        slot_lead_time_tiers: tuple[LeadTimeTier, ...] = (),
        oem_lead_time_tier: LeadTimeTier | None = None,
        requires_statutory_witness: bool = False,
        statutory_witness_adder_weeks: int = STATUTORY_WITNESS_ADDER_WEEKS,
        oem_origin_iso2: str | None = None,
        oem_cert_status: CertificateValidityStatus | None = None,
        oem_cert_days_remaining: int | None = None,
        mandatory_barrier_codes: tuple[str, ...] = (),
        subvendor_offers: tuple[SubvendorTechnicalOfferProjection, ...] = (),
        buyer_max_delivery_weeks: int | None = None,
        offending_slot_id: str = "wetted_material",
        offending_token: str = "EXOTIC_EXECUTION",
        loop_a_fuel_remaining: int = MAX_MACRO_REENTRY_CYCLES,
        rma_rtb_notice_override: str | None = None,
    ) -> GroupSourcingResolution:
        """Compute deterministic rupee-free sourcing channel, max-lattice lead time, and Loop A signal."""
        if not spec_group_id.strip():
            raise ValueError("SPEC_GROUP_ID_REQUIRED")
        _require_strict_int_range("statutory_witness_adder_weeks", statutory_witness_adder_weeks, 0)
        _require_strict_int_range("loop_a_fuel_remaining", loop_a_fuel_remaining, 0, MAX_MACRO_REENTRY_CYCLES)
        if buyer_max_delivery_weeks is not None:
            _require_strict_int_range("buyer_max_delivery_weeks", buyer_max_delivery_weeks, 1)
        if oem_cert_days_remaining is not None and (
            isinstance(oem_cert_days_remaining, bool) or not isinstance(oem_cert_days_remaining, int)
        ):
            raise ValueError("STRICT_INT_REQUIRED:oem_cert_days_remaining")

        sourcing_channel = _DISPOSITION_TO_CHANNEL[scope_disposition]

        candidate_tiers: list[LeadTimeTier] = [material_lead_time_tier, *slot_lead_time_tiers]
        if oem_lead_time_tier is not None:
            candidate_tiers.append(oem_lead_time_tier)
        if scope_disposition is LineScopeDisposition.FOREIGN_RMA_REPAIR:
            candidate_tiers.append(LeadTimeTier.EXOTIC_8_12_WKS)

        governing_tier = max(candidate_tiers, key=lambda tier: LEAD_TIME_TIER_RANK[tier])

        if scope_disposition is LineScopeDisposition.OUT_OF_SCOPE_REGRET:
            applied_witness_adder = 0
            governing_min_weeks = 0
            governing_max_weeks = 0
        else:
            base_min, base_max = LEAD_TIME_TIER_WEEKS[governing_tier]
            subvendor_mins = [
                offer.stated_delivery_weeks_min
                for offer in subvendor_offers
                if offer.stated_delivery_weeks_min is not None
            ]
            subvendor_maxs = [
                offer.stated_delivery_weeks_max
                for offer in subvendor_offers
                if offer.stated_delivery_weeks_max is not None
            ]
            eff_min = max([base_min, *subvendor_mins])
            eff_max = max([base_max, eff_min, *subvendor_maxs])
            applied_witness_adder = statutory_witness_adder_weeks if requires_statutory_witness else 0
            governing_min_weeks = eff_min + applied_witness_adder
            governing_max_weeks = eff_max + applied_witness_adder

        cert_warning: str | None = None
        if oem_cert_status is not None and oem_cert_status in _WARNING_CERT_STATUSES:
            if oem_cert_days_remaining is not None:
                cert_warning = f"OEM_CERT_{oem_cert_status.value}:days_remaining={oem_cert_days_remaining}"
            else:
                cert_warning = f"OEM_CERT_{oem_cert_status.value}"

        rma_notice: str | None = rma_rtb_notice_override
        if scope_disposition is LineScopeDisposition.FOREIGN_RMA_REPAIR and (
            rma_notice is None or not rma_notice.strip()
        ):
            rma_notice = _DEFAULT_FOREIGN_RMA_RTB_NOTICE

        loop_a_directive: ScheduleCollisionBacktrackDirective | None = None
        schedule_collides = (
            scope_disposition is not LineScopeDisposition.OUT_OF_SCOPE_REGRET
            and buyer_max_delivery_weeks is not None
            and governing_min_weeks > buyer_max_delivery_weeks
        )
        if schedule_collides and loop_a_fuel_remaining > 0:
            loop_a_directive = ScheduleCollisionBacktrackDirective(
                spec_group_id=spec_group_id,
                buyer_max_delivery_weeks=buyer_max_delivery_weeks,
                computed_min_weeks=governing_min_weeks,
                offending_slot_id=offending_slot_id,
                offending_token=offending_token,
                remaining_fuel=loop_a_fuel_remaining - 1,
            )

        normalized_origin = oem_origin_iso2.strip().upper() if oem_origin_iso2 and oem_origin_iso2.strip() else None

        return GroupSourcingResolution(
            spec_group_id=spec_group_id,
            sourcing_channel=sourcing_channel,
            governing_lead_time_tier=governing_tier,
            governing_min_weeks=governing_min_weeks,
            governing_max_weeks=governing_max_weeks,
            statutory_witness_adder_weeks=applied_witness_adder,
            oem_origin_iso2=normalized_origin,
            oem_cert_expiry_warning=cert_warning,
            mandatory_barrier_codes=tuple(sorted(set(mandatory_barrier_codes))),
            matched_subvendor_artifact_ids=tuple(offer.artifact_id for offer in subvendor_offers),
            schedule_collision_unresolved=bool(schedule_collides and loop_a_directive is None),
            rma_rtb_notice=rma_notice,
            loop_a_directive=loop_a_directive,
        )


__all__: tuple[str, ...] = (
    "LEAD_TIME_TIER_RANK",
    "LEAD_TIME_TIER_WEEKS",
    "STATUTORY_WITNESS_ADDER_WEEKS",
    "TechnicalSourcingAndLeadTimeResolver",
)

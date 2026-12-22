"""Ring 0 Shared Kernel Two-Tier Schedule Quotient, Lineage & Verbal Assertion Contracts (`Q-DS-08`).

Pure Python stdlib frozen value objects and enums (`0` upward imports, `0` floats, `0` `Any`, `0` math).
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from types import MappingProxyType
from uuid import UUID

from src.core.shared_kernel.compliance_precedence_contracts import AuthorityTier
from src.core.shared_kernel.primitives import LexoRank, TenantId
from src.core.shared_kernel.scope_routing_models import (
    LineScopeDisposition,
    OptionSelectionMode,
)


class QuantityUnitKind(StrEnum):
    DISCRETE_INTEGER_COUNT = "DISCRETE_INTEGER_COUNT"
    CONTINUOUS_DECIMAL_MEASURE = "CONTINUOUS_DECIMAL_MEASURE"


class CrossEnquiryRelationshipKind(StrEnum):
    SUPERSEDES_PRIOR_ENQUIRY = "SUPERSEDES_PRIOR_ENQUIRY"
    REPEAT_ORDER_REF = "REPEAT_ORDER_REF"
    DERIVED_FROM_PRIOR_QUOTE = "DERIVED_FROM_PRIOR_QUOTE"


class VerbalAssertionStatus(StrEnum):
    UNVERIFIED_VERBAL_AMBER = "UNVERIFIED_VERBAL_AMBER"
    ENGINEER_CONFIRMED_PRE_PO = "ENGINEER_CONFIRMED_PRE_PO"
    BUYER_WRITTEN_T1_CONFIRMED = "BUYER_WRITTEN_T1_CONFIRMED"
    REJECTED_SUPERSEDED = "REJECTED_SUPERSEDED"


@dataclass(frozen=True, slots=True)
class OperatingEnvironmentEnvelope:
    medium_canonical_id: str | None
    phase_regime: str | None
    operating_temp_min_c: Decimal | None
    operating_temp_max_c: Decimal | None
    operating_pressure_min_bar_g: Decimal | None
    operating_pressure_max_bar_g: Decimal | None
    specific_gravity_min: Decimal | None
    specific_gravity_max: Decimal | None


@dataclass(frozen=True, slots=True)
class HazardousAreaEnvelope:
    zone_code: str | None
    gas_group_code: str | None
    temp_class_code: str | None
    protection_concept_code: str | None


@dataclass(frozen=True, slots=True)
class NormalizedRequirementLine:
    line_uuid: UUID
    lexo_rank: LexoRank
    raw_tag_label: str
    expanded_from_parent_line_uuid: UUID | None
    quantity: Decimal
    quantity_unit_kind: QuantityUnitKind
    unit_of_measure: str
    quantity_derivation_expr: str | None
    option_group_id: str | None
    option_selection_mode: OptionSelectionMode
    functional_group_id: str
    scope_disposition: LineScopeDisposition
    source_span_ids: tuple[str, ...]

    def __post_init__(self) -> None:
        if self.quantity <= Decimal("0"):
            raise ValueError("NormalizedRequirementLine.quantity must be strictly positive.")
        if (
            self.quantity_unit_kind == QuantityUnitKind.DISCRETE_INTEGER_COUNT
            and self.quantity != self.quantity.to_integral_value()
        ):
            raise ValueError("Discrete count UOM requires an exact integer Decimal quantity.")


@dataclass(frozen=True, slots=True)
class FunctionalEngineeringGroup:
    group_id: str
    equipment_or_tank_ref: str
    inherited_fluid_envelope: OperatingEnvironmentEnvelope
    inherited_ex_envelope: HazardousAreaEnvelope
    member_line_uuids: tuple[UUID, ...]


@dataclass(frozen=True, slots=True)
class PhysicalSubCluster:
    """SC-m.p physical equivalence class — strictly C-11 stripped (0 qty/tag/lexo_rank/price)."""

    sub_cluster_id: str
    parent_deontic_cluster_id: str
    deontic_equivalence_hash: str
    physical_equivalence_hash: str
    family_candidate_code: str | None
    operating_envelope: OperatingEnvironmentEnvelope
    hazardous_envelope: HazardousAreaEnvelope
    quantized_dims_mm: tuple[tuple[str, Decimal], ...]
    splice_section_count: int
    flange_and_moc_signature: str
    qap_modifier_codes: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class DeonticReviewCluster:
    """SC-m review cluster consolidating SC-m.p children sharing identical deontic/missing-fact state."""

    deontic_cluster_id: str
    deontic_equivalence_hash: str
    functional_group_id: str
    child_sub_cluster_ids: tuple[str, ...]
    unresolved_missing_fact_codes: tuple[str, ...]
    authority_conflict_ids: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class ReverseFanOutBinding:
    """Deeply immutable SC-m.p -> member buyer line_uuids bijection entry (0 mutable dict)."""

    sub_cluster_id: str
    member_line_uuids: tuple[UUID, ...]


@dataclass(frozen=True, slots=True)
class TriOrganSeverabilityVerdict:
    """Station 3 Law WS-2 conjunction (Bind-Once Ubiquitous fields — 0 meta-coordinate names)."""

    physical_topology_disjoint: bool
    deontic_partial_bid_permitted: bool
    lot_pool_and_commercial_severable: bool
    blocking_reason_codes: tuple[str, ...]

    @property
    def split_lot_fast_track_authorized(self) -> bool:
        return (
            self.physical_topology_disjoint
            and self.deontic_partial_bid_permitted
            and self.lot_pool_and_commercial_severable
        )


@dataclass(frozen=True, slots=True)
class TwoTierQuotientPlan:
    physical_subclusters: tuple[PhysicalSubCluster, ...]
    deontic_clusters: tuple[DeonticReviewCluster, ...]
    reverse_fan_out_bindings: tuple[ReverseFanOutBinding, ...]
    lot_severability: TriOrganSeverabilityVerdict

    def reverse_fan_out_mapping(self) -> MappingProxyType[str, tuple[UUID, ...]]:
        return MappingProxyType({b.sub_cluster_id: b.member_line_uuids for b in self.reverse_fan_out_bindings})


@dataclass(frozen=True, slots=True)
class CrossEnquiryLineageRef:
    tenant_id: TenantId
    partner_profile_id: UUID | None
    prior_enquiry_ref: str
    prior_revision_tag: str | None
    relationship_kind: CrossEnquiryRelationshipKind
    source_citation_id: str


@dataclass(frozen=True, slots=True)
class VerbalSalesAssertionReceipt:
    assertion_id: UUID
    asserted_field: str
    asserted_value: str
    speaker_or_email_ref: str
    status: VerbalAssertionStatus = VerbalAssertionStatus.UNVERIFIED_VERBAL_AMBER
    promoted_authority_tier: AuthorityTier | None = None
    verified_by_principal_oid: UUID | None = None
    requires_offer_disclosure: bool = True


__all__: tuple[str, ...] = (
    "CrossEnquiryLineageRef",
    "CrossEnquiryRelationshipKind",
    "DeonticReviewCluster",
    "FunctionalEngineeringGroup",
    "HazardousAreaEnvelope",
    "NormalizedRequirementLine",
    "OperatingEnvironmentEnvelope",
    "PhysicalSubCluster",
    "QuantityUnitKind",
    "ReverseFanOutBinding",
    "TriOrganSeverabilityVerdict",
    "TwoTierQuotientPlan",
    "VerbalAssertionStatus",
    "VerbalSalesAssertionReceipt",
)

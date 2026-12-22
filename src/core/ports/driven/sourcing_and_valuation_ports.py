"""Ring 3A Driven Ports for Rupee-Free Technical Sourcing & Commercial Valuation Firewall (`Q-DS-16`, `Q-DS-17`).

Pure Python 3.12 Protocols (`0` external SDKs, `0` floats, `0` `Any`, `0` mutable fields).
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable
from uuid import UUID

from src.core.contexts.commercial_pricing.aggregates import CommercialPricingAggregate
from src.core.contexts.sourcing_costing.aggregates import VendorSourcingAggregate
from src.core.shared_kernel.primitives import JsonObject
from src.core.shared_kernel.sourcing_and_valuation_models import (
    GroupSourcingResolution,
    RupeeFreeV2ValuationHookSnapshot,
    SpecGroupValuationHookInput,
    SubvendorTechnicalOfferProjection,
)
from src.core.systems.specification_compliance_engine import SchedulePreservingSpecCluster


@runtime_checkable
class VendorSourcingPort(Protocol):
    """Driven Port (v_sourcing sole writer): Stage 1-2 PostgresTechnicalSourcingAdapter; Stage 3-4 live AVL RFQ."""

    async def resolve_technical_sourcing_async(
        self,
        *,
        tenant_id: UUID,
        quote_case_uuid: UUID,
        revision_label: str,
        v_bom_basis: int,
        subvendor_offers: tuple[SubvendorTechnicalOfferProjection, ...],
        loop_a_fuel_remaining: int,
    ) -> tuple[VendorSourcingAggregate, tuple[GroupSourcingResolution, ...]]: ...


@runtime_checkable
class CommercialValuationPort(Protocol):
    """Driven Port (v_pricing sole writer): v1 Wall-1 firewall; v2 swappable envelope valuation engine."""

    async def evaluate_commercial_scope_async(
        self,
        *,
        tenant_id: UUID,
        quote_case_uuid: UUID,
        canonical_case_id: str,
        revision_label: str,
        v_pricing: int,
        v_bom_basis: int,
        v_sourcing_basis: int,
        group_inputs: tuple[SpecGroupValuationHookInput, ...],
    ) -> tuple[CommercialPricingAggregate, tuple[RupeeFreeV2ValuationHookSnapshot, ...]]: ...


@runtime_checkable
class CommercialDossierBuilderPort(Protocol):
    """Driven Port building 5-Stage Commercial Waterfall & Partial PO Severability dossiers (`BUG-21`)."""

    def build_full_commercial_dossier_json(
        self,
        *,
        canonical_case_id: str,
        clusters: tuple[SchedulePreservingSpecCluster, ...],
    ) -> JsonObject: ...


__all__: tuple[str, ...] = (
    "CommercialDossierBuilderPort",
    "CommercialValuationPort",
    "VendorSourcingPort",
)

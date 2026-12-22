"""Driven Adapter: Wall-1 Absorbing-Bottom Commercial Valuation Firewall (`INV-5.1`).

Implements `CommercialValuationPort` (`v_pricing` sole writer), guaranteeing that v1
technical-only quotes stamp `ScopeStatus.OUT_OF_SCOPE_V1_TECHNICAL_ONLY` and
`AbsorbingBottomDecimal.bottom_out_of_scope_v1()` (`NULL != Decimal('0.0000')`) while
emitting rupee-free `RupeeFreeV2ValuationHookSnapshot` records for every SpecGroup.
"""

from __future__ import annotations

from collections.abc import Mapping
import json
from pathlib import Path
from uuid import UUID

from src.adapters.driven.cartridge_store.catalog_cartridge_adapter import (
    discover_active_cartridge_dir,
)
from src.core.contexts.commercial_pricing.aggregates import CommercialPricingAggregate
from src.core.ports.driven.sourcing_and_valuation_ports import CommercialValuationPort
from src.core.shared_kernel.primitives import AbsorbingBottomDecimal, ScopeStatus
from src.core.shared_kernel.sourcing_and_valuation_models import (
    CommercialScopeMode,
    RupeeFreeV2ValuationHookSnapshot,
    SpecGroupValuationHookInput,
)


class DeferredCommercialScopeAdapter(CommercialValuationPort):
    """Single-mode Wall-1 Absorbing-Bottom Commercial Valuation Adapter (`v_pricing` sole writer)."""

    def __init__(
        self,
        cartridge_dir: Path | None = None,
        *,
        runtime_policies: Mapping[str, object] | None = None,
    ) -> None:
        pol_data: dict[str, object] = {}
        if runtime_policies is not None:
            pol_data = dict(runtime_policies)
        elif cartridge_dir is not None:
            c_dir = discover_active_cartridge_dir(cartridge_dir)
            pol_path = c_dir / "runtime_policies.json"
            if pol_path.is_file():
                raw_doc = json.loads(pol_path.read_text(encoding="utf-8"))
                if isinstance(raw_doc, Mapping):
                    pol_data = dict(raw_doc)
        raw_comm = pol_data.get("commercial_v1_policy")
        comm_pol: dict[str, object] = dict(raw_comm) if isinstance(raw_comm, Mapping) else {}
        self._delivery_weeks_note = str(comm_pol.get("standard_delivery_weeks_note", ""))
        self._delivery_term_note = str(comm_pol.get("delivery_term_note", ""))
        self._inspection_note = str(comm_pol.get("inspection_note", ""))
        self._documentation_note = str(comm_pol.get("documentation_note", ""))
        self._validity_note = str(comm_pol.get("validity_note", ""))
        self._warranty_note = str(comm_pol.get("warranty_note", ""))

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
    ) -> tuple[CommercialPricingAggregate, tuple[RupeeFreeV2ValuationHookSnapshot, ...]]:
        """Emit Wall-1 Absorbing-Bottom valuation aggregate and rupee-free v2 hook snapshots."""
        if tenant_id is None:
            raise PermissionError("TENANT_ID_REQUIRED_FOR_VALUATION")
        for field_name, field_val in (
            ("v_pricing", v_pricing),
            ("v_bom_basis", v_bom_basis),
            ("v_sourcing_basis", v_sourcing_basis),
        ):
            if not isinstance(field_val, int) or isinstance(field_val, bool) or field_val < 0:
                raise ValueError(f"{field_name} must be strict non-negative int")

        bottom = AbsorbingBottomDecimal.bottom_out_of_scope_v1()
        snapshots: list[RupeeFreeV2ValuationHookSnapshot] = []
        for grp in group_inputs:
            snapshots.append(
                RupeeFreeV2ValuationHookSnapshot(
                    spec_group_id=grp.spec_group_id,
                    scope_mode=CommercialScopeMode.TECHNICAL_ONLY_QUOTED_SEPARATELY,
                    unit_price_basis=bottom,
                    extended_price_basis=bottom,
                    pricing_key_bundle=grp.pricing_key_bundle,
                    pricing_hook_descriptors=grp.pricing_hook_descriptors,
                    fabrication_cost_drivers=grp.fabrication_cost_drivers,
                    non_coded_adder_hook_codes=grp.non_coded_adder_hook_codes,
                )
            )

        pricing_aggregate = CommercialPricingAggregate(
            canonical_case_id=canonical_case_id,
            v_pricing=v_pricing,
            v_bom_basis=v_bom_basis,
            v_sourcing_basis=v_sourcing_basis,
            scope_status=ScopeStatus.OUT_OF_SCOPE_V1_TECHNICAL_ONLY,
            line_valuations=(),
            total_net_amount=bottom,
        )
        return pricing_aggregate, tuple(snapshots)


__all__ = ["DeferredCommercialScopeAdapter"]

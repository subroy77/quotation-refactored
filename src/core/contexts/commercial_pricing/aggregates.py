"""Ring 2 Bounded Context: Commercial Pricing & Valuation (`src/core/contexts/commercial_pricing/aggregates.py`).

Single writer of `v_pricing` in `CompositeVersionVector` (`INV-2.4`).
"""

from __future__ import annotations

from dataclasses import dataclass, field

from src.core.shared_kernel.primitives import AbsorbingBottomDecimal, ScopeStatus
from src.core.shared_kernel.sourcing_and_valuation_models import (
    CommercialScopeMode,
    RupeeFreeV2ValuationHookSnapshot,
)
from src.core.systems.commercial_valuation_engine import ValuationLineSummary
from src.core.systems.quote_state_projections import PricingStateProjection


@dataclass(frozen=True, slots=True)
class CommercialPricingAggregate(PricingStateProjection):
    """Quantitative Valuation & Pricing Aggregate Root — Single writer of `v_pricing`."""

    canonical_case_id: str
    v_pricing: int
    v_bom_basis: int
    v_sourcing_basis: int
    scope_status: ScopeStatus = ScopeStatus.OUT_OF_SCOPE_V1_TECHNICAL_ONLY
    line_valuations: tuple[ValuationLineSummary, ...] = ()
    total_net_amount: AbsorbingBottomDecimal = field(
        default_factory=AbsorbingBottomDecimal.bottom_out_of_scope_v1
    )
    commercial_scope_mode: CommercialScopeMode = (
        CommercialScopeMode.TECHNICAL_ONLY_QUOTED_SEPARATELY
    )
    v2_hook_snapshots: tuple[RupeeFreeV2ValuationHookSnapshot, ...] = ()

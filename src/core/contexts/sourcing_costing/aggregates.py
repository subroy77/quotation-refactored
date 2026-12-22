"""Ring 2 Bounded Context: Vendor Sourcing & Lead-Time (`src/core/contexts/sourcing_costing/aggregates.py`).

Single writer of `v_sourcing` in `CompositeVersionVector` (`INV-2.4`).
"""

from __future__ import annotations

from dataclasses import dataclass

from src.core.shared_kernel.primitives import ScopeStatus
from src.core.shared_kernel.sourcing_and_valuation_models import GroupSourcingResolution
from src.core.systems.quote_state_projections import SourcingStateProjection


@dataclass(frozen=True, slots=True)
class VendorSourcingAggregate(SourcingStateProjection):
    """Vendor Sourcing & Lead-Time Aggregate Root — Single writer of `v_sourcing`."""

    canonical_case_id: str
    v_sourcing: int
    v_bom_basis: int
    scope_status: ScopeStatus = ScopeStatus.OUT_OF_SCOPE_V1_TECHNICAL_ONLY
    standard_delivery_weeks_note: str = ""
    group_resolutions: tuple[GroupSourcingResolution, ...] = ()

"""Ring 2 Bounded Context: Commercial Terms & Technical Warranty Risk (`src/core/contexts/commercial_terms_risk/aggregates.py`).

Single writer of `v_terms` in `CompositeVersionVector` (`INV-2.4`).
"""

from __future__ import annotations

from dataclasses import dataclass

from src.core.shared_kernel.compliance_precedence_contracts import (
    CommercialHandoffClausePointer,
)
from src.core.shared_kernel.primitives import ScopeStatus
from src.core.shared_kernel.proposal_release_contracts import (
    TaxRegimeDetermination,
    WarrantyClauseSelection,
)
from src.core.systems.quote_state_projections import CommercialTermsProjection


@dataclass(frozen=True, slots=True)
class CommercialTermsRiskAggregate(CommercialTermsProjection):
    """Commercial Terms & Technical Warranty Frame Aggregate Root — Single writer of `v_terms`."""

    canonical_case_id: str
    v_terms: int
    v_compliance_basis: int
    v_pricing_basis: int
    commercial_scope_status: ScopeStatus = ScopeStatus.OUT_OF_SCOPE_V1_TECHNICAL_ONLY
    delivery_term_note: str = ""
    inspection_note: str = ""
    documentation_note: str = ""
    validity_note: str = ""
    warranty_note: str = ""
    handoff_clause_pointers: tuple[CommercialHandoffClausePointer, ...] = ()
    warranty_selections: tuple[WarrantyClauseSelection, ...] = ()
    tax_regime: TaxRegimeDetermination | None = None
    suppress_local_agent_footer: bool = False


CommercialTermsAggregate = CommercialTermsRiskAggregate

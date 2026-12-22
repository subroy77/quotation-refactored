"""Ring 1 Nominal Quote Sub-Aggregate Read Projections (`src/core/systems/quote_state_projections.py`).

Pure Python 3.12 nominal empty-slot base classes (`0` `Protocol` outside `src/core/ports/`,
`0` floats, `0` `Any`, `0` cross-context sibling imports). Inherited by the 6 Ring-2 Demand
Bounded Context Aggregate Roots and referenced by `WholeQuoteAggregateState` (`proposal_closure`).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from src.core.shared_kernel.primitives import (
        AbsorbingBottomDecimal,
        EvalSplitPartition,
        ScopeStatus,
    )
    from src.core.systems.commercial_valuation_engine import ValuationLineSummary
    from src.core.systems.specification_compliance_engine import (
        DeonticComplianceVerdict,
        SchedulePreservingSpecCluster,
    )


class IntakeStateProjection:
    """Read projection contract over `EnquiryIntakeAggregate` (`0` sibling-context import)."""

    __slots__ = ()

    if TYPE_CHECKING:
        canonical_case_id: str
        tenant_id: str
        pinned_cartridge_sha256: str
        eval_partition: EvalSplitPartition
        active_revision_label: str
        v_intake: int
        admitted_artifacts: tuple[object, ...]
        quarantined_artifacts: tuple[object, ...]
        active_spans: tuple[object, ...]
        buyer_name: str
        enquiry_reference: str
        enquiry_date_str: str
        security_quarantine_notes: tuple[str, ...]


class ComplianceStateProjection:
    """Read projection contract over `RequirementsComplianceAggregate` (`0` sibling-context import)."""

    __slots__ = ()

    if TYPE_CHECKING:
        canonical_case_id: str
        v_compliance: int
        v_intake_basis: int
        verdicts: tuple[DeonticComplianceVerdict, ...]
        deferred_commercial_clauses_count: int
        requires_buyer_rfi: bool


class TechnicalConfigurationProjection:
    """Read projection contract over `TechnicalConfigurationAggregate` (`0` sibling-context import)."""

    __slots__ = ()

    if TYPE_CHECKING:
        canonical_case_id: str
        v_bom: int
        v_intake_basis: int
        v_compliance_basis: int
        spec_clusters: tuple[SchedulePreservingSpecCluster, ...]

        @property
        def all_clusters_safe(self) -> bool: ...


class SourcingStateProjection:
    """Read projection contract over `VendorSourcingAggregate` (`0` sibling-context import)."""

    __slots__ = ()

    if TYPE_CHECKING:
        canonical_case_id: str
        v_sourcing: int
        v_bom_basis: int
        scope_status: ScopeStatus
        standard_delivery_weeks_note: str


class PricingStateProjection:
    """Read projection contract over `CommercialPricingAggregate` (`0` sibling-context import)."""

    __slots__ = ()

    if TYPE_CHECKING:
        canonical_case_id: str
        v_pricing: int
        v_bom_basis: int
        v_sourcing_basis: int
        scope_status: ScopeStatus
        line_valuations: tuple[ValuationLineSummary, ...]
        total_net_amount: AbsorbingBottomDecimal


class CommercialTermsProjection:
    """Read projection contract over `CommercialTermsRiskAggregate` (`0` sibling-context import)."""

    __slots__ = ()

    if TYPE_CHECKING:
        canonical_case_id: str
        v_terms: int
        v_compliance_basis: int
        v_pricing_basis: int
        commercial_scope_status: ScopeStatus
        delivery_term_note: str
        inspection_note: str
        documentation_note: str
        validity_note: str
        warranty_note: str


__all__: tuple[str, ...] = (
    "CommercialTermsProjection",
    "ComplianceStateProjection",
    "IntakeStateProjection",
    "PricingStateProjection",
    "SourcingStateProjection",
    "TechnicalConfigurationProjection",
)

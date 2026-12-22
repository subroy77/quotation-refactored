"""Ring 2 Bounded Context: Requirements & Deontic Compliance (`src/core/contexts/requirements_compliance/aggregates.py`).

Single writer of `v_compliance` in `CompositeVersionVector` (`INV-2.4`).
"""

from __future__ import annotations

from dataclasses import dataclass

from src.core.contexts.requirements_compliance.deontic_compliance_guards import (
    DeonticComplianceEvaluationResult,
)
from src.core.shared_kernel.compliance_precedence_contracts import (
    AuthoritySupersessionReceipt,
    CasePartyGraph,
    PrecedenceConflictAssistCard,
)
from src.core.systems.quote_state_projections import ComplianceStateProjection
from src.core.systems.specification_compliance_engine import DeonticComplianceVerdict


@dataclass(frozen=True, slots=True)
class RequirementsComplianceAggregate(ComplianceStateProjection):
    """Requirements & Deontic Spec-Compliance Aggregate Root — Single writer of `v_compliance`."""

    canonical_case_id: str
    v_compliance: int
    v_intake_basis: int
    verdicts: tuple[DeonticComplianceVerdict, ...]
    deferred_commercial_clauses_count: int = 0
    requires_buyer_rfi: bool = False
    party_graph: CasePartyGraph | None = None
    supersession_receipts: tuple[AuthoritySupersessionReceipt, ...] = ()
    conflict_cards: tuple[PrecedenceConflictAssistCard, ...] = ()
    evaluation_result: DeonticComplianceEvaluationResult | None = None


SpecificationComplianceAggregate = RequirementsComplianceAggregate

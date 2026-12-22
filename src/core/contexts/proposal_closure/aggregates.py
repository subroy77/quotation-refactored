"""Ring 2 Bounded Context: Proposal Closure & Document Projection (`src/core/contexts/proposal_closure/aggregates.py`).

Single writer of `v_proposal` in `CompositeVersionVector` (`INV-2.4`) and owner of the
turn-level `WholeQuoteAggregateState` projection (`0` cross-context sibling imports via structural Protocols).
"""

from __future__ import annotations

from dataclasses import dataclass

from src.core.shared_kernel.primitives import (
    CompositeVersionVector,
    RatifiedConditionalHold,
    TrafficLightAttention,
)
from src.core.shared_kernel.proposal_release_contracts import (
    BilateralDeviationEntry,
    PreIssuanceReleaseGateReport,
)
from src.core.systems.quotation_lifecycle_engine import LifecycleStage
from src.core.systems.quote_state_projections import (
    CommercialTermsProjection as CommercialTermsProjection,
    ComplianceStateProjection as ComplianceStateProjection,
    IntakeStateProjection as IntakeStateProjection,
    PricingStateProjection as PricingStateProjection,
    SourcingStateProjection as SourcingStateProjection,
    TechnicalConfigurationProjection as TechnicalConfigurationProjection,
)


@dataclass(frozen=True, slots=True)
class RenderedArtifactBundle:
    """Read-only Proposal Closure rendered native files (`.docx`, `.pdf`, `.xlsx`)."""

    snapshot_id: str
    docx_blob_uri: str
    pdf_offer_and_datasheets_uri: str
    xlsx_schedule_and_cq_uri: str
    bundle_sha256: str


@dataclass(frozen=True, slots=True)
class ProposalArtifactAggregate:
    """Proposal & Citation Projection Aggregate Root — Single writer of `v_proposal`."""

    canonical_case_id: str
    v_proposal: int
    quote_reference_no: str
    latest_snapshot_id: str | None = None
    rendered_bundle: RenderedArtifactBundle | None = None
    deviations: tuple[BilateralDeviationEntry, ...] = ()
    pre_commit_release_gate: PreIssuanceReleaseGateReport | None = None
    post_render_release_gate: PreIssuanceReleaseGateReport | None = None


TechnicalProposalAggregate = ProposalArtifactAggregate


@dataclass(frozen=True, slots=True)
class WholeQuoteAggregateState:
    """Cohesive 7-Slot Quote Turn State orchestrated by `ApplicationTurnMediator`."""

    canonical_case_id: str
    lifecycle_stage: LifecycleStage
    v_live: CompositeVersionVector
    lsn_watermark: int
    enquiry_intake: IntakeStateProjection
    requirements_compliance: ComplianceStateProjection
    technical_configuration: TechnicalConfigurationProjection
    vendor_sourcing: SourcingStateProjection
    commercial_pricing: PricingStateProjection
    commercial_terms: CommercialTermsProjection
    proposal_artifact: ProposalArtifactAggregate
    ratified_holds: tuple[RatifiedConditionalHold, ...] = ()

    def unratified_red_holds_count(self) -> int:
        held_keys = {(h.cluster_id, h.slot_id) for h in self.ratified_holds}
        unratified = 0
        for cluster in self.technical_configuration.spec_clusters:
            for slot in cluster.resolved_slots:
                if slot.attention == TrafficLightAttention.RED and (cluster.cluster_id, slot.slot_id) not in held_keys:
                    unratified += 1
        return unratified

    @property
    def specification_compliance(self) -> ComplianceStateProjection:
        return self.requirements_compliance

    @property
    def engineering_bom(self) -> TechnicalConfigurationProjection:
        return self.technical_configuration

    @property
    def technical_proposal(self) -> ProposalArtifactAggregate:
        return self.proposal_artifact

    @property
    def bc1_intake(self) -> IntakeStateProjection:
        return self.enquiry_intake

    @property
    def bc1b_compliance(self) -> ComplianceStateProjection:
        return self.requirements_compliance

    @property
    def bc2_bom(self) -> TechnicalConfigurationProjection:
        return self.technical_configuration

    @property
    def bc3_sourcing(self) -> SourcingStateProjection:
        return self.vendor_sourcing

    @property
    def bc4_pricing(self) -> PricingStateProjection:
        return self.commercial_pricing

    @property
    def bc5_terms(self) -> CommercialTermsProjection:
        return self.commercial_terms

    @property
    def bc6_proposal(self) -> ProposalArtifactAggregate:
        return self.proposal_artifact


WholeQuotationAggregateState = WholeQuoteAggregateState

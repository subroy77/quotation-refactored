"""Ring 2 Disjoint DDD Bounded Contexts Package (`src.core.contexts`)."""

from __future__ import annotations

from src.core.contexts.catalog_stewardship import (
    CanaryPromotionAggregate,
    CatalogEpochAggregate,
    CompilationBuildAggregate,
    StewardOverlayAggregate,
)
from src.core.contexts.commercial_pricing import CommercialPricingAggregate
from src.core.contexts.commercial_terms_risk import (
    CommercialTermsAggregate,
    CommercialTermsRiskAggregate,
)
from src.core.contexts.intake_triage import (
    AirlockDisposition,
    EnquiryIntakeAggregate,
    EvalSplitPartition,
    PacketArtifactClassification,
    PacketArtifactRole,
    SourceSpanAnchor,
)
from src.core.contexts.proposal_closure import (
    ProposalArtifactAggregate,
    RenderedArtifactBundle,
    TechnicalProposalAggregate,
    WholeQuotationAggregateState,
    WholeQuoteAggregateState,
)
from src.core.contexts.requirements_compliance import (
    RequirementsComplianceAggregate,
    SpecificationComplianceAggregate,
)
from src.core.contexts.sourcing_costing import VendorSourcingAggregate
from src.core.contexts.technical_engineering import (
    CatalogStewardshipCorrectionEvent,
    EngineeringBillOfMaterialsAggregate,
    HumanCorrectionEvent,
    HumanCorrectionScope,
    SlotReviewDisposition,
    TechnicalConfigurationAggregate,
)

__all__ = [
    "AirlockDisposition",
    "CanaryPromotionAggregate",
    "CatalogEpochAggregate",
    "CatalogStewardshipCorrectionEvent",
    "CommercialPricingAggregate",
    "CommercialTermsAggregate",
    "CommercialTermsRiskAggregate",
    "CompilationBuildAggregate",
    "EngineeringBillOfMaterialsAggregate",
    "EnquiryIntakeAggregate",
    "EvalSplitPartition",
    "HumanCorrectionEvent",
    "HumanCorrectionScope",
    "PacketArtifactClassification",
    "PacketArtifactRole",
    "ProposalArtifactAggregate",
    "RenderedArtifactBundle",
    "RequirementsComplianceAggregate",
    "SlotReviewDisposition",
    "SourceSpanAnchor",
    "SpecificationComplianceAggregate",
    "StewardOverlayAggregate",
    "TechnicalConfigurationAggregate",
    "TechnicalProposalAggregate",
    "VendorSourcingAggregate",
    "WholeQuotationAggregateState",
    "WholeQuoteAggregateState",
]

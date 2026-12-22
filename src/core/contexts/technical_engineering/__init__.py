"""Technical Engineering & Configuration Bounded Context (`src.core.contexts.technical_engineering`)."""

from __future__ import annotations

from src.core.contexts.technical_engineering.aggregates import (
    CatalogStewardshipCorrectionEvent,
    EngineeringBillOfMaterialsAggregate,
    HumanCorrectionEvent,
    HumanCorrectionScope,
    NonCodedOptionDelta,
    NonCodedOptionKind,
    SlotReviewDisposition,
    TechnicalConfigurationAggregate,
)

__all__: tuple[str, ...] = (
    "CatalogStewardshipCorrectionEvent",
    "EngineeringBillOfMaterialsAggregate",
    "HumanCorrectionEvent",
    "HumanCorrectionScope",
    "NonCodedOptionDelta",
    "NonCodedOptionKind",
    "SlotReviewDisposition",
    "TechnicalConfigurationAggregate",
)

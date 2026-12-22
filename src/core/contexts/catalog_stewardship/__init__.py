"""Catalog Stewardship Bounded Context (`src.core.contexts.catalog_stewardship`).

Partitioned into 6 cohesive DDD sub-packages:
- `ingestion`
- `ontology_and_morphology`
- `safety_engineering`
- `guild_extraction`
- `studio_curation`
- `epoch_release`
"""

from __future__ import annotations

from src.core.contexts.catalog_stewardship.ontology_and_morphology.aggregates import (
    CanaryPromotionAggregate,
    CatalogEpochAggregate,
    CompilationBuildAggregate,
    StewardOverlayAggregate,
)

__all__ = [
    "CanaryPromotionAggregate",
    "CatalogEpochAggregate",
    "CompilationBuildAggregate",
    "StewardOverlayAggregate",
]

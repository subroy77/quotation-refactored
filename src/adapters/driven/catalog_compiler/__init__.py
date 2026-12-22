"""Driven Adapters for Catalog Compilation, Rule Graph, Safety Lowering, Epoch Release & Canary."""

from __future__ import annotations

from src.adapters.driven.catalog_compiler.brochure_slice_extractor_adapter import (
    BootstrapSeedAndBrochureDigestExtractorAdapter,
    BrochureAnchorDigestExtractorAdapter,
    BrochureSpatialSliceExtractorAdapter,
    load_cached_pdf_anchors_for_local_slice,
)
from src.adapters.driven.catalog_compiler.pg_catalog_compiler_repository import (
    PostgresCatalogCompilerRepositoryAdapter,
    PostgresSupplyCompilerRepositoryAdapter,
)
from src.adapters.driven.catalog_compiler.pg_epoch_release_repository import (
    PostgresEpochReleaseRepositoryAdapter,
)
from src.adapters.driven.catalog_compiler.pg_precedent_canary_repository import (
    PostgresPrecedentCanaryRepositoryAdapter,
)
from src.adapters.driven.catalog_compiler.pg_rule_graph_adapter import (
    PostgresRecursiveCteRuleGraphAdapter,
)
from src.adapters.driven.catalog_compiler.pg_safety_compiler_repository import (
    PostgresSafetyCompilerRepositoryAdapter,
)

__all__ = [
    "BootstrapSeedAndBrochureDigestExtractorAdapter",
    "BrochureAnchorDigestExtractorAdapter",
    "BrochureSpatialSliceExtractorAdapter",
    "PostgresCatalogCompilerRepositoryAdapter",
    "PostgresEpochReleaseRepositoryAdapter",
    "PostgresPrecedentCanaryRepositoryAdapter",
    "PostgresRecursiveCteRuleGraphAdapter",
    "PostgresSafetyCompilerRepositoryAdapter",
    "PostgresSupplyCompilerRepositoryAdapter",
    "load_cached_pdf_anchors_for_local_slice",
]

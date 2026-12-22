"""Driven Adapters for Catalog Source Ingestion, Spatial Metrology, Sandbox Rasterization & Triage."""

from __future__ import annotations

import importlib
from typing import Any

_LAZY_EXPORTS: dict[str, tuple[str, str]] = {
    "CascadedStructuralToLlmCorpusTriageAdapter": (
        "src.adapters.driven.catalog_ingestion.llm_triage_adapter",
        "CascadedStructuralToLlmCorpusTriageAdapter",
    ),
    "StrictJsonSchemaHttpLlmTriageAdapter": (
        "src.adapters.driven.catalog_ingestion.llm_triage_adapter",
        "StrictJsonSchemaHttpLlmTriageAdapter",
    ),
    "PostgresCatalogIngestionRepositoryAdapter": (
        "src.adapters.driven.catalog_ingestion.pg_catalog_ingestion_repository",
        "PostgresCatalogIngestionRepositoryAdapter",
    ),
    "TooManyActiveSasSessionsError": (
        "src.adapters.driven.catalog_ingestion.pg_catalog_ingestion_repository",
        "TooManyActiveSasSessionsError",
    ),
    "PostgresCohortBarrierRepositoryAdapter": (
        "src.adapters.driven.catalog_ingestion.pg_cohort_barrier_repository",
        "PostgresCohortBarrierRepositoryAdapter",
    ),
    "PostgresCorpusTriageRepositoryAdapter": (
        "src.adapters.driven.catalog_ingestion.pg_corpus_triage_repository",
        "PostgresCorpusTriageRepositoryAdapter",
    ),
    "hydrate_spilled_triage_proposal_from_blob": (
        "src.adapters.driven.catalog_ingestion.pg_corpus_triage_repository",
        "hydrate_spilled_triage_proposal_from_blob",
    ),
    "spill_large_triage_proposal_to_blob": (
        "src.adapters.driven.catalog_ingestion.pg_corpus_triage_repository",
        "spill_large_triage_proposal_to_blob",
    ),
    "PostgresOpticalExtractionRepositoryAdapter": (
        "src.adapters.driven.catalog_ingestion.pg_optical_extraction_repository",
        "PostgresOpticalExtractionRepositoryAdapter",
    ),
    "PostgresProposalTemplateRepositoryAdapter": (
        "src.adapters.driven.proposal_renderer.pg_proposal_template_repository",
        "PostgresProposalTemplateRepositoryAdapter",
    ),
    "PostgresSourceDiscoveryRepositoryAdapter": (
        "src.adapters.driven.catalog_ingestion.pg_source_discovery_repository",
        "PostgresSourceDiscoveryRepositoryAdapter",
    ),
    "SandboxedSubprocessParserAdapter": (
        "src.adapters.driven.catalog_ingestion.sandbox_runner",
        "SandboxedSubprocessParserAdapter",
    ),
    "StructuralDigestAndAnchorCorpusTriageAdapter": (
        "src.adapters.driven.catalog_ingestion.structural_triage_adapter",
        "StructuralDigestAndAnchorCorpusTriageAdapter",
    ),
    "load_triage_lexicon_policy": (
        "src.adapters.driven.catalog_ingestion.structural_triage_adapter",
        "load_triage_lexicon_policy",
    ),
}

__all__ = [
    "CascadedStructuralToLlmCorpusTriageAdapter",
    "PostgresCatalogIngestionRepositoryAdapter",
    "PostgresCohortBarrierRepositoryAdapter",
    "PostgresCorpusTriageRepositoryAdapter",
    "PostgresOpticalExtractionRepositoryAdapter",
    "PostgresProposalTemplateRepositoryAdapter",
    "PostgresSourceDiscoveryRepositoryAdapter",
    "SandboxedSubprocessParserAdapter",
    "StrictJsonSchemaHttpLlmTriageAdapter",
    "StructuralDigestAndAnchorCorpusTriageAdapter",
    "TooManyActiveSasSessionsError",
    "hydrate_spilled_triage_proposal_from_blob",
    "load_triage_lexicon_policy",
    "spill_large_triage_proposal_to_blob",
]


def __getattr__(name: str) -> Any:
    target = _LAZY_EXPORTS.get(name)
    if target is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    mod_name, attr_name = target
    mod = importlib.import_module(mod_name)
    val = getattr(mod, attr_name)
    globals()[name] = val
    return val

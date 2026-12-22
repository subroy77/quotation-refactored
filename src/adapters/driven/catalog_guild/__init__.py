"""Driven Adapters for Neuro-Symbolic Catalog Guild, Model Routing, Vision Cropping & Checkpoints."""

from __future__ import annotations

from src.adapters.driven.catalog_guild.foundry_guild_specialists_adapter import (
    AzureFoundryGrammarSynthesizerAdapter,
    AzureFoundrySafetyCriticAdapter,
    AzureFoundrySymbolicConstraintAdapter,
    AzureFoundryVisionSpecialistAdapter,
    FoundryGuildSpecialistsAdapter,
)
from src.adapters.driven.catalog_guild.foundry_model_router_adapter import (
    AzureFoundryIndiaModelRouterAdapter,
    build_canonical_india_slot_bindings,
)
from src.adapters.driven.catalog_guild.guild_slice_extractor_adapter import (
    AGENTIC_GUILD_CONSUMER_GROUP,
    AgenticGuildSliceExtractorAdapter,
)
from src.adapters.driven.catalog_guild.pg_guild_checkpoint_repository import (
    PostgresCheckpointedGuildRunner,
    PostgresGuildCheckpointRepositoryAdapter,
)
from src.adapters.driven.catalog_guild.pillow_som_cropper import (
    PillowSomAndBlindApertureCropper,
)

__all__ = [
    "AGENTIC_GUILD_CONSUMER_GROUP",
    "AgenticGuildSliceExtractorAdapter",
    "AzureFoundryGrammarSynthesizerAdapter",
    "AzureFoundryIndiaModelRouterAdapter",
    "AzureFoundrySafetyCriticAdapter",
    "AzureFoundrySymbolicConstraintAdapter",
    "AzureFoundryVisionSpecialistAdapter",
    "FoundryGuildSpecialistsAdapter",
    "PillowSomAndBlindApertureCropper",
    "PostgresCheckpointedGuildRunner",
    "PostgresGuildCheckpointRepositoryAdapter",
    "build_canonical_india_slot_bindings",
]

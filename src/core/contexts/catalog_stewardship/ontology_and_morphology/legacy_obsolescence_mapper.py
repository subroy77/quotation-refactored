"""Compatibility re-export shim (`LEASE-D2-SYSTEMS-EVALUATOR-SHIMS`, `expires_at_epoch="epoch_0015"`).

Downward-promoted to `src.core.systems.legacy_obsolescence_mapper` by `Q-DS-49` / `Q-DS-13`.
Preserves exact Python `is` object identity for Supply callers (`0` wildcard imports, `0` duplicate definitions).
"""

from __future__ import annotations

from src.core.systems.legacy_obsolescence_mapper import (
    BrownfieldResolutionOutcome as BrownfieldResolutionOutcome,
    BrownfieldSupplyIntent as BrownfieldSupplyIntent,
    CatalogLifecycleState as CatalogLifecycleState,
    ConsumableSpareKitSpec as ConsumableSpareKitSpec,
    InterchangeabilityClass as InterchangeabilityClass,
    LegacyToModernTransducerSpec as LegacyToModernTransducerSpec,
    MappingGranularity as MappingGranularity,
    assert_greenfield_synthesis_excludes_legacy as assert_greenfield_synthesis_excludes_legacy,
    transduce_legacy_nameplate_request as transduce_legacy_nameplate_request,
    verify_spare_kit_slot_compatibility as verify_spare_kit_slot_compatibility,
)

__all__ = [
    "BrownfieldResolutionOutcome",
    "BrownfieldSupplyIntent",
    "CatalogLifecycleState",
    "ConsumableSpareKitSpec",
    "InterchangeabilityClass",
    "LegacyToModernTransducerSpec",
    "MappingGranularity",
    "assert_greenfield_synthesis_excludes_legacy",
    "transduce_legacy_nameplate_request",
    "verify_spare_kit_slot_compatibility",
]

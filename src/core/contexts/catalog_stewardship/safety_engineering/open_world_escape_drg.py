"""Compatibility re-export shim (`LEASE-D2-SYSTEMS-EVALUATOR-SHIMS`, `expires_at_epoch="epoch_0015"`).

Downward-promoted to `src.core.systems.open_world_escape_drg` by `Q-DS-49` / `Q-DS-14`.
Preserves exact Python `is` object identity for Supply callers (`0` wildcard imports, `0` duplicate definitions).
"""

from __future__ import annotations

from src.core.systems.open_world_escape_drg import (
    ClauseCompileDisposition as ClauseCompileDisposition,
    EscapeEscalationTier as EscapeEscalationTier,
    EscapeRuleMetadata as EscapeRuleMetadata,
    OPEN_WORLD_ESCAPE_LITERAL as OPEN_WORLD_ESCAPE_LITERAL,
    OpenWorldEscapeEvaluation as OpenWorldEscapeEvaluation,
    TriggeredOpenWorldEscape as TriggeredOpenWorldEscape,
    evaluate_open_world_consult_factory_drg as evaluate_open_world_consult_factory_drg,
)

__all__ = [
    "ClauseCompileDisposition",
    "EscapeEscalationTier",
    "EscapeRuleMetadata",
    "OPEN_WORLD_ESCAPE_LITERAL",
    "OpenWorldEscapeEvaluation",
    "TriggeredOpenWorldEscape",
    "evaluate_open_world_consult_factory_drg",
]

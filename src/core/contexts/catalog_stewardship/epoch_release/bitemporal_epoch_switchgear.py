"""Compatibility re-export shim (`LEASE-D2-SYSTEMS-EVALUATOR-SHIMS`, `expires_at_epoch="epoch_0015"`).

Downward-promoted to `src.core.systems.bitemporal_epoch_switchgear` by `Q-DS-49` / `Q-DS-10`.
Preserves exact Python `is` object identity for Supply M6 callers (`0` wildcard imports, `0` duplicate definitions).
"""

from __future__ import annotations

from src.core.systems.bitemporal_epoch_switchgear import (
    EpochCutoverImpactTier as EpochCutoverImpactTier,
    QuoteCommitEpochFenceVerdict as QuoteCommitEpochFenceVerdict,
    QuoteLineActiveEpochCheck as QuoteLineActiveEpochCheck,
    QuoteLineEpochDisposition as QuoteLineEpochDisposition,
    QuoteTransitionAction as QuoteTransitionAction,
    RECALL_RADAR_OPEN_VALIDITY_DAYS as RECALL_RADAR_OPEN_VALIDITY_DAYS,
    evaluate_hybrid_quote_commit_epoch_fence as evaluate_hybrid_quote_commit_epoch_fence,
    evaluate_quote_commit_epoch_fence as evaluate_quote_commit_epoch_fence,
    impact_tier_to_sql_cutover_mode as impact_tier_to_sql_cutover_mode,
    is_issued_s8_quote_in_recall_radar_window as is_issued_s8_quote_in_recall_radar_window,
    resolve_non_downgradable_cutover_tier as resolve_non_downgradable_cutover_tier,
    sql_cutover_mode_to_impact_tier as sql_cutover_mode_to_impact_tier,
)

__all__ = [
    "EpochCutoverImpactTier",
    "QuoteCommitEpochFenceVerdict",
    "QuoteLineActiveEpochCheck",
    "QuoteLineEpochDisposition",
    "QuoteTransitionAction",
    "RECALL_RADAR_OPEN_VALIDITY_DAYS",
    "evaluate_hybrid_quote_commit_epoch_fence",
    "evaluate_quote_commit_epoch_fence",
    "impact_tier_to_sql_cutover_mode",
    "is_issued_s8_quote_in_recall_radar_window",
    "resolve_non_downgradable_cutover_tier",
    "sql_cutover_mode_to_impact_tier",
]

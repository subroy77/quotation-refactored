"""Pure Core Hexagon Cluster-B Stage W10 Epoch E2 Promotion Gate (`Q-SS-CB-P4` / `Q-SS-CB-P5`).

Coordinates (`RULE-03`):
- [Row 5: System of Compliance x Col 1: Pure Python 3.12 Stdlib Gate Evaluator]
- Is It a Sidecar?: NO (`0` external SDKs, `0` floats, `0` tenant/domain strings).
- Scopes all Cluster-B checks strictly to `promoted_families` so Selective Family Holdback
  (`Hold Back Family to Theta_k`) remains 100% non-blocking for clean sibling families!
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class GuildEpochPromotionGateInput:
    promoted_family_keys: frozenset[tuple[str, str]]
    open_red_conflicts_in_promoted_families: int
    open_unparseable_clauses_in_promoted_families: int
    unresolved_overlay_rebases_in_promoted_families: int
    unsigned_family_safety_envelopes_in_promoted_families: int
    awaiting_join_confirmations_in_promoted_families: int
    post_overlay_linker_c1_to_c8_passed: bool
    post_overlay_gate_g2_all_promoted_passed: bool
    sealed_embedding_space_id_present: bool
    canary_holdout_safety_violations: int
    canary_holdout_net_delta_bps: int


@dataclass(frozen=True, slots=True)
class GuildEpochPromotionVerdict:
    promotion_allowed: bool
    blocking_reasons: tuple[str, ...]

    def to_dict(self) -> dict[str, object]:
        return {
            "promotion_allowed": self.promotion_allowed,
            "blocking_reasons": list(self.blocking_reasons),
        }


def evaluate_guild_epoch_promotion_gate(
    gate_in: GuildEpochPromotionGateInput,
) -> GuildEpochPromotionVerdict:
    """Evaluates all Cluster-B `Epoch E2` promotion preconditions scoped to `_in_promoted_families`."""
    reasons: list[str] = []
    if not gate_in.promoted_family_keys:
        reasons.append("ZERO_PROMOTED_FAMILIES")
    if gate_in.open_red_conflicts_in_promoted_families > 0:
        reasons.append(f"OPEN_RED_CONFLICTS:{gate_in.open_red_conflicts_in_promoted_families}")
    if gate_in.open_unparseable_clauses_in_promoted_families > 0:
        reasons.append(f"OPEN_UNPARSEABLE_CLAUSE_TICKETS:{gate_in.open_unparseable_clauses_in_promoted_families}")
    if gate_in.unresolved_overlay_rebases_in_promoted_families > 0:
        reasons.append(f"UNRESOLVED_OVERLAY_REBASES:{gate_in.unresolved_overlay_rebases_in_promoted_families}")
    if gate_in.unsigned_family_safety_envelopes_in_promoted_families > 0:
        reasons.append(
            f"UNSIGNED_FAMILY_SAFETY_ENVELOPES:{gate_in.unsigned_family_safety_envelopes_in_promoted_families}"
        )
    if gate_in.awaiting_join_confirmations_in_promoted_families > 0:
        reasons.append(f"UNCONFIRMED_CROSS_SLICE_JOINS:{gate_in.awaiting_join_confirmations_in_promoted_families}")
    if not gate_in.post_overlay_linker_c1_to_c8_passed:
        reasons.append("POST_OVERLAY_LINKER_CHECKS_C1_C8_FAILED")
    if not gate_in.post_overlay_gate_g2_all_promoted_passed:
        reasons.append("POST_OVERLAY_GATE_G2_ROUNDTRIP_FAILED")
    if not gate_in.sealed_embedding_space_id_present:
        reasons.append("MISSING_SEALED_1536D_EMBEDDING_SPACE_ID")
    if gate_in.canary_holdout_safety_violations > 0:
        reasons.append(f"CANARY_SAFETY_VIOLATIONS:{gate_in.canary_holdout_safety_violations}")
    if gate_in.canary_holdout_net_delta_bps < 0:
        reasons.append(f"CANARY_REGRESSION_BPS:{gate_in.canary_holdout_net_delta_bps}")

    return GuildEpochPromotionVerdict(
        promotion_allowed=(len(reasons) == 0),
        blocking_reasons=tuple(reasons),
    )

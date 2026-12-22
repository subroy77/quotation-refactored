"""Pure Core Hexagon contracts for `Q-SS-27` / `Q-DS-49` Closed-Loop `Screen 2` Override Airlock & EPC Triangle.

Coordinates (`RULE-03`):
- [Row 5: System of Compliance + Row 2: System of Intelligence x Col 1: Pure Python 3.12 Symbolic Filter]
- Is It a Sidecar?: NO (`0` SDKs, `0` floats, `0` Any, `0` tenant/domain literals — `FG-01` & `FG-09`).

Downward-promoted value contracts & radar evaluators are explicitly re-exported from
`src.core.shared_kernel.override_and_epoch_governance` under `LEASE-D2-SYSTEMS-EVALUATOR-SHIMS`
(`expires_at_epoch="epoch_0015"`) preserving exact Python `is` identity.
"""

from __future__ import annotations

from collections.abc import Mapping

from src.core.shared_kernel.override_and_epoch_governance import (
    ImplicitRadarEligibilityVerdict as ImplicitRadarEligibilityVerdict,
    MIN_IMPLICIT_DISTINCT_PROJECTS as MIN_IMPLICIT_DISTINCT_PROJECTS,
    OverridePromotionScope as OverridePromotionScope,
    PartnerSpecProfileSpec as PartnerSpecProfileSpec,
    QuoteOverrideReasonKind as QuoteOverrideReasonKind,
    SETTLED_OVERRIDE_STAGE_TOKENS as SETTLED_OVERRIDE_STAGE_TOKENS,
    STOCKOUT_BURST_WINDOW_DAYS as STOCKOUT_BURST_WINDOW_DAYS,
    SettledQuoteOverrideObservation as SettledQuoteOverrideObservation,
    WON_PO_SETTLED_STAGE_TOKENS as WON_PO_SETTLED_STAGE_TOKENS,
    evaluate_project_deduped_k3_radar as evaluate_project_deduped_k3_radar,
    is_observation_eligible_for_implicit_radar as is_observation_eligible_for_implicit_radar,
    is_settled_override_stage as is_settled_override_stage,
    is_won_po_settled_stage as is_won_po_settled_stage,
    render_protective_offer_deviation_clause as render_protective_offer_deviation_clause,
)


def resolve_epc_triangle_effective_slot_preferences(
    *,
    global_defaults: Mapping[str, str],
    consultant_profile: PartnerSpecProfileSpec | None,
    buyer_account_profile: PartnerSpecProfileSpec | None,
    explicit_buyer_rfq_slots: Mapping[str, str],
    safety_admissible_tokens_by_slot: Mapping[str, frozenset[str]],
) -> tuple[dict[str, str], tuple[str, ...]]:
    """Precedence inside safety cone: Explicit Buyer RFQ > Buyer Plant > Consultant Spec > Global House Pref.

    Zero partner profile may ever select a token outside `safety_admissible_tokens_by_slot` (`Leaf C2` wins).
    """
    resolved: dict[str, str] = {}
    notes: list[str] = []

    def _apply_layer(layer_map: Mapping[str, str]) -> None:
        for slot_id, tok in layer_map.items():
            allowed = safety_admissible_tokens_by_slot.get(slot_id)
            if allowed is None or tok in allowed:
                resolved[slot_id] = tok

    _apply_layer(global_defaults)
    if consultant_profile is not None:
        _apply_layer(consultant_profile.slot_preference_overrides)
        notes.extend(consultant_profile.mandatory_notes)
    if buyer_account_profile is not None:
        _apply_layer(buyer_account_profile.slot_preference_overrides)
        notes.extend(buyer_account_profile.mandatory_notes)
    _apply_layer(explicit_buyer_rfq_slots)
    return resolved, tuple(notes)


__all__ = [
    "ImplicitRadarEligibilityVerdict",
    "MIN_IMPLICIT_DISTINCT_PROJECTS",
    "OverridePromotionScope",
    "PartnerSpecProfileSpec",
    "QuoteOverrideReasonKind",
    "SETTLED_OVERRIDE_STAGE_TOKENS",
    "STOCKOUT_BURST_WINDOW_DAYS",
    "SettledQuoteOverrideObservation",
    "WON_PO_SETTLED_STAGE_TOKENS",
    "evaluate_project_deduped_k3_radar",
    "is_observation_eligible_for_implicit_radar",
    "is_settled_override_stage",
    "is_won_po_settled_stage",
    "render_protective_offer_deviation_clause",
    "resolve_epc_triangle_effective_slot_preferences",
]

"""Compatibility re-export shim (`LEASE-D2-SYSTEMS-EVALUATOR-SHIMS`, `expires_at_epoch="epoch_0015"`).

Downward-promoted to `src.core.systems.preference_tiebreaker` by `Q-DS-49` / `Q-DS-11`.
Preserves exact Python `is` object identity for Supply callers (`0` wildcard imports, `0` duplicate definitions).
"""

from __future__ import annotations

from src.core.systems.preference_tiebreaker import (
    AdmissibleConeCandidate as AdmissibleConeCandidate,
    ApplicationFamilyRankEntry as ApplicationFamilyRankEntry,
    CostDriverKind as CostDriverKind,
    DT06_HOUSE_MATERIAL_TRACK_TABLE as DT06_HOUSE_MATERIAL_TRACK_TABLE,
    FORBIDDEN_V1_CURRENCY_RE as FORBIDDEN_V1_CURRENCY_RE,
    FamilyDefaultMaterialTrack as FamilyDefaultMaterialTrack,
    LeadTimeTier as LeadTimeTier,
    MaterialCostProxyTier as MaterialCostProxyTier,
    MaterialTrackGroup as MaterialTrackGroup,
    PerFamilyTiebreakTrace as PerFamilyTiebreakTrace,
    PreferenceFirewallViolationError as PreferenceFirewallViolationError,
    PreferredMaterialTrack as PreferredMaterialTrack,
    PricingHookDescriptor as PricingHookDescriptor,
    SlotOptionPreferenceEntry as SlotOptionPreferenceEntry,
    V2ParametricPricingKeyBundle as V2ParametricPricingKeyBundle,
    assert_zero_v1_currency_in_hook_string as assert_zero_v1_currency_in_hook_string,
    build_canonical_dt06_material_track_table as build_canonical_dt06_material_track_table,
    compute_material_track_penalty as compute_material_track_penalty,
    select_house_optimal_candidate as select_house_optimal_candidate,
    select_house_optimal_candidate_per_family as select_house_optimal_candidate_per_family,
    verify_check_c7_preferences_and_v1_firewall as verify_check_c7_preferences_and_v1_firewall,
)

__all__ = [
    "AdmissibleConeCandidate",
    "ApplicationFamilyRankEntry",
    "CostDriverKind",
    "DT06_HOUSE_MATERIAL_TRACK_TABLE",
    "FORBIDDEN_V1_CURRENCY_RE",
    "FamilyDefaultMaterialTrack",
    "LeadTimeTier",
    "MaterialCostProxyTier",
    "MaterialTrackGroup",
    "PerFamilyTiebreakTrace",
    "PreferenceFirewallViolationError",
    "PreferredMaterialTrack",
    "PricingHookDescriptor",
    "SlotOptionPreferenceEntry",
    "V2ParametricPricingKeyBundle",
    "assert_zero_v1_currency_in_hook_string",
    "build_canonical_dt06_material_track_table",
    "compute_material_track_penalty",
    "select_house_optimal_candidate",
    "select_house_optimal_candidate_per_family",
    "verify_check_c7_preferences_and_v1_firewall",
]

"""Pure Core `6`-Tuple Lexicographic House Preference Optimizer, Per-Family `DT-06` DRG & `Check C7` Verifier (`Q-SS-10` / `Q-DS-11` / `Q-DS-49`).

Coordinates (`RULE-03`):
- [Row 2: System of Intelligence + Row 5: System of Compliance x Col 1: Ring-1 Pure Symbolic Systems Engine]
- Is It a Sidecar?: NO (`0` external SDKs, `0` binary floats, `0` math, `0` Any, `0` `v1` currency tokens, `0` domain/tenant strings;
  proves `12/12` `DT-06` states, acyclicity, strict `(rank, lexorank)` total order, and `|argmin J(y)| == 1`).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
import re

from src.core.shared_kernel.primitives import (
    SlotEpistemicModality,
    TrafficLightAttention,
)
from src.core.shared_kernel.sourcing_and_valuation_models import (
    CostDriverKind as CostDriverKind,
    LeadTimeTier as LeadTimeTier,
    PricingHookDescriptor as PricingHookDescriptor,
    V2ParametricPricingKeyBundle as V2ParametricPricingKeyBundle,
)
from src.core.systems.decision_table_engine import (
    WILDCARD_TOKEN,
    DecisionHitPolicy,
    DeclarativeDecisionRule,
    DeclarativeDecisionTableAST,
    evaluate_decision_table,
    verify_decision_table_completeness_and_safety,
)

FORBIDDEN_V1_CURRENCY_RE = re.compile(
    r"(?i)(\bINR\b|\bRs\.?(?!\s*-?\s*(?:485|232|422)\b)\s*\d|\u20b9|\$\s*\d)"
)
WALL1_CURRENCY_FORBIDDEN_RE = FORBIDDEN_V1_CURRENCY_RE


class FamilyDefaultMaterialTrack(StrEnum):
    BOILER_OR_CS_NATIVE = "BOILER_OR_CS_NATIVE"
    INDUSTRIAL_SS_NATIVE = "INDUSTRIAL_SS_NATIVE"
    SUMP_POLYMER_NATIVE = "SUMP_POLYMER_NATIVE"


class PreferredMaterialTrack(StrEnum):
    METALLIC_CS_FIRST = "METALLIC_CS_FIRST"
    METALLIC_SS_FIRST = "METALLIC_SS_FIRST"
    POLYMER_LINED_FIRST = "POLYMER_LINED_FIRST"


class MaterialTrackGroup(StrEnum):
    METALLIC_CS = "METALLIC_CS"
    METALLIC_SS = "METALLIC_SS"
    POLYMER_OR_LINED = "POLYMER_OR_LINED"
    EXOTIC_ALLOY = "EXOTIC_ALLOY"


class PreferenceFirewallViolationError(ValueError):
    """Raised when `Check C7` detects duplicate `(rank, lexorank)`, cycles, or `v1` currency leakage."""


@dataclass(frozen=True, slots=True)
class MaterialCostProxyTier:
    """Authoritative material cost-proxy rank & `v2` multiplier hook (`016.sql`)."""

    material_code: str
    display_label: str
    material_track_group: MaterialTrackGroup
    cost_proxy_rank: int
    material_lexorank: str
    lead_time_tier: LeadTimeTier
    v2_material_multiplier_key: str

    def to_dict(self) -> dict[str, str | int]:
        return {
            "material_code": self.material_code,
            "display_label": self.display_label,
            "material_track_group": self.material_track_group.value,
            "cost_proxy_rank": self.cost_proxy_rank,
            "material_lexorank": self.material_lexorank,
            "lead_time_tier": self.lead_time_tier.value,
            "v2_material_multiplier_key": self.v2_material_multiplier_key,
        }


@dataclass(frozen=True, slots=True)
class ApplicationFamilyRankEntry:
    """Cross-family duty archetype rank & default house material track (`016.sql`)."""

    application_archetype_code: str
    family_code: str
    variant_partition_key: str
    family_preference_rank: int
    family_lexorank: str
    family_default_material_track: FamilyDefaultMaterialTrack
    base_sku_cost_code: str
    per_100mm_span_hook_code: str | None = None

    def to_dict(self) -> dict[str, str | int | None]:
        return {
            "application_archetype_code": self.application_archetype_code,
            "family_code": self.family_code,
            "variant_partition_key": self.variant_partition_key,
            "family_preference_rank": self.family_preference_rank,
            "family_lexorank": self.family_lexorank,
            "family_default_material_track": self.family_default_material_track.value,
            "base_sku_cost_code": self.base_sku_cost_code,
            "per_100mm_span_hook_code": self.per_100mm_span_hook_code,
        }


@dataclass(frozen=True, slots=True)
class SlotOptionPreferenceEntry:
    """Per-slot option minimal-sufficiency rank + symbolic `v2` pricing hook (`Leaf C4`)."""

    family_code: str
    variant_partition_key: str
    slot_id: str
    option_code_token: str
    option_display_label: str
    option_lexorank: str
    cost_proxy_rank: int
    slot_weight: int
    rank_provenance_source: str
    pricing_hook: PricingHookDescriptor

    def to_dict(self) -> dict[str, str | int | dict[str, str | int | None]]:
        return {
            "family_code": self.family_code,
            "variant_partition_key": self.variant_partition_key,
            "slot_id": self.slot_id,
            "option_code_token": self.option_code_token,
            "option_display_label": self.option_display_label,
            "option_lexorank": self.option_lexorank,
            "cost_proxy_rank": self.cost_proxy_rank,
            "slot_weight": self.slot_weight,
            "rank_provenance_source": self.rank_provenance_source,
            "pricing_hook": self.pricing_hook.to_dict(),
        }


@dataclass(frozen=True, slots=True)
class AdmissibleConeCandidate:
    """Single candidate configuration `y` already proven `I_safe == 1` inside feasibility cone `K`."""

    family_code: str
    model_code: str
    wetted_material_code: str
    is_partner_oem_tier_c3: bool
    family_application_rank: int
    wetted_material_track_group: MaterialTrackGroup
    explicit_buyer_deviation_count: int
    open_world_escape_o_count: int
    weighted_slot_cost_rank_sum: int
    canonical_lexorank_signature: str
    pricing_hooks: tuple[PricingHookDescriptor, ...] = ()
    family_default_material_track: FamilyDefaultMaterialTrack | None = None

    def to_dict(self) -> dict[str, str | int | bool | None | list[dict[str, str | int | None]]]:
        return {
            "family_code": self.family_code,
            "model_code": self.model_code,
            "wetted_material_code": self.wetted_material_code,
            "is_partner_oem_tier_c3": self.is_partner_oem_tier_c3,
            "family_application_rank": self.family_application_rank,
            "wetted_material_track_group": self.wetted_material_track_group.value,
            "explicit_buyer_deviation_count": self.explicit_buyer_deviation_count,
            "open_world_escape_o_count": self.open_world_escape_o_count,
            "weighted_slot_cost_rank_sum": self.weighted_slot_cost_rank_sum,
            "canonical_lexorank_signature": self.canonical_lexorank_signature,
            "pricing_hooks": [h.to_dict() for h in self.pricing_hooks],
            "family_default_material_track": (
                self.family_default_material_track.value
                if self.family_default_material_track is not None
                else None
            ),
        }


@dataclass(frozen=True, slots=True)
class PerFamilyTiebreakTrace:
    """Deterministic per-candidate DT-06 trace preserving the 7-element total-order J(y) vector.

    Defined inside src/core/systems/preference_tiebreaker.py alongside FamilyDefaultMaterialTrack
    and PreferredMaterialTrack so Shard S0 stays self-contained with zero circular imports.
    """

    family_code: str
    model_code: str
    resolved_family_default_track: FamilyDefaultMaterialTrack
    applied_preferred_track: PreferredMaterialTrack
    dt06_rule_id: str
    track_mismatch_penalty: int
    objective_vector: tuple[int, int, int, int, int, int, str]

    def __post_init__(self) -> None:
        if not self.family_code.strip():
            raise ValueError("TIEBREAK_TRACE_EMPTY_FAMILY_CODE")
        if not self.model_code.strip():
            raise ValueError("TIEBREAK_TRACE_EMPTY_MODEL_CODE")
        if not self.dt06_rule_id.strip():
            raise ValueError("TIEBREAK_TRACE_EMPTY_DT06_RULE_ID")
        if self.track_mismatch_penalty < 0:
            raise ValueError("TIEBREAK_TRACE_NEGATIVE_PENALTY")
        if len(self.objective_vector) != 7:
            raise ValueError("TIEBREAK_TRACE_INVALID_OBJECTIVE_ARITY")


def build_canonical_dt06_material_track_table() -> DeclarativeDecisionTableAST:
    """Builds & proves canonical `DT-06` (`12/12` `UNIQUE` states across family track x corrosive x buyer polymer)."""
    axes: tuple[tuple[str, tuple[str, ...]], ...] = (
        ("family_default_track", tuple(e.value for e in FamilyDefaultMaterialTrack)),
        ("corrosive_vetoes_standard_metals", ("TRUE", "FALSE")),
        ("buyer_requested_polymer_or_lined", ("TRUE", "FALSE")),
    )
    rules: tuple[DeclarativeDecisionRule, ...] = (
        DeclarativeDecisionRule(
            rule_id="R01_CORROSIVE_VETOES_METALS_POLYMER_TRACK",
            rule_lexorank="0010",
            condition_vector=(WILDCARD_TOKEN, "TRUE", WILDCARD_TOKEN),
            output_modality=SlotEpistemicModality.DETERMINISTIC_PHYSICS_DERIVED,
            output_attention=TrafficLightAttention.GREEN,
            action_code=PreferredMaterialTrack.POLYMER_LINED_FIRST.value,
            rationale="Corrosive service vetoes standard carbon/stainless steels; rank polymer/lined options first.",
        ),
        DeclarativeDecisionRule(
            rule_id="R02_BUYER_REQUESTED_POLYMER_TRACK",
            rule_lexorank="0020",
            condition_vector=(WILDCARD_TOKEN, "FALSE", "TRUE"),
            output_modality=SlotEpistemicModality.EXPLICIT_BUYER_FACT,
            output_attention=TrafficLightAttention.GREEN,
            action_code=PreferredMaterialTrack.POLYMER_LINED_FIRST.value,
            rationale="Buyer explicitly requested polymer or fluoropolymer-lined construction.",
        ),
        DeclarativeDecisionRule(
            rule_id="R03_SUMP_POLYMER_NATIVE_TRACK",
            rule_lexorank="0030",
            condition_vector=(FamilyDefaultMaterialTrack.SUMP_POLYMER_NATIVE.value, "FALSE", "FALSE"),
            output_modality=SlotEpistemicModality.CATALOG_ENGINEERING_DEFAULT,
            output_attention=TrafficLightAttention.GREEN,
            action_code=PreferredMaterialTrack.POLYMER_LINED_FIRST.value,
            rationale="Polymer-native sump switch family defaults to lowest-cost molded polymer.",
        ),
        DeclarativeDecisionRule(
            rule_id="R04_BOILER_OR_CS_NATIVE_TRACK",
            rule_lexorank="0040",
            condition_vector=(FamilyDefaultMaterialTrack.BOILER_OR_CS_NATIVE.value, "FALSE", "FALSE"),
            output_modality=SlotEpistemicModality.CATALOG_ENGINEERING_DEFAULT,
            output_attention=TrafficLightAttention.GREEN,
            action_code=PreferredMaterialTrack.METALLIC_CS_FIRST.value,
            rationale="Boiler/oil flat-glass family defaults to forged/plate carbon steel before stainless.",
        ),
        DeclarativeDecisionRule(
            rule_id="R05_INDUSTRIAL_STAINLESS_NATIVE_TRACK",
            rule_lexorank="0050",
            condition_vector=(FamilyDefaultMaterialTrack.INDUSTRIAL_SS_NATIVE.value, "FALSE", "FALSE"),
            output_modality=SlotEpistemicModality.CATALOG_ENGINEERING_DEFAULT,
            output_attention=TrafficLightAttention.GREEN,
            action_code=PreferredMaterialTrack.METALLIC_SS_FIRST.value,
            rationale="Industrial water/utility instrumentation defaults to standard stainless ahead of plastic or higher alloy.",
        ),
    )
    table = DeclarativeDecisionTableAST(
        table_id="DT06_HOUSE_MATERIAL_TRACK_PREFERENCE",
        hit_policy=DecisionHitPolicy.UNIQUE,
        input_axes=axes,
        rules=rules,
    )
    verified = verify_decision_table_completeness_and_safety(table)
    if verified != 12:
        raise AssertionError(f"Expected 12 DT-06 states, got {verified}")
    return table


DT06_HOUSE_MATERIAL_TRACK_TABLE: DeclarativeDecisionTableAST = build_canonical_dt06_material_track_table()

_TRACK_PENALTY_MATRIX: Mapping[PreferredMaterialTrack, Mapping[MaterialTrackGroup, int]] = {
    PreferredMaterialTrack.METALLIC_CS_FIRST: {
        MaterialTrackGroup.METALLIC_CS: 0,
        MaterialTrackGroup.METALLIC_SS: 1,
        MaterialTrackGroup.EXOTIC_ALLOY: 2,
        MaterialTrackGroup.POLYMER_OR_LINED: 3,
    },
    PreferredMaterialTrack.METALLIC_SS_FIRST: {
        MaterialTrackGroup.METALLIC_SS: 0,
        MaterialTrackGroup.METALLIC_CS: 1,
        MaterialTrackGroup.EXOTIC_ALLOY: 2,
        MaterialTrackGroup.POLYMER_OR_LINED: 3,
    },
    PreferredMaterialTrack.POLYMER_LINED_FIRST: {
        MaterialTrackGroup.POLYMER_OR_LINED: 0,
        MaterialTrackGroup.EXOTIC_ALLOY: 1,
        MaterialTrackGroup.METALLIC_SS: 2,
        MaterialTrackGroup.METALLIC_CS: 3,
    },
}


def compute_material_track_penalty(
    preferred_track: PreferredMaterialTrack,
    candidate_group: MaterialTrackGroup,
) -> int:
    """Computes integer track-mismatch penalty `p_track(y)` before intra-track `cost_proxy_rank`."""
    return _TRACK_PENALTY_MATRIX[preferred_track][candidate_group]


def select_house_optimal_candidate(
    candidates: Sequence[AdmissibleConeCandidate],
    *,
    family_default_track: FamilyDefaultMaterialTrack,
    corrosive_vetoes_standard_metals: bool,
    buyer_requested_polymer_or_lined: bool,
    dt06_table: DeclarativeDecisionTableAST = DT06_HOUSE_MATERIAL_TRACK_TABLE,
) -> tuple[
    AdmissibleConeCandidate,
    PreferredMaterialTrack,
    str,
    tuple[tuple[str, tuple[int, int, int, int, int, int, str]], ...],
]:
    """Computes unique `argmin_{y in K} J(y)` in `O(|K|)` integer+LexoRank comparisons (`0` floats, `0` ties)."""
    if not candidates:
        raise ValueError("Admissible cone K(x, Theta_k) is empty; cannot tie-break.")

    dt06_rule = evaluate_decision_table(
        dt06_table,
        {
            "family_default_track": family_default_track.value,
            "corrosive_vetoes_standard_metals": "TRUE" if corrosive_vetoes_standard_metals else "FALSE",
            "buyer_requested_polymer_or_lined": "TRUE" if buyer_requested_polymer_or_lined else "FALSE",
        },
    )
    pref_track = PreferredMaterialTrack(dt06_rule.action_code)

    scored: list[tuple[tuple[int, int, int, int, int, int, str], AdmissibleConeCandidate]] = []
    seen_sigs: set[tuple[int, int, int, int, int, int, str]] = set()
    for cand in candidates:
        j_vec = (
            int(cand.explicit_buyer_deviation_count),
            int(cand.open_world_escape_o_count),
            2 if cand.is_partner_oem_tier_c3 else 1,
            int(cand.family_application_rank),
            compute_material_track_penalty(pref_track, cand.wetted_material_track_group),
            int(cand.weighted_slot_cost_rank_sum),
            str(cand.canonical_lexorank_signature),
        )
        if j_vec in seen_sigs:
            raise PreferenceFirewallViolationError(
                f"Duplicate J(y) objective tuple {j_vec} detected in cone; LexoRank signatures must be unique."
            )
        seen_sigs.add(j_vec)
        scored.append((j_vec, cand))

    scored.sort(key=lambda pair: pair[0])
    winner = scored[0][1]
    trace = tuple((c.model_code, j_vec) for j_vec, c in scored)
    return winner, pref_track, dt06_rule.rule_id, trace


def select_house_optimal_candidate_per_family(
    candidates: Sequence[AdmissibleConeCandidate],
    *,
    family_default_track: FamilyDefaultMaterialTrack,
    corrosive_vetoes_standard_metals: bool,
    buyer_requested_polymer_or_lined: bool,
    dt06_table: DeclarativeDecisionTableAST = DT06_HOUSE_MATERIAL_TRACK_TABLE,
) -> tuple[AdmissibleConeCandidate, tuple[PerFamilyTiebreakTrace, ...]]:
    """Evaluates `DT-06` per candidate family (`Q-DS-11 § 4.2 #1`) preserving unique `|argmin J(y)| == 1`.

    Falls back to scalar `family_default_track` when `cand.family_default_material_track is None`
    (`LEASE-D2-DT06-SCALAR-FALLBACK`, `expires_at_epoch="epoch_0015"`).
    """
    if not candidates:
        raise ValueError("Admissible cone K(x, Theta_k) is empty; cannot tie-break.")

    corrosive_tok = "TRUE" if corrosive_vetoes_standard_metals else "FALSE"
    polymer_tok = "TRUE" if buyer_requested_polymer_or_lined else "FALSE"

    scored: list[tuple[tuple[int, int, int, int, int, int, str], AdmissibleConeCandidate, PerFamilyTiebreakTrace]] = []
    seen_sigs: set[tuple[int, int, int, int, int, int, str]] = set()
    for cand in candidates:
        resolved_track = (
            cand.family_default_material_track
            if cand.family_default_material_track is not None
            else family_default_track
        )
        dt06_rule = evaluate_decision_table(
            dt06_table,
            {
                "family_default_track": resolved_track.value,
                "corrosive_vetoes_standard_metals": corrosive_tok,
                "buyer_requested_polymer_or_lined": polymer_tok,
            },
        )
        cand_pref_track = PreferredMaterialTrack(dt06_rule.action_code)
        p_track = compute_material_track_penalty(cand_pref_track, cand.wetted_material_track_group)
        j_vec = (
            int(cand.explicit_buyer_deviation_count),
            int(cand.open_world_escape_o_count),
            2 if cand.is_partner_oem_tier_c3 else 1,
            int(cand.family_application_rank),
            p_track,
            int(cand.weighted_slot_cost_rank_sum),
            str(cand.canonical_lexorank_signature),
        )
        if j_vec in seen_sigs:
            raise PreferenceFirewallViolationError(
                f"Duplicate J(y) objective tuple {j_vec} detected in cone; LexoRank signatures must be unique."
            )
        seen_sigs.add(j_vec)
        trace_row = PerFamilyTiebreakTrace(
            family_code=cand.family_code,
            model_code=cand.model_code,
            resolved_family_default_track=resolved_track,
            applied_preferred_track=cand_pref_track,
            dt06_rule_id=dt06_rule.rule_id,
            track_mismatch_penalty=p_track,
            objective_vector=j_vec,
        )
        scored.append((j_vec, cand, trace_row))

    scored.sort(key=lambda triple: triple[0])
    winner = scored[0][1]
    traces = tuple(triple[2] for triple in scored)
    return winner, traces


def _has_directed_cycle(edges: Sequence[tuple[str, str]]) -> bool:
    adj: dict[str, set[str]] = {}
    nodes: set[str] = set()
    for src, dst in edges:
        s_u = src.strip().upper()
        d_u = dst.strip().upper()
        if s_u == d_u:
            return True
        adj.setdefault(s_u, set()).add(d_u)
        nodes.add(s_u)
        nodes.add(d_u)

    state: dict[str, int] = {n: 0 for n in nodes}

    def _dfs(node: str) -> bool:
        state[node] = 1
        for nxt in adj.get(node, ()):
            st = state.get(nxt, 0)
            if st == 1:
                return True
            if st == 0 and _dfs(nxt):
                return True
        state[node] = 2
        return False

    return any(state[n] == 0 and _dfs(n) for n in sorted(nodes))


def assert_zero_v1_currency_in_hook_string(raw_val: str | None, context_label: str) -> None:
    """Rejects any `INR`, `Rs.`, `₹`, or `$` price literal inside a `v1` symbolic hook (`Wall 1`)."""
    if raw_val and FORBIDDEN_V1_CURRENCY_RE.search(raw_val):
        raise PreferenceFirewallViolationError(
            f"CHECK_C7_V1_COMMERCIAL_FIREWALL_VIOLATION on {context_label}: currency literal forbidden in {raw_val!r}."
        )


def verify_check_c7_preferences_and_v1_firewall(
    *,
    material_tiers: Sequence[MaterialCostProxyTier],
    application_ranks: Sequence[ApplicationFamilyRankEntry],
    slot_preferences: Sequence[SlotOptionPreferenceEntry],
    upgrade_directed_edges: Sequence[tuple[str, str]] = (),
    dt06_table: DeclarativeDecisionTableAST = DT06_HOUSE_MATERIAL_TRACK_TABLE,
) -> tuple[bool, tuple[str, ...]]:
    """`StaticCartridgeLinker` `Check C7`: proves `DT-06` completeness, DAG acyclicity, `|argmin| == 1`, & `0` currency leaks."""
    diagnostics: list[str] = []

    try:
        dt06_states = verify_decision_table_completeness_and_safety(dt06_table)
        if dt06_states != 12:
            diagnostics.append(f"C7 violation: DT-06 verified {dt06_states} states, expected 12.")
    except Exception as exc:
        diagnostics.append(f"C7 DT-06 verification failed: {exc}")

    if _has_directed_cycle(upgrade_directed_edges):
        diagnostics.append("C7 violation: cycle detected in material upgrade graph.")

    if not material_tiers:
        diagnostics.append("C7 violation: material_tiers is empty.")
    seen_mat_pairs: set[tuple[int, str]] = set()
    for mt in material_tiers:
        if mt.cost_proxy_rank < 0:
            diagnostics.append(f"C7 violation: negative cost_proxy_rank {mt.cost_proxy_rank} on {mt.material_code}.")
        if not mt.material_lexorank.strip():
            diagnostics.append(f"C7 violation: blank material_lexorank on {mt.material_code}.")
        m_pair = (mt.cost_proxy_rank, mt.material_lexorank)
        if m_pair in seen_mat_pairs:
            diagnostics.append(f"C7 violation: duplicate material (rank, lexorank) {m_pair} on {mt.material_code}.")
        seen_mat_pairs.add(m_pair)
        if FORBIDDEN_V1_CURRENCY_RE.search(mt.v2_material_multiplier_key):
            diagnostics.append(
                f"C7 v1 currency leak in material hook {mt.material_code}: {mt.v2_material_multiplier_key!r}."
            )

    seen_app_pairs: dict[str, set[tuple[int, str]]] = {}
    for ar in application_ranks:
        if ar.family_preference_rank < 0:
            diagnostics.append(
                f"C7 violation: negative family_preference_rank {ar.family_preference_rank} on {ar.family_code}."
            )
        bucket = seen_app_pairs.setdefault(ar.application_archetype_code, set())
        a_pair = (ar.family_preference_rank, ar.family_lexorank)
        if a_pair in bucket:
            diagnostics.append(
                f"C7 violation: duplicate family rank {a_pair} in archetype {ar.application_archetype_code}."
            )
        bucket.add(a_pair)
        for h_val in (ar.base_sku_cost_code, ar.per_100mm_span_hook_code or ""):
            if h_val and FORBIDDEN_V1_CURRENCY_RE.search(h_val):
                diagnostics.append(f"C7 v1 currency leak in family hook {ar.family_code}: {h_val!r}.")

    seen_slot_pairs: dict[tuple[str, str, str], set[tuple[int, str]]] = {}
    for sp in slot_preferences:
        if sp.cost_proxy_rank < 0:
            diagnostics.append(
                f"C7 violation: negative slot cost_proxy_rank {sp.cost_proxy_rank} on {sp.family_code}.{sp.slot_id}."
            )
        if not sp.option_lexorank.strip():
            diagnostics.append(
                f"C7 violation: blank option_lexorank on {sp.family_code}.{sp.slot_id}.{sp.option_code_token}."
            )
        s_bucket = seen_slot_pairs.setdefault(
            (sp.family_code, sp.variant_partition_key, sp.slot_id),
            set(),
        )
        s_pair = (sp.cost_proxy_rank, sp.option_lexorank)
        if s_pair in s_bucket:
            diagnostics.append(
                f"C7 violation: duplicate (rank, lexorank) {s_pair} on {sp.family_code}.{sp.slot_id}."
            )
        s_bucket.add(s_pair)
        for text_val in (sp.pricing_hook.sku_cost_code, sp.pricing_hook.adder_formula_hook_id or ""):
            if text_val and FORBIDDEN_V1_CURRENCY_RE.search(text_val):
                diagnostics.append(
                    f"C7 v1 commercial firewall violation on {sp.family_code}.{sp.slot_id}: "
                    f"currency token in {text_val!r}."
                )

    return (len(diagnostics) == 0, tuple(diagnostics))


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
    "WALL1_CURRENCY_FORBIDDEN_RE",
    "assert_zero_v1_currency_in_hook_string",
    "build_canonical_dt06_material_track_table",
    "compute_material_track_penalty",
    "select_house_optimal_candidate",
    "select_house_optimal_candidate_per_family",
    "verify_check_c7_preferences_and_v1_firewall",
]

"""Pure Core Hexagon BrochureConstraintDRG v3.0 & Check C4/C8 Dead-Option Prover (`Q-SS-16`).

Coordinates (`RULE-03`):
- [Row 2: System of Intelligence + Row 5: System of Compliance x Col 1: Pure Python 3.12 Stdlib Decimal + DRG Kernel]
- Is It a Sidecar?: NO (`0` external SDKs, `0` floats, `0` tenant/domain strings; directly reuses
  `supply_decision_table_kernel.py` `DeclarativeDecisionTableAST` & `evaluate_decision_table_collect`).
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from itertools import product
from typing import Mapping
from uuid import UUID

from src.core.shared_kernel.primitives import JsonValue

from src.core.systems.decision_table_engine import (
    WILDCARD_TOKEN,
    DecisionHitPolicy,
    DecisionTableVerificationError,
    DeclarativeDecisionRule,
    DeclarativeDecisionTableAST,
    evaluate_decision_table_collect,
    verify_decision_table_completeness_and_safety,
)

MAX_GUARD_LINEAR_TERMS: int = 4
MAX_CARTESIAN_REACHABILITY_STATES: int = 25_000


class BrochureConsequentAction(StrEnum):
    ALLOW_COMBINATION = "ALLOW_COMBINATION"
    VETO_COMBINATION = "VETO_COMBINATION"
    CLAMP_PROCESS_BOUND = "CLAMP_PROCESS_BOUND"
    EMIT_MANDATORY_NOTE = "EMIT_MANDATORY_NOTE"
    REQUIRE_SLOT_OR_ACCESSORY = "REQUIRE_SLOT_OR_ACCESSORY"
    REQUIRE_COMPANION_FAMILY = "REQUIRE_COMPANION_FAMILY"


@dataclass(frozen=True, slots=True)
class DecimalIntervalBucket:
    min_inclusive: Decimal | None
    max_inclusive: Decimal | None
    min_strict: bool
    bucket_token: str
    max_strict: bool = False

    def contains(self, val: Decimal) -> bool:
        if self.min_inclusive is not None:
            if self.min_strict and val <= self.min_inclusive:
                return False
            if not self.min_strict and val < self.min_inclusive:
                return False
        if self.max_inclusive is not None:
            if self.max_strict and val >= self.max_inclusive:
                return False
            if not self.max_strict and val > self.max_inclusive:
                return False
        return True


@dataclass(frozen=True, slots=True)
class DecimalThresholdBucketSpec:
    """Stage 16-A1: Projects continuous Decimal param into discrete DRG fact token."""

    fact_column_key: str
    source_var_key: str
    unit_symbol: str
    missing_token: str
    buckets: tuple[DecimalIntervalBucket, ...]
    anchor_id: UUID

    def project(self, numeric_vars: Mapping[str, Decimal]) -> str:
        val = numeric_vars.get(self.source_var_key)
        if val is None:
            return self.missing_token
        for b in self.buckets:
            if b.contains(val):
                return b.bucket_token
        return self.missing_token


@dataclass(frozen=True, slots=True)
class LinearDimensionalGuardSpec:
    """Stage 16-A2: Enforces sum(coeff_i * var_i) + constant_offset >= 0."""

    guard_code: str
    unit_symbol: str
    terms: tuple[tuple[str, Decimal], ...]
    constant_offset: Decimal
    violation_message: str
    blame_slot_ids: tuple[str, ...]
    anchor_id: UUID

    def evaluate(self, numeric_vars: Mapping[str, Decimal]) -> bool:
        if len(self.terms) > MAX_GUARD_LINEAR_TERMS:
            raise ValueError(f"Guard {self.guard_code} exceeds max terms {MAX_GUARD_LINEAR_TERMS}")
        acc = self.constant_offset
        for var_key, coeff in self.terms:
            val = numeric_vars.get(var_key)
            if val is None:
                return True
            acc += coeff * val
        return acc >= Decimal("0")


@dataclass(frozen=True, slots=True)
class CompanionCardinalityLawSpec:
    """Stage 16-A3: Archetype-B companion channel & conductive earth-electrode sizing law."""

    law_code: str
    companion_family_codes: tuple[str, ...]
    primary_count_var: str
    min_companion_channels_mult: int
    earth_ref_extra_rods_non_metallic: int
    anchor_id: UUID

    def required_channels_and_rods(
        self, switching_points: int, *, vessel_wall_conductive: bool
    ) -> tuple[int, int]:
        min_channels = self.min_companion_channels_mult * switching_points
        extra_rod = 0 if vessel_wall_conductive else self.earth_ref_extra_rods_non_metallic
        return (min_channels, switching_points + extra_rod)


@dataclass(frozen=True, slots=True)
class FamilyBrochureConstraintBundle:
    family_code: str
    slot_domains: dict[str, tuple[str, ...]]
    fact_bucketers: tuple[DecimalThresholdBucketSpec, ...]
    linear_guards: tuple[LinearDimensionalGuardSpec, ...]
    companion_laws: tuple[CompanionCardinalityLawSpec, ...]
    veto_drg: DeclarativeDecisionTableAST | None
    clamp_drg: DeclarativeDecisionTableAST | None
    obligation_drg: DeclarativeDecisionTableAST | None
    rule_blame_by_code: dict[str, tuple[str, ...]]

    def to_dict(self) -> dict[str, JsonValue]:
        return {
            "family_code": self.family_code,
            "slot_domains": {k: list(v) for k, v in self.slot_domains.items()},
            "fact_bucketers": [
                {
                    "fact_column_key": b.fact_column_key,
                    "source_var_key": b.source_var_key,
                    "unit_symbol": b.unit_symbol,
                    "missing_token": b.missing_token,
                    "anchor_id": str(b.anchor_id),
                    "buckets": [
                        {
                            "min_inclusive": str(iv.min_inclusive) if iv.min_inclusive is not None else None,
                            "max_inclusive": str(iv.max_inclusive) if iv.max_inclusive is not None else None,
                            "min_strict": iv.min_strict,
                            "max_strict": iv.max_strict,
                            "bucket_token": iv.bucket_token,
                        }
                        for iv in b.buckets
                    ],
                }
                for b in self.fact_bucketers
            ],
            "linear_guards": [
                {
                    "guard_code": lg.guard_code,
                    "unit_symbol": lg.unit_symbol,
                    "terms": [[k, str(c)] for k, c in lg.terms],
                    "constant_offset": str(lg.constant_offset),
                    "violation_message": lg.violation_message,
                    "blame_slot_ids": list(lg.blame_slot_ids),
                    "anchor_id": str(lg.anchor_id),
                }
                for lg in self.linear_guards
            ],
            "veto_drg": self.veto_drg.to_dict() if self.veto_drg else None,
            "clamp_drg": self.clamp_drg.to_dict() if self.clamp_drg else None,
            "obligation_drg": self.obligation_drg.to_dict() if self.obligation_drg else None,
            "rule_blame_by_code": {k: list(v) for k, v in self.rule_blame_by_code.items()},
        }


@dataclass(frozen=True, slots=True)
class BrochureConstraintEvalResult:
    admissible: bool
    violated_rule_codes: tuple[str, ...]
    blame_slot_ids: tuple[str, ...]
    clamped_max_temp_c: Decimal | None
    clamped_max_pressure_bar: Decimal | None
    mandatory_engineering_notes: tuple[str, ...]
    required_slot_overrides: tuple[tuple[str, str], ...]
    required_companion_families: tuple[str, ...]


def _eval_table_tolerant(
    table: DeclarativeDecisionTableAST,
    facts: Mapping[str, str],
) -> tuple[DeclarativeDecisionRule, ...]:
    filled: dict[str, str] = {}
    for ax_name, allowed_tokens in table.input_axes:
        if ax_name not in facts:
            return ()
        val = str(facts[ax_name])
        if val not in allowed_tokens:
            return ()
        filled[ax_name] = val
    if table.hit_policy is DecisionHitPolicy.COLLECT_SET:
        ordered = sorted(table.rules, key=lambda r: (r.rule_lexorank, r.rule_id))
        vec = tuple(filled[ax_name] for ax_name, _ in table.input_axes)
        return tuple(r for r in ordered if r.matches(vec))
    return evaluate_decision_table_collect(table, filled)


def evaluate_family_brochure_constraints(
    bundle: FamilyBrochureConstraintBundle,
    *,
    slot_assignment: Mapping[str, str],
    numeric_vars: Mapping[str, Decimal],
) -> BrochureConstraintEvalResult:
    """< 1 ms pure Decimal + Q-SS-07 DRG evaluation returning vetoes, clamps, auto-notes & blame."""
    facts: dict[str, str] = dict(slot_assignment)
    for bucketer in bundle.fact_bucketers:
        facts[bucketer.fact_column_key] = bucketer.project(numeric_vars)

    violated: list[str] = []
    blame: list[str] = []

    for lg in bundle.linear_guards:
        if not lg.evaluate(numeric_vars):
            violated.append(lg.guard_code)
            for s_id in lg.blame_slot_ids:
                if s_id not in blame:
                    blame.append(s_id)

    if bundle.veto_drg is not None:
        for rule in _eval_table_tolerant(bundle.veto_drg, facts):
            if rule.action_code == BrochureConsequentAction.VETO_COMBINATION.value:
                violated.append(rule.rule_id)
                for s_id in bundle.rule_blame_by_code.get(rule.rule_id, ()):
                    if s_id not in blame:
                        blame.append(s_id)

    clamp_t: Decimal | None = None
    clamp_p: Decimal | None = None
    if bundle.clamp_drg is not None:
        for rule in _eval_table_tolerant(bundle.clamp_drg, facts):
            extra = dict(rule.extra_outputs)
            if extra.get("max_temp_c"):
                val_t = Decimal(extra["max_temp_c"])
                clamp_t = val_t if clamp_t is None else min(clamp_t, val_t)
            if extra.get("max_pressure_bar"):
                val_p = Decimal(extra["max_pressure_bar"])
                clamp_p = val_p if clamp_p is None else min(clamp_p, val_p)

    notes: list[str] = []
    req_slots: list[tuple[str, str]] = []
    req_companions: list[str] = []
    if bundle.obligation_drg is not None:
        for rule in _eval_table_tolerant(bundle.obligation_drg, facts):
            extra = dict(rule.extra_outputs)
            act = rule.action_code
            if act == BrochureConsequentAction.EMIT_MANDATORY_NOTE.value and extra.get("note"):
                notes.append(extra["note"])
            elif act == BrochureConsequentAction.REQUIRE_SLOT_OR_ACCESSORY.value:
                t_slot = extra.get("target_slot", "")
                req_tok = extra.get("required_token", "")
                if t_slot and req_tok:
                    req_slots.append((t_slot, req_tok))
                    if slot_assignment.get(t_slot) not in (None, req_tok):
                        violated.append(rule.rule_id)
                        if t_slot not in blame:
                            blame.append(t_slot)
            elif act == BrochureConsequentAction.REQUIRE_COMPANION_FAMILY.value and extra.get("companion_family"):
                req_companions.append(extra["companion_family"])

    return BrochureConstraintEvalResult(
        admissible=(len(violated) == 0),
        violated_rule_codes=tuple(violated),
        blame_slot_ids=tuple(blame),
        clamped_max_temp_c=clamp_t,
        clamped_max_pressure_bar=clamp_p,
        mandatory_engineering_notes=tuple(notes),
        required_slot_overrides=tuple(req_slots),
        required_companion_families=tuple(req_companions),
    )


def verify_family_drg_checks_c4_and_c8(
    bundle: FamilyBrochureConstraintBundle,
) -> tuple[bool, tuple[str, ...]]:
    """In-loop Agent 4 & Stage W9 Prover: verifies Check C8 (types/DRG) + Check C4 (0 dead options)."""
    diagnostics: list[str] = []
    fact_domains: dict[str, tuple[str, ...]] = {
        b.fact_column_key: tuple(dict.fromkeys([b.missing_token, *(iv.bucket_token for iv in b.buckets)]))
        for b in bundle.fact_bucketers
    }
    valid_cols = set(bundle.slot_domains.keys()) | set(fact_domains.keys())

    for lg in bundle.linear_guards:
        if len(lg.terms) > MAX_GUARD_LINEAR_TERMS:
            diagnostics.append(f"C8_LINEAR_GUARD_TOO_WIDE:{lg.guard_code}")

    for tbl in (bundle.veto_drg, bundle.clamp_drg, bundle.obligation_drg):
        if tbl is None:
            continue
        try:
            verify_decision_table_completeness_and_safety(tbl)
        except DecisionTableVerificationError as exc:
            diagnostics.append(f"C8_DRG_VERIFICATION_FAILED:{exc}")
            continue
        for ax_name, ax_tokens in tbl.input_axes:
            if ax_name not in valid_cols:
                diagnostics.append(f"C8_UNKNOWN_SYMBOL:{tbl.table_id}:{ax_name}")
            elif ax_name in bundle.slot_domains:
                unknown_toks = set(ax_tokens) - set(bundle.slot_domains[ax_name])
                if unknown_toks:
                    diagnostics.append(f"C8_UNKNOWN_TOKENS:{tbl.table_id}:{ax_name}:{sorted(unknown_toks)}")

    if diagnostics:
        return (False, tuple(diagnostics))

    # Check C4: Bucket-aware, support-projected finite-domain per-option reachability
    active_slots_set: set[str] = set()
    for tbl in (bundle.veto_drg, bundle.obligation_drg):
        if tbl is None:
            continue
        for idx, (ax_name, _) in enumerate(tbl.input_axes):
            if ax_name in bundle.slot_domains:
                if any(r.condition_vector[idx] != WILDCARD_TOKEN for r in tbl.rules):
                    active_slots_set.add(ax_name)
        for r in tbl.rules:
            extra = dict(r.extra_outputs)
            tgt = extra.get("target_slot")
            if tgt and tgt in bundle.slot_domains:
                active_slots_set.add(tgt)

    ordered_slots = tuple(s for s in bundle.slot_domains.keys() if s in active_slots_set)
    if not ordered_slots:
        return (True, ())

    total_space = 1
    for s in ordered_slots:
        total_space *= max(1, len(bundle.slot_domains[s]))
    if total_space > MAX_CARTESIAN_REACHABILITY_STATES:
        diagnostics.append(f"C4_SUPPORT_SPACE_EXCEEDS_BOUND_REQUIRES_STEWARD_REVIEW:{total_space}")
        return (False, tuple(diagnostics))

    default_slot_fill = {
        s: toks[0] for s, toks in bundle.slot_domains.items() if toks and s not in active_slots_set
    }
    reachable_by_slot: dict[str, set[str]] = {s: set() for s in ordered_slots}
    for combo in product(*(bundle.slot_domains[s] for s in ordered_slots)):
        assign = dict(default_slot_fill) | dict(zip(ordered_slots, combo, strict=True))
        res = evaluate_family_brochure_constraints(bundle, slot_assignment=assign, numeric_vars={})
        if res.admissible:
            for s, tok in zip(ordered_slots, combo, strict=True):
                reachable_by_slot[s].add(tok)

    for s in ordered_slots:
        dead = set(bundle.slot_domains[s]) - reachable_by_slot[s]
        if dead:
            diagnostics.append(f"C4_DEAD_UNREACHABLE_OPTIONS:{s}:{sorted(dead)}")
    return (len(diagnostics) == 0, tuple(diagnostics))

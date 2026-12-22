"""Ring 1 Stateless Decision-Table Engine & Completeness Verifier (`src/core/systems/decision_table_engine.py`).

Pure Python stdlib + `shared_kernel` symbolic engine (`0` external SDKs, `0` floats, `0` domain/tenant strings);
verifies Cartesian completeness, `UNIQUE` hit disjointness, and `RED` safety-veto non-compensation at compile time.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from itertools import product

from src.core.shared_kernel.primitives import (
    SlotEpistemicModality,
    TrafficLightAttention,
)

WILDCARD_TOKEN: str = "*"

type ConditionCell = str | frozenset[str]


class DecisionHitPolicy(StrEnum):
    """DMN-aligned hit policy (`UNIQUE`, `FIRST`, `COLLECT_SET`, & `SAFETY_MONOTONE_MINIMUM`)."""

    UNIQUE = "UNIQUE"
    FIRST = "FIRST"
    COLLECT_SET = "COLLECT_SET"
    SAFETY_MONOTONE_MINIMUM = "SAFETY_MONOTONE_MINIMUM"


_ATTENTION_SAFETY_RANK: dict[TrafficLightAttention, int] = {
    TrafficLightAttention.RED: 0,
    TrafficLightAttention.AMBER_RATIFIED_HOLD: 1,
    TrafficLightAttention.AMBER: 2,
    TrafficLightAttention.GREEN: 3,
}


class DecisionTableVerificationError(ValueError):
    """Raised at compile/lowering time if a decision table has gaps, overlaps, or weakened safety vetoes."""


def _cell_matches(cond_cell: ConditionCell, observed_token: str) -> bool:
    if isinstance(cond_cell, frozenset):
        return WILDCARD_TOKEN in cond_cell or observed_token in cond_cell
    return cond_cell == WILDCARD_TOKEN or cond_cell == observed_token


def _serialize_cell(cond_cell: ConditionCell) -> str | list[str]:
    if isinstance(cond_cell, frozenset):
        return sorted(cond_cell)
    return cond_cell


@dataclass(frozen=True, slots=True)
class DeclarativeDecisionRule:
    """Single row of a declarative decision table mapping discrete condition tokens to modality + attention."""

    rule_id: str
    condition_vector: tuple[ConditionCell, ...]
    output_modality: SlotEpistemicModality
    output_attention: TrafficLightAttention
    action_code: str
    rationale: str = ""
    rule_lexorank: str = "0010"
    extra_outputs: tuple[tuple[str, str], ...] = ()

    def matches(self, input_vector: tuple[str, ...]) -> bool:
        if len(self.condition_vector) != len(input_vector):
            return False
        return all(
            _cell_matches(cond_tok, obs_tok)
            for cond_tok, obs_tok in zip(self.condition_vector, input_vector)
        )

    def to_dict(self) -> dict[str, object]:
        return {
            "rule_id": self.rule_id,
            "rule_lexorank": self.rule_lexorank,
            "condition_vector": [_serialize_cell(c) for c in self.condition_vector],
            "output_modality": self.output_modality.value,
            "output_attention": self.output_attention.value,
            "action_code": self.action_code,
            "extra_outputs": dict(self.extra_outputs),
            "rationale": self.rationale,
        }


@dataclass(frozen=True, slots=True)
class DeclarativeDecisionTableAST:
    """Pointer-free declarative decision table AST."""

    table_id: str
    hit_policy: DecisionHitPolicy
    input_axes: tuple[tuple[str, tuple[str, ...]], ...]
    rules: tuple[DeclarativeDecisionRule, ...]

    def to_dict(self) -> dict[str, object]:
        return {
            "table_id": self.table_id,
            "hit_policy": self.hit_policy.value,
            "input_axes": [
                {"axis_name": ax_name, "allowed_tokens": list(tokens)}
                for ax_name, tokens in self.input_axes
            ],
            "rules": [r.to_dict() for r in self.rules],
        }


def verify_decision_table_completeness_and_safety(
    table: DeclarativeDecisionTableAST,
    *,
    safety_veto_axis_index: int | None = None,
    safety_veto_token: str | None = None,
) -> int:
    """Proves `100%` Cartesian coverage, `UNIQUE` disjointness, and `RED` non-compensatory veto preservation."""
    if not table.input_axes:
        raise DecisionTableVerificationError(f"Decision table '{table.table_id}' has zero input axes.")
    if not table.rules:
        raise DecisionTableVerificationError(f"Decision table '{table.table_id}' has zero rules.")

    axis_domains: list[tuple[str, ...]] = []
    for ax_name, domain_tokens in table.input_axes:
        if not ax_name or not domain_tokens:
            raise DecisionTableVerificationError(
                f"Decision table '{table.table_id}' axis '{ax_name}' must have >= 1 domain token."
            )
        axis_domains.append(domain_tokens)

    expected_arity = len(axis_domains)
    for rule in table.rules:
        if len(rule.condition_vector) != expected_arity:
            raise DecisionTableVerificationError(
                f"Rule '{rule.rule_id}' in '{table.table_id}' has arity {len(rule.condition_vector)}, "
                f"expected {expected_arity}."
            )
        for idx, tok in enumerate(rule.condition_vector):
            if isinstance(tok, frozenset):
                if not tok:
                    raise DecisionTableVerificationError(
                        f"Rule '{rule.rule_id}' in '{table.table_id}' has empty frozenset on axis {idx}."
                    )
                for elem in tok:
                    if elem != WILDCARD_TOKEN and elem not in axis_domains[idx]:
                        raise DecisionTableVerificationError(
                            f"Rule '{rule.rule_id}' in '{table.table_id}' uses unknown token '{elem}' on axis {idx}."
                        )
            elif tok != WILDCARD_TOKEN and tok not in axis_domains[idx]:
                raise DecisionTableVerificationError(
                    f"Rule '{rule.rule_id}' in '{table.table_id}' uses unknown token '{tok}' on axis {idx}."
                )

    # A veto that points at no axis, or names a token the axis cannot take, would never fire:
    # the proof below would be skipped while looking as if it had passed.
    if (safety_veto_axis_index is None) != (safety_veto_token is None):
        raise DecisionTableVerificationError(
            f"SAFETY_VETO_ARGUMENTS_INCOMPLETE '{table.table_id}': axis index and token must be given together."
        )
    if safety_veto_axis_index is not None and safety_veto_token is not None:
        if isinstance(safety_veto_axis_index, bool) or not (0 <= safety_veto_axis_index < expected_arity):
            raise DecisionTableVerificationError(
                f"SAFETY_VETO_AXIS_OUT_OF_RANGE '{table.table_id}': index {safety_veto_axis_index} "
                f"with {expected_arity} axes."
            )
        if safety_veto_token not in axis_domains[safety_veto_axis_index]:
            raise DecisionTableVerificationError(
                f"SAFETY_VETO_TOKEN_NOT_IN_AXIS_DOMAIN '{table.table_id}': '{safety_veto_token}' "
                f"on axis {safety_veto_axis_index}."
            )
        if table.hit_policy is DecisionHitPolicy.COLLECT_SET:
            raise DecisionTableVerificationError(
                f"SAFETY_VETO_NOT_PROVABLE_FOR_COLLECT_SET '{table.table_id}': a COLLECT_SET table "
                "has no single winning rule to hold to RED."
            )

    if table.hit_policy is DecisionHitPolicy.COLLECT_SET:
        seen_rule_keys: set[tuple[str, str]] = set()
        for rule in table.rules:
            r_key = (rule.rule_lexorank, rule.rule_id)
            if r_key in seen_rule_keys:
                raise DecisionTableVerificationError(
                    f"DUPLICATE_COLLECT_RULE '{table.table_id}': duplicate rule key {r_key}."
                )
            seen_rule_keys.add(r_key)
        return 0

    verified_states = 0
    for state_vec in product(*axis_domains):
        matched_rules = [r for r in table.rules if r.matches(state_vec)]
        if not matched_rules:
            raise DecisionTableVerificationError(
                f"INCOMPLETE_DECISION_TABLE '{table.table_id}': uncovered input state {state_vec}."
            )
        if table.hit_policy is DecisionHitPolicy.UNIQUE and len(matched_rules) > 1:
            ids = [r.rule_id for r in matched_rules]
            raise DecisionTableVerificationError(
                f"OVERLAPPING_UNIQUE_RULES '{table.table_id}': state {state_vec} matched {ids}."
            )
        winner = (
            min(matched_rules, key=lambda r: _ATTENTION_SAFETY_RANK[r.output_attention])
            if table.hit_policy is DecisionHitPolicy.SAFETY_MONOTONE_MINIMUM
            else matched_rules[0]
        )
        if (
            safety_veto_axis_index is not None
            and safety_veto_token is not None
            and 0 <= safety_veto_axis_index < expected_arity
            and state_vec[safety_veto_axis_index] == safety_veto_token
            and winner.output_attention is not TrafficLightAttention.RED
        ):
            raise DecisionTableVerificationError(
                f"SAFETY_BACKDOOR_FORBIDDEN '{table.table_id}': rule '{winner.rule_id}' weakened "
                f"safety veto state {state_vec} to '{winner.output_attention.value}'."
            )
        verified_states += 1

    return verified_states


def _validate_observed_input_tuple(
    table: DeclarativeDecisionTableAST,
    observed_inputs: Mapping[str, str],
) -> tuple[str, ...]:
    vec: list[str] = []
    for ax_name, allowed_tokens in table.input_axes:
        if ax_name not in observed_inputs:
            raise DecisionTableVerificationError(
                f"Missing required input axis '{ax_name}' for decision table '{table.table_id}'."
            )
        val = str(observed_inputs[ax_name])
        if val not in allowed_tokens:
            raise DecisionTableVerificationError(
                f"Input '{val}' on axis '{ax_name}' is outside domain {allowed_tokens} in '{table.table_id}'."
            )
        vec.append(val)
    return tuple(vec)


def evaluate_decision_table(
    table: DeclarativeDecisionTableAST,
    observed_inputs: Mapping[str, str],
) -> DeclarativeDecisionRule:
    """Evaluates a verified single-hit `DeclarativeDecisionTableAST` in pure CPU."""
    input_tuple = _validate_observed_input_tuple(table, observed_inputs)
    matches = [r for r in table.rules if r.matches(input_tuple)]
    if not matches:
        raise DecisionTableVerificationError(
            f"No matching rule in '{table.table_id}' for state {input_tuple}."
        )
    if table.hit_policy is DecisionHitPolicy.UNIQUE and len(matches) > 1:
        raise DecisionTableVerificationError(
            f"Ambiguous UNIQUE hit in '{table.table_id}' for state {input_tuple}."
        )
    if table.hit_policy is DecisionHitPolicy.SAFETY_MONOTONE_MINIMUM:
        return min(matches, key=lambda r: _ATTENTION_SAFETY_RANK[r.output_attention])
    return matches[0]


def evaluate_decision_table_collect(
    table: DeclarativeDecisionTableAST,
    observed_inputs: Mapping[str, str],
) -> tuple[DeclarativeDecisionRule, ...]:
    """Evaluates a `COLLECT_SET` decision table in deterministic `(rule_lexorank, rule_id)` order."""
    if table.hit_policy is not DecisionHitPolicy.COLLECT_SET:
        return (evaluate_decision_table(table, observed_inputs),)
    input_tuple = _validate_observed_input_tuple(table, observed_inputs)
    ordered = sorted(table.rules, key=lambda r: (r.rule_lexorank, r.rule_id))
    deduped: list[DeclarativeDecisionRule] = []
    seen_actions: set[str] = set()
    for rule in ordered:
        if rule.matches(input_tuple) and rule.action_code not in seen_actions:
            seen_actions.add(rule.action_code)
            deduped.append(rule)
    return tuple(deduped)

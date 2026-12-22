"""Pure Core Hexagon contracts for `Q-SS-25` Sentence-Pill Rule Studio & Boundary Witness Prover.

Coordinates (`RULE-03`):
- [Row 2: System of Intelligence + Row 5: System of Compliance x Col 1: Pure Python 3.12 Symbolic Kernel]
- Is It a Sidecar?: NO (`0` SDKs, `0` floats, `0` tenant/domain literals — `FG-01` & `FG-09`).
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
import re
from typing import Mapping, Sequence

from src.core.contexts.catalog_stewardship.safety_engineering.brochure_constraint_drg import DecimalIntervalBucket
from src.core.shared_kernel.identity_and_governance import GovernanceLane
from src.core.shared_kernel.wall1_commercial_scrubber import WALL1_FORBIDDEN_COMMERCIAL_RE

_CURRENCY_FORBIDDEN_RE = WALL1_FORBIDDEN_COMMERCIAL_RE

# HEAD-BUG-17a: Any boilerplate note or companion rule mentioning statutory, hazardous-area,
# safety barrier, pressure/metallurgy derating, or SIL/NACE compliance MUST escalate to Lane 2!
_SAFETY_OR_STATUTORY_BOILERPLATE_RE: re.Pattern[str] = re.compile(
    r"\b(?:PESO|IBR|ATEX|IECEx|SIL[\s\-]?[123]|NACE|MR0175|EX[\s\-]?D|EX[\s\-]?IA|INTRINSIC(?:ALLY)?\s+SAFE|"
    r"FLAMEPROOF|EXPLOSION[\s\-]?PROOF|ZENER\s+BARRIER|GALVANIC\s+ISOLATOR|SAFETY\s+BARRIER|"
    r"HYDRO[\s\-]?TEST|RADIOGRAPHY|PMI|NDE|PRESSURE\s+DERAT|CORROSION\s+ALLOWANCE|HAZARDOUS\s+AREA|ZONE\s*[012])\b",
    re.IGNORECASE | re.ASCII,
)


class StewardRuleIntentKind(StrEnum):
    BLOCK_INCOMPATIBLE_COMBO = "BLOCK_INCOMPATIBLE_COMBO"
    CLAMP_PROCESS_OR_SPAN_BOUND = "CLAMP_PROCESS_OR_SPAN_BOUND"
    ADD_MANDATORY_NOTE_OR_OPTION = "ADD_MANDATORY_NOTE_OR_OPTION"
    REQUIRE_COMPANION_INSTRUMENT = "REQUIRE_COMPANION_INSTRUMENT"
    INVITE_CUSTOM_ESCAPE_O = "INVITE_CUSTOM_ESCAPE_O"


class ThresholdOperator(StrEnum):
    GT = ">"
    GTE = ">="
    LT = "<"
    LTE = "<="


@dataclass(frozen=True, slots=True)
class DiscreteSlotConditionPill:
    slot_id: str
    is_negated_except: bool
    selected_tokens: tuple[str, ...]

    def to_dict(self) -> dict[str, object]:
        return {
            "slot_id": self.slot_id,
            "is_negated_except": self.is_negated_except,
            "selected_tokens": list(self.selected_tokens),
        }


@dataclass(frozen=True, slots=True)
class ContinuousThresholdConditionPill:
    source_var_key: str
    operator: ThresholdOperator
    threshold_value: Decimal
    unit_symbol: str

    def to_dict(self) -> dict[str, object]:
        return {
            "source_var_key": self.source_var_key,
            "operator": self.operator.value,
            "threshold_value": str(self.threshold_value),
            "unit_symbol": self.unit_symbol,
        }


@dataclass(frozen=True, slots=True)
class RuleSentencePillProjection:
    """1:1 lossless human-editable pill representation (zero raw JSON/AST exposed in UI)."""

    family_code: str
    intent_kind: StewardRuleIntentKind
    slot_conditions: tuple[DiscreteSlotConditionPill, ...]
    threshold_conditions: tuple[ContinuousThresholdConditionPill, ...]
    consequent_note_or_token: str
    target_or_blame_slot_ids: tuple[str, ...]
    eligible_substrate_tokens: tuple[str, ...] = ()
    adds_mandatory_slot_token: bool = False

    def to_dict(self) -> dict[str, object]:
        return {
            "family_code": self.family_code,
            "intent_kind": self.intent_kind.value,
            "slot_conditions": [s.to_dict() for s in self.slot_conditions],
            "threshold_conditions": [t.to_dict() for t in self.threshold_conditions],
            "consequent_note_or_token": self.consequent_note_or_token,
            "target_or_blame_slot_ids": list(self.target_or_blame_slot_ids),
            "eligible_substrate_tokens": list(self.eligible_substrate_tokens),
            "adds_mandatory_slot_token": self.adds_mandatory_slot_token,
        }


@dataclass(frozen=True, slots=True)
class BoundaryWitnessCase:
    witness_label: str
    sample_inputs_summary: str
    rule_fires: bool
    resulting_outcome_text: str

    def to_dict(self) -> dict[str, object]:
        return {
            "witness_label": self.witness_label,
            "sample_inputs_summary": self.sample_inputs_summary,
            "rule_fires": self.rule_fires,
            "resulting_outcome_text": self.resulting_outcome_text,
        }


def classify_rule_intent_governance_lane(pill: RuleSentencePillProjection) -> GovernanceLane:
    """Automatic `Q-SS-24` safety-lane router: notes/companions -> `Lane 1`; vetoes/clamps/`'O'` -> `Lane 2`."""
    if _CURRENCY_FORBIDDEN_RE.search(pill.consequent_note_or_token):
        raise ValueError("CHECK_C7_CURRENCY_FORBIDDEN_IN_V1_RULE")
    if pill.intent_kind == StewardRuleIntentKind.INVITE_CUSTOM_ESCAPE_O and not pill.eligible_substrate_tokens:
        raise ValueError("ESCAPE_O_REQUIRES_EXPLICIT_SUBSTRATE_WHITELIST")

    if pill.intent_kind in (
        StewardRuleIntentKind.BLOCK_INCOMPATIBLE_COMBO,
        StewardRuleIntentKind.CLAMP_PROCESS_OR_SPAN_BOUND,
        StewardRuleIntentKind.INVITE_CUSTOM_ESCAPE_O,
    ):
        return GovernanceLane.LANE_2_SAFETY_DISTINCT_2KEY

    if pill.intent_kind == StewardRuleIntentKind.ADD_MANDATORY_NOTE_OR_OPTION and pill.adds_mandatory_slot_token:
        return GovernanceLane.LANE_2_SAFETY_DISTINCT_2KEY

    if pill.intent_kind in (
        StewardRuleIntentKind.ADD_MANDATORY_NOTE_OR_OPTION,
        StewardRuleIntentKind.REQUIRE_COMPANION_INSTRUMENT,
    ):
        if _SAFETY_OR_STATUTORY_BOILERPLATE_RE.search(pill.consequent_note_or_token):
            return GovernanceLane.LANE_2_SAFETY_DISTINCT_2KEY
        return GovernanceLane.LANE_1_ROUTINE_STEWARD_1KEY

    raise ValueError(f"UNRECOGNIZED_STEWARD_RULE_INTENT: {pill.intent_kind!r}")


def refine_disjoint_decimal_buckets(
    existing_cutpoints: Sequence[tuple[Decimal, bool, bool]],
    new_threshold: Decimal,
    operator: ThresholdOperator,
) -> tuple[DecimalIntervalBucket, ...]:
    """Invisibly partitions `(-inf, +inf)` into exact `0`-gap disjoint `DecimalIntervalBucket`s."""
    splits: dict[Decimal, tuple[bool, bool]] = {
        val: (below_lt, above_gt) for val, below_lt, above_gt in existing_cutpoints
    }
    prev_below, prev_above = splits.get(new_threshold, (False, False))
    new_below = operator in (ThresholdOperator.LT, ThresholdOperator.GTE)
    new_above = operator in (ThresholdOperator.GT, ThresholdOperator.LTE)
    splits[new_threshold] = (prev_below or new_below, prev_above or new_above)

    buckets: list[DecimalIntervalBucket] = []
    cur_min: Decimal | None = None
    cur_min_strict = False

    for idx, (cut_val, (below_lt, above_gt)) in enumerate(sorted(splits.items(), key=lambda kv: kv[0])):
        if below_lt and above_gt:
            buckets.append(
                DecimalIntervalBucket(
                    min_inclusive=cur_min,
                    max_inclusive=cut_val,
                    min_strict=cur_min_strict,
                    bucket_token=f"BAND_{idx:02d}_LT_{cut_val}",
                    max_strict=True,
                )
            )
            buckets.append(
                DecimalIntervalBucket(
                    min_inclusive=cut_val,
                    max_inclusive=cut_val,
                    min_strict=False,
                    bucket_token=f"BAND_{idx:02d}_EQ_{cut_val}",
                    max_strict=False,
                )
            )
            cur_min, cur_min_strict = cut_val, True
        elif below_lt:
            buckets.append(
                DecimalIntervalBucket(
                    min_inclusive=cur_min,
                    max_inclusive=cut_val,
                    min_strict=cur_min_strict,
                    bucket_token=f"BAND_{idx:02d}_LT_{cut_val}",
                    max_strict=True,
                )
            )
            cur_min, cur_min_strict = cut_val, False
        else:
            buckets.append(
                DecimalIntervalBucket(
                    min_inclusive=cur_min,
                    max_inclusive=cut_val,
                    min_strict=cur_min_strict,
                    bucket_token=f"BAND_{idx:02d}_LE_{cut_val}",
                    max_strict=False,
                )
            )
            cur_min, cur_min_strict = cut_val, True

    buckets.append(
        DecimalIntervalBucket(
            min_inclusive=cur_min,
            max_inclusive=None,
            min_strict=cur_min_strict,
            bucket_token=f"BAND_{len(splits):02d}_TAIL_FROM_{cur_min}",
            max_strict=False,
        )
    )
    return tuple(buckets)


def synthesize_four_point_boundary_witnesses(
    pill: RuleSentencePillProjection,
    closed_slot_domains: Mapping[str, Sequence[str]],
) -> tuple[BoundaryWitnessCase, ...]:
    """Generates deterministic Before/At/Complement/Polarity test rows (`0` LLM calls)."""
    witnesses: list[BoundaryWitnessCase] = []
    epsilon = Decimal("1")

    if pill.threshold_conditions:
        tc = pill.threshold_conditions[0]
        if tc.operator == ThresholdOperator.GT:
            safe_val, trig_val = tc.threshold_value, tc.threshold_value + epsilon
        elif tc.operator == ThresholdOperator.GTE:
            safe_val, trig_val = tc.threshold_value - epsilon, tc.threshold_value
        elif tc.operator == ThresholdOperator.LT:
            safe_val, trig_val = tc.threshold_value, tc.threshold_value - epsilon
        else:
            safe_val, trig_val = tc.threshold_value + epsilon, tc.threshold_value

        witnesses.append(
            BoundaryWitnessCase(
                witness_label="SAFE_SIDE_BOUNDARY",
                sample_inputs_summary=f"{tc.source_var_key} = {safe_val} {tc.unit_symbol} (matching slots)",
                rule_fires=False,
                resulting_outcome_text="Rule does NOT fire (baseline behavior preserved)",
            )
        )
        witnesses.append(
            BoundaryWitnessCase(
                witness_label="TRIGGER_BOUNDARY",
                sample_inputs_summary=f"{tc.source_var_key} = {trig_val} {tc.unit_symbol} (matching slots)",
                rule_fires=True,
                resulting_outcome_text=f"Fires {pill.intent_kind.value}: {pill.consequent_note_or_token}",
            )
        )
    else:
        witnesses.append(
            BoundaryWitnessCase(
                witness_label="SAFE_SIDE_BOUNDARY",
                sample_inputs_summary="Unmatched baseline slot assignment",
                rule_fires=False,
                resulting_outcome_text="Rule does NOT fire (baseline behavior preserved)",
            )
        )
        witnesses.append(
            BoundaryWitnessCase(
                witness_label="TRIGGER_BOUNDARY",
                sample_inputs_summary="Matching selected slot condition",
                rule_fires=True,
                resulting_outcome_text=f"Fires {pill.intent_kind.value}: {pill.consequent_note_or_token}",
            )
        )

    if pill.slot_conditions:
        sc = pill.slot_conditions[0]
        domain = tuple(closed_slot_domains.get(sc.slot_id, ()))
        selected_set = set(sc.selected_tokens)
        complement_tokens = [t for t in domain if t not in selected_set]
        if sc.is_negated_except and sc.selected_tokens:
            # For an "EXCEPT X" rule, show the exempt token itself does NOT fire!
            exempt_tok = sc.selected_tokens[0]
            witnesses.append(
                BoundaryWitnessCase(
                    witness_label="COMPLEMENT_BRANCH",
                    sample_inputs_summary=f"{sc.slot_id} = {exempt_tok!r} (exempt exception)",
                    rule_fires=False,
                    resulting_outcome_text="Unaffected (exempt from rule)",
                )
            )
        elif complement_tokens:
            comp_tok = complement_tokens[0]
            witnesses.append(
                BoundaryWitnessCase(
                    witness_label="COMPLEMENT_BRANCH",
                    sample_inputs_summary=f"{sc.slot_id} = {comp_tok!r}",
                    rule_fires=False,
                    resulting_outcome_text="Unaffected (outside selected slot condition)",
                )
            )
        else:
            witnesses.append(
                BoundaryWitnessCase(
                    witness_label="COMPLEMENT_BRANCH",
                    sample_inputs_summary="Complement slot branch",
                    rule_fires=False,
                    resulting_outcome_text="Unaffected (exempt from rule)",
                )
            )
    else:
        witnesses.append(
            BoundaryWitnessCase(
                witness_label="COMPLEMENT_BRANCH",
                sample_inputs_summary="All untargeted slot branches",
                rule_fires=False,
                resulting_outcome_text="Unaffected across untargeted slots",
            )
        )

    witnesses.append(
        BoundaryWitnessCase(
            witness_label="POLARITY_CANARY",
            sample_inputs_summary="All non-targeted standard catalog combinations (Check C4)",
            rule_fires=False,
            resulting_outcome_text="0 printed catalog tokens bricked; baseline options remain reachable",
        )
    )
    return tuple(witnesses)

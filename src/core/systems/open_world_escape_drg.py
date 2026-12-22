"""Pure Core Hexagon 'Consult Factory / On Request' Open-World ('O') Escape DRG (`Q-SS-17` / `Q-DS-14` / `Q-DS-49`).

Coordinates (`RULE-03`):
- [Row 2: System of Intelligence + Row 5: System of Compliance x Col 1: Ring-1 Pure Python 3.12 Stdlib DRG Evaluator]
- Is It a Sidecar?: NO (`0` external SDKs, `0` floats, `0` math, `0` Any, `0` tenant/domain strings).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from uuid import UUID

from src.core.shared_kernel.custom_engineering_signoff import (
    EscapeEscalationTier as EscapeEscalationTier,
)
from src.core.systems.decision_table_engine import (
    DecisionHitPolicy,
    DecisionTableVerificationError,
    DeclarativeDecisionTableAST,
    evaluate_decision_table_collect,
)

OPEN_WORLD_ESCAPE_LITERAL: str = "O"


class ClauseCompileDisposition(StrEnum):
    INVITED_CUSTOM_OPTION_O = "INVITED_CUSTOM_OPTION_O"
    INVITED_BOUNDARY_EXTENSION_O = "INVITED_BOUNDARY_EXTENSION_O"
    COMPILE_TIME_UNPARSEABLE_QUARANTINE = "COMPILE_TIME_UNPARSEABLE_QUARANTINE"


@dataclass(frozen=True, slots=True)
class EscapeRuleMetadata:
    rule_code: str
    target_slot_id: str
    escalation_tier: EscapeEscalationTier
    eligible_substrate_slot_id: str | None
    eligible_substrate_tokens: frozenset[str]
    mandatory_review_reason: str
    factory_checklist_prompts: tuple[str, ...]
    brochure_anchor_id: UUID


@dataclass(frozen=True, slots=True)
class TriggeredOpenWorldEscape:
    rule_code: str
    target_slot_id: str
    bound_token: str
    escalation_tier: EscapeEscalationTier
    mandatory_review_reason: str
    factory_checklist_prompts: tuple[str, ...]
    brochure_anchor_id: UUID

    def to_dict(self) -> dict[str, str | list[str]]:
        return {
            "rule_code": self.rule_code,
            "target_slot_id": self.target_slot_id,
            "bound_token": self.bound_token,
            "escalation_tier": self.escalation_tier.value,
            "mandatory_review_reason": self.mandatory_review_reason,
            "factory_checklist_prompts": list(self.factory_checklist_prompts),
            "brochure_anchor_id": str(self.brochure_anchor_id),
        }


@dataclass(frozen=True, slots=True)
class OpenWorldEscapeEvaluation:
    escape_admissible: bool
    blocked_by_hard_safety_veto: bool
    blocked_reason: str | None
    triggered_escapes: tuple[TriggeredOpenWorldEscape, ...]
    requires_rnd_signoff_before_s8: bool

    def to_dict(self) -> dict[str, bool | str | None | list[dict[str, str | list[str]]]]:
        return {
            "escape_admissible": self.escape_admissible,
            "blocked_by_hard_safety_veto": self.blocked_by_hard_safety_veto,
            "blocked_reason": self.blocked_reason,
            "triggered_escapes": [t.to_dict() for t in self.triggered_escapes],
            "requires_rnd_signoff_before_s8": self.requires_rnd_signoff_before_s8,
        }


def evaluate_open_world_consult_factory_drg(
    escape_drg: DeclarativeDecisionTableAST | None,
    metadata_by_rule_code: Mapping[str, EscapeRuleMetadata],
    *,
    facts: Mapping[str, str],
    slot_assignment: Mapping[str, str],
    has_hard_corrosion_or_constituent_veto: bool,
    has_hard_statutory_or_zone_veto: bool,
    is_foreign_tier_c3_pt_or_atex_breach: bool,
    has_hard_polymer_melting_or_brittle_fracture_veto: bool = False,
) -> OpenWorldEscapeEvaluation:
    """Evaluates Leaf C3 BROCHURE_OPEN_WORLD_ESCAPE_DRG with strict Hard-Veto Dominance."""
    veto_checks: tuple[tuple[bool, str], ...] = (
        (has_hard_polymer_melting_or_brittle_fracture_veto, "HARD_POLYMER_MELTING_OR_BRITTLE_FRACTURE_VETO"),
        (has_hard_corrosion_or_constituent_veto, "HARD_CORROSION_OR_CONSTITUENT_VETO"),
        (has_hard_statutory_or_zone_veto, "HARD_STATUTORY_OR_ZONE_VETO"),
        (is_foreign_tier_c3_pt_or_atex_breach, "FOREIGN_TIER_C3_OEM_SEALED_ENVELOPE"),
    )
    for flag, code in veto_checks:
        if flag:
            return OpenWorldEscapeEvaluation(False, True, code, (), False)

    if escape_drg is None:
        return OpenWorldEscapeEvaluation(False, False, "NO_BROCHURE_ESCAPE_DRG", (), False)

    for ax_name, allowed_tokens in escape_drg.input_axes:
        if ax_name not in facts or str(facts[ax_name]) not in allowed_tokens:
            return OpenWorldEscapeEvaluation(False, False, "NO_MATCHING_CONSULT_FACTORY_RULE", (), False)

    if escape_drg.hit_policy is DecisionHitPolicy.COLLECT_SET:
        vec = tuple(str(facts[ax_name]) for ax_name, _ in escape_drg.input_axes)
        matched_rows = tuple(
            r
            for r in sorted(escape_drg.rules, key=lambda x: (x.rule_lexorank, x.rule_id))
            if r.matches(vec)
        )
    else:
        # For the other hit policies the table engine raises when no rule matches. Here that is
        # an ordinary outcome: no escape rule applies.
        try:
            matched_rows = evaluate_decision_table_collect(escape_drg, facts)
        except DecisionTableVerificationError:
            matched_rows = ()

    if not matched_rows:
        return OpenWorldEscapeEvaluation(False, False, "NO_MATCHING_CONSULT_FACTORY_RULE", (), False)

    triggered: list[TriggeredOpenWorldEscape] = []
    requires_rnd = False
    for row in matched_rows:
        rc = row.rule_id
        meta = metadata_by_rule_code.get(rc)
        if meta is None:
            continue
        if meta.eligible_substrate_slot_id and meta.eligible_substrate_tokens:
            chosen_sub = slot_assignment.get(meta.eligible_substrate_slot_id, "")
            if chosen_sub not in meta.eligible_substrate_tokens:
                return OpenWorldEscapeEvaluation(
                    False,
                    True,
                    f"INELIGIBLE_SUBSTRATE_FOR_ESCAPE:{meta.eligible_substrate_slot_id}={chosen_sub}",
                    (),
                    False,
                )
        if meta.escalation_tier is EscapeEscalationTier.RED_RND_FEASIBILITY_HOLD:
            requires_rnd = True
        triggered.append(
            TriggeredOpenWorldEscape(
                rule_code=rc,
                target_slot_id=meta.target_slot_id,
                bound_token=OPEN_WORLD_ESCAPE_LITERAL,
                escalation_tier=meta.escalation_tier,
                mandatory_review_reason=meta.mandatory_review_reason,
                factory_checklist_prompts=meta.factory_checklist_prompts,
                brochure_anchor_id=meta.brochure_anchor_id,
            )
        )

    if not triggered:
        return OpenWorldEscapeEvaluation(False, False, "NO_MATCHING_CONSULT_FACTORY_RULE", (), False)

    return OpenWorldEscapeEvaluation(
        escape_admissible=True,
        blocked_by_hard_safety_veto=False,
        blocked_reason=None,
        triggered_escapes=tuple(triggered),
        requires_rnd_signoff_before_s8=requires_rnd,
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

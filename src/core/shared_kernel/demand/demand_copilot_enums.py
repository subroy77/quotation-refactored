"""Ring 0 Shared Kernel Demand Copilot Enums, Assist Ranking & Steering Directives (`Q-DS-15`, `Q-DS-35`).

Pure Python stdlib frozen value objects and enums (`0` upward imports, `0` floats, `0` `Any`, `0` math).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from uuid import UUID

from src.core.shared_kernel.primitives import CompositeVersionVector, WalLsn


class InstantDrainActionKind(StrEnum):
    """Positive allowlist of pure symbolic sub-250ms actions eligible for inline BFF drain."""

    RESOLVE_ASSIST_CARD = "RESOLVE_ASSIST_CARD"
    APPLY_SLOT_OVERRIDE_CEGAR = "APPLY_SLOT_OVERRIDE_CEGAR"
    TOGGLE_PRECEDENT_EXCLUSION = "TOGGLE_PRECEDENT_EXCLUSION"
    APPLY_STEERING_DIRECTIVE = "APPLY_STEERING_DIRECTIVE"
    PROMOTE_ASSIST_TO_BUYER_RFI = "PROMOTE_ASSIST_TO_BUYER_RFI"
    CHANGE_PACE_MODE = "CHANGE_PACE_MODE"


@dataclass(frozen=True, slots=True)
class MediatorTurnDispatchDecision:
    """Deterministic routing outcome separating inline gateway drain from batch job execution."""

    use_instant_drain: bool
    rejection_reason_if_queued: str | None
    expected_v_live: CompositeVersionVector
    observed_wal_lsn: WalLsn


class TurnExecutionStatus(StrEnum):
    """Canonical orthogonal turn execution substate nested inside S4 synthesis lifecycle."""

    QUEUED = "QUEUED"
    RUNNING_GUILD = "RUNNING_GUILD"
    AWAITING_ENGINEER_ASSIST = "AWAITING_ENGINEER_ASSIST"
    READY_FOR_REVIEW = "READY_FOR_REVIEW"
    ISSUED_FROZEN = "ISSUED_FROZEN"
    SUPERSEDED_IN_FLIGHT = "SUPERSEDED_IN_FLIGHT"
    FAILED_RECOVERABLE = "FAILED_RECOVERABLE"


class CopilotPaceMode(StrEnum):
    """Human-steered turn pacing policy persisted per quote revision."""

    GUIDED_COPILOT = "GUIDED_COPILOT"
    EXPRESS_AUTO_ADVANCE = "EXPRESS_AUTO_ADVANCE"


class AssistReasonKind(StrEnum):
    """Structured 8-member reason taxonomy for batched mid-turn engineer assist prompt cards."""

    SAME_TIER_CONFLICT = "SAME_TIER_CONFLICT"
    LOW_CONF_BBOX_CROP = "LOW_CONF_BBOX_CROP"
    MISSING_MANDATORY_FACT = "MISSING_MANDATORY_FACT"
    OPEN_WORLD_ESCAPE = "OPEN_WORLD_ESCAPE"
    AMBIGUOUS_PORTFOLIO_ROUTING = "AMBIGUOUS_PORTFOLIO_ROUTING"
    LOOP_A_SCHEDULE_PARETO_TRADEOFF = "LOOP_A_SCHEDULE_PARETO_TRADEOFF"
    UNVERIFIED_VERBAL_ASSERTION = "UNVERIFIED_VERBAL_ASSERTION"
    CRITICAL_BLIND_SPOT_VETO = "CRITICAL_BLIND_SPOT_VETO"


class SteeringCommandKind(StrEnum):
    """Closed structured steering command allowlist (zero free-text prompt injection)."""

    EXCLUDE_OUT_OF_PORTFOLIO_GROUPS = "EXCLUDE_OUT_OF_PORTFOLIO_GROUPS"
    APPLY_PARTNER_SPEC_PROFILE = "APPLY_PARTNER_SPEC_PROFILE"
    SET_GROUP_MATERIAL_PREFERENCE = "SET_GROUP_MATERIAL_PREFERENCE"
    SPLIT_STALLED_GROUPS_TO_SEPARATE_LOT = "SPLIT_STALLED_GROUPS_TO_SEPARATE_LOT"
    EXCLUDE_PRECEDENT_FOR_ENQUIRY = "EXCLUDE_PRECEDENT_FOR_ENQUIRY"
    SET_PACE_MODE = "SET_PACE_MODE"


_VALID_PACE_MODE_VALUES: frozenset[str] = frozenset(mode.value for mode in CopilotPaceMode)

_GROUP_TARGETED_COMMANDS: frozenset[SteeringCommandKind] = frozenset(
    {
        SteeringCommandKind.EXCLUDE_OUT_OF_PORTFOLIO_GROUPS,
        SteeringCommandKind.SET_GROUP_MATERIAL_PREFERENCE,
        SteeringCommandKind.SPLIT_STALLED_GROUPS_TO_SEPARATE_LOT,
    }
)

_SCALAR_REQUIRED_COMMANDS: frozenset[SteeringCommandKind] = frozenset(
    {
        SteeringCommandKind.APPLY_PARTNER_SPEC_PROFILE,
        SteeringCommandKind.SET_GROUP_MATERIAL_PREFERENCE,
        SteeringCommandKind.SPLIT_STALLED_GROUPS_TO_SEPARATE_LOT,
        SteeringCommandKind.EXCLUDE_PRECEDENT_FOR_ENQUIRY,
        SteeringCommandKind.SET_PACE_MODE,
    }
)


@dataclass(frozen=True, slots=True)
class EngineerSteeringDirective:
    """Immutable structured steering command issued by an authenticated engineer."""

    directive_id: UUID
    command_kind: SteeringCommandKind
    target_spec_group_ids: tuple[str, ...]
    scalar_argument: str
    issued_by_oid: UUID

    def __post_init__(self) -> None:
        if self.command_kind in _GROUP_TARGETED_COMMANDS and not self.target_spec_group_ids:
            raise ValueError("STEERING_TARGET_SPEC_GROUPS_REQUIRED")
        if self.command_kind in _SCALAR_REQUIRED_COMMANDS and not self.scalar_argument.strip():
            raise ValueError("STEERING_SCALAR_ARGUMENT_REQUIRED")
        if self.command_kind is SteeringCommandKind.SET_PACE_MODE:
            if self.target_spec_group_ids:
                raise ValueError("SET_PACE_MODE_MUST_TARGET_REVISION_NOT_GROUPS")
            if self.scalar_argument not in _VALID_PACE_MODE_VALUES:
                raise ValueError("INVALID_COPILOT_PACE_MODE_ARGUMENT")


@dataclass(frozen=True, slots=True)
class AssistRankingKeyInput:
    """Typed sort input for deterministic Decision-Value prioritization."""

    prompt_id: str
    is_safety_or_conflict_blocker: bool
    unblocking_tag_count: int
    confidence_deficit_bps: int
    lexorank_order: str

    def __post_init__(self) -> None:
        if not self.prompt_id.strip():
            raise ValueError("ASSIST_PROMPT_ID_REQUIRED")
        if (
            isinstance(self.unblocking_tag_count, bool)
            or not isinstance(self.unblocking_tag_count, int)
            or self.unblocking_tag_count < 1
        ):
            raise ValueError("UNBLOCKING_TAG_COUNT_MUST_BE_POSITIVE")
        if (
            isinstance(self.confidence_deficit_bps, bool)
            or not isinstance(self.confidence_deficit_bps, int)
            or not (0 <= self.confidence_deficit_bps <= 10000)
        ):
            raise ValueError("CONFIDENCE_DEFICIT_BPS_OUT_OF_RANGE")
        if not self.lexorank_order.strip():
            raise ValueError("ASSIST_LEXORANK_ORDER_REQUIRED")


def rank_assist_prompt_cards(
    items: tuple[AssistRankingKeyInput, ...],
) -> tuple[str, ...]:
    """Return prompt_ids ordered by safety/conflict DESC, tag leverage DESC, deficit DESC, lexorank ASC."""
    ordered = sorted(
        items,
        key=lambda item: (
            not item.is_safety_or_conflict_blocker,
            -item.unblocking_tag_count,
            -item.confidence_deficit_bps,
            item.lexorank_order,
        ),
    )
    return tuple(item.prompt_id for item in ordered)


__all__: tuple[str, ...] = (
    "AssistRankingKeyInput",
    "AssistReasonKind",
    "CopilotPaceMode",
    "EngineerSteeringDirective",
    "InstantDrainActionKind",
    "MediatorTurnDispatchDecision",
    "SteeringCommandKind",
    "TurnExecutionStatus",
    "rank_assist_prompt_cards",
)

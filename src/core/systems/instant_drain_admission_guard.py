"""Ring 1 Pure Interactive Gateway Instant-Drain Admission Guard (`Q-DS-15`).

Pure Python stdlib + `shared_kernel` fail-closed allowlist guard (`0` I/O, `0` floats, `0` `math`,
`0` `Any`, `0` upward imports into `contexts` or `ports`). Protects the `1 GiB` interactive
gateway from heavy OCR, subprocess, LLM, critic, document rendering, or large fan-out turns.
"""

from __future__ import annotations

from dataclasses import dataclass

from src.core.shared_kernel.demand.demand_copilot_enums import (
    InstantDrainActionKind,
    MediatorTurnDispatchDecision,
)
from src.core.shared_kernel.primitives import CompositeVersionVector, WalLsn

MAX_INSTANT_DRAIN_GROUPS: int = 25


@dataclass(frozen=True, slots=True)
class InstantDrainAdmissionRequest:
    """Immutable admission envelope evaluated prior to dispatching a quotation turn."""

    action_kind: InstantDrainActionKind | None
    affected_group_count: int
    requires_subprocess_or_ocr: bool
    requires_llm_or_critic: bool
    requires_document_render: bool
    expected_v_live: CompositeVersionVector
    observed_wal_lsn: WalLsn

    def __post_init__(self) -> None:
        if isinstance(self.affected_group_count, bool) or not isinstance(
            self.affected_group_count, int
        ):
            raise ValueError("AFFECTED_GROUP_COUNT_MUST_BE_STRICT_INT")
        if self.affected_group_count < 0:
            raise ValueError("AFFECTED_GROUP_COUNT_NEGATIVE")


def evaluate_instant_drain_admission(
    request: InstantDrainAdmissionRequest,
) -> MediatorTurnDispatchDecision:
    """Fail-closed 5-conjunct positive allowlist protecting the interactive gateway from heavy workloads."""
    if request.action_kind is None or not isinstance(
        request.action_kind, InstantDrainActionKind
    ):
        return MediatorTurnDispatchDecision(
            use_instant_drain=False,
            rejection_reason_if_queued="ACTION_NOT_IN_INSTANT_DRAIN_ALLOWLIST",
            expected_v_live=request.expected_v_live,
            observed_wal_lsn=request.observed_wal_lsn,
        )
    if request.requires_subprocess_or_ocr:
        return MediatorTurnDispatchDecision(
            use_instant_drain=False,
            rejection_reason_if_queued="SUBPROCESS_OR_OCR_REQUIRES_BATCH_JOB",
            expected_v_live=request.expected_v_live,
            observed_wal_lsn=request.observed_wal_lsn,
        )
    if request.requires_llm_or_critic:
        return MediatorTurnDispatchDecision(
            use_instant_drain=False,
            rejection_reason_if_queued="LLM_OR_CRITIC_REQUIRES_BATCH_JOB",
            expected_v_live=request.expected_v_live,
            observed_wal_lsn=request.observed_wal_lsn,
        )
    if request.requires_document_render:
        return MediatorTurnDispatchDecision(
            use_instant_drain=False,
            rejection_reason_if_queued="DOCUMENT_RENDER_REQUIRES_BATCH_JOB",
            expected_v_live=request.expected_v_live,
            observed_wal_lsn=request.observed_wal_lsn,
        )
    if request.affected_group_count > MAX_INSTANT_DRAIN_GROUPS:
        return MediatorTurnDispatchDecision(
            use_instant_drain=False,
            rejection_reason_if_queued="AFFECTED_GROUP_COUNT_EXCEEDS_INLINE_CEILING",
            expected_v_live=request.expected_v_live,
            observed_wal_lsn=request.observed_wal_lsn,
        )
    return MediatorTurnDispatchDecision(
        use_instant_drain=True,
        rejection_reason_if_queued=None,
        expected_v_live=request.expected_v_live,
        observed_wal_lsn=request.observed_wal_lsn,
    )


__all__: tuple[str, ...] = (
    "InstantDrainAdmissionRequest",
    "MAX_INSTANT_DRAIN_GROUPS",
    "evaluate_instant_drain_admission",
)

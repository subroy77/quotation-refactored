"""Pure Core Compilation Turnaround SLAs, `10s` Debounced Direct Wakeup & Stop-Clock Timer (`src/core/domain/supply_turnaround_sla_governor.py` — Q-SS-37).

Coordinates (`RULE-03`):
- [Row 3: System of State & Flow + Row 7: Infrastructure Plumbing x Col 1: In-Engine Pure Symbolic Core]
- Is It a Sidecar?: NO (`0` SDKs, `0` floats, `0` tenant/domain strings; `100/50/10` priority + stop-clock SLA math).
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from enum import IntEnum, StrEnum


DIRECT_WAKEUP_DEBOUNCE_SECONDS: Decimal = Decimal("10")


class SupplyQueuePriority(IntEnum):
    """Three-band priority scheduler preventing `105`-PDF sweeps from starving `1`-PDF hotfixes (`Q-SS-37 § 2.2`)."""

    P100_LANE3_SAFETY_HOTFIX = 100
    P50_INCREMENTAL_SINGLE_BROCHURE = 50
    P10_BULK_CATALOG_SWEEP = 10


class SupplyTurnaroundTier(StrEnum):
    """Active machine-time turnaround targets (`Q-SS-37 § 2.1`)."""

    TIER_LANE3_EMERGENCY_HOTFIX_15S = "TIER_LANE3_EMERGENCY_HOTFIX_15S"
    TIER_INCREMENTAL_BROCHURE_10M = "TIER_INCREMENTAL_BROCHURE_10M"
    TIER_FULL_CORPUS_SWEEP_60M = "TIER_FULL_CORPUS_SWEEP_60M"


_SLA_TARGET_SECONDS: dict[SupplyTurnaroundTier, int] = {
    SupplyTurnaroundTier.TIER_LANE3_EMERGENCY_HOTFIX_15S: 15,
    SupplyTurnaroundTier.TIER_INCREMENTAL_BROCHURE_10M: 600,
    SupplyTurnaroundTier.TIER_FULL_CORPUS_SWEEP_60M: 3600,
}


class SlaComplianceState(StrEnum):
    """Stop-clock SLA status distinguishing machine latency from human review pauses (`Q-SS-37 § 2.4`)."""

    WITHIN_SLA = "WITHIN_SLA"
    PAUSED_WAITING_FOR_HUMAN = "PAUSED_WAITING_FOR_HUMAN"
    BREACHED_MACHINE_TURNAROUND = "BREACHED_MACHINE_TURNAROUND"


@dataclass(frozen=True, slots=True)
class StopClockSlaEvaluation:
    """Computed machine-only turnaround against tier target (`human_pause_seconds` subtracted!)."""

    tier: SupplyTurnaroundTier
    total_wall_seconds: int
    human_pause_seconds: int
    active_machine_seconds: int
    sla_target_seconds: int
    eta_remaining_seconds: int
    compliance_state: SlaComplianceState


def assign_supply_queue_priority(
    *,
    artifact_count_in_batch: int,
    is_lane3_emergency_hotfix: bool = False,
) -> tuple[SupplyQueuePriority, SupplyTurnaroundTier]:
    """Maps incoming supply work to `(priority_band, sla_tier)`."""
    if is_lane3_emergency_hotfix:
        return (
            SupplyQueuePriority.P100_LANE3_SAFETY_HOTFIX,
            SupplyTurnaroundTier.TIER_LANE3_EMERGENCY_HOTFIX_15S,
        )
    if artifact_count_in_batch <= 3:
        return (
            SupplyQueuePriority.P50_INCREMENTAL_SINGLE_BROCHURE,
            SupplyTurnaroundTier.TIER_INCREMENTAL_BROCHURE_10M,
        )
    return (
        SupplyQueuePriority.P10_BULK_CATALOG_SWEEP,
        SupplyTurnaroundTier.TIER_FULL_CORPUS_SWEEP_60M,
    )


def should_emit_direct_job_start_kick(
    *,
    last_kick_monotonic_seconds: Decimal | None,
    now_monotonic_seconds: Decimal,
    debounce_seconds: Decimal = DIRECT_WAKEUP_DEBOUNCE_SECONDS,
) -> bool:
    """Coalesces rapid uploads into at most `1` ARM `jobs/start` POST per `10s` window (`KEDA 30s` remains durable safety net)."""
    if last_kick_monotonic_seconds is None:
        return True
    return (now_monotonic_seconds - last_kick_monotonic_seconds) >= debounce_seconds


def compute_adaptive_tpm_pacing_sleep_ms(
    *,
    estimated_next_call_tokens: int,
    available_pool_tpm_budget: int,
    tokens_consumed_in_current_minute: int,
    seconds_remaining_in_minute_window: int,
) -> int:
    """Computes proactive pre-call pacing delay in milliseconds so `25%` batch workers avoid `HTTP 429` retry storms."""
    if available_pool_tpm_budget <= 0:
        return max(0, seconds_remaining_in_minute_window * 1000)
    if (tokens_consumed_in_current_minute + max(0, estimated_next_call_tokens)) <= available_pool_tpm_budget:
        return 0
    return max(250, max(0, seconds_remaining_in_minute_window) * 1000)


def evaluate_stop_clock_sla(
    *,
    tier: SupplyTurnaroundTier,
    total_wall_seconds: int,
    human_pause_seconds: int,
    currently_waiting_on_human: bool = False,
    estimated_remaining_work_seconds: int = 0,
) -> StopClockSlaEvaluation:
    """Subtracts `WAITING_FOR_STEWARD_TRIAGE` / `PENDING_SAFETY_COUNTERSIGN` dwell time from machine SLA clock."""
    wall_s = max(0, total_wall_seconds)
    pause_s = min(wall_s, max(0, human_pause_seconds))
    machine_s = wall_s - pause_s
    target_s = _SLA_TARGET_SECONDS[tier]

    if machine_s > target_s:
        state = SlaComplianceState.BREACHED_MACHINE_TURNAROUND
    elif currently_waiting_on_human:
        state = SlaComplianceState.PAUSED_WAITING_FOR_HUMAN
    else:
        state = SlaComplianceState.WITHIN_SLA

    eta_s = max(0, estimated_remaining_work_seconds) if estimated_remaining_work_seconds > 0 else max(0, target_s - machine_s)
    return StopClockSlaEvaluation(
        tier=tier,
        total_wall_seconds=wall_s,
        human_pause_seconds=pause_s,
        active_machine_seconds=machine_s,
        sla_target_seconds=target_s,
        eta_remaining_seconds=eta_s,
        compliance_state=state,
    )

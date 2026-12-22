"""Pure orthogonal autonomy projection, C-F12 bijection, asymmetric auth & 3-Lane WFQ/AIMD (`Q-DS-27`).

Coordinates (`RULE-03`):
- [Row 5: System of Compliance + Row 7: Platform Operations x Col 1: Pure Python 3.12 Governance Policy]
- Is It a Sidecar?: NO (`0` SDKs, `0` floats, `0` math, `0` Any, `0` lateral context imports).
"""

from __future__ import annotations

from src.core.shared_kernel.demand.demand_autonomy_governance_contracts import (
    KILL_SWITCH_EMERGENCY_BRAKE_MAX_AUTH_AGE_SECONDS,
    KILL_SWITCH_REARM_MAX_AUTH_AGE_SECONDS,
    DemandKillSwitchActionKind,
    DemandQosAdmissionDecision,
    DemandQosLane,
    DemandQosPolicySpec,
    NurseryRolloutStage,
    QuoteAutonomyTier,
)
from src.core.shared_kernel.identity_and_governance import (
    AuthenticatedPrincipal,
    StepUpReauthRequiredError,
    SystemPermission,
)


def resolve_effective_quote_autonomy_tier(
    *,
    configured_tier: QuoteAutonomyTier,
    emergency_kill_switch_engaged: bool,
) -> QuoteAutonomyTier:
    """O(1) fail-closed kill-switch projection: engaged brake ALWAYS forces `MANUAL_ONLY_T0`."""
    if emergency_kill_switch_engaged:
        return QuoteAutonomyTier.MANUAL_ONLY_T0
    return configured_tier


def map_legacy_graduation_code_to_orthogonal_axes(
    legacy_tier_code: str,
) -> tuple[QuoteAutonomyTier, NurseryRolloutStage]:
    """Bijection bridge from `shadow_nursery_and_evolution_engine.AutonomyGraduationTier.value` (`C-F12`)."""
    norm = legacy_tier_code.strip().upper()
    if norm == "T0_SHADOW_NURSERY":
        return (QuoteAutonomyTier.MANUAL_ONLY_T0, NurseryRolloutStage.SHADOW_OBSERVATION_ONLY)
    if norm == "T1_ASSISTED_COPILOT":
        return (QuoteAutonomyTier.ASSISTED_DRAFT_T1, NurseryRolloutStage.CANARY_ASSISTED_PILOT)
    if norm == "T2_GOVERNED_AUTONOMOUS":
        return (QuoteAutonomyTier.SUPERVISED_AUTOPILOT_T2, NurseryRolloutStage.GRADUATED_CO_PILOT)
    raise ValueError(f"UNSUPPORTED_AUTONOMY_TIER_OR_WALL2_VIOLATION:{legacy_tier_code}")


def validate_kill_switch_mutation_authority(
    *,
    principal: AuthenticatedPrincipal,
    action_kind: DemandKillSwitchActionKind,
    revocation_checked_fail_closed: bool,
) -> None:
    """Enforces asymmetric safety ergonomics: Tier-0 brake engage (`auth_age >= 0`); Tier-2 <= 900s for release/upgrade."""
    if not revocation_checked_fail_closed:
        raise PermissionError("STRICT_JWT_REVOCATION_CHECK_REQUIRED")

    if action_kind is DemandKillSwitchActionKind.KILL_SWITCH_ENGAGED:
        can_brake = principal.has_permission(
            SystemPermission.GOVERN_FINOPS_BUDGET_AND_KILL_SWITCH
        ) or principal.has_permission(
            SystemPermission.RATIFY_STATUTORY_CERT_OR_SAFETY_REVOKE
        )
        if not can_brake:
            raise PermissionError("EMERGENCY_KILL_SWITCH_REQUIRES_FINOPS_OR_SAFETY_ROLE")
        if isinstance(principal.auth_age_seconds, bool) or principal.auth_age_seconds < 0:
            raise PermissionError("EMERGENCY_KILL_SWITCH_SESSION_EXPIRED")
        return

    if not principal.has_permission(SystemPermission.GOVERN_FINOPS_BUDGET_AND_KILL_SWITCH):
        raise PermissionError("CONTROL_ROOM_REARM_OR_POLICY_REQUIRES_FINOPS_ADMIN")
    if (
        isinstance(principal.auth_age_seconds, bool)
        or principal.auth_age_seconds < 0
        or principal.auth_age_seconds > KILL_SWITCH_REARM_MAX_AUTH_AGE_SECONDS
    ):
        raise StepUpReauthRequiredError("CONTROL_ROOM_STEP_UP_REAUTH_REQUIRED_GT_900S")


def evaluate_demand_qos_aimd_admission(
    *,
    lane: DemandQosLane,
    policy: DemandQosPolicySpec,
    current_worker_ceiling: int,
    runnable_queue_depth: int,
    throttle_signal_observed: bool,
    finops_shed_p2: bool,
) -> DemandQosAdmissionDecision:
    """Pure integer 3-Lane WFQ + AIMD worker-ceiling governor (0 floats, 0 P0 starvation)."""
    clamped_cur = max(0, min(policy.aimd_max_demand_workers, current_worker_ceiling))
    if policy.aimd_max_demand_workers == 0:
        next_workers = 0
    elif throttle_signal_observed or finops_shed_p2:
        next_workers = max(1, clamped_cur // 2)
    else:
        next_workers = min(policy.aimd_max_demand_workers, clamped_cur + 1)

    p2_shed = (
        finops_shed_p2
        or throttle_signal_observed
        or runnable_queue_depth >= policy.queue_depth_shed_p2_threshold
    )
    if lane is DemandQosLane.P2_SHADOW_CANARY_EVAL and p2_shed:
        return DemandQosAdmissionDecision(
            lane=lane,
            admitted=False,
            effective_worker_ceiling=next_workers,
            p2_shed_active=True,
            reason_code="QOS_P2_SHED_UNDER_FINOPS_OR_BACKPRESSURE",
        )
    if next_workers == 0 and lane is not DemandQosLane.P0_LIVE_INTERACTIVE:
        return DemandQosAdmissionDecision(
            lane=lane,
            admitted=False,
            effective_worker_ceiling=0,
            p2_shed_active=True,
            reason_code="QOS_ASYNC_WORKERS_PAUSED_BY_POLICY",
        )
    return DemandQosAdmissionDecision(
        lane=lane,
        admitted=True,
        effective_worker_ceiling=next_workers,
        p2_shed_active=p2_shed,
        reason_code="QOS_LANE_ADMITTED",
    )


__all__ = [
    "evaluate_demand_qos_aimd_admission",
    "map_legacy_graduation_code_to_orthogonal_axes",
    "resolve_effective_quote_autonomy_tier",
    "validate_kill_switch_mutation_authority",
]

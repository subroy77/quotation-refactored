"""Ring 0 Shared Kernel Demand Autonomy, Nursery Rollout, Kill-Switch & QoS Contracts (`Q-DS-27`).

Pure Python stdlib frozen value objects and enums (`0` upward imports, `0` floats, `0` `Any`, `0` math).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from uuid import UUID

from src.core.shared_kernel.demand.demand_finops_contracts import (
    DemandFinOpsEnvelopeSpec,
    DemandModelSlotBindingView,
)

MAX_DEMAND_AIMD_WORKERS: int = 4

MIN_QOS_P0_WEIGHT_BPS: int = 4000

MIN_QOS_P1_WEIGHT_BPS: int = 2500

MIN_QOS_P2_WEIGHT_BPS: int = 500

QOS_TOTAL_WEIGHT_BPS: int = 10_000

KILL_SWITCH_REARM_MAX_AUTH_AGE_SECONDS: int = 900

KILL_SWITCH_EMERGENCY_BRAKE_MAX_AUTH_AGE_SECONDS: int = 3600


class QuoteAutonomyTier(StrEnum):
    """Runtime Demand quoting autonomy authority (`Wall 2` hard-capped at <= T2; 0 auto-send in v1)."""

    MANUAL_ONLY_T0 = "MANUAL_ONLY_T0"
    ASSISTED_DRAFT_T1 = "ASSISTED_DRAFT_T1"
    SUPERVISED_AUTOPILOT_T2 = "SUPERVISED_AUTOPILOT_T2"


class NurseryRolloutStage(StrEnum):
    """Orthogonal progressive rollout stage (`C-F12` — resolves T_0 Shadow Nursery naming inversion)."""

    SHADOW_OBSERVATION_ONLY = "SHADOW_OBSERVATION_ONLY"
    CANARY_ASSISTED_PILOT = "CANARY_ASSISTED_PILOT"
    GRADUATED_CO_PILOT = "GRADUATED_CO_PILOT"


class DemandQosLane(StrEnum):
    """Three-lane Weighted Fair Queuing priority taxonomy for Demand workloads."""

    P0_LIVE_INTERACTIVE = "P0_LIVE_INTERACTIVE"
    P1_ASYNC_BATCH_RFQ = "P1_ASYNC_BATCH_RFQ"
    P2_SHADOW_CANARY_EVAL = "P2_SHADOW_CANARY_EVAL"


class DemandKillSwitchActionKind(StrEnum):
    """Append-only WORM audit event taxonomy for `041` `demand_kill_switch_audit_events`."""

    KILL_SWITCH_ENGAGED = "KILL_SWITCH_ENGAGED"
    KILL_SWITCH_RELEASED = "KILL_SWITCH_RELEASED"
    AUTONOMY_TIER_CHANGED = "AUTONOMY_TIER_CHANGED"
    NURSERY_STAGE_CHANGED = "NURSERY_STAGE_CHANGED"
    QOS_POLICY_UPDATED = "QOS_POLICY_UPDATED"


@dataclass(frozen=True, slots=True)
class DemandQosPolicySpec:
    """Validated 3-lane WFQ weights (sum == 10000 bps) and integer AIMD concurrency ceiling."""

    p0_weight_bps: int = 5500
    p1_weight_bps: int = 3500
    p2_weight_bps: int = 1000
    aimd_max_demand_workers: int = MAX_DEMAND_AIMD_WORKERS
    queue_depth_shed_p2_threshold: int = 8

    def __post_init__(self) -> None:
        if any(
            isinstance(v, bool)
            for v in (
                self.p0_weight_bps,
                self.p1_weight_bps,
                self.p2_weight_bps,
                self.aimd_max_demand_workers,
                self.queue_depth_shed_p2_threshold,
            )
        ):
            raise ValueError("QOS_POLICY_INTEGER_FIELD_REJECTS_BOOL")
        if (self.p0_weight_bps + self.p1_weight_bps + self.p2_weight_bps) != QOS_TOTAL_WEIGHT_BPS:
            raise ValueError("QOS_WEIGHT_SUM_MUST_EQUAL_10000_BPS")
        if (
            self.p0_weight_bps < MIN_QOS_P0_WEIGHT_BPS
            or self.p1_weight_bps < MIN_QOS_P1_WEIGHT_BPS
            or self.p2_weight_bps < MIN_QOS_P2_WEIGHT_BPS
        ):
            raise ValueError("QOS_LANE_WEIGHT_BELOW_CONSTITUTIONAL_FLOOR")
        if not (0 <= self.aimd_max_demand_workers <= MAX_DEMAND_AIMD_WORKERS):
            raise ValueError("AIMD_MAX_DEMAND_WORKERS_OUT_OF_RANGE")
        if self.queue_depth_shed_p2_threshold < 1:
            raise ValueError("QUEUE_DEPTH_SHED_THRESHOLD_INVALID")


@dataclass(frozen=True, slots=True)
class DemandAutonomyKillSwitchState:
    """Authoritative PG16 per-tenant Demand autonomy, kill-switch & QoS projection."""

    tenant_id: UUID
    configured_autonomy_tier: QuoteAutonomyTier
    effective_autonomy_tier: QuoteAutonomyTier
    nursery_rollout_stage: NurseryRolloutStage
    emergency_kill_switch_engaged: bool
    kill_switch_reason: str
    qos_policy: DemandQosPolicySpec
    last_audit_event_id: UUID | None
    updated_by_oid: UUID
    updated_at_utc: str

    def __post_init__(self) -> None:
        expected_effective = (
            QuoteAutonomyTier.MANUAL_ONLY_T0
            if self.emergency_kill_switch_engaged
            else self.configured_autonomy_tier
        )
        if self.effective_autonomy_tier is not expected_effective:
            raise ValueError("EFFECTIVE_AUTONOMY_TIER_KILL_SWITCH_MISMATCH")


@dataclass(frozen=True, slots=True)
class DemandKillSwitchAuditEvent:
    """Immutable WORM audit row in `041` `demand_kill_switch_audit_events` (`Ed25519` chained)."""

    audit_event_id: UUID
    tenant_id: UUID
    audit_seq: int
    action_kind: DemandKillSwitchActionKind
    previous_autonomy_tier: QuoteAutonomyTier
    new_autonomy_tier: QuoteAutonomyTier
    previous_nursery_stage: NurseryRolloutStage
    new_nursery_stage: NurseryRolloutStage
    emergency_kill_switch_engaged: bool
    qos_policy: DemandQosPolicySpec
    reason_text: str
    actor_entra_oid: UUID
    actor_auth_mode: str
    actor_token_uti_sha256: str
    actor_auth_age_seconds: int
    notary_key_id: str
    notary_key_role_scope: str
    notary_ed25519_sig_hex: str
    prev_chain_sha256: str
    row_chain_sha256: str
    recorded_at_utc: str


@dataclass(frozen=True, slots=True)
class DemandQosAdmissionDecision:
    """Deterministic 3-Lane WFQ + AIMD scheduling decision for `demandRfqJob` / `workbenchGateway`."""

    lane: DemandQosLane
    admitted: bool
    effective_worker_ceiling: int
    p2_shed_active: bool
    reason_code: str


@dataclass(frozen=True, slots=True)
class DemandControlRoomOverviewSnapshot:
    """Read-only Dual-Plane Control Room aggregate returned via `tenant_scoped_read_tx`."""

    tenant_id: UUID
    finops_envelope: DemandFinOpsEnvelopeSpec
    mtd_demand_settled_micro_inr: int
    daily_demand_settled_micro_inr: int
    mtd_shadow_settled_micro_inr: int
    active_tranche_leased_micro_inr: int
    active_tranche_count: int
    autonomy_state: DemandAutonomyKillSwitchState
    live_model_slots: tuple[DemandModelSlotBindingView, ...]
    recent_kill_switch_audit_events: tuple[DemandKillSwitchAuditEvent, ...]
    audit_chain_valid: bool
    snapshot_etag_seed: str


__all__: tuple[str, ...] = (
    "DemandAutonomyKillSwitchState",
    "DemandControlRoomOverviewSnapshot",
    "DemandKillSwitchActionKind",
    "DemandKillSwitchAuditEvent",
    "DemandQosAdmissionDecision",
    "DemandQosLane",
    "DemandQosPolicySpec",
    "KILL_SWITCH_EMERGENCY_BRAKE_MAX_AUTH_AGE_SECONDS",
    "KILL_SWITCH_REARM_MAX_AUTH_AGE_SECONDS",
    "MAX_DEMAND_AIMD_WORKERS",
    "MIN_QOS_P0_WEIGHT_BPS",
    "MIN_QOS_P1_WEIGHT_BPS",
    "MIN_QOS_P2_WEIGHT_BPS",
    "NurseryRolloutStage",
    "QOS_TOTAL_WEIGHT_BPS",
    "QuoteAutonomyTier",
)

"""Ring 3A Driven Ports for Demand FinOps Tranche Leasing & Control Room Governance (`Q-DS-26`, `Q-DS-27`).

Pure Python 3.12 Protocols (`0` external SDKs, `0` floats, `0` `Any`, `0` mutable fields).
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable
from uuid import UUID

from src.core.ports.driven.demand_projection_dtos import DemandQueueTelemetrySnapshot
from src.core.shared_kernel.demand.demand_autonomy_governance_contracts import (
    DemandAutonomyKillSwitchState,
    DemandControlRoomOverviewSnapshot,
    DemandKillSwitchActionKind,
    DemandKillSwitchAuditEvent,
    DemandQosPolicySpec,
    NurseryRolloutStage,
    QuoteAutonomyTier,
)
from src.core.shared_kernel.demand.demand_finops_contracts import (
    DemandFinOpsEnvelopeSpec,
    DemandFinOpsTrancheReceipt,
    DemandFinOpsTrancheRequest,
)


@runtime_checkable
class DemandFinOpsGovernorPort(Protocol):
    """Driven Port: Atomic pre-call 30s tranche leasing & post-call settlement across 041 + 003."""

    async def acquire_finops_tranche_lease(
        self,
        request: DemandFinOpsTrancheRequest,
    ) -> DemandFinOpsTrancheReceipt: ...

    async def settle_or_release_tranche_lease(
        self,
        *,
        tenant_id: UUID,
        lease_id: UUID,
        settled: bool,
        settled_usage_event_id: UUID | None = None,
    ) -> None: ...


@runtime_checkable
class DemandControlRoomRepositoryPort(Protocol):
    """Driven Port (`demand_control_room_ports.py`): PG16 041 envelopes, kill-switches, WORM audit & RO view."""

    async def get_control_room_overview(
        self,
        tenant_id: UUID,
        *,
        recent_audit_limit: int = 20,
    ) -> DemandControlRoomOverviewSnapshot: ...

    async def get_effective_autonomy_state(
        self,
        tenant_id: UUID,
    ) -> DemandAutonomyKillSwitchState: ...

    async def update_finops_envelope(
        self,
        *,
        envelope: DemandFinOpsEnvelopeSpec,
        actor_oid: UUID,
        actor_display_name: str,
        reason: str,
        notary_key_id: str,
        notary_ed25519_sig_hex: str,
        worm_event_id: UUID | None,
        actor_auth_mode: str = "ENTRA_OIDC_V2",
        actor_token_uti_sha256: str = "",
        actor_auth_age_seconds: int = 0,
    ) -> DemandFinOpsEnvelopeSpec: ...

    async def record_autonomy_or_qos_mutation(
        self,
        *,
        tenant_id: UUID,
        action_kind: DemandKillSwitchActionKind,
        new_autonomy_tier: QuoteAutonomyTier,
        new_nursery_stage: NurseryRolloutStage,
        emergency_kill_switch_engaged: bool,
        qos_policy: DemandQosPolicySpec,
        reason_text: str,
        actor_entra_oid: UUID,
        actor_auth_mode: str,
        actor_token_uti_sha256: str,
        actor_auth_age_seconds: int,
    ) -> tuple[DemandAutonomyKillSwitchState, DemandKillSwitchAuditEvent]:
        """Acquires per-tenant `pg_advisory_xact_lock`, reads `previous_*` + tail `prev_chain_sha256`, signs RFC-8785 JCS envelope in-tx via injected `WORKBENCH_GOVERNANCE` Notary signer (`pg_worm_notary_adapter.py:280-355` pattern), appends WORM row, and upserts `041` posture atomically."""
        ...


@runtime_checkable
class DemandQueueTelemetryReadPort(Protocol):
    """Sibling read-only Driven Port querying `039 demand_rfq_jobs` + `041` AIMD worker caps (`BUG-07`)."""

    async def read_queue_telemetry_ro_async(
        self,
        *,
        tenant_id: UUID,
    ) -> DemandQueueTelemetrySnapshot: ...


__all__: tuple[str, ...] = (
    "DemandControlRoomRepositoryPort",
    "DemandFinOpsGovernorPort",
    "DemandQueueTelemetryReadPort",
    "DemandQueueTelemetrySnapshot",
)

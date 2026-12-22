"""Ring 3A Driven Ports for Platform Observability, Flight Recorder, Sync Daemons & Ops (`066`/`067`).

Pure Python 3.12 Protocols and immutable DTOs (`0` external SDKs, `0` floats, `0` `Any`, `0` tenant nouns).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Protocol, runtime_checkable
from uuid import UUID

from src.core.shared_kernel.identity_and_governance import SystemRole
from src.core.shared_kernel.workflow_trace_contracts import (
    CognitiveAccuracyWitness,
    MutationDiffRecord,
    RootCauseCategory,
    TraceDetailLevel,
    WorkflowSpanEnvelope,
)
from src.core.shared_kernel.worm_ledger import (
    CryptographicReproducibilityVector,
    NotaryKeyLifecycleState,
    WormGovernancePinInput,
)


class SyncDaemonMode(StrEnum):
    """Disjoint sync plane bound on disk and in `067.sql` `platform_sync_daemons`."""

    DEMAND_INTAKE = "DEMAND_INTAKE"
    SUPPLY_SYNC = "SUPPLY_SYNC"


class SyncDaemonStatus(StrEnum):
    """Lifecycle status of an unattended Sync Daemon client registration."""

    ACTIVE = "ACTIVE"
    PAUSED = "PAUSED"
    REVOKED = "REVOKED"


class SupplyProposalKind(StrEnum):
    """Governance mutations routed through native PG16 2-Touch `supply_governance_proposals`."""

    EPOCH_PROMOTION_SEAL = "EPOCH_PROMOTION_SEAL"
    LANE2_RULE_OR_JOIN_ACTIVATION = "LANE2_RULE_OR_JOIN_ACTIVATION"
    STATUTORY_CERT_RATIFICATION = "STATUTORY_CERT_RATIFICATION"
    STATUTORY_CERT_REVOCATION = "STATUTORY_CERT_REVOCATION"
    SAFETY_RECALL_ACTIVATION = "SAFETY_RECALL_ACTIVATION"
    VERTICAL_PACK_BINDING_MUTATION = "VERTICAL_PACK_BINDING_MUTATION"
    E0_SOLO_BREAK_GLASS_SEAL = "E0_SOLO_BREAK_GLASS_SEAL"


class SupplyProposalStatus(StrEnum):
    """State lifecycle of a `067.sql` `supply_governance_proposals` row."""

    PENDING_PEER = "PENDING_PEER"
    COUNTERSIGNED_COMMITTED = "COUNTERSIGNED_COMMITTED"
    REJECTED = "REJECTED"
    EXPIRED = "EXPIRED"


@dataclass(frozen=True, slots=True)
class TraceWormLinkRow:
    """Projection of `066.sql` `workflow_trace_worm_links`."""

    link_id: UUID
    tenant_id: UUID
    w3c_trace_id: str
    w3c_span_id: str | None
    worm_table_name: str
    worm_row_pk: str
    worm_chain_sha256: str
    linked_at_utc: datetime


@dataclass(frozen=True, slots=True)
class TraceSummaryRow:
    """List projection for `GET /api/v1/ops/traces`."""

    tenant_id: UUID
    w3c_trace_id: str
    root_ui_action_id: str
    root_operation_name: str
    root_status_code: str
    actor_oid: UUID | None
    started_at_utc: datetime
    total_duration_us: int
    span_count: int
    mutation_diff_count: int
    worm_link_count: int
    error_code: str | None = None
    cartridge_epoch_sha: str | None = None


@dataclass(frozen=True, slots=True)
class TraceDetailSnapshot:
    """Full drill-down projection for `GET /api/v1/ops/traces/{trace_id}`."""

    tenant_id: UUID
    w3c_trace_id: str
    spans: tuple[WorkflowSpanEnvelope, ...]
    mutation_diffs: tuple[MutationDiffRecord, ...]
    cognitive_witnesses: tuple[CognitiveAccuracyWitness, ...]
    worm_links: tuple[TraceWormLinkRow, ...]


@dataclass(frozen=True, slots=True)
class TraceRuntimeControlRecord:
    """Per-tenant circuit breaker state (`066.sql` `tenant_trace_runtime_controls`)."""

    tenant_id: UUID
    trace_detail_level: TraceDetailLevel
    updated_by_oid: UUID | None
    updated_reason: str
    updated_at_utc: datetime


@dataclass(frozen=True, slots=True)
class EvalCaseCaptureInput:
    """Input payload for capturing a live trace as a steward-gated eval case (`Wall 5` safe)."""

    tenant_id: UUID
    w3c_trace_id: str
    root_cause_category: RootCauseCategory
    target_cohort_slug: str
    title: str
    expected_invariant_summary: str
    captured_by_oid: UUID
    sanitized_fixture_blob_uri: str | None = None
    cartridge_epoch_sha: str | None = None


@dataclass(frozen=True, slots=True)
class EvalCaseCaptureRecord:
    """Persisted `066.sql` `workflow_eval_case_captures` record."""

    capture_id: UUID
    tenant_id: UUID
    w3c_trace_id: str
    root_cause_category: RootCauseCategory
    target_cohort_slug: str
    title: str
    expected_invariant_summary: str
    review_status: str
    captured_by_oid: UUID
    sanitized_fixture_blob_uri: str | None
    created_at_utc: datetime
    cartridge_epoch_sha: str | None = None


@dataclass(frozen=True, slots=True)
class TracePromptRevealAuditRecord:
    """Sanitized read-audit / exposure record visible to `FINOPS_ADMIN` (`GET /ops/diagnostics-audit`)."""

    audit_event_id: UUID
    tenant_id: UUID
    actor_oid: UUID
    w3c_trace_id: str | None
    action_code: str
    reason_summary: str
    recorded_at_utc: datetime


@dataclass(frozen=True, slots=True)
class PlatformSyncDaemonRecord:
    """Persisted `067.sql` `platform_sync_daemons` registration row."""

    daemon_id: UUID
    tenant_id: UUID
    daemon_name: str
    daemon_mode: SyncDaemonMode
    entra_client_app_id: UUID
    status: SyncDaemonStatus
    allowed_watch_root_hint: str
    max_files_per_hour: int
    last_heartbeat_at_utc: datetime | None
    created_at_utc: datetime
    updated_at_utc: datetime
    entra_service_principal_oid: UUID = UUID(int=0)
    cert_thumbprint_sha256: str = "0" * 64


@dataclass(frozen=True, slots=True)
class SyncDaemonRunRecord:
    """Persisted `067.sql` `sync_daemon_runs` telemetry row."""

    run_id: UUID
    tenant_id: UUID
    daemon_id: UUID
    files_scanned: int
    files_uploaded: int
    files_quarantined: int
    error_count: int
    run_status: str
    detail_json: str
    recorded_at_utc: datetime


@dataclass(frozen=True, slots=True)
class SyncDaemonDeadLetterRecord:
    """Persisted `067.sql` `sync_daemon_dead_letters` quarantine row."""

    dead_letter_id: UUID
    tenant_id: UUID
    daemon_id: UUID
    relative_path: str
    file_sha256: str | None
    error_code: str
    error_detail: str
    created_at_utc: datetime
    resolved_status: str = "OPEN"
    resolved_at_utc: datetime | None = None


@dataclass(frozen=True, slots=True)
class SyncDaemonRateCheckOutcome:
    """Sliding hourly bucket evaluation for `067.sql` `sync_daemon_rate_buckets`."""

    allowed: bool
    current_hour_count: int
    hourly_limit: int
    retry_after_seconds: int = 0


@dataclass(frozen=True, slots=True)
class TenantQueueRoutingPolicyRecord:
    """Persisted `067.sql` `tenant_queue_routing_policy` configuration."""

    tenant_id: UUID
    routing_mode: str
    max_active_cases_per_engineer: int
    soft_wip_warn_threshold: int
    fast_lane_reserved_slots: int
    anti_shedding_floor_minutes: int
    complexity_escalation_threshold: int
    updated_at_utc: datetime


@dataclass(frozen=True, slots=True)
class EngineerRoutingRosterEntry:
    """Persisted `067.sql` `tenant_engineer_routing_roster` entry."""

    tenant_id: UUID
    engineer_entra_oid: UUID
    engineer_display_name: str
    is_senior_reviewer: bool
    is_available: bool
    max_wip_cap: int
    specialties: tuple[str, ...]
    updated_at_utc: datetime


@dataclass(frozen=True, slots=True)
class TenantWall4BudgetPartitionRecord:
    """Persisted `067.sql` `tenant_wall4_budget_partitions` 3-way Wall-4 split (`<= 50_000_000_000`)."""

    tenant_id: UUID
    preset_code: str
    demand_monthly_cap_micro_inr: int
    supply_delta_monthly_cap_micro_inr: int
    safety_reserve_monthly_cap_micro_inr: int
    uat_shadow_monthly_cap_micro_inr: int
    per_build_fuse_micro_inr: int
    cold_start_seed_consumed: bool
    updated_at_utc: datetime


@dataclass(frozen=True, slots=True)
class DemandCaseFinOpsExtensionRecord:
    """Persisted `067.sql` `demand_case_finops_extensions` granted single-case cap bump."""

    extension_id: UUID
    tenant_id: UUID
    quote_case_uuid: UUID
    approved_delta_micro_inr: int
    reason: str
    approver_oid: UUID
    worm_event_id: UUID | None
    created_at_utc: datetime


@dataclass(frozen=True, slots=True)
class DemandCaseFinOpsExtensionRequestRecord:
    """Persisted `067.sql` `demand_case_finops_extension_requests` pending engineer request."""

    request_id: UUID
    tenant_id: UUID
    quote_case_uuid: UUID
    requested_delta_micro_inr: int
    justification: str
    requester_oid: UUID
    status: str
    created_at_utc: datetime
    revision_label: str = "R0"


@dataclass(frozen=True, slots=True)
class LegalHoldFrozenSnapshotRecord:
    """Read-only legal-hold export projection of `040` `demand_frozen_quote_snapshots`."""

    snapshot_id: UUID
    tenant_id: UUID
    quote_case_uuid: UUID
    revision_label: str
    turn_seq: int
    repro_vector: CryptographicReproducibilityVector
    reproducibility_vector_sha256: str
    snapshot_sha256: str
    worm_chain_sha256: str
    notary_key_id: str
    notary_key_role_scope: str
    notary_public_key_hex: str
    notary_key_lifecycle_state: NotaryKeyLifecycleState
    notary_ed25519_sig_hex: str
    pinned_activation_seq: int
    issued_at_utc: datetime
    validity_expires_at_utc: datetime
    lifted_envelope_claim_blob_uri: str
    retention_policy_years: int = 10
    notary_algorithm: str = "Ed25519"


@dataclass(frozen=True, slots=True)
class PlatformOpsPulseSummaryRecord:
    """Read-only `1J` Ops Pulse aggregation across Demand queue, Supply brake, daemons & Wall 4."""

    tenant_id: UUID
    active_demand_cases_count: int
    queued_demand_jobs_count: int
    oldest_queued_job_age_seconds: int
    pending_safety_proposals_count: int
    active_daemons_count: int
    paused_or_revoked_daemons_count: int
    dead_letter_count_24h: int
    supply_brake_engaged: bool
    safety_revocation_seq: int
    supply_pending_triage_count: int
    supply_active_epoch_sha: str | None
    monthly_spend_micro_inr: int
    monthly_ceiling_micro_inr: int
    trace_detail_level: TraceDetailLevel
    computed_at_utc: datetime


@dataclass(frozen=True, slots=True)
class SupplyCompilationBrakeStateRecord:
    """Persisted `067.sql` `supply_compilation_brake_state` unified brake + monotonic revocation sequence."""

    tenant_id: UUID
    brake_engaged: bool
    brake_reason: str
    brake_actor_oid: UUID | None
    safety_revocation_seq: int
    updated_at_utc: datetime


@dataclass(frozen=True, slots=True)
class SupplyGovernanceProposalRecord:
    """Persisted `067.sql` `supply_governance_proposals` native 2-Touch proposal."""

    proposal_id: UUID
    tenant_id: UUID
    proposal_kind: SupplyProposalKind
    target_ref: str
    premise_state_sha256: str
    payload_json: str
    justification: str
    status: SupplyProposalStatus
    proposer_oid: UUID
    proposer_display_name: str
    proposer_roles: tuple[str, ...]
    proposer_uti_sha256: str
    proposer_auth_age_seconds: int
    countersigner_oid: UUID | None
    countersigner_display_name: str | None
    countersigner_roles: tuple[str, ...]
    countersigner_uti_sha256: str | None
    countersigner_auth_age_seconds: int | None
    countersign_note: str | None
    worm_event_id: UUID | None
    expires_at_utc: datetime
    created_at_utc: datetime
    resolved_at_utc: datetime | None


@runtime_checkable
class EntraTidTenantResolverPort(Protocol):
    """Async Driven Port resolving Entra `tid` UUID -> platform `tenant_id` (`LIVE-BUG-04`)."""

    async def resolve_tenant_id_async(self, entra_tid: UUID) -> UUID | None: ...


@runtime_checkable
class WorkflowTraceRecorderPort(Protocol):
    """Driven Port persisting & querying `066.sql` Workflow Flight Recorder spans, diffs & witnesses."""

    async def record_span_batch_async(
        self,
        *,
        tenant_id: UUID,
        spans: tuple[WorkflowSpanEnvelope, ...],
    ) -> int: ...

    async def record_cognitive_witness_async(
        self,
        *,
        witness: CognitiveAccuracyWitness,
    ) -> None: ...

    async def get_trace_detail_level_ro_async(
        self,
        *,
        tenant_id: UUID,
    ) -> TraceRuntimeControlRecord: ...

    async def set_trace_detail_level_async(
        self,
        *,
        tenant_id: UUID,
        detail_level: TraceDetailLevel,
        actor_oid: UUID,
        reason: str,
        worm_event_id: UUID | None = None,
    ) -> TraceRuntimeControlRecord: ...

    async def list_traces_ro_async(
        self,
        *,
        tenant_id: UUID,
        limit: int = 50,
        offset: int = 0,
        status_filter: str | None = None,
        ui_action_filter: str | None = None,
        w3c_trace_id_prefix: str | None = None,
        error_only: bool = False,
    ) -> tuple[tuple[TraceSummaryRow, ...], int]: ...

    async def get_trace_detail_ro_async(
        self,
        *,
        tenant_id: UUID,
        w3c_trace_id: str,
    ) -> TraceDetailSnapshot | None: ...

    async def capture_eval_case_async(
        self,
        *,
        capture: EvalCaseCaptureInput,
    ) -> EvalCaseCaptureRecord: ...

    async def list_eval_cases_ro_async(
        self,
        *,
        tenant_id: UUID,
        limit: int = 50,
    ) -> tuple[EvalCaseCaptureRecord, ...]: ...

    async def list_diagnostics_audit_ro_async(
        self,
        *,
        tenant_id: UUID,
        limit: int = 50,
    ) -> tuple[TracePromptRevealAuditRecord, ...]: ...


@runtime_checkable
class PlatformSyncDaemonPort(Protocol):
    """Driven Port managing `067.sql` `platform_sync_daemons`, runs, dead letters & rate limits."""

    async def get_daemon_status_by_azp_ro_async(
        self,
        *,
        tenant_id: UUID,
        entra_client_app_id: UUID,
    ) -> PlatformSyncDaemonRecord | None: ...

    async def get_daemon_by_service_principal_ro_async(
        self,
        *,
        tenant_id: UUID,
        entra_service_principal_oid: UUID,
        daemon_mode: SyncDaemonMode,
    ) -> PlatformSyncDaemonRecord | None: ...

    async def is_daemon_active_ro_async(
        self,
        tenant_id: UUID,
        entra_service_principal_oid: UUID,
        granted_roles: frozenset[SystemRole],
    ) -> bool: ...

    async def list_daemons_ro_async(
        self,
        *,
        tenant_id: UUID,
    ) -> tuple[PlatformSyncDaemonRecord, ...]: ...

    async def register_or_update_daemon_async(
        self,
        *,
        tenant_id: UUID,
        daemon_name: str,
        daemon_mode: SyncDaemonMode,
        entra_client_app_id: UUID,
        allowed_watch_root_hint: str,
        max_files_per_hour: int,
        actor_oid: UUID,
        status: SyncDaemonStatus = SyncDaemonStatus.ACTIVE,
        entra_service_principal_oid: UUID = UUID(int=0),
        cert_thumbprint_sha256: str = "0" * 64,
    ) -> PlatformSyncDaemonRecord: ...

    async def set_daemon_status_async(
        self,
        *,
        tenant_id: UUID,
        daemon_id: UUID,
        status: SyncDaemonStatus,
        actor_oid: UUID,
        reason: str,
    ) -> PlatformSyncDaemonRecord: ...

    async def record_daemon_heartbeat_and_run_async(
        self,
        *,
        tenant_id: UUID,
        daemon_id: UUID,
        files_scanned: int,
        files_uploaded: int,
        files_quarantined: int,
        error_count: int,
        run_status: str,
        detail_json: str = "{}",
    ) -> SyncDaemonRunRecord: ...

    async def check_and_increment_daemon_rate_bucket_async(
        self,
        *,
        tenant_id: UUID,
        daemon_id: UUID,
        file_count_delta: int = 1,
    ) -> SyncDaemonRateCheckOutcome: ...

    async def list_daemon_runs_ro_async(
        self,
        *,
        tenant_id: UUID,
        daemon_id: UUID | None = None,
        limit: int = 50,
    ) -> tuple[SyncDaemonRunRecord, ...]: ...

    async def record_daemon_dead_letter_async(
        self,
        *,
        tenant_id: UUID,
        daemon_id: UUID,
        relative_path: str,
        file_sha256: str | None,
        error_code: str,
        error_detail: str,
    ) -> SyncDaemonDeadLetterRecord: ...

    async def list_daemon_dead_letters_ro_async(
        self,
        *,
        tenant_id: UUID,
        daemon_id: UUID | None = None,
        limit: int = 50,
    ) -> tuple[SyncDaemonDeadLetterRecord, ...]: ...

    async def resolve_daemon_dead_letter_async(
        self,
        *,
        tenant_id: UUID,
        dead_letter_id: UUID,
        resolution_action: str,
        note: str = "",
        actor_oid: UUID = UUID(int=0),
    ) -> SyncDaemonDeadLetterRecord: ...


@runtime_checkable
class PlatformOpsRoutingAndBudgetPort(Protocol):
    """Driven Port for `067.sql` queue routing, roster, 3-way Wall-4 budget & single-case cap bumps."""

    async def get_queue_routing_policy_ro_async(
        self,
        *,
        tenant_id: UUID,
    ) -> TenantQueueRoutingPolicyRecord: ...

    async def upsert_queue_routing_policy_async(
        self,
        *,
        policy: TenantQueueRoutingPolicyRecord,
        actor_oid: UUID,
    ) -> TenantQueueRoutingPolicyRecord: ...

    async def list_engineer_routing_roster_ro_async(
        self,
        *,
        tenant_id: UUID,
    ) -> tuple[EngineerRoutingRosterEntry, ...]: ...

    async def upsert_engineer_routing_roster_entry_async(
        self,
        *,
        entry: EngineerRoutingRosterEntry,
        actor_oid: UUID,
    ) -> EngineerRoutingRosterEntry: ...

    async def get_wall4_budget_partition_ro_async(
        self,
        *,
        tenant_id: UUID,
    ) -> TenantWall4BudgetPartitionRecord: ...

    async def upsert_wall4_budget_partition_async(
        self,
        *,
        partition: TenantWall4BudgetPartitionRecord,
        actor_oid: UUID,
        reason: str,
    ) -> TenantWall4BudgetPartitionRecord: ...

    async def request_case_finops_extension_async(
        self,
        *,
        tenant_id: UUID,
        quote_case_uuid: UUID,
        requested_delta_micro_inr: int,
        justification: str,
        requester_oid: UUID,
        revision_label: str = "R0",
    ) -> DemandCaseFinOpsExtensionRequestRecord: ...

    async def approve_case_finops_extension_async(
        self,
        *,
        tenant_id: UUID,
        quote_case_uuid: UUID,
        request_id: UUID | None,
        approved_delta_micro_inr: int,
        reason: str,
        approver_oid: UUID,
        worm_event_id: UUID | None = None,
    ) -> DemandCaseFinOpsExtensionRecord: ...

    async def list_case_finops_extensions_ro_async(
        self,
        *,
        tenant_id: UUID,
        quote_case_uuid: UUID | None = None,
        limit: int = 50,
    ) -> tuple[
        tuple[DemandCaseFinOpsExtensionRecord, ...],
        tuple[DemandCaseFinOpsExtensionRequestRecord, ...],
    ]: ...

    async def get_ops_pulse_summary_ro_async(
        self,
        *,
        tenant_id: UUID,
    ) -> PlatformOpsPulseSummaryRecord: ...

    async def load_legal_hold_frozen_snapshot_ro_async(
        self,
        *,
        tenant_id: UUID,
        snapshot_id: UUID,
    ) -> LegalHoldFrozenSnapshotRecord | None: ...


@runtime_checkable
class SupplyCompilationBrakeRepositoryPort(Protocol):
    """Sibling async Driven Port for `067.sql` `supply_compilation_brake_state` (`S5` non-breaking)."""

    async def get_brake_state_ro_async(
        self,
        *,
        tenant_id: UUID,
    ) -> SupplyCompilationBrakeStateRecord: ...

    async def set_brake_state_async(
        self,
        *,
        tenant_id: UUID,
        engaged: bool,
        reason: str,
        actor_oid: UUID,
    ) -> SupplyCompilationBrakeStateRecord: ...

    async def increment_safety_revocation_seq_async(
        self,
        *,
        tenant_id: UUID,
        reason: str,
        actor_oid: UUID,
    ) -> SupplyCompilationBrakeStateRecord: ...


@dataclass(frozen=True, slots=True)
class AtomicVerticalPackBindingSpec:
    """Typed domain spec for atomic `VERTICAL_PACK_BINDING_MUTATION` persistence inside countersign tx."""

    vertical_slug: str
    pack_semver: str
    pack_jcs_sha256: str
    actor_display_name: str = "SafetyApprover"


@dataclass(frozen=True, slots=True)
class AtomicSafetyRecallSpec:
    """Typed domain spec for atomic `SAFETY_RECALL_ACTIVATION` persistence inside countersign tx."""

    family_code: str
    bad_epoch_id: str
    actor_display_name: str = "SafetyApprover"


@dataclass(frozen=True, slots=True)
class AtomicCountersignOutcome:
    """Result of single-TX atomic countersign + optional WORM pin + domain mutation."""

    ratified_proposal: SupplyGovernanceProposalRecord
    worm_event_id: UUID | None
    committed_wal_lsn: str


@runtime_checkable
class SupplyGovernanceProposalRepositoryPort(Protocol):
    """Driven Port for native PG16 2-Touch `067.sql` `supply_governance_proposals`."""

    async def create_proposal_async(
        self,
        *,
        tenant_id: UUID,
        proposal_kind: SupplyProposalKind,
        target_ref: str,
        premise_state_sha256: str,
        payload_json: str,
        justification: str,
        proposer_oid: UUID,
        proposer_display_name: str,
        proposer_roles: tuple[str, ...],
        proposer_uti_sha256: str,
        proposer_auth_age_seconds: int,
        ttl_hours: int = 24,
    ) -> SupplyGovernanceProposalRecord: ...

    async def get_proposal_ro_async(
        self,
        *,
        tenant_id: UUID,
        proposal_id: UUID,
    ) -> SupplyGovernanceProposalRecord | None: ...

    async def list_proposals_ro_async(
        self,
        *,
        tenant_id: UUID,
        status_filter: SupplyProposalStatus | None = None,
        limit: int = 50,
    ) -> tuple[SupplyGovernanceProposalRecord, ...]: ...

    async def countersign_proposal_async(
        self,
        *,
        tenant_id: UUID,
        proposal_id: UUID,
        expected_premise_state_sha256: str,
        countersigner_oid: UUID,
        countersigner_display_name: str,
        countersigner_roles: tuple[str, ...],
        countersigner_uti_sha256: str,
        countersigner_auth_age_seconds: int,
        countersign_note: str = "",
        worm_event_id: UUID | None = None,
    ) -> SupplyGovernanceProposalRecord: ...

    async def countersign_proposal_atomic_async(
        self,
        *,
        tenant_id: UUID,
        proposal_id: UUID,
        expected_premise_state_sha256: str,
        countersigner_oid: UUID,
        countersigner_display_name: str,
        countersigner_roles: tuple[str, ...],
        countersigner_uti_sha256: str,
        countersigner_auth_age_seconds: int,
        countersign_note: str = "",
        worm_pin_input: WormGovernancePinInput | None = None,
        existing_worm_event_id: UUID | None = None,
        vertical_pack_binding: AtomicVerticalPackBindingSpec | None = None,
        safety_recall: AtomicSafetyRecallSpec | None = None,
    ) -> AtomicCountersignOutcome: ...

    async def reject_proposal_async(
        self,
        *,
        tenant_id: UUID,
        proposal_id: UUID,
        rejector_oid: UUID,
        reject_reason: str,
    ) -> SupplyGovernanceProposalRecord: ...


__all__: tuple[str, ...] = (
    "AtomicCountersignOutcome",
    "AtomicSafetyRecallSpec",
    "AtomicVerticalPackBindingSpec",
    "DemandCaseFinOpsExtensionRecord",
    "DemandCaseFinOpsExtensionRequestRecord",
    "EngineerRoutingRosterEntry",
    "EntraTidTenantResolverPort",
    "EvalCaseCaptureInput",
    "EvalCaseCaptureRecord",
    "LegalHoldFrozenSnapshotRecord",
    "PlatformOpsPulseSummaryRecord",
    "PlatformOpsRoutingAndBudgetPort",
    "PlatformSyncDaemonPort",
    "PlatformSyncDaemonRecord",
    "SupplyCompilationBrakeRepositoryPort",
    "SupplyCompilationBrakeStateRecord",
    "SupplyGovernanceProposalRecord",
    "SupplyGovernanceProposalRepositoryPort",
    "SupplyProposalKind",
    "SupplyProposalStatus",
    "SyncDaemonDeadLetterRecord",
    "SyncDaemonMode",
    "SyncDaemonRateCheckOutcome",
    "SyncDaemonRunRecord",
    "SyncDaemonStatus",
    "TenantQueueRoutingPolicyRecord",
    "TenantWall4BudgetPartitionRecord",
    "TraceDetailSnapshot",
    "TracePromptRevealAuditRecord",
    "TraceRuntimeControlRecord",
    "TraceSummaryRow",
    "TraceWormLinkRow",
    "WorkflowTraceRecorderPort",
)

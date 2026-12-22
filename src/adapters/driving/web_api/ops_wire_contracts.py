"""Pydantic v2 Wire Contracts for Platform Ops & Workflow Flight Recorder (`28` `/api/v1/ops/*` Routes).

Pure exact-integer/decimal wire contracts (`0` IEEE-754 floats, `0` regex lookarounds,
`0` client-supplied `tenant_id` on `*Request`, `0` brand literals, `0` untyped `dict[str, Any]`).
"""

from __future__ import annotations

import re
from typing import Annotated
from uuid import UUID

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    StrictInt,
    model_validator,
)

from src.core.shared_kernel.wall1_commercial_scrubber import assert_wall1_commercial_free

_HEX64_WIRE_RE = re.compile(r"\A[0-9a-fA-F]{64}\Z", re.ASCII)


def _validate_wall1_text(value: str) -> str:
    cleaned = value.strip()
    assert_wall1_commercial_free(cleaned, field_name="ops_text")
    return cleaned


def _validate_hex64(value: str) -> str:
    cleaned = value.strip().lower()
    if not _HEX64_WIRE_RE.fullmatch(cleaned):
        raise ValueError("Expected 64-character hexadecimal SHA-256 digest.")
    return cleaned


OpsSafeTextWire = Annotated[str, AfterValidator(_validate_wall1_text)]
OpsHex64Wire = Annotated[str, AfterValidator(_validate_hex64)]


class OpsWireRequestModel(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)


class OpsWireResponseModel(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)


# ---------------------------------------------------------------------------
# Nested Typed Wire Projections (`0` `Any`, `0` IEEE-754 floats)
# ---------------------------------------------------------------------------


class OpsPulseSummaryWire(OpsWireResponseModel):
    tenant_id: str
    active_demand_cases_count: StrictInt
    queued_demand_jobs_count: StrictInt
    oldest_queued_job_age_seconds: StrictInt
    pending_safety_proposals_count: StrictInt
    active_daemons_count: StrictInt
    paused_or_revoked_daemons_count: StrictInt
    dead_letter_count_24h: StrictInt
    supply_brake_engaged: StrictBool
    safety_revocation_seq: StrictInt
    supply_pending_triage_count: StrictInt
    supply_active_epoch_sha: str | None = None
    monthly_spend_micro_inr: StrictInt
    monthly_ceiling_micro_inr: StrictInt
    trace_detail_level: str
    computed_at_utc: str


class SyncDaemonRecordWire(OpsWireResponseModel):
    daemon_id: str
    tenant_id: str
    daemon_name: str
    daemon_mode: str
    entra_client_app_id: str
    entra_service_principal_oid: str
    cert_thumbprint_sha256: str
    status: str
    allowed_watch_root_hint: str
    max_files_per_hour: StrictInt
    last_heartbeat_at_utc: str | None = None
    created_at_utc: str
    updated_at_utc: str


class SyncDaemonRunWire(OpsWireResponseModel):
    run_id: str
    tenant_id: str
    daemon_id: str
    files_scanned: StrictInt
    files_uploaded: StrictInt
    files_quarantined: StrictInt
    error_count: StrictInt
    run_status: str
    detail_json: str
    recorded_at_utc: str


class SyncDaemonDeadLetterWire(OpsWireResponseModel):
    dead_letter_id: str
    tenant_id: str
    daemon_id: str
    relative_path: str
    file_sha256: str | None = None
    error_code: str
    error_detail: str
    created_at_utc: str
    resolved_status: str = "OPEN"
    resolved_at_utc: str | None = None


class QueueRoutingPolicyWire(OpsWireResponseModel):
    tenant_id: str
    routing_mode: str
    max_active_cases_per_engineer: StrictInt
    soft_wip_warn_threshold: StrictInt
    fast_lane_reserved_slots: StrictInt
    anti_shedding_floor_minutes: StrictInt
    complexity_escalation_threshold: StrictInt
    updated_at_utc: str


class EngineerRosterEntryWire(OpsWireResponseModel):
    tenant_id: str
    engineer_entra_oid: str
    engineer_display_name: str
    is_senior_reviewer: StrictBool
    is_available: StrictBool
    max_wip_cap: StrictInt
    specialties: list[str] = Field(default_factory=list)
    updated_at_utc: str


class Wall4BudgetPartitionWire(OpsWireResponseModel):
    tenant_id: str
    preset_code: str
    demand_monthly_cap_micro_inr: StrictInt
    supply_delta_monthly_cap_micro_inr: StrictInt
    safety_reserve_monthly_cap_micro_inr: StrictInt
    uat_shadow_monthly_cap_micro_inr: StrictInt
    per_build_fuse_micro_inr: StrictInt
    cold_start_seed_consumed: StrictBool
    updated_at_utc: str


class CaseFinOpsExtensionWire(OpsWireResponseModel):
    extension_id: str
    tenant_id: str
    quote_case_uuid: str
    approved_delta_micro_inr: StrictInt
    reason: str
    approver_oid: str
    worm_event_id: str | None = None
    created_at_utc: str


class CaseFinOpsExtensionRequestWire(OpsWireResponseModel):
    request_id: str
    tenant_id: str
    quote_case_uuid: str
    requested_delta_micro_inr: StrictInt
    justification: str
    requester_oid: str
    status: str
    created_at_utc: str
    revision_label: str = "R0"


class WormGovernancePinWire(OpsWireResponseModel):
    seq_id: StrictInt
    event_id: str
    tenant_id: str
    event_type: str
    file_sha256: str
    claim_check_uri: str | None = None
    artifact_id: str | None = None
    epoch_id: str | None = None
    entra_tid: str
    entra_oid: str
    actor_display_snapshot: str
    roles_exercised: list[str] = Field(default_factory=list)
    token_uti: str
    auth_mode: str
    reason_code: str
    decision_payload_json: str = "{}"
    payload_jcs_sha256: str
    notary_key_id: str
    notary_ed25519_sig_hex: str
    prev_chain_sha256: str
    row_chain_sha256: str
    recorded_at_utc: str
    signature_verified: StrictBool = True


class LegalHoldAuditPacketWire(OpsWireResponseModel):
    snapshot_id: str
    tenant_id: str
    quote_case_uuid: str
    revision_label: str
    turn_seq: StrictInt
    kernel_git_sha: str
    cartridge_merkle_root: str
    demand_evidence_merkle_root: str
    lifted_symbolic_envelope_merkle_root: str
    calibration_map_sha256: str
    v_live_sealed: list[StrictInt]
    compliance_and_scope_envelope_sha256: str
    authority_grant_chain_sha256: str
    prev_worm_chain_sha256: str
    kleppmann_fencing_token: StrictInt
    reproducibility_vector_sha256: str
    snapshot_sha256: str
    worm_chain_sha256: str
    notary_key_id: str
    notary_key_role_scope: str
    notary_public_key_hex: str
    notary_key_lifecycle_state: str
    notary_ed25519_sig_hex: str
    pinned_activation_seq: StrictInt
    issued_at_utc: str
    validity_expires_at_utc: str
    lifted_envelope_claim_blob_uri: str
    exported_at_utc: str
    retention_policy_years: StrictInt = 3
    notary_algorithm: str = "Ed25519+RFC8785-JCS"


class TraceRuntimeControlWire(OpsWireResponseModel):
    tenant_id: str
    trace_detail_level: str
    updated_by_oid: str | None = None
    updated_reason: str
    updated_at_utc: str


class TraceSummaryRowWire(OpsWireResponseModel):
    tenant_id: str
    w3c_trace_id: str
    root_ui_action_id: str
    root_operation_name: str
    root_status_code: str
    actor_oid: str | None = None
    started_at_utc: str
    total_duration_us: StrictInt
    span_count: StrictInt
    mutation_diff_count: StrictInt
    worm_link_count: StrictInt
    error_code: str | None = None
    cartridge_epoch_sha: str | None = None


class WorkflowSpanWire(OpsWireResponseModel):
    tenant_id: str
    w3c_trace_id: str
    w3c_span_id: str
    parent_span_id: str | None = None
    service_name: str
    ring_layer: str
    port_or_stage: str
    operation_name: str
    ui_action_id: str
    actor_oid: str | None = None
    status_code: str
    started_at_utc: str
    duration_us: StrictInt
    wal_lsn_after: str | None = None
    input_summary_json: str = "{}"
    output_summary_json: str = "{}"
    error_code: str | None = None
    cartridge_epoch_sha: str | None = None
    build_git_sha: str = "unknown"


class MutationDiffWire(OpsWireResponseModel):
    diff_seq_id: StrictInt
    tenant_id: str
    w3c_trace_id: str
    w3c_span_id: str | None = None
    tx_id: StrictInt
    wal_lsn: str
    table_name: str
    op_kind: str
    row_pk_json: str = "{}"
    changed_fields_json: str = "{}"
    redacted_columns: list[str] = Field(default_factory=list)
    truncated: StrictBool = False
    recorded_at_utc: str


class RagCandidateTraceItemWire(OpsWireResponseModel):
    rank: StrictInt
    chunk_or_family_id: str
    bm25_score_bps: StrictInt
    vector_sim_bps: StrictInt
    rrf_score_bps: StrictInt
    selected_into_context: StrictBool
    exclusion_reason: str | None = None


class CognitiveWitnessWire(OpsWireResponseModel):
    witness_id: str
    tenant_id: str
    w3c_trace_id: str
    w3c_span_id: str
    specialist_stage: str
    model_slot: str
    model_deployment: str
    cartridge_epoch_sha: str | None = None
    cognitive_prefix_sha256: str | None = None
    rag_candidates: list[RagCandidateTraceItemWire] = Field(default_factory=list)
    symbolic_verdict: str
    pre_pava_confidence_bps: StrictInt | None = None
    post_pava_confidence_bps: StrictInt | None = None
    physics_proof_summary_json: str = "{}"
    prompt_claim_blob_uri: str | None = None
    prompt_claim_sha256: str | None = None
    micro_inr_cost: StrictInt
    recorded_at_utc: str


class TraceWormLinkWire(OpsWireResponseModel):
    link_id: str
    tenant_id: str
    w3c_trace_id: str
    w3c_span_id: str | None = None
    worm_table_name: str
    worm_row_pk: str
    worm_chain_sha256: str
    linked_at_utc: str


class EvalCaseCaptureWire(OpsWireResponseModel):
    capture_id: str
    tenant_id: str
    w3c_trace_id: str
    root_cause_category: str
    target_cohort_slug: str
    title: str
    expected_invariant_summary: str
    review_status: str
    captured_by_oid: str
    sanitized_fixture_blob_uri: str | None = None
    created_at_utc: str
    cartridge_epoch_sha: str | None = None


class DiagnosticsRcFindingWire(OpsWireResponseModel):
    feedback_note_id: str
    tenant_id: str
    w3c_trace_id: str
    root_cause_category: str
    family_code: str | None = None
    created_at_utc: str


# ---------------------------------------------------------------------------
# Endpoint Request & Response Envelopes (`28` Routes)
# ---------------------------------------------------------------------------


class OpsPulseSummaryResponse(OpsWireResponseModel):
    pulse: OpsPulseSummaryWire


class OpsSyncDaemonListResponse(OpsWireResponseModel):
    daemons: list[SyncDaemonRecordWire] = Field(default_factory=list)


class RegisterSyncDaemonRequest(OpsWireRequestModel):
    daemon_name: OpsSafeTextWire = Field(..., min_length=2, max_length=120)
    sync_mode: str = Field(..., min_length=6, max_length=32)
    entra_app_client_id: UUID
    entra_service_principal_oid: UUID
    cert_thumbprint_sha256: OpsHex64Wire = Field(..., min_length=64, max_length=64)
    watched_root_label: OpsSafeTextWire = Field(default="", max_length=128)
    max_files_per_hour: StrictInt = Field(default=500, ge=1, le=100_000)


class RegisterSyncDaemonResponse(OpsWireResponseModel):
    daemon: SyncDaemonRecordWire
    worm_event_id: str | None = None


class MutateSyncDaemonStatusRequest(OpsWireRequestModel):
    new_status: str = Field(..., min_length=5, max_length=16)
    reason: OpsSafeTextWire = Field(..., min_length=3, max_length=400)


class RevokeSyncDaemonRequest(OpsWireRequestModel):
    reason: OpsSafeTextWire = Field(..., min_length=3, max_length=400)


class MutateSyncDaemonStatusResponse(OpsWireResponseModel):
    daemon: SyncDaemonRecordWire
    worm_event_id: str | None = None


class SyncDaemonRunsResponse(OpsWireResponseModel):
    daemon_id: str
    runs: list[SyncDaemonRunWire] = Field(default_factory=list)


class SyncDaemonDeadLettersResponse(OpsWireResponseModel):
    dead_letters: list[SyncDaemonDeadLetterWire] = Field(default_factory=list)


class ResolveSyncDaemonDeadLetterRequest(OpsWireRequestModel):
    resolution_action: str = Field(..., min_length=5, max_length=24)
    note: OpsSafeTextWire = Field(default="", max_length=400)


class ResolveSyncDaemonDeadLetterResponse(OpsWireResponseModel):
    dead_letter_id: str
    resolution_action: str
    resolved: StrictBool = True
    resolved_at_utc: str | None = None
    worm_event_id: str | None = None


class QueueRoutingPolicyResponse(OpsWireResponseModel):
    policy: QueueRoutingPolicyWire


class UpdateQueueRoutingPolicyRequest(OpsWireRequestModel):
    routing_mode: str = Field(default="HYBRID_OPTION_C", min_length=4, max_length=32)
    max_active_cases_per_engineer: StrictInt = Field(default=8, ge=1, le=50)
    soft_wip_warn_threshold: StrictInt = Field(default=6, ge=1, le=50)
    fast_lane_reserved_slots: StrictInt = Field(default=1, ge=0, le=10)
    anti_shedding_floor_minutes: StrictInt = Field(default=360, ge=60, le=4320)
    complexity_escalation_threshold: StrictInt = Field(default=50, ge=1, le=100)

    @model_validator(mode="after")
    def _enforce_soft_wip_le_cap(self) -> UpdateQueueRoutingPolicyRequest:
        if self.soft_wip_warn_threshold > self.max_active_cases_per_engineer:
            raise ValueError("SOFT_WIP_WARN_THRESHOLD_EXCEEDS_MAX_ACTIVE_CAP")
        return self


class EngineerRoutingRosterResponse(OpsWireResponseModel):
    roster: list[EngineerRosterEntryWire] = Field(default_factory=list)


class UpsertEngineerRosterEntryRequest(OpsWireRequestModel):
    engineer_display_name: OpsSafeTextWire = Field(..., min_length=2, max_length=160)
    is_senior_reviewer: StrictBool = False
    is_available: StrictBool = True
    max_wip_cap: StrictInt = Field(default=8, ge=1, le=50)
    specialties: list[str] = Field(default_factory=list)


class UpsertEngineerRosterEntryResponse(OpsWireResponseModel):
    entry: EngineerRosterEntryWire


class Wall4BudgetPartitionResponse(OpsWireResponseModel):
    partition: Wall4BudgetPartitionWire


class UpdateWall4BudgetPartitionRequest(OpsWireRequestModel):
    preset_code: str = Field(default="BALANCED_60_30_10", min_length=4, max_length=32)
    demand_monthly_cap_micro_inr: StrictInt = Field(..., ge=0, le=50_000_000_000)
    supply_delta_monthly_cap_micro_inr: StrictInt = Field(..., ge=0, le=50_000_000_000)
    safety_reserve_monthly_cap_micro_inr: StrictInt = Field(..., ge=0, le=50_000_000_000)
    uat_shadow_monthly_cap_micro_inr: StrictInt = Field(..., ge=0, le=3_000_000_000)
    per_build_fuse_micro_inr: StrictInt = Field(default=500_000_000, ge=10_000_000, le=2_000_000_000)
    reason: OpsSafeTextWire = Field(..., min_length=3, max_length=400)

    @model_validator(mode="after")
    def _enforce_wall4_sum(self) -> UpdateWall4BudgetPartitionRequest:
        total = (
            self.demand_monthly_cap_micro_inr
            + self.supply_delta_monthly_cap_micro_inr
            + self.safety_reserve_monthly_cap_micro_inr
            + self.uat_shadow_monthly_cap_micro_inr
        )
        if total > 50_000_000_000:
            raise ValueError("WALL4_PARTITION_EXCEEDS_50K_INR_CEILING")
        return self


class CaseFinOpsExtensionsResponse(OpsWireResponseModel):
    extensions: list[CaseFinOpsExtensionWire] = Field(default_factory=list)
    requests: list[CaseFinOpsExtensionRequestWire] = Field(default_factory=list)


class ExtendCaseFinOpsCapRequest(OpsWireRequestModel):
    request_id: UUID | None = None
    approved_delta_micro_inr: StrictInt = Field(..., ge=1, le=5_000_000_000)
    reason: OpsSafeTextWire = Field(..., min_length=3, max_length=500)


class ExtendCaseFinOpsCapResponse(OpsWireResponseModel):
    extension: CaseFinOpsExtensionWire
    worm_event_id: str | None = None


class LegalHoldLedgerResponse(OpsWireResponseModel):
    retention_years: StrictInt = 3
    chain_valid: StrictBool = True
    checked_row_count: StrictInt = 0
    head_chain_sha256: str = ""
    pins: list[WormGovernancePinWire] = Field(default_factory=list)


class OfflineVerifyLedgerRequest(OpsWireRequestModel):
    limit: StrictInt = Field(default=100, ge=1, le=500)


class OfflineVerifyLedgerResponse(OpsWireResponseModel):
    chain_valid: StrictBool
    checked_row_count: StrictInt
    head_chain_sha256: str = ""
    active_notary_key_id: str = ""
    failure_reason: str | None = None


class LegalHoldAuditPacketResponse(OpsWireResponseModel):
    snapshot_id: str
    packet_sha256: str
    verified: StrictBool
    packet: LegalHoldAuditPacketWire


class DiagnosticsAuditStripResponse(OpsWireResponseModel):
    raw_prompt_exposure_events: list[WormGovernancePinWire] = Field(default_factory=list)
    trace_detail_level_changes: list[WormGovernancePinWire] = Field(default_factory=list)
    eval_captures_count: StrictInt = 0


class TraceDetailLevelResponse(OpsWireResponseModel):
    control: TraceRuntimeControlWire


class UpdateTraceDetailLevelRequest(OpsWireRequestModel):
    trace_detail_level: str = Field(..., min_length=6, max_length=32)
    reason: OpsSafeTextWire = Field(..., min_length=3, max_length=400)


class TracesListResponse(OpsWireResponseModel):
    total_count: StrictInt = 0
    traces: list[TraceSummaryRowWire] = Field(default_factory=list)


class TraceDetailResponse(OpsWireResponseModel):
    w3c_trace_id: str
    spans: list[WorkflowSpanWire] = Field(default_factory=list)
    mutation_diffs: list[MutationDiffWire] = Field(default_factory=list)
    cognitive_witnesses: list[CognitiveWitnessWire] = Field(default_factory=list)
    worm_links: list[TraceWormLinkWire] = Field(default_factory=list)


class RawPromptRevealRequest(OpsWireRequestModel):
    witness_id: UUID
    justification: OpsSafeTextWire = Field(..., min_length=10, max_length=500)


class RawPromptRevealResponse(OpsWireResponseModel):
    w3c_trace_id: str
    witness_id: str
    prompt_claim_blob_uri: str | None = None
    prompt_claim_sha256: str | None = None
    nda_scrubbed_prompt_payload: str
    read_audit_recorded: StrictBool = True
    worm_audit_event_id: str | None = None


class CaptureEvalCaseRequest(OpsWireRequestModel):
    root_cause_category: str = Field(..., min_length=4, max_length=64)
    target_eval_corpus: str = Field(default="DEV_SANDBOX_REGRESSION", min_length=4, max_length=64)
    expected_behavior_json: OpsSafeTextWire = Field(default="{}", max_length=16384)
    operator_notes: OpsSafeTextWire = Field(..., min_length=4, max_length=2000)
    cartridge_epoch_sha: OpsHex64Wire | None = Field(default=None, min_length=64, max_length=64)
    title: OpsSafeTextWire | None = Field(default=None, max_length=200)
    sanitized_fixture_blob_uri: str | None = Field(default=None, max_length=254)


class CaptureEvalCaseResponse(OpsWireResponseModel):
    capture: EvalCaseCaptureWire


class ProposeRcFindingRequest(OpsWireRequestModel):
    root_cause_category: str = Field(..., min_length=4, max_length=64)
    summary_text: OpsSafeTextWire = Field(..., min_length=6, max_length=1000)
    family_code: str | None = Field(default=None, max_length=64)
    source_case_uuid: UUID | None = None


class ProposeRcFindingResponse(OpsWireResponseModel):
    finding: DiagnosticsRcFindingWire


# ---------------------------------------------------------------------------
# FR-01 / 070.sql Self-Service Corporate Directory Discovery & User Access Wire
# ---------------------------------------------------------------------------


class DirectoryUserSearchItemWire(OpsWireResponseModel):
    entra_tid: str
    entra_oid: str
    display_name: str
    upn: str
    mail: str | None = None
    # null = not checked (the directory permission in use cannot read the flag).
    account_enabled: StrictBool | None = None
    account_kind: str
    onboarding_state: str = "NOT_ONBOARDED"
    active_roles: list[str] = Field(default_factory=list)
    pending_proposal_roles: list[str] = Field(default_factory=list)


class DirectoryUserSearchResponse(OpsWireResponseModel):
    query: str
    candidates: list[DirectoryUserSearchItemWire] = Field(default_factory=list)


class UserRoleBindingWire(OpsWireResponseModel):
    tenant_id: str
    entra_oid: str
    display_name: str
    upn: str
    role_code: str
    binding_status: str
    grant_origin: str
    is_external_guest: StrictBool = False
    guest_confirmed_by_oid: str | None = None
    granted_by_oid: str
    countersigned_by_oid: str | None = None
    proposal_id: str | None = None
    grant_worm_event_id: str | None = None
    revoke_worm_event_id: str | None = None
    revoked_by_oid: str | None = None
    revoke_reason: str | None = None
    granted_at_utc: str
    revoked_at_utc: str | None = None


class UserAccessProposalWire(OpsWireResponseModel):
    proposal_id: str
    tenant_id: str
    target_entra_oid: str
    target_display_name: str
    target_upn: str
    is_external_guest: StrictBool = False
    guest_confirmed: StrictBool = False
    requested_role_code: str
    justification: str
    proposer_entra_oid: str
    proposer_display_name: str
    proposer_auth_age_seconds: StrictInt
    countersigner_entra_oid: str | None = None
    countersigner_display_name: str | None = None
    countersigner_auth_age_seconds: StrictInt | None = None
    proposal_status: str
    propose_worm_event_id: str | None = None
    ratify_worm_event_id: str | None = None
    reject_reason: str | None = None
    created_at_utc: str
    expires_at_utc: str
    decided_at_utc: str | None = None


class TwoKeyContinuityHealthWire(OpsWireResponseModel):
    active_finops_admin_count: StrictInt
    active_catalog_steward_count: StrictInt
    active_safety_approver_count: StrictInt
    healthy_two_key_continuity: StrictBool
    warnings: list[str] = Field(default_factory=list)


class TeamAccessPrincipalSummaryWire(OpsWireResponseModel):
    entra_oid: str
    display_name: str
    upn: str
    is_external_guest: StrictBool = False
    onboarding_state: str
    active_roles: list[str] = Field(default_factory=list)
    revoked_roles: list[str] = Field(default_factory=list)
    pending_proposal_roles: list[str] = Field(default_factory=list)


class OpsUserAccessRosterResponse(OpsWireResponseModel):
    tenant_id: str
    continuity_health: TwoKeyContinuityHealthWire
    principals: list[TeamAccessPrincipalSummaryWire] = Field(default_factory=list)
    bindings: list[UserRoleBindingWire] = Field(default_factory=list)
    pending_proposals: list[UserAccessProposalWire] = Field(default_factory=list)


class RoutingRosterOnboardingWire(OpsWireRequestModel):
    enroll_in_routing_roster: StrictBool = False
    is_senior_reviewer: StrictBool = False
    max_wip_cap: StrictInt = Field(default=8, ge=1, le=50)
    specialty_families: list[str] = Field(default_factory=list)


class GrantUserAccessRequest(OpsWireRequestModel):
    target_entra_oid: UUID
    # The target's directory tenant, as returned by the directory search. May be omitted only
    # for a person this tenant already has a binding or proposal for.
    target_entra_tid: UUID | None = None
    target_display_name: OpsSafeTextWire = Field(..., min_length=1, max_length=160)
    target_upn: str = Field(..., min_length=3, max_length=254)
    requested_role_code: str = Field(..., min_length=4, max_length=48)
    justification: OpsSafeTextWire = Field(
        default="Standard Workbench role onboarding",
        min_length=3,
        max_length=1000,
    )
    confirm_external_guest: StrictBool = False
    routing_roster_onboarding: RoutingRosterOnboardingWire | None = None
    enroll_in_routing_roster: StrictBool = False
    is_senior_reviewer: StrictBool = False
    max_wip_cap: StrictInt = Field(default=8, ge=1, le=50)
    specialty_families: list[str] = Field(default_factory=list)


class GrantUserAccessResponse(OpsWireResponseModel):
    execution_lane: str
    binding: UserRoleBindingWire | None = None
    proposal: UserAccessProposalWire | None = None
    worm_event_id: str
    committed_wal_lsn: str


class CountersignUserAccessProposalRequest(OpsWireRequestModel):
    note: OpsSafeTextWire = Field(
        default="Peer-reviewed and ratified 2-touch access proposal",
        min_length=3,
        max_length=512,
    )


class CountersignUserAccessProposalResponse(OpsWireResponseModel):
    proposal: UserAccessProposalWire
    binding: UserRoleBindingWire
    worm_event_id: str
    committed_wal_lsn: str


class RevokeUserAccessRequest(OpsWireRequestModel):
    role_codes_to_revoke: list[str] = Field(default_factory=list)
    role_code: str | None = Field(default=None, max_length=48)
    suspend_all_access: StrictBool | None = None
    reason: OpsSafeTextWire = Field(..., min_length=3, max_length=512)
    continuity_override_reason: OpsSafeTextWire | None = Field(default=None, max_length=512)


class PrincipalRevocationFenceWire(OpsWireResponseModel):
    tenant_id: str
    entra_oid: str
    revoked_tokens_issued_at_or_before_epoch: StrictInt
    is_suspended: StrictBool
    revoked_by_oid: str
    reason_code: str
    worm_event_id: str | None = None
    updated_at_utc: str


class RevokeUserAccessResponse(OpsWireResponseModel):
    fence: PrincipalRevocationFenceWire
    routing_roster_disabled: StrictBool
    continuity_health: TwoKeyContinuityHealthWire
    worm_event_id: str
    committed_wal_lsn: str


__all__ = [
    "CaptureEvalCaseRequest",
    "CaptureEvalCaseResponse",
    "CaseFinOpsExtensionRequestWire",
    "CaseFinOpsExtensionWire",
    "CaseFinOpsExtensionsResponse",
    "CognitiveWitnessWire",
    "CountersignUserAccessProposalRequest",
    "CountersignUserAccessProposalResponse",
    "DiagnosticsAuditStripResponse",
    "DiagnosticsRcFindingWire",
    "DirectoryUserSearchItemWire",
    "DirectoryUserSearchResponse",
    "EngineerRosterEntryWire",
    "EngineerRoutingRosterResponse",
    "EvalCaseCaptureWire",
    "ExtendCaseFinOpsCapRequest",
    "ExtendCaseFinOpsCapResponse",
    "GrantUserAccessRequest",
    "GrantUserAccessResponse",
    "LegalHoldAuditPacketResponse",
    "LegalHoldAuditPacketWire",
    "LegalHoldLedgerResponse",
    "MutateSyncDaemonStatusRequest",
    "MutateSyncDaemonStatusResponse",
    "MutationDiffWire",
    "OfflineVerifyLedgerRequest",
    "OfflineVerifyLedgerResponse",
    "OpsHex64Wire",
    "OpsPulseSummaryResponse",
    "OpsPulseSummaryWire",
    "OpsSafeTextWire",
    "OpsSyncDaemonListResponse",
    "OpsUserAccessRosterResponse",
    "OpsWireRequestModel",
    "OpsWireResponseModel",
    "PrincipalRevocationFenceWire",
    "ProposeRcFindingRequest",
    "ProposeRcFindingResponse",
    "QueueRoutingPolicyResponse",
    "QueueRoutingPolicyWire",
    "RagCandidateTraceItemWire",
    "RawPromptRevealRequest",
    "RawPromptRevealResponse",
    "RegisterSyncDaemonRequest",
    "RegisterSyncDaemonResponse",
    "ResolveSyncDaemonDeadLetterRequest",
    "ResolveSyncDaemonDeadLetterResponse",
    "RevokeSyncDaemonRequest",
    "RevokeUserAccessRequest",
    "RevokeUserAccessResponse",
    "RoutingRosterOnboardingWire",
    "SyncDaemonDeadLetterWire",
    "SyncDaemonDeadLettersResponse",
    "SyncDaemonRecordWire",
    "SyncDaemonRunWire",
    "SyncDaemonRunsResponse",
    "TeamAccessPrincipalSummaryWire",
    "TraceDetailLevelResponse",
    "TraceDetailResponse",
    "TraceRuntimeControlWire",
    "TraceSummaryRowWire",
    "TraceWormLinkWire",
    "TracesListResponse",
    "TwoKeyContinuityHealthWire",
    "UpdateQueueRoutingPolicyRequest",
    "UpdateTraceDetailLevelRequest",
    "UpdateWall4BudgetPartitionRequest",
    "UpsertEngineerRosterEntryRequest",
    "UpsertEngineerRosterEntryResponse",
    "UserAccessProposalWire",
    "UserRoleBindingWire",
    "Wall4BudgetPartitionResponse",
    "Wall4BudgetPartitionWire",
    "WorkflowSpanWire",
    "WormGovernancePinWire",
]

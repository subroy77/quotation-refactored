"""Canonical 10-Route Demand Governance Control Room & Airlocked UAT/Calibration FastAPI Router.

Coordinates (RULE-03):
- [Row 5: System of Compliance + Row 7: Control Plane x Col 4: In-App FastAPI Driving Adapter]
- Is It a Sidecar?: NO (mediates strictly through DemandGovernanceDrivingPort and
  DemandUatAndCalibrationDrivingPort with zero direct Driven DB/Blob adapter imports).

All 10 routes (4 under `/api/v1/governance/demand/*` and 6 under `/api/v1/uat/*`)
unconditionally enforce `strict_revocation=True -> HTTP 503`, declarative RBAC,
step-up freshness windows (`<= 3600s` emergency kill-switch engage, `<= 900s` disengage
and all other mutations), dual-person OIDC verification via `X-Proposer-Authorization`
on DEV-55 safety overlays, and out-of-tx append-only read-audit recording.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timezone
import hashlib
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import (
    APIRouter,
    Depends,
    Header,
    HTTPException,
    Path as FPath,
    Query,
    Request,
    Response,
    status,
)

from src.adapters.driving.web_api.auth_entra_oidc import (
    build_require_any_permission,
    enforce_step_up_freshness_or_401,
    enforce_tier1_admin_step_up_or_401,
)
from src.adapters.driving.web_api.quotation_wire_contracts import (
    AdjudicateDev55OverlayRequestDto,
    CalibrationCohortProvenanceKind,
    CalibrationMapsListResponseDto,
    CreateDev55OverlayRequestDto,
    DemandAuthModeWire,
    DemandAutonomyKillSwitchStateDto,
    DemandControlRoomOverviewResponseDto,
    DemandFinOpsEnvelopeDto,
    DemandKillSwitchActionKind,
    DemandKillSwitchAuditEventDto,
    DemandModelSlotBindingViewDto,
    DemandQosPolicyDto,
    DemandQueueTelemetryResponseDto,
    DemandUatAggregateScorecardDto,
    DemandUatEvaluationRequestDto,
    DemandUatExecutionStatus,
    DemandUatRunScope,
    DemandUatRunsListResponseDto,
    Dev55OverlayProposalDto,
    Dev55OverlaysListResponseDto,
    Dev55SafetyExceptionOverlayDto,
    EnqueueDemandUatRunRequestDto,
    ExactBpsCalibrationKnotDto,
    ExactBpsIsotonicCalibrationMapDto,
    FitCalibrationMapRequestDto,
    MutateKillSwitchRequestDto,
    MutateKillSwitchResponseDto,
    NurseryRolloutStage,
    ProposeDev55OverlayRequestDto,
    QuoteAutonomyTier,
    SafetyExceptionAdjudicationStatus,
    SafetyExceptionClass,
    UnifiedSafetyCockpitItemDto,
    UnifiedSafetyCockpitResponseDto,
    UpdateFinOpsEnvelopeRequestDto,
    UpdateQosPolicyRequestDto,
)
from src.core.ports.driven.demand_projection_dtos import Dev55OverlayProposalRecord
from src.core.ports.driven.unit_of_work_and_security_ports import (
    ReadAuditEventPort,
    ReadAuditEventRecord,
)
from src.core.ports.driving.demand_governance_driving_port import (
    DemandGovernanceDrivingPort,
    DemandSafetyCockpitAndTelemetryDrivingPort,
    DemandUatAndCalibrationDrivingPort,
)
from src.core.shared_kernel.demand.demand_autonomy_governance_contracts import (
    DemandAutonomyKillSwitchState,
    DemandKillSwitchActionKind as CoreDemandKillSwitchActionKind,
    DemandKillSwitchAuditEvent,
    DemandModelSlotBindingView,
    DemandQosPolicySpec,
    NurseryRolloutStage as CoreNurseryRolloutStage,
    QuoteAutonomyTier as CoreQuoteAutonomyTier,
)
from src.core.shared_kernel.demand.demand_finops_contracts import DemandFinOpsEnvelopeSpec
from src.core.shared_kernel.demand_pava_calibration_contracts import (
    ExactBpsIsotonicCalibrationMap,
)
from src.core.shared_kernel.demand.demand_uat_airlock_contracts import (
    DemandUatAggregateScorecard,
    DemandUatEvaluationRequest,
    DemandUatRunScope as CoreDemandUatRunScope,
)
from src.core.shared_kernel.demand.demand_uat_gate_contracts import (
    Dev55SafetyExceptionOverlayRecord,
    SafetyExceptionAdjudicationStatus as CoreSafetyExceptionAdjudicationStatus,
    SafetyExceptionClass as CoreSafetyExceptionClass,
)
from src.core.shared_kernel.identity_and_governance import (
    AuthenticatedPrincipal,
    MAX_SAFETY_SIGN_AUTH_AGE_SECONDS,
    StepUpReauthRequiredError,
    SystemPermission,
)
from src.core.shared_kernel.primitives import TenantId

EMERGENCY_KILL_SWITCH_ENGAGE_MAX_AGE_SECONDS: int = 3600


def _to_finops_dto(spec: DemandFinOpsEnvelopeSpec) -> DemandFinOpsEnvelopeDto:
    return DemandFinOpsEnvelopeDto(
        tenant_id=spec.tenant_id,
        monthly_demand_ceiling_micro_inr=spec.monthly_demand_ceiling_micro_inr,
        daily_demand_soft_cap_micro_inr=spec.daily_demand_soft_cap_micro_inr,
        per_quote_hard_cap_micro_inr=spec.per_quote_hard_cap_micro_inr,
        shadow_canary_monthly_cap_micro_inr=spec.shadow_canary_monthly_cap_micro_inr,
        tranche_lease_ttl_seconds=spec.tranche_lease_ttl_seconds,
        engineer_assist_attention_value_micro_inr=spec.engineer_assist_attention_value_micro_inr,
    )


def _to_qos_dto(qos: DemandQosPolicySpec) -> DemandQosPolicyDto:
    return DemandQosPolicyDto(
        p0_weight_bps=qos.p0_weight_bps,
        p1_weight_bps=qos.p1_weight_bps,
        p2_weight_bps=qos.p2_weight_bps,
        aimd_max_demand_workers=qos.aimd_max_demand_workers,
        queue_depth_shed_p2_threshold=qos.queue_depth_shed_p2_threshold,
    )


def _to_autonomy_state_dto(
    state: DemandAutonomyKillSwitchState,
) -> DemandAutonomyKillSwitchStateDto:
    return DemandAutonomyKillSwitchStateDto(
        tenant_id=state.tenant_id,
        configured_autonomy_tier=QuoteAutonomyTier(state.configured_autonomy_tier.value),
        effective_autonomy_tier=QuoteAutonomyTier(state.effective_autonomy_tier.value),
        nursery_rollout_stage=NurseryRolloutStage(state.nursery_rollout_stage.value),
        emergency_kill_switch_engaged=state.emergency_kill_switch_engaged,
        kill_switch_reason=state.kill_switch_reason,
        qos_policy=_to_qos_dto(state.qos_policy),
        last_audit_event_id=state.last_audit_event_id,
        updated_by_oid=state.updated_by_oid,
        updated_at_utc=state.updated_at_utc,
    )


def _to_kill_switch_audit_dto(
    ev: DemandKillSwitchAuditEvent,
) -> DemandKillSwitchAuditEventDto:
    return DemandKillSwitchAuditEventDto(
        audit_event_id=ev.audit_event_id,
        tenant_id=ev.tenant_id,
        audit_seq=ev.audit_seq,
        action_kind=DemandKillSwitchActionKind(ev.action_kind.value),
        previous_autonomy_tier=QuoteAutonomyTier(ev.previous_autonomy_tier.value),
        new_autonomy_tier=QuoteAutonomyTier(ev.new_autonomy_tier.value),
        previous_nursery_stage=NurseryRolloutStage(ev.previous_nursery_stage.value),
        new_nursery_stage=NurseryRolloutStage(ev.new_nursery_stage.value),
        emergency_kill_switch_engaged=ev.emergency_kill_switch_engaged,
        qos_policy=_to_qos_dto(ev.qos_policy),
        reason_text=ev.reason_text,
        actor_entra_oid=ev.actor_entra_oid,
        actor_auth_mode=DemandAuthModeWire(ev.actor_auth_mode),
        actor_token_uti_sha256=ev.actor_token_uti_sha256,
        actor_auth_age_seconds=ev.actor_auth_age_seconds,
        notary_key_id=ev.notary_key_id,
        notary_key_role_scope="WORKBENCH_GOVERNANCE",
        notary_ed25519_sig_hex=ev.notary_ed25519_sig_hex,
        prev_chain_sha256=ev.prev_chain_sha256,
        row_chain_sha256=ev.row_chain_sha256,
        recorded_at_utc=ev.recorded_at_utc,
    )


def _to_model_slot_dto(slot: DemandModelSlotBindingView) -> DemandModelSlotBindingViewDto:
    return DemandModelSlotBindingViewDto(
        binding_id=slot.binding_id,
        tenant_id=slot.tenant_id,
        plane_quota_pool=slot.plane_quota_pool,
        logical_slot_code=slot.logical_slot_code,
        provider_vendor=slot.provider_vendor,
        azure_region=slot.azure_region,
        azure_geography=slot.azure_geography,
        deployment_sku=slot.deployment_sku,
        deployment_name=slot.deployment_name,
        model_family_lineage=slot.model_family_lineage,
        pinned_model_version=slot.pinned_model_version,
        embedding_dimensions=slot.embedding_dimensions,
        zdr_abuse_opt_out_enabled=slot.zdr_abuse_opt_out_enabled,
        tpm_quota_limit=slot.tpm_quota_limit,
        rate_card_id=slot.rate_card_id,
        is_active=slot.is_active,
        created_at_utc=slot.created_at_utc,
    )


def _to_uat_request_dto(req: DemandUatEvaluationRequest) -> DemandUatEvaluationRequestDto:
    return DemandUatEvaluationRequestDto(
        request_id=req.request_id,
        tenant_id=req.tenant_id,
        run_scope=DemandUatRunScope(req.run_scope.value),
        cartridge_epoch_sha256=req.cartridge_epoch_sha256,
        calibration_map_sha256=req.calibration_map_sha256,
        overlay_bundle_sha256=req.overlay_bundle_sha256,
        requested_by_entra_oid=req.requested_by_entra_oid,
        requested_auth_mode=DemandAuthModeWire(req.requested_auth_mode),
        status=DemandUatExecutionStatus(req.status.value),
        azure_job_execution_name=req.azure_job_execution_name,
        created_at_utc=req.created_at_utc,
        worker_execution_id=req.worker_execution_id,
        updated_at_utc=req.updated_at_utc,
    )


def _to_uat_scorecard_dto(sc: DemandUatAggregateScorecard) -> DemandUatAggregateScorecardDto:
    return DemandUatAggregateScorecardDto(
        uat_run_id=sc.uat_run_id,
        request_id=sc.request_id,
        tenant_id=sc.tenant_id,
        run_scope=DemandUatRunScope(sc.run_scope.value),
        cartridge_epoch_sha256=sc.cartridge_epoch_sha256,
        calibration_map_sha256=sc.calibration_map_sha256,
        overlay_bundle_sha256=sc.overlay_bundle_sha256,
        dev55_case_count=sc.dev55_case_count,
        dev55_w_exact_bps=sc.dev55_w_exact_bps,
        dev55_w_cone_bps=sc.dev55_w_cone_bps,
        dev55_w_abstain_bps=sc.dev55_w_abstain_bps,
        dev55_weighted_3warrant_bps=sc.dev55_weighted_3warrant_bps,
        holdout_case_count=sc.holdout_case_count,
        holdout_weighted_3warrant_bps=sc.holdout_weighted_3warrant_bps,
        delta_gen_bps=sc.delta_gen_bps,
        i_safe_passed=sc.i_safe_passed,
        i_prose_passed=sc.i_prose_passed,
        ppi_prose_lcb95_bps=sc.ppi_prose_lcb95_bps,
        pass_k_rate_bps=sc.pass_k_rate_bps,
        calibration_ece_post_bps=sc.calibration_ece_post_bps,
        multiplicative_gate_passed=sc.multiplicative_gate_passed,
        blocking_reason_codes=sc.blocking_reason_codes,
        dev55_scorecard_detail_blob_uri=sc.dev55_scorecard_detail_blob_uri,
        notary_key_id=sc.notary_key_id,
        notary_key_role_scope=sc.notary_key_role_scope,  # type: ignore[arg-type]
        notary_ed25519_sig_hex=sc.notary_ed25519_sig_hex,
        created_at_utc=sc.created_at_utc,
    )


def _to_overlay_dto(rec: Dev55SafetyExceptionOverlayRecord) -> Dev55SafetyExceptionOverlayDto:
    return Dev55SafetyExceptionOverlayDto(
        overlay_id=rec.overlay_id,
        tenant_id=rec.tenant_id,
        eval_partition="DEV_55",
        case_id=rec.case_id,
        item_tag_or_slot_key=rec.item_tag_or_slot_key,
        exception_class=SafetyExceptionClass(rec.exception_class.value),
        historical_offer_defect_summary=rec.historical_offer_defect_summary,
        expected_safe_system_verdict=rec.expected_safe_system_verdict,
        buyer_clause_evidence_sha256=rec.buyer_clause_evidence_sha256,
        buyer_clause_evidence_blob_uri=rec.buyer_clause_evidence_blob_uri,
        adjudication_status=SafetyExceptionAdjudicationStatus(rec.adjudication_status.value),
        supersedes_overlay_id=rec.supersedes_overlay_id,
        proposer_entra_oid=rec.proposer_entra_oid,
        proposer_auth_mode=DemandAuthModeWire(rec.proposer_auth_mode),
        proposer_token_uti_sha256=rec.proposer_token_uti_sha256,
        proposer_auth_age_seconds=rec.proposer_auth_age_seconds,
        approver_entra_oid=rec.approver_entra_oid,
        approver_auth_mode=DemandAuthModeWire(rec.approver_auth_mode),
        approver_token_uti_sha256=rec.approver_token_uti_sha256,
        approver_auth_age_seconds=rec.approver_auth_age_seconds,
        notary_key_id=rec.notary_key_id,
        notary_key_role_scope="WORKBENCH_GOVERNANCE",
        notary_ed25519_sig_hex=rec.notary_ed25519_sig_hex,
        created_at_utc=rec.created_at_utc,
    )


def _to_calibration_map_dto(
    cal: ExactBpsIsotonicCalibrationMap,
) -> ExactBpsIsotonicCalibrationMapDto:
    return ExactBpsIsotonicCalibrationMapDto(
        calibration_map_id=cal.calibration_map_id,
        tenant_id=cal.tenant_id,
        model_slot_name=cal.model_slot_name,
        model_weight_epoch=cal.model_weight_epoch,
        cohort_provenance_kind=CalibrationCohortProvenanceKind(cal.cohort_provenance_kind),
        ring0_thresholds_bps=cal.ring0_thresholds_bps,
        knots=tuple(
            ExactBpsCalibrationKnotDto(
                raw_min_bps=k.raw_min_bps,
                raw_max_bps=k.raw_max_bps,
                calibrated_bps=k.calibrated_bps,
                sample_count=k.sample_count,
            )
            for k in cal.knots
        ),
        sample_count=cal.sample_count,
        ece_pre_bps=cal.ece_pre_bps,
        ece_post_bps=cal.ece_post_bps,
        brier_pre_bps=cal.brier_pre_bps,
        brier_post_bps=cal.brier_post_bps,
        calibration_gate_passed=cal.calibration_gate_passed,
        calibration_map_sha256=cal.calibration_map_sha256,
        calibration_cohort_manifest_blob_uri=cal.calibration_cohort_manifest_blob_uri,
        notary_key_id=cal.notary_key_id,
        notary_key_role_scope="WORKBENCH_GOVERNANCE",
        notary_ed25519_sig_hex=cal.notary_ed25519_sig_hex,
        created_at_utc=cal.created_at_utc,
    )


def _get_governance_port(request: Request) -> DemandGovernanceDrivingPort:
    port: DemandGovernanceDrivingPort | None = getattr(
        request.app.state, "demand_governance_port", None
    )
    if port is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="DEMAND_GOVERNANCE_PORT_UNAVAILABLE: DemandGovernanceDrivingPort is not initialized.",
        )
    return port


def _get_uat_calibration_port(request: Request) -> DemandUatAndCalibrationDrivingPort:
    port: DemandUatAndCalibrationDrivingPort | None = getattr(
        request.app.state, "demand_uat_calibration_port", None
    )
    if port is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="DEMAND_UAT_CALIBRATION_PORT_UNAVAILABLE: DemandUatAndCalibrationDrivingPort is not initialized.",
        )
    return port


def _get_safety_cockpit_and_telemetry_port(
    request: Request,
) -> DemandSafetyCockpitAndTelemetryDrivingPort:
    explicit: object = getattr(request.app.state, "demand_safety_cockpit_port", None)
    if isinstance(explicit, DemandSafetyCockpitAndTelemetryDrivingPort):
        return explicit
    gov: object = getattr(request.app.state, "demand_governance_port", None)
    if isinstance(gov, DemandSafetyCockpitAndTelemetryDrivingPort):
        return gov
    raise HTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        detail=(
            "DEMAND_SAFETY_COCKPIT_PORT_UNAVAILABLE: "
            "DemandSafetyCockpitAndTelemetryDrivingPort is not initialized."
        ),
    )


def _to_dev55_proposal_dto(rec: Dev55OverlayProposalRecord) -> Dev55OverlayProposalDto:
    return Dev55OverlayProposalDto(
        proposal_id=rec.proposal_id,
        tenant_id=rec.tenant_id,
        case_id=rec.case_id,
        item_tag_or_slot_key=rec.item_tag_or_slot_key,
        exception_class=SafetyExceptionClass(rec.exception_class.value),
        status=rec.status,
        proposer_oid=rec.proposer_oid,
        proposer_display_name=rec.proposer_display_name,
        adjudicator_oid=rec.adjudicator_oid,
        created_at_utc=rec.created_at_utc,
        resolved_at_utc=rec.resolved_at_utc,
    )


async def _append_non_case_read_audit_out_of_tx(
    request: Request,
    *,
    principal: AuthenticatedPrincipal,
    action_code: str,
    seed: str,
) -> None:
    read_audit_port: ReadAuditEventPort | None = getattr(
        request.app.state, "read_audit_port", None
    )
    if read_audit_port is None:
        return
    digest = hashlib.sha256(f"{action_code}:{principal.tenant_id}:{seed}".encode("utf-8")).hexdigest()
    await read_audit_port.append_read_audit_event_async(
        event=ReadAuditEventRecord(
            event_id=uuid4(),
            tenant_id=TenantId(principal.tenant_id),
            actor_oid=principal.entra_oid,
            action_code=action_code,
            quote_case_uuid=None,
            revision_label=None,
            resource_digest_sha256=digest,
        )
    )


def build_demand_governance_router(
    get_authenticated_principal: Callable[..., object],
    require_permission: Callable[..., object],
) -> APIRouter:
    """Builds the disjoint 10-route Demand Governance (`/api/v1/governance/demand/*`) & UAT (`/api/v1/uat/*`) router."""
    root_router = APIRouter()
    gov_router = APIRouter(prefix="/api/v1/governance/demand", tags=["demand-governance"])
    uat_router = APIRouter(prefix="/api/v1/uat", tags=["demand-uat-calibration"])
    require_any_permission = build_require_any_permission(get_authenticated_principal)
    del require_permission

    # Route #21: GET /api/v1/governance/demand/control-room
    @gov_router.get(
        "/control-room",
        response_model=DemandControlRoomOverviewResponseDto,
        responses={304: {"description": "Not Modified"}},
    )
    async def get_demand_control_room(
        request: Request,
        response: Response,
        recent_audit_limit: Annotated[int, Query(ge=1, le=100)] = 20,
        if_none_match: Annotated[str | None, Header(alias="If-None-Match")] = None,
        principal: AuthenticatedPrincipal = Depends(
            require_any_permission(
                SystemPermission.GOVERN_FINOPS_BUDGET_AND_KILL_SWITCH,
                SystemPermission.INSPECT_SCHEMA_AND_WORM_AUDIT,
                strict_revocation=True,
            )
        ),
    ) -> DemandControlRoomOverviewResponseDto | Response:
        port = _get_governance_port(request)
        read_view = await port.read_demand_control_room_async(
            principal=principal,
            recent_audit_limit=recent_audit_limit,
            if_none_match_etag=if_none_match,
        )
        if getattr(port, "_read_audit", None) is None:
            await _append_non_case_read_audit_out_of_tx(
                request,
                principal=principal,
                action_code="CONTROL_ROOM_OVERVIEW_READ",
                seed=read_view.weak_etag,
            )
        if read_view.not_modified_304 or read_view.snapshot is None:
            return Response(
                status_code=status.HTTP_304_NOT_MODIFIED,
                headers={"ETag": read_view.weak_etag},
            )
        snap = read_view.snapshot
        response.headers["ETag"] = read_view.weak_etag
        return DemandControlRoomOverviewResponseDto(
            tenant_id=snap.tenant_id,
            finops_envelope=_to_finops_dto(snap.finops_envelope),
            mtd_demand_settled_micro_inr=snap.mtd_demand_settled_micro_inr,
            daily_demand_settled_micro_inr=snap.daily_demand_settled_micro_inr,
            mtd_shadow_settled_micro_inr=snap.mtd_shadow_settled_micro_inr,
            active_tranche_leased_micro_inr=snap.active_tranche_leased_micro_inr,
            active_tranche_count=snap.active_tranche_count,
            autonomy_state=_to_autonomy_state_dto(snap.autonomy_state),
            live_model_slots=tuple(_to_model_slot_dto(s) for s in snap.live_model_slots),
            recent_kill_switch_audit_events=tuple(
                _to_kill_switch_audit_dto(e) for e in snap.recent_kill_switch_audit_events
            ),
            audit_chain_valid=snap.audit_chain_valid,
            snapshot_etag_seed=snap.snapshot_etag_seed,
            weak_etag=read_view.weak_etag,
        )

    # Route #22: POST /api/v1/governance/demand/kill-switches
    @gov_router.post(
        "/kill-switches",
        response_model=MutateKillSwitchResponseDto,
    )
    async def mutate_demand_kill_switches(
        request: Request,
        req: MutateKillSwitchRequestDto,
        principal: AuthenticatedPrincipal = Depends(
            require_any_permission(
                SystemPermission.GOVERN_FINOPS_BUDGET_AND_KILL_SWITCH,
                SystemPermission.RATIFY_STATUTORY_CERT_OR_SAFETY_REVOKE,
                strict_revocation=True,
            )
        ),
    ) -> MutateKillSwitchResponseDto:
        # Emergency kill-switch ENGAGE is Tier 0 (any valid session, auth_age >= 0); disengage, tier, nursery, or QoS changes require <= 900s.
        is_emergency_engage = (
            req.action_kind is DemandKillSwitchActionKind.KILL_SWITCH_ENGAGED
            and req.emergency_kill_switch_engaged
        )
        if not is_emergency_engage:
            enforce_step_up_freshness_or_401(
                principal,
                max_auth_age_seconds=MAX_SAFETY_SIGN_AUTH_AGE_SECONDS,
                actor_label="GOVERNANCE_KILL_SWITCH_MUTATOR",
            )
        port = _get_governance_port(request)
        try:
            state, audit_event = await port.mutate_demand_kill_switch_or_tier_async(
                principal=principal,
                action_kind=CoreDemandKillSwitchActionKind(req.action_kind.value),
                new_autonomy_tier=CoreQuoteAutonomyTier(req.new_autonomy_tier.value),
                new_nursery_stage=CoreNurseryRolloutStage(req.new_nursery_stage.value),
                emergency_kill_switch_engaged=req.emergency_kill_switch_engaged,
                reason_text=req.reason_text,
                revocation_checked_fail_closed=True,
            )
        except PermissionError as exc:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
        return MutateKillSwitchResponseDto(
            autonomy_state=_to_autonomy_state_dto(state),
            audit_event=_to_kill_switch_audit_dto(audit_event),
        )

    # Route #23: PUT /api/v1/governance/demand/finops/envelopes
    @gov_router.put(
        "/finops/envelopes",
        response_model=DemandFinOpsEnvelopeDto,
    )
    async def update_demand_finops_envelopes(
        request: Request,
        req: UpdateFinOpsEnvelopeRequestDto,
        principal: AuthenticatedPrincipal = Depends(
            require_any_permission(
                SystemPermission.GOVERN_FINOPS_BUDGET_AND_KILL_SWITCH,
                SystemPermission.MANAGE_FINOPS_AND_TENANT_POLICY,
                strict_revocation=True,
            )
        ),
    ) -> DemandFinOpsEnvelopeDto:
        enforce_tier1_admin_step_up_or_401(principal, actor_label="ADMIN_CONFIG")
        if req.envelope.tenant_id != principal.tenant_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="CROSS_TENANT_FINOPS_ENVELOPE_MUTATION_FORBIDDEN",
            )
        port = _get_governance_port(request)
        try:
            updated = await port.update_demand_finops_envelope_async(
                principal=principal,
                envelope=DemandFinOpsEnvelopeSpec(
                    tenant_id=principal.tenant_id,
                    monthly_demand_ceiling_micro_inr=req.envelope.monthly_demand_ceiling_micro_inr,
                    daily_demand_soft_cap_micro_inr=req.envelope.daily_demand_soft_cap_micro_inr,
                    per_quote_hard_cap_micro_inr=req.envelope.per_quote_hard_cap_micro_inr,
                    shadow_canary_monthly_cap_micro_inr=req.envelope.shadow_canary_monthly_cap_micro_inr,
                    tranche_lease_ttl_seconds=req.envelope.tranche_lease_ttl_seconds,
                    engineer_assist_attention_value_micro_inr=req.envelope.engineer_assist_attention_value_micro_inr,
                ),
                reason_text=req.reason_text,
                revocation_checked_fail_closed=True,
            )
        except PermissionError as exc:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
        return _to_finops_dto(updated)

    # Route #24: PUT /api/v1/governance/demand/qos-policy
    @gov_router.put(
        "/qos-policy",
        response_model=MutateKillSwitchResponseDto,
    )
    async def update_demand_qos_policy(
        request: Request,
        req: UpdateQosPolicyRequestDto,
        principal: AuthenticatedPrincipal = Depends(
            require_any_permission(
                SystemPermission.GOVERN_FINOPS_BUDGET_AND_KILL_SWITCH,
                SystemPermission.MANAGE_FINOPS_AND_TENANT_POLICY,
                strict_revocation=True,
            )
        ),
    ) -> MutateKillSwitchResponseDto:
        enforce_tier1_admin_step_up_or_401(principal, actor_label="ADMIN_CONFIG")
        port = _get_governance_port(request)
        try:
            state, audit_event = await port.update_demand_qos_policy_async(
                principal=principal,
                qos_policy=DemandQosPolicySpec(
                    p0_weight_bps=req.qos_policy.p0_weight_bps,
                    p1_weight_bps=req.qos_policy.p1_weight_bps,
                    p2_weight_bps=req.qos_policy.p2_weight_bps,
                    aimd_max_demand_workers=req.qos_policy.aimd_max_demand_workers,
                    queue_depth_shed_p2_threshold=req.qos_policy.queue_depth_shed_p2_threshold,
                ),
                reason_text=req.reason_text,
                revocation_checked_fail_closed=True,
            )
        except PermissionError as exc:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
        return MutateKillSwitchResponseDto(
            autonomy_state=_to_autonomy_state_dto(state),
            audit_event=_to_kill_switch_audit_dto(audit_event),
        )

    # Route #25: POST /api/v1/uat/runs
    @uat_router.post(
        "/runs",
        response_model=DemandUatEvaluationRequestDto,
        status_code=status.HTTP_202_ACCEPTED,
    )
    async def enqueue_demand_uat_run(
        request: Request,
        req: EnqueueDemandUatRunRequestDto,
        principal: AuthenticatedPrincipal = Depends(
            require_any_permission(
                SystemPermission.GOVERN_FINOPS_BUDGET_AND_KILL_SWITCH,
                SystemPermission.RATIFY_STATUTORY_CERT_OR_SAFETY_REVOKE,
                strict_revocation=True,
            )
        ),
    ) -> DemandUatEvaluationRequestDto:
        if req.run_scope is DemandUatRunScope.RELEASE_GATE_BLIND_HOLDOUT:
            enforce_step_up_freshness_or_401(
                principal,
                max_auth_age_seconds=MAX_SAFETY_SIGN_AUTH_AGE_SECONDS,
                actor_label="PRIMARY",
            )
        port = _get_uat_calibration_port(request)
        try:
            queued = await port.enqueue_demand_uat_run_async(
                principal=principal,
                run_scope=CoreDemandUatRunScope(req.run_scope.value),
                cartridge_epoch_sha256=req.cartridge_epoch_sha256,
                calibration_map_sha256=req.calibration_map_sha256,
                overlay_bundle_sha256=req.overlay_bundle_sha256,
                revocation_checked_fail_closed=True,
            )
        except PermissionError as exc:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
        return _to_uat_request_dto(queued)

    # Route #26: GET /api/v1/uat/runs
    @uat_router.get(
        "/runs",
        response_model=DemandUatRunsListResponseDto,
        responses={304: {"description": "Not Modified"}},
    )
    async def list_demand_uat_runs(
        request: Request,
        response: Response,
        limit: Annotated[int, Query(ge=1, le=200)] = 50,
        if_none_match: Annotated[str | None, Header(alias="If-None-Match")] = None,
        principal: AuthenticatedPrincipal = Depends(
            require_any_permission(
                SystemPermission.GOVERN_FINOPS_BUDGET_AND_KILL_SWITCH,
                SystemPermission.RATIFY_STATUTORY_CERT_OR_SAFETY_REVOKE,
                SystemPermission.INSPECT_SCHEMA_AND_WORM_AUDIT,
                strict_revocation=True,
            )
        ),
    ) -> DemandUatRunsListResponseDto | Response:
        port = _get_uat_calibration_port(request)
        snap = await port.list_demand_uat_runs_ro_async(
            principal=principal,
            limit=limit,
            if_none_match_etag=if_none_match,
        )
        if snap.not_modified_304:
            return Response(
                status_code=status.HTTP_304_NOT_MODIFIED,
                headers={"ETag": snap.weak_etag},
            )
        response.headers["ETag"] = snap.weak_etag
        return DemandUatRunsListResponseDto(
            requests=tuple(_to_uat_request_dto(r) for r in snap.requests),
            scorecards=tuple(_to_uat_scorecard_dto(s) for s in snap.scorecards),
            weak_etag=snap.weak_etag,
        )

    # Route #27: GET /api/v1/uat/dev55-overlays
    @uat_router.get(
        "/dev55-overlays",
        response_model=Dev55OverlaysListResponseDto,
        responses={304: {"description": "Not Modified"}},
    )
    async def list_dev55_overlays(
        request: Request,
        response: Response,
        if_none_match: Annotated[str | None, Header(alias="If-None-Match")] = None,
        principal: AuthenticatedPrincipal = Depends(
            require_any_permission(
                SystemPermission.RATIFY_STATUTORY_CERT_OR_SAFETY_REVOKE,
                SystemPermission.INSPECT_SCHEMA_AND_WORM_AUDIT,
                SystemPermission.AUTHOR_AND_REVIEW_QUOTATIONS,
                SystemPermission.SUBMIT_CATALOG_FEEDBACK_OR_NOMINATION,
                strict_revocation=True,
            )
        ),
    ) -> Dev55OverlaysListResponseDto | Response:
        port = _get_uat_calibration_port(request)
        snap = await port.list_dev55_safety_overlays_ro_async(
            principal=principal,
            if_none_match_etag=if_none_match,
        )
        if snap.not_modified_304:
            return Response(
                status_code=status.HTTP_304_NOT_MODIFIED,
                headers={"ETag": snap.weak_etag},
            )
        response.headers["ETag"] = snap.weak_etag
        return Dev55OverlaysListResponseDto(
            overlays=tuple(_to_overlay_dto(o) for o in snap.overlays),
            overlay_bundle_sha256=snap.overlay_bundle_sha256,
            weak_etag=snap.weak_etag,
        )

    # Route #28: POST /api/v1/uat/dev55-overlays (Legacy secondary header retired -> 400!)
    @uat_router.post(
        "/dev55-overlays",
        response_model=Dev55SafetyExceptionOverlayDto,
        status_code=status.HTTP_201_CREATED,
    )
    async def ratify_dev55_overlay(
        request: Request,
        req: CreateDev55OverlayRequestDto,
        x_proposer_authorization: Annotated[
            str | None, Header(alias="X-Proposer-Authorization")
        ] = None,
        principal: AuthenticatedPrincipal = Depends(
            require_any_permission(
                SystemPermission.RATIFY_STATUTORY_CERT_OR_SAFETY_REVOKE,
                SystemPermission.COSIGN_EPOCH_SAFETY_SEAL,
                strict_revocation=True,
                require_step_up_max_age_seconds=MAX_SAFETY_SIGN_AUTH_AGE_SECONDS,
            )
        ),
    ) -> Dev55SafetyExceptionOverlayDto:
        del request, req, x_proposer_authorization, principal
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "error_code": "LEGACY_SECONDARY_BEARER_HEADER_RETIRED",
                "message": (
                    "X-Proposer-Authorization is retired. Use native 2-Touch "
                    "POST /api/v1/uat/dev55-overlays/propose and "
                    "POST /api/v1/uat/dev55-overlays/{proposal_id}/adjudicate."
                ),
            },
        )

    # Route #29: GET /api/v1/uat/calibration-maps
    @uat_router.get(
        "/calibration-maps",
        response_model=CalibrationMapsListResponseDto,
        responses={304: {"description": "Not Modified"}},
    )
    async def list_calibration_maps(
        request: Request,
        response: Response,
        if_none_match: Annotated[str | None, Header(alias="If-None-Match")] = None,
        principal: AuthenticatedPrincipal = Depends(
            require_any_permission(
                SystemPermission.GOVERN_FINOPS_BUDGET_AND_KILL_SWITCH,
                SystemPermission.RATIFY_STATUTORY_CERT_OR_SAFETY_REVOKE,
                SystemPermission.INSPECT_SCHEMA_AND_WORM_AUDIT,
                strict_revocation=True,
            )
        ),
    ) -> CalibrationMapsListResponseDto | Response:
        port = _get_uat_calibration_port(request)
        snap = await port.list_calibration_maps_ro_async(
            principal=principal,
            if_none_match_etag=if_none_match,
        )
        if snap.not_modified_304:
            return Response(
                status_code=status.HTTP_304_NOT_MODIFIED,
                headers={"ETag": snap.weak_etag},
            )
        response.headers["ETag"] = snap.weak_etag
        return CalibrationMapsListResponseDto(
            calibration_maps=tuple(_to_calibration_map_dto(m) for m in snap.calibration_maps),
            weak_etag=snap.weak_etag,
        )

    # Route #30: POST /api/v1/uat/calibration-maps/fit
    @uat_router.post(
        "/calibration-maps/fit",
        response_model=ExactBpsIsotonicCalibrationMapDto,
        status_code=status.HTTP_201_CREATED,
    )
    async def fit_calibration_map(
        request: Request,
        req: FitCalibrationMapRequestDto,
        principal: AuthenticatedPrincipal = Depends(
            require_any_permission(
                SystemPermission.GOVERN_FINOPS_BUDGET_AND_KILL_SWITCH,
                SystemPermission.RATIFY_STATUTORY_CERT_OR_SAFETY_REVOKE,
                SystemPermission.COSIGN_EPOCH_SAFETY_SEAL,
                strict_revocation=True,
            )
        ),
    ) -> ExactBpsIsotonicCalibrationMapDto:
        port = _get_uat_calibration_port(request)
        try:
            cal_map = await port.fit_isotonic_calibration_map_async(
                principal=principal,
                model_slot_name=req.model_slot_name,
                model_weight_epoch=req.model_weight_epoch,
                cohort_provenance_kind=req.cohort_provenance_kind.value,  # type: ignore[arg-type]
                calibration_cohort_manifest_blob_uri=req.calibration_cohort_manifest_blob_uri,
                revocation_checked_fail_closed=True,
            )
        except PermissionError as exc:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
        return _to_calibration_map_dto(cal_map)

    # Route #31 (Gov #5): GET /api/v1/governance/demand/safety-cockpit
    @gov_router.get(
        "/safety-cockpit",
        response_model=UnifiedSafetyCockpitResponseDto,
    )
    async def get_unified_safety_cockpit(
        request: Request,
        principal: AuthenticatedPrincipal = Depends(
            require_any_permission(
                SystemPermission.RATIFY_STATUTORY_CERT_OR_SAFETY_REVOKE,
                SystemPermission.COSIGN_EPOCH_SAFETY_SEAL,
                SystemPermission.INSPECT_SCHEMA_AND_WORM_AUDIT,
                strict_revocation=True,
            )
        ),
    ) -> UnifiedSafetyCockpitResponseDto:
        port = _get_safety_cockpit_and_telemetry_port(request)
        try:
            snap = await port.read_demand_safety_cockpit_ro_async(principal=principal)
        except PermissionError as exc:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
            ) from exc
        return UnifiedSafetyCockpitResponseDto(
            tenant_id=snap.tenant_id,
            actionable_items=tuple(
                UnifiedSafetyCockpitItemDto(
                    item_id=it.item_id,
                    domain_plane=it.domain_plane,
                    item_kind=it.item_kind,
                    title=it.title,
                    priority_sort_key=it.priority_sort_key,
                    blocks_urgent_quote=it.blocks_urgent_quote,
                    proposer_oid=it.proposer_oid,
                    proposer_display_name=it.proposer_display_name,
                    is_awaiting_peer_for_self=it.is_awaiting_peer_for_self,
                    target_ref=it.target_ref,
                    premise_state_sha256=it.premise_state_sha256,
                    created_at_utc=it.created_at_utc,
                )
                for it in snap.actionable_items
            ),
            awaiting_peer_items=tuple(
                UnifiedSafetyCockpitItemDto(
                    item_id=it.item_id,
                    domain_plane=it.domain_plane,
                    item_kind=it.item_kind,
                    title=it.title,
                    priority_sort_key=it.priority_sort_key,
                    blocks_urgent_quote=it.blocks_urgent_quote,
                    proposer_oid=it.proposer_oid,
                    proposer_display_name=it.proposer_display_name,
                    is_awaiting_peer_for_self=it.is_awaiting_peer_for_self,
                    target_ref=it.target_ref,
                    premise_state_sha256=it.premise_state_sha256,
                    created_at_utc=it.created_at_utc,
                )
                for it in snap.awaiting_peer_items
            ),
            supply_brake_engaged=snap.supply_brake_engaged,
            safety_revocation_seq=snap.safety_revocation_seq,
            computed_at_utc=snap.computed_at_utc,
        )

    # Route #32 (Gov #6): GET /api/v1/governance/demand/queue-telemetry
    @gov_router.get(
        "/queue-telemetry",
        response_model=DemandQueueTelemetryResponseDto,
    )
    async def get_demand_queue_telemetry(
        request: Request,
        principal: AuthenticatedPrincipal = Depends(
            require_any_permission(
                SystemPermission.GOVERN_FINOPS_BUDGET_AND_KILL_SWITCH,
                SystemPermission.RATIFY_STATUTORY_CERT_OR_SAFETY_REVOKE,
                SystemPermission.INSPECT_SCHEMA_AND_WORM_AUDIT,
                strict_revocation=True,
            )
        ),
    ) -> DemandQueueTelemetryResponseDto:
        port = _get_safety_cockpit_and_telemetry_port(request)
        try:
            snap = await port.read_demand_queue_telemetry_ro_async(principal=principal)
        except PermissionError as exc:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
            ) from exc
        return DemandQueueTelemetryResponseDto(
            tenant_id=snap.tenant_id,
            queued_jobs_count=snap.queued_jobs_count,
            running_jobs_count=snap.running_jobs_count,
            p0_share_bps=snap.p0_share_bps,
            p0_anomaly_alert=snap.p0_anomaly_alert,
            oldest_queued_age_seconds=snap.oldest_queued_age_seconds,
            aimd_max_demand_workers=snap.aimd_max_demand_workers,
            computed_at_utc=snap.computed_at_utc,
        )

    # Route #33 (UAT #7): POST /api/v1/uat/dev55-overlays/propose (Native 2-Touch Touch-1)
    @uat_router.post(
        "/dev55-overlays/propose",
        response_model=Dev55OverlayProposalDto,
        status_code=status.HTTP_201_CREATED,
    )
    async def propose_dev55_overlay(
        request: Request,
        req: ProposeDev55OverlayRequestDto,
        principal: AuthenticatedPrincipal = Depends(
            require_any_permission(
                SystemPermission.AUTHOR_AND_REVIEW_QUOTATIONS,
                SystemPermission.RATIFY_STATUTORY_CERT_OR_SAFETY_REVOKE,
                strict_revocation=True,
            )
        ),
    ) -> Dev55OverlayProposalDto:
        port = _get_uat_calibration_port(request)
        try:
            proposal = await port.propose_dev55_safety_overlay_async(
                principal=principal,
                case_id=req.case_id,
                item_tag_or_slot_key=req.item_tag_or_slot_key,
                exception_class=CoreSafetyExceptionClass(req.exception_class.value),
                historical_offer_defect_summary=req.historical_offer_defect_summary,
                expected_safe_system_verdict=req.expected_safe_system_verdict,
                buyer_clause_evidence_sha256=req.buyer_clause_evidence_sha256,
                buyer_clause_evidence_blob_uri=req.buyer_clause_evidence_blob_uri,
                supersedes_overlay_id=req.supersedes_overlay_id,
            )
        except StepUpReauthRequiredError as exc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail={"error_code": "STEP_UP_REAUTH_REQUIRED", "message": str(exc)},
            ) from exc
        except PermissionError as exc:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
        except RuntimeError as exc:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
            ) from exc
        return _to_dev55_proposal_dto(proposal)

    # Route #34 (UAT #8): POST /api/v1/uat/dev55-overlays/{proposal_id}/adjudicate (Native 2-Touch Touch-2)
    @uat_router.post(
        "/dev55-overlays/{proposal_id}/adjudicate",
        response_model=Dev55OverlayProposalDto,
    )
    async def adjudicate_dev55_overlay_proposal(
        request: Request,
        proposal_id: Annotated[UUID, FPath()],
        req: AdjudicateDev55OverlayRequestDto,
        principal: AuthenticatedPrincipal = Depends(
            require_any_permission(
                SystemPermission.RATIFY_STATUTORY_CERT_OR_SAFETY_REVOKE,
                SystemPermission.COSIGN_EPOCH_SAFETY_SEAL,
                strict_revocation=True,
                require_step_up_max_age_seconds=MAX_SAFETY_SIGN_AUTH_AGE_SECONDS,
            )
        ),
    ) -> Dev55OverlayProposalDto:
        port = _get_uat_calibration_port(request)
        try:
            resolved = await port.adjudicate_dev55_safety_overlay_async(
                principal=principal,
                proposal_id=proposal_id,
                decision=req.decision,
                adjudication_note=req.adjudication_note,
            )
        except StepUpReauthRequiredError as exc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail={"error_code": "STEP_UP_REAUTH_REQUIRED", "message": str(exc)},
            ) from exc
        except (KeyError, LookupError) as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
        except PermissionError as exc:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
        except RuntimeError as exc:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
            ) from exc
        return _to_dev55_proposal_dto(resolved)

    root_router.include_router(gov_router)
    root_router.include_router(uat_router)
    return root_router


__all__ = [
    "EMERGENCY_KILL_SWITCH_ENGAGE_MAX_AGE_SECONDS",
    "build_demand_governance_router",
]

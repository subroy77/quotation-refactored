"""Driving FastAPI Router for Neuro-Symbolic Guild Compilation, Residency, CAD Pad Simulator & Cross-Slice Joins (`13` ops: `2G/11P`).

Coordinates (`RULE-03`):
- [Row 6: System of Interaction x Col 1: Stateless FastAPI Gateway Router (`RBAC` + `CSRF` + `WAL-LSN`)]
- Is It a Sidecar?: NO (mounted inside `src/adapters/driving/web_api/app.py` with `0` CSP weakening).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import asdict
from enum import Enum
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Body, Depends, Header, HTTPException, Request
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse

from src.adapters.driving.web_api.auth_entra_oidc import (
    build_require_any_permission,
    enforce_step_up_freshness_or_401,
)
from src.adapters.driving.web_api.supply_wire_contracts import (
    ConfirmCrossSliceJoinRequest,
    ConfirmCrossSliceJoinResponse,
    CosignFamilySafetyEnvelopeRequest,
    CosignFamilySafetyEnvelopeResponse,
    DryRunCrossSliceJoinRequest,
    DryRunCrossSliceJoinResponse,
    EnqueueFamilyGuildReanalysisRequest,
    EnqueueFamilyGuildReanalysisResponse,
    EvaluateCustomEngineeringSandboxRequest,
    EvaluateCustomEngineeringSandboxResponse,
    GuildStudioOverviewResponse,
    ModelResidencyOverviewResponse,
    ModelResidencySelfTestResponse,
    PromotePrecedentBackfillEpochRequest,
    PromotePrecedentBackfillEpochResponse,
    ProposeCrossSliceJoinRequest,
    ProposeCrossSliceJoinResponse,
    RevokeCrossSliceJoinRequest,
    RevokeCrossSliceJoinResponse,
    SignCustomEngineeringRndHoldRequest,
    SignCustomEngineeringRndHoldResponse,
    SimulateCadPadRequest,
    SimulateCadPadResponse,
    SupplyEmptyBodyRequest,
    require_unconditional_csrf_header,
    resolve_supply_wal_lsn_fence_dep,
    stamp_committed_wal_lsn_headers,
)
from src.core.ports.driving.catalog_compilation_driving_ports import (
    CrossSliceJoinLifecycleDrivingPort,
    GuildCompilationUseCasePort,
)
from src.core.shared_kernel.identity_and_governance import (
    AuthenticatedPrincipal,
    StepUpReauthRequiredError,
    SystemPermission,
)
from src.core.shared_kernel.primitives import TenantId
from src.core.shared_kernel.supply.supply_guild_contracts import (
    SingleFamilyReanalysisRequestDto,
    SupplyReanalysisJobKind,
)
from src.core.shared_kernel.supply.supply_join_contracts import (
    CrossSliceAttachmentPolicy,
    CrossSliceJoinDryRunRequestDto,
    CrossSliceJoinProposalRequestDto,
    CrossSliceJoinRevocationRequestDto,
    CrossSliceLinkMode,
    CrossSliceLinkStatus,
    GraftPhysicsBoundaryKind,
    JoinDualKeyAuthorityRole,
)
from src.core.shared_kernel.telemetry_context import parse_or_mint_w3c_trace_ids


def _resolve_guild_use_case(app_state: Any) -> GuildCompilationUseCasePort:
    try:
        svc = app_state.guild_compilation_use_case
    except AttributeError:
        svc = None
    if svc is None:
        try:
            svc = app_state.supply_guild_service
        except AttributeError:
            svc = None
    if svc is None:
        raise HTTPException(
            status_code=503,
            detail="Guild compilation use case is not initialized on gateway runtime.",
        )
    return svc


def _resolve_join_port(app_state: Any) -> CrossSliceJoinLifecycleDrivingPort:
    try:
        port = app_state.cross_slice_join_lifecycle_port
    except AttributeError:
        port = None
    if port is None:
        raise HTTPException(
            status_code=503,
            detail="Cross-slice join lifecycle driving port is not initialized.",
        )
    return port


def build_catalog_guild_router(
    *,
    get_authenticated_principal: Callable[..., Any],
    require_permission: Callable[..., Callable[..., Any]],
) -> APIRouter:
    """Constructs `/api/v1/supply/guild` FastAPI router (`13` operations: `2G/11P`)."""
    require_any_permission = build_require_any_permission(get_authenticated_principal)
    router = APIRouter(prefix="/api/v1/supply/guild", tags=["catalog-guild"])

    def _require_perm_dep(
        permission: SystemPermission,
        *,
        require_step_up_max_age_seconds: int | None = None,
    ) -> Callable[..., Any]:
        if require_step_up_max_age_seconds is None:
            return require_permission(permission)
        try:
            return require_permission(
                permission,
                require_step_up_max_age_seconds=require_step_up_max_age_seconds,
            )
        except TypeError:
            return require_permission(permission)

    @router.get("/residency/overview", response_model=ModelResidencyOverviewResponse)
    async def get_model_residency_overview_endpoint(
        request: Request,
        principal: AuthenticatedPrincipal = Depends(
            _require_perm_dep(SystemPermission.VIEW_WORKBENCH_AND_INVENTORY)
        ),
        wal_fence: str | None = Depends(resolve_supply_wal_lsn_fence_dep),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        svc = _resolve_guild_use_case(request.app.state)
        dto = await svc.get_model_residency_overview_async(
            principal.tenant_id, min_wal_lsn=wal_fence
        )
        data = jsonable_encoder(asdict(dto))
        supply_rows = [
            s for s in dto.slot_bindings if s.plane_quota_pool == "SUPPLY_BATCH_25PCT_POOL"
        ]
        demand_rows = [
            s for s in dto.slot_bindings if s.plane_quota_pool == "DEMAND_LIVE_75PCT_POOL"
        ]
        enriched = {
            **data,
            "binding_count": len(dto.slot_bindings),
            "supply_batch_binding_count": len(supply_rows),
            "demand_live_binding_count": len(demand_rows),
            "supply_batch_tpm_total": sum(s.tpm_quota_limit for s in supply_rows),
            "demand_live_tpm_total": sum(s.tpm_quota_limit for s in demand_rows),
            "all_india_regional_standard": bool(dto.all_supply_slots_india_regional),
            "bindings": data.get("slot_bindings", []),
        }
        return JSONResponse(
            status_code=200,
            headers={"traceparent": traceparent, "Cache-Control": "no-store"},
            content={"residency": enriched, **enriched},
        )

    @router.post(
        "/residency/self-test",
        response_model=ModelResidencySelfTestResponse,
        dependencies=[Depends(require_unconditional_csrf_header)],
    )
    async def post_model_residency_self_test_endpoint(
        request: Request,
        _payload: SupplyEmptyBodyRequest = Body(default_factory=SupplyEmptyBodyRequest),
        principal: AuthenticatedPrincipal = Depends(
            require_any_permission(
                SystemPermission.BIND_MODEL_SLOTS_AND_INDIA_RESIDENCY,
                SystemPermission.GOVERN_FINOPS_BUDGET_AND_KILL_SWITCH,
                SystemPermission.CURATE_GRAMMAR_PREFERENCES_AND_TEMPLATES,
                strict_revocation=True,
            )
        ),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        svc = _resolve_guild_use_case(request.app.state)
        dto = await svc.run_model_residency_self_test_async(principal.tenant_id)
        data = jsonable_encoder(asdict(dto))
        wal_lsn, wal_headers = await stamp_committed_wal_lsn_headers(
            request, traceparent=traceparent
        )
        return JSONResponse(
            status_code=200,
            headers=wal_headers,
            content={**data, "committed_wal_lsn": wal_lsn},
        )

    @router.get("/overview", response_model=GuildStudioOverviewResponse)
    async def get_guild_studio_overview_endpoint(
        request: Request,
        principal: AuthenticatedPrincipal = Depends(
            _require_perm_dep(SystemPermission.VIEW_WORKBENCH_AND_INVENTORY)
        ),
        _wal_fence: str | None = Depends(resolve_supply_wal_lsn_fence_dep),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        svc = _resolve_guild_use_case(request.app.state)
        data = await svc.get_guild_studio_overview(principal.tenant_id)
        return JSONResponse(
            status_code=200,
            headers={"traceparent": traceparent, "Cache-Control": "no-store"},
            content=data,
        )

    @router.post(
        "/cad/simulate",
        response_model=SimulateCadPadResponse,
        dependencies=[Depends(require_unconditional_csrf_header)],
    )
    async def post_simulate_cad_and_pad_tiler_endpoint(
        request: Request,
        payload: SimulateCadPadRequest,
        _principal: AuthenticatedPrincipal = Depends(
            _require_perm_dep(SystemPermission.VIEW_WORKBENCH_AND_INVENTORY)
        ),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        svc = _resolve_guild_use_case(request.app.state)
        sim = svc.simulate_glass_pad_and_cad(
            family_code=payload.family_code.strip()[:32],
            cc_mm=payload.cc_mm,
            valve_slot_token=payload.valve_slot_token.strip()[:32],
            alarm_setpoints_mm=tuple(payload.alarm_setpoints_mm[:10]),
            nozzle_standout_mm=payload.nozzle_standout_mm,
            tw_immersion_u_mm=payload.tw_immersion_u_mm,
            tw_extension_h_mm=payload.tw_extension_h_mm,
            sensor_extension_el_mm=payload.sensor_extension_el_mm,
        )
        wal_lsn, wal_headers = await stamp_committed_wal_lsn_headers(
            request, traceparent=traceparent
        )
        return JSONResponse(
            status_code=200,
            headers=wal_headers,
            content={**sim, "committed_wal_lsn": wal_lsn},
        )

    @router.post(
        "/joins/confirm",
        response_model=ConfirmCrossSliceJoinResponse,
        dependencies=[Depends(require_unconditional_csrf_header)],
    )
    async def post_confirm_cross_slice_join_endpoint(
        request: Request,
        payload: ConfirmCrossSliceJoinRequest,
        principal: AuthenticatedPrincipal = Depends(
            _require_perm_dep(SystemPermission.CURATE_GRAMMAR_PREFERENCES_AND_TEMPLATES)
        ),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        svc = _resolve_guild_use_case(request.app.state)
        try:
            edge = await svc.confirm_cross_slice_join_edge(
                principal,
                host_family_code=payload.host_family_code.strip()[:32],
                target_family_code=payload.target_family_code.strip()[:32],
                link_mode=payload.link_mode.strip()[:64],
            )
            overview = await svc.get_guild_studio_overview(principal.tenant_id)
        except StepUpReauthRequiredError:
            raise
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        wal_lsn, wal_headers = await stamp_committed_wal_lsn_headers(
            request, traceparent=traceparent
        )
        return JSONResponse(
            status_code=200,
            headers=wal_headers,
            content={"confirmed_edge": edge, "overview": overview, "committed_wal_lsn": wal_lsn},
        )

    @router.post(
        "/safety-envelope/cosign",
        response_model=CosignFamilySafetyEnvelopeResponse,
        dependencies=[Depends(require_unconditional_csrf_header)],
    )
    async def post_cosign_family_safety_envelope_endpoint(
        request: Request,
        payload: CosignFamilySafetyEnvelopeRequest,
        principal: AuthenticatedPrincipal = Depends(
            _require_perm_dep(
                SystemPermission.RATIFY_STATUTORY_CERT_OR_SAFETY_REVOKE,
                require_step_up_max_age_seconds=900,
            )
        ),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        svc = _resolve_guild_use_case(request.app.state)
        try:
            rec = await svc.cosign_family_safety_envelope(
                principal,
                family_code=payload.family_code.strip()[:32],
                variant_partition_key=payload.variant_partition_key.strip()[:32],
            )
            overview = await svc.get_guild_studio_overview(principal.tenant_id)
        except StepUpReauthRequiredError:
            raise
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        wal_lsn, wal_headers = await stamp_committed_wal_lsn_headers(
            request, traceparent=traceparent
        )
        return JSONResponse(
            status_code=200,
            headers=wal_headers,
            content={"approval": rec, "overview": overview, "committed_wal_lsn": wal_lsn},
        )

    @router.post(
        "/precedent-backfill/promote",
        operation_id="post_promote_precedent_backfill_epoch_endpoint",
        response_model=PromotePrecedentBackfillEpochResponse,
        dependencies=[Depends(require_unconditional_csrf_header)],
    )
    async def post_promote_precedent_backfill_epoch_endpoint(
        request: Request,
        payload: PromotePrecedentBackfillEpochRequest = Body(
            default_factory=PromotePrecedentBackfillEpochRequest
        ),
        principal: AuthenticatedPrincipal = Depends(
            _require_perm_dep(SystemPermission.CURATE_GRAMMAR_PREFERENCES_AND_TEMPLATES)
        ),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        enforce_step_up_freshness_or_401(
            principal, max_auth_age_seconds=900, actor_label="PRIMARY"
        )
        req_code = str(payload.epoch_code or "EPOCH-E2-GUILD").strip()[:64]
        svc = _resolve_guild_use_case(request.app.state)
        try:
            res = await svc.backfill_guild_candidate_build_and_promote(
                principal,
                requested_epoch_code=req_code,
            )
            overview = await svc.get_guild_studio_overview(principal.tenant_id)
        except StepUpReauthRequiredError:
            raise
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        wal_lsn, wal_headers = await stamp_committed_wal_lsn_headers(
            request, traceparent=traceparent
        )
        return JSONResponse(
            status_code=200,
            headers=wal_headers,
            content={**res, "overview": overview, "committed_wal_lsn": wal_lsn},
        )

    @router.post(
        "/custom-engineering-sandbox/evaluate",
        operation_id="post_evaluate_custom_engineering_sandbox_endpoint",
        response_model=EvaluateCustomEngineeringSandboxResponse,
        dependencies=[Depends(require_unconditional_csrf_header)],
    )
    async def post_evaluate_custom_engineering_sandbox_endpoint(
        request: Request,
        payload: EvaluateCustomEngineeringSandboxRequest,
        principal: AuthenticatedPrincipal = Depends(
            _require_perm_dep(SystemPermission.VIEW_WORKBENCH_AND_INVENTORY)
        ),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        svc = _resolve_guild_use_case(request.app.state)
        res = await svc.evaluate_workbench_quote_sandbox_async(
            principal.tenant_id,
            family_code=payload.family_code.strip()[:32],
            requested_feature=payload.requested_feature.strip()[:64],
            substrate_token=payload.substrate_token.strip()[:32],
            operating_temp_c=payload.operating_temp_c,
            has_ratified_rnd_signoff=payload.has_ratified_rnd_signoff,
        )
        wal_lsn, wal_headers = await stamp_committed_wal_lsn_headers(
            request, traceparent=traceparent
        )
        return JSONResponse(
            status_code=200,
            headers=wal_headers,
            content={**res, "committed_wal_lsn": wal_lsn},
        )

    @router.post(
        "/custom-engineering-sandbox/sign-rnd-hold",
        operation_id="post_sign_custom_engineering_rnd_hold_endpoint",
        response_model=SignCustomEngineeringRndHoldResponse,
        dependencies=[Depends(require_unconditional_csrf_header)],
    )
    async def post_sign_custom_engineering_rnd_hold_endpoint(
        request: Request,
        payload: SignCustomEngineeringRndHoldRequest,
        principal: AuthenticatedPrincipal = Depends(
            _require_perm_dep(
                SystemPermission.RATIFY_STATUTORY_CERT_OR_SAFETY_REVOKE,
                require_step_up_max_age_seconds=900,
            )
        ),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        svc = _resolve_guild_use_case(request.app.state)
        rec = await svc.sign_workbench_custom_engineering_hold(
            principal,
            family_code=payload.family_code.strip()[:32],
            rationale=str(payload.rationale).strip()[:300],
        )
        wal_lsn, wal_headers = await stamp_committed_wal_lsn_headers(
            request, traceparent=traceparent
        )
        return JSONResponse(
            status_code=200,
            headers=wal_headers,
            content={"signoff": rec, "committed_wal_lsn": wal_lsn},
        )

    @router.post(
        "/reanalyze-family",
        response_model=EnqueueFamilyGuildReanalysisResponse,
        status_code=202,
        dependencies=[Depends(require_unconditional_csrf_header)],
    )
    async def post_enqueue_single_family_guild_reanalysis_endpoint(
        request: Request,
        payload: EnqueueFamilyGuildReanalysisRequest,
        principal: AuthenticatedPrincipal = Depends(
            _require_perm_dep(SystemPermission.CURATE_GRAMMAR_PREFERENCES_AND_TEMPLATES)
        ),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        svc = _resolve_guild_use_case(request.app.state)
        try:
            dto = SingleFamilyReanalysisRequestDto(
                tenant_id=TenantId(principal.tenant_id),
                family_code=payload.family_code.strip().upper(),
                slice_id=payload.slice_id,
                expected_family_epoch=payload.expected_family_epoch,
                variant_partition_key=payload.variant_partition_key.strip().upper(),
                job_kind=SupplyReanalysisJobKind.SINGLE_FAMILY_GUILD_REANALYZE,
                reason_note=str(payload.rationale).strip()[:300],
                force_full_slice_reextract=payload.force_full_slice_reextract,
            )
            receipt, _job_id = await svc.enqueue_single_family_guild_reanalysis_async(
                principal, request=dto
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        wal_lsn, wal_headers = await stamp_committed_wal_lsn_headers(
            request, traceparent=traceparent
        )
        return JSONResponse(
            status_code=202,
            headers=wal_headers,
            content=jsonable_encoder({"receipt": asdict(receipt), "committed_wal_lsn": wal_lsn}),
        )

    @router.post(
        "/joins/dry-run",
        response_model=DryRunCrossSliceJoinResponse,
        dependencies=[Depends(require_unconditional_csrf_header)],
    )
    async def post_dry_run_cross_slice_join_endpoint(
        request: Request,
        payload: DryRunCrossSliceJoinRequest,
        principal: AuthenticatedPrincipal = Depends(
            _require_perm_dep(SystemPermission.CURATE_GRAMMAR_PREFERENCES_AND_TEMPLATES)
        ),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        join_port = _resolve_join_port(request.app.state)
        try:
            dto = CrossSliceJoinDryRunRequestDto(
                host_family_code=payload.host_family_code.strip().upper(),
                target_family_code=payload.target_family_code.strip().upper(),
                link_mode=CrossSliceLinkMode(payload.link_mode.strip().upper()),
                attachment_policy=CrossSliceAttachmentPolicy(
                    payload.attachment_policy.strip().upper()
                ),
                physics_boundary_kind=GraftPhysicsBoundaryKind(
                    payload.physics_boundary_kind.strip().upper()
                ),
                host_variant_partition_key=payload.host_variant_partition_key.strip().upper(),
                target_variant_partition_key=payload.target_variant_partition_key.strip().upper(),
                mount_slot_lexorank=payload.mount_slot_lexorank or payload.join_slot_id,
            )
            result = await join_port.dry_run_cross_slice_join_async(
                principal=principal, request=dto
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        wal_lsn, wal_headers = await stamp_committed_wal_lsn_headers(
            request, traceparent=traceparent
        )
        return JSONResponse(
            status_code=200,
            headers=wal_headers,
            content=jsonable_encoder({"result": asdict(result), "committed_wal_lsn": wal_lsn}),
        )

    @router.post(
        "/joins/propose",
        response_model=ProposeCrossSliceJoinResponse,
        dependencies=[Depends(require_unconditional_csrf_header)],
    )
    async def post_propose_cross_slice_join_endpoint(
        request: Request,
        payload: ProposeCrossSliceJoinRequest,
        principal: AuthenticatedPrincipal = Depends(
            _require_perm_dep(SystemPermission.CURATE_GRAMMAR_PREFERENCES_AND_TEMPLATES)
        ),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        join_port = _resolve_join_port(request.app.state)
        try:
            dto = CrossSliceJoinProposalRequestDto(
                host_family_code=payload.host_family_code.strip().upper(),
                target_family_code=payload.target_family_code.strip().upper(),
                link_mode=CrossSliceLinkMode(payload.link_mode.strip().upper()),
                attachment_policy=CrossSliceAttachmentPolicy(
                    payload.attachment_policy.strip().upper()
                ),
                physics_boundary_kind=GraftPhysicsBoundaryKind(
                    payload.physics_boundary_kind.strip().upper()
                ),
                host_anchor_id=payload.host_anchor_id,
                target_anchor_id=payload.target_anchor_id,
                host_premise_bbox_sha256=payload.host_premise_bbox_sha256.strip(),
                target_premise_bbox_sha256=payload.target_premise_bbox_sha256.strip(),
                proposed_by_slice_id=payload.proposed_by_slice_id,
                host_variant_partition_key=payload.host_variant_partition_key.strip().upper(),
                target_variant_partition_key=payload.target_variant_partition_key.strip().upper(),
                mount_slot_lexorank=payload.mount_slot_lexorank or payload.join_slot_id,
            )
            edge = await join_port.propose_cross_slice_join_async(
                principal=principal, request=dto
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        wal_lsn, wal_headers = await stamp_committed_wal_lsn_headers(
            request, traceparent=traceparent
        )
        return JSONResponse(
            status_code=200,
            headers=wal_headers,
            content=jsonable_encoder({"edge": asdict(edge), "committed_wal_lsn": wal_lsn}),
        )

    @router.post(
        "/joins/{join_id}/revoke",
        response_model=RevokeCrossSliceJoinResponse,
        dependencies=[Depends(require_unconditional_csrf_header)],
    )
    async def post_revoke_cross_slice_join_endpoint(
        join_id: UUID,
        request: Request,
        payload: RevokeCrossSliceJoinRequest = Body(default_factory=RevokeCrossSliceJoinRequest),
        x_proposer_authorization: str | None = Header(
            default=None, alias="X-Proposer-Authorization"
        ),
        principal: AuthenticatedPrincipal = Depends(
            _require_perm_dep(
                SystemPermission.RATIFY_STATUTORY_CERT_OR_SAFETY_REVOKE,
                require_step_up_max_age_seconds=900,
            )
        ),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        if x_proposer_authorization and x_proposer_authorization.strip():
            raise HTTPException(
                status_code=400,
                detail={
                    "error_code": "LEGACY_SECONDARY_BEARER_HEADER_RETIRED",
                    "message": "X-Proposer-Authorization is retired; use native 2-Touch /api/v1/supply/governance/proposals.",
                },
            )
        try:
            gov_svc = request.app.state.tenant_governance_use_case
        except AttributeError:
            gov_svc = None
        if gov_svc is None:
            raise HTTPException(
                status_code=503,
                detail="Tenant governance and FinOps use case is not initialized on gateway runtime.",
            )
        proposals = await gov_svc.list_supply_governance_proposals_async(
            principal,
            limit=200,
        )
        join_id_low = str(join_id).lower()
        matching_props = [
            p
            for p in proposals
            if (p.proposal_kind.value if isinstance(p.proposal_kind, Enum) else str(p.proposal_kind))
            == "LANE2_RULE_OR_JOIN_ACTIVATION"
            and (p.status.value if isinstance(p.status, Enum) else str(p.status))
            in ("PENDING_PEER", "COUNTERSIGNED_COMMITTED")
            and (
                p.target_ref.strip().lower() == join_id_low
                or join_id_low in p.payload_json.lower()
            )
        ]
        if not matching_props:
            raise HTTPException(
                status_code=409,
                detail=(
                    "TWO_TOUCH_GOVERNANCE_PROPOSAL_REQUIRED: Submit a LANE2_RULE_OR_JOIN_ACTIVATION "
                    "proposal via /api/v1/supply/governance/proposals from a distinct proposer first."
                ),
            )
        distinct_prop = next(
            (p for p in matching_props if p.proposer_oid != principal.entra_oid),
            None,
        )
        if distinct_prop is None:
            raise HTTPException(
                status_code=403,
                detail="CHIRAL_DUAL_CONTROL_VIOLATION: Proposer cannot countersign own cross-slice join revocation.",
            )
        join_port = _resolve_join_port(request.app.state)
        try:
            dto = CrossSliceJoinRevocationRequestDto(
                edge_id=join_id,
                expected_current_status=CrossSliceLinkStatus(
                    payload.expected_current_status.strip().upper()
                ),
                revocation_reason=str(payload.rationale).strip()[:512],
                proposer_actor_sub=str(distinct_prop.proposer_oid),
                proposer_authority_role=JoinDualKeyAuthorityRole(
                    payload.proposer_authority_role.strip().upper()
                ),
                proposer_auth_age_seconds=max(0, int(distinct_prop.proposer_auth_age_seconds)),
                approver_actor_sub=str(principal.entra_oid),
                approver_authority_role=JoinDualKeyAuthorityRole.SAFETY_APPROVER_COUNTERSIGNER,
                approver_auth_age_seconds=principal.auth_age_seconds,
                requires_z1_dual_key=True,
            )
            receipt = await join_port.revoke_cross_slice_join_async(
                principal=principal, request=dto
            )
        except StepUpReauthRequiredError:
            raise
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        wal_lsn, wal_headers = await stamp_committed_wal_lsn_headers(
            request, traceparent=traceparent
        )
        return JSONResponse(
            status_code=200,
            headers=wal_headers,
            content=jsonable_encoder({"receipt": asdict(receipt), "committed_wal_lsn": wal_lsn}),
        )

    return router


build_supply_guild_router = build_catalog_guild_router

__all__ = [
    "build_catalog_guild_router",
    "build_supply_guild_router",
]

"""FastAPI Driving Router for Catalog Studio, Reference Desk, Grounded Advisory & Three-Lane Epoch Promotion (`13` ops: `3G/10P`).

Coordinates (`RULE-03`):
- [Row 6: System of Interaction x Col 1: Stateless FastAPI Gateway Router (`RBAC` + `CSRF` + `WAL-LSN`)]
- Is It a Sidecar?: NO (mounted inside `src/adapters/driving/web_api/app.py` with `0` CSP weakening).
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Body, Depends, Header, HTTPException, Query, Request, Response
from fastapi.responses import JSONResponse

from src.adapters.driving.web_api.auth_entra_oidc import (
    build_require_any_permission,
)
from src.adapters.driving.web_api.supply_wire_contracts import (
    ActiveReferencePackResponse,
    AnswerGroundedAdvisoryRequest,
    AnswerGroundedAdvisoryResponse,
    BrochuresLifecycleResponse,
    BuildReferenceSnippetRequest,
    BuildReferenceSnippetResponse,
    BuildVetoAdvisoryRequest,
    BuildVetoAdvisoryResponse,
    CopilotDraftPillsRequest,
    CopilotDraftPillsResponse,
    CountersignPendingOverlayResponse,
    CountersignSupplyGovernanceProposalRequest,
    CountersignSupplyGovernanceProposalResponse,
    CreateSupplyGovernanceProposalRequest,
    CreateSupplyGovernanceProposalResponse,
    DraftReferencePackPreviewResponse,
    MyFeedbackNotesResponse,
    OverlayRebaseReceiptsResponse,
    PreviewFeedbackNoteFixRequest,
    PreviewFeedbackNoteFixResponse,
    PromoteNominationRequest,
    PromoteNominationResponse,
    RejectSupplyGovernanceProposalRequest,
    RejectSupplyGovernanceProposalResponse,
    SealThreeLaneEpochRequest,
    SealThreeLaneEpochResponse,
    SolveReferenceDeskRequest,
    SolveReferenceDeskResponse,
    StageStewardRulePillRequest,
    StageStewardRuleRequest,
    StageStewardRuleResponse,
    StudioOverviewResponse,
    SubmitFeedbackNoteRequest,
    SubmitFeedbackNoteResponse,
    SupplyEmptyBodyRequest,
    SupplyGovernanceProposalsListResponse,
    TriageFeedbackNoteRequest,
    TriageFeedbackNoteResponse,
    require_unconditional_csrf_header,
    resolve_supply_wal_lsn_fence_dep,
    stamp_committed_wal_lsn_headers,
    to_json_safe_dict,
)
from src.core.contexts.catalog_stewardship.studio_curation.steward_rule_studio import (
    ContinuousThresholdConditionPill,
    DiscreteSlotConditionPill,
    RuleSentencePillProjection,
    StewardRuleIntentKind,
    ThresholdOperator,
    synthesize_four_point_boundary_witnesses,
)
from src.core.ports.driving.epoch_governance_driving_ports import (
    CatalogStudioUseCasePort,
    TenantGovernanceAndFinOpsUseCasePort,
)
from src.core.shared_kernel.identity_and_governance import (
    AuthenticatedPrincipal,
    StepUpReauthRequiredError,
    SystemPermission,
    SystemRole,
)
from src.core.shared_kernel.supply.supply_advisory_contracts import (
    AdvisoryActorRole,
    SupplyAdvisoryMode,
    SupplyAdvisoryRequestDto,
)
from src.core.shared_kernel.supply.supply_overlay_and_studio_contracts import (
    FeedbackInboxTriageRequestDto,
    FeedbackTriageDisposition,
    OverlayDomainKind,
    OverlayRebaseVerdict,
)
from src.core.shared_kernel.supply.supply_wire_openapi_contracts import (
    normalize_supply_etag_if_none_match_tokens,
)
from src.core.shared_kernel.telemetry_context import parse_or_mint_w3c_trace_ids


def _read_app_state_slot(app_state: Any, slot_name: str) -> Any:
    raw_vars = vars(app_state)
    inner = raw_vars.get("_state")
    if isinstance(inner, dict) and slot_name in inner:
        return inner[slot_name]
    return raw_vars.get(slot_name)


def _resolve_studio_use_case(app_state: Any) -> CatalogStudioUseCasePort:
    svc = _read_app_state_slot(app_state, "catalog_studio_use_case")
    if svc is None:
        raise HTTPException(
            status_code=503,
            detail="Catalog Studio use case is not initialized on gateway runtime.",
        )
    return svc


def _resolve_governance_use_case(app_state: Any) -> TenantGovernanceAndFinOpsUseCasePort:
    svc = _read_app_state_slot(app_state, "tenant_governance_use_case")
    if svc is None:
        raise HTTPException(
            status_code=503,
            detail="Tenant governance and FinOps use case is not initialized on gateway runtime.",
        )
    return svc


def _pill_wire_to_projection(pill_req: StageStewardRulePillRequest) -> RuleSentencePillProjection:
    return RuleSentencePillProjection(
        family_code=pill_req.family_code.strip().upper(),
        intent_kind=StewardRuleIntentKind(pill_req.intent_kind.strip().upper()),
        slot_conditions=tuple(
            DiscreteSlotConditionPill(
                slot_id=sc.slot_id.strip(),
                is_negated_except=sc.is_negated_except,
                selected_tokens=tuple(tok.strip() for tok in sc.selected_tokens if tok.strip()),
            )
            for sc in pill_req.slot_conditions
        ),
        threshold_conditions=tuple(
            ContinuousThresholdConditionPill(
                source_var_key=tc.source_var_key.strip(),
                operator=ThresholdOperator(tc.operator.strip()),
                threshold_value=tc.threshold_value,
                unit_symbol=tc.unit_symbol.strip(),
            )
            for tc in pill_req.threshold_conditions
        ),
        consequent_note_or_token=pill_req.consequent_note_or_token.strip(),
        target_or_blame_slot_ids=tuple(
            s.strip() for s in pill_req.target_or_blame_slot_ids if s.strip()
        ),
        eligible_substrate_tokens=tuple(
            s.strip() for s in pill_req.eligible_substrate_tokens if s.strip()
        ),
        adds_mandatory_slot_token=pill_req.adds_mandatory_slot_token,
    )


def build_catalog_studio_router(
    *,
    get_authenticated_principal: Callable[..., Any],
    require_permission: Callable[..., Callable[..., Any]],
) -> APIRouter:
    """Constructs `/api/v1/supply` Studio & Reference Desk router (`13` ops: `3G/10P`)."""
    require_any_permission = build_require_any_permission(get_authenticated_principal)
    router = APIRouter(prefix="/api/v1/supply", tags=["catalog-studio"])

    def _require_perm_dep(
        permission: SystemPermission,
        *,
        require_step_up_max_age_seconds: int | None = None,
    ) -> Callable[..., Any]:
        if require_step_up_max_age_seconds is None:
            return require_permission(permission)
        return require_permission(
            permission,
            require_step_up_max_age_seconds=require_step_up_max_age_seconds,
        )

    @router.get(
        "/reference-pack/active",
        response_model=ActiveReferencePackResponse,
        responses={304: {"description": "Not Modified"}},
    )
    async def get_active_reference_pack_endpoint(
        request: Request,
        principal: AuthenticatedPrincipal = Depends(
            _require_perm_dep(SystemPermission.USE_CATALOG_REFERENCE_AND_MANUAL_SOLVER)
        ),
        _wal_fence: str | None = Depends(resolve_supply_wal_lsn_fence_dep),
    ) -> Response:
        svc = _resolve_studio_use_case(request.app.state)
        raw_inm = request.headers.get("If-None-Match")
        if raw_inm is not None:
            norm_tokens = normalize_supply_etag_if_none_match_tokens(raw_inm)
            eff_inm = ", ".join(sorted(norm_tokens)) if norm_tokens else raw_inm
        else:
            eff_inm = None
        not_mod, env, payload = await svc.get_or_build_active_reference_pack(
            principal.tenant_id,
            if_none_match_etag=eff_inm,
        )
        if not_mod:
            return Response(
                status_code=304, headers={"ETag": env.weak_etag, "Cache-Control": "no-cache"}
            )
        return JSONResponse(
            status_code=200,
            headers={"ETag": env.weak_etag, "Cache-Control": "no-cache"},
            content={
                "envelope": {
                    "tenant_id": str(env.tenant_id),
                    "active_epoch_seq": env.active_epoch_seq,
                    "merkle_root_sha256": env.merkle_root_sha256,
                    "weak_etag": env.weak_etag,
                    "contains_commercial_rates": env.contains_commercial_rates,
                    "contains_holdout_eval_cases": env.contains_holdout_eval_cases,
                    "payload_gzip_bytes_len": env.payload_gzip_bytes_len,
                },
                "pack": payload,
            },
        )

    @router.post(
        "/reference-desk/solve",
        response_model=SolveReferenceDeskResponse,
        dependencies=[Depends(require_unconditional_csrf_header)],
    )
    async def post_solve_reference_desk_endpoint(
        request: Request,
        payload: SolveReferenceDeskRequest,
        principal: AuthenticatedPrincipal = Depends(
            _require_perm_dep(SystemPermission.USE_CATALOG_REFERENCE_AND_MANUAL_SOLVER)
        ),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        svc = _resolve_studio_use_case(request.app.state)
        try:
            solved = await svc.solve_reference_desk_query_async(
                principal.tenant_id,
                omnibox_query=payload.query,
                mode_strict_rfq=payload.mode_strict_rfq,
                market_channel_code=payload.market_channel_code,
                consultant_code=payload.consultant_code,
                buyer_account_code=payload.buyer_account_code,
                brownfield_intent=payload.brownfield_intent,
                hazardous_area=payload.hazardous_area,
                steam_or_boiler=payload.steam_or_boiler,
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        wal_lsn, wal_headers = await stamp_committed_wal_lsn_headers(
            request, traceparent=traceparent
        )
        return JSONResponse(
            status_code=200,
            headers=wal_headers,
            content={**solved, "committed_wal_lsn": wal_lsn},
        )

    @router.post(
        "/reference-desk/snippet",
        response_model=BuildReferenceSnippetResponse,
        dependencies=[Depends(require_unconditional_csrf_header)],
    )
    async def post_build_reference_snippet_endpoint(
        request: Request,
        payload: BuildReferenceSnippetRequest = Body(default_factory=BuildReferenceSnippetRequest),
        principal: AuthenticatedPrincipal = Depends(
            _require_perm_dep(SystemPermission.USE_CATALOG_REFERENCE_AND_MANUAL_SOLVER)
        ),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        svc = _resolve_studio_use_case(request.app.state)
        try:
            snippet = await svc.build_safe_clipboard_snippet(
                principal.tenant_id,
                verdict_level=payload.verdict_level,
                solved_model_summary=payload.solved_model_summary,
                cited_brochure_pages=payload.cited_brochure_pages,
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        wal_lsn, wal_headers = await stamp_committed_wal_lsn_headers(
            request, traceparent=traceparent
        )
        return JSONResponse(
            status_code=200,
            headers=wal_headers,
            content={"snippet": snippet, "committed_wal_lsn": wal_lsn},
        )

    @router.post(
        "/feedback-notes",
        response_model=SubmitFeedbackNoteResponse,
        status_code=201,
        dependencies=[Depends(require_unconditional_csrf_header)],
    )
    async def post_submit_feedback_note_endpoint(
        request: Request,
        payload: SubmitFeedbackNoteRequest,
        principal: AuthenticatedPrincipal = Depends(
            _require_perm_dep(SystemPermission.SUBMIT_CATALOG_FEEDBACK_OR_NOMINATION)
        ),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        svc = _resolve_studio_use_case(request.app.state)
        try:
            note = await svc.submit_catalog_feedback_note(
                principal,
                family_code=payload.family_code,
                feedback_kind=payload.feedback_kind,
                note_summary=payload.note_summary,
                deep_link_state_hash=payload.deep_link_state_hash,
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        wal_lsn, wal_headers = await stamp_committed_wal_lsn_headers(
            request, traceparent=traceparent
        )
        return JSONResponse(
            status_code=201,
            headers=wal_headers,
            content={"feedback_note": note, "committed_wal_lsn": wal_lsn},
        )

    @router.get("/studio/overview", response_model=StudioOverviewResponse)
    async def get_studio_overview_endpoint(
        request: Request,
        principal: AuthenticatedPrincipal = Depends(
            _require_perm_dep(SystemPermission.VIEW_WORKBENCH_AND_INVENTORY)
        ),
        _wal_fence: str | None = Depends(resolve_supply_wal_lsn_fence_dep),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        svc = _resolve_studio_use_case(request.app.state)
        data = await svc.get_studio_overview(principal.tenant_id)
        return JSONResponse(
            status_code=200,
            headers={"traceparent": traceparent, "Cache-Control": "no-store"},
            content=data,
        )

    @router.post(
        "/studio/copilot/draft-pills",
        response_model=CopilotDraftPillsResponse,
        dependencies=[Depends(require_unconditional_csrf_header)],
    )
    async def post_copilot_draft_pills_endpoint(
        request: Request,
        payload: CopilotDraftPillsRequest,
        principal: AuthenticatedPrincipal = Depends(
            _require_perm_dep(SystemPermission.CURATE_GRAMMAR_PREFERENCES_AND_TEMPLATES)
        ),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        svc = _resolve_studio_use_case(request.app.state)
        domains = payload.closed_slot_domains
        try:
            pill = await svc.generate_copilot_rule_draft_async(
                principal,
                family_code=payload.family_code,
                plain_english_instruction=payload.instruction,
                closed_slot_domains=domains,
                allowed_numeric_vars={"center_to_center_mm": "mm", "operating_temp_c": "°C"},
                w3c_traceparent=traceparent,
            )
            witnesses = synthesize_four_point_boundary_witnesses(pill, domains)
        except StepUpReauthRequiredError:
            raise
        except (PermissionError, ValueError) as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        wal_lsn, wal_headers = await stamp_committed_wal_lsn_headers(
            request, traceparent=traceparent
        )
        return JSONResponse(
            status_code=200,
            headers=wal_headers,
            content={
                "pill": pill.to_dict(),
                "witnesses": [w.to_dict() for w in witnesses],
                "committed_wal_lsn": wal_lsn,
            },
        )

    @router.post(
        "/studio/rules/stage",
        response_model=StageStewardRuleResponse,
        dependencies=[Depends(require_unconditional_csrf_header)],
    )
    async def post_stage_steward_rule_endpoint(
        request: Request,
        payload: StageStewardRuleRequest,
        principal: AuthenticatedPrincipal = Depends(
            _require_perm_dep(SystemPermission.CURATE_GRAMMAR_PREFERENCES_AND_TEMPLATES)
        ),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        svc = _resolve_studio_use_case(request.app.state)
        try:
            pill = _pill_wire_to_projection(payload.pill)
            res = await svc.stage_steward_rule_overlay(
                tenant_id=principal.tenant_id,
                proposer_entra_oid=principal.entra_oid,
                pill_projection=pill,
                authored_via_mode=payload.authored_via_mode,
                human_witness_confirmed=payload.human_witness_confirmed,
                resolved_clause_ticket_id=payload.resolved_clause_ticket_id,
                closed_slot_domains=payload.closed_slot_domains,
                roles_exercised=tuple(sorted(r.value for r in principal.effective_roles)),
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        ov = await svc.get_studio_overview(principal.tenant_id)
        wal_lsn, wal_headers = await stamp_committed_wal_lsn_headers(
            request, traceparent=traceparent
        )
        return JSONResponse(
            status_code=200,
            headers=wal_headers,
            content={**res, "overview": ov, "committed_wal_lsn": wal_lsn},
        )

    @router.post(
        "/studio/rules/{overlay_id}/countersign",
        response_model=CountersignPendingOverlayResponse,
        dependencies=[Depends(require_unconditional_csrf_header)],
    )
    async def post_countersign_pending_overlay_endpoint(
        overlay_id: UUID,
        request: Request,
        _payload: SupplyEmptyBodyRequest = Body(default_factory=SupplyEmptyBodyRequest),
        x_countersigner_authorization: str | None = Header(
            default=None, alias="X-Countersigner-Authorization"
        ),
        principal: AuthenticatedPrincipal = Depends(
            _require_perm_dep(
                SystemPermission.RATIFY_STATUTORY_CERT_OR_SAFETY_REVOKE,
                require_step_up_max_age_seconds=900,
            )
        ),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        if x_countersigner_authorization and x_countersigner_authorization.strip():
            raise HTTPException(
                status_code=400,
                detail={
                    "error_code": "LEGACY_SECONDARY_BEARER_HEADER_RETIRED",
                    "message": "X-Countersigner-Authorization is retired; use native 2-Touch /api/v1/supply/governance/proposals.",
                },
            )
        countersigner_oid = principal.entra_oid
        countersigner_age = principal.auth_age_seconds
        svc = _resolve_studio_use_case(request.app.state)
        try:
            activated = await svc.countersign_pending_safety_overlay(
                tenant_id=principal.tenant_id,
                overlay_id=overlay_id,
                safety_countersigner_entra_oid=countersigner_oid,
                safety_auth_age_seconds=countersigner_age,
            )
        except StepUpReauthRequiredError:
            raise
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except (KeyError, ValueError) as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        ov = await svc.get_studio_overview(principal.tenant_id)
        wal_lsn, wal_headers = await stamp_committed_wal_lsn_headers(
            request, traceparent=traceparent
        )
        return JSONResponse(
            status_code=200,
            headers=wal_headers,
            content={"overlay": activated, "overview": ov, "committed_wal_lsn": wal_lsn},
        )

    @router.post(
        "/studio/nominations/{nomination_id}/promote",
        response_model=PromoteNominationResponse,
        dependencies=[Depends(require_unconditional_csrf_header)],
    )
    async def post_promote_nomination_endpoint(
        nomination_id: UUID,
        request: Request,
        payload: PromoteNominationRequest = Body(default_factory=PromoteNominationRequest),
        principal: AuthenticatedPrincipal = Depends(
            _require_perm_dep(SystemPermission.CURATE_GRAMMAR_PREFERENCES_AND_TEMPLATES)
        ),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        svc = _resolve_studio_use_case(request.app.state)
        try:
            promoted = await svc.promote_nomination_to_partner_or_global(
                principal,
                nomination_id=nomination_id,
                target_scope=payload.target_scope,
                partner_code=payload.partner_code,
                slot_overrides=payload.slot_overrides,
            )
        except (KeyError, ValueError) as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        ov = await svc.get_studio_overview(principal.tenant_id)
        wal_lsn, wal_headers = await stamp_committed_wal_lsn_headers(
            request, traceparent=traceparent
        )
        return JSONResponse(
            status_code=200,
            headers=wal_headers,
            content={"nomination": promoted, "overview": ov, "committed_wal_lsn": wal_lsn},
        )

    @router.post(
        "/studio/release/seal-three-lane",
        response_model=SealThreeLaneEpochResponse,
        dependencies=[Depends(require_unconditional_csrf_header)],
    )
    async def post_seal_three_lane_epoch_endpoint(
        request: Request,
        payload: SealThreeLaneEpochRequest = Body(default_factory=SealThreeLaneEpochRequest),
        x_proposer_authorization: str | None = Header(
            default=None, alias="X-Proposer-Authorization"
        ),
        x_countersigner_authorization: str | None = Header(
            default=None, alias="X-Countersigner-Authorization"
        ),
        principal: AuthenticatedPrincipal = Depends(
            require_any_permission(
                SystemPermission.PROMOTE_ROUTINE_NON_SAFETY_EPOCH,
                SystemPermission.COSIGN_EPOCH_SAFETY_SEAL,
                SystemPermission.RATIFY_STATUTORY_CERT_OR_SAFETY_REVOKE,
            )
        ),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        if (x_proposer_authorization and x_proposer_authorization.strip()) or (
            x_countersigner_authorization and x_countersigner_authorization.strip()
        ):
            raise HTTPException(
                status_code=400,
                detail={
                    "error_code": "LEGACY_SECONDARY_BEARER_HEADER_RETIRED",
                    "message": "Legacy secondary Bearer headers are retired; use native 2-Touch /api/v1/supply/governance/proposals.",
                },
            )
        lane2_upper = payload.lane2_action.strip().upper()
        if (
            payload.safety_or_escape_drg_changed
            or payload.is_emergency_revocation_or_hotfix
            or lane2_upper == "CONTEST_OR_SIGN"
        ):
            if (
                isinstance(principal.auth_age_seconds, bool)
                or principal.auth_age_seconds < 0
                or principal.auth_age_seconds > 900
            ):
                raise HTTPException(
                    status_code=401,
                    detail={
                        "code": "STEP_UP_REAUTH_REQUIRED",
                        "error_code": "STEP_UP_REAUTH_REQUIRED",
                        "message": (
                            f"PRIMARY authentication age ({principal.auth_age_seconds}s) exceeds "
                            "maximum step-up window (900s); fresh re-authentication required."
                        ),
                        "max_auth_age_seconds": 900,
                        "actual_auth_age_seconds": principal.auth_age_seconds,
                    },
                    headers={
                        "WWW-Authenticate": (
                            'Bearer error="invalid_token", error_description="STEP_UP_REAUTH_REQUIRED"'
                        )
                    },
                )
        svc = _resolve_studio_use_case(request.app.state)
        requested_flags = payload.model_dump(exclude_none=True, mode="json")
        try:
            http_status, outcome = await svc.execute_http_three_lane_epoch_flow(
                principal,
                requested_flags=requested_flags,
                seal_event_kind=payload.seal_event_kind,
                lane2_action=payload.lane2_action,
                expected_candidate_state_sha256=payload.expected_candidate_state_sha256,
            )
        except StepUpReauthRequiredError:
            raise
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except LookupError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

        ov = await svc.get_studio_overview(principal.tenant_id)
        wal_lsn, wal_headers = await stamp_committed_wal_lsn_headers(
            request, traceparent=traceparent
        )
        return JSONResponse(
            status_code=http_status,
            headers=wal_headers,
            content={**outcome, "overview": ov, "committed_wal_lsn": wal_lsn},
        )

    @router.post(
        "/studio/advisory/ask",
        response_model=AnswerGroundedAdvisoryResponse,
        dependencies=[Depends(require_unconditional_csrf_header)],
    )
    async def post_answer_grounded_advisory_endpoint(
        request: Request,
        payload: AnswerGroundedAdvisoryRequest,
        principal: AuthenticatedPrincipal = Depends(
            _require_perm_dep(SystemPermission.VIEW_WORKBENCH_AND_INVENTORY)
        ),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        svc = _resolve_studio_use_case(request.app.state)
        inferred_role = (
            AdvisoryActorRole.SAFETY_ENGINEER
            if SystemRole.SAFETY_APPROVER in principal.effective_roles
            else AdvisoryActorRole.CATALOG_STEWARD
        )
        eff_role = (
            AdvisoryActorRole(payload.actor_role.strip().upper())
            if payload.actor_role
            else inferred_role
        )
        try:
            dto = SupplyAdvisoryRequestDto(
                tenant_id=principal.tenant_id,
                actor_role=eff_role,
                advisory_mode=SupplyAdvisoryMode(payload.advisory_mode.strip().upper()),
                family_code=payload.family_code.strip().upper(),
                question_text=payload.question_text,
                expected_family_epoch=payload.expected_family_epoch,
                include_critic_verification=payload.include_critic_verification,
                w3c_traceparent=traceparent,
            )
            adv_resp, adv_wal = await svc.answer_grounded_advisory_async(
                principal, request_dto=dto
            )
        except StepUpReauthRequiredError:
            raise
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        wal_lsn, wal_headers = await stamp_committed_wal_lsn_headers(
            request, committed_wal_lsn=adv_wal or None, traceparent=traceparent
        )
        return JSONResponse(
            status_code=200,
            headers=wal_headers,
            content={"advisory": to_json_safe_dict(adv_resp), "committed_wal_lsn": wal_lsn},
        )

    @router.post(
        "/studio/feedback-notes/{feedback_note_id}/triage",
        response_model=TriageFeedbackNoteResponse,
        dependencies=[Depends(require_unconditional_csrf_header)],
    )
    async def post_triage_feedback_note_endpoint(
        feedback_note_id: UUID,
        request: Request,
        payload: TriageFeedbackNoteRequest,
        principal: AuthenticatedPrincipal = Depends(
            _require_perm_dep(SystemPermission.CURATE_GRAMMAR_PREFERENCES_AND_TEMPLATES)
        ),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        svc = _resolve_studio_use_case(request.app.state)
        try:
            dto = FeedbackInboxTriageRequestDto(
                tenant_id=str(principal.tenant_id),
                feedback_note_id=str(feedback_note_id),
                actor_entra_oid=str(principal.entra_oid),
                family_code=payload.family_code.strip().upper(),
                disposition=FeedbackTriageDisposition(payload.disposition.strip().upper()),
                triage_rationale=payload.triage_rationale,
                expected_family_epoch=payload.expected_family_epoch,
                proposed_synonym_phrase=payload.proposed_synonym_phrase,
                linked_diagnostic_proposal_id=(
                    str(payload.linked_diagnostic_proposal_id)
                    if payload.linked_diagnostic_proposal_id is not None
                    else None
                ),
                target_overlay_domain=(
                    OverlayDomainKind(payload.target_overlay_domain.strip().upper())
                    if payload.target_overlay_domain
                    else None
                ),
            )
            triage_status, created_overlay_id = await svc.triage_feedback_note_to_overlay_async(
                principal, dto
            )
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
            content={
                "feedback_note_id": str(feedback_note_id),
                "triage_status": triage_status.value,
                "created_overlay_id": str(created_overlay_id) if created_overlay_id else None,
                "committed_wal_lsn": wal_lsn,
            },
        )

    @router.get("/studio/overlays/rebase-receipts", response_model=OverlayRebaseReceiptsResponse)
    async def get_overlay_rebase_receipts_endpoint(
        request: Request,
        build_id: UUID = Query(...),
        verdict: str | None = Query(default=None, max_length=64),
        principal: AuthenticatedPrincipal = Depends(
            _require_perm_dep(SystemPermission.VIEW_WORKBENCH_AND_INVENTORY)
        ),
        _wal_fence: str | None = Depends(resolve_supply_wal_lsn_fence_dep),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        verdict_enum: OverlayRebaseVerdict | None = None
        if verdict and verdict.strip():
            try:
                verdict_enum = OverlayRebaseVerdict(verdict.strip().upper())
            except ValueError as exc:
                raise HTTPException(status_code=422, detail=str(exc)) from exc
        svc = _resolve_studio_use_case(request.app.state)
        receipts = await svc.list_overlay_rebase_receipts_async(
            principal,
            build_id=build_id,
            verdict_filter=verdict_enum,
        )
        return JSONResponse(
            status_code=200,
            headers={"traceparent": traceparent, "Cache-Control": "no-store"},
            content={
                "build_id": str(build_id),
                "receipts": [to_json_safe_dict(r) for r in receipts],
            },
        )

    @router.get("/reference-pack/preview", response_model=DraftReferencePackPreviewResponse)
    async def get_draft_reference_pack_preview_endpoint(
        request: Request,
        principal: AuthenticatedPrincipal = Depends(
            require_any_permission(
                SystemPermission.CURATE_GRAMMAR_PREFERENCES_AND_TEMPLATES,
                SystemPermission.RATIFY_STATUTORY_CERT_OR_SAFETY_REVOKE,
            )
        ),
        _wal_fence: str | None = Depends(resolve_supply_wal_lsn_fence_dep),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        svc = _resolve_studio_use_case(request.app.state)
        try:
            preview = await svc.get_draft_reference_pack_preview_async(principal)
        except StepUpReauthRequiredError:
            raise
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        return JSONResponse(
            status_code=200,
            headers={"traceparent": traceparent, "Cache-Control": "no-store"},
            content=to_json_safe_dict(preview),
        )

    @router.post(
        "/reference-desk/veto-advisory",
        response_model=BuildVetoAdvisoryResponse,
        dependencies=[Depends(require_unconditional_csrf_header)],
    )
    async def post_build_veto_advisory_endpoint(
        request: Request,
        payload: BuildVetoAdvisoryRequest,
        principal: AuthenticatedPrincipal = Depends(
            _require_perm_dep(SystemPermission.USE_CATALOG_REFERENCE_AND_MANUAL_SOLVER)
        ),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        svc = _resolve_studio_use_case(request.app.state)
        try:
            adv = await svc.build_veto_advisory_snippet_async(
                principal,
                family_code=payload.family_code,
                veto_reason_summary=payload.veto_reason_summary,
                cited_brochure_pages=payload.cited_brochure_pages,
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        wal_lsn, wal_headers = await stamp_committed_wal_lsn_headers(
            request, traceparent=traceparent
        )
        return JSONResponse(
            status_code=200,
            headers=wal_headers,
            content={**to_json_safe_dict(adv), "committed_wal_lsn": wal_lsn},
        )

    @router.get("/studio/feedback-notes/mine", response_model=MyFeedbackNotesResponse)
    async def get_my_feedback_notes_endpoint(
        request: Request,
        limit: int = Query(default=50, ge=1, le=200),
        principal: AuthenticatedPrincipal = Depends(
            _require_perm_dep(SystemPermission.VIEW_WORKBENCH_AND_INVENTORY)
        ),
        _wal_fence: str | None = Depends(resolve_supply_wal_lsn_fence_dep),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        svc = _resolve_studio_use_case(request.app.state)
        notes = await svc.list_my_feedback_notes_async(principal, limit=limit)
        return JSONResponse(
            status_code=200,
            headers={"traceparent": traceparent, "Cache-Control": "no-store"},
            content={"feedback_notes": [to_json_safe_dict(n) for n in notes]},
        )

    @router.post(
        "/studio/feedback-notes/{feedback_note_id}/fix-preview",
        response_model=PreviewFeedbackNoteFixResponse,
        dependencies=[Depends(require_unconditional_csrf_header)],
    )
    async def post_preview_feedback_note_fix_endpoint(
        feedback_note_id: UUID,
        request: Request,
        payload: PreviewFeedbackNoteFixRequest,
        principal: AuthenticatedPrincipal = Depends(
            _require_perm_dep(SystemPermission.CURATE_GRAMMAR_PREFERENCES_AND_TEMPLATES)
        ),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        svc = _resolve_studio_use_case(request.app.state)
        try:
            preview = await svc.preview_feedback_note_fix_async(
                principal,
                feedback_note_id=feedback_note_id,
                proposed_rule_summary=payload.proposed_rule_summary,
            )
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
            content={**to_json_safe_dict(preview), "committed_wal_lsn": wal_lsn},
        )

    @router.get("/studio/brochures/lifecycle", response_model=BrochuresLifecycleResponse)
    async def get_brochures_lifecycle_endpoint(
        request: Request,
        limit: int = Query(default=100, ge=1, le=500),
        principal: AuthenticatedPrincipal = Depends(
            _require_perm_dep(SystemPermission.VIEW_WORKBENCH_AND_INVENTORY)
        ),
        _wal_fence: str | None = Depends(resolve_supply_wal_lsn_fence_dep),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        svc = _resolve_studio_use_case(request.app.state)
        rows = await svc.list_brochures_lifecycle_async(principal, limit=limit)
        return JSONResponse(
            status_code=200,
            headers={"traceparent": traceparent, "Cache-Control": "no-store"},
            content={"brochures": [to_json_safe_dict(r) for r in rows]},
        )

    @router.get("/governance/proposals", response_model=SupplyGovernanceProposalsListResponse)
    async def get_supply_governance_proposals_endpoint(
        request: Request,
        status: str | None = Query(default=None, max_length=64),
        limit: int = Query(default=50, ge=1, le=200),
        principal: AuthenticatedPrincipal = Depends(
            _require_perm_dep(SystemPermission.VIEW_WORKBENCH_AND_INVENTORY)
        ),
        _wal_fence: str | None = Depends(resolve_supply_wal_lsn_fence_dep),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        gov = _resolve_governance_use_case(request.app.state)
        try:
            rows = await gov.list_supply_governance_proposals_async(
                principal,
                status_filter=status,
                limit=limit,
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return JSONResponse(
            status_code=200,
            headers={"traceparent": traceparent, "Cache-Control": "no-store"},
            content={"proposals": [to_json_safe_dict(r) for r in rows]},
        )

    @router.post(
        "/governance/proposals",
        status_code=201,
        response_model=CreateSupplyGovernanceProposalResponse,
        dependencies=[Depends(require_unconditional_csrf_header)],
    )
    async def post_create_supply_governance_proposal_endpoint(
        request: Request,
        payload: CreateSupplyGovernanceProposalRequest,
        principal: AuthenticatedPrincipal = Depends(
            require_any_permission(
                SystemPermission.CURATE_GRAMMAR_PREFERENCES_AND_TEMPLATES,
                SystemPermission.RATIFY_STATUTORY_CERT_OR_SAFETY_REVOKE,
                SystemPermission.COSIGN_EPOCH_SAFETY_SEAL,
                strict_revocation=True,
            )
        ),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        gov = _resolve_governance_use_case(request.app.state)
        try:
            rec, prop_wal = await gov.create_supply_governance_proposal_async(
                principal,
                proposal_kind=payload.proposal_kind,
                target_ref=payload.target_ref,
                premise_state_sha256=payload.premise_state_sha256,
                payload_json=payload.payload_json,
                justification=payload.justification,
                ttl_hours=payload.ttl_hours,
            )
        except StepUpReauthRequiredError:
            raise
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        wal_lsn, wal_headers = await stamp_committed_wal_lsn_headers(
            request, committed_wal_lsn=prop_wal or None, traceparent=traceparent
        )
        return JSONResponse(
            status_code=201,
            headers=wal_headers,
            content={"proposal": to_json_safe_dict(rec), "committed_wal_lsn": wal_lsn},
        )

    @router.post(
        "/governance/proposals/{proposal_id}/countersign",
        response_model=CountersignSupplyGovernanceProposalResponse,
        dependencies=[Depends(require_unconditional_csrf_header)],
    )
    async def post_countersign_supply_governance_proposal_endpoint(
        proposal_id: UUID,
        request: Request,
        payload: CountersignSupplyGovernanceProposalRequest,
        principal: AuthenticatedPrincipal = Depends(
            require_any_permission(
                SystemPermission.RATIFY_STATUTORY_CERT_OR_SAFETY_REVOKE,
                SystemPermission.COSIGN_EPOCH_SAFETY_SEAL,
                SystemPermission.CURATE_GRAMMAR_PREFERENCES_AND_TEMPLATES,
                strict_revocation=True,
                require_step_up_max_age_seconds=900,
            )
        ),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        gov = _resolve_governance_use_case(request.app.state)
        try:
            rec, prop_wal = await gov.countersign_supply_governance_proposal_async(
                principal,
                proposal_id=proposal_id,
                expected_premise_state_sha256=payload.expected_premise_state_sha256,
                countersign_note=payload.countersign_note,
            )
        except StepUpReauthRequiredError:
            raise
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except LookupError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        wal_lsn, wal_headers = await stamp_committed_wal_lsn_headers(
            request, committed_wal_lsn=prop_wal or None, traceparent=traceparent
        )
        return JSONResponse(
            status_code=200,
            headers=wal_headers,
            content={"proposal": to_json_safe_dict(rec), "committed_wal_lsn": wal_lsn},
        )

    @router.post(
        "/governance/proposals/{proposal_id}/reject",
        response_model=RejectSupplyGovernanceProposalResponse,
        dependencies=[Depends(require_unconditional_csrf_header)],
    )
    async def post_reject_supply_governance_proposal_endpoint(
        proposal_id: UUID,
        request: Request,
        payload: RejectSupplyGovernanceProposalRequest,
        principal: AuthenticatedPrincipal = Depends(
            require_any_permission(
                SystemPermission.RATIFY_STATUTORY_CERT_OR_SAFETY_REVOKE,
                SystemPermission.COSIGN_EPOCH_SAFETY_SEAL,
                SystemPermission.CURATE_GRAMMAR_PREFERENCES_AND_TEMPLATES,
            )
        ),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        gov = _resolve_governance_use_case(request.app.state)
        try:
            rec, prop_wal = await gov.reject_supply_governance_proposal_async(
                principal,
                proposal_id=proposal_id,
                reject_reason=payload.reject_reason,
            )
        except StepUpReauthRequiredError:
            raise
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        wal_lsn, wal_headers = await stamp_committed_wal_lsn_headers(
            request, committed_wal_lsn=prop_wal or None, traceparent=traceparent
        )
        return JSONResponse(
            status_code=200,
            headers=wal_headers,
            content={"proposal": to_json_safe_dict(rec), "committed_wal_lsn": wal_lsn},
        )

    return router


__all__ = [
    "build_catalog_studio_router",
]

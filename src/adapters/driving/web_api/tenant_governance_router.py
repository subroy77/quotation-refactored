"""Driving FastAPI Router for Multi-Tenant Governance, Warm-Ring Rollback, Keyring, FinOps & Brake (`15` ops: `2G/13P`).

Coordinates (`RULE-03`):
- [Row 6: System of Interaction x Col 1: Stateless FastAPI Gateway Router (`RBAC` + `CSRF` + `WAL-LSN`)]
- Is It a Sidecar?: NO (mounted inside `src/adapters/driving/web_api/app.py` with `0` CSP weakening).
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from fastapi.responses import JSONResponse

from src.adapters.driving.web_api.auth_entra_oidc import (
    build_require_any_permission,
    enforce_step_up_freshness_or_401,
    enforce_tier1_admin_step_up_or_401,
)
from src.adapters.driving.web_api.supply_wire_contracts import (
    AvailableVerticalPacksResponse,
    BindVerticalPackDualKeyRequest,
    BindVerticalPackDualKeyResponse,
    CalibrateSupplyFinOpsRequest,
    CalibrateSupplyFinOpsResponse,
    ClosureOverviewResponse,
    FinOpsBatchEstimateRequest,
    FinOpsBatchEstimateResponse,
    FinOpsTopUpRequest,
    FinOpsTopUpResponse,
    HybridRetrievalQueryRequest,
    HybridRetrievalQueryResponse,
    KeyringTransitionRequest,
    KeyringTransitionResponse,
    MutateSupplyCompilationBrakeRequest,
    MutateSupplyCompilationBrakeResponse,
    QuoteCommitFenceRequest,
    QuoteCommitFenceResponse,
    RegisterFormulaExpressionRequest,
    RegisterFormulaExpressionResponse,
    TenantOnboardingRequest,
    TenantOnboardingResponse,
    UpsertBandBPolicyRequest,
    UpsertBandBPolicyResponse,
    UpsertSkillPlaybookRequest,
    UpsertSkillPlaybookResponse,
    VerticalPackBindingsResponse,
    WarmRollbackRequest,
    WarmRollbackResponse,
    require_unconditional_csrf_header,
    resolve_supply_wal_lsn_fence_dep,
    stamp_committed_wal_lsn_headers,
    to_json_safe_dict,
)
from src.core.contexts.catalog_stewardship.epoch_release.epoch_seal_verifier import (
    NotaryKeyLifecycleState,
)
from src.core.contexts.catalog_stewardship.studio_curation.market_channel_lens import (
    MarketChannelLensSpec,
)
from src.core.ports.driving.epoch_governance_driving_ports import (
    SupplyProposalKind,
    SupplyProposalStatus,
    TenantGovernanceAndFinOpsUseCasePort,
)
from src.core.shared_kernel.identity_and_governance import (
    AuthenticatedPrincipal,
    StepUpReauthRequiredError,
    SystemPermission,
    SystemRole,
)
from src.core.shared_kernel.telemetry_context import parse_or_mint_w3c_trace_ids
from src.core.systems.skill_playbook_engine import ContractedSkillPlaybook


def _resolve_governance_use_case(app_state: Any) -> TenantGovernanceAndFinOpsUseCasePort:
    raw_vars = vars(app_state)
    inner = raw_vars.get("_state")
    svc = inner.get("tenant_governance_use_case") if isinstance(inner, dict) else raw_vars.get("tenant_governance_use_case")
    if svc is None:
        raise HTTPException(
            status_code=503,
            detail="Tenant governance and FinOps use case is not initialized.",
        )
    return svc


def _raise_tenant_lookup_error(exc: LookupError) -> None:
    msg = str(exc)
    if "TENANT_NOT_ONBOARDED" in msg:
        raise HTTPException(status_code=404, detail="TENANT_NOT_ONBOARDED") from exc
    raise HTTPException(status_code=404, detail=msg) from exc


def build_tenant_governance_router(
    *,
    get_authenticated_principal: Callable[..., Any],
    require_permission: Callable[..., Callable[..., Any]],
) -> APIRouter:
    """Constructs `/api/v1/supply/closure` & `/api/v1/supply/vertical-packs/available` router (`16` ops: `3G/13P`)."""
    require_any_permission = build_require_any_permission(get_authenticated_principal)
    root_router = APIRouter(tags=["tenant-governance-and-finops"])
    router = APIRouter(prefix="/api/v1/supply/closure", tags=["tenant-governance-and-finops"])

    def _require_perm_dep(
        permission: SystemPermission,
        *,
        strict_revocation: bool = True,
        require_step_up_max_age_seconds: int | None = None,
    ) -> Callable[..., Any]:
        if require_step_up_max_age_seconds is None:
            return require_permission(permission)
        return require_permission(
            permission,
            strict_revocation=strict_revocation,
            require_step_up_max_age_seconds=require_step_up_max_age_seconds,
        )

    @root_router.get(
        "/api/v1/supply/vertical-packs/available",
        response_model=AvailableVerticalPacksResponse,
    )
    async def get_available_vertical_packs(
        request: Request,
        _principal: AuthenticatedPrincipal = Depends(
            _require_perm_dep(SystemPermission.VIEW_WORKBENCH_AND_INVENTORY)
        ),
        _wal_fence: str | None = Depends(resolve_supply_wal_lsn_fence_dep),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        closure_service = _resolve_governance_use_case(request.app.state)
        packs = list(closure_service.list_available_vertical_packs())
        return JSONResponse(
            status_code=200,
            headers={"traceparent": traceparent, "Cache-Control": "no-store"},
            content={"packs": packs, "available_vertical_packs": packs},
        )

    @router.get("/overview", response_model=ClosureOverviewResponse)
    async def get_closure_overview(
        request: Request,
        principal: AuthenticatedPrincipal = Depends(
            _require_perm_dep(SystemPermission.VIEW_WORKBENCH_AND_INVENTORY)
        ),
        _wal_fence: str | None = Depends(resolve_supply_wal_lsn_fence_dep),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        closure_service = _resolve_governance_use_case(request.app.state)
        try:
            data = await closure_service.get_overview(principal.tenant_id)
        except LookupError as exc:
            _raise_tenant_lookup_error(exc)
        return JSONResponse(
            status_code=200,
            headers={"traceparent": traceparent, "Cache-Control": "no-store"},
            content=data,
        )

    @router.post(
        "/warm-ring/rollback",
        response_model=WarmRollbackResponse,
        dependencies=[Depends(require_unconditional_csrf_header)],
    )
    async def post_warm_ring_rollback(
        req: WarmRollbackRequest,
        request: Request,
        principal: AuthenticatedPrincipal = Depends(
            require_any_permission(
                SystemPermission.PROMOTE_ROUTINE_NON_SAFETY_EPOCH,
                SystemPermission.CURATE_GRAMMAR_PREFERENCES_AND_TEMPLATES,
                SystemPermission.RATIFY_STATUTORY_CERT_OR_SAFETY_REVOKE,
            )
        ),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        if (
            req.emergency_safety_brake
            or req.lane2_action.strip().upper() == "CONTEST_OR_SIGN"
            or SystemRole.SAFETY_APPROVER in principal.effective_roles
        ):
            enforce_step_up_freshness_or_401(
                principal, max_auth_age_seconds=900, actor_label="PRIMARY"
            )
        closure_service = _resolve_governance_use_case(request.app.state)
        try:
            http_status, outcome = await closure_service.execute_governed_warm_ring_rollback(
                principal,
                target_epoch_id=req.target_epoch_id,
                emergency_safety_brake=req.emergency_safety_brake,
                lane2_action=req.lane2_action,
            )
        except StepUpReauthRequiredError:
            raise
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except LookupError as exc:
            if "TENANT_NOT_ONBOARDED" in str(exc):
                raise HTTPException(status_code=404, detail="TENANT_NOT_ONBOARDED") from exc
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        wal_lsn, wal_headers = await stamp_committed_wal_lsn_headers(
            request, traceparent=traceparent
        )
        return JSONResponse(
            status_code=http_status,
            headers=wal_headers,
            content=to_json_safe_dict({**outcome, "committed_wal_lsn": wal_lsn}),
        )

    @router.post(
        "/keyring/transition",
        response_model=KeyringTransitionResponse,
        dependencies=[Depends(require_unconditional_csrf_header)],
    )
    async def post_keyring_transition(
        req: KeyringTransitionRequest,
        request: Request,
        principal: AuthenticatedPrincipal = Depends(
            require_any_permission(
                SystemPermission.RATIFY_STATUTORY_CERT_OR_SAFETY_REVOKE,
                SystemPermission.GOVERN_FINOPS_BUDGET_AND_KILL_SWITCH,
                strict_revocation=True,
                require_step_up_max_age_seconds=900,
            )
        ),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        closure_service = _resolve_governance_use_case(request.app.state)
        try:
            state = NotaryKeyLifecycleState(req.new_state)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        try:
            key_id_out, key_wal_lsn = await closure_service.transition_notary_key_state_async(
                principal,
                key_id=req.key_id,
                new_state=state.value,
                rationale=str(req.rationale).strip()[:400],
            )
        except KeyError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except LookupError as exc:
            _raise_tenant_lookup_error(exc)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        wal_lsn, wal_headers = await stamp_committed_wal_lsn_headers(
            request,
            committed_wal_lsn=key_wal_lsn or None,
            traceparent=traceparent,
        )
        return JSONResponse(
            status_code=200,
            headers=wal_headers,
            content={
                "key_id": key_id_out,
                "lifecycle_state": state.value,
                "environment_issuer_id": "",
                "committed_wal_lsn": wal_lsn,
            },
        )

    @router.post(
        "/finops/estimate",
        response_model=FinOpsBatchEstimateResponse,
        dependencies=[Depends(require_unconditional_csrf_header)],
    )
    async def post_finops_batch_estimate(
        req: FinOpsBatchEstimateRequest,
        request: Request,
        principal: AuthenticatedPrincipal = Depends(
            require_any_permission(
                SystemPermission.UPLOAD_SUPPLY_SOURCE,
                SystemPermission.RATIFY_STATUTORY_CERT_OR_SAFETY_REVOKE,
                SystemPermission.GOVERN_FINOPS_BUDGET_AND_KILL_SWITCH,
            )
        ),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        closure_service = _resolve_governance_use_case(request.app.state)
        try:
            v = await closure_service.estimate_and_check_batch_finops_async(
                tenant_id=principal.tenant_id,
                uncached_ocr_page_count=req.uncached_ocr_page_count,
                cached_ocr_page_count=req.cached_ocr_page_count,
                vision_sieve_triggered_slice_count=req.vision_sieve_triggered_slice_count,
                guild_cegar_slice_count=req.guild_cegar_slice_count,
                is_lane3_emergency_safety_hotfix=req.is_lane3_emergency_safety_hotfix,
            )
        except LookupError as exc:
            _raise_tenant_lookup_error(exc)
        wal_lsn, wal_headers = await stamp_committed_wal_lsn_headers(
            request, traceparent=traceparent
        )
        return JSONResponse(
            status_code=200,
            headers=wal_headers,
            content={
                "admitted": v.admitted,
                "band": v.band.value,
                "max_worker_concurrency": v.max_worker_concurrency,
                "estimated_batch_cost_micro_inr": v.estimated_batch_cost_micro_inr,
                "remaining_standard_monthly_micro_inr": v.remaining_standard_monthly_micro_inr,
                "used_emergency_safety_reserve": v.used_emergency_safety_reserve,
                "quote_plane_unaffected": v.quote_plane_unaffected,
                "rejection_code": v.rejection_code,
                "committed_wal_lsn": wal_lsn,
            },
        )

    @router.post(
        "/finops/top-up",
        response_model=FinOpsTopUpResponse,
        dependencies=[Depends(require_unconditional_csrf_header)],
    )
    async def post_finops_top_up(
        req: FinOpsTopUpRequest,
        request: Request,
        principal: AuthenticatedPrincipal = Depends(
            _require_perm_dep(
                SystemPermission.GOVERN_FINOPS_BUDGET_AND_KILL_SWITCH,
                strict_revocation=True,
            )
        ),
    ) -> JSONResponse:
        enforce_tier1_admin_step_up_or_401(principal, actor_label="ADMIN_CONFIG")
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        closure_service = _resolve_governance_use_case(request.app.state)
        try:
            res = await closure_service.apply_signed_finops_topup(
                tenant_id=principal.tenant_id,
                entra_tid=principal.entra_tid,
                actor_oid=principal.entra_oid,
                actor_display_name=principal.display_name,
                roles_exercised=tuple(sorted(r.value for r in principal.effective_roles)),
                token_uti=principal.token_uti,
                auth_mode=principal.auth_mode.value,
                new_monthly_ceiling_micro_inr=req.new_monthly_ceiling_micro_inr,
                reason=req.reason,
            )
        except LookupError as exc:
            _raise_tenant_lookup_error(exc)
        wal_lsn, wal_headers = await stamp_committed_wal_lsn_headers(
            request, traceparent=traceparent
        )
        return JSONResponse(
            status_code=200,
            headers=wal_headers,
            content={**res, "committed_wal_lsn": wal_lsn},
        )

    @router.post(
        "/quotes/commit-fence",
        response_model=QuoteCommitFenceResponse,
        dependencies=[Depends(require_unconditional_csrf_header)],
    )
    async def post_quote_commit_fence(
        req: QuoteCommitFenceRequest,
        request: Request,
        principal: AuthenticatedPrincipal = Depends(
            require_any_permission(
                SystemPermission.AUTHOR_AND_REVIEW_QUOTATIONS,
                SystemPermission.USE_CATALOG_REFERENCE_AND_MANUAL_SOLVER,
            )
        ),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        closure_service = _resolve_governance_use_case(request.app.state)
        try:
            verdict = await closure_service.evaluate_draft_commit_fence_async(
                tenant_id=principal.tenant_id,
                quote_pinned_activation_seq=req.quote_pinned_activation_seq,
                lines=req.lines,
            )
        except LookupError as exc:
            _raise_tenant_lookup_error(exc)
        except RuntimeError as exc:
            if "QUOTE_PLANE_503_TAMPER_LOCK" in str(exc):
                raise HTTPException(status_code=503, detail=str(exc)) from exc
            raise
        wal_lsn, wal_headers = await stamp_committed_wal_lsn_headers(
            request, traceparent=traceparent
        )
        return JSONResponse(
            status_code=200,
            headers=wal_headers,
            content={
                "export_commit_allowed": verdict.export_commit_allowed,
                "fast_path_seq_matched": verdict.fast_path_seq_matched,
                "blocked_line_numbers": list(verdict.blocked_line_numbers),
                "warning_line_numbers": list(verdict.warning_line_numbers),
                "line_dispositions": [
                    {
                        "line_number": d.line_number,
                        "tag_number": d.tag_number,
                        "action": d.action.value,
                        "badge_code": d.badge_code,
                        "remedy_hint": d.remedy_hint,
                    }
                    for d in verdict.line_dispositions
                ],
                "committed_wal_lsn": wal_lsn,
            },
        )

    @router.post(
        "/retrieval/query",
        response_model=HybridRetrievalQueryResponse,
        dependencies=[Depends(require_unconditional_csrf_header)],
    )
    async def post_hybrid_retrieval_query(
        req: HybridRetrievalQueryRequest,
        request: Request,
        principal: AuthenticatedPrincipal = Depends(
            _require_perm_dep(SystemPermission.USE_CATALOG_REFERENCE_AND_MANUAL_SOLVER)
        ),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        closure_service = _resolve_governance_use_case(request.app.state)
        try:
            candidates = list(
                await closure_service.query_hybrid_retrieval_async(
                    tenant_id=principal.tenant_id,
                    query_text=req.query_text,
                    market_channel_code=req.market_channel_code,
                    top_k=req.top_k,
                )
            )
        except LookupError as exc:
            _raise_tenant_lookup_error(exc)
        except RuntimeError as exc:
            if "QUOTE_PLANE_503_TAMPER_LOCK" in str(exc):
                raise HTTPException(status_code=503, detail=str(exc)) from exc
            raise
        wal_lsn, wal_headers = await stamp_committed_wal_lsn_headers(
            request, traceparent=traceparent
        )
        return JSONResponse(
            status_code=200,
            headers=wal_headers,
            content={"candidates": candidates, "committed_wal_lsn": wal_lsn},
        )

    @router.post(
        "/tenants/onboard",
        response_model=TenantOnboardingResponse,
        status_code=201,
        dependencies=[Depends(require_unconditional_csrf_header)],
    )
    async def post_onboard_tenant(
        req: TenantOnboardingRequest,
        request: Request,
        principal: AuthenticatedPrincipal = Depends(
            _require_perm_dep(
                SystemPermission.MANAGE_FINOPS_AND_TENANT_POLICY,
                strict_revocation=True,
                require_step_up_max_age_seconds=900,
            )
        ),
    ) -> JSONResponse:
        """Zero-synthetic 6-field tenant onboarding bound strictly to verified `principal.tenant_id` & `principal.entra_tid`."""
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        closure_service = _resolve_governance_use_case(request.app.state)
        lenses = [
            MarketChannelLensSpec(
                channel_code=str(ln.channel_code),
                display_label=str(ln.display_label or ln.channel_code),
                allowed_family_codes=frozenset(
                    str(f) for f in (ln.allowed_family_codes or ["*"])
                ),
                excluded_family_codes=frozenset(str(f) for f in ln.excluded_family_codes),
                default_packing_spec_code=str(ln.default_packing_spec_code or "STANDARD"),
                default_inspection_plan_code=str(
                    ln.default_inspection_plan_code or "INTERNAL_QAP"
                ),
                default_warranty_months=int(ln.default_warranty_months),
                default_statutory_regime_codes=tuple(
                    str(s) for s in ln.default_statutory_regime_codes
                ),
                partner_rebrand_prefix_map=tuple(
                    (str(p[0]), str(p[1]))
                    for p in ln.partner_rebrand_prefix_map
                    if len(p) == 2
                ),
                is_default_channel=bool(ln.is_default_channel),
            )
            for ln in req.lenses
        ]
        try:
            res = await closure_service.onboard_tenant_async(
                tenant_id=principal.tenant_id,
                tenant_slug=req.tenant_slug,
                display_name=req.display_name,
                home_jurisdiction_code=req.home_jurisdiction_code,
                default_market_channel_code=req.default_market_channel_code,
                corporate_letterhead_title=req.corporate_letterhead_title,
                lenses_spec=lenses or None,
                actor_oid=principal.entra_oid,
                primary_entra_tid=principal.entra_tid,
            )
        except (ValueError, LookupError) as exc:
            if "TENANT_ALREADY_INITIALIZED" in str(exc):
                raise HTTPException(status_code=409, detail=str(exc)) from exc
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        wal_lsn, wal_headers = await stamp_committed_wal_lsn_headers(
            request, traceparent=traceparent
        )
        return JSONResponse(
            status_code=201,
            headers=wal_headers,
            content={**res, "committed_wal_lsn": wal_lsn},
        )

    @router.post(
        "/policies/upsert",
        response_model=UpsertBandBPolicyResponse,
        dependencies=[Depends(require_unconditional_csrf_header)],
    )
    async def post_upsert_band_b_policy(
        req: UpsertBandBPolicyRequest,
        request: Request,
        principal: AuthenticatedPrincipal = Depends(
            _require_perm_dep(SystemPermission.CURATE_GRAMMAR_PREFERENCES_AND_TEMPLATES)
        ),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        closure_service = _resolve_governance_use_case(request.app.state)
        try:
            res = await closure_service.upsert_band_b_tenant_policy(
                tenant_id=principal.tenant_id,
                policy_domain=req.policy_domain,
                market_profile_scope=req.market_profile_scope,
                policy_payload=req.policy_payload.model_dump(exclude_none=True),
                actor_oid=principal.entra_oid,
                actor_display_name=principal.display_name,
            )
        except LookupError as exc:
            _raise_tenant_lookup_error(exc)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        wal_lsn, wal_headers = await stamp_committed_wal_lsn_headers(
            request, traceparent=traceparent
        )
        return JSONResponse(
            status_code=200,
            headers=wal_headers,
            content={**res, "committed_wal_lsn": wal_lsn},
        )

    @router.post(
        "/skills/upsert",
        response_model=UpsertSkillPlaybookResponse,
        dependencies=[Depends(require_unconditional_csrf_header)],
    )
    async def post_upsert_skill_playbook(
        req: UpsertSkillPlaybookRequest,
        request: Request,
        principal: AuthenticatedPrincipal = Depends(
            _require_perm_dep(SystemPermission.CURATE_GRAMMAR_PREFERENCES_AND_TEMPLATES)
        ),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        closure_service = _resolve_governance_use_case(request.app.state)
        pb = ContractedSkillPlaybook(
            skill_slug=req.skill_slug,
            display_title=req.display_title,
            target_guild_cell=req.target_guild_cell,
            applicable_family_codes=tuple(req.applicable_family_codes),
            stage1_manifest_summary=req.manifest_summary,
            stage2_hoare_sop_markdown=req.hoare_sop_markdown,
            allowed_capability_ports=tuple(req.allowed_capability_ports),
            guaranteed_output_slots=tuple(req.guaranteed_output_slots),
            invoked_child_skill_slugs=tuple(req.invoked_child_skill_slugs),
            max_reasoning_cycles=req.max_reasoning_cycles,
            provenance_anchor_ids=tuple(req.provenance_anchor_ids),
        )
        try:
            res = await closure_service.upsert_scenario_skill_playbook(
                tenant_id=principal.tenant_id,
                playbook=pb,
                actor_oid=principal.entra_oid,
            )
        except LookupError as exc:
            _raise_tenant_lookup_error(exc)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        wal_lsn, wal_headers = await stamp_committed_wal_lsn_headers(
            request, traceparent=traceparent
        )
        return JSONResponse(
            status_code=200,
            headers=wal_headers,
            content={**res, "committed_wal_lsn": wal_lsn},
        )

    @router.post(
        "/formulas/register",
        response_model=RegisterFormulaExpressionResponse,
        dependencies=[Depends(require_unconditional_csrf_header)],
    )
    async def post_register_formula_expression(
        req: RegisterFormulaExpressionRequest,
        request: Request,
        principal: AuthenticatedPrincipal = Depends(
            _require_perm_dep(SystemPermission.CURATE_GRAMMAR_PREFERENCES_AND_TEMPLATES)
        ),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        closure_service = _resolve_governance_use_case(request.app.state)
        try:
            res = await closure_service.register_or_escalate_formula_expression(
                tenant_id=principal.tenant_id,
                family_code=req.family_code,
                formula_code=req.formula_code,
                display_label=req.display_label,
                output_var_key=req.output_var_key,
                output_unit_symbol=req.output_unit_symbol,
                output_si_exponents=req.output_si_exponents,
                variables=[v.model_dump(exclude_none=True) for v in req.variables],
                root_dict=req.root.model_dump(exclude_none=True),
                provenance_anchor_id=req.provenance_anchor_id,
                source_equation_excerpt=req.source_equation_excerpt,
                witness_verified_by_human=req.witness_verified_by_human,
                actor_oid=principal.entra_oid,
            )
        except LookupError as exc:
            _raise_tenant_lookup_error(exc)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        wal_lsn, wal_headers = await stamp_committed_wal_lsn_headers(
            request, traceparent=traceparent
        )
        return JSONResponse(
            status_code=200,
            headers=wal_headers,
            content={**res, "committed_wal_lsn": wal_lsn},
        )

    @router.get("/vertical-packs/bindings", response_model=VerticalPackBindingsResponse)
    async def get_vertical_pack_bindings(
        request: Request,
        principal: AuthenticatedPrincipal = Depends(
            _require_perm_dep(SystemPermission.VIEW_WORKBENCH_AND_INVENTORY)
        ),
        wal_fence: str | None = Depends(resolve_supply_wal_lsn_fence_dep),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        closure_service = _resolve_governance_use_case(request.app.state)
        try:
            pins = await closure_service.list_vertical_pack_bindings_async(
                principal.tenant_id, min_wal_lsn=wal_fence
            )
        except LookupError as exc:
            _raise_tenant_lookup_error(exc)
        return JSONResponse(
            status_code=200,
            headers={"traceparent": traceparent, "Cache-Control": "no-store"},
            content={"bindings": [to_json_safe_dict(p) for p in pins]},
        )

    @router.post(
        "/vertical-packs/bindings",
        response_model=BindVerticalPackDualKeyResponse,
        dependencies=[Depends(require_unconditional_csrf_header)],
    )
    async def post_bind_vertical_pack_dual_key(
        req: BindVerticalPackDualKeyRequest,
        request: Request,
        x_proposer_authorization: str | None = Header(
            default=None, alias="X-Proposer-Authorization"
        ),
        principal: AuthenticatedPrincipal = Depends(
            require_any_permission(
                SystemPermission.CURATE_GRAMMAR_PREFERENCES_AND_TEMPLATES,
                SystemPermission.RATIFY_STATUTORY_CERT_OR_SAFETY_REVOKE,
                strict_revocation=True,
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
        closure_service = _resolve_governance_use_case(request.app.state)
        proposals = await closure_service.list_supply_governance_proposals_async(
            principal,
            limit=200,
        )
        pack_norm = req.pack_code.strip().lower()
        ver_norm = req.pack_version.strip().lower()
        matching_props = [
            p
            for p in proposals
            if p.proposal_kind == SupplyProposalKind.VERTICAL_PACK_BINDING_MUTATION
            and p.status
            in (SupplyProposalStatus.PENDING_PEER, SupplyProposalStatus.COUNTERSIGNED_COMMITTED)
            and (
                p.target_ref.strip().lower()
                in (pack_norm, f"{pack_norm}:{ver_norm}", f"{pack_norm}@{ver_norm}")
                or pack_norm in p.payload_json.lower()
            )
        ]
        if not matching_props:
            raise HTTPException(
                status_code=409,
                detail=(
                    "TWO_TOUCH_GOVERNANCE_PROPOSAL_REQUIRED: Submit a VERTICAL_PACK_BINDING_MUTATION "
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
                detail="CHIRAL_DUAL_CONTROL_VIOLATION: Proposer cannot countersign own vertical pack binding.",
            )
        try:
            pin, pack_wal = await closure_service.bind_vertical_pack_dual_key_async(
                principal,
                secondary_proposer_oid=distinct_prop.proposer_oid,
                pack_code=pack_norm,
                pack_version=req.pack_version.strip(),
                rationale=str(req.rationale).strip()[:400],
            )
        except StepUpReauthRequiredError:
            raise
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except LookupError as exc:
            _raise_tenant_lookup_error(exc)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        wal_lsn, wal_headers = await stamp_committed_wal_lsn_headers(
            request, committed_wal_lsn=pack_wal or None, traceparent=traceparent
        )
        return JSONResponse(
            status_code=200,
            headers=wal_headers,
            content={"binding": to_json_safe_dict(pin), "committed_wal_lsn": wal_lsn},
        )

    @router.post(
        "/emergency-brake",
        response_model=MutateSupplyCompilationBrakeResponse,
        dependencies=[Depends(require_unconditional_csrf_header)],
    )
    async def post_mutate_supply_compilation_brake(
        req: MutateSupplyCompilationBrakeRequest,
        request: Request,
        principal: AuthenticatedPrincipal = Depends(
            require_any_permission(
                SystemPermission.GOVERN_FINOPS_BUDGET_AND_KILL_SWITCH,
                SystemPermission.RATIFY_STATUTORY_CERT_OR_SAFETY_REVOKE,
                strict_revocation=True,
            )
        ),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        if not req.engaged:
            enforce_step_up_freshness_or_401(
                principal, max_auth_age_seconds=900, actor_label="PRIMARY"
            )
        closure_service = _resolve_governance_use_case(request.app.state)
        try:
            engaged_out, brake_wal = await closure_service.mutate_supply_compilation_brake_async(
                principal,
                engaged=req.engaged,
                reason_code=req.reason_code.strip(),
                rationale=str(req.rationale).strip()[:400],
            )
        except StepUpReauthRequiredError:
            raise
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except LookupError as exc:
            _raise_tenant_lookup_error(exc)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        wal_lsn, wal_headers = await stamp_committed_wal_lsn_headers(
            request, committed_wal_lsn=brake_wal or None, traceparent=traceparent
        )
        return JSONResponse(
            status_code=200,
            headers=wal_headers,
            content={"engaged": engaged_out, "committed_wal_lsn": wal_lsn},
        )

    @router.post(
        "/finops/calibrate",
        response_model=CalibrateSupplyFinOpsResponse,
        dependencies=[Depends(require_unconditional_csrf_header)],
    )
    async def post_calibrate_supply_finops(
        req: CalibrateSupplyFinOpsRequest,
        request: Request,
        principal: AuthenticatedPrincipal = Depends(
            _require_perm_dep(
                SystemPermission.GOVERN_FINOPS_BUDGET_AND_KILL_SWITCH,
                strict_revocation=True,
            )
        ),
    ) -> JSONResponse:
        enforce_tier1_admin_step_up_or_401(principal, actor_label="ADMIN_CONFIG")
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        closure_service = _resolve_governance_use_case(request.app.state)
        try:
            receipt_dto, cal_wal = await closure_service.sync_and_calibrate_finops_retail_rates_async(
                principal,
                billing_period_yyyymm=req.billing_period_yyyymm.strip(),
                retail_payload_override=req.retail_payload_override,
                cost_management_billed_total_inr=req.cost_management_billed_total_inr,
                next_version_number=req.next_version_number,
            )
        except StepUpReauthRequiredError:
            raise
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except LookupError as exc:
            _raise_tenant_lookup_error(exc)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        wal_lsn, wal_headers = await stamp_committed_wal_lsn_headers(
            request, committed_wal_lsn=cal_wal or None, traceparent=traceparent
        )
        return JSONResponse(
            status_code=200,
            headers=wal_headers,
            content={"receipt": to_json_safe_dict(receipt_dto), "committed_wal_lsn": wal_lsn},
        )

    root_router.include_router(router)
    return root_router


build_supply_closure_router = build_tenant_governance_router

__all__ = [
    "BindVerticalPackDualKeyRequest",
    "CalibrateSupplyFinOpsRequest",
    "FinOpsBatchEstimateRequest",
    "FinOpsTopUpRequest",
    "HybridRetrievalQueryRequest",
    "KeyringTransitionRequest",
    "MutateSupplyCompilationBrakeRequest",
    "QuoteCommitFenceRequest",
    "RegisterFormulaExpressionRequest",
    "TenantOnboardingRequest",
    "UpsertBandBPolicyRequest",
    "UpsertSkillPlaybookRequest",
    "WarmRollbackRequest",
    "build_supply_closure_router",
    "build_tenant_governance_router",
]

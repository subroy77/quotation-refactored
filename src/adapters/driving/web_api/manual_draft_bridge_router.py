"""Dedicated Cross-Plane Manual-Draft Bridge FastAPI Router (`PRE-ARB-S5-01`, `3` Ops: `1G / 2P`).

Relocates the `3` `/api/v1/quotes/*` manual-draft bridge routes out of `catalog_studio_router.py`
so `catalog_studio_router.py` mounts strictly at `/api/v1/supply` (`INV-SR-06D`) while Demand's
`quotation_rfq_router.py` (`20`) + `demand_governance_router.py` (`10`) stay `100%` untouched (`D-06`).
"""

from __future__ import annotations

from collections.abc import Callable
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse

from src.adapters.driving.web_api.supply_wire_contracts import (
    CreateManualDraftFromReferenceRequest,
    CreateManualDraftFromReferenceResponse,
    OverrideAndSettleQuoteRequest,
    OverrideAndSettleQuoteResponse,
    QuoteDraftsListResponse,
    require_unconditional_csrf_header,
    resolve_supply_wal_lsn_fence_dep,
    stamp_committed_wal_lsn_headers,
    to_json_safe_dict,
    to_json_safe_list,
)
from src.core.ports.driving.epoch_governance_driving_ports import CatalogStudioUseCasePort
from src.core.shared_kernel.identity_and_governance import (
    AuthenticatedPrincipal,
    PrincipalKind,
    SystemPermission,
)
from src.core.shared_kernel.telemetry_context import parse_or_mint_w3c_trace_ids
from src.core.shared_kernel.wall1_commercial_scrubber import assert_wall1_commercial_free


def _resolve_studio_driving_port(app_state: object) -> CatalogStudioUseCasePort:
    try:
        svc = app_state.catalog_studio_use_case  # type: ignore[attr-defined]
    except AttributeError:
        try:
            svc = app_state.supply_studio_service  # type: ignore[attr-defined]
        except AttributeError:
            svc = None
    if svc is None:
        raise HTTPException(
            status_code=503,
            detail="Catalog Studio driving port is not initialized on gateway runtime.",
        )
    return svc  # type: ignore[return-value]


def build_manual_draft_bridge_router(
    *,
    get_authenticated_principal: Callable[..., object],
    require_permission: Callable[[SystemPermission], Callable[..., object]],
) -> APIRouter:
    """Constructs the dedicated 3-op `/api/v1/quotes/*` Manual-Draft Bridge router."""
    _ = get_authenticated_principal
    router = APIRouter(prefix="/api/v1/quotes", tags=["manual-draft-bridge"])

    @router.post(
        "/manual-draft-from-reference",
        status_code=201,
        response_model=CreateManualDraftFromReferenceResponse,
        dependencies=[Depends(require_unconditional_csrf_header)],
    )
    async def post_create_manual_draft_from_reference_endpoint(
        req: CreateManualDraftFromReferenceRequest,
        request: Request,
        principal: AuthenticatedPrincipal = Depends(
            require_permission(SystemPermission.AUTHOR_AND_REVIEW_QUOTATIONS)
        ),
    ) -> JSONResponse:
        if principal.principal_kind is PrincipalKind.APP_ONLY_DAEMON:
            raise HTTPException(
                status_code=403,
                detail="DAEMON_FORBIDDEN_ON_MANUAL_DRAFT_ROUTE",
            )
        assert_wall1_commercial_free(str(req.root_enquiry_id or ""), field_name="root_enquiry_id")
        assert_wall1_commercial_free(str(req.line_items), field_name="line_items")
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        svc = _resolve_studio_driving_port(request.app.state)
        try:
            draft = await svc.create_manual_draft_from_reference_cart(
                tenant_id=principal.tenant_id,
                engineer_entra_oid=principal.entra_oid,
                root_enquiry_id=req.root_enquiry_id,
                line_items=req.line_items,
                market_channel_code=req.market_channel_code,
                consultant_profile_id=req.consultant_profile_id,
                buyer_account_profile_id=req.buyer_account_profile_id,
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        lsn, hdrs = await stamp_committed_wal_lsn_headers(request, traceparent=traceparent)
        return JSONResponse(
            status_code=201,
            headers=hdrs,
            content={"draft": to_json_safe_dict(draft), "committed_wal_lsn": lsn},
        )

    @router.get(
        "/drafts",
        response_model=QuoteDraftsListResponse,
    )
    async def get_quote_drafts_endpoint(
        request: Request,
        min_wal_lsn: str | None = Depends(resolve_supply_wal_lsn_fence_dep),
        principal: AuthenticatedPrincipal = Depends(
            require_permission(SystemPermission.VIEW_WORKBENCH_AND_INVENTORY)
        ),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        svc = _resolve_studio_driving_port(request.app.state)
        mask_commercial = not principal.has_permission(
            SystemPermission.AUTHOR_AND_REVIEW_QUOTATIONS
        )
        # Fall back only when the fenced method does not exist. An AttributeError raised
        # inside it is a real failure and must not silently drop the read-your-writes fence.
        list_fenced = getattr(svc, "list_quote_drafts_async", None)
        if callable(list_fenced):
            drafts = await list_fenced(
                principal.tenant_id,
                mask_commercial_overrides=mask_commercial,
                min_wal_lsn=min_wal_lsn,
            )
        else:
            drafts = await svc.list_quote_drafts(
                principal.tenant_id,
                mask_commercial_overrides=mask_commercial,
            )
        return JSONResponse(
            status_code=200,
            headers={"traceparent": traceparent, "Cache-Control": "no-store"},
            content={
                "drafts": to_json_safe_list(drafts),
                "commercial_overrides_masked": mask_commercial,
            },
        )

    @router.post(
        "/drafts/{draft_quote_id}/override-and-settle",
        response_model=OverrideAndSettleQuoteResponse,
        dependencies=[Depends(require_unconditional_csrf_header)],
    )
    async def post_override_and_settle_quote_endpoint(
        draft_quote_id: UUID,
        req: OverrideAndSettleQuoteRequest,
        request: Request,
        principal: AuthenticatedPrincipal = Depends(
            require_permission(SystemPermission.AUTHOR_AND_REVIEW_QUOTATIONS)
        ),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        svc = _resolve_studio_driving_port(request.app.state)
        payload: dict[str, object] = dict(req.override_payload or {})
        if req.reason_chip is not None:
            payload["reason_chip"] = req.reason_chip
        if req.family_code is not None:
            payload["family_code"] = req.family_code
        if req.override_summary is not None:
            payload["override_summary"] = req.override_summary
        if req.target_promotion_scope is not None:
            payload["target_promotion_scope"] = req.target_promotion_scope
        if req.partner_code is not None:
            payload["partner_code"] = req.partner_code
        payload["target_stage"] = req.target_stage
        try:
            res = await svc.record_quote_override_and_settle_stage(
                tenant_id=principal.tenant_id,
                draft_quote_id=draft_quote_id,
                engineer_entra_oid=principal.entra_oid,
                override_payload=payload,
                target_stage=req.target_stage,
            )
        except (KeyError, ValueError) as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        lsn, hdrs = await stamp_committed_wal_lsn_headers(request, traceparent=traceparent)
        res_dict = to_json_safe_dict(res)
        res_dict["committed_wal_lsn"] = lsn
        return JSONResponse(status_code=200, headers=hdrs, content=res_dict)

    return router


__all__ = ["build_manual_draft_bridge_router"]

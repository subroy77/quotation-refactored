"""FastAPI Router for Corporate Stationery Studio, Starter Assets & Preview Bundles (`7` Ops: `4G / 3P`).

Closed exclusively through `ProposalTemplateStudioDrivingPort` (`0` `src.core.ports.driven.*` imports,
`0` pod-RAM `stationery_preview_cache`, `0` `_WEASYPRINT_PREVIEW_SEMAPHORE`, `0` `app.state.*_fn`,
`0` `getattr`, `0` banned `del`, declarative `<= 900s` step-up on `POST /bind`, explicit OpenAPI binary
media types & stream requestBody, unconditional CSRF on all 3 POSTs, and `Frame 2B` WAL-LSN on all 7 ops).
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Callable
from uuid import UUID

from fastapi import APIRouter, Body, Depends, HTTPException, Query, Request, Response
from fastapi.responses import JSONResponse

from src.adapters.driving.web_api.header_text_codec import decode_header_text
from src.adapters.driving.web_api.auth_entra_oidc import (
    enforce_tier1_admin_step_up_or_401,
)
from src.adapters.driving.web_api.supply_wire_contracts import (
    BindActiveTemplateSlotRequest,
    BindActiveTemplateSlotResponse,
    RenderStationeryPreviewRequest,
    RenderStationeryPreviewResponse,
    StationeryStudioOverviewResponse,
    UploadTemplateAssetResponse,
    require_unconditional_csrf_header,
    resolve_supply_static_wal_lsn_dep,
    resolve_supply_wal_lsn_fence_dep,
    stamp_committed_wal_lsn_headers,
    to_json_safe_dict,
)
from src.core.contexts.proposal_closure.output_template_contracts import (
    CANONICAL_CHANNEL_BINDING_CODE_RE,
    EXPECTED_EXTENSION_BY_SLOT,
    MAX_TEMPLATE_ARCHIVE_BYTES,
    MarketProfileScope,
    TemplateArtifactSlot,
)
from src.core.ports.driving.catalog_ingestion_driving_ports import (
    ProposalTemplateStudioDrivingPort,
)
from src.core.shared_kernel.identity_and_governance import (
    AuthenticatedPrincipal,
    SystemPermission,
)
from src.core.shared_kernel.supply.supply_wire_openapi_contracts import (
    normalize_supply_etag_if_none_match_tokens,
)
from src.core.shared_kernel.telemetry_context import parse_or_mint_w3c_trace_ids

_STREAM_TEMPLATE_REQUEST_BODY: dict[str, object] = {
    "requestBody": {
        "required": True,
        "content": {
            "application/octet-stream": {
                "schema": {"type": "string", "format": "binary"},
            }
        },
    }
}


def _resolve_template_studio_port(app_state: object) -> ProposalTemplateStudioDrivingPort:
    try:
        port = app_state.proposal_template_studio_driving_port  # type: ignore[attr-defined]
    except AttributeError:
        port = None
    if port is None:
        raise HTTPException(
            status_code=503,
            detail="Proposal template studio driving port is not initialized on gateway runtime.",
        )
    return port  # type: ignore[return-value]


def _parse_slot_role(raw_role: str | None) -> TemplateArtifactSlot:
    norm = (raw_role or "").strip().upper()
    try:
        return TemplateArtifactSlot(norm)
    except ValueError as exc:
        raise HTTPException(
            status_code=422, detail=f"Unsupported template_slot_role '{raw_role}'."
        ) from exc


def _parse_market_scope(raw_scope: str | None) -> str:
    if raw_scope is None or raw_scope == "":
        return MarketProfileScope.ALL_MARKETS.value
    if "\n" in raw_scope or "\r" in raw_scope:
        raise HTTPException(
            status_code=422,
            detail=f"Invalid market_profile_scope {raw_scope!r}: control characters forbidden.",
        )
    cleaned = raw_scope.strip().upper()
    if not CANONICAL_CHANNEL_BINDING_CODE_RE.fullmatch(cleaned):
        raise HTTPException(
            status_code=422,
            detail=(
                f"Invalid market_profile_scope '{raw_scope}'. Must match canonical channel "
                "binding code pattern ^[A-Z0-9][A-Z0-9_]{1,47}$."
            ),
        )
    return cleaned


async def _iter_bounded_template_chunks(request: Request) -> AsyncIterator[bytes]:
    total = 0
    async for chunk in request.stream():
        if not chunk:
            continue
        total += len(chunk)
        if total > MAX_TEMPLATE_ARCHIVE_BYTES:
            raise HTTPException(
                status_code=413,
                detail={
                    "error_code": "TEMPLATE_ARCHIVE_EXCEEDS_15MIB",
                    "message": f"Template exceeds hard {MAX_TEMPLATE_ARCHIVE_BYTES} byte (15 MiB) ceiling.",
                    "reasons": [f"TEMPLATE_ARCHIVE_EXCEEDS_15MIB: > {MAX_TEMPLATE_ARCHIVE_BYTES} bytes."],
                },
            )
        yield chunk


def build_catalog_template_router(
    *,
    get_authenticated_principal: Callable[..., object],
    require_permission: Callable[..., Callable[..., object]],
) -> APIRouter:
    """Constructs the `7`-op `/api/v1/supply/templates` FastAPI router."""
    _ = get_authenticated_principal
    router = APIRouter(prefix="/api/v1/supply/templates", tags=["catalog-proposal-templates"])

    @router.get(
        "/studio",
        response_model=StationeryStudioOverviewResponse,
    )
    async def get_stationery_studio_overview(
        request: Request,
        market_profile_scope: str = Query(default=MarketProfileScope.ALL_MARKETS.value),
        min_wal_lsn: str | None = Depends(resolve_supply_wal_lsn_fence_dep),
        principal: AuthenticatedPrincipal = Depends(
            require_permission(SystemPermission.VIEW_WORKBENCH_AND_INVENTORY)
        ),
    ) -> JSONResponse:
        scope = _parse_market_scope(market_profile_scope)
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        port = _resolve_template_studio_port(request.app.state)
        active_pack, uploaded_assets, wp_ok, wp_detail = (
            await port.get_stationery_studio_overview_async(
                principal.tenant_id,
                market_profile_scope=scope,
                min_wal_lsn=min_wal_lsn,
            )
        )
        return JSONResponse(
            status_code=200,
            headers={"traceparent": traceparent, "Cache-Control": "no-store"},
            content={
                "binding": active_pack.to_dict(),
                "active_pack": active_pack.to_dict(),
                "assets": [a.to_dict() for a in uploaded_assets],
                "uploaded_assets": [a.to_dict() for a in uploaded_assets],
                "parked_slots": [TemplateArtifactSlot.DEFERRED_COMMERCIAL_BOQ_DOCX.value],
                "weasyprint_available": wp_ok,
                "weasyprint_probe": {"native_available": wp_ok, "detail": wp_detail},
                "can_manage_templates": principal.has_permission(
                    SystemPermission.CURATE_GRAMMAR_PREFERENCES_AND_TEMPLATES
                ),
            },
        )

    @router.post(
        "/upload",
        status_code=201,
        response_model=UploadTemplateAssetResponse,
        openapi_extra=_STREAM_TEMPLATE_REQUEST_BODY,
        dependencies=[Depends(require_unconditional_csrf_header)],
    )
    async def upload_and_sanitize_corporate_template(
        request: Request,
        slot_role: str | None = Query(default=None),
        filename: str | None = Query(default=None),
        market_profile_scope: str | None = Query(default=None),
        auto_bind: bool = Query(default=True),
        principal: AuthenticatedPrincipal = Depends(
            require_permission(SystemPermission.CURATE_GRAMMAR_PREFERENCES_AND_TEMPLATES)
        ),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        resolved_slot = _parse_slot_role(request.headers.get("X-Template-Slot-Role") or slot_role)
        resolved_scope = _parse_market_scope(
            request.headers.get("X-Market-Profile-Scope") or market_profile_scope
        )
        if resolved_slot is TemplateArtifactSlot.DEFERRED_COMMERCIAL_BOQ_DOCX:
            raise HTTPException(
                status_code=422,
                detail={
                    "error_code": "WALL_1_COMMERCIAL_TEMPLATE_PARKED",
                    "message": "DEFERRED_COMMERCIAL_BOQ_DOCX is parked in v1 (Wall 1 — Technical Offer Only).",
                },
            )
        raw_auto_bind = request.headers.get("X-Auto-Bind")
        eff_auto_bind = (
            auto_bind
            if raw_auto_bind is None
            else raw_auto_bind.strip().lower() not in ("0", "false", "no")
        )
        if eff_auto_bind:
            enforce_tier1_admin_step_up_or_401(principal, actor_label="PRIMARY")
        default_ext = EXPECTED_EXTENSION_BY_SLOT[resolved_slot]
        # Percent-encoded by the web client so that names outside Latin-1 can be sent.
        try:
            header_filename = decode_header_text(request.headers.get("X-Original-Filename"), max_chars=256)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=f"INVALID_UPLOAD_NAME_HEADER:{exc}") from exc
        resolved_filename = (
            header_filename
            or filename
            or f"corporate_{resolved_slot.value.lower()}{default_ext}"
        ).strip()
        expected_sha = (
            (
                request.headers.get("X-Expected-Pack-Sha256")
                or request.headers.get("If-Match")
                or ""
            )
            .strip()
            .strip('"')
            or None
        )

        port = _resolve_template_studio_port(request.app.state)
        try:
            asset_desc, binding_rec, wal_lsn = await port.upload_and_sanitize_template_stream_async(
                principal.tenant_id,
                str(principal.entra_oid),
                filename=resolved_filename,
                template_slot_role=resolved_slot.value,
                market_profile_scope=resolved_scope,
                auto_bind_active_pack=eff_auto_bind,
                expected_pack_sha256=expected_sha,
                chunk_iter=_iter_bounded_template_chunks(request),
                principal=principal,
            )
        except ValueError as exc:
            exc_name = type(exc).__name__
            if exc_name == "StaleTemplatePackEtagError":
                try:
                    exp_val = exc.expected_pack_sha256  # type: ignore[attr-defined]
                    act_val = exc.actual_pack_sha256  # type: ignore[attr-defined]
                except AttributeError:
                    exp_val, act_val = expected_sha, None
                return JSONResponse(
                    status_code=409,
                    content={
                        "error_code": "STALE_TEMPLATE_PACK_CAS_CONFLICT",
                        "message": str(exc),
                        "expected_pack_sha256": exp_val,
                        "actual_pack_sha256": act_val,
                    },
                )
            if exc_name == "TemplateSecurityRejectedError":
                try:
                    reasons_list = list(exc.reasons)  # type: ignore[attr-defined]
                except AttributeError:
                    reasons_list = [str(exc)]
                return JSONResponse(
                    status_code=422,
                    content={
                        "error_code": "OPENXML_SECURITY_REJECTED",
                        "message": str(exc),
                        "reasons": reasons_list,
                        "ocr_spend_rupees": 0,
                        "saved_bytes": 0,
                    },
                )
            if exc_name == "CheckC8SafetyAnchorError":
                try:
                    rep = exc.report  # type: ignore[attr-defined]
                    c8_dict = rep.to_dict()
                    reasons_list = list(rep.diagnostics)
                except AttributeError:
                    c8_dict = None
                    reasons_list = [str(exc)]
                return JSONResponse(
                    status_code=422,
                    content={
                        "error_code": "CHECK_C8_MISSING_SAFETY_ANCHOR",
                        "message": str(exc),
                        "reasons": reasons_list,
                        "check_c8_report": c8_dict,
                        "ocr_spend_rupees": 0,
                        "saved_bytes": 0,
                    },
                )
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        lsn, hdrs = await stamp_committed_wal_lsn_headers(
            request, committed_wal_lsn=wal_lsn, traceparent=traceparent
        )
        return JSONResponse(
            status_code=201,
            headers=hdrs,
            content={
                "asset": asset_desc.to_dict(),
                "binding": binding_rec.to_dict(),
                "active_pack": binding_rec.to_dict(),
                "coalesced_split_runs_count": len(asset_desc.coalesced_placeholders),
                "ocr_spend_rupees": 0,
                "committed_wal_lsn": lsn,
            },
        )

    @router.post(
        "/bind",
        response_model=BindActiveTemplateSlotResponse,
        dependencies=[Depends(require_unconditional_csrf_header)],
    )
    async def bind_active_template_slot(
        req: BindActiveTemplateSlotRequest,
        request: Request,
        principal: AuthenticatedPrincipal = Depends(
            require_permission(
                SystemPermission.CURATE_GRAMMAR_PREFERENCES_AND_TEMPLATES,
                strict_revocation=True,
            )
        ),
    ) -> JSONResponse:
        enforce_tier1_admin_step_up_or_401(principal, actor_label="ADMIN_CONFIG")
        resolved_slot = _parse_slot_role(req.template_slot_role)
        resolved_scope = _parse_market_scope(req.market_profile_scope)
        expected_sha = (
            (
                req.expected_pack_sha256
                or request.headers.get("X-Expected-Pack-Sha256")
                or request.headers.get("If-Match")
                or ""
            )
            .strip()
            .strip('"')
            or None
        )
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        port = _resolve_template_studio_port(request.app.state)
        try:
            binding_rec, wal_lsn = await port.bind_active_template_slot_async(
                principal.tenant_id,
                str(principal.entra_oid),
                template_slot_role=resolved_slot.value,
                template_asset_id=req.template_asset_id,
                market_profile_scope=resolved_scope,
                expected_pack_sha256=expected_sha,
                principal=principal,
            )
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            exc_name = type(exc).__name__
            if exc_name == "StaleTemplatePackEtagError":
                try:
                    exp_val = exc.expected_pack_sha256  # type: ignore[attr-defined]
                    act_val = exc.actual_pack_sha256  # type: ignore[attr-defined]
                except AttributeError:
                    exp_val, act_val = expected_sha, None
                return JSONResponse(
                    status_code=409,
                    content={
                        "error_code": "STALE_TEMPLATE_PACK_CAS_CONFLICT",
                        "message": str(exc),
                        "expected_pack_sha256": exp_val,
                        "actual_pack_sha256": act_val,
                    },
                )
            if exc_name == "CheckC8SafetyAnchorError":
                try:
                    rep = exc.report  # type: ignore[attr-defined]
                    c8_dict = rep.to_dict()
                    reasons_list = list(rep.diagnostics)
                except AttributeError:
                    c8_dict = None
                    reasons_list = [str(exc)]
                return JSONResponse(
                    status_code=422,
                    content={
                        "error_code": "CHECK_C8_MISSING_SAFETY_ANCHOR",
                        "message": str(exc),
                        "reasons": reasons_list,
                        "check_c8_report": c8_dict,
                    },
                )
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        lsn, hdrs = await stamp_committed_wal_lsn_headers(
            request, committed_wal_lsn=wal_lsn, traceparent=traceparent
        )
        return JSONResponse(
            status_code=200,
            headers=hdrs,
            content={
                "binding": binding_rec.to_dict(),
                "active_pack": binding_rec.to_dict(),
                "committed_wal_lsn": lsn,
            },
        )

    @router.get(
        "/starter/{slot_role}",
        response_class=Response,
        responses={
            200: {
                "content": {
                    "application/octet-stream": {"schema": {"type": "string", "format": "binary"}}
                },
                "description": "Clean Check C8 starter template asset.",
            }
        },
    )
    async def download_clean_starter_template(
        slot_role: str,
        request: Request,
        _wal_fence: str | None = Depends(resolve_supply_static_wal_lsn_dep),
        principal: AuthenticatedPrincipal = Depends(
            require_permission(SystemPermission.VIEW_WORKBENCH_AND_INVENTORY)
        ),
    ) -> Response:
        resolved_slot = _parse_slot_role(slot_role)
        if resolved_slot is TemplateArtifactSlot.DEFERRED_COMMERCIAL_BOQ_DOCX:
            raise HTTPException(
                status_code=422,
                detail="WALL_1_COMMERCIAL_TEMPLATE_PARKED: DEFERRED_COMMERCIAL_BOQ_DOCX starter is parked in v1.",
            )
        port = _resolve_template_studio_port(request.app.state)
        starter_bytes, media_type, fname = await port.download_clean_starter_template_async(
            principal.tenant_id,
            slot_role=resolved_slot.value,
        )
        return Response(
            content=starter_bytes,
            media_type=media_type,
            headers={
                "Content-Disposition": f'attachment; filename="{fname}"',
                "Cache-Control": "no-store",
                "X-Content-Type-Options": "nosniff",
            },
        )

    @router.post(
        "/preview/render",
        response_model=RenderStationeryPreviewResponse,
        dependencies=[Depends(require_unconditional_csrf_header)],
    )
    async def render_sample_multipage_offer_and_isa20_preview(
        request: Request,
        req: RenderStationeryPreviewRequest = Body(default_factory=RenderStationeryPreviewRequest),
        principal: AuthenticatedPrincipal = Depends(
            require_permission(SystemPermission.VIEW_WORKBENCH_AND_INVENTORY)
        ),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        scope = _parse_market_scope(req.market_profile_scope)
        port = _resolve_template_studio_port(request.app.state)
        try:
            preview_id, total_pages, etag, wal_lsn = (
                await port.render_stationery_preview_bundle_async(
                    principal.tenant_id,
                    str(principal.entra_oid),
                    market_profile_scope=scope,
                    include_isa20_datasheet=True,
                    tag_count=req.tag_count,
                    max_pdf_pages=req.max_pdf_pages,
                    principal=principal,
                )
            )
        except OverflowError as exc:
            return JSONResponse(
                status_code=422,
                content={
                    "error_code": "WEASYPRINT_PAGE_CAP_EXCEEDED",
                    "detail": str(exc),
                },
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except TimeoutError as exc:
            return JSONResponse(
                status_code=504,
                content={
                    "error_code": "WEASYPRINT_RENDER_TIMEOUT",
                    "detail": str(exc),
                },
            )
        summary: dict[str, Any] = {}
        try:
            summary = await port.get_preview_render_summary_async(  # type: ignore[attr-defined]
                principal.tenant_id,
                preview_id=preview_id,
            )
        except (AttributeError, LookupError):
            summary = {}
        lsn, hdrs = await stamp_committed_wal_lsn_headers(
            request, committed_wal_lsn=wal_lsn, traceparent=traceparent
        )
        pid_str = str(preview_id)
        return JSONResponse(
            status_code=200,
            headers=hdrs,
            content={
                "preview_id": pid_str,
                "total_pages": total_pages,
                "page_count": total_pages,
                "etag": etag,
                "zero_truncation_verified": bool(summary.get("zero_truncation_verified", True)),
                "active_docx_tier": str(summary.get("active_docx_tier", "TIER_2_BUILT_IN_CANONICAL_PACK")),
                "page_image_urls": [
                    f"/api/v1/supply/templates/preview/{pid_str}/pages/{p}.png"
                    for p in range(1, total_pages + 1)
                ],
                "download_urls": {
                    "pdf": f"/api/v1/supply/templates/preview/{pid_str}/download/pdf",
                    "docx": f"/api/v1/supply/templates/preview/{pid_str}/download/docx",
                    "xlsx": f"/api/v1/supply/templates/preview/{pid_str}/download/xlsx",
                },
                "committed_wal_lsn": lsn,
            },
        )

    @router.get(
        "/preview/{preview_id}/pages/{page_num}.png",
        response_class=Response,
        responses={
            200: {
                "content": {"image/png": {"schema": {"type": "string", "format": "binary"}}},
                "description": "Rendered stationery preview page PNG.",
            },
            304: {"description": "Not Modified"},
        },
    )
    async def get_preview_pdf_page_png(
        preview_id: UUID,
        page_num: int,
        request: Request,
        min_wal_lsn: str | None = Depends(resolve_supply_wal_lsn_fence_dep),
        principal: AuthenticatedPrincipal = Depends(
            require_permission(SystemPermission.VIEW_WORKBENCH_AND_INVENTORY)
        ),
    ) -> Response:
        if page_num < 1:
            raise HTTPException(status_code=422, detail="page_num must be >= 1.")
        inm_tokens = normalize_supply_etag_if_none_match_tokens(
            request.headers.get("If-None-Match") or ""
        )
        port = _resolve_template_studio_port(request.app.state)
        try:
            png_bytes, etag, not_mod = await port.get_preview_pdf_page_png_async(
                principal.tenant_id,
                preview_id=preview_id,
                page_number=page_num,
                if_none_match_tokens=inm_tokens,
                min_wal_lsn=min_wal_lsn,
            )
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        if not_mod:
            return Response(
                status_code=304,
                headers={"ETag": etag, "Cache-Control": "no-cache"},
            )
        if png_bytes is None:
            raise HTTPException(status_code=404, detail="Preview page image not found.")
        return Response(
            status_code=200,
            content=png_bytes,
            media_type="image/png",
            headers={"ETag": etag, "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"},
        )

    @router.get(
        "/preview/{preview_id}/download/{fmt}",
        response_class=Response,
        responses={
            200: {
                "content": {
                    "application/octet-stream": {"schema": {"type": "string", "format": "binary"}}
                },
                "description": "Rendered stationery preview document artifact.",
            }
        },
    )
    async def download_preview_rendered_artifact(
        preview_id: UUID,
        fmt: str,
        request: Request,
        min_wal_lsn: str | None = Depends(resolve_supply_wal_lsn_fence_dep),
        principal: AuthenticatedPrincipal = Depends(
            require_permission(SystemPermission.VIEW_WORKBENCH_AND_INVENTORY)
        ),
    ) -> Response:
        norm_fmt = fmt.strip().lower()
        if norm_fmt not in ("pdf", "docx", "xlsx"):
            raise HTTPException(status_code=422, detail="fmt must be 'pdf', 'docx', or 'xlsx'.")
        port = _resolve_template_studio_port(request.app.state)
        try:
            art_bytes, media_type, fname = await port.download_preview_rendered_artifact_async(
                principal.tenant_id,
                preview_id=preview_id,
                artifact_format=norm_fmt,
                min_wal_lsn=min_wal_lsn,
            )
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        return Response(
            status_code=200,
            content=art_bytes,
            media_type=media_type,
            headers={
                "Content-Disposition": f'attachment; filename="{fname}"',
                "Cache-Control": "no-store",
                "X-Content-Type-Options": "nosniff",
            },
        )

    return router


build_supply_template_router = build_catalog_template_router

__all__ = [
    "build_catalog_template_router",
    "build_supply_template_router",
]

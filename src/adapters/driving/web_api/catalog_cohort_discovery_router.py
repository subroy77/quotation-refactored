"""FastAPI Router for Cohort Barrier Ratification, Outbox & External Source Discovery (`10` Ops: `3G / 7P`).

Closed exclusively through `CohortAndDiscoveryDrivingPort` (`0` `src.core.ports.driven.*` imports,
`0` `pg_pool`, `0` `app.state.*_fn`, `0` `getattr`, `0` `_maybe_await`, `0` bare-principal POSTs,
`except StepUpReauthRequiredError: raise` before `PermissionError`, `If-None-Match -> 304` on
`/cohort/barrier-status`, unconditional CSRF on all 7 POSTs, and `Frame 2B` WAL-LSN across all 10 ops).
"""

from __future__ import annotations

from collections.abc import Callable
from uuid import UUID

from fastapi import APIRouter, Body, Depends, HTTPException, Query, Request, Response
from fastapi.responses import JSONResponse

from src.adapters.driving.web_api.auth_entra_oidc import build_require_any_permission
from src.core.ports.driving.catalog_ingestion_driving_ports import (
    CatalogIngestionAndOpticalDrivingPort,
    CohortAndDiscoveryDrivingPort,
)
from src.core.shared_kernel.identity_and_governance import (
    AuthenticatedPrincipal,
    StepUpReauthRequiredError,
    SystemPermission,
)
from src.core.shared_kernel.supply.supply_wire_openapi_contracts import (
    normalize_supply_etag_if_none_match_tokens,
)
from src.adapters.driving.web_api.supply_wire_contracts import (
    AdmitDiscoveredCandidatesRequest,
    AdmitDiscoveredCandidatesResponse,
    CohortBarrierStatusResponse,
    DiscoveryTrayResponse,
    DismissDiscoveredCandidateRequest,
    DismissDiscoveredCandidateResponse,
    ExcludeRejectedJobRequest,
    ExcludeRejectedJobResponse,
    PollDiscoveryConnectorsRequest,
    PollDiscoveryConnectorsResponse,
    RatifyCohortBarrierRequest,
    RatifyCohortBarrierResponse,
    SupplyOutboxSummaryResponse,
    UpsertDiscoveryConnectorRequest,
    UpsertDiscoveryConnectorResponse,
    require_unconditional_csrf_header,
    resolve_supply_wal_lsn_fence_dep,
    stamp_committed_wal_lsn_headers,
    to_json_safe_dict,
    to_json_safe_list,
)
from src.core.shared_kernel.telemetry_context import parse_or_mint_w3c_trace_ids

DEFAULT_DROP_ZONE_LOCATOR: str = "blob://supply-airlock-dropzone"


def _resolve_cohort_discovery_port(app_state: object) -> CohortAndDiscoveryDrivingPort:
    try:
        port = app_state.cohort_discovery_driving_port  # type: ignore[attr-defined]
    except AttributeError:
        port = None
    if port is None:
        raise HTTPException(
            status_code=503,
            detail="Cohort and discovery driving port is not initialized on gateway runtime.",
        )
    return port  # type: ignore[return-value]


def _resolve_upload_driving_port(
    app_state: object,
) -> CatalogIngestionAndOpticalDrivingPort | None:
    try:
        return app_state.catalog_ingestion_driving_port  # type: ignore[attr-defined,return-value]
    except AttributeError:
        return None


def build_catalog_cohort_discovery_router(
    *,
    get_authenticated_principal: Callable[..., object],
    require_permission: Callable[[SystemPermission], Callable[..., object]],
) -> APIRouter:
    """Constructs the `10`-op `/api/v1/supply` Cohort Barrier, Outbox & Discovery FastAPI router."""
    require_any_permission = build_require_any_permission(get_authenticated_principal)
    router = APIRouter(prefix="/api/v1/supply", tags=["catalog-cohort-discovery"])

    def _discovery_operator_perm() -> object:
        return require_any_permission(
            SystemPermission.UPLOAD_SUPPLY_SOURCE,
            SystemPermission.RATIFY_STATUTORY_CERT_OR_SAFETY_REVOKE,
            strict_revocation=True,
        )

    @router.get(
        "/cohort/barrier-status",
        response_model=CohortBarrierStatusResponse,
        responses={304: {"description": "Not Modified"}},
    )
    async def get_cohort_barrier_status(
        request: Request,
        batch_id: UUID | None = Query(default=None),
        min_wal_lsn: str | None = Depends(resolve_supply_wal_lsn_fence_dep),
        principal: AuthenticatedPrincipal = Depends(
            require_permission(SystemPermission.VIEW_WORKBENCH_AND_INVENTORY)
        ),
    ) -> Response:
        inm_tokens = normalize_supply_etag_if_none_match_tokens(
            request.headers.get("If-None-Match") or ""
        )
        port = _resolve_cohort_discovery_port(request.app.state)
        try:
            snap, etag, not_mod = await port.get_cohort_barrier_status_async(
                principal.tenant_id,
                batch_id=batch_id,
                if_none_match_tokens=inm_tokens,
                min_wal_lsn=min_wal_lsn,
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        if snap is None and not not_mod:
            raise HTTPException(status_code=404, detail="Cohort barrier status not found.")
        eff_etag = etag or (snap.cohort_etag if snap is not None else "")
        if not_mod:
            return Response(
                status_code=304,
                headers={"ETag": eff_etag, "Cache-Control": "no-cache"},
            )
        assert snap is not None
        return JSONResponse(
            status_code=200,
            headers={"ETag": eff_etag, "Cache-Control": "no-store"},
            content=snap.to_dict(),
        )

    async def _execute_ratify(
        request: Request,
        principal: AuthenticatedPrincipal,
        req: RatifyCohortBarrierRequest,
        *,
        batch_id: UUID | None,
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        expected_etag = (
            req.expected_cohort_etag
            or (request.headers.get("If-Match") or "").strip()
            or None
        )
        port = _resolve_cohort_discovery_port(request.app.state)
        try:
            outcome, wal_lsn = await port.ratify_cohort_barrier_async(
                principal.tenant_id,
                str(principal.entra_oid),
                batch_id=batch_id,
                expected_cohort_etag=expected_etag,
                steward_note=req.steward_note[:512],
                principal=principal,
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except RuntimeError as r_exc:
            exc_name = type(r_exc).__name__
            if exc_name == "BarrierNotReadyError":
                return JSONResponse(
                    status_code=409,
                    content={
                        "error_code": "BARRIER_NOT_READY",
                        "detail": str(r_exc),
                        "in_flight_count": r_exc.in_flight_count,  # type: ignore[attr-defined]
                        "awaiting_triage_count": r_exc.awaiting_triage_count,  # type: ignore[attr-defined]
                        "unexcluded_error_count": r_exc.unexcluded_error_count,  # type: ignore[attr-defined]
                        "staged_ready_count": r_exc.staged_ready_count,  # type: ignore[attr-defined]
                    },
                )
            if exc_name == "StaleCohortManifestEtagError":
                return JSONResponse(
                    status_code=409,
                    content={
                        "error_code": "STALE_COHORT_MANIFEST_ETAG",
                        "detail": str(r_exc),
                        "expected_etag": r_exc.expected_etag,  # type: ignore[attr-defined]
                        "current_etag": r_exc.current_etag,  # type: ignore[attr-defined]
                    },
                )
            raise

        updated_snap, etag, _not_mod = await port.get_cohort_barrier_status_async(
            principal.tenant_id, batch_id=batch_id
        )
        lsn, hdrs = await stamp_committed_wal_lsn_headers(
            request, committed_wal_lsn=wal_lsn, traceparent=traceparent
        )
        if etag:
            hdrs["ETag"] = etag
        return JSONResponse(
            status_code=200,
            headers=hdrs,
            content={
                "outcome": outcome.to_dict(),
                "barrier_status": updated_snap.to_dict() if updated_snap is not None else {},
                "committed_wal_lsn": lsn,
            },
        )

    @router.post(
        "/batches/{batch_id}/ratify",
        response_model=RatifyCohortBarrierResponse,
        dependencies=[Depends(require_unconditional_csrf_header)],
    )
    async def post_ratify_single_batch_barrier(
        batch_id: UUID,
        request: Request,
        req: RatifyCohortBarrierRequest = Body(default_factory=RatifyCohortBarrierRequest),
        principal: AuthenticatedPrincipal = Depends(
            require_permission(SystemPermission.RATIFY_STANDARD_TRIAGE_PIN)
        ),
    ) -> JSONResponse:
        return await _execute_ratify(request, principal, req, batch_id=batch_id)

    @router.post(
        "/cohort/ratify",
        response_model=RatifyCohortBarrierResponse,
        dependencies=[Depends(require_unconditional_csrf_header)],
    )
    async def post_ratify_tenant_cohort_barrier(
        request: Request,
        req: RatifyCohortBarrierRequest = Body(default_factory=RatifyCohortBarrierRequest),
        principal: AuthenticatedPrincipal = Depends(
            require_permission(SystemPermission.RATIFY_STANDARD_TRIAGE_PIN)
        ),
    ) -> JSONResponse:
        return await _execute_ratify(request, principal, req, batch_id=None)

    @router.post(
        "/jobs/{job_id}/exclude",
        response_model=ExcludeRejectedJobResponse,
        dependencies=[Depends(require_unconditional_csrf_header)],
    )
    async def post_exclude_corrupt_or_rejected_job(
        job_id: UUID,
        req: ExcludeRejectedJobRequest,
        request: Request,
        principal: AuthenticatedPrincipal = Depends(
            require_permission(SystemPermission.RATIFY_STANDARD_TRIAGE_PIN)
        ),
    ) -> JSONResponse:
        reason_code = req.reason_code.strip()
        if not reason_code:
            raise HTTPException(
                status_code=422, detail="'reason_code' is required when excluding a job."
            )
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        port = _resolve_cohort_discovery_port(request.app.state)
        try:
            outcome, wal_lsn = await port.exclude_rejected_job_async(
                principal.tenant_id,
                str(principal.entra_oid),
                job_id=job_id,
                reason_code=reason_code,
                principal=principal,
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

        updated_snap, _etag, _not_mod = await port.get_cohort_barrier_status_async(
            principal.tenant_id
        )
        lsn, hdrs = await stamp_committed_wal_lsn_headers(
            request, committed_wal_lsn=wal_lsn, traceparent=traceparent
        )
        return JSONResponse(
            status_code=200,
            headers=hdrs,
            content={
                "exclusion": outcome.to_dict(),
                "barrier_status": updated_snap.to_dict() if updated_snap is not None else {},
                "committed_wal_lsn": lsn,
            },
        )

    @router.get(
        "/outbox/summary",
        response_model=SupplyOutboxSummaryResponse,
    )
    async def get_supply_outbox_summary(
        request: Request,
        limit: int = Query(default=25, ge=1, le=200),
        offset: int = Query(default=0, ge=0),
        event_type: str | None = Query(default=None),
        status: str | None = Query(default=None),
        q: str | None = Query(default=None),
        min_wal_lsn: str | None = Depends(resolve_supply_wal_lsn_fence_dep),
        principal: AuthenticatedPrincipal = Depends(
            require_permission(SystemPermission.VIEW_WORKBENCH_AND_INVENTORY)
        ),
    ) -> JSONResponse:
        port = _resolve_cohort_discovery_port(request.app.state)
        summary = await port.get_outbox_summary_async(
            principal.tenant_id,
            limit=limit,
            offset=offset,
            event_type=event_type,
            status_filter=status,
            search_query=q,
            min_wal_lsn=min_wal_lsn,
        )
        return JSONResponse(status_code=200, content=summary.to_dict())

    @router.get(
        "/discovery/tray",
        response_model=DiscoveryTrayResponse,
    )
    async def get_discovery_tray(
        request: Request,
        include_resolved: bool = Query(default=False),
        limit: int = Query(default=200, ge=1, le=500),
        offset: int = Query(default=0, ge=0),
        q: str | None = Query(default=None),
        state: str | None = Query(default=None),
        connector_id: UUID | None = Query(default=None),
        min_wal_lsn: str | None = Depends(resolve_supply_wal_lsn_fence_dep),
        principal: AuthenticatedPrincipal = Depends(
            require_permission(SystemPermission.VIEW_WORKBENCH_AND_INVENTORY)
        ),
    ) -> JSONResponse:
        port = _resolve_cohort_discovery_port(request.app.state)
        candidates, connectors, summary = await port.get_discovery_tray_async(
            principal.tenant_id,
            include_resolved=include_resolved,
            limit=limit,
            offset=offset,
            search_query=q,
            state_filter=state,
            connector_id=connector_id,
            min_wal_lsn=min_wal_lsn,
        )
        summary_d = dict(summary)
        filtered_cnt = int(summary_d.pop("filtered_count", len(candidates)))
        return JSONResponse(
            status_code=200,
            headers={"Cache-Control": "no-store"},
            content={
                "tenant_id": str(principal.tenant_id),
                "default_drop_zone_locator": DEFAULT_DROP_ZONE_LOCATOR,
                "connectors": [c.to_dict() for c in connectors],
                "candidates": [c.to_dict() for c in candidates],
                "summary": summary_d,
                "filtered_count": filtered_cnt,
                "limit": limit,
                "offset": offset,
                "has_more": (offset + len(candidates)) < filtered_cnt,
            },
        )

    @router.post(
        "/discovery/connectors",
        response_model=UpsertDiscoveryConnectorResponse,
        dependencies=[Depends(require_unconditional_csrf_header)],
    )
    async def post_upsert_discovery_connector(
        req: UpsertDiscoveryConnectorRequest,
        request: Request,
        principal: AuthenticatedPrincipal = Depends(_discovery_operator_perm()),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        port = _resolve_cohort_discovery_port(request.app.state)
        try:
            rec, wal_lsn = await port.upsert_discovery_connector_async(
                principal.tenant_id,
                str(principal.entra_oid),
                connector_kind=req.connector_kind.strip().upper(),
                connector_display_name=req.connector_display_name.strip(),
                remote_scope_locator=req.remote_scope_locator.strip(),
                default_artifact_class=req.default_artifact_class.strip().upper(),
                is_enabled=req.is_enabled,
                principal=principal,
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        lsn, hdrs = await stamp_committed_wal_lsn_headers(
            request, committed_wal_lsn=wal_lsn, traceparent=traceparent
        )
        return JSONResponse(
            status_code=200,
            headers=hdrs,
            content={"connector": rec.to_dict(), "committed_wal_lsn": lsn},
        )

    @router.post(
        "/discovery/poll",
        response_model=PollDiscoveryConnectorsResponse,
        dependencies=[Depends(require_unconditional_csrf_header)],
    )
    async def post_poll_discovery_connectors(
        request: Request,
        req: PollDiscoveryConnectorsRequest = Body(default_factory=PollDiscoveryConnectorsRequest),
        principal: AuthenticatedPrincipal = Depends(_discovery_operator_perm()),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        port = _resolve_cohort_discovery_port(request.app.state)
        report_map, wal_lsn = await port.poll_discovery_connectors_async(
            principal.tenant_id,
            str(principal.entra_oid),
            connector_id=req.connector_id,
            principal=principal,
        )
        candidates, connectors, summary = await port.get_discovery_tray_async(
            principal.tenant_id,
            include_resolved=req.include_resolved,
        )
        lsn, hdrs = await stamp_committed_wal_lsn_headers(
            request, committed_wal_lsn=wal_lsn, traceparent=traceparent
        )
        summary_d = dict(summary)
        summary_d.pop("filtered_count", None)
        return JSONResponse(
            status_code=200,
            headers=hdrs,
            content={
                "tenant_id": str(principal.tenant_id),
                "default_drop_zone_locator": DEFAULT_DROP_ZONE_LOCATOR,
                "report": dict(report_map),
                "discovered_count": int(report_map.get("discovered_count", 0)),
                "connectors": [c.to_dict() for c in connectors],
                "candidates": [c.to_dict() for c in candidates],
                "summary": summary_d,
                "committed_wal_lsn": lsn,
            },
        )

    @router.post(
        "/discovery/admit",
        response_model=AdmitDiscoveredCandidatesResponse,
        dependencies=[Depends(require_unconditional_csrf_header)],
    )
    async def post_admit_discovered_candidates(
        req: AdmitDiscoveredCandidatesRequest,
        request: Request,
        principal: AuthenticatedPrincipal = Depends(_discovery_operator_perm()),
    ) -> JSONResponse:
        if not req.candidate_ids:
            raise HTTPException(
                status_code=422, detail="'candidate_ids' must be a non-empty list of UUIDs."
            )
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        port = _resolve_cohort_discovery_port(request.app.state)
        try:
            admitted_recs, wal_lsn = await port.admit_discovered_candidates_async(
                principal.tenant_id,
                str(principal.entra_oid),
                candidate_ids=tuple(req.candidate_ids),
                allow_draft_override=req.allow_draft_override,
                principal=principal,
            )
        except StepUpReauthRequiredError:
            raise
        except PermissionError as p_exc:
            raise HTTPException(status_code=403, detail=str(p_exc)) from p_exc
        except FileNotFoundError as nf_exc:
            return JSONResponse(
                status_code=404,
                content={"error_code": "REMOTE_SOURCE_DELETED_OR_EXPIRED", "detail": str(nf_exc)},
            )
        except RuntimeError as r_exc:
            _rt_err_map = {
                "CandidateCoolingDownError": (409, "CANDIDATE_COOLING_DOWN"),
                "DraftOverrideRequiredError": (409, "DRAFT_OVERRIDE_REQUIRED"),
                "RemoteCandidateVersionChangedError": (409, "REMOTE_CANDIDATE_VERSION_CHANGED"),
                "SecurityRejectedCandidateError": (409, "BLOCKED_PREVIOUSLY_SECURITY_REJECTED"),
                "RemoteSourceNotFoundError": (404, "REMOTE_SOURCE_DELETED_OR_EXPIRED"),
            }
            mapped = _rt_err_map.get(type(r_exc).__name__)
            if mapped is not None:
                code_int, err_code = mapped
                return JSONResponse(
                    status_code=code_int,
                    content={"error_code": err_code, "detail": str(r_exc)},
                )
            raise
        except KeyError as k_exc:
            raise HTTPException(status_code=404, detail=str(k_exc)) from k_exc
        except ValueError as v_exc:
            raise HTTPException(status_code=422, detail=str(v_exc)) from v_exc

        batch_id_str = ""
        upload_port = _resolve_upload_driving_port(request.app.state)
        if upload_port is not None:
            latest_snap = await upload_port.get_latest_upload_batch_async(principal.tenant_id)
            if latest_snap is not None:
                batch_id_str = latest_snap.batch_id
        lsn, hdrs = await stamp_committed_wal_lsn_headers(
            request, committed_wal_lsn=wal_lsn, traceparent=traceparent
        )
        return JSONResponse(
            status_code=200,
            headers=hdrs,
            content={
                "admitted": to_json_safe_list(admitted_recs),
                "admission": {
                    "batch_id": batch_id_str,
                    "admitted_count": len(admitted_recs),
                    "admitted_job_ids": [
                        str(r.admitted_job_id) for r in admitted_recs if r.admitted_job_id
                    ],
                    "admitted_candidate_ids": [str(r.candidate_id) for r in admitted_recs],
                },
                "committed_wal_lsn": lsn,
            },
        )

    @router.post(
        "/discovery/dismiss",
        response_model=DismissDiscoveredCandidateResponse,
        dependencies=[Depends(require_unconditional_csrf_header)],
    )
    async def post_dismiss_discovered_candidate(
        req: DismissDiscoveredCandidateRequest,
        request: Request,
        principal: AuthenticatedPrincipal = Depends(_discovery_operator_perm()),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        port = _resolve_cohort_discovery_port(request.app.state)
        try:
            rec, wal_lsn = await port.dismiss_discovered_candidate_async(
                principal.tenant_id,
                str(principal.entra_oid),
                candidate_id=req.candidate_id,
                dismiss_reason=req.dismiss_reason.strip(),
                principal=principal,
            )
        except KeyError as k_exc:
            raise HTTPException(status_code=404, detail=str(k_exc)) from k_exc
        lsn, hdrs = await stamp_committed_wal_lsn_headers(
            request, committed_wal_lsn=wal_lsn, traceparent=traceparent
        )
        return JSONResponse(
            status_code=200,
            headers=hdrs,
            content={"candidate": rec.to_dict(), "committed_wal_lsn": lsn},
        )

    return router


build_supply_barrier_discovery_router = build_catalog_cohort_discovery_router

__all__ = [
    "DEFAULT_DROP_ZONE_LOCATOR",
    "build_catalog_cohort_discovery_router",
    "build_supply_barrier_discovery_router",
]

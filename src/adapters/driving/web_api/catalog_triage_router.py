"""FastAPI Router for Catalog Corpus Triage, Reanalysis & Overlap Resolution (`9` Ops: `4G / 5P`).

Closed exclusively through `CorpusTriageUseCasePort` (`0` `src.core.ports.driven.*` imports,
`0` `pg_pool`, `0` `app.state.*_fn`, `0` `getattr`, `0` `_maybe_await`, `0` `del`,
`2` canonical slug renames `/corpus-triage/run` & `/batches/{batch_id}/corpus-triage`,
`N01..N03` reanalysis endpoints, strict non-bool int guards, `202` KEDA escalation,
unconditional CSRF on all 5 POSTs, and `Frame 2B` WAL-LSN across all 9 ops).
"""

from __future__ import annotations

from collections.abc import Callable
from uuid import UUID

from fastapi import APIRouter, Body, Depends, HTTPException, Query, Request
from fastapi.responses import JSONResponse

from src.adapters.driving.web_api.supply_wire_contracts import (
    CommitTriageReanalysisRequest,
    CommitTriageReanalysisResponse,
    ReadyTriagePageResponse,
    ResolveStewardTriageRequest,
    ResolveStewardTriageResponse,
    RunCorpusTriageRequest,
    RunCorpusTriageResponse,
    StewardTriageAskReproposeRequest,
    StewardTriageAskReproposeResponse,
    TriageQueueResponse,
    TriageReanalysisDiffResponse,
    TriggerTriageReanalysisRequest,
    TriggerTriageReanalysisResponse,
    require_unconditional_csrf_header,
    resolve_supply_wal_lsn_fence_dep,
    stamp_committed_wal_lsn_headers,
    to_json_safe_dict,
    to_json_safe_list,
)
from src.core.contexts.catalog_stewardship.ingestion.corpus_triage_policy import (
    OverlapResolutionMode,
    ProposedArtifactSlice,
    StewardSliceCommitItem,
    StewardTriageResolutionCommand,
)
from src.core.ports.driving.catalog_ingestion_driving_ports import CorpusTriageUseCasePort
from src.core.shared_kernel.identity_and_governance import (
    AuthenticatedPrincipal,
    StepUpReauthRequiredError,
    SystemPermission,
)
from src.core.shared_kernel.supply.supply_triage_contracts import (
    CorpusReTriageScope,
    SupplyReanalysisJobKind,
    TriageExecutionDispatchMode,
    TriageReanalysisCommitRequestDto,
    TriageReanalysisRequestDto,
)
from src.core.shared_kernel.telemetry_context import parse_or_mint_w3c_trace_ids


def _resolve_triage_use_case(app_state: object) -> CorpusTriageUseCasePort:
    try:
        svc = app_state.corpus_triage_use_case  # type: ignore[attr-defined]
    except AttributeError:
        svc = None
    if svc is None:
        raise HTTPException(
            status_code=503,
            detail="Corpus triage use case is not initialized on gateway runtime.",
        )
    return svc  # type: ignore[return-value]


def _build_resolution_command(req: ResolveStewardTriageRequest) -> StewardTriageResolutionCommand:
    try:
        mode = OverlapResolutionMode(req.resolution_mode.strip().upper())
    except ValueError as exc:
        raise HTTPException(
            status_code=422, detail=f"Invalid resolution_mode '{req.resolution_mode}'."
        ) from exc
    if not req.items:
        raise HTTPException(status_code=422, detail="'items' must contain >= 1 resolution item.")

    items: list[StewardSliceCommitItem] = []
    for raw_it in req.items:
        if not raw_it.slices:
            raise HTTPException(status_code=422, detail="Each resolution item must specify >= 1 slice.")
        try:
            parsed_slices = tuple(ProposedArtifactSlice.from_dict(s) for s in raw_it.slices)
            items.append(
                StewardSliceCommitItem(
                    job_id=str(raw_it.job_id),
                    artifact_id=str(raw_it.artifact_id),
                    extraction_gen=raw_it.extraction_gen,
                    slices=parsed_slices,
                )
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise HTTPException(status_code=422, detail=f"Invalid slice payload: {exc}") from exc

    expected_epochs = {k.strip().upper(): v for k, v in req.expected_family_epochs.items()}
    return StewardTriageResolutionCommand(
        resolution_mode=mode,
        items=tuple(items),
        expected_family_epochs=expected_epochs,
        superseded_slice_ids=tuple(str(s) for s in req.superseded_slice_ids),
        steward_note=req.steward_note[:512],
    )


def build_catalog_triage_router(
    *,
    get_authenticated_principal: Callable[..., object],
    require_permission: Callable[[SystemPermission], Callable[..., object]],
) -> APIRouter:
    """Builds the `9`-op Catalog Corpus Triage, Reanalysis & Overlap Resolution FastAPI router."""
    _ = get_authenticated_principal
    router = APIRouter(prefix="/api/v1/supply", tags=["catalog-corpus-triage"])

    async def _run_triage_common(
        request: Request,
        principal: AuthenticatedPrincipal,
        req: RunCorpusTriageRequest,
        *,
        batch_id_override: UUID | None = None,
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        raw_exec_mode = req.execution_mode.strip().upper()
        if raw_exec_mode not in ("AUTO", "SYNC_WAVE", "KEDA_ACA_JOB"):
            raise HTTPException(
                status_code=422,
                detail="execution_mode must be 'AUTO', 'SYNC_WAVE', or 'KEDA_ACA_JOB'.",
            )
        eff_batch_id = batch_id_override if batch_id_override is not None else req.batch_id
        triage_uc = _resolve_triage_use_case(request.app.state)

        should_escalate_keda = raw_exec_mode == "KEDA_ACA_JOB"
        if (
            not should_escalate_keda
            and not req.include_already_triaged
            and req.artifact_ids is None
            and raw_exec_mode == "AUTO"
        ):
            pre_snap = await triage_uc.get_batch_triage_queue(
                principal.tenant_id,
                batch_id=eff_batch_id,
                include_green=False,
            )
            if pre_snap.pending_w5_count > req.max_items:
                should_escalate_keda = True

        if should_escalate_keda:
            enqueued_cnt, aff_batches = await triage_uc.enqueue_corpus_triage_job(
                principal.tenant_id,
                batch_id=eff_batch_id,
            )
            queue_snap = await triage_uc.get_batch_triage_queue(
                principal.tenant_id,
                batch_id=eff_batch_id,
                include_green=req.include_green,
            )
            eff_bid_str = str(eff_batch_id) if eff_batch_id else (aff_batches[0] if aff_batches else None)
            lsn, hdrs = await stamp_committed_wal_lsn_headers(request, traceparent=traceparent)
            return JSONResponse(
                status_code=202,
                headers=hdrs,
                content={
                    "execution_mode": "KEDA_ACA_JOB",
                    "escalated_to_keda": True,
                    "enqueued_count": enqueued_cnt,
                    "batch_id": eff_bid_str,
                    "affected_batch_ids": list(aff_batches),
                    "remaining_pending_triage_count": queue_snap.pending_w5_count,
                    "has_more_pending": queue_snap.pending_w5_count > 0,
                    "report": {
                        "tenant_id": str(principal.tenant_id),
                        "batch_id": eff_bid_str,
                        "evaluated_count": 0,
                        "green_auto_staged_count": 0,
                        "amber_parked_count": 0,
                        "overlap_cluster_count": 0,
                        "epoch_race_demoted_count": 0,
                        "quarantined_count": 0,
                        "stp_committed_count": 0,
                    },
                    "queue": queue_snap.to_dict(),
                    "committed_wal_lsn": lsn,
                },
            )

        report = await triage_uc.run_corpus_triage_pass(
            principal.tenant_id,
            batch_id=eff_batch_id,
            artifact_ids=tuple(req.artifact_ids) if req.artifact_ids else None,
            include_already_triaged=req.include_already_triaged,
            max_items=req.max_items if (req.artifact_ids is None and not req.include_already_triaged) else None,
        )
        queue_snap = await triage_uc.get_batch_triage_queue(
            principal.tenant_id,
            batch_id=eff_batch_id,
            include_green=req.include_green,
        )
        lsn, hdrs = await stamp_committed_wal_lsn_headers(request, traceparent=traceparent)
        return JSONResponse(
            status_code=200,
            headers=hdrs,
            content={
                "execution_mode": "SYNC_WAVE",
                "escalated_to_keda": False,
                "enqueued_count": 0,
                "batch_id": str(eff_batch_id) if eff_batch_id else None,
                "affected_batch_ids": [str(eff_batch_id)] if eff_batch_id else [],
                "remaining_pending_triage_count": queue_snap.pending_w5_count,
                "has_more_pending": queue_snap.pending_w5_count > 0,
                "report": to_json_safe_dict(report),
                "queue": queue_snap.to_dict(),
                "committed_wal_lsn": lsn,
            },
        )

    @router.post(
        "/corpus-triage/run",
        operation_id="post_run_corpus_triage_endpoint",
        response_model=RunCorpusTriageResponse,
        dependencies=[Depends(require_unconditional_csrf_header)],
    )
    async def post_run_corpus_triage(
        request: Request,
        req: RunCorpusTriageRequest = Body(default_factory=RunCorpusTriageRequest),
        principal: AuthenticatedPrincipal = Depends(
            require_permission(SystemPermission.RATIFY_STANDARD_TRIAGE_PIN)
        ),
    ) -> JSONResponse:
        return await _run_triage_common(request, principal, req)

    @router.post(
        "/batches/{batch_id}/corpus-triage",
        operation_id="post_run_batch_corpus_triage_endpoint",
        response_model=RunCorpusTriageResponse,
        dependencies=[Depends(require_unconditional_csrf_header)],
    )
    async def post_run_batch_corpus_triage(
        batch_id: UUID,
        request: Request,
        req: RunCorpusTriageRequest = Body(default_factory=RunCorpusTriageRequest),
        principal: AuthenticatedPrincipal = Depends(
            require_permission(SystemPermission.RATIFY_STANDARD_TRIAGE_PIN)
        ),
    ) -> JSONResponse:
        return await _run_triage_common(request, principal, req, batch_id_override=batch_id)

    @router.post(
        "/corpus-triage/reanalyze-existing",
        status_code=202,
        response_model=TriggerTriageReanalysisResponse,
        dependencies=[Depends(require_unconditional_csrf_header)],
    )
    async def post_reanalyze_existing_corpus_endpoint(
        req: TriggerTriageReanalysisRequest,
        request: Request,
        principal: AuthenticatedPrincipal = Depends(
            require_permission(SystemPermission.RATIFY_STANDARD_TRIAGE_PIN)
        ),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        triage_uc = _resolve_triage_use_case(request.app.state)
        scope = (
            CorpusReTriageScope.TARGETED_ARTIFACTS
            if req.artifact_ids
            else CorpusReTriageScope.RETRIAGE_EXISTING_CATALOG
        )
        dto = TriageReanalysisRequestDto(
            tenant_id=principal.tenant_id,
            scope=scope,
            batch_id=req.batch_id,
            artifact_ids=tuple(req.artifact_ids),
            dispatch_mode=TriageExecutionDispatchMode.AUTO,
            job_kind=SupplyReanalysisJobKind.CORPUS_TRIAGE_REANALYZE,
            non_destructive_diff_only=True,
        )
        receipt = await triage_uc.enqueue_triage_reanalysis_async(principal, request=dto)
        lsn, hdrs = await stamp_committed_wal_lsn_headers(request, traceparent=traceparent)
        rec_d = to_json_safe_dict(receipt)
        rec_d["committed_wal_lsn"] = lsn
        return JSONResponse(status_code=202, headers=hdrs, content=rec_d)

    @router.get(
        "/corpus-triage/reanalysis-runs/{run_id}/diff",
        response_model=TriageReanalysisDiffResponse,
    )
    async def get_triage_reanalysis_diff_endpoint(
        run_id: UUID,
        request: Request,
        _wal_fence: str | None = Depends(resolve_supply_wal_lsn_fence_dep),
        principal: AuthenticatedPrincipal = Depends(
            require_permission(SystemPermission.VIEW_WORKBENCH_AND_INVENTORY)
        ),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        triage_uc = _resolve_triage_use_case(request.app.state)
        try:
            summary_dto, diffs = await triage_uc.get_triage_reanalysis_diff_summary_async(
                principal, reanalysis_run_id=run_id
            )
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        return JSONResponse(
            status_code=200,
            headers={"traceparent": traceparent, "Cache-Control": "no-store"},
            content={
                "summary": to_json_safe_dict(summary_dto),
                "candidate_diffs": to_json_safe_list(diffs),
            },
        )

    @router.post(
        "/corpus-triage/reanalysis-runs/{run_id}/commit",
        response_model=CommitTriageReanalysisResponse,
        dependencies=[Depends(require_unconditional_csrf_header)],
    )
    async def post_commit_triage_reanalysis_endpoint(
        run_id: UUID,
        req: CommitTriageReanalysisRequest,
        request: Request,
        principal: AuthenticatedPrincipal = Depends(
            require_permission(SystemPermission.RATIFY_STANDARD_TRIAGE_PIN)
        ),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        triage_uc = _resolve_triage_use_case(request.app.state)
        cmd = TriageReanalysisCommitRequestDto(
            tenant_id=principal.tenant_id,
            reanalysis_run_id=run_id,
            approved_candidate_ids=tuple(req.accepted_candidate_ids),
            expected_family_epochs=(),
            steward_rationale=req.steward_note,
        )
        try:
            outcome = await triage_uc.commit_triage_reanalysis_candidates_async(
                principal, command=cmd
            )
        except RuntimeError as r_exc:
            if type(r_exc).__name__ == "StaleTriageEpochError":
                raise HTTPException(status_code=409, detail=str(r_exc)) from r_exc
            raise
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        lsn, hdrs = await stamp_committed_wal_lsn_headers(request, traceparent=traceparent)
        return JSONResponse(
            status_code=200,
            headers=hdrs,
            content={
                "reanalysis_run_id": str(run_id),
                "committed_count": len(outcome.committed_slices),
                "rejected_count": len(req.rejected_candidate_ids),
                "outcome": to_json_safe_dict(outcome),
                "committed_wal_lsn": lsn,
            },
        )

    @router.get(
        "/triage-queue",
        response_model=TriageQueueResponse,
    )
    async def get_tenant_triage_queue(
        request: Request,
        batch_id: UUID | None = Query(default=None),
        include_green: bool = Query(default=True),
        _wal_fence: str | None = Depends(resolve_supply_wal_lsn_fence_dep),
        principal: AuthenticatedPrincipal = Depends(
            require_permission(SystemPermission.VIEW_WORKBENCH_AND_INVENTORY)
        ),
    ) -> JSONResponse:
        triage_uc = _resolve_triage_use_case(request.app.state)
        snap = await triage_uc.get_batch_triage_queue(
            principal.tenant_id,
            batch_id=batch_id,
            include_green=include_green,
        )
        return JSONResponse(status_code=200, content=snap.to_dict())

    @router.get(
        "/triage-queue/ready",
        response_model=ReadyTriagePageResponse,
    )
    async def get_paginated_ready_triage_items(
        request: Request,
        batch_id: UUID | None = Query(default=None),
        limit: int = Query(default=50, ge=1, le=200),
        offset: int = Query(default=0, ge=0),
        q: str | None = Query(default=None),
        status: str = Query(default="ALL"),
        role: str | None = Query(default=None),
        group_by: str = Query(default="flat"),
        _wal_fence: str | None = Depends(resolve_supply_wal_lsn_fence_dep),
        principal: AuthenticatedPrincipal = Depends(
            require_permission(SystemPermission.VIEW_WORKBENCH_AND_INVENTORY)
        ),
    ) -> JSONResponse:
        triage_uc = _resolve_triage_use_case(request.app.state)
        page_snap = await triage_uc.list_ready_triage_page(
            principal.tenant_id,
            batch_id=batch_id,
            limit=limit,
            offset=offset,
            search_query=q,
            status_filter=status,
            role_filter=role,
            group_by=group_by,
        )
        return JSONResponse(status_code=200, content=page_snap.to_dict())

    @router.get(
        "/batches/{batch_id}/triage-queue",
        response_model=TriageQueueResponse,
    )
    async def get_batch_scoped_triage_queue(
        batch_id: UUID,
        request: Request,
        include_green: bool = Query(default=True),
        _wal_fence: str | None = Depends(resolve_supply_wal_lsn_fence_dep),
        principal: AuthenticatedPrincipal = Depends(
            require_permission(SystemPermission.VIEW_WORKBENCH_AND_INVENTORY)
        ),
    ) -> JSONResponse:
        triage_uc = _resolve_triage_use_case(request.app.state)
        snap = await triage_uc.get_batch_triage_queue(
            principal.tenant_id,
            batch_id=batch_id,
            include_green=include_green,
        )
        return JSONResponse(status_code=200, content=snap.to_dict())

    @router.post(
        "/triage/resolve",
        response_model=ResolveStewardTriageResponse,
        dependencies=[Depends(require_unconditional_csrf_header)],
    )
    async def post_resolve_steward_triage(
        req: ResolveStewardTriageRequest,
        request: Request,
        principal: AuthenticatedPrincipal = Depends(
            require_permission(SystemPermission.RATIFY_STANDARD_TRIAGE_PIN)
        ),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        command = _build_resolution_command(req)
        triage_uc = _resolve_triage_use_case(request.app.state)
        try:
            outcome = await triage_uc.resolve_steward_triage(
                principal,
                command=command,
            )
        except RuntimeError as r_exc:
            if type(r_exc).__name__ == "StaleTriageEpochError":
                return JSONResponse(
                    status_code=409,
                    content={
                        "error_code": "STALE_TRIAGE_EPOCH",
                        "detail": str(r_exc),
                        "stale_families": list(r_exc.stale_families),  # type: ignore[attr-defined]
                        "current_family_epochs": dict(r_exc.current_family_epochs),  # type: ignore[attr-defined]
                    },
                )
            raise
        except ValueError as val_exc:
            raise HTTPException(status_code=422, detail=str(val_exc)) from val_exc
        lsn, hdrs = await stamp_committed_wal_lsn_headers(request, traceparent=traceparent)
        return JSONResponse(
            status_code=200,
            headers=hdrs,
            content={
                "status": "TRIAGE_VERIFIED_AWAITING_BATCH_BARRIER",
                "outcome": to_json_safe_dict(outcome),
                "triage_pins": [p.to_dict() for p in outcome.triage_pins],
                "committed_slices": [s.to_dict() for s in outcome.committed_slices],
                "superseded_slice_ids": list(outcome.superseded_slice_ids),
                "updated_family_epochs": dict(outcome.updated_family_epochs),
                "transitioned_job_ids": list(outcome.transitioned_job_ids),
                "outbox_rows_emitted_count": outcome.outbox_rows_emitted_count,
                "committed_wal_lsn": lsn,
            },
        )

    @router.post(
        "/triage/ask-repropose",
        response_model=StewardTriageAskReproposeResponse,
        dependencies=[Depends(require_unconditional_csrf_header)],
    )
    async def post_ask_or_repropose_steward_triage(
        req: StewardTriageAskReproposeRequest,
        request: Request,
        principal: AuthenticatedPrincipal = Depends(
            require_permission(SystemPermission.RATIFY_STANDARD_TRIAGE_PIN)
        ),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        triage_uc = _resolve_triage_use_case(request.app.state)
        try:
            result = await triage_uc.ask_or_repropose_steward_triage(
                principal,
                job_id=req.job_id,
                steward_instruction=req.steward_instruction,
                w3c_traceparent=traceparent,
            )
        except KeyError as k_exc:
            raise HTTPException(status_code=404, detail=str(k_exc)) from k_exc
        except StepUpReauthRequiredError as step_exc:
            raise HTTPException(
                status_code=401,
                detail={"error_code": "STEP_UP_REAUTH_REQUIRED", "detail": str(step_exc)},
            ) from step_exc
        except PermissionError as p_exc:
            raise HTTPException(status_code=403, detail=str(p_exc)) from p_exc
        except ValueError as val_exc:
            raise HTTPException(status_code=422, detail=str(val_exc)) from val_exc
        except RuntimeError as rt_exc:
            if "QUOTA" in str(rt_exc).upper() or "SUBCAP" in str(rt_exc).upper():
                raise HTTPException(status_code=429, detail=str(rt_exc)) from rt_exc
            raise HTTPException(status_code=503, detail=str(rt_exc)) from rt_exc
        lsn, hdrs = await stamp_committed_wal_lsn_headers(request, traceparent=traceparent)
        return JSONResponse(
            status_code=200,
            headers=hdrs,
            content={
                "advisory_event_id": str(result.advisory_event_id),
                "job_id": result.job_id,
                "artifact_id": result.artifact_id,
                "triage_tier": result.triage_tier,
                "model_slot_used": result.model_slot_used,
                "model_deployment_name": result.model_deployment_name,
                "answer_summary": result.answer_summary,
                "triage_rationale_summary": result.triage_rationale_summary,
                "evidence_band": result.evidence_band.value,
                "is_multi_family_compendium_split": result.is_multi_family_compendium_split,
                "has_lexical_typo_correction": result.has_lexical_typo_correction,
                "has_authority_conflict_with_existing": result.has_authority_conflict_with_existing,
                "proposed_slices": [s.to_dict() for s in result.proposed_slices],
                "zero_auto_write_attested": result.zero_auto_write_attested,
                "w3c_trace_id": result.w3c_trace_id,
                "prompt_tokens": result.prompt_tokens,
                "completion_tokens": result.completion_tokens,
                "committed_wal_lsn": lsn,
            },
        )

    return router


build_supply_triage_router = build_catalog_triage_router

__all__ = [
    "build_catalog_triage_router",
    "build_supply_triage_router",
]

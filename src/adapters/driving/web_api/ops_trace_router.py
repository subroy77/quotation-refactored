"""FastAPI Router for Dual-Lock Workflow Flight Recorder & Dev Trace X-Ray (`7` Ops).

Coordinates (`RULE-03`):
- [Row 6: System of Interaction x Col 1: Dual-Lock Diagnostics FastAPI Router (`PLATFORM_DIAGNOSTICS_DEV` + `TRACE_XRAY_ALLOWED_OIDS`)]
- Is It a Sidecar?: NO (mounted inside `src/adapters/driving/web_api/app.py`, strictly fail-closed for business roles).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import asdict
import hashlib
import os
from typing import Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse

from src.adapters.driving.web_api.auth_entra_oidc import (
    build_require_any_permission,
    enforce_step_up_freshness_or_401,
    enforce_tier1_admin_step_up_or_401,
)
from src.adapters.driving.web_api.ops_wire_contracts import (
    CaptureEvalCaseRequest,
    CaptureEvalCaseResponse,
    ProposeRcFindingRequest,
    ProposeRcFindingResponse,
    RawPromptRevealRequest,
    RawPromptRevealResponse,
    TraceDetailLevelResponse,
    TraceDetailResponse,
    TracesListResponse,
    UpdateTraceDetailLevelRequest,
)
from src.adapters.driving.web_api.supply_wire_contracts import (
    require_unconditional_csrf_header,
)
from src.core.ports.driven.platform_observability_and_ops_ports import (
    EvalCaseCaptureInput,
    WorkflowTraceRecorderPort,
)
from src.core.ports.driven.supply_demand_seam_ports import (
    SupplyDiagnosticsFindingBridgePort,
)
from src.core.ports.driven.unit_of_work_and_security_ports import (
    ReadAuditEventRecord,
)
from src.core.shared_kernel.identity_and_governance import (
    MAX_SAFETY_SIGN_AUTH_AGE_SECONDS,
    AuthenticatedPrincipal,
    SystemPermission,
    can_principal_inspect_workflow_traces,
    parse_trace_xray_allowed_oids,
)
from src.core.shared_kernel.nda_pii_scrubber import scrub_nda_and_pii_text
from src.core.shared_kernel.primitives import TenantId
from src.core.shared_kernel.telemetry_context import parse_or_mint_w3c_trace_ids
from src.core.shared_kernel.workflow_trace_contracts import (
    RootCauseCategory,
    TraceDetailLevel,
)
from src.core.shared_kernel.worm_ledger import (
    WormGovernanceEventType,
    WormGovernancePinInput,
    canonicalize_jcs_bytes,
)

_ZSTD_MAGIC = b"\x28\xb5\x2f\xfd"


def _enforce_dual_lock_trace_access(principal: AuthenticatedPrincipal) -> None:
    """Enforces Dual-Lock: `PLATFORM_DIAGNOSTICS_DEV` role + explicit `TRACE_XRAY_ALLOWED_OIDS`."""
    allowed = parse_trace_xray_allowed_oids(os.getenv("TRACE_XRAY_ALLOWED_OIDS", ""))
    if not can_principal_inspect_workflow_traces(principal, allowed):
        raise HTTPException(
            status_code=403,
            detail={
                "error_code": "TRACE_XRAY_DUAL_LOCK_FORBIDDEN",
                "message": "Workflow Trace X-Ray requires PLATFORM_DIAGNOSTICS_DEV role AND allowlisted Entra OID.",
            },
        )


def _resolve_trace_port(app_state: Any) -> WorkflowTraceRecorderPort:
    port = getattr(app_state, "workflow_trace_recorder_port", None)
    if port is None:
        raise HTTPException(
            status_code=503, detail="Workflow trace recorder port is not initialized."
        )
    return port


def _resolve_finding_bridge_port(app_state: Any) -> SupplyDiagnosticsFindingBridgePort:
    port = getattr(app_state, "supply_diagnostics_finding_bridge_port", None)
    if port is None:
        raise HTTPException(
            status_code=503, detail="Supply diagnostics finding bridge port is not initialized."
        )
    return port


def _resolve_worm_notary_port(app_state: Any) -> Any:
    worm = getattr(app_state, "worm_notary_port", None)
    if worm is None:
        raise HTTPException(
            status_code=503, detail="WORM notary port is not initialized for audit enforcement."
        )
    return worm


def _resolve_read_audit_port(app_state: Any) -> Any:
    read_audit = getattr(app_state, "read_audit_port", None)
    if read_audit is None:
        raise HTTPException(
            status_code=503, detail="Read-audit port is not initialized for break-glass reveal."
        )
    return read_audit


def _parse_witness_claim_blob_uri_or_raise(uri: str, tenant_id: UUID) -> tuple[str, str]:
    clean = uri.strip()
    if not clean.startswith("blob://") or ".." in clean:
        raise HTTPException(status_code=422, detail="INVALID_PROMPT_CLAIM_BLOB_URI")
    parts = clean.removeprefix("blob://").split("/", 1)
    if len(parts) != 2 or not parts[0] or not parts[1]:
        raise HTTPException(status_code=422, detail="INVALID_PROMPT_CLAIM_BLOB_URI")
    container_name, blob_name = parts[0], parts[1]
    if container_name != "platform-trace-witnesses":
        raise HTTPException(status_code=403, detail="FORBIDDEN_PROMPT_CLAIM_CONTAINER")
    expected_prefix = f"{str(tenant_id).lower()}/"
    if not blob_name.lower().startswith(expected_prefix):
        raise HTTPException(status_code=403, detail="CROSS_TENANT_PROMPT_CLAIM_BLOB_FORBIDDEN")
    return container_name, blob_name


def build_ops_trace_router(
    *,
    get_authenticated_principal: Callable[..., Any],
    require_permission: Callable[..., Callable[..., Any]],
) -> APIRouter:
    """Constructs the `7`-op `/api/v1/ops` Telemetry & Dual-Lock Trace X-Ray router."""
    require_any_permission = build_require_any_permission(get_authenticated_principal)
    router = APIRouter(prefix="/api/v1/ops", tags=["platform-trace-xray"])

    @router.get("/telemetry/trace-detail-level", response_model=TraceDetailLevelResponse)
    async def get_trace_detail_level(
        request: Request,
        principal: AuthenticatedPrincipal = Depends(
            require_any_permission(
                SystemPermission.GOVERN_FINOPS_BUDGET_AND_KILL_SWITCH,
                SystemPermission.INSPECT_WORKFLOW_TRACES,
            )
        ),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        port = _resolve_trace_port(request.app.state)
        ctrl = await port.get_trace_detail_level_ro_async(tenant_id=principal.tenant_id)
        body = TraceDetailLevelResponse.model_validate(
            jsonable_encoder({"control": asdict(ctrl)})
        ).model_dump(mode="json")
        return JSONResponse(
            status_code=200,
            headers={"traceparent": traceparent, "Cache-Control": "no-store"},
            content=body,
        )

    @router.put(
        "/telemetry/trace-detail-level",
        response_model=TraceDetailLevelResponse,
        dependencies=[Depends(require_unconditional_csrf_header)],
    )
    async def put_trace_detail_level(
        req: UpdateTraceDetailLevelRequest,
        request: Request,
        principal: AuthenticatedPrincipal = Depends(
            require_permission(
                SystemPermission.GOVERN_FINOPS_BUDGET_AND_KILL_SWITCH,
                strict_revocation=True,
            )
        ),
    ) -> JSONResponse:
        enforce_tier1_admin_step_up_or_401(principal, actor_label="ADMIN_CONFIG")
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        try:
            lvl = TraceDetailLevel(req.trace_detail_level.strip().upper())
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        worm = _resolve_worm_notary_port(request.app.state)
        port = _resolve_trace_port(request.app.state)
        payload = {
            "action": "TRACE_DETAIL_LEVEL_CHANGED",
            "reason": req.reason,
            "trace_detail_level": lvl.value,
        }
        p_sha = hashlib.sha256(canonicalize_jcs_bytes(payload)).hexdigest()
        rec_w = await worm.append_signed_governance_pin(
            WormGovernancePinInput(
                event_id=uuid4(),
                tenant_id=principal.tenant_id,
                event_type=WormGovernanceEventType.TRACE_DETAIL_LEVEL_CHANGED,
                file_sha256=p_sha,
                claim_check_uri=f"claim://worm-governance-pins/{p_sha}",
                entra_tid=principal.entra_tid,
                entra_oid=principal.entra_oid,
                actor_display_snapshot=principal.display_name,
                roles_exercised=tuple(sorted(r.value for r in principal.effective_roles)),
                token_uti=principal.token_uti,
                auth_mode=principal.auth_mode.value,
                reason_code="TRACE_DETAIL_LEVEL_CHANGED",
                decision_payload=payload,
            )
        )
        saved = await port.set_trace_detail_level_async(
            tenant_id=principal.tenant_id,
            detail_level=lvl,
            actor_oid=principal.entra_oid,
            reason=req.reason,
            worm_event_id=UUID(str(rec_w.event_id)),
        )
        body = TraceDetailLevelResponse.model_validate(
            jsonable_encoder({"control": asdict(saved)})
        ).model_dump(mode="json")
        return JSONResponse(
            status_code=200,
            headers={"traceparent": traceparent, "Cache-Control": "no-store"},
            content=body,
        )

    @router.get("/traces", response_model=TracesListResponse)
    async def list_workflow_traces(
        request: Request,
        limit: int = Query(default=50, ge=1, le=200),
        offset: int = Query(default=0, ge=0),
        status: str | None = Query(default=None, max_length=32),
        ui_action: str | None = Query(default=None, max_length=96),
        trace_id_prefix: str | None = Query(default=None, max_length=32),
        error_only: bool = Query(default=False),
        principal: AuthenticatedPrincipal = Depends(
            require_permission(SystemPermission.INSPECT_WORKFLOW_TRACES)
        ),
    ) -> JSONResponse:
        _enforce_dual_lock_trace_access(principal)
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        port = _resolve_trace_port(request.app.state)
        rows, total = await port.list_traces_ro_async(
            tenant_id=principal.tenant_id,
            limit=limit,
            offset=offset,
            status_filter=status,
            ui_action_filter=ui_action,
            w3c_trace_id_prefix=trace_id_prefix,
            error_only=error_only,
        )
        body = TracesListResponse.model_validate(
            jsonable_encoder({"total_count": total, "traces": [asdict(r) for r in rows]})
        ).model_dump(mode="json")
        return JSONResponse(
            status_code=200,
            headers={"traceparent": traceparent, "Cache-Control": "no-store"},
            content=body,
        )

    @router.get("/traces/{trace_id}", response_model=TraceDetailResponse)
    async def get_workflow_trace_detail(
        trace_id: str,
        request: Request,
        principal: AuthenticatedPrincipal = Depends(
            require_permission(SystemPermission.INSPECT_WORKFLOW_TRACES)
        ),
    ) -> JSONResponse:
        _enforce_dual_lock_trace_access(principal)
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        port = _resolve_trace_port(request.app.state)
        detail = await port.get_trace_detail_ro_async(
            tenant_id=principal.tenant_id,
            w3c_trace_id=trace_id.strip().lower(),
        )
        if detail is None:
            raise HTTPException(status_code=404, detail=f"Trace '{trace_id}' not found.")
        body = TraceDetailResponse.model_validate(
            jsonable_encoder(
                {
                    "w3c_trace_id": detail.w3c_trace_id,
                    "spans": [asdict(s) for s in detail.spans],
                    "mutation_diffs": [asdict(d) for d in detail.mutation_diffs],
                    "cognitive_witnesses": [asdict(w) for w in detail.cognitive_witnesses],
                    "worm_links": [asdict(wl) for wl in detail.worm_links],
                }
            )
        ).model_dump(mode="json")
        return JSONResponse(
            status_code=200,
            headers={"traceparent": traceparent, "Cache-Control": "no-store"},
            content=body,
        )

    @router.post(
        "/traces/{trace_id}/raw-prompt-reveal",
        response_model=RawPromptRevealResponse,
        dependencies=[Depends(require_unconditional_csrf_header)],
    )
    async def post_reveal_trace_raw_prompt(
        trace_id: str,
        req: RawPromptRevealRequest,
        request: Request,
        principal: AuthenticatedPrincipal = Depends(
            require_permission(
                SystemPermission.INSPECT_WORKFLOW_TRACES,
                strict_revocation=True,
                require_step_up_max_age_seconds=MAX_SAFETY_SIGN_AUTH_AGE_SECONDS,
            )
        ),
    ) -> JSONResponse:
        """Break-glass raw prompt reveal: Dual-Lock + <=900s + mandatory read-audit & WORM pin BEFORE reveal."""
        _enforce_dual_lock_trace_access(principal)
        enforce_step_up_freshness_or_401(
            principal, max_auth_age_seconds=MAX_SAFETY_SIGN_AUTH_AGE_SECONDS, actor_label="PRIMARY"
        )
        # Fail-closed BEFORE reading trace/witness/blob if WORM or Read-Audit port is missing (`NEW-BUG-58`)
        worm = _resolve_worm_notary_port(request.app.state)
        read_audit = _resolve_read_audit_port(request.app.state)
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        port = _resolve_trace_port(request.app.state)
        detail = await port.get_trace_detail_ro_async(
            tenant_id=principal.tenant_id, w3c_trace_id=trace_id.strip().lower()
        )
        if detail is None:
            raise HTTPException(status_code=404, detail=f"Trace '{trace_id}' not found.")
        witness = next(
            (w for w in detail.cognitive_witnesses if w.witness_id == req.witness_id), None
        )
        if witness is None:
            raise HTTPException(
                status_code=404, detail=f"Cognitive witness '{req.witness_id}' not found on trace."
            )

        claim_coords: tuple[str, str] | None = None
        blob_vault: Any = None
        if witness.prompt_claim_blob_uri:
            claim_coords = _parse_witness_claim_blob_uri_or_raise(
                witness.prompt_claim_blob_uri, principal.tenant_id
            )
            blob_vault = getattr(request.app.state, "blob_vault_port", None)
            if blob_vault is None:
                raise HTTPException(
                    status_code=503,
                    detail="Blob vault port is not initialized for prompt claim-check reveal.",
                )

        # Mandatory pre-reveal WORM audit pin (`DEV_RAW_PROMPT_EXPOSURE_AUDIT`)
        audit_payload = {
            "action": "DEV_RAW_PROMPT_EXPOSURE_AUDIT",
            "actor_oid": str(principal.entra_oid),
            "justification": req.justification,
            "w3c_trace_id": detail.w3c_trace_id,
            "witness_id": str(witness.witness_id),
        }
        p_sha = hashlib.sha256(canonicalize_jcs_bytes(audit_payload)).hexdigest()
        pin = await worm.append_signed_governance_pin(
            WormGovernancePinInput(
                event_id=uuid4(),
                tenant_id=principal.tenant_id,
                event_type=WormGovernanceEventType.DEV_RAW_PROMPT_EXPOSURE_AUDIT,
                file_sha256=p_sha,
                claim_check_uri=f"claim://worm-governance-pins/{p_sha}",
                entra_tid=principal.entra_tid,
                entra_oid=principal.entra_oid,
                actor_display_snapshot=principal.display_name,
                roles_exercised=tuple(sorted(r.value for r in principal.effective_roles)),
                token_uti=principal.token_uti,
                auth_mode=principal.auth_mode.value,
                reason_code="DEV_RAW_PROMPT_EXPOSURE_AUDIT",
                decision_payload=audit_payload,
            )
        )
        worm_id = UUID(str(pin.event_id))

        # Mandatory pre-reveal read-audit (`DEV_RAW_PROMPT_READ`) BEFORE reading blob
        res_digest = hashlib.sha256(
            f"trace:{detail.w3c_trace_id}/witness:{witness.witness_id}".encode("utf-8")
        ).hexdigest()
        await read_audit.append_read_audit_event_async(
            event=ReadAuditEventRecord(
                event_id=uuid4(),
                tenant_id=TenantId(principal.tenant_id),
                actor_oid=principal.entra_oid,
                action_code="DEV_RAW_PROMPT_READ",
                quote_case_uuid=None,
                revision_label=None,
                resource_digest_sha256=res_digest,
            )
        )

        if claim_coords is not None:
            container_name, blob_name = claim_coords
            try:
                blob_bytes = await blob_vault.get_claim_check_bytes(
                    container_name=container_name,
                    blob_name=blob_name,
                    tenant_id=principal.tenant_id,
                )
            except PermissionError as exc:
                raise HTTPException(status_code=403, detail=str(exc)) from exc
            except (FileNotFoundError, KeyError, LookupError) as exc:
                raise HTTPException(
                    status_code=404, detail=f"Prompt claim-check blob not found: {exc}"
                ) from exc
            except Exception as exc:
                raise HTTPException(
                    status_code=502, detail=f"Prompt claim-check blob retrieval failed: {exc}"
                ) from exc

            decompressed_bytes = blob_bytes
            if blob_bytes.startswith(_ZSTD_MAGIC):
                try:
                    import zstandard as zstd

                    decompressed_bytes = zstd.ZstdDecompressor().decompress(blob_bytes)
                except Exception as exc:
                    raise HTTPException(
                        status_code=502,
                        detail=f"PROMPT_CLAIM_ZSTD_DECOMPRESS_FAILED: {exc}",
                    ) from exc

            if witness.prompt_claim_sha256:
                expected_sha = witness.prompt_claim_sha256.strip().lower()
                raw_sha = hashlib.sha256(blob_bytes).hexdigest()
                dec_sha = hashlib.sha256(decompressed_bytes).hexdigest()
                if expected_sha not in (raw_sha, dec_sha):
                    raise HTTPException(
                        status_code=502,
                        detail="PROMPT_CLAIM_SHA256_MISMATCH",
                    )

            raw_prompt_txt = decompressed_bytes.decode("utf-8", errors="replace")
        else:
            raw_prompt_txt = (
                f"Claim-Check Witness ({witness.specialist_stage} / {witness.model_slot}): "
                f"{witness.physics_proof_summary_json}"
            )

        scrubbed_prompt = scrub_nda_and_pii_text(raw_prompt_txt)
        body = RawPromptRevealResponse.model_validate(
            {
                "w3c_trace_id": detail.w3c_trace_id,
                "witness_id": str(witness.witness_id),
                "prompt_claim_blob_uri": witness.prompt_claim_blob_uri,
                "prompt_claim_sha256": witness.prompt_claim_sha256,
                "nda_scrubbed_prompt_payload": scrubbed_prompt,
                "read_audit_recorded": True,
                "worm_audit_event_id": str(worm_id),
            }
        ).model_dump(mode="json")
        return JSONResponse(
            status_code=200,
            headers={"traceparent": traceparent, "Cache-Control": "no-store"},
            content=body,
        )

    @router.post(
        "/traces/{trace_id}/capture-eval-case",
        status_code=201,
        response_model=CaptureEvalCaseResponse,
        dependencies=[Depends(require_unconditional_csrf_header)],
    )
    async def post_capture_trace_eval_case(
        trace_id: str,
        req: CaptureEvalCaseRequest,
        request: Request,
        principal: AuthenticatedPrincipal = Depends(
            require_permission(SystemPermission.INSPECT_WORKFLOW_TRACES)
        ),
    ) -> JSONResponse:
        _enforce_dual_lock_trace_access(principal)
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        try:
            rc = RootCauseCategory(req.root_cause_category.strip().upper())
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        target_corpus = req.target_eval_corpus.strip().upper()
        if "HOLDOUT" in target_corpus or "BLIND" in target_corpus:
            raise HTTPException(
                status_code=422,
                detail="WALL5_BLIND_HOLDOUT_TARGET_FORBIDDEN",
            )
        clean_tid = trace_id.strip().lower()
        eff_title = (
            req.title.strip()
            if (req.title and req.title.strip())
            else f"Captured from trace {clean_tid[:12]}"
        )
        port = _resolve_trace_port(request.app.state)
        try:
            rec = await port.capture_eval_case_async(
                capture=EvalCaseCaptureInput(
                    tenant_id=principal.tenant_id,
                    w3c_trace_id=clean_tid,
                    root_cause_category=rc,
                    target_cohort_slug=target_corpus,
                    title=eff_title,
                    expected_invariant_summary=req.operator_notes,
                    captured_by_oid=principal.entra_oid,
                    sanitized_fixture_blob_uri=req.sanitized_fixture_blob_uri,
                    cartridge_epoch_sha=req.cartridge_epoch_sha,
                )
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        body = CaptureEvalCaseResponse.model_validate(
            jsonable_encoder({"capture": asdict(rec)})
        ).model_dump(mode="json")
        return JSONResponse(
            status_code=201,
            headers={"traceparent": traceparent, "Cache-Control": "no-store"},
            content=body,
        )

    @router.post(
        "/traces/{trace_id}/propose-rc-finding",
        status_code=201,
        response_model=ProposeRcFindingResponse,
        dependencies=[Depends(require_unconditional_csrf_header)],
    )
    async def post_propose_trace_rc_finding(
        trace_id: str,
        req: ProposeRcFindingRequest,
        request: Request,
        principal: AuthenticatedPrincipal = Depends(
            require_permission(SystemPermission.INSPECT_WORKFLOW_TRACES)
        ),
    ) -> JSONResponse:
        _enforce_dual_lock_trace_access(principal)
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        try:
            rc = RootCauseCategory(req.root_cause_category.strip().upper())
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        bridge = _resolve_finding_bridge_port(request.app.state)
        rec = await bridge.submit_diagnostics_rc_finding_async(
            tenant_id=principal.tenant_id,
            w3c_trace_id=trace_id.strip().lower(),
            root_cause_category=rc,
            summary_text=req.summary_text,
            family_code=req.family_code,
            source_case_uuid=req.source_case_uuid,
            actor_oid=principal.entra_oid,
        )
        body = ProposeRcFindingResponse.model_validate(
            jsonable_encoder({"finding": asdict(rec)})
        ).model_dump(mode="json")
        return JSONResponse(
            status_code=201,
            headers={"traceparent": traceparent, "Cache-Control": "no-store"},
            content=body,
        )

    return router


__all__ = ["build_ops_trace_router"]

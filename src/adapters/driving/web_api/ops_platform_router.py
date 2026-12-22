"""FastAPI Router for Platform Ops, Sync Daemons, Routing, Wall-4 Partition & Legal-Hold (`21` Ops).

Coordinates (`RULE-03`):
- [Row 6: System of Interaction x Col 1: Stateless FastAPI Gateway Router (`FINOPS_ADMIN` + Step-Up + WORM)]
- Is It a Sidecar?: NO (mounted inside `src/adapters/driving/web_api/app.py`).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import asdict
from datetime import datetime, timezone
import hashlib
import io
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4
import zipfile

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse

from src.adapters.driving.web_api.auth_entra_oidc import (
    build_require_any_permission,
    enforce_step_up_freshness_or_401,
    enforce_tier1_admin_step_up_or_401,
)
from src.adapters.driving.web_api.ops_wire_contracts import (
    CaseFinOpsExtensionsResponse,
    DiagnosticsAuditStripResponse,
    EngineerRoutingRosterResponse,
    ExtendCaseFinOpsCapRequest,
    ExtendCaseFinOpsCapResponse,
    LegalHoldAuditPacketResponse,
    LegalHoldLedgerResponse,
    MutateSyncDaemonStatusRequest,
    MutateSyncDaemonStatusResponse,
    OfflineVerifyLedgerRequest,
    OfflineVerifyLedgerResponse,
    OpsPulseSummaryResponse,
    OpsSyncDaemonListResponse,
    QueueRoutingPolicyResponse,
    RegisterSyncDaemonRequest,
    RegisterSyncDaemonResponse,
    ResolveSyncDaemonDeadLetterRequest,
    ResolveSyncDaemonDeadLetterResponse,
    RevokeSyncDaemonRequest,
    SyncDaemonDeadLettersResponse,
    SyncDaemonRunsResponse,
    UpdateQueueRoutingPolicyRequest,
    UpdateWall4BudgetPartitionRequest,
    UpsertEngineerRosterEntryRequest,
    UpsertEngineerRosterEntryResponse,
    Wall4BudgetPartitionResponse,
)
from src.adapters.driving.web_api.supply_wire_contracts import (
    require_unconditional_csrf_header,
)
from src.core.ports.driven.platform_observability_and_ops_ports import (
    EngineerRoutingRosterEntry,
    PlatformOpsRoutingAndBudgetPort,
    PlatformSyncDaemonPort,
    SyncDaemonMode,
    SyncDaemonStatus,
    TenantQueueRoutingPolicyRecord,
    TenantWall4BudgetPartitionRecord,
    WorkflowTraceRecorderPort,
)
from src.core.shared_kernel.frozen_snapshot_signing import (
    build_demand_frozen_snapshot_signable_bytes,
    verify_sql_060_worm_row_chain_sha256,
)
from src.core.shared_kernel.identity_and_governance import (
    MAX_SAFETY_SIGN_AUTH_AGE_SECONDS,
    AuthenticatedPrincipal,
    StepUpReauthRequiredError,
    SystemPermission,
)
from src.core.shared_kernel.telemetry_context import parse_or_mint_w3c_trace_ids
from src.core.shared_kernel.worm_ledger import (
    NotaryKeyLifecycleState,
    WormGovernanceEventType,
    WormGovernanceLedgerRow,
    WormGovernancePinInput,
    canonicalize_jcs_bytes,
)

REPO_ROOT = Path(__file__).resolve().parents[4]
SYNC_CLI_DIR = REPO_ROOT / "clients" / "platform_sync"


def _resolve_daemon_port(app_state: Any) -> PlatformSyncDaemonPort:
    port = getattr(app_state, "platform_sync_daemon_port", None)
    if port is None:
        raise HTTPException(status_code=503, detail="Platform sync daemon port is not initialized.")
    return port


def _resolve_ops_routing_port(app_state: Any) -> PlatformOpsRoutingAndBudgetPort:
    port = getattr(app_state, "platform_ops_routing_and_budget_port", None)
    if port is None:
        raise HTTPException(
            status_code=503, detail="Platform ops routing and budget port is not initialized."
        )
    return port


def _resolve_worm_notary_port(app_state: Any) -> Any:
    worm = getattr(app_state, "worm_notary_port", None)
    if worm is None:
        raise HTTPException(status_code=503, detail="WORM notary port is not initialized.")
    return worm


def _resolve_trace_recorder_port(app_state: Any) -> WorkflowTraceRecorderPort:
    port = getattr(app_state, "workflow_trace_recorder_port", None)
    if port is None:
        raise HTTPException(
            status_code=503, detail="Workflow trace recorder port is not initialized."
        )
    return port


def _parse_sync_mode_or_422(raw_mode: str) -> SyncDaemonMode:
    norm = raw_mode.strip().upper()
    if norm in ("DEMAND_INGEST", "DEMAND_INTAKE"):
        return SyncDaemonMode.DEMAND_INTAKE
    if norm in ("SUPPLY_SYNC", "SUPPLY_CATALOG"):
        return SyncDaemonMode.SUPPLY_SYNC
    try:
        return SyncDaemonMode(norm)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


def _verify_ed25519_raw(
    app_state: Any,
    public_key_hex: str,
    message: bytes,
    signature_hex: str,
) -> bool:
    injected_fn = getattr(app_state, "ed25519_verify_fn", None)
    if callable(injected_fn):
        try:
            return bool(injected_fn(public_key_hex, message, signature_hex))
        except Exception:
            return False
    try:
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

        pub = Ed25519PublicKey.from_public_bytes(bytes.fromhex(public_key_hex.strip()))
        pub.verify(bytes.fromhex(signature_hex.strip()), message)
        return True
    except Exception:
        return False


def _serialize_worm_pin_wire(row: WormGovernanceLedgerRow) -> dict[str, Any]:
    safe_payload = {
        k: v
        for k, v in row.decision_payload.items()
        if k not in ("raw_prompt", "prompt_body", "nda_scrubbed_prompt_payload")
    }
    return {
        "seq_id": int(row.seq_id),
        "event_id": str(row.event_id),
        "tenant_id": str(row.tenant_id),
        "event_type": str(row.event_type),
        "file_sha256": str(row.file_sha256),
        "claim_check_uri": row.claim_check_uri,
        "artifact_id": row.artifact_id,
        "epoch_id": row.epoch_id,
        "entra_tid": str(row.entra_tid),
        "entra_oid": str(row.entra_oid),
        "actor_display_snapshot": str(row.actor_display_snapshot),
        "roles_exercised": list(row.roles_exercised),
        "token_uti": str(row.token_uti),
        "auth_mode": str(row.auth_mode),
        "reason_code": str(row.reason_code),
        "decision_payload_json": canonicalize_jcs_bytes(safe_payload).decode("utf-8"),
        "payload_jcs_sha256": str(row.payload_jcs_sha256),
        "notary_key_id": str(row.notary_key_id),
        "notary_ed25519_sig_hex": str(row.notary_ed25519_sig_hex),
        "prev_chain_sha256": str(row.prev_chain_sha256),
        "row_chain_sha256": str(row.row_chain_sha256),
        "recorded_at_utc": str(row.recorded_at_utc),
        "signature_verified": bool(row.signature_verified),
    }


async def _append_ops_worm_pin(
    app_state: Any,
    principal: AuthenticatedPrincipal,
    *,
    event_type: WormGovernanceEventType,
    reason_code: str,
    payload: dict[str, Any],
) -> UUID:
    worm = _resolve_worm_notary_port(app_state)
    p_sha = hashlib.sha256(canonicalize_jcs_bytes(payload)).hexdigest()
    receipt = await worm.append_signed_governance_pin(
        WormGovernancePinInput(
            event_id=uuid4(),
            tenant_id=principal.tenant_id,
            event_type=event_type,
            file_sha256=p_sha,
            claim_check_uri=f"claim://worm-governance-pins/{p_sha}",
            entra_tid=principal.entra_tid,
            entra_oid=principal.entra_oid,
            actor_display_snapshot=principal.display_name,
            roles_exercised=tuple(sorted(r.value for r in principal.effective_roles)),
            token_uti=principal.token_uti,
            auth_mode=principal.auth_mode.value,
            reason_code=reason_code,
            decision_payload=payload,
        )
    )
    return UUID(str(receipt.event_id))


def _build_sync_cli_kit_zip_bytes() -> bytes:
    """Packages zero-brand standalone Sync CLI + PowerShell gMSA installers into a deterministic ZIP."""
    buf = io.BytesIO()
    kit_files = (
        "platform_sync.py",
        "Install-QuotationDemandSyncTask.ps1",
        "Install-QuotationSupplySyncTask.ps1",
    )
    with zipfile.ZipFile(buf, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        for fname in kit_files:
            src = SYNC_CLI_DIR / fname
            if src.is_file():
                zi = zipfile.ZipInfo(filename=fname, date_time=(2026, 12, 1, 0, 0, 0))
                zi.compress_type = zipfile.ZIP_DEFLATED
                zf.writestr(zi, src.read_bytes())
        readme = (
            "Quotation Platform Sync Daemon CLI Kit\n"
            "======================================\n"
            "1. Register a daemon in Ops & Spend -> Sync Daemons.\n"
            "2. Run Install-QuotationDemandSyncTask.ps1 (--mode demand) or "
            "Install-QuotationSupplySyncTask.ps1 (--mode supply).\n"
            "3. Verify locally via: python platform_sync.py --mode demand --watch-dir <DIR> --init-plane-lock --test-connection --dry-run\n"
        ).encode("utf-8")
        zi_rd = zipfile.ZipInfo(filename="README-SYNC-CLI.txt", date_time=(2026, 12, 1, 0, 0, 0))
        zi_rd.compress_type = zipfile.ZIP_DEFLATED
        zf.writestr(zi_rd, readme)
    return buf.getvalue()


def build_ops_platform_router(
    *,
    get_authenticated_principal: Callable[..., Any],
    require_permission: Callable[..., Callable[..., Any]],
) -> APIRouter:
    """Constructs the `21`-op `/api/v1/ops` Platform Operations router."""
    require_any_permission = build_require_any_permission(get_authenticated_principal)
    router = APIRouter(prefix="/api/v1/ops", tags=["platform-ops"])

    @router.get("/pulse-summary", response_model=OpsPulseSummaryResponse)
    async def get_ops_pulse_summary(
        request: Request,
        principal: AuthenticatedPrincipal = Depends(
            require_permission(SystemPermission.VIEW_WORKBENCH_AND_INVENTORY)
        ),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        ops_port = _resolve_ops_routing_port(request.app.state)
        summary = await ops_port.get_ops_pulse_summary_ro_async(tenant_id=principal.tenant_id)
        body = OpsPulseSummaryResponse.model_validate(
            jsonable_encoder({"pulse": asdict(summary)})
        ).model_dump(mode="json")
        return JSONResponse(
            status_code=200,
            headers={"traceparent": traceparent, "Cache-Control": "no-store"},
            content=body,
        )

    @router.get("/sync-daemons", response_model=OpsSyncDaemonListResponse)
    async def list_sync_daemons(
        request: Request,
        sync_mode: str | None = Query(default=None, max_length=32),
        principal: AuthenticatedPrincipal = Depends(
            require_any_permission(
                SystemPermission.GOVERN_FINOPS_BUDGET_AND_KILL_SWITCH,
                SystemPermission.MANAGE_FINOPS_AND_TENANT_POLICY,
                SystemPermission.VIEW_WORKBENCH_AND_INVENTORY,
            )
        ),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        port = _resolve_daemon_port(request.app.state)
        mode_enum = _parse_sync_mode_or_422(sync_mode) if (sync_mode and sync_mode.strip()) else None
        rows = await port.list_daemons_ro_async(tenant_id=principal.tenant_id)
        if mode_enum is not None:
            rows = tuple(r for r in rows if r.daemon_mode is mode_enum)
        body = OpsSyncDaemonListResponse.model_validate(
            jsonable_encoder({"daemons": [asdict(r) for r in rows]})
        ).model_dump(mode="json")
        return JSONResponse(
            status_code=200,
            headers={"traceparent": traceparent, "Cache-Control": "no-store"},
            content=body,
        )

    @router.post(
        "/sync-daemons",
        status_code=201,
        response_model=RegisterSyncDaemonResponse,
        dependencies=[Depends(require_unconditional_csrf_header)],
    )
    async def register_sync_daemon(
        req: RegisterSyncDaemonRequest,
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
        mode_enum = _parse_sync_mode_or_422(req.sync_mode)
        port = _resolve_daemon_port(request.app.state)
        _resolve_worm_notary_port(request.app.state)
        try:
            rec = await port.register_or_update_daemon_async(
                tenant_id=principal.tenant_id,
                daemon_name=req.daemon_name,
                daemon_mode=mode_enum,
                entra_client_app_id=req.entra_app_client_id,
                entra_service_principal_oid=req.entra_service_principal_oid,
                cert_thumbprint_sha256=req.cert_thumbprint_sha256,
                allowed_watch_root_hint=req.watched_root_label or "C:\\QuotationSync",
                max_files_per_hour=req.max_files_per_hour,
                actor_oid=principal.entra_oid,
                status=SyncDaemonStatus.ACTIVE,
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        worm_id = await _append_ops_worm_pin(
            request.app.state,
            principal,
            event_type=WormGovernanceEventType.SYNC_DAEMON_GOVERNANCE_CHANGE,
            reason_code="SYNC_DAEMON_GOVERNANCE_CHANGE",
            payload={
                "action": "REGISTER_SYNC_DAEMON",
                "cert_thumbprint_sha256": rec.cert_thumbprint_sha256,
                "daemon_id": str(rec.daemon_id),
                "daemon_mode": rec.daemon_mode.value,
                "entra_client_app_id": str(rec.entra_client_app_id),
                "entra_service_principal_oid": str(rec.entra_service_principal_oid),
                "max_files_per_hour": rec.max_files_per_hour,
            },
        )
        body = RegisterSyncDaemonResponse.model_validate(
            jsonable_encoder({"daemon": asdict(rec), "worm_event_id": str(worm_id)})
        ).model_dump(mode="json")
        return JSONResponse(
            status_code=201,
            headers={"traceparent": traceparent, "Cache-Control": "no-store"},
            content=body,
        )

    @router.post(
        "/sync-daemons/{daemon_id}/status",
        response_model=MutateSyncDaemonStatusResponse,
        dependencies=[Depends(require_unconditional_csrf_header)],
    )
    async def mutate_sync_daemon_status(
        daemon_id: UUID,
        req: MutateSyncDaemonStatusRequest,
        request: Request,
        principal: AuthenticatedPrincipal = Depends(
            require_permission(
                SystemPermission.GOVERN_FINOPS_BUDGET_AND_KILL_SWITCH,
                strict_revocation=True,
            )
        ),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        try:
            st = SyncDaemonStatus(req.new_status.strip().upper())
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        if st is not SyncDaemonStatus.PAUSED:
            enforce_tier1_admin_step_up_or_401(principal, actor_label="ADMIN_CONFIG")
        port = _resolve_daemon_port(request.app.state)
        _resolve_worm_notary_port(request.app.state)
        try:
            rec = await port.set_daemon_status_async(
                tenant_id=principal.tenant_id,
                daemon_id=daemon_id,
                status=st,
                actor_oid=principal.entra_oid,
                reason=req.reason,
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        worm_id = await _append_ops_worm_pin(
            request.app.state,
            principal,
            event_type=WormGovernanceEventType.SYNC_DAEMON_GOVERNANCE_CHANGE,
            reason_code="SYNC_DAEMON_GOVERNANCE_CHANGE",
            payload={
                "action": "MUTATE_SYNC_DAEMON_STATUS",
                "daemon_id": str(daemon_id),
                "new_status": st.value,
                "reason": req.reason,
            },
        )
        body = MutateSyncDaemonStatusResponse.model_validate(
            jsonable_encoder({"daemon": asdict(rec), "worm_event_id": str(worm_id)})
        ).model_dump(mode="json")
        return JSONResponse(
            status_code=200,
            headers={"traceparent": traceparent, "Cache-Control": "no-store"},
            content=body,
        )

    @router.post(
        "/sync-daemons/{daemon_id}/revoke",
        response_model=MutateSyncDaemonStatusResponse,
        dependencies=[Depends(require_unconditional_csrf_header)],
    )
    async def revoke_sync_daemon(
        daemon_id: UUID,
        req: RevokeSyncDaemonRequest,
        request: Request,
        principal: AuthenticatedPrincipal = Depends(
            require_permission(
                SystemPermission.GOVERN_FINOPS_BUDGET_AND_KILL_SWITCH,
                strict_revocation=True,
            )
        ),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        port = _resolve_daemon_port(request.app.state)
        _resolve_worm_notary_port(request.app.state)
        try:
            rec = await port.set_daemon_status_async(
                tenant_id=principal.tenant_id,
                daemon_id=daemon_id,
                status=SyncDaemonStatus.REVOKED,
                actor_oid=principal.entra_oid,
                reason=req.reason,
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        worm_id = await _append_ops_worm_pin(
            request.app.state,
            principal,
            event_type=WormGovernanceEventType.SYNC_DAEMON_GOVERNANCE_CHANGE,
            reason_code="SYNC_DAEMON_GOVERNANCE_CHANGE",
            payload={
                "action": "REVOKE_SYNC_DAEMON",
                "daemon_id": str(daemon_id),
                "reason": req.reason,
            },
        )
        body = MutateSyncDaemonStatusResponse.model_validate(
            jsonable_encoder({"daemon": asdict(rec), "worm_event_id": str(worm_id)})
        ).model_dump(mode="json")
        return JSONResponse(
            status_code=200,
            headers={"traceparent": traceparent, "Cache-Control": "no-store"},
            content=body,
        )

    @router.get(
        "/sync-daemons/cli-kit",
        response_class=Response,
        responses={
            200: {
                "content": {"application/zip": {"schema": {"type": "string", "format": "binary"}}},
                "description": "Standalone zero-dependency Sync Daemon CLI & gMSA installer ZIP kit.",
            }
        },
    )
    async def download_sync_daemon_cli_kit(
        request: Request,
        principal: AuthenticatedPrincipal = Depends(
            require_any_permission(
                SystemPermission.GOVERN_FINOPS_BUDGET_AND_KILL_SWITCH,
                SystemPermission.MANAGE_FINOPS_AND_TENANT_POLICY,
                SystemPermission.UPLOAD_SUPPLY_SOURCE,
            )
        ),
    ) -> Response:
        _ = principal
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        zip_bytes = _build_sync_cli_kit_zip_bytes()
        return Response(
            status_code=200,
            media_type="application/zip",
            content=zip_bytes,
            headers={
                "traceparent": traceparent,
                "Content-Disposition": 'attachment; filename="platform-sync-cli-kit.zip"',
                "Cache-Control": "no-store",
                "X-Content-Type-Options": "nosniff",
            },
        )

    @router.get("/sync-daemons/{daemon_id}/runs", response_model=SyncDaemonRunsResponse)
    async def list_sync_daemon_runs(
        daemon_id: UUID,
        request: Request,
        limit: int = Query(default=50, ge=1, le=200),
        principal: AuthenticatedPrincipal = Depends(
            require_permission(SystemPermission.VIEW_WORKBENCH_AND_INVENTORY)
        ),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        port = _resolve_daemon_port(request.app.state)
        runs = await port.list_daemon_runs_ro_async(
            tenant_id=principal.tenant_id, daemon_id=daemon_id, limit=limit
        )
        body = SyncDaemonRunsResponse.model_validate(
            jsonable_encoder({"daemon_id": str(daemon_id), "runs": [asdict(r) for r in runs]})
        ).model_dump(mode="json")
        return JSONResponse(
            status_code=200,
            headers={"traceparent": traceparent, "Cache-Control": "no-store"},
            content=body,
        )

    @router.get("/sync-daemons/dead-letters", response_model=SyncDaemonDeadLettersResponse)
    async def list_sync_daemon_dead_letters(
        request: Request,
        daemon_id: UUID | None = Query(default=None),
        limit: int = Query(default=50, ge=1, le=200),
        principal: AuthenticatedPrincipal = Depends(
            require_permission(SystemPermission.VIEW_WORKBENCH_AND_INVENTORY)
        ),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        port = _resolve_daemon_port(request.app.state)
        dls = await port.list_daemon_dead_letters_ro_async(
            tenant_id=principal.tenant_id, daemon_id=daemon_id, limit=limit
        )
        body = SyncDaemonDeadLettersResponse.model_validate(
            jsonable_encoder({"dead_letters": [asdict(d) for d in dls]})
        ).model_dump(mode="json")
        return JSONResponse(
            status_code=200,
            headers={"traceparent": traceparent, "Cache-Control": "no-store"},
            content=body,
        )

    @router.post(
        "/sync-daemons/dead-letters/{dead_letter_id}/resolve",
        response_model=ResolveSyncDaemonDeadLetterResponse,
        dependencies=[Depends(require_unconditional_csrf_header)],
    )
    async def resolve_sync_daemon_dead_letter(
        dead_letter_id: UUID,
        req: ResolveSyncDaemonDeadLetterRequest,
        request: Request,
        principal: AuthenticatedPrincipal = Depends(
            require_permission(SystemPermission.GOVERN_FINOPS_BUDGET_AND_KILL_SWITCH)
        ),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        action = req.resolution_action.strip().upper()
        if action not in ("RETRIED", "DISMISSED"):
            raise HTTPException(
                status_code=422, detail="resolution_action must be RETRIED or DISMISSED."
            )
        port = _resolve_daemon_port(request.app.state)
        _resolve_worm_notary_port(request.app.state)
        try:
            dl_rec = await port.resolve_daemon_dead_letter_async(
                tenant_id=principal.tenant_id,
                dead_letter_id=dead_letter_id,
                resolution_action=action,
                note=req.note,
                actor_oid=principal.entra_oid,
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

        worm_id = await _append_ops_worm_pin(
            request.app.state,
            principal,
            event_type=WormGovernanceEventType.SYNC_DAEMON_GOVERNANCE_CHANGE,
            reason_code="SYNC_DAEMON_GOVERNANCE_CHANGE",
            payload={
                "action": "RESOLVE_SYNC_DEAD_LETTER",
                "daemon_id": str(dl_rec.daemon_id),
                "dead_letter_id": str(dead_letter_id),
                "note": req.note,
                "resolution_action": action,
            },
        )
        body = ResolveSyncDaemonDeadLetterResponse.model_validate(
            {
                "dead_letter_id": str(dead_letter_id),
                "resolution_action": action,
                "resolved": True,
                "resolved_at_utc": (
                    dl_rec.resolved_at_utc.isoformat() if dl_rec.resolved_at_utc else None
                ),
                "worm_event_id": str(worm_id),
            }
        ).model_dump(mode="json")
        return JSONResponse(
            status_code=200,
            headers={"traceparent": traceparent, "Cache-Control": "no-store"},
            content=body,
        )

    @router.get("/routing/policy", response_model=QueueRoutingPolicyResponse)
    async def get_queue_routing_policy(
        request: Request,
        principal: AuthenticatedPrincipal = Depends(
            require_permission(SystemPermission.VIEW_WORKBENCH_AND_INVENTORY)
        ),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        ops_port = _resolve_ops_routing_port(request.app.state)
        pol = await ops_port.get_queue_routing_policy_ro_async(tenant_id=principal.tenant_id)
        body = QueueRoutingPolicyResponse.model_validate(
            jsonable_encoder({"policy": asdict(pol)})
        ).model_dump(mode="json")
        return JSONResponse(
            status_code=200,
            headers={"traceparent": traceparent, "Cache-Control": "no-store"},
            content=body,
        )

    @router.put(
        "/routing/policy",
        response_model=QueueRoutingPolicyResponse,
        dependencies=[Depends(require_unconditional_csrf_header)],
    )
    async def put_queue_routing_policy(
        req: UpdateQueueRoutingPolicyRequest,
        request: Request,
        principal: AuthenticatedPrincipal = Depends(
            require_permission(SystemPermission.GOVERN_FINOPS_BUDGET_AND_KILL_SWITCH)
        ),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        ops_port = _resolve_ops_routing_port(request.app.state)
        _resolve_worm_notary_port(request.app.state)
        rec = TenantQueueRoutingPolicyRecord(
            tenant_id=principal.tenant_id,
            routing_mode=req.routing_mode.strip().upper(),
            max_active_cases_per_engineer=req.max_active_cases_per_engineer,
            soft_wip_warn_threshold=req.soft_wip_warn_threshold,
            fast_lane_reserved_slots=req.fast_lane_reserved_slots,
            anti_shedding_floor_minutes=req.anti_shedding_floor_minutes,
            complexity_escalation_threshold=req.complexity_escalation_threshold,
            updated_at_utc=datetime.now(timezone.utc),
        )
        try:
            saved = await ops_port.upsert_queue_routing_policy_async(
                policy=rec, actor_oid=principal.entra_oid
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        await _append_ops_worm_pin(
            request.app.state,
            principal,
            event_type=WormGovernanceEventType.ROUTING_ROSTER_POLICY_CHANGED,
            reason_code="ROUTING_ROSTER_POLICY_CHANGED",
            payload={"action": "UPDATE_ROUTING_POLICY", "policy": jsonable_encoder(asdict(saved))},
        )
        body = QueueRoutingPolicyResponse.model_validate(
            jsonable_encoder({"policy": asdict(saved)})
        ).model_dump(mode="json")
        return JSONResponse(
            status_code=200,
            headers={"traceparent": traceparent, "Cache-Control": "no-store"},
            content=body,
        )

    @router.get("/routing/roster", response_model=EngineerRoutingRosterResponse)
    async def get_engineer_routing_roster(
        request: Request,
        principal: AuthenticatedPrincipal = Depends(
            require_permission(SystemPermission.VIEW_WORKBENCH_AND_INVENTORY)
        ),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        ops_port = _resolve_ops_routing_port(request.app.state)
        roster = await ops_port.list_engineer_routing_roster_ro_async(tenant_id=principal.tenant_id)
        body = EngineerRoutingRosterResponse.model_validate(
            jsonable_encoder({"roster": [asdict(e) for e in roster]})
        ).model_dump(mode="json")
        return JSONResponse(
            status_code=200,
            headers={"traceparent": traceparent, "Cache-Control": "no-store"},
            content=body,
        )

    @router.put(
        "/routing/roster/{engineer_oid}",
        response_model=UpsertEngineerRosterEntryResponse,
        dependencies=[Depends(require_unconditional_csrf_header)],
    )
    async def put_engineer_routing_roster_entry(
        engineer_oid: UUID,
        req: UpsertEngineerRosterEntryRequest,
        request: Request,
        principal: AuthenticatedPrincipal = Depends(
            require_permission(SystemPermission.GOVERN_FINOPS_BUDGET_AND_KILL_SWITCH)
        ),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        ops_port = _resolve_ops_routing_port(request.app.state)
        _resolve_worm_notary_port(request.app.state)
        entry = EngineerRoutingRosterEntry(
            tenant_id=principal.tenant_id,
            engineer_entra_oid=engineer_oid,
            engineer_display_name=req.engineer_display_name,
            is_senior_reviewer=req.is_senior_reviewer,
            is_available=req.is_available,
            max_wip_cap=req.max_wip_cap,
            specialties=tuple(s.strip().upper() for s in req.specialties if s.strip()),
            updated_at_utc=datetime.now(timezone.utc),
        )
        saved = await ops_port.upsert_engineer_routing_roster_entry_async(
            entry=entry, actor_oid=principal.entra_oid
        )
        await _append_ops_worm_pin(
            request.app.state,
            principal,
            event_type=WormGovernanceEventType.ROUTING_ROSTER_POLICY_CHANGED,
            reason_code="ROUTING_ROSTER_POLICY_CHANGED",
            payload={"action": "UPSERT_ROSTER_ENTRY", "engineer_oid": str(engineer_oid)},
        )
        body = UpsertEngineerRosterEntryResponse.model_validate(
            jsonable_encoder({"entry": asdict(saved)})
        ).model_dump(mode="json")
        return JSONResponse(
            status_code=200,
            headers={"traceparent": traceparent, "Cache-Control": "no-store"},
            content=body,
        )

    @router.get("/finops/wall4-partition", response_model=Wall4BudgetPartitionResponse)
    async def get_wall4_budget_partition(
        request: Request,
        principal: AuthenticatedPrincipal = Depends(
            require_permission(SystemPermission.VIEW_WORKBENCH_AND_INVENTORY)
        ),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        ops_port = _resolve_ops_routing_port(request.app.state)
        part = await ops_port.get_wall4_budget_partition_ro_async(tenant_id=principal.tenant_id)
        body = Wall4BudgetPartitionResponse.model_validate(
            jsonable_encoder({"partition": asdict(part)})
        ).model_dump(mode="json")
        return JSONResponse(
            status_code=200,
            headers={"traceparent": traceparent, "Cache-Control": "no-store"},
            content=body,
        )

    @router.put(
        "/finops/wall4-partition",
        response_model=Wall4BudgetPartitionResponse,
        dependencies=[Depends(require_unconditional_csrf_header)],
    )
    async def put_wall4_budget_partition(
        req: UpdateWall4BudgetPartitionRequest,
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
        ops_port = _resolve_ops_routing_port(request.app.state)
        _resolve_worm_notary_port(request.app.state)
        part = TenantWall4BudgetPartitionRecord(
            tenant_id=principal.tenant_id,
            preset_code=req.preset_code.strip().upper(),
            demand_monthly_cap_micro_inr=req.demand_monthly_cap_micro_inr,
            supply_delta_monthly_cap_micro_inr=req.supply_delta_monthly_cap_micro_inr,
            safety_reserve_monthly_cap_micro_inr=req.safety_reserve_monthly_cap_micro_inr,
            uat_shadow_monthly_cap_micro_inr=req.uat_shadow_monthly_cap_micro_inr,
            per_build_fuse_micro_inr=req.per_build_fuse_micro_inr,
            cold_start_seed_consumed=False,
            updated_at_utc=datetime.now(timezone.utc),
        )
        try:
            saved = await ops_port.upsert_wall4_budget_partition_async(
                partition=part, actor_oid=principal.entra_oid, reason=req.reason
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        await _append_ops_worm_pin(
            request.app.state,
            principal,
            event_type=WormGovernanceEventType.GOVERNANCE_PIN_VERIFIED,
            reason_code="FINOPS_WALL4_PARTITION_UPDATED",
            payload={"action": "UPDATE_WALL4_PARTITION", "reason": req.reason},
        )
        body = Wall4BudgetPartitionResponse.model_validate(
            jsonable_encoder({"partition": asdict(saved)})
        ).model_dump(mode="json")
        return JSONResponse(
            status_code=200,
            headers={"traceparent": traceparent, "Cache-Control": "no-store"},
            content=body,
        )

    @router.get("/finops/case-extensions", response_model=CaseFinOpsExtensionsResponse)
    async def get_case_finops_extensions(
        request: Request,
        quote_case_uuid: UUID | None = Query(default=None),
        limit: int = Query(default=50, ge=1, le=200),
        principal: AuthenticatedPrincipal = Depends(
            require_permission(SystemPermission.VIEW_WORKBENCH_AND_INVENTORY)
        ),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        ops_port = _resolve_ops_routing_port(request.app.state)
        exts, reqs = await ops_port.list_case_finops_extensions_ro_async(
            tenant_id=principal.tenant_id, quote_case_uuid=quote_case_uuid, limit=limit
        )
        body = CaseFinOpsExtensionsResponse.model_validate(
            jsonable_encoder(
                {
                    "extensions": [asdict(e) for e in exts],
                    "requests": [asdict(r) for r in reqs],
                }
            )
        ).model_dump(mode="json")
        return JSONResponse(
            status_code=200,
            headers={"traceparent": traceparent, "Cache-Control": "no-store"},
            content=body,
        )

    @router.post(
        "/finops/cases/{case_uuid}/extend-cap",
        response_model=ExtendCaseFinOpsCapResponse,
        dependencies=[Depends(require_unconditional_csrf_header)],
    )
    async def post_extend_case_finops_cap(
        case_uuid: UUID,
        req: ExtendCaseFinOpsCapRequest,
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
        ops_port = _resolve_ops_routing_port(request.app.state)
        worm_id = await _append_ops_worm_pin(
            request.app.state,
            principal,
            event_type=WormGovernanceEventType.FINOPS_CASE_CAP_EXTENDED,
            reason_code="FINOPS_CASE_CAP_EXTENDED",
            payload={
                "action": "EXTEND_CASE_FINOPS_CAP",
                "approved_delta_micro_inr": req.approved_delta_micro_inr,
                "quote_case_uuid": str(case_uuid),
                "reason": req.reason,
            },
        )
        try:
            ext = await ops_port.approve_case_finops_extension_async(
                tenant_id=principal.tenant_id,
                quote_case_uuid=case_uuid,
                request_id=req.request_id,
                approved_delta_micro_inr=req.approved_delta_micro_inr,
                reason=req.reason,
                approver_oid=principal.entra_oid,
                worm_event_id=worm_id,
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc).strip("'")) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except RuntimeError as exc:
            if not str(exc).startswith("FINOPS_EXTENSION_REQUEST_ALREADY_DECIDED"):
                raise
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        body = ExtendCaseFinOpsCapResponse.model_validate(
            jsonable_encoder({"extension": asdict(ext), "worm_event_id": str(worm_id)})
        ).model_dump(mode="json")
        return JSONResponse(
            status_code=200,
            headers={"traceparent": traceparent, "Cache-Control": "no-store"},
            content=body,
        )

    @router.get("/legal-hold/ledger", response_model=LegalHoldLedgerResponse)
    async def get_legal_hold_ledger(
        request: Request,
        limit: int = Query(default=50, ge=1, le=200),
        principal: AuthenticatedPrincipal = Depends(
            require_permission(SystemPermission.VIEW_WORKBENCH_AND_INVENTORY)
        ),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        worm = _resolve_worm_notary_port(request.app.state)
        pins, rep = await worm.list_and_verify_recent_pins(
            principal.tenant_id, limit=limit, offset=0
        )
        body = LegalHoldLedgerResponse.model_validate(
            {
                "retention_years": 3,
                "chain_valid": bool(rep.chain_valid),
                "checked_row_count": int(rep.checked_row_count),
                "head_chain_sha256": rep.head_chain_sha256 or "",
                "pins": [_serialize_worm_pin_wire(p) for p in pins],
            }
        ).model_dump(mode="json")
        return JSONResponse(
            status_code=200,
            headers={"traceparent": traceparent, "Cache-Control": "no-store"},
            content=body,
        )

    @router.post(
        "/legal-hold/offline-verify",
        response_model=OfflineVerifyLedgerResponse,
        dependencies=[Depends(require_unconditional_csrf_header)],
    )
    async def post_legal_hold_offline_verify(
        req: OfflineVerifyLedgerRequest,
        request: Request,
        principal: AuthenticatedPrincipal = Depends(
            require_permission(SystemPermission.VIEW_WORKBENCH_AND_INVENTORY)
        ),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        worm = _resolve_worm_notary_port(request.app.state)
        _, rep = await worm.list_and_verify_recent_pins(
            principal.tenant_id, limit=req.limit, offset=0
        )
        body = OfflineVerifyLedgerResponse.model_validate(
            {
                "chain_valid": bool(rep.chain_valid),
                "checked_row_count": int(rep.checked_row_count),
                "head_chain_sha256": rep.head_chain_sha256 or "",
                "active_notary_key_id": str(worm.active_key_id),
                "failure_reason": rep.failure_reason,
            }
        ).model_dump(mode="json")
        return JSONResponse(
            status_code=200,
            headers={"traceparent": traceparent, "Cache-Control": "no-store"},
            content=body,
        )

    @router.get(
        "/legal-hold/audit-packet/{snapshot_id}",
        response_model=LegalHoldAuditPacketResponse,
    )
    async def get_legal_hold_audit_packet(
        snapshot_id: UUID,
        request: Request,
        principal: AuthenticatedPrincipal = Depends(
            require_permission(SystemPermission.VIEW_WORKBENCH_AND_INVENTORY)
        ),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        _resolve_worm_notary_port(request.app.state)
        ops_port = _resolve_ops_routing_port(request.app.state)
        snap = await ops_port.load_legal_hold_frozen_snapshot_ro_async(
            tenant_id=principal.tenant_id,
            snapshot_id=snapshot_id,
        )
        if snap is None:
            raise HTTPException(
                status_code=404,
                detail=f"Frozen quote snapshot '{snapshot_id}' not found.",
            )

        key_valid = snap.notary_key_role_scope == "WORKBENCH_GOVERNANCE" and (
            snap.notary_key_lifecycle_state
            in (
                NotaryKeyLifecycleState.ACTIVE,
                NotaryKeyLifecycleState.RETIRED_VALID_FOR_HISTORY,
            )
        )
        repro_sha, signable_bytes = build_demand_frozen_snapshot_signable_bytes(
            tenant_id=snap.tenant_id,
            quote_case_uuid=snap.quote_case_uuid,
            revision_label=snap.revision_label,
            repro_vector=snap.repro_vector,
        )
        repro_valid = repro_sha == snap.reproducibility_vector_sha256.strip().lower()
        sig_valid = _verify_ed25519_raw(
            request.app.state,
            snap.notary_public_key_hex,
            signable_bytes,
            snap.notary_ed25519_sig_hex,
        )
        chain_valid = verify_sql_060_worm_row_chain_sha256(
            expected_row_chain_sha256=snap.worm_chain_sha256,
            prev_worm_chain_sha256=snap.repro_vector.prev_worm_chain_sha256,
            turn_payload_sha256=snap.snapshot_sha256,
            notary_ed25519_sig_hex=snap.notary_ed25519_sig_hex,
        )
        verified = bool(key_valid and repro_valid and sig_valid and chain_valid)

        rv = snap.repro_vector
        packet: dict[str, Any] = {
            "snapshot_id": str(snap.snapshot_id),
            "tenant_id": str(snap.tenant_id),
            "quote_case_uuid": str(snap.quote_case_uuid),
            "revision_label": snap.revision_label,
            "turn_seq": int(snap.turn_seq),
            "kernel_git_sha": rv.kernel_git_sha,
            "cartridge_merkle_root": rv.cartridge_merkle_root,
            "demand_evidence_merkle_root": rv.demand_evidence_merkle_root,
            "lifted_symbolic_envelope_merkle_root": rv.lifted_symbolic_envelope_merkle_root,
            "calibration_map_sha256": rv.calibration_map_sha256,
            "v_live_sealed": [int(x) for x in rv.v_live_sealed],
            "compliance_and_scope_envelope_sha256": rv.compliance_and_scope_envelope_sha256,
            "authority_grant_chain_sha256": rv.authority_grant_chain_sha256,
            "prev_worm_chain_sha256": rv.prev_worm_chain_sha256,
            "kleppmann_fencing_token": int(rv.kleppmann_fencing_token),
            "reproducibility_vector_sha256": snap.reproducibility_vector_sha256,
            "snapshot_sha256": snap.snapshot_sha256,
            "worm_chain_sha256": snap.worm_chain_sha256,
            "notary_key_id": snap.notary_key_id,
            "notary_key_role_scope": snap.notary_key_role_scope,
            "notary_public_key_hex": snap.notary_public_key_hex,
            "notary_key_lifecycle_state": snap.notary_key_lifecycle_state.value,
            "notary_ed25519_sig_hex": snap.notary_ed25519_sig_hex,
            "pinned_activation_seq": int(snap.pinned_activation_seq),
            "issued_at_utc": snap.issued_at_utc.isoformat(),
            "validity_expires_at_utc": snap.validity_expires_at_utc.isoformat(),
            "lifted_envelope_claim_blob_uri": snap.lifted_envelope_claim_blob_uri,
            "exported_at_utc": datetime.now(timezone.utc).isoformat(),
            "retention_policy_years": int(snap.retention_policy_years),
            "notary_algorithm": snap.notary_algorithm,
        }
        pkt_sha = hashlib.sha256(canonicalize_jcs_bytes(packet)).hexdigest()
        body = LegalHoldAuditPacketResponse.model_validate(
            {
                "snapshot_id": str(snap.snapshot_id),
                "packet_sha256": pkt_sha,
                "verified": verified,
                "packet": packet,
            }
        ).model_dump(mode="json")
        return JSONResponse(
            status_code=200,
            headers={"traceparent": traceparent, "Cache-Control": "no-store"},
            content=body,
        )

    @router.get("/diagnostics-audit", response_model=DiagnosticsAuditStripResponse)
    async def get_diagnostics_audit_strip(
        request: Request,
        limit: int = Query(default=50, ge=1, le=200),
        principal: AuthenticatedPrincipal = Depends(
            require_any_permission(
                SystemPermission.GOVERN_FINOPS_BUDGET_AND_KILL_SWITCH,
                SystemPermission.INSPECT_SCHEMA_AND_WORM_AUDIT,
            )
        ),
    ) -> JSONResponse:
        """FINOPS_ADMIN audit strip showing who revealed raw prompts or changed trace verbosity (0 prompt bodies!)."""
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        worm = _resolve_worm_notary_port(request.app.state)
        trace_port = _resolve_trace_recorder_port(request.app.state)
        pins, _ = await worm.list_and_verify_recent_pins(
            principal.tenant_id, limit=limit, offset=0
        )
        raw_events: list[dict[str, Any]] = []
        lvl_events: list[dict[str, Any]] = []
        for p in pins:
            d = _serialize_worm_pin_wire(p)
            rc = str(d.get("reason_code") or "")
            if "DEV_RAW_PROMPT_EXPOSURE_AUDIT" in rc:
                raw_events.append(d)
            elif "TRACE_DETAIL_LEVEL_CHANGED" in rc:
                lvl_events.append(d)
        caps = await trace_port.list_eval_cases_ro_async(
            tenant_id=principal.tenant_id, limit=limit
        )
        body = DiagnosticsAuditStripResponse.model_validate(
            {
                "raw_prompt_exposure_events": raw_events,
                "trace_detail_level_changes": lvl_events,
                "eval_captures_count": len(caps),
            }
        ).model_dump(mode="json")
        return JSONResponse(
            status_code=200,
            headers={"traceparent": traceparent, "Cache-Control": "no-store"},
            content=body,
        )

    _ = (enforce_step_up_freshness_or_401, StepUpReauthRequiredError)
    return router


__all__ = ["build_ops_platform_router"]

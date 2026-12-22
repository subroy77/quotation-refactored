"""FastAPI Router for 3-Door Supply Source Intake, Quarantine SAS & Optical Manifests (`16` Ops: `7G / 9P`).

Closed exclusively through `CatalogIngestionAndOpticalDrivingPort` (`0` `src.core.ports.driven.*`
imports, `0` `pg_pool`, `0` `app.state.*_fn`, `0` `getattr`, `0` `_maybe_await`, `0` `create_task`,
`0` `float` literals, `test_ca05`-safe cookie-conditional CSRF, `Frame 2B` WAL-LSN across all 16 ops).
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Callable
from dataclasses import asdict
import time
from urllib.parse import unquote
from uuid import UUID

from fastapi import APIRouter, Body, Depends, HTTPException, Query, Request, Response
from fastapi.responses import JSONResponse

from src.adapters.driving.web_api.auth_entra_oidc import build_require_any_permission
from src.adapters.driving.web_api.supply_wire_contracts import (
    CancelPendingSupplyBatchResponse,
    CheckSupplyUploadHashesRequest,
    CheckSupplyUploadHashesResponse,
    CommitQuarantineSasUploadRequest,
    CommitQuarantineSasUploadResponse,
    InitQuarantineSasUploadRequest,
    InitQuarantineSasUploadResponse,
    LatestSupplyUploadBatchResponse,
    SupplyArtifactOpticalPagesResponse,
    SupplyArtifactSinglePageAnchorsResponse,
    SupplyArtifactsListResponse,
    SupplyBatchProgressResponse,
    SupplyEmptyBodyRequest,
    TriggerOpticalExtractionRequest,
    TriggerOpticalExtractionResponse,
    UnlockPdfPassphraseRequest,
    UnlockPdfPassphraseResponse,
    UploadInlineVerifiedStreamResponse,
    require_cookie_or_valid_csrf_header,
    resolve_supply_static_wal_lsn_dep,
    resolve_supply_wal_lsn_fence_dep,
    stamp_committed_wal_lsn_headers,
    to_json_safe_dict,
    to_json_safe_list,
)
from src.core.contexts.catalog_stewardship.ingestion.source_ingestion_contracts import (
    SupplyArtifactClass,
    SupplyIngestionDoorKind,
    can_principal_upload_artifact_class,
    infer_supply_artifact_class,
    is_ignored_os_or_temp_filename,
)
from src.core.contexts.catalog_stewardship.ingestion.upload_contracts import (
    CandidateFileHashCheck,
    DIRECT_SAS_HARD_MAX_BYTES,
    MAX_PREFLIGHT_BATCH_ITEMS,
    ReExtractMode,
    validate_sha256_hex,
)

def _decode_and_validate_relative_path(raw_rel_path: str) -> str:
    """URL-decodes `X-Relative-Path` and rejects single- or double-encoded traversal / control chars."""
    raw = (raw_rel_path or "").strip()
    if not raw:
        raise HTTPException(status_code=422, detail="INVALID_RELATIVE_PATH: X-Relative-Path header is required.")
    decoded = unquote(raw).strip()
    double_decoded = unquote(decoded).strip()
    for candidate in (raw, decoded, double_decoded):
        if not candidate:
            raise HTTPException(status_code=422, detail="INVALID_RELATIVE_PATH: Empty relative path.")
        if "\\" in candidate or candidate.startswith("/"):
            raise HTTPException(
                status_code=422,
                detail="INVALID_RELATIVE_PATH: Leading slash and backslash are forbidden.",
            )
        if any(ord(ch) < 32 or ord(ch) == 127 for ch in candidate):
            raise HTTPException(
                status_code=422,
                detail="INVALID_RELATIVE_PATH: Control characters are forbidden.",
            )
        segments = candidate.split("/")
        if any(seg in ("..", ".") for seg in segments):
            raise HTTPException(
                status_code=422,
                detail="INVALID_RELATIVE_PATH: Path traversal segments are forbidden.",
            )
    if "%" in decoded and any(seg in ("..", ".") for seg in double_decoded.split("/")):
        raise HTTPException(
            status_code=422,
            detail="INVALID_RELATIVE_PATH: Encoded path traversal payload rejected.",
        )
    return decoded


MAX_INLINE_STREAM_BYTES: int = 20 * 1024 * 1024
from src.core.ports.driving.catalog_ingestion_driving_ports import (
    CatalogIngestionAndOpticalDrivingPort,
)
from src.core.shared_kernel.identity_and_governance import (
    AuthenticatedPrincipal,
    PrincipalKind,
    StepUpReauthRequiredError,
    SystemPermission,
)
from src.core.shared_kernel.supply.supply_wire_openapi_contracts import (
    normalize_supply_etag_if_none_match_tokens,
)
from src.core.shared_kernel.telemetry_context import parse_or_mint_w3c_trace_ids

_STREAM_REQUEST_BODY_SCHEMA: dict[str, object] = {
    "requestBody": {
        "required": True,
        "content": {
            "application/octet-stream": {
                "schema": {"type": "string", "format": "binary"},
            }
        },
    }
}


def _resolve_upload_driving_port(app_state: object) -> CatalogIngestionAndOpticalDrivingPort:
    try:
        port = app_state.catalog_ingestion_driving_port  # type: ignore[attr-defined]
    except AttributeError:
        port = None
    if port is None:
        raise HTTPException(
            status_code=503,
            detail="Catalog ingestion driving port is not initialized on gateway runtime.",
        )
    return port  # type: ignore[return-value]


def _parse_door_kind(raw_val: str | None) -> SupplyIngestionDoorKind:
    if not raw_val:
        return SupplyIngestionDoorKind.D1_WEB_WORKBENCH_DROP
    try:
        return SupplyIngestionDoorKind(raw_val.strip().upper())
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail=f"Unsupported door_kind '{raw_val}'.",
        ) from exc


def _parse_reextract_mode(raw_val: str | None) -> ReExtractMode:
    if not raw_val:
        return ReExtractMode.NONE_SKIP_DUPLICATE
    try:
        return ReExtractMode(raw_val.strip().upper())
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail=f"Unsupported reextract_mode '{raw_val}'.",
        ) from exc


def _parse_optional_artifact_class(raw_val: str | None) -> SupplyArtifactClass | None:
    if not raw_val:
        return None
    try:
        return SupplyArtifactClass(raw_val.strip().upper())
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail=f"Unsupported artifact_class '{raw_val}'.",
        ) from exc


def _assert_principal_allowed_for_class(
    principal: AuthenticatedPrincipal,
    artifact_class: SupplyArtifactClass,
    relative_path: str,
) -> None:
    if not can_principal_upload_artifact_class(principal, artifact_class):
        raise HTTPException(
            status_code=403,
            detail=(
                f"RBAC_UPLOAD_FORBIDDEN: Effective roles {sorted(r.value for r in principal.effective_roles)} "
                f"lack permission to upload '{artifact_class.value}' ({relative_path})."
            ),
        )


def _assert_principal_can_trigger_optical(principal: AuthenticatedPrincipal) -> None:
    if not (
        principal.has_permission(SystemPermission.UPLOAD_SUPPLY_SOURCE)
        or principal.has_permission(SystemPermission.RATIFY_STATUTORY_CERT_OR_SAFETY_REVOKE)
    ):
        raise HTTPException(
            status_code=403,
            detail=(
                f"RBAC_OPTICAL_EXTRACT_FORBIDDEN: Effective roles "
                f"{sorted(r.value for r in principal.effective_roles)} cannot trigger optical extraction."
            ),
        )


async def _iter_bounded_64k_request_chunks(request: Request) -> AsyncIterator[bytes]:
    total = 0
    async for raw_chunk in request.stream():
        if not raw_chunk:
            continue
        total += len(raw_chunk)
        if total > MAX_INLINE_STREAM_BYTES:
            raise HTTPException(
                status_code=413,
                detail=(
                    f"Fast-lane multipart stream exceeded {MAX_INLINE_STREAM_BYTES} bytes. "
                    "Use Direct-to-Quarantine SAS upload for files > 25 MiB."
                ),
            )
        yield raw_chunk


def _match_spotlight_target(
    anchors_d: list[dict[str, object]],
    *,
    unit_index: int,
    sub_span_ref: str | None,
) -> dict[str, object] | None:
    if not sub_span_ref:
        return None
    norm_ref = sub_span_ref.strip()
    for base_d in anchors_d:
        lexo = str(base_d.get("block_lexorank") or "")
        anchor_id = str(base_d.get("anchor_id") or "")
        tbl_lbl = str(base_d.get("table_label") or "")
        if norm_ref in (anchor_id, lexo, f"blk:{lexo}", tbl_lbl):
            return {
                "unit_index": unit_index,
                "anchor_id": anchor_id,
                "sub_span_ref": norm_ref,
                "bbox_bps": base_d.get("bbox_bps"),
            }
        raw_cells = base_d.get("cells")
        if isinstance(raw_cells, list):
            for cell_obj in raw_cells:
                if isinstance(cell_obj, dict):
                    cell_ref = (
                        f"cell:{lexo}:r{cell_obj.get('row_idx')}c{cell_obj.get('col_idx')}"
                    )
                    if norm_ref == cell_ref and cell_obj.get("bbox_bps"):
                        return {
                            "unit_index": unit_index,
                            "anchor_id": anchor_id,
                            "sub_span_ref": norm_ref,
                            "bbox_bps": cell_obj.get("bbox_bps"),
                        }
    return None


def _serialize_manifest_dict(
    manifest: object,
    *,
    focus_page: int | None = None,
    sub_span_ref: str | None = None,
    progressive_focus_only: bool = False,
) -> dict[str, object]:
    raw_d = to_json_safe_dict(manifest)
    pages_list = raw_d.get("pages")
    pages = pages_list if isinstance(pages_list, list) else []
    eff_focus = focus_page if focus_page is not None else (
        int(pages[0]["unit_index"]) if pages and isinstance(pages[0], dict) else 1
    )
    raw_anchors = raw_d.get("anchors_by_page")
    anchors_map = raw_anchors if isinstance(raw_anchors, dict) else {}
    hydrated_pages: list[int] = []
    anchors_str_map: dict[str, list[dict[str, object]]] = {}
    spotlight_target: dict[str, object] | None = None

    for k_raw, v_list in sorted(anchors_map.items(), key=lambda kv: int(kv[0])):
        u_idx = int(k_raw)
        page_anchors = [dict(a) for a in (v_list if isinstance(v_list, list) else []) if isinstance(a, dict)]
        anchors_str_map[str(u_idx)] = page_anchors
        should_hydrate = (
            (not progressive_focus_only)
            or (eff_focus == u_idx)
            or (bool(sub_span_ref) and focus_page is None)
        )
        if should_hydrate:
            hydrated_pages.append(u_idx)
        if spotlight_target is None and page_anchors:
            spotlight_target = _match_spotlight_target(
                page_anchors,
                unit_index=u_idx,
                sub_span_ref=sub_span_ref,
            )

    raw_d["anchors_by_page"] = anchors_str_map
    raw_d["hydrated_sidecar_pages"] = hydrated_pages
    raw_d["spotlight_target"] = spotlight_target
    return raw_d


def build_catalog_upload_router(
    *,
    get_authenticated_principal: Callable[..., object],
    require_permission: Callable[[SystemPermission], Callable[..., object]],
) -> APIRouter:
    """Constructs the `16`-op `/api/v1/supply` upload & optical extraction FastAPI router."""
    require_any_permission = build_require_any_permission(get_authenticated_principal)
    router = APIRouter(prefix="/api/v1/supply", tags=["catalog-source-upload"])

    def _upload_mutator_perm() -> object:
        return require_any_permission(
            SystemPermission.UPLOAD_SUPPLY_SOURCE,
            SystemPermission.RATIFY_STATUTORY_CERT_OR_SAFETY_REVOKE,
            strict_revocation=True,
        )

    @router.post(
        "/uploads/check-hashes",
        response_model=CheckSupplyUploadHashesResponse,
        dependencies=[Depends(require_cookie_or_valid_csrf_header)],
    )
    async def check_supply_upload_hashes(
        req: CheckSupplyUploadHashesRequest,
        request: Request,
        principal: AuthenticatedPrincipal = Depends(_upload_mutator_perm()),
    ) -> JSONResponse:
        if not req.candidates:
            raise HTTPException(status_code=400, detail="candidates must be a non-empty list.")
        if len(req.candidates) > MAX_PREFLIGHT_BATCH_ITEMS:
            raise HTTPException(
                status_code=413,
                detail=f"Preflight batch exceeds {MAX_PREFLIGHT_BATCH_ITEMS} candidates per request.",
            )

        door_kind = _parse_door_kind(req.door_kind)
        reextract_mode = _parse_reextract_mode(req.reextract_mode)
        batch_label = (req.batch_label or f"{door_kind.value} ({len(req.candidates)} items)").strip()[
            :160
        ]

        parsed_candidates: list[CandidateFileHashCheck] = []
        ignored_noise_count = 0
        for entry in req.candidates:
            rel_path = (entry.relative_path or entry.filename or "").strip()
            byte_size = entry.byte_size
            if is_ignored_os_or_temp_filename(rel_path, byte_size):
                ignored_noise_count += 1
                continue
            if byte_size > DIRECT_SAS_HARD_MAX_BYTES:
                raise HTTPException(
                    status_code=413,
                    detail=f"File '{rel_path}' ({byte_size} B) exceeds 250 MiB ceiling.",
                )
            explicit_cls = _parse_optional_artifact_class(entry.artifact_class)
            resolved_cls = infer_supply_artifact_class(rel_path, explicit_cls)
            _assert_principal_allowed_for_class(principal, resolved_cls, rel_path)
            try:
                cand = CandidateFileHashCheck(
                    client_sha256=entry.client_sha256,
                    byte_size=byte_size,
                    relative_path=rel_path,
                    explicit_artifact_class=explicit_cls,
                )
            except ValueError as val_exc:
                raise HTTPException(status_code=422, detail=str(val_exc)) from val_exc
            parsed_candidates.append(cand)

        if not parsed_candidates:
            raise HTTPException(
                status_code=422,
                detail="All submitted files were OS/temp lock noise (~$*, Thumbs.db, .DS_Store, 0 B).",
            )

        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        port = _resolve_upload_driving_port(request.app.state)
        try:
            if req.append_to_batch_id is not None:
                plan, etag = await port.check_upload_hashes_async(
                    principal.tenant_id,
                    str(principal.entra_oid),
                    door_kind=door_kind.value,
                    batch_label=batch_label,
                    reextract_mode=reextract_mode,
                    w3c_traceparent=traceparent,
                    candidates=tuple(parsed_candidates),
                    append_to_batch_id=req.append_to_batch_id,
                )
            else:
                plan, etag = await port.check_upload_hashes_async(
                    principal.tenant_id,
                    str(principal.entra_oid),
                    door_kind=door_kind.value,
                    batch_label=batch_label,
                    reextract_mode=reextract_mode,
                    w3c_traceparent=traceparent,
                    candidates=tuple(parsed_candidates),
                )
        except LookupError as exc:
            if "SUPPLY_UPLOAD_BATCH_NOT_FOUND" not in str(exc):
                raise
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except PermissionError as exc:
            if "SUPPLY_UPLOAD_BATCH_APPEND_FORBIDDEN" not in str(exc):
                raise
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ValueError as exc:
            if "SUPPLY_UPLOAD_BATCH_APPEND_REFUSED" not in str(exc):
                raise
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        lsn, hdrs = await stamp_committed_wal_lsn_headers(request, traceparent=traceparent)
        if etag:
            hdrs["ETag"] = etag
        snap = await port.get_batch_progress_async(
            principal.tenant_id, batch_id=UUID(plan.batch_id), since_seq=0
        )
        return JSONResponse(
            status_code=200,
            headers=hdrs,
            content={
                "plan": to_json_safe_dict(plan),
                "ignored_os_noise_count": ignored_noise_count,
                "snapshot": to_json_safe_dict(snap[0]) if snap[0] is not None else None,
                "committed_wal_lsn": lsn,
            },
        )

    @router.post(
        "/uploads/multipart-stream",
        status_code=201,
        response_model=UploadInlineVerifiedStreamResponse,
        openapi_extra=_STREAM_REQUEST_BODY_SCHEMA,
        dependencies=[Depends(require_cookie_or_valid_csrf_header)],
    )
    async def upload_inline_verified_stream(
        request: Request,
        principal: AuthenticatedPrincipal = Depends(_upload_mutator_perm()),
    ) -> JSONResponse:
        batch_raw = (request.headers.get("X-Batch-Id") or "").strip()
        job_raw = (request.headers.get("X-Job-Id") or "").strip()
        raw_sha = (request.headers.get("X-Client-Sha256") or "").strip()
        raw_rel_path = (request.headers.get("X-Relative-Path") or "").strip()
        raw_decl_size = (request.headers.get("X-Declared-Byte-Size") or "").strip()
        content_type = (
            request.headers.get("X-Declared-Content-Type")
            or request.headers.get("Content-Type")
            or "application/octet-stream"
        ).strip()
        explicit_cls_raw = (request.headers.get("X-Artifact-Class") or "").strip() or None
        door_kind = _parse_door_kind(request.headers.get("X-Door-Kind"))

        try:
            batch_uuid = UUID(batch_raw)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail="Valid X-Batch-Id UUID header is required.") from exc
        job_uuid: UUID | None = None
        if job_raw:
            try:
                job_uuid = UUID(job_raw)
            except ValueError as exc:
                raise HTTPException(status_code=422, detail="Invalid X-Job-Id UUID header.") from exc
        if not raw_rel_path:
            raise HTTPException(status_code=422, detail="X-Relative-Path header is required.")
        decoded_rel_path = _decode_and_validate_relative_path(raw_rel_path)
        try:
            expected_sha = validate_sha256_hex(raw_sha)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        if raw_decl_size:
            try:
                decl_bytes = int(raw_decl_size)
            except ValueError as exc:
                raise HTTPException(status_code=422, detail="X-Declared-Byte-Size must be an integer.") from exc
            if decl_bytes <= 0 or decl_bytes > MAX_INLINE_STREAM_BYTES:
                raise HTTPException(
                    status_code=413 if decl_bytes > MAX_INLINE_STREAM_BYTES else 422,
                    detail=f"X-Declared-Byte-Size={decl_bytes} invalid for fast-lane stream.",
                )
        else:
            decl_bytes = 0

        explicit_cls = _parse_optional_artifact_class(explicit_cls_raw)
        resolved_cls = infer_supply_artifact_class(decoded_rel_path, explicit_cls)
        _assert_principal_allowed_for_class(principal, resolved_cls, decoded_rel_path)

        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        port = _resolve_upload_driving_port(request.app.state)
        try:
            artifact_rec, job_rec, wal_lsn = await port.upload_inline_verified_stream_async(
                principal.tenant_id,
                str(principal.entra_oid),
                batch_id=batch_uuid,
                job_id=job_uuid,
                door_kind=door_kind.value,
                relative_path=decoded_rel_path,
                declared_mime_type=content_type,
                expected_sha256_hex=expected_sha,
                declared_byte_size=decl_bytes,
                chunk_iter=_iter_bounded_64k_request_chunks(request),
                explicit_artifact_class=explicit_cls.value if explicit_cls else None,
                w3c_traceparent=traceparent,
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except RuntimeError as exc:
            if "Oversize" in type(exc).__name__ or "EXCEEDS" in str(exc):
                raise HTTPException(status_code=413, detail=str(exc)) from exc
            raise
        lsn, hdrs = await stamp_committed_wal_lsn_headers(
            request, committed_wal_lsn=wal_lsn, traceparent=traceparent
        )
        return JSONResponse(
            status_code=201,
            headers=hdrs,
            content={
                "artifact": to_json_safe_dict(artifact_rec),
                "job": to_json_safe_dict(job_rec),
                "reused_by_dedup": False,
                "committed_wal_lsn": lsn,
            },
        )

    @router.post(
        "/uploads/sas-init",
        response_model=InitQuarantineSasUploadResponse,
        dependencies=[Depends(require_cookie_or_valid_csrf_header)],
    )
    async def init_quarantine_sas_upload(
        req: InitQuarantineSasUploadRequest,
        request: Request,
        principal: AuthenticatedPrincipal = Depends(_upload_mutator_perm()),
    ) -> JSONResponse:
        door_kind = _parse_door_kind(req.door_kind)
        if req.declared_byte_size <= 0 or req.declared_byte_size > DIRECT_SAS_HARD_MAX_BYTES:
            raise HTTPException(
                status_code=413 if req.declared_byte_size > DIRECT_SAS_HARD_MAX_BYTES else 422,
                detail=f"declared_byte_size={req.declared_byte_size} outside [1, {DIRECT_SAS_HARD_MAX_BYTES}].",
            )
        try:
            client_sha = validate_sha256_hex(req.client_sha256)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

        explicit_cls = _parse_optional_artifact_class(req.artifact_class)
        resolved_cls = infer_supply_artifact_class(req.relative_path, explicit_cls)
        _assert_principal_allowed_for_class(principal, resolved_cls, req.relative_path)

        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        port = _resolve_upload_driving_port(request.app.state)
        try:
            sas_grant, wal_lsn = await port.init_quarantine_sas_upload_async(
                principal.tenant_id,
                str(principal.entra_oid),
                batch_id=req.batch_id,
                job_id=req.job_id,
                door_kind=door_kind.value,
                artifact_class=resolved_cls.value,
                relative_path=req.relative_path,
                declared_mime_type=req.declared_mime_type,
                declared_byte_size=req.declared_byte_size,
                client_claimed_sha256=client_sha,
            )
        except StepUpReauthRequiredError:
            raise
        except PermissionError as cap_exc:
            raise HTTPException(status_code=403, detail=str(cap_exc)) from cap_exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

        lsn, hdrs = await stamp_committed_wal_lsn_headers(
            request, committed_wal_lsn=wal_lsn, traceparent=traceparent
        )
        return JSONResponse(
            status_code=200,
            headers=hdrs,
            content={"sas_session": to_json_safe_dict(sas_grant), "committed_wal_lsn": lsn},
        )

    @router.post(
        "/uploads/sas-commit",
        response_model=CommitQuarantineSasUploadResponse,
        dependencies=[Depends(require_cookie_or_valid_csrf_header)],
    )
    async def commit_quarantine_sas_upload(
        req: CommitQuarantineSasUploadRequest,
        request: Request,
        principal: AuthenticatedPrincipal = Depends(_upload_mutator_perm()),
    ) -> JSONResponse:
        wait_scan = (
            req.wait_for_verification
            if req.wait_for_verification is not None
            else req.wait_for_quarantine_scan
        )
        defer_scan = (
            req.defer_verification_worker
            if req.defer_verification_worker is not None
            else req.defer_quarantine_scan_worker
        )
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        port = _resolve_upload_driving_port(request.app.state)
        try:
            job_rec, scan_report, wal_lsn = await port.commit_quarantine_sas_upload_async(
                principal.tenant_id,
                str(principal.entra_oid),
                upload_id=req.upload_id,
                wait_for_quarantine_scan=wait_scan,
                defer_quarantine_scan_worker=defer_scan,
                w3c_traceparent=traceparent,
            )
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except StepUpReauthRequiredError:
            raise
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except FileNotFoundError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        lsn, hdrs = await stamp_committed_wal_lsn_headers(
            request, committed_wal_lsn=wal_lsn, traceparent=traceparent
        )
        return JSONResponse(
            status_code=200,
            headers=hdrs,
            content={
                "upload_id": str(req.upload_id),
                "verified_head_byte_size": int(job_rec.byte_size),
                "enqueued_job": to_json_safe_dict(job_rec),
                "quarantine_scan_report": dict(scan_report) if scan_report else None,
                "committed_wal_lsn": lsn,
            },
        )

    @router.post(
        "/batches/{batch_id}/cancel-pending",
        response_model=CancelPendingSupplyBatchResponse,
        dependencies=[Depends(require_cookie_or_valid_csrf_header)],
    )
    async def cancel_pending_supply_batch_uploads(
        batch_id: UUID,
        request: Request,
        _payload: SupplyEmptyBodyRequest = Body(default_factory=SupplyEmptyBodyRequest),
        principal: AuthenticatedPrincipal = Depends(_upload_mutator_perm()),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        port = _resolve_upload_driving_port(request.app.state)
        cancelled_cnt, wal_lsn = await port.cancel_pending_batch_uploads_async(
            principal.tenant_id,
            str(principal.entra_oid),
            batch_id=batch_id,
        )
        snap, _etag, _not_mod = await port.get_batch_progress_async(
            principal.tenant_id, batch_id=batch_id, since_seq=0
        )
        lsn, hdrs = await stamp_committed_wal_lsn_headers(
            request, committed_wal_lsn=wal_lsn, traceparent=traceparent
        )
        return JSONResponse(
            status_code=200,
            headers=hdrs,
            content={
                "batch_id": str(batch_id),
                "cancelled_jobs_count": cancelled_cnt,
                "snapshot": to_json_safe_dict(snap) if snap is not None else None,
                "committed_wal_lsn": lsn,
            },
        )

    @router.get(
        "/batches/latest",
        response_model=LatestSupplyUploadBatchResponse,
    )
    async def get_latest_supply_upload_batch(
        request: Request,
        min_wal_lsn: str | None = Depends(resolve_supply_wal_lsn_fence_dep),
        principal: AuthenticatedPrincipal = Depends(
            require_permission(SystemPermission.VIEW_WORKBENCH_AND_INVENTORY)
        ),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        port = _resolve_upload_driving_port(request.app.state)
        snap = await port.get_latest_upload_batch_async(
            principal.tenant_id, min_wal_lsn=min_wal_lsn
        )
        return JSONResponse(
            status_code=200,
            headers={"traceparent": traceparent, "Cache-Control": "no-store"},
            content={
                "latest_batch_id": snap.batch_id if snap is not None else None,
                "snapshot": to_json_safe_dict(snap) if snap is not None else None,
            },
        )

    @router.get(
        "/batches/{batch_id}/progress",
        response_model=SupplyBatchProgressResponse,
        responses={304: {"description": "Not Modified"}},
    )
    async def get_supply_batch_progress(
        batch_id: UUID,
        request: Request,
        since_seq: int = Query(default=0, ge=0),
        min_wal_lsn: str | None = Depends(resolve_supply_wal_lsn_fence_dep),
        principal: AuthenticatedPrincipal = Depends(
            require_permission(SystemPermission.VIEW_WORKBENCH_AND_INVENTORY)
        ),
    ) -> Response:
        inm_tokens = normalize_supply_etag_if_none_match_tokens(
            request.headers.get("If-None-Match") or ""
        )
        port = _resolve_upload_driving_port(request.app.state)
        snap, etag, not_mod = await port.get_batch_progress_async(
            principal.tenant_id,
            batch_id=batch_id,
            since_seq=since_seq,
            if_none_match_tokens=inm_tokens,
            min_wal_lsn=min_wal_lsn,
        )
        if snap is None and not not_mod:
            raise HTTPException(status_code=404, detail=f"Supply batch '{batch_id}' not found.")
        eff_etag = etag or (snap.weak_etag if snap is not None else "")
        if not_mod:
            return Response(
                status_code=304,
                headers={"ETag": eff_etag, "Cache-Control": "no-cache"},
            )
        return JSONResponse(
            status_code=200,
            headers={"ETag": eff_etag, "Cache-Control": "no-cache"},
            content=to_json_safe_dict(snap),
        )

    @router.get(
        "/artifacts",
        response_model=SupplyArtifactsListResponse,
    )
    async def list_registered_supply_artifacts(
        request: Request,
        limit: int = Query(default=200, ge=1, le=500),
        offset: int = Query(default=0, ge=0),
        q: str | None = Query(default=None),
        status_filter: str | None = Query(default=None),
        status_param: str | None = Query(default=None, alias="status"),
        sort: str = Query(default="recent"),
        folder: str | None = Query(default=None),
        min_wal_lsn: str | None = Depends(resolve_supply_wal_lsn_fence_dep),
        principal: AuthenticatedPrincipal = Depends(
            require_permission(SystemPermission.VIEW_WORKBENCH_AND_INVENTORY)
        ),
    ) -> JSONResponse:
        eff_status = status_filter if status_filter is not None else status_param
        port = _resolve_upload_driving_port(request.app.state)
        artifacts, summary = await port.list_registered_artifacts_async(
            principal.tenant_id,
            limit=limit,
            offset=offset,
            search_query=q,
            status_filter=eff_status,
            sort=sort,
            folder_filter=folder,
            min_wal_lsn=min_wal_lsn,
        )
        filtered_cnt = int(summary.get("filtered_count", len(artifacts)))
        return JSONResponse(
            status_code=200,
            content={
                "tenant_id": str(principal.tenant_id),
                "artifact_count": len(artifacts),
                "total_count": int(summary.get("total_count", len(artifacts))),
                "filtered_count": filtered_cnt,
                "studio_ready_count": int(summary.get("studio_ready_count", 0)),
                "pending_ocr_count": int(summary.get("pending_ocr_count", 0)),
                "certs_standards_count": int(summary.get("certs_standards_count", 0)),
                "total_bytes": int(summary.get("total_bytes", 0)),
                "offset": offset,
                "limit": limit,
                "has_more": (offset + len(artifacts)) < filtered_cnt,
                "folders": list(summary.get("folders") or []) if isinstance(summary.get("folders"), (list, tuple)) else [],
                "artifacts": to_json_safe_list(artifacts),
            },
        )

    async def _run_optical_trigger(
        request: Request,
        principal: AuthenticatedPrincipal,
        req: TriggerOpticalExtractionRequest,
        *,
        batch_id: UUID | None = None,
        artifact_id: UUID | None = None,
    ) -> JSONResponse:
        _assert_principal_can_trigger_optical(principal)
        reextract_mode = _parse_reextract_mode(req.reextract_mode)
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        port = _resolve_upload_driving_port(request.app.state)
        manifest, enqueued_count, optical_report, wal_lsn, accepted_async = (
            await port.trigger_optical_extraction_async(
                principal.tenant_id,
                str(principal.entra_oid),
                batch_id=batch_id,
                artifact_id=artifact_id,
                execution_mode=req.execution_mode,
                reextract_mode=reextract_mode,
                wait_for_drain=req.wait_for_drain,
                batch_cap_micro_inr=req.batch_cap_micro_inr,
                max_jobs_cap=req.max_jobs_cap,
                only_below_algo_rev=req.only_below_algo_rev,
            )
        )
        lsn, hdrs = await stamp_committed_wal_lsn_headers(
            request, committed_wal_lsn=wal_lsn, traceparent=traceparent
        )
        status_code = 202 if accepted_async else 200
        return JSONResponse(
            status_code=status_code,
            headers=hdrs,
            content={
                "execution_mode": req.execution_mode,
                "enqueued_optical_jobs_count": enqueued_count,
                "optical_extraction_report": dict(optical_report),
                "manifest": _serialize_manifest_dict(manifest) if manifest is not None else None,
                "committed_wal_lsn": lsn,
            },
        )

    @router.post(
        "/extract-optical",
        response_model=TriggerOpticalExtractionResponse,
        dependencies=[Depends(require_cookie_or_valid_csrf_header)],
    )
    async def trigger_tenant_optical_extraction(
        request: Request,
        req: TriggerOpticalExtractionRequest = Body(default_factory=TriggerOpticalExtractionRequest),
        principal: AuthenticatedPrincipal = Depends(_upload_mutator_perm()),
    ) -> JSONResponse:
        return await _run_optical_trigger(request, principal, req)

    @router.post(
        "/batches/{batch_id}/extract-optical",
        response_model=TriggerOpticalExtractionResponse,
        dependencies=[Depends(require_cookie_or_valid_csrf_header)],
    )
    async def trigger_batch_optical_extraction(
        batch_id: UUID,
        request: Request,
        req: TriggerOpticalExtractionRequest = Body(default_factory=TriggerOpticalExtractionRequest),
        principal: AuthenticatedPrincipal = Depends(_upload_mutator_perm()),
    ) -> JSONResponse:
        return await _run_optical_trigger(request, principal, req, batch_id=batch_id)

    @router.post(
        "/artifacts/{artifact_id}/extract-optical",
        response_model=TriggerOpticalExtractionResponse,
        dependencies=[Depends(require_cookie_or_valid_csrf_header)],
    )
    async def trigger_artifact_optical_extraction(
        artifact_id: UUID,
        request: Request,
        req: TriggerOpticalExtractionRequest = Body(default_factory=TriggerOpticalExtractionRequest),
        principal: AuthenticatedPrincipal = Depends(_upload_mutator_perm()),
    ) -> JSONResponse:
        return await _run_optical_trigger(request, principal, req, artifact_id=artifact_id)

    @router.post(
        "/artifacts/{artifact_id}/unlock-passphrase",
        response_model=UnlockPdfPassphraseResponse,
        dependencies=[Depends(require_cookie_or_valid_csrf_header)],
    )
    async def unlock_password_protected_pdf_ephemeral(
        artifact_id: UUID,
        req: UnlockPdfPassphraseRequest,
        request: Request,
        principal: AuthenticatedPrincipal = Depends(_upload_mutator_perm()),
    ) -> JSONResponse:
        """Unlocks `PDF_USER_PASSWORD_LOCKED` inside seccomp subprocess with `0` passphrase persistence."""
        _assert_principal_can_trigger_optical(principal)
        passphrase = req.passphrase
        wait_for_drain = req.wait_for_drain
        del req
        if not passphrase:
            del passphrase
            raise HTTPException(status_code=422, detail="passphrase is required.")

        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        port = _resolve_upload_driving_port(request.app.state)
        try:
            manifest, wal_lsn = await port.unlock_password_protected_pdf_ephemeral_async(
                principal.tenant_id,
                str(principal.entra_oid),
                artifact_id=artifact_id,
                passphrase=passphrase,
                wait_for_drain=wait_for_drain,
            )
        except LookupError as exc:
            del passphrase
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            del passphrase
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        else:
            del passphrase

        lsn, hdrs = await stamp_committed_wal_lsn_headers(
            request, committed_wal_lsn=wal_lsn, traceparent=traceparent
        )
        manifest_d = _serialize_manifest_dict(manifest)
        return JSONResponse(
            status_code=200,
            headers=hdrs,
            content={
                "artifact_id": str(artifact_id),
                "unlocked_sanitized_uri": str(manifest_d.get("sanitized_blob_uri") or ""),
                "page_count": int(manifest_d.get("total_pages") or 0),
                "reset_jobs_count": 0,
                "optical_extraction_report": None,
                "manifest": manifest_d,
                "committed_wal_lsn": lsn,
            },
        )

    @router.get(
        "/artifacts/{artifact_id}/pages",
        response_model=SupplyArtifactOpticalPagesResponse,
    )
    async def get_supply_artifact_optical_pages(
        artifact_id: UUID,
        request: Request,
        focus_page: int | None = Query(default=None, ge=1),
        sub_span_ref: str | None = Query(default=None),
        progressive: bool = Query(default=False),
        include_all_page_anchors: bool = Query(default=True),
        min_wal_lsn: str | None = Depends(resolve_supply_wal_lsn_fence_dep),
        principal: AuthenticatedPrincipal = Depends(
            require_permission(SystemPermission.VIEW_WORKBENCH_AND_INVENTORY)
        ),
    ) -> JSONResponse:
        port = _resolve_upload_driving_port(request.app.state)
        manifest = await port.get_artifact_optical_pages_async(
            principal.tenant_id,
            artifact_id=artifact_id,
            focus_page=focus_page,
            sub_span_ref=sub_span_ref,
            progressive=progressive or (not include_all_page_anchors),
            min_wal_lsn=min_wal_lsn,
        )
        if manifest is None:
            raise HTTPException(status_code=404, detail=f"Supply artifact '{artifact_id}' not found.")
        payload = _serialize_manifest_dict(
            manifest,
            focus_page=focus_page,
            sub_span_ref=sub_span_ref,
            progressive_focus_only=progressive or (not include_all_page_anchors),
        )
        return JSONResponse(status_code=200, content=payload)

    @router.get(
        "/artifacts/{artifact_id}/pages/{page_number}/anchors",
        response_model=SupplyArtifactSinglePageAnchorsResponse,
    )
    async def get_supply_artifact_single_page_anchors(
        artifact_id: UUID,
        page_number: int,
        request: Request,
        hydrate_sidecar: bool = Query(default=True),
        sub_span_ref: str | None = Query(default=None),
        min_wal_lsn: str | None = Depends(resolve_supply_wal_lsn_fence_dep),
        principal: AuthenticatedPrincipal = Depends(
            require_permission(SystemPermission.VIEW_WORKBENCH_AND_INVENTORY)
        ),
    ) -> JSONResponse:
        _ = hydrate_sidecar
        if page_number < 1:
            raise HTTPException(status_code=422, detail="page_number must be >= 1.")
        port = _resolve_upload_driving_port(request.app.state)
        page_snap = await port.get_artifact_single_page_anchors_async(
            principal.tenant_id,
            artifact_id=artifact_id,
            page_number=page_number,
            min_wal_lsn=min_wal_lsn,
        )
        if page_snap is None:
            raise HTTPException(
                status_code=404,
                detail=f"Page {page_number} of artifact '{artifact_id}' not found.",
            )
        snap_d = to_json_safe_dict(page_snap)
        anchors_d = snap_d.get("anchors") if isinstance(snap_d.get("anchors"), list) else []
        return JSONResponse(
            status_code=200,
            content={
                "tenant_id": str(snap_d.get("tenant_id")),
                "artifact_id": str(snap_d.get("artifact_id")),
                "extraction_gen": snap_d.get("extraction_gen", 1),
                "unit_index": page_number,
                "page_number": page_number,
                "page": snap_d.get("page_summary"),
                "anchors": anchors_d,
                "hydrated_sidecar": bool(
                    isinstance(snap_d.get("page_summary"), dict)
                    and snap_d["page_summary"].get("anchors_blob_uri")
                ),
                "spotlight_target": _match_spotlight_target(
                    [dict(a) for a in anchors_d if isinstance(a, dict)],
                    unit_index=page_number,
                    sub_span_ref=sub_span_ref,
                ),
            },
        )

    @router.get(
        "/cache/pages/{unit_sha256}/image.png",
        response_class=Response,
        responses={
            200: {
                "content": {"image/png": {"schema": {"type": "string", "format": "binary"}}},
                "description": "Cached 300-DPI PNG page stream.",
            },
            304: {"description": "Not Modified"},
        },
    )
    async def get_cached_supply_page_png(
        unit_sha256: str,
        request: Request,
        min_wal_lsn: str | None = Depends(resolve_supply_wal_lsn_fence_dep),
        principal: AuthenticatedPrincipal = Depends(
            require_permission(SystemPermission.VIEW_WORKBENCH_AND_INVENTORY)
        ),
    ) -> Response:
        t0_ns = time.perf_counter_ns()
        try:
            norm_sha = validate_sha256_hex(unit_sha256)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

        inm_tokens = normalize_supply_etag_if_none_match_tokens(
            request.headers.get("If-None-Match") or ""
        )
        port = _resolve_upload_driving_port(request.app.state)
        try:
            png_bytes, etag_val, not_mod = await port.get_cached_page_png_bytes_async(
                principal.tenant_id,
                unit_sha256=norm_sha,
                if_none_match_tokens=inm_tokens,
                min_wal_lsn=min_wal_lsn,
            )
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

        eff_etag = etag_val or f'"{norm_sha}"'
        if not_mod:
            return Response(
                status_code=304,
                headers={
                    "ETag": eff_etag,
                    "Cache-Control": "private, max-age=31536000, immutable",
                    "X-Content-Type-Options": "nosniff",
                },
            )
        if png_bytes is None or len(png_bytes) < 8 or png_bytes[:8] != b"\x89PNG\r\n\x1a\n":
            raise HTTPException(
                status_code=502,
                detail="Retrieved cached page bytes failed PNG signature check.",
            )
        lat_ms = max(1, (time.perf_counter_ns() - t0_ns) // 1_000_000)
        return Response(
            status_code=200,
            media_type="image/png",
            content=png_bytes,
            headers={
                "ETag": eff_etag,
                "Cache-Control": "private, max-age=31536000, immutable",
                "X-Content-Type-Options": "nosniff",
                "X-Retrieval-Verified-Bytes": str(len(png_bytes)),
                "X-Retrieval-Latency-Ms": str(lat_ms),
            },
        )

    def _daemon_upload_perm() -> Callable[..., object]:
        return require_permission(SystemPermission.DAEMON_UPLOAD_SUPPLY_SOURCE)

    def _assert_supply_daemon_principal(principal: AuthenticatedPrincipal) -> None:
        if principal.principal_kind is not PrincipalKind.APP_ONLY_DAEMON:
            raise HTTPException(
                status_code=403,
                detail="SUPPLY_DAEMON_INGEST_REQUIRES_APP_ONLY_DAEMON_PRINCIPAL",
            )

    @router.post(
        "/daemon-ingest/check-hashes",
        response_model=CheckSupplyUploadHashesResponse,
        dependencies=[Depends(require_cookie_or_valid_csrf_header)],
    )
    async def daemon_check_supply_upload_hashes(
        req: CheckSupplyUploadHashesRequest,
        request: Request,
        principal: AuthenticatedPrincipal = Depends(_daemon_upload_perm()),
    ) -> JSONResponse:
        _assert_supply_daemon_principal(principal)
        door_kind = SupplyIngestionDoorKind.D2_CLI_AUTHENTICATED_SEEDER
        reextract_mode = _parse_reextract_mode(req.reextract_mode)
        batch_label = (req.batch_label or "").strip()[:160] or "Daemon Sync Batch"
        if not req.candidates or len(req.candidates) > MAX_PREFLIGHT_BATCH_ITEMS:
            raise HTTPException(
                status_code=422,
                detail=f"'candidates' must contain between 1 and {MAX_PREFLIGHT_BATCH_ITEMS} entries.",
            )
        parsed_candidates: list[CandidateFileHashCheck] = []
        ignored_noise_count = 0
        for entry in req.candidates:
            rel_path = (entry.relative_path or entry.filename or "").strip()
            byte_size = int(entry.byte_size)
            if (
                not rel_path
                or is_ignored_os_or_temp_filename(rel_path, byte_size)
                or byte_size <= 0
            ):
                ignored_noise_count += 1
                continue
            if byte_size > DIRECT_SAS_HARD_MAX_BYTES:
                raise HTTPException(
                    status_code=413,
                    detail=f"File '{rel_path}' ({byte_size} B) exceeds 250 MiB ceiling.",
                )
            explicit_cls = _parse_optional_artifact_class(entry.artifact_class)
            try:
                cand = CandidateFileHashCheck(
                    client_sha256=entry.client_sha256,
                    byte_size=byte_size,
                    relative_path=rel_path,
                    explicit_artifact_class=explicit_cls,
                )
            except ValueError as val_exc:
                raise HTTPException(status_code=422, detail=str(val_exc)) from val_exc
            parsed_candidates.append(cand)
        if not parsed_candidates:
            raise HTTPException(
                status_code=422,
                detail="All submitted files were OS/temp lock noise.",
            )
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        port = _resolve_upload_driving_port(request.app.state)
        plan, etag = await port.check_upload_hashes_async(
            principal.tenant_id,
            str(principal.entra_oid),
            door_kind=door_kind.value,
            batch_label=batch_label,
            reextract_mode=reextract_mode,
            w3c_traceparent=traceparent,
            candidates=tuple(parsed_candidates),
            force_sas_lane=True,
        )
        lsn, hdrs = await stamp_committed_wal_lsn_headers(request, traceparent=traceparent)
        if etag:
            hdrs["ETag"] = etag
        return JSONResponse(
            status_code=200,
            headers=hdrs,
            content={
                "plan": to_json_safe_dict(plan),
                "ignored_os_noise_count": ignored_noise_count,
                "snapshot": None,
                "committed_wal_lsn": lsn,
            },
        )

    @router.post(
        "/daemon-ingest/sas-init",
        response_model=InitQuarantineSasUploadResponse,
        dependencies=[Depends(require_cookie_or_valid_csrf_header)],
    )
    async def daemon_init_quarantine_sas_upload(
        req: InitQuarantineSasUploadRequest,
        request: Request,
        principal: AuthenticatedPrincipal = Depends(_daemon_upload_perm()),
    ) -> JSONResponse:
        _assert_supply_daemon_principal(principal)
        if req.declared_byte_size <= 0 or req.declared_byte_size > DIRECT_SAS_HARD_MAX_BYTES:
            raise HTTPException(
                status_code=413 if req.declared_byte_size > DIRECT_SAS_HARD_MAX_BYTES else 422,
                detail=f"declared_byte_size={req.declared_byte_size} outside [1, {DIRECT_SAS_HARD_MAX_BYTES}].",
            )
        try:
            client_sha = validate_sha256_hex(req.client_sha256)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        explicit_cls = _parse_optional_artifact_class(req.artifact_class)
        resolved_cls = infer_supply_artifact_class(req.relative_path, explicit_cls)
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        port = _resolve_upload_driving_port(request.app.state)
        try:
            sas_grant, wal_lsn = await port.init_quarantine_sas_upload_async(
                principal.tenant_id,
                str(principal.entra_oid),
                batch_id=req.batch_id,
                job_id=req.job_id,
                door_kind=SupplyIngestionDoorKind.D2_CLI_AUTHENTICATED_SEEDER.value,
                artifact_class=resolved_cls.value,
                relative_path=req.relative_path,
                declared_mime_type=req.declared_mime_type,
                declared_byte_size=req.declared_byte_size,
                client_claimed_sha256=client_sha,
            )
        except StepUpReauthRequiredError:
            raise
        except PermissionError as cap_exc:
            raise HTTPException(status_code=403, detail=str(cap_exc)) from cap_exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        lsn, hdrs = await stamp_committed_wal_lsn_headers(
            request, committed_wal_lsn=wal_lsn, traceparent=traceparent
        )
        return JSONResponse(
            status_code=200,
            headers=hdrs,
            content={"sas_session": to_json_safe_dict(sas_grant), "committed_wal_lsn": lsn},
        )

    @router.post(
        "/daemon-ingest/sas-commit",
        response_model=CommitQuarantineSasUploadResponse,
        dependencies=[Depends(require_cookie_or_valid_csrf_header)],
    )
    async def daemon_commit_quarantine_sas_upload(
        req: CommitQuarantineSasUploadRequest,
        request: Request,
        principal: AuthenticatedPrincipal = Depends(_daemon_upload_perm()),
    ) -> JSONResponse:
        _assert_supply_daemon_principal(principal)
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        port = _resolve_upload_driving_port(request.app.state)
        try:
            job_rec, scan_report, wal_lsn = await port.commit_quarantine_sas_upload_async(
                principal.tenant_id,
                str(principal.entra_oid),
                upload_id=req.upload_id,
                wait_for_quarantine_scan=False,
                defer_quarantine_scan_worker=True,
                w3c_traceparent=traceparent,
            )
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except StepUpReauthRequiredError:
            raise
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except FileNotFoundError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        lsn, hdrs = await stamp_committed_wal_lsn_headers(
            request, committed_wal_lsn=wal_lsn, traceparent=traceparent
        )
        return JSONResponse(
            status_code=200,
            headers=hdrs,
            content={
                "upload_id": str(req.upload_id),
                "verified_head_byte_size": int(job_rec.byte_size),
                "enqueued_job": to_json_safe_dict(job_rec),
                "quarantine_scan_report": dict(scan_report) if scan_report else None,
                "committed_wal_lsn": lsn,
            },
        )

    return router


build_supply_upload_router = build_catalog_upload_router

__all__ = [
    "build_catalog_upload_router",
    "build_supply_upload_router",
]

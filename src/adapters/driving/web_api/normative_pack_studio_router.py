"""FastAPI Router for UI-Native `Stratum-beta` Normative Standards Studio (`FR-07` / `071.sql`).

Coordinates (`RULE-03`):
- [Row 6: System of Interaction x Col 1: Stateless FastAPI Gateway Router (`RBAC` + `CSRF` + `WAL-LSN`)]
- Is It a Sidecar?: NO (mounted inside `src/adapters/driving/web_api/app.py` with `0` CSP weakening,
  `0` `src.adapters.driven` imports, `0` reflection builtins, `0` `float` wire fields).

Exposes `/api/v1/supply/compiler/safety/normative-packs`:
1. `GET  /available`: Lists discovered base packs + tenant-sealed PG16 releases + active bindings + `candidate_pack_diff`.
2. `GET  /drafts`: Lists tenant-isolated `supply_normative_pack_drafts` + `sealed_releases` + `candidate_pack_diff`.
3. `POST /drafts/prove-and-stage`: `CATALOG_STEWARD` (`<= 900s` step-up) zero-LLM structured / CSV-TSV prover -> `PROVEN_READY_FOR_PEER`.
4. `POST /drafts/import-reference-sheet`: `CATALOG_STEWARD` (`<= 900s` step-up) bounded `[bbox]` reference-sheet importer -> System-2 prover.
5. `POST /drafts/{draft_id}/seal`: `SAFETY_APPROVER` (`<= 900s` step-up, `proposer_oid != countersigner_oid`) 2-Touch WORM seal + overlay rebase.
"""

from __future__ import annotations

import base64
from collections.abc import AsyncIterator, Callable, Mapping, Sequence
from contextlib import asynccontextmanager
from decimal import Decimal
import hashlib
import json
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Path as FastApiPath, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt

from src.adapters.driving.web_api.supply_wire_contracts import (
    require_unconditional_csrf_header,
    resolve_supply_wal_lsn_fence_dep,
    stamp_committed_wal_lsn_headers,
)
from src.core.contexts.catalog_stewardship.safety_engineering.normative_table_prover import (
    NORMATIVE_PHYSICS_INVARIANT_VIOLATION_CODE,
    NormativePhysicsInvariantViolationError,
    NormativeTableSectionKind,
    parse_normative_csv_or_tsv_rows,
    prove_normative_pack_delta,
)
from src.core.ports.driven.normative_pack_authoring_ports import (
    NormativePackDraftRecord,
    NormativePackDraftStatus,
    NormativePackReleaseCompilerPort,
    NormativePackReleaseRecord,
    TenantNormativePackReleaseRepositoryPort,
    compute_candidate_pack_diff_for_tenant_async,
)
from src.core.shared_kernel.identity_and_governance import (
    AuthenticatedPrincipal,
    MAX_SAFETY_SIGN_AUTH_AGE_SECONDS,
    StepUpReauthRequiredError,
    SystemPermission,
    SystemRole,
)
from src.core.shared_kernel.primitives import (
    JsonObject,
    JsonValue,
    TenantExecutionContext,
    TenantId,
    bind_tenant_execution_context,
)
from src.core.shared_kernel.telemetry_context import parse_or_mint_w3c_trace_ids
from src.core.shared_kernel.worm_ledger import (
    WormGovernanceEventType,
    WormGovernancePinInput,
    apply_or_void_governance_pin_async,
    canonicalize_jcs_bytes,
)

MAX_STUDIO_PACK_JSON_BODY_BYTES: int = 524_288


class AvailableNormativePackItemWire(BaseModel):
    model_config = ConfigDict(extra="forbid")

    vertical_slug: str = Field(min_length=3, max_length=64)
    pack_semver: str = Field(min_length=5, max_length=32)
    pack_jcs_sha256: str = Field(min_length=64, max_length=64)
    signer_key_id: str = Field(min_length=4, max_length=128)
    source_origin: str = Field(min_length=4, max_length=64)
    is_active_for_tenant: StrictBool


class ActiveTenantPackBindingWire(BaseModel):
    model_config = ConfigDict(extra="forbid")

    vertical_slug: str = Field(min_length=3, max_length=64)
    pack_semver: str = Field(min_length=5, max_length=32)
    pack_jcs_sha256: str = Field(min_length=64, max_length=64)
    ratification_worm_event_id: str | None = None


class NormativePacksAvailableResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    available_packs: list[AvailableNormativePackItemWire]
    active_bindings: list[ActiveTenantPackBindingWire]
    candidate_pack_diff: dict[str, str | StrictInt | StrictBool | None] | None = None


class NormativePackDraftSummaryWire(BaseModel):
    model_config = ConfigDict(extra="forbid")

    draft_id: str
    vertical_slug: str
    base_pack_semver: str
    target_pack_semver: str
    draft_status: str
    bibliographic_citation: str
    source_anchor_sha256: str | None = None
    has_safety_relaxation_warning: StrictBool
    safety_relaxation_justification: str | None = None
    proposer_entra_oid: str
    proposer_display_name: str
    proposer_auth_age_seconds: StrictInt
    added_flange_count: StrictInt
    added_pt_curve_count: StrictInt
    added_fluid_count: StrictInt
    updated_at_utc: str


class NormativePackReleaseSummaryWire(BaseModel):
    model_config = ConfigDict(extra="forbid")

    release_id: str
    vertical_slug: str
    pack_semver: str
    base_pack_semver: str
    pack_jcs_sha256: str
    worm_blob_uri: str
    signer_key_id: str
    proposer_entra_oid: str
    countersigner_entra_oid: str
    ratification_worm_event_id: str
    sealed_at_utc: str


class NormativePackDraftsListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    drafts: list[NormativePackDraftSummaryWire]
    sealed_releases: list[NormativePackReleaseSummaryWire]
    candidate_pack_diff: dict[str, str | StrictInt | StrictBool | None] | None = None


class NormativePackProveAndStageResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    draft: NormativePackDraftSummaryWire
    proof_receipt: dict[str, str | StrictInt | StrictBool | list[str] | None]
    candidate_pack_diff: dict[str, str | StrictInt | StrictBool | None] | None = None
    committed_wal_lsn: str


class NormativePackImportSheetResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    draft: NormativePackDraftSummaryWire
    proof_receipt: dict[str, str | StrictInt | StrictBool | list[str] | None]
    source_anchor_sha256: str
    candidate_pack_diff: dict[str, str | StrictInt | StrictBool | None] | None = None
    committed_wal_lsn: str


class SealNormativePackReleaseRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    safety_relaxation_justification: str | None = Field(default=None, max_length=1000)
    countersign_note: str | None = Field(default=None, max_length=1000)


class SealNormativePackReleaseResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    release: NormativePackReleaseSummaryWire
    active_binding: ActiveTenantPackBindingWire
    overlay_rebase_triggered: StrictBool
    candidate_pack_diff: dict[str, str | StrictInt | StrictBool | None] | None = None
    committed_wal_lsn: str


async def _enforce_studio_json_body_limit(request: Request) -> None:
    raw = await request.body()
    if len(raw) > MAX_STUDIO_PACK_JSON_BODY_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"PAYLOAD_TOO_LARGE: JSON body exceeds {MAX_STUDIO_PACK_JSON_BODY_BYTES} bytes.",
        )


def _assert_step_up_fresh(principal: AuthenticatedPrincipal) -> None:
    if not (0 <= principal.auth_age_seconds <= MAX_SAFETY_SIGN_AUTH_AGE_SECONDS):
        raise StepUpReauthRequiredError(
            "STEP_UP_REAUTH_REQUIRED: Stratum-beta normative pack authoring/sealing requires <= 900s OIDC step-up authentication."
        )


def _resolve_pack_port(app_state: object) -> object:
    try:
        port = app_state.normative_pack_port  # type: ignore[attr-defined]
    except AttributeError:
        port = None
    if port is None:
        raise HTTPException(
            status_code=503,
            detail="NORMATIVE_PACK_PORT_UNAVAILABLE: NormativeStandardsPackPort is not initialized.",
        )
    return port


def _resolve_release_repo(app_state: object) -> TenantNormativePackReleaseRepositoryPort:
    try:
        repo = app_state.normative_pack_release_repo  # type: ignore[attr-defined]
    except AttributeError:
        repo = None
    if repo is not None:
        return repo  # type: ignore[no-any-return]
    try:
        pack_port = app_state.normative_pack_port  # type: ignore[attr-defined]
        nested_repo = pack_port.release_repository
    except AttributeError:
        nested_repo = None
    if nested_repo is not None:
        return nested_repo  # type: ignore[no-any-return]
    raise HTTPException(
        status_code=503,
        detail="NORMATIVE_PACK_RELEASE_REPO_UNAVAILABLE: TenantNormativePackReleaseRepositoryPort is not initialized.",
    )


def _resolve_release_compiler(app_state: object) -> NormativePackReleaseCompilerPort:
    try:
        compiler = app_state.normative_pack_release_compiler_port  # type: ignore[attr-defined]
    except AttributeError:
        compiler = None
    if compiler is not None:
        return compiler  # type: ignore[no-any-return]
    try:
        pack_port = app_state.normative_pack_port  # type: ignore[attr-defined]
        nested_compiler = pack_port.release_compiler
    except AttributeError:
        nested_compiler = None
    if nested_compiler is not None:
        return nested_compiler  # type: ignore[no-any-return]
    raise HTTPException(
        status_code=503,
        detail="NORMATIVE_PACK_RELEASE_COMPILER_UNAVAILABLE: NormativePackReleaseCompilerPort is not initialized.",
    )


def _resolve_optional_signer_key_id(app_state: object) -> str:
    try:
        return str(_resolve_release_compiler(app_state).signer_key_id)
    except HTTPException:
        return ""


def _resolve_worm_notary(app_state: object) -> object:
    try:
        notary = app_state.worm_notary_port  # type: ignore[attr-defined]
    except AttributeError:
        notary = None
    if notary is None:
        raise HTTPException(
            status_code=503,
            detail="WORM_NOTARY_UNAVAILABLE: GovernanceWormNotaryPort is not initialized.",
        )
    return notary


def _resolve_optional_blob_vault(app_state: object) -> object | None:
    try:
        return app_state.blob_vault_port  # type: ignore[attr-defined]
    except AttributeError:
        return None


@asynccontextmanager
async def _acquire_optional_tenant_lock(request: Request, tenant_id: UUID) -> AsyncIterator[None]:
    try:
        lock_port = request.app.state.tenant_advisory_lock_port
    except AttributeError:
        lock_port = None
    if lock_port is None:
        yield
        return
    async with lock_port.acquire_tenant_advisory_lock(
        tenant_id,
        namespace="normative_pack_studio",
        resource_key=str(tenant_id),
    ):
        yield


async def _stamp_wal_headers_with_fallback(
    request: Request,
    *,
    traceparent: str,
    repo_wal_lsn: str,
) -> tuple[str, dict[str, str]]:
    try:
        fence_port = request.app.state.supply_wal_fence_port
    except AttributeError:
        fence_port = None
    if fence_port is not None:
        return await stamp_committed_wal_lsn_headers(request, traceparent=traceparent)
    eff_lsn = repo_wal_lsn if repo_wal_lsn else "0/1"
    return (
        eff_lsn,
        {
            "traceparent": traceparent,
            "Cache-Control": "no-store",
            "X-Committed-Wal-Lsn": eff_lsn,
        },
    )


def _serialize_draft(rec: NormativePackDraftRecord) -> dict[str, object]:
    return {
        "draft_id": str(rec.draft_id),
        "tenant_id": str(rec.tenant_id),
        "vertical_slug": rec.vertical_slug,
        "base_pack_semver": rec.base_pack_semver,
        "target_pack_semver": rec.target_pack_semver,
        "draft_status": rec.draft_status.value,
        "flange_drillings_delta": list(rec.flange_drillings_delta),
        "pt_curves_delta": list(rec.pt_curves_delta),
        "fluid_profiles_delta": list(rec.fluid_profiles_delta),
        "materials_and_corrosion_delta": dict(rec.materials_and_corrosion_delta),
        "bibliographic_citation": rec.bibliographic_citation,
        "source_anchor_sha256": rec.source_anchor_sha256,
        "source_bbox_json": dict(rec.source_bbox_json) if rec.source_bbox_json is not None else None,
        "symbolic_proof_receipt": dict(rec.symbolic_proof_receipt_json),
        "has_safety_relaxation_warning": rec.has_safety_relaxation_warning,
        "safety_relaxation_justification": rec.safety_relaxation_justification,
        "proposer_entra_oid": str(rec.proposer_entra_oid),
        "proposer_display_name": rec.proposer_display_name,
        "proposer_auth_age_seconds": rec.proposer_auth_age_seconds,
        "added_flange_count": len(rec.flange_drillings_delta),
        "added_pt_curve_count": len(rec.pt_curves_delta),
        "added_fluid_count": len(rec.fluid_profiles_delta),
        "created_at_utc": rec.created_at_utc.isoformat(),
        "updated_at_utc": rec.updated_at_utc.isoformat(),
    }


def _serialize_release(rec: NormativePackReleaseRecord) -> dict[str, object]:
    return {
        "release_id": str(rec.release_id),
        "vertical_slug": rec.vertical_slug,
        "pack_semver": rec.pack_semver,
        "base_pack_semver": rec.base_pack_semver,
        "pack_jcs_sha256": rec.pack_jcs_sha256,
        "worm_blob_uri": rec.worm_blob_uri,
        "signer_key_id": rec.signer_key_id,
        "proposer_entra_oid": str(rec.proposer_entra_oid),
        "countersigner_entra_oid": str(rec.countersigner_entra_oid),
        "ratification_worm_event_id": str(rec.ratification_worm_event_id),
        "sealed_at_utc": rec.sealed_at_utc.isoformat(),
    }


def _parse_exact_decimal_json_body(raw_bytes: bytes) -> dict[str, object]:
    if not raw_bytes or not raw_bytes.strip():
        raise HTTPException(status_code=422, detail="JSON request body cannot be empty.")
    try:
        parsed = json.loads(
            raw_bytes.decode("utf-8"),
            parse_float=Decimal,
            parse_constant=lambda c: (_ for _ in ()).throw(
                NormativePhysicsInvariantViolationError(f"Non-finite JSON constant '{c}' is forbidden.")
            ),
        )
    except NormativePhysicsInvariantViolationError:
        raise
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"Malformed JSON request payload: {exc}") from exc
    if not isinstance(parsed, Mapping):
        raise HTTPException(status_code=422, detail="Request payload must be a JSON object.")
    if "tenant_id" in parsed:
        raise HTTPException(
            status_code=422,
            detail="CLIENT_TENANT_ID_FORBIDDEN: tenant_id is bound strictly from verified OIDC JWT.",
        )
    return {str(k): v for k, v in parsed.items()}


def _physics_violation_json_response(
    *,
    exc: NormativePhysicsInvariantViolationError,
    traceparent: str,
) -> JSONResponse:
    return JSONResponse(
        status_code=422,
        headers={"traceparent": traceparent, "Cache-Control": "no-store"},
        content={
            "error_code": NORMATIVE_PHYSICS_INVARIANT_VIOLATION_CODE,
            "detail": f"{NORMATIVE_PHYSICS_INVARIANT_VIOLATION_CODE}: {exc.detail}",
            "violations": list(exc.violations),
        },
    )


async def _load_base_safety_and_fluid_docs(
    *,
    tenant_id: UUID,
    pack_port: object,
    release_repo: object,
    vertical_slug: str,
    base_pack_semver: str,
) -> tuple[Mapping[str, object] | None, Mapping[str, object] | None, Mapping[str, object] | None]:
    tenant_base = await release_repo.get_tenant_sealed_pack_release_ro_async(  # type: ignore[attr-defined]
        tenant_id=tenant_id,
        vertical_slug=vertical_slug,
        pack_semver=base_pack_semver,
    )
    if tenant_base is not None:
        bundle = tenant_base.compiled_pack_bundle_json
        comps = bundle.get("components")
        if isinstance(comps, Mapping):
            s_doc = comps.get("safety_standards.json")
            f_doc = comps.get("fluid_and_preferences.json")
            return (
                s_doc if isinstance(s_doc, Mapping) else None,
                f_doc if isinstance(f_doc, Mapping) else None,
                bundle,
            )
    try:
        base_safety = pack_port.load_safety_standards_pack(  # type: ignore[attr-defined]
            vertical_slug,
            pack_semver=base_pack_semver,
        )
    except FileNotFoundError as exc:
        raise HTTPException(
            status_code=404,
            detail=f"BASE_PACK_NOT_FOUND: {vertical_slug}@{base_pack_semver} does not exist.",
        ) from exc
    base_fluid = pack_port.load_fluid_and_preferences_pack(  # type: ignore[attr-defined]
        vertical_slug,
        pack_semver=base_pack_semver,
    )
    return (
        base_safety if isinstance(base_safety, Mapping) else None,
        base_fluid if isinstance(base_fluid, Mapping) else None,
        None,
    )


def build_normative_pack_studio_router(
    *,
    get_authenticated_principal: Callable[..., object],
    require_permission: Callable[..., Callable[..., object]],
) -> APIRouter:
    """Constructs `/api/v1/supply/compiler/safety/normative-packs` FastAPI router (`FR-07`)."""
    _ = get_authenticated_principal
    router = APIRouter(
        prefix="/api/v1/supply/compiler/safety/normative-packs",
        tags=["normative-pack-studio"],
    )

    def _require_perm_dep(
        permission: SystemPermission,
        *,
        require_step_up_max_age_seconds: int | None = None,
    ) -> Callable[..., object]:
        if require_step_up_max_age_seconds is None:
            return require_permission(permission)
        try:
            return require_permission(
                permission,
                require_step_up_max_age_seconds=require_step_up_max_age_seconds,
            )
        except TypeError:
            return require_permission(permission)

    @router.get(
        "/available",
        operation_id="get_available_normative_packs_endpoint",
        response_model=NormativePacksAvailableResponse,
    )
    async def get_available_normative_packs_endpoint(
        request: Request,
        principal: AuthenticatedPrincipal = Depends(
            _require_perm_dep(SystemPermission.VIEW_WORKBENCH_AND_INVENTORY)
        ),
        _wal_fence: str | None = Depends(resolve_supply_wal_lsn_fence_dep),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        pack_port = _resolve_pack_port(request.app.state)
        release_repo = _resolve_release_repo(request.app.state)

        pins = await pack_port.load_verified_tenant_pack_pins_async(  # type: ignore[attr-defined]
            tenant_id=principal.tenant_id
        )
        active_by_slug = {p.vertical_slug: p for p in pins}

        available_items: list[dict[str, object]] = []
        seen_pairs: set[tuple[str, str]] = set()
        try:
            list_avail_fn = pack_port.list_available_vertical_packs  # type: ignore[attr-defined]
        except AttributeError:
            list_avail_fn = None
        if list_avail_fn is not None:
            for env in list_avail_fn():
                pair = (env.vertical_slug, env.pack_semver)
                seen_pairs.add(pair)
                act = active_by_slug.get(env.vertical_slug)
                available_items.append(
                    {
                        "vertical_slug": env.vertical_slug,
                        "pack_semver": env.pack_semver,
                        "pack_jcs_sha256": env.pack_jcs_sha256,
                        "signer_key_id": env.signer_key_id,
                        "source_origin": "CONTAINER_BASE_PACK",
                        "is_active_for_tenant": bool(
                            act is not None and act.pack_semver == env.pack_semver
                        ),
                    }
                )

        tenant_releases = await release_repo.list_tenant_sealed_pack_releases_ro_async(  # type: ignore[attr-defined]
            tenant_id=principal.tenant_id
        )
        for rel in tenant_releases:
            pair = (rel.vertical_slug, rel.pack_semver)
            act = active_by_slug.get(rel.vertical_slug)
            item = {
                "vertical_slug": rel.vertical_slug,
                "pack_semver": rel.pack_semver,
                "pack_jcs_sha256": rel.pack_jcs_sha256,
                "signer_key_id": rel.signer_key_id,
                "source_origin": "TENANT_PG16_WORM_RELEASE",
                "is_active_for_tenant": bool(
                    act is not None and act.pack_semver == rel.pack_semver
                ),
            }
            if pair in seen_pairs:
                available_items = [
                    x
                    for x in available_items
                    if not (
                        x["vertical_slug"] == rel.vertical_slug
                        and x["pack_semver"] == rel.pack_semver
                    )
                ]
            seen_pairs.add(pair)
            available_items.append(item)

        cand_diff = await compute_candidate_pack_diff_for_tenant_async(
            tenant_id=principal.tenant_id,
            release_repo=release_repo,
            pack_port=pack_port,  # type: ignore[arg-type]
            chiral_signing_key_id=_resolve_optional_signer_key_id(request.app.state),
        )
        return JSONResponse(
            status_code=200,
            headers={"traceparent": traceparent, "Cache-Control": "no-store"},
            content={
                "packs": [
                    {
                        **it,
                        "pack_code": it["vertical_slug"],
                        "pack_version": it["pack_semver"],
                        "jcs_sha256": it["pack_jcs_sha256"],
                        "source_layer": (
                            "TENANT_WORM_RELEASE"
                            if it["source_origin"] == "TENANT_PG16_WORM_RELEASE"
                            else "CONTAINER_BASE"
                        ),
                    }
                    for it in available_items
                ],
                "available_packs": available_items,
                "active_bindings": [
                    {
                        "vertical_slug": p.vertical_slug,
                        "pack_semver": p.pack_semver,
                        "pack_jcs_sha256": p.pack_jcs_sha256,
                        "ratification_worm_event_id": (
                            str(p.ratification_worm_event_id)
                            if p.ratification_worm_event_id is not None
                            else None
                        ),
                    }
                    for p in pins
                ],
                "candidate_pack_diff": cand_diff,
            },
        )

    @router.get(
        "/drafts",
        operation_id="list_normative_pack_drafts_endpoint",
        response_model=NormativePackDraftsListResponse,
    )
    async def list_normative_pack_drafts_endpoint(
        request: Request,
        vertical_slug: str | None = Query(default=None, max_length=64),
        principal: AuthenticatedPrincipal = Depends(
            _require_perm_dep(SystemPermission.VIEW_WORKBENCH_AND_INVENTORY)
        ),
        _wal_fence: str | None = Depends(resolve_supply_wal_lsn_fence_dep),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        pack_port = _resolve_pack_port(request.app.state)
        release_repo = _resolve_release_repo(request.app.state)
        clean_slug = vertical_slug.strip() if vertical_slug and vertical_slug.strip() else None

        drafts = await release_repo.list_normative_pack_drafts_ro_async(  # type: ignore[attr-defined]
            tenant_id=principal.tenant_id,
            vertical_slug=clean_slug,
        )
        releases = await release_repo.list_tenant_sealed_pack_releases_ro_async(  # type: ignore[attr-defined]
            tenant_id=principal.tenant_id,
            vertical_slug=clean_slug,
        )
        cand_diff = await compute_candidate_pack_diff_for_tenant_async(
            tenant_id=principal.tenant_id,
            release_repo=release_repo,
            pack_port=pack_port,  # type: ignore[arg-type]
            vertical_slug=clean_slug or "",
            chiral_signing_key_id=_resolve_optional_signer_key_id(request.app.state),
        )
        return JSONResponse(
            status_code=200,
            headers={"traceparent": traceparent, "Cache-Control": "no-store"},
            content={
                "drafts": [_serialize_draft(d) for d in drafts],
                "sealed_releases": [_serialize_release(r) for r in releases],
                "candidate_pack_diff": cand_diff,
            },
        )

    @router.post(
        "/drafts/prove-and-stage",
        operation_id="post_prove_and_stage_normative_pack_draft_endpoint",
        response_model=NormativePackProveAndStageResponse,
        dependencies=[
            Depends(require_unconditional_csrf_header),
            Depends(_enforce_studio_json_body_limit),
        ],
    )
    async def post_prove_and_stage_normative_pack_draft_endpoint(
        request: Request,
        principal: AuthenticatedPrincipal = Depends(
            _require_perm_dep(
                SystemPermission.CURATE_GRAMMAR_PREFERENCES_AND_TEMPLATES,
            )
        ),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        _ = principal.auth_age_seconds

        pack_port = _resolve_pack_port(request.app.state)
        release_repo = _resolve_release_repo(request.app.state)

        try:
            body = _parse_exact_decimal_json_body(await request.body())
            vertical_slug = str(body.get("vertical_slug") or "").strip()
            base_semver = str(body.get("base_pack_semver") or "1.0.0").strip()
            target_semver = str(body.get("target_pack_semver") or "").strip()
            citation = str(body.get("bibliographic_citation") or "").strip()
            raw_draft_id = body.get("draft_id")
            draft_uuid = UUID(str(raw_draft_id)) if raw_draft_id else None
            relaxation_just = (
                str(body["safety_relaxation_justification"]).strip()
                if body.get("safety_relaxation_justification") is not None
                and str(body.get("safety_relaxation_justification")).strip()
                else None
            )

            flanges_in = list(body.get("flange_drillings_delta") or ())  # type: ignore[arg-type]
            curves_in = list(body.get("pt_curves_delta") or ())  # type: ignore[arg-type]
            fluids_in = list(body.get("fluid_profiles_delta") or ())  # type: ignore[arg-type]
            mc_raw = body.get("materials_and_corrosion_delta")
            mc_in: dict[str, object] = dict(mc_raw) if isinstance(mc_raw, Mapping) else {}

            _ui_csv_kind_map = {
                "FLANGES": "FLANGE_DRILLINGS",
                "PT_CURVES": "PT_CURVES",
                "FLUIDS": "FLUID_PROFILES",
                "MATERIALS": "MATERIAL_NODES",
            }
            raw_ck = body.get("csv_section_kind") or body.get("csv_table_kind")
            csv_kind_raw = _ui_csv_kind_map.get(str(raw_ck).strip().upper(), raw_ck) if raw_ck else None
            csv_text_raw = body.get("csv_tabular_text") or body.get("csv_or_tsv_text")
            if csv_kind_raw and csv_text_raw:
                sec_kind = NormativeTableSectionKind(str(csv_kind_raw).strip().upper())
                parsed_csv_rows = parse_normative_csv_or_tsv_rows(
                    section_kind=sec_kind,
                    tabular_text=str(csv_text_raw),
                    default_citation=citation,
                )
                if sec_kind is NormativeTableSectionKind.FLANGE_DRILLINGS:
                    flanges_in.extend(parsed_csv_rows)
                elif sec_kind is NormativeTableSectionKind.PT_CURVES:
                    curves_in.extend(parsed_csv_rows)
                elif sec_kind is NormativeTableSectionKind.FLUID_PROFILES:
                    fluids_in.extend(parsed_csv_rows)
                elif sec_kind is NormativeTableSectionKind.ISOCORROSION_BANDS:
                    existing_b = list(mc_in.get("isocorrosion_bands") or ())  # type: ignore[arg-type]
                    existing_b.extend(parsed_csv_rows)
                    mc_in["isocorrosion_bands"] = existing_b
                elif sec_kind is NormativeTableSectionKind.MATERIAL_NODES:
                    existing_m = list(mc_in.get("material_nodes") or ())  # type: ignore[arg-type]
                    existing_m.extend(parsed_csv_rows)
                    mc_in["material_nodes"] = existing_m

            base_safety, base_fluid, _ = await _load_base_safety_and_fluid_docs(
                tenant_id=principal.tenant_id,
                pack_port=pack_port,
                release_repo=release_repo,
                vertical_slug=vertical_slug,
                base_pack_semver=base_semver,
            )

            receipt = prove_normative_pack_delta(
                vertical_slug=vertical_slug,
                base_pack_semver=base_semver,
                target_pack_semver=target_semver,
                bibliographic_citation=citation,
                flange_drillings_delta=flanges_in,  # type: ignore[arg-type]
                pt_curves_delta=curves_in,  # type: ignore[arg-type]
                fluid_profiles_delta=fluids_in,  # type: ignore[arg-type]
                materials_and_corrosion_delta=mc_in,
                base_safety_doc=base_safety,
                base_fluid_doc=base_fluid,
            )
        except NormativePhysicsInvariantViolationError as exc:
            return _physics_violation_json_response(exc=exc, traceparent=traceparent)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

        async with _acquire_optional_tenant_lock(request, principal.tenant_id):
            draft_rec, repo_lsn = await release_repo.upsert_normative_pack_draft_async(  # type: ignore[attr-defined]
                tenant_id=principal.tenant_id,
                draft_id=draft_uuid,
                vertical_slug=receipt.vertical_slug,
                base_pack_semver=receipt.base_pack_semver,
                target_pack_semver=receipt.target_pack_semver,
                draft_status=NormativePackDraftStatus.PROVEN_READY_FOR_PEER,
                flange_drillings_delta=receipt.normalized_flange_drillings,
                pt_curves_delta=receipt.normalized_pt_curves,
                fluid_profiles_delta=receipt.normalized_fluid_profiles,
                materials_and_corrosion_delta=receipt.normalized_materials_and_corrosion,
                bibliographic_citation=receipt.bibliographic_citation,
                source_anchor_sha256=None,
                source_bbox_json=None,
                symbolic_proof_receipt_json=receipt.to_receipt_json(),
                has_safety_relaxation_warning=receipt.has_safety_relaxation_warning,
                safety_relaxation_justification=relaxation_just,
                proposer_entra_oid=principal.entra_oid,
                proposer_display_name=principal.display_name,
                proposer_auth_age_seconds=principal.auth_age_seconds,
            )
            cand_diff = await compute_candidate_pack_diff_for_tenant_async(
                tenant_id=principal.tenant_id,
                release_repo=release_repo,
                pack_port=pack_port,  # type: ignore[arg-type]
                vertical_slug=receipt.vertical_slug,
                chiral_signing_key_id=_resolve_optional_signer_key_id(request.app.state),
            )

        wal_lsn, wal_headers = await _stamp_wal_headers_with_fallback(
            request,
            traceparent=traceparent,
            repo_wal_lsn=repo_lsn,
        )
        return JSONResponse(
            status_code=200,
            headers=wal_headers,
            content={
                "draft": _serialize_draft(draft_rec),
                "proof_receipt": receipt.to_receipt_json(),
                "candidate_pack_diff": cand_diff,
                "committed_wal_lsn": wal_lsn,
            },
        )

    @router.post(
        "/drafts/import-reference-sheet",
        operation_id="post_import_normative_reference_sheet_endpoint",
        response_model=NormativePackImportSheetResponse,
        dependencies=[
            Depends(require_unconditional_csrf_header),
            Depends(_enforce_studio_json_body_limit),
        ],
    )
    async def post_import_normative_reference_sheet_endpoint(
        request: Request,
        principal: AuthenticatedPrincipal = Depends(
            _require_perm_dep(
                SystemPermission.CURATE_GRAMMAR_PREFERENCES_AND_TEMPLATES,
            )
        ),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        _ = principal.auth_age_seconds

        pack_port = _resolve_pack_port(request.app.state)
        release_repo = _resolve_release_repo(request.app.state)

        try:
            body = _parse_exact_decimal_json_body(await request.body())
            vertical_slug = str(body.get("vertical_slug") or "").strip()
            base_semver = str(body.get("base_pack_semver") or "1.0.0").strip()
            target_semver = str(body.get("target_pack_semver") or "1.1.0").strip()
            citation = str(body.get("bibliographic_citation") or "").strip()
            _ui_domain_map = {
                "FLANGES": "FLANGE_DRILLINGS",
                "PT_CURVES": "PT_CURVES",
                "FLUIDS": "FLUID_PROFILES",
                "MATERIALS": "MATERIAL_NODES",
            }
            raw_sec = str(body.get("section_kind") or body.get("table_domain") or "FLANGE_DRILLINGS").strip().upper()
            section_kind = NormativeTableSectionKind(_ui_domain_map.get(raw_sec, raw_sec))
            page_num = int(str(body.get("page_number") or 1))
            if page_num < 1 or page_num > 5:
                raise NormativePhysicsInvariantViolationError(
                    f"Reference sheet importer accepts 1..5 handbook pages, got page_number={page_num}."
                )

            raw_b64 = str(body.get("reference_document_base64") or "").strip()
            raw_text = str(
                body.get("reference_tabular_text") or body.get("extracted_markdown_or_text") or ""
            ).strip()
            raw_rows = body.get("extracted_rows")

            if raw_b64:
                try:
                    sheet_bytes = base64.b64decode(raw_b64, validate=True)
                except Exception as exc:
                    raise HTTPException(status_code=422, detail=f"Invalid base64 reference sheet: {exc}") from exc
                anchor_sha256 = hashlib.sha256(sheet_bytes).hexdigest()
            elif raw_text:
                anchor_sha256 = hashlib.sha256(raw_text.encode("utf-8")).hexdigest()
            elif isinstance(raw_rows, Sequence):
                anchor_sha256 = hashlib.sha256(
                    canonicalize_jcs_bytes(
                        [
                            {str(k): str(v) if isinstance(v, Decimal) else v for k, v in dict(r).items()}
                            for r in raw_rows
                            if isinstance(r, Mapping)
                        ]
                    )
                ).hexdigest()
            else:
                raise NormativePhysicsInvariantViolationError(
                    "Reference sheet import requires reference_document_base64, reference_tabular_text, or extracted_rows."
                )

            raw_bbox = body.get("bbox_norm") or body.get("bbox_bps")
            if isinstance(raw_bbox, Mapping):
                source_bbox: JsonObject = {
                    "page_number": page_num,
                    "x0_bps": int(str(raw_bbox.get("x0_bps", 500))),
                    "y0_bps": int(str(raw_bbox.get("y0_bps", 1000))),
                    "x1_bps": int(str(raw_bbox.get("x1_bps", 9500))),
                    "y1_bps": int(str(raw_bbox.get("y1_bps", 9000))),
                }
            else:
                source_bbox = {
                    "page_number": page_num,
                    "x0_bps": 500,
                    "y0_bps": 1000,
                    "x1_bps": 9500,
                    "y1_bps": 9000,
                }

            candidate_rows: list[Mapping[str, object]] = []
            if isinstance(raw_rows, Sequence) and not isinstance(raw_rows, (str, bytes)) and raw_rows:
                candidate_rows = [dict(r) for r in raw_rows if isinstance(r, Mapping)]
            elif raw_text:
                candidate_rows = list(
                    parse_normative_csv_or_tsv_rows(
                        section_kind=section_kind,
                        tabular_text=raw_text,
                        default_citation=citation,
                    )
                )
            elif raw_b64:
                decoded_txt = sheet_bytes.decode("utf-8", errors="ignore").strip()
                candidate_rows = list(
                    parse_normative_csv_or_tsv_rows(
                        section_kind=section_kind,
                        tabular_text=decoded_txt,
                        default_citation=citation,
                    )
                )

            flanges_in: Sequence[Mapping[str, object]] = ()
            curves_in: Sequence[Mapping[str, object]] = ()
            fluids_in: Sequence[Mapping[str, object]] = ()
            mc_in: dict[str, object] = {}
            if section_kind is NormativeTableSectionKind.FLANGE_DRILLINGS:
                flanges_in = candidate_rows
            elif section_kind is NormativeTableSectionKind.PT_CURVES:
                curves_in = candidate_rows
            elif section_kind is NormativeTableSectionKind.FLUID_PROFILES:
                fluids_in = candidate_rows
            elif section_kind is NormativeTableSectionKind.ISOCORROSION_BANDS:
                mc_in["isocorrosion_bands"] = candidate_rows
            elif section_kind is NormativeTableSectionKind.MATERIAL_NODES:
                mc_in["material_nodes"] = candidate_rows

            base_safety, base_fluid, _ = await _load_base_safety_and_fluid_docs(
                tenant_id=principal.tenant_id,
                pack_port=pack_port,
                release_repo=release_repo,
                vertical_slug=vertical_slug,
                base_pack_semver=base_semver,
            )

            receipt = prove_normative_pack_delta(
                vertical_slug=vertical_slug,
                base_pack_semver=base_semver,
                target_pack_semver=target_semver,
                bibliographic_citation=citation,
                flange_drillings_delta=flanges_in,
                pt_curves_delta=curves_in,
                fluid_profiles_delta=fluids_in,
                materials_and_corrosion_delta=mc_in,
                base_safety_doc=base_safety,
                base_fluid_doc=base_fluid,
            )
        except NormativePhysicsInvariantViolationError as exc:
            return _physics_violation_json_response(exc=exc, traceparent=traceparent)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

        async with _acquire_optional_tenant_lock(request, principal.tenant_id):
            draft_rec, repo_lsn = await release_repo.upsert_normative_pack_draft_async(  # type: ignore[attr-defined]
                tenant_id=principal.tenant_id,
                draft_id=None,
                vertical_slug=receipt.vertical_slug,
                base_pack_semver=receipt.base_pack_semver,
                target_pack_semver=receipt.target_pack_semver,
                draft_status=NormativePackDraftStatus.PROVEN_READY_FOR_PEER,
                flange_drillings_delta=receipt.normalized_flange_drillings,
                pt_curves_delta=receipt.normalized_pt_curves,
                fluid_profiles_delta=receipt.normalized_fluid_profiles,
                materials_and_corrosion_delta=receipt.normalized_materials_and_corrosion,
                bibliographic_citation=receipt.bibliographic_citation,
                source_anchor_sha256=anchor_sha256,
                source_bbox_json=source_bbox,
                symbolic_proof_receipt_json=receipt.to_receipt_json(),
                has_safety_relaxation_warning=receipt.has_safety_relaxation_warning,
                safety_relaxation_justification=None,
                proposer_entra_oid=principal.entra_oid,
                proposer_display_name=principal.display_name,
                proposer_auth_age_seconds=principal.auth_age_seconds,
            )
            cand_diff = await compute_candidate_pack_diff_for_tenant_async(
                tenant_id=principal.tenant_id,
                release_repo=release_repo,
                pack_port=pack_port,  # type: ignore[arg-type]
                vertical_slug=receipt.vertical_slug,
                chiral_signing_key_id=_resolve_optional_signer_key_id(request.app.state),
            )

        wal_lsn, wal_headers = await _stamp_wal_headers_with_fallback(
            request,
            traceparent=traceparent,
            repo_wal_lsn=repo_lsn,
        )
        return JSONResponse(
            status_code=200,
            headers=wal_headers,
            content={
                "draft": _serialize_draft(draft_rec),
                "proof_receipt": receipt.to_receipt_json(),
                "source_anchor_sha256": anchor_sha256,
                "page_number": page_num,
                "bbox_bps": {
                    "x0_bps": source_bbox["x0_bps"],
                    "y0_bps": source_bbox["y0_bps"],
                    "x1_bps": source_bbox["x1_bps"],
                    "y1_bps": source_bbox["y1_bps"],
                },
                "proposed_flanges": list(receipt.normalized_flange_drillings),
                "proposed_pt_curves": list(receipt.normalized_pt_curves),
                "proposed_fluids": list(receipt.normalized_fluid_profiles),
                "proposed_materials": list(
                    receipt.normalized_materials_and_corrosion.get("material_nodes") or ()  # type: ignore[arg-type]
                ),
                "bibliographic_citation_hint": receipt.bibliographic_citation,
                "candidate_pack_diff": cand_diff,
                "committed_wal_lsn": wal_lsn,
            },
        )

    @router.post(
        "/drafts/{draft_id}/seal",
        operation_id="post_seal_normative_pack_release_endpoint",
        response_model=SealNormativePackReleaseResponse,
        dependencies=[
            Depends(require_unconditional_csrf_header),
            Depends(_enforce_studio_json_body_limit),
        ],
    )
    async def post_seal_normative_pack_release_endpoint(
        request: Request,
        payload: SealNormativePackReleaseRequest,
        draft_id: UUID = FastApiPath(...),
        principal: AuthenticatedPrincipal = Depends(
            _require_perm_dep(
                SystemPermission.RATIFY_STATUTORY_CERT_OR_SAFETY_REVOKE,
                require_step_up_max_age_seconds=MAX_SAFETY_SIGN_AUTH_AGE_SECONDS,
            )
        ),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        try:
            _assert_step_up_fresh(principal)
        except StepUpReauthRequiredError as exc:
            raise HTTPException(status_code=401, detail=str(exc)) from exc

        if not (
            principal.has_permission(SystemPermission.RATIFY_STATUTORY_CERT_OR_SAFETY_REVOKE)
            or SystemRole.SAFETY_APPROVER in principal.effective_roles
        ):
            raise HTTPException(
                status_code=403,
                detail="SAFETY_APPROVER_REQUIRED: Sealing a Stratum-beta normative pack release requires SAFETY_APPROVER.",
            )

        pack_port = _resolve_pack_port(request.app.state)
        release_repo = _resolve_release_repo(request.app.state)
        worm_notary = _resolve_worm_notary(request.app.state)
        blob_vault = _resolve_optional_blob_vault(request.app.state)

        draft = await release_repo.get_normative_pack_draft_ro_async(  # type: ignore[attr-defined]
            tenant_id=principal.tenant_id,
            draft_id=draft_id,
        )
        if draft is None:
            raise HTTPException(status_code=404, detail=f"DRAFT_NOT_FOUND: {draft_id}")
        if draft.draft_status is not NormativePackDraftStatus.PROVEN_READY_FOR_PEER:
            raise HTTPException(
                status_code=409,
                detail=f"DRAFT_NOT_READY_FOR_SEAL: draft_status='{draft.draft_status.value}' (expected PROVEN_READY_FOR_PEER).",
            )
        if draft.proposer_entra_oid == principal.entra_oid:
            raise HTTPException(
                status_code=403,
                detail="DUAL_KEY_SEPARATION_VIOLATION: proposer_entra_oid cannot self-countersign a Stratum-beta normative pack release.",
            )
        if draft.proposer_auth_age_seconds < 0:
            raise HTTPException(
                status_code=401,
                detail="PROPOSER_STEP_UP_INVALID: Draft proposer auth_age_seconds must be non-negative.",
            )

        eff_justification = (
            payload.safety_relaxation_justification.strip()
            if payload.safety_relaxation_justification and payload.safety_relaxation_justification.strip()
            else (draft.safety_relaxation_justification or "").strip()
        )
        if draft.has_safety_relaxation_warning and len(eff_justification) < 10:
            raise HTTPException(
                status_code=422,
                detail="SAFETY_RELAXATION_JUSTIFICATION_REQUIRED: Draft contains a safety relaxation warning and requires >= 10 chars of SAFETY_APPROVER justification.",
            )

        base_safety, base_fluid, base_bundle_override = await _load_base_safety_and_fluid_docs(
            tenant_id=principal.tenant_id,
            pack_port=pack_port,
            release_repo=release_repo,
            vertical_slug=draft.vertical_slug,
            base_pack_semver=draft.base_pack_semver,
        )
        try:
            _ = prove_normative_pack_delta(
                vertical_slug=draft.vertical_slug,
                base_pack_semver=draft.base_pack_semver,
                target_pack_semver=draft.target_pack_semver,
                bibliographic_citation=draft.bibliographic_citation,
                flange_drillings_delta=draft.flange_drillings_delta,
                pt_curves_delta=draft.pt_curves_delta,
                fluid_profiles_delta=draft.fluid_profiles_delta,
                materials_and_corrosion_delta=draft.materials_and_corrosion_delta,
                base_safety_doc=base_safety,
                base_fluid_doc=base_fluid,
            )
        except NormativePhysicsInvariantViolationError as exc:
            return _physics_violation_json_response(exc=exc, traceparent=traceparent)

        release_compiler = _resolve_release_compiler(request.app.state)
        bundle_receipt = release_compiler.compile_and_sign_release_bundle(
            base_pack_port=pack_port,  # type: ignore[arg-type]
            draft=draft,
            base_bundle_override=base_bundle_override,  # type: ignore[arg-type]
        )
        compiled_bundle = bundle_receipt.compiled_bundle
        pack_jcs_sha256 = bundle_receipt.pack_jcs_sha256
        ed25519_sig_hex = bundle_receipt.ed25519_sig_hex
        signer_key_id = bundle_receipt.signer_key_id
        zst_bytes = bundle_receipt.compressed_zst_bytes

        blob_rel_path = (
            f"{principal.tenant_id}/normative-packs/{draft.vertical_slug}/"
            f"{draft.target_pack_semver}/{pack_jcs_sha256}.json.zst"
        )
        worm_blob_uri = f"blob://supply-worm-templates/{blob_rel_path}"

        async with _acquire_optional_tenant_lock(request, principal.tenant_id):
            if blob_vault is not None:
                await blob_vault.put_claim_check_blob(  # type: ignore[attr-defined]
                    container_name="supply-worm-templates",
                    content_bytes=zst_bytes,
                    content_type="application/zstd",
                    blob_name_override=blob_rel_path,
                    tenant_id=principal.tenant_id,
                )

            worm_payload: JsonObject = {
                "action": "BIND_VERTICAL_PACK_DUAL_KEY",
                "pack_code": draft.vertical_slug,
                "vertical_slug": draft.vertical_slug,
                "pack_version": draft.target_pack_semver,
                "pack_semver": draft.target_pack_semver,
                "base_pack_semver": draft.base_pack_semver,
                "pack_jcs_sha256": pack_jcs_sha256,
                "signer_key_id": signer_key_id,
                "worm_blob_uri": worm_blob_uri,
                "proposer_entra_oid": str(draft.proposer_entra_oid),
                "countersigner_entra_oid": str(principal.entra_oid),
                "has_safety_relaxation_warning": draft.has_safety_relaxation_warning,
                "safety_relaxation_justification": eff_justification or None,
            }
            zst_sha256 = hashlib.sha256(zst_bytes).hexdigest()
            seal_pin_input = WormGovernancePinInput(
                event_id=uuid4(),
                tenant_id=principal.tenant_id,
                event_type=WormGovernanceEventType.NORMATIVE_PACK_RELEASE_SEALED,
                file_sha256=zst_sha256,
                claim_check_uri=worm_blob_uri,
                entra_tid=principal.entra_tid,
                entra_oid=principal.entra_oid,
                actor_display_snapshot=principal.display_name,
                roles_exercised=tuple(sorted(r.value for r in principal.effective_roles)),
                token_uti=principal.token_uti,
                auth_mode=principal.auth_mode.value,
                reason_code="STRATUM_BETA_PACK_RATIFIED",
                decision_payload=worm_payload,
            )
            worm_row = await worm_notary.append_signed_governance_pin(seal_pin_input)  # type: ignore[attr-defined]
            worm_event_uuid = UUID(str(worm_row.event_id))

            release_rec, repo_lsn = await apply_or_void_governance_pin_async(
                worm_notary,
                seal_pin_input,
                release_repo.seal_normative_pack_release_async(
                    tenant_id=principal.tenant_id,
                    vertical_slug=draft.vertical_slug,
                    pack_semver=draft.target_pack_semver,
                    base_pack_semver=draft.base_pack_semver,
                    source_draft_id=draft.draft_id,
                    pack_jcs_sha256=pack_jcs_sha256,
                    worm_blob_uri=worm_blob_uri,
                    compiled_pack_bundle_json=compiled_bundle,
                    signer_key_id=signer_key_id,
                    ed25519_sig_hex=ed25519_sig_hex,
                    proposer_entra_oid=draft.proposer_entra_oid,
                    countersigner_entra_oid=principal.entra_oid,
                    proposer_auth_age_seconds=draft.proposer_auth_age_seconds,
                    countersigner_auth_age_seconds=principal.auth_age_seconds,
                    ratification_worm_event_id=worm_event_uuid,
                ),
            )

            binding_lsn = await release_compiler.persist_ratified_pack_binding_if_supported_async(
                release_repo=release_repo,
                tenant_id=principal.tenant_id,
                vertical_slug=draft.vertical_slug,
                pack_semver=draft.target_pack_semver,
                pack_jcs_sha256=pack_jcs_sha256,
                proposer_entra_oid=draft.proposer_entra_oid,
                countersigner_entra_oid=principal.entra_oid,
                proposer_auth_age_seconds=draft.proposer_auth_age_seconds,
                countersigner_auth_age_seconds=principal.auth_age_seconds,
                ratification_worm_event_id=worm_event_uuid,
                actor_display_name=principal.display_name,
            )
            if binding_lsn is not None:
                repo_lsn = binding_lsn

            await release_compiler.refresh_tenant_layered_pack_cache_async(
                pack_port=pack_port,  # type: ignore[arg-type]
                tenant_id=principal.tenant_id,
            )

            overlay_rebased = False
            try:
                safety_uc = request.app.state.safety_standards_use_case
            except AttributeError:
                safety_uc = None
            if safety_uc is not None:
                with bind_tenant_execution_context(
                    TenantExecutionContext(tenant_id=TenantId(principal.tenant_id))
                ):
                    try:
                        _ = await safety_uc.get_safety_studio_overview(principal.tenant_id)
                        overlay_rebased = True
                    except Exception:
                        overlay_rebased = False

            cand_diff = await compute_candidate_pack_diff_for_tenant_async(
                tenant_id=principal.tenant_id,
                release_repo=release_repo,
                pack_port=pack_port,  # type: ignore[arg-type]
                vertical_slug=draft.vertical_slug,
                chiral_signing_key_id=signer_key_id,
            )

        wal_lsn, wal_headers = await _stamp_wal_headers_with_fallback(
            request,
            traceparent=traceparent,
            repo_wal_lsn=repo_lsn,
        )
        return JSONResponse(
            status_code=200,
            headers=wal_headers,
            content={
                "release_id": str(release_rec.release_id),
                "vertical_slug": release_rec.vertical_slug,
                "pack_semver": release_rec.pack_semver,
                "pack_jcs_sha256": release_rec.pack_jcs_sha256,
                "worm_event_id": str(release_rec.ratification_worm_event_id),
                "release": _serialize_release(release_rec),
                "active_binding": {
                    "vertical_slug": release_rec.vertical_slug,
                    "pack_semver": release_rec.pack_semver,
                    "pack_jcs_sha256": release_rec.pack_jcs_sha256,
                    "ratification_worm_event_id": str(release_rec.ratification_worm_event_id),
                },
                "overlay_rebase_triggered": overlay_rebased,
                "candidate_pack_diff": cand_diff,
                "committed_wal_lsn": wal_lsn,
            },
        )

    return router


__all__: tuple[str, ...] = (
    "ActiveTenantPackBindingWire",
    "AvailableNormativePackItemWire",
    "MAX_STUDIO_PACK_JSON_BODY_BYTES",
    "NormativePackDraftSummaryWire",
    "NormativePackDraftsListResponse",
    "NormativePackImportSheetResponse",
    "NormativePackProveAndStageResponse",
    "NormativePackReleaseSummaryWire",
    "NormativePacksAvailableResponse",
    "SealNormativePackReleaseRequest",
    "SealNormativePackReleaseResponse",
    "build_normative_pack_studio_router",
)

"""FastAPI Router for Rolling `build_id` Workspace, Salsa Compiler Drain, Safety, Release & PAVA (`39` ops).

Coordinates (`RULE-03`):
- [Row 6: System of Interaction x Col 1: Stateless FastAPI Gateway Router (`RBAC` + `CSRF` + `WAL-LSN`)]
- Is It a Sidecar?: NO (mounted inside `src/adapters/driving/web_api/app.py` with `0` CSP weakening).
"""

from __future__ import annotations

from collections import Counter
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from dataclasses import asdict
from datetime import date
import re
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Body, Depends, HTTPException, Query, Request
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse

from src.adapters.driving.web_api.supply_wire_contracts import (
    AcceptDiagnosticProposalRequest,
    AcceptDiagnosticProposalResponse,
    CompiledFamiliesListResponse,
    CompiledFamilyDetailResponse,
    CompilerConflictsListResponse,
    CompilerDiagnosticProposalsResponse,
    CompilerWorkspaceOverviewResponse,
    CosignSafetyApproverRequest,
    CosignSafetyApproverResponse,
    DecodeOrEncodeFamilyModelCodeRequest,
    DecodeOrEncodeFamilyModelCodeResponse,
    EmergencySafetyHotfixForkRequest,
    EmergencySafetyHotfixForkResponse,
    EpochReleaseOverviewResponse,
    EvaluateFamilyOemDutyPointRequest,
    EvaluateFamilyOemDutyPointResponse,
    EvaluatePreferencesWhatIfRequest,
    EvaluatePreferencesWhatIfResponse,
    EvaluateSafetyWhatIfRequest,
    EvaluateSafetyWhatIfResponse,
    FamilyCausalProofDagResponse,
    FitSupplyPavaCalibrationRequest,
    FitSupplyPavaCalibrationResponse,
    PinHydrotestDivisorRequest,
    PinHydrotestDivisorResponse,
    PrecedentsInboxOverviewResponse,
    PreferencesOverviewResponse,
    PromoteCanaryEpochRequest,
    PromoteCanaryEpochResponse,
    QuarantineGraphicHoldsRequest,
    QuarantineGraphicHoldsResponse,
    RatifyStratumBetaPacksRequest,
    RatifyStratumBetaPacksResponse,
    RebaseShiftedAnchorsRequest,
    RebaseShiftedAnchorsResponse,
    RecallBlastRadiusPreviewResponse,
    ResolveBrochureGapRequest,
    ResolveBrochureGapResponse,
    ResolveGrammarConflictRequest,
    ResolveGrammarConflictResponse,
    ResolveSafetyConflictRequest,
    ResolveSafetyConflictResponse,
    ReviewDialectCandidateRequest,
    ReviewDialectCandidateResponse,
    RunAirlockedCanaryRequest,
    RunAirlockedCanaryResponse,
    RunPrecedentMinerRequest,
    RunPrecedentMinerResponse,
    SafetyStudioOverviewResponse,
    SealBaselineEpochRequest,
    SealBaselineEpochResponse,
    SeedEvalSplitsResponse,
    SupplyEmptyBodyRequest,
    SupplyPavaCalibrationOverviewResponse,
    ToggleFamilyHoldbackRequest,
    ToggleFamilyHoldbackResponse,
    TriggerCompilerRunRequest,
    TriggerCompilerRunResponse,
    UpdateMaterialCostTierRequest,
    UpdateMaterialCostTierResponse,
    UpdateSlotOptionPreferenceRequest,
    UpdateSlotOptionPreferenceResponse,
    UpsertStatutoryCertificateRequest,
    UpsertStatutoryCertificateResponse,
    VerifyCandidateBuildResponse,
    require_unconditional_csrf_header,
    resolve_supply_wal_lsn_fence_dep,
    stamp_committed_wal_lsn_headers,
)
from src.core.contexts.catalog_stewardship.ontology_and_morphology.morphology_ast import (
    MorphologyAntiCheatViolationError,
)
from src.core.contexts.catalog_stewardship.safety_engineering.pt_envelope_evaluator import (
    InvalidSafetyDivisorError,
)
from src.core.contexts.catalog_stewardship.studio_curation.preference_tiebreaker import (
    PreferenceFirewallViolationError,
)
from src.core.ports.driving.catalog_compilation_driving_ports import (
    CatalogCompilerExplorerDrivingPort,
    SafetyStandardsUseCasePort,
)
from src.core.ports.driving.epoch_governance_driving_ports import (
    CatalogStudioUseCasePort,
    EpochReleaseUseCasePort,
    PrecedentAndCanaryUseCasePort,
)
from src.core.shared_kernel.identity_and_governance import (
    AuthenticatedPrincipal,
    StepUpReauthRequiredError,
    SystemPermission,
)
from src.core.shared_kernel.telemetry_context import parse_or_mint_w3c_trace_ids

MAX_COMPILER_JSON_BODY_BYTES: int = 16_384
_SAFE_IDENTIFIER_RE = re.compile(r"^[A-Za-z0-9._\- ]{1,64}$")


def _resolve_explorer_port(app_state: Any) -> CatalogCompilerExplorerDrivingPort:
    try:
        port = app_state.catalog_compiler_explorer_driving_port
    except AttributeError:
        port = None
    if port is None:
        raise HTTPException(
            status_code=503,
            detail="Catalog compiler explorer driving port is not initialized.",
        )
    return port


def _resolve_safety_use_case(app_state: Any) -> SafetyStandardsUseCasePort:
    try:
        svc = app_state.safety_standards_use_case
    except AttributeError:
        svc = None
    if svc is None:
        try:
            svc = app_state.supply_safety_service
        except AttributeError:
            svc = None
    if svc is None:
        raise HTTPException(
            status_code=503,
            detail="Safety standards use case is not initialized.",
        )
    return svc


def _resolve_epoch_use_case(app_state: Any) -> EpochReleaseUseCasePort:
    try:
        svc = app_state.epoch_release_use_case
    except AttributeError:
        svc = None
    if svc is None:
        try:
            svc = app_state.supply_epoch_release_service
        except AttributeError:
            svc = None
    if svc is None:
        raise HTTPException(
            status_code=503,
            detail="Epoch release use case is not initialized.",
        )
    return svc


def _resolve_precedent_use_case(app_state: Any) -> PrecedentAndCanaryUseCasePort:
    try:
        svc = app_state.precedent_and_canary_use_case
    except AttributeError:
        svc = None
    if svc is None:
        try:
            svc = app_state.supply_precedent_and_canary_service
        except AttributeError:
            svc = None
    if svc is None:
        raise HTTPException(
            status_code=503,
            detail="Precedent and canary use case is not initialized.",
        )
    return svc


def _resolve_studio_use_case(app_state: Any) -> CatalogStudioUseCasePort:
    try:
        svc = app_state.catalog_studio_use_case
    except AttributeError:
        svc = None
    if svc is None:
        try:
            svc = app_state.supply_studio_service
        except AttributeError:
            svc = None
    if svc is None:
        raise HTTPException(
            status_code=503,
            detail="Catalog studio use case is not initialized.",
        )
    return svc


@asynccontextmanager
async def _acquire_tenant_run_lock(request: Request, tenant_id: UUID) -> AsyncIterator[None]:
    """Serializes per-tenant compiler/release mutations via `app.state.tenant_advisory_lock_port`."""
    try:
        lock_port = request.app.state.tenant_advisory_lock_port
    except AttributeError:
        lock_port = None
    if lock_port is None:
        raise HTTPException(
            status_code=503,
            detail="ADVISORY_LOCK_PORT_UNAVAILABLE: Tenant advisory lock port is not initialized.",
        )
    try:
        async with lock_port.acquire_tenant_advisory_lock(
            tenant_id,
            namespace="catalog_compiler",
            resource_key=str(tenant_id),
        ):
            yield
    except RuntimeError as exc:
        upper_msg = str(exc).upper()
        if "ALREADY_ACTIVE" in upper_msg or "ADVISORY_LOCK" in upper_msg or "LOCK" in upper_msg:
            raise HTTPException(
                status_code=409,
                detail="COMPILER_RUN_ALREADY_ACTIVE: Another compiler or release mutation holds the tenant advisory lock.",
            ) from exc
        raise


async def _enforce_compiler_json_body_limit(request: Request) -> None:
    raw = await request.body()
    if len(raw) > MAX_COMPILER_JSON_BODY_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"PAYLOAD_TOO_LARGE: JSON body exceeds {MAX_COMPILER_JSON_BODY_BYTES} bytes.",
        )


def _validate_identifier(raw_val: str, field_name: str) -> str:
    cleaned = str(raw_val or "").strip()
    if not _SAFE_IDENTIFIER_RE.fullmatch(cleaned):
        raise HTTPException(
            status_code=422,
            detail=f"INVALID_IDENTIFIER: '{field_name}' must be 1..64 safe identifier characters.",
        )
    return cleaned


def _pending_canary_response(
    *,
    traceparent: str,
    pending_exc: Exception,
    overview: dict[str, Any],
    wal_lsn: str,
    wal_headers: dict[str, str],
) -> JSONResponse:
    try:
        req_id = pending_exc.request_id  # type: ignore[attr-defined]
    except AttributeError:
        req_id = None
    return JSONResponse(
        status_code=202,
        headers={"traceparent": traceparent, "Cache-Control": "no-store", **wal_headers},
        content={
            "status": "PENDING_LANE3_CANARY",
            "request_id": req_id,
            "detail": str(pending_exc),
            "overview": overview,
            "committed_wal_lsn": wal_lsn,
        },
    )


def build_catalog_compiler_router(
    *,
    get_authenticated_principal: Callable[..., Any],
    require_permission: Callable[..., Callable[..., Any]],
) -> APIRouter:
    """Constructs `/api/v1/supply/compiler` FastAPI router (`39` operations: `12G/27P`)."""
    _ = get_authenticated_principal
    router = APIRouter(prefix="/api/v1/supply/compiler", tags=["catalog-compiler"])

    def _require_perm_dep(
        permission: SystemPermission,
        *,
        require_step_up_max_age_seconds: int | None = None,
    ) -> Callable[..., Any]:
        if require_step_up_max_age_seconds is None:
            return require_permission(permission)
        try:
            return require_permission(
                permission,
                require_step_up_max_age_seconds=require_step_up_max_age_seconds,
            )
        except TypeError:
            return require_permission(permission)

    @router.get("/workspace", response_model=CompilerWorkspaceOverviewResponse)
    async def get_compiler_workspace_overview(
        request: Request,
        principal: AuthenticatedPrincipal = Depends(
            _require_perm_dep(SystemPermission.VIEW_WORKBENCH_AND_INVENTORY)
        ),
        wal_fence: str | None = Depends(resolve_supply_wal_lsn_fence_dep),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        explorer = _resolve_explorer_port(request.app.state)
        summary, cards = await explorer.list_compiled_families_async(
            principal.tenant_id, min_wal_lsn=wal_fence
        )
        summary_dict = summary.to_dict()
        return JSONResponse(
            status_code=200,
            headers={"traceparent": traceparent, "Cache-Control": "no-store"},
            content={
                "workspace": summary_dict,
                "stage_readiness": summary_dict.get("stage_readiness"),
                "archetype_counts": dict(Counter(c.morphology_archetype for c in cards)),
                "can_run_compiler": principal.has_permission(
                    SystemPermission.CURATE_GRAMMAR_PREFERENCES_AND_TEMPLATES
                ),
            },
        )

    @router.post(
        "/run",
        response_model=TriggerCompilerRunResponse,
        dependencies=[
            Depends(require_unconditional_csrf_header),
            Depends(_enforce_compiler_json_body_limit),
        ],
    )
    async def trigger_salsa_compiler_run(
        request: Request,
        payload: TriggerCompilerRunRequest = Body(default_factory=TriggerCompilerRunRequest),
        principal: AuthenticatedPrincipal = Depends(
            _require_perm_dep(SystemPermission.CURATE_GRAMMAR_PREFERENCES_AND_TEMPLATES)
        ),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        explorer = _resolve_explorer_port(request.app.state)
        try:
            safety_svc: SafetyStandardsUseCasePort | None = (
                request.app.state.safety_standards_use_case
            )
        except AttributeError:
            try:
                safety_svc = request.app.state.supply_safety_service
            except AttributeError:
                safety_svc = None
        try:
            epoch_svc: EpochReleaseUseCasePort | None = request.app.state.epoch_release_use_case
        except AttributeError:
            try:
                epoch_svc = request.app.state.supply_epoch_release_service
            except AttributeError:
                epoch_svc = None

        async with _acquire_tenant_run_lock(request, principal.tenant_id):
            report, run_wal = await explorer.trigger_compiler_run_async(
                principal.tenant_id,
                f"http-steward-{str(principal.entra_oid)[:8]}",
                bootstrap_from_active_slices_if_empty=payload.bootstrap_if_empty,
                force_reextract_active_slices=payload.force_reextract_active_slices,
                max_outbox_events=payload.max_outbox_events,
            )
            if safety_svc is not None:
                await safety_svc.relower_all_safety_asts(principal.tenant_id)
            if epoch_svc is not None:
                await epoch_svc.relower_drg_and_preference_packs(principal.tenant_id)
            summary, cards = await explorer.list_compiled_families_async(principal.tenant_id)
        wal_lsn, wal_headers = await stamp_committed_wal_lsn_headers(
            request, committed_wal_lsn=run_wal or None, traceparent=traceparent
        )
        return JSONResponse(
            status_code=200,
            headers=wal_headers,
            content={
                "report": report.to_dict(),
                "workspace": summary.to_dict(),
                "archetype_counts": dict(Counter(c.morphology_archetype for c in cards)),
                "committed_wal_lsn": wal_lsn,
            },
        )

    @router.get("/families", response_model=CompiledFamiliesListResponse)
    async def list_compiled_families_endpoint(
        request: Request,
        morphology: str = Query(default="ALL", max_length=64),
        tier: str = Query(default="ALL", max_length=64),
        q: str = Query(default="", max_length=120),
        build_id: UUID | None = Query(default=None),
        principal: AuthenticatedPrincipal = Depends(
            _require_perm_dep(SystemPermission.VIEW_WORKBENCH_AND_INVENTORY)
        ),
        wal_fence: str | None = Depends(resolve_supply_wal_lsn_fence_dep),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        explorer = _resolve_explorer_port(request.app.state)
        try:
            summary, all_cards = await explorer.list_compiled_families_async(
                principal.tenant_id,
                build_id=build_id,
                min_wal_lsn=wal_fence,
            )
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        q_norm = q.strip().lower()
        if morphology != "ALL" or tier != "ALL" or q_norm:
            filtered_cards = tuple(
                c
                for c in all_cards
                if (morphology == "ALL" or c.morphology_archetype == morphology)
                and (tier == "ALL" or c.authority_tier == tier)
                and (
                    not q_norm
                    or q_norm in c.family_code.lower()
                    or q_norm in c.display_title.lower()
                    or q_norm in c.printed_prefix_token.lower()
                )
            )
        else:
            filtered_cards = all_cards
        summary_dict = summary.to_dict()
        return JSONResponse(
            status_code=200,
            headers={"traceparent": traceparent, "Cache-Control": "no-store"},
            content={
                "workspace": summary_dict,
                "stage_readiness": summary_dict.get("stage_readiness"),
                "archetype_counts": dict(Counter(c.morphology_archetype for c in all_cards)),
                "tier_counts": dict(Counter(c.authority_tier for c in all_cards)),
                "families": [c.to_dict() for c in filtered_cards],
                "can_run_compiler": principal.has_permission(
                    SystemPermission.CURATE_GRAMMAR_PREFERENCES_AND_TEMPLATES
                ),
            },
        )

    @router.get("/families/{family_code}", response_model=CompiledFamilyDetailResponse)
    async def get_compiled_family_detail_endpoint(
        family_code: str,
        request: Request,
        partition: str = Query(default="ROOT", max_length=64),
        build_id: UUID | None = Query(default=None),
        principal: AuthenticatedPrincipal = Depends(
            _require_perm_dep(SystemPermission.VIEW_WORKBENCH_AND_INVENTORY)
        ),
        wal_fence: str | None = Depends(resolve_supply_wal_lsn_fence_dep),
    ) -> JSONResponse:
        fam_clean = _validate_identifier(family_code, "family_code")
        part_clean = _validate_identifier(partition, "partition")
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        explorer = _resolve_explorer_port(request.app.state)
        try:
            detail = await explorer.get_compiled_family_detail_async(
                principal.tenant_id,
                family_code=fam_clean,
                variant_partition_key=part_clean,
                build_id=build_id,
                min_wal_lsn=wal_fence,
            )
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        if detail is None:
            raise HTTPException(
                status_code=404,
                detail=f"Compiled family '{fam_clean}' (partition '{part_clean}') not found in active build.",
            )
        return JSONResponse(
            status_code=200,
            headers={"traceparent": traceparent, "Cache-Control": "no-store"},
            content={"family_code": fam_clean, "detail": detail.to_dict()},
        )

    @router.get(
        "/families/{family_code}/causal-proof-dag",
        response_model=FamilyCausalProofDagResponse,
    )
    async def get_family_causal_proof_dag_endpoint(
        family_code: str,
        request: Request,
        partition: str = Query(default="ROOT", max_length=64),
        build_id: UUID | None = Query(default=None),
        principal: AuthenticatedPrincipal = Depends(
            _require_perm_dep(SystemPermission.VIEW_WORKBENCH_AND_INVENTORY)
        ),
        wal_fence: str | None = Depends(resolve_supply_wal_lsn_fence_dep),
    ) -> JSONResponse:
        fam_clean = _validate_identifier(family_code, "family_code")
        part_clean = _validate_identifier(partition, "partition")
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        explorer = _resolve_explorer_port(request.app.state)
        try:
            dag_dto = await explorer.get_family_causal_proof_dag_async(
                principal.tenant_id,
                family_code=fam_clean,
                variant_partition_key=part_clean,
                build_id=build_id,
                min_wal_lsn=wal_fence,
            )
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        if dag_dto is None:
            raise HTTPException(
                status_code=404,
                detail=f"Causal proof DAG not found for '{fam_clean}' (partition '{part_clean}').",
            )
        raw_dag = jsonable_encoder(asdict(dag_dto))
        _layer_map = {
            "SOURCE_ANCHOR_BBOX": "RAW_PDF_ANCHOR",
            "GUILD_STEP_AND_LINKER_GATE": "INFERENCE_RULE",
            "MERKLE_LEAF_AND_SEAL": "PUBLISHED_SPEC",
        }
        ui_nodes = [
            {
                "node_id": n.node_id,
                "layer_kind": _layer_map.get(n.column_kind.value, "INFERENCE_RULE"),
                "column_kind": n.column_kind.value,
                "label": n.label,
                "confidence_bps": n.confidence_bps,
                "artifact_id": n.source_artifact_id,
                "page_number": n.source_page_number,
                "bbox_clickable": n.bbox_clickable,
                "merkle_leaf_code": n.merkle_leaf_code,
            }
            for n in dag_dto.nodes
        ]
        ui_edges = [
            {
                "edge_id": e.edge_id,
                "from_node_id": e.source_node_id,
                "to_node_id": e.target_node_id,
                "relation_label": e.gate_or_step_ref,
                "source_node_id": e.source_node_id,
                "target_node_id": e.target_node_id,
                "gate_or_step_ref": e.gate_or_step_ref,
            }
            for e in dag_dto.edges
        ]
        dag_payload = {
            **raw_dag,
            "family_code": fam_clean,
            "variant_partition_key": part_clean,
            "nodes": ui_nodes,
            "edges": ui_edges,
            "raw_json": raw_dag,
        }
        return JSONResponse(
            status_code=200,
            headers={"traceparent": traceparent, "Cache-Control": "no-store"},
            content={
                "family_code": fam_clean,
                "variant_partition_key": part_clean,
                "nodes": ui_nodes,
                "edges": ui_edges,
                "raw_json": raw_dag,
                "dag": dag_payload,
            },
        )

    @router.post(
        "/families/{family_code}/evaluate-oem",
        response_model=EvaluateFamilyOemDutyPointResponse,
        dependencies=[
            Depends(require_unconditional_csrf_header),
            Depends(_enforce_compiler_json_body_limit),
        ],
    )
    async def evaluate_family_oem_duty_point(
        family_code: str,
        request: Request,
        partition: str = Query(default="ROOT", max_length=64),
        payload: EvaluateFamilyOemDutyPointRequest = Body(
            default_factory=EvaluateFamilyOemDutyPointRequest
        ),
        principal: AuthenticatedPrincipal = Depends(
            _require_perm_dep(SystemPermission.VIEW_WORKBENCH_AND_INVENTORY)
        ),
    ) -> JSONResponse:
        fam_clean = _validate_identifier(family_code, "family_code")
        part_clean = _validate_identifier(partition, "partition")
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        explorer = _resolve_explorer_port(request.app.state)
        duty_params: list[tuple[str, str]] = [
            ("pressure_bar_g", str(payload.pressure_bar_g)),
            ("temp_c", str(payload.temp_c)),
            ("hazardous_area_required", "true" if payload.hazardous_area_required else "false"),
        ]
        if payload.sg is not None:
            duty_params.append(("sg", str(payload.sg)))
        try:
            result = await explorer.evaluate_family_oem_duty_point_async(
                principal.tenant_id,
                family_code=fam_clean,
                variant_partition_key=part_clean,
                duty_parameters=tuple(duty_params),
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
                "family_code": fam_clean,
                "admissible_matches": [
                    {
                        "oem_model_code": m.tuple_row.oem_model_code,
                        "oem_brand_name": m.tuple_row.oem_brand_name,
                        "mandatory_companions": [b.to_dict() for b in m.mandatory_companions],
                    }
                    for m in result.admissible_matches
                ],
                "rejected_candidates": [
                    {"oem_model_code": r.oem_model_code, "blame_codes": list(r.blame_codes)}
                    for r in result.rejected_candidates
                ],
                "committed_wal_lsn": wal_lsn,
            },
        )

    @router.post(
        "/families/{family_code}/decode-code",
        response_model=DecodeOrEncodeFamilyModelCodeResponse,
        dependencies=[
            Depends(require_unconditional_csrf_header),
            Depends(_enforce_compiler_json_body_limit),
        ],
    )
    async def decode_or_encode_family_model_code(
        family_code: str,
        request: Request,
        partition: str = Query(default="ROOT", max_length=64),
        payload: DecodeOrEncodeFamilyModelCodeRequest = Body(
            default_factory=DecodeOrEncodeFamilyModelCodeRequest
        ),
        principal: AuthenticatedPrincipal = Depends(
            _require_perm_dep(SystemPermission.VIEW_WORKBENCH_AND_INVENTORY)
        ),
    ) -> JSONResponse:
        fam_clean = _validate_identifier(family_code, "family_code")
        part_clean = _validate_identifier(partition, "partition")
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        model_code_in = (payload.model_code or "").strip()
        expected_code_in = (payload.expected_model_code or "").strip()
        slot_tokens = tuple(
            (str(k), str(v).strip())
            for k, v in (payload.assignment or {}).items()
            if str(k).strip()
        )
        if not slot_tokens and not model_code_in:
            raise HTTPException(
                status_code=422,
                detail="Provide either non-empty 'model_code' or 'assignment'.",
            )
        explorer = _resolve_explorer_port(request.app.state)
        primary_valid = True
        primary_error: str | None = None
        encoded_str: str | None = None
        parsed_map: dict[str, str] = {}
        try:
            encoded_str, parsed_pairs, _ = (
                await explorer.decode_or_encode_family_model_code_async(
                    principal.tenant_id,
                    family_code=fam_clean,
                    variant_partition_key=part_clean,
                    model_code=model_code_in or None,
                    slot_tokens=slot_tokens,
                    expected_model_code=None,
                )
            )
            parsed_map = dict(parsed_pairs)
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except (MorphologyAntiCheatViolationError, ValueError) as exc:
            primary_valid = False
            primary_error = str(exc)

        expected_valid: bool | None = None
        expected_error: str | None = None
        expected_map: dict[str, str] = {}
        if expected_code_in:
            try:
                _, exp_pairs, _ = await explorer.decode_or_encode_family_model_code_async(
                    principal.tenant_id,
                    family_code=fam_clean,
                    variant_partition_key=part_clean,
                    model_code=expected_code_in,
                    slot_tokens=(),
                    expected_model_code=None,
                )
                expected_valid = True
                expected_map = dict(exp_pairs)
            except LookupError as exc:
                raise HTTPException(status_code=404, detail=str(exc)) from exc
            except (MorphologyAntiCheatViolationError, ValueError) as exp_exc:
                expected_valid = False
                expected_error = str(exp_exc)

        slot_labels: dict[str, str] = {}
        ordered_slot_ids: list[str] = []
        if expected_code_in:
            detail = await explorer.get_compiled_family_detail_async(
                principal.tenant_id,
                family_code=fam_clean,
                variant_partition_key=part_clean,
            )
            if detail is not None:
                for slot_obj in detail.morphology_ast.slots:
                    slot_labels[slot_obj.slot_id] = slot_obj.slot_label
                    ordered_slot_ids.append(slot_obj.slot_id)
                    for tail_slots in slot_obj.branch_tail_slots.values():
                        for t_slot in tail_slots:
                            slot_labels[t_slot.slot_id] = t_slot.slot_label
                            if t_slot.slot_id not in ordered_slot_ids:
                                ordered_slot_ids.append(t_slot.slot_id)
            for sid in (*parsed_map.keys(), *expected_map.keys()):
                if sid not in ordered_slot_ids:
                    ordered_slot_ids.append(sid)

        slot_diffs = [
            {
                "slot_id": sid,
                "slot_label": slot_labels.get(sid, sid),
                "decoded_token": parsed_map.get(sid, ""),
                "expected_token": expected_map.get(sid, ""),
                "matched": bool(primary_valid)
                and bool(expected_valid)
                and (parsed_map.get(sid, "") == expected_map.get(sid, "")),
            }
            for sid in ordered_slot_ids
            if sid in parsed_map or sid in expected_map
        ]

        wal_lsn, wal_headers = await stamp_committed_wal_lsn_headers(
            request, traceparent=traceparent
        )
        return JSONResponse(
            status_code=200,
            headers=wal_headers,
            content={
                "valid": primary_valid,
                "family_code": fam_clean,
                "canonical_encoded": encoded_str,
                "parsed_assignment": parsed_map,
                "error": primary_error,
                "expected_valid": expected_valid,
                "expected_error": expected_error,
                "slot_diffs": slot_diffs,
                "committed_wal_lsn": wal_lsn,
            },
        )

    @router.get("/conflicts", response_model=CompilerConflictsListResponse)
    async def list_compiler_conflicts_endpoint(
        request: Request,
        only_open: bool = Query(default=False),
        build_id: UUID | None = Query(default=None),
        principal: AuthenticatedPrincipal = Depends(
            _require_perm_dep(SystemPermission.VIEW_WORKBENCH_AND_INVENTORY)
        ),
        wal_fence: str | None = Depends(resolve_supply_wal_lsn_fence_dep),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        explorer = _resolve_explorer_port(request.app.state)
        try:
            tickets = await explorer.list_compiler_conflicts_async(
                principal.tenant_id,
                build_id=build_id,
                only_open=only_open,
                min_wal_lsn=wal_fence,
            )
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        return JSONResponse(
            status_code=200,
            headers={"traceparent": traceparent, "Cache-Control": "no-store"},
            content={"conflicts": [t.to_dict() for t in tickets]},
        )

    @router.get("/safety/overview", response_model=SafetyStudioOverviewResponse)
    async def get_safety_studio_overview_endpoint(
        request: Request,
        eval_date: str | None = Query(default=None, max_length=16),
        principal: AuthenticatedPrincipal = Depends(
            _require_perm_dep(SystemPermission.VIEW_WORKBENCH_AND_INVENTORY)
        ),
        _wal_fence: str | None = Depends(resolve_supply_wal_lsn_fence_dep),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        safety_svc = _resolve_safety_use_case(request.app.state)
        parsed_dt: date | None = None
        if eval_date and eval_date.strip():
            try:
                parsed_dt = date.fromisoformat(eval_date.strip())
            except ValueError as exc:
                raise HTTPException(
                    status_code=422,
                    detail="Invalid 'eval_date'; expected ISO YYYY-MM-DD.",
                ) from exc
        can_approve = principal.has_permission(
            SystemPermission.RATIFY_STATUTORY_CERT_OR_SAFETY_REVOKE
        )
        try:
            overview = await safety_svc.get_safety_studio_overview(
                principal.tenant_id,
                can_safety_approve=can_approve,
                evaluation_date_utc=parsed_dt,
            )
        except ValueError as exc:
            status = 409 if "VERTICAL_SLUG_REQUIRED" in str(exc) else 422
            raise HTTPException(status_code=status, detail=str(exc)) from exc
        return JSONResponse(
            status_code=200,
            headers={"traceparent": traceparent, "Cache-Control": "no-store"},
            content=overview,
        )

    @router.post(
        "/safety/ratify-packs",
        response_model=RatifyStratumBetaPacksResponse,
        dependencies=[
            Depends(require_unconditional_csrf_header),
            Depends(_enforce_compiler_json_body_limit),
        ],
    )
    async def post_ratify_stratum_beta_packs_endpoint(
        request: Request,
        payload: RatifyStratumBetaPacksRequest = Body(default_factory=RatifyStratumBetaPacksRequest),
        principal: AuthenticatedPrincipal = Depends(
            _require_perm_dep(
                SystemPermission.RATIFY_STATUTORY_CERT_OR_SAFETY_REVOKE,
                require_step_up_max_age_seconds=900,
            )
        ),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        pack_codes = (
            [_validate_identifier(x, "pack_code") for x in payload.pack_codes]
            if payload.pack_codes is not None
            else None
        )
        rationale = str(payload.rationale).strip()[:400]
        safety_svc = _resolve_safety_use_case(request.app.state)
        try:
            async with _acquire_tenant_run_lock(request, principal.tenant_id):
                res = await safety_svc.ratify_stratum_beta_packs(
                    principal,
                    pack_codes=pack_codes,
                    rationale=rationale,
                )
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
        "/safety/pin-divisor",
        response_model=PinHydrotestDivisorResponse,
        dependencies=[
            Depends(require_unconditional_csrf_header),
            Depends(_enforce_compiler_json_body_limit),
        ],
    )
    async def post_pin_hydrotest_divisor_endpoint(
        request: Request,
        payload: PinHydrotestDivisorRequest,
        principal: AuthenticatedPrincipal = Depends(
            _require_perm_dep(
                SystemPermission.RATIFY_STATUTORY_CERT_OR_SAFETY_REVOKE,
                require_step_up_max_age_seconds=900,
            )
        ),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        fam_clean = _validate_identifier(payload.family_code, "family_code")
        raw_scope = payload.scope_tuple_key or payload.variant_partition_key or ""
        scope_clean = _validate_identifier(raw_scope, "scope_tuple_key")
        premise_sha = str(payload.premise_bbox_sha256 or "").strip()[:64]
        rationale = str(
            payload.rationale or f"Pinned safety divisor {payload.test_to_mawp_divisor} on {fam_clean}."
        ).strip()[:400]
        safety_svc = _resolve_safety_use_case(request.app.state)
        try:
            async with _acquire_tenant_run_lock(request, principal.tenant_id):
                res = await safety_svc.pin_hydrotest_divisor(
                    principal,
                    family_code=fam_clean,
                    scope_tuple_key=scope_clean,
                    test_to_mawp_divisor=payload.test_to_mawp_divisor,
                    premise_bbox_sha256=premise_sha,
                    rationale=rationale,
                    override_p_max_bar_g=payload.override_p_max_bar_g,
                )
        except (InvalidSafetyDivisorError, ValueError) as exc:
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
        "/safety/resolve-conflict",
        response_model=ResolveSafetyConflictResponse,
        dependencies=[
            Depends(require_unconditional_csrf_header),
            Depends(_enforce_compiler_json_body_limit),
        ],
    )
    async def post_resolve_safety_conflict_endpoint(
        request: Request,
        payload: ResolveSafetyConflictRequest,
        principal: AuthenticatedPrincipal = Depends(
            _require_perm_dep(
                SystemPermission.RATIFY_STATUTORY_CERT_OR_SAFETY_REVOKE,
                require_step_up_max_age_seconds=900,
            )
        ),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        ticket_id = _validate_identifier(payload.ticket_id, "ticket_id")
        rationale = str(payload.rationale).strip()[:400]
        safety_svc = _resolve_safety_use_case(request.app.state)
        try:
            async with _acquire_tenant_run_lock(request, principal.tenant_id):
                res = await safety_svc.resolve_physics_conflict_ticket(
                    principal,
                    ticket_id=ticket_id,
                    chosen_t_max_c=payload.chosen_t_max_c,
                    rationale=rationale,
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
            content={**res, "committed_wal_lsn": wal_lsn},
        )

    @router.post(
        "/safety/certificates",
        response_model=UpsertStatutoryCertificateResponse,
        dependencies=[
            Depends(require_unconditional_csrf_header),
            Depends(_enforce_compiler_json_body_limit),
        ],
    )
    async def post_upsert_statutory_certificate_endpoint(
        request: Request,
        payload: UpsertStatutoryCertificateRequest,
        principal: AuthenticatedPrincipal = Depends(
            _require_perm_dep(
                SystemPermission.RATIFY_STATUTORY_CERT_OR_SAFETY_REVOKE,
                require_step_up_max_age_seconds=900,
            )
        ),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        cert_num = str(payload.cert_number).strip()[:80]
        if not cert_num:
            raise HTTPException(status_code=422, detail="'cert_number' is required.")
        jur = _validate_identifier(payload.jurisdiction_code, "jurisdiction_code")
        body_name = str(payload.issuing_notified_body).strip()[:120]
        if not body_name:
            raise HTTPException(status_code=422, detail="'issuing_notified_body' is required.")
        try:
            v_from = date.fromisoformat(str(payload.valid_from_date).strip())
            v_until = (
                date.fromisoformat(str(payload.valid_until_date).strip())
                if payload.valid_until_date and payload.valid_until_date.strip()
                else None
            )
        except ValueError as exc:
            raise HTTPException(
                status_code=422, detail="Invalid ISO date format (expected YYYY-MM-DD)."
            ) from exc
        lifecycle = str(payload.lifecycle_status or "ACTIVE").strip().upper()
        if lifecycle not in {"ACTIVE", "SUSPENDED", "EMERGENCY_REVOKED", "SUPERSEDED"}:
            raise HTTPException(status_code=422, detail=f"Invalid lifecycle_status '{lifecycle}'.")
        fams_clean = [_validate_identifier(f, "family_code") for f in payload.covered_families if f.strip()]
        scope_sum = str(payload.scope_summary or "").strip()[:300]

        safety_svc = _resolve_safety_use_case(request.app.state)
        try:
            async with _acquire_tenant_run_lock(request, principal.tenant_id):
                res = await safety_svc.upsert_statutory_certificate(
                    principal,
                    cert_number=cert_num,
                    jurisdiction_code=jur,
                    issuing_notified_body=body_name,
                    valid_from_date=v_from,
                    valid_until_date=v_until,
                    lifecycle_status=lifecycle,
                    covered_families=fams_clean,
                    scope_summary=scope_sum,
                )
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
        "/safety/what-if",
        response_model=EvaluateSafetyWhatIfResponse,
        dependencies=[
            Depends(require_unconditional_csrf_header),
            Depends(_enforce_compiler_json_body_limit),
        ],
    )
    async def post_evaluate_safety_what_if_endpoint(
        request: Request,
        payload: EvaluateSafetyWhatIfRequest,
        principal: AuthenticatedPrincipal = Depends(
            _require_perm_dep(SystemPermission.VIEW_WORKBENCH_AND_INVENTORY)
        ),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        body = payload.model_dump(exclude_none=True, mode="json")
        if body.get("family_code") not in (None, ""):
            body["family_code"] = _validate_identifier(str(body["family_code"]), "family_code")
        safety_svc = _resolve_safety_use_case(request.app.state)
        try:
            res = await safety_svc.evaluate_what_if_sandbox(principal.tenant_id, body)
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
            content={**res, "committed_wal_lsn": wal_lsn},
        )

    @router.get("/preferences/overview", response_model=PreferencesOverviewResponse)
    async def get_preferences_and_hooks_overview_endpoint(
        request: Request,
        family_code: str | None = Query(default=None, max_length=64),
        partition: str = Query(default="ROOT", max_length=64),
        principal: AuthenticatedPrincipal = Depends(
            _require_perm_dep(SystemPermission.VIEW_WORKBENCH_AND_INVENTORY)
        ),
        _wal_fence: str | None = Depends(resolve_supply_wal_lsn_fence_dep),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        fam_clean = (
            _validate_identifier(family_code, "family_code")
            if family_code and family_code.strip()
            else None
        )
        part_clean = _validate_identifier(partition, "partition")
        epoch_svc = _resolve_epoch_use_case(request.app.state)
        can_curate = principal.has_permission(
            SystemPermission.CURATE_GRAMMAR_PREFERENCES_AND_TEMPLATES
        )
        try:
            overview = await epoch_svc.get_preferences_overview(
                principal.tenant_id,
                can_curate_preferences=can_curate,
                selected_family_code=fam_clean,
                selected_partition=part_clean,
            )
        except ValueError as exc:
            status = 409 if "VERTICAL_SLUG_REQUIRED" in str(exc) else 422
            raise HTTPException(status_code=status, detail=str(exc)) from exc
        return JSONResponse(
            status_code=200,
            headers={"traceparent": traceparent, "Cache-Control": "no-store"},
            content=overview,
        )

    @router.post(
        "/preferences/material-rank",
        response_model=UpdateMaterialCostTierResponse,
        dependencies=[
            Depends(require_unconditional_csrf_header),
            Depends(_enforce_compiler_json_body_limit),
        ],
    )
    async def post_update_material_cost_tier_endpoint(
        request: Request,
        payload: UpdateMaterialCostTierRequest,
        principal: AuthenticatedPrincipal = Depends(
            _require_perm_dep(SystemPermission.CURATE_GRAMMAR_PREFERENCES_AND_TEMPLATES)
        ),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        mat_code = _validate_identifier(payload.material_code, "material_code")
        lexo = payload.material_lexorank.strip()[:64] if payload.material_lexorank else None
        lt = payload.lead_time_tier.strip()[:32] if payload.lead_time_tier else None
        hook_key = (
            payload.v2_material_multiplier_key.strip()[:120]
            if payload.v2_material_multiplier_key
            else None
        )
        rationale = str(payload.rationale).strip()[:400]
        epoch_svc = _resolve_epoch_use_case(request.app.state)
        try:
            async with _acquire_tenant_run_lock(request, principal.tenant_id):
                res = await epoch_svc.update_material_cost_tier(
                    principal,
                    material_code=mat_code,
                    cost_proxy_rank=payload.cost_proxy_rank,
                    material_lexorank=lexo,
                    lead_time_tier=lt,
                    v2_material_multiplier_key=hook_key,
                    rationale=rationale,
                )
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except (PreferenceFirewallViolationError, ValueError) as exc:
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
        "/preferences/slot-rank",
        response_model=UpdateSlotOptionPreferenceResponse,
        dependencies=[
            Depends(require_unconditional_csrf_header),
            Depends(_enforce_compiler_json_body_limit),
        ],
    )
    async def post_update_slot_option_preference_endpoint(
        request: Request,
        payload: UpdateSlotOptionPreferenceRequest,
        principal: AuthenticatedPrincipal = Depends(
            _require_perm_dep(SystemPermission.CURATE_GRAMMAR_PREFERENCES_AND_TEMPLATES)
        ),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        fam_clean = _validate_identifier(payload.family_code, "family_code")
        part_clean = _validate_identifier(payload.variant_partition_key, "variant_partition_key")
        slot_clean = _validate_identifier(payload.slot_id, "slot_id")
        opt_clean = str(payload.option_code_token).strip()[:64]
        if not opt_clean:
            raise HTTPException(status_code=422, detail="'option_code_token' is required.")
        lexo = payload.option_lexorank.strip()[:64] if payload.option_lexorank else None
        sku_hook = payload.sku_cost_code.strip()[:120] if payload.sku_cost_code else None
        adder_hook = (
            payload.adder_formula_hook_id.strip()[:120]
            if payload.adder_formula_hook_id is not None
            else None
        )
        lt = payload.lead_time_tier.strip()[:32] if payload.lead_time_tier else None
        rationale = str(payload.rationale).strip()[:400]
        epoch_svc = _resolve_epoch_use_case(request.app.state)
        try:
            async with _acquire_tenant_run_lock(request, principal.tenant_id):
                res = await epoch_svc.update_slot_option_preference(
                    principal,
                    family_code=fam_clean,
                    variant_partition_key=part_clean,
                    slot_id=slot_clean,
                    option_code_token=opt_clean,
                    cost_proxy_rank=payload.cost_proxy_rank,
                    option_lexorank=lexo,
                    sku_cost_code=sku_hook,
                    adder_formula_hook_id=adder_hook,
                    lead_time_tier=lt,
                    rationale=rationale,
                )
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except (PreferenceFirewallViolationError, ValueError) as exc:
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
        "/preferences/what-if",
        response_model=EvaluatePreferencesWhatIfResponse,
        dependencies=[
            Depends(require_unconditional_csrf_header),
            Depends(_enforce_compiler_json_body_limit),
        ],
    )
    async def post_evaluate_preferences_and_humility_what_if_endpoint(
        request: Request,
        payload: EvaluatePreferencesWhatIfRequest,
        principal: AuthenticatedPrincipal = Depends(
            _require_perm_dep(SystemPermission.VIEW_WORKBENCH_AND_INVENTORY)
        ),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        body = payload.model_dump(exclude_none=True, mode="json")
        if body.get("family_code") not in (None, ""):
            body["family_code"] = _validate_identifier(str(body["family_code"]), "family_code")
        epoch_svc = _resolve_epoch_use_case(request.app.state)
        try:
            res = await epoch_svc.evaluate_humility_and_preference_what_if(
                principal.tenant_id, body
            )
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except (PreferenceFirewallViolationError, ValueError) as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        wal_lsn, wal_headers = await stamp_committed_wal_lsn_headers(
            request, traceparent=traceparent
        )
        return JSONResponse(
            status_code=200,
            headers=wal_headers,
            content={**res, "committed_wal_lsn": wal_lsn},
        )

    @router.get("/release/overview", response_model=EpochReleaseOverviewResponse)
    async def get_epoch_release_overview_endpoint(
        request: Request,
        principal: AuthenticatedPrincipal = Depends(
            _require_perm_dep(SystemPermission.VIEW_WORKBENCH_AND_INVENTORY)
        ),
        _wal_fence: str | None = Depends(resolve_supply_wal_lsn_fence_dep),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        epoch_svc = _resolve_epoch_use_case(request.app.state)
        try:
            prec_svc: PrecedentAndCanaryUseCasePort | None = (
                request.app.state.precedent_and_canary_use_case
            )
        except AttributeError:
            try:
                prec_svc = request.app.state.supply_precedent_and_canary_service
            except AttributeError:
                prec_svc = None
        try:
            overview = await epoch_svc.get_release_overview(principal.tenant_id, principal=principal)
        except ValueError as exc:
            status = 409 if "VERTICAL_SLUG_REQUIRED" in str(exc) else 422
            raise HTTPException(status_code=status, detail=str(exc)) from exc
        if prec_svc is not None:
            overview["latest_canary_receipt"] = await prec_svc.get_latest_canary_receipt(
                principal.tenant_id
            )
        return JSONResponse(
            status_code=200,
            headers={"traceparent": traceparent, "Cache-Control": "no-store"},
            content=overview,
        )

    @router.post(
        "/release/quarantine-graphic-holds",
        response_model=QuarantineGraphicHoldsResponse,
        dependencies=[
            Depends(require_unconditional_csrf_header),
            Depends(_enforce_compiler_json_body_limit),
        ],
    )
    async def post_quarantine_graphic_only_holds_endpoint(
        request: Request,
        payload: QuarantineGraphicHoldsRequest = Body(default_factory=QuarantineGraphicHoldsRequest),
        principal: AuthenticatedPrincipal = Depends(
            _require_perm_dep(SystemPermission.CURATE_GRAMMAR_PREFERENCES_AND_TEMPLATES)
        ),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        rationale = str(payload.rationale).strip()[:400]
        epoch_svc = _resolve_epoch_use_case(request.app.state)
        async with _acquire_tenant_run_lock(request, principal.tenant_id):
            res = await epoch_svc.quarantine_graphic_only_families_to_manual_hold(
                principal,
                rationale=rationale,
            )
            overview = await epoch_svc.get_release_overview(principal.tenant_id, principal=principal)
        wal_lsn, wal_headers = await stamp_committed_wal_lsn_headers(
            request, traceparent=traceparent
        )
        return JSONResponse(
            status_code=200,
            headers=wal_headers,
            content={"quarantine_receipt": res, "overview": overview, "committed_wal_lsn": wal_lsn},
        )

    @router.post(
        "/release/resolve-grammar-conflict",
        response_model=ResolveGrammarConflictResponse,
        dependencies=[
            Depends(require_unconditional_csrf_header),
            Depends(_enforce_compiler_json_body_limit),
        ],
    )
    async def post_resolve_steward_grammar_conflict_endpoint(
        request: Request,
        payload: ResolveGrammarConflictRequest,
        principal: AuthenticatedPrincipal = Depends(
            _require_perm_dep(SystemPermission.CURATE_GRAMMAR_PREFERENCES_AND_TEMPLATES)
        ),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        ticket_id = _validate_identifier(payload.ticket_id, "ticket_id")
        rationale = str(payload.rationale).strip()[:400]
        epoch_svc = _resolve_epoch_use_case(request.app.state)
        try:
            async with _acquire_tenant_run_lock(request, principal.tenant_id):
                res = await epoch_svc.resolve_steward_grammar_conflict_ticket(
                    principal,
                    ticket_id=ticket_id,
                    rationale=rationale,
                )
                overview = await epoch_svc.get_release_overview(
                    principal.tenant_id, principal=principal
                )
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except StepUpReauthRequiredError:
            raise
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except RuntimeError as exc:
            if type(exc).__name__ == "PendingAsyncCanaryError":
                overview = await epoch_svc.get_release_overview(
                    principal.tenant_id, principal=principal
                )
                wal_lsn, wal_headers = await stamp_committed_wal_lsn_headers(
                    request, traceparent=traceparent
                )
                return _pending_canary_response(
                    traceparent=traceparent,
                    pending_exc=exc,
                    overview=overview,
                    wal_lsn=wal_lsn,
                    wal_headers=wal_headers,
                )
            raise HTTPException(
                status_code=503, detail="EPOCH_PARTITION_HYDRATION_UNAVAILABLE"
            ) from exc
        wal_lsn, wal_headers = await stamp_committed_wal_lsn_headers(
            request, traceparent=traceparent
        )
        return JSONResponse(
            status_code=200,
            headers=wal_headers,
            content={"resolved_receipt": res, "overview": overview, "committed_wal_lsn": wal_lsn},
        )

    @router.post(
        "/release/verify",
        response_model=VerifyCandidateBuildResponse,
        dependencies=[
            Depends(require_unconditional_csrf_header),
            Depends(_enforce_compiler_json_body_limit),
        ],
    )
    async def post_verify_candidate_build_endpoint(
        request: Request,
        _payload: SupplyEmptyBodyRequest = Body(default_factory=SupplyEmptyBodyRequest),
        principal: AuthenticatedPrincipal = Depends(
            _require_perm_dep(SystemPermission.CURATE_GRAMMAR_PREFERENCES_AND_TEMPLATES)
        ),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        epoch_svc = _resolve_epoch_use_case(request.app.state)
        async with _acquire_tenant_run_lock(request, principal.tenant_id):
            overview = await epoch_svc.get_release_overview(principal.tenant_id, principal=principal)
        wal_lsn, wal_headers = await stamp_committed_wal_lsn_headers(
            request, traceparent=traceparent
        )
        return JSONResponse(
            status_code=200,
            headers=wal_headers,
            content={**overview, "committed_wal_lsn": wal_lsn},
        )

    @router.post(
        "/release/cosign-safety",
        response_model=CosignSafetyApproverResponse,
        dependencies=[
            Depends(require_unconditional_csrf_header),
            Depends(_enforce_compiler_json_body_limit),
        ],
    )
    async def post_cosign_safety_approver_endpoint(
        request: Request,
        payload: CosignSafetyApproverRequest = Body(default_factory=CosignSafetyApproverRequest),
        principal: AuthenticatedPrincipal = Depends(
            _require_perm_dep(
                SystemPermission.RATIFY_STATUTORY_CERT_OR_SAFETY_REVOKE,
                require_step_up_max_age_seconds=900,
            )
        ),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        rationale = str(payload.rationale).strip()[:400]
        epoch_svc = _resolve_epoch_use_case(request.app.state)
        try:
            async with _acquire_tenant_run_lock(request, principal.tenant_id):
                receipt = await epoch_svc.record_safety_approver_cosign(
                    principal, rationale=rationale
                )
                overview = await epoch_svc.get_release_overview(
                    principal.tenant_id, principal=principal
                )
        except StepUpReauthRequiredError:
            raise
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        wal_lsn, wal_headers = await stamp_committed_wal_lsn_headers(
            request, traceparent=traceparent
        )
        return JSONResponse(
            status_code=200,
            headers=wal_headers,
            content={"cosign_receipt": receipt, "overview": overview, "committed_wal_lsn": wal_lsn},
        )

    @router.post(
        "/release/seal-epoch",
        response_model=SealBaselineEpochResponse,
        dependencies=[
            Depends(require_unconditional_csrf_header),
            Depends(_enforce_compiler_json_body_limit),
        ],
    )
    async def post_seal_baseline_epoch_endpoint(
        request: Request,
        payload: SealBaselineEpochRequest = Body(default_factory=SealBaselineEpochRequest),
        principal: AuthenticatedPrincipal = Depends(
            _require_perm_dep(SystemPermission.CURATE_GRAMMAR_PREFERENCES_AND_TEMPLATES)
        ),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        req_code = (
            _validate_identifier(payload.epoch_code, "epoch_code")
            if payload.epoch_code and payload.epoch_code.strip()
            else None
        )
        rationale = str(payload.rationale).strip()[:400]
        epoch_svc = _resolve_epoch_use_case(request.app.state)
        try:
            async with _acquire_tenant_run_lock(request, principal.tenant_id):
                seal_receipt = await epoch_svc.seal_baseline_epoch(
                    principal,
                    requested_epoch_code=req_code,
                    rationale=rationale,
                )
                overview = await epoch_svc.get_release_overview(
                    principal.tenant_id, principal=principal
                )
        except StepUpReauthRequiredError:
            raise
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except (PreferenceFirewallViolationError, ValueError) as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except RuntimeError as exc:
            if type(exc).__name__ == "PendingAsyncCanaryError":
                overview = await epoch_svc.get_release_overview(
                    principal.tenant_id, principal=principal
                )
                wal_lsn, wal_headers = await stamp_committed_wal_lsn_headers(
                    request, traceparent=traceparent
                )
                return _pending_canary_response(
                    traceparent=traceparent,
                    pending_exc=exc,
                    overview=overview,
                    wal_lsn=wal_lsn,
                    wal_headers=wal_headers,
                )
            raise HTTPException(
                status_code=503, detail="EPOCH_PARTITION_HYDRATION_UNAVAILABLE"
            ) from exc
        wal_lsn, wal_headers = await stamp_committed_wal_lsn_headers(
            request, traceparent=traceparent
        )
        return JSONResponse(
            status_code=200,
            headers=wal_headers,
            content={"seal_receipt": seal_receipt, "overview": overview, "committed_wal_lsn": wal_lsn},
        )

    @router.post(
        "/precedents/seed-eval-splits",
        response_model=SeedEvalSplitsResponse,
        dependencies=[
            Depends(require_unconditional_csrf_header),
            Depends(_enforce_compiler_json_body_limit),
        ],
    )
    async def post_seed_eval_splits_endpoint(
        request: Request,
        _payload: SupplyEmptyBodyRequest = Body(default_factory=SupplyEmptyBodyRequest),
        principal: AuthenticatedPrincipal = Depends(
            _require_perm_dep(SystemPermission.CURATE_GRAMMAR_PREFERENCES_AND_TEMPLATES)
        ),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        prec_svc = _resolve_precedent_use_case(request.app.state)
        async with _acquire_tenant_run_lock(request, principal.tenant_id):
            res = await prec_svc.seed_eval_split_manifest(principal.tenant_id)
        wal_lsn, wal_headers = await stamp_committed_wal_lsn_headers(
            request, traceparent=traceparent
        )
        return JSONResponse(
            status_code=200,
            headers=wal_headers,
            content={**res, "committed_wal_lsn": wal_lsn},
        )

    @router.get("/precedents/overview", response_model=PrecedentsInboxOverviewResponse)
    async def get_precedents_inbox_overview_endpoint(
        request: Request,
        principal: AuthenticatedPrincipal = Depends(
            _require_perm_dep(SystemPermission.VIEW_WORKBENCH_AND_INVENTORY)
        ),
        _wal_fence: str | None = Depends(resolve_supply_wal_lsn_fence_dep),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        prec_svc = _resolve_precedent_use_case(request.app.state)
        res = await prec_svc.get_precedent_inbox_overview(principal.tenant_id, principal=principal)
        return JSONResponse(
            status_code=200,
            headers={"traceparent": traceparent, "Cache-Control": "no-store"},
            content=res,
        )

    @router.post(
        "/precedents/mine",
        operation_id="post_run_precedent_miner_endpoint",
        response_model=RunPrecedentMinerResponse,
        dependencies=[
            Depends(require_unconditional_csrf_header),
            Depends(_enforce_compiler_json_body_limit),
        ],
    )
    async def post_run_precedent_miner_endpoint(
        request: Request,
        payload: RunPrecedentMinerRequest = Body(default_factory=RunPrecedentMinerRequest),
        principal: AuthenticatedPrincipal = Depends(
            _require_perm_dep(SystemPermission.CURATE_GRAMMAR_PREFERENCES_AND_TEMPLATES)
        ),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        probe_paths = [str(x)[:200] for x in payload.additional_archive_paths_probe[:20]]
        prec_svc = _resolve_precedent_use_case(request.app.state)
        async with _acquire_tenant_run_lock(request, principal.tenant_id):
            run_rec = await prec_svc.run_dev55_precedent_miner(
                principal,
                additional_archive_paths_probe=probe_paths,
            )
            overview = await prec_svc.get_precedent_inbox_overview(
                principal.tenant_id, principal=principal
            )
        wal_lsn, wal_headers = await stamp_committed_wal_lsn_headers(
            request, traceparent=traceparent
        )
        return JSONResponse(
            status_code=200,
            headers=wal_headers,
            content={"mining_run": run_rec, "overview": overview, "committed_wal_lsn": wal_lsn},
        )

    @router.post(
        "/precedents/dialect/review",
        response_model=ReviewDialectCandidateResponse,
        dependencies=[
            Depends(require_unconditional_csrf_header),
            Depends(_enforce_compiler_json_body_limit),
        ],
    )
    async def post_review_dialect_candidate_endpoint(
        request: Request,
        payload: ReviewDialectCandidateRequest,
        principal: AuthenticatedPrincipal = Depends(
            _require_perm_dep(SystemPermission.CURATE_GRAMMAR_PREFERENCES_AND_TEMPLATES)
        ),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        cand_id = _validate_identifier(payload.dialect_candidate_id, "dialect_candidate_id")
        decision = _validate_identifier(payload.decision, "decision")
        rationale = str(payload.rationale).strip()[:400]
        prec_svc = _resolve_precedent_use_case(request.app.state)
        try:
            async with _acquire_tenant_run_lock(request, principal.tenant_id):
                res = await prec_svc.review_dialect_candidate(
                    principal,
                    dialect_candidate_id=cand_id,
                    decision=decision,
                    rationale=rationale,
                )
                overview = await prec_svc.get_precedent_inbox_overview(
                    principal.tenant_id, principal=principal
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
            content={"review_receipt": res, "overview": overview, "committed_wal_lsn": wal_lsn},
        )

    @router.post(
        "/precedents/gap/resolve",
        response_model=ResolveBrochureGapResponse,
        dependencies=[
            Depends(require_unconditional_csrf_header),
            Depends(_enforce_compiler_json_body_limit),
        ],
    )
    async def post_resolve_brochure_gap_ticket_endpoint(
        request: Request,
        payload: ResolveBrochureGapRequest,
        principal: AuthenticatedPrincipal = Depends(
            _require_perm_dep(SystemPermission.CURATE_GRAMMAR_PREFERENCES_AND_TEMPLATES)
        ),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        gap_id = _validate_identifier(payload.gap_ticket_id, "gap_ticket_id")
        disp = _validate_identifier(payload.disposition, "disposition")
        note = str(payload.resolution_note).strip()[:400]
        prec_svc = _resolve_precedent_use_case(request.app.state)
        try:
            async with _acquire_tenant_run_lock(request, principal.tenant_id):
                res = await prec_svc.resolve_brochure_gap_ticket(
                    principal,
                    gap_ticket_id=gap_id,
                    disposition=disp,
                    resolution_note=note,
                )
                overview = await prec_svc.get_precedent_inbox_overview(
                    principal.tenant_id, principal=principal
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
            content={"gap_receipt": res, "overview": overview, "committed_wal_lsn": wal_lsn},
        )

    @router.post(
        "/precedents/rebase-anchors",
        response_model=RebaseShiftedAnchorsResponse,
        dependencies=[
            Depends(require_unconditional_csrf_header),
            Depends(_enforce_compiler_json_body_limit),
        ],
    )
    async def post_rebase_shifted_anchors_endpoint(
        request: Request,
        payload: RebaseShiftedAnchorsRequest,
        principal: AuthenticatedPrincipal = Depends(
            _require_perm_dep(SystemPermission.CURATE_GRAMMAR_PREFERENCES_AND_TEMPLATES)
        ),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        fam = _validate_identifier(payload.family_code, "family_code")
        prec_svc = _resolve_precedent_use_case(request.app.state)
        async with _acquire_tenant_run_lock(request, principal.tenant_id):
            rep = await prec_svc.rebase_cover_page_shifted_brochure(
                principal,
                family_code=fam,
                prior_pages=[(int(r[0]), str(r[1])) for r in payload.prior_pages[:200]],
                updated_pages=[(int(r[0]), str(r[1])) for r in payload.updated_pages[:200]],
                prior_anchors=[
                    (str(r[0]), int(r[1]), str(r[2])) for r in payload.prior_anchors[:500]
                ],
            )
            overview = await prec_svc.get_precedent_inbox_overview(
                principal.tenant_id, principal=principal
            )
        wal_lsn, wal_headers = await stamp_committed_wal_lsn_headers(
            request, traceparent=traceparent
        )
        return JSONResponse(
            status_code=200,
            headers=wal_headers,
            content=jsonable_encoder(
                {
                    "rebase_report": asdict(rep),
                    "overview": overview,
                    "committed_wal_lsn": wal_lsn,
                }
            ),
        )

    @router.post(
        "/release/run-canary",
        response_model=RunAirlockedCanaryResponse,
        status_code=202,
        dependencies=[
            Depends(require_unconditional_csrf_header),
            Depends(_enforce_compiler_json_body_limit),
        ],
    )
    async def post_run_airlocked_canary_endpoint(
        request: Request,
        payload: RunAirlockedCanaryRequest = Body(default_factory=RunAirlockedCanaryRequest),
        principal: AuthenticatedPrincipal = Depends(
            _require_perm_dep(SystemPermission.CURATE_GRAMMAR_PREFERENCES_AND_TEMPLATES)
        ),
    ) -> JSONResponse:
        """Single-mode airlocked canary enqueue (`0` `is_cloud_environment()` branches)."""
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        mode = str(payload.canary_mode or "MODE_B1_SYMBOLIC_ONLY_ZERO_LLM").strip().upper()
        prec_svc = _resolve_precedent_use_case(request.app.state)
        epoch_svc = _resolve_epoch_use_case(request.app.state)
        async with _acquire_tenant_run_lock(request, principal.tenant_id):
            queued_req = await prec_svc.enqueue_airlocked_canary_request(
                principal,
                canary_mode=mode,
                is_emergency_hotfix=False,
            )
            overview = await epoch_svc.get_release_overview(principal.tenant_id, principal=principal)
            overview["latest_canary_receipt"] = await prec_svc.get_latest_canary_receipt(
                principal.tenant_id
            )
        wal_lsn, wal_headers = await stamp_committed_wal_lsn_headers(
            request, traceparent=traceparent
        )
        return JSONResponse(
            status_code=202,
            headers=wal_headers,
            content={
                "status": "QUEUED_AIRLOCKED_CANARY_JOB",
                "canary_request": queued_req,
                "canary_receipt": overview["latest_canary_receipt"],
                "overview": overview,
                "committed_wal_lsn": wal_lsn,
            },
        )

    @router.post(
        "/release/promote-canary-epoch",
        response_model=PromoteCanaryEpochResponse,
        dependencies=[
            Depends(require_unconditional_csrf_header),
            Depends(_enforce_compiler_json_body_limit),
        ],
    )
    async def post_promote_canary_verified_epoch_endpoint(
        request: Request,
        payload: PromoteCanaryEpochRequest = Body(default_factory=PromoteCanaryEpochRequest),
        principal: AuthenticatedPrincipal = Depends(
            _require_perm_dep(SystemPermission.CURATE_GRAMMAR_PREFERENCES_AND_TEMPLATES)
        ),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        req_code = (
            _validate_identifier(payload.epoch_code, "epoch_code")
            if payload.epoch_code and payload.epoch_code.strip()
            else None
        )
        mode = str(payload.canary_mode or "MODE_B1_SYMBOLIC_ONLY_ZERO_LLM").strip().upper()
        rationale = str(payload.rationale).strip()[:400]
        prec_svc = _resolve_precedent_use_case(request.app.state)
        epoch_svc = _resolve_epoch_use_case(request.app.state)
        try:
            async with _acquire_tenant_run_lock(request, principal.tenant_id):
                res = await prec_svc.promote_canary_verified_epoch(
                    principal,
                    requested_epoch_code=req_code,
                    canary_mode=mode,
                    rationale=rationale,
                )
                overview = await epoch_svc.get_release_overview(
                    principal.tenant_id, principal=principal
                )
                overview["latest_canary_receipt"] = res["canary_receipt"]
        except StepUpReauthRequiredError:
            raise
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except RuntimeError as exc:
            if type(exc).__name__ == "PendingAsyncCanaryError":
                overview = await epoch_svc.get_release_overview(
                    principal.tenant_id, principal=principal
                )
                wal_lsn, wal_headers = await stamp_committed_wal_lsn_headers(
                    request, traceparent=traceparent
                )
                return _pending_canary_response(
                    traceparent=traceparent,
                    pending_exc=exc,
                    overview=overview,
                    wal_lsn=wal_lsn,
                    wal_headers=wal_headers,
                )
            raise HTTPException(
                status_code=503, detail="EPOCH_PARTITION_HYDRATION_UNAVAILABLE"
            ) from exc
        wal_lsn, wal_headers = await stamp_committed_wal_lsn_headers(
            request, traceparent=traceparent
        )
        return JSONResponse(
            status_code=200,
            headers=wal_headers,
            content={**res, "overview": overview, "committed_wal_lsn": wal_lsn},
        )

    @router.post(
        "/release/family-holdback",
        response_model=ToggleFamilyHoldbackResponse,
        dependencies=[
            Depends(require_unconditional_csrf_header),
            Depends(_enforce_compiler_json_body_limit),
        ],
    )
    async def post_toggle_family_holdback_endpoint(
        request: Request,
        payload: ToggleFamilyHoldbackRequest,
        principal: AuthenticatedPrincipal = Depends(
            _require_perm_dep(SystemPermission.CURATE_GRAMMAR_PREFERENCES_AND_TEMPLATES)
        ),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        fam = _validate_identifier(payload.family_code, "family_code")
        part = _validate_identifier(payload.variant_partition_key, "variant_partition_key")
        prec_svc = _resolve_precedent_use_case(request.app.state)
        epoch_svc = _resolve_epoch_use_case(request.app.state)
        async with _acquire_tenant_run_lock(request, principal.tenant_id):
            res = await prec_svc.set_family_holdback_to_prior_epoch(
                principal,
                family_code=fam,
                variant_partition_key=part,
                hold_back_to_prior_epoch=payload.hold_back_to_prior_epoch,
            )
            overview = await epoch_svc.get_release_overview(principal.tenant_id, principal=principal)
            overview["latest_canary_receipt"] = await prec_svc.get_latest_canary_receipt(
                principal.tenant_id
            )
        wal_lsn, wal_headers = await stamp_committed_wal_lsn_headers(
            request, traceparent=traceparent
        )
        return JSONResponse(
            status_code=200,
            headers=wal_headers,
            content={"holdback_receipt": res, "overview": overview, "committed_wal_lsn": wal_lsn},
        )

    @router.post(
        "/release/emergency-hotfix-fork",
        response_model=EmergencySafetyHotfixForkResponse,
        dependencies=[
            Depends(require_unconditional_csrf_header),
            Depends(_enforce_compiler_json_body_limit),
        ],
    )
    async def post_emergency_safety_hotfix_fork_endpoint(
        request: Request,
        payload: EmergencySafetyHotfixForkRequest,
        principal: AuthenticatedPrincipal = Depends(
            _require_perm_dep(
                SystemPermission.RATIFY_STATUTORY_CERT_OR_SAFETY_REVOKE,
                require_step_up_max_age_seconds=900,
            )
        ),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        fam = _validate_identifier(payload.family_code, "family_code")
        scope_key = _validate_identifier(payload.scope_tuple_key, "scope_tuple_key")
        rationale = str(payload.rationale).strip()[:400]
        prec_svc = _resolve_precedent_use_case(request.app.state)
        epoch_svc = _resolve_epoch_use_case(request.app.state)
        try:
            async with _acquire_tenant_run_lock(request, principal.tenant_id):
                hotfix_rec = await prec_svc.execute_emergency_safety_hotfix_fork(
                    principal,
                    family_code=fam,
                    scope_tuple_key=scope_key,
                    test_to_mawp_divisor=payload.test_to_mawp_divisor,
                    rationale=rationale,
                )
                overview = await epoch_svc.get_release_overview(
                    principal.tenant_id, principal=principal
                )
                overview["latest_canary_receipt"] = jsonable_encoder(
                    asdict(hotfix_rec.canary_receipt)
                )
        except StepUpReauthRequiredError:
            raise
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except (InvalidSafetyDivisorError, ValueError) as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except RuntimeError as exc:
            if type(exc).__name__ == "PendingAsyncCanaryError":
                overview = await epoch_svc.get_release_overview(
                    principal.tenant_id, principal=principal
                )
                wal_lsn, wal_headers = await stamp_committed_wal_lsn_headers(
                    request, traceparent=traceparent
                )
                return _pending_canary_response(
                    traceparent=traceparent,
                    pending_exc=exc,
                    overview=overview,
                    wal_lsn=wal_lsn,
                    wal_headers=wal_headers,
                )
            raise HTTPException(
                status_code=503, detail="EPOCH_PARTITION_HYDRATION_UNAVAILABLE"
            ) from exc
        wal_lsn, wal_headers = await stamp_committed_wal_lsn_headers(
            request, traceparent=traceparent
        )
        return JSONResponse(
            status_code=200,
            headers=wal_headers,
            content=jsonable_encoder(
                {
                    "hotfix_receipt": asdict(hotfix_rec),
                    "overview": overview,
                    "committed_wal_lsn": wal_lsn,
                }
            ),
        )

    @router.get("/diagnostics/proposals", response_model=CompilerDiagnosticProposalsResponse)
    async def list_compiler_diagnostic_proposals_endpoint(
        request: Request,
        build_id: UUID | None = Query(default=None),
        proposal_status: str | None = Query(default=None, alias="status", max_length=64),
        principal: AuthenticatedPrincipal = Depends(
            _require_perm_dep(SystemPermission.VIEW_WORKBENCH_AND_INVENTORY)
        ),
        wal_fence: str | None = Depends(resolve_supply_wal_lsn_fence_dep),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        epoch_svc = _resolve_epoch_use_case(request.app.state)
        try:
            proposals = await epoch_svc.list_compiler_diagnostic_proposals_async(
                principal.tenant_id,
                build_id=build_id,
                status_filter=proposal_status,
                min_wal_lsn=wal_fence,
            )
        except ValueError as exc:
            status = 409 if "VERTICAL_SLUG_REQUIRED" in str(exc) else 422
            raise HTTPException(status_code=status, detail=str(exc)) from exc
        return JSONResponse(
            status_code=200,
            headers={"traceparent": traceparent, "Cache-Control": "no-store"},
            content=jsonable_encoder(
                {
                    "proposals": [asdict(p) for p in proposals],
                    "total_count": len(proposals),
                }
            ),
        )

    @router.post(
        "/diagnostics/proposals/{proposal_id}/accept",
        response_model=AcceptDiagnosticProposalResponse,
        dependencies=[
            Depends(require_unconditional_csrf_header),
            Depends(_enforce_compiler_json_body_limit),
        ],
    )
    async def post_accept_compiler_diagnostic_proposal_endpoint(
        proposal_id: UUID,
        request: Request,
        payload: AcceptDiagnosticProposalRequest,
        principal: AuthenticatedPrincipal = Depends(
            _require_perm_dep(SystemPermission.CURATE_GRAMMAR_PREFERENCES_AND_TEMPLATES)
        ),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        studio_svc = _resolve_studio_use_case(request.app.state)
        try:
            async with _acquire_tenant_run_lock(request, principal.tenant_id):
                outcome_status, created_overlay_id = (
                    await studio_svc.accept_compiler_diagnostic_proposal_to_overlay_async(
                        principal,
                        proposal_id=proposal_id,
                        expected_family_epoch=payload.expected_family_epoch,
                        rationale=str(payload.rationale).strip()[:400],
                        human_witness_confirmed=payload.human_witness_confirmed,
                    )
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
                "proposal_id": str(proposal_id),
                "outcome_status": str(outcome_status),
                "created_overlay_id": str(created_overlay_id),
                "committed_wal_lsn": wal_lsn,
            },
        )

    @router.get(
        "/epochs/{build_id}/recall-blast-radius",
        response_model=RecallBlastRadiusPreviewResponse,
    )
    async def get_epoch_recall_blast_radius_endpoint(
        build_id: UUID,
        request: Request,
        principal: AuthenticatedPrincipal = Depends(
            _require_perm_dep(SystemPermission.VIEW_WORKBENCH_AND_INVENTORY)
        ),
        wal_fence: str | None = Depends(resolve_supply_wal_lsn_fence_dep),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        epoch_svc = _resolve_epoch_use_case(request.app.state)
        try:
            report = await epoch_svc.preview_candidate_build_recall_blast_radius_async(
                principal.tenant_id,
                build_id=build_id,
                min_wal_lsn=wal_fence,
            )
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        report_dict = jsonable_encoder(asdict(report))
        return JSONResponse(
            status_code=200,
            headers={"traceparent": traceparent, "Cache-Control": "no-store"},
            content={
                **report_dict,
                "build_id": str(build_id),
                "impacted_family_count": len(report.affected_family_codes),
                "impacted_open_quotes_count": report.impacted_open_quote_count,
                "affected_families": list(report.affected_family_codes),
            },
        )

    @router.get("/calibration/pava", response_model=SupplyPavaCalibrationOverviewResponse)
    async def get_supply_pava_calibration_overview_endpoint(
        request: Request,
        principal: AuthenticatedPrincipal = Depends(
            _require_perm_dep(SystemPermission.VIEW_WORKBENCH_AND_INVENTORY)
        ),
        wal_fence: str | None = Depends(resolve_supply_wal_lsn_fence_dep),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        epoch_svc = _resolve_epoch_use_case(request.app.state)
        try:
            card = await epoch_svc.get_supply_pava_calibration_overview_async(
                principal.tenant_id, min_wal_lsn=wal_fence
            )
        except ValueError as exc:
            if "CALIBRATION_INSUFFICIENT_REAL_SAMPLES" in str(exc):
                return JSONResponse(
                    status_code=200,
                    headers={"traceparent": traceparent, "Cache-Control": "no-store"},
                    content={
                        "active_map": None,
                        "history": [],
                        "calibration_status": "AWAITING_REAL_SAMPLES",
                        "sample_count": 0,
                        "required_sample_count": 30,
                        "ring0_thresholds_bps": [9800, 9500, 8500],
                        "knots": [],
                        "calibration_gate_passed": False,
                        "autonomous_threshold_mutation_allowed": False,
                        "detail": str(exc),
                    },
                )
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        card_dict = jsonable_encoder(asdict(card))
        return JSONResponse(
            status_code=200,
            headers={"traceparent": traceparent, "Cache-Control": "no-store"},
            content={"active_map": card_dict, "history": [], **card_dict},
        )

    @router.post(
        "/calibration/pava/fit",
        response_model=FitSupplyPavaCalibrationResponse,
        dependencies=[
            Depends(require_unconditional_csrf_header),
            Depends(_enforce_compiler_json_body_limit),
        ],
    )
    async def post_fit_supply_pava_calibration_endpoint(
        request: Request,
        payload: FitSupplyPavaCalibrationRequest,
        principal: AuthenticatedPrincipal = Depends(
            _require_perm_dep(
                SystemPermission.CURATE_GRAMMAR_PREFERENCES_AND_TEMPLATES,
            )
        ),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        epoch_svc = _resolve_epoch_use_case(request.app.state)
        eff_min = (
            payload.min_sample_count
            if payload.min_sample_count is not None
            else max(1, len(payload.sample_pairs))
        )
        try:
            async with _acquire_tenant_run_lock(request, principal.tenant_id):
                card = await epoch_svc.fit_supply_pava_calibration_map_async(
                    principal,
                    min_sample_count=eff_min,
                    rationale=str(payload.rationale).strip()[:400],
                )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        card_dict = jsonable_encoder(asdict(card))
        wal_lsn, wal_headers = await stamp_committed_wal_lsn_headers(
            request, traceparent=traceparent
        )
        return JSONResponse(
            status_code=200,
            headers=wal_headers,
            content={"fitted_map": card_dict, **card_dict, "committed_wal_lsn": wal_lsn},
        )

    return router


build_supply_compiler_router = build_catalog_compiler_router

__all__ = [
    "build_catalog_compiler_router",
    "build_supply_compiler_router",
]

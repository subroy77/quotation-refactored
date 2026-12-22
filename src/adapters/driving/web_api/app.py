"""Cloud-Native Single-Mode FastAPI Gateway Factory (`src/adapters/driving/web_api/app.py`).

Implements:
- Pure Hexagonal DI via `src/bootstrap/container.py` (`0` `src.adapters.driven` imports,
  `0` test doubles, `0` test token-minting endpoints, and `0` Tenant #1 bias literals inside `src/`).
- Lifespan-managed PgBouncer `:6432` `AsyncConnectionPool` and singleton `BlobServiceClient`
  + `DefaultAzureCredential` (`Q-S1P-19` / `Q-S1P-22`).
- Strict HSTS (`SEC-08`), cloud tenant-UUID redaction on `/api/v1/auth/config`, and server-side
  JWT `uti`/`jti` logout revocation (`SEC-09`).
- Anti-MIME-poisoning Zero-Node Vite + Preact SPA static mount (`Q-S1P-15`).
"""

from __future__ import annotations

import asyncio
from collections import OrderedDict
from collections.abc import AsyncIterator, Callable, Mapping, Sequence
from contextlib import asynccontextmanager
from dataclasses import asdict, dataclass, replace
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
from typing import TYPE_CHECKING, Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse

if TYPE_CHECKING:
    from src.bootstrap.container import ApplicationContainer

from src.adapters.driving.web_api.local_dev_token_issuer import register_local_dev_token_route
from src.adapters.driving.web_api.auth_entra_oidc import (
    CSRF_CUSTOM_HEADER_NAME,
    CSRF_CUSTOM_HEADER_VALUE,
    EntraV2JwksVerifier,
    HTTPS_SESSION_COOKIE_NAME,
    JwksUnavailableError,
    JwtVerificationError,
    PersonaEscalationError,
    LOCAL_HTTP_SESSION_COOKIE_NAME,
    build_fastapi_auth_dependencies,
    clear_bff_session_cookies,
    compute_verified_jwt_remaining_ttl_seconds,
    extract_unverified_revocation_claims,
    extract_unverified_token_tenant_id,
    extract_unverified_token_tenant_id_async,
    is_cloud_environment,
    revoke_jwt_token_async,
    set_bff_session_cookie,
    sync_principal_audit_mirror_to_pg,
)
from src.adapters.driving.web_api.catalog_cohort_discovery_router import (
    build_catalog_cohort_discovery_router,
)
from src.adapters.driving.web_api.catalog_compiler_router import (
    build_catalog_compiler_router,
)
from src.adapters.driving.web_api.catalog_guild_router import build_catalog_guild_router
from src.adapters.driving.web_api.catalog_studio_router import build_catalog_studio_router
from src.adapters.driving.web_api.catalog_template_router import (
    build_catalog_template_router,
)
from src.adapters.driving.web_api.catalog_triage_router import build_catalog_triage_router
from src.adapters.driving.web_api.catalog_upload_router import build_catalog_upload_router
from src.adapters.driving.web_api.demand_governance_router import (
    build_demand_governance_router,
)
from src.adapters.driving.web_api.manual_draft_bridge_router import (
    build_manual_draft_bridge_router,
)
from src.adapters.driving.web_api.normative_pack_studio_router import (
    build_normative_pack_studio_router,
)
from src.adapters.driving.web_api.ops_platform_router import build_ops_platform_router
from src.adapters.driving.web_api.ops_trace_router import build_ops_trace_router
from src.adapters.driving.web_api.ops_user_access_router import (
    build_ops_user_access_router,
)
from src.adapters.driving.web_api.quotation_rfq_router import build_quotation_rfq_router
from src.adapters.driving.web_api.quotation_wire_contracts import OccTurnConflictError
from src.adapters.driving.web_api.spa_static_mount import (
    HSTS_HEADER_VALUE,
    SecurityHeadersAsgiMiddleware,
    _SelectiveTextAndJsonGZipMiddleware,
    mount_zero_node_workbench_spa,
)
from src.adapters.driving.web_api.trace_middleware import WorkflowTraceAsgiMiddleware
from src.adapters.driving.web_api.tenant_governance_router import (
    build_tenant_governance_router,
)
from src.bootstrap.runtime_env_contract import validate_required_cloud_workload_env
from src.core.contexts.catalog_stewardship.ingestion.upload_contracts import (
    SupplySourceArtifactRecord,
)
from src.core.contexts.catalog_stewardship.ontology_and_morphology.morphology_ast import (
    encode_ast_assignment_to_model_code,
    parse_model_code_to_ast_assignment,
)
from src.core.contexts.catalog_stewardship.ontology_and_morphology.oem_tuple_matrix import (
    evaluate_oem_tuple_matrix,
)
from src.core.contexts.proposal_closure.output_template_contracts import (
    EXPECTED_EXTENSION_BY_SLOT,
    EXPECTED_MEDIA_TYPE_BY_SLOT,
    MarketProfileScope,
    TemplateArtifactSlot,
    TemplateResolutionTier,
)
from src.core.ports.driven.fenced_job_queue_ports import PlatformFencedJobQueuePort
from src.core.ports.driven.platform_vault_finops_worm_ports import (
    CatalogBlobVaultPort,
    FinOpsTelemetryPort,
    GovernanceWormNotaryPort,
)
from src.core.ports.driving.quotation_driving_ports import QuotationWorkbenchUseCasePort
from src.core.shared_kernel.constitutional_walls import Wall1QuarantineBypassError
from src.core.shared_kernel.identity_and_governance import (
    AuthSchemeKind,
    AuthenticatedPrincipal,
    StepUpReauthRequiredError,
    SystemPermission,
    SystemRole,
)
from src.core.shared_kernel.inbound_security_and_stream_contracts import (
    RevocationFailurePolicyKind,
    RevocationStoreUnavailableError,
)
from src.core.shared_kernel.supply.supply_auth_stepup_wire_contracts import (
    SupplyWalLsnFenceUnavailableError,
)
from src.core.shared_kernel.supply.supply_glassbox_ux_contracts import (
    SUPPLY_GLASSBOX_ALLOWED_KEBAB_SVG_ATTRS,
    SUPPLY_GLASSBOX_DAG_ROUTE_PATH,
    SupplyDagCausalProofViewDto,
    SupplyDagColumnKind,
    SupplyDagEdgeSpec,
    SupplyDagNodeSpec,
    SupplyGlassboxGateVerdict,
)
from src.core.shared_kernel.supply.supply_overlay_and_studio_contracts import (
    Wall1CurrencyLeakViolationError,
)
from src.core.shared_kernel.supply.supply_sql_closure_contracts import SupplyWalLsnFormatError
from src.core.shared_kernel.supply.supply_wire_openapi_contracts import (
    normalize_supply_etag_if_none_match_tokens,
)

REPO_ROOT = Path(__file__).resolve().parents[4]
DEFAULT_CONTAINER_DIST_DIR = Path("/app/static_dist")
LOCAL_VITE_DIST_DIR = REPO_ROOT / "web" / "dist"
LEGACY_WEB_INDEX_HTML = REPO_ROOT / "web" / "index.html"

_BRANDING_VARIANT_ALLOWLIST: dict[str, str] = {
    "mark": "logo-mark.png",
    "full": "logo-full.png",
    "favicon": "favicon.png",
}
_CARTRIDGE_SLUG_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")


@dataclass(frozen=True, slots=True)
class GatewaySettings:
    """Explicit runtime configuration for the single-mode FastAPI Gateway (`AP-02`)."""

    app_env: str = "production"
    auth_mode: str = "ENTRA_OIDC_V2"
    entra_tenant_id: str = ""
    entra_client_id: str = ""
    database_pool_dsn: str = ""
    azure_storage_internal_endpoint: str = ""
    azure_storage_connection_string: str = ""
    azure_storage_quarantine_sas_url: str = ""
    azure_storage_public_sas_endpoint: str = ""
    static_dist_dir: Path | None = None

    @classmethod
    def from_env(cls, *, static_dist_dir: Path | None = None) -> GatewaySettings:
        app_env = os.getenv("APP_ENV", "").strip()
        in_cloud = is_cloud_environment(app_env)
        default_mode = AuthSchemeKind.ENTRA_OIDC_V2.value
        raw_mode = os.getenv(
            "AUTH_MODE",
            default_mode if in_cloud else os.getenv("AUTH_MODE", default_mode),
        )
        blob_ep = os.getenv("AZURE_STORAGE_INTERNAL_ENDPOINT", "").strip()
        return cls(
            app_env=app_env,
            auth_mode=raw_mode,
            entra_tenant_id=os.getenv("ENTRA_TENANT_ID", "").strip(),
            entra_client_id=os.getenv("ENTRA_CLIENT_ID", "").strip(),
            database_pool_dsn=os.getenv("DATABASE_POOL_DSN", "").strip(),
            azure_storage_internal_endpoint=blob_ep,
            azure_storage_connection_string=os.getenv(
                "AZURE_STORAGE_CONNECTION_STRING", ""
            ).strip(),
            azure_storage_quarantine_sas_url=os.getenv(
                "AZURE_STORAGE_QUARANTINE_SAS_URL", ""
            ).strip(),
            azure_storage_public_sas_endpoint=os.getenv(
                "AZURE_STORAGE_PUBLIC_SAS_ENDPOINT", blob_ep
            ).strip(),
            static_dist_dir=static_dist_dir,
        )


def _resolve_cartridge_branding_asset(variant: str, *, app_env: str = "") -> Path | None:
    """Resolves a strict allowlisted Track-2 cartridge branding PNG (`INV-2.5`, `0` path traversal)."""
    norm_variant = (variant or "").strip().lower()
    filename = _BRANDING_VARIANT_ALLOWLIST.get(norm_variant)
    if filename is None:
        return None
    cartridges_root = (REPO_ROOT / "cartridges").resolve()
    raw_slug = os.getenv("CARTRIDGE_SLUG", "").strip().lower()
    if raw_slug:
        if not _CARTRIDGE_SLUG_PATTERN.match(raw_slug):
            return None
        assets_root = (cartridges_root / raw_slug / "assets").resolve()
        candidate = (assets_root / filename).resolve()
        if candidate.is_relative_to(assets_root) and candidate.is_file():
            return candidate
        return None
    if not _is_cloud_runtime(os.getenv("APP_ENV", app_env)) and cartridges_root.is_dir():
        for child in sorted(cartridges_root.iterdir()):
            if (
                child.is_dir()
                and _CARTRIDGE_SLUG_PATTERN.match(child.name.lower())
                and (child / "merkle_seal.json").is_file()
            ):
                assets_root = (child / "assets").resolve()
                candidate = (assets_root / filename).resolve()
                if candidate.is_relative_to(assets_root) and candidate.is_file():
                    return candidate
    return None


def _current_process_uid() -> int:
    getuid = getattr(os, "getuid", None)
    return int(getuid()) if callable(getuid) else 10001


def _is_cloud_runtime(app_env: str) -> bool:
    return is_cloud_environment(app_env)


def register_lifo_security_and_gzip_middleware(app: FastAPI) -> None:
    """Registers LIFO stack: GZip -> WorkflowTrace -> SecurityHeaders LAST (outermost)."""
    app.add_middleware(_SelectiveTextAndJsonGZipMiddleware, minimum_size=1024)
    app.add_middleware(WorkflowTraceAsgiMiddleware)
    app.add_middleware(SecurityHeadersAsgiMiddleware)


def register_demand_exception_handlers(app: FastAPI) -> None:
    """Registers deterministic HTTP 503/403/409 exception handlers for Demand & Auth boundaries."""

    @app.exception_handler(RevocationStoreUnavailableError)
    async def _handle_revocation_store_unavailable(
        _request: Request, exc: RevocationStoreUnavailableError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=503,
            content={
                "error_code": "AUTH_REVOCATION_STORE_UNAVAILABLE",
                "detail": str(exc),
            },
        )

    @app.exception_handler(Wall1QuarantineBypassError)
    async def _handle_wall1_quarantine_bypass(
        _request: Request, exc: Wall1QuarantineBypassError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=403,
            content={
                "error_code": "WALL1_QUARANTINE_BYPASS_FORBIDDEN",
                "detail": str(exc),
            },
        )

    @app.exception_handler(OccTurnConflictError)
    async def _handle_occ_turn_conflict(
        _request: Request, exc: OccTurnConflictError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=409,
            content=exc.detail.model_dump(mode="json"),
        )


def register_supply_exception_handlers(app: FastAPI) -> None:
    """Registers deterministic 401/422/503/400/413 handlers for Supply & Bridge HTTP boundaries."""

    @app.exception_handler(StepUpReauthRequiredError)
    async def _handle_step_up_reauth_required(
        _request: Request, exc: StepUpReauthRequiredError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=401,
            headers={"WWW-Authenticate": "Bearer"},
            content={
                "code": "STEP_UP_REAUTH_REQUIRED",
                "error_code": "STEP_UP_REAUTH_REQUIRED",
                "message": str(exc),
                "detail": str(exc),
            },
        )

    @app.exception_handler(SupplyWalLsnFormatError)
    async def _handle_supply_wal_lsn_malformed(
        _request: Request, exc: SupplyWalLsnFormatError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content={
                "error_code": "SUPPLY_WAL_LSN_MALFORMED",
                "code": "SUPPLY_WAL_LSN_MALFORMED",
                "detail": str(exc),
            },
        )

    @app.exception_handler(SupplyWalLsnFenceUnavailableError)
    async def _handle_supply_wal_lsn_fence_unavailable(
        _request: Request, exc: SupplyWalLsnFenceUnavailableError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=503,
            headers={"Retry-After": "1"},
            content={
                "error_code": "WAL_LSN_FENCE_UNAVAILABLE",
                "code": "WAL_LSN_FENCE_UNAVAILABLE",
                "detail": str(exc),
            },
        )

    @app.exception_handler(Wall1CurrencyLeakViolationError)
    async def _handle_wall1_currency_leak(
        _request: Request, exc: Wall1CurrencyLeakViolationError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content={
                "error_code": "WALL1_CURRENCY_LEAK_VIOLATION",
                "code": "WALL1_CURRENCY_LEAK_VIOLATION",
                "detail": str(exc),
            },
        )

    @app.exception_handler(RequestValidationError)
    async def _handle_supply_request_validation_error(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        path = request.url.path
        if path.startswith("/api/v1/supply/") or path in {
            "/api/v1/quotes/manual-draft-from-reference",
            "/api/v1/quotes/drafts",
        } or (path.startswith("/api/v1/quotes/drafts/") and path.endswith("/override-and-settle")):
            if path.startswith("/api/v1/supply/compiler/"):
                raw_body = await request.body()
                if len(raw_body) > 16_384:
                    return JSONResponse(
                        status_code=413,
                        content={"detail": "PAYLOAD_TOO_LARGE: JSON body exceeds 16384 bytes."},
                    )
            err_types = {str(err.get("type") or "") for err in exc.errors()}
            if err_types & {"json_invalid", "model_attributes_type", "dict_type"}:
                return JSONResponse(
                    status_code=400,
                    content={
                        "error_code": "INVALID_JSON_BODY",
                        "detail": "Expected valid UTF-8 JSON object.",
                    },
                )
        sanitized_errors = [
            {k: v for k, v in err.items() if k not in ("input", "ctx")}
            for err in exc.errors()
        ]
        return JSONResponse(
            status_code=422,
            content={"detail": jsonable_encoder(sanitized_errors)},
        )

    @app.exception_handler(Exception)
    async def _handle_unhandled_server_exception(
        _request: Request, _exc: Exception
    ) -> JSONResponse:
        from src.core.shared_kernel.workflow_trace_contracts import get_active_trace_context

        active_trace = get_active_trace_context()
        trace_id = active_trace.w3c_trace_id if active_trace is not None else None
        payload: dict[str, Any] = {
            "error_code": "INTERNAL_SERVER_ERROR",
            "detail": "An unexpected internal server error occurred.",
        }
        if trace_id:
            payload["trace_id"] = trace_id
        return JSONResponse(status_code=500, content=payload)


def register_auth_logout_route(app: FastAPI) -> None:
    """Registers fail-closed CSRF-guarded `POST /api/v1/auth/logout`."""

    @app.post("/api/v1/auth/logout", tags=["identity-rbac"])
    async def clear_refresh_safe_bff_session_cookie(request: Request) -> JSONResponse:
        """Revokes the active JWT `uti`/`jti` (`SEC-09` #48) fail-closed and clears the `HttpOnly` BFF session cookie."""
        csrf_hdr = (request.headers.get(CSRF_CUSTOM_HEADER_NAME) or "").strip()
        auth_hdr = (request.headers.get("Authorization") or "").strip()
        is_bearer = auth_hdr.lower().startswith("bearer ")
        cookie_token = (
            request.cookies.get(HTTPS_SESSION_COOKIE_NAME)
            or request.cookies.get(LOCAL_HTTP_SESSION_COOKIE_NAME)
            or ""
        ).strip()

        # Required whenever there is no Bearer header, cookie or not: browsers drop a
        # SameSite=Strict cookie on cross-site POSTs, so "no cookie" is exactly what a forged
        # logout looks like, and the response below still clears the cookies.
        if not is_bearer:
            if csrf_hdr != CSRF_CUSTOM_HEADER_VALUE:
                raise HTTPException(
                    status_code=403,
                    detail=(
                        f"CSRF_HEADER_REQUIRED: Logout without a Bearer token must include "
                        f"'{CSRF_CUSTOM_HEADER_NAME}: {CSRF_CUSTOM_HEADER_VALUE}'."
                    ),
                )
        elif csrf_hdr and csrf_hdr != CSRF_CUSTOM_HEADER_VALUE:
            raise HTTPException(status_code=403, detail="Invalid X-Requested-With header.")

        raw_token = auth_hdr[7:].strip() if is_bearer else cookie_token

        revoked_flag = False
        if raw_token:
            verifier: EntraV2JwksVerifier | None = getattr(request.app.state, "jwks_verifier", None)
            # Only a token whose signature this gateway can verify may write a revocation.
            # An unverifiable (forged, foreign, expired) token still gets its cookies cleared.
            tok_id: str | None = None
            exp_ts = 0
            oid_val: UUID | None = None
            tok_tid: UUID | None = None
            if verifier is not None:
                try:
                    (
                        tok_id,
                        exp_ts,
                        oid_val,
                    ) = await verifier.verify_signature_for_logout_revocation_async(raw_token)
                except JwtVerificationError:
                    tok_id = None
                except Exception as exc:
                    raise HTTPException(
                        status_code=503,
                        detail="LOGOUT_TOKEN_VERIFICATION_UNAVAILABLE: Signing keys could not be loaded.",
                    ) from exc
            if tok_id:
                # Claims are signature-verified above, so reading the tenant from them is safe.
                tok_tid = await extract_unverified_token_tenant_id_async(
                    raw_token,
                    tenant_resolver=verifier.tenant_resolver if verifier is not None else None,
                )
                await revoke_jwt_token_async(
                    tok_id,
                    exp_epoch_seconds=exp_ts,
                    tenant_id=tok_tid,
                    revoked_by_oid=oid_val,
                    revocation_repo=getattr(request.app.state, "token_revocation_port", None),
                    failure_policy=RevocationFailurePolicyKind.FAIL_CLOSED_HTTP_503,
                )
                revoked_flag = True

        resp = JSONResponse(
            status_code=200, content={"logged_out": True, "token_revoked": revoked_flag}
        )
        clear_bff_session_cookies(resp)
        resp.headers["Cache-Control"] = "no-store"
        return resp


from src.adapters.driving.web_api.supply_driving_adapters import (
    CatalogCompilerExplorerDrivingAdapter,
    CatalogIngestionDrivingAdapter,
    CohortDiscoveryDrivingAdapter,
    ProposalTemplateStudioDrivingAdapter,
)


def create_app(
    settings: GatewaySettings | None = None,
    *,
    workbench_service: QuotationWorkbenchUseCasePort | None = None,
    quotation_workbench_use_case: QuotationWorkbenchUseCasePort | None = None,
    static_dist_dir: Path | None = None,
    injected_ports: Mapping[str, Any] | None = None,
    container: ApplicationContainer | None = None,
    extra_routers: Sequence[APIRouter] = (),
    **kwargs: Any,
) -> FastAPI:
    """FastAPI factory invoked by `uvicorn src.adapters.driving.web_api.app:create_app --factory`."""
    from src.bootstrap.container import (
        build_application_container,
        build_application_container_from_ports,
        install_gateway_access_log_scrubber,
    )

    _ = kwargs
    install_gateway_access_log_scrubber()
    cfg = settings or GatewaySettings.from_env(static_dist_dir=static_dist_dir)
    resolved_dist = (
        static_dist_dir
        or cfg.static_dist_dir
        or (
            DEFAULT_CONTAINER_DIST_DIR
            if DEFAULT_CONTAINER_DIST_DIR.is_dir()
            else LOCAL_VITE_DIST_DIR
        )
    )

    eff_workbench = quotation_workbench_use_case or workbench_service
    initial_ports: dict[str, Any] = dict(injected_ports or {})
    auto_sync_container: ApplicationContainer | None = None

    @asynccontextmanager
    async def _lifespan(app_instance: FastAPI) -> AsyncIterator[None]:
        live_cfg = (
            GatewaySettings.from_env(static_dist_dir=resolved_dist) if settings is None else cfg
        )
        merged_ports: dict[str, Any] = dict(initial_ports)
        for state_attr in (
            "blob_client",
            "quarantine_container_client",
            "jwks_verifier",
            "ephemeral_oidc_issuer",
            "ephemeral_personas",
            "token_revocation_port",
            "tenant_advisory_lock_port",
            "worm_notary_port",
            "blob_vault_port",
            "finops_port",
            "fenced_queue_port",
            "catalog_ingestion_port",
            "supply_intake_port",
            "optical_extraction_port",
            "supply_optical_port",
            "corpus_triage_repo_port",
            "supply_triage_repo_port",
            "cohort_barrier_repo_port",
            "supply_barrier_repo_port",
            "source_discovery_repo_port",
            "supply_discovery_repo_port",
            "proposal_template_repo_port",
            "supply_template_repo_port",
            "template_sanitizer_port",
            "supply_template_sanitizer_port",
            "catalog_compiler_repo_port",
            "supply_compiler_repo_port",
            "slice_extractor_port",
            "supply_slice_extractor_port",
            "rule_graph_port",
            "cpq_rule_graph_port",
            "triage_agent_port",
            "supply_triage_agent_port",
            "sandbox_parser_port",
            "coord_extractor_port",
            "discovery_adapters",
            "supply_discovery_adapters",
            "safety_standards_use_case",
            "supply_safety_service",
            "epoch_release_use_case",
            "supply_epoch_release_service",
            "precedent_and_canary_use_case",
            "supply_precedent_and_canary_service",
            "guild_compilation_use_case",
            "supply_guild_service",
            "catalog_studio_use_case",
            "supply_studio_service",
            "tenant_governance_use_case",
            "supply_closure_service",
            "corpus_triage_use_case",
            "model_router_port",
            "steward_copilot_port",
            "bundle_archive_port",
            "quotation_copilot_port",
            "demand_progress_replay_port",
            "demand_governance_port",
            "demand_uat_calibration_port",
            "read_audit_port",
            "demand_blob_vault_port",
            "catalog_ingestion_driving_port",
            "cohort_discovery_driving_port",
            "proposal_template_studio_driving_port",
            "catalog_compiler_explorer_driving_port",
            "cross_slice_join_lifecycle_port",
            "supply_wal_fence_port",
            "workflow_trace_recorder_port",
            "platform_sync_daemon_port",
            "platform_ops_routing_and_budget_port",
            "supply_compilation_brake_repo",
            "supply_governance_proposal_repo",
            "supply_epoch_safety_delta_port",
            "supply_diagnostics_finding_bridge_port",
            "normative_pack_port",
            "normative_pack_release_repo",
            "normative_pack_release_compiler_port",
            "corporate_directory_discovery_port",
            "user_access_governance_repo",
        ):
            existing_val = getattr(app_instance.state, state_attr, None)
            sync_default = (
                getattr(auto_sync_container, state_attr, None)
                if auto_sync_container is not None
                else None
            )
            if (
                existing_val is not None
                and existing_val is not sync_default
                and state_attr not in merged_ports
            ):
                merged_ports[state_attr] = existing_val

        if not merged_ports and is_cloud_environment(live_cfg.app_env):
            validate_required_cloud_workload_env(
                "workbenchGateway", os.environ, app_env=live_cfg.app_env
            )

        live_container = await build_application_container(
            live_cfg,
            pg_pool=getattr(app_instance.state, "pg_pool", None),
            injected_ports=merged_ports,
            workbench_use_case_override=eff_workbench,
        )
        live_container.bind_to_app_state(app_instance.state)
        app_instance.state.lifespan_entered = True
        if getattr(app_instance.state, "background_worker_tasks", None) is None:
            app_instance.state.background_worker_tasks = set()

        try:
            yield
        finally:
            bg_tasks: set[Any] = getattr(app_instance.state, "background_worker_tasks", set())
            if bg_tasks:
                await asyncio.gather(*list(bg_tasks), return_exceptions=True)
            await live_container.aclose()

    boot_is_cloud = _is_cloud_runtime(cfg.app_env)
    app = FastAPI(
        title="Neuro-Symbolic Quotation & Catalog Ontology Gateway",
        version="1.0.0",
        docs_url=None if boot_is_cloud else "/api/docs",
        openapi_url=None if boot_is_cloud else "/api/openapi.json",
        lifespan=_lifespan,
    )

    app.state.app_env = cfg.app_env
    app.state.background_worker_tasks = set()
    sync_container = container or build_application_container_from_ports(
        initial_ports,
        settings=cfg,
        workbench_use_case_override=eff_workbench,
    )
    if container is None:
        auto_sync_container = sync_container
    sync_container.bind_to_app_state(app.state)

    register_lifo_security_and_gzip_middleware(app)
    register_demand_exception_handlers(app)
    register_supply_exception_handlers(app)

    @app.get("/api/v1/healthz", tags=["platform-health"])
    async def get_platform_healthz(request: Request) -> JSONResponse:
        app_env = os.getenv("APP_ENV", cfg.app_env)
        in_cloud = _is_cloud_runtime(app_env)
        raw_sha = os.getenv("BUILD_GIT_SHA", "local-dev").strip()
        short_sha = raw_sha[:12] if raw_sha else "unknown"

        probe_db_fn = getattr(request.app.state, "probe_database_readiness_fn", None)
        probe_blob_fn = getattr(request.app.state, "probe_blob_vault_readiness_fn", None)
        pg_status = await probe_db_fn() if callable(probe_db_fn) else "UNCONFIGURED"
        blob_status = await probe_blob_fn() if callable(probe_blob_fn) else "UNCONFIGURED"

        db_ok = (
            (pg_status == "CONNECTED_OK")
            if in_cloud
            else (pg_status in ("CONNECTED_OK", "UNCONFIGURED"))
        )
        blob_ok = (
            (blob_status == "CONNECTED_OK")
            if in_cloud
            else (blob_status in ("CONNECTED_OK", "UNCONFIGURED"))
        )
        overall_ok = db_ok and blob_ok

        payload: dict[str, Any] = {
            "status": "ok" if overall_ok else "degraded",
            "app_env": app_env,
            "git_sha": short_sha,
            "postgres_pgbouncer_6432": pg_status,
            "blob_storage": blob_status,
            "uid": _current_process_uid(),
        }
        return JSONResponse(status_code=200 if overall_ok else 503, content=payload)

    get_authenticated_principal, _require_permission = build_fastapi_auth_dependencies()
    app.state.get_authenticated_principal_dep = get_authenticated_principal
    app.state.require_permission_dep = _require_permission

    app.include_router(
        build_catalog_upload_router(
            get_authenticated_principal=get_authenticated_principal,
            require_permission=_require_permission,
        )
    )
    app.include_router(
        build_catalog_triage_router(
            get_authenticated_principal=get_authenticated_principal,
            require_permission=_require_permission,
        )
    )
    app.include_router(
        build_catalog_cohort_discovery_router(
            get_authenticated_principal=get_authenticated_principal,
            require_permission=_require_permission,
        )
    )
    app.include_router(
        build_catalog_template_router(
            get_authenticated_principal=get_authenticated_principal,
            require_permission=_require_permission,
        )
    )
    app.include_router(
        build_catalog_compiler_router(
            get_authenticated_principal=get_authenticated_principal,
            require_permission=_require_permission,
        )
    )
    app.include_router(
        build_catalog_guild_router(
            get_authenticated_principal=get_authenticated_principal,
            require_permission=_require_permission,
        )
    )
    app.include_router(
        build_catalog_studio_router(
            get_authenticated_principal=get_authenticated_principal,
            require_permission=_require_permission,
        )
    )
    app.include_router(
        build_tenant_governance_router(
            get_authenticated_principal=get_authenticated_principal,
            require_permission=_require_permission,
        )
    )
    app.include_router(
        build_normative_pack_studio_router(
            get_authenticated_principal=get_authenticated_principal,
            require_permission=_require_permission,
        )
    )
    app.include_router(
        build_manual_draft_bridge_router(
            get_authenticated_principal=get_authenticated_principal,
            require_permission=_require_permission,
        )
    )
    app.include_router(
        build_quotation_rfq_router(
            get_authenticated_principal=get_authenticated_principal,
            require_permission=_require_permission,
        )
    )
    app.include_router(
        build_demand_governance_router(
            get_authenticated_principal=get_authenticated_principal,
            require_permission=_require_permission,
        )
    )
    app.include_router(
        build_ops_platform_router(
            get_authenticated_principal=get_authenticated_principal,
            require_permission=_require_permission,
        )
    )
    app.include_router(
        build_ops_user_access_router(
            get_authenticated_principal=get_authenticated_principal,
            require_permission=_require_permission,
        )
    )
    app.include_router(
        build_ops_trace_router(
            get_authenticated_principal=get_authenticated_principal,
            require_permission=_require_permission,
        )
    )
    for extra_router in extra_routers:
        app.include_router(extra_router)

    @app.get("/api/v1/branding/{variant}", tags=["platform-branding"])
    async def get_active_cartridge_branding_asset(variant: str) -> Response:
        asset_path = _resolve_cartridge_branding_asset(variant, app_env=cfg.app_env)
        if asset_path is None:
            raise HTTPException(status_code=404, detail="Branding asset not found.")
        return FileResponse(
            asset_path,
            media_type="image/png",
            headers={
                "Cache-Control": "public, max-age=86400",
                "X-Content-Type-Options": "nosniff",
            },
        )

    @app.get("/api/v1/auth/config", tags=["identity-rbac"])
    async def get_public_auth_bootstrap_config(request: Request) -> JSONResponse:
        """Non-secret OIDC PKCE bootstrap metadata (`SLM-124`: `0` tenant/epoch leaks on public route)."""
        in_cloud = _is_cloud_runtime(os.getenv("APP_ENV", cfg.app_env))
        verifier: EntraV2JwksVerifier | None = getattr(request.app.state, "jwks_verifier", None)
        mode_val = (
            verifier.auth_mode.value
            if verifier is not None
            else AuthSchemeKind.ENTRA_OIDC_V2.value
        )
        tid = (
            verifier.entra_tenant_id
            if verifier is not None
            else os.getenv("ENTRA_TENANT_ID", "").strip()
        )
        cid = (
            verifier.entra_client_id
            if verifier is not None
            else os.getenv("ENTRA_CLIENT_ID", "").strip()
        )

        harness_personas = (
            list(getattr(request.app.state, "ephemeral_personas", ()))
            if not in_cloud and mode_val == AuthSchemeKind.EPHEMERAL_OIDC_RS256.value
            else []
        )
        return JSONResponse(
            status_code=200,
            content={
                "auth_mode": mode_val,
                "entra_tenant_id": tid,
                "entra_client_id": cid,
                "authority_url": f"https://login.microsoftonline.com/{tid}" if tid else "",
                "day1_tenant_uuid": None,
                "available_roles": [r.value for r in SystemRole],
                "stage1_personas": harness_personas,
                "active_cartridge_epoch_id": None,
                "active_cartridge_merkle_root": "",
            },
        )

    @app.post("/api/v1/auth/session", tags=["identity-rbac"])
    async def establish_refresh_safe_bff_session_cookie(request: Request) -> JSONResponse:
        csrf_hdr = (request.headers.get(CSRF_CUSTOM_HEADER_NAME) or "").strip()
        if csrf_hdr != CSRF_CUSTOM_HEADER_VALUE:
            raise HTTPException(
                status_code=403,
                detail=f"CSRF_HEADER_REQUIRED: Expected '{CSRF_CUSTOM_HEADER_NAME}: {CSRF_CUSTOM_HEADER_VALUE}'.",
            )

        raw_token = ""
        auth_hdr = (request.headers.get("Authorization") or "").strip()
        if auth_hdr.lower().startswith("bearer "):
            raw_token = auth_hdr[7:].strip()
        else:
            raw_body = await request.body()
            if raw_body:
                try:
                    parsed = json.loads(raw_body.decode("utf-8"))
                    if isinstance(parsed, dict):
                        raw_token = str(parsed.get("access_token") or "").strip()
                except ValueError as exc:
                    raise HTTPException(
                        status_code=400, detail=f"Invalid JSON body: {exc}"
                    ) from exc

        if not raw_token:
            raise HTTPException(
                status_code=401, detail="Missing RS256 access_token for session establishment."
            )

        verifier: EntraV2JwksVerifier | None = getattr(request.app.state, "jwks_verifier", None)
        if verifier is None:
            raise HTTPException(status_code=503, detail="OIDC JWKS verifier not initialized.")

        try:
            principal = await verifier.verify_rs256_v2_token(
                raw_token,
                active_role_filter_header=request.headers.get("X-Active-Role-Filter"),
                enforce_daemon_active=False,
            )
        except PersonaEscalationError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except JwksUnavailableError as exc:
            raise HTTPException(status_code=503, detail=str(exc), headers={"Retry-After": "30"}) from exc
        except JwtVerificationError as exc:
            raise HTTPException(status_code=401, detail=str(exc)) from exc

        if principal.is_app_only_daemon:
            raise HTTPException(
                status_code=403,
                detail="DAEMON_SESSION_COOKIE_FORBIDDEN: App-only sync daemons cannot establish browser BFF cookies.",
            )

        if not principal.granted_roles:
            raise HTTPException(
                status_code=403,
                detail="ZERO_ASSIGNED_APP_ROLES: Contact corporate IT to assign a Quotation Workbench role.",
            )

        await sync_principal_audit_mirror_to_pg(getattr(request.app.state, "pg_pool", None), principal)

        app_env = os.getenv("APP_ENV", cfg.app_env)
        fwd_proto = (
            (request.headers.get("x-forwarded-proto") or "").split(",")[0].strip().lower()
        )
        is_https = (
            _is_cloud_runtime(app_env) or request.url.scheme == "https" or fwd_proto == "https"
        )
        ttl_sec = compute_verified_jwt_remaining_ttl_seconds(raw_token)

        resp = JSONResponse(
            status_code=200,
            content={
                "session_established": True,
                "max_age_seconds": ttl_sec,
                "display_name": principal.display_name,
                "upn_snapshot": principal.upn_snapshot,
            },
        )
        set_bff_session_cookie(
            resp,
            raw_jwt=raw_token,
            is_https=is_https,
            max_age_seconds=ttl_sec,
        )
        resp.headers["Cache-Control"] = "no-store"
        return resp

    register_auth_logout_route(app)
    register_local_dev_token_route(app)

    @app.get("/api/v1/auth/me", tags=["identity-rbac"])
    async def get_current_principal_profile(
        request: Request,
        principal: AuthenticatedPrincipal = Depends(get_authenticated_principal),
    ) -> JSONResponse:
        eff_epoch_id: str | None = None
        eff_merkle_root = ""
        epoch_svc = getattr(request.app.state, "epoch_release_use_case", None) or getattr(
            request.app.state, "supply_epoch_release_service", None
        )
        if epoch_svc is not None:
            try:
                hdr = await epoch_svc.get_active_epoch_header(principal.tenant_id)
                if isinstance(hdr, dict) and hdr.get("epoch_code"):
                    eff_epoch_id = str(hdr["epoch_code"])
                    eff_merkle_root = str(hdr.get("merkle_root_sha256") or "")
            except LookupError:
                eff_epoch_id = None
                eff_merkle_root = ""
        from src.core.shared_kernel.identity_and_governance import (
            can_principal_inspect_workflow_traces,
            parse_trace_xray_allowed_oids,
        )

        allowed_trace_oids = parse_trace_xray_allowed_oids(os.getenv("TRACE_XRAY_ALLOWED_OIDS", ""))
        can_inspect_traces = can_principal_inspect_workflow_traces(principal, allowed_trace_oids)
        return JSONResponse(
            status_code=200,
            content={
                "tenant_id": str(principal.tenant_id),
                "entra_tid": str(principal.entra_tid),
                "entra_oid": str(principal.entra_oid),
                "actor_hash8": principal.actor_hash8,
                "principal_kind": principal.principal_kind.value,
                "display_name": principal.display_name,
                "upn_snapshot": principal.upn_snapshot,
                "granted_roles": sorted(r.value for r in principal.granted_roles),
                "effective_roles": sorted(r.value for r in principal.effective_roles),
                "is_persona_filtered": principal.is_persona_filtered,
                "effective_permissions": sorted(p.value for p in principal.effective_permissions),
                "can_inspect_workflow_traces": can_inspect_traces,
                "auth_mode": principal.auth_mode.value,
                "token_uti": principal.token_uti,
                "auth_age_seconds": principal.auth_age_seconds,
                "active_cartridge_epoch_id": eff_epoch_id,
                "active_cartridge_merkle_root": eff_merkle_root,
            },
        )

    @app.get("/api/v1/admin/migrations", tags=["platform-governance"])
    async def get_schema_migrations_ledger(
        request: Request,
        principal: AuthenticatedPrincipal = Depends(
            _require_permission(SystemPermission.INSPECT_SCHEMA_AND_WORM_AUDIT)
        ),
    ) -> JSONResponse:
        fetch_fn = getattr(request.app.state, "fetch_migrations_and_security_posture_fn", None)
        if not callable(fetch_fn):
            raise HTTPException(
                status_code=503, detail="Migrations ledger reader is not initialized."
            )
        pg_status, migrations_list, all_verified, security_posture = await fetch_fn()
        return JSONResponse(
            status_code=200,
            content={
                "tenant_id": str(principal.tenant_id),
                "viewer_oid": str(principal.entra_oid),
                "viewer_effective_roles": sorted(r.value for r in principal.effective_roles),
                "can_govern_finops": principal.has_permission(
                    SystemPermission.GOVERN_FINOPS_BUDGET_AND_KILL_SWITCH
                ),
                "postgres_pgbouncer_6432": pg_status,
                "pg_runtime_security_posture": security_posture,
                "all_checksums_verified": all_verified,
                "migration_count": len(migrations_list),
                "migrations": migrations_list,
            },
        )

    @app.get("/api/v1/finops/summary", tags=["platform-finops"])
    async def get_finops_micro_rupee_summary(
        request: Request,
        principal: AuthenticatedPrincipal = Depends(
            _require_permission(SystemPermission.VIEW_WORKBENCH_AND_INVENTORY)
        ),
    ) -> JSONResponse:
        finops_port: FinOpsTelemetryPort = request.app.state.finops_port
        rollup, recent = await finops_port.get_tenant_finops_summary(
            principal.tenant_id, recent_limit=15
        )
        return JSONResponse(
            status_code=200,
            content={
                "storage_mode": str(
                    getattr(request.app.state, "storage_mode_label", "INJECTED_HARNESS")
                ),
                "summary": asdict(rollup),
                "recent_events": [asdict(r) for r in recent],
            },
        )

    @app.get("/api/v1/governance/worm-pins", tags=["platform-governance"])
    async def get_governance_worm_pins(
        request: Request,
        limit: int = Query(default=25, ge=1, le=200),
        offset: int = Query(default=0, ge=0),
        event_type: str | None = Query(default=None),
        q: str | None = Query(default=None),
        principal: AuthenticatedPrincipal = Depends(
            _require_permission(SystemPermission.VIEW_WORKBENCH_AND_INVENTORY)
        ),
    ) -> JSONResponse:
        worm_port: GovernanceWormNotaryPort = request.app.state.worm_notary_port
        pins, report = await worm_port.list_and_verify_recent_pins(
            principal.tenant_id,
            limit=limit,
            offset=offset,
            event_type=event_type,
            search_query=q,
        )
        return JSONResponse(
            status_code=200,
            content={
                "tenant_id": str(principal.tenant_id),
                "active_notary_key_id": worm_port.active_key_id,
                "active_notary_public_key_hex": worm_port.active_public_key_hex,
                "chain_valid": report.chain_valid,
                "checked_row_count": report.checked_row_count,
                "head_chain_sha256": report.head_chain_sha256,
                "failure_reason": report.failure_reason,
                "total_count": report.total_count,
                "filtered_count": report.filtered_count,
                "offset": offset,
                "limit": limit,
                "has_more": (offset + len(pins)) < report.filtered_count,
                "pins": [asdict(p) for p in pins],
            },
        )

    @app.get("/api/v1/platform/batches/latest", tags=["platform-queue"], include_in_schema=False)
    async def get_latest_platform_batch(
        request: Request,
        principal: AuthenticatedPrincipal = Depends(
            _require_permission(SystemPermission.VIEW_WORKBENCH_AND_INVENTORY)
        ),
    ) -> JSONResponse:
        if _is_cloud_runtime(os.getenv("APP_ENV", cfg.app_env)):
            raise HTTPException(status_code=404, detail="Route not found.")
        queue_port: PlatformFencedJobQueuePort = request.app.state.fenced_queue_port
        latest_id = await queue_port.get_latest_batch_id(principal.tenant_id)
        if not latest_id:
            return JSONResponse(
                status_code=200, content={"latest_batch_id": None, "snapshot": None}
            )
        snap = await queue_port.query_batch_progress(
            principal.tenant_id,
            batch_id=UUID(latest_id),
            since_seq=0,
        )
        return JSONResponse(
            status_code=200,
            content={
                "latest_batch_id": latest_id,
                "snapshot": asdict(snap) if snap is not None else None,
            },
        )

    @app.get(
        "/api/v1/platform/batches/{batch_id}/progress",
        tags=["platform-queue"],
        include_in_schema=False,
    )
    async def get_platform_batch_progress(
        batch_id: UUID,
        request: Request,
        since_seq: int = Query(default=0, ge=0),
        principal: AuthenticatedPrincipal = Depends(
            _require_permission(SystemPermission.VIEW_WORKBENCH_AND_INVENTORY)
        ),
    ) -> Response:
        if _is_cloud_runtime(os.getenv("APP_ENV", cfg.app_env)):
            raise HTTPException(status_code=404, detail="Route not found.")
        if_none_match = request.headers.get("If-None-Match")
        queue_port: PlatformFencedJobQueuePort = request.app.state.fenced_queue_port
        snap = await queue_port.query_batch_progress(
            principal.tenant_id,
            batch_id=batch_id,
            since_seq=since_seq,
            if_none_match=if_none_match,
        )
        if snap is None:
            raise HTTPException(status_code=404, detail=f"Batch '{batch_id}' not found.")
        if snap.not_modified_304:
            return Response(
                status_code=304,
                headers={"ETag": snap.weak_etag, "Cache-Control": "no-cache"},
            )
        return JSONResponse(
            status_code=200,
            headers={"ETag": snap.weak_etag, "Cache-Control": "no-cache"},
            content=asdict(snap),
        )

    mount_zero_node_workbench_spa(
        app=app,
        dist_dir=resolved_dist,
        fallback_html=LEGACY_WEB_INDEX_HTML,
        branding_favicon_path=_resolve_cartridge_branding_asset("favicon", app_env=cfg.app_env),
        install_gzip_middleware=False,
    )
    return app


__all__ = [
    "CatalogCompilerExplorerDrivingAdapter",
    "CatalogIngestionDrivingAdapter",
    "CohortDiscoveryDrivingAdapter",
    "DEFAULT_CONTAINER_DIST_DIR",
    "GatewaySettings",
    "LEGACY_WEB_INDEX_HTML",
    "LOCAL_VITE_DIST_DIR",
    "ProposalTemplateStudioDrivingAdapter",
    "REPO_ROOT",
    "create_app",
    "register_auth_logout_route",
    "register_demand_exception_handlers",
    "register_lifo_security_and_gzip_middleware",
    "register_supply_exception_handlers",
]

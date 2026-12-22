"""FastAPI Router for Self-Service Corporate Directory Discovery, 2-Touch Role Grants & Instant Revocation (`FR-01`).

Coordinates (`RULE-03`):
- [Row 6: System of Interaction x Col 1: Stateless FastAPI Gateway Router (`Control Plane -> Operations -> Team & Access`)]
- Is It a Sidecar?: NO (mounted inside `src/adapters/driving/web_api/app.py`).

Exposes 5 Canonical Endpoints (`/api/v1/ops/users/*`):
1. `GET /api/v1/ops/users/directory-search?q=<prefix>` (read-only Graph `User.ReadBasic.All`, `<= 25` results, `FINOPS_ADMIN`)
2. `GET /api/v1/ops/users/access-roster` (active/revoked PG16 bindings, pending 2-Touch proposals, 2-Key Continuity health)
3. `POST /api/v1/ops/users/grants` (`200` 1-Touch `QE` + optional Routing Roster OR `202` 2-Touch `CS/SA/FA`, `<= 900s` step-up + CSRF + WORM)
4. `POST /api/v1/ops/users/proposals/{proposal_id}/countersign` (`200`, `<= 900s` step-up + distinct OID + peer role + CSRF + WORM)
5. `POST /api/v1/ops/users/{target_oid}/revoke` (`200`, `<= 900s` step-up + lockout guard + `< 1s` cutoff fence + `is_available = FALSE` + CSRF + WORM)
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timezone
import hashlib
from typing import Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Body, Depends, Header, HTTPException, Query, Request
from fastapi.responses import JSONResponse

from src.adapters.driving.web_api.auth_entra_oidc import (
    build_require_any_permission,
    enforce_step_up_freshness_or_401,
)
from src.adapters.driving.web_api.ops_wire_contracts import (
    CountersignUserAccessProposalRequest,
    CountersignUserAccessProposalResponse,
    DirectoryUserSearchItemWire,
    DirectoryUserSearchResponse,
    GrantUserAccessRequest,
    GrantUserAccessResponse,
    OpsUserAccessRosterResponse,
    PrincipalRevocationFenceWire,
    RevokeUserAccessRequest,
    RevokeUserAccessResponse,
    TeamAccessPrincipalSummaryWire,
    TwoKeyContinuityHealthWire,
    UserAccessProposalWire,
    UserRoleBindingWire,
)
from src.adapters.driving.web_api.supply_wire_contracts import (
    SUPPLY_COMMITTED_WAL_LSN_HEADER_NAME,
    require_unconditional_csrf_header,
)
from src.core.contexts.platform_operations.user_access_governance import (
    AccessRoleSeparationOfDutiesError,
    CrossTenantAccessMutationForbiddenError,
    ExternalGuestConfirmationRequiredError,
    GrantExecutionLane,
    LastFinopsAdminLockoutForbiddenError,
    RoutingRosterOnboardingSpec,
    SelfGrantOrCountersignForbiddenError,
    TwoKeyAccessContinuityReport,
    TwoKeyContinuityConfirmationRequiredError,
    UserAccessProposalStateError,
    UserAccessValidationError,
    evaluate_access_continuity_health,
    evaluate_proposal_countersign_command,
    evaluate_role_grant_command,
    evaluate_user_revocation_command,
    parse_governable_role_code,
)
from src.core.ports.driven.user_access_governance_ports import (
    AtomicRoutingRosterOnboardingInput,
    CorporateDirectoryDiscoveryPort,
    DelegatedGraphTokenRequiredError,
    MS_GRAPH_DELEGATED_TOKEN_HEADER_NAME,
    PrincipalRevocationFenceRecord,
    TenantUserAccessGovernanceRepositoryPort,
    TenantUserAccessProposalRecord,
    TenantUserRoleBindingRecord,
    UserAccessProposalStatus,
    WorkbenchUserOnboardingState,
)
from src.core.shared_kernel.identity_and_governance import (
    AuthenticatedPrincipal,
    MAX_SAFETY_SIGN_AUTH_AGE_SECONDS,
    StepUpReauthRequiredError,
    SystemPermission,
    SystemRole,
)
from src.core.shared_kernel.telemetry_context import parse_or_mint_w3c_trace_ids
from src.core.shared_kernel.worm_ledger import (
    WormGovernanceEventType,
    WormGovernancePinInput,
    apply_or_void_governance_pin_async,
    canonicalize_jcs_bytes,
)


def _resolve_directory_port(app_state: Any) -> CorporateDirectoryDiscoveryPort:
    port = getattr(app_state, "corporate_directory_discovery_port", None)
    if port is None:
        port = getattr(app_state, "directory_discovery_port", None)
    if port is None:
        raise HTTPException(
            status_code=503,
            detail="Corporate directory discovery port is not initialized.",
        )
    return port


def _resolve_user_access_repo(app_state: Any) -> TenantUserAccessGovernanceRepositoryPort:
    repo = getattr(app_state, "user_access_governance_repo", None)
    if repo is None:
        repo = getattr(app_state, "tenant_user_access_governance_repo", None)
    if repo is None:
        raise HTTPException(
            status_code=503,
            detail="Tenant user access governance repository is not initialized.",
        )
    return repo


def _resolve_worm_notary_port(app_state: Any) -> Any:
    worm = getattr(app_state, "worm_notary_port", None)
    if worm is None:
        raise HTTPException(status_code=503, detail="WORM notary port is not initialized.")
    return worm


def _raise_structured_http_error(
    status_code: int,
    error_code: str,
    message: str,
) -> HTTPException:
    return HTTPException(
        status_code=status_code,
        detail={
            "code": error_code,
            "error_code": error_code,
            "message": message,
        },
    )


async def _append_user_access_worm_pin(
    app_state: Any,
    principal: AuthenticatedPrincipal,
    *,
    event_type: WormGovernanceEventType,
    reason_code: str,
    payload: dict[str, Any],
) -> tuple[UUID, WormGovernancePinInput]:
    """Append the pin and return its event id with the input, so a rejected change can be voided."""
    worm = _resolve_worm_notary_port(app_state)
    payload_sha = hashlib.sha256(canonicalize_jcs_bytes(payload)).hexdigest()
    pin_input = WormGovernancePinInput(
        event_id=uuid4(),
        tenant_id=principal.tenant_id,
        event_type=event_type,
        file_sha256=payload_sha,
        claim_check_uri=f"claim://worm-governance-pins/{payload_sha}",
        entra_tid=principal.entra_tid,
        entra_oid=principal.entra_oid,
        actor_display_snapshot=principal.display_name,
        roles_exercised=tuple(sorted(r.value for r in principal.effective_roles)),
        token_uti=principal.token_uti,
        auth_mode=principal.auth_mode.value,
        reason_code=reason_code,
        decision_payload=payload,
    )
    receipt = await worm.append_signed_governance_pin(pin_input)
    return UUID(str(receipt.event_id)), pin_input


def _serialize_binding_wire(rec: TenantUserRoleBindingRecord) -> UserRoleBindingWire:
    return UserRoleBindingWire(
        tenant_id=str(rec.tenant_id),
        entra_oid=str(rec.entra_oid),
        display_name=rec.display_name,
        upn=rec.upn,
        role_code=rec.role_code.value,
        binding_status=rec.binding_status,
        grant_origin=rec.grant_origin,
        is_external_guest=rec.is_external_guest,
        guest_confirmed_by_oid=str(rec.guest_confirmed_by_oid) if rec.guest_confirmed_by_oid else None,
        granted_by_oid=str(rec.granted_by_oid),
        countersigned_by_oid=str(rec.countersigned_by_oid) if rec.countersigned_by_oid else None,
        proposal_id=str(rec.proposal_id) if rec.proposal_id else None,
        grant_worm_event_id=str(rec.grant_worm_event_id) if rec.grant_worm_event_id else None,
        revoke_worm_event_id=str(rec.revoke_worm_event_id) if rec.revoke_worm_event_id else None,
        revoked_by_oid=str(rec.revoked_by_oid) if rec.revoked_by_oid else None,
        revoke_reason=rec.revoke_reason,
        granted_at_utc=rec.granted_at_utc.isoformat(),
        revoked_at_utc=rec.revoked_at_utc.isoformat() if rec.revoked_at_utc else None,
    )


def _serialize_proposal_wire(rec: TenantUserAccessProposalRecord) -> UserAccessProposalWire:
    return UserAccessProposalWire(
        proposal_id=str(rec.proposal_id),
        tenant_id=str(rec.tenant_id),
        target_entra_oid=str(rec.target_entra_oid),
        target_display_name=rec.target_display_name,
        target_upn=rec.target_upn,
        is_external_guest=rec.is_external_guest,
        guest_confirmed=rec.guest_confirmed,
        requested_role_code=rec.requested_role_code.value,
        justification=rec.justification,
        proposer_entra_oid=str(rec.proposer_entra_oid),
        proposer_display_name=rec.proposer_display_name,
        proposer_auth_age_seconds=rec.proposer_auth_age_seconds,
        countersigner_entra_oid=str(rec.countersigner_entra_oid) if rec.countersigner_entra_oid else None,
        countersigner_display_name=rec.countersigner_display_name,
        countersigner_auth_age_seconds=rec.countersigner_auth_age_seconds,
        proposal_status=rec.proposal_status.value,
        propose_worm_event_id=str(rec.propose_worm_event_id) if rec.propose_worm_event_id else None,
        ratify_worm_event_id=str(rec.ratify_worm_event_id) if rec.ratify_worm_event_id else None,
        reject_reason=rec.reject_reason,
        created_at_utc=rec.created_at_utc.isoformat(),
        expires_at_utc=rec.expires_at_utc.isoformat(),
        decided_at_utc=rec.decided_at_utc.isoformat() if rec.decided_at_utc else None,
    )


def _serialize_fence_wire(rec: PrincipalRevocationFenceRecord) -> PrincipalRevocationFenceWire:
    return PrincipalRevocationFenceWire(
        tenant_id=str(rec.tenant_id),
        entra_oid=str(rec.entra_oid),
        revoked_tokens_issued_at_or_before_epoch=rec.revoked_tokens_issued_at_or_before_epoch,
        is_suspended=rec.is_suspended,
        revoked_by_oid=str(rec.revoked_by_oid),
        reason_code=rec.reason_code,
        worm_event_id=str(rec.worm_event_id) if rec.worm_event_id else None,
        updated_at_utc=rec.updated_at_utc.isoformat(),
    )


def _serialize_continuity_wire(rep: TwoKeyAccessContinuityReport) -> TwoKeyContinuityHealthWire:
    return TwoKeyContinuityHealthWire(
        active_finops_admin_count=rep.active_finops_admin_count,
        active_catalog_steward_count=rep.active_catalog_steward_count,
        active_safety_approver_count=rep.active_safety_approver_count,
        healthy_two_key_continuity=rep.healthy_two_key_continuity,
        warnings=list(rep.warnings),
    )


def _classify_onboarding_state(
    *,
    active_roles: set[str],
    pending_roles: set[str],
    revoked_roles: set[str],
) -> WorkbenchUserOnboardingState:
    if active_roles:
        return WorkbenchUserOnboardingState.ACTIVE
    if pending_roles:
        return WorkbenchUserOnboardingState.PENDING_TWO_TOUCH
    if revoked_roles:
        return WorkbenchUserOnboardingState.REVOKED
    return WorkbenchUserOnboardingState.NOT_ONBOARDED


async def _enforce_optional_wal_fence(
    app_state: Any,
    min_wal_lsn_query: str | None,
    min_wal_lsn_header: str | None,
) -> None:
    chosen = (min_wal_lsn_query or min_wal_lsn_header or "").strip()
    if not chosen:
        return
    fence_port = getattr(app_state, "supply_wal_fence_port", None)
    if fence_port is None:
        return
    fenced_ok = await fence_port.fence_min_wal_lsn(chosen)
    if not fenced_ok:
        raise HTTPException(
            status_code=503,
            detail="READ_REPLICA_WAL_LSN_FENCE_UNAVAILABLE",
            headers={"Retry-After": "1"},
        )


def build_ops_user_access_router(
    *,
    get_authenticated_principal: Callable[..., Any],
    require_permission: Callable[..., Callable[..., Any]],
) -> APIRouter:
    """Constructs the `5`-op `/api/v1/ops/users` corporate directory & user access governance router."""
    _ = require_permission
    require_any_permission = build_require_any_permission(get_authenticated_principal)
    router = APIRouter(prefix="/api/v1/ops/users", tags=["platform-ops"])

    @router.get("/directory-search", response_model=DirectoryUserSearchResponse)
    async def search_corporate_directory_users(
        request: Request,
        q: str = Query(default="", max_length=64),
        limit: int = Query(default=25, ge=1, le=25),
        min_wal_lsn: str | None = Query(default=None, max_length=64),
        x_min_wal_lsn: str | None = Header(default=None, alias="X-Min-Wal-Lsn", max_length=64),
        x_ms_graph_delegated_token: str | None = Header(
            default=None,
            alias=MS_GRAPH_DELEGATED_TOKEN_HEADER_NAME,
            max_length=16384,
        ),
        principal: AuthenticatedPrincipal = Depends(
            require_any_permission(
                SystemPermission.GOVERN_FINOPS_BUDGET_AND_KILL_SWITCH,
                SystemPermission.MANAGE_FINOPS_AND_TENANT_POLICY,
            )
        ),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        await _enforce_optional_wal_fence(request.app.state, min_wal_lsn, x_min_wal_lsn)
        dir_port = _resolve_directory_port(request.app.state)
        access_repo = _resolve_user_access_repo(request.app.state)

        try:
            candidates = await dir_port.search_enabled_directory_users_async(
                tenant_id=principal.tenant_id,
                expected_entra_tid=principal.entra_tid,
                query_prefix=q,
                limit=limit,
                delegated_graph_access_token=x_ms_graph_delegated_token,
                expected_actor_oid=principal.entra_oid,
            )
        except DelegatedGraphTokenRequiredError as exc:
            raise _raise_structured_http_error(
                401,
                "GRAPH_DELEGATED_TOKEN_REQUIRED",
                str(exc),
            ) from exc
        except PermissionError as exc:
            raise _raise_structured_http_error(
                403,
                "GRAPH_USER_READBASIC_FORBIDDEN",
                str(exc),
            ) from exc
        all_bindings = await access_repo.list_all_role_bindings_ro_async(
            tenant_id=principal.tenant_id
        )
        pending_props = await access_repo.list_access_proposals_ro_async(
            tenant_id=principal.tenant_id,
            status_filter=UserAccessProposalStatus.PENDING_COUNTERSIGN,
        )

        active_by_oid: dict[UUID, set[str]] = {}
        revoked_by_oid: dict[UUID, set[str]] = {}
        for b in all_bindings:
            if b.binding_status == "ACTIVE":
                active_by_oid.setdefault(b.entra_oid, set()).add(b.role_code.value)
            else:
                revoked_by_oid.setdefault(b.entra_oid, set()).add(b.role_code.value)

        pending_by_oid: dict[UUID, set[str]] = {}
        for p in pending_props:
            pending_by_oid.setdefault(p.target_entra_oid, set()).add(p.requested_role_code.value)

        wire_items: list[DirectoryUserSearchItemWire] = []
        for cand in candidates:
            if cand.entra_tid != principal.entra_tid:
                continue
            act_set = active_by_oid.get(cand.entra_oid, set())
            pend_set = pending_by_oid.get(cand.entra_oid, set())
            rev_set = revoked_by_oid.get(cand.entra_oid, set())
            state = _classify_onboarding_state(
                active_roles=act_set,
                pending_roles=pend_set,
                revoked_roles=rev_set,
            )
            wire_items.append(
                DirectoryUserSearchItemWire(
                    entra_tid=str(cand.entra_tid),
                    entra_oid=str(cand.entra_oid),
                    display_name=cand.display_name,
                    upn=cand.upn,
                    mail=cand.mail,
                    account_enabled=cand.account_enabled,
                    account_kind=cand.account_kind.value,
                    onboarding_state=state.value,
                    active_roles=sorted(act_set),
                    pending_proposal_roles=sorted(pend_set),
                )
            )

        body = DirectoryUserSearchResponse(
            query=q.strip(),
            candidates=wire_items,
        ).model_dump(mode="json")
        return JSONResponse(
            status_code=200,
            headers={"traceparent": traceparent, "Cache-Control": "no-store"},
            content=body,
        )

    @router.get("/access-roster", response_model=OpsUserAccessRosterResponse)
    async def get_user_access_roster(
        request: Request,
        min_wal_lsn: str | None = Query(default=None, max_length=64),
        x_min_wal_lsn: str | None = Header(default=None, alias="X-Min-Wal-Lsn", max_length=64),
        principal: AuthenticatedPrincipal = Depends(
            require_any_permission(
                SystemPermission.GOVERN_FINOPS_BUDGET_AND_KILL_SWITCH,
                SystemPermission.MANAGE_FINOPS_AND_TENANT_POLICY,
                SystemPermission.RATIFY_STATUTORY_CERT_OR_SAFETY_REVOKE,
                SystemPermission.COSIGN_EPOCH_SAFETY_SEAL,
                SystemPermission.CURATE_GRAMMAR_PREFERENCES_AND_TEMPLATES,
                SystemPermission.INSPECT_SCHEMA_AND_WORM_AUDIT,
            )
        ),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        await _enforce_optional_wal_fence(request.app.state, min_wal_lsn, x_min_wal_lsn)
        access_repo = _resolve_user_access_repo(request.app.state)

        all_bindings = await access_repo.list_all_role_bindings_ro_async(
            tenant_id=principal.tenant_id
        )
        pending_props = await access_repo.list_access_proposals_ro_async(
            tenant_id=principal.tenant_id,
            status_filter=UserAccessProposalStatus.PENDING_COUNTERSIGN,
        )

        active_roles_by_oid: dict[UUID, set[SystemRole]] = {}
        meta_by_oid: dict[UUID, tuple[str, str, bool]] = {}
        active_strs_by_oid: dict[UUID, set[str]] = {}
        revoked_strs_by_oid: dict[UUID, set[str]] = {}
        pending_strs_by_oid: dict[UUID, set[str]] = {}

        for b in all_bindings:
            meta_by_oid[b.entra_oid] = (b.display_name, b.upn, b.is_external_guest)
            if b.binding_status == "ACTIVE":
                active_roles_by_oid.setdefault(b.entra_oid, set()).add(b.role_code)
                active_strs_by_oid.setdefault(b.entra_oid, set()).add(b.role_code.value)
            else:
                revoked_strs_by_oid.setdefault(b.entra_oid, set()).add(b.role_code.value)

        for p in pending_props:
            meta_by_oid.setdefault(
                p.target_entra_oid,
                (p.target_display_name, p.target_upn, p.is_external_guest),
            )
            pending_strs_by_oid.setdefault(p.target_entra_oid, set()).add(
                p.requested_role_code.value
            )

        continuity = evaluate_access_continuity_health(
            {oid: frozenset(roles) for oid, roles in active_roles_by_oid.items()}
        )

        principal_summaries: list[TeamAccessPrincipalSummaryWire] = []
        for oid, (disp, upn, is_guest) in sorted(
            meta_by_oid.items(), key=lambda kv: (kv[1][0].lower(), str(kv[0]))
        ):
            act_set = active_strs_by_oid.get(oid, set())
            rev_set = revoked_strs_by_oid.get(oid, set()) - act_set
            pend_set = pending_strs_by_oid.get(oid, set())
            state = _classify_onboarding_state(
                active_roles=act_set,
                pending_roles=pend_set,
                revoked_roles=rev_set,
            )
            principal_summaries.append(
                TeamAccessPrincipalSummaryWire(
                    entra_oid=str(oid),
                    display_name=disp,
                    upn=upn,
                    is_external_guest=is_guest,
                    onboarding_state=state.value,
                    active_roles=sorted(act_set),
                    revoked_roles=sorted(rev_set),
                    pending_proposal_roles=sorted(pend_set),
                )
            )

        body = OpsUserAccessRosterResponse(
            tenant_id=str(principal.tenant_id),
            continuity_health=_serialize_continuity_wire(continuity),
            principals=principal_summaries,
            bindings=[_serialize_binding_wire(b) for b in all_bindings],
            pending_proposals=[_serialize_proposal_wire(p) for p in pending_props],
        ).model_dump(mode="json")
        return JSONResponse(
            status_code=200,
            headers={"traceparent": traceparent, "Cache-Control": "no-store"},
            content=body,
        )

    @router.post(
        "/grants",
        response_model=GrantUserAccessResponse,
        responses={
            200: {"model": GrantUserAccessResponse},
            202: {"model": GrantUserAccessResponse},
        },
        dependencies=[Depends(require_unconditional_csrf_header)],
    )
    async def grant_or_propose_user_access(
        req: GrantUserAccessRequest,
        request: Request,
        principal: AuthenticatedPrincipal = Depends(
            require_any_permission(
                SystemPermission.GOVERN_FINOPS_BUDGET_AND_KILL_SWITCH,
                SystemPermission.MANAGE_FINOPS_AND_TENANT_POLICY,
                strict_revocation=True,
                require_step_up_max_age_seconds=MAX_SAFETY_SIGN_AUTH_AGE_SECONDS,
            )
        ),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        access_repo = _resolve_user_access_repo(request.app.state)
        _resolve_worm_notary_port(request.app.state)

        roster_input: RoutingRosterOnboardingSpec | None = None
        if req.routing_roster_onboarding is not None:
            roster_input = RoutingRosterOnboardingSpec(
                enroll_in_routing_roster=req.routing_roster_onboarding.enroll_in_routing_roster,
                is_senior_reviewer=req.routing_roster_onboarding.is_senior_reviewer,
                max_wip_cap=req.routing_roster_onboarding.max_wip_cap,
                specialty_families=tuple(req.routing_roster_onboarding.specialty_families),
            )
        elif req.enroll_in_routing_roster:
            roster_input = RoutingRosterOnboardingSpec(
                enroll_in_routing_roster=True,
                is_senior_reviewer=req.is_senior_reviewer,
                max_wip_cap=req.max_wip_cap,
                specialty_families=tuple(req.specialty_families),
            )

        # RT-4: the target's directory tenant must be known. Without a stated tenant id the grant
        # is allowed only for a person this tenant already has on record (re-grant, extra role,
        # activation of an earlier proposal).
        target_already_recorded = False
        if req.target_entra_tid is None:
            known_bindings = await access_repo.list_all_role_bindings_ro_async(tenant_id=principal.tenant_id)
            target_already_recorded = any(b.entra_oid == req.target_entra_oid for b in known_bindings)
            if not target_already_recorded:
                known_proposals = await access_repo.list_access_proposals_ro_async(
                    tenant_id=principal.tenant_id, limit=200
                )
                target_already_recorded = any(
                    p.target_entra_oid == req.target_entra_oid for p in known_proposals
                )

        try:
            requested_role = parse_governable_role_code(req.requested_role_code)
            decision = evaluate_role_grant_command(
                actor=principal,
                target_entra_oid=req.target_entra_oid,
                target_display_name=req.target_display_name,
                target_upn=req.target_upn,
                requested_role=requested_role,
                justification=req.justification,
                confirm_external_guest=req.confirm_external_guest,
                target_entra_tid=req.target_entra_tid,
                target_already_recorded_in_tenant=target_already_recorded,
                routing_roster_input=roster_input,
            )
        except StepUpReauthRequiredError as exc:
            enforce_step_up_freshness_or_401(principal)
            raise _raise_structured_http_error(401, "STEP_UP_REAUTH_REQUIRED", str(exc)) from exc
        except SelfGrantOrCountersignForbiddenError as exc:
            raise _raise_structured_http_error(403, exc.error_code, str(exc)) from exc
        except (CrossTenantAccessMutationForbiddenError, AccessRoleSeparationOfDutiesError) as exc:
            raise _raise_structured_http_error(403, exc.error_code, str(exc)) from exc
        except PermissionError as exc:
            raise _raise_structured_http_error(403, "USER_ACCESS_GOVERNANCE_FORBIDDEN", str(exc)) from exc
        except ExternalGuestConfirmationRequiredError as exc:
            raise _raise_structured_http_error(422, exc.error_code, str(exc)) from exc
        except UserAccessValidationError as exc:
            raise _raise_structured_http_error(422, exc.error_code, str(exc)) from exc

        if decision.execution_lane is GrantExecutionLane.ONE_TOUCH_IMMEDIATE:
            eff_roster = (
                AtomicRoutingRosterOnboardingInput(
                    enroll_in_routing_roster=decision.enroll_in_routing_roster,
                    is_senior_reviewer=decision.is_senior_reviewer,
                    max_wip_cap=decision.max_wip_cap,
                    specialty_families=decision.specialty_families,
                )
                if decision.enroll_in_routing_roster
                else None
            )
            reason_code = (
                "USER_ACCESS_1TOUCH_QE_GRANTED"
                if decision.requested_role is SystemRole.QUOTATION_ENGINEER
                else "USER_ACCESS_1TOUCH_ROLE_GRANTED"
            )
            worm_id, worm_pin_input = await _append_user_access_worm_pin(
                request.app.state,
                principal,
                event_type=WormGovernanceEventType.USER_ACCESS_ROLE_GRANTED,
                reason_code=reason_code,
                payload={
                    "action": "GRANT_USER_ROLE_1TOUCH",
                    "enroll_in_routing_roster": decision.enroll_in_routing_roster,
                    "is_external_guest": decision.is_external_guest,
                    "max_wip_cap": decision.max_wip_cap,
                    "role_code": decision.requested_role.value,
                    "target_entra_oid": str(decision.target_entra_oid),
                },
            )
            binding, wal_lsn = await apply_or_void_governance_pin_async(
                _resolve_worm_notary_port(request.app.state),
                worm_pin_input,
                access_repo.grant_direct_one_touch_role_async(
                    tenant_id=principal.tenant_id,
                    entra_tid=principal.entra_tid,
                    target_entra_oid=decision.target_entra_oid,
                    target_display_name=decision.target_display_name,
                    target_upn=decision.target_upn,
                    is_external_guest=decision.is_external_guest,
                    guest_confirmed_by_oid=decision.guest_confirmed_by_oid,
                    role_code=decision.requested_role,
                    granted_by_oid=principal.entra_oid,
                    grant_worm_event_id=worm_id,
                    routing_roster_input=eff_roster,
                ),
            )
            body = GrantUserAccessResponse(
                execution_lane=decision.execution_lane.value,
                binding=_serialize_binding_wire(binding),
                proposal=None,
                worm_event_id=str(worm_id),
                committed_wal_lsn=wal_lsn,
            ).model_dump(mode="json")
            return JSONResponse(
                status_code=200,
                headers={
                    "traceparent": traceparent,
                    "Cache-Control": "no-store",
                    SUPPLY_COMMITTED_WAL_LSN_HEADER_NAME: wal_lsn,
                },
                content=body,
            )

        worm_id, worm_pin_input = await _append_user_access_worm_pin(
            request.app.state,
            principal,
            event_type=WormGovernanceEventType.USER_ACCESS_ROLE_PROPOSED,
            reason_code="USER_ACCESS_2TOUCH_PROPOSED",
            payload={
                "action": "PROPOSE_USER_ROLE_2TOUCH",
                "is_external_guest": decision.is_external_guest,
                "justification": decision.cleaned_justification,
                "requested_role_code": decision.requested_role.value,
                "target_entra_oid": str(decision.target_entra_oid),
            },
        )
        proposal, wal_lsn = await apply_or_void_governance_pin_async(
            _resolve_worm_notary_port(request.app.state),
            worm_pin_input,
            access_repo.create_two_touch_access_proposal_async(
                tenant_id=principal.tenant_id,
                target_entra_oid=decision.target_entra_oid,
                target_display_name=decision.target_display_name,
                target_upn=decision.target_upn,
                is_external_guest=decision.is_external_guest,
                guest_confirmed=decision.is_external_guest,
                requested_role_code=decision.requested_role,
                justification=decision.cleaned_justification,
                proposer_entra_oid=principal.entra_oid,
                proposer_display_name=(principal.display_name or str(principal.entra_oid)).strip()[:160],
                proposer_auth_age_seconds=principal.auth_age_seconds,
                propose_worm_event_id=worm_id,
                ttl_hours=decision.ttl_hours,
            ),
        )
        body = GrantUserAccessResponse(
            execution_lane=decision.execution_lane.value,
            binding=None,
            proposal=_serialize_proposal_wire(proposal),
            worm_event_id=str(worm_id),
            committed_wal_lsn=wal_lsn,
        ).model_dump(mode="json")
        return JSONResponse(
            status_code=202,
            headers={
                "traceparent": traceparent,
                "Cache-Control": "no-store",
                SUPPLY_COMMITTED_WAL_LSN_HEADER_NAME: wal_lsn,
            },
            content=body,
        )

    @router.post(
        "/proposals/{proposal_id}/countersign",
        response_model=CountersignUserAccessProposalResponse,
        dependencies=[Depends(require_unconditional_csrf_header)],
    )
    async def countersign_user_access_proposal(
        proposal_id: UUID,
        request: Request,
        req: CountersignUserAccessProposalRequest | None = Body(default=None),
        principal: AuthenticatedPrincipal = Depends(get_authenticated_principal),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        enforce_step_up_freshness_or_401(
            principal,
            max_auth_age_seconds=MAX_SAFETY_SIGN_AUTH_AGE_SECONDS,
            actor_label="COUNTERSIGNER",
        )
        access_repo = _resolve_user_access_repo(request.app.state)
        _resolve_worm_notary_port(request.app.state)

        existing = await access_repo.get_access_proposal_ro_async(
            tenant_id=principal.tenant_id,
            proposal_id=proposal_id,
        )
        if existing is None:
            raise _raise_structured_http_error(
                404,
                "ACCESS_PROPOSAL_NOT_FOUND",
                f"Access proposal '{proposal_id}' was not found for this tenant.",
            )

        now_utc = datetime.now(timezone.utc)
        try:
            cs_decision = evaluate_proposal_countersign_command(
                countersigner=principal,
                proposal_id=existing.proposal_id,
                proposer_entra_oid=existing.proposer_entra_oid,
                target_entra_oid=existing.target_entra_oid,
                requested_role=existing.requested_role_code,
                proposal_status=existing.proposal_status.value,
                expires_at_utc=existing.expires_at_utc,
                now_utc=now_utc,
                is_external_guest=existing.is_external_guest,
                guest_confirmed=existing.guest_confirmed,
            )
        except StepUpReauthRequiredError as exc:
            enforce_step_up_freshness_or_401(principal, actor_label="COUNTERSIGNER")
            raise _raise_structured_http_error(401, "STEP_UP_REAUTH_REQUIRED", str(exc)) from exc
        except SelfGrantOrCountersignForbiddenError as exc:
            raise _raise_structured_http_error(403, exc.error_code, str(exc)) from exc
        except AccessRoleSeparationOfDutiesError as exc:
            raise _raise_structured_http_error(403, exc.error_code, str(exc)) from exc
        except PermissionError as exc:
            raise _raise_structured_http_error(403, "RBAC_SEPARATION_OF_DUTIES_BLOCK", str(exc)) from exc
        except UserAccessProposalStateError as exc:
            raise _raise_structured_http_error(409, exc.error_code, str(exc)) from exc
        except ExternalGuestConfirmationRequiredError as exc:
            raise _raise_structured_http_error(422, exc.error_code, str(exc)) from exc

        eff_note = (
            req.note
            if req is not None
            else "Peer-reviewed and ratified 2-touch access proposal"
        )
        worm_id, worm_pin_input = await _append_user_access_worm_pin(
            request.app.state,
            principal,
            event_type=WormGovernanceEventType.USER_ACCESS_ROLE_GRANTED,
            reason_code="USER_ACCESS_2TOUCH_RATIFIED",
            payload={
                "action": "RATIFY_USER_ROLE_2TOUCH",
                "note": eff_note,
                "proposal_id": str(proposal_id),
                "proposer_entra_oid": str(existing.proposer_entra_oid),
                "requested_role_code": existing.requested_role_code.value,
                "target_entra_oid": str(existing.target_entra_oid),
            },
        )
        try:
            ratified_prop, binding, wal_lsn = await apply_or_void_governance_pin_async(
                _resolve_worm_notary_port(request.app.state),
                worm_pin_input,
                access_repo.countersign_access_proposal_async(
                    tenant_id=principal.tenant_id,
                    entra_tid=principal.entra_tid,
                    proposal_id=proposal_id,
                    countersigner_entra_oid=cs_decision.countersigner_entra_oid,
                    countersigner_display_name=cs_decision.countersigner_display_name,
                    countersigner_auth_age_seconds=cs_decision.countersigner_auth_age_seconds,
                    ratify_worm_event_id=worm_id,
                ),
            )
        except SelfGrantOrCountersignForbiddenError as exc:
            raise _raise_structured_http_error(403, exc.error_code, str(exc)) from exc
        except UserAccessProposalStateError as exc:
            raise _raise_structured_http_error(409, exc.error_code, str(exc)) from exc
        except KeyError as exc:
            raise _raise_structured_http_error(404, "ACCESS_PROPOSAL_NOT_FOUND", str(exc)) from exc

        body = CountersignUserAccessProposalResponse(
            proposal=_serialize_proposal_wire(ratified_prop),
            binding=_serialize_binding_wire(binding),
            worm_event_id=str(worm_id),
            committed_wal_lsn=wal_lsn,
        ).model_dump(mode="json")
        return JSONResponse(
            status_code=200,
            headers={
                "traceparent": traceparent,
                "Cache-Control": "no-store",
                SUPPLY_COMMITTED_WAL_LSN_HEADER_NAME: wal_lsn,
            },
            content=body,
        )

    @router.post(
        "/{target_oid}/revoke",
        response_model=RevokeUserAccessResponse,
        dependencies=[Depends(require_unconditional_csrf_header)],
    )
    async def revoke_or_suspend_user_access(
        target_oid: UUID,
        req: RevokeUserAccessRequest,
        request: Request,
        principal: AuthenticatedPrincipal = Depends(
            require_any_permission(
                SystemPermission.GOVERN_FINOPS_BUDGET_AND_KILL_SWITCH,
                SystemPermission.MANAGE_FINOPS_AND_TENANT_POLICY,
                strict_revocation=True,
                require_step_up_max_age_seconds=MAX_SAFETY_SIGN_AUTH_AGE_SECONDS,
            )
        ),
    ) -> JSONResponse:
        traceparent, _, _ = parse_or_mint_w3c_trace_ids(request.headers.get("traceparent"))
        access_repo = _resolve_user_access_repo(request.app.state)
        _resolve_worm_notary_port(request.app.state)

        raw_role_tokens = list(req.role_codes_to_revoke)
        if req.role_code and req.role_code.strip():
            raw_role_tokens.append(req.role_code.strip())

        valid_role_map = {r.value: r for r in SystemRole}
        parsed_roles: list[SystemRole] = []
        for tok in raw_role_tokens:
            norm_tok = tok.strip().upper()
            if not norm_tok:
                continue
            if norm_tok not in valid_role_map:
                raise _raise_structured_http_error(
                    422,
                    "INVALID_SYSTEM_ROLE",
                    f"Unknown SystemRole '{norm_tok}' in role_codes_to_revoke.",
                )
            parsed_roles.append(valid_role_map[norm_tok])

        eff_suspend = (
            req.suspend_all_access
            if req.suspend_all_access is not None
            else (len(parsed_roles) == 0)
        )

        active_bindings = await access_repo.list_active_role_bindings_ro_async(
            tenant_id=principal.tenant_id
        )
        active_roles_by_oid: dict[UUID, set[SystemRole]] = {}
        for b in active_bindings:
            active_roles_by_oid.setdefault(b.entra_oid, set()).add(b.role_code)

        try:
            rev_decision = evaluate_user_revocation_command(
                actor=principal,
                target_entra_oid=target_oid,
                active_roles_by_oid={
                    oid: frozenset(roles) for oid, roles in active_roles_by_oid.items()
                },
                role_codes_to_revoke=parsed_roles,
                suspend_all_access=eff_suspend,
                reason=req.reason,
                continuity_override_reason=req.continuity_override_reason,
            )
        except StepUpReauthRequiredError as exc:
            enforce_step_up_freshness_or_401(principal)
            raise _raise_structured_http_error(401, "STEP_UP_REAUTH_REQUIRED", str(exc)) from exc
        except AccessRoleSeparationOfDutiesError as exc:
            raise _raise_structured_http_error(403, exc.error_code, str(exc)) from exc
        except PermissionError as exc:
            raise _raise_structured_http_error(403, "USER_ACCESS_GOVERNANCE_FORBIDDEN", str(exc)) from exc
        except LastFinopsAdminLockoutForbiddenError as exc:
            raise _raise_structured_http_error(409, exc.error_code, str(exc)) from exc
        except TwoKeyContinuityConfirmationRequiredError as exc:
            raise _raise_structured_http_error(409, exc.error_code, str(exc)) from exc
        except UserAccessValidationError as exc:
            raise _raise_structured_http_error(422, exc.error_code, str(exc)) from exc

        worm_id, worm_pin_input = await _append_user_access_worm_pin(
            request.app.state,
            principal,
            event_type=WormGovernanceEventType.USER_ACCESS_REVOKED,
            reason_code="USER_ACCESS_REVOKED",
            payload={
                "action": "REVOKE_USER_ACCESS",
                "continuity_override_reason": req.continuity_override_reason or "",
                "disables_quotation_engineer_routing": rev_decision.disables_quotation_engineer_routing,
                "reason": rev_decision.cleaned_reason,
                "revoked_roles": [r.value for r in rev_decision.role_codes_to_revoke],
                "suspend_all_access": rev_decision.suspend_all_access,
                "target_entra_oid": str(target_oid),
            },
        )
        try:
            fence, wal_lsn = await apply_or_void_governance_pin_async(
                _resolve_worm_notary_port(request.app.state),
                worm_pin_input,
                access_repo.revoke_user_access_async(
                    tenant_id=principal.tenant_id,
                    target_entra_oid=target_oid,
                    role_codes_to_revoke=rev_decision.role_codes_to_revoke,
                    suspend_all_access=rev_decision.suspend_all_access,
                    revoked_by_oid=principal.entra_oid,
                    reason=rev_decision.cleaned_reason,
                    revoke_worm_event_id=worm_id,
                ),
            )
        except LastFinopsAdminLockoutForbiddenError as exc:
            raise _raise_structured_http_error(409, exc.error_code, str(exc)) from exc

        body = RevokeUserAccessResponse(
            fence=_serialize_fence_wire(fence),
            routing_roster_disabled=rev_decision.disables_quotation_engineer_routing,
            continuity_health=_serialize_continuity_wire(rev_decision.post_revocation_continuity),
            worm_event_id=str(worm_id),
            committed_wal_lsn=wal_lsn,
        ).model_dump(mode="json")
        return JSONResponse(
            status_code=200,
            headers={
                "traceparent": traceparent,
                "Cache-Control": "no-store",
                SUPPLY_COMMITTED_WAL_LSN_HEADER_NAME: wal_lsn,
            },
            content=body,
        )

    return router


__all__: tuple[str, ...] = ("build_ops_user_access_router",)

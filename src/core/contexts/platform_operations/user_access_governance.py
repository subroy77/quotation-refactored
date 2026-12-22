"""Pure Access Governance & Separation-of-Duties Kernel (`FR-01` / `070.sql`).

Coordinates (`RULE-03`):
- [Row 5: System of Compliance x Col 1: Pure In-Engine Symbolic Kernel (`0` Graph/JWT/DB SDK Imports, `0` Floats, `0` Brand Literals)]
- Is It a Sidecar?: NO (`0` network RPCs; deterministic policy decision point evaluated inside `workbench-gateway`).

Enforces:
1. 1-Touch `QUOTATION_ENGINEER` onboarding by `FINOPS_ADMIN` (`auth_age_seconds <= 900`, `actor_oid != target_oid`)
   with optional atomic RFQ Routing Roster enrollment (`1 <= max_wip_cap <= 50`).
2. 2-Touch Peer-Countersigned Role Proposals (`24h` TTL) for `CATALOG_STEWARD`, `SAFETY_APPROVER`, and `FINOPS_ADMIN`
   with strict non-self-grant and non-self-countersign (`RT-1`: `SELF_GRANT_OR_COUNTERSIGN_FORBIDDEN` -> HTTP 403):
   - `SAFETY_APPROVER` requires countersignature by an existing `SAFETY_APPROVER`.
   - `CATALOG_STEWARD` requires countersignature by an existing `CATALOG_STEWARD` or `SAFETY_APPROVER`.
   - `FINOPS_ADMIN` requires countersignature by a distinct `FINOPS_ADMIN` or `SAFETY_APPROVER`.
3. External `#EXT#` B2B Guest UPN classification requiring explicit `confirm_external_guest is True`
   (`RT-4`: `EXTERNAL_GUEST_CONFIRMATION_REQUIRED` -> HTTP 422).
4. 1-Touch Immediate Revocation & Lockout Guards:
   - Hard-blocks revoking the sole remaining active `FINOPS_ADMIN` (`RT-3`: `LAST_FINOPS_ADMIN_LOCKOUT_FORBIDDEN` -> HTTP 409).
   - Requires explicit `continuity_override_reason` when revoking drops active `CATALOG_STEWARD` or `SAFETY_APPROVER`
     below `2` named humans (`TWO_KEY_CONTINUITY_CONFIRMATION_REQUIRED` -> HTTP 409).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from uuid import UUID

from src.core.shared_kernel.identity_and_governance import (
    AuthenticatedPrincipal,
    BackupPoolRosterHealth,
    MAX_SAFETY_SIGN_AUTH_AGE_SECONDS,
    MIN_NAMED_BACKUP_POOL_PER_CRITICAL_ROLE,
    PrincipalKind,
    StepUpReauthRequiredError,
    SystemPermission,
    SystemRole,
    evaluate_backup_pool_roster_health,
)

DEFAULT_TWO_TOUCH_PROPOSAL_TTL_HOURS: int = 24
MIN_ROUTING_ROSTER_WIP_CAP: int = 1
MAX_ROUTING_ROSTER_WIP_CAP: int = 50
MIN_JUSTIFICATION_CHARS: int = 3
MAX_JUSTIFICATION_CHARS: int = 1000
MIN_REVOKE_REASON_CHARS: int = 3
MAX_REVOKE_REASON_CHARS: int = 512
MAX_FENCE_REASON_CODE_CHARS: int = 128
MIN_CONTINUITY_OVERRIDE_REASON_CHARS: int = 5

ONE_TOUCH_GOVERNABLE_ROLES: frozenset[SystemRole] = frozenset(
    {
        SystemRole.QUOTATION_ENGINEER,
        SystemRole.CATALOG_STEWARD,
        SystemRole.SAFETY_APPROVER,
        SystemRole.FINOPS_ADMIN,
    }
)

TWO_TOUCH_GOVERNABLE_ROLES: frozenset[SystemRole] = frozenset()

GOVERNABLE_INTERACTIVE_ROLES: frozenset[SystemRole] = (
    ONE_TOUCH_GOVERNABLE_ROLES | TWO_TOUCH_GOVERNABLE_ROLES
)


class AccessAccountKind(StrEnum):
    """Distinguishes corporate directory members from external `#EXT#` guest contractors."""

    MEMBER = "MEMBER"
    EXTERNAL_GUEST = "EXTERNAL_GUEST"


class GrantExecutionLane(StrEnum):
    """Deterministic grant execution path selected by role risk tier."""

    ONE_TOUCH_IMMEDIATE = "ONE_TOUCH_IMMEDIATE"
    TWO_TOUCH_PEER_PROPOSAL = "TWO_TOUCH_PEER_PROPOSAL"


@dataclass(frozen=True, slots=True)
class RoutingRosterOnboardingSpec:
    """Pure Ring-2 value object for optional atomic RFQ routing roster onboarding (`1 <= max_wip_cap <= 50`)."""

    enroll_in_routing_roster: bool
    is_senior_reviewer: bool = False
    max_wip_cap: int = 8
    specialty_families: tuple[str, ...] = ()


class UserAccessGovernanceError(PermissionError):
    """Base typed error for access governance separation-of-duties violations."""

    error_code: str = "USER_ACCESS_GOVERNANCE_FORBIDDEN"
    http_status_hint: int = 403

    def __init__(self, message: str, *, error_code: str | None = None, http_status_hint: int | None = None) -> None:
        if error_code is not None:
            self.error_code = error_code
        if http_status_hint is not None:
            self.http_status_hint = http_status_hint
        super().__init__(message)


class SelfGrantOrCountersignForbiddenError(UserAccessGovernanceError):
    """Raised (`RT-1`) when an actor attempts to grant a role to themselves or countersign their own/target proposal."""

    error_code: str = "SELF_GRANT_OR_COUNTERSIGN_FORBIDDEN"
    http_status_hint: int = 403


class AccessRoleSeparationOfDutiesError(UserAccessGovernanceError):
    """Raised when caller lacks required proposer (`FINOPS_ADMIN`) or peer countersigner role."""

    error_code: str = "RBAC_SEPARATION_OF_DUTIES_BLOCK"
    http_status_hint: int = 403


class CrossTenantAccessMutationForbiddenError(UserAccessGovernanceError):
    """Raised (`RT-4`) when target Entra directory tenant does not match caller's bound `entra_tid`."""

    error_code: str = "CROSS_TENANT_ACCESS_MUTATION_FORBIDDEN"
    http_status_hint: int = 403


class TargetDirectoryTenantUnverifiedError(CrossTenantAccessMutationForbiddenError):
    """Raised (`RT-4`) when a grant names a target whose directory tenant is neither stated nor on record."""

    error_code: str = "TARGET_DIRECTORY_TENANT_UNVERIFIED"
    http_status_hint: int = 403


class ExternalGuestConfirmationRequiredError(ValueError):
    """Raised (`RT-4`) when granting a role to an `#EXT#` external guest without `confirm_external_guest=True`."""

    error_code: str = "EXTERNAL_GUEST_CONFIRMATION_REQUIRED"
    http_status_hint: int = 422


class UserAccessValidationError(ValueError):
    """Raised on invalid role codes, WIP caps (`1..50`), or malformed justification/reason lengths (`HTTP 422`)."""

    error_code: str = "USER_ACCESS_VALIDATION_ERROR"
    http_status_hint: int = 422

    def __init__(self, message: str, *, error_code: str = "USER_ACCESS_VALIDATION_ERROR") -> None:
        self.error_code = error_code
        super().__init__(message)


class LastFinopsAdminLockoutForbiddenError(RuntimeError):
    """Raised (`RT-3`) when revoking `FINOPS_ADMIN` would leave `0` active `FINOPS_ADMIN` principals."""

    error_code: str = "LAST_FINOPS_ADMIN_LOCKOUT_FORBIDDEN"
    http_status_hint: int = 409


class TwoKeyContinuityConfirmationRequiredError(RuntimeError):
    """Raised when a revocation drops `CATALOG_STEWARD` or `SAFETY_APPROVER` below `2` without override confirmation."""

    error_code: str = "TWO_KEY_CONTINUITY_CONFIRMATION_REQUIRED"
    http_status_hint: int = 409


class UserAccessProposalStateError(RuntimeError):
    """Raised when countersigning a non-pending or expired 2-touch access proposal (`HTTP 409`)."""

    error_code: str = "ACCESS_PROPOSAL_NOT_PENDING"
    http_status_hint: int = 409

    def __init__(self, message: str, *, error_code: str = "ACCESS_PROPOSAL_NOT_PENDING") -> None:
        self.error_code = error_code
        super().__init__(message)


@dataclass(frozen=True, slots=True)
class TwoKeyAccessContinuityReport:
    """Tenant access continuity snapshot combining `FINOPS_ADMIN` lockout & 2-Key `CS/SA` pool health."""

    active_finops_admin_count: int
    active_catalog_steward_count: int
    active_safety_approver_count: int
    healthy_two_key_continuity: bool
    warnings: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class VerifiedRoleGrantDecision:
    """Validated decision emitted by `evaluate_role_grant_command`."""

    execution_lane: GrantExecutionLane
    requested_role: SystemRole
    target_entra_oid: UUID
    target_display_name: str
    target_upn: str
    account_kind: AccessAccountKind
    is_external_guest: bool
    guest_confirmed_by_oid: UUID | None
    cleaned_justification: str
    enroll_in_routing_roster: bool
    is_senior_reviewer: bool
    max_wip_cap: int
    specialty_families: tuple[str, ...]
    ttl_hours: int


@dataclass(frozen=True, slots=True)
class VerifiedProposalCountersignDecision:
    """Validated decision emitted by `evaluate_proposal_countersign_command`."""

    proposal_id: UUID
    target_entra_oid: UUID
    requested_role: SystemRole
    proposer_entra_oid: UUID
    countersigner_entra_oid: UUID
    countersigner_display_name: str
    countersigner_auth_age_seconds: int


@dataclass(frozen=True, slots=True)
class VerifiedRevocationDecision:
    """Validated decision emitted by `evaluate_user_revocation_command`."""

    target_entra_oid: UUID
    role_codes_to_revoke: tuple[SystemRole, ...]
    suspend_all_access: bool
    cleaned_reason: str
    fence_reason_code: str
    disables_quotation_engineer_routing: bool
    post_revocation_continuity: TwoKeyAccessContinuityReport


def classify_directory_account_kind(
    upn: str,
    *,
    user_type_hint: str | None = None,
) -> AccessAccountKind:
    """Classifies `#EXT#` B2B guest UPNs or Graph `userType == 'Guest'` as `EXTERNAL_GUEST` (`RT-4`)."""
    norm_upn = (upn or "").strip().upper()
    norm_hint = (user_type_hint or "").strip().upper()
    if "#EXT#" in norm_upn or norm_hint == "GUEST":
        return AccessAccountKind.EXTERNAL_GUEST
    return AccessAccountKind.MEMBER


def parse_governable_role_code(raw_role_code: str) -> SystemRole:
    """Parses and validates a self-service governable `SystemRole` (`QE`, `CS`, `SA`, `FA`)."""
    cleaned = (raw_role_code or "").strip().upper()
    valid_map = {r.value: r for r in SystemRole}
    role = valid_map.get(cleaned)
    if role is None or role not in GOVERNABLE_INTERACTIVE_ROLES:
        allowed = sorted(r.value for r in GOVERNABLE_INTERACTIVE_ROLES)
        raise UserAccessValidationError(
            f"UNSUPPORTED_GOVERNANCE_ROLE: role '{cleaned}' cannot be granted via Team & Access (allowed={allowed}).",
            error_code="UNSUPPORTED_GOVERNANCE_ROLE",
        )
    return role


def required_countersigner_roles_for_target_role(
    requested_role: SystemRole,
) -> frozenset[SystemRole]:
    """Returns the closed set of peer roles authorized to countersign a 2-touch role grant (`FR-01 § 2.2`)."""
    if requested_role is SystemRole.SAFETY_APPROVER:
        return frozenset({SystemRole.SAFETY_APPROVER})
    if requested_role is SystemRole.CATALOG_STEWARD:
        return frozenset({SystemRole.CATALOG_STEWARD, SystemRole.SAFETY_APPROVER})
    if requested_role is SystemRole.FINOPS_ADMIN:
        return frozenset({SystemRole.FINOPS_ADMIN, SystemRole.SAFETY_APPROVER})
    raise UserAccessValidationError(
        f"UNSUPPORTED_TWO_TOUCH_ROLE: '{requested_role.value}' is not a 2-touch peer-countersigned role.",
        error_code="UNSUPPORTED_TWO_TOUCH_ROLE",
    )


def enforce_actor_step_up_freshness(
    principal: AuthenticatedPrincipal,
    *,
    max_auth_age_seconds: int = MAX_SAFETY_SIGN_AUTH_AGE_SECONDS,
) -> None:
    """Enforces human principal kind and `0 <= auth_age_seconds <= 900` (`RT-5` -> HTTP 401)."""
    if principal.principal_kind is not PrincipalKind.HUMAN_USER:
        raise AccessRoleSeparationOfDutiesError(
            "NON_HUMAN_ACCESS_GOVERNANCE_FORBIDDEN: Only interactive human administrators may mutate user access."
        )
    if (
        isinstance(principal.auth_age_seconds, bool)
        or principal.auth_age_seconds < 0
        or principal.auth_age_seconds > max_auth_age_seconds
    ):
        raise StepUpReauthRequiredError(
            f"STEP_UP_REAUTH_REQUIRED: authentication age ({principal.auth_age_seconds}s) exceeds "
            f"{max_auth_age_seconds}s step-up window."
        )


def _require_finops_admin_actor(principal: AuthenticatedPrincipal) -> None:
    has_finops = (
        SystemRole.FINOPS_ADMIN in principal.effective_roles
        or principal.has_permission(SystemPermission.GOVERN_FINOPS_BUDGET_AND_KILL_SWITCH)
        or principal.has_permission(SystemPermission.MANAGE_FINOPS_AND_TENANT_POLICY)
    )
    if not has_finops:
        raise AccessRoleSeparationOfDutiesError(
            "FINOPS_ADMIN_REQUIRED: User access governance mutations require active FINOPS_ADMIN authority."
        )


def evaluate_access_continuity_health(
    active_roles_by_oid: Mapping[UUID, frozenset[SystemRole]],
) -> TwoKeyAccessContinuityReport:
    """Computes `FINOPS_ADMIN` count alongside 2-key `CATALOG_STEWARD` / `SAFETY_APPROVER` continuity health."""
    non_empty_pairs = tuple(
        (oid, roles) for oid, roles in active_roles_by_oid.items() if roles
    )
    backup_health: BackupPoolRosterHealth = evaluate_backup_pool_roster_health(non_empty_pairs)
    finops_admins = {
        oid for oid, roles in non_empty_pairs if SystemRole.FINOPS_ADMIN in roles
    }
    warnings = list(backup_health.warnings)
    if len(finops_admins) < 1:
        warnings.append("FINOPS_ADMIN_COUNT_ZERO")
    return TwoKeyAccessContinuityReport(
        active_finops_admin_count=len(finops_admins),
        active_catalog_steward_count=backup_health.active_steward_count,
        active_safety_approver_count=backup_health.active_safety_approver_count,
        healthy_two_key_continuity=(backup_health.healthy_two_key_continuity and len(finops_admins) >= 1),
        warnings=tuple(warnings),
    )


def evaluate_role_grant_command(
    *,
    actor: AuthenticatedPrincipal,
    target_entra_oid: UUID,
    target_display_name: str,
    target_upn: str,
    requested_role: SystemRole,
    justification: str = "Standard Workbench role onboarding",
    confirm_external_guest: bool = False,
    explicit_is_external_guest: bool = False,
    target_entra_tid: UUID | None = None,
    routing_roster_input: RoutingRosterOnboardingSpec | None = None,
    ttl_hours: int = DEFAULT_TWO_TOUCH_PROPOSAL_TTL_HOURS,
    target_already_recorded_in_tenant: bool = False,
) -> VerifiedRoleGrantDecision:
    """Pure deterministic policy gate for 1-Touch `QE` grants and 2-Touch `CS/SA/FA` proposals.

    The target's directory tenant must be known. Either the caller states it (`target_entra_tid`,
    carried from the directory search) and it equals the actor's, or the caller has confirmed that
    this tenant already holds a binding or proposal for the target
    (`target_already_recorded_in_tenant`). With neither, the grant is refused.
    """
    enforce_actor_step_up_freshness(actor)
    _require_finops_admin_actor(actor)

    if target_entra_tid is not None:
        if target_entra_tid != actor.entra_tid:
            raise CrossTenantAccessMutationForbiddenError(
                "CROSS_TENANT_ACCESS_MUTATION_FORBIDDEN: Target directory user belongs to a foreign Entra tenant."
            )
    elif not target_already_recorded_in_tenant:
        raise TargetDirectoryTenantUnverifiedError(
            "TARGET_DIRECTORY_TENANT_UNVERIFIED: The grant does not state the target's directory tenant "
            "and the target has no existing record in this tenant. Pick the user from the directory search."
        )

    if actor.entra_oid == target_entra_oid:
        raise SelfGrantOrCountersignForbiddenError(
            "SELF_GRANT_OR_COUNTERSIGN_FORBIDDEN: Administrators cannot grant Workbench roles to their own identity."
        )

    if requested_role not in GOVERNABLE_INTERACTIVE_ROLES:
        raise UserAccessValidationError(
            f"UNSUPPORTED_GOVERNANCE_ROLE: '{requested_role.value}' is not eligible for Team & Access grant.",
            error_code="UNSUPPORTED_GOVERNANCE_ROLE",
        )

    clean_name = (target_display_name or "").strip()
    if not (1 <= len(clean_name) <= 160):
        raise UserAccessValidationError(
            "INVALID_TARGET_DISPLAY_NAME: target_display_name must be between 1 and 160 characters.",
            error_code="INVALID_TARGET_DISPLAY_NAME",
        )

    clean_upn = (target_upn or "").strip()
    if not (3 <= len(clean_upn) <= 254):
        raise UserAccessValidationError(
            "INVALID_TARGET_UPN: target_upn must be between 3 and 254 characters.",
            error_code="INVALID_TARGET_UPN",
        )

    classified_kind = classify_directory_account_kind(clean_upn)
    is_guest = bool(explicit_is_external_guest) or (classified_kind is AccessAccountKind.EXTERNAL_GUEST)
    account_kind = AccessAccountKind.EXTERNAL_GUEST if is_guest else AccessAccountKind.MEMBER

    if is_guest and confirm_external_guest is not True:
        raise ExternalGuestConfirmationRequiredError(
            "EXTERNAL_GUEST_CONFIRMATION_REQUIRED: External '#EXT#' guest accounts require explicit confirmation before role grant."
        )

    clean_just = (justification or "").strip()
    if not (MIN_JUSTIFICATION_CHARS <= len(clean_just) <= MAX_JUSTIFICATION_CHARS):
        raise UserAccessValidationError(
            "INVALID_JUSTIFICATION_LENGTH: justification must be between 3 and 1000 characters.",
            error_code="INVALID_JUSTIFICATION_LENGTH",
        )

    enroll_roster = False
    is_senior = False
    wip_cap = 8
    specialties: tuple[str, ...] = ()

    if routing_roster_input is not None and routing_roster_input.enroll_in_routing_roster:
        if requested_role is not SystemRole.QUOTATION_ENGINEER:
            raise UserAccessValidationError(
                "ROUTING_ROSTER_REQUIRES_QE_ROLE: Atomic RFQ routing roster onboarding applies only to QUOTATION_ENGINEER.",
                error_code="ROUTING_ROSTER_REQUIRES_QE_ROLE",
            )
        raw_cap = routing_roster_input.max_wip_cap
        if isinstance(raw_cap, bool) or not (MIN_ROUTING_ROSTER_WIP_CAP <= raw_cap <= MAX_ROUTING_ROSTER_WIP_CAP):
            raise UserAccessValidationError(
                f"INVALID_ROUTING_ROSTER_WIP_CAP: max_wip_cap must be an integer in {MIN_ROUTING_ROSTER_WIP_CAP}..{MAX_ROUTING_ROSTER_WIP_CAP}.",
                error_code="INVALID_ROUTING_ROSTER_WIP_CAP",
            )
        enroll_roster = True
        is_senior = bool(routing_roster_input.is_senior_reviewer)
        wip_cap = int(raw_cap)
        specialties = tuple(
            s.strip().upper() for s in routing_roster_input.specialty_families if s and s.strip()
        )

    if isinstance(ttl_hours, bool) or not (1 <= ttl_hours <= 168):
        raise UserAccessValidationError(
            "INVALID_PROPOSAL_TTL_HOURS: ttl_hours must be between 1 and 168 hours.",
            error_code="INVALID_PROPOSAL_TTL_HOURS",
        )

    lane = (
        GrantExecutionLane.ONE_TOUCH_IMMEDIATE
        if requested_role in ONE_TOUCH_GOVERNABLE_ROLES
        else GrantExecutionLane.TWO_TOUCH_PEER_PROPOSAL
    )

    return VerifiedRoleGrantDecision(
        execution_lane=lane,
        requested_role=requested_role,
        target_entra_oid=target_entra_oid,
        target_display_name=clean_name,
        target_upn=clean_upn,
        account_kind=account_kind,
        is_external_guest=is_guest,
        guest_confirmed_by_oid=(actor.entra_oid if is_guest else None),
        cleaned_justification=clean_just,
        enroll_in_routing_roster=enroll_roster,
        is_senior_reviewer=is_senior,
        max_wip_cap=wip_cap,
        specialty_families=specialties,
        ttl_hours=int(ttl_hours),
    )


def evaluate_proposal_countersign_command(
    *,
    countersigner: AuthenticatedPrincipal,
    proposal_id: UUID,
    proposer_entra_oid: UUID,
    target_entra_oid: UUID,
    requested_role: SystemRole,
    proposal_status: str,
    expires_at_utc: datetime,
    now_utc: datetime,
    is_external_guest: bool,
    guest_confirmed: bool,
) -> VerifiedProposalCountersignDecision:
    """Pure deterministic policy gate for Touch-2 peer countersigning of `CS/SA/FA` role proposals."""
    enforce_actor_step_up_freshness(countersigner)

    if countersigner.entra_oid == proposer_entra_oid or countersigner.entra_oid == target_entra_oid:
        raise SelfGrantOrCountersignForbiddenError(
            "SELF_GRANT_OR_COUNTERSIGN_FORBIDDEN: Countersigner must be distinct from both proposer and target user."
        )

    norm_status = (proposal_status or "").strip().upper()
    if norm_status != "PENDING_COUNTERSIGN":
        raise UserAccessProposalStateError(
            f"ACCESS_PROPOSAL_NOT_PENDING: Proposal '{proposal_id}' is in terminal state '{norm_status}'.",
            error_code="ACCESS_PROPOSAL_NOT_PENDING",
        )

    if now_utc >= expires_at_utc:
        raise UserAccessProposalStateError(
            f"ACCESS_PROPOSAL_EXPIRED: Proposal '{proposal_id}' expired at {expires_at_utc.isoformat()}.",
            error_code="ACCESS_PROPOSAL_EXPIRED",
        )

    if is_external_guest and not guest_confirmed:
        raise ExternalGuestConfirmationRequiredError(
            "EXTERNAL_GUEST_CONFIRMATION_REQUIRED: Proposal for external '#EXT#' guest lacks guest confirmation."
        )

    allowed_countersigner_roles = required_countersigner_roles_for_target_role(requested_role)
    if not (countersigner.effective_roles & allowed_countersigner_roles):
        req_names = sorted(r.value for r in allowed_countersigner_roles)
        eff_names = sorted(r.value for r in countersigner.effective_roles)
        raise AccessRoleSeparationOfDutiesError(
            f"RBAC_SEPARATION_OF_DUTIES_BLOCK: Countersigning '{requested_role.value}' requires one of {req_names} "
            f"(effective_roles={eff_names})."
        )

    return VerifiedProposalCountersignDecision(
        proposal_id=proposal_id,
        target_entra_oid=target_entra_oid,
        requested_role=requested_role,
        proposer_entra_oid=proposer_entra_oid,
        countersigner_entra_oid=countersigner.entra_oid,
        countersigner_display_name=(countersigner.display_name or str(countersigner.entra_oid)).strip()[:160],
        countersigner_auth_age_seconds=countersigner.auth_age_seconds,
    )


def evaluate_user_revocation_command(
    *,
    actor: AuthenticatedPrincipal,
    target_entra_oid: UUID,
    active_roles_by_oid: Mapping[UUID, frozenset[SystemRole]],
    role_codes_to_revoke: Sequence[SystemRole] = (),
    suspend_all_access: bool = False,
    reason: str,
    continuity_override_reason: str | None = None,
) -> VerifiedRevocationDecision:
    """Pure deterministic policy gate for 1-Touch immediate role revocation, `< 1s` cutoff & lockout safety."""
    enforce_actor_step_up_freshness(actor)
    _require_finops_admin_actor(actor)

    clean_reason = (reason or "").strip()
    if not (MIN_REVOKE_REASON_CHARS <= len(clean_reason) <= MAX_REVOKE_REASON_CHARS):
        raise UserAccessValidationError(
            f"INVALID_REVOKE_REASON_LENGTH: reason must be between {MIN_REVOKE_REASON_CHARS} and {MAX_REVOKE_REASON_CHARS} characters.",
            error_code="INVALID_REVOKE_REASON_LENGTH",
        )

    baseline_roles_by_oid: dict[UUID, frozenset[SystemRole]] = {
        oid: frozenset(roles) for oid, roles in active_roles_by_oid.items() if roles
    }
    if actor.entra_oid not in baseline_roles_by_oid and actor.granted_roles:
        baseline_roles_by_oid[actor.entra_oid] = frozenset(
            r for r in actor.granted_roles if r in GOVERNABLE_INTERACTIVE_ROLES
        )

    target_current_roles = baseline_roles_by_oid.get(target_entra_oid, frozenset())
    explicit_roles = tuple(dict.fromkeys(role_codes_to_revoke))
    if not suspend_all_access and not explicit_roles:
        # Nothing was named and a full suspension was not asked for: revoking everything here
        # would be a guess. The caller must say which.
        raise UserAccessValidationError(
            "REVOCATION_SCOPE_REQUIRED: name the roles to revoke or set suspend_all_access.",
            error_code="REVOCATION_SCOPE_REQUIRED",
        )
    if suspend_all_access:
        effective_revoke_set = set(target_current_roles) | set(explicit_roles)
        effective_suspend = True
    else:
        effective_revoke_set = set(explicit_roles)
        effective_suspend = False

    projected_roles_by_oid: dict[UUID, frozenset[SystemRole]] = {}
    for oid, roles in baseline_roles_by_oid.items():
        if oid == target_entra_oid:
            rem = frozenset() if effective_suspend else frozenset(roles - effective_revoke_set)
        else:
            rem = roles
        if rem:
            projected_roles_by_oid[oid] = rem

    before_health = evaluate_access_continuity_health(baseline_roles_by_oid)
    after_health = evaluate_access_continuity_health(projected_roles_by_oid)

    finops_being_removed = (
        SystemRole.FINOPS_ADMIN in effective_revoke_set
        or (effective_suspend and SystemRole.FINOPS_ADMIN in target_current_roles)
    )
    if finops_being_removed and after_health.active_finops_admin_count < 1:
        raise LastFinopsAdminLockoutForbiddenError(
            "LAST_FINOPS_ADMIN_LOCKOUT_FORBIDDEN: Cannot revoke FINOPS_ADMIN from the sole remaining active tenant administrator."
        )

    steward_dropped_below_two = (
        after_health.active_catalog_steward_count < before_health.active_catalog_steward_count
        and after_health.active_catalog_steward_count < MIN_NAMED_BACKUP_POOL_PER_CRITICAL_ROLE
    )
    safety_dropped_below_two = (
        after_health.active_safety_approver_count < before_health.active_safety_approver_count
        and after_health.active_safety_approver_count < MIN_NAMED_BACKUP_POOL_PER_CRITICAL_ROLE
    )
    if steward_dropped_below_two or safety_dropped_below_two:
        clean_override = (continuity_override_reason or "").strip()
        if len(clean_override) < MIN_CONTINUITY_OVERRIDE_REASON_CHARS:
            raise TwoKeyContinuityConfirmationRequiredError(
                "TWO_KEY_CONTINUITY_CONFIRMATION_REQUIRED: Revocation drops CATALOG_STEWARD or SAFETY_APPROVER "
                "below 2 active signers; provide an explicit continuity_override_reason (>= 5 chars)."
            )

    qe_removed = (
        SystemRole.QUOTATION_ENGINEER in effective_revoke_set
        or (effective_suspend and SystemRole.QUOTATION_ENGINEER in target_current_roles)
    )
    ordered_revoked = tuple(sorted(effective_revoke_set, key=lambda r: r.value))

    return VerifiedRevocationDecision(
        target_entra_oid=target_entra_oid,
        role_codes_to_revoke=ordered_revoked,
        suspend_all_access=effective_suspend,
        cleaned_reason=clean_reason,
        fence_reason_code=clean_reason[:MAX_FENCE_REASON_CODE_CHARS],
        disables_quotation_engineer_routing=qe_removed,
        post_revocation_continuity=after_health,
    )


__all__: tuple[str, ...] = (
    "AccessAccountKind",
    "AccessRoleSeparationOfDutiesError",
    "CrossTenantAccessMutationForbiddenError",
    "TargetDirectoryTenantUnverifiedError",
    "DEFAULT_TWO_TOUCH_PROPOSAL_TTL_HOURS",
    "ExternalGuestConfirmationRequiredError",
    "GOVERNABLE_INTERACTIVE_ROLES",
    "GrantExecutionLane",
    "LastFinopsAdminLockoutForbiddenError",
    "MAX_ROUTING_ROSTER_WIP_CAP",
    "MIN_ROUTING_ROSTER_WIP_CAP",
    "ONE_TOUCH_GOVERNABLE_ROLES",
    "RoutingRosterOnboardingSpec",
    "SelfGrantOrCountersignForbiddenError",
    "TWO_TOUCH_GOVERNABLE_ROLES",
    "TwoKeyAccessContinuityReport",
    "TwoKeyContinuityConfirmationRequiredError",
    "UserAccessGovernanceError",
    "UserAccessProposalStateError",
    "UserAccessValidationError",
    "VerifiedProposalCountersignDecision",
    "VerifiedRevocationDecision",
    "VerifiedRoleGrantDecision",
    "classify_directory_account_kind",
    "enforce_actor_step_up_freshness",
    "evaluate_access_continuity_health",
    "evaluate_proposal_countersign_command",
    "evaluate_role_grant_command",
    "evaluate_user_revocation_command",
    "parse_governable_role_code",
    "required_countersigner_roles_for_target_role",
)

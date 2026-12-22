"""Ring 3A Driven Ports for Self-Service Corporate Directory Discovery & Tenant User Access Governance (`FR-01` / `070.sql`).

Pure Python 3.12 Protocols and frozen DTOs (`0` external SDKs, `0` `typing.Any`, `0` floats, `0` brand literals).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Protocol, runtime_checkable
from uuid import UUID

from src.core.shared_kernel.identity_and_governance import SystemRole


class DirectoryAccountKind(StrEnum):
    """Distinguishes internal corporate M365 members from external `#EXT#` B2B guest contractors."""

    MEMBER = "MEMBER"
    EXTERNAL_GUEST = "EXTERNAL_GUEST"


class WorkbenchUserOnboardingState(StrEnum):
    """High-level access lifecycle state rendered in `Control Plane -> Operations -> Team & Access`."""

    NOT_ONBOARDED = "NOT_ONBOARDED"
    ACTIVE = "ACTIVE"
    PENDING_TWO_TOUCH = "PENDING_TWO_TOUCH"
    REVOKED = "REVOKED"


class UserAccessProposalStatus(StrEnum):
    """2-Touch peer-countersigned user role proposal lifecycle (`070.sql`)."""

    PENDING_COUNTERSIGN = "PENDING_COUNTERSIGN"
    RATIFIED = "RATIFIED"
    REJECTED = "REJECTED"
    EXPIRED = "EXPIRED"


@dataclass(frozen=True, slots=True)
class CorporateDirectoryUserCandidate:
    """Read-only Microsoft Graph `User.ReadBasic.All` search match scoped to verified `primary_entra_tid`."""

    entra_tid: UUID
    entra_oid: UUID
    display_name: str
    upn: str
    mail: str | None
    # None = not checked: the directory permission in use cannot read the flag.
    account_enabled: bool | None
    account_kind: DirectoryAccountKind


@dataclass(frozen=True, slots=True)
class TenantUserRoleBindingRecord:
    """Persisted `070.sql` `tenant_user_role_bindings` row."""

    tenant_id: UUID
    entra_oid: UUID
    display_name: str
    upn: str
    role_code: SystemRole
    binding_status: str
    grant_origin: str
    is_external_guest: bool
    guest_confirmed_by_oid: UUID | None
    granted_by_oid: UUID
    countersigned_by_oid: UUID | None
    proposal_id: UUID | None
    grant_worm_event_id: UUID | None
    revoke_worm_event_id: UUID | None
    revoked_by_oid: UUID | None
    revoke_reason: str | None
    granted_at_utc: datetime
    revoked_at_utc: datetime | None


@dataclass(frozen=True, slots=True)
class TenantUserAccessProposalRecord:
    """Persisted `070.sql` `tenant_user_access_proposals` row."""

    proposal_id: UUID
    tenant_id: UUID
    target_entra_oid: UUID
    target_display_name: str
    target_upn: str
    is_external_guest: bool
    guest_confirmed: bool
    requested_role_code: SystemRole
    justification: str
    proposer_entra_oid: UUID
    proposer_display_name: str
    proposer_auth_age_seconds: int
    countersigner_entra_oid: UUID | None
    countersigner_display_name: str | None
    countersigner_auth_age_seconds: int | None
    proposal_status: UserAccessProposalStatus
    propose_worm_event_id: UUID | None
    ratify_worm_event_id: UUID | None
    reject_reason: str | None
    created_at_utc: datetime
    expires_at_utc: datetime
    decided_at_utc: datetime | None


@dataclass(frozen=True, slots=True)
class PrincipalRevocationFenceRecord:
    """Persisted `070.sql` `tenant_principal_revocation_fences` sub-second JWT cutoff row."""

    tenant_id: UUID
    entra_oid: UUID
    revoked_tokens_issued_at_or_before_epoch: int
    is_suspended: bool
    revoked_by_oid: UUID
    reason_code: str
    worm_event_id: UUID | None
    updated_at_utc: datetime


@dataclass(frozen=True, slots=True)
class AtomicRoutingRosterOnboardingInput:
    """Optional atomic `tenant_engineer_routing_roster` enrollment bundled with 1-Touch `QUOTATION_ENGINEER` grant."""

    enroll_in_routing_roster: bool
    is_senior_reviewer: bool = False
    max_wip_cap: int = 8
    specialty_families: tuple[str, ...] = ()


MS_GRAPH_DELEGATED_TOKEN_HEADER_NAME: str = "X-Ms-Graph-Delegated-Token"


class DelegatedGraphTokenRequiredError(PermissionError):
    """Raised when a corporate directory search requires a signed-in user's delegated `User.ReadBasic.All` token."""


@runtime_checkable
class CorporateDirectoryDiscoveryPort(Protocol):
    """Driven Port: Read-only Microsoft Graph delegated `User.ReadBasic.All` search (`0` Graph app-only or write permissions)."""

    async def search_enabled_directory_users_async(
        self,
        *,
        tenant_id: UUID,
        expected_entra_tid: UUID,
        query_prefix: str,
        limit: int = 25,
        delegated_graph_access_token: str | None = None,
        expected_actor_oid: UUID | None = None,
    ) -> tuple[CorporateDirectoryUserCandidate, ...]: ...


@runtime_checkable
class TenantUserAccessGovernanceRepositoryPort(Protocol):
    """Driven Port: Authoritative PG16 `FORCE RLS` role bindings, 2-Touch proposals & `< 1s` revocation fences."""

    async def list_active_role_bindings_ro_async(
        self,
        *,
        tenant_id: UUID,
    ) -> tuple[TenantUserRoleBindingRecord, ...]: ...

    async def list_all_role_bindings_ro_async(
        self,
        *,
        tenant_id: UUID,
    ) -> tuple[TenantUserRoleBindingRecord, ...]: ...

    async def resolve_principal_roles_and_cutoff_ro_async(
        self,
        *,
        tenant_id: UUID,
        entra_oid: UUID,
    ) -> tuple[frozenset[SystemRole] | None, PrincipalRevocationFenceRecord | None]: ...

    async def list_access_proposals_ro_async(
        self,
        *,
        tenant_id: UUID,
        status_filter: UserAccessProposalStatus | None = None,
        limit: int = 50,
    ) -> tuple[TenantUserAccessProposalRecord, ...]: ...

    async def get_access_proposal_ro_async(
        self,
        *,
        tenant_id: UUID,
        proposal_id: UUID,
    ) -> TenantUserAccessProposalRecord | None: ...

    async def grant_direct_one_touch_role_async(
        self,
        *,
        tenant_id: UUID,
        entra_tid: UUID,
        target_entra_oid: UUID,
        target_display_name: str,
        target_upn: str,
        is_external_guest: bool,
        guest_confirmed_by_oid: UUID | None,
        role_code: SystemRole,
        granted_by_oid: UUID,
        grant_worm_event_id: UUID,
        routing_roster_input: AtomicRoutingRosterOnboardingInput | None = None,
    ) -> tuple[TenantUserRoleBindingRecord, str]: ...

    async def create_two_touch_access_proposal_async(
        self,
        *,
        tenant_id: UUID,
        target_entra_oid: UUID,
        target_display_name: str,
        target_upn: str,
        is_external_guest: bool,
        guest_confirmed: bool,
        requested_role_code: SystemRole,
        justification: str,
        proposer_entra_oid: UUID,
        proposer_display_name: str,
        proposer_auth_age_seconds: int,
        propose_worm_event_id: UUID,
        ttl_hours: int = 24,
    ) -> tuple[TenantUserAccessProposalRecord, str]: ...

    async def countersign_access_proposal_async(
        self,
        *,
        tenant_id: UUID,
        entra_tid: UUID,
        proposal_id: UUID,
        countersigner_entra_oid: UUID,
        countersigner_display_name: str,
        countersigner_auth_age_seconds: int,
        ratify_worm_event_id: UUID,
    ) -> tuple[TenantUserAccessProposalRecord, TenantUserRoleBindingRecord, str]: ...

    async def revoke_user_access_async(
        self,
        *,
        tenant_id: UUID,
        target_entra_oid: UUID,
        role_codes_to_revoke: tuple[SystemRole, ...],
        suspend_all_access: bool,
        revoked_by_oid: UUID,
        reason: str,
        revoke_worm_event_id: UUID,
    ) -> tuple[PrincipalRevocationFenceRecord, str]: ...

    def invalidate_principal_cache(
        self,
        *,
        tenant_id: UUID | None = None,
        entra_oid: UUID | None = None,
    ) -> None: ...


__all__: tuple[str, ...] = (
    "AtomicRoutingRosterOnboardingInput",
    "CorporateDirectoryDiscoveryPort",
    "CorporateDirectoryUserCandidate",
    "DirectoryAccountKind",
    "PrincipalRevocationFenceRecord",
    "TenantUserAccessGovernanceRepositoryPort",
    "TenantUserAccessProposalRecord",
    "TenantUserRoleBindingRecord",
    "UserAccessProposalStatus",
    "WorkbenchUserOnboardingState",
)

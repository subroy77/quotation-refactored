"""Ring 0 Shared Kernel Identity, RBAC Poset & 3-Lane Safety Governance (`Q-S1P-16` / `Q-SS-24`).

Pure Python stdlib value objects and deterministic governance lane evaluators (`0` OIDC/JWT SDKs,
`0` floats, `0` `Any`, `0` wire mock names, `0` tenant strings).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
import hashlib
from uuid import UUID

from src.core.shared_kernel.primitives import (
    CompositeVersionVector,
    RatifiedConditionalHold,
    ThreeAxisAuthorityVector,
    WalLsn,
)

MAX_SAFETY_SIGN_AUTH_AGE_SECONDS: int = 900
MAX_ADMIN_CONFIG_AUTH_AGE_SECONDS: int = 3600
MAX_ADMIN_CONFIG_AUTH_AGE_CEILING_SECONDS: int = 14400
MIN_NAMED_BACKUP_POOL_PER_CRITICAL_ROLE: int = 2


def resolve_admin_config_max_auth_age_seconds(raw_env: str | None) -> int:
    """Fail-closed Tier-1 admin config step-up window (default 3600s, ceiling 14400s)."""
    if raw_env is None:
        return MAX_ADMIN_CONFIG_AUTH_AGE_SECONDS
    cleaned = raw_env.strip()
    if not cleaned:
        return MAX_ADMIN_CONFIG_AUTH_AGE_SECONDS
    try:
        parsed = int(cleaned)
    except ValueError:
        return MAX_ADMIN_CONFIG_AUTH_AGE_SECONDS
    if parsed <= 0:
        return MAX_ADMIN_CONFIG_AUTH_AGE_SECONDS
    return min(parsed, MAX_ADMIN_CONFIG_AUTH_AGE_CEILING_SECONDS)


class PrincipalKind(StrEnum):
    """Distinguishes interactive human OIDC users, unattended App-Only Sync Daemons, and outbox System Workers."""

    HUMAN_USER = "HUMAN_USER"
    APP_ONLY_DAEMON = "APP_ONLY_DAEMON"
    SYSTEM_WORKER = "SYSTEM_WORKER"


class SystemRole(StrEnum):
    """Orthogonal corporate App Roles issued inside signed OIDC v2.0 `roles[]` claims."""

    QUOTATION_ENGINEER = "QUOTATION_ENGINEER"
    CATALOG_STEWARD = "CATALOG_STEWARD"
    SAFETY_APPROVER = "SAFETY_APPROVER"
    FINOPS_ADMIN = "FINOPS_ADMIN"
    DEMAND_INGEST_DAEMON = "DEMAND_INGEST_DAEMON"
    SUPPLY_SYNC_DAEMON = "SUPPLY_SYNC_DAEMON"
    PLATFORM_DIAGNOSTICS_DEV = "PLATFORM_DIAGNOSTICS_DEV"


SupplyRole = SystemRole


class SystemPermission(StrEnum):
    """Fine-grained domain capabilities mapped via the non-linear `ROLE_PERMISSION_MATRIX`."""

    VIEW_WORKBENCH_AND_INVENTORY = "VIEW_WORKBENCH_AND_INVENTORY"
    AUTHOR_AND_REVIEW_QUOTATIONS = "AUTHOR_AND_REVIEW_QUOTATIONS"
    UPLOAD_SUPPLY_SOURCE = "UPLOAD_SUPPLY_SOURCE"
    DAEMON_INGEST_DEMAND_PACKET = "DAEMON_INGEST_DEMAND_PACKET"
    DAEMON_UPLOAD_SUPPLY_SOURCE = "DAEMON_UPLOAD_SUPPLY_SOURCE"
    INSPECT_WORKFLOW_TRACES = "INSPECT_WORKFLOW_TRACES"
    PREVIEW_AMBIGUOUS_COMMERCIAL_COL = "PREVIEW_AMBIGUOUS_COMMERCIAL_COL"
    RATIFY_STANDARD_TRIAGE_PIN = "RATIFY_STANDARD_TRIAGE_PIN"
    CURATE_GRAMMAR_PREFERENCES_AND_TEMPLATES = "CURATE_GRAMMAR_PREFERENCES_AND_TEMPLATES"
    PURGE_PRE_EPOCH_ARTIFACT = "PURGE_PRE_EPOCH_ARTIFACT"
    RATIFY_STATUTORY_CERT_OR_SAFETY_REVOKE = "RATIFY_STATUTORY_CERT_OR_SAFETY_REVOKE"
    COSIGN_EPOCH_SAFETY_SEAL = "COSIGN_EPOCH_SAFETY_SEAL"
    GOVERN_FINOPS_BUDGET_AND_KILL_SWITCH = "GOVERN_FINOPS_BUDGET_AND_KILL_SWITCH"
    INSPECT_SCHEMA_AND_WORM_AUDIT = "INSPECT_SCHEMA_AND_WORM_AUDIT"
    USE_CATALOG_REFERENCE_AND_MANUAL_SOLVER = "USE_CATALOG_REFERENCE_AND_MANUAL_SOLVER"
    SUBMIT_CATALOG_FEEDBACK_OR_NOMINATION = "SUBMIT_CATALOG_FEEDBACK_OR_NOMINATION"
    CURATE_GRAMMAR_DRG_PREFERENCE_AND_TEMPLATES = "CURATE_GRAMMAR_DRG_PREFERENCE_AND_TEMPLATES"
    PROMOTE_ROUTINE_NON_SAFETY_EPOCH = "PROMOTE_ROUTINE_NON_SAFETY_EPOCH"
    BIND_MODEL_SLOTS_AND_INDIA_RESIDENCY = "BIND_MODEL_SLOTS_AND_INDIA_RESIDENCY"
    MANAGE_FINOPS_AND_TENANT_POLICY = "MANAGE_FINOPS_AND_TENANT_POLICY"
    VIEW_SOURCE_INVENTORY = "VIEW_WORKBENCH_AND_INVENTORY"


SupplyPermission = SystemPermission
SupplyCatalogPermission = SystemPermission


class AuthSchemeKind(StrEnum):
    """Cryptographic OIDC authentication scheme recorded on WORM pins."""

    ENTRA_OIDC_V2 = "ENTRA_OIDC_V2"
    EPHEMERAL_OIDC_RS256 = "EPHEMERAL_OIDC_RS256"


AuthModeKind = AuthSchemeKind


ROLE_PERMISSION_MATRIX: dict[SystemRole, frozenset[SystemPermission]] = {
    SystemRole.QUOTATION_ENGINEER: frozenset(
        {
            SystemPermission.VIEW_WORKBENCH_AND_INVENTORY,
            SystemPermission.AUTHOR_AND_REVIEW_QUOTATIONS,
            SystemPermission.USE_CATALOG_REFERENCE_AND_MANUAL_SOLVER,
            SystemPermission.SUBMIT_CATALOG_FEEDBACK_OR_NOMINATION,
        }
    ),
    SystemRole.CATALOG_STEWARD: frozenset(
        {
            SystemPermission.VIEW_WORKBENCH_AND_INVENTORY,
            SystemPermission.USE_CATALOG_REFERENCE_AND_MANUAL_SOLVER,
            SystemPermission.SUBMIT_CATALOG_FEEDBACK_OR_NOMINATION,
            SystemPermission.UPLOAD_SUPPLY_SOURCE,
            SystemPermission.PREVIEW_AMBIGUOUS_COMMERCIAL_COL,
            SystemPermission.RATIFY_STANDARD_TRIAGE_PIN,
            SystemPermission.CURATE_GRAMMAR_PREFERENCES_AND_TEMPLATES,
            SystemPermission.CURATE_GRAMMAR_DRG_PREFERENCE_AND_TEMPLATES,
            SystemPermission.PROMOTE_ROUTINE_NON_SAFETY_EPOCH,
            SystemPermission.PURGE_PRE_EPOCH_ARTIFACT,
        }
    ),
    SystemRole.SAFETY_APPROVER: frozenset(
        {
            SystemPermission.VIEW_WORKBENCH_AND_INVENTORY,
            SystemPermission.USE_CATALOG_REFERENCE_AND_MANUAL_SOLVER,
            SystemPermission.SUBMIT_CATALOG_FEEDBACK_OR_NOMINATION,
            SystemPermission.RATIFY_STATUTORY_CERT_OR_SAFETY_REVOKE,
            SystemPermission.COSIGN_EPOCH_SAFETY_SEAL,
        }
    ),
    SystemRole.FINOPS_ADMIN: frozenset(
        {
            SystemPermission.VIEW_WORKBENCH_AND_INVENTORY,
            SystemPermission.USE_CATALOG_REFERENCE_AND_MANUAL_SOLVER,
            SystemPermission.PURGE_PRE_EPOCH_ARTIFACT,
            SystemPermission.GOVERN_FINOPS_BUDGET_AND_KILL_SWITCH,
            SystemPermission.MANAGE_FINOPS_AND_TENANT_POLICY,
            SystemPermission.INSPECT_SCHEMA_AND_WORM_AUDIT,
            SystemPermission.BIND_MODEL_SLOTS_AND_INDIA_RESIDENCY,
        }
    ),
    SystemRole.DEMAND_INGEST_DAEMON: frozenset(
        {
            SystemPermission.DAEMON_INGEST_DEMAND_PACKET,
        }
    ),
    SystemRole.SUPPLY_SYNC_DAEMON: frozenset(
        {
            SystemPermission.DAEMON_UPLOAD_SUPPLY_SOURCE,
        }
    ),
    SystemRole.PLATFORM_DIAGNOSTICS_DEV: frozenset(
        {
            SystemPermission.VIEW_WORKBENCH_AND_INVENTORY,
            SystemPermission.INSPECT_SCHEMA_AND_WORM_AUDIT,
            SystemPermission.INSPECT_WORKFLOW_TRACES,
        }
    ),
}

ROLE_PERMISSIONS = ROLE_PERMISSION_MATRIX
ROLE_CATALOG_PERMISSIONS = ROLE_PERMISSION_MATRIX


class PersonaEscalationError(PermissionError):
    """Raised when `X-Active-Role-Filter` requests a role not present in the signed JWT `granted_roles`."""


class StepUpReauthRequiredError(PermissionError):
    """Raised when `auth_age_seconds > 900` on `Lane 2` or `Lane 3` safety signatures (`HTTP 401`)."""


def parse_role_filter_csv(raw_header: str | None) -> frozenset[SystemRole] | None:
    """Parses optional comma-separated `X-Active-Role-Filter` header (`None` or `'ALL'` keeps all granted roles)."""
    if raw_header is None:
        return None
    cleaned = raw_header.strip()
    if not cleaned or cleaned.upper() == "ALL":
        return None
    parsed: set[SystemRole] = set()
    valid_map = {r.value: r for r in SystemRole}
    for token in cleaned.split(","):
        tok_u = token.strip().upper()
        if not tok_u:
            continue
        if tok_u not in valid_map:
            raise PersonaEscalationError(f"Unknown SystemRole '{tok_u}' in X-Active-Role-Filter.")
        parsed.add(valid_map[tok_u])
    if not parsed:
        return None
    return frozenset(parsed)


@dataclass(frozen=True, slots=True, init=False, order=False)
class AuthenticatedPrincipal:
    """Immutable corporate identity verified from an RS256 OIDC v2.0 JWT (`order=False` forbids linear rank)."""

    tenant_id: UUID
    entra_tid: UUID
    entra_oid: UUID
    display_name: str
    upn_snapshot: str
    granted_roles: frozenset[SystemRole]
    effective_roles: frozenset[SystemRole]
    token_uti: str
    auth_scheme: str
    auth_age_seconds: int
    principal_kind: PrincipalKind

    def __init__(
        self,
        tenant_id: UUID,
        entra_tid: UUID,
        entra_oid: UUID,
        display_name: str,
        upn_snapshot: str,
        granted_roles: frozenset[SystemRole],
        effective_roles: frozenset[SystemRole],
        token_uti: str,
        auth_mode: AuthSchemeKind | str | None = None,
        auth_age_seconds: int | None = None,
        *,
        auth_scheme: AuthSchemeKind | str | None = None,
        principal_kind: PrincipalKind = PrincipalKind.HUMAN_USER,
    ) -> None:
        # Required. A missing age used to mean 0, "signed in just now", which passes every
        # step-up check; a caller that does not know the age must not get that for free.
        if auth_age_seconds is None:
            raise ValueError("AUTH_AGE_SECONDS_REQUIRED: pass the real sign-in age of the principal.")
        if isinstance(auth_age_seconds, bool) or auth_age_seconds < 0:
            raise ValueError("auth_age_seconds must be a non-negative integer.")
        if not effective_roles.issubset(granted_roles):
            escalated = sorted(r.value for r in (effective_roles - granted_roles))
            raise PersonaEscalationError(
                f"PERSONA_FILTER_ESCALATION_FORBIDDEN: effective_roles {escalated} not in granted_roles!"
            )
        chosen_scheme = auth_scheme if auth_scheme is not None else auth_mode
        if chosen_scheme is None:
            scheme_str = AuthSchemeKind.ENTRA_OIDC_V2.value
        elif isinstance(chosen_scheme, AuthSchemeKind):
            scheme_str = chosen_scheme.value
        else:
            scheme_str = str(chosen_scheme).strip() or AuthSchemeKind.ENTRA_OIDC_V2.value

        object.__setattr__(self, "tenant_id", tenant_id)
        object.__setattr__(self, "entra_tid", entra_tid)
        object.__setattr__(self, "entra_oid", entra_oid)
        object.__setattr__(self, "display_name", display_name)
        object.__setattr__(self, "upn_snapshot", upn_snapshot)
        object.__setattr__(self, "granted_roles", granted_roles)
        object.__setattr__(self, "effective_roles", effective_roles)
        object.__setattr__(self, "token_uti", token_uti)
        object.__setattr__(self, "auth_scheme", scheme_str)
        object.__setattr__(self, "auth_age_seconds", auth_age_seconds)
        object.__setattr__(self, "principal_kind", principal_kind)

    @property
    def actor_hash8(self) -> str:
        """Zero-PII 8-hex correlation hash of `entra_oid` for Support Reference IDs."""
        return hashlib.sha256(str(self.entra_oid).encode("utf-8")).hexdigest()[:8]

    @property
    def is_app_only_daemon(self) -> bool:
        return self.principal_kind is PrincipalKind.APP_ONLY_DAEMON

    @property
    def is_system_worker(self) -> bool:
        return self.principal_kind is PrincipalKind.SYSTEM_WORKER

    @property
    def auth_mode(self) -> AuthSchemeKind:
        """Backwards-compatible typed view of `auth_scheme`."""
        try:
            return AuthSchemeKind(self.auth_scheme)
        except ValueError:
            return AuthSchemeKind.ENTRA_OIDC_V2

    @property
    def roles(self) -> frozenset[SystemRole]:
        """Active effective roles for the current request (`granted_roles` narrowed by optional Persona Lens)."""
        return self.effective_roles

    @property
    def is_persona_filtered(self) -> bool:
        return self.effective_roles != self.granted_roles

    @property
    def effective_permissions(self) -> frozenset[SystemPermission]:
        perms: set[SystemPermission] = set()
        for role in self.effective_roles:
            perms.update(ROLE_PERMISSION_MATRIX.get(role, frozenset()))
        return frozenset(perms)

    def has_role(self, role: SystemRole) -> bool:
        return role in self.effective_roles

    def has_permission(self, permission: SystemPermission) -> bool:
        return permission in self.effective_permissions

    def narrow_to_persona_lens(
        self,
        requested_roles: frozenset[SystemRole] | None,
    ) -> AuthenticatedPrincipal:
        """Returns a new Principal narrowed strictly to `requested_roles <= granted_roles`."""
        if requested_roles is None:
            return AuthenticatedPrincipal(
                tenant_id=self.tenant_id,
                entra_tid=self.entra_tid,
                entra_oid=self.entra_oid,
                display_name=self.display_name,
                upn_snapshot=self.upn_snapshot,
                granted_roles=self.granted_roles,
                effective_roles=self.granted_roles,
                token_uti=self.token_uti,
                auth_scheme=self.auth_scheme,
                auth_age_seconds=self.auth_age_seconds,
                principal_kind=self.principal_kind,
            )
        if not requested_roles.issubset(self.granted_roles):
            disallowed = sorted(r.value for r in (requested_roles - self.granted_roles))
            raise PersonaEscalationError(
                f"PERSONA_FILTER_ESCALATION_FORBIDDEN: requested {disallowed} not in JWT granted_roles "
                f"{sorted(r.value for r in self.granted_roles)}."
            )
        return AuthenticatedPrincipal(
            tenant_id=self.tenant_id,
            entra_tid=self.entra_tid,
            entra_oid=self.entra_oid,
            display_name=self.display_name,
            upn_snapshot=self.upn_snapshot,
            granted_roles=self.granted_roles,
            effective_roles=requested_roles,
            token_uti=self.token_uti,
            auth_scheme=self.auth_scheme,
            auth_age_seconds=self.auth_age_seconds,
            principal_kind=self.principal_kind,
        )


def parse_trace_xray_allowed_oids(raw_csv: str | None) -> frozenset[UUID]:
    """Fail-closed parser for `TRACE_XRAY_ALLOWED_OIDS`: empty or malformed -> empty frozenset."""
    if not raw_csv or not raw_csv.strip():
        return frozenset()
    parsed: set[UUID] = set()
    for token in raw_csv.split(","):
        cleaned = token.strip()
        if not cleaned:
            continue
        try:
            parsed.add(UUID(cleaned))
        except ValueError:
            # Fail closed on malformed allowlist configuration
            return frozenset()
    return frozenset(parsed)


def can_principal_inspect_workflow_traces(
    principal: AuthenticatedPrincipal,
    allowed_oids: frozenset[UUID],
) -> bool:
    """Dual-Lock check: human `PLATFORM_DIAGNOSTICS_DEV` in `granted_roles` AND `entra_oid in TRACE_XRAY_ALLOWED_OIDS`."""
    if principal.principal_kind is not PrincipalKind.HUMAN_USER:
        return False
    if not allowed_oids:
        return False
    has_granted_trace_perm = any(
        SystemPermission.INSPECT_WORKFLOW_TRACES in ROLE_PERMISSION_MATRIX.get(role, frozenset())
        for role in principal.granted_roles
    )
    if not has_granted_trace_perm:
        return False
    return principal.entra_oid in allowed_oids


class GovernanceLane(StrEnum):
    """3-Lane Safety Governance classification (`Q-SS-24`)."""

    LANE_1_ROUTINE_STEWARD_1KEY = "LANE_1_ROUTINE_STEWARD_1KEY"
    LANE_2_SAFETY_DISTINCT_2KEY = "LANE_2_SAFETY_DISTINCT_2KEY"
    LANE_3_EMERGENCY_SOLO_SAFETY_BRAKE = "LANE_3_EMERGENCY_SOLO_SAFETY_BRAKE"


@dataclass(frozen=True, slots=True)
class ActorSignatureAttestation:
    entra_oid: UUID
    roles: frozenset[SystemRole]
    token_uti: str
    auth_age_seconds: int


@dataclass(frozen=True, slots=True)
class BuildSafetyMutationProfile:
    is_emergency_revocation_or_hotfix: bool
    is_monotone_safety_tightening_only: bool
    leaf_c2_physics_or_cad_changed: bool
    safety_or_escape_drg_changed: bool
    touched_t1_cert_or_t3_normative_pack: bool
    directional_safety_tightening_present: bool
    overrode_red_safety_ticket: bool
    touched_safety_banned_legacy_mapping: bool = False

    @property
    def touches_any_safety_domain(self) -> bool:
        return (
            self.leaf_c2_physics_or_cad_changed
            or self.safety_or_escape_drg_changed
            or self.touched_t1_cert_or_t3_normative_pack
            or self.directional_safety_tightening_present
            or self.overrode_red_safety_ticket
            or self.touched_safety_banned_legacy_mapping
        )


@dataclass(frozen=True, slots=True)
class BackupPoolRosterHealth:
    active_steward_count: int
    active_safety_approver_count: int
    healthy_two_key_continuity: bool
    warnings: tuple[str, ...]


def evaluate_backup_pool_roster_health(
    principals: Sequence[tuple[UUID, frozenset[SystemRole]]],
) -> BackupPoolRosterHealth:
    """Health sensor preventing single-person holiday deadlocks under distinct-OID Lane 2."""
    stewards = {oid for oid, roles in principals if SystemRole.CATALOG_STEWARD in roles}
    safety_approvers = {oid for oid, roles in principals if SystemRole.SAFETY_APPROVER in roles}
    warnings: list[str] = []
    if len(stewards) < MIN_NAMED_BACKUP_POOL_PER_CRITICAL_ROLE:
        warnings.append(f"CATALOG_STEWARD_BACKUP_POOL_BELOW_2:{len(stewards)}")
    if len(safety_approvers) < MIN_NAMED_BACKUP_POOL_PER_CRITICAL_ROLE:
        warnings.append(f"SAFETY_APPROVER_BACKUP_POOL_BELOW_2:{len(safety_approvers)}")
    if len(stewards | safety_approvers) < MIN_NAMED_BACKUP_POOL_PER_CRITICAL_ROLE:
        warnings.append("DISTINCT_TWO_HUMAN_POOL_EXHAUSTED")
    return BackupPoolRosterHealth(
        active_steward_count=len(stewards),
        active_safety_approver_count=len(safety_approvers),
        healthy_two_key_continuity=(len(warnings) == 0),
        warnings=tuple(warnings),
    )


def classify_required_governance_lane(profile: BuildSafetyMutationProfile) -> GovernanceLane:
    """Exhaustively partitions BuildSafetyMutationProfile into Lanes 1, 2, or 3 (fail-closed to Lane 2)."""
    # The solo emergency lane is for changes that only tighten safety. A profile that claims
    # that while also overriding a red safety ticket or touching a safety-banned legacy mapping
    # contradicts itself, so it falls through to the two-key lane.
    contradicts_tightening_only = (
        profile.overrode_red_safety_ticket or profile.touched_safety_banned_legacy_mapping
    )
    if (
        profile.is_emergency_revocation_or_hotfix
        and profile.is_monotone_safety_tightening_only
        and not contradicts_tightening_only
    ):
        return GovernanceLane.LANE_3_EMERGENCY_SOLO_SAFETY_BRAKE
    if not profile.touches_any_safety_domain and not profile.is_emergency_revocation_or_hotfix:
        return GovernanceLane.LANE_1_ROUTINE_STEWARD_1KEY
    return GovernanceLane.LANE_2_SAFETY_DISTINCT_2KEY


def verify_three_lane_promotion_signatures(
    profile: BuildSafetyMutationProfile,
    *,
    proposer: ActorSignatureAttestation | None,
    safety_countersigner: ActorSignatureAttestation | None,
    single_executive_break_glass_enabled: bool = False,
) -> tuple[bool, GovernanceLane, tuple[str, ...]]:
    """Enforces 1-key velocity, 2-key distinct-OID safety separation & `0..900s` auth freshness."""
    lane = classify_required_governance_lane(profile)
    errors: list[str] = []

    if lane == GovernanceLane.LANE_1_ROUTINE_STEWARD_1KEY:
        if proposer is None or SystemRole.CATALOG_STEWARD not in proposer.roles:
            errors.append("LANE1_REQUIRES_CATALOG_STEWARD_SIGNATURE")
        return (len(errors) == 0, lane, tuple(errors))

    if lane == GovernanceLane.LANE_3_EMERGENCY_SOLO_SAFETY_BRAKE:
        if safety_countersigner is None or SystemRole.SAFETY_APPROVER not in safety_countersigner.roles:
            errors.append("LANE3_REQUIRES_SAFETY_APPROVER_SIGNATURE")
        elif not (0 <= safety_countersigner.auth_age_seconds <= MAX_SAFETY_SIGN_AUTH_AGE_SECONDS):
            errors.append("STEP_UP_REAUTH_REQUIRED_FOR_SAFETY_SEAL")
        return (len(errors) == 0, lane, tuple(errors))

    if proposer is None or not ({SystemRole.CATALOG_STEWARD, SystemRole.SAFETY_APPROVER} & proposer.roles):
        errors.append("LANE2_REQUIRES_AUTHORIZED_PROPOSER")
    if safety_countersigner is None or SystemRole.SAFETY_APPROVER not in safety_countersigner.roles:
        errors.append("LANE2_REQUIRES_SAFETY_APPROVER_COUNTERSIGNATURE")
    else:
        if not (0 <= safety_countersigner.auth_age_seconds <= MAX_SAFETY_SIGN_AUTH_AGE_SECONDS):
            errors.append("STEP_UP_REAUTH_REQUIRED_FOR_SAFETY_SEAL")
        if (
            proposer is not None
            and proposer.entra_oid == safety_countersigner.entra_oid
            and not single_executive_break_glass_enabled
        ):
            errors.append("SELF_COUNTERSIGN_FORBIDDEN_REQUIRES_DISTINCT_ENTRA_OID")

    return (len(errors) == 0, lane, tuple(errors))


REQUIRED_STANDARD_ISSUANCE_AUTHORITY = ThreeAxisAuthorityVector(
    tech_rank=1, comm_rank=0, legal_rank=0
)

REQUIRED_SAFETY_ESCALATED_ISSUANCE_AUTHORITY = ThreeAxisAuthorityVector(
    tech_rank=2, comm_rank=0, legal_rank=2
)

REQUIRED_STATUTORY_WAIVER_ISSUANCE_AUTHORITY = ThreeAxisAuthorityVector(
    tech_rank=4, comm_rank=0, legal_rank=4
)


class OverridePrecedenceRank(StrEnum):
    """Strict non-compensatory override poset: T0_SAFETY > HUMAN_LOCKED_OVERRIDE > T1..T5."""

    T0_SAFETY_PHYSICS_INVARIANT = "T0_SAFETY_PHYSICS_INVARIANT"
    HUMAN_LOCKED_OVERRIDE = "HUMAN_LOCKED_OVERRIDE"
    BUYER_AUTHORITY_LATTICE = "BUYER_AUTHORITY_LATTICE"


@dataclass(frozen=True, slots=True)
class StepUpPrincipalAttestation:
    """Verified inbound OIDC RS256 proof replacing retired server-held engineer Ed25519 seeds."""

    tenant_id: UUID
    entra_tid: UUID
    entra_oid: UUID
    auth_scheme: AuthSchemeKind
    token_uti_sha256: str
    auth_age_seconds: int
    effective_roles: tuple[SystemRole, ...]
    revocation_checked_fail_closed: bool


@dataclass(frozen=True, slots=True)
class OidcApprovalGrantBundle:
    """Chiral human-identity attestation consumed by stateless GuardrailNotary at Beat 6."""

    grant_id: str
    quote_case_uuid: UUID
    revision_label: str
    proposer: StepUpPrincipalAttestation
    countersigner: StepUpPrincipalAttestation | None
    effective_authority: ThreeAxisAuthorityVector
    client_view_lsn: WalLsn
    expected_v_live: CompositeVersionVector
    ratified_holds: tuple[RatifiedConditionalHold, ...]
    requires_safety_escalation: bool
    requires_statutory_waiver: bool = False


def project_role_to_authority_vector_v1(
    role: SystemRole,
    *,
    fresh_step_up: bool,
    paired_with_distinct_proposer: bool,
) -> ThreeAxisAuthorityVector:
    """Canonical eta_v1: SystemRole -> (T, C, G) homomorphism (Wall 1: C=0 dormant)."""
    if role is SystemRole.QUOTATION_ENGINEER:
        return ThreeAxisAuthorityVector(tech_rank=1, comm_rank=0, legal_rank=0)
    if role is SystemRole.SAFETY_APPROVER:
        if fresh_step_up and paired_with_distinct_proposer:
            return ThreeAxisAuthorityVector(tech_rank=4, comm_rank=0, legal_rank=4)
        return ThreeAxisAuthorityVector(tech_rank=3, comm_rank=0, legal_rank=2)
    return ThreeAxisAuthorityVector(tech_rank=0, comm_rank=0, legal_rank=0)


def _validate_step_up_attestation(
    attestation: StepUpPrincipalAttestation,
    *,
    actor_label: str,
) -> None:
    if not attestation.revocation_checked_fail_closed:
        raise PermissionError(f"{actor_label}_REVOCATION_CHECK_REQUIRED")
    if (
        isinstance(attestation.auth_age_seconds, bool)
        or attestation.auth_age_seconds < 0
        or attestation.auth_age_seconds > MAX_SAFETY_SIGN_AUTH_AGE_SECONDS
    ):
        raise PermissionError(f"{actor_label}_STEP_UP_EXPIRED")


def compute_effective_authority_vector_v1(
    proposer: StepUpPrincipalAttestation,
    countersigner: StepUpPrincipalAttestation | None,
    *,
    requires_safety_escalation: bool = False,
) -> ThreeAxisAuthorityVector:
    """Component-wise join_least_upper_bound enforcing 2-person CAS & Persona-Lens effective_roles."""
    _validate_step_up_attestation(proposer, actor_label="PROPOSER")
    proposer_has_engineer = SystemRole.QUOTATION_ENGINEER in proposer.effective_roles

    # Every issuance is proposed by a quotation engineer; other roles can only countersign.
    if not proposer_has_engineer:
        raise PermissionError(
            "ESCALATED_ISSUANCE_REQUIRES_QUOTATION_ENGINEER_PROPOSER"
            if requires_safety_escalation
            else "ISSUANCE_REQUIRES_QUOTATION_ENGINEER_PROPOSER"
        )
    if requires_safety_escalation:
        if countersigner is None:
            raise PermissionError("ESCALATED_ISSUANCE_REQUIRES_DISTINCT_SAFETY_APPROVER")

    effective = ThreeAxisAuthorityVector(tech_rank=0, comm_rank=0, legal_rank=0)
    for role in proposer.effective_roles:
        if requires_safety_escalation and role is SystemRole.SAFETY_APPROVER:
            continue
        effective = effective.join_least_upper_bound(
            project_role_to_authority_vector_v1(
                role,
                fresh_step_up=True,
                paired_with_distinct_proposer=False,
            )
        )
    if countersigner is not None:
        if countersigner.entra_oid == proposer.entra_oid:
            raise PermissionError("SELF_COUNTERSIGN_FORBIDDEN_DUAL_KEY_VIOLATION")
        if countersigner.tenant_id != proposer.tenant_id:
            raise PermissionError("CROSS_TENANT_COUNTERSIGN_FORBIDDEN")
        if countersigner.entra_tid != proposer.entra_tid:
            raise PermissionError("CROSS_ENTRA_TENANT_COUNTERSIGN_FORBIDDEN")
        _validate_step_up_attestation(countersigner, actor_label="COUNTERSIGNER")
        if (
            requires_safety_escalation
            and SystemRole.SAFETY_APPROVER not in countersigner.effective_roles
        ):
            raise PermissionError("ESCALATED_ISSUANCE_REQUIRES_SAFETY_APPROVER_COUNTERSIGNER")
        for role in countersigner.effective_roles:
            effective = effective.join_least_upper_bound(
                project_role_to_authority_vector_v1(
                    role,
                    fresh_step_up=True,
                    paired_with_distinct_proposer=proposer_has_engineer,
                )
            )
    return effective


__all__: tuple[str, ...] = (
    "ActorSignatureAttestation",
    "AuthModeKind",
    "AuthSchemeKind",
    "AuthenticatedPrincipal",
    "BackupPoolRosterHealth",
    "BuildSafetyMutationProfile",
    "GovernanceLane",
    "MAX_ADMIN_CONFIG_AUTH_AGE_CEILING_SECONDS",
    "MAX_ADMIN_CONFIG_AUTH_AGE_SECONDS",
    "MAX_SAFETY_SIGN_AUTH_AGE_SECONDS",
    "MIN_NAMED_BACKUP_POOL_PER_CRITICAL_ROLE",
    "OidcApprovalGrantBundle",
    "OverridePrecedenceRank",
    "PersonaEscalationError",
    "PrincipalKind",
    "REQUIRED_SAFETY_ESCALATED_ISSUANCE_AUTHORITY",
    "REQUIRED_STANDARD_ISSUANCE_AUTHORITY",
    "REQUIRED_STATUTORY_WAIVER_ISSUANCE_AUTHORITY",
    "ROLE_CATALOG_PERMISSIONS",
    "ROLE_PERMISSIONS",
    "ROLE_PERMISSION_MATRIX",
    "StepUpPrincipalAttestation",
    "StepUpReauthRequiredError",
    "SupplyCatalogPermission",
    "SupplyPermission",
    "SupplyRole",
    "SystemPermission",
    "SystemRole",
    "can_principal_inspect_workflow_traces",
    "classify_required_governance_lane",
    "compute_effective_authority_vector_v1",
    "evaluate_backup_pool_roster_health",
    "parse_role_filter_csv",
    "parse_trace_xray_allowed_oids",
    "project_role_to_authority_vector_v1",
    "resolve_admin_config_max_auth_age_seconds",
    "verify_three_lane_promotion_signatures",
)

"""PostgreSQL 16 `FORCE RLS` Tenant User Access Governance Repository (`FR-01` / `070.sql`).

Coordinates (`RULE-03`):
- [Row 1: System of Record + Row 5: System of Compliance x Col 1: PostgreSQL 16 FORCE RLS Ledger]
- Is It a Sidecar?: NO (`0` sidecars; executes inside `tenant_scoped_read_tx` / `tenant_scoped_tx` with a 60s
  bounded-TTL principal role & cutoff cache satisfying `INV-EP-01` Cache-Erase Equivalence).

Key Guarantees:
1. Pre-creates `public.users` + `public.user_role_grants` on BOTH 1-Touch (`QE`) grants AND 2-Touch (`CS/SA/FA`)
   countersigns so newly onboarded staff never fail `fk_turb_user` before their first interactive OIDC login.
2. Atomically upserts `public.tenant_engineer_routing_roster` when `AtomicRoutingRosterOnboardingInput.enroll_in_routing_roster`
   is active, and automatically clears `tenant_engineer_routing_roster.is_available = FALSE` when `QE` is revoked (`RT-2`).
3. Serializes revocation checks per tenant via `pg_advisory_xact_lock(88421070, hashtext(tenant_id::text))` to defeat
   concurrent last-`FINOPS_ADMIN` lockout races (`RT-3`) and advances `tenant_principal_revocation_fences` to `NOW()`
   while immediately invalidating the in-process 60s cache (`< 1s` cutoff, `RT-2`).
"""

from __future__ import annotations

from collections import OrderedDict
from collections.abc import Callable
from datetime import datetime, timezone
import threading
import time
from typing import Any
from uuid import NAMESPACE_URL, UUID, uuid5

from src.adapters.driven.db.pg_pool import require_pg_pool, tenant_scoped_read_tx, tenant_scoped_tx
from src.core.contexts.platform_operations.user_access_governance import (
    LastFinopsAdminLockoutForbiddenError,
    SelfGrantOrCountersignForbiddenError,
    UserAccessProposalStateError,
)
from src.core.ports.driven.user_access_governance_ports import (
    AtomicRoutingRosterOnboardingInput,
    PrincipalRevocationFenceRecord,
    TenantUserAccessGovernanceRepositoryPort,
    TenantUserAccessProposalRecord,
    TenantUserRoleBindingRecord,
    UserAccessProposalStatus,
)
from src.core.shared_kernel.identity_and_governance import SystemRole

ACCESS_GOVERNANCE_ADVISORY_LOCK_NS: int = 88421070
DEFAULT_PRINCIPAL_CACHE_TTL_SECONDS: int = 60
DEFAULT_PRINCIPAL_CACHE_MAX_ENTRIES: int = 4096


def _row_to_binding_record(row: tuple[Any, ...]) -> TenantUserRoleBindingRecord:
    return TenantUserRoleBindingRecord(
        tenant_id=UUID(str(row[0])),
        entra_oid=UUID(str(row[1])),
        display_name=str(row[2]),
        upn=str(row[3]),
        role_code=SystemRole(str(row[4])),
        binding_status=str(row[5]),
        grant_origin=str(row[6]),
        is_external_guest=bool(row[7]),
        guest_confirmed_by_oid=UUID(str(row[8])) if row[8] is not None else None,
        granted_by_oid=UUID(str(row[9])),
        countersigned_by_oid=UUID(str(row[10])) if row[10] is not None else None,
        proposal_id=UUID(str(row[11])) if row[11] is not None else None,
        grant_worm_event_id=UUID(str(row[12])) if row[12] is not None else None,
        revoke_worm_event_id=UUID(str(row[13])) if row[13] is not None else None,
        revoked_by_oid=UUID(str(row[14])) if row[14] is not None else None,
        revoke_reason=str(row[15]) if row[15] is not None else None,
        granted_at_utc=row[16],
        revoked_at_utc=row[17],
    )


def _row_to_proposal_record(row: tuple[Any, ...], *, now_utc: datetime) -> TenantUserAccessProposalRecord:
    raw_status = UserAccessProposalStatus(str(row[15]))
    expires_at: datetime = row[19]
    if raw_status is UserAccessProposalStatus.PENDING_COUNTERSIGN and expires_at <= now_utc:
        eff_status = UserAccessProposalStatus.EXPIRED
    else:
        eff_status = raw_status
    return TenantUserAccessProposalRecord(
        proposal_id=UUID(str(row[0])),
        tenant_id=UUID(str(row[1])),
        target_entra_oid=UUID(str(row[2])),
        target_display_name=str(row[3]),
        target_upn=str(row[4]),
        is_external_guest=bool(row[5]),
        guest_confirmed=bool(row[6]),
        requested_role_code=SystemRole(str(row[7])),
        justification=str(row[8]),
        proposer_entra_oid=UUID(str(row[9])),
        proposer_display_name=str(row[10]),
        proposer_auth_age_seconds=int(row[11]),
        countersigner_entra_oid=UUID(str(row[12])) if row[12] is not None else None,
        countersigner_display_name=str(row[13]) if row[13] is not None else None,
        countersigner_auth_age_seconds=int(row[14]) if row[14] is not None else None,
        proposal_status=eff_status,
        propose_worm_event_id=UUID(str(row[16])) if row[16] is not None else None,
        ratify_worm_event_id=UUID(str(row[17])) if row[17] is not None else None,
        reject_reason=str(row[18]) if row[18] is not None else None,
        created_at_utc=row[20],
        expires_at_utc=expires_at,
        decided_at_utc=row[21],
    )


class PostgresUserAccessGovernanceRepositoryAdapter(TenantUserAccessGovernanceRepositoryPort):
    """PostgreSQL 16 `FORCE RLS` implementation of `TenantUserAccessGovernanceRepositoryPort` (`070.sql`)."""

    def __init__(
        self,
        db_handle: object,
        *,
        cache_ttl_seconds: int = DEFAULT_PRINCIPAL_CACHE_TTL_SECONDS,
        max_cache_entries: int = DEFAULT_PRINCIPAL_CACHE_MAX_ENTRIES,
        clock_fn: Callable[[], float] = time.monotonic,
    ) -> None:
        self._db_handle = require_pg_pool(
            db_handle, owner="PostgresUserAccessGovernanceRepositoryAdapter"
        )
        self._cache_ttl_seconds = max(0, min(300, int(cache_ttl_seconds)))
        self._max_cache_entries = max(16, int(max_cache_entries))
        self._clock_fn = clock_fn
        self._cache_lock = threading.RLock()
        self._principal_cache: OrderedDict[
            tuple[UUID, UUID],
            tuple[float, frozenset[SystemRole] | None, PrincipalRevocationFenceRecord | None],
        ] = OrderedDict()
        # Bumped on every invalidation. A result read from the database before an invalidation
        # is not stored after it.
        self._cache_generation = 0

    def invalidate_principal_cache(
        self,
        *,
        tenant_id: UUID | None = None,
        entra_oid: UUID | None = None,
    ) -> None:
        with self._cache_lock:
            self._cache_generation += 1
            if tenant_id is None and entra_oid is None:
                self._principal_cache.clear()
                return
            if tenant_id is not None and entra_oid is not None:
                self._principal_cache.pop((tenant_id, entra_oid), None)
                return
            keys_to_drop = [
                key
                for key in self._principal_cache
                if (tenant_id is None or key[0] == tenant_id)
                and (entra_oid is None or key[1] == entra_oid)
            ]
            for key in keys_to_drop:
                self._principal_cache.pop(key, None)

    def clear_cache(self) -> None:
        """Cache-Erase Equivalence hook (`INV-EP-01`)."""
        self.invalidate_principal_cache()

    def _read_cached_principal_state(
        self,
        tenant_id: UUID,
        entra_oid: UUID,
    ) -> tuple[bool, frozenset[SystemRole] | None, PrincipalRevocationFenceRecord | None]:
        if self._cache_ttl_seconds <= 0:
            return (False, None, None)
        now_mono = self._clock_fn()
        with self._cache_lock:
            entry = self._principal_cache.get((tenant_id, entra_oid))
            if entry is None:
                return (False, None, None)
            expires_at, roles_val, fence_val = entry
            if expires_at <= now_mono:
                self._principal_cache.pop((tenant_id, entra_oid), None)
                return (False, None, None)
            self._principal_cache.move_to_end((tenant_id, entra_oid))
            return (True, roles_val, fence_val)

    def _store_cached_principal_state(
        self,
        tenant_id: UUID,
        entra_oid: UUID,
        roles_val: frozenset[SystemRole] | None,
        fence_val: PrincipalRevocationFenceRecord | None,
        *,
        read_generation: int | None = None,
    ) -> None:
        if self._cache_ttl_seconds <= 0:
            return
        expires_at = self._clock_fn() + self._cache_ttl_seconds
        with self._cache_lock:
            if read_generation is not None and read_generation != self._cache_generation:
                return
            self._principal_cache[(tenant_id, entra_oid)] = (expires_at, roles_val, fence_val)
            self._principal_cache.move_to_end((tenant_id, entra_oid))
            while len(self._principal_cache) > self._max_cache_entries:
                self._principal_cache.popitem(last=False)

    @staticmethod
    async def _upsert_user_and_role_mirror_in_cur(
        cur: Any,
        *,
        tenant_id: UUID,
        entra_tid: UUID,
        target_entra_oid: UUID,
        target_display_name: str,
        target_upn: str,
        role_code: SystemRole,
    ) -> None:
        await cur.execute(
            """
            INSERT INTO public.users (
                tenant_id, entra_oid, entra_tid, display_name_snapshot, upn_snapshot, is_active, last_seen_at_utc
            )
            VALUES (%s, %s, %s, %s, %s, TRUE, NOW())
            ON CONFLICT (tenant_id, entra_oid) DO UPDATE
            SET display_name_snapshot = EXCLUDED.display_name_snapshot,
                upn_snapshot          = EXCLUDED.upn_snapshot,
                is_active             = TRUE,
                last_seen_at_utc      = NOW()
            """,
            (
                str(tenant_id),
                str(target_entra_oid),
                str(entra_tid),
                target_display_name.strip()[:160],
                target_upn.strip()[:254],
            ),
        )
        grant_uuid = uuid5(
            NAMESPACE_URL,
            f"role-grant:{tenant_id}:{target_entra_oid}:{role_code.value}",
        )
        await cur.execute(
            """
            INSERT INTO public.user_role_grants (
                grant_id, tenant_id, entra_oid, role_code, granted_source, synced_at_utc
            )
            VALUES (%s, %s, %s, %s, 'WORKBENCH_ACCESS_GOVERNANCE', NOW())
            ON CONFLICT (tenant_id, entra_oid, role_code) DO UPDATE
            SET granted_source = EXCLUDED.granted_source,
                synced_at_utc  = NOW()
            """,
            (
                str(grant_uuid),
                str(tenant_id),
                str(target_entra_oid),
                role_code.value,
            ),
        )

    async def _read_wal_lsn_after_commit_async(self, tenant_id: UUID) -> str:
        """Current WAL position, read in its own transaction once the write has committed.

        Read inside the writing transaction, the position is before that transaction's commit
        record, so a reader fenced on it could still miss the change.
        """
        async with tenant_scoped_read_tx(self._db_handle, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute("SELECT pg_catalog.pg_current_wal_lsn()::text")
                lsn_row = await cur.fetchone()
        return str(lsn_row[0]).strip().upper() if (lsn_row and lsn_row[0]) else "0/0"

    async def list_active_role_bindings_ro_async(
        self,
        *,
        tenant_id: UUID,
    ) -> tuple[TenantUserRoleBindingRecord, ...]:
        async with tenant_scoped_read_tx(self._db_handle, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT b.tenant_id, b.entra_oid, u.display_name_snapshot, u.upn_snapshot,
                           b.role_code, b.binding_status, b.grant_origin, b.is_external_guest,
                           b.guest_confirmed_by_oid, b.granted_by_oid, b.countersigned_by_oid,
                           b.proposal_id, b.grant_worm_event_id, b.revoke_worm_event_id,
                           b.revoked_by_oid, b.revoke_reason, b.granted_at_utc, b.revoked_at_utc
                      FROM public.tenant_user_role_bindings AS b
                      JOIN public.users AS u
                        ON u.tenant_id = b.tenant_id
                       AND u.entra_oid = b.entra_oid
                     WHERE b.tenant_id = %s
                       AND b.binding_status = 'ACTIVE'
                     ORDER BY u.display_name_snapshot ASC, b.role_code ASC
                    """,
                    (str(tenant_id),),
                )
                rows = await cur.fetchall()
        return tuple(_row_to_binding_record(r) for r in rows)

    async def list_all_role_bindings_ro_async(
        self,
        *,
        tenant_id: UUID,
    ) -> tuple[TenantUserRoleBindingRecord, ...]:
        async with tenant_scoped_read_tx(self._db_handle, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT b.tenant_id, b.entra_oid, u.display_name_snapshot, u.upn_snapshot,
                           b.role_code, b.binding_status, b.grant_origin, b.is_external_guest,
                           b.guest_confirmed_by_oid, b.granted_by_oid, b.countersigned_by_oid,
                           b.proposal_id, b.grant_worm_event_id, b.revoke_worm_event_id,
                           b.revoked_by_oid, b.revoke_reason, b.granted_at_utc, b.revoked_at_utc
                      FROM public.tenant_user_role_bindings AS b
                      JOIN public.users AS u
                        ON u.tenant_id = b.tenant_id
                       AND u.entra_oid = b.entra_oid
                     WHERE b.tenant_id = %s
                     ORDER BY u.display_name_snapshot ASC, b.role_code ASC
                    """,
                    (str(tenant_id),),
                )
                rows = await cur.fetchall()
        return tuple(_row_to_binding_record(r) for r in rows)

    async def resolve_principal_roles_and_cutoff_ro_async(
        self,
        *,
        tenant_id: UUID,
        entra_oid: UUID,
    ) -> tuple[frozenset[SystemRole] | None, PrincipalRevocationFenceRecord | None]:
        hit, cached_roles, cached_fence = self._read_cached_principal_state(tenant_id, entra_oid)
        if hit and await self._cached_fence_is_current_async(tenant_id, entra_oid, cached_fence):
            return (cached_roles, cached_fence)
        with self._cache_lock:
            read_generation = self._cache_generation

        async with tenant_scoped_read_tx(self._db_handle, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT FLOOR(EXTRACT(EPOCH FROM revoked_tokens_issued_at_or_before))::bigint,
                           is_suspended,
                           revoked_by_oid,
                           reason_code,
                           worm_event_id,
                           updated_at_utc
                      FROM public.tenant_principal_revocation_fences
                     WHERE tenant_id = %s
                       AND entra_oid = %s
                     LIMIT 1
                    """,
                    (str(tenant_id), str(entra_oid)),
                )
                fence_row = await cur.fetchone()

                await cur.execute(
                    """
                    SELECT role_code, binding_status
                      FROM public.tenant_user_role_bindings
                     WHERE tenant_id = %s
                       AND entra_oid = %s
                    """,
                    (str(tenant_id), str(entra_oid)),
                )
                binding_rows = await cur.fetchall()

        fence: PrincipalRevocationFenceRecord | None = None
        if fence_row is not None:
            fence = PrincipalRevocationFenceRecord(
                tenant_id=tenant_id,
                entra_oid=entra_oid,
                revoked_tokens_issued_at_or_before_epoch=int(fence_row[0]),
                is_suspended=bool(fence_row[1]),
                revoked_by_oid=UUID(str(fence_row[2])),
                reason_code=str(fence_row[3]),
                worm_event_id=UUID(str(fence_row[4])) if fence_row[4] is not None else None,
                updated_at_utc=fence_row[5],
            )

        valid_map = {r.value: r for r in SystemRole}
        if not binding_rows and fence is None:
            resolved_roles: frozenset[SystemRole] | None = None
        else:
            active_roles = {
                valid_map[str(r[0])]
                for r in binding_rows
                if str(r[1]).upper() == "ACTIVE" and str(r[0]) in valid_map
            }
            resolved_roles = frozenset(active_roles)

        self._store_cached_principal_state(
            tenant_id, entra_oid, resolved_roles, fence, read_generation=read_generation
        )
        return (resolved_roles, fence)

    async def _cached_fence_is_current_async(
        self,
        tenant_id: UUID,
        entra_oid: UUID,
        cached_fence: PrincipalRevocationFenceRecord | None,
    ) -> bool:
        """True when the revocation fence in the database is the one the cache entry was built from.

        Every revoke or suspend rewrites the fence row, on whichever replica ran it. Reading its
        timestamp on each cache hit (one primary-key lookup) makes a revocation take effect on
        the next request everywhere, instead of after this process's cache entry expires.
        """
        async with tenant_scoped_read_tx(self._db_handle, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT updated_at_utc
                      FROM public.tenant_principal_revocation_fences
                     WHERE tenant_id = %s
                       AND entra_oid = %s
                     LIMIT 1
                    """,
                    (str(tenant_id), str(entra_oid)),
                )
                row = await cur.fetchone()
        if row is None:
            return cached_fence is None
        return cached_fence is not None and cached_fence.updated_at_utc == row[0]

    async def list_access_proposals_ro_async(
        self,
        *,
        tenant_id: UUID,
        status_filter: UserAccessProposalStatus | None = None,
        limit: int = 50,
    ) -> tuple[TenantUserAccessProposalRecord, ...]:
        clamped_limit = max(1, min(200, int(limit)))
        now_utc = datetime.now(timezone.utc)
        async with tenant_scoped_read_tx(self._db_handle, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT proposal_id, tenant_id, target_entra_oid, target_display_name, target_upn,
                           is_external_guest, guest_confirmed, requested_role_code, justification,
                           proposer_entra_oid, proposer_display_name, proposer_auth_age_seconds,
                           countersigner_entra_oid, countersigner_display_name, countersigner_auth_age_seconds,
                           proposal_status, propose_worm_event_id, ratify_worm_event_id, reject_reason,
                           expires_at_utc, created_at_utc, decided_at_utc
                      FROM public.tenant_user_access_proposals
                     WHERE tenant_id = %s
                     ORDER BY created_at_utc DESC
                     LIMIT %s
                    """,
                    (str(tenant_id), clamped_limit),
                )
                rows = await cur.fetchall()
        mapped = tuple(_row_to_proposal_record(r, now_utc=now_utc) for r in rows)
        if status_filter is not None:
            mapped = tuple(p for p in mapped if p.proposal_status is status_filter)
        return mapped

    async def get_access_proposal_ro_async(
        self,
        *,
        tenant_id: UUID,
        proposal_id: UUID,
    ) -> TenantUserAccessProposalRecord | None:
        now_utc = datetime.now(timezone.utc)
        async with tenant_scoped_read_tx(self._db_handle, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT proposal_id, tenant_id, target_entra_oid, target_display_name, target_upn,
                           is_external_guest, guest_confirmed, requested_role_code, justification,
                           proposer_entra_oid, proposer_display_name, proposer_auth_age_seconds,
                           countersigner_entra_oid, countersigner_display_name, countersigner_auth_age_seconds,
                           proposal_status, propose_worm_event_id, ratify_worm_event_id, reject_reason,
                           expires_at_utc, created_at_utc, decided_at_utc
                      FROM public.tenant_user_access_proposals
                     WHERE tenant_id = %s
                       AND proposal_id = %s
                     LIMIT 1
                    """,
                    (str(tenant_id), str(proposal_id)),
                )
                row = await cur.fetchone()
        if row is None:
            return None
        return _row_to_proposal_record(row, now_utc=now_utc)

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
    ) -> tuple[TenantUserRoleBindingRecord, str]:
        if granted_by_oid == target_entra_oid:
            raise SelfGrantOrCountersignForbiddenError(
                "SELF_GRANT_OR_COUNTERSIGN_FORBIDDEN: granted_by_oid cannot equal target_entra_oid."
            )
        eff_guest_confirmer = guest_confirmed_by_oid if is_external_guest else None
        eff_origin = (
            "WORKBENCH_1TOUCH_QE"
            if role_code is SystemRole.QUOTATION_ENGINEER
            else "WORKBENCH_GOVERNANCE"
        )

        async with tenant_scoped_tx(self._db_handle, tenant_id) as conn:
            async with conn.cursor() as cur:
                await self._upsert_user_and_role_mirror_in_cur(
                    cur,
                    tenant_id=tenant_id,
                    entra_tid=entra_tid,
                    target_entra_oid=target_entra_oid,
                    target_display_name=target_display_name,
                    target_upn=target_upn,
                    role_code=role_code,
                )
                await cur.execute(
                    """
                    INSERT INTO public.tenant_user_role_bindings (
                        tenant_id, entra_oid, role_code, binding_status, grant_origin,
                        is_external_guest, guest_confirmed_by_oid, granted_by_oid,
                        countersigned_by_oid, proposal_id, grant_worm_event_id,
                        revoke_worm_event_id, revoked_by_oid, revoke_reason,
                        granted_at_utc, revoked_at_utc, committed_wal_lsn
                    )
                    VALUES (
                        %s, %s, %s, 'ACTIVE', %s,
                        %s, %s, %s,
                        NULL, NULL, %s,
                        NULL, NULL, NULL,
                        NOW(), NULL, pg_current_wal_lsn()
                    )
                    ON CONFLICT (tenant_id, entra_oid, role_code) DO UPDATE
                    SET binding_status         = 'ACTIVE',
                        grant_origin           = EXCLUDED.grant_origin,
                        is_external_guest      = EXCLUDED.is_external_guest,
                        guest_confirmed_by_oid = EXCLUDED.guest_confirmed_by_oid,
                        granted_by_oid         = EXCLUDED.granted_by_oid,
                        countersigned_by_oid   = NULL,
                        proposal_id            = NULL,
                        grant_worm_event_id    = EXCLUDED.grant_worm_event_id,
                        revoke_worm_event_id   = NULL,
                        revoked_by_oid         = NULL,
                        revoke_reason          = NULL,
                        granted_at_utc         = NOW(),
                        revoked_at_utc         = NULL,
                        committed_wal_lsn      = pg_current_wal_lsn()
                    RETURNING granted_at_utc
                    """,
                    (
                        str(tenant_id),
                        str(target_entra_oid),
                        role_code.value,
                        eff_origin,
                        bool(is_external_guest),
                        str(eff_guest_confirmer) if eff_guest_confirmer is not None else None,
                        str(granted_by_oid),
                        str(grant_worm_event_id),
                    ),
                )
                granted_row = await cur.fetchone()
                granted_at = granted_row[0] if granted_row else datetime.now(timezone.utc)

                await cur.execute(
                    """
                    UPDATE public.tenant_user_access_proposals
                       SET proposal_status   = 'EXPIRED',
                           decided_at_utc    = NOW(),
                           committed_wal_lsn = pg_current_wal_lsn()
                     WHERE tenant_id           = %s
                       AND target_entra_oid    = %s
                       AND requested_role_code = %s
                       AND proposal_status     = 'PENDING_COUNTERSIGN'
                    """,
                    (str(tenant_id), str(target_entra_oid), role_code.value),
                )

                await cur.execute(
                    """
                    UPDATE public.tenant_principal_revocation_fences
                       SET is_suspended = FALSE,
                           updated_at_utc = NOW(),
                           committed_wal_lsn = pg_current_wal_lsn()
                     WHERE tenant_id = %s
                       AND entra_oid = %s
                       AND is_suspended = TRUE
                    """,
                    (str(tenant_id), str(target_entra_oid)),
                )

                if routing_roster_input is not None and routing_roster_input.enroll_in_routing_roster:
                    tier = "SENIOR" if routing_roster_input.is_senior_reviewer else "STANDARD"
                    wip_cap = max(1, min(50, int(routing_roster_input.max_wip_cap)))
                    specs = [
                        s.strip().upper()
                        for s in routing_roster_input.specialty_families
                        if s and s.strip()
                    ]
                    await cur.execute(
                        """
                        INSERT INTO public.tenant_engineer_routing_roster (
                            tenant_id, entra_oid, display_name, seniority_tier,
                            specialty_families, max_wip_override, is_available, updated_at_utc
                        )
                        VALUES (%s, %s, %s, %s, %s, %s, TRUE, NOW())
                        ON CONFLICT (tenant_id, entra_oid) DO UPDATE
                        SET display_name       = EXCLUDED.display_name,
                            seniority_tier     = EXCLUDED.seniority_tier,
                            specialty_families = EXCLUDED.specialty_families,
                            max_wip_override   = EXCLUDED.max_wip_override,
                            is_available       = TRUE,
                            updated_at_utc     = NOW()
                        """,
                        (
                            str(tenant_id),
                            str(target_entra_oid),
                            target_display_name.strip()[:160],
                            tier,
                            specs,
                            wip_cap,
                        ),
                    )

        # Read after the transaction above has committed, so the position covers its commit record.
        wal_lsn = await self._read_wal_lsn_after_commit_async(tenant_id)

        self.invalidate_principal_cache(tenant_id=tenant_id, entra_oid=target_entra_oid)
        return (
            TenantUserRoleBindingRecord(
                tenant_id=tenant_id,
                entra_oid=target_entra_oid,
                display_name=target_display_name.strip()[:160],
                upn=target_upn.strip()[:254],
                role_code=role_code,
                binding_status="ACTIVE",
                grant_origin=eff_origin,
                is_external_guest=bool(is_external_guest),
                guest_confirmed_by_oid=eff_guest_confirmer,
                granted_by_oid=granted_by_oid,
                countersigned_by_oid=None,
                proposal_id=None,
                grant_worm_event_id=grant_worm_event_id,
                revoke_worm_event_id=None,
                revoked_by_oid=None,
                revoke_reason=None,
                granted_at_utc=granted_at,
                revoked_at_utc=None,
            ),
            wal_lsn,
        )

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
    ) -> tuple[TenantUserAccessProposalRecord, str]:
        if proposer_entra_oid == target_entra_oid:
            raise SelfGrantOrCountersignForbiddenError(
                "SELF_GRANT_OR_COUNTERSIGN_FORBIDDEN: proposer_entra_oid cannot equal target_entra_oid."
            )
        clamped_ttl = max(1, min(168, int(ttl_hours)))
        now_utc = datetime.now(timezone.utc)
        async with tenant_scoped_tx(self._db_handle, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    INSERT INTO public.tenant_user_access_proposals (
                        tenant_id, target_entra_oid, target_display_name, target_upn,
                        is_external_guest, guest_confirmed, requested_role_code, justification,
                        proposer_entra_oid, proposer_display_name, proposer_auth_age_seconds,
                        proposal_status, propose_worm_event_id, expires_at_utc, committed_wal_lsn
                    )
                    VALUES (
                        %s, %s, %s, %s,
                        %s, %s, %s, %s,
                        %s, %s, %s,
                        'PENDING_COUNTERSIGN', %s, NOW() + make_interval(hours => %s), pg_current_wal_lsn()
                    )
                    RETURNING proposal_id, tenant_id, target_entra_oid, target_display_name, target_upn,
                              is_external_guest, guest_confirmed, requested_role_code, justification,
                              proposer_entra_oid, proposer_display_name, proposer_auth_age_seconds,
                              countersigner_entra_oid, countersigner_display_name, countersigner_auth_age_seconds,
                              proposal_status, propose_worm_event_id, ratify_worm_event_id, reject_reason,
                              expires_at_utc, created_at_utc, decided_at_utc
                    """,
                    (
                        str(tenant_id),
                        str(target_entra_oid),
                        target_display_name.strip()[:160],
                        target_upn.strip()[:254],
                        bool(is_external_guest),
                        bool(guest_confirmed),
                        requested_role_code.value,
                        justification.strip()[:1000],
                        str(proposer_entra_oid),
                        proposer_display_name.strip()[:160],
                        int(proposer_auth_age_seconds),
                        str(propose_worm_event_id),
                        clamped_ttl,
                    ),
                )
                row = await cur.fetchone()

        # Read after the transaction above has committed, so the position covers its commit record.
        wal_lsn = await self._read_wal_lsn_after_commit_async(tenant_id)

        assert row is not None
        return (_row_to_proposal_record(row, now_utc=now_utc), wal_lsn)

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
    ) -> tuple[TenantUserAccessProposalRecord, TenantUserRoleBindingRecord, str]:
        now_utc = datetime.now(timezone.utc)
        async with tenant_scoped_tx(self._db_handle, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT proposal_id, tenant_id, target_entra_oid, target_display_name, target_upn,
                           is_external_guest, guest_confirmed, requested_role_code, justification,
                           proposer_entra_oid, proposer_display_name, proposer_auth_age_seconds,
                           countersigner_entra_oid, countersigner_display_name, countersigner_auth_age_seconds,
                           proposal_status, propose_worm_event_id, ratify_worm_event_id, reject_reason,
                           expires_at_utc, created_at_utc, decided_at_utc
                      FROM public.tenant_user_access_proposals
                     WHERE tenant_id = %s
                       AND proposal_id = %s
                     FOR UPDATE
                    """,
                    (str(tenant_id), str(proposal_id)),
                )
                locked_row = await cur.fetchone()
                if locked_row is None:
                    raise KeyError(f"Access proposal '{proposal_id}' not found.")

                existing = _row_to_proposal_record(locked_row, now_utc=now_utc)
                if (
                    countersigner_entra_oid == existing.proposer_entra_oid
                    or countersigner_entra_oid == existing.target_entra_oid
                ):
                    raise SelfGrantOrCountersignForbiddenError(
                        "SELF_GRANT_OR_COUNTERSIGN_FORBIDDEN: Countersigner must differ from proposer and target."
                    )
                if existing.proposal_status is UserAccessProposalStatus.EXPIRED:
                    raise UserAccessProposalStateError(
                        f"ACCESS_PROPOSAL_EXPIRED: Proposal '{proposal_id}' has expired.",
                        error_code="ACCESS_PROPOSAL_EXPIRED",
                    )
                if existing.proposal_status is not UserAccessProposalStatus.PENDING_COUNTERSIGN:
                    raise UserAccessProposalStateError(
                        f"ACCESS_PROPOSAL_NOT_PENDING: Proposal '{proposal_id}' is '{existing.proposal_status.value}'.",
                        error_code="ACCESS_PROPOSAL_NOT_PENDING",
                    )

                # Seam H-2 Guard: Pre-create `public.users` + `public.user_role_grants` BEFORE `tenant_user_role_bindings`
                await self._upsert_user_and_role_mirror_in_cur(
                    cur,
                    tenant_id=tenant_id,
                    entra_tid=entra_tid,
                    target_entra_oid=existing.target_entra_oid,
                    target_display_name=existing.target_display_name,
                    target_upn=existing.target_upn,
                    role_code=existing.requested_role_code,
                )

                await cur.execute(
                    """
                    UPDATE public.tenant_user_access_proposals
                       SET countersigner_entra_oid        = %s,
                           countersigner_display_name     = %s,
                           countersigner_auth_age_seconds = %s,
                           proposal_status                = 'RATIFIED',
                           ratify_worm_event_id           = %s,
                           decided_at_utc                 = NOW(),
                           committed_wal_lsn              = pg_current_wal_lsn()
                     WHERE tenant_id = %s
                       AND proposal_id = %s
                    RETURNING proposal_id, tenant_id, target_entra_oid, target_display_name, target_upn,
                              is_external_guest, guest_confirmed, requested_role_code, justification,
                              proposer_entra_oid, proposer_display_name, proposer_auth_age_seconds,
                              countersigner_entra_oid, countersigner_display_name, countersigner_auth_age_seconds,
                              proposal_status, propose_worm_event_id, ratify_worm_event_id, reject_reason,
                              expires_at_utc, created_at_utc, decided_at_utc
                    """,
                    (
                        str(countersigner_entra_oid),
                        countersigner_display_name.strip()[:160],
                        int(countersigner_auth_age_seconds),
                        str(ratify_worm_event_id),
                        str(tenant_id),
                        str(proposal_id),
                    ),
                )
                updated_prop_row = await cur.fetchone()
                assert updated_prop_row is not None
                ratified_prop = _row_to_proposal_record(updated_prop_row, now_utc=now_utc)

                guest_confirmer = existing.proposer_entra_oid if existing.is_external_guest else None
                await cur.execute(
                    """
                    INSERT INTO public.tenant_user_role_bindings (
                        tenant_id, entra_oid, role_code, binding_status, grant_origin,
                        is_external_guest, guest_confirmed_by_oid, granted_by_oid,
                        countersigned_by_oid, proposal_id, grant_worm_event_id,
                        revoke_worm_event_id, revoked_by_oid, revoke_reason,
                        granted_at_utc, revoked_at_utc, committed_wal_lsn
                    )
                    VALUES (
                        %s, %s, %s, 'ACTIVE', 'WORKBENCH_2TOUCH_PEER',
                        %s, %s, %s,
                        %s, %s, %s,
                        NULL, NULL, NULL,
                        NOW(), NULL, pg_current_wal_lsn()
                    )
                    ON CONFLICT (tenant_id, entra_oid, role_code) DO UPDATE
                    SET binding_status         = 'ACTIVE',
                        grant_origin           = 'WORKBENCH_2TOUCH_PEER',
                        is_external_guest      = EXCLUDED.is_external_guest,
                        guest_confirmed_by_oid = EXCLUDED.guest_confirmed_by_oid,
                        granted_by_oid         = EXCLUDED.granted_by_oid,
                        countersigned_by_oid   = EXCLUDED.countersigned_by_oid,
                        proposal_id            = EXCLUDED.proposal_id,
                        grant_worm_event_id    = EXCLUDED.grant_worm_event_id,
                        revoke_worm_event_id   = NULL,
                        revoked_by_oid         = NULL,
                        revoke_reason          = NULL,
                        granted_at_utc         = NOW(),
                        revoked_at_utc         = NULL,
                        committed_wal_lsn      = pg_current_wal_lsn()
                    RETURNING granted_at_utc
                    """,
                    (
                        str(tenant_id),
                        str(existing.target_entra_oid),
                        existing.requested_role_code.value,
                        bool(existing.is_external_guest),
                        str(guest_confirmer) if guest_confirmer is not None else None,
                        str(existing.proposer_entra_oid),
                        str(countersigner_entra_oid),
                        str(proposal_id),
                        str(ratify_worm_event_id),
                    ),
                )
                granted_row = await cur.fetchone()
                granted_at = granted_row[0] if granted_row else now_utc

                await cur.execute(
                    """
                    UPDATE public.tenant_principal_revocation_fences
                       SET is_suspended = FALSE,
                           updated_at_utc = NOW(),
                           committed_wal_lsn = pg_current_wal_lsn()
                     WHERE tenant_id = %s
                       AND entra_oid = %s
                       AND is_suspended = TRUE
                    """,
                    (str(tenant_id), str(existing.target_entra_oid)),
                )

        # Read after the transaction above has committed, so the position covers its commit record.
        wal_lsn = await self._read_wal_lsn_after_commit_async(tenant_id)

        self.invalidate_principal_cache(tenant_id=tenant_id, entra_oid=existing.target_entra_oid)
        binding_rec = TenantUserRoleBindingRecord(
            tenant_id=tenant_id,
            entra_oid=existing.target_entra_oid,
            display_name=existing.target_display_name,
            upn=existing.target_upn,
            role_code=existing.requested_role_code,
            binding_status="ACTIVE",
            grant_origin="WORKBENCH_2TOUCH_PEER",
            is_external_guest=existing.is_external_guest,
            guest_confirmed_by_oid=guest_confirmer,
            granted_by_oid=existing.proposer_entra_oid,
            countersigned_by_oid=countersigner_entra_oid,
            proposal_id=proposal_id,
            grant_worm_event_id=ratify_worm_event_id,
            revoke_worm_event_id=None,
            revoked_by_oid=None,
            revoke_reason=None,
            granted_at_utc=granted_at,
            revoked_at_utc=None,
        )
        return (ratified_prop, binding_rec, wal_lsn)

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
    ) -> tuple[PrincipalRevocationFenceRecord, str]:
        clean_reason = reason.strip()[:512]
        fence_reason = clean_reason[:128]
        role_values = [r.value for r in role_codes_to_revoke]

        async with tenant_scoped_tx(self._db_handle, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    "SELECT pg_advisory_xact_lock(%s, hashtext(%s))",
                    (ACCESS_GOVERNANCE_ADVISORY_LOCK_NS, str(tenant_id)),
                )
                await cur.execute(
                    """
                    SELECT COUNT(DISTINCT entra_oid)
                      FROM public.tenant_user_role_bindings
                     WHERE tenant_id = %s
                       AND binding_status = 'ACTIVE'
                       AND role_code = 'FINOPS_ADMIN'
                    """,
                    (str(tenant_id),),
                )
                before_fa_row = await cur.fetchone()
                before_fa_count = int(before_fa_row[0]) if before_fa_row else 0

                if suspend_all_access or not role_values:
                    await cur.execute(
                        """
                        UPDATE public.tenant_user_role_bindings
                           SET binding_status       = 'REVOKED',
                               revoke_worm_event_id = %s,
                               revoked_by_oid       = %s,
                               revoke_reason        = %s,
                               revoked_at_utc       = NOW(),
                               committed_wal_lsn    = pg_current_wal_lsn()
                         WHERE tenant_id = %s
                           AND entra_oid = %s
                           AND binding_status = 'ACTIVE'
                        RETURNING role_code
                        """,
                        (
                            str(revoke_worm_event_id),
                            str(revoked_by_oid),
                            clean_reason,
                            str(tenant_id),
                            str(target_entra_oid),
                        ),
                    )
                else:
                    await cur.execute(
                        """
                        UPDATE public.tenant_user_role_bindings
                           SET binding_status       = 'REVOKED',
                               revoke_worm_event_id = %s,
                               revoked_by_oid       = %s,
                               revoke_reason        = %s,
                               revoked_at_utc       = NOW(),
                               committed_wal_lsn    = pg_current_wal_lsn()
                         WHERE tenant_id = %s
                           AND entra_oid = %s
                           AND binding_status = 'ACTIVE'
                           AND role_code = ANY(%s)
                        RETURNING role_code
                        """,
                        (
                            str(revoke_worm_event_id),
                            str(revoked_by_oid),
                            clean_reason,
                            str(tenant_id),
                            str(target_entra_oid),
                            role_values,
                        ),
                    )
                revoked_rows = await cur.fetchall()
                actually_revoked_codes = {str(r[0]) for r in revoked_rows}

                if before_fa_count >= 1 and "FINOPS_ADMIN" in actually_revoked_codes:
                    await cur.execute(
                        """
                        SELECT COUNT(DISTINCT entra_oid)
                          FROM public.tenant_user_role_bindings
                         WHERE tenant_id = %s
                           AND binding_status = 'ACTIVE'
                           AND role_code = 'FINOPS_ADMIN'
                        """,
                        (str(tenant_id),),
                    )
                    after_fa_row = await cur.fetchone()
                    after_fa_count = int(after_fa_row[0]) if after_fa_row else 0
                    if after_fa_count < 1:
                        raise LastFinopsAdminLockoutForbiddenError(
                            "LAST_FINOPS_ADMIN_LOCKOUT_FORBIDDEN: Transaction aborted to prevent zero active FINOPS_ADMIN lockout."
                        )

                await cur.execute(
                    """
                    SELECT COUNT(*)
                      FROM public.tenant_user_role_bindings
                     WHERE tenant_id = %s
                       AND entra_oid = %s
                       AND binding_status = 'ACTIVE'
                    """,
                    (str(tenant_id), str(target_entra_oid)),
                )
                rem_row = await cur.fetchone()
                remaining_active_count = int(rem_row[0]) if rem_row else 0
                eff_suspended = bool(suspend_all_access) or (
                    bool(actually_revoked_codes) and remaining_active_count == 0
                )

                await cur.execute(
                    """
                    INSERT INTO public.tenant_principal_revocation_fences (
                        tenant_id, entra_oid, revoked_tokens_issued_at_or_before,
                        is_suspended, revoked_by_oid, reason_code, worm_event_id,
                        updated_at_utc, committed_wal_lsn
                    )
                    VALUES (
                        %s, %s, NOW(),
                        %s, %s, %s, %s,
                        NOW(), pg_current_wal_lsn()
                    )
                    ON CONFLICT (tenant_id, entra_oid) DO UPDATE
                    SET revoked_tokens_issued_at_or_before = NOW(),
                        is_suspended                       = EXCLUDED.is_suspended,
                        revoked_by_oid                     = EXCLUDED.revoked_by_oid,
                        reason_code                        = EXCLUDED.reason_code,
                        worm_event_id                      = EXCLUDED.worm_event_id,
                        updated_at_utc                     = NOW(),
                        committed_wal_lsn                  = pg_current_wal_lsn()
                    RETURNING FLOOR(EXTRACT(EPOCH FROM revoked_tokens_issued_at_or_before))::bigint,
                              updated_at_utc
                    """,
                    (
                        str(tenant_id),
                        str(target_entra_oid),
                        eff_suspended,
                        str(revoked_by_oid),
                        fence_reason,
                        str(revoke_worm_event_id),
                    ),
                )
                fence_ret = await cur.fetchone()
                cutoff_epoch = int(fence_ret[0]) if fence_ret else int(time.time())
                updated_at = fence_ret[1] if fence_ret else datetime.now(timezone.utc)

                if (
                    eff_suspended
                    or SystemRole.QUOTATION_ENGINEER in role_codes_to_revoke
                    or "QUOTATION_ENGINEER" in actually_revoked_codes
                ):
                    await cur.execute(
                        """
                        UPDATE public.tenant_engineer_routing_roster
                           SET is_available   = FALSE,
                               updated_at_utc = NOW()
                         WHERE tenant_id = %s
                           AND entra_oid = %s
                        """,
                        (str(tenant_id), str(target_entra_oid)),
                    )

                if eff_suspended:
                    await cur.execute(
                        """
                        DELETE FROM public.user_role_grants
                         WHERE tenant_id = %s
                           AND entra_oid = %s
                        """,
                        (str(tenant_id), str(target_entra_oid)),
                    )
                    await cur.execute(
                        """
                        UPDATE public.users
                           SET is_active        = FALSE,
                               last_seen_at_utc = NOW()
                         WHERE tenant_id = %s
                           AND entra_oid = %s
                        """,
                        (str(tenant_id), str(target_entra_oid)),
                    )
                elif actually_revoked_codes:
                    await cur.execute(
                        """
                        DELETE FROM public.user_role_grants
                         WHERE tenant_id = %s
                           AND entra_oid = %s
                           AND role_code = ANY(%s)
                        """,
                        (str(tenant_id), str(target_entra_oid), sorted(actually_revoked_codes)),
                    )

        # Read after the transaction above has committed, so the position covers its commit record.
        wal_lsn = await self._read_wal_lsn_after_commit_async(tenant_id)

        self.invalidate_principal_cache(tenant_id=tenant_id, entra_oid=target_entra_oid)
        return (
            PrincipalRevocationFenceRecord(
                tenant_id=tenant_id,
                entra_oid=target_entra_oid,
                revoked_tokens_issued_at_or_before_epoch=cutoff_epoch,
                is_suspended=eff_suspended,
                revoked_by_oid=revoked_by_oid,
                reason_code=fence_reason,
                worm_event_id=revoke_worm_event_id,
                updated_at_utc=updated_at,
            ),
            wal_lsn,
        )


__all__: tuple[str, ...] = (
    "ACCESS_GOVERNANCE_ADVISORY_LOCK_NS",
    "DEFAULT_PRINCIPAL_CACHE_MAX_ENTRIES",
    "DEFAULT_PRINCIPAL_CACHE_TTL_SECONDS",
    "PostgresUserAccessGovernanceRepositoryAdapter",
)

"""Single-Mode PostgreSQL Readiness, Migration-Posture & Principal Audit-Mirror Adapter (`src/adapters/driven/security/pg_principal_and_posture_adapter.py`).

Coordinates (`RULE-03`):
- [Row 5: System of Compliance & Security x Col 1: PostgreSQL 16 RLS & Posture Adapter]
- Is It a Sidecar?: NO (executes database readiness probes, applied-migration checksum audits, and corporate principal audit mirroring).
"""

from __future__ import annotations

from dataclasses import asdict
import logging
from typing import Any
from uuid import NAMESPACE_URL, uuid5

from src.adapters.driven.db.migrate import fetch_applied_migrations_async
from src.adapters.driven.db.pg_pool import require_pg_pool, role_scoped_read_tx, tenant_scoped_tx
from src.adapters.driven.observability.finops_retail_calibrator import (
    probe_live_pg_runtime_security_posture,
)
from src.core.shared_kernel.identity_and_governance import (
    AuthenticatedPrincipal,
    PrincipalKind,
    SystemRole,
)

_LOGGER = logging.getLogger(__name__)

INTERACTIVE_MIRRORED_USER_ROLES: frozenset[SystemRole] = frozenset(
    {
        SystemRole.QUOTATION_ENGINEER,
        SystemRole.CATALOG_STEWARD,
        SystemRole.SAFETY_APPROVER,
        SystemRole.FINOPS_ADMIN,
        SystemRole.PLATFORM_DIAGNOSTICS_DEV,
    }
)


async def probe_database_readiness(db_handle: Any) -> str:
    """Probes PostgreSQL / PgBouncer pool readiness for `/api/v1/healthz`."""
    if not db_handle:
        return "UNCONFIGURED"
    try:
        pool = require_pg_pool(db_handle, owner="probe_database_readiness")
        async with role_scoped_read_tx(pool) as conn:
            async with conn.cursor() as cur:
                await cur.execute("SELECT 1")
                row = await cur.fetchone()
                return "CONNECTED_OK" if (row and row[0] == 1) else "DEGRADED"
    except Exception as exc:
        _LOGGER.warning("Database readiness probe failed (%s)", type(exc).__name__)
        return "UNREACHABLE"


async def fetch_migrations_and_security_posture(
    db_handle: Any,
) -> tuple[str, list[dict[str, Any]], bool, dict[str, Any]]:
    """Loads migration checksums and PG16 `NOBYPASSRLS` + `pgaudit` posture for `/api/v1/admin/migrations`."""
    pg_status = await probe_database_readiness(db_handle)
    receipts = await fetch_applied_migrations_async(db_handle)
    all_verified = all(r.disk_sha256_matches for r in receipts)
    if not db_handle:
        security_posture: dict[str, Any] = {
            "mode": "UNCONFIGURED",
            "passed": False,
            "unforced_rls_table_count": -1,
        }
    else:
        security_posture = await probe_live_pg_runtime_security_posture(db_handle)
    return pg_status, [asdict(r) for r in receipts], all_verified, security_posture


async def sync_principal_audit_mirror(
    db_handle: Any,
    principal: AuthenticatedPrincipal,
) -> None:
    """Idempotently mirrors human `(tenant_id, entra_oid)` and interactive `granted_roles` into PG16 under RLS."""
    if not db_handle or principal.principal_kind is not PrincipalKind.HUMAN_USER:
        return
    granted_source = "ENTRA_APP_ROLE_JWT"
    mirrored_roles = tuple(
        sorted(
            (r for r in principal.granted_roles if r in INTERACTIVE_MIRRORED_USER_ROLES),
            key=lambda r: r.value,
        )
    )
    async with tenant_scoped_tx(db_handle, principal.tenant_id) as conn:
        async with conn.cursor() as cur:
            await cur.execute("SELECT to_regclass('public.users') IS NOT NULL")
            exists_row = await cur.fetchone()
            if not exists_row or not exists_row[0]:
                return
            # Access governance is the authority on revocation. A suspended principal is not
            # mirrored at all, and a role whose binding was revoked is not re-created from the token.
            governance_blocked_roles: set[str] = set()
            await cur.execute(
                """
                SELECT to_regclass('public.tenant_principal_revocation_fences') IS NOT NULL,
                       to_regclass('public.tenant_user_role_bindings') IS NOT NULL
                """
            )
            gov_row = await cur.fetchone()
            if gov_row and gov_row[0]:
                await cur.execute(
                    """
                    SELECT is_suspended
                      FROM public.tenant_principal_revocation_fences
                     WHERE tenant_id = %s AND entra_oid = %s
                    """,
                    (str(principal.tenant_id), str(principal.entra_oid)),
                )
                fence_row = await cur.fetchone()
                if fence_row and bool(fence_row[0]):
                    return
            if gov_row and gov_row[1]:
                await cur.execute(
                    """
                    SELECT role_code
                      FROM public.tenant_user_role_bindings
                     WHERE tenant_id = %s AND entra_oid = %s AND binding_status <> 'ACTIVE'
                    """,
                    (str(principal.tenant_id), str(principal.entra_oid)),
                )
                governance_blocked_roles = {str(r[0]) for r in await cur.fetchall()}
            mirrored_roles = tuple(r for r in mirrored_roles if r.value not in governance_blocked_roles)
            await cur.execute(
                """
                INSERT INTO users (tenant_id, entra_oid, entra_tid, display_name_snapshot, upn_snapshot, last_seen_at_utc)
                VALUES (%s, %s, %s, %s, %s, NOW())
                ON CONFLICT (tenant_id, entra_oid) DO UPDATE
                SET display_name_snapshot = EXCLUDED.display_name_snapshot,
                    upn_snapshot          = EXCLUDED.upn_snapshot,
                    last_seen_at_utc      = NOW()
                """,
                (
                    str(principal.tenant_id),
                    str(principal.entra_oid),
                    str(principal.entra_tid),
                    principal.display_name,
                    principal.upn_snapshot,
                ),
            )
            # Token-sourced rows follow the token: a role no longer mirrored is removed. Rows granted
            # through access governance are left alone.
            await cur.execute(
                """
                DELETE FROM user_role_grants
                 WHERE tenant_id = %s
                   AND entra_oid = %s
                   AND granted_source = %s
                   AND NOT (role_code = ANY(%s))
                """,
                (
                    str(principal.tenant_id),
                    str(principal.entra_oid),
                    granted_source,
                    [r.value for r in mirrored_roles],
                ),
            )
            for role in mirrored_roles:
                grant_uuid = uuid5(
                    NAMESPACE_URL,
                    f"role-grant:{principal.tenant_id}:{principal.entra_oid}:{role.value}",
                )
                await cur.execute(
                    """
                    INSERT INTO user_role_grants (grant_id, tenant_id, entra_oid, role_code, granted_source, synced_at_utc)
                    VALUES (%s, %s, %s, %s, %s, NOW())
                    ON CONFLICT (tenant_id, entra_oid, role_code) DO UPDATE
                    SET granted_source = CASE
                            WHEN user_role_grants.granted_source = 'WORKBENCH_ACCESS_GOVERNANCE'
                            THEN user_role_grants.granted_source
                            ELSE EXCLUDED.granted_source
                        END,
                        synced_at_utc  = NOW()
                    """,
                    (
                        str(grant_uuid),
                        str(principal.tenant_id),
                        str(principal.entra_oid),
                        role.value,
                        granted_source,
                    ),
                )

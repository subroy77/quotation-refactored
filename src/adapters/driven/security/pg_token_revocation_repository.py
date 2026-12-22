"""PostgreSQL 16 Server-Side JWT Revocation Denylist & Tenant Advisory Lock Adapters (`058.sql`).

Coordinates (`RULE-03`):
- [Row 5: System of Compliance + Row 3: System of State & Flow x Col 1: Native PostgreSQL 16 RLS Table + `pg_advisory_xact_lock`]
- Is It a Sidecar?: NO (`0` Redis/broker sidecars; executes inside `tenant_scoped_tx` over `:6432` transaction pool).
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any
from uuid import UUID

from src.adapters.driven.db.pg_pool import require_pg_pool, tenant_scoped_read_tx, tenant_scoped_tx
from src.core.ports.driven.unit_of_work_and_security_ports import (
    TenantAdvisoryLockPort,
    TokenRevocationRepositoryPort,
)

PG_REVOCATION_PURGE_MIN_BATCH: int = 1
PG_REVOCATION_PURGE_MAX_BATCH: int = 50_000


class PostgresTokenRevocationRepositoryAdapter(TokenRevocationRepositoryPort):
    """Pure PostgreSQL 16 `auth_revoked_jwt_tokens` denylist adapter (`0` `pg_pool is None` branches)."""

    def __init__(self, pool: Any) -> None:
        self._pool = require_pg_pool(pool, owner="PostgresTokenRevocationRepositoryAdapter")

    async def revoke_token_uti(
        self,
        *,
        tenant_id: UUID,
        token_uti: str,
        revoked_by_oid: UUID,
        expires_at_epoch_seconds: int,
        reason_code: str = "USER_SIGN_OUT",
    ) -> None:
        _ = reason_code
        norm_uti = token_uti.strip()
        if not norm_uti:
            raise ValueError("token_uti must be non-empty.")
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    INSERT INTO auth_revoked_jwt_tokens (
                        token_jti_or_uti, tenant_id, revoked_by_oid, expires_at_utc
                    )
                    VALUES (%s, %s, %s, to_timestamp(%s))
                    ON CONFLICT (token_jti_or_uti) DO NOTHING
                    """,
                    (
                        norm_uti,
                        str(tenant_id),
                        str(revoked_by_oid),
                        int(expires_at_epoch_seconds),
                    ),
                )

    async def is_token_uti_revoked(
        self,
        *,
        tenant_id: UUID,
        token_uti: str,
    ) -> bool:
        norm_uti = token_uti.strip()
        if not norm_uti:
            return False
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT 1
                      FROM auth_revoked_jwt_tokens
                     WHERE tenant_id = %s
                       AND token_jti_or_uti = %s
                       AND expires_at_utc > NOW()
                     LIMIT 1
                    """,
                    (str(tenant_id), norm_uti),
                )
                row = await cur.fetchone()
                return row is not None

    async def purge_expired_revocations(
        self,
        *,
        now_epoch_seconds: int,
        tenant_id: UUID | None = None,
        batch_limit: int = 5000,
    ) -> int:
        eff_limit = max(
            PG_REVOCATION_PURGE_MIN_BATCH,
            min(PG_REVOCATION_PURGE_MAX_BATCH, int(batch_limit)),
        )
        if tenant_id is None:
            async with self._pool.connection() as conn:
                async with conn.transaction():
                    await conn.execute("SET LOCAL ROLE quotation_app_runtime")
                    await conn.execute("SET LOCAL statement_timeout = '5000ms'")
                    await conn.execute("SET LOCAL lock_timeout = '3000ms'")
                    async with conn.cursor() as cur:
                        await cur.execute(
                            "SELECT public.purge_expired_auth_revoked_jwt_tokens_bounded(to_timestamp(%s), %s)",
                            (int(now_epoch_seconds), eff_limit),
                        )
                        row = await cur.fetchone()
                        return int(row[0]) if row and row[0] is not None else 0
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    DELETE FROM auth_revoked_jwt_tokens
                     WHERE ctid IN (
                               SELECT ctid
                                 FROM auth_revoked_jwt_tokens
                                WHERE tenant_id = %s
                                  AND expires_at_utc <= to_timestamp(%s)
                                ORDER BY expires_at_utc
                                LIMIT %s
                                  FOR UPDATE SKIP LOCKED
                           )
                       AND tenant_id = %s
                       AND expires_at_utc <= to_timestamp(%s)
                    RETURNING token_jti_or_uti
                    """,
                    (
                        str(tenant_id),
                        int(now_epoch_seconds),
                        eff_limit,
                        str(tenant_id),
                        int(now_epoch_seconds),
                    ),
                )
                rows = await cur.fetchall()
                return len(rows)


class PostgresTenantAdvisoryLockAdapter(TenantAdvisoryLockPort):
    """Pure PostgreSQL 16 tenant-scoped transactional advisory lock (`pg_advisory_xact_lock` / `pg_try_advisory_xact_lock`)."""

    def __init__(self, pool: Any) -> None:
        self._pool = require_pg_pool(pool, owner="PostgresTenantAdvisoryLockAdapter")

    @asynccontextmanager
    async def acquire_tenant_advisory_lock(
        self,
        tenant_id: UUID,
        *,
        namespace: str,
        resource_key: str,
    ) -> AsyncIterator[None]:
        ns_scoped = f"{tenant_id}:{namespace.strip()}"
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute("SET LOCAL lock_timeout = '5000ms'")
                await cur.execute(
                    "SELECT pg_advisory_xact_lock(hashtext(%s), hashtext(%s))",
                    (ns_scoped, resource_key.strip()),
                )
                yield

    async def try_acquire_tenant_advisory_lock_in_cur(
        self,
        cur: Any,
        *,
        tenant_id: UUID,
        namespace: str,
        resource_key: str,
    ) -> bool:
        ns_scoped = f"{tenant_id}:{namespace.strip()}"
        await cur.execute(
            "SELECT pg_try_advisory_xact_lock(hashtext(%s), hashtext(%s))",
            (ns_scoped, resource_key.strip()),
        )
        row = await cur.fetchone()
        return bool(row and row[0])


__all__ = [
    "PostgresTenantAdvisoryLockAdapter",
    "PostgresTokenRevocationRepositoryAdapter",
]

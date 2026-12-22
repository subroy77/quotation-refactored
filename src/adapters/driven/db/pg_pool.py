"""PgBouncer Transaction-Pool Factory (`src/adapters/driven/db/pg_pool.py` — Q-DS-44 / D-07 § 2.3).

Coordinates (`RULE-03`):
- [Row 7: Infrastructure Plumbing x Col 1: Lifespan-Scoped psycopg_pool.AsyncConnectionPool]
- Enforces `Standard_B2s_v2` fleet connection ceiling (`58 + 3 + 3 = 64 <= 78`) via
  `resolve_pg_pool_runtime_config`, `"prepare_threshold": None` (`0` libpq `options`),
  non-bypassable transaction-local chiral DB role (`quotation_app_runtime` or
  `quotation_canary_verifier`), `SET LOCAL` statement/lock/idle-in-tx timeouts with
  `None`-config fallback, and `set_config('app.current_tenant_id', ..., true)`.
"""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
import os
import time
from typing import AsyncIterator
from uuid import UUID

from src.core.shared_kernel.demand.demand_pg_pool_budget import (
    DEFAULT_PG_IDLE_IN_TX_TIMEOUT_MS,
    DEFAULT_PG_LOCK_TIMEOUT_MS,
    DEFAULT_PG_STATEMENT_TIMEOUT_MS,
    PgPoolRuntimeConfig,
    PgPoolWorkloadRole,
    resolve_pg_pool_runtime_config,
)
from src.core.shared_kernel.supply.supply_sql_closure_contracts import (
    parse_canonical_supply_wal_lsn,
)

ALLOWED_RUNTIME_DB_ROLES: frozenset[str] = frozenset(
    {
        "quotation_app_runtime",
        "quotation_canary_verifier",
    }
)


def require_pg_pool(handle: object, *, owner: str) -> object:
    """Fail-fast guard enforcing non-None PG pool handle without triggering hb04 nullable_pool_names."""
    if handle is None:
        raise ValueError(f"PG_POOL_REQUIRED:{owner}")
    return handle


def create_pgbouncer_transaction_pool(
    dsn_port_6432: str,
    *,
    role: str = PgPoolWorkloadRole.WORKBENCH_GATEWAY.value,
) -> object:
    """Creates a fail-closed, env-bounded AsyncConnectionPool safe on :5432 direct and :6432 PgBouncer."""
    from psycopg_pool import AsyncConnectionPool

    cfg = resolve_pg_pool_runtime_config(role, env=os.environ)
    pool = AsyncConnectionPool(
        conninfo=dsn_port_6432,
        min_size=cfg.min_size,
        max_size=cfg.max_size,
        timeout=10.0,
        max_idle=120.0,
        max_lifetime=1800.0,
        check=AsyncConnectionPool.check_connection,
        open=False,
        kwargs={
            "autocommit": False,
            "prepare_threshold": None,
            "keepalives": 1,
            "keepalives_idle": 60,
            "keepalives_interval": 10,
            "keepalives_count": 3,
        },
    )
    setattr(pool, "_bound_default_db_role", cfg.default_db_role)
    setattr(pool, "_runtime_pool_config", cfg)
    return pool


@asynccontextmanager
async def tenant_scoped_tx(
    pool: object,
    tenant_id: UUID,
    *,
    db_role: str | None = None,
    read_only: bool = False,
) -> AsyncIterator[object]:
    """Short-lived PgBouncer-safe tx binding chiral DB role, FORCE RLS tenant GUC, and SET LOCAL timeouts."""
    if tenant_id is None or not isinstance(tenant_id, UUID):
        raise PermissionError(
            "TENANT_CONTEXT_REQUIRED: tenant_scoped_tx requires a valid UUID tenant_id."
        )
    resolved_role = (
        db_role
        if db_role is not None
        else str(getattr(pool, "_bound_default_db_role", "quotation_app_runtime"))
    )
    if resolved_role not in ALLOWED_RUNTIME_DB_ROLES:
        raise PermissionError(
            f"SEC04_INVALID_RUNTIME_DB_ROLE: role '{resolved_role}' is outside ALLOWED_RUNTIME_DB_ROLES!"
        )
    raw_cfg = getattr(pool, "_runtime_pool_config", None)
    stmt_ms = (
        raw_cfg.statement_timeout_ms
        if isinstance(raw_cfg, PgPoolRuntimeConfig)
        else DEFAULT_PG_STATEMENT_TIMEOUT_MS
    )
    lock_ms = (
        raw_cfg.lock_timeout_ms
        if isinstance(raw_cfg, PgPoolRuntimeConfig)
        else DEFAULT_PG_LOCK_TIMEOUT_MS
    )
    idle_ms = (
        raw_cfg.idle_in_transaction_timeout_ms
        if isinstance(raw_cfg, PgPoolRuntimeConfig)
        else DEFAULT_PG_IDLE_IN_TX_TIMEOUT_MS
    )
    async with pool.connection() as conn:  # type: ignore[attr-defined]
        async with conn.transaction():
            if resolved_role == "quotation_canary_verifier":
                await conn.execute("SET LOCAL ROLE quotation_canary_verifier")
            else:
                await conn.execute("SET LOCAL ROLE quotation_app_runtime")
            if read_only:
                await conn.execute("SET LOCAL TRANSACTION READ ONLY")
            await conn.execute(f"SET LOCAL statement_timeout = '{int(stmt_ms)}ms'")
            await conn.execute(f"SET LOCAL lock_timeout = '{int(lock_ms)}ms'")
            await conn.execute(
                f"SET LOCAL idle_in_transaction_session_timeout = '{int(idle_ms)}ms'"
            )
            from src.core.shared_kernel.workflow_trace_contracts import (
                TraceDetailLevel,
                get_active_trace_context,
            )

            active_trace = get_active_trace_context()
            trace_id_guc = active_trace.w3c_trace_id if active_trace is not None else ""
            span_id_guc = active_trace.w3c_span_id if active_trace is not None else ""
            actor_oid_guc = (
                str(active_trace.actor_oid)
                if (active_trace is not None and active_trace.actor_oid is not None)
                else ""
            )
            detail_level_guc = (
                active_trace.trace_detail_level.value
                if active_trace is not None
                else TraceDetailLevel.FULL_DIFFS.value
            )
            await conn.execute(
                "SELECT pg_catalog.set_config('app.current_tenant_id', %s, true), "
                "pg_catalog.set_config('app.current_trace_id', %s, true), "
                "pg_catalog.set_config('app.current_span_id', %s, true), "
                "pg_catalog.set_config('app.current_actor_oid', %s, true), "
                "pg_catalog.set_config('app.current_trace_detail_level', %s, true)",
                (
                    str(tenant_id),
                    trace_id_guc,
                    span_id_guc,
                    actor_oid_guc,
                    detail_level_guc,
                ),
            )
            yield conn


@asynccontextmanager
async def tenant_scoped_read_tx(
    pool: object,
    tenant_id: UUID,
    *,
    db_role: str | None = None,
) -> AsyncIterator[object]:
    """Read-only CQRS transaction enforcing SET LOCAL TRANSACTION READ ONLY (SQLSTATE 25006 on DML)."""
    async with tenant_scoped_tx(
        pool,
        tenant_id,
        db_role=db_role,
        read_only=True,
    ) as conn:
        yield conn


@asynccontextmanager
async def role_scoped_read_tx(
    pool: object,
    *,
    db_role: str | None = None,
) -> AsyncIterator[object]:
    """Platform non-tenant read-only tx enforcing chiral DB role, READ ONLY (25006), and SET LOCAL timeouts."""
    live_pool = require_pg_pool(pool, owner="role_scoped_read_tx")
    resolved_role = (
        db_role
        if db_role is not None
        else str(getattr(live_pool, "_bound_default_db_role", "quotation_app_runtime"))
    )
    if resolved_role not in ALLOWED_RUNTIME_DB_ROLES:
        raise PermissionError(
            f"SEC04_INVALID_RUNTIME_DB_ROLE: role '{resolved_role}' is outside ALLOWED_RUNTIME_DB_ROLES!"
        )
    raw_cfg = getattr(live_pool, "_runtime_pool_config", None)
    stmt_ms = (
        raw_cfg.statement_timeout_ms
        if isinstance(raw_cfg, PgPoolRuntimeConfig)
        else DEFAULT_PG_STATEMENT_TIMEOUT_MS
    )
    lock_ms = (
        raw_cfg.lock_timeout_ms
        if isinstance(raw_cfg, PgPoolRuntimeConfig)
        else DEFAULT_PG_LOCK_TIMEOUT_MS
    )
    idle_ms = (
        raw_cfg.idle_in_transaction_timeout_ms
        if isinstance(raw_cfg, PgPoolRuntimeConfig)
        else DEFAULT_PG_IDLE_IN_TX_TIMEOUT_MS
    )
    async with live_pool.connection() as conn:  # type: ignore[attr-defined]
        async with conn.transaction():
            if resolved_role == "quotation_canary_verifier":
                await conn.execute("SET LOCAL ROLE quotation_canary_verifier")
            else:
                await conn.execute("SET LOCAL ROLE quotation_app_runtime")
            await conn.execute("SET LOCAL TRANSACTION READ ONLY")
            await conn.execute(f"SET LOCAL statement_timeout = '{int(stmt_ms)}ms'")
            await conn.execute(f"SET LOCAL lock_timeout = '{int(lock_ms)}ms'")
            await conn.execute(
                f"SET LOCAL idle_in_transaction_session_timeout = '{int(idle_ms)}ms'"
            )
            yield conn


async def wait_for_wal_lsn_fence(
    conn: object,
    min_lsn: str | None,
    *,
    timeout_seconds: float = 2.0,
    poll_interval_seconds: float = 0.05,
) -> bool:
    """Enforces causal read-your-writes WAL LSN fence with canonical pre-validation and 0-sleep primary fail-fast."""
    if min_lsn is None:
        return True
    validated = parse_canonical_supply_wal_lsn(min_lsn)
    lsn_clean = validated.canonical_str
    deadline = time.monotonic() + max(0.05, timeout_seconds)
    while True:
        cur = await conn.execute(  # type: ignore[attr-defined]
            """
            SELECT pg_catalog.pg_is_in_recovery(),
                   CASE
                       WHEN NOT pg_catalog.pg_is_in_recovery()
                           THEN pg_catalog.pg_current_wal_lsn() >= %s::pg_lsn
                       ELSE COALESCE(pg_catalog.pg_last_wal_replay_lsn(), '0/0'::pg_lsn) >= %s::pg_lsn
                   END
            """,
            (lsn_clean, lsn_clean),
        )
        row = await cur.fetchone()
        if row is not None and bool(row[1]):
            return True
        in_recovery = bool(row[0]) if row is not None else False
        if not in_recovery:
            return False
        if time.monotonic() >= deadline:
            return False
        await asyncio.sleep(poll_interval_seconds)


class PostgresSupplyWalFenceAdapter:
    """PostgreSQL 16 WAL-LSN causal fence adapter implementing `SupplyWalFencePort`."""

    def __init__(self, db_handle: object) -> None:
        self._db_handle = require_pg_pool(db_handle, owner="PostgresSupplyWalFenceAdapter")

    async def read_current_committed_wal_lsn(self) -> str:
        async with role_scoped_read_tx(self._db_handle) as conn:
            cur = await conn.execute(  # type: ignore[attr-defined]
                """
                SELECT CASE
                    WHEN pg_catalog.pg_is_in_recovery()
                        THEN COALESCE(pg_catalog.pg_last_wal_replay_lsn(), '0/0'::pg_lsn)::text
                    ELSE pg_catalog.pg_current_wal_lsn()::text
                END
                """
            )
            row = await cur.fetchone()
            if row is None or not row[0]:
                raise RuntimeError("WAL_LSN_READ_FAILED")
            return parse_canonical_supply_wal_lsn(str(row[0])).canonical_str

    async def fence_min_wal_lsn(self, min_wal_lsn: str) -> bool:
        validated = parse_canonical_supply_wal_lsn(min_wal_lsn)
        async with role_scoped_read_tx(self._db_handle) as conn:
            return await wait_for_wal_lsn_fence(conn, validated.canonical_str)


__all__ = [
    "ALLOWED_RUNTIME_DB_ROLES",
    "PostgresSupplyWalFenceAdapter",
    "create_pgbouncer_transaction_pool",
    "require_pg_pool",
    "role_scoped_read_tx",
    "tenant_scoped_read_tx",
    "tenant_scoped_tx",
    "wait_for_wal_lsn_fence",
]

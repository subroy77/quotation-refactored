"""Single-Mode PostgreSQL 16 Entra `tid` -> Platform `tenant_id` Async Resolver (`LIVE-BUG-04`).

Coordinates (`RULE-03`):
- [Row 1: System of Record x Col 1: PostgreSQL 16 Bounded-TTL Read Adapter]
- Is It a Sidecar?: NO (resolves pre-seeded `public.tenants(primary_entra_tid)` cleanly inside
  `role_scoped_read_tx` under `quotation_app_runtime` with 60s integer-monotonic TTL cache;
  fails closed returning `None` for unonboarded tenants).
"""

from __future__ import annotations

import time
from typing import Any
from uuid import UUID

from src.adapters.driven.db.pg_pool import role_scoped_read_tx
from src.core.ports.driven.platform_observability_and_ops_ports import (
    EntraTidTenantResolverPort,
)

DEFAULT_CACHE_TTL_NS: int = 60_000_000_000
MAX_CACHE_ENTRIES: int = 256


class PostgresPrimaryEntraTidResolver(EntraTidTenantResolverPort):
    """Async bounded-TTL PG16 resolver mapping Entra `tid` -> `public.tenants.tenant_id`."""

    def __init__(
        self,
        pool: Any,
        *,
        ttl_seconds: int = 60,
    ) -> None:
        if pool is None:
            raise RuntimeError("PG_POOL_REQUIRED_SINGLE_MODE")
        self._pool = pool
        self._ttl_ns = max(5, min(300, int(ttl_seconds))) * 1_000_000_000
        self._cache: dict[UUID, tuple[UUID | None, int]] = {}

    def clear_cache(self) -> None:
        self._cache.clear()

    async def resolve_tenant_id_async(self, entra_tid: UUID) -> UUID | None:
        now_ns = time.monotonic_ns()
        cached = self._cache.get(entra_tid)
        if cached is not None and (now_ns - cached[1]) <= self._ttl_ns:
            return cached[0]

        resolved: UUID | None = None
        async with role_scoped_read_tx(self._pool) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT tenant_id
                      FROM public.tenants
                     WHERE primary_entra_tid = %s
                       AND is_active = TRUE
                     LIMIT 1
                    """,
                    (str(entra_tid),),
                )
                row = await cur.fetchone()
                if row is not None and row[0] is not None:
                    resolved = UUID(str(row[0]))

        if len(self._cache) >= MAX_CACHE_ENTRIES:
            self._cache.clear()
        self._cache[entra_tid] = (resolved, now_ns)
        return resolved


__all__: tuple[str, ...] = ("PostgresPrimaryEntraTidResolver",)

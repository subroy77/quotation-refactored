"""PG16 Adapters for `067.sql`/`068.sql` Sync Daemons, Queue Routing Policy, Roster, Wall-4 Partition & Ops Pulse.

Coordinates (`RULE-03`):
- [Row 3: System of State & Flow x Col 2: PostgreSQL 16 Tenant-RLS Operational Repository]
- Is It a Sidecar?: NO (direct async `psycopg_pool` adapters implementing `PlatformSyncDaemonPort` & `PlatformOpsRoutingAndBudgetPort`).
"""

from __future__ import annotations

from datetime import datetime, timezone
import re
from typing import Any
from uuid import UUID, uuid4

from src.adapters.driven.db.pg_pool import tenant_scoped_tx
from src.core.ports.driven.platform_observability_and_ops_ports import (
    DemandCaseFinOpsExtensionRecord,
    DemandCaseFinOpsExtensionRequestRecord,
    EngineerRoutingRosterEntry,
    LegalHoldFrozenSnapshotRecord,
    PlatformOpsPulseSummaryRecord,
    PlatformOpsRoutingAndBudgetPort,
    PlatformSyncDaemonPort,
    PlatformSyncDaemonRecord,
    SyncDaemonDeadLetterRecord,
    SyncDaemonMode,
    SyncDaemonRateCheckOutcome,
    SyncDaemonRunRecord,
    SyncDaemonStatus,
    TenantQueueRoutingPolicyRecord,
    TenantWall4BudgetPartitionRecord,
)
from src.core.shared_kernel.identity_and_governance import SystemRole
from src.core.shared_kernel.workflow_trace_contracts import TraceDetailLevel
from src.core.shared_kernel.worm_ledger import (
    CryptographicReproducibilityVector,
    NotaryPublicKeyRecord,
)

_HEX64_RE = re.compile(r"\A[0-9a-f]{64}\Z", re.ASCII)

_MODE_TO_SQL: dict[SyncDaemonMode, str] = {
    SyncDaemonMode.DEMAND_INTAKE: "DEMAND_INGEST",
    SyncDaemonMode.SUPPLY_SYNC: "SUPPLY_SYNC",
}
_SQL_TO_MODE: dict[str, SyncDaemonMode] = {
    "DEMAND_INGEST": SyncDaemonMode.DEMAND_INTAKE,
    "DEMAND_INTAKE": SyncDaemonMode.DEMAND_INTAKE,
    "SUPPLY_SYNC": SyncDaemonMode.SUPPLY_SYNC,
}
_ROLE_TO_DAEMON_MODE: dict[SystemRole, SyncDaemonMode] = {
    SystemRole.DEMAND_INGEST_DAEMON: SyncDaemonMode.DEMAND_INTAKE,
    SystemRole.SUPPLY_SYNC_DAEMON: SyncDaemonMode.SUPPLY_SYNC,
}


def _row_to_daemon_record(row: tuple[Any, ...], tenant_id: UUID) -> PlatformSyncDaemonRecord:
    return PlatformSyncDaemonRecord(
        daemon_id=UUID(str(row[0])),
        tenant_id=tenant_id,
        daemon_name=str(row[1]),
        daemon_mode=_SQL_TO_MODE[str(row[2])],
        entra_client_app_id=UUID(str(row[3])),
        entra_service_principal_oid=UUID(str(row[4])),
        cert_thumbprint_sha256=str(row[5]).strip().lower(),
        status=SyncDaemonStatus(str(row[6])),
        allowed_watch_root_hint=str(row[7] or ""),
        max_files_per_hour=int(row[8] or 500),
        last_heartbeat_at_utc=row[9],
        created_at_utc=row[10],
        updated_at_utc=row[11],
    )


class PgPlatformSyncDaemonRepository(PlatformSyncDaemonPort):
    """PostgreSQL 16 implementation of `PlatformSyncDaemonPort` over `067.sql`/`068.sql` daemon tables."""

    def __init__(self, pool: Any) -> None:
        self._pool = pool

    async def get_daemon_status_by_azp_ro_async(
        self,
        *,
        tenant_id: UUID,
        entra_client_app_id: UUID,
    ) -> PlatformSyncDaemonRecord | None:
        async with tenant_scoped_tx(self._pool, tenant_id, read_only=True) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT daemon_id, daemon_name, sync_mode, entra_app_client_id,
                           entra_service_principal_oid, cert_thumbprint_sha256,
                           daemon_status, COALESCE(hostname_snapshot, ''),
                           max_files_per_hour, last_heartbeat_at_utc,
                           created_at_utc, updated_at_utc
                      FROM public.platform_sync_daemons
                     WHERE tenant_id = %s AND entra_app_client_id = %s
                     ORDER BY updated_at_utc DESC
                     LIMIT 1
                    """,
                    (tenant_id, entra_client_app_id),
                )
                r = await cur.fetchone()
        if r is None:
            return None
        return _row_to_daemon_record(r, tenant_id)

    async def get_daemon_by_service_principal_ro_async(
        self,
        *,
        tenant_id: UUID,
        entra_service_principal_oid: UUID,
        daemon_mode: SyncDaemonMode,
    ) -> PlatformSyncDaemonRecord | None:
        sql_mode = _MODE_TO_SQL[daemon_mode]
        async with tenant_scoped_tx(self._pool, tenant_id, read_only=True) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT daemon_id, daemon_name, sync_mode, entra_app_client_id,
                           entra_service_principal_oid, cert_thumbprint_sha256,
                           daemon_status, COALESCE(hostname_snapshot, ''),
                           max_files_per_hour, last_heartbeat_at_utc,
                           created_at_utc, updated_at_utc
                      FROM public.platform_sync_daemons
                     WHERE tenant_id = %s
                       AND entra_service_principal_oid = %s
                       AND sync_mode = %s
                     LIMIT 1
                    """,
                    (tenant_id, entra_service_principal_oid, sql_mode),
                )
                r = await cur.fetchone()
        if r is None:
            return None
        return _row_to_daemon_record(r, tenant_id)

    async def is_daemon_active_ro_async(
        self,
        tenant_id: UUID,
        entra_service_principal_oid: UUID,
        granted_roles: frozenset[SystemRole],
    ) -> bool:
        required_sql_modes = {
            _MODE_TO_SQL[mode]
            for role, mode in _ROLE_TO_DAEMON_MODE.items()
            if role in granted_roles
        }
        if not required_sql_modes:
            return False
        async with tenant_scoped_tx(self._pool, tenant_id, read_only=True) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT sync_mode, daemon_status
                      FROM public.platform_sync_daemons
                     WHERE tenant_id = %s
                       AND entra_service_principal_oid = %s
                    """,
                    (tenant_id, entra_service_principal_oid),
                )
                rows = await cur.fetchall()
        active_modes = {str(r[0]) for r in rows if str(r[1]) == SyncDaemonStatus.ACTIVE.value}
        return required_sql_modes.issubset(active_modes)

    async def list_daemons_ro_async(
        self,
        *,
        tenant_id: UUID,
    ) -> tuple[PlatformSyncDaemonRecord, ...]:
        async with tenant_scoped_tx(self._pool, tenant_id, read_only=True) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT daemon_id, daemon_name, sync_mode, entra_app_client_id,
                           entra_service_principal_oid, cert_thumbprint_sha256,
                           daemon_status, COALESCE(hostname_snapshot, ''),
                           max_files_per_hour, last_heartbeat_at_utc,
                           created_at_utc, updated_at_utc
                      FROM public.platform_sync_daemons
                     WHERE tenant_id = %s
                     ORDER BY created_at_utc DESC
                    """,
                    (tenant_id,),
                )
                rows = await cur.fetchall()
        return tuple(_row_to_daemon_record(r, tenant_id) for r in rows)

    async def register_or_update_daemon_async(
        self,
        *,
        tenant_id: UUID,
        daemon_name: str,
        daemon_mode: SyncDaemonMode,
        entra_client_app_id: UUID,
        allowed_watch_root_hint: str,
        max_files_per_hour: int,
        actor_oid: UUID,
        status: SyncDaemonStatus = SyncDaemonStatus.ACTIVE,
        entra_service_principal_oid: UUID = UUID(int=0),
        cert_thumbprint_sha256: str = "0" * 64,
    ) -> PlatformSyncDaemonRecord:
        did = uuid4()
        now_utc = datetime.now(timezone.utc)
        sql_mode = _MODE_TO_SQL[daemon_mode]
        eff_sp_oid = (
            entra_service_principal_oid
            if entra_service_principal_oid != UUID(int=0)
            else entra_client_app_id
        )
        clean_thumb = cert_thumbprint_sha256.strip().lower()
        if not _HEX64_RE.fullmatch(clean_thumb):
            raise ValueError("INVALID_CERT_THUMBPRINT_SHA256: expected 64-character hex digest.")
        eff_rate = max(1, min(100_000, int(max_files_per_hour)))
        clean_name = daemon_name.strip()[:120]
        if len(clean_name) < 2:
            raise ValueError("INVALID_DAEMON_NAME: must be at least 2 characters.")
        clean_hint = allowed_watch_root_hint.strip()[:128]
        revoked_ts = now_utc if status is SyncDaemonStatus.REVOKED else None
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    INSERT INTO public.platform_sync_daemons (
                        daemon_id, tenant_id, daemon_name, sync_mode,
                        entra_app_client_id, entra_service_principal_oid,
                        cert_thumbprint_sha256, daemon_status, hostname_snapshot,
                        max_files_per_hour, revoked_at_utc, created_by_oid,
                        created_at_utc, updated_at_utc
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (tenant_id, entra_service_principal_oid, sync_mode) DO UPDATE SET
                        daemon_name = EXCLUDED.daemon_name,
                        entra_app_client_id = EXCLUDED.entra_app_client_id,
                        cert_thumbprint_sha256 = EXCLUDED.cert_thumbprint_sha256,
                        daemon_status = EXCLUDED.daemon_status,
                        hostname_snapshot = EXCLUDED.hostname_snapshot,
                        max_files_per_hour = EXCLUDED.max_files_per_hour,
                        revoked_at_utc = EXCLUDED.revoked_at_utc,
                        updated_at_utc = EXCLUDED.updated_at_utc
                    RETURNING daemon_id, last_heartbeat_at_utc, created_at_utc, updated_at_utc
                    """,
                    (
                        did,
                        tenant_id,
                        clean_name,
                        sql_mode,
                        entra_client_app_id,
                        eff_sp_oid,
                        clean_thumb,
                        status.value,
                        clean_hint or None,
                        eff_rate,
                        revoked_ts,
                        actor_oid,
                        now_utc,
                        now_utc,
                    ),
                )
                r = await cur.fetchone()
        eff_id = UUID(str(r[0])) if r else did
        last_hb = r[1] if r else None
        created_ts = r[2] if r else now_utc
        updated_ts = r[3] if r else now_utc
        return PlatformSyncDaemonRecord(
            daemon_id=eff_id,
            tenant_id=tenant_id,
            daemon_name=clean_name,
            daemon_mode=daemon_mode,
            entra_client_app_id=entra_client_app_id,
            entra_service_principal_oid=eff_sp_oid,
            cert_thumbprint_sha256=clean_thumb,
            status=status,
            allowed_watch_root_hint=clean_hint,
            max_files_per_hour=eff_rate,
            last_heartbeat_at_utc=last_hb,
            created_at_utc=created_ts,
            updated_at_utc=updated_ts,
        )

    async def set_daemon_status_async(
        self,
        *,
        tenant_id: UUID,
        daemon_id: UUID,
        status: SyncDaemonStatus,
        actor_oid: UUID,
        reason: str,
    ) -> PlatformSyncDaemonRecord:
        _ = (actor_oid, reason)
        now_utc = datetime.now(timezone.utc)
        revoked_ts = now_utc if status is SyncDaemonStatus.REVOKED else None
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    UPDATE public.platform_sync_daemons
                       SET daemon_status = %s,
                           revoked_at_utc = %s,
                           updated_at_utc = %s
                     WHERE tenant_id = %s AND daemon_id = %s
                    RETURNING daemon_id, daemon_name, sync_mode, entra_app_client_id,
                              entra_service_principal_oid, cert_thumbprint_sha256,
                              daemon_status, COALESCE(hostname_snapshot, ''),
                              max_files_per_hour, last_heartbeat_at_utc,
                              created_at_utc, updated_at_utc
                    """,
                    (status.value, revoked_ts, now_utc, tenant_id, daemon_id),
                )
                r = await cur.fetchone()
        if r is None:
            raise KeyError(f"SYNC_DAEMON_NOT_FOUND:{daemon_id}")
        return _row_to_daemon_record(r, tenant_id)

    async def record_daemon_heartbeat_and_run_async(
        self,
        *,
        tenant_id: UUID,
        daemon_id: UUID,
        files_scanned: int,
        files_uploaded: int,
        files_quarantined: int,
        error_count: int,
        run_status: str,
        detail_json: str = "{}",
    ) -> SyncDaemonRunRecord:
        rid = uuid4()
        now_utc = datetime.now(timezone.utc)
        sql_st = (
            run_status
            if run_status in ("RUNNING", "COMPLETED", "PARTIAL_DLQ", "FAILED", "RATE_LIMITED")
            else "COMPLETED"
        )
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    UPDATE public.platform_sync_daemons
                       SET last_heartbeat_at_utc = %s, updated_at_utc = %s
                     WHERE tenant_id = %s AND daemon_id = %s
                    RETURNING sync_mode
                    """,
                    (now_utc, now_utc, tenant_id, daemon_id),
                )
                mode_row = await cur.fetchone()
                if mode_row is None:
                    raise KeyError(f"SYNC_DAEMON_NOT_FOUND:{daemon_id}")
                sql_mode = str(mode_row[0])
                await cur.execute(
                    """
                    INSERT INTO public.sync_daemon_runs (
                        run_id, tenant_id, daemon_id, sync_mode, status,
                        files_scanned, files_uploaded, files_deduped,
                        files_dead_lettered, started_at_utc, finished_at_utc
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, 0, %s, %s, %s)
                    """,
                    (
                        rid,
                        tenant_id,
                        daemon_id,
                        sql_mode,
                        sql_st,
                        max(0, int(files_scanned)),
                        max(0, int(files_uploaded)),
                        max(0, int(files_quarantined)),
                        now_utc,
                        now_utc,
                    ),
                )
        return SyncDaemonRunRecord(
            run_id=rid,
            tenant_id=tenant_id,
            daemon_id=daemon_id,
            files_scanned=max(0, int(files_scanned)),
            files_uploaded=max(0, int(files_uploaded)),
            files_quarantined=max(0, int(files_quarantined)),
            error_count=max(0, int(error_count)),
            run_status=sql_st,
            detail_json=detail_json,
            recorded_at_utc=now_utc,
        )

    async def check_and_increment_daemon_rate_bucket_async(
        self,
        *,
        tenant_id: UUID,
        daemon_id: UUID,
        file_count_delta: int = 1,
    ) -> SyncDaemonRateCheckOutcome:
        now_utc = datetime.now(timezone.utc)
        win_min = now_utc.replace(second=0, microsecond=0)
        delta = max(1, int(file_count_delta))
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT sync_mode, max_files_per_hour
                      FROM public.platform_sync_daemons
                     WHERE tenant_id = %s AND daemon_id = %s
                       FOR UPDATE
                    """,
                    (tenant_id, daemon_id),
                )
                mr = await cur.fetchone()
                if mr is None:
                    raise KeyError(f"SYNC_DAEMON_NOT_FOUND:{daemon_id}")
                # The row lock above makes the count-then-add below one step per daemon:
                # parallel calls queue here instead of all reading the same total.
                sql_mode = str(mr[0])
                hourly_limit = max(1, int(mr[1] or 500))
                await cur.execute(
                    """
                    SELECT COALESCE(SUM(packets_count), 0)
                      FROM public.sync_daemon_rate_buckets
                     WHERE tenant_id = %s
                       AND daemon_id = %s
                       AND sync_mode = %s
                       AND window_minute_utc >= NOW() - INTERVAL '60 minutes'
                    """,
                    (tenant_id, daemon_id, sql_mode),
                )
                row = await cur.fetchone()
                cur_cnt = int(row[0] or 0) if row else 0
                if cur_cnt + delta > hourly_limit:
                    return SyncDaemonRateCheckOutcome(
                        allowed=False,
                        current_hour_count=cur_cnt,
                        hourly_limit=hourly_limit,
                        retry_after_seconds=60,
                    )
                await cur.execute(
                    """
                    INSERT INTO public.sync_daemon_rate_buckets (
                        tenant_id, daemon_id, sync_mode, window_minute_utc, packets_count
                    )
                    VALUES (%s, %s, %s, %s, %s)
                    ON CONFLICT (tenant_id, daemon_id, sync_mode, window_minute_utc) DO UPDATE SET
                        packets_count = public.sync_daemon_rate_buckets.packets_count + EXCLUDED.packets_count
                    """,
                    (tenant_id, daemon_id, sql_mode, win_min, delta),
                )
        return SyncDaemonRateCheckOutcome(
            allowed=True,
            current_hour_count=cur_cnt + delta,
            hourly_limit=hourly_limit,
            retry_after_seconds=0,
        )

    async def list_daemon_runs_ro_async(
        self,
        *,
        tenant_id: UUID,
        daemon_id: UUID | None = None,
        limit: int = 50,
    ) -> tuple[SyncDaemonRunRecord, ...]:
        eff_limit = max(1, min(200, int(limit)))
        async with tenant_scoped_tx(self._pool, tenant_id, read_only=True) as conn:
            async with conn.cursor() as cur:
                if daemon_id is not None:
                    await cur.execute(
                        """
                        SELECT run_id, daemon_id, files_scanned, files_uploaded,
                               files_dead_lettered, status, started_at_utc
                          FROM public.sync_daemon_runs
                         WHERE tenant_id = %s AND daemon_id = %s
                         ORDER BY started_at_utc DESC
                         LIMIT %s
                        """,
                        (tenant_id, daemon_id, eff_limit),
                    )
                else:
                    await cur.execute(
                        """
                        SELECT run_id, daemon_id, files_scanned, files_uploaded,
                               files_dead_lettered, status, started_at_utc
                          FROM public.sync_daemon_runs
                         WHERE tenant_id = %s
                         ORDER BY started_at_utc DESC
                         LIMIT %s
                        """,
                        (tenant_id, eff_limit),
                    )
                rows = await cur.fetchall()
        return tuple(
            SyncDaemonRunRecord(
                run_id=UUID(str(r[0])),
                tenant_id=tenant_id,
                daemon_id=UUID(str(r[1])),
                files_scanned=int(r[2] or 0),
                files_uploaded=int(r[3] or 0),
                files_quarantined=int(r[4] or 0),
                error_count=int(r[4] or 0),
                run_status=str(r[5]),
                detail_json="{}",
                recorded_at_utc=r[6],
            )
            for r in rows
        )

    async def record_daemon_dead_letter_async(
        self,
        *,
        tenant_id: UUID,
        daemon_id: UUID,
        relative_path: str,
        file_sha256: str | None,
        error_code: str,
        error_detail: str,
    ) -> SyncDaemonDeadLetterRecord:
        dlid = uuid4()
        now_utc = datetime.now(timezone.utc)
        clean_rel = relative_path.strip()[:512]
        if not clean_rel or ".." in clean_rel:
            raise ValueError("INVALID_DEAD_LETTER_RELATIVE_PATH")
        clean_sha: str | None = None
        if file_sha256 is not None and file_sha256.strip():
            cand_sha = file_sha256.strip().lower()
            if not _HEX64_RE.fullmatch(cand_sha):
                raise ValueError("INVALID_DEAD_LETTER_SHA256")
            clean_sha = cand_sha
        clean_code = (error_code.strip() or "UNKNOWN_ERROR")[:96]
        clean_detail = (error_detail.strip() or clean_code)[:1000]
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT sync_mode
                      FROM public.platform_sync_daemons
                     WHERE tenant_id = %s AND daemon_id = %s
                    """,
                    (tenant_id, daemon_id),
                )
                mr = await cur.fetchone()
                if mr is None:
                    raise KeyError(f"SYNC_DAEMON_NOT_FOUND:{daemon_id}")
                sql_mode = str(mr[0])
                await cur.execute(
                    """
                    INSERT INTO public.sync_daemon_dead_letters (
                        dead_letter_id, tenant_id, daemon_id, sync_mode,
                        relative_path, sha256_hex, reason_code, detail_summary,
                        resolved_status, created_at_utc
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 'OPEN', %s)
                    """,
                    (
                        dlid,
                        tenant_id,
                        daemon_id,
                        sql_mode,
                        clean_rel,
                        clean_sha,
                        clean_code,
                        clean_detail,
                        now_utc,
                    ),
                )
        return SyncDaemonDeadLetterRecord(
            dead_letter_id=dlid,
            tenant_id=tenant_id,
            daemon_id=daemon_id,
            relative_path=clean_rel,
            file_sha256=clean_sha,
            error_code=clean_code,
            error_detail=clean_detail,
            created_at_utc=now_utc,
            resolved_status="OPEN",
            resolved_at_utc=None,
        )

    async def list_daemon_dead_letters_ro_async(
        self,
        *,
        tenant_id: UUID,
        daemon_id: UUID | None = None,
        limit: int = 50,
    ) -> tuple[SyncDaemonDeadLetterRecord, ...]:
        eff_limit = max(1, min(200, int(limit)))
        async with tenant_scoped_tx(self._pool, tenant_id, read_only=True) as conn:
            async with conn.cursor() as cur:
                if daemon_id is not None:
                    await cur.execute(
                        """
                        SELECT dead_letter_id, daemon_id, relative_path,
                               sha256_hex, reason_code, detail_summary,
                               created_at_utc, resolved_status, resolved_at_utc
                          FROM public.sync_daemon_dead_letters
                         WHERE tenant_id = %s AND daemon_id = %s AND resolved_status = 'OPEN'
                         ORDER BY created_at_utc DESC
                         LIMIT %s
                        """,
                        (tenant_id, daemon_id, eff_limit),
                    )
                else:
                    await cur.execute(
                        """
                        SELECT dead_letter_id, daemon_id, relative_path,
                               sha256_hex, reason_code, detail_summary,
                               created_at_utc, resolved_status, resolved_at_utc
                          FROM public.sync_daemon_dead_letters
                         WHERE tenant_id = %s AND resolved_status = 'OPEN'
                         ORDER BY created_at_utc DESC
                         LIMIT %s
                        """,
                        (tenant_id, eff_limit),
                    )
                rows = await cur.fetchall()
        return tuple(
            SyncDaemonDeadLetterRecord(
                dead_letter_id=UUID(str(r[0])),
                tenant_id=tenant_id,
                daemon_id=UUID(str(r[1])),
                relative_path=str(r[2]),
                file_sha256=str(r[3]).strip() if r[3] else None,
                error_code=str(r[4]),
                error_detail=str(r[5]),
                created_at_utc=r[6],
                resolved_status=str(r[7]),
                resolved_at_utc=r[8],
            )
            for r in rows
        )

    async def resolve_daemon_dead_letter_async(
        self,
        *,
        tenant_id: UUID,
        dead_letter_id: UUID,
        resolution_action: str,
        note: str = "",
        actor_oid: UUID = UUID(int=0),
    ) -> SyncDaemonDeadLetterRecord:
        _ = actor_oid
        action = resolution_action.strip().upper()
        if action not in ("RETRIED", "DISMISSED"):
            raise ValueError(f"INVALID_DEAD_LETTER_RESOLUTION_ACTION:{resolution_action!r}")
        clean_note = note.strip()[:400]
        now_utc = datetime.now(timezone.utc)
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    UPDATE public.sync_daemon_dead_letters
                       SET resolved_status = %s,
                           resolved_at_utc = %s,
                           detail_summary = CASE
                               WHEN %s <> '' THEN left(detail_summary || ' | ' || %s, 1000)
                               ELSE detail_summary
                           END
                     WHERE tenant_id = %s AND dead_letter_id = %s
                    RETURNING dead_letter_id, daemon_id, relative_path,
                              sha256_hex, reason_code, detail_summary,
                              created_at_utc, resolved_status, resolved_at_utc
                    """,
                    (action, now_utc, clean_note, clean_note, tenant_id, dead_letter_id),
                )
                r = await cur.fetchone()
        if r is None:
            raise KeyError(f"DEAD_LETTER_NOT_FOUND:{dead_letter_id}")
        return SyncDaemonDeadLetterRecord(
            dead_letter_id=UUID(str(r[0])),
            tenant_id=tenant_id,
            daemon_id=UUID(str(r[1])),
            relative_path=str(r[2]),
            file_sha256=str(r[3]).strip() if r[3] else None,
            error_code=str(r[4]),
            error_detail=str(r[5]),
            created_at_utc=r[6],
            resolved_status=str(r[7]),
            resolved_at_utc=r[8],
        )


class PgPlatformOpsRoutingAndBudgetRepository(PlatformOpsRoutingAndBudgetPort):
    """PostgreSQL 16 implementation of `PlatformOpsRoutingAndBudgetPort` over `067.sql`/`068.sql` tables."""

    def __init__(self, pool: Any) -> None:
        self._pool = pool

    async def get_queue_routing_policy_ro_async(
        self,
        *,
        tenant_id: UUID,
    ) -> TenantQueueRoutingPolicyRecord:
        async with tenant_scoped_tx(self._pool, tenant_id, read_only=True) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT wip_mode, default_engineer_wip_cap,
                           soft_wip_warn_threshold, fast_lane_reserved_slots,
                           anti_shedding_floor_minutes, high_complexity_threshold,
                           updated_at_utc
                      FROM public.tenant_queue_routing_policy
                     WHERE tenant_id = %s
                    """,
                    (tenant_id,),
                )
                r = await cur.fetchone()
        if r is None:
            return TenantQueueRoutingPolicyRecord(
                tenant_id=tenant_id,
                routing_mode="HYBRID_OPTION_C",
                max_active_cases_per_engineer=8,
                soft_wip_warn_threshold=6,
                fast_lane_reserved_slots=1,
                anti_shedding_floor_minutes=360,
                complexity_escalation_threshold=50,
                updated_at_utc=datetime.now(timezone.utc),
            )
        wip_cap = int(r[1] or 8)
        soft_warn = int(r[2] if r[2] is not None else max(1, wip_cap - 2))
        fast_slots = int(r[3] if r[3] is not None else 1)
        anti_mins = int(r[4] if r[4] is not None else 360)
        return TenantQueueRoutingPolicyRecord(
            tenant_id=tenant_id,
            routing_mode=str(r[0]),
            max_active_cases_per_engineer=wip_cap,
            soft_wip_warn_threshold=min(soft_warn, wip_cap),
            fast_lane_reserved_slots=fast_slots,
            anti_shedding_floor_minutes=anti_mins,
            complexity_escalation_threshold=int(r[5] or 50),
            updated_at_utc=r[6],
        )

    async def upsert_queue_routing_policy_async(
        self,
        *,
        policy: TenantQueueRoutingPolicyRecord,
        actor_oid: UUID,
    ) -> TenantQueueRoutingPolicyRecord:
        now_utc = datetime.now(timezone.utc)
        wip_cap = max(1, min(50, int(policy.max_active_cases_per_engineer)))
        soft_warn = max(1, min(50, int(policy.soft_wip_warn_threshold)))
        if soft_warn > wip_cap:
            raise ValueError("SOFT_WIP_WARN_THRESHOLD_EXCEEDS_MAX_ACTIVE_CAP")
        fast_slots = max(0, min(10, int(policy.fast_lane_reserved_slots)))
        anti_mins = max(60, min(4320, int(policy.anti_shedding_floor_minutes)))
        anti_hours = max(1, min(72, (anti_mins + 59) // 60))
        comp_thresh = max(1, min(100, int(policy.complexity_escalation_threshold)))
        wip_mode = (
            policy.routing_mode
            if policy.routing_mode in ("HYBRID_OPTION_C", "STRICT_CAP", "ADVISORY_ONLY")
            else "HYBRID_OPTION_C"
        )
        async with tenant_scoped_tx(self._pool, policy.tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    INSERT INTO public.tenant_queue_routing_policy (
                        tenant_id, wip_mode, default_engineer_wip_cap,
                        soft_wip_warn_threshold, fast_lane_reserved_slots,
                        anti_shedding_floor_minutes, high_complexity_threshold,
                        anti_shedding_age_hours, updated_by_oid, updated_at_utc
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (tenant_id) DO UPDATE SET
                        wip_mode = EXCLUDED.wip_mode,
                        default_engineer_wip_cap = EXCLUDED.default_engineer_wip_cap,
                        soft_wip_warn_threshold = EXCLUDED.soft_wip_warn_threshold,
                        fast_lane_reserved_slots = EXCLUDED.fast_lane_reserved_slots,
                        anti_shedding_floor_minutes = EXCLUDED.anti_shedding_floor_minutes,
                        high_complexity_threshold = EXCLUDED.high_complexity_threshold,
                        anti_shedding_age_hours = EXCLUDED.anti_shedding_age_hours,
                        updated_by_oid = EXCLUDED.updated_by_oid,
                        updated_at_utc = EXCLUDED.updated_at_utc
                    """,
                    (
                        policy.tenant_id,
                        wip_mode,
                        wip_cap,
                        soft_warn,
                        fast_slots,
                        anti_mins,
                        comp_thresh,
                        anti_hours,
                        actor_oid,
                        now_utc,
                    ),
                )
        return TenantQueueRoutingPolicyRecord(
            tenant_id=policy.tenant_id,
            routing_mode=wip_mode,
            max_active_cases_per_engineer=wip_cap,
            soft_wip_warn_threshold=soft_warn,
            fast_lane_reserved_slots=fast_slots,
            anti_shedding_floor_minutes=anti_mins,
            complexity_escalation_threshold=comp_thresh,
            updated_at_utc=now_utc,
        )

    async def list_engineer_routing_roster_ro_async(
        self,
        *,
        tenant_id: UUID,
    ) -> tuple[EngineerRoutingRosterEntry, ...]:
        async with tenant_scoped_tx(self._pool, tenant_id, read_only=True) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT entra_oid, display_name, seniority_tier, specialty_families,
                           COALESCE(max_wip_override, 8), is_available, updated_at_utc
                      FROM public.tenant_engineer_routing_roster
                     WHERE tenant_id = %s
                     ORDER BY display_name ASC
                    """,
                    (tenant_id,),
                )
                rows = await cur.fetchall()
        return tuple(
            EngineerRoutingRosterEntry(
                tenant_id=tenant_id,
                engineer_entra_oid=UUID(str(r[0])),
                engineer_display_name=str(r[1]),
                is_senior_reviewer=str(r[2]).upper() in ("SENIOR", "LEAD"),
                is_available=bool(r[5]),
                max_wip_cap=int(r[4] or 8),
                specialties=tuple(str(s) for s in (r[3] or ())),
                updated_at_utc=r[6],
            )
            for r in rows
        )

    async def upsert_engineer_routing_roster_entry_async(
        self,
        *,
        entry: EngineerRoutingRosterEntry,
        actor_oid: UUID,
    ) -> EngineerRoutingRosterEntry:
        _ = actor_oid
        now_utc = datetime.now(timezone.utc)
        tier = "SENIOR" if entry.is_senior_reviewer else "STANDARD"
        async with tenant_scoped_tx(self._pool, entry.tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    INSERT INTO public.tenant_engineer_routing_roster (
                        tenant_id, entra_oid, display_name, seniority_tier,
                        specialty_families, max_wip_override, is_available, updated_at_utc
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (tenant_id, entra_oid) DO UPDATE SET
                        display_name = EXCLUDED.display_name,
                        seniority_tier = EXCLUDED.seniority_tier,
                        specialty_families = EXCLUDED.specialty_families,
                        max_wip_override = EXCLUDED.max_wip_override,
                        is_available = EXCLUDED.is_available,
                        updated_at_utc = EXCLUDED.updated_at_utc
                    """,
                    (
                        entry.tenant_id,
                        entry.engineer_entra_oid,
                        entry.engineer_display_name.strip()[:160],
                        tier,
                        list(entry.specialties),
                        max(1, min(50, int(entry.max_wip_cap))),
                        bool(entry.is_available),
                        now_utc,
                    ),
                )
        return EngineerRoutingRosterEntry(
            tenant_id=entry.tenant_id,
            engineer_entra_oid=entry.engineer_entra_oid,
            engineer_display_name=entry.engineer_display_name.strip()[:160],
            is_senior_reviewer=entry.is_senior_reviewer,
            is_available=entry.is_available,
            max_wip_cap=max(1, min(50, int(entry.max_wip_cap))),
            specialties=entry.specialties,
            updated_at_utc=now_utc,
        )

    async def get_wall4_budget_partition_ro_async(
        self,
        *,
        tenant_id: UUID,
    ) -> TenantWall4BudgetPartitionRecord:
        async with tenant_scoped_tx(self._pool, tenant_id, read_only=True) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT preset_code, demand_monthly_cap_micro_inr,
                           supply_delta_monthly_cap_micro_inr,
                           safety_reserve_monthly_cap_micro_inr,
                           uat_shadow_monthly_cap_micro_inr,
                           per_build_fuse_micro_inr, updated_at_utc
                      FROM public.tenant_wall4_budget_partitions
                     WHERE tenant_id = %s
                    """,
                    (tenant_id,),
                )
                r = await cur.fetchone()
                await cur.execute(
                    """
                    SELECT EXISTS (
                        SELECT 1
                          FROM public.finops_usage_ledger
                         WHERE tenant_id = %s
                           AND lifecycle_cohort = 'SUPPLY_COLD_START_SEED'
                           AND cache_disposition = 'BILLED_CLOUD_CALL'
                           AND billed_cost_micro_inr > 0
                    )
                    """,
                    (tenant_id,),
                )
                seed_row = await cur.fetchone()
        seed_consumed = bool(seed_row[0]) if seed_row and seed_row[0] is not None else False
        if r is None:
            return TenantWall4BudgetPartitionRecord(
                tenant_id=tenant_id,
                preset_code="BALANCED_60_30_10",
                demand_monthly_cap_micro_inr=30_000_000_000,
                supply_delta_monthly_cap_micro_inr=15_000_000_000,
                safety_reserve_monthly_cap_micro_inr=2_500_000_000,
                uat_shadow_monthly_cap_micro_inr=2_500_000_000,
                per_build_fuse_micro_inr=500_000_000,
                cold_start_seed_consumed=seed_consumed,
                updated_at_utc=datetime.now(timezone.utc),
            )
        return TenantWall4BudgetPartitionRecord(
            tenant_id=tenant_id,
            preset_code=str(r[0]),
            demand_monthly_cap_micro_inr=int(r[1]),
            supply_delta_monthly_cap_micro_inr=int(r[2]),
            safety_reserve_monthly_cap_micro_inr=int(r[3]),
            uat_shadow_monthly_cap_micro_inr=int(r[4]),
            per_build_fuse_micro_inr=int(r[5]),
            cold_start_seed_consumed=seed_consumed,
            updated_at_utc=r[6],
        )

    async def upsert_wall4_budget_partition_async(
        self,
        *,
        partition: TenantWall4BudgetPartitionRecord,
        actor_oid: UUID,
        reason: str,
    ) -> TenantWall4BudgetPartitionRecord:
        total = (
            partition.demand_monthly_cap_micro_inr
            + partition.supply_delta_monthly_cap_micro_inr
            + partition.safety_reserve_monthly_cap_micro_inr
            + partition.uat_shadow_monthly_cap_micro_inr
        )
        if total > 50_000_000_000:
            raise ValueError("WALL4_PARTITION_EXCEEDS_50K_INR_CEILING")
        if partition.uat_shadow_monthly_cap_micro_inr > 3_000_000_000:
            raise ValueError("WALL4_UAT_SUBCAP_EXCEEDS_3K_INR")
        now_utc = datetime.now(timezone.utc)
        norm_preset = (
            "SUPPLY_HEAVY_55_35_10"
            if partition.preset_code == "CATALOG_BUILD_55_35_10"
            else partition.preset_code
        )
        preset = (
            norm_preset
            if norm_preset
            in ("BALANCED_60_30_10", "DEMAND_HEAVY_70_25_5", "SUPPLY_HEAVY_55_35_10", "CUSTOM")
            else "CUSTOM"
        )
        sync_reason = (reason or f"WALL4_PARTITION_SYNC:{preset}").strip()[:400]
        async with tenant_scoped_tx(self._pool, partition.tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    INSERT INTO public.tenant_wall4_budget_partitions (
                        tenant_id, demand_monthly_cap_micro_inr,
                        supply_delta_monthly_cap_micro_inr,
                        safety_reserve_monthly_cap_micro_inr,
                        uat_shadow_monthly_cap_micro_inr,
                        per_build_fuse_micro_inr, preset_code,
                        updated_by_oid, updated_at_utc
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (tenant_id) DO UPDATE SET
                        demand_monthly_cap_micro_inr = EXCLUDED.demand_monthly_cap_micro_inr,
                        supply_delta_monthly_cap_micro_inr = EXCLUDED.supply_delta_monthly_cap_micro_inr,
                        safety_reserve_monthly_cap_micro_inr = EXCLUDED.safety_reserve_monthly_cap_micro_inr,
                        uat_shadow_monthly_cap_micro_inr = EXCLUDED.uat_shadow_monthly_cap_micro_inr,
                        per_build_fuse_micro_inr = EXCLUDED.per_build_fuse_micro_inr,
                        preset_code = EXCLUDED.preset_code,
                        updated_by_oid = EXCLUDED.updated_by_oid,
                        updated_at_utc = EXCLUDED.updated_at_utc
                    """,
                    (
                        partition.tenant_id,
                        partition.demand_monthly_cap_micro_inr,
                        partition.supply_delta_monthly_cap_micro_inr,
                        partition.safety_reserve_monthly_cap_micro_inr,
                        partition.uat_shadow_monthly_cap_micro_inr,
                        partition.per_build_fuse_micro_inr,
                        preset,
                        actor_oid,
                        now_utc,
                    ),
                )
                await cur.execute(
                    """
                    UPDATE public.demand_finops_envelopes
                       SET monthly_demand_ceiling_micro_inr = %s,
                           daily_demand_soft_cap_micro_inr = LEAST(daily_demand_soft_cap_micro_inr, %s),
                           shadow_canary_monthly_cap_micro_inr = LEAST(%s, %s),
                           updated_by_oid = %s,
                           update_reason = %s,
                           updated_at_utc = %s
                     WHERE tenant_id = %s
                    """,
                    (
                        partition.demand_monthly_cap_micro_inr,
                        partition.demand_monthly_cap_micro_inr,
                        partition.uat_shadow_monthly_cap_micro_inr,
                        partition.demand_monthly_cap_micro_inr,
                        actor_oid,
                        sync_reason,
                        now_utc,
                        partition.tenant_id,
                    ),
                )
                await cur.execute(
                    """
                    UPDATE public.supply_finops_budget_envelopes
                       SET cap_micro_inr = %s,
                           updated_by_finops_oid = %s,
                           updated_at_utc = %s
                     WHERE tenant_id = %s
                       AND envelope_kind = 'SUPPLY_MONTHLY_DELTA'
                    """,
                    (
                        partition.supply_delta_monthly_cap_micro_inr,
                        actor_oid,
                        now_utc,
                        partition.tenant_id,
                    ),
                )
        return TenantWall4BudgetPartitionRecord(
            tenant_id=partition.tenant_id,
            preset_code=preset,
            demand_monthly_cap_micro_inr=partition.demand_monthly_cap_micro_inr,
            supply_delta_monthly_cap_micro_inr=partition.supply_delta_monthly_cap_micro_inr,
            safety_reserve_monthly_cap_micro_inr=partition.safety_reserve_monthly_cap_micro_inr,
            uat_shadow_monthly_cap_micro_inr=partition.uat_shadow_monthly_cap_micro_inr,
            per_build_fuse_micro_inr=partition.per_build_fuse_micro_inr,
            cold_start_seed_consumed=partition.cold_start_seed_consumed,
            updated_at_utc=now_utc,
        )

    async def request_case_finops_extension_async(
        self,
        *,
        tenant_id: UUID,
        quote_case_uuid: UUID,
        requested_delta_micro_inr: int,
        justification: str,
        requester_oid: UUID,
        revision_label: str = "R0",
    ) -> DemandCaseFinOpsExtensionRequestRecord:
        req_id = uuid4()
        now_utc = datetime.now(timezone.utc)
        preferred_rev = (revision_label or "R0").strip()[:32] or "R0"
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT revision_label
                      FROM public.demand_quote_revisions
                     WHERE tenant_id = %s AND quote_case_uuid = %s
                     ORDER BY CASE WHEN revision_label = %s THEN 0 ELSE 1 END,
                              created_at_utc DESC
                     LIMIT 1
                    """,
                    (tenant_id, quote_case_uuid, preferred_rev),
                )
                rev_row = await cur.fetchone()
                rev_lbl = str(rev_row[0]) if rev_row else preferred_rev
                await cur.execute(
                    """
                    INSERT INTO public.demand_case_finops_extension_requests (
                        request_id, tenant_id, quote_case_uuid, revision_label,
                        requested_cap_micro_inr, requested_by_oid, justification,
                        request_status, created_at_utc
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, 'PENDING', %s)
                    """,
                    (
                        req_id,
                        tenant_id,
                        quote_case_uuid,
                        rev_lbl,
                        requested_delta_micro_inr,
                        requester_oid,
                        justification.strip()[:1000],
                        now_utc,
                    ),
                )
        return DemandCaseFinOpsExtensionRequestRecord(
            request_id=req_id,
            tenant_id=tenant_id,
            quote_case_uuid=quote_case_uuid,
            requested_delta_micro_inr=requested_delta_micro_inr,
            justification=justification.strip()[:1000],
            requester_oid=requester_oid,
            status="PENDING",
            created_at_utc=now_utc,
            revision_label=rev_lbl,
        )

    async def approve_case_finops_extension_async(
        self,
        *,
        tenant_id: UUID,
        quote_case_uuid: UUID,
        request_id: UUID | None,
        approved_delta_micro_inr: int,
        reason: str,
        approver_oid: UUID,
        worm_event_id: UUID | None = None,
    ) -> DemandCaseFinOpsExtensionRecord:
        ext_id = uuid4()
        now_utc = datetime.now(timezone.utc)
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT revision_label
                      FROM public.demand_quote_revisions
                     WHERE tenant_id = %s AND quote_case_uuid = %s
                     ORDER BY created_at_utc DESC
                     LIMIT 1
                    """,
                    (tenant_id, quote_case_uuid),
                )
                rev_row = await cur.fetchone()
                rev_lbl = str(rev_row[0]) if rev_row else "R0"
                if request_id is not None:
                    # The request being approved must exist, belong to this case and still be
                    # pending. It is locked so two approvals cannot both pass, and the extension
                    # is attached to the revision the request was raised for.
                    await cur.execute(
                        """
                        SELECT quote_case_uuid, request_status, revision_label
                          FROM public.demand_case_finops_extension_requests
                         WHERE tenant_id = %s AND request_id = %s
                           FOR UPDATE
                        """,
                        (tenant_id, request_id),
                    )
                    req_row = await cur.fetchone()
                    if req_row is None:
                        raise KeyError(f"FINOPS_EXTENSION_REQUEST_NOT_FOUND:{request_id}")
                    if str(req_row[0]) != str(quote_case_uuid):
                        raise ValueError(f"FINOPS_EXTENSION_REQUEST_CASE_MISMATCH:{request_id}")
                    if str(req_row[1]) != "PENDING":
                        raise RuntimeError(f"FINOPS_EXTENSION_REQUEST_ALREADY_DECIDED:{req_row[1]}")
                    if req_row[2]:
                        rev_lbl = str(req_row[2])
                await cur.execute(
                    """
                    INSERT INTO public.demand_case_finops_extensions (
                        extension_id, tenant_id, quote_case_uuid, revision_label,
                        additional_cap_micro_inr, approved_by_oid, reason_code,
                        worm_event_id, created_at_utc
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        ext_id,
                        tenant_id,
                        quote_case_uuid,
                        rev_lbl,
                        approved_delta_micro_inr,
                        approver_oid,
                        reason.strip()[:500],
                        worm_event_id,
                        now_utc,
                    ),
                )
                if request_id is not None:
                    await cur.execute(
                        """
                        UPDATE public.demand_case_finops_extension_requests
                           SET request_status = 'APPROVED',
                               decided_by_oid = %s,
                               decided_at_utc = %s
                         WHERE tenant_id = %s AND request_id = %s
                        """,
                        (approver_oid, now_utc, tenant_id, request_id),
                    )
        return DemandCaseFinOpsExtensionRecord(
            extension_id=ext_id,
            tenant_id=tenant_id,
            quote_case_uuid=quote_case_uuid,
            approved_delta_micro_inr=approved_delta_micro_inr,
            reason=reason.strip()[:500],
            approver_oid=approver_oid,
            worm_event_id=worm_event_id,
            created_at_utc=now_utc,
        )

    async def list_case_finops_extensions_ro_async(
        self,
        *,
        tenant_id: UUID,
        quote_case_uuid: UUID | None = None,
        limit: int = 50,
    ) -> tuple[
        tuple[DemandCaseFinOpsExtensionRecord, ...],
        tuple[DemandCaseFinOpsExtensionRequestRecord, ...],
    ]:
        eff_limit = max(1, min(200, int(limit)))
        async with tenant_scoped_tx(self._pool, tenant_id, read_only=True) as conn:
            async with conn.cursor() as cur:
                if quote_case_uuid is not None:
                    await cur.execute(
                        """
                        SELECT extension_id, quote_case_uuid, additional_cap_micro_inr,
                               reason_code, approved_by_oid, worm_event_id, created_at_utc
                          FROM public.demand_case_finops_extensions
                         WHERE tenant_id = %s AND quote_case_uuid = %s
                         ORDER BY created_at_utc DESC
                         LIMIT %s
                        """,
                        (tenant_id, quote_case_uuid, eff_limit),
                    )
                else:
                    await cur.execute(
                        """
                        SELECT extension_id, quote_case_uuid, additional_cap_micro_inr,
                               reason_code, approved_by_oid, worm_event_id, created_at_utc
                          FROM public.demand_case_finops_extensions
                         WHERE tenant_id = %s
                         ORDER BY created_at_utc DESC
                         LIMIT %s
                        """,
                        (tenant_id, eff_limit),
                    )
                ext_rows = await cur.fetchall()

                if quote_case_uuid is not None:
                    await cur.execute(
                        """
                        SELECT request_id, quote_case_uuid, requested_cap_micro_inr,
                               justification, requested_by_oid, request_status,
                               created_at_utc, revision_label
                          FROM public.demand_case_finops_extension_requests
                         WHERE tenant_id = %s AND quote_case_uuid = %s
                         ORDER BY created_at_utc DESC
                         LIMIT %s
                        """,
                        (tenant_id, quote_case_uuid, eff_limit),
                    )
                else:
                    await cur.execute(
                        """
                        SELECT request_id, quote_case_uuid, requested_cap_micro_inr,
                               justification, requested_by_oid, request_status,
                               created_at_utc, revision_label
                          FROM public.demand_case_finops_extension_requests
                         WHERE tenant_id = %s
                         ORDER BY created_at_utc DESC
                         LIMIT %s
                        """,
                        (tenant_id, eff_limit),
                    )
                req_rows = await cur.fetchall()

        exts = tuple(
            DemandCaseFinOpsExtensionRecord(
                extension_id=UUID(str(r[0])),
                tenant_id=tenant_id,
                quote_case_uuid=UUID(str(r[1])),
                approved_delta_micro_inr=int(r[2]),
                reason=str(r[3]),
                approver_oid=UUID(str(r[4])),
                worm_event_id=UUID(str(r[5])) if r[5] else None,
                created_at_utc=r[6],
            )
            for r in ext_rows
        )
        reqs = tuple(
            DemandCaseFinOpsExtensionRequestRecord(
                request_id=UUID(str(r[0])),
                tenant_id=tenant_id,
                quote_case_uuid=UUID(str(r[1])),
                requested_delta_micro_inr=int(r[2]),
                justification=str(r[3]),
                requester_oid=UUID(str(r[4])),
                status=str(r[5]),
                created_at_utc=r[6],
                revision_label=str(r[7] or "R0"),
            )
            for r in req_rows
        )
        return exts, reqs

    async def get_ops_pulse_summary_ro_async(
        self,
        *,
        tenant_id: UUID,
    ) -> PlatformOpsPulseSummaryRecord:
        part = await self.get_wall4_budget_partition_ro_async(tenant_id=tenant_id)
        ceiling = (
            part.demand_monthly_cap_micro_inr
            + part.supply_delta_monthly_cap_micro_inr
            + part.safety_reserve_monthly_cap_micro_inr
            + part.uat_shadow_monthly_cap_micro_inr
        )
        async with tenant_scoped_tx(self._pool, tenant_id, read_only=True) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT
                        (SELECT COUNT(*) FROM public.demand_quote_cases WHERE tenant_id = %s),
                        (SELECT COUNT(*) FROM public.demand_rfq_jobs WHERE tenant_id = %s AND status IN ('QUEUED', 'RUNNING')),
                        (SELECT COALESCE(GREATEST(0, FLOOR(EXTRACT(EPOCH FROM (NOW() - MIN(created_at))))::BIGINT), 0)
                           FROM public.demand_rfq_jobs WHERE tenant_id = %s AND status = 'QUEUED'),
                        (SELECT COUNT(*) FROM public.supply_governance_proposals WHERE tenant_id = %s AND proposal_status = 'PENDING_COUNTERSIGN'),
                        (SELECT COUNT(*) FROM public.platform_sync_daemons WHERE tenant_id = %s AND daemon_status = 'ACTIVE'),
                        (SELECT COUNT(*) FROM public.platform_sync_daemons WHERE tenant_id = %s AND daemon_status <> 'ACTIVE'),
                        (SELECT COUNT(*) FROM public.sync_daemon_dead_letters
                          WHERE tenant_id = %s AND resolved_status = 'OPEN'
                            AND created_at_utc >= NOW() - INTERVAL '24 hours'),
                        (SELECT COALESCE(is_braked, FALSE) FROM public.supply_compilation_brake_state WHERE tenant_id = %s),
                        (SELECT COALESCE(safety_revocation_seq, 0) FROM public.supply_compilation_brake_state WHERE tenant_id = %s),
                        (SELECT COUNT(*) FROM public.supply_catalog_feedback_notes WHERE tenant_id = %s AND triage_status = 'OPEN_IN_STEWARD_INBOX'),
                        (SELECT btrim(merkle_root_sha256) FROM public.supply_cartridge_epochs
                          WHERE tenant_id = %s AND active_flag = TRUE
                          ORDER BY sealed_at_utc DESC LIMIT 1),
                        (SELECT COALESCE(SUM(billed_cost_micro_inr), 0) FROM public.finops_usage_ledger
                          WHERE tenant_id = %s
                            AND cache_disposition = 'BILLED_CLOUD_CALL'
                            AND recorded_at >= (date_trunc('month', NOW() AT TIME ZONE 'UTC') AT TIME ZONE 'UTC')),
                        (SELECT trace_detail_level FROM public.tenant_trace_runtime_controls WHERE tenant_id = %s)
                    """,
                    (tenant_id,) * 13,
                )
                r = await cur.fetchone()
        lvl_str = str(r[12]) if (r and r[12]) else TraceDetailLevel.FULL_DIFFS.value
        epoch_sha = str(r[10]).strip() if (r and r[10]) else None
        return PlatformOpsPulseSummaryRecord(
            tenant_id=tenant_id,
            active_demand_cases_count=int((r[0] if r else 0) or 0),
            queued_demand_jobs_count=int((r[1] if r else 0) or 0),
            oldest_queued_job_age_seconds=int((r[2] if r else 0) or 0),
            pending_safety_proposals_count=int((r[3] if r else 0) or 0),
            active_daemons_count=int((r[4] if r else 0) or 0),
            paused_or_revoked_daemons_count=int((r[5] if r else 0) or 0),
            dead_letter_count_24h=int((r[6] if r else 0) or 0),
            supply_brake_engaged=bool(r[7]) if r and r[7] is not None else False,
            safety_revocation_seq=int((r[8] if r else 0) or 0),
            supply_pending_triage_count=int((r[9] if r else 0) or 0),
            supply_active_epoch_sha=epoch_sha,
            monthly_spend_micro_inr=int((r[11] if r else 0) or 0),
            monthly_ceiling_micro_inr=ceiling,
            trace_detail_level=TraceDetailLevel(lvl_str),
            computed_at_utc=datetime.now(timezone.utc),
        )

    async def load_legal_hold_frozen_snapshot_ro_async(
        self,
        *,
        tenant_id: UUID,
        snapshot_id: UUID,
    ) -> LegalHoldFrozenSnapshotRecord | None:
        async with tenant_scoped_tx(self._pool, tenant_id, read_only=True) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT s.snapshot_id, s.quote_case_uuid, s.revision_label, s.turn_seq,
                           s.kernel_git_sha, s.cartridge_merkle_root,
                           s.demand_evidence_merkle_root,
                           s.lifted_symbolic_envelope_merkle_root,
                           s.calibration_map_sha256, s.v_live_sealed,
                           s.compliance_and_scope_envelope_sha256,
                           s.authority_grant_chain_sha256,
                           s.prev_worm_chain_sha256, s.kleppmann_fencing_token,
                           s.reproducibility_vector_sha256, s.snapshot_sha256,
                           s.worm_chain_sha256, s.notary_key_id,
                           s.notary_key_role_scope, s.notary_ed25519_sig_hex,
                           s.pinned_activation_seq, s.issued_at_utc,
                           s.validity_expires_at_utc, s.lifted_envelope_claim_blob_uri,
                           k.public_key_hex, k.is_active, k.activated_at_utc,
                           k.retired_at_utc, k.compromised_revoked_at_utc, k.key_role_scope
                      FROM public.demand_frozen_quote_snapshots AS s
                      JOIN public.notary_public_keys AS k
                        ON k.key_id = s.notary_key_id
                       AND k.tenant_id = s.tenant_id
                     WHERE s.tenant_id = %s
                       AND s.snapshot_id = %s
                     LIMIT 1
                    """,
                    (tenant_id, snapshot_id),
                )
                r = await cur.fetchone()
        if r is None:
            return None
        v_raw = r[9] or ()
        v_sealed = (
            int(v_raw[0]),
            int(v_raw[1]),
            int(v_raw[2]),
            int(v_raw[3]),
            int(v_raw[4]),
            int(v_raw[5]),
            int(v_raw[6]),
        )
        repro_vec = CryptographicReproducibilityVector(
            kernel_git_sha=str(r[4]).strip().lower(),
            cartridge_merkle_root=str(r[5]).strip().lower(),
            demand_evidence_merkle_root=str(r[6]).strip().lower(),
            lifted_symbolic_envelope_merkle_root=str(r[7]).strip().lower(),
            calibration_map_sha256=str(r[8]).strip().lower(),
            v_live_sealed=v_sealed,
            compliance_and_scope_envelope_sha256=str(r[10]).strip().lower(),
            authority_grant_chain_sha256=str(r[11]).strip().lower(),
            prev_worm_chain_sha256=str(r[12]).strip().lower(),
            kleppmann_fencing_token=int(r[13]),
        )
        key_rec = NotaryPublicKeyRecord(
            key_id=str(r[17]).strip(),
            tenant_id=str(tenant_id),
            public_key_hex=str(r[24]).strip().lower(),
            is_active=bool(r[25]),
            activated_at_utc=r[26].isoformat() if hasattr(r[26], "isoformat") else str(r[26]),
            retired_at_utc=(
                r[27].isoformat()
                if r[27] is not None and hasattr(r[27], "isoformat")
                else (str(r[27]) if r[27] is not None else None)
            ),
            compromised_revoked_at_utc=(
                r[28].isoformat()
                if r[28] is not None and hasattr(r[28], "isoformat")
                else (str(r[28]) if r[28] is not None else None)
            ),
            key_role_scope=str(r[29] or "WORKBENCH_GOVERNANCE"),
        )
        return LegalHoldFrozenSnapshotRecord(
            snapshot_id=UUID(str(r[0])),
            tenant_id=tenant_id,
            quote_case_uuid=UUID(str(r[1])),
            revision_label=str(r[2]),
            turn_seq=int(r[3]),
            repro_vector=repro_vec,
            reproducibility_vector_sha256=str(r[14]).strip().lower(),
            snapshot_sha256=str(r[15]).strip().lower(),
            worm_chain_sha256=str(r[16]).strip().lower(),
            notary_key_id=str(r[17]).strip(),
            notary_key_role_scope=str(r[18]).strip(),
            notary_public_key_hex=key_rec.public_key_hex,
            notary_key_lifecycle_state=key_rec.lifecycle_state,
            notary_ed25519_sig_hex=str(r[19]).strip().lower(),
            pinned_activation_seq=int(r[20]),
            issued_at_utc=r[21],
            validity_expires_at_utc=r[22],
            lifted_envelope_claim_blob_uri=str(r[23]).strip(),
            retention_policy_years=3,
            notary_algorithm="Ed25519+RFC8785-JCS",
        )


__all__ = [
    "PgPlatformOpsRoutingAndBudgetRepository",
    "PgPlatformSyncDaemonRepository",
]

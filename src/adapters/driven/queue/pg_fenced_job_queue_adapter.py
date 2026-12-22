"""PostgreSQL 16 `SKIP LOCKED` & In-Memory Fenced Job Queue + `Weak-ETag` Delta Adapter (`CA-03`).

Coordinates (`RULE-03`):
- [Row 1: System of Record + Row 3: System of State & Flow x Col 1: Native PostgreSQL 16 Partial/Covering-Indexed Tables]
- Is It a Sidecar?: NO (`0` extra Redis/Service-Bus broker daemons; runs inside `tenant_scoped_tx` under
  `SET LOCAL ROLE quotation_app_runtime` + `NOBYPASSRLS` over `:6432`/`:5432` transaction pool).

Guardrails Enforced (`G-Test 1` & `G-Test 5`):
1. Atomic `FOR UPDATE SKIP LOCKED` claim bumping `lease_token = lease_token + 1` in `< 5 ms`, releasing the DB
   connection immediately before any external work (`INV-4.3`).
2. Pre-Side-Effect & Progress-Coupled Sliding Lease Fence (`assert_and_renew_lease_fence`):
   - Rejects `step_elapsed_seconds > max_step_wall_seconds` (`180s`) with `StepWallCeilingExceededError` (zero poll livelock).
   - Verifies `(job_id, lease_token)` AND `lease_expires_at > NOW()` before external paid OCR/Blob I/O; raises
     `StaleLeaseFencedError` (`409`) if expired or reclaimed (`0` duplicate S0 API spend!).
   - Slides `lease_expires_at = NOW() + 90s` forward when work progress (`completed_units`) or foreground liveness
     (`>= 30s` elapsed) is proved (`0` blind background heartbeat threads).
3. `3`-Attempt Poison Sweeper (`attempt_count >= max_attempts -> DEAD_LETTER_STEWARD_ALERT`).
4. `< 2 ms` Covering-Index `Weak-ETag` (`304 Not Modified`) + `since_seq` delta slice (`Q-S1P-12`).
"""

from __future__ import annotations

import asyncio
from dataclasses import replace
from datetime import datetime, timedelta, timezone
import json
from typing import Any, Callable
from uuid import UUID, uuid4

from src.adapters.driven.db.pg_pool import (
    require_pg_pool,
    role_scoped_read_tx,
    tenant_scoped_read_tx,
    tenant_scoped_tx,
)
from src.core.contexts.platform_operations.fenced_job_lease_policy import (
    BatchExecutionMode,
    BatchProgressCounts,
    BatchProgressSnapshot,
    EnqueueBatchInput,
    FencedJobRecord,
    FencedJobStatus,
    FencedLeaseReceipt,
    IN_FLIGHT_JOB_STATUSES,
    LeaseFencePolicy,
    SlidingLeaseGuardDisposition,
    StaleLeaseFencedError,
    StepWallCeilingExceededError,
    compute_batch_weak_etag,
    evaluate_sliding_lease_guard,
)
from src.core.ports.driven.fenced_job_queue_ports import PlatformFencedJobQueuePort


def _iso_utc(dt: Any) -> str:
    if dt is None:
        return ""
    if hasattr(dt, "isoformat"):
        return str(dt.isoformat())
    return str(dt)


def _row_to_job_record(r: tuple[Any, ...]) -> FencedJobRecord:
    raw_summary = r[19]
    summary_dict = json.loads(raw_summary) if isinstance(raw_summary, str) else dict(raw_summary or {})
    return FencedJobRecord(
        job_id=str(r[0]),
        batch_id=str(r[1]),
        tenant_id=str(r[2]),
        item_index=int(r[3]),
        item_label=str(r[4]),
        source_kind=str(r[5]),
        file_sha256=str(r[6]).strip().lower(),
        claim_check_uri=str(r[7]) if r[7] is not None else None,
        status=str(r[8]),
        priority=int(r[9]),
        lease_owner=str(r[10]) if r[10] is not None else None,
        lease_token=int(r[11]),
        lease_expires_at_utc=_iso_utc(r[12]) if r[12] is not None else None,
        attempt_count=int(r[13]),
        max_attempts=int(r[14]),
        completed_units=int(r[15]),
        total_units=int(r[16]),
        progress_seq=int(r[17]),
        w3c_traceparent=str(r[18]),
        result_summary=summary_dict,
        simulated_behavior=str(r[20]),
        last_error_code=str(r[21]) if r[21] is not None else None,
        updated_at_utc=_iso_utc(r[22]),
    )


_SELECT_JOB_COLS = """
    job_id, batch_id, tenant_id, item_index, item_label, source_kind,
    trim(file_sha256), claim_check_uri, status, priority,
    lease_owner, lease_token, lease_expires_at,
    attempt_count, max_attempts, completed_units, total_units,
    progress_seq, w3c_traceparent, result_summary_json,
    simulated_behavior, last_error_code, updated_at_utc
"""


class PostgresFencedJobQueueAdapter(PlatformFencedJobQueuePort):
    """Production PostgreSQL 16 `SKIP LOCKED` queue & `Weak-ETag` progress adapter (`NOBYPASSRLS`)."""

    def __init__(self, pool: Any) -> None:
        self._pool = require_pg_pool(pool, owner="PostgresFencedJobQueueAdapter")

    async def list_active_tenant_ids(self) -> tuple[UUID, ...]:
        """Lists active tenants (`001` grants `SELECT ON tenants` to `quotation_app_runtime`)."""
        async with role_scoped_read_tx(self._pool) as conn:
            async with conn.cursor() as cur:
                await cur.execute("SELECT to_regclass('public.tenants') IS NOT NULL")
                exists = await cur.fetchone()
                if not exists or not exists[0]:
                    return ()
                await cur.execute("SELECT tenant_id FROM tenants WHERE is_active = TRUE ORDER BY created_at_utc ASC")
                rows = await cur.fetchall()
                return tuple(UUID(str(r[0])) for r in rows)

    async def enqueue_batch(
        self,
        batch_input: EnqueueBatchInput,
    ) -> tuple[str, tuple[FencedJobRecord, ...]]:
        if not batch_input.items:
            raise ValueError("EnqueueBatchInput.items must contain at least 1 item.")

        inserted_jobs: list[FencedJobRecord] = []
        async with tenant_scoped_tx(self._pool, batch_input.tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    INSERT INTO platform_job_batches (
                        batch_id, tenant_id, created_by_oid, created_by_display,
                        batch_kind, batch_label, total_jobs, execution_mode, w3c_traceparent
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        str(batch_input.batch_id),
                        str(batch_input.tenant_id),
                        str(batch_input.created_by_oid),
                        batch_input.created_by_display,
                        batch_input.batch_kind,
                        batch_input.batch_label,
                        len(batch_input.items),
                        batch_input.execution_mode.value,
                        batch_input.w3c_traceparent,
                    ),
                )

                for item in batch_input.items:
                    job_uuid = uuid4()
                    await cur.execute(
                        f"""
                        INSERT INTO platform_fenced_jobs (
                            job_id, batch_id, tenant_id, item_index, item_label, source_kind,
                            file_sha256, claim_check_uri, status, priority,
                            max_attempts, completed_units, total_units,
                            w3c_traceparent, simulated_behavior
                        )
                        VALUES (
                            %s, %s, %s, %s, %s, %s,
                            %s, %s, 'QUEUED', %s,
                            %s, 0, %s,
                            %s, %s
                        )
                        RETURNING {_SELECT_JOB_COLS}
                        """,
                        (
                            str(job_uuid),
                            str(batch_input.batch_id),
                            str(batch_input.tenant_id),
                            int(item.item_index),
                            item.item_label,
                            item.source_kind,
                            item.file_sha256.lower(),
                            item.claim_check_uri,
                            int(item.priority),
                            int(batch_input.max_attempts),
                            max(1, int(item.total_units)),
                            batch_input.w3c_traceparent,
                            item.simulated_behavior.value,
                        ),
                    )
                    row = await cur.fetchone()
                    if row is not None:
                        inserted_jobs.append(_row_to_job_record(row))

        return str(batch_input.batch_id), tuple(inserted_jobs)

    async def sweep_expired_poison_jobs_to_dead_letter(
        self,
        tenant_id: UUID,
    ) -> int:
        """Moves expired `attempt_count >= max_attempts` jobs to `DEAD_LETTER_STEWARD_ALERT` (`Q-S1P-01 § 4.2`)."""
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    UPDATE platform_fenced_jobs
                    SET status          = 'DEAD_LETTER_STEWARD_ALERT',
                        lease_owner     = NULL,
                        lease_expires_at = NULL,
                        last_error_code = COALESCE(last_error_code, 'LEASE_EXPIRED_MAX_ATTEMPTS_EXCEEDED'),
                        progress_seq    = nextval('supply_job_progress_seq'),
                        updated_at_utc  = NOW()
                    WHERE tenant_id = %s
                      AND (
                            (status = 'LEASED_RUNNING' AND lease_expires_at < NOW() AND attempt_count >= max_attempts)
                            OR (status = 'QUEUED' AND attempt_count >= max_attempts)
                          )
                    RETURNING job_id
                    """,
                    (str(tenant_id),),
                )
                swept = await cur.fetchall()
                return len(swept)

    async def claim_next_fenced_job(
        self,
        tenant_id: UUID,
        *,
        worker_id: str,
        lease_ttl_seconds: int = 90,
        batch_id_filter: UUID | None = None,
        execution_mode_filter: BatchExecutionMode | None = None,
    ) -> FencedJobRecord | None:
        await self.sweep_expired_poison_jobs_to_dead_letter(tenant_id)

        batch_clause = "AND batch_id = %s" if batch_id_filter is not None else ""
        if execution_mode_filter == BatchExecutionMode.KEDA_ACA_JOB:
            # `μ M6-FS3 #2`: KEDA claims `KEDA_ACA_JOB` batches + rescues `> 90s` stale `INSTANT_DRAIN` orphans!
            mode_clause = (
                "AND EXISTS ("
                "SELECT 1 FROM platform_job_batches b "
                "WHERE b.tenant_id = platform_fenced_jobs.tenant_id "
                "AND b.batch_id = platform_fenced_jobs.batch_id "
                "AND (b.execution_mode = %s OR (b.execution_mode = 'INSTANT_DRAIN' "
                "AND platform_fenced_jobs.updated_at_utc < NOW() - INTERVAL '90 seconds'))"
                ")"
            )
        elif execution_mode_filter is not None:
            mode_clause = (
                "AND EXISTS ("
                "SELECT 1 FROM platform_job_batches b "
                "WHERE b.tenant_id = platform_fenced_jobs.tenant_id "
                "AND b.batch_id = platform_fenced_jobs.batch_id "
                "AND b.execution_mode = %s"
                ")"
            )
        else:
            mode_clause = ""
        params_select: list[Any] = [str(tenant_id)]
        if batch_id_filter is not None:
            params_select.append(str(batch_id_filter))
        if execution_mode_filter is not None:
            params_select.append(execution_mode_filter.value)

        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    f"""
                    WITH next_job AS (
                        SELECT job_id
                        FROM platform_fenced_jobs
                        WHERE tenant_id = %s
                          {batch_clause}
                          {mode_clause}
                          AND (
                                status = 'QUEUED'
                                OR (status = 'LEASED_RUNNING' AND lease_expires_at < NOW())
                              )
                          AND attempt_count < max_attempts
                        ORDER BY priority DESC, created_at_utc ASC, item_index ASC
                        FOR UPDATE SKIP LOCKED
                        LIMIT 1
                    )
                    UPDATE platform_fenced_jobs j
                    SET status           = 'LEASED_RUNNING',
                        lease_owner      = %s,
                        lease_token      = j.lease_token + 1,
                        lease_expires_at = NOW() + make_interval(secs => %s),
                        step_started_at  = NOW(),
                        last_progress_at = NOW(),
                        attempt_count    = j.attempt_count + 1,
                        progress_seq     = nextval('supply_job_progress_seq'),
                        updated_at_utc   = NOW()
                    FROM next_job
                    WHERE j.job_id = next_job.job_id
                    RETURNING
                        j.job_id, j.batch_id, j.tenant_id, j.item_index, j.item_label, j.source_kind,
                        trim(j.file_sha256), j.claim_check_uri, j.status, j.priority,
                        j.lease_owner, j.lease_token, j.lease_expires_at,
                        j.attempt_count, j.max_attempts, j.completed_units, j.total_units,
                        j.progress_seq, j.w3c_traceparent, j.result_summary_json,
                        j.simulated_behavior, j.last_error_code, j.updated_at_utc
                    """,
                    tuple(params_select + [worker_id, max(10, int(lease_ttl_seconds))]),
                )
                row = await cur.fetchone()
                if row is None:
                    return None
                return _row_to_job_record(row)

    async def assert_and_renew_lease_fence(
        self,
        tenant_id: UUID,
        *,
        job_id: UUID,
        lease_token: int,
        step_elapsed_seconds: int = 0,
        completed_units: int | None = None,
        policy: LeaseFencePolicy = LeaseFencePolicy(),
    ) -> FencedLeaseReceipt:
        if step_elapsed_seconds > policy.max_step_wall_seconds:
            raise StepWallCeilingExceededError(
                f"STEP_WALL_CEILING_EXCEEDED: job_id={job_id} step_elapsed={step_elapsed_seconds}s > "
                f"{policy.max_step_wall_seconds}s cap."
            )

        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT
                        lease_token,
                        status,
                        completed_units,
                        progress_seq,
                        COALESCE(EXTRACT(EPOCH FROM (lease_expires_at - NOW()))::INT, -1) AS rem_sec,
                        COALESCE(EXTRACT(EPOCH FROM (NOW() - COALESCE(last_progress_at, updated_at_utc)))::INT, 0) AS since_touch_sec
                    FROM platform_fenced_jobs
                    WHERE tenant_id = %s AND job_id = %s
                    FOR UPDATE
                    """,
                    (str(tenant_id), str(job_id)),
                )
                cur_row = await cur.fetchone()
                if cur_row is None:
                    raise StaleLeaseFencedError(f"409_STALE_LEASE_FENCED: job '{job_id}' not found for tenant.")

                db_token = int(cur_row[0])
                db_status = str(cur_row[1])
                db_done = int(cur_row[2])
                db_seq = int(cur_row[3])
                rem_sec = int(cur_row[4])
                since_touch_sec = max(0, int(cur_row[5]))

                if db_status != FencedJobStatus.LEASED_RUNNING.value or db_token != int(lease_token):
                    raise StaleLeaseFencedError(
                        f"409_STALE_LEASE_FENCED: worker presented lease_token={lease_token}, "
                        f"but DB has (status={db_status}, lease_token={db_token})."
                    )

                disposition = evaluate_sliding_lease_guard(
                    lease_remaining_seconds=rem_sec,
                    elapsed_since_last_touch_seconds=since_touch_sec,
                    step_elapsed_seconds=step_elapsed_seconds,
                    policy=policy,
                )
                if disposition == SlidingLeaseGuardDisposition.REJECT_STEP_WALL_EXCEEDED:
                    raise StepWallCeilingExceededError(
                        f"STEP_WALL_CEILING_EXCEEDED: step_elapsed={step_elapsed_seconds}s > {policy.max_step_wall_seconds}s."
                    )
                if disposition == SlidingLeaseGuardDisposition.REJECT_LEASE_EXPIRED:
                    raise StaleLeaseFencedError(
                        f"409_STALE_LEASE_FENCED: lease_token={lease_token} expired ({rem_sec}s remaining) before I/O."
                    )

                units_advanced = completed_units is not None and int(completed_units) > db_done
                should_renew = (
                    disposition == SlidingLeaseGuardDisposition.RENEW_SLIDING_LEASE or units_advanced
                )

                if not should_renew:
                    return FencedLeaseReceipt(
                        job_id=str(job_id),
                        lease_token=db_token,
                        progress_seq=db_seq,
                        completed_units=db_done,
                        lease_remaining_seconds=rem_sec,
                        renewed=False,
                    )

                next_done = max(db_done, int(completed_units)) if completed_units is not None else db_done
                await cur.execute(
                    """
                    UPDATE platform_fenced_jobs
                    SET lease_expires_at = NOW() + make_interval(secs => %s),
                        completed_units  = %s,
                        last_progress_at = NOW(),
                        step_started_at  = CASE WHEN %s THEN NOW() ELSE step_started_at END,
                        progress_seq     = CASE WHEN %s THEN nextval('supply_job_progress_seq') ELSE progress_seq END,
                        updated_at_utc   = NOW()
                    WHERE tenant_id = %s
                      AND job_id = %s
                      AND status = 'LEASED_RUNNING'
                      AND lease_token = %s
                    RETURNING progress_seq, completed_units, EXTRACT(EPOCH FROM (lease_expires_at - NOW()))::INT
                    """,
                    (
                        int(policy.lease_ttl_seconds),
                        next_done,
                        bool(units_advanced),
                        bool(units_advanced),
                        str(tenant_id),
                        str(job_id),
                        int(lease_token),
                    ),
                )
                upd = await cur.fetchone()
                if upd is None:
                    raise StaleLeaseFencedError(
                        f"409_STALE_LEASE_FENCED: concurrent lease supersession on job {job_id}."
                    )
                return FencedLeaseReceipt(
                    job_id=str(job_id),
                    lease_token=db_token,
                    progress_seq=int(upd[0]),
                    completed_units=int(upd[1]),
                    lease_remaining_seconds=int(upd[2]),
                    renewed=True,
                )

    async def complete_fenced_job(
        self,
        tenant_id: UUID,
        *,
        job_id: UUID,
        lease_token: int,
        completed_units: int,
        result_summary: dict[str, Any] | None = None,
    ) -> FencedJobRecord:
        summary_json = json.dumps(result_summary or {}, sort_keys=True)
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    f"""
                    UPDATE platform_fenced_jobs
                    SET status              = 'SUCCEEDED',
                        completed_units     = GREATEST(completed_units, %s),
                        lease_expires_at    = NULL,
                        last_progress_at    = NOW(),
                        progress_seq        = nextval('supply_job_progress_seq'),
                        result_summary_json = %s::jsonb,
                        updated_at_utc      = NOW()
                    WHERE tenant_id = %s
                      AND job_id = %s
                      AND status = 'LEASED_RUNNING'
                      AND lease_token = %s
                    RETURNING {_SELECT_JOB_COLS}
                    """,
                    (
                        int(completed_units),
                        summary_json,
                        str(tenant_id),
                        str(job_id),
                        int(lease_token),
                    ),
                )
                row = await cur.fetchone()
                if row is None:
                    raise StaleLeaseFencedError(
                        f"409_STALE_LEASE_FENCED: stale worker (lease_token={lease_token}) blocked from completing job {job_id}!"
                    )
                return _row_to_job_record(row)

    async def record_fenced_job_failure(
        self,
        tenant_id: UUID,
        *,
        job_id: UUID,
        lease_token: int,
        error_code: str,
    ) -> FencedJobRecord:
        clean_err = (error_code or "WORKER_STEP_FAILURE").strip()[:160]
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    f"""
                    UPDATE platform_fenced_jobs
                    SET status           = CASE
                                               WHEN attempt_count >= max_attempts THEN 'DEAD_LETTER_STEWARD_ALERT'
                                               ELSE 'QUEUED'
                                           END,
                        lease_owner      = NULL,
                        lease_expires_at = NULL,
                        last_error_code  = %s,
                        progress_seq     = nextval('supply_job_progress_seq'),
                        updated_at_utc   = NOW()
                    WHERE tenant_id = %s
                      AND job_id = %s
                      AND status = 'LEASED_RUNNING'
                      AND lease_token = %s
                    RETURNING {_SELECT_JOB_COLS}
                    """,
                    (clean_err, str(tenant_id), str(job_id), int(lease_token)),
                )
                row = await cur.fetchone()
                if row is None:
                    raise StaleLeaseFencedError(
                        f"409_STALE_LEASE_FENCED: stale worker (lease_token={lease_token}) blocked on failure update for {job_id}!"
                    )
                return _row_to_job_record(row)

    async def query_batch_progress(
        self,
        tenant_id: UUID,
        *,
        batch_id: UUID,
        since_seq: int = 0,
        if_none_match: str | None = None,
    ) -> BatchProgressSnapshot | None:
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute("SELECT to_regclass('public.platform_job_batches') IS NOT NULL")
                exists_row = await cur.fetchone()
                if not exists_row or not exists_row[0]:
                    return None

                await cur.execute(
                    """
                    SELECT batch_label, execution_mode, created_by_display, created_at_utc
                    FROM platform_job_batches
                    WHERE tenant_id = %s AND batch_id = %s
                    """,
                    (str(tenant_id), str(batch_id)),
                )
                b_row = await cur.fetchone()
                if b_row is None:
                    return None

                await cur.execute(
                    """
                    SELECT
                        COALESCE(MAX(progress_seq), 0) AS max_seq,
                        COUNT(*) AS total_jobs,
                        COUNT(*) FILTER (WHERE status IN ('QUEUED', 'LEASED_RUNNING')) AS in_flight_count,
                        COUNT(*) FILTER (WHERE status = 'QUEUED') AS queued_count,
                        COUNT(*) FILTER (WHERE status = 'LEASED_RUNNING') AS leased_running_count,
                        COUNT(*) FILTER (WHERE status = 'SUCCEEDED') AS succeeded_count,
                        COUNT(*) FILTER (WHERE status = 'AWAITING_STEWARD_TRIAGE') AS awaiting_triage_count,
                        COUNT(*) FILTER (WHERE status = 'DEAD_LETTER_STEWARD_ALERT') AS dead_letter_count
                    FROM platform_fenced_jobs
                    WHERE tenant_id = %s AND batch_id = %s
                    """,
                    (str(tenant_id), str(batch_id)),
                )
                s_row = await cur.fetchone()
                assert s_row is not None
                max_seq = int(s_row[0])
                total_jobs = int(s_row[1])
                in_flight = int(s_row[2])
                counts = BatchProgressCounts(
                    total=total_jobs,
                    in_flight=in_flight,
                    queued=int(s_row[3]),
                    leased_running=int(s_row[4]),
                    succeeded=int(s_row[5]),
                    awaiting_triage=int(s_row[6]),
                    dead_letter_errors=int(s_row[7]),
                )
                etag = compute_batch_weak_etag(batch_id, max_seq, in_flight)
                if if_none_match and if_none_match.strip() == etag and since_seq > 0:
                    return BatchProgressSnapshot(
                        batch_id=str(batch_id),
                        tenant_id=str(tenant_id),
                        batch_label=str(b_row[0]),
                        execution_mode=str(b_row[1]),
                        created_by_display=str(b_row[2]),
                        created_at_utc=_iso_utc(b_row[3]),
                        cursor_seq=max_seq,
                        weak_etag=etag,
                        quiescent=(in_flight == 0),
                        not_modified_304=True,
                        counts=counts,
                        changed_jobs=(),
                    )

                # `μ M6-FS3 #3`: Inline all batch rows on terminal `in_flight == 0` tick (`0` extra `?since_seq=0` RTT!)
                effective_since_seq = 0 if in_flight == 0 else max(0, int(since_seq))
                await cur.execute(
                    f"""
                    SELECT {_SELECT_JOB_COLS}
                    FROM platform_fenced_jobs
                    WHERE tenant_id = %s
                      AND batch_id = %s
                      AND progress_seq > %s
                    ORDER BY item_index ASC
                    """,
                    (str(tenant_id), str(batch_id), effective_since_seq),
                )
                delta_rows = await cur.fetchall()

        return BatchProgressSnapshot(
            batch_id=str(batch_id),
            tenant_id=str(tenant_id),
            batch_label=str(b_row[0]),
            execution_mode=str(b_row[1]),
            created_by_display=str(b_row[2]),
            created_at_utc=_iso_utc(b_row[3]),
            cursor_seq=max_seq,
            weak_etag=etag,
            quiescent=(in_flight == 0),
            not_modified_304=False,
            counts=counts,
            changed_jobs=tuple(_row_to_job_record(r) for r in delta_rows),
        )

    async def get_latest_batch_id(
        self,
        tenant_id: UUID,
    ) -> str | None:
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute("SELECT to_regclass('public.platform_job_batches') IS NOT NULL")
                exists_row = await cur.fetchone()
                if not exists_row or not exists_row[0]:
                    return None
                await cur.execute(
                    """
                    SELECT batch_id
                    FROM platform_job_batches
                    WHERE tenant_id = %s
                    ORDER BY created_at_utc DESC
                    LIMIT 1
                    """,
                    (str(tenant_id),),
                )
                row = await cur.fetchone()
                return str(row[0]) if row else None

    async def record_consumer_inbox_receipt(
        self,
        tenant_id: UUID,
        *,
        consumer_group: str,
        event_idempotency_key: str,
        outbox_seq: int,
        outcome_status: str = "APPLIED_DELTA",
    ) -> bool:
        """Returns `True` on first processing, `False` if already processed (`Q-S1P-14` idempotency fence)."""
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    INSERT INTO supply_consumer_inbox (
                        consumer_group, event_idempotency_key, tenant_id, outbox_seq, outcome_status
                    )
                    VALUES (%s, %s, %s, %s, %s)
                    ON CONFLICT (consumer_group, event_idempotency_key) DO NOTHING
                    RETURNING event_idempotency_key
                    """,
                    (
                        consumer_group.strip(),
                        event_idempotency_key.strip().lower(),
                        str(tenant_id),
                        int(outbox_seq),
                        outcome_status,
                    ),
                )
                inserted = await cur.fetchone()
                return inserted is not None

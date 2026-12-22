"""Single-Mode PostgreSQL 16 Demand Fenced Job Queue & Weak-ETag Progress Adapter (`039`, `060`).

Coordinates (`RULE-03`):
- [Row 1: System of Record + Row 3: System of State & Flow x Col 1: PostgreSQL 16 `SKIP LOCKED` Tables]
- Is It a Sidecar?: NO (executes atomic `FOR UPDATE SKIP LOCKED` claims with `> 90s` `INSTANT_DRAIN`
  orphan rescue over `public.demand_rfq_jobs`, appends WORM cursors to `public.demand_job_progress_events`
  using `public.demand_job_progress_seq`, records idempotent consumer receipts in
  `public.supply_consumer_inbox`, and exposes `Weak-ETag` `304` reads under `tenant_scoped_read_tx`).
"""

from __future__ import annotations

from collections.abc import Mapping
import json
import re
from typing import Any
from uuid import UUID, uuid4

from src.adapters.driven.db.pg_pool import (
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
    LeaseFencePolicy,
    SlidingLeaseGuardDisposition,
    StaleLeaseFencedError,
    StepWallCeilingExceededError,
    compute_batch_weak_etag,
    evaluate_sliding_lease_guard,
)
from src.core.ports.driven.fenced_job_queue_ports import PlatformFencedJobQueuePort
from src.core.shared_kernel.primitives import JsonObject
from src.core.shared_kernel.worm_ledger import GENESIS_CHAIN_SHA256, canonicalize_jcs_bytes

_REV_LABEL_RE = re.compile(r"\AR[0-9]{1,4}\Z", re.ASCII)
_BATCH_LABEL_CASE_REV_RE = re.compile(
    r"\A(?:demand-rfq|demand-turn-action):([0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}):(R[0-9]{1,4})\Z",
    re.ASCII,
)
_ALLOWED_DEMAND_JOB_KINDS: frozenset[str] = frozenset(
    {
        "PACKET_AIRLOCK_AND_LIFT",
        "COPILOT_SYNTHESIS_TURN",
        "PROPOSAL_OUTBOX_RENDER",
        "RFI_PACK_RENDER",
    }
)
_ALLOWED_DEMAND_EXEC_MODES: frozenset[str] = frozenset(
    {"INSTANT_DRAIN", "DURABLE_KEDA_WORKER"}
)
_DEMAND_TO_PLATFORM_STATUS: dict[str, str] = {
    "QUEUED": FencedJobStatus.QUEUED.value,
    "FAILED_RETRYABLE": FencedJobStatus.QUEUED.value,
    "RUNNING": FencedJobStatus.LEASED_RUNNING.value,
    "COMPLETED": FencedJobStatus.SUCCEEDED.value,
    "SUPERSEDED_IN_FLIGHT": FencedJobStatus.SUCCEEDED.value,
    "DEAD_LETTER": FencedJobStatus.DEAD_LETTER_STEWARD_ALERT.value,
}

_SELECT_DEMAND_JOB_COLS = """
    j.job_id, j.tenant_id, j.quote_case_uuid, j.revision_label,
    j.preemption_epoch, j.job_kind, j.execution_mode, j.status,
    j.attempt_count, j.max_attempts, j.lease_owner_id, j.lease_token,
    j.lease_expires_at, j.lease_heartbeat_at_utc, j.traceparent,
    j.created_at, j.updated_at
"""


def _iso_utc(dt: Any) -> str:
    if dt is None:
        return ""
    if hasattr(dt, "isoformat"):
        return str(dt.isoformat())
    return str(dt)


def _to_demand_exec_mode(mode: BatchExecutionMode) -> str:
    if mode == BatchExecutionMode.INSTANT_DRAIN:
        return "INSTANT_DRAIN"
    return "DURABLE_KEDA_WORKER"


def _to_platform_exec_mode(raw_mode: str) -> str:
    if raw_mode == "INSTANT_DRAIN":
        return BatchExecutionMode.INSTANT_DRAIN.value
    return BatchExecutionMode.KEDA_ACA_JOB.value


def _resolve_demand_job_kind(source_kind: str, *, batch_kind: str = "") -> str:
    cleaned = source_kind.strip().upper()
    if cleaned in _ALLOWED_DEMAND_JOB_KINDS:
        return cleaned
    b_clean = batch_kind.strip().upper()
    if b_clean == "DEMAND_RFQ_ADMISSION" or cleaned.startswith("ADMIT_") or cleaned == "CHIRAL_TURNAROUND_SCHEDULE":
        return "PACKET_AIRLOCK_AND_LIFT"
    if b_clean == "PROPOSAL_OUTBOX_RENDER":
        return "PROPOSAL_OUTBOX_RENDER"
    if b_clean == "RFI_PACK_RENDER":
        return "RFI_PACK_RENDER"
    return "COPILOT_SYNTHESIS_TURN"


def _resolve_revision_label(item_label: str) -> str:
    cleaned = item_label.strip()
    if _REV_LABEL_RE.fullmatch(cleaned):
        return cleaned
    return "R0"


def _resolve_quote_case_and_revision(
    batch_input: EnqueueBatchInput,
    item_label: str,
) -> tuple[UUID, str]:
    match = _BATCH_LABEL_CASE_REV_RE.fullmatch((batch_input.batch_label or "").strip())
    if match is not None:
        return UUID(match.group(1)), match.group(2)
    return batch_input.batch_id, _resolve_revision_label(item_label)


def _row_to_fenced_job_record(
    row: tuple[Any, ...],
    *,
    progress_seq: int = 0,
    item_index: int = 1,
    completed_units: int = 0,
    total_units: int = 1,
    file_sha256: str = GENESIS_CHAIN_SHA256,
    result_summary: Mapping[str, Any] | None = None,
    last_error_code: str | None = None,
) -> FencedJobRecord:
    raw_status = str(row[7])
    mapped_status = _DEMAND_TO_PLATFORM_STATUS.get(raw_status, raw_status)
    return FencedJobRecord(
        job_id=str(row[0]),
        batch_id=str(row[2]),
        tenant_id=str(row[1]),
        item_index=item_index,
        item_label=str(row[3]),
        source_kind=str(row[5]),
        file_sha256=file_sha256,
        claim_check_uri=None,
        status=mapped_status,
        priority=int(row[4]),
        lease_owner=str(row[10]) if row[10] is not None else None,
        lease_token=int(row[11]),
        lease_expires_at_utc=_iso_utc(row[12]) if row[12] is not None else None,
        attempt_count=int(row[8]),
        max_attempts=int(row[9]),
        completed_units=completed_units,
        total_units=max(1, total_units),
        progress_seq=progress_seq,
        w3c_traceparent=str(row[14] or ""),
        simulated_behavior="NORMAL",
        last_error_code=last_error_code,
        result_summary=dict(result_summary or {}),
        updated_at_utc=_iso_utc(row[16]),
    )


class PostgresDemandJobQueueAdapter(PlatformFencedJobQueuePort):
    """Single-mode PG16 fenced job queue over `039` `demand_rfq_jobs` & WORM `demand_job_progress_events`."""

    def __init__(self, pool: Any) -> None:
        if pool is None:
            raise RuntimeError("PG_POOL_REQUIRED_SINGLE_MODE")
        self._pool = pool

    async def enqueue_batch(
        self,
        batch_input: EnqueueBatchInput,
    ) -> tuple[str, tuple[FencedJobRecord, ...]]:
        if batch_input.tenant_id is None:
            raise PermissionError("TENANT_ID_REQUIRED_FOR_DEMAND_JOB_QUEUE")
        if not batch_input.items:
            raise ValueError("EnqueueBatchInput.items must contain at least 1 item.")

        exec_mode = _to_demand_exec_mode(batch_input.execution_mode)
        max_attempts = max(1, min(10, int(batch_input.max_attempts)))
        inserted: list[FencedJobRecord] = []

        async with tenant_scoped_tx(self._pool, batch_input.tenant_id) as conn:
            async with conn.cursor() as cur:
                resolved_batch_case_id: UUID = batch_input.batch_id
                for item in batch_input.items:
                    job_uuid = uuid4()
                    quote_case_uuid, rev_label = _resolve_quote_case_and_revision(
                        batch_input, item.item_label
                    )
                    resolved_batch_case_id = quote_case_uuid
                    job_kind = _resolve_demand_job_kind(
                        item.source_kind, batch_kind=batch_input.batch_kind
                    )
                    await cur.execute(
                        """
                        SELECT preemption_epoch
                          FROM public.demand_quote_revisions
                         WHERE tenant_id = %s
                           AND quote_case_uuid = %s
                           AND revision_label = %s
                         LIMIT 1
                        """,
                        (str(batch_input.tenant_id), str(quote_case_uuid), rev_label),
                    )
                    rev_row = await cur.fetchone()
                    preemption_epoch = max(1, int(rev_row[0])) if rev_row is not None else 1
                    priority_band = max(0, min(3, int(item.priority)))
                    await cur.execute(
                        f"""
                        INSERT INTO public.demand_rfq_jobs (
                            job_id, tenant_id, quote_case_uuid, revision_label,
                            preemption_epoch, job_priority_band, job_kind, execution_mode, status,
                            attempt_count, max_attempts, traceparent
                        ) VALUES (
                            %s, %s, %s, %s,
                            %s, %s, %s, %s, 'QUEUED',
                            0, %s, %s
                        )
                        RETURNING {_SELECT_DEMAND_JOB_COLS.replace('j.', '')}
                        """,
                        (
                            str(job_uuid),
                            str(batch_input.tenant_id),
                            str(quote_case_uuid),
                            rev_label,
                            preemption_epoch,
                            priority_band,
                            job_kind,
                            exec_mode,
                            max_attempts,
                            batch_input.w3c_traceparent,
                        ),
                    )
                    j_row = await cur.fetchone()
                    if j_row is None:
                        continue
                    event_payload = canonicalize_jcs_bytes(
                        {
                            "item_index": int(item.item_index),
                            "item_label": item.item_label,
                            "total_units": max(1, int(item.total_units)),
                            "job_kind": job_kind,
                        }
                    ).decode("utf-8")
                    await cur.execute(
                        """
                        INSERT INTO public.demand_job_progress_events (
                            tenant_id, quote_case_uuid, revision_label, job_id,
                            event_code, quiescent_after_event, payload_json
                        ) VALUES (%s, %s, %s, %s, 'JOB_ENQUEUED', FALSE, %s::jsonb)
                        RETURNING progress_seq
                        """,
                        (
                            str(batch_input.tenant_id),
                            str(quote_case_uuid),
                            rev_label,
                            str(job_uuid),
                            event_payload,
                        ),
                    )
                    seq_row = await cur.fetchone()
                    seq_val = int(seq_row[0]) if seq_row is not None else 0
                    inserted.append(
                        _row_to_fenced_job_record(
                            j_row,
                            progress_seq=seq_val,
                            item_index=int(item.item_index),
                            total_units=max(1, int(item.total_units)),
                            file_sha256=item.file_sha256.strip().lower(),
                        )
                    )

        return str(resolved_batch_case_id), tuple(inserted)

    async def sweep_expired_poison_jobs_to_dead_letter(
        self,
        tenant_id: UUID,
    ) -> int:
        if tenant_id is None:
            raise PermissionError("TENANT_ID_REQUIRED_FOR_DEMAND_JOB_QUEUE")
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    UPDATE public.demand_rfq_jobs
                       SET status = 'DEAD_LETTER',
                           lease_owner_id = NULL,
                           lease_expires_at = NULL,
                           updated_at = NOW()
                     WHERE tenant_id = %s
                       AND (
                           (status = 'RUNNING' AND (lease_expires_at IS NULL OR lease_expires_at <= NOW()) AND attempt_count >= max_attempts)
                           OR (status IN ('QUEUED', 'FAILED_RETRYABLE') AND attempt_count >= max_attempts)
                       )
                    RETURNING job_id, quote_case_uuid, revision_label
                    """,
                    (str(tenant_id),),
                )
                swept_rows = await cur.fetchall()
                for job_id, case_uuid, rev_label in swept_rows:
                    await cur.execute(
                        """
                        INSERT INTO public.demand_job_progress_events (
                            tenant_id, quote_case_uuid, revision_label, job_id,
                            event_code, quiescent_after_event, payload_json
                        ) VALUES (%s, %s, %s, %s, 'JOB_DEAD_LETTERED', TRUE, '{"reason":"LEASE_EXPIRED_MAX_ATTEMPTS_EXCEEDED"}'::jsonb)
                        """,
                        (str(tenant_id), str(case_uuid), str(rev_label), str(job_id)),
                    )
                return len(swept_rows)

    async def claim_next_fenced_job(
        self,
        tenant_id: UUID,
        *,
        worker_id: str,
        lease_ttl_seconds: int = 90,
        batch_id_filter: UUID | None = None,
        execution_mode_filter: BatchExecutionMode | None = None,
    ) -> FencedJobRecord | None:
        if tenant_id is None:
            raise PermissionError("TENANT_ID_REQUIRED_FOR_DEMAND_JOB_QUEUE")
        clean_worker = worker_id.strip()
        if not clean_worker:
            raise ValueError("WORKER_ID_REQUIRED_FOR_CLAIM")

        await self.sweep_expired_poison_jobs_to_dead_letter(tenant_id)

        batch_clause = "AND quote_case_uuid = %s" if batch_id_filter is not None else ""
        params_select: list[Any] = [str(tenant_id)]
        if batch_id_filter is not None:
            params_select.append(str(batch_id_filter))

        if execution_mode_filter == BatchExecutionMode.KEDA_ACA_JOB:
            mode_clause = (
                "AND (execution_mode = 'DURABLE_KEDA_WORKER' "
                "OR (execution_mode = 'INSTANT_DRAIN' AND updated_at <= NOW() - INTERVAL '90 seconds'))"
            )
        elif execution_mode_filter == BatchExecutionMode.INSTANT_DRAIN:
            mode_clause = "AND execution_mode = 'INSTANT_DRAIN'"
        else:
            mode_clause = ""

        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    f"""
                    WITH next_job AS (
                        SELECT job_id
                          FROM public.demand_rfq_jobs
                         WHERE tenant_id = %s
                           {batch_clause}
                           {mode_clause}
                           AND (
                               status IN ('QUEUED', 'FAILED_RETRYABLE')
                               OR (status = 'RUNNING' AND (lease_expires_at IS NULL OR lease_expires_at <= NOW()))
                           )
                           AND attempt_count < max_attempts
                         ORDER BY (
                             CASE
                                 WHEN created_at <= NOW() - INTERVAL '360 minutes' THEN created_at - INTERVAL '240 minutes'
                                 WHEN job_priority_band = 0 THEN created_at - INTERVAL '240 minutes'
                                 WHEN job_priority_band = 1 THEN created_at - INTERVAL '90 minutes'
                                 WHEN job_priority_band = 3 THEN created_at + INTERVAL '60 minutes'
                                 ELSE created_at
                             END
                         ) ASC, created_at ASC, job_id ASC
                         FOR UPDATE SKIP LOCKED
                         LIMIT 1
                    )
                    UPDATE public.demand_rfq_jobs AS j
                       SET status = 'RUNNING',
                           lease_owner_id = %s,
                           lease_token = j.lease_token + 1,
                           lease_expires_at = NOW() + make_interval(secs => %s),
                           lease_heartbeat_at_utc = NOW(),
                           attempt_count = j.attempt_count + 1,
                           updated_at = NOW()
                      FROM next_job
                     WHERE j.tenant_id = %s
                       AND j.job_id = next_job.job_id
                    RETURNING {_SELECT_DEMAND_JOB_COLS}
                    """,
                    tuple(
                        params_select
                        + [clean_worker, max(10, int(lease_ttl_seconds)), str(tenant_id)]
                    ),
                )
                row = await cur.fetchone()
                if row is None:
                    return None
                claim_payload = canonicalize_jcs_bytes(
                    {
                        "lease_owner_id": clean_worker,
                        "lease_token": int(row[11]),
                        "attempt_count": int(row[8]),
                    }
                ).decode("utf-8")
                await cur.execute(
                    """
                    INSERT INTO public.demand_job_progress_events (
                        tenant_id, quote_case_uuid, revision_label, job_id,
                        event_code, quiescent_after_event, payload_json
                    ) VALUES (%s, %s, %s, %s, 'JOB_CLAIMED', FALSE, %s::jsonb)
                    RETURNING progress_seq
                    """,
                    (str(tenant_id), str(row[2]), str(row[3]), str(row[0]), claim_payload),
                )
                seq_row = await cur.fetchone()
                seq_val = int(seq_row[0]) if seq_row is not None else 0
                return _row_to_fenced_job_record(row, progress_seq=seq_val)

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
        if tenant_id is None:
            raise PermissionError("TENANT_ID_REQUIRED_FOR_DEMAND_JOB_QUEUE")
        if step_elapsed_seconds > policy.max_step_wall_seconds:
            raise StepWallCeilingExceededError(
                f"STEP_WALL_CEILING_EXCEEDED: job_id={job_id} step_elapsed={step_elapsed_seconds}s > "
                f"{policy.max_step_wall_seconds}s cap."
            )

        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT lease_token,
                           status,
                           quote_case_uuid,
                           revision_label,
                           COALESCE(EXTRACT(EPOCH FROM (lease_expires_at - NOW()))::INT, -1) AS rem_sec,
                           COALESCE(EXTRACT(EPOCH FROM (NOW() - COALESCE(lease_heartbeat_at_utc, updated_at)))::INT, 0) AS since_touch_sec
                      FROM public.demand_rfq_jobs
                     WHERE tenant_id = %s AND job_id = %s
                     FOR UPDATE
                    """,
                    (str(tenant_id), str(job_id)),
                )
                cur_row = await cur.fetchone()
                if cur_row is None:
                    raise StaleLeaseFencedError(
                        f"409_STALE_LEASE_FENCED: demand job '{job_id}' not found for tenant."
                    )

                db_token = int(cur_row[0])
                db_status = str(cur_row[1])
                case_uuid = str(cur_row[2])
                rev_label = str(cur_row[3])
                rem_sec = int(cur_row[4])
                since_touch_sec = max(0, int(cur_row[5]))

                if db_status != "RUNNING" or db_token != int(lease_token):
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

                await cur.execute(
                    """
                    SELECT COALESCE(MAX(progress_seq), 0)
                      FROM public.demand_job_progress_events
                     WHERE tenant_id = %s AND job_id = %s
                    """,
                    (str(tenant_id), str(job_id)),
                )
                seq_row = await cur.fetchone()
                latest_seq = int(seq_row[0]) if seq_row is not None else 0

                units_advanced = completed_units is not None and int(completed_units) > 0
                should_renew = (
                    disposition == SlidingLeaseGuardDisposition.RENEW_SLIDING_LEASE or units_advanced
                )
                if not should_renew:
                    return FencedLeaseReceipt(
                        job_id=str(job_id),
                        lease_token=db_token,
                        progress_seq=latest_seq,
                        completed_units=int(completed_units or 0),
                        lease_remaining_seconds=rem_sec,
                        renewed=False,
                    )

                await cur.execute(
                    """
                    UPDATE public.demand_rfq_jobs
                       SET lease_expires_at = NOW() + make_interval(secs => %s),
                           lease_heartbeat_at_utc = NOW(),
                           updated_at = NOW()
                     WHERE tenant_id = %s
                       AND job_id = %s
                       AND status = 'RUNNING'
                       AND lease_token = %s
                    RETURNING EXTRACT(EPOCH FROM (lease_expires_at - NOW()))::INT
                    """,
                    (int(policy.lease_ttl_seconds), str(tenant_id), str(job_id), int(lease_token)),
                )
                upd = await cur.fetchone()
                if upd is None:
                    raise StaleLeaseFencedError(
                        f"409_STALE_LEASE_FENCED: concurrent lease supersession on job {job_id}."
                    )
                next_seq = latest_seq
                if units_advanced:
                    renew_payload = canonicalize_jcs_bytes(
                        {"lease_token": db_token, "completed_units": int(completed_units or 0)}
                    ).decode("utf-8")
                    await cur.execute(
                        """
                        INSERT INTO public.demand_job_progress_events (
                            tenant_id, quote_case_uuid, revision_label, job_id,
                            event_code, quiescent_after_event, payload_json
                        ) VALUES (%s, %s, %s, %s, 'LEASE_RENEWED', FALSE, %s::jsonb)
                        RETURNING progress_seq
                        """,
                        (str(tenant_id), case_uuid, rev_label, str(job_id), renew_payload),
                    )
                    new_seq_row = await cur.fetchone()
                    if new_seq_row is not None:
                        next_seq = int(new_seq_row[0])
                return FencedLeaseReceipt(
                    job_id=str(job_id),
                    lease_token=db_token,
                    progress_seq=next_seq,
                    completed_units=int(completed_units or 0),
                    lease_remaining_seconds=int(upd[0]),
                    renewed=True,
                )

    async def complete_fenced_job(
        self,
        tenant_id: UUID,
        *,
        job_id: UUID,
        lease_token: int,
        completed_units: int,
        result_summary: JsonObject | None = None,
    ) -> FencedJobRecord:
        if tenant_id is None:
            raise PermissionError("TENANT_ID_REQUIRED_FOR_DEMAND_JOB_QUEUE")
        summary_dict = dict(result_summary or {})
        summary_json = canonicalize_jcs_bytes(summary_dict).decode("utf-8")

        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    f"""
                    UPDATE public.demand_rfq_jobs AS j
                       SET status = 'COMPLETED',
                           lease_expires_at = NULL,
                           lease_heartbeat_at_utc = NOW(),
                           updated_at = NOW()
                     WHERE j.tenant_id = %s
                       AND j.job_id = %s
                       AND j.status = 'RUNNING'
                       AND j.lease_token = %s
                    RETURNING {_SELECT_DEMAND_JOB_COLS}
                    """,
                    (str(tenant_id), str(job_id), int(lease_token)),
                )
                row = await cur.fetchone()
                if row is None:
                    raise StaleLeaseFencedError(
                        f"409_STALE_LEASE_FENCED: stale worker (lease_token={lease_token}) blocked from completing job {job_id}."
                    )
                await cur.execute(
                    """
                    SELECT COUNT(*)
                      FROM public.demand_rfq_jobs
                     WHERE tenant_id = %s
                       AND quote_case_uuid = %s
                       AND revision_label = %s
                       AND status IN ('QUEUED', 'RUNNING', 'FAILED_RETRYABLE')
                    """,
                    (str(tenant_id), str(row[2]), str(row[3])),
                )
                rem_row = await cur.fetchone()
                is_quiescent = (int(rem_row[0]) if rem_row is not None else 0) == 0
                await cur.execute(
                    """
                    INSERT INTO public.demand_job_progress_events (
                        tenant_id, quote_case_uuid, revision_label, job_id,
                        event_code, quiescent_after_event, payload_json
                    ) VALUES (%s, %s, %s, %s, 'JOB_COMPLETED', %s, %s::jsonb)
                    RETURNING progress_seq
                    """,
                    (
                        str(tenant_id),
                        str(row[2]),
                        str(row[3]),
                        str(job_id),
                        is_quiescent,
                        summary_json,
                    ),
                )
                seq_row = await cur.fetchone()
                seq_val = int(seq_row[0]) if seq_row is not None else 0
                return _row_to_fenced_job_record(
                    row,
                    progress_seq=seq_val,
                    completed_units=max(0, int(completed_units)),
                    total_units=max(1, int(completed_units)),
                    result_summary=summary_dict,
                )

    async def record_fenced_job_failure(
        self,
        tenant_id: UUID,
        *,
        job_id: UUID,
        lease_token: int,
        error_code: str,
    ) -> FencedJobRecord:
        if tenant_id is None:
            raise PermissionError("TENANT_ID_REQUIRED_FOR_DEMAND_JOB_QUEUE")
        clean_err = (error_code or "WORKER_STEP_FAILURE").strip()[:160]
        err_payload = canonicalize_jcs_bytes({"error_code": clean_err}).decode("utf-8")

        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    f"""
                    UPDATE public.demand_rfq_jobs AS j
                       SET status = CASE
                                        WHEN j.attempt_count >= j.max_attempts THEN 'DEAD_LETTER'
                                        ELSE 'FAILED_RETRYABLE'
                                    END,
                           lease_owner_id = NULL,
                           lease_expires_at = NULL,
                           updated_at = NOW()
                     WHERE j.tenant_id = %s
                       AND j.job_id = %s
                       AND j.status = 'RUNNING'
                       AND j.lease_token = %s
                    RETURNING {_SELECT_DEMAND_JOB_COLS}
                    """,
                    (str(tenant_id), str(job_id), int(lease_token)),
                )
                row = await cur.fetchone()
                if row is None:
                    raise StaleLeaseFencedError(
                        f"409_STALE_LEASE_FENCED: stale worker (lease_token={lease_token}) blocked on failure update for {job_id}."
                    )
                is_dead = str(row[7]) == "DEAD_LETTER"
                await cur.execute(
                    """
                    INSERT INTO public.demand_job_progress_events (
                        tenant_id, quote_case_uuid, revision_label, job_id,
                        event_code, quiescent_after_event, payload_json
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s::jsonb)
                    RETURNING progress_seq
                    """,
                    (
                        str(tenant_id),
                        str(row[2]),
                        str(row[3]),
                        str(job_id),
                        "JOB_DEAD_LETTERED" if is_dead else "JOB_FAILED_RETRYABLE",
                        is_dead,
                        err_payload,
                    ),
                )
                seq_row = await cur.fetchone()
                seq_val = int(seq_row[0]) if seq_row is not None else 0
                return _row_to_fenced_job_record(
                    row,
                    progress_seq=seq_val,
                    last_error_code=clean_err,
                )

    async def query_batch_progress(
        self,
        tenant_id: UUID,
        *,
        batch_id: UUID,
        since_seq: int = 0,
        if_none_match: str | None = None,
    ) -> BatchProgressSnapshot | None:
        if tenant_id is None:
            raise PermissionError("TENANT_ID_REQUIRED_FOR_DEMAND_JOB_QUEUE")
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT COUNT(*) AS total_jobs,
                           COUNT(*) FILTER (WHERE status IN ('QUEUED', 'RUNNING', 'FAILED_RETRYABLE')) AS in_flight,
                           COUNT(*) FILTER (WHERE status IN ('QUEUED', 'FAILED_RETRYABLE')) AS queued_cnt,
                           COUNT(*) FILTER (WHERE status = 'RUNNING') AS running_cnt,
                           COUNT(*) FILTER (WHERE status IN ('COMPLETED', 'SUPERSEDED_IN_FLIGHT')) AS completed_cnt,
                           COUNT(*) FILTER (WHERE status = 'DEAD_LETTER') AS dead_cnt,
                           MIN(execution_mode),
                           MIN(created_at)
                      FROM public.demand_rfq_jobs
                     WHERE tenant_id = %s
                       AND quote_case_uuid = %s
                    """,
                    (str(tenant_id), str(batch_id)),
                )
                agg_row = await cur.fetchone()
                if agg_row is None or int(agg_row[0]) == 0:
                    return None

                total_jobs = int(agg_row[0])
                in_flight = int(agg_row[1])
                counts = BatchProgressCounts(
                    total=total_jobs,
                    in_flight=in_flight,
                    queued=int(agg_row[2]),
                    leased_running=int(agg_row[3]),
                    succeeded=int(agg_row[4]),
                    awaiting_triage=0,
                    dead_letter_errors=int(agg_row[5]),
                )
                exec_mode_str = _to_platform_exec_mode(str(agg_row[6] or "DURABLE_KEDA_WORKER"))
                created_at_str = _iso_utc(agg_row[7])

                await cur.execute(
                    """
                    SELECT COALESCE(MAX(progress_seq), 0)
                      FROM public.demand_job_progress_events
                     WHERE tenant_id = %s
                       AND quote_case_uuid = %s
                    """,
                    (str(tenant_id), str(batch_id)),
                )
                max_row = await cur.fetchone()
                max_seq = int(max_row[0]) if max_row is not None else 0

                etag = compute_batch_weak_etag(batch_id, max_seq, in_flight)
                if if_none_match and if_none_match.strip() == etag and since_seq > 0:
                    return BatchProgressSnapshot(
                        batch_id=str(batch_id),
                        tenant_id=str(tenant_id),
                        batch_label=f"demand-case-{batch_id}",
                        execution_mode=exec_mode_str,
                        created_by_display="demand-rfq-queue",
                        created_at_utc=created_at_str,
                        cursor_seq=max_seq,
                        weak_etag=etag,
                        quiescent=(in_flight == 0),
                        not_modified_304=True,
                        counts=counts,
                        changed_jobs=(),
                    )

                effective_since = 0 if in_flight == 0 else max(0, int(since_seq))
                await cur.execute(
                    f"""
                    SELECT {_SELECT_DEMAND_JOB_COLS},
                           COALESCE(ev.max_job_seq, 0) AS job_seq
                      FROM public.demand_rfq_jobs AS j
                      LEFT JOIN (
                          SELECT job_id, MAX(progress_seq) AS max_job_seq
                            FROM public.demand_job_progress_events
                           WHERE tenant_id = %s
                             AND quote_case_uuid = %s
                           GROUP BY job_id
                      ) AS ev ON ev.job_id = j.job_id
                     WHERE j.tenant_id = %s
                       AND j.quote_case_uuid = %s
                       AND COALESCE(ev.max_job_seq, 0) >= %s
                     ORDER BY j.created_at ASC
                    """,
                    (str(tenant_id), str(batch_id), str(tenant_id), str(batch_id), effective_since),
                )
                delta_rows = await cur.fetchall()
                changed = tuple(
                    _row_to_fenced_job_record(
                        r[:17],
                        progress_seq=int(r[17]),
                        item_index=idx,
                    )
                    for idx, r in enumerate(delta_rows, start=1)
                )

        return BatchProgressSnapshot(
            batch_id=str(batch_id),
            tenant_id=str(tenant_id),
            batch_label=f"demand-case-{batch_id}",
            execution_mode=exec_mode_str,
            created_by_display="demand-rfq-queue",
            created_at_utc=created_at_str,
            cursor_seq=max_seq,
            weak_etag=etag,
            quiescent=(in_flight == 0),
            not_modified_304=False,
            counts=counts,
            changed_jobs=changed,
        )

    async def get_latest_batch_id(
        self,
        tenant_id: UUID,
    ) -> str | None:
        if tenant_id is None:
            raise PermissionError("TENANT_ID_REQUIRED_FOR_DEMAND_JOB_QUEUE")
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT quote_case_uuid
                      FROM public.demand_rfq_jobs
                     WHERE tenant_id = %s
                     ORDER BY created_at DESC
                     LIMIT 1
                    """,
                    (str(tenant_id),),
                )
                row = await cur.fetchone()
                return str(row[0]) if row is not None else None

    async def record_consumer_inbox_receipt(
        self,
        tenant_id: UUID,
        *,
        consumer_group: str,
        event_idempotency_key: str,
        outbox_seq: int,
        outcome_status: str = "APPLIED_DELTA",
    ) -> bool:
        if tenant_id is None:
            raise PermissionError("TENANT_ID_REQUIRED_FOR_DEMAND_JOB_QUEUE")
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    INSERT INTO public.supply_consumer_inbox (
                        consumer_group, event_idempotency_key, tenant_id, outbox_seq, outcome_status
                    ) VALUES (%s, %s, %s, %s, %s)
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

    async def enqueue_demand_job_async(
        self,
        *,
        tenant_id: UUID,
        quote_case_uuid: UUID,
        revision_label: str,
        job_kind: str,
        preemption_epoch: int = 1,
        execution_mode: str = "DURABLE_KEDA_WORKER",
        max_attempts: int = 5,
        traceparent: str | None = None,
    ) -> tuple[UUID, int]:
        """Demand-native enqueue returning `(job_id, progress_seq)` in one ACID transaction."""
        if tenant_id is None:
            raise PermissionError("TENANT_ID_REQUIRED_FOR_DEMAND_JOB_QUEUE")
        if job_kind not in _ALLOWED_DEMAND_JOB_KINDS:
            raise ValueError(f"INVALID_DEMAND_JOB_KIND:{job_kind}")
        if execution_mode not in _ALLOWED_DEMAND_EXEC_MODES:
            raise ValueError(f"INVALID_DEMAND_EXECUTION_MODE:{execution_mode}")
        job_uuid = uuid4()
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    INSERT INTO public.demand_rfq_jobs (
                        job_id, tenant_id, quote_case_uuid, revision_label,
                        preemption_epoch, job_kind, execution_mode, status,
                        attempt_count, max_attempts, traceparent
                    ) VALUES (
                        %s, %s, %s, %s,
                        %s, %s, %s, 'QUEUED',
                        0, %s, %s
                    )
                    """,
                    (
                        str(job_uuid),
                        str(tenant_id),
                        str(quote_case_uuid),
                        revision_label,
                        max(1, int(preemption_epoch)),
                        job_kind,
                        execution_mode,
                        max(1, min(10, int(max_attempts))),
                        traceparent,
                    ),
                )
                payload = canonicalize_jcs_bytes(
                    {"job_kind": job_kind, "execution_mode": execution_mode, "preemption_epoch": int(preemption_epoch)}
                ).decode("utf-8")
                await cur.execute(
                    """
                    INSERT INTO public.demand_job_progress_events (
                        tenant_id, quote_case_uuid, revision_label, job_id,
                        event_code, quiescent_after_event, payload_json
                    ) VALUES (%s, %s, %s, %s, 'JOB_ENQUEUED', FALSE, %s::jsonb)
                    RETURNING progress_seq
                    """,
                    (str(tenant_id), str(quote_case_uuid), revision_label, str(job_uuid), payload),
                )
                seq_row = await cur.fetchone()
                return job_uuid, (int(seq_row[0]) if seq_row is not None else 0)

    async def append_demand_progress_event_async(
        self,
        *,
        tenant_id: UUID,
        quote_case_uuid: UUID,
        revision_label: str,
        job_id: UUID,
        event_code: str,
        quiescent_after_event: bool = False,
        payload: Mapping[str, Any] | None = None,
    ) -> int:
        """Appends a strictly immutable WORM progress event to `039` `demand_job_progress_events`."""
        if tenant_id is None:
            raise PermissionError("TENANT_ID_REQUIRED_FOR_DEMAND_JOB_QUEUE")
        if not event_code.strip():
            raise ValueError("EVENT_CODE_REQUIRED")
        payload_str = canonicalize_jcs_bytes(dict(payload or {})).decode("utf-8")
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    INSERT INTO public.demand_job_progress_events (
                        tenant_id, quote_case_uuid, revision_label, job_id,
                        event_code, quiescent_after_event, payload_json
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s::jsonb)
                    RETURNING progress_seq
                    """,
                    (
                        str(tenant_id),
                        str(quote_case_uuid),
                        revision_label,
                        str(job_id),
                        event_code.strip(),
                        bool(quiescent_after_event),
                        payload_str,
                    ),
                )
                row = await cur.fetchone()
                if row is None:
                    raise RuntimeError("DEMAND_PROGRESS_EVENT_INSERT_FAILED")
                return int(row[0])

    async def query_case_progress_ro_async(
        self,
        *,
        tenant_id: UUID,
        quote_case_uuid: UUID,
        revision_label: str,
        since_seq: int = 0,
        if_none_match: str | None = None,
    ) -> dict[str, Any]:
        """Read-only Weak-ETag (`304`) delta query over `demand_job_progress_events`."""
        if tenant_id is None:
            raise PermissionError("TENANT_ID_REQUIRED_FOR_DEMAND_JOB_QUEUE")
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT COUNT(*) FILTER (WHERE status IN ('QUEUED', 'RUNNING', 'FAILED_RETRYABLE'))
                      FROM public.demand_rfq_jobs
                     WHERE tenant_id = %s
                       AND quote_case_uuid = %s
                       AND revision_label = %s
                    """,
                    (str(tenant_id), str(quote_case_uuid), revision_label),
                )
                inflight_row = await cur.fetchone()
                in_flight = int(inflight_row[0]) if inflight_row is not None else 0

                await cur.execute(
                    """
                    SELECT COALESCE(MAX(progress_seq), 0)
                      FROM public.demand_job_progress_events
                     WHERE tenant_id = %s
                       AND quote_case_uuid = %s
                       AND revision_label = %s
                    """,
                    (str(tenant_id), str(quote_case_uuid), revision_label),
                )
                seq_row = await cur.fetchone()
                max_seq = int(seq_row[0]) if seq_row is not None else 0

                weak_etag = f'W/"{quote_case_uuid}:{revision_label}:{max_seq}:{in_flight}"'
                if if_none_match and if_none_match.strip() == weak_etag and since_seq > 0:
                    return {
                        "quote_case_uuid": str(quote_case_uuid),
                        "revision_label": revision_label,
                        "cursor_seq": max_seq,
                        "in_flight_count": in_flight,
                        "quiescent": in_flight == 0,
                        "weak_etag": weak_etag,
                        "not_modified_304": True,
                        "events": [],
                    }

                await cur.execute(
                    """
                    SELECT progress_seq, job_id, event_code, quiescent_after_event,
                           payload_json, created_at_utc
                      FROM public.demand_job_progress_events
                     WHERE tenant_id = %s
                       AND quote_case_uuid = %s
                       AND revision_label = %s
                       AND progress_seq > %s
                     ORDER BY progress_seq ASC
                    """,
                    (str(tenant_id), str(quote_case_uuid), revision_label, max(0, int(since_seq))),
                )
                rows = await cur.fetchall()
                events = [
                    {
                        "progress_seq": int(r[0]),
                        "job_id": str(r[1]),
                        "event_code": str(r[2]),
                        "quiescent_after_event": bool(r[3]),
                        "payload": json.loads(r[4]) if isinstance(r[4], str) else dict(r[4] or {}),
                        "created_at_utc": _iso_utc(r[5]),
                    }
                    for r in rows
                ]
                return {
                    "quote_case_uuid": str(quote_case_uuid),
                    "revision_label": revision_label,
                    "cursor_seq": max_seq,
                    "in_flight_count": in_flight,
                    "quiescent": in_flight == 0,
                    "weak_etag": weak_etag,
                    "not_modified_304": False,
                    "events": events,
                }

    async def count_runnable_demand_work_items_ro_async(
        self,
        *,
        tenant_id: UUID,
    ) -> int:
        """Executes `060` `public.count_runnable_demand_rfq_work_items()` inside `tenant_scoped_read_tx`."""
        if tenant_id is None:
            raise PermissionError("TENANT_ID_REQUIRED_FOR_DEMAND_JOB_QUEUE")
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute("SELECT public.count_runnable_demand_rfq_work_items()")
                row = await cur.fetchone()
                return int(row[0]) if row is not None and row[0] is not None else 0

    async def list_active_tenant_ids(self) -> tuple[UUID, ...]:
        """Lists active tenants (`001` grants `SELECT ON tenants` to `quotation_app_runtime`)."""
        async with role_scoped_read_tx(self._pool) as conn:
            async with conn.cursor() as cur:
                await cur.execute("SELECT to_regclass('public.tenants') IS NOT NULL")
                exists = await cur.fetchone()
                if not exists or not exists[0]:
                    return ()
                await cur.execute(
                    "SELECT tenant_id FROM public.tenants WHERE is_active = TRUE ORDER BY created_at_utc ASC"
                )
                rows = await cur.fetchall()
                return tuple(UUID(str(r[0])) for r in rows)

    async def claim_next_demand_job_row_async(
        self,
        *,
        tenant_id: UUID,
        worker_id: str,
        job_kinds: tuple[str, ...] = (),
        lease_ttl_seconds: int = 120,
    ) -> dict[str, Any] | None:
        """Atomically claims one runnable `039 demand_rfq_jobs` row via `FOR UPDATE SKIP LOCKED`."""
        if tenant_id is None:
            raise PermissionError("TENANT_ID_REQUIRED_FOR_DEMAND_JOB_QUEUE")
        clean_worker = worker_id.strip()
        if not clean_worker:
            raise ValueError("WORKER_ID_REQUIRED_FOR_CLAIM")
        await self.sweep_expired_poison_jobs_to_dead_letter(tenant_id)
        eff_kinds = tuple(k.strip().upper() for k in job_kinds if k.strip())
        kind_clause = "AND job_kind = ANY(%s)" if eff_kinds else ""
        params: list[Any] = [str(tenant_id)]
        if eff_kinds:
            params.append(list(eff_kinds))
        ttl = max(30, min(600, int(lease_ttl_seconds)))
        params.extend([clean_worker, ttl, str(tenant_id)])
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    f"""
                    WITH next_job AS (
                        SELECT job_id
                          FROM public.demand_rfq_jobs
                         WHERE tenant_id = %s
                           {kind_clause}
                           AND (
                               execution_mode = 'DURABLE_KEDA_WORKER'
                               OR (execution_mode = 'INSTANT_DRAIN' AND updated_at <= NOW() - INTERVAL '90 seconds')
                           )
                           AND (
                               status IN ('QUEUED', 'FAILED_RETRYABLE')
                               OR (status = 'RUNNING' AND (lease_expires_at IS NULL OR lease_expires_at <= NOW()))
                           )
                           AND attempt_count < max_attempts
                         ORDER BY (
                             CASE
                                 WHEN created_at <= NOW() - INTERVAL '360 minutes' THEN created_at - INTERVAL '240 minutes'
                                 WHEN job_priority_band = 0 THEN created_at - INTERVAL '240 minutes'
                                 WHEN job_priority_band = 1 THEN created_at - INTERVAL '90 minutes'
                                 WHEN job_priority_band = 3 THEN created_at + INTERVAL '60 minutes'
                                 ELSE created_at
                             END
                         ) ASC, created_at ASC, job_id ASC
                         LIMIT 1
                         FOR UPDATE SKIP LOCKED
                    )
                    UPDATE public.demand_rfq_jobs j
                       SET status = 'RUNNING',
                           attempt_count = j.attempt_count + 1,
                           lease_owner_id = %s,
                           lease_token = j.lease_token + 1,
                           lease_expires_at = NOW() + (%s * INTERVAL '1 second'),
                           lease_heartbeat_at_utc = NOW(),
                           updated_at = NOW()
                      FROM next_job
                     WHERE j.job_id = next_job.job_id
                       AND j.tenant_id = %s
                    RETURNING j.job_id, j.tenant_id, j.quote_case_uuid, j.revision_label,
                              j.preemption_epoch, j.job_kind, j.lease_token, j.traceparent
                    """,
                    tuple(params),
                )
                row = await cur.fetchone()
                if row is None:
                    return None
                return {
                    "job_id": UUID(str(row[0])),
                    "tenant_id": UUID(str(row[1])),
                    "quote_case_uuid": UUID(str(row[2])),
                    "revision_label": str(row[3]),
                    "preemption_epoch": int(row[4]),
                    "job_kind": str(row[5]),
                    "lease_token": int(row[6]),
                    "traceparent": str(row[7]) if row[7] is not None else None,
                }

    async def complete_demand_job_row_async(
        self,
        *,
        tenant_id: UUID,
        job_id: UUID,
        quote_case_uuid: UUID,
        revision_label: str,
        lease_token: int,
        event_code: str = "JOB_COMPLETED",
        result_summary: Mapping[str, Any] | None = None,
    ) -> bool:
        """Marks a fenced `039 demand_rfq_jobs` row `COMPLETED` and appends WORM progress event."""
        if tenant_id is None:
            raise PermissionError("TENANT_ID_REQUIRED_FOR_DEMAND_JOB_QUEUE")
        payload_str = canonicalize_jcs_bytes(dict(result_summary or {"status": "COMPLETED"})).decode("utf-8")
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    UPDATE public.demand_rfq_jobs
                       SET status = 'COMPLETED',
                           lease_owner_id = NULL,
                           lease_expires_at = NULL,
                           updated_at = NOW()
                     WHERE tenant_id = %s
                       AND job_id = %s
                       AND lease_token = %s
                       AND status = 'RUNNING'
                    RETURNING job_id
                    """,
                    (str(tenant_id), str(job_id), int(lease_token)),
                )
                updated = await cur.fetchone()
                if updated is None:
                    return False
                await cur.execute(
                    """
                    INSERT INTO public.demand_job_progress_events (
                        tenant_id, quote_case_uuid, revision_label, job_id,
                        event_code, quiescent_after_event, payload_json
                    ) VALUES (%s, %s, %s, %s, %s, TRUE, %s::jsonb)
                    """,
                    (
                        str(tenant_id),
                        str(quote_case_uuid),
                        revision_label,
                        str(job_id),
                        event_code.strip() or "JOB_COMPLETED",
                        payload_str,
                    ),
                )
                return True

    async def fail_demand_job_row_async(
        self,
        *,
        tenant_id: UUID,
        job_id: UUID,
        quote_case_uuid: UUID,
        revision_label: str,
        lease_token: int,
        error_code: str,
    ) -> str:
        """Transitions a failed `039` job to `FAILED_RETRYABLE` or `DEAD_LETTER` and appends WORM event."""
        if tenant_id is None:
            raise PermissionError("TENANT_ID_REQUIRED_FOR_DEMAND_JOB_QUEUE")
        clean_err = (error_code or "JOB_EXECUTION_FAILED").strip()[:256]
        payload_str = canonicalize_jcs_bytes({"error_code": clean_err}).decode("utf-8")
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    UPDATE public.demand_rfq_jobs
                       SET status = CASE WHEN attempt_count >= max_attempts THEN 'DEAD_LETTER' ELSE 'FAILED_RETRYABLE' END,
                           lease_owner_id = NULL,
                           lease_expires_at = NULL,
                           updated_at = NOW()
                     WHERE tenant_id = %s
                       AND job_id = %s
                       AND lease_token = %s
                       AND status = 'RUNNING'
                    RETURNING status
                    """,
                    (str(tenant_id), str(job_id), int(lease_token)),
                )
                row = await cur.fetchone()
                if row is None:
                    return "STALE_LEASE"
                next_status = str(row[0])
                quiescent = next_status == "DEAD_LETTER"
                await cur.execute(
                    """
                    INSERT INTO public.demand_job_progress_events (
                        tenant_id, quote_case_uuid, revision_label, job_id,
                        event_code, quiescent_after_event, payload_json
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s::jsonb)
                    """,
                    (
                        str(tenant_id),
                        str(quote_case_uuid),
                        revision_label,
                        str(job_id),
                        "JOB_DEAD_LETTERED" if quiescent else "JOB_FAILED_RETRYABLE",
                        quiescent,
                        payload_str,
                    ),
                )
                return next_status

    async def claim_next_demand_outbox_row_async(
        self,
        *,
        tenant_id: UUID,
        worker_id: str,
        event_types: tuple[str, ...] = (),
        lease_ttl_seconds: int = 120,
    ) -> dict[str, Any] | None:
        """Atomically leases one `040 demand_transactional_outbox` row via `FOR UPDATE SKIP LOCKED`."""
        if tenant_id is None:
            raise PermissionError("TENANT_ID_REQUIRED_FOR_DEMAND_OUTBOX")
        clean_worker = worker_id.strip()
        if not clean_worker:
            raise ValueError("WORKER_ID_REQUIRED_FOR_OUTBOX_CLAIM")
        eff_types = tuple(t.strip().upper() for t in event_types if t.strip())
        type_clause = "AND event_type = ANY(%s)" if eff_types else ""
        params: list[Any] = [str(tenant_id)]
        if eff_types:
            params.append(list(eff_types))
        ttl = max(30, min(600, int(lease_ttl_seconds)))
        params.extend([clean_worker, ttl, str(tenant_id)])
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    f"""
                    WITH next_evt AS (
                        SELECT outbox_seq
                          FROM public.demand_transactional_outbox
                         WHERE tenant_id = %s
                           {type_clause}
                           AND (
                               status = 'PENDING'
                               OR (status = 'LEASED' AND (lease_expires_at IS NULL OR lease_expires_at <= NOW()))
                           )
                           AND attempt_count < max_attempts
                         ORDER BY outbox_seq ASC
                         LIMIT 1
                         FOR UPDATE SKIP LOCKED
                    )
                    UPDATE public.demand_transactional_outbox o
                       SET status = 'LEASED',
                           lease_owner = %s,
                           lease_token = o.lease_token + 1,
                           lease_expires_at = NOW() + (%s * INTERVAL '1 second'),
                           attempt_count = o.attempt_count + 1
                      FROM next_evt
                     WHERE o.tenant_id = %s
                       AND o.outbox_seq = next_evt.outbox_seq
                    RETURNING o.event_id, o.tenant_id, o.quote_case_uuid, o.revision_label,
                              o.event_type, o.event_idempotency_key, o.lease_token, o.payload_json,
                              o.w3c_traceparent
                    """,
                    tuple(params),
                )
                row = await cur.fetchone()
                if row is None:
                    return None
                raw_payload = row[7]
                payload_str = (
                    raw_payload
                    if isinstance(raw_payload, str)
                    else json.dumps(raw_payload or {}, sort_keys=True, separators=(",", ":"))
                )
                return {
                    "event_id": UUID(str(row[0])),
                    "tenant_id": UUID(str(row[1])),
                    "quote_case_uuid": UUID(str(row[2])),
                    "revision_label": str(row[3]),
                    "event_type": str(row[4]),
                    "event_idempotency_key": str(row[5]),
                    "lease_token": int(row[6]),
                    "payload_json": payload_str,
                    "traceparent": str(row[8]) if row[8] is not None else None,
                }

    async def supersede_in_flight_jobs_async(
        self,
        *,
        tenant_id: UUID,
        quote_case_uuid: UUID,
        revision_label: str,
        min_active_preemption_epoch: int,
    ) -> int:
        """Retires every Demand job of an older preemption epoch when an addendum preempts the revision.

        A job that is running is marked `SUPERSEDED_IN_FLIGHT` and gets a
        `JOB_SUPERSEDED_IN_FLIGHT` progress event, so its worker's fenced writes stop and the
        screen shows why. A job that has not started (queued or waiting to retry) is `CANCELLED`.
        """
        if tenant_id is None:
            raise PermissionError("TENANT_ID_REQUIRED_FOR_DEMAND_JOB_QUEUE")
        epoch_floor = max(1, int(min_active_preemption_epoch))
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    UPDATE public.demand_rfq_jobs
                       SET status = CASE WHEN status = 'RUNNING' THEN 'SUPERSEDED_IN_FLIGHT' ELSE 'CANCELLED' END,
                           lease_owner_id = NULL,
                           lease_expires_at = NULL,
                           updated_at = NOW()
                     WHERE tenant_id = %s
                       AND quote_case_uuid = %s
                       AND revision_label = %s
                       AND preemption_epoch < %s
                       AND status IN ('QUEUED', 'RUNNING', 'FAILED_RETRYABLE')
                    RETURNING job_id, status
                    """,
                    (str(tenant_id), str(quote_case_uuid), revision_label, epoch_floor),
                )
                rows = await cur.fetchall()
                for superseded_job_id, new_status in rows:
                    if str(new_status) != "SUPERSEDED_IN_FLIGHT":
                        continue
                    await cur.execute(
                        """
                        INSERT INTO public.demand_job_progress_events (
                            tenant_id, quote_case_uuid, revision_label, job_id,
                            event_code, quiescent_after_event, payload_json
                        ) VALUES (%s, %s, %s, %s, 'JOB_SUPERSEDED_IN_FLIGHT', TRUE, %s::jsonb)
                        """,
                        (
                            str(tenant_id),
                            str(quote_case_uuid),
                            revision_label,
                            str(superseded_job_id),
                            canonicalize_jcs_bytes(
                                {"superseded_by_preemption_epoch": epoch_floor}
                            ).decode("utf-8"),
                        ),
                    )
                return len(rows)

    async def mark_demand_outbox_row_processed_async(
        self,
        *,
        tenant_id: UUID,
        event_id: UUID,
        lease_token: int,
    ) -> None:
        if tenant_id is None:
            raise PermissionError("TENANT_ID_REQUIRED_FOR_DEMAND_OUTBOX")
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    UPDATE public.demand_transactional_outbox
                       SET status = 'PROCESSED',
                           lease_owner = NULL,
                           lease_expires_at = NULL,
                           processed_at_utc = NOW()
                     WHERE tenant_id = %s
                       AND event_id = %s
                       AND lease_token = %s
                       AND status = 'LEASED'
                    """,
                    (str(tenant_id), str(event_id), int(lease_token)),
                )

    async def record_demand_outbox_row_failure_async(
        self,
        *,
        tenant_id: UUID,
        event_id: UUID,
        lease_token: int,
        error_code: str,
    ) -> None:
        _ = error_code
        if tenant_id is None:
            raise PermissionError("TENANT_ID_REQUIRED_FOR_DEMAND_OUTBOX")
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    UPDATE public.demand_transactional_outbox
                       SET status = CASE WHEN attempt_count >= max_attempts THEN 'DEAD_LETTER' ELSE 'PENDING' END,
                           lease_owner = NULL,
                           lease_expires_at = NULL
                     WHERE tenant_id = %s
                       AND event_id = %s
                       AND lease_token = %s
                       AND status = 'LEASED'
                    """,
                    (str(tenant_id), str(event_id), int(lease_token)),
                )


__all__ = ["PostgresDemandJobQueueAdapter"]

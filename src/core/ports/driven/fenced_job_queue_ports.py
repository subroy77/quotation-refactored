"""Ring 3A Driven Port for Platform Fenced Job Queue & Stateless `Weak-ETag` Batch Progress (`CA-03`).

Pure Python 3.12 Protocol (`0` Cloud/DB SDK imports, `0` `typing.Any`, `0` floats).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, runtime_checkable
from uuid import UUID

from src.core.contexts.platform_operations.fenced_job_lease_policy import (
    BatchExecutionMode,
    BatchProgressSnapshot,
    EnqueueBatchInput,
    FencedJobRecord,
    FencedLeaseReceipt,
    LeaseFencePolicy,
)
from src.core.shared_kernel.primitives import JsonObject

@runtime_checkable
class PlatformFencedJobQueuePort(Protocol):
    """Driven Port: `SKIP LOCKED` Fenced Queue & `Weak-ETag` Progress."""

    async def enqueue_batch(
        self,
        batch_input: EnqueueBatchInput,
    ) -> tuple[str, tuple[FencedJobRecord, ...]]: ...

    async def sweep_expired_poison_jobs_to_dead_letter(
        self,
        tenant_id: UUID,
    ) -> int: ...

    async def claim_next_fenced_job(
        self,
        tenant_id: UUID,
        *,
        worker_id: str,
        lease_ttl_seconds: int = 90,
        batch_id_filter: UUID | None = None,
        execution_mode_filter: BatchExecutionMode | None = None,
    ) -> FencedJobRecord | None: ...

    async def assert_and_renew_lease_fence(
        self,
        tenant_id: UUID,
        *,
        job_id: UUID,
        lease_token: int,
        step_elapsed_seconds: int = 0,
        completed_units: int | None = None,
        policy: LeaseFencePolicy = LeaseFencePolicy(),
    ) -> FencedLeaseReceipt: ...

    async def complete_fenced_job(
        self,
        tenant_id: UUID,
        *,
        job_id: UUID,
        lease_token: int,
        completed_units: int,
        result_summary: JsonObject | None = None,
    ) -> FencedJobRecord: ...

    async def record_fenced_job_failure(
        self,
        tenant_id: UUID,
        *,
        job_id: UUID,
        lease_token: int,
        error_code: str,
    ) -> FencedJobRecord: ...

    async def query_batch_progress(
        self,
        tenant_id: UUID,
        *,
        batch_id: UUID,
        since_seq: int = 0,
        if_none_match: str | None = None,
    ) -> BatchProgressSnapshot | None: ...

    async def get_latest_batch_id(
        self,
        tenant_id: UUID,
    ) -> str | None: ...

    async def record_consumer_inbox_receipt(
        self,
        tenant_id: UUID,
        *,
        consumer_group: str,
        event_idempotency_key: str,
        outbox_seq: int,
        outcome_status: str = "APPLIED_DELTA",
    ) -> bool: ...


@dataclass(frozen=True, slots=True)
class DemandOutboxEventRecord:
    """Claimed row from `040 demand_transactional_outbox`."""

    event_id: UUID
    tenant_id: UUID
    quote_case_uuid: UUID
    revision_label: str
    event_type: str
    event_idempotency_key: str
    lease_token: int
    payload_json: str
    traceparent: str | None = None


@runtime_checkable
class DemandOutboxConsumerPort(Protocol):
    """Driven worker protocol for leasing and acknowledging `040 demand_transactional_outbox` rows."""

    async def claim_next_outbox_event_async(
        self,
        *,
        tenant_id: UUID,
        worker_id: str,
        event_types: tuple[str, ...] = (),
    ) -> DemandOutboxEventRecord | None: ...

    async def mark_outbox_event_processed_async(
        self,
        *,
        tenant_id: UUID,
        event_id: UUID,
        lease_token: int,
    ) -> None: ...

    async def record_outbox_event_failure_async(
        self,
        *,
        tenant_id: UUID,
        event_id: UUID,
        lease_token: int,
        error_code: str,
    ) -> None: ...


@dataclass(frozen=True, slots=True)
class DemandRfqJobRecord:
    """Claimed row from `039 demand_rfq_jobs`."""

    job_id: UUID
    tenant_id: UUID
    quote_case_uuid: UUID
    revision_label: str
    preemption_epoch: int
    job_kind: str
    lease_token: int
    traceparent: str | None = None


@runtime_checkable
class DemandRfqJobDispatcherPort(Protocol):
    """Driven worker protocol for claiming and dispatching `039 demand_rfq_jobs`."""

    async def list_active_tenant_ids(self) -> tuple[UUID, ...]: ...

    async def claim_next_demand_job_async(
        self,
        *,
        tenant_id: UUID,
        worker_id: str,
        job_kinds: tuple[str, ...] = (),
    ) -> DemandRfqJobRecord | None: ...

    async def dispatch_demand_job_async(
        self,
        *,
        job: DemandRfqJobRecord,
    ) -> str: ...


__all__ = [
    "DemandOutboxConsumerPort",
    "DemandOutboxEventRecord",
    "DemandRfqJobDispatcherPort",
    "DemandRfqJobRecord",
    "PlatformFencedJobQueuePort",
]

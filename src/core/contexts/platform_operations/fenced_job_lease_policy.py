"""Ring 1: Pure Fenced Job Queue, Progress-Proved Sliding Lease & 4-Gear ETag Poller Domain (CA-03).

Coordinates (`RULE-03`):
- [Row 3: System of State & Flow x Col 1: Pure Python Domain Kernel (`0` I/O, `0` Floats, `0` Tenant Nouns)]
- Is It a Sidecar?: NO (`100%` deterministic stdlib domain algebra enforced by `FG-01` & `FG-09`).

Governing Invariants (`Q-S1P-01` / `Q-S1P-02` / `Q-S1P-12`):
1. Monotonic Kleppmann Fencing (`lease_token`): Every claim increments `lease_token + 1`; stale workers presenting
   a superseded `lease_token` or expired lease receive `StaleLeaseFencedError` (`409` equivalent) *before* and *after*
   external side-effects (`0` duplicate paid OCR calls, `0` zombie row overwrites).
2. Progress-Coupled Sliding `90s` Lease (`0` Blind Background Heartbeat Threads): Lease slides forward `+90s` only
   when forward work progress (`N = 5` units or active foreground poll response) is proved inside the `180s` per-step
   wall ceiling (`StepWallCeilingExceededError` prevents infinite poll livelock).
3. Stateless `Weak-ETag` (`304`) + `4-Gear` Auto-Halting Poller: Computes `W/"<batch_id>:<max_seq>:<in_flight>"` and
   transitions deterministically to `QUIESCENT_HALTED_0RPS` (`0 req/s`) the instant `in_flight_count == 0`.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from uuid import UUID


class BatchExecutionMode(StrEnum):
    """Execution mode for batch workers (`Fork F2-A`: real KEDA job vs instant demo drain)."""

    KEDA_ACA_JOB = "KEDA_ACA_JOB"
    INSTANT_DRAIN = "INSTANT_DRAIN"


class FencedJobStatus(StrEnum):
    """Canonical lifecycle states of a fenced background job (`Q-S1P-01`)."""

    QUEUED = "QUEUED"
    LEASED_RUNNING = "LEASED_RUNNING"
    SUCCEEDED = "SUCCEEDED"
    AWAITING_STEWARD_TRIAGE = "AWAITING_STEWARD_TRIAGE"
    DEAD_LETTER_STEWARD_ALERT = "DEAD_LETTER_STEWARD_ALERT"


IN_FLIGHT_JOB_STATUSES: frozenset[FencedJobStatus] = frozenset(
    {
        FencedJobStatus.QUEUED,
        FencedJobStatus.LEASED_RUNNING,
    }
)

TERMINAL_OR_PARKED_JOB_STATUSES: frozenset[FencedJobStatus] = frozenset(
    {
        FencedJobStatus.SUCCEEDED,
        FencedJobStatus.AWAITING_STEWARD_TRIAGE,
        FencedJobStatus.DEAD_LETTER_STEWARD_ALERT,
    }
)


class SimulatedJobBehavior(StrEnum):
    """Deterministic fault-injection modes for `M0 #03` rehearsal items."""

    NORMAL = "NORMAL"
    TRANSIENT_FAIL_ONCE = "TRANSIENT_FAIL_ONCE"
    POISON_FAIL_ALWAYS = "POISON_FAIL_ALWAYS"


class SlidingLeaseGuardDisposition(StrEnum):
    """Pure decision returned before external paid I/O or inside foreground poll loops."""

    OK_HOLDING_LEASE = "OK_HOLDING_LEASE"
    RENEW_SLIDING_LEASE = "RENEW_SLIDING_LEASE"
    REJECT_LEASE_EXPIRED = "REJECT_LEASE_EXPIRED"
    REJECT_STEP_WALL_EXCEEDED = "REJECT_STEP_WALL_EXCEEDED"


class AdaptivePollerGear(StrEnum):
    """4-Gear scale-to-zero browser polling state machine (`Q-S1P-12`)."""

    GEAR_1_ACTIVE_1500MS = "GEAR_1_ACTIVE_1500MS"
    GEAR_2_HIDDEN_10000MS = "GEAR_2_HIDDEN_10000MS"
    GEAR_3_QUIESCENT_HALTED_0RPS = "GEAR_3_QUIESCENT_HALTED_0RPS"
    GEAR_4_FAULT_BACKOFF = "GEAR_4_FAULT_BACKOFF"


class StaleLeaseFencedError(PermissionError):
    """Raised (`HTTP 409` equivalent) when a worker's `lease_token` or TTL was superseded (`Q-S1P-01`)."""


class StepWallCeilingExceededError(TimeoutError):
    """Raised when a single micro-step exceeds `max_step_wall_seconds` (`180s`), preventing poll livelock."""


@dataclass(frozen=True, slots=True)
class LeaseFencePolicy:
    """Integer-second lease & timeout parameters (`0` floats per `FG-09`)."""

    lease_ttl_seconds: int = 90
    min_pre_io_remaining_seconds: int = 20
    renew_after_elapsed_seconds: int = 30
    max_step_wall_seconds: int = 180
    per_http_call_timeout_seconds: int = 45
    default_max_attempts: int = 3

    def __post_init__(self) -> None:
        if self.lease_ttl_seconds < 10:
            raise ValueError("lease_ttl_seconds must be >= 10 seconds.")
        if self.per_http_call_timeout_seconds >= self.lease_ttl_seconds:
            raise ValueError("per_http_call_timeout_seconds must be strictly less than lease_ttl_seconds.")
        if self.min_pre_io_remaining_seconds >= self.lease_ttl_seconds:
            raise ValueError("min_pre_io_remaining_seconds must be strictly less than lease_ttl_seconds.")
        if self.max_step_wall_seconds < self.lease_ttl_seconds:
            raise ValueError("max_step_wall_seconds must be >= lease_ttl_seconds.")


def evaluate_sliding_lease_guard(
    *,
    lease_remaining_seconds: int,
    elapsed_since_last_touch_seconds: int,
    step_elapsed_seconds: int,
    policy: LeaseFencePolicy = LeaseFencePolicy(),
) -> SlidingLeaseGuardDisposition:
    """Pure pre-I/O and foreground-poll lease evaluator (`Q-S1P-01` x `Q-S1P-02`).

    - Rejects expired leases (`<= 0s` remaining) before any external paid API call can fire.
    - Rejects runaway steps exceeding `max_step_wall_seconds` (`180s`) so slow-poll loops cannot livelock.
    - Requests a `+90s` sliding renewal whenever remaining TTL drops below `min_pre_io_remaining_seconds` (`20s`)
      or `elapsed_since_last_touch_seconds >= renew_after_elapsed_seconds` (`30s`).
    """
    if step_elapsed_seconds > policy.max_step_wall_seconds:
        return SlidingLeaseGuardDisposition.REJECT_STEP_WALL_EXCEEDED
    if lease_remaining_seconds <= 0:
        return SlidingLeaseGuardDisposition.REJECT_LEASE_EXPIRED
    if (
        lease_remaining_seconds < policy.min_pre_io_remaining_seconds
        or elapsed_since_last_touch_seconds >= policy.renew_after_elapsed_seconds
    ):
        return SlidingLeaseGuardDisposition.RENEW_SLIDING_LEASE
    return SlidingLeaseGuardDisposition.OK_HOLDING_LEASE


def compute_batch_weak_etag(batch_id: UUID | str, max_progress_seq: int, in_flight_count: int) -> str:
    """Computes RFC-9110 `Weak-ETag` for `< 2 ms` `304 Not Modified` batch progress probes (`Q-S1P-12`)."""
    return f'W/"{batch_id}:{int(max_progress_seq)}:{int(in_flight_count)}"'


def compute_next_poller_gear_and_delay_ms(
    *,
    quiescent: bool,
    tab_visible: bool,
    consecutive_errors: int,
) -> tuple[AdaptivePollerGear, int]:
    """Pure 4-Gear transition function (`0` ms == disarm timer completely at `0 req/s`)."""
    if consecutive_errors > 0:
        shift = min(consecutive_errors - 1, 3)
        backoff_ms = 1500 * (2**shift)
        return AdaptivePollerGear.GEAR_4_FAULT_BACKOFF, backoff_ms
    if quiescent:
        return AdaptivePollerGear.GEAR_3_QUIESCENT_HALTED_0RPS, 0
    if not tab_visible:
        return AdaptivePollerGear.GEAR_2_HIDDEN_10000MS, 10000
    return AdaptivePollerGear.GEAR_1_ACTIVE_1500MS, 1500


@dataclass(frozen=True, slots=True)
class NewFencedJobItemInput:
    """Single item specification when enqueueing a batch."""

    item_index: int
    item_label: str
    source_kind: str
    file_sha256: str
    total_units: int = 3
    priority: int = 0
    claim_check_uri: str | None = None
    simulated_behavior: SimulatedJobBehavior = SimulatedJobBehavior.NORMAL


@dataclass(frozen=True, slots=True)
class EnqueueBatchInput:
    """Transactional batch creation request (`1` header + `N` fenced jobs)."""

    batch_id: UUID
    tenant_id: UUID
    created_by_oid: UUID
    created_by_display: str
    batch_label: str
    execution_mode: BatchExecutionMode
    w3c_traceparent: str
    items: tuple[NewFencedJobItemInput, ...]
    batch_kind: str = "M0_HEARTBEAT_REHEARSAL"
    max_attempts: int = 3


@dataclass(frozen=True, slots=True)
class FencedJobRecord:
    """Authoritative state of one fenced queue job."""

    job_id: str
    batch_id: str
    tenant_id: str
    item_index: int
    item_label: str
    source_kind: str
    file_sha256: str
    claim_check_uri: str | None
    status: str
    priority: int
    lease_owner: str | None
    lease_token: int
    lease_expires_at_utc: str | None
    attempt_count: int
    max_attempts: int
    completed_units: int
    total_units: int
    progress_seq: int
    w3c_traceparent: str
    simulated_behavior: str
    last_error_code: str | None = None
    result_summary: dict[str, object] = field(default_factory=dict)
    updated_at_utc: str = ""


@dataclass(frozen=True, slots=True)
class FencedLeaseReceipt:
    """Returned when a pre-I/O or sliding progress fence check succeeds."""

    job_id: str
    lease_token: int
    progress_seq: int
    completed_units: int
    lease_remaining_seconds: int
    renewed: bool


@dataclass(frozen=True, slots=True)
class BatchProgressCounts:
    """Aggregate status counts across a batch (`Q-S1P-12`)."""

    total: int
    in_flight: int
    queued: int
    leased_running: int
    succeeded: int
    awaiting_triage: int
    dead_letter_errors: int


@dataclass(frozen=True, slots=True)
class BatchProgressSnapshot:
    """Stateless delta + `Weak-ETag` response model (`304` or `200` delta)."""

    batch_id: str
    tenant_id: str
    batch_label: str
    execution_mode: str
    created_by_display: str
    created_at_utc: str
    cursor_seq: int
    weak_etag: str
    quiescent: bool
    not_modified_304: bool
    counts: BatchProgressCounts
    changed_jobs: tuple[FencedJobRecord, ...]

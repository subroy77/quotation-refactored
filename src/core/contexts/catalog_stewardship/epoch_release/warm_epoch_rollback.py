"""Pure Core `N = 3` Warm-Partition Rollback & Monotonic `activation_seq` Governor (`src/core/domain/supply_warm_epoch_rollback.py` — Q-SS-31).

Coordinates (`RULE-03`):
- [Row 1: System of Record + Row 3: System of State & Flow x Col 1: In-Engine Pure Symbolic Core]
- Is It a Sidecar?: NO (`0` SDKs, `0` floats, `0` tenant/domain strings; governs `< 50 ms` warm pointer rollback & ref-counted ring eviction).
"""

from __future__ import annotations

from dataclasses import dataclass

from src.core.shared_kernel.identity_and_governance import GovernanceLane


WARM_PARTITION_RING_CAPACITY: int = 3


@dataclass(frozen=True, slots=True)
class WarmEpochBankDescriptor:
    """State of a historical or active epoch bank in the `N = 3` PG16 / local warm ring."""

    cartridge_epoch_id: str
    epoch_sha256: str
    latest_activation_seq: int
    has_active_safety_recall: bool
    open_quote_draft_refcount: int
    partition_attached: bool


@dataclass(frozen=True, slots=True)
class RollbackGateVerdict:
    """Pre-commit verdict for `< 50 ms` pointer rollback (`activation_seq` strictly increases on rollback!)."""

    allowed: bool
    required_lane: GovernanceLane
    next_monotonic_activation_seq: int
    rejection_code: str | None


def evaluate_rollback_eligibility_and_lane(
    *,
    current_max_activation_seq: int,
    target_bank: WarmEpochBankDescriptor,
    emergency_safety_brake: bool = False,
    current_epoch_had_safety_tightening: bool = False,
    current_epoch_had_safety_widening: bool = False,
    lane2_distinct_cosigned: bool = False,
) -> RollbackGateVerdict:
    """Enforces monotonic `activation_seq + 1`, unconditional `SAFETY_RECALLED` block, and 3-lane rollback directionality."""
    next_seq = current_max_activation_seq + 1
    if not target_bank.partition_attached:
        return RollbackGateVerdict(
            allowed=False,
            required_lane=GovernanceLane.LANE_1_ROUTINE_STEWARD_1KEY,
            next_monotonic_activation_seq=next_seq,
            rejection_code="TARGET_EPOCH_COLD_HYDRATE_REQUIRED_FIRST",
        )

    # Option B1-Strict: Safety-recalled epochs can NEVER be revived via warm-pointer rollback (`0` override!).
    if target_bank.has_active_safety_recall:
        return RollbackGateVerdict(
            allowed=False,
            required_lane=GovernanceLane.LANE_2_SAFETY_DISTINCT_2KEY,
            next_monotonic_activation_seq=next_seq,
            rejection_code="ROLLBACK_TO_SAFETY_RECALLED_EPOCH_BLOCKED",
        )

    # Rolling back FROM an active safety-tightening epoch (`E2 -> E1`) re-widens bounds -> requires distinct 2-Key Lane 2!
    if current_epoch_had_safety_tightening:
        if not lane2_distinct_cosigned:
            return RollbackGateVerdict(
                allowed=False,
                required_lane=GovernanceLane.LANE_2_SAFETY_DISTINCT_2KEY,
                next_monotonic_activation_seq=next_seq,
                rejection_code="ROLLBACK_FROM_SAFETY_TIGHTENING_REQUIRES_LANE2_2KEY",
            )
        return RollbackGateVerdict(
            allowed=True,
            required_lane=GovernanceLane.LANE_2_SAFETY_DISTINCT_2KEY,
            next_monotonic_activation_seq=next_seq,
            rejection_code=None,
        )

    lane = (
        GovernanceLane.LANE_3_EMERGENCY_SOLO_SAFETY_BRAKE
        if (emergency_safety_brake or current_epoch_had_safety_widening)
        else GovernanceLane.LANE_1_ROUTINE_STEWARD_1KEY
    )
    return RollbackGateVerdict(
        allowed=True,
        required_lane=lane,
        next_monotonic_activation_seq=next_seq,
        rejection_code=None,
    )


def select_evictable_warm_partitions(
    banks: tuple[WarmEpochBankDescriptor, ...],
    *,
    ring_capacity: int = WARM_PARTITION_RING_CAPACITY,
) -> tuple[str, ...]:
    """Selects attached epochs outside the top-`N` `latest_activation_seq` ring with `open_quote_draft_refcount == 0` for `DETACH PARTITION CONCURRENTLY`."""
    attached = [b for b in banks if b.partition_attached]
    ordered = sorted(attached, key=lambda b: (-b.latest_activation_seq, b.cartridge_epoch_id))
    protected_ids = {b.cartridge_epoch_id for b in ordered[: max(1, ring_capacity)]}
    evictable: list[str] = []
    for bank in ordered[max(1, ring_capacity) :]:
        if bank.cartridge_epoch_id not in protected_ids and bank.open_quote_draft_refcount == 0:
            evictable.append(bank.cartridge_epoch_id)
    return tuple(evictable)

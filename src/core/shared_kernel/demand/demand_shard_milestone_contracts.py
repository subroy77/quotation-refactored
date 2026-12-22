"""Ring 0 Shared Kernel Vertical Milestones, Plan Critique & Shard Disjointness Contracts (`Q-DS-33`).

Pure Python stdlib frozen value objects and evaluators (`0` upward imports, `0` floats, `0` `Any`, `0` math).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from fnmatch import fnmatch


class VerticalBuildMilestoneCode(StrEnum):
    """Five thin end-to-end vertical Demand build milestones (0 big-bang integration)."""

    MILESTONE_FOUNDATION_FREEZE = "MILESTONE_FOUNDATION_FREEZE"
    MILESTONE_INTAKE_AND_COMPLIANCE = "MILESTONE_INTAKE_AND_COMPLIANCE"
    MILESTONE_PHYSICS_COPILOT_GLASSBOX = "MILESTONE_PHYSICS_COPILOT_GLASSBOX"
    MILESTONE_GOVERNANCE_EXPORTS_CLOUD = "MILESTONE_GOVERNANCE_EXPORTS_CLOUD"
    MILESTONE_CRUCIBLE_AND_EPOCH_SEAL = "MILESTONE_CRUCIBLE_AND_EPOCH_SEAL"


class PlanCritiqueTriggerKind(StrEnum):
    """Five topological INV-EP-07 Substrate-Inward Plan Critique triggers (never raw LOC)."""

    LAYER_POSET_BOUNDARY_CROSSING = "LAYER_POSET_BOUNDARY_CROSSING"
    SHARED_SCHEMA_OR_MANIFEST_SEAM = "SHARED_SCHEMA_OR_MANIFEST_SEAM"
    MULTI_AGENT_PARALLEL_SHARD_BARRIER = "MULTI_AGENT_PARALLEL_SHARD_BARRIER"
    SECURITY_OR_SUPPLY_SEAM_BULKHEAD = "SECURITY_OR_SUPPLY_SEAM_BULKHEAD"
    METROLOGY_OR_SENSOR_RATCHET = "METROLOGY_OR_SENSOR_RATCHET"


def _is_strict_int(value: object) -> bool:
    """Rejects bool-as-int (P-44) because isinstance(True, int) is True in Python."""
    return isinstance(value, int) and not isinstance(value, bool)


@dataclass(frozen=True, slots=True)
class ShardFileLeaseContract:
    """Immutable POSIX glob file-ownership lease for one execution wave shard."""

    shard_code: str
    wave_number: int
    milestone_codes: tuple[VerticalBuildMilestoneCode, ...]
    writable_globs: tuple[str, ...]
    excluded_globs: tuple[str, ...]

    def __post_init__(self) -> None:
        if not self.shard_code.strip():
            raise ValueError("SHARD_LEASE_EMPTY_CODE")
        if "\n" in self.shard_code or "\r" in self.shard_code:
            raise ValueError("SHARD_LEASE_CONTROL_CHAR_FORBIDDEN:shard_code")
        if not _is_strict_int(self.wave_number) or self.wave_number not in (1, 2, 3):
            raise ValueError(f"SHARD_LEASE_INVALID_WAVE:{self.wave_number}")
        if not self.milestone_codes:
            raise ValueError(f"SHARD_LEASE_EMPTY_MILESTONES:{self.shard_code}")
        if any(not isinstance(code, VerticalBuildMilestoneCode) for code in self.milestone_codes):
            raise ValueError(f"SHARD_LEASE_INVALID_MILESTONE_TYPE:{self.shard_code}")
        if not self.writable_globs:
            raise ValueError(f"SHARD_LEASE_EMPTY_WRITABLE_GLOBS:{self.shard_code}")
        for pat in self.writable_globs + self.excluded_globs:
            if not pat.strip():
                raise ValueError(f"SHARD_LEASE_EMPTY_GLOB:{self.shard_code}")
            if "\n" in pat or "\r" in pat:
                raise ValueError(f"SHARD_LEASE_CONTROL_CHAR_FORBIDDEN:{pat!r}")
            if pat.startswith("!"):
                raise ValueError(f"SHARD_LEASE_LEADING_BANG_FORBIDDEN:{pat}")
            if ".." in pat or "{" in pat:
                raise ValueError(f"SHARD_LEASE_NON_POSIX_OR_TRAVERSAL_GLOB:{pat}")


@dataclass(frozen=True, slots=True)
class PreShardContractFreezeReceipt:
    """Wave-1 Shard S0 exit receipt proving frozen ports, behavioral doubles, and disjointness."""

    frozen_port_count: int
    covered_port_protocol_count: int
    uncovered_port_protocol_count: int
    frozen_fake_double_count: int
    wave2_overlap_paths: tuple[str, ...]
    barrier_overlap_paths: tuple[str, ...]
    uncovered_design_paths: tuple[str, ...]
    missing_fitness_exclusions: tuple[str, ...]
    critique_triggers_cleared: tuple[PlanCritiqueTriggerKind, ...]
    freeze_barrier_passed: bool

    def __post_init__(self) -> None:
        for field_name, value in (
            ("frozen_port_count", self.frozen_port_count),
            ("covered_port_protocol_count", self.covered_port_protocol_count),
            ("uncovered_port_protocol_count", self.uncovered_port_protocol_count),
            ("frozen_fake_double_count", self.frozen_fake_double_count),
        ):
            if not _is_strict_int(value):
                raise ValueError(f"FREEZE_RECEIPT_INVALID_COUNT_TYPE:{field_name}")
            if value < 0:
                raise ValueError(f"FREEZE_RECEIPT_NEGATIVE_COUNT:{field_name}")
        if (
            self.covered_port_protocol_count + self.uncovered_port_protocol_count
            != self.frozen_port_count
        ):
            raise ValueError("FREEZE_RECEIPT_PORT_COVERAGE_MISMATCH")
        if not isinstance(self.freeze_barrier_passed, bool):
            raise ValueError("FREEZE_RECEIPT_INVALID_PASSED_TYPE")
        if any(
            not isinstance(trigger, PlanCritiqueTriggerKind)
            for trigger in self.critique_triggers_cleared
        ):
            raise ValueError("FREEZE_RECEIPT_INVALID_TRIGGER_TYPE")
        receipt_criteria_clean = (
            len(self.wave2_overlap_paths) == 0
            and len(self.barrier_overlap_paths) == 0
            and len(self.uncovered_design_paths) == 0
            and len(self.missing_fitness_exclusions) == 0
            and self.frozen_port_count > 0
            and self.frozen_fake_double_count > 0
            and self.uncovered_port_protocol_count == 0
            and len(set(self.critique_triggers_cleared)) == len(PlanCritiqueTriggerKind)
        )
        if self.freeze_barrier_passed and not receipt_criteria_clean:
            raise ValueError("FREEZE_RECEIPT_CONTRADICTORY_PASS_VERDICT")


def _matches_glob_pattern(rel_posix_path: str, pat: str) -> bool:
    """Matches POSIX paths with architecture_sensor_engine.py /** prefix parity."""
    norm_path = rel_posix_path.lstrip("/")
    norm_pat = pat.lstrip("/")
    if norm_pat.endswith("/**"):
        prefix = norm_pat[:-3].rstrip("/")
        return norm_path == prefix or norm_path.startswith(f"{prefix}/")
    return fnmatch(norm_path, norm_pat)


def _matches_shard_lease(rel_posix_path: str, lease: ShardFileLeaseContract) -> bool:
    included = any(_matches_glob_pattern(rel_posix_path, pat) for pat in lease.writable_globs)
    if not included:
        return False
    return not any(_matches_glob_pattern(rel_posix_path, pat) for pat in lease.excluded_globs)


def verify_pre_shard_freeze_and_disjointness(
    *,
    leases: tuple[ShardFileLeaseContract, ...],
    candidate_paths: tuple[str, ...],
    required_wave3_fitness_exclusions: tuple[str, ...],
    frozen_port_count: int,
    covered_port_protocol_count: int,
    frozen_fake_double_count: int,
    critique_triggers_cleared: tuple[PlanCritiqueTriggerKind, ...],
    allowed_sequential_wave1_wave3_paths: tuple[str, ...] = (
        "architecture_manifest.json",
        ".adlc/manifest.json",
    ),
) -> PreShardContractFreezeReceipt:
    """Verifies Wave-2 & Wave-1/Wave-2 barrier disjointness, 100% coverage, port double closure, and P-25 exclusions."""
    for arg_name, value in (
        ("frozen_port_count", frozen_port_count),
        ("covered_port_protocol_count", covered_port_protocol_count),
        ("frozen_fake_double_count", frozen_fake_double_count),
    ):
        if not _is_strict_int(value):
            raise ValueError(f"FREEZE_VERIFY_INVALID_COUNT_TYPE:{arg_name}")
        if value < 0:
            raise ValueError(f"FREEZE_VERIFY_NEGATIVE_COUNT:{arg_name}")
    if covered_port_protocol_count > frozen_port_count:
        raise ValueError("FREEZE_VERIFY_COVERED_EXCEEDS_FROZEN")

    wave1 = tuple(lease for lease in leases if lease.wave_number == 1)
    wave2 = tuple(lease for lease in leases if lease.wave_number == 2)
    wave3 = tuple(lease for lease in leases if lease.wave_number == 3)
    allowed_handoffs = frozenset(p.lstrip("/") for p in allowed_sequential_wave1_wave3_paths)

    wave2_overlaps: list[str] = []
    barrier_overlaps: list[str] = []
    uncovered: list[str] = []
    norm_candidates = sorted(set(p.lstrip("/") for p in candidate_paths))
    for path in norm_candidates:
        owners_w1 = [lease.shard_code for lease in wave1 if _matches_shard_lease(path, lease)]
        owners_w2 = [lease.shard_code for lease in wave2 if _matches_shard_lease(path, lease)]
        owners_w3 = [lease.shard_code for lease in wave3 if _matches_shard_lease(path, lease)]
        if not (owners_w1 or owners_w2 or owners_w3):
            uncovered.append(path)
        if len(owners_w2) > 1:
            wave2_overlaps.append(f"{path}:{','.join(owners_w2)}")
        has_barrier_overlap = (
            len(owners_w1) > 1
            or len(owners_w3) > 1
            or bool(owners_w1 and owners_w2)
            or bool(owners_w2 and owners_w3)
            or (bool(owners_w1 and owners_w3) and path not in allowed_handoffs)
        )
        if has_barrier_overlap:
            barrier_overlaps.append(f"{path}:{','.join(owners_w1 + owners_w2 + owners_w3)}")

    missing_excl: list[str] = []
    for req_path in sorted(set(p.lstrip("/") for p in required_wave3_fitness_exclusions)):
        if not wave3 or any(_matches_shard_lease(req_path, lease) for lease in wave3):
            missing_excl.append(req_path)

    uncovered_ports = frozen_port_count - covered_port_protocol_count
    passed = (
        len(wave1) > 0
        and len(wave2) > 0
        and len(wave3) > 0
        and len(norm_candidates) > 0
        and len(wave2_overlaps) == 0
        and len(barrier_overlaps) == 0
        and len(uncovered) == 0
        and len(missing_excl) == 0
        and frozen_port_count > 0
        and frozen_fake_double_count > 0
        and uncovered_ports == 0
        and len(set(critique_triggers_cleared)) == len(PlanCritiqueTriggerKind)
    )
    return PreShardContractFreezeReceipt(
        frozen_port_count=frozen_port_count,
        covered_port_protocol_count=covered_port_protocol_count,
        uncovered_port_protocol_count=uncovered_ports,
        frozen_fake_double_count=frozen_fake_double_count,
        wave2_overlap_paths=tuple(wave2_overlaps),
        barrier_overlap_paths=tuple(barrier_overlaps),
        uncovered_design_paths=tuple(uncovered),
        missing_fitness_exclusions=tuple(missing_excl),
        critique_triggers_cleared=critique_triggers_cleared,
        freeze_barrier_passed=passed,
    )


__all__: tuple[str, ...] = (
    "PlanCritiqueTriggerKind",
    "PreShardContractFreezeReceipt",
    "ShardFileLeaseContract",
    "VerticalBuildMilestoneCode",
    "verify_pre_shard_freeze_and_disjointness",
)

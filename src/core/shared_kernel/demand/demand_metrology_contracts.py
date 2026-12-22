"""Ring 0 Shared Kernel Two-Speed Metrology, Single-Pass AST Snapshot & Witness Contracts (`Q-DS-32`).

Pure Python stdlib frozen value objects and evaluators (`0` upward imports, `0` floats, `0` `Any`, `0` math).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
import re

_INV_ID_RE = re.compile(r"\AINV-[A-Z0-9][A-Z0-9.-]{2,63}\Z", re.ASCII)

_SHA256_LOWER_RE = re.compile(r"\A[0-9a-f]{64}\Z", re.ASCII)

FAST_ALGEBRAIC_CORE_BUDGET_MS: int = 2_000

FULL_PHASE_3A_PURE_CPU_BUDGET_MS: int = 10_000

PHASE_3B_LIVE_SUBSTRATE_BUDGET_MS: int = 900_000


def _require_strict_int(value: int, field_name: str) -> None:
    """Rejects bool-as-int and non-integer types per P-44 exact numeric contract hygiene."""
    if type(value) is not int:
        raise TypeError(f"METROLOGY_STRICT_INT_REQUIRED:{field_name}")


class MetrologyExecutionTier(StrEnum):
    """Honest multi-tier verification budgets (0 fast-bypass modes permitted per bw01)."""

    FAST_ALGEBRAIC_CORE = "FAST_ALGEBRAIC_CORE"
    FULL_PHASE_3A_PURE_CPU = "FULL_PHASE_3A_PURE_CPU"
    PHASE_3B_LIVE_SUBSTRATE = "PHASE_3B_LIVE_SUBSTRATE"


def _tier_budget_ceiling_ms(execution_tier: MetrologyExecutionTier) -> int:
    """Returns the tighten-only upper budget ceiling for a metrology execution tier (P-45)."""
    if execution_tier is MetrologyExecutionTier.FAST_ALGEBRAIC_CORE:
        return FAST_ALGEBRAIC_CORE_BUDGET_MS
    if execution_tier is MetrologyExecutionTier.FULL_PHASE_3A_PURE_CPU:
        return FULL_PHASE_3A_PURE_CPU_BUDGET_MS
    if execution_tier is MetrologyExecutionTier.PHASE_3B_LIVE_SUBSTRATE:
        return PHASE_3B_LIVE_SUBSTRATE_BUDGET_MS
    raise ValueError(f"UNKNOWN_METROLOGY_EXECUTION_TIER:{execution_tier!r}")


@dataclass(frozen=True, slots=True)
class ParsedRepoAstMetrics:
    """Single-pass AST snapshot telemetry proving 1x parse and metamorphic hb09 parity (LM-41)."""

    scanned_py_file_count: int
    ast_parse_invocations: int
    total_ast_node_count: int
    parse_elapsed_ms: int
    hb09_snapshot_equivalence_verified: bool

    def __post_init__(self) -> None:
        _require_strict_int(self.scanned_py_file_count, "scanned_py_file_count")
        _require_strict_int(self.ast_parse_invocations, "ast_parse_invocations")
        _require_strict_int(self.total_ast_node_count, "total_ast_node_count")
        _require_strict_int(self.parse_elapsed_ms, "parse_elapsed_ms")
        if type(self.hb09_snapshot_equivalence_verified) is not bool:
            raise TypeError("METROLOGY_STRICT_BOOL_REQUIRED:hb09_snapshot_equivalence_verified")
        if self.scanned_py_file_count < 0 or self.ast_parse_invocations < 0:
            raise ValueError("METROLOGY_NEGATIVE_FILE_OR_PARSE_COUNT")
        if self.total_ast_node_count < 0 or self.parse_elapsed_ms < 0:
            raise ValueError("METROLOGY_NEGATIVE_NODE_OR_TIME_COUNT")


@dataclass(frozen=True, slots=True)
class WitnessSubsumptionTripleSpec:
    """Immutable INV-EP-10 (invariant, general sensor, deliberate break witness) registration record."""

    invariant_id: str
    gate_family_name: str
    sensor_module_relpath: str
    break_witness_test_name: str
    execution_tier: MetrologyExecutionTier
    witness_fail_verified: bool

    def __post_init__(self) -> None:
        if not _INV_ID_RE.fullmatch(self.invariant_id):
            raise ValueError(f"INVALID_INVARIANT_ID:{self.invariant_id}")
        if not self.gate_family_name.strip() or not self.sensor_module_relpath.strip():
            raise ValueError("EMPTY_SUBSUMPTION_GATE_OR_SENSOR_PATH")
        if ".." in self.sensor_module_relpath or "\\" in self.sensor_module_relpath:
            raise ValueError(f"INVALID_SUBSUMPTION_SENSOR_RELPATH:{self.sensor_module_relpath}")
        if not self.break_witness_test_name.strip():
            raise ValueError("EMPTY_BREAK_WITNESS_TEST_NAME")
        if type(self.witness_fail_verified) is not bool:
            raise TypeError("METROLOGY_STRICT_BOOL_REQUIRED:witness_fail_verified")


@dataclass(frozen=True, slots=True)
class TwoSpeedMetrologyGateReceipt:
    """Auditable verification receipt proving latency budget honesty, witness recall, and live parity."""

    execution_tier: MetrologyExecutionTier
    elapsed_ms: int
    budget_ms: int
    violation_count: int
    ast_metrics: ParsedRepoAstMetrics | None
    registered_witness_count: int
    verified_witness_count: int
    fast_bypass_flags_detected: int
    live_substrate_required: bool
    live_substrate_executed: bool
    gate_digest_sha256: str
    gate_passed: bool

    def __post_init__(self) -> None:
        _require_strict_int(self.elapsed_ms, "elapsed_ms")
        _require_strict_int(self.budget_ms, "budget_ms")
        _require_strict_int(self.violation_count, "violation_count")
        _require_strict_int(self.registered_witness_count, "registered_witness_count")
        _require_strict_int(self.verified_witness_count, "verified_witness_count")
        _require_strict_int(self.fast_bypass_flags_detected, "fast_bypass_flags_detected")
        for flag_name, flag_val in (
            ("live_substrate_required", self.live_substrate_required),
            ("live_substrate_executed", self.live_substrate_executed),
            ("gate_passed", self.gate_passed),
        ):
            if type(flag_val) is not bool:
                raise TypeError(f"METROLOGY_STRICT_BOOL_REQUIRED:{flag_name}")
        if not _SHA256_LOWER_RE.fullmatch(self.gate_digest_sha256):
            raise ValueError("INVALID_METROLOGY_GATE_DIGEST")
        if self.elapsed_ms < 0 or self.violation_count < 0:
            raise ValueError("INVALID_METROLOGY_TIMING_OR_VIOLATION_COUNT")
        tier_ceiling_ms = _tier_budget_ceiling_ms(self.execution_tier)
        if self.budget_ms <= 0 or self.budget_ms > tier_ceiling_ms:
            raise ValueError(f"METROLOGY_BUDGET_EXCEEDS_TIER_CEILING:{self.budget_ms}>{tier_ceiling_ms}")
        if (
            self.registered_witness_count < 0
            or self.verified_witness_count < 0
            or self.verified_witness_count > self.registered_witness_count
            or self.fast_bypass_flags_detected < 0
        ):
            raise ValueError("INVALID_METROLOGY_WITNESS_OR_BYPASS_COUNT")
        single_pass_ok = True
        if self.ast_metrics is not None:
            single_pass_ok = (
                self.ast_metrics.scanned_py_file_count > 0
                and self.ast_metrics.ast_parse_invocations == self.ast_metrics.scanned_py_file_count
                and self.ast_metrics.hb09_snapshot_equivalence_verified
            )
        live_ok = (not self.live_substrate_required) or self.live_substrate_executed
        expected_passed = (
            self.violation_count == 0
            and self.fast_bypass_flags_detected == 0
            and self.elapsed_ms < self.budget_ms
            and single_pass_ok
            and live_ok
            and self.registered_witness_count > 0
            and self.verified_witness_count == self.registered_witness_count
        )
        if self.gate_passed != expected_passed:
            raise ValueError("INCONSISTENT_METROLOGY_GATE_PASS_CLAIM")


def evaluate_two_speed_metrology_gate(
    *,
    execution_tier: MetrologyExecutionTier,
    elapsed_ms: int,
    violation_count: int,
    ast_metrics: ParsedRepoAstMetrics | None,
    triples: tuple[WitnessSubsumptionTripleSpec, ...],
    fast_bypass_flags_detected: int,
    live_substrate_required: bool,
    live_substrate_executed: bool,
    gate_digest_sha256: str,
) -> TwoSpeedMetrologyGateReceipt:
    """Enforces honest tier budgets, single-pass AST parsing, 100% witness recall, and fail-closed Phase 3B."""
    _require_strict_int(elapsed_ms, "elapsed_ms")
    _require_strict_int(violation_count, "violation_count")
    _require_strict_int(fast_bypass_flags_detected, "fast_bypass_flags_detected")
    budget_ms = _tier_budget_ceiling_ms(execution_tier)

    verified_count = sum(1 for t in triples if t.witness_fail_verified)
    single_pass_ok = True
    if ast_metrics is not None:
        single_pass_ok = (
            ast_metrics.scanned_py_file_count > 0
            and ast_metrics.ast_parse_invocations == ast_metrics.scanned_py_file_count
            and ast_metrics.hb09_snapshot_equivalence_verified
        )
    live_ok = (not live_substrate_required) or live_substrate_executed
    passed = (
        violation_count == 0
        and fast_bypass_flags_detected == 0
        and elapsed_ms < budget_ms
        and single_pass_ok
        and live_ok
        and len(triples) > 0
        and verified_count == len(triples)
    )
    return TwoSpeedMetrologyGateReceipt(
        execution_tier=execution_tier,
        elapsed_ms=elapsed_ms,
        budget_ms=budget_ms,
        violation_count=violation_count,
        ast_metrics=ast_metrics,
        registered_witness_count=len(triples),
        verified_witness_count=verified_count,
        fast_bypass_flags_detected=fast_bypass_flags_detected,
        live_substrate_required=live_substrate_required,
        live_substrate_executed=live_substrate_executed,
        gate_digest_sha256=gate_digest_sha256,
        gate_passed=passed,
    )


__all__: tuple[str, ...] = (
    "FAST_ALGEBRAIC_CORE_BUDGET_MS",
    "FULL_PHASE_3A_PURE_CPU_BUDGET_MS",
    "MetrologyExecutionTier",
    "PHASE_3B_LIVE_SUBSTRATE_BUDGET_MS",
    "ParsedRepoAstMetrics",
    "TwoSpeedMetrologyGateReceipt",
    "WitnessSubsumptionTripleSpec",
    "evaluate_two_speed_metrology_gate",
)

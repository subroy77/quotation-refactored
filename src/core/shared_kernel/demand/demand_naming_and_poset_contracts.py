"""Ring 0 Shared Kernel Bind-Once Naming, Two-Stage hb02 Ratchet & Layer Poset Contracts (`Q-DS-38`).

Pure Python stdlib frozen value objects and evaluators (`0` upward imports, `0` floats, `0` `Any`, `0` math).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
import re

_EPOCH_TAG_RE = re.compile(r"\Aepoch_([0-9]{4})\Z", re.ASCII)

_LEASE_ID_RE = re.compile(r"\ALEASE-[A-Z0-9][A-Z0-9-]{2,78}\Z", re.ASCII)

_GATE_TAG_RE = re.compile(r"\A[a-z0-9][a-z0-9_]{1,63}\Z", re.ASCII)

CANONICAL_CORE_LAYER_IDS: frozenset[str] = frozenset(
    {
        "shared_kernel",
        "systems",
        "contexts",
        "ports",
        "use_cases",
    }
)

CANONICAL_SHELL_LAYER_IDS: frozenset[str] = frozenset(
    {
        "inbound_adapters",
        "outbound_adapters",
        "composition_root",
    }
)

CANONICAL_ALL_LAYER_IDS: frozenset[str] = CANONICAL_CORE_LAYER_IDS | CANONICAL_SHELL_LAYER_IDS

CANONICAL_LAYER_DIR_PREFIXES: tuple[tuple[str, str], ...] = (
    ("shared_kernel", "src/core/shared_kernel/"),
    ("systems", "src/core/systems/"),
    ("contexts", "src/core/contexts/"),
    ("ports", "src/core/ports/"),
    ("use_cases", "src/core/use_cases/"),
    ("inbound_adapters", "src/adapters/driving/"),
    ("outbound_adapters", "src/adapters/driven/"),
    ("composition_root", "src/bootstrap/"),
)

CANONICAL_CONTEXT_SUBSCOPES: frozenset[str] = frozenset(
    {
        "catalog_stewardship",
        "commercial_pricing",
        "commercial_terms_risk",
        "intake_triage",
        "platform_operations",
        "proposal_closure",
        "requirements_compliance",
        "sourcing_costing",
        "technical_engineering",
    }
)

RETIRED_ARCHITECTURE_PATH_PREFIXES: tuple[str, ...] = (
    "src/core/domain",
    "src/cognition",
)

RESERVED_LIVE_HB04_IO_LEASE_PATHS: frozenset[str] = frozenset()

CANONICAL_HB02_FILE_REGEX: str = (
    r"(?:^|_)(?:bc\d[a-z]?|1a|1b|2_5|3_5|workflow_2|four_gate|cluster_[abcd]|"
    r"screen_?\d+|mode_?\d+|q_?s[a-z0-9_]+|q_?ds[0-9_]*|cap_?\d+|d_?1[ab]|"
    r"agent_?d\d+|stage_?s?\d+|phase_?\d+)(?:_|\.py$)"
)

WAVE1_HB02_SYMBOL_REGEX: str = (
    r"(?:^BC\d|Cluster[ABCD]|Screen\d+|Stage\d+(?:Partial|Po)|Mode\d+Tenant|"
    r"onboard_mode\d+|StageW\d+|NullCommercialV\d+|QDs\d+|Q_?DS_?\d*|"
    r"(?:^|_)q_?ds(?:_|\d|$)|(?:^|_)CAP_?\d+|(?:^|_)cap_?\d+|D1[AB]|"
    r"(?:^|_)d_?1[ab](?:_|$)|AgentD\d+|StageS?\d+|"
    r"(?:^|_)stage(?:_s\d+|_?(?:[0-79]|\d{2,}))(?:_|$)|(?:^|_)phase_?\d+(?:_|$)|Phase\d+)"
)

WAVE3_FINAL_HB02_SYMBOL_REGEX: str = (
    r"(?:^BC\d|Cluster[ABCD]|Screen\d+|Stage\d+(?:Partial|Po)|Mode\d+Tenant|"
    r"onboard_mode\d+|StageW\d+|NullCommercialV\d+|QDs\d+|Q_?DS_?\d*|"
    r"(?:^|_)q_?ds(?:_|\d|$)|(?:^|_)CAP_?\d+|(?:^|_)cap_?\d+|D1[AB]|"
    r"(?:^|_)d_?1[ab](?:_|$)|AgentD\d+|StageS?\d+|"
    r"(?:^|_)stage_?s?\d+(?:_|$)|(?:^|_)phase_?\d+(?:_|$)|Phase\d+)"
)


class Hb02RatchetStage(StrEnum):
    """Two-stage hb02 meta-coordinate tightening lifecycle closing LM-40 without Wave-1 CI breakage."""

    WAVE1_PRE_PROPOSAL_RENAME = "WAVE1_PRE_PROPOSAL_RENAME"
    WAVE3_FINAL_CLOSED = "WAVE3_FINAL_CLOSED"


@dataclass(frozen=True, slots=True)
class DemandScaffoldingLeaseSpec:
    """Immutable descriptor governing architecture_manifest.json scaffolding_leases and gate segregation."""

    lease_id: str
    target_relpath: str
    gate_tag: str
    expires_at_epoch: str
    reason: str
    is_live_single_mode_io_violation: bool = False

    def __post_init__(self) -> None:
        if not _LEASE_ID_RE.fullmatch(self.lease_id):
            raise ValueError(f"INVALID_LEASE_ID: {self.lease_id!r}")
        if not self.target_relpath.strip() or "\\" in self.target_relpath or ".." in self.target_relpath:
            raise ValueError(f"INVALID_LEASE_TARGET_RELPATH: {self.target_relpath!r}")
        if not _GATE_TAG_RE.fullmatch(self.gate_tag):
            raise ValueError(f"INVALID_LEASE_GATE_TAG: {self.gate_tag!r}")
        if not _EPOCH_TAG_RE.fullmatch(self.expires_at_epoch):
            raise ValueError(f"INVALID_LEASE_EXPIRES_AT_EPOCH: {self.expires_at_epoch!r}")
        if not self.reason.strip():
            raise ValueError("LEASE_EMPTY_REASON")


@dataclass(frozen=True, slots=True)
class LayerPosetPlacementRecord:
    """Declarative placement witness proving a production module obeys the 5-layer / 9-subscope C-F10 law."""

    module_relpath: str
    layer_id: str
    context_subscope: str | None = None
    reachable_from_entrypoint: bool = True

    def __post_init__(self) -> None:
        if not self.module_relpath.endswith(".py") or "\\" in self.module_relpath or ".." in self.module_relpath:
            raise ValueError(f"INVALID_MODULE_RELPATH: {self.module_relpath!r}")
        if self.layer_id not in CANONICAL_ALL_LAYER_IDS:
            raise ValueError(f"UNKNOWN_LAYER_ID: {self.layer_id!r}")


@dataclass(frozen=True, slots=True)
class MetaCoordinateAuditReceipt:
    """Immutable audit receipt produced by validating filenames and AST symbols under an hb02 ratchet stage."""

    ratchet_stage: Hb02RatchetStage
    scanned_file_count: int
    scanned_symbol_count: int
    file_violations: tuple[str, ...] = ()
    symbol_violations: tuple[str, ...] = ()
    passed: bool = True

    def __post_init__(self) -> None:
        if self.scanned_file_count < 0 or self.scanned_symbol_count < 0:
            raise ValueError("AUDIT_RECEIPT_NEGATIVE_SCAN_COUNT")
        has_violations = bool(self.file_violations or self.symbol_violations)
        if self.passed and has_violations:
            raise ValueError("AUDIT_RECEIPT_PASSED_TRUE_WITH_VIOLATIONS")
        if not self.passed and not has_violations:
            raise ValueError("AUDIT_RECEIPT_PASSED_FALSE_WITHOUT_VIOLATIONS")


def active_hb02_symbol_pattern_for_stage(ratchet_stage: Hb02RatchetStage) -> str:
    """Returns the exact compiled-clean hb02 symbol regex locked for the given ratchet stage."""
    if ratchet_stage == Hb02RatchetStage.WAVE1_PRE_PROPOSAL_RENAME:
        return WAVE1_HB02_SYMBOL_REGEX
    return WAVE3_FINAL_HB02_SYMBOL_REGEX


def _parse_epoch_number(epoch_tag: str) -> int:
    match = _EPOCH_TAG_RE.fullmatch(epoch_tag)
    if match is None:
        raise ValueError(f"INVALID_EPOCH_TAG: {epoch_tag!r}")
    return int(match.group(1))


def validate_demand_scaffolding_lease(
    *,
    lease: DemandScaffoldingLeaseSpec,
    current_epoch_tag: str,
) -> DemandScaffoldingLeaseSpec:
    """Enforces non-expiration and strict hb04 vs descriptive non-hb04/non-hb03 gate segregation."""
    current_num = _parse_epoch_number(current_epoch_tag)
    expiry_num = _parse_epoch_number(lease.expires_at_epoch)
    if current_num > expiry_num:
        raise ValueError(
            f"EXPIRED_SCAFFOLDING_LEASE:{lease.lease_id}:{lease.expires_at_epoch}<{current_epoch_tag}"
        )
    if lease.gate_tag == "hb03":
        raise ValueError(f"FORBIDDEN_HB03_GATE_CONFLATION:{lease.lease_id}")
    if lease.gate_tag == "hb04":
        if not lease.is_live_single_mode_io_violation:
            raise ValueError(f"FORBIDDEN_HB04_GATE_ON_NON_IO_SHIM:{lease.lease_id}")
        if lease.target_relpath not in RESERVED_LIVE_HB04_IO_LEASE_PATHS:
            raise ValueError(f"UNAPPROVED_HB04_LEASE_TARGET:{lease.lease_id}:{lease.target_relpath}")
    return lease


def _expected_dir_prefix_for_layer(layer_id: str) -> str:
    for candidate_layer_id, dir_prefix in CANONICAL_LAYER_DIR_PREFIXES:
        if candidate_layer_id == layer_id:
            return dir_prefix
    raise ValueError(f"UNKNOWN_LAYER_ID: {layer_id!r}")


def validate_layer_poset_placement(record: LayerPosetPlacementRecord) -> LayerPosetPlacementRecord:
    """Verifies C-F10 5-layer / 9-subscope discipline, path-to-layer/subscope binding, zero retired paths, and hb03."""
    for retired in RETIRED_ARCHITECTURE_PATH_PREFIXES:
        if record.module_relpath == retired or record.module_relpath.startswith(f"{retired}/"):
            raise ValueError(f"RETIRED_ARCHITECTURE_PATH_FORBIDDEN:{record.module_relpath}")
    expected_prefix = _expected_dir_prefix_for_layer(record.layer_id)
    if not record.module_relpath.startswith(expected_prefix):
        raise ValueError(
            f"LAYER_PATH_PREFIX_MISMATCH:{record.layer_id}:{expected_prefix}:{record.module_relpath}"
        )
    if record.layer_id == "contexts":
        if record.context_subscope not in CANONICAL_CONTEXT_SUBSCOPES:
            raise ValueError(
                f"INVALID_OR_INVENTED_CONTEXT_SUBSCOPE:{record.context_subscope!r}:{record.module_relpath}"
            )
        parts = record.module_relpath.split("/")
        if len(parts) < 5 or parts[3] != record.context_subscope:
            raise ValueError(
                f"CONTEXT_SUBSCOPE_PATH_MISMATCH:{record.context_subscope!r}:{record.module_relpath}"
            )
    elif record.context_subscope is not None:
        raise ValueError(f"NON_CONTEXT_LAYER_MUST_NOT_SET_SUBSCOPE:{record.layer_id}")
    if not record.reachable_from_entrypoint:
        raise ValueError(f"UNREACHABLE_DEAD_MODULE_HB03:{record.module_relpath}")
    return record


def evaluate_meta_coordinate_audit_receipt(
    *,
    ratchet_stage: Hb02RatchetStage,
    candidate_filenames: tuple[str, ...],
    candidate_symbols: tuple[str, ...],
) -> MetaCoordinateAuditReceipt:
    """Pure deterministic evaluator mirroring hb02 filename & symbol regex rules for Phase 3A verification."""
    file_re = re.compile(CANONICAL_HB02_FILE_REGEX, re.IGNORECASE)
    sym_re = re.compile(active_hb02_symbol_pattern_for_stage(ratchet_stage))
    bad_files = tuple(sorted(name for name in candidate_filenames if file_re.search(name)))
    bad_syms = tuple(sorted(sym for sym in candidate_symbols if sym_re.search(sym)))
    return MetaCoordinateAuditReceipt(
        ratchet_stage=ratchet_stage,
        scanned_file_count=len(candidate_filenames),
        scanned_symbol_count=len(candidate_symbols),
        file_violations=bad_files,
        symbol_violations=bad_syms,
        passed=(not bad_files and not bad_syms),
    )


__all__: tuple[str, ...] = (
    "CANONICAL_ALL_LAYER_IDS",
    "CANONICAL_CONTEXT_SUBSCOPES",
    "CANONICAL_CORE_LAYER_IDS",
    "CANONICAL_HB02_FILE_REGEX",
    "CANONICAL_LAYER_DIR_PREFIXES",
    "CANONICAL_SHELL_LAYER_IDS",
    "DemandScaffoldingLeaseSpec",
    "Hb02RatchetStage",
    "LayerPosetPlacementRecord",
    "MetaCoordinateAuditReceipt",
    "RESERVED_LIVE_HB04_IO_LEASE_PATHS",
    "RETIRED_ARCHITECTURE_PATH_PREFIXES",
    "WAVE1_HB02_SYMBOL_REGEX",
    "WAVE3_FINAL_HB02_SYMBOL_REGEX",
    "active_hb02_symbol_pattern_for_stage",
    "evaluate_meta_coordinate_audit_receipt",
    "validate_demand_scaffolding_lease",
    "validate_layer_poset_placement",
)

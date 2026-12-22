"""Pure Core Hexagon Cross-PDF Sub-Grammar Grafting, 4-Mode Boundary Filter & Gate G2 (`Q-SS-18` / `Q-DS-12` / `Q-DS-49`).

Coordinates (`RULE-03`):
- [Row 2: System of Intelligence + Row 5: System of Compliance x Col 1: Ring-1 Pure Python 3.12 Stdlib Engine]
- Is It a Sidecar?: NO (`0` external SDKs, `0` floats, `0` math, `0` Any, `0` tenant/domain strings).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from uuid import UUID

MAX_GRAFT_INSTANCES: int = 16


class CrossSliceLinkMode(StrEnum):
    G1_INLINE_SUBGRAMMAR_GRAFT = "G1_INLINE_SUBGRAMMAR_GRAFT"
    G2_ARCHETYPE_B_SYSTEM_JOIN = "G2_ARCHETYPE_B_SYSTEM_JOIN"
    COUSIN_OR_SHARED_NORM_DEPENDENCY = "COUSIN_OR_SHARED_NORM_DEPENDENCY"


class CrossSliceAttachmentPolicy(StrEnum):
    MUST_ATTACH = "MUST_ATTACH"
    MAY_JOIN = "MAY_JOIN"
    OPTIONAL_TAIL_SLOT = "OPTIONAL_TAIL_SLOT"


class GraftPhysicsBoundaryKind(StrEnum):
    NON_WETTED_CLAMP_ON_FIELD = "NON_WETTED_CLAMP_ON_FIELD"
    WETTED_PROCESS_BARRIER_INSERTION = "WETTED_PROCESS_BARRIER_INSERTION"
    SAFE_AREA_CONTROL_ROOM_PEER = "SAFE_AREA_CONTROL_ROOM_PEER"
    DIRECT_SHARED_WETTED_PROCESS = "DIRECT_SHARED_WETTED_PROCESS"


class CrossSliceLinkStatus(StrEnum):
    PENDING_PEER_SLICE = "PENDING_PEER_SLICE"
    AWAITING_STEWARD_CONFIRM = "AWAITING_STEWARD_CONFIRM"
    CONFIRMED_ACTIVE = "CONFIRMED_ACTIVE"
    REJECTED_BY_STEWARD = "REJECTED_BY_STEWARD"
    STALE_PREMISE_REQUIRES_RECONFIRM = "STALE_PREMISE_REQUIRES_RECONFIRM"


@dataclass(frozen=True, slots=True)
class CrossSliceJoinEdge:
    edge_id: UUID
    host_family_code: str
    target_family_code: str
    link_mode: CrossSliceLinkMode
    attachment_policy: CrossSliceAttachmentPolicy
    physics_boundary_kind: GraftPhysicsBoundaryKind
    mount_slot_lexorank: str | None
    composite_delimiter: str
    min_instances: int
    max_instances: int
    link_status: CrossSliceLinkStatus
    compatibility_drg_model_code: str | None = None
    host_premise_bbox_sha256: str | None = None
    target_premise_bbox_sha256: str | None = None
    host_variant_partition_key: str = "ROOT"
    target_variant_partition_key: str = "ROOT"

    def to_dict(self) -> dict[str, str | int | None]:
        return {
            "edge_id": str(self.edge_id),
            "host_family_code": self.host_family_code,
            "host_variant_partition_key": self.host_variant_partition_key,
            "target_family_code": self.target_family_code,
            "target_variant_partition_key": self.target_variant_partition_key,
            "link_mode": self.link_mode.value,
            "attachment_policy": self.attachment_policy.value,
            "physics_boundary_kind": self.physics_boundary_kind.value,
            "mount_slot_lexorank": self.mount_slot_lexorank,
            "composite_delimiter": self.composite_delimiter,
            "min_instances": self.min_instances,
            "max_instances": self.max_instances,
            "link_status": self.link_status.value,
            "compatibility_drg_model_code": self.compatibility_drg_model_code,
            "host_premise_bbox_sha256": self.host_premise_bbox_sha256,
            "target_premise_bbox_sha256": self.target_premise_bbox_sha256,
        }


@dataclass(frozen=True, slots=True)
class ZoneAndWettedEvaluationDirective:
    """Computed per component in a G1/G2 assembly to prevent false Z1 corrosion/Ex-d vetoes."""

    component_family_code: str
    evaluate_z1_wetted_corrosion: bool
    evaluate_vessel_mawp_pressure: bool
    evaluate_z2_z3_thermal: bool
    evaluate_field_hazardous_ex: bool
    requires_sheath_in_tw_bore_check: bool


_TARGET_BOUNDARY_DIRECTIVE_TABLE: Mapping[GraftPhysicsBoundaryKind, tuple[bool, bool, bool, bool, bool]] = {
    GraftPhysicsBoundaryKind.NON_WETTED_CLAMP_ON_FIELD: (False, False, True, True, False),
    GraftPhysicsBoundaryKind.WETTED_PROCESS_BARRIER_INSERTION: (True, True, True, False, True),
    GraftPhysicsBoundaryKind.SAFE_AREA_CONTROL_ROOM_PEER: (False, False, False, False, False),
    GraftPhysicsBoundaryKind.DIRECT_SHARED_WETTED_PROCESS: (True, True, True, True, False),
}


def derive_boundary_evaluation_directives(
    host_family_code: str,
    confirmed_edges: Sequence[CrossSliceJoinEdge],
    attached_targets: frozenset[str],
) -> dict[str, ZoneAndWettedEvaluationDirective]:
    """Enforces 4-mode physical boundary isolation across Host & Graft/Companion components."""
    host_shielded_by_barrier = any(
        e.target_family_code in attached_targets
        and e.physics_boundary_kind is GraftPhysicsBoundaryKind.WETTED_PROCESS_BARRIER_INSERTION
        for e in confirmed_edges
        if e.host_family_code == host_family_code
    )
    directives: dict[str, ZoneAndWettedEvaluationDirective] = {
        host_family_code: ZoneAndWettedEvaluationDirective(
            component_family_code=host_family_code,
            evaluate_z1_wetted_corrosion=not host_shielded_by_barrier,
            evaluate_vessel_mawp_pressure=not host_shielded_by_barrier,
            evaluate_z2_z3_thermal=True,
            evaluate_field_hazardous_ex=True,
            requires_sheath_in_tw_bore_check=host_shielded_by_barrier,
        )
    }
    for e in confirmed_edges:
        if e.host_family_code != host_family_code or e.target_family_code not in attached_targets:
            continue
        flags = _TARGET_BOUNDARY_DIRECTIVE_TABLE[e.physics_boundary_kind]
        directives[e.target_family_code] = ZoneAndWettedEvaluationDirective(
            component_family_code=e.target_family_code,
            evaluate_z1_wetted_corrosion=flags[0],
            evaluate_vessel_mawp_pressure=flags[1],
            evaluate_z2_z3_thermal=flags[2],
            evaluate_field_hazardous_ex=flags[3],
            requires_sheath_in_tw_bore_check=flags[4],
        )
    return directives


def verify_cross_slice_join_dag_checks_c1_and_c2(
    active_families: frozenset[str],
    edges: Sequence[CrossSliceJoinEdge],
) -> tuple[bool, tuple[str, ...]]:
    """Stage W9 Check C1 (0 dangling targets) + Check C2 (strict DAG acyclicity & bounded multiplicity)."""
    errors: list[str] = []
    adj: dict[str, list[str]] = {}
    for e in edges:
        if e.link_status is not CrossSliceLinkStatus.CONFIRMED_ACTIVE:
            continue
        if e.host_family_code not in active_families:
            errors.append(f"C1_DANGLING_HOST:{e.host_family_code}")
        if e.target_family_code not in active_families:
            errors.append(f"C1_DANGLING_TARGET:{e.target_family_code}")
        if e.host_family_code == e.target_family_code:
            errors.append(f"C2_SELF_LOOP:{e.host_family_code}")
        if e.max_instances < 1 or e.max_instances > MAX_GRAFT_INSTANCES or e.min_instances > e.max_instances:
            errors.append(f"C2_INVALID_CARDINALITY:{e.host_family_code}->{e.target_family_code}")
        if e.link_mode is CrossSliceLinkMode.G1_INLINE_SUBGRAMMAR_GRAFT and not e.mount_slot_lexorank:
            errors.append(f"C2_MISSING_MOUNT_LEXORANK:{e.host_family_code}->{e.target_family_code}")
        adj.setdefault(e.host_family_code, []).append(e.target_family_code)

    visiting: set[str] = set()
    visited: set[str] = set()

    def _dfs(node: str) -> bool:
        visiting.add(node)
        for nxt in adj.get(node, ()):
            if nxt in visiting:
                return True
            if nxt not in visited and _dfs(nxt):
                return True
        visiting.remove(node)
        visited.add(node)
        return False

    for fam in sorted(adj.keys()):
        if fam not in visited and _dfs(fam):
            errors.append(f"C2_CYCLE_DETECTED_AT:{fam}")
    return (len(errors) == 0, tuple(errors))


def format_and_verify_composite_graft_roundtrip(
    host_code: str,
    grafted_modules: Sequence[tuple[int, str]],
    *,
    delimiter: str = " + ",
) -> tuple[str, tuple[str, tuple[tuple[int, str], ...]]]:
    """Gate G2 Composite Formatter + Bijective Parser for G1 Inline Sub-Grammar Grafts."""
    segments = [host_code]
    for qty, mod_code in grafted_modules:
        if qty <= 0:
            continue
        segments.append(f"{qty}x {mod_code}" if qty > 1 else mod_code)
    rendered = delimiter.join(segments)

    parts = [p.strip() for p in rendered.split(delimiter)]
    parsed_host = parts[0]
    parsed_grafts: list[tuple[int, str]] = []
    for sub in parts[1:]:
        if "x " in sub and sub.split("x ", 1)[0].isdigit():
            q_str, m_str = sub.split("x ", 1)
            parsed_grafts.append((int(q_str), m_str))
        else:
            parsed_grafts.append((1, sub))
    return rendered, (parsed_host, tuple(parsed_grafts))


def verify_twenty_sample_composite_gate_g2(
    host_samples: Sequence[str],
    graft_samples: Sequence[tuple[int, str]],
    *,
    delimiter: str = " + ",
) -> tuple[bool, int, tuple[str, ...]]:
    """Proves 20/20 composite `Host + Graft` bijective round-trip (`Gate G2`)."""
    if not host_samples:
        return (False, 0, ("EMPTY_HOST_SAMPLES",))
    errors: list[str] = []
    passed = 0
    for idx in range(20):
        h_code = host_samples[idx % len(host_samples)]
        g_pair = (graft_samples[idx % len(graft_samples)],) if graft_samples else ()
        expected_grafts = tuple((q, m) for q, m in g_pair if q > 0)
        rendered, (parsed_host, parsed_grafts) = format_and_verify_composite_graft_roundtrip(
            h_code,
            expected_grafts,
            delimiter=delimiter,
        )
        if parsed_host == h_code and parsed_grafts == expected_grafts and rendered:
            passed += 1
        else:
            errors.append(f"MISMATCH_SAMPLE_{idx}:{rendered}")
    return (passed == 20 and not errors, passed, tuple(errors))


__all__ = [
    "CrossSliceAttachmentPolicy",
    "CrossSliceJoinEdge",
    "CrossSliceLinkMode",
    "CrossSliceLinkStatus",
    "GraftPhysicsBoundaryKind",
    "MAX_GRAFT_INSTANCES",
    "ZoneAndWettedEvaluationDirective",
    "derive_boundary_evaluation_directives",
    "format_and_verify_composite_graft_roundtrip",
    "verify_cross_slice_join_dag_checks_c1_and_c2",
    "verify_twenty_sample_composite_gate_g2",
]

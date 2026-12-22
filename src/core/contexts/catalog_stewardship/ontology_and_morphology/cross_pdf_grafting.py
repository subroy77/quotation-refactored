"""Compatibility re-export shim (`LEASE-D2-SYSTEMS-EVALUATOR-SHIMS`, `expires_at_epoch="epoch_0015"`).

Downward-promoted to `src.core.systems.cross_pdf_grafting` by `Q-DS-49` / `Q-DS-12`.
Preserves exact Python `is` object identity for Supply callers (`0` wildcard imports, `0` duplicate definitions).
"""

from __future__ import annotations

from src.core.systems.cross_pdf_grafting import (
    CrossSliceAttachmentPolicy as CrossSliceAttachmentPolicy,
    CrossSliceJoinEdge as CrossSliceJoinEdge,
    CrossSliceLinkMode as CrossSliceLinkMode,
    CrossSliceLinkStatus as CrossSliceLinkStatus,
    GraftPhysicsBoundaryKind as GraftPhysicsBoundaryKind,
    MAX_GRAFT_INSTANCES as MAX_GRAFT_INSTANCES,
    ZoneAndWettedEvaluationDirective as ZoneAndWettedEvaluationDirective,
    derive_boundary_evaluation_directives as derive_boundary_evaluation_directives,
    format_and_verify_composite_graft_roundtrip as format_and_verify_composite_graft_roundtrip,
    verify_cross_slice_join_dag_checks_c1_and_c2 as verify_cross_slice_join_dag_checks_c1_and_c2,
    verify_twenty_sample_composite_gate_g2 as verify_twenty_sample_composite_gate_g2,
)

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

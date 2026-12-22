"""Compatibility re-export shim (`LEASE-D2-SYSTEMS-EVALUATOR-SHIMS`, `expires_at_epoch="epoch_0015"`).

Downward-promoted to `src.core.systems.cad_fabrication_formulas` by `Q-DS-49` / `Q-DS-12`.
Preserves exact Python `is` object identity for Supply callers (`0` wildcard imports, `0` duplicate definitions).
"""

from __future__ import annotations

from src.core.systems.cad_fabrication_formulas import (
    AffineSpanDerivationSpec as AffineSpanDerivationSpec,
    CoupledThermowellStackupSpec as CoupledThermowellStackupSpec,
    DiscreteModulePadTilerSpec as DiscreteModulePadTilerSpec,
    ElevationIntervalMm as ElevationIntervalMm,
    FabricationCostDriverVector as FabricationCostDriverVector,
    GlassPadModuleEntry as GlassPadModuleEntry,
    LongitudinalTopologyKind as LongitudinalTopologyKind,
    MultiSectionSplitSpec as MultiSectionSplitSpec,
    PadTilingSolution as PadTilingSolution,
    PadTilingStatus as PadTilingStatus,
    TWO as TWO,
    ZERO as ZERO,
    compute_billable_length_steps as compute_billable_length_steps,
    decompose_multi_section_split as decompose_multi_section_split,
    evaluate_coupled_thermowell_stackup as evaluate_coupled_thermowell_stackup,
    solve_uniform_glass_pad_tiling as solve_uniform_glass_pad_tiling,
    verify_cad_fabrication_ast_c3_c8 as verify_cad_fabrication_ast_c3_c8,
)

__all__ = [
    "AffineSpanDerivationSpec",
    "CoupledThermowellStackupSpec",
    "DiscreteModulePadTilerSpec",
    "ElevationIntervalMm",
    "FabricationCostDriverVector",
    "GlassPadModuleEntry",
    "LongitudinalTopologyKind",
    "MultiSectionSplitSpec",
    "PadTilingSolution",
    "PadTilingStatus",
    "TWO",
    "ZERO",
    "compute_billable_length_steps",
    "decompose_multi_section_split",
    "evaluate_coupled_thermowell_stackup",
    "solve_uniform_glass_pad_tiling",
    "verify_cad_fabrication_ast_c3_c8",
]

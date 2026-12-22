"""Pure Core Hexagon 4-Operator Decimal CAD, Thermowell Stack-Up, Split & Pad Tiler (`Q-SS-19` / `Q-DS-12` / `Q-DS-49`).

Coordinates (`RULE-03`):
- [Row 2: System of Intelligence + Row 5: System of Compliance x Col 1: Ring-1 Pure Python 3.12 Stdlib Decimal Solver]
- Is It a Sidecar?: NO (`0` external SDKs, `0` IEEE-754 floats, `0` math, `0` Any, `0` currency literals, `0` tenant/domain strings).
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, ROUND_CEILING
from enum import StrEnum

from src.core.shared_kernel.sourcing_and_valuation_models import (
    FabricationCostDriverVector as FabricationCostDriverVector,
)

ZERO = Decimal("0")
TWO = Decimal("2")


class LongitudinalTopologyKind(StrEnum):
    SIDE_BYPASS_CC = "SIDE_BYPASS_CC"
    TOP_MOUNT_PROBE_INSERTION = "TOP_MOUNT_PROBE_INSERTION"


class PadTilingStatus(StrEnum):
    OPTIMAL_SINGLE_GAUGE = "OPTIMAL_SINGLE_GAUGE"
    BELOW_MIN_SINGLE_PAD_CC_VETO = "BELOW_MIN_SINGLE_PAD_CC_VETO"
    STAGGERED_OVERLAPPING_MULTI_GAUGE_REQUIRED = "STAGGERED_OVERLAPPING_MULTI_GAUGE_REQUIRED"
    # No section/module combination keeps the end nipples within the specified maximum. The
    # geometry returned is the closest fit and needs an engineer's decision; it is not optimal.
    NIPPLE_EXTENSION_LIMIT_EXCEEDED_ESCALATE = "NIPPLE_EXTENSION_LIMIT_EXCEEDED_ESCALATE"


@dataclass(frozen=True, slots=True)
class AffineSpanDerivationSpec:
    topology_kind: LongitudinalTopologyKind
    deadband_total_mm: Decimal
    top_deadband_mm: Decimal
    bottom_deadband_mm: Decimal
    bottom_clearance_mm: Decimal
    min_active_span_mm: Decimal
    step_quantum_mm: Decimal
    included_base_length_mm: Decimal

    def evaluate_side_or_top_span(
        self,
        *,
        cc_or_tank_depth_mm: Decimal,
        nozzle_standout_mm: Decimal = ZERO,
    ) -> tuple[bool, Decimal, Decimal, str | None]:
        """Returns (admissible, insertion_or_cc_mm, active_span_mm, veto_code)."""
        if self.topology_kind is LongitudinalTopologyKind.SIDE_BYPASS_CC:
            active_span = cc_or_tank_depth_mm - self.deadband_total_mm
            if active_span < self.min_active_span_mm:
                min_req = self.min_active_span_mm + self.deadband_total_mm
                return (False, cc_or_tank_depth_mm, active_span, f"INSUFFICIENT_ACTIVE_SPAN_VETO:min_cc={min_req}")
            return (True, cc_or_tank_depth_mm, active_span, None)

        insertion_len = nozzle_standout_mm + cc_or_tank_depth_mm - self.bottom_clearance_mm
        active_span = insertion_len - nozzle_standout_mm - self.top_deadband_mm - self.bottom_deadband_mm
        if active_span < self.min_active_span_mm:
            min_req = self.min_active_span_mm + self.top_deadband_mm + self.bottom_deadband_mm + self.bottom_clearance_mm
            return (False, insertion_len, active_span, f"INSUFFICIENT_ACTIVE_SPAN_VETO:min_depth={min_req}")
        return (True, insertion_len, active_span, None)


@dataclass(frozen=True, slots=True)
class CoupledThermowellStackupSpec:
    min_process_immersion_mm: Decimal
    default_tip_thickness_mm: Decimal
    spring_preload_min_mm: Decimal
    spring_preload_max_mm: Decimal
    target_spring_preload_mm: Decimal


@dataclass(frozen=True, slots=True)
class MultiSectionSplitSpec:
    max_single_section_mm: Decimal
    split_coupler_kind: str
    keeps_clamp_on_tx_continuous: bool


@dataclass(frozen=True, slots=True)
class GlassPadModuleEntry:
    size_code: str
    module_lexorank: str
    glass_length_mm: Decimal
    visible_window_mm: Decimal


@dataclass(frozen=True, slots=True)
class DiscreteModulePadTilerSpec:
    catalog_group_code: str
    modules: tuple[GlassPadModuleEntry, ...]
    max_sections_per_gauge: int
    inter_pad_web_mm: Decimal
    valve_offset_by_token_mm: tuple[tuple[str, Decimal], ...]
    default_valve_offset_mm: Decimal
    max_nipple_extension_each_mm: Decimal
    staggered_overlap_mm: Decimal


@dataclass(frozen=True, slots=True)
class ElevationIntervalMm:
    z_start_mm: Decimal
    z_end_mm: Decimal

    def to_dict(self) -> dict[str, str]:
        return {"z_start_mm": str(self.z_start_mm), "z_end_mm": str(self.z_end_mm)}


@dataclass(frozen=True, slots=True)
class PadTilingSolution:
    status: PadTilingStatus
    gauge_body_count: int
    sections_per_gauge: int
    module_size_code: str
    body_length_mm: Decimal
    total_visible_mm: Decimal
    each_end_nipple_mm: Decimal
    clear_window_intervals_mm: tuple[ElevationIntervalMm, ...]
    blind_web_intervals_mm: tuple[ElevationIntervalMm, ...]
    blind_web_setpoint_collisions_mm: tuple[Decimal, ...]

    def to_dict(self) -> dict[str, str | int | list[str] | list[dict[str, str]]]:
        return {
            "status": self.status.value,
            "gauge_body_count": self.gauge_body_count,
            "sections_per_gauge": self.sections_per_gauge,
            "module_size_code": self.module_size_code,
            "body_length_mm": str(self.body_length_mm),
            "total_visible_mm": str(self.total_visible_mm),
            "each_end_nipple_mm": str(self.each_end_nipple_mm),
            "clear_window_intervals_mm": [w.to_dict() for w in self.clear_window_intervals_mm],
            "blind_web_intervals_mm": [w.to_dict() for w in self.blind_web_intervals_mm],
            "blind_web_setpoint_collisions_mm": [str(sp) for sp in self.blind_web_setpoint_collisions_mm],
        }


def compute_billable_length_steps(
    governing_length_mm: Decimal,
    included_base_mm: Decimal,
    step_quantum_mm: Decimal,
) -> int:
    if governing_length_mm <= included_base_mm:
        return 0
    raw_steps = (governing_length_mm - included_base_mm) / step_quantum_mm
    return int(raw_steps.to_integral_value(rounding=ROUND_CEILING))


def decompose_multi_section_split(
    span_mm: Decimal,
    spec: MultiSectionSplitSpec,
) -> tuple[int, tuple[Decimal, ...], int, int]:
    """Returns (section_count, balanced_section_lengths_mm, coupler_joints, support_brackets)."""
    if span_mm <= ZERO:
        raise ValueError("span_mm must be strictly positive")
    n_sections = max(1, int((span_mm / spec.max_single_section_mm).to_integral_value(rounding=ROUND_CEILING)))
    base_piece = (span_mm / Decimal(n_sections)).quantize(Decimal("0.001"))
    pieces = [base_piece] * (n_sections - 1)
    pieces.append(span_mm - base_piece * Decimal(n_sections - 1))
    joints = n_sections - 1
    return n_sections, tuple(pieces), joints, joints


def evaluate_coupled_thermowell_stackup(
    *,
    nozzle_standout_mm: Decimal,
    tw_immersion_u_mm: Decimal,
    tw_extension_h_mm: Decimal,
    sensor_extension_el_mm: Decimal,
    tw_tip_thickness_mm: Decimal | None,
    spec: CoupledThermowellStackupSpec,
) -> tuple[bool, Decimal, Decimal, str | None]:
    """Computes exact spring-loaded sensor IL & TL inside coupled barrier well and checks immersion past nozzle."""
    tip_mm = tw_tip_thickness_mm if tw_tip_thickness_mm is not None else spec.default_tip_thickness_mm
    required_min_u = nozzle_standout_mm + spec.min_process_immersion_mm
    if tw_immersion_u_mm < required_min_u:
        return (
            False,
            ZERO,
            ZERO,
            f"TW_IMMERSION_U_TOO_SHORT: {tw_immersion_u_mm}mm < {required_min_u}mm",
        )
    sensor_il_mm = tw_immersion_u_mm + tw_extension_h_mm - tip_mm + spec.target_spring_preload_mm
    sensor_tl_mm = sensor_il_mm + sensor_extension_el_mm
    return True, sensor_il_mm, sensor_tl_mm, None


def solve_uniform_glass_pad_tiling(
    *,
    cc_mm: Decimal,
    valve_slot_token: str | None,
    spec: DiscreteModulePadTilerSpec,
    critical_setpoints_from_bottom_mm: tuple[Decimal, ...] = (),
) -> PadTilingSolution:
    """Exact O(|N_max * K|) Decimal solver for discrete glass-pad tiling + staggered multi-gauge escalation."""
    offset_map = dict(spec.valve_offset_by_token_mm)
    d_valve = offset_map.get(valve_slot_token or "", spec.default_valve_offset_mm)

    min_1_pad_cc = min(m.glass_length_mm for m in spec.modules) + TWO * d_valve
    if cc_mm < min_1_pad_cc:
        return PadTilingSolution(
            status=PadTilingStatus.BELOW_MIN_SINGLE_PAD_CC_VETO,
            gauge_body_count=0,
            sections_per_gauge=0,
            module_size_code="",
            body_length_mm=ZERO,
            total_visible_mm=ZERO,
            each_end_nipple_mm=ZERO,
            clear_window_intervals_mm=(),
            blind_web_intervals_mm=(),
            blind_web_setpoint_collisions_mm=(),
        )

    max_single_cc = (
        Decimal(spec.max_sections_per_gauge) * max(m.glass_length_mm for m in spec.modules)
        + Decimal(spec.max_sections_per_gauge - 1) * spec.inter_pad_web_mm
        + TWO * d_valve
        + TWO * spec.max_nipple_extension_each_mm
    )
    if cc_mm > max_single_cc:
        usable_per_gauge = max_single_cc - spec.staggered_overlap_mm
        gauge_count = max(2, int((cc_mm / usable_per_gauge).to_integral_value(rounding=ROUND_CEILING)))
        sub_cc = ((cc_mm + Decimal(gauge_count - 1) * spec.staggered_overlap_mm) / Decimal(gauge_count)).quantize(
            Decimal("1")
        )
        sub_sol = solve_uniform_glass_pad_tiling(
            cc_mm=sub_cc,
            valve_slot_token=valve_slot_token,
            spec=spec,
        )
        translated_windows: list[ElevationIntervalMm] = []
        translated_webs: list[ElevationIntervalMm] = []
        stride_z = sub_cc - spec.staggered_overlap_mm
        for g_idx in range(gauge_count):
            z_base = Decimal(g_idx) * stride_z
            for w in sub_sol.clear_window_intervals_mm:
                translated_windows.append(ElevationIntervalMm(z_base + w.z_start_mm, z_base + w.z_end_mm))
            for bw in sub_sol.blind_web_intervals_mm:
                translated_webs.append(ElevationIntervalMm(z_base + bw.z_start_mm, z_base + bw.z_end_mm))
        staggered_collisions = tuple(
            sp
            for sp in critical_setpoints_from_bottom_mm
            if not any(cw.z_start_mm <= sp <= cw.z_end_mm for cw in translated_windows)
        )
        return PadTilingSolution(
            status=PadTilingStatus.STAGGERED_OVERLAPPING_MULTI_GAUGE_REQUIRED,
            gauge_body_count=gauge_count,
            sections_per_gauge=sub_sol.sections_per_gauge,
            module_size_code=sub_sol.module_size_code,
            body_length_mm=sub_sol.body_length_mm,
            total_visible_mm=sub_sol.total_visible_mm * Decimal(gauge_count),
            each_end_nipple_mm=sub_sol.each_end_nipple_mm,
            clear_window_intervals_mm=tuple(translated_windows),
            blind_web_intervals_mm=tuple(translated_webs),
            blind_web_setpoint_collisions_mm=staggered_collisions,
        )

    best_choice: tuple[Decimal, int, str, int, GlassPadModuleEntry, Decimal, Decimal] | None = None
    for n_sec in range(1, spec.max_sections_per_gauge + 1):
        for mod in spec.modules:
            body_len = (
                Decimal(n_sec) * mod.glass_length_mm
                + Decimal(n_sec - 1) * spec.inter_pad_web_mm
                + TWO * d_valve
            )
            if body_len > cc_mm:
                continue
            each_nipple = (cc_mm - body_len) / TWO
            if each_nipple > spec.max_nipple_extension_each_mm:
                continue
            total_vis = Decimal(n_sec) * mod.visible_window_mm
            key = (-total_vis, n_sec, mod.module_lexorank)
            if best_choice is None or key < (best_choice[0], best_choice[1], best_choice[2]):
                best_choice = (-total_vis, n_sec, mod.module_lexorank, n_sec, mod, body_len, each_nipple)

    nipple_limit_exceeded = best_choice is None
    if best_choice is None:
        for n_sec in range(1, spec.max_sections_per_gauge + 1):
            for mod in spec.modules:
                body_len = (
                    Decimal(n_sec) * mod.glass_length_mm
                    + Decimal(n_sec - 1) * spec.inter_pad_web_mm
                    + TWO * d_valve
                )
                if body_len <= cc_mm:
                    total_vis = Decimal(n_sec) * mod.visible_window_mm
                    each_nipple = (cc_mm - body_len) / TWO
                    key = (-total_vis, n_sec, mod.module_lexorank)
                    if best_choice is None or key < (best_choice[0], best_choice[1], best_choice[2]):
                        best_choice = (-total_vis, n_sec, mod.module_lexorank, n_sec, mod, body_len, each_nipple)

    assert best_choice is not None
    _, _, _, chosen_n, chosen_mod, chosen_body, chosen_nipple = best_choice
    bezel_margin_each = (chosen_mod.glass_length_mm - chosen_mod.visible_window_mm) / TWO

    clear_windows: list[ElevationIntervalMm] = []
    blind_webs: list[ElevationIntervalMm] = []
    cursor_z = chosen_nipple + d_valve
    for idx in range(chosen_n):
        win_start = cursor_z + bezel_margin_each
        win_end = win_start + chosen_mod.visible_window_mm
        clear_windows.append(ElevationIntervalMm(win_start, win_end))
        pad_end = cursor_z + chosen_mod.glass_length_mm
        if idx < chosen_n - 1:
            web_start = pad_end - bezel_margin_each
            web_end = pad_end + spec.inter_pad_web_mm + bezel_margin_each
            blind_webs.append(ElevationIntervalMm(web_start, web_end))
            cursor_z = pad_end + spec.inter_pad_web_mm

    collisions = tuple(
        sp
        for sp in critical_setpoints_from_bottom_mm
        if any(w.z_start_mm <= sp <= w.z_end_mm for w in blind_webs)
    )
    return PadTilingSolution(
        status=(
            PadTilingStatus.NIPPLE_EXTENSION_LIMIT_EXCEEDED_ESCALATE
            if nipple_limit_exceeded
            else PadTilingStatus.OPTIMAL_SINGLE_GAUGE
        ),
        gauge_body_count=1,
        sections_per_gauge=chosen_n,
        module_size_code=chosen_mod.size_code,
        body_length_mm=chosen_body,
        total_visible_mm=Decimal(chosen_n) * chosen_mod.visible_window_mm,
        each_end_nipple_mm=chosen_nipple,
        clear_window_intervals_mm=tuple(clear_windows),
        blind_web_intervals_mm=tuple(blind_webs),
        blind_web_setpoint_collisions_mm=collisions,
    )


def verify_cad_fabrication_ast_c3_c8(
    *,
    affine_spec: AffineSpanDerivationSpec | None,
    split_spec: MultiSectionSplitSpec | None,
    tiler_spec: DiscreteModulePadTilerSpec | None,
    tw_stackup_spec: CoupledThermowellStackupSpec | None = None,
) -> tuple[str, ...]:
    """Compile-time Check C3/C8 verifier run inside Agent 4's bounded CEGAR loop."""
    errors: list[str] = []
    if affine_spec is not None:
        if affine_spec.deadband_total_mm < ZERO or affine_spec.step_quantum_mm <= ZERO:
            errors.append("AFFINE_SPEC_NEGATIVE_DEADBAND_OR_NONPOSITIVE_STEP")
        if affine_spec.top_deadband_mm + affine_spec.bottom_deadband_mm != affine_spec.deadband_total_mm:
            errors.append("AFFINE_SPEC_TOP_BOTTOM_DEADBAND_SUM_MISMATCH")
    if tw_stackup_spec is not None:
        if tw_stackup_spec.min_process_immersion_mm <= ZERO or tw_stackup_spec.default_tip_thickness_mm <= ZERO:
            errors.append("TW_STACKUP_NONPOSITIVE_IMMERSION_OR_TIP_THICKNESS")
        if not (
            ZERO
            < tw_stackup_spec.spring_preload_min_mm
            <= tw_stackup_spec.target_spring_preload_mm
            <= tw_stackup_spec.spring_preload_max_mm
        ):
            errors.append("TW_STACKUP_INVALID_SPRING_PRELOAD_BOUNDS")
    if split_spec is not None and split_spec.max_single_section_mm <= Decimal("250"):
        errors.append("SPLIT_SPEC_IMPLAUSIBLE_MAX_SINGLE_SECTION_MM")
    if tiler_spec is not None:
        if not (1 <= tiler_spec.max_sections_per_gauge <= 8) or len(tiler_spec.modules) == 0:
            errors.append("TILER_SPEC_INVALID_MAX_SECTIONS_OR_EMPTY_MODULES")
        for m in tiler_spec.modules:
            if m.visible_window_mm <= ZERO or m.visible_window_mm > m.glass_length_mm:
                errors.append(f"TILER_MODULE_WINDOW_EXCEEDS_GLASS:{m.size_code}")
    return tuple(errors)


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

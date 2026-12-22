"""Pure Core Flange Dimensional Mating, `ID_eff` Throat Bore Clearance & `DT-04` Evaluator (`Q-SS-08` / `CA-10.2` / `C7`).

Coordinates (`RULE-03`):
- [Row 2: System of Intelligence + Row 5: System of Compliance x Col 1: Pure Exact Decimal Kernel]
- Is It a Sidecar?: NO (`0` SDKs, `0` floats, `0` tenant words — uses `'OEM_PROPRIETARY_DRILLING'`,
  `48/48` compile-time verified `DT-04` decision table, and 3-tier constructive remedies).
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
from enum import StrEnum
import hashlib
import json
from typing import Mapping, Sequence

from src.core.systems.decision_table_engine import (
    DecisionHitPolicy,
    DeclarativeDecisionRule,
    DeclarativeDecisionTableAST,
    evaluate_decision_table,
    verify_decision_table_completeness_and_safety,
)
from src.core.shared_kernel.primitives import (
    JsonValue,
    SlotEpistemicModality,
    TrafficLightAttention,
    is_binary_float_value,
)

QUANT_MM: Decimal = Decimal("0.01")
RADIAL_MULTIPLIER_TWO: Decimal = Decimal("2")


class ConnectionKind(StrEnum):
    """5-Axis mechanical connection genus."""

    FLANGED = "FLANGED"
    THREADED_MALE = "THREADED_MALE"
    THREADED_FEMALE = "THREADED_FEMALE"
    SOCKET_WELD = "SOCKET_WELD"
    BUTT_WELD = "BUTT_WELD"
    SANITARY_CLAMP = "SANITARY_CLAMP"


class FlangeFacingOrThreadForm(StrEnum):
    """Flange facing or thread flank profile (`NPT 60deg != BSPT/BSPP 55deg`)."""

    RF = "RF"
    FF = "FF"
    RTJ = "RTJ"
    TONGUE_GROOVE = "TONGUE_GROOVE"
    SANITARY_CLAMP = "SANITARY_CLAMP"
    TAPERED_60_DEG = "TAPERED_60_DEG"
    TAPERED_55_DEG = "TAPERED_55_DEG"
    PARALLEL_55_DEG = "PARALLEL_55_DEG"


class MountingTopologyKind(StrEnum):
    """4 physical insertion topologies (`T2`/`T3` bypass nozzle throat bore jams!)."""

    T1_DIRECT_THROAT_INSERTION = "T1_DIRECT_THROAT_INSERTION"
    T2_EXTERNAL_CHAMBER_BYPASS = "T2_EXTERNAL_CHAMBER_BYPASS"
    T3_NON_INTRUSIVE_WAVE_BEAM = "T3_NON_INTRUSIVE_WAVE_BEAM"
    T4_THERMOWELL_SHEATH_COAXIAL = "T4_THERMOWELL_SHEATH_COAXIAL"


class InsertionDirectionKind(StrEnum):
    """Distinguishes outside-through-nozzle insertion from inside-manway assembly (`CFS`)."""

    FROM_OUTSIDE_THROUGH_NOZZLE = "FROM_OUTSIDE_THROUGH_NOZZLE"
    INSIDE_MANWAY_ASSEMBLY = "INSIDE_MANWAY_ASSEMBLY"
    EXTERNAL_CHAMBER_CONTAINED = "EXTERNAL_CHAMBER_CONTAINED"


class ThroatScheduleBandState(StrEnum):
    """Schedule band outcome across normative pipe schedules (`Sch 10S .. Sch 160`)."""

    PASSES_ALL_STANDARD_SCHEDULES = "PASSES_ALL_STANDARD_SCHEDULES"
    PASSES_EXPLICIT_BUYER_SCHEDULE = "PASSES_EXPLICIT_BUYER_SCHEDULE"
    JAMS_HEAVY_SCHEDULE_ONLY = "JAMS_HEAVY_SCHEDULE_ONLY"
    JAMS_EVEN_LIGHTEST_SCHEDULE = "JAMS_EVEN_LIGHTEST_SCHEDULE"


class MechanicalGuardCode(StrEnum):
    """Mandatory mechanical installation guards and failure codes."""

    NONE = "NONE"
    FLANGE_BOLT_CIRCLE_MISMATCH_VETO = "FLANGE_BOLT_CIRCLE_MISMATCH_VETO"
    THREAD_FLANK_PITCH_GALLING_VETO = "THREAD_FLANK_PITCH_GALLING_VETO"
    RTJ_FACING_MISMATCH_VETO = "RTJ_FACING_MISMATCH_VETO"
    REQUIRES_FULL_FACE_SPACER_RING_TORQUE_LIMIT = "REQUIRES_FULL_FACE_SPACER_RING_TORQUE_LIMIT"
    NOZZLE_THROAT_INSERTION_JAM_VETO = "NOZZLE_THROAT_INSERTION_JAM_VETO"
    NOZZLE_STANDOFF_DEAD_ZONE_EXCEEDED = "NOZZLE_STANDOFF_DEAD_ZONE_EXCEEDED"
    THERMOWELL_SHEATH_COAXIAL_INTERFERENCE = "THERMOWELL_SHEATH_COAXIAL_INTERFERENCE"


def _mm(val: Decimal | int | str, field_name: str) -> Decimal:
    if is_binary_float_value(val) or isinstance(val, bool):
        raise TypeError(f"Exact Decimal required for '{field_name}', got {type(val).__name__}.")
    return val if isinstance(val, Decimal) else Decimal(str(val))


@dataclass(frozen=True, slots=True)
class ClearancePolicyDefaults:
    """`Stratum-beta` clearance policy defaults (`C7` — `0` magic constants or material strings in `src/core/`)."""

    default_weld_bead_radial_mm: Decimal = Decimal("1.00")
    default_min_radial_clearance_mm: Decimal = Decimal("2.00")
    coaxial_radial_gap_min_mm: Decimal = Decimal("0.25")
    coaxial_radial_gap_max_mm: Decimal = Decimal("1.00")
    brittle_flange_materials: frozenset[str] = frozenset()

    def __post_init__(self) -> None:
        object.__setattr__(self, "default_weld_bead_radial_mm", _mm(self.default_weld_bead_radial_mm, "default_weld_bead_radial_mm"))
        object.__setattr__(self, "default_min_radial_clearance_mm", _mm(self.default_min_radial_clearance_mm, "default_min_radial_clearance_mm"))
        object.__setattr__(self, "coaxial_radial_gap_min_mm", _mm(self.coaxial_radial_gap_min_mm, "coaxial_radial_gap_min_mm"))
        object.__setattr__(self, "coaxial_radial_gap_max_mm", _mm(self.coaxial_radial_gap_max_mm, "coaxial_radial_gap_max_mm"))

    def to_dict(self) -> dict[str, JsonValue]:
        return {
            "default_weld_bead_radial_mm": str(self.default_weld_bead_radial_mm),
            "default_min_radial_clearance_mm": str(self.default_min_radial_clearance_mm),
            "coaxial_radial_gap_min_mm": str(self.coaxial_radial_gap_min_mm),
            "coaxial_radial_gap_max_mm": str(self.coaxial_radial_gap_max_mm),
            "brittle_flange_materials": sorted(self.brittle_flange_materials),
        }


@dataclass(frozen=True, slots=True)
class MechanicalConnectionSpec:
    """5-Axis connection descriptor (`norm_standard` is open `str`, e.g., `'ASME_B16_5'`, `'EN_1092_1'`, `'OEM_PROPRIETARY_DRILLING'`)."""

    connection_kind: ConnectionKind
    norm_standard: str
    nominal_dn: int
    rating_or_table_code: str
    facing_or_thread_form: FlangeFacingOrThreadForm
    schedule_code: str | None = None
    flange_material_code: str = ""
    nozzle_liner_radial_mm: Decimal = Decimal("0.00")
    weld_bead_radial_mm: Decimal | None = None
    nozzle_standoff_length_mm: Decimal | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "nozzle_liner_radial_mm", _mm(self.nozzle_liner_radial_mm, "nozzle_liner_radial_mm"))
        if self.weld_bead_radial_mm is not None:
            object.__setattr__(self, "weld_bead_radial_mm", _mm(self.weld_bead_radial_mm, "weld_bead_radial_mm"))
        if self.nozzle_standoff_length_mm is not None:
            object.__setattr__(self, "nozzle_standoff_length_mm", _mm(self.nozzle_standoff_length_mm, "nozzle_standoff_length_mm"))


@dataclass(frozen=True, slots=True)
class NormativeFlangeDrillingRow:
    """Normative bolt-circle & facing geometry row."""

    norm_standard: str
    nominal_dn: int
    nps_label: str
    rating_or_table_code: str
    default_facing: FlangeFacingOrThreadForm
    flange_od_mm: Decimal
    pcd_mm: Decimal
    bolt_count: int
    bolt_hole_dia_mm: Decimal
    flange_thickness_mm: Decimal
    raised_face_height_mm: Decimal = Decimal("0.00")
    rtj_ring_number: str | None = None
    citation: str = ""

    def __post_init__(self) -> None:
        object.__setattr__(self, "flange_od_mm", _mm(self.flange_od_mm, "flange_od_mm"))
        object.__setattr__(self, "pcd_mm", _mm(self.pcd_mm, "pcd_mm"))
        object.__setattr__(self, "bolt_hole_dia_mm", _mm(self.bolt_hole_dia_mm, "bolt_hole_dia_mm"))
        object.__setattr__(self, "flange_thickness_mm", _mm(self.flange_thickness_mm, "flange_thickness_mm"))
        object.__setattr__(self, "raised_face_height_mm", _mm(self.raised_face_height_mm, "raised_face_height_mm"))

    def to_dict(self) -> dict[str, JsonValue]:
        return {
            "norm_standard": self.norm_standard,
            "nominal_dn": self.nominal_dn,
            "nps_label": self.nps_label,
            "rating_or_table_code": self.rating_or_table_code,
            "default_facing": self.default_facing.value,
            "flange_od_mm": str(self.flange_od_mm),
            "pcd_mm": str(self.pcd_mm),
            "bolt_count": self.bolt_count,
            "bolt_hole_dia_mm": str(self.bolt_hole_dia_mm),
            "flange_thickness_mm": str(self.flange_thickness_mm),
            "raised_face_height_mm": str(self.raised_face_height_mm),
            "rtj_ring_number": self.rtj_ring_number,
            "citation": self.citation,
        }


@dataclass(frozen=True, slots=True)
class PipeScheduleBoreSpec:
    """Normative pipe OD and wall thickness (`ASME B36.10M / B36.19M`)."""

    pipe_standard: str
    nominal_dn: int
    nps_label: str
    schedule_code: str
    pipe_od_mm: Decimal
    wall_thickness_mm: Decimal
    citation: str = ""

    def __post_init__(self) -> None:
        object.__setattr__(self, "pipe_od_mm", _mm(self.pipe_od_mm, "pipe_od_mm"))
        object.__setattr__(self, "wall_thickness_mm", _mm(self.wall_thickness_mm, "wall_thickness_mm"))

    @property
    def nominal_bore_id_mm(self) -> Decimal:
        return (self.pipe_od_mm - RADIAL_MULTIPLIER_TWO * self.wall_thickness_mm).quantize(
            QUANT_MM, rounding=ROUND_HALF_UP
        )

    def to_dict(self) -> dict[str, JsonValue]:
        return {
            "pipe_standard": self.pipe_standard,
            "nominal_dn": self.nominal_dn,
            "nps_label": self.nps_label,
            "schedule_code": self.schedule_code,
            "pipe_od_mm": str(self.pipe_od_mm),
            "wall_thickness_mm": str(self.wall_thickness_mm),
            "nominal_bore_id_mm": str(self.nominal_bore_id_mm),
            "citation": self.citation,
        }


@dataclass(frozen=True, slots=True)
class ThreadGeometrySpec:
    """Normative tapered/parallel thread geometry (`NPT` `60deg` vs `BSPT/BSPP` `55deg`)."""

    thread_standard: str
    size_code: str
    nominal_dn: int
    is_tapered: bool
    flank_angle_deg: Decimal
    tpi_or_pitch_mm: Decimal
    major_od_mm: Decimal
    minor_clear_id_mm: Decimal
    citation: str = ""

    def __post_init__(self) -> None:
        object.__setattr__(self, "flank_angle_deg", _mm(self.flank_angle_deg, "flank_angle_deg"))
        object.__setattr__(self, "tpi_or_pitch_mm", _mm(self.tpi_or_pitch_mm, "tpi_or_pitch_mm"))
        object.__setattr__(self, "major_od_mm", _mm(self.major_od_mm, "major_od_mm"))
        object.__setattr__(self, "minor_clear_id_mm", _mm(self.minor_clear_id_mm, "minor_clear_id_mm"))

    def to_dict(self) -> dict[str, JsonValue]:
        return {
            "thread_standard": self.thread_standard,
            "size_code": self.size_code,
            "nominal_dn": self.nominal_dn,
            "is_tapered": self.is_tapered,
            "flank_angle_deg": str(self.flank_angle_deg),
            "tpi_or_pitch_mm": str(self.tpi_or_pitch_mm),
            "major_od_mm": str(self.major_od_mm),
            "minor_clear_id_mm": str(self.minor_clear_id_mm),
            "citation": self.citation,
        }


@dataclass(frozen=True, slots=True)
class FamilyInsertionClearanceSpec:
    """Per-option physical insertion envelope (`rigid_insertion_od_mm`, `min_radial_clearance_mm`, siblings)."""

    option_code: str
    mounting_topology: MountingTopologyKind
    insertion_direction: InsertionDirectionKind
    rigid_insertion_od_mm: Decimal
    min_radial_clearance_mm: Decimal = Decimal("2.00")
    folded_insertion_od_mm: Decimal | None = None
    max_nozzle_standoff_mm: Decimal | None = None
    min_fluid_sg_required: Decimal | None = None
    tw_internal_bore_id_mm: Decimal | None = None
    external_chamber_siblings: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "rigid_insertion_od_mm", _mm(self.rigid_insertion_od_mm, "rigid_insertion_od_mm"))
        object.__setattr__(self, "min_radial_clearance_mm", _mm(self.min_radial_clearance_mm, "min_radial_clearance_mm"))
        if self.folded_insertion_od_mm is not None:
            object.__setattr__(self, "folded_insertion_od_mm", _mm(self.folded_insertion_od_mm, "folded_insertion_od_mm"))
        if self.max_nozzle_standoff_mm is not None:
            object.__setattr__(self, "max_nozzle_standoff_mm", _mm(self.max_nozzle_standoff_mm, "max_nozzle_standoff_mm"))
        if self.min_fluid_sg_required is not None:
            object.__setattr__(self, "min_fluid_sg_required", _mm(self.min_fluid_sg_required, "min_fluid_sg_required"))
        if self.tw_internal_bore_id_mm is not None:
            object.__setattr__(self, "tw_internal_bore_id_mm", _mm(self.tw_internal_bore_id_mm, "tw_internal_bore_id_mm"))

    @property
    def required_throat_id_mm(self) -> Decimal:
        eff_od = self.folded_insertion_od_mm if self.folded_insertion_od_mm is not None else self.rigid_insertion_od_mm
        return (eff_od + RADIAL_MULTIPLIER_TWO * self.min_radial_clearance_mm).quantize(
            QUANT_MM, rounding=ROUND_HALF_UP
        )

    def to_dict(self) -> dict[str, JsonValue]:
        return {
            "option_code": self.option_code,
            "mounting_topology": self.mounting_topology.value,
            "insertion_direction": self.insertion_direction.value,
            "rigid_insertion_od_mm": str(self.rigid_insertion_od_mm),
            "min_radial_clearance_mm": str(self.min_radial_clearance_mm),
            "required_throat_id_mm": str(self.required_throat_id_mm),
            "folded_insertion_od_mm": str(self.folded_insertion_od_mm) if self.folded_insertion_od_mm is not None else None,
            "max_nozzle_standoff_mm": str(self.max_nozzle_standoff_mm) if self.max_nozzle_standoff_mm is not None else None,
            "min_fluid_sg_required": str(self.min_fluid_sg_required) if self.min_fluid_sg_required is not None else None,
            "tw_internal_bore_id_mm": str(self.tw_internal_bore_id_mm) if self.tw_internal_bore_id_mm is not None else None,
            "external_chamber_siblings": list(self.external_chamber_siblings),
        }


@dataclass(frozen=True, slots=True)
class ConstructiveMechanicalRemedy:
    """Ranked constructive remedy synthesized when a nozzle throat bore jams (`Tier 1..3`)."""

    tier_rank: int
    remedy_kind: str
    target_code: str
    engineering_instruction: str

    def to_dict(self) -> dict[str, JsonValue]:
        return {
            "tier_rank": self.tier_rank,
            "remedy_kind": self.remedy_kind,
            "target_code": self.target_code,
            "engineering_instruction": self.engineering_instruction,
        }


@dataclass(frozen=True, slots=True)
class ConnectionClearanceVerdict:
    """Deterministic flange mating + `ID_eff` throat clearance + `DT-04` modality verdict."""

    passed: bool
    modality: SlotEpistemicModality
    attention: TrafficLightAttention
    effective_throat_id_mm: Decimal | None
    required_throat_id_mm: Decimal
    radial_clearance_margin_mm: Decimal | None
    guard_codes: tuple[MechanicalGuardCode, ...]
    remedies: tuple[ConstructiveMechanicalRemedy, ...]
    detail: str

    def to_dict(self) -> dict[str, JsonValue]:
        return {
            "passed": self.passed,
            "modality": self.modality.value,
            "attention": self.attention.value,
            "effective_throat_id_mm": str(self.effective_throat_id_mm) if self.effective_throat_id_mm is not None else None,
            "required_throat_id_mm": str(self.required_throat_id_mm),
            "radial_clearance_margin_mm": (
                str(self.radial_clearance_margin_mm)
                if self.radial_clearance_margin_mm is not None
                else None
            ),
            "guard_codes": [g.value for g in self.guard_codes],
            "remedies": [r.to_dict() for r in self.remedies],
            "detail": self.detail,
        }


def compute_effective_throat_id_mm(
    schedule: PipeScheduleBoreSpec,
    *,
    nozzle_liner_radial_mm: Decimal = Decimal("0.00"),
    weld_bead_radial_mm: Decimal = Decimal("1.00"),
) -> Decimal:
    """`ID_eff = OD - 2*t_wall - 2*t_liner - 2*d_weld` (`Q-SS-08 § 2.2`)."""
    liner_r = _mm(nozzle_liner_radial_mm, "nozzle_liner_radial_mm")
    weld_r = _mm(weld_bead_radial_mm, "weld_bead_radial_mm")
    eff = (
        schedule.pipe_od_mm
        - RADIAL_MULTIPLIER_TWO * schedule.wall_thickness_mm
        - RADIAL_MULTIPLIER_TWO * liner_r
        - RADIAL_MULTIPLIER_TWO * weld_r
    )
    return eff.quantize(QUANT_MM, rounding=ROUND_HALF_UP)


def check_flange_facing_and_drilling_compatibility(
    buyer_conn: MechanicalConnectionSpec,
    instrument_conn: MechanicalConnectionSpec,
    *,
    flange_table: Mapping[tuple[str, int, str], NormativeFlangeDrillingRow],
    thread_table: Mapping[tuple[str, str], ThreadGeometrySpec],
    policy: ClearancePolicyDefaults,
) -> tuple[bool, tuple[MechanicalGuardCode, ...], str]:
    """Checks cross-standard PCD/bolt mismatches (`PN16 != ASME 150#`), thread flank (`NPT != BSP`), & FF-on-RF guard."""
    if buyer_conn.connection_kind != instrument_conn.connection_kind:
        if {buyer_conn.connection_kind, instrument_conn.connection_kind} == {
            ConnectionKind.THREADED_FEMALE,
            ConnectionKind.THREADED_MALE,
        }:
            pass
        else:
            return (
                False,
                (MechanicalGuardCode.FLANGE_BOLT_CIRCLE_MISMATCH_VETO,),
                f"Connection genus mismatch: buyer '{buyer_conn.connection_kind.value}' vs instrument '{instrument_conn.connection_kind.value}'.",
            )

    if buyer_conn.connection_kind in (ConnectionKind.THREADED_FEMALE, ConnectionKind.THREADED_MALE):
        b_th = thread_table.get((buyer_conn.norm_standard.upper(), buyer_conn.rating_or_table_code.upper()))
        i_th = thread_table.get((instrument_conn.norm_standard.upper(), instrument_conn.rating_or_table_code.upper()))
        if b_th is not None and i_th is not None:
            if (
                b_th.flank_angle_deg != i_th.flank_angle_deg
                or b_th.tpi_or_pitch_mm != i_th.tpi_or_pitch_mm
                or (not b_th.is_tapered and i_th.is_tapered and b_th.thread_standard != i_th.thread_standard)
            ):
                return (
                    False,
                    (MechanicalGuardCode.THREAD_FLANK_PITCH_GALLING_VETO,),
                    (
                        f"Thread galling veto: '{b_th.thread_standard} {b_th.size_code}' "
                        f"({b_th.flank_angle_deg} deg, pitch/TPI {b_th.tpi_or_pitch_mm}) != "
                        f"'{i_th.thread_standard} {i_th.size_code}' ({i_th.flank_angle_deg} deg, pitch/TPI {i_th.tpi_or_pitch_mm})."
                    ),
                )
        elif buyer_conn.facing_or_thread_form != instrument_conn.facing_or_thread_form:
            return (
                False,
                (MechanicalGuardCode.THREAD_FLANK_PITCH_GALLING_VETO,),
                "Thread flank angle / taper mismatch between buyer boss and instrument connection.",
            )
        return True, (), "Thread form and pitch verified."

    if buyer_conn.connection_kind is ConnectionKind.FLANGED:
        b_key = (buyer_conn.norm_standard.upper(), buyer_conn.nominal_dn, buyer_conn.rating_or_table_code.upper())
        i_key = (instrument_conn.norm_standard.upper(), instrument_conn.nominal_dn, instrument_conn.rating_or_table_code.upper())
        b_fl = flange_table.get(b_key)
        i_fl = flange_table.get(i_key)
        if b_fl is not None and i_fl is not None:
            if (
                b_fl.pcd_mm != i_fl.pcd_mm
                or b_fl.bolt_count != i_fl.bolt_count
                or b_fl.bolt_hole_dia_mm != i_fl.bolt_hole_dia_mm
            ):
                return (
                    False,
                    (MechanicalGuardCode.FLANGE_BOLT_CIRCLE_MISMATCH_VETO,),
                    (
                        f"Flange bolt-circle mismatch: buyer {b_fl.norm_standard} DN{b_fl.nominal_dn} {b_fl.rating_or_table_code} "
                        f"(PCD {b_fl.pcd_mm} mm, {b_fl.bolt_count}xM/hole {b_fl.bolt_hole_dia_mm} mm) != "
                        f"instrument {i_fl.norm_standard} DN{i_fl.nominal_dn} {i_fl.rating_or_table_code} "
                        f"(PCD {i_fl.pcd_mm} mm, {i_fl.bolt_count}xhole {i_fl.bolt_hole_dia_mm} mm)."
                    ),
                )
        elif b_key != i_key:
            return (
                False,
                (MechanicalGuardCode.FLANGE_BOLT_CIRCLE_MISMATCH_VETO,),
                f"Flange standard/rating mismatch: {b_key} != {i_key}.",
            )

        if (buyer_conn.facing_or_thread_form is FlangeFacingOrThreadForm.RTJ) != (
            instrument_conn.facing_or_thread_form is FlangeFacingOrThreadForm.RTJ
        ):
            return (
                False,
                (MechanicalGuardCode.RTJ_FACING_MISMATCH_VETO,),
                "Ring-Type Joint (RTJ) facing cannot mate against flat/raised face without matching ring groove.",
            )

        if (
            instrument_conn.facing_or_thread_form is FlangeFacingOrThreadForm.FF
            and buyer_conn.facing_or_thread_form is FlangeFacingOrThreadForm.RF
            and instrument_conn.flange_material_code.upper() in policy.brittle_flange_materials
        ):
            return (
                True,
                (MechanicalGuardCode.REQUIRES_FULL_FACE_SPACER_RING_TORQUE_LIMIT,),
                "Polymer/brittle Flat-Face flange mating onto Raised-Face steel nozzle requires full-face spacer ring and controlled bolt torque.",
            )

    return True, (), "Mechanical connection mating verified."


def verify_thermowell_sheath_bore_fit(
    *,
    sensor_sheath_od_mm: Decimal,
    thermowell_bore_id_mm: Decimal,
    policy: ClearancePolicyDefaults,
) -> tuple[bool, Decimal]:
    """Verifies `0.25 mm <= (ID_tw_bore - OD_sheath) / 2 <= 1.00 mm` coaxial clearance & thermal response."""
    s_od = _mm(sensor_sheath_od_mm, "sensor_sheath_od_mm")
    tw_id = _mm(thermowell_bore_id_mm, "thermowell_bore_id_mm")
    radial_gap = ((tw_id - s_od) / RADIAL_MULTIPLIER_TWO).quantize(QUANT_MM, rounding=ROUND_HALF_UP)
    ok = policy.coaxial_radial_gap_min_mm <= radial_gap <= policy.coaxial_radial_gap_max_mm
    return ok, radial_gap


def build_canonical_dt04_nozzle_clearance_table() -> DeclarativeDecisionTableAST:
    """Constructs & compile-time verifies `DT-04` (`4 x 3 x 4 = 48` Cartesian states)."""
    topologies = tuple(t.value for t in MountingTopologyKind)
    sched_states = ("EXPLICIT_SCHEDULE", "UNSPECIFIED_SCHEDULE", "NOT_APPLICABLE_NON_PIPE")
    band_states = tuple(b.value for b in ThroatScheduleBandState)

    rules = (
        # Non-throat topologies (`T2`, `T3`, `T4`) do not depend on buyer pipe wall schedule for float throat passage
        DeclarativeDecisionRule(
            rule_id="DT04_R01_EXTERNAL_BYPASS",
            condition_vector=(MountingTopologyKind.T2_EXTERNAL_CHAMBER_BYPASS.value, "*", "*"),
            output_modality=SlotEpistemicModality.DETERMINISTIC_PHYSICS_DERIVED,
            output_attention=TrafficLightAttention.GREEN,
            action_code="BYPASS_CHAMBER_NO_THROAT_INSERTION",
            rationale="External chamber contains float/displacer outside buyer nozzle throat.",
        ),
        DeclarativeDecisionRule(
            rule_id="DT04_R02_NON_INTRUSIVE_WAVE",
            condition_vector=(MountingTopologyKind.T3_NON_INTRUSIVE_WAVE_BEAM.value, "*", "*"),
            output_modality=SlotEpistemicModality.DETERMINISTIC_PHYSICS_DERIVED,
            output_attention=TrafficLightAttention.GREEN,
            action_code="NON_INTRUSIVE_BEAM_CLEAR",
            rationale="Non-intrusive wave/beam sensor has zero rigid throat insertion jam.",
        ),
        DeclarativeDecisionRule(
            rule_id="DT04_R03_COAXIAL_TW_JAM",
            condition_vector=(
                MountingTopologyKind.T4_THERMOWELL_SHEATH_COAXIAL.value,
                "*",
                ThroatScheduleBandState.JAMS_EVEN_LIGHTEST_SCHEDULE.value,
            ),
            output_modality=SlotEpistemicModality.DETERMINISTIC_PHYSICS_DERIVED,
            output_attention=TrafficLightAttention.RED,
            action_code="VETO_COAXIAL_THERMOWELL_JAM",
            rationale="Thermowell root OD or sensor sheath violates nozzle/bore clearance.",
        ),
        DeclarativeDecisionRule(
            rule_id="DT04_R04_COAXIAL_TW_HEAVY_HOLD",
            condition_vector=(
                MountingTopologyKind.T4_THERMOWELL_SHEATH_COAXIAL.value,
                "*",
                ThroatScheduleBandState.JAMS_HEAVY_SCHEDULE_ONLY.value,
            ),
            output_modality=SlotEpistemicModality.CONDITIONAL_BUYER_SPECIFY_HOLD,
            output_attention=TrafficLightAttention.AMBER_RATIFIED_HOLD,
            action_code="CONFIRM_NOZZLE_SCHEDULE_FOR_TW_ROOT",
            rationale="Thermowell root clears Sch 40 but interferes on Sch 80/160; confirm nozzle schedule.",
        ),
        DeclarativeDecisionRule(
            rule_id="DT04_R05_COAXIAL_TW_PASS_ALL",
            condition_vector=(
                MountingTopologyKind.T4_THERMOWELL_SHEATH_COAXIAL.value,
                "*",
                ThroatScheduleBandState.PASSES_ALL_STANDARD_SCHEDULES.value,
            ),
            output_modality=SlotEpistemicModality.DETERMINISTIC_PHYSICS_DERIVED,
            output_attention=TrafficLightAttention.GREEN,
            action_code="COAXIAL_TW_VERIFIED",
            rationale="Thermowell root and internal sheath clearance verified across schedules.",
        ),
        DeclarativeDecisionRule(
            rule_id="DT04_R06_COAXIAL_TW_PASS_EXPLICIT",
            condition_vector=(
                MountingTopologyKind.T4_THERMOWELL_SHEATH_COAXIAL.value,
                "*",
                ThroatScheduleBandState.PASSES_EXPLICIT_BUYER_SCHEDULE.value,
            ),
            output_modality=SlotEpistemicModality.EXPLICIT_BUYER_FACT,
            output_attention=TrafficLightAttention.GREEN,
            action_code="COAXIAL_TW_EXPLICIT_VERIFIED",
            rationale="Thermowell root clears explicit buyer nozzle schedule.",
        ),
        # T1 Direct Throat Insertion (`FGSO`, `VFSL`, `FLT`...)
        DeclarativeDecisionRule(
            rule_id="DT04_R07_T1_IMPOSSIBLE_ALL_SCHEDULES",
            condition_vector=(
                MountingTopologyKind.T1_DIRECT_THROAT_INSERTION.value,
                "*",
                ThroatScheduleBandState.JAMS_EVEN_LIGHTEST_SCHEDULE.value,
            ),
            output_modality=SlotEpistemicModality.DETERMINISTIC_PHYSICS_DERIVED,
            output_attention=TrafficLightAttention.RED,
            action_code="VETO_THROAT_JAM_SYNTHESIZE_3_REMEDIES",
            rationale="Sensing element OD exceeds clear bore ID_eff even at lightest schedule.",
        ),
        DeclarativeDecisionRule(
            rule_id="DT04_R08_T1_EXPLICIT_JAM",
            condition_vector=(
                MountingTopologyKind.T1_DIRECT_THROAT_INSERTION.value,
                "EXPLICIT_SCHEDULE",
                ThroatScheduleBandState.JAMS_HEAVY_SCHEDULE_ONLY.value,
            ),
            output_modality=SlotEpistemicModality.DETERMINISTIC_PHYSICS_DERIVED,
            output_attention=TrafficLightAttention.RED,
            action_code="VETO_EXPLICIT_HEAVY_SCHEDULE_THROAT_JAM",
            rationale="Buyer's explicit heavy pipe schedule reduces ID_eff below required insertion clearance.",
        ),
        DeclarativeDecisionRule(
            rule_id="DT04_R09_T1_UNSPECIFIED_HEAVY_AMBER_HOLD",
            condition_vector=(
                MountingTopologyKind.T1_DIRECT_THROAT_INSERTION.value,
                "UNSPECIFIED_SCHEDULE",
                ThroatScheduleBandState.JAMS_HEAVY_SCHEDULE_ONLY.value,
            ),
            output_modality=SlotEpistemicModality.CONDITIONAL_BUYER_SPECIFY_HOLD,
            output_attention=TrafficLightAttention.AMBER_RATIFIED_HOLD,
            action_code="HOLD_CONFIRM_BUYER_NOZZLE_SCHEDULE_NOT_SCH80",
            rationale="Element passes Sch 40 but jams inside Sch 80/160; hold until buyer confirms nozzle schedule.",
        ),
        DeclarativeDecisionRule(
            rule_id="DT04_R10_T1_NON_PIPE_HEAVY_AMBER",
            condition_vector=(
                MountingTopologyKind.T1_DIRECT_THROAT_INSERTION.value,
                "NOT_APPLICABLE_NON_PIPE",
                ThroatScheduleBandState.JAMS_HEAVY_SCHEDULE_ONLY.value,
            ),
            output_modality=SlotEpistemicModality.CONDITIONAL_BUYER_SPECIFY_HOLD,
            output_attention=TrafficLightAttention.AMBER,
            action_code="CONFIRM_BOSS_THROAT_ID",
            rationale="Confirm custom boss throat bore ID exceeds sensing element OD + 4 mm.",
        ),
        DeclarativeDecisionRule(
            rule_id="DT04_R11_T1_PASSES_ALL",
            condition_vector=(
                MountingTopologyKind.T1_DIRECT_THROAT_INSERTION.value,
                "*",
                ThroatScheduleBandState.PASSES_ALL_STANDARD_SCHEDULES.value,
            ),
            output_modality=SlotEpistemicModality.DETERMINISTIC_PHYSICS_DERIVED,
            output_attention=TrafficLightAttention.GREEN,
            action_code="DIRECT_INSERTION_CLEAR_ALL_SCHEDULES",
            rationale="Sensing element clears ID_eff across all standard schedules including Sch 80.",
        ),
        DeclarativeDecisionRule(
            rule_id="DT04_R12_T1_PASSES_EXPLICIT",
            condition_vector=(
                MountingTopologyKind.T1_DIRECT_THROAT_INSERTION.value,
                "*",
                ThroatScheduleBandState.PASSES_EXPLICIT_BUYER_SCHEDULE.value,
            ),
            output_modality=SlotEpistemicModality.EXPLICIT_BUYER_FACT,
            output_attention=TrafficLightAttention.GREEN,
            action_code="DIRECT_INSERTION_CLEAR_EXPLICIT_SCHEDULE",
            rationale="Sensing element clears ID_eff at buyer's explicit nozzle schedule.",
        ),
    )

    table = DeclarativeDecisionTableAST(
        table_id="DT04_NOZZLE_CLEARANCE_MODALITY",
        hit_policy=DecisionHitPolicy.FIRST,
        input_axes=(
            ("mounting_topology", topologies),
            ("schedule_spec_state", sched_states),
            ("throat_band_state", band_states),
        ),
        rules=rules,
    )
    verified = verify_decision_table_completeness_and_safety(table)
    if verified != 48:
        raise AssertionError(f"Expected 48 verified states in DT-04, got {verified}.")
    return table


DT04_NOZZLE_CLEARANCE_TABLE: DeclarativeDecisionTableAST = build_canonical_dt04_nozzle_clearance_table()


def synthesize_clearance_remedies(
    *,
    blocked_spec: FamilyInsertionClearanceSpec,
    sibling_options: Sequence[FamilyInsertionClearanceSpec],
    available_schedules_for_dn: Mapping[int, Sequence[PipeScheduleBoreSpec]],
    operating_sg: Decimal | None,
    nozzle_liner_radial_mm: Decimal,
    weld_bead_radial_mm: Decimal,
) -> tuple[ConstructiveMechanicalRemedy, ...]:
    """Synthesizes up to 3 constructive engineering remedies when `ID_eff < OD_insert + 2*c_min`."""
    remedies: list[ConstructiveMechanicalRemedy] = []

    # Tier 1: Smaller compact sensing element in the same family whose `min_fluid_sg_required <= operating_sg`
    for cand in sibling_options:
        if cand.option_code == blocked_spec.option_code:
            continue
        if cand.required_throat_id_mm >= blocked_spec.required_throat_id_mm:
            continue
        if (
            cand.min_fluid_sg_required is not None
            and operating_sg is not None
            and operating_sg < cand.min_fluid_sg_required
        ):
            continue
        remedies.append(
            ConstructiveMechanicalRemedy(
                tier_rank=1,
                remedy_kind="COMPACT_SENSING_ELEMENT_SAME_FAMILY",
                target_code=cand.option_code,
                engineering_instruction=(
                    f"Select compact sensing element '{cand.option_code}' "
                    f"(OD {cand.rigid_insertion_od_mm} mm, requires >= {cand.required_throat_id_mm} mm clear bore"
                    + (f", min SG >= {cand.min_fluid_sg_required}" if cand.min_fluid_sg_required is not None else "")
                    + ")."
                ),
            )
        )
        break

    # Tier 2: External chamber / cage bypass sibling (`T2_EXTERNAL_CHAMBER_BYPASS`)
    if blocked_spec.external_chamber_siblings:
        sib_list = ", ".join(blocked_spec.external_chamber_siblings)
        remedies.append(
            ConstructiveMechanicalRemedy(
                tier_rank=2,
                remedy_kind="EXTERNAL_CHAMBER_BYPASS_SIBLING",
                target_code=blocked_spec.external_chamber_siblings[0],
                engineering_instruction=(
                    f"Route to external cage/chamber sibling ({sib_list}) mating directly to the existing nozzle flange "
                    f"with zero float insertion through the nozzle throat."
                ),
            )
        )

    # Tier 3: Minimum larger nominal DN whose schedule clears `required_throat_id_mm` (with anti-reducer warning!)
    for cand_dn in sorted(available_schedules_for_dn.keys()):
        scheds = available_schedules_for_dn[cand_dn]
        if scheds and all(
            compute_effective_throat_id_mm(
                sc,
                nozzle_liner_radial_mm=nozzle_liner_radial_mm,
                weld_bead_radial_mm=weld_bead_radial_mm,
            )
            >= blocked_spec.required_throat_id_mm
            for sc in scheds
        ):
            remedies.append(
                ConstructiveMechanicalRemedy(
                    tier_rank=3,
                    remedy_kind="BUYER_NOZZLE_UPSIZE_TQ_ANTI_REDUCER",
                    target_code=f"DN{cand_dn}",
                    engineering_instruction=(
                        f"Technical Query (TQ): Upsize vessel mounting nozzle full-bore to >= DN{cand_dn} "
                        f"(WARNING: Do NOT use a concentric/expanding flange reducer on the existing smaller nozzle — "
                        f"the sensing element still cannot pass through the narrower vessel neck!)."
                    ),
                )
            )
            break

    return tuple(remedies)


def evaluate_connection_and_bore_clearance(
    *,
    buyer_conn: MechanicalConnectionSpec,
    instrument_conn: MechanicalConnectionSpec,
    insertion_spec: FamilyInsertionClearanceSpec,
    flange_table: Mapping[tuple[str, int, str], NormativeFlangeDrillingRow],
    schedules_by_dn: Mapping[int, Sequence[PipeScheduleBoreSpec]],
    thread_table: Mapping[tuple[str, str], ThreadGeometrySpec],
    policy: ClearancePolicyDefaults,
    sibling_options: Sequence[FamilyInsertionClearanceSpec] = (),
    operating_sg: Decimal | None = None,
) -> ConnectionClearanceVerdict:
    """Evaluates `< 0.5 ms` flange/thread mating + `ID_eff` bore clearance + `DT-04` + 3-tier remedies."""
    mating_ok, mating_guards, mating_msg = check_flange_facing_and_drilling_compatibility(
        buyer_conn,
        instrument_conn,
        flange_table=flange_table,
        thread_table=thread_table,
        policy=policy,
    )
    if not mating_ok:
        return ConnectionClearanceVerdict(
            passed=False,
            modality=SlotEpistemicModality.DETERMINISTIC_PHYSICS_DERIVED,
            attention=TrafficLightAttention.RED,
            effective_throat_id_mm=None,
            required_throat_id_mm=insertion_spec.required_throat_id_mm,
            radial_clearance_margin_mm=None,
            guard_codes=mating_guards,
            remedies=(),
            detail=mating_msg,
        )

    guards = list(mating_guards)

    # Check nozzle standoff dead-zone (`L_nozzle <= L_deadzone_max`)
    if (
        buyer_conn.nozzle_standoff_length_mm is not None
        and insertion_spec.max_nozzle_standoff_mm is not None
        and buyer_conn.nozzle_standoff_length_mm > insertion_spec.max_nozzle_standoff_mm
    ):
        guards.append(MechanicalGuardCode.NOZZLE_STANDOFF_DEAD_ZONE_EXCEEDED)
        return ConnectionClearanceVerdict(
            passed=False,
            modality=SlotEpistemicModality.DETERMINISTIC_PHYSICS_DERIVED,
            attention=TrafficLightAttention.RED,
            effective_throat_id_mm=None,
            required_throat_id_mm=insertion_spec.required_throat_id_mm,
            radial_clearance_margin_mm=None,
            guard_codes=tuple(guards),
            remedies=(),
            detail=(
                f"Buyer nozzle standoff {buyer_conn.nozzle_standoff_length_mm} mm exceeds "
                f"inactive stem extension {insertion_spec.max_nozzle_standoff_mm} mm (sensing element trapped inside nozzle pocket)."
            ),
        )

    # Inside-manway assembly or external chamber / non-intrusive wave skips throat-insertion jam
    if (
        insertion_spec.insertion_direction is not InsertionDirectionKind.FROM_OUTSIDE_THROUGH_NOZZLE
        or insertion_spec.mounting_topology
        in (
            MountingTopologyKind.T2_EXTERNAL_CHAMBER_BYPASS,
            MountingTopologyKind.T3_NON_INTRUSIVE_WAVE_BEAM,
        )
    ):
        dt_rule = evaluate_decision_table(
            DT04_NOZZLE_CLEARANCE_TABLE,
            {
                "mounting_topology": insertion_spec.mounting_topology.value,
                "schedule_spec_state": "NOT_APPLICABLE_NON_PIPE",
                "throat_band_state": ThroatScheduleBandState.PASSES_ALL_STANDARD_SCHEDULES.value,
            },
        )
        eff_attn = (
            TrafficLightAttention.AMBER
            if MechanicalGuardCode.REQUIRES_FULL_FACE_SPACER_RING_TORQUE_LIMIT in guards
            else dt_rule.output_attention
        )
        return ConnectionClearanceVerdict(
            passed=True,
            modality=dt_rule.output_modality,
            attention=eff_attn,
            effective_throat_id_mm=None,
            required_throat_id_mm=insertion_spec.required_throat_id_mm,
            radial_clearance_margin_mm=None,
            guard_codes=tuple(guards),
            remedies=(),
            detail=mating_msg,
        )

    weld_r = (
        buyer_conn.weld_bead_radial_mm
        if buyer_conn.weld_bead_radial_mm is not None
        else policy.default_weld_bead_radial_mm
    )
    dn_schedules = tuple(schedules_by_dn.get(buyer_conn.nominal_dn, ()))
    req_id = insertion_spec.required_throat_id_mm

    if buyer_conn.schedule_code:
        sched_match = next(
            (s for s in dn_schedules if s.schedule_code.upper() == buyer_conn.schedule_code.upper()),
            None,
        )
        if sched_match is not None:
            id_eff = compute_effective_throat_id_mm(
                sched_match,
                nozzle_liner_radial_mm=buyer_conn.nozzle_liner_radial_mm,
                weld_bead_radial_mm=weld_r,
            )
            margin = ((id_eff - insertion_spec.rigid_insertion_od_mm) / RADIAL_MULTIPLIER_TWO).quantize(
                QUANT_MM, rounding=ROUND_HALF_UP
            )
            if id_eff >= req_id:
                band_state = ThroatScheduleBandState.PASSES_EXPLICIT_BUYER_SCHEDULE
            else:
                lightest_id = max(
                    (
                        compute_effective_throat_id_mm(
                            s,
                            nozzle_liner_radial_mm=buyer_conn.nozzle_liner_radial_mm,
                            weld_bead_radial_mm=weld_r,
                        )
                        for s in dn_schedules
                    ),
                    default=id_eff,
                )
                band_state = (
                    ThroatScheduleBandState.JAMS_EVEN_LIGHTEST_SCHEDULE
                    if lightest_id < req_id
                    else ThroatScheduleBandState.JAMS_HEAVY_SCHEDULE_ONLY
                )
            dt_rule = evaluate_decision_table(
                DT04_NOZZLE_CLEARANCE_TABLE,
                {
                    "mounting_topology": insertion_spec.mounting_topology.value,
                    "schedule_spec_state": "EXPLICIT_SCHEDULE",
                    "throat_band_state": band_state.value,
                },
            )
            passed = dt_rule.output_attention is not TrafficLightAttention.RED
            remedies: tuple[ConstructiveMechanicalRemedy, ...] = ()
            if not passed:
                guards.append(MechanicalGuardCode.NOZZLE_THROAT_INSERTION_JAM_VETO)
                remedies = synthesize_clearance_remedies(
                    blocked_spec=insertion_spec,
                    sibling_options=sibling_options,
                    available_schedules_for_dn=schedules_by_dn,
                    operating_sg=operating_sg,
                    nozzle_liner_radial_mm=buyer_conn.nozzle_liner_radial_mm,
                    weld_bead_radial_mm=weld_r,
                )
            return ConnectionClearanceVerdict(
                passed=passed,
                modality=dt_rule.output_modality,
                attention=(
                    TrafficLightAttention.AMBER
                    if (passed and MechanicalGuardCode.REQUIRES_FULL_FACE_SPACER_RING_TORQUE_LIMIT in guards)
                    else dt_rule.output_attention
                ),
                effective_throat_id_mm=id_eff,
                required_throat_id_mm=req_id,
                radial_clearance_margin_mm=margin,
                guard_codes=tuple(guards),
                remedies=remedies,
                detail=(
                    f"DN{buyer_conn.nominal_dn} {sched_match.schedule_code}: ID_eff = {id_eff} mm "
                    f"(OD {sched_match.pipe_od_mm} - 2*{sched_match.wall_thickness_mm} wall - 2*{weld_r} weld) "
                    f"vs required {req_id} mm (insert OD {insertion_spec.rigid_insertion_od_mm} mm)."
                ),
            )

    # Buyer omitted pipe schedule -> evaluate band `[ID_eff(heaviest), ID_eff(lightest)]`
    if dn_schedules:
        eff_ids = [
            compute_effective_throat_id_mm(
                s,
                nozzle_liner_radial_mm=buyer_conn.nozzle_liner_radial_mm,
                weld_bead_radial_mm=weld_r,
            )
            for s in dn_schedules
        ]
        min_id = min(eff_ids)
        max_id = max(eff_ids)
        if min_id >= req_id:
            band_state = ThroatScheduleBandState.PASSES_ALL_STANDARD_SCHEDULES
        elif max_id < req_id:
            band_state = ThroatScheduleBandState.JAMS_EVEN_LIGHTEST_SCHEDULE
        else:
            band_state = ThroatScheduleBandState.JAMS_HEAVY_SCHEDULE_ONLY

        dt_rule = evaluate_decision_table(
            DT04_NOZZLE_CLEARANCE_TABLE,
            {
                "mounting_topology": insertion_spec.mounting_topology.value,
                "schedule_spec_state": "UNSPECIFIED_SCHEDULE",
                "throat_band_state": band_state.value,
            },
        )
        passed = dt_rule.output_attention is not TrafficLightAttention.RED
        remedies = ()
        if not passed or dt_rule.output_attention in (
            TrafficLightAttention.AMBER,
            TrafficLightAttention.AMBER_RATIFIED_HOLD,
        ):
            if not passed:
                guards.append(MechanicalGuardCode.NOZZLE_THROAT_INSERTION_JAM_VETO)
            remedies = synthesize_clearance_remedies(
                blocked_spec=insertion_spec,
                sibling_options=sibling_options,
                available_schedules_for_dn=schedules_by_dn,
                operating_sg=operating_sg,
                nozzle_liner_radial_mm=buyer_conn.nozzle_liner_radial_mm,
                weld_bead_radial_mm=weld_r,
            )
        margin = ((min_id - insertion_spec.rigid_insertion_od_mm) / RADIAL_MULTIPLIER_TWO).quantize(
            QUANT_MM, rounding=ROUND_HALF_UP
        )
        return ConnectionClearanceVerdict(
            passed=passed,
            modality=dt_rule.output_modality,
            attention=dt_rule.output_attention,
            effective_throat_id_mm=min_id,
            required_throat_id_mm=req_id,
            radial_clearance_margin_mm=margin,
            guard_codes=tuple(guards),
            remedies=remedies,
            detail=f"Unspecified schedule on DN{buyer_conn.nominal_dn}: ID_eff band [{min_id}, {max_id}] mm vs required {req_id} mm.",
        )

    return ConnectionClearanceVerdict(
        passed=True,
        modality=SlotEpistemicModality.CONDITIONAL_BUYER_SPECIFY_HOLD,
        attention=TrafficLightAttention.AMBER,
        effective_throat_id_mm=None,
        required_throat_id_mm=req_id,
        radial_clearance_margin_mm=None,
        guard_codes=tuple(guards),
        remedies=(),
        detail=f"No normative pipe schedule rows for DN{buyer_conn.nominal_dn}; verify clear nozzle bore >= {req_id} mm.",
    )


@dataclass(frozen=True, slots=True)
class CompiledClearanceMatrixAST:
    """Lowered `Leaf C2` Flange Mating & Bore Clearance AST (`DT-04` `48/48` verified)."""

    family_code: str
    variant_partition_key: str
    insertion_specs: tuple[FamilyInsertionClearanceSpec, ...]
    policy: ClearancePolicyDefaults
    dt04_verified_states: int = 48

    @property
    def ast_sha256(self) -> str:
        raw = json.dumps(self.to_dict(), sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(raw).hexdigest()

    def to_dict(self) -> dict[str, JsonValue]:
        return {
            "family_code": self.family_code,
            "variant_partition_key": self.variant_partition_key,
            "insertion_specs": [s.to_dict() for s in self.insertion_specs],
            "policy": self.policy.to_dict(),
            "dt04_verified_states": self.dt04_verified_states,
        }

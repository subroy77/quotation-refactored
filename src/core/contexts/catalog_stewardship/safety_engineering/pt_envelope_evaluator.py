"""Pure Core Multi-Envelope P-T Derating, 3-Zone Thermal Isolation & Divisor Evaluator (`Q-SS-05` / `CA-10.2` / `C7`).

Coordinates (`RULE-03`):
- [Row 2: System of Intelligence + Row 5: System of Compliance x Col 1: Pure Exact Decimal Kernel]
- Is It a Sidecar?: NO (`0` SDKs, `0` floats, `0` hardcoded material/modifier/tenant strings; enforces
  2-sided `bar_g` & `degC` meet, `Z1/Z2/Z3` thermal isolation, data-injected `DeclarativeModifierRule`s,
  and `SAFETY_APPROVER` hydrotest divisor abstention).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal, ROUND_HALF_UP
from enum import StrEnum
import hashlib
import json
from typing import Mapping, Sequence

from src.core.shared_kernel.supply.cegar_safety_guards import (
    DeclarativeModifierRule as DeclarativeModifierRule,
)
from src.core.shared_kernel.primitives import JsonObject, JsonValue, is_binary_float_value

QUANT_PRESSURE_BAR_G: Decimal = Decimal("0.000001")
QUANT_TEMP_C: Decimal = Decimal("0.01")
FULL_VACUUM_FLOOR_BAR_G: Decimal = Decimal("-1.013250")
ATMOSPHERIC_VENTED_CEILING_BAR_G: Decimal = Decimal("0.050000")
STRICT_DIVISOR_IDENTITY_FLOOR: Decimal = Decimal("1.000")


class PressureBasisKind(StrEnum):
    """Distinguishes true operating MAWP from shop hydrotest, atmospheric zero-gauge, and normative curves."""

    MAWP_OPERATING = "MAWP_OPERATING"
    AMBIENT_OPERATING_UNDERATED = "AMBIENT_OPERATING_UNDERATED"
    HYDROSTATIC_TEST_ONLY = "HYDROSTATIC_TEST_ONLY"
    ATMOSPHERIC_VENTED_ZERO_GAUGE = "ATMOSPHERIC_VENTED_ZERO_GAUGE"
    DELEGATED_NORMATIVE_STANDARD = "DELEGATED_NORMATIVE_STANDARD"


class ThermalZoneKind(StrEnum):
    """Three non-compensatory thermal zones (`Z2` neck cooling never lifts `Z1` wetted process cap)."""

    Z1_WETTED_PROCESS = "Z1_WETTED_PROCESS"
    Z2_NECK_ELECTRONICS = "Z2_NECK_ELECTRONICS"
    Z3_AMBIENT_SURROUNDINGS = "Z3_AMBIENT_SURROUNDINGS"


class CurveInterpolationMode(StrEnum):
    """Interpolation mode for `NormativeDeratingCurve`."""

    PIECEWISE_LINEAR = "PIECEWISE_LINEAR"
    STEP_CEILING = "STEP_CEILING"
    SATURATION_COUPLED = "SATURATION_COUPLED"


class EnvelopeVerdictStatus(StrEnum):
    """Outcome of `evaluate_pt_envelope_admissibility`."""

    ADMISSIBLE_VERIFIED = "ADMISSIBLE_VERIFIED"
    ADMISSIBLE_WITH_MANDATORY_MODIFIER = "ADMISSIBLE_WITH_MANDATORY_MODIFIER"
    VETO_OUTSIDE_ENVELOPE = "VETO_OUTSIDE_ENVELOPE"
    ABSTAIN_MISSING_DUTY_OR_UNPINNED_HYDROTEST = "ABSTAIN_MISSING_DUTY_OR_UNPINNED_HYDROTEST"


class InvalidSafetyDivisorError(ValueError):
    """Raised when a proposed `test_to_mawp_divisor` violates `> 1.000` or the normative minimum divisor."""


def _ensure_decimal(val: Decimal | int | str, label: str) -> Decimal:
    if is_binary_float_value(val) or isinstance(val, bool):
        raise TypeError(f"Exact Decimal required for '{label}', got {type(val).__name__}.")
    return val if isinstance(val, Decimal) else Decimal(str(val))


@dataclass(frozen=True, slots=True)
class NormativePTKnot:
    """Single `(temp_c, p_max_bar_g)` knot on a normative derating curve."""

    temp_c: Decimal
    p_max_bar_g: Decimal

    def __post_init__(self) -> None:
        object.__setattr__(self, "temp_c", _ensure_decimal(self.temp_c, "temp_c"))
        object.__setattr__(self, "p_max_bar_g", _ensure_decimal(self.p_max_bar_g, "p_max_bar_g"))

    def to_dict(self) -> dict[str, str]:
        return {"temp_c": str(self.temp_c), "p_max_bar_g": str(self.p_max_bar_g)}


@dataclass(frozen=True, slots=True)
class NormativeDeratingCurve:
    """`Stratum-beta` P-T curve (`ASME B16.5`, `EN 1092-1`, `IAPWS-IF97`, polymer thermal curve)."""

    curve_id: str
    standard_code: str
    rating_class_key: str
    material_group_key: str
    interpolation_mode: CurveInterpolationMode
    p_min_bar_g: Decimal
    t_min_c: Decimal
    t_max_c: Decimal
    knots: tuple[NormativePTKnot, ...]
    min_test_to_mawp_divisor: Decimal = Decimal("1.500")
    citation: str = ""

    def __post_init__(self) -> None:
        object.__setattr__(self, "p_min_bar_g", _ensure_decimal(self.p_min_bar_g, "p_min_bar_g"))
        object.__setattr__(self, "t_min_c", _ensure_decimal(self.t_min_c, "t_min_c"))
        object.__setattr__(self, "t_max_c", _ensure_decimal(self.t_max_c, "t_max_c"))
        div = _ensure_decimal(self.min_test_to_mawp_divisor, "min_test_to_mawp_divisor")
        if div <= STRICT_DIVISOR_IDENTITY_FLOOR:
            raise InvalidSafetyDivisorError(
                f"Curve '{self.curve_id}' min_test_to_mawp_divisor={div} must exceed 1.000."
            )
        object.__setattr__(self, "min_test_to_mawp_divisor", div)
        ordered = tuple(sorted(self.knots, key=lambda k: k.temp_c))
        if not ordered:
            raise ValueError(f"NormativeDeratingCurve '{self.curve_id}' requires >= 1 knot.")
        object.__setattr__(self, "knots", ordered)

    def max_pressure_at_temp_bar_g(self, temp_c: Decimal) -> Decimal | None:
        """Evaluates `p_max_bar_g(T)` in exact `Decimal` (`None` when `T` is outside `[t_min_c, t_max_c]`)."""
        t_val = _ensure_decimal(temp_c, "temp_c")
        if t_val < self.t_min_c or t_val > self.t_max_c:
            return None
        if t_val <= self.knots[0].temp_c:
            return self.knots[0].p_max_bar_g.quantize(QUANT_PRESSURE_BAR_G, rounding=ROUND_HALF_UP)
        if t_val >= self.knots[-1].temp_c:
            if self.interpolation_mode is CurveInterpolationMode.STEP_CEILING and t_val > self.knots[-1].temp_c:
                return None
            return self.knots[-1].p_max_bar_g.quantize(QUANT_PRESSURE_BAR_G, rounding=ROUND_HALF_UP)

        for left_k, right_k in zip(self.knots, self.knots[1:]):
            if left_k.temp_c <= t_val <= right_k.temp_c:
                if self.interpolation_mode is CurveInterpolationMode.STEP_CEILING:
                    chosen = left_k.p_max_bar_g if t_val == left_k.temp_c else min(left_k.p_max_bar_g, right_k.p_max_bar_g)
                    return chosen.quantize(QUANT_PRESSURE_BAR_G, rounding=ROUND_HALF_UP)
                span_t = right_k.temp_c - left_k.temp_c
                if span_t == Decimal("0"):
                    return min(left_k.p_max_bar_g, right_k.p_max_bar_g).quantize(
                        QUANT_PRESSURE_BAR_G, rounding=ROUND_HALF_UP
                    )
                ratio = (t_val - left_k.temp_c) / span_t
                interp = left_k.p_max_bar_g + ratio * (right_k.p_max_bar_g - left_k.p_max_bar_g)
                return interp.quantize(QUANT_PRESSURE_BAR_G, rounding=ROUND_HALF_UP)
        return None

    def to_dict(self) -> dict[str, JsonValue]:
        return {
            "curve_id": self.curve_id,
            "standard_code": self.standard_code,
            "rating_class_key": self.rating_class_key,
            "material_group_key": self.material_group_key,
            "interpolation_mode": self.interpolation_mode.value,
            "min_test_to_mawp_divisor": str(self.min_test_to_mawp_divisor),
            "p_min_bar_g": str(self.p_min_bar_g),
            "t_min_c": str(self.t_min_c),
            "t_max_c": str(self.t_max_c),
            "knots": [k.to_dict() for k in self.knots],
            "citation": self.citation,
        }


@dataclass(frozen=True, slots=True)
class PhysicsIrNode:
    """Extracted brochure physics IR node (`unit_sha256`-tagged for 3-way page delta eviction)."""

    ir_node_id: str
    unit_sha256: str
    family_code: str
    scope_tuple_key: str
    service_regime: str
    pressure_basis_kind: PressureBasisKind
    thermal_zone: ThermalZoneKind
    regime_forbidden: bool = False
    p_min_bar_g: Decimal = FULL_VACUUM_FLOOR_BAR_G
    p_bound_bar_g: Decimal | None = None
    overpressure_hydro_bar_g: Decimal | None = None
    t_min_c: Decimal | None = None
    t_max_c: Decimal | None = None
    lifted_z2_t_max_c: Decimal | None = None
    min_sg_at_op_temp: Decimal | None = None
    delegated_curve_id: str | None = None
    anchor_id: str | None = None
    source_page_number: int = 1

    def __post_init__(self) -> None:
        p_min = _ensure_decimal(self.p_min_bar_g, "p_min_bar_g")
        object.__setattr__(self, "p_min_bar_g", p_min)
        if self.p_bound_bar_g is not None:
            p_b = _ensure_decimal(self.p_bound_bar_g, "p_bound_bar_g")
            if (
                self.pressure_basis_kind is PressureBasisKind.ATMOSPHERIC_VENTED_ZERO_GAUGE
                and p_b > ATMOSPHERIC_VENTED_CEILING_BAR_G
            ):
                raise ValueError(
                    f"ATMOSPHERIC_VENTED_ZERO_GAUGE node '{self.ir_node_id}' cannot exceed "
                    f"{ATMOSPHERIC_VENTED_CEILING_BAR_G} bar_g (got {p_b})."
                )
            object.__setattr__(self, "p_bound_bar_g", p_b)
        if self.t_min_c is not None:
            object.__setattr__(self, "t_min_c", _ensure_decimal(self.t_min_c, "t_min_c"))
        if self.t_max_c is not None:
            object.__setattr__(self, "t_max_c", _ensure_decimal(self.t_max_c, "t_max_c"))
        if self.lifted_z2_t_max_c is not None:
            object.__setattr__(self, "lifted_z2_t_max_c", _ensure_decimal(self.lifted_z2_t_max_c, "lifted_z2_t_max_c"))
        if self.min_sg_at_op_temp is not None:
            object.__setattr__(self, "min_sg_at_op_temp", _ensure_decimal(self.min_sg_at_op_temp, "min_sg_at_op_temp"))


@dataclass(frozen=True, slots=True)
class StewardPhysicsOverlay:
    """`SAFETY_APPROVER`-signed divisor or P-T ceiling pin (`008.sql` `PHYSICS_DIVISOR_AND_BOUND_PIN`)."""

    overlay_id: str
    family_code: str
    scope_tuple_key: str
    premise_bbox_sha256: str
    test_to_mawp_divisor: Decimal | None = None
    override_p_max_bar_g: Decimal | None = None
    override_t_max_c: Decimal | None = None
    steward_oid: str = ""
    steward_pin_id: str = ""
    rationale: str = ""

    def __post_init__(self) -> None:
        if self.test_to_mawp_divisor is not None:
            div = _ensure_decimal(self.test_to_mawp_divisor, "test_to_mawp_divisor")
            if div <= STRICT_DIVISOR_IDENTITY_FLOOR:
                raise InvalidSafetyDivisorError(
                    f"Overlay '{self.overlay_id}' test_to_mawp_divisor={div} must strictly exceed 1.000."
                )
            object.__setattr__(self, "test_to_mawp_divisor", div)
        if self.override_p_max_bar_g is not None:
            object.__setattr__(
                self,
                "override_p_max_bar_g",
                _ensure_decimal(self.override_p_max_bar_g, "override_p_max_bar_g"),
            )
        if self.override_t_max_c is not None:
            object.__setattr__(self, "override_t_max_c", _ensure_decimal(self.override_t_max_c, "override_t_max_c"))


@dataclass(frozen=True, slots=True)
class GraphRelationalPhysicsDeltaState:
    """Maintains `unit_sha256`-keyed IR nodes across 3-way page add/modify/remove deltas (`0` ghost nodes)."""

    nodes_by_unit: Mapping[str, tuple[PhysicsIrNode, ...]]

    def apply_three_way_unit_delta(
        self,
        *,
        removed_unit_hashes: Sequence[str],
        upserted_nodes_by_unit: Mapping[str, Sequence[PhysicsIrNode]],
    ) -> GraphRelationalPhysicsDeltaState:
        next_map: dict[str, tuple[PhysicsIrNode, ...]] = {
            u_sha: rows
            for u_sha, rows in self.nodes_by_unit.items()
            if u_sha not in set(removed_unit_hashes)
        }
        for u_sha, new_rows in upserted_nodes_by_unit.items():
            next_map[u_sha] = tuple(new_rows)
        return GraphRelationalPhysicsDeltaState(nodes_by_unit=next_map)

    def active_nodes(self) -> tuple[PhysicsIrNode, ...]:
        out: list[PhysicsIrNode] = []
        for u_sha in sorted(self.nodes_by_unit.keys()):
            out.extend(self.nodes_by_unit[u_sha])
        return tuple(out)


@dataclass(frozen=True, slots=True)
class LoweredStepEnvelopeCell:
    """Lowered `Z1` wetted process P-T envelope cell for `(scope_tuple_key, service_regime)`."""

    scope_tuple_key: str
    service_regime: str
    pressure_basis_kind: PressureBasisKind
    regime_forbidden: bool
    p_min_bar_g: Decimal
    p_max_bar_g: Decimal | None
    t_min_c: Decimal
    t_max_c: Decimal
    min_sg_at_op_temp: Decimal | None = None
    delegated_curve_id: str | None = None
    applied_divisor: Decimal | None = None
    raw_hydrotest_bar_g: Decimal | None = None
    anchor_id: str | None = None

    def to_dict(self) -> dict[str, JsonValue]:
        return {
            "scope_tuple_key": self.scope_tuple_key,
            "service_regime": self.service_regime,
            "pressure_basis_kind": self.pressure_basis_kind.value,
            "regime_forbidden": self.regime_forbidden,
            "p_min_bar_g": str(self.p_min_bar_g),
            "p_max_bar_g": str(self.p_max_bar_g) if self.p_max_bar_g is not None else None,
            "t_min_c": str(self.t_min_c),
            "t_max_c": str(self.t_max_c),
            "min_sg_at_op_temp": str(self.min_sg_at_op_temp) if self.min_sg_at_op_temp is not None else None,
            "delegated_curve_id": self.delegated_curve_id,
            "applied_divisor": str(self.applied_divisor) if self.applied_divisor is not None else None,
            "raw_hydrotest_bar_g": str(self.raw_hydrotest_bar_g) if self.raw_hydrotest_bar_g is not None else None,
            "anchor_id": self.anchor_id,
        }


@dataclass(frozen=True, slots=True)
class LoweredSlotThermalConstraint:
    """Lowered `Z2` neck/electronics or `Z3` ambient thermal constraint."""

    scope_tuple_key: str
    thermal_zone: ThermalZoneKind
    t_min_c: Decimal
    t_max_c: Decimal
    lifted_t_max_c_with_standoff: Decimal | None = None

    def to_dict(self) -> dict[str, JsonValue]:
        return {
            "scope_tuple_key": self.scope_tuple_key,
            "thermal_zone": self.thermal_zone.value,
            "t_min_c": str(self.t_min_c),
            "t_max_c": str(self.t_max_c),
            "lifted_t_max_c_with_standoff": (
                str(self.lifted_t_max_c_with_standoff)
                if self.lifted_t_max_c_with_standoff is not None
                else None
            ),
        }


@dataclass(frozen=True, slots=True)
class CompiledFamilyPTEnvelopeAST:
    """Pointer-free `Leaf C2` P-T & 3-Zone Thermal Envelope AST."""

    family_code: str
    variant_partition_key: str
    step_cells: tuple[LoweredStepEnvelopeCell, ...]
    zone_constraints: tuple[LoweredSlotThermalConstraint, ...]
    referenced_curves: Mapping[str, NormativeDeratingCurve] = field(default_factory=dict)
    modifier_rules: tuple[DeclarativeModifierRule, ...] = ()
    unconverted_hydrotest_scopes: tuple[str, ...] = ()

    @property
    def ast_sha256(self) -> str:
        raw = json.dumps(self.to_dict(), sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(raw).hexdigest()

    def to_dict(self) -> dict[str, JsonValue]:
        return {
            "family_code": self.family_code,
            "variant_partition_key": self.variant_partition_key,
            "step_cells": [c.to_dict() for c in self.step_cells],
            "zone_constraints": [z.to_dict() for z in self.zone_constraints],
            "referenced_curves": {
                k: v.to_dict() for k, v in sorted(self.referenced_curves.items())
            },
            "modifier_rules": [m.to_dict() for m in self.modifier_rules],
            "unconverted_hydrotest_scopes": list(self.unconverted_hydrotest_scopes),
        }


@dataclass(frozen=True, slots=True)
class ProcessDutyEnvelopeDemand:
    """Buyer process & ambient duty point evaluated against `CompiledFamilyPTEnvelopeAST`."""

    scope_tuple_key: str
    service_regime: str
    operating_pressure_bar_g: Decimal | None
    operating_temp_c: Decimal | None
    ambient_temp_c: Decimal | None = None
    operating_sg: Decimal | None = None
    has_neck_standoff_extension: bool = False
    connection_curve_id: str | None = None


@dataclass(frozen=True, slots=True)
class BindingBottleneckBlame:
    """Pinpoint physical or accountability bottleneck explaining why a P-T check vetoed or abstained."""

    blame_code: str
    governing_source: str
    observed_value: str
    allowed_limit: str
    detail: str

    def to_dict(self) -> dict[str, str]:
        return {
            "blame_code": self.blame_code,
            "governing_source": self.governing_source,
            "observed_value": self.observed_value,
            "allowed_limit": self.allowed_limit,
            "detail": self.detail,
        }


@dataclass(frozen=True, slots=True)
class PTEnvelopeEvaluationVerdict:
    """Deterministic P-T & 3-Zone evaluation result."""

    status: EnvelopeVerdictStatus
    effective_p_min_bar_g: Decimal | None
    effective_p_max_bar_g: Decimal | None
    effective_z1_t_max_c: Decimal | None
    effective_z2_t_max_c: Decimal | None
    mandatory_modifiers: tuple[str, ...]
    bottlenecks: tuple[BindingBottleneckBlame, ...]

    def to_dict(self) -> dict[str, JsonValue]:
        return {
            "status": self.status.value,
            "effective_p_min_bar_g": str(self.effective_p_min_bar_g) if self.effective_p_min_bar_g is not None else None,
            "effective_p_max_bar_g": str(self.effective_p_max_bar_g) if self.effective_p_max_bar_g is not None else None,
            "effective_z1_t_max_c": str(self.effective_z1_t_max_c) if self.effective_z1_t_max_c is not None else None,
            "effective_z2_t_max_c": str(self.effective_z2_t_max_c) if self.effective_z2_t_max_c is not None else None,
            "mandatory_modifiers": list(self.mandatory_modifiers),
            "bottlenecks": [b.to_dict() for b in self.bottlenecks],
        }


def lower_physics_ir_to_envelope_ast(
    *,
    family_code: str,
    variant_partition_key: str = "ROOT",
    ir_nodes: Sequence[PhysicsIrNode],
    steward_overlays: Sequence[StewardPhysicsOverlay] = (),
    ratified_curves: Mapping[str, NormativeDeratingCurve] | None = None,
    modifier_rules: Sequence[DeclarativeModifierRule] = (),
    min_test_to_mawp_divisor: Decimal = Decimal("1.500"),
) -> CompiledFamilyPTEnvelopeAST:
    """Lowers brochure IR + `SAFETY_APPROVER` divisor overlays + ratified `T3` curves into `Leaf C2` AST."""
    min_div = _ensure_decimal(min_test_to_mawp_divisor, "min_test_to_mawp_divisor")
    if min_div <= STRICT_DIVISOR_IDENTITY_FLOOR:
        raise InvalidSafetyDivisorError(
            f"min_test_to_mawp_divisor={min_div} must strictly exceed 1.000."
        )

    overlay_by_scope: dict[str, StewardPhysicsOverlay] = {}
    for ov in steward_overlays:
        if ov.family_code.upper() in (family_code.upper(), "*"):
            if ov.test_to_mawp_divisor is not None and ov.test_to_mawp_divisor < min_div:
                raise InvalidSafetyDivisorError(
                    f"Overlay '{ov.overlay_id}' divisor {ov.test_to_mawp_divisor} is below "
                    f"normative minimum {min_div}."
                )
            overlay_by_scope[ov.scope_tuple_key] = ov

    step_cells: list[LoweredStepEnvelopeCell] = []
    zone_constraints: list[LoweredSlotThermalConstraint] = []
    unpinned_scopes: list[str] = []
    ratified_map = ratified_curves or {}
    used_curves: dict[str, NormativeDeratingCurve] = dict(ratified_map)

    for node in ir_nodes:
        if node.thermal_zone in (ThermalZoneKind.Z2_NECK_ELECTRONICS, ThermalZoneKind.Z3_AMBIENT_SURROUNDINGS):
            zone_constraints.append(
                LoweredSlotThermalConstraint(
                    scope_tuple_key=node.scope_tuple_key,
                    thermal_zone=node.thermal_zone,
                    t_min_c=node.t_min_c if node.t_min_c is not None else Decimal("-40.00"),
                    t_max_c=node.t_max_c if node.t_max_c is not None else Decimal("80.00"),
                    lifted_t_max_c_with_standoff=node.lifted_z2_t_max_c,
                )
            )
            continue

        ov = overlay_by_scope.get(node.scope_tuple_key) or overlay_by_scope.get("*")
        eff_t_min = node.t_min_c if node.t_min_c is not None else Decimal("-20.00")
        eff_t_max = node.t_max_c if node.t_max_c is not None else Decimal("200.00")
        if ov is not None and ov.override_t_max_c is not None:
            eff_t_max = ov.override_t_max_c

        eff_p_max: Decimal | None = node.p_bound_bar_g
        applied_div: Decimal | None = None
        raw_hydro: Decimal | None = None

        if node.pressure_basis_kind is PressureBasisKind.HYDROSTATIC_TEST_ONLY:
            raw_hydro = node.p_bound_bar_g
            if ov is not None and ov.override_p_max_bar_g is not None:
                eff_p_max = ov.override_p_max_bar_g.quantize(QUANT_PRESSURE_BAR_G, rounding=ROUND_HALF_UP)
            elif ov is not None and ov.test_to_mawp_divisor is not None and raw_hydro is not None:
                applied_div = ov.test_to_mawp_divisor
                eff_p_max = (raw_hydro / applied_div).quantize(QUANT_PRESSURE_BAR_G, rounding=ROUND_HALF_UP)
            else:
                eff_p_max = None
                if node.scope_tuple_key not in unpinned_scopes:
                    unpinned_scopes.append(node.scope_tuple_key)
        elif ov is not None and ov.override_p_max_bar_g is not None:
            eff_p_max = ov.override_p_max_bar_g.quantize(QUANT_PRESSURE_BAR_G, rounding=ROUND_HALF_UP)

        if node.delegated_curve_id and node.delegated_curve_id in ratified_map:
            used_curves[node.delegated_curve_id] = ratified_map[node.delegated_curve_id]

        step_cells.append(
            LoweredStepEnvelopeCell(
                scope_tuple_key=node.scope_tuple_key,
                service_regime=node.service_regime,
                pressure_basis_kind=node.pressure_basis_kind,
                regime_forbidden=node.regime_forbidden,
                p_min_bar_g=node.p_min_bar_g,
                p_max_bar_g=eff_p_max,
                t_min_c=eff_t_min,
                t_max_c=eff_t_max,
                min_sg_at_op_temp=node.min_sg_at_op_temp,
                delegated_curve_id=node.delegated_curve_id,
                applied_divisor=applied_div,
                raw_hydrotest_bar_g=raw_hydro,
                anchor_id=node.anchor_id,
            )
        )

    return CompiledFamilyPTEnvelopeAST(
        family_code=family_code,
        variant_partition_key=variant_partition_key,
        step_cells=tuple(step_cells),
        zone_constraints=tuple(zone_constraints),
        referenced_curves=used_curves,
        modifier_rules=tuple(modifier_rules),
        unconverted_hydrotest_scopes=tuple(unpinned_scopes),
    )


def evaluate_pt_envelope_admissibility(
    ast: CompiledFamilyPTEnvelopeAST,
    demand: ProcessDutyEnvelopeDemand,
) -> PTEnvelopeEvaluationVerdict:
    """Evaluates `< 0.5 ms` 2-sided `bar_g` & `3`-Zone thermal meet (`Brochure T2` ∩ `Normative Curve T3`)."""
    if demand.operating_pressure_bar_g is None or demand.operating_temp_c is None:
        return PTEnvelopeEvaluationVerdict(
            status=EnvelopeVerdictStatus.ABSTAIN_MISSING_DUTY_OR_UNPINNED_HYDROTEST,
            effective_p_min_bar_g=None,
            effective_p_max_bar_g=None,
            effective_z1_t_max_c=None,
            effective_z2_t_max_c=None,
            mandatory_modifiers=(),
            bottlenecks=(
                BindingBottleneckBlame(
                    blame_code="MISSING_OPERATING_PRESSURE_OR_TEMP_SPECIFY",
                    governing_source=ast.family_code,
                    observed_value="Specify",
                    allowed_limit="Explicit (P, T) required",
                    detail="Operating pressure and temperature are required before certifying P-T safety.",
                ),
            ),
        )

    p_op = _ensure_decimal(demand.operating_pressure_bar_g, "operating_pressure_bar_g")
    t_op = _ensure_decimal(demand.operating_temp_c, "operating_temp_c")
    bottlenecks: list[BindingBottleneckBlame] = []

    matched_cells = [
        c
        for c in ast.step_cells
        if c.scope_tuple_key in (demand.scope_tuple_key, "*")
        and c.service_regime.upper() in (demand.service_regime.upper(), "*")
    ]
    if not matched_cells:
        return PTEnvelopeEvaluationVerdict(
            status=EnvelopeVerdictStatus.ABSTAIN_MISSING_DUTY_OR_UNPINNED_HYDROTEST,
            effective_p_min_bar_g=None,
            effective_p_max_bar_g=None,
            effective_z1_t_max_c=None,
            effective_z2_t_max_c=None,
            mandatory_modifiers=(),
            bottlenecks=(
                BindingBottleneckBlame(
                    blame_code="UNMAPPED_SCOPE_OR_SERVICE_REGIME",
                    governing_source=ast.family_code,
                    observed_value=f"{demand.scope_tuple_key}/{demand.service_regime}",
                    allowed_limit="Compiled scope cell",
                    detail="No lowered P-T envelope cell covers the requested scope and service regime.",
                ),
            ),
        )

    cell = matched_cells[0]
    if cell.regime_forbidden:
        bottlenecks.append(
            BindingBottleneckBlame(
                blame_code="SERVICE_REGIME_FORBIDDEN_ON_CONSTRUCTION",
                governing_source=f"{ast.family_code}:{cell.scope_tuple_key}",
                observed_value=demand.service_regime,
                allowed_limit="FORBIDDEN",
                detail=f"Service regime '{demand.service_regime}' is forbidden on '{cell.scope_tuple_key}'.",
            )
        )

    if cell.pressure_basis_kind is PressureBasisKind.HYDROSTATIC_TEST_ONLY and cell.p_max_bar_g is None:
        return PTEnvelopeEvaluationVerdict(
            status=EnvelopeVerdictStatus.ABSTAIN_MISSING_DUTY_OR_UNPINNED_HYDROTEST,
            effective_p_min_bar_g=cell.p_min_bar_g,
            effective_p_max_bar_g=None,
            effective_z1_t_max_c=cell.t_max_c,
            effective_z2_t_max_c=None,
            mandatory_modifiers=(),
            bottlenecks=(
                BindingBottleneckBlame(
                    blame_code="TEST_PRESSURE_UNCONVERTED_ABSTAIN",
                    governing_source=f"{ast.family_code}:{cell.scope_tuple_key}",
                    observed_value=f"Hydrotest={cell.raw_hydrotest_bar_g} bar_g",
                    allowed_limit="Requires SAFETY_APPROVER test_to_mawp_divisor pin",
                    detail="Brochure prints shop hydrostatic test pressure only; SAFETY_APPROVER divisor pin required.",
                ),
            ),
        )

    eff_p_min = cell.p_min_bar_g
    eff_p_max = cell.p_max_bar_g
    eff_z1_t_min = cell.t_min_c
    eff_z1_t_max = cell.t_max_c

    # Intersect with delegated or connection normative curve (`T3` Stratum-beta)
    curve_id = demand.connection_curve_id or cell.delegated_curve_id
    if curve_id:
        curve = ast.referenced_curves.get(curve_id)
        if curve is None:
            return PTEnvelopeEvaluationVerdict(
                status=EnvelopeVerdictStatus.ABSTAIN_MISSING_DUTY_OR_UNPINNED_HYDROTEST,
                effective_p_min_bar_g=eff_p_min,
                effective_p_max_bar_g=eff_p_max,
                effective_z1_t_max_c=eff_z1_t_max,
                effective_z2_t_max_c=None,
                mandatory_modifiers=(),
                bottlenecks=(
                    BindingBottleneckBlame(
                        blame_code="UNRATIFIED_NORMATIVE_CURVE_ABSTAIN",
                        governing_source=curve_id,
                        observed_value=f"{p_op} bar_g @ {t_op} C",
                        allowed_limit="SAFETY_APPROVER T3 curve ratification required",
                        detail=f"Normative P-T curve '{curve_id}' is not ratified in this build.",
                    ),
                ),
            )
        eff_p_min = max(eff_p_min, curve.p_min_bar_g)
        eff_z1_t_min = max(eff_z1_t_min, curve.t_min_c)
        eff_z1_t_max = min(eff_z1_t_max, curve.t_max_c)
        curve_p_at_t = curve.max_pressure_at_temp_bar_g(t_op)
        if curve_p_at_t is None:
            bottlenecks.append(
                BindingBottleneckBlame(
                    blame_code="OUTSIDE_NORMATIVE_CURVE_TEMP_DOMAIN",
                    governing_source=f"{curve.standard_code}:{curve.rating_class_key}",
                    observed_value=f"{t_op} C",
                    allowed_limit=f"[{curve.t_min_c}, {curve.t_max_c}] C",
                    detail=f"Process temperature is outside normative curve '{curve.curve_id}'.",
                )
            )
        else:
            if eff_p_max is None or curve_p_at_t < eff_p_max:
                eff_p_max = curve_p_at_t

    if p_op < eff_p_min:
        bottlenecks.append(
            BindingBottleneckBlame(
                blame_code="VACUUM_COLLAPSE_BELOW_P_MIN",
                governing_source=f"{ast.family_code}:{cell.scope_tuple_key}",
                observed_value=f"{p_op} bar_g",
                allowed_limit=f">= {eff_p_min} bar_g",
                detail="Operating vacuum/pressure is below the minimum rated vacuum floor.",
            )
        )
    if eff_p_max is not None and p_op > eff_p_max:
        bottlenecks.append(
            BindingBottleneckBlame(
                blame_code="OVERPRESSURE_EXCEEDS_DERATED_MAWP",
                governing_source=curve_id or f"{ast.family_code}:{cell.scope_tuple_key}",
                observed_value=f"{p_op} bar_g",
                allowed_limit=f"<= {eff_p_max} bar_g",
                detail="Operating pressure exceeds the effective derated MAWP ceiling.",
            )
        )
    if t_op < eff_z1_t_min or t_op > eff_z1_t_max:
        bottlenecks.append(
            BindingBottleneckBlame(
                blame_code="Z1_WETTED_PROCESS_TEMP_EXCEEDED",
                governing_source=f"{ast.family_code}:{cell.scope_tuple_key}:Z1",
                observed_value=f"{t_op} C",
                allowed_limit=f"[{eff_z1_t_min}, {eff_z1_t_max}] C",
                detail="Process temperature violates Z1 wetted material/liner ceiling (neck standoffs never cool Z1).",
            )
        )

    if cell.min_sg_at_op_temp is not None and demand.operating_sg is not None:
        sg_obs = _ensure_decimal(demand.operating_sg, "operating_sg")
        if sg_obs < cell.min_sg_at_op_temp:
            bottlenecks.append(
                BindingBottleneckBlame(
                    blame_code="BUOYANCY_SG_BELOW_FLOAT_MINIMUM",
                    governing_source=f"{ast.family_code}:{cell.scope_tuple_key}",
                    observed_value=str(sg_obs),
                    allowed_limit=f">= {cell.min_sg_at_op_temp}",
                    detail="Operating fluid specific gravity is too low to keep the float/displacer buoyant.",
                )
            )

    eff_z2_max: Decimal | None = None
    for zc in ast.zone_constraints:
        if zc.scope_tuple_key not in (demand.scope_tuple_key, "*"):
            continue
        if zc.thermal_zone is ThermalZoneKind.Z2_NECK_ELECTRONICS:
            z2_cap = (
                zc.lifted_t_max_c_with_standoff
                if (demand.has_neck_standoff_extension and zc.lifted_t_max_c_with_standoff is not None)
                else zc.t_max_c
            )
            eff_z2_max = z2_cap if eff_z2_max is None else min(eff_z2_max, z2_cap)
            if t_op > z2_cap:
                bottlenecks.append(
                    BindingBottleneckBlame(
                        blame_code="Z2_NECK_ELECTRONICS_THERMAL_EXCEEDED",
                        governing_source=f"{ast.family_code}:{zc.scope_tuple_key}:Z2",
                        observed_value=f"{t_op} C",
                        allowed_limit=f"<= {z2_cap} C",
                        detail="Process heat exceeds Z2 neck/electronics limit (attach thermal standoff/cooling fin if available).",
                    )
                )
        elif zc.thermal_zone is ThermalZoneKind.Z3_AMBIENT_SURROUNDINGS and demand.ambient_temp_c is not None:
            t_amb = _ensure_decimal(demand.ambient_temp_c, "ambient_temp_c")
            if t_amb < zc.t_min_c or t_amb > zc.t_max_c:
                bottlenecks.append(
                    BindingBottleneckBlame(
                        blame_code="Z3_AMBIENT_ENCLOSURE_TEMP_EXCEEDED",
                        governing_source=f"{ast.family_code}:{zc.scope_tuple_key}:Z3",
                        observed_value=f"{t_amb} C",
                        allowed_limit=f"[{zc.t_min_c}, {zc.t_max_c}] C",
                        detail="Site ambient temperature violates Z3 enclosure rating.",
                    )
                )

    modifiers: list[str] = []
    for m_rule in ast.modifier_rules:
        if m_rule.triggers_for(
            regime_key=demand.service_regime,
            scope_key=demand.scope_tuple_key,
            pressure_bar_g=p_op,
            temp_c=t_op,
        ):
            if demand.scope_tuple_key in m_rule.forbidden_scopes:
                bottlenecks.append(
                    BindingBottleneckBlame(
                        blame_code="MANDATORY_MODIFIER_FORBIDDEN_ON_SCOPE",
                        governing_source=f"{ast.family_code}:{m_rule.rule_id}",
                        observed_value=f"{demand.scope_tuple_key} + {m_rule.modifier_code}",
                        allowed_limit="Incompatible construction",
                        detail=m_rule.rationale
                        or f"Modifier '{m_rule.modifier_code}' is physically forbidden on '{demand.scope_tuple_key}'.",
                    )
                )
            elif m_rule.modifier_code not in modifiers:
                modifiers.append(m_rule.modifier_code)

    if bottlenecks:
        return PTEnvelopeEvaluationVerdict(
            status=EnvelopeVerdictStatus.VETO_OUTSIDE_ENVELOPE,
            effective_p_min_bar_g=eff_p_min,
            effective_p_max_bar_g=eff_p_max,
            effective_z1_t_max_c=eff_z1_t_max,
            effective_z2_t_max_c=eff_z2_max,
            mandatory_modifiers=tuple(modifiers),
            bottlenecks=tuple(bottlenecks),
        )

    final_status = (
        EnvelopeVerdictStatus.ADMISSIBLE_WITH_MANDATORY_MODIFIER
        if modifiers
        else EnvelopeVerdictStatus.ADMISSIBLE_VERIFIED
    )
    return PTEnvelopeEvaluationVerdict(
        status=final_status,
        effective_p_min_bar_g=eff_p_min,
        effective_p_max_bar_g=eff_p_max,
        effective_z1_t_max_c=eff_z1_t_max,
        effective_z2_t_max_c=eff_z2_max,
        mandatory_modifiers=tuple(modifiers),
        bottlenecks=(),
    )

"""Pure Core Hexagon Partner OEM Operating Tuple Matrix & Safety Barrier Evaluator (`Q-SS-03`).

Coordinates (`RULE-03`):
- [Row 5: System of Compliance x Col 1: Pure Python 3.12 `Decimal` Tuple Matrix & Barrier Coupling Engine]
- Is It a Sidecar?: NO (`0` cloud/DB SDKs, `0` IEEE-754 floats, `0` tenant nouns; enforced by `FG-01` & `FG-09`).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from enum import StrEnum
from types import MappingProxyType
from typing import Mapping, Sequence

from src.core.contexts.catalog_stewardship.ontology_and_morphology.semilattice_reducer import SpatialProvenanceRef, canonical_json_sha256

ATMOSPHERIC_VENTED_MAX_BAR_G: Decimal = Decimal("0.050000")
ATMOSPHERIC_VENTED_MIN_BAR_G: Decimal = Decimal("-0.050000")


class OemPressureBasisKind(StrEnum):
    """Typed pressure datum basis for Partner OEM instruments (`Q-SS-03` / `Q-SS-05`)."""

    ATMOSPHERIC_VENTED_ONLY = "ATMOSPHERIC_VENTED_ONLY"
    MAWP_OPERATING = "MAWP_OPERATING"
    HYDROSTATIC_TEST_ONLY = "HYDROSTATIC_TEST_ONLY"
    AMBIENT_OPERATING_UNDERATED = "AMBIENT_OPERATING_UNDERATED"


class BarrierCouplingDisposition(StrEnum):
    """Deontic attachment law for companion barriers/relays (`Q-SS-03`)."""

    MUST_ATTACH = "MUST_ATTACH"
    OPTIONAL_ACCESSORY = "OPTIONAL_ACCESSORY"
    FORBIDDEN_COMBINATION = "FORBIDDEN_COMBINATION"


class AtmosphericPressureCeilingViolationError(ValueError):
    """Raised if an `ATMOSPHERIC_VENTED_ONLY` OEM sensor is assigned a pressurized `bar_g` ceiling."""


@dataclass(frozen=True, slots=True)
class OemBarrierCouplingSpec:
    """Mandatory or optional companion barrier/relay attached to an OEM model row."""

    companion_device_code: str
    companion_display_name: str
    coupling_disposition: BarrierCouplingDisposition
    safety_rationale: str
    trigger_condition_expr: str = "ALWAYS"
    provenance: SpatialProvenanceRef | None = None

    def to_dict(self) -> dict[str, object]:
        return {
            "companion_device_code": self.companion_device_code,
            "companion_display_name": self.companion_display_name,
            "coupling_disposition": self.coupling_disposition.value,
            "safety_rationale": self.safety_rationale,
            "trigger_condition_expr": self.trigger_condition_expr,
            "provenance": self.provenance.to_dict() if self.provenance is not None else None,
        }


@dataclass(frozen=True, slots=True)
class CompiledOemOperatingTuple:
    """Single compiled Partner OEM operating row (`Tier C3` — `Q-SS-03`)."""

    oem_row_id: str
    family_code: str
    variant_partition_key: str
    oem_brand_name: str
    oem_model_code: str
    instrument_principle: str
    pressure_basis_kind: OemPressureBasisKind
    p_min_bar_g: Decimal
    p_max_bar_g: Decimal
    t_min_c: Decimal
    t_max_c: Decimal
    sg_min: Decimal | None = None
    sg_max: Decimal | None = None
    ingress_protection: str | None = None
    ex_temperature_class: str | None = None
    tuple_attributes: Mapping[str, object] = field(default_factory=lambda: MappingProxyType({}))
    barrier_couplings: tuple[OemBarrierCouplingSpec, ...] = ()
    provenance: SpatialProvenanceRef | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "tuple_attributes", MappingProxyType(dict(self.tuple_attributes)))
        validate_oem_tuple_invariants(self)

    @property
    def row_sha256(self) -> str:
        return canonical_json_sha256(self.to_dict(include_hash=False))

    def to_dict(self, *, include_hash: bool = True) -> dict[str, object]:
        payload: dict[str, object] = {
            "oem_row_id": self.oem_row_id,
            "family_code": self.family_code,
            "variant_partition_key": self.variant_partition_key,
            "oem_brand_name": self.oem_brand_name,
            "oem_model_code": self.oem_model_code,
            "instrument_principle": self.instrument_principle,
            "pressure_basis_kind": self.pressure_basis_kind.value,
            "p_min_bar_g": str(self.p_min_bar_g),
            "p_max_bar_g": str(self.p_max_bar_g),
            "t_min_c": str(self.t_min_c),
            "t_max_c": str(self.t_max_c),
            "sg_min": str(self.sg_min) if self.sg_min is not None else None,
            "sg_max": str(self.sg_max) if self.sg_max is not None else None,
            "ingress_protection": self.ingress_protection,
            "ex_temperature_class": self.ex_temperature_class,
            "tuple_attributes": dict(self.tuple_attributes),
            "barrier_couplings": [b.to_dict() for b in self.barrier_couplings],
            "provenance": self.provenance.to_dict() if self.provenance is not None else None,
        }
        if include_hash:
            payload["row_sha256"] = canonical_json_sha256(payload)
        return payload


def validate_oem_tuple_invariants(row: CompiledOemOperatingTuple) -> None:
    """Enforces `Q-SS-03` exact `Decimal` physical invariants (`0 bar_g` atmospheric guard)."""
    for dec_val in (row.p_min_bar_g, row.p_max_bar_g, row.t_min_c, row.t_max_c, row.sg_min, row.sg_max):
        if dec_val is not None and not dec_val.is_finite():
            raise ValueError(f"OEM row '{row.oem_model_code}' contains non-finite Decimal '{dec_val}'.")
    if row.p_max_bar_g < row.p_min_bar_g:
        raise ValueError(
            f"OEM row '{row.oem_model_code}' has p_max_bar_g ({row.p_max_bar_g}) < p_min_bar_g ({row.p_min_bar_g})."
        )
    if row.t_max_c < row.t_min_c:
        raise ValueError(
            f"OEM row '{row.oem_model_code}' has t_max_c ({row.t_max_c}) < t_min_c ({row.t_min_c})."
        )
    if row.sg_min is not None and row.sg_min <= Decimal(0):
        raise ValueError(f"OEM row '{row.oem_model_code}' sg_min must be > 0, got {row.sg_min}.")
    if row.sg_max is not None and (row.sg_min is None or row.sg_max < row.sg_min):
        raise ValueError(f"OEM row '{row.oem_model_code}' sg_max ({row.sg_max}) < sg_min ({row.sg_min}).")
    if row.pressure_basis_kind is OemPressureBasisKind.ATMOSPHERIC_VENTED_ONLY and (
        row.p_max_bar_g > ATMOSPHERIC_VENTED_MAX_BAR_G or row.p_min_bar_g < ATMOSPHERIC_VENTED_MIN_BAR_G
    ):
        raise AtmosphericPressureCeilingViolationError(
            f"ATMOSPHERIC_ZERO_BAR_VIOLATION: OEM model '{row.oem_model_code}' is ATMOSPHERIC_VENTED_ONLY "
            f"but attempted to compile pressure bounds [{row.p_min_bar_g}, {row.p_max_bar_g}] bar_g."
        )


@dataclass(frozen=True, slots=True)
class OemCandidateRejection:
    """Actionable physical blame when a Partner OEM row is inadmissible for a vessel duty point."""

    oem_model_code: str
    blame_codes: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class AdmissibleOemTupleMatch:
    """Admissible OEM row paired with all mandatory `MUST_ATTACH` barrier/relay companions."""

    tuple_row: CompiledOemOperatingTuple
    mandatory_companions: tuple[OemBarrierCouplingSpec, ...]


@dataclass(frozen=True, slots=True)
class OemMatrixEvaluationResult:
    """Result of evaluating a Partner OEM tuple matrix against a process duty point."""

    admissible_matches: tuple[AdmissibleOemTupleMatch, ...]
    rejected_candidates: tuple[OemCandidateRejection, ...]


def evaluate_oem_tuple_matrix(
    rows: Sequence[CompiledOemOperatingTuple],
    *,
    demand_pressure_bar_g: Decimal,
    demand_temp_c: Decimal,
    demand_sg: Decimal | None = None,
    hazardous_area_required: bool = False,
) -> OemMatrixEvaluationResult:
    """Evaluates compiled OEM tuple rows against `(P, T, SG, HazardousArea)` in exact `Decimal`."""
    for req_dec in (demand_pressure_bar_g, demand_temp_c, demand_sg):
        if req_dec is not None and not req_dec.is_finite():
            raise ValueError(f"Non-finite duty-point Decimal '{req_dec}' rejected.")
    admissible: list[AdmissibleOemTupleMatch] = []
    rejected: list[OemCandidateRejection] = []

    for row in rows:
        blames: list[str] = []
        if row.pressure_basis_kind is OemPressureBasisKind.HYDROSTATIC_TEST_ONLY:
            blames.append("TEST_PRESSURE_UNCONVERTED_ABSTAIN")
        if demand_pressure_bar_g > row.p_max_bar_g or demand_pressure_bar_g < row.p_min_bar_g:
            code = (
                "ATMOSPHERIC_VENTED_PRESSURE_VETO"
                if row.pressure_basis_kind is OemPressureBasisKind.ATMOSPHERIC_VENTED_ONLY
                else "PRESSURE_ENVELOPE_EXCEEDED"
            )
            blames.append(code)
        if demand_temp_c > row.t_max_c or demand_temp_c < row.t_min_c:
            blames.append("TEMPERATURE_ENVELOPE_EXCEEDED")
        if demand_sg is not None:
            if row.sg_min is not None and demand_sg < row.sg_min:
                blames.append("SPECIFIC_GRAVITY_BELOW_MIN")
            if row.sg_max is not None and demand_sg > row.sg_max:
                blames.append("SPECIFIC_GRAVITY_ABOVE_MAX")
        if hazardous_area_required and not row.ex_temperature_class:
            blames.append("HAZARDOUS_AREA_UNRATED")

        if blames:
            rejected.append(
                OemCandidateRejection(
                    oem_model_code=row.oem_model_code,
                    blame_codes=tuple(blames),
                )
            )
            continue

        must_attach = tuple(
            b
            for b in row.barrier_couplings
            if b.coupling_disposition is BarrierCouplingDisposition.MUST_ATTACH
            and (
                b.trigger_condition_expr == "ALWAYS"
                or (
                    b.trigger_condition_expr in ("HAZARDOUS_AREA", "hazardous_area_required == True")
                    and hazardous_area_required
                )
            )
        )
        admissible.append(
            AdmissibleOemTupleMatch(
                tuple_row=row,
                mandatory_companions=must_attach,
            )
        )

    return OemMatrixEvaluationResult(
        admissible_matches=tuple(admissible),
        rejected_candidates=tuple(rejected),
    )

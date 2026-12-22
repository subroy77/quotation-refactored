r"""Pure Ring-2 Symbolic Standards Validator, CSV/TSV Parser & Non-Weakening Safety Prover (`FR-07`).

Coordinates (`RULE-03`):
- [Row 2: System of Intelligence + Row 5: System of Compliance x Col 1: Pure In-Engine Ring 2 Symbolic Kernel]
- Is It a Sidecar?: NO (`0` external SDKs, `0` I/O imports, `0` binary floats, `0` instance-pack nouns).

Enforces:
1. Representation-invariant exact `Decimal` parsing rejecting booleans, binary floats, NaN/Inf, and out-of-domain values.
2. Flange geometry soundness (`bolt_count >= 4`, `flange_od_mm > pcd_mm > bolt_hole_dia_mm > 0`, `flange_thickness_mm > 0`).
3. Monotone thermal derating ($\forall T_2 > T_1: P_{\max}(T_2) \le P_{\max}(T_1)$) and `min_test_to_mawp_divisor >= 1.500`.
4. Fluid buoyancy specific-gravity domain bounds (`0.05 <= min_sg <= 15.0`) and valid epistemic regimes (`F1/F2/F3`).
5. Non-Weakening Safety Guard flagging any relaxation of an existing `INCOMPATIBLE_VETO` band or upward shift in $P_{\max}(T)$.
6. Mandatory primary standard `bibliographic_citation` and deterministic zero-LLM CSV/TSV table parsing.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
import csv
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from enum import StrEnum
import hashlib
import io
import json
import re
from types import MappingProxyType

from src.core.contexts.catalog_stewardship.safety_engineering.connection_clearance_evaluator import (
    FlangeFacingOrThreadForm,
)
from src.core.contexts.catalog_stewardship.safety_engineering.corrosion_evaluator import (
    CorrosionAuthorityTier,
    CorrosionVerdictState,
)
from src.core.contexts.catalog_stewardship.safety_engineering.fluid_humility_evaluator import (
    FluidEpistemicRegimeKind,
)
from src.core.contexts.catalog_stewardship.safety_engineering.pt_envelope_evaluator import (
    CurveInterpolationMode,
    NormativeDeratingCurve,
    NormativePTKnot,
)
from src.core.shared_kernel.primitives import JsonObject, JsonValue, is_binary_float_value

NORMATIVE_PHYSICS_INVARIANT_VIOLATION_CODE: str = "NORMATIVE_PHYSICS_INVARIANT_VIOLATION"

MIN_ALLOWED_FLUID_SG: Decimal = Decimal("0.05")
MAX_ALLOWED_FLUID_SG: Decimal = Decimal("15.0")
MIN_ALLOWED_HYDROTEST_DIVISOR: Decimal = Decimal("1.500")
MIN_FLANGE_BOLT_COUNT: int = 4
ZERO_DEC: Decimal = Decimal("0")
HUNDRED_DEC: Decimal = Decimal("100")

_SEMVER_RE = re.compile(r"\A(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\Z", re.ASCII)
_FORBIDDEN_XSS_SUBSTRINGS: tuple[str, ...] = ("<script", "</script", "javascript:", "onerror=", "onload=")


class NormativeTableSectionKind(StrEnum):
    """Tabular standard section kinds supported by the zero-LLM CSV/TSV paste parser."""

    FLANGE_DRILLINGS = "FLANGE_DRILLINGS"
    PT_CURVES = "PT_CURVES"
    FLUID_PROFILES = "FLUID_PROFILES"
    ISOCORROSION_BANDS = "ISOCORROSION_BANDS"
    MATERIAL_NODES = "MATERIAL_NODES"


class NormativePhysicsInvariantViolationError(ValueError):
    """Typed domain invariant failure mapped to `HTTP 422 NORMATIVE_PHYSICS_INVARIANT_VIOLATION` (`RT-FR07-2`)."""

    def __init__(self, detail: str, *, violations: Sequence[str] = ()) -> None:
        self.error_code = NORMATIVE_PHYSICS_INVARIANT_VIOLATION_CODE
        self.detail = detail
        self.violations: tuple[str, ...] = tuple(violations) if violations else (detail,)
        super().__init__(f"{self.error_code}: {detail}")


@dataclass(frozen=True, slots=True)
class NormativeSymbolicProofReceipt:
    """Immutable proof receipt persisted into `071.sql` `supply_normative_pack_drafts.symbolic_proof_receipt_json`."""

    verified: bool
    vertical_slug: str
    base_pack_semver: str
    target_pack_semver: str
    bibliographic_citation: str
    proven_flange_count: int
    proven_pt_curve_count: int
    proven_fluid_count: int
    proven_material_node_count: int
    proven_corrosion_band_count: int
    proven_synonym_count: int
    has_safety_relaxation_warning: bool
    safety_relaxation_warnings: tuple[str, ...]
    normalized_flange_drillings: tuple[JsonObject, ...]
    normalized_pt_curves: tuple[JsonObject, ...]
    normalized_fluid_profiles: tuple[JsonObject, ...]
    normalized_materials_and_corrosion: JsonObject
    proof_digest_sha256: str

    def to_receipt_json(self) -> JsonObject:
        return {
            "verified": self.verified,
            "passed": self.verified,
            "violation_codes": [],
            "violation_details": [],
            "vertical_slug": self.vertical_slug,
            "base_pack_semver": self.base_pack_semver,
            "target_pack_semver": self.target_pack_semver,
            "bibliographic_citation": self.bibliographic_citation,
            "proven_flange_count": self.proven_flange_count,
            "proven_pt_curve_count": self.proven_pt_curve_count,
            "proven_fluid_count": self.proven_fluid_count,
            "proven_material_node_count": self.proven_material_node_count,
            "proven_corrosion_band_count": self.proven_corrosion_band_count,
            "proven_synonym_count": self.proven_synonym_count,
            "added_flange_count": self.proven_flange_count,
            "added_pt_curve_count": self.proven_pt_curve_count,
            "added_fluid_count": self.proven_fluid_count,
            "added_material_or_corrosion_count": self.proven_material_node_count + self.proven_corrosion_band_count,
            "has_safety_relaxation_warning": self.has_safety_relaxation_warning,
            "safety_relaxation_warnings": list(self.safety_relaxation_warnings),
            "relaxation_warnings": list(self.safety_relaxation_warnings),
            "proof_digest_sha256": self.proof_digest_sha256,
        }


def parse_exact_decimal(raw_val: object, *, field_name: str) -> Decimal:
    """Coerces exact `Decimal | int | str` while rejecting booleans, binary floats, and NaN/Inf (`INV-EP-06B`)."""
    if raw_val is None or isinstance(raw_val, bool) or is_binary_float_value(raw_val):
        raise NormativePhysicsInvariantViolationError(
            f"Field '{field_name}' requires an exact Decimal string or integer, got {type(raw_val).__name__}."
        )
    if isinstance(raw_val, Decimal):
        dec = raw_val
    elif isinstance(raw_val, int):
        dec = Decimal(raw_val)
    elif isinstance(raw_val, str):
        text = raw_val.strip()
        if not text:
            raise NormativePhysicsInvariantViolationError(f"Field '{field_name}' cannot be blank.")
        try:
            dec = Decimal(text)
        except InvalidOperation as exc:
            raise NormativePhysicsInvariantViolationError(
                f"Field '{field_name}' has invalid decimal representation {raw_val!r}."
            ) from exc
    else:
        raise NormativePhysicsInvariantViolationError(
            f"Field '{field_name}' has unsupported numeric type {type(raw_val).__name__}."
        )
    if not dec.is_finite():
        raise NormativePhysicsInvariantViolationError(
            f"Field '{field_name}' must be finite (NaN/Infinity forbidden)."
        )
    return dec


def parse_strict_int(raw_val: object, *, field_name: str) -> int:
    """Coerces exact integer while rejecting booleans, binary floats, and fractional decimals."""
    if raw_val is None or isinstance(raw_val, bool) or is_binary_float_value(raw_val):
        raise NormativePhysicsInvariantViolationError(
            f"Field '{field_name}' requires an exact integer, got {type(raw_val).__name__}."
        )
    if isinstance(raw_val, int):
        return raw_val
    if isinstance(raw_val, Decimal):
        if not raw_val.is_finite() or raw_val != raw_val.to_integral_value():
            raise NormativePhysicsInvariantViolationError(
                f"Field '{field_name}' must be an exact integer, got {raw_val!r}."
            )
        return int(raw_val)
    if isinstance(raw_val, str):
        text = raw_val.strip()
        if not re.fullmatch(r"-?[0-9]+", text):
            raise NormativePhysicsInvariantViolationError(
                f"Field '{field_name}' must be an integer string, got {raw_val!r}."
            )
        return int(text)
    raise NormativePhysicsInvariantViolationError(
        f"Field '{field_name}' has unsupported integer type {type(raw_val).__name__}."
    )


def _require_non_empty_citation(raw_citation: object, *, field_name: str = "bibliographic_citation") -> str:
    if not isinstance(raw_citation, str):
        raise NormativePhysicsInvariantViolationError(f"Mandatory '{field_name}' must be a string.")
    cleaned = raw_citation.strip()
    if len(cleaned) < 3 or len(cleaned) > 1024:
        raise NormativePhysicsInvariantViolationError(
            f"Mandatory '{field_name}' must be between 3 and 1024 characters."
        )
    low = cleaned.lower()
    if "<" in low or ">" in low or any(tok in low for tok in _FORBIDDEN_XSS_SUBSTRINGS):
        raise NormativePhysicsInvariantViolationError(
            f"Field '{field_name}' contains forbidden HTML/script tokens."
        )
    return cleaned


def _parse_semver_tuple(semver: str, *, field_name: str) -> tuple[int, int, int]:
    cleaned = (semver or "").strip()
    m = _SEMVER_RE.fullmatch(cleaned)
    if m is None:
        raise NormativePhysicsInvariantViolationError(
            f"Invalid semantic version '{semver}' for '{field_name}' (expected MAJOR.MINOR.PATCH)."
        )
    return (int(m.group(1)), int(m.group(2)), int(m.group(3)))


def assert_semver_strictly_advances(base_pack_semver: str, target_pack_semver: str) -> None:
    """Proves `target_pack_semver > base_pack_semver` in lexicographical `(major, minor, patch)` order."""
    base_t = _parse_semver_tuple(base_pack_semver, field_name="base_pack_semver")
    target_t = _parse_semver_tuple(target_pack_semver, field_name="target_pack_semver")
    if target_t <= base_t:
        raise NormativePhysicsInvariantViolationError(
            f"target_pack_semver '{target_pack_semver}' must strictly exceed base_pack_semver '{base_pack_semver}'."
        )


def _prove_flange_rows(
    rows: Sequence[Mapping[str, object]],
    *,
    default_citation: str,
) -> tuple[JsonObject, ...]:
    out: list[JsonObject] = []
    for idx, row in enumerate(rows):
        prefix = f"flange_drillings[{idx}]"
        norm_std = str(row.get("norm_standard") or row.get("standard_code") or "").strip().upper()
        if not norm_std:
            raise NormativePhysicsInvariantViolationError(f"{prefix}.norm_standard is required.")
        nominal_dn = parse_strict_int(row.get("nominal_dn"), field_name=f"{prefix}.nominal_dn")
        if nominal_dn <= 0:
            raise NormativePhysicsInvariantViolationError(f"{prefix}.nominal_dn must be > 0, got {nominal_dn}.")
        nps_label = str(row.get("nps_label") or row.get("nominal_label") or f"DN{nominal_dn}").strip()
        rating_code = str(row.get("rating_or_table_code") or row.get("rating_class") or "").strip().upper()
        if not rating_code:
            raise NormativePhysicsInvariantViolationError(f"{prefix}.rating_or_table_code is required.")
        facing_raw = str(row.get("default_facing") or row.get("facing") or "RF").strip().upper()
        if facing_raw not in FlangeFacingOrThreadForm._value2member_map_:
            raise NormativePhysicsInvariantViolationError(
                f"{prefix}.default_facing '{facing_raw}' is not a valid FlangeFacingOrThreadForm."
            )
        od_mm = parse_exact_decimal(row.get("flange_od_mm"), field_name=f"{prefix}.flange_od_mm")
        pcd_mm = parse_exact_decimal(row.get("pcd_mm"), field_name=f"{prefix}.pcd_mm")
        bolt_count = parse_strict_int(row.get("bolt_count"), field_name=f"{prefix}.bolt_count")
        hole_mm = parse_exact_decimal(row.get("bolt_hole_dia_mm"), field_name=f"{prefix}.bolt_hole_dia_mm")
        thick_mm = parse_exact_decimal(row.get("flange_thickness_mm"), field_name=f"{prefix}.flange_thickness_mm")
        rf_mm = (
            parse_exact_decimal(row.get("raised_face_height_mm"), field_name=f"{prefix}.raised_face_height_mm")
            if row.get("raised_face_height_mm") is not None and str(row.get("raised_face_height_mm")).strip() != ""
            else Decimal("2.00")
        )
        if bolt_count < MIN_FLANGE_BOLT_COUNT:
            raise NormativePhysicsInvariantViolationError(
                f"{prefix}.bolt_count={bolt_count} violates bolt_count >= {MIN_FLANGE_BOLT_COUNT}."
            )
        if not (od_mm > pcd_mm > hole_mm > ZERO_DEC):
            raise NormativePhysicsInvariantViolationError(
                f"{prefix} violates strict concentric flange geometry "
                f"(flange_od_mm={od_mm} > pcd_mm={pcd_mm} > bolt_hole_dia_mm={hole_mm} > 0)."
            )
        if thick_mm <= ZERO_DEC:
            raise NormativePhysicsInvariantViolationError(
                f"{prefix}.flange_thickness_mm={thick_mm} must be > 0."
            )
        if rf_mm < ZERO_DEC:
            raise NormativePhysicsInvariantViolationError(
                f"{prefix}.raised_face_height_mm={rf_mm} must be >= 0."
            )
        rtj_raw = row.get("rtj_ring_number")
        rtj_str = str(rtj_raw).strip().upper() if rtj_raw is not None and str(rtj_raw).strip() else None
        row_cit = _require_non_empty_citation(
            row.get("citation") or row.get("bibliographic_citation") or default_citation,
            field_name=f"{prefix}.citation",
        )
        out.append(
            {
                "norm_standard": norm_std,
                "nominal_dn": nominal_dn,
                "nps_label": nps_label,
                "rating_or_table_code": rating_code,
                "default_facing": facing_raw,
                "flange_od_mm": str(od_mm),
                "pcd_mm": str(pcd_mm),
                "bolt_count": bolt_count,
                "bolt_hole_dia_mm": str(hole_mm),
                "flange_thickness_mm": str(thick_mm),
                "raised_face_height_mm": str(rf_mm),
                "rtj_ring_number": rtj_str,
                "citation": row_cit,
            }
        )
    return tuple(out)


def _hydrate_base_pt_curves(base_safety_doc: Mapping[str, object] | None) -> Mapping[str, NormativeDeratingCurve]:
    if base_safety_doc is None:
        return MappingProxyType({})
    raw_curves = base_safety_doc.get("pt_curves")
    if not isinstance(raw_curves, Mapping):
        return MappingProxyType({})
    curves: dict[str, NormativeDeratingCurve] = {}
    for cid, cobj in raw_curves.items():
        if not isinstance(cobj, Mapping):
            continue
        raw_knots = cobj.get("knots")
        if not isinstance(raw_knots, Sequence):
            continue
        knots = tuple(
            NormativePTKnot(
                temp_c=Decimal(str(k["temp_c"])),
                p_max_bar_g=Decimal(str(k["p_max_bar_g"])),
            )
            for k in raw_knots
            if isinstance(k, Mapping) and "temp_c" in k and "p_max_bar_g" in k
        )
        if not knots:
            continue
        curves[str(cid)] = NormativeDeratingCurve(
            curve_id=str(cobj.get("curve_id") or cid),
            standard_code=str(cobj.get("standard_code") or ""),
            rating_class_key=str(cobj.get("rating_class_key") or ""),
            material_group_key=str(cobj.get("material_group_key") or ""),
            interpolation_mode=CurveInterpolationMode(str(cobj.get("interpolation_mode") or "PIECEWISE_LINEAR")),
            p_min_bar_g=Decimal(str(cobj.get("p_min_bar_g", "-1.013250"))),
            t_min_c=Decimal(str(cobj.get("t_min_c", "0"))),
            t_max_c=Decimal(str(cobj.get("t_max_c", "100"))),
            knots=knots,
            min_test_to_mawp_divisor=Decimal(str(cobj.get("min_test_to_mawp_divisor", "1.500"))),
            citation=str(cobj.get("citation") or ""),
        )
    return MappingProxyType(curves)


def _prove_pt_curves(
    curves: Sequence[Mapping[str, object]],
    *,
    default_citation: str,
    base_curves: Mapping[str, NormativeDeratingCurve],
    relaxation_warnings: list[str],
) -> tuple[JsonObject, ...]:
    out: list[JsonObject] = []
    for idx, cdict in enumerate(curves):
        prefix = f"pt_curves[{idx}]"
        std_code = str(cdict.get("standard_code") or "").strip().upper()
        rating_key = str(cdict.get("rating_class_key") or cdict.get("rating_class") or "").strip().upper()
        mat_group = str(cdict.get("material_group_key") or cdict.get("material_group") or "").strip().upper()
        curve_id = str(cdict.get("curve_id") or "").strip().upper()
        if not curve_id and std_code and rating_key and mat_group:
            curve_id = re.sub(r"[^A-Z0-9_]+", "_", f"{std_code}_{mat_group}_{rating_key}").strip("_")
        if not curve_id:
            raise NormativePhysicsInvariantViolationError(f"{prefix}.curve_id is required.")
        if not (std_code and rating_key and mat_group):
            raise NormativePhysicsInvariantViolationError(
                f"{prefix} requires non-empty standard_code, rating_class_key, and material_group_key."
            )
        interp_raw = str(cdict.get("interpolation_mode") or "PIECEWISE_LINEAR").strip().upper()
        if interp_raw not in CurveInterpolationMode._value2member_map_:
            raise NormativePhysicsInvariantViolationError(
                f"{prefix}.interpolation_mode '{interp_raw}' is invalid."
            )
        raw_div = (
            cdict.get("min_test_to_mawp_divisor")
            if cdict.get("min_test_to_mawp_divisor") is not None
            else cdict.get("min_hydrotest_divisor", "1.500")
        )
        divisor = parse_exact_decimal(
            raw_div,
            field_name=f"{prefix}.min_test_to_mawp_divisor",
        )
        if divisor < MIN_ALLOWED_HYDROTEST_DIVISOR:
            raise NormativePhysicsInvariantViolationError(
                f"{prefix}.min_test_to_mawp_divisor={divisor} violates minimum {MIN_ALLOWED_HYDROTEST_DIVISOR}."
            )
        p_min = parse_exact_decimal(
            cdict.get("p_min_bar_g", "-1.013250"),
            field_name=f"{prefix}.p_min_bar_g",
        )
        raw_knots = cdict.get("knots")
        if not isinstance(raw_knots, Sequence) or isinstance(raw_knots, (str, bytes)) or len(raw_knots) < 2:
            raise NormativePhysicsInvariantViolationError(
                f"{prefix}.knots must contain at least 2 (temp_c, p_max_bar_g) knots."
            )

        parsed_knots: list[tuple[Decimal, Decimal]] = []
        seen_temps: set[Decimal] = set()
        for k_idx, k_raw in enumerate(raw_knots):
            if not isinstance(k_raw, Mapping):
                raise NormativePhysicsInvariantViolationError(f"{prefix}.knots[{k_idx}] must be an object.")
            kt = parse_exact_decimal(k_raw.get("temp_c"), field_name=f"{prefix}.knots[{k_idx}].temp_c")
            raw_kp = k_raw.get("p_max_bar_g") if k_raw.get("p_max_bar_g") is not None else k_raw.get("max_pressure_bar")
            kp = parse_exact_decimal(raw_kp, field_name=f"{prefix}.knots[{k_idx}].p_max_bar_g")
            if kp <= ZERO_DEC:
                raise NormativePhysicsInvariantViolationError(
                    f"{prefix}.knots[{k_idx}].p_max_bar_g={kp} must be > 0."
                )
            if kt in seen_temps:
                raise NormativePhysicsInvariantViolationError(
                    f"{prefix}.knots contains duplicate temp_c={kt}."
                )
            seen_temps.add(kt)
            parsed_knots.append((kt, kp))

        ordered_knots = sorted(parsed_knots, key=lambda pair: pair[0])
        for (t1, p1), (t2, p2) in zip(ordered_knots, ordered_knots[1:]):
            if p2 > p1:
                raise NormativePhysicsInvariantViolationError(
                    f"Curve '{curve_id}' violates monotone thermal derating: "
                    f"P_max({t2} C)={p2} bar_g > P_max({t1} C)={p1} bar_g."
                )

        t_min = (
            parse_exact_decimal(cdict.get("t_min_c"), field_name=f"{prefix}.t_min_c")
            if cdict.get("t_min_c") is not None
            else ordered_knots[0][0]
        )
        t_max = (
            parse_exact_decimal(cdict.get("t_max_c"), field_name=f"{prefix}.t_max_c")
            if cdict.get("t_max_c") is not None
            else ordered_knots[-1][0]
        )
        if t_max <= t_min:
            raise NormativePhysicsInvariantViolationError(
                f"{prefix} t_max_c={t_max} must strictly exceed t_min_c={t_min}."
            )

        curve_cit = _require_non_empty_citation(
            cdict.get("citation") or cdict.get("bibliographic_citation") or default_citation,
            field_name=f"{prefix}.citation",
        )

        # Non-Weakening Safety Guard against existing curve
        prior = base_curves.get(curve_id)
        if prior is not None:
            if t_max > prior.t_max_c or t_min < prior.t_min_c:
                relaxation_warnings.append(
                    f"PT_CURVE_TEMPERATURE_RANGE_WIDENED:{curve_id}:[{prior.t_min_c},{prior.t_max_c}]->[{t_min},{t_max}]"
                )
            for kt, kp in ordered_knots:
                prior_p = prior.max_pressure_at_temp_bar_g(kt)
                if prior_p is not None and kp > prior_p:
                    relaxation_warnings.append(
                        f"PT_CURVE_PRESSURE_RAISED:{curve_id}@{kt}C:{prior_p}->{kp}"
                    )

        out.append(
            {
                "curve_id": curve_id,
                "standard_code": std_code,
                "rating_class_key": rating_key,
                "material_group_key": mat_group,
                "interpolation_mode": interp_raw,
                "min_test_to_mawp_divisor": str(divisor),
                "p_min_bar_g": str(p_min),
                "t_min_c": str(t_min),
                "t_max_c": str(t_max),
                "knots": [{"temp_c": str(kt), "p_max_bar_g": str(kp)} for kt, kp in ordered_knots],
                "citation": curve_cit,
            }
        )
    return tuple(out)


def _prove_fluid_profiles(
    profiles: Sequence[Mapping[str, object]],
    *,
    default_citation: str,
    base_fluid_doc: Mapping[str, object] | None,
    relaxation_warnings: list[str],
) -> tuple[JsonObject, ...]:
    prior_min_sg_by_key: dict[str, Decimal] = {}
    if base_fluid_doc is not None:
        raw_p = base_fluid_doc.get("fluid_epistemic_profiles")
        if isinstance(raw_p, Sequence) and not isinstance(raw_p, (str, bytes)):
            for item in raw_p:
                if isinstance(item, Mapping) and item.get("min_sg_across_plausible_box") is not None:
                     prior_min_sg_by_key[str(item.get("fluid_key") or "").strip().upper()] = Decimal(
                        str(item["min_sg_across_plausible_box"])
                    )

    out: list[JsonObject] = []
    for idx, prof in enumerate(profiles):
        prefix = f"fluid_profiles[{idx}]"
        fkey = str(prof.get("fluid_key") or "").strip().upper()
        if not fkey:
            raise NormativePhysicsInvariantViolationError(f"{prefix}.fluid_key is required.")
        _ui_regime_aliases = {
            "F1_PURE_KNOWN": FluidEpistemicRegimeKind.F1_UTILITY_CONC_FREE.value,
            "F2_CONCENTRATION_BOX": FluidEpistemicRegimeKind.F2_SPECIES_PARTIAL_BOX.value,
            "F3_OPEN_HUMILITY": FluidEpistemicRegimeKind.F3_MIXTURE_OR_UNLISTED_FOG.value,
        }
        raw_reg_in = str(prof.get("epistemic_regime") or "F1_UTILITY_CONC_FREE").strip().upper()
        reg_raw = _ui_regime_aliases.get(raw_reg_in, raw_reg_in)
        if reg_raw not in FluidEpistemicRegimeKind._value2member_map_:
            raise NormativePhysicsInvariantViolationError(
                f"{prefix}.epistemic_regime '{reg_raw}' is invalid."
            )
        sp_raw = prof.get("species_id")
        sp_id = str(sp_raw).strip().upper() if sp_raw is not None and str(sp_raw).strip() else None

        raw_aliases = prof.get("lexical_aliases") if prof.get("lexical_aliases") is not None else prof.get("aliases")
        if isinstance(raw_aliases, str):
            aliases = [a.strip().upper() for a in raw_aliases.split("|") if a.strip()]
        elif isinstance(raw_aliases, Sequence):
            aliases = [str(a).strip().upper() for a in raw_aliases if str(a).strip()]
        else:
            aliases = [fkey]
        if not aliases:
            aliases = [fkey]

        amb_raw = (
            prof.get("allows_ambient_temp_default")
            if prof.get("allows_ambient_temp_default") is not None
            else prof.get("allows_ambient_default", False)
        )
        if not isinstance(amb_raw, bool):
            raise NormativePhysicsInvariantViolationError(
                f"{prefix}.allows_ambient_temp_default must be a strict boolean."
            )
        amb_tmin: Decimal | None = None
        amb_tmax: Decimal | None = None
        if prof.get("ambient_default_t_min_c") is not None and str(prof.get("ambient_default_t_min_c")).strip() != "":
            amb_tmin = parse_exact_decimal(
                prof.get("ambient_default_t_min_c"),
                field_name=f"{prefix}.ambient_default_t_min_c",
            )
        if prof.get("ambient_default_t_max_c") is not None and str(prof.get("ambient_default_t_max_c")).strip() != "":
            amb_tmax = parse_exact_decimal(
                prof.get("ambient_default_t_max_c"),
                field_name=f"{prefix}.ambient_default_t_max_c",
            )
        if amb_tmin is not None and amb_tmax is not None and amb_tmax <= amb_tmin:
            raise NormativePhysicsInvariantViolationError(
                f"{prefix} ambient_default_t_max_c={amb_tmax} must exceed ambient_default_t_min_c={amb_tmin}."
            )

        c_min: Decimal | None = None
        c_max: Decimal | None = None
        if prof.get("plausible_conc_min_pct") is not None and str(prof.get("plausible_conc_min_pct")).strip() != "":
            c_min = parse_exact_decimal(
                prof.get("plausible_conc_min_pct"),
                field_name=f"{prefix}.plausible_conc_min_pct",
            )
        if prof.get("plausible_conc_max_pct") is not None and str(prof.get("plausible_conc_max_pct")).strip() != "":
            c_max = parse_exact_decimal(
                prof.get("plausible_conc_max_pct"),
                field_name=f"{prefix}.plausible_conc_max_pct",
            )
        if c_min is not None and (c_min < ZERO_DEC or c_min > HUNDRED_DEC):
            raise NormativePhysicsInvariantViolationError(f"{prefix}.plausible_conc_min_pct={c_min} out of [0, 100].")
        if c_max is not None and (c_max < ZERO_DEC or c_max > HUNDRED_DEC):
            raise NormativePhysicsInvariantViolationError(f"{prefix}.plausible_conc_max_pct={c_max} out of [0, 100].")
        if c_min is not None and c_max is not None and c_max < c_min:
            raise NormativePhysicsInvariantViolationError(
                f"{prefix} plausible_conc_max_pct={c_max} < plausible_conc_min_pct={c_min}."
            )

        min_sg: Decimal | None = None
        raw_sg_in = (
            prof.get("min_sg_across_plausible_box")
            if prof.get("min_sg_across_plausible_box") is not None
            else prof.get("min_sg")
        )
        if raw_sg_in is not None and str(raw_sg_in).strip() != "":
            min_sg = parse_exact_decimal(
                raw_sg_in,
                field_name=f"{prefix}.min_sg_across_plausible_box",
            )
            if not (MIN_ALLOWED_FLUID_SG <= min_sg <= MAX_ALLOWED_FLUID_SG):
                raise NormativePhysicsInvariantViolationError(
                    f"{prefix}.min_sg_across_plausible_box={min_sg} violates "
                    f"[{MIN_ALLOWED_FLUID_SG}, {MAX_ALLOWED_FLUID_SG}]."
                )
            prior_sg = prior_min_sg_by_key.get(fkey)
            if prior_sg is not None and min_sg < prior_sg:
                relaxation_warnings.append(
                    f"FLUID_BUOYANCY_SG_LOWERED:{fkey}:{prior_sg}->{min_sg}"
                )

        cit_note = _require_non_empty_citation(
            prof.get("citation_note") or prof.get("bibliographic_citation") or default_citation,
            field_name=f"{prefix}.citation_note",
        )
        out.append(
            {
                "fluid_key": fkey,
                "epistemic_regime": reg_raw,
                "species_id": sp_id,
                "lexical_aliases": aliases,
                "allows_ambient_temp_default": amb_raw,
                "ambient_default_t_min_c": str(amb_tmin) if amb_tmin is not None else None,
                "ambient_default_t_max_c": str(amb_tmax) if amb_tmax is not None else None,
                "plausible_conc_min_pct": str(c_min) if c_min is not None else None,
                "plausible_conc_max_pct": str(c_max) if c_max is not None else None,
                "min_sg_across_plausible_box": str(min_sg) if min_sg is not None else None,
                "citation_note": cit_note,
            }
        )
    return tuple(out)


def _intervals_overlap(a_min: Decimal, a_max: Decimal, b_min: Decimal, b_max: Decimal) -> bool:
    return max(a_min, b_min) <= min(a_max, b_max)


def _prove_materials_and_corrosion(
    delta: Mapping[str, object],
    *,
    default_citation: str,
    base_safety_doc: Mapping[str, object] | None,
    relaxation_warnings: list[str],
) -> tuple[JsonObject, int, int, int]:
    prior_veto_bands: list[tuple[str, str, Decimal, Decimal, Decimal, Decimal, str]] = []
    if base_safety_doc is not None:
        raw_prior_bands = base_safety_doc.get("isocorrosion_bands")
        if isinstance(raw_prior_bands, Sequence) and not isinstance(raw_prior_bands, (str, bytes)):
            for pb in raw_prior_bands:
                if (
                    isinstance(pb, Mapping)
                    and str(pb.get("verdict_state") or "") == CorrosionVerdictState.INCOMPATIBLE_VETO.value
                ):
                    prior_veto_bands.append(
                        (
                            str(pb.get("species_id") or "").strip().upper(),
                            str(pb.get("material_code") or "").strip().upper(),
                            Decimal(str(pb.get("conc_min_pct", "0"))),
                            Decimal(str(pb.get("conc_max_pct", "100"))),
                            Decimal(str(pb.get("t_min_c", "-273.15"))),
                            Decimal(str(pb.get("t_max_c", "1000"))),
                            str(pb.get("band_id") or ""),
                        )
                    )

    norm_materials: list[JsonObject] = []
    nested_ui_bands: list[Mapping[str, object]] = []
    raw_mats = delta.get("material_nodes") if delta.get("material_nodes") is not None else (delta.get("materials") or ())
    if not isinstance(raw_mats, Sequence) or isinstance(raw_mats, (str, bytes)):
        raise NormativePhysicsInvariantViolationError("materials_and_corrosion_delta.material_nodes must be an array.")
    for idx, m_raw in enumerate(raw_mats):
        if not isinstance(m_raw, Mapping):
            raise NormativePhysicsInvariantViolationError(f"material_nodes[{idx}] must be an object.")
        mid = str(m_raw.get("material_id") or m_raw.get("material_code") or "").strip().upper()
        if not mid:
            raise NormativePhysicsInvariantViolationError(f"material_nodes[{idx}].material_id is required.")
        scls = str(m_raw.get("structural_class") or "METALLIC").strip().upper()
        raw_tmin = (
            m_raw.get("min_operating_temp_c")
            if m_raw.get("min_operating_temp_c") is not None
            else m_raw.get("min_temp_c", "-20")
        )
        raw_tmax = (
            m_raw.get("max_operating_temp_c")
            if m_raw.get("max_operating_temp_c") is not None
            else m_raw.get("max_temp_c")
        )
        tmin = parse_exact_decimal(
            raw_tmin,
            field_name=f"material_nodes[{idx}].min_operating_temp_c",
        )
        tmax = parse_exact_decimal(
            raw_tmax,
            field_name=f"material_nodes[{idx}].max_operating_temp_c",
        )
        pmax = parse_exact_decimal(
            m_raw.get("max_pressure_bar"),
            field_name=f"material_nodes[{idx}].max_pressure_bar",
        )
        if tmax <= tmin:
            raise NormativePhysicsInvariantViolationError(
                f"material_nodes[{idx}] max_operating_temp_c={tmax} must exceed min_operating_temp_c={tmin}."
            )
        if pmax <= ZERO_DEC:
            raise NormativePhysicsInvariantViolationError(
                f"material_nodes[{idx}] max_pressure_bar={pmax} must be > 0."
            )
        caps = [str(c).strip().upper() for c in (m_raw.get("capabilities_granted") or ()) if str(c).strip()]
        norm_materials.append(
            {
                "material_id": mid,
                "structural_class": scls,
                "max_operating_temp_c": str(tmax),
                "min_operating_temp_c": str(tmin),
                "max_pressure_bar": str(pmax),
                "capabilities_granted": caps,
            }
        )
        raw_nested_b = m_raw.get("isocorrosion_bands")
        if isinstance(raw_nested_b, Sequence) and not isinstance(raw_nested_b, (str, bytes)):
            m_cit = m_raw.get("bibliographic_citation") or default_citation
            for b_sub_idx, b_sub in enumerate(raw_nested_b):
                if isinstance(b_sub, Mapping):
                    sp_sub = str(b_sub.get("species_id") or "").strip().upper()
                    nested_ui_bands.append(
                        {
                            "band_id": str(b_sub.get("band_id") or f"B_{sp_sub}_{mid}_{b_sub_idx + 1}"),
                            "species_id": sp_sub,
                            "material_code": mid,
                            "conc_min_pct": b_sub.get("conc_min_pct", "0"),
                            "conc_max_pct": (
                                b_sub.get("conc_max_pct")
                                if b_sub.get("conc_max_pct") is not None
                                else b_sub.get("max_conc_pct", "100")
                            ),
                            "t_min_c": b_sub.get("t_min_c", "0"),
                            "t_max_c": (
                                b_sub.get("t_max_c")
                                if b_sub.get("t_max_c") is not None
                                else b_sub.get("max_temp_c")
                            ),
                            "verdict_state": b_sub.get("verdict_state") or b_sub.get("verdict") or "",
                            "citation_ref": b_sub.get("citation_ref") or m_cit,
                        }
                    )

    norm_species: dict[str, JsonValue] = {}
    raw_species = delta.get("chemical_species") or {}
    if isinstance(raw_species, Mapping):
        for sid_k, sp_v in raw_species.items():
            if not isinstance(sp_v, Mapping):
                raise NormativePhysicsInvariantViolationError(f"chemical_species[{sid_k}] must be an object.")
            sid = str(sp_v.get("species_id") or sid_k).strip().upper()
            cname = str(sp_v.get("canonical_name") or sid).strip()
            cas_no = str(sp_v.get("cas_registry_number") or "00-00-0").strip()
            rflags = [str(f).strip().upper() for f in (sp_v.get("regime_flags") or ()) if str(f).strip()]
            norm_species[sid] = {
                "species_id": sid,
                "canonical_name": cname,
                "cas_registry_number": cas_no,
                "regime_flags": rflags,
            }

    norm_bands: list[JsonObject] = []
    raw_bands_top = delta.get("isocorrosion_bands") or ()
    if not isinstance(raw_bands_top, Sequence) or isinstance(raw_bands_top, (str, bytes)):
        raise NormativePhysicsInvariantViolationError(
            "materials_and_corrosion_delta.isocorrosion_bands must be an array."
        )
    raw_bands = [*nested_ui_bands, *raw_bands_top]
    _ui_verdict_aliases = {
        "COMPATIBLE_PASS": CorrosionVerdictState.COMPATIBLE_A.value,
        "GUARDED_AMBER": CorrosionVerdictState.GUARDED_CONDITIONAL_B.value,
    }
    for idx, b_raw in enumerate(raw_bands):
        if not isinstance(b_raw, Mapping):
            raise NormativePhysicsInvariantViolationError(f"isocorrosion_bands[{idx}] must be an object.")
        prefix = f"isocorrosion_bands[{idx}]"
        bid = str(b_raw.get("band_id") or "").strip().upper()
        sp_id = str(b_raw.get("species_id") or "").strip().upper()
        mat_code = str(b_raw.get("material_code") or "").strip().upper()
        if not (bid and sp_id and mat_code):
            raise NormativePhysicsInvariantViolationError(
                f"{prefix} requires non-empty band_id, species_id, and material_code."
            )
        tier_raw = str(b_raw.get("authority_tier") or CorrosionAuthorityTier.T3_NORMATIVE_HANDBOOK_PACK.value).strip().upper()
        if tier_raw not in CorrosionAuthorityTier._value2member_map_:
            raise NormativePhysicsInvariantViolationError(f"{prefix}.authority_tier '{tier_raw}' is invalid.")
        raw_v_in = str(b_raw.get("verdict_state") or b_raw.get("verdict") or "").strip().upper()
        verdict_raw = _ui_verdict_aliases.get(raw_v_in, raw_v_in)
        if verdict_raw not in CorrosionVerdictState._value2member_map_:
            raise NormativePhysicsInvariantViolationError(f"{prefix}.verdict_state '{verdict_raw}' is invalid.")
        cmin = parse_exact_decimal(b_raw.get("conc_min_pct"), field_name=f"{prefix}.conc_min_pct")
        cmax = parse_exact_decimal(b_raw.get("conc_max_pct"), field_name=f"{prefix}.conc_max_pct")
        tmin = parse_exact_decimal(b_raw.get("t_min_c"), field_name=f"{prefix}.t_min_c")
        tmax = parse_exact_decimal(b_raw.get("t_max_c"), field_name=f"{prefix}.t_max_c")
        if cmin < ZERO_DEC or cmax > HUNDRED_DEC or cmax < cmin:
            raise NormativePhysicsInvariantViolationError(
                f"{prefix} concentration interval [{cmin}, {cmax}] violates 0 <= min <= max <= 100."
            )
        if tmax < tmin:
            raise NormativePhysicsInvariantViolationError(
                f"{prefix} temperature interval [{tmin}, {tmax}] violates t_min_c <= t_max_c."
            )
        mech = str(b_raw.get("degradation_mechanism") or "NORMATIVE_CORROSION_ENVELOPE").strip()
        g_code = str(b_raw.get("guard_code") or "NONE").strip().upper()
        halide = (
            parse_exact_decimal(b_raw.get("max_halide_ppm"), field_name=f"{prefix}.max_halide_ppm")
            if b_raw.get("max_halide_ppm") is not None
            else None
        )
        h2s = (
            parse_exact_decimal(b_raw.get("max_h2s_partial_kpa"), field_name=f"{prefix}.max_h2s_partial_kpa")
            if b_raw.get("max_h2s_partial_kpa") is not None
            else None
        )
        cit_ref = _require_non_empty_citation(
            b_raw.get("citation_ref") if b_raw.get("citation_ref") else default_citation,
            field_name=f"{prefix}.citation_ref",
        )

        if verdict_raw != CorrosionVerdictState.INCOMPATIBLE_VETO.value:
            for p_sp, p_mat, p_cmin, p_cmax, p_tmin, p_tmax, p_bid in prior_veto_bands:
                if (
                    p_sp == sp_id
                    and p_mat == mat_code
                    and _intervals_overlap(cmin, cmax, p_cmin, p_cmax)
                    and _intervals_overlap(tmin, tmax, p_tmin, p_tmax)
                ):
                    relaxation_warnings.append(
                        f"CORROSION_VETO_RELAXED:{p_bid}({sp_id}/{mat_code})->{verdict_raw}"
                    )

        norm_bands.append(
            {
                "band_id": bid,
                "authority_tier": tier_raw,
                "species_id": sp_id,
                "material_code": mat_code,
                "conc_min_pct": str(cmin),
                "conc_max_pct": str(cmax),
                "t_min_c": str(tmin),
                "t_max_c": str(tmax),
                "verdict_state": verdict_raw,
                "degradation_mechanism": mech,
                "guard_code": g_code,
                "max_halide_ppm": str(halide) if halide is not None else None,
                "max_h2s_partial_kpa": str(h2s) if h2s is not None else None,
                "citation_ref": cit_ref,
            }
        )

    norm_syns: list[JsonObject] = []
    raw_syns = delta.get("universal_synonyms") or ()
    if isinstance(raw_syns, Sequence) and not isinstance(raw_syns, (str, bytes)):
        for idx, s_raw in enumerate(raw_syns):
            if not isinstance(s_raw, Mapping):
                raise NormativePhysicsInvariantViolationError(f"universal_synonyms[{idx}] must be an object.")
            al = str(s_raw.get("alias_token") or "").strip().upper()
            canon = str(s_raw.get("canonical_concept_id") or "").strip().upper()
            ns = str(s_raw.get("namespace") or "MATERIAL").strip().upper()
            sc = str(s_raw.get("scope") or "NORMATIVE_STANDARD").strip().upper()
            alpha = parse_exact_decimal(
                s_raw.get("fidelity_alpha", "0.98"),
                field_name=f"universal_synonyms[{idx}].fidelity_alpha",
            )
            if not (ZERO_DEC < alpha <= Decimal("1.00")):
                raise NormativePhysicsInvariantViolationError(
                    f"universal_synonyms[{idx}].fidelity_alpha={alpha} must lie in (0, 1.00]."
                )
            if not (al and canon):
                raise NormativePhysicsInvariantViolationError(
                    f"universal_synonyms[{idx}] requires non-empty alias_token and canonical_concept_id."
                )
            norm_syns.append(
                {
                    "alias_token": al,
                    "canonical_concept_id": canon,
                    "namespace": ns,
                    "scope": sc,
                    "fidelity_alpha": str(alpha),
                }
            )

    norm_cost_tiers: list[JsonObject] = []
    raw_tiers = delta.get("material_cost_tiers") or ()
    if isinstance(raw_tiers, Sequence) and not isinstance(raw_tiers, (str, bytes)):
        for idx, t_raw in enumerate(raw_tiers):
            if not isinstance(t_raw, Mapping):
                raise NormativePhysicsInvariantViolationError(f"material_cost_tiers[{idx}] must be an object.")
            mc = str(t_raw.get("material_code") or "").strip().upper()
            if not mc:
                raise NormativePhysicsInvariantViolationError(f"material_cost_tiers[{idx}].material_code required.")
            rnk = parse_strict_int(t_raw.get("cost_proxy_rank", 50), field_name=f"material_cost_tiers[{idx}].cost_proxy_rank")
            norm_cost_tiers.append(
                {
                    "material_code": mc,
                    "display_label": str(t_raw.get("display_label") or mc).strip(),
                    "material_track_group": str(t_raw.get("material_track_group") or "EXOTIC_ALLOY").strip().upper(),
                    "cost_proxy_rank": rnk,
                    "material_lexorank": str(t_raw.get("material_lexorank") or f"{rnk:04d}").strip(),
                    "lead_time_tier": str(t_raw.get("lead_time_tier") or "STD_2_4_WKS").strip().upper(),
                    "v2_material_multiplier_key": str(
                        t_raw.get("v2_material_multiplier_key") or f"MULT:MOC:{mc}"
                    ).strip().upper(),
                }
            )

    normalized_obj: JsonObject = {
        "material_nodes": norm_materials,
        "chemical_species": norm_species,
        "isocorrosion_bands": norm_bands,
        "universal_synonyms": norm_syns,
        "material_cost_tiers": norm_cost_tiers,
    }
    return normalized_obj, len(norm_materials), len(norm_bands), len(norm_syns)


def prove_normative_pack_delta(
    *,
    vertical_slug: str,
    base_pack_semver: str,
    target_pack_semver: str,
    bibliographic_citation: str,
    flange_drillings_delta: Sequence[Mapping[str, object]] = (),
    pt_curves_delta: Sequence[Mapping[str, object]] = (),
    fluid_profiles_delta: Sequence[Mapping[str, object]] = (),
    materials_and_corrosion_delta: Mapping[str, object] | None = None,
    base_safety_doc: Mapping[str, object] | None = None,
    base_fluid_doc: Mapping[str, object] | None = None,
) -> NormativeSymbolicProofReceipt:
    """Runs complete Ring-2 symbolic physics, geometry, monotonicity, and non-weakening verification (`FR-07`)."""
    clean_slug = (vertical_slug or "").strip()
    if not re.fullmatch(r"[a-z][a-z0-9_]{2,63}", clean_slug):
        raise NormativePhysicsInvariantViolationError(f"Invalid vertical_slug {vertical_slug!r}.")
    assert_semver_strictly_advances(base_pack_semver, target_pack_semver)
    clean_citation = _require_non_empty_citation(bibliographic_citation)

    relaxation_warnings: list[str] = []
    base_curves = _hydrate_base_pt_curves(base_safety_doc)

    norm_flanges = _prove_flange_rows(flange_drillings_delta, default_citation=clean_citation)
    norm_curves = _prove_pt_curves(
        pt_curves_delta,
        default_citation=clean_citation,
        base_curves=base_curves,
        relaxation_warnings=relaxation_warnings,
    )
    norm_fluids = _prove_fluid_profiles(
        fluid_profiles_delta,
        default_citation=clean_citation,
        base_fluid_doc=base_fluid_doc,
        relaxation_warnings=relaxation_warnings,
    )
    norm_mat_corr, mat_cnt, band_cnt, syn_cnt = _prove_materials_and_corrosion(
        materials_and_corrosion_delta or {},
        default_citation=clean_citation,
        base_safety_doc=base_safety_doc,
        relaxation_warnings=relaxation_warnings,
    )

    total_items = len(norm_flanges) + len(norm_curves) + len(norm_fluids) + mat_cnt + band_cnt + syn_cnt
    if total_items == 0:
        raise NormativePhysicsInvariantViolationError(
            "Normative pack draft delta is empty; provide at least one flange, P-T curve, fluid, material, or band."
        )

    canonical_payload = {
        "vertical_slug": clean_slug,
        "base_pack_semver": base_pack_semver.strip(),
        "target_pack_semver": target_pack_semver.strip(),
        "bibliographic_citation": clean_citation,
        "flanges": list(norm_flanges),
        "pt_curves": list(norm_curves),
        "fluids": list(norm_fluids),
        "materials_and_corrosion": norm_mat_corr,
        "relaxation_warnings": sorted(set(relaxation_warnings)),
    }
    digest = hashlib.sha256(
        json.dumps(canonical_payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()

    dedup_warnings = tuple(sorted(set(relaxation_warnings)))
    return NormativeSymbolicProofReceipt(
        verified=True,
        vertical_slug=clean_slug,
        base_pack_semver=base_pack_semver.strip(),
        target_pack_semver=target_pack_semver.strip(),
        bibliographic_citation=clean_citation,
        proven_flange_count=len(norm_flanges),
        proven_pt_curve_count=len(norm_curves),
        proven_fluid_count=len(norm_fluids),
        proven_material_node_count=mat_cnt,
        proven_corrosion_band_count=band_cnt,
        proven_synonym_count=syn_cnt,
        has_safety_relaxation_warning=bool(dedup_warnings),
        safety_relaxation_warnings=dedup_warnings,
        normalized_flange_drillings=norm_flanges,
        normalized_pt_curves=norm_curves,
        normalized_fluid_profiles=norm_fluids,
        normalized_materials_and_corrosion=norm_mat_corr,
        proof_digest_sha256=digest,
    )


def parse_normative_csv_or_tsv_rows(
    *,
    section_kind: NormativeTableSectionKind | str,
    tabular_text: str,
    default_citation: str,
) -> tuple[JsonObject, ...]:
    """Zero-LLM deterministic CSV/TSV tabular parser for `5B -> Safety & Standards` (`FR-07 Pillar B Path 1`)."""
    kind = (
        section_kind
        if isinstance(section_kind, NormativeTableSectionKind)
        else NormativeTableSectionKind(str(section_kind).strip().upper())
    )
    cleaned = (tabular_text or "").strip()
    if not cleaned:
        raise NormativePhysicsInvariantViolationError("CSV/TSV paste payload cannot be empty.")
    first_line = cleaned.splitlines()[0]
    delimiter = "\t" if "\t" in first_line else ","
    reader = csv.DictReader(io.StringIO(cleaned), delimiter=delimiter)
    raw_rows = [
        {str(k).strip().lower(): (v.strip() if isinstance(v, str) else "") for k, v in r.items() if k is not None}
        for r in reader
    ]
    if not raw_rows:
        raise NormativePhysicsInvariantViolationError("CSV/TSV payload contains headers without data rows.")

    if kind is NormativeTableSectionKind.FLANGE_DRILLINGS:
        flanges: list[JsonObject] = []
        for r in raw_rows:
            flanges.append(
                {
                    "norm_standard": r.get("norm_standard") or r.get("standard") or "",
                    "nominal_dn": r.get("nominal_dn") or r.get("dn") or "",
                    "nps_label": r.get("nps_label") or r.get("nps") or "",
                    "rating_or_table_code": r.get("rating_or_table_code") or r.get("class_or_pn") or r.get("rating") or "",
                    "default_facing": r.get("default_facing") or r.get("facing") or "RF",
                    "flange_od_mm": r.get("flange_od_mm") or r.get("od_mm") or r.get("od") or "",
                    "pcd_mm": r.get("pcd_mm") or r.get("pcd") or "",
                    "bolt_count": r.get("bolt_count") or r.get("bolts") or "",
                    "bolt_hole_dia_mm": r.get("bolt_hole_dia_mm") or r.get("hole_dia_mm") or r.get("hole_dia") or "",
                    "flange_thickness_mm": r.get("flange_thickness_mm") or r.get("thickness_mm") or r.get("thickness") or "",
                    "raised_face_height_mm": r.get("raised_face_height_mm") or "2.00",
                    "rtj_ring_number": r.get("rtj_ring_number") or None,
                    "citation": r.get("citation") or default_citation,
                }
            )
        return tuple(flanges)

    if kind is NormativeTableSectionKind.PT_CURVES:
        grouped_knots: dict[str, list[JsonObject]] = {}
        meta_by_cid: dict[str, dict[str, str]] = {}
        for r in raw_rows:
            cid = (r.get("curve_id") or "").strip().upper()
            if not cid:
                raise NormativePhysicsInvariantViolationError("PT_CURVES CSV row is missing 'curve_id'.")
            meta_by_cid.setdefault(cid, r)
            grouped_knots.setdefault(cid, []).append(
                {
                    "temp_c": r.get("temp_c") or "",
                    "p_max_bar_g": r.get("p_max_bar_g") or "",
                }
            )
        curves_out: list[JsonObject] = []
        for cid, knots in grouped_knots.items():
            m = meta_by_cid[cid]
            curves_out.append(
                {
                    "curve_id": cid,
                    "standard_code": m.get("standard_code") or m.get("standard") or "",
                    "rating_class_key": m.get("rating_class_key") or m.get("rating") or "",
                    "material_group_key": m.get("material_group_key") or m.get("material_group") or "",
                    "interpolation_mode": m.get("interpolation_mode") or "PIECEWISE_LINEAR",
                    "min_test_to_mawp_divisor": m.get("min_test_to_mawp_divisor") or "1.500",
                    "p_min_bar_g": m.get("p_min_bar_g") or "-1.013250",
                    "knots": knots,
                    "citation": m.get("citation") or default_citation,
                }
            )
        return tuple(curves_out)

    if kind is NormativeTableSectionKind.FLUID_PROFILES:
        fluids_out: list[JsonObject] = []
        for r in raw_rows:
            amb_flag = (r.get("allows_ambient_temp_default") or "false").strip().lower() in ("true", "1", "yes")
            fluids_out.append(
                {
                    "fluid_key": r.get("fluid_key") or "",
                    "epistemic_regime": r.get("epistemic_regime") or "F1_UTILITY_CONC_FREE",
                    "species_id": r.get("species_id") or None,
                    "lexical_aliases": [
                        a.strip() for a in (r.get("lexical_aliases") or r.get("aliases") or "").split("|") if a.strip()
                    ],
                    "allows_ambient_temp_default": amb_flag,
                    "ambient_default_t_min_c": r.get("ambient_default_t_min_c") or None,
                    "ambient_default_t_max_c": r.get("ambient_default_t_max_c") or None,
                    "plausible_conc_min_pct": r.get("plausible_conc_min_pct") or None,
                    "plausible_conc_max_pct": r.get("plausible_conc_max_pct") or None,
                    "min_sg_across_plausible_box": r.get("min_sg_across_plausible_box") or r.get("min_sg") or None,
                    "citation_note": r.get("citation_note") or r.get("citation") or default_citation,
                }
            )
        return tuple(fluids_out)

    if kind is NormativeTableSectionKind.ISOCORROSION_BANDS:
        bands_out: list[JsonObject] = []
        for r in raw_rows:
            bands_out.append(
                {
                    "band_id": r.get("band_id") or "",
                    "authority_tier": r.get("authority_tier") or "T3_NORMATIVE_HANDBOOK_PACK",
                    "species_id": r.get("species_id") or "",
                    "material_code": r.get("material_code") or "",
                    "conc_min_pct": r.get("conc_min_pct") or "0",
                    "conc_max_pct": r.get("conc_max_pct") or "100",
                    "t_min_c": r.get("t_min_c") or "0",
                    "t_max_c": r.get("t_max_c") or "",
                    "verdict_state": r.get("verdict_state") or "",
                    "degradation_mechanism": r.get("degradation_mechanism") or "NORMATIVE_CORROSION_ENVELOPE",
                    "guard_code": r.get("guard_code") or "NONE",
                    "citation_ref": r.get("citation_ref") or r.get("citation") or default_citation,
                }
            )
        return tuple(bands_out)

    mats_out: list[JsonObject] = []
    for r in raw_rows:
        mats_out.append(
            {
                "material_id": r.get("material_id") or r.get("material_code") or "",
                "structural_class": r.get("structural_class") or "METALLIC",
                "min_operating_temp_c": r.get("min_operating_temp_c") or "-20",
                "max_operating_temp_c": r.get("max_operating_temp_c") or "",
                "max_pressure_bar": r.get("max_pressure_bar") or "",
                "capabilities_granted": [],
            }
        )
    return tuple(mats_out)


__all__: tuple[str, ...] = (
    "MAX_ALLOWED_FLUID_SG",
    "MIN_ALLOWED_FLUID_SG",
    "MIN_ALLOWED_HYDROTEST_DIVISOR",
    "MIN_FLANGE_BOLT_COUNT",
    "NORMATIVE_PHYSICS_INVARIANT_VIOLATION_CODE",
    "NormativePhysicsInvariantViolationError",
    "NormativeSymbolicProofReceipt",
    "NormativeTableSectionKind",
    "assert_semver_strictly_advances",
    "parse_exact_decimal",
    "parse_normative_csv_or_tsv_rows",
    "parse_strict_int",
    "prove_normative_pack_delta",
)

"""Pure Core 3-Tier Chemical Compatibility, 2D Isocorrosion & Multi-Role Wetted Vector Evaluator (`Q-SS-06` / `CA-10.2` / `C7`).

Coordinates (`RULE-03`):
- [Row 2: System of Intelligence + Row 5: System of Compliance x Col 1: Pure Exact Decimal Kernel]
- Is It a Sidecar?: NO (`0` SDKs, `0` floats, `0` hardcoded material/fluid/shield/tenant strings; enforces
  `T1 ▷ T2 ▷ T3` authority with `RED` widening airlock, `2D (Conc % x Temp C)` bands, data-injected
  `BoundaryShieldRule` & `PermeationBarrierPolicy`, and regime-guarded material upgrades).
"""

from __future__ import annotations

from src.core.shared_kernel.primitives import JsonValue, is_binary_float_value

from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
import hashlib
import json
from typing import Mapping, Sequence

from src.core.contexts.catalog_stewardship.ontology_and_morphology.semilattice_reducer import ConflictCode


class CorrosionAuthorityTier(StrEnum):
    """3-Tier chemical compatibility precedence (`T1 ▷ T2 ▷ T3`, subject to `T2` widening airlock)."""

    T1_STEWARD_VERIFIED_OVERRIDE = "T1_STEWARD_VERIFIED_OVERRIDE"
    T2_BROCHURE_EXTRACTED_CLAIM = "T2_BROCHURE_EXTRACTED_CLAIM"
    T3_NORMATIVE_HANDBOOK_PACK = "T3_NORMATIVE_HANDBOOK_PACK"


class CorrosionVerdictState(StrEnum):
    """4-State chemical admissibility verdict."""

    COMPATIBLE_A = "COMPATIBLE_A"
    GUARDED_CONDITIONAL_B = "GUARDED_CONDITIONAL_B"
    INCOMPATIBLE_VETO = "INCOMPATIBLE_VETO"
    UNLISTED_ABSTAIN = "UNLISTED_ABSTAIN"


def _dec(val: Decimal | int | str, field_name: str) -> Decimal:
    if is_binary_float_value(val) or isinstance(val, bool):
        raise TypeError(f"Exact Decimal required for '{field_name}', got {type(val).__name__}.")
    return val if isinstance(val, Decimal) else Decimal(str(val))


@dataclass(frozen=True, slots=True)
class BoundaryShieldRule:
    """Data-driven wetted boundary shield (`C7` — replaces hardcoded shield material literals in `src/core/`)."""

    shield_code: str
    substituted_material_code: str
    bypassed_by_regime_tags: frozenset[str] = frozenset()
    description: str = ""

    def to_dict(self) -> dict[str, JsonValue]:
        return {
            "shield_code": self.shield_code,
            "substituted_material_code": self.substituted_material_code,
            "bypassed_by_regime_tags": sorted(self.bypassed_by_regime_tags),
            "description": self.description,
        }


@dataclass(frozen=True, slots=True)
class PermeationBarrierPolicy:
    """Data-driven fluoropolymer/lining gas-permeation barrier rule (`C7` — `0` magic thickness in `src/core/`)."""

    policy_id: str
    permeating_regime_tag: str
    lined_material_tags: frozenset[str]
    min_barrier_thickness_mm: Decimal
    onset_temp_c: Decimal
    degradation_mechanism: str
    guard_code: str

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "min_barrier_thickness_mm",
            _dec(self.min_barrier_thickness_mm, "min_barrier_thickness_mm"),
        )
        object.__setattr__(self, "onset_temp_c", _dec(self.onset_temp_c, "onset_temp_c"))

    def to_dict(self) -> dict[str, JsonValue]:
        return {
            "policy_id": self.policy_id,
            "permeating_regime_tag": self.permeating_regime_tag,
            "lined_material_tags": sorted(self.lined_material_tags),
            "min_barrier_thickness_mm": str(self.min_barrier_thickness_mm),
            "onset_temp_c": str(self.onset_temp_c),
            "degradation_mechanism": self.degradation_mechanism,
            "guard_code": self.guard_code,
        }


@dataclass(frozen=True, slots=True)
class ChemicalSpeciesNode:
    """Canonical CAS-anchored chemical species with open chemistry regime flags (`C7`)."""

    species_id: str
    canonical_name: str
    cas_registry_number: str | None = None
    regime_flags: frozenset[str] = frozenset()

    def to_dict(self) -> dict[str, JsonValue]:
        return {
            "species_id": self.species_id,
            "canonical_name": self.canonical_name,
            "cas_registry_number": self.cas_registry_number,
            "regime_flags": sorted(self.regime_flags),
        }


@dataclass(frozen=True, slots=True)
class IsocorrosionEnvelopeBand:
    """2D `(conc_min_pct..conc_max_pct) x (t_min_c..t_max_c)` compatibility band."""

    band_id: str
    authority_tier: CorrosionAuthorityTier
    species_id: str
    material_code: str
    conc_min_pct: Decimal
    conc_max_pct: Decimal
    t_min_c: Decimal
    t_max_c: Decimal
    verdict_state: CorrosionVerdictState
    degradation_mechanism: str
    guard_code: str = "NONE"
    max_halide_ppm: Decimal | None = None
    max_h2s_partial_kpa: Decimal | None = None
    citation_ref: str = ""

    def __post_init__(self) -> None:
        object.__setattr__(self, "conc_min_pct", _dec(self.conc_min_pct, "conc_min_pct"))
        object.__setattr__(self, "conc_max_pct", _dec(self.conc_max_pct, "conc_max_pct"))
        object.__setattr__(self, "t_min_c", _dec(self.t_min_c, "t_min_c"))
        object.__setattr__(self, "t_max_c", _dec(self.t_max_c, "t_max_c"))
        if self.max_halide_ppm is not None:
            object.__setattr__(self, "max_halide_ppm", _dec(self.max_halide_ppm, "max_halide_ppm"))
        if self.max_h2s_partial_kpa is not None:
            object.__setattr__(self, "max_h2s_partial_kpa", _dec(self.max_h2s_partial_kpa, "max_h2s_partial_kpa"))

    def covers_point(self, conc_pct: Decimal, temp_c: Decimal) -> bool:
        return (
            self.conc_min_pct <= conc_pct <= self.conc_max_pct
            and self.t_min_c <= temp_c <= self.t_max_c
        )

    def to_dict(self) -> dict[str, JsonValue]:
        return {
            "band_id": self.band_id,
            "authority_tier": self.authority_tier.value,
            "species_id": self.species_id,
            "material_code": self.material_code,
            "conc_min_pct": str(self.conc_min_pct),
            "conc_max_pct": str(self.conc_max_pct),
            "t_min_c": str(self.t_min_c),
            "t_max_c": str(self.t_max_c),
            "verdict_state": self.verdict_state.value,
            "degradation_mechanism": self.degradation_mechanism,
            "guard_code": self.guard_code,
            "max_halide_ppm": str(self.max_halide_ppm) if self.max_halide_ppm is not None else None,
            "max_h2s_partial_kpa": str(self.max_h2s_partial_kpa) if self.max_h2s_partial_kpa is not None else None,
            "citation_ref": self.citation_ref,
        }


@dataclass(frozen=True, slots=True)
class GuardedMaterialUpgradeEdge:
    """Fluid-regime guarded material upgrade edge (`blocks -> polymer on oxidizing acid / solvent`)."""

    wetted_role: str
    from_material_code: str
    to_material_code: str
    allowed_regime_flags: frozenset[str] = frozenset()
    forbidden_regime_flags: frozenset[str] = frozenset()
    step_cost_proxy_rank: int = 1

    def to_dict(self) -> dict[str, JsonValue]:
        return {
            "wetted_role": self.wetted_role,
            "from_material_code": self.from_material_code,
            "to_material_code": self.to_material_code,
            "allowed_regime_flags": sorted(self.allowed_regime_flags),
            "forbidden_regime_flags": sorted(self.forbidden_regime_flags),
            "step_cost_proxy_rank": self.step_cost_proxy_rank,
        }


@dataclass(frozen=True, slots=True)
class ResolvedWettedComponentBinding:
    """Single role in a family's multi-role wetted vector (`wetted_role` is open `str` per `C7`)."""

    wetted_role: str
    material_code: str
    shield_code: str | None = None
    liner_thickness_mm: Decimal | None = None
    substrate_material_code: str | None = None

    def __post_init__(self) -> None:
        if self.liner_thickness_mm is not None:
            object.__setattr__(self, "liner_thickness_mm", _dec(self.liner_thickness_mm, "liner_thickness_mm"))

    def to_dict(self) -> dict[str, JsonValue]:
        return {
            "wetted_role": self.wetted_role,
            "material_code": self.material_code,
            "shield_code": self.shield_code,
            "liner_thickness_mm": str(self.liner_thickness_mm) if self.liner_thickness_mm is not None else None,
            "substrate_material_code": self.substrate_material_code,
        }


@dataclass(frozen=True, slots=True)
class FluidOperatingDemand:
    """2D `(species_id, concentration_pct, operating_temp_c)` + trace halide/sour-gas demand."""

    species_id: str | None
    concentration_pct: Decimal | None
    operating_temp_c: Decimal | None
    halide_ppm: Decimal | None = None
    h2s_partial_kpa: Decimal | None = None


@dataclass(frozen=True, slots=True)
class CorrosionBottleneckBlame:
    """Pinpoint role-level chemical compatibility veto or warning."""

    wetted_role: str
    evaluated_material_code: str
    verdict_state: CorrosionVerdictState
    degradation_mechanism: str
    guard_code: str
    citation_ref: str
    legal_upgrade_targets: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, JsonValue]:
        return {
            "wetted_role": self.wetted_role,
            "evaluated_material_code": self.evaluated_material_code,
            "verdict_state": self.verdict_state.value,
            "degradation_mechanism": self.degradation_mechanism,
            "guard_code": self.guard_code,
            "citation_ref": self.citation_ref,
            "legal_upgrade_targets": list(self.legal_upgrade_targets),
        }


@dataclass(frozen=True, slots=True)
class BrochureT3ReconciliationResult:
    """Outcome of `reconcile_brochure_claim_against_t3` (`T2` tightening vs `RED` widening conflict)."""

    effective_band: IsocorrosionEnvelopeBand
    widening_blocked: bool
    conflict_code: ConflictCode | None = None
    rationale: str = ""


@dataclass(frozen=True, slots=True)
class CompiledCorrosionMatrixAST:
    """Lowered `Leaf C2` Multi-Role Corrosion & Guarded Upgrade AST."""

    family_code: str
    variant_partition_key: str
    species_catalog: Mapping[str, ChemicalSpeciesNode]
    bands: tuple[IsocorrosionEnvelopeBand, ...]
    default_role_bindings: tuple[ResolvedWettedComponentBinding, ...]
    upgrade_edges: tuple[GuardedMaterialUpgradeEdge, ...]
    shield_rules: Mapping[str, BoundaryShieldRule]
    permeation_policies: tuple[PermeationBarrierPolicy, ...]
    ratified_t3_sources: tuple[str, ...] = ()

    @property
    def ast_sha256(self) -> str:
        raw = json.dumps(self.to_dict(), sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(raw).hexdigest()

    def to_dict(self) -> dict[str, JsonValue]:
        return {
            "family_code": self.family_code,
            "variant_partition_key": self.variant_partition_key,
            "species_catalog": {k: v.to_dict() for k, v in sorted(self.species_catalog.items())},
            "bands": [b.to_dict() for b in self.bands],
            "default_role_bindings": [r.to_dict() for r in self.default_role_bindings],
            "upgrade_edges": [e.to_dict() for e in self.upgrade_edges],
            "shield_rules": {k: v.to_dict() for k, v in sorted(self.shield_rules.items())},
            "permeation_policies": [p.to_dict() for p in self.permeation_policies],
            "ratified_t3_sources": list(self.ratified_t3_sources),
        }


@dataclass(frozen=True, slots=True)
class WettedVectorCorrosionVerdict:
    """Conjunctive verdict across all wetted roles (`Chamber + Displacer + Seal + Window + Liner`)."""

    overall_verdict: CorrosionVerdictState
    role_results: tuple[CorrosionBottleneckBlame, ...]
    required_guards: tuple[str, ...]

    def to_dict(self) -> dict[str, JsonValue]:
        return {
            "overall_verdict": self.overall_verdict.value,
            "role_results": [r.to_dict() for r in self.role_results],
            "required_guards": list(self.required_guards),
        }


_VERDICT_SEVERITY_RANK: dict[CorrosionVerdictState, int] = {
    CorrosionVerdictState.COMPATIBLE_A: 0,
    CorrosionVerdictState.GUARDED_CONDITIONAL_B: 1,
    CorrosionVerdictState.UNLISTED_ABSTAIN: 2,
    CorrosionVerdictState.INCOMPATIBLE_VETO: 3,
}


def reconcile_brochure_claim_against_t3(
    *,
    brochure_band: IsocorrosionEnvelopeBand,
    normative_t3_bands: Sequence[IsocorrosionEnvelopeBand],
    has_safety_approver_t1_widening: bool = False,
) -> BrochureT3ReconciliationResult:
    """Enforces `Q-SS-06`: `T2` tightens `T3` automatically, but `T2` widening a `T3` veto opens a `RED` conflict."""
    overlapping_vetoes = [
        t3
        for t3 in normative_t3_bands
        if t3.species_id.upper() == brochure_band.species_id.upper()
        and t3.material_code.upper() == brochure_band.material_code.upper()
        and t3.verdict_state is CorrosionVerdictState.INCOMPATIBLE_VETO
        and not (brochure_band.conc_max_pct < t3.conc_min_pct or brochure_band.conc_min_pct > t3.conc_max_pct)
        and not (brochure_band.t_max_c < t3.t_min_c or brochure_band.t_min_c > t3.t_max_c)
    ]
    if (
        overlapping_vetoes
        and brochure_band.verdict_state is not CorrosionVerdictState.INCOMPATIBLE_VETO
        and not has_safety_approver_t1_widening
    ):
        t3_veto = overlapping_vetoes[0]
        return BrochureT3ReconciliationResult(
            effective_band=t3_veto,
            widening_blocked=True,
            conflict_code=ConflictCode.BROCHURE_VS_NORMATIVE_CORROSION_CONFLICT,
            rationale=(
                f"Brochure claim '{brochure_band.band_id}' attempted to widen normative T3 veto "
                f"'{t3_veto.band_id}' ({t3_veto.citation_ref}); clamped to INCOMPATIBLE_VETO pending SAFETY_APPROVER review."
            ),
        )
    return BrochureT3ReconciliationResult(
        effective_band=brochure_band,
        widening_blocked=False,
        conflict_code=None,
        rationale="Consistent or conservative tightening relative to T3 normative pack.",
    )


def resolve_single_material_point(
    *,
    species_id: str,
    material_code: str,
    conc_pct: Decimal,
    temp_c: Decimal,
    bands: Sequence[IsocorrosionEnvelopeBand],
    halide_ppm: Decimal | None = None,
    h2s_partial_kpa: Decimal | None = None,
) -> tuple[CorrosionVerdictState, str, str, str]:
    """Resolves `(verdict, degradation_mechanism, guard_code, citation_ref)` at exact `(conc_pct, temp_c)`."""
    sp_up = species_id.upper()
    mat_up = material_code.upper()

    matching = [
        b
        for b in bands
        if b.species_id.upper() == sp_up
        and b.material_code.upper() == mat_up
        and b.covers_point(conc_pct, temp_c)
    ]
    if not matching:
        return (
            CorrosionVerdictState.UNLISTED_ABSTAIN,
            "UNLISTED_SPECIES_OR_CONCENTRATION_TEMP_POINT",
            "NONE",
            "ABSTAIN_WALL_3",
        )

    # T1 overrides win first; otherwise pick worst-case safety verdict across matching T2/T3 bands
    t1_hits = [b for b in matching if b.authority_tier is CorrosionAuthorityTier.T1_STEWARD_VERIFIED_OVERRIDE]
    chosen_pool = t1_hits if t1_hits else matching
    chosen = max(chosen_pool, key=lambda b: _VERDICT_SEVERITY_RANK[b.verdict_state])

    if chosen.max_halide_ppm is not None and halide_ppm is not None and halide_ppm > chosen.max_halide_ppm:
        return (
            CorrosionVerdictState.INCOMPATIBLE_VETO,
            "CHLORIDE_HALIDE_STRESS_CORROSION_CRACKING",
            "HALIDE_LIMIT_EXCEEDED",
            chosen.citation_ref,
        )
    if (
        chosen.max_h2s_partial_kpa is not None
        and h2s_partial_kpa is not None
        and h2s_partial_kpa > chosen.max_h2s_partial_kpa
    ):
        return (
            CorrosionVerdictState.INCOMPATIBLE_VETO,
            "SULFIDE_STRESS_CRACKING_ISO15156",
            "REQUIRES_NACE_MR0175_METALLURGY",
            chosen.citation_ref,
        )

    return chosen.verdict_state, chosen.degradation_mechanism, chosen.guard_code, chosen.citation_ref


def filter_legal_material_upgrades(
    *,
    wetted_role: str,
    from_material_code: str,
    species: ChemicalSpeciesNode,
    conc_pct: Decimal,
    temp_c: Decimal,
    upgrade_edges: Sequence[GuardedMaterialUpgradeEdge],
    bands: Sequence[IsocorrosionEnvelopeBand],
    halide_ppm: Decimal | None = None,
    h2s_partial_kpa: Decimal | None = None,
) -> tuple[str, ...]:
    """Returns cost-ordered upgrade targets whose edge regime guards AND target 2D bands both pass!"""
    candidates: list[tuple[int, str]] = []
    for edge in upgrade_edges:
        if edge.wetted_role not in (wetted_role, "*"):
            continue
        if edge.from_material_code.upper() != from_material_code.upper():
            continue
        if edge.forbidden_regime_flags & species.regime_flags:
            continue
        if edge.allowed_regime_flags and not (edge.allowed_regime_flags & species.regime_flags):
            continue
        target_verdict, _, _, _ = resolve_single_material_point(
            species_id=species.species_id,
            material_code=edge.to_material_code,
            conc_pct=conc_pct,
            temp_c=temp_c,
            bands=bands,
            halide_ppm=halide_ppm,
            h2s_partial_kpa=h2s_partial_kpa,
        )
        if target_verdict in (
            CorrosionVerdictState.COMPATIBLE_A,
            CorrosionVerdictState.GUARDED_CONDITIONAL_B,
        ):
            candidates.append((edge.step_cost_proxy_rank, edge.to_material_code))

    candidates.sort(key=lambda item: (item[0], item[1]))
    dedup: list[str] = []
    for _, mat in candidates:
        if mat not in dedup:
            dedup.append(mat)
    return tuple(dedup)


def evaluate_wetted_vector_corrosion(
    ast: CompiledCorrosionMatrixAST,
    demand: FluidOperatingDemand,
    *,
    role_bindings_override: Sequence[ResolvedWettedComponentBinding] | None = None,
) -> WettedVectorCorrosionVerdict:
    """Evaluates conjunctive compatibility across every wetted component role (`< 0.5 ms`)."""
    bindings = tuple(role_bindings_override) if role_bindings_override is not None else ast.default_role_bindings
    if not ast.ratified_t3_sources:
        return WettedVectorCorrosionVerdict(
            overall_verdict=CorrosionVerdictState.UNLISTED_ABSTAIN,
            role_results=(
                CorrosionBottleneckBlame(
                    wetted_role="*",
                    evaluated_material_code="*",
                    verdict_state=CorrosionVerdictState.UNLISTED_ABSTAIN,
                    degradation_mechanism="UNRATIFIED_T3_CORROSION_PACK",
                    guard_code="REQUIRES_SAFETY_APPROVER_PACK_RATIFICATION",
                    citation_ref="ABSTAIN_CS2_GATE",
                ),
            ),
            required_guards=("REQUIRES_SAFETY_APPROVER_PACK_RATIFICATION",),
        )

    if not demand.species_id or demand.operating_temp_c is None:
        return WettedVectorCorrosionVerdict(
            overall_verdict=CorrosionVerdictState.UNLISTED_ABSTAIN,
            role_results=(
                CorrosionBottleneckBlame(
                    wetted_role="*",
                    evaluated_material_code="*",
                    verdict_state=CorrosionVerdictState.UNLISTED_ABSTAIN,
                    degradation_mechanism="MISSING_FLUID_SPECIES_OR_TEMP_SPECIFY",
                    guard_code="NONE",
                    citation_ref="ABSTAIN_WALL_3",
                ),
            ),
            required_guards=(),
        )

    species = ast.species_catalog.get(demand.species_id.upper())
    if species is None:
        return WettedVectorCorrosionVerdict(
            overall_verdict=CorrosionVerdictState.UNLISTED_ABSTAIN,
            role_results=(
                CorrosionBottleneckBlame(
                    wetted_role="*",
                    evaluated_material_code="*",
                    verdict_state=CorrosionVerdictState.UNLISTED_ABSTAIN,
                    degradation_mechanism="UNKNOWN_UNLISTED_FLUID_SPECIES",
                    guard_code="NONE",
                    citation_ref="ABSTAIN_WALL_3",
                ),
            ),
            required_guards=(),
        )

    conc_val = _dec(demand.concentration_pct if demand.concentration_pct is not None else Decimal("100"), "concentration_pct")
    temp_val = _dec(demand.operating_temp_c, "operating_temp_c")
    halide_val = _dec(demand.halide_ppm, "halide_ppm") if demand.halide_ppm is not None else None
    h2s_val = _dec(demand.h2s_partial_kpa, "h2s_partial_kpa") if demand.h2s_partial_kpa is not None else None

    role_outcomes: list[CorrosionBottleneckBlame] = []
    guards_acc: list[str] = []

    for binding in bindings:
        eff_material = binding.material_code
        shield_bypassed = False
        if binding.shield_code:
            shield_rule = ast.shield_rules.get(binding.shield_code)
            if shield_rule is not None:
                if shield_rule.bypassed_by_regime_tags & species.regime_flags:
                    shield_bypassed = True
                else:
                    eff_material = shield_rule.substituted_material_code

        verdict, mech, guard_c, cite = resolve_single_material_point(
            species_id=species.species_id,
            material_code=eff_material,
            conc_pct=conc_val,
            temp_c=temp_val,
            bands=ast.bands,
            halide_ppm=halide_val,
            h2s_partial_kpa=h2s_val,
        )

        if shield_bypassed:
            # Evaluate shield material itself so fluoride/etching attacks veto broken shields explicitly!
            shield_rule = ast.shield_rules[binding.shield_code]  # type: ignore[index]
            sh_v, sh_mech, sh_guard, sh_cite = resolve_single_material_point(
                species_id=species.species_id,
                material_code=shield_rule.substituted_material_code,
                conc_pct=conc_val,
                temp_c=temp_val,
                bands=ast.bands,
                halide_ppm=halide_val,
                h2s_partial_kpa=h2s_val,
            )
            if _VERDICT_SEVERITY_RANK[sh_v] >= _VERDICT_SEVERITY_RANK[verdict]:
                verdict, mech, guard_c, cite = sh_v, sh_mech, sh_guard, sh_cite

        # Thin-film gas permeation check over metallic substrate (`C7` data-injected policy)
        for perm_pol in ast.permeation_policies:
            if (
                perm_pol.permeating_regime_tag in species.regime_flags
                and eff_material.upper() in perm_pol.lined_material_tags
                and binding.substrate_material_code is not None
                and temp_val >= perm_pol.onset_temp_c
                and (
                    binding.liner_thickness_mm is None
                    or binding.liner_thickness_mm < perm_pol.min_barrier_thickness_mm
                )
            ):
                sub_v, _, _, _ = resolve_single_material_point(
                    species_id=species.species_id,
                    material_code=binding.substrate_material_code,
                    conc_pct=conc_val,
                    temp_c=temp_val,
                    bands=ast.bands,
                    halide_ppm=halide_val,
                    h2s_partial_kpa=h2s_val,
                )
                if sub_v is CorrosionVerdictState.INCOMPATIBLE_VETO:
                    verdict = CorrosionVerdictState.INCOMPATIBLE_VETO
                    mech = perm_pol.degradation_mechanism
                    guard_c = perm_pol.guard_code
                    cite = f"Permeation policy {perm_pol.policy_id} (< {perm_pol.min_barrier_thickness_mm} mm)"

        upgrades: tuple[str, ...] = ()
        if verdict in (CorrosionVerdictState.INCOMPATIBLE_VETO, CorrosionVerdictState.UNLISTED_ABSTAIN):
            upgrades = filter_legal_material_upgrades(
                wetted_role=binding.wetted_role,
                from_material_code=eff_material,
                species=species,
                conc_pct=conc_val,
                temp_c=temp_val,
                upgrade_edges=ast.upgrade_edges,
                bands=ast.bands,
                halide_ppm=halide_val,
                h2s_partial_kpa=h2s_val,
            )

        if guard_c and guard_c != "NONE" and guard_c not in guards_acc:
            guards_acc.append(guard_c)

        role_outcomes.append(
            CorrosionBottleneckBlame(
                wetted_role=binding.wetted_role,
                evaluated_material_code=eff_material,
                verdict_state=verdict,
                degradation_mechanism=mech,
                guard_code=guard_c,
                citation_ref=cite,
                legal_upgrade_targets=upgrades,
            )
        )

    worst = (
        max((r.verdict_state for r in role_outcomes), key=lambda v: _VERDICT_SEVERITY_RANK[v])
        if role_outcomes
        else CorrosionVerdictState.UNLISTED_ABSTAIN
    )
    return WettedVectorCorrosionVerdict(
        overall_verdict=worst,
        role_results=tuple(role_outcomes),
        required_guards=tuple(guards_acc),
    )

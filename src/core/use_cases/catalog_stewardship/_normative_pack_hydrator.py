"""Pure Core `Stratum-beta` Normative Pack Hydrator (`_normative_pack_hydrator.py`).

Hydrates `JsonObject` payloads returned by `NormativeStandardsPackPort` into immutable
Ring-2 domain value objects (`0` adapter imports, `0` floats, `0` tenant proper nouns).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
import re
from types import MappingProxyType

from src.core.contexts.catalog_stewardship.epoch_release.precedent_mining_airlock import (
    LexicalSanitizerPolicy,
)
from src.core.contexts.catalog_stewardship.epoch_release.static_cartridge_linker import (
    DisjointConnectionProbePair,
)
from src.core.contexts.catalog_stewardship.ontology_and_morphology.morphology_ast import (
    CompiledFamilyMorphologyAst,
    MorphologySlotAst,
)
from src.core.contexts.catalog_stewardship.safety_engineering.connection_clearance_evaluator import (
    ClearancePolicyDefaults,
    ConnectionKind,
    FlangeFacingOrThreadForm,
    MechanicalConnectionSpec,
    NormativeFlangeDrillingRow,
    PipeScheduleBoreSpec,
    ThreadGeometrySpec,
)
from src.core.contexts.catalog_stewardship.safety_engineering.corrosion_evaluator import (
    BoundaryShieldRule,
    ChemicalSpeciesNode,
    CorrosionAuthorityTier,
    CorrosionVerdictState,
    GuardedMaterialUpgradeEdge,
    IsocorrosionEnvelopeBand,
    PermeationBarrierPolicy,
)
from src.core.contexts.catalog_stewardship.safety_engineering.fluid_humility_evaluator import (
    FluidEpistemicProfile,
    FluidEpistemicRegimeKind,
    MixtureHazardLexeme,
    SensingGeometryClass,
)
from src.core.contexts.catalog_stewardship.safety_engineering.pt_envelope_evaluator import (
    CurveInterpolationMode,
    DeclarativeModifierRule,
    NormativeDeratingCurve,
    NormativePTKnot,
)
from src.core.contexts.catalog_stewardship.safety_engineering.statutory_cert_evaluator import (
    StatutoryPosetRuleset,
)
from src.core.contexts.catalog_stewardship.studio_curation.preference_tiebreaker import (
    CostDriverKind,
    FamilyDefaultMaterialTrack,
    LeadTimeTier,
    MaterialCostProxyTier,
    MaterialTrackGroup,
    PricingHookDescriptor,
    SlotOptionPreferenceEntry,
)
from src.core.ports.driven.unit_of_work_and_security_ports import (
    NormativePackDescriptorRecord,
    NormativeStandardsPackPort,
)
from src.core.shared_kernel.primitives import is_binary_float_value

EXACT_KGF_CM2_TO_BAR: Decimal = Decimal("0.980665")


def _require_vertical_slug(vertical_slug: str) -> str:
    clean = (vertical_slug or "").strip()
    if not clean:
        raise ValueError("VERTICAL_SLUG_REQUIRED: explicit vertical_slug is required.")
    return clean


def _opt_dec(val: object) -> Decimal | None:
    if val is None:
        return None
    if isinstance(val, bool) or is_binary_float_value(val):
        raise TypeError(f"Exact Decimal required, got {type(val).__name__}.")
    return val if isinstance(val, Decimal) else Decimal(str(val))


def _hydrate_mechanical_conn(raw: Mapping[str, object]) -> MechanicalConnectionSpec:
    return MechanicalConnectionSpec(
        connection_kind=ConnectionKind(str(raw["connection_kind"])),
        norm_standard=str(raw["norm_standard"]),
        nominal_dn=int(str(raw["nominal_dn"])),
        rating_or_table_code=str(raw["rating_or_table_code"]),
        facing_or_thread_form=FlangeFacingOrThreadForm(str(raw["facing_or_thread_form"])),
        schedule_code=str(raw["schedule_code"]) if raw.get("schedule_code") is not None else None,
        flange_material_code=str(raw.get("flange_material_code", "")),
        nozzle_liner_radial_mm=Decimal(str(raw.get("nozzle_liner_radial_mm", "0.00"))),
        weld_bead_radial_mm=_opt_dec(raw.get("weld_bead_radial_mm")),
        nozzle_standoff_length_mm=_opt_dec(raw.get("nozzle_standoff_length_mm")),
    )


@dataclass(frozen=True, slots=True)
class HydratedCoreSafetyTables:
    """Immutable safety tables hydrated from `NormativeStandardsPackPort`."""

    dataset_sha256: str
    exact_kgf_cm2_to_bar: Decimal
    pack_descriptors: tuple[NormativePackDescriptorRecord, ...]
    pt_curves: Mapping[str, NormativeDeratingCurve]
    flat_glass_steam_modifier_rules: tuple[DeclarativeModifierRule, ...]
    chemical_species: Mapping[str, ChemicalSpeciesNode]
    isocorrosion_bands: tuple[IsocorrosionEnvelopeBand, ...]
    shield_rules: Mapping[str, BoundaryShieldRule]
    permeation_policies: tuple[PermeationBarrierPolicy, ...]
    upgrade_edges: tuple[GuardedMaterialUpgradeEdge, ...]
    clearance_policy: ClearancePolicyDefaults
    flange_drillings: tuple[NormativeFlangeDrillingRow, ...]
    pipe_schedules: tuple[PipeScheduleBoreSpec, ...]
    thread_specs: tuple[ThreadGeometrySpec, ...]
    statutory_poset: StatutoryPosetRuleset
    kg_nodes: tuple[tuple[str, str, str, Decimal | None, int | None], ...]
    kg_edges: tuple[tuple[str, str, str, str], ...]


@dataclass(frozen=True, slots=True)
class HydratedCoreFluidPreferenceTables:
    """Immutable fluid humility & material preference tables hydrated from `NormativeStandardsPackPort`."""

    dataset_sha256: str
    fluid_epistemic_profiles: tuple[FluidEpistemicProfile, ...]
    mixture_hazard_lexemes: tuple[MixtureHazardLexeme, ...]
    material_cost_tiers: tuple[MaterialCostProxyTier, ...]
    disjoint_connection_probes: tuple[DisjointConnectionProbePair, ...]


def hydrate_safety_tables(
    pack_port: NormativeStandardsPackPort,
    vertical_slug: str = "",
) -> HydratedCoreSafetyTables:
    clean_slug = _require_vertical_slug(vertical_slug)
    raw: Mapping[str, object] = pack_port.load_safety_standards_pack(clean_slug)
    descriptors = pack_port.list_pack_descriptors(clean_slug)

    pt_curves: dict[str, NormativeDeratingCurve] = {}
    for cid, cdict in dict(raw.get("pt_curves") or {}).items():
        cd = dict(cdict)
        knots = tuple(
            NormativePTKnot(
                temp_c=Decimal(str(k["temp_c"])),
                p_max_bar_g=Decimal(str(k["p_max_bar_g"])),
            )
            for k in (cd.get("knots") or ())
        )
        pt_curves[str(cid)] = NormativeDeratingCurve(
            curve_id=str(cd.get("curve_id") or cid),
            standard_code=str(cd["standard_code"]),
            rating_class_key=str(cd["rating_class_key"]),
            material_group_key=str(cd["material_group_key"]),
            interpolation_mode=CurveInterpolationMode(str(cd["interpolation_mode"])),
            p_min_bar_g=Decimal(str(cd["p_min_bar_g"])),
            t_min_c=Decimal(str(cd["t_min_c"])),
            t_max_c=Decimal(str(cd["t_max_c"])),
            knots=knots,
            min_test_to_mawp_divisor=Decimal(str(cd.get("min_test_to_mawp_divisor", "1.500"))),
            citation=str(cd.get("citation", "")),
        )

    modifier_rules = tuple(
        DeclarativeModifierRule(
            rule_id=str(r["rule_id"]),
            regime_key=str(r["regime_key"]),
            modifier_code=str(r["modifier_code"]),
            min_p_exclusive_bar_g=_opt_dec(r.get("min_p_exclusive_bar_g")),
            min_t_exclusive_c=_opt_dec(r.get("min_t_exclusive_c")),
            max_t_below_c=_opt_dec(r.get("max_t_below_c")),
            applicable_scopes=tuple(str(s) for s in r.get("applicable_scopes", ("*",))),
            forbidden_scopes=tuple(str(s) for s in r.get("forbidden_scopes", ())),
            rationale=str(r.get("rationale", "")),
        )
        for r in (raw.get("flat_glass_steam_modifier_rules") or ())
    )

    chemical_species = {
        str(sid): ChemicalSpeciesNode(
            species_id=str(s["species_id"]),
            canonical_name=str(s["canonical_name"]),
            cas_registry_number=str(s["cas_registry_number"]),
            regime_flags=frozenset(str(f) for f in s.get("regime_flags", ())),
        )
        for sid, s in dict(raw.get("chemical_species") or {}).items()
    }

    isocorrosion_bands = tuple(
        IsocorrosionEnvelopeBand(
            band_id=str(b["band_id"]),
            authority_tier=CorrosionAuthorityTier(str(b["authority_tier"])),
            species_id=str(b["species_id"]),
            material_code=str(b["material_code"]),
            conc_min_pct=Decimal(str(b["conc_min_pct"])),
            conc_max_pct=Decimal(str(b["conc_max_pct"])),
            t_min_c=Decimal(str(b["t_min_c"])),
            t_max_c=Decimal(str(b["t_max_c"])),
            verdict_state=CorrosionVerdictState(str(b["verdict_state"])),
            degradation_mechanism=str(b["degradation_mechanism"]),
            guard_code=str(b.get("guard_code", "NONE")),
            max_halide_ppm=_opt_dec(b.get("max_halide_ppm")),
            max_h2s_partial_kpa=_opt_dec(b.get("max_h2s_partial_kpa")),
            citation_ref=str(b.get("citation_ref", "")),
        )
        for b in (raw.get("isocorrosion_bands") or ())
    )

    shield_rules = {
        str(scode): BoundaryShieldRule(
            shield_code=str(sr["shield_code"]),
            substituted_material_code=str(sr["substituted_material_code"]),
            bypassed_by_regime_tags=frozenset(str(t) for t in sr.get("bypassed_by_regime_tags", ())),
            description=str(sr.get("description", "")),
        )
        for scode, sr in dict(raw.get("shield_rules") or {}).items()
    }

    permeation_policies = tuple(
        PermeationBarrierPolicy(
            policy_id=str(p["policy_id"]),
            permeating_regime_tag=str(p["permeating_regime_tag"]),
            lined_material_tags=frozenset(str(t) for t in p.get("lined_material_tags", ())),
            min_barrier_thickness_mm=Decimal(str(p["min_barrier_thickness_mm"])),
            onset_temp_c=Decimal(str(p["onset_temp_c"])),
            degradation_mechanism=str(p["degradation_mechanism"]),
            guard_code=str(p["guard_code"]),
        )
        for p in (raw.get("permeation_policies") or ())
    )

    upgrade_edges = tuple(
        GuardedMaterialUpgradeEdge(
            wetted_role=str(e["wetted_role"]),
            from_material_code=str(e["from_material_code"]),
            to_material_code=str(e["to_material_code"]),
            allowed_regime_flags=frozenset(str(f) for f in e.get("allowed_regime_flags", ())),
            forbidden_regime_flags=frozenset(str(f) for f in e.get("forbidden_regime_flags", ())),
            step_cost_proxy_rank=int(e.get("step_cost_proxy_rank", 1)),
        )
        for e in (raw.get("upgrade_edges") or ())
    )

    cp_raw = dict(raw.get("clearance_policy") or {})
    clearance_policy = ClearancePolicyDefaults(
        default_weld_bead_radial_mm=Decimal(str(cp_raw.get("default_weld_bead_radial_mm", "1.50"))),
        default_min_radial_clearance_mm=Decimal(str(cp_raw.get("default_min_radial_clearance_mm", "2.00"))),
        coaxial_radial_gap_min_mm=Decimal(str(cp_raw.get("coaxial_radial_gap_min_mm", "0.25"))),
        coaxial_radial_gap_max_mm=Decimal(str(cp_raw.get("coaxial_radial_gap_max_mm", "1.50"))),
        brittle_flange_materials=frozenset(str(m) for m in cp_raw.get("brittle_flange_materials", ())),
    )

    flange_drillings = tuple(
        NormativeFlangeDrillingRow(
            norm_standard=str(f["norm_standard"]),
            nominal_dn=int(f["nominal_dn"]),
            nps_label=str(f["nps_label"]),
            rating_or_table_code=str(f["rating_or_table_code"]),
            default_facing=FlangeFacingOrThreadForm(str(f["default_facing"])),
            flange_od_mm=Decimal(str(f["flange_od_mm"])),
            pcd_mm=Decimal(str(f["pcd_mm"])),
            bolt_count=int(f["bolt_count"]),
            bolt_hole_dia_mm=Decimal(str(f["bolt_hole_dia_mm"])),
            flange_thickness_mm=Decimal(str(f["flange_thickness_mm"])),
            raised_face_height_mm=Decimal(str(f.get("raised_face_height_mm", "0.00"))),
            rtj_ring_number=str(f["rtj_ring_number"]) if f.get("rtj_ring_number") is not None else None,
            citation=str(f.get("citation", "")),
        )
        for f in (raw.get("flange_drillings") or ())
    )

    pipe_schedules = tuple(
        PipeScheduleBoreSpec(
            pipe_standard=str(s["pipe_standard"]),
            nominal_dn=int(s["nominal_dn"]),
            nps_label=str(s["nps_label"]),
            schedule_code=str(s["schedule_code"]),
            pipe_od_mm=Decimal(str(s["pipe_od_mm"])),
            wall_thickness_mm=Decimal(str(s["wall_thickness_mm"])),
            citation=str(s.get("citation", "")),
        )
        for s in (raw.get("pipe_schedules") or ())
    )

    thread_specs = tuple(
        ThreadGeometrySpec(
            thread_standard=str(t["thread_standard"]),
            size_code=str(t["size_code"]),
            nominal_dn=int(t["nominal_dn"]),
            is_tapered=bool(t["is_tapered"]),
            flank_angle_deg=Decimal(str(t["flank_angle_deg"])),
            tpi_or_pitch_mm=Decimal(str(t["tpi_or_pitch_mm"])),
            major_od_mm=Decimal(str(t["major_od_mm"])),
            minor_clear_id_mm=Decimal(str(t["minor_clear_id_mm"])),
            citation=str(t.get("citation", "")),
        )
        for t in (raw.get("thread_specs") or ())
    )

    sp_raw = dict(raw.get("statutory_poset") or {})
    statutory_poset = StatutoryPosetRuleset(
        epl_dominance_rank={str(k): int(v) for k, v in dict(sp_raw.get("epl_dominance_rank") or {}).items()},
        group_subsumption_closure={
            str(k): frozenset(str(x) for x in vals)
            for k, vals in dict(sp_raw.get("group_subsumption_closure") or {}).items()
        },
        temp_class_ceilings_c={
            str(k): Decimal(str(v))
            for k, v in dict(sp_raw.get("temp_class_ceilings_c") or {}).items()
        },
        gas_to_group_lexicon={str(k): str(v) for k, v in dict(sp_raw.get("gas_to_group_lexicon") or {}).items()},
        steam_statutory_jurisdictions=frozenset(
            str(j) for j in (sp_raw.get("steam_statutory_jurisdictions") or ())
        ),
        expiry_warning_window_days=int(sp_raw.get("expiry_warning_window_days", 60)),
        expiry_urgent_window_days=int(sp_raw.get("expiry_urgent_window_days", 30)),
    )

    kg_nodes = tuple(
        (
            str(n["node_id"]),
            str(n["node_kind"]),
            str(n["display_label"]),
            _opt_dec(n.get("numeric_ceiling")),
            int(n["dominance_rank"]) if n.get("dominance_rank") is not None else None,
        )
        for n in (raw.get("kg_nodes") or ())
    )
    kg_edges = tuple(
        (str(e[0]), str(e[1]), str(e[2]), str(e[3]))
        for e in (raw.get("kg_edges") or ())
    )

    return HydratedCoreSafetyTables(
        dataset_sha256=str(raw.get("dataset_sha256", "")),
        exact_kgf_cm2_to_bar=Decimal(str(raw.get("exact_kgf_cm2_to_bar", str(EXACT_KGF_CM2_TO_BAR)))),
        pack_descriptors=descriptors,
        pt_curves=MappingProxyType(pt_curves),
        flat_glass_steam_modifier_rules=modifier_rules,
        chemical_species=MappingProxyType(chemical_species),
        isocorrosion_bands=isocorrosion_bands,
        shield_rules=MappingProxyType(shield_rules),
        permeation_policies=permeation_policies,
        upgrade_edges=upgrade_edges,
        clearance_policy=clearance_policy,
        flange_drillings=flange_drillings,
        pipe_schedules=pipe_schedules,
        thread_specs=thread_specs,
        statutory_poset=statutory_poset,
        kg_nodes=kg_nodes,
        kg_edges=kg_edges,
    )


def hydrate_fluid_and_preference_tables(
    pack_port: NormativeStandardsPackPort,
    vertical_slug: str = "",
) -> HydratedCoreFluidPreferenceTables:
    clean_slug = _require_vertical_slug(vertical_slug)
    raw_opt = pack_port.load_fluid_and_preferences_pack(clean_slug)
    if raw_opt is None:
        return HydratedCoreFluidPreferenceTables(
            dataset_sha256="",
            fluid_epistemic_profiles=(),
            mixture_hazard_lexemes=(),
            material_cost_tiers=(),
            disjoint_connection_probes=(),
        )
    raw: Mapping[str, object] = raw_opt
    profiles = tuple(
        FluidEpistemicProfile(
            fluid_key=str(p["fluid_key"]),
            epistemic_regime=FluidEpistemicRegimeKind(str(p["epistemic_regime"])),
            species_id=str(p["species_id"]) if p.get("species_id") is not None else None,
            lexical_aliases=tuple(str(a) for a in p.get("lexical_aliases", ())),
            allows_ambient_temp_default=bool(p.get("allows_ambient_temp_default", False)),
            ambient_default_t_min_c=_opt_dec(p.get("ambient_default_t_min_c")),
            ambient_default_t_max_c=_opt_dec(p.get("ambient_default_t_max_c")),
            plausible_conc_min_pct=_opt_dec(p.get("plausible_conc_min_pct")),
            plausible_conc_max_pct=_opt_dec(p.get("plausible_conc_max_pct")),
            min_sg_across_plausible_box=_opt_dec(p.get("min_sg_across_plausible_box")),
            citation_note=str(p.get("citation_note", "")),
        )
        for p in (raw.get("fluid_epistemic_profiles") or ())
    )
    lexemes = tuple(
        MixtureHazardLexeme(
            token_pattern=str(lx["token_pattern"]),
            implied_species_id=str(lx["implied_species_id"]) if lx.get("implied_species_id") is not None else None,
            implied_regime_flags=frozenset(str(f) for f in lx.get("implied_regime_flags", ())),
            veto_probe_conc_pct=Decimal(str(lx["veto_probe_conc_pct"])),
            rationale_citation=str(lx.get("rationale_citation", "")),
        )
        for lx in (raw.get("mixture_hazard_lexemes") or ())
    )
    cost_tiers = tuple(
        MaterialCostProxyTier(
            material_code=str(t["material_code"]),
            display_label=str(t["display_label"]),
            material_track_group=MaterialTrackGroup(str(t["material_track_group"])),
            cost_proxy_rank=int(t["cost_proxy_rank"]),
            material_lexorank=str(t["material_lexorank"]),
            lead_time_tier=LeadTimeTier(str(t["lead_time_tier"])),
            v2_material_multiplier_key=str(t["v2_material_multiplier_key"]),
        )
        for t in (raw.get("material_cost_tiers") or ())
    )
    probes = tuple(
        DisjointConnectionProbePair(
            probe_label=str(pr["probe_label"]),
            buyer_conn=_hydrate_mechanical_conn(pr["buyer_conn"]),
            instrument_conn=_hydrate_mechanical_conn(pr["instrument_conn"]),
        )
        for pr in (raw.get("disjoint_connection_probes") or ())
    )
    return HydratedCoreFluidPreferenceTables(
        dataset_sha256=str(raw.get("dataset_sha256", "")),
        fluid_epistemic_profiles=profiles,
        mixture_hazard_lexemes=lexemes,
        material_cost_tiers=cost_tiers,
        disjoint_connection_probes=probes,
    )


def hydrate_precedent_sanitizer_policy(
    pack_port: NormativeStandardsPackPort,
    vertical_slug: str = "",
) -> LexicalSanitizerPolicy:
    clean_slug = _require_vertical_slug(vertical_slug)
    raw_opt = pack_port.load_precedent_miner_lexicon_pack(clean_slug)
    if raw_opt is None:
        return LexicalSanitizerPolicy(
            vessel_location_words=frozenset(),
            sensing_principle_words=frozenset(),
            purged_legacy_seed_aliases=frozenset(),
            disjoint_connection_pairs=(),
            sovereign_family_codes=frozenset(),
            min_distinct_cases=2,
        )
    raw: Mapping[str, object] = raw_opt
    return LexicalSanitizerPolicy(
        vessel_location_words=frozenset(str(w) for w in (raw.get("vessel_location_words") or ())),
        sensing_principle_words=frozenset(str(w) for w in (raw.get("sensing_principle_words") or ())),
        purged_legacy_seed_aliases=frozenset(
            (str(pair[0]), str(pair[1])) for pair in (raw.get("purged_legacy_seed_aliases") or ())
        ),
        disjoint_connection_pairs=tuple(
            (str(pair[0]), str(pair[1])) for pair in (raw.get("disjoint_connection_pairs") or ())
        ),
        sovereign_family_codes=frozenset(str(c) for c in (raw.get("sovereign_family_codes") or ())),
        min_distinct_cases=int(str(raw.get("min_distinct_cases", 2))),
    )


def build_flange_map(
    tables: HydratedCoreSafetyTables,
) -> dict[tuple[str, int, str], NormativeFlangeDrillingRow]:
    return {
        (r.norm_standard.upper(), r.nominal_dn, r.rating_or_table_code.upper()): r
        for r in tables.flange_drillings
    }


def build_schedules_map(
    tables: HydratedCoreSafetyTables,
) -> dict[int, tuple[PipeScheduleBoreSpec, ...]]:
    grouped: dict[int, list[PipeScheduleBoreSpec]] = {}
    for sc in tables.pipe_schedules:
        grouped.setdefault(sc.nominal_dn, []).append(sc)
    return {dn: tuple(rows) for dn, rows in grouped.items()}


def build_thread_map(
    tables: HydratedCoreSafetyTables,
) -> dict[tuple[str, str], ThreadGeometrySpec]:
    return {
        (t.thread_standard.upper(), t.size_code.upper()): t
        for t in tables.thread_specs
    }


def _match_classification_rule(
    classification_rules: Mapping[str, object] | None,
    bucket_name: str,
    text: str,
    output_key: str,
) -> str | None:
    if not classification_rules:
        return None
    bucket = classification_rules.get(bucket_name)
    if not isinstance(bucket, Sequence) or isinstance(bucket, (str, bytes)):
        return None
    low = text.lower()
    for entry in bucket:
        if not isinstance(entry, Mapping):
            continue
        kws = entry.get("keywords", ())
        if isinstance(kws, Sequence) and not isinstance(kws, (str, bytes)):
            if any(str(k).lower() in low for k in kws if str(k).strip()):
                val = entry.get(output_key)
                if val is not None:
                    return str(val)
    return None


def infer_family_default_material_track(
    display_title: str,
    morphology_archetype: str,
    *,
    option_labels: Sequence[str] = (),
    classification_rules: Mapping[str, object] | None = None,
) -> FamilyDefaultMaterialTrack:
    _ = morphology_archetype
    joined_text = f"{display_title or ''} {' '.join(option_labels)}"
    matched = _match_classification_rule(classification_rules, "material_track", joined_text, "track")
    if matched and matched in FamilyDefaultMaterialTrack._value2member_map_:
        return FamilyDefaultMaterialTrack(matched)
    return FamilyDefaultMaterialTrack.INDUSTRIAL_SS_NATIVE


def infer_family_sensing_geometry_class(
    display_title: str,
    morphology_archetype: str,
    *,
    classification_rules: Mapping[str, object] | None = None,
) -> SensingGeometryClass:
    _ = morphology_archetype
    matched = _match_classification_rule(classification_rules, "sensing_geometry", display_title or "", "geometry")
    if matched and matched in SensingGeometryClass._value2member_map_:
        return SensingGeometryClass(matched)
    return SensingGeometryClass.FLUSH_DIAPHRAGM_TRANSMITTER


def infer_application_archetype_code(
    display_title: str,
    morphology_archetype: str,
    *,
    classification_rules: Mapping[str, object] | None = None,
) -> str:
    if morphology_archetype == "M3_ETO_QUESTIONNAIRE_SYSTEM":
        return "MULTI_TANK_MONITORING_SYSTEM"
    matched = _match_classification_rule(classification_rules, "application_archetype", display_title or "", "archetype")
    if matched:
        return matched
    return "GENERIC_INDUSTRIAL"


def _clean_hook_slug(raw: str) -> str:
    cleaned = re.sub(r"[^A-Z0-9_]+", "_", (raw or "").strip().upper()).strip("_")
    return cleaned[:28] or "STD"


@dataclass(frozen=True, slots=True)
class NormativeMaterialAndFluidIndex:
    """Declarative material track & mineral-acid lexicon derived from `NormativeStandardsPackPort`."""

    metallic_ss_codes: tuple[str, ...]
    metallic_cs_codes: tuple[str, ...]
    polymer_codes: tuple[str, ...]
    all_material_codes: frozenset[str]
    chloride_acid_aliases: tuple[str, ...]
    primary_metallic_code: str
    austenitic_low_carbon_code: str
    tag_plate_metallic_code: str
    low_temp_polymer_code: str
    mid_temp_polymer_code: str
    seal_polymer_code: str


def derive_material_and_acid_index(
    pack_port: NormativeStandardsPackPort | None,
    vertical_slug: str = "",
) -> NormativeMaterialAndFluidIndex:
    """Derives vertical material & acid token sets from `fluid_and_preferences.json` (`0` hardcoded tokens)."""
    if pack_port is None:
        return NormativeMaterialAndFluidIndex(
            metallic_ss_codes=(),
            metallic_cs_codes=("CS",),
            polymer_codes=("PP",),
            all_material_codes=frozenset({"CS", "PP"}),
            chloride_acid_aliases=("HYDROCHLORIC", "MURIATIC"),
            primary_metallic_code="METALLIC_STD",
            austenitic_low_carbon_code="AUSTENITIC_LOW_C",
            tag_plate_metallic_code="METALLIC_TAG",
            low_temp_polymer_code="PP",
            mid_temp_polymer_code="FLUOROPOLYMER_LINED",
            seal_polymer_code="FLUOROPOLYMER_SEAL",
        )

    tables = hydrate_fluid_and_preference_tables(pack_port, vertical_slug)
    sorted_tiers = sorted(tables.material_cost_tiers, key=lambda t: (t.cost_proxy_rank, t.material_code))
    ss_codes = tuple(
        t.material_code.upper()
        for t in sorted_tiers
        if t.material_track_group is MaterialTrackGroup.METALLIC_SS
    )
    cs_codes = tuple(
        t.material_code.upper()
        for t in sorted_tiers
        if t.material_track_group is MaterialTrackGroup.METALLIC_CS
    )
    poly_codes = tuple(
        t.material_code.upper()
        for t in sorted_tiers
        if t.material_track_group is MaterialTrackGroup.POLYMER_OR_LINED
    )
    all_codes = frozenset(t.material_code.upper() for t in sorted_tiers)

    chl_aliases: list[str] = ["HYDROCHLORIC", "MURIATIC"]
    for prof in tables.fluid_epistemic_profiles:
        upper_aliases = tuple(a.upper() for a in prof.lexical_aliases)
        if any("HYDROCHLORIC" in a or "MURIATIC" in a for a in upper_aliases):
            for al in upper_aliases:
                if al not in chl_aliases:
                    chl_aliases.append(al)

    tag_mat = ss_codes[0] if ss_codes else "METALLIC_TAG"
    prim_mat = ss_codes[1] if len(ss_codes) >= 2 else (ss_codes[0] if ss_codes else "METALLIC_STD")
    low_c_mat = ss_codes[-1] if ss_codes else "AUSTENITIC_LOW_C"
    low_poly = poly_codes[0] if poly_codes else "PP"
    mid_poly = poly_codes[1] if len(poly_codes) >= 2 else low_poly
    seal_poly = poly_codes[-1] if poly_codes else "FLUOROPOLYMER_SEAL"

    return NormativeMaterialAndFluidIndex(
        metallic_ss_codes=ss_codes,
        metallic_cs_codes=cs_codes,
        polymer_codes=poly_codes,
        all_material_codes=all_codes,
        chloride_acid_aliases=tuple(chl_aliases),
        primary_metallic_code=prim_mat,
        austenitic_low_carbon_code=low_c_mat,
        tag_plate_metallic_code=tag_mat,
        low_temp_polymer_code=low_poly,
        mid_temp_polymer_code=mid_poly,
        seal_polymer_code=seal_poly,
    )


def _infer_option_cost_and_hook(
    *,
    family_code: str,
    slot_id: str,
    slot_label: str,
    option_code: str,
    option_label: str,
    ordinal_index: int,
    mat_rank_by_code: dict[str, MaterialCostProxyTier],
) -> tuple[int, int, str, LeadTimeTier, PricingHookDescriptor]:
    s_low = f"{slot_id} {slot_label}".lower()
    o_low = option_label.lower()
    fam_slug = _clean_hook_slug(family_code)
    slot_slug = _clean_hook_slug(slot_id)
    opt_slug = _clean_hook_slug(option_code)

    is_material_slot = any(kw in s_low for kw in ("material", "moc", "chamber", "float", "wetted", "lining"))
    is_conn_slot = any(kw in s_low for kw in ("connection", "flange", "mounting", "process"))
    is_cert_slot = any(kw in s_low for kw in ("enclosure", "weather", "flameproof", "explosion", "cert", "protection"))

    if is_material_slot:
        matched_tier: MaterialCostProxyTier | None = None
        for tier in sorted(
            mat_rank_by_code.values(),
            key=lambda t: (-t.cost_proxy_rank, -len(t.material_code)),
        ):
            code_low = tier.material_code.lower()
            lbl_low = tier.display_label.lower()
            grade_suffix = re.sub(r"^ss", "", code_low)
            if (
                code_low in o_low
                or (len(grade_suffix) >= 3 and grade_suffix in o_low)
                or ("hastelloy" in lbl_low and ("hastelloy" in o_low or "c-276" in o_low or "c276" in o_low))
                or ("monel" in lbl_low and "monel" in o_low)
                or ("virgin" in lbl_low and "teflon" in o_low)
                or ("polypropylene" in lbl_low and ("polypropylene" in o_low or bool(re.search(r"\bpp\b", o_low))))
                or ("carbon steel" in lbl_low and ("carbon steel" in o_low or "a105" in o_low or bool(re.search(r"\bcs\b", o_low))))
            ):
                matched_tier = tier
                break

        if matched_tier is not None:
            return (
                matched_tier.cost_proxy_rank,
                3,
                "STRATUM_BETA_MIN_SUFFICIENCY",
                matched_tier.lead_time_tier,
                PricingHookDescriptor(
                    sku_cost_code=f"{matched_tier.v2_material_multiplier_key}:{fam_slug}:{opt_slug}",
                    cost_driver_kind=CostDriverKind.MATERIAL_MULTIPLIER,
                    lead_time_tier=matched_tier.lead_time_tier,
                ),
            )

    if is_conn_slot:
        rank = 10 + ordinal_index * 5
        if "600" in o_low or "rtj" in o_low:
            rank = 60 + ordinal_index
        elif "300" in o_low or "pn40" in o_low or "pn 40" in o_low:
            rank = 40 + ordinal_index
        elif "150" in o_low or "pn16" in o_low or "pn 16" in o_low:
            rank = 25 + ordinal_index
        elif "screwed" in o_low or "npt" in o_low or "bsp" in o_low:
            rank = 12 + ordinal_index
        return (
            rank,
            2,
            "ORDINAL_TRANSDUCER",
            LeadTimeTier.STD_2_4_WKS,
            PricingHookDescriptor(
                sku_cost_code=f"ADD:CONN:{fam_slug}:{slot_slug}:{opt_slug}",
                cost_driver_kind=CostDriverKind.CONNECTION_FIXED_ADDER,
                lead_time_tier=LeadTimeTier.STD_2_4_WKS,
            ),
        )

    if is_cert_slot:
        is_ex = any(k in o_low for k in ("flameproof", "ex d", "explosion", "intrinsically", "iic", "iib"))
        rank = (35 + ordinal_index * 5) if is_ex else (10 + ordinal_index * 5)
        driver = CostDriverKind.COMPLIANCE_OR_TEST_ADDER if is_ex else CostDriverKind.INCLUDED_IN_BASE
        prefix = "ADD:CERT" if is_ex else "INC:ENC"
        return (
            rank,
            2,
            "BROCHURE_STANDARD_BADGE" if not is_ex else "ORDINAL_TRANSDUCER",
            LeadTimeTier.EXT_4_6_WKS if is_ex else LeadTimeTier.STD_2_4_WKS,
            PricingHookDescriptor(
                sku_cost_code=f"{prefix}:{fam_slug}:{opt_slug}",
                cost_driver_kind=driver,
                lead_time_tier=LeadTimeTier.EXT_4_6_WKS if is_ex else LeadTimeTier.STD_2_4_WKS,
            ),
        )

    is_std = "standard" in o_low or "none" in o_low or "without" in o_low
    rank = (5 + ordinal_index * 2) if is_std else (15 + ordinal_index * 5)
    prov = "BROCHURE_STANDARD_BADGE" if is_std else "ORDINAL_TRANSDUCER"
    return (
        rank,
        1,
        prov,
        LeadTimeTier.STD_2_4_WKS,
        PricingHookDescriptor(
            sku_cost_code=f"OPT:{fam_slug}:{slot_slug}:{opt_slug}",
            cost_driver_kind=CostDriverKind.INCLUDED_IN_BASE if is_std else CostDriverKind.COMPANION_ASSEMBLY_ADDER,
            lead_time_tier=LeadTimeTier.STD_2_4_WKS,
        ),
    )


def derive_default_slot_option_preferences_from_tiers(
    morphology_ast: CompiledFamilyMorphologyAst,
    material_tiers: Sequence[MaterialCostProxyTier],
) -> tuple[SlotOptionPreferenceEntry, ...]:
    mat_by_code = {m.material_code.upper(): m for m in material_tiers}
    fam = morphology_ast.family_code.strip().upper()
    part = (morphology_ast.variant_partition_key or "ROOT").strip().upper()
    out: list[SlotOptionPreferenceEntry] = []

    all_slots: list[tuple[str, MorphologySlotAst]] = [(s.slot_id, s) for s in morphology_ast.slots]
    seen_slot_ids: set[str] = {s.slot_id for s in morphology_ast.slots}
    for s in morphology_ast.slots:
        if s.is_branch_discriminator:
            for tail_list in s.branch_tail_slots.values():
                for ts in tail_list:
                    if ts.slot_id not in seen_slot_ids:
                        seen_slot_ids.add(ts.slot_id)
                        all_slots.append((ts.slot_id, ts))
    for ps in morphology_ast.peer_slots:
        pid = f"peer.{ps.slot_id}"
        if pid not in seen_slot_ids:
            seen_slot_ids.add(pid)
            all_slots.append((pid, ps))

    for slot_id, slot_obj in all_slots:
        seen_tokens: set[str] = set()
        for idx, opt in enumerate(slot_obj.options, start=1):
            tok = opt.code_token.strip()
            if not tok or tok in seen_tokens:
                continue
            seen_tokens.add(tok)
            rank, weight, prov_src, _lt, hook = _infer_option_cost_and_hook(
                family_code=fam,
                slot_id=slot_id,
                slot_label=slot_obj.slot_label,
                option_code=tok,
                option_label=opt.display_label,
                ordinal_index=idx,
                mat_rank_by_code=mat_by_code,
            )
            out.append(
                SlotOptionPreferenceEntry(
                    family_code=fam,
                    variant_partition_key=part,
                    slot_id=slot_id,
                    option_code_token=tok,
                    option_display_label=opt.display_label,
                    option_lexorank=f"{idx * 10:04d}",
                    cost_proxy_rank=rank,
                    slot_weight=weight,
                    rank_provenance_source=prov_src,
                    pricing_hook=hook,
                )
            )

    if not all_slots and morphology_ast.discrete_skus:
        for idx, sku in enumerate(morphology_ast.discrete_skus, start=1):
            sku_slug = _clean_hook_slug(sku.sku_code)
            out.append(
                SlotOptionPreferenceEntry(
                    family_code=fam,
                    variant_partition_key=part,
                    slot_id="discrete_sku",
                    option_code_token=sku.sku_code,
                    option_display_label=sku.description,
                    option_lexorank=f"{idx * 10:04d}",
                    cost_proxy_rank=10 + idx * 5,
                    slot_weight=1,
                    rank_provenance_source="ORDINAL_TRANSDUCER",
                    pricing_hook=PricingHookDescriptor(
                        sku_cost_code=f"BASE:SKU:{_clean_hook_slug(fam)}:{sku_slug}",
                        cost_driver_kind=CostDriverKind.BASE_FAMILY_UNIT,
                        lead_time_tier=LeadTimeTier.STD_2_4_WKS,
                    ),
                )
            )

    return tuple(out)

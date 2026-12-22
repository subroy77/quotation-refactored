"""Station 1A: Universal Taxonomy, 3-Morphology Grammar AST, Lexical-Synonym Lattice & Semiring Resolver.

100% domain-agnostic and tenant-agnostic (Stratum Alpha + Beta, INV-2.5 / uDoc-07):
- Zero hardcoded domain literals, magic thresholds, or procedural string if/elif ladders.
- Declarative UnitConversionSpec, TranslationLexiconEntry, SynonymConceptBridge (Stages L0..L2).
- SymbolicPredicateEvaluator over Turing-incomplete JSON AST operators.
- SemiringPathResolver over Stratified Edge-Weakening Semiring (HARD_IMMUTABLE_SAFETY vs W1/W2/W3).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal, ROUND_HALF_UP
from enum import StrEnum
import re
from typing import Callable
import unicodedata

from src.core.shared_kernel.supply.cegar_safety_guards import OpticalConstructionScopeKind
from src.core.shared_kernel.primitives import (
    EdgeRelaxationStep,
    EdgeRigidity,
    SlotSemanticRole,
)


class GrammarMorphology(StrEnum):
    """Three structural morphologies of parametric & coupled assembly grammars (uDoc-02 § 3.2)."""

    FLAT_POSITIONAL = "FLAT_POSITIONAL"
    HOST_WITH_BRANCHING_TAIL = "HOST_WITH_BRANCHING_TAIL"
    COUPLED_ASSEMBLY_JOIN = "COUPLED_ASSEMBLY_JOIN"


class SlotKind(StrEnum):
    """Role of a slot node inside a hierarchical model-code grammar."""

    DISCRETE_ENUM = "DISCRETE_ENUM"
    BRANCH_DISCRIMINATOR = "BRANCH_DISCRIMINATOR"
    CONTINUOUS_SCHEDULE_DIM = "CONTINUOUS_SCHEDULE_DIM"


class StructuralSplitAction(StrEnum):
    """Fabrication split action when a continuous dimension exceeds max_single_piece_mm."""

    NONE_SINGLE_PIECE = "NONE_SINGLE_PIECE"
    MULTI_SET_DUAL_GAUGE = "MULTI_SET_DUAL_GAUGE"
    FLANGED_COUPLER_JOIN = "FLANGED_COUPLER_JOIN"
    MODULAR_PAD_TILING = "MODULAR_PAD_TILING"


class CatalogAuthorityTier(StrEnum):
    """4-Tier Supply-Side Catalog Authority Lattice (uDoc-02 § 2.2)."""

    TIER_C1_PRIMARY = "TIER_C1_PRIMARY"
    TIER_C2_EXTENSION_PEER = "TIER_C2_EXTENSION_PEER"
    TIER_C3_PARTNER_OEM = "TIER_C3_PARTNER_OEM"
    TIER_C4_OVERVIEW_COMPENDIUM = "TIER_C4_OVERVIEW_COMPENDIUM"


class DirectedEdgeKind(StrEnum):
    """Directed graph edges in Closed-World Symbolic Graph 1B & Synonym Bridge Graph (uDoc-07)."""

    IS_A_CLASS = "IS_A_CLASS"
    PART_OF_X_COUPLED = "PART_OF_X_COUPLED"
    GRAFT_SUBGRAMMAR = "GRAFT_SUBGRAMMAR"
    MATERIAL_UPGRADE_PREORDER = "MATERIAL_UPGRADE_PREORDER"
    OPTION_DOMINANCE_PREORDER = "OPTION_DOMINANCE_PREORDER"
    SYNONYM_EQUIVALENCE = "SYNONYM_EQUIVALENCE"
    DIMENSIONAL_SPLIT_RELAXATION = "DIMENSIONAL_SPLIT_RELAXATION"
    MUTUAL_DISJOINTNESS = "MUTUAL_DISJOINTNESS"


class FluidCompatibilityState(StrEnum):
    """Chemical wetted-material compatibility state in Stratum-Beta reference matrix."""

    COMPATIBLE = "COMPATIBLE"
    INCOMPATIBLE_VETO = "INCOMPATIBLE_VETO"
    CONDITIONAL_TEMP_CONC = "CONDITIONAL_TEMP_CONC"


@dataclass(frozen=True, slots=True)
class CatalogSourceAnchor:
    """Spatial provenance anchor inside a supply-side catalog leaflet (uDoc-02 § 3.2)."""

    catalog_doc_id: str
    authority_tier: CatalogAuthorityTier
    page_number: int
    bbox_norm: tuple[Decimal, Decimal, Decimal, Decimal]

    def __post_init__(self) -> None:
        coerced = tuple(
            x if isinstance(x, Decimal) else Decimal(str(x))
            for x in self.bbox_norm
        )
        if len(coerced) != 4:
            raise ValueError(f"CatalogSourceAnchor.bbox_norm requires 4 coordinates, got {len(coerced)}.")
        object.__setattr__(self, "bbox_norm", coerced)


@dataclass(frozen=True, slots=True)
class SlotOptionSpec:
    """Single discrete code option inside a GrammarSlotNode."""

    code_token: str
    display_specification: str
    is_open_world_escape: bool = False
    allowed_iff_predicates: tuple[str, ...] = ()
    source_anchor: CatalogSourceAnchor | None = None
    material_tag: str | None = None
    max_temp_c: Decimal | None = None
    max_pressure_bar: Decimal | None = None
    option_aliases: tuple[str, ...] = ()
    capabilities_granted: tuple[str, ...] = ()
    predicate_ast: dict[str, object] | None = None


@dataclass(frozen=True, slots=True)
class GrammarSlotNode:
    """Ordered slot node inside a FamilyOntologySchema."""

    slot_id: str
    lexorank_order: str
    label_in_offer_block: str
    slot_kind: SlotKind
    options: tuple[SlotOptionSpec, ...]
    default_code_token: str | None = None
    is_mandatory_from_buyer: bool = False
    branch_subgrammar_map: dict[str, str] = field(default_factory=dict)
    semantic_role: SlotSemanticRole = SlotSemanticRole.GENERAL_SPEC_ROLE


@dataclass(frozen=True, slots=True)
class DimensionalRuleSpec:
    """Parameterized symbolic dimensional derivation and fabrication-split rule (uDoc-02 § 3.2 / uDoc-07)."""

    rule_id: str
    input_dim_slot: str
    derived_output_slot: str
    offset_mm: Decimal
    max_single_piece_mm: Decimal | None = None
    exceed_split_action: StructuralSplitAction = StructuralSplitAction.NONE_SINGLE_PIECE
    auto_remark_template: str | None = None
    material_split_overrides: dict[str, StructuralSplitAction] = field(default_factory=dict)
    material_remark_templates: dict[str, str] = field(default_factory=dict)
    structural_class_split_overrides: dict[str, StructuralSplitAction] = field(default_factory=dict)
    structural_class_remark_templates: dict[str, str] = field(default_factory=dict)
    split_relaxation_alpha: Decimal = Decimal(1)
    formula_spec: object | None = None

    def classify_split(
        self,
        input_mm: Decimal,
        canonical_material: str = "",
        material_structural_class: str = "",
    ) -> StructuralSplitAction:
        if self.max_single_piece_mm is None or input_mm <= self.max_single_piece_mm:
            return StructuralSplitAction.NONE_SINGLE_PIECE
        mat_key = canonical_material.strip().upper()
        cls_key = material_structural_class.strip().upper()
        if mat_key and mat_key in self.material_split_overrides:
            resolved_action = self.material_split_overrides[mat_key]
        elif cls_key and cls_key in self.structural_class_split_overrides:
            resolved_action = self.structural_class_split_overrides[cls_key]
        else:
            resolved_action = self.exceed_split_action
        return resolved_action

    def format_split_remark(
        self,
        input_mm: Decimal,
        canonical_material: str = "",
        material_structural_class: str = "",
    ) -> str:
        mat_key = canonical_material.strip().upper()
        cls_key = material_structural_class.strip().upper()
        half_dec = (input_mm / Decimal(2)).quantize(Decimal(1), rounding=ROUND_HALF_UP)
        template = (
            self.material_remark_templates.get(mat_key)
            or self.structural_class_remark_templates.get(cls_key)
            or self.auto_remark_template
            or "{input_mm} mm"
        )
        return template.format(input_mm=input_mm, half_mm=half_dec)

    def derive_dimension(
        self,
        input_mm: Decimal,
        extra_inputs: dict[str, Decimal | str | int] | None = None,
    ) -> Decimal:
        if self.formula_spec is not None:
            from src.core.systems.formula_expression_engine import evaluate_formula_decimal

            vars_map: dict[str, Decimal | str | int] = {self.input_dim_slot: input_mm}
            if extra_inputs:
                vars_map.update(extra_inputs)
            return evaluate_formula_decimal(self.formula_spec, vars_map)
        return input_mm + self.offset_mm

    def invert_dimension(self, derived_mm: Decimal) -> Decimal:
        return derived_mm - self.offset_mm


@dataclass(frozen=True, slots=True)
class EngineeringPreferenceOrder:
    """Leaf-4 Deterministic Engineering Preference Tie-Breaker (uDoc-01 § 1.2)."""

    preference_id: str
    prefer_standard_over_open_world_o: bool = True
    preferred_wetted_materials_ordered: tuple[str, ...] = ()
    preferred_connection_standards_ordered: tuple[str, ...] = ()
    default_slot_overrides: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class FamilyOntologySchema:
    """Declarative 3-Morphology Product Family AST (Stratum Alpha schema, Stratum Gamma data)."""

    family_id: str
    display_title: str
    archetype_class: str
    authority_tier: CatalogAuthorityTier
    leaflet_enclosure_code: str
    morphology: GrammarMorphology
    prefix_token: str
    delimiter: str
    host_slots: tuple[GrammarSlotNode, ...]
    coupled_peer_join_rules: tuple[str, ...] = ()
    dimensional_rules: tuple[DimensionalRuleSpec, ...] = ()
    coupled_safety_inequalities: tuple[str, ...] = ()
    max_family_temp_c: Decimal | None = None
    max_family_pressure_bar: Decimal | None = None
    min_float_sg: Decimal | None = None
    preference_order: EngineeringPreferenceOrder = field(
        default_factory=lambda: EngineeringPreferenceOrder(preference_id="default")
    )
    keywords_for_routing: tuple[str, ...] = ()
    application_descriptions: tuple[str, ...] = ()
    open_world_escape_token: str = ""
    abstention_token: str = ""
    declared_policy_attributes: tuple[str, ...] = ()
    optical_construction_scope: OpticalConstructionScopeKind | None = None


@dataclass(frozen=True, slots=True)
class DirectedOntologyEdge:
    """Graded, weakenable or immutable directed edge in Symbolic Graph 1B (uDoc-07 § 1.3)."""

    edge_id: str
    edge_kind: DirectedEdgeKind
    source_node_id: str
    target_node_id: str
    guard_predicate: str = ""
    rigidity: EdgeRigidity = EdgeRigidity.ASYMMETRIC_PREORDER_DOMINANCE
    fidelity_alpha: Decimal = Decimal(1)
    min_admissible_alpha: Decimal = Decimal(0)
    predicate_ast: dict[str, object] | None = None
    weakening_justification_template: str = ""

    @property
    def is_hard_immutable(self) -> bool:
        return self.rigidity == EdgeRigidity.HARD_IMMUTABLE_SAFETY


@dataclass(frozen=True, slots=True)
class FluidMaterialCompatibilityRule:
    """Stratum-Beta chemical compatibility and reference SG rule."""

    fluid_canonical_id: str
    aliases: tuple[str, ...]
    material_code: str
    compatibility_state: FluidCompatibilityState
    max_safe_temp_c: Decimal | None = None
    reference_sg: Decimal | None = None
    requires_explicit_conc_temp: bool = False


@dataclass(frozen=True, slots=True)
class MaterialPropertyNode:
    """Declarative Stratum-Beta material physics envelope replacing hardcoded material caps."""

    material_id: str
    structural_class: str
    max_operating_temp_c: Decimal | None = None
    min_operating_temp_c: Decimal | None = None
    max_pressure_bar: Decimal | None = None
    capabilities_granted: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class FluidThermodynamicNode:
    """Declarative Stratum-Beta fluid phase & thermodynamic coupling descriptor."""

    fluid_id: str
    phase_regime: str
    reference_sg: Decimal | None = None
    requires_explicit_conc_temp: bool = False
    is_vapor_saturation_coupled: bool = False


@dataclass(frozen=True, slots=True)
class SurfaceNormalizerRule:
    """Stage L0 declarative regex surface normalization rule."""

    rule_id: str
    pattern: str
    replacement: str
    ignore_case: bool = True


@dataclass(frozen=True, slots=True)
class UnitConversionSpec:
    """Stage L0 declarative affine unit conversion: ((val + pre_offset) * scale_factor + post_offset)."""

    unit_alias: str
    dimension_kind: str
    canonical_unit: str
    pre_offset: Decimal
    scale_factor: Decimal
    post_offset: Decimal
    quantize_exponent: int = -2


@dataclass(frozen=True, slots=True)
class TranslationLexiconEntry:
    """Stage L1 cross-standard & multilingual technical translation entry."""

    source_phrase: str
    canonical_target: str
    namespace: str
    register_origin: str
    fidelity_alpha: Decimal = Decimal(1)


@dataclass(frozen=True, slots=True)
class SynonymConceptBridge:
    """Stage L2 weighted synonym / partner-dialect bridge node."""

    alias_token: str
    canonical_concept_id: str
    namespace: str
    scope: str
    fidelity_alpha: Decimal = Decimal(1)


@dataclass(frozen=True, slots=True)
class PhysicsConstantsEnvelope:
    """Declarative Stratum-Beta physical & thermodynamic constants loaded from cartridge manifest."""

    standard_atm_pressure_bar: Decimal
    kelvin_offset: Decimal
    mpa_per_bar: Decimal
    iapws_if97_region4_n: tuple[Decimal, ...]
    saturation_beta_exponent_num: int = 1
    saturation_beta_exponent_den: int = 4
    abstention_sentinels: tuple[str, ...] = ()
    open_world_sentinels: tuple[str, ...] = ()


_COMPACT_KEY_TRANS = str.maketrans("", "", " \t\n\r\x0b\x0c-_./#°\"'")
_BOUNDARY_REGEX_CACHE: dict[tuple[str, int], re.Pattern[str]] = {}


def _get_boundary_pattern(escaped_body: str, flags: int = 0) -> re.Pattern[str]:
    key = (escaped_body, flags)
    pat = _BOUNDARY_REGEX_CACHE.get(key)
    if pat is None:
        pat = re.compile(r"(?<![A-Z0-9_])" + escaped_body + r"(?![A-Z0-9_])", flags)
        _BOUNDARY_REGEX_CACHE[key] = pat
    return pat


class LexicalNormalizationLattice:
    """4-Stage Surface Normalization (L0), Affine Unit Algebra (L0), Register Translation (L1) & Synonym Graph (L2)."""

    def __init__(
        self,
        surface_rules: tuple[SurfaceNormalizerRule, ...] = (),
        unit_conversions: tuple[UnitConversionSpec, ...] = (),
        translations: tuple[TranslationLexiconEntry, ...] = (),
        synonyms: tuple[SynonymConceptBridge, ...] = (),
    ) -> None:
        self.surface_rules = surface_rules
        self.unit_conversions = unit_conversions
        self.translations = translations
        self.synonyms = synonyms

        self._compiled_surface: list[tuple[re.Pattern[str], str]] = [
            (re.compile(r.pattern, re.IGNORECASE if r.ignore_case else 0), r.replacement)
            for r in surface_rules
        ]
        self._unit_index: dict[tuple[str, str], UnitConversionSpec] = {}
        for spec in unit_conversions:
            norm_u = self._compact_key(spec.unit_alias)
            self._unit_index[(spec.dimension_kind.upper(), norm_u)] = spec

        # Pre-index sorted Stage L1 translations & Stage L2 synonyms; compile boundary regexes lazily on substring hit
        sorted_trans = sorted(translations, key=lambda t: len(t.source_phrase), reverse=True)
        self._sorted_translations = tuple(sorted_trans)
        self._compiled_translations: tuple[
            tuple[TranslationLexiconEntry, str, str, bool, str], ...
        ] = tuple(
            (
                t,
                t.namespace.upper(),
                t.source_phrase.upper(),
                t.source_phrase.isascii(),
                re.escape(t.source_phrase),
            )
            for t in sorted_trans
            if t.source_phrase.strip()
        )

        by_ns_alias_tmp: dict[tuple[str, str], list[SynonymConceptBridge]] = {}
        any_ns_tmp: dict[str, list[SynonymConceptBridge]] = {}
        self._reverse_synonyms: dict[str, set[str]] = {}
        compiled_syns: list[tuple[SynonymConceptBridge, str, str, bool, str]] = []
        for syn in sorted(
            synonyms,
            key=lambda s: (
                -len(s.alias_token.strip()),
                -s.fidelity_alpha,
                s.canonical_concept_id.strip().upper(),
            ),
        ):
            alias_u = syn.alias_token.strip().upper()
            alias_k = self._compact_key(syn.alias_token)
            canon_k = syn.canonical_concept_id.strip().upper()
            ns_u = syn.namespace.upper()
            by_ns_alias_tmp.setdefault((ns_u, alias_k), []).append(syn)
            any_ns_tmp.setdefault(alias_k, []).append(syn)
            rev_set = self._reverse_synonyms.setdefault(canon_k, set())
            rev_set.add(alias_k)
            rev_set.add(self._compact_key(canon_k))
            if alias_u:
                compiled_syns.append(
                    (
                        syn,
                        ns_u,
                        alias_u,
                        alias_u.isascii(),
                        re.escape(alias_u),
                    )
                )
        self._synonyms_by_ns_alias: dict[tuple[str, str], tuple[SynonymConceptBridge, ...]] = {
            k: tuple(
                sorted(
                    vals,
                    key=lambda s: (-s.fidelity_alpha, s.canonical_concept_id.strip().upper()),
                )
            )
            for k, vals in by_ns_alias_tmp.items()
        }
        self._synonyms_any_ns: dict[str, tuple[SynonymConceptBridge, ...]] = {
            k: tuple(
                sorted(
                    vals,
                    key=lambda s: (-s.fidelity_alpha, s.canonical_concept_id.strip().upper()),
                )
            )
            for k, vals in any_ns_tmp.items()
        }
        self._compiled_synonyms = tuple(compiled_syns)
        self._expand_cache: dict[
            str, tuple[str, tuple[tuple[str, Decimal], ...], tuple[str, ...]]
        ] = {}

    @staticmethod
    def _compact_key(text: str) -> str:
        return text.strip().upper().translate(_COMPACT_KEY_TRANS)

    def normalize_surface(self, text: str) -> str:
        out = unicodedata.normalize("NFKC", text)
        for regex, repl in self._compiled_surface:
            out = regex.sub(repl, out)
        return re.sub(r"\s+", " ", out).strip()

    def convert_unit(
        self,
        value: Decimal,
        raw_unit: str,
        dimension_kind: str,
        default_exponent: int = -2,
    ) -> Decimal:
        dim_k = dimension_kind.strip().upper()
        unit_k = self._compact_key(self.normalize_surface(raw_unit))
        spec = self._unit_index.get((dim_k, unit_k))
        if spec is None:
            # Substring prefix/token match over declared unit aliases for that dimension
            for (d_cand, u_cand), cand_spec in sorted(
                self._unit_index.items(), key=lambda kv: len(kv[0][1]), reverse=True
            ):
                if d_cand == dim_k and u_cand and u_cand in unit_k:
                    spec = cand_spec
                    break
        if spec is None:
            return value.quantize(Decimal(1).scaleb(default_exponent), rounding=ROUND_HALF_UP)
        transformed = (value + spec.pre_offset) * spec.scale_factor + spec.post_offset
        return transformed.quantize(Decimal(1).scaleb(spec.quantize_exponent), rounding=ROUND_HALF_UP)

    def translate_text(
        self,
        raw_text: str,
        namespace_filter: str | None = None,
    ) -> tuple[str, tuple[str, ...], Decimal]:
        """Applies Stage L0 surface normalization + Stage L1 cross-standard/multilingual translation."""
        text = self.normalize_surface(raw_text)
        traces: list[str] = []
        alpha_acc = Decimal(1)
        ns_u = namespace_filter.upper() if namespace_filter else None
        text_upper = text.upper()

        for entry, entry_ns_u, src_u, is_ascii, esc_src in self._compiled_translations:
            if ns_u and entry_ns_u != ns_u:
                continue
            if is_ascii and src_u not in text_upper:
                continue
            pattern = _get_boundary_pattern(esc_src, re.IGNORECASE)
            if pattern.search(text):
                text = pattern.sub(entry.canonical_target, text)
                text_upper = text.upper()
                alpha_acc = alpha_acc * entry.fidelity_alpha
                traces.append(
                    f"L1:{entry.register_origin}:{entry.source_phrase}->{entry.canonical_target}@{entry.fidelity_alpha}"
                )
        return text, tuple(traces), alpha_acc

    def resolve_canonical_concept(
        self,
        raw_token: str,
        namespace: str | None = None,
    ) -> tuple[str, Decimal, tuple[str, ...]]:
        """Executes L0 -> L1 -> L2 resolution returning (canonical_id, fidelity_alpha, trace_steps)."""
        if not raw_token.strip():
            return "", Decimal(1), ()
    def resolve_all_canonical_concepts(
        self,
        raw_token: str,
        namespace: str | None = None,
    ) -> tuple[tuple[str, Decimal, tuple[str, ...]], ...]:
        """Resolves all matching L2 canonical concepts sorted by descending fidelity (`Q-SS-45` parity)."""
        translated, l1_traces, base_alpha = self.translate_text(raw_token, namespace_filter=namespace)
        traces_base = list(l1_traces)
        compact = self._compact_key(translated)
        ns_u = namespace.upper() if namespace else None

        syns: tuple[SynonymConceptBridge, ...] = (
            self._synonyms_by_ns_alias.get((ns_u, compact), ()) if ns_u else ()
        )
        if not syns:
            all_hits = self._synonyms_any_ns.get(compact, ())
            if ns_u:
                syns = tuple(s for s in all_hits if s.namespace.upper() == ns_u) or all_hits
            else:
                syns = all_hits
        if not syns:
            trans_upper = translated.upper()
            matched_list: list[SynonymConceptBridge] = []
            for cand, cand_ns_u, alias_u, is_ascii, esc_alias in self._compiled_synonyms:
                if ns_u and cand_ns_u != ns_u:
                    continue
                is_two_char_canonical = (
                    cand_ns_u == "FAMILY"
                    and len(alias_u) >= 2
                    and alias_u == cand.canonical_concept_id.strip().upper()
                )
                if len(alias_u) < 3 and not is_two_char_canonical:
                    continue
                if is_ascii and alias_u not in trans_upper:
                    continue
                if _get_boundary_pattern(esc_alias).search(trans_upper):
                    matched_list.append(cand)
            syns = tuple(
                sorted(
                    matched_list,
                    key=lambda s: (-s.fidelity_alpha, s.canonical_concept_id.strip().upper()),
                )
            )

        if syns:
            out: list[tuple[str, Decimal, tuple[str, ...]]] = []
            seen_ids: set[str] = set()
            for syn in syns:
                cid = syn.canonical_concept_id.strip().upper()
                if cid in seen_ids:
                    continue
                seen_ids.add(cid)
                score = base_alpha * syn.fidelity_alpha
                tr = tuple(
                    traces_base + [f"L2:{syn.scope}:{syn.alias_token}->{syn.canonical_concept_id}@{syn.fidelity_alpha}"]
                )
                out.append((cid, score, tr))
            return tuple(out)

        return ((translated.strip().upper(), base_alpha, tuple(traces_base)),)

    def resolve_canonical_concept(
        self,
        raw_token: str,
        namespace: str | None = None,
    ) -> tuple[str, Decimal, tuple[str, ...]]:
        """Resolves highest-fidelity L2 canonical concept (`2`-char canonical IDs admitted)."""
        return self.resolve_all_canonical_concepts(raw_token, namespace=namespace)[0]

    def expand_query_concepts(self, raw_query: str) -> tuple[str, tuple[tuple[str, Decimal], ...], tuple[str, ...]]:
        """Expands a raw query across L0, L1, and L2 returning (normalized_query, [(concept_id, alpha)], traces)."""
        cached = self._expand_cache.get(raw_query)
        if cached is not None:
            return cached

        translated, traces_t, base_alpha = self.translate_text(raw_query)
        traces = list(traces_t)
        matched_concepts: dict[str, Decimal] = {}
        occupied_family_spans: list[tuple[int, int]] = []
        upper_q = translated.upper()

        for syn, cand_ns_u, alias_u, is_ascii, esc_alias in self._compiled_synonyms:
            if is_ascii and alias_u not in upper_q:
                continue
            pat = _get_boundary_pattern(esc_alias)
            valid_hit = False
            for m in pat.finditer(upper_q):
                ms, me = m.start(), m.end()
                if cand_ns_u == "FAMILY" and any(
                    os_i <= ms and me <= oe_i and (oe_i - os_i) > (me - ms)
                    for os_i, oe_i in occupied_family_spans
                ):
                    continue
                valid_hit = True
                if cand_ns_u == "FAMILY":
                    occupied_family_spans.append((ms, me))
            if valid_hit:
                cid = syn.canonical_concept_id.strip().upper()
                score = base_alpha * syn.fidelity_alpha
                if cid not in matched_concepts or score > matched_concepts[cid]:
                    matched_concepts[cid] = score
                    traces.append(f"L2:{syn.scope}:{syn.alias_token}->{cid}@{syn.fidelity_alpha}")

        ordered = tuple(sorted(matched_concepts.items(), key=lambda kv: (-kv[1], kv[0])))
        result = (translated, ordered, tuple(traces))
        if len(self._expand_cache) >= 256:
            self._expand_cache.clear()
        self._expand_cache[raw_query] = result
        return result

    def are_semantically_equivalent(self, token_a: str, token_b: str) -> bool:
        """Checks whether two specification strings resolve to overlapping canonical concepts or surface tokens."""
        canon_a, _, _ = self.resolve_canonical_concept(token_a)
        canon_b, _, _ = self.resolve_canonical_concept(token_b)
        comp_a = self._compact_key(canon_a)
        comp_b = self._compact_key(canon_b)
        if not comp_a or not comp_b:
            return False
        if comp_a == comp_b or comp_a in comp_b or comp_b in comp_a:
            return True
        _, concepts_a, _ = self.expand_query_concepts(token_a)
        _, concepts_b, _ = self.expand_query_concepts(token_b)
        set_a = {c for c, _ in concepts_a} | ({canon_a} if canon_a else set())
        set_b = {c for c, _ in concepts_b} | ({canon_b} if canon_b else set())
        return len(set_a & set_b) > 0


class SymbolicPredicateEvaluator:
    """Total, Turing-incomplete declarative predicate AST evaluator replacing domain if/elif chains."""

    @classmethod
    def _coerce_comparable(cls, val: object) -> object:
        if isinstance(val, (int, Decimal)):
            return Decimal(val)
        if isinstance(val, str):
            stripped = val.strip()
            if re.fullmatch(r"[-+]?\d+(?:\.\d+)?", stripped):
                return Decimal(stripped)
            return stripped.upper()
        return val

    @classmethod
    def _resolve_operand(cls, spec: dict[str, object], context: dict[str, object], key: str, ref_key: str) -> object:
        if ref_key in spec:
            return context.get(str(spec[ref_key]))
        return spec.get(key)

    @classmethod
    def evaluate(cls, predicate_ast: dict[str, object] | None, context: dict[str, object]) -> bool:
        if not predicate_ast:
            return True
        op = str(predicate_ast.get("op", "TRUE")).strip().upper()

        def _eval_and(p: dict[str, object], c: dict[str, object]) -> bool:
            raw_args = p.get("args", ())
            if not isinstance(raw_args, (list, tuple)):
                return False
            return all(cls.evaluate(sub if isinstance(sub, dict) else None, c) for sub in raw_args)

        def _eval_or(p: dict[str, object], c: dict[str, object]) -> bool:
            raw_args = p.get("args", ())
            if not isinstance(raw_args, (list, tuple)):
                return False
            return any(cls.evaluate(sub if isinstance(sub, dict) else None, c) for sub in raw_args)

        def _eval_not(p: dict[str, object], c: dict[str, object]) -> bool:
            sub = p.get("arg")
            return not cls.evaluate(sub if isinstance(sub, dict) else None, c)

        dispatch: dict[str, Callable[[dict[str, object], dict[str, object]], bool]] = {
            "TRUE": lambda _p, _c: True,
            "FALSE": lambda _p, _c: False,
            "AND": _eval_and,
            "OR": _eval_or,
            "NOT": _eval_not,
            "EQ": cls._eval_eq,
            "NEQ": lambda p, c: not cls._eval_eq(p, c),
            "IN": cls._eval_in,
            "NOT_IN": lambda p, c: not cls._eval_in(p, c),
            "GT": lambda p, c: cls._eval_order(p, c, lambda a, b: a > b),
            "GTE": lambda p, c: cls._eval_order(p, c, lambda a, b: a >= b),
            "LT": lambda p, c: cls._eval_order(p, c, lambda a, b: a < b),
            "LTE": lambda p, c: cls._eval_order(p, c, lambda a, b: a <= b),
            "HAS_CAPABILITY": cls._eval_capability,
        }
        handler = dispatch.get(op)
        if handler is None:
            raise ValueError(f"Unsupported declarative predicate operator: {op!r}")
        return handler(predicate_ast, context)

    @classmethod
    def _eval_eq(cls, p: dict[str, object], c: dict[str, object]) -> bool:
        lhs = cls._coerce_comparable(c.get(str(p.get("field", ""))))
        rhs = cls._coerce_comparable(cls._resolve_operand(p, c, "value", "value_ref"))
        return lhs is not None and rhs is not None and lhs == rhs

    @classmethod
    def _eval_in(cls, p: dict[str, object], c: dict[str, object]) -> bool:
        lhs = cls._coerce_comparable(c.get(str(p.get("field", ""))))
        raw_vals = cls._resolve_operand(p, c, "values", "values_ref") or ()
        if not isinstance(raw_vals, (list, tuple, set, frozenset)):
            return False
        norm_vals = {cls._coerce_comparable(v) for v in raw_vals}
        return lhs in norm_vals

    @classmethod
    def _eval_order(
        cls,
        p: dict[str, object],
        c: dict[str, object],
        comparator: Callable[[Decimal | str, Decimal | str], bool],
    ) -> bool:
        lhs = cls._coerce_comparable(c.get(str(p.get("field", ""))))
        rhs = cls._coerce_comparable(cls._resolve_operand(p, c, "value", "value_ref"))
        if isinstance(lhs, Decimal) and isinstance(rhs, Decimal):
            return comparator(lhs, rhs)
        if isinstance(lhs, str) and isinstance(rhs, str):
            return comparator(lhs, rhs)
        return False

    @classmethod
    def _eval_capability(cls, p: dict[str, object], c: dict[str, object]) -> bool:
        raw_caps = c.get("capabilities") or ()
        caps = {str(x).upper() for x in raw_caps} if isinstance(raw_caps, (list, tuple, set, frozenset)) else set()
        required = str(p.get("capability", "")).strip().upper()
        return bool(required) and required in caps


class SemiringPathResolver:
    """Resolves minimum-attenuation safe paths over the Stratified Edge-Weakening Semiring (uDoc-07 § 1.3).

    V(pi) = (prod I_safe(e), prod alpha(e))
    - HARD_IMMUTABLE_SAFETY edges can never be weakened.
    - Traverses W1 (Synonym/Translation), W2 (Asymmetric Preorder Dominance), and W3 (Elastic Preference)
      edges whose declarative predicate_ast evaluates to True under the current process context.
    """

    RELAXABLE_EDGE_KINDS: frozenset[DirectedEdgeKind] = frozenset(
        {
            DirectedEdgeKind.SYNONYM_EQUIVALENCE,
            DirectedEdgeKind.MATERIAL_UPGRADE_PREORDER,
            DirectedEdgeKind.OPTION_DOMINANCE_PREORDER,
            DirectedEdgeKind.DIMENSIONAL_SPLIT_RELAXATION,
        }
    )

    @classmethod
    def find_reachable_upgrades(
        cls,
        start_node_id: str,
        edges: tuple[DirectedOntologyEdge, ...],
        context: dict[str, object] | None = None,
        min_path_alpha: Decimal = Decimal(0),
        max_hops: int = 4,
    ) -> tuple[tuple[str, Decimal, tuple[EdgeRelaxationStep, ...]], ...]:
        """Returns reachable target nodes sorted by descending cumulative fidelity_alpha."""
        ctx = context or {}
        origin = start_node_id.strip().upper()
        if not origin:
            return ()

        adj: dict[str, list[DirectedOntologyEdge]] = {}
        for edge in edges:
            if edge.edge_kind in cls.RELAXABLE_EDGE_KINDS and not edge.is_hard_immutable:
                adj.setdefault(edge.source_node_id.strip().upper(), []).append(edge)

        best_alpha: dict[str, Decimal] = {origin: Decimal(1)}
        best_trace: dict[str, tuple[EdgeRelaxationStep, ...]] = {origin: ()}
        frontier: list[tuple[str, Decimal, tuple[EdgeRelaxationStep, ...], int]] = [
            (origin, Decimal(1), (), 0)
        ]

        while frontier:
            curr_node, curr_alpha, curr_steps, hops = frontier.pop(0)
            if hops >= max_hops:
                continue
            for edge in adj.get(curr_node, ()):
                if not SymbolicPredicateEvaluator.evaluate(edge.predicate_ast, ctx):
                    continue
                next_alpha = curr_alpha * edge.fidelity_alpha
                if next_alpha < max(min_path_alpha, edge.min_admissible_alpha):
                    continue
                target_u = edge.target_node_id.strip().upper()
                if next_alpha > best_alpha.get(target_u, Decimal(-1)):
                    justification = (
                        edge.weakening_justification_template.format(
                            source=edge.source_node_id,
                            target=edge.target_node_id,
                            alpha=edge.fidelity_alpha,
                        )
                        if edge.weakening_justification_template
                        else f"{edge.rigidity.value}: {edge.source_node_id} -> {edge.target_node_id}"
                    )
                    step = EdgeRelaxationStep(
                        edge_id=edge.edge_id,
                        source_node=edge.source_node_id,
                        target_node=edge.target_node_id,
                        rigidity=edge.rigidity,
                        fidelity_alpha=str(edge.fidelity_alpha),
                        justification=justification,
                    )
                    next_trace = curr_steps + (step,)
                    best_alpha[target_u] = next_alpha
                    best_trace[target_u] = next_trace
                    frontier.append((target_u, next_alpha, next_trace, hops + 1))

        results = [
            (node_id, alpha, best_trace[node_id])
            for node_id, alpha in best_alpha.items()
            if node_id != origin
        ]
        results.sort(key=lambda item: (-item[1], len(item[2]), item[0]))
        return tuple(results)


@dataclass(frozen=True, slots=True)
class LinkerVerificationReport:
    """Result of the 5-Predicate Cartridge Linker C1..C5 (uDoc-02 § 4.2)."""

    c1_orderable_tiebreak_complete: bool
    c2_dag_acyclic_and_tier_clean: bool
    c3_deontic_policy_closed: bool
    c4_open_world_and_split_closed: bool
    c5_skill_subtyping_closed: bool
    diagnostics: tuple[str, ...] = ()

    @property
    def all_passed(self) -> bool:
        return (
            self.c1_orderable_tiebreak_complete
            and self.c2_dag_acyclic_and_tier_clean
            and self.c3_deontic_policy_closed
            and self.c4_open_world_and_split_closed
            and self.c5_skill_subtyping_closed
        )


# Industry-Standard Engineering Naming Aliases (Catalog Ontology Engine)
ProductFamilyOntology = FamilyOntologySchema
ModelCodeMorphology = GrammarMorphology
ModelGrammarSlot = GrammarSlotNode
SlotOptionSpecification = SlotOptionSpec
DimensionalDerivationRule = DimensionalRuleSpec
EngineeringSelectionPreferencePolicy = EngineeringPreferenceOrder

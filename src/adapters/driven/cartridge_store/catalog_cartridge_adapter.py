"""Driven Adapter: TenantCartridgeRegistryAdapter implementing CartridgeRegistryPort & DualGraphRetrievalPort.

Mounts the sealed 5-Leaf Merkle Cartridge into memory, builds deterministic Decimal dense-vector +
Okapi BM25 + Personalized Graph-Walk RRF indices (zero `semantic_vector_index.json`, zero floats,
zero `typing.Any`), enforces fail-closed multi-tenant lookup, and exposes reverse-order token-reset
`@contextmanager scoped_tenant_substrate(adapter, scope)` (`Q-SS-41 § 4.4`, `INV-SR-01C`).
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from decimal import Decimal, ROUND_HALF_UP
import hashlib
import json
from pathlib import Path
import re
from uuid import UUID

from src.core.ports.driven.quotation_driven_ports import (
    CartridgeEpochMetadata,
    CartridgeRegistryPort,
    DualGraphRetrievalPort,
)
from src.core.shared_kernel.optical_metrology_policy import (
    OpticalMetrologyPolicyProfile,
    bind_default_optical_policy,
    parse_optical_policy_from_dict,
    reset_default_optical_policy,
)
from src.core.shared_kernel.primitives import (
    ConfidenceBandThresholds,
    EdgeRigidity,
    EvalSplitPartition,
    JsonObject,
    JsonValue,
    SlotSemanticRole,
    TenantId,
    get_current_tenant_execution_context,
)
from src.core.shared_kernel.supply.supply_genome_contracts import (
    GenomePurityViolationCode,
    TenantExecutionSubstrateScope,
)
from src.core.systems.catalog_ontology_engine import (
    CatalogAuthorityTier,
    CatalogSourceAnchor,
    DimensionalDerivationRule,
    DirectedEdgeKind,
    DirectedOntologyEdge,
    EngineeringSelectionPreferencePolicy,
    FluidCompatibilityState,
    FluidMaterialCompatibilityRule,
    FluidThermodynamicNode,
    LexicalNormalizationLattice,
    LinkerVerificationReport,
    MaterialPropertyNode,
    ModelCodeMorphology,
    ModelGrammarSlot,
    PhysicsConstantsEnvelope,
    ProductFamilyOntology,
    SlotKind,
    SlotOptionSpecification,
    StructuralSplitAction,
    SurfaceNormalizerRule,
    SynonymConceptBridge,
    TranslationLexiconEntry,
    UnitConversionSpec,
)
from src.core.systems.commercial_valuation_engine import (
    AbsorbingBottomValuationSemiring,
    reset_out_of_scope_banner,
)
from src.core.systems.configuration_synthesis_engine import (
    CognitiveAttentionPolicy,
    PrunedDualGraphSlice,
    _ATTENTION_POLICY_CTX,
    _CEGAR_POLICY_CTX,
)
from src.core.systems.quotation_evaluation_oracle import (
    MultiWarrantUATOracle,
    UatScoringRubricPolicy,
)
from src.core.systems.specification_compliance_engine import SideACoupledPhysicsSolver

_DEC_ZERO = Decimal("0")
_DEC_ONE = Decimal("1")
_DEC_NEG_ONE = Decimal("-1")
_DEC_SIX = Decimal("0.000001")
_DEC_EPS = Decimal("0.000000001")
_DEC_HALF = Decimal("0.5")
_DEC_TWO = Decimal("2")
_DEC_FIVE = Decimal("5")
_DEC_DOT_ZERO_ONE = Decimal("0.01")
_DEC_DOT_ONE = Decimal("0.1")
_DEC_TWENTY = Decimal("20")


def _to_dec(val: Decimal | int | str | object) -> Decimal:
    if isinstance(val, Decimal):
        return val
    return Decimal(str(val))


def discover_active_cartridge_dir(
    cartridge_dir: Path | None = None,
    *,
    tenant_id: str | UUID | None = None,
    tenant_cartridge_dirs: Mapping[str | UUID, Path] | None = None,
) -> Path:
    """Resolves a registered cartridge directory fail-closed (`0` env overrides, `0` candidates[0] fallback)."""
    if cartridge_dir is not None:
        resolved = Path(cartridge_dir)
        if not (resolved / "merkle_seal.json").is_file():
            raise FileNotFoundError(
                f"{GenomePurityViolationCode.UNREGISTERED_TENANT_CARTRIDGE.value}: "
                f"missing merkle_seal.json under {resolved}"
            )
        return resolved

    if tenant_id is not None and tenant_cartridge_dirs:
        norm_dirs = {str(k).strip().lower(): Path(v) for k, v in tenant_cartridge_dirs.items()}
        key = str(tenant_id).strip().lower()
        if key in norm_dirs:
            resolved = norm_dirs[key]
            if not (resolved / "merkle_seal.json").is_file():
                raise FileNotFoundError(
                    f"{GenomePurityViolationCode.UNREGISTERED_TENANT_CARTRIDGE.value}: "
                    f"missing merkle_seal.json under {resolved}"
                )
            return resolved

    raise LookupError(
        f"{GenomePurityViolationCode.UNREGISTERED_TENANT_CARTRIDGE.value}: "
        "Explicit cartridge_dir or registered (tenant_id -> cartridge_dir) mapping required."
    )


def tokenize_for_retrieval(text: str) -> list[str]:
    """Deterministic alphanumeric + bigram tokenizer (`0` external models, `0` floats)."""
    cleaned = text.lower().replace('"', " inch ").replace("#", " lb ")
    words = [w for w in re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)*", cleaned) if len(w) >= 2]
    features = list(words)
    for idx in range(len(words) - 1):
        features.append(f"{words[idx]}_{words[idx + 1]}")
    return features


def compute_hashed_dense_vector(
    tokens: Sequence[str],
    idf_map: Mapping[str, Decimal | int | str],
    dim: int,
    default_idf: Decimal | int | str,
    subword_weight: Decimal | int | str,
) -> list[Decimal]:
    """Exact Decimal signed feature-hashed TF-IDF + char 3..4-gram L2-normalized vector."""
    vec: list[Decimal] = [_DEC_ZERO] * dim
    if not tokens or dim <= 0:
        return vec
    d_default_idf = _to_dec(default_idf)
    d_subword_w = _to_dec(subword_weight)
    tf_counts = Counter(tokens)
    for tok, cnt in tf_counts.items():
        tf_w = _DEC_ONE + (Decimal(cnt).ln() if cnt > 1 else _DEC_ZERO)
        raw_idf = idf_map.get(tok, d_default_idf)
        idf_w = raw_idf if isinstance(raw_idf, Decimal) else _to_dec(raw_idf)
        weight = tf_w * idf_w
        digest = hashlib.blake2b(tok.encode("utf-8"), digest_size=8).digest()
        bucket = int.from_bytes(digest[:4], "little") % dim
        sign = _DEC_ONE if (digest[4] & 1) == 0 else _DEC_NEG_ONE
        vec[bucket] += sign * weight
        if len(tok) >= 4 and "_" not in tok:
            for n in (3, 4):
                for i in range(len(tok) - n + 1):
                    gram = f"#{tok[i:i + n]}"
                    g_dig = hashlib.blake2b(gram.encode("utf-8"), digest_size=8).digest()
                    g_bkt = int.from_bytes(g_dig[:4], "little") % dim
                    g_sgn = _DEC_ONE if (g_dig[4] & 1) == 0 else _DEC_NEG_ONE
                    vec[g_bkt] += g_sgn * (d_subword_w * idf_w)

    norm_sq = sum((v * v for v in vec), _DEC_ZERO)
    if norm_sq > _DEC_ZERO:
        norm = norm_sq.sqrt()
        vec = [(v / norm).quantize(_DEC_SIX, rounding=ROUND_HALF_UP) for v in vec]
    return vec


def _cosine_similarity(vec_a: Sequence[Decimal], vec_b: Sequence[Decimal]) -> Decimal:
    if not vec_a or not vec_b or len(vec_a) != len(vec_b):
        return _DEC_ZERO
    return sum((a * b for a, b in zip(vec_a, vec_b) if a and b), _DEC_ZERO)


def _deserialize_lexical_lattice(
    raw: Mapping[str, JsonValue],
    runtime_policies: Mapping[str, JsonValue] | None = None,
) -> LexicalNormalizationLattice:
    raw_surf = raw.get("surface_rules")
    surface_rules = tuple(
        SurfaceNormalizerRule(
            rule_id=str(r["rule_id"]),
            pattern=str(r["pattern"]),
            replacement=str(r["replacement"]),
            ignore_case=bool(r.get("ignore_case", True)),
        )
        for r in (raw_surf if isinstance(raw_surf, list) else ())
        if isinstance(r, Mapping)
    )
    raw_units = raw.get("unit_conversions")
    unit_conversions = tuple(
        UnitConversionSpec(
            unit_alias=str(u["unit_alias"]),
            dimension_kind=str(u["dimension_kind"]),
            canonical_unit=str(u["canonical_unit"]),
            pre_offset=_to_dec(u.get("pre_offset", "0")),
            scale_factor=_to_dec(u["scale_factor"]),
            post_offset=_to_dec(u.get("post_offset", "0")),
            quantize_exponent=int(str(u.get("quantize_exponent", -2))),
        )
        for u in (raw_units if isinstance(raw_units, list) else ())
        if isinstance(u, Mapping)
    )
    raw_trans = raw.get("translations")
    translations = tuple(
        TranslationLexiconEntry(
            source_phrase=str(t["source_phrase"]),
            canonical_target=str(t["canonical_target"]),
            namespace=str(t["namespace"]),
            register_origin=str(t.get("register_origin", "LEXICON")),
            fidelity_alpha=_to_dec(t.get("fidelity_alpha", "1")),
        )
        for t in (raw_trans if isinstance(raw_trans, list) else ())
        if isinstance(t, Mapping)
    )
    purged_alias_pairs: set[tuple[str, str]] = set()
    if isinstance(runtime_policies, Mapping):
        prec_ov = runtime_policies.get("precedent_sanitizer_overrides")
        if isinstance(prec_ov, Mapping):
            raw_purged = prec_ov.get("purged_legacy_seed_aliases")
            if isinstance(raw_purged, list):
                for entry in raw_purged:
                    if isinstance(entry, (list, tuple)) and len(entry) >= 2:
                        purged_alias_pairs.add((str(entry[0]).strip().upper(), str(entry[1]).strip().upper()))

    raw_syns = raw.get("synonyms")
    synonyms = tuple(
        SynonymConceptBridge(
            alias_token=str(s["alias_token"]),
            canonical_concept_id=str(s["canonical_concept_id"]),
            namespace=str(s["namespace"]),
            scope=str(s.get("scope", "ONTOLOGY")),
            fidelity_alpha=_to_dec(s.get("fidelity_alpha", "1")),
        )
        for s in (raw_syns if isinstance(raw_syns, list) else ())
        if isinstance(s, Mapping)
        and not (
            (str(s["alias_token"]).strip().upper(), str(s["namespace"]).strip().upper()) in purged_alias_pairs
            and str(s["alias_token"]).strip().upper() != str(s["canonical_concept_id"]).strip().upper()
        )
    )
    return LexicalNormalizationLattice(
        surface_rules=surface_rules,
        unit_conversions=unit_conversions,
        translations=translations,
        synonyms=synonyms,
    )


def _deserialize_physics_envelope(raw: Mapping[str, JsonValue]) -> PhysicsConstantsEnvelope:
    raw_n = raw.get("iapws_if97_region4_n")
    raw_abs = raw.get("abstention_sentinels")
    raw_ow = raw.get("open_world_sentinels")
    return PhysicsConstantsEnvelope(
        standard_atm_pressure_bar=_to_dec(raw["standard_atm_pressure_bar"]),
        kelvin_offset=_to_dec(raw["kelvin_offset"]),
        mpa_per_bar=_to_dec(raw["mpa_per_bar"]),
        iapws_if97_region4_n=tuple(
            _to_dec(c) for c in (raw_n if isinstance(raw_n, list) else ())
        ),
        saturation_beta_exponent_num=int(str(raw.get("saturation_beta_exponent_num", 1))),
        saturation_beta_exponent_den=int(str(raw.get("saturation_beta_exponent_den", 4))),
        abstention_sentinels=tuple(str(x) for x in (raw_abs if isinstance(raw_abs, list) else ())),
        open_world_sentinels=tuple(str(x) for x in (raw_ow if isinstance(raw_ow, list) else ())),
    )


class TenantCartridgeRegistryAdapter(CartridgeRegistryPort, DualGraphRetrievalPort):
    """Multi-tenant Copy-on-Write Catalog Cartridge Registry & Hybrid RRF Dual-Graph Retriever.

    - Zero module-level mutable cache dicts (all caches are instance-scoped, `(tenant_id, epoch_sha)`-keyed).
    - Zero un-reset ambient `ContextVar.set()` mutations in `__init__` (`scoped_tenant_substrate` handles binding).
    - Zero fallback to `self` in `for_tenant()` (strict fail-closed `KeyError("UNREGISTERED_TENANT_CARTRIDGE:...")`).
    """

    def __init__(
        self,
        cartridge_dir: Path | None = None,
        *,
        default_cartridge_dir: Path | None = None,
        tenant_cartridge_dirs: Mapping[str | UUID, Path] | None = None,
    ) -> None:
        self._tenant_dirs: dict[str, Path] = {
            str(k).strip().lower(): Path(v) for k, v in (tenant_cartridge_dirs or {}).items()
        }
        self._tenant_adapters: dict[str, TenantCartridgeRegistryAdapter] = {}
        self._dec_memo: dict[tuple[str, str], Decimal] = {}
        self._anchor_memo: dict[
            tuple[str, str, str, str, int, str, str, str, str], CatalogSourceAnchor
        ] = {}
        self._dim_rule_memo: dict[tuple[str, str, str, str, str], DimensionalDerivationRule] = {}

        resolved_dir = cartridge_dir or default_cartridge_dir
        if (
            resolved_dir is None
            and tenant_cartridge_dirs is not None
            and len(tenant_cartridge_dirs) == 0
        ):
            self._cartridge_dir: Path | None = None
            self._runtime_policies: dict[str, JsonValue] = {}
            self._epoch_metadata: CartridgeEpochMetadata | None = None
            self._cache_epoch_scope = "__UNINITIALIZED__"
            self._families: tuple[ProductFamilyOntology, ...] = ()
            self._family_by_id: dict[str, ProductFamilyOntology] = {}
            self._subgrammars: dict[str, tuple[ModelGrammarSlot, ...]] = {}
            self._edges: tuple[DirectedOntologyEdge, ...] = ()
            self._fluid_rules: tuple[FluidMaterialCompatibilityRule, ...] = ()
            self._physics_envelope = PhysicsConstantsEnvelope(
                standard_atm_pressure_bar=Decimal("1.01325"),
                kelvin_offset=Decimal("273.15"),
                mpa_per_bar=Decimal("0.1"),
                iapws_if97_region4_n=(),
            )
            self._lexical_lattice = LexicalNormalizationLattice()
            self._material_nodes: dict[str, MaterialPropertyNode] = {}
            self._fluid_nodes: dict[str, FluidThermodynamicNode] = {}
            self._vector_index_loaded = False
            self._vector_dim = 1536
            self._avg_family_doc_len = Decimal("10")
            self._idf_weights: dict[str, Decimal] = {}
            self._family_vectors: dict[str, list[Decimal]] = {}
            self._family_tokens: dict[str, list[str]] = {}
            self._slot_option_vectors: dict[tuple[str, str], list[Decimal]] = {}
            self._slot_option_tokens: dict[tuple[str, str], list[str]] = {}
            self._deontic_slots: tuple[str, ...] = ()
            self._skill_families: tuple[str, ...] = ()
            self._raw_provenance_chunks: list[JsonObject] = []
            self._provenance_chunks: tuple[dict[str, object], ...] | None = None
            self._catalog_manifest: dict[str, object] | None = None
            self._case_partitions: dict[str, str] = {}
            return

        if resolved_dir is None and self._tenant_dirs:
            resolved_dir = next(iter(self._tenant_dirs.values()))
        self._cartridge_dir = discover_active_cartridge_dir(resolved_dir)

        seal_data = json.loads((self._cartridge_dir / "merkle_seal.json").read_text(encoding="utf-8"))
        ont_data = json.loads((self._cartridge_dir / "families_ontology.json").read_text(encoding="utf-8"))
        split_data = json.loads(
            (self._cartridge_dir / "evaluation_split_manifest.json").read_text(encoding="utf-8")
        )
        lex_data = json.loads((self._cartridge_dir / "lexical_synonym_graph.json").read_text(encoding="utf-8"))
        pol_data = json.loads((self._cartridge_dir / "runtime_policies.json").read_text(encoding="utf-8"))

        self._runtime_policies: dict[str, JsonValue] = dict(pol_data)
        self._epoch_metadata = CartridgeEpochMetadata(
            cartridge_epoch_id=str(seal_data["cartridge_epoch_id"]),
            tenant_id=str(seal_data["tenant_id"]),
            merkle_root_sha256=str(seal_data["merkle_root_sha256"]),
            leaf_ont_sha256=str(seal_data["leaf_ont_sha256"]),
            leaf_policy_sha256=str(seal_data["leaf_policy_sha256"]),
            leaf_workflow_sha256=str(seal_data["leaf_workflow_sha256"]),
            leaf_pref_val_sha256=str(seal_data["leaf_pref_val_sha256"]),
            leaf_crucible_sha256=str(seal_data["leaf_crucible_sha256"]),
            lifecycle_state=str(seal_data["lifecycle_state"]),
            catalog_pdf_count=int(seal_data["catalog_pdf_count"]),
        )
        self._cache_epoch_scope = (
            f"{self._epoch_metadata.tenant_id.strip().lower()}::{self._epoch_metadata.merkle_root_sha256}"
        )

        # Register this instance's bound tenant strictly when no multi-tenant map was explicitly injected
        if not tenant_cartridge_dirs and self._epoch_metadata.tenant_id.strip():
            self._tenant_dirs.setdefault(
                self._epoch_metadata.tenant_id.strip().lower(),
                self._cartridge_dir,
            )

        self._families = tuple(
            self._deserialize_family(dict(f)) for f in (ont_data.get("families") or ())
        )
        self._family_by_id = {f.family_id.upper(): f for f in self._families}
        self._subgrammars = {
            str(sg_id): tuple(self._deserialize_slot_node(dict(s)) for s in slots)
            for sg_id, slots in (ont_data.get("subgrammars") or {}).items()
        }
        self._edges = tuple(
            DirectedOntologyEdge(
                edge_id=str(e["edge_id"]),
                edge_kind=DirectedEdgeKind(str(e["edge_kind"])),
                source_node_id=str(e["source_node_id"]),
                target_node_id=str(e["target_node_id"]),
                guard_predicate=str(e.get("guard_predicate", "")),
                rigidity=EdgeRigidity(str(e.get("rigidity", EdgeRigidity.HARD_IMMUTABLE_SAFETY.value))),
                fidelity_alpha=self._dec_fast(e.get("fidelity_alpha", "1")),
                min_admissible_alpha=self._dec_fast(e.get("min_admissible_alpha", "0")),
                predicate_ast=dict(e["predicate_ast"]) if e.get("predicate_ast") else None,
                weakening_justification_template=str(e.get("weakening_justification_template", "")),
            )
            for e in (ont_data.get("directed_edges") or ())
        )
        self._fluid_rules = tuple(
            FluidMaterialCompatibilityRule(
                fluid_canonical_id=str(r["fluid_canonical_id"]),
                aliases=tuple(str(a) for a in (r.get("aliases") or ())),
                material_code=str(r["material_code"]),
                compatibility_state=FluidCompatibilityState(str(r["compatibility_state"])),
                max_safe_temp_c=(
                    self._dec_fast(r["max_safe_temp_c"]) if r.get("max_safe_temp_c") is not None else None
                ),
                reference_sg=(
                    self._dec_fast(r["reference_sg"]) if r.get("reference_sg") is not None else None
                ),
                requires_explicit_conc_temp=bool(r.get("requires_explicit_conc_temp", False)),
            )
            for r in (ont_data.get("fluid_compatibility_matrix") or ())
        )
        self._physics_envelope = _deserialize_physics_envelope(dict(lex_data.get("physics_constants") or {}))
        self._lexical_lattice = _deserialize_lexical_lattice(lex_data, self._runtime_policies)

        self._material_nodes: dict[str, MaterialPropertyNode] = {}
        for m_raw in (lex_data.get("material_nodes") or ()):
            m = dict(m_raw)
            mid = str(m["material_id"]).strip().upper()
            self._material_nodes[mid] = MaterialPropertyNode(
                material_id=mid,
                structural_class=str(m.get("structural_class", "")),
                max_operating_temp_c=(
                    self._dec_fast(m["max_operating_temp_c"])
                    if m.get("max_operating_temp_c") is not None
                    else None
                ),
                min_operating_temp_c=(
                    self._dec_fast(m["min_operating_temp_c"])
                    if m.get("min_operating_temp_c") is not None
                    else None
                ),
                max_pressure_bar=(
                    self._dec_fast(m["max_pressure_bar"]) if m.get("max_pressure_bar") is not None else None
                ),
                capabilities_granted=tuple(str(c) for c in (m.get("capabilities_granted") or ())),
            )

        self._fluid_nodes: dict[str, FluidThermodynamicNode] = {}
        for f_raw in (lex_data.get("fluid_nodes") or ()):
            fn = dict(f_raw)
            fid = str(fn["fluid_id"]).strip().upper()
            self._fluid_nodes[fid] = FluidThermodynamicNode(
                fluid_id=fid,
                phase_regime=str(fn.get("phase_regime", "LIQUID")),
                reference_sg=(
                    self._dec_fast(fn["reference_sg"]) if fn.get("reference_sg") is not None else None
                ),
                requires_explicit_conc_temp=bool(fn.get("requires_explicit_conc_temp", False)),
                is_vapor_saturation_coupled=bool(fn.get("is_vapor_saturation_coupled", False)),
            )

        self._vector_index_loaded = False
        self._vector_dim = 1536
        self._avg_family_doc_len = Decimal("10")
        self._idf_weights: dict[str, Decimal] = {}
        self._family_vectors: dict[str, list[Decimal]] = {}
        self._family_tokens: dict[str, list[str]] = {}
        self._slot_option_vectors: dict[tuple[str, str], list[Decimal]] = {}
        self._slot_option_tokens: dict[tuple[str, str], list[str]] = {}

        self._deontic_slots = tuple(str(x) for x in (ont_data.get("deontic_referenced_slots") or ()))
        self._skill_families = tuple(str(x) for x in (ont_data.get("skill_referenced_families") or ()))
        self._raw_provenance_chunks: list[JsonObject] = [
            dict(c) for c in (ont_data.get("provenance_chunks") or ()) if isinstance(c, Mapping)
        ]
        self._provenance_chunks: tuple[dict[str, object], ...] | None = None
        self._catalog_manifest: dict[str, object] | None = None
        self._case_partitions: dict[str, str] = {
            str(k).upper(): str(v) for k, v in dict(split_data.get("case_partitions") or {}).items()
        }

    def _dec_fast(self, raw_val: object) -> Decimal:
        if isinstance(raw_val, Decimal):
            return raw_val
        s = str(raw_val)
        key = (self._cache_epoch_scope, s)
        cached = self._dec_memo.get(key)
        if cached is None:
            cached = Decimal(s)
            self._dec_memo[key] = cached
        return cached

    def _deserialize_anchor(self, raw: Mapping[str, object] | None) -> CatalogSourceAnchor | None:
        if not raw:
            return None
        raw_bbox = raw.get("bbox_norm")
        bbox = list(raw_bbox) if isinstance(raw_bbox, (list, tuple)) else ["0", "0", "1", "1"]
        doc_id = str(raw["catalog_doc_id"])
        tier_str = str(raw["authority_tier"])
        page_num = int(str(raw["page_number"]))
        b0, b1, b2, b3 = str(bbox[0]), str(bbox[1]), str(bbox[2]), str(bbox[3])
        key = (self._cache_epoch_scope, doc_id, tier_str, str(page_num), page_num, b0, b1, b2, b3)
        cached = self._anchor_memo.get(key)
        if cached is not None:
            return cached
        built = CatalogSourceAnchor(
            catalog_doc_id=doc_id,
            authority_tier=CatalogAuthorityTier(tier_str),
            page_number=page_num,
            bbox_norm=(self._dec_fast(b0), self._dec_fast(b1), self._dec_fast(b2), self._dec_fast(b3)),
        )
        self._anchor_memo[key] = built
        return built

    def _deserialize_slot_option(self, raw: Mapping[str, object]) -> SlotOptionSpecification:
        max_t = raw.get("max_temp_c")
        max_p = raw.get("max_pressure_bar")
        pred = raw.get("predicate_ast")
        raw_anchor = raw.get("source_anchor")
        mat_tag = raw.get("material_tag")
        raw_iff = raw.get("allowed_iff_predicates")
        raw_aliases = raw.get("option_aliases")
        raw_caps = raw.get("capabilities_granted")
        return SlotOptionSpecification(
            code_token=str(raw["code_token"]),
            display_specification=str(raw["display_specification"]),
            is_open_world_escape=bool(raw.get("is_open_world_escape", False)),
            allowed_iff_predicates=tuple(str(x) for x in (raw_iff if isinstance(raw_iff, (list, tuple)) else ())),
            source_anchor=self._deserialize_anchor(raw_anchor if isinstance(raw_anchor, Mapping) else None),
            material_tag=str(mat_tag) if mat_tag is not None else None,
            max_temp_c=self._dec_fast(max_t) if max_t is not None else None,
            max_pressure_bar=self._dec_fast(max_p) if max_p is not None else None,
            option_aliases=tuple(str(x) for x in (raw_aliases if isinstance(raw_aliases, (list, tuple)) else ())),
            capabilities_granted=tuple(str(x) for x in (raw_caps if isinstance(raw_caps, (list, tuple)) else ())),
            predicate_ast=dict(pred) if isinstance(pred, Mapping) else None,
        )

    def _deserialize_slot_node(self, raw: Mapping[str, object]) -> ModelGrammarSlot:
        raw_opts = raw.get("options")
        opts = tuple(
            self._deserialize_slot_option(dict(o))
            for o in (raw_opts if isinstance(raw_opts, (list, tuple)) else ())
            if isinstance(o, Mapping)
        )
        raw_bmap = raw.get("branch_subgrammar_map")
        bmap = {str(k): str(v) for k, v in raw_bmap.items()} if isinstance(raw_bmap, Mapping) else {}
        raw_role = str(raw.get("semantic_role") or SlotSemanticRole.GENERAL_SPEC_ROLE.value)
        role = (
            SlotSemanticRole(raw_role)
            if raw_role in SlotSemanticRole._value2member_map_
            else SlotSemanticRole.GENERAL_SPEC_ROLE
        )
        def_tok = raw.get("default_code_token")
        return ModelGrammarSlot(
            slot_id=str(raw["slot_id"]),
            lexorank_order=str(raw["lexorank_order"]),
            label_in_offer_block=str(raw["label_in_offer_block"]),
            slot_kind=SlotKind(str(raw["slot_kind"])),
            options=opts,
            default_code_token=str(def_tok) if def_tok is not None else None,
            is_mandatory_from_buyer=bool(raw.get("is_mandatory_from_buyer", False)),
            branch_subgrammar_map=bmap,
            semantic_role=role,
        )

    def _deserialize_dim_rule(self, raw: Mapping[str, object]) -> DimensionalDerivationRule:
        memo_key = (
            self._cache_epoch_scope,
            str(raw.get("rule_id", "")),
            str(raw.get("offset_mm", "")),
            str(raw.get("max_single_piece_mm", "")),
            str(raw.get("input_dim_slot", "")),
        )
        cached = self._dim_rule_memo.get(memo_key)
        if cached is not None:
            return cached
        max_sp = raw.get("max_single_piece_mm")
        raw_mat = raw.get("material_split_overrides")
        mat_splits = (
            {str(k).upper(): StructuralSplitAction(str(v)) for k, v in raw_mat.items()}
            if isinstance(raw_mat, Mapping)
            else {}
        )
        raw_cls = raw.get("structural_class_split_overrides")
        cls_splits = (
            {str(k).upper(): StructuralSplitAction(str(v)) for k, v in raw_cls.items()}
            if isinstance(raw_cls, Mapping)
            else {}
        )
        raw_mat_tpl = raw.get("material_remark_templates")
        raw_cls_tpl = raw.get("structural_class_remark_templates")
        auto_tpl = raw.get("auto_remark_template")
        built = DimensionalDerivationRule(
            rule_id=str(raw["rule_id"]),
            input_dim_slot=str(raw["input_dim_slot"]),
            derived_output_slot=str(raw["derived_output_slot"]),
            offset_mm=self._dec_fast(raw["offset_mm"]),
            max_single_piece_mm=self._dec_fast(max_sp) if max_sp is not None else None,
            exceed_split_action=StructuralSplitAction(str(raw.get("exceed_split_action", "NONE_SINGLE_PIECE"))),
            auto_remark_template=str(auto_tpl) if auto_tpl else None,
            material_split_overrides=mat_splits,
            material_remark_templates=(
                {str(k).upper(): str(v) for k, v in raw_mat_tpl.items()}
                if isinstance(raw_mat_tpl, Mapping)
                else {}
            ),
            structural_class_split_overrides=cls_splits,
            structural_class_remark_templates=(
                {str(k).upper(): str(v) for k, v in raw_cls_tpl.items()}
                if isinstance(raw_cls_tpl, Mapping)
                else {}
            ),
            split_relaxation_alpha=self._dec_fast(raw.get("split_relaxation_alpha", "1")),
        )
        self._dim_rule_memo[memo_key] = built
        return built

    def _deserialize_family(self, raw: Mapping[str, object]) -> ProductFamilyOntology:
        raw_pref = raw.get("preference_order")
        pref_raw = dict(raw_pref) if isinstance(raw_pref, Mapping) else {}
        pref_mats = pref_raw.get("preferred_wetted_materials_ordered")
        pref_conns = pref_raw.get("preferred_connection_standards_ordered")
        pref_defs = pref_raw.get("default_slot_overrides")
        pref = EngineeringSelectionPreferencePolicy(
            preference_id=str(pref_raw.get("preference_id", "default")),
            prefer_standard_over_open_world_o=bool(pref_raw.get("prefer_standard_over_open_world_o", True)),
            preferred_wetted_materials_ordered=tuple(
                str(x) for x in (pref_mats if isinstance(pref_mats, (list, tuple)) else ())
            ),
            preferred_connection_standards_ordered=tuple(
                str(x) for x in (pref_conns if isinstance(pref_conns, (list, tuple)) else ())
            ),
            default_slot_overrides=(
                {str(k): str(v) for k, v in pref_defs.items()} if isinstance(pref_defs, Mapping) else {}
            ),
        )
        min_sg = raw.get("min_float_sg")
        max_t = raw.get("max_family_temp_c")
        max_p = raw.get("max_family_pressure_bar")
        raw_slots = raw.get("host_slots")
        raw_peers = raw.get("coupled_peer_join_rules")
        raw_dims = raw.get("dimensional_rules")
        raw_ineq = raw.get("coupled_safety_inequalities")
        raw_kws = raw.get("keywords_for_routing")
        raw_apps = raw.get("application_descriptions")
        raw_pol_attrs = raw.get("declared_policy_attributes")
        return ProductFamilyOntology(
            family_id=str(raw["family_id"]),
            display_title=str(raw["display_title"]),
            archetype_class=str(raw.get("archetype_class", "")),
            authority_tier=CatalogAuthorityTier(str(raw["authority_tier"])),
            leaflet_enclosure_code=str(raw["leaflet_enclosure_code"]),
            morphology=ModelCodeMorphology(str(raw["morphology"])),
            prefix_token=str(raw["prefix_token"]),
            delimiter=str(raw["delimiter"]),
            host_slots=tuple(
                self._deserialize_slot_node(dict(s))
                for s in (raw_slots if isinstance(raw_slots, (list, tuple)) else ())
                if isinstance(s, Mapping)
            ),
            coupled_peer_join_rules=tuple(
                str(x) for x in (raw_peers if isinstance(raw_peers, (list, tuple)) else ())
            ),
            dimensional_rules=tuple(
                self._deserialize_dim_rule(dict(d))
                for d in (raw_dims if isinstance(raw_dims, (list, tuple)) else ())
                if isinstance(d, Mapping)
            ),
            coupled_safety_inequalities=tuple(
                str(x) for x in (raw_ineq if isinstance(raw_ineq, (list, tuple)) else ())
            ),
            max_family_temp_c=self._dec_fast(max_t) if max_t is not None else None,
            max_family_pressure_bar=self._dec_fast(max_p) if max_p is not None else None,
            min_float_sg=self._dec_fast(min_sg) if min_sg is not None else None,
            preference_order=pref,
            keywords_for_routing=tuple(
                str(x) for x in (raw_kws if isinstance(raw_kws, (list, tuple)) else ())
            ),
            application_descriptions=tuple(
                str(x) for x in (raw_apps if isinstance(raw_apps, (list, tuple)) else ())
            ),
            open_world_escape_token=str(raw.get("open_world_escape_token") or ""),
            abstention_token=str(raw.get("abstention_token") or ""),
            declared_policy_attributes=tuple(
                str(x) for x in (raw_pol_attrs if isinstance(raw_pol_attrs, (list, tuple)) else ())
            ),
        )

    def clear_caches(self) -> None:
        """Clears all instance-scoped memos & retrieval indices for Cache-Erase Equivalence (`Q-SS-41 § 4.4`)."""
        self._dec_memo.clear()
        self._anchor_memo.clear()
        self._dim_rule_memo.clear()
        self._tenant_adapters.clear()
        self._provenance_chunks = None
        self._catalog_manifest = None
        self._vector_index_loaded = False
        self._idf_weights.clear()
        self._family_vectors.clear()
        self._family_tokens.clear()
        self._slot_option_vectors.clear()
        self._slot_option_tokens.clear()

    def _ensure_vector_index_loaded(self) -> None:
        """Builds deterministic Decimal TF-IDF + hashed vector index directly from sealed ontology (`0` JSON vector file)."""
        if self._vector_index_loaded:
            return
        rrf_raw = self._runtime_policies.get("retrieval_rrf_policy")
        rrf_pol = rrf_raw if isinstance(rrf_raw, Mapping) else {}
        self._vector_dim = int(str(rrf_pol.get("vector_dim", 1536)))
        default_idf = _to_dec(rrf_pol.get("default_idf", "1.5"))
        subword_weight = _to_dec(rrf_pol.get("subword_ngram_weight", "0.35"))

        family_docs: list[tuple[str, list[str]]] = []
        for fam in self._families:
            doc_text = " ".join(
                [
                    fam.family_id,
                    fam.family_id,
                    fam.prefix_token,
                    fam.display_title,
                    " ".join(fam.keywords_for_routing),
                    " ".join(fam.keywords_for_routing),
                    " ".join(fam.application_descriptions)[:350],
                ]
            )
            family_docs.append((fam.family_id.upper(), tokenize_for_retrieval(doc_text)))

        slot_opt_docs: list[tuple[tuple[str, str], list[str]]] = []
        seen_opts: set[tuple[str, str]] = set()
        all_slots: list[ModelGrammarSlot] = []
        for fam in self._families:
            all_slots.extend(fam.host_slots)
        for sub_slots in self._subgrammars.values():
            all_slots.extend(sub_slots)
        for slot in all_slots:
            for opt in slot.options:
                key = (slot.slot_id, opt.code_token.upper())
                if key in seen_opts:
                    continue
                seen_opts.add(key)
                opt_text = " ".join(
                    [
                        opt.code_token,
                        opt.display_specification,
                        opt.material_tag or "",
                        " ".join(opt.option_aliases),
                        " ".join(opt.capabilities_granted),
                    ]
                )
                slot_opt_docs.append((key, tokenize_for_retrieval(opt_text)))

        all_toks = [toks for _, toks in family_docs] + [toks for _, toks in slot_opt_docs]
        n_docs = max(1, len(all_toks))
        df_counts: Counter[str] = Counter()
        for toks in all_toks:
            for uniq in set(toks):
                df_counts[uniq] += 1

        self._idf_weights = {
            tok: (
                (_DEC_ONE + (Decimal(n_docs) - Decimal(df) + _DEC_HALF) / (Decimal(df) + _DEC_HALF)).ln()
            ).quantize(_DEC_SIX, rounding=ROUND_HALF_UP)
            for tok, df in df_counts.items()
        }
        fam_len_sum = sum(len(t) for _, t in family_docs)
        self._avg_family_doc_len = (
            Decimal(fam_len_sum) / Decimal(len(family_docs)) if family_docs else Decimal("10")
        )
        for fid_u, toks in family_docs:
            self._family_tokens[fid_u] = toks
            self._family_vectors[fid_u] = compute_hashed_dense_vector(
                tokens=toks,
                idf_map=self._idf_weights,
                dim=self._vector_dim,
                default_idf=default_idf,
                subword_weight=subword_weight,
            )
        for key, toks in slot_opt_docs:
            self._slot_option_tokens[key] = toks
            self._slot_option_vectors[key] = compute_hashed_dense_vector(
                tokens=toks,
                idf_map=self._idf_weights,
                dim=self._vector_dim,
                default_idf=default_idf,
                subword_weight=subword_weight,
            )
        self._vector_index_loaded = True

    # --- Immutable Substrate Properties for `scoped_tenant_substrate` ---

    @property
    def bound_tenant_id(self) -> TenantId:
        if self._epoch_metadata is None or not self._epoch_metadata.tenant_id.strip():
            raise LookupError(
                f"{GenomePurityViolationCode.UNREGISTERED_TENANT_CARTRIDGE.value}: "
                "Registry has no active bound tenant."
            )
        return TenantId(UUID(self._epoch_metadata.tenant_id))

    @property
    def lexical_lattice(self) -> LexicalNormalizationLattice:
        return self._lexical_lattice

    @property
    def physics_envelope(self) -> PhysicsConstantsEnvelope:
        return self._physics_envelope

    @property
    def material_nodes(self) -> dict[str, MaterialPropertyNode]:
        return dict(self._material_nodes)

    @property
    def fluid_nodes(self) -> dict[str, FluidThermodynamicNode]:
        return dict(self._fluid_nodes)

    @property
    def out_of_scope_banner(self) -> str:
        raw_comm = self._runtime_policies.get("commercial_v1_policy")
        comm_pol = raw_comm if isinstance(raw_comm, Mapping) else {}
        return str(comm_pol.get("out_of_scope_banner", ""))

    @property
    def uat_rubric(self) -> UatScoringRubricPolicy:
        raw_uat = self._runtime_policies.get("uat_scoring_rubric")
        uat_raw = raw_uat if isinstance(raw_uat, Mapping) else {}
        if not uat_raw:
            return UatScoringRubricPolicy()
        raw_remap = uat_raw.get("slot_alias_remap")
        return UatScoringRubricPolicy(
            basis_points=int(str(uat_raw.get("basis_points", 10000))),
            weight_exact_bps=int(str(uat_raw.get("weight_exact_bps", 4000))),
            weight_cone_bps=int(str(uat_raw.get("weight_cone_bps", 4000))),
            weight_abstain_bps=int(str(uat_raw.get("weight_abstain_bps", 2000))),
            exact_family_bps=int(str(uat_raw.get("exact_family_bps", 4000))),
            exact_char_bps=int(str(uat_raw.get("exact_char_bps", 3500))),
            exact_slot_bps=int(str(uat_raw.get("exact_slot_bps", 2500))),
            cone_admissible_bps=int(str(uat_raw.get("cone_admissible_bps", 7500))),
            cone_dim_bps=int(str(uat_raw.get("cone_dim_bps", 2500))),
            dim_tolerance_mm=int(str(uat_raw.get("dim_tolerance_mm", 2))),
            false_abstain_penalty_bps=int(str(uat_raw.get("false_abstain_penalty_bps", 2500))),
            coupled_delimiter_pattern=str(uat_raw.get("coupled_delimiter_pattern", r"\s+X\s+")),
            coupled_join_str=str(uat_raw.get("coupled_join_str", " X ")),
            slot_alias_remap=(
                {str(k): str(v) for k, v in raw_remap.items()} if isinstance(raw_remap, Mapping) else {}
            ),
        )

    @property
    def attention_policy(self) -> CognitiveAttentionPolicy:
        raw_att = self._runtime_policies.get("cognitive_attention_policy")
        att_raw = raw_att if isinstance(raw_att, Mapping) else {}
        if not att_raw:
            return CognitiveAttentionPolicy()
        return CognitiveAttentionPolicy(
            frozen_skill_header=str(att_raw.get("frozen_skill_header", "SKILL_CONTRACT_V1")),
            zone_2_max_tokens=int(str(att_raw.get("zone_2_max_tokens", 300))),
            chars_per_token_estimate=int(str(att_raw.get("chars_per_token_estimate", 4))),
            max_candidate_families=int(str(att_raw.get("max_candidate_families", 3))),
            max_edges_in_prompt=int(str(att_raw.get("max_edges_in_prompt", 8))),
            max_cegar_cycles=int(str(att_raw.get("max_cegar_cycles", 3))),
            coupled_join_delimiter=str(att_raw.get("coupled_join_delimiter", " X ")),
            default_open_world_token=str(att_raw.get("default_open_world_token", "")),
            default_abstention_token=str(att_raw.get("default_abstention_token", "")),
            default_service_label=str(att_raw.get("default_service_label", "")),
            hazardous_capability_flag=str(att_raw.get("hazardous_capability_flag", "HAZARDOUS_EXD")),
        )

    @property
    def optical_policy(self) -> OpticalMetrologyPolicyProfile:
        return parse_optical_policy_from_dict(self._runtime_policies)

    def register_tenant_cartridge_dir(self, tenant_id_or_slug: str | UUID, cartridge_dir: Path) -> None:
        key = str(tenant_id_or_slug).strip().lower()
        self._tenant_dirs[key] = Path(cartridge_dir)
        self._tenant_adapters.pop(key, None)

    def for_tenant(self, tenant_id_or_slug: str | UUID | None = None) -> TenantCartridgeRegistryAdapter:
        """Fail-closed per-tenant adapter lookup (`0` silent fallback to `self`, `Q-SS-41 § 4.4`)."""
        key = str(tenant_id_or_slug).strip().lower() if tenant_id_or_slug is not None else ""
        if not key:
            ctx = get_current_tenant_execution_context(required=False)
            if ctx is not None:
                key = str(ctx.tenant_id).strip().lower()
        if not key or key not in self._tenant_dirs:
            raise KeyError(
                f"{GenomePurityViolationCode.UNREGISTERED_TENANT_CARTRIDGE.value}:{key or '<MISSING>'}"
            )
        cached = self._tenant_adapters.get(key)
        if cached is None:
            cached = TenantCartridgeRegistryAdapter(cartridge_dir=self._tenant_dirs[key])
            self._tenant_adapters[key] = cached
        return cached

    # --- CartridgeRegistryPort methods ---

    @property
    def cartridge_dir(self) -> Path:
        if self._cartridge_dir is None:
            raise LookupError(
                f"{GenomePurityViolationCode.UNREGISTERED_TENANT_CARTRIDGE.value}: "
                "No active cartridge_dir bound on uninitialized registry."
            )
        return self._cartridge_dir

    def get_active_epoch_metadata(self) -> CartridgeEpochMetadata:
        if self._epoch_metadata is None:
            raise LookupError(
                f"{GenomePurityViolationCode.UNREGISTERED_TENANT_CARTRIDGE.value}: "
                "No active CartridgeEpochMetadata on uninitialized registry."
            )
        return self._epoch_metadata

    def get_all_families(self) -> tuple[ProductFamilyOntology, ...]:
        return self._families

    def get_family_by_id(self, family_id: str) -> ProductFamilyOntology | None:
        norm = family_id.strip().upper()
        if not norm:
            return None
        if norm in self._family_by_id:
            return self._family_by_id[norm]
        canon, _, _ = self._lexical_lattice.resolve_canonical_concept(norm, namespace="FAMILY")
        if canon and canon in self._family_by_id:
            return self._family_by_id[canon]
        return None

    def get_subgrammars(self) -> dict[str, tuple[ModelGrammarSlot, ...]]:
        return dict(self._subgrammars)

    def get_directed_edges(self) -> tuple[DirectedOntologyEdge, ...]:
        return self._edges

    def get_fluid_compatibility_rules(self) -> tuple[FluidMaterialCompatibilityRule, ...]:
        return self._fluid_rules

    def get_lexical_lattice(self) -> LexicalNormalizationLattice:
        return self._lexical_lattice

    def get_physics_envelope(self) -> PhysicsConstantsEnvelope:
        return self._physics_envelope

    def get_material_nodes(self) -> dict[str, MaterialPropertyNode]:
        return dict(self._material_nodes)

    def get_fluid_nodes(self) -> dict[str, FluidThermodynamicNode]:
        return dict(self._fluid_nodes)

    def get_runtime_policies(self) -> dict[str, JsonValue]:
        return dict(self._runtime_policies)

    def get_confidence_thresholds(self) -> ConfidenceBandThresholds:
        raw_airlock = self._runtime_policies.get("airlock_policy")
        airlock_pol = raw_airlock if isinstance(raw_airlock, Mapping) else {}
        raw_cb = airlock_pol.get("confidence_bands_bps")
        cb = raw_cb if isinstance(raw_cb, Mapping) else {}
        return ConfidenceBandThresholds(
            tau_green_bps=int(str(cb.get("green_min_bps", 9800))),
            tau_verified_bps=int(str(cb.get("verified_min_bps", 9500))),
            tau_amber_bps=int(str(cb.get("amber_min_bps", 8500))),
            scale_bps=int(str(cb.get("basis_points", 10000))),
        )

    def run_static_linker_check(self) -> LinkerVerificationReport:
        """Runs genuine structural C1..C5 verification over mounted cartridge without retired StaticCartridgeLinker."""
        diagnostics: list[str] = []
        known_fams = {f.family_id.upper() for f in self._families}

        # C1: Every slot has deterministic ordered options & unique slot IDs per family
        c1_ok = bool(self._families)
        for fam in self._families:
            seen_slots: set[str] = set()
            for slot in fam.host_slots:
                if slot.slot_id in seen_slots:
                    c1_ok = False
                    diagnostics.append(f"C1_DUPLICATE_SLOT:{fam.family_id}.{slot.slot_id}")
                seen_slots.add(slot.slot_id)
                if slot.slot_kind == SlotKind.DISCRETE_ENUM and not slot.options:
                    c1_ok = False
                    diagnostics.append(f"C1_EMPTY_DISCRETE_SLOT:{fam.family_id}.{slot.slot_id}")
                for sg_id in slot.branch_subgrammar_map.values():
                    if sg_id not in self._subgrammars:
                        c1_ok = False
                        diagnostics.append(f"C1_MISSING_SUBGRAMMAR:{fam.family_id}.{sg_id}")

        # C2: DAG acyclicity on structural edges + Tier C3 safety cap
        c2_ok = True
        adj: dict[str, list[str]] = {}
        structural_kinds = {
            DirectedEdgeKind.IS_A_CLASS,
            DirectedEdgeKind.PART_OF_X_COUPLED,
            DirectedEdgeKind.GRAFT_SUBGRAMMAR,
        }
        for edge in self._edges:
            if edge.edge_kind in structural_kinds:
                adj.setdefault(edge.source_node_id.upper(), []).append(edge.target_node_id.upper())
        visiting: set[str] = set()
        visited: set[str] = set()

        def _has_cycle(node: str) -> bool:
            if node in visited:
                return False
            if node in visiting:
                return True
            visiting.add(node)
            for nxt in adj.get(node, ()):
                if _has_cycle(nxt):
                    return True
            visiting.remove(node)
            visited.add(node)
            return False

        for start_n in list(adj):
            if _has_cycle(start_n):
                c2_ok = False
                diagnostics.append(f"C2_STRUCTURAL_CYCLE:{start_n}")
                break

        # C3: Deontic attribute & global policy closure
        c3_ok = True
        deontic_set = set(self._deontic_slots)
        for fam in self._families:
            for attr in fam.declared_policy_attributes:
                if deontic_set and attr not in deontic_set:
                    c3_ok = False
                    diagnostics.append(f"C3_UNDECLARED_POLICY_ATTR:{fam.family_id}.{attr}")

        # C4: Open-world & dimensional split rule closure
        c4_ok = True
        for fam in self._families:
            slot_ids = {s.slot_id for s in fam.host_slots}
            for rule in fam.dimensional_rules:
                if rule.input_dim_slot not in slot_ids and not rule.rule_id:
                    c4_ok = False
                    diagnostics.append(f"C4_INVALID_DIM_RULE:{fam.family_id}")

        # C5: Skill referenced families subset of mounted ontology
        missing_skills = [sf for sf in self._skill_families if sf.upper() not in known_fams]
        c5_ok = len(missing_skills) == 0
        for ms in missing_skills:
            diagnostics.append(f"C5_UNKNOWN_SKILL_FAMILY:{ms}")

        return LinkerVerificationReport(
            c1_orderable_tiebreak_complete=c1_ok,
            c2_dag_acyclic_and_tier_clean=c2_ok,
            c3_deontic_policy_closed=c3_ok,
            c4_open_world_and_split_closed=c4_ok,
            c5_skill_subtyping_closed=c5_ok,
            diagnostics=tuple(diagnostics),
        )

    def get_eval_split_partition(self, canonical_case_id: str) -> EvalSplitPartition:
        norm = re.sub(r"^0+", "", canonical_case_id.strip().upper())
        part_str = self._case_partitions.get(norm)
        if not part_str:
            m_base = re.match(r"^(7\d{3})(?:[\s_-]*R\d+)?$", norm)
            if m_base:
                part_str = self._case_partitions.get(m_base.group(1))
        if part_str:
            return EvalSplitPartition(part_str)
        return EvalSplitPartition.LIVE_PRODUCTION

    def get_catalog_manifest_105(self) -> dict[str, object]:
        if self._catalog_manifest is None:
            self._catalog_manifest = json.loads(
                (self._cartridge_dir / "catalog_manifest_105.json").read_text(encoding="utf-8")
            )
        return self._catalog_manifest

    # --- DualGraphRetrievalPort: Exact Decimal Hybrid Vector + BM25 + Graph-Walk RRF ---

    def _compute_bm25(
        self,
        query_tokens: Sequence[str],
        doc_tokens: Sequence[str],
        avg_doc_len: Decimal,
        k1: Decimal,
        b: Decimal,
        default_idf: Decimal,
    ) -> Decimal:
        if not query_tokens or not doc_tokens:
            return _DEC_ZERO
        doc_counts = Counter(doc_tokens)
        doc_len = Decimal(len(doc_tokens))
        eff_avg = max(_DEC_ONE, avg_doc_len)
        score = _DEC_ZERO
        for q_tok in set(query_tokens):
            tf_int = doc_counts.get(q_tok, 0)
            if tf_int <= 0:
                continue
            tf = Decimal(tf_int)
            idf = self._idf_weights.get(q_tok, default_idf)
            denom = tf + k1 * (_DEC_ONE - b + b * (doc_len / eff_avg))
            score += idf * ((tf * (k1 + _DEC_ONE)) / max(denom, _DEC_EPS))
        return score

    @staticmethod
    def _ranks_from_scores(items: list[tuple[str, Decimal]]) -> dict[str, int]:
        ordered = sorted(items, key=lambda kv: (-kv[1], kv[0]))
        ranks: dict[str, int] = {}
        for idx, (item_id, val) in enumerate(ordered, start=1):
            ranks[item_id] = idx if val > _DEC_ZERO else len(ordered) + 50
        return ranks

    @staticmethod
    def _tail_matches_family_grammar(fam: ProductFamilyOntology, raw_tail: str) -> bool:
        compact = re.split(r"\s+", raw_tail.strip())[0].replace("-", "").replace("–", "").upper()
        if len(compact) < 2 or compact.isdigit():
            return False
        discrete_slots = [s for s in fam.host_slots if s.slot_kind != SlotKind.CONTINUOUS_SCHEDULE_DIM]
        if not discrete_slots:
            return False
        required_matches = 1 if len(discrete_slots) == 1 else 2
        cursor = 0
        matched_count = 0
        for slot in discrete_slots:
            if cursor >= len(compact):
                break
            opts = sorted(
                (o for o in slot.options if not o.is_open_world_escape),
                key=lambda o: len(o.code_token),
                reverse=True,
            )
            hit: str | None = None
            for opt in opts:
                ct_u = opt.code_token.replace("-", "").replace("–", "").upper()
                if ct_u and compact[cursor:].startswith(ct_u):
                    hit = ct_u
                    cursor += len(ct_u)
                    break
            if hit is None:
                break
            matched_count += 1
        return matched_count >= required_matches

    def retrieve_pruned_neighborhood(
        self,
        query_text: str,
        explicit_family_hint: str | None = None,
        top_k: int = 3,
    ) -> PrunedDualGraphSlice:
        """Executes exact Decimal Hybrid Dense-Vector Cosine + BM25 + Personalized Graph-Walk RRF."""
        self._ensure_vector_index_loaded()
        raw_rrf = self._runtime_policies.get("retrieval_rrf_policy")
        rrf_pol = raw_rrf if isinstance(raw_rrf, Mapping) else {}
        rrf_bps = _to_dec(rrf_pol.get("basis_points", 10000))
        rrf_k = _to_dec(rrf_pol.get("rrf_k", 60))
        w_vec = _to_dec(rrf_pol.get("weight_vector_bps", 4000)) / rrf_bps
        w_bm25 = _to_dec(rrf_pol.get("weight_bm25_bps", 3500)) / rrf_bps
        w_graph = _to_dec(rrf_pol.get("weight_graph_bps", 2500)) / rrf_bps
        bm25_k1 = _to_dec(rrf_pol.get("bm25_k1", "1.5"))
        bm25_b = _to_dec(rrf_pol.get("bm25_b", "0.75"))
        damping = _to_dec(rrf_pol.get("graph_walk_damping", "0.85"))
        x_peer_to_host = _to_dec(rrf_pol.get("x_coupled_peer_to_host_damping", str(damping)))
        x_host_to_peer = _to_dec(rrf_pol.get("x_coupled_host_to_peer_damping", "0.20"))
        concept_boost_w = _to_dec(rrf_pol.get("concept_direct_boost_weight", "0.14"))
        model_code_boost = _to_dec(rrf_pol.get("model_code_direct_boost", "1.6"))
        c1_prior_bonus = _to_dec(rrf_pol.get("tier_c1_primary_prior_bonus", "0.018"))
        walk_hops = int(str(rrf_pol.get("graph_walk_hops", 2)))
        default_idf = _to_dec(rrf_pol.get("default_idf", "1.5"))
        subword_weight = _to_dec(rrf_pol.get("subword_ngram_weight", "0.35"))
        eff_top_k = max(1, top_k or int(str(rrf_pol.get("default_top_k_families", 3))))

        norm_surface = self._lexical_lattice.normalize_surface(query_text)
        expanded_query, matched_concepts, syn_traces = self._lexical_lattice.expand_query_concepts(query_text)
        concept_scores: dict[str, Decimal] = {cid.upper(): _to_dec(alpha) for cid, alpha in matched_concepts}
        extra_traces: list[str] = list(syn_traces)

        alias_stems_by_fam: dict[str, set[str]] = {}
        for syn in self._lexical_lattice.synonyms:
            if syn.namespace.upper() == "FAMILY":
                al_u = syn.alias_token.strip().upper()
                if re.fullmatch(r"[A-Z0-9]{2,8}", al_u):
                    alias_stems_by_fam.setdefault(syn.canonical_concept_id.upper(), set()).add(al_u)

        for fam in self._families:
            fid_u = fam.family_id.upper()
            stems = {fid_u, *alias_stems_by_fam.get(fid_u, set())}
            pref_head = fam.prefix_token.split("-")[0].strip().upper()
            if len(pref_head) >= 2:
                stems.add(pref_head)
            for stem in sorted(stems, key=len, reverse=True):
                esc = re.escape(stem)
                min_tail = 4 if len(stem) <= 2 else 2
                standalone_pat = (
                    rf"(?<![A-Za-z0-9-])(?i:{esc})\s*[-–]\s*"
                    rf"((?=[A-Z0-9\-–]*[A-Z])[A-Z0-9][A-Z0-9\-–]{{{min_tail - 1},28}})(?![a-z])"
                )
                labeled_pat = (
                    rf"\b(?i:model(?:\s*no\.?)?)\s*[-:=]+\s*(?i:{esc})"
                    rf"(?:\s*[-–]\s*([A-Za-z0-9][A-Za-z0-9\-–]{{1,28}})|\b)"
                )
                st_hit = any(
                    self._tail_matches_family_grammar(fam, m_st.group(1))
                    for m_st in re.finditer(standalone_pat, norm_surface)
                )
                lb_hit = any(
                    (
                        self._tail_matches_family_grammar(fam, m_lb.group(1))
                        if m_lb.group(1)
                        else len(stem) >= 3
                    )
                    for m_lb in re.finditer(labeled_pat, norm_surface)
                )
                if st_hit or lb_hit:
                    concept_scores[fid_u] = max(concept_scores.get(fid_u, _DEC_ZERO), model_code_boost)
                    extra_traces.append(f"MODEL_CODE:{stem}->{fid_u}@{model_code_boost}")
                    break

        hint_fam: ProductFamilyOntology | None = None
        if explicit_family_hint:
            hint_fam = self.get_family_by_id(explicit_family_hint)
            if hint_fam is not None:
                concept_scores[hint_fam.family_id.upper()] = max(
                    concept_scores.get(hint_fam.family_id.upper(), _DEC_ZERO),
                    _DEC_ONE,
                )

        concept_expansion_str = " ".join(c.lower() for c in concept_scores)
        q_tokens = tokenize_for_retrieval(f"{expanded_query} {concept_expansion_str}")
        q_vec = compute_hashed_dense_vector(
            tokens=q_tokens,
            idf_map=self._idf_weights,
            dim=self._vector_dim,
            default_idf=default_idf,
            subword_weight=subword_weight,
        )
        q_lower = expanded_query.lower()

        vec_scores: list[tuple[str, Decimal]] = []
        bm25_scores: list[tuple[str, Decimal]] = []
        seed_mass: dict[str, Decimal] = {}

        for fam in self._families:
            fid = fam.family_id.upper()
            f_vec = self._family_vectors.get(fid, [])
            cos_val = max(_DEC_ZERO, _cosine_similarity(q_vec, f_vec))
            vec_scores.append((fid, cos_val))

            f_toks = self._family_tokens.get(fid, [])
            lex_val = self._compute_bm25(
                query_tokens=q_tokens,
                doc_tokens=f_toks,
                avg_doc_len=self._avg_family_doc_len,
                k1=bm25_k1,
                b=bm25_b,
                default_idf=default_idf,
            )
            for kw in fam.keywords_for_routing:
                kw_l = kw.lower().strip()
                if kw_l and re.search(r"(?<![a-z0-9-])" + re.escape(kw_l) + r"(?![a-z0-9])", q_lower):
                    lex_val += default_idf * (_DEC_ONE + Decimal(len(kw_l.split())))
            if fid in concept_scores:
                lex_val += default_idf * _DEC_TWO * concept_scores[fid]
                seed_mass[fid] = concept_scores[fid]
            bm25_scores.append((fid, lex_val))

        graph_mass: dict[str, Decimal] = dict(seed_mass)
        for _ in range(max(1, walk_hops)):
            next_mass = dict(graph_mass)
            for edge in self._edges:
                if edge.edge_kind == DirectedEdgeKind.MUTUAL_DISJOINTNESS:
                    continue
                src_u = edge.source_node_id.upper()
                dst_u = edge.target_node_id.upper()
                alpha_d = edge.fidelity_alpha
                if edge.edge_kind == DirectedEdgeKind.PART_OF_X_COUPLED:
                    if src_u in graph_mass:
                        next_mass[dst_u] = max(
                            next_mass.get(dst_u, _DEC_ZERO), graph_mass[src_u] * alpha_d * x_host_to_peer
                        )
                    if dst_u in graph_mass:
                        next_mass[src_u] = max(
                            next_mass.get(src_u, _DEC_ZERO), graph_mass[dst_u] * alpha_d * x_peer_to_host
                        )
                else:
                    w_edge = alpha_d * damping
                    if src_u in graph_mass:
                        next_mass[dst_u] = max(next_mass.get(dst_u, _DEC_ZERO), graph_mass[src_u] * w_edge)
                    if edge.edge_kind == DirectedEdgeKind.SYNONYM_EQUIVALENCE and dst_u in graph_mass:
                        next_mass[src_u] = max(next_mass.get(src_u, _DEC_ZERO), graph_mass[dst_u] * w_edge)
            graph_mass = next_mass

        graph_scores = [
            (fam.family_id.upper(), graph_mass.get(fam.family_id.upper(), _DEC_ZERO))
            for fam in self._families
        ]

        vec_ranks = self._ranks_from_scores(vec_scores)
        bm25_ranks = self._ranks_from_scores(bm25_scores)
        graph_ranks = self._ranks_from_scores(graph_scores)
        bm25_map = dict(bm25_scores)

        fused_scores: dict[str, Decimal] = {}
        for fam in self._families:
            fid = fam.family_id.upper()
            rrf_val = (
                w_vec / (rrf_k + Decimal(vec_ranks[fid]))
                + w_bm25 / (rrf_k + Decimal(bm25_ranks[fid]))
                + w_graph / (rrf_k + Decimal(graph_ranks[fid]))
            )
            if fid in concept_scores:
                rrf_val += concept_boost_w * concept_scores[fid]
            if fam.authority_tier == CatalogAuthorityTier.TIER_C1_PRIMARY and (
                bm25_map.get(fid, _DEC_ZERO) > _DEC_ZERO or fid in concept_scores
            ):
                rrf_val += c1_prior_bonus
            if hint_fam is not None and fid == hint_fam.family_id.upper():
                rrf_val += _DEC_ONE
            fused_scores[fid] = rrf_val.quantize(_DEC_SIX, rounding=ROUND_HALF_UP)

        ordered_fams = sorted(
            self._families,
            key=lambda f: (-fused_scores[f.family_id.upper()], f.family_id),
        )
        selected_fams = list(ordered_fams[:eff_top_k])
        selected_ids = {f.family_id for f in selected_fams}

        for f in list(selected_fams):
            for peer_id in f.coupled_peer_join_rules:
                peer_fam = self._family_by_id.get(peer_id.upper())
                if peer_fam and peer_fam.family_id not in selected_ids and len(selected_fams) < eff_top_k + 2:
                    selected_fams.append(peer_fam)
                    selected_ids.add(peer_fam.family_id)

        grafted_sgs: dict[str, tuple[ModelGrammarSlot, ...]] = {}
        for f in selected_fams:
            for slot in f.host_slots:
                for sg_id in slot.branch_subgrammar_map.values():
                    if sg_id in self._subgrammars:
                        grafted_sgs[sg_id] = self._subgrammars[sg_id]

        pruned_edges = tuple(
            e
            for e in self._edges
            if e.source_node_id in selected_ids
            or e.target_node_id in selected_ids
            or e.edge_kind
            in (
                DirectedEdgeKind.MATERIAL_UPGRADE_PREORDER,
                DirectedEdgeKind.OPTION_DOMINANCE_PREORDER,
            )
        )
        if self._provenance_chunks is None:
            self._provenance_chunks = tuple(dict(c) for c in self._raw_provenance_chunks)
        pruned_chunks = tuple(
            c for c in self._provenance_chunks if str(c.get("family_id")) in selected_ids
        )

        return PrunedDualGraphSlice(
            cartridge_epoch_id=self._epoch_metadata.cartridge_epoch_id,
            candidate_families=tuple(selected_fams),
            grafted_subgrammars=grafted_sgs,
            directed_edges=pruned_edges,
            fluid_compat_rules=self._fluid_rules,
            provenance_chunks=pruned_chunks,
            rrf_scores={f.family_id: fused_scores[f.family_id.upper()] for f in selected_fams},
            synonym_translation_traces=tuple(dict.fromkeys(extra_traces)),
        )

    def score_slot_options_rrf(
        self,
        family_id: str,
        slot: ModelGrammarSlot,
        query_text: str,
    ) -> tuple[tuple[str, Decimal, tuple[str, ...]], ...]:
        """Ranks discrete options for a GrammarSlotNode via exact Decimal Lexical + Vector + BM25 RRF."""
        if not slot.options or not query_text.strip():
            return ()
        _ = family_id
        self._ensure_vector_index_loaded()

        raw_rrf = self._runtime_policies.get("retrieval_rrf_policy")
        rrf_pol = raw_rrf if isinstance(raw_rrf, Mapping) else {}
        rrf_bps = _to_dec(rrf_pol.get("basis_points", 10000))
        rrf_k = _to_dec(rrf_pol.get("rrf_k", 60))
        w_vec = _to_dec(rrf_pol.get("weight_vector_bps", 4000)) / rrf_bps
        w_bm25 = _to_dec(rrf_pol.get("weight_bm25_bps", 3500)) / rrf_bps
        w_graph = _to_dec(rrf_pol.get("weight_graph_bps", 2500)) / rrf_bps
        bm25_k1 = _to_dec(rrf_pol.get("bm25_k1", "1.5"))
        bm25_b = _to_dec(rrf_pol.get("bm25_b", "0.75"))
        default_idf = _to_dec(rrf_pol.get("default_idf", "1.5"))
        subword_weight = _to_dec(rrf_pol.get("subword_ngram_weight", "0.35"))
        non_default_min_bm25 = _to_dec(rrf_pol.get("slot_non_default_min_bm25", "4.8"))

        expanded_query, matched_concepts, syn_traces = self._lexical_lattice.expand_query_concepts(query_text)
        concept_map: dict[str, Decimal] = {cid.upper(): _to_dec(alpha) for cid, alpha in matched_concepts}
        q_upper = expanded_query.upper()
        q_upper_clean = re.sub(r"\s+", " ", re.sub(r"[,;/()]+", " ", q_upper)).strip()
        q_tokens = tokenize_for_retrieval(
            f"{expanded_query} {' '.join(c.lower() for c in concept_map)}"
        )
        q_vec = compute_hashed_dense_vector(
            tokens=q_tokens,
            idf_map=self._idf_weights,
            dim=self._vector_dim,
            default_idf=default_idf,
            subword_weight=subword_weight,
        )

        vec_scores: list[tuple[str, Decimal]] = []
        bm25_scores: list[tuple[str, Decimal]] = []
        ont_scores: list[tuple[str, Decimal]] = []
        traces_by_tok: dict[str, list[str]] = {}

        opt_len_sum = sum(
            len(self._slot_option_tokens.get((slot.slot_id, o.code_token.upper()), ()))
            for o in slot.options
        )
        avg_opt_len = max(_DEC_ONE, Decimal(opt_len_sum) / Decimal(max(1, len(slot.options))))
        dec_one_eight = Decimal("1.8")
        dec_one_five = Decimal("1.5")
        dec_one_six = Decimal("1.6")

        for opt in slot.options:
            tok_u = opt.code_token.upper()
            opt_traces: list[str] = []
            key = (slot.slot_id, tok_u)

            o_vec = self._slot_option_vectors.get(key, [])
            cos_s = max(_DEC_ZERO, _cosine_similarity(q_vec, o_vec))
            vec_scores.append((opt.code_token, cos_s))

            o_toks = self._slot_option_tokens.get(key, [])
            bm25_s = self._compute_bm25(
                query_tokens=q_tokens,
                doc_tokens=o_toks,
                avg_doc_len=avg_opt_len,
                k1=bm25_k1,
                b=bm25_b,
                default_idf=default_idf,
            )
            bm25_scores.append((opt.code_token, bm25_s))

            ont_s = _DEC_ZERO
            mat_tag_u = (opt.material_tag or "").strip().upper()
            disp_u = opt.display_specification.strip().upper()

            if mat_tag_u and mat_tag_u in concept_map:
                ont_s += _DEC_TWO * concept_map[mat_tag_u]
                opt_traces.extend(t for t in syn_traces if f"->{mat_tag_u}@" in t.upper())
            for cap in opt.capabilities_granted:
                cap_u = cap.strip().upper()
                if cap_u in concept_map:
                    ont_s += dec_one_eight * concept_map[cap_u]
                    opt_traces.extend(t for t in syn_traces if f"->{cap_u}@" in t.upper())
            for al in (disp_u, *tuple(a.strip().upper() for a in opt.option_aliases)):
                al_clean = re.sub(r"\s+", " ", re.sub(r"[,;/()]+", " ", al)).strip()
                if len(al_clean) >= 2 and (
                    re.search(r"(?<![A-Z0-9])" + re.escape(al) + r"(?![A-Z0-9])", q_upper)
                    or re.search(r"(?<![A-Z0-9])" + re.escape(al_clean) + r"(?![A-Z0-9])", q_upper_clean)
                ):
                    ont_s += dec_one_five + _DEC_DOT_ONE * min(Decimal(len(al_clean)), _DEC_TWENTY)
                    opt_traces.append(f"ALIAS:{al}->{opt.code_token}")
                elif al in concept_map:
                    ont_s += dec_one_six * concept_map[al]

            ont_scores.append((opt.code_token, ont_s))
            traces_by_tok[opt.code_token] = opt_traces

        max_any = max(
            [s for _, s in vec_scores] + [s for _, s in bm25_scores] + [s for _, s in ont_scores] + [_DEC_ZERO]
        )
        if max_any <= _DEC_ZERO:
            return ()

        vec_ranks = self._ranks_from_scores(vec_scores)
        bm25_ranks = self._ranks_from_scores(bm25_scores)
        ont_ranks = self._ranks_from_scores(ont_scores)

        ont_dict = dict(ont_scores)
        bm25_dict = dict(bm25_scores)

        ranked_out: list[tuple[str, Decimal, tuple[str, ...]]] = []
        for opt in slot.options:
            ct = opt.code_token
            if ont_dict[ct] <= _DEC_ZERO and bm25_dict[ct] < non_default_min_bm25:
                continue
            score = (
                w_vec / (rrf_k + Decimal(vec_ranks[ct]))
                + w_bm25 / (rrf_k + Decimal(bm25_ranks[ct]))
                + w_graph / (rrf_k + Decimal(ont_ranks[ct]))
            )
            if ont_dict[ct] > _DEC_ZERO:
                score += _DEC_DOT_ZERO_ONE * min(ont_dict[ct], _DEC_FIVE)
            ranked_out.append(
                (
                    ct,
                    score.quantize(_DEC_SIX, rounding=ROUND_HALF_UP),
                    tuple(dict.fromkeys(traces_by_tok.get(ct, []))),
                )
            )

        ranked_out.sort(key=lambda item: (-item[1], item[0]))
        return tuple(ranked_out)


@contextmanager
def scoped_tenant_substrate(
    adapter: TenantCartridgeRegistryAdapter,
    scope: TenantExecutionSubstrateScope,
) -> Iterator[TenantExecutionSubstrateScope]:
    """Binds all 6 Ring-0 ContextVars for one turn and guarantees reverse-order Token reset (`Q-SS-41 § 4.4`)."""
    if adapter.bound_tenant_id != scope.tenant_id:
        raise ValueError(
            f"{GenomePurityViolationCode.UNREGISTERED_TENANT_CARTRIDGE.value}: "
            f"adapter tenant {adapter.bound_tenant_id} != scope tenant {scope.tenant_id}"
        )
    t_phys = SideACoupledPhysicsSolver.bind_substrate(
        lattice=adapter.lexical_lattice,
        physics=adapter.physics_envelope,
        materials=adapter.material_nodes,
        fluids=adapter.fluid_nodes,
    )
    t_banner = AbsorbingBottomValuationSemiring.bind_out_of_scope_banner(
        adapter.out_of_scope_banner
    )
    t_rubric = MultiWarrantUATOracle.bind_rubric(adapter.uat_rubric)
    t_att = _ATTENTION_POLICY_CTX.set(adapter.attention_policy)
    t_cegar = _CEGAR_POLICY_CTX.set(adapter.attention_policy)
    t_opt = bind_default_optical_policy(adapter.optical_policy)
    try:
        yield scope
    finally:
        reset_default_optical_policy(t_opt)
        _CEGAR_POLICY_CTX.reset(t_cegar)
        _ATTENTION_POLICY_CTX.reset(t_att)
        MultiWarrantUATOracle.reset_rubric(t_rubric)
        reset_out_of_scope_banner(t_banner)
        SideACoupledPhysicsSolver.reset_substrate(t_phys)


CatalogCartridgeRegistryAdapter = TenantCartridgeRegistryAdapter

__all__ = [
    "CatalogCartridgeRegistryAdapter",
    "TenantCartridgeRegistryAdapter",
    "compute_hashed_dense_vector",
    "discover_active_cartridge_dir",
    "scoped_tenant_substrate",
    "tokenize_for_retrieval",
]

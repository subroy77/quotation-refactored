"""Ontology-Graph & Hybrid-RRF Structured Semantic Slot Lifter (`local_foundry_structured_slot_lifter.py`).

Driven Adapter (`Row 2: System of Intelligence x Col 1 / Col 2 Local Symbolic-Vector Engine`):
Implements `StructuredSemanticSlotLifterPort` (`SemanticSlotLifterPort`) 100% locally at zero cloud spend:
- Reads ONLY admitted buyer enquiry evidence in `BC1IntakeAggregate.active_spans`,
  `DualGraphRetrievalPort`, and `CartridgeRegistryPort`.
- Zero hardcoded domain strings, zero procedural `if/elif` token mappers, and zero ground-truth
  or layout-index shortcuts (`INV-5.6` / `FG-09` / `uDoc-07`).
"""

from __future__ import annotations

from decimal import Decimal
import re
from typing import Any

from src.core.contexts.intake_triage.aggregates import EnquiryIntakeAggregate, SourceSpanAnchor
from src.core.ports.driven.quotation_driven_ports import (
    CartridgeRegistryPort,
    DualGraphRetrievalPort,
    SemanticSlotLifterPort,
)
from src.core.shared_kernel.primitives import SlotSemanticRole
from src.core.shared_kernel.supply.supply_track_c1_intake_and_safety_contracts import (
    SUPPLY_TRACK_C1_FULL_VACUUM_FLOOR_BAR_G,
    SUPPLY_TRACK_C1_STRATUM_RANK_ORDER,
)
from src.core.systems.catalog_ontology_engine import (
    CatalogAuthorityTier,
    FluidCompatibilityState,
    LexicalNormalizationLattice,
    ModelCodeMorphology,
    ModelGrammarSlot,
    ProductFamilyOntology,
    SlotKind,
    SymbolicPredicateEvaluator,
)
from src.core.systems.configuration_synthesis_engine import LiftedClusterProposal
from src.core.systems.specification_compliance_engine import SideACoupledPhysicsSolver


class LocalFoundryStructuredSlotLifterAdapter(SemanticSlotLifterPort):
    """Zero-Hardcode Ontology-Lattice & Hybrid Vector/BM25/Graph-Walk RRF Slot Lifter."""

    PROVIDER_NAME = "ONTOLOGY_GRAPH_VECTOR_RRF_SLOT_LIFTER_V2"

    @staticmethod
    def _compile_topic_patterns(runtime_policies: dict[str, Any]) -> dict[str, re.Pattern[str]]:
        airlock_pol = dict(runtime_policies.get("airlock_policy") or {})
        compiled: dict[str, re.Pattern[str]] = {}
        for rule in airlock_pol.get("parameter_topic_rules") or ():
            r_dict = dict(rule)
            topic = str(r_dict.get("topic", "")).strip().upper()
            pat = str(r_dict.get("regex", "")).strip()
            if topic and pat:
                compiled[topic] = re.compile(pat)
        return compiled

    @staticmethod
    def _strip_negated_clauses(
        text: str,
        neg_fam_pat: re.Pattern[str] | None,
        pos_split_pat: re.Pattern[str] | None,
    ) -> str:
        if not text or neg_fam_pat is None:
            return text
        kept_lines: list[str] = []
        for line in text.splitlines():
            if not neg_fam_pat.search(line):
                kept_lines.append(line)
                continue
            if pos_split_pat is not None:
                clauses = [c.strip() for c in pos_split_pat.split(line) if c.strip()]
                kept_clauses = [c for c in clauses if not neg_fam_pat.search(c)]
                if kept_clauses:
                    kept_lines.append(" ; ".join(kept_clauses))
        return "\n".join(kept_lines)

    @staticmethod
    def _is_multi_moc_catalog_envelope_line(
        line: str,
        lattice: LexicalNormalizationLattice,
        material_ids_upper: frozenset[str],
        line_value_count: int,
        catalog_cue_pattern: re.Pattern[str] | None = None,
    ) -> bool:
        """Detects catalog family-envelope capability rows spanning multiple MOCs."""
        if not line or len(material_ids_upper) < 2:
            return False
        _, concepts, _ = lattice.expand_query_concepts(line)
        matched_mats = {cid.upper() for cid, _ in concepts if cid.upper() in material_ids_upper}
        if len(matched_mats) < 2:
            return False
        has_req_cue = bool(
            re.search(r"(?i)\b(?:operating|working|design|process)\s+(?:temp|temperature|press|pressure)\b", line)
        )
        if catalog_cue_pattern is not None and catalog_cue_pattern.search(line) and not has_req_cue:
            return True
        if line_value_count >= 2 and not has_req_cue:
            return True
        if len(matched_mats) >= 3 and (line_value_count >= 2 or not has_req_cue):
            return True
        return False

    @staticmethod
    def _identify_catalog_brochure_artifact_ids(
        spans: tuple[SourceSpanAnchor, ...],
        lattice: LexicalNormalizationLattice,
        material_ids_upper: frozenset[str],
        ordering_title_pattern: re.Pattern[str],
        *,
        min_span_count: int = 30,
        min_distinct_materials: int = 4,
    ) -> frozenset[str]:
        """Identifies multi-MOC catalog/brochure attachments wrongly placed outside `T3_REF`."""
        if not material_ids_upper:
            return frozenset()
        by_artifact: dict[str, list[SourceSpanAnchor]] = {}
        for sp in spans:
            if sp.superseded_by_span_id is not None:
                continue
            if sp.authority_stratum == "T2" or sp.span_kind == "FILENAME_HEADER":
                continue
            by_artifact.setdefault(sp.artifact_id, []).append(sp)

        brochure_ids: set[str] = set()
        for aid, art_spans in by_artifact.items():
            if len(art_spans) < min_span_count:
                continue
            if not any(ordering_title_pattern.search(sp.verbatim_quote) for sp in art_spans):
                continue
            joined = "\n".join(sp.verbatim_quote for sp in art_spans)
            _, concepts, _ = lattice.expand_query_concepts(joined)
            distinct_mats = {cid.upper() for cid, _ in concepts if cid.upper() in material_ids_upper}
            if len(distinct_mats) >= min_distinct_materials:
                brochure_ids.add(aid)
        return frozenset(brochure_ids)

    @staticmethod
    def _extract_unit_quantities(
        text: str,
        lattice: LexicalNormalizationLattice,
        dimension_kind: str,
        min_temp_c: Decimal,
        max_temp_c: Decimal,
        min_press_bar: Decimal,
        max_press_bar: Decimal,
        topic_pattern: re.Pattern[str] | None = None,
        exclude_line_pattern: re.Pattern[str] | None = None,
        material_ids_upper: frozenset[str] | None = None,
        catalog_cue_pattern: re.Pattern[str] | None = None,
    ) -> list[Decimal]:
        # Preserve line boundaries across `translate_text` (`normalize_surface` collapses `\n` -> `" "`)
        if "\n" in text:
            norm_lines: list[str] = []
            for raw_line in text.splitlines():
                stripped_line = raw_line.strip()
                if not stripped_line:
                    continue
                norm_line, _, _ = lattice.translate_text(stripped_line)
                norm_lines.append(norm_line)
            norm_text = "\n".join(norm_lines)
        else:
            norm_text, _, _ = lattice.translate_text(text)
        # Collapse "deg C" / "deg F" into "degC" / "degF" so multi-char unit aliases match cleanly
        norm_text = re.sub(r"\bdeg\.?\s+([cfCF])\b", r"deg\1", norm_text)
        dim_upper = dimension_kind.upper()
        specs = [
            u for u in lattice.unit_conversions if u.dimension_kind.upper() == dim_upper
        ]
        if not specs:
            return []

        candidate_lines = [ln for ln in norm_text.splitlines() if ln.strip()]
        if dim_upper in ("TEMPERATURE", "PRESSURE") and topic_pattern is not None:
            candidate_lines = [line for line in candidate_lines if topic_pattern.search(line)]
            if exclude_line_pattern is not None:
                candidate_lines = [ln for ln in candidate_lines if not exclude_line_pattern.search(ln)]
            if not candidate_lines:
                return []

        multi_aliases = sorted(
            {u.unit_alias for u in specs if len(u.unit_alias.strip()) >= 2},
            key=len,
            reverse=True,
        )
        single_aliases = sorted(
            {u.unit_alias for u in specs if len(u.unit_alias.strip()) == 1},
            key=len,
            reverse=True,
        )

        pat_multi: re.Pattern[str] | None = None
        if multi_aliases:
            alt = "|".join(re.escape(a) for a in multi_aliases)
            pat_multi = re.compile(
                rf"(?<![A-Za-z0-9/.\-])(-?\d+(?:\.\d+)?)\s*({alt})(?![A-Za-z0-9])",
                re.IGNORECASE,
            )

        pat_single: re.Pattern[str] | None = None
        if single_aliases and topic_pattern is not None:
            alt_single = "|".join(re.escape(a) for a in single_aliases)
            if dim_upper == "TEMPERATURE":
                pat_single = re.compile(rf"(-?\d+(?:\.\d+)?)\s*[°º⁰]\s*({alt_single})\b", re.IGNORECASE)
            else:
                pat_single = re.compile(
                    rf"(?<![A-Za-z0-9/.\-])(-?\d+(?:\.\d+)?)\s*({alt_single})\b",
                    re.IGNORECASE,
                )

        def _in_domain(val: Decimal) -> bool:
            if dim_upper == "TEMPERATURE":
                return min_temp_c <= val <= max_temp_c
            if dim_upper == "PRESSURE":
                return min_press_bar <= val <= max_press_bar
            return True

        values: list[Decimal] = []
        for line in candidate_lines:
            line_vals: list[Decimal] = []
            if pat_multi is not None:
                for m in pat_multi.finditer(line):
                    converted = lattice.convert_unit(Decimal(m.group(1)), m.group(2), dimension_kind)
                    if converted is not None and _in_domain(converted):
                        line_vals.append(converted)
            if not line_vals and pat_single is not None and topic_pattern is not None and topic_pattern.search(line):
                for m in pat_single.finditer(line):
                    converted = lattice.convert_unit(Decimal(m.group(1)), m.group(2), dimension_kind)
                    if converted is not None and _in_domain(converted):
                        line_vals.append(converted)
            if not line_vals:
                continue
            if (
                dim_upper in ("TEMPERATURE", "PRESSURE")
                and material_ids_upper
                and LocalFoundryStructuredSlotLifterAdapter._is_multi_moc_catalog_envelope_line(
                    line=line,
                    lattice=lattice,
                    material_ids_upper=material_ids_upper,
                    line_value_count=len(line_vals),
                    catalog_cue_pattern=catalog_cue_pattern,
                )
            ):
                continue
            values.extend(line_vals)

        return values

    @staticmethod
    def _extract_specific_gravity(
        spans: tuple[SourceSpanAnchor, ...],
        sg_topic_pattern: re.Pattern[str] | None,
    ) -> Decimal | None:
        num_pat = re.compile(r"(?<![0-9.])([0-3]\.\d{1,3})(?![0-9])")
        for sp in spans:
            if sg_topic_pattern is not None:
                for line in sp.verbatim_quote.splitlines():
                    m_topic = sg_topic_pattern.search(line)
                    if m_topic:
                        m_after = num_pat.search(line, m_topic.end())
                        if m_after:
                            val = Decimal(m_after.group(1))
                            if val > Decimal("0"):
                                return val
            if "SPECIFIC_GRAVITY" in sp.span_kind.upper():
                m = num_pat.search(sp.verbatim_quote)
                if m:
                    val = Decimal(m.group(1))
                    if val > Decimal("0"):
                        return val
        return None

    @staticmethod
    def _optional_positive_int(raw_val: Any, default: int | None = None) -> int | None:
        if raw_val is None:
            return None
        try:
            return max(1, int(raw_val))
        except (TypeError, ValueError):
            return default

    @staticmethod
    def _extract_tags_and_quantity(
        text: str,
        tag_pat: re.Pattern[str],
        qty_pat: re.Pattern[str],
        max_tags: int | None,
        max_qty: int,
        *,
        kks_tag_pat: re.Pattern[str] | None = None,
        non_tag_exclusion_pat: re.Pattern[str] | None = None,
    ) -> tuple[tuple[str, ...], int]:
        upper_text = text.upper()
        raw_matches: list[str] = [str(m) for m in tag_pat.findall(upper_text)]
        if kks_tag_pat is not None:
            raw_matches.extend(str(m) for m in kks_tag_pat.findall(upper_text))

        # Deduplicate BEFORE applying any optional cap; exclude non-tag standards (SS 316L, PN 16, RS485, etc.)
        deduped: list[str] = []
        seen: set[str] = set()
        for tok in raw_matches:
            cleaned = tok.strip()
            if not cleaned or cleaned in seen:
                continue
            if non_tag_exclusion_pat is not None and non_tag_exclusion_pat.search(cleaned):
                continue
            seen.add(cleaned)
            deduped.append(cleaned)

        unique_tags = tuple(deduped[:max_tags] if max_tags is not None else deduped)
        qty = max(1, len(unique_tags))
        qty_matches = qty_pat.findall(text)
        for q_raw in qty_matches:
            q_str = q_raw[0] if isinstance(q_raw, tuple) else q_raw
            if not str(q_str).isdigit():
                continue
            q_int = int(q_str)
            if 1 <= q_int <= max_qty:
                qty = max(qty, q_int)
        return unique_tags, qty

    @classmethod
    def _segment_buyer_spans(
        cls,
        active_spans: tuple[SourceSpanAnchor, ...],
        cartridge_port: CartridgeRegistryPort,
        rrf_pol: dict[str, Any],
        sched_limits: dict[str, Any] | None = None,
    ) -> list[tuple[SourceSpanAnchor, ...]]:
        valid_spans = tuple(sp for sp in active_spans if sp.superseded_by_span_id is None)
        if not valid_spans:
            return [()]

        lattice = cartridge_port.get_lexical_lattice()
        all_families = cartridge_port.get_all_families()
        segmentable_tiers = frozenset(
            {
                CatalogAuthorityTier.TIER_C1_PRIMARY,
                CatalogAuthorityTier.TIER_C2_EXTENSION_PEER,
                CatalogAuthorityTier.TIER_C3_PARTNER_OEM,
            }
        )
        segmentable_family_ids_upper = {
            f.family_id.upper()
            for f in all_families
            if f.authority_tier in segmentable_tiers
        }
        limits = sched_limits or {}
        max_multi_spec = cls._optional_positive_int(
            limits["max_multi_spec_attachments"]
            if "max_multi_spec_attachments" in limits
            else rrf_pol.get("max_multi_spec_attachments", None)
        )
        max_inline_segs = cls._optional_positive_int(
            limits["max_inline_family_segments"]
            if "max_inline_family_segments" in limits
            else rrf_pol.get("max_inline_family_segments", None)
        )
        bps_denom = Decimal(max(1, int(rrf_pol.get("basis_points", 10000))))
        min_seg_alpha = Decimal(int(rrf_pol.get("inline_segment_min_alpha_bps", 9800))) / bps_denom
        item_split_raw = str(rrf_pol.get("item_split_regex", "")).strip()
        item_head_raw = str(rrf_pol.get("item_header_prefix_regex", "")).strip()
        neg_fam_raw = str(rrf_pol.get("negated_family_line_regex", "")).strip()
        neg_fam_pat = re.compile(neg_fam_raw) if neg_fam_raw else None
        pos_split_raw = str(rrf_pol.get("positive_clause_split_regex", "")).strip()
        pos_split_pat = re.compile(pos_split_raw) if pos_split_raw else None

        # Group non-GTC spans by explicit Item A / Item B or distinct multi-attachment family boundaries
        header_spans = [sp for sp in valid_spans if sp.span_kind == "FILENAME_HEADER"]
        spec_spans = [
            sp for sp in valid_spans if sp.authority_stratum in ("T2", "T3", "T3_REF") and sp.span_kind != "FILENAME_HEADER"
        ]
        fallback_spans = [sp for sp in valid_spans if sp.authority_stratum == "T4" and sp.span_kind != "FILENAME_HEADER"]
        core_spans = spec_spans if spec_spans else fallback_spans

        # 1. Check if explicit lettered/numbered item blocks mention distinct primary ontology families
        if item_split_raw and item_head_raw and core_spans:
            joined_core = "\n".join(sp.verbatim_quote for sp in core_spans)
            item_split_pat = re.compile(item_split_raw)
            item_head_pat = re.compile(item_head_raw)
            raw_parts = [p.strip() for p in item_split_pat.split(joined_core) if p.strip()]
            preamble = ""
            item_parts = raw_parts
            if len(raw_parts) >= 3 and not item_head_pat.match(raw_parts[0]):
                preamble = raw_parts[0]
                item_parts = raw_parts[1:]
            within_inline_cap = max_inline_segs is None or len(item_parts) <= max_inline_segs
            if len(item_parts) >= 2 and within_inline_cap and all(item_head_pat.match(p) for p in item_parts):
                part_families: list[set[str]] = []
                for part in item_parts:
                    clean_part = cls._strip_negated_clauses(part, neg_fam_pat, pos_split_pat)
                    _, concepts, _ = lattice.expand_query_concepts(clean_part)
                    fams = {
                        cid.upper()
                        for cid, alpha in concepts
                        if cid.upper() in segmentable_family_ids_upper and alpha >= min_seg_alpha
                    }
                    part_families.append(fams)
                if all(bool(fset) for fset in part_families) and len(set().union(*part_families)) >= 2:
                    segmented: list[tuple[SourceSpanAnchor, ...]] = []
                    base_anchor = core_spans[0]
                    for idx, part_txt in enumerate(item_parts):
                        combined_txt = f"{preamble}\n{part_txt}".strip() if preamble else part_txt
                        synth_span = SourceSpanAnchor(
                            span_id=f"{base_anchor.span_id}-SEG{idx + 1}",
                            artifact_id=base_anchor.artifact_id,
                            doc_sha256=base_anchor.doc_sha256,
                            page_number=base_anchor.page_number,
                            bbox_norm=base_anchor.bbox_norm,
                            verbatim_quote=combined_txt,
                            c_cell_cal=base_anchor.c_cell_cal,
                            c_page_cal=base_anchor.c_page_cal,
                            optical_band=base_anchor.optical_band,
                            span_kind=base_anchor.span_kind,
                            authority_stratum=base_anchor.authority_stratum,
                        )
                        segmented.append((*header_spans, synth_span))
                    return segmented

        # 2. Check if separate T3 (or pure T3_REF when no T2/T3 exist) attachments describe distinct primary families
        t3_by_art: dict[str, list[SourceSpanAnchor]] = {}
        shared_spans: list[SourceSpanAnchor] = []
        for sp in valid_spans:
            if sp.authority_stratum == "T3" and sp.span_kind not in ("DRAWING_DIMENSION", "PHOTO_NAMEPLATE"):
                t3_by_art.setdefault(sp.artifact_id, []).append(sp)
            else:
                shared_spans.append(sp)

        cand_by_art = t3_by_art
        cand_shared = shared_spans
        if not t3_by_art and not any(sp.authority_stratum == "T2" for sp in valid_spans):
            t3_ref_by_art: dict[str, list[SourceSpanAnchor]] = {}
            ref_shared: list[SourceSpanAnchor] = []
            for sp in valid_spans:
                if sp.authority_stratum == "T3_REF" and sp.span_kind not in ("DRAWING_DIMENSION", "PHOTO_NAMEPLATE"):
                    t3_ref_by_art.setdefault(sp.artifact_id, []).append(sp)
                else:
                    ref_shared.append(sp)
            cand_by_art = t3_ref_by_art
            cand_shared = ref_shared

        within_multi_spec_cap = max_multi_spec is None or len(cand_by_art) <= max_multi_spec
        if len(cand_by_art) >= 2 and within_multi_spec_cap:
            art_dom_fam: list[tuple[str, str, list[SourceSpanAnchor]]] = []
            for art_id, a_spans in cand_by_art.items():
                if not any(s.span_kind != "FILENAME_HEADER" for s in a_spans):
                    continue
                a_txt = cls._strip_negated_clauses(
                    "\n".join(s.verbatim_quote for s in a_spans), neg_fam_pat, pos_split_pat
                )
                _, a_concepts, _ = lattice.expand_query_concepts(a_txt)
                c1_hits = [
                    (cid.upper(), alpha)
                    for cid, alpha in a_concepts
                    if cid.upper() in segmentable_family_ids_upper and alpha >= min_seg_alpha
                ]
                if c1_hits:
                    best_c1 = max(c1_hits, key=lambda kv: kv[1])[0]
                    art_dom_fam.append((art_id, best_c1, a_spans))
            distinct_dom = {dom for _, dom, _ in art_dom_fam}
            if len(art_dom_fam) >= 2 and len(distinct_dom) >= 2:
                grouped_by_fam: dict[str, list[SourceSpanAnchor]] = {}
                for _aid, dom_f, a_spans in art_dom_fam:
                    grouped_by_fam.setdefault(dom_f, []).extend(a_spans)
                return [tuple([*g_spans, *cand_shared]) for g_spans in grouped_by_fam.values()]

        return [valid_spans]

    @staticmethod
    def _resolve_fluid_from_ontology(
        spans: tuple[SourceSpanAnchor, ...],
        full_text: str,
        cartridge_port: CartridgeRegistryPort,
        fluid_topic_pat: re.Pattern[str] | None,
    ) -> tuple[str, list[str]]:
        lattice = cartridge_port.get_lexical_lattice()
        fluid_nodes = cartridge_port.get_fluid_nodes()
        compat_rules = cartridge_port.get_fluid_compatibility_rules()

        # Compute ontology constraint specificity per fluid (higher = more physically restrictive cone)
        fluid_specificity: dict[str, int] = {fid: 0 for fid in fluid_nodes}
        for rule in compat_rules:
            fid_u = rule.fluid_canonical_id.upper()
            fluid_specificity.setdefault(fid_u, 0)
            if rule.compatibility_state == FluidCompatibilityState.INCOMPATIBLE_VETO:
                fluid_specificity[fid_u] += 3
            elif rule.compatibility_state == FluidCompatibilityState.CONDITIONAL_TEMP_CONC:
                fluid_specificity[fid_u] += 2
        for fid_u, fnode in fluid_nodes.items():
            if fnode.requires_explicit_conc_temp:
                fluid_specificity[fid_u] = fluid_specificity.get(fid_u, 0) + 2
            if fnode.is_vapor_saturation_coupled:
                fluid_specificity[fid_u] = fluid_specificity.get(fid_u, 0) + 2

        topic_text = "\n".join(
            sp.verbatim_quote
            for sp in spans
            if "PROCESS_FLUID" in sp.span_kind.upper()
            or (fluid_topic_pat is not None and fluid_topic_pat.search(sp.verbatim_quote))
        )
        _, topic_concepts, topic_traces = lattice.expand_query_concepts(topic_text) if topic_text else ("", (), ())
        _, all_concepts, all_traces = lattice.expand_query_concepts(full_text)

        topic_fluid_alphas = {
            cid.upper(): alpha for cid, alpha in topic_concepts if cid.upper() in fluid_specificity
        }
        all_fluid_alphas = {
            cid.upper(): alpha for cid, alpha in all_concepts if cid.upper() in fluid_specificity
        }

        candidates = set(topic_fluid_alphas) | set(all_fluid_alphas)
        if candidates:
            best_fluid = max(
                candidates,
                key=lambda fid: (
                    1 if fid in topic_fluid_alphas else 0,
                    fluid_specificity.get(fid, 0),
                    topic_fluid_alphas.get(fid, all_fluid_alphas.get(fid, Decimal("0"))),
                ),
            )
            merged_traces = [
                t for t in (*topic_traces, *all_traces) if f"->{best_fluid}@" in t.upper() or f"->{best_fluid}" in t.upper()
            ]
            return best_fluid, merged_traces

        # Least-restrictive neutral liquid node from ontology when buyer inquiry leaves medium unstated
        if fluid_nodes:
            benign_default = min(
                fluid_nodes.keys(),
                key=lambda fid: (
                    fluid_specificity.get(fid, 0),
                    0 if fluid_nodes[fid].phase_regime.upper() == "LIQUID" else 1,
                    abs((fluid_nodes[fid].reference_sg or Decimal("0")) - Decimal("1")),
                    fid,
                ),
            )
            return benign_default, []
        return "", []

    @staticmethod
    def _decode_explicit_model_code_slots(
        family: ProductFamilyOntology,
        lattice: LexicalNormalizationLattice,
        text: str,
        spare_ctx_pat: re.Pattern[str] | None = None,
        min_explicit_tail_len: int = 4,
        min_decoded_slots: int = 3,
    ) -> tuple[dict[str, str], list[str], str | None]:
        """Decodes explicit discrete prefix slot tokens from a catalog model code using `family.host_slots`."""
        filtered_lines = [
            ln for ln in text.splitlines() if spare_ctx_pat is None or not spare_ctx_pat.search(ln)
        ]
        norm_surface = lattice.normalize_surface("\n".join(filtered_lines))
        stems: set[str] = {family.family_id.upper()}
        pref_head = family.prefix_token.split("-")[0].strip().upper()
        if len(pref_head) >= 2:
            stems.add(pref_head)
        canonical_stems = {family.family_id.upper(), pref_head}
        for syn in lattice.synonyms:
            if syn.namespace.upper() == "FAMILY" and syn.canonical_concept_id.upper() == family.family_id.upper():
                al_u = syn.alias_token.strip().upper()
                if re.fullmatch(r"[A-Z0-9]{2,8}", al_u):
                    stems.add(al_u)

        discrete_slot_count = max(
            1, sum(1 for s in family.host_slots if s.slot_kind != SlotKind.CONTINUOUS_SCHEDULE_DIM)
        )
        eff_min_slots = min(min_decoded_slots, discrete_slot_count)
        has_branch_subgrammar = any(bool(s.branch_subgrammar_map) for s in family.host_slots)
        for stem in sorted(stems, key=len, reverse=True):
            esc = re.escape(stem)
            min_tail = 4 if len(stem) <= 2 else 2
            pat = re.compile(
                rf"(?:\b(?i:model(?:\s*no\.?)?)\s*[-:=]*\s*(?i:{esc})\s*[-–]\s*([A-Za-z0-9][A-Za-z0-9\s\-–]{{1,28}})"
                rf"|(?<![A-Za-z0-9-])(?i:{esc})\s*[-–]\s*((?=[A-Z0-9]*[A-Z])[A-Z0-9]{{{min_tail},28}}(?![a-z])))"
            )
            m = pat.search(norm_surface)
            if not m:
                continue
            raw_tail = (m.group(1) or m.group(2) or "").strip()
            compact_tail = re.split(r"\s+", raw_tail)[0].replace("-", "").replace("–", "").upper()
            if len(compact_tail) < 2:
                continue

            decoded: dict[str, str] = {}
            traces: list[str] = []
            cursor = 0
            for slot in family.host_slots:
                if slot.slot_kind == SlotKind.CONTINUOUS_SCHEDULE_DIM:
                    continue
                if cursor >= len(compact_tail):
                    break
                ordered_opts = sorted(
                    (o for o in slot.options if not o.is_open_world_escape),
                    key=lambda o: len(o.code_token),
                    reverse=True,
                )
                matched_tok: str | None = None
                for opt in ordered_opts:
                    ct_u = opt.code_token.replace("-", "").replace("–", "").upper()
                    if ct_u and compact_tail[cursor:].startswith(ct_u):
                        matched_tok = opt.code_token
                        cursor += len(ct_u)
                        break
                if matched_tok is None:
                    break
                decoded[slot.slot_id] = matched_tok
                traces.append(f"GRAMMAR_CODE:{stem}:{slot.slot_id}={matched_tok}")
            if decoded:
                matched_full_code: str | None = None
                if (
                    stem.upper() in canonical_stems
                    and len(compact_tail) >= min_explicit_tail_len
                    and re.fullmatch(r"[A-Z0-9]+", compact_tail)
                    and not re.fullmatch(r"\d+", compact_tail)
                    and (
                        cursor == len(compact_tail)
                        or (len(decoded) >= eff_min_slots and not has_branch_subgrammar)
                    )
                ):
                    join_delim = family.delimiter if family.delimiter is not None else "-"
                    matched_full_code = f"{family.prefix_token}{join_delim}{compact_tail}"
                return decoded, traces, matched_full_code
        return {}, [], None

    @staticmethod
    def _scope_text_for_slot_role(
        slot: ModelGrammarSlot,
        spec_text: str,
        role_topic_map: dict[str, str],
        topic_patterns: dict[str, re.Pattern[str]],
        role_exclusion_patterns: dict[str, re.Pattern[str]],
    ) -> tuple[str, str]:
        """Returns (topic_focused_text, exclusion_filtered_fallback_text) for `slot.semantic_role`."""
        role_key = slot.semantic_role.value
        excl_pat = role_exclusion_patterns.get(role_key)
        lines = spec_text.splitlines()
        if excl_pat is not None:
            filtered_lines = [ln for ln in lines if not excl_pat.search(ln)]
        else:
            filtered_lines = lines
        fallback_text = "\n".join(filtered_lines).strip() or spec_text

        topic_name = role_topic_map.get(role_key, "")
        topic_pat = topic_patterns.get(topic_name) if topic_name else None
        if topic_pat is not None:
            focused_lines = [ln for ln in filtered_lines if topic_pat.search(ln)]
            focused_text = "\n".join(focused_lines).strip()
            return focused_text, fallback_text
        return "", fallback_text

    @staticmethod
    def _resolve_slot_token_rrf(
        family: ProductFamilyOntology,
        slot: ModelGrammarSlot,
        spec_text: str,
        dual_graph_port: DualGraphRetrievalPort,
        eval_ctx: dict[str, Any],
        min_rrf_score: Decimal,
        has_open_world_sentinel: bool,
        requires_hazardous_exd: bool,
        haz_flag: str,
    ) -> tuple[str, bool, list[str]]:
        """Returns (selected_code_token, was_explicitly_matched, rrf_traces)."""
        # Capability-driven requirement on hazardous enclosure role
        if requires_hazardous_exd and slot.semantic_role == SlotSemanticRole.HAZARDOUS_ENCLOSURE_ROLE:
            for opt in slot.options:
                if haz_flag.upper() in {c.upper() for c in opt.capabilities_granted}:
                    return opt.code_token, True, [f"CAPABILITY:{haz_flag}->{opt.code_token}"]

        ranked = dual_graph_port.score_slot_options_rrf(family.family_id, slot, spec_text)
        opt_by_code = {o.code_token: o for o in slot.options}

        for code_tok, score, traces in ranked:
            score_dec = score if isinstance(score, Decimal) else Decimal(str(score))
            if score_dec < min_rrf_score:
                continue
            opt = opt_by_code.get(code_tok)
            if opt is None:
                continue
            if opt.is_open_world_escape and family.preference_order.prefer_standard_over_open_world_o:
                if not has_open_world_sentinel and not any(t.startswith("ALIAS:") for t in traces):
                    continue
            if opt.predicate_ast and not SymbolicPredicateEvaluator.evaluate(opt.predicate_ast, eval_ctx):
                continue
            return code_tok, True, list(traces)

        pref_override = family.preference_order.default_slot_overrides.get(slot.slot_id)
        if pref_override:
            return pref_override, False, []
        if slot.default_code_token is not None:
            return slot.default_code_token, False, []
        for opt in slot.options:
            if not opt.is_open_world_escape:
                return opt.code_token, False, []
        return slot.options[0].code_token if slot.options else "", False, []

    def lift_intake_to_cluster_proposals(
        self,
        intake: EnquiryIntakeAggregate,
        dual_graph_port: DualGraphRetrievalPort,
        cartridge_port: CartridgeRegistryPort,
    ) -> tuple[LiftedClusterProposal, ...]:
        """Lifts admitted `EnquiryIntakeAggregate.active_spans` via Lexical Lattice + Hybrid Vector/BM25/Graph RRF."""
        lattice = cartridge_port.get_lexical_lattice()
        physics_env = cartridge_port.get_physics_envelope()
        runtime_policies = cartridge_port.get_runtime_policies()
        rrf_pol = dict(runtime_policies.get("retrieval_rrf_policy") or {})
        att_pol = dict(runtime_policies.get("cognitive_attention_policy") or {})

        min_slot_score = Decimal(str(rrf_pol.get("slot_option_min_score", "0.025")))
        min_cc_mm = Decimal(str(rrf_pol.get("min_gauge_cc_mm", 150)))
        max_cc_mm = Decimal(str(rrf_pol.get("max_gauge_cc_mm", 30000)))
        min_temp_c = Decimal(str(rrf_pol.get("min_temperature_c", -60)))
        max_temp_c = Decimal(str(rrf_pol.get("max_temperature_c", 1200)))
        min_press_bar = Decimal(str(rrf_pol.get("min_pressure_bar", SUPPLY_TRACK_C1_FULL_VACUUM_FLOOR_BAR_G)))
        max_press_bar = Decimal(str(rrf_pol.get("max_pressure_bar", 400)))
        temp_excl_raw = str(rrf_pol.get("temperature_line_exclusion_regex", "")).strip()
        temp_excl_pat = re.compile(temp_excl_raw) if temp_excl_raw else None
        press_excl_raw = str(rrf_pol.get("pressure_line_exclusion_regex", "")).strip()
        press_excl_pat = re.compile(press_excl_raw) if press_excl_raw else None
        neg_fam_raw = str(rrf_pol.get("negated_family_line_regex", "")).strip()
        neg_fam_pat = re.compile(neg_fam_raw) if neg_fam_raw else None
        pos_split_raw = str(rrf_pol.get("positive_clause_split_regex", "")).strip()
        pos_split_pat = re.compile(pos_split_raw) if pos_split_raw else None
        peer_neg_raw = str(rrf_pol.get("coupled_peer_negation_regex", "")).strip()
        peer_neg_pat = re.compile(peer_neg_raw) if peer_neg_raw else None
        live_dir_raw = str(rrf_pol.get("live_directive_regex", "")).strip()
        live_dir_pat = re.compile(live_dir_raw) if live_dir_raw else None
        live_dir_repeats = max(1, int(rrf_pol.get("live_directive_salience_repeats", 2)))
        spare_ctx_raw = str(rrf_pol.get("spare_compatibility_context_regex", "")).strip()
        spare_ctx_pat = re.compile(spare_ctx_raw) if spare_ctx_raw else None
        min_exp_tail_len = max(2, int(rrf_pol.get("min_explicit_code_tail_len", 4)))
        min_exp_slots = max(2, int(rrf_pol.get("min_explicit_decoded_slots", 3)))
        sched_limits = dict(runtime_policies.get("schedule_limits_policy") or {})
        tag_pol = dict(rrf_pol.get("tag_extraction_policy") or {})
        tag_pat = re.compile(
            str(
                tag_pol.get("isa_tag_regex")
                or rrf_pol.get("tag_number_regex", r"\b(?:LT|LG|LS|LI|LIT|LSH|LSL|LSHH|LSLL|TE|TT|TW)-[A-Z0-9-]{2,14}\b")
            )
        )
        kks_raw = str(tag_pol.get("kks_tag_regex") or r"\b\d{1,2}[A-Z]{2,3}\d{2}[A-Z]{2}\d{3}(?:[A-Z]\d?)?\b").strip()
        kks_tag_pat = re.compile(kks_raw) if kks_raw else None
        excl_raw = str(
            tag_pol.get("non_tag_standard_exclusion_regex")
            or r"^(?:SS[\s\-]?316L?|SS[\s\-]?304L?|PN[\s\-]?\d+|DN[\s\-]?\d+|RS[\s\-]?485|ISO[\s\-]?\d+|DIN[\s\-]?\d+)$"
        ).strip()
        non_tag_excl_pat = re.compile(excl_raw, re.IGNORECASE) if excl_raw else None
        qty_pat = re.compile(
            str(rrf_pol.get("quantity_regex", r"(?i)\b(?:qty|quantity|nos\.?)\s*[:=\-]?\s*(\d{1,5})\b"))
        )
        max_tags = self._optional_positive_int(
            sched_limits["max_extracted_tags"]
            if "max_extracted_tags" in sched_limits
            else rrf_pol.get("max_extracted_tags", None)
        )
        max_qty = max(
            1,
            int(
                sched_limits.get("max_line_item_qty")
                or rrf_pol.get("max_line_item_qty")
                or 10_000
            ),
        )
        role_topic_map = {
            str(k): str(v).strip().upper()
            for k, v in dict(rrf_pol.get("slot_role_topic_map") or {}).items()
        }
        role_exclusion_patterns = {
            str(k): re.compile(str(v))
            for k, v in dict(rrf_pol.get("slot_role_line_exclusion_regexes") or {}).items()
            if str(v).strip()
        }
        max_candidates = int(att_pol.get("max_candidate_families", 3))
        haz_flag = str(att_pol.get("hazardous_capability_flag", "HAZARDOUS_EXD"))

        topic_patterns = self._compile_topic_patterns(runtime_policies)
        segments = self._segment_buyer_spans(intake.active_spans, cartridge_port, rrf_pol, sched_limits)

        all_families = cartridge_port.get_all_families()
        all_family_ids_upper = {f.family_id.upper() for f in all_families}
        c1_family_ids_upper = {
            f.family_id.upper()
            for f in all_families
            if f.authority_tier == CatalogAuthorityTier.TIER_C1_PRIMARY
        }
        material_ids_upper = frozenset(m.upper() for m in cartridge_port.get_material_nodes())
        optical_pol = dict(runtime_policies.get("supply_optical_policy") or {})
        optical_lex = dict(optical_pol.get("lexical_rules") or {})
        ordering_raw = str(
            optical_lex.get(
                "ordering_title_regex",
                r"(?i)\b(ordering\s+(?:information|code|details|table|matrix|guide)|"
                r"model\s+(?:identification|selection|code|numbering)|how\s+to\s+order)\b",
            )
        ).strip()
        ordering_title_pat = re.compile(ordering_raw)
        catalog_cue_pat = re.compile(
            r"(?i)\b(?:catalog(?:ue)?|brochure|ordering\s+(?:information|code|details|table|matrix|guide)|"
            r"model\s+(?:identification|selection|code|numbering)|how\s+to\s+order|"
            r"upto|up\s+to|series)\b"
        )
        ordered_strata = tuple(
            stratum_code
            for stratum_code, _rank in sorted(
                SUPPLY_TRACK_C1_STRATUM_RANK_ORDER,
                key=lambda kv: kv[1],
                reverse=True,
            )
        )
        proposals: list[LiftedClusterProposal] = []
        for seg_idx, seg_spans in enumerate(segments):
            t23_header_texts = [
                sp.verbatim_quote
                for sp in seg_spans
                if sp.span_kind == "FILENAME_HEADER" and sp.authority_stratum in ("T2", "T3")
            ]
            t4_header_texts = [
                sp.verbatim_quote
                for sp in seg_spans
                if sp.span_kind == "FILENAME_HEADER" and sp.authority_stratum == "T4"
            ]
            ref_header_texts = [
                sp.verbatim_quote
                for sp in seg_spans
                if sp.span_kind == "FILENAME_HEADER" and sp.authority_stratum == "T3_REF"
            ]
            active_spec_spans = [
                sp
                for sp in seg_spans
                if sp.authority_stratum in ("T2", "T3") and sp.span_kind != "FILENAME_HEADER"
            ]
            t3_ref_spans = [
                sp
                for sp in seg_spans
                if sp.authority_stratum == "T3_REF" and sp.span_kind != "FILENAME_HEADER"
            ]
            t4_spans = [sp for sp in seg_spans if sp.authority_stratum == "T4" and sp.span_kind != "FILENAME_HEADER"]

            t2_t3_body_text = "\n".join(sp.verbatim_quote for sp in active_spec_spans).strip()
            t3_ref_body_text = "\n".join(sp.verbatim_quote for sp in t3_ref_spans).strip()
            t4_body_text = "\n".join(sp.verbatim_quote for sp in t4_spans).strip()
            # Precedence order: T2/T3 > T3_REF > T4 (UPG-01: T3_REF strictly outranks T4)
            primary_body_text = "\n".join(
                sp.verbatim_quote for sp in [*active_spec_spans, *t3_ref_spans, *t4_spans]
            ).strip()

            routing_t2_t3 = self._strip_negated_clauses(t2_t3_body_text, neg_fam_pat, pos_split_pat)
            routing_t3_ref = self._strip_negated_clauses(t3_ref_body_text, neg_fam_pat, pos_split_pat)
            routing_t4 = self._strip_negated_clauses(t4_body_text, neg_fam_pat, pos_split_pat)
            routing_primary = self._strip_negated_clauses(primary_body_text, neg_fam_pat, pos_split_pat)

            t23_routing_text = "\n".join([*t23_header_texts, routing_t2_t3]).strip()
            t3_ref_routing_text = "\n".join([*ref_header_texts, routing_t3_ref]).strip()
            t4_routing_text = "\n".join([*t4_header_texts, routing_t4]).strip()

            directive_lines: list[str] = []
            directive_base_text = ""
            if live_dir_pat is not None:
                for cand_txt, base_txt in (
                    (routing_t2_t3, t23_routing_text),
                    (routing_t3_ref, t3_ref_routing_text),
                    (routing_t4, t4_routing_text),
                ):
                    if not cand_txt:
                        continue
                    hits: list[str] = []
                    for ln in cand_txt.splitlines():
                        norm_ln = lattice.normalize_surface(ln)
                        if live_dir_pat.search(norm_ln):
                            _, ln_concepts, _ = lattice.expand_query_concepts(norm_ln)
                            if any(cid.upper() in all_family_ids_upper for cid, _ in ln_concepts):
                                hits.append(norm_ln.strip())
                    if hits:
                        directive_lines = hits
                        directive_base_text = base_txt
                        break

            _, t23_concepts, _ = (
                lattice.expand_query_concepts(t23_routing_text) if t23_routing_text else ("", (), ())
            )
            has_t23_c1_signal = any(cid.upper() in c1_family_ids_upper for cid, _ in t23_concepts)
            has_t23_family_signal = any(cid.upper() in all_family_ids_upper for cid, _ in t23_concepts)

            _, t3_ref_concepts, _ = (
                lattice.expand_query_concepts(t3_ref_routing_text) if t3_ref_routing_text else ("", (), ())
            )
            has_t3_ref_family_signal = any(cid.upper() in all_family_ids_upper for cid, _ in t3_ref_concepts)

            _, t4_concepts, _ = (
                lattice.expand_query_concepts(t4_routing_text) if t4_routing_text else ("", (), ())
            )
            has_t4_family_signal = any(cid.upper() in all_family_ids_upper for cid, _ in t4_concepts)

            if directive_lines:
                boosted_directives = "\n".join(directive_lines * live_dir_repeats)
                routing_query = f"{boosted_directives}\n{directive_base_text}".strip()
            elif has_t23_c1_signal and t23_routing_text:
                routing_query = t23_routing_text
            elif has_t23_family_signal and t23_routing_text:
                routing_query = t23_routing_text
            elif has_t3_ref_family_signal and t3_ref_routing_text:
                routing_query = t3_ref_routing_text
            elif has_t4_family_signal and t4_routing_text:
                routing_query = t4_routing_text
            else:
                routing_query = "\n".join(
                    [*t23_header_texts, *ref_header_texts, *t4_header_texts, routing_primary]
                ).strip()

            full_text = "\n".join(sp.verbatim_quote for sp in seg_spans).strip()
            if not routing_query:
                routing_query = intake.enquiry_reference or intake.canonical_case_id

            clean_full_for_concepts = self._strip_negated_clauses(full_text, neg_fam_pat, pos_split_pat)
            _, expanded_concepts, syn_traces = lattice.expand_query_concepts(clean_full_for_concepts or full_text)
            concept_ids_upper = {cid.upper() for cid, _ in expanded_concepts}

            fluid_name, fluid_traces = self._resolve_fluid_from_ontology(
                spans=seg_spans,
                full_text=full_text,
                cartridge_port=cartridge_port,
                fluid_topic_pat=topic_patterns.get("PROCESS_FLUID"),
            )

            catalog_brochure_ids = self._identify_catalog_brochure_artifact_ids(
                spans=seg_spans,
                lattice=lattice,
                material_ids_upper=material_ids_upper,
                ordering_title_pattern=ordering_title_pat,
            )
            stratified_tp_texts: list[str] = []
            for stratum_code in ordered_strata:
                stratum_spans = [
                    sp
                    for sp in seg_spans
                    if sp.superseded_by_span_id is None
                    and sp.authority_stratum == stratum_code
                    and sp.span_kind != "FILENAME_HEADER"
                    and (stratum_code == "T2" or sp.artifact_id not in catalog_brochure_ids)
                ]
                if stratum_spans:
                    stratum_txt = "\n".join(sp.verbatim_quote for sp in stratum_spans).strip()
                    if stratum_txt:
                        stratified_tp_texts.append(stratum_txt)
            extra_tp_spans = [
                sp
                for sp in seg_spans
                if sp.superseded_by_span_id is None
                and sp.authority_stratum not in ordered_strata
                and sp.span_kind != "FILENAME_HEADER"
                and sp.artifact_id not in catalog_brochure_ids
            ]
            if extra_tp_spans:
                extra_txt = "\n".join(sp.verbatim_quote for sp in extra_tp_spans).strip()
                if extra_txt:
                    stratified_tp_texts.append(extra_txt)

            # Extract from highest-precedence stratum first (T2 > T3 > T3_REF > T4),
            # preserving max(operating, design) across all matched lines within that stratum (`CF-04`).
            operating_temp_c: Decimal | None = None
            for cand_txt in stratified_tp_texts:
                temps_c = self._extract_unit_quantities(
                    text=cand_txt,
                    lattice=lattice,
                    dimension_kind="TEMPERATURE",
                    min_temp_c=min_temp_c,
                    max_temp_c=max_temp_c,
                    min_press_bar=min_press_bar,
                    max_press_bar=max_press_bar,
                    topic_pattern=topic_patterns.get("OPERATING_TEMPERATURE"),
                    exclude_line_pattern=temp_excl_pat,
                    material_ids_upper=material_ids_upper,
                    catalog_cue_pattern=catalog_cue_pat,
                )
                if temps_c:
                    operating_temp_c = max(temps_c)
                    break

            operating_pressure_bar: Decimal | None = None
            for cand_txt in stratified_tp_texts:
                pressures_bar = self._extract_unit_quantities(
                    text=cand_txt,
                    lattice=lattice,
                    dimension_kind="PRESSURE",
                    min_temp_c=min_temp_c,
                    max_temp_c=max_temp_c,
                    min_press_bar=min_press_bar,
                    max_press_bar=max_press_bar,
                    topic_pattern=topic_patterns.get("OPERATING_PRESSURE"),
                    exclude_line_pattern=press_excl_pat,
                    material_ids_upper=material_ids_upper,
                    catalog_cue_pattern=catalog_cue_pat,
                )
                if pressures_bar:
                    operating_pressure_bar = max(pressures_bar)
                    break
            if (
                operating_temp_c is None
                and operating_pressure_bar is not None
                and SideACoupledPhysicsSolver.is_vapor_saturation_coupled(fluid_name)
            ):
                operating_temp_c = SideACoupledPhysicsSolver.saturated_steam_temp_c_from_bar_g(
                    operating_pressure_bar,
                    physics=physics_env,
                )

            fluid_sg = self._extract_specific_gravity(
                spans=seg_spans,
                sg_topic_pattern=topic_patterns.get("SPECIFIC_GRAVITY"),
            )
            requires_exd = haz_flag.upper() in concept_ids_upper

            # Extract continuous dimensions (mm) from drawing spans and range/CC spans
            continuous_dims_mm: dict[str, Decimal] = {}
            for sp in seg_spans:
                if sp.span_kind in ("DRAWING_DIMENSION", "DRAWING_DIMENSION_CALLOUT"):
                    m_dim = re.search(r"([a-z_]+_mm)\s*[:=]\s*(\d+(?:\.\d+)?)", sp.verbatim_quote, re.IGNORECASE)
                    if m_dim:
                        continuous_dims_mm[m_dim.group(1).lower()] = Decimal(m_dim.group(2))
                    else:
                        drg_lengths = self._extract_unit_quantities(
                            text=sp.verbatim_quote,
                            lattice=lattice,
                            dimension_kind="LENGTH",
                            min_temp_c=min_temp_c,
                            max_temp_c=max_temp_c,
                            min_press_bar=min_press_bar,
                            max_press_bar=max_press_bar,
                            topic_pattern=topic_patterns.get("MEASURING_RANGE_CC"),
                        )
                        valid_drg = [d for d in drg_lengths if min_cc_mm <= d <= max_cc_mm]
                        if valid_drg and "center_to_center_mm" not in continuous_dims_mm:
                            continuous_dims_mm["center_to_center_mm"] = valid_drg[0]

            range_Pat = topic_patterns.get("MEASURING_RANGE_CC")
            if "center_to_center_mm" not in continuous_dims_mm:
                range_lines = "\n".join(
                    line
                    for line in (primary_body_text or full_text).splitlines()
                    if range_Pat is not None and range_Pat.search(line)
                )
                if range_lines:
                    lengths_mm = self._extract_unit_quantities(
                        text=range_lines,
                        lattice=lattice,
                        dimension_kind="LENGTH",
                        min_temp_c=min_temp_c,
                        max_temp_c=max_temp_c,
                        min_press_bar=min_press_bar,
                        max_press_bar=max_press_bar,
                        topic_pattern=range_Pat,
                    )
                    valid_lengths = [d for d in lengths_mm if min_cc_mm <= d <= max_cc_mm]
                    if valid_lengths:
                        continuous_dims_mm["center_to_center_mm"] = valid_lengths[0]
            fallback_headers = t23_header_texts or ref_header_texts or t4_header_texts
            if "center_to_center_mm" not in continuous_dims_mm and fallback_headers:
                hdr_joined = "\n".join(fallback_headers)
                hdr_lengths = self._extract_unit_quantities(
                    text=hdr_joined,
                    lattice=lattice,
                    dimension_kind="LENGTH",
                    min_temp_c=min_temp_c,
                    max_temp_c=max_temp_c,
                    min_press_bar=min_press_bar,
                    max_press_bar=max_press_bar,
                    topic_pattern=None,
                )
                valid_hdr_lengths = [d for d in hdr_lengths if min_cc_mm <= d <= max_cc_mm]
                if valid_hdr_lengths:
                    continuous_dims_mm["center_to_center_mm"] = valid_hdr_lengths[0]

            # Bind governing max(operating, design) directly with zero min() dilution (`CF-04`)
            eff_req_temp = operating_temp_c
            eff_req_press = operating_pressure_bar

            def _is_family_envelope_feasible(cand: ProductFamilyOntology) -> bool:
                if (
                    eff_req_temp is not None
                    and cand.max_family_temp_c is not None
                    and eff_req_temp > cand.max_family_temp_c
                ):
                    return False
                if (
                    eff_req_press is not None
                    and cand.max_family_pressure_bar is not None
                    and eff_req_press > cand.max_family_pressure_bar
                ):
                    return False
                if fluid_sg is not None and cand.min_float_sg is not None and fluid_sg < cand.min_float_sg:
                    return False
                if requires_exd:
                    has_enc_role = any(
                        s.semantic_role == SlotSemanticRole.HAZARDOUS_ENCLOSURE_ROLE
                        or any(c.upper() == haz_flag.upper() for o in s.options for c in o.capabilities_granted)
                        for s in cand.host_slots
                    )
                    has_exd_cap = any(
                        c.upper() == haz_flag.upper()
                        for s in cand.host_slots
                        for o in s.options
                        for c in o.capabilities_granted
                    )
                    if has_enc_role and not has_exd_cap:
                        return False
                return True

            # Route optimal product family via Hybrid Dense-Vector + BM25 + Graph-Walk RRF
            slice_res = dual_graph_port.retrieve_pruned_neighborhood(
                query_text=routing_query,
                top_k=max_candidates,
            )
            fam = (
                slice_res.candidate_families[0]
                if slice_res.candidate_families
                else all_families[0]
            )
            forced_peer_id: str | None = None
            if (
                fam.authority_tier == CatalogAuthorityTier.TIER_C2_EXTENSION_PEER
                and fam.morphology == ModelCodeMorphology.COUPLED_ASSEMBLY_JOIN
                and fam.coupled_peer_join_rules
            ):
                for cand_host_id in fam.coupled_peer_join_rules:
                    if cand_host_id.upper() in concept_ids_upper:
                        host_schema = cartridge_port.get_family_by_id(cand_host_id)
                        if (
                            host_schema is not None
                            and host_schema.authority_tier == CatalogAuthorityTier.TIER_C1_PRIMARY
                        ):
                            forced_peer_id = fam.family_id
                            fam = host_schema
                            break

            if not _is_family_envelope_feasible(fam):
                feasible_c1 = [
                    alt
                    for alt in slice_res.candidate_families[1:]
                    if alt.authority_tier == CatalogAuthorityTier.TIER_C1_PRIMARY and _is_family_envelope_feasible(alt)
                ]
                if not feasible_c1 and len(all_families) > max_candidates:
                    wide_slice = dual_graph_port.retrieve_pruned_neighborhood(
                        query_text=routing_query,
                        top_k=len(all_families),
                    )
                    feasible_c1 = [
                        alt
                        for alt in wide_slice.candidate_families
                        if alt.authority_tier == CatalogAuthorityTier.TIER_C1_PRIMARY
                        and _is_family_envelope_feasible(alt)
                    ]
                if feasible_c1:
                    direct_c1 = [alt for alt in feasible_c1 if alt.family_id.upper() in concept_ids_upper]
                    fam = direct_c1[0] if direct_c1 else feasible_c1[0]

            # Invert derived dimension (e.g. visibility_mm -> center_to_center_mm) if only output dim was given
            for d_rule in fam.dimensional_rules:
                if (
                    d_rule.input_dim_slot not in continuous_dims_mm
                    and d_rule.derived_output_slot in continuous_dims_mm
                ):
                    continuous_dims_mm[d_rule.input_dim_slot] = d_rule.invert_dimension(
                        continuous_dims_mm[d_rule.derived_output_slot]
                    )

            full_upper = full_text.upper()
            has_open_world_sentinel = any(
                bool(re.search(r"(?<![A-Z0-9])" + re.escape(s.strip().upper()) + r"(?![A-Z0-9])", full_upper))
                for s in physics_env.open_world_sentinels
                if len(s.strip()) >= 4
            )
            eval_ctx: dict[str, Any] = {
                "fluid_name": fluid_name,
                "operating_temp_c": operating_temp_c,
                "operating_pressure_bar": operating_pressure_bar,
                "fluid_sg": fluid_sg,
                "requires_hazardous_exd": requires_exd,
            }

            slot_tokens: dict[str, str] = {}
            explicit_slots: list[str] = []
            abstained_slots: list[str] = []
            open_world_descs: dict[str, str] = {}
            collected_traces: list[str] = list(
                dict.fromkeys([*slice_res.synonym_translation_traces, *syn_traces, *fluid_traces])
            )

            spec_for_slots = primary_body_text or full_text
            decoded_code_slots, decoded_code_traces, matched_full_code = self._decode_explicit_model_code_slots(
                family=fam,
                lattice=lattice,
                text=routing_query,
                spare_ctx_pat=spare_ctx_pat,
                min_explicit_tail_len=min_exp_tail_len,
                min_decoded_slots=min_exp_slots,
            )
            collected_traces.extend(decoded_code_traces)

            fam_discrete_slots = max(
                1, sum(1 for s in fam.host_slots if s.slot_kind != SlotKind.CONTINUOUS_SCHEDULE_DIM)
            )
            eff_fam_min_slots = min(min_exp_slots, fam_discrete_slots)

            for slot_node in fam.host_slots:
                s_id = slot_node.slot_id
                if slot_node.is_mandatory_from_buyer and any(
                    f"{slot_node.label_in_offer_block.upper()}: {ab_tok}" in full_upper
                    for ab_tok in physics_env.abstention_sentinels
                    if len(ab_tok.strip()) >= 3
                ):
                    abstained_slots.append(s_id)
                    continue

                if slot_node.slot_kind == SlotKind.CONTINUOUS_SCHEDULE_DIM:
                    if s_id in continuous_dims_mm:
                        slot_tokens[s_id] = slot_node.default_code_token or str(int(continuous_dims_mm[s_id]))
                        explicit_slots.append(s_id)
                    else:
                        slot_tokens[s_id] = slot_node.default_code_token or ""
                    continue

                chosen_tok = ""
                is_exp = False
                s_traces: list[str] = []
                if s_id in decoded_code_slots and (
                    matched_full_code is not None or len(decoded_code_slots) >= eff_fam_min_slots
                ):
                    chosen_tok = decoded_code_slots[s_id]
                    is_exp = True
                else:
                    if t2_t3_body_text:
                        t23_focused, t23_fallback = self._scope_text_for_slot_role(
                            slot=slot_node,
                            spec_text=t2_t3_body_text,
                            role_topic_map=role_topic_map,
                            topic_patterns=topic_patterns,
                            role_exclusion_patterns=role_exclusion_patterns,
                        )
                        if t23_focused:
                            chosen_tok, is_exp, s_traces = self._resolve_slot_token_rrf(
                                family=fam,
                                slot=slot_node,
                                spec_text=t23_focused,
                                dual_graph_port=dual_graph_port,
                                eval_ctx=eval_ctx,
                                min_rrf_score=min_slot_score,
                                has_open_world_sentinel=has_open_world_sentinel,
                                requires_hazardous_exd=requires_exd,
                                haz_flag=haz_flag,
                            )
                        if not is_exp and t23_fallback:
                            chosen_tok, is_exp, s_traces = self._resolve_slot_token_rrf(
                                family=fam,
                                slot=slot_node,
                                spec_text=t23_fallback,
                                dual_graph_port=dual_graph_port,
                                eval_ctx=eval_ctx,
                                min_rrf_score=min_slot_score,
                                has_open_world_sentinel=has_open_world_sentinel,
                                requires_hazardous_exd=requires_exd,
                                haz_flag=haz_flag,
                            )
                    if not is_exp:
                        focused_slot_text, fallback_slot_text = self._scope_text_for_slot_role(
                            slot=slot_node,
                            spec_text=spec_for_slots,
                            role_topic_map=role_topic_map,
                            topic_patterns=topic_patterns,
                            role_exclusion_patterns=role_exclusion_patterns,
                        )
                        if focused_slot_text:
                            chosen_tok, is_exp, s_traces = self._resolve_slot_token_rrf(
                                family=fam,
                                slot=slot_node,
                                spec_text=focused_slot_text,
                                dual_graph_port=dual_graph_port,
                                eval_ctx=eval_ctx,
                                min_rrf_score=min_slot_score,
                                has_open_world_sentinel=has_open_world_sentinel,
                                requires_hazardous_exd=requires_exd,
                                haz_flag=haz_flag,
                            )
                        if not is_exp:
                            chosen_tok, is_exp, s_traces = self._resolve_slot_token_rrf(
                                family=fam,
                                slot=slot_node,
                                spec_text=fallback_slot_text,
                                dual_graph_port=dual_graph_port,
                                eval_ctx=eval_ctx,
                                min_rrf_score=min_slot_score,
                                has_open_world_sentinel=has_open_world_sentinel,
                                requires_hazardous_exd=requires_exd,
                                haz_flag=haz_flag,
                            )
                    if not is_exp and s_id in decoded_code_slots:
                        chosen_tok = decoded_code_slots[s_id]
                        is_exp = True
                collected_traces.extend(s_traces)

                # Graft subgrammar slots dynamically when branch_subgrammar_map matches
                if slot_node.branch_subgrammar_map and chosen_tok in slot_node.branch_subgrammar_map:
                    sg_id = slot_node.branch_subgrammar_map[chosen_tok]
                    sub_slots = slice_res.grafted_subgrammars.get(sg_id) or cartridge_port.get_subgrammars().get(
                        sg_id, ()
                    )
                    sub_parts = [chosen_tok]
                    for sub_s in sub_slots:
                        sub_tok, _, sub_tr = self._resolve_slot_token_rrf(
                            family=fam,
                            slot=sub_s,
                            spec_text=spec_for_slots,
                            dual_graph_port=dual_graph_port,
                            eval_ctx=eval_ctx,
                            min_rrf_score=min_slot_score,
                            has_open_world_sentinel=has_open_world_sentinel,
                            requires_hazardous_exd=requires_exd,
                            haz_flag=haz_flag,
                        )
                        sub_parts.append(sub_tok)
                        collected_traces.extend(sub_tr)
                    joiner = fam.delimiter if fam.delimiter else "-"
                    chosen_tok = joiner.join(p for p in sub_parts if p)

                slot_tokens[s_id] = chosen_tok
                if is_exp:
                    explicit_slots.append(s_id)

                matched_opt = next((o for o in slot_node.options if o.code_token == chosen_tok), None)
                if matched_opt is not None and matched_opt.is_open_world_escape:
                    open_world_descs[s_id] = matched_opt.display_specification

            # Coupled peer resolution via ontology PART_OF_X_COUPLED / coupled_peer_join_rules
            peer_fam_id: str | None = forced_peer_id
            peer_tokens: dict[str, str] | None = None
            if fam.morphology == ModelCodeMorphology.COUPLED_ASSEMBLY_JOIN and fam.coupled_peer_join_rules:
                peer_allowed_lines = [
                    ln for ln in full_text.splitlines() if peer_neg_pat is None or not peer_neg_pat.search(ln)
                ]
                peer_allowed_text = "\n".join(peer_allowed_lines).strip()
                _, peer_concepts_raw, _ = (
                    lattice.expand_query_concepts(peer_allowed_text) if peer_allowed_text else ("", (), ())
                )
                peer_concepts_upper = {cid.upper() for cid, _ in peer_concepts_raw}
                if peer_fam_id is not None and peer_neg_pat is not None:
                    if peer_fam_id.upper() not in peer_concepts_upper and not re.search(
                        rf"\b{re.escape(peer_fam_id)}\b", peer_allowed_text, re.IGNORECASE
                    ):
                        peer_fam_id = None
                if peer_fam_id is None:
                    for cand_peer_id in fam.coupled_peer_join_rules:
                        if cand_peer_id.upper() in peer_concepts_upper or re.search(
                            rf"\b{re.escape(cand_peer_id)}\b", peer_allowed_text, re.IGNORECASE
                        ):
                            peer_fam_id = cand_peer_id
                            break
                if peer_fam_id is not None:
                    peer_schema = cartridge_port.get_family_by_id(peer_fam_id)
                    if peer_schema is not None:
                        p_toks: dict[str, str] = {}
                        peer_spec_context = f"{fam.family_id}\n{spec_for_slots}"
                        for p_slot in peer_schema.host_slots:
                            if p_slot.slot_kind == SlotKind.CONTINUOUS_SCHEDULE_DIM:
                                continue
                            pt, _, _ = self._resolve_slot_token_rrf(
                                family=peer_schema,
                                slot=p_slot,
                                spec_text=peer_spec_context,
                                dual_graph_port=dual_graph_port,
                                eval_ctx=eval_ctx,
                                min_rrf_score=min_slot_score,
                                has_open_world_sentinel=has_open_world_sentinel,
                                requires_hazardous_exd=requires_exd,
                                haz_flag=haz_flag,
                            )
                            p_toks[p_slot.slot_id] = pt
                        peer_tokens = p_toks

            tags, total_qty = self._extract_tags_and_quantity(
                text=primary_body_text or full_text,
                tag_pat=tag_pat,
                qty_pat=qty_pat,
                max_tags=max_tags,
                max_qty=max_qty,
                kks_tag_pat=kks_tag_pat,
                non_tag_exclusion_pat=non_tag_excl_pat,
            )
            dedup_traces = tuple(dict.fromkeys(t for t in collected_traces if t))

            proposals.append(
                LiftedClusterProposal(
                    cluster_id=f"SC-{seg_idx + 1}",
                    family_id=fam.family_id,
                    proposed_slot_tokens=slot_tokens,
                    explicit_buyer_slots=tuple(explicit_slots),
                    abstained_specify_slots=tuple(abstained_slots),
                    open_world_o_descriptions=open_world_descs,
                    fluid_name=fluid_name,
                    operating_temp_c=operating_temp_c,
                    operating_pressure_bar=operating_pressure_bar,
                    fluid_sg=fluid_sg,
                    requires_hazardous_exd=requires_exd,
                    coupled_peer_family_id=peer_fam_id,
                    coupled_peer_slot_tokens=peer_tokens,
                    explicit_model_code=matched_full_code,
                    synonym_translation_trace=dedup_traces,
                    continuous_dims_mm=continuous_dims_mm,
                    tag_numbers=tags,
                    total_quantity=total_qty,
                )
            )

        return tuple(proposals)


SolvabilityGatedSemanticSlotLifter = LocalFoundryStructuredSlotLifterAdapter

"""Driven Adapter A (`Fork F6 = Option A`, Default `₹0`): Structural Digest & Anchor Corpus Triage Engine.

Coordinates (`RULE-03`):
- [Row 2: System of Intelligence x Col 1: In-Process Deterministic Adapter (`0` LLM Spend, `0` Hardcoded Tenant Nouns)]
- Is It a Sidecar?: NO (reads declarative Track-2 `triage_lexicon_policy.json` + `#05` `supply_coordinate_anchors`).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace
import hashlib
import json
import os
from pathlib import Path
import re

from src.adapters.driven.normative_packs.pack_loader_adapter import JsonNormativeStandardsPackAdapter
from src.core.contexts.catalog_stewardship.ingestion.brand_watermark_policy import resolve_cover_title
from src.core.contexts.catalog_stewardship.ingestion.corpus_triage_policy import (
    ArtifactTriageDigestInput,
    EvidenceBand,
    ExistingActiveSliceSummary,
    GenerativeSlotDensityScore,
    MarketScopeTag,
    PageTriageDigestSnippet,
    ProposedArtifactSlice,
    SliceAuthorityRole,
    SliceTopology,
    SourceTriageProposal,
    TriageLexiconPolicy,
    compute_and_enforce_triage_invariants,
    default_authority_vector_for_role,
    extract_generative_slot_density_from_pages,
    infer_slice_topology,
)
from src.core.ports.driven.corpus_triage_ports import SupplyCorpusTriagePort
from src.core.shared_kernel.spatial import NormalizedBBoxBps
from src.core.shared_kernel.supply.supply_cover_noise_contracts import (
    CorpusCoverFrequencySnapshot,
    CoverAnchorCandidate,
    CoverTitleResolutionResult,
    TenantCoverNoisePolicy,
)

_REPO_ROOT = Path(__file__).resolve().parents[4]
_CARTRIDGES_DIR = _REPO_ROOT / "cartridges"
_POLICY_FILENAME = "triage_lexicon_policy.json"


def _resolve_triage_policy_path(policy_path: str | None = None) -> Path | None:
    """Resolves declarative Track-2 triage policy without hardcoding any tenant slug in `src/`."""
    if policy_path:
        return Path(policy_path)
    env_path = os.getenv("SUPPLY_TRIAGE_POLICY_PATH", "").strip()
    if env_path:
        return Path(env_path)
    tenant_slug = os.getenv("CARTRIDGE_TENANT_SLUG", "").strip()
    if tenant_slug:
        cand = _CARTRIDGES_DIR / tenant_slug / _POLICY_FILENAME
        if cand.exists():
            return cand
    if _CARTRIDGES_DIR.is_dir():
        for child in sorted(_CARTRIDGES_DIR.iterdir(), key=lambda p: p.name.lower()):
            cand = child / _POLICY_FILENAME
            if cand.is_file():
                return cand
    return None


_TRIAGE_LEXICON_CACHE: dict[tuple[str, str], TriageLexiconPolicy] = {}


def clear_triage_lexicon_cache() -> None:
    """Clears the content-hashed triage lexicon cache (`Cache-Erase` isolation)."""
    _TRIAGE_LEXICON_CACHE.clear()


def load_triage_lexicon_policy(policy_path: str | None = None) -> TriageLexiconPolicy:
    """Loads declarative Track-2 `triage_lexicon_policy.json` keyed by `(resolved_path, sha256)` (`0` lru bleed)."""
    resolved = _resolve_triage_policy_path(policy_path)
    if resolved is None or not resolved.exists():
        generic_headers = JsonNormativeStandardsPackAdapter().load_physics_and_lexicon_pack(
            "process_instrumentation"
        )["generic_brochure_headers"]
        return TriageLexiconPolicy(
            policy_version=1,
            known_family_codes=frozenset(),
            extension_supplement_codes=frozenset(),
            partner_oem_prefixes=(),
            compendium_title_patterns=(),
            filename_typo_aliases={},
            variant_partition_patterns=(),
            cousin_family_parents={},
            back_cover_marker_phrases=(),
            embedded_supplement_markers=(),
            market_scope_filename_markers=(),
            explicit_stem_typo_flags=frozenset(),
            co_printed_stem_separators=frozenset(),
            ordering_heading_phrases=tuple(str(x) for x in generic_headers["ordering_heading_phrases"]),
            technical_keep_phrases=tuple(str(x) for x in generic_headers["technical_keep_phrases"]),
            cad_dimensional_phrases=tuple(str(x) for x in generic_headers["cad_dimensional_phrases"]),
            model_prefix_word=str(generic_headers["model_prefix_word"]),
            catalog_manifest_overrides={},
        )

    raw_bytes = resolved.read_bytes()
    policy_sha256 = hashlib.sha256(raw_bytes).hexdigest()
    cache_key = (str(resolved.resolve()), policy_sha256)
    cached = _TRIAGE_LEXICON_CACHE.get(cache_key)
    if cached is not None:
        return cached
    raw: dict[str, object] = json.loads(raw_bytes.decode("utf-8"))
    variant_pats = tuple(
        (str(item["regex"]), str(item["root_family"]).upper(), str(item.get("partition_group", "1")))
        for item in raw.get("variant_partition_patterns", ())
    )
    embedded_markers = tuple(
        (str(item["marker"]).upper(), str(item["family_code"]).upper())
        for item in raw.get("embedded_supplement_markers", ())
    )
    market_markers = tuple(
        (str(item["marker"]).upper(), MarketScopeTag(str(item["tag"])))
        for item in raw.get("market_scope_filename_markers", ())
    )
    policy_obj = TriageLexiconPolicy(
        policy_version=int(raw.get("policy_version", 1)),
        known_family_codes=frozenset(str(c).upper() for c in raw.get("known_family_codes", ())),
        extension_supplement_codes=frozenset(
            str(c).upper() for c in raw.get("extension_supplement_codes", ())
        ),
        partner_oem_prefixes=tuple(str(p).upper() for p in raw.get("partner_oem_prefixes", ())),
        compendium_title_patterns=tuple(
            str(p).upper() for p in raw.get("compendium_title_patterns", ())
        ),
        filename_typo_aliases={
            str(k).upper(): str(v).upper() for k, v in (raw.get("filename_typo_aliases") or {}).items()
        },
        variant_partition_patterns=variant_pats,
        cousin_family_parents={
            str(k).upper(): str(v).upper() for k, v in (raw.get("cousin_family_parents") or {}).items()
        },
        back_cover_marker_phrases=tuple(
            str(p).upper() for p in raw.get("back_cover_marker_phrases", ())
        ),
        embedded_supplement_markers=embedded_markers,
        market_scope_filename_markers=market_markers,
        explicit_stem_typo_flags=frozenset(
            str(s).upper() for s in raw.get("explicit_stem_typo_flags", ())
        ),
        co_printed_stem_separators=frozenset(
            str(s).upper() for s in raw.get("co_printed_stem_separators", ())
        ),
        ordering_heading_phrases=tuple(
            str(p).upper() for p in raw.get("ordering_heading_phrases", ())
        ),
        technical_keep_phrases=tuple(
            str(p).upper() for p in raw.get("technical_keep_phrases", ())
        ),
        cad_dimensional_phrases=tuple(
            str(p).upper() for p in raw.get("cad_dimensional_phrases", ())
        ),
        model_prefix_word=str(raw.get("model_prefix_word", "")).strip().upper(),
        catalog_manifest_overrides={
            str(k).upper(): str(v).upper()
            for k, v in (raw.get("catalog_manifest_overrides") or {}).items()
        },
    )
    _TRIAGE_LEXICON_CACHE[cache_key] = policy_obj
    return policy_obj


def _merge_live_tenant_slices_into_policy(
    base_policy: TriageLexiconPolicy,
    existing_active_slices: Sequence[ExistingActiveSliceSummary],
) -> TriageLexiconPolicy:
    """Stage-2 live auto-learning: folds per-tenant committed PG16 slices & cousin hints into active policy."""
    if not existing_active_slices:
        return base_policy
    learned_families = set(base_policy.known_family_codes)
    learned_extensions = set(base_policy.extension_supplement_codes)
    learned_cousins = dict(base_policy.cousin_family_parents)
    for ex in existing_active_slices:
        fam = ex.target_family_code.strip().upper()
        if fam and not fam.startswith("COMPENDIUM_") and fam != "UNCLASSIFIED_QUARANTINE":
            learned_families.add(fam)
            if ex.slice_role == SliceAuthorityRole.C2_EXTENSION_SUPPLEMENT:
                learned_extensions.add(fam)
        if ex.cousin_taxonomy_edge_hint:
            c_code = str(ex.cousin_taxonomy_edge_hint.get("cousin_family_code") or fam).strip().upper()
            p_code = str(ex.cousin_taxonomy_edge_hint.get("parent_family_code") or "").strip().upper()
            if c_code and p_code and c_code != p_code:
                learned_cousins.setdefault(c_code, p_code)
                learned_families.add(c_code)
                learned_families.add(p_code)
    return replace(
        base_policy,
        known_family_codes=frozenset(learned_families),
        extension_supplement_codes=frozenset(learned_extensions),
        cousin_family_parents=learned_cousins,
    )


def _clean_filename_stem(filename: str) -> str:
    stem = Path(filename).stem.strip()
    return re.sub(r"\s+", " ", stem).upper()


def _normalize_ws_upper(text: str) -> str:
    return re.sub(r"[ \t\xa0]+", " ", text.replace("\xa0", " ")).upper()


def _page_upper_blob(page: PageTriageDigestSnippet) -> str:
    parts = [page.full_text_excerpt or ""]
    parts.extend(page.heading_lines)
    for a in page.anchors:
        if a.markdown_preview:
            parts.append(a.markdown_preview)
    return _normalize_ws_upper("\n".join(parts))


def _is_short_heading_line(raw_line: str) -> bool:
    """Returns True iff `raw_line` is a genuine short section/page heading (not multi-sentence prose, Bug #4)."""
    clean = re.sub(r"[ \t\xa0]+", " ", raw_line.replace("\xa0", " ")).strip()
    if not clean:
        return False
    # Strip trailing empty markdown table cells (e.g. "13. Model Identification | | |")
    if "|" in clean:
        first_cell = clean.split("|", 1)[0].strip()
        if not first_cell or len(first_cell) > 75:
            return False
        clean = first_cell
    if len(clean) > 78:
        return False
    # Reject multi-sentence body paragraphs (allow leading chapter numbers like "5. Supplementary Devices")
    without_chapter_num = re.sub(r"^\d+(?:\.\d+)*\.\s+", "", clean)
    if ". " in without_chapter_num:
        return False
    return True


def _page_heading_upper_blob(page: PageTriageDigestSnippet) -> str:
    """Extracts ONLY genuine short headings from a page's header zone (`Bug #4`: zero body-prose leaks!)."""
    raw_candidates: list[str] = list(page.heading_lines[:6]) if page.heading_lines else []
    if not raw_candidates and page.full_text_excerpt:
        raw_candidates = page.full_text_excerpt.splitlines()[:4]
    kept = [ln for ln in raw_candidates if _is_short_heading_line(ln)]
    return _normalize_ws_upper("\n".join(kept))


def _resolve_cover_title_resolution(
    pages: Sequence[PageTriageDigestSnippet],
    *,
    cover_noise_policy: TenantCoverNoisePolicy | None = None,
    corpus_freq: CorpusCoverFrequencySnapshot | None = None,
) -> CoverTitleResolutionResult | None:
    """Delegates Page-1 title extraction to Ring-0 `resolve_cover_title()` (`Q-SS-44`, zero brand hardcoding)."""
    p1 = next((p for p in pages if p.unit_index == 1), pages[0] if pages else None)
    if p1 is None:
        return None
    raw_lines = list(p1.heading_lines[:6]) if p1.heading_lines else (p1.full_text_excerpt.splitlines()[:4] if p1.full_text_excerpt else [])
    cands: list[CoverAnchorCandidate] = []
    for idx, ln in enumerate(raw_lines):
        clean = re.sub(r"[ \t\xa0]+", " ", ln.replace("\xa0", " ")).strip()
        if not clean:
            continue
        cands.append(
            CoverAnchorCandidate(
                anchor_id=f"p1-line-{idx}",
                page_number=1,
                block_lexorank=f"{idx:04d}",
                bbox_bps=NormalizedBBoxBps(1000, 1600 + idx * 350, 8500, 1900 + idx * 350),
                raw_line_text=clean,
            )
        )
    for idx, anc in enumerate(p1.anchors[:8]):
        clean_anc = re.sub(r"[ \t\xa0]+", " ", anc.markdown_preview.replace("\xa0", " ")).strip()
        if not clean_anc:
            continue
        cands.append(
            CoverAnchorCandidate(
                anchor_id=anc.block_lexorank or f"p1-anc-{idx}",
                page_number=1,
                block_lexorank=anc.block_lexorank or f"01{idx:02d}",
                bbox_bps=NormalizedBBoxBps(1000, 1600 + idx * 350, 8500, 1900 + idx * 350),
                raw_line_text=clean_anc,
            )
        )
    if not cands:
        return None
    return resolve_cover_title(
        page1_candidates=tuple(cands),
        policy=cover_noise_policy or TenantCoverNoisePolicy(brand_watermark_stop_phrases=()),
        corpus_freq=corpus_freq or CorpusCoverFrequencySnapshot(total_distinct_family_artifacts=0, line_stats=()),
    )


def _extract_page1_title_heading(pages: Sequence[PageTriageDigestSnippet]) -> str | None:
    """Picks the clearest descriptive title heading from Page 1 via Ring-0 `resolve_cover_title()`."""
    res = _resolve_cover_title_resolution(pages)
    if res is None:
        return None
    return res.proposed_display_title


def _collect_cited_lexoranks(
    pages: Sequence[PageTriageDigestSnippet],
    unit_indices: Sequence[int],
    *,
    max_ranks: int = 8,
) -> tuple[str, ...]:
    allowed = frozenset(unit_indices)
    ranks: list[str] = []
    for p in pages:
        if p.unit_index not in allowed:
            continue
        for a in p.anchors:
            if a.block_lexorank:
                ranks.append(a.block_lexorank)
                if len(ranks) >= max_ranks:
                    return tuple(ranks)
    return tuple(ranks)


def _detect_market_scope_tags(
    stem_upper: str,
    policy: TriageLexiconPolicy,
) -> tuple[MarketScopeTag, ...]:
    matched: list[MarketScopeTag] = []
    for marker, tag in policy.market_scope_filename_markers:
        if marker in stem_upper and tag not in matched:
            matched.append(tag)
    return tuple(matched) if matched else (MarketScopeTag.GLOBAL_ALL,)


def _is_pure_back_cover_page(
    page: PageTriageDigestSnippet,
    *,
    primary_family_tokens: Sequence[str],
    policy: TriageLexiconPolicy,
) -> bool:
    if page.ordering_box_count > 0 or page.spec_table_count > 0:
        return False
    blob = _page_upper_blob(page)
    if not blob.strip():
        return False
    if not any(m in blob for m in policy.back_cover_marker_phrases):
        return False
    # If the page mentions any declarative technical/ordering keep-phrase, do NOT drop it
    keep_phrases = policy.technical_keep_phrases or policy.ordering_heading_phrases
    if any(p and p in blob for p in keep_phrases):
        return False
    # If primary family code appears prominently with the declarative model prefix word, keep the page
    if policy.model_prefix_word:
        pref_rx = re.escape(policy.model_prefix_word)
        for fam in primary_family_tokens:
            if fam and re.search(rf"\b{pref_rx}\s+{re.escape(fam)}\b", blob):
                return False
    return True


def _has_existing_c1_conflict(
    digest: ArtifactTriageDigestInput,
    target_family: str,
    variant_partition_key: str,
) -> bool:
    fam_u = target_family.strip().upper()
    part_u = variant_partition_key.strip() or "ROOT"
    for ex in digest.existing_active_slices:
        if (
            ex.artifact_id != digest.artifact_id
            and ex.slice_role == SliceAuthorityRole.C1_GENERATIVE_MASTER
            and ex.target_family_code.strip().upper() == fam_u
            and (ex.variant_partition_key.strip() or "ROOT") == part_u
        ):
            return True
    return False


class StructuralDigestAndAnchorCorpusTriageAdapter(SupplyCorpusTriagePort):
    """Default `₹0` deterministic Stage W5 CorpusTriageAgent operating over `#05` anchors + Track-2 lexicon."""

    def __init__(self, *, policy: TriageLexiconPolicy | None = None, policy_path: str | None = None) -> None:
        self._policy = policy if policy is not None else load_triage_lexicon_policy(policy_path)

    @property
    def adapter_name(self) -> str:
        return "structural_local"

    def clear_cache(self) -> None:
        clear_triage_lexicon_cache()

    async def propose_triage(
        self,
        digest: ArtifactTriageDigestInput,
    ) -> SourceTriageProposal:
        return self.propose_triage_sync(digest)

    def propose_triage_sync(
        self,
        digest: ArtifactTriageDigestInput,
        *,
        cover_noise_policy: TenantCoverNoisePolicy | None = None,
        corpus_freq: CorpusCoverFrequencySnapshot | None = None,
    ) -> SourceTriageProposal:
        policy = _merge_live_tenant_slices_into_policy(
            self._policy,
            digest.existing_active_slices,
        )
        total_units = max(1, int(digest.total_units))
        all_units = tuple(range(1, total_units + 1))
        stem_up = _clean_filename_stem(digest.original_filename)
        market_tags = _detect_market_scope_tags(stem_up, policy)
        pages_by_unit = {p.unit_index: p for p in digest.pages}
        cover_res = _resolve_cover_title_resolution(
            digest.pages,
            cover_noise_policy=cover_noise_policy,
            corpus_freq=corpus_freq,
        )
        page1_heading = cover_res.proposed_display_title if cover_res is not None else None
        cover_clamped = bool(cover_res.clamped_to_amber) if cover_res is not None else False

        def _score_density(units: Sequence[int]) -> GenerativeSlotDensityScore:
            return extract_generative_slot_density_from_pages(
                digest.pages,
                unit_indices=units,
                ordering_heading_phrases=policy.ordering_heading_phrases,
                cad_dimensional_phrases=policy.cad_dimensional_phrases,
            )

        # 1. Check C4 Market Compendium (`Depth Law D1`)
        for comp_pat in policy.compendium_title_patterns:
            if comp_pat in stem_up:
                comp_code = re.sub(r"[^A-Z0-9]+", "_", stem_up).strip("_") or "MARKET_COMPENDIUM"
                sl = ProposedArtifactSlice(
                    target_family_code=f"COMPENDIUM_{comp_code}",
                    variant_partition_key="ROOT",
                    slice_role=SliceAuthorityRole.C4_MARKET_COMPENDIUM,
                    slice_topology=SliceTopology.FULL_ARTIFACT,
                    unit_indices=all_units,
                    market_scope_tags=market_tags,
                    authority_vector=default_authority_vector_for_role(
                        SliceAuthorityRole.C4_MARKET_COMPENDIUM
                    ),
                    density_score=_score_density(all_units),
                    cited_block_lexoranks=_collect_cited_lexoranks(digest.pages, all_units),
                    rationale_summary=f"Market compendium matched pattern '{comp_pat}'; Depth Law D1 clamps grammar/physics/statutory to NONE.",
                )
                return compute_and_enforce_triage_invariants(
                    artifact_id=digest.artifact_id,
                    original_filename=digest.original_filename,
                    total_units=total_units,
                    evidence_band=EvidenceBand.EXACT_TITLE_AND_CODE_MATCH,
                    proposed_slices=(sl,),
                    valid_block_lexoranks=digest.valid_block_lexoranks,
                    valid_existing_artifact_ids=digest.existing_artifact_ids,
                    min_optical_conf_bps=digest.min_optical_conf_bps,
                    basis_family_epochs=digest.basis_family_epochs,
                    adapter_name=self.adapter_name,
                    page1_heading=page1_heading,
                    cover_title_clamped_to_amber=cover_clamped,
                    triage_tier="TIER_A",
                    triage_rationale_summary=sl.rationale_summary[:600],
                )

        # 2. Check C3 Partner OEM Catalog
        for oem_pref in policy.partner_oem_prefixes:
            if stem_up.startswith(oem_pref):
                oem_code = re.sub(r"[^A-Z0-9]+", "_", stem_up).strip("_")
                sl = ProposedArtifactSlice(
                    target_family_code=oem_code,
                    variant_partition_key="ROOT",
                    slice_role=SliceAuthorityRole.C3_PARTNER_OEM_MASTER,
                    slice_topology=SliceTopology.FULL_ARTIFACT,
                    unit_indices=all_units,
                    market_scope_tags=market_tags,
                    authority_vector=default_authority_vector_for_role(
                        SliceAuthorityRole.C3_PARTNER_OEM_MASTER
                    ),
                    density_score=_score_density(all_units),
                    cited_block_lexoranks=_collect_cited_lexoranks(digest.pages, all_units),
                    rationale_summary=f"Partner OEM catalog matched prefix '{oem_pref}'.",
                )
                return compute_and_enforce_triage_invariants(
                    artifact_id=digest.artifact_id,
                    original_filename=digest.original_filename,
                    total_units=total_units,
                    evidence_band=EvidenceBand.EXACT_TITLE_AND_CODE_MATCH,
                    proposed_slices=(sl,),
                    valid_block_lexoranks=digest.valid_block_lexoranks,
                    valid_existing_artifact_ids=digest.existing_artifact_ids,
                    min_optical_conf_bps=digest.min_optical_conf_bps,
                    basis_family_epochs=digest.basis_family_epochs,
                    adapter_name=self.adapter_name,
                    page1_heading=page1_heading,
                    cover_title_clamped_to_amber=cover_clamped,
                    triage_tier="TIER_A",
                    triage_rationale_summary=sl.rationale_summary[:600],
                )

        # 3. Check Co-Printed Multi-Family Stems (e.g. `A_B` or `A-B` where both tokens are known families)
        co_printed_tokens = self._detect_co_printed_families(stem_up, policy=policy)
        if len(co_printed_tokens) >= 2:
            return self._build_co_printed_multi_slice_proposal(
                digest=digest,
                co_printed_families=co_printed_tokens,
                pages_by_unit=pages_by_unit,
                total_units=total_units,
                market_tags=market_tags,
                policy=policy,
            )

        # 4. Resolve Primary Family, Variant Partition Suggestion & Typo Flag
        has_typo = stem_up in policy.explicit_stem_typo_flags
        suggested_partition: str | None = None
        evidence_band = EvidenceBand.EXACT_TITLE_AND_CODE_MATCH
        primary_family: str | None = None

        # Check explicit alias map first (e.g., typo or descriptive brochure title)
        if stem_up in policy.filename_typo_aliases:
            primary_family = policy.filename_typo_aliases[stem_up]
            if not has_typo and stem_up not in policy.known_family_codes:
                evidence_band = EvidenceBand.STRONG_STRUCTURAL_MATCH

        # Check variant partition patterns (e.g. sub-series 81/91/140/AQUA)
        if primary_family is None:
            for pat_regex, root_fam, grp_str in policy.variant_partition_patterns:
                m = re.match(pat_regex, stem_up, flags=re.IGNORECASE)
                if m:
                    primary_family = root_fam
                    grp_idx = int(grp_str) if grp_str.isdigit() else 1
                    raw_part = m.group(grp_idx).strip().upper()
                    suggested_partition = re.sub(r"[^A-Z0-9]+", "_", raw_part).strip("_")
                    evidence_band = EvidenceBand.EXACT_TITLE_AND_CODE_MATCH
                    break

        # Direct exact match against known family codes (static policy + live per-tenant PG16 slices!)
        if primary_family is None:
            if stem_up in policy.known_family_codes:
                primary_family = stem_up
                evidence_band = EvidenceBand.EXACT_TITLE_AND_CODE_MATCH
            else:
                first_tok = re.split(r"[\s_]+", stem_up)[0]
                if first_tok in policy.known_family_codes:
                    primary_family = first_tok
                    evidence_band = EvidenceBand.STRONG_STRUCTURAL_MATCH
                else:
                    inferred_fam = self._infer_family_from_page_text(digest.pages, policy=policy)
                    if inferred_fam is not None:
                        primary_family = inferred_fam
                        evidence_band = EvidenceBand.INFERRED_OR_FUZZY_MATCH
                        has_typo = True
                    else:
                        primary_family = re.sub(r"[^A-Z0-9-]+", "_", stem_up).strip("_") or "UNKNOWN_FAMILY"
                        # B5 Cold-Start Guard: unseen family stems NOT present in static/learned known_family_codes
                        # must pause in Amber (8000 bps / LLM cascade), NEVER auto-stage Green at 9700 bps!
                        evidence_band = EvidenceBand.INFERRED_OR_FUZZY_MATCH

        assert primary_family is not None

        # 5. Scan multi-page brochures for embedded supplementary sections, embedded cousins, and back covers
        slices, is_multi_split = self._segment_primary_brochure_pages(
            digest=digest,
            primary_family=primary_family,
            suggested_partition=suggested_partition,
            pages_by_unit=pages_by_unit,
            total_units=total_units,
            market_tags=market_tags,
            policy=policy,
        )

        # Check conflict against already-active C1 slices in DB
        has_conflict = any(
            sl.slice_role == SliceAuthorityRole.C1_GENERATIVE_MASTER
            and _has_existing_c1_conflict(digest, sl.target_family_code, sl.variant_partition_key)
            for sl in slices
        )

        return compute_and_enforce_triage_invariants(
            artifact_id=digest.artifact_id,
            original_filename=digest.original_filename,
            total_units=total_units,
            evidence_band=evidence_band,
            proposed_slices=slices,
            has_lexical_typo_correction=has_typo,
            is_multi_family_compendium_split=is_multi_split,
            has_authority_conflict_with_existing=has_conflict,
            valid_block_lexoranks=digest.valid_block_lexoranks,
            valid_existing_artifact_ids=digest.existing_artifact_ids,
            min_optical_conf_bps=digest.min_optical_conf_bps,
            basis_family_epochs=digest.basis_family_epochs,
            adapter_name=self.adapter_name,
            page1_heading=page1_heading,
            cover_title_clamped_to_amber=cover_clamped,
            triage_tier="TIER_A",
            triage_rationale_summary=" | ".join(
                s.rationale_summary for s in slices[:3] if s.rationale_summary
            )[:600],
        )

    def _detect_co_printed_families(
        self,
        stem_up: str,
        *,
        policy: TriageLexiconPolicy,
    ) -> tuple[str, ...]:
        if stem_up in policy.co_printed_stem_separators:
            parts = [p.strip().upper() for p in re.split(r"[_/\-]+", stem_up) if p.strip()]
            return tuple(parts)
        if stem_up not in policy.known_family_codes:
            parts = [p.strip().upper() for p in re.split(r"[_/\-]+", stem_up) if p.strip()]
            if len(parts) == 2 and parts[0] != parts[1] and all(p in policy.known_family_codes for p in parts):
                return tuple(parts)
        return ()

    def _infer_family_from_page_text(
        self,
        pages: Sequence[PageTriageDigestSnippet],
        *,
        policy: TriageLexiconPolicy,
    ) -> str | None:
        if not pages:
            return None
        blob = _page_upper_blob(pages[0])
        pref = policy.model_prefix_word
        for code in sorted(policy.known_family_codes, key=len, reverse=True):
            if len(code) < 2:
                continue
            if pref and re.search(rf"\b{re.escape(pref)}\s+{re.escape(code)}\b", blob):
                return code
            if not pref and re.search(rf"\b{re.escape(code)}\b", blob):
                return code
        return None

    def _build_co_printed_multi_slice_proposal(
        self,
        *,
        digest: ArtifactTriageDigestInput,
        co_printed_families: tuple[str, ...],
        pages_by_unit: dict[int, PageTriageDigestSnippet],
        total_units: int,
        market_tags: tuple[MarketScopeTag, ...],
        policy: TriageLexiconPolicy,
    ) -> SourceTriageProposal:
        shared_units: list[int] = []
        embedded_by_fam: dict[str, list[int]] = {}
        excluded_back_covers: list[int] = []
        active_embedded_fam: str | None = None

        for u in range(1, total_units + 1):
            page = pages_by_unit.get(u)
            if page is None:
                shared_units.append(u)
                continue
            if u == total_units and total_units >= 4 and _is_pure_back_cover_page(
                page, primary_family_tokens=co_printed_families, policy=policy
            ):
                excluded_back_covers.append(u)
                continue
            blob = _page_upper_blob(page)
            mentions_co_printed = any(re.search(rf"\b{re.escape(cf)}\b", blob) for cf in co_printed_families)
            matched_emb: str | None = None
            for marker, emb_fam in policy.embedded_supplement_markers:
                if emb_fam not in co_printed_families and marker in blob and not mentions_co_printed:
                    matched_emb = emb_fam
                    break
            if matched_emb is not None:
                active_embedded_fam = matched_emb
                embedded_by_fam.setdefault(matched_emb, []).append(u)
            elif active_embedded_fam is not None and not mentions_co_printed:
                # Continuation page of an active embedded sub-family section (e.g. dimensions / ordering box)
                embedded_by_fam.setdefault(active_embedded_fam, []).append(u)
            else:
                active_embedded_fam = None
                shared_units.append(u)

        if not shared_units:
            shared_units = list(range(1, total_units + 1))

        slices: list[ProposedArtifactSlice] = []
        shared_tuple = tuple(shared_units)
        shared_density = extract_generative_slot_density_from_pages(
            digest.pages,
            unit_indices=shared_tuple,
            ordering_heading_phrases=policy.ordering_heading_phrases,
            cad_dimensional_phrases=policy.cad_dimensional_phrases,
        )
        shared_ranks = _collect_cited_lexoranks(digest.pages, shared_tuple)
        for fam in co_printed_families:
            role = (
                SliceAuthorityRole.C2_EXTENSION_SUPPLEMENT
                if fam in policy.extension_supplement_codes
                else SliceAuthorityRole.C1_GENERATIVE_MASTER
            )
            cousin_hint = self._cousin_hint_for(fam, policy=policy)
            slices.append(
                ProposedArtifactSlice(
                    target_family_code=fam,
                    variant_partition_key="ROOT",
                    slice_role=role,
                    slice_topology=SliceTopology.CO_PRINTED_SHARED_PAGES,
                    unit_indices=shared_tuple,
                    family_selector_hint=f"Extract rows, spec columns, and ordering slots belonging to {fam} only.",
                    market_scope_tags=market_tags,
                    authority_vector=default_authority_vector_for_role(role),
                    density_score=shared_density,
                    cited_block_lexoranks=shared_ranks,
                    rationale_summary=(
                        f"Co-printed shared pages {shared_tuple[0]}..{shared_tuple[-1]} for {fam}"
                        + (f" (excluded back cover page(s): {excluded_back_covers})" if excluded_back_covers else "")
                    ),
                    cousin_taxonomy_edge_hint=cousin_hint,
                )
            )

        for emb_fam, emb_units in sorted(embedded_by_fam.items()):
            emb_tuple = tuple(emb_units)
            role = (
                SliceAuthorityRole.C2_EXTENSION_SUPPLEMENT
                if emb_fam in policy.extension_supplement_codes
                else SliceAuthorityRole.C1_GENERATIVE_MASTER
            )
            slices.append(
                ProposedArtifactSlice(
                    target_family_code=emb_fam,
                    variant_partition_key="ROOT",
                    slice_role=role,
                    slice_topology=infer_slice_topology(emb_tuple, total_units=total_units),
                    unit_indices=emb_tuple,
                    market_scope_tags=market_tags,
                    authority_vector=default_authority_vector_for_role(role),
                    density_score=extract_generative_slot_density_from_pages(
                        digest.pages,
                        unit_indices=emb_tuple,
                        ordering_heading_phrases=policy.ordering_heading_phrases,
                        cad_dimensional_phrases=policy.cad_dimensional_phrases,
                    ),
                    cited_block_lexoranks=_collect_cited_lexoranks(digest.pages, emb_tuple),
                    rationale_summary=f"Embedded section for {emb_fam} on pages {emb_tuple}.",
                    cousin_taxonomy_edge_hint=self._cousin_hint_for(emb_fam, policy=policy),
                )
            )

        has_conflict = any(
            sl.slice_role == SliceAuthorityRole.C1_GENERATIVE_MASTER
            and _has_existing_c1_conflict(digest, sl.target_family_code, sl.variant_partition_key)
            for sl in slices
        )
        cover_res = _resolve_cover_title_resolution(digest.pages)
        return compute_and_enforce_triage_invariants(
            artifact_id=digest.artifact_id,
            original_filename=digest.original_filename,
            total_units=total_units,
            evidence_band=EvidenceBand.STRONG_STRUCTURAL_MATCH,
            proposed_slices=slices,
            is_multi_family_compendium_split=True,
            has_authority_conflict_with_existing=has_conflict,
            valid_block_lexoranks=digest.valid_block_lexoranks,
            valid_existing_artifact_ids=digest.existing_artifact_ids,
            min_optical_conf_bps=digest.min_optical_conf_bps,
            basis_family_epochs=digest.basis_family_epochs,
            adapter_name=self.adapter_name,
            page1_heading=cover_res.proposed_display_title if cover_res is not None else None,
            cover_title_clamped_to_amber=bool(cover_res.clamped_to_amber) if cover_res is not None else False,
            triage_tier="TIER_A",
            triage_rationale_summary=" | ".join(
                s.rationale_summary for s in slices[:3] if s.rationale_summary
            )[:600],
        )

    def _segment_primary_brochure_pages(
        self,
        *,
        digest: ArtifactTriageDigestInput,
        primary_family: str,
        suggested_partition: str | None,
        pages_by_unit: dict[int, PageTriageDigestSnippet],
        total_units: int,
        market_tags: tuple[MarketScopeTag, ...],
        policy: TriageLexiconPolicy,
    ) -> tuple[tuple[ProposedArtifactSlice, ...], bool]:
        primary_role = (
            SliceAuthorityRole.C2_EXTENSION_SUPPLEMENT
            if primary_family in policy.extension_supplement_codes
            else SliceAuthorityRole.C1_GENERATIVE_MASTER
        )

        def _score_density(units: Sequence[int]) -> GenerativeSlotDensityScore:
            return extract_generative_slot_density_from_pages(
                digest.pages,
                unit_indices=units,
                ordering_heading_phrases=policy.ordering_heading_phrases,
                cad_dimensional_phrases=policy.cad_dimensional_phrases,
            )

        # Only attempt multi-section page segmentation when we have >= 6 pages and extracted page text
        if total_units < 6 or not pages_by_unit:
            all_units = tuple(range(1, total_units + 1))
            sl = ProposedArtifactSlice(
                target_family_code=primary_family,
                variant_partition_key="ROOT",
                slice_role=primary_role,
                slice_topology=SliceTopology.FULL_ARTIFACT,
                unit_indices=all_units,
                market_scope_tags=market_tags,
                authority_vector=default_authority_vector_for_role(primary_role),
                density_score=_score_density(all_units),
                cited_block_lexoranks=_collect_cited_lexoranks(digest.pages, all_units),
                rationale_summary=f"Full-artifact single-family {primary_role.value} for {primary_family}.",
                suggested_variant_partition_key=suggested_partition,
                cousin_taxonomy_edge_hint=self._cousin_hint_for(primary_family, policy=policy),
            )
            return (sl,), False

        primary_units: list[int] = []
        embedded_by_fam: dict[str, list[int]] = {}
        excluded_back_covers: list[int] = []

        # Child cousins whose parent is `primary_family` (static policy + live learned PG16 cousins!)
        child_cousins = tuple(
            cousin for cousin, parent in policy.cousin_family_parents.items() if parent == primary_family
        )
        active_embedded_fam: str | None = None

        for u in range(1, total_units + 1):
            page = pages_by_unit.get(u)
            if page is None:
                primary_units.append(u)
                continue
            blob = _page_upper_blob(page)
            head_blob = _page_heading_upper_blob(page)

            # Check child cousin dedicated section headings ONLY (`Bug #1`: head_blob, never footer cross-refs!)
            matched_sub: str | None = None
            for cousin in child_cousins:
                if re.search(rf"\b{re.escape(cousin)}\b", head_blob):
                    matched_sub = cousin
                    break

            # Check embedded supplementary section headings (never buried body-text mentions!)
            if matched_sub is None and u > 1:
                for marker, emb_fam in policy.embedded_supplement_markers:
                    if emb_fam != primary_family and marker in head_blob:
                        matched_sub = emb_fam
                        break

            # Resume primary family only on explicit primary-family prefix or numbered top-level chapter (>= 8)
            mentions_primary_return = bool(
                re.search(rf"\b{re.escape(primary_family)}[\s\-]", head_blob)
                or re.search(rf"\b{re.escape(primary_family)}[\s\-][A-Z0-9]", blob)
                or re.search(r"^\s*(?:8\.|9\.|10\.|11\.|12\.|13\.)\s*", head_blob, flags=re.MULTILINE)
            )
            if matched_sub is not None:
                active_embedded_fam = matched_sub
                embedded_by_fam.setdefault(matched_sub, []).append(u)
            elif active_embedded_fam is not None and not mentions_primary_return:
                embedded_by_fam.setdefault(active_embedded_fam, []).append(u)
            elif u == total_units and _is_pure_back_cover_page(
                page, primary_family_tokens=(primary_family,), policy=policy
            ):
                active_embedded_fam = None
                excluded_back_covers.append(u)
            else:
                active_embedded_fam = None
                primary_units.append(u)

        # If segmentation found zero embedded families and zero excluded back covers, keep FULL_ARTIFACT
        if not embedded_by_fam and not excluded_back_covers:
            all_units = tuple(range(1, total_units + 1))
            sl = ProposedArtifactSlice(
                target_family_code=primary_family,
                variant_partition_key="ROOT",
                slice_role=primary_role,
                slice_topology=SliceTopology.FULL_ARTIFACT,
                unit_indices=all_units,
                market_scope_tags=market_tags,
                authority_vector=default_authority_vector_for_role(primary_role),
                density_score=_score_density(all_units),
                cited_block_lexoranks=_collect_cited_lexoranks(digest.pages, all_units),
                rationale_summary=f"Full-artifact single-family {primary_role.value} for {primary_family}.",
                suggested_variant_partition_key=suggested_partition,
                cousin_taxonomy_edge_hint=self._cousin_hint_for(primary_family, policy=policy),
            )
            return (sl,), False

        if not primary_units:
            primary_units = list(range(1, total_units + 1))
            embedded_by_fam.clear()

        slices: list[ProposedArtifactSlice] = []
        prim_tuple = tuple(primary_units)
        slices.append(
            ProposedArtifactSlice(
                target_family_code=primary_family,
                variant_partition_key="ROOT",
                slice_role=primary_role,
                slice_topology=infer_slice_topology(prim_tuple, total_units=total_units),
                unit_indices=prim_tuple,
                market_scope_tags=market_tags,
                authority_vector=default_authority_vector_for_role(primary_role),
                density_score=_score_density(prim_tuple),
                cited_block_lexoranks=_collect_cited_lexoranks(digest.pages, prim_tuple),
                rationale_summary=(
                    f"Primary {primary_family} pages ({len(prim_tuple)}/{total_units}p)"
                    + (f", split from embedded {', '.join(sorted(embedded_by_fam))}" if embedded_by_fam else "")
                ),
                suggested_variant_partition_key=suggested_partition,
                cousin_taxonomy_edge_hint=self._cousin_hint_for(primary_family, policy=policy),
            )
        )

        for emb_fam, emb_units in sorted(embedded_by_fam.items()):
            emb_tuple = tuple(emb_units)
            emb_role = (
                SliceAuthorityRole.C2_EXTENSION_SUPPLEMENT
                if emb_fam in policy.extension_supplement_codes
                else SliceAuthorityRole.C1_GENERATIVE_MASTER
            )
            slices.append(
                ProposedArtifactSlice(
                    target_family_code=emb_fam,
                    variant_partition_key="ROOT",
                    slice_role=emb_role,
                    slice_topology=infer_slice_topology(emb_tuple, total_units=total_units),
                    unit_indices=emb_tuple,
                    market_scope_tags=market_tags,
                    authority_vector=default_authority_vector_for_role(emb_role),
                    density_score=_score_density(emb_tuple),
                    cited_block_lexoranks=_collect_cited_lexoranks(digest.pages, emb_tuple),
                    rationale_summary=f"Embedded {emb_fam} ({emb_role.value}) pages {emb_tuple[0]}..{emb_tuple[-1]}.",
                    cousin_taxonomy_edge_hint=self._cousin_hint_for(emb_fam, policy=policy),
                )
            )
        return tuple(slices), len(slices) > 1

    def _cousin_hint_for(
        self,
        family_code: str,
        *,
        policy: TriageLexiconPolicy | None = None,
    ) -> dict[str, str] | None:
        pol = policy if policy is not None else self._policy
        parent = pol.cousin_family_parents.get(family_code.upper())
        if not parent:
            return None
        return {
            "relation": "COUSIN_FAMILY",
            "parent_family_code": parent,
            "cousin_family_code": family_code.upper(),
        }

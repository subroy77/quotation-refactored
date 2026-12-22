"""On-The-Fly Brochure Anchor-Table & OEM Tuple Digest Extractor (`CatalogSliceExtractorPort` — `CA-09.2`).

Coordinates (`RULE-03`):
- [Row 2: System of Intelligence + Row 5: System of Compliance x Col 1/4: Pure Deterministic Adapter ACL]
- Is It a Sidecar?: NO (`0` sidecar containers; parses normalized `PdfSpatialAnchorRecord` OCR `cells[]`,
  `borderless_kv_rows`, and `markdown_preview` on the fly with `0` static bootstrap JSONs, `0` reads of
  compiled `families_ontology.json`, `0` PDF-name `if/elif` chains, and `0` fabricated fallback SKUs).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
import hashlib
import json
import os
from pathlib import Path
import re
from uuid import NAMESPACE_URL, uuid5
import zstandard as zstd

from src.adapters.driven.normative_packs.pack_loader_adapter import JsonNormativeStandardsPackAdapter
from src.core.contexts.catalog_stewardship.ingestion.brand_watermark_policy import resolve_cover_title
from src.core.contexts.catalog_stewardship.ingestion.spatial_anchors import (
    PdfAnchorKind,
    PdfSpatialAnchorRecord,
    TableArchetypeHint,
)
from src.core.shared_kernel.runtime_environment import evaluate_is_cloud_environment
from src.core.shared_kernel.spatial import (
    NormalizedBBoxBps,
)
from src.core.shared_kernel.supply.supply_cover_noise_contracts import (
    CorpusCoverFrequencySnapshot,
    CoverAnchorCandidate,
    TenantCoverNoisePolicy,
)
from src.core.contexts.catalog_stewardship.ontology_and_morphology.morphology_ast import (
    CompiledFamilyMorphologyAst,
    CorpusMorphologyArchetype,
    DiscreteCatalogSkuAst,
    EtoQuestionnaireFieldAst,
    MorphologySlotAst,
    MorphologySlotOptionAst,
)
from src.core.contexts.catalog_stewardship.ontology_and_morphology.oem_tuple_matrix import (
    BarrierCouplingDisposition,
    CompiledOemOperatingTuple,
    OemBarrierCouplingSpec,
    OemPressureBasisKind,
)
from src.core.contexts.catalog_stewardship.ontology_and_morphology.semilattice_reducer import (
    AuthorityDomainKey,
    SliceDomainClaim,
    SpatialProvenanceRef,
    canonical_json_sha256,
    normalize_compiler_authority_tier,
)
from src.core.ports.driven.slice_extractor_ports import (
    BOOTSTRAP_SEED_CONSUMER_GROUP,
    ExtractedDependencyEdgeSpec,
    ExtractedSliceDomainBundle,
    SliceExtractionContext,
    CatalogSliceExtractorPort,
)

REPO_ROOT: Path = Path(__file__).resolve().parents[4]
_CARTRIDGES_DIR: Path = REPO_ROOT / "cartridges"
_POLICY_FILENAME: str = "triage_lexicon_policy.json"
DEFAULT_LOCAL_ANCHOR_CACHE_DIR: Path = REPO_ROOT / "_local_workspace_data" / "_raw_di_cache" / "anchors_by_pdf"
DEFAULT_LOCAL_CATALOG_DIR: Path = REPO_ROOT / "_local_workspace_data" / "01_catalogs_and_manuals" / "Catalogue"


def _discover_default_triage_policy_path() -> Path | None:
    """Discovers optional Track-2 triage policy without hardcoding any tenant slug (`None` when Tenant #2 has `0` Git JSONs)."""
    env_path = os.getenv("SUPPLY_TRIAGE_POLICY_PATH", "").strip()
    if env_path:
        return Path(env_path)
    tenant_slug = os.getenv("CARTRIDGE_TENANT_SLUG", "").strip()
    if tenant_slug:
        cand = _CARTRIDGES_DIR / tenant_slug / _POLICY_FILENAME
        if cand.is_file():
            return cand
    if _CARTRIDGES_DIR.is_dir():
        for child in sorted(_CARTRIDGES_DIR.iterdir(), key=lambda p: p.name.lower()):
            cand = child / _POLICY_FILENAME
            if cand.is_file():
                return cand
    return None

_LOCAL_ANCHOR_MEM_CACHE: dict[str, tuple[PdfSpatialAnchorRecord, ...]] = {}
_TRIAGE_POLICY_MEM_CACHE: dict[tuple[str, str], dict[str, object]] = {}


def clear_brochure_extractor_caches() -> None:
    """Clears in-process anchor and triage-policy caches (`Cache-Erase` purity)."""
    _LOCAL_ANCHOR_MEM_CACHE.clear()
    _TRIAGE_POLICY_MEM_CACHE.clear()

_NUMBERED_SLOT_RE = re.compile(r"^\s*(\d{1,2})\s*[.)]\s*(.+?)\s*$")
_SHORT_CODE_TOKEN_RE = re.compile(r"^[A-Z0-9][A-Z0-9./-]{0,5}$")
_PREFIX_CELL_RE = re.compile(r"^([A-Za-z][A-Za-z0-9_-]{1,12})\s*[-–]\s*$")
_PROSE_ENUM_SKU_RE = re.compile(
    r"\b([A-Za-z][A-Za-z0-9]{1,10})\s*[-–]\s*([A-Za-z0-9]{1,6})\s*\(([^()]{3,80})\)"
)
_NUMBERED_ETO_PROSE_RE = re.compile(r"^\s*(\d{1,2})\s*[.)]\s*(.{6,160})$")
_ORDERING_HEADING_RE = re.compile(
    r"^\s*(?:(?:\d+\s*[.)]\s*)?(?:MODEL\s+IDENTIFICATION|MODEL\s+NUMBER|ORDERING\s+CODE|HOW\s+TO\s+ORDER|OREDERING\s+INFORMATION|ORDERING\s+INFORMATION))\s*[:\-]?\s*$",
    re.IGNORECASE,
)


def _safe_dec(raw: str | int | Decimal, fallback: Decimal = Decimal("0")) -> Decimal:
    try:
        norm = re.sub(r"[\u2010-\u2015\u2212]", "-", str(raw).strip())
        norm = re.sub(r"^([+-])\s+", r"\1", norm)
        d = Decimal(norm)
        return d if d.is_finite() else fallback
    except (InvalidOperation, ValueError):
        return fallback


_TEMP_RANGE_SPAN_RE = re.compile(
    r"([-\u2010-\u2015\u2212]?\s*\d+(?:\.\d+)?)\s*(?:°|deg\.?)?\s*[Cc]?\s*(?:to|[-–—])\s*\+?([-\u2010-\u2015\u2212]?\s*\d+(?:\.\d+)?)",
    re.IGNORECASE,
)


_COVER_NOISE_LINE_RE = re.compile(
    r"\bsince\s+\d{4}\b|\bwww\.|\bp\.?\s*o\.?\s*box\b|\bsole\s+agent\b|\btel\s*:",
    re.IGNORECASE,
)
_INSTRUMENT_TITLE_NOUN_RE = re.compile(
    r"\b(level|transmitter|switch|detector|sensor|gauge|meter|controller|indicator|relay|float|laser|magnetic)\b",
    re.IGNORECASE,
)


def _resolve_cover_title_from_anchors(
    anchors: Sequence[PdfSpatialAnchorRecord],
    *,
    fam: str,
    cover_noise_policy: TenantCoverNoisePolicy | None = None,
    corpus_freq: CorpusCoverFrequencySnapshot | None = None,
    fallback_title: str | None = None,
    prefer_instrument_across_pages: bool = False,
) -> tuple[str, PdfSpatialAnchorRecord | None]:
    eff_policy = cover_noise_policy or TenantCoverNoisePolicy(brand_watermark_stop_phrases=())
    eff_freq = corpus_freq or CorpusCoverFrequencySnapshot(total_distinct_family_artifacts=0, line_stats=())

    prose_ancs = [
        a
        for a in anchors
        if a.anchor_kind is PdfAnchorKind.PDF_PROSE_BLOCK and a.markdown_preview.strip()
    ]
    if prose_ancs:
        p1_ancs = [a for a in prose_ancs if a.unit_index == 1]
        primary_ancs = p1_ancs if p1_ancs else prose_ancs
    else:
        p1_fallback = [a for a in anchors if a.unit_index == 1 and a.markdown_preview.strip()]
        primary_ancs = p1_fallback if p1_fallback else [a for a in anchors if a.markdown_preview.strip()]

    def _run_cover_resolution(
        cand_ancs: Sequence[PdfSpatialAnchorRecord],
    ) -> tuple[str | None, PdfSpatialAnchorRecord | None, bool]:
        cands: list[CoverAnchorCandidate] = []
        anc_by_id: dict[str, PdfSpatialAnchorRecord] = {}
        for idx, anc in enumerate(cand_ancs):
            first_ln = anc.markdown_preview.splitlines()[0].strip() if anc.markdown_preview.strip() else ""
            if not first_ln:
                continue
            cid = anc.anchor_id or f"anc-{idx}"
            anc_by_id[cid] = anc
            cands.append(
                CoverAnchorCandidate(
                    anchor_id=cid,
                    page_number=1,
                    block_lexorank=anc.block_lexorank or f"{idx:04d}",
                    bbox_bps=anc.bbox_bps,
                    raw_line_text=first_ln,
                )
            )
        if not cands:
            return (None, None, False)
        res = resolve_cover_title(
            page1_candidates=tuple(cands),
            policy=eff_policy,
            corpus_freq=eff_freq,
        )
        if res.proposed_display_title:
            matched_anc = anc_by_id.get(res.title_anchor_id or "", cand_ancs[0])
            return (res.proposed_display_title[:140], matched_anc, False)
        return (None, None, bool(res.skipped_candidates))

    def _is_clean_cover_line(first_ln: str) -> bool:
        return (
            len(first_ln) >= 4
            and "|" not in first_ln
            and _COVER_NOISE_LINE_RE.search(first_ln) is None
        )

    def _partition_candidates(
        cand_ancs: Sequence[PdfSpatialAnchorRecord],
    ) -> tuple[list[PdfSpatialAnchorRecord], list[PdfSpatialAnchorRecord], list[PdfSpatialAnchorRecord]]:
        instrument: list[PdfSpatialAnchorRecord] = []
        general: list[PdfSpatialAnchorRecord] = []
        any_clean: list[PdfSpatialAnchorRecord] = []
        for anc in cand_ancs:
            first_ln = anc.markdown_preview.splitlines()[0].strip() if anc.markdown_preview.strip() else ""
            if not _is_clean_cover_line(first_ln):
                continue
            any_clean.append(anc)
            if 12 <= len(first_ln) <= 120:
                if _INSTRUMENT_TITLE_NOUN_RE.search(first_ln):
                    instrument.append(anc)
                else:
                    general.append(anc)
        return (instrument, general, any_clean)

    if prose_ancs:
        p1_inst, p1_gen, p1_any = _partition_candidates(primary_ancs)
        saw_policy_suppression = False
        resolved_title, resolved_anc, suppressed = (
            _run_cover_resolution(p1_inst) if p1_inst else (None, None, False)
        )
        if resolved_title is not None:
            return (resolved_title, resolved_anc)
        saw_policy_suppression = saw_policy_suppression or suppressed

        all_inst: list[PdfSpatialAnchorRecord] = []
        all_gen: list[PdfSpatialAnchorRecord] = []
        if prefer_instrument_across_pages and not saw_policy_suppression and len(prose_ancs) > len(primary_ancs):
            all_inst, all_gen, _ = _partition_candidates(prose_ancs)
            if all_inst:
                resolved_title, resolved_anc, suppressed = _run_cover_resolution(all_inst)
                if resolved_title is not None:
                    return (resolved_title, resolved_anc)
                saw_policy_suppression = saw_policy_suppression or suppressed

        for tier in (p1_gen, all_gen, p1_any):
            if not tier:
                continue
            resolved_title, resolved_anc, suppressed = _run_cover_resolution(tier)
            if resolved_title is not None:
                return (resolved_title, resolved_anc)
            saw_policy_suppression = saw_policy_suppression or suppressed

        if not saw_policy_suppression:
            resolved_title, resolved_anc, _ = _run_cover_resolution(primary_ancs)
            if resolved_title is not None:
                return (resolved_title, resolved_anc)
    else:
        resolved_title, resolved_anc, _ = _run_cover_resolution(primary_ancs)
        if resolved_title is not None:
            return (resolved_title, resolved_anc)

    default_fb = fallback_title if fallback_title is not None else f"{fam} Product Family"
    return default_fb, (primary_ancs[0] if primary_ancs else None)


def _select_partner_oem_title(anchors: Sequence[PdfSpatialAnchorRecord], fam: str) -> str:
    title, _anc = _resolve_cover_title_from_anchors(
        anchors,
        fam=fam,
        fallback_title=f"{fam} Partner OEM Instrument",
        prefer_instrument_across_pages=True,
    )
    return title


def _slug_id(label: str, fallback: str) -> str:
    cleaned = re.sub(r"[^a-z0-9]+", "_", label.lower()).strip("_")
    return cleaned[:48] if cleaned else fallback


def _provenance_for_anchor(
    slice_ctx: SliceExtractionContext,
    anchor: PdfSpatialAnchorRecord | None,
    *,
    default_page: int = 1,
) -> SpatialProvenanceRef:
    if anchor is None:
        page_no = slice_ctx.unit_indices[0] if slice_ctx.unit_indices else default_page
        return SpatialProvenanceRef(
            artifact_id=str(slice_ctx.artifact_id),
            filename=slice_ctx.original_filename,
            page_number=max(1, int(page_no)),
            anchor_id=None,
            bbox_bps=(0, 0, 10000, 10000),
        )
    b = anchor.bbox_bps
    return SpatialProvenanceRef(
        artifact_id=str(slice_ctx.artifact_id),
        filename=slice_ctx.original_filename,
        page_number=max(1, int(anchor.unit_index)),
        anchor_id=anchor.anchor_id or None,
        bbox_bps=(b.x0_bps, b.y0_bps, b.x1_bps, b.y1_bps),
        premise_sha256=anchor.glyph_premise_sha256,
    )


def load_cached_pdf_anchors_for_local_slice(
    original_filename: str,
    *,
    unit_indices: Sequence[int] = (),
    cache_dir: Path | None = None,
) -> tuple[PdfSpatialAnchorRecord, ...]:
    """Loads pre-normalized `.anchors.json.zst` records from gitignored `_local_workspace_data/_raw_di_cache`."""
    eff_dir = cache_dir or DEFAULT_LOCAL_ANCHOR_CACHE_DIR
    cache_key = f"{eff_dir}::{original_filename}"
    all_anchors = _LOCAL_ANCHOR_MEM_CACHE.get(cache_key)
    if all_anchors is None:
        safe_name = original_filename.replace("/", "_")
        zst_path = eff_dir / f"{safe_name}.anchors.json.zst"
        if not zst_path.is_file():
            return ()
        payload = json.loads(zstd.ZstdDecompressor().decompress(zst_path.read_bytes()).decode("utf-8"))
        built: list[PdfSpatialAnchorRecord] = []
        for pg in payload.get("pages") or ():
            u_idx = max(1, int(pg.get("unit_index", 1)))
            for raw_a in pg.get("anchors") or ():
                if not isinstance(raw_a, Mapping):
                    continue
                b_raw = dict(raw_a.get("bbox_bps") or {})
                x0 = max(0, min(int(b_raw.get("x0_bps", 0)), 10000))
                y0 = max(0, min(int(b_raw.get("y0_bps", 0)), 10000))
                x1 = max(x0, min(int(b_raw.get("x1_bps", 10000)), 10000))
                y1 = max(y0, min(int(b_raw.get("y1_bps", 10000)), 10000))
                kind_s = str(raw_a.get("anchor_kind", "PDF_PROSE_BLOCK"))
                kind = (
                    PdfAnchorKind(kind_s)
                    if kind_s in PdfAnchorKind._value2member_map_
                    else PdfAnchorKind.PDF_PROSE_BLOCK
                )
                arch_s = str(raw_a.get("primary_archetype") or "")
                arch = (
                    TableArchetypeHint(arch_s)
                    if arch_s in TableArchetypeHint._value2member_map_
                    else None
                )
                cells_tup = tuple(
                    dict(c) for c in (raw_a.get("cells") or ()) if isinstance(c, Mapping)
                )
                kv_tup = tuple(
                    (str(r[0]), str(r[1]))
                    for r in (raw_a.get("borderless_kv_rows") or ())
                    if isinstance(r, (list, tuple)) and len(r) >= 2
                )
                built.append(
                    PdfSpatialAnchorRecord(
                        anchor_id=str(raw_a.get("anchor_id") or ""),
                        block_lexorank=str(raw_a.get("block_lexorank") or "0010"),
                        anchor_kind=kind,
                        bbox_bps=NormalizedBBoxBps(x0, y0, x1, y1),
                        optical_conf_bps=int(raw_a.get("optical_conf_bps", 9800)),
                        content_angle_cdeg=int(raw_a.get("content_angle_cdeg", 0)),
                        span_angle_cdeg=int(raw_a.get("span_angle_cdeg", 0)),
                        markdown_preview=str(raw_a.get("markdown_preview") or ""),
                        glyph_premise_sha256=str(
                            raw_a.get("glyph_premise_sha256")
                            or canonical_json_sha256([original_filename, u_idx, x0, y0, x1, y1])
                        ),
                        row_count=int(raw_a.get("row_count", 0)),
                        col_count=int(raw_a.get("col_count", 0)),
                        has_merged_spans=bool(raw_a.get("has_merged_spans", False)),
                        primary_archetype=arch,
                        table_label=str(raw_a["table_label"]) if raw_a.get("table_label") else None,
                        continuation_candidate=bool(raw_a.get("continuation_candidate", False)),
                        is_engineering_footnote=bool(raw_a.get("is_engineering_footnote", False)),
                        html_table_preview=(
                            str(raw_a["html_table_preview"]) if raw_a.get("html_table_preview") else None
                        ),
                        is_visual_figure=bool(raw_a.get("is_visual_figure", False)),
                        heading_level=int(raw_a.get("heading_level", 0)),
                        unit_index=u_idx,
                        cells=cells_tup,
                        borderless_kv_rows=kv_tup,
                    )
                )
        all_anchors = tuple(built)
        _LOCAL_ANCHOR_MEM_CACHE[cache_key] = all_anchors

    if not unit_indices:
        return all_anchors
    allowed = {int(u) for u in unit_indices}
    return tuple(a for a in all_anchors if a.unit_index in allowed)


def _grid_from_anchor(anchor: PdfSpatialAnchorRecord) -> list[list[str]]:
    """Reconstructs a 2D non-spanned cell matrix from `cells[]`, `borderless_kv_rows`, or `markdown_preview`."""
    if anchor.cells:
        max_r = max((int(c.get("row_idx", 0)) for c in anchor.cells), default=-1)
        max_c = max((int(c.get("col_idx", 0)) for c in anchor.cells), default=-1)
        if max_r >= 0 and max_c >= 0:
            grid = [["" for _ in range(max_c + 1)] for _ in range(max_r + 1)]
            for cell in anchor.cells:
                if cell.get("spanned_from") is not None:
                    continue
                r_i = int(cell.get("row_idx", 0))
                c_i = int(cell.get("col_idx", 0))
                txt = str(cell.get("clean_content") or cell.get("content") or "").strip()
                txt = re.sub(r"\s+", " ", txt)
                if 0 <= r_i <= max_r and 0 <= c_i <= max_c and txt:
                    grid[r_i][c_i] = txt
            return [row for row in grid if any(row)]

    if anchor.borderless_kv_rows:
        return [
            [re.sub(r"\s+", " ", str(k).strip()), re.sub(r"\s+", " ", str(v).strip())]
            for k, v in anchor.borderless_kv_rows
            if str(k).strip() or str(v).strip()
        ]

    md = anchor.markdown_preview.strip()
    if "|" in md:
        rows: list[list[str]] = []
        for raw_ln in md.splitlines():
            parts = [p.strip() for p in raw_ln.split("|")]
            if all(not p or set(p) <= {"-", ":"} for p in parts):
                continue
            if any(parts):
                rows.append(parts)
        return rows
    return []


_PROSE_NON_CODE_TOKENS: frozenset[str] = frozenset(
    {
        "-",
        "--",
        "NA",
        "N/A",
        "CODE",
        "OPTION",
        "SLOT",
    }
)


def _normalize_code_token(raw_tok: str, option_desc: str) -> str | None:
    tok = raw_tok.strip().strip(":").strip()
    tok = re.sub(r"[\u2010-\u2015\u2212]", "-", tok).upper()
    if not tok or tok in _PROSE_NON_CODE_TOKENS:
        return None
    if " " in tok:
        # Handle occasional merged whitespace like "2 3" by taking primary code token if valid
        first_part = tok.split()[0]
        if _SHORT_CODE_TOKEN_RE.match(first_part) and first_part not in _PROSE_NON_CODE_TOKENS:
            tok = first_part
        else:
            return None
    if not _SHORT_CODE_TOKEN_RE.match(tok):
        return None
    if tok == "0" and re.match(r"^others?\b", option_desc.strip(), flags=re.IGNORECASE):
        return "O"
    return tok


@dataclass(frozen=True, slots=True)
class _ParsedOrderingSection:
    candidate_prefixes: tuple[str, ...]
    slots: tuple[MorphologySlotAst, ...]
    primary_anchor: PdfSpatialAnchorRecord
    has_branch_qualifier: bool


def _parse_ordering_sections_from_anchors(
    slice_ctx: SliceExtractionContext,
    ordering_anchors: Sequence[PdfSpatialAnchorRecord],
) -> list[_ParsedOrderingSection]:
    """Parses `PDF_ORDERING_BOX` grids (3-col chute, 2-col sectioned, N-col staircase & sub-columns)."""
    raw_sections: list[tuple[list[str], list[tuple[PdfSpatialAnchorRecord, list[list[str]]]]]] = []

    for anc in ordering_anchors:
        grid = _grid_from_anchor(anc)
        if not grid:
            continue
        # Reject misclassified 2-col prose/spec KV tables where right column starts with ": <long text>"
        if len(grid[0]) == 2:
            colon_vals = sum(1 for r in grid if len(r) >= 2 and r[1].startswith(":") and len(r[1]) > 8)
            if colon_vals >= max(2, len(grid) // 3):
                continue

        prefixes: list[str] = []
        has_slot_1 = False
        for r_idx, row in enumerate(grid[:6]):
            non_empty = [(ci, val) for ci, val in enumerate(row) if val]
            if not non_empty:
                continue
            c0_val = row[0] if row else ""
            m_num = _NUMBERED_SLOT_RE.match(c0_val)
            if m_num and int(m_num.group(1)) == 1:
                has_slot_1 = True
                break
            for _ci, val in non_empty[:2]:
                m_pref = _PREFIX_CELL_RE.match(val)
                if m_pref:
                    p_clean = m_pref.group(1).upper()
                    if p_clean not in prefixes:
                        prefixes.append(p_clean)
            # Composite header rows like `FGS` followed by `Outdoor Installation | O` / `Indoor Installation | I`
            # or `TLC-` followed by `For Float Guided Switch - FGS | F`
            if r_idx == 0 and len(non_empty) == 1 and re.match(r"^[A-Z]{2,8}-?$", non_empty[0][1].strip()):
                root_stem = non_empty[0][1].strip().rstrip("-").upper()
                has_dash = non_empty[0][1].strip().endswith("-")
                sub_prefixes: list[str] = []
                for sub_row in grid[1:4]:
                    if _NUMBERED_SLOT_RE.match(sub_row[0] if sub_row else ""):
                        break
                    sub_ne = [(ci, v) for ci, v in enumerate(sub_row) if v]
                    if len(sub_ne) == 2 and _SHORT_CODE_TOKEN_RE.match(sub_ne[1][1].upper()):
                        sep = "-" if has_dash else ""
                        sub_prefixes.append(f"{root_stem}{sep}{sub_ne[1][1].upper()}")
                if sub_prefixes:
                    for sp in sub_prefixes:
                        if sp not in prefixes:
                            prefixes.append(sp)
                elif root_stem not in prefixes:
                    prefixes.append(root_stem)

        starts_new = bool(prefixes) or (has_slot_1 and bool(raw_sections))
        if not raw_sections or starts_new:
            raw_sections.append((prefixes, [(anc, grid)]))
        else:
            raw_sections[-1][1].append((anc, grid))

    parsed_out: list[_ParsedOrderingSection] = []
    for prefixes, anchor_grids in raw_sections:
        slots_acc: list[tuple[str, str, list[MorphologySlotOptionAst]]] = []
        branch_flag = False

        def _get_or_open_slot(slot_label: str) -> list[MorphologySlotOptionAst]:
            clean_lbl = re.sub(r"^\s*\d{1,2}\s*[.)]\s*", "", slot_label).strip(" :-")
            if not clean_lbl:
                clean_lbl = f"Slot {len(slots_acc) + 1}"
            if slots_acc and slots_acc[-1][1].lower() == clean_lbl.lower():
                return slots_acc[-1][2]
            sid = _slug_id(clean_lbl, f"slot_{len(slots_acc) + 1:02d}")
            existing_ids = {s[0] for s in slots_acc}
            if sid in existing_ids:
                sid = f"{sid}_{len(slots_acc) + 1}"
            opts: list[MorphologySlotOptionAst] = []
            slots_acc.append((sid, clean_lbl, opts))
            return opts

        def _append_opt(
            opts_list: list[MorphologySlotOptionAst],
            tok: str,
            desc: str,
            anc_ref: PdfSpatialAnchorRecord,
        ) -> None:
            nonlocal branch_flag
            if any(existing.code_token == tok for existing in opts_list):
                return
            if re.search(r"\b[A-Z]{2,6}\s+only\)", desc):
                branch_flag = True
            opts_list.append(
                MorphologySlotOptionAst(
                    code_token=tok,
                    display_label=desc[:160],
                    provenance=_provenance_for_anchor(slice_ctx, anc_ref),
                )
            )

        for anc, grid in anchor_grids:
            if not grid:
                continue
            # Shape A: 3-column `(Slot, Option, Code)` chute (with or without explicit header row in `cells[]`)
            hdr_upper = [c.upper() for c in grid[0][:3]]
            has_explicit_chute_hdr = (
                len(hdr_upper) >= 3
                and hdr_upper[0] == "SLOT"
                and hdr_upper[1] == "OPTION"
                and hdr_upper[2] == "CODE"
            )
            chute_like_rows = sum(
                1
                for r in grid
                if len(r) == 3
                and r[0]
                and r[1]
                and (_NUMBERED_SLOT_RE.match(r[0]) or r[0].upper().startswith("SLOT "))
                and _normalize_code_token(r[2], r[1]) is not None
            )
            if has_explicit_chute_hdr or (len(grid[0]) == 3 and chute_like_rows >= max(2, len(grid) // 2)):
                data_rows = grid[1:] if has_explicit_chute_hdr else grid
                for row in data_rows:
                    if len(row) < 3:
                        continue
                    s_lbl, o_desc, raw_c = row[0], row[1], row[2]
                    tok = _normalize_code_token(raw_c, o_desc)
                    if tok is None or not o_desc:
                        continue
                    if s_lbl.upper() == "SLOT 1" and slots_acc:
                        target_opts = slots_acc[-1][2]
                    else:
                        target_opts = _get_or_open_slot(s_lbl)
                    _append_opt(target_opts, tok, o_desc, anc)
                continue

            # Shape B & C: Sectioned 2-col or N-col staircase / paired sub-column grid
            r_idx = 0
            active_col_idx: int | None = None
            while r_idx < len(grid):
                row = grid[r_idx]
                c0 = row[0] if row else ""
                non_empty = [(ci, val) for ci, val in enumerate(row) if val]
                if not non_empty:
                    r_idx += 1
                    continue

                # Skip prefix banner rows before Slot 1
                if not slots_acc:
                    if any(_PREFIX_CELL_RE.match(v) for _, v in non_empty[:2]):
                        r_idx += 1
                        continue
                    if re.match(r"^\s*\d+\s*\.\s*model\s+identification\b", c0, flags=re.IGNORECASE):
                        r_idx += 1
                        continue
                    if len(non_empty) == 1 and re.match(r"^[A-Z]{2,8}-?$", non_empty[0][1]):
                        r_idx += 1
                        continue
                    if len(non_empty) == 2 and any(
                        kw in c0.lower() for kw in ("outdoor installation", "indoor installation", "float guided switch")
                    ):
                        r_idx += 1
                        continue

                m_slot = _NUMBERED_SLOT_RE.match(c0)
                is_unnumbered_header = (
                    not m_slot
                    and len(non_empty) == 1
                    and non_empty[0][0] == 0
                    and len(c0) >= 5
                    and not _SHORT_CODE_TOKEN_RE.match(c0.upper())
                )

                if m_slot or is_unnumbered_header:
                    base_title = m_slot.group(2) if m_slot else c0
                    # Check if immediately followed by paired sub-column header row (e.g. `c0:Type | c2:No. of Wires`)
                    if r_idx + 1 < len(grid):
                        nxt = grid[r_idx + 1]
                        nxt_ne = [(ci, val) for ci, val in enumerate(nxt) if val]
                        if (
                            len(nxt_ne) >= 2
                            and nxt_ne[0][0] == 0
                            and nxt_ne[1][0] >= 2
                            and all(not _SHORT_CODE_TOKEN_RE.match(v.upper()) for _, v in nxt_ne[:2])
                        ):
                            left_sub_lbl = f"{base_title} - {nxt_ne[0][1]}"
                            right_col_start = nxt_ne[1][0]
                            right_sub_lbl = f"{base_title} - {nxt_ne[1][1]}"
                            left_opts = _get_or_open_slot(left_sub_lbl)
                            right_opts = _get_or_open_slot(right_sub_lbl)
                            r_idx += 2
                            while r_idx < len(grid):
                                sub_r = grid[r_idx]
                                sub_c0 = sub_r[0] if sub_r else ""
                                if _NUMBERED_SLOT_RE.match(sub_c0):
                                    break
                                sub_ne = [(ci, v) for ci, v in enumerate(sub_r) if v]
                                if len(sub_ne) == 1 and sub_ne[0][0] == 0 and len(sub_c0) >= 6:
                                    break
                                # Left pair: col 0 desc + first code in cols 1..(right_col_start - 1)
                                l_desc = sub_r[0] if len(sub_r) > 0 else ""
                                if l_desc:
                                    for ci in range(1, min(right_col_start, len(sub_r))):
                                        tok = _normalize_code_token(sub_r[ci], l_desc)
                                        if tok is not None:
                                            _append_opt(left_opts, tok, l_desc, anc)
                                            break
                                # Right pair: col `right_col_start` desc + first code in cols `(right_col_start + 1)..`
                                r_desc = sub_r[right_col_start] if len(sub_r) > right_col_start else ""
                                if r_desc:
                                    for ci in range(right_col_start + 1, len(sub_r)):
                                        tok = _normalize_code_token(sub_r[ci], r_desc)
                                        if tok is not None:
                                            _append_opt(right_opts, tok, r_desc, anc)
                                            break
                                r_idx += 1
                            active_col_idx = None
                            continue

                    _get_or_open_slot(base_title)
                    active_col_idx = None
                    r_idx += 1
                    continue

                # Regular option row (`c0` description + short code token in `c >= 1`)
                desc_txt = c0
                code_hits = [
                    (ci, _normalize_code_token(val, desc_txt))
                    for ci, val in non_empty
                    if ci >= 1
                ]
                valid_hits = [(ci, tok) for ci, tok in code_hits if tok is not None]
                if desc_txt and valid_hits:
                    col_hit, tok_hit = valid_hits[0]
                    if not slots_acc:
                        _get_or_open_slot("Series / Option")
                    elif active_col_idx is not None and col_hit > active_col_idx and len(grid[0]) >= 4:
                        # Staircase column stepped right without a numbered header
                        _get_or_open_slot(f"Option Slot {len(slots_acc) + 1}")
                    active_col_idx = col_hit
                    _append_opt(slots_acc[-1][2], tok_hit, desc_txt, anc)
                r_idx += 1

        final_slots = tuple(
            MorphologySlotAst(
                slot_id=sid,
                lexorank_order=f"{idx * 10:04d}",
                slot_label=lbl,
                options=tuple(opts),
            )
            for idx, (sid, lbl, opts) in enumerate(slots_acc, start=1)
            if opts
        )
        if final_slots:
            parsed_out.append(
                _ParsedOrderingSection(
                    candidate_prefixes=tuple(prefixes),
                    slots=final_slots,
                    primary_anchor=anchor_grids[0][0],
                    has_branch_qualifier=branch_flag or len(prefixes) >= 2,
                )
            )
    return parsed_out


def _extract_c3_partner_oem_bundle(
    slice_ctx: SliceExtractionContext,
    anchors: Sequence[PdfSpatialAnchorRecord],
    *,
    partner_oem_prefixes: Sequence[str] = (),
) -> tuple[
    CompiledFamilyMorphologyAst,
    tuple[CompiledOemOperatingTuple, ...],
    tuple[SliceDomainClaim, ...],
]:
    fam = slice_ctx.target_family_code.strip().upper()
    brand_name = next((p for p in partner_oem_prefixes if p and fam.startswith(p)), fam)
    spec_tables = [a for a in anchors if a.anchor_kind is PdfAnchorKind.PDF_SPEC_TABLE]
    prose_text_all = " ".join(a.markdown_preview for a in anchors)
    is_laser = bool(re.search(r"\blaser\b|\bclass\s*1m\b", prose_text_all, flags=re.IGNORECASE))

    oem_rows: list[CompiledOemOperatingTuple] = []
    skus: list[DiscreteCatalogSkuAst] = []
    claims: list[SliceDomainClaim] = []

    for tbl in spec_tables:
        grid = _grid_from_anchor(tbl)
        if not grid:
            continue

        # Archetype C3-B: Multi-column header model matrix (`| MODEL_1 | MODEL_2 | ...`)
        r0 = grid[0]
        header_models = [
            (ci, val.strip())
            for ci, val in enumerate(r0)
            if ci >= 1
            and val.strip()
            and not re.match(r"^(?:90-240vac|neutral|earth|\+24vdc|gnd|relay\d*)$", val.strip(), re.I)
            and any(ch.isalpha() for ch in val)
        ]
        if len(header_models) >= 2 and len(grid) >= 5:
            row_by_key: list[tuple[str, list[str]]] = [(r[0].strip().lower(), r) for r in grid[1:] if r]
            for col_i, model_name in header_models:
                col_cells = [r[col_i].strip() for _k, r in row_by_key if col_i < len(r) and r[col_i].strip()]
                joined_col = " ".join(col_cells)
                intrinsically_safe = bool(
                    re.search(r"intrinsically\s+safe|ex\s*i[ab]", joined_col, flags=re.IGNORECASE)
                )
                p_max = Decimal("0")
                p_basis = OemPressureBasisKind.ATMOSPHERIC_VENTED_ONLY
                t_min = Decimal("-20.00")
                t_max = Decimal("85.00")
                sg_min: Decimal | None = None
                sg_max: Decimal | None = None
                ip_str: str | None = None
                ex_cls: str | None = "Ex ia IIC T6" if intrinsically_safe else None

                for k_low, r in row_by_key:
                    val = r[col_i].strip() if col_i < len(r) else ""
                    if not val:
                        continue
                    if "pressure" in k_low:
                        m_p = re.search(r"(\d+(?:\.\d+)?)\s*bar", val, flags=re.IGNORECASE)
                        if m_p:
                            p_max = _safe_dec(m_p.group(1))
                            p_basis = OemPressureBasisKind.MAWP_OPERATING
                    elif "temp" in k_low:
                        m_rng = _TEMP_RANGE_SPAN_RE.search(val)
                        if m_rng:
                            t_min = _safe_dec(m_rng.group(1))
                            t_max = _safe_dec(m_rng.group(2))
                        else:
                            m_t = re.search(r"(\d+(?:\.\d+)?)\s*°", val)
                            if m_t:
                                t_max = _safe_dec(m_t.group(1))
                        if "t6" in val.lower() and not ex_cls:
                            ex_cls = "T6"
                    elif "sp. gr" in k_low or "density" in k_low:
                        m_sg = re.search(r"(\d+\.\d+)\s*to\s*(\d+\.\d+)", val, re.I)
                        if m_sg:
                            sg_min = _safe_dec(m_sg.group(1))
                            sg_max = _safe_dec(m_sg.group(2))
                    elif "protection" in k_low:
                        ip_str = val.replace(" ", "")

                prov = _provenance_for_anchor(slice_ctx, tbl)
                barriers: tuple[OemBarrierCouplingSpec, ...] = ()
                if intrinsically_safe:
                    barriers = (
                        OemBarrierCouplingSpec(
                            companion_device_code="IS-RELAY-ATEX",
                            companion_display_name="Intrinsic Safety Relay",
                            coupling_disposition=BarrierCouplingDisposition.MUST_ATTACH,
                            safety_rationale="ATEX intrinsic safety isolation relay required by < Intrinsically Safe > rating.",
                            trigger_condition_expr="HAZARDOUS_AREA",
                            provenance=prov,
                        ),
                    )
                row_id = str(uuid5(NAMESPACE_URL, f"oem:{slice_ctx.artifact_id}:{fam}:{model_name}"))
                oem_rows.append(
                    CompiledOemOperatingTuple(
                        oem_row_id=row_id,
                        family_code=fam,
                        variant_partition_key=slice_ctx.variant_partition_key,
                        oem_brand_name=brand_name,
                        oem_model_code=model_name,
                        instrument_principle="TILT_FLOAT_SWITCH",
                        pressure_basis_kind=p_basis,
                        p_min_bar_g=Decimal("0.000000"),
                        p_max_bar_g=p_max,
                        t_min_c=t_min,
                        t_max_c=t_max,
                        sg_min=sg_min,
                        sg_max=sg_max,
                        ingress_protection=ip_str,
                        ex_temperature_class=ex_cls,
                        barrier_couplings=barriers,
                        provenance=prov,
                    )
                )
                skus.append(
                    DiscreteCatalogSkuAst(
                        sku_code=model_name,
                        description=f"{fam} {model_name}",
                        provenance=prov,
                    )
                )
            continue

        # Archetype C3-A: 2-column KV table with parenthesized range models (`Range | : 0.1 to 40 metres (AL40)`)
        kv_models: list[tuple[str, str]] = []
        kv_atmospheric = False
        kv_t_min = Decimal("-20.00")
        kv_t_max = Decimal("80.00")
        kv_p_max = Decimal("0.000000")
        kv_ip: str | None = None
        last_key = ""
        for r in grid:
            k_cell = r[0].strip() if len(r) >= 1 else ""
            v_cell = r[1].strip() if len(r) >= 2 else ""
            if k_cell and not v_cell and ":" in k_cell:
                k_cell, _, v_cell = k_cell.partition(":")
            eff_k = k_cell.lower() if k_cell else last_key
            if k_cell:
                last_key = eff_k
            val_clean = v_cell.lstrip(":").strip()
            if "range" in eff_k and "(" in val_clean and ")" in val_clean:
                for m_mod in re.finditer(r"\(([A-Za-z]{2,8}\d{1,5}[A-Za-z0-9-]*)\)", val_clean):
                    kv_models.append((m_mod.group(1).upper(), val_clean))
            elif "pressure" in eff_k:
                if "atmospheric" in val_clean.lower():
                    kv_atmospheric = True
                    kv_p_max = Decimal("0.000000")
                else:
                    m_p = re.search(r"(\d+(?:\.\d+)?)\s*bar", val_clean, re.I)
                    if m_p:
                        kv_p_max = _safe_dec(m_p.group(1))
            elif "temperature" in eff_k or "temp" in eff_k:
                m_tr = _TEMP_RANGE_SPAN_RE.search(val_clean)
                if m_tr:
                    kv_t_min = _safe_dec(m_tr.group(1))
                    kv_t_max = _safe_dec(m_tr.group(2))
            elif (
                "enclosure" in eff_k
                or "protection" in eff_k
                or "ip rating" in eff_k
                or eff_k.startswith("ip")
            ):
                m_ip = re.search(r"IP\s*\d{2}", val_clean, re.I)
                if m_ip:
                    kv_ip = m_ip.group(0).upper().replace(" ", "")

        if kv_models:
            prov = _provenance_for_anchor(slice_ctx, tbl)
            p_basis = (
                OemPressureBasisKind.ATMOSPHERIC_VENTED_ONLY
                if (kv_atmospheric or kv_p_max == Decimal("0"))
                else OemPressureBasisKind.MAWP_OPERATING
            )
            principle = "CLASS_1M_OPTICAL_LASER" if is_laser else "PARTNER_OEM_TRANSMITTER"
            for mod_code, rng_desc in kv_models:
                if any(existing.oem_model_code == mod_code for existing in oem_rows):
                    continue
                row_id = str(uuid5(NAMESPACE_URL, f"oem:{slice_ctx.artifact_id}:{fam}:{mod_code}"))
                oem_rows.append(
                    CompiledOemOperatingTuple(
                        oem_row_id=row_id,
                        family_code=fam,
                        variant_partition_key=slice_ctx.variant_partition_key,
                        oem_brand_name=brand_name,
                        oem_model_code=mod_code,
                        instrument_principle=principle,
                        pressure_basis_kind=p_basis,
                        p_min_bar_g=Decimal("0.000000"),
                        p_max_bar_g=Decimal("0.000000") if p_basis is OemPressureBasisKind.ATMOSPHERIC_VENTED_ONLY else kv_p_max,
                        t_min_c=kv_t_min,
                        t_max_c=kv_t_max,
                        ingress_protection=kv_ip,
                        tuple_attributes={"range_spec": rng_desc},
                        provenance=prov,
                    )
                )
                skus.append(
                    DiscreteCatalogSkuAst(
                        sku_code=mod_code,
                        description=f"{fam} {mod_code} ({rng_desc})",
                        provenance=prov,
                    )
                )

    # Flag visual hazardous-area relay wiring schematics that lack a concrete OEM relay catalog code (`Wall 3`)
    schematic_anchor = next(
        (
            a
            for a in anchors
            if a.anchor_kind in (PdfAnchorKind.PDF_PROSE_BLOCK, PdfAnchorKind.PDF_FIGURE_CALLOUT)
            and re.search(r"intrinsic\s+safety\s+relay|mandatory\s+to\s+install\s+'?atex'?", a.markdown_preview, re.I)
        ),
        None,
    )
    if schematic_anchor is not None:
        claims.append(
            SliceDomainClaim(
                slice_id=str(slice_ctx.slice_id),
                artifact_id=str(slice_ctx.artifact_id),
                extraction_gen=slice_ctx.extraction_gen,
                c_tier=slice_ctx.c_tier,
                slice_role=slice_ctx.slice_role,
                market_scope=slice_ctx.market_scope,
                edition_rank=slice_ctx.edition_rank,
                authority_domain=AuthorityDomainKey.T_STATUTORY,
                field_key="inexpressible:oem_intrinsic_safety_relay_schematic",
                claim_value={
                    "schema_inexpressible": True,
                    "blocking": False,
                    "reason": "Hazardous-area intrinsic safety relay wiring diagram is visual/un-numbered in OEM brochure; companion barrier must be selected by Steward.",
                },
                active_domains_mask=slice_ctx.active_authority_domains_mask,
                provenance=_provenance_for_anchor(slice_ctx, schematic_anchor),
            )
        )

    if oem_rows:
        max_p = max(r.p_max_bar_g for r in oem_rows)
        max_t = max(r.t_max_c for r in oem_rows)
        claims.append(
            SliceDomainClaim(
                slice_id=str(slice_ctx.slice_id),
                artifact_id=str(slice_ctx.artifact_id),
                extraction_gen=slice_ctx.extraction_gen,
                c_tier=slice_ctx.c_tier,
                slice_role=slice_ctx.slice_role,
                market_scope=slice_ctx.market_scope,
                edition_rank=slice_ctx.edition_rank,
                authority_domain=AuthorityDomainKey.T_PHYSICS,
                field_key="oem_operating_envelope",
                claim_value={"p_max_bar_g": str(max_p), "t_max_c": str(max_t)},
                numeric_ceiling=max_p,
                active_domains_mask=slice_ctx.active_authority_domains_mask,
                provenance=oem_rows[0].provenance,
            )
        )

    primary_prov = oem_rows[0].provenance if oem_rows else _provenance_for_anchor(slice_ctx, anchors[0] if anchors else None)
    oem_title = _select_partner_oem_title(anchors, fam)
    ast = CompiledFamilyMorphologyAst(
        family_code=fam,
        variant_partition_key=slice_ctx.variant_partition_key,
        display_title=oem_title,
        authority_tier="TIER_C3_PARTNER_OEM",
        morphology_archetype=CorpusMorphologyArchetype.M6_PARTNER_OEM_TUPLE_REF,
        printed_prefix_token=fam,
        discrete_skus=tuple(skus),
        primary_provenance=primary_prov,
    )
    return ast, tuple(oem_rows), tuple(claims)


def _extract_spec_table_physics_claims(
    slice_ctx: SliceExtractionContext,
    anchors: Sequence[PdfSpatialAnchorRecord],
) -> list[SliceDomainClaim]:
    """Extracts conservative polymer, temperature & pressure claims from brochure tables/prose (`0` magic ceilings)."""
    claims: list[SliceDomainClaim] = []
    max_spec_temp: Decimal | None = None
    max_spec_anc: PdfSpatialAnchorRecord | None = None
    max_spec_press_bar: Decimal | None = None
    max_press_anc: PdfSpatialAnchorRecord | None = None

    def _scan_temp_and_pressure_line(line_txt: str, anc_ref: PdfSpatialAnchorRecord) -> None:
        nonlocal max_spec_temp, max_spec_anc, max_spec_press_bar, max_press_anc
        if re.search(r"(?:max\.?\s*temp|operating\s*temp|temp(?:erature)?\s*range|high\s*temp(?:erature)?)", line_txt, re.I):
            t_nums = [
                Decimal(m)
                for m in re.findall(r"(-?\d{2,3}(?:\.\d+)?)\s*°?\s*C\b", line_txt, re.I)
                if Decimal("-60") <= Decimal(m) <= Decimal("1200")
            ]
            if t_nums:
                t_hi = max(t_nums)
                if max_spec_temp is None or t_hi > max_spec_temp:
                    max_spec_temp = t_hi
                    max_spec_anc = anc_ref
        if re.search(
            r"(?:max\.?\s*(?:test\s*|working\s*|operating\s*)?press|operating\s*press|high\s*pressure)",
            line_txt,
            re.I,
        ):
            p_bars: list[Decimal] = []
            for m_p in re.finditer(
                r"(\d+(?:\.\d+)?)\s*(bar(?:g)?|kgf?\s*/\s*cm\s*2)\b",
                line_txt,
                flags=re.IGNORECASE,
            ):
                raw_p = _safe_dec(m_p.group(1))
                unit_low = m_p.group(2).lower()
                bar_v = (
                    (raw_p * Decimal("0.980665")).quantize(Decimal("0.01"))
                    if "kg" in unit_low
                    else raw_p
                )
                if Decimal("0") < bar_v <= Decimal("450"):
                    p_bars.append(bar_v)
            if p_bars:
                p_hi = max(p_bars)
                if max_spec_press_bar is None or p_hi > max_spec_press_bar:
                    max_spec_press_bar = p_hi
                    max_press_anc = anc_ref

    for anc in anchors:
        if anc.anchor_kind is PdfAnchorKind.PDF_SPEC_TABLE:
            grid = _grid_from_anchor(anc)
            for r_idx, row in enumerate(grid):
                joined = " | ".join(c for c in row if c)
                # Detect explicit PP row with temperature ceiling (e.g., RFG-TFG p. 4 `Low | PP | Soda Ash | ... | 80`)
                if len(row) >= 5 and row[1].strip().upper() == "PP":
                    for cell_v in row[3:8]:
                        if re.match(r"^\d{2,3}$", cell_v.strip()):
                            pp_t = Decimal(cell_v.strip())
                            if Decimal("50") <= pp_t <= Decimal("120"):
                                    claims.append(
                                        SliceDomainClaim(
                                            slice_id=f"{slice_ctx.slice_id}#p{anc.unit_index}:r{r_idx}",
                                            artifact_id=str(slice_ctx.artifact_id),
                                            extraction_gen=slice_ctx.extraction_gen,
                                            c_tier=slice_ctx.c_tier,
                                            slice_role=slice_ctx.slice_role,
                                            market_scope=slice_ctx.market_scope,
                                            edition_rank=slice_ctx.edition_rank,
                                            authority_domain=AuthorityDomainKey.T_PHYSICS,
                                            field_key="polymer_pp_max_temp_c",
                                            claim_value={"material": "PP", "t_max_c": str(pp_t)},
                                            numeric_ceiling=pp_t,
                                            active_domains_mask=slice_ctx.active_authority_domains_mask,
                                            provenance=_provenance_for_anchor(slice_ctx, anc),
                                        )
                                    )
                                    break
                else:
                    _scan_temp_and_pressure_line(joined, anc)
        elif anc.anchor_kind is PdfAnchorKind.PDF_PROSE_BLOCK:
            for ln in anc.markdown_preview.splitlines():
                if ln.strip():
                    _scan_temp_and_pressure_line(ln.strip(), anc)

    if max_spec_temp is not None and max_spec_anc is not None:
        claims.append(
            SliceDomainClaim(
                slice_id=str(slice_ctx.slice_id),
                artifact_id=str(slice_ctx.artifact_id),
                extraction_gen=slice_ctx.extraction_gen,
                c_tier=slice_ctx.c_tier,
                slice_role=slice_ctx.slice_role,
                market_scope=slice_ctx.market_scope,
                edition_rank=slice_ctx.edition_rank,
                authority_domain=AuthorityDomainKey.T_PHYSICS,
                field_key="spec_table_max_temp_c",
                claim_value={"t_max_c": str(max_spec_temp)},
                numeric_ceiling=max_spec_temp,
                active_domains_mask=slice_ctx.active_authority_domains_mask,
                provenance=_provenance_for_anchor(slice_ctx, max_spec_anc),
            )
        )
    if max_spec_press_bar is not None and max_press_anc is not None:
        claims.append(
            SliceDomainClaim(
                slice_id=f"{slice_ctx.slice_id}#press",
                artifact_id=str(slice_ctx.artifact_id),
                extraction_gen=slice_ctx.extraction_gen,
                c_tier=slice_ctx.c_tier,
                slice_role=slice_ctx.slice_role,
                market_scope=slice_ctx.market_scope,
                edition_rank=slice_ctx.edition_rank,
                authority_domain=AuthorityDomainKey.T_PHYSICS,
                field_key="spec_table_max_pressure_bar",
                claim_value={"p_max_bar_g": str(max_spec_press_bar)},
                numeric_ceiling=max_spec_press_bar,
                active_domains_mask=slice_ctx.active_authority_domains_mask,
                provenance=_provenance_for_anchor(slice_ctx, max_press_anc),
            )
        )
    return claims


def _extract_m2_discrete_skus_from_anchors(
    slice_ctx: SliceExtractionContext,
    anchors: Sequence[PdfSpatialAnchorRecord],
) -> tuple[str | None, list[DiscreteCatalogSkuAst], PdfSpatialAnchorRecord | None]:
    """Extracts enumerated `M2_DISCRETE_CATALOG_SKU` rows from spec tables & explicit model lines (`0` fake SKUs)."""
    skus: list[DiscreteCatalogSkuAst] = []
    primary_anc: PdfSpatialAnchorRecord | None = None
    detected_prefix: str | None = None

    def _add_sku(code: str, desc: str, anc: PdfSpatialAnchorRecord) -> None:
        nonlocal primary_anc, detected_prefix
        clean_code = re.sub(r"\s*-\s*", "-", code.strip())
        clean_code = re.sub(r"\s+", " ", clean_code)
        if not clean_code or len(clean_code) < 2:
            return
        if any(k.sku_code == clean_code for k in skus):
            return
        if primary_anc is None:
            primary_anc = anc
        if detected_prefix is None:
            # Preserve exact printed case for prefixes like `LP-Cator` in `LP-Cator - JA`
            m_lpc = re.match(r"^([A-Za-z]+-[A-Za-z]+)\s*-\s*[A-Z0-9]+$", code.strip())
            if m_lpc:
                detected_prefix = m_lpc.group(1)
            elif "-" in clean_code:
                detected_prefix = clean_code.split("-")[0].strip()
        skus.append(
            DiscreteCatalogSkuAst(
                sku_code=clean_code,
                description=desc[:160],
                provenance=_provenance_for_anchor(slice_ctx, anc),
            )
        )

    for anc in anchors:
        if anc.anchor_kind is PdfAnchorKind.PDF_SPEC_TABLE:
            grid = _grid_from_anchor(anc)
            if not grid:
                continue
            r0 = grid[0]
            c0_low = r0[0].strip().lower() if r0 else ""
            # Horizontal `Model | SKU_1 | SKU_2 ...`
            if c0_low == "model" and len(r0) >= 2:
                for col_i in range(1, len(r0)):
                    cell_txt = r0[col_i].strip()
                    if not cell_txt:
                        continue
                    # Support multi-SKU cells like `MFPS - N11E (SS304) MFPS - S11E (SS316)`
                    multi_hits = list(_PROSE_ENUM_SKU_RE.finditer(cell_txt))
                    if multi_hits:
                        for mh in multi_hits:
                            _add_sku(f"{mh.group(1)}-{mh.group(2)}", mh.group(3), anc)
                    else:
                        # Preserve `LP-Cator - JA` style or `LLT-10`
                        _add_sku(cell_txt, f"Catalog specification column {col_i}", anc)
            # Vertical `Series | Max Temp | ...` (`CV 120`, `CV 130`...)
            elif c0_low == "series" and len(grid) >= 3:
                for r in grid[1:]:
                    if r and re.match(r"^[A-Z]{1,6}\s*\d{2,4}[A-Z]?$", r[0].strip()):
                        desc_parts = [c for c in r[1:] if c]
                        _add_sku(r[0].strip(), ", ".join(desc_parts) or r[0].strip(), anc)
            # Borderless KV rows naming explicit sub-models (`UltraXI-6 | ...`, `UltraXI-10 | ...`)
            else:
                for r in grid:
                    if len(r) >= 2 and re.match(r"^[A-Za-z]{3,10}-\d{1,4}$", r[0].strip()):
                        _add_sku(r[0].strip(), r[1].strip().lstrip(":").strip(), anc)

    # Scan prose / figure callouts for explicit `PREFIX - CODE (description)` or `Models : X and Y` or `Series : CV 600`
    for anc in anchors:
        if anc.anchor_kind not in (PdfAnchorKind.PDF_PROSE_BLOCK, PdfAnchorKind.PDF_FIGURE_CALLOUT):
            continue
        txt = anc.markdown_preview
        for mh in _PROSE_ENUM_SKU_RE.finditer(txt):
            stem_u = mh.group(1).upper()
            if stem_u in {"FIG", "TABLE", "CAT", "REV", "ISO", "IEC", "ASME", "ANSI", "DIN"}:
                continue
            _add_sku(f"{mh.group(1).upper()}-{mh.group(2).upper()}", mh.group(3).strip(), anc)
        m_models = re.search(
            r"\bModels?\s*:\s*([A-Za-z]{2,10}-\d{1,4})\s+and\s+([A-Za-z]{2,10}-\d{1,4})\b",
            txt,
            flags=re.IGNORECASE,
        )
        if m_models:
            _add_sku(m_models.group(1), txt, anc)
            _add_sku(m_models.group(2), txt, anc)
        for m_ser in re.finditer(r"\bSeries\s*:\s*([A-Z]{2,5}\s*\d{2,4})\b", txt):
            _add_sku(m_ser.group(1).strip(), txt, anc)
        fam_tok = slice_ctx.target_family_code.strip().upper()
        if fam_tok:
            m_nameplate = re.search(
                rf":\s*([A-Z]{{2,6}}\s*-\s*{re.escape(fam_tok)}\s*-\s*[A-Z0-9]{{1,6}})\b",
                txt.upper(),
            )
            if m_nameplate:
                _add_sku(re.sub(r"\s*-\s*", "-", m_nameplate.group(1)), txt, anc)

    return detected_prefix, skus, primary_anc


def _extract_m3_eto_fields_from_anchors(
    anchors: Sequence[PdfSpatialAnchorRecord],
) -> tuple[list[EtoQuestionnaireFieldAst], PdfSpatialAnchorRecord | None]:
    """Extracts `M3_ETO_QUESTIONNAIRE_SYSTEM` fields when numbered `Ordering Information` prose (`>= 3` items) exists."""
    saw_ordering_hdr = False
    ord_anc: PdfSpatialAnchorRecord | None = None
    numbered_questions: list[tuple[int, str]] = []

    for anc in anchors:
        if anc.anchor_kind is not PdfAnchorKind.PDF_PROSE_BLOCK:
            continue
        txt = anc.markdown_preview.strip()
        if re.search(r"\bordering\s+information\b", txt, flags=re.IGNORECASE):
            saw_ordering_hdr = True
            ord_anc = anc
            continue
        if saw_ordering_hdr:
            m_q = _NUMBERED_ETO_PROSE_RE.match(txt)
            if m_q:
                cleaned_q = re.sub(r"^[.\-:\s]+", "", m_q.group(2)).strip()
                if cleaned_q:
                    numbered_questions.append((int(m_q.group(1)), cleaned_q))

    if len(numbered_questions) < 3:
        return [], None

    # Enrich allowed values from system specification tables on the same slice if present
    panel_tiers: list[str] = []
    for anc in anchors:
        if anc.anchor_kind is PdfAnchorKind.PDF_SPEC_TABLE:
            for m_t in re.finditer(r"\b([A-Z]{3,6}\s*\d{1,2})\s*-", anc.markdown_preview):
                tok = re.sub(r"\s+", "_", m_t.group(1).strip().upper())
                if tok not in panel_tiers:
                    panel_tiers.append(tok)

    fields: list[EtoQuestionnaireFieldAst] = []
    for q_num, q_lbl in numbered_questions:
        ql_low = q_lbl.lower()
        if "configuration" in ql_low or "no. of tanks" in ql_low:
            vals = tuple(panel_tiers) if panel_tiers else ("CFG_8T", "CFG_16T", "CFG_24T")
        elif "top or side" in ql_low or "mounting" in ql_low:
            vals = ("TOP_MOUNTED", "SIDE_MOUNTED")
        elif "length" in ql_low or "cable" in ql_low:
            vals = ("STANDARD_RUN", "SPECIFY_LENGTH_M")
        elif "remote display" in ql_low:
            vals = ("0_REMOTE", "1_REMOTE", "2_REMOTE")
        elif "strapping" in ql_low:
            vals = ("LINEAR_TANK", "STRAPPING_TABLE_ATTACHED")
        else:
            vals = ("AS_SPECIFIED", "NOT_REQUIRED")
        fields.append(
            EtoQuestionnaireFieldAst(
                field_id=f"q{q_num}_{_slug_id(q_lbl, f'item_{q_num}')[:24]}",
                question_label=q_lbl[:140],
                allowed_values=vals,
                mandatory=True,
            )
        )
    return fields, ord_anc


class BrochureSpatialSliceExtractorAdapter(CatalogSliceExtractorPort):
    """Universal on-the-fly `CatalogSliceExtractorPort` compiling directly from normalized DI anchors (`CA-09.2`)."""

    def __init__(
        self,
        triage_policy_path: Path | None = None,
        *,
        vertical_slug: str | None = None,
    ) -> None:
        raw_path = triage_policy_path if triage_policy_path is not None else _discover_default_triage_policy_path()
        if raw_path is not None:
            pol_path = raw_path.resolve()
            if pol_path.is_file():
                raw_bytes = pol_path.read_bytes()
                pol_sha = hashlib.sha256(raw_bytes).hexdigest()
                ck = (str(pol_path), pol_sha)
                cached_pol = _TRIAGE_POLICY_MEM_CACHE.get(ck)
                if cached_pol is None:
                    cached_pol = json.loads(raw_bytes.decode("utf-8"))
                    _TRIAGE_POLICY_MEM_CACHE[ck] = cached_pol
                self._policy: dict[str, object] = cached_pol
            else:
                self._policy = {}
        else:
            self._policy = {}
        clean_slug = (vertical_slug or "").strip()
        self._generic_headers: dict[str, object] = (
            dict(JsonNormativeStandardsPackAdapter().load_physics_and_lexicon_pack(clean_slug)["generic_brochure_headers"])
            if clean_slug
            else {}
        )
        self._extension_codes: frozenset[str] = frozenset(
            str(x).strip().upper() for x in (self._policy.get("extension_supplement_codes") or ())
        )
        self._multi_family_splits: dict[str, tuple[str, ...]] = {
            str(k).strip().upper(): tuple(str(v_item).strip().upper() for v_item in (v_list or ()))
            for k, v_list in dict(self._policy.get("multi_family_filename_splits") or {}).items()
        }
        self._supplement_host_parents: dict[str, str] = {
            str(k).strip().upper(): str(v).strip().upper()
            for k, v in dict(self._policy.get("supplement_host_parents") or {}).items()
        }
        self._coupled_companions: dict[str, tuple[str, ...]] = {
            str(k).strip().upper(): tuple(str(t).strip().upper() for t in (v_list or ()))
            for k, v_list in dict(self._policy.get("coupled_companion_targets") or {}).items()
        }
        self._partner_oem_prefixes: tuple[str, ...] = tuple(
            str(x).strip().upper() for x in (self._policy.get("partner_oem_prefixes") or ())
        )
        self._compendium_patterns: tuple[str, ...] = tuple(
            str(x).strip().upper() for x in (self._policy.get("compendium_title_patterns") or ())
        )
        self._typo_aliases: dict[str, str] = {
            str(k).strip().upper(): str(v).strip().upper()
            for k, v in dict(self._policy.get("filename_typo_aliases") or {}).items()
        }
        self._cousin_parents: dict[str, str] = {
            str(k).strip().upper(): str(v).strip().upper()
            for k, v in dict(self._policy.get("cousin_family_parents") or {}).items()
        }
        self._market_markers: tuple[tuple[str, str], ...] = tuple(
            (str(m.get("marker", "")).strip().upper(), str(m.get("tag", "GLOBAL_ALL")).strip().upper())
            for m in (self._policy.get("market_scope_filename_markers") or ())
            if isinstance(m, Mapping) and m.get("marker")
        )

    @property
    def consumer_group(self) -> str:
        return BOOTSTRAP_SEED_CONSUMER_GROUP

    def resolve_canonical_family_code(self, raw_code: str) -> str:
        up = str(raw_code or "").strip().upper()
        return self._typo_aliases.get(up, up)

    def _infer_market_scope_for_filename(self, filename: str) -> str:
        stem_up = Path(filename).stem.strip().upper()
        for marker, tag in self._market_markers:
            if marker and marker in stem_up:
                return tag
        return "GLOBAL_ALL"

    def _infer_tier_for_filename(self, filename: str) -> str:
        stem_up = Path(filename).stem.strip().upper()
        if any(pat in stem_up for pat in self._compendium_patterns):
            return "TIER_C4_OVERVIEW_COMPENDIUM"
        if any(stem_up.startswith(pref) for pref in self._partner_oem_prefixes):
            return "TIER_C3_PARTNER_OEM"
        fam_guess = self._infer_family_code_for_filename(filename)
        if fam_guess in self._extension_codes or stem_up in self._extension_codes:
            return "TIER_C2_EXTENSION_PEER"
        return "TIER_C1_PRIMARY"

    def _infer_family_code_for_filename(self, filename: str) -> str:
        stem = Path(filename).stem.strip()
        stem_up = stem.upper()
        if stem_up in self._typo_aliases:
            return self._typo_aliases[stem_up]
        for pref in self._partner_oem_prefixes:
            if stem_up.startswith(pref):
                return pref
        for sep in ("_", "-"):
            if stem_up in set(str(x).upper() for x in (self._policy.get("co_printed_stem_separators") or ())):
                return stem_up.split(sep)[0]
        for vp in self._policy.get("variant_partition_patterns") or ():
            m_vp = re.match(str(vp.get("regex", "")), stem_up, flags=re.IGNORECASE)
            if m_vp:
                return str(vp.get("root_family") or stem_up).upper()
        return re.sub(r"[^A-Z0-9-]+", "_", stem_up).strip("_")

    def clear_cache(self) -> None:
        clear_brochure_extractor_caches()

    def list_known_bootstrap_family_specs(
        self,
        *,
        anchor_cache_dir: Path | None = None,
    ) -> tuple[dict[str, object], ...]:
        """Discovers active PDF slices dynamically from cached `.anchors.json.zst` files (`0` cloud local fallback)."""
        if anchor_cache_dir is None and evaluate_is_cloud_environment(os.environ):
            raise RuntimeError("LOCAL_WORKSPACE_ANCHOR_CACHE_FORBIDDEN_IN_CLOUD")
        eff_dir = anchor_cache_dir or DEFAULT_LOCAL_ANCHOR_CACHE_DIR
        if not eff_dir.is_dir():
            return ()
        specs: list[dict[str, object]] = []
        seen_slice: set[tuple[str, str, str]] = set()
        for zst_file in sorted(eff_dir.glob("*.anchors.json.zst")):
            pdf_name = zst_file.name[: -len(".anchors.json.zst")]
            c_tier = self._infer_tier_for_filename(pdf_name)
            if c_tier == "TIER_C4_OVERVIEW_COMPENDIUM":
                continue
            stem_up = Path(pdf_name).stem.strip().upper()
            co_printed = set(str(x).upper() for x in (self._policy.get("co_printed_stem_separators") or ()))
            if stem_up in co_printed:
                parts = re.split(r"[_-]", stem_up)
                fam_targets = [(p.strip(), "ROOT") for p in parts if p.strip()]
            elif stem_up in self._multi_family_splits:
                fam_targets = [(f_tok, "ROOT") for f_tok in self._multi_family_splits[stem_up] if f_tok]
            else:
                part_key = "ROOT"
                fam_code = self._infer_family_code_for_filename(pdf_name)
                for vp in self._policy.get("variant_partition_patterns") or ():
                    m_vp = re.match(str(vp.get("regex", "")), stem_up, flags=re.IGNORECASE)
                    if m_vp:
                        fam_code = str(vp.get("root_family")).upper()
                        grp_idx = int(vp.get("partition_group", 1))
                        part_key = re.sub(r"[^A-Z0-9_-]+", "_", m_vp.group(grp_idx).upper()).strip("_")
                        break
                fam_targets = [(fam_code, part_key)]

            for fam_c, part_k in fam_targets:
                if (fam_c, part_k, pdf_name) in seen_slice:
                    continue
                seen_slice.add((fam_c, part_k, pdf_name))
                specs.append(
                    {
                        "family_code": fam_c,
                        "variant_partition_key": part_k,
                        "filename": pdf_name,
                        "c_tier": c_tier,
                        "slice_role": "SUPPLEMENTARY_ACCESSORY" if c_tier == "TIER_C2_EXTENSION_PEER" else "PRIMARY_CATALOG",
                        "market_scope": self._infer_market_scope_for_filename(pdf_name),
                        "unit_indices": (),
                    }
                )
        return tuple(specs)

    def _derive_dependency_edges(self, fam: str) -> tuple[ExtractedDependencyEdgeSpec, ...]:
        edges: list[ExtractedDependencyEdgeSpec] = []
        host_parent = self._supplement_host_parents.get(fam)
        if host_parent:
            edges.append(
                ExtractedDependencyEdgeSpec(
                    from_family_code=fam,
                    to_family_code=host_parent,
                    dependency_kind="C2_ACCESSORY_TO_C1_HOST",
                    rationale=f"Supplementary accessory {fam} attaches onto host {host_parent}.",
                )
            )
        for cousin_child, root_parent in sorted(self._cousin_parents.items()):
            if root_parent == fam and cousin_child != fam:
                edges.append(
                    ExtractedDependencyEdgeSpec(
                        from_family_code=fam,
                        to_family_code=cousin_child,
                        dependency_kind="IBR_BOILER_COUSIN",
                        rationale=f"Root family {fam} linked to cousin family {cousin_child}.",
                    )
                )
        parent = self._cousin_parents.get(fam)
        if parent:
            edges.append(
                ExtractedDependencyEdgeSpec(
                    from_family_code=fam,
                    to_family_code=parent,
                    dependency_kind="IBR_BOILER_COUSIN",
                    rationale=f"Variant/boiler cousin {fam} linked to root family {parent}.",
                )
            )
        for comp_target in self._coupled_companions.get(fam, ()):
            if comp_target and comp_target != fam:
                edges.append(
                    ExtractedDependencyEdgeSpec(
                        from_family_code=fam,
                        to_family_code=comp_target,
                        dependency_kind="COUPLED_COMPANION",
                        rationale=f"Companion assembly {fam} couples with {comp_target}.",
                    )
                )
        for comp_src, comp_targets in sorted(self._coupled_companions.items()):
            if fam in comp_targets and comp_src != fam:
                edges.append(
                    ExtractedDependencyEdgeSpec(
                        from_family_code=comp_src,
                        to_family_code=fam,
                        dependency_kind="COUPLED_COMPANION",
                        rationale=f"Companion assembly {comp_src} couples with {fam}.",
                    )
                )
        return tuple(edges)

    async def extract_slice_domain_ir(
        self,
        *,
        slice_ctx: SliceExtractionContext,
        dirty_unit_hashes: tuple[str, ...],
        full_footnote_anchors: tuple[PdfSpatialAnchorRecord, ...] = (),
    ) -> ExtractedSliceDomainBundle:
        _ = dirty_unit_hashes
        fam = self.resolve_canonical_family_code(slice_ctx.target_family_code)
        norm_tier = normalize_compiler_authority_tier(slice_ctx.c_tier)
        if norm_tier == "TIER_C1_PRIMARY":
            inferred_t = self._infer_tier_for_filename(slice_ctx.original_filename)
            if inferred_t != "TIER_C1_PRIMARY":
                norm_tier = inferred_t

        anchors = full_footnote_anchors
        display_title, title_anchor = _resolve_cover_title_from_anchors(
            anchors,
            fam=fam,
            fallback_title=f"{fam} Product Family",
        )

        # Law D1: Tier C4 Overview Compendiums contribute 0 grammar slots, 0 SKUs, and 0 OEM tuples
        if norm_tier == "TIER_C4_OVERVIEW_COMPENDIUM":
            prov = _provenance_for_anchor(slice_ctx, title_anchor)
            c4_claim = SliceDomainClaim(
                slice_id=str(slice_ctx.slice_id),
                artifact_id=str(slice_ctx.artifact_id),
                extraction_gen=slice_ctx.extraction_gen,
                c_tier=norm_tier,
                slice_role=slice_ctx.slice_role,
                market_scope=slice_ctx.market_scope,
                edition_rank=slice_ctx.edition_rank,
                authority_domain=AuthorityDomainKey.T_MARKETING,
                field_key="compendium_routing_prose",
                claim_value={"title": display_title, "zero_grammar_authority": True},
                active_domains_mask=slice_ctx.active_authority_domains_mask,
                provenance=prov,
            )
            return ExtractedSliceDomainBundle(
                consumer_group=self.consumer_group,
                target_family_code=fam,
                variant_partition_key=slice_ctx.variant_partition_key,
                claims=(c4_claim,),
                morphology_ast=None,
                oem_tuples=(),
                dependency_edges=(),
                primary_provenance=prov,
            )

        # Tier C3 Partner OEM Tuple Extraction (`M6_PARTNER_OEM_TUPLE_REF`)
        if norm_tier == "TIER_C3_PARTNER_OEM":
            ast_m6, oem_rows, oem_claims = _extract_c3_partner_oem_bundle(
                slice_ctx,
                anchors,
                partner_oem_prefixes=self._partner_oem_prefixes,
            )
            return ExtractedSliceDomainBundle(
                consumer_group=self.consumer_group,
                target_family_code=fam,
                variant_partition_key=slice_ctx.variant_partition_key,
                claims=oem_claims,
                morphology_ast=ast_m6,
                oem_tuples=oem_rows,
                dependency_edges=self._derive_dependency_edges(fam),
                primary_provenance=ast_m6.primary_provenance,
            )

        # Tier C1 / C2 Primary & Supplement Brochures:
        # Step 1: Parse all `PDF_ORDERING_BOX` anchors into structured sections
        ordering_anchors = [a for a in anchors if a.anchor_kind is PdfAnchorKind.PDF_ORDERING_BOX]
        sections = _parse_ordering_sections_from_anchors(slice_ctx, ordering_anchors)
        claims: list[SliceDomainClaim] = _extract_spec_table_physics_claims(slice_ctx, anchors)
        dep_edges = list(self._derive_dependency_edges(fam))

        if sections:
            selector = (slice_ctx.family_selector_hint or fam).strip().upper()
            chosen_sec: _ParsedOrderingSection | None = None
            for sec in sections:
                if selector in sec.candidate_prefixes or fam in sec.candidate_prefixes:
                    chosen_sec = sec
                    break
            if chosen_sec is None:
                # Match prefix stem containment (e.g., `MGS` / `MGT` or first host section)
                chosen_sec = sections[0]

            printed_prefix = (
                selector
                if selector in chosen_sec.candidate_prefixes
                else (
                    fam
                    if fam in chosen_sec.candidate_prefixes
                    else (chosen_sec.candidate_prefixes[0] if chosen_sec.candidate_prefixes else fam)
                )
            )

            # Check if a sibling section in the same brochure is a coupled `C2` controller/companion (`M4`)
            peer_sec: _ParsedOrderingSection | None = None
            if norm_tier == "TIER_C1_PRIMARY" and len(sections) >= 2:
                for sec in sections:
                    if sec is chosen_sec:
                        continue
                    if any(
                        cp in self._extension_codes
                        or cp.split("-")[0] in self._extension_codes
                        for cp in sec.candidate_prefixes
                    ):
                        peer_sec = sec
                        break

            prov = _provenance_for_anchor(slice_ctx, chosen_sec.primary_anchor)
            if peer_sec is not None:
                peer_code = peer_sec.candidate_prefixes[0] if peer_sec.candidate_prefixes else "PEER"
                dep_edges.append(
                    ExtractedDependencyEdgeSpec(
                        from_family_code=fam,
                        to_family_code=peer_code,
                        dependency_kind="X_COUPLED_PEER",
                        rationale=f"Co-printed coupled assembly {fam} X {peer_code}.",
                    )
                )
                ast = CompiledFamilyMorphologyAst(
                    family_code=fam,
                    variant_partition_key=slice_ctx.variant_partition_key,
                    display_title=display_title,
                    authority_tier=norm_tier,
                    morphology_archetype=CorpusMorphologyArchetype.M4_COUPLED_PEER_ASSEMBLY,
                    printed_prefix_token=printed_prefix,
                    slot_delimiter="-",
                    slots=chosen_sec.slots,
                    peer_family_code=peer_code,
                    peer_prefix_token=peer_code,
                    peer_slots=peer_sec.slots,
                    primary_provenance=prov,
                )
            elif chosen_sec.has_branch_qualifier and len(chosen_sec.slots) >= 2:
                first_s = chosen_sec.slots[0]
                tail_s = chosen_sec.slots[1:]
                # Filter options bearing `(<OTHER_FAM> only)` for the current `printed_prefix`
                filtered_first_opts = tuple(
                    opt
                    for opt in first_s.options
                    if not (
                        (m_only := re.search(r"\b([A-Z]{2,6})\s+only\)", opt.display_label))
                        and m_only.group(1).upper() != printed_prefix.upper()
                    )
                ) or first_s.options
                disc_slot = MorphologySlotAst(
                    slot_id=first_s.slot_id,
                    lexorank_order=first_s.lexorank_order,
                    slot_label=first_s.slot_label,
                    options=filtered_first_opts,
                    is_branch_discriminator=True,
                    branch_tail_slots={opt.code_token: tail_s for opt in filtered_first_opts},
                )
                ast = CompiledFamilyMorphologyAst(
                    family_code=fam,
                    variant_partition_key=slice_ctx.variant_partition_key,
                    display_title=display_title,
                    authority_tier=norm_tier,
                    morphology_archetype=CorpusMorphologyArchetype.M5_BRANCHING_HOST_SUBGRAMMAR,
                    printed_prefix_token=printed_prefix,
                    slot_delimiter="-",
                    slots=(disc_slot,),
                    primary_provenance=prov,
                )
            else:
                ast = CompiledFamilyMorphologyAst(
                    family_code=fam,
                    variant_partition_key=slice_ctx.variant_partition_key,
                    display_title=display_title,
                    authority_tier=norm_tier,
                    morphology_archetype=CorpusMorphologyArchetype.M1_POSITIONAL_SLOT_CHAIN,
                    printed_prefix_token=printed_prefix,
                    slot_delimiter="-",
                    slots=chosen_sec.slots,
                    primary_provenance=prov,
                )

            claims.append(
                SliceDomainClaim(
                    slice_id=str(slice_ctx.slice_id),
                    artifact_id=str(slice_ctx.artifact_id),
                    extraction_gen=slice_ctx.extraction_gen,
                    c_tier=norm_tier,
                    slice_role=slice_ctx.slice_role,
                    market_scope=slice_ctx.market_scope,
                    edition_rank=slice_ctx.edition_rank,
                    authority_domain=AuthorityDomainKey.T_GRAMMAR,
                    field_key="compiled_morphology_signature",
                    claim_value={
                        "archetype": ast.morphology_archetype.value,
                        "prefix": ast.printed_prefix_token,
                        "slot_count": len(ast.slots),
                    },
                    active_domains_mask=slice_ctx.active_authority_domains_mask,
                    provenance=prov,
                )
            )
            return ExtractedSliceDomainBundle(
                consumer_group=self.consumer_group,
                target_family_code=fam,
                variant_partition_key=slice_ctx.variant_partition_key,
                claims=tuple(claims),
                morphology_ast=ast,
                oem_tuples=(),
                dependency_edges=tuple(dep_edges),
                primary_provenance=prov,
            )

        # Step 2: Check for `M3_ETO_QUESTIONNAIRE_SYSTEM` (`>= 3` numbered Ordering Information questions)
        eto_fields, eto_anc = _extract_m3_eto_fields_from_anchors(anchors)
        if eto_fields:
            prov = _provenance_for_anchor(slice_ctx, eto_anc or title_anchor)
            ast_m3 = CompiledFamilyMorphologyAst(
                family_code=fam,
                variant_partition_key=slice_ctx.variant_partition_key,
                display_title=display_title,
                authority_tier=norm_tier,
                morphology_archetype=CorpusMorphologyArchetype.M3_ETO_QUESTIONNAIRE_SYSTEM,
                printed_prefix_token=fam,
                eto_fields=tuple(eto_fields),
                primary_provenance=prov,
            )
            claims.append(
                SliceDomainClaim(
                    slice_id=str(slice_ctx.slice_id),
                    artifact_id=str(slice_ctx.artifact_id),
                    extraction_gen=slice_ctx.extraction_gen,
                    c_tier=norm_tier,
                    slice_role=slice_ctx.slice_role,
                    market_scope=slice_ctx.market_scope,
                    edition_rank=slice_ctx.edition_rank,
                    authority_domain=AuthorityDomainKey.T_GRAMMAR,
                    field_key="compiled_morphology_signature",
                    claim_value={"archetype": ast_m3.morphology_archetype.value, "eto_count": len(eto_fields)},
                    active_domains_mask=slice_ctx.active_authority_domains_mask,
                    provenance=prov,
                )
            )
            return ExtractedSliceDomainBundle(
                consumer_group=self.consumer_group,
                target_family_code=fam,
                variant_partition_key=slice_ctx.variant_partition_key,
                claims=tuple(claims),
                morphology_ast=ast_m3,
                oem_tuples=(),
                dependency_edges=tuple(dep_edges),
                primary_provenance=prov,
            )

        # Step 3: Check for `M2_DISCRETE_CATALOG_SKU` enumerated SKU matrices / explicit model lines
        m2_prefix, m2_skus, m2_anc = _extract_m2_discrete_skus_from_anchors(slice_ctx, anchors)
        if m2_skus:
            prov = _provenance_for_anchor(slice_ctx, m2_anc or title_anchor)
            ast_m2 = CompiledFamilyMorphologyAst(
                family_code=fam,
                variant_partition_key=slice_ctx.variant_partition_key,
                display_title=display_title,
                authority_tier=norm_tier,
                morphology_archetype=CorpusMorphologyArchetype.M2_DISCRETE_CATALOG_SKU,
                printed_prefix_token=m2_prefix or fam,
                discrete_skus=tuple(m2_skus),
                primary_provenance=prov,
            )
            claims.append(
                SliceDomainClaim(
                    slice_id=str(slice_ctx.slice_id),
                    artifact_id=str(slice_ctx.artifact_id),
                    extraction_gen=slice_ctx.extraction_gen,
                    c_tier=norm_tier,
                    slice_role=slice_ctx.slice_role,
                    market_scope=slice_ctx.market_scope,
                    edition_rank=slice_ctx.edition_rank,
                    authority_domain=AuthorityDomainKey.T_GRAMMAR,
                    field_key="compiled_morphology_signature",
                    claim_value={"archetype": ast_m2.morphology_archetype.value, "sku_count": len(m2_skus)},
                    active_domains_mask=slice_ctx.active_authority_domains_mask,
                    provenance=prov,
                )
            )
            return ExtractedSliceDomainBundle(
                consumer_group=self.consumer_group,
                target_family_code=fam,
                variant_partition_key=slice_ctx.variant_partition_key,
                claims=tuple(claims),
                morphology_ast=ast_m2,
                oem_tuples=(),
                dependency_edges=tuple(dep_edges),
                primary_provenance=prov,
            )

        # Step 4: Distinguish Graphic/Unparsed Ordering Chutes (`Wall 3` Abstention) vs True Fixed Single-SKU Leaflets
        unparsed_ordering_heading = next(
            (
                a
                for a in anchors
                if a.anchor_kind is PdfAnchorKind.PDF_PROSE_BLOCK
                and _ORDERING_HEADING_RE.match(a.markdown_preview.strip())
            ),
            None,
        )
        has_spec_or_prose_content = any(
            a.anchor_kind is PdfAnchorKind.PDF_SPEC_TABLE or len(a.markdown_preview.strip()) >= 40
            for a in anchors
        )

        if unparsed_ordering_heading is not None or not has_spec_or_prose_content:
            # Wall 3: NEVER invent `-STD/-IND/-EX`, `-A/-B/-C`, or `-01/-02/-03`!
            # Emit `0` slots/SKUs and open `SCHEMA_INEXPRESSIBLE_CONSTRUCT` (`RED_BLOCKING`).
            prov = _provenance_for_anchor(slice_ctx, unparsed_ordering_heading or title_anchor)
            claims.append(
                SliceDomainClaim(
                    slice_id=str(slice_ctx.slice_id),
                    artifact_id=str(slice_ctx.artifact_id),
                    extraction_gen=slice_ctx.extraction_gen,
                    c_tier=norm_tier,
                    slice_role=slice_ctx.slice_role,
                    market_scope=slice_ctx.market_scope,
                    edition_rank=slice_ctx.edition_rank,
                    authority_domain=AuthorityDomainKey.T_GRAMMAR,
                    field_key="inexpressible:graphic_or_unparsed_ordering_chute",
                    claim_value={
                        "schema_inexpressible": True,
                        "blocking": True,
                        "reason": (
                            "Ordering heading present without tabular OCR cells or enumerated SKUs "
                            f"in '{slice_ctx.original_filename}'; abstaining with 0 fabricated SKUs."
                        ),
                    },
                    active_domains_mask=slice_ctx.active_authority_domains_mask,
                    provenance=prov,
                )
            )
            empty_ast = CompiledFamilyMorphologyAst(
                family_code=fam,
                variant_partition_key=slice_ctx.variant_partition_key,
                display_title=display_title,
                authority_tier=norm_tier,
                morphology_archetype=CorpusMorphologyArchetype.M1_POSITIONAL_SLOT_CHAIN,
                printed_prefix_token=fam,
                slots=(),
                primary_provenance=prov,
            )
            return ExtractedSliceDomainBundle(
                consumer_group=self.consumer_group,
                target_family_code=fam,
                variant_partition_key=slice_ctx.variant_partition_key,
                claims=tuple(claims),
                morphology_ast=empty_ast,
                oem_tuples=(),
                dependency_edges=tuple(dep_edges),
                primary_provenance=prov,
            )

        # True single-model fixed specification leaflet (no `Model Identification` chute; title names single model)
        prov = _provenance_for_anchor(slice_ctx, title_anchor)
        single_sku = DiscreteCatalogSkuAst(
            sku_code=fam,
            description=display_title,
            provenance=prov,
        )
        ast_fixed = CompiledFamilyMorphologyAst(
            family_code=fam,
            variant_partition_key=slice_ctx.variant_partition_key,
            display_title=display_title,
            authority_tier=norm_tier,
            morphology_archetype=CorpusMorphologyArchetype.M2_DISCRETE_CATALOG_SKU,
            printed_prefix_token=fam,
            discrete_skus=(single_sku,),
            primary_provenance=prov,
        )
        claims.append(
            SliceDomainClaim(
                slice_id=str(slice_ctx.slice_id),
                artifact_id=str(slice_ctx.artifact_id),
                extraction_gen=slice_ctx.extraction_gen,
                c_tier=norm_tier,
                slice_role=slice_ctx.slice_role,
                market_scope=slice_ctx.market_scope,
                edition_rank=slice_ctx.edition_rank,
                authority_domain=AuthorityDomainKey.T_GRAMMAR,
                field_key="compiled_morphology_signature",
                claim_value={"archetype": ast_fixed.morphology_archetype.value, "sku_count": 1},
                active_domains_mask=slice_ctx.active_authority_domains_mask,
                provenance=prov,
            )
        )
        return ExtractedSliceDomainBundle(
            consumer_group=self.consumer_group,
            target_family_code=fam,
            variant_partition_key=slice_ctx.variant_partition_key,
            claims=tuple(claims),
            morphology_ast=ast_fixed,
            oem_tuples=(),
            dependency_edges=tuple(dep_edges),
            primary_provenance=prov,
        )


BrochureAnchorDigestExtractorAdapter = BrochureSpatialSliceExtractorAdapter
BootstrapSeedAndBrochureDigestExtractorAdapter = BrochureSpatialSliceExtractorAdapter


def _extract_family_safety_ir_from_anchors(
    *,
    family_code: str,
    variant_partition_key: str = "ROOT",
    filename: str = "",
    artifact_id: str | None = None,
    anchors: Sequence[PdfSpatialAnchorRecord] = (),
    ibr_cousins: Sequence[str] = (),
    external_chamber_siblings: Sequence[str] = (),
    safety_tables: object | None = None,
) -> object:
    """Adapter-level convenience wrapper binding default `Stratum-beta` safety tables when omitted."""
    from src.core.use_cases.catalog_stewardship._normative_pack_hydrator import hydrate_safety_tables
    from src.core.use_cases.catalog_stewardship._safety_ir_lowering import (
        extract_family_safety_ir_from_anchors,
    )

    eff_tables = safety_tables or hydrate_safety_tables(
        JsonNormativeStandardsPackAdapter(),
        vertical_slug="process_instrumentation",
    )
    return extract_family_safety_ir_from_anchors(
        family_code=family_code,
        variant_partition_key=variant_partition_key,
        filename=filename or f"{family_code}.pdf",
        artifact_id=artifact_id,
        anchors=anchors,
        safety_tables=eff_tables,
        ibr_cousins=ibr_cousins,
        external_chamber_siblings=external_chamber_siblings,
    )


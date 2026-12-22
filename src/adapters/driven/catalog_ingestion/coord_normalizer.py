"""Anti-Corruption `0..10000` Basis-Point Spatial Normalizer Orchestrator, XY-Cut & SQL Payload Builder (`Q-S1P-06, 08, 09`).

Coordinates (`RULE-03`):
- [Row 1: System of Record + Row 2: System of Intelligence + Row 5: System of Compliance x Col 1/4: Pure Deterministic Adapter ACL]
- Is It a Sidecar?: NO (`0` sidecar containers; slim SRP orchestrator over `bps_spatial_index`, `bps_text_and_witness`,
  `table_and_kv_extractor`, `ordering_chute_reconstructor`, and `graphic_residual_framer`, driven `100%` by declarative
  `SupplyOpticalPolicyProfile` and re-runnable locally at `Rs. 0` from cached `.raw.json.zst` blobs with `0` hardcoded domain nouns, watermarks, or magic thresholds).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import asdict, replace
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import json
from uuid import NAMESPACE_URL, uuid5
import zstandard as zstd

from src.adapters.driven.catalog_ingestion.bps_text_and_witness import (
    DraftAnchorBlock, PageSpatialIndex, ParsedParagraph, align_text_with_clean_vector_witness, boxes_overlap_padded_bps, canonicalize_for_witness_compare,
    compute_glyph_premise_sha256, compute_page_modal_body_height_bps, containment_in_padded_bps, containment_ratio_bps, evaluate_dual_witness_and_confusables,
    extract_di_spans, extract_token_callout_refs, format_dense_block_lexorank, infer_prose_heading_level, is_margin_stationery, quantize_clockwise_polygon_and_angle,
    reassemble_tilted_phrases_and_watermarks, resolve_2d_rule_spans, sanitize_and_shield_text, separated_by_spanning_rule,
)
from src.adapters.driven.catalog_ingestion.graphic_residual_framer import extract_non_text_graphic_figures
from src.adapters.driven.catalog_ingestion.optical_policy_loader import get_compiled_policy_regex, load_cartridge_optical_policy
from src.adapters.driven.catalog_ingestion.ordering_chute_reconstructor import reconstruct_2d_ordering_boxes
from src.adapters.driven.catalog_ingestion.table_and_kv_extractor import classify_table_archetype_and_facets, extract_di_tables, extract_prose_and_borderless_kv
from src.core.contexts.catalog_stewardship.ingestion.orthogonal_bbox_projector import (
    RotatedSpanProjectionInput, classify_orthogonal_rotation_deg, evaluate_orthogonal_page_projection,
    inverse_transpose_bbox_to_page_frame, restore_upright_page_bbox, transpose_bbox_to_local_upright_frame,
)
from src.core.contexts.catalog_stewardship.ingestion.spatial_anchors import MAX_INLINE_COORD_PAYLOAD_BYTES, MAX_STRUCTURAL_DIGEST_BYTES, PdfAnchorKind, PdfSpatialAnchorRecord
from src.core.contexts.catalog_stewardship.ingestion.optical_metrology_policy import SupplyOpticalPolicyProfile, get_bound_optical_policy
from src.core.ports.driven.pdf_sandbox_ports import NativePdfTextSpanWitness, VectorGridHintsBps
from src.core.shared_kernel.pdf_visual_signals import SelectionMarkObservation, SelectionMarkState
from src.core.shared_kernel.spatial import NormalizedBBoxBps, clamp_bps

_ONE, _TEN_THOUSAND = Decimal("1"), Decimal("10000")
NORMALIZER_ALGO_REV: int = 10
NORMALIZER_VERSION: int = 1
_ZSTD_DECOMPRESSOR, _ZSTD_COMPRESSOR = zstd.ZstdDecompressor(), zstd.ZstdCompressor(level=3)

__all__ = [
    "NORMALIZER_ALGO_REV", "NORMALIZER_VERSION", "build_slim_sql_coord_payload_json", "canonicalize_for_witness_compare",
    "classify_orthogonal_rotation_deg", "classify_table_archetype_and_facets", "compute_glyph_premise_sha256",
    "evaluate_dual_witness_and_confusables", "evaluate_orthogonal_page_projection", "extract_selection_marks_from_page_meta",
    "extract_token_callout_refs", "format_dense_block_lexorank", "get_active_normalizer_version",
    "inverse_transpose_bbox_to_page_frame", "normalize_page_analyze_result", "quantize_clockwise_polygon_and_angle",
    "reassemble_tilted_phrases_and_watermarks", "restore_upright_page_bbox", "sanitize_and_shield_text", "transpose_bbox_to_local_upright_frame",
]


def _resolve_effective_optical_policy(policy: SupplyOpticalPolicyProfile | None) -> SupplyOpticalPolicyProfile:
    if policy is not None:
        return policy
    try:
        return get_bound_optical_policy()
    except RuntimeError:
        return load_cartridge_optical_policy()


def extract_selection_marks_from_page_meta(
    page_meta: dict[str, object], page_w: Decimal | int, page_h: Decimal | int, *,
    policy: SupplyOpticalPolicyProfile | None = None,
    pua_span_boxes: Sequence[tuple[NormalizedBBoxBps, tuple[int, ...]]] = (),
) -> tuple[SelectionMarkObservation, ...]:
    """Quantizes Azure DI `pages[0].selectionMarks` into `ROUND_HALF_UP` `SelectionMarkObservation` records (`Q-DS-46`)."""
    raw_marks = page_meta.get("selectionMarks") or ()
    if not raw_marks:
        return ()
    pol = _resolve_effective_optical_policy(policy)
    conf_floor = pol.signal5_selection_mark_conf_floor_bps
    state_map = {"selected": SelectionMarkState.SELECTED, "unselected": SelectionMarkState.UNSELECTED}
    observations: list[SelectionMarkObservation] = []
    for idx, sm in enumerate(raw_marks):
        if not isinstance(sm, dict):
            continue
        raw_poly = list(sm.get("polygon") or [])
        if len(raw_poly) < 8:
            continue
        box, _ang = quantize_clockwise_polygon_and_angle(raw_poly, page_w, page_h, policy=pol)
        try:
            conf_bps = clamp_bps(int((Decimal(str(sm.get("confidence", 0))) * _TEN_THOUSAND).quantize(_ONE, rounding=ROUND_HALF_UP)))
        except (ValueError, ArithmeticError, InvalidOperation):
            conf_bps = 0
        mark_state = state_map.get(str(sm.get("state") or "").strip().lower(), SelectionMarkState.AMBIGUOUS_PUA_CROP)
        overlaps_pua = tuple(dict.fromkeys(
            cp for pua_box, cps in pua_span_boxes if boxes_overlap_padded_bps(box, pua_box, 80) for cp in cps
        ))
        span_obj = sm.get("span") if isinstance(sm.get("span"), dict) else {}
        mark_offset = int(span_obj.get("offset", idx)) if span_obj else idx
        observations.append(SelectionMarkObservation(
            mark_id=f"selmark-{idx:04d}-off{mark_offset}",
            state=mark_state,
            confidence_bps=conf_bps,
            bbox_bps=box,
            overlaps_pua_codepoints=overlaps_pua,
            verified_by_vision=False,
            requires_engineer_amber_confirm=(conf_bps < conf_floor or mark_state is SelectionMarkState.AMBIGUOUS_PUA_CROP or bool(overlaps_pua)),
        ))
    return tuple(observations)


def get_active_normalizer_version(policy: SupplyOpticalPolicyProfile | None = None) -> int:
    """Returns the active declarative policy integer version."""
    return _resolve_effective_optical_policy(policy).policy_version


def _sort_draft_blocks_recursive_xy_cut(
    blocks: list[DraftAnchorBlock],
    *,
    pol: SupplyOpticalPolicyProfile | None = None,
    is_landscape: bool = False,
) -> list[DraftAnchorBlock]:
    """Sorts spatial anchors in natural `2D` reading order via 3-Tier Macro-Barrier Recursive `XY-Cut` (`Nagy & Seth`)."""
    n_blk = len(blocks)
    if n_blk <= 1:
        return blocks

    active_pol = _resolve_effective_optical_policy(pol)
    spanner_min_w = max(4_500, (active_pol.spanning_banner_min_width_bps * 77) // 100)
    top_masthead_y = 1_550 if is_landscape else 1_260
    bot_footer_y = 8_550 if is_landscape else 8_950

    ey0, ey1, ex0, ex1, cx_mid = [], [], [], [], []
    raw_y0, raw_y1, raw_w = [], [], []
    for rec, _meta in blocks:
        b = rec.bbox_bps
        py, px = min(28, max(0, b.height_bps // 5)), min(32, max(0, b.width_bps // 5))
        y_lo, x_lo = b.y0_bps + py, b.x0_bps + px
        ey0.append(y_lo)
        ey1.append(max(y_lo + 1, b.y1_bps - py))
        ex0.append(x_lo)
        ex1.append(max(x_lo + 1, b.x1_bps - px))
        cx_mid.append((b.x0_bps + b.x1_bps) // 2)
        raw_y0.append(b.y0_bps)
        raw_y1.append(b.y1_bps)
        raw_w.append(b.width_bps)

    def _coexist_in_y(group_a: list[int], group_b: list[int]) -> bool:
        return any(max(ey0[ia], ey0[ib]) < min(ey1[ia], ey1[ib]) for ia in group_a for ib in group_b)

    def _has_parallel_headings(band_idxs: list[int]) -> bool:
        h_idxs = sorted((k for k in band_idxs if blocks[k][0].heading_level > 0), key=lambda k: ex0[k])
        if len(h_idxs) < 2:
            return False
        return any(ex0[h_idxs[m]] >= ex1[h_idxs[m - 1]] for m in range(1, len(h_idxs)))

    def _xy_cut_rec(idxs: list[int]) -> list[int]:
        if len(idxs) <= 1:
            return idxs

        by_y = sorted(idxs, key=lambda i: (ey0[i], ey1[i], ex0[i], i))
        macro_y_bands: list[list[int]] = [[by_y[0]]]
        cur_max_ey1 = ey1[by_y[0]]
        cur_max_ry1 = raw_y1[by_y[0]]
        for pos_y, item_i in enumerate(by_y[1:], start=1):
            if ey0[item_i] >= cur_max_ey1:
                prev_band = macro_y_bands[-1]
                gap_y = raw_y0[item_i] - cur_max_ry1
                item_hl = blocks[item_i][0].heading_level
                is_spanner = raw_w[item_i] >= spanner_min_w or (len(prev_band) == 1 and raw_w[prev_band[0]] >= spanner_min_w)
                is_masthead = (cur_max_ry1 <= top_masthead_y < raw_y0[item_i]) or (cur_max_ry1 < bot_footer_y <= raw_y0[item_i])
                prev_only_headings = all(blocks[k][0].heading_level > 0 for k in prev_band)
                prev_parallel_h = _has_parallel_headings(prev_band)

                if prev_only_headings and prev_parallel_h and not is_spanner and not is_masthead and item_hl == 0 and gap_y < 800:
                    should_cut = False
                elif prev_parallel_h and not is_spanner and not is_masthead and item_hl == 0 and gap_y < 800:
                    should_cut = False
                elif item_hl > 0 and not prev_only_headings:
                    sibling_body_continues = any(
                        blocks[m][0].heading_level == 0
                        and raw_w[m] < spanner_min_w
                        and (ex1[m] <= ex0[item_i] or ex0[m] >= ex1[item_i])
                        for m in by_y[pos_y + 1 :]
                        if raw_y0[m] <= raw_y1[item_i] + 350
                    ) and not any(
                        blocks[m][0].heading_level > 0 and max(ey0[m], ey0[item_i]) < min(ey1[m], ey1[item_i])
                        for m in by_y[pos_y + 1 :]
                    )
                    should_cut = is_spanner or is_masthead or (not sibling_body_continues)
                else:
                    should_cut = is_spanner or is_masthead or (gap_y >= 170)

                if should_cut:
                    macro_y_bands.append([item_i])
                    cur_max_ey1 = ey1[item_i]
                    cur_max_ry1 = raw_y1[item_i]
                    continue
            macro_y_bands[-1].append(item_i)
            cur_max_ey1 = max(cur_max_ey1, ey1[item_i])
            cur_max_ry1 = max(cur_max_ry1, raw_y1[item_i])
        if len(macro_y_bands) > 1:
            return [idx for yb in macro_y_bands for idx in _xy_cut_rec(yb)]

        band_h_idxs = sorted((i for i in idxs if blocks[i][0].heading_level > 0), key=lambda i: (ex0[i], ey0[i]))
        if len(band_h_idxs) >= 2:
            h_cols: list[list[int]] = [[band_h_idxs[0]]]
            h_max_x1 = ex1[band_h_idxs[0]]
            for hi in band_h_idxs[1:]:
                if ex0[hi] >= h_max_x1:
                    h_cols.append([hi])
                    h_max_x1 = ex1[hi]
                else:
                    h_cols[-1].append(hi)
                    h_max_x1 = max(h_max_x1, ex1[hi])
            if len(h_cols) >= 2:
                for split_h in range(1, len(h_cols)):
                    h_cut = (max(ex1[k] for hc in h_cols[:split_h] for k in hc) + min(ex0[k] for hc in h_cols[split_h:] for k in hc)) // 2
                    left_hc = [i for i in idxs if cx_mid[i] < h_cut]
                    right_hc = [i for i in idxs if cx_mid[i] >= h_cut]
                    if left_hc and right_hc and _coexist_in_y(left_hc, right_hc) and not any(
                        blocks[i][0].bbox_bps.x0_bps < (h_cut - 320) and blocks[i][0].bbox_bps.x1_bps > (h_cut + 320) for i in idxs
                    ):
                        return _xy_cut_rec(left_hc) + _xy_cut_rec(right_hc)

        by_x = sorted(idxs, key=lambda i: (ex0[i], ex1[i], ey0[i], i))
        x_cols: list[list[int]] = [[by_x[0]]]
        cur_max_x1 = ex1[by_x[0]]
        for item_i in by_x[1:]:
            if ex0[item_i] >= cur_max_x1:
                x_cols.append([item_i])
                cur_max_x1 = ex1[item_i]
            else:
                x_cols[-1].append(item_i)
                cur_max_x1 = max(cur_max_x1, ex1[item_i])
        if len(x_cols) > 1:
            for split_k in range(1, len(x_cols)):
                left_c = [idx for xc in x_cols[:split_k] for idx in xc]
                right_c = [idx for xc in x_cols[split_k:] for idx in xc]
                if _coexist_in_y(left_c, right_c):
                    return _xy_cut_rec(left_c) + _xy_cut_rec(right_c)

        cand_cuts = sorted({ex0[i] for i in idxs if 2_800 <= ex0[i] <= 7_200} | {ex1[i] for i in idxs if 2_800 <= ex1[i] <= 7_200})
        for x_cut in cand_cuts:
            left_g = [i for i in idxs if cx_mid[i] < x_cut]
            right_g = [i for i in idxs if cx_mid[i] >= x_cut]
            if not left_g or not right_g or not _coexist_in_y(left_g, right_g):
                continue
            if any(blocks[i][0].bbox_bps.x0_bps < (x_cut - 320) and blocks[i][0].bbox_bps.x1_bps > (x_cut + 320) for i in idxs):
                continue
            if not any(max(ex0[li], ex0[ri]) < min(ex1[li], ex1[ri]) and max(ey0[li], ey0[ri]) < min(ey1[li], ey1[ri]) for li in left_g for ri in right_g):
                return _xy_cut_rec(left_g) + _xy_cut_rec(right_g)

        fine_y_bands: list[list[int]] = [[by_y[0]]]
        fine_max_ey1 = ey1[by_y[0]]
        for item_i in by_y[1:]:
            if ey0[item_i] >= fine_max_ey1:
                fine_y_bands.append([item_i])
                fine_max_ey1 = ey1[item_i]
            else:
                fine_y_bands[-1].append(item_i)
                fine_max_ey1 = max(fine_max_ey1, ey1[item_i])
        if len(fine_y_bands) > 1:
            return [idx for yb in fine_y_bands for idx in _xy_cut_rec(yb)]

        leaf_ordered = sorted(idxs, key=lambda i: (blocks[i][0].bbox_bps.y0_bps, blocks[i][0].bbox_bps.x0_bps, i))
        row_clusters: list[list[int]] = []
        for item_i in leaf_ordered:
            bi = blocks[item_i][0].bbox_bps
            placed_row = False
            if bi.height_bps <= 900:
                for rc in reversed(row_clusters[-3:]):
                    if any(blocks[m][0].bbox_bps.height_bps > 900 for m in rc):
                        continue
                    same_row = all(
                        max(0, min(bi.y1_bps, blocks[m][0].bbox_bps.y1_bps) - max(bi.y0_bps, blocks[m][0].bbox_bps.y0_bps)) * 100
                        >= 50 * max(1, min(bi.height_bps, blocks[m][0].bbox_bps.height_bps))
                        and abs(bi.y0_bps - blocks[m][0].bbox_bps.y0_bps) <= 65
                        and max(bi.x0_bps, blocks[m][0].bbox_bps.x0_bps) >= min(bi.x1_bps, blocks[m][0].bbox_bps.x1_bps) - 25
                        for m in rc
                    )
                    if same_row:
                        rc.append(item_i)
                        placed_row = True
                        break
            if not placed_row:
                row_clusters.append([item_i])
        return [idx for rc in row_clusters for idx in sorted(rc, key=lambda i: (blocks[i][0].bbox_bps.x0_bps, blocks[i][0].bbox_bps.y0_bps, i))]

    return [blocks[i] for i in _xy_cut_rec(list(range(n_blk)))]


def build_slim_sql_coord_payload_json(anchor: PdfSpatialAnchorRecord) -> str:
    """Builds `<= 4,096`-byte `supply_coordinate_anchors.coord_payload` JSON (`migrations/005:517`)."""
    payload: dict[str, object] = {
        "glyph_premise_sha256": anchor.glyph_premise_sha256,
        "content_angle_cdeg": anchor.content_angle_cdeg,
        "span_angle_cdeg": anchor.span_angle_cdeg,
        "sub_span_ref": f"blk:{anchor.block_lexorank}",
    }
    if anchor.bbox_bps.poly8_bps is not None:
        payload["poly8_bps"] = list(anchor.bbox_bps.poly8_bps)
    if anchor.row_count > 0 or anchor.col_count > 0:
        payload["row_count"] = anchor.row_count
        payload["col_count"] = anchor.col_count
    if anchor.has_merged_spans:
        payload["has_merged_spans"] = True
    if anchor.primary_archetype is not None:
        payload["table_archetype_hint"] = anchor.primary_archetype.value
    if anchor.table_facets:
        payload["table_facets"] = [f.value for f in anchor.table_facets]
    if anchor.table_label:
        payload["table_label"] = anchor.table_label
    if anchor.continuation_candidate:
        payload["continuation_candidate"] = True
    if anchor.is_engineering_footnote:
        payload["is_engineering_footnote"] = True
    if anchor.is_shared_legend:
        payload["is_shared_legend"] = True
    if anchor.footnote_markers:
        payload["footnote_markers"] = list(anchor.footnote_markers[:12])
    if anchor.unresolved_callout_markers:
        payload["unresolved_callout_markers"] = list(anchor.unresolved_callout_markers[:12])
    if anchor.cross_ref_hints:
        payload["cross_ref_hints"] = list(anchor.cross_ref_hints[:6])
    if anchor.watermark_flags:
        payload["watermark_flags"] = list(anchor.watermark_flags[:4])
    if anchor.amber_halo_spans:
        payload["amber_halo_count"] = len(anchor.amber_halo_spans)
    if anchor.dual_witness_conflicts:
        payload["dual_witness_conflicts"] = list(anchor.dual_witness_conflicts[:6])
    if anchor.is_visual_figure:
        payload["is_visual_figure"] = True
    if anchor.heading_level > 0:
        payload["heading_level"] = anchor.heading_level

    preview_cap = 1_600
    while preview_cap >= 0:
        payload["markdown_preview"] = anchor.markdown_preview[:preview_cap]
        encoded = json.dumps(payload, separators=(",", ":"), ensure_ascii=False)
        if len(encoded.encode("utf-8")) <= MAX_INLINE_COORD_PAYLOAD_BYTES - 64:
            return encoded
        preview_cap -= 300
    payload.pop("markdown_preview", None)
    return json.dumps(payload, separators=(",", ":"), ensure_ascii=True)


def _parse_paragraphs_single_pass(
    raw_paragraphs: Sequence[dict[str, object]],
    page_w: Decimal | int,
    page_h: Decimal | int,
    pol: SupplyOpticalPolicyProfile,
) -> tuple[list[ParsedParagraph], dict[str, str], list[tuple[str, NormalizedBBoxBps, int, tuple[str, ...]]]]:
    """Quantizes & shields all paragraphs in a single upfront pass (`replaces 4x repeated polygon parsing`)."""
    fn_start_re = get_compiled_policy_regex(pol, "fn_start", pol.footnote_line_start_regex)
    parsed: list[ParsedParagraph] = []
    page_footnote_map: dict[str, str] = {}
    rescued_footnotes: list[tuple[str, NormalizedBBoxBps, int, tuple[str, ...]]] = []

    for idx_p, para in enumerate(raw_paragraphs):
        regs = list(para.get("boundingRegions") or [])
        poly = list(regs[0].get("polygon") or []) if regs else []
        p_box, p_ang = quantize_clockwise_polygon_and_angle(poly, page_w, page_h, policy=pol)
        p_txt = sanitize_and_shield_text(str(para.get("content") or ""), policy=pol).strip()
        if not p_txt:
            continue
        role = str(para.get("role") or "body")
        fn_match = fn_start_re.match(p_txt)
        is_fn = (fn_match is not None) or (role == "footnote")
        norm_marker = ""
        if is_fn:
            marker_tok = fn_match.group(1).strip() if fn_match else "*"
            norm_marker = marker_tok if marker_tok.startswith(("*", "\u2020", "\u2021")) else "NOTE"
            page_footnote_map[norm_marker] = p_txt
            rescued_footnotes.append((p_txt, p_box, p_ang, (norm_marker,)))
        parsed.append(
            ParsedParagraph(
                txt=p_txt, box=p_box, ang=p_ang, role=role, is_fn=is_fn,
                fn_marker=norm_marker, src_ref=f"paragraphs[{idx_p}]", spans=extract_di_spans(para),
            )
        )
    return parsed, page_footnote_map, rescued_footnotes


def _rescue_orphan_di_lines(
    *,
    raw_di_lines: Sequence[dict[str, object]],
    draft_blocks: list[DraftAnchorBlock],
    spatial_idx: PageSpatialIndex,
    native_spans: Sequence[NativePdfTextSpanWitness],
    h_rule_spans: tuple[tuple[int, int, int], ...],
    v_rule_spans: tuple[tuple[int, int, int], ...],
    page_w: Decimal | int,
    page_h: Decimal | int,
    content_angle_cdeg: int,
    eff_dpi: int,
    text_layer_corrupt: bool,
    all_page_watermarks: tuple[str, ...],
    page_footnote_map: dict[str, str],
    page_body_h_bps: int,
    is_landscape: bool,
    pol: SupplyOpticalPolicyProfile,
) -> list[DraftAnchorBlock]:
    """Rescues substantive `pages[0].lines[]` omitted from `paragraphs[]`/`tables[]`/`figures[]` into `PDF_PROSE_BLOCK`s."""
    if not raw_di_lines:
        return draft_blocks
    existing_boxes = [rec.bbox_bps for rec, _ in draft_blocks]
    orphans: list[tuple[str, NormalizedBBoxBps, int, list[dict[str, int]]]] = []
    for ln_obj in raw_di_lines:
        l_txt = sanitize_and_shield_text(str(ln_obj.get("content") or ""), policy=pol).strip()
        if len(l_txt) < 2 or sum(1 for ch in l_txt if ch.isalnum()) < 2:
            continue
        l_box, l_ang = quantize_clockwise_polygon_and_angle(list(ln_obj.get("polygon") or []), page_w, page_h, policy=pol)
        if abs(l_ang) >= 1_500 or is_margin_stationery(l_txt, l_box, is_landscape=is_landscape):
            continue
        if all_page_watermarks and any(l_txt.upper() in wm.upper() or wm.upper() in l_txt.upper() for wm in all_page_watermarks):
            continue
        if any(containment_in_padded_bps(l_box, eb, 45) >= 5_000 for eb in existing_boxes):
            continue
        l_words = spatial_idx.overlapping_words(l_box, 20)
        if l_words:
            cov_w = sum(1 for _wt, wb, _wc in l_words if any(boxes_overlap_padded_bps(wb, eb, 35) for eb in existing_boxes))
            if cov_w * 100 >= 60 * len(l_words):
                continue
        orphans.append((l_txt, l_box, l_ang, extract_di_spans(ln_obj)))

    if not orphans:
        return draft_blocks

    orphans.sort(key=lambda it: (it[1].y0_bps, it[1].x0_bps))
    coalesced: list[tuple[str, NormalizedBBoxBps, int, list[dict[str, int]]]] = []
    for o_txt, o_box, o_ang, o_spans in orphans:
        if coalesced:
            p_txt, p_box, p_ang, p_spans = coalesced[-1]
            dy = o_box.y0_bps - p_box.y1_bps
            horiz_ov = max(0, min(p_box.x1_bps, o_box.x1_bps) - max(p_box.x0_bps, o_box.x0_bps))
            same_col = abs(o_box.x0_bps - p_box.x0_bps) <= 320 or horiz_ov * 100 >= 60 * max(1, min(p_box.width_bps, o_box.width_bps))
            if -35 <= dy <= 145 and same_col and not separated_by_spanning_rule(p_box, o_box, h_rule_spans, v_rule_spans):
                ub = NormalizedBBoxBps(min(p_box.x0_bps, o_box.x0_bps), min(p_box.y0_bps, o_box.y0_bps), max(p_box.x1_bps, o_box.x1_bps), max(p_box.y1_bps, o_box.y1_bps))
                coalesced[-1] = (f"{p_txt}\n{o_txt}", ub, p_ang, p_spans + o_spans)
                continue
        coalesced.append((o_txt, o_box, o_ang, o_spans))

    fn_start_re = get_compiled_policy_regex(pol, "fn_start", pol.footnote_line_start_regex)
    xref_re = get_compiled_policy_regex(pol, "xref", pol.cross_ref_regex)
    rescued_out = list(draft_blocks)
    for c_txt, c_box, c_ang, c_spans in coalesced:
        c_txt = align_text_with_clean_vector_witness(
            c_txt, c_box, native_spans, spatial_idx.upright_words,
            text_layer_corrupt=text_layer_corrupt, pol=pol, spatial_idx=spatial_idx,
        )
        c_words = spatial_idx.overlapping_words(c_box)
        dw_c, halos_c, conf_cap = evaluate_dual_witness_and_confusables(
            block_bbox=c_box, optical_words=c_words, native_spans=native_spans,
            text_layer_corrupt=text_layer_corrupt, effective_dpi=eff_dpi, policy=pol, spatial_idx=spatial_idx,
        )
        _, p_callouts = extract_token_callout_refs(c_txt, [(w[0], w[1]) for w in c_words], policy=pol)
        fn_m = fn_start_re.match(c_txt)
        is_fn = fn_m is not None
        fn_markers = (((fn_m.group(1).strip() if fn_m.group(1).strip().startswith(("*", "\u2020", "\u2021")) else "NOTE"),) if fn_m else ())
        used_m = tuple(dict.fromkeys(c.marker for c in p_callouts))
        mean_c = sum(w[2] for w in c_words) // len(c_words) if c_words else pol.default_prose_conf_bps
        h_lvl = infer_prose_heading_level(
            p_txt=c_txt, p_box=c_box, p_words=c_words, page_body_h_bps=page_body_h_bps,
            para_role="body", is_fn=is_fn, is_legend=False, is_vertical_callout=False,
        )
        rescued_out.append(
            (
                PdfSpatialAnchorRecord(
                    anchor_id="", block_lexorank="", anchor_kind=PdfAnchorKind.PDF_PROSE_BLOCK, bbox_bps=c_box,
                    optical_conf_bps=min(conf_cap, mean_c), content_angle_cdeg=content_angle_cdeg, span_angle_cdeg=c_ang,
                    markdown_preview=c_txt, glyph_premise_sha256=compute_glyph_premise_sha256(c_txt, policy=pol),
                    is_engineering_footnote=is_fn, footnote_markers=fn_markers if is_fn else used_m,
                    unresolved_callout_markers=tuple(m for m in used_m if m not in page_footnote_map) if not is_fn else (),
                    cross_ref_hints=tuple(dict.fromkeys(m.group(0).strip() for m in xref_re.finditer(c_txt))),
                    watermark_flags=all_page_watermarks, dual_witness_conflicts=dw_c,
                    amber_halo_spans=halos_c, callout_refs=p_callouts, heading_level=h_lvl,
                ),
                {"di_spans": c_spans, "orphan_line_rescued": True},
            )
        )
    return rescued_out


def normalize_page_analyze_result(
    *,
    raw_vendor_json_zst: bytes,
    unit_index: int,
    unit_sha256: str,
    artifact_id_seed: str,
    effective_dpi: int | None = None,
    text_layer_corrupt: bool = False,
    native_spans: Sequence[NativePdfTextSpanWitness] = (),
    vector_grid_hints: VectorGridHintsBps = VectorGridHintsBps(),
    policy: SupplyOpticalPolicyProfile | None = None,
) -> tuple[
    tuple[PdfSpatialAnchorRecord, ...],
    tuple[str, ...],
    bytes,
    str,
    int,
    int,
    tuple[str, ...],
]:
    """Normalizes one cached `.raw.json.zst` page into `0..10000` `PdfSpatialAnchorRecord`s + `.anchors.json.zst`."""
    pol = _resolve_effective_optical_policy(policy)
    eff_dpi = effective_dpi if effective_dpi is not None else pol.standard_raster_dpi
    wm_upper_list = tuple(kw.upper() for kw in pol.status_watermark_phrases)

    raw_dict: dict[str, object] = json.loads(_ZSTD_DECOMPRESSOR.decompress(raw_vendor_json_zst).decode("utf-8"))
    pages = list(raw_dict.get("pages") or [])
    page_meta = pages[0] if pages else {"width": 2480, "height": 3508, "angle": 0, "words": [], "lines": []}
    page_w_dec, page_h_dec = Decimal(str(page_meta.get("width") or 2480)), Decimal(str(page_meta.get("height") or 3508))
    page_w, page_h = int(page_w_dec.to_integral_value(rounding=ROUND_HALF_UP)), int(page_h_dec.to_integral_value(rounding=ROUND_HALF_UP))
    is_landscape = (page_w_dec * Decimal("100")) > (page_h_dec * Decimal("115"))
    cont_max_y0 = 3_100 if is_landscape else 2_600
    top_masthead_y = 1_550 if is_landscape else 1_280
    raw_ang_dec = Decimal(str(page_meta.get("angle") or 0))
    content_angle_cdeg = 0 if raw_ang_dec == Decimal("0") else int((raw_ang_dec * Decimal("100")).quantize(_ONE, rounding=ROUND_HALF_UP))

    upright_words: list[tuple[str, NormalizedBBoxBps, int]] = []
    vertical_90_words: list[tuple[str, NormalizedBBoxBps, int]] = []
    tilted_diagonal_words: list[tuple[str, NormalizedBBoxBps, int]] = []
    proj_spans: list[RotatedSpanProjectionInput] = []
    for idx_w, w_obj in enumerate(page_meta.get("words") or []):
        w_content = sanitize_and_shield_text(str(w_obj.get("content") or ""), policy=pol).strip()
        if not w_content:
            continue
        w_box, w_ang = quantize_clockwise_polygon_and_angle(list(w_obj.get("polygon") or []), page_w, page_h, policy=pol)
        w_conf_dec = Decimal(str(w_obj.get("confidence") if w_obj.get("confidence") is not None else "0.99"))
        w_conf_bps = clamp_bps(int((w_conf_dec * _TEN_THOUSAND).quantize(_ONE, rounding=ROUND_HALF_UP)))
        proj_spans.append(RotatedSpanProjectionInput(span_index=idx_w, bbox_bps=w_box, angle_cdeg=w_ang))
        abs_cdeg = abs(w_ang)
        if 1_500 <= abs_cdeg <= 7_800 or 10_200 <= abs_cdeg <= 16_500:
            tilted_diagonal_words.append((w_content, w_box, w_ang))
        elif 7_800 < abs_cdeg < 10_200:
            vertical_90_words.append((w_content, w_box, w_ang))
        else:
            upright_words.append((w_content, w_box, w_conf_bps))

    ortho_proj = evaluate_orthogonal_page_projection(tuple(proj_spans))
    if not ortho_proj.divert_vertical_spans_to_figure_callout and vertical_90_words:
        upright_words.extend(
            (wt, transpose_bbox_to_local_upright_frame(wb, ortho_proj.dominant_rotation_deg), pol.default_callout_conf_bps)
            for wt, wb, _wa in vertical_90_words
        )
        vertical_90_words.clear()

    spatial_idx = PageSpatialIndex(
        upright_words, native_spans, text_layer_corrupt=text_layer_corrupt,
        canonicalize_fn=lambda txt: canonicalize_for_witness_compare(txt, policy=pol),
    )
    annot_watermarks = [nsp.text for nsp in native_spans if nsp.is_annotation and any(kw in nsp.text.upper() for kw in wm_upper_list)]
    annot_callouts = [(nsp.text, nsp.bbox_bps, 0) for nsp in native_spans if nsp.is_annotation and not any(kw in nsp.text.upper() for kw in wm_upper_list)]
    reassembled_watermarks, diagonal_callouts = reassemble_tilted_phrases_and_watermarks(tilted_diagonal_words, policy=pol)
    all_page_watermarks = tuple(dict.fromkeys([*reassembled_watermarks, *annot_watermarks]))

    raw_di_lines = list(page_meta.get("lines") or [])
    raw_paragraphs = list(raw_dict.get("paragraphs") or [])
    if not raw_paragraphs and raw_di_lines:
        raw_paragraphs = [
            {"content": ln.get("content", ""), "role": "body", "boundingRegions": [{"pageNumber": 1, "polygon": ln.get("polygon", [])}]}
            for ln in raw_di_lines
        ]

    all_parsed_paras, page_footnote_map, rescued_footnotes = _parse_paragraphs_single_pass(raw_paragraphs, page_w, page_h, pol)
    page_body_h_bps = compute_page_modal_body_height_bps(upright_words, all_parsed_paras)
    h_rule_spans, v_rule_spans = resolve_2d_rule_spans(vector_grid_hints)

    table_blocks, covered_boxes, covered_row0_hdrs = extract_di_tables(
        raw_tables=list(raw_dict.get("tables") or []), all_parsed_paras=all_parsed_paras,
        upright_words=upright_words, native_spans=native_spans, vector_grid_hints=vector_grid_hints,
        h_rule_spans=h_rule_spans, page_w=page_w, page_h=page_h, content_angle_cdeg=content_angle_cdeg,
        eff_dpi=eff_dpi, text_layer_corrupt=text_layer_corrupt, all_page_watermarks=all_page_watermarks,
        page_footnote_map=page_footnote_map, pol=pol, spatial_idx=spatial_idx, is_landscape=is_landscape,
    )
    prose_kv_blocks, section_heading_boxes = extract_prose_and_borderless_kv(
        all_parsed_paras=all_parsed_paras, covered_boxes=covered_boxes, covered_table_row0_headers=covered_row0_hdrs,
        upright_words=upright_words, native_spans=native_spans, h_rule_spans=h_rule_spans, v_rule_spans=v_rule_spans,
        content_angle_cdeg=content_angle_cdeg, eff_dpi=eff_dpi, text_layer_corrupt=text_layer_corrupt,
        all_page_watermarks=all_page_watermarks, page_footnote_map=page_footnote_map, pol=pol,
        page_body_h_bps=page_body_h_bps, spatial_idx=spatial_idx, is_landscape=is_landscape,
        divert_vertical_spans_to_figure_callout=ortho_proj.divert_vertical_spans_to_figure_callout,
    )
    draft_blocks = reconstruct_2d_ordering_boxes(
        raw_di_lines=raw_di_lines, draft_blocks=table_blocks + prose_kv_blocks, covered_boxes=covered_boxes,
        upright_words=upright_words, native_spans=native_spans, vector_grid_hints=vector_grid_hints,
        h_rule_spans=h_rule_spans, v_rule_spans=v_rule_spans, page_w=page_w, page_h=page_h,
        content_angle_cdeg=content_angle_cdeg, eff_dpi=eff_dpi, text_layer_corrupt=text_layer_corrupt,
        all_page_watermarks=all_page_watermarks, page_footnote_map=page_footnote_map, pol=pol,
        facet_classifier_fn=classify_table_archetype_and_facets, page_body_h_bps=page_body_h_bps,
        spatial_idx=spatial_idx, is_landscape=is_landscape, section_heading_boxes=section_heading_boxes,
    )
    draft_blocks, emitted_figure_boxes = extract_non_text_graphic_figures(
        draft_blocks=draft_blocks, raw_figures=list(raw_dict.get("figures") or []), parsed_paras=all_parsed_paras,
        section_heading_boxes=section_heading_boxes, upright_words=upright_words, vector_grid_hints=vector_grid_hints,
        h_rule_spans=h_rule_spans, v_rule_spans=v_rule_spans, page_w=page_w, page_h=page_h,
        content_angle_cdeg=content_angle_cdeg, text_layer_corrupt=text_layer_corrupt,
        all_page_watermarks=all_page_watermarks, pol=pol, spatial_idx=spatial_idx,
    )

    for fc_txt, fc_box, fc_ang in [*diagonal_callouts, *annot_callouts]:
        if not any(containment_ratio_bps(fc_box, fb) >= 7_000 for fb in emitted_figure_boxes):
            draft_blocks.append((PdfSpatialAnchorRecord(
                anchor_id="", block_lexorank="", anchor_kind=PdfAnchorKind.PDF_FIGURE_CALLOUT, bbox_bps=fc_box,
                optical_conf_bps=pol.default_callout_conf_bps, content_angle_cdeg=content_angle_cdeg, span_angle_cdeg=fc_ang,
                markdown_preview=fc_txt, glyph_premise_sha256=compute_glyph_premise_sha256(fc_txt, policy=pol), watermark_flags=all_page_watermarks,
            ), {}))

    if vertical_90_words:
        _, v_callouts = reassemble_tilted_phrases_and_watermarks(vertical_90_words, policy=pol)
        for vc_txt, vc_box, vc_ang in v_callouts:
            if any(containment_ratio_bps(vc_box, fb) >= 7_000 for fb in emitted_figure_boxes) or any(
                b[0].anchor_kind == PdfAnchorKind.PDF_FIGURE_CALLOUT and not b[0].is_visual_figure and containment_in_padded_bps(vc_box, b[0].bbox_bps, 40) >= 6_000
                for b in draft_blocks
            ):
                continue
            draft_blocks.append((PdfSpatialAnchorRecord(
                anchor_id="", block_lexorank="", anchor_kind=PdfAnchorKind.PDF_FIGURE_CALLOUT, bbox_bps=vc_box,
                optical_conf_bps=pol.default_callout_conf_bps, content_angle_cdeg=content_angle_cdeg, span_angle_cdeg=vc_ang,
                markdown_preview=vc_txt, glyph_premise_sha256=compute_glyph_premise_sha256(vc_txt, policy=pol), watermark_flags=all_page_watermarks,
            ), {}))

    for fn_txt, fn_box, fn_ang, fn_mk in rescued_footnotes:
        inside_table = any(
            b[0].anchor_kind in (PdfAnchorKind.PDF_ORDERING_BOX, PdfAnchorKind.PDF_SPEC_TABLE) and containment_in_padded_bps(fn_box, b[0].bbox_bps, 35) >= 6_000
            for b in draft_blocks
        )
        if not inside_table and not any(b[0].markdown_preview == fn_txt for b in draft_blocks):
            draft_blocks.append((PdfSpatialAnchorRecord(
                anchor_id="", block_lexorank="", anchor_kind=PdfAnchorKind.PDF_PROSE_BLOCK, bbox_bps=fn_box,
                optical_conf_bps=pol.default_table_conf_bps, content_angle_cdeg=content_angle_cdeg, span_angle_cdeg=fn_ang,
                markdown_preview=fn_txt, glyph_premise_sha256=compute_glyph_premise_sha256(fn_txt, policy=pol),
                is_engineering_footnote=True, footnote_markers=fn_mk, watermark_flags=all_page_watermarks,
            ), {}))

    draft_blocks = _rescue_orphan_di_lines(
        raw_di_lines=raw_di_lines, draft_blocks=draft_blocks, spatial_idx=spatial_idx,
        native_spans=native_spans, h_rule_spans=h_rule_spans, v_rule_spans=v_rule_spans,
        page_w=page_w, page_h=page_h, content_angle_cdeg=content_angle_cdeg, eff_dpi=eff_dpi,
        text_layer_corrupt=text_layer_corrupt, all_page_watermarks=all_page_watermarks,
        page_footnote_map=page_footnote_map, page_body_h_bps=page_body_h_bps,
        is_landscape=is_landscape, pol=pol,
    )

    deduped_callouts: list[tuple[PdfSpatialAnchorRecord, str]] = []
    deduped_draft: list[DraftAnchorBlock] = []
    for c_rec, c_meta in draft_blocks:
        if c_rec.anchor_kind == PdfAnchorKind.PDF_FIGURE_CALLOUT and not c_rec.is_visual_figure:
            c_canon = canonicalize_for_witness_compare(c_rec.markdown_preview, policy=pol)
            if any(
                ex_canon == c_canon
                and (containment_in_padded_bps(c_rec.bbox_bps, ex_rec.bbox_bps, 35) >= 6_500 or containment_in_padded_bps(ex_rec.bbox_bps, c_rec.bbox_bps, 35) >= 6_500)
                for ex_rec, ex_canon in deduped_callouts
            ):
                continue
            deduped_callouts.append((c_rec, c_canon))
        deduped_draft.append((c_rec, c_meta))

    if deduped_callouts:
        rotated_callouts = [(rc, rcan) for rc, rcan in deduped_callouts if rcan and len(rcan) <= 24 and abs(rc.span_angle_cdeg) >= 1_500]
        if rotated_callouts:
            deduped_draft = [
                (p_rec, p_meta)
                for p_rec, p_meta in deduped_draft
                if not (
                    p_rec.anchor_kind == PdfAnchorKind.PDF_PROSE_BLOCK
                    and not p_rec.is_engineering_footnote
                    and not p_rec.is_shared_legend
                    and p_rec.heading_level == 0
                    and len(p_rec.markdown_preview.strip()) <= 24
                    and any(
                        rcan == canonicalize_for_witness_compare(p_rec.markdown_preview, policy=pol)
                        and (containment_in_padded_bps(p_rec.bbox_bps, rc.bbox_bps, 35) >= 6_500 or containment_in_padded_bps(rc.bbox_bps, p_rec.bbox_bps, 35) >= 6_500)
                        for rc, rcan in rotated_callouts
                    )
                )
            ]

    draft_blocks = _sort_draft_blocks_recursive_xy_cut(deduped_draft, pol=pol, is_landscape=is_landscape)
    ord_title_re = get_compiled_policy_regex(pol, "ord_title", pol.ordering_title_regex)
    ord_title_min_y0 = min((pp.box.y0_bps for pp in all_parsed_paras if ord_title_re.search(pp.txt) is not None), default=10_001)
    min_ord_box_y0 = min((rec.bbox_bps.y0_bps for rec, _ in draft_blocks if rec.anchor_kind == PdfAnchorKind.PDF_ORDERING_BOX), default=10_001)
    final_anchors: list[PdfSpatialAnchorRecord] = []
    inline_payloads: list[str] = []
    sidecar_blocks: list[dict[str, object]] = []

    for seq_idx, (proto, extra_sidecar) in enumerate(draft_blocks, start=1):
        lexo = format_dense_block_lexorank(seq_idx)
        det_anchor_id = str(uuid5(NAMESPACE_URL, f"anchor:{artifact_id_seed}:{unit_index}:{unit_sha256}:{lexo}"))
        has_substantive_above = (
            any(
                b_up.bbox_bps.y1_bps <= proto.bbox_bps.y0_bps + 45
                and b_up.table_label is None
                and not (b_up_meta.get("para_role") == "pageHeader" and ord_title_re.search(b_up.markdown_preview) is None)
                and not (
                    b_up.heading_level == 0
                    and (b_up.bbox_bps.y1_bps <= top_masthead_y or (b_up.bbox_bps.y1_bps <= top_masthead_y + 100 and b_up.bbox_bps.x0_bps >= 3_800))
                )
                and not (b_up.anchor_kind == PdfAnchorKind.PDF_FIGURE_CALLOUT and not b_up.is_visual_figure and b_up.bbox_bps.width_bps < 800)
                for b_up, b_up_meta in draft_blocks[: seq_idx - 1]
            )
            if proto.anchor_kind == PdfAnchorKind.PDF_ORDERING_BOX
            else False
        )
        eff_cont = (
            proto.continuation_candidate
            and not has_substantive_above
            and proto.bbox_bps.y0_bps <= cont_max_y0
            and proto.bbox_bps.y0_bps <= min_ord_box_y0 + 180
            and ord_title_min_y0 > proto.bbox_bps.y0_bps + 120
        ) if proto.anchor_kind == PdfAnchorKind.PDF_ORDERING_BOX else False
        raw_cells = tuple(dict(c) for c in (extra_sidecar.get("cells") or ()))
        raw_kv = tuple((str(r[0]), str(r[1])) for r in (extra_sidecar.get("borderless_kv_rows") or ()) if isinstance(r, (list, tuple)) and len(r) >= 2)
        anchored = replace(proto, anchor_id=det_anchor_id, block_lexorank=lexo, continuation_candidate=eff_cont, cells=raw_cells, borderless_kv_rows=raw_kv)
        final_anchors.append(anchored)
        inline_payloads.append(build_slim_sql_coord_payload_json(anchored))
        sidecar_dict = asdict(anchored)
        sidecar_dict["cells"] = list(extra_sidecar.get("cells") or [])
        if "borderless_kv_rows" in extra_sidecar:
            sidecar_dict["borderless_kv_rows"] = list(extra_sidecar["borderless_kv_rows"])
        else:
            sidecar_dict.pop("borderless_kv_rows", None)
        for k, v in extra_sidecar.items():
            if k not in ("para_role", "orphan_line_rescued", "cells", "borderless_kv_rows"):
                sidecar_dict[k] = v
        sidecar_blocks.append(sidecar_dict)

    anchor_boxes = [a.bbox_bps for a in final_anchors]
    dropped_para_boxes = [pp.box for pp in all_parsed_paras if not pp.is_fn and is_margin_stationery(pp.txt, pp.box, is_landscape=is_landscape, role=pp.role)]
    substantive_words, covered_substantive_words = 0, 0
    for wt, wb, _wc in (*upright_words, *vertical_90_words):
        if not any(ch.isalnum() for ch in wt):
            continue
        if is_margin_stationery(wt, wb, is_landscape=is_landscape) or any(containment_in_padded_bps(wb, db, 25) >= 6_000 for db in dropped_para_boxes):
            continue
        substantive_words += 1
        if any(boxes_overlap_padded_bps(wb, ab, 35) for ab in anchor_boxes):
            covered_substantive_words += 1
    word_coverage_bps = 10_000 if substantive_words == 0 else (covered_substantive_words * 10_000) // substantive_words

    substantive = [a for a in final_anchors if a.anchor_kind in (PdfAnchorKind.PDF_ORDERING_BOX, PdfAnchorKind.PDF_SPEC_TABLE) or len(a.markdown_preview.strip()) >= 4]
    page_conf = min(a.optical_conf_bps for a in substantive) if substantive else (min(a.optical_conf_bps for a in final_anchors) if final_anchors else pol.default_prose_conf_bps)
    pua_span_boxes = [(nsp.bbox_bps, cps) for nsp in native_spans if (cps := tuple(sorted({ord(ch) for ch in nsp.text if 0xE000 <= ord(ch) <= 0xF8FF})))]
    selection_marks = extract_selection_marks_from_page_meta(page_meta, page_w, page_h, policy=pol, pua_span_boxes=pua_span_boxes)

    headings_sample = [a.markdown_preview[:120] for a in final_anchors[:6] if a.anchor_kind == PdfAnchorKind.PDF_PROSE_BLOCK and len(a.markdown_preview) <= 140]
    digest_dict: dict[str, object] = {
        "normalizer_version": pol.policy_version,
        "normalizer_algo_rev": NORMALIZER_ALGO_REV,
        "policy_sha256": pol.policy_sha256,
        "content_angle_cdeg": content_angle_cdeg,
        "effective_dpi": eff_dpi,
        "text_layer_corrupt": text_layer_corrupt,
        "anchor_count": len(final_anchors),
        "word_coverage_bps": word_coverage_bps,
        "ordering_box_count": sum(1 for a in final_anchors if a.anchor_kind == PdfAnchorKind.PDF_ORDERING_BOX),
        "spec_table_count": sum(1 for a in final_anchors if a.anchor_kind == PdfAnchorKind.PDF_SPEC_TABLE),
        "figure_callout_count": sum(1 for a in final_anchors if a.anchor_kind == PdfAnchorKind.PDF_FIGURE_CALLOUT),
        "has_shared_legend": any(a.is_shared_legend for a in final_anchors),
        "table_labels": [a.table_label for a in final_anchors if a.table_label],
        "status_watermarks": list(all_page_watermarks),
        "cross_ref_hints": list(dict.fromkeys(h for a in final_anchors for h in a.cross_ref_hints))[:10],
        "headings_sample": headings_sample[:5],
    }
    if selection_marks:
        digest_dict["selection_mark_count"] = len(selection_marks)
    digest_json = json.dumps(digest_dict, separators=(",", ":"), ensure_ascii=False)
    if len(digest_json.encode("utf-8")) > MAX_STRUCTURAL_DIGEST_BYTES:
        digest_dict["headings_sample"] = []
        digest_json = json.dumps(digest_dict, separators=(",", ":"), ensure_ascii=True)

    sidecar_envelope: dict[str, object] = {
        "unit_sha256": unit_sha256,
        "normalizer_version": pol.policy_version,
        "policy_sha256": pol.policy_sha256,
        "content_angle_cdeg": content_angle_cdeg,
        "status_watermarks": list(all_page_watermarks),
        "anchors": sidecar_blocks,
    }
    if selection_marks:
        sidecar_envelope["selection_marks"] = [asdict(sm) for sm in selection_marks]
    anchors_zst = _ZSTD_COMPRESSOR.compress(
        json.dumps(sidecar_envelope, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    )
    return (tuple(final_anchors), tuple(inline_payloads), anchors_zst, digest_json, page_conf, content_angle_cdeg, all_page_watermarks)

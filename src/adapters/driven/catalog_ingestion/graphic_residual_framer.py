"""Universal `100x100` Non-Text Graphic Occupancy Residual & Non-Intruding Visual Panel Framer (`Q-S1P-08` / `Q-SS-14`).

Coordinates (`RULE-03`):
- [Row 2: System of Intelligence x Col 1/4: Pure Deterministic Adapter ACL]
- Is It a Sidecar?: NO (`0` sidecar containers; `O(1)` `100x100` grid residual `(Graphic Ink \\ Non-Figure Text)`
  with pre-filtered T-junction rule walls and strict non-intrusion into prose/tables/ordering chutes).
"""

from __future__ import annotations

from typing import Any, Sequence

from src.adapters.driven.catalog_ingestion.bps_text_and_witness import (
    BULLET_PREFIXES,
    DraftAnchorBlock,
    PageSpatialIndex,
    ParsedParagraph,
    box_iou_bps,
    boxes_overlap_padded_bps,
    compute_glyph_premise_sha256,
    containment_in_padded_bps,
    containment_ratio_bps,
    extract_di_spans,
    quantize_clockwise_polygon_and_angle,
    sanitize_and_shield_text,
    separated_by_spanning_rule,
)
from src.core.contexts.catalog_stewardship.ingestion.spatial_anchors import (
    PdfAnchorKind,
    PdfSpatialAnchorRecord,
)
from src.core.shared_kernel.spatial import (
    BPS_MAX,
    NormalizedBBoxBps,
)
from src.core.contexts.catalog_stewardship.ingestion.optical_metrology_policy import SupplyOpticalPolicyProfile
from src.core.ports.driven.pdf_sandbox_ports import VectorGridHintsBps


def extract_non_text_graphic_figures(
    *,
    draft_blocks: list[DraftAnchorBlock],
    raw_figures: Sequence[Any],
    parsed_paras: Sequence[ParsedParagraph],
    section_heading_boxes: list[NormalizedBBoxBps],
    upright_words: Sequence[tuple[str, NormalizedBBoxBps, int]],
    vector_grid_hints: VectorGridHintsBps,
    h_rule_spans: tuple[tuple[int, int, int], ...],
    v_rule_spans: tuple[tuple[int, int, int], ...],
    page_w: float | int,
    page_h: float | int,
    content_angle_cdeg: int,
    text_layer_corrupt: bool,
    all_page_watermarks: tuple[str, ...],
    pol: SupplyOpticalPolicyProfile,
    spatial_idx: PageSpatialIndex | None = None,
) -> tuple[list[DraftAnchorBlock], list[NormalizedBBoxBps]]:
    """Computes `100x100` non-text graphic residual, frames non-intruding panels, & suppresses inner callout slivers."""
    occ_grid: list[list[int]] = [[0] * 100 for _ in range(100)]
    wall_v_rules = tuple((vx, vy0, vy1) for vx, vy0, vy1 in v_rule_spans if (vy1 - vy0) >= 900)
    wall_h_rules = tuple((hy, hx0, hx1) for hy, hx0, hx1 in h_rule_spans if (hx1 - hx0) >= 1_000)

    def _paint_occ(box: NormalizedBBoxBps, bits: int) -> None:
        if box.width_bps <= 0 or box.height_bps <= 0:
            return
        for gy in range(max(0, min(99, box.y0_bps // 100)), max(0, min(99, max(box.y0_bps, box.y1_bps - 1) // 100)) + 1):
            row_g = occ_grid[gy]
            for gx in range(max(0, min(99, box.x0_bps // 100)), max(0, min(99, max(box.x0_bps, box.x1_bps - 1) // 100)) + 1):
                row_g[gx] |= bits

    def _clear_occ(box: NormalizedBBoxBps) -> None:
        if box.width_bps <= 0 or box.height_bps <= 0:
            return
        for gy in range(max(0, min(99, box.y0_bps // 100)), max(0, min(99, max(box.y0_bps, box.y1_bps - 1) // 100)) + 1):
            row_g = occ_grid[gy]
            for gx in range(max(0, min(99, box.x0_bps // 100)), max(0, min(99, max(box.x0_bps, box.x1_bps - 1) // 100)) + 1):
                row_g[gx] = 0

    def _count_occ(box: NormalizedBBoxBps, bit_mask: int) -> int:
        if box.width_bps <= 0 or box.height_bps <= 0:
            return 0
        gy0 = 0 if box.y0_bps <= 0 else (99 if box.y0_bps >= 9_900 else box.y0_bps // 100)
        gy1_raw = (box.y1_bps - 1) if box.y1_bps > box.y0_bps else box.y0_bps
        gy1 = 0 if gy1_raw <= 0 else (99 if gy1_raw >= 9_900 else gy1_raw // 100)
        gx0 = 0 if box.x0_bps <= 0 else (99 if box.x0_bps >= 9_900 else box.x0_bps // 100)
        gx1_raw = (box.x1_bps - 1) if box.x1_bps > box.x0_bps else box.x0_bps
        gx1 = 0 if gx1_raw <= 0 else (99 if gx1_raw >= 9_900 else gx1_raw // 100)
        cnt = 0
        gx_end = gx1 + 1
        for row_g in occ_grid[gy0 : gy1 + 1]:
            for v in row_g[gx0:gx_end]:
                if v & bit_mask:
                    cnt += 1
        return cnt

    if vector_grid_hints.graphic_ink_runs:
        for gy_r, gx0_r, gx1_r, bits_r in vector_grid_hints.graphic_ink_runs:
            if 0 <= gy_r < 100:
                row_g = occ_grid[gy_r]
                for gx_c in range(max(0, min(99, gx0_r)), max(0, min(99, gx1_r)) + 1):
                    row_g[gx_c] |= bits_r
    else:
        for img_b in vector_grid_hints.image_rects_bps:
            _paint_occ(img_b, 1)
        for cad_b in vector_grid_hints.cad_drawing_rects_bps:
            _paint_occ(cad_b, 6)

    one_bps_primitives: list[NormalizedBBoxBps] = [
        b
        for b in (*vector_grid_hints.image_rects_bps, *vector_grid_hints.cad_drawing_rects_bps)
        if b.width_bps >= 380
        and b.height_bps >= 300
        and not (b.width_bps >= 8_800 and b.height_bps >= 8_800)
        and not (b.y1_bps <= 1_180 and b.width_bps <= 3_200)
        and not (b.y0_bps >= 9_150 and b.height_bps <= 900)
    ]

    di_figure_entries: list[tuple[NormalizedBBoxBps, int, str, str, list[dict[str, int]]]] = []
    for f_idx_raw, fig_obj in enumerate(raw_figures):
        if not isinstance(fig_obj, dict):
            continue
        f_regs = list(fig_obj.get("boundingRegions") or [])
        f_poly = list(f_regs[0].get("polygon") or []) if f_regs else []
        if len(f_poly) < 8:
            continue
        f_box, f_ang = quantize_clockwise_polygon_and_angle(f_poly, page_w, page_h, policy=pol)
        w_f, h_f = f_box.width_bps, f_box.height_bps
        if (w_f < 380 or h_f < 300) or (w_f >= 8_800 and h_f >= 8_800) or (f_box.y1_bps <= 1_180 and w_f <= 3_200) or (f_box.y0_bps >= 9_150 and h_f <= 900):
            continue
        cap_raw = str(fig_obj["caption"].get("content") or "") if isinstance(fig_obj.get("caption"), dict) else ""
        di_figure_entries.append((f_box, f_ang, cap_raw, f"figures[{f_idx_raw}]", extract_di_spans(fig_obj)))
        if _count_occ(f_box, 7) < 4:
            _paint_occ(f_box, 8)
            one_bps_primitives.append(f_box)
        else:
            for gy_f in range(max(0, min(99, f_box.y0_bps // 100)), max(0, min(99, max(f_box.y0_bps, f_box.y1_bps - 1) // 100)) + 1):
                row_f = occ_grid[gy_f]
                for gx_f in range(max(0, min(99, f_box.x0_bps // 100)), max(0, min(99, max(f_box.x0_bps, f_box.x1_bps - 1) // 100)) + 1):
                    if row_f[gx_f] != 0:
                        row_f[gx_f] |= 8

    protected_non_figure_boxes: list[NormalizedBBoxBps] = []
    graphic_table_cells: list[tuple[NormalizedBBoxBps, str]] = []

    def _erase_heading_and_banner(hbox: NormalizedBBoxBps) -> None:
        protected_non_figure_boxes.append(hbox)
        _clear_occ(hbox)
        for b_strip in vector_grid_hints.banner_rects_bps:
            if b_strip.height_bps <= 620 and containment_in_padded_bps(hbox, b_strip, 40) >= 6_000:
                protected_non_figure_boxes.append(b_strip)
                _clear_occ(b_strip)

    for hb in section_heading_boxes:
        if hb.width_bps >= 250 and hb.height_bps >= 60:
            _erase_heading_and_banner(hb)

    for proto_b, sc_b in draft_blocks:
        if proto_b.anchor_kind == PdfAnchorKind.PDF_PROSE_BLOCK:
            txt_p = proto_b.markdown_preview.strip()
            is_bullet = txt_p.startswith(BULLET_PREFIXES)
            is_narrative = len(txt_p) >= 44 and len(txt_p.split()) >= 5
            is_caps_hdr = (
                "\n" not in txt_p
                and 5 <= len(txt_p) <= 52
                and any(ch.isalpha() for ch in txt_p)
                and txt_p == txt_p.upper()
                and proto_b.bbox_bps.width_bps >= 900
                and proto_b.bbox_bps.height_bps <= 320
            )
            is_banner_hdr = (
                "\n" not in txt_p
                and 4 <= len(txt_p) <= 48
                and len(txt_p.split()) <= 5
                and proto_b.bbox_bps.height_bps <= 340
                and any(b_strip.height_bps <= 620 and containment_in_padded_bps(proto_b.bbox_bps, b_strip, 40) >= 6_500 for b_strip in vector_grid_hints.banner_rects_bps)
            )
            if (is_caps_hdr or is_banner_hdr) and proto_b.bbox_bps not in section_heading_boxes:
                section_heading_boxes.append(proto_b.bbox_bps)
                _erase_heading_and_banner(proto_b.bbox_bps)
            elif proto_b.is_engineering_footnote or proto_b.is_shared_legend or is_bullet or is_narrative:
                protected_non_figure_boxes.append(proto_b.bbox_bps)
                _clear_occ(proto_b.bbox_bps)
            elif (
                text_layer_corrupt
                and "\n" not in txt_p
                and len(txt_p.split()) <= 4
                and proto_b.bbox_bps.height_bps <= 260
                and _count_occ(proto_b.bbox_bps, 9) == 0
                and _count_occ(proto_b.bbox_bps, 4) <= 1
            ):
                _clear_occ(proto_b.bbox_bps)
        elif proto_b.anchor_kind in (PdfAnchorKind.PDF_SPEC_TABLE, PdfAnchorKind.PDF_ORDERING_BOX):
            if sc_b.get("ordering_layout_kind") == "DROP_CHUTE_LEADER_TREE":
                protected_non_figure_boxes.append(proto_b.bbox_bps)
                _clear_occ(proto_b.bbox_bps.pad_bbox_bps(150))
                continue
            if "borderless_kv_rows" in sc_b:
                protected_non_figure_boxes.append(proto_b.bbox_bps)
                _clear_occ(proto_b.bbox_bps)
                continue
            cells_list = sc_b.get("cells") or []
            root_cells = [c for c in cells_list if isinstance(c, dict) and c.get("spanned_from") is None]
            if not root_cells:
                protected_non_figure_boxes.append(proto_b.bbox_bps)
                _clear_occ(proto_b.bbox_bps)
                continue

            table_graphic_cells = 0
            text_cell_boxes: list[NormalizedBBoxBps] = []
            for cell_d in root_cells:
                cb_raw = cell_d.get("bbox_bps")
                if not isinstance(cb_raw, dict):
                    continue
                cb = NormalizedBBoxBps(int(cb_raw.get("x0_bps", 0)), int(cb_raw.get("y0_bps", 0)), int(cb_raw.get("x1_bps", 0)), int(cb_raw.get("y1_bps", 0)))
                cell_txt = str(cell_d.get("content") or "").strip()
                if (
                    500 <= cb.width_bps <= 6_500
                    and 400 <= cb.height_bps <= 5_200
                    and len(cell_txt) <= 130
                    and not bool(cell_d.get("is_header"))
                    and (_count_occ(cb, 9) >= 6 or _count_occ(cb, 4) >= 12)
                ):
                    table_graphic_cells += 1
                    r_idx, c_idx = int(cell_d.get("row_idx", 0)), int(cell_d.get("col_idx", 0))
                    row_hdr = next((str(rc.get("content") or "").strip() for rc in cells_list if int(rc.get("row_idx", -1)) == r_idx and int(rc.get("col_idx", -1)) == 0), "")
                    col_hdr = next((str(cc.get("content") or "").strip() for cc in cells_list if int(cc.get("row_idx", -1)) in (0, 1) and int(cc.get("col_idx", -1)) == c_idx and str(cc.get("content") or "").strip()), "")
                    dedup_ctx = list(dict.fromkeys(s for s in (row_hdr, col_hdr, cell_txt) if s))
                    graphic_table_cells.append((cb, " — ".join(dedup_ctx)[:240]))
                else:
                    text_cell_boxes.append(cb)
            if table_graphic_cells == 0:
                protected_non_figure_boxes.append(proto_b.bbox_bps)
                _clear_occ(proto_b.bbox_bps)
            else:
                for tcb in text_cell_boxes:
                    protected_non_figure_boxes.append(tcb)
                    _clear_occ(tcb)

    def _intrudes(cand: NormalizedBBoxBps) -> bool:
        for p_box in protected_non_figure_boxes:
            ix0 = cand.x0_bps if cand.x0_bps >= p_box.x0_bps else p_box.x0_bps
            iy0 = cand.y0_bps if cand.y0_bps >= p_box.y0_bps else p_box.y0_bps
            ix1 = cand.x1_bps if cand.x1_bps <= p_box.x1_bps else p_box.x1_bps
            iy1 = cand.y1_bps if cand.y1_bps <= p_box.y1_bps else p_box.y1_bps
            if ix1 > ix0 and iy1 > iy0:
                inter = (ix1 - ix0) * (iy1 - iy0)
                p_area = (p_box.x1_bps - p_box.x0_bps) * (p_box.y1_bps - p_box.y0_bps)
                if (inter * 10_000) // (p_area if p_area > 0 else 1) >= 4_200 or inter >= 180_000:
                    return True
        return False

    def _grid_walled(gy1: int, gx1: int, gy2: int, gx2: int) -> bool:
        if gx1 != gx2 and wall_v_rules:
            lo_x = (gx1 if gx1 < gx2 else gx2) * 100 + 35
            hi_x = (gx1 if gx1 > gx2 else gx2) * 100 + 65
            mid_y = ((gy1 + gy2) * 100) // 2 + 50
            for vx, vy0, vy1 in wall_v_rules:
                if lo_x <= vx <= hi_x and (vy0 - 60) <= mid_y <= (vy1 + 60):
                    return True
        if gy1 != gy2 and wall_h_rules:
            lo_y = (gy1 if gy1 < gy2 else gy2) * 100 + 35
            hi_y = (gy1 if gy1 > gy2 else gy2) * 100 + 65
            mid_x = ((gx1 + gx2) * 100) // 2 + 50
            for hy, hx0, hx1 in wall_h_rules:
                if lo_y <= hy <= hi_y and (hx0 - 60) <= mid_x <= (hx1 + 60):
                    return True
        return False

    has_wall_rules = bool(wall_v_rules or wall_h_rules)
    occ_visited = [[False] * 100 for _ in range(100)]
    raw_components: list[tuple[NormalizedBBoxBps, int, int, int]] = []
    for sy in range(100):
        for sx in range(100):
            if occ_visited[sy][sx] or occ_grid[sy][sx] == 0:
                continue
            stack = [(sy, sx)]
            occ_visited[sy][sx] = True
            min_gx = max_gx = sx
            min_gy = max_gy = sy
            cell_cnt = or_bits = curved_cnt = 0
            while stack:
                cy, cx = stack.pop()
                cell_cnt += 1
                b_val = occ_grid[cy][cx]
                or_bits |= b_val
                if (b_val & 4) != 0:
                    curved_cnt += 1
                if cx < min_gx:
                    min_gx = cx
                if cx > max_gx:
                    max_gx = cx
                if cy < min_gy:
                    min_gy = cy
                if cy > max_gy:
                    max_gy = cy
                ny_lo = 0 if cy <= 0 else cy - 1
                ny_hi = 99 if cy >= 99 else cy + 1
                nx_lo = 0 if cx <= 1 else cx - 2
                nx_hi = 99 if cx >= 98 else cx + 2
                for ny in range(ny_lo, ny_hi + 1):
                    v_row = occ_visited[ny]
                    g_row = occ_grid[ny]
                    for nx in range(nx_lo, nx_hi + 1):
                        if not v_row[nx] and g_row[nx] != 0 and (not has_wall_rules or not _grid_walled(cy, cx, ny, nx)):
                            v_row[nx] = True
                            stack.append((ny, nx))

            grid_box = NormalizedBBoxBps(min_gx * 100, min_gy * 100, min(BPS_MAX, (max_gx + 1) * 100), min(BPS_MAX, (max_gy + 1) * 100))
            matching_prims = [pr for pr in one_bps_primitives if containment_in_padded_bps(pr, grid_box, 120) >= 8_500 and not _intrudes(pr)]
            if matching_prims:
                prim_u = NormalizedBBoxBps(min(p.x0_bps for p in matching_prims), min(p.y0_bps for p in matching_prims), max(p.x1_bps for p in matching_prims), max(p.y1_bps for p in matching_prims))
                if prim_u.width_bps * 100 >= 75 * grid_box.width_bps and prim_u.height_bps * 100 >= 75 * grid_box.height_bps and not _intrudes(prim_u):
                    refined = prim_u
                else:
                    cand_u = NormalizedBBoxBps(min(grid_box.x0_bps, prim_u.x0_bps), min(grid_box.y0_bps, prim_u.y0_bps), max(grid_box.x1_bps, prim_u.x1_bps), max(grid_box.y1_bps, prim_u.y1_bps))
                    refined = cand_u if not _intrudes(cand_u) else grid_box
            else:
                refined = grid_box

            w_r, h_r = refined.width_bps, refined.height_bps
            if w_r < 380 or h_r < 300 or cell_cnt < 4:
                continue
            if (or_bits & 9) == 0 and (curved_cnt < 2 or cell_cnt < 6 or w_r < 440 or h_r < 350):
                continue
            if h_r <= 460 and w_r >= h_r * 4 and curved_cnt < 6:
                continue
            if any(containment_in_padded_bps(hb, refined, 40) >= 5_500 for hb in section_heading_boxes) and h_r <= 550 and curved_cnt < 8:
                continue
            if refined.y0_bps >= 8_850 and h_r <= 750 and curved_cnt < 6 and (or_bits & 1) == 0:
                continue
            raw_components.append((refined, cell_cnt, or_bits, curved_cnt))

    def _frame_component(comp_box: NormalizedBBoxBps) -> tuple[NormalizedBBoxBps, int, str]:
        comp_area = max(1, comp_box.width_bps * comp_box.height_bps)
        scx, scy = (comp_box.x0_bps + comp_box.x1_bps) // 2, (comp_box.y0_bps + comp_box.y1_bps) // 2
        matched_ang, matched_cap = 0, ""
        for df_box, df_ang, df_cap, _dfr, _dfs in di_figure_entries:
            if containment_in_padded_bps(comp_box, df_box, 120) >= 5_000 or box_iou_bps(comp_box, df_box) >= 0.35:
                matched_ang = matched_ang or df_ang
                if df_cap and not matched_cap:
                    matched_cap = df_cap
        for g_box, g_ctx in graphic_table_cells:
            if g_box.x0_bps <= scx <= g_box.x1_bps and g_box.y0_bps <= scy <= g_box.y1_bps:
                if (g_box.width_bps * g_box.height_bps) <= comp_area * 6 and not _intrudes(g_box):
                    return (g_box, matched_ang, g_ctx or matched_cap)

        cand_w, cand_h = max(600, comp_box.width_bps), max(450, comp_box.height_bps)
        left_w = [vx for vx, vy0, vy1 in v_rule_spans if vx <= comp_box.x0_bps + 85 and vx <= scx - 150 and (min(comp_box.y1_bps + 300, vy1) - max(comp_box.y0_bps - 300, vy0)) * 100 >= 65 * cand_h]
        right_w = [vx for vx, vy0, vy1 in v_rule_spans if vx >= comp_box.x1_bps - 85 and vx >= scx + 150 and (min(comp_box.y1_bps + 300, vy1) - max(comp_box.y0_bps - 300, vy0)) * 100 >= 65 * cand_h]
        top_w = [hy for hy, hx0, hx1 in h_rule_spans if hy <= comp_box.y0_bps + 85 and hy <= scy - 120 and (min(comp_box.x1_bps + 300, hx1) - max(comp_box.x0_bps - 300, hx0)) * 100 >= 65 * cand_w]
        bot_w = [hy for hy, hx0, hx1 in h_rule_spans if hy >= comp_box.y1_bps - 85 and hy >= scy + 120 and (min(comp_box.x1_bps + 300, hx1) - max(comp_box.x0_bps - 300, hx0)) * 100 >= 65 * cand_w]
        if left_w and right_w and top_w and bot_w:
            gx0, gx1, gy0, gy1 = max(left_w), min(right_w), max(top_w), min(bot_w)
            gw, gh = gx1 - gx0, gy1 - gy0
            if 600 <= gw <= 6_500 and 450 <= gh <= 5_000 and (gw * gh) <= comp_area * 5:
                panel_box = NormalizedBBoxBps(gx0, gy0, gx1, gy1)
                swallows = any(
                    other_c != comp_box and containment_ratio_bps(other_c, panel_box) >= 6_000 and separated_by_spanning_rule(comp_box, other_c, h_rule_spans, v_rule_spans)
                    for (other_c, _c, _o, _v) in raw_components
                )
                if not swallows and not _intrudes(panel_box):
                    return (panel_box, matched_ang, matched_cap)
        return (comp_box, matched_ang, matched_cap)

    staged_panels_ext = [
        (b_s, a_s, c_s, _count_occ(b_s, 1) > 0, _count_occ(b_s, 4) > 0)
        for (b_s, a_s, c_s) in (_frame_component(c_box) for (c_box, _cc, _ob, _cv) in raw_components)
    ]

    merged_changed = True
    while merged_changed and len(staged_panels_ext) > 1:
        merged_changed = False
        staged_panels_ext.sort(key=lambda item: (item[0].y0_bps // 400, item[0].x0_bps))
        i_idx = 0
        while i_idx < len(staged_panels_ext):
            box_a, ang_a, cap_a, a_img, a_cad = staged_panels_ext[i_idx]
            j_idx = i_idx + 1
            did_merge = False
            while j_idx < len(staged_panels_ext):
                box_b, ang_b, cap_b, b_img, b_cad = staged_panels_ext[j_idx]
                inter = max(0, min(box_a.x1_bps, box_b.x1_bps) - max(box_a.x0_bps, box_b.x0_bps)) * max(0, min(box_a.y1_bps, box_b.y1_bps) - max(box_a.y0_bps, box_b.y0_bps))
                min_area = max(1, min(box_a.width_bps * box_a.height_bps, box_b.width_bps * box_b.height_bps))
                ov_y = max(0, min(box_a.y1_bps, box_b.y1_bps) - max(box_a.y0_bps, box_b.y0_bps))
                horiz_gap = max(0, max(box_a.x0_bps - box_b.x1_bps, box_b.x0_bps - box_a.x1_bps))
                disjoint_kind = (a_cad and not a_img and b_img and not b_cad) or (b_cad and not b_img and a_img and not a_cad)
                same_h_band = (
                    ov_y * 100 >= 52 * max(1, min(box_a.height_bps, box_b.height_bps))
                    and abs(box_a.y0_bps - box_b.y0_bps) <= 750
                    and abs(box_a.y1_bps - box_b.y1_bps) <= 750
                    and horiz_gap <= (450 if disjoint_kind else 1_650)
                )
                ov_x = max(0, min(box_a.x1_bps, box_b.x1_bps) - max(box_a.x0_bps, box_b.x0_bps))
                vert_gap = max(0, max(box_a.y0_bps - box_b.y1_bps, box_b.y0_bps - box_a.y1_bps))
                touching_v = ov_x * 100 >= 65 * max(1, min(box_a.width_bps, box_b.width_bps)) and vert_gap <= 50

                if (inter * 100 >= 40 * min_area or same_h_band or touching_v) and not separated_by_spanning_rule(box_a, box_b, h_rule_spans, v_rule_spans):
                    union_ab = NormalizedBBoxBps(min(box_a.x0_bps, box_b.x0_bps), min(box_a.y0_bps, box_b.y0_bps), max(box_a.x1_bps, box_b.x1_bps), max(box_a.y1_bps, box_b.y1_bps))
                    if not _intrudes(union_ab):
                        comb_cap = cap_a if (cap_a and cap_a == cap_b) else " · ".join(p for p in (cap_a, cap_b) if p)[:240]
                        staged_panels_ext[i_idx] = (union_ab, ang_a or ang_b, comb_cap, _count_occ(union_ab, 1) > 0, _count_occ(union_ab, 4) > 0)
                        staged_panels_ext.pop(j_idx)
                        merged_changed = did_merge = True
                        break
                j_idx += 1
            if not did_merge:
                i_idx += 1

    def _crosses_new_wall(orig: NormalizedBBoxBps, exp: NormalizedBBoxBps) -> bool:
        for vx, vy0, vy1 in wall_v_rules:
            if ((exp.x0_bps + 35) < vx < (exp.x1_bps - 35)) and not ((orig.x0_bps + 35) < vx < (orig.x1_bps - 35)):
                if (min(exp.y1_bps, vy1) - max(exp.y0_bps, vy0)) * 100 >= 55 * max(1, exp.height_bps):
                    return True
        for hy, hx0, hx1 in wall_h_rules:
            if ((exp.y0_bps + 35) < hy < (exp.y1_bps - 35)) and not ((orig.y0_bps + 35) < hy < (orig.y1_bps - 35)):
                if (min(exp.x1_bps, hx1) - max(exp.x0_bps, hx0)) * 100 >= 55 * max(1, exp.width_bps):
                    return True
        return False

    callout_cand_boxes: list[NormalizedBBoxBps] = []
    if staged_panels_ext:
        for proto_p, _sc_p in draft_blocks:
            if proto_p.anchor_kind not in (PdfAnchorKind.PDF_PROSE_BLOCK, PdfAnchorKind.PDF_FIGURE_CALLOUT):
                continue
            if proto_p.is_engineering_footnote or proto_p.is_shared_legend or proto_p.bbox_bps.height_bps < 15 or proto_p.bbox_bps.width_bps < 15:
                continue
            txt_c = proto_p.markdown_preview.strip()
            if len(txt_c) > 68 or txt_c.startswith(BULLET_PREFIXES) or any(box_iou_bps(proto_p.bbox_bps, hb) >= 0.55 for hb in section_heading_boxes):
                continue
            callout_cand_boxes.append(proto_p.bbox_bps)

    framed_panels: list[tuple[NormalizedBBoxBps, int, str]] = []
    for p_box, p_ang, p_cap, _pi, _pc in staged_panels_ext:
        expanded = p_box
        for cb_cand in callout_cand_boxes:
            if boxes_overlap_padded_bps(p_box, cb_cand, 220) and not separated_by_spanning_rule(p_box, cb_cand, h_rule_spans, v_rule_spans):
                cand_e = NormalizedBBoxBps(min(expanded.x0_bps, cb_cand.x0_bps), min(expanded.y0_bps, cb_cand.y0_bps), max(expanded.x1_bps, cb_cand.x1_bps), max(expanded.y1_bps, cb_cand.y1_bps))
                if not _intrudes(cand_e) and not _crosses_new_wall(p_box, cand_e):
                    expanded = cand_e
        framed_panels.append((expanded, p_ang, p_cap))

    if len(framed_panels) > 1:
        framed_panels = [
            (fp_b, fp_a, fp_c)
            for idx_f, (fp_b, fp_a, fp_c) in enumerate(framed_panels)
            if not any(
                o_idx != idx_f
                and (o_b.width_bps * o_b.height_bps) > (fp_b.width_bps * fp_b.height_bps)
                and containment_in_padded_bps(fp_b, o_b, 30) >= 8_000
                for o_idx, (o_b, _oa, _oc) in enumerate(framed_panels)
            )
        ]

    def _infer_label(f_box: NormalizedBBoxBps, explicit_cap: str = "") -> str:
        parts_out = [sanitize_and_shield_text(explicit_cap, policy=pol).strip()] if explicit_cap.strip() else []
        best_banner, best_dy = "", 421
        inner_cands: list[str] = []
        for pp in parsed_paras:
            dy = f_box.y0_bps - pp.box.y1_bps
            if -30 <= dy <= 380 and max(f_box.x0_bps, pp.box.x0_bps) < min(f_box.x1_bps, pp.box.x1_bps):
                if len(pp.txt) <= 90 and dy < best_dy:
                    best_banner, best_dy = pp.txt, dy
            if containment_in_padded_bps(pp.box, f_box, 60) >= 6_000 and len(pp.txt) <= 110 and pp.txt not in inner_cands:
                inner_cands.append(pp.txt)
        if best_banner and best_banner not in parts_out:
            parts_out.append(best_banner)
        inner_labels = [lbl for lbl in inner_cands if lbl not in parts_out]
        if inner_labels:
            parts_out.append(" · ".join(inner_labels[:6]))
        if parts_out:
            return " — ".join(parts_out)[:240]
        in_words = (
            [wt for wt, _wb, _wc in spatial_idx.overlapping_words(f_box, 90)]
            if spatial_idx is not None
            else [wt for wt, wb, _wc in upright_words if boxes_overlap_padded_bps(f_box, wb, 90)]
        )
        if in_words:
            return " ".join(in_words[:14])[:220]
        return f"Schematic / Technical Diagram ([{f_box.x0_bps}, {f_box.y0_bps}, {f_box.x1_bps}, {f_box.y1_bps}] bps)"

    emitted_boxes = [fp[0] for fp in framed_panels]
    if emitted_boxes:
        draft_blocks = [
            (proto_i, sc_i)
            for proto_i, sc_i in draft_blocks
            if not (
                proto_i.anchor_kind == PdfAnchorKind.PDF_PROSE_BLOCK
                and not proto_i.is_engineering_footnote
                and not proto_i.is_shared_legend
                and proto_i.table_label is None
                and len(proto_i.markdown_preview) <= 95
                and not any(box_iou_bps(proto_i.bbox_bps, hb) >= 0.55 for hb in section_heading_boxes)
                and any(containment_ratio_bps(proto_i.bbox_bps, fb) >= 7_000 for fb in emitted_boxes)
            )
            and not (
                proto_i.anchor_kind == PdfAnchorKind.PDF_FIGURE_CALLOUT
                and not proto_i.is_visual_figure
                and any(containment_ratio_bps(proto_i.bbox_bps, fb) >= 7_000 for fb in emitted_boxes)
            )
        ]

    for f_box, f_ang, f_cap in framed_panels:
        fig_lbl = _infer_label(f_box, f_cap)
        fig_refs: list[str] = []
        fig_spans: list[dict[str, int]] = []
        for df_box, _dfa, _dfc, df_ref, df_spans in di_figure_entries:
            if containment_in_padded_bps(f_box, df_box, 120) >= 5_000 or box_iou_bps(f_box, df_box) >= 0.35:
                fig_refs.append(df_ref)
                fig_spans.extend(df_spans)
        meta_f: dict[str, Any] = {"is_visual_figure": True}
        if fig_refs:
            meta_f["di_source_ref"] = ",".join(fig_refs)
        if fig_spans:
            meta_f["di_spans"] = fig_spans
        draft_blocks.append(
            (
                PdfSpatialAnchorRecord(
                    anchor_id="", block_lexorank="", anchor_kind=PdfAnchorKind.PDF_FIGURE_CALLOUT, bbox_bps=f_box,
                    optical_conf_bps=pol.default_callout_conf_bps, content_angle_cdeg=content_angle_cdeg, span_angle_cdeg=f_ang,
                    markdown_preview=fig_lbl,
                    glyph_premise_sha256=compute_glyph_premise_sha256(
                        f"FIGURE_PANEL:{f_box.x0_bps}:{f_box.y0_bps}:{f_box.x1_bps}:{f_box.y1_bps}:{fig_lbl}",
                        policy=pol,
                    ),
                    watermark_flags=all_page_watermarks, is_visual_figure=True,
                ),
                meta_f,
            )
        )

    return draft_blocks, emitted_boxes

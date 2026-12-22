"""Unified `2D` `lines[] + words[]` Stepped-Grid & Positional Drop-Chute `PDF_ORDERING_BOX` Reconstructor (`Q-S1P-08`).

Coordinates (`RULE-03`):
- [Row 2: System of Intelligence x Col 1/4: Pure Deterministic Adapter ACL]
- Is It a Sidecar?: NO (`0` sidecar containers; language-free `2D` spatial row-corridor & chute-alignment reconstructor
  operating on uncovered `pages[0].lines[]` + `words[]` with `0` catalog-specific rules or English stop-words).
"""

from __future__ import annotations

from dataclasses import asdict
import html
from collections.abc import Callable, Sequence

from src.adapters.driven.catalog_ingestion.bps_text_and_witness import (
    BULLET_PREFIXES,
    DraftAnchorBlock,
    LEADER_CODE_ROW_RE,
    LEADER_FRAGMENT_RE,
    NON_OPTION_SHORT_TOKENS,
    PageSpatialIndex,
    SHORT_UPPER_CODE_RE,
    SLOT_ONE_HEADER_RE,
    ZERO_PADDED_OPT_CODE_RE,
    align_text_with_clean_vector_witness,
    boxes_overlap_bps,
    compute_glyph_premise_sha256,
    containment_in_padded_bps,
    evaluate_dual_witness_and_confusables,
    extract_di_spans,
    extract_token_callout_refs,
    flag_single_char_code_homoglyphs,
    infer_prose_heading_level,
    is_margin_stationery,
    is_valid_option_code_token,
    quantize_clockwise_polygon_and_angle,
    sanitize_and_shield_text,
    snap_box_to_vector_grid,
)
from src.adapters.driven.catalog_ingestion.optical_policy_loader import get_compiled_policy_regex
from src.core.contexts.catalog_stewardship.ingestion.spatial_anchors import (
    PdfAnchorKind,
    PdfSpatialAnchorRecord,
    TableArchetypeHint,
    TableFacetTag,
    TokenCalloutRef,
)
from src.core.shared_kernel.spatial import (
    NormalizedBBoxBps,
)
from src.core.contexts.catalog_stewardship.ingestion.optical_metrology_policy import SupplyOpticalPolicyProfile
from src.core.ports.driven.pdf_sandbox_ports import NativePdfTextSpanWitness, VectorGridHintsBps


def reconstruct_2d_ordering_boxes(
    *,
    raw_di_lines: Sequence[dict[str, object]],
    draft_blocks: list[DraftAnchorBlock],
    covered_boxes: Sequence[NormalizedBBoxBps],
    upright_words: list[tuple[str, NormalizedBBoxBps, int]],
    native_spans: Sequence[NativePdfTextSpanWitness],
    vector_grid_hints: VectorGridHintsBps,
    h_rule_spans: tuple[tuple[int, int, int], ...],
    v_rule_spans: tuple[tuple[int, int, int], ...],
    page_w: float | int,
    page_h: float | int,
    content_angle_cdeg: int,
    eff_dpi: int,
    text_layer_corrupt: bool,
    all_page_watermarks: tuple[str, ...],
    page_footnote_map: dict[str, str],
    pol: SupplyOpticalPolicyProfile,
    facet_classifier_fn: Callable[..., tuple[PdfAnchorKind, TableArchetypeHint, tuple[TableFacetTag, ...], bool]],
    page_body_h_bps: int = 140,
    spatial_idx: PageSpatialIndex | None = None,
    is_landscape: bool = False,
    section_heading_boxes: Sequence[NormalizedBBoxBps] = (),
) -> list[DraftAnchorBlock]:
    """Reconstructs stepped vector-ruled grids & borderless drop-chute trees into `PDF_ORDERING_BOX`es (`0` language words)."""
    ord_title_re = get_compiled_policy_regex(pol, "ord_title", pol.ordering_title_regex)
    num_slot_re = get_compiled_policy_regex(pol, "num_slot", pol.numbered_slot_header_regex)
    fn_start_re = get_compiled_policy_regex(pol, "fn_start", pol.footnote_line_start_regex)
    colon_kv_re = get_compiled_policy_regex(pol, "colon_kv", pol.colon_kv_line_regex)
    xref_re = get_compiled_policy_regex(pol, "xref", pol.cross_ref_regex)
    cont_max_y0 = 3_100 if is_landscape else 2_600
    masthead_rule_y = 1_480 if is_landscape else 1_180

    existing_tbl_boxes = list(covered_boxes) + [
        rec.bbox_bps for rec, _sc in draft_blocks if rec.anchor_kind in (PdfAnchorKind.PDF_SPEC_TABLE, PdfAnchorKind.PDF_ORDERING_BOX)
    ]

    uncovered_atoms: list[dict[str, object]] = []
    next_atom_id = 0

    def _append_atom(txt_a: str, box_a: NormalizedBBoxBps, spans_a: list[dict[str, int]]) -> None:
        nonlocal next_atom_id
        t_clean = txt_a.strip()
        if not t_clean:
            return
        m_ldr = LEADER_CODE_ROW_RE.match(t_clean)
        if m_ldr is not None:
            left_x1 = max(box_a.x0_bps + 240, min(box_a.x1_bps - 350, box_a.x0_bps + max(500, box_a.width_bps // 3)))
            right_x0 = max(left_x1 + 260, box_a.x1_bps - 240)
            uncovered_atoms.append(
                {"id": next_atom_id, "txt": m_ldr.group("desc").strip(), "box": NormalizedBBoxBps(box_a.x0_bps, box_a.y0_bps, left_x1, box_a.y1_bps), "spans": spans_a}
            )
            next_atom_id += 1
            uncovered_atoms.append(
                {"id": next_atom_id, "txt": m_ldr.group("code").strip(), "box": NormalizedBBoxBps(right_x0, box_a.y0_bps, box_a.x1_bps, box_a.y1_bps), "spans": []}
            )
            next_atom_id += 1
            return
        uncovered_atoms.append({"id": next_atom_id, "txt": t_clean, "box": box_a, "spans": spans_a})
        next_atom_id += 1

    if raw_di_lines:
        for ln_obj in raw_di_lines:
            l_txt_raw = sanitize_and_shield_text(str(ln_obj.get("content") or ""), policy=pol).strip()
            if not l_txt_raw:
                continue
            l_box, l_ang = quantize_clockwise_polygon_and_angle(list(ln_obj.get("polygon") or []), page_w, page_h, policy=pol)
            if abs(l_ang) >= 300:
                continue
            if l_box.y1_bps <= 240 or (l_box.y0_bps >= 9_320 and len(l_txt_raw) <= 4 and l_txt_raw.isdigit()):
                continue
            if l_box.y0_bps >= 8_650 and fn_start_re.match(l_txt_raw) is not None:
                continue
            if all_page_watermarks and any(l_txt_raw.upper() == wm.upper() for wm in all_page_watermarks):
                continue
            if any(containment_in_padded_bps(l_box, tb, 25) >= 5_500 for tb in existing_tbl_boxes):
                continue

            l_txt = align_text_with_clean_vector_witness(
                l_txt_raw, l_box, native_spans, upright_words, text_layer_corrupt=text_layer_corrupt, pol=pol, spatial_idx=spatial_idx
            ).strip()
            l_spans = extract_di_spans(ln_obj)
            if spatial_idx is not None:
                words_in_line = [
                    upright_words[iw]
                    for iw in spatial_idx.candidate_word_indices(l_box.y0_bps - 30, l_box.y1_bps + 30)
                    if containment_in_padded_bps(upright_words[iw][1], l_box, 30) >= 5_500
                ]
            else:
                words_in_line = [w for w in upright_words if containment_in_padded_bps(w[1], l_box, 30) >= 5_500]

            if l_box.height_bps >= 220 and len(words_in_line) >= 2:
                words_by_y = sorted(words_in_line, key=lambda w: ((w[1].y0_bps + w[1].y1_bps) // 2, w[1].x0_bps))
                y_subbands: list[list[tuple[str, NormalizedBBoxBps, int]]] = [[words_by_y[0]]]
                for wy in words_by_y[1:]:
                    ref_wb = y_subbands[-1][0][1]
                    ov_wy = max(0, min(wy[1].y1_bps, ref_wb.y1_bps) - max(wy[1].y0_bps, ref_wb.y0_bps))
                    if abs(((wy[1].y0_bps + wy[1].y1_bps) // 2) - ((ref_wb.y0_bps + ref_wb.y1_bps) // 2)) <= 65 or (
                        ov_wy * 100 >= 38 * max(1, min(wy[1].height_bps, ref_wb.height_bps))
                    ):
                        y_subbands[-1].append(wy)
                    else:
                        y_subbands.append([wy])
                if len(y_subbands) >= 2:
                    for idx_sb, sb_words in enumerate(y_subbands):
                        sb_words.sort(key=lambda w: w[1].x0_bps)
                        sb_box = NormalizedBBoxBps(
                            min(w[1].x0_bps for w in sb_words), min(w[1].y0_bps for w in sb_words),
                            max(w[1].x1_bps for w in sb_words), max(w[1].y1_bps for w in sb_words),
                        )
                        _append_atom(" ".join(w[0] for w in sb_words).strip(), sb_box, l_spans if idx_sb == 0 else [])
                    continue

            if len(words_in_line) >= 2:
                words_by_x = sorted(words_in_line, key=lambda w: w[1].x0_bps)
                last_w_txt, last_w_box, _ = words_by_x[-1]
                if (
                    SHORT_UPPER_CODE_RE.fullmatch(last_w_txt.strip()) is not None
                    and last_w_txt.strip() not in NON_OPTION_SHORT_TOKENS
                    and (last_w_box.x0_bps - words_by_x[-2][1].x1_bps) >= 700
                ):
                    lw = words_by_x[:-1]
                    left_box = NormalizedBBoxBps(
                        min(w[1].x0_bps for w in lw), min(w[1].y0_bps for w in lw),
                        max(w[1].x1_bps for w in lw), max(w[1].y1_bps for w in lw),
                    )
                    _append_atom(" ".join(w[0] for w in lw).strip(), left_box, l_spans)
                    _append_atom(last_w_txt.strip(), last_w_box, [])
                    continue

            _append_atom(l_txt, l_box, l_spans)
    else:
        for rec_fb, sc_fb in draft_blocks:
            if (
                rec_fb.anchor_kind == PdfAnchorKind.PDF_PROSE_BLOCK
                and not rec_fb.is_engineering_footnote
                and not rec_fb.is_shared_legend
                and abs(rec_fb.span_angle_cdeg) < 300
                and (
                    rec_fb.heading_level == 0
                    or ord_title_re.search(rec_fb.markdown_preview) is not None
                    or num_slot_re.match(rec_fb.markdown_preview.strip()) is not None
                )
            ):
                _append_atom(rec_fb.markdown_preview, rec_fb.bbox_bps, list(sc_fb.get("di_spans") or []))

    if len(uncovered_atoms) < 3:
        return draft_blocks

    used_atom_ids: set[int] = set()
    reconstructed_blocks: list[DraftAnchorBlock] = []
    reconstructed_boxes: list[NormalizedBBoxBps] = []
    page_has_ordering_ctx = any(rec.anchor_kind == PdfAnchorKind.PDF_ORDERING_BOX for rec, _sc in draft_blocks)

    def _is_major_section_break_row(row_entry: dict[str, object], *, next_row_is_aligned_opt: bool = False) -> bool:
        """Language-free optical cap-height & banner section-break detector (`replaces English stop-words`)."""
        t_chk = str(row_entry["txt"]).strip()
        if not t_chk or ord_title_re.search(t_chk) is not None or num_slot_re.match(t_chk) is not None:
            return False
        if t_chk.endswith(("-", "\u2010", "\u2013")) or " -" in t_chk or next_row_is_aligned_opt:
            return False
        rb: NormalizedBBoxBps = row_entry["box"]
        if any(bs.height_bps <= 620 and bs.width_bps >= 2_200 and containment_in_padded_bps(rb, bs, 40) >= 6_500 for bs in vector_grid_hints.banner_rects_bps):
            return True
        in_sec_hdr = any(containment_in_padded_bps(rb, hb, 35) >= 6_000 for hb in section_heading_boxes)
        r_words = spatial_idx.overlapping_words(rb) if spatial_idx is not None else [w for w in upright_words if boxes_overlap_bps(rb, w[1])]
        hl = infer_prose_heading_level(
            p_txt=t_chk, p_box=rb, p_words=r_words, page_body_h_bps=page_body_h_bps,
            para_role="sectionHeading" if in_sec_hdr else "body",
            is_fn=False, is_legend=False, is_vertical_callout=False,
        )
        return hl == 1

    def _extract_from_corridor(cand_atoms: list[dict[str, object]], *, is_full_width_corridor: bool) -> None:
        nonlocal page_has_ordering_ctx
        if len(cand_atoms) < 4:
            return
        sorted_atoms = sorted(cand_atoms, key=lambda a: ((a["box"].y0_bps + a["box"].y1_bps) // 2, a["box"].x0_bps))
        row_groups: list[list[dict[str, object]]] = []
        for at in sorted_atoms:
            ab: NormalizedBBoxBps = at["box"]
            placed_r = False
            if ab.height_bps <= 340:
                cy_at = (ab.y0_bps + ab.y1_bps) // 2
                for rg in reversed(row_groups[-4:]):
                    rb0: NormalizedBBoxBps = rg[0]["box"]
                    if rb0.height_bps > 340:
                        continue
                    ov_yr = max(0, min(ab.y1_bps, rb0.y1_bps) - max(ab.y0_bps, rb0.y0_bps))
                    if not (abs(cy_at - ((rb0.y0_bps + rb0.y1_bps) // 2)) <= 75 or (ov_yr * 100 >= 44 * max(1, min(ab.height_bps, rb0.height_bps)))):
                        continue
                    if any(max(ab.x0_bps, ex["box"].x0_bps) < min(ab.x1_bps, ex["box"].x1_bps) - 35 for ex in rg):
                        continue
                    if is_full_width_corridor and any(
                        4_300 <= vx <= 6_000
                        and (vy1 - vy0) >= 3_200
                        and min(ab.x1_bps, rb0.x1_bps) <= vx <= max(ab.x0_bps, rb0.x0_bps)
                        and max(ab.y0_bps, vy0) < min(ab.y1_bps, vy1)
                        for vx, vy0, vy1 in v_rule_spans
                    ):
                        continue
                    rg.append(at)
                    placed_r = True
                    break
            if not placed_r:
                row_groups.append([at])

        structured_rows: list[dict[str, object]] = []
        for rg in row_groups:
            rg.sort(key=lambda a: a["box"].x0_bps)
            rbox = NormalizedBBoxBps(
                min(a["box"].x0_bps for a in rg), min(a["box"].y0_bps for a in rg),
                max(a["box"].x1_bps for a in rg), max(a["box"].y1_bps for a in rg),
            )
            full_r_txt = " ".join(str(a["txt"]).strip() for a in rg).strip()
            if is_margin_stationery(full_r_txt, rbox, is_landscape=is_landscape):
                continue

            is_opt, opt_desc, opt_code, desc_x0, code_box = False, "", "", rbox.x0_bps, rg[-1]["box"]
            if len(rg) >= 2:
                last_a = rg[-1]
                c_cand = str(last_a["txt"]).strip()
                is_horiz_strip = len(rg) >= 3 and sum(1 for x in rg if len(str(x["txt"]).strip()) <= 3) >= 3 and len(str(rg[0]["txt"]).strip()) <= 4
                if not is_horiz_strip and is_valid_option_code_token(c_cand):
                    left_atoms = rg[:-1]
                    d_x0 = left_atoms[0]["box"].x0_bps
                    chute_gap = last_a["box"].x0_bps - left_atoms[-1]["box"].x1_bps
                    left_pieces: list[str] = []
                    for la_idx, la in enumerate(left_atoms):
                        lt_s = LEADER_FRAGMENT_RE.sub(" ", str(la["txt"]).strip()).strip(" -._·…")
                        if lt_s:
                            left_pieces.append(f"| {lt_s}" if (la_idx > 0 and (la["box"].x0_bps - left_atoms[la_idx - 1]["box"].x1_bps) >= 450) else lt_s)
                    d_txt = " ".join(left_pieces).strip()
                    has_alpha_or_dim = sum(1 for ch in d_txt if ch.isalpha()) >= 2 or (any(ch.isdigit() for ch in d_txt) and len(d_txt) >= 2)
                    is_balloon_legend_pair = (
                        ZERO_PADDED_OPT_CODE_RE.fullmatch(c_cand) is not None
                        and (
                            (len(d_txt) >= 3 and d_txt[0] == "0" and d_txt[1].isdigit() and not d_txt[2].isalnum())
                            or any(containment_in_padded_bps(last_a["box"], cb_cad, 20) >= 6_000 for cb_cad in vector_grid_hints.cad_drawing_rects_bps)
                        )
                    )
                    if (
                        2 <= len(d_txt) <= 140
                        and not is_balloon_legend_pair
                        and not d_txt.startswith((":", *BULLET_PREFIXES))
                        and not str(left_atoms[0]["txt"]).lstrip().startswith(BULLET_PREFIXES)
                        and has_alpha_or_dim
                        and ord_title_re.search(d_txt) is None
                        and last_a["box"].x0_bps >= d_x0 + 1_350
                        and chute_gap >= 220
                    ):
                        is_opt, opt_desc, opt_code, desc_x0, code_box = True, d_txt, c_cand, d_x0, last_a["box"]

            structured_rows.append(
                {"atoms": rg, "box": rbox, "txt": full_r_txt, "is_opt": is_opt, "desc": opt_desc, "code": opt_code, "desc_x0": desc_x0, "code_box": code_box}
            )

        structured_rows.sort(key=lambda r: (r["box"].y0_bps, r["box"].x0_bps))
        r_cursor = 0
        while r_cursor < len(structured_rows):
            r_start = structured_rows[r_cursor]
            if not r_start["is_opt"]:
                r_cursor += 1
                continue

            anchor_dx0 = int(r_start["desc_x0"])
            first_code_x0 = int(r_start["code_box"].x0_bps)
            cluster_r_idxs = [r_cursor]
            last_opt_r_idx = r_cursor
            non_opt_streak = 0

            fwd_r = r_cursor + 1
            while fwd_r < len(structured_rows):
                cur_r = structured_rows[fwd_r]
                dy_r = cur_r["box"].y0_bps - structured_rows[cluster_r_idxs[-1]]["box"].y1_bps
                if dy_r < -120 or dy_r > 680:
                    break
                if cur_r["is_opt"]:
                    same_margin = abs(int(cur_r["desc_x0"]) - anchor_dx0) <= 580 or (
                        int(cur_r["code_box"].x0_bps) >= first_code_x0 - 150 and int(cur_r["desc_x0"]) <= anchor_dx0 + 580
                    )
                    if not same_margin:
                        break
                    if int(cur_r["desc_x0"]) < anchor_dx0 - 200:
                        anchor_dx0 = int(cur_r["desc_x0"])
                    cluster_r_idxs.append(fwd_r)
                    last_opt_r_idx = fwd_r
                    non_opt_streak = 0
                    fwd_r += 1
                    continue

                cur_t = str(cur_r["txt"]).strip()
                nxt_aligned_opt = (
                    fwd_r + 1 < len(structured_rows)
                    and structured_rows[fwd_r + 1]["is_opt"]
                    and -80 <= (structured_rows[fwd_r + 1]["box"].y0_bps - cur_r["box"].y1_bps) <= 280
                    and abs(int(structured_rows[fwd_r + 1]["desc_x0"]) - anchor_dx0) <= 580
                )
                if (
                    ord_title_re.search(cur_t) is not None
                    or _is_major_section_break_row(cur_r, next_row_is_aligned_opt=nxt_aligned_opt)
                    or colon_kv_re.match(cur_t) is not None
                    or len(cur_t) > 92
                    or cur_r["box"].x0_bps < anchor_dx0 - 500
                    or non_opt_streak >= 3
                ):
                    break
                cluster_r_idxs.append(fwd_r)
                non_opt_streak += 1
                fwd_r += 1

            while cluster_r_idxs and cluster_r_idxs[-1] > last_opt_r_idx:
                cluster_r_idxs.pop()

            bwd_r = r_cursor - 1
            found_ord_title = False
            has_num_slot_hdr = any(
                num_slot_re.match(str(structured_rows[i]["txt"]).strip()) is not None
                for i in cluster_r_idxs
                if not structured_rows[i]["is_opt"]
            )
            up_steps = 0
            while bwd_r >= 0 and up_steps < 7:
                up_r = structured_rows[bwd_r]
                if up_r["is_opt"] or any(a["id"] in used_atom_ids for a in up_r["atoms"]):
                    break
                top_r = structured_rows[cluster_r_idxs[0]]
                dy_u = top_r["box"].y0_bps - up_r["box"].y1_bps
                if dy_u < -120 or dy_u > 850:
                    break
                crossed_masthead = any(
                    hy <= masthead_rule_y and (hx1 - hx0) >= 5_500 and (up_r["box"].y1_bps - 25) <= hy <= (top_r["box"].y0_bps + 25)
                    for hy, hx0, hx1 in h_rule_spans
                )
                up_t = str(up_r["txt"]).strip()
                if crossed_masthead:
                    break
                if ord_title_re.search(up_t) is not None and len(up_t) <= 68:
                    cluster_r_idxs.insert(0, bwd_r)
                    found_ord_title = True
                    break
                is_formula_row = up_t.endswith(("-", "\u2010", "\u2013")) or " -" in up_t
                if not is_formula_row and up_r["box"].y1_bps <= 900 and up_r["box"].x0_bps >= anchor_dx0 + 3_500:
                    break
                if (
                    len(up_t) <= 64
                    and not up_t.endswith(".")
                    and fn_start_re.match(up_t) is None
                    and colon_kv_re.match(up_t) is None
                    and not _is_major_section_break_row(up_r, next_row_is_aligned_opt=bool(top_r["is_opt"] and up_steps == 0 and dy_u <= 220))
                    and up_r["box"].x0_bps >= anchor_dx0 - 450
                ):
                    if num_slot_re.match(up_t) is not None:
                        has_num_slot_hdr = True
                    cluster_r_idxs.insert(0, bwd_r)
                    up_steps += 1
                    bwd_r -= 1
                    continue
                break

            opt_rows_in_cl = [structured_rows[i] for i in cluster_r_idxs if structured_rows[i]["is_opt"]]
            min_req_opts = 2 if (found_ord_title or has_num_slot_hdr or page_has_ordering_ctx) else 3
            if len(opt_rows_in_cl) < min_req_opts:
                r_cursor = last_opt_r_idx + 1
                continue

            dx0_list = [int(r["desc_x0"]) for r in opt_rows_in_cl]
            cx0_list = [int(r["code_box"].x0_bps) for r in opt_rows_in_cl]
            has_alpha_or_zpad = (
                any(any("A" <= ch <= "Z" for ch in str(r["code"])) for r in opt_rows_in_cl)
                or len({str(r["code"]) for r in opt_rows_in_cl if ZERO_PADDED_OPT_CODE_RE.fullmatch(str(r["code"])) is not None}) >= 2
                or found_ord_title
            )
            if (
                max(sum(1 for x in dx0_list if abs(x - ref_x) <= 260) for ref_x in dx0_list) < 2
                or max(sum(1 for x in cx0_list if abs(x - ref_c) <= 180) for ref_c in cx0_list) < 2
                or not has_alpha_or_zpad
            ):
                r_cursor = last_opt_r_idx + 1
                continue

            cluster_rows = [structured_rows[i] for i in cluster_r_idxs]
            for cr_item in cluster_rows:
                for at_u in cr_item["atoms"]:
                    used_atom_ids.add(int(at_u["id"]))

            ux0, uy0 = min(r["box"].x0_bps for r in cluster_rows), min(r["box"].y0_bps for r in cluster_rows)
            ux1, uy1 = max(r["box"].x1_bps for r in cluster_rows), max(r["box"].y1_bps for r in cluster_rows)
            first_opt_y0 = min(r["box"].y0_bps for r in opt_rows_in_cl)
            for cr_vec in vector_grid_hints.cell_rects_bps:
                if (
                    cr_vec.width_bps <= 2_800
                    and cr_vec.height_bps <= 540
                    and cr_vec.x0_bps >= ux0 - 160
                    and cr_vec.x1_bps <= min(9_750, ux1 + 950)
                    and (uy0 - 180) <= cr_vec.y0_bps <= (first_opt_y0 + 110)
                ):
                    ux0, uy0 = min(ux0, cr_vec.x0_bps), min(uy0, cr_vec.y0_bps)
                    ux1, uy1 = max(ux1, cr_vec.x1_bps), max(uy1, cr_vec.y1_bps)

            tree_box = snap_box_to_vector_grid(
                NormalizedBBoxBps(ux0, uy0, ux1, uy1), vector_grid_hints, snap_tol_bps=max(90, pol.vector_grid_snap_tol_bps)
            )

            header_parts: list[str] = []
            current_slot_cat = "Slot 1"
            slot_seq_num = 0
            pending_cat_join = False
            chute_rows: list[tuple[str, str, str, NormalizedBBoxBps, NormalizedBBoxBps]] = []
            seen_first_opt = False
            merged_di_spans: list[dict[str, int]] = []
            inline_fn_markers: list[str] = []
            all_callouts_tree: list[TokenCalloutRef] = []

            for r_entry in cluster_rows:
                for at_sp in r_entry["atoms"]:
                    merged_di_spans.extend(at_sp.get("spans") or [])
                if r_entry["is_opt"]:
                    seen_first_opt = True
                    pending_cat_join = False
                    if slot_seq_num == 0:
                        slot_seq_num = 1
                    chute_rows.append(
                        (current_slot_cat, str(r_entry["desc"]).strip(), str(r_entry["code"]).strip(), r_entry["box"], r_entry["code_box"])
                    )
                else:
                    t_line = str(r_entry["txt"]).strip()
                    if not seen_first_opt:
                        if (
                            ord_title_re.search(t_line) is not None
                            or t_line.endswith(("-", "\u2010", "\u2013"))
                            or " -" in t_line
                            or (r_entry["box"].x0_bps >= anchor_dx0 + 1_150)
                        ):
                            header_parts.append(t_line)
                        elif pending_cat_join:
                            current_slot_cat = f"{current_slot_cat} {t_line}".strip()
                        else:
                            slot_seq_num += 1
                            current_slot_cat = t_line
                            pending_cat_join = True
                    elif chute_rows and (
                        chute_rows[-1][1].count("(") > chute_rows[-1][1].count(")")
                        or (t_line[:1].islower() and len(t_line) <= 36)
                    ):
                        prev_cat, prev_d, prev_c, prev_rb, prev_cb = chute_rows[-1]
                        chute_rows[-1] = (
                            prev_cat,
                            f"{prev_d} {t_line}".strip(),
                            prev_c,
                            NormalizedBBoxBps(
                                min(prev_rb.x0_bps, r_entry["box"].x0_bps), min(prev_rb.y0_bps, r_entry["box"].y0_bps),
                                max(prev_rb.x1_bps, r_entry["box"].x1_bps), max(prev_rb.y1_bps, r_entry["box"].y1_bps),
                            ),
                            prev_cb,
                        )
                    elif fn_start_re.match(t_line) is not None:
                        m_fn_in = fn_start_re.match(t_line)
                        mk_in = m_fn_in.group(1).strip() if (m_fn_in and m_fn_in.group(1).strip().startswith(("*", "\u2020", "\u2021"))) else "NOTE"
                        inline_fn_markers.append(mk_in)
                        page_footnote_map.setdefault(mk_in, t_line)
                    elif pending_cat_join:
                        current_slot_cat = f"{current_slot_cat} {t_line}".strip()
                    else:
                        slot_seq_num += 1
                        current_slot_cat = t_line
                        pending_cat_join = True

            cells_sidecar: list[dict[str, object]] = []
            html_tr_list: list[str] = []
            md_grid_lines: list[str] = []
            if header_parts:
                hdr_banner = " — ".join(header_parts)
                md_grid_lines.extend((f"{hdr_banner} | Option | Code", "--- | --- | ---"))
                html_tr_list.append(f'<tr><th colspan="3">{html.escape(hdr_banner)}</th></tr><tr><th>Slot</th><th>Option</th><th>Code</th></tr>')
                cells_sidecar.append(
                    {"row_idx": 0, "col_idx": 0, "row_span": 1, "col_span": 3, "content": hdr_banner, "clean_content": hdr_banner, "is_header": True, "spanned_from": None, "bbox_bps": asdict(tree_box)}
                )
                for cc_h in (1, 2):
                    cells_sidecar.append(
                        {"row_idx": 0, "col_idx": cc_h, "content": hdr_banner, "is_header": True, "spanned_from": [0, 0], "bbox_bps": asdict(tree_box)}
                    )
            else:
                md_grid_lines.extend(("Slot | Option | Code", "--- | --- | ---"))
                html_tr_list.append("<tr><th>Slot</th><th>Option</th><th>Code</th></tr>")
            row_cursor = 1

            codes_by_cat: dict[str, list[tuple[str, NormalizedBBoxBps]]] = {}
            for cat_lbl, opt_desc, code_tok, r_box, code_box in chute_rows:
                clean_opt, opt_refs = extract_token_callout_refs(opt_desc, policy=pol)
                all_callouts_tree.extend(opt_refs)
                inline_fn_markers.extend(o_ref.marker for o_ref in opt_refs)
                md_grid_lines.append(f"{cat_lbl} | {opt_desc} | {code_tok}")
                html_tr_list.append(f"<tr><td>{html.escape(cat_lbl)}</td><td>{html.escape(opt_desc)}</td><td>{html.escape(code_tok)}</td></tr>")
                for col_i, cell_val, clean_val, cb_use in ((0, cat_lbl, cat_lbl, r_box), (1, opt_desc, clean_opt, r_box), (2, code_tok, code_tok, code_box)):
                    cells_sidecar.append(
                        {"row_idx": row_cursor, "col_idx": col_i, "row_span": 1, "col_span": 1, "content": cell_val, "clean_content": clean_val, "is_header": False, "spanned_from": None, "bbox_bps": asdict(cb_use)}
                    )
                codes_by_cat.setdefault(cat_lbl, []).append((code_tok, code_box))
                row_cursor += 1

            md_tree = "\n".join(md_grid_lines)
            html_tree = "<table>" + "".join(html_tr_list) + "</table>"
            tree_words = spatial_idx.overlapping_words(tree_box) if spatial_idx is not None else [w for w in upright_words if boxes_overlap_bps(tree_box, w[1])]
            dw_tree, halos_tree, conf_cap_tree = evaluate_dual_witness_and_confusables(
                block_bbox=tree_box, optical_words=tree_words, native_spans=native_spans,
                text_layer_corrupt=text_layer_corrupt, effective_dpi=eff_dpi, policy=pol, spatial_idx=spatial_idx,
            )
            dw_tree_list, halos_tree_list = list(dw_tree), list(halos_tree)
            conf_cap_tree = flag_single_char_code_homoglyphs(
                tuple(codes_by_cat.values()), dw_tree_list, halos_tree_list, conf_cap_tree, pol
            )

            _, _, tree_facets, _ = facet_classifier_fn(
                header_and_caption_text=" ".join(header_parts),
                cells_grid=[[r[0], r[1], r[2]] for r in chute_rows],
                is_borderless_kv=False,
                force_option_codes=True,
                policy=pol,
            )
            uniq_fn_m = tuple(dict.fromkeys(inline_fn_markers))
            linked_fn_txts = [page_footnote_map[m] for m in uniq_fn_m if m in page_footnote_map]
            mean_tree_conf = sum(w[2] for w in tree_words) // len(tree_words) if tree_words else pol.default_table_conf_bps
            first_slot_lbl = chute_rows[0][0] if chute_rows else ""
            starts_at_slot_1 = bool(SLOT_ONE_HEADER_RE.match(first_slot_lbl) or any(SLOT_ONE_HEADER_RE.match(hp) for hp in header_parts))
            is_tree_cont = (not found_ord_title) and (not starts_at_slot_1) and (tree_box.y0_bps <= cont_max_y0)
            rec_tree = PdfSpatialAnchorRecord(
                anchor_id="", block_lexorank="", anchor_kind=PdfAnchorKind.PDF_ORDERING_BOX, bbox_bps=tree_box,
                optical_conf_bps=min(conf_cap_tree, mean_tree_conf), content_angle_cdeg=content_angle_cdeg, span_angle_cdeg=0,
                markdown_preview=md_tree, glyph_premise_sha256=compute_glyph_premise_sha256(md_tree, linked_fn_txts, policy=pol),
                row_count=row_cursor, col_count=3, has_merged_spans=bool(header_parts),
                primary_archetype=TableArchetypeHint.VARIANT_ORDERING_GRID,
                table_facets=tuple(dict.fromkeys([TableFacetTag.HAS_OPTION_CODES, *tree_facets])),
                continuation_candidate=is_tree_cont, footnote_markers=uniq_fn_m,
                unresolved_callout_markers=tuple(m for m in uniq_fn_m if m not in page_footnote_map),
                cross_ref_hints=tuple(dict.fromkeys(m.group(0).strip() for m in xref_re.finditer(md_tree))),
                watermark_flags=all_page_watermarks, dual_witness_conflicts=tuple(dict.fromkeys(dw_tree_list[:16])),
                amber_halo_spans=tuple(halos_tree_list), callout_refs=tuple(all_callouts_tree), html_table_preview=html_tree,
            )
            reconstructed_blocks.append(
                (rec_tree, {"cells": cells_sidecar, "ordering_layout_kind": "DROP_CHUTE_LEADER_TREE", "di_spans": merged_di_spans})
            )
            reconstructed_boxes.append(tree_box)
            page_has_ordering_ctx = True
            r_cursor = last_opt_r_idx + 1

    # Pass 1: Right-half column corridor (`x0_bps >= 4_300`)
    _extract_from_corridor([a for a in uncovered_atoms if a["box"].x0_bps >= 4_300], is_full_width_corridor=False)

    # Pass 2: Adaptive Left-half column corridor (`when right side has independent multi-char prose/CAD in the same Y-band`)
    rem_after_right = [a for a in uncovered_atoms if a["id"] not in used_atom_ids]
    spanning_v_dividers = [vx for vx, vy0, vy1 in v_rule_spans if 4_700 <= vx <= 5_850 and (vy1 - vy0) >= 3_200]
    left_x_cut = min(spanning_v_dividers) if spanning_v_dividers else 5_760
    left_margin_atoms = [a for a in rem_after_right if a["box"].x0_bps <= 1_600 and len(str(a["txt"]).strip()) >= 2]
    left_short_codes = [
        a
        for a in rem_after_right
        if 2_200 <= a["box"].x0_bps <= left_x_cut
        and a["box"].x1_bps <= left_x_cut
        and is_valid_option_code_token(str(a["txt"]).strip())
        and any(
            abs(((lm["box"].y0_bps + lm["box"].y1_bps) // 2) - ((a["box"].y0_bps + a["box"].y1_bps) // 2)) <= 85
            and a["box"].x0_bps >= lm["box"].x1_bps + 220
            for lm in left_margin_atoms
        )
    ]
    if len(left_short_codes) >= 2:
        lc_y0 = min(a["box"].y0_bps for a in left_short_codes) - 250
        lc_y1 = max(a["box"].y1_bps for a in left_short_codes) + 250
        right_multichar_cnt = sum(
            1
            for a in rem_after_right
            if a["box"].x0_bps >= left_x_cut - 10
            and lc_y0 <= a["box"].y0_bps <= lc_y1
            and len(str(a["txt"]).strip()) >= 4
            and not str(a["txt"]).strip().startswith(("x ", "X ", "- "))
        )
        if right_multichar_cnt >= 4:
            _extract_from_corridor([a for a in rem_after_right if a["box"].x1_bps <= left_x_cut], is_full_width_corridor=False)

    # Pass 3: Full-width residual corridor (`[0..10000]` over remaining unused atoms)
    _extract_from_corridor([a for a in uncovered_atoms if a["id"] not in used_atom_ids], is_full_width_corridor=True)

    if not reconstructed_blocks:
        return draft_blocks

    kept = [
        (rec_k, sc_k)
        for rec_k, sc_k in draft_blocks
        if not (
            rec_k.anchor_kind == PdfAnchorKind.PDF_PROSE_BLOCK
            and not rec_k.is_engineering_footnote
            and not rec_k.is_shared_legend
            and any(containment_in_padded_bps(rec_k.bbox_bps, ob, 40) >= 5_500 for ob in reconstructed_boxes)
        )
    ]
    return kept + reconstructed_blocks

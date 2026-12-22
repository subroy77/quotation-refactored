"""Declarative Table Archetype Classifier, `DI_TABLE` `rowSpan` Builder & Borderless-KV/Prose Extractor (`Q-S1P-08`).

Coordinates (`RULE-03`):
- [Row 2: System of Intelligence x Col 1/4: Pure Deterministic Adapter ACL]
- Is It a Sidecar?: NO (`0` sidecar containers; pure deterministic rectangular `DI_TABLE` + collinear tab/colon-KV
  and `PDF_PROSE_BLOCK` extractor driven `100%` by declarative `SupplyOpticalPolicyProfile`).
"""

from __future__ import annotations

from dataclasses import asdict
import html
from collections.abc import Sequence

from src.adapters.driven.catalog_ingestion.bps_text_and_witness import (
    DraftAnchorBlock,
    LEADER_CODE_ROW_RE,
    LEADER_FRAGMENT_RE,
    MODEL_FORMULA_ROOT_RE,
    PageSpatialIndex,
    ParsedParagraph,
    SLOT_ONE_HEADER_RE,
    ZERO_PADDED_OPT_CODE_RE,
    align_text_with_clean_vector_witness,
    boxes_overlap_bps,
    canonicalize_for_witness_compare,
    compute_glyph_premise_sha256,
    containment_in_padded_bps,
    containment_ratio_bps,
    evaluate_dual_witness_and_confusables,
    extract_di_spans,
    extract_token_callout_refs,
    flag_single_char_code_homoglyphs,
    infer_prose_heading_level,
    is_margin_stationery,
    is_valid_option_code_token,
    quantize_clockwise_polygon_and_angle,
    sanitize_and_shield_text,
    separated_by_spanning_rule,
    snap_box_to_vector_grid,
)
from src.adapters.driven.catalog_ingestion.optical_policy_loader import (
    get_compiled_policy_regex,
    load_cartridge_optical_policy,
)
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
from src.core.contexts.catalog_stewardship.ingestion.optical_metrology_policy import (
    SupplyOpticalPolicyProfile,
    get_bound_optical_policy,
)
from src.core.ports.driven.pdf_sandbox_ports import NativePdfTextSpanWitness, VectorGridHintsBps


def classify_table_archetype_and_facets(
    *,
    header_and_caption_text: str,
    cells_grid: Sequence[Sequence[str]],
    is_borderless_kv: bool = False,
    force_option_codes: bool = False,
    policy: SupplyOpticalPolicyProfile | None = None,
) -> tuple[PdfAnchorKind, TableArchetypeHint, tuple[TableFacetTag, ...], bool]:
    """2-Layer Structural Table Classifier driven `100%` by declarative `SupplyOpticalPolicyProfile` tokens."""
    if policy is not None:
        pol = policy
    else:
        try:
            pol = get_bound_optical_policy()
        except RuntimeError:
            pol = load_cartridge_optical_policy()
    facets: list[TableFacetTag] = [TableFacetTag.BORDERLESS_KEY_VALUE] if is_borderless_kv else []
    flat_text = " ".join(cell for row in cells_grid for cell in row)
    combined_up = f"{header_and_caption_text} {flat_text}".upper()

    ord_title_re = get_compiled_policy_regex(pol, "ord_title", pol.ordering_title_regex)
    num_slot_re = get_compiled_policy_regex(pol, "num_slot", pol.numbered_slot_header_regex)
    pt_rating_re = get_compiled_policy_regex(pol, "pt_rating", pol.pressure_temp_rating_regex)

    has_title_ordering = ord_title_re.search(header_and_caption_text) is not None
    has_caption_num_slot = num_slot_re.search(header_and_caption_text) is not None
    numbered_slot_rows = sum(1 for row in cells_grid if row and num_slot_re.match(row[0].strip()) is not None)
    short_code_cells = sum(
        1
        for row in cells_grid[1:]
        for cell in row[:2]
        if 1 <= len(cell.strip()) <= 4 and cell.strip().isalnum() and any(ch.isupper() or ch.isdigit() for ch in cell.strip())
    )

    code_tok_u = pol.ordering_code_hint_token.upper()
    right_code_rows = right_single_alpha_rows = right_zpad_rows = non_empty_data_rows = 0
    n_cols_grid = max((len(r) for r in cells_grid), default=0)
    col_distinct_code_rows = [0] * n_cols_grid
    col_prev_val = [""] * n_cols_grid
    col_repeat_streak = [0] * n_cols_grid

    for r_idx_c, row in enumerate(cells_grid):
        non_empty_cells = [c.strip() for c in row if c and c.strip()]
        if len(non_empty_cells) < 2:
            continue
        if (
            r_idx_c == 0
            and num_slot_re.match(non_empty_cells[0]) is None
            and any(h_tok in " ".join(non_empty_cells).upper() for h_tok in ("SIZE", "TYPE", "OPTION", "MATERIAL", "DESCRIPTION", code_tok_u))
        ):
            continue
        non_empty_data_rows += 1
        first_c, last_c = non_empty_cells[0], non_empty_cells[-1]
        if is_valid_option_code_token(last_c) and (any(ch.isalpha() for ch in first_c) or len(first_c) >= 2):
            right_code_rows += 1
            if len(last_c) == 1 and "A" <= last_c <= "Z":
                right_single_alpha_rows += 1
            elif ZERO_PADDED_OPT_CODE_RE.fullmatch(last_c) is not None:
                right_zpad_rows += 1
        for ci_chk in range(1, len(row)):
            cv = row[ci_chk].strip() if row[ci_chk] else ""
            if cv and cv == col_prev_val[ci_chk]:
                col_repeat_streak[ci_chk] += 1
            else:
                col_prev_val[ci_chk], col_repeat_streak[ci_chk] = cv, 1
            if cv and col_repeat_streak[ci_chk] <= 2 and is_valid_option_code_token(cv):
                col_distinct_code_rows[ci_chk] += 1

    max_subslot_code_rows = max(col_distinct_code_rows[1:], default=0)
    if force_option_codes or (
        not is_borderless_kv
        and (
            has_title_ordering
            or numbered_slot_rows >= 2
            or ((numbered_slot_rows >= 1 or has_caption_num_slot) and (right_code_rows >= 2 or max_subslot_code_rows >= 3))
            or (
                len(cells_grid) >= 3
                and right_code_rows >= 3
                and right_code_rows * 100 >= 60 * max(1, non_empty_data_rows)
                and (right_single_alpha_rows >= 2 or right_zpad_rows >= 2 or code_tok_u in combined_up)
            )
            or (len(cells_grid) >= 4 and short_code_cells >= 4 and code_tok_u in combined_up)
        )
    ):
        facets.append(TableFacetTag.HAS_OPTION_CODES)
    elif is_borderless_kv and has_title_ordering:
        facets.append(TableFacetTag.HAS_OPTION_CODES)

    if any(tok.upper() in combined_up for tok in pol.discrete_sku_header_tokens) and len(cells_grid) >= 2:
        facets.append(TableFacetTag.HAS_DISCRETE_SKUS)
    if pt_rating_re.search(combined_up):
        facets.append(TableFacetTag.HAS_PRESSURE_TEMP_RATINGS)
        if TableFacetTag.HAS_OPTION_CODES in facets and any(q.upper() in combined_up for q in pol.inline_pt_qualifier_tokens):
            facets.append(TableFacetTag.HAS_INLINE_PT_CONSTRAINTS)
    if any(tok.upper() in combined_up for tok in pol.dimensional_mm_tokens):
        facets.append(TableFacetTag.HAS_DIMENSIONAL_MM)

    is_pad_schedule = any(tok.upper() in combined_up for tok in pol.pad_mounting_tokens)
    first_r0 = cells_grid[0][0].strip() if (cells_grid and cells_grid[0] and cells_grid[0][0]) else ""
    first_r1 = cells_grid[1][0].strip() if (len(cells_grid) >= 2 and cells_grid[1] and cells_grid[1][0]) else ""
    has_model_root_r0 = bool(cells_grid) and any(
        MODEL_FORMULA_ROOT_RE.match(c.strip()) is not None for c in cells_grid[0] if c and c.strip()
    )
    starts_at_slot_1 = bool(
        has_model_root_r0
        or SLOT_ONE_HEADER_RE.match(first_r0)
        or (num_slot_re.match(first_r0) is None and SLOT_ONE_HEADER_RE.match(first_r1))
        or SLOT_ONE_HEADER_RE.match(header_and_caption_text.strip())
    )
    continuation_candidate = (
        (not has_title_ordering)
        and (not starts_at_slot_1)
        and (numbered_slot_rows >= 1 or has_caption_num_slot or right_single_alpha_rows >= 2 or right_zpad_rows >= 3)
    )
    uniq_facets = tuple(dict.fromkeys(facets))

    if TableFacetTag.HAS_OPTION_CODES in facets:
        return (PdfAnchorKind.PDF_ORDERING_BOX, TableArchetypeHint.VARIANT_ORDERING_GRID, uniq_facets, continuation_candidate)
    if is_pad_schedule and TableFacetTag.HAS_DIMENSIONAL_MM in facets:
        return (PdfAnchorKind.PDF_SPEC_TABLE, TableArchetypeHint.PAD_MOUNTING_SCHEDULE, uniq_facets, False)
    if TableFacetTag.HAS_DISCRETE_SKUS in facets and TableFacetTag.BORDERLESS_KEY_VALUE not in facets:
        return (PdfAnchorKind.PDF_SPEC_TABLE, TableArchetypeHint.DISCRETE_SKU_MATRIX, uniq_facets, False)
    if TableFacetTag.HAS_DIMENSIONAL_MM in facets and TableFacetTag.HAS_PRESSURE_TEMP_RATINGS not in facets:
        return (PdfAnchorKind.PDF_SPEC_TABLE, TableArchetypeHint.DIMENSIONAL_SCHEDULE, uniq_facets, False)
    return (PdfAnchorKind.PDF_SPEC_TABLE, TableArchetypeHint.PARAMETRIC_SPEC_MATRIX, uniq_facets, False)


def extract_di_tables(
    *,
    raw_tables: Sequence[dict[str, object]],
    all_parsed_paras: Sequence[ParsedParagraph],
    upright_words: list[tuple[str, NormalizedBBoxBps, int]],
    native_spans: Sequence[NativePdfTextSpanWitness],
    vector_grid_hints: VectorGridHintsBps,
    h_rule_spans: tuple[tuple[int, int, int], ...] = (),
    page_w: float | int,
    page_h: float | int,
    content_angle_cdeg: int,
    eff_dpi: int,
    text_layer_corrupt: bool,
    all_page_watermarks: tuple[str, ...],
    page_footnote_map: dict[str, str],
    pol: SupplyOpticalPolicyProfile,
    spatial_idx: PageSpatialIndex | None = None,
    is_landscape: bool = False,
) -> tuple[list[DraftAnchorBlock], list[NormalizedBBoxBps], list[tuple[NormalizedBBoxBps, str]]]:
    """Normalizes rectangular `tables[]` with `rowSpan/columnSpan`, top-slot header & in-grid qualifier binding."""
    ord_title_re = get_compiled_policy_regex(pol, "ord_title", pol.ordering_title_regex)
    num_slot_re = get_compiled_policy_regex(pol, "num_slot", pol.numbered_slot_header_regex)
    tbl_lbl_re = get_compiled_policy_regex(pol, "tbl_lbl", pol.table_label_regex)
    xref_re = get_compiled_policy_regex(pol, "xref", pol.cross_ref_regex)
    cont_max_y0 = 3_100 if is_landscape else 2_600

    draft_tables: list[DraftAnchorBlock] = []
    covered_boxes: list[NormalizedBBoxBps] = []
    covered_table_row0_headers: list[tuple[NormalizedBBoxBps, str]] = []
    claimed_qualifier_refs: set[str] = set()
    raw_tbl_boxes = [
        quantize_clockwise_polygon_and_angle(list((tbl_o.get("boundingRegions") or [{}])[0].get("polygon") or []), page_w, page_h, policy=pol)[0]
        for tbl_o in raw_tables
    ]

    for t_idx, tbl in enumerate(raw_tables):
        regs = list(tbl.get("boundingRegions") or [])
        t_box, t_ang = quantize_clockwise_polygon_and_angle(list(regs[0].get("polygon") or []) if regs else [], page_w, page_h, policy=pol)
        if text_layer_corrupt:
            t_box = snap_box_to_vector_grid(t_box, vector_grid_hints, snap_tol_bps=pol.vector_grid_snap_tol_bps)
        covered_boxes.append(t_box)

        r_cnt = max(1, int(tbl.get("rowCount") or 1))
        c_cnt = max(1, int(tbl.get("columnCount") or 1))
        grid_text = [["" for _ in range(c_cnt)] for _ in range(r_cnt)]
        md_grid = [["" for _ in range(c_cnt)] for _ in range(r_cnt)]
        spanned_cells_sidecar: list[dict[str, object]] = []
        has_spans = any_explicit_col_header = False
        table_callouts: list[TokenCalloutRef] = []
        used_markers: list[str] = []
        html_rows: list[list[str]] = [[] for _ in range(r_cnt)]
        occupied = [[False] * c_cnt for _ in range(r_cnt)]

        for cell in tbl.get("cells") or []:
            ri = max(0, min(r_cnt - 1, int(cell.get("rowIndex") or 0)))
            ci = max(0, min(c_cnt - 1, int(cell.get("columnIndex") or 0)))
            rs, cs = max(1, int(cell.get("rowSpan") or 1)), max(1, int(cell.get("columnSpan") or 1))
            is_col_header = str(cell.get("kind") or "") == "columnHeader"
            any_explicit_col_header = any_explicit_col_header or is_col_header
            has_spans = has_spans or (rs > 1 or cs > 1)

            c_regs = list(cell.get("boundingRegions") or [])
            c_poly = list(c_regs[0].get("polygon") or []) if c_regs else []
            c_box, _ = quantize_clockwise_polygon_and_angle(c_poly, page_w, page_h, policy=pol) if c_poly else (t_box, 0)
            if c_poly:
                t_box = NormalizedBBoxBps(
                    min(t_box.x0_bps, c_box.x0_bps), min(t_box.y0_bps, c_box.y0_bps),
                    max(t_box.x1_bps, c_box.x1_bps), max(t_box.y1_bps, c_box.y1_bps), t_box.poly8_bps,
                )

            c_words = spatial_idx.overlapping_words(c_box) if spatial_idx is not None else [w for w in upright_words if boxes_overlap_bps(c_box, w[1])]
            cell_word_boxes = [(wt, wb) for wt, wb, _wc in c_words]
            raw_cell_str = sanitize_and_shield_text(str(cell.get("content") or ""), policy=pol).strip()
            for wm in all_page_watermarks:
                if wm and wm in raw_cell_str and len(raw_cell_str) > len(wm):
                    raw_cell_str = raw_cell_str.replace(wm, "").strip()
            raw_cell_str = align_text_with_clean_vector_witness(
                raw_cell_str, c_box, native_spans, upright_words, text_layer_corrupt=text_layer_corrupt, pol=pol, spatial_idx=spatial_idx
            )
            clean_cell_str, c_refs = extract_token_callout_refs(raw_cell_str, cell_word_boxes, policy=pol)
            table_callouts.extend(c_refs)
            used_markers.extend(ref.marker for ref in c_refs)

            for dr in range(rs):
                for dc in range(cs):
                    rr, cc = ri + dr, ci + dc
                    if rr < r_cnt and cc < c_cnt:
                        cell_val = raw_cell_str if raw_cell_str else clean_cell_str
                        grid_text[rr][cc] = cell_val
                        md_grid[rr][cc] = cell_val if dc == 0 else ""
                        if dr > 0 or dc > 0:
                            occupied[rr][cc] = True
                            spanned_cells_sidecar.append(
                                {"row_idx": rr, "col_idx": cc, "content": raw_cell_str, "is_header": is_col_header, "spanned_from": [ri, ci], "bbox_bps": asdict(c_box)}
                            )
            spanned_cells_sidecar.append(
                {"row_idx": ri, "col_idx": ci, "row_span": rs, "col_span": cs, "content": raw_cell_str, "clean_content": clean_cell_str, "is_header": is_col_header, "spanned_from": None, "bbox_bps": asdict(c_box)}
            )
            if not occupied[ri][ci]:
                span_attrs = (f' rowspan="{rs}"' if rs > 1 else "") + (f' colspan="{cs}"' if cs > 1 else "")
                tag = "th" if is_col_header else "td"
                html_rows[ri].append(f"<{tag}{span_attrs}>{html.escape(raw_cell_str)}</{tag}>")

        caption_str = str(tbl.get("caption", {}).get("content") if isinstance(tbl.get("caption"), dict) else "")
        top_slot_hdr_cand: tuple[int, ParsedParagraph] | None = None
        for pp in all_parsed_paras:
            dy_cap = t_box.y0_bps - pp.box.y1_bps
            if -65 <= dy_cap <= pol.table_caption_max_gap_bps and pp.box.y0_bps < t_box.y0_bps + 35 and abs(pp.box.x0_bps - t_box.x0_bps) <= 2_500:
                caption_str = f"{caption_str} {pp.txt}".strip()
                if abs(pp.ang) < 300 and "\n" not in pp.txt and -65 <= dy_cap <= 220 and abs(pp.box.x0_bps - t_box.x0_bps) <= 450 and num_slot_re.match(pp.txt) is not None:
                    if top_slot_hdr_cand is None or abs(dy_cap) < top_slot_hdr_cand[0]:
                        top_slot_hdr_cand = (abs(dy_cap), pp)

        kind, primary_arch, t_facets, is_cont = classify_table_archetype_and_facets(
            header_and_caption_text=caption_str, cells_grid=grid_text, is_borderless_kv=False, policy=pol
        )

        extra_tbl_di_spans: list[dict[str, int]] = []
        row0_first = grid_text[0][0].strip() if (grid_text and grid_text[0]) else ""
        if (
            kind == PdfAnchorKind.PDF_ORDERING_BOX
            and top_slot_hdr_cand is not None
            and num_slot_re.match(row0_first) is None
            and ord_title_re.search(row0_first) is None
        ):
            sh_pp = top_slot_hdr_cand[1]
            sh_txt = align_text_with_clean_vector_witness(
                sh_pp.txt, sh_pp.box, native_spans, upright_words, text_layer_corrupt=text_layer_corrupt, pol=pol, spatial_idx=spatial_idx
            )
            for sc_entry in spanned_cells_sidecar:
                sc_entry["row_idx"] = int(sc_entry["row_idx"]) + 1
                sf_prev = sc_entry.get("spanned_from")
                if isinstance(sf_prev, list) and len(sf_prev) == 2:
                    sc_entry["spanned_from"] = [int(sf_prev[0]) + 1, int(sf_prev[1])]
            prepended_cells: list[dict[str, object]] = [
                {"row_idx": 0, "col_idx": 0, "row_span": 1, "col_span": c_cnt, "content": sh_txt, "clean_content": sh_txt, "is_header": True, "spanned_from": None, "bbox_bps": asdict(sh_pp.box)}
            ]
            for cc_sh in range(1, c_cnt):
                prepended_cells.append({"row_idx": 0, "col_idx": cc_sh, "content": sh_txt, "is_header": True, "spanned_from": [0, 0], "bbox_bps": asdict(sh_pp.box)})
            spanned_cells_sidecar = prepended_cells + spanned_cells_sidecar
            grid_text = [[sh_txt] + ["" for _ in range(c_cnt - 1)]] + grid_text
            md_grid = [[sh_txt] + ["" for _ in range(c_cnt - 1)]] + md_grid
            sh_colspan = f' colspan="{c_cnt}"' if c_cnt > 1 else ""
            html_rows = [[f"<th{sh_colspan}>{html.escape(sh_txt)}</th>"]] + html_rows
            r_cnt += 1
            has_spans = has_spans or (c_cnt > 1)
            t_box = NormalizedBBoxBps(
                min(t_box.x0_bps, sh_pp.box.x0_bps), min(t_box.y0_bps, sh_pp.box.y0_bps),
                max(t_box.x1_bps, sh_pp.box.x1_bps), max(t_box.y1_bps, sh_pp.box.y1_bps), t_box.poly8_bps,
            )
            covered_boxes.append(sh_pp.box)
            extra_tbl_di_spans.extend(sh_pp.spans)
            if SLOT_ONE_HEADER_RE.match(sh_txt):
                is_cont = False

        attached_fn_refs: set[str] = set()
        prepended_slot_hdr = len(extra_tbl_di_spans) > 0

        def _attach_qualifier_row(q_pp: ParsedParagraph) -> None:
            nonlocal r_cnt, has_spans, t_box
            q_txt = align_text_with_clean_vector_witness(
                q_pp.txt, q_pp.box, native_spans, upright_words, text_layer_corrupt=text_layer_corrupt, pol=pol, spatial_idx=spatial_idx
            )
            spanned_cells_sidecar.append(
                {"row_idx": r_cnt, "col_idx": 0, "row_span": 1, "col_span": c_cnt, "content": q_txt, "clean_content": q_txt, "is_header": False, "spanned_from": None, "bbox_bps": asdict(q_pp.box)}
            )
            for cc_q in range(1, c_cnt):
                spanned_cells_sidecar.append(
                    {"row_idx": r_cnt, "col_idx": cc_q, "content": q_txt, "is_header": False, "spanned_from": [r_cnt, 0], "bbox_bps": asdict(q_pp.box)}
                )
            grid_text.append([q_txt] + ["" for _ in range(c_cnt - 1)])
            md_grid.append([q_txt] + ["" for _ in range(c_cnt - 1)])
            q_colspan = f' colspan="{c_cnt}"' if c_cnt > 1 else ""
            html_rows.append([f"<td{q_colspan}>{html.escape(q_txt)}</td>"])
            r_cnt += 1
            has_spans = has_spans or (c_cnt > 1)
            t_box = NormalizedBBoxBps(
                min(t_box.x0_bps, q_pp.box.x0_bps), min(t_box.y0_bps, q_pp.box.y0_bps),
                max(t_box.x1_bps, q_pp.box.x1_bps), max(t_box.y1_bps, q_pp.box.y1_bps), t_box.poly8_bps,
            )
            covered_boxes.append(q_pp.box)
            extra_tbl_di_spans.extend(q_pp.spans)
            attached_fn_refs.add(q_pp.src_ref)
            claimed_qualifier_refs.add(q_pp.src_ref)
            if q_pp.fn_marker:
                used_markers.append(q_pp.fn_marker)
                page_footnote_map[q_pp.fn_marker] = q_txt

        for pp_side in all_parsed_paras:
            if (
                not pp_side.is_fn
                or pp_side.src_ref in claimed_qualifier_refs
                or pp_side.role == "pageFooter"
                or pp_side.box.y0_bps >= 8_800
                or len(pp_side.txt) > 160
                or containment_in_padded_bps(pp_side.box, t_box, 25) >= 6_000
                or any(boxes_overlap_bps(pp_side.box, ob) for idx_o, ob in enumerate(raw_tbl_boxes) if idx_o != t_idx)
            ):
                continue
            if (
                pp_side.box.y0_bps >= t_box.y0_bps - 45
                and pp_side.box.y1_bps <= t_box.y1_bps + 45
                and 0 <= (t_box.x0_bps - pp_side.box.x1_bps) <= 1_250
                and not any(
                    not op.is_fn
                    and op.role not in ("pageHeader", "pageFooter", "pageNumber")
                    and op.box.x1_bps <= t_box.x0_bps - 30
                    and max(op.box.y0_bps, t_box.y0_bps) < min(op.box.y1_bps, t_box.y1_bps)
                    for op in all_parsed_paras
                )
            ):
                _attach_qualifier_row(pp_side)

        for pp_bot in all_parsed_paras:
            if (
                not pp_bot.is_fn
                or pp_bot.src_ref in claimed_qualifier_refs
                or pp_bot.role == "pageFooter"
                or pp_bot.box.y0_bps >= 8_650
                or len(pp_bot.txt) > 160
                or ord_title_re.search(pp_bot.txt) is not None
                or containment_in_padded_bps(pp_bot.box, t_box, 25) >= 6_000
                or any(boxes_overlap_bps(pp_bot.box, ob) for idx_o, ob in enumerate(raw_tbl_boxes) if idx_o != t_idx)
            ):
                continue
            dy_bot = pp_bot.box.y0_bps - t_box.y1_bps
            horiz_match = max(pp_bot.box.x0_bps, t_box.x0_bps) < min(pp_bot.box.x1_bps, t_box.x1_bps) and pp_bot.box.x0_bps >= t_box.x0_bps - 120
            has_closing_h_rule = any(
                (pp_bot.box.y1_bps - 35) <= hy <= (pp_bot.box.y1_bps + 85)
                and hx0 <= pp_bot.box.x0_bps + 140
                and hx1 >= pp_bot.box.x1_bps - 140
                for hy, hx0, hx1 in h_rule_spans
            )
            if -25 <= dy_bot <= 155 and horiz_match and (pp_bot.fn_marker in used_markers or (pp_bot.fn_marker == "NOTE" and has_closing_h_rule)):
                _attach_qualifier_row(pp_bot)

        if attached_fn_refs or prepended_slot_hdr:
            if attached_fn_refs:
                t_box = snap_box_to_vector_grid(t_box, vector_grid_hints, snap_tol_bps=pol.vector_grid_snap_tol_bps)
            _, primary_arch, t_facets, refreshed_cont = classify_table_archetype_and_facets(
                header_and_caption_text=caption_str, cells_grid=grid_text, is_borderless_kv=False, policy=pol
            )
            is_cont = is_cont and refreshed_cont
        is_cont = is_cont and (t_box.y0_bps <= cont_max_y0)

        covered_boxes.append(t_box)
        if grid_text and grid_text[0] and grid_text[0][0].strip():
            covered_table_row0_headers.append((t_box, canonicalize_for_witness_compare(grid_text[0][0], policy=pol)))

        md_lines = [" | ".join(r) for r in md_grid]
        md_preview = (
            f"{md_lines[0]}\n{' | '.join('---' for _ in range(c_cnt))}\n" + "\n".join(md_lines[1:])
            if (len(md_lines) >= 2 and any_explicit_col_header and not is_cont)
            else "\n".join(md_lines)
        )
        html_preview = "<table>" + "".join(f"<tr>{''.join(r)}</tr>" for r in html_rows if r) + "</table>"
        lbl_m = tbl_lbl_re.search(f"{caption_str} {md_preview[:200]}")
        table_label = f"TABLE_{lbl_m.group(1).upper()}" if lbl_m else None
        cross_refs = tuple(dict.fromkeys(m.group(0).strip() for m in xref_re.finditer(md_preview)))

        tbl_words = spatial_idx.overlapping_words(t_box) if spatial_idx is not None else [w for w in upright_words if boxes_overlap_bps(t_box, w[1])]
        dw_conflicts, halos, conf_cap = evaluate_dual_witness_and_confusables(
            block_bbox=t_box, optical_words=tbl_words, native_spans=native_spans,
            text_layer_corrupt=text_layer_corrupt, effective_dpi=eff_dpi, policy=pol, spatial_idx=spatial_idx,
        )
        dw_list, halos_list = list(dw_conflicts), list(halos)

        root_cells = [c for c in spanned_cells_sidecar if isinstance(c, dict) and c.get("spanned_from") is None and not c.get("is_header")]
        col_groups: list[list[tuple[str, NormalizedBBoxBps]]] = []
        for col_check_idx in range(c_cnt):
            grp: list[tuple[str, NormalizedBBoxBps]] = []
            for ce in root_cells:
                if int(ce.get("col_idx", -1)) == col_check_idx and int(ce.get("col_span", 1)) == 1:
                    val_s = str(ce.get("clean_content") or ce.get("content") or "").strip()
                    cb_d = ce.get("bbox_bps") or {}
                    grp.append(
                        (
                            val_s,
                            NormalizedBBoxBps(
                                int(cb_d.get("x0_bps", t_box.x0_bps)), int(cb_d.get("y0_bps", t_box.y0_bps)),
                                int(cb_d.get("x1_bps", t_box.x1_bps)), int(cb_d.get("y1_bps", t_box.y1_bps)),
                            ),
                        )
                    )
            if grp:
                col_groups.append(grp)
        conf_cap = flag_single_char_code_homoglyphs(col_groups, dw_list, halos_list, conf_cap, pol)

        mean_word_conf = sum(w[2] for w in tbl_words) // len(tbl_words) if tbl_words else pol.default_table_conf_bps
        uniq_markers = tuple(dict.fromkeys(used_markers))
        linked_fns = [page_footnote_map[m] for m in uniq_markers if m in page_footnote_map]
        draft_tables.append(
            (
                PdfSpatialAnchorRecord(
                    anchor_id="", block_lexorank="", anchor_kind=kind, bbox_bps=t_box,
                    optical_conf_bps=min(conf_cap, mean_word_conf), content_angle_cdeg=content_angle_cdeg, span_angle_cdeg=t_ang,
                    markdown_preview=md_preview, glyph_premise_sha256=compute_glyph_premise_sha256(md_preview, linked_fns, policy=pol),
                    row_count=r_cnt, col_count=c_cnt, has_merged_spans=has_spans, primary_archetype=primary_arch,
                    table_facets=t_facets, table_label=table_label, continuation_candidate=is_cont,
                    footnote_markers=uniq_markers, unresolved_callout_markers=tuple(m for m in uniq_markers if m not in page_footnote_map),
                    cross_ref_hints=cross_refs, watermark_flags=all_page_watermarks,
                    dual_witness_conflicts=tuple(dict.fromkeys(dw_list[:16])), amber_halo_spans=tuple(halos_list),
                    callout_refs=tuple(table_callouts), html_table_preview=html_preview,
                ),
                {"cells": spanned_cells_sidecar, "di_source_ref": f"tables[{t_idx}]", "di_spans": extra_tbl_di_spans + extract_di_spans(tbl)},
            )
        )
    return draft_tables, covered_boxes, covered_table_row0_headers


def extract_prose_and_borderless_kv(
    *,
    all_parsed_paras: Sequence[ParsedParagraph],
    covered_boxes: Sequence[NormalizedBBoxBps],
    covered_table_row0_headers: Sequence[tuple[NormalizedBBoxBps, str]],
    upright_words: list[tuple[str, NormalizedBBoxBps, int]],
    native_spans: Sequence[NativePdfTextSpanWitness],
    h_rule_spans: tuple[tuple[int, int, int], ...],
    v_rule_spans: tuple[tuple[int, int, int], ...],
    content_angle_cdeg: int,
    eff_dpi: int,
    text_layer_corrupt: bool,
    all_page_watermarks: tuple[str, ...],
    page_footnote_map: dict[str, str],
    pol: SupplyOpticalPolicyProfile,
    page_body_h_bps: int = 140,
    spatial_idx: PageSpatialIndex | None = None,
    is_landscape: bool = False,
    divert_vertical_spans_to_figure_callout: bool = True,
) -> tuple[list[DraftAnchorBlock], list[NormalizedBBoxBps]]:
    """Coalesces tab-aligned `Key : Value` & borderless KV blocks while emitting `PDF_PROSE_BLOCK`s."""
    fn_start_re = get_compiled_policy_regex(pol, "fn_start", pol.footnote_line_start_regex)
    tbl_lbl_re = get_compiled_policy_regex(pol, "tbl_lbl", pol.table_label_regex)
    xref_re = get_compiled_policy_regex(pol, "xref", pol.cross_ref_regex)
    legend_re = get_compiled_policy_regex(pol, "legend_eq", pol.legend_equation_regex)
    colon_kv_re = get_compiled_policy_regex(pol, "colon_kv", pol.colon_kv_line_regex)

    section_heading_boxes: list[NormalizedBBoxBps] = []
    staged_body_paras: list[dict[str, object]] = []
    for pp in all_parsed_paras:
        if not pp.is_fn and is_margin_stationery(pp.txt, pp.box, is_landscape=is_landscape, role=pp.role):
            continue
        eff_role = "body" if pp.txt.lstrip().startswith(":") else pp.role
        if eff_role in ("sectionHeading", "title"):
            section_heading_boxes.append(pp.box)
        if any(containment_ratio_bps(pp.box, tb) >= 6_000 for tb in covered_boxes):
            continue
        if "\n" not in pp.txt and covered_table_row0_headers:
            p_canon_r0 = canonicalize_for_witness_compare(pp.txt, policy=pol)
            if p_canon_r0 and any(
                p_canon_r0 == r0_c
                and max(tb_h.x0_bps, pp.box.x0_bps) < min(tb_h.x1_bps, pp.box.x1_bps)
                and pp.box.y0_bps <= tb_h.y0_bps + 240
                and pp.box.y1_bps >= tb_h.y0_bps - 90
                for tb_h, r0_c in covered_table_row0_headers
            ):
                continue
        if all_page_watermarks and any(pp.txt.upper() == wm.upper() for wm in all_page_watermarks):
            continue
        staged_body_paras.append(
            {"txt": pp.txt, "box": pp.box, "ang": pp.ang, "role": eff_role, "src_ref": pp.src_ref, "spans": list(pp.spans)}
        )

    def _same_h_line(ba: NormalizedBBoxBps, bb: NormalizedBBoxBps) -> bool:
        if ba.height_bps > 280 or bb.height_bps > 280:
            return False
        ov_y = max(0, min(ba.y1_bps, bb.y1_bps) - max(ba.y0_bps, bb.y0_bps))
        return abs(((ba.y0_bps + ba.y1_bps) // 2) - ((bb.y0_bps + bb.y1_bps) // 2)) <= 75 or (
            ov_y * 100 >= 50 * max(1, min(ba.height_bps, bb.height_bps))
        )

    if len(staged_body_paras) >= 2:
        colon_value_boxes = [
            it["box"]
            for it in staged_body_paras
            if abs(int(it["ang"])) < 300 and "\n" not in str(it["txt"]) and str(it["txt"]).lstrip().startswith(":")
        ]

        def _is_kv_line_candidate(it: dict[str, object]) -> bool:
            if abs(int(it["ang"])) >= 300 or "\n" in str(it["txt"]):
                return False
            t_s = str(it["txt"]).strip()
            if t_s.startswith(":") or it["role"] not in ("sectionHeading", "title"):
                return True
            return (
                ":" not in t_s
                and 1 <= len(t_s) <= 44
                and any(
                    _same_h_line(it["box"], cb)
                    and cb.x0_bps > it["box"].x0_bps
                    and not separated_by_spanning_rule(it["box"], cb, h_rule_spans, v_rule_spans)
                    for cb in colon_value_boxes
                )
            )

        eligible = [it for it in staged_body_paras if _is_kv_line_candidate(it)]
        passthrough = [it for it in staged_body_paras if not _is_kv_line_candidate(it)]
        eligible.sort(key=lambda it: ((it["box"].y0_bps + it["box"].y1_bps) // 2, it["box"].x0_bps))
        line_clusters: list[list[dict[str, object]]] = []
        for item_u in eligible:
            for lc in reversed(line_clusters[-4:]):
                if any(_same_h_line(prev_u["box"], item_u["box"]) and not separated_by_spanning_rule(prev_u["box"], item_u["box"], h_rule_spans, v_rule_spans) for prev_u in lc):
                    lc.append(item_u)
                    break
            else:
                line_clusters.append([item_u])

        merged_line_paras: list[dict[str, object]] = list(passthrough)
        for lc in line_clusters:
            lc.sort(key=lambda it: it["box"].x0_bps)
            idx_sp = 0
            while idx_sp < len(lc):
                cur_p = {**lc[idx_sp], "spans": list(lc[idx_sp]["spans"])}
                while idx_sp + 1 < len(lc):
                    nxt_p = lc[idx_sp + 1]
                    if separated_by_spanning_rule(cur_p["box"], nxt_p["box"], h_rule_spans, v_rule_spans):
                        break
                    gap_x = nxt_p["box"].x0_bps - cur_p["box"].x1_bps
                    if gap_x < -120 or gap_x > 5_600:
                        break
                    lt, rt = str(cur_p["txt"]).strip(), str(nxt_p["txt"]).strip()
                    is_tab_kv_join = (
                        (":" not in lt and 1 <= len(lt) <= 44 and rt.startswith(":"))
                        or (lt.endswith(":") and gap_x <= 1_800)
                        or (colon_kv_re.match(lt) is not None and gap_x <= 140 and ":" not in rt)
                    )
                    is_leader_join = bool(LEADER_FRAGMENT_RE.search(lt) or LEADER_FRAGMENT_RE.search(rt))
                    is_split_word = gap_x <= 25 and len(lt) >= 3 and len(rt) >= 3 and lt[-1].isalpha() and rt[0].islower()
                    if not (is_tab_kv_join or is_leader_join or is_split_word):
                        break
                    if gap_x <= 25 and len(lt) >= 4 and len(rt) >= 4 and lt[-2:].lower() == rt[:2].lower() and rt[:2].isalpha():
                        joined_txt = f"{lt}{rt[2:]}"
                    elif is_split_word and not rt.startswith(":"):
                        joined_txt = f"{lt}{rt}"
                    else:
                        joined_txt = f"{lt} {rt}".strip()
                    cb_a, cb_b = cur_p["box"], nxt_p["box"]
                    cur_p["txt"] = joined_txt
                    if is_tab_kv_join:
                        cur_p["role"] = "body"
                    cur_p["box"] = NormalizedBBoxBps(min(cb_a.x0_bps, cb_b.x0_bps), min(cb_a.y0_bps, cb_b.y0_bps), max(cb_a.x1_bps, cb_b.x1_bps), max(cb_a.y1_bps, cb_b.y1_bps))
                    cur_p["spans"].extend(nxt_p["spans"])
                    idx_sp += 1
                merged_line_paras.append(cur_p)
                idx_sp += 1
        half_split_x = max(4_500, min(5_200, (pol.column_band_width_bps * 14) // 10))
        narrow_xs = sorted(it["box"].x0_bps for it in merged_line_paras if it["box"].width_bps <= 3_400)
        x_bands: list[list[int]] = []
        for x_val in narrow_xs:
            if x_bands and (x_val - x_bands[-1][-1]) <= 650:
                x_bands[-1].append(x_val)
            else:
                x_bands.append([x_val])
        multi_col_anchors = [sum(b) // len(b) for b in x_bands if len(b) >= 2]
        if len(multi_col_anchors) >= 3:
            merged_line_paras.sort(
                key=lambda it: (
                    min(range(len(multi_col_anchors)), key=lambda ci: abs(it["box"].x0_bps - multi_col_anchors[ci]))
                    if it["box"].width_bps <= 4_200
                    else 0,
                    it["box"].y0_bps,
                    it["box"].x0_bps,
                )
            )
        else:
            merged_line_paras.sort(key=lambda it: (0 if it["box"].x0_bps < half_split_x else 1, it["box"].y0_bps, it["box"].x0_bps))
        staged_body_paras = merged_line_paras

    out_blocks: list[DraftAnchorBlock] = []
    kv_buffer: list[tuple[str, NormalizedBBoxBps, list[dict[str, int]]]] = []

    def _emit_para(p_txt: str, p_box: NormalizedBBoxBps, p_ang: int, *, di_source_ref: str | None = None, di_spans: list[dict[str, int]] | None = None, para_role: str = "body") -> None:
        p_txt = align_text_with_clean_vector_witness(
            p_txt, p_box, native_spans, upright_words, text_layer_corrupt=text_layer_corrupt, pol=pol, spatial_idx=spatial_idx
        )
        is_vertical_callout = (
            divert_vertical_spans_to_figure_callout
            and 7_500 <= abs(p_ang) <= 10_500
        )
        fn_m = fn_start_re.match(p_txt)
        is_fn = fn_m is not None
        fn_markers = (((fn_m.group(1).strip() if fn_m.group(1).strip().startswith(("*", "\u2020", "\u2021")) else "NOTE"),) if fn_m else ())
        is_legend = sum(1 for ln in p_txt.splitlines() if legend_re.match(ln)) >= 2 or (legend_re.match(p_txt) is not None and len(p_txt) <= 120)
        lbl_m = tbl_lbl_re.search(p_txt)
        t_lbl = f"TABLE_{lbl_m.group(1).upper()}" if lbl_m and len(p_txt) <= 90 else None
        p_words = spatial_idx.overlapping_words(p_box) if spatial_idx is not None else [w for w in upright_words if boxes_overlap_bps(p_box, w[1])]
        dw_c, p_halos, c_cap = evaluate_dual_witness_and_confusables(
            block_bbox=p_box, optical_words=p_words, native_spans=native_spans,
            text_layer_corrupt=text_layer_corrupt, effective_dpi=eff_dpi, policy=pol, spatial_idx=spatial_idx,
        )
        _, p_callouts = extract_token_callout_refs(p_txt, [(w[0], w[1]) for w in p_words], policy=pol)
        used_m = tuple(dict.fromkeys(c.marker for c in p_callouts))
        mean_c = sum(w[2] for w in p_words) // len(p_words) if p_words else pol.default_prose_conf_bps
        h_lvl = infer_prose_heading_level(
            p_txt=p_txt, p_box=p_box, p_words=p_words, page_body_h_bps=page_body_h_bps,
            para_role=para_role, is_fn=is_fn, is_legend=is_legend, is_vertical_callout=is_vertical_callout,
        )
        meta: dict[str, object] = {"para_role": para_role}
        if di_source_ref:
            meta["di_source_ref"] = di_source_ref
        if di_spans:
            meta["di_spans"] = di_spans
        out_blocks.append(
            (
                PdfSpatialAnchorRecord(
                    anchor_id="", block_lexorank="",
                    anchor_kind=PdfAnchorKind.PDF_FIGURE_CALLOUT if is_vertical_callout else PdfAnchorKind.PDF_PROSE_BLOCK,
                    bbox_bps=p_box, optical_conf_bps=min(c_cap, mean_c),
                    content_angle_cdeg=content_angle_cdeg, span_angle_cdeg=p_ang,
                    markdown_preview=p_txt, glyph_premise_sha256=compute_glyph_premise_sha256(p_txt, policy=pol),
                    table_label=t_lbl, is_engineering_footnote=is_fn, is_shared_legend=is_legend,
                    footnote_markers=fn_markers if is_fn else used_m,
                    unresolved_callout_markers=tuple(m for m in used_m if m not in page_footnote_map) if not is_fn else (),
                    cross_ref_hints=tuple(dict.fromkeys(m.group(0).strip() for m in xref_re.finditer(p_txt))),
                    watermark_flags=all_page_watermarks, dual_witness_conflicts=dw_c,
                    amber_halo_spans=p_halos, callout_refs=p_callouts, heading_level=h_lvl,
                ),
                meta,
            )
        )

    def _flush_kv() -> None:
        if len(kv_buffer) >= pol.borderless_kv_min_rows:
            u_box = NormalizedBBoxBps(
                min(b.x0_bps for _, b, _ in kv_buffer), min(b.y0_bps for _, b, _ in kv_buffer),
                max(b.x1_bps for _, b, _ in kv_buffer), max(b.y1_bps for _, b, _ in kv_buffer),
            )
            rows_kv = [[part.strip() for part in ln.split(":", 1)] for ln, _, _ in kv_buffer]
            merged_kv_spans = [sp for _, _, sp_list in kv_buffer for sp in sp_list]
            kind_kv, arch_kv, facets_kv, _ = classify_table_archetype_and_facets(header_and_caption_text="", cells_grid=rows_kv, is_borderless_kv=True, policy=pol)
            md_kv = "\n".join(f"{r[0]} | {r[1]}" for r in rows_kv if len(r) == 2)
            out_blocks.append(
                (
                    PdfSpatialAnchorRecord(
                        anchor_id="", block_lexorank="", anchor_kind=kind_kv, bbox_bps=u_box,
                        optical_conf_bps=pol.default_kv_conf_bps, content_angle_cdeg=content_angle_cdeg, span_angle_cdeg=0,
                        markdown_preview=md_kv, glyph_premise_sha256=compute_glyph_premise_sha256(md_kv, policy=pol),
                        row_count=len(rows_kv), col_count=2, primary_archetype=arch_kv, table_facets=facets_kv,
                        watermark_flags=all_page_watermarks,
                    ),
                    {"borderless_kv_rows": rows_kv, "di_spans": merged_kv_spans},
                )
            )
            kv_buffer.clear()
            return
        for ln_txt, ln_box, ln_spans in kv_buffer:
            _emit_para(ln_txt, ln_box, 0, di_spans=ln_spans)
        kv_buffer.clear()

    for idx_bp, bp in enumerate(staged_body_paras):
        p_txt, p_box, p_ang, p_role, p_ref, p_spans = str(bp["txt"]), bp["box"], int(bp["ang"]), str(bp["role"]), str(bp["src_ref"]), list(bp["spans"])
        if colon_kv_re.match(p_txt) and "\n" not in p_txt and abs(p_ang) < 300:
            kv_buffer.append((p_txt, p_box, p_spans))
            continue
        if kv_buffer and "\n" not in p_txt and abs(p_ang) < 300 and p_role not in ("sectionHeading", "title") and fn_start_re.match(p_txt) is None and LEADER_CODE_ROW_RE.match(p_txt) is None:
            prev_kv_txt, prev_kv_box, prev_kv_spans = kv_buffer[-1]
            dy_kv = p_box.y0_bps - prev_kv_box.y1_bps
            same_col = abs(p_box.x0_bps - prev_kv_box.x0_bps) <= 4_200 and not separated_by_spanning_rule(prev_kv_box, p_box, h_rule_spans, v_rule_spans)
            if same_col and p_txt.lstrip().startswith(":") and len(p_txt.lstrip()) >= 2 and -40 <= dy_kv <= 240:
                extra_val = p_txt.lstrip()[1:].strip()
                if extra_val:
                    kv_buffer[-1] = (
                        f"{prev_kv_txt}; {extra_val}",
                        NormalizedBBoxBps(min(prev_kv_box.x0_bps, p_box.x0_bps), min(prev_kv_box.y0_bps, p_box.y0_bps), max(prev_kv_box.x1_bps, p_box.x1_bps), max(prev_kv_box.y1_bps, p_box.y1_bps)),
                        prev_kv_spans + p_spans,
                    )
                    continue
            elif same_col and ":" not in p_txt and -35 <= dy_kv <= 170:
                is_indented = p_box.x0_bps >= prev_kv_box.x0_bps + 800 and len(p_txt) <= 58
                next_is_kv = (
                    idx_bp + 1 < len(staged_body_paras)
                    and colon_kv_re.match(str(staged_body_paras[idx_bp + 1]["txt"])) is not None
                    and abs(staged_body_paras[idx_bp + 1]["box"].x0_bps - prev_kv_box.x0_bps) <= 180
                    and -30 <= (staged_body_paras[idx_bp + 1]["box"].y0_bps - p_box.y1_bps) <= 250
                )
                is_sandwiched = next_is_kv and abs(p_box.x0_bps - prev_kv_box.x0_bps) <= 130 and len(p_txt) <= 28 and len(p_txt.split()) <= 3
                if is_indented or is_sandwiched:
                    if is_indented:
                        new_kv_line = f"{prev_kv_txt} {p_txt}"
                    else:
                        k_part, v_part = prev_kv_txt.split(":", 1)
                        new_kv_line = f"{k_part.strip()} : {v_part.strip()} {p_txt}" if p_txt.startswith("(") else f"{k_part.strip()} {p_txt} : {v_part.strip()}"
                    kv_buffer[-1] = (
                        new_kv_line,
                        NormalizedBBoxBps(min(prev_kv_box.x0_bps, p_box.x0_bps), min(prev_kv_box.y0_bps, p_box.y0_bps), max(prev_kv_box.x1_bps, p_box.x1_bps), max(prev_kv_box.y1_bps, p_box.y1_bps)),
                        prev_kv_spans + p_spans,
                    )
                    continue
        if kv_buffer:
            _flush_kv()
        _emit_para(p_txt, p_box, p_ang, di_source_ref=p_ref, di_spans=p_spans, para_role=p_role)
    if kv_buffer:
        _flush_kv()
    return out_blocks, section_heading_boxes

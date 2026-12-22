"""Pre-`NFKC` Metrology Shield, OEM-Neutral Stationery/Code Guards, Cap-Height Headings & Dual-Witness (`Q-S1P-06, 08`).

Coordinates (`RULE-03`):
- [Row 2: System of Intelligence + Row 5: System of Compliance x Col 1/4: Pure Deterministic Adapter ACL]
- Is It a Sidecar?: NO (`0` sidecar containers; pure deterministic metrology shield, `(theta, n)` tilted watermark reassembler,
  modal cap-height `heading_level` classifier, & `Optical x Vector` Dual-Witness verifier with `0` tenant strings).
"""

from __future__ import annotations

import hashlib
import math
import re
from typing import Sequence

from src.adapters.driven.catalog_ingestion.bps_spatial_index import (
    DraftAnchorBlock,
    PageSpatialIndex,
    ParsedParagraph,
    box_iou_bps,
    boxes_overlap_bps,
    boxes_overlap_padded_bps,
    containment_in_padded_bps,
    containment_ratio_bps,
    extract_di_spans,
    format_dense_block_lexorank,
    quantize_clockwise_polygon_and_angle,
    resolve_2d_rule_spans,
    separated_by_spanning_rule,
    snap_box_to_vector_grid,
)
from src.adapters.driven.catalog_ingestion.optical_policy_loader import (
    get_compiled_policy_regex,
    load_cartridge_optical_policy,
)
from src.core.contexts.catalog_stewardship.ingestion.pdf_pathology_policy import shield_scientific_degrees_and_cryo_minus
from src.core.contexts.catalog_stewardship.ingestion.spatial_anchors import (
    SubWordAmberHaloSpan,
    TokenCalloutRef,
)
from src.core.shared_kernel.spatial import (
    BPS_MAX,
    CalloutMarkerPosition,
    NormalizedBBoxBps,
)
from src.core.contexts.catalog_stewardship.ingestion.optical_metrology_policy import SupplyOpticalPolicyProfile
from src.core.ports.driven.pdf_sandbox_ports import NativePdfTextSpanWitness

__all__ = [
    "BULLET_PREFIXES",
    "DraftAnchorBlock",
    "ENGINEERING_FOOTER_CUE_RE",
    "LEADER_CODE_ROW_RE",
    "LEADER_FRAGMENT_RE",
    "MODEL_FORMULA_ROOT_RE",
    "NON_OPTION_SHORT_TOKENS",
    "PageSpatialIndex",
    "ParsedParagraph",
    "SHORT_UPPER_CODE_RE",
    "SLOT_ONE_HEADER_RE",
    "STANDALONE_PAGE_NUM_RE",
    "ZERO_PADDED_OPT_CODE_RE",
    "align_text_with_clean_vector_witness",
    "box_iou_bps",
    "boxes_overlap_bps",
    "boxes_overlap_padded_bps",
    "canonicalize_for_witness_compare",
    "compute_glyph_premise_sha256",
    "compute_page_modal_body_height_bps",
    "containment_in_padded_bps",
    "containment_ratio_bps",
    "evaluate_dual_witness_and_confusables",
    "extract_di_spans",
    "extract_token_callout_refs",
    "flag_single_char_code_homoglyphs",
    "format_dense_block_lexorank",
    "infer_prose_heading_level",
    "is_margin_stationery",
    "is_valid_option_code_token",
    "quantize_clockwise_polygon_and_angle",
    "reassemble_tilted_phrases_and_watermarks",
    "resolve_2d_rule_spans",
    "sanitize_and_shield_text",
    "separated_by_spanning_rule",
    "snap_box_to_vector_grid",
]

_NUMERIC_TOKEN_RE = re.compile(r"\d")
_DI_SELECTION_MARK_RE = re.compile(r":(?:un)?selected:")
_SPACED_MIXED_FRAC_RE = re.compile(
    r"(?<![A-Za-z0-9/.-])([1-9])\s+(1/[248]|3/[48]|5/8|7/8)(?=\s*(?:[\"”\']|\b[A-Za-z]{2,6}\b|,|;|\)|$))"
)
_AMBIGUOUS_SLASH_FRAC_RE = re.compile(
    r"(?<![A-Za-z0-9/.-])[1-9](?:1/[248]|3/[48]|5/8|7/8)(?=[\"”\'\s,;)A-Za-z]|$)"
)
_CANON_MIXED_FRAC_RE = re.compile(r"(?<![A-Za-z0-9/.-])([1-9])[\s-]+(1/[248]|3/[48]|5/8|7/8)")

LEADER_CODE_ROW_RE = re.compile(
    r"^\s*(?P<desc>\S[^\n]{0,120}?)\s*[-\s.·…_─—\u2013\u2014]*[-.·…_─—\u2013\u2014]{3,}[-\s.·…_─—\u2013\u2014]*(?P<code>[A-Z0-9]{1,4})\s*$"
)
SHORT_UPPER_CODE_RE = re.compile(r"^[A-Z0-9]{1,3}$")
ZERO_PADDED_OPT_CODE_RE = re.compile(r"^0[1-9]$")
LEADER_FRAGMENT_RE = re.compile(r"(?:[-.·…_─—\u2013\u2014]\s*){3,}")
BULLET_PREFIXES = ("\u00b7", "\u2022", "\u25aa", "\u27a2", "\u25cf", "\u25e6", "- ")
_SUBHEADING_NUM_PREFIX_RE = re.compile(r"^\s*\d{1,2}\.\d{1,2}\b\s*[A-Z]")
_HEADING_NUM_START_RE = re.compile(r"^\s*\d{1,2}(?:\.\d{1,2})?(?:\s*[.)\-:]|\s+)[A-Z]")
_LIST_CLAUSE_PREFIX_RE = re.compile(r"^\s*(?:\d+|[A-Za-z])\)\s+")
_STATIONERY_CORP_RE = re.compile(
    r"(?i)\b(?:GMBH|AG|KG|INC|LLC|CORP|CORPORATION|LTD|LIMITED|PLC|PVT|PRIVATE\s+LIMITED|SAS|SARL|SRL|SPA|"
    r"B\.?V\.?|N\.?V\.?|AB|OY|REGD)\b|CIN\s*:|VAT\b|HRB\b|EMAIL|E-MAIL|WWW\.|HTTPS?://|@[A-Za-z0-9]|"
    r"\bTEL[:.\s]|\bPHONE\b|\bPH\s*:|\bFAX\b|WORKS\s*:|SINCE\s+(?:19|20)"
)
_STATIONERY_CONTACT_RE = re.compile(
    r"(?i)CIN\s*:|VAT\b|HRB\b|EMAIL|E-MAIL|WWW\.|HTTPS?://|@[A-Za-z0-9]|\bTEL[:.\s]|\bPHONE\b|\bPH\s*:|\bFAX\b|WORKS\s*:|REGD|SINCE\s+(?:19|20)"
)
ENGINEERING_FOOTER_CUE_RE = re.compile(
    r"(?i)\b(?:mm|cm|inch|bar|psi|mpa|kpa|deg|spec\w*|dimension\w*|design|option\w*|demand|notice|rev\.?\s*\d|"
    r"cat/|doc\b|form\b|iso\b|iec\b|din\b|asme\b|ansi\b|note\w*|standard\w*|custom|built|tolerance\w*|accuracy|"
    r"material\w*|pressure|temp\w*|mounting|thread\w*|flange\w*)\b|[*†‡±°]"
)
STANDALONE_PAGE_NUM_RE = re.compile(r"(?i)^\s*[-–—]?\s*(?:page\s*|p\.\s*)?\d{1,4}(?:\s*(?:/|of)\s*\d{1,4})?\s*[-–—]?\s*$")
MODEL_FORMULA_ROOT_RE = re.compile(r"^[A-Z0-9]{2,10}\s*[-\u2010\u2013]$")
SLOT_ONE_HEADER_RE = re.compile(r"^\s*0?1(?:\s*[.)\-:]\s*[A-Za-z]|\s+[A-Za-z])")
_MINOR_HEADING_STOPWORDS = frozenset({"of", "and", "for", "in", "to", "on", "with", "by", "at", "or", "&", "x"})
NON_OPTION_SHORT_TOKENS = frozenset(
    {"NO", "NC", "NO1", "NO2", "NC1", "NC2", "RL1", "RL2", "RL3", "RL4", "TM", "CE", "IBR", "PED", "ISO", "FIG", "LED", "OFF", "ON", "GND", "COM", "NPN", "PNP", "VAC", "VDC"}
)


def is_valid_option_code_token(tok: str) -> bool:
    """Accepts `[A-Z0-9]{1,3}` option codes + zero-padded `'01'..'09'`, rejecting bare `>=2`-digit numbers (`10..999`)."""
    if SHORT_UPPER_CODE_RE.fullmatch(tok) is None or tok in NON_OPTION_SHORT_TOKENS:
        return False
    if len(tok) >= 2 and tok.isdigit():
        return ZERO_PADDED_OPT_CODE_RE.fullmatch(tok) is not None
    return True


def is_margin_stationery(
    txt: str,
    box: NormalizedBBoxBps,
    *,
    is_landscape: bool = False,
    role: str = "body",
) -> bool:
    """OEM-neutral top/bottom margin stationery, standalone page-number, corner-badge & slogan filter."""
    c = txt.strip()
    if not c:
        return True
    top_m = 1_550 if is_landscape else 1_260
    bot_m = 8_450 if is_landscape else 8_680
    deep_bot = 9_200 if is_landscape else 9_400
    in_top = box.y1_bps <= top_m
    in_bot = box.y0_bps >= bot_m
    if role == "pageNumber":
        return True
    if not in_top and not in_bot and role not in ("pageHeader", "pageFooter"):
        return False
    if STANDALONE_PAGE_NUM_RE.match(c) is not None:
        return True
    has_eng_cue = ENGINEERING_FOOTER_CUE_RE.search(c) is not None
    if _STATIONERY_CONTACT_RE.search(c) is not None:
        return True
    if _STATIONERY_CORP_RE.search(c) is not None and not has_eng_cue:
        return True
    if in_top and box.x0_bps >= 4_200 and not has_eng_cue and (role == "pageHeader" or (box.width_bps <= 950 and len(c) <= 5)):
        return True
    if (box.y0_bps >= deep_bot or (in_bot and (role == "pageFooter" or c.endswith("!")))) and not has_eng_cue:
        return True
    return False


def sanitize_and_shield_text(raw: str, *, policy: SupplyOpticalPolicyProfile | None = None) -> str:
    """Applies Pre-`NFKC` degree/cryo shield, `℃/℉` expansion, selection-mark strip & vulgar-fraction cleanup."""
    if not raw:
        return ""
    if ":selected:" in raw or ":unselected:" in raw:
        raw = _DI_SELECTION_MARK_RE.sub("", raw).strip()
        if not raw:
            return ""
    if raw.isascii() and "\x02" not in raw:
        return _SPACED_MIXED_FRAC_RE.sub(r"\1-\2", raw) if "/" in raw else raw
    if "\u2103" in raw or "\u2109" in raw:
        raw = raw.replace("\u00b0\u2103", "\u00b0C").replace("\u2103", "\u00b0C").replace("\u00b0\u2109", "\u00b0F").replace("\u2109", "\u00b0F")
    pol = policy or load_cartridge_optical_policy()
    cleaned_chars = [c for c in raw if ord(c) not in pol.decorative_bullet_codepoints]
    s = shield_scientific_degrees_and_cryo_minus("".join(cleaned_chars), policy=pol)
    if not s.isascii():
        for lig_src, lig_dst in pol.standard_ligature_pairs:
            if lig_src in s:
                s = s.replace(lig_src, lig_dst)
        for met_src, met_dst in pol.metrology_equiv_pairs:
            if len(met_src) == 1 and "/" in met_dst and met_src in s:
                frac_re = get_compiled_policy_regex(pol, f"vfrac_{ord(met_src)}", rf"(?<![A-Za-z0-9/.-])([1-9])\s*{re.escape(met_src)}")
                s = frac_re.sub(rf"\1-{met_dst}", s).replace(met_src, met_dst)
        s = s.replace("\u201d", '"').replace("\u201c", '"').replace("\u2019", "'").replace("\u00a0", " ")
    return _SPACED_MIXED_FRAC_RE.sub(r"\1-\2", s) if "/" in s else s


def canonicalize_for_witness_compare(text: str, *, policy: SupplyOpticalPolicyProfile | None = None) -> str:
    """Normalizes declarative metrology equivalents (`1/2`, diameter, plus-minus) & whitespace for Dual-Witness."""
    if not text:
        return ""
    if text.isascii() and "\x02" not in text and "/" not in text and ":selected:" not in text and ":unselected:" not in text:
        return " ".join(text.split())
    pol = policy or load_cartridge_optical_policy()
    s = sanitize_and_shield_text(text, policy=pol)
    if not s.isascii():
        for k, v in pol.metrology_equiv_pairs:
            if k in s:
                s = s.replace(k, v)
        s = s.replace("\xa0", " ")
    if "/" in s:
        s = _CANON_MIXED_FRAC_RE.sub(r"\1-\2", s)
    return " ".join(s.split())


def extract_token_callout_refs(
    cell_text: str,
    word_boxes: Sequence[tuple[str, NormalizedBBoxBps]] = (),
    *,
    policy: SupplyOpticalPolicyProfile | None = None,
) -> tuple[str, tuple[TokenCalloutRef, ...]]:
    r"""Extracts `INLINE`, `TRAILING`, & `LEADING` `*`/`**`/`†` callout markers ignoring `\d * \d` math."""
    pol = policy or load_cartridge_optical_policy()
    cleaned = sanitize_and_shield_text(cell_text, policy=pol)
    if "*" not in cleaned and "\u2020" not in cleaned and "\u2021" not in cleaned:
        return (cleaned, ())

    infix_re = get_compiled_policy_regex(pol, "infix_mult", pol.infix_multiply_regex)
    callout_re = get_compiled_policy_regex(pol, "inline_callout", pol.inline_callout_token_regex)
    math_masked = infix_re.sub(lambda m: m.group(0).replace("*", "\x00"), cleaned)
    refs: list[TokenCalloutRef] = []
    clean_tokens_out: list[str] = []
    word_box_lookup: dict[str, NormalizedBBoxBps] = {}
    for w_txt, w_box in word_boxes:
        word_box_lookup.setdefault(w_txt.strip(), w_box)

    for raw_piece in math_masked.split():
        piece = raw_piece.replace("\x00", "*")
        if piece in ("*", "**", "***", "\u2020", "\u2021") or ("*" not in piece and "\u2020" not in piece and "\u2021" not in piece):
            clean_tokens_out.append(piece)
            continue
        prefix_punct, core_piece, suffix_punct = _split_token_affix_punct(piece)
        m = callout_re.fullmatch(core_piece)
        if m and (m.group("lead") or m.group("trail")):
            lead_m, trail_m, base_tok = m.group("lead") or "", m.group("trail") or "", m.group("core")
            marker = trail_m or lead_m
            rem_after = cleaned[cleaned.find(core_piece) + len(core_piece) :].strip()
            pos = (
                CalloutMarkerPosition.LEADING
                if (lead_m and not trail_m)
                else (CalloutMarkerPosition.INLINE if rem_after else CalloutMarkerPosition.TRAILING)
            )
            refs.append(
                TokenCalloutRef(
                    host_span=cleaned.strip(), clean_token=base_tok, marker=marker, position=pos,
                    bbox_bps=word_box_lookup.get(piece) or word_box_lookup.get(core_piece),
                )
            )
            clean_tokens_out.append(f"{prefix_punct}{base_tok}{suffix_punct}")
        else:
            clean_tokens_out.append(piece)
    return (" ".join(clean_tokens_out), tuple(refs))


def reassemble_tilted_phrases_and_watermarks(
    tilted_items: Sequence[tuple[str, NormalizedBBoxBps, int]],
    *,
    policy: SupplyOpticalPolicyProfile | None = None,
) -> tuple[tuple[str, ...], tuple[tuple[str, NormalizedBBoxBps, int], ...]]:
    """2-Pass collinear `(theta, n)` ray + parallel-band reassembler driven by declarative watermark rules."""
    if not tilted_items:
        return ((), ())
    pol = policy or load_cartridge_optical_policy()
    clusters: list[list[tuple[str, NormalizedBBoxBps, int]]] = []
    for txt, box, ang_cdeg in tilted_items:
        for cl in clusters:
            if abs(ang_cdeg - cl[0][2]) <= pol.ray_angle_cluster_cdeg:
                cl.append((txt, box, ang_cdeg))
                break
        else:
            clusters.append([(txt, box, ang_cdeg)])

    status_watermarks: list[str] = []
    figure_callouts: list[tuple[str, NormalizedBBoxBps, int]] = []
    wm_upper_list = tuple(kw.upper() for kw in pol.status_watermark_phrases)
    collapsed_watermarks = tuple(re.sub(r"[^A-Z0-9]+", "", kw) for kw in wm_upper_list if len(kw) >= 7)

    for cl in clusters:
        mean_ang_rad = math.radians((sum(it[2] for it in cl) / len(cl)) / 100.0)
        cos_a, sin_a = math.cos(mean_ang_rad), math.sin(mean_ang_rad)
        projected = [
            (-((box.x0_bps + box.x1_bps) / 2.0) * sin_a + ((box.y0_bps + box.y1_bps) / 2.0) * cos_a,
             ((box.x0_bps + box.x1_bps) / 2.0) * cos_a + ((box.y0_bps + box.y1_bps) / 2.0) * sin_a,
             txt, box, ang)
            for txt, box, ang in cl
        ]
        projected.sort(key=lambda x: (x[0], x[1]))
        rays: list[list[tuple[float, float, str, NormalizedBBoxBps, int]]] = []
        for item in projected:
            if rays and abs(item[0] - (sum(r[0] for r in rays[-1]) / len(rays[-1]))) <= float(pol.ray_perp_tol_bps):
                rays[-1].append(item)
            else:
                rays.append([item])

        ray_phrases: list[tuple[float, str, NormalizedBBoxBps, int]] = []
        for r_items in rays:
            r_items.sort(key=lambda x: x[1])
            parts: list[str] = []
            for idx_w, (_n, s_cur, t_cur, b_cur, _a) in enumerate(r_items):
                if idx_w == 0:
                    parts.append(t_cur)
                else:
                    prev_s, prev_b = r_items[idx_w - 1][1], r_items[idx_w - 1][3]
                    gap = s_cur - prev_s - (max(60.0, (prev_b.width_bps + prev_b.height_bps) / 4.0) + max(60.0, (b_cur.width_bps + b_cur.height_bps) / 4.0))
                    if gap <= float(pol.ray_short_syllable_gap_bps) and (len(parts[-1]) <= 4 or len(t_cur) <= 4) and t_cur.isalpha() and parts[-1][-1:].isalpha():
                        parts[-1] += t_cur
                    else:
                        parts.append(t_cur)
            u_ray = NormalizedBBoxBps(min(x[3].x0_bps for x in r_items), min(x[3].y0_bps for x in r_items), max(x[3].x1_bps for x in r_items), max(x[3].y1_bps for x in r_items))
            ray_phrases.append((sum(x[0] for x in r_items) / len(r_items), " ".join(parts).strip(), u_ray, r_items[0][4]))

        ray_phrases.sort(key=lambda x: x[0])
        bands: list[list[tuple[float, str, NormalizedBBoxBps, int]]] = []
        for rp in ray_phrases:
            if bands and abs(rp[0] - bands[-1][-1][0]) <= float(pol.band_perp_merge_tol_bps):
                bands[-1].append(rp)
            else:
                bands.append([rp])

        for band in bands:
            full_phrase = " — ".join(b[1] for b in band if b[1]).strip()
            union_box = NormalizedBBoxBps(min(b[2].x0_bps for b in band), min(b[2].y0_bps for b in band), max(b[2].x1_bps for b in band), max(b[2].y1_bps for b in band))
            upper_compact = re.sub(r"\s+", " ", full_phrase.upper())
            upper_collapsed = re.sub(r"[^A-Z0-9\u00c0-\u017f]+", "", full_phrase.upper())
            if any(kw in upper_compact for kw in wm_upper_list) or any(ckw and ckw in upper_collapsed for ckw in collapsed_watermarks):
                status_watermarks.append(full_phrase)
            else:
                figure_callouts.append((full_phrase, union_box, band[0][3]))

    return (tuple(dict.fromkeys(status_watermarks)), tuple(figure_callouts))


def _strip_homoglyphs_skeleton(tok: str, pol: SupplyOpticalPolicyProfile) -> str:
    s = tok.upper()
    for src_ch, dst_ch in pol.homoglyph_skeleton_pairs:
        s = s.replace(src_ch, dst_ch)
    return s


def _strip_dropout_punct(tok: str, pol: SupplyOpticalPolicyProfile) -> str:
    s = tok
    for p in pol.dropout_punctuation_chars:
        s = s.replace(p, "")
    return s


def _split_token_affix_punct(token: str) -> tuple[str, str, str]:
    lead, trail, core = "", "", token
    while core and core[0] in "([":
        lead += core[0]
        core = core[1:]
    while core and core[-1] in "),.;:":
        trail = core[-1] + trail
        core = core[:-1]
    return (lead, core, trail)


def align_text_with_clean_vector_witness(
    optical_text: str,
    target_box: NormalizedBBoxBps,
    native_spans: Sequence[NativePdfTextSpanWitness],
    upright_words: list[tuple[str, NormalizedBBoxBps, int]],
    *,
    text_layer_corrupt: bool,
    pol: SupplyOpticalPolicyProfile,
    spatial_idx: PageSpatialIndex | None = None,
) -> str:
    """General `Vector ⊗ Optical` token alignment on clean-font pages (`O(1)` spatial-bin lookup when `spatial_idx` passed)."""
    if text_layer_corrupt or not optical_text or (not native_spans and spatial_idx is None):
        return optical_text
    pad = 95 if len(optical_text.strip()) <= 3 else 40
    px0 = 0 if target_box.x0_bps <= pad else target_box.x0_bps - pad
    py0 = 0 if target_box.y0_bps <= pad else target_box.y0_bps - pad
    px1 = BPS_MAX if target_box.x1_bps + pad >= BPS_MAX else target_box.x1_bps + pad
    py1 = BPS_MAX if target_box.y1_bps + pad >= BPS_MAX else target_box.y1_bps + pad

    contained_spans: list[tuple[int, int, str]] = []
    if spatial_idx is not None:
        nat_items = spatial_idx.native_items
        for idx_n in spatial_idx.candidate_native_indices(py0, py1):
            nb, canon_n, _ntoks = nat_items[idx_n]
            if not (px0 < nb.x1_bps and nb.x0_bps < px1 and py0 < nb.y1_bps and nb.y0_bps < py1):
                continue
            cx, cy = (nb.x0_bps + nb.x1_bps) // 2, (nb.y0_bps + nb.y1_bps) // 2
            if px0 <= cx <= px1 and py0 <= cy <= py1:
                contained_spans.append((nb.y0_bps // 120, nb.x0_bps, canon_n))
            else:
                ix0, iy0 = (px0 if px0 >= nb.x0_bps else nb.x0_bps), (py0 if py0 >= nb.y0_bps else nb.y0_bps)
                ix1, iy1 = (px1 if px1 <= nb.x1_bps else nb.x1_bps), (py1 if py1 <= nb.y1_bps else nb.y1_bps)
                if ix1 > ix0 and iy1 > iy0 and (ix1 - ix0) * (iy1 - iy0) * 100 >= 50 * max(1, nb.width_bps * nb.height_bps):
                    contained_spans.append((nb.y0_bps // 120, nb.x0_bps, canon_n))
    else:
        for nsp in native_spans:
            if nsp.render_mode == 3 or nsp.is_annotation or not boxes_overlap_padded_bps(target_box, nsp.bbox_bps, pad):
                continue
            nb = nsp.bbox_bps
            cx, cy = (nb.x0_bps + nb.x1_bps) // 2, (nb.y0_bps + nb.y1_bps) // 2
            inter_area = max(0, min(px1, nb.x1_bps) - max(px0, nb.x0_bps)) * max(0, min(py1, nb.y1_bps) - max(py0, nb.y0_bps))
            if (px0 <= cx <= px1 and py0 <= cy <= py1) or (inter_area * 100 >= 50 * max(1, nb.width_bps * nb.height_bps)):
                canon_n = canonicalize_for_witness_compare(nsp.text, policy=pol)
                if canon_n:
                    contained_spans.append((nb.y0_bps // 120, nb.x0_bps, canon_n))
    if not contained_spans:
        return optical_text

    contained_spans.sort(key=lambda item: (item[0], item[1]))
    native_cores = [
        n_core
        for _yb, _xb, span_txt in contained_spans
        for _nl, n_core, _nt in (_split_token_affix_punct(raw_nt) for raw_nt in span_txt.split())
        if n_core
    ]
    if not native_cores:
        return optical_text
    native_exact_set = set(native_cores)

    def _resolve_core_token(opt_core: str) -> str:
        if not opt_core or opt_core in native_exact_set:
            return opt_core
        opt_punct_stripped = _strip_dropout_punct(opt_core, pol).upper()
        if opt_punct_stripped and any(ch.isdigit() for ch in opt_core):
            punct_matches = {nc for nc in native_cores if nc.upper() != opt_core.upper() and _strip_dropout_punct(nc, pol).upper() == opt_punct_stripped}
            if len(punct_matches) == 1:
                return next(iter(punct_matches))
        opt_skel = _strip_homoglyphs_skeleton(opt_core, pol)
        if opt_skel and any(ch.isalnum() for ch in opt_core):
            skel_matches = {nc for nc in native_cores if nc.upper() != opt_core.upper() and _strip_homoglyphs_skeleton(nc, pol) == opt_skel}
            if len(skel_matches) == 1:
                return next(iter(skel_matches))
        return opt_core

    changed_map: dict[str, str] = {}
    out_lines: list[str] = []
    for raw_line in optical_text.splitlines():
        line_tokens: list[str] = []
        for raw_piece in raw_line.split():
            lp, c_tok, tp = _split_token_affix_punct(raw_piece)
            aligned_core = _resolve_core_token(c_tok)
            if aligned_core != c_tok:
                changed_map[raw_piece] = f"{lp}{aligned_core}{tp}"
                changed_map[c_tok] = aligned_core
            line_tokens.append(f"{lp}{aligned_core}{tp}")
        out_lines.append(" ".join(line_tokens))

    repaired = "\n".join(out_lines) if "\n" in optical_text else " ".join(out_lines).strip()
    if changed_map:
        cand_w_idxs = spatial_idx.candidate_word_indices(py0, py1) if spatial_idx is not None else range(len(upright_words))
        for idx_w in cand_w_idxs:
            wt, wb, wc = upright_words[idx_w]
            if px0 < wb.x1_bps and wb.x0_bps < px1 and py0 < wb.y1_bps and wb.y0_bps < py1:
                wl, wcore, wtr = _split_token_affix_punct(wt.strip())
                if wcore in changed_map:
                    upright_words[idx_w] = (f"{wl}{changed_map[wcore]}{wtr}", wb, max(wc, pol.default_table_conf_bps))
    return repaired


def evaluate_dual_witness_and_confusables(
    *,
    block_bbox: NormalizedBBoxBps,
    optical_words: Sequence[tuple[str, NormalizedBBoxBps, int]],
    native_spans: Sequence[NativePdfTextSpanWitness],
    text_layer_corrupt: bool,
    effective_dpi: int,
    policy: SupplyOpticalPolicyProfile | None = None,
    spatial_idx: PageSpatialIndex | None = None,
) -> tuple[tuple[str, ...], tuple[SubWordAmberHaloSpan, ...], int]:
    """Spatial Per-Word `Optical x Native-PDF` Dual-Witness, Fused-Fraction, Punctuation-Dropout & Confusable Guard."""
    pol = policy or load_cartridge_optical_policy()
    conflicts: list[str] = []
    halos: list[SubWordAmberHaloSpan] = []
    conf_cap = BPS_MAX
    si_rn_re = get_compiled_policy_regex(pol, "si_rn", pol.si_rn_confusable_regex)
    dig_sand_re = get_compiled_policy_regex(pol, "dig_sand", pol.digit_sandwich_confusable_regex)

    valid_native_spans: list[tuple[NormalizedBBoxBps, tuple[str, ...]]] = []
    if not text_layer_corrupt:
        if spatial_idx is not None:
            nat_items = spatial_idx.native_items
            for idx_n in spatial_idx.candidate_native_indices(block_bbox.y0_bps, block_bbox.y1_bps):
                nb, _cn, ntoks = nat_items[idx_n]
                if boxes_overlap_bps(block_bbox, nb):
                    valid_native_spans.append((nb, ntoks))
        else:
            for nsp in native_spans:
                if nsp.render_mode == 3 or nsp.is_annotation or not boxes_overlap_bps(block_bbox, nsp.bbox_bps):
                    continue
                toks = tuple(canonicalize_for_witness_compare(nsp.text, policy=pol).split())
                if toks:
                    valid_native_spans.append((nsp.bbox_bps, toks))

    for w_txt_raw, w_box, w_conf_bps in optical_words:
        w_txt = canonicalize_for_witness_compare(w_txt_raw, policy=pol)
        if not w_txt:
            continue
        word_native_tokens = [tok for n_box, n_toks in valid_native_spans if boxes_overlap_padded_bps(w_box, n_box, 120) for tok in n_toks]
        word_native_set = set(word_native_tokens)
        word_native_upper = {t.upper() for t in word_native_tokens}

        reason: str | None = None
        witness_match: str | None = None
        if _AMBIGUOUS_SLASH_FRAC_RE.search(w_txt) and w_txt not in word_native_set:
            reason = "FUSED_VULGAR_FRACTION_AMBER"
        elif si_rn_re.search(w_txt):
            reason = "SI_UNIT_RN_VS_M_CONFUSABLE"
        elif dig_sand_re.search(w_txt) and w_txt.upper() not in word_native_upper:
            reason = "ALPHANUMERIC_HOMOGLYPH_SUSPECT"

        if reason is None and word_native_tokens and w_txt.upper() not in word_native_upper:
            w_punct_stripped = _strip_dropout_punct(w_txt, pol)
            w_skel = _strip_homoglyphs_skeleton(w_txt, pol)
            for nat_tok in word_native_tokens:
                if nat_tok.upper() == w_txt.upper():
                    continue
                if (
                    any(p in nat_tok for p in pol.dropout_punctuation_chars)
                    and _strip_dropout_punct(nat_tok, pol) == w_punct_stripped
                    and any(ch.isdigit() for ch in nat_tok)
                ):
                    reason, witness_match = "PUNCTUATION_DROPOUT_MISMATCH", nat_tok
                    break
                if "°" in nat_tok and nat_tok.replace("°", "0").replace(" ", "") == w_txt.replace(" ", ""):
                    reason, witness_match = "DEGREE_RING_AS_ZERO_MISMATCH", nat_tok
                    break
                if len(nat_tok) >= 1 and _strip_homoglyphs_skeleton(nat_tok, pol) == w_skel:
                    reason, witness_match = "DUAL_WITNESS_HOMOGLYPH_CONFLICT", nat_tok
                    break

        if reason is None and effective_dpi < pol.numeric_effective_dpi_amber_floor and _NUMERIC_TOKEN_RE.search(w_txt):
            reason = f"LOW_EFFECTIVE_DPI_{effective_dpi}_NUMERIC_CHECK"
        if reason is None and w_conf_bps < pol.word_conf_high_floor_bps and (
            _NUMERIC_TOKEN_RE.search(w_txt) or any(sym in w_txt for sym in pol.low_conf_metrology_symbols)
        ):
            reason = "LOW_OPTICAL_WORD_CONFIDENCE"

        if reason is not None:
            conf_cap = min(conf_cap, pol.amber_conflict_conf_cap_bps)
            conflicts.append(f"{reason}:{w_txt}!=native({witness_match})" if witness_match is not None else f"{reason}:{w_txt}")
            if len(halos) < 32:
                halos.append(
                    SubWordAmberHaloSpan(
                        token_text=w_txt, native_witness_token=witness_match, reason_code=reason,
                        bbox_bps=w_box, word_conf_bps=min(w_conf_bps, pol.amber_conflict_conf_cap_bps),
                    )
                )
    return (tuple(dict.fromkeys(conflicts[:16])), tuple(halos), conf_cap)


def flag_single_char_code_homoglyphs(
    code_groups: Sequence[Sequence[tuple[str, NormalizedBBoxBps]]],
    dw_conflicts_list: list[str],
    halos_list: list[SubWordAmberHaloSpan],
    conf_cap: int,
    pol: SupplyOpticalPolicyProfile,
) -> int:
    """Flags standalone `'0'/'1'` inside alphabetic `[A-Z]` (`>= 3`, `0` `[2-9]`) option-code columns/chutes (`Wall 3`)."""
    for group in code_groups:
        alpha_cnt = sum(1 for tok, _ in group if len(tok) == 1 and "A" <= tok <= "Z")
        digit_2_9_cnt = sum(1 for tok, _ in group if len(tok) == 1 and "2" <= tok <= "9")
        if alpha_cnt >= 3 and digit_2_9_cnt == 0:
            for tok, sus_box in group:
                if tok in ("0", "1"):
                    ctag = f"SINGLE_CHAR_CODE_HOMOGLYPH_SUSPECT:{tok}"
                    if ctag not in dw_conflicts_list:
                        dw_conflicts_list.append(ctag)
                    if not any(h.token_text == tok and boxes_overlap_padded_bps(h.bbox_bps, sus_box, 50) for h in halos_list) and len(halos_list) < 32:
                        halos_list.append(
                            SubWordAmberHaloSpan(
                                token_text=tok, native_witness_token=None,
                                reason_code="SINGLE_CHAR_CODE_HOMOGLYPH_SUSPECT",
                                bbox_bps=sus_box, word_conf_bps=pol.amber_conflict_conf_cap_bps,
                            )
                        )
                    conf_cap = min(conf_cap, pol.amber_conflict_conf_cap_bps)
    return conf_cap


def compute_page_modal_body_height_bps(
    upright_words: Sequence[tuple[str, NormalizedBBoxBps, int]],
    parsed_paras: Sequence[ParsedParagraph] = (),
) -> int:
    """Computes the page's modal upright body cap-height in `bps` (`40th` percentile, robust against heading skew)."""
    word_hs = sorted(
        wb.height_bps for wt, wb, _wc in upright_words if 60 <= wb.height_bps <= 320 and sum(1 for ch in wt if ch.isalpha()) >= 2
    )
    if len(word_hs) >= 8:
        return word_hs[(len(word_hs) * 2) // 5]
    para_hs = sorted(
        pp.box.height_bps
        for pp in parsed_paras
        if "\n" not in pp.txt and 80 <= pp.box.height_bps <= 260 and sum(1 for ch in pp.txt if ch.isalpha()) >= 3
    )
    if len(para_hs) >= 3:
        return para_hs[(len(para_hs) * 2) // 5]
    return 140


def infer_prose_heading_level(
    *,
    p_txt: str,
    p_box: NormalizedBBoxBps,
    p_words: Sequence[tuple[str, NormalizedBBoxBps, int]],
    page_body_h_bps: int,
    para_role: str,
    is_fn: bool,
    is_legend: bool,
    is_vertical_callout: bool,
) -> int:
    """Classifies `PDF_PROSE_BLOCK` into `1` (`Section Heading`), `2` (`Sub-Heading`), or `0` (`Body Prose`)."""
    if is_fn or is_legend or is_vertical_callout or para_role == "pageFooter":
        return 0
    clean = " ".join(p_txt.split()).strip()
    if not clean or len(clean) > 96 or clean[0].islower():
        return 0
    if clean[0].isdigit() and _HEADING_NUM_START_RE.match(clean) is None:
        return 0
    if clean.startswith((*BULLET_PREFIXES, "(", "[", "*")) or _LIST_CLAUSE_PREFIX_RE.match(clean) is not None:
        return 0
    if "=" in clean or "|" in clean or LEADER_FRAGMENT_RE.search(clean) is not None or clean.count(",") >= 2:
        return 0
    if clean.endswith(".") and not clean.upper().endswith(("NO.", "FIG.", "STD.")):
        return 0
    if clean.endswith(("-", "\u2010", "\u2013")) or "\u00b1" in clean:
        return 0
    up_clean = clean.upper()
    if (
        p_box.y0_bps >= 8_450
        or (p_box.y1_bps <= 1_320 and p_box.x0_bps >= 4_200)
        or _STATIONERY_CORP_RE.search(up_clean) is not None
        or (clean.count("/") >= 2 and any(ch.isdigit() for ch in clean))
    ):
        return 0
    if ":" in clean[:-1]:
        _lhs, rhs = clean.split(":", 1)
        rhs_s = rhs.strip()
        if rhs_s and not rhs_s.startswith("(") and "FIG" not in rhs_s.upper() and (any(ch.isdigit() for ch in rhs_s) or len(rhs_s) > 18):
            return 0
    alpha_chars = [ch for ch in clean if ch.isalpha()]
    digit_cnt = sum(1 for ch in clean if ch.isdigit())
    words_clean = clean.rstrip(":").split()
    if len(alpha_chars) < 3 or digit_cnt > len(alpha_chars) or (len(words_clean) == 1 and len(alpha_chars) <= 4):
        return 0

    word_hs = sorted(wb.height_bps for wt, wb, _wc in p_words if 60 <= wb.height_bps <= 520 and sum(1 for ch in wt if ch.isalpha()) >= 2)
    if word_hs:
        cap_h = word_hs[len(word_hs) // 2]
    elif "\n" not in p_txt and p_box.height_bps <= 460:
        cap_h = p_box.height_bps
    else:
        return 0

    base_h = max(128, page_body_h_bps)
    upper_cnt = sum(1 for ch in alpha_chars if ch.isupper())
    is_all_caps = (upper_cnt * 100 >= 85 * len(alpha_chars)) and len(alpha_chars) >= 4
    is_sec_role = para_role in ("sectionHeading", "title")
    is_sub_num = _SUBHEADING_NUM_PREFIX_RE.match(clean) is not None
    is_title_cased = bool(words_clean) and all(
        w[0].isupper() for w in words_clean if w and w[0].isalpha() and w.lower() not in _MINOR_HEADING_STOPWORDS
    )

    if cap_h * 100 >= 122 * base_h:
        return 1
    if is_all_caps and len(clean) <= 68 and (cap_h * 100 >= 108 * base_h or (is_sec_role and cap_h * 100 >= 92 * base_h)):
        return 1
    if len(clean) <= 72 and (
        (cap_h * 100 >= 112 * base_h and (is_sec_role or is_sub_num or upper_cnt * 100 >= 75 * len(alpha_chars)))
        or (is_sub_num and cap_h * 100 >= 92 * base_h)
        or (is_sec_role and cap_h * 100 >= 104 * base_h)
        or (
            "\n" not in p_txt and is_title_cased and digit_cnt == 0 and len(words_clean) <= 4
            and len(clean) <= 40 and len(alpha_chars) >= 6
            and ((is_sec_role or clean.endswith(":")) and cap_h * 100 >= 92 * base_h)
        )
    ):
        return 2
    return 0


def compute_glyph_premise_sha256(
    markdown_text: str,
    linked_footnotes: Sequence[str] = (),
    *,
    policy: SupplyOpticalPolicyProfile | None = None,
) -> str:
    """Computes coordinate-invariant `SHA-256` over canonicalized block text + linked footnotes."""
    pol = policy or load_cartridge_optical_policy()
    canon = canonicalize_for_witness_compare(markdown_text, policy=pol)
    fn_canon = " || ".join(canonicalize_for_witness_compare(f, policy=pol) for f in sorted(linked_footnotes) if f.strip())
    return hashlib.sha256(f"{canon}###{fn_canon}".encode("utf-8")).hexdigest()

"""`0..10000` Basis-Point Spatial Geometry, Vector-Grid Snapping & `25`-Bin `PageSpatialIndex` (`Q-S1P-06, 08`).

Coordinates (`RULE-03`):
- [Row 2: System of Intelligence + Row 5: System of Compliance x Col 1/4: Pure Deterministic Adapter ACL]
- Is It a Sidecar?: NO (`0` sidecar containers; pure deterministic integer/`Decimal` `ROUND_HALF_UP` basis-point math,
  zero-allocation padded overlap/containment predicates, ruling-wall topology, & `25`-bin `PageSpatialIndex` with `0` tenant strings).
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
import math
from collections.abc import Callable, Sequence

from src.adapters.driven.catalog_ingestion.optical_policy_loader import load_cartridge_optical_policy
from src.core.contexts.catalog_stewardship.ingestion.spatial_anchors import (
    PdfSpatialAnchorRecord,
)
from src.core.shared_kernel.spatial import (
    BPS_MAX,
    BPS_MIN,
    NormalizedBBoxBps,
    clamp_bps,
)
from src.core.contexts.catalog_stewardship.ingestion.optical_metrology_policy import SupplyOpticalPolicyProfile
from src.core.ports.driven.pdf_sandbox_ports import NativePdfTextSpanWitness, VectorGridHintsBps

DraftAnchorBlock = tuple[PdfSpatialAnchorRecord, dict[str, object]]

_TEN_THOUSAND = Decimal("10000")
_ONE = Decimal("1")
_SPATIAL_BIN_BPS: int = 400
_SPATIAL_BIN_COUNT: int = 25
_LEXO_OVERFLOW_ALPHABET = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"


@dataclass(frozen=True)
class ParsedParagraph:
    """Single-pass parsed & quantized paragraph record (`eliminates 4x repeated polygon quantization`)."""

    txt: str
    box: NormalizedBBoxBps
    ang: int
    role: str
    is_fn: bool
    fn_marker: str
    src_ref: str
    spans: list[dict[str, int]]


class PageSpatialIndex:
    """`25`-bin (`400 bps`) vertical spatial index over `upright_words` & pre-canonicalized `native_spans`."""

    __slots__ = ("upright_words", "word_bins", "native_items", "native_bins")

    def __init__(
        self,
        upright_words: list[tuple[str, NormalizedBBoxBps, int]],
        native_spans: Sequence[NativePdfTextSpanWitness],
        *,
        text_layer_corrupt: bool,
        canonicalize_fn: Callable[[str], str] | None = None,
    ) -> None:
        self.upright_words = upright_words
        w_bins: list[list[int]] = [[] for _ in range(_SPATIAL_BIN_COUNT)]
        for idx_w, (_wt, wb, _wc) in enumerate(upright_words):
            b0 = wb.y0_bps // _SPATIAL_BIN_BPS
            b1 = wb.y1_bps // _SPATIAL_BIN_BPS
            for bi in range(0 if b0 < 0 else (24 if b0 > 24 else b0), (0 if b1 < 0 else (24 if b1 > 24 else b1)) + 1):
                w_bins[bi].append(idx_w)
        self.word_bins: tuple[tuple[int, ...], ...] = tuple(tuple(b) for b in w_bins)

        n_items: list[tuple[NormalizedBBoxBps, str, tuple[str, ...]]] = []
        n_bins: list[list[int]] = [[] for _ in range(_SPATIAL_BIN_COUNT)]
        if not text_layer_corrupt and native_spans:
            canon_cb = canonicalize_fn or (lambda s: " ".join(s.split()))
            for nsp in native_spans:
                if nsp.render_mode == 3 or nsp.is_annotation:
                    continue
                canon_n = canon_cb(nsp.text)
                if not canon_n:
                    continue
                toks = tuple(canon_n.split())
                if not toks:
                    continue
                idx_n = len(n_items)
                nb = nsp.bbox_bps
                n_items.append((nb, canon_n, toks))
                nb0 = nb.y0_bps // _SPATIAL_BIN_BPS
                nb1 = nb.y1_bps // _SPATIAL_BIN_BPS
                for bi in range(0 if nb0 < 0 else (24 if nb0 > 24 else nb0), (0 if nb1 < 0 else (24 if nb1 > 24 else nb1)) + 1):
                    n_bins[bi].append(idx_n)
        self.native_items: tuple[tuple[NormalizedBBoxBps, str, tuple[str, ...]], ...] = tuple(n_items)
        self.native_bins: tuple[tuple[int, ...], ...] = tuple(tuple(b) for b in n_bins)

    def candidate_word_indices(self, y0_bps: int, y1_bps: int) -> list[int]:
        b0 = 0 if y0_bps <= 0 else (24 if y0_bps >= BPS_MAX else y0_bps // _SPATIAL_BIN_BPS)
        b1 = 0 if y1_bps <= 0 else (24 if y1_bps >= BPS_MAX else y1_bps // _SPATIAL_BIN_BPS)
        if b0 == b1:
            return list(self.word_bins[b0])
        seen: set[int] = set()
        out: list[int] = []
        for bi in range(b0, b1 + 1):
            for idx_w in self.word_bins[bi]:
                if idx_w not in seen:
                    seen.add(idx_w)
                    out.append(idx_w)
        out.sort()
        return out

    def overlapping_words(self, box: NormalizedBBoxBps, pad: int = 0) -> list[tuple[str, NormalizedBBoxBps, int]]:
        uw = self.upright_words
        if pad <= 0:
            return [uw[i] for i in self.candidate_word_indices(box.y0_bps, box.y1_bps) if boxes_overlap_bps(box, uw[i][1])]
        return [
            uw[i]
            for i in self.candidate_word_indices(box.y0_bps - pad, box.y1_bps + pad)
            if boxes_overlap_padded_bps(box, uw[i][1], pad)
        ]

    def candidate_native_indices(self, y0_bps: int, y1_bps: int) -> list[int]:
        if not self.native_items:
            return []
        b0 = 0 if y0_bps <= 0 else (24 if y0_bps >= BPS_MAX else y0_bps // _SPATIAL_BIN_BPS)
        b1 = 0 if y1_bps <= 0 else (24 if y1_bps >= BPS_MAX else y1_bps // _SPATIAL_BIN_BPS)
        if b0 == b1:
            return list(self.native_bins[b0])
        seen: set[int] = set()
        out: list[int] = []
        for bi in range(b0, b1 + 1):
            for idx_n in self.native_bins[bi]:
                if idx_n not in seen:
                    seen.add(idx_n)
                    out.append(idx_n)
        return out


def format_dense_block_lexorank(seq_idx: int) -> str:
    """Formats `1`-based block sequence index into a `COLLATE "C"` monotone LexoRank key (`INV-1.4` / `C-19`)."""
    if seq_idx <= 999:
        return f"{max(1, seq_idx) * 10:04d}"
    rem = seq_idx - 1000
    base = len(_LEXO_OVERFLOW_ALPHABET)
    return f"999{_LEXO_OVERFLOW_ALPHABET[min(base - 1, rem // base)]}{_LEXO_OVERFLOW_ALPHABET[rem % base]}"


def extract_di_spans(elem: dict[str, object]) -> list[dict[str, int]]:
    """Extracts lossless rebased `(offset, length)` character spans from an Azure DI element."""
    return [
        {"offset": int(sp["offset"]), "length": int(sp["length"])}
        for sp in (elem.get("spans") or [])
        if isinstance(sp, dict) and "offset" in sp and "length" in sp
    ]


def _to_bps_decimal(coord: float | int | str, span_dec: Decimal) -> int:
    if span_dec <= 0:
        return BPS_MIN
    return clamp_bps(int((Decimal(str(coord)) * _TEN_THOUSAND / span_dec).quantize(_ONE, rounding=ROUND_HALF_UP)))


def _scale_int_bps_half_up(coord: int, span_i: int) -> int:
    """Exact integer `ROUND_HALF_UP` basis-point projection (`100%` bit-identical to `Decimal`, `0` string allocations)."""
    if coord <= 0 or span_i <= 0:
        return BPS_MIN
    if coord >= span_i:
        return BPS_MAX
    v = (coord * 20_000 + span_i) // (span_i * 2)
    return BPS_MAX if v > BPS_MAX else v


def _round_cdeg_half_up(angle_deg: float) -> int:
    """Exact `ROUND_HALF_UP` centi-degree quantizer (`fast float path with Decimal tie fallback`)."""
    deg100 = round(angle_deg * 100.0, 2)
    if abs((abs(deg100) % 1.0) - 0.5) > 1e-3:
        return int(round(deg100))
    return int(Decimal(str(deg100)).quantize(_ONE, rounding=ROUND_HALF_UP))


def _fast_fp_span(span: float | int) -> int:
    """Converts integer or `<= 4`-decimal-place span (`px` or `inch`) into `10,000x` fixed-point int (`0` if non-exact)."""
    if type(span) is int:
        return span * 10_000 if span > 0 else 0
    if type(span) is float and span > 0.0:
        sc = span * 10_000.0
        sr = round(sc)
        return sr if abs(sc - sr) < 1e-6 else 0
    return 0


def _scale_fp_coord_bps(coord: float | int | str, s_fp: int, span_raw: float | int) -> int:
    """Exact `ROUND_HALF_UP` basis-point scaler (`0` `Decimal`/`str` allocations on standard `int`/`4-dp float` coords)."""
    if s_fp > 0:
        if type(coord) is int:
            c_fp = coord * 10_000
            if c_fp <= 0:
                return BPS_MIN
            if c_fp >= s_fp:
                return BPS_MAX
            v = (c_fp * 20_000 + s_fp) // (s_fp * 2)
            return BPS_MAX if v > BPS_MAX else v
        if type(coord) is float:
            c_sc = coord * 10_000.0
            c_fp = round(c_sc)
            if abs(c_sc - c_fp) < 1e-6:
                if c_fp <= 0:
                    return BPS_MIN
                if c_fp >= s_fp:
                    return BPS_MAX
                v = (c_fp * 20_000 + s_fp) // (s_fp * 2)
                return BPS_MAX if v > BPS_MAX else v
    return _to_bps_decimal(coord, max(_ONE, Decimal(str(span_raw))))


def quantize_clockwise_polygon_and_angle(
    polygon: Sequence[float | int],
    page_width: float | int,
    page_height: float | int,
    *,
    policy: SupplyOpticalPolicyProfile | None = None,
) -> tuple[NormalizedBBoxBps, int]:
    """Quantizes an `8`-number clockwise polygon `[x1,y1..x4,y4]` to `(NormalizedBBoxBps, span_angle_cdeg)`."""
    if len(polygon) < 8:
        return (NormalizedBBoxBps(BPS_MIN, BPS_MIN, BPS_MAX, BPS_MAX, None), 0)
    pol = policy or load_cartridge_optical_policy()
    p0, p1, p2, p3, p4, p5, p6, p7 = (
        polygon[0], polygon[1], polygon[2], polygon[3], polygon[4], polygon[5], polygon[6], polygon[7]
    )
    w_fp = _fast_fp_span(page_width)
    h_fp = _fast_fp_span(page_height)
    if w_fp > 0 and h_fp > 0:
        pts = (
            _scale_fp_coord_bps(p0, w_fp, page_width), _scale_fp_coord_bps(p1, h_fp, page_height),
            _scale_fp_coord_bps(p2, w_fp, page_width), _scale_fp_coord_bps(p3, h_fp, page_height),
            _scale_fp_coord_bps(p4, w_fp, page_width), _scale_fp_coord_bps(p5, h_fp, page_height),
            _scale_fp_coord_bps(p6, w_fp, page_width), _scale_fp_coord_bps(p7, h_fp, page_height),
        )
        dx_f, dy_f = float(p2) - float(p0), float(p3) - float(p1)
        if abs(dy_f) <= 1e-9 and dx_f >= 0.0:
            span_angle_cdeg = 0
        elif abs(dx_f) <= 1e-6 and abs(dy_f) <= 1e-6:
            span_angle_cdeg = 0
        else:
            span_angle_cdeg = _round_cdeg_half_up(math.degrees(math.atan2(dy_f, dx_f)))
    else:
        w_dec = max(_ONE, Decimal(str(page_width)))
        h_dec = max(_ONE, Decimal(str(page_height)))
        pts = (
            _to_bps_decimal(p0, w_dec), _to_bps_decimal(p1, h_dec),
            _to_bps_decimal(p2, w_dec), _to_bps_decimal(p3, h_dec),
            _to_bps_decimal(p4, w_dec), _to_bps_decimal(p5, h_dec),
            _to_bps_decimal(p6, w_dec), _to_bps_decimal(p7, h_dec),
        )
        dx_phys = float(Decimal(str(p2)) - Decimal(str(p0)))
        dy_phys = float(Decimal(str(p3)) - Decimal(str(p1)))
        if abs(dy_phys) <= 1e-9 and dx_phys >= 0.0:
            span_angle_cdeg = 0
        else:
            angle_deg = math.degrees(math.atan2(dy_phys, dx_phys)) if (abs(dx_phys) > 1e-6 or abs(dy_phys) > 1e-6) else 0.0
            span_angle_cdeg = _round_cdeg_half_up(angle_deg)
    x0 = min(pts[0], pts[2], pts[4], pts[6])
    y0 = min(pts[1], pts[3], pts[5], pts[7])
    x1 = max(pts[0], pts[2], pts[4], pts[6])
    y1 = max(pts[1], pts[3], pts[5], pts[7])
    skew = max(abs(pts[1] - pts[3]), abs(pts[2] - pts[4]), abs(pts[5] - pts[7]), abs(pts[6] - pts[0]))
    keep_poly = (skew > pol.skew_poly_threshold_bps) or (abs(span_angle_cdeg) >= pol.span_angle_poly_threshold_cdeg)
    return (NormalizedBBoxBps(x0, y0, x1, y1, pts if keep_poly else None), span_angle_cdeg)


def snap_box_to_vector_grid(box: NormalizedBBoxBps, hints: VectorGridHintsBps, *, snap_tol_bps: int) -> NormalizedBBoxBps:
    """Snaps OCR box edges within `±snap_tol_bps` onto exact vector ruling lines."""
    if not hints.horizontal_rules_y_bps and not hints.vertical_rules_x_bps:
        return box

    def _nearest(val: int, candidates: tuple[int, ...]) -> int:
        best, best_d = val, snap_tol_bps + 1
        for c in candidates:
            d = abs(val - c)
            if d <= snap_tol_bps and d < best_d:
                best, best_d = c, d
        return best

    nx0 = _nearest(box.x0_bps, hints.vertical_rules_x_bps)
    nx1 = _nearest(box.x1_bps, hints.vertical_rules_x_bps)
    ny0 = _nearest(box.y0_bps, hints.horizontal_rules_y_bps)
    ny1 = _nearest(box.y1_bps, hints.horizontal_rules_y_bps)
    if nx0 > nx1:
        nx0, nx1 = box.x0_bps, box.x1_bps
    if ny0 > ny1:
        ny0, ny1 = box.y0_bps, box.y1_bps
    return NormalizedBBoxBps(nx0, ny0, nx1, ny1, box.poly8_bps)


def boxes_overlap_bps(a: NormalizedBBoxBps, b: NormalizedBBoxBps) -> bool:
    return a.x0_bps < b.x1_bps and b.x0_bps < a.x1_bps and a.y0_bps < b.y1_bps and b.y0_bps < a.y1_bps


def boxes_overlap_padded_bps(a: NormalizedBBoxBps, b: NormalizedBBoxBps, pad_a: int) -> bool:
    """Zero-allocation overlap test equivalent to `boxes_overlap_bps(a.pad_bbox_bps(pad_a), b)`."""
    ax0 = 0 if a.x0_bps <= pad_a else a.x0_bps - pad_a
    ay0 = 0 if a.y0_bps <= pad_a else a.y0_bps - pad_a
    ax1 = BPS_MAX if a.x1_bps + pad_a >= BPS_MAX else a.x1_bps + pad_a
    ay1 = BPS_MAX if a.y1_bps + pad_a >= BPS_MAX else a.y1_bps + pad_a
    return ax0 < b.x1_bps and b.x0_bps < ax1 and ay0 < b.y1_bps and b.y0_bps < ay1


def box_iou_bps(a: NormalizedBBoxBps, b: NormalizedBBoxBps) -> float:
    ix0 = a.x0_bps if a.x0_bps >= b.x0_bps else b.x0_bps
    iy0 = a.y0_bps if a.y0_bps >= b.y0_bps else b.y0_bps
    ix1 = a.x1_bps if a.x1_bps <= b.x1_bps else b.x1_bps
    iy1 = a.y1_bps if a.y1_bps <= b.y1_bps else b.y1_bps
    if ix1 <= ix0 or iy1 <= iy0:
        return 0.0
    inter = (ix1 - ix0) * (iy1 - iy0)
    denom = (a.x1_bps - a.x0_bps) * (a.y1_bps - a.y0_bps) + (b.x1_bps - b.x0_bps) * (b.y1_bps - b.y0_bps) - inter
    return float(inter) / float(denom if denom > 0 else 1)


def containment_ratio_bps(inner: NormalizedBBoxBps, outer: NormalizedBBoxBps) -> int:
    ix0 = inner.x0_bps if inner.x0_bps >= outer.x0_bps else outer.x0_bps
    iy0 = inner.y0_bps if inner.y0_bps >= outer.y0_bps else outer.y0_bps
    ix1 = inner.x1_bps if inner.x1_bps <= outer.x1_bps else outer.x1_bps
    iy1 = inner.y1_bps if inner.y1_bps <= outer.y1_bps else outer.y1_bps
    if ix1 <= ix0 or iy1 <= iy0:
        return 0
    area = (inner.x1_bps - inner.x0_bps) * (inner.y1_bps - inner.y0_bps)
    return ((ix1 - ix0) * (iy1 - iy0) * 10_000) // (area if area > 0 else 1)


def containment_in_padded_bps(inner: NormalizedBBoxBps, outer: NormalizedBBoxBps, pad_outer: int = 0) -> int:
    """Zero-allocation containment equivalent to `containment_ratio_bps(inner, outer.pad_bbox_bps(pad_outer))`."""
    ox0 = 0 if outer.x0_bps <= pad_outer else outer.x0_bps - pad_outer
    oy0 = 0 if outer.y0_bps <= pad_outer else outer.y0_bps - pad_outer
    ox1 = BPS_MAX if outer.x1_bps + pad_outer >= BPS_MAX else outer.x1_bps + pad_outer
    oy1 = BPS_MAX if outer.y1_bps + pad_outer >= BPS_MAX else outer.y1_bps + pad_outer
    ix0 = inner.x0_bps if inner.x0_bps >= ox0 else ox0
    iy0 = inner.y0_bps if inner.y0_bps >= oy0 else oy0
    ix1 = inner.x1_bps if inner.x1_bps <= ox1 else ox1
    iy1 = inner.y1_bps if inner.y1_bps <= oy1 else oy1
    if ix1 <= ix0 or iy1 <= iy0:
        return 0
    area = (inner.x1_bps - inner.x0_bps) * (inner.y1_bps - inner.y0_bps)
    return ((ix1 - ix0) * (iy1 - iy0) * 10_000) // (area if area > 0 else 1)


def resolve_2d_rule_spans(
    hints: VectorGridHintsBps,
) -> tuple[tuple[tuple[int, int, int], ...], tuple[tuple[int, int, int], ...]]:
    use_legacy_1d = (
        not hints.horizontal_rule_spans_bps
        and not hints.vertical_rule_spans_bps
        and not hints.graphic_ink_runs
        and not hints.cell_rects_bps
    )
    if use_legacy_1d:
        return (
            tuple((hy, BPS_MIN, BPS_MAX) for hy in hints.horizontal_rules_y_bps),
            tuple((vx, BPS_MIN, BPS_MAX) for vx in hints.vertical_rules_x_bps),
        )
    return (hints.horizontal_rule_spans_bps, hints.vertical_rule_spans_bps)


def separated_by_spanning_rule(
    a: NormalizedBBoxBps,
    b: NormalizedBBoxBps,
    h_rule_spans: tuple[tuple[int, int, int], ...],
    v_rule_spans: tuple[tuple[int, int, int], ...],
) -> bool:
    lo_x, hi_x = min(a.x1_bps, b.x1_bps), max(a.x0_bps, b.x0_bps)
    ov_y0, ov_y1 = max(a.y0_bps, b.y0_bps), min(a.y1_bps, b.y1_bps)
    if lo_x <= hi_x + 20:
        corridor_y0, corridor_y1 = min(a.y0_bps, b.y0_bps), max(a.y1_bps, b.y1_bps)
        for vx, vy0, vy1 in v_rule_spans:
            if (vy1 - vy0) >= 900 and (lo_x - 20) <= vx <= (hi_x + 20):
                if ov_y1 > ov_y0:
                    if max(0, min(ov_y1, vy1) - max(ov_y0, vy0)) * 100 >= 55 * max(1, ov_y1 - ov_y0):
                        return True
                elif max(corridor_y0, vy0) < min(corridor_y1, vy1):
                    return True
    lo_y, hi_y = min(a.y1_bps, b.y1_bps), max(a.y0_bps, b.y0_bps)
    ov_x0, ov_x1 = max(a.x0_bps, b.x0_bps), min(a.x1_bps, b.x1_bps)
    if lo_y <= hi_y + 20:
        corridor_x0, corridor_x1 = min(a.x0_bps, b.x0_bps), max(a.x1_bps, b.x1_bps)
        for hy, hx0, hx1 in h_rule_spans:
            if (hx1 - hx0) >= 1_000 and (lo_y - 20) <= hy <= (hi_y + 20):
                if ov_x1 > ov_x0:
                    if max(0, min(ov_x1, hx1) - max(ov_x0, hx0)) * 100 >= 55 * max(1, ov_x1 - ov_x0):
                        return True
                elif max(corridor_x0, hx0) < min(corridor_x1, hx1):
                    return True
    return False

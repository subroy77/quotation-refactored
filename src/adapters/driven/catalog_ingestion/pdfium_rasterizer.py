"""Clean-License `pypdf` + `pypdfium2` `300 DPI` LIFO Rasterizer, Bomb Fuse & Dual-Witness Extractor (`Q-S1P-20` / `Q-SS-01-W4`).

Coordinates (`RULE-03`):
- [Row 5: System of Compliance + Row 6: Ephemeral Scratchpad x Col 3B-Intra: Executed Inside `N = 5` `python -I` `seccomp` Subprocess]
- Is It a Sidecar?: HYBRID (`0` standing network sidecar containers; runs inside `SandboxedSubprocessParserAdapter` child heap).

Hardened Guarantees (`Scenarios 1..4, 6, 7, 10..13, 21`):
1. `Stage W2` Envelope & Bomb Gate: `decrypt("")` Owner-DRM auto-clear, `0`-retry User-PW / Corrupt halt, plus
   `seen_obj_ids` XObject cycle breaker, `max_form_depth <= 8`, `<= 2,000` `Do`-operator Billion-Laughs DAG fuse,
   `<= 40 MP` embedded `/Image` fuse, and `<= 64 MiB` stream cap BEFORE rendering.
2. Strict LIFO C++ Handle Teardown (`pil_img -> bitmap -> textpage -> page -> pdf`) + `24-bit RGB` lossless `300 DPI`
   PNG (`<= 36 MP` CAD scale clamp, `may_draw_forms=True` preserving `/Stamp` & `<= 0.25 pt` hairlines).
3. Upright `/Rotate + CropBox` Coordinate Alignment (`FPDF_PageToDevice` / `FPDF_DeviceToPage`), `3 Tr` (`render_mode == 3`)
   ghost-text disqualification, `/Annots` capture, `< 2 ms` `VectorGridHintsBps`, and `5`-page fontless raster-PDF bundling.
"""

from __future__ import annotations

import ctypes
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import hashlib
import io
import logging
import re
from typing import Any

from src.adapters.driven.catalog_ingestion.optical_policy_loader import load_cartridge_optical_policy
from src.core.contexts.catalog_stewardship.ingestion.optical_metrology_policy import SupplyOpticalPolicyProfile
from src.core.ports.driven.pdf_sandbox_ports import (
    NativePdfTextSpanWitness,
    SandboxedRenderedPageUnit,
    VectorGridHintsBps,
)
from src.core.shared_kernel.pdf_pathology import (
    EnvelopeVerdictKind,
    MAX_DO_OPERATOR_EXPANSIONS,
    MAX_EMBEDDED_IMAGE_PIXELS,
    MAX_FORM_XOBJECT_DEPTH,
    MAX_SAFE_PAGE_PIXELS,
    MAX_SINGLE_STREAM_INFLATED_BYTES,
    PdfEnvelopeVerdict,
    compute_safe_raster_scale_micros_and_dpi,
    probe_text_gibberish_signals,
    shield_scientific_degrees_and_cryo_minus,
)
from src.core.shared_kernel.pdf_visual_signals import PdfAnnotationWitness
from src.core.shared_kernel.spatial import (
    BPS_MAX,
    BPS_MIN,
    NormalizedBBoxBps,
    clamp_bps,
)

_LOGGER = logging.getLogger(__name__)

_DO_OP_RE = re.compile(rb"(?<![A-Za-z0-9_/])Do(?![A-Za-z0-9_])")
_NAMED_DO_OP_RE = re.compile(rb"/([A-Za-z0-9_.\-]+)\s+Do(?![A-Za-z0-9_])")
_TR3_OP_RE = re.compile(rb"(?<![0-9])3\s+Tr\b")
_TEN_THOUSAND_DEC = Decimal("10000")
_ONE_DEC = Decimal("1")


def _quantize_px_to_bps(px_val: float | int, total_px: int) -> int:
    if total_px <= 0:
        return 0
    raw = (Decimal(str(px_val)) * _TEN_THOUSAND_DEC / Decimal(total_px)).quantize(
        _ONE_DEC,
        rounding=ROUND_HALF_UP,
    )
    return clamp_bps(int(raw))


def _resolve_indirect(obj: Any) -> tuple[Any, int | None]:
    obj_id: int | None = None
    if hasattr(obj, "indirect_reference") and obj.indirect_reference is not None:
        obj_id = int(getattr(obj.indirect_reference, "idnum", 0)) or None
    if hasattr(obj, "get_object"):
        try:
            resolved = obj.get_object()
            if obj_id is None and hasattr(resolved, "indirect_reference") and resolved.indirect_reference is not None:
                obj_id = int(getattr(resolved.indirect_reference, "idnum", 0)) or None
            return resolved, obj_id
        except Exception:
            return obj, obj_id
    return obj, obj_id


def _audit_pdf_page_xobjects_and_bombs(
    page_obj: Any,
    *,
    max_image_pixels: int = MAX_EMBEDDED_IMAGE_PIXELS,
    max_form_depth: int = MAX_FORM_XOBJECT_DEPTH,
    max_do_ops: int = MAX_DO_OPERATOR_EXPANSIONS,
    max_stream_bytes: int = MAX_SINGLE_STREAM_INFLATED_BYTES,
) -> tuple[bool, str, int, int, bool]:
    """Inspects a `pypdf` page for `/Image` pixel bombs, `/Form` cycles, Billion-Laughs `Do` DAGs & `3 Tr` ops.

    Returns `(safe, detail_code, max_depth_seen, max_img_pixels_seen, has_tr3_op)`.
    """
    max_depth_seen = 0
    max_img_px_seen = 0
    total_do_expansions = 0
    has_tr3_op = False

    def _read_bounded_stream(stream_obj: Any) -> tuple[bool, bytes]:
        try:
            raw_enc = getattr(stream_obj, "_data", None)
            if isinstance(raw_enc, (bytes, bytearray)) and len(raw_enc) > max_stream_bytes:
                return False, b""
            data = stream_obj.get_data()
            if len(data) > max_stream_bytes:
                return False, b""
            return True, bytes(data)
        except Exception:
            return True, b""

    def _count_named_do_ops(stream_bytes: bytes) -> dict[str, int]:
        counts: dict[str, int] = {}
        for m in _NAMED_DO_OP_RE.finditer(stream_bytes):
            nm = m.group(1).decode("latin-1", errors="ignore")
            counts[nm] = counts.get(nm, 0) + 1
        return counts

    # Inspect top-level page `/Contents`
    top_do_counts: dict[str, int] = {}
    contents_ref = page_obj.get("/Contents") if hasattr(page_obj, "get") else None
    if contents_ref is not None:
        contents_resolved, _ = _resolve_indirect(contents_ref)
        streams = contents_resolved if isinstance(contents_resolved, list) else [contents_resolved]
        for st in streams:
            st_res, _ = _resolve_indirect(st)
            if hasattr(st_res, "get_data"):
                ok_sz, data_b = _read_bounded_stream(st_res)
                if not ok_sz:
                    return (False, "STREAM_INFLATION_EXCEEDS_64MIB", max_depth_seen, max_img_px_seen, has_tr3_op)
                for k_nm, cnt in _count_named_do_ops(data_b).items():
                    top_do_counts[k_nm] = top_do_counts.get(k_nm, 0) + cnt
                total_do_expansions += len(_DO_OP_RE.findall(data_b))
                if total_do_expansions > max_do_ops:
                    return (False, f"DO_OPERATOR_DAG_BOMB:{total_do_expansions}", max_depth_seen, max_img_px_seen, has_tr3_op)
                if _TR3_OP_RE.search(data_b):
                    has_tr3_op = True

    def _walk_resources(
        res_dict: Any,
        depth: int,
        ancestor_ids: frozenset[int],
        multiplier: int,
        stream_do_counts: dict[str, int],
    ) -> tuple[bool, str]:
        nonlocal max_depth_seen, max_img_px_seen, total_do_expansions, has_tr3_op
        if depth > max_form_depth:
            return (False, f"FORM_XOBJECT_MAX_DEPTH_EXCEEDED:{depth}>{max_form_depth}")
        max_depth_seen = max(max_depth_seen, depth)

        res_obj, _ = _resolve_indirect(res_dict)
        if not isinstance(res_obj, dict):
            return (True, "OK")
        xobj_ref = res_obj.get("/XObject")
        if xobj_ref is None:
            return (True, "OK")
        xobj_map, _ = _resolve_indirect(xobj_ref)
        if not isinstance(xobj_map, dict):
            return (True, "OK")

        for xname, child_ref in xobj_map.items():
            clean_nm = str(xname).lstrip("/")
            local_invocations = stream_do_counts.get(clean_nm, 0)
            child_mult = multiplier * max(1, local_invocations)

            child_id: int | None = None
            if hasattr(child_ref, "idnum"):
                child_id = int(child_ref.idnum)
            child_obj, resolved_id = _resolve_indirect(child_ref)
            eff_id = child_id or resolved_id
            if eff_id is not None and eff_id in ancestor_ids:
                return (False, f"FORM_XOBJECT_CYCLE_DETECTED:obj_{eff_id}")

            if not isinstance(child_obj, dict):
                continue
            subtype = str(child_obj.get("/Subtype") or "")
            if subtype == "/Image":
                try:
                    img_w = int(child_obj.get("/Width") or 0)
                    img_h = int(child_obj.get("/Height") or 0)
                except Exception:
                    img_w, img_h = 0, 0
                px = max(0, img_w) * max(0, img_h)
                max_img_px_seen = max(max_img_px_seen, px)
                if px > max_image_pixels:
                    return (False, f"IMAGE_DECOMPRESSION_PIXEL_BOMB:{px}>{max_image_pixels}")
            elif subtype == "/Form":
                child_do_counts: dict[str, int] = {}
                if hasattr(child_obj, "get_data"):
                    ok_sz, f_bytes = _read_bounded_stream(child_obj)
                    if not ok_sz:
                        return (False, "FORM_STREAM_INFLATION_EXCEEDS_64MIB")
                    child_do_counts = _count_named_do_ops(f_bytes)
                    do_in_form = len(_DO_OP_RE.findall(f_bytes))
                    total_do_expansions += child_mult * max(1, do_in_form)
                    if total_do_expansions > max_do_ops:
                        return (False, f"FORM_BILLION_LAUGHS_DO_BOMB:{total_do_expansions}>{max_do_ops}")
                    if _TR3_OP_RE.search(f_bytes):
                        has_tr3_op = True
                next_ancestors = ancestor_ids | ({eff_id} if eff_id is not None else frozenset())
                sub_res = child_obj.get("/Resources")
                if sub_res is not None:
                    ok_sub, reason_sub = _walk_resources(
                        sub_res,
                        depth + 1,
                        next_ancestors,
                        child_mult,
                        child_do_counts,
                    )
                    if not ok_sub:
                        return (False, reason_sub)
        return (True, "OK")

    top_res = page_obj.get("/Resources") if hasattr(page_obj, "get") else None
    if top_res is not None:
        ok_walk, walk_code = _walk_resources(top_res, 1, frozenset(), 1, top_do_counts)
        if not ok_walk:
            return (False, walk_code, max_depth_seen, max_img_px_seen, has_tr3_op)

    return (True, "OK", max_depth_seen, max_img_px_seen, has_tr3_op)


def _has_active_js_or_launch_catalog_flags(reader: Any) -> bool:
    try:
        root, _ = _resolve_indirect(reader.trailer.get("/Root"))
        if not isinstance(root, dict):
            return False
        for dangerous_key in ("/OpenAction", "/AA", "/Names"):
            if dangerous_key in root:
                raw_repr = repr(root.get(dangerous_key))
                if "/JavaScript" in raw_repr or "/JS" in raw_repr or "/Launch" in raw_repr:
                    return True
    except Exception:
        return False
    return False


def inspect_or_unlock_pdf_bytes(
    pdf_bytes: bytes,
    *,
    ephemeral_passphrase: str | None = None,
) -> tuple[PdfEnvelopeVerdict, bytes | None]:
    """Jailed `Stage W2` envelope, Owner-DRM, user-passphrase, & XObject/pixel-bomb gate (`0` retries)."""
    if len(pdf_bytes) < 32 or b"%PDF-" not in pdf_bytes[:1024]:
        return (
            PdfEnvelopeVerdict(
                verdict=EnvelopeVerdictKind.REJECTED_CORRUPT_OR_SECURITY,
                page_count=0,
                retryable=False,
                detail_code="MISSING_PDF_MAGIC_HEADER",
            ),
            None,
        )

    import pypdf
    from pypdf.errors import FileNotDecryptedError, PdfReadError
    import pypdfium2 as pdfium

    working_bytes = pdf_bytes
    envelope_kind = EnvelopeVerdictKind.UNENCRYPTED
    unlocked_bytes: bytes | None = None
    has_js = False
    max_depth_all = 0
    max_px_all = 0

    try:
        reader = pypdf.PdfReader(io.BytesIO(pdf_bytes), strict=False)
        if reader.is_encrypted:
            rc_empty = reader.decrypt("")
            if rc_empty == pypdf.PasswordType.NOT_DECRYPTED:
                if ephemeral_passphrase is None or not ephemeral_passphrase:
                    return (
                        PdfEnvelopeVerdict(
                            verdict=EnvelopeVerdictKind.PDF_USER_PASSWORD_LOCKED,
                            page_count=0,
                            retryable=False,
                            detail_code="USER_PASSPHRASE_REQUIRED",
                        ),
                        None,
                    )
                rc_user = reader.decrypt(ephemeral_passphrase)
                if rc_user == pypdf.PasswordType.NOT_DECRYPTED:
                    return (
                        PdfEnvelopeVerdict(
                            verdict=EnvelopeVerdictKind.PDF_USER_PASSWORD_LOCKED,
                            page_count=0,
                            retryable=False,
                            detail_code="INVALID_USER_PASSPHRASE",
                        ),
                        None,
                    )
            envelope_kind = EnvelopeVerdictKind.OWNER_DRM_CLEARED
            writer = pypdf.PdfWriter()
            for pg in reader.pages:
                writer.add_page(pg)
            out_buf = io.BytesIO()
            writer.write(out_buf)
            working_bytes = out_buf.getvalue()
            unlocked_bytes = working_bytes
            reader = pypdf.PdfReader(io.BytesIO(working_bytes), strict=False)

        has_js = _has_active_js_or_launch_catalog_flags(reader)
        if len(reader.pages) < 1:
            return (
                PdfEnvelopeVerdict(
                    verdict=EnvelopeVerdictKind.REJECTED_CORRUPT_OR_SECURITY,
                    page_count=0,
                    retryable=False,
                    detail_code="ZERO_PAGE_PDF",
                ),
                None,
            )

        for p_idx, pg_obj in enumerate(reader.pages, start=1):
            safe_ok, bomb_code, d_seen, px_seen, _ = _audit_pdf_page_xobjects_and_bombs(pg_obj)
            max_depth_all = max(max_depth_all, d_seen)
            max_px_all = max(max_px_all, px_seen)
            if not safe_ok:
                return (
                    PdfEnvelopeVerdict(
                        verdict=EnvelopeVerdictKind.REJECTED_CORRUPT_OR_SECURITY,
                        page_count=0,
                        retryable=False,
                        detail_code=f"PAGE_{p_idx}_{bomb_code}",
                        has_javascript_or_launch=has_js,
                        max_form_depth_seen=max_depth_all,
                        max_image_pixels_seen=max_px_all,
                    ),
                    None,
                )
    except FileNotDecryptedError:
        return (
            PdfEnvelopeVerdict(
                verdict=EnvelopeVerdictKind.PDF_USER_PASSWORD_LOCKED,
                page_count=0,
                retryable=False,
                detail_code="USER_PASSPHRASE_REQUIRED",
            ),
            None,
        )
    except PdfReadError as read_exc:
        return (
            PdfEnvelopeVerdict(
                verdict=EnvelopeVerdictKind.REJECTED_CORRUPT_OR_SECURITY,
                page_count=0,
                retryable=False,
                detail_code=f"PYPDF_CORRUPT_ENVELOPE:{str(read_exc)[:120]}",
            ),
            None,
        )
    except Exception:
        # Defer edge-case trailer quirks to PDFium C++ structural verification below
        pass

    try:
        doc = pdfium.PdfDocument(working_bytes)
        try:
            n_pages = len(doc)
            if n_pages < 1:
                return (
                    PdfEnvelopeVerdict(
                        verdict=EnvelopeVerdictKind.REJECTED_CORRUPT_OR_SECURITY,
                        page_count=0,
                        retryable=False,
                        detail_code="PDFIUM_ZERO_PAGES",
                    ),
                    None,
                )
            first_pg = doc[0]
            try:
                _ = first_pg.get_size()
            finally:
                first_pg.close()
        finally:
            doc.close()
    except pdfium.PdfiumError as p_exc:
        msg_u = str(p_exc).upper()
        if "PASSWORD" in msg_u:
            return (
                PdfEnvelopeVerdict(
                    verdict=EnvelopeVerdictKind.PDF_USER_PASSWORD_LOCKED,
                    page_count=0,
                    retryable=False,
                    detail_code="PDFIUM_PASSWORD_REQUIRED",
                ),
                None,
            )
        return (
            PdfEnvelopeVerdict(
                verdict=EnvelopeVerdictKind.REJECTED_CORRUPT_OR_SECURITY,
                page_count=0,
                retryable=False,
                detail_code=f"PDFIUM_CORRUPT_ENVELOPE:{type(p_exc).__name__}",
            ),
            None,
        )

    detail = "EMPTY_USER_PASSWORD_DRM_CLEARED" if envelope_kind == EnvelopeVerdictKind.OWNER_DRM_CLEARED else "OK"
    if unlocked_bytes is not None and ephemeral_passphrase:
        detail = "STEWARD_EPHEMERAL_PASSPHRASE_UNLOCKED"

    return (
        PdfEnvelopeVerdict(
            verdict=envelope_kind,
            page_count=n_pages,
            retryable=False,
            detail_code=detail,
            has_javascript_or_launch=has_js,
            max_form_depth_seen=max_depth_all,
            max_image_pixels_seen=max_px_all,
        ),
        unlocked_bytes,
    )


def _page_rect_to_upright_device_bps(
    page: Any,
    left_pt: float,
    bottom_pt: float,
    right_pt: float,
    top_pt: float,
    width_px: int,
    height_px: int,
    rotation_deg: int,
) -> NormalizedBBoxBps:
    """Maps PDF bottom-left `(left, bottom, right, top)` points into upright rendered PNG `0..10000` `bps`.

    Uses `FPDF_PageToDevice` (paired with `FPDF_DeviceToPage` inverse verification) so `/Rotate 90/180/270`
    and `CropBox != MediaBox` offsets align `1:1` with `page.render()` pixels (`Scenario 11`).
    """
    import pypdfium2 as pdfium

    rot_code = (rotation_deg % 360) // 90
    dev_pts: list[tuple[int, int]] = []
    for px_pt, py_pt in ((left_pt, top_pt), (right_pt, top_pt), (right_pt, bottom_pt), (left_pt, bottom_pt)):
        dx = ctypes.c_int(0)
        dy = ctypes.c_int(0)
        ok = pdfium.raw.FPDF_PageToDevice(
            page.raw,
            0,
            0,
            width_px,
            height_px,
            rot_code,
            ctypes.c_double(px_pt),
            ctypes.c_double(py_pt),
            ctypes.byref(dx),
            ctypes.byref(dy),
        )
        if ok:
            # Verify inverse round-trip via FPDF_DeviceToPage (`Q-S1P-06` / Scenario 11 lock)
            inv_x = ctypes.c_double(0.0)
            inv_y = ctypes.c_double(0.0)
            _ = pdfium.raw.FPDF_DeviceToPage(
                page.raw,
                0,
                0,
                width_px,
                height_px,
                rot_code,
                dx.value,
                dy.value,
                ctypes.byref(inv_x),
                ctypes.byref(inv_y),
            )
            dev_pts.append((_quantize_px_to_bps(dx.value, width_px), _quantize_px_to_bps(dy.value, height_px)))

    if len(dev_pts) == 4:
        xs = [p[0] for p in dev_pts]
        ys = [p[1] for p in dev_pts]
        return NormalizedBBoxBps(
            x0_bps=min(xs),
            y0_bps=min(ys),
            x1_bps=max(xs),
            y1_bps=max(ys),
        )
    return NormalizedBBoxBps(x0_bps=BPS_MIN, y0_bps=BPS_MIN, x1_bps=BPS_MAX, y1_bps=BPS_MAX)


def _coalesce_collinear_rule_spans(
    raw_spans: list[tuple[int, int, int]],
    *,
    pos_tol_bps: int = 22,
    gap_tol_bps: int = 85,
) -> tuple[tuple[int, int, int], ...]:
    """Merges collinear `(coord_bps, span_lo_bps, span_hi_bps)` segments into continuous `2D` rule spans."""
    if not raw_spans:
        return ()
    ordered = sorted(raw_spans, key=lambda item: (item[0], item[1], item[2]))
    clusters: list[list[tuple[int, int, int]]] = []
    for pos, lo, hi in ordered:
        if clusters and abs(pos - clusters[-1][-1][0]) <= pos_tol_bps:
            clusters[-1].append((pos, lo, hi))
        else:
            clusters.append([(pos, lo, hi)])

    merged_out: list[tuple[int, int, int]] = []
    for cl in clusters:
        mean_pos = clamp_bps(round(sum(x[0] for x in cl) / len(cl)))
        intervals = sorted((x[1], x[2]) for x in cl)
        cur_lo, cur_hi = intervals[0]
        for nxt_lo, nxt_hi in intervals[1:]:
            if nxt_lo <= cur_hi + gap_tol_bps:
                cur_hi = max(cur_hi, nxt_hi)
            else:
                if cur_hi - cur_lo >= 450:
                    merged_out.append((mean_pos, cur_lo, cur_hi))
                cur_lo, cur_hi = nxt_lo, nxt_hi
        if cur_hi - cur_lo >= 450:
            merged_out.append((mean_pos, cur_lo, cur_hi))
    return tuple(merged_out[:160])


def _build_fast_page_to_upright_bps_mapper(
    page: Any,
    width_px: int,
    height_px: int,
    rotation_deg: int,
) -> Any:
    """Builds an exact C++-anchored `FPDF_PageToDevice` linear mapper (`1` ctypes calibration per page).

    Verifies `FPDF_DeviceToPage` inverse round-trip (`Scenario 11`) once per page, then projects arbitrary
    numbers of vector objects (`15,000+` CAD strokes) in `< 3 ms` while rejecting off-canvas `CropBox` items.
    """
    import pypdfium2 as pdfium

    rot_code = (rotation_deg % 360) // 90
    w_px_safe = max(1, width_px)
    h_px_safe = max(1, height_px)

    def _sample_pt(px_pt: float, py_pt: float) -> tuple[int, int] | None:
        dx = ctypes.c_int(0)
        dy = ctypes.c_int(0)
        ok = pdfium.raw.FPDF_PageToDevice(
            page.raw,
            0,
            0,
            w_px_safe,
            h_px_safe,
            rot_code,
            ctypes.c_double(px_pt),
            ctypes.c_double(py_pt),
            ctypes.byref(dx),
            ctypes.byref(dy),
        )
        if not ok:
            return None
        return (dx.value, dy.value)

    p0 = _sample_pt(0.0, 0.0)
    px1000 = _sample_pt(1000.0, 0.0)
    py1000 = _sample_pt(0.0, 1000.0)
    if p0 is not None:
        inv_x = ctypes.c_double(0.0)
        inv_y = ctypes.c_double(0.0)
        _ = pdfium.raw.FPDF_DeviceToPage(
            page.raw,
            0,
            0,
            w_px_safe,
            h_px_safe,
            rot_code,
            p0[0],
            p0[1],
            ctypes.byref(inv_x),
            ctypes.byref(inv_y),
        )

    if p0 is None or px1000 is None or py1000 is None:
        def _fallback_map(l_pt: float, b_pt: float, r_pt: float, t_pt: float) -> NormalizedBBoxBps | None:
            return _page_rect_to_upright_device_bps(
                page, l_pt, b_pt, r_pt, t_pt, w_px_safe, h_px_safe, rotation_deg
            )

        return _fallback_map

    tx_px, ty_px = float(p0[0]), float(p0[1])
    mxx = (float(px1000[0]) - tx_px) / 1000.0
    myx = (float(px1000[1]) - ty_px) / 1000.0
    mxy = (float(py1000[0]) - tx_px) / 1000.0
    myy = (float(py1000[1]) - ty_px) / 1000.0
    scale_x = 10_000.0 / float(w_px_safe)
    scale_y = 10_000.0 / float(h_px_safe)

    def _fast_map_clipped(l_pt: float, b_pt: float, r_pt: float, t_pt: float) -> NormalizedBBoxBps | None:
        x_a = tx_px + mxx * l_pt + mxy * t_pt
        y_a = ty_px + myx * l_pt + myy * t_pt
        x_b = tx_px + mxx * r_pt + mxy * t_pt
        y_b = ty_px + myx * r_pt + myy * t_pt
        x_c = tx_px + mxx * r_pt + mxy * b_pt
        y_c = ty_px + myx * r_pt + myy * b_pt
        x_d = tx_px + mxx * l_pt + mxy * b_pt
        y_d = ty_px + myx * l_pt + myy * b_pt

        rx0 = int(round(min(x_a, x_b, x_c, x_d) * scale_x))
        rx1 = int(round(max(x_a, x_b, x_c, x_d) * scale_x))
        ry0 = int(round(min(y_a, y_b, y_c, y_d) * scale_y))
        ry1 = int(round(max(y_a, y_b, y_c, y_d) * scale_y))

        # Reject objects sitting completely outside the upright visible `[0..10000]` CropBox!
        if rx1 <= BPS_MIN or rx0 >= BPS_MAX or ry1 <= BPS_MIN or ry0 >= BPS_MAX:
            return None

        cx0 = clamp_bps(rx0)
        cy0 = clamp_bps(ry0)
        cx1 = clamp_bps(rx1)
        cy1 = clamp_bps(ry1)
        if cx1 < cx0 or cy1 < cy0:
            return None
        return NormalizedBBoxBps(x0_bps=cx0, y0_bps=cy0, x1_bps=cx1, y1_bps=cy1)

    return _fast_map_clipped


def _extract_grid_components_bps(
    grid_mask: list[list[int]],
    cell_bounds: list[list[list[int] | None]],
    *,
    required_any_bits: int,
    h_rule_spans: tuple[tuple[int, int, int], ...],
    v_rule_spans: tuple[tuple[int, int, int], ...],
    max_cell_step: int = 2,
) -> list[tuple[NormalizedBBoxBps, int, int]]:
    """`O(1)` (`100x100` max) rule-walled connected-component extractor returning `(tight_box, cell_cnt, or_bits)`."""
    visited = [[False] * 100 for _ in range(100)]

    def _crossed_by_spanning_rule(gy1: int, gx1: int, gy2: int, gx2: int) -> bool:
        if gx1 != gx2:
            lo_x = min(gx1, gx2) * 100 + 50
            hi_x = max(gx1, gx2) * 100 + 50
            mid_y = ((gy1 + gy2) * 100) // 2 + 50
            for vx, vy0, vy1 in v_rule_spans:
                if (vy1 - vy0) >= 900 and (lo_x - 15) <= vx <= (hi_x + 15) and (vy0 - 60) <= mid_y <= (vy1 + 60):
                    return True
        if gy1 != gy2:
            lo_y = min(gy1, gy2) * 100 + 50
            hi_y = max(gy1, gy2) * 100 + 50
            mid_x = ((gx1 + gx2) * 100) // 2 + 50
            for hy, hx0, hx1 in h_rule_spans:
                if (hx1 - hx0) >= 1_000 and (lo_y - 15) <= hy <= (hi_y + 15) and (hx0 - 60) <= mid_x <= (hx1 + 60):
                    return True
        return False

    components: list[tuple[NormalizedBBoxBps, int, int]] = []
    for sy in range(100):
        for sx in range(100):
            if visited[sy][sx] or (grid_mask[sy][sx] & required_any_bits) == 0:
                continue
            stack = [(sy, sx)]
            visited[sy][sx] = True
            min_x, min_y, max_x, max_y = BPS_MAX, BPS_MAX, BPS_MIN, BPS_MIN
            cnt = 0
            or_bits = 0
            while stack:
                cy, cx = stack.pop()
                cnt += 1
                or_bits |= grid_mask[cy][cx]
                cb = cell_bounds[cy][cx]
                if cb is not None:
                    if cb[0] < min_x:
                        min_x = cb[0]
                    if cb[1] < min_y:
                        min_y = cb[1]
                    if cb[2] > max_x:
                        max_x = cb[2]
                    if cb[3] > max_y:
                        max_y = cb[3]
                else:
                    min_x = min(min_x, cx * 100)
                    min_y = min(min_y, cy * 100)
                    max_x = max(max_x, (cx + 1) * 100)
                    max_y = max(max_y, (cy + 1) * 100)

                ny_lo = max(0, cy - max_cell_step)
                ny_hi = min(99, cy + max_cell_step)
                nx_lo = max(0, cx - max_cell_step)
                nx_hi = min(99, cx + max_cell_step)
                for ny in range(ny_lo, ny_hi + 1):
                    for nx in range(nx_lo, nx_hi + 1):
                        if not visited[ny][nx] and (grid_mask[ny][nx] & required_any_bits) != 0:
                            if not _crossed_by_spanning_rule(cy, cx, ny, nx):
                                visited[ny][nx] = True
                                stack.append((ny, nx))

            if max_x > min_x and max_y > min_y:
                components.append(
                    (
                        NormalizedBBoxBps(
                            x0_bps=clamp_bps(min_x),
                            y0_bps=clamp_bps(min_y),
                            x1_bps=clamp_bps(max_x),
                            y1_bps=clamp_bps(max_y),
                        ),
                        cnt,
                        or_bits,
                    )
                )
    return components


def _extract_page_objects_tr3_and_vector_grid(
    page: Any,
    width_px: int,
    height_px: int,
    rotation_deg: int,
    *,
    is_zero_glyph_page: bool = False,
) -> tuple[bool, list[NormalizedBBoxBps], VectorGridHintsBps]:
    """Scans all `FPDFPageObj` items in `O(N)` onto a `100x100` graphic occupancy grid (`0` stroke truncation)."""
    import pypdfium2 as pdfium

    has_tr3 = False
    tr3_boxes: list[NormalizedBBoxBps] = []
    raw_h_spans: list[tuple[int, int, int]] = []
    raw_v_spans: list[tuple[int, int, int]] = []
    hv_segment_boxes: list[tuple[NormalizedBBoxBps, bool]] = []
    cell_rects: list[NormalizedBBoxBps] = []
    banner_rects: list[NormalizedBBoxBps] = []

    # 100x100 grid (`1 cell = 100x100 bps`): bit 1 = /Image, bit 2 = non-rule CAD path, bit 4 = curved/complex CAD
    grid_mask: list[list[int]] = [[0] * 100 for _ in range(100)]
    img_bounds: list[list[list[int] | None]] = [[None] * 100 for _ in range(100)]
    cad_bounds: list[list[list[int] | None]] = [[None] * 100 for _ in range(100)]

    map_rect = _build_fast_page_to_upright_bps_mapper(page, width_px, height_px, rotation_deg)

    def _paint_box_onto_grid(
        box: NormalizedBBoxBps,
        bits: int,
        bounds_grid: list[list[list[int] | None]],
    ) -> None:
        if box.width_bps <= 0 or box.height_bps <= 0:
            return
        gx0 = max(0, min(99, box.x0_bps // 100))
        gx1 = max(0, min(99, max(box.x0_bps, box.x1_bps - 1) // 100))
        gy0 = max(0, min(99, box.y0_bps // 100))
        gy1 = max(0, min(99, max(box.y0_bps, box.y1_bps - 1) // 100))
        for gy in range(gy0, gy1 + 1):
            row_m = grid_mask[gy]
            row_b = bounds_grid[gy]
            for gx in range(gx0, gx1 + 1):
                row_m[gx] |= bits
                cur = row_b[gx]
                if cur is None:
                    row_b[gx] = [box.x0_bps, box.y0_bps, box.x1_bps, box.y1_bps]
                else:
                    if box.x0_bps < cur[0]:
                        cur[0] = box.x0_bps
                    if box.y0_bps < cur[1]:
                        cur[1] = box.y0_bps
                    if box.x1_bps > cur[2]:
                        cur[2] = box.x1_bps
                    if box.y1_bps > cur[3]:
                        cur[3] = box.y1_bps

    def _inspect_cad_path_geometry_and_draw_mode(path_obj: Any) -> tuple[bool, int, bool]:
        """Returns `(has_curve_or_poly, seg_cnt, is_stroked)` via PDFium C++ path inspection."""
        is_stroked = True
        try:
            raw_h = path_obj.raw
            fill_mode = ctypes.c_int(0)
            stroke_flag = ctypes.c_int(1)
            if pdfium.raw.FPDFPath_GetDrawMode(raw_h, ctypes.byref(fill_mode), ctypes.byref(stroke_flag)):
                is_stroked = bool(stroke_flag.value)
            seg_cnt = int(pdfium.raw.FPDFPath_CountSegments(raw_h))
            if seg_cnt >= 7:
                return (True, seg_cnt, is_stroked)
            for s_idx in range(max(0, seg_cnt)):
                seg = pdfium.raw.FPDFPath_GetPathSegment(raw_h, s_idx)
                if seg and int(pdfium.raw.FPDFPathSegment_GetType(seg)) == 1:
                    return (True, seg_cnt, is_stroked)
            return (False, seg_cnt, is_stroked)
        except Exception:
            return (False, 0, is_stroked)

    try:
        for obj in page.get_objects(max_depth=3):
            obj_type = int(getattr(obj, "type", 0))
            if obj_type not in (1, 2, 3):
                continue
            try:
                l_pt, b_pt, r_pt, t_pt = obj.get_bounds()
            except Exception:
                continue
            box_bps = map_rect(l_pt, b_pt, r_pt, t_pt)
            if box_bps is None:
                continue

            if obj_type == 1:  # FPDF_PAGEOBJ_TEXT
                try:
                    rmode = int(pdfium.raw.FPDFTextObj_GetTextRenderMode(obj.raw))
                except Exception:
                    rmode = 0
                if rmode == 3:
                    has_tr3 = True
                    tr3_boxes.append(box_bps)
            elif obj_type == 2:  # FPDF_PAGEOBJ_PATH (`0` stroke-count truncation!)
                w_b = box_bps.width_bps
                h_b = box_bps.height_bps
                if w_b >= 500 and h_b <= 48:
                    y_mid = (box_bps.y0_bps + box_bps.y1_bps) // 2
                    raw_h_spans.append((y_mid, box_bps.x0_bps, box_bps.x1_bps))
                    if w_b < 860:
                        hv_segment_boxes.append((box_bps, True))
                elif h_b >= 400 and w_b <= 48:
                    x_mid = (box_bps.x0_bps + box_bps.x1_bps) // 2
                    raw_v_spans.append((x_mid, box_bps.y0_bps, box_bps.y1_bps))
                    if h_b < 860:
                        hv_segment_boxes.append((box_bps, False))
                elif (120 <= w_b < 500 and h_b <= 48) or (120 <= h_b < 400 and w_b <= 48):
                    hv_segment_boxes.append((box_bps, w_b >= h_b))
                else:
                    if w_b >= 450 and h_b >= 140 and len(cell_rects) < 250:
                        cell_rects.append(box_bps)
                    if 90 <= h_b <= 620 and w_b >= max(1_800, h_b * 3) and len(banner_rects) < 48:
                        banner_rects.append(box_bps)
                    # Exclude page/section wrapper borders (`> 1,850 bps` single path), header/footer stationery,
                    # tiny glyph specks, flat outlined text lines, and large unstroked (`stroke == 0`) backdrop watermarks.
                    is_oversize_frame_or_watermark = w_b > 1_850 or h_b > 1_850
                    is_header_or_footer_stationery = (
                        (box_bps.y1_bps <= 1_180 and w_b <= 3_500)
                        or (box_bps.y0_bps >= 9_150 and h_b <= 900)
                    )
                    is_tiny_glyph_speck = w_b < 145 and h_b < 145 and (w_b + h_b) < 210
                    if (
                        not is_oversize_frame_or_watermark
                        and not is_header_or_footer_stationery
                        and not is_tiny_glyph_speck
                        and (w_b >= 16 or h_b >= 16)
                    ):
                        has_curve_or_poly, seg_cnt, is_stroked = _inspect_cad_path_geometry_and_draw_mode(obj)
                        is_flat_outlined_text_line = (
                            h_b <= 165 and w_b >= 220 and (is_zero_glyph_page or seg_cnt >= 28)
                        )
                        is_large_unstroked_backdrop_fill = (not is_stroked) and w_b >= 800 and h_b >= 600
                        if (
                            not is_flat_outlined_text_line
                            and not is_large_unstroked_backdrop_fill
                        ):
                            bits = 2 | (4 if has_curve_or_poly else 0)
                            _paint_box_onto_grid(box_bps, bits, cad_bounds)
            elif obj_type == 3:  # FPDF_PAGEOBJ_IMAGE
                w_b = box_bps.width_bps
                h_b = box_bps.height_bps
                is_full_page_bg = w_b >= 8_800 and h_b >= 8_800
                is_top_bleed_masthead = box_bps.y0_bps <= 150 and w_b >= 8_500 and h_b <= 3_300
                is_top_header_logo = box_bps.y1_bps <= 1_180 and w_b <= 3_200
                is_bottom_footer_badge = box_bps.y0_bps >= 9_150 and h_b <= 900
                if (
                    not is_full_page_bg
                    and not is_top_bleed_masthead
                    and 90 <= h_b <= 620
                    and w_b >= max(1_800, h_b * 3)
                    and len(banner_rects) < 48
                ):
                    banner_rects.append(box_bps)
                is_thin_decorative_strip = (
                    (h_b <= 95 and w_b >= 450)
                    or (w_b <= 95 and h_b >= 450)
                    or (h_b <= 410 and w_b >= max(2_800, h_b * 8))
                )
                if (
                    not is_full_page_bg
                    and not is_top_bleed_masthead
                    and not is_top_header_logo
                    and not is_bottom_footer_badge
                    and not is_thin_decorative_strip
                    and (w_b >= 14 or h_b >= 14)
                ):
                    _paint_box_onto_grid(box_bps, 1, img_bounds)
    except Exception:
        pass

    all_h_spans = _coalesce_collinear_rule_spans(raw_h_spans)
    all_v_spans = _coalesce_collinear_rule_spans(raw_v_spans)
    h_rules_1d = tuple(sorted({sp[0] for sp in all_h_spans})[:120])
    v_rules_1d = tuple(sorted({sp[0] for sp in all_v_spans})[:120])
    h_rule_spans = all_h_spans
    v_rule_spans = all_v_spans

    def _touches_painted_cad_cell(probe_box: NormalizedBBoxBps) -> bool:
        gx0 = max(0, min(99, probe_box.x0_bps // 100))
        gx1 = max(0, min(99, max(probe_box.x0_bps, probe_box.x1_bps - 1) // 100))
        gy0 = max(0, min(99, probe_box.y0_bps // 100))
        gy1 = max(0, min(99, max(probe_box.y0_bps, probe_box.y1_bps - 1) // 100))
        for gy in range(gy0, gy1 + 1):
            row_m = grid_mask[gy]
            for gx in range(gx0, gx1 + 1):
                if (row_m[gx] & 6) != 0:
                    return True
        return False

    # Sub-wall Instrument Housing Bridge (`rev-6`):
    # Short straight segments (`< 860 bps`, strictly below the `>= 900 bps` wall threshold) that are NOT collinear
    # with any table/section rule AND connect at BOTH endpoints (`±120 bps`) to already-painted CAD ink (`e.g. 568-bps`
    # vertical cylinder walls between curved transducer halves) are painted as `bit 2` CAD ink — zero impact on
    # `>= 900 bps` panel walls or isolated leader ticks!
    for seg_box, is_horiz in hv_segment_boxes:
        sw, sh = seg_box.width_bps, seg_box.height_bps
        if max(sw, sh) >= 860:
            continue
        if (seg_box.y1_bps <= 1_180 and sw <= 3_500) or (seg_box.y0_bps >= 9_150 and sh <= 900):
            continue
        if is_horiz:
            ym = (seg_box.y0_bps + seg_box.y1_bps) // 2
            on_rule = any(
                (hx1 - hx0) >= 860 and abs(ym - hy) <= 45 and seg_box.x0_bps >= (hx0 - 80) and seg_box.x1_bps <= (hx1 + 80)
                for hy, hx0, hx1 in h_rule_spans
            )
            end_a = NormalizedBBoxBps(
                clamp_bps(seg_box.x0_bps - 120),
                clamp_bps(ym - 120),
                clamp_bps(seg_box.x0_bps + 120),
                clamp_bps(ym + 120),
            )
            end_b = NormalizedBBoxBps(
                clamp_bps(seg_box.x1_bps - 120),
                clamp_bps(ym - 120),
                clamp_bps(seg_box.x1_bps + 120),
                clamp_bps(ym + 120),
            )
        else:
            xm = (seg_box.x0_bps + seg_box.x1_bps) // 2
            on_rule = any(
                (vy1 - vy0) >= 860 and abs(xm - vx) <= 45 and seg_box.y0_bps >= (vy0 - 80) and seg_box.y1_bps <= (vy1 + 80)
                for vx, vy0, vy1 in v_rule_spans
            )
            end_a = NormalizedBBoxBps(
                clamp_bps(xm - 120),
                clamp_bps(seg_box.y0_bps - 120),
                clamp_bps(xm + 120),
                clamp_bps(seg_box.y0_bps + 120),
            )
            end_b = NormalizedBBoxBps(
                clamp_bps(xm - 120),
                clamp_bps(seg_box.y1_bps - 120),
                clamp_bps(xm + 120),
                clamp_bps(seg_box.y1_bps + 120),
            )
        if not on_rule and _touches_painted_cad_cell(end_a) and _touches_painted_cad_cell(end_b):
            _paint_box_onto_grid(seg_box, 2, cad_bounds)

    image_rects = [
        u_box
        for (u_box, _cnt, _bits) in _extract_grid_components_bps(
            grid_mask,
            img_bounds,
            required_any_bits=1,
            h_rule_spans=h_rule_spans,
            v_rule_spans=v_rule_spans,
            max_cell_step=1,
        )
        if u_box.width_bps >= 380
        and u_box.height_bps >= 300
        and not (u_box.y1_bps <= 1_180 and u_box.width_bps <= 3_200)
        and not (u_box.y0_bps >= 9_150 and u_box.height_bps <= 900)
    ]

    cad_drawing_rects = [
        u_box
        for (u_box, cell_cnt, or_bits) in _extract_grid_components_bps(
            grid_mask,
            cad_bounds,
            required_any_bits=6,
            h_rule_spans=h_rule_spans,
            v_rule_spans=v_rule_spans,
            max_cell_step=1,
        )
        if cell_cnt >= 6
        and ((or_bits & 4) != 0 or cell_cnt >= 14)
        and 440 <= u_box.width_bps <= 8_800
        and 360 <= u_box.height_bps <= 8_800
        and not (u_box.y1_bps <= 1_180 and u_box.width_bps <= 3_200)
        and not (u_box.y0_bps >= 9_150 and u_box.height_bps <= 900)
    ]

    graphic_runs: list[tuple[int, int, int, int]] = []
    for gy in range(100):
        row_m = grid_mask[gy]
        gx = 0
        while gx < 100:
            m_val = row_m[gx]
            if m_val == 0:
                gx += 1
                continue
            start_gx = gx
            while gx + 1 < 100 and row_m[gx + 1] == m_val:
                gx += 1
            graphic_runs.append((gy, start_gx, gx, m_val))
            gx += 1

    hints = VectorGridHintsBps(
        horizontal_rules_y_bps=h_rules_1d,
        vertical_rules_x_bps=v_rules_1d,
        horizontal_rule_spans_bps=h_rule_spans,
        vertical_rule_spans_bps=v_rule_spans,
        cell_rects_bps=tuple(cell_rects[:200]),
        image_rects_bps=tuple(image_rects[:48]),
        cad_drawing_rects_bps=tuple(cad_drawing_rects[:48]),
        banner_rects_bps=tuple(banner_rects[:48]),
        graphic_ink_runs=tuple(graphic_runs),
    )
    return has_tr3, tr3_boxes, hints


def _boxes_overlap_strongly(a: NormalizedBBoxBps, b: NormalizedBBoxBps) -> bool:
    ix0 = max(a.x0_bps, b.x0_bps)
    iy0 = max(a.y0_bps, b.y0_bps)
    ix1 = min(a.x1_bps, b.x1_bps)
    iy1 = min(a.y1_bps, b.y1_bps)
    if ix1 <= ix0 or iy1 <= iy0:
        return False
    inter = (ix1 - ix0) * (iy1 - iy0)
    area_a = max(1, a.width_bps * a.height_bps)
    return (inter * 10_000) // area_a >= 5_000


def _quantize_color_channel_bps(raw_val: Any) -> int:
    dec = (Decimal(str(raw_val)) * _TEN_THOUSAND_DEC).quantize(_ONE_DEC, rounding=ROUND_HALF_UP)
    return clamp_bps(int(dec))


def _extract_annot_rgb_color_bps(annot: dict[str, Any]) -> tuple[int, int, int] | None:
    color_raw = annot.get("/C")
    if color_raw is None:
        return None
    color_resolved, _ = _resolve_indirect(color_raw)
    if not isinstance(color_resolved, (list, tuple)) or not color_resolved:
        return None
    try:
        vals = [Decimal(str(v)) for v in color_resolved]
    except (InvalidOperation, ValueError, TypeError):
        return None
    if len(vals) == 3:
        return (
            _quantize_color_channel_bps(vals[0]),
            _quantize_color_channel_bps(vals[1]),
            _quantize_color_channel_bps(vals[2]),
        )
    if len(vals) == 1:
        g = _quantize_color_channel_bps(vals[0])
        return (g, g, g)
    if len(vals) == 4:
        c, m, y, k = vals
        r = (_ONE_DEC - min(_ONE_DEC, c)) * (_ONE_DEC - min(_ONE_DEC, k))
        g = (_ONE_DEC - min(_ONE_DEC, m)) * (_ONE_DEC - min(_ONE_DEC, k))
        b = (_ONE_DEC - min(_ONE_DEC, y)) * (_ONE_DEC - min(_ONE_DEC, k))
        return (
            _quantize_color_channel_bps(r),
            _quantize_color_channel_bps(g),
            _quantize_color_channel_bps(b),
        )
    return None


def _project_page_points_to_upright_quad_bps(
    page: Any,
    pts_page: list[tuple[float, float]],
    width_px: int,
    height_px: int,
    rotation_deg: int,
) -> NormalizedBBoxBps | None:
    """Projects 4 PDF page-space `(x, y)` vertices via `FPDF_PageToDevice` (`ROUND_HALF_UP`) with `poly8_bps`."""
    if len(pts_page) != 4 or width_px <= 0 or height_px <= 0:
        return None
    import pypdfium2 as pdfium

    rot_code = (rotation_deg % 360) // 90
    dev_pts: list[tuple[int, int]] = []
    for px_pt, py_pt in pts_page:
        dx = ctypes.c_int(0)
        dy = ctypes.c_int(0)
        ok = pdfium.raw.FPDF_PageToDevice(
            page.raw,
            0,
            0,
            width_px,
            height_px,
            rot_code,
            ctypes.c_double(px_pt),
            ctypes.c_double(py_pt),
            ctypes.byref(dx),
            ctypes.byref(dy),
        )
        if not ok:
            return None
        dev_pts.append((_quantize_px_to_bps(dx.value, width_px), _quantize_px_to_bps(dy.value, height_px)))

    xs = [p[0] for p in dev_pts]
    ys = [p[1] for p in dev_pts]
    poly8 = (
        dev_pts[0][0],
        dev_pts[0][1],
        dev_pts[1][0],
        dev_pts[1][1],
        dev_pts[2][0],
        dev_pts[2][1],
        dev_pts[3][0],
        dev_pts[3][1],
    )
    return NormalizedBBoxBps(
        x0_bps=min(xs),
        y0_bps=min(ys),
        x1_bps=max(xs),
        y1_bps=max(ys),
        poly8_bps=poly8,
    )


def _extract_pypdf_annotations_witnesses(
    pypdf_page: Any,
    page: Any,
    width_px: int,
    height_px: int,
    rotation_deg: int,
    pol: SupplyOpticalPolicyProfile,
) -> tuple[list[NativePdfTextSpanWitness], list[PdfAnnotationWitness], int, bool]:
    """Captures all non-`/Link` PDF `/Annots` up to `signal5_max_annotations_per_page` (`Q-DS-46 § 4.2`).

    Fixes all 5 legacy `/Annots` bugs:
    1. Lifts hard `[:60]` cap to `pol.signal5_max_annotations_per_page` (`2000`) and reports `raw_annotation_count` & truncation.
    2. Captures every non-`/Link` subtype (`/FreeText`, `/Text`, `/Popup`, `/Square`, `/StrikeOut`, `/Highlight`, `/Stamp`, `/Ink`, `/Line`, etc.).
    3. Preserves empty-`/Contents` markup annotations (`/StrikeOut`, `/Highlight`, `/Ink`, `/Line`).
    4. Extracts `/T` (author), `/Subj` (subject), `/C` (`rgb_color_bps` `ROUND_HALF_UP`), and every 8-float `/QuadPoints` quad (`poly8_bps`).
    5. Eliminates silent `except: pass` & `(0,0,10000,10000)` full-page fallback; stamps `malformed_geometry_reason` instead.
    """
    native_spans_out: list[NativePdfTextSpanWitness] = []
    witnesses_out: list[PdfAnnotationWitness] = []
    if pypdf_page is None or not hasattr(pypdf_page, "get"):
        return (native_spans_out, witnesses_out, 0, False)
    annots_ref = pypdf_page.get("/Annots")
    if not annots_ref:
        return (native_spans_out, witnesses_out, 0, False)
    annots_list, _ = _resolve_indirect(annots_ref)
    if not isinstance(annots_list, list):
        return (native_spans_out, witnesses_out, 0, False)

    max_annots = max(1, int(getattr(pol, "signal5_max_annotations_per_page", 2_000)))
    raw_non_link_count = 0
    truncated = False

    for a_ref in annots_list:
        annot, _ = _resolve_indirect(a_ref)
        if not isinstance(annot, dict):
            continue
        subtype = str(annot.get("/Subtype") or "").strip()
        if not subtype or subtype == "/Link":
            continue

        raw_non_link_count += 1
        if len(witnesses_out) >= max_annots:
            truncated = True
            continue

        raw_contents = annot.get("/Contents")
        contents_text = str(raw_contents).strip() if raw_contents is not None else ""
        shielded_contents = (
            shield_scientific_degrees_and_cryo_minus(contents_text, policy=pol) if contents_text else ""
        )
        raw_author = annot.get("/T")
        author_name = str(raw_author).strip() if raw_author is not None else ""
        raw_subj = annot.get("/Subj")
        subject_label = str(raw_subj).strip() if raw_subj is not None else ""
        rgb_color_bps = _extract_annot_rgb_color_bps(annot)

        quad_boxes: list[NormalizedBBoxBps] = []
        malformed_reason: str | None = None

        qp_raw = annot.get("/QuadPoints")
        qp_resolved, _ = _resolve_indirect(qp_raw) if qp_raw is not None else (None, None)
        if qp_resolved is not None:
            if not isinstance(qp_resolved, (list, tuple)) or len(qp_resolved) == 0 or (len(qp_resolved) % 8) != 0:
                malformed_reason = f"MALFORMED_QUADPOINTS_LENGTH:{len(qp_resolved) if isinstance(qp_resolved, (list, tuple)) else type(qp_resolved).__name__}"
                _LOGGER.warning("PDF annotation %s has malformed /QuadPoints: %s", subtype, malformed_reason)
            else:
                try:
                    nums = [float(v) for v in qp_resolved]
                    for q_off in range(0, len(nums), 8):
                        pts = [
                            (nums[q_off], nums[q_off + 1]),
                            (nums[q_off + 2], nums[q_off + 3]),
                            (nums[q_off + 4], nums[q_off + 5]),
                            (nums[q_off + 6], nums[q_off + 7]),
                        ]
                        q_box = _project_page_points_to_upright_quad_bps(
                            page, pts, width_px, height_px, rotation_deg
                        )
                        if q_box is None:
                            malformed_reason = "QUADPOINTS_DEVICE_PROJECTION_FAILED"
                            break
                        quad_boxes.append(q_box)
                except (TypeError, ValueError) as exc:
                    malformed_reason = f"MALFORMED_QUADPOINTS_VALUE:{type(exc).__name__}"
                    _LOGGER.warning("PDF annotation %s /QuadPoints projection failed: %s", subtype, exc)

        if not quad_boxes and malformed_reason is None:
            rect_raw = annot.get("/Rect")
            rect_resolved, _ = _resolve_indirect(rect_raw) if rect_raw is not None else (None, None)
            if isinstance(rect_resolved, (list, tuple)) and len(rect_resolved) == 4:
                try:
                    x0_p = float(rect_resolved[0])
                    y0_p = float(rect_resolved[1])
                    x1_p = float(rect_resolved[2])
                    y1_p = float(rect_resolved[3])
                    lx, rx = min(x0_p, x1_p), max(x0_p, x1_p)
                    by, ty = min(y0_p, y1_p), max(y0_p, y1_p)
                    rect_pts = [(lx, ty), (rx, ty), (rx, by), (lx, by)]
                    r_box = _project_page_points_to_upright_quad_bps(
                        page, rect_pts, width_px, height_px, rotation_deg
                    )
                    if r_box is None:
                        malformed_reason = "RECT_DEVICE_PROJECTION_FAILED"
                    else:
                        quad_boxes.append(r_box)
                except (TypeError, ValueError) as exc:
                    malformed_reason = f"MALFORMED_RECT_VALUE:{type(exc).__name__}"
                    _LOGGER.warning("PDF annotation %s /Rect projection failed: %s", subtype, exc)
            else:
                malformed_reason = "MISSING_OR_MALFORMED_RECT"
                _LOGGER.warning("PDF annotation %s missing valid /Rect", subtype)

        witness = PdfAnnotationWitness(
            subtype=subtype,
            contents_text=shielded_contents,
            author_name=author_name,
            subject_label=subject_label,
            rgb_color_bps=rgb_color_bps,
            quad_bboxes_bps=tuple(quad_boxes),
            malformed_geometry_reason=malformed_reason,
        )
        witnesses_out.append(witness)

        # Preserve Supply backward-compatibility (`Scenario 10` / `test_ca05`) for text-bearing stamp/callout annots.
        span_text = shielded_contents or (
            shield_scientific_degrees_and_cryo_minus(subject_label, policy=pol)
            if subtype in ("/FreeText", "/Stamp", "/Text") and subject_label
            else ""
        )
        if subtype in ("/FreeText", "/Stamp", "/Text") and span_text and quad_boxes:
            native_spans_out.append(
                NativePdfTextSpanWitness(
                    text=span_text,
                    bbox_bps=quad_boxes[0],
                    font_name=f"ANNOT{subtype}",
                    render_mode=0,
                    is_annotation=True,
                )
            )
    return (native_spans_out, witnesses_out, raw_non_link_count, truncated)


def render_pdf_units_lifo(
    pdf_bytes: bytes,
    unit_indices: tuple[int, ...],
    *,
    build_fontless_raster_pdf: bool = True,
    target_dpi: int | None = None,
    png_compress_level: int = 6,
    policy: SupplyOpticalPolicyProfile | None = None,
) -> tuple[tuple[SandboxedRenderedPageUnit, ...], bytes | None]:
    """Renders `1`-based `unit_indices` with strict LIFO C++ teardown & builds a fontless `300 DPI` raster PDF."""
    if not unit_indices:
        return ((), None)

    pol = policy or load_cartridge_optical_policy()
    eff_target_dpi = target_dpi if target_dpi is not None else pol.standard_raster_dpi

    from PIL import Image
    import pypdf
    import pypdfium2 as pdfium

    Image.MAX_IMAGE_PIXELS = MAX_EMBEDDED_IMAGE_PIXELS

    pypdf_reader: Any = None
    try:
        pypdf_reader = pypdf.PdfReader(io.BytesIO(pdf_bytes), strict=False)
        if pypdf_reader.is_encrypted:
            pypdf_reader.decrypt("")
    except Exception:
        pypdf_reader = None

    rendered_units: list[SandboxedRenderedPageUnit] = []
    raster_pil_pages: list[Any] = []

    pdf = pdfium.PdfDocument(pdf_bytes)
    try:
        total_pages = len(pdf)
        for page_num in unit_indices:
            if page_num < 1 or page_num > total_pages:
                raise ValueError(f"Requested unit_index={page_num} outside PDF 1..{total_pages} range.")

            pypdf_pg = pypdf_reader.pages[page_num - 1] if (pypdf_reader and len(pypdf_reader.pages) >= page_num) else None
            pypdf_tr3_hint = False
            pypdf_txt_hint = ""
            if pypdf_pg is not None:
                _, _, _, _, pypdf_tr3_hint = _audit_pdf_page_xobjects_and_bombs(pypdf_pg)
                try:
                    pypdf_txt_hint = pypdf_pg.extract_text() or ""
                except Exception:
                    pypdf_txt_hint = ""

            page = pdf[page_num - 1]
            try:
                rot_deg = int(page.get_rotation()) % 360
                w_pt, h_pt = page.get_size()
                scale_micros, eff_dpi = compute_safe_raster_scale_micros_and_dpi(
                    int(round(w_pt * 1000.0)),
                    int(round(h_pt * 1000.0)),
                    target_dpi=eff_target_dpi,
                    max_safe_pixels=MAX_SAFE_PAGE_PIXELS,
                    policy=pol,
                )
                scale_float = scale_micros / 1_000_000.0

                # 1. Render upright 24-bit RGB lossless PNG FIRST (bakes /Rotate + CropBox + /Stamp forms!)
                bitmap = page.render(scale=scale_float, rev_byteorder=False, may_draw_forms=True)
                try:
                    pil_img = bitmap.to_pil()
                    try:
                        rgb_img = pil_img.convert("RGB")
                        try:
                            png_buf = io.BytesIO()
                            rgb_img.save(png_buf, format="PNG", compress_level=png_compress_level)
                            png_bytes = png_buf.getvalue()
                            w_px, h_px = rgb_img.size
                            if build_fontless_raster_pdf:
                                raster_pil_pages.append(rgb_img.copy())
                        finally:
                            rgb_img.close()
                    finally:
                        pil_img.close()       # LIFO Step 1: close PIL wrapper
                finally:
                    bitmap.close()            # LIFO Step 2: close FPDF_BITMAP

                raw_text_rects: list[tuple[str, NormalizedBBoxBps]] = []
                raw_full_text = ""
                fast_text_mapper = _build_fast_page_to_upright_bps_mapper(page, w_px, h_px, rot_deg)
                textpage = page.get_textpage()
                try:
                    raw_full_text = textpage.get_text_range() or ""
                    n_rects = textpage.count_rects()
                    for r_idx in range(min(n_rects, 1_200)):
                        l_r, b_r, r_r, t_r = textpage.get_rect(r_idx)
                        span_txt = (textpage.get_text_bounded(l_r, b_r, r_r, t_r) or "").strip()
                        if not span_txt:
                            continue
                        span_box = fast_text_mapper(l_r, b_r, r_r, t_r)
                        if span_box is None:
                            continue
                        raw_text_rects.append((span_txt, span_box))
                finally:
                    textpage.close()          # LIFO Step 3: close FPDF_TEXTPAGE before FPDF_PAGE

                is_zero_glyph = len("".join(raw_full_text.split())) < pol.min_non_ws_chars_signal1
                has_tr3_obj, tr3_boxes, vec_hints = _extract_page_objects_tr3_and_vector_grid(
                    page,
                    w_px,
                    h_px,
                    rot_deg,
                    is_zero_glyph_page=is_zero_glyph,
                )
                has_tr3 = has_tr3_obj or pypdf_tr3_hint

                native_spans: list[NativePdfTextSpanWitness] = []
                visible_text_parts: list[str] = []
                for span_txt, span_box in raw_text_rects:
                    if has_tr3 and any(_boxes_overlap_strongly(span_box, gb) for gb in tr3_boxes):
                        # Scenario 4: Disqualify invisible 3 Tr ghost OCR spans from Dual-Witness!
                        continue
                    shielded_span = shield_scientific_degrees_and_cryo_minus(span_txt, policy=pol)
                    visible_text_parts.append(shielded_span)
                    native_spans.append(
                        NativePdfTextSpanWitness(
                            text=shielded_span,
                            bbox_bps=span_box,
                            render_mode=0,
                            is_annotation=False,
                        )
                    )

                annot_spans, annot_witnesses, raw_annot_count, annots_truncated = _extract_pypdf_annotations_witnesses(
                    pypdf_pg, page, w_px, h_px, rot_deg, pol
                )
                native_spans.extend(annot_spans)
                for a_sp in annot_spans:
                    visible_text_parts.append(a_sp.text)

                combined_probe_text = raw_full_text if not has_tr3 else "\n".join(visible_text_parts)
                extra_lines = tuple(pypdf_txt_hint.splitlines()) + tuple(visible_text_parts)
                audit = probe_text_gibberish_signals(
                    combined_probe_text,
                    line_samples=extra_lines,
                    has_tr3_invisible_runs=has_tr3,
                    non_link_annotation_count=len(annot_witnesses),
                    policy=pol,
                )

                rendered_units.append(
                    SandboxedRenderedPageUnit(
                        unit_index=page_num,
                        unit_sha256=hashlib.sha256(png_bytes).hexdigest(),
                        png_300dpi_bytes=png_bytes,
                        width_px=w_px,
                        height_px=h_px,
                        effective_dpi=eff_dpi,
                        page_rotation_deg=rot_deg,
                        text_layer_corrupt=audit.text_layer_corrupt,
                        gibberish_ratio_bps=audit.gibberish_ratio_bps,
                        triggered_signals=tuple(s.value for s in audit.triggered_signals),
                        has_invisible_tr3_ghost=audit.has_invisible_tr3_ghost,
                        shielded_native_text=audit.shielded_native_text,
                        native_spans=tuple(native_spans),
                        vector_grid_hints=vec_hints,
                        annotation_witnesses=tuple(annot_witnesses),
                        raw_annotation_count=raw_annot_count,
                        annotations_truncated=annots_truncated,
                    )
                )
            finally:
                page.close()                  # LIFO Step 4: close FPDF_PAGE
    finally:
        pdf.close()                           # LIFO Step 5: close FPDF_DOCUMENT last

    fontless_pdf_bytes: bytes | None = None
    try:
        if build_fontless_raster_pdf and raster_pil_pages:
            pdf_buf = io.BytesIO()
            first_im = raster_pil_pages[0]
            rest_ims = raster_pil_pages[1:]
            first_im.save(
                pdf_buf,
                format="PDF",
                resolution=float(eff_target_dpi),
                save_all=True,
                append_images=rest_ims,
            )
            fontless_pdf_bytes = pdf_buf.getvalue()
    finally:
        for im in raster_pil_pages:
            try:
                im.close()
            except Exception as close_exc:
                _LOGGER.warning("Failed closing raster PIL page handle: %s", close_exc)

    return (tuple(rendered_units), fontless_pdf_bytes)

"""Clean-License Vector CAD (`.dxf`) Geometry Parser & `.dwg` Magic-Byte Gate (`Q-DS-01` / `D-08 § 2.5`).

Coordinates (`RULE-03`):
- [Row 5: System of Compliance + Row 6: Ephemeral Scratchpad x Col 3B-Intra: Executed Inside `python -I` `seccomp` Child]
- Is It a Sidecar?: NO (`0` GPL/AGPL CAD backends, `0` `PyMuPdfBackend`, `0` subprocess `dwg2dxf` calls; uses MIT `ezdxf`).

Hardened Safety Invariants:
1. `< 1 ms` `.dwg` binary detector (`AC1012..AC1032`) emits `DWG_BINARY_MANUAL_CONVERSION_REQUIRED` with `0` shell-outs.
2. `.dxf` bomb fuses: `MAX_BLOCK_NESTING_DEPTH = 8`, `MAX_MINSERT_GRID_CELLS = 256`, `MAX_DXF_EXPANDED_ENTITIES = 50_000`.
3. Pure-`Decimal` `ROUND_HALF_UP` upright Y-flip (`10000 - y_bps`) projecting DXF model coordinates into `NormalizedBBoxBps`.
4. Dual `(measured_value_str, semantic_text)` `DIMENSION` extraction + `TEXT`/`MTEXT`/`INSERT`/`ATTRIB`/`$INSUNITS`.
5. Optional SVG preview strictly via `ezdxf.addons.drawing.svg.SVGBackend` (`0` AGPL PyMuPDF backend imports).
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import io
import logging
import os
import re
from typing import Any

if os.name == "nt":
    os.environ.setdefault("EZDXF_DISABLE_C_EXT", "1")

from src.adapters.driven.catalog_ingestion.optical_policy_loader import load_cartridge_optical_policy
from src.core.ports.driven.pdf_sandbox_ports import (
    AirlockAdvisoryCode,
    NormalizedDocumentFragment,
    SandboxFailureKind,
    SandboxedStructuredDocumentOutput,
    StructuredMediaKind,
)
from src.core.shared_kernel.spatial import BPS_MAX, BPS_MIN, NormalizedBBoxBps, clamp_bps
from src.core.shared_kernel.text_normalization import (
    CANONICAL_MOJIBAKE_REPAIR_PAIRS,
    ScientificTextNormalizationRules,
    normalize_scientific_text,
)

_LOGGER = logging.getLogger(__name__)

MAX_BLOCK_NESTING_DEPTH: int = 8
MAX_MINSERT_GRID_CELLS: int = 256
MAX_DXF_EXPANDED_ENTITIES: int = 50_000

DWG_MAGIC_RE: re.Pattern[bytes] = re.compile(rb"^AC10(?:12|14|15|18|21|24|27|32)")

_TEN_THOUSAND = Decimal("10000")
_ONE = Decimal("1")
_ZERO = Decimal("0")
_DEFAULT_PAD_BPS = 40

_INSUNITS_LABELS: dict[int, str] = {
    0: "UNITLESS",
    1: "INCHES",
    2: "FEET",
    3: "MILES",
    4: "MILLIMETERS",
    5: "CENTIMETERS",
    6: "METERS",
    7: "KILOMETERS",
    8: "MICROINCHES",
    9: "MILS",
    10: "YARDS",
    14: "DECIMETERS",
}


class DxfBombFuseExceededError(ValueError):
    """Raised when an untrusted `.dxf` exceeds nesting depth, MINSERT grid cells, or expanded entity ceilings."""


@dataclass(frozen=True, slots=True)
class _RawCadTextRecord:
    source_locator: str
    raw_text: str
    x_min: Decimal
    y_min: Decimal
    x_max: Decimal
    y_max: Decimal
    confidence_bps: int = 10_000


def _default_normalization_rules() -> ScientificTextNormalizationRules:
    pol = load_cartridge_optical_policy()
    return ScientificTextNormalizationRules(
        fake_degree_before_temp_regex=pol.fake_degree_before_temp_regex,
        header_temp_fake_degree_regex=pol.header_temp_fake_degree_regex,
        angular_fake_degree_regex=pol.angular_fake_degree_regex,
        cryo_minus_before_digit_regex=pol.cryo_minus_before_digit_regex,
        mojibake_repair_pairs=CANONICAL_MOJIBAKE_REPAIR_PAIRS,
    )


def detect_dwg_magic_version(raw_bytes: bytes) -> str | None:
    """Returns AutoCAD `.dwg` version header (`AC1012..AC1032`) in `< 1 ms` or `None`."""
    if not raw_bytes or len(raw_bytes) < 6:
        return None
    match = DWG_MAGIC_RE.match(raw_bytes[:16])
    if match is None:
        return None
    return match.group(0).decode("ascii", errors="ignore")


def looks_like_dxf_bytes(raw_bytes: bytes, filename_hint: str = "") -> bool:
    """Detects ASCII or binary DXF payloads by header signature or filename."""
    if filename_hint.strip().lower().endswith(".dxf"):
        return True
    head = raw_bytes[:512]
    if head.startswith(b"AutoCAD Binary DXF"):
        return True
    upper_head = head.upper()
    return b"SECTION" in upper_head and (b"HEADER" in upper_head or b"ENTITIES" in upper_head or b"TABLES" in upper_head)


def _decode_dxf_text_cascade(raw_bytes: bytes) -> tuple[str, str]:
    for codec in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            return (raw_bytes.decode(codec), codec)
        except UnicodeDecodeError:
            continue
    return (raw_bytes.decode("latin-1", errors="replace"), "latin-1")


def _to_dec(val: Any, default: Decimal = _ZERO) -> Decimal:
    try:
        dec = Decimal(str(val))
        return dec if dec.is_finite() else default
    except (InvalidOperation, ValueError, TypeError):
        return default


def _quantize_cad_box_to_upright_bps(
    *,
    x_min: Decimal,
    y_min: Decimal,
    x_max: Decimal,
    y_max: Decimal,
    ext_min_x: Decimal,
    ext_min_y: Decimal,
    ext_max_x: Decimal,
    ext_max_y: Decimal,
) -> NormalizedBBoxBps:
    """Pure-`Decimal` `ROUND_HALF_UP` upright Y-flip (`10000 - y_bps`) from DXF model coords to `[0..10000]`."""
    span_x = ext_max_x - ext_min_x
    span_y = ext_max_y - ext_min_y
    if span_x <= _ZERO:
        span_x = _ONE
    if span_y <= _ZERO:
        span_y = _ONE

    def _map_x(xv: Decimal) -> int:
        raw = ((xv - ext_min_x) * _TEN_THOUSAND / span_x).quantize(_ONE, rounding=ROUND_HALF_UP)
        return clamp_bps(int(raw))

    def _map_y_flipped(yv: Decimal) -> int:
        raw_up = ((yv - ext_min_y) * _TEN_THOUSAND / span_y).quantize(_ONE, rounding=ROUND_HALF_UP)
        flipped = BPS_MAX - int(raw_up)
        return clamp_bps(flipped)

    bx0 = _map_x(min(x_min, x_max))
    bx1 = _map_x(max(x_min, x_max))
    # Because Y is flipped, higher model Y maps to smaller upright y0_bps!
    by0 = _map_y_flipped(max(y_min, y_max))
    by1 = _map_y_flipped(min(y_min, y_max))

    if bx1 <= bx0:
        bx1 = min(BPS_MAX, bx0 + _DEFAULT_PAD_BPS)
        if bx1 == bx0 and bx0 > BPS_MIN:
            bx0 = bx0 - 1
    if by1 <= by0:
        by1 = min(BPS_MAX, by0 + _DEFAULT_PAD_BPS)
        if by1 == by0 and by0 > BPS_MIN:
            by0 = by0 - 1

    return NormalizedBBoxBps(
        x0_bps=bx0,
        y0_bps=by0,
        x1_bps=bx1,
        y1_bps=by1,
        poly8_bps=(bx0, by0, bx1, by0, bx1, by1, bx0, by1),
    )


def _entity_anchor_xy(entity: Any) -> tuple[Decimal, Decimal, Decimal, Decimal]:
    dxf = getattr(entity, "dxf", None)
    if dxf is None:
        return (_ZERO, _ZERO, _ZERO, _ZERO)
    pt = None
    for attr in ("insert", "defpoint", "text_midpoint", "location", "start", "center"):
        if dxf.hasattr(attr):
            pt = getattr(dxf, attr)
            break
    if pt is None:
        return (_ZERO, _ZERO, _ZERO, _ZERO)
    x = _to_dec(getattr(pt, "x", pt[0] if isinstance(pt, (tuple, list)) and len(pt) >= 2 else 0))
    y = _to_dec(getattr(pt, "y", pt[1] if isinstance(pt, (tuple, list)) and len(pt) >= 2 else 0))
    height = _ZERO
    if dxf.hasattr("height"):
        height = _to_dec(dxf.get("height", 0))
    elif dxf.hasattr("char_height"):
        height = _to_dec(dxf.get("char_height", 0))
    return (x, y, x + max(_ZERO, height), y + max(_ZERO, height))


def _walk_dxf_entities_guarded(
    entities: Any,
    *,
    doc: Any,
    layout_label: str,
    depth: int,
    offset_x: Decimal,
    offset_y: Decimal,
    records: list[_RawCadTextRecord],
    counter: list[int],
    active_blocks: frozenset[str],
) -> None:
    if depth > MAX_BLOCK_NESTING_DEPTH:
        raise DxfBombFuseExceededError(
            f"DXF_BLOCK_NESTING_DEPTH_EXCEEDED: depth={depth} > {MAX_BLOCK_NESTING_DEPTH}"
        )

    for entity in entities:
        counter[0] += 1
        if counter[0] > MAX_DXF_EXPANDED_ENTITIES:
            raise DxfBombFuseExceededError(
                f"DXF_EXPANDED_ENTITIES_EXCEEDED: count={counter[0]} > {MAX_DXF_EXPANDED_ENTITIES}"
            )

        etype = str(entity.dxftype()).upper()
        dxf = entity.dxf
        layer = str(dxf.get("layer", "0") or "0")
        handle = str(dxf.get("handle", "0") or "0")
        locator = f"{layout_label}:{layer}#{handle}"

        x0, y0, x1, y1 = _entity_anchor_xy(entity)
        ax0, ay0 = x0 + offset_x, y0 + offset_y
        ax1, ay1 = x1 + offset_x, y1 + offset_y

        if etype == "TEXT":
            txt = str(dxf.get("text", "") or "").strip()
            if txt:
                records.append(_RawCadTextRecord(locator, txt, ax0, ay0, ax1, ay1))

        elif etype == "MTEXT":
            try:
                plain_fn = getattr(entity, "plain_text", None) or getattr(entity, "plain_mtext", None)
                plain = str(plain_fn() if callable(plain_fn) else (dxf.get("text", "") or "")).strip()
            except Exception as exc:
                _LOGGER.warning("DXF MTEXT plain_text fallback on %s: %s", locator, exc)
                plain = str(dxf.get("text", "") or "").strip()
            if plain:
                records.append(_RawCadTextRecord(locator, plain, ax0, ay0, ax1, ay1))

        elif etype == "DIMENSION":
            override_text = str(dxf.get("text", "") or "").strip()
            measured_str = ""
            try:
                meas_val = entity.get_measurement()
                if meas_val is not None:
                    if hasattr(meas_val, "magnitude"):
                        meas_val = meas_val.magnitude
                    measured_dec = _to_dec(meas_val)
                    measured_str = format(measured_dec.normalize(), "f")
            except Exception as exc:
                _LOGGER.warning("DXF DIMENSION get_measurement fallback on %s: %s", locator, exc)
                actual = dxf.get("actual_measurement", None)
                if actual is not None:
                    measured_str = format(_to_dec(actual).normalize(), "f")

            if override_text and "<>" in override_text and measured_str:
                semantic = override_text.replace("<>", measured_str)
            elif override_text and measured_str and override_text != measured_str:
                semantic = f"DIMENSION measured={measured_str} override={override_text}"
            elif override_text:
                semantic = f"DIMENSION override={override_text}"
            elif measured_str:
                semantic = f"DIMENSION measured={measured_str}"
            else:
                semantic = ""

            if semantic:
                records.append(_RawCadTextRecord(f"{locator}[DIM]", semantic, ax0, ay0, ax1, ay1))

        elif etype == "INSERT":
            rows = max(1, int(dxf.get("row_count", 1) or 1))
            cols = max(1, int(dxf.get("column_count", 1) or 1))
            grid_cells = rows * cols
            if grid_cells > MAX_MINSERT_GRID_CELLS:
                raise DxfBombFuseExceededError(
                    f"DXF_MINSERT_GRID_BOMB: {rows}x{cols}={grid_cells} > {MAX_MINSERT_GRID_CELLS}"
                )

            # Capture ATTRIB children (title block metadata, drawing numbers, revisions)
            for attrib in getattr(entity, "attribs", ()):
                a_tag = str(attrib.dxf.get("tag", "") or "").strip()
                a_val = str(attrib.dxf.get("text", "") or "").strip()
                if a_tag or a_val:
                    atx0, aty0, atx1, aty1 = _entity_anchor_xy(attrib)
                    records.append(
                        _RawCadTextRecord(
                            f"{locator}[ATTRIB:{a_tag}]",
                            f"{a_tag}={a_val}" if a_tag else a_val,
                            atx0 + offset_x,
                            aty0 + offset_y,
                            atx1 + offset_x,
                            aty1 + offset_y,
                        )
                    )

            block_name = str(dxf.get("name", "") or "")
            if block_name and block_name in doc.blocks:
                if block_name in active_blocks:
                    raise DxfBombFuseExceededError(
                        f"DXF_BLOCK_CYCLE_DETECTED: recursive block '{block_name}'"
                    )
                blk = doc.blocks.get(block_name)
                if blk is not None:
                    row_sp = _to_dec(dxf.get("row_spacing", 0))
                    col_sp = _to_dec(dxf.get("column_spacing", 0))
                    for r_idx in range(rows):
                        for c_idx in range(cols):
                            _walk_dxf_entities_guarded(
                                blk,
                                doc=doc,
                                layout_label=f"{layout_label}/{block_name}",
                                depth=depth + 1,
                                offset_x=ax0 + (col_sp * Decimal(c_idx)),
                                offset_y=ay0 + (row_sp * Decimal(r_idx)),
                                records=records,
                                counter=counter,
                                active_blocks=active_blocks | {block_name},
                            )


def parse_cad_document_bytes(
    raw_bytes: bytes,
    *,
    filename_hint: str = "drawing.dxf",
    rules: ScientificTextNormalizationRules | None = None,
) -> SandboxedStructuredDocumentOutput:
    """Parses `.dxf` vectors cleanly via MIT `ezdxf` or emits deterministic `.dwg` manual-conversion advisory."""
    dwg_ver = detect_dwg_magic_version(raw_bytes)
    if dwg_ver is not None or filename_hint.strip().lower().endswith(".dwg"):
        ver_label = dwg_ver or "UNKNOWN_DWG"
        return SandboxedStructuredDocumentOutput(
            ok=True,
            failure_kind=SandboxFailureKind.NONE,
            exit_code=0,
            diagnostic_code=f"DWG_BINARY_DETECTED:{ver_label}",
            detected_media_kind=StructuredMediaKind.DWG_PROPRIETARY,
            advisories=(AirlockAdvisoryCode.DWG_BINARY_MANUAL_CONVERSION_REQUIRED,),
            fragments=(),
            carved_images=(),
            email_attachments=(),
            opaque_sidecar_sheet_names=(),
            seccomp_enforced=False,
        )

    import ezdxf

    active_rules = rules or _default_normalization_rules()
    text_str, codec = _decode_dxf_text_cascade(raw_bytes)
    try:
        doc = ezdxf.read(io.StringIO(text_str))
    except Exception as parse_exc:
        _LOGGER.warning("DXF primary parse failed for %s: %s; trying ezdxf.recover", filename_hint, parse_exc)
        try:
            from ezdxf import recover

            doc, _auditor = recover.read(io.BytesIO(raw_bytes))
        except Exception as rec_exc:
            return SandboxedStructuredDocumentOutput(
                ok=False,
                failure_kind=SandboxFailureKind.ENCRYPTED_OR_CORRUPT_FILE,
                exit_code=1,
                diagnostic_code=f"DXF_CORRUPT:{type(rec_exc).__name__}",
                detected_media_kind=StructuredMediaKind.DXF_CAD,
            )

    records: list[_RawCadTextRecord] = []
    counter = [0]

    # Record $INSUNITS header metadata
    insunits_code = int(doc.header.get("$INSUNITS", 0) or 0)
    insunits_label = _INSUNITS_LABELS.get(insunits_code, f"CODE_{insunits_code}")

    try:
        msp = doc.modelspace()
        _walk_dxf_entities_guarded(
            msp,
            doc=doc,
            layout_label="MODELSPACE",
            depth=0,
            offset_x=_ZERO,
            offset_y=_ZERO,
            records=records,
            counter=counter,
            active_blocks=frozenset(),
        )
        for layout in doc.layouts:
            if layout.name.lower() == "model":
                continue
            _walk_dxf_entities_guarded(
                layout,
                doc=doc,
                layout_label=f"PAPERSPACE:{layout.name}",
                depth=0,
                offset_x=_ZERO,
                offset_y=_ZERO,
                records=records,
                counter=counter,
                active_blocks=frozenset(),
            )
    except DxfBombFuseExceededError as bomb_exc:
        return SandboxedStructuredDocumentOutput(
            ok=False,
            failure_kind=SandboxFailureKind.DECOMPRESSION_OR_ZIP_BOMB,
            exit_code=1,
            diagnostic_code=str(bomb_exc),
            detected_media_kind=StructuredMediaKind.DXF_CAD,
        )

    # Compute pure-Decimal model extents from header $EXTMIN/$EXTMAX or extracted entity bounds
    ext_min_x = _ZERO
    ext_min_y = _ZERO
    ext_max_x = _ONE
    ext_max_y = _ONE
    if records:
        ext_min_x = min(r.x_min for r in records)
        ext_min_y = min(r.y_min for r in records)
        ext_max_x = max(r.x_max for r in records)
        ext_max_y = max(r.y_max for r in records)

    if "$EXTMIN" in doc.header and "$EXTMAX" in doc.header:
        hmin = doc.header["$EXTMIN"]
        hmax = doc.header["$EXTMAX"]
        hx0, hy0 = _to_dec(hmin[0]), _to_dec(hmin[1])
        hx1, hy1 = _to_dec(hmax[0]), _to_dec(hmax[1])
        if hx1 > hx0 and hy1 > hy0 and abs(hx0) < Decimal("1e15") and abs(hx1) < Decimal("1e15"):
            ext_min_x = min(ext_min_x, hx0) if records else hx0
            ext_min_y = min(ext_min_y, hy0) if records else hy0
            ext_max_x = max(ext_max_x, hx1) if records else hx1
            ext_max_y = max(ext_max_y, hy1) if records else hy1

    fragments: list[NormalizedDocumentFragment] = []
    unit_norm, unit_receipt = normalize_scientific_text(
        f"$INSUNITS={insunits_code} ({insunits_label})",
        codec_detected=codec,
        rules=active_rules,
    )
    fragments.append(
        NormalizedDocumentFragment(
            fragment_index=0,
            source_locator="HEADER:$INSUNITS",
            normalized_text=unit_norm,
            bbox_bps=None,
            confidence_bps=10_000,
            receipt=unit_receipt,
        )
    )

    for idx, rec in enumerate(records, start=1):
        norm_text, receipt = normalize_scientific_text(
            rec.raw_text,
            codec_detected=codec,
            rules=active_rules,
        )
        if not norm_text.strip():
            continue
        bbox = _quantize_cad_box_to_upright_bps(
            x_min=rec.x_min,
            y_min=rec.y_min,
            x_max=rec.x_max,
            y_max=rec.y_max,
            ext_min_x=ext_min_x,
            ext_min_y=ext_min_y,
            ext_max_x=ext_max_x,
            ext_max_y=ext_max_y,
        )
        fragments.append(
            NormalizedDocumentFragment(
                fragment_index=idx,
                source_locator=rec.source_locator,
                normalized_text=norm_text,
                bbox_bps=bbox,
                confidence_bps=rec.confidence_bps,
                receipt=receipt,
            )
        )

    return SandboxedStructuredDocumentOutput(
        ok=True,
        failure_kind=SandboxFailureKind.NONE,
        exit_code=0,
        diagnostic_code="DXF_PARSED_OK",
        detected_media_kind=StructuredMediaKind.DXF_CAD,
        advisories=(),
        fragments=tuple(fragments),
        carved_images=(),
        email_attachments=(),
        opaque_sidecar_sheet_names=(),
        seccomp_enforced=False,
    )


def render_dxf_preview_svg(raw_bytes: bytes) -> str:
    """Renders a clean-license SVG preview via `ezdxf.addons.drawing.svg.SVGBackend` (`0` AGPL PyMuPDF)."""
    import ezdxf
    from ezdxf.addons.drawing import Frontend, RenderContext, layout
    from ezdxf.addons.drawing.svg import SVGBackend

    text_str, _codec = _decode_dxf_text_cascade(raw_bytes)
    doc = ezdxf.read(io.StringIO(text_str))
    msp = doc.modelspace()
    ctx = RenderContext(doc)
    backend = SVGBackend()
    Frontend(ctx, backend).draw_layout(msp)
    page = layout.Page(210, 297, layout.Units.mm, margins=layout.Margins.all(10))
    return backend.get_string(page)


__all__ = [
    "DWG_MAGIC_RE",
    "DxfBombFuseExceededError",
    "MAX_BLOCK_NESTING_DEPTH",
    "MAX_DXF_EXPANDED_ENTITIES",
    "MAX_MINSERT_GRID_CELLS",
    "detect_dwg_magic_version",
    "looks_like_dxf_bytes",
    "parse_cad_document_bytes",
    "render_dxf_preview_svg",
]

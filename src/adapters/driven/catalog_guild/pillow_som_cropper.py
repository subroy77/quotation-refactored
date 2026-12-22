"""Clean-License Pillow In-RAM 300-DPI SoM Cropper, 2x Loupe & 3-Strip Blind Slicer (`Q-SS-14 / Q-SS-15`).

Coordinates (`RULE-03`):
- [Row 6: Ephemeral Scratchpad + Row 5: System of Compliance x Col 2: HPND Pillow In-RAM Imaging]
- Is It a Sidecar?: NO (`0` AGPL PyMuPDF, `0` PyTorch; operates strictly in RAM over cached PNGs).
"""

from __future__ import annotations

from collections.abc import Sequence
import asyncio
import io

from PIL import Image, ImageDraw

from src.core.shared_kernel.spatial import BPS_MAX, NormalizedBBoxBps
from src.core.contexts.catalog_stewardship.guild_extraction.vision_perception import SomFiducialStake, pad_bbox_bps


def _bps_to_px_box(
    bbox: NormalizedBBoxBps,
    width_px: int,
    height_px: int,
) -> tuple[int, int, int, int]:
    x0 = max(0, min(width_px - 1, (bbox.x0_bps * width_px) // BPS_MAX))
    y0 = max(0, min(height_px - 1, (bbox.y0_bps * height_px) // BPS_MAX))
    x1 = max(x0 + 1, min(width_px, (bbox.x1_bps * width_px) // BPS_MAX))
    y1 = max(y0 + 1, min(height_px, (bbox.y1_bps * height_px) // BPS_MAX))
    return (x0, y0, x1, y1)


class PillowSomAndBlindApertureCropper:
    """Renders 300-DPI `+250 bps` masked SoM crops, `2x` loupe zooms, and `3`-strip blind critic apertures."""

    @staticmethod
    def build_synthetic_test_page_png(width_px: int = 1200, height_px: int = 1600) -> bytes:
        """Creates an in-RAM white RGB test page PNG for fitness/integration vision checks."""
        img = Image.new("RGB", (max(1, int(width_px)), max(1, int(height_px))), color=(255, 255, 255))
        draw = ImageDraw.Draw(img)
        draw.rectangle(
            (max(1, width_px // 10), max(1, height_px // 10), max(2, (width_px * 9) // 10), max(2, (height_px * 9) // 10)),
            outline=(148, 163, 184),
            width=2,
        )
        buf = io.BytesIO()
        img.save(buf, format="PNG", compress_level=1)
        return buf.getvalue()

    def render_padded_som_crop(
        self,
        page_png_bytes: bytes,
        *,
        region_bbox_bps: NormalizedBBoxBps,
        masked_exclusion_bboxes_bps: Sequence[NormalizedBBoxBps] = (),
        som_stakes: Sequence[SomFiducialStake] = (),
    ) -> tuple[bytes, bytes]:
        """Returns `(clean_crop_png_bytes, som_annotated_crop_png_bytes)` with V2 CAD polygon masking."""
        with Image.open(io.BytesIO(page_png_bytes)) as raw_img:
            page = raw_img.convert("RGB")
        w, h = page.size

        draw_mask = ImageDraw.Draw(page)
        for ex_box in masked_exclusion_bboxes_bps:
            draw_mask.rectangle(_bps_to_px_box(ex_box, w, h), fill=(241, 245, 249))

        padded = pad_bbox_bps(region_bbox_bps)
        cx0, cy0, cx1, cy1 = _bps_to_px_box(padded, w, h)
        clean_crop = page.crop((cx0, cy0, cx1, cy1))

        som_crop = clean_crop.copy()
        draw_som = ImageDraw.Draw(som_crop)
        for stake in som_stakes:
            sx0, sy0, sx1, sy1 = _bps_to_px_box(stake.bbox_bps, w, h)
            rx0, ry0 = max(0, sx0 - cx0), max(0, sy0 - cy0)
            rx1, ry1 = min(som_crop.width, sx1 - cx0), min(som_crop.height, sy1 - cy0)
            if rx1 > rx0 and ry1 > ry0:
                draw_som.rectangle((rx0, ry0, rx1, ry1), outline=(37, 99, 235), width=2)
                draw_som.rectangle((rx0, max(0, ry0 - 14), min(som_crop.width, rx0 + 38), ry0), fill=(37, 99, 235))
                draw_som.text((rx0 + 2, max(0, ry0 - 13)), stake.som_id, fill=(255, 255, 255))

        clean_buf = io.BytesIO()
        som_buf = io.BytesIO()
        clean_crop.save(clean_buf, format="PNG", compress_level=1)
        som_crop.save(som_buf, format="PNG", compress_level=1)
        return (clean_buf.getvalue(), som_buf.getvalue())

    def inspect_subcrop_2x(
        self,
        crop_png_bytes: bytes,
        *,
        quadrant_code: str = "CENTER",
    ) -> bytes:
        """Pure in-RAM `2x` bicubic loupe (`0` DB/network/write surface — `Q-SS-14 § 2.3`)."""
        with Image.open(io.BytesIO(crop_png_bytes)) as img:
            rgb = img.convert("RGB")
        w, h = rgb.size
        hw, hh = max(1, w // 2), max(1, h // 2)
        quad_boxes = {
            "TOP_LEFT": (0, 0, hw, hh),
            "TOP_RIGHT": (w - hw, 0, w, hh),
            "BOTTOM_LEFT": (0, h - hh, hw, h),
            "BOTTOM_RIGHT": (w - hw, h - hh, w, h),
            "CENTER": (w // 4, h // 4, w // 4 + hw, h // 4 + hh),
        }
        box = quad_boxes.get(quadrant_code.strip().upper(), quad_boxes["CENTER"])
        sub = rgb.crop(box)
        zoomed = sub.resize((sub.width * 2, sub.height * 2), resample=Image.Resampling.BICUBIC)
        out = io.BytesIO()
        zoomed.save(out, format="PNG", compress_level=1)
        return out.getvalue()

    def build_three_strip_blind_aperture(
        self,
        page_png_bytes: bytes,
        *,
        row_header_bbox_bps: NormalizedBBoxBps | None,
        col_header_bbox_bps: NormalizedBBoxBps | None,
        target_cell_bbox_bps: NormalizedBBoxBps,
        footnote_bboxes_bps: Sequence[NormalizedBBoxBps] = (),
    ) -> bytes:
        """Stitches Row + Col + Target Cell/Footnote strips while physically masking Page-1 banners (`Q-SS-15`)."""
        with Image.open(io.BytesIO(page_png_bytes)) as raw_img:
            page = raw_img.convert("RGB")
        w, h = page.size

        boxes: list[NormalizedBBoxBps] = []
        if col_header_bbox_bps is not None:
            boxes.append(pad_bbox_bps(col_header_bbox_bps, margin_bps=80))
        if row_header_bbox_bps is not None:
            boxes.append(pad_bbox_bps(row_header_bbox_bps, margin_bps=80))
        boxes.append(pad_bbox_bps(target_cell_bbox_bps, margin_bps=120))
        for fn in footnote_bboxes_bps[:3]:
            boxes.append(pad_bbox_bps(fn, margin_bps=80))

        strips = [page.crop(_bps_to_px_box(b, w, h)) for b in boxes]
        canvas_w = max(s.width for s in strips) + 16
        canvas_h = sum(s.height + 10 for s in strips) + 10
        stitched = Image.new("RGB", (canvas_w, canvas_h), color=(248, 250, 252))
        y_cursor = 8
        for s in strips:
            stitched.paste(s, (8, y_cursor))
            y_cursor += s.height + 10

        out = io.BytesIO()
        stitched.save(out, format="PNG", compress_level=1)
        return out.getvalue()

    async def render_padded_som_crop_async(
        self,
        page_png_bytes: bytes,
        *,
        region_bbox_bps: NormalizedBBoxBps,
        masked_exclusion_bboxes_bps: Sequence[NormalizedBBoxBps] = (),
        som_stakes: Sequence[SomFiducialStake] = (),
    ) -> tuple[bytes, bytes]:
        return await asyncio.to_thread(
            self.render_padded_som_crop,
            page_png_bytes,
            region_bbox_bps=region_bbox_bps,
            masked_exclusion_bboxes_bps=masked_exclusion_bboxes_bps,
            som_stakes=som_stakes,
        )

    async def inspect_subcrop_2x_async(
        self,
        crop_png_bytes: bytes,
        *,
        quadrant_code: str = "CENTER",
    ) -> bytes:
        return await asyncio.to_thread(
            self.inspect_subcrop_2x,
            crop_png_bytes,
            quadrant_code=quadrant_code,
        )

    async def build_three_strip_blind_aperture_async(
        self,
        page_png_bytes: bytes,
        *,
        row_header_bbox_bps: NormalizedBBoxBps | None,
        col_header_bbox_bps: NormalizedBBoxBps | None,
        target_cell_bbox_bps: NormalizedBBoxBps,
        footnote_bboxes_bps: Sequence[NormalizedBBoxBps] = (),
    ) -> bytes:
        return await asyncio.to_thread(
            self.build_three_strip_blind_aperture,
            page_png_bytes,
            row_header_bbox_bps=row_header_bbox_bps,
            col_header_bbox_bps=col_header_bbox_bps,
            target_cell_bbox_bps=target_cell_bbox_bps,
            footnote_bboxes_bps=footnote_bboxes_bps,
        )

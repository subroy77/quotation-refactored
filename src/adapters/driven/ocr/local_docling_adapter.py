"""Optional Sovereign Air-Gapped `Docling + PyPdfium + RapidOCR` Adapter (`Q-S1P-21` `--extra offline`).

Coordinates (`RULE-03`):
- [Row 2: System of Intelligence x Col 4: Shared Peer Container (`supply-ingestion-worker` built with `--extra offline`)]
- Is It a Sidecar?: NO (`0` sidecar containers; lazy-imports `docling` strictly when `SUPPLY_PDF_EXTRACTOR_BACKEND=local_docling`
  so default cloud Docker images remain `~320 MB` with `< 4 s` KEDA cold-start instead of `~3.8 GB` PyTorch bloat).
"""

from __future__ import annotations

import asyncio
import io
import json
from pathlib import Path
import tempfile
import time
from typing import Any, Sequence
import zstandard as zstd

from src.core.ports.driven.demand_optical_ports import BboxPrecisionKind
from src.core.ports.driven.optical_extraction_ports import (
    CatalogCoordinateExtractorPort,
    ExtractedUnitRawPayload,
)
from src.core.ports.driven.pdf_sandbox_ports import SandboxedRenderedPageUnit

DOCLING_ENGINE_FINGERPRINT: str = "docling:pypdfium-rapidocr:v2"
OFFLINE_ZERO_COST_RATE_CARD_ID: str = "local-offline:zero-cost:v1"


def _extract_docling_element_lines(
    doc_dict: dict[str, Any],
    *,
    w_px: int,
    h_px: int,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], str]:
    """Projects real element polygons from `docling_raw` when available; else flags `PAGE_ANCHOR_ONLY`."""
    texts = doc_dict.get("texts")
    pages_meta = doc_dict.get("pages") or {}
    page_w_pt = 0.0
    page_h_pt = 0.0
    if isinstance(pages_meta, dict) and pages_meta:
        first_page = next(iter(pages_meta.values()))
        if isinstance(first_page, dict):
            size_obj = first_page.get("size") or {}
            page_w_pt = float(size_obj.get("width") or 0.0)
            page_h_pt = float(size_obj.get("height") or 0.0)

    lines_out: list[dict[str, Any]] = []
    paras_out: list[dict[str, Any]] = []
    if isinstance(texts, list) and page_w_pt > 0.0 and page_h_pt > 0.0:
        sx = float(w_px) / page_w_pt
        sy = float(h_px) / page_h_pt
        for item in texts:
            if not isinstance(item, dict):
                continue
            txt = str(item.get("text") or "").strip()
            prov = item.get("prov")
            if not txt or not isinstance(prov, list) or not prov:
                continue
            bbox = prov[0].get("bbox") if isinstance(prov[0], dict) else None
            if not isinstance(bbox, dict):
                continue
            try:
                l_v = float(bbox["l"])
                r_v = float(bbox["r"])
                t_v = float(bbox["t"])
                b_v = float(bbox["b"])
            except (KeyError, TypeError, ValueError):
                continue
            coord_origin = str(bbox.get("coord_origin") or "BOTTOMLEFT").upper()
            x0 = max(0, min(w_px, int(round(min(l_v, r_v) * sx))))
            x1 = max(x0 + 1, min(w_px, int(round(max(l_v, r_v) * sx))))
            if "BOTTOM" in coord_origin:
                y0 = max(0, min(h_px, int(round((page_h_pt - max(t_v, b_v)) * sy))))
                y1 = max(y0 + 1, min(h_px, int(round((page_h_pt - min(t_v, b_v)) * sy))))
            else:
                y0 = max(0, min(h_px, int(round(min(t_v, b_v) * sy))))
                y1 = max(y0 + 1, min(h_px, int(round(max(t_v, b_v) * sy))))
            poly = [x0, y0, x1, y0, x1, y1, x0, y1]
            lines_out.append(
                {
                    "content": txt,
                    "polygon": poly,
                    "bbox_precision": BboxPrecisionKind.EXACT_WORD_POLYGON.value,
                }
            )
            paras_out.append(
                {
                    "content": txt,
                    "role": str(item.get("label") or "body"),
                    "bbox_precision": BboxPrecisionKind.EXACT_WORD_POLYGON.value,
                    "boundingRegions": [{"pageNumber": 1, "polygon": poly}],
                }
            )
    if lines_out:
        return (lines_out, paras_out, BboxPrecisionKind.EXACT_WORD_POLYGON.value)
    return ([], [], BboxPrecisionKind.PAGE_ANCHOR_ONLY.value)


def _convert_single_unit_blocking(
    converter: Any,
    png_bytes: bytes,
) -> tuple[dict[str, Any], str]:
    from PIL import Image

    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp_f:
        tmp_path = Path(tmp_f.name)
    try:
        im = Image.open(io.BytesIO(png_bytes)).convert("RGB")
        try:
            im.save(tmp_path, format="PDF", resolution=300.0)
        finally:
            im.close()
        conv_res = converter.convert(str(tmp_path))
        doc_dict = conv_res.document.export_to_dict()
        md_txt = conv_res.document.export_to_markdown()
        return (doc_dict, md_txt)
    finally:
        tmp_path.unlink(missing_ok=True)


class LocalDoclingPdfLayoutAdapter(CatalogCoordinateExtractorPort):
    """Complementary `RULE-08` offline Driven Adapter behind `SupplyCoordinateExtractorPort` (`Rs. 0` air-gapped)."""

    def __init__(self) -> None:
        self._zstd = zstd.ZstdCompressor(level=6)
        self._converter: Any = None

    @property
    def engine_fingerprint(self) -> str:
        return DOCLING_ENGINE_FINGERPRINT

    @property
    def rate_card_id(self) -> str:
        return OFFLINE_ZERO_COST_RATE_CARD_ID

    def _get_or_init_converter(self) -> Any:
        if self._converter is not None:
            return self._converter
        try:
            from docling.backend.pypdfium2_backend import PyPdfiumDocumentBackend
            from docling.datamodel.base_models import InputFormat
            from docling.datamodel.pipeline_options import PdfPipelineOptions, RapidOcrOptions
            from docling.document_converter import DocumentConverter, PdfFormatOption
        except ImportError as exc:
            raise RuntimeError(
                "LocalDoclingPdfLayoutAdapter requires `--extra offline` (`uv sync --extra offline`)."
            ) from exc

        opts = PdfPipelineOptions(do_ocr=True, do_table_structure=True)
        opts.ocr_options = RapidOcrOptions()
        self._converter = DocumentConverter(
            format_options={
                InputFormat.PDF: PdfFormatOption(
                    pipeline_options=opts,
                    backend=PyPdfiumDocumentBackend,
                )
            }
        )
        return self._converter

    async def extract_uncached_batch(
        self,
        *,
        fontless_raster_pdf_bytes: bytes | None,
        units: Sequence[SandboxedRenderedPageUnit],
    ) -> Sequence[ExtractedUnitRawPayload]:
        del fontless_raster_pdf_bytes
        if not units:
            return ()
        converter = await asyncio.to_thread(self._get_or_init_converter)
        out: list[ExtractedUnitRawPayload] = []

        for u in units:
            t0 = time.perf_counter()
            doc_dict, md_txt = await asyncio.to_thread(
                _convert_single_unit_blocking,
                converter,
                u.png_300dpi_bytes,
            )

            # Bridge Docling dict into canonical top-left AnalyzeResult-compatible page envelope
            w_px, h_px = max(1, u.width_px), max(1, u.height_px)
            elem_lines, elem_paras, bbox_precision = _extract_docling_element_lines(
                doc_dict if isinstance(doc_dict, dict) else {},
                w_px=w_px,
                h_px=h_px,
            )
            if not elem_lines and md_txt:
                elem_lines = [
                    {
                        "content": md_txt,
                        "polygon": [0, 0, w_px, 0, w_px, h_px, 0, h_px],
                        "bbox_precision": BboxPrecisionKind.PAGE_ANCHOR_ONLY.value,
                    }
                ]
                elem_paras = [
                    {
                        "content": md_txt,
                        "role": "body",
                        "bbox_precision": BboxPrecisionKind.PAGE_ANCHOR_ONLY.value,
                        "boundingRegions": [{"pageNumber": 1, "polygon": [0, 0, w_px, 0, w_px, h_px, 0, h_px]}],
                    }
                ]
            canonical_payload = {
                "apiVersion": "docling-v2",
                "modelId": DOCLING_ENGINE_FINGERPRINT,
                "contentFormat": "markdown",
                "bbox_precision": bbox_precision,
                "content": md_txt,
                "pages": [
                    {
                        "pageNumber": 1,
                        "width": w_px,
                        "height": h_px,
                        "unit": "pixel",
                        "angle": 0.0,
                        "bbox_precision": bbox_precision,
                        "words": [],
                        "lines": elem_lines,
                        "selectionMarks": [],
                    }
                ],
                "tables": [],
                "paragraphs": elem_paras,
                "figures": [],
                "docling_raw": doc_dict,
            }
            elapsed_ms = max(1, int(round((time.perf_counter() - t0) * 1000.0)))
            raw_b = json.dumps(canonical_payload, separators=(",", ":")).encode("utf-8")
            out.append(
                ExtractedUnitRawPayload(
                    unit_index=u.unit_index,
                    unit_sha256=u.unit_sha256,
                    engine_fingerprint=DOCLING_ENGINE_FINGERPRINT,
                    rate_card_id=OFFLINE_ZERO_COST_RATE_CARD_ID,
                    raw_vendor_json_zst=self._zstd.compress(raw_b),
                    input_modality="OFFLINE_DOCLING",
                    http_status_code=200,
                    latency_ms=elapsed_ms,
                    attempt_seq=1,
                )
            )
        return tuple(out)

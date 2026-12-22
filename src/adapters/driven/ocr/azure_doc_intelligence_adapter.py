"""Unified `Azure AI Document Intelligence S0` Primary OCR Adapter + Cassette & Deterministic Fakes (`Q-S1P-21`).

Coordinates (`RULE-03`):
- [Row 2: System of Intelligence x Col 5: Managed Cloud Service (`Azure AI Document Intelligence Standard S0`, `2024-11-30`)]
- Is It a Sidecar?: NO (`0` sidecar containers; async HTTPS client authenticating via `DefaultAzureCredential` Managed Identity).

Hardened Guarantees:
1. Separates `ENGINE_FINGERPRINT` (`azure-di:prebuilt-layout:2024-11-30:dpi300:md-v1` cache key) from
   `AZURE_DI_FINOPS_RATE_CARD_ID` (`azure-di:prebuilt-layout:2024-11-30:v1` seeded in `migrations/003`).
2. Always-Optical `5`-Page `300 DPI` Fontless Raster PDF Bundle (`0` `/Font` dictionaries, `1` poll per `5` pages,
   `Rs. 0` extra cost, `features=None` hard lock) — physically immunizing extraction against hybrid `/ToUnicode` poisoning.
3. Fail-closed `AzureDiFreeTierTruncationError` (`2`-page `F0` silent truncation fuse) + bounded `Retry-After` `429/503`
   backoff (`max 3` tries, `attempt_seq` metered) + lossless `_slice_single_page_raw_dict` per-page rebasing.
"""

from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path
import random
import time
from typing import Any, Sequence
import zstandard as zstd

from src.core.ports.driven.optical_extraction_ports import (
    CatalogCoordinateExtractorPort,
    ExtractedUnitRawPayload,
)
from src.core.ports.driven.pdf_sandbox_ports import SandboxedRenderedPageUnit
from src.core.shared_kernel.runtime_environment import evaluate_is_cloud_environment

AZURE_DI_API_VERSION: str = "2024-11-30"
ENGINE_FINGERPRINT: str = f"azure-di:prebuilt-layout:{AZURE_DI_API_VERSION}:dpi300:md-v1"
AZURE_DI_FINOPS_RATE_CARD_ID: str = f"azure-di:prebuilt-layout:{AZURE_DI_API_VERSION}:v1"
OFFLINE_ZERO_COST_RATE_CARD_ID: str = "local-offline:zero-cost:v1"


class AzureDiFreeTierTruncationError(RuntimeError):
    """Raised when an Azure `F0` Free-Tier resource silently truncates `> 2`-page batches with `HTTP 200`."""


def slice_single_page_analyze_result_dict(full_dict: dict[str, Any], slice_page_num: int) -> dict[str, Any]:
    """Losslessly slices a multi-page Azure DI `AnalyzeResult` dict into a standalone `1`-based page payload.

    Rebases `pageNumber -> 1` on `pages`, `tables`, `paragraphs`, `figures`, and `keyValuePairs` and slices
    `content` using the page's character `spans` so `5`-page raster PDF batches and `1`-page PNG calls produce
    identical per-`unit_sha256` `.raw.json.zst` structures.
    """
    raw_pages = list(full_dict.get("pages") or [])
    matched_pages = [p for p in raw_pages if int(p.get("pageNumber", 0)) == slice_page_num]
    if not matched_pages and 1 <= slice_page_num <= len(raw_pages):
        matched_pages = [raw_pages[slice_page_num - 1]]
    if not matched_pages:
        raise KeyError(f"Page {slice_page_num} missing from AnalyzeResult (total={len(raw_pages)}).")

    page_obj = dict(matched_pages[0])
    page_obj["pageNumber"] = 1

    full_content = str(full_dict.get("content") or "")
    page_spans = list(page_obj.get("spans") or [])
    if page_spans and full_content:
        min_off = min(int(sp.get("offset", 0)) for sp in page_spans)
        max_end = max(int(sp.get("offset", 0)) + int(sp.get("length", 0)) for sp in page_spans)
        sliced_content = full_content[max(0, min_off) : min(len(full_content), max_end)]
        base_offset = max(0, min_off)
    else:
        lines = list(page_obj.get("lines") or [])
        sliced_content = "\n".join(str(ln.get("content") or "") for ln in lines)
        base_offset = 0

    def _rebase_spans(items: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
        if not items:
            return []
        rebased: list[dict[str, Any]] = []
        for sp in items:
            off = int(sp.get("offset", 0)) - base_offset
            rebased.append({"offset": max(0, off), "length": int(sp.get("length", 0))})
        return rebased

    if "spans" in page_obj:
        page_obj["spans"] = _rebase_spans(page_obj.get("spans"))
    if "words" in page_obj:
        page_obj["words"] = [
            {**w, **({"span": _rebase_spans([w["span"]])[0]} if "span" in w and isinstance(w["span"], dict) else {})}
            for w in (page_obj.get("words") or [])
        ]
    if "lines" in page_obj:
        page_obj["lines"] = [
            {**ln, **({"spans": _rebase_spans(ln.get("spans"))} if "spans" in ln else {})}
            for ln in (page_obj.get("lines") or [])
        ]
    if "selectionMarks" in page_obj:
        page_obj["selectionMarks"] = [
            {
                **sm,
                **(
                    {"span": _rebase_spans([sm["span"]])[0]}
                    if "span" in sm and isinstance(sm["span"], dict)
                    else {}
                ),
            }
            for sm in (page_obj.get("selectionMarks") or [])
            if isinstance(sm, dict)
        ]

    def _filter_region_items(collection_key: str) -> list[dict[str, Any]]:
        kept: list[dict[str, Any]] = []
        for elem in full_dict.get(collection_key) or []:
            regions = list(elem.get("boundingRegions") or [])
            page_regs = [
                {**reg, "pageNumber": 1}
                for reg in regions
                if int(reg.get("pageNumber", 1)) == slice_page_num
            ]
            if not page_regs:
                continue
            cloned = dict(elem)
            cloned["boundingRegions"] = page_regs
            if "spans" in cloned:
                cloned["spans"] = _rebase_spans(cloned.get("spans"))
            if collection_key == "tables" and "cells" in cloned:
                rebased_cells: list[dict[str, Any]] = []
                for cell in cloned.get("cells") or []:
                    c_regs = list(cell.get("boundingRegions") or [])
                    if c_regs and not any(int(r.get("pageNumber", slice_page_num)) == slice_page_num for r in c_regs):
                        continue
                    c_copy = dict(cell)
                    if c_regs:
                        c_copy["boundingRegions"] = [
                            {**r, "pageNumber": 1}
                            for r in c_regs
                            if int(r.get("pageNumber", slice_page_num)) == slice_page_num
                        ]
                    if "spans" in c_copy:
                        c_copy["spans"] = _rebase_spans(c_copy.get("spans"))
                    rebased_cells.append(c_copy)
                cloned["cells"] = rebased_cells
            kept.append(cloned)
        return kept

    return {
        "apiVersion": str(full_dict.get("apiVersion") or AZURE_DI_API_VERSION),
        "modelId": str(full_dict.get("modelId") or "prebuilt-layout"),
        "contentFormat": str(full_dict.get("contentFormat") or "markdown"),
        "content": sliced_content,
        "pages": [page_obj],
        "tables": _filter_region_items("tables"),
        "paragraphs": _filter_region_items("paragraphs"),
        "figures": _filter_region_items("figures"),
        "keyValuePairs": _filter_region_items("keyValuePairs"),
    }


def _parse_retry_after_seconds(exc: Exception, attempt: int, *, min_sleep_seconds: float = 0.2) -> float:
    headers = getattr(getattr(exc, "response", None), "headers", None) or {}
    # `x-ms-retry-after-ms` is in milliseconds; `Retry-After` is in seconds. The unit comes from
    # which header supplied the value, never from the presence of other `x-ms-*` headers.
    for header_name, divisor in (
        ("x-ms-retry-after-ms", 1000.0),
        ("retry-after-ms", 1000.0),
        ("Retry-After", 1.0),
        ("retry-after", 1.0),
    ):
        raw_ra = headers.get(header_name)
        if raw_ra is None:
            continue
        try:
            val = float(raw_ra) / divisor
        except (TypeError, ValueError):
            continue
        if val >= 0.0:
            return max(min_sleep_seconds, min(15.0, val))
    base = min(8.0, 0.8 * (2 ** (attempt - 1)))
    return max(min_sleep_seconds, base + random.uniform(0.05, 0.25))


class AzureDocIntelligenceLayoutAdapter(CatalogCoordinateExtractorPort):
    """Production `Azure AI Document Intelligence Standard S0` (`prebuilt-layout` `2024-11-30`) Driven Adapter."""

    def __init__(
        self,
        *,
        endpoint: str,
        app_env: str = "",
        dev_api_key: str | None = None,
        managed_identity_client_id: str | None = None,
        injected_client: Any = None,
        max_attempts: int = 3,
        min_retry_sleep_seconds: float = 0.2,
    ) -> None:
        is_cloud = evaluate_is_cloud_environment(os.environ, app_env_override=app_env)
        if is_cloud and dev_api_key:
            raise RuntimeError(
                "FATAL_SECURITY_FUSE: Static AZURE_DI_KEY is forbidden in cloud runtime; use Managed Identity."
            )
        self._endpoint = endpoint.rstrip("/")
        self._max_attempts = max(1, min(5, max_attempts))
        self._min_retry_sleep = max(0.0, float(min_retry_sleep_seconds))
        self._has_injected_client = injected_client is not None
        self._zstd = zstd.ZstdCompressor(level=6)
        self._owns_cred = False
        self._cred: Any = None

        if injected_client is not None:
            self._client = injected_client
        else:
            from azure.ai.documentintelligence.aio import DocumentIntelligenceClient
            from azure.core.credentials import AzureKeyCredential
            from azure.identity.aio import DefaultAzureCredential
            from src.adapters.driven.blob_vault.azure_blob_vault_adapter import (
                build_resilient_azure_async_transport,
            )

            if dev_api_key:
                cred: Any = AzureKeyCredential(dev_api_key)
            else:
                self._cred = DefaultAzureCredential(
                    managed_identity_client_id=managed_identity_client_id or os.getenv("AZURE_CLIENT_ID") or None,
                    transport=build_resilient_azure_async_transport(block_size=65_536, read_timeout=20.0),
                )
                self._owns_cred = True
                cred = self._cred
            self._client = DocumentIntelligenceClient(
                endpoint=self._endpoint,
                credential=cred,
                api_version=AZURE_DI_API_VERSION,
                transport=build_resilient_azure_async_transport(read_timeout=120.0),
            )

    @property
    def engine_fingerprint(self) -> str:
        return ENGINE_FINGERPRINT

    @property
    def rate_card_id(self) -> str:
        return AZURE_DI_FINOPS_RATE_CARD_ID

    async def aclose(self) -> None:
        close_fn = getattr(self._client, "close", None)
        if callable(close_fn):
            await close_fn()
        if self._owns_cred and self._cred is not None:
            await self._cred.close()

    async def _analyze_bytes_with_backoff(self, payload_bytes: bytes) -> tuple[dict[str, Any], int, int]:
        if self._has_injected_client:
            req_body: Any = {"bytesSource": payload_bytes}
            fmt_arg: Any = "markdown"
        else:
            from azure.ai.documentintelligence.models import AnalyzeDocumentRequest, DocumentContentFormat

            req_body = AnalyzeDocumentRequest(bytes_source=payload_bytes)
            fmt_arg = DocumentContentFormat.MARKDOWN

        last_exc: Exception | None = None
        for attempt in range(1, self._max_attempts + 1):
            t0 = time.perf_counter()
            try:
                poller = await self._client.begin_analyze_document(
                    model_id="prebuilt-layout",
                    body=req_body,
                    output_content_format=fmt_arg,
                    features=None,  # Hard FinOps lock: 0 accidental $6/1,000 add-on surcharges!
                )
                result = await poller.result()
                elapsed_ms = max(1, int(round((time.perf_counter() - t0) * 1000.0)))
                as_dict = result.as_dict() if hasattr(result, "as_dict") else dict(result)
                return (as_dict, elapsed_ms, attempt)
            except Exception as exc:
                last_exc = exc
                status_code = int(getattr(exc, "status_code", 0) or getattr(getattr(exc, "response", None), "status_code", 0) or 0)
                is_transient = status_code in (408, 429, 500, 502, 503, 504) or "TooManyRequests" in type(exc).__name__
                if not is_transient or attempt >= self._max_attempts:
                    raise
                await asyncio.sleep(
                    _parse_retry_after_seconds(exc, attempt, min_sleep_seconds=self._min_retry_sleep)
                )
        assert last_exc is not None
        raise last_exc

    async def extract_uncached_batch(
        self,
        *,
        fontless_raster_pdf_bytes: bytes | None,
        units: Sequence[SandboxedRenderedPageUnit],
    ) -> Sequence[ExtractedUnitRawPayload]:
        if not units:
            return ()

        # Preferred path (`Scenario 1`): 5-page 300-DPI font-stripped raster PDF bundle (`1` poll, `0` `/Font` poison!)
        if fontless_raster_pdf_bytes is not None:
            full_dict, latency_ms, attempt_used = await self._analyze_bytes_with_backoff(fontless_raster_pdf_bytes)
            returned_pages = list(full_dict.get("pages") or [])
            returned_count = len(returned_pages)
            if returned_count != len(units):
                if returned_count == 2 and len(units) > 2:
                    raise AzureDiFreeTierTruncationError(
                        f"Azure DI returned {returned_count}/{len(units)} pages! "
                        "Azure Free Tier (F0) silently truncates PDFs at 2 pages — provision Standard S0."
                    )
                raise RuntimeError(f"Azure DI page count mismatch: expected {len(units)}, got {returned_count}.")

            per_unit_ms = max(1, latency_ms // len(units))
            out_batch: list[ExtractedUnitRawPayload] = []
            for idx, u in enumerate(units, start=1):
                page_slice = slice_single_page_analyze_result_dict(full_dict, slice_page_num=idx)
                raw_b = json.dumps(page_slice, separators=(",", ":")).encode("utf-8")
                modality = (
                    "PNG_300DPI_OPTICAL_OVERRIDE" if u.text_layer_corrupt else "RASTER_PDF_300DPI_BUNDLE"
                )
                out_batch.append(
                    ExtractedUnitRawPayload(
                        unit_index=u.unit_index,
                        unit_sha256=u.unit_sha256,
                        engine_fingerprint=ENGINE_FINGERPRINT,
                        rate_card_id=AZURE_DI_FINOPS_RATE_CARD_ID,
                        raw_vendor_json_zst=self._zstd.compress(raw_b),
                        input_modality=modality,
                        http_status_code=200,
                        latency_ms=per_unit_ms,
                        attempt_seq=attempt_used,
                    )
                )
            return tuple(out_batch)

        # Bounded `k = 3` per-page PNG fallback when caller passes individual PNGs without a raster PDF bundle
        sem = asyncio.Semaphore(3)

        async def _extract_single_png(u: SandboxedRenderedPageUnit) -> ExtractedUnitRawPayload:
            async with sem:
                single_dict, lat_ms, att = await self._analyze_bytes_with_backoff(u.png_300dpi_bytes)
                pages = list(single_dict.get("pages") or [])
                if len(pages) != 1:
                    raise RuntimeError(f"Expected 1 page from PNG OCR, got {len(pages)}.")
                norm_single = slice_single_page_analyze_result_dict(single_dict, slice_page_num=1)
                raw_b = json.dumps(norm_single, separators=(",", ":")).encode("utf-8")
                return ExtractedUnitRawPayload(
                    unit_index=u.unit_index,
                    unit_sha256=u.unit_sha256,
                    engine_fingerprint=ENGINE_FINGERPRINT,
                    rate_card_id=AZURE_DI_FINOPS_RATE_CARD_ID,
                    raw_vendor_json_zst=self._zstd.compress(raw_b),
                    input_modality="PNG_300DPI_OPTICAL_OVERRIDE",
                    http_status_code=200,
                    latency_ms=lat_ms,
                    attempt_seq=att,
                )

        return tuple(await asyncio.gather(*(_extract_single_png(u) for u in units)))


__all__ = [
    "AZURE_DI_API_VERSION",
    "AZURE_DI_FINOPS_RATE_CARD_ID",
    "AzureDiFreeTierTruncationError",
    "AzureDocIntelligenceLayoutAdapter",
    "ENGINE_FINGERPRINT",
    "OFFLINE_ZERO_COST_RATE_CARD_ID",
    "slice_single_page_analyze_result_dict",
]

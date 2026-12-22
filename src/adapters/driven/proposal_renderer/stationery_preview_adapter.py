"""Stationery Multi-Format Preview & Page Rasterization Driven Adapter (`src/adapters/driven/proposal_renderer/stationery_preview_adapter.py`).

Coordinates (`RULE-03`):
- [Row 6: Document Rendering & Export x Col 1: Bounded WeasyPrint / OpenXML Preview Adapter]
- Is It a Sidecar?: NO (renders `.pdf`/`.docx`/`.xlsx` preview bundles and PNG page rasters behind semaphore/SSRF/page-cap guards).
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
import hashlib
from typing import Any
from uuid import UUID

from src.adapters.driven.proposal_renderer.canonical_template_pack_builder import (
    build_multipage_sample_offer_and_isa20_fixture,
    get_builtin_canonical_slot_bytes,
)
from src.adapters.driven.proposal_renderer.technical_proposal_exporter import (
    TechnicalProposalDocumentExporter,
)
from src.adapters.driven.proposal_renderer.weasyprint_pdf_renderer import (
    MAX_PDF_PAGES,
    WeasyPrintPageLimitExceededError,
    WeasyPrintProposalPdfRenderer,
    WeasyPrintRenderTimeoutError,
    WeasyPrintSsrfBlockedError,
    probe_weasyprint_available,
)
from src.core.contexts.proposal_closure.output_template_contracts import (
    TemplateArtifactSlot,
)
from src.core.ports.driven.platform_vault_finops_worm_ports import CatalogBlobVaultPort


@dataclass
class StationPreviewRenderArtifact:
    """Rendered multi-page proposal & datasheet preview bundle."""

    pdf_bytes: bytes
    docx_bytes: bytes
    xlsx_bytes: bytes
    page_count: int
    render_ms: int
    renderer_engine: str
    utf8_symbols_verified: tuple[str, ...]
    extracted_char_count: int
    zero_truncation_verified: bool
    last_tag_verified: str | None
    pdf_sha256: str


def probe_pdf_renderer_status() -> tuple[bool, str]:
    """Probes native `WeasyPrint` availability for Stationery Studio."""
    return probe_weasyprint_available()


def get_starter_template_slot_bytes(slot_role: TemplateArtifactSlot) -> bytes:
    """Returns canonical starter template bytes for `slot_role`."""
    return get_builtin_canonical_slot_bytes(slot_role)


async def get_starter_template_slot_bytes_async(slot_role: TemplateArtifactSlot) -> bytes:
    """Offloads starter template synthesis onto thread executor (`0` event-loop block)."""
    return await asyncio.to_thread(get_builtin_canonical_slot_bytes, slot_role)


async def render_stationery_preview_bundle(
    *,
    tag_count: int,
    custom_html_str: str | None,
    custom_docx_bytes: bytes | None,
    max_pdf_pages: int | None,
    preview_semaphore: asyncio.Semaphore,
    blob_vault: CatalogBlobVaultPort | None = None,
    tenant_id: UUID | None = None,
    preview_container: str = "supply-stationery-previews",
) -> StationPreviewRenderArtifact:
    """Renders multi-page sample Offer & datasheet `.pdf`/`.docx`/`.xlsx` preview off event loop (`0` pod-RAM cache)."""

    def _prepare_fixture_and_exporter() -> tuple[Any, Any, str, Any]:
        snap, st, ref = build_multipage_sample_offer_and_isa20_fixture(tag_count=tag_count)
        return snap, st, ref, TechnicalProposalDocumentExporter()

    snapshot, state, ref_no, exporter = await asyncio.to_thread(_prepare_fixture_and_exporter)
    clamped_pages = (
        max(1, min(MAX_PDF_PAGES, int(max_pdf_pages)))
        if max_pdf_pages is not None
        else None
    )
    try:
        async with preview_semaphore:
            pdf_receipt = await asyncio.to_thread(
                exporter.render_pdf_with_verification,
                snapshot=snapshot,
                state=state,
                ref_no=ref_no,
                custom_paged_html_template=custom_html_str,
                max_pdf_pages=clamped_pages,
            )
    except WeasyPrintSsrfBlockedError as ssrf_exc:
        raise ValueError(f"WEASYPRINT_SSRF_URL_BLOCKED:{ssrf_exc}") from ssrf_exc
    except WeasyPrintPageLimitExceededError as cap_exc:
        raise OverflowError(
            f"WEASYPRINT_PAGE_CAP_EXCEEDED:{cap_exc.page_count}:{cap_exc.max_pdf_pages}:{cap_exc}"
        ) from cap_exc
    except WeasyPrintRenderTimeoutError as to_exc:
        raise TimeoutError(f"WEASYPRINT_RENDER_TIMEOUT:{to_exc}") from to_exc

    docx_bytes = await asyncio.to_thread(
        exporter.build_docx_bytes,
        snapshot=snapshot,
        state=state,
        ref_no=ref_no,
        template_docx_bytes=custom_docx_bytes,
    )
    xlsx_bytes = await asyncio.to_thread(
        exporter.build_xlsx_bytes,
        snapshot=snapshot,
        state=state,
        ref_no=ref_no,
    )
    if blob_vault is not None:
        if tenant_id is None:
            raise PermissionError("TENANT_ID_REQUIRED_FOR_PREVIEW_BLOB")
        for fmt_ext, content_type, blob_payload in (
            ("pdf", "application/pdf", pdf_receipt.pdf_bytes),
            (
                "docx",
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                docx_bytes,
            ),
            (
                "xlsx",
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                xlsx_bytes,
            ),
        ):
            payload_sha = hashlib.sha256(blob_payload).hexdigest()
            await blob_vault.put_claim_check_blob(
                container_name=preview_container,
                content_bytes=blob_payload,
                content_type=content_type,
                blob_name_override=f"{tenant_id}/stationery_preview/{payload_sha}.{fmt_ext}",
                tenant_id=tenant_id,
            )
    return StationPreviewRenderArtifact(
        pdf_bytes=pdf_receipt.pdf_bytes,
        docx_bytes=docx_bytes,
        xlsx_bytes=xlsx_bytes,
        page_count=pdf_receipt.page_count,
        render_ms=pdf_receipt.render_ms,
        renderer_engine=pdf_receipt.renderer_engine,
        utf8_symbols_verified=pdf_receipt.utf8_symbols_verified,
        extracted_char_count=pdf_receipt.extracted_char_count,
        zero_truncation_verified=pdf_receipt.zero_truncation_verified,
        last_tag_verified=pdf_receipt.last_tag_verified,
        pdf_sha256=pdf_receipt.pdf_sha256,
    )


async def rasterize_preview_pdf_page_png(
    pdf_bytes: bytes,
    *,
    page_num_1based: int,
    dpi: int = 144,
) -> bytes:
    """Rasterizes one rendered preview PDF page into PNG bytes via `pypdfium2`."""
    png_bytes, _w, _h = await asyncio.to_thread(
        WeasyPrintProposalPdfRenderer.rasterize_pdf_page_to_png_bytes,
        pdf_bytes,
        page_num_1based=page_num_1based,
        dpi=dpi,
    )
    return png_bytes

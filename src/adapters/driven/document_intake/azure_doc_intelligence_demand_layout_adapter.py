"""Cloud Demand Azure AI Document Intelligence S0 Optical Layout & Embedded Image OCR Adapter (`NF-10`).

Promotes Azure DI S0 (`prebuilt-layout:2024-11-30`, Entra Managed Identity `docIntelUserDemandRfq`)
optical extraction for scanned PDFs AND embedded buyer email raster images (`.png`, `.jpg`, `.jpeg`,
`.tif`, `.tiff`, `.bmp`, `.webp`) into `src/adapters/driven/document_intake/`, reusing
`MultimodalBuyerPacketExtractorAdapter` + `AzureDocIntelligenceLayoutAdapter` + `coord_normalizer`
with strict conjunctive `P-15` Wall-1 allowlist BEFORE any blob read or DI S0 invocation.

Coordinates (`RULE-03`):
- [Row 2: System of Intelligence + Row 5: System of Compliance x Col 5: Azure AI Document Intelligence S0]
- Is It a Sidecar?: NO (`0` WinRT lock-in, `0` static API keys in cloud, `0` DB write handles,
  strict Cache-Erase Equivalence).
"""

from __future__ import annotations

import asyncio
import hashlib
import io
import json
from uuid import UUID

from src.adapters.driven.catalog_ingestion.coord_normalizer import (
    normalize_page_analyze_result,
)
from src.adapters.driven.catalog_ingestion.optical_policy_loader import (
    load_cartridge_optical_policy,
)
from src.adapters.driven.document_intake.multimodal_extractor import (
    MultimodalBuyerPacketExtractorAdapter,
    _enforce_v_intake_p15_allowlist,
    _split_sanitized_blob_uri,
)
from src.core.contexts.intake_triage.aggregates import PacketArtifactClassification
from src.core.ports.driven.buyer_packet_extraction_port import (
    BuyerPacketExtractionPort,
    ExtractedArtifactLayout,
    PacketArtifactRef,
)
from src.core.ports.driven.intake_extraction_ports import (
    DocumentExtractionWorkerPort,
    ExtractedArtifactFragment,
)
from src.core.ports.driven.optical_extraction_ports import (
    CatalogCoordinateExtractorPort,
)
from src.core.ports.driven.pdf_sandbox_ports import (
    SandboxedMediaParserPort,
    SandboxedRenderedPageUnit,
)
from src.core.ports.driven.platform_vault_finops_worm_ports import CatalogBlobVaultPort
from src.core.shared_kernel.compliance_precedence_contracts import AuthorityTier
from src.core.shared_kernel.demand.demand_glassbox_models import (
    EvidenceSourceKind,
    SpatialEvidenceCitation,
)
from src.core.shared_kernel.optical_metrology_policy import OpticalMetrologyPolicyProfile
from src.core.shared_kernel.primitives import TenantId

_RASTER_IMAGE_SUFFIXES: tuple[str, ...] = (
    ".png",
    ".jpg",
    ".jpeg",
    ".tif",
    ".tiff",
    ".bmp",
    ".webp",
)


def _raster_image_bytes_to_fontless_pdf_and_unit(
    raw_bytes: bytes,
) -> tuple[bytes, SandboxedRenderedPageUnit]:
    """Converts a buyer raster image (email screenshot/nameplate/scan) to a 1-page fontless PDF for Azure DI S0."""
    from PIL import Image

    with Image.open(io.BytesIO(raw_bytes)) as im:
        rgb_img = im.convert("RGB")
        width_px, height_px = rgb_img.size
        png_buf = io.BytesIO()
        rgb_img.save(png_buf, format="PNG")
        png_bytes = png_buf.getvalue()
        pdf_buf = io.BytesIO()
        rgb_img.save(pdf_buf, format="PDF")
        pdf_bytes = pdf_buf.getvalue()

    unit = SandboxedRenderedPageUnit(
        unit_index=1,
        unit_sha256=hashlib.sha256(png_bytes).hexdigest(),
        png_300dpi_bytes=png_bytes,
        width_px=width_px,
        height_px=height_px,
        effective_dpi=300,
        page_rotation_deg=0,
        text_layer_corrupt=True,
        gibberish_ratio_bps=0,
        triggered_signals=("DEMAND_RASTER_IMAGE_ATTACHMENT",),
        has_invisible_tr3_ghost=False,
        shielded_native_text="",
    )
    return pdf_bytes, unit


class AzureDocIntelligenceDemandLayoutAdapter(
    BuyerPacketExtractionPort,
    DocumentExtractionWorkerPort,
):
    """Production cloud Demand layout & embedded raster image extractor backed by Azure DI S0."""

    def __init__(
        self,
        *,
        blob_vault: CatalogBlobVaultPort,
        sandbox_parser: SandboxedMediaParserPort,
        coord_extractor: CatalogCoordinateExtractorPort,
        default_container: str = "demand-rfq-sanitized",
        optical_policy: OpticalMetrologyPolicyProfile | None = None,
    ) -> None:
        self._blob_vault = blob_vault
        self._coord_extractor = coord_extractor
        self._default_container = default_container
        self._optical_policy = optical_policy
        self._delegate = MultimodalBuyerPacketExtractorAdapter(
            blob_vault=blob_vault,
            sandbox_parser=sandbox_parser,
            coord_extractor=coord_extractor,
            default_container=default_container,
            optical_policy=optical_policy,
        )

    def clear_cache(self) -> None:
        self._delegate.clear_cache()

    async def extract_artifact_layout_async(
        self,
        *,
        tenant_id: TenantId,
        artifact_ref: PacketArtifactRef,
        sanitized_blob_uri: str,
        ocr_page_budget: int,
    ) -> ExtractedArtifactLayout:
        if tenant_id is None:
            raise PermissionError("TENANT_ID_REQUIRED_FOR_DEMAND_OCR")
        fname_lower = artifact_ref.original_filename.strip().lower()
        if not fname_lower.endswith(_RASTER_IMAGE_SUFFIXES):
            return await self._delegate.extract_artifact_layout_async(
                tenant_id=tenant_id,
                artifact_ref=artifact_ref,
                sanitized_blob_uri=sanitized_blob_uri,
                ocr_page_budget=ocr_page_budget,
            )

        # Enforce strict Wall-1 P-15 conjunctive allowlist BEFORE reading blob or calling Azure DI S0!
        _enforce_v_intake_p15_allowlist(
            disposition=artifact_ref.airlock_disposition,
            post_ocr_state=artifact_ref.post_ocr_state,
            blob_uri=sanitized_blob_uri,
            context_label="AzureDocIntelligenceDemandLayoutAdapter",
        )
        c_name, b_name = _split_sanitized_blob_uri(
            sanitized_blob_uri, default_container=self._default_container
        )
        raw_bytes = await self._blob_vault.get_claim_check_bytes(
            container_name=c_name,
            blob_name=b_name,
            tenant_id=tenant_id.value,
        )
        pol = (
            self._optical_policy
            if self._optical_policy is not None
            else await asyncio.to_thread(load_cartridge_optical_policy)
        )
        raster_pdf_bytes, unit = await asyncio.to_thread(
            _raster_image_bytes_to_fontless_pdf_and_unit, raw_bytes
        )

        citations: list[SpatialEvidenceCitation] = []
        markdown_lines: list[str] = []
        ocr_pages_billed = 0
        min_conf_bps = 10_000
        if ocr_page_budget > 0:
            payloads = await self._coord_extractor.extract_uncached_batch(
                fontless_raster_pdf_bytes=raster_pdf_bytes,
                units=[unit],
            )
            for payload in payloads:
                ocr_pages_billed += 1
                anchors, _inline, _zst, _dig, page_conf, _ang, _wms = normalize_page_analyze_result(
                    raw_vendor_json_zst=payload.raw_vendor_json_zst,
                    unit_index=unit.unit_index,
                    unit_sha256=unit.unit_sha256,
                    artifact_id_seed=str(artifact_ref.artifact_id),
                    effective_dpi=unit.effective_dpi,
                    text_layer_corrupt=True,
                    native_spans=(),
                    vector_grid_hints=(),
                    policy=pol,
                )
                min_conf_bps = min(min_conf_bps, page_conf)
                for anc in anchors:
                    preview = anc.markdown_preview.strip()
                    if not preview:
                        continue
                    markdown_lines.append(preview)
                    citations.append(
                        SpatialEvidenceCitation(
                            source_kind=EvidenceSourceKind.BUYER_ARTIFACT,
                            document_id=str(artifact_ref.artifact_id),
                            document_label=artifact_ref.original_filename,
                            authority_tier=AuthorityTier.T2_LINE_DATASHEET_OR_EMAIL,
                            page_number=1,
                            bbox_bps=anc.bbox_bps,
                            verbatim_excerpt=preview[:400],
                            calibrated_conf_bps=anc.optical_conf_bps,
                        )
                    )
                    min_conf_bps = min(min_conf_bps, anc.optical_conf_bps)

        extracted_md = "\n".join(markdown_lines)
        digest_payload = json.dumps(
            {
                "artifact_id": str(artifact_ref.artifact_id),
                "doc_sha256": artifact_ref.doc_sha256,
                "page_count": 1,
                "ocr_pages_billed": ocr_pages_billed,
                "min_optical_conf_bps": min_conf_bps,
                "extracted_markdown": extracted_md,
            },
            separators=(",", ":"),
            ensure_ascii=False,
        ).encode("utf-8")
        return ExtractedArtifactLayout(
            artifact_id=artifact_ref.artifact_id,
            doc_sha256=artifact_ref.doc_sha256,
            page_count=1,
            ocr_pages_billed=ocr_pages_billed,
            cache_hit_pages=0,
            min_optical_conf_bps=min_conf_bps,
            extracted_markdown=extracted_md,
            citations=tuple(citations),
            provider_fingerprint=self._coord_extractor.engine_fingerprint,
            cache_erase_digest_sha256=hashlib.sha256(digest_payload).hexdigest(),
        )

    async def extract_document_fragments(
        self,
        *,
        tenant_id: UUID,
        quote_case_uuid: UUID,
        artifacts: tuple[PacketArtifactClassification, ...],
    ) -> tuple[ExtractedArtifactFragment, ...]:
        if tenant_id is None:
            raise PermissionError("TENANT_ID_REQUIRED_FOR_DEMAND_OCR")
        for art in artifacts:
            _enforce_v_intake_p15_allowlist(
                disposition=art.disposition,
                post_ocr_state=art.post_ocr_state,
                blob_uri=art.claim_check_blob_uri,
                context_label="AzureDocIntelligenceDemandLayoutAdapter",
            )
        out_fragments: list[ExtractedArtifactFragment] = []
        tid_vo = TenantId(tenant_id)
        for art in artifacts:
            if not art.original_filename.strip().lower().endswith(_RASTER_IMAGE_SUFFIXES):
                sub = await self._delegate.extract_document_fragments(
                    tenant_id=tenant_id,
                    quote_case_uuid=quote_case_uuid,
                    artifacts=(art,),
                )
                out_fragments.extend(sub)
                continue
            art_uuid = (
                UUID(art.artifact_id)
                if len(art.artifact_id) == 36
                else UUID(bytes=hashlib.sha256(art.artifact_id.encode("utf-8")).digest()[:16])
            )
            ref = PacketArtifactRef(
                artifact_id=art_uuid,
                quote_case_uuid=quote_case_uuid,
                revision_label="R0",
                original_filename=art.original_filename,
                media_type="image/png",
                doc_sha256=art.doc_sha256,
                airlock_disposition=art.disposition,
                post_ocr_state=art.post_ocr_state,
                sanitized_blob_uri=art.claim_check_blob_uri,
            )
            layout = await self.extract_artifact_layout_async(
                tenant_id=tid_vo,
                artifact_ref=ref,
                sanitized_blob_uri=art.claim_check_blob_uri,
                ocr_page_budget=25,
            )
            out_fragments.append(
                ExtractedArtifactFragment(
                    artifact_id=art.artifact_id,
                    original_filename=art.original_filename,
                    extracted_text=layout.extracted_markdown,
                    citations=layout.citations,
                    min_optical_conf_bps=layout.min_optical_conf_bps,
                )
            )
        return tuple(out_fragments)


__all__ = ["AzureDocIntelligenceDemandLayoutAdapter"]

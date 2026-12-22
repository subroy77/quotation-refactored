"""Local Document Layout Intelligence Adapter (`local_document_layout_extractor.py`).

Driven Adapter (`Row 2: System of Intelligence x Col 1 / Col 3B Local Engine`, evolving to `Col 5 Azure AI Document Intelligence`):
Implements both `DocumentLayoutExtractionPort` and `DocumentLayoutIntelligencePort` locally at Rs.0.00 cloud spend.
"""

from __future__ import annotations

from decimal import Decimal
import hashlib
from pathlib import Path

from src.adapters.driven.document_intake.multimodal_extractor import (
    FrugalMultimodalIntakeAdapter,
    IntraPacketPrecedenceResolver,
    PromptInjectionAndMicroscopicSanitizer,
    discover_case_files,
    extract_pdf_tj_kerning_lines,
)
from src.core.ports.driven.quotation_driven_ports import (
    ArtifactBlobVaultPort,
    DocumentIntakeAirlockPort,
    DocumentLayoutExtractionResult,
    DocumentLayoutIntelligencePort,
    DocumentLayoutSpan,
)
from src.core.shared_kernel.primitives import FourBandConfidenceScale


class LocalDocumentLayoutIntelligenceAdapter(
    FrugalMultimodalIntakeAdapter, DocumentLayoutIntelligencePort
):
    """Clean-room Local Emulator for Document Layout Intelligence (`prebuilt-layout v4.0`)."""

    PROVIDER_NAME = "LOCAL_DOCUMENT_INTELLIGENCE_PREBUILT_LAYOUT_V4"

    def __init__(
        self,
        airlock_port: DocumentIntakeAirlockPort | None = None,
        blob_vault_port: ArtifactBlobVaultPort | None = None,
        enquiries_root: Path | None = None,
    ) -> None:
        super().__init__(
            airlock_port=airlock_port,
            blob_vault_port=blob_vault_port,
        )
        self._enquiries_root = enquiries_root

    @staticmethod
    def _extract_pdf_tj_kerning_lines(raw_bytes: bytes) -> list[str]:
        return extract_pdf_tj_kerning_lines(raw_bytes)

    def analyze_document_layout(
        self,
        file_path_str: str,
        document_id: str,
    ) -> DocumentLayoutExtractionResult:
        """Implements `DocumentLayoutIntelligencePort.analyze_document_layout` directly over raw bytes."""
        p = Path(file_path_str)
        raw_bytes = p.read_bytes() if p.exists() else b""
        tj_lines = extract_pdf_tj_kerning_lines(raw_bytes) if p.suffix.lower() == ".pdf" else []
        intake = self.ingest_case_packet(
            canonical_case_id=document_id,
            pinned_cartridge_sha256=hashlib.sha256(raw_bytes).hexdigest(),
            file_paths=(file_path_str,),
        )
        spans = intake.active_spans
        doc_spans = tuple(
            DocumentLayoutSpan(
                page_number=s.page_number,
                section_role=s.span_kind,
                text_content=s.verbatim_quote,
                bbox_norm=s.bbox_norm,
                optical_confidence=s.c_cell_cal,
                confidence_band=s.optical_band.value,
            )
            for s in spans
        )
        md_lines = tj_lines if tj_lines else [s.verbatim_quote for s in spans]
        min_conf = min((s.c_cell_cal for s in spans), default=Decimal("0.98"))
        band = FourBandConfidenceScale.classify(min_conf, Decimal("0.98"), self._conf_thresholds)
        return DocumentLayoutExtractionResult(
            document_id=document_id,
            filename=p.name,
            media_type=p.suffix.lower().lstrip(".") or "pdf",
            page_count=max((s.page_number for s in spans), default=1),
            min_optical_confidence=min_conf,
            overall_confidence_band=band.value,
            extracted_markdown="\n".join(md_lines[:60]),
            spans=doc_spans,
            extracted_key_values={"security_notes_count": str(len(intake.security_quarantine_notes))},
            provider_name=self.PROVIDER_NAME,
        )


__all__ = [
    "FrugalMultimodalIntakeAdapter",
    "IntraPacketPrecedenceResolver",
    "LocalDocumentLayoutIntelligenceAdapter",
    "PromptInjectionAndMicroscopicSanitizer",
    "discover_case_files",
]

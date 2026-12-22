"""Driven OCR & Layout Coordinate Extraction Adapters (`Q-S1P-21`)."""

from __future__ import annotations

from src.adapters.driven.ocr.azure_doc_intelligence_adapter import (
    AZURE_DI_API_VERSION,
    AZURE_DI_FINOPS_RATE_CARD_ID,
    AzureDiFreeTierTruncationError,
    AzureDocIntelligenceLayoutAdapter,
    ENGINE_FINGERPRINT,
    OFFLINE_ZERO_COST_RATE_CARD_ID,
    slice_single_page_analyze_result_dict,
)
from src.adapters.driven.ocr.local_docling_adapter import (
    DOCLING_ENGINE_FINGERPRINT,
    LocalDoclingPdfLayoutAdapter,
)

__all__ = [
    "AZURE_DI_API_VERSION",
    "AZURE_DI_FINOPS_RATE_CARD_ID",
    "AzureDiFreeTierTruncationError",
    "AzureDocIntelligenceLayoutAdapter",
    "DOCLING_ENGINE_FINGERPRINT",
    "ENGINE_FINGERPRINT",
    "LocalDoclingPdfLayoutAdapter",
    "OFFLINE_ZERO_COST_RATE_CARD_ID",
    "slice_single_page_analyze_result_dict",
]

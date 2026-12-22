"""Demand-Side Document Intake Airlock, Chiral Redaction, CAD/Legacy Parsers & Multimodal Extraction Adapters."""

from __future__ import annotations

from src.adapters.driven.document_intake.chiral_spreadsheet_parser import (
    ChiralSpreadsheetParserAdapter,
    OpenpyxlAndGridChiralRedactorAdapter,
    REDACTED_COMMERCIAL_HEADER_SENTINEL,
    redact_biff8_xls_bytes,
    redact_csv_bytes,
    redact_xlsx_bytes_in_place,
)
from src.adapters.driven.document_intake.document_intake_airlock import (
    DocumentIntakeAirlockAdapter,
    FourGateAirlockAdapter,
    FourGateIntakeAirlockAdapter,
    TwoStageDocumentIntakeAirlockAdapter,
    load_airlock_policy_config_from_cartridge,
    load_airlock_policy_from_cartridge,
)
from src.adapters.driven.document_intake.legacy_office_and_mail_parser import (
    ArchiveSecurityFenceError,
    carve_embedded_images_from_bytes,
    decode_text_with_cascade,
    parse_structured_document_bytes,
    validate_zip_archive_fence,
)
from src.adapters.driven.document_intake.local_document_layout_extractor import (
    LocalDocumentLayoutIntelligenceAdapter,
)
from src.adapters.driven.document_intake.local_drawing_geometry_extractor import (
    LocalDrawingGeometryVisionAdapter,
)
from src.adapters.driven.document_intake.multimodal_extractor import (
    FrugalMultimodalIntakeAdapter,
    IntraPacketPrecedenceResolver,
    MultimodalBuyerPacketExtractorAdapter,
    PromptInjectionAndMicroscopicSanitizer,
    discover_case_files,
)
from src.adapters.driven.document_intake.vector_cad_geometry_parser import (
    DxfBombFuseExceededError,
    detect_dwg_magic_version,
    looks_like_dxf_bytes,
    parse_cad_document_bytes,
    render_dxf_preview_svg,
)

__all__ = [
    "ArchiveSecurityFenceError",
    "ChiralSpreadsheetParserAdapter",
    "DocumentIntakeAirlockAdapter",
    "DxfBombFuseExceededError",
    "FourGateAirlockAdapter",
    "FourGateIntakeAirlockAdapter",
    "FrugalMultimodalIntakeAdapter",
    "IntraPacketPrecedenceResolver",
    "LocalDocumentLayoutIntelligenceAdapter",
    "LocalDrawingGeometryVisionAdapter",
    "MultimodalBuyerPacketExtractorAdapter",
    "OpenpyxlAndGridChiralRedactorAdapter",
    "PromptInjectionAndMicroscopicSanitizer",
    "REDACTED_COMMERCIAL_HEADER_SENTINEL",
    "TwoStageDocumentIntakeAirlockAdapter",
    "carve_embedded_images_from_bytes",
    "decode_text_with_cascade",
    "detect_dwg_magic_version",
    "discover_case_files",
    "load_airlock_policy_config_from_cartridge",
    "load_airlock_policy_from_cartridge",
    "looks_like_dxf_bytes",
    "parse_cad_document_bytes",
    "parse_structured_document_bytes",
    "redact_biff8_xls_bytes",
    "redact_csv_bytes",
    "redact_xlsx_bytes_in_place",
    "render_dxf_preview_svg",
    "validate_zip_archive_fence",
]

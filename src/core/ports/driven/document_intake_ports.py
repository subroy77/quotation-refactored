"""Ring 3A Driven Ports for Two-Stage Gate-0 Hygiene Airlock & Chiral Workbook Redaction (`Q-DS-03`).

Pure Python 3.12 Protocols (`0` external SDKs, `0` floats, `0` `Any`, `0` mutable fields).
"""

from __future__ import annotations

from typing import Literal, Protocol, runtime_checkable
from uuid import UUID

from src.core.contexts.intake_triage.aggregates import (
    AirlockPolicyConfig,
    ChiralRedactionReceipt,
    PostOcrTitleBlockVerdict,
    PreOcrArtifactClassification,
)


@runtime_checkable
class AsyncDocumentIntakeAirlockPort(Protocol):
    """Two-stage pre-OCR and post-OCR document hygiene classification port."""

    async def classify_pre_ocr_artifact(
        self,
        *,
        tenant_id: UUID,
        quote_case_uuid: UUID,
        active_enquiry_code: str,
        quarantine_blob_uri: str,
        normalized_relative_path: str,
        doc_sha256: str,
        policy: AirlockPolicyConfig,
    ) -> PreOcrArtifactClassification: ...

    async def verify_post_ocr_title_block(
        self,
        *,
        tenant_id: UUID,
        quote_case_uuid: UUID,
        active_enquiry_code: str,
        pre_ocr: PreOcrArtifactClassification,
        extracted_header_text: str,
        title_block_ocr_conf_bps: int,
        policy: AirlockPolicyConfig,
    ) -> PostOcrTitleBlockVerdict: ...


@runtime_checkable
class ChiralWorkbookRedactionPort(Protocol):
    """Sanitizes chiral turnaround workbooks by masking commercial rate columns before technical ingestion."""

    async def sanitize_chiral_workbook(
        self,
        *,
        tenant_id: UUID,
        quarantine_blob_uri: str,
        source_sha256: str,
        source_format: Literal["XLSX", "BIFF8_XLS", "CSV"],
        policy: AirlockPolicyConfig,
    ) -> ChiralRedactionReceipt: ...


__all__: tuple[str, ...] = (
    "AsyncDocumentIntakeAirlockPort",
    "ChiralWorkbookRedactionPort",
)

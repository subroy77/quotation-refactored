"""Ring 3A Driven Port for Post-Gate-0 Buyer Packet Layout Extraction (`D-00 § 11.3` / `D-05`).

Pure Python 3.12 Protocol and frozen DTOs (`0` external SDKs, `0` floats, `0` `Any`, `0` mutable fields).
"""

from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Protocol, runtime_checkable
from uuid import UUID

from src.core.contexts.intake_triage.aggregates import (
    AirlockDisposition,
    PostOcrVerificationState,
)
from src.core.shared_kernel.demand.demand_glassbox_models import SpatialEvidenceCitation
from src.core.shared_kernel.primitives import TenantId

_HEX64_RE = re.compile(r"\A[0-9a-f]{64}\Z", re.ASCII)

_SANITIZED_URI_RE = re.compile(
    r"\Ablob://demand-rfq-sanitized/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/[^\s]+\Z",
    re.ASCII,
)


@dataclass(frozen=True, slots=True)
class PacketArtifactRef:
    """Post-Gate-0 artifact handle passed into BuyerPacketExtractionPort (enforces Wall 1 P-15)."""

    artifact_id: UUID
    quote_case_uuid: UUID
    revision_label: str
    original_filename: str
    media_type: str
    doc_sha256: str
    airlock_disposition: AirlockDisposition
    post_ocr_state: PostOcrVerificationState
    sanitized_blob_uri: str

    def __post_init__(self) -> None:
        if not self.original_filename.strip():
            raise ValueError("original_filename must be non-blank")
        if not _HEX64_RE.match(self.doc_sha256):
            raise ValueError("doc_sha256 must be 64 lower-hex")
        if ".." in self.sanitized_blob_uri or not _SANITIZED_URI_RE.match(self.sanitized_blob_uri):
            raise ValueError("sanitized_blob_uri must reference demand-rfq-sanitized/{tenant_id}/...")


@dataclass(frozen=True, slots=True)
class ExtractedArtifactLayout:
    """Cache-Erase-Equivalent layout extraction output anchored to real NormalizedBBoxBps coordinates."""

    artifact_id: UUID
    doc_sha256: str
    page_count: int
    ocr_pages_billed: int
    cache_hit_pages: int
    min_optical_conf_bps: int
    extracted_markdown: str
    citations: tuple[SpatialEvidenceCitation, ...]
    provider_fingerprint: str
    cache_erase_digest_sha256: str

    def __post_init__(self) -> None:
        for nm, val, lo in (
            ("page_count", self.page_count, 1),
            ("ocr_pages_billed", self.ocr_pages_billed, 0),
            ("cache_hit_pages", self.cache_hit_pages, 0),
            ("min_optical_conf_bps", self.min_optical_conf_bps, 0),
        ):
            if not isinstance(val, int) or isinstance(val, bool) or val < lo:
                raise ValueError(f"{nm} must be strict int >= {lo}")
        if self.min_optical_conf_bps > 10000:
            raise ValueError("min_optical_conf_bps must be <= 10000")
        if not _HEX64_RE.match(self.doc_sha256) or not _HEX64_RE.match(self.cache_erase_digest_sha256):
            raise ValueError("sha256 digests must be 64 lower-hex")


@runtime_checkable
class BuyerPacketExtractionPort(Protocol):
    """Swappable driven port (Manifest 16) extracting real-bbox layout from Post-Gate-0 buyer artifacts (D-00 § 11.3)."""

    async def extract_artifact_layout_async(
        self,
        *,
        tenant_id: TenantId,
        artifact_ref: PacketArtifactRef,
        sanitized_blob_uri: str,
        ocr_page_budget: int,
    ) -> ExtractedArtifactLayout: ...


__all__: tuple[str, ...] = (
    "BuyerPacketExtractionPort",
    "ExtractedArtifactLayout",
    "PacketArtifactRef",
)

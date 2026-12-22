"""Ring 3A Driven Port & Key Builders for Consolidated Buyer RFI Clarification Packs (`Q-DS-37`).

Pure Python 3.12 Protocol, StrEnums, frozen DTOs, and pure blob-key builders (`0` SDKs, `0` floats, `0` `Any`).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
import re
from typing import Protocol, runtime_checkable
from uuid import UUID

_SHA256_HEX_RE = re.compile(r"\A[0-9a-f]{64}\Z", re.ASCII)

_SAFE_REV_LABEL_RE = re.compile(r"\A[A-Za-z0-9_-]{1,16}\Z", re.ASCII)

MAX_RFI_BLOB_KEY_CHARS: int = 221


class RfiItemStatus(StrEnum):
    """Lifecycle status of a group-deduplicated buyer technical query item."""

    OPEN_AWAITING_BUYER = "OPEN_AWAITING_BUYER"
    ANSWERED_VERIFIED = "ANSWERED_VERIFIED"
    WAIVED_BY_ENGINEER_ASSUMPTION = "WAIVED_BY_ENGINEER_ASSUMPTION"
    SUPERSEDED_BY_REVISION = "SUPERSEDED_BY_REVISION"


class RfiExportFormat(StrEnum):
    """Canonical UPPER_SNAKE_CASE export formats for consolidated buyer clarification packs."""

    DOCX = "DOCX"
    PDF = "PDF"
    XLSX = "XLSX"

    @property
    def file_extension(self) -> str:
        return self.value.lower()


@dataclass(frozen=True, slots=True)
class ConsolidatedRfiQuestionItem:
    """Single group-deduplicated buyer clarification row (N identical tags collapse to 1 row)."""

    rfi_item_id: UUID
    rfi_code: str
    spec_group_id: str
    affected_tag_numbers: tuple[str, ...]
    affected_quantity_total: int
    topic_code: str
    missing_or_conflicting_slot_id: str
    question_text: str
    engineering_impact_note: str
    source_doc_citation: str
    status: RfiItemStatus
    buyer_reply_value: str | None = None


@dataclass(frozen=True, slots=True)
class GroupUnblockedEvent:
    """Selective wake-up signal emitted after P-15-cleared T1 buyer trickle-reply ingestion."""

    tenant_id: UUID
    quote_case_uuid: UUID
    revision_label: str
    rfi_pack_id: UUID
    reply_artifact_id: UUID
    unblocked_spec_group_ids: tuple[str, ...]
    still_blocked_spec_group_ids: tuple[str, ...]
    answered_rfi_item_ids: tuple[UUID, ...]


@dataclass(frozen=True, slots=True)
class RenderedRfiPackBytes:
    """Pure in-memory rendered clarification pack artifact (zero local disk paths)."""

    rfi_pack_id: UUID
    rfi_pack_seq: int
    export_format: RfiExportFormat
    content_bytes: bytes
    content_sha256: str
    page_count: int | None = None


def build_issued_rfi_worm_blob_key(
    *,
    tenant_id: UUID | None,
    quote_case_uuid: UUID,
    revision_label: str,
    rfi_pack_seq: int,
    content_sha256: str,
    export_format: RfiExportFormat,
) -> str:
    """Build container-relative WORM blob_name in demand-issued-worm-offers (159..175 <= 221; persisted blob:// URI 192..208)."""
    if tenant_id is None:
        raise PermissionError("TENANT_ID_REQUIRED_FOR_DEMAND_VAULT")
    if not _SAFE_REV_LABEL_RE.match(revision_label):
        raise ValueError(f"INVALID_REVISION_LABEL: {revision_label!r}")
    if not isinstance(rfi_pack_seq, int) or isinstance(rfi_pack_seq, bool) or rfi_pack_seq < 1 or rfi_pack_seq > 999:
        raise ValueError(f"RFI_PACK_SEQ_OUT_OF_RANGE: {rfi_pack_seq}")
    if not _SHA256_HEX_RE.match(content_sha256):
        raise ValueError("NON_CONTENT_ADDRESSED_BLOB_FORBIDDEN")
    key = (
        f"{tenant_id}/offers/{quote_case_uuid}/{revision_label}"
        f"/rfi-{rfi_pack_seq:03d}-{content_sha256}.{export_format.file_extension}"
    )
    if len(key) > MAX_RFI_BLOB_KEY_CHARS:
        raise ValueError(f"BLOB_KEY_EXCEEDS_MAX_LENGTH: {len(key)}")
    return key


def build_rfi_draft_blob_key(
    *,
    tenant_id: UUID | None,
    quote_case_uuid: UUID,
    content_sha256: str,
    export_format: RfiExportFormat,
) -> str:
    """Build container-relative draft blob_name in demand-rfq-sanitized (153..154 <= 221; persisted blob:// URI 181..182)."""
    if tenant_id is None:
        raise PermissionError("TENANT_ID_REQUIRED_FOR_DEMAND_VAULT")
    if not _SHA256_HEX_RE.match(content_sha256):
        raise ValueError("NON_CONTENT_ADDRESSED_BLOB_FORBIDDEN")
    key = (
        f"{tenant_id}/rfi_drafts/{quote_case_uuid}"
        f"/{content_sha256}.{export_format.file_extension}"
    )
    if len(key) > MAX_RFI_BLOB_KEY_CHARS:
        raise ValueError(f"BLOB_KEY_EXCEEDS_MAX_LENGTH: {len(key)}")
    return key


@runtime_checkable
class RfiClarificationPackRendererPort(Protocol):
    """Pure synchronous in-memory byte projector (invoked via asyncio.to_thread outside DB tx; 0 disk writes)."""

    def render_rfi_pack_bytes(
        self,
        *,
        rfi_pack_id: UUID,
        rfi_pack_seq: int,
        quote_reference_code: str,
        buyer_display_name: str,
        items: tuple[ConsolidatedRfiQuestionItem, ...],
        export_format: RfiExportFormat,
    ) -> RenderedRfiPackBytes: ...


__all__: tuple[str, ...] = (
    "ConsolidatedRfiQuestionItem",
    "GroupUnblockedEvent",
    "MAX_RFI_BLOB_KEY_CHARS",
    "RenderedRfiPackBytes",
    "RfiClarificationPackRendererPort",
    "RfiExportFormat",
    "RfiItemStatus",
    "build_issued_rfi_worm_blob_key",
    "build_rfi_draft_blob_key",
)

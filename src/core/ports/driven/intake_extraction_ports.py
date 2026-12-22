"""Ring 3A Driven Ports for Read-Only Multimodal Intake Workers & Sole v_intake Commit (`Q-DS-09`, `D-05`).

Pure Python 3.12 Protocols and frozen DTO (`0` external SDKs, `0` floats, `0` `Any`, `0` mutable fields).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Protocol, runtime_checkable
from uuid import UUID

from src.core.contexts.intake_triage.aggregates import PacketArtifactClassification
from src.core.shared_kernel.primitives import TenantId
from src.core.shared_kernel.spatial import NormalizedBBoxBps


@dataclass(frozen=True, slots=True)
class ExtractedArtifactFragment:
    """Single immutable multimodal fragment returned by read-only extraction workers."""

    fragment_id: str
    source_doc_sha256: str
    relative_path: str
    page_num: int
    lexo_rank: str
    modality_kind: Literal["DOCUMENT_TEXT_OR_TABLE", "HARDWARE_PHOTO_OR_CAD", "PDF_ANNOTATION_OR_PUA"]
    verbatim_text: str
    bbox: NormalizedBBoxBps             # Ring-0 [0..10000] x0..y1 + exact 8-point poly8_bps (ROUND_HALF_UP)
    optical_conf_bps: int               # 0..10000 integer basis points
    parent_artifact_sha256: str | None = None


@runtime_checkable
class DocumentExtractionWorkerPort(Protocol):
    """Read-only document/schedule extraction worker port (0 DB commit handles)."""

    async def extract_document_fragments(
        self,
        *,
        tenant_id: UUID,
        quote_case_uuid: UUID,
        artifacts: tuple[PacketArtifactClassification, ...],
    ) -> tuple[ExtractedArtifactFragment, ...]: ...


@runtime_checkable
class VisionCadExtractionWorkerPort(Protocol):
    """Read-only hardware-photo and CAD extraction worker port (0 DB commit handles)."""

    async def extract_vision_and_cad_fragments(
        self,
        *,
        tenant_id: UUID,
        quote_case_uuid: UUID,
        artifacts: tuple[PacketArtifactClassification, ...],
    ) -> tuple[ExtractedArtifactFragment, ...]: ...


@runtime_checkable
class IntakeDossierCommitPort(Protocol):
    """Sole v_intake durable commit port called exclusively by IntakeDossierCoordinator (INV-2.4, GAP-04)."""

    async def commit_intake_dossier_async(
        self,
        *,
        tenant_id: TenantId,
        quote_case_uuid: UUID,
        revision_label: str,
        expected_v_intake: int,
        fragments: tuple[ExtractedArtifactFragment, ...],
    ) -> int: ...


__all__: tuple[str, ...] = (
    "DocumentExtractionWorkerPort",
    "ExtractedArtifactFragment",
    "IntakeDossierCommitPort",
    "VisionCadExtractionWorkerPort",
)

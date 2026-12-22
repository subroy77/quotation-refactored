"""Ring 3A Driven Ports for Subprocess Quarantine Jail & 300 DPI Rasterizer (`Q-S1P-13` / `Q-S1P-20`).

Pure Python 3.12 Typing Protocols and frozen DTOs (`0` SDK imports, `0` floats, `0` `Any`).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Protocol, runtime_checkable

from src.core.contexts.catalog_stewardship.ingestion.pdf_pathology_policy import PdfEnvelopeVerdict
from src.core.shared_kernel.pdf_visual_signals import PdfAnnotationWitness
from src.core.shared_kernel.spatial import NormalizedBBoxBps
from src.core.shared_kernel.text_normalization import TextNormalizationReceipt


class SandboxFailureKind(StrEnum):
    """Deterministic subprocess failure classification (`Q-S1P-13 § 4.1`)."""

    NONE = "NONE"
    PARSER_CRASH_SIGNAL = "PARSER_CRASH_SIGNAL"
    SECCOMP_SYSCALL_BLOCKED = "SECCOMP_SYSCALL_BLOCKED"
    RESOURCE_LIMIT_EXCEEDED = "RESOURCE_LIMIT_EXCEEDED"
    DECOMPRESSION_OR_ZIP_BOMB = "DECOMPRESSION_OR_ZIP_BOMB"
    ENCRYPTED_OR_CORRUPT_FILE = "ENCRYPTED_OR_CORRUPT_FILE"


@dataclass(frozen=True, slots=True)
class NativePdfTextSpanWitness:
    """Device-aligned native PDF text span (`rendering_mode != 3`) for Dual-Witness & annotation checks."""

    text: str
    bbox_bps: NormalizedBBoxBps
    font_name: str = ""
    render_mode: int = 0
    is_annotation: bool = False


@dataclass(frozen=True, slots=True)
class VectorGridHintsBps:
    """Sub-`3 ms` `2D` ruling spans & `100x100` non-text graphic occupancy runs."""

    horizontal_rules_y_bps: tuple[int, ...] = ()
    vertical_rules_x_bps: tuple[int, ...] = ()
    horizontal_rule_spans_bps: tuple[tuple[int, int, int], ...] = ()
    vertical_rule_spans_bps: tuple[tuple[int, int, int], ...] = ()
    cell_rects_bps: tuple[NormalizedBBoxBps, ...] = ()
    image_rects_bps: tuple[NormalizedBBoxBps, ...] = ()
    cad_drawing_rects_bps: tuple[NormalizedBBoxBps, ...] = ()
    banner_rects_bps: tuple[NormalizedBBoxBps, ...] = ()
    graphic_ink_runs: tuple[tuple[int, int, int, int], ...] = ()


@dataclass(frozen=True, slots=True)
class SandboxedRenderedPageUnit:
    """Single upright `300 DPI` rendered page emitted from the `N = 5` `seccomp` subprocess."""

    unit_index: int
    unit_sha256: str
    png_300dpi_bytes: bytes
    width_px: int
    height_px: int
    effective_dpi: int
    page_rotation_deg: int
    text_layer_corrupt: bool
    gibberish_ratio_bps: int
    triggered_signals: tuple[str, ...]
    has_invisible_tr3_ghost: bool
    shielded_native_text: str
    native_spans: tuple[NativePdfTextSpanWitness, ...] = ()
    vector_grid_hints: VectorGridHintsBps = VectorGridHintsBps()
    annotation_witnesses: tuple[PdfAnnotationWitness, ...] = ()
    raw_annotation_count: int = 0
    annotations_truncated: bool = False


@dataclass(frozen=True, slots=True)
class SandboxedPdfEnvelopeOutput:
    """Jailed envelope inspection + optional empty-Owner-DRM / passphrase unlock output."""

    ok: bool
    failure_kind: SandboxFailureKind
    exit_code: int
    diagnostic_code: str
    envelope: PdfEnvelopeVerdict | None
    unlocked_pdf_bytes: bytes | None = None
    seccomp_enforced: bool = False


@dataclass(frozen=True, slots=True)
class SandboxedPdfBatchRenderOutput:
    """Jailed `N <= 5` page rasterization + fontless raster-PDF bundle output."""

    ok: bool
    failure_kind: SandboxFailureKind
    exit_code: int
    diagnostic_code: str
    rendered_units: tuple[SandboxedRenderedPageUnit, ...] = ()
    fontless_raster_pdf_bytes: bytes | None = None
    seccomp_enforced: bool = False


class StructuredMediaKind(StrEnum):
    DOCX = "DOCX"
    XLSX = "XLSX"
    XLS_BIFF8 = "XLS_BIFF8"
    DOC_OLE2 = "DOC_OLE2"
    MSG_OLE2 = "MSG_OLE2"
    EML_RFC5322 = "EML_RFC5322"
    CSV_TEXT = "CSV_TEXT"
    DXF_CAD = "DXF_CAD"
    DWG_PROPRIETARY = "DWG_PROPRIETARY"
    RASTER_IMAGE = "RASTER_IMAGE"


class AirlockAdvisoryCode(StrEnum):
    NONE = "NONE"
    DWG_BINARY_MANUAL_CONVERSION_REQUIRED = "DWG_BINARY_MANUAL_CONVERSION_REQUIRED"
    LEGACY_XLS_RPN_FORMULA_OPAQUE = "LEGACY_XLS_RPN_FORMULA_OPAQUE"
    LEGACY_DOC_VISUAL_CONFIRMATION_ADVISORY = "LEGACY_DOC_VISUAL_CONFIRMATION_ADVISORY"
    ATTACHMENT_DEPTH_OR_COUNT_CAPPED = "ATTACHMENT_DEPTH_OR_COUNT_CAPPED"
    AIRLOCK_CONVERSION_REQUIRED = "AIRLOCK_CONVERSION_REQUIRED"
    MANUAL_ATTACHMENT_REVIEW = "MANUAL_ATTACHMENT_REVIEW"


@dataclass(frozen=True, slots=True)
class CarvedEmbeddedImageArtifact:
    source_stream_label: str
    media_type: str                      # "image/jpeg" | "image/png"
    content_sha256: str
    raw_bytes: bytes
    origin_sheet_or_page: str


@dataclass(frozen=True, slots=True)
class ExtractedEmailAttachmentRef:
    filename: str
    content_sha256: str
    byte_size: int
    attachment_depth: int                # <= MAX_ATTACHMENT_DEPTH (2)
    raw_bytes: bytes


@dataclass(frozen=True, slots=True)
class NormalizedDocumentFragment:
    fragment_index: int
    source_locator: str                  # sheet/cell, paragraph/table, DXF layer#handle, or page
    normalized_text: str
    bbox_bps: NormalizedBBoxBps | None
    confidence_bps: int                  # 0..10000 int (e.g., 10000 digital, 8500 AMBER RPN/.doc)
    receipt: TextNormalizationReceipt


@dataclass(frozen=True, slots=True)
class SandboxedStructuredDocumentOutput:
    ok: bool
    failure_kind: SandboxFailureKind
    exit_code: int
    diagnostic_code: str
    detected_media_kind: StructuredMediaKind
    advisories: tuple[AirlockAdvisoryCode, ...] = ()
    fragments: tuple[NormalizedDocumentFragment, ...] = ()
    carved_images: tuple[CarvedEmbeddedImageArtifact, ...] = ()
    email_attachments: tuple[ExtractedEmailAttachmentRef, ...] = ()
    opaque_sidecar_sheet_names: tuple[str, ...] = ()
    seccomp_enforced: bool = False


@runtime_checkable
class SandboxedMediaParserPort(Protocol):
    """Driven Port (`Q-S1P-13` / `Q-S1P-20` / `Q-DS-01`): Zero-Env `python -I` + `seccomp-BPF` Subprocess Bulkhead."""

    async def inspect_or_unlock_pdf_isolated(
        self,
        *,
        pdf_bytes: bytes,
        ephemeral_passphrase: str | None = None,
    ) -> SandboxedPdfEnvelopeOutput: ...

    async def render_pdf_units_isolated(
        self,
        *,
        pdf_bytes: bytes,
        unit_indices: tuple[int, ...],
        simulate_crash_signal: int | None = None,
        input_ro_path_hint: Path | None = None,
    ) -> SandboxedPdfBatchRenderOutput: ...

    async def parse_structured_document_isolated(
        self,
        *,
        raw_bytes: bytes,
        filename_hint: str,
        attachment_depth: int = 0,
    ) -> SandboxedStructuredDocumentOutput: ...


__all__: tuple[str, ...] = (
    "AirlockAdvisoryCode",
    "CarvedEmbeddedImageArtifact",
    "ExtractedEmailAttachmentRef",
    "NativePdfTextSpanWitness",
    "NormalizedDocumentFragment",
    "SandboxFailureKind",
    "SandboxedMediaParserPort",
    "SandboxedPdfBatchRenderOutput",
    "SandboxedPdfEnvelopeOutput",
    "SandboxedRenderedPageUnit",
    "SandboxedStructuredDocumentOutput",
    "StructuredMediaKind",
    "VectorGridHintsBps",
)

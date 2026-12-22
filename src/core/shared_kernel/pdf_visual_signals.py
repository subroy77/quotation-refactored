"""Ring 0 Shared Kernel Four-Modality PDF Annotations, Selection Marks & Visual Diff Contracts (`Q-DS-46`).

Pure Python stdlib frozen value objects and enums (`0` upward imports, `0` floats, `0` `Any`, `0` math).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Literal
from uuid import UUID

from src.core.shared_kernel.spatial import NormalizedBBoxBps


class PdfAnnotationModality(StrEnum):
    CAD_SHX_CALLOUT = "CAD_SHX_CALLOUT"
    BUYER_TEXT_REDLINE = "BUYER_TEXT_REDLINE"
    VENDOR_FORM_FILL = "VENDOR_FORM_FILL"
    BUYER_STRIKEOUT = "BUYER_STRIKEOUT"
    BUYER_HIGHLIGHT_OR_STAMP = "BUYER_HIGHLIGHT_OR_STAMP"


class SelectionMarkState(StrEnum):
    SELECTED = "SELECTED"
    UNSELECTED = "UNSELECTED"
    AMBIGUOUS_PUA_CROP = "AMBIGUOUS_PUA_CROP"


class ColorDiffRole(StrEnum):
    ADDED_OR_CHANGED_GREEN = "ADDED_OR_CHANGED_GREEN"
    HIGHLIGHTED_CONTEXT_YELLOW = "HIGHLIGHTED_CONTEXT_YELLOW"
    DELETED_OR_FLAGGED_RED = "DELETED_OR_FLAGGED_RED"
    OTHER_COLOR_CALLOUT = "OTHER_COLOR_CALLOUT"


@dataclass(frozen=True, slots=True)
class PdfAnnotationWitness:
    subtype: str
    contents_text: str
    author_name: str
    subject_label: str
    rgb_color_bps: tuple[int, int, int] | None
    quad_bboxes_bps: tuple[NormalizedBBoxBps, ...]
    malformed_geometry_reason: str | None = None


@dataclass(frozen=True, slots=True)
class ClassifiedPdfAnnotation:
    witness: PdfAnnotationWitness
    modality: PdfAnnotationModality
    authority_tier_code: str
    is_tenant_authored: bool
    struck_out_span_ids: tuple[str, ...]
    highlighted_span_ids: tuple[str, ...]
    matched_watermark_phrase: str | None = None


@dataclass(frozen=True, slots=True)
class SelectionMarkObservation:
    mark_id: str
    state: SelectionMarkState
    confidence_bps: int
    bbox_bps: NormalizedBBoxBps
    overlaps_pua_codepoints: tuple[int, ...]
    verified_by_vision: bool
    requires_engineer_amber_confirm: bool


@dataclass(frozen=True, slots=True)
class ColorDiffToken:
    text_token: str
    highlight_color_label: str
    diff_role: ColorDiffRole
    bbox_bps: NormalizedBBoxBps
    confidence_bps: int


@dataclass(frozen=True, slots=True)
class DemandVisionInspectionRequest:
    tenant_id: UUID
    artifact_id: str
    unit_index: int
    image_png_bytes: bytes
    inspection_kind: Literal["PUA_CHECKBOX_CROP", "BUYER_VISUAL_DIFF_OR_PHOTO"]
    crop_region_bps: NormalizedBBoxBps | None = None
    w3c_traceparent: str | None = None


@dataclass(frozen=True, slots=True)
class DemandVisionInspectionResult:
    provider_fingerprint: str
    rate_card_id: str  # "azure-openai:gpt-4.1:2025-04-14:v1"
    visible_text_tokens: tuple[str, ...]
    selection_mark_overrides: tuple[SelectionMarkObservation, ...]
    color_highlighted_deltas: tuple[ColorDiffToken, ...]
    nameplate_serial_or_model_codes: tuple[str, ...]
    hardware_mounting_cues: tuple[str, ...]
    overall_confidence_bps: int
    requires_engineer_amber_confirm: bool


__all__: tuple[str, ...] = (
    "ClassifiedPdfAnnotation",
    "ColorDiffRole",
    "ColorDiffToken",
    "DemandVisionInspectionRequest",
    "DemandVisionInspectionResult",
    "PdfAnnotationModality",
    "PdfAnnotationWitness",
    "SelectionMarkObservation",
    "SelectionMarkState",
)

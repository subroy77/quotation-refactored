"""Ring 2 Catalog Stewardship Spatial & Semantic Anchor Contracts (`ingestion/spatial_anchors.py`).

Re-uses Ring-0 `NormalizedBBoxBps` and basis-point projections from `src.core.shared_kernel.spatial`
so spatial coordinates never couple `intake_triage` and `catalog_stewardship` (`0` floats).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from src.core.shared_kernel.spatial import (
    BPS_MAX,
    BPS_MIN,
    DEFAULT_ROI_PADDING_BPS,
    HALF_BPS_DIVISOR,
    CalloutMarkerPosition,
    NormalizedBBoxBps,
    clamp_bps,
    project_canvas_pointer_to_upright_bps,
    project_roi_local_to_page_bps,
)

MAX_INLINE_COORD_PAYLOAD_BYTES: int = 4_096
MAX_STRUCTURAL_DIGEST_BYTES: int = 16_384


class PdfAnchorKind(StrEnum):
    """Canonical `supply_coordinate_anchors.anchor_kind` values (`migrations/005`)."""

    PDF_ORDERING_BOX = "PDF_ORDERING_BOX"
    PDF_SPEC_TABLE = "PDF_SPEC_TABLE"
    PDF_FIGURE_CALLOUT = "PDF_FIGURE_CALLOUT"
    PDF_PROSE_BLOCK = "PDF_PROSE_BLOCK"


class TableArchetypeHint(StrEnum):
    """Primary structural table archetype stored inside `coord_payload` (`0` SQL DDL edits)."""

    VARIANT_ORDERING_GRID = "VARIANT_ORDERING_GRID"
    DISCRETE_SKU_MATRIX = "DISCRETE_SKU_MATRIX"
    PARAMETRIC_SPEC_MATRIX = "PARAMETRIC_SPEC_MATRIX"
    DIMENSIONAL_SCHEDULE = "DIMENSIONAL_SCHEDULE"
    PAD_MOUNTING_SCHEDULE = "PAD_MOUNTING_SCHEDULE"


class TableFacetTag(StrEnum):
    """Non-exclusive structural facets preserving hybrid brochure table capabilities."""

    HAS_OPTION_CODES = "HAS_OPTION_CODES"
    HAS_DISCRETE_SKUS = "HAS_DISCRETE_SKUS"
    HAS_INLINE_PT_CONSTRAINTS = "HAS_INLINE_PT_CONSTRAINTS"
    HAS_DIMENSIONAL_MM = "HAS_DIMENSIONAL_MM"
    HAS_PRESSURE_TEMP_RATINGS = "HAS_PRESSURE_TEMP_RATINGS"
    BORDERLESS_KEY_VALUE = "BORDERLESS_KEY_VALUE"


@dataclass(frozen=True, slots=True)
class SubWordAmberHaloSpan:
    """Tenant-agnostic sub-word optical/homoglyph/dropout uncertainty highlight."""

    token_text: str
    native_witness_token: str | None
    reason_code: str
    bbox_bps: NormalizedBBoxBps
    word_conf_bps: int


@dataclass(frozen=True, slots=True)
class TokenCalloutRef:
    """Token-scoped footnote/asterisk callout attachment."""

    host_span: str
    clean_token: str
    marker: str
    position: CalloutMarkerPosition
    bbox_bps: NormalizedBBoxBps | None = None


@dataclass(frozen=True, slots=True)
class PdfSpatialAnchorRecord:
    """Normalized semantic-block coordinate anchor persisted to PG16 (`<= 4 KB` inline) + `.anchors.json.zst`."""

    anchor_id: str
    block_lexorank: str
    anchor_kind: PdfAnchorKind
    bbox_bps: NormalizedBBoxBps
    optical_conf_bps: int
    content_angle_cdeg: int
    span_angle_cdeg: int
    markdown_preview: str
    glyph_premise_sha256: str
    row_count: int = 0
    col_count: int = 0
    has_merged_spans: bool = False
    primary_archetype: TableArchetypeHint | None = None
    table_facets: tuple[TableFacetTag, ...] = ()
    table_label: str | None = None
    continuation_candidate: bool = False
    is_engineering_footnote: bool = False
    is_shared_legend: bool = False
    footnote_markers: tuple[str, ...] = ()
    unresolved_callout_markers: tuple[str, ...] = ()
    cross_ref_hints: tuple[str, ...] = ()
    watermark_flags: tuple[str, ...] = ()
    dual_witness_conflicts: tuple[str, ...] = ()
    amber_halo_spans: tuple[SubWordAmberHaloSpan, ...] = ()
    callout_refs: tuple[TokenCalloutRef, ...] = ()
    html_table_preview: str | None = None
    is_visual_figure: bool = False
    heading_level: int = 0
    unit_index: int = 1
    cells: tuple[dict[str, object], ...] = ()
    borderless_kv_rows: tuple[tuple[str, str], ...] = ()


@dataclass(frozen=True, slots=True)
class PageExtractionCacheSummary:
    """Summary of one cached `unit_sha256` page inside `supply_page_extraction_cache`."""

    unit_index: int
    unit_sha256: str
    engine_fingerprint: str
    normalizer_version: int
    extractor_version: str
    png_blob_uri: str
    raw_engine_blob_uri: str
    anchors_blob_uri: str
    width_px: int
    height_px: int
    effective_dpi: int
    content_angle_cdeg: int
    text_layer_corrupt: bool
    gibberish_ratio_bps: int
    triggered_signals: tuple[str, ...]
    optical_conf_bps: int
    anchor_count: int
    cache_disposition: str
    status_watermarks: tuple[str, ...] = ()
    normalizer_algo_rev: int = 1
    word_coverage_bps: int = 10_000

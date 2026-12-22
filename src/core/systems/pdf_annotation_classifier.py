"""Ring 1 Stateless Four-Modality PDF Annotation Classifier & Integer Overlap Engine (`Q-DS-46`).

Pure Python stdlib + `shared_kernel` classifier (`0` SDKs, `0` floats, `0` `math`, `0` upward
imports, `0` hardcoded tenant/author/watermark literals).
Classifies jailed `PdfAnnotationWitness` records into CAD SHX callouts, buyer text redlines,
vendor form fills, buyer strikeouts, and buyer highlights/stamps strictly via declarative
`OpticalMetrologyPolicyProfile` rules and pure-integer per-quad token containment.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
import re

from src.core.shared_kernel.optical_metrology_policy import OpticalMetrologyPolicyProfile
from src.core.shared_kernel.pdf_visual_signals import (
    ClassifiedPdfAnnotation,
    PdfAnnotationModality,
    PdfAnnotationWitness,
)
from src.core.shared_kernel.spatial import BPS_MAX, BPS_MIN, NormalizedBBoxBps

AUTHORITY_TIER_BUYER_REDLINE: str = "T1_BUYER_RFI_OR_ADDENDUM"
AUTHORITY_TIER_PROJECT_SPEC_OR_VENDOR_FORM: str = "T3A_PROJECT_SPEC_BOQ_GAD"

_LINK_SUBTYPES: frozenset[str] = frozenset({"/LINK", "LINK"})
_TEXT_REDLINE_SUBTYPES: frozenset[str] = frozenset(
    {"/FREETEXT", "FREETEXT", "/TEXT", "TEXT", "/POPUP", "POPUP"}
)
_STRIKEOUT_SUBTYPES: frozenset[str] = frozenset({"/STRIKEOUT", "STRIKEOUT"})
_SQUARE_SUBTYPES: frozenset[str] = frozenset({"/SQUARE", "SQUARE"})
_HIGHLIGHT_OVERLAP_SUBTYPES: frozenset[str] = frozenset(
    {"/HIGHLIGHT", "HIGHLIGHT", "/UNDERLINE", "UNDERLINE", "/SQUIGGLY", "SQUIGGLY"}
)
_STAMP_SUBTYPES: frozenset[str] = frozenset({"/STAMP", "STAMP"})
_HIGHLIGHT_OR_STAMP_SUBTYPES: frozenset[str] = frozenset(
    {
        "/HIGHLIGHT",
        "HIGHLIGHT",
        "/STAMP",
        "STAMP",
        "/INK",
        "INK",
        "/LINE",
        "LINE",
        "/UNDERLINE",
        "UNDERLINE",
        "/SQUIGGLY",
        "SQUIGGLY",
    }
)


@dataclass(frozen=True, slots=True)
class PageTextSpanBBox:
    """Immutable page-space text span paired with its upright basis-point bounding box."""

    span_id: str
    text: str
    bbox_bps: NormalizedBBoxBps

    def __post_init__(self) -> None:
        if not isinstance(self.span_id, str) or not self.span_id.strip():
            raise ValueError("PAGE_TEXT_SPAN_ID_REQUIRED")
        if not isinstance(self.bbox_bps, NormalizedBBoxBps):
            raise ValueError("PAGE_TEXT_SPAN_BBOX_REQUIRED")


def compute_min_area_overlap_bps(
    box_a: NormalizedBBoxBps,
    box_b: NormalizedBBoxBps,
) -> int:
    """Compute pure-integer containment ratio `(inter_area * 10000) // max(1, min(a, b))` in `[0, 10000]`."""
    ix0 = max(box_a.x0_bps, box_b.x0_bps)
    iy0 = max(box_a.y0_bps, box_b.y0_bps)
    ix1 = min(box_a.x1_bps, box_b.x1_bps)
    iy1 = min(box_a.y1_bps, box_b.y1_bps)
    if ix1 <= ix0 or iy1 <= iy0:
        return BPS_MIN
    inter_area = (ix1 - ix0) * (iy1 - iy0)
    min_area = min(box_a.area_bps, box_b.area_bps)
    denom = min_area if min_area > 0 else 1
    ratio_bps = (inter_area * BPS_MAX) // denom
    if ratio_bps > BPS_MAX:
        return BPS_MAX
    if ratio_bps < BPS_MIN:
        return BPS_MIN
    return ratio_bps


def _matches_tenant_author(
    author_name: str,
    tenant_author_patterns: tuple[str, ...],
) -> bool:
    clean_author = (author_name or "").strip()
    if not clean_author or not tenant_author_patterns:
        return False
    author_lower = clean_author.lower()
    for raw_pattern in tenant_author_patterns:
        pat = (raw_pattern or "").strip()
        if not pat:
            continue
        try:
            if re.search(pat, clean_author, re.IGNORECASE | re.ASCII):
                return True
        except re.error:
            if pat.lower() in author_lower:
                return True
    return False


def _matches_cad_shx_metadata(
    subject_label: str,
    author_name: str,
    cad_shx_subject_tokens: tuple[str, ...],
) -> bool:
    haystack_subj = (subject_label or "").strip().upper()
    haystack_author = (author_name or "").strip().upper()
    if not haystack_subj and not haystack_author:
        return False
    for raw_token in cad_shx_subject_tokens:
        tok = (raw_token or "").strip().upper()
        if tok and (tok in haystack_subj or tok in haystack_author):
            return True
    return False


def _match_status_watermark_phrase(
    contents_text: str,
    subject_label: str,
    status_watermark_phrases: tuple[str, ...],
) -> str | None:
    combined = f"{contents_text or ''} {subject_label or ''}".strip().upper()
    if not combined:
        return None
    for phrase in status_watermark_phrases:
        clean_phrase = (phrase or "").strip()
        if clean_phrase and clean_phrase.upper() in combined:
            return clean_phrase
    return None


def _collect_overlapping_span_ids(
    witness: PdfAnnotationWitness,
    page_text_spans: Sequence[PageTextSpanBBox],
    overlap_threshold_bps: int,
) -> tuple[str, ...]:
    if witness.malformed_geometry_reason is not None or not witness.quad_bboxes_bps:
        return ()
    if not page_text_spans:
        return ()
    matched: list[str] = []
    seen: set[str] = set()
    for span in page_text_spans:
        if span.span_id in seen:
            continue
        for quad in witness.quad_bboxes_bps:
            if compute_min_area_overlap_bps(quad, span.bbox_bps) >= overlap_threshold_bps:
                matched.append(span.span_id)
                seen.add(span.span_id)
                break
    return tuple(matched)


def classify_pdf_annotation(
    witness: PdfAnnotationWitness,
    *,
    page_text_spans: Sequence[PageTextSpanBBox],
    policy: OpticalMetrologyPolicyProfile,
    is_drawing_page: bool = False,
) -> ClassifiedPdfAnnotation:
    """Classify one PDF annotation witness using declarative policy tokens and per-quad geometry."""
    norm_subtype = (witness.subtype or "").strip().upper()
    contents_clean = (witness.contents_text or "").strip()

    is_tenant_authored = _matches_tenant_author(
        witness.author_name,
        policy.tenant_author_patterns,
    )
    is_cad_shx = _matches_cad_shx_metadata(
        witness.subject_label,
        witness.author_name,
        policy.signal5_cad_shx_subject_tokens,
    )

    if is_cad_shx or (norm_subtype in _SQUARE_SUBTYPES and is_drawing_page and bool(contents_clean)):
        return ClassifiedPdfAnnotation(
            witness=witness,
            modality=PdfAnnotationModality.CAD_SHX_CALLOUT,
            authority_tier_code=AUTHORITY_TIER_PROJECT_SPEC_OR_VENDOR_FORM,
            is_tenant_authored=is_tenant_authored,
            struck_out_span_ids=(),
            highlighted_span_ids=(),
            matched_watermark_phrase=None,
        )

    if norm_subtype in _STRIKEOUT_SUBTYPES:
        struck_ids = _collect_overlapping_span_ids(
            witness,
            page_text_spans,
            policy.signal5_strikeout_overlap_bps,
        )
        tier = (
            AUTHORITY_TIER_PROJECT_SPEC_OR_VENDOR_FORM
            if is_tenant_authored
            else AUTHORITY_TIER_BUYER_REDLINE
        )
        return ClassifiedPdfAnnotation(
            witness=witness,
            modality=PdfAnnotationModality.BUYER_STRIKEOUT,
            authority_tier_code=tier,
            is_tenant_authored=is_tenant_authored,
            struck_out_span_ids=struck_ids,
            highlighted_span_ids=(),
            matched_watermark_phrase=None,
        )

    if norm_subtype in _TEXT_REDLINE_SUBTYPES:
        if is_tenant_authored:
            return ClassifiedPdfAnnotation(
                witness=witness,
                modality=PdfAnnotationModality.VENDOR_FORM_FILL,
                authority_tier_code=AUTHORITY_TIER_PROJECT_SPEC_OR_VENDOR_FORM,
                is_tenant_authored=True,
                struck_out_span_ids=(),
                highlighted_span_ids=(),
                matched_watermark_phrase=None,
            )
        return ClassifiedPdfAnnotation(
            witness=witness,
            modality=PdfAnnotationModality.BUYER_TEXT_REDLINE,
            authority_tier_code=AUTHORITY_TIER_BUYER_REDLINE,
            is_tenant_authored=False,
            struck_out_span_ids=(),
            highlighted_span_ids=(),
            matched_watermark_phrase=None,
        )

    if norm_subtype in _HIGHLIGHT_OR_STAMP_SUBTYPES:
        highlighted_ids = (
            _collect_overlapping_span_ids(
                witness,
                page_text_spans,
                policy.signal5_strikeout_overlap_bps,
            )
            if norm_subtype in _HIGHLIGHT_OVERLAP_SUBTYPES
            else ()
        )
        watermark = (
            _match_status_watermark_phrase(
                witness.contents_text,
                witness.subject_label,
                policy.status_watermark_phrases,
            )
            if norm_subtype in _STAMP_SUBTYPES or bool(contents_clean)
            else None
        )
        tier = (
            AUTHORITY_TIER_PROJECT_SPEC_OR_VENDOR_FORM
            if is_tenant_authored
            else AUTHORITY_TIER_BUYER_REDLINE
        )
        return ClassifiedPdfAnnotation(
            witness=witness,
            modality=PdfAnnotationModality.BUYER_HIGHLIGHT_OR_STAMP,
            authority_tier_code=tier,
            is_tenant_authored=is_tenant_authored,
            struck_out_span_ids=(),
            highlighted_span_ids=highlighted_ids,
            matched_watermark_phrase=watermark,
        )

    if is_tenant_authored:
        return ClassifiedPdfAnnotation(
            witness=witness,
            modality=PdfAnnotationModality.VENDOR_FORM_FILL,
            authority_tier_code=AUTHORITY_TIER_PROJECT_SPEC_OR_VENDOR_FORM,
            is_tenant_authored=True,
            struck_out_span_ids=(),
            highlighted_span_ids=(),
            matched_watermark_phrase=None,
        )

    if contents_clean:
        return ClassifiedPdfAnnotation(
            witness=witness,
            modality=PdfAnnotationModality.BUYER_TEXT_REDLINE,
            authority_tier_code=AUTHORITY_TIER_BUYER_REDLINE,
            is_tenant_authored=False,
            struck_out_span_ids=(),
            highlighted_span_ids=(),
            matched_watermark_phrase=None,
        )

    return ClassifiedPdfAnnotation(
        witness=witness,
        modality=PdfAnnotationModality.BUYER_HIGHLIGHT_OR_STAMP,
        authority_tier_code=AUTHORITY_TIER_BUYER_REDLINE,
        is_tenant_authored=False,
        struck_out_span_ids=(),
        highlighted_span_ids=(),
        matched_watermark_phrase=_match_status_watermark_phrase(
            witness.contents_text,
            witness.subject_label,
            policy.status_watermark_phrases,
        ),
    )


def classify_page_annotations(
    witnesses: Sequence[PdfAnnotationWitness],
    *,
    page_text_spans: Sequence[PageTextSpanBBox],
    policy: OpticalMetrologyPolicyProfile,
    is_drawing_page: bool = False,
) -> tuple[ClassifiedPdfAnnotation, ...]:
    """Filter out /Link annotations, enforce per-page policy cap, and classify all remaining items."""
    cap = max(0, policy.signal5_max_annotations_per_page)
    results: list[ClassifiedPdfAnnotation] = []
    for witness in witnesses:
        if len(results) >= cap:
            break
        if (witness.subtype or "").strip().upper() in _LINK_SUBTYPES:
            continue
        results.append(
            classify_pdf_annotation(
                witness,
                page_text_spans=page_text_spans,
                policy=policy,
                is_drawing_page=is_drawing_page,
            )
        )
    return tuple(results)


__all__: tuple[str, ...] = (
    "AUTHORITY_TIER_BUYER_REDLINE",
    "AUTHORITY_TIER_PROJECT_SPEC_OR_VENDOR_FORM",
    "PageTextSpanBBox",
    "classify_page_annotations",
    "classify_pdf_annotation",
    "compute_min_area_overlap_bps",
)

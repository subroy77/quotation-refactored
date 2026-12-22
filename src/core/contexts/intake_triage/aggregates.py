"""Ring 2 Bounded Context: Enquiry Intake & Triage (`src/core/contexts/intake_triage/aggregates.py` — `Q-DS-03`).

Single writer of `v_intake` in `CompositeVersionVector` (`INV-2.4`).
Zero cross-context sibling imports, zero floats, zero Any, zero coordinate warts.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from typing import Literal
from uuid import UUID

from src.core.shared_kernel.primitives import (
    EvalSplitPartition,
    OpticalConfidenceBand,
)
from src.core.shared_kernel.spatial import NormalizedBBoxBps
from src.core.systems.quote_state_projections import IntakeStateProjection


class AirlockDisposition(StrEnum):
    """Deterministic Two-Stage Intake Airlock dispositions (`9` canonical members + `3` Wave-1 value-aliases; `len == 9`)."""

    ADMIT_TECHNICAL_EVIDENCE = "ADMIT_TECHNICAL_EVIDENCE"
    CHIRAL_TURNAROUND_SCHEDULE = "CHIRAL_TURNAROUND_SCHEDULE"
    ADMIT_BUYER_ANNOTATED_REVISION = "ADMIT_BUYER_ANNOTATED_REVISION"
    ADMIT_SUBVENDOR_TECHNICAL_OFFER = "ADMIT_SUBVENDOR_TECHNICAL_OFFER"
    QUARANTINE_INTERNAL_COSTING = "QUARANTINE_INTERNAL_COSTING"
    QUARANTINE_CURRENT_QUOTE_OUTPUT = "QUARANTINE_CURRENT_QUOTE_OUTPUT"
    QUARANTINE_CROSS_CASE_MISFILE = "QUARANTINE_CROSS_CASE_MISFILE"
    QUARANTINE_OS_NOISE = "QUARANTINE_OS_NOISE"
    REJECT_UNSAFE_OR_UNSUPPORTED = "REJECT_UNSAFE_OR_UNSUPPORTED"

    # Wave-1 `StrEnum` value-aliases (`LEASE-QDS03-AIRLOCK-VALUE-ALIASES`, `expires_at_epoch="epoch_0015"`)
    ADMIT_BUYER_EVIDENCE = "ADMIT_TECHNICAL_EVIDENCE"
    QUARANTINE_COMMERCIAL_V1 = "QUARANTINE_INTERNAL_COSTING"
    SEAL_GROUND_TRUTH_OFFER = "QUARANTINE_CURRENT_QUOTE_OUTPUT"


class PacketArtifactRole(StrEnum):
    """Packet taxonomy mapping to `T2..T4` authority strata."""

    CLARIFICATION_CORRIGENDUM = "CLARIFICATION_CORRIGENDUM"
    REVISION_ADDENDUM = "REVISION_ADDENDUM"
    TECHNICAL_SPEC_OR_BOQ = "TECHNICAL_SPEC_OR_BOQ"
    BUYER_TECHNICAL_DATASHEET = "BUYER_TECHNICAL_DATASHEET"
    ENGINEERING_DRAWING_CAD = "ENGINEERING_DRAWING_CAD"
    SITE_OR_NAMEPLATE_PHOTO = "SITE_OR_NAMEPLATE_PHOTO"
    REFERENCE_PRIOR_PO_OR_COMPETITOR = "REFERENCE_PRIOR_PO_OR_COMPETITOR"
    BUYER_GTC_TENDER_TERMS = "BUYER_GTC_TENDER_TERMS"
    COVER_CORRESPONDENCE = "COVER_CORRESPONDENCE"


class PostOcrVerificationState(StrEnum):
    """Stage-0B post-OCR title-block verification state (`Q-DS-03`)."""

    NOT_REQUIRED = "NOT_REQUIRED"
    PENDING_POST_OCR_VERIFICATION = "PENDING_POST_OCR_VERIFICATION"
    VERIFIED_ADMITTED = "VERIFIED_ADMITTED"
    VERIFIED_QUARANTINED = "VERIFIED_QUARANTINED"


@dataclass(frozen=True, slots=True)
class SourceSpanAnchor:
    """Spatial `[page, x, y, w, h]` provenance span with exact `Decimal` / `NormalizedBBoxBps` coordinates."""

    span_id: str
    artifact_id: str
    doc_sha256: str
    page_number: int
    bbox_norm: tuple[Decimal, Decimal, Decimal, Decimal]
    verbatim_quote: str
    c_cell_cal: Decimal
    c_page_cal: Decimal
    optical_band: OpticalConfidenceBand
    span_kind: str = "TABLE_CELL"
    authority_stratum: str = "T3"
    superseded_by_span_id: str | None = None
    bbox_bps: NormalizedBBoxBps | None = None

    def __post_init__(self) -> None:
        coerced_bbox = tuple(
            x if isinstance(x, Decimal) else Decimal(str(x))
            for x in self.bbox_norm
        )
        if len(coerced_bbox) != 4:
            raise ValueError(f"SourceSpanAnchor.bbox_norm requires 4 coordinates, got {len(coerced_bbox)}.")
        object.__setattr__(self, "bbox_norm", coerced_bbox)
        if not isinstance(self.c_cell_cal, Decimal):
            object.__setattr__(self, "c_cell_cal", Decimal(str(self.c_cell_cal)))
        if not isinstance(self.c_page_cal, Decimal):
            object.__setattr__(self, "c_page_cal", Decimal(str(self.c_page_cal)))


@dataclass(frozen=True, slots=True)
class PacketArtifactClassification:
    """Classified file inside an EnquiryCaseWorkspace."""

    artifact_id: str
    original_filename: str
    doc_sha256: str
    claim_check_blob_uri: str
    disposition: AirlockDisposition
    artifact_role: PacketArtifactRole | None
    authority_stratum: str | None
    effective_timestamp_utc: datetime
    post_ocr_state: PostOcrVerificationState = PostOcrVerificationState.NOT_REQUIRED


@dataclass(frozen=True, slots=True)
class EnquiryIntakeAggregate(IntakeStateProjection):
    """Enquiry Intake & Triage Aggregate Root — Single writer of `v_intake`."""

    canonical_case_id: str
    tenant_id: str
    pinned_cartridge_sha256: str
    eval_partition: EvalSplitPartition
    active_revision_label: str
    v_intake: int
    admitted_artifacts: tuple[PacketArtifactClassification, ...]
    quarantined_artifacts: tuple[PacketArtifactClassification, ...]
    active_spans: tuple[SourceSpanAnchor, ...]
    buyer_name: str = ""
    enquiry_reference: str = ""
    enquiry_date_str: str = ""
    security_quarantine_notes: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class AirlockPolicyConfig:
    """Declarative cartridge-hydrated Two-Stage Gate-0 airlock policy (`Q-DS-03`)."""

    case_id_stem_regex: str
    case_id_fallback_regex: str
    revision_token_regex: str
    tenant_legal_name_patterns: tuple[str, ...]
    tenant_offer_prefix_patterns: tuple[str, ...]
    offer_xml_markers: tuple[str, ...]
    internal_erp_screenshot_markers: tuple[str, ...]
    internal_costing_filename_tokens: tuple[str, ...]
    commercial_inspection_trigger_regex: str
    commercial_column_header_regex: str
    technical_column_header_regex: str
    min_technical_columns_for_chiral: int
    title_block_qtn_regex: str
    title_block_po_wo_regex: str
    min_title_block_ocr_conf_bps: int
    os_noise_prefixes: tuple[str, ...]
    os_noise_filenames: tuple[str, ...]
    os_noise_extensions: tuple[str, ...]
    ariba_gt_filename_substrings: tuple[str, ...]
    docx_gt_filename_regex: str
    pdf_gt_filename_regex: str


@dataclass(frozen=True, slots=True)
class MaskedColumnFingerprint:
    """Verbatim Tier-1 structural silhouette (`0` raw prices, `0` float, `0` Tier-2 in `v1`)."""

    column_id: str
    column_coord: str
    header_text: str
    left_neighbor_header: str | None
    right_neighbor_header: str | None
    excel_number_format: str
    non_null_row_count: int
    magnitude_band: str
    zero_or_fifty_paise_ratio_bps: int
    masked_shape_samples: tuple[str, ...]
    tainted_formula_count: int
    break_glass_available: Literal[False] = False


@dataclass(frozen=True, slots=True)
class ChiralRedactionReceipt:
    """Cryptographic receipt proving chiral price-column redaction before Demand ingestion."""

    source_sha256: str
    redacted_projection_sha256: str
    redacted_projection_blob_uri: str
    source_format: Literal["XLSX", "BIFF8_XLS", "CSV"]
    redacted_column_count: int
    preserved_hidden_sheet_names: tuple[str, ...]
    fingerprints: tuple[MaskedColumnFingerprint, ...]


@dataclass(frozen=True, slots=True)
class PreOcrArtifactClassification:
    """Stage-0A pre-OCR intake classification emitted before any paid optical/LLM step."""

    tenant_id: UUID
    quote_case_uuid: UUID
    artifact_id: str
    original_filename: str
    normalized_relative_path: str
    doc_sha256: str
    quarantine_blob_uri: str
    raw_sanitized_blob_uri: str | None
    redacted_projection_blob_uri: str | None
    disposition: AirlockDisposition
    post_ocr_state: PostOcrVerificationState
    non_link_annots_count: int
    chiral_receipt: ChiralRedactionReceipt | None
    diagnostic_code: str


@dataclass(frozen=True, slots=True)
class PostOcrTitleBlockVerdict:
    """Stage-0B post-OCR title-block adjudication verdict for scanned GA/DRG artifacts."""

    artifact_id: str
    doc_sha256: str
    final_disposition: AirlockDisposition
    post_ocr_state: PostOcrVerificationState
    detected_qtn_ref: str | None
    detected_po_or_wo_ref: str | None
    foreign_case_ref: str | None
    title_block_ocr_conf_bps: int
    diagnostic_code: str


__all__ = [
    "AirlockDisposition",
    "AirlockPolicyConfig",
    "ChiralRedactionReceipt",
    "EnquiryIntakeAggregate",
    "MaskedColumnFingerprint",
    "PacketArtifactClassification",
    "PacketArtifactRole",
    "PostOcrTitleBlockVerdict",
    "PostOcrVerificationState",
    "PreOcrArtifactClassification",
    "SourceSpanAnchor",
]

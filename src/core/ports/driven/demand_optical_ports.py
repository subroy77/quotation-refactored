"""Ring 3A Driven Port Contracts for Demand Optical Triage & Raster-Cap Overflow Approvals (`Q-DS-02`).

Pure Python 3.12 StrEnums and frozen DTOs (`0` external SDKs, `0` floats, `0` `Any`, `0` mutable fields).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from uuid import UUID

from src.core.shared_kernel.pdf_pathology import OpticalSignalKind


class BboxPrecisionKind(StrEnum):
    POLY8_BPS = "POLY8_BPS"
    BBOX4_BPS = "BBOX4_BPS"
    PAGE_ANCHOR_ONLY = "PAGE_ANCHOR_ONLY"


class OpticalRoutingDisposition(StrEnum):
    NATIVE_DIGITAL_ZERO_COST = "NATIVE_DIGITAL_ZERO_COST"
    ALWAYS_OPTICAL_TECH_DOC = "ALWAYS_OPTICAL_TECH_DOC"
    FLAGGED_GTC_OPTICAL_PROMOTED = "FLAGGED_GTC_OPTICAL_PROMOTED"
    DEFERRED_RASTER_CAP_OVERFLOW = "DEFERRED_RASTER_CAP_OVERFLOW"


@dataclass(frozen=True, slots=True)
class PageOpticalTriageDecision:
    artifact_id: str
    unit_index: int
    authority_tier: str
    disposition: OpticalRoutingDisposition
    triggered_signals: tuple[OpticalSignalKind, ...]
    priority_rank: int
    is_cache_hit: bool


@dataclass(frozen=True, slots=True)
class RasterCapOverflowAssistCard:
    quote_case_uuid: UUID
    artifact_id: str
    auto_cap_pages: int
    uncached_flagged_count: int
    overflow_page_indices: tuple[int, ...]
    estimated_micro_inr: int
    formatted_estimated_inr: str
    rate_card_id: str  # "azure-di:prebuilt-layout:2024-11-30:v1"


@dataclass(frozen=True, slots=True)
class RasterOverflowApprovalGrant:
    quote_case_uuid: UUID
    tenant_id: UUID
    approved_by_oid: UUID  # Derived strictly from inbound AuthenticatedPrincipal
    approved_role: str     # "QUOTATION_ENGINEER" | "FINOPS_ADMIN"
    approved_page_indices: tuple[int, ...]
    estimated_micro_inr: int


__all__: tuple[str, ...] = (
    "BboxPrecisionKind",
    "OpticalRoutingDisposition",
    "PageOpticalTriageDecision",
    "RasterCapOverflowAssistCard",
    "RasterOverflowApprovalGrant",
)

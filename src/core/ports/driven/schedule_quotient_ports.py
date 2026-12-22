"""Ring 3A Driven Ports for Cross-Enquiry Lineage Queries & Schedule Structure Extraction (`Q-DS-08`, `D-05`).

Pure Python 3.12 Protocols (`0` external SDKs, `0` floats, `0` `Any`, `0` mutable fields).
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable
from uuid import UUID

from src.core.contexts.intake_triage.aggregates import (
    AirlockDisposition,
    PostOcrVerificationState,
)
from src.core.shared_kernel.primitives import TenantId
from src.core.shared_kernel.schedule_quotient_models import (
    CrossEnquiryLineageRef,
    NormalizedRequirementLine,
    VerbalSalesAssertionReceipt,
)


@runtime_checkable
class CrossEnquiryLineageQueryPort(Protocol):
    """Read-only tenant & partner NDA-fenced cross-enquiry lineage lookup port (Q-DS-08, GAP-07)."""

    async def resolve_prior_enquiry_snapshot_async(
        self,
        *,
        tenant_id: TenantId,
        partner_profile_id: UUID | None,
        prior_enquiry_ref: str,
        prior_revision_tag: str | None,
    ) -> CrossEnquiryLineageRef | None: ...


@runtime_checkable
class ScheduleStructureExtractorPort(Protocol):
    """Post-Gate-0 Wall-1-fenced extractor producing uncapped LexoRank lines & lineage refs (Q-DS-08, GAP-07)."""

    async def extract_schedule_structures_async(
        self,
        *,
        tenant_id: TenantId,
        quote_case_uuid: UUID,
        revision_label: str,
        airlock_disposition: AirlockDisposition,
        post_ocr_state: PostOcrVerificationState,
        sanitized_blob_uri: str,
        pinned_epoch_sha256: str,
    ) -> tuple[
        tuple[NormalizedRequirementLine, ...],
        tuple[CrossEnquiryLineageRef, ...],
        tuple[VerbalSalesAssertionReceipt, ...],
    ]: ...


__all__: tuple[str, ...] = (
    "CrossEnquiryLineageQueryPort",
    "ScheduleStructureExtractorPort",
)

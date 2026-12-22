"""Ring 3A Driven Ports for Proposal Byte Projection, 038 Issuance Persistence & Portal Turnaround Writing (`Q-DS-20`, `Q-DS-21`).

Pure Python 3.12 Protocols, exceptions, and frozen DTOs (`0` external SDKs, `0` floats, `0` `Any`, `0` mutable fields).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, runtime_checkable
from uuid import UUID

from src.core.contexts.intake_triage.aggregates import (
    AirlockDisposition,
    PostOcrVerificationState,
)
from src.core.ports.driven.demand_projection_dtos import OfferExportsPackPayload
from src.core.shared_kernel.proposal_release_contracts import (
    BilateralDeviationEntry,
    PortalTurnaroundFormatKind,
    PreIssuanceReleaseGateReport,
    ProposalEnvelopeMode,
    RenderedProposalBytesBundle,
    ResolvedChannelStationeryBinding,
    SoRKycProfile,
    TaxRegimeDetermination,
    TurnaroundCellWriteSpec,
    TurnaroundFillReceipt,
    WarrantyClauseSelection,
)


@dataclass(frozen=True, slots=True)
class ProposalProjectionInput:
    """Complete immutable input to the synchronous in-memory proposal byte projector."""

    tenant_id: UUID
    quote_case_uuid: UUID
    snapshot_id: UUID
    quote_reference_no: str
    revision_label: str
    form_number: str
    envelope_mode: ProposalEnvelopeMode
    channel_binding: ResolvedChannelStationeryBinding
    kyc_profile: SoRKycProfile
    warranty_selections: tuple[WarrantyClauseSelection, ...]
    tax_regime: TaxRegimeDetermination
    deviations: tuple[BilateralDeviationEntry, ...]
    suppress_local_agent_footer: bool
    snapshot_payload_json: str


@dataclass(frozen=True, slots=True)
class PersistedProposalRenderRecord:
    """Persisted demand_rendered_proposals row referencing demand-issued-worm-offers."""

    render_id: UUID
    tenant_id: UUID
    quote_case_uuid: UUID
    snapshot_id: UUID
    revision_label: str
    quote_reference_no: str
    envelope_mode: ProposalEnvelopeMode
    channel_binding_code: str
    template_pack_sha256: str
    render_status: str
    docx_worm_blob_uri: str | None
    docx_sha256: str | None
    pdf_worm_blob_uri: str | None
    pdf_sha256: str | None
    xlsx_worm_blob_uri: str | None
    xlsx_sha256: str | None
    qap_annexure_worm_uri: str | None
    regret_schedule_worm_uri: str | None
    check_c8_verified: bool
    wall1_zero_price_verified: bool
    release_gate_report_sha256: str
    worm_retain_until_utc: str | None
    idempotency_key: str


@runtime_checkable
class ProposalBundleProjectorPort(Protocol):
    """Pure synchronous in-memory byte projector (0 local disk writes, 0 asyncio.run)."""

    def project_technical_proposal_bundle(
        self,
        projection_input: ProposalProjectionInput,
    ) -> RenderedProposalBytesBundle: ...


@runtime_checkable
class ProposalIssuanceRepositoryPort(Protocol):
    """Async PostgreSQL 16 repository for migrations/038 proposal renders and turnaround fills."""

    async def upsert_rendered_proposal_record(
        self,
        record: PersistedProposalRenderRecord,
        gate_report: PreIssuanceReleaseGateReport,
    ) -> PersistedProposalRenderRecord: ...

    async def record_portal_turnaround_fill(
        self,
        *,
        tenant_id: UUID,
        render_id: UUID,
        receipt: TurnaroundFillReceipt,
        output_worm_blob_uri: str,
        cell_audit_overflow_blob_uri: str | None,
    ) -> UUID: ...

    async def get_latest_rendered_proposal(
        self,
        *,
        tenant_id: UUID,
        quote_case_uuid: UUID,
        revision_label: str,
    ) -> PersistedProposalRenderRecord | None: ...

    async def load_rendered_exports_pack_ro_async(
        self,
        *,
        tenant_id: UUID,
        quote_case_uuid: UUID,
        revision_label: str,
    ) -> OfferExportsPackPayload | None: ...


class HiddenSheetMutationForbiddenError(ValueError):
    """Raised when a cell write targets any non-visible worksheet."""


class LockedPortalMetadataCellError(ValueError):
    """Raised by LockedPortalMetadataCellGuard when targeting a locked portal metadata cell."""


class WorkbookStructuralConservationError(ValueError):
    """Raised when post-save verification detects sheet, hidden-hash, merge, header, or formula drift."""


@runtime_checkable
class PortalTurnaroundWriterPort(Protocol):
    """Pure synchronous clean-license portal turnaround writer (0 GPL, 0 soffice, 0 Wall-1 prices)."""

    def populate_turnaround_artifact(
        self,
        *,
        tenant_id: UUID,
        format_kind: PortalTurnaroundFormatKind,
        source_artifact_id: UUID,
        airlock_disposition: AirlockDisposition,
        post_ocr_state: PostOcrVerificationState,
        source_sanitized_blob_uri: str,
        redacted_projection_blob_uri: str | None,
        source_bytes: bytes,
        source_encoding: str,
        cell_writes: tuple[TurnaroundCellWriteSpec, ...],
        commercial_remark_placeholder: str,
        locked_header_regexes: tuple[str, ...],
        expected_tag_labels: frozenset[str],
        pricing_in_scope: bool,
        deviation_round_column_header_regexes: tuple[str, ...] = (),
        required_deviation_ids: frozenset[str] = frozenset(),
    ) -> TurnaroundFillReceipt: ...


__all__: tuple[str, ...] = (
    "HiddenSheetMutationForbiddenError",
    "LockedPortalMetadataCellError",
    "OfferExportsPackPayload",
    "PersistedProposalRenderRecord",
    "PortalTurnaroundWriterPort",
    "ProposalBundleProjectorPort",
    "ProposalIssuanceRepositoryPort",
    "ProposalProjectionInput",
    "WorkbookStructuralConservationError",
)

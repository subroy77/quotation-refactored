"""Ring 3A Driven Ports for Corporate Output Templates, Airlock Sanitization & Buyer Turnaround Sheets (`Q-SS-11`).

Pure Python 3.12 Typing Protocols and exceptions (`0` external SDKs, `0` floats, `0` `Any`).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol, runtime_checkable
from uuid import UUID

from src.core.contexts.proposal_closure.output_template_contracts import (
    BuyerTurnaroundCellMapping,
    BuyerTurnaroundFillReport,
    CheckC8VerificationReport,
    CorporateTemplateAssetDescriptor,
    MarketProfileScope,
    TemplateArtifactSlot,
    TemplatePackBindingRecord,
    TemplateSanitizationVerdict,
)


class TemplateSecurityRejectedError(ValueError):
    """Raised (`HTTP 422`) when `OpenXmlTemplateSanitizerGate` rejects a macro, external beacon, bomb, or script."""

    def __init__(self, reasons: Sequence[str]) -> None:
        self.reasons: tuple[str, ...] = tuple(reasons)
        super().__init__(
            "; ".join(self.reasons) if self.reasons else "Template rejected by security sanitization airlock."
        )


class CheckC8SafetyAnchorError(ValueError):
    """Raised (`HTTP 422`) when a corporate template omits or hides any of the `6` mandatory `Check C8` anchors."""

    def __init__(self, report: CheckC8VerificationReport) -> None:
        self.report = report
        super().__init__(
            "; ".join(report.diagnostics)
            if report.diagnostics
            else "Check C8 mandatory safety-anchor verification failed."
        )


class TemplateAssetNotFoundError(KeyError):
    """Raised (`HTTP 404`) when a requested corporate stationery asset does not exist for the bound tenant."""


class StaleTemplatePackEtagError(ValueError):
    """Raised (`HTTP 409`) when `expected_pack_sha256` CAS mismatches the current active draft pack digest."""

    def __init__(self, expected_sha: str, actual_sha: str) -> None:
        self.expected_pack_sha256 = expected_sha
        self.actual_pack_sha256 = actual_sha
        super().__init__(
            f"STALE_TEMPLATE_PACK_CAS_CONFLICT: expected_pack_sha256='{expected_sha}' != current='{actual_sha}'."
        )


@runtime_checkable
class OpenXmlTemplateSanitizerPort(Protocol):
    """Driven Port (`0` OCR): Fail-closed `defusedxml` OpenXML & HTML/CSS template airlock."""

    def sanitize_and_coalesce_template(
        self,
        raw_bytes: bytes,
        *,
        filename: str,
        template_slot_role: TemplateArtifactSlot,
    ) -> TemplateSanitizationVerdict: ...


@runtime_checkable
class ProposalTemplateRepositoryPort(Protocol):
    """Driven Port: WORM Stationery Vault, Pack Binding & Outbox."""

    async def list_template_assets(
        self,
        tenant_id: UUID,
        *,
        slot_role: TemplateArtifactSlot | None = None,
    ) -> tuple[CorporateTemplateAssetDescriptor, ...]: ...

    async def get_active_pack_binding(
        self,
        tenant_id: UUID,
        *,
        market_profile_scope: MarketProfileScope | str = MarketProfileScope.ALL_MARKETS,
    ) -> TemplatePackBindingRecord: ...

    async def register_sanitized_template_asset(
        self,
        *,
        tenant_id: UUID,
        verdict: TemplateSanitizationVerdict,
        original_filename: str,
        market_profile_scope: MarketProfileScope | str,
        actor_entra_tid: UUID,
        actor_entra_oid: UUID,
        actor_display: str,
        roles_exercised: tuple[str, ...],
        token_uti: str,
        auth_mode: str,
        auto_bind_active_pack: bool = True,
        expected_pack_sha256: str | None = None,
    ) -> tuple[CorporateTemplateAssetDescriptor, TemplatePackBindingRecord]: ...

    async def bind_active_template_pack_slot(
        self,
        *,
        tenant_id: UUID,
        template_slot_role: TemplateArtifactSlot,
        template_asset_id: UUID | None,
        market_profile_scope: MarketProfileScope | str,
        actor_entra_tid: UUID,
        actor_entra_oid: UUID,
        actor_display: str,
        roles_exercised: tuple[str, ...],
        token_uti: str,
        auth_mode: str,
        expected_pack_sha256: str | None = None,
    ) -> TemplatePackBindingRecord: ...

    async def get_template_asset_bytes(
        self,
        tenant_id: UUID,
        *,
        template_slot_role: TemplateArtifactSlot,
        asset_sha256: str,
    ) -> bytes: ...


@runtime_checkable
class BuyerTurnaroundSheetFillerPort(Protocol):
    """Driven Port (`Q-SS-11 § 2.6`): Safe EPC / Ariba `.xlsx` in-place cell filler."""

    def fill_buyer_turnaround_workbook(
        self,
        buyer_xlsx_bytes: bytes,
        cell_mappings: Sequence[BuyerTurnaroundCellMapping],
    ) -> tuple[bytes, BuyerTurnaroundFillReport]: ...


@dataclass(frozen=True, slots=True)
class StationeryPreviewRecord:
    """Shared-store durable stationery preview manifest record replacing pod-RAM dicts (`BUG-28`)."""

    preview_id: UUID
    tenant_id: UUID
    market_profile_scope: str
    pack_sha256: str
    manifest_blob_name: str
    pdf_blob_name: str
    docx_blob_name: str
    xlsx_blob_name: str
    page_count: int
    weak_etag: str
    created_at_utc: datetime


@runtime_checkable
class StationeryPreviewStorePort(Protocol):
    """Driven Port persisting stationery preview manifest pointers in shared storage (`BUG-28`)."""

    async def save_stationery_preview_async(
        self,
        *,
        record: StationeryPreviewRecord,
    ) -> StationeryPreviewRecord: ...

    async def get_stationery_preview_ro_async(
        self,
        *,
        tenant_id: UUID,
        preview_id: UUID,
    ) -> StationeryPreviewRecord | None: ...


SupplyOutputTemplateRepositoryPort = ProposalTemplateRepositoryPort

__all__: tuple[str, ...] = (
    "BuyerTurnaroundSheetFillerPort",
    "CheckC8SafetyAnchorError",
    "OpenXmlTemplateSanitizerPort",
    "ProposalTemplateRepositoryPort",
    "StaleTemplatePackEtagError",
    "StationeryPreviewRecord",
    "StationeryPreviewStorePort",
    "SupplyOutputTemplateRepositoryPort",
    "TemplateAssetNotFoundError",
    "TemplateSecurityRejectedError",
)

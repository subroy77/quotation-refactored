"""Ring 3A Driven Ports for Six-Tier Compliance Precedence, Party Graph & OEM Projections (`Q-DS-07`).

Pure Python 3.12 Protocols (`0` external SDKs, `0` floats, `0` `Any`, `0` mutable fields).
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable
from uuid import UUID

from src.core.shared_kernel.compliance_precedence_contracts import (
    AuthoritySupersessionReceipt,
    CasePartyGraph,
    CertificateMetadataProjection,
    CertificateSpeciesKind,
    CommercialHandoffClausePointer,
    ConflictResolutionDecision,
    OemOriginProjection,
    PrecedenceConflictAssistCard,
)


@runtime_checkable
class CompliancePrecedenceRepositoryPort(Protocol):
    """Single-mode PG16 Driven Port (read methods run inside tenant_scoped_read_tx / SET LOCAL TRANSACTION READ ONLY)."""

    async def upsert_case_party_graph(
        self,
        *,
        tenant_id: UUID,
        graph: CasePartyGraph,
    ) -> None: ...

    async def get_case_party_graph(
        self,
        *,
        tenant_id: UUID,
        quote_case_uuid: UUID,
    ) -> CasePartyGraph | None: ...

    async def append_supersession_receipts(
        self,
        *,
        tenant_id: UUID,
        quote_case_uuid: UUID,
        revision_label: str,
        receipts: tuple[AuthoritySupersessionReceipt, ...],
    ) -> None: ...

    async def record_conflict_cards(
        self,
        *,
        tenant_id: UUID,
        quote_case_uuid: UUID,
        revision_label: str,
        cards: tuple[PrecedenceConflictAssistCard, ...],
    ) -> None: ...

    async def resolve_conflict_card(
        self,
        *,
        tenant_id: UUID,
        decision: ConflictResolutionDecision,
    ) -> None: ...

    async def persist_commercial_handoff_items(
        self,
        *,
        tenant_id: UUID,
        quote_case_uuid: UUID,
        revision_label: str,
        v_terms: int,
        items: tuple[CommercialHandoffClausePointer, ...],
    ) -> None: ...

    async def list_commercial_handoff_items(
        self,
        *,
        tenant_id: UUID,
        quote_case_uuid: UUID,
        revision_label: str,
    ) -> tuple[CommercialHandoffClausePointer, ...]: ...


@runtime_checkable
class OemOriginAndCertificateReadPort(Protocol):
    """Read-only Supply->Demand projection port (tenant_scoped_read_tx) decoupling requirements_compliance from catalog_stewardship (hb01)."""

    async def get_oem_origin_projections(
        self,
        *,
        tenant_id: UUID,
        build_id: UUID,
        family_code: str,
    ) -> tuple[OemOriginProjection, ...]: ...

    async def list_active_certificates(
        self,
        *,
        tenant_id: UUID,
        family_code: str,
        certificate_species: CertificateSpeciesKind | None = None,
    ) -> tuple[CertificateMetadataProjection, ...]: ...


__all__: tuple[str, ...] = (
    "CompliancePrecedenceRepositoryPort",
    "OemOriginAndCertificateReadPort",
)

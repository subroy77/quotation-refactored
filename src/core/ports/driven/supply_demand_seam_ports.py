"""Ring 3A Driven Seam Ports Bridging Supply & Demand Contexts (`INV-EP-08`, `Slice B.5`).

Pure Python 3.12 Protocols and immutable DTOs (`0` external SDKs, `0` floats, `0` `Any`, `0` tenant nouns).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol, runtime_checkable
from uuid import UUID

from src.core.shared_kernel.workflow_trace_contracts import RootCauseCategory


@dataclass(frozen=True, slots=True)
class FamilySafetyDeltaItem:
    """Single catalog family safety/deprecation delta between two Supply epochs."""

    family_code: str
    change_kind: str
    severity: str
    summary_text: str


@dataclass(frozen=True, slots=True)
class SupplyEpochSafetyDeltaReport:
    """Fail-closed Supply-to-Demand safety delta report consumed by revision forks and safety sheets."""

    tenant_id: UUID
    from_epoch_sha256: str
    to_epoch_sha256: str
    recalled_families: frozenset[str]
    revoked_cert_families: frozenset[str]
    discontinued_families: frozenset[str]
    safety_revocation_seq: int
    affected_family_deltas: tuple[FamilySafetyDeltaItem, ...]
    computed_at_utc: datetime


@dataclass(frozen=True, slots=True)
class DiagnosticsRcFindingBridgeReceipt:
    """Receipt returned when Dev Trace X-Ray proposes a `DIAGNOSTICS_RC_FINDING` into Supply `029`."""

    feedback_note_id: UUID
    tenant_id: UUID
    w3c_trace_id: str
    root_cause_category: RootCauseCategory
    family_code: str | None
    created_at_utc: datetime


@runtime_checkable
class SupplyEpochSafetyDeltaPort(Protocol):
    """Read-only Driven Seam Port computing epoch safety/recall/certificate deltas for Demand forks."""

    async def compute_epoch_safety_delta_ro_async(
        self,
        *,
        tenant_id: UUID,
        from_epoch_sha256: str,
        to_epoch_sha256: str | None = None,
        family_codes: tuple[str, ...] = (),
    ) -> SupplyEpochSafetyDeltaReport: ...


@runtime_checkable
class SupplyDiagnosticsFindingBridgePort(Protocol):
    """Driven Seam Port routing `POST /api/v1/ops/traces/{trace_id}/propose-rc-finding` to Supply `029`."""

    async def submit_diagnostics_rc_finding_async(
        self,
        *,
        tenant_id: UUID,
        w3c_trace_id: str,
        root_cause_category: RootCauseCategory,
        summary_text: str,
        family_code: str | None,
        source_case_uuid: UUID | None,
        actor_oid: UUID,
    ) -> DiagnosticsRcFindingBridgeReceipt: ...


__all__: tuple[str, ...] = (
    "DiagnosticsRcFindingBridgeReceipt",
    "FamilySafetyDeltaItem",
    "SupplyDiagnosticsFindingBridgePort",
    "SupplyEpochSafetyDeltaPort",
    "SupplyEpochSafetyDeltaReport",
)

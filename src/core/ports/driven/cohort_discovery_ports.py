"""Ring 3A Driven Ports for Cohort Barrier Ratification, Transactional Outbox & External Source Discovery (`CA-07`).

Pure Python 3.12 Typing Protocols and exceptions (`0` Cloud/DB/HTTP SDKs, `0` floats, `0` `Any`).
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Sequence
from datetime import datetime
from typing import Protocol, runtime_checkable
from uuid import UUID

from src.core.contexts.catalog_stewardship.ingestion.ingestion_outbox_events import (
    CohortBarrierStatusSnapshot,
    CohortRatificationOutcome,
    DiscoveredExternalCandidateRecord,
    ExternalConnectorKind,
    ExternalConnectorRecord,
    JobExclusionOutcome,
    OutboxSummarySnapshot,
    SupplySubstrateDeltaEventV1,
)
from src.core.contexts.catalog_stewardship.ingestion.source_ingestion_contracts import (
    DiscoveredRemoteFileMetadata,
    SupplyArtifactClass,
)


class BarrierNotReadyError(RuntimeError):
    """Raised (`HTTP 409`) when a Steward attempts to ratify a cohort with open blockers."""

    def __init__(
        self,
        message: str,
        *,
        in_flight_count: int = 0,
        awaiting_triage_count: int = 0,
        unexcluded_error_count: int = 0,
        staged_ready_count: int = 0,
    ) -> None:
        super().__init__(message)
        self.in_flight_count = in_flight_count
        self.awaiting_triage_count = awaiting_triage_count
        self.unexcluded_error_count = unexcluded_error_count
        self.staged_ready_count = staged_ready_count


class StaleCohortManifestEtagError(RuntimeError):
    """Raised (`HTTP 409`) when cohort slices changed after Steward loaded the screen."""

    def __init__(
        self,
        message: str,
        *,
        expected_etag: str,
        current_etag: str,
    ) -> None:
        super().__init__(message)
        self.expected_etag = expected_etag
        self.current_etag = current_etag


class CandidateCoolingDownError(RuntimeError):
    """Raised (`HTTP 409`) when attempting to admit a `< 120s` actively edited external file."""


class DraftOverrideRequiredError(RuntimeError):
    """Raised (`HTTP 409`) when attempting to admit a `WIP/DRAFT` file without explicit override."""


class RemoteCandidateVersionChangedError(RuntimeError):
    """Raised (`HTTP 409`) when the remote file changed (`ETag`/version drift) after discovery poll."""


class SecurityRejectedCandidateError(RuntimeError):
    """Raised (`HTTP 409`) when a discovered candidate matches a previously security-rejected SHA-256."""


class RemoteSourceNotFoundError(RuntimeError):
    """Raised (`HTTP 404`) when a discovered remote source was deleted or expired before Steward Admit."""


@runtime_checkable
class CohortBarrierRepositoryPort(Protocol):
    """Driven Port (`Q-SS-01-W1` / `Q-S1P-14`): Cohort Seal, Outbox & STP Commit."""

    async def get_cohort_barrier_status(
        self,
        tenant_id: UUID,
        *,
        batch_id: UUID | None = None,
    ) -> CohortBarrierStatusSnapshot: ...

    async def ratify_cohort_barrier(
        self,
        *,
        tenant_id: UUID,
        steward_oid: UUID,
        steward_display: str,
        roles_exercised: Sequence[str],
        batch_id: UUID | None = None,
        expected_cohort_etag: str | None = None,
        steward_note: str = "",
    ) -> CohortRatificationOutcome: ...

    async def commit_single_item_stp_if_eligible(
        self,
        *,
        tenant_id: UUID,
        job_id: UUID,
        artifact_id: UUID,
    ) -> int: ...

    async def exclude_corrupt_or_rejected_job(
        self,
        *,
        tenant_id: UUID,
        job_id: UUID,
        steward_oid: UUID,
        steward_display: str,
        entra_tid: UUID,
        roles_exercised: Sequence[str],
        token_uti: str,
        auth_mode: str,
        reason_code: str,
    ) -> JobExclusionOutcome: ...

    async def emit_substrate_delta_event(
        self,
        event: SupplySubstrateDeltaEventV1,
    ) -> bool: ...

    async def get_outbox_summary(
        self,
        tenant_id: UUID,
        *,
        limit: int = 25,
        offset: int = 0,
        event_type: str | None = None,
        status_filter: str | None = None,
        search_query: str | None = None,
    ) -> OutboxSummarySnapshot: ...


@runtime_checkable
class ExternalSourceDiscoveryPort(Protocol):
    """Complementary Port (`Q-SS-12` / `RULE-08`): Blob Drop-Zone OR SharePoint Graph `/delta`."""

    @property
    def connector_kind(self) -> ExternalConnectorKind: ...

    async def poll_remote_changes(
        self,
        connector: ExternalConnectorRecord,
    ) -> tuple[tuple[DiscoveredRemoteFileMetadata, ...], str | None]: ...

    def read_candidate_bytes(
        self,
        connector: ExternalConnectorRecord,
        candidate: DiscoveredExternalCandidateRecord,
    ) -> AsyncIterator[bytes]: ...


@runtime_checkable
class SourceDiscoveryRepositoryPort(Protocol):
    """Driven Port (`Q-SS-12`): Connector Sync Cursors & Discovery Tray Ledger."""

    async def list_connectors(
        self,
        tenant_id: UUID,
    ) -> tuple[ExternalConnectorRecord, ...]: ...

    async def upsert_connector(
        self,
        *,
        tenant_id: UUID,
        connector_kind: ExternalConnectorKind,
        connector_display_name: str,
        remote_scope_locator: str,
        default_artifact_class: SupplyArtifactClass = SupplyArtifactClass.CATALOG_OR_IOM_PDF,
        is_enabled: bool = True,
    ) -> ExternalConnectorRecord: ...

    async def record_polled_candidates(
        self,
        *,
        tenant_id: UUID,
        connector_id: UUID,
        remote_files: Sequence[DiscoveredRemoteFileMetadata],
        next_delta_cursor_token: str | None,
        observed_at_utc: datetime,
    ) -> dict[str, int]: ...

    async def list_discovery_tray(
        self,
        tenant_id: UUID,
        *,
        observed_at_utc: datetime,
        include_resolved: bool = False,
        limit: int = 200,
        offset: int = 0,
        search_query: str | None = None,
        state_filter: str | None = None,
        connector_id: UUID | None = None,
    ) -> tuple[DiscoveredExternalCandidateRecord, ...]: ...

    async def count_discovery_tray_filtered(
        self,
        tenant_id: UUID,
        *,
        observed_at_utc: datetime,
        include_resolved: bool = False,
        search_query: str | None = None,
        state_filter: str | None = None,
        connector_id: UUID | None = None,
    ) -> int: ...

    async def get_discovery_tray_summary(
        self,
        tenant_id: UUID,
        *,
        observed_at_utc: datetime,
    ) -> dict[str, int]: ...

    async def get_candidate(
        self,
        tenant_id: UUID,
        *,
        candidate_id: UUID,
        observed_at_utc: datetime,
    ) -> tuple[ExternalConnectorRecord, DiscoveredExternalCandidateRecord] | None: ...

    async def mark_candidate_admitted(
        self,
        *,
        tenant_id: UUID,
        candidate_id: UUID,
        admitted_by_entra_oid: UUID,
        admitted_job_id: UUID,
    ) -> DiscoveredExternalCandidateRecord: ...

    async def dismiss_candidate(
        self,
        *,
        tenant_id: UUID,
        candidate_id: UUID,
        dismissed_by_entra_oid: UUID,
        dismiss_reason: str,
    ) -> DiscoveredExternalCandidateRecord: ...


SupplyCohortBarrierRepositoryPort = CohortBarrierRepositoryPort
SupplyDiscoveryRepositoryPort = SourceDiscoveryRepositoryPort

__all__ = [
    "BarrierNotReadyError",
    "CandidateCoolingDownError",
    "CohortBarrierRepositoryPort",
    "DraftOverrideRequiredError",
    "ExternalSourceDiscoveryPort",
    "RemoteCandidateVersionChangedError",
    "RemoteSourceNotFoundError",
    "SecurityRejectedCandidateError",
    "SourceDiscoveryRepositoryPort",
    "StaleCohortManifestEtagError",
    "SupplyCohortBarrierRepositoryPort",
    "SupplyDiscoveryRepositoryPort",
]

"""Ring 3A Driven Ports for Corpus Triage & Virtual Slice Commit (`CA-06`).

Pure Python 3.12 Typing Protocols and frozen DTOs (`0` SDKs, `0` floats, `0` `Any`).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType
from typing import Protocol, runtime_checkable
from uuid import UUID

from src.core.contexts.catalog_stewardship.ingestion.corpus_triage_policy import (
    ArtifactTriageDigestInput,
    BatchTriageQueueSnapshot,
    CommittedSourceSliceRecord,
    ReadyTriagePageSnapshot,
    SourceTriageProposal,
    StewardTriagePinRecord,
    StewardTriageResolutionCommand,
)
from src.core.shared_kernel.supply.supply_advisory_contracts import CopilotAdvisoryAuditRecord
from src.core.shared_kernel.supply.supply_triage_contracts import (
    CorpusTriageProposalDto,
    TriageLeaseClaimToken,
    TriageReanalysisCandidateDiffDto,
    TriageReanalysisCommitRequestDto,
    TriageReanalysisDiffSummaryDto,
    TriageReanalysisRequestDto,
)


class StaleTriageEpochError(RuntimeError):
    """Raised when `expected_family_epochs` fails optimistic CAS under `pg_advisory_xact_lock` (`HTTP 409`)."""

    def __init__(
        self,
        message: str,
        *,
        stale_families: tuple[str, ...],
        current_family_epochs: dict[str, int],
    ) -> None:
        super().__init__(message)
        self.stale_families = stale_families
        self.current_family_epochs = current_family_epochs


@dataclass(frozen=True, slots=True)
class GreenSliceCommitOutcome:
    """Outcome of locked CAS commit for a single green triage proposal."""

    committed: bool
    job_id: str
    artifact_id: str
    job_status: str
    committed_slices: tuple[CommittedSourceSliceRecord, ...] = ()
    updated_family_epochs: Mapping[str, int] | None = None
    demotion_reason: str | None = None
    committed_wal_lsn: str | None = None

    def __post_init__(self) -> None:
        if self.updated_family_epochs is not None and not isinstance(
            self.updated_family_epochs, MappingProxyType
        ):
            object.__setattr__(
                self,
                "updated_family_epochs",
                MappingProxyType(dict(self.updated_family_epochs)),
            )


@dataclass(frozen=True, slots=True)
class StewardTriageResolutionOutcome:
    """Outcome of Steward 1-click signed triage resolution."""

    triage_pins: tuple[StewardTriagePinRecord, ...]
    committed_slices: tuple[CommittedSourceSliceRecord, ...]
    superseded_slice_ids: tuple[str, ...]
    updated_family_epochs: Mapping[str, int]
    transitioned_job_ids: tuple[str, ...]
    outbox_rows_emitted_count: int = 0
    committed_wal_lsn: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.updated_family_epochs, MappingProxyType):
            object.__setattr__(
                self,
                "updated_family_epochs",
                MappingProxyType(dict(self.updated_family_epochs)),
            )


@dataclass(frozen=True, slots=True)
class StewardTriageAdvisoryContext:
    """Read-only hydrated context for bounded Steward 'Ask / Re-propose' on a single job."""

    job_id: UUID
    batch_id: UUID
    artifact_id: UUID
    extraction_gen: int
    original_filename: str
    total_units: int
    page1_heading: str | None
    digest_input: ArtifactTriageDigestInput
    current_proposal: SourceTriageProposal | None
    existing_committed_slices: tuple[CommittedSourceSliceRecord, ...]
    family_code: str
    expected_family_epoch: int
    w3c_trace_id: str | None = None


@runtime_checkable
class CatalogCorpusTriagePort(Protocol):
    """Driven Port: Complementary corpus triage engine (`Rs. 0` structural OR strict-HTTP LLM)."""

    @property
    def adapter_name(self) -> str: ...

    async def propose_triage(
        self,
        digest: ArtifactTriageDigestInput,
    ) -> SourceTriageProposal: ...


@runtime_checkable
class CorpusTriageRepositoryPort(Protocol):
    """Driven Port: Lock-free triage reads + `< 25 ms` sorted advisory-lock CAS slice commits."""

    async def load_triage_digest_inputs(
        self,
        tenant_id: UUID,
        *,
        batch_id: UUID | None = None,
        artifact_ids: Sequence[UUID] | None = None,
        include_already_triaged: bool = False,
        max_items: int | None = None,
    ) -> tuple[ArtifactTriageDigestInput, ...]: ...

    async def read_family_epochs_unlocked(
        self,
        tenant_id: UUID,
        family_codes: Sequence[str],
    ) -> Mapping[str, int]: ...

    async def read_family_epoch_pairs_unlocked(
        self,
        tenant_id: UUID,
        family_codes: Sequence[str],
    ) -> tuple[tuple[str, int], ...]: ...

    async def claim_next_triage_work_wave_fenced(
        self,
        tenant_id: UUID,
        *,
        worker_id: str,
        lease_ttl_seconds: int = 300,
    ) -> TriageLeaseClaimToken | None: ...

    async def release_or_complete_triage_lease(
        self,
        *,
        tenant_id: UUID,
        lease_token: TriageLeaseClaimToken,
        succeeded: bool,
        failure_code: str | None = None,
    ) -> str: ...

    async def enqueue_triage_reanalysis_run(
        self,
        *,
        request: TriageReanalysisRequestDto,
        requested_by_oid: UUID,
        w3c_traceparent: str,
    ) -> tuple[UUID, int, tuple[UUID, ...], str]: ...

    async def claim_next_triage_reanalysis_run_fenced(
        self,
        tenant_id: UUID,
        *,
        worker_id: str,
        lease_ttl_seconds: int = 300,
    ) -> tuple[TriageLeaseClaimToken, TriageReanalysisRequestDto] | None: ...

    async def save_non_destructive_retriage_candidate(
        self,
        *,
        tenant_id: UUID,
        candidate: TriageReanalysisCandidateDiffDto,
        proposal: CorpusTriageProposalDto,
    ) -> str: ...

    async def load_non_destructive_retriage_candidates(
        self,
        tenant_id: UUID,
        *,
        reanalysis_run_id: UUID,
    ) -> tuple[TriageReanalysisDiffSummaryDto, tuple[TriageReanalysisCandidateDiffDto, ...]]: ...

    async def commit_reanalysis_candidates_cas(
        self,
        *,
        tenant_id: UUID,
        steward_oid: UUID,
        steward_display: str,
        roles_exercised: Sequence[str],
        command: TriageReanalysisCommitRequestDto,
    ) -> StewardTriageResolutionOutcome: ...

    async def commit_green_slices_cas(
        self,
        *,
        tenant_id: UUID,
        job_id: UUID,
        artifact_id: UUID,
        extraction_gen: int,
        proposal: SourceTriageProposal,
        basis_family_epochs: Mapping[str, int],
    ) -> GreenSliceCommitOutcome: ...

    async def park_amber_triage_proposal(
        self,
        *,
        tenant_id: UUID,
        job_id: UUID,
        artifact_id: UUID,
        proposal: SourceTriageProposal,
        reason_code: str,
    ) -> None: ...

    async def resolve_steward_triage_cas(
        self,
        *,
        tenant_id: UUID,
        steward_oid: UUID,
        steward_display: str,
        roles_exercised: Sequence[str],
        command: StewardTriageResolutionCommand,
    ) -> StewardTriageResolutionOutcome: ...

    async def get_batch_triage_queue(
        self,
        tenant_id: UUID,
        *,
        batch_id: UUID | None = None,
        include_green: bool = True,
    ) -> BatchTriageQueueSnapshot: ...

    async def list_ready_triage_page(
        self,
        tenant_id: UUID,
        *,
        batch_id: UUID | None = None,
        limit: int = 50,
        offset: int = 0,
        search_query: str | None = None,
        status_filter: str = "all",
        role_filter: str | None = None,
        group_by: str = "family",
    ) -> ReadyTriagePageSnapshot: ...

    async def enqueue_corpus_triage_job(
        self,
        tenant_id: UUID,
        *,
        batch_id: UUID | None = None,
    ) -> tuple[int, tuple[str, ...]]: ...

    async def count_outbox_rows_for_tenant(
        self,
        tenant_id: UUID,
        *,
        batch_id: UUID | None = None,
    ) -> int: ...

    async def load_job_triage_advisory_context_ro_async(
        self,
        tenant_id: UUID,
        *,
        job_id: UUID,
    ) -> StewardTriageAdvisoryContext | None: ...

    async def record_triage_advisory_audit_async(
        self,
        *,
        audit: CopilotAdvisoryAuditRecord,
    ) -> str: ...


SupplyCorpusTriagePort = CatalogCorpusTriagePort
SupplyTriageRepositoryPort = CorpusTriageRepositoryPort

__all__: tuple[str, ...] = (
    "CatalogCorpusTriagePort",
    "CorpusTriageRepositoryPort",
    "GreenSliceCommitOutcome",
    "StaleTriageEpochError",
    "StewardTriageAdvisoryContext",
    "StewardTriageResolutionOutcome",
    "SupplyCorpusTriagePort",
    "SupplyTriageRepositoryPort",
)

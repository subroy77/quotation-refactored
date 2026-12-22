"""Ring 3A Driven Ports for Catalog Source Arrival, Quarantine SAS & Source Inventory (`CA-04`).

Pure Python 3.12 Typing Protocols and frozen DTOs (`0` Cloud/DB SDK imports, `0` floats, `0` `Any`).
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Protocol, runtime_checkable
from uuid import UUID

from src.core.contexts.catalog_stewardship.ingestion.source_ingestion_contracts import (
    SupplyArtifactClass,
    SupplyIngestionDoorKind,
)
from src.core.contexts.catalog_stewardship.ingestion.upload_contracts import (
    CandidateFileHashCheck,
    PreFlightBatchPlan,
    ReExtractMode,
    SupplyBatchProgressSnapshot,
    SupplyIngestionJobSummary,
    SupplySourceArtifactRecord,
    SupplyUploadSessionRecord,
)
from src.core.ports.driven.platform_vault_finops_worm_ports import BlobClaimCheckReceipt
from src.core.shared_kernel.primitives import JsonObject


@dataclass(frozen=True, slots=True)
class QuarantineSasGrant:
    """Write-only (`sp=cw`) short-lived quarantine upload token (`Q-S1P-11`)."""

    container_name: str
    staging_blob_name: str
    sas_upload_url: str
    expires_at_utc_iso: str
    block_chunk_bytes: int


@runtime_checkable
class QuarantineUploadVaultPort(Protocol):
    """Driven Port (`Q-S1P-11` / `Q-S1P-19`): Zero-`/tmp` Streaming & `User Delegation SAS` Quarantine Airlock."""

    async def stream_quarantine_blob_verified(
        self,
        *,
        tenant_id: UUID,
        expected_sha256_hex: str,
        max_bytes: int,
        content_type: str,
        chunk_iter: AsyncIterator[bytes],
        target_quarantine_container: str = "supply-airlock-quarantine",
        target_sanitized_container: str = "supply-sources-sanitized",
        sanitized_blob_name_override: str | None = None,
    ) -> tuple[BlobClaimCheckReceipt, bytes]: ...

    async def mint_quarantine_upload_sas(
        self,
        *,
        tenant_id: UUID,
        upload_id: UUID,
        client_sha256_hex: str,
        ttl_minutes: int = 15,
        target_quarantine_container: str = "supply-airlock-quarantine",
    ) -> QuarantineSasGrant: ...

    async def verify_quarantine_staging_head_size(
        self,
        *,
        staging_blob_name: str,
        declared_byte_size: int,
        hard_max_bytes: int,
        tenant_id: UUID | None = None,
        target_quarantine_container: str = "supply-airlock-quarantine",
    ) -> int: ...

    async def stream_rehash_and_promote_quarantine_sas_blob(
        self,
        *,
        tenant_id: UUID,
        staging_blob_name: str,
        expected_sha256_hex: str,
        content_type: str,
        target_quarantine_container: str = "supply-airlock-quarantine",
        target_sanitized_container: str = "supply-sources-sanitized",
        sanitized_blob_name_override: str | None = None,
    ) -> tuple[BlobClaimCheckReceipt, bytes]: ...


@runtime_checkable
class CatalogIngestionRepositoryPort(Protocol):
    """Driven Port (`Q-S1P-11` / `Q-S1P-17` / `Q-SS-12`): Catalog Source Arrival, Dedup, SAS Sessions & Inventory."""

    async def create_preflight_batch_and_classify(
        self,
        *,
        tenant_id: UUID,
        actor_oid: UUID,
        actor_display: str,
        door_kind: SupplyIngestionDoorKind,
        batch_label: str,
        reextract_mode: ReExtractMode,
        w3c_traceparent: str,
        candidates: tuple[CandidateFileHashCheck, ...],
        append_to_batch_id: UUID | None = None,
    ) -> PreFlightBatchPlan: ...

    async def record_inline_verified_arrival(
        self,
        *,
        tenant_id: UUID,
        batch_id: UUID,
        job_id: UUID | None,
        actor_oid: UUID,
        actor_display: str,
        door_kind: SupplyIngestionDoorKind,
        relative_path: str,
        declared_mime_type: str,
        byte_size: int,
        verified_sha256_hex: str,
        quarantine_blob_uri: str,
        explicit_artifact_class: SupplyArtifactClass | None,
        w3c_traceparent: str,
    ) -> tuple[SupplySourceArtifactRecord, SupplyIngestionJobSummary]: ...

    async def reject_arrival_corrupt_or_mismatch(
        self,
        *,
        tenant_id: UUID,
        batch_id: UUID,
        job_id: UUID | None,
        error_code: str,
        quarantine_mismatch: bool = False,
        verified_sha256_hex: str | None = None,
    ) -> None: ...

    async def cancel_abandoned_batch_uploads(
        self,
        *,
        tenant_id: UUID,
        batch_id: UUID,
        actor_oid: UUID,
    ) -> int: ...

    async def create_quarantine_sas_session(
        self,
        *,
        upload_id: UUID,
        tenant_id: UUID,
        batch_id: UUID,
        job_id: UUID | None,
        actor_oid: UUID,
        door_kind: SupplyIngestionDoorKind,
        artifact_class: SupplyArtifactClass,
        relative_path: str,
        declared_mime_type: str,
        declared_byte_size: int,
        client_claimed_sha256: str,
        staging_blob_path: str,
        sas_expires_at_utc_iso: str,
    ) -> SupplyUploadSessionRecord: ...

    async def get_upload_session(
        self,
        tenant_id: UUID,
        *,
        upload_id: UUID,
    ) -> SupplyUploadSessionRecord | None: ...

    async def commit_quarantine_sas_session_enqueued(
        self,
        *,
        tenant_id: UUID,
        upload_id: UUID,
        quarantine_blob_uri: str,
        w3c_traceparent: str,
    ) -> SupplyIngestionJobSummary: ...

    async def mark_quarantine_sas_session_rejected(
        self,
        *,
        tenant_id: UUID,
        upload_id: UUID,
        error_code: str,
    ) -> None: ...

    async def claim_next_unverified_sas_job(
        self,
        tenant_id: UUID,
        *,
        worker_id: str,
        lease_ttl_seconds: int = 90,
        batch_id_filter: UUID | None = None,
    ) -> SupplyIngestionJobSummary | None: ...

    async def complete_quarantine_sas_verification(
        self,
        *,
        tenant_id: UUID,
        job_id: UUID,
        lease_token: int,
        verified_sha256_hex: str,
        verified_quarantine_uri: str,
        declared_mime_type: str,
        actor_display: str,
    ) -> tuple[SupplySourceArtifactRecord, SupplyIngestionJobSummary]: ...

    async def quarantine_sas_digest_mismatch(
        self,
        *,
        tenant_id: UUID,
        job_id: UUID,
        lease_token: int,
        error_code: str,
        verified_sha256_hex: str | None = None,
    ) -> SupplyIngestionJobSummary: ...

    async def query_supply_batch_progress(
        self,
        tenant_id: UUID,
        *,
        batch_id: UUID,
        since_seq: int = 0,
        if_none_match: str | None = None,
    ) -> SupplyBatchProgressSnapshot | None: ...

    async def get_latest_supply_batch_id(
        self,
        tenant_id: UUID,
    ) -> str | None: ...

    async def get_artifact_by_id(
        self,
        tenant_id: UUID,
        artifact_id: UUID,
    ) -> SupplySourceArtifactRecord | None: ...

    async def list_supply_source_artifacts(
        self,
        tenant_id: UUID,
        *,
        limit: int = 200,
        offset: int = 0,
        search_query: str | None = None,
        status_filter: str | None = None,
        sort: str = "recent",
        folder_filter: str | None = None,
    ) -> tuple[SupplySourceArtifactRecord, ...]: ...

    async def count_supply_source_artifacts_summary(
        self,
        tenant_id: UUID,
        *,
        search_query: str | None = None,
        status_filter: str | None = None,
        folder_filter: str | None = None,
        include_folders: bool = False,
    ) -> JsonObject: ...


SupplyIntakeRepositoryPort = CatalogIngestionRepositoryPort

__all__: tuple[str, ...] = (
    "CatalogIngestionRepositoryPort",
    "QuarantineSasGrant",
    "QuarantineUploadVaultPort",
    "SupplyIntakeRepositoryPort",
)

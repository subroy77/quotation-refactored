"""Ring 3A Driven Ports for Claim-Check Blob Vault, Micro-Rupee FinOps & WORM Notary (`CA-02`).

Pure Python 3.12 Protocols (`0` Cloud/DB/Crypto SDK imports, `0` `typing.Any`, `0` floats).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, runtime_checkable
from uuid import UUID

from src.core.contexts.platform_operations.finops_calculator import (
    FinOpsSummaryRollup,
    FinOpsUsageLedgerRecord,
    FinOpsUsagePulseInput,
    RateCardSnapshot,
)
from src.core.shared_kernel.worm_ledger import (
    WormChainVerificationReport,
    WormGovernanceLedgerRow,
    WormGovernancePinInput,
)


@dataclass(frozen=True, slots=True)
class BlobClaimCheckReceipt:
    """Off-heap Claim-Check storage pointer (`<= 256 B` metadata in PostgreSQL; heavy bytes in Blob Storage)."""

    container_name: str
    blob_name: str
    claim_check_uri: str
    sha256_hex: str
    byte_length: int
    content_type: str
    etag: str | None = None
    version_id: str | None = None
    worm_retained_until_utc: str | None = None


@runtime_checkable
class CatalogBlobVaultPort(Protocol):
    """Driven Port: Async 6-Container Claim-Check Object Vault (`{tenant_id}/` prefixed) + Version-Level WORM Seam."""

    async def put_claim_check_blob(
        self,
        *,
        container_name: str,
        content_bytes: bytes,
        content_type: str = "application/octet-stream",
        blob_name_override: str | None = None,
        tenant_id: UUID | None = None,
    ) -> BlobClaimCheckReceipt: ...

    async def get_claim_check_bytes(
        self,
        *,
        container_name: str,
        blob_name: str,
        version_id: str | None = None,
        tenant_id: UUID | None = None,
    ) -> bytes: ...

    async def delete_unsealed_blob(
        self,
        *,
        container_name: str,
        blob_name: str,
        tenant_id: UUID | None = None,
    ) -> None: ...

    async def arm_epoch_worm_lock(
        self,
        *,
        container_name: str,
        blob_name: str,
        version_id: str | None,
        retain_until_utc_iso: str,
    ) -> BlobClaimCheckReceipt: ...


SupplyBlobVaultPort = CatalogBlobVaultPort
ClaimCheckBlobVaultPort = CatalogBlobVaultPort


@runtime_checkable
class FinOpsTelemetryPort(Protocol):
    """Driven Port: Rollback-Proof Autocommit `BIGINT` Micro-Rupee Metering & Rollup."""

    async def get_rate_card(self, rate_card_id: str) -> RateCardSnapshot: ...

    async def record_usage_pulse_autocommit(
        self,
        pulse: FinOpsUsagePulseInput,
    ) -> FinOpsUsageLedgerRecord: ...

    async def get_tenant_finops_summary(
        self,
        tenant_id: UUID,
        *,
        recent_limit: int = 20,
    ) -> tuple[FinOpsSummaryRollup, tuple[FinOpsUsageLedgerRecord, ...]]: ...


@runtime_checkable
class GovernanceWormNotaryPort(Protocol):
    """Driven Port: Hash-Chained `Ed25519` WORM Governance Notary."""

    @property
    def key_role_scope(self) -> str: ...

    @property
    def active_key_id(self) -> str: ...

    @property
    def active_public_key_hex(self) -> str: ...

    def sign_jcs_payload_raw(self, payload_jcs_bytes: bytes) -> tuple[str, str, str]: ...

    async def append_signed_governance_pin(
        self,
        pin_input: WormGovernancePinInput,
    ) -> WormGovernanceLedgerRow: ...

    async def list_and_verify_recent_pins(
        self,
        tenant_id: UUID,
        *,
        limit: int = 25,
        offset: int = 0,
        event_type: str | None = None,
        search_query: str | None = None,
    ) -> tuple[tuple[WormGovernanceLedgerRow, ...], WormChainVerificationReport]: ...


__all__: tuple[str, ...] = (
    "BlobClaimCheckReceipt",
    "CatalogBlobVaultPort",
    "ClaimCheckBlobVaultPort",
    "FinOpsTelemetryPort",
    "GovernanceWormNotaryPort",
    "SupplyBlobVaultPort",
)

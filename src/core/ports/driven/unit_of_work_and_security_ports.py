"""Ring 3A Driven Ports for Unit-of-Work Locks, Session Security, Normative Packs & Autonomy Governance.

Pure Python 3.12 Protocols and frozen DTOs (`0` `typing.Any`, `0` floats, `0` external SDKs).
"""

from __future__ import annotations

from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass
from typing import Protocol, runtime_checkable
from uuid import UUID

from src.core.contexts.proposal_closure.aggregates import WholeQuoteAggregateState
from src.core.shared_kernel.primitives import (
    FrozenQuoteSnapshot,
    GuardrailCommitGrant,
    JsonObject,
    JsonValue,
    TenantId,
)
from src.core.shared_kernel.supply.supply_genome_contracts import StratumBetaPackPin
from src.core.shared_kernel.supply.supply_vertical_pack_contracts import (
    AdaptiveProgressivePanelDescriptor,
    SignedVerticalPackEnvelope,
)
from src.core.systems.shadow_nursery_and_evolution_engine import AutonomyGraduationTier


@dataclass(frozen=True, slots=True)
class NormativePackDescriptorRecord:
    """Pure Core metadata + cryptographic SHA-256 digest of a ratifiable `Stratum-beta` standards pack."""

    pack_code: str
    domain_label: str
    title: str
    bibliographic_citation: str
    dataset_sha256: str
    item_count: int

    def to_dict(self) -> dict[str, JsonValue]:
        return {
            "pack_code": self.pack_code,
            "domain_label": self.domain_label,
            "title": self.title,
            "bibliographic_citation": self.bibliographic_citation,
            "dataset_sha256": self.dataset_sha256,
            "item_count": self.item_count,
        }


@runtime_checkable
class TenantAdvisoryLockPort(Protocol):
    """Driven Port: Tenant-scoped transactional advisory lock (`pg_advisory_xact_lock` / in-memory fake)."""

    def acquire_tenant_advisory_lock(
        self,
        tenant_id: UUID,
        *,
        namespace: str,
        resource_key: str,
    ) -> AbstractAsyncContextManager[None]: ...


@runtime_checkable
class VerifiedQuoteTurnCommitPort(Protocol):
    """Driven Port: Atomic 7-slot OCC verification + append-only Stage S8 WORM snapshot commit."""

    def commit_verified_quote_turn(
        self,
        state: WholeQuoteAggregateState,
        commit_grant: GuardrailCommitGrant,
        snapshot_payload_json: str,
    ) -> FrozenQuoteSnapshot: ...

    async def commit_verified_quote_turn_async(
        self,
        *,
        tenant_id: UUID,
        state: WholeQuoteAggregateState,
        snapshot: FrozenQuoteSnapshot,
        state_summary_json: str,
    ) -> str: ...

    async def get_committed_quote_turn_async(
        self,
        *,
        tenant_id: UUID,
        quote_case_id: str,
        revision_label: str = "R0",
        min_wal_lsn: str | None = None,
    ) -> JsonObject | WholeQuoteAggregateState | None: ...


@runtime_checkable
class TokenRevocationRepositoryPort(Protocol):
    """Driven Port: Tenant-scoped JWT `uti` revocation store (`POST /api/v1/auth/logout` & JWKS check)."""

    async def revoke_token_uti(
        self,
        *,
        tenant_id: UUID,
        token_uti: str,
        revoked_by_oid: UUID,
        expires_at_epoch_seconds: int,
        reason_code: str = "USER_SIGN_OUT",
    ) -> None: ...

    async def is_token_uti_revoked(
        self,
        *,
        tenant_id: UUID,
        token_uti: str,
    ) -> bool: ...

    async def purge_expired_revocations(
        self,
        *,
        now_epoch_seconds: int,
    ) -> int: ...


@runtime_checkable
class NormativeStandardsPackPort(Protocol):
    """Driven Port (#23): Ed25519-verified Draft 2020-12 & RFC-8785 JCS SHA-256 `Stratum-beta` pack loader."""

    def list_pack_descriptors(
        self,
        vertical_slug: str = "",
        *,
        pack_semver: str | None = None,
    ) -> tuple[NormativePackDescriptorRecord, ...]: ...

    def load_signed_pack_envelope(
        self,
        *,
        vertical_slug: str,
        pack_semver: str,
    ) -> SignedVerticalPackEnvelope: ...

    def load_physics_and_lexicon_pack(
        self,
        vertical_slug: str = "",
        *,
        pack_semver: str | None = None,
    ) -> JsonObject: ...

    def load_safety_standards_pack(
        self,
        vertical_slug: str = "",
        *,
        pack_semver: str | None = None,
    ) -> JsonObject: ...

    def load_tax_and_kyc_standards_pack(
        self,
        *,
        vertical_slug: str,
        pack_semver: str,
    ) -> JsonObject: ...

    def load_fluid_and_preferences_pack(
        self,
        vertical_slug: str = "",
        *,
        pack_semver: str | None = None,
    ) -> JsonObject | None: ...

    def load_precedent_miner_lexicon_pack(
        self,
        vertical_slug: str = "",
        *,
        pack_semver: str | None = None,
    ) -> JsonObject | None: ...

    async def load_verified_tenant_pack_pins_async(
        self,
        *,
        tenant_id: UUID,
    ) -> tuple[StratumBetaPackPin, ...]: ...

    async def load_pack_payload_json_async(
        self,
        *,
        vertical_slug: str,
        pack_semver: str,
        expected_pack_jcs_sha256: str,
    ) -> str: ...

    async def load_adaptive_ui_panels_for_tenant_async(
        self,
        *,
        tenant_id: UUID,
    ) -> tuple[AdaptiveProgressivePanelDescriptor, ...]: ...

    def clear_cache(self) -> None: ...


@runtime_checkable
class AutonomyGovernanceRepositoryPort(Protocol):
    """Driven Port: Persists per-tenant `AutonomyGraduationTier` residency and emergency kill-switch state."""

    def get_autonomy_state(
        self,
        tenant_id: UUID,
    ) -> tuple[AutonomyGraduationTier, bool, str]: ...

    def set_kill_switch_state(
        self,
        *,
        tenant_id: UUID,
        engaged: bool,
        operator_id: str,
        reason: str,
    ) -> tuple[AutonomyGraduationTier, bool, str]: ...


@dataclass(frozen=True, slots=True)
class ReadAuditEventRecord:
    """Append-only read audit entry committed strictly outside tenant_scoped_read_tx."""

    event_id: UUID
    tenant_id: TenantId
    actor_oid: UUID
    action_code: str
    quote_case_uuid: UUID | None
    revision_label: str | None
    resource_digest_sha256: str


@runtime_checkable
class ReadAuditEventPort(Protocol):
    """Independent write port for mandatory read-audit trails without breaking read-only fencing."""

    async def append_read_audit_event_async(
        self,
        *,
        event: ReadAuditEventRecord,
    ) -> None: ...


__all__: tuple[str, ...] = (
    "AutonomyGovernanceRepositoryPort",
    "NormativePackDescriptorRecord",
    "NormativeStandardsPackPort",
    "ReadAuditEventPort",
    "ReadAuditEventRecord",
    "TenantAdvisoryLockPort",
    "TokenRevocationRepositoryPort",
    "VerifiedQuoteTurnCommitPort",
)

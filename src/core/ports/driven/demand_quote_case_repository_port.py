"""Ring 3A Driven Ports for Demand Quote Case Persistence, Mode 5C Sandbox Promotion & WORM Replay (`Q-DS-19`, `Q-DS-43`, `D-05`).

Pure Python 3.12 Protocols and frozen DTOs (`0` external SDKs, `0` floats, `0` `Any`, `0` mutable fields).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
import re
from typing import Protocol, runtime_checkable
from uuid import UUID

from src.core.shared_kernel.demand.demand_copilot_enums import CopilotPaceMode, TurnExecutionStatus
from src.core.shared_kernel.demand.demand_glassbox_models import TurnGlassboxEnvelope
from src.core.shared_kernel.demand.demand_occ_contracts import ClaimCheckOverflowReceipt
from src.core.shared_kernel.epoch_dependency_pin import HybridEpochDependencyPin
from src.core.shared_kernel.primitives import (
    CompositeVersionVector,
    FrozenQuoteSnapshot,
    GuardrailCommitGrant,
    TenantId,
    WalLsn,
)
from src.core.shared_kernel.worm_ledger import (
    CryptographicReproducibilityVector,
    NotaryPublicKeyRecord,
    FrozenSnapshotChainLink,
    PostCommitRevokeNotice,
)
from src.core.systems.quotation_lifecycle_engine import LifecycleStage

_HEX64_RE = re.compile(r"\A[0-9a-f]{64}\Z", re.ASCII)

_HEX128_RE = re.compile(r"\A[0-9a-f]{128}\Z", re.ASCII)

_REV_LABEL_RE = re.compile(r"\AR[0-9]{1,4}\Z", re.ASCII)

_BLOB_URI_RE = re.compile(
    r"\Ablob://[a-z0-9][a-z0-9-]{2,62}/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/[^\s]+\Z",
    re.ASCII,
)

_ALLOWED_OUTBOX_EVENTS = frozenset({
    "DEMAND_QUOTE_TURN_COMMITTED",
    "PROPOSAL_BUNDLE_RENDER_REQUESTED",
    "RFI_PACK_RENDER_REQUESTED",
    "SAGA_GENERATION_ROLLOVER_ARCHIVED",
    "POST_COMMIT_REVOKE_NOTICE_EMITTED",
})


def _require_strict_int(val: object, field_name: str, minimum: int = 0) -> None:
    if not isinstance(val, int) or isinstance(val, bool) or val < minimum:
        raise ValueError(f"{field_name} must be strict int >= {minimum}")


def _require_tz_aware(dt: object, field_name: str) -> None:
    if not isinstance(dt, datetime) or dt.tzinfo is None or dt.utcoffset() is None:
        raise ValueError(f"{field_name} must be timezone-aware datetime")


@dataclass(frozen=True, slots=True)
class ManualSandboxDraftPromotionRef:
    """One-click promotion record bridging manual sandbox quote drafts into Demand quote cases."""

    source_sandbox_draft_id: UUID
    pinned_epoch_sha256: str
    pinned_activation_seq: int
    market_channel_code: str
    consultant_profile_id: UUID | None
    buyer_account_profile_id: UUID | None
    line_items_claim_check_blob_uri: str | None
    offer_deviation_clauses: tuple[str, ...]


@runtime_checkable
class ManualSandboxDraftLookupPort(Protocol):
    """Async driven lookup contract implemented in Shard S3 without importing driving ports."""

    async def load_manual_sandbox_draft_for_promotion_async(
        self,
        *,
        tenant_id: TenantId,
        source_sandbox_draft_id: UUID,
    ) -> ManualSandboxDraftPromotionRef | None: ...


@dataclass(frozen=True, slots=True)
class QuoteCaseCreationRecord:
    """Frozen creation payload for a new or sandbox-promoted Demand RFQ case (030 demand_quote_cases)."""

    quote_case_uuid: UUID
    external_case_ref: str
    enquiry_title: str
    customer_name_display: str
    created_by_entra_oid: UUID
    eval_split_partition: str = "LIVE_PRODUCTION"
    source_sandbox_draft_id: UUID | None = None

    def __post_init__(self) -> None:
        if not self.external_case_ref.strip() or len(self.external_case_ref) > 128:
            raise ValueError("external_case_ref must be 1..128 non-blank chars")
        if len(self.enquiry_title) > 512:
            raise ValueError("enquiry_title exceeds 512 chars")
        if len(self.customer_name_display) > 256:
            raise ValueError("customer_name_display exceeds 256 chars")
        if self.eval_split_partition not in (
            "LIVE_PRODUCTION",
            "DEV_55",
            "BLIND_HOLDOUT_30",
            "UNPAIRED_ARCHIVE_15",
        ):
            raise ValueError(f"invalid eval_split_partition: {self.eval_split_partition!r}")


@dataclass(frozen=True, slots=True)
class QuoteRevisionSeedRecord:
    """Frozen initial revision seed bound to a sealed Supply Cartridge epoch (or `None` strictly on S1 pre-E0 park)."""

    revision_label: str
    epoch_pin: HybridEpochDependencyPin | None
    pace_mode: CopilotPaceMode = CopilotPaceMode.GUIDED_COPILOT
    parent_revision_label: str | None = None
    trigger_regime: str = "INITIAL_INTAKE"
    market_channel_lens_code: str | None = None
    buyer_account_id: UUID | None = None
    consultant_profile_id: UUID | None = None
    valid_until_date: date | None = None

    def __post_init__(self) -> None:
        if not _REV_LABEL_RE.match(self.revision_label):
            raise ValueError(f"invalid revision_label: {self.revision_label!r}")
        if self.parent_revision_label is not None and not _REV_LABEL_RE.match(self.parent_revision_label):
            raise ValueError(f"invalid parent_revision_label: {self.parent_revision_label!r}")
        if self.trigger_regime not in ("INITIAL_INTAKE", "IN_FLIGHT_PRE_S8", "POST_S8_FORK"):
            raise ValueError(f"invalid trigger_regime: {self.trigger_regime!r}")
        if self.trigger_regime == "POST_S8_FORK" and (
            self.parent_revision_label is None or self.parent_revision_label == self.revision_label
        ):
            raise ValueError("POST_S8_FORK requires distinct parent_revision_label")
        if self.trigger_regime != "INITIAL_INTAKE" and self.epoch_pin is None:
            raise ValueError("SEALED_EPOCH_PIN_REQUIRED_FOR_NON_INITIAL_INTAKE")


@dataclass(frozen=True, slots=True)
class QuoteCaseHeadReceipt:
    """Returned after atomic case + initial revision creation or idempotent import."""

    tenant_id: TenantId
    quote_case_uuid: UUID
    external_case_ref: str
    revision_label: str
    v_live: CompositeVersionVector
    turn_seq: int
    preemption_epoch: int
    committed_wal_lsn: str
    created_at_utc: datetime

    def __post_init__(self) -> None:
        if not _REV_LABEL_RE.match(self.revision_label):
            raise ValueError("invalid revision_label")
        _require_strict_int(self.turn_seq, "turn_seq", 0)
        _require_strict_int(self.preemption_epoch, "preemption_epoch", 1)
        WalLsn.parse(self.committed_wal_lsn)
        _require_tz_aware(self.created_at_utc, "created_at_utc")


@dataclass(frozen=True, slots=True)
class LoadedQuoteTurnSnapshot:
    """Read-only Beat-1 hydration snapshot fenced on WalLsn before any Beat-2..6 I/O."""

    tenant_id: TenantId
    quote_case_uuid: UUID
    external_case_ref: str
    revision_label: str
    lifecycle_stage: LifecycleStage
    turn_exec_status: TurnExecutionStatus
    v_live: CompositeVersionVector
    turn_seq: int
    preemption_epoch: int
    epoch_pin: HybridEpochDependencyPin | None
    committed_wal_lsn: str
    latest_worm_chain_sha256: str
    latest_glassbox_envelope: TurnGlassboxEnvelope | None = None
    open_assist_prompt_ids: tuple[UUID, ...] = ()

    def __post_init__(self) -> None:
        if not _REV_LABEL_RE.match(self.revision_label):
            raise ValueError("invalid revision_label")
        _require_strict_int(self.turn_seq, "turn_seq", 0)
        _require_strict_int(self.preemption_epoch, "preemption_epoch", 1)
        WalLsn.parse(self.committed_wal_lsn)
        if not _HEX64_RE.match(self.latest_worm_chain_sha256):
            raise ValueError("latest_worm_chain_sha256 must be 64 lower-hex")
        if self.epoch_pin is None and self.lifecycle_stage is not LifecycleStage.S1_ENQUIRY_INGESTED:
            raise ValueError(
                f"PRE_E0_NULL_EPOCH_PIN_FORBIDDEN_AT_STAGE:{self.lifecycle_stage.value}"
            )


@dataclass(frozen=True, slots=True)
class UpdatedQuoteSubAggregates:
    """Beat-7 atomic write-set delta carrying exact INV-2.4 bumped slots, Beat-6 WORKBENCH_GOVERNANCE Notary signature, & optional Claim-Check.

    `migrations/060` JSON Marshalling Envelope (`ARB-D4-R01-01`):
    `PostgresQuoteCaseRepositoryAdapter` marshals `cognitive_frame_pin` (from `cognitive_frame_pin_jcs_json`) and
    `next_lifecycle_stage` (from `next_lifecycle_stage.value`) inside `p_outbox_payload_json` passed to
    `commit_verified_copilot_turn()`. `060` atomically validates `next_lifecycle_stage` against the `030` allowlist
    (forbidding `S8_FROZEN_PROPOSAL_ISSUED` when `p_is_frozen_issuance = FALSE`) and strips internal keys
    (`p_outbox_payload_json - 'cognitive_frame_pin' - 'next_lifecycle_stage'`) prior to writing `demand_transactional_outbox`.
    """

    next_v_live: CompositeVersionVector
    next_turn_status: TurnExecutionStatus
    next_lifecycle_stage: LifecycleStage
    expected_preemption_epoch: int
    notary_key_id: str
    notary_ed25519_sig_hex: str
    mutated_spec_group_ids: tuple[str, ...] = ()
    sub_aggregate_digest_sha256: str = ""
    worm_entry_kind: str = "COPILOT_TURN_COMMIT"
    proposer_auth_mode: str = "ENTRA_OIDC_V2"
    expected_prev_worm_sha256: str | None = None
    claim_check_overflow: ClaimCheckOverflowReceipt | None = None
    outbox_event_type: str | None = None
    outbox_payload_jcs_json: str | None = None
    cognitive_frame_pin_jcs_json: str | None = None
    saga_generation: int = 1
    event_archive_blob_uri: str | None = None
    event_archive_sha256: str | None = None
    last_processed_signal_seq: int | None = None

    def __post_init__(self) -> None:
        _require_strict_int(self.expected_preemption_epoch, "expected_preemption_epoch", 1)
        _require_strict_int(self.saga_generation, "saga_generation", 1)
        if not self.notary_key_id.strip():
            raise ValueError("notary_key_id must be non-blank")
        if (
            not _HEX128_RE.match(self.notary_ed25519_sig_hex)
            or self.notary_ed25519_sig_hex[:64] == self.notary_ed25519_sig_hex[64:]
        ):
            raise ValueError("notary_ed25519_sig_hex must be non-forged 128 lower-hex")
        if not self.worm_entry_kind.strip():
            raise ValueError("worm_entry_kind must be non-blank")
        if not self.proposer_auth_mode.strip():
            raise ValueError("proposer_auth_mode must be non-blank")
        if self.expected_prev_worm_sha256 is not None and not _HEX64_RE.match(self.expected_prev_worm_sha256):
            raise ValueError("expected_prev_worm_sha256 must be 64 lower-hex")
        if not _HEX64_RE.match(self.sub_aggregate_digest_sha256):
            raise ValueError("sub_aggregate_digest_sha256 must be 64 lower-hex")
        if self.outbox_event_type is not None and self.outbox_event_type not in _ALLOWED_OUTBOX_EVENTS:
            raise ValueError(f"unsupported outbox_event_type: {self.outbox_event_type!r}")
        if (self.event_archive_blob_uri is None) != (self.event_archive_sha256 is None):
            raise ValueError("event_archive_blob_uri and event_archive_sha256 must pair")
        if self.event_archive_blob_uri is not None:
            if ".." in self.event_archive_blob_uri or not _BLOB_URI_RE.match(self.event_archive_blob_uri):
                raise ValueError("invalid event_archive_blob_uri")
        if self.event_archive_sha256 is not None and not _HEX64_RE.match(self.event_archive_sha256):
            raise ValueError("invalid event_archive_sha256")
        if self.last_processed_signal_seq is not None:
            _require_strict_int(self.last_processed_signal_seq, "last_processed_signal_seq", 0)


@dataclass(frozen=True, slots=True)
class CommittedTurnReceipt:
    """Returned after atomic Beat-7 commit_verified_copilot_turn() execution."""

    committed: bool
    conflict_code: str | None
    quote_case_uuid: UUID
    revision_label: str
    committed_turn_seq: int
    v_live: CompositeVersionVector
    turn_status: TurnExecutionStatus
    committed_wal_lsn: str | None
    worm_row_chain_sha256: str | None
    idempotent_replay: bool = False
    claim_check_overflow: ClaimCheckOverflowReceipt | None = None

    def __post_init__(self) -> None:
        if not _REV_LABEL_RE.match(self.revision_label):
            raise ValueError("invalid revision_label")
        _require_strict_int(self.committed_turn_seq, "committed_turn_seq", 0)
        if self.committed:
            if self.committed_wal_lsn is None or self.worm_row_chain_sha256 is None:
                raise ValueError("committed=True requires non-None committed_wal_lsn and worm_row_chain_sha256")
        if self.committed_wal_lsn is not None:
            WalLsn.parse(self.committed_wal_lsn)
        if self.worm_row_chain_sha256 is not None and not _HEX64_RE.match(self.worm_row_chain_sha256):
            raise ValueError("worm_row_chain_sha256 must be 64 lower-hex")


@dataclass(frozen=True, slots=True)
class ProposalRenderOutboxRequest:
    """Durable outbox payload enqueued atomically during Stage S7 -> S8 frozen issuance."""

    event_type: str
    channel_binding_code: str
    template_pack_sha256: str
    quote_reference_no: str
    lifted_envelope_claim_blob_uri: str
    validity_expires_at_utc: datetime
    include_qap_annexure: bool = False
    include_regret_schedule: bool = False
    staged_lifted_envelope_blob_uri: str | None = None
    lifted_envelope_sha256: str | None = None

    def __post_init__(self) -> None:
        if self.event_type not in ("PROPOSAL_BUNDLE_RENDER_REQUESTED", "RFI_PACK_RENDER_REQUESTED"):
            raise ValueError(f"invalid render outbox event_type: {self.event_type!r}")
        if not _HEX64_RE.match(self.template_pack_sha256):
            raise ValueError("template_pack_sha256 must be 64 lower-hex")
        if not self.quote_reference_no.strip():
            raise ValueError("quote_reference_no must be non-blank")
        if ".." in self.lifted_envelope_claim_blob_uri or not _BLOB_URI_RE.match(self.lifted_envelope_claim_blob_uri):
            raise ValueError("invalid lifted_envelope_claim_blob_uri")
        if self.staged_lifted_envelope_blob_uri is not None and (
            ".." in self.staged_lifted_envelope_blob_uri
            or not _BLOB_URI_RE.match(self.staged_lifted_envelope_blob_uri)
        ):
            raise ValueError("invalid staged_lifted_envelope_blob_uri")
        if self.lifted_envelope_sha256 is not None and not _HEX64_RE.match(self.lifted_envelope_sha256):
            raise ValueError("lifted_envelope_sha256 must be 64 lower-hex")
        _require_tz_aware(self.validity_expires_at_utc, "validity_expires_at_utc")


@dataclass(frozen=True, slots=True)
class FrozenQuoteIssuanceReceipt:
    """Returned after atomic Stage S7 -> S8 WORM snapshot + outbox seal."""

    snapshot_id: UUID
    quote_case_uuid: UUID
    revision_label: str
    committed_turn_seq: int
    v_live_sealed: CompositeVersionVector
    reproducibility_vector_sha256: str
    worm_chain_sha256: str
    notary_key_id: str
    committed_wal_lsn: str
    outbox_event_id: UUID
    issued_at_utc: datetime

    def __post_init__(self) -> None:
        if not _REV_LABEL_RE.match(self.revision_label):
            raise ValueError("invalid revision_label")
        _require_strict_int(self.committed_turn_seq, "committed_turn_seq", 1)
        if not _HEX64_RE.match(self.reproducibility_vector_sha256):
            raise ValueError("reproducibility_vector_sha256 must be 64 lower-hex")
        if not _HEX64_RE.match(self.worm_chain_sha256):
            raise ValueError("worm_chain_sha256 must be 64 lower-hex")
        WalLsn.parse(self.committed_wal_lsn)
        _require_tz_aware(self.issued_at_utc, "issued_at_utc")


@runtime_checkable
class DemandQuoteCaseRepositoryPort(Protocol):
    """Canonical async PG16 repository port for 030/035/040/060 quote turns & frozen S8 issuance (D-00 § 11.3)."""

    async def create_or_import_case_async(
        self,
        *,
        tenant_id: TenantId,
        case_record: QuoteCaseCreationRecord,
        initial_revision: QuoteRevisionSeedRecord,
    ) -> QuoteCaseHeadReceipt: ...

    async def load_case_for_turn_async(
        self,
        *,
        tenant_id: TenantId,
        quote_case_uuid: UUID,
        revision_label: str,
        min_wal_lsn: str | None = None,
    ) -> LoadedQuoteTurnSnapshot | None: ...

    async def commit_copilot_turn_cas_async(
        self,
        *,
        tenant_id: TenantId,
        quote_case_uuid: UUID,
        revision_label: str,
        expected_v_live: CompositeVersionVector,
        expected_turn_seq: int,
        lease_token: int,
        updated_sub_aggregates: UpdatedQuoteSubAggregates,
        glassbox_envelope: TurnGlassboxEnvelope,
        idempotency_key: str,
    ) -> CommittedTurnReceipt: ...

    async def commit_frozen_quote_issuance_async(
        self,
        *,
        tenant_id: TenantId,
        quote_case_uuid: UUID,
        revision_label: str,
        expected_v_live: CompositeVersionVector,
        expected_turn_seq: int,
        expected_preemption_epoch: int,
        client_view_lsn: str,
        notary_grant: GuardrailCommitGrant,
        notary_key_id: str,
        frozen_snapshot: FrozenQuoteSnapshot,
        reproducibility_vector: CryptographicReproducibilityVector,
        pinned_activation_seq: int,
        glassbox_envelope: TurnGlassboxEnvelope,
        outbox_render_request: ProposalRenderOutboxRequest,
        idempotency_key: str,
        claim_check_overflow: ClaimCheckOverflowReceipt | None = None,
    ) -> FrozenQuoteIssuanceReceipt: ...

    async def load_frozen_quote_issuance_receipt_ro_async(
        self,
        *,
        tenant_id: TenantId,
        quote_case_uuid: UUID,
        revision_label: str,
        committed_turn_seq: int,
        outbox_event_type: str,
    ) -> FrozenQuoteIssuanceReceipt | None:
        """Receipt of the issuance that froze this revision, or None if it is not frozen.

        A revision is frozen at most once, so the frozen snapshot identifies the issuance.
        `committed_turn_seq` is echoed in the receipt because the snapshot row does not carry it.
        """
        ...


@runtime_checkable
class DemandWormReplayRepositoryPort(Protocol):
    """Read-only driven port hydrating 040 10-Tuple snapshots & Notary keys for Mode A1 < 35ms replay (GAP-07)."""

    async def load_frozen_snapshot_for_replay_ro_async(
        self,
        *,
        tenant_id: TenantId,
        quote_case_uuid: UUID,
        revision_label: str,
    ) -> tuple[
        CryptographicReproducibilityVector,
        str,
        NotaryPublicKeyRecord,
        tuple[PostCommitRevokeNotice, ...],
        FrozenSnapshotChainLink | None,
    ] | None: ...


__all__: tuple[str, ...] = (
    "CommittedTurnReceipt",
    "DemandQuoteCaseRepositoryPort",
    "DemandWormReplayRepositoryPort",
    "FrozenQuoteIssuanceReceipt",
    "LoadedQuoteTurnSnapshot",
    "ManualSandboxDraftLookupPort",
    "ManualSandboxDraftPromotionRef",
    "ProposalRenderOutboxRequest",
    "QuoteCaseCreationRecord",
    "QuoteCaseHeadReceipt",
    "QuoteRevisionSeedRecord",
    "UpdatedQuoteSubAggregates",
)

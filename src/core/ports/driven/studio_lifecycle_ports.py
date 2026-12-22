"""Ring 3A Driven Ports for Socio-Technical Catalog Studio & Three-Lane Lifecycle (`Q-SS-23..28`).

Pure Python 3.12 Typing Protocols (`0` SDK imports, `0` floats, `0` `Any`).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol, runtime_checkable
from uuid import UUID

from src.core.contexts.catalog_stewardship.ingestion.corpus_triage_policy import (
    ArtifactTriageDigestInput,
    SourceTriageProposal,
    StewardTriageReproposalResult,
)
from src.core.contexts.catalog_stewardship.studio_curation.reference_pack_policy import (
    ClientReferencePackEnvelope,
)
from src.core.contexts.catalog_stewardship.studio_curation.steward_rule_studio import (
    RuleSentencePillProjection,
)
from src.core.shared_kernel.identity_and_governance import (
    ActorSignatureAttestation,
    BuildSafetyMutationProfile,
)
from src.core.shared_kernel.primitives import JsonObject
from src.core.shared_kernel.supply.supply_advisory_contracts import (
    AdvisoryActorRole,
    CopilotAdvisoryAuditRecord,
    SupplyAdvisoryMode,
    SupplyAdvisoryResponseDto,
)
from src.core.shared_kernel.supply.supply_overlay_and_studio_contracts import (
    FeedbackInboxTriageRequestDto,
    FeedbackNoteTriageStatus,
    OverlayRebaseReceiptDto,
    OverlayRebaseVerdict,
)
from src.core.shared_kernel.supply.supply_port_detox_contracts import StudioOverviewDto


@runtime_checkable
class ClientReferencePackProjectorPort(Protocol):
    """Projects active `Epoch Theta_k` into a `<= 280 KiB` gzipped `Weak-ETag` RAM bundle (`Q-SS-23`)."""

    async def get_or_build_active_reference_pack(
        self,
        tenant_id: UUID,
        *,
        if_none_match_etag: str | None = None,
    ) -> tuple[bool, ClientReferencePackEnvelope, JsonObject | None]: ...


@runtime_checkable
class StewardRuleCopilotPort(Protocol):
    """Driven Port routed strictly to batch pool (`Q-SS-25`)."""

    async def draft_pills_from_natural_language(
        self,
        *,
        tenant_id: UUID,
        family_code: str,
        plain_english_instruction: str,
        closed_slot_domains: Mapping[str, Sequence[str]],
        allowed_numeric_vars: Mapping[str, str],
        w3c_traceparent: str | None = None,
    ) -> RuleSentencePillProjection: ...


@runtime_checkable
class SupplyGlassboxAdvisoryPort(Protocol):
    """Driven Port (studio_lifecycle_ports.py; swappable_adapter_ports #22): 75% Dual-Role Copilot."""

    async def answer_grounded_advisory_async(
        self,
        *,
        tenant_id: UUID,
        actor_role: AdvisoryActorRole | str,
        advisory_mode: SupplyAdvisoryMode,
        family_code: str | None,
        question_text: str,
        hydrated_anchor_context_json: str,
        hydrated_normative_pack_json: str,
        w3c_traceparent: str | None = None,
    ) -> SupplyAdvisoryResponseDto: ...

    async def propose_steward_triage_reproposal_async(
        self,
        *,
        tenant_id: UUID,
        job_id: UUID,
        digest: ArtifactTriageDigestInput,
        current_proposal: SourceTriageProposal | None,
        steward_instruction: str,
        w3c_traceparent: str | None = None,
    ) -> StewardTriageReproposalResult: ...


@runtime_checkable
class ManualQuoteDraftBridgePort(Protocol):
    """Hydrates Reference Desk Scratchpad Cart items into Quotation Workbench drafts in `< 50 ms`."""

    async def create_manual_draft_from_reference_cart(
        self,
        *,
        tenant_id: UUID,
        engineer_entra_oid: UUID,
        root_enquiry_id: str,
        line_items: Sequence[JsonObject],
        market_channel_code: str | None = None,
        consultant_profile_id: UUID | None = None,
        buyer_account_profile_id: UUID | None = None,
    ) -> JsonObject: ...

    async def record_quote_override_and_settle_stage(
        self,
        *,
        tenant_id: UUID,
        draft_quote_id: UUID,
        engineer_entra_oid: UUID,
        override_payload: JsonObject,
        target_stage: str,
    ) -> JsonObject: ...


@runtime_checkable
class CatalogStudioRepositoryPort(Protocol):
    """Driven Port: Persists rule overlays, safety countersigns, nominations, manual drafts, and 3-Lane seals."""

    async def stage_steward_rule_overlay(
        self,
        *,
        tenant_id: UUID,
        proposer_entra_oid: UUID,
        pill_projection: RuleSentencePillProjection,
        authored_via_mode: str,
        human_witness_confirmed: bool,
        resolved_clause_ticket_id: UUID | None = None,
    ) -> JsonObject: ...

    async def countersign_pending_safety_overlay(
        self,
        *,
        tenant_id: UUID,
        overlay_id: UUID,
        safety_countersigner_entra_oid: UUID,
        safety_auth_age_seconds: int,
    ) -> JsonObject: ...

    async def list_rule_overlays(
        self,
        tenant_id: UUID,
        *,
        status_filter: str | None = None,
    ) -> tuple[JsonObject, ...]: ...

    async def save_manual_quote_draft(
        self,
        tenant_id: UUID,
        *,
        draft_payload: JsonObject,
    ) -> JsonObject: ...

    async def list_manual_quote_drafts(
        self,
        tenant_id: UUID,
        *,
        mask_commercial_overrides: bool = False,
    ) -> tuple[JsonObject, ...]: ...

    async def update_manual_quote_draft_override(
        self,
        tenant_id: UUID,
        *,
        draft_quote_id: UUID,
        engineer_entra_oid: UUID,
        override_payload: JsonObject,
        target_stage: str,
    ) -> JsonObject: ...

    async def list_override_nominations(
        self,
        tenant_id: UUID,
    ) -> tuple[JsonObject, ...]: ...

    async def save_promoted_nomination(
        self,
        tenant_id: UUID,
        *,
        actor_oid: UUID,
        nomination_id: UUID,
        target_scope: str,
        partner_code: str | None = None,
        slot_overrides: Mapping[str, str] | None = None,
    ) -> JsonObject: ...

    async def record_catalog_feedback_note(
        self,
        tenant_id: UUID,
        *,
        actor_oid: UUID,
        family_code: str,
        feedback_kind: str,
        note_summary: str,
        deep_link_state_hash: str | None = None,
    ) -> JsonObject: ...

    async def list_catalog_feedback_notes(
        self,
        tenant_id: UUID,
    ) -> tuple[JsonObject, ...]: ...

    async def record_three_lane_epoch_transition(
        self,
        tenant_id: UUID,
        *,
        mutation_profile: BuildSafetyMutationProfile,
        proposer_attestation: ActorSignatureAttestation | None,
        safety_countersigner_attestation: ActorSignatureAttestation | None,
        seal_event_kind: str,
        in_flight_quote_mode: str,
        transition_payload: JsonObject,
    ) -> JsonObject: ...

    async def load_studio_governance_snapshot(
        self,
        tenant_id: UUID,
    ) -> JsonObject: ...

    async def load_studio_governance_snapshot_typed_async(
        self,
        tenant_id: UUID,
    ) -> StudioOverviewDto: ...

    async def save_overlay_rebase_receipts_async(
        self,
        tenant_id: UUID,
        *,
        receipts: Sequence[OverlayRebaseReceiptDto],
    ) -> int: ...

    async def list_overlay_rebase_receipts_async(
        self,
        tenant_id: UUID,
        *,
        build_id: UUID,
        verdict_filter: OverlayRebaseVerdict | None = None,
    ) -> tuple[OverlayRebaseReceiptDto, ...]: ...

    async def triage_feedback_note_to_overlay_async(
        self,
        *,
        request: FeedbackInboxTriageRequestDto,
        resolved_overlay_id: UUID | None,
        new_triage_status: FeedbackNoteTriageStatus,
    ) -> FeedbackNoteTriageStatus: ...

    async def mark_compiler_diagnostic_proposal_accepted_async(
        self,
        *,
        tenant_id: UUID,
        proposal_id: UUID,
        expected_family_epoch: int,
        resolved_overlay_id: UUID,
    ) -> bool: ...

    async def get_active_epoch_binding_async(
        self,
        tenant_id: UUID,
    ) -> tuple[str, int]: ...

    async def load_advisory_quota_window_usage_async(
        self,
        tenant_id: UUID,
        *,
        window_seconds: int = 60,
    ) -> tuple[int, int]: ...

    async def append_advisory_audit_event_async(
        self,
        *,
        record: CopilotAdvisoryAuditRecord,
    ) -> str: ...


@runtime_checkable
class SyncCatalogProjectionProviderPort(Protocol):
    """Canonical driven protocol replacing rogue `_SyncCatalogProjectionProvider` in `catalog_studio_use_case.py` (`BUG-20`)."""

    def get_cached_studio_catalog_projection(
        self,
        tenant_id: UUID,
    ) -> Mapping[str, object]: ...


@dataclass(frozen=True, slots=True)
class FeedbackFixPreviewRecord:
    """Shared-store durable feedback-fix dry-run preview record (`BUG-28`)."""

    preview_id: UUID
    tenant_id: UUID
    feedback_note_id: UUID
    family_code: str
    proposed_rule_summary: str
    preview_sha256: str
    requires_safety_countersign: bool
    created_at_utc: datetime


@runtime_checkable
class FeedbackFixPreviewStorePort(Protocol):
    """Driven Port persisting feedback-fix previews in shared storage (`BUG-28`)."""

    async def save_feedback_fix_preview_async(
        self,
        *,
        record: FeedbackFixPreviewRecord,
    ) -> FeedbackFixPreviewRecord: ...

    async def get_feedback_fix_preview_ro_async(
        self,
        *,
        tenant_id: UUID,
        preview_id: UUID,
    ) -> FeedbackFixPreviewRecord | None: ...


__all__: tuple[str, ...] = (
    "CatalogStudioRepositoryPort",
    "ClientReferencePackProjectorPort",
    "FeedbackFixPreviewRecord",
    "FeedbackFixPreviewStorePort",
    "ManualQuoteDraftBridgePort",
    "StewardRuleCopilotPort",
    "SupplyGlassboxAdvisoryPort",
    "SyncCatalogProjectionProviderPort",
)

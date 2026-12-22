"""Ring 3A Driven Port for the Independent Cross-Architecture Clean-Room Blind-Spot Safety Critic (`Q-DS-15`).

Pure Python 3.12 Protocol and frozen DTOs (`0` external SDKs, `0` floats, `0` `Any`, `0` mutable fields).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, runtime_checkable
from uuid import UUID

from src.core.shared_kernel.demand.demand_glassbox_models import (
    BlindSpotProbeCode,
    BlindSpotRadarItem,
    PhysicsProofWitness,
    SpatialEvidenceCitation,
)


@dataclass(frozen=True, slots=True)
class CleanRoomGroupSummary:
    """Type-stripped candidate group summary (zero upstream chain-of-thought or rationale prose)."""

    spec_group_id: str
    family_code: str
    selected_model_code: str
    tag_numbers: tuple[str, ...]
    resolved_slot_pairs: tuple[tuple[str, str], ...]
    physics_proofs: tuple[PhysicsProofWitness, ...]
    evidence_citations: tuple[SpatialEvidenceCitation, ...]
    governing_lead_time_tier: str
    country_of_origin_iso2: str | None


@dataclass(frozen=True, slots=True)
class CleanRoomQuoteCriticInput:
    """Strict clean-room input to the independent safety and blind-spot critic."""

    tenant_id: UUID
    quote_case_uuid: UUID
    revision_label: str
    pinned_epoch_sha256: str
    extractor_model_family_lineage: str
    admitted_artifact_labels: tuple[str, ...]
    unscanned_or_low_conf_page_refs: tuple[str, ...]
    unmapped_buyer_note_snippets: tuple[str, ...]
    gtc_commercial_tray_summaries: tuple[str, ...]
    candidate_groups: tuple[CleanRoomGroupSummary, ...]


@dataclass(frozen=True, slots=True)
class CleanRoomCriticVerdict:
    """Read-only verdict composed with terms_policy_evaluator inside commercial_terms_risk (sole v_terms owner)."""

    critic_model_family_lineage: str
    critic_deployment_name: str
    probes_executed: tuple[BlindSpotProbeCode, ...]
    radar_items: tuple[BlindSpotRadarItem, ...]
    requires_engineer_red_hold: bool
    delivery_term_note: str
    inspection_note: str
    commercial_handoff_flags: tuple[str, ...]


@runtime_checkable
class BlindSpotSafetyCriticPort(Protocol):
    """Driven port for the independent cross-architecture clean-room critic (read-only input to v_terms)."""

    async def evaluate_clean_room_blind_spots_async(
        self,
        critic_input: CleanRoomQuoteCriticInput,
    ) -> CleanRoomCriticVerdict: ...


__all__: tuple[str, ...] = (
    "BlindSpotSafetyCriticPort",
    "CleanRoomCriticVerdict",
    "CleanRoomGroupSummary",
    "CleanRoomQuoteCriticInput",
)

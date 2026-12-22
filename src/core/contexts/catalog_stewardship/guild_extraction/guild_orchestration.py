"""Pure Core Hexagon 5-Step Guild Checkpoint Planner & Clean-Room S3->S4 Projector (`Q-SS-20`).

Coordinates (`RULE-03`):
- [Row 3: System of State & Flow + Row 5: System of Compliance x Col 1: Pure Python 3.12 Stdlib]
- Is It a Sidecar?: NO (`0` external SDKs, `0` LangGraph/Temporal imports, `0` floats, `0` tenant/domain strings).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
import json
from uuid import UUID

from src.core.shared_kernel.supply.supply_guild_contracts import (
    StaleLeaseFencedError as StaleLeaseFencedError,
)

MAX_INLINE_STEP_SUMMARY_BYTES: int = 16_384
MAX_AGENT4_CEGAR_TURNS: int = 3
PARALLEL_VISION_SEMAPHORE_LIMIT: int = 3


class GuildStepCode(StrEnum):
    S0_SIEVE = "S0_SIEVE"
    S1_VISION_2A_2B = "S1_VISION_2A_2B"
    S2_GRAMMAR_AGENT_3 = "S2_GRAMMAR_AGENT_3"
    S3_COMPILER_AGENT_4 = "S3_COMPILER_AGENT_4"
    S4_CRITIC_AGENT_5 = "S4_CRITIC_AGENT_5"


CANONICAL_GUILD_STEP_ORDER: tuple[GuildStepCode, ...] = (
    GuildStepCode.S0_SIEVE,
    GuildStepCode.S1_VISION_2A_2B,
    GuildStepCode.S2_GRAMMAR_AGENT_3,
    GuildStepCode.S3_COMPILER_AGENT_4,
    GuildStepCode.S4_CRITIC_AGENT_5,
)


class GuildStepStatus(StrEnum):
    COMPLETED = "COMPLETED"
    SKIPPED_NOT_APPLICABLE = "SKIPPED_NOT_APPLICABLE"
    QUARANTINED_STEP_FALLBACK = "QUARANTINED_STEP_FALLBACK"


@dataclass(frozen=True, slots=True)
class SliceGuildStepCheckpoint:
    tenant_id: UUID
    slice_id: UUID
    extraction_gen: int
    family_epoch: int
    step_code: GuildStepCode
    step_status: GuildStepStatus
    claim_check_blob_uri: str | None
    blob_payload_sha256: str | None
    cegar_turns_used: int
    fenced_by_lease_token: int
    step_summary: Mapping[str, object] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.step_summary is None:
            object.__setattr__(self, "step_summary", {})
        encoded_len = len(json.dumps(dict(self.step_summary), sort_keys=True).encode("utf-8"))
        if encoded_len > MAX_INLINE_STEP_SUMMARY_BYTES:
            raise ValueError(
                f"Step summary exceeds 16 KB Claim-Check ceiling ({encoded_len} > {MAX_INLINE_STEP_SUMMARY_BYTES})"
            )

    def to_dict(self) -> dict[str, object]:
        return {
            "tenant_id": str(self.tenant_id),
            "slice_id": str(self.slice_id),
            "extraction_gen": self.extraction_gen,
            "family_epoch": self.family_epoch,
            "step_code": self.step_code.value,
            "step_status": self.step_status.value,
            "claim_check_blob_uri": self.claim_check_blob_uri,
            "blob_payload_sha256": self.blob_payload_sha256,
            "cegar_turns_used": self.cegar_turns_used,
            "fenced_by_lease_token": self.fenced_by_lease_token,
            "step_summary": dict(self.step_summary),
        }


@dataclass(frozen=True, slots=True)
class SafetyTargetCoordinateRef:
    """Value-free coordinate pointer for Agent 5 (physically omits Agent 4's extracted numbers!)."""

    claim_id: UUID
    safety_domain: str
    target_ast_path: str
    unit_index: int
    row_header_anchor_id: UUID | None
    col_header_anchor_id: UUID | None
    target_cell_anchor_id: UUID
    linked_footnote_anchor_ids: tuple[UUID, ...]


@dataclass(frozen=True, slots=True)
class Step4CriticInput:
    """Compile-time non-interference envelope: ZERO fields for Agent 2A/3/4 numeric values, units or whitelists."""

    tenant_id: UUID
    slice_id: UUID
    extraction_gen: int
    all_slice_unit_indices: tuple[int, ...]
    safety_targets: tuple[SafetyTargetCoordinateRef, ...]
    escape_clause_anchor_ids: tuple[tuple[str, UUID, bool], ...] = ()


@dataclass(frozen=True, slots=True)
class CandidateSafetyClaimWithCoordinate:
    """Internal Step-S3 output carrying both Agent 4's value AND spatial provenance."""

    claim_id: UUID
    safety_domain: str
    target_ast_path: str
    extracted_value_repr: str
    extracted_unit_or_basis: str
    unit_index: int
    row_header_anchor_id: UUID | None
    col_header_anchor_id: UUID | None
    target_cell_anchor_id: UUID
    linked_footnote_anchor_ids: tuple[UUID, ...]


def plan_remaining_guild_steps(
    existing_checkpoints: tuple[SliceGuildStepCheckpoint, ...],
    *,
    c_tier: str,
    reordered_only: bool,
) -> tuple[GuildStepCode, ...]:
    """Pure crash-resume planner: skips completed steps and short-circuits C4 / reordered_only at Rs. 0."""
    c_up = c_tier.strip().upper()
    if c_up in ("C4", "C4_MARKET_COMPENDIUM", "TIER_C4_OVERVIEW_COMPENDIUM") or reordered_only:
        return ()
    done = {
        cp.step_code
        for cp in existing_checkpoints
        if cp.step_status in (GuildStepStatus.COMPLETED, GuildStepStatus.SKIPPED_NOT_APPLICABLE)
    }
    return tuple(step for step in CANONICAL_GUILD_STEP_ORDER if step not in done)


def project_clean_room_critic_targets(
    *,
    tenant_id: UUID,
    slice_id: UUID,
    extraction_gen: int,
    all_slice_unit_indices: tuple[int, ...],
    s3_candidate_claims: tuple[CandidateSafetyClaimWithCoordinate, ...],
    escape_clause_anchor_ids: tuple[tuple[str, UUID, bool], ...] = (),
) -> Step4CriticInput:
    """Pure epistemic firewall stripping 100% of Agent 4's extracted numbers/units prior to Step S4."""
    targets = tuple(
        SafetyTargetCoordinateRef(
            claim_id=c.claim_id,
            safety_domain=c.safety_domain,
            target_ast_path=c.target_ast_path,
            unit_index=c.unit_index,
            row_header_anchor_id=c.row_header_anchor_id,
            col_header_anchor_id=c.col_header_anchor_id,
            target_cell_anchor_id=c.target_cell_anchor_id,
            linked_footnote_anchor_ids=c.linked_footnote_anchor_ids,
        )
        for c in s3_candidate_claims
    )
    return Step4CriticInput(
        tenant_id=tenant_id,
        slice_id=slice_id,
        extraction_gen=extraction_gen,
        all_slice_unit_indices=all_slice_unit_indices,
        safety_targets=targets,
        escape_clause_anchor_ids=escape_clause_anchor_ids,
    )

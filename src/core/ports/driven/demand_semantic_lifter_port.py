"""Ring 3A Driven Port for Neuro-Symbolic Semantic Slot Lifting over BP_1 Attention Frames (`D-00 § 11.3` / `D-05`).

Pure Python 3.12 Protocol, StrEnum, and frozen DTO (`0` external SDKs, `0` floats, `0` `Any`, `0` mutable fields).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
import re
from typing import Protocol, runtime_checkable
from uuid import UUID

from src.core.ports.driven.deontic_compliance_ports import LiftedRequirementSlotProposal
from src.core.shared_kernel.lyapunov_and_attention_contracts import FourZoneAttentionFrame
from src.core.shared_kernel.primitives import TenantId

_HEX64_RE = re.compile(r"\A[0-9a-f]{64}\Z", re.ASCII)


class SemanticComputeTier(StrEnum):
    """Three-tier neuro-symbolic lifting cascade (Tier A Rs. 0 -> Tier B mini -> Tier C frontier)."""

    TIER_A_DETERMINISTIC_SYMBOLIC = "TIER_A_DETERMINISTIC_SYMBOLIC"
    TIER_B_FAST_MINI_FOUNDRY = "TIER_B_FAST_MINI_FOUNDRY"
    TIER_C_FRONTIER_REASONING_FOUNDRY = "TIER_C_FRONTIER_REASONING_FOUNDRY"


@dataclass(frozen=True, slots=True)
class LiftedSpecGroupBatchReceipt:
    """Immutable receipt returned by DemandSemanticLifterPort over a BP_1-pinned FourZoneAttentionFrame."""

    tranche_lease_id: UUID
    compute_tier: SemanticComputeTier
    bp1_prefix_sha256: str
    proposals: tuple[LiftedRequirementSlotProposal, ...]
    wald_short_circuit_halted: bool
    prompt_tokens_cached: int
    prompt_tokens_uncached: int
    completion_tokens: int
    settled_micro_inr: int
    deployment_name: str

    def __post_init__(self) -> None:
        if not _HEX64_RE.match(self.bp1_prefix_sha256):
            raise ValueError("bp1_prefix_sha256 must be 64 lower-hex")
        for nm, val in (
            ("prompt_tokens_cached", self.prompt_tokens_cached),
            ("prompt_tokens_uncached", self.prompt_tokens_uncached),
            ("completion_tokens", self.completion_tokens),
            ("settled_micro_inr", self.settled_micro_inr),
        ):
            if not isinstance(val, int) or isinstance(val, bool) or val < 0:
                raise ValueError(f"{nm} must be strict non-negative int")
        if self.wald_short_circuit_halted and self.settled_micro_inr != 0:
            raise ValueError("Wald short-circuit halt must settle at Rs. 0.00 (0 micro-INR)")


@runtime_checkable
class DemandSemanticLifterPort(Protocol):
    """Swappable driven port (Manifest 16) lifting ambiguous spec groups via BP_1 FourZoneAttentionFrame (D-00 § 11.3)."""

    async def lift_ambiguous_spec_groups_async(
        self,
        *,
        tenant_id: TenantId,
        attention_frame_zones: FourZoneAttentionFrame,
        compute_tier: SemanticComputeTier,
        tranche_lease_id: UUID,
    ) -> LiftedSpecGroupBatchReceipt: ...


__all__: tuple[str, ...] = (
    "DemandSemanticLifterPort",
    "LiftedSpecGroupBatchReceipt",
    "SemanticComputeTier",
)

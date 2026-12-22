"""Pure Core Hexagon contracts for Reference Desk & Steward Studio (`reference_pack_policy.py`).

Coordinates (`RULE-03`):
- [Row 2: System of Intelligence + Row 5: System of Compliance x Col 1: Pure Python 3.12 Symbolic Kernel]
- Is It a Sidecar?: NO (`0` SDKs, `0` IEEE-754 floats, `0` tenant/domain literals — `FG-01` & `FG-09`).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
import re
from uuid import UUID

from src.core.shared_kernel.supply.supply_overlay_and_studio_contracts import (
    SupplyStudioViewLane as SupplyStudioViewLane,
)
from src.core.shared_kernel.supply.supply_vertical_pack_contracts import (
    AdaptiveProgressivePanelDescriptor as AdaptiveProgressivePanelDescriptor,
)

MAX_CLIENT_REFERENCE_PACK_GZIP_BYTES: int = 286_720  # 280 KiB ceiling for <2ms Reference Desk RAM load
_FORMAL_OFFER_SERIAL_RE = re.compile(r"\b[A-Z]{2,8}/\d{2,4}(?:[-/]\d{2,4})?/[A-Z0-9-]+", re.IGNORECASE)

# Explicit ARB-S2-02 single-owner compatibility alias (retires conflicting MODE_5A/5B/5C enum).
CatalogStudioViewMode = SupplyStudioViewLane


class ProgressiveDisclosureDepth(StrEnum):
    L0_CALM_SURFACE = "L0_CALM_SURFACE"
    L1_CONTEXTUAL_PROOF_DRAWER = "L1_CONTEXTUAL_PROOF_DRAWER"
    L2_DEEP_ENGINEERING_POWER = "L2_DEEP_ENGINEERING_POWER"


class StewardStudioTopView(StrEnum):
    VIEW_1_PRIORITY_ACTION_INBOX = "VIEW_1_PRIORITY_ACTION_INBOX"
    VIEW_2_CATALOG_ATLAS_AND_POLICIES = "VIEW_2_CATALOG_ATLAS_AND_POLICIES"
    VIEW_3_RELEASE_AND_CANARY_BAR = "VIEW_3_RELEASE_AND_CANARY_BAR"


class InboxQueueLane(StrEnum):
    SAFETY_APPROVER_RED_QUEUE = "SAFETY_APPROVER_RED_QUEUE"
    CATALOG_STEWARD_AMBER_QUEUE = "CATALOG_STEWARD_AMBER_QUEUE"
    FOLDED_AUTO_VERIFIED_GREEN_DRAWER = "FOLDED_AUTO_VERIFIED_GREEN_DRAWER"


@dataclass(frozen=True, slots=True)
class ClientReferencePackEnvelope:
    """Read-only ETag-cached active-epoch bundle (`<= 280 KiB` gzipped; `0` prices, `0` holdout cases)."""

    tenant_id: UUID
    active_epoch_seq: int
    merkle_root_sha256: str
    contains_commercial_rates: bool
    contains_holdout_eval_cases: bool
    payload_gzip_bytes_len: int

    @property
    def weak_etag(self) -> str:
        return f'W/"{self.merkle_root_sha256}"'

    def verify_firewall(self) -> None:
        if self.contains_commercial_rates:
            raise ValueError("CLIENT_REFERENCE_PACK_WALL1_VIOLATION: commercial rates forbidden in v1.")
        if self.contains_holdout_eval_cases:
            raise ValueError("CLIENT_REFERENCE_PACK_WALL5_VIOLATION: masked holdout eval leak forbidden.")
        if self.payload_gzip_bytes_len > MAX_CLIENT_REFERENCE_PACK_GZIP_BYTES:
            raise ValueError(
                f"CLIENT_REFERENCE_PACK_SIZE_EXCEEDED: {self.payload_gzip_bytes_len} > "
                f"{MAX_CLIENT_REFERENCE_PACK_GZIP_BYTES} bytes."
            )


def evaluate_adaptive_progressive_panels(
    *,
    panel_descriptors: Sequence[AdaptiveProgressivePanelDescriptor],
    family_declared_policy_attributes: Mapping[str, tuple[str, ...]],
) -> tuple[AdaptiveProgressivePanelDescriptor, ...]:
    """Evaluates data-only Stratum-beta panel activation predicates (`0` vertical booleans in core)."""
    active: list[AdaptiveProgressivePanelDescriptor] = []
    for descriptor in panel_descriptors:
        observed_values = family_declared_policy_attributes.get(
            descriptor.activation_attribute_key,
            (),
        )
        if any(val in descriptor.activation_expected_values for val in observed_values):
            active.append(descriptor)
    return tuple(active)


def build_watermarked_reference_snippet(
    *,
    merkle_root_sha256: str,
    verdict_level: str,
    solved_model_summary: str,
    cited_brochure_pages: tuple[str, ...],
    forbidden_stationery_tokens: Sequence[str] = (),
) -> str:
    """Shadow-Offer WORM Firewall: blocks RED / unverified abstention copy & stamps non-commercial reference watermark."""
    verdict_up = verdict_level.strip().upper()
    if verdict_up in ("RED", "RED_VETO"):
        raise ValueError("SHADOW_OFFER_SAFETY_BLOCK: Cannot copy RED-vetoed configuration from Reference Desk.")
    if verdict_up == "CALIBRATED_AMBER_ABSTAIN":
        raise ValueError(
            "SHADOW_OFFER_ABSTENTION_BLOCK: Cannot copy unverified abstention; clarify duty or family first."
        )
    summary_up = solved_model_summary.upper()
    if _FORMAL_OFFER_SERIAL_RE.search(solved_model_summary) or any(
        tok.upper() in summary_up for tok in forbidden_stationery_tokens if tok
    ):
        raise ValueError("SHADOW_OFFER_WORM_BLOCK: Official offer serials require governed formal quote issuance.")

    epoch_short = merkle_root_sha256[:12]
    cites = ", ".join(cited_brochure_pages) if cited_brochure_pages else "Sealed Epoch AST"
    return (
        f"[ENGINEERING REFERENCE CHECK ONLY — NOT A FORMAL COMMERCIAL OFFER | Epoch {epoch_short}]\n"
        f"{solved_model_summary.strip()}\n"
        f"Provenance: {cites} | Use 'Create Official Draft Quote' to issue governed WORM documents."
    )

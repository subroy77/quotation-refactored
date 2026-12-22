"""Ring 2 Bounded Context: Catalog Stewardship Aggregate Roots (`ontology_and_morphology/aggregates.py`).

Immutable DDD Aggregate Roots governing Salsa rolling compilation builds, sealed Merkle catalog epochs,
masked canary promotions, and 3-lane steward rule overlays (`0` floats, `0` sibling-context imports).
"""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from src.core.shared_kernel.identity_and_governance import GovernanceLane
from src.core.shared_kernel.primitives import TenantId


@dataclass(frozen=True, slots=True)
class CompilationBuildAggregate:
    """Rolling Salsa Catalog Compilation Build Aggregate Root (`build_id`)."""

    build_id: UUID
    tenant_id: TenantId
    build_state: str
    extractor_consumer_group: str
    compiled_family_codes: tuple[str, ...] = ()
    gate_g2_verified_count: int = 0
    oem_tuple_row_count: int = 0
    open_red_conflict_count: int = 0
    pending_outbox_count: int = 0
    pending_dirty_family_count: int = 0
    progress_seq: int = 0
    active_epoch_code: str | None = None
    active_epoch_merkle_root: str | None = None

    @property
    def is_ready_for_seal(self) -> bool:
        return (
            self.open_red_conflict_count == 0
            and self.pending_outbox_count == 0
            and self.pending_dirty_family_count == 0
            and len(self.compiled_family_codes) > 0
        )


@dataclass(frozen=True, slots=True)
class CatalogEpochAggregate:
    """Sealed Bitemporal Merkle Catalog Cartridge Epoch Aggregate Root (`epoch_id` / `Theta_k`)."""

    epoch_id: UUID
    tenant_id: TenantId
    epoch_code: str
    activation_seq: int
    merkle_root_sha256: str
    bundle_sha256: str
    lifecycle_state: str
    promoted_family_codes: tuple[str, ...] = ()
    governance_lane: GovernanceLane = GovernanceLane.LANE_1_ROUTINE_STEWARD_1KEY
    worm_event_id: UUID | None = None


@dataclass(frozen=True, slots=True)
class CanaryPromotionAggregate:
    """Airlocked Canary Evaluation & Promotion Gate Aggregate Root."""

    canary_id: UUID
    tenant_id: TenantId
    candidate_build_id: UUID
    baseline_epoch_id: UUID | None
    canary_mode: str
    dev55_delta_bps: int
    masked_holdout_delta_bps: int
    candidate_safety_violations: int
    gate_passed: bool
    block_reasons: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class StewardOverlayAggregate:
    """Steward Rule Overlay Aggregate Root (`PENDING_SAFETY_COUNTERSIGN -> ACTIVE`)."""

    overlay_id: UUID
    tenant_id: TenantId
    family_code: str
    variant_partition_key: str
    rule_code: str
    lifecycle_status: str
    proposer_entra_oid: UUID
    requires_lane2_safety_countersign: bool = False
    safety_countersigner_entra_oid: UUID | None = None

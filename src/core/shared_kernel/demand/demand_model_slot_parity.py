"""Ring 0 Shared Kernel Demand Live 75% Pool Model Slot Parity Contracts (`Q-DS-48`).

Pure Python stdlib frozen value objects and verifier (`0` upward imports, `0` floats, `0` `Any`, `0` math).
"""

from __future__ import annotations

from dataclasses import dataclass

REQUIRED_DEMAND_LIVE_SLOT_CODES: frozenset[str] = frozenset(
    {
        "SLOT_1_FAST_INTAKE_TRIAGE",
        "SLOT_2_FRONTIER_VISION_PRIMARY",
        "SLOT_3_FRONTIER_GRAMMAR_PRIMARY",
        "SLOT_5_ORTHOGONAL_CLEAN_ROOM_CRITIC",
        "SLOT_EMBEDDING_INDEX_1536D",
    }
)

ALLOWED_INDIA_CONFIDENTIAL_SKUS: frozenset[str] = frozenset(
    {
        "REGIONAL_STANDARD",
        "REGIONAL_PROVISIONED",
        "LOCAL_AIRGAPPED_WEIGHTS",
    }
)


@dataclass(frozen=True, slots=True)
class DemandLivePoolSlotParitySpec:
    """Single canonical Demand Live 75% pool slot descriptor verified at startup, reads & CI."""

    plane_quota_pool: str
    logical_slot_code: str
    provider_vendor: str
    azure_region: str
    azure_geography: str
    deployment_sku: str
    deployment_name: str
    model_family_lineage: str
    pinned_model_version: str
    tpm_quota_limit: int
    rate_card_id: str
    embedding_dimensions: int | None = None


def verify_demand_live_pool_slot_parity(
    bindings: tuple[DemandLivePoolSlotParitySpec, ...],
) -> tuple[str, ...]:
    """Proves DEMAND_LIVE_75PCT_POOL has all 5 required slots, India residency, frontier vision & orthogonal critic."""
    demand_by_slot: dict[str, DemandLivePoolSlotParitySpec] = {}
    for spec in bindings:
        if spec.plane_quota_pool != "DEMAND_LIVE_75PCT_POOL":
            continue
        if spec.logical_slot_code in demand_by_slot:
            raise ValueError(f"DUPLICATE_DEMAND_LIVE_SLOT_BINDING: {spec.logical_slot_code}")
        demand_by_slot[spec.logical_slot_code] = spec

    missing = sorted(REQUIRED_DEMAND_LIVE_SLOT_CODES - set(demand_by_slot))
    if missing:
        raise ValueError(f"MISSING_DEMAND_LIVE_POOL_SLOTS: {missing}")

    for slot_code, spec in demand_by_slot.items():
        if not spec.azure_region.strip():
            raise ValueError(f"DEMAND_SLOT_EMPTY_REGION: {slot_code}")
        if not spec.deployment_name.strip():
            raise ValueError(f"DEMAND_SLOT_EMPTY_DEPLOYMENT_NAME: {slot_code}")
        if not spec.model_family_lineage.strip() or not spec.pinned_model_version.strip():
            raise ValueError(f"DEMAND_SLOT_EMPTY_MODEL_LINEAGE_OR_VERSION: {slot_code}")
        if not spec.rate_card_id.strip():
            raise ValueError(f"DEMAND_SLOT_EMPTY_RATE_CARD_ID: {slot_code}")
        if spec.azure_geography not in ("INDIA", "LOCAL_ON_PREM"):
            raise ValueError(f"DEMAND_SLOT_NON_INDIA_GEOGRAPHY: {slot_code}={spec.azure_geography}")
        if spec.deployment_sku not in ALLOWED_INDIA_CONFIDENTIAL_SKUS:
            raise ValueError(f"DEMAND_SLOT_FORBIDDEN_SKU: {slot_code}={spec.deployment_sku}")
        if spec.tpm_quota_limit <= 0:
            raise ValueError(f"DEMAND_SLOT_INVALID_TPM: {slot_code}={spec.tpm_quota_limit}")

    triage = demand_by_slot["SLOT_1_FAST_INTAKE_TRIAGE"]
    vision = demand_by_slot["SLOT_2_FRONTIER_VISION_PRIMARY"]
    grammar = demand_by_slot["SLOT_3_FRONTIER_GRAMMAR_PRIMARY"]
    critic = demand_by_slot["SLOT_5_ORTHOGONAL_CLEAN_ROOM_CRITIC"]
    embedder = demand_by_slot["SLOT_EMBEDDING_INDEX_1536D"]

    vision_lineage_upper = vision.model_family_lineage.upper()
    if "MINI" in vision_lineage_upper or "NANO" in vision_lineage_upper:
        raise ValueError(f"DEMAND_VISION_FORBIDS_MINI_OR_NANO: {vision.model_family_lineage}")

    critic_lineage_upper = critic.model_family_lineage.upper()
    if "MINI" in critic_lineage_upper or "NANO" in critic_lineage_upper:
        raise ValueError(f"DEMAND_CRITIC_FORBIDS_MINI_OR_NANO: {critic.model_family_lineage}")
    if critic.deployment_name == triage.deployment_name:
        raise ValueError(
            f"DEMAND_CRITIC_SHARES_TRIAGE_DEPLOYMENT: {critic.deployment_name}"
        )

    for extractor_name, ext in (("SLOT_2", vision), ("SLOT_3", grammar)):
        same_weights = (
            ext.model_family_lineage == critic.model_family_lineage
            and ext.pinned_model_version == critic.pinned_model_version
        )
        if same_weights or ext.deployment_name == critic.deployment_name:
            raise ValueError(
                f"DEMAND_CRITIC_CORRELATED_WITH_{extractor_name}: {critic.deployment_name}"
            )

    if embedder.embedding_dimensions != 1536:
        raise ValueError(f"DEMAND_EMBEDDER_NOT_1536D: {embedder.embedding_dimensions}")

    return tuple(sorted(demand_by_slot))


__all__: tuple[str, ...] = (
    "ALLOWED_INDIA_CONFIDENTIAL_SKUS",
    "DemandLivePoolSlotParitySpec",
    "REQUIRED_DEMAND_LIVE_SLOT_CODES",
    "verify_demand_live_pool_slot_parity",
)

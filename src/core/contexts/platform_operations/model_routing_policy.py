"""Pure Core Hexagon Model Slot, India Residency, 75%/25% Quota & Critic-Diversity Policy (`Q-SS-21`).

Coordinates (`RULE-03`):
- [Row 5: System of Compliance + Row 7: Infrastructure Plumbing x Col 1: Pure Python 3.12 Stdlib Policy Kernel]
- Is It a Sidecar?: NO (`0` external SDKs, `0` binary floats, `0` tenant/domain strings).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
import hashlib
import re

_COMPOUND_EXCEPTION_RE = re.compile(
    r"\b(except|unless|only\s+when|only\s+for|not\s+applicable|excluding|provided\s+that)\b|\*{2,}",
    re.IGNORECASE,
)


class SupplyModelSlot(StrEnum):
    SLOT_1_FAST_INTAKE_TRIAGE = "SLOT_1_FAST_INTAKE_TRIAGE"
    SLOT_2_FRONTIER_VISION_PRIMARY = "SLOT_2_FRONTIER_VISION_PRIMARY"
    SLOT_3_FRONTIER_GRAMMAR_PRIMARY = "SLOT_3_FRONTIER_GRAMMAR_PRIMARY"
    SLOT_4_PROACTIVE_REASONING_COMPILER = "SLOT_4_PROACTIVE_REASONING_COMPILER"
    SLOT_4B_REASONING_ESCALATION = "SLOT_4B_REASONING_ESCALATION"
    SLOT_5_ORTHOGONAL_CLEAN_ROOM_CRITIC = "SLOT_5_ORTHOGONAL_CLEAN_ROOM_CRITIC"
    SLOT_6_CONFIDENTIAL_PRECEDENT_MINER = "SLOT_6_CONFIDENTIAL_PRECEDENT_MINER"
    SLOT_EMBEDDING_INDEX_1536D = "SLOT_EMBEDDING_INDEX_1536D"


class PayloadSensitivityClass(StrEnum):
    PUBLIC_CATALOG_BROCHURE = "PUBLIC_CATALOG_BROCHURE"
    CONFIDENTIAL_CLIENT_ENQUIRY_OR_PO = "CONFIDENTIAL_CLIENT_ENQUIRY_OR_PO"
    CONFIDENTIAL_TENANT_COMMERCIAL = "CONFIDENTIAL_TENANT_COMMERCIAL"


class PlaneQuotaPool(StrEnum):
    SUPPLY_BATCH_25PCT_POOL = "SUPPLY_BATCH_25PCT_POOL"
    DEMAND_LIVE_75PCT_POOL = "DEMAND_LIVE_75PCT_POOL"


class ResidencyBoundaryViolationError(RuntimeError):
    """Raised when confidential client/commercial data targets non-India or non-Regional SKUs."""


class CorrelatedCriticModelForbiddenError(RuntimeError):
    """Raised when Agent 5 Critic shares identical model family + version with Agents 2A/4."""


class EmbeddingVectorSpaceMismatchError(RuntimeError):
    """Raised when live CAP-01 query embedder drifts from sealed Leaf-C1 embedding_space_id."""


ALLOWED_CONFIDENTIAL_GEOGRAPHIES: frozenset[str] = frozenset({"INDIA", "LOCAL_ON_PREM"})
ALLOWED_CONFIDENTIAL_SKUS: frozenset[str] = frozenset(
    {"REGIONAL_STANDARD", "REGIONAL_PROVISIONED", "LOCAL_AIRGAPPED_WEIGHTS"}
)
FRONTIER_ONLY_SLOTS: frozenset[SupplyModelSlot] = frozenset(
    {
        SupplyModelSlot.SLOT_2_FRONTIER_VISION_PRIMARY,
        SupplyModelSlot.SLOT_6_CONFIDENTIAL_PRECEDENT_MINER,
    }
)


@dataclass(frozen=True, slots=True)
class ModelSlotBindingSpec:
    plane_quota_pool: PlaneQuotaPool
    logical_slot: SupplyModelSlot
    provider_vendor: str
    azure_region: str
    azure_geography: str
    deployment_sku: str
    deployment_name: str
    model_family_lineage: str
    pinned_model_version: str
    tpm_quota_limit: int = 30000
    rate_card_id: str = "local-offline:zero-cost:v1"
    embedding_dimensions: int | None = None
    zdr_abuse_opt_out_enabled: bool = False

    @property
    def cache_model_epoch_fingerprint(self) -> str:
        return (
            f"{self.provider_vendor}:{self.model_family_lineage}:"
            f"{self.pinned_model_version}:{self.deployment_sku}:{self.azure_region}"
        )

    def to_dict(self) -> dict[str, object]:
        return {
            "plane_quota_pool": self.plane_quota_pool.value,
            "logical_slot": self.logical_slot.value,
            "provider_vendor": self.provider_vendor,
            "azure_region": self.azure_region,
            "azure_geography": self.azure_geography,
            "deployment_sku": self.deployment_sku,
            "deployment_name": self.deployment_name,
            "model_family_lineage": self.model_family_lineage,
            "pinned_model_version": self.pinned_model_version,
            "tpm_quota_limit": self.tpm_quota_limit,
            "rate_card_id": self.rate_card_id,
            "embedding_dimensions": self.embedding_dimensions,
            "zdr_abuse_opt_out_enabled": self.zdr_abuse_opt_out_enabled,
            "cache_model_epoch_fingerprint": self.cache_model_epoch_fingerprint,
        }


def compute_sealed_embedding_space_id(binding: ModelSlotBindingSpec) -> str:
    if binding.embedding_dimensions != 1536:
        raise ValueError(f"Expected 1536-dim embedding lock, got {binding.embedding_dimensions}")
    raw = (
        f"{binding.provider_vendor}|{binding.model_family_lineage}|"
        f"{binding.pinned_model_version}|dim={binding.embedding_dimensions}|norm=L2"
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def verify_cross_plane_embedding_lock(
    sealed_leaf_c1_embedding_space_id: str,
    live_demand_embedder_binding: ModelSlotBindingSpec,
) -> None:
    live_id = compute_sealed_embedding_space_id(live_demand_embedder_binding)
    if live_id != sealed_leaf_c1_embedding_space_id:
        raise EmbeddingVectorSpaceMismatchError(
            f"Live embedder {live_id} != Leaf C1 {sealed_leaf_c1_embedding_space_id}; fall back to BM25 lexical."
        )


def enforce_india_residency_and_pool_isolation(
    binding: ModelSlotBindingSpec,
    *,
    sensitivity: PayloadSensitivityClass,
    caller_plane: PlaneQuotaPool,
) -> None:
    """Blocks Supply workers from touching Demand 75% TPM pool & enforces India Regional Standard."""
    if binding.plane_quota_pool != caller_plane:
        raise PermissionError(
            f"Quota bulkhead violation: {caller_plane.value} cannot invoke "
            f"{binding.plane_quota_pool.value} ({binding.deployment_name})"
        )
    if binding.logical_slot in FRONTIER_ONLY_SLOTS:
        # Whole tokens only: "GEMINI" contains the letters MINI but is not a mini model.
        lineage_tokens = set(re.split(r"[^A-Z0-9]+", binding.model_family_lineage.upper()))
        if "MINI" in lineage_tokens or "NANO" in lineage_tokens:
            raise ValueError(
                f"Frontier-only slot {binding.logical_slot.value} forbids mini/nano weights ({binding.model_family_lineage})"
            )
    if sensitivity in (
        PayloadSensitivityClass.CONFIDENTIAL_CLIENT_ENQUIRY_OR_PO,
        PayloadSensitivityClass.CONFIDENTIAL_TENANT_COMMERCIAL,
    ):
        if (
            binding.azure_geography not in ALLOWED_CONFIDENTIAL_GEOGRAPHIES
            or binding.deployment_sku not in ALLOWED_CONFIDENTIAL_SKUS
        ):
            raise ResidencyBoundaryViolationError(
                f"Blocked {sensitivity.value} on {binding.deployment_sku} in "
                f"{binding.azure_geography}/{binding.azure_region}"
            )


def verify_orthogonal_extractor_and_critic_bindings(
    *,
    vision_primary: ModelSlotBindingSpec,
    compiler_primary: ModelSlotBindingSpec,
    critic_slot: ModelSlotBindingSpec,
) -> str:
    """Enforces Q-SS-15 Knight-Leveson weight diversity; returns tier classification."""
    for ext in (vision_primary, compiler_primary):
        same_lineage_ver = (
            ext.model_family_lineage == critic_slot.model_family_lineage
            and ext.pinned_model_version == critic_slot.pinned_model_version
        )
        if same_lineage_ver or ext.deployment_name == critic_slot.deployment_name:
            raise CorrelatedCriticModelForbiddenError(
                f"Agent 5 Critic ({critic_slot.deployment_name}) must be distinct from "
                f"Extractor ({ext.deployment_name})"
            )
    # Tier 1 means the critic's vendor differs from both extractors, not just the vision one.
    if (
        critic_slot.provider_vendor != vision_primary.provider_vendor
        and critic_slot.provider_vendor != compiler_primary.provider_vendor
    ):
        return "CROSS_VENDOR_TIER1"
    return "DISTINCT_LINEAGE_TIER2_PLUS_AZURE_DI_VIT"


def has_compound_exception_clause(footnote_and_rule_texts: tuple[str, ...]) -> bool:
    return any(_COMPOUND_EXCEPTION_RE.search(txt) for txt in footnote_and_rule_texts)


def select_agent4_compiler_slot(
    *,
    cegar_turn_index: int,
    footnote_and_rule_texts: tuple[str, ...],
) -> SupplyModelSlot:
    """Proactively triggers reasoning on Turn 1 when footnotes contain compound 'except/unless/**' clauses."""
    if cegar_turn_index >= 2 or has_compound_exception_clause(footnote_and_rule_texts):
        return SupplyModelSlot.SLOT_4B_REASONING_ESCALATION
    return SupplyModelSlot.SLOT_4_PROACTIVE_REASONING_COMPILER

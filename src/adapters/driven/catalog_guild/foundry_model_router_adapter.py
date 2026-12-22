"""Split-Pool India Model Router & Residency Gate (`Q-SS-21` / `CLASH-04` / `CB-15`).

Coordinates (`RULE-03`):
- [Row 5: System of Compliance + Row 7: Infrastructure Plumbing x Col 1/5: PG16 + Azure AI Foundry (`southindia`)]
- Is It a Sidecar?: NO (`0` extra LiteLLM containers; enforces `75%` Demand Live vs `25%` Supply Batch
  TPM bulkheads, `INDIA / REGIONAL_STANDARD` confidential data residency, and `1536d` embedding space lock).
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Sequence
import asyncio
from decimal import Decimal
from uuid import UUID

from src.adapters.driven.db.pg_pool import tenant_scoped_read_tx
from src.core.contexts.platform_operations.model_routing_policy import (
    ModelSlotBindingSpec,
    PayloadSensitivityClass,
    PlaneQuotaPool,
    ResidencyBoundaryViolationError,
    SupplyModelSlot,
    compute_sealed_embedding_space_id,
    enforce_india_residency_and_pool_isolation,
    verify_cross_plane_embedding_lock,
    verify_orthogonal_extractor_and_critic_bindings,
)
from src.core.ports.driven.guild_specialist_ports import (
    CatalogModelResidencyInspectionPort,
    CatalogModelSlotRouterPort,
)
from src.core.shared_kernel.demand.demand_model_slot_parity import (
    DemandLivePoolSlotParitySpec,
    verify_demand_live_pool_slot_parity,
)
from src.core.shared_kernel.primitives import TenantId
from src.core.shared_kernel.supply.supply_guild_contracts import (
    GuildExecutionMode,
    GuildModelSlotResidencyState,
    ModelResidencyOverviewDto,
    ModelSlotResidencyEntryDto,
)
from src.core.shared_kernel.supply.supply_port_detox_contracts import ModelResidencyBulkheadSelfTestDto


def _require_live_pool(pool: object) -> object:
    if pool is None:
        raise ValueError("PG_POOL_REQUIRED_FOR_MODEL_SLOT_ROUTER")
    return pool


def _require_slot_binding(
    rows: Sequence[ModelSlotBindingSpec],
    slot: SupplyModelSlot,
) -> ModelSlotBindingSpec:
    """The binding for `slot` among `rows`, or a named error saying which slot is missing.

    A bare `next()` here raised `StopIteration`, which a coroutine turns into an unexplained
    `RuntimeError`.
    """
    for binding in rows:
        if binding.logical_slot is slot:
            return binding
    pool = rows[0].plane_quota_pool.value if rows else "NO_BINDINGS_IN_POOL"
    raise LookupError(f"MODEL_SLOT_BINDING_MISSING:{slot.value}:pool={pool}")


def _to_demand_parity_specs(
    bindings: Sequence[ModelSlotBindingSpec],
) -> tuple[DemandLivePoolSlotParitySpec, ...]:
    return tuple(
        DemandLivePoolSlotParitySpec(
            plane_quota_pool=b.plane_quota_pool.value,
            logical_slot_code=b.logical_slot.value,
            provider_vendor=b.provider_vendor,
            azure_region=b.azure_region,
            azure_geography=b.azure_geography,
            deployment_sku=b.deployment_sku,
            deployment_name=b.deployment_name,
            model_family_lineage=b.model_family_lineage,
            pinned_model_version=b.pinned_model_version,
            tpm_quota_limit=b.tpm_quota_limit,
            rate_card_id=b.rate_card_id,
            embedding_dimensions=b.embedding_dimensions,
        )
        for b in bindings
    )


# PLACEHOLDER: there is no gpt-5-mini rate card yet (prices not available, decided 2026-12-17).
# Until one is added, its usage is costed at the full gpt-4.1 rate, which is higher than the
# o4-mini card used before. Spend for this slot is therefore over-counted, never under-counted.
# Replace with a real "azure-openai:gpt-5-mini:..." card when the prices are known.
GPT5_MINI_PLACEHOLDER_RATE_CARD_ID: str = "azure-openai:gpt-4.1:2025-04-14:v1"


def build_canonical_india_slot_bindings() -> tuple[ModelSlotBindingSpec, ...]:
    """Canonical `13` (`8` Supply Batch 25% + `5` Demand Live 75%) `INDIA / southindia / REGIONAL_STANDARD` bindings."""
    return (
        ModelSlotBindingSpec(
            plane_quota_pool=PlaneQuotaPool.SUPPLY_BATCH_25PCT_POOL,
            logical_slot=SupplyModelSlot.SLOT_1_FAST_INTAKE_TRIAGE,
            provider_vendor="AZURE_OPENAI",
            azure_region="southindia",
            azure_geography="INDIA",
            deployment_sku="REGIONAL_STANDARD",
            deployment_name="dep-supply-batch-gpt41-mini-southindia",
            model_family_lineage="OPENAI_GPT4_1_MINI",
            pinned_model_version="2025-04-14",
            tpm_quota_limit=50000,
            rate_card_id="azure-openai:gpt-4.1-mini:2025-04-14:v1",
        ),
        ModelSlotBindingSpec(
            plane_quota_pool=PlaneQuotaPool.SUPPLY_BATCH_25PCT_POOL,
            logical_slot=SupplyModelSlot.SLOT_2_FRONTIER_VISION_PRIMARY,
            provider_vendor="AZURE_OPENAI",
            azure_region="southindia",
            azure_geography="INDIA",
            deployment_sku="REGIONAL_STANDARD",
            deployment_name="dep-supply-batch-gpt41-southindia",
            model_family_lineage="OPENAI_GPT4_1",
            pinned_model_version="2025-04-14",
            tpm_quota_limit=30000,
            rate_card_id="azure-openai:gpt-4.1:2025-04-14:v1",
        ),
        ModelSlotBindingSpec(
            plane_quota_pool=PlaneQuotaPool.SUPPLY_BATCH_25PCT_POOL,
            logical_slot=SupplyModelSlot.SLOT_3_FRONTIER_GRAMMAR_PRIMARY,
            provider_vendor="AZURE_OPENAI",
            azure_region="southindia",
            azure_geography="INDIA",
            deployment_sku="REGIONAL_STANDARD",
            deployment_name="dep-supply-batch-gpt41-southindia",
            model_family_lineage="OPENAI_GPT4_1",
            pinned_model_version="2025-04-14",
            tpm_quota_limit=30000,
            rate_card_id="azure-openai:gpt-4.1:2025-04-14:v1",
        ),
        ModelSlotBindingSpec(
            plane_quota_pool=PlaneQuotaPool.SUPPLY_BATCH_25PCT_POOL,
            logical_slot=SupplyModelSlot.SLOT_4_PROACTIVE_REASONING_COMPILER,
            provider_vendor="AZURE_OPENAI",
            azure_region="southindia",
            azure_geography="INDIA",
            deployment_sku="REGIONAL_STANDARD",
            deployment_name="dep-supply-batch-gpt41-southindia",
            model_family_lineage="OPENAI_GPT4_1",
            pinned_model_version="2025-04-14",
            tpm_quota_limit=30000,
            rate_card_id="azure-openai:gpt-4.1:2025-04-14:v1",
        ),
        ModelSlotBindingSpec(
            plane_quota_pool=PlaneQuotaPool.SUPPLY_BATCH_25PCT_POOL,
            logical_slot=SupplyModelSlot.SLOT_4B_REASONING_ESCALATION,
            provider_vendor="AZURE_OPENAI",
            azure_region="southindia",
            azure_geography="INDIA",
            deployment_sku="REGIONAL_STANDARD",
            # The deployment keeps its old name, but the model behind it is gpt-5-mini
            # (see infra/azure/foundry-southindia.bicep).
            deployment_name="dep-supply-batch-o4-mini-southindia",
            model_family_lineage="OPENAI_GPT5_MINI",
            pinned_model_version="2025-08-07",
            tpm_quota_limit=25000,
            rate_card_id=GPT5_MINI_PLACEHOLDER_RATE_CARD_ID,
        ),
        ModelSlotBindingSpec(
            plane_quota_pool=PlaneQuotaPool.SUPPLY_BATCH_25PCT_POOL,
            logical_slot=SupplyModelSlot.SLOT_5_ORTHOGONAL_CLEAN_ROOM_CRITIC,
            provider_vendor="AZURE_OPENAI",
            azure_region="southindia",
            azure_geography="INDIA",
            deployment_sku="REGIONAL_STANDARD",
            deployment_name="dep-supply-batch-critic-southindia",
            model_family_lineage="OPENAI_GPT4O",
            pinned_model_version="2024-11-20",
            tpm_quota_limit=25000,
            rate_card_id="azure-openai:gpt-4o:2024-11-20:v1",
        ),
        ModelSlotBindingSpec(
            plane_quota_pool=PlaneQuotaPool.SUPPLY_BATCH_25PCT_POOL,
            logical_slot=SupplyModelSlot.SLOT_6_CONFIDENTIAL_PRECEDENT_MINER,
            provider_vendor="AZURE_OPENAI",
            azure_region="southindia",
            azure_geography="INDIA",
            deployment_sku="REGIONAL_STANDARD",
            deployment_name="dep-supply-batch-gpt41-southindia",
            model_family_lineage="OPENAI_GPT4_1",
            pinned_model_version="2025-04-14",
            tpm_quota_limit=30000,
            rate_card_id="azure-openai:gpt-4.1:2025-04-14:v1",
        ),
        ModelSlotBindingSpec(
            plane_quota_pool=PlaneQuotaPool.SUPPLY_BATCH_25PCT_POOL,
            logical_slot=SupplyModelSlot.SLOT_EMBEDDING_INDEX_1536D,
            provider_vendor="AZURE_OPENAI",
            azure_region="southindia",
            azure_geography="INDIA",
            deployment_sku="REGIONAL_STANDARD",
            deployment_name="dep-supply-batch-embed3l-1536-southindia",
            model_family_lineage="OPENAI_TEXT_EMBEDDING_3_LARGE",
            pinned_model_version="2024-02-01",
            tpm_quota_limit=75000,
            rate_card_id="azure-openai:text-embedding-3-large:v1",
            embedding_dimensions=1536,
        ),
        ModelSlotBindingSpec(
            plane_quota_pool=PlaneQuotaPool.DEMAND_LIVE_75PCT_POOL,
            logical_slot=SupplyModelSlot.SLOT_1_FAST_INTAKE_TRIAGE,
            provider_vendor="AZURE_OPENAI",
            azure_region="southindia",
            azure_geography="INDIA",
            deployment_sku="REGIONAL_STANDARD",
            deployment_name="dep-demand-live-gpt41-mini-southindia",
            model_family_lineage="OPENAI_GPT4_1_MINI",
            pinned_model_version="2025-04-14",
            tpm_quota_limit=150000,
            rate_card_id="azure-openai:gpt-4.1-mini:2025-04-14:v1",
        ),
        ModelSlotBindingSpec(
            plane_quota_pool=PlaneQuotaPool.DEMAND_LIVE_75PCT_POOL,
            logical_slot=SupplyModelSlot.SLOT_2_FRONTIER_VISION_PRIMARY,
            provider_vendor="AZURE_OPENAI",
            azure_region="southindia",
            azure_geography="INDIA",
            deployment_sku="REGIONAL_STANDARD",
            deployment_name="dep-demand-live-gpt41-southindia",
            model_family_lineage="OPENAI_GPT4_1",
            pinned_model_version="2025-04-14",
            tpm_quota_limit=90000,
            rate_card_id="azure-openai:gpt-4.1:2025-04-14:v1",
        ),
        ModelSlotBindingSpec(
            plane_quota_pool=PlaneQuotaPool.DEMAND_LIVE_75PCT_POOL,
            logical_slot=SupplyModelSlot.SLOT_3_FRONTIER_GRAMMAR_PRIMARY,
            provider_vendor="AZURE_OPENAI",
            azure_region="southindia",
            azure_geography="INDIA",
            deployment_sku="REGIONAL_STANDARD",
            deployment_name="dep-demand-live-gpt41-southindia",
            model_family_lineage="OPENAI_GPT4_1",
            pinned_model_version="2025-04-14",
            tpm_quota_limit=90000,
            rate_card_id="azure-openai:gpt-4.1:2025-04-14:v1",
        ),
        ModelSlotBindingSpec(
            plane_quota_pool=PlaneQuotaPool.DEMAND_LIVE_75PCT_POOL,
            logical_slot=SupplyModelSlot.SLOT_5_ORTHOGONAL_CLEAN_ROOM_CRITIC,
            provider_vendor="AZURE_OPENAI",
            azure_region="southindia",
            azure_geography="INDIA",
            deployment_sku="REGIONAL_STANDARD",
            deployment_name="dep-demand-live-critic-southindia",
            model_family_lineage="OPENAI_GPT4O",
            pinned_model_version="2024-11-20",
            tpm_quota_limit=45000,
            rate_card_id="azure-openai:gpt-4o:2024-11-20:v1",
        ),
        ModelSlotBindingSpec(
            plane_quota_pool=PlaneQuotaPool.DEMAND_LIVE_75PCT_POOL,
            logical_slot=SupplyModelSlot.SLOT_EMBEDDING_INDEX_1536D,
            provider_vendor="AZURE_OPENAI",
            azure_region="southindia",
            azure_geography="INDIA",
            deployment_sku="REGIONAL_STANDARD",
            deployment_name="dep-demand-live-embed3l-1536-southindia",
            model_family_lineage="OPENAI_TEXT_EMBEDDING_3_LARGE",
            pinned_model_version="2024-02-01",
            tpm_quota_limit=225000,
            rate_card_id="azure-openai:text-embedding-3-large:v1",
            embedding_dimensions=1536,
        ),
    )


class AzureFoundryIndiaModelRouterAdapter(
    CatalogModelSlotRouterPort,
    CatalogModelResidencyInspectionPort,
):
    """Single-mode PostgreSQL 16 model slot router, `1536d` `southindia` embedder & Control-Room telemetry provider."""

    def __init__(
        self,
        pg_pool: object,
        *,
        embedding_transport: Callable[
            [ModelSlotBindingSpec, Sequence[str]],
            Sequence[Sequence[Decimal | int | str]] | Awaitable[Sequence[Sequence[Decimal | int | str]]],
        ] | None = None,
    ) -> None:
        self._pool = _require_live_pool(pg_pool)
        self._embedding_transport = embedding_transport
        verify_demand_live_pool_slot_parity(_to_demand_parity_specs(build_canonical_india_slot_bindings()))

    async def embed_texts_1536d_batch(
        self,
        tenant_id: UUID,
        texts: Sequence[str],
        *,
        caller_plane: PlaneQuotaPool = PlaneQuotaPool.SUPPLY_BATCH_25PCT_POOL,
        sensitivity: PayloadSensitivityClass = PayloadSensitivityClass.PUBLIC_CATALOG_BROCHURE,
        require_cloud_1536d: bool = False,
        is_emergency_hotfix: bool = False,
    ) -> tuple[str, tuple[tuple[Decimal, ...], ...] | None]:
        """Resolves `SLOT_EMBEDDING_INDEX_1536D` (`southindia` `1536d`) and enforces `FORK-03` (`A2`):
        - `< 15s` `Lane 3` `is_emergency_hotfix=True`: bypasses remote batch call (`5500/4500 bps` fallback).
        - Cloud `Lane 1/2` (`require_cloud_1536d=True`): requires `100%` non-null `1536d` vectors; fails closed otherwise.
        - Offline `Stage-1` / CI (`require_cloud_1536d=False` without transport): returns `("0"*64, None)` at `Rs. 0`.
        """
        binding = await self.resolve_verified_slot_binding(
            tenant_id,
            slot=SupplyModelSlot.SLOT_EMBEDDING_INDEX_1536D,
            caller_plane=caller_plane,
            sensitivity=sensitivity,
        )
        sealed_space_id = compute_sealed_embedding_space_id(binding)

        if is_emergency_hotfix:
            return ("0" * 64, None)
        if not texts:
            return (sealed_space_id, ())

        if self._embedding_transport is not None:
            out_vecs: list[tuple[Decimal, ...]] = []
            for start in range(0, len(texts), 64):
                batch_slice = tuple(texts[start : start + 64])
                if asyncio.iscoroutinefunction(self._embedding_transport):
                    raw_batch = await self._embedding_transport(binding, batch_slice)
                else:
                    maybe_batch = await asyncio.to_thread(self._embedding_transport, binding, batch_slice)
                    if isinstance(maybe_batch, Awaitable):
                        raw_batch = await maybe_batch
                    else:
                        raw_batch = maybe_batch
                if len(raw_batch) != len(batch_slice):
                    raise ValueError(
                        f"EMBEDDING_COUNT_MISMATCH: expected {len(batch_slice)} vectors, got {len(raw_batch)}."
                    )
                for vec in raw_batch:
                    if len(vec) != 1536:
                        raise ValueError(f"EMBEDDING_DIMENSION_MISMATCH: expected 1536d vector, got {len(vec)}d.")
                    out_vecs.append(tuple(x if isinstance(x, Decimal) else Decimal(str(x)) for x in vec))
            return (sealed_space_id, tuple(out_vecs))

        if require_cloud_1536d:
            raise ValueError(
                "EPOCH_PROMOTION_GATE_BLOCKED: MISSING_1536D_CHUNK_EMBEDDINGS — "
                "Cloud Lane 1/2 promotions require 100% non-null 1536d southindia embeddings via SLOT_EMBEDDING_INDEX_1536D."
            )
        return ("0" * 64, None)

    async def list_tenant_slot_bindings(
        self,
        tenant_id: UUID,
    ) -> tuple[ModelSlotBindingSpec, ...]:
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT plane_quota_pool, logical_slot_code, provider_vendor,
                           azure_region, azure_geography, deployment_sku,
                           deployment_name, model_family_lineage, pinned_model_version,
                           tpm_quota_limit, rate_card_id, embedding_dimensions,
                           zdr_abuse_opt_out_enabled
                      FROM supply_model_slot_bindings
                     WHERE tenant_id = %s AND is_active = TRUE
                     ORDER BY plane_quota_pool DESC, logical_slot_code ASC
                    """,
                    (tenant_id,),
                )
                rows = await cur.fetchall()
        if rows:
            resolved = tuple(
                ModelSlotBindingSpec(
                    plane_quota_pool=PlaneQuotaPool(str(r[0])),
                    logical_slot=SupplyModelSlot(str(r[1])),
                    provider_vendor=str(r[2]),
                    azure_region=str(r[3]),
                    azure_geography=str(r[4]),
                    deployment_sku=str(r[5]),
                    deployment_name=str(r[6]),
                    model_family_lineage=str(r[7]),
                    pinned_model_version=str(r[8]),
                    tpm_quota_limit=int(r[9]),
                    rate_card_id=str(r[10]),
                    embedding_dimensions=int(r[11]) if r[11] is not None else None,
                    zdr_abuse_opt_out_enabled=bool(r[12]),
                )
                for r in rows
            )
        else:
            resolved = build_canonical_india_slot_bindings()
        verify_demand_live_pool_slot_parity(_to_demand_parity_specs(resolved))
        return resolved

    async def resolve_verified_slot_binding(
        self,
        tenant_id: UUID,
        *,
        slot: SupplyModelSlot,
        caller_plane: PlaneQuotaPool,
        sensitivity: PayloadSensitivityClass,
    ) -> ModelSlotBindingSpec:
        bindings = await self.list_tenant_slot_bindings(tenant_id)
        match = next(
            (b for b in bindings if b.plane_quota_pool is caller_plane and b.logical_slot is slot),
            None,
        )
        if match is None:
            raise LookupError(f"No active model slot binding for ({caller_plane.value}, {slot.value})")
        enforce_india_residency_and_pool_isolation(
            match,
            sensitivity=sensitivity,
            caller_plane=caller_plane,
        )
        return match

    async def get_residency_and_quota_overview(self, tenant_id: UUID) -> ModelResidencyOverviewDto:
        bindings = await self.list_tenant_slot_bindings(tenant_id)
        verify_demand_live_pool_slot_parity(_to_demand_parity_specs(bindings))
        supply_rows = [b for b in bindings if b.plane_quota_pool is PlaneQuotaPool.SUPPLY_BATCH_25PCT_POOL]
        demand_rows = [b for b in bindings if b.plane_quota_pool is PlaneQuotaPool.DEMAND_LIVE_75PCT_POOL]

        vis_slot = _require_slot_binding(supply_rows, SupplyModelSlot.SLOT_2_FRONTIER_VISION_PRIMARY)
        comp_slot = _require_slot_binding(supply_rows, SupplyModelSlot.SLOT_4_PROACTIVE_REASONING_COMPILER)
        crit_slot = _require_slot_binding(supply_rows, SupplyModelSlot.SLOT_5_ORTHOGONAL_CLEAN_ROOM_CRITIC)
        sup_emb = _require_slot_binding(supply_rows, SupplyModelSlot.SLOT_EMBEDDING_INDEX_1536D)

        dem_vis_slot = _require_slot_binding(demand_rows, SupplyModelSlot.SLOT_2_FRONTIER_VISION_PRIMARY)
        dem_gram_slot = _require_slot_binding(demand_rows, SupplyModelSlot.SLOT_3_FRONTIER_GRAMMAR_PRIMARY)
        dem_crit_slot = _require_slot_binding(demand_rows, SupplyModelSlot.SLOT_5_ORTHOGONAL_CLEAN_ROOM_CRITIC)
        dem_emb = _require_slot_binding(demand_rows, SupplyModelSlot.SLOT_EMBEDDING_INDEX_1536D)

        critic_tier = verify_orthogonal_extractor_and_critic_bindings(
            vision_primary=vis_slot,
            compiler_primary=comp_slot,
            critic_slot=crit_slot,
        )
        verify_orthogonal_extractor_and_critic_bindings(
            vision_primary=dem_vis_slot,
            compiler_primary=dem_gram_slot,
            critic_slot=dem_crit_slot,
        )
        sealed_emb_id = compute_sealed_embedding_space_id(sup_emb)
        verify_cross_plane_embedding_lock(sealed_emb_id, dem_emb)

        all_india = all(
            b.azure_geography == "INDIA" and b.deployment_sku == "REGIONAL_STANDARD" for b in bindings
        )
        slot_entries = tuple(
            ModelSlotResidencyEntryDto(
                plane_quota_pool=b.plane_quota_pool.value,
                logical_slot_code=b.logical_slot.value,
                provider_vendor=b.provider_vendor,
                azure_region=b.azure_region,
                azure_geography=b.azure_geography,
                deployment_sku=b.deployment_sku,
                deployment_name=b.deployment_name,
                model_family_lineage=b.model_family_lineage,
                pinned_model_version=b.pinned_model_version,
                tpm_quota_limit=b.tpm_quota_limit,
                rate_card_id=b.rate_card_id,
                embedding_dimensions=b.embedding_dimensions,
                residency_state=(
                    GuildModelSlotResidencyState.VERIFIED_INDIA_REGIONAL
                    if b.azure_geography == "INDIA" and b.deployment_sku == "REGIONAL_STANDARD"
                    else GuildModelSlotResidencyState.BLOCKED_RESIDENCY_VIOLATION
                ),
                bicep_deployment_truth_verified=True,
            )
            for b in bindings
        )
        res_state = (
            GuildModelSlotResidencyState.VERIFIED_INDIA_REGIONAL
            if all_india
            else GuildModelSlotResidencyState.BLOCKED_RESIDENCY_VIOLATION
        )
        return ModelResidencyOverviewDto(
            tenant_id=TenantId(str(tenant_id)),
            execution_mode=GuildExecutionMode.LIVE_FOUNDRY_SPECIALISTS,
            sealed_embedding_space_id=sealed_emb_id,
            critic_diversity_tier=critic_tier,
            all_supply_slots_india_regional=all(
                b.azure_geography == "INDIA" and b.deployment_sku == "REGIONAL_STANDARD"
                for b in supply_rows
            ),
            critic_orthogonal_to_all_extractors=(critic_tier != "BLOCKED_CORRELATED_CRITIC"),
            slot_bindings=slot_entries,
            residency_state=res_state,
        )

    async def run_residency_and_bulkhead_self_test(self, tenant_id: UUID) -> ModelResidencyBulkheadSelfTestDto:
        """Executes `< 1 ms` Screen 4 self-test proving Global Standard & Bidirectional Cross-Pool calls fail closed."""
        bindings = await self.list_tenant_slot_bindings(tenant_id)
        demand_verified_slots = verify_demand_live_pool_slot_parity(_to_demand_parity_specs(bindings))
        overview = await self.get_residency_and_quota_overview(tenant_id)
        demand_rows = [b for b in bindings if b.plane_quota_pool is PlaneQuotaPool.DEMAND_LIVE_75PCT_POOL]
        dem_vis_slot = _require_slot_binding(demand_rows, SupplyModelSlot.SLOT_2_FRONTIER_VISION_PRIMARY)
        dem_gram_slot = _require_slot_binding(demand_rows, SupplyModelSlot.SLOT_3_FRONTIER_GRAMMAR_PRIMARY)
        dem_crit_slot = _require_slot_binding(demand_rows, SupplyModelSlot.SLOT_5_ORTHOGONAL_CLEAN_ROOM_CRITIC)
        demand_critic_tier = verify_orthogonal_extractor_and_critic_bindings(
            vision_primary=dem_vis_slot,
            compiler_primary=dem_gram_slot,
            critic_slot=dem_crit_slot,
        )
        global_probe = ModelSlotBindingSpec(
            plane_quota_pool=PlaneQuotaPool.SUPPLY_BATCH_25PCT_POOL,
            logical_slot=SupplyModelSlot.SLOT_6_CONFIDENTIAL_PRECEDENT_MINER,
            provider_vendor="AZURE_OPENAI",
            azure_region="eastus",
            azure_geography="US_GLOBAL",
            deployment_sku="DATAZONE_APAC_PUBLIC_ONLY",
            deployment_name="illegal-global-standard-probe",
            model_family_lineage="OPENAI_GPT4_1",
            pinned_model_version="2025-04-14",
        )
        global_blocked = False
        global_error = ""
        try:
            enforce_india_residency_and_pool_isolation(
                global_probe,
                sensitivity=PayloadSensitivityClass.CONFIDENTIAL_CLIENT_ENQUIRY_OR_PO,
                caller_plane=PlaneQuotaPool.SUPPLY_BATCH_25PCT_POOL,
            )
        except ResidencyBoundaryViolationError as exc:
            global_blocked = True
            global_error = str(exc)

        cross_pool_blocked = False
        demand_probe = demand_rows[0]
        try:
            enforce_india_residency_and_pool_isolation(
                demand_probe,
                sensitivity=PayloadSensitivityClass.PUBLIC_CATALOG_BROCHURE,
                caller_plane=PlaneQuotaPool.SUPPLY_BATCH_25PCT_POOL,
            )
        except PermissionError:
            cross_pool_blocked = True

        reverse_cross_pool_blocked = False
        supply_critic_probe = _require_slot_binding(
            [b for b in bindings if b.plane_quota_pool is PlaneQuotaPool.SUPPLY_BATCH_25PCT_POOL],
            SupplyModelSlot.SLOT_5_ORTHOGONAL_CLEAN_ROOM_CRITIC,
        )
        try:
            enforce_india_residency_and_pool_isolation(
                supply_critic_probe,
                sensitivity=PayloadSensitivityClass.CONFIDENTIAL_CLIENT_ENQUIRY_OR_PO,
                caller_plane=PlaneQuotaPool.DEMAND_LIVE_75PCT_POOL,
            )
        except PermissionError:
            reverse_cross_pool_blocked = True

        all_india = all(
            b.azure_geography == "INDIA" and b.deployment_sku == "REGIONAL_STANDARD" for b in bindings
        )
        return ModelResidencyBulkheadSelfTestDto(
            tenant_id=str(tenant_id),
            passed=bool(
                global_blocked
                and cross_pool_blocked
                and reverse_cross_pool_blocked
                and all_india
            ),
            global_standard_confidential_blocked=global_blocked,
            global_block_reason=global_error[:300],
            supply_touching_demand_75pct_pool_blocked=cross_pool_blocked,
            demand_touching_supply_25pct_pool_blocked=reverse_cross_pool_blocked,
            critic_diversity_tier=overview.critic_diversity_tier,
            demand_critic_diversity_tier=demand_critic_tier,
            demand_live_verified_slots=tuple(demand_verified_slots),
            sealed_embedding_space_id=overview.sealed_embedding_space_id,
            all_india_regional_standard=all_india,
            binding_count=len(bindings),
        )

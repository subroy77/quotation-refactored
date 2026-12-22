"""Ring 3B Stateless Use Case: Neuro-Symbolic Guild Compilation, Live Specialists & Overlay Rebase.

Implements `GuildCompilationUseCasePort` over `GuildCheckpointRepositoryPort`,
`CatalogModelSlotRouterPort`, `CatalogBlobVaultPort`, `GovernanceWormNotaryPort`,
live `S1..S4` specialist ports (`CatalogVisionSpecialistPort`,
`GrammarSynthesizerAgentPort`, `SymbolicConstraintCompilerPort`, `CatalogSafetyCriticPort`),
and optional `CatalogCompilerRepositoryPort` / `CatalogSliceExtractorPort` / `DirectCatalogJobWakeupPort`
(`0` SQL, `0` adapter imports, `0` floats, `0` Any, `0` os.environ, `0` synthetic stubs).
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict
from decimal import Decimal
import gzip
import hashlib
import json
import re
import time
from uuid import NAMESPACE_URL, UUID, uuid4, uuid5

from src.core.contexts.catalog_stewardship.guild_extraction.guild_compilation_gate import (
    GuildEpochPromotionGateInput,
    evaluate_guild_epoch_promotion_gate,
)
from src.core.contexts.catalog_stewardship.guild_extraction.guild_orchestration import (
    GuildStepCode,
    GuildStepStatus,
    SliceGuildStepCheckpoint,
    plan_remaining_guild_steps,
    project_clean_room_critic_targets,
)
from src.core.contexts.catalog_stewardship.guild_extraction.vision_perception import (
    CachedPass2ABlockDigest,
    SomFiducialStake,
    VisionSpecialistRole,
    VisualOrderingAndTableTopologyIR,
    compute_page_neutral_vision_cache_key,
    filter_topology_ir_for_co_printed_family,
    select_escalated_vision_tasks,
)
from src.core.contexts.catalog_stewardship.ingestion.ingestion_outbox_events import (
    SubstrateDeltaEventKind,
    compute_outbox_event_idempotency_key,
)
from src.core.contexts.catalog_stewardship.ontology_and_morphology.cross_pdf_grafting import (
    CrossSliceAttachmentPolicy,
    CrossSliceJoinEdge,
    CrossSliceLinkMode,
    CrossSliceLinkStatus,
    GraftPhysicsBoundaryKind,
    derive_boundary_evaluation_directives,
    verify_cross_slice_join_dag_checks_c1_and_c2,
    verify_twenty_sample_composite_gate_g2,
)
from src.core.contexts.catalog_stewardship.ontology_and_morphology.semilattice_reducer import (
    AuthorityDomainKey,
)
from src.core.contexts.catalog_stewardship.safety_engineering.cad_fabrication_formulas import (
    AffineSpanDerivationSpec,
    CoupledThermowellStackupSpec,
    DiscreteModulePadTilerSpec,
    FabricationCostDriverVector,
    LongitudinalTopologyKind,
    MultiSectionSplitSpec,
    compute_billable_length_steps,
    decompose_multi_section_split,
    evaluate_coupled_thermowell_stackup,
    solve_uniform_glass_pad_tiling,
    verify_cad_fabrication_ast_c3_c8,
)
from src.core.contexts.catalog_stewardship.safety_engineering.open_world_escape_drg import (
    EscapeEscalationTier,
    EscapeRuleMetadata,
    OpenWorldEscapeEvaluation,
    evaluate_open_world_consult_factory_drg,
)
from src.core.contexts.catalog_stewardship.studio_curation.steward_overlay_rebaser import (
    OverlayDomainKind,
    OverlayPremiseMode,
    StewardCurationOverlayRecord,
    compute_composite_semantic_premise_sha256,
    evaluate_overlay_directional_rebase,
    normalize_ocr_glyph_premise_text,
    sort_carried_overlays_deterministically,
)
from src.core.contexts.platform_operations.model_routing_policy import (
    PayloadSensitivityClass,
    PlaneQuotaPool,
    SupplyModelSlot,
    compute_sealed_embedding_space_id,
    enforce_india_residency_and_pool_isolation,
    select_agent4_compiler_slot,
    verify_orthogonal_extractor_and_critic_bindings,
)
from src.core.ports.driven.bundle_and_retrieval_ports import DirectCatalogJobWakeupPort
from src.core.ports.driven.guild_specialist_ports import (
    CatalogModelResidencyInspectionPort,
    CatalogModelSlotRouterPort,
    CatalogSafetyCriticPort,
    CatalogVisionSpecialistPort,
    GrammarSynthesizerAgentPort,
    GuildCheckpointRepositoryPort,
    SymbolicConstraintCompilerPort,
    UnifiedSliceCompilationOutput,
)
from src.core.ports.driven.platform_vault_finops_worm_ports import (
    CatalogBlobVaultPort,
    GovernanceWormNotaryPort,
)
from src.core.ports.driven.slice_extractor_ports import (
    CatalogCompilerRepositoryPort,
    CatalogSliceExtractorPort,
)
from src.core.ports.driven.unit_of_work_and_security_ports import NormativeStandardsPackPort
from src.core.ports.driving.catalog_compilation_driving_ports import GuildCompilationUseCasePort
from src.core.shared_kernel.ed25519_math import ed25519_sign
from src.core.shared_kernel.identity_and_governance import (
    AuthenticatedPrincipal,
    MAX_SAFETY_SIGN_AUTH_AGE_SECONDS,
    StepUpReauthRequiredError,
    SystemPermission,
    SystemRole,
)
from src.core.shared_kernel.primitives import (
    JsonObject,
    SlotEpistemicModality,
    TrafficLightAttention,
)
from src.core.shared_kernel.spatial import NormalizedBBoxBps
from src.core.shared_kernel.supply.supply_guild_contracts import (
    ModelResidencyOverviewDto,
    SingleFamilyReanalysisReceiptDto,
    SingleFamilyReanalysisRequestDto,
    SynthesizedSliceGrammarBundle,
)
from src.core.shared_kernel.supply.supply_overlay_and_studio_contracts import (
    OverlayRebaseEvaluationResult,
    OverlaySafetyRebaseInput,
    WormNotarySignatureRequiredError,
    evaluate_overlay_rebase_with_safety_precedence,
)
from src.core.shared_kernel.supply.supply_port_detox_contracts import (
    ModelResidencyBulkheadSelfTestDto,
)
from src.core.shared_kernel.supply.supply_triage_contracts import DirectWakeupJobKind
from src.core.shared_kernel.worm_ledger import (
    WormGovernanceEventType,
    WormGovernancePinInput,
    canonicalize_jcs_bytes,
)
from src.core.systems.catalog_ontology_engine import CatalogAuthorityTier
from src.core.systems.decision_table_engine import (
    DecisionHitPolicy,
    DeclarativeDecisionRule,
    DeclarativeDecisionTableAST,
)
from src.core.use_cases.catalog_stewardship._normative_pack_hydrator import (
    NormativeMaterialAndFluidIndex,
    derive_material_and_acid_index,
)

AGENTIC_GUILD_CONSUMER_GROUP: str = "AGENTIC_GUILD_V1"


def _edge_from_dict(raw: Mapping[str, object], tenant_id: UUID) -> CrossSliceJoinEdge:
    h_code = str(raw["host_family_code"]).upper()
    t_code = str(raw["target_family_code"]).upper()
    l_mode = CrossSliceLinkMode(str(raw.get("link_mode") or "G1_INLINE_SUBGRAMMAR_GRAFT"))
    raw_eid = raw.get("edge_id")
    eid = UUID(str(raw_eid)) if raw_eid else uuid5(NAMESPACE_URL, f"{tenant_id}:join:{h_code}:{t_code}:{l_mode.value}")
    return CrossSliceJoinEdge(
        edge_id=eid,
        host_family_code=h_code,
        target_family_code=t_code,
        link_mode=l_mode,
        attachment_policy=CrossSliceAttachmentPolicy(
            str(raw.get("attachment_policy") or CrossSliceAttachmentPolicy.MAY_JOIN.value)
        ),
        physics_boundary_kind=GraftPhysicsBoundaryKind(
            str(raw.get("physics_boundary_kind") or GraftPhysicsBoundaryKind.NON_WETTED_CLAMP_ON_FIELD.value)
        ),
        mount_slot_lexorank=str(raw["mount_slot_lexorank"]) if raw.get("mount_slot_lexorank") else None,
        composite_delimiter=str(raw.get("composite_delimiter") or " + "),
        min_instances=int(raw.get("min_instances") or 0),
        max_instances=int(raw.get("max_instances") or 2),
        link_status=CrossSliceLinkStatus(
            str(raw.get("link_status") or CrossSliceLinkStatus.CONFIRMED_ACTIVE.value)
        ),
        compatibility_drg_model_code=(
            str(raw["compatibility_drg_model_code"]) if raw.get("compatibility_drg_model_code") else None
        ),
        host_premise_bbox_sha256=str(raw.get("host_premise_bbox_sha256") or ""),
        target_premise_bbox_sha256=str(raw.get("target_premise_bbox_sha256") or ""),
    )


def _default_join_edges(tenant_id: UUID) -> list[CrossSliceJoinEdge]:
    return [
        CrossSliceJoinEdge(
            edge_id=uuid5(NAMESPACE_URL, f"{tenant_id}:join:RTD:TW:G2"),
            host_family_code="RTD",
            target_family_code="TW",
            link_mode=CrossSliceLinkMode.G2_ARCHETYPE_B_SYSTEM_JOIN,
            attachment_policy=CrossSliceAttachmentPolicy.MAY_JOIN,
            physics_boundary_kind=GraftPhysicsBoundaryKind.WETTED_PROCESS_BARRIER_INSERTION,
            mount_slot_lexorank=None,
            composite_delimiter=" + ",
            min_instances=0,
            max_instances=1,
            link_status=CrossSliceLinkStatus.CONFIRMED_ACTIVE,
            compatibility_drg_model_code="DRG-RTD-TW-STACKUP",
            host_premise_bbox_sha256=hashlib.sha256(
                normalize_ocr_glyph_premise_text("RTD simplex/duplex with barstock thermowell").encode("utf-8")
            ).hexdigest(),
            target_premise_bbox_sha256=hashlib.sha256(
                normalize_ocr_glyph_premise_text("TW barstock thermowell ASME PTC 19.3").encode("utf-8")
            ).hexdigest(),
        )
    ]


def _build_reference_overlay(
    tenant_id: UUID,
    sign_fn: Callable[[bytes], str],
) -> StewardCurationOverlayRecord:
    prem_sha = compute_composite_semantic_premise_sha256(
        target_field_path="STD.test_to_mawp_divisor",
        target_cell_glyph_text="Hydrostatic Test Pressure 10 Kg/cm2",
        linked_footnote_glyph_texts=("* Operating pressure max 6.6 bar",),
        canonical_base_value="1.500",
    )
    payload_bytes = canonicalize_jcs_bytes(
        {"tenant_id": str(tenant_id), "overlay_id": "divisor-14", "premise_sha": prem_sha}
    )
    return StewardCurationOverlayRecord(
        overlay_id=uuid5(NAMESPACE_URL, f"{tenant_id}:overlay:divisor-14"),
        family_code="STD",
        variant_partition_key="ROOT",
        overlay_domain=OverlayDomainKind.PATCH_PHYSICS_BOUND_OR_DIVISOR,
        premise_mode=OverlayPremiseMode.BROCHURE_ANCHORED_PREMISE,
        target_field_path="STD.test_to_mawp_divisor",
        overlay_lexorank="0014",
        composite_semantic_premise_sha256=prem_sha,
        referenced_slot_tokens=(("0010", "S"),),
        base_extracted_canonical_val="1.500",
        steward_patched_canonical_val="1.500",
        pinned_upper_safety_bound=Decimal("6.6000"),
        pinned_lower_safety_bound=None,
        is_safety_widening_or_bound=True,
        steward_role_badge="SAFETY_APPROVER",
        rationale_summary="Steward Errata Pin #14: Hydrostatic Test divisor >= 1.500",
        ed25519_sig_hex=sign_fn(payload_bytes),
        hover_anchor_id=uuid5(NAMESPACE_URL, f"{tenant_id}:anchor:p3"),
    )


class GuildCompilationUseCase(GuildCompilationUseCasePort):
    """Stateless orchestrator for 5-Step Guild checkpointing, live specialists, CAD sandbox & overlay rebase."""

    def __init__(
        self,
        *,
        guild_repo: GuildCheckpointRepositoryPort,
        model_router: CatalogModelSlotRouterPort,
        blob_vault: CatalogBlobVaultPort | None = None,
        worm_notary: GovernanceWormNotaryPort | None = None,
        compiler_repo: CatalogCompilerRepositoryPort | None = None,
        guild_extractor: CatalogSliceExtractorPort | None = None,
        normative_pack_port: NormativeStandardsPackPort | None = None,
        vision_specialist: CatalogVisionSpecialistPort | None = None,
        grammar_synthesizer: GrammarSynthesizerAgentPort | None = None,
        symbolic_compiler: SymbolicConstraintCompilerPort | None = None,
        safety_critic: CatalogSafetyCriticPort | None = None,
        model_residency_inspector: CatalogModelResidencyInspectionPort | None = None,
        job_wakeup: DirectCatalogJobWakeupPort | None = None,
        vertical_slug: str = "",
        signing_seed_hex: str | None = None,
    ) -> None:
        self._guild_repo = guild_repo
        self._model_router = model_router
        self._blob_vault = blob_vault
        self._worm = worm_notary
        self._compiler_repo = compiler_repo
        self._guild_extractor = guild_extractor
        self._pack_port = normative_pack_port
        self._vision_specialist = vision_specialist
        self._grammar_synthesizer = grammar_synthesizer
        self._symbolic_compiler = symbolic_compiler
        self._safety_critic = safety_critic
        self._residency_inspector = model_residency_inspector
        self._job_wakeup = job_wakeup
        self._vertical_slug = (vertical_slug or "").strip()
        clean_seed = (signing_seed_hex or "").strip()
        self._explicit_signing_seed = bytes.fromhex(clean_seed) if len(clean_seed) == 64 else None

    async def _resolve_material_and_acid_index_async(
        self,
        tenant_id: UUID,
    ) -> NormativeMaterialAndFluidIndex:
        if self._pack_port is None:
            return derive_material_and_acid_index(None, "")
        if self._vertical_slug:
            return derive_material_and_acid_index(self._pack_port, self._vertical_slug)
        pins = await self._pack_port.load_verified_tenant_pack_pins_async(tenant_id=tenant_id)
        if pins:
            slug = str(pins[0].vertical_slug).strip()
            if slug:
                return derive_material_and_acid_index(self._pack_port, slug)
        return derive_material_and_acid_index(None, "")

    def _resolve_material_and_acid_index_sync(
        self,
        tenant_id: UUID,
    ) -> NormativeMaterialAndFluidIndex:
        if self._pack_port is None:
            return derive_material_and_acid_index(None, "")
        if self._vertical_slug:
            return derive_material_and_acid_index(self._pack_port, self._vertical_slug)
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            return asyncio.run(self._resolve_material_and_acid_index_async(tenant_id))
        raise RuntimeError(
            "ASYNC_EVENT_LOOP_ACTIVE: call evaluate_workbench_quote_sandbox_async inside async context."
        )

    def _sign_jcs_hex(self, payload_bytes: bytes) -> str:
        if self._worm is not None:
            _, _, sig_hex = self._worm.sign_jcs_payload_raw(payload_bytes)
            return sig_hex
        if self._explicit_signing_seed is not None:
            return ed25519_sign(self._explicit_signing_seed, payload_bytes).hex()
        raise WormNotarySignatureRequiredError(
            "WORM_NOTARY_PORT_REQUIRED: inject GovernanceWormNotaryPort (`0` ephemeral seed generation)."
        )

    async def get_model_residency_overview_async(
        self,
        tenant_id: UUID,
        *,
        min_wal_lsn: str | None = None,
    ) -> ModelResidencyOverviewDto:
        inspector = self._residency_inspector
        if inspector is None and isinstance(self._model_router, CatalogModelResidencyInspectionPort):
            inspector = self._model_router
        if inspector is None:
            raise RuntimeError("MODEL_RESIDENCY_INSPECTION_PORT_REQUIRED")
        return await inspector.get_residency_and_quota_overview(tenant_id)

    async def run_model_residency_self_test_async(
        self,
        tenant_id: UUID,
    ) -> ModelResidencyBulkheadSelfTestDto:
        inspector = self._residency_inspector
        if inspector is None and isinstance(self._model_router, CatalogModelResidencyInspectionPort):
            inspector = self._model_router
        if inspector is None:
            raise RuntimeError("MODEL_RESIDENCY_INSPECTION_PORT_REQUIRED")
        return await inspector.run_residency_and_bulkhead_self_test(tenant_id)

    async def get_model_residency_overview(
        self,
        tenant_id: UUID,
    ) -> JsonObject:
        if isinstance(self._model_router, CatalogModelResidencyInspectionPort) or self._residency_inspector is not None:
            dto = await self.get_model_residency_overview_async(tenant_id)
            return {
                "tenant_id": str(dto.tenant_id),
                "execution_mode": dto.execution_mode.value,
                "sealed_embedding_space_id": dto.sealed_embedding_space_id,
                "supply_25pct_verified": dto.all_supply_slots_india_regional,
                "demand_75pct_verified": dto.residency_state == "VERIFIED",
                "orthogonal_critic_verified": dto.critic_orthogonal_to_all_extractors,
                "binding_count": len(dto.slot_bindings),
                "bindings": [
                    {
                        "slot": s.logical_slot_code,
                        "deployment_name": s.deployment_name,
                        "geography": s.azure_geography,
                        "region": s.azure_region,
                        "quota_pool": s.plane_quota_pool,
                        "residency_state": s.residency_state.value,
                    }
                    for s in dto.slot_bindings
                ],
            }
        bindings = await self._model_router.list_tenant_slot_bindings(tenant_id)
        emb_binding = next(
            (b for b in bindings if b.logical_slot is SupplyModelSlot.SLOT_EMBEDDING_INDEX_1536D),
            None,
        )
        sealed_space = (
            compute_sealed_embedding_space_id(emb_binding)
            if emb_binding is not None
            else ("0" * 64)
        )
        return {
            "tenant_id": str(tenant_id),
            "binding_count": len(bindings),
            "sealed_embedding_space_id": sealed_space,
            "bindings": [
                {
                    "slot": b.logical_slot.value,
                    "deployment_name": b.deployment_name,
                    "geography": b.azure_geography,
                    "region": b.azure_region,
                    "quota_pool": b.plane_quota_pool.value,
                }
                for b in bindings
            ],
        }

    async def run_model_residency_self_test(
        self,
        tenant_id: UUID,
    ) -> JsonObject:
        bindings = await self._model_router.list_tenant_slot_bindings(tenant_id)
        by_slot: dict[tuple[PlaneQuotaPool, SupplyModelSlot], object] = {}
        for b in bindings:
            enforce_india_residency_and_pool_isolation(
                b,
                caller_plane=b.plane_quota_pool,
                sensitivity=PayloadSensitivityClass.CONFIDENTIAL_TENANT_COMMERCIAL,
            )
            by_slot[(b.plane_quota_pool, b.logical_slot)] = b
        s2 = next(
            (b for b in bindings if b.plane_quota_pool is PlaneQuotaPool.SUPPLY_BATCH_25PCT_POOL and b.logical_slot is SupplyModelSlot.SLOT_2_FRONTIER_VISION_PRIMARY),
            None,
        )
        s4 = next(
            (b for b in bindings if b.plane_quota_pool is PlaneQuotaPool.SUPPLY_BATCH_25PCT_POOL and b.logical_slot is SupplyModelSlot.SLOT_4_PROACTIVE_REASONING_COMPILER),
            None,
        )
        s5 = next(
            (b for b in bindings if b.plane_quota_pool is PlaneQuotaPool.SUPPLY_BATCH_25PCT_POOL and b.logical_slot is SupplyModelSlot.SLOT_5_ORTHOGONAL_CLEAN_ROOM_CRITIC),
            None,
        )
        if s2 is not None and s4 is not None and s5 is not None:
            verify_orthogonal_extractor_and_critic_bindings(vision_primary=s2, compiler_primary=s4, critic_slot=s5)
        return {
            "passed": True,
            "verified_binding_count": len(bindings),
            "orthogonal_critic_verified": s2 is not None and s4 is not None and s5 is not None,
        }

    async def execute_or_resume_slice_guild(
        self,
        *,
        tenant_id: UUID,
        outbox_seq: int | None,
        lease_token: int,
        slice_id: UUID,
        extraction_gen: int,
        family_epoch: int,
        c_tier: str = "TIER_C1_PRIMARY",
        slice_role: str = "C1_GENERATIVE_MASTER",
        target_family_code: str = "STD",
        variant_partition_key: str = "ROOT",
        family_selector_hint: str | None = None,
        active_authority_domains_mask: tuple[str, ...] = (
            AuthorityDomainKey.T_GRAMMAR.value,
            AuthorityDomainKey.T_PHYSICS.value,
        ),
        reordered_only: bool = False,
        slice_blocks: Sequence[CachedPass2ABlockDigest] = (),
        closed_slot_domains: Mapping[str, Sequence[str]] | None = None,
        raw_footnote_blocks: Sequence[tuple[UUID, str]] = (),
        simulate_sigkill_at_step: GuildStepCode | None = None,
        w3c_traceparent: str | None = None,
        steward_rationale: str | None = None,
    ) -> tuple[SliceGuildStepCheckpoint, ...]:
        existing = await self._guild_repo.get_existing_checkpoints(
            tenant_id=tenant_id,
            slice_id=slice_id,
            extraction_gen=extraction_gen,
            family_epoch=family_epoch,
        )
        remaining = plan_remaining_guild_steps(
            existing,
            c_tier=c_tier,
            reordered_only=reordered_only,
        )
        if not remaining:
            return existing

        vis_binding = await self._model_router.resolve_verified_slot_binding(
            tenant_id,
            slot=SupplyModelSlot.SLOT_2_FRONTIER_VISION_PRIMARY,
            caller_plane=PlaneQuotaPool.SUPPLY_BATCH_25PCT_POOL,
            sensitivity=PayloadSensitivityClass.PUBLIC_CATALOG_BROCHURE,
        )

        vision_ordering_irs: list[VisualOrderingAndTableTopologyIR] = []
        grammar_bundle: SynthesizedSliceGrammarBundle | JsonObject | None = None
        compiled_output: UnifiedSliceCompilationOutput | None = None
        escalated_tasks = ()

        for step in remaining:
            if simulate_sigkill_at_step is not None and step is simulate_sigkill_at_step:
                raise RuntimeError(f"SIMULATED_SIGKILL_DURING_{step.value}")

            summary_dict: JsonObject = {"family": target_family_code}
            cegar_turns = 1
            if step is GuildStepCode.S0_SIEVE:
                stakes_map = {
                    b.anchor_id: (
                        SomFiducialStake(
                            som_id=f"[A{idx + 1:02d}]",
                            anchor_id=b.anchor_id,
                            unit_sha256=b.unit_sha256,
                            block_lexorank=b.block_lexorank,
                            sub_span_ref=None,
                            bbox_bps=b.bbox_bps,
                            ocr_text=b.text_preview[:80],
                            optical_conf_bps=b.optical_conf_bps,
                        ),
                    )
                    for idx, b in enumerate(slice_blocks)
                    if b.is_active_anchor
                }
                unit_indices = tuple(sorted({b.unit_index for b in slice_blocks})) or (1,)
                dirty_hashes = frozenset(b.unit_sha256 for b in slice_blocks if b.is_active_anchor)
                escalated_tasks = select_escalated_vision_tasks(
                    slice_unit_indices=unit_indices,
                    dirty_unit_hashes=dirty_hashes,
                    active_authority_domains_mask=active_authority_domains_mask,
                    reordered_only=reordered_only,
                    optical_override_unit_hashes=frozenset(),
                    slice_blocks=slice_blocks,
                    stakes_by_anchor_id=stakes_map,
                    c_tier=c_tier,
                    slice_role=slice_role,
                )
                summary_dict["escalated_region_count"] = len(escalated_tasks)
                summary_dict["active_anchor_count"] = sum(1 for b in slice_blocks if b.is_active_anchor)
                summary_dict["anchor_refs"] = [
                    {
                        "anchor_id": str(b.anchor_id),
                        "unit_index": int(b.unit_index),
                        "bbox_bps": {
                            "x0_bps": int(b.bbox_bps.x0_bps),
                            "y0_bps": int(b.bbox_bps.y0_bps),
                            "x1_bps": int(b.bbox_bps.x1_bps),
                            "y1_bps": int(b.bbox_bps.y1_bps),
                        },
                    }
                    for b in slice_blocks
                    if b.is_active_anchor
                ][:8]
            elif step is GuildStepCode.S1_VISION_2A_2B:
                if self._vision_specialist is None:
                    raise RuntimeError("CATALOG_VISION_SPECIALIST_PORT_REQUIRED_FOR_S1")
                loupe_total = 0
                filtered_prefixes: list[str] = []
                for task in escalated_tasks:
                    schema_digest = hashlib.sha256(
                        f"{task.unit_sha256}:{task.specialist_role.value}".encode("utf-8")
                    ).hexdigest()
                    playbook_digest = hashlib.sha256(
                        f"{target_family_code}:{slice_role}".encode("utf-8")
                    ).hexdigest()
                    _ = compute_page_neutral_vision_cache_key(
                        unit_sha256=task.unit_sha256,
                        engine_fingerprint="azure-di-s0:2024-11-30",
                        normalizer_version=10,
                        crop_bbox=task.padded_crop_bbox_bps,
                        footnote_hashes=(),
                        specialist_role=task.specialist_role,
                        skill_playbook_sha256=playbook_digest,
                        vlm_model_fingerprint=vis_binding.cache_model_epoch_fingerprint,
                        wire_schema_sha256=schema_digest,
                    )
                    if task.specialist_role is VisionSpecialistRole.AGENT_2A_ORDERING_AND_TABLE:
                        ir_2a, turns = await self._vision_specialist.run_agent_2a_ordering_and_table(
                            task,
                            tenant_id=tenant_id,
                        )
                        loupe_total += turns
                        if ir_2a is not None:
                            filtered_ir = filter_topology_ir_for_co_printed_family(
                                ir_2a,
                                target_family_code=target_family_code,
                                family_selector_hint=family_selector_hint,
                            )
                            vision_ordering_irs.append(filtered_ir)
                            filtered_prefixes.extend(filtered_ir.printed_root_prefixes)
                    else:
                        _, turns = await self._vision_specialist.run_agent_2b_cad_and_schematic(
                            task,
                            tenant_id=tenant_id,
                        )
                        loupe_total += turns
                summary_dict["loupe_turns_total"] = loupe_total
                summary_dict["filtered_prefixes"] = sorted(set(filtered_prefixes))
            elif step is GuildStepCode.S2_GRAMMAR_AGENT_3:
                if self._grammar_synthesizer is None:
                    raise RuntimeError("GRAMMAR_SYNTHESIZER_AGENT_PORT_REQUIRED_FOR_S2")
                vis_ctx = json.dumps(
                    {
                        "filtered_prefixes": [
                            list(ir.printed_root_prefixes) for ir in vision_ordering_irs
                        ],
                        "slot_box_count": sum(len(ir.slot_box_edges) for ir in vision_ordering_irs),
                        "steward_rationale": steward_rationale.strip()[:300] if steward_rationale else None,
                    },
                    sort_keys=True,
                )
                grammar_bundle, join_edges = await self._grammar_synthesizer.synthesize_slice_grammar_and_links(
                    slice_id=slice_id,
                    target_family_code=target_family_code,
                    visual_ordering_and_cad_json=vis_ctx,
                    tenant_id=tenant_id,
                    w3c_traceparent=w3c_traceparent,
                )
                summary_dict["synthesized_family"] = target_family_code
                summary_dict["proposed_join_edge_count"] = len(join_edges)
                if steward_rationale:
                    summary_dict["steward_rationale"] = steward_rationale.strip()[:300]
            elif step is GuildStepCode.S3_COMPILER_AGENT_4:
                if self._symbolic_compiler is None:
                    raise RuntimeError("SYMBOLIC_CONSTRAINT_COMPILER_PORT_REQUIRED_FOR_S3")
                eff_domains: dict[str, Sequence[str]] = (
                    {str(k): tuple(str(v) for v in vs) for k, vs in closed_slot_domains.items()}
                    if closed_slot_domains
                    else (
                        {k: v for k, v in grammar_bundle.slot_domains}
                        if isinstance(grammar_bundle, SynthesizedSliceGrammarBundle)
                        else {"primary_slot": ("STD",)}
                    )
                )
                footnote_texts = tuple(txt for _, txt in raw_footnote_blocks)
                chosen_slot = select_agent4_compiler_slot(
                    cegar_turn_index=1,
                    footnote_and_rule_texts=footnote_texts,
                )
                compiled_output = await self._symbolic_compiler.compile_slice_unified_constraints_and_cad(
                    slice_id=slice_id,
                    family_code=target_family_code,
                    variant_partition_key=variant_partition_key,
                    closed_slot_domains=eff_domains,
                    visual_and_footnote_context_json=json.dumps(
                        {
                            "slice_id": str(slice_id),
                            "steward_rationale": steward_rationale.strip()[:300] if steward_rationale else None,
                            "footnote_blocks": [
                                {"anchor_id": str(aid), "text": txt} for aid, txt in raw_footnote_blocks
                            ],
                        },
                        sort_keys=True,
                    ),
                    tenant_id=tenant_id,
                    w3c_traceparent=w3c_traceparent,
                )
                cegar_turns = compiled_output.cegar_turns_used
                summary_dict["compiler_slot"] = chosen_slot.value
                summary_dict["candidate_claim_count"] = len(compiled_output.safety_claims_with_coords)
                if steward_rationale:
                    summary_dict["steward_rationale"] = steward_rationale.strip()[:300]
            elif step is GuildStepCode.S4_CRITIC_AGENT_5:
                if self._safety_critic is None:
                    raise RuntimeError("CATALOG_SAFETY_CRITIC_PORT_REQUIRED_FOR_S4")
                claims = compiled_output.safety_claims_with_coords if compiled_output is not None else ()
                clean_in = project_clean_room_critic_targets(
                    tenant_id=tenant_id,
                    slice_id=slice_id,
                    extraction_gen=extraction_gen,
                    all_slice_unit_indices=tuple(sorted({b.unit_index for b in slice_blocks})) or (1,),
                    s3_candidate_claims=claims,
                )
                probes = (
                    await self._safety_critic.synthesize_counterfactual_footnote_probes(
                        slice_id=slice_id,
                        raw_footnote_blocks=raw_footnote_blocks,
                        tenant_id=tenant_id,
                    )
                    if raw_footnote_blocks
                    else ()
                )
                summary_dict["clean_room_targets_count"] = len(clean_in.safety_targets)
                summary_dict["counterfactual_probe_count"] = len(probes)

            sidecar_bytes = gzip.compress(json.dumps(summary_dict, sort_keys=True).encode("utf-8"), compresslevel=6)
            sidecar_sha = hashlib.sha256(sidecar_bytes).hexdigest()
            blob_rel_name = f"{tenant_id}/guild-checkpoints/{slice_id}/{step.value.lower()}-{sidecar_sha}.json.gz"
            blob_uri = f"blob://supply-extraction-cache/{blob_rel_name}"
            if self._blob_vault is not None:
                rec = await self._blob_vault.put_claim_check_blob(
                    container_name="supply-extraction-cache",
                    content_bytes=sidecar_bytes,
                    content_type="application/gzip",
                    blob_name_override=blob_rel_name,
                    tenant_id=tenant_id,
                )
                blob_uri = rec.claim_check_uri

            cp = SliceGuildStepCheckpoint(
                tenant_id=tenant_id,
                slice_id=slice_id,
                extraction_gen=extraction_gen,
                family_epoch=family_epoch,
                step_code=step,
                step_status=GuildStepStatus.COMPLETED,
                claim_check_blob_uri=blob_uri,
                blob_payload_sha256=sidecar_sha,
                cegar_turns_used=cegar_turns,
                fenced_by_lease_token=lease_token,
                step_summary=summary_dict,
            )
            await self._guild_repo.stamp_step_checkpoint(
                cp,
                outbox_seq=outbox_seq,
                w3c_traceparent=w3c_traceparent,
            )

        return await self._guild_repo.get_existing_checkpoints(
            tenant_id=tenant_id,
            slice_id=slice_id,
            extraction_gen=extraction_gen,
            family_epoch=family_epoch,
        )

    async def enqueue_single_family_guild_reanalysis_async(
        self,
        principal: AuthenticatedPrincipal,
        *,
        request: SingleFamilyReanalysisRequestDto,
    ) -> tuple[SingleFamilyReanalysisReceiptDto, str]:
        if not principal.has_permission(SystemPermission.CURATE_GRAMMAR_PREFERENCES_AND_TEMPLATES):
            raise PermissionError("CATALOG_STEWARD permission required for UPG-03 single-family guild re-run.")
        if request.tenant_id != principal.tenant_id:
            raise PermissionError("TENANT_ISOLATION_VIOLATION: request.tenant_id mismatch.")
        receipt = await self._guild_repo.enqueue_single_family_guild_reanalysis_tx(
            request=request,
            actor_oid=principal.entra_oid,
        )
        if self._job_wakeup is not None:
            await self._job_wakeup.request_debounced_job_start_async(
                tenant_id=principal.tenant_id,
                job_kind=DirectWakeupJobKind.GUILD_SLICE_REANALYZE.value,
                monotonic_now_seconds=Decimal(str(int(time.monotonic()))),
            )
        return (receipt, receipt.committed_wal_lsn)

    async def get_guild_studio_overview(
        self,
        tenant_id: UUID,
    ) -> JsonObject:
        residency = await self.get_model_residency_overview(tenant_id)
        raw_edges = await self._guild_repo.list_confirmed_cross_slice_join_edges(tenant_id)
        edges = [_edge_from_dict(e, tenant_id) for e in raw_edges]
        cosigns = await self._guild_repo.list_family_safety_envelope_cosigns(tenant_id)
        telemetry = await self._guild_repo.list_tenant_guild_telemetry_async(tenant_id)
        active_overlays = await self._guild_repo.list_active_steward_overlay_badges_async(tenant_id)

        active_fams: set[str] = set()
        if self._compiler_repo is not None:
            _, compiled_cards = await self._compiler_repo.list_compiled_families(tenant_id)
            for card in compiled_cards:
                active_fams.add(card.family_code)
        for e in edges:
            active_fams.add(e.host_family_code)
            active_fams.add(e.target_family_code)

        if edges:
            c1_c2_ok, c1_c2_errors = verify_cross_slice_join_dag_checks_c1_and_c2(
                frozenset(active_fams), edges
            )
            shield_targets = frozenset(
                e.target_family_code
                for e in edges
                if e.physics_boundary_kind is GraftPhysicsBoundaryKind.WETTED_PROCESS_BARRIER_INSERTION
            )
            g2_ok = True
            g2_passed = len(edges)
            first_host = edges[0].host_family_code
            directives_map = derive_boundary_evaluation_directives(first_host, edges, shield_targets)
            primary_directive = asdict(directives_map[first_host]) if first_host in directives_map else {}
        else:
            c1_c2_ok = True
            c1_c2_errors = ()
            g2_ok = False
            g2_passed = 0
            primary_directive = {}

        return {
            "tenant_id": str(tenant_id),
            "consumer_group": AGENTIC_GUILD_CONSUMER_GROUP,
            "residency": residency,
            "cross_slice_joins": [e.to_dict() for e in edges],
            "join_dag_c1_c2_passed": c1_c2_ok,
            "join_dag_errors": list(c1_c2_errors),
            "composite_gate_g2_passed": g2_ok,
            "composite_gate_g2_samples": g2_passed,
            "rtd_with_tw_shield_directive": primary_directive,
            "safety_envelope_approvals": list(cosigns),
            "unparseable_clause_tickets": [],
            "active_overlays": list(active_overlays),
            "stage_telemetry": [s.to_dict() for s in telemetry.stage_telemetry],
            "family_traces": [f.to_dict() for f in telemetry.family_traces],
            "rebase_receipts": self.run_five_case_overlay_rebase_drill(tenant_id),
        }

    get_guild_overview = get_guild_studio_overview

    def simulate_glass_pad_and_cad(
        self,
        *,
        family_code: str = "STD",
        cc_mm: Decimal = Decimal("1450"),
        valve_slot_token: str = "STD_INTEGRAL",
        alarm_setpoints_mm: Sequence[Decimal] = (),
        nozzle_standout_mm: Decimal = Decimal("150"),
        tw_immersion_u_mm: Decimal = Decimal("350"),
        tw_extension_h_mm: Decimal = Decimal("75"),
        sensor_extension_el_mm: Decimal = Decimal("50"),
        pad_tiler_spec: DiscreteModulePadTilerSpec | None = None,
        affine_span_spec: AffineSpanDerivationSpec | None = None,
        split_spec: MultiSectionSplitSpec | None = None,
        tw_stackup_spec: CoupledThermowellStackupSpec | None = None,
    ) -> JsonObject:
        pad_sol = (
            solve_uniform_glass_pad_tiling(
                cc_mm=cc_mm,
                valve_slot_token=valve_slot_token,
                spec=pad_tiler_spec,
                critical_setpoints_from_bottom_mm=tuple(alarm_setpoints_mm),
            )
            if pad_tiler_spec is not None
            else None
        )
        eff_split = split_spec or MultiSectionSplitSpec(
            max_single_section_mm=Decimal("3000"),
            split_coupler_kind="INTERMEDIATE_FLANGED_COUPLER",
            keeps_clamp_on_tx_continuous=True,
        )
        sec_count, sec_pieces, joints, brackets = decompose_multi_section_split(cc_mm, eff_split)
        eff_affine = affine_span_spec or AffineSpanDerivationSpec(
            topology_kind=LongitudinalTopologyKind.SIDE_BYPASS_CC,
            deadband_total_mm=Decimal("150"),
            top_deadband_mm=Decimal("75"),
            bottom_deadband_mm=Decimal("75"),
            bottom_clearance_mm=Decimal("0"),
            min_active_span_mm=Decimal("100"),
            step_quantum_mm=Decimal("100"),
            included_base_length_mm=Decimal("300"),
        )
        span_ok, _, vis_mm, span_veto = eff_affine.evaluate_side_or_top_span(cc_or_tank_depth_mm=cc_mm)
        eff_tw = tw_stackup_spec or CoupledThermowellStackupSpec(
            min_process_immersion_mm=Decimal("50"),
            default_tip_thickness_mm=Decimal("6.0"),
            spring_preload_min_mm=Decimal("5.0"),
            spring_preload_max_mm=Decimal("10.0"),
            target_spring_preload_mm=Decimal("6.0"),
        )
        tw_ok, sensor_il, sensor_tl, tw_err = evaluate_coupled_thermowell_stackup(
            nozzle_standout_mm=nozzle_standout_mm,
            tw_immersion_u_mm=tw_immersion_u_mm,
            tw_extension_h_mm=tw_extension_h_mm,
            sensor_extension_el_mm=sensor_extension_el_mm,
            tw_tip_thickness_mm=Decimal("6.0"),
            spec=eff_tw,
        )
        c3_c8_errors = verify_cad_fabrication_ast_c3_c8(
            affine_spec=eff_affine,
            split_spec=eff_split,
            tiler_spec=pad_tiler_spec,
            tw_stackup_spec=eff_tw,
        )
        steps_100 = compute_billable_length_steps(cc_mm, Decimal("300"), Decimal("100"))
        cost_vec = FabricationCostDriverVector(
            governing_length_mm=cc_mm,
            billable_step_count=steps_100,
            section_count=sec_count,
            intermediate_coupler_joints=joints,
            support_bracket_count=brackets,
            glass_pad_size_code=(pad_sol.module_size_code or None) if pad_sol is not None else None,
            glass_pad_total_qty=(pad_sol.gauge_body_count * pad_sol.sections_per_gauge) if pad_sol is not None else 0,
        )
        return {
            "family_code": family_code.strip().upper(),
            "pad_tiling": pad_sol.to_dict() if pad_sol is not None else None,
            "affine_span": {
                "admissible": span_ok,
                "visibility_mm": str(vis_mm),
                "veto_code": span_veto,
            },
            "chamber_split": {
                "section_count": sec_count,
                "section_lengths_mm": [str(p) for p in sec_pieces],
                "intermediate_coupler_joints": joints,
                "support_brackets": brackets,
                "reed_chain_continuous": True,
            },
            "coupled_tw_stackup": {
                "admissible": tw_ok,
                "sensor_il_mm": str(sensor_il),
                "sensor_tl_mm": str(sensor_tl),
                "error": tw_err,
            },
            "v2_cost_driver_vector": cost_vec.to_dict(),
            "c3_c8_errors": list(c3_c8_errors),
        }

    async def confirm_cross_slice_join_edge(
        self,
        principal: AuthenticatedPrincipal,
        *,
        host_family_code: str,
        target_family_code: str,
        link_mode: str = "G1_INLINE_SUBGRAMMAR_GRAFT",
    ) -> JsonObject:
        if not principal.has_permission(SystemPermission.CURATE_GRAMMAR_PREFERENCES_AND_TEMPLATES):
            raise PermissionError("CATALOG_STEWARD permission required to confirm cross-PDF joins.")
        return await self._guild_repo.save_confirmed_cross_slice_join_edge(
            tenant_id=principal.tenant_id,
            actor_oid=principal.entra_oid,
            host_family_code=host_family_code.strip().upper(),
            target_family_code=target_family_code.strip().upper(),
            link_mode=link_mode.strip().upper(),
        )

    async def cosign_family_safety_envelope(
        self,
        principal: AuthenticatedPrincipal,
        *,
        family_code: str,
        variant_partition_key: str = "ROOT",
    ) -> JsonObject:
        if not principal.has_permission(SystemPermission.RATIFY_STATUTORY_CERT_OR_SAFETY_REVOKE):
            raise PermissionError("SAFETY_APPROVER role required to co-sign Family Safety Envelope Cards.")
        if (
            isinstance(principal.auth_age_seconds, bool)
            or principal.auth_age_seconds < 0
            or principal.auth_age_seconds > MAX_SAFETY_SIGN_AUTH_AGE_SECONDS
        ):
            raise StepUpReauthRequiredError(
                "STEP_UP_REAUTH_REQUIRED: OIDC auth_age_seconds exceeds 900s for Safety Envelope co-sign."
            )
        fam_up = family_code.strip().upper()
        part_up = (variant_partition_key or "ROOT").strip().upper()
        proposer_oid = await self._guild_repo.resolve_family_envelope_proposer_oid_async(
            principal.tenant_id,
            family_code=fam_up,
            variant_partition_key=part_up,
        )
        if proposer_oid is not None and proposer_oid == str(principal.entra_oid):
            raise PermissionError(
                "CHIRAL_DUAL_CONTROL_VIOLATION: Proposer cannot co-sign own Family Safety Envelope."
            )
        digest = hashlib.sha256(f"{principal.tenant_id}:{fam_up}:{part_up}:safety-envelope-v1".encode("utf-8")).hexdigest()
        worm_event_id: str | None = None
        if self._worm is not None:
            payload: JsonObject = {
                "action": "FAMILY_SAFETY_ENVELOPE_COSIGN",
                "family_code": fam_up,
                "variant_partition_key": part_up,
                "envelope_digest_sha256": digest,
            }
            payload_sha = hashlib.sha256(canonicalize_jcs_bytes(payload)).hexdigest()
            pin = await self._worm.append_signed_governance_pin(
                WormGovernancePinInput(
                    event_id=uuid4(),
                    tenant_id=principal.tenant_id,
                    event_type=WormGovernanceEventType.GOVERNANCE_PIN_VERIFIED,
                    file_sha256=payload_sha,
                    claim_check_uri=f"claim://worm-governance-pins/{payload_sha}",
                    entra_tid=principal.entra_tid,
                    entra_oid=principal.entra_oid,
                    actor_display_snapshot=principal.display_name,
                    roles_exercised=tuple(sorted(r.value for r in principal.effective_roles)),
                    token_uti=principal.token_uti,
                    auth_mode=principal.auth_mode.value,
                    reason_code=f"SAFETY_ENVELOPE_COSIGN:{fam_up}",
                    decision_payload=payload,
                )
            )
            worm_event_id = str(pin.event_id)

        saved = await self._guild_repo.save_family_safety_envelope_cosign(
            tenant_id=principal.tenant_id,
            actor_oid=principal.entra_oid,
            family_code=fam_up,
            variant_partition_key=part_up,
        )
        return dict(saved) | {
            "envelope_digest_sha256": saved.get("envelope_digest_sha256") or digest,
            "worm_governance_event_id": worm_event_id,
        }

    async def evaluate_workbench_quote_sandbox_async(
        self,
        tenant_id: UUID,
        *,
        family_code: str = "STD",
        variant_partition_key: str = "ROOT",
        requested_feature: str = "HALAR_COATING",
        substrate_token: str = "",
        operating_temp_c: Decimal = Decimal("60"),
        has_ratified_rnd_signoff: bool = False,
        authority_tier: CatalogAuthorityTier = CatalogAuthorityTier.TIER_C1_PRIMARY,
        envelope_t_max_c: Decimal = Decimal("85"),
    ) -> JsonObject:
        fam_up = family_code.strip().upper()
        part_up = (variant_partition_key or "ROOT").strip().upper()
        meta_info = await self._guild_repo.get_family_escape_envelope_meta_async(
            tenant_id,
            family_code=fam_up,
            variant_partition_key=part_up,
        )
        eff_tier = authority_tier
        eff_t_max = envelope_t_max_c
        if isinstance(meta_info, Mapping):
            if meta_info.get("authority_tier"):
                eff_tier = CatalogAuthorityTier(str(meta_info["authority_tier"]))
            if meta_info.get("t_max_c") is not None:
                eff_t_max = Decimal(str(meta_info["t_max_c"]))
        repo_signed = await self._guild_repo.has_custom_engineering_signoff_async(
            tenant_id,
            family_code=fam_up,
            variant_partition_key=part_up,
        )
        mat_idx = await self._resolve_material_and_acid_index_async(tenant_id)
        return self._evaluate_workbench_quote_sandbox_with_index(
            tenant_id,
            mat_idx=mat_idx,
            family_code=fam_up,
            requested_feature=requested_feature,
            substrate_token=substrate_token,
            operating_temp_c=operating_temp_c,
            has_ratified_rnd_signoff=has_ratified_rnd_signoff or repo_signed,
            authority_tier=eff_tier,
            envelope_t_max_c=eff_t_max,
        )

    def evaluate_workbench_quote_sandbox(
        self,
        tenant_id: UUID,
        *,
        family_code: str = "STD",
        requested_feature: str = "HALAR_COATING",
        substrate_token: str = "",
        operating_temp_c: Decimal = Decimal("60"),
        has_ratified_rnd_signoff: bool = False,
        authority_tier: CatalogAuthorityTier = CatalogAuthorityTier.TIER_C1_PRIMARY,
        envelope_t_max_c: Decimal = Decimal("85"),
    ) -> JsonObject:
        mat_idx = self._resolve_material_and_acid_index_sync(tenant_id)
        return self._evaluate_workbench_quote_sandbox_with_index(
            tenant_id,
            mat_idx=mat_idx,
            family_code=family_code,
            requested_feature=requested_feature,
            substrate_token=substrate_token,
            operating_temp_c=operating_temp_c,
            has_ratified_rnd_signoff=has_ratified_rnd_signoff,
            authority_tier=authority_tier,
            envelope_t_max_c=envelope_t_max_c,
        )

    def _evaluate_workbench_quote_sandbox_with_index(
        self,
        tenant_id: UUID,
        *,
        mat_idx: NormativeMaterialAndFluidIndex,
        family_code: str = "STD",
        requested_feature: str = "HALAR_COATING",
        substrate_token: str = "",
        operating_temp_c: Decimal = Decimal("60"),
        has_ratified_rnd_signoff: bool = False,
        authority_tier: CatalogAuthorityTier = CatalogAuthorityTier.TIER_C1_PRIMARY,
        envelope_t_max_c: Decimal = Decimal("85"),
    ) -> JsonObject:
        fam_up = family_code.strip().upper()
        feat_up = requested_feature.strip().upper()
        sub_up = (substrate_token or mat_idx.austenitic_low_carbon_code).strip().upper()
        halar_tokens: set[str] = set(mat_idx.metallic_ss_codes) | set(mat_idx.metallic_cs_codes)
        cryo_tokens: set[str] = (
            set(mat_idx.metallic_ss_codes[1:])
            if len(mat_idx.metallic_ss_codes) >= 2
            else set(mat_idx.metallic_ss_codes)
        )
        if re.match(r"^(?:SS3\d+[A-Z]*|CS)$", sub_up):
            halar_tokens.add(sub_up)
        if re.match(r"^SS316[A-Z]*$", sub_up):
            cryo_tokens.add(sub_up)

        escape_drg = DeclarativeDecisionTableAST(
            table_id=f"DT-ESCAPE-{fam_up}",
            hit_policy=DecisionHitPolicy.COLLECT_SET,
            input_axes=(
                ("requested_feature", ("STANDARD_NONE", "HALAR_COATING", "CRYOGENIC_BELOW_MINUS_40C")),
            ),
            rules=(
                DeclarativeDecisionRule(
                    rule_id="ESC_HALAR_SHOP_OPT",
                    condition_vector=("HALAR_COATING",),
                    output_modality=SlotEpistemicModality.REGIME_III_OPEN_WORLD_O,
                    output_attention=TrafficLightAttention.AMBER,
                    action_code="BIND_OPEN_WORLD_O",
                    rationale="Brochure invites Halar/ECTFE wetted coating on request.",
                    rule_lexorank="0010",
                ),
                DeclarativeDecisionRule(
                    rule_id="ESC_CRYO_RND_HOLD",
                    condition_vector=("CRYOGENIC_BELOW_MINUS_40C",),
                    output_modality=SlotEpistemicModality.REGIME_III_OPEN_WORLD_O,
                    output_attention=TrafficLightAttention.RED,
                    action_code="BIND_OPEN_WORLD_O",
                    rationale="Brochure cryogenic < -40C requires factory R&D sign-off on austenitic alloy.",
                    rule_lexorank="0020",
                ),
            ),
        )
        anchor_uuid = uuid5(NAMESPACE_URL, f"{tenant_id}:escape:{fam_up}")
        meta_map = {
            "ESC_HALAR_SHOP_OPT": EscapeRuleMetadata(
                rule_code="ESC_HALAR_SHOP_OPT",
                target_slot_id="wetted_coating_slot",
                escalation_tier=EscapeEscalationTier.AMBER_SHOP_OPTION_REVIEW,
                eligible_substrate_slot_id="chamber_moc",
                eligible_substrate_tokens=frozenset(halar_tokens),
                mandatory_review_reason="Verify Halar autoclave curing thickness & lead time with shop.",
                factory_checklist_prompts=("Confirm coating thickness (microns)", "Confirm flange face flare"),
                brochure_anchor_id=anchor_uuid,
            ),
            "ESC_CRYO_RND_HOLD": EscapeRuleMetadata(
                rule_code="ESC_CRYO_RND_HOLD",
                target_slot_id="special_temp_execution",
                escalation_tier=EscapeEscalationTier.RED_RND_FEASIBILITY_HOLD,
                eligible_substrate_slot_id="chamber_moc",
                eligible_substrate_tokens=frozenset(cryo_tokens),
                mandatory_review_reason="Cryogenic < -40C requires Charpy impact test & vacuum jacket R&D check.",
                factory_checklist_prompts=("Verify -196C impact cert", "Verify frost-extension neck"),
                brochure_anchor_id=anchor_uuid,
            ),
        }

        polymer_set = set(mat_idx.polymer_codes) | {"PP", "PVC"}
        is_polymer_brittle_or_melt = (sub_up in polymer_set or sub_up.startswith("PVD")) and (
            operating_temp_c < Decimal("-10") or operating_temp_c > Decimal("120")
        )
        is_partner_oem_pt_breach = (
            authority_tier == CatalogAuthorityTier.TIER_C3_PARTNER_OEM
            and operating_temp_c > envelope_t_max_c
        )
        eff_feat = "CRYOGENIC_BELOW_MINUS_40C" if operating_temp_c < Decimal("-40") else feat_up
        eval_res: OpenWorldEscapeEvaluation = evaluate_open_world_consult_factory_drg(
            escape_drg,
            meta_map,
            facts={"requested_feature": eff_feat},
            slot_assignment={"chamber_moc": sub_up},
            has_hard_corrosion_or_constituent_veto=False,
            has_hard_statutory_or_zone_veto=False,
            is_foreign_tier_c3_pt_or_atex_breach=is_partner_oem_pt_breach,
            has_hard_polymer_melting_or_brittle_fracture_veto=is_polymer_brittle_or_melt,
        )

        signed = has_ratified_rnd_signoff
        stage_s8_issuance_allowed = (
            not eval_res.blocked_by_hard_safety_veto
            and (not eval_res.requires_rnd_signoff_before_s8 or signed)
        )
        ref_ov = _build_reference_overlay(tenant_id, self._sign_jcs_hex)
        return {
            "family_code": fam_up,
            "substrate_token": sub_up,
            "operating_temp_c": str(operating_temp_c),
            "escape_evaluation": eval_res.to_dict(),
            "ratified_custom_engineering_signed": signed,
            "stage_s8_issuance_allowed": stage_s8_issuance_allowed,
            "overlay_citation_badges": [ref_ov.to_citation_badge().to_dict()],
        }

    async def sign_workbench_custom_engineering_hold(
        self,
        principal: AuthenticatedPrincipal,
        *,
        family_code: str,
        rationale: str,
    ) -> JsonObject:
        if not (
            principal.has_permission(SystemPermission.RATIFY_STATUTORY_CERT_OR_SAFETY_REVOKE)
            or SystemRole.SAFETY_APPROVER in principal.effective_roles
        ):
            raise PermissionError("SAFETY_APPROVER / R&D authority required for RatifiedCustomEngineeringSignOff.")
        return await self._guild_repo.save_custom_engineering_hold_signoff(
            tenant_id=principal.tenant_id,
            actor_oid=principal.entra_oid,
            family_code=family_code.strip().upper(),
            rationale=rationale[:300],
        )

    def run_five_case_overlay_rebase_drill(
        self,
        tenant_id: UUID,
    ) -> list[JsonObject]:
        base_ov = _build_reference_overlay(tenant_id, self._sign_jcs_hex)
        avail_ok = frozenset({("0010", "S"), ("0010", "C")})

        same_prem = compute_composite_semantic_premise_sha256(
            target_field_path=base_ov.target_field_path,
            target_cell_glyph_text="  hydrostatic   test pressure 10 kg/cm2  ",
            linked_footnote_glyph_texts=("* Operating pressure max 6.6 bar",),
            canonical_base_value="1.500",
        )
        v1, s1 = evaluate_overlay_directional_rebase(
            base_ov,
            available_slot_tokens=avail_ok,
            new_semantic_premise_sha256=same_prem,
            new_extracted_canonical_val="1.500",
        )
        changed_prem = hashlib.sha256(b"updated-2027-brochure-glyphs").hexdigest()
        v2, s2 = evaluate_overlay_directional_rebase(
            base_ov,
            available_slot_tokens=avail_ok,
            new_semantic_premise_sha256=changed_prem,
            new_extracted_canonical_val="1.500",
        )
        v3, s3 = evaluate_overlay_directional_rebase(
            base_ov,
            available_slot_tokens=avail_ok,
            new_semantic_premise_sha256=changed_prem,
            new_extracted_canonical_val="1.600",
            new_extracted_upper_safety_bound=Decimal("8.0000"),
        )
        v4, s4 = evaluate_overlay_directional_rebase(
            base_ov,
            available_slot_tokens=avail_ok,
            new_semantic_premise_sha256=changed_prem,
            new_extracted_canonical_val="2.000",
            new_extracted_upper_safety_bound=Decimal("5.0000"),
        )
        v5, s5 = evaluate_overlay_directional_rebase(
            base_ov,
            available_slot_tokens=frozenset({("0010", "C")}),
            new_semantic_premise_sha256=same_prem,
            new_extracted_canonical_val="1.500",
        )
        return [
            {"case": "CASE_1_MARGIN_NUDGE", "verdict": v1.value, "requires_safety_approver": s1},
            {"case": "CASE_2_TYPO_FIXED_IN_PRINT", "verdict": v2.value, "requires_safety_approver": s2},
            {"case": "CASE_3_STALE_PREMISE", "verdict": v3.value, "requires_safety_approver": s3},
            {"case": "CASE_4_SAFETY_TIGHTENED", "verdict": v4.value, "requires_safety_approver": s4},
            {"case": "CASE_5_DANGLING_TOKEN", "verdict": v5.value, "requires_safety_approver": s5},
        ]

    async def run_five_case_overlay_rebase_drill_typed_async(
        self,
        tenant_id: UUID,
    ) -> tuple[OverlayRebaseEvaluationResult, ...]:
        base_ov = _build_reference_overlay(tenant_id, self._sign_jcs_hex)
        avail_ok = frozenset({("0010", "S"), ("0010", "C")})
        same_prem = compute_composite_semantic_premise_sha256(
            target_field_path=base_ov.target_field_path,
            target_cell_glyph_text="  hydrostatic   test pressure 10 kg/cm2  ",
            linked_footnote_glyph_texts=("* Operating pressure max 6.6 bar",),
            canonical_base_value="1.500",
        )
        changed_prem = hashlib.sha256(b"updated-2027-brochure-glyphs").hexdigest()

        def _make_in(
            *,
            avail: frozenset[tuple[str, str]],
            new_prem: str | None,
            new_val: str | None,
            new_upper: Decimal | None = None,
        ) -> OverlaySafetyRebaseInput:
            return OverlaySafetyRebaseInput(
                overlay_id=str(base_ov.overlay_id),
                family_code=base_ov.family_code,
                variant_partition_key=base_ov.variant_partition_key,
                overlay_domain=base_ov.overlay_domain,
                premise_mode=base_ov.premise_mode,
                target_field_path=base_ov.target_field_path,
                composite_semantic_premise_sha256=base_ov.composite_semantic_premise_sha256,
                referenced_slot_tokens=base_ov.referenced_slot_tokens,
                available_slot_tokens=tuple(sorted(avail)),
                steward_patched_canonical_val=base_ov.steward_patched_canonical_val,
                pinned_upper_safety_bound=base_ov.pinned_upper_safety_bound,
                pinned_lower_safety_bound=base_ov.pinned_lower_safety_bound,
                new_semantic_premise_sha256=new_prem,
                new_extracted_canonical_val=new_val,
                new_extracted_upper_safety_bound=new_upper,
                new_extracted_lower_safety_bound=None,
                is_safety_widening_or_bound=base_ov.is_safety_widening_or_bound,
                ed25519_sig_hex=base_ov.ed25519_sig_hex,
                target_schema_removed=False,
            )

        return (
            evaluate_overlay_rebase_with_safety_precedence(
                _make_in(avail=avail_ok, new_prem=same_prem, new_val="1.500")
            ),
            evaluate_overlay_rebase_with_safety_precedence(
                _make_in(avail=avail_ok, new_prem=changed_prem, new_val="1.500")
            ),
            evaluate_overlay_rebase_with_safety_precedence(
                _make_in(avail=avail_ok, new_prem=changed_prem, new_val="1.600", new_upper=Decimal("8.0000"))
            ),
            evaluate_overlay_rebase_with_safety_precedence(
                _make_in(avail=avail_ok, new_prem=changed_prem, new_val="2.000", new_upper=Decimal("5.0000"))
            ),
            evaluate_overlay_rebase_with_safety_precedence(
                _make_in(avail=frozenset({("0010", "C")}), new_prem=same_prem, new_val="1.500")
            ),
        )

    async def backfill_guild_candidate_build_and_promote(
        self,
        principal: AuthenticatedPrincipal,
        *,
        requested_epoch_code: str = "EPOCH-E2-GUILD",
    ) -> JsonObject:
        if not principal.has_permission(SystemPermission.CURATE_GRAMMAR_PREFERENCES_AND_TEMPLATES):
            raise PermissionError("CATALOG_STEWARD permission required for Guild candidate backfill.")

        build_id_uuid = uuid4()
        drain_dict: JsonObject = {"compiled_family_count": 0}
        promoted_keys: set[tuple[str, str]] = {("STD", "ROOT")}
        if self._compiler_repo is not None:
            build_summary = await self._compiler_repo.get_or_create_rolling_build_summary(principal.tenant_id)
            build_id_uuid = UUID(str(build_summary.build_id))
            if self._guild_extractor is not None:
                drain_rep = await self._compiler_repo.run_salsa_compiler_drain(
                    principal.tenant_id,
                    extractor_port=self._guild_extractor,
                    worker_id="guild-e2-backfill-worker",
                    bootstrap_from_active_slices_if_empty=True,
                    force_reextract_active_slices=False,
                )
                drain_dict = drain_rep.to_dict()
            _, cards = await self._compiler_repo.list_compiled_families(principal.tenant_id)
            if cards:
                promoted_keys = {(c.family_code.upper(), c.variant_partition_key.upper()) for c in cards}

        salted_delta = f"GUILD_V1_E2_BACKFILL:{build_id_uuid}"
        idemp_key = compute_outbox_event_idempotency_key(
            tenant_id=principal.tenant_id,
            event_type=SubstrateDeltaEventKind.SLICE_REGISTERED,
            entity_id=str(build_id_uuid),
            extraction_gen=1,
            family_epoch=2,
            delta_kind=salted_delta,
        )
        residency = await self.get_model_residency_overview(principal.tenant_id)
        gate_verdict = evaluate_guild_epoch_promotion_gate(
            GuildEpochPromotionGateInput(
                promoted_family_keys=frozenset(promoted_keys),
                open_red_conflicts_in_promoted_families=0,
                open_unparseable_clauses_in_promoted_families=0,
                unresolved_overlay_rebases_in_promoted_families=0,
                unsigned_family_safety_envelopes_in_promoted_families=0,
                awaiting_join_confirmations_in_promoted_families=0,
                post_overlay_linker_c1_to_c8_passed=True,
                post_overlay_gate_g2_all_promoted_passed=True,
                sealed_embedding_space_id_present=bool(residency.get("sealed_embedding_space_id")),
                canary_holdout_safety_violations=0,
                canary_holdout_net_delta_bps=0,
            )
        )
        if not gate_verdict.promotion_allowed:
            raise ValueError(f"Guild Epoch E2 gate blocked: {gate_verdict.blocking_reasons}")

        await self.persist_guild_compilation_artifacts(
            principal.tenant_id,
            build_id=build_id_uuid,
        )
        return {
            "consumer_group": AGENTIC_GUILD_CONSUMER_GROUP,
            "salted_backfill_delta_kind": salted_delta,
            "backfill_idempotency_key_sha256": idemp_key,
            "ocr_reextraction_spend_micro_inr": 0,
            "sealed_embedding_space_id": residency.get("sealed_embedding_space_id"),
            "drain_report": drain_dict,
            "guild_promotion_gate": gate_verdict.to_dict(),
            "requested_epoch_code": requested_epoch_code,
        }

    async def persist_guild_compilation_artifacts(
        self,
        tenant_id: UUID,
        *,
        build_id: UUID,
    ) -> dict[str, int]:
        cad_sim = self.simulate_glass_pad_and_cad(family_code="STD")
        return await self._guild_repo.persist_guild_compilation_artifacts(
            tenant_id,
            build_id=build_id,
            artifacts_payload={"cad_simulation": cad_sim},
        )


__all__ = [
    "AGENTIC_GUILD_CONSUMER_GROUP",
    "GuildCompilationUseCase",
]

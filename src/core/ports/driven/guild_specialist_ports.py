"""Ring 3A Driven Ports for Neuro-Symbolic Catalog Guild Specialists & Step Checkpointing (`Q-SS-14..21`).

Pure Python 3.12 Typing Protocols and frozen DTOs (`0` SDKs, `0` floats, `0` `Any`).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType
from typing import Protocol, runtime_checkable
from uuid import UUID

from src.core.contexts.catalog_stewardship.guild_extraction.guild_orchestration import (
    CandidateSafetyClaimWithCoordinate,
    SliceGuildStepCheckpoint,
)
from src.core.contexts.catalog_stewardship.guild_extraction.safety_consensus_critic import (
    BlindCropCriticReading,
    BlindEscapeClauseAuditReading,
    CounterfactualSafetyProbe,
)
from src.core.contexts.catalog_stewardship.guild_extraction.vision_perception import (
    EscalatedVisionRegionTask,
    VisualCadAndWiringObservationIR,
    VisualOrderingAndTableTopologyIR,
)
from src.core.contexts.catalog_stewardship.ontology_and_morphology.cross_pdf_grafting import (
    CrossSliceJoinEdge,
)
from src.core.contexts.catalog_stewardship.safety_engineering.brochure_constraint_drg import (
    FamilyBrochureConstraintBundle,
)
from src.core.contexts.catalog_stewardship.safety_engineering.cad_fabrication_formulas import (
    AffineSpanDerivationSpec,
    CoupledThermowellStackupSpec,
    DiscreteModulePadTilerSpec,
    MultiSectionSplitSpec,
)
from src.core.contexts.catalog_stewardship.safety_engineering.open_world_escape_drg import (
    EscapeRuleMetadata,
)
from src.core.contexts.platform_operations.model_routing_policy import (
    ModelSlotBindingSpec,
    PayloadSensitivityClass,
    PlaneQuotaPool,
    SupplyModelSlot,
)
from src.core.shared_kernel.primitives import JsonObject
from src.core.shared_kernel.supply.supply_guild_contracts import (
    ModelResidencyOverviewDto,
    SingleFamilyReanalysisReceiptDto,
    SingleFamilyReanalysisRequestDto,
    SynthesizedSliceGrammarBundle,
    TenantGuildTelemetryDto,
)
from src.core.shared_kernel.supply.supply_join_contracts import (
    CrossSliceJoinEdgeRecord,
    CrossSliceJoinRevocationReceiptDto,
    CrossSliceLinkStatus,
)
from src.core.shared_kernel.supply.supply_port_detox_contracts import (
    ModelResidencyBulkheadSelfTestDto,
)
from src.core.systems.decision_table_engine import DeclarativeDecisionTableAST


@dataclass(frozen=True, slots=True)
class UnifiedSliceCompilationOutput:
    """Hermetic Step-S3 output emitted by Agent 4 (`Q-SS-16 / 17 / 19`, `Q-SS-58` frozen)."""

    family_code: str
    variant_partition_key: str
    constraint_bundle: FamilyBrochureConstraintBundle
    escape_drg: DeclarativeDecisionTableAST | None
    escape_metadata_by_rule_code: Mapping[str, EscapeRuleMetadata]
    unparseable_clauses: tuple[tuple[UUID, str, str], ...]
    affine_span_spec: AffineSpanDerivationSpec | None
    tw_stackup_spec: CoupledThermowellStackupSpec | None = None
    split_spec: MultiSectionSplitSpec | None = None
    pad_tiler_spec: DiscreteModulePadTilerSpec | None = None
    safety_claims_with_coords: tuple[CandidateSafetyClaimWithCoordinate, ...] = ()
    cegar_turns_used: int = 1
    plugin_geometry_specs: tuple[tuple[str, str], ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.escape_metadata_by_rule_code, MappingProxyType):
            object.__setattr__(
                self,
                "escape_metadata_by_rule_code",
                MappingProxyType(dict(self.escape_metadata_by_rule_code)),
            )


@runtime_checkable
class CatalogModelSlotRouterPort(Protocol):
    """Driven Port (`Q-SS-21`): Resolves logical model slots, enforces residency & quota pools."""

    async def resolve_verified_slot_binding(
        self,
        tenant_id: UUID,
        *,
        slot: SupplyModelSlot,
        caller_plane: PlaneQuotaPool,
        sensitivity: PayloadSensitivityClass,
    ) -> ModelSlotBindingSpec: ...

    async def list_tenant_slot_bindings(
        self,
        tenant_id: UUID,
    ) -> tuple[ModelSlotBindingSpec, ...]: ...


@runtime_checkable
class CatalogModelResidencyInspectionPort(Protocol):
    """Driven Port (`Q-SS-58 § 3.2`): Typed India residency overview & bidirectional pool-bulkhead self-test."""

    async def get_residency_and_quota_overview(
        self,
        tenant_id: UUID,
    ) -> ModelResidencyOverviewDto: ...

    async def run_residency_and_bulkhead_self_test(
        self,
        tenant_id: UUID,
    ) -> ModelResidencyBulkheadSelfTestDto: ...


@runtime_checkable
class CatalogVisionSpecialistPort(Protocol):
    """Driven Port (`Q-SS-14`): Pass-2B Specialist Agents 2A & 2B with <= 2-turn RAM 2x loupe."""

    async def run_agent_2a_ordering_and_table(
        self,
        task: EscalatedVisionRegionTask,
        *,
        tenant_id: UUID | None = None,
        w3c_traceparent: str | None = None,
    ) -> tuple[VisualOrderingAndTableTopologyIR | None, int]: ...

    async def run_agent_2b_cad_and_schematic(
        self,
        task: EscalatedVisionRegionTask,
        *,
        tenant_id: UUID | None = None,
        w3c_traceparent: str | None = None,
    ) -> tuple[VisualCadAndWiringObservationIR | None, int]: ...


@runtime_checkable
class GrammarSynthesizerAgentPort(Protocol):
    """Driven Port (#18, `Q-SS-18`): Agent 3 slice-local morphology & bidirectional G1/G2 join proposals."""

    async def synthesize_slice_grammar_and_links(
        self,
        *,
        slice_id: UUID,
        target_family_code: str,
        visual_ordering_and_cad_json: str,
        tenant_id: UUID | None = None,
        w3c_traceparent: str | None = None,
    ) -> tuple[SynthesizedSliceGrammarBundle | JsonObject, tuple[CrossSliceJoinEdge, ...]]: ...


@runtime_checkable
class SymbolicConstraintCompilerPort(Protocol):
    """Driven Port (#19, `Q-SS-16 / 17 / 19`): Agent 4 <= 3-turn CEGAR compiler into DRG + Escape + CAD ASTs."""

    async def compile_slice_unified_constraints_and_cad(
        self,
        *,
        slice_id: UUID,
        family_code: str,
        variant_partition_key: str,
        closed_slot_domains: Mapping[str, Sequence[str]],
        visual_and_footnote_context_json: str,
        tenant_id: UUID | None = None,
        w3c_traceparent: str | None = None,
    ) -> UnifiedSliceCompilationOutput: ...


@runtime_checkable
class CatalogSafetyCriticPort(Protocol):
    """Driven Port (#20, `Q-SS-15 / 17 / 19`): Clean-room Agent 5 Pass-5A/5B/5C auditor (`0` shared memory)."""

    async def transcribe_blind_three_strip_aperture(
        self,
        *,
        slice_id: UUID,
        anchor_id: UUID,
        three_strip_png_bytes: bytes,
        tenant_id: UUID | None = None,
        w3c_traceparent: str | None = None,
    ) -> BlindCropCriticReading: ...

    async def synthesize_counterfactual_footnote_probes(
        self,
        *,
        slice_id: UUID,
        raw_footnote_blocks: Sequence[tuple[UUID, str]],
        tenant_id: UUID | None = None,
        w3c_traceparent: str | None = None,
    ) -> tuple[CounterfactualSafetyProbe, ...]: ...

    async def audit_open_world_escape_clause_blind(
        self,
        *,
        slice_id: UUID,
        rule_code: str,
        anchor_id: UUID,
        clause_crop_png_bytes: bytes,
        tenant_id: UUID | None = None,
        w3c_traceparent: str | None = None,
    ) -> BlindEscapeClauseAuditReading: ...


@runtime_checkable
class CatalogSliceGuildRunnerPort(Protocol):
    """Driven Port (`Q-SS-20` Tier 3): Crash-resumable 5-step intra-slice Guild runner."""

    async def execute_or_resume_slice_guild(
        self,
        *,
        tenant_id: UUID,
        outbox_seq: int | None,
        lease_token: int,
        slice_id: UUID,
        extraction_gen: int,
        family_epoch: int,
        w3c_traceparent: str | None = None,
        steward_rationale: str | None = None,
    ) -> tuple[SliceGuildStepCheckpoint, ...]: ...


@runtime_checkable
class CatalogMacroOrchestratorPort(Protocol):
    """Driven Port (`Q-SS-20` Tier 2): Inter-stage Salsa queue & QoS yield orchestrator."""

    async def drain_pending_supply_work_until_quiescent(
        self,
        *,
        worker_id: str,
        respect_lane_p2_qos_yield: bool = True,
    ) -> int: ...


@runtime_checkable
class GuildCheckpointRepositoryPort(Protocol):
    """Driven Port: Persists 5-step Guild checkpoints, lease fences, join confirmations, and build artifacts."""

    async def get_existing_checkpoints(
        self,
        *,
        tenant_id: UUID,
        slice_id: UUID,
        extraction_gen: int,
        family_epoch: int,
    ) -> tuple[SliceGuildStepCheckpoint, ...]: ...

    async def stamp_step_checkpoint(
        self,
        checkpoint: SliceGuildStepCheckpoint,
        *,
        outbox_seq: int | None = None,
        w3c_traceparent: str | None = None,
    ) -> None: ...

    async def fence_slice_lease_token(
        self,
        *,
        tenant_id: UUID,
        slice_id: UUID,
        extraction_gen: int,
        family_epoch: int,
        new_lease_token: int,
    ) -> None: ...

    async def save_confirmed_cross_slice_join_edge(
        self,
        *,
        tenant_id: UUID,
        actor_oid: UUID,
        host_family_code: str,
        target_family_code: str,
        link_mode: str,
    ) -> JsonObject: ...

    async def list_confirmed_cross_slice_join_edges(
        self,
        tenant_id: UUID,
    ) -> tuple[JsonObject, ...]: ...

    async def save_family_safety_envelope_cosign(
        self,
        *,
        tenant_id: UUID,
        actor_oid: UUID,
        family_code: str,
        variant_partition_key: str,
    ) -> JsonObject: ...

    async def list_family_safety_envelope_cosigns(
        self,
        tenant_id: UUID,
    ) -> tuple[JsonObject, ...]: ...

    async def save_custom_engineering_hold_signoff(
        self,
        *,
        tenant_id: UUID,
        actor_oid: UUID,
        family_code: str,
        rationale: str,
    ) -> JsonObject: ...

    async def persist_guild_compilation_artifacts(
        self,
        tenant_id: UUID,
        *,
        build_id: UUID,
        artifacts_payload: JsonObject,
    ) -> dict[str, int]: ...

    async def enqueue_single_family_guild_reanalysis_tx(
        self,
        *,
        request: SingleFamilyReanalysisRequestDto,
        actor_oid: UUID,
    ) -> SingleFamilyReanalysisReceiptDto: ...

    async def get_family_escape_envelope_meta_async(
        self,
        tenant_id: UUID,
        *,
        family_code: str,
        variant_partition_key: str = "ROOT",
    ) -> JsonObject | None: ...

    async def has_custom_engineering_signoff_async(
        self,
        tenant_id: UUID,
        *,
        family_code: str,
        variant_partition_key: str = "ROOT",
    ) -> bool: ...

    async def list_cross_slice_join_edges_async(
        self,
        tenant_id: UUID,
        *,
        statuses: frozenset[CrossSliceLinkStatus] = frozenset({CrossSliceLinkStatus.CONFIRMED_ACTIVE}),
    ) -> tuple[CrossSliceJoinEdgeRecord, ...]: ...

    async def get_cross_slice_join_edge_by_id_async(
        self,
        *,
        tenant_id: UUID,
        edge_id: UUID,
    ) -> CrossSliceJoinEdgeRecord | None: ...

    async def propose_cross_slice_join_edge_async(
        self,
        *,
        tenant_id: UUID,
        record: CrossSliceJoinEdgeRecord,
    ) -> CrossSliceJoinEdgeRecord: ...

    async def confirm_cross_slice_join_edge_atomic_async(
        self,
        *,
        tenant_id: UUID,
        edge_id: UUID,
        expected_current_status: CrossSliceLinkStatus,
        confirmed_by_entra_oid: UUID,
        confirmed_steward_pin_id: UUID | None,
        worm_governance_event_id: UUID,
        dirty_families_to_enqueue: tuple[tuple[str, str], ...],
    ) -> CrossSliceJoinEdgeRecord: ...

    async def revoke_cross_slice_join_edge_atomic_async(
        self,
        *,
        tenant_id: UUID,
        edge_id: UUID,
        expected_current_status: CrossSliceLinkStatus,
        revocation_reason: str,
        proposer_auth_age_seconds: int,
        approver_auth_age_seconds: int | None,
        receipt: CrossSliceJoinRevocationReceiptDto,
        dirty_families_to_enqueue: tuple[tuple[str, str], ...],
    ) -> CrossSliceJoinRevocationReceiptDto: ...

    async def list_tenant_guild_telemetry_async(
        self,
        tenant_id: UUID,
    ) -> TenantGuildTelemetryDto: ...

    async def list_active_steward_overlay_badges_async(
        self,
        tenant_id: UUID,
    ) -> tuple[JsonObject, ...]: ...

    async def resolve_family_envelope_proposer_oid_async(
        self,
        tenant_id: UUID,
        *,
        family_code: str,
        variant_partition_key: str = "ROOT",
    ) -> str | None: ...


SupplyModelSlotRouterPort = CatalogModelSlotRouterPort

__all__ = [
    "CatalogMacroOrchestratorPort",
    "CatalogModelResidencyInspectionPort",
    "CatalogModelSlotRouterPort",
    "CatalogSafetyCriticPort",
    "CatalogSliceGuildRunnerPort",
    "CatalogVisionSpecialistPort",
    "GrammarSynthesizerAgentPort",
    "GuildCheckpointRepositoryPort",
    "SupplyModelSlotRouterPort",
    "SymbolicConstraintCompilerPort",
    "UnifiedSliceCompilationOutput",
]

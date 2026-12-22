"""Ring 3A Driving Ports for Incremental Catalog Compiler, Safety Standards & Neuro-Symbolic Guild.

Pure Python 3.12 Typing Protocols (`0` external SDKs, `0` floats, `0` `Any`).
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date
from decimal import Decimal
from typing import Protocol, runtime_checkable
from uuid import UUID

from src.core.contexts.catalog_stewardship.ontology_and_morphology.oem_tuple_matrix import (
    OemMatrixEvaluationResult,
)
from src.core.contexts.catalog_stewardship.ontology_and_morphology.semilattice_reducer import (
    ReconciliationConflictTicket,
)
from src.core.contexts.catalog_stewardship.safety_engineering.connection_clearance_evaluator import (
    CompiledClearanceMatrixAST,
)
from src.core.contexts.catalog_stewardship.safety_engineering.corrosion_evaluator import (
    CompiledCorrosionMatrixAST,
)
from src.core.contexts.catalog_stewardship.safety_engineering.pt_envelope_evaluator import (
    CompiledFamilyPTEnvelopeAST,
)
from src.core.contexts.catalog_stewardship.safety_engineering.statutory_cert_evaluator import (
    CompiledStatutoryHypergraphAST,
)
from src.core.ports.driven.slice_extractor_ports import (
    CompiledFamilyExplorerCard,
    CompiledFamilyExplorerDetail,
    CompilerDrainRunReport,
    RollingBuildWorkspaceSummary,
)
from src.core.shared_kernel.identity_and_governance import AuthenticatedPrincipal
from src.core.shared_kernel.primitives import JsonObject
from src.core.shared_kernel.supply.supply_glassbox_ux_contracts import SupplyDagCausalProofViewDto
from src.core.shared_kernel.supply.supply_guild_contracts import (
    ModelResidencyOverviewDto,
    SingleFamilyReanalysisReceiptDto,
    SingleFamilyReanalysisRequestDto,
)
from src.core.shared_kernel.supply.supply_join_contracts import (
    CrossSliceJoinConfirmationRequestDto,
    CrossSliceJoinDryRunRequestDto,
    CrossSliceJoinDryRunResultDto,
    CrossSliceJoinEdgeRecord,
    CrossSliceJoinProposalRequestDto,
    CrossSliceJoinRevocationReceiptDto,
    CrossSliceJoinRevocationRequestDto,
)
from src.core.shared_kernel.supply.supply_overlay_and_studio_contracts import (
    OverlayRebaseEvaluationResult,
)
from src.core.shared_kernel.supply.supply_port_detox_contracts import (
    ModelResidencyBulkheadSelfTestDto,
)


@runtime_checkable
class CatalogCompilerUseCasePort(Protocol):
    """Inbound Driving Port for Rolling Catalog Compiler Drain & Compiled Family Explorer."""

    async def get_rolling_build_summary(
        self,
        tenant_id: UUID,
        *,
        build_id: UUID | None = None,
    ) -> RollingBuildWorkspaceSummary: ...

    async def run_compiler_drain(
        self,
        tenant_id: UUID,
        *,
        worker_id: str = "compiler-worker",
        bootstrap_from_active_slices_if_empty: bool = True,
        force_reextract_active_slices: bool = False,
        max_outbox_events: int = 250,
    ) -> CompilerDrainRunReport: ...

    async def list_compiled_families(
        self,
        tenant_id: UUID,
        *,
        build_id: UUID | None = None,
        morphology_filter: str | None = None,
        tier_filter: str | None = None,
        query_text: str | None = None,
    ) -> tuple[RollingBuildWorkspaceSummary, tuple[CompiledFamilyExplorerCard, ...]]: ...

    async def get_compiled_family_detail(
        self,
        tenant_id: UUID,
        *,
        family_code: str,
        variant_partition_key: str = "ROOT",
        build_id: UUID | None = None,
    ) -> CompiledFamilyExplorerDetail | None: ...

    async def list_conflict_tickets(
        self,
        tenant_id: UUID,
        *,
        build_id: UUID | None = None,
        only_open: bool = False,
    ) -> tuple[ReconciliationConflictTicket, ...]: ...


@runtime_checkable
class SafetyStandardsUseCasePort(Protocol):
    """Inbound Driving Port for `Stratum-beta` Safety Standards Ratification & Safety AST Lowering."""

    async def relower_all_safety_asts(
        self,
        tenant_id: UUID,
    ) -> dict[str, int]: ...

    async def get_safety_studio_overview(
        self,
        tenant_id: UUID,
        *,
        can_safety_approve: bool,
        evaluation_date_utc: date | None = None,
    ) -> JsonObject: ...

    async def are_all_packs_ratified(
        self,
        tenant_id: UUID,
    ) -> bool: ...

    async def get_known_certificate_ids(
        self,
        tenant_id: UUID,
    ) -> frozenset[str]: ...

    async def get_lowered_family_safety_asts(
        self,
        tenant_id: UUID,
    ) -> tuple[
        dict[tuple[str, str], CompiledFamilyPTEnvelopeAST],
        dict[tuple[str, str], CompiledCorrosionMatrixAST],
        dict[tuple[str, str], CompiledClearanceMatrixAST],
        dict[tuple[str, str], CompiledStatutoryHypergraphAST],
    ]: ...

    async def ratify_stratum_beta_packs(
        self,
        principal: AuthenticatedPrincipal,
        *,
        pack_codes: Sequence[str] | None = None,
        rationale: str = "Ratified Stratum-beta normative safety standards for Leaf C2 compilation.",
    ) -> JsonObject: ...

    async def pin_hydrotest_divisor(
        self,
        principal: AuthenticatedPrincipal,
        *,
        family_code: str,
        scope_tuple_key: str,
        test_to_mawp_divisor: Decimal,
        premise_bbox_sha256: str,
        rationale: str,
        override_p_max_bar_g: Decimal | None = None,
    ) -> JsonObject: ...

    async def resolve_physics_conflict_ticket(
        self,
        principal: AuthenticatedPrincipal,
        *,
        ticket_id: str,
        chosen_t_max_c: Decimal | None,
        rationale: str,
    ) -> JsonObject: ...

    async def upsert_statutory_certificate(
        self,
        principal: AuthenticatedPrincipal,
        *,
        cert_number: str,
        jurisdiction_code: str,
        issuing_notified_body: str,
        valid_from_date: date,
        valid_until_date: date | None,
        lifecycle_status: str = "ACTIVE",
        covered_families: Sequence[str] = (),
        scope_summary: str = "",
    ) -> JsonObject: ...

    async def evaluate_what_if_sandbox(
        self,
        tenant_id: UUID,
        payload: JsonObject,
    ) -> JsonObject: ...


@runtime_checkable
class GuildCompilationUseCasePort(Protocol):
    """Inbound Driving Port for Neuro-Symbolic Guild Extraction, CAD Sandbox & Safety Co-Signs."""

    async def get_guild_studio_overview(
        self,
        tenant_id: UUID,
    ) -> JsonObject: ...

    def simulate_glass_pad_and_cad(
        self,
        *,
        family_code: str,
        cc_mm: Decimal = Decimal("1450"),
        valve_slot_token: str = "STD_INTEGRAL",
        alarm_setpoints_mm: Sequence[Decimal] = (),
        nozzle_standout_mm: Decimal = Decimal("150"),
        tw_immersion_u_mm: Decimal = Decimal("350"),
        tw_extension_h_mm: Decimal = Decimal("75"),
        sensor_extension_el_mm: Decimal = Decimal("50"),
    ) -> JsonObject: ...

    async def confirm_cross_slice_join_edge(
        self,
        principal: AuthenticatedPrincipal,
        *,
        host_family_code: str,
        target_family_code: str,
        link_mode: str = "G1_INLINE_SUBGRAMMAR_GRAFT",
    ) -> JsonObject: ...

    async def cosign_family_safety_envelope(
        self,
        principal: AuthenticatedPrincipal,
        *,
        family_code: str,
        variant_partition_key: str = "ROOT",
    ) -> JsonObject: ...

    def evaluate_workbench_quote_sandbox(
        self,
        tenant_id: UUID,
        *,
        family_code: str,
        requested_feature: str,
        substrate_token: str = "",
        operating_temp_c: Decimal = Decimal("60"),
        has_ratified_rnd_signoff: bool = False,
    ) -> JsonObject: ...

    async def sign_workbench_custom_engineering_hold(
        self,
        principal: AuthenticatedPrincipal,
        *,
        family_code: str,
        rationale: str,
    ) -> JsonObject: ...

    def run_five_case_overlay_rebase_drill(
        self,
        tenant_id: UUID,
    ) -> Sequence[JsonObject]: ...

    async def run_five_case_overlay_rebase_drill_typed_async(
        self,
        tenant_id: UUID,
    ) -> tuple[OverlayRebaseEvaluationResult, ...]: ...

    async def backfill_guild_candidate_build_and_promote(
        self,
        principal: AuthenticatedPrincipal,
        *,
        requested_epoch_code: str = "EPOCH-E2-GUILD",
    ) -> JsonObject: ...

    async def persist_guild_compilation_artifacts(
        self,
        tenant_id: UUID,
        *,
        build_id: UUID,
    ) -> dict[str, int]: ...

    async def get_model_residency_overview_async(
        self,
        tenant_id: UUID,
        *,
        min_wal_lsn: str | None = None,
    ) -> ModelResidencyOverviewDto: ...

    async def run_model_residency_self_test_async(
        self,
        tenant_id: UUID,
    ) -> ModelResidencyBulkheadSelfTestDto: ...

    async def enqueue_single_family_guild_reanalysis_async(
        self,
        principal: AuthenticatedPrincipal,
        *,
        request: SingleFamilyReanalysisRequestDto,
    ) -> tuple[SingleFamilyReanalysisReceiptDto, str]: ...


@runtime_checkable
class CrossSliceJoinLifecycleDrivingPort(Protocol):
    """Cohesive Driving Port for UPG-03 G1/G2 Join Lifecycle & Z1 Dual-Key Revocation (`Q-SS-49`)."""

    async def dry_run_cross_slice_join_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        request: CrossSliceJoinDryRunRequestDto,
    ) -> CrossSliceJoinDryRunResultDto: ...

    async def propose_cross_slice_join_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        request: CrossSliceJoinProposalRequestDto,
    ) -> CrossSliceJoinEdgeRecord: ...

    async def confirm_cross_slice_join_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        request: CrossSliceJoinConfirmationRequestDto,
    ) -> CrossSliceJoinEdgeRecord: ...

    async def revoke_cross_slice_join_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        request: CrossSliceJoinRevocationRequestDto,
    ) -> CrossSliceJoinRevocationReceiptDto: ...


@runtime_checkable
class CatalogCompilerExplorerDrivingPort(Protocol):
    """Complete Driving Port for compiler explorer, drain, OEM, decode, conflicts & N20 causal-proof DAG (`Q-SS-62`)."""

    async def get_compiler_workspace_overview_async(
        self,
        tenant_id: UUID,
        *,
        build_id: UUID | None = None,
        min_wal_lsn: str | None = None,
    ) -> RollingBuildWorkspaceSummary: ...

    async def trigger_compiler_run_async(
        self,
        tenant_id: UUID,
        actor_oid: str,
        *,
        bootstrap_from_active_slices_if_empty: bool = True,
        force_reextract_active_slices: bool = False,
        max_outbox_events: int = 250,
    ) -> tuple[CompilerDrainRunReport, str]: ...

    async def list_compiled_families_async(
        self,
        tenant_id: UUID,
        *,
        build_id: UUID | None = None,
        morphology_filter: str | None = None,
        tier_filter: str | None = None,
        query_text: str | None = None,
        min_wal_lsn: str | None = None,
    ) -> tuple[RollingBuildWorkspaceSummary, tuple[CompiledFamilyExplorerCard, ...]]: ...

    async def get_compiled_family_detail_async(
        self,
        tenant_id: UUID,
        *,
        family_code: str,
        variant_partition_key: str = "ROOT",
        build_id: UUID | None = None,
        min_wal_lsn: str | None = None,
    ) -> CompiledFamilyExplorerDetail | None: ...

    async def evaluate_family_oem_duty_point_async(
        self,
        tenant_id: UUID,
        *,
        family_code: str,
        variant_partition_key: str,
        duty_parameters: tuple[tuple[str, str], ...],
        min_wal_lsn: str | None = None,
    ) -> OemMatrixEvaluationResult: ...

    async def decode_or_encode_family_model_code_async(
        self,
        tenant_id: UUID,
        *,
        family_code: str,
        variant_partition_key: str,
        model_code: str | None,
        slot_tokens: tuple[tuple[str, str], ...],
        expected_model_code: str | None = None,
        min_wal_lsn: str | None = None,
    ) -> tuple[str, tuple[tuple[str, str], ...], bool]: ...

    async def list_compiler_conflicts_async(
        self,
        tenant_id: UUID,
        *,
        build_id: UUID | None = None,
        only_open: bool = False,
        min_wal_lsn: str | None = None,
    ) -> tuple[ReconciliationConflictTicket, ...]: ...

    async def get_family_causal_proof_dag_async(
        self,
        tenant_id: UUID,
        *,
        family_code: str,
        variant_partition_key: str = "ROOT",
        build_id: UUID | None = None,
        min_wal_lsn: str | None = None,
    ) -> SupplyDagCausalProofViewDto | None: ...


__all__ = [
    "CatalogCompilerExplorerDrivingPort",
    "CatalogCompilerUseCasePort",
    "CrossSliceJoinLifecycleDrivingPort",
    "GuildCompilationUseCasePort",
    "SafetyStandardsUseCasePort",
]

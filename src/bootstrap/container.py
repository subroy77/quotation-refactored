"""Hexagonal Composition Root & Multi-Tenant Runtime Container (`src/bootstrap/container.py`).

Coordinates (`RULE-03`):
- [Row 7: Infrastructure Plumbing x Col 4: Single Process Declarative Composition Root]
- Is It a Sidecar?: NO (pure declarative dependency-injection and lifespan graph wiring Use Cases
  to Driven Ports for `web_api/app.py` and `workers/*.py`, with zero embedded SQL queries, zero
  in-memory persistence stores, zero reflective signature-dropping shims, and zero tenant bias).
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable, Mapping, Sequence
from contextlib import asynccontextmanager
from dataclasses import asdict, dataclass, field
from decimal import Decimal
import importlib
import json
import logging
import os
from pathlib import Path
import re
import time
from typing import Any
from urllib.parse import urlparse
from uuid import UUID

from src.adapters.driven.blob_vault.blob_readiness_probe import probe_blob_vault_readiness
from src.adapters.driven.observability.finops_sweep_adapter import (
    run_admin_finops_calibration_and_sweep,
)
from src.adapters.driven.proposal_renderer.stationery_preview_adapter import (
    StationPreviewRenderArtifact,
    get_starter_template_slot_bytes,
    probe_pdf_renderer_status,
    rasterize_preview_pdf_page_png,
    render_stationery_preview_bundle,
)
from src.adapters.driven.security.pg_principal_and_posture_adapter import (
    fetch_migrations_and_security_posture,
    probe_database_readiness,
    sync_principal_audit_mirror,
)
from src.adapters.driven.state_store.rfq_turn_persistence_adapter import (
    WALL_1_COMMERCIAL_SCOPE_NOTICE,
    persist_verified_rfq_turn_to_database,
    read_persisted_rfq_turn_from_database,
)
from src.bootstrap.runtime_env_contract import (
    CLOUD_WORKLOAD_ENV_CONTRACT,
    CloudWorkloadEnvContract,
    validate_required_cloud_workload_env,
)
from src.core.contexts.catalog_stewardship.epoch_release.static_cartridge_linker import (
    CanaryExecutionMode,
)
from src.core.contexts.catalog_stewardship.ingestion.ingestion_outbox_events import (
    ExternalConnectorKind,
)
from src.core.ports.driven.bundle_and_retrieval_ports import (
    ArmSkuUsageHoursSample,
    CartridgeBundleArchivePort,
    CatalogRetrievalPort,
    DirectCatalogJobWakeupPort,
    EmbeddingBatchProviderPort,
    ZeroHistoryCrucibleRunnerPort,
)
from src.core.ports.driven.canary_and_miner_ports import PrecedentCanaryRepositoryPort
from src.core.ports.driven.catalog_domain_repository_ports import (
    EpochReleaseRepositoryPort,
    SafetyCompilerRepositoryPort,
    TenantGovernanceRepositoryPort,
)
from src.core.ports.driven.catalog_ingestion_ports import CatalogIngestionRepositoryPort
from src.core.ports.driven.cohort_discovery_ports import (
    CohortBarrierRepositoryPort,
    ExternalSourceDiscoveryPort,
    SourceDiscoveryRepositoryPort,
)
from src.core.ports.driven.corpus_triage_ports import (
    CatalogCorpusTriagePort,
    CorpusTriageRepositoryPort,
)
from src.core.ports.driven.demand_control_room_ports import (
    DemandControlRoomRepositoryPort,
    DemandFinOpsGovernorPort,
)
from src.core.ports.driven.demand_quote_case_repository_port import (
    DemandQuoteCaseRepositoryPort,
    DemandWormReplayRepositoryPort,
)
from src.core.ports.driven.demand_uat_and_calibration_ports import (
    AirlockedHoldoutJobDispatchPort,
    DemandCalibrationRepositoryPort,
    DemandUatAirlockRepositoryPort,
    DemandUatRunScope,
    DemandUatSafetyOverlayRepositoryPort,
)
from src.core.ports.driven.fenced_job_queue_ports import PlatformFencedJobQueuePort
from src.core.ports.driven.guild_specialist_ports import (
    CatalogModelSlotRouterPort,
    GuildCheckpointRepositoryPort,
)
from src.core.ports.driven.demand_critic_and_turn_ports import (
    BlindSpotSafetyCriticPort,
)
from src.core.ports.driven.demand_semantic_lifter_port import (
    DemandSemanticLifterPort,
)
from src.core.ports.driven.demand_vision_ports import (
    DemandVisionInspectionPort,
)
from src.core.ports.driven.installed_base_ports import (
    InstalledBaseHistoryPort,
)
from src.core.ports.driven.optical_extraction_ports import (
    CatalogCoordinateExtractorPort,
    OpticalExtractionRepositoryPort,
)
from src.core.ports.driven.pdf_sandbox_ports import SandboxedMediaParserPort
from src.core.ports.driven.platform_vault_finops_worm_ports import (
    CatalogBlobVaultPort,
    FinOpsTelemetryPort,
    GovernanceWormNotaryPort,
)
from src.core.ports.driven.proposal_release_ports import (
    ProposalIssuanceRepositoryPort,
)
from src.core.ports.driven.proposal_template_ports import (
    BuyerTurnaroundSheetFillerPort,
    OpenXmlTemplateSanitizerPort,
    ProposalTemplateRepositoryPort,
)
from src.core.ports.driven.quotation_driven_ports import (
    CartridgeRegistryPort,
    QuoteStateRepositoryPort,
    SanitizedStateHandlePort,
)
from src.core.ports.driven.rule_graph_ports import CatalogRuleGraphPort
from src.core.ports.driven.slice_extractor_ports import (
    CatalogCompilerRepositoryPort,
    CatalogSliceExtractorPort,
)
from src.core.ports.driven.sourcing_and_valuation_ports import (
    CommercialValuationPort,
    VendorSourcingPort,
)
from src.core.ports.driven.studio_lifecycle_ports import (
    CatalogStudioRepositoryPort,
    StewardRuleCopilotPort,
)
from src.core.ports.driven.normative_pack_authoring_ports import (
    NormativePackReleaseCompilerPort,
    TenantNormativePackReleaseRepositoryPort,
)
from src.core.ports.driven.unit_of_work_and_security_ports import (
    NormativeStandardsPackPort,
    ReadAuditEventPort,
    TenantAdvisoryLockPort,
    TokenRevocationRepositoryPort,
    VerifiedQuoteTurnCommitPort,
)
from src.core.ports.driven.user_access_governance_ports import (
    CorporateDirectoryDiscoveryPort,
    TenantUserAccessGovernanceRepositoryPort,
)
from src.core.ports.driving.catalog_compilation_driving_ports import (
    CatalogCompilerExplorerDrivingPort,
    CatalogCompilerUseCasePort,
    CrossSliceJoinLifecycleDrivingPort,
    GuildCompilationUseCasePort,
    SafetyStandardsUseCasePort,
)
from src.core.ports.driving.catalog_ingestion_driving_ports import (
    CatalogIngestionAndOpticalDrivingPort,
    CohortAndDiscoveryDrivingPort,
    CohortDiscoveryUseCasePort,
    CorpusTriageUseCasePort,
    ProposalTemplateStudioDrivingPort,
    ProposalTemplateUseCasePort,
    SourceUploadUseCasePort,
)
from src.core.ports.driving.demand_governance_driving_port import (
    DemandGovernanceDrivingPort,
    DemandUatAndCalibrationDrivingPort,
)
from src.core.ports.driving.epoch_governance_driving_ports import (
    CartridgeAssemblyDrivingPort,
    CatalogStudioUseCasePort,
    EpochReleaseUseCasePort,
    PrecedentAndCanaryUseCasePort,
    TenantGovernanceAndFinOpsUseCasePort,
)
from src.core.ports.driving.quotation_copilot_driving_port import (
    DemandProgressAndReplayDrivingPort,
    QuotationCopilotDrivingPort,
)
from src.core.ports.driving.quotation_driving_ports import (
    DemandRfqIntakeUseCasePort,
    QuotationWorkbenchUseCasePort,
)
from src.core.ports.driving.session_security_driving_ports import (
    TokenRevocationUseCasePort,
)
from src.core.shared_kernel.identity_and_governance import (
    AuthSchemeKind,
    AuthenticatedPrincipal,
)

# Moved into sibling modules; imported here so `src.bootstrap.container` keeps exporting them.
from src.bootstrap.shared_wiring import (
    REPO_ROOT,
    _ContainerSasRoutingBlobServiceProxy,
    _GIT_SHA40_RE,
    _build_azure_bearer_token_provider,
    _build_foundry_embedding_stack,
    _compress_zstd_bytes,
    _decompress_zstd_bytes,
    _discover_registered_cartridge_dir,
    _load_dev55_only_ground_truth_port_async,
    _make_pg_tenant_pack_pin_resolver,
    _open_worker_blob_vault,
    _placeholder_bundle_seal_allowed,
    _resolve_bundle_signing_seed_hex,
    _resolve_kernel_git_sha,
    _resolve_stationery_preview_callables,
    build_runtime_blind_spot_critic,
    build_runtime_coordinate_extractor,
    build_runtime_demand_slot_lifter,
    build_runtime_demand_vision_adapter,
    build_runtime_triage_agent,
    get_optical_normalizer_hooks,
    run_corpus_triage_pass_helper,
)
from src.bootstrap.canary_jobs import (
    _build_independent_canary_cluster_predictor,
    _default_canary_cluster_predictor,
    _evaluate_demand_uat_prose_gate,
    run_airlocked_canary_job_once,
    run_demand_uat_worker_once,
)
from src.bootstrap.worker_runtimes import (
    CompilerWorkerRuntime,
    DemandWorkerRuntime,
    IngestionWorkerRuntime,
    create_compiler_worker_runtime,
    create_demand_rfq_worker_runtime,
    create_ingestion_worker_runtime,
    extract_otel_job_parent_context,
    flush_worker_otel,
    register_worker_runtime_factories,
)

_LOGGER = logging.getLogger(__name__)
_AZURITE_ALLOWED_TOPOLOGY_MARKERS: tuple[str, ...] = (
    "UnsupportedHeader",
    "FeatureVersionMismatch",
    "InvalidHeaderValue",
)


class _UnconfiguredTenantAdvisoryLock(TenantAdvisoryLockPort):
    """Fail-closed placeholder when neither PostgreSQL nor a test-harness lock port is bound."""

    @asynccontextmanager
    async def acquire_tenant_advisory_lock(
        self,
        tenant_id: UUID,
        *,
        namespace: str,
        resource_key: str,
    ) -> AsyncIterator[None]:
        del tenant_id, namespace, resource_key
        raise RuntimeError(
            "TENANT_ADVISORY_LOCK_UNCONFIGURED: Bind PostgresTenantAdvisoryLockAdapter or inject a test-harness lock port."
        )
        yield  # pragma: no cover


class _WorkbenchDeferredCommercialScopeBridge:
    """Bridges single-mode `DeferredCommercialScopeAdapter` to synchronous `DeferredCommercialScopePort`."""

    def __init__(self, adapter: Any) -> None:
        self._adapter = adapter

    def evaluate_deferred_commercial_scope(
        self,
        canonical_case_id: str,
        v_live: Any,
        clusters: Any,
    ) -> tuple[Any, Any, Any]:
        del clusters
        from src.core.contexts.commercial_pricing.aggregates import CommercialPricingAggregate
        from src.core.contexts.commercial_terms_risk.aggregates import CommercialTermsRiskAggregate
        from src.core.contexts.sourcing_costing.aggregates import VendorSourcingAggregate
        from src.core.shared_kernel.primitives import AbsorbingBottomDecimal, ScopeStatus

        sourcing_agg = VendorSourcingAggregate(
            canonical_case_id=canonical_case_id,
            v_sourcing=v_live.v_sourcing,
            v_bom_basis=v_live.v_bom,
            scope_status=ScopeStatus.OUT_OF_SCOPE_V1_TECHNICAL_ONLY,
            standard_delivery_weeks_note=getattr(self._adapter, "_delivery_weeks_note", ""),
        )
        pricing_agg = CommercialPricingAggregate(
            canonical_case_id=canonical_case_id,
            v_pricing=v_live.v_pricing,
            v_bom_basis=v_live.v_bom,
            v_sourcing_basis=v_live.v_sourcing,
            scope_status=ScopeStatus.OUT_OF_SCOPE_V1_TECHNICAL_ONLY,
            line_valuations=(),
            total_net_amount=AbsorbingBottomDecimal.bottom_out_of_scope_v1(),
        )
        terms_agg = CommercialTermsRiskAggregate(
            canonical_case_id=canonical_case_id,
            v_terms=v_live.v_terms,
            v_compliance_basis=v_live.v_compliance,
            v_pricing_basis=v_live.v_pricing,
            commercial_scope_status=ScopeStatus.OUT_OF_SCOPE_V1_TECHNICAL_ONLY,
            delivery_term_note=getattr(self._adapter, "_delivery_term_note", ""),
            inspection_note=getattr(self._adapter, "_inspection_note", ""),
            documentation_note=getattr(self._adapter, "_documentation_note", ""),
            validity_note=getattr(self._adapter, "_validity_note", ""),
            warranty_note=getattr(self._adapter, "_warranty_note", ""),
        )
        return (sourcing_agg, pricing_agg, terms_agg)


class _DirectWakeupToAirlockedUatDispatchBridge(AirlockedHoldoutJobDispatchPort):
    """Bridges `DirectCatalogJobWakeupPort` (`job_kind='CANARY'`) to `AirlockedHoldoutJobDispatchPort` (`BUG-17`)."""

    def __init__(self, wakeup_port: DirectCatalogJobWakeupPort) -> None:
        self._wakeup_port = wakeup_port

    async def dispatch_canary_uat_job_async(
        self,
        *,
        tenant_id: UUID,
        request_id: UUID,
        run_scope: DemandUatRunScope,
    ) -> str:
        started = await self._wakeup_port.request_debounced_job_start_async(
            tenant_id=tenant_id,
            job_kind="CANARY",
            monotonic_now_seconds=Decimal(int(time.monotonic())),
        )
        status_suffix = "dispatched" if started else "debounced"
        return f"canary-uat:{run_scope.value}:{request_id}:{status_suffix}"


@dataclass
class ApplicationContainer:
    """Single Composition Root container holding wired Use Cases, Driven Ports, and lifecycle handles."""

    settings: Any
    auth_mode: AuthSchemeKind = AuthSchemeKind.ENTRA_OIDC_V2
    pg_pool: Any = None
    owns_pg_pool: bool = False
    blob_client: Any = None
    owns_blob_client: bool = False
    quarantine_container_client: Any = None
    owns_quarantine_cc: bool = False
    azure_credential: Any = None
    is_azurite_conn_str: bool = False
    forbidden_cloud_azurite: bool = False
    otel_provider: Any = None

    jwks_verifier: Any = None
    ephemeral_oidc_issuer: Any = None
    ephemeral_personas: Sequence[dict[str, Any]] = ()
    token_revocation_port: TokenRevocationRepositoryPort | None = None
    tenant_advisory_lock_port: TenantAdvisoryLockPort = field(
        default_factory=_UnconfiguredTenantAdvisoryLock
    )
    quote_state_repo_port: QuoteStateRepositoryPort | None = None
    verified_turn_commit_port: VerifiedQuoteTurnCommitPort | None = None
    worm_notary_port: GovernanceWormNotaryPort | None = None
    blob_vault_port: CatalogBlobVaultPort | None = None
    demand_blob_vault_port: CatalogBlobVaultPort | None = None
    read_audit_port: ReadAuditEventPort | None = None
    finops_port: FinOpsTelemetryPort | None = None
    fenced_queue_port: PlatformFencedJobQueuePort | None = None

    catalog_ingestion_port: CatalogIngestionRepositoryPort | None = None
    optical_extraction_port: OpticalExtractionRepositoryPort | None = None
    corpus_triage_repo_port: CorpusTriageRepositoryPort | None = None
    cohort_barrier_repo_port: CohortBarrierRepositoryPort | None = None
    source_discovery_repo_port: SourceDiscoveryRepositoryPort | None = None
    proposal_template_repo_port: ProposalTemplateRepositoryPort | None = None
    template_sanitizer_port: OpenXmlTemplateSanitizerPort | None = None
    catalog_compiler_repo_port: CatalogCompilerRepositoryPort | None = None
    slice_extractor_port: CatalogSliceExtractorPort | None = None
    rule_graph_port: CatalogRuleGraphPort | None = None
    normative_pack_port: NormativeStandardsPackPort | None = None
    triage_agent_port: CatalogCorpusTriagePort | None = None
    sandbox_parser_port: SandboxedMediaParserPort | None = None
    coord_extractor_port: CatalogCoordinateExtractorPort | None = None
    discovery_adapters: dict[ExternalConnectorKind, ExternalSourceDiscoveryPort] = field(
        default_factory=dict
    )

    cartridge_registry_port: CartridgeRegistryPort | None = None
    bundle_archive_port: CartridgeBundleArchivePort | None = None
    catalog_retrieval_port: CatalogRetrievalPort | None = None
    job_wakeup_port: DirectCatalogJobWakeupPort | None = None
    crucible_runner_port: ZeroHistoryCrucibleRunnerPort | None = None
    model_router_port: CatalogModelSlotRouterPort | None = None
    embedding_provider_port: EmbeddingBatchProviderPort | None = None
    guild_specialists_adapter: Any = None
    steward_copilot_port: StewardRuleCopilotPort | None = None
    sheet_filler_port: BuyerTurnaroundSheetFillerPort | None = None
    confidence_calibrator: Any = None

    demand_quote_case_repo: DemandQuoteCaseRepositoryPort | None = None
    demand_job_queue_port: PlatformFencedJobQueuePort | None = None
    proposal_issuance_repo: ProposalIssuanceRepositoryPort | None = None
    demand_finops_control_room_repo: DemandControlRoomRepositoryPort | None = None
    demand_finops_governor_port: DemandFinOpsGovernorPort | None = None
    demand_uat_airlock_repo: DemandUatAirlockRepositoryPort | None = None
    demand_uat_overlay_repo: DemandUatSafetyOverlayRepositoryPort | None = None
    demand_calibration_repo: DemandCalibrationRepositoryPort | None = None
    demand_worm_replay_repo: DemandWormReplayRepositoryPort | None = None
    sanitized_state_handle_port: SanitizedStateHandlePort | None = None
    vendor_sourcing_port: VendorSourcingPort | None = None
    installed_base_history_port: InstalledBaseHistoryPort | None = None
    commercial_valuation_port: CommercialValuationPort | None = None
    demand_vision_port: DemandVisionInspectionPort | None = None
    demand_slot_lifter_port: DemandSemanticLifterPort | None = None
    blind_spot_critic_port: BlindSpotSafetyCriticPort | None = None

    turn_mediator: Any = None
    demand_rfq_use_case: DemandRfqIntakeUseCasePort | None = None
    quotation_workbench_use_case: QuotationWorkbenchUseCasePort | None = None
    quotation_copilot_port: QuotationCopilotDrivingPort | None = None
    demand_progress_replay_port: DemandProgressAndReplayDrivingPort | None = None
    demand_governance_port: DemandGovernanceDrivingPort | None = None
    demand_uat_calibration_port: DemandUatAndCalibrationDrivingPort | None = None
    catalog_compiler_use_case: CatalogCompilerUseCasePort | None = None
    source_upload_use_case: SourceUploadUseCasePort | None = None
    cohort_discovery_use_case: CohortDiscoveryUseCasePort | None = None
    proposal_template_use_case: ProposalTemplateUseCasePort | None = None
    token_revocation_use_case: TokenRevocationUseCasePort | None = None
    safety_standards_use_case: SafetyStandardsUseCasePort | None = None
    epoch_release_use_case: EpochReleaseUseCasePort | None = None
    precedent_and_canary_use_case: PrecedentAndCanaryUseCasePort | None = None
    guild_compilation_use_case: GuildCompilationUseCasePort | None = None
    catalog_studio_use_case: CatalogStudioUseCasePort | None = None
    tenant_governance_use_case: TenantGovernanceAndFinOpsUseCasePort | None = None
    corpus_triage_use_case: CorpusTriageUseCasePort | Any | None = None
    cartridge_assembly_use_case: CartridgeAssemblyDrivingPort | None = None
    catalog_ingestion_driving_port: CatalogIngestionAndOpticalDrivingPort | None = None
    cohort_discovery_driving_port: CohortAndDiscoveryDrivingPort | None = None
    proposal_template_studio_driving_port: ProposalTemplateStudioDrivingPort | None = None
    catalog_compiler_explorer_driving_port: CatalogCompilerExplorerDrivingPort | None = None
    cross_slice_join_lifecycle_port: CrossSliceJoinLifecycleDrivingPort | None = None
    supply_wal_fence_port: Any | None = None
    workflow_trace_recorder_port: Any | None = None
    platform_sync_daemon_port: Any | None = None
    platform_ops_routing_and_budget_port: Any | None = None
    supply_compilation_brake_repo: Any | None = None
    supply_governance_proposal_repo: Any | None = None
    supply_epoch_safety_delta_port: Any | None = None
    supply_diagnostics_finding_bridge_port: Any | None = None
    normative_pack_release_repo: TenantNormativePackReleaseRepositoryPort | None = None
    normative_pack_release_compiler_port: NormativePackReleaseCompilerPort | None = None
    corporate_directory_discovery_port: CorporateDirectoryDiscoveryPort | None = None
    user_access_governance_repo: TenantUserAccessGovernanceRepositoryPort | None = None
    demand_safety_cockpit_port: Any | None = None
    ed25519_verify_fn: Any | None = None

    extra_state_bindings: dict[str, Any] = field(default_factory=dict)

    @property
    def has_database_runtime(self) -> bool:
        return bool(self.pg_pool)

    def bind_to_app_state(self, app_state: Any) -> None:
        """Attaches canonical and backwards-compatible port/use-case handles onto `FastAPI.state`."""
        app_state.container = self
        app_state.optical_normalizer_hooks_fn = get_optical_normalizer_hooks
        app_state.pg_pool = self.pg_pool
        app_state.has_database_runtime = self.has_database_runtime
        app_state.storage_mode_label = (
            "POSTGRESQL_16" if self.has_database_runtime else "INJECTED_HARNESS"
        )
        app_state.blob_client = self.blob_client
        app_state.quarantine_container_client = self.quarantine_container_client
        app_state.is_azurite_conn_str = self.is_azurite_conn_str
        app_state.forbidden_cloud_azurite = self.forbidden_cloud_azurite
        app_state.otel_provider = self.otel_provider
        app_state.auth_mode = self.auth_mode
        if self.jwks_verifier is not None:
            app_state.jwks_verifier = self.jwks_verifier
        if self.ephemeral_oidc_issuer is not None:
            app_state.ephemeral_oidc_issuer = self.ephemeral_oidc_issuer
        if self.ephemeral_personas:
            app_state.ephemeral_personas = self.ephemeral_personas

        app_state.token_revocation_port = self.token_revocation_port
        app_state.tenant_advisory_lock_port = self.tenant_advisory_lock_port
        app_state.worm_notary_port = self.worm_notary_port
        app_state.blob_vault_port = self.blob_vault_port
        app_state.finops_port = self.finops_port
        app_state.fenced_queue_port = self.fenced_queue_port

        if self.catalog_ingestion_port is not None:
            app_state.catalog_ingestion_port = self.catalog_ingestion_port
            app_state.supply_intake_port = self.catalog_ingestion_port
        if self.optical_extraction_port is not None:
            app_state.optical_extraction_port = self.optical_extraction_port
            app_state.supply_optical_port = self.optical_extraction_port
        if self.corpus_triage_repo_port is not None:
            app_state.corpus_triage_repo_port = self.corpus_triage_repo_port
            app_state.supply_triage_repo_port = self.corpus_triage_repo_port
        if self.cohort_barrier_repo_port is not None:
            app_state.cohort_barrier_repo_port = self.cohort_barrier_repo_port
            app_state.supply_barrier_repo_port = self.cohort_barrier_repo_port
        if self.source_discovery_repo_port is not None:
            app_state.source_discovery_repo_port = self.source_discovery_repo_port
            app_state.supply_discovery_repo_port = self.source_discovery_repo_port
        if self.proposal_template_repo_port is not None:
            app_state.proposal_template_repo_port = self.proposal_template_repo_port
            app_state.supply_template_repo_port = self.proposal_template_repo_port
        if self.template_sanitizer_port is not None:
            app_state.template_sanitizer_port = self.template_sanitizer_port
            app_state.supply_template_sanitizer_port = self.template_sanitizer_port
        if self.catalog_compiler_repo_port is not None:
            app_state.catalog_compiler_repo_port = self.catalog_compiler_repo_port
            app_state.supply_compiler_repo_port = self.catalog_compiler_repo_port
        if self.slice_extractor_port is not None:
            app_state.slice_extractor_port = self.slice_extractor_port
            app_state.supply_slice_extractor_port = self.slice_extractor_port
        if self.rule_graph_port is not None:
            app_state.rule_graph_port = self.rule_graph_port
            app_state.cpq_rule_graph_port = self.rule_graph_port
        if self.normative_pack_port is not None:
            app_state.normative_pack_port = self.normative_pack_port
        if self.triage_agent_port is not None:
            app_state.triage_agent_port = self.triage_agent_port
            app_state.supply_triage_agent_port = self.triage_agent_port
        if self.sandbox_parser_port is not None:
            app_state.sandbox_parser_port = self.sandbox_parser_port
        if self.coord_extractor_port is not None:
            app_state.coord_extractor_port = self.coord_extractor_port
        if self.discovery_adapters:
            app_state.discovery_adapters = self.discovery_adapters
            app_state.supply_discovery_adapters = self.discovery_adapters

        if self.cartridge_registry_port is not None:
            app_state.cartridge_registry_port = self.cartridge_registry_port
        if self.bundle_archive_port is not None:
            app_state.bundle_archive_port = self.bundle_archive_port
        if self.model_router_port is not None:
            app_state.model_router_port = self.model_router_port
        if self.embedding_provider_port is not None:
            app_state.embedding_provider_port = self.embedding_provider_port
        if self.guild_specialists_adapter is not None:
            app_state.guild_specialists_adapter = self.guild_specialists_adapter
        if self.steward_copilot_port is not None:
            app_state.steward_copilot_port = self.steward_copilot_port
        if self.sheet_filler_port is not None:
            app_state.sheet_filler_port = self.sheet_filler_port
        if self.confidence_calibrator is not None:
            app_state.confidence_calibrator = self.confidence_calibrator
        if self.read_audit_port is not None:
            app_state.read_audit_port = self.read_audit_port
        if self.demand_blob_vault_port is not None:
            app_state.demand_blob_vault_port = self.demand_blob_vault_port
        elif self.blob_vault_port is not None:
            app_state.demand_blob_vault_port = self.blob_vault_port

        if self.quotation_copilot_port is not None:
            app_state.quotation_copilot_port = self.quotation_copilot_port
        if self.demand_progress_replay_port is not None:
            app_state.demand_progress_replay_port = self.demand_progress_replay_port
        elif self.quotation_copilot_port is not None:
            app_state.demand_progress_replay_port = self.quotation_copilot_port
        if self.demand_governance_port is not None:
            app_state.demand_governance_port = self.demand_governance_port
            app_state.demand_safety_cockpit_port = (
                self.demand_safety_cockpit_port or self.demand_governance_port
            )
        elif self.demand_safety_cockpit_port is not None:
            app_state.demand_safety_cockpit_port = self.demand_safety_cockpit_port
        if self.demand_uat_calibration_port is not None:
            app_state.demand_uat_calibration_port = self.demand_uat_calibration_port
        elif self.demand_governance_port is not None:
            app_state.demand_uat_calibration_port = self.demand_governance_port

        if self.demand_quote_case_repo is not None:
            app_state.demand_quote_case_repo = self.demand_quote_case_repo
        if self.demand_job_queue_port is not None:
            app_state.demand_job_queue_port = self.demand_job_queue_port
        if self.proposal_issuance_repo is not None:
            app_state.proposal_issuance_repo = self.proposal_issuance_repo
        if self.demand_finops_control_room_repo is not None:
            app_state.demand_finops_control_room_repo = self.demand_finops_control_room_repo
        if self.blind_spot_critic_port is not None:
            app_state.blind_spot_critic_port = self.blind_spot_critic_port

        if self.turn_mediator is not None:
            app_state.turn_mediator = self.turn_mediator
        if self.demand_rfq_use_case is not None:
            app_state.demand_rfq_use_case = self.demand_rfq_use_case
        if self.quotation_workbench_use_case is not None:
            app_state.quotation_workbench_use_case = self.quotation_workbench_use_case
        if self.catalog_compiler_use_case is not None:
            app_state.catalog_compiler_use_case = self.catalog_compiler_use_case
        if self.source_upload_use_case is not None:
            app_state.source_upload_use_case = self.source_upload_use_case
        if self.cohort_discovery_use_case is not None:
            app_state.cohort_discovery_use_case = self.cohort_discovery_use_case
        if self.proposal_template_use_case is not None:
            app_state.proposal_template_use_case = self.proposal_template_use_case
        if self.token_revocation_use_case is not None:
            app_state.token_revocation_use_case = self.token_revocation_use_case
        if self.safety_standards_use_case is not None:
            app_state.safety_standards_use_case = self.safety_standards_use_case
            app_state.supply_safety_service = self.safety_standards_use_case
        if self.epoch_release_use_case is not None:
            app_state.epoch_release_use_case = self.epoch_release_use_case
            app_state.supply_epoch_release_service = self.epoch_release_use_case
        if self.precedent_and_canary_use_case is not None:
            app_state.precedent_and_canary_use_case = self.precedent_and_canary_use_case
            app_state.supply_precedent_and_canary_service = self.precedent_and_canary_use_case
        if self.guild_compilation_use_case is not None:
            app_state.guild_compilation_use_case = self.guild_compilation_use_case
            app_state.supply_guild_service = self.guild_compilation_use_case
        if self.catalog_studio_use_case is not None:
            app_state.catalog_studio_use_case = self.catalog_studio_use_case
        if self.tenant_governance_use_case is not None:
            app_state.tenant_governance_use_case = self.tenant_governance_use_case
        if self.corpus_triage_use_case is not None:
            app_state.corpus_triage_use_case = self.corpus_triage_use_case
        if self.cartridge_assembly_use_case is not None:
            app_state.cartridge_assembly_use_case = self.cartridge_assembly_use_case
        if self.catalog_ingestion_driving_port is not None:
            app_state.catalog_ingestion_driving_port = self.catalog_ingestion_driving_port
        if self.cohort_discovery_driving_port is not None:
            app_state.cohort_discovery_driving_port = self.cohort_discovery_driving_port
        if self.proposal_template_studio_driving_port is not None:
            app_state.proposal_template_studio_driving_port = (
                self.proposal_template_studio_driving_port
            )
        if self.catalog_compiler_explorer_driving_port is not None:
            app_state.catalog_compiler_explorer_driving_port = (
                self.catalog_compiler_explorer_driving_port
            )
        if self.cross_slice_join_lifecycle_port is not None:
            app_state.cross_slice_join_lifecycle_port = self.cross_slice_join_lifecycle_port
        if self.supply_wal_fence_port is not None:
            app_state.supply_wal_fence_port = self.supply_wal_fence_port
        if self.workflow_trace_recorder_port is not None:
            app_state.workflow_trace_recorder_port = self.workflow_trace_recorder_port
        if self.platform_sync_daemon_port is not None:
            app_state.platform_sync_daemon_port = self.platform_sync_daemon_port
        if self.platform_ops_routing_and_budget_port is not None:
            app_state.platform_ops_routing_and_budget_port = (
                self.platform_ops_routing_and_budget_port
            )
        if self.supply_compilation_brake_repo is not None:
            app_state.supply_compilation_brake_repo = self.supply_compilation_brake_repo
        if self.supply_governance_proposal_repo is not None:
            app_state.supply_governance_proposal_repo = self.supply_governance_proposal_repo
        if self.supply_epoch_safety_delta_port is not None:
            app_state.supply_epoch_safety_delta_port = self.supply_epoch_safety_delta_port
        if self.supply_diagnostics_finding_bridge_port is not None:
            app_state.supply_diagnostics_finding_bridge_port = (
                self.supply_diagnostics_finding_bridge_port
            )
        if self.normative_pack_release_repo is not None:
            app_state.normative_pack_release_repo = self.normative_pack_release_repo
        if self.normative_pack_release_compiler_port is not None:
            app_state.normative_pack_release_compiler_port = (
                self.normative_pack_release_compiler_port
            )
        if self.corporate_directory_discovery_port is not None:
            app_state.corporate_directory_discovery_port = self.corporate_directory_discovery_port
        if self.user_access_governance_repo is not None:
            app_state.user_access_governance_repo = self.user_access_governance_repo
        if self.ed25519_verify_fn is not None:
            app_state.ed25519_verify_fn = self.ed25519_verify_fn

        app_state.probe_database_readiness_fn = lambda: probe_database_readiness(self.pg_pool)
        app_state.probe_blob_vault_readiness_fn = lambda: probe_blob_vault_readiness(
            self.blob_client,
            quarantine_container_client=self.quarantine_container_client,
            is_azurite_conn_str=self.is_azurite_conn_str,
            forbidden_cloud_azurite=self.forbidden_cloud_azurite,
        )
        app_state.fetch_migrations_and_security_posture_fn = (
            lambda: fetch_migrations_and_security_posture(self.pg_pool)
        )
        probe_fn, starter_fn, render_preview_fn, rasterize_png_fn = (
            _resolve_stationery_preview_callables(self.cartridge_registry_port)
        )
        app_state.probe_pdf_renderer_fn = probe_fn
        app_state.get_starter_template_bytes_fn = starter_fn
        app_state.render_stationery_preview_bundle_fn = render_preview_fn
        app_state.rasterize_pdf_page_png_fn = rasterize_png_fn
        app_state.run_corpus_triage_fn = run_corpus_triage_pass_helper
        app_state.build_demand_rfq_runtime_fn = self.get_or_create_demand_rfq_runtime
        app_state.get_quotation_workbench_fn = self.get_or_create_quotation_workbench
        app_state.get_cartridge_registry_fn = self.get_or_create_cartridge_registry
        app_state.persist_verified_rfq_turn_fn = (
            lambda **kw: persist_verified_rfq_turn_to_database(self.pg_pool, **kw)
        )
        app_state.read_persisted_rfq_turn_fn = (
            lambda **kw: read_persisted_rfq_turn_from_database(self.pg_pool, **kw)
        )

        for extra_k, extra_v in self.extra_state_bindings.items():
            setattr(app_state, extra_k, extra_v)

    def get_or_create_cartridge_registry(self) -> CartridgeRegistryPort:
        if self.cartridge_registry_port is not None:
            return self.cartridge_registry_port
        from src.adapters.driven.cartridge_store.catalog_cartridge_adapter import (
            TenantCartridgeRegistryAdapter,
        )

        self.cartridge_registry_port = TenantCartridgeRegistryAdapter()
        return self.cartridge_registry_port

    def _resolve_quote_state_and_commit_ports(
        self,
        *,
        commit_grant_verifier: Callable[[Any], bool] | None = None,
    ) -> tuple[QuoteStateRepositoryPort, VerifiedQuoteTurnCommitPort | None]:
        if self.quote_state_repo_port is None:
            raise RuntimeError(
                "QUOTE_STATE_REPOSITORY_UNCONFIGURED: Bind a single-mode PG16 or injected QuoteStateRepositoryPort."
            )
        state_repo: QuoteStateRepositoryPort = self.quote_state_repo_port
        commit_port = self.verified_turn_commit_port
        if commit_port is None and self.has_database_runtime:
            from src.adapters.driven.state_store.transactional_quote_repo import (
                PostgresVerifiedQuoteTurnCommitAdapter,
            )

            commit_port = PostgresVerifiedQuoteTurnCommitAdapter(
                self.pg_pool,
                commit_grant_verifier=commit_grant_verifier,
            )
        elif commit_port is None and isinstance(state_repo, VerifiedQuoteTurnCommitPort):
            commit_port = state_repo
        return state_repo, commit_port

    def get_or_create_quotation_workbench(self) -> QuotationWorkbenchUseCasePort:
        from src.core.shared_kernel.runtime_environment import evaluate_is_cloud_environment

        app_env_val = str(getattr(self.settings, "app_env", "") or "")
        if evaluate_is_cloud_environment(os.environ, app_env_override=app_env_val):
            raise RuntimeError(
                "FATAL_SINGLE_MODE_VIOLATION: Local CPU get_or_create_quotation_workbench() is forbidden "
                "in cloud runtime (INV-EP-01); use QuotationCopilotUseCase with Azure DI S0 & Foundry."
            )
        if self.quotation_workbench_use_case is not None:
            return self.quotation_workbench_use_case
        from sidecars.guardrail_notary import Ed25519GuardrailNotarySidecar
        from src.adapters.driven.blob_vault.claim_check_vault import ClaimCheckArtifactVaultAdapter
        from src.adapters.driven.commercial_pricing.deferred_commercial_scope_adapter import (
            DeferredCommercialScopeAdapter,
        )
        from src.adapters.driven.document_intake.document_intake_airlock import (
            DocumentIntakeAirlockAdapter,
        )
        from src.adapters.driven.document_intake.local_document_layout_extractor import (
            LocalDocumentLayoutIntelligenceAdapter,
        )
        from src.adapters.driven.document_intake.local_drawing_geometry_extractor import (
            LocalDrawingGeometryVisionAdapter,
        )
        from src.adapters.driven.ground_truth_parser.reference_offer_docx_parser import (
            AirlockedGroundTruthDocxAstAdapter,
        )
        from src.adapters.driven.proposal_renderer.technical_proposal_exporter import (
            TechnicalProposalDocumentExporter,
        )
        from src.adapters.driven.semantic_lifter.local_foundry_structured_slot_lifter import (
            LocalFoundryStructuredSlotLifterAdapter,
        )
        from src.core.use_cases.quotation.quotation_workbench import QuotationWorkbenchUseCase

        from src.adapters.driven.cartridge_store.catalog_cartridge_adapter import (
            TenantCartridgeRegistryAdapter,
        )
        from src.adapters.driven.document_intake.document_intake_airlock import (
            load_airlock_policy_from_cartridge,
        )

        cartridge = self.get_or_create_cartridge_registry()
        c_dir = (
            cartridge._cartridge_dir
            if isinstance(cartridge, TenantCartridgeRegistryAdapter)
            else None
        )
        claim_vault = ClaimCheckArtifactVaultAdapter(
            blob_vault=self.demand_blob_vault_port or self.blob_vault_port,
        )
        airlock = DocumentIntakeAirlockAdapter(
            claim_vault,
            airlock_policy=(
                load_airlock_policy_from_cartridge(c_dir) if c_dir is not None else None
            ),
        )
        layout_ext = LocalDocumentLayoutIntelligenceAdapter(
            airlock_port=airlock,
            blob_vault_port=claim_vault,
        )
        drawing_vis = LocalDrawingGeometryVisionAdapter(
            cartridge_port=cartridge,
            blob_vault_port=claim_vault,
        )
        slot_lifter = LocalFoundryStructuredSlotLifterAdapter()
        commercial_scope = _WorkbenchDeferredCommercialScopeBridge(
            DeferredCommercialScopeAdapter(cartridge_dir=c_dir)
        )
        notary_sidecar = Ed25519GuardrailNotarySidecar()
        state_repo, commit_port = self._resolve_quote_state_and_commit_ports(
            commit_grant_verifier=notary_sidecar.verify_commit_grant_signature,
        )
        exporter = TechnicalProposalDocumentExporter(
            artifact_vault=claim_vault,
            cartridge_dir=c_dir,
        )
        gt_parser = AirlockedGroundTruthDocxAstAdapter(cartridge_dir=c_dir)

        self.quotation_workbench_use_case = QuotationWorkbenchUseCase(
            cartridge_port=cartridge,
            dual_graph_port=cartridge,  # type: ignore[arg-type]
            airlock_port=airlock,
            layout_extractor_port=layout_ext,
            layout_intelligence_port=layout_ext,
            drawing_vision_port=drawing_vis,
            slot_lifter_port=slot_lifter,
            deferred_commercial_port=commercial_scope,
            renderer_port=exporter,
            state_repo_port=state_repo,
            gt_parser_port=gt_parser,
            notary_port=notary_sidecar,
            blob_vault_port=claim_vault,
            verified_turn_commit_port=commit_port,
        )
        return self.quotation_workbench_use_case

    def get_or_create_demand_rfq_runtime(self) -> dict[str, Any]:
        from src.core.shared_kernel.runtime_environment import evaluate_is_cloud_environment

        app_env_val = str(getattr(self.settings, "app_env", "") or "")
        if evaluate_is_cloud_environment(os.environ, app_env_override=app_env_val):
            raise RuntimeError(
                "FATAL_SINGLE_MODE_VIOLATION: Local CPU get_or_create_demand_rfq_runtime() is forbidden "
                "in cloud runtime (INV-EP-01); use QuotationCopilotUseCase & demand-rfq-job."
            )
        cached = self.extra_state_bindings.get("_demand_rfq_runtime")
        if isinstance(cached, dict):
            return cached

        from sidecars.guardrail_notary import Ed25519GuardrailNotarySidecar
        from src.adapters.driven.blob_vault.claim_check_vault import ClaimCheckArtifactVaultAdapter
        from src.adapters.driven.calibration.isotonic_confidence_calibrator import (
            MonotoneIsotonicConfidenceCalibrator,
        )
        from src.adapters.driven.commercial_pricing.deferred_commercial_scope_adapter import (
            DeferredCommercialScopeAdapter,
        )
        from src.adapters.driven.document_intake.document_intake_airlock import (
            DocumentIntakeAirlockAdapter,
        )
        from src.adapters.driven.document_intake.local_document_layout_extractor import (
            LocalDocumentLayoutIntelligenceAdapter,
        )
        from src.adapters.driven.proposal_renderer.buyer_turnaround_sheet_filler import (
            OpenpyxlBuyerTurnaroundSheetFiller,
        )
        from src.adapters.driven.proposal_renderer.technical_proposal_exporter import (
            TechnicalProposalDocumentExporter,
        )
        from src.core.use_cases.quotation.demand_rfq_intake import (
            DemandRfqIntakeUseCase,
            build_default_demand_rfq_playbook,
        )
        from src.core.use_cases.quotation.turn_mediator import ApplicationTurnMediator

        cartridge = self.get_or_create_cartridge_registry()
        claim_vault = ClaimCheckArtifactVaultAdapter(
            blob_vault=self.demand_blob_vault_port or self.blob_vault_port,
        )
        airlock = DocumentIntakeAirlockAdapter(claim_vault)
        intake = LocalDocumentLayoutIntelligenceAdapter(
            airlock_port=airlock,
            blob_vault_port=claim_vault,
        )
        commercial_scope = _WorkbenchDeferredCommercialScopeBridge(DeferredCommercialScopeAdapter())
        notary_sidecar = Ed25519GuardrailNotarySidecar()
        state_repo, commit_port = self._resolve_quote_state_and_commit_ports(
            commit_grant_verifier=notary_sidecar.verify_commit_grant_signature,
        )
        exporter = TechnicalProposalDocumentExporter(artifact_vault=claim_vault)
        mediator = self.turn_mediator or ApplicationTurnMediator(
            cartridge_port=cartridge,
            dual_graph_port=cartridge,  # type: ignore[arg-type]
            intake_port=intake,
            deferred_commercial_port=commercial_scope,
            notary_port=notary_sidecar,
            state_repo_port=state_repo,
            renderer_port=exporter,
            verified_turn_commit_port=commit_port,
            demand_case_repo_port=self.demand_quote_case_repo,
        )
        sheet_filler = self.sheet_filler_port or OpenpyxlBuyerTurnaroundSheetFiller()
        coordinator = self.demand_rfq_use_case or DemandRfqIntakeUseCase(
            cartridge_port=cartridge,
            dual_graph_port=cartridge,  # type: ignore[arg-type]
            mediator=mediator,
            verified_turn_commit_port=commit_port,
            turnaround_sheet_filler_port=sheet_filler,
            notary_port=notary_sidecar,
        )
        calibrator = self.confidence_calibrator or MonotoneIsotonicConfidenceCalibrator(
            model_epoch_id="DEMAND-RFQ-ISOTONIC-V1"
        )
        runtime = {
            "cartridge": cartridge,
            "mediator": mediator,
            "demand_rfq_use_case": coordinator,
            "calibrator": calibrator,
            "sheet_filler": sheet_filler,
            "build_playbook_fn": build_default_demand_rfq_playbook,
        }
        self.extra_state_bindings["_demand_rfq_runtime"] = runtime
        return runtime

    async def aclose(self) -> None:
        from src.adapters.driven.observability.otel_bootstrap import (
            flush_and_shutdown_otel_before_job_exit,
        )

        flush_and_shutdown_otel_before_job_exit(self.otel_provider)
        close_ext = getattr(self.coord_extractor_port, "aclose", None)
        if callable(close_ext):
            await close_ext()
        for adapter in (self.guild_specialists_adapter, self.steward_copilot_port):
            close_fn = getattr(adapter, "close", None) or getattr(adapter, "aclose", None)
            if callable(close_fn):
                res = close_fn()
                if res is not None and hasattr(res, "__await__"):
                    await res
        emb_client = getattr(self.embedding_provider_port, "_client", None)
        if emb_client is not None:
            close_emb = getattr(emb_client, "aclose", None)
            if callable(close_emb):
                await close_emb()
        if self.owns_quarantine_cc and self.quarantine_container_client:
            await self.quarantine_container_client.close()
        if self.corporate_directory_discovery_port is not None:
            close_dir = getattr(self.corporate_directory_discovery_port, "aclose", None)
            if callable(close_dir):
                await close_dir()
        if self.owns_blob_client and self.blob_client:
            await self.blob_client.close()
        if self.azure_credential:
            await self.azure_credential.close()
        if self.owns_pg_pool and self.pg_pool:
            await self.pg_pool.close()


def install_gateway_access_log_scrubber() -> None:
    """Installs Uvicorn SAS/token query-string redaction filter."""
    try:
        from src.adapters.driven.observability.otel_bootstrap import (
            install_uvicorn_access_query_scrubber,
        )

        install_uvicorn_access_query_scrubber()
    except ImportError:
        return


def build_engineering_quotation_http_server(
    container: ApplicationContainer,
    *,
    host: str = "127.0.0.1",
    port: int = 8080,
) -> Any:
    """Binds the container's `QuotationWorkbenchUseCasePort` onto the stdlib engineering HTTP server."""
    from src.adapters.driving.web_api.server import create_engineering_quotation_http_server

    service = container.get_or_create_quotation_workbench()
    return create_engineering_quotation_http_server(host=host, port=port, service=service)


def _pick_injected(ports: Mapping[str, Any], *keys: str) -> Any:
    for k in keys:
        if k in ports and ports[k] is not None:
            return ports[k]
    return None


async def build_application_container(
    settings: Any,
    *,
    pg_pool: Any = None,
    injected_ports: Mapping[str, Any] | None = None,
    workbench_use_case_override: QuotationWorkbenchUseCasePort | None = None,
) -> ApplicationContainer:
    """Constructs and wires `ApplicationContainer` for FastAPI lifespan or hermetic test injection."""
    from src.adapters.driven.observability.otel_bootstrap import configure_otel_tracer_provider
    from src.adapters.driving.connectors.external_discovery_connectors import (
        AzureBlobDropZoneDiscoveryAdapter,
        SharePointGraphDeltaDiscoveryAdapter,
    )
    from src.adapters.driving.web_api.local_dev_token_issuer import (
        build_local_dev_token_issuer,
    )
    from src.adapters.driving.web_api.auth_entra_oidc import (
        EntraV2JwksVerifier,
        assert_auth_mode_safe_at_boot,
        configure_principal_audit_mirror_sync,
        configure_token_revocation_repository,
        is_cloud_environment,
    )

    ports = dict(injected_ports or {})
    raw_settings_app_env = getattr(settings, "app_env", None)
    app_env = (
        str(raw_settings_app_env) if raw_settings_app_env is not None else os.getenv("APP_ENV", "")
    ).strip()
    is_cloud = is_cloud_environment(app_env)
    if is_cloud and not ports:
        validate_required_cloud_workload_env("workbenchGateway", os.environ, app_env=app_env)
    raw_auth_mode = str(getattr(settings, "auth_mode", AuthSchemeKind.ENTRA_OIDC_V2.value))
    verified_auth_mode = assert_auth_mode_safe_at_boot(raw_auth_mode, app_env)

    pool_dsn = str(getattr(settings, "database_pool_dsn", "")).strip()
    blob_ep = str(getattr(settings, "azure_storage_internal_endpoint", "")).strip()
    blob_cs = str(getattr(settings, "azure_storage_connection_string", "")).strip()
    quarantine_sas_url = str(getattr(settings, "azure_storage_quarantine_sas_url", "")).strip()
    public_sas_ep = str(getattr(settings, "azure_storage_public_sas_endpoint", blob_ep)).strip()

    eff_pool = pg_pool if bool(pg_pool) else ports.get("pg_pool")
    owns_pg_pool = False
    blob_client = ports.get("blob_client")
    owns_blob_client = False
    quarantine_cc = ports.get("quarantine_container_client")
    owns_quarantine_cc = False
    azure_cred: Any = None
    forbidden_cloud_azurite = False
    is_azurite_conn_str = False

    if not eff_pool and pool_dsn:
        from src.adapters.driven.db.pg_pool import create_pgbouncer_transaction_pool

        eff_pool = create_pgbouncer_transaction_pool(pool_dsn, role="workbench_gateway")
        await eff_pool.open(wait=False)
        owns_pg_pool = True

    if is_cloud and not ports:
        from azure.identity.aio import DefaultAzureCredential
        from src.adapters.driven.blob_vault.azure_blob_vault_adapter import (
            build_resilient_azure_async_transport,
        )

        azure_cred = DefaultAzureCredential(
            managed_identity_client_id=os.getenv("AZURE_CLIENT_ID") or None,
            transport=build_resilient_azure_async_transport(
                block_size=65_536, read_timeout=20.0
            ),
        )

    if blob_client is None and quarantine_cc is None:
        if quarantine_sas_url and not blob_cs:
            from azure.storage.blob.aio import ContainerClient
            from src.adapters.driven.blob_vault.azure_blob_vault_adapter import (
                build_resilient_azure_async_transport,
            )

            quarantine_cc = ContainerClient.from_container_url(
                quarantine_sas_url,
                transport=build_resilient_azure_async_transport(),
            )
            owns_quarantine_cc = True
        elif blob_cs or blob_ep:
            from azure.storage.blob.aio import BlobServiceClient
            from src.adapters.driven.blob_vault.azure_blob_vault_adapter import (
                build_resilient_azure_async_transport,
            )

            if blob_cs:
                _ = urlparse(blob_ep).hostname or ""
                if is_cloud and "devstoreaccount1" in blob_cs:
                    forbidden_cloud_azurite = True
                else:
                    is_azurite_conn_str = True
                    az_api_ver = "2024-11-04" if ("devstoreaccount1" in blob_cs or "127.0.0.1" in blob_cs) else None
                    blob_client = BlobServiceClient.from_connection_string(
                        blob_cs,
                        api_version=az_api_ver,
                        transport=build_resilient_azure_async_transport(),
                    )
                    owns_blob_client = True
            elif blob_ep.startswith("http://") and not is_cloud:
                is_azurite_conn_str = True
                azurite_well_known = (
                    "DefaultEndpointsProtocol=http;AccountName=devstoreaccount1;"
                    "AccountKey=Eby8vdM02xNOcqFlqUwJPLlmEtlCDXJ1OUzFT50uSRZ6IFsuFq2UVErCz4I6tq/K1SZFPTOtr/KBHBeksoGMGw==;"
                    f"BlobEndpoint={blob_ep};"
                )
                blob_client = BlobServiceClient.from_connection_string(
                    azurite_well_known,
                    api_version="2024-11-04",
                    transport=build_resilient_azure_async_transport(),
                )
                owns_blob_client = True
            else:
                if azure_cred is None:
                    from azure.identity.aio import DefaultAzureCredential

                    client_id = os.getenv("AZURE_CLIENT_ID") or None
                    azure_cred = DefaultAzureCredential(
                        managed_identity_client_id=client_id,
                        transport=build_resilient_azure_async_transport(
                            block_size=65_536, read_timeout=20.0
                        ),
                    )
                blob_client = BlobServiceClient(
                    account_url=blob_ep,
                    credential=azure_cred,
                    transport=build_resilient_azure_async_transport(),
                )
                owns_blob_client = True

    if blob_cs or blob_ep:
        from src.adapters.driven.blob_vault.azure_blob_vault_adapter import (
            assert_azurite_mode_never_runs_in_cloud,
        )

        assert_azurite_mode_never_runs_in_cloud(
            "AZURITE_DEV_KEY" if (blob_cs or blob_ep.startswith("http://")) else "ENTRA_RBAC",
            blob_ep,
            app_env=app_env,
        )

    blob_vault_port: CatalogBlobVaultPort | None = _pick_injected(ports, "blob_vault_port")
    if blob_vault_port is None and blob_client is not None:
        from src.adapters.driven.blob_vault.azure_blob_vault_adapter import (
            AzureBlobClaimCheckVaultAdapter,
            ensure_blob_vault_topology,
        )

        if is_azurite_conn_str:
            default_cors = "" if is_cloud else "http://localhost:8080"
            cors_origin = os.getenv("ALLOWED_SPA_CORS_ORIGIN", default_cors).strip()
            try:
                await ensure_blob_vault_topology(
                    blob_client,
                    is_azurite=True,
                    allowed_cors_origins=[cors_origin] if cors_origin else None,
                )
            except Exception as exc:
                err_text = f"{type(exc).__name__}: {exc}"
                if any(marker in err_text for marker in _AZURITE_ALLOWED_TOPOLOGY_MARKERS):
                    _LOGGER.warning(
                        "Azurite blob topology bootstrap skipped known emulator header limitation: %s",
                        err_text,
                    )
                else:
                    raise
        blob_vault_port = AzureBlobClaimCheckVaultAdapter(
            blob_client,
            is_azurite=is_azurite_conn_str,
            internal_endpoint=blob_ep,
            public_sas_endpoint=public_sas_ep,
        )

    from src.adapters.driven.security.pg_worm_notary_adapter import (
        ed25519_verify_raw_hex,
    )
    from src.bootstrap.port_trace_interceptor import (
        TracedCatalogBlobVaultProxy,
        TracedEntraTidTenantResolverProxy,
        TracedFinOpsTelemetryProxy,
        TracedGovernanceWormNotaryProxy,
    )

    if blob_vault_port is not None and not isinstance(
        blob_vault_port, TracedCatalogBlobVaultProxy
    ):
        blob_vault_port = TracedCatalogBlobVaultProxy(
            blob_vault_port,
            service_name="platform-workbench-api",
        )

    ephemeral_issuer = _pick_injected(ports, "ephemeral_oidc_issuer")
    if ephemeral_issuer is None:
        ephemeral_issuer = build_local_dev_token_issuer(
            auth_mode=verified_auth_mode, app_env=app_env
        )
        if ephemeral_issuer is not None and not ports.get("ephemeral_personas"):
            ports["ephemeral_personas"] = ephemeral_issuer.public_persona_directory()
    resolved_tenant_resolver = _pick_injected(ports, "tenant_resolver")
    if resolved_tenant_resolver is None and eff_pool:
        from src.adapters.driven.state_store.postgres_entra_tid_resolver import (
            PostgresPrimaryEntraTidResolver,
        )

        traced_resolver = TracedEntraTidTenantResolverProxy(
            PostgresPrimaryEntraTidResolver(eff_pool),
            service_name="platform-workbench-api",
        )
        resolved_tenant_resolver = traced_resolver.resolve_tenant_id_async
    jwks_verifier = _pick_injected(ports, "jwks_verifier") or EntraV2JwksVerifier(
        auth_mode=verified_auth_mode,
        entra_tenant_id=str(getattr(settings, "entra_tenant_id", "")).strip(),
        entra_client_id=str(getattr(settings, "entra_client_id", "")).strip(),
        ephemeral_oidc_issuer=ephemeral_issuer,
        tenant_resolver=resolved_tenant_resolver,
    )
    if (
        resolved_tenant_resolver is not None
        and isinstance(jwks_verifier, EntraV2JwksVerifier)
        and jwks_verifier.tenant_resolver is None
    ):
        jwks_verifier.set_tenant_resolver(resolved_tenant_resolver)

    workflow_trace_recorder_port = _pick_injected(ports, "workflow_trace_recorder_port")
    platform_sync_daemon_port = _pick_injected(ports, "platform_sync_daemon_port")
    platform_ops_routing_and_budget_port = _pick_injected(
        ports, "platform_ops_routing_and_budget_port"
    )
    supply_compilation_brake_repo = _pick_injected(ports, "supply_compilation_brake_repo")
    supply_governance_proposal_repo = _pick_injected(ports, "supply_governance_proposal_repo")
    supply_epoch_safety_delta_port = _pick_injected(ports, "supply_epoch_safety_delta_port")
    supply_diagnostics_finding_bridge_port = _pick_injected(
        ports, "supply_diagnostics_finding_bridge_port"
    )
    normative_pack_release_repo = _pick_injected(ports, "normative_pack_release_repo")
    normative_pack_release_compiler_port = _pick_injected(
        ports, "normative_pack_release_compiler_port"
    )
    corporate_directory_discovery_port = _pick_injected(
        ports,
        "corporate_directory_discovery_port",
        "directory_discovery_port",
    )
    user_access_governance_repo = _pick_injected(
        ports,
        "user_access_governance_repo",
        "tenant_user_access_governance_repo",
    )
    if eff_pool is not None:
        from src.adapters.driven.catalog_stewardship.pg_supply_governance_and_brake_repository import (
            PgSupplyCompilationBrakeRepository,
            PgSupplyDiagnosticsFindingBridgeAdapter,
            PgSupplyEpochSafetyDeltaAdapter,
        )
        from src.adapters.driven.normative_packs.pg_layered_normative_pack_adapter import (
            PostgresNormativePackReleaseRepository,
        )
        from src.adapters.driven.observability.pg_workflow_trace_recorder import (
            PgWorkflowTraceRecorder,
        )
        from src.adapters.driven.platform_ops.pg_platform_ops_and_daemon_repository import (
            PgPlatformOpsRoutingAndBudgetRepository,
            PgPlatformSyncDaemonRepository,
        )
        from src.adapters.driven.security.pg_user_access_governance_repository import (
            PostgresUserAccessGovernanceRepositoryAdapter,
        )

        if workflow_trace_recorder_port is None:
            workflow_trace_recorder_port = PgWorkflowTraceRecorder(eff_pool)
        if platform_sync_daemon_port is None:
            platform_sync_daemon_port = PgPlatformSyncDaemonRepository(eff_pool)
        if platform_ops_routing_and_budget_port is None:
            platform_ops_routing_and_budget_port = PgPlatformOpsRoutingAndBudgetRepository(eff_pool)
        if supply_compilation_brake_repo is None:
            supply_compilation_brake_repo = PgSupplyCompilationBrakeRepository(eff_pool)
        if supply_epoch_safety_delta_port is None:
            supply_epoch_safety_delta_port = PgSupplyEpochSafetyDeltaAdapter(eff_pool)
        if supply_diagnostics_finding_bridge_port is None:
            supply_diagnostics_finding_bridge_port = PgSupplyDiagnosticsFindingBridgeAdapter(
                eff_pool
            )
        if normative_pack_release_repo is None:
            normative_pack_release_repo = PostgresNormativePackReleaseRepository(eff_pool)
        if user_access_governance_repo is None:
            user_access_governance_repo = PostgresUserAccessGovernanceRepositoryAdapter(eff_pool)

    if corporate_directory_discovery_port is None and (eff_pool is not None or is_cloud):
        from src.adapters.driven.security.microsoft_graph_directory_adapter import (
            MicrosoftGraphReadBasicDirectoryAdapter,
        )

        corporate_directory_discovery_port = MicrosoftGraphReadBasicDirectoryAdapter()

    if (
        user_access_governance_repo is not None
        and isinstance(jwks_verifier, EntraV2JwksVerifier)
        and jwks_verifier.user_access_governance_repo is None
    ):
        jwks_verifier.set_user_access_governance_repo(user_access_governance_repo)

    if (
        platform_sync_daemon_port is not None
        and isinstance(jwks_verifier, EntraV2JwksVerifier)
        and jwks_verifier.daemon_status_verifier is None
    ):
        jwks_verifier.set_daemon_status_verifier(
            platform_sync_daemon_port.is_daemon_active_ro_async
        )

    token_revocation_port: TokenRevocationRepositoryPort | None = _pick_injected(
        ports, "token_revocation_port"
    )
    tenant_advisory_lock_port: TenantAdvisoryLockPort = (
        _pick_injected(ports, "tenant_advisory_lock_port") or _UnconfiguredTenantAdvisoryLock()
    )
    quote_state_repo_port: QuoteStateRepositoryPort | None = _pick_injected(
        ports, "quote_state_repo_port", "state_repo_port"
    )
    verified_turn_commit_port: VerifiedQuoteTurnCommitPort | None = _pick_injected(
        ports, "verified_turn_commit_port"
    )

    finops_port = _pick_injected(ports, "finops_port")
    worm_notary_port = _pick_injected(ports, "worm_notary_port")
    fenced_queue_port = _pick_injected(ports, "fenced_queue_port")
    catalog_ingestion_port = _pick_injected(ports, "catalog_ingestion_port", "supply_intake_port")
    optical_extraction_port = _pick_injected(
        ports, "optical_extraction_port", "supply_optical_port"
    )
    corpus_triage_repo_port = _pick_injected(
        ports, "corpus_triage_repo_port", "supply_triage_repo_port"
    )
    cohort_barrier_repo_port = _pick_injected(
        ports, "cohort_barrier_repo_port", "supply_barrier_repo_port"
    )
    source_discovery_repo_port = _pick_injected(
        ports, "source_discovery_repo_port", "supply_discovery_repo_port"
    )
    proposal_template_repo_port = _pick_injected(
        ports, "proposal_template_repo_port", "supply_template_repo_port"
    )
    template_sanitizer_port = _pick_injected(
        ports,
        "template_sanitizer_port",
        "proposal_template_sanitizer_port",
        "supply_template_sanitizer_port",
    )
    catalog_compiler_repo_port = _pick_injected(
        ports, "catalog_compiler_repo_port", "supply_compiler_repo_port"
    )
    slice_extractor_port = _pick_injected(
        ports,
        "slice_extractor_port",
        "catalog_slice_extractor_port",
        "supply_slice_extractor_port",
    )
    rule_graph_port = _pick_injected(ports, "rule_graph_port", "cpq_rule_graph_port")
    normative_pack_port = _pick_injected(ports, "normative_pack_port")
    safety_standards_uc = _pick_injected(
        ports, "safety_standards_use_case", "supply_safety_service"
    )
    epoch_release_uc = _pick_injected(
        ports, "epoch_release_use_case", "supply_epoch_release_service"
    )
    precedent_canary_uc = _pick_injected(
        ports, "precedent_and_canary_use_case", "supply_precedent_and_canary_service"
    )
    guild_compilation_uc = _pick_injected(
        ports, "guild_compilation_use_case", "supply_guild_service"
    )
    catalog_studio_uc = _pick_injected(ports, "catalog_studio_use_case")
    tenant_governance_uc = _pick_injected(ports, "tenant_governance_use_case")
    corpus_triage_uc = _pick_injected(ports, "corpus_triage_use_case")
    catalog_compiler_uc = _pick_injected(ports, "catalog_compiler_use_case")
    source_upload_uc = _pick_injected(ports, "source_upload_use_case")
    cohort_discovery_uc = _pick_injected(ports, "cohort_discovery_use_case")
    proposal_template_uc = _pick_injected(ports, "proposal_template_use_case")
    token_revocation_uc = _pick_injected(ports, "token_revocation_use_case")
    sheet_filler_port = _pick_injected(ports, "sheet_filler_port")
    discovery_adapters = _pick_injected(
        ports,
        "discovery_adapters",
        "source_discovery_adapters",
        "supply_discovery_adapters",
    )
    model_router_port = _pick_injected(ports, "model_router_port")
    embedding_provider_port = _pick_injected(
        ports, "embedding_provider_port", "embedding_provider"
    )
    guild_specialists_adapter = _pick_injected(ports, "guild_specialists_adapter")
    steward_copilot_port = _pick_injected(ports, "steward_copilot_port")
    cartridge_assembly_uc = _pick_injected(ports, "cartridge_assembly_use_case")
    catalog_ingestion_driving_port = _pick_injected(ports, "catalog_ingestion_driving_port")
    cohort_discovery_driving_port = _pick_injected(ports, "cohort_discovery_driving_port")
    proposal_template_studio_driving_port = _pick_injected(
        ports, "proposal_template_studio_driving_port"
    )
    catalog_compiler_explorer_driving_port = _pick_injected(
        ports, "catalog_compiler_explorer_driving_port"
    )
    cross_slice_join_lifecycle_port = _pick_injected(ports, "cross_slice_join_lifecycle_port")
    supply_wal_fence_port = _pick_injected(ports, "supply_wal_fence_port")
    bundle_archive_port = _pick_injected(ports, "bundle_archive_port")
    cartridge_registry_port = _pick_injected(
        ports, "cartridge_registry_port", "cartridge_registry"
    )
    demand_blob_vault_port = _pick_injected(ports, "demand_blob_vault_port") or blob_vault_port
    read_audit_port = _pick_injected(ports, "read_audit_port")
    demand_quote_case_repo = _pick_injected(ports, "demand_quote_case_repo")
    demand_job_queue_port = _pick_injected(ports, "demand_job_queue_port")
    proposal_issuance_repo = _pick_injected(ports, "proposal_issuance_repo")
    demand_finops_control_room_repo = _pick_injected(
        ports, "demand_finops_control_room_repo", "demand_control_room_repo"
    )
    demand_finops_governor_port = _pick_injected(
        ports, "demand_finops_governor_port"
    ) or demand_finops_control_room_repo
    demand_uat_airlock_repo = _pick_injected(ports, "demand_uat_airlock_repo")
    demand_uat_overlay_repo = _pick_injected(ports, "demand_uat_overlay_repo")
    demand_calibration_repo = _pick_injected(ports, "demand_calibration_repo")
    demand_worm_replay_repo = _pick_injected(ports, "demand_worm_replay_repo")
    sanitized_state_handle_port = _pick_injected(ports, "sanitized_state_handle_port")
    vendor_sourcing_port = _pick_injected(ports, "vendor_sourcing_port")
    installed_base_history_port = _pick_injected(ports, "installed_base_history_port")
    commercial_valuation_port = _pick_injected(ports, "commercial_valuation_port")
    demand_vision_port = _pick_injected(ports, "demand_vision_port")
    demand_slot_lifter_port = _pick_injected(ports, "demand_slot_lifter_port")
    blind_spot_critic_port = _pick_injected(ports, "blind_spot_critic_port")
    quotation_copilot_port = _pick_injected(ports, "quotation_copilot_port")
    demand_progress_replay_port = _pick_injected(
        ports, "demand_progress_replay_port"
    ) or quotation_copilot_port
    demand_governance_port = _pick_injected(ports, "demand_governance_port")
    demand_uat_calibration_port = _pick_injected(
        ports, "demand_uat_calibration_port"
    ) or demand_governance_port
    catalog_retrieval_port = _pick_injected(ports, "catalog_retrieval_port")
    job_wakeup_port = _pick_injected(ports, "job_wakeup_port")
    crucible_runner_port = _pick_injected(ports, "crucible_runner_port")

    if template_sanitizer_port is None:
        from src.adapters.driven.proposal_renderer.openxml_template_sanitizer import (
            OpenXmlTemplateSanitizerGate,
        )

        template_sanitizer_port = OpenXmlTemplateSanitizerGate()

    if eff_pool is not None and worm_notary_port is None:
        from src.adapters.driven.security.pg_worm_notary_adapter import (
            PostgresWormGovernanceNotaryAdapter,
        )

        worm_notary_port = TracedGovernanceWormNotaryProxy(
            PostgresWormGovernanceNotaryAdapter(eff_pool, app_env=app_env),
            service_name="platform-workbench-api",
        )

    if eff_pool is not None and supply_governance_proposal_repo is None:
        from src.adapters.driven.catalog_stewardship.pg_supply_governance_and_brake_repository import (
            PgSupplyGovernanceProposalRepository,
        )

        supply_governance_proposal_repo = PgSupplyGovernanceProposalRepository(
            eff_pool,
            worm_notary=worm_notary_port,
        )

    if normative_pack_port is None:
        from src.adapters.driven.normative_packs.pack_loader_adapter import (
            JsonNormativeStandardsPackAdapter,
        )
        from src.adapters.driven.normative_packs.pg_layered_normative_pack_adapter import (
            DrivenNormativePackReleaseCompilerAdapter,
            PgLayeredNormativeStandardsPackAdapter,
        )

        pack_holder: list[Any] = []
        running_loop = asyncio.get_running_loop()
        pin_resolver = _pick_injected(ports, "tenant_pack_pin_resolver") or (
            _make_pg_tenant_pack_pin_resolver(
                eff_pool,
                running_loop,
                pack_holder,
                worm_notary=worm_notary_port,
                release_repo=normative_pack_release_repo,
            )
            if eff_pool is not None
            else None
        )
        if normative_pack_release_repo is not None:
            layered_pack_adapter = PgLayeredNormativeStandardsPackAdapter(
                release_repo=normative_pack_release_repo,
                worm_notary=worm_notary_port,
                tenant_pack_pin_resolver=pin_resolver,
                owner_loop=running_loop,
            )
            normative_pack_port = layered_pack_adapter
            if normative_pack_release_compiler_port is None:
                normative_pack_release_compiler_port = layered_pack_adapter.release_compiler
        else:
            normative_pack_port = JsonNormativeStandardsPackAdapter(
                tenant_pack_pin_resolver=pin_resolver,
            )
            if normative_pack_release_compiler_port is None:
                normative_pack_release_compiler_port = DrivenNormativePackReleaseCompilerAdapter()
        pack_holder.append(normative_pack_port)
    elif normative_pack_release_compiler_port is None:
        from src.adapters.driven.normative_packs.pg_layered_normative_pack_adapter import (
            DrivenNormativePackReleaseCompilerAdapter,
            PgLayeredNormativeStandardsPackAdapter,
        )

        if isinstance(normative_pack_port, PgLayeredNormativeStandardsPackAdapter):
            normative_pack_release_compiler_port = normative_pack_port.release_compiler
        else:
            normative_pack_release_compiler_port = DrivenNormativePackReleaseCompilerAdapter()

    if eff_pool and token_revocation_port is None:
        from src.adapters.driven.security.pg_token_revocation_repository import (
            PostgresTenantAdvisoryLockAdapter,
            PostgresTokenRevocationRepositoryAdapter,
        )

        token_revocation_port = PostgresTokenRevocationRepositoryAdapter(eff_pool)
        if isinstance(tenant_advisory_lock_port, _UnconfiguredTenantAdvisoryLock):
            tenant_advisory_lock_port = PostgresTenantAdvisoryLockAdapter(eff_pool)

    if eff_pool and blob_vault_port is not None:
        from src.adapters.driven.cartridge_store.bundle_archive_adapter import (
            CartridgeBundleArchiveAdapter,
        )
        from src.adapters.driven.cartridge_store.pg_partition_retrieval_adapter import (
            PostgresPartitionRetrievalAdapter,
        )
        from src.adapters.driven.catalog_compiler.brochure_slice_extractor_adapter import (
            BrochureSpatialSliceExtractorAdapter,
        )
        from src.adapters.driven.catalog_compiler.pg_catalog_compiler_repository import (
            PostgresCatalogCompilerRepositoryAdapter,
        )
        from src.adapters.driven.catalog_compiler.pg_epoch_release_repository import (
            PostgresEpochReleaseRepositoryAdapter,
        )
        from src.adapters.driven.catalog_compiler.pg_precedent_canary_repository import (
            PostgresPrecedentCanaryRepositoryAdapter,
        )
        from src.adapters.driven.catalog_compiler.pg_rule_graph_adapter import (
            PostgresRecursiveCteRuleGraphAdapter,
        )
        from src.adapters.driven.catalog_compiler.pg_safety_compiler_repository import (
            PostgresSafetyCompilerRepositoryAdapter,
        )
        from src.adapters.driven.catalog_guild.foundry_guild_specialists_adapter import (
            FoundryGuildSpecialistsAdapter,
        )
        from src.adapters.driven.catalog_guild.foundry_model_router_adapter import (
            AzureFoundryIndiaModelRouterAdapter,
        )
        from src.adapters.driven.catalog_guild.pg_guild_checkpoint_repository import (
            PostgresGuildCheckpointRepositoryAdapter,
        )
        from src.adapters.driven.catalog_ingestion.pg_catalog_ingestion_repository import (
            PostgresCatalogIngestionRepositoryAdapter,
        )
        from src.adapters.driven.catalog_ingestion.pg_cohort_barrier_repository import (
            PostgresCohortBarrierRepositoryAdapter,
        )
        from src.adapters.driven.catalog_ingestion.pg_corpus_triage_repository import (
            PostgresCorpusTriageRepositoryAdapter,
        )
        from src.adapters.driven.catalog_ingestion.pg_optical_extraction_repository import (
            PostgresOpticalExtractionRepositoryAdapter,
        )
        from src.adapters.driven.proposal_renderer.pg_proposal_template_repository import (
            PostgresProposalTemplateRepositoryAdapter,
        )
        from src.adapters.driven.catalog_ingestion.pg_source_discovery_repository import (
            PostgresSourceDiscoveryRepositoryAdapter,
        )
        from src.adapters.driven.catalog_studio.pg_catalog_studio_repository import (
            PostgresCatalogStudioRepositoryAdapter,
        )
        from src.adapters.driven.catalog_studio.steward_copilot_adapter import (
            AzureFoundryStewardCopilotAdapter,
        )
        from src.adapters.driven.observability.pg_finops_ledger_adapter import (
            PostgresFinOpsLedgerAdapter,
        )
        from src.adapters.driven.queue.pg_fenced_job_queue_adapter import (
            PostgresFencedJobQueueAdapter,
        )
        from src.adapters.driven.security.pg_worm_notary_adapter import (
            PostgresWormGovernanceNotaryAdapter,
        )
        from src.adapters.driven.tenant_governance.pg_tenant_governance_repository import (
            AzureArmSupplyJobStartAdapter,
            DeterministicZeroHistoryCrucibleRunner,
            PostgresTenantGovernanceRepositoryAdapter,
        )
        from src.core.use_cases.catalog_stewardship.cartridge_assembly_use_case import (
            CartridgeAssemblyUseCase,
        )
        from src.core.use_cases.catalog_stewardship.catalog_studio_use_case import (
            CatalogStudioUseCase,
        )
        from src.core.use_cases.catalog_stewardship.corpus_triage_use_case import (
            CorpusTriageUseCase,
        )
        from src.core.use_cases.catalog_stewardship.cross_slice_join_lifecycle_use_case import (
            CrossSliceJoinLifecycleUseCase,
        )
        from src.core.use_cases.catalog_stewardship.epoch_release_use_case import (
            EpochReleaseUseCase,
        )
        from src.core.use_cases.catalog_stewardship.guild_compilation_use_case import (
            GuildCompilationUseCase,
        )
        from src.core.use_cases.catalog_stewardship.precedent_and_canary_use_case import (
            PrecedentAndCanaryUseCase,
        )
        from src.core.use_cases.catalog_stewardship.safety_standards_use_case import (
            SafetyStandardsUseCase,
        )
        from src.core.use_cases.catalog_stewardship.tenant_governance_and_finops_use_case import (
            TenantGovernanceAndFinOpsUseCase,
        )

        from src.adapters.driven.observability.finops_retail_calibrator import (
            AzureCostManagementActualsAdapter,
            HttpAzureRetailMetersAdapter,
        )
        from src.core.shared_kernel.frozen_snapshot_signing import (
            verify_deterministic_lifted_envelope_replay,
        )

        finops_port = finops_port or PostgresFinOpsLedgerAdapter(eff_pool)
        if not isinstance(finops_port, TracedFinOpsTelemetryProxy):
            finops_port = TracedFinOpsTelemetryProxy(
                finops_port,
                service_name="platform-workbench-api",
            )
        worm_notary_port = worm_notary_port or PostgresWormGovernanceNotaryAdapter(
            eff_pool, app_env=app_env
        )
        if not isinstance(worm_notary_port, TracedGovernanceWormNotaryProxy):
            worm_notary_port = TracedGovernanceWormNotaryProxy(
                worm_notary_port,
                service_name="platform-workbench-api",
            )
        fenced_queue_port = fenced_queue_port or PostgresFencedJobQueueAdapter(eff_pool)
        catalog_ingestion_port = catalog_ingestion_port or PostgresCatalogIngestionRepositoryAdapter(
            eff_pool
        )
        optical_extraction_port = optical_extraction_port or PostgresOpticalExtractionRepositoryAdapter(
            eff_pool
        )
        corpus_triage_repo_port = corpus_triage_repo_port or PostgresCorpusTriageRepositoryAdapter(
            eff_pool, worm_notary_port, blob_vault=blob_vault_port
        )
        cohort_barrier_repo_port = cohort_barrier_repo_port or PostgresCohortBarrierRepositoryAdapter(
            eff_pool, blob_vault_port, worm_notary_port
        )
        source_discovery_repo_port = (
            source_discovery_repo_port or PostgresSourceDiscoveryRepositoryAdapter(eff_pool)
        )
        proposal_template_repo_port = (
            proposal_template_repo_port
            or PostgresProposalTemplateRepositoryAdapter(
                eff_pool, blob_vault_port, worm_notary_port
            )
        )
        catalog_compiler_repo_port = (
            catalog_compiler_repo_port
            or PostgresCatalogCompilerRepositoryAdapter(eff_pool, blob_vault=blob_vault_port)
        )
        slice_extractor_port = slice_extractor_port or BrochureSpatialSliceExtractorAdapter()
        rule_graph_port = rule_graph_port or PostgresRecursiveCteRuleGraphAdapter(
            eff_pool, worm_notary=worm_notary_port
        )

        safety_repo: SafetyCompilerRepositoryPort = PostgresSafetyCompilerRepositoryAdapter(
            eff_pool, blob_vault=blob_vault_port, worm_notary=worm_notary_port
        )
        epoch_repo: EpochReleaseRepositoryPort = PostgresEpochReleaseRepositoryAdapter(
            eff_pool, worm_notary=worm_notary_port
        )
        precedent_repo: PrecedentCanaryRepositoryPort = PostgresPrecedentCanaryRepositoryAdapter(
            eff_pool, worm_notary=worm_notary_port
        )
        guild_repo: GuildCheckpointRepositoryPort = PostgresGuildCheckpointRepositoryAdapter(
            eff_pool, worm_notary=worm_notary_port
        )
        studio_repo: CatalogStudioRepositoryPort = PostgresCatalogStudioRepositoryAdapter(
            eff_pool, worm_notary=worm_notary_port
        )
        governance_repo: TenantGovernanceRepositoryPort = PostgresTenantGovernanceRepositoryAdapter(
            eff_pool, worm_notary=worm_notary_port
        )

        cog_token_provider = (
            _build_azure_bearer_token_provider(
                azure_cred, scope="https://cognitiveservices.azure.com/.default"
            )
            if azure_cred is not None
            else None
        )
        arm_token_provider = (
            _build_azure_bearer_token_provider(
                azure_cred, scope="https://management.azure.com/.default"
            )
            if azure_cred is not None
            else None
        )
        graph_token_provider = (
            _build_azure_bearer_token_provider(
                azure_cred, scope="https://graph.microsoft.com/.default"
            )
            if azure_cred is not None
            else None
        )
        demand_foundry_ep = (
            os.getenv("AZURE_FOUNDRY_DEMAND_ENDPOINT", "").strip()
            or os.getenv("AZURE_FOUNDRY_ENDPOINT", "").strip()
        )
        demand_foundry_key = os.getenv("AZURE_FOUNDRY_DEMAND_API_KEY", "").strip()
        supply_foundry_ep = (
            os.getenv("AZURE_FOUNDRY_SUPPLY_ENDPOINT", "").strip()
            or os.getenv("AZURE_FOUNDRY_TRIAGE_ENDPOINT", "").strip()
        )
        supply_foundry_key = os.getenv("AZURE_FOUNDRY_TRIAGE_API_KEY", "").strip()

        built_emb_adapter, emb_transport = _build_foundry_embedding_stack(
            foundry_endpoint=demand_foundry_ep,
            api_key=demand_foundry_key,
            azure_cred=azure_cred,
        )
        if embedding_provider_port is None:
            embedding_provider_port = built_emb_adapter
        if emb_transport is None and embedding_provider_port is not None:

            async def _injected_emb_transport(
                _binding: Any, batch: Sequence[str]
            ) -> tuple[tuple[Decimal, ...], ...]:
                return await embedding_provider_port.embed_texts_batch(
                    tenant_id=UUID("00000000-0000-0000-0000-000000000000"),
                    texts=batch,
                )

            emb_transport = _injected_emb_transport

        model_router_port = model_router_port or AzureFoundryIndiaModelRouterAdapter(
            pg_pool=eff_pool,
            embedding_transport=emb_transport,
        )
        # SEC-05 75% ⊥ 25% bulkhead: workbenchGateway intentionally omits AZURE_FOUNDRY_SUPPLY_ENDPOINT
        # and delegates heavy S0..S4 guild inference to supply-compiler-job.
        if guild_specialists_adapter is None and supply_foundry_ep:
            guild_specialists_adapter = FoundryGuildSpecialistsAdapter(
                model_router=model_router_port,
                endpoint_url=supply_foundry_ep,
                api_key=supply_foundry_key,
                bearer_token_provider=cog_token_provider,
            )
        steward_copilot_port = steward_copilot_port or AzureFoundryStewardCopilotAdapter(
            model_router=model_router_port,  # type: ignore[arg-type]
            finops_port=finops_port,
            endpoint_url=demand_foundry_ep,
            api_key=demand_foundry_key,
            bearer_token_provider=cog_token_provider,
        )
        bundle_archive_port = bundle_archive_port or CartridgeBundleArchiveAdapter(
            app_env=app_env,
            signing_seed_hex=_resolve_bundle_signing_seed_hex(role_scope="WORKBENCH_GOVERNANCE"),
            blob_vault=blob_vault_port,
        )
        retrieval_port = catalog_retrieval_port or PostgresPartitionRetrievalAdapter(
            eff_pool,
            embedding_provider=embedding_provider_port,
        )
        catalog_retrieval_port = retrieval_port
        job_wakeup_port = job_wakeup_port or AzureArmSupplyJobStartAdapter(
            bearer_token_provider=arm_token_provider,
        )
        crucible_runner = crucible_runner_port or DeterministicZeroHistoryCrucibleRunner()
        crucible_runner_port = crucible_runner
        cartridge_assembly_uc = cartridge_assembly_uc or CartridgeAssemblyUseCase(
            bundle_archive=bundle_archive_port,
            epoch_repo=epoch_repo,
            worm_notary=worm_notary_port,
        )

        safety_standards_uc = safety_standards_uc or SafetyStandardsUseCase(
            safety_repo=safety_repo,
            compiler_repo=catalog_compiler_repo_port,
            normative_pack_port=normative_pack_port,
            rule_graph_port=rule_graph_port,
            worm_notary=worm_notary_port,
        )
        epoch_slug = os.getenv("CARTRIDGE_SLUG", "CATALOG").strip().upper() or "CATALOG"
        epoch_release_uc = epoch_release_uc or EpochReleaseUseCase(
            epoch_repo=epoch_repo,
            compiler_repo=catalog_compiler_repo_port,
            template_repo=proposal_template_repo_port,
            safety_use_case=safety_standards_uc,
            normative_pack_port=normative_pack_port,
            worm_notary=worm_notary_port,
            embedding_provider=embedding_provider_port,
            model_router=model_router_port,
            canary_repo=precedent_repo,
            studio_repo=studio_repo,
            governance_repo=governance_repo,
            cartridge_assembly_use_case=cartridge_assembly_uc,
            allow_placeholder_bundle_seal=_placeholder_bundle_seal_allowed(),
            default_epoch_prefix=f"EPOCH-{epoch_slug}",
        )
        cross_slice_join_lifecycle_port = (
            cross_slice_join_lifecycle_port
            or CrossSliceJoinLifecycleUseCase(
                guild_repo=guild_repo,
                worm_notary=worm_notary_port,
                compiler_repo=catalog_compiler_repo_port,
                normative_pack_port=normative_pack_port,
            )
        )
        catalog_studio_uc = catalog_studio_uc or CatalogStudioUseCase(
            studio_repo=studio_repo,
            worm_notary=worm_notary_port,
            copilot=steward_copilot_port,
            advisory_port=steward_copilot_port,  # type: ignore[arg-type]
            normative_pack_port=normative_pack_port,
            epoch_release_use_case=epoch_release_uc,
            retrieval_port=retrieval_port,
        )
        retail_meters_adapter = (
            _pick_injected(ports, "retail_meters_port") or HttpAzureRetailMetersAdapter()
        )
        cost_actuals_adapter = (
            _pick_injected(ports, "cost_actuals_port") or AzureCostManagementActualsAdapter()
        )
        tenant_governance_uc = tenant_governance_uc or TenantGovernanceAndFinOpsUseCase(
            governance_repo=governance_repo,
            bundle_archive=bundle_archive_port,
            crucible_runner=crucible_runner,
            job_wakeup=job_wakeup_port,
            worm_notary=worm_notary_port,
            retrieval_port=retrieval_port,
            retail_meters_port=retail_meters_adapter,
            cost_actuals_port=cost_actuals_adapter,
            pack_loader=normative_pack_port,
            autonomy_repo=_pick_injected(ports, "autonomy_repo"),
            brake_repo=supply_compilation_brake_repo,
            proposal_repo=supply_governance_proposal_repo,
            epoch_release_uc=epoch_release_uc,
            catalog_studio_uc=catalog_studio_uc,
            safety_standards_uc=safety_standards_uc,
            rule_graph_port=rule_graph_port,
            cross_slice_join_port=cross_slice_join_lifecycle_port,
            normative_pack_release_repo=normative_pack_release_repo,
            normative_pack_release_compiler=normative_pack_release_compiler_port,
            is_cloud_runtime=is_cloud,
            environment_issuer_id=bundle_archive_port.expected_environment_issuer_id,
        )
        gateway_gt_port = _pick_injected(
            ports, "ground_truth_port"
        ) or await _load_dev55_only_ground_truth_port_async(
            blob_vault_port,
            is_cloud=is_cloud,
        )
        precedent_canary_uc = precedent_canary_uc or PrecedentAndCanaryUseCase(
            normative_pack_port=normative_pack_port,
            canary_repo=precedent_repo,
            compiler_repo=catalog_compiler_repo_port,
            blob_vault=blob_vault_port,
            worm_notary=worm_notary_port,
            epoch_release_use_case=epoch_release_uc,
            safety_use_case=safety_standards_uc,
            ground_truth_port=gateway_gt_port,
            job_wakeup=job_wakeup_port,
            allow_in_process_airlocked_worker=not is_cloud,
            is_cloud_runtime=is_cloud,
        )
        guild_compilation_uc = guild_compilation_uc or GuildCompilationUseCase(
            guild_repo=guild_repo,
            model_router=model_router_port,
            blob_vault=blob_vault_port,
            worm_notary=worm_notary_port,
            compiler_repo=catalog_compiler_repo_port,
            guild_extractor=slice_extractor_port,
            normative_pack_port=normative_pack_port,
            vision_specialist=None if guild_specialists_adapter is None else guild_specialists_adapter.vision,
            grammar_synthesizer=None if guild_specialists_adapter is None else guild_specialists_adapter.grammar,
            symbolic_compiler=None if guild_specialists_adapter is None else guild_specialists_adapter.compiler,
            safety_critic=None if guild_specialists_adapter is None else guild_specialists_adapter.critic,
            job_wakeup=job_wakeup_port,
        )
        if corpus_triage_uc is None and corpus_triage_repo_port is not None:
            triage_agent_for_uc = _pick_injected(
                ports, "triage_agent_port", "supply_triage_agent_port"
            )
            if triage_agent_for_uc is None:
                if supply_foundry_ep or not is_cloud:
                    triage_agent_for_uc = build_runtime_triage_agent(app_env=app_env)
                else:
                    from src.adapters.driven.catalog_ingestion.structural_triage_adapter import (
                        StructuralDigestAndAnchorCorpusTriageAdapter,
                    )

                    triage_agent_for_uc = StructuralDigestAndAnchorCorpusTriageAdapter()
            corpus_triage_uc = CorpusTriageUseCase(
                triage_repo=corpus_triage_repo_port,
                triage_agent=triage_agent_for_uc,
                barrier_repo=cohort_barrier_repo_port,
                job_wakeup=job_wakeup_port,
                advisory_port=steward_copilot_port,
            )
        if discovery_adapters is None:
            discovery_adapters = {
                ExternalConnectorKind.AZURE_BLOB_DROP_ZONE_PREFIX: AzureBlobDropZoneDiscoveryAdapter(
                    blob_service_client=blob_client,
                ),
                ExternalConnectorKind.SHAREPOINT_GRAPH_SITE_DRIVE: SharePointGraphDeltaDiscoveryAdapter(
                    token_provider=graph_token_provider,
                ),
            }

        from src.adapters.driven.commercial_pricing.deferred_commercial_scope_adapter import (
            DeferredCommercialScopeAdapter,
        )
        from src.adapters.driven.document_intake.chiral_spreadsheet_parser import (
            OpenpyxlAndGridChiralRedactorAdapter,
        )
        from src.adapters.driven.document_intake.document_intake_airlock import (
            TwoStageDocumentIntakeAirlockAdapter,
        )
        from src.adapters.driven.observability.pg_demand_finops_and_control_room_repository import (
            PostgresDemandFinOpsAndControlRoomRepository,
        )
        from src.adapters.driven.proposal_renderer.buyer_rfi_pack_exporter import (
            RfiClarificationPackExporter,
        )
        from src.adapters.driven.security.pg_worm_notary_adapter import (
            PostgresDemandWormReplayRepository,
            PostgresReadAuditEventAdapter,
        )
        from src.adapters.driven.state_store.pg_proposal_issuance_repository import (
            PgProposalIssuanceRepository,
        )
        from src.adapters.driven.state_store.postgres_demand_calibration_repository import (
            PostgresDemandCalibrationRepository,
        )
        from src.adapters.driven.state_store.postgres_demand_job_queue_adapter import (
            PostgresDemandJobQueueAdapter,
        )
        from src.adapters.driven.state_store.postgres_demand_uat_airlock_repository import (
            PostgresDemandUatAirlockRepository,
        )
        from src.adapters.driven.state_store.postgres_demand_uat_safety_overlay_repository import (
            PostgresDemandUatSafetyOverlayRepository,
        )
        from src.adapters.driven.state_store.postgres_installed_base_history_adapter import (
            PostgresInstalledBaseHistoryAdapter,
        )
        from src.adapters.driven.state_store.postgres_quote_case_repository import (
            PostgresQuoteCaseRepositoryAdapter,
        )
        from src.adapters.driven.state_store.postgres_sanitized_state_handle_adapter import (
            PostgresSanitizedStateHandleAdapter,
        )
        from src.adapters.driven.state_store.postgres_technical_sourcing_adapter import (
            PostgresTechnicalSourcingAdapter,
        )
        from src.core.use_cases.quotation.admit_buyer_packet_use_case import (
            AdmitBuyerPacketUseCase,
        )
        from src.core.use_cases.quotation.demand_governance_use_case import (
            DemandGovernanceUseCase,
        )
        from src.core.use_cases.quotation.execute_copilot_turn_use_case import (
            ExecuteCopilotTurnUseCase,
            QuotationCopilotUseCase,
        )
        from src.core.use_cases.quotation.fork_quote_revision_use_case import (
            ForkQuoteRevisionUseCase,
        )
        from src.core.use_cases.quotation.issue_frozen_quote_use_case import (
            IssueFrozenQuoteUseCase,
        )
        from src.core.use_cases.quotation.resolve_engineer_assist_use_case import (
            ResolveEngineerAssistUseCase,
        )
        from src.core.use_cases.quotation.verify_offline_replay_use_case import (
            VerifyOfflineReplayUseCase,
        )

        demand_blob_vault_port = demand_blob_vault_port or blob_vault_port
        if demand_blob_vault_port is not None and not isinstance(
            demand_blob_vault_port, TracedCatalogBlobVaultProxy
        ):
            demand_blob_vault_port = TracedCatalogBlobVaultProxy(
                demand_blob_vault_port,
                service_name="platform-workbench-api",
            )
        read_audit_port = read_audit_port or PostgresReadAuditEventAdapter(eff_pool)
        demand_worm_replay_repo = demand_worm_replay_repo or PostgresDemandWormReplayRepository(
            eff_pool
        )
        demand_quote_case_repo = demand_quote_case_repo or PostgresQuoteCaseRepositoryAdapter(
            eff_pool, demand_blob_vault_port
        )
        demand_job_queue_port = demand_job_queue_port or PostgresDemandJobQueueAdapter(eff_pool)
        proposal_issuance_repo = proposal_issuance_repo or PgProposalIssuanceRepository(
            eff_pool,
            blob_vault=demand_blob_vault_port,
        )
        demand_finops_control_room_repo = (
            demand_finops_control_room_repo
            or PostgresDemandFinOpsAndControlRoomRepository(
                eff_pool, worm_notary=worm_notary_port
            )
        )
        demand_finops_governor_port = (
            demand_finops_governor_port or demand_finops_control_room_repo
        )
        demand_calibration_repo = demand_calibration_repo or PostgresDemandCalibrationRepository(
            eff_pool
        )
        demand_uat_airlock_repo = demand_uat_airlock_repo or PostgresDemandUatAirlockRepository(
            eff_pool,
            calibration_repo=demand_calibration_repo,
        )
        demand_uat_overlay_repo = (
            demand_uat_overlay_repo or PostgresDemandUatSafetyOverlayRepository(eff_pool)
        )
        sanitized_state_handle_port = (
            sanitized_state_handle_port
            or PostgresSanitizedStateHandleAdapter(eff_pool, demand_blob_vault_port)
        )
        vendor_sourcing_port = vendor_sourcing_port or PostgresTechnicalSourcingAdapter(eff_pool)
        installed_base_history_port = (
            installed_base_history_port or PostgresInstalledBaseHistoryAdapter(eff_pool)
        )
        commercial_valuation_port = commercial_valuation_port or DeferredCommercialScopeAdapter()
        demand_vision_port = demand_vision_port or build_runtime_demand_vision_adapter(
            model_router=model_router_port,
            app_env=app_env,
        )
        demand_slot_lifter_port = demand_slot_lifter_port or build_runtime_demand_slot_lifter(
            model_router=model_router_port,
            app_env=app_env,
        )
        blind_spot_critic_port = blind_spot_critic_port or build_runtime_blind_spot_critic(
            model_router=model_router_port,
            app_env=app_env,
        )

        from src.adapters.driven.state_store.postgres_demand_intake_and_projection_adapter import (
            PostgresDemandIntakeAndProjectionAdapter,
        )

        demand_intake_proj = _pick_injected(
            ports, "demand_intake_projection_port"
        ) or PostgresDemandIntakeAndProjectionAdapter(
            eff_pool,
            blob_vault=demand_blob_vault_port,
            worm_notary=worm_notary_port,
        )

        if quotation_copilot_port is None:
            from src.adapters.driven.cartridge_store.postgres_tenant_cartridge_registry_adapter import (
                PostgresTenantCartridgeRegistryAdapter,
            )
            from src.adapters.driven.catalog_ingestion.sandbox_runner import (
                SandboxedSubprocessParserAdapter,
            )
            from src.adapters.driven.demand_vision.foundry_demand_vision_adapter import (
                HardwarePhotoAndCadVisionWorker,
            )
            from src.adapters.driven.document_intake.azure_doc_intelligence_demand_layout_adapter import (
                AzureDocIntelligenceDemandLayoutAdapter,
            )
            from src.adapters.driven.document_intake.document_intake_airlock import (
                build_airlock_policy_config_from_mapping,
            )
            from src.adapters.driven.state_store.postgres_deontic_compliance_repository import (
                PostgresDeonticComplianceRepositoryAdapter,
            )
            from src.adapters.driven.catalog_ingestion.optical_policy_loader import (
                get_neutral_stratum_alpha_optical_policy,
            )
            from src.core.use_cases.quotation.deontic_compliance_mediator import (
                DeonticComplianceMediator,
            )
            from src.core.use_cases.quotation.intake_dossier_coordinator import (
                IntakeDossierCoordinator,
            )

            chiral_redactor = OpenpyxlAndGridChiralRedactorAdapter(
                blob_vault=demand_blob_vault_port,
                quarantine_container="demand-rfq-quarantine",
            )
            demand_airlock = TwoStageDocumentIntakeAirlockAdapter(
                blob_vault=demand_blob_vault_port,
                chiral_redactor=chiral_redactor,
                quarantine_container="demand-rfq-quarantine",
            )
            deontic_compliance_repo = PostgresDeonticComplianceRepositoryAdapter(eff_pool)
            cartridge_registry_port = (
                cartridge_registry_port
                or PostgresTenantCartridgeRegistryAdapter(eff_pool)
            )
            cartridge_airlock_map: Mapping[str, Any] | None = None
            try:
                rt_policies = cartridge_registry_port.get_runtime_policies()
                if isinstance(rt_policies, Mapping) and isinstance(
                    rt_policies.get("airlock_policy"), Mapping
                ):
                    cartridge_airlock_map = rt_policies["airlock_policy"]
            except Exception:
                cartridge_airlock_map = None
            default_airlock_policy = build_airlock_policy_config_from_mapping(cartridge_airlock_map)
            default_optical_policy = get_neutral_stratum_alpha_optical_policy()
            demand_coord_extractor = _pick_injected(
                ports, "coordinate_extractor_port", "coord_extractor"
            ) or build_runtime_coordinate_extractor(app_env=app_env)
            demand_sandbox_parser = _pick_injected(
                ports, "sandbox_parser_port"
            ) or SandboxedSubprocessParserAdapter()
            demand_layout_adapter = AzureDocIntelligenceDemandLayoutAdapter(
                blob_vault=demand_blob_vault_port,
                sandbox_parser=demand_sandbox_parser,
                coord_extractor=demand_coord_extractor,
                optical_policy=default_optical_policy,
            )
            vision_cad_worker = (
                HardwarePhotoAndCadVisionWorker(
                    blob_vault=demand_blob_vault_port,
                    vision_port=demand_vision_port,
                )
                if demand_vision_port is not None
                else None
            )
            intake_coordinator = IntakeDossierCoordinator(
                document_worker_port=demand_layout_adapter,
                vision_cad_worker_port=vision_cad_worker,
                intake_commit_port=demand_quote_case_repo,
                packet_extraction_port=demand_layout_adapter,
                vision_inspection_port=demand_vision_port,
                catalog_retrieval_port=retrieval_port,
                cartridge_registry_port=cartridge_registry_port,
            )
            compliance_mediator = DeonticComplianceMediator(
                policy_repository=deontic_compliance_repo,
                persistence_port=deontic_compliance_repo,
                precedence_repository=deontic_compliance_repo,
                demand_lifter_port=demand_slot_lifter_port,
            )
            admit_uc = AdmitBuyerPacketUseCase(
                case_repository=demand_quote_case_repo,
                read_audit_port=read_audit_port,
                blob_vault_port=demand_blob_vault_port,
                airlock_port=demand_airlock,
                chiral_redaction_port=chiral_redactor,
                job_queue_port=demand_job_queue_port,
                job_wakeup_port=job_wakeup_port,
                sandbox_draft_lookup_port=demand_quote_case_repo,
                epoch_pin_provider=demand_intake_proj,
                cartridge_registry=cartridge_registry_port,
                intake_read_port=demand_intake_proj,
                artifact_staging_port=demand_intake_proj,
                default_airlock_policy=default_airlock_policy,
                default_optical_policy=default_optical_policy,
            )
            turn_uc = ExecuteCopilotTurnUseCase(
                case_repository=demand_quote_case_repo,
                worm_notary=worm_notary_port,
                intake_coordinator=intake_coordinator,
                compliance_mediator=compliance_mediator,
                cartridge_registry=cartridge_registry_port,
                finops_governor=demand_finops_governor_port,
                state_handle_port=sanitized_state_handle_port,
                vendor_sourcing_port=vendor_sourcing_port,
                commercial_valuation_port=commercial_valuation_port,
                safety_critic_port=blind_spot_critic_port,
                proposal_issuance_repo=proposal_issuance_repo,
                job_queue=demand_job_queue_port,
                read_audit_port=read_audit_port,
                blob_vault=demand_blob_vault_port,
                read_projection_port=demand_intake_proj,
                triage_closure_port=demand_intake_proj,
            )
            assist_uc = ResolveEngineerAssistUseCase(
                case_repository=demand_quote_case_repo,
                worm_notary=worm_notary_port,
                cartridge_registry=cartridge_registry_port,
                job_queue=demand_job_queue_port,
                job_wakeup=job_wakeup_port,
                rfi_renderer=RfiClarificationPackExporter(),
                blob_vault=demand_blob_vault_port,
            )
            fork_uc = ForkQuoteRevisionUseCase(
                case_repository=demand_quote_case_repo,
                worm_notary=worm_notary_port,
                epoch_fence_port=demand_intake_proj,
                safety_delta_port=supply_epoch_safety_delta_port,
                supersede_jobs_fn=(
                    demand_job_queue_port.supersede_in_flight_jobs_async
                    if isinstance(demand_job_queue_port, PostgresDemandJobQueueAdapter)
                    else None
                ),
            )
            issue_uc = IssueFrozenQuoteUseCase(
                case_repository=demand_quote_case_repo,
                worm_notary=worm_notary_port,
                calibration_repository=demand_calibration_repo,
                release_context_port=demand_intake_proj,
                triage_closure_port=demand_intake_proj,
                blob_vault=demand_blob_vault_port,
                read_audit_port=read_audit_port,
                job_wakeup_port=job_wakeup_port,
                compress_envelope_fn=_compress_zstd_bytes,
                kernel_git_sha=_resolve_kernel_git_sha(),
            )
            replay_uc = VerifyOfflineReplayUseCase(
                replay_repository=demand_worm_replay_repo,
                blob_vault=demand_blob_vault_port,
                calibration_repository=demand_calibration_repo,
                read_audit_port=read_audit_port,
                ed25519_verify_fn=ed25519_verify_raw_hex,
                deterministic_replay_check_fn=verify_deterministic_lifted_envelope_replay,
                decompress_envelope_fn=_decompress_zstd_bytes,
            )
            quotation_copilot_port = QuotationCopilotUseCase(
                admit_use_case=admit_uc,
                turn_executor=turn_uc,
                assist_use_case=assist_uc,
                fork_use_case=fork_uc,
                issuance_use_case=issue_uc,
                replay_use_case=replay_uc,
                triage_closure_port=demand_intake_proj,
                sync_daemon_port=platform_sync_daemon_port,
                ops_routing_budget_port=platform_ops_routing_and_budget_port,
                proposal_issuance_repo=proposal_issuance_repo,
                worm_notary_port=worm_notary_port,
                blob_vault_port=demand_blob_vault_port,
                chiral_redaction_port=chiral_redactor,
                airlock_port=demand_airlock,
                read_audit_port=read_audit_port,
                job_queue_port=demand_job_queue_port,
                default_airlock_policy=default_airlock_policy,
            )
        demand_progress_replay_port = demand_progress_replay_port or quotation_copilot_port

        uat_dispatch_port = _pick_injected(ports, "uat_dispatch") or (
            _DirectWakeupToAirlockedUatDispatchBridge(job_wakeup_port)
            if job_wakeup_port is not None
            else None
        )
        if demand_governance_port is None:
            demand_governance_port = DemandGovernanceUseCase(
                control_room_repo=demand_finops_control_room_repo,
                worm_notary=worm_notary_port,
                uat_airlock_repo=demand_uat_airlock_repo,
                uat_dispatch=uat_dispatch_port,
                overlay_repo=demand_uat_overlay_repo,
                dev55_proposal_repo=demand_uat_overlay_repo,
                calibration_repo=demand_calibration_repo,
                calibration_samples_port=demand_calibration_repo,
                uat_read_extension_port=demand_uat_airlock_repo,
                queue_telemetry_repo=demand_finops_control_room_repo,
                triage_closure_repo=demand_intake_proj,
                supply_proposal_repo=supply_governance_proposal_repo,
                supply_brake_repo=supply_compilation_brake_repo,
                blob_vault=demand_blob_vault_port,
                read_audit_port=read_audit_port,
            )
        demand_uat_calibration_port = demand_uat_calibration_port or demand_governance_port

    if finops_port is not None and not isinstance(finops_port, TracedFinOpsTelemetryProxy):
        finops_port = TracedFinOpsTelemetryProxy(
            finops_port,
            service_name="platform-workbench-api",
        )
    if worm_notary_port is not None and not isinstance(
        worm_notary_port, TracedGovernanceWormNotaryProxy
    ):
        worm_notary_port = TracedGovernanceWormNotaryProxy(
            worm_notary_port,
            service_name="platform-workbench-api",
        )

    triage_agent_port = _pick_injected(
        ports,
        "triage_agent_port",
        "corpus_triage_agent_port",
        "supply_triage_agent_port",
    )
    if triage_agent_port is None:
        gw_supply_ep = (
            os.getenv("AZURE_FOUNDRY_SUPPLY_ENDPOINT", "").strip()
            or os.getenv("AZURE_FOUNDRY_TRIAGE_ENDPOINT", "").strip()
        )
        if gw_supply_ep or not is_cloud:
            triage_agent_port = build_runtime_triage_agent(app_env=app_env)
        else:
            from src.adapters.driven.catalog_ingestion.structural_triage_adapter import (
                StructuralDigestAndAnchorCorpusTriageAdapter,
            )

            triage_agent_port = StructuralDigestAndAnchorCorpusTriageAdapter()

    sandbox_parser_port = _pick_injected(ports, "sandbox_parser_port")
    if sandbox_parser_port is None:
        from src.adapters.driven.catalog_ingestion.sandbox_runner import (
            SandboxedSubprocessParserAdapter,
        )

        sandbox_parser_port = SandboxedSubprocessParserAdapter()

    coord_extractor_port = _pick_injected(ports, "coord_extractor_port")
    if coord_extractor_port is None and (
        not is_cloud or not ports or os.getenv("AZURE_DOC_INTELLIGENCE_ENDPOINT", "").strip()
    ):
        coord_extractor_port = build_runtime_coordinate_extractor(app_env=app_env)

    from src.core.use_cases.catalog_stewardship.ingestion_and_session_use_cases import (
        CatalogCompilerUseCase,
        CohortDiscoveryUseCase,
        ProposalTemplateUseCase,
        SourceUploadUseCase,
        TokenRevocationUseCase,
    )

    if sheet_filler_port is None:
        from src.adapters.driven.proposal_renderer.buyer_turnaround_sheet_filler import (
            BuyerTurnaroundSheetFiller,
        )

        sheet_filler_port = BuyerTurnaroundSheetFiller()

    if (
        catalog_compiler_uc is None
        and catalog_compiler_repo_port is not None
        and slice_extractor_port is not None
    ):
        catalog_compiler_uc = CatalogCompilerUseCase(
            compiler_repo=catalog_compiler_repo_port,
            extractor_port=slice_extractor_port,
        )
    if (
        source_upload_uc is None
        and catalog_ingestion_port is not None
        and blob_vault_port is not None
        and optical_extraction_port is not None
    ):
        source_upload_uc = SourceUploadUseCase(
            ingestion_repo=catalog_ingestion_port,
            quarantine_vault=blob_vault_port,
            optical_repo=optical_extraction_port,
        )
    if (
        cohort_discovery_uc is None
        and cohort_barrier_repo_port is not None
        and source_discovery_repo_port is not None
    ):
        cohort_discovery_uc = CohortDiscoveryUseCase(
            barrier_repo=cohort_barrier_repo_port,
            discovery_repo=source_discovery_repo_port,
            connectors_by_kind=discovery_adapters,
        )
    if (
        proposal_template_uc is None
        and proposal_template_repo_port is not None
        and template_sanitizer_port is not None
    ):
        proposal_template_uc = ProposalTemplateUseCase(
            template_repo=proposal_template_repo_port,
            sanitizer=template_sanitizer_port,
            sheet_filler=sheet_filler_port,
        )
    if token_revocation_uc is None and token_revocation_port is not None:
        token_revocation_uc = TokenRevocationUseCase(
            revocation_repo=token_revocation_port,
        )

    if supply_wal_fence_port is None and eff_pool is not None:
        from src.adapters.driven.db.pg_pool import PostgresSupplyWalFenceAdapter

        supply_wal_fence_port = PostgresSupplyWalFenceAdapter(eff_pool)

    from src.adapters.driving.web_api.supply_driving_adapters import (
        CatalogCompilerExplorerDrivingAdapter,
        CatalogIngestionDrivingAdapter,
        CohortDiscoveryDrivingAdapter,
        ProposalTemplateStudioDrivingAdapter,
    )

    if (
        catalog_compiler_explorer_driving_port is None
        and catalog_compiler_repo_port is not None
        and slice_extractor_port is not None
    ):
        catalog_compiler_explorer_driving_port = CatalogCompilerExplorerDrivingAdapter(
            compiler_repo=catalog_compiler_repo_port,
            extractor_port=slice_extractor_port,
            wal_fence_port=supply_wal_fence_port,
        )
    if (
        catalog_ingestion_driving_port is None
        and catalog_ingestion_port is not None
        and optical_extraction_port is not None
        and blob_vault_port is not None
    ):
        catalog_ingestion_driving_port = CatalogIngestionDrivingAdapter(
            ingestion_repo=catalog_ingestion_port,
            optical_repo=optical_extraction_port,
            blob_vault=blob_vault_port,
            sandbox_parser_port=sandbox_parser_port,
            coord_extractor_port=coord_extractor_port,
            finops_port=finops_port,
            template_sanitizer_port=template_sanitizer_port,
            optical_normalizer_hooks_fn=get_optical_normalizer_hooks,
            wal_fence_port=supply_wal_fence_port,
            has_database_runtime=bool(eff_pool),
        )
    if (
        cohort_discovery_driving_port is None
        and cohort_barrier_repo_port is not None
        and source_discovery_repo_port is not None
    ):
        cohort_discovery_driving_port = CohortDiscoveryDrivingAdapter(
            barrier_repo=cohort_barrier_repo_port,
            discovery_repo=source_discovery_repo_port,
            ingestion_repo=catalog_ingestion_port,
            blob_vault=blob_vault_port,
            discovery_adapters=discovery_adapters,
            wal_fence_port=supply_wal_fence_port,
        )
    if (
        proposal_template_studio_driving_port is None
        and proposal_template_uc is not None
        and blob_vault_port is not None
    ):
        probe_fn, starter_fn, render_preview_fn, rasterize_png_fn = (
            _resolve_stationery_preview_callables(cartridge_registry_port)
        )
        proposal_template_studio_driving_port = ProposalTemplateStudioDrivingAdapter(
            proposal_template_uc=proposal_template_uc,
            blob_vault=blob_vault_port,
            probe_pdf_renderer_fn=probe_fn,
            get_starter_template_bytes_fn=starter_fn,
            render_stationery_preview_bundle_fn=render_preview_fn,
            rasterize_pdf_page_png_fn=rasterize_png_fn,
            preview_container="supply-extraction-cache",
            wal_fence_port=supply_wal_fence_port,
            preview_store=proposal_template_repo_port,
        )

    otel_provider = configure_otel_tracer_provider(service_name="workbench-gateway")

    configure_token_revocation_repository(token_revocation_port)
    configure_principal_audit_mirror_sync(sync_principal_audit_mirror)

    known_keys = {
        "pg_pool",
        "blob_client",
        "quarantine_container_client",
        "auth_mode",
        "ephemeral_oidc_issuer",
        "ephemeral_personas",
        "jwks_verifier",
        "token_revocation_port",
        "tenant_advisory_lock_port",
        "quote_state_repo_port",
        "state_repo_port",
        "verified_turn_commit_port",
        "worm_notary_port",
        "blob_vault_port",
        "finops_port",
        "fenced_queue_port",
        "catalog_ingestion_port",
        "supply_intake_port",
        "optical_extraction_port",
        "supply_optical_port",
        "corpus_triage_repo_port",
        "supply_triage_repo_port",
        "cohort_barrier_repo_port",
        "supply_barrier_repo_port",
        "source_discovery_repo_port",
        "supply_discovery_repo_port",
        "proposal_template_repo_port",
        "supply_template_repo_port",
        "template_sanitizer_port",
        "supply_template_sanitizer_port",
        "catalog_compiler_repo_port",
        "supply_compiler_repo_port",
        "slice_extractor_port",
        "supply_slice_extractor_port",
        "rule_graph_port",
        "cpq_rule_graph_port",
        "normative_pack_port",
        "triage_agent_port",
        "supply_triage_agent_port",
        "sandbox_parser_port",
        "coord_extractor_port",
        "discovery_adapters",
        "supply_discovery_adapters",
        "safety_standards_use_case",
        "supply_safety_service",
        "epoch_release_use_case",
        "supply_epoch_release_service",
        "precedent_and_canary_use_case",
        "supply_precedent_and_canary_service",
        "guild_compilation_use_case",
        "supply_guild_service",
        "catalog_studio_use_case",
        "tenant_governance_use_case",
        "corpus_triage_use_case",
        "catalog_compiler_use_case",
        "source_upload_use_case",
        "cohort_discovery_use_case",
        "proposal_template_use_case",
        "token_revocation_use_case",
        "sheet_filler_port",
        "model_router_port",
        "embedding_provider_port",
        "embedding_provider",
        "guild_specialists_adapter",
        "steward_copilot_port",
        "cartridge_assembly_use_case",
        "catalog_ingestion_driving_port",
        "cohort_discovery_driving_port",
        "proposal_template_studio_driving_port",
        "catalog_compiler_explorer_driving_port",
        "cross_slice_join_lifecycle_port",
        "supply_wal_fence_port",
        "bundle_archive_port",
        "cartridge_registry_port",
        "cartridge_registry",
        "catalog_retrieval_port",
        "job_wakeup_port",
        "crucible_runner_port",
        "demand_blob_vault_port",
        "read_audit_port",
        "demand_quote_case_repo",
        "demand_job_queue_port",
        "proposal_issuance_repo",
        "demand_finops_control_room_repo",
        "demand_control_room_repo",
        "demand_finops_governor_port",
        "demand_uat_airlock_repo",
        "demand_uat_overlay_repo",
        "demand_calibration_repo",
        "demand_worm_replay_repo",
        "sanitized_state_handle_port",
        "vendor_sourcing_port",
        "installed_base_history_port",
        "commercial_valuation_port",
        "demand_vision_port",
        "demand_slot_lifter_port",
        "blind_spot_critic_port",
        "quotation_copilot_port",
        "demand_progress_replay_port",
        "demand_governance_port",
        "demand_uat_calibration_port",
        "workflow_trace_recorder_port",
        "platform_sync_daemon_port",
        "platform_ops_routing_and_budget_port",
        "supply_compilation_brake_repo",
        "supply_governance_proposal_repo",
        "supply_epoch_safety_delta_port",
        "supply_diagnostics_finding_bridge_port",
        "normative_pack_release_repo",
        "normative_pack_release_compiler_port",
        "corporate_directory_discovery_port",
        "directory_discovery_port",
        "user_access_governance_repo",
        "tenant_user_access_governance_repo",
        "demand_safety_cockpit_port",
        "ed25519_verify_fn",
        "retail_meters_port",
        "cost_actuals_port",
        "autonomy_repo",
        "ground_truth_port",
        "uat_dispatch",
        "demand_intake_projection_port",
        "tenant_pack_pin_resolver",
    }
    extra_bindings = {k: v for k, v in ports.items() if k not in known_keys}

    return ApplicationContainer(
        settings=settings,
        auth_mode=verified_auth_mode,
        pg_pool=eff_pool,
        owns_pg_pool=owns_pg_pool,
        blob_client=blob_client,
        owns_blob_client=owns_blob_client,
        quarantine_container_client=quarantine_cc,
        owns_quarantine_cc=owns_quarantine_cc,
        azure_credential=azure_cred,
        is_azurite_conn_str=is_azurite_conn_str,
        forbidden_cloud_azurite=forbidden_cloud_azurite,
        otel_provider=otel_provider,
        jwks_verifier=jwks_verifier,
        ephemeral_oidc_issuer=ephemeral_issuer,
        ephemeral_personas=tuple(ports.get("ephemeral_personas") or ()),
        token_revocation_port=token_revocation_port,
        tenant_advisory_lock_port=tenant_advisory_lock_port,
        quote_state_repo_port=quote_state_repo_port,
        verified_turn_commit_port=verified_turn_commit_port,
        worm_notary_port=worm_notary_port,
        blob_vault_port=blob_vault_port,
        demand_blob_vault_port=demand_blob_vault_port,
        read_audit_port=read_audit_port,
        finops_port=finops_port,
        fenced_queue_port=fenced_queue_port,
        catalog_ingestion_port=catalog_ingestion_port,
        optical_extraction_port=optical_extraction_port,
        corpus_triage_repo_port=corpus_triage_repo_port,
        cohort_barrier_repo_port=cohort_barrier_repo_port,
        source_discovery_repo_port=source_discovery_repo_port,
        proposal_template_repo_port=proposal_template_repo_port,
        template_sanitizer_port=template_sanitizer_port,
        catalog_compiler_repo_port=catalog_compiler_repo_port,
        slice_extractor_port=slice_extractor_port,
        rule_graph_port=rule_graph_port,
        normative_pack_port=normative_pack_port,
        triage_agent_port=triage_agent_port,
        sandbox_parser_port=sandbox_parser_port,
        coord_extractor_port=coord_extractor_port,
        discovery_adapters=dict(discovery_adapters or {}),
        cartridge_registry_port=cartridge_registry_port,
        bundle_archive_port=bundle_archive_port,
        catalog_retrieval_port=catalog_retrieval_port,
        job_wakeup_port=job_wakeup_port,
        crucible_runner_port=crucible_runner_port,
        model_router_port=model_router_port,
        embedding_provider_port=embedding_provider_port,
        guild_specialists_adapter=guild_specialists_adapter,
        steward_copilot_port=steward_copilot_port,
        sheet_filler_port=sheet_filler_port,
        confidence_calibrator=_pick_injected(ports, "confidence_calibrator"),
        demand_quote_case_repo=demand_quote_case_repo,
        demand_job_queue_port=demand_job_queue_port,
        proposal_issuance_repo=proposal_issuance_repo,
        demand_finops_control_room_repo=demand_finops_control_room_repo,
        demand_finops_governor_port=demand_finops_governor_port,
        demand_uat_airlock_repo=demand_uat_airlock_repo,
        demand_uat_overlay_repo=demand_uat_overlay_repo,
        demand_calibration_repo=demand_calibration_repo,
        demand_worm_replay_repo=demand_worm_replay_repo,
        sanitized_state_handle_port=sanitized_state_handle_port,
        vendor_sourcing_port=vendor_sourcing_port,
        installed_base_history_port=installed_base_history_port,
        commercial_valuation_port=commercial_valuation_port,
        demand_vision_port=demand_vision_port,
        demand_slot_lifter_port=demand_slot_lifter_port,
        blind_spot_critic_port=blind_spot_critic_port,
        turn_mediator=_pick_injected(ports, "turn_mediator"),
        demand_rfq_use_case=_pick_injected(ports, "demand_rfq_use_case"),
        quotation_workbench_use_case=workbench_use_case_override
        or _pick_injected(ports, "quotation_workbench_use_case", "workbench_service"),
        quotation_copilot_port=quotation_copilot_port,
        demand_progress_replay_port=demand_progress_replay_port,
        demand_governance_port=demand_governance_port,
        demand_uat_calibration_port=demand_uat_calibration_port,
        catalog_compiler_use_case=catalog_compiler_uc,
        source_upload_use_case=source_upload_uc,
        cohort_discovery_use_case=cohort_discovery_uc,
        proposal_template_use_case=proposal_template_uc,
        token_revocation_use_case=token_revocation_uc,
        safety_standards_use_case=safety_standards_uc,
        epoch_release_use_case=epoch_release_uc,
        precedent_and_canary_use_case=precedent_canary_uc,
        guild_compilation_use_case=guild_compilation_uc,
        catalog_studio_use_case=catalog_studio_uc,
        tenant_governance_use_case=tenant_governance_uc,
        corpus_triage_use_case=corpus_triage_uc,
        cartridge_assembly_use_case=cartridge_assembly_uc,
        catalog_ingestion_driving_port=catalog_ingestion_driving_port,
        cohort_discovery_driving_port=cohort_discovery_driving_port,
        proposal_template_studio_driving_port=proposal_template_studio_driving_port,
        catalog_compiler_explorer_driving_port=catalog_compiler_explorer_driving_port,
        cross_slice_join_lifecycle_port=cross_slice_join_lifecycle_port,
        supply_wal_fence_port=supply_wal_fence_port,
        workflow_trace_recorder_port=workflow_trace_recorder_port,
        platform_sync_daemon_port=platform_sync_daemon_port,
        platform_ops_routing_and_budget_port=platform_ops_routing_and_budget_port,
        supply_compilation_brake_repo=supply_compilation_brake_repo,
        supply_governance_proposal_repo=supply_governance_proposal_repo,
        supply_epoch_safety_delta_port=supply_epoch_safety_delta_port,
        supply_diagnostics_finding_bridge_port=supply_diagnostics_finding_bridge_port,
        normative_pack_release_repo=normative_pack_release_repo,
        normative_pack_release_compiler_port=normative_pack_release_compiler_port,
        corporate_directory_discovery_port=corporate_directory_discovery_port,
        user_access_governance_repo=user_access_governance_repo,
        demand_safety_cockpit_port=_pick_injected(ports, "demand_safety_cockpit_port")
        or demand_governance_port,
        ed25519_verify_fn=_pick_injected(ports, "ed25519_verify_fn")
        or ed25519_verify_raw_hex,
        extra_state_bindings=extra_bindings,
    )


def build_application_container_from_ports(
    injected_ports: Mapping[str, Any] | None = None,
    *,
    settings: Any = None,
    workbench_use_case_override: QuotationWorkbenchUseCasePort | None = None,
) -> ApplicationContainer:
    """Synchronous Composition Root container builder for pre-injected ports and non-lifespan ASGI transports."""
    from src.adapters.driven.security.pg_worm_notary_adapter import (
        ed25519_verify_raw_hex,
    )
    from src.adapters.driving.web_api.local_dev_token_issuer import (
        build_local_dev_token_issuer,
    )
    from src.adapters.driving.web_api.auth_entra_oidc import (
        EntraV2JwksVerifier,
        assert_auth_mode_safe_at_boot,
        configure_principal_audit_mirror_sync,
        configure_token_revocation_repository,
    )
    from src.bootstrap.port_trace_interceptor import (
        TracedCatalogBlobVaultProxy,
        TracedFinOpsTelemetryProxy,
        TracedGovernanceWormNotaryProxy,
    )

    ports = dict(injected_ports or {})
    raw_settings_app_env = getattr(settings, "app_env", None)
    app_env = (
        str(raw_settings_app_env) if raw_settings_app_env is not None else os.getenv("APP_ENV", "")
    ).strip()
    raw_auth_mode = str(
        ports.get("auth_mode")
        or getattr(settings, "auth_mode", AuthSchemeKind.ENTRA_OIDC_V2.value)
    )
    verified_auth_mode = assert_auth_mode_safe_at_boot(raw_auth_mode, app_env)

    ephemeral_issuer = _pick_injected(ports, "ephemeral_oidc_issuer")
    if ephemeral_issuer is None:
        ephemeral_issuer = build_local_dev_token_issuer(
            auth_mode=verified_auth_mode, app_env=app_env
        )
        if ephemeral_issuer is not None and not ports.get("ephemeral_personas"):
            ports["ephemeral_personas"] = ephemeral_issuer.public_persona_directory()
    resolved_tenant_resolver = _pick_injected(ports, "tenant_resolver")
    jwks_verifier = _pick_injected(ports, "jwks_verifier") or EntraV2JwksVerifier(
        auth_mode=verified_auth_mode,
        entra_tenant_id=str(getattr(settings, "entra_tenant_id", "")).strip(),
        entra_client_id=str(getattr(settings, "entra_client_id", "")).strip(),
        ephemeral_oidc_issuer=ephemeral_issuer,
        tenant_resolver=resolved_tenant_resolver,
    )
    injected_sync_daemon_port = _pick_injected(ports, "platform_sync_daemon_port")
    if (
        injected_sync_daemon_port is not None
        and isinstance(jwks_verifier, EntraV2JwksVerifier)
        and jwks_verifier.daemon_status_verifier is None
    ):
        jwks_verifier.set_daemon_status_verifier(
            injected_sync_daemon_port.is_daemon_active_ro_async
        )
    injected_user_access_repo = _pick_injected(
        ports,
        "user_access_governance_repo",
        "tenant_user_access_governance_repo",
    )
    if (
        injected_user_access_repo is not None
        and isinstance(jwks_verifier, EntraV2JwksVerifier)
        and jwks_verifier.user_access_governance_repo is None
    ):
        jwks_verifier.set_user_access_governance_repo(injected_user_access_repo)
    injected_directory_port = _pick_injected(
        ports,
        "corporate_directory_discovery_port",
        "directory_discovery_port",
    )
    injected_normative_release_repo = _pick_injected(ports, "normative_pack_release_repo")
    injected_normative_release_compiler = _pick_injected(
        ports, "normative_pack_release_compiler_port"
    )
    if injected_normative_release_compiler is None and injected_normative_release_repo is not None:
        from src.adapters.driven.normative_packs.pg_layered_normative_pack_adapter import (
            DrivenNormativePackReleaseCompilerAdapter,
        )

        injected_normative_release_compiler = DrivenNormativePackReleaseCompilerAdapter()
    token_revocation_port = _pick_injected(ports, "token_revocation_port")
    tenant_advisory_lock_port: TenantAdvisoryLockPort = (
        _pick_injected(ports, "tenant_advisory_lock_port") or _UnconfiguredTenantAdvisoryLock()
    )
    configure_token_revocation_repository(token_revocation_port)
    configure_principal_audit_mirror_sync(sync_principal_audit_mirror)

    template_sanitizer_port = _pick_injected(
        ports,
        "template_sanitizer_port",
        "proposal_template_sanitizer_port",
        "supply_template_sanitizer_port",
    )
    if template_sanitizer_port is None:
        try:
            from src.adapters.driven.proposal_renderer.openxml_template_sanitizer import (
                OpenXmlTemplateSanitizerGate,
            )

            template_sanitizer_port = OpenXmlTemplateSanitizerGate()
        except Exception:
            template_sanitizer_port = None

    from src.core.use_cases.catalog_stewardship.ingestion_and_session_use_cases import (
        CatalogCompilerUseCase,
        CohortDiscoveryUseCase,
        ProposalTemplateUseCase,
        SourceUploadUseCase,
        TokenRevocationUseCase,
    )

    blob_vault_port = _pick_injected(ports, "blob_vault_port")
    if blob_vault_port is not None and not isinstance(
        blob_vault_port, TracedCatalogBlobVaultProxy
    ):
        blob_vault_port = TracedCatalogBlobVaultProxy(
            blob_vault_port,
            service_name="platform-workbench-api",
        )
    catalog_ingestion_port = _pick_injected(
        ports, "catalog_ingestion_port", "supply_intake_port"
    )
    optical_extraction_port = _pick_injected(
        ports, "optical_extraction_port", "supply_optical_port"
    )
    cohort_barrier_repo_port = _pick_injected(
        ports, "cohort_barrier_repo_port", "supply_barrier_repo_port"
    )
    source_discovery_repo_port = _pick_injected(
        ports, "source_discovery_repo_port", "supply_discovery_repo_port"
    )
    proposal_template_repo_port = _pick_injected(
        ports, "proposal_template_repo_port", "supply_template_repo_port"
    )
    catalog_compiler_repo_port = _pick_injected(
        ports, "catalog_compiler_repo_port", "supply_compiler_repo_port"
    )
    slice_extractor_port = _pick_injected(
        ports,
        "slice_extractor_port",
        "catalog_slice_extractor_port",
        "supply_slice_extractor_port",
    )
    discovery_adapters_map = dict(
        _pick_injected(
            ports,
            "discovery_adapters",
            "source_discovery_adapters",
            "supply_discovery_adapters",
        )
        or {}
    )
    sheet_filler_port = _pick_injected(ports, "sheet_filler_port")
    if sheet_filler_port is None:
        from src.adapters.driven.proposal_renderer.buyer_turnaround_sheet_filler import (
            BuyerTurnaroundSheetFiller,
        )

        sheet_filler_port = BuyerTurnaroundSheetFiller()

    catalog_compiler_uc = _pick_injected(ports, "catalog_compiler_use_case")
    if (
        catalog_compiler_uc is None
        and catalog_compiler_repo_port is not None
        and slice_extractor_port is not None
    ):
        catalog_compiler_uc = CatalogCompilerUseCase(
            compiler_repo=catalog_compiler_repo_port,
            extractor_port=slice_extractor_port,
        )
    source_upload_uc = _pick_injected(ports, "source_upload_use_case")
    if (
        source_upload_uc is None
        and catalog_ingestion_port is not None
        and blob_vault_port is not None
        and optical_extraction_port is not None
    ):
        source_upload_uc = SourceUploadUseCase(
            ingestion_repo=catalog_ingestion_port,
            quarantine_vault=blob_vault_port,
            optical_repo=optical_extraction_port,
        )
    cohort_discovery_uc = _pick_injected(ports, "cohort_discovery_use_case")
    if (
        cohort_discovery_uc is None
        and cohort_barrier_repo_port is not None
        and source_discovery_repo_port is not None
    ):
        cohort_discovery_uc = CohortDiscoveryUseCase(
            barrier_repo=cohort_barrier_repo_port,
            discovery_repo=source_discovery_repo_port,
            connectors_by_kind=discovery_adapters_map,
        )
    proposal_template_uc = _pick_injected(ports, "proposal_template_use_case")
    if (
        proposal_template_uc is None
        and proposal_template_repo_port is not None
        and template_sanitizer_port is not None
    ):
        proposal_template_uc = ProposalTemplateUseCase(
            template_repo=proposal_template_repo_port,
            sanitizer=template_sanitizer_port,
            sheet_filler=sheet_filler_port,
        )
    token_revocation_uc = _pick_injected(ports, "token_revocation_use_case")
    if token_revocation_uc is None and token_revocation_port is not None:
        token_revocation_uc = TokenRevocationUseCase(
            revocation_repo=token_revocation_port,
        )

    pg_pool_val = ports.get("pg_pool")
    finops_port = _pick_injected(ports, "finops_port")
    if finops_port is not None and not isinstance(finops_port, TracedFinOpsTelemetryProxy):
        finops_port = TracedFinOpsTelemetryProxy(
            finops_port,
            service_name="platform-workbench-api",
        )
    worm_notary_port = _pick_injected(ports, "worm_notary_port")
    if worm_notary_port is not None and not isinstance(
        worm_notary_port, TracedGovernanceWormNotaryProxy
    ):
        worm_notary_port = TracedGovernanceWormNotaryProxy(
            worm_notary_port,
            service_name="platform-workbench-api",
        )
    sandbox_parser_port = _pick_injected(ports, "sandbox_parser_port")
    coord_extractor_port = _pick_injected(ports, "coord_extractor_port")
    cartridge_registry_port = _pick_injected(
        ports, "cartridge_registry_port", "cartridge_registry"
    )
    supply_wal_fence_port = _pick_injected(ports, "supply_wal_fence_port")
    if supply_wal_fence_port is None and pg_pool_val is not None:
        from src.adapters.driven.db.pg_pool import PostgresSupplyWalFenceAdapter

        supply_wal_fence_port = PostgresSupplyWalFenceAdapter(pg_pool_val)

    from src.adapters.driving.web_api.supply_driving_adapters import (
        CatalogCompilerExplorerDrivingAdapter,
        CatalogIngestionDrivingAdapter,
        CohortDiscoveryDrivingAdapter,
        ProposalTemplateStudioDrivingAdapter,
    )

    catalog_ingestion_driving_port = _pick_injected(ports, "catalog_ingestion_driving_port")
    cohort_discovery_driving_port = _pick_injected(ports, "cohort_discovery_driving_port")
    proposal_template_studio_driving_port = _pick_injected(
        ports, "proposal_template_studio_driving_port"
    )
    catalog_compiler_explorer_driving_port = _pick_injected(
        ports, "catalog_compiler_explorer_driving_port"
    )

    if (
        catalog_compiler_explorer_driving_port is None
        and catalog_compiler_repo_port is not None
        and slice_extractor_port is not None
    ):
        catalog_compiler_explorer_driving_port = CatalogCompilerExplorerDrivingAdapter(
            compiler_repo=catalog_compiler_repo_port,
            extractor_port=slice_extractor_port,
            wal_fence_port=supply_wal_fence_port,
        )
    if (
        catalog_ingestion_driving_port is None
        and catalog_ingestion_port is not None
        and optical_extraction_port is not None
        and blob_vault_port is not None
    ):
        catalog_ingestion_driving_port = CatalogIngestionDrivingAdapter(
            ingestion_repo=catalog_ingestion_port,
            optical_repo=optical_extraction_port,
            blob_vault=blob_vault_port,
            sandbox_parser_port=sandbox_parser_port,
            coord_extractor_port=coord_extractor_port,
            finops_port=finops_port,
            template_sanitizer_port=template_sanitizer_port,
            optical_normalizer_hooks_fn=get_optical_normalizer_hooks,
            wal_fence_port=supply_wal_fence_port,
            has_database_runtime=bool(pg_pool_val),
        )
    if (
        cohort_discovery_driving_port is None
        and cohort_barrier_repo_port is not None
        and source_discovery_repo_port is not None
    ):
        cohort_discovery_driving_port = CohortDiscoveryDrivingAdapter(
            barrier_repo=cohort_barrier_repo_port,
            discovery_repo=source_discovery_repo_port,
            ingestion_repo=catalog_ingestion_port,
            blob_vault=blob_vault_port,
            discovery_adapters=discovery_adapters_map,
            wal_fence_port=supply_wal_fence_port,
        )
    if (
        proposal_template_studio_driving_port is None
        and proposal_template_uc is not None
        and blob_vault_port is not None
    ):
        probe_fn, starter_fn, render_preview_fn, rasterize_png_fn = (
            _resolve_stationery_preview_callables(cartridge_registry_port)
        )
        proposal_template_studio_driving_port = ProposalTemplateStudioDrivingAdapter(
            proposal_template_uc=proposal_template_uc,
            blob_vault=blob_vault_port,
            probe_pdf_renderer_fn=probe_fn,
            get_starter_template_bytes_fn=starter_fn,
            render_stationery_preview_bundle_fn=render_preview_fn,
            rasterize_pdf_page_png_fn=rasterize_png_fn,
            preview_container="supply-extraction-cache",
            wal_fence_port=supply_wal_fence_port,
            preview_store=proposal_template_repo_port,
        )

    known_keys = {
        "container",
        "application_container",
        "pg_pool",
        "blob_client",
        "quarantine_container_client",
        "auth_mode",
        "ephemeral_oidc_issuer",
        "ephemeral_personas",
        "jwks_verifier",
        "token_revocation_port",
        "tenant_advisory_lock_port",
        "quote_state_repo_port",
        "state_repo_port",
        "verified_turn_commit_port",
        "worm_notary_port",
        "blob_vault_port",
        "finops_port",
        "fenced_queue_port",
        "catalog_ingestion_port",
        "supply_intake_port",
        "optical_extraction_port",
        "supply_optical_port",
        "corpus_triage_repo_port",
        "supply_triage_repo_port",
        "cohort_barrier_repo_port",
        "supply_barrier_repo_port",
        "source_discovery_repo_port",
        "supply_discovery_repo_port",
        "proposal_template_repo_port",
        "supply_template_repo_port",
        "template_sanitizer_port",
        "supply_template_sanitizer_port",
        "catalog_compiler_repo_port",
        "supply_compiler_repo_port",
        "slice_extractor_port",
        "catalog_slice_extractor_port",
        "supply_slice_extractor_port",
        "rule_graph_port",
        "cpq_rule_graph_port",
        "normative_pack_port",
        "triage_agent_port",
        "corpus_triage_agent_port",
        "supply_triage_agent_port",
        "sandbox_parser_port",
        "coord_extractor_port",
        "discovery_adapters",
        "source_discovery_adapters",
        "supply_discovery_adapters",
        "safety_standards_use_case",
        "supply_safety_service",
        "epoch_release_use_case",
        "supply_epoch_release_service",
        "precedent_and_canary_use_case",
        "supply_precedent_and_canary_service",
        "guild_compilation_use_case",
        "supply_guild_service",
        "catalog_studio_use_case",
        "tenant_governance_use_case",
        "corpus_triage_use_case",
        "catalog_compiler_use_case",
        "source_upload_use_case",
        "cohort_discovery_use_case",
        "proposal_template_use_case",
        "token_revocation_use_case",
        "sheet_filler_port",
        "model_router_port",
        "embedding_provider_port",
        "embedding_provider",
        "guild_specialists_adapter",
        "steward_copilot_port",
        "cartridge_assembly_use_case",
        "catalog_ingestion_driving_port",
        "cohort_discovery_driving_port",
        "proposal_template_studio_driving_port",
        "catalog_compiler_explorer_driving_port",
        "cross_slice_join_lifecycle_port",
        "supply_wal_fence_port",
        "bundle_archive_port",
        "cartridge_registry_port",
        "cartridge_registry",
        "catalog_retrieval_port",
        "job_wakeup_port",
        "crucible_runner_port",
        "demand_blob_vault_port",
        "read_audit_port",
        "demand_quote_case_repo",
        "demand_job_queue_port",
        "proposal_issuance_repo",
        "demand_finops_control_room_repo",
        "demand_control_room_repo",
        "demand_finops_governor_port",
        "demand_uat_airlock_repo",
        "demand_uat_overlay_repo",
        "demand_calibration_repo",
        "demand_worm_replay_repo",
        "sanitized_state_handle_port",
        "vendor_sourcing_port",
        "installed_base_history_port",
        "commercial_valuation_port",
        "demand_vision_port",
        "demand_slot_lifter_port",
        "blind_spot_critic_port",
        "quotation_copilot_port",
        "demand_progress_replay_port",
        "demand_governance_port",
        "demand_uat_calibration_port",
        "workflow_trace_recorder_port",
        "platform_sync_daemon_port",
        "platform_ops_routing_and_budget_port",
        "supply_compilation_brake_repo",
        "supply_governance_proposal_repo",
        "supply_epoch_safety_delta_port",
        "supply_diagnostics_finding_bridge_port",
        "normative_pack_release_repo",
        "normative_pack_release_compiler_port",
        "corporate_directory_discovery_port",
        "directory_discovery_port",
        "user_access_governance_repo",
        "tenant_user_access_governance_repo",
        "demand_safety_cockpit_port",
        "ed25519_verify_fn",
        "retail_meters_port",
        "cost_actuals_port",
        "autonomy_repo",
        "ground_truth_port",
        "uat_dispatch",
        "demand_intake_projection_port",
        "tenant_pack_pin_resolver",
    }
    extra_bindings = {k: v for k, v in ports.items() if k not in known_keys}
    resolved_demand_blob_vault = (
        _pick_injected(ports, "demand_blob_vault_port") or blob_vault_port
    )
    if resolved_demand_blob_vault is not None and not isinstance(
        resolved_demand_blob_vault, TracedCatalogBlobVaultProxy
    ):
        resolved_demand_blob_vault = TracedCatalogBlobVaultProxy(
            resolved_demand_blob_vault,
            service_name="platform-workbench-api",
        )
    resolved_copilot_port = _pick_injected(ports, "quotation_copilot_port")
    resolved_governance_port = _pick_injected(ports, "demand_governance_port")
    resolved_control_room_repo = _pick_injected(
        ports, "demand_finops_control_room_repo", "demand_control_room_repo"
    )

    return ApplicationContainer(
        settings=settings,
        auth_mode=verified_auth_mode,
        pg_pool=pg_pool_val,
        blob_client=ports.get("blob_client"),
        quarantine_container_client=ports.get("quarantine_container_client"),
        jwks_verifier=jwks_verifier,
        ephemeral_oidc_issuer=ephemeral_issuer,
        ephemeral_personas=tuple(ports.get("ephemeral_personas") or ()),
        token_revocation_port=token_revocation_port,
        tenant_advisory_lock_port=tenant_advisory_lock_port,
        quote_state_repo_port=_pick_injected(ports, "quote_state_repo_port", "state_repo_port"),
        verified_turn_commit_port=_pick_injected(ports, "verified_turn_commit_port"),
        worm_notary_port=worm_notary_port,
        blob_vault_port=blob_vault_port,
        demand_blob_vault_port=resolved_demand_blob_vault,
        read_audit_port=_pick_injected(ports, "read_audit_port"),
        finops_port=finops_port,
        fenced_queue_port=_pick_injected(ports, "fenced_queue_port"),
        catalog_ingestion_port=catalog_ingestion_port,
        optical_extraction_port=optical_extraction_port,
        corpus_triage_repo_port=_pick_injected(
            ports, "corpus_triage_repo_port", "supply_triage_repo_port"
        ),
        cohort_barrier_repo_port=cohort_barrier_repo_port,
        source_discovery_repo_port=source_discovery_repo_port,
        proposal_template_repo_port=proposal_template_repo_port,
        template_sanitizer_port=template_sanitizer_port,
        catalog_compiler_repo_port=catalog_compiler_repo_port,
        slice_extractor_port=slice_extractor_port,
        rule_graph_port=_pick_injected(ports, "rule_graph_port", "cpq_rule_graph_port"),
        normative_pack_port=_pick_injected(ports, "normative_pack_port"),
        triage_agent_port=_pick_injected(
            ports,
            "triage_agent_port",
            "corpus_triage_agent_port",
            "supply_triage_agent_port",
        ),
        sandbox_parser_port=sandbox_parser_port,
        coord_extractor_port=coord_extractor_port,
        discovery_adapters=discovery_adapters_map,
        cartridge_registry_port=cartridge_registry_port,
        bundle_archive_port=_pick_injected(ports, "bundle_archive_port"),
        catalog_retrieval_port=_pick_injected(ports, "catalog_retrieval_port"),
        job_wakeup_port=_pick_injected(ports, "job_wakeup_port"),
        crucible_runner_port=_pick_injected(ports, "crucible_runner_port"),
        model_router_port=_pick_injected(ports, "model_router_port"),
        embedding_provider_port=_pick_injected(
            ports, "embedding_provider_port", "embedding_provider"
        ),
        guild_specialists_adapter=_pick_injected(ports, "guild_specialists_adapter"),
        steward_copilot_port=_pick_injected(ports, "steward_copilot_port"),
        sheet_filler_port=sheet_filler_port,
        confidence_calibrator=_pick_injected(ports, "confidence_calibrator"),
        demand_quote_case_repo=_pick_injected(ports, "demand_quote_case_repo"),
        demand_job_queue_port=_pick_injected(ports, "demand_job_queue_port"),
        proposal_issuance_repo=_pick_injected(ports, "proposal_issuance_repo"),
        demand_finops_control_room_repo=resolved_control_room_repo,
        demand_finops_governor_port=(
            _pick_injected(ports, "demand_finops_governor_port") or resolved_control_room_repo
        ),
        demand_uat_airlock_repo=_pick_injected(ports, "demand_uat_airlock_repo"),
        demand_uat_overlay_repo=_pick_injected(ports, "demand_uat_overlay_repo"),
        demand_calibration_repo=_pick_injected(ports, "demand_calibration_repo"),
        demand_worm_replay_repo=_pick_injected(ports, "demand_worm_replay_repo"),
        sanitized_state_handle_port=_pick_injected(ports, "sanitized_state_handle_port"),
        vendor_sourcing_port=_pick_injected(ports, "vendor_sourcing_port"),
        installed_base_history_port=_pick_injected(ports, "installed_base_history_port"),
        commercial_valuation_port=_pick_injected(ports, "commercial_valuation_port"),
        demand_vision_port=_pick_injected(ports, "demand_vision_port"),
        demand_slot_lifter_port=_pick_injected(ports, "demand_slot_lifter_port"),
        blind_spot_critic_port=_pick_injected(ports, "blind_spot_critic_port"),
        turn_mediator=_pick_injected(ports, "turn_mediator"),
        demand_rfq_use_case=_pick_injected(ports, "demand_rfq_use_case"),
        quotation_workbench_use_case=workbench_use_case_override
        or _pick_injected(ports, "quotation_workbench_use_case", "workbench_service"),
        quotation_copilot_port=resolved_copilot_port,
        demand_progress_replay_port=(
            _pick_injected(ports, "demand_progress_replay_port") or resolved_copilot_port
        ),
        demand_governance_port=resolved_governance_port,
        demand_uat_calibration_port=(
            _pick_injected(ports, "demand_uat_calibration_port") or resolved_governance_port
        ),
        catalog_compiler_use_case=catalog_compiler_uc,
        source_upload_use_case=source_upload_uc,
        cohort_discovery_use_case=cohort_discovery_uc,
        proposal_template_use_case=proposal_template_uc,
        token_revocation_use_case=token_revocation_uc,
        safety_standards_use_case=_pick_injected(
            ports, "safety_standards_use_case", "supply_safety_service"
        ),
        epoch_release_use_case=_pick_injected(
            ports, "epoch_release_use_case", "supply_epoch_release_service"
        ),
        precedent_and_canary_use_case=_pick_injected(
            ports, "precedent_and_canary_use_case", "supply_precedent_and_canary_service"
        ),
        guild_compilation_use_case=_pick_injected(
            ports, "guild_compilation_use_case", "supply_guild_service"
        ),
        catalog_studio_use_case=_pick_injected(ports, "catalog_studio_use_case"),
        tenant_governance_use_case=_pick_injected(ports, "tenant_governance_use_case"),
        corpus_triage_use_case=_pick_injected(ports, "corpus_triage_use_case"),
        cartridge_assembly_use_case=_pick_injected(ports, "cartridge_assembly_use_case"),
        catalog_ingestion_driving_port=catalog_ingestion_driving_port,
        cohort_discovery_driving_port=cohort_discovery_driving_port,
        proposal_template_studio_driving_port=proposal_template_studio_driving_port,
        catalog_compiler_explorer_driving_port=catalog_compiler_explorer_driving_port,
        cross_slice_join_lifecycle_port=_pick_injected(
            ports, "cross_slice_join_lifecycle_port"
        ),
        supply_wal_fence_port=supply_wal_fence_port,
        workflow_trace_recorder_port=_pick_injected(ports, "workflow_trace_recorder_port"),
        platform_sync_daemon_port=injected_sync_daemon_port,
        platform_ops_routing_and_budget_port=_pick_injected(
            ports, "platform_ops_routing_and_budget_port"
        ),
        supply_compilation_brake_repo=_pick_injected(ports, "supply_compilation_brake_repo"),
        supply_governance_proposal_repo=_pick_injected(ports, "supply_governance_proposal_repo"),
        supply_epoch_safety_delta_port=_pick_injected(ports, "supply_epoch_safety_delta_port"),
        supply_diagnostics_finding_bridge_port=_pick_injected(
            ports, "supply_diagnostics_finding_bridge_port"
        ),
        normative_pack_release_repo=injected_normative_release_repo,
        normative_pack_release_compiler_port=injected_normative_release_compiler,
        corporate_directory_discovery_port=injected_directory_port,
        user_access_governance_repo=injected_user_access_repo,
        demand_safety_cockpit_port=_pick_injected(ports, "demand_safety_cockpit_port")
        or resolved_governance_port,
        ed25519_verify_fn=_pick_injected(ports, "ed25519_verify_fn")
        or ed25519_verify_raw_hex,
        extra_state_bindings=extra_bindings,
    )


__all__ = [
    "ApplicationContainer",
    "CLOUD_WORKLOAD_ENV_CONTRACT",
    "CloudWorkloadEnvContract",
    "CompilerWorkerRuntime",
    "DemandWorkerRuntime",
    "IngestionWorkerRuntime",
    "REPO_ROOT",
    "StationPreviewRenderArtifact",
    "WALL_1_COMMERCIAL_SCOPE_NOTICE",
    "build_application_container",
    "build_application_container_from_ports",
    "build_engineering_quotation_http_server",
    "build_runtime_blind_spot_critic",
    "build_runtime_coordinate_extractor",
    "build_runtime_demand_slot_lifter",
    "build_runtime_demand_vision_adapter",
    "build_runtime_triage_agent",
    "create_compiler_worker_runtime",
    "create_demand_rfq_worker_runtime",
    "create_ingestion_worker_runtime",
    "extract_otel_job_parent_context",
    "fetch_migrations_and_security_posture",
    "flush_worker_otel",
    "get_optical_normalizer_hooks",
    "get_starter_template_slot_bytes",
    "install_gateway_access_log_scrubber",
    "persist_verified_rfq_turn_to_database",
    "probe_blob_vault_readiness",
    "probe_database_readiness",
    "probe_pdf_renderer_status",
    "rasterize_preview_pdf_page_png",
    "read_persisted_rfq_turn_from_database",
    "register_worker_runtime_factories",
    "render_stationery_preview_bundle",
    "run_admin_finops_calibration_and_sweep",
    "run_airlocked_canary_job_once",
    "run_corpus_triage_pass_helper",
    "run_demand_uat_worker_once",
    "sync_principal_audit_mirror",
    "validate_required_cloud_workload_env",
]

"""Composition for the three long-running workers: catalog ingestion, catalog compiler and demand RFQ.

Moved out of `src/bootstrap/container.py`, which still re-exports every name defined here.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any
from uuid import UUID
import asyncio
import importlib
import os

from src.bootstrap.runtime_env_contract import validate_required_cloud_workload_env
from src.core.contexts.catalog_stewardship.ingestion.ingestion_outbox_events import ExternalConnectorKind
from src.core.ports.driven.catalog_ingestion_ports import CatalogIngestionRepositoryPort
from src.core.ports.driven.cohort_discovery_ports import CohortBarrierRepositoryPort
from src.core.ports.driven.cohort_discovery_ports import ExternalSourceDiscoveryPort
from src.core.ports.driven.cohort_discovery_ports import SourceDiscoveryRepositoryPort
from src.core.ports.driven.corpus_triage_ports import CatalogCorpusTriagePort
from src.core.ports.driven.corpus_triage_ports import CorpusTriageRepositoryPort
from src.core.ports.driven.demand_control_room_ports import DemandControlRoomRepositoryPort
from src.core.ports.driven.demand_critic_and_turn_ports import BlindSpotSafetyCriticPort
from src.core.ports.driven.demand_quote_case_repository_port import DemandQuoteCaseRepositoryPort
from src.core.ports.driven.demand_semantic_lifter_port import DemandSemanticLifterPort
from src.core.ports.driven.demand_vision_ports import DemandVisionInspectionPort
from src.core.ports.driven.fenced_job_queue_ports import PlatformFencedJobQueuePort
from src.core.ports.driven.optical_extraction_ports import CatalogCoordinateExtractorPort
from src.core.ports.driven.optical_extraction_ports import OpticalExtractionRepositoryPort
from src.core.ports.driven.pdf_sandbox_ports import SandboxedMediaParserPort
from src.core.ports.driven.platform_vault_finops_worm_ports import CatalogBlobVaultPort
from src.core.ports.driven.platform_vault_finops_worm_ports import FinOpsTelemetryPort
from src.core.ports.driven.platform_vault_finops_worm_ports import GovernanceWormNotaryPort
from src.core.ports.driven.proposal_release_ports import ProposalIssuanceRepositoryPort
from src.core.ports.driven.slice_extractor_ports import CatalogCompilerRepositoryPort
from src.core.ports.driven.slice_extractor_ports import CatalogSliceExtractorPort
from src.core.ports.driving.catalog_compilation_driving_ports import SafetyStandardsUseCasePort
from src.core.ports.driving.catalog_ingestion_driving_ports import CorpusTriageUseCasePort
from src.core.ports.driving.demand_governance_driving_port import DemandGovernanceDrivingPort
from src.core.ports.driving.epoch_governance_driving_ports import EpochReleaseUseCasePort
from src.core.ports.driving.quotation_copilot_driving_port import QuotationCopilotDrivingPort
from src.bootstrap.canary_jobs import (
    run_demand_uat_worker_once,
)
from src.bootstrap.shared_wiring import (
    _build_azure_bearer_token_provider,
    _build_foundry_embedding_stack,
    _make_pg_tenant_pack_pin_resolver,
    _open_worker_blob_vault,
    _placeholder_bundle_seal_allowed,
    _resolve_bundle_signing_seed_hex,
    build_runtime_blind_spot_critic,
    build_runtime_coordinate_extractor,
    build_runtime_demand_slot_lifter,
    build_runtime_demand_vision_adapter,
    build_runtime_triage_agent,
    get_optical_normalizer_hooks,
)



@dataclass
class IngestionWorkerRuntime:
    """Lifecycle-managed runtime bundle for `catalog_ingestion_worker`."""

    pg_pool: Any
    blob_client: Any
    azure_credential: Any
    otel_provider: Any
    fenced_queue_port: PlatformFencedJobQueuePort
    catalog_ingestion_repo: CatalogIngestionRepositoryPort
    optical_extraction_repo: OpticalExtractionRepositoryPort
    quarantine_vault: CatalogBlobVaultPort
    blob_vault: CatalogBlobVaultPort
    finops_port: FinOpsTelemetryPort
    sandbox_parser: SandboxedMediaParserPort
    coord_extractor: CatalogCoordinateExtractorPort | None
    corpus_triage_repo: CorpusTriageRepositoryPort
    cohort_barrier_repo: CohortBarrierRepositoryPort
    triage_agent: CatalogCorpusTriagePort
    corpus_triage_use_case: CorpusTriageUseCasePort | Any
    source_discovery_repo: SourceDiscoveryRepositoryPort
    discovery_adapters: dict[ExternalConnectorKind, ExternalSourceDiscoveryPort]
    count_queued_triage_jobs_fn: Callable[[UUID], Any]
    normalize_page_fn: Callable[..., Any]
    normalizer_algo_rev: int
    brake_repo: Any = None

    async def aclose(self) -> None:
        from src.adapters.driven.observability.otel_bootstrap import (
            flush_and_shutdown_otel_before_job_exit,
        )

        flush_and_shutdown_otel_before_job_exit(self.otel_provider, timeout_millis=2500)
        if self.coord_extractor is not None:
            close_ext = getattr(self.coord_extractor, "aclose", None)
            if callable(close_ext):
                await close_ext()
        if self.blob_client:
            await self.blob_client.close()
        if self.azure_credential:
            await self.azure_credential.close()
        if self.pg_pool:
            await self.pg_pool.close()


@dataclass
class CompilerWorkerRuntime:
    """Lifecycle-managed runtime bundle for `catalog_compiler_worker`."""

    pg_pool: Any
    blob_client: Any
    azure_credential: Any
    otel_provider: Any
    fenced_queue_port: PlatformFencedJobQueuePort
    compiler_repo: CatalogCompilerRepositoryPort
    slice_extractor: CatalogSliceExtractorPort
    safety_standards_use_case: SafetyStandardsUseCasePort
    epoch_release_use_case: EpochReleaseUseCasePort
    guild_repo: Any = None
    guild_compilation_use_case: Any = None
    cartridge_assembly_use_case: Any = None
    brake_repo: Any = None

    async def aclose(self) -> None:
        from src.adapters.driven.observability.otel_bootstrap import (
            flush_and_shutdown_otel_before_job_exit,
        )

        flush_and_shutdown_otel_before_job_exit(self.otel_provider, timeout_millis=2500)
        if self.blob_client:
            await self.blob_client.close()
        if self.azure_credential:
            await self.azure_credential.close()
        if self.pg_pool:
            await self.pg_pool.close()


@dataclass
class DemandWorkerRuntime:
    """Lifecycle-managed runtime bundle for `demand_rfq_worker` (`role="demand_rfq_worker"`)."""

    pg_pool: Any
    blob_client: Any
    azure_credential: Any
    otel_provider: Any
    worm_notary_port: GovernanceWormNotaryPort
    blob_vault_port: CatalogBlobVaultPort
    demand_job_queue_port: PlatformFencedJobQueuePort
    demand_quote_case_repo: DemandQuoteCaseRepositoryPort
    proposal_issuance_repo: ProposalIssuanceRepositoryPort
    demand_finops_control_room_repo: DemandControlRoomRepositoryPort
    demand_vision_port: DemandVisionInspectionPort | None
    demand_slot_lifter_port: DemandSemanticLifterPort | None
    blind_spot_critic_port: BlindSpotSafetyCriticPort | None
    quotation_copilot_port: QuotationCopilotDrivingPort
    demand_governance_port: DemandGovernanceDrivingPort

    async def aclose(self) -> None:
        from src.adapters.driven.observability.otel_bootstrap import (
            flush_and_shutdown_otel_before_job_exit,
        )

        flush_and_shutdown_otel_before_job_exit(self.otel_provider, timeout_millis=2500)
        if self.blob_client:
            await self.blob_client.close()
        if self.azure_credential:
            await self.azure_credential.close()
        if self.pg_pool:
            await self.pg_pool.close()


def flush_worker_otel(
    otel_provider: Any,
    *,
    timeout_millis: int = 2500,
    w3c_trace_id: str | None = None,
    jobs_processed: int = 0,
    fallback_stream: Any = None,
) -> bool:
    """Flushes and shuts down OpenTelemetry spans cleanly prior to scale-to-zero job exit."""
    from src.adapters.driven.observability.otel_bootstrap import (
        flush_and_shutdown_otel_before_job_exit,
    )

    return flush_and_shutdown_otel_before_job_exit(
        otel_provider,
        timeout_millis=timeout_millis,
        w3c_trace_id=w3c_trace_id,
        jobs_processed=jobs_processed,
        fallback_stream=fallback_stream,
    )


def extract_otel_job_parent_context(w3c_traceparent: str) -> Any:
    """Extracts W3C parent span context for scale-to-zero worker jobs."""
    from src.adapters.driven.observability.otel_bootstrap import extract_job_parent_context

    return extract_job_parent_context(w3c_traceparent)


async def create_ingestion_worker_runtime(
    *,
    dsn: str,
    app_env: str = "",
    eager_coord_extractor: bool = False,
) -> IngestionWorkerRuntime:
    """Constructs all driven repositories and ports for `catalog_ingestion_worker`."""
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
    from src.adapters.driven.catalog_ingestion.pg_source_discovery_repository import (
        PostgresSourceDiscoveryRepositoryAdapter,
    )
    from src.adapters.driven.catalog_ingestion.sandbox_runner import (
        SandboxedSubprocessParserAdapter,
    )
    from src.adapters.driven.catalog_stewardship.pg_supply_governance_and_brake_repository import (
        PgSupplyCompilationBrakeRepository,
    )
    from src.adapters.driven.db.pg_pool import create_pgbouncer_transaction_pool
    from src.adapters.driven.observability.otel_bootstrap import configure_otel_tracer_provider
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
    )
    from src.adapters.driving.connectors.external_discovery_connectors import (
        AzureBlobDropZoneDiscoveryAdapter,
        SharePointGraphDeltaDiscoveryAdapter,
    )
    from src.core.shared_kernel.runtime_environment import evaluate_is_cloud_environment
    from src.core.use_cases.catalog_stewardship.corpus_triage_use_case import (
        CorpusTriageUseCase,
    )

    if evaluate_is_cloud_environment(os.environ, app_env_override=app_env):
        validate_required_cloud_workload_env("supplyIngestionJob", os.environ, app_env=app_env)
    otel_provider = configure_otel_tracer_provider(service_name="catalog-ingestion-worker")
    pool = create_pgbouncer_transaction_pool(dsn, role="ingestion_worker")
    await pool.open(wait=True)
    try:
        vault, blob_client, azure_cred = _open_worker_blob_vault(
            app_env=app_env,
            worker_label="catalog_ingestion_worker",
        )
    except Exception:
        await pool.close()
        raise

    if azure_cred is None and evaluate_is_cloud_environment(os.environ, app_env_override=app_env):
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

    worm_notary = PostgresWormGovernanceNotaryAdapter(pool, app_env=app_env)
    fenced_queue = PostgresFencedJobQueueAdapter(pool)
    ingestion_repo = PostgresCatalogIngestionRepositoryAdapter(pool)
    optical_repo = PostgresOpticalExtractionRepositoryAdapter(pool)
    finops_port = PostgresFinOpsLedgerAdapter(pool)
    sandbox_parser = SandboxedSubprocessParserAdapter()
    triage_repo = PostgresCorpusTriageRepositoryAdapter(pool, worm_notary, blob_vault=vault)
    barrier_repo = PostgresCohortBarrierRepositoryAdapter(pool, vault, worm_notary)
    supply_brake_repo = PgSupplyCompilationBrakeRepository(pool)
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
    job_wakeup = AzureArmSupplyJobStartAdapter(bearer_token_provider=arm_token_provider)
    triage_agent = build_runtime_triage_agent(app_env=app_env)
    triage_uc = CorpusTriageUseCase(
        triage_repo=triage_repo,
        triage_agent=triage_agent,
        barrier_repo=barrier_repo,
        job_wakeup=job_wakeup,
    )
    discovery_repo = PostgresSourceDiscoveryRepositoryAdapter(pool)
    discovery_adapters: dict[ExternalConnectorKind, ExternalSourceDiscoveryPort] = {
        ExternalConnectorKind.AZURE_BLOB_DROP_ZONE_PREFIX: AzureBlobDropZoneDiscoveryAdapter(
            blob_service_client=blob_client,
        ),
        ExternalConnectorKind.SHAREPOINT_GRAPH_SITE_DRIVE: SharePointGraphDeltaDiscoveryAdapter(
            token_provider=graph_token_provider,
        ),
    }
    algo_rev, norm_fn = get_optical_normalizer_hooks()
    coord_ext = build_runtime_coordinate_extractor(app_env=app_env) if eager_coord_extractor else None

    return IngestionWorkerRuntime(
        pg_pool=pool,
        blob_client=blob_client,
        azure_credential=azure_cred,
        otel_provider=otel_provider,
        fenced_queue_port=fenced_queue,
        catalog_ingestion_repo=ingestion_repo,
        optical_extraction_repo=optical_repo,
        quarantine_vault=vault,
        blob_vault=vault,
        finops_port=finops_port,
        sandbox_parser=sandbox_parser,
        coord_extractor=coord_ext,
        corpus_triage_repo=triage_repo,
        cohort_barrier_repo=barrier_repo,
        triage_agent=triage_agent,
        corpus_triage_use_case=triage_uc,
        source_discovery_repo=discovery_repo,
        discovery_adapters=discovery_adapters,
        count_queued_triage_jobs_fn=ingestion_repo.count_queued_triaging_jobs,
        normalize_page_fn=norm_fn,
        normalizer_algo_rev=algo_rev,
        brake_repo=supply_brake_repo,
    )


async def create_compiler_worker_runtime(
    *,
    dsn: str,
    app_env: str = "",
) -> CompilerWorkerRuntime:
    """Constructs all driven repositories and use cases for `catalog_compiler_worker`."""
    from src.adapters.driven.cartridge_store.bundle_archive_adapter import (
        CartridgeBundleArchiveAdapter,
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
    from src.adapters.driven.proposal_renderer.pg_proposal_template_repository import (
        PostgresProposalTemplateRepositoryAdapter,
    )
    from src.adapters.driven.catalog_stewardship.pg_supply_governance_and_brake_repository import (
        PgSupplyCompilationBrakeRepository,
    )
    from src.adapters.driven.db.pg_pool import create_pgbouncer_transaction_pool
    from src.adapters.driven.normative_packs.pack_loader_adapter import (
        JsonNormativeStandardsPackAdapter,
    )
    from src.adapters.driven.observability.otel_bootstrap import configure_otel_tracer_provider
    from src.adapters.driven.queue.pg_fenced_job_queue_adapter import (
        PostgresFencedJobQueueAdapter,
    )
    from src.adapters.driven.security.pg_worm_notary_adapter import (
        PostgresWormGovernanceNotaryAdapter,
    )
    from src.adapters.driven.tenant_governance.pg_tenant_governance_repository import (
        AzureArmSupplyJobStartAdapter,
    )
    from src.core.shared_kernel.runtime_environment import evaluate_is_cloud_environment
    from src.core.use_cases.catalog_stewardship.cartridge_assembly_use_case import (
        CartridgeAssemblyUseCase,
    )
    from src.core.use_cases.catalog_stewardship.epoch_release_use_case import (
        EpochReleaseUseCase,
    )
    from src.core.use_cases.catalog_stewardship.guild_compilation_use_case import (
        GuildCompilationUseCase,
    )
    from src.core.use_cases.catalog_stewardship.safety_standards_use_case import (
        SafetyStandardsUseCase,
    )

    if evaluate_is_cloud_environment(os.environ, app_env_override=app_env):
        validate_required_cloud_workload_env("supplyCompilerJob", os.environ, app_env=app_env)
    otel_provider = configure_otel_tracer_provider(service_name="catalog-compiler-worker")
    pool = create_pgbouncer_transaction_pool(dsn, role="compiler_worker")
    await pool.open(wait=True)
    try:
        vault, blob_client, azure_cred = _open_worker_blob_vault(
            app_env=app_env,
            worker_label="catalog_compiler_worker",
        )
    except Exception:
        await pool.close()
        raise

    if azure_cred is None and evaluate_is_cloud_environment(os.environ, app_env_override=app_env):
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

    from src.adapters.driven.normative_packs.pg_layered_normative_pack_adapter import (
        PgLayeredNormativeStandardsPackAdapter,
        PostgresNormativePackReleaseRepository,
    )

    worm_notary = PostgresWormGovernanceNotaryAdapter(pool, app_env=app_env)
    fenced_queue = PostgresFencedJobQueueAdapter(pool)
    compiler_pack_release_repo = PostgresNormativePackReleaseRepository(pool)
    compiler_pack_holder: list[Any] = []
    compiler_loop = asyncio.get_running_loop()
    pack_loader = PgLayeredNormativeStandardsPackAdapter(
        release_repo=compiler_pack_release_repo,
        worm_notary=worm_notary,
        tenant_pack_pin_resolver=_make_pg_tenant_pack_pin_resolver(
            pool,
            compiler_loop,
            compiler_pack_holder,
            worm_notary=worm_notary,
            release_repo=compiler_pack_release_repo,
        ),
        owner_loop=compiler_loop,
    )
    compiler_pack_holder.append(pack_loader)
    compiler_repo = PostgresCatalogCompilerRepositoryAdapter(pool, blob_vault=vault)
    extractor = BrochureSpatialSliceExtractorAdapter()
    rule_graph = PostgresRecursiveCteRuleGraphAdapter(pool, worm_notary=worm_notary)
    supply_brake_repo = PgSupplyCompilationBrakeRepository(pool)
    safety_repo = PostgresSafetyCompilerRepositoryAdapter(
        pool, blob_vault=vault, worm_notary=worm_notary
    )
    epoch_repo = PostgresEpochReleaseRepositoryAdapter(
        pool,
        worm_notary=worm_notary,
    )
    precedent_repo = PostgresPrecedentCanaryRepositoryAdapter(pool, worm_notary=worm_notary)
    guild_repo = PostgresGuildCheckpointRepositoryAdapter(pool, worm_notary=worm_notary)
    template_repo = PostgresProposalTemplateRepositoryAdapter(pool, vault, worm_notary)
    supply_ep = (
        os.getenv("AZURE_FOUNDRY_SUPPLY_ENDPOINT", "").strip()
        or os.getenv("AZURE_FOUNDRY_TRIAGE_ENDPOINT", "").strip()
    )
    supply_key = os.getenv("AZURE_FOUNDRY_TRIAGE_API_KEY", "").strip()
    emb_provider, emb_transport = _build_foundry_embedding_stack(
        foundry_endpoint=supply_ep,
        api_key=supply_key,
        azure_cred=azure_cred,
    )
    model_router = AzureFoundryIndiaModelRouterAdapter(
        pg_pool=pool, embedding_transport=emb_transport
    )
    cog_tok = (
        _build_azure_bearer_token_provider(
            azure_cred, scope="https://cognitiveservices.azure.com/.default"
        )
        if azure_cred is not None
        else None
    )
    arm_tok = (
        _build_azure_bearer_token_provider(
            azure_cred, scope="https://management.azure.com/.default"
        )
        if azure_cred is not None
        else None
    )
    specialists = FoundryGuildSpecialistsAdapter(
        model_router=model_router,
        endpoint_url=supply_ep,
        api_key=supply_key,
        bearer_token_provider=cog_tok,
    )
    job_wakeup = AzureArmSupplyJobStartAdapter(bearer_token_provider=arm_tok)
    bundle_archive = CartridgeBundleArchiveAdapter(
        app_env=app_env,
        signing_seed_hex=_resolve_bundle_signing_seed_hex(role_scope="WORKBENCH_GOVERNANCE"),
        blob_vault=vault,
    )
    cartridge_assembly_uc = CartridgeAssemblyUseCase(
        bundle_archive=bundle_archive,
        epoch_repo=epoch_repo,
        worm_notary=worm_notary,
    )
    guild_compilation_uc = GuildCompilationUseCase(
        guild_repo=guild_repo,
        model_router=model_router,
        blob_vault=vault,
        worm_notary=worm_notary,
        compiler_repo=compiler_repo,
        guild_extractor=extractor,
        normative_pack_port=pack_loader,
        vision_specialist=specialists.vision,
        grammar_synthesizer=specialists.grammar,
        symbolic_compiler=specialists.compiler,
        safety_critic=specialists.critic,
        job_wakeup=job_wakeup,
    )
    epoch_slug = os.getenv("CARTRIDGE_SLUG", "CATALOG").strip().upper() or "CATALOG"
    safety_uc = SafetyStandardsUseCase(
        safety_repo=safety_repo,
        compiler_repo=compiler_repo,
        normative_pack_port=pack_loader,
        rule_graph_port=rule_graph,
        worm_notary=worm_notary,
    )
    epoch_uc = EpochReleaseUseCase(
        epoch_repo=epoch_repo,
        compiler_repo=compiler_repo,
        template_repo=template_repo,
        safety_use_case=safety_uc,
        normative_pack_port=pack_loader,
        worm_notary=worm_notary,
        embedding_provider=emb_provider,
        model_router=model_router,
        canary_repo=precedent_repo,
        cartridge_assembly_use_case=cartridge_assembly_uc,
        allow_placeholder_bundle_seal=_placeholder_bundle_seal_allowed(),
        default_epoch_prefix=f"EPOCH-{epoch_slug}",
    )
    return CompilerWorkerRuntime(
        pg_pool=pool,
        blob_client=blob_client,
        azure_credential=azure_cred,
        otel_provider=otel_provider,
        fenced_queue_port=fenced_queue,
        compiler_repo=compiler_repo,
        slice_extractor=extractor,
        safety_standards_use_case=safety_uc,
        epoch_release_use_case=epoch_uc,
        guild_repo=guild_repo,
        guild_compilation_use_case=guild_compilation_uc,
        cartridge_assembly_use_case=cartridge_assembly_uc,
        brake_repo=supply_brake_repo,
    )


async def create_demand_rfq_worker_runtime(
    dsn: str = "",
    app_env: str = "",
) -> Any:
    """Constructs all driven repositories and use cases for `demand_rfq_worker` (`role="demand_rfq_worker"`)."""
    from src.adapters.driven.catalog_guild.foundry_model_router_adapter import (
        AzureFoundryIndiaModelRouterAdapter,
    )
    from src.adapters.driven.commercial_pricing.deferred_commercial_scope_adapter import (
        DeferredCommercialScopeAdapter,
    )
    from src.adapters.driven.catalog_stewardship.pg_supply_governance_and_brake_repository import (
        PgSupplyCompilationBrakeRepository,
    )
    from src.adapters.driven.db.pg_pool import create_pgbouncer_transaction_pool
    from src.adapters.driven.document_intake.chiral_spreadsheet_parser import (
        OpenpyxlAndGridChiralRedactorAdapter,
    )
    from src.adapters.driven.document_intake.document_intake_airlock import (
        TwoStageDocumentIntakeAirlockAdapter,
    )
    from src.adapters.driven.observability.otel_bootstrap import (
        configure_otel_tracer_provider,
        flush_and_shutdown_otel_before_job_exit,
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
        PostgresWormGovernanceNotaryAdapter,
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
    from src.adapters.driven.state_store.postgres_quote_case_repository import (
        PostgresQuoteCaseRepositoryAdapter,
    )
    from src.adapters.driven.state_store.postgres_sanitized_state_handle_adapter import (
        PostgresSanitizedStateHandleAdapter,
    )
    from src.adapters.driven.state_store.postgres_technical_sourcing_adapter import (
        PostgresTechnicalSourcingAdapter,
    )
    from src.adapters.driven.tenant_governance.pg_tenant_governance_repository import (
        AzureArmSupplyJobStartAdapter,
    )
    from src.core.shared_kernel.runtime_environment import evaluate_is_cloud_environment

    _demand_worker_mod = importlib.import_module("src.adapters.driving.workers.demand_rfq_worker")
    DemandRfqWorkerRuntime = _demand_worker_mod.DemandRfqWorkerRuntime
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

    eff_dsn = (dsn or os.getenv("DATABASE_POOL_DSN", "")).strip()
    if evaluate_is_cloud_environment(os.environ, app_env_override=app_env):
        validate_required_cloud_workload_env("demandRfqJob", os.environ, app_env=app_env)
    otel_provider = configure_otel_tracer_provider(service_name="demand-rfq-worker")
    pool = create_pgbouncer_transaction_pool(eff_dsn, role="demand_rfq_worker")
    await pool.open(wait=True)
    try:
        vault, blob_client, azure_cred = _open_worker_blob_vault(
            app_env=app_env,
            worker_label="demand_rfq_worker",
        )
    except Exception:
        await pool.close()
        raise

    if azure_cred is None and evaluate_is_cloud_environment(os.environ, app_env_override=app_env):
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

    worm_notary = PostgresWormGovernanceNotaryAdapter(pool, app_env=app_env)
    read_audit = PostgresReadAuditEventAdapter(pool)
    quote_case_repo = PostgresQuoteCaseRepositoryAdapter(pool, vault)
    demand_queue = PostgresDemandJobQueueAdapter(pool)
    issuance_repo = PgProposalIssuanceRepository(pool, blob_vault=vault)
    finops_control_repo = PostgresDemandFinOpsAndControlRoomRepository(
        pool, worm_notary=worm_notary
    )
    state_handle_port = PostgresSanitizedStateHandleAdapter(pool, vault)
    sourcing_port = PostgresTechnicalSourcingAdapter(pool)
    commercial_port = DeferredCommercialScopeAdapter()

    demand_ep = (
        os.getenv("AZURE_FOUNDRY_DEMAND_ENDPOINT", "").strip()
        or os.getenv("AZURE_FOUNDRY_ENDPOINT", "").strip()
    )
    demand_key = os.getenv("AZURE_FOUNDRY_DEMAND_API_KEY", "").strip()
    emb_provider, emb_transport = _build_foundry_embedding_stack(
        foundry_endpoint=demand_ep,
        api_key=demand_key,
        azure_cred=azure_cred,
    )
    model_router = AzureFoundryIndiaModelRouterAdapter(
        pg_pool=pool,
        embedding_transport=emb_transport,
    )
    vision_port = build_runtime_demand_vision_adapter(model_router=model_router, app_env=app_env)
    lifter_port = build_runtime_demand_slot_lifter(model_router=model_router, app_env=app_env)
    critic_port = build_runtime_blind_spot_critic(model_router=model_router, app_env=app_env)

    from src.adapters.driven.cartridge_store.pg_partition_retrieval_adapter import (
        PostgresPartitionRetrievalAdapter,
    )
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
    from src.adapters.driven.proposal_renderer.technical_proposal_exporter import (
        TechnicalProposalDocumentExporter,
    )
    from src.adapters.driven.state_store.postgres_demand_intake_and_projection_adapter import (
        PostgresDemandIntakeAndProjectionAdapter,
    )
    from src.adapters.driven.state_store.postgres_deontic_compliance_repository import (
        PostgresDeonticComplianceRepositoryAdapter,
    )
    LiveDemandOutboxConsumer = _demand_worker_mod.LiveDemandOutboxConsumer
    LiveDemandRfqJobDispatcher = _demand_worker_mod.LiveDemandRfqJobDispatcher
    ProposalIssuanceOutboxWorker = _demand_worker_mod.ProposalIssuanceOutboxWorker
    RfiPackOutboxWorker = _demand_worker_mod.RfiPackOutboxWorker
    build_live_demand_outbox_event_handler = _demand_worker_mod.build_live_demand_outbox_event_handler
    from src.adapters.driven.catalog_ingestion.optical_policy_loader import (
        get_neutral_stratum_alpha_optical_policy,
    )
    from src.core.use_cases.quotation.deontic_compliance_mediator import (
        DeonticComplianceMediator,
    )
    from src.core.use_cases.quotation.intake_dossier_coordinator import (
        IntakeDossierCoordinator,
    )

    demand_intake_proj = PostgresDemandIntakeAndProjectionAdapter(
        pool,
        blob_vault=vault,
        worm_notary=worm_notary,
    )
    deontic_compliance_repo = PostgresDeonticComplianceRepositoryAdapter(pool)
    pg_cartridge_registry = PostgresTenantCartridgeRegistryAdapter(pool)
    retrieval_port = PostgresPartitionRetrievalAdapter(
        pool,
        embedding_provider=emb_provider,
    )
    default_optical_policy = get_neutral_stratum_alpha_optical_policy()
    demand_coord_extractor = build_runtime_coordinate_extractor(app_env=app_env)
    demand_sandbox_parser = SandboxedSubprocessParserAdapter()
    demand_layout_adapter = AzureDocIntelligenceDemandLayoutAdapter(
        blob_vault=vault,
        sandbox_parser=demand_sandbox_parser,
        coord_extractor=demand_coord_extractor,
        optical_policy=default_optical_policy,
    )
    vision_cad_worker = (
        HardwarePhotoAndCadVisionWorker(
            blob_vault=vault,
            vision_port=vision_port,
        )
        if vision_port is not None
        else None
    )
    intake_coordinator = IntakeDossierCoordinator(
        document_worker_port=demand_layout_adapter,
        vision_cad_worker_port=vision_cad_worker,
        intake_commit_port=quote_case_repo,
        packet_extraction_port=demand_layout_adapter,
        vision_inspection_port=vision_port,
        catalog_retrieval_port=retrieval_port,
        cartridge_registry_port=pg_cartridge_registry,
    )
    compliance_mediator = DeonticComplianceMediator(
        policy_repository=deontic_compliance_repo,
        persistence_port=deontic_compliance_repo,
        precedence_repository=deontic_compliance_repo,
        demand_lifter_port=lifter_port,
    )
    rfi_renderer = RfiClarificationPackExporter()
    turn_uc = ExecuteCopilotTurnUseCase(
        case_repository=quote_case_repo,
        worm_notary=worm_notary,
        intake_coordinator=intake_coordinator,
        compliance_mediator=compliance_mediator,
        cartridge_registry=pg_cartridge_registry,
        finops_governor=finops_control_repo,
        state_handle_port=state_handle_port,
        vendor_sourcing_port=sourcing_port,
        commercial_valuation_port=commercial_port,
        safety_critic_port=critic_port,
        proposal_issuance_repo=issuance_repo,
        job_queue=demand_queue,
        read_audit_port=read_audit,
        blob_vault=vault,
        read_projection_port=demand_intake_proj,
        triage_closure_port=demand_intake_proj,
    )
    proposal_projector = TechnicalProposalDocumentExporter(runtime_policies={})
    proposal_outbox_worker = ProposalIssuanceOutboxWorker(
        bundle_projector=proposal_projector,
        issuance_repo=issuance_repo,
        blob_vault=vault,
    )
    rfi_outbox_worker = RfiPackOutboxWorker(
        rfi_renderer=rfi_renderer,
        blob_vault=vault,
    )
    job_dispatcher = LiveDemandRfqJobDispatcher(
        queue_adapter=demand_queue,
        turn_executor=turn_uc,
        case_repository=quote_case_repo,
        cartridge_hydrator=pg_cartridge_registry,
    )
    outbox_consumer = LiveDemandOutboxConsumer(queue_adapter=demand_queue)
    outbox_event_handler = build_live_demand_outbox_event_handler(
        proposal_worker=proposal_outbox_worker,
        rfi_worker=rfi_outbox_worker,
        blob_vault=vault,
        release_context_port=demand_intake_proj,
    )

    async def _aclose_demand_runtime() -> None:
        flush_and_shutdown_otel_before_job_exit(otel_provider, timeout_millis=2500)
        emb_client = getattr(emb_provider, "_client", None)
        if emb_client is not None:
            close_emb = getattr(emb_client, "aclose", None)
            if callable(close_emb):
                await close_emb()
        for p_obj in (vision_port, lifter_port, critic_port, demand_coord_extractor):
            close_fn = getattr(p_obj, "aclose", None) or getattr(p_obj, "close", None)
            if callable(close_fn):
                res = close_fn()
                if res is not None and hasattr(res, "__await__"):
                    await res
        if blob_client:
            await blob_client.close()
        if azure_cred:
            await azure_cred.close()
        if pool:
            await pool.close()

    return DemandRfqWorkerRuntime(
        job_dispatcher=job_dispatcher,
        outbox_consumer=outbox_consumer,
        outbox_event_handler=outbox_event_handler,
        otel_provider=otel_provider,
        aclose_hook=_aclose_demand_runtime,
    )


def register_worker_runtime_factories() -> None:
    """Binds composition-root worker runtime factories onto `demand_rfq_worker` and `canary_eval_worker`."""
    _canary_mod = importlib.import_module("src.adapters.driving.workers.canary_eval_worker")
    _demand_mod = importlib.import_module("src.adapters.driving.workers.demand_rfq_worker")
    _demand_mod.register_demand_rfq_worker_runtime_factory(create_demand_rfq_worker_runtime)
    _canary_mod.register_demand_uat_worker_runtime_factory(run_demand_uat_worker_once)

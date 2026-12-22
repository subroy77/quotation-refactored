"""Composition for the two run-once batch jobs: the airlocked canary evaluation and the demand UAT run.

Moved out of `src/bootstrap/container.py`, which still re-exports every name defined here.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import asdict
from pathlib import Path
from typing import Any
from uuid import UUID
import asyncio
import importlib
import os

from src.bootstrap.runtime_env_contract import validate_required_cloud_workload_env
from src.core.contexts.catalog_stewardship.epoch_release.static_cartridge_linker import CanaryExecutionMode
from src.bootstrap.shared_wiring import (
    _build_azure_bearer_token_provider,
    _build_foundry_embedding_stack,
    _discover_registered_cartridge_dir,
    _make_pg_tenant_pack_pin_resolver,
    _open_worker_blob_vault,
    _placeholder_bundle_seal_allowed,
    _resolve_bundle_signing_seed_hex,
)



def _build_independent_canary_cluster_predictor(
    cartridge_registry: Any | None = None,
) -> Any:
    """Returns a non-tautological quoting predictor strictly isolated from `gt_ast.items` (`INV-5.6`/`LAW-5.5`)."""
    import hashlib
    from src.core.shared_kernel.primitives import SlotEpistemicModality, TrafficLightAttention
    from src.core.systems.specification_compliance_engine import (
        EpistemicSlotValue,
        SchedulePreservingSpecCluster,
    )

    def _predict_clusters(
        case_id: str,
        _gt_ast: Any,
        _partition_name: str,
    ) -> tuple[Any, ...]:
        # Strict anti-autophagy invariant (00C INV-5.6 / LAW-5.5): NEVER inspect _gt_ast.items!
        _ = (_gt_ast, _partition_name)
        if cartridge_registry is None:
            return ()
        try:
            families = tuple(cartridge_registry.get_all_families())
        except (KeyError, LookupError):
            return ()
        if not families:
            return ()
        clean_case = (case_id or "").strip().upper()
        matched = [
            fam
            for fam in families
            if fam.family_id.upper() in clean_case
            or any(kw.upper() in clean_case for kw in fam.keywords_for_routing if len(kw) >= 3)
        ]
        if not matched:
            # Honest abstention when no family matches the independent enquiry signal
            return ()
        clusters: list[SchedulePreservingSpecCluster] = []
        for idx, fam in enumerate(matched[:4], start=1):
            slots: list[EpistemicSlotValue] = []
            code_tokens: list[str] = [fam.prefix_token]
            for slot in fam.host_slots:
                default_tok = slot.default_code_token
                if default_tok is not None:
                    code_tokens.append(default_tok)
                    slots.append(
                        EpistemicSlotValue(
                            slot_id=slot.slot_id,
                            label_in_offer_block=slot.label_in_offer_block,
                            resolved_code_token=default_tok,
                            display_value=default_tok,
                            modality=SlotEpistemicModality.DERIVED_BY_PHYSICS_OR_POLICY,
                            attention=TrafficLightAttention.GREEN,
                        )
                    )
                else:
                    slots.append(
                        EpistemicSlotValue(
                            slot_id=slot.slot_id,
                            label_in_offer_block=slot.label_in_offer_block,
                            resolved_code_token=None,
                            display_value="SPECIFY",
                            modality=SlotEpistemicModality.UNKNOWN_ABSTAINED_SPECIFY,
                            attention=TrafficLightAttention.AMBER_RATIFIED_HOLD,
                        )
                    )
            model_code = fam.delimiter.join(t for t in code_tokens if t)
            premise_hex = hashlib.sha256(
                f"{clean_case}:{fam.family_id}:{model_code}".encode("utf-8")
            ).hexdigest()
            clusters.append(
                SchedulePreservingSpecCluster(
                    cluster_id=f"SC-{idx}",
                    lexorank_block_order=f"{idx:04d}",
                    item_letter_label=chr(ord("A") + (idx - 1)),
                    family_id=fam.family_id,
                    family_display_title=fam.display_title,
                    leaflet_enclosure_code=fam.leaflet_enclosure_code,
                    morphology=fam.morphology.value,
                    selected_model_code=model_code,
                    admissible_cone_codes=(model_code,),
                    resolved_slots=tuple(slots),
                    safety_veto_passed=True,
                    requires_engineer_red_hold=False,
                    premise_constraint_hash=premise_hex,
                    cegar_tombstones=(),
                    schedule_rows=(),
                )
            )
        return tuple(clusters)

    return _predict_clusters


def _default_canary_cluster_predictor(
    case_id: str,
    gt_ast: Any,
    partition_name: str,
) -> tuple[Any, ...]:
    """Fail-closed non-tautological default predictor (`0` ground-truth echo; requires bound cartridge)."""
    return _build_independent_canary_cluster_predictor(None)(case_id, gt_ast, partition_name)


def _evaluate_demand_uat_prose_gate(
    tenant_id: UUID,
    run_scope: Any,
    *,
    unlabeled_judge_scores_bps: tuple[int, ...] = (),
    gold_paired_scores_bps: tuple[tuple[int, int], ...] = (),
    generator_model_family: str = "OPENAI_GPT41",
    judge_model_family: str = "ANTHROPIC_CLAUDE_SONNET",
) -> tuple[bool, int]:
    """Deterministic cross-family PPI prose rectifier gate for Demand UAT evaluation (`0` synthetic defaults)."""
    _ = (tenant_id, run_scope)
    if len(unlabeled_judge_scores_bps) < 20 or len(gold_paired_scores_bps) < 20:
        return False, 0
    from src.core.shared_kernel.demand.demand_uat_gate_contracts import (
        PpiProseRectificationInput,
    )
    from src.core.systems.multiplicative_uat_gate import (
        compute_ppi_rectified_prose_verdict,
    )

    verdict = compute_ppi_rectified_prose_verdict(
        PpiProseRectificationInput(
            generator_model_family=generator_model_family,
            judge_model_family=judge_model_family,
            unlabeled_judge_scores_bps=unlabeled_judge_scores_bps,
            gold_paired_scores_bps=gold_paired_scores_bps,
        )
    )
    return bool(verdict.prose_gate_passed), int(verdict.lcb95_bps)


async def run_airlocked_canary_job_once(
    *,
    tenant_id: UUID,
    candidate_build_id: UUID | None = None,
    canary_mode: str = CanaryExecutionMode.MODE_B1_SYMBOLIC_ONLY_ZERO_LLM.value,
    is_emergency_hotfix: bool = False,
    hotfix_target_family: str | None = None,
    simulated_candidate_regression_bps: int = 0,
    blob_vault_override: Any | None = None,
    cartridge_dir_override: Path | None = None,
    dev55_blob_name: str | None = None,
    holdout30_blob_name: str | None = None,
    injected_ports: Mapping[str, Any] | None = None,
) -> dict[str, object]:
    """Executes one airlocked `CanaryHoldoutGatePort` pass for `tenant_id` and returns scalar-masked JSON receipt."""
    from src.adapters.driven.cartridge_store.bundle_archive_adapter import (
        CartridgeBundleArchiveAdapter,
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
    from src.adapters.driven.catalog_guild.foundry_model_router_adapter import (
        AzureFoundryIndiaModelRouterAdapter,
    )
    from src.adapters.driven.proposal_renderer.pg_proposal_template_repository import (
        PostgresProposalTemplateRepositoryAdapter,
    )
    from src.adapters.driven.catalog_stewardship.pg_supply_governance_and_brake_repository import (
        PgSupplyCompilationBrakeRepository,
    )
    from src.adapters.driven.db.pg_pool import create_pgbouncer_transaction_pool
    from src.adapters.driven.ground_truth_parser.reference_offer_docx_parser import (
        load_airlocked_parser_from_blob_or_local,
    )
    from src.adapters.driven.normative_packs.pack_loader_adapter import (
        JsonNormativeStandardsPackAdapter,
    )
    from src.adapters.driven.observability.otel_bootstrap import (
        configure_otel_tracer_provider,
        flush_and_shutdown_otel_before_job_exit,
    )
    from src.adapters.driven.security.pg_worm_notary_adapter import (
        PostgresWormGovernanceNotaryAdapter,
    )
    from src.adapters.driving.web_api.auth_entra_oidc import is_cloud_environment
    from src.core.use_cases.catalog_stewardship.cartridge_assembly_use_case import (
        CartridgeAssemblyUseCase,
    )
    from src.core.use_cases.catalog_stewardship.epoch_release_use_case import (
        EpochReleaseUseCase,
    )
    from src.core.use_cases.catalog_stewardship.precedent_and_canary_use_case import (
        PrecedentAndCanaryUseCase,
    )
    from src.core.use_cases.catalog_stewardship.safety_standards_use_case import (
        SafetyStandardsUseCase,
    )

    otel_provider = configure_otel_tracer_provider(service_name="canary-eval-job")
    app_env = os.getenv("APP_ENV", "").strip()
    in_cloud = is_cloud_environment(app_env)
    if in_cloud:
        validate_required_cloud_workload_env("canaryEvalJob", os.environ, app_env=app_env)
    pool_dsn = os.getenv("DATABASE_POOL_DSN", "").strip()
    ports = dict(injected_ports or {})
    db_handle: Any = None
    blob_client: Any = None
    azure_cred: Any = None
    emb_provider: Any = None

    try:
        blob_vault, blob_client, azure_cred = _open_worker_blob_vault(
            app_env=app_env,
            worker_label="canary_eval_worker",
            blob_vault_override=blob_vault_override or ports.get("blob_vault"),
            allow_holdout_sas=True,
        )
        if azure_cred is None and in_cloud:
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
        if pool_dsn:
            db_handle = create_pgbouncer_transaction_pool(pool_dsn, role="canary_eval_worker")
            await db_handle.open(wait=True)
        elif in_cloud and not ports:
            raise RuntimeError(
                "DATABASE_POOL_DSN is mandatory for canary_eval_worker in cloud runtime."
            )

        oracle_parser = ports.get("oracle_parser") or ports.get("ground_truth_port")
        if oracle_parser is None:
            eff_cart_dir = (
                cartridge_dir_override
                or ports.get("cartridge_dir")
                or _discover_registered_cartridge_dir()
            )
            oracle_parser = await load_airlocked_parser_from_blob_or_local(
                blob_vault,
                cartridge_dir=eff_cart_dir,
                evaluation_mode="RELEASE_GATE",
                require_blob=(in_cloud or cartridge_dir_override is not None),
                dev55_blob_name=dev55_blob_name,
                holdout30_blob_name=holdout30_blob_name,
            )

        epoch_slug = os.getenv("CARTRIDGE_SLUG", "CATALOG").strip().upper() or "CATALOG"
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

        canary_uc = ports.get("precedent_and_canary_use_case") or ports.get(
            "supply_precedent_and_canary_service"
        )
        if canary_uc is None:
            from src.adapters.driven.tenant_governance.pg_tenant_governance_repository import (
                AzureArmSupplyJobStartAdapter,
            )

            arm_tok = (
                _build_azure_bearer_token_provider(
                    azure_cred, scope="https://management.azure.com/.default"
                )
                if azure_cred is not None
                else None
            )
            canary_job_wakeup = ports.get("job_wakeup") or ports.get(
                "job_wakeup_port"
            ) or AzureArmSupplyJobStartAdapter(bearer_token_provider=arm_tok)
            canary_pack_holder: list[Any] = []
            if db_handle:
                from src.adapters.driven.normative_packs.pg_layered_normative_pack_adapter import (
                    PgLayeredNormativeStandardsPackAdapter,
                    PostgresNormativePackReleaseRepository,
                )

                canary_rel_repo = PostgresNormativePackReleaseRepository(db_handle)
                canary_loop = asyncio.get_running_loop()
                pack_loader = PgLayeredNormativeStandardsPackAdapter(
                    release_repo=canary_rel_repo,
                    tenant_pack_pin_resolver=(
                        ports.get("tenant_pack_pin_resolver")
                        or _make_pg_tenant_pack_pin_resolver(
                            db_handle,
                            canary_loop,
                            canary_pack_holder,
                            release_repo=canary_rel_repo,
                        )
                    ),
                    owner_loop=canary_loop,
                )
            else:
                pack_loader = JsonNormativeStandardsPackAdapter(
                    tenant_pack_pin_resolver=ports.get("tenant_pack_pin_resolver"),
                )
            canary_pack_holder.append(pack_loader)
            if db_handle:
                worm_notary = ports.get("worm_notary") or PostgresWormGovernanceNotaryAdapter(
                    db_handle,
                    app_env=app_env,
                    key_role_scope="CANARY_HOLDOUT_VERIFIER",
                )
                compiler_repo = ports.get("compiler_repo") or PostgresCatalogCompilerRepositoryAdapter(
                    db_handle, blob_vault=blob_vault
                )
                rule_graph = ports.get("rule_graph") or PostgresRecursiveCteRuleGraphAdapter(
                    db_handle, worm_notary=worm_notary
                )
                template_repo = ports.get("template_repo") or PostgresProposalTemplateRepositoryAdapter(
                    db_handle, blob_vault, worm_notary
                )
                safety_repo = ports.get("safety_repo") or PostgresSafetyCompilerRepositoryAdapter(
                    db_handle, blob_vault=blob_vault, worm_notary=worm_notary
                )
                epoch_repo = ports.get("epoch_repo") or PostgresEpochReleaseRepositoryAdapter(
                    db_handle, worm_notary=worm_notary
                )
                precedent_repo = (
                    ports.get("precedent_repo")
                    or ports.get("canary_repo")
                    or PostgresPrecedentCanaryRepositoryAdapter(
                        db_handle, worm_notary=worm_notary
                    )
                )
                model_router = ports.get("model_router") or AzureFoundryIndiaModelRouterAdapter(
                    pg_pool=db_handle, embedding_transport=emb_transport
                )
                bundle_archive_canary = CartridgeBundleArchiveAdapter(
                    app_env=app_env,
                    signing_seed_hex=_resolve_bundle_signing_seed_hex(role_scope="CANARY_VERIFIER"),
                    blob_vault=blob_vault,
                )
                cartridge_assembly_canary = CartridgeAssemblyUseCase(
                    bundle_archive=bundle_archive_canary,
                    epoch_repo=epoch_repo,
                    worm_notary=worm_notary,
                )
                safety_uc = ports.get("safety_use_case") or SafetyStandardsUseCase(
                    safety_repo=safety_repo,
                    compiler_repo=compiler_repo,
                    normative_pack_port=pack_loader,
                    rule_graph_port=rule_graph,
                    worm_notary=worm_notary,
                )
                epoch_uc = ports.get("epoch_release_use_case") or EpochReleaseUseCase(
                    epoch_repo=epoch_repo,
                    compiler_repo=compiler_repo,
                    template_repo=template_repo,
                    safety_use_case=safety_uc,
                    normative_pack_port=pack_loader,
                    worm_notary=worm_notary,
                    embedding_provider=emb_provider,
                    model_router=model_router,
                    canary_repo=precedent_repo,
                    cartridge_assembly_use_case=cartridge_assembly_canary,
                    allow_placeholder_bundle_seal=_placeholder_bundle_seal_allowed(),
                    default_epoch_prefix=f"EPOCH-{epoch_slug}",
                )
                _canary_mod = importlib.import_module(
                    "src.adapters.driving.workers.canary_eval_worker"
                )
                RealOracleCanaryWorkerExecutor = _canary_mod.RealOracleCanaryWorkerExecutor
                canary_worker_port = ports.get(
                    "canary_worker_port"
                ) or RealOracleCanaryWorkerExecutor(
                    ground_truth_port=oracle_parser,
                    cluster_predictor=ports.get("cluster_predictor")
                    or _default_canary_cluster_predictor,
                    blob_vault=blob_vault,
                    worm_notary=worm_notary,
                )
                canary_uc = PrecedentAndCanaryUseCase(
                    normative_pack_port=pack_loader,
                    canary_repo=precedent_repo,
                    compiler_repo=compiler_repo,
                    blob_vault=blob_vault,
                    worm_notary=worm_notary,
                    epoch_release_use_case=epoch_uc,
                    safety_use_case=safety_uc,
                    ground_truth_port=oracle_parser,
                    canary_worker_port=canary_worker_port,
                    job_wakeup=canary_job_wakeup,
                    is_cloud_runtime=in_cloud,
                )
            else:
                _canary_mod = importlib.import_module(
                    "src.adapters.driving.workers.canary_eval_worker"
                )
                RealOracleCanaryWorkerExecutor = _canary_mod.RealOracleCanaryWorkerExecutor
                worm_notary = ports.get("worm_notary")
                canary_worker_port = ports.get(
                    "canary_worker_port"
                ) or RealOracleCanaryWorkerExecutor(
                    ground_truth_port=oracle_parser,
                    cluster_predictor=ports.get("cluster_predictor")
                    or _default_canary_cluster_predictor,
                    blob_vault=blob_vault,
                    worm_notary=worm_notary,
                )
                canary_uc = PrecedentAndCanaryUseCase(
                    normative_pack_port=pack_loader,
                    canary_repo=ports.get("precedent_repo") or ports.get("canary_repo"),
                    compiler_repo=ports.get("compiler_repo"),
                    blob_vault=blob_vault,
                    worm_notary=worm_notary,
                    epoch_release_use_case=ports.get("epoch_release_use_case"),
                    safety_use_case=ports.get("safety_use_case"),
                    ground_truth_port=oracle_parser,
                    canary_worker_port=canary_worker_port,
                    job_wakeup=canary_job_wakeup,
                    is_cloud_runtime=in_cloud,
                )

        receipt = await canary_uc.evaluate_candidate_build_against_airlocked_holdout(
            tenant_id,
            candidate_build_id=candidate_build_id,
            canary_mode=canary_mode,
            is_emergency_hotfix=is_emergency_hotfix,
            hotfix_target_family=hotfix_target_family,
            simulated_candidate_regression_bps=simulated_candidate_regression_bps,
            allow_airlocked_worker_execution=True,
            oracle_parser_override=oracle_parser,
        )
        return asdict(receipt)
    finally:
        flush_and_shutdown_otel_before_job_exit(otel_provider)
        emb_client = getattr(emb_provider, "_client", None)
        if emb_client is not None:
            close_emb = getattr(emb_client, "aclose", None)
            if callable(close_emb):
                await close_emb()
        if db_handle:
            await db_handle.close()
        if blob_client:
            await blob_client.close()
        if azure_cred:
            await azure_cred.close()


async def run_demand_uat_worker_once(tenant_id: UUID) -> tuple[Any, ...]:
    """Composition-root factory draining queued `042` Demand UAT airlock requests inside `canary_eval_worker`."""
    from src.adapters.driven.catalog_stewardship.pg_supply_governance_and_brake_repository import (
        PgSupplyCompilationBrakeRepository,
    )
    from src.adapters.driven.db.pg_pool import create_pgbouncer_transaction_pool
    from src.adapters.driven.ground_truth_parser.reference_offer_docx_parser import (
        load_airlocked_parser_from_blob_or_local,
    )
    from src.adapters.driven.security.pg_worm_notary_adapter import (
        PostgresWormGovernanceNotaryAdapter,
    )
    from src.adapters.driven.state_store.postgres_demand_calibration_repository import (
        PostgresDemandCalibrationRepository,
    )
    from src.adapters.driven.state_store.postgres_demand_uat_airlock_repository import (
        PostgresDemandUatAirlockRepository,
    )
    from src.adapters.driven.state_store.postgres_demand_uat_safety_overlay_repository import (
        PostgresDemandUatSafetyOverlayRepository,
    )
    from src.adapters.driving.web_api.auth_entra_oidc import is_cloud_environment

    _canary_mod = importlib.import_module("src.adapters.driving.workers.canary_eval_worker")
    drain_demand_uat_requests_once = _canary_mod.drain_demand_uat_requests_once

    app_env = os.getenv("APP_ENV", "").strip()
    in_cloud = is_cloud_environment(app_env)
    if in_cloud:
        validate_required_cloud_workload_env("canaryEvalJob", os.environ, app_env=app_env)
    pool_dsn = os.getenv("DATABASE_POOL_DSN", "").strip()
    if not pool_dsn:
        if in_cloud:
            raise RuntimeError(
                "DATABASE_POOL_DSN is mandatory for demand_uat mode in cloud runtime."
            )
        return ()

    db_handle = create_pgbouncer_transaction_pool(pool_dsn, role="canary_eval_worker")
    await db_handle.open(wait=True)
    blob_client: Any = None
    azure_cred: Any = None
    try:
        blob_vault, blob_client, azure_cred = _open_worker_blob_vault(
            app_env=app_env,
            worker_label="canary_eval_worker_demand_uat",
            allow_holdout_sas=True,
        )
        oracle_parser = await load_airlocked_parser_from_blob_or_local(
            blob_vault,
            cartridge_dir=_discover_registered_cartridge_dir(),
            evaluation_mode="RELEASE_GATE",
            require_blob=in_cloud,
            tenant_id=tenant_id,
        )
        worm_notary = PostgresWormGovernanceNotaryAdapter(
            db_handle,
            app_env=app_env,
            key_role_scope="CANARY_HOLDOUT_VERIFIER",
        )
        calibration_repo = PostgresDemandCalibrationRepository(db_handle)
        uat_airlock_repo = PostgresDemandUatAirlockRepository(
            db_handle,
            canary_pool=db_handle,
            calibration_repo=calibration_repo,
        )
        overlay_repo = PostgresDemandUatSafetyOverlayRepository(db_handle)
        from src.adapters.driven.cartridge_store.postgres_tenant_cartridge_registry_adapter import (
            PostgresTenantCartridgeRegistryAdapter,
        )

        pg_cartridge = PostgresTenantCartridgeRegistryAdapter(db_handle)
        try:
            await pg_cartridge.hydrate_tenant_epoch_async(tenant_id)
            bound_cartridge: Any = pg_cartridge.for_tenant(tenant_id)
        except LookupError:
            bound_cartridge = None
        return await drain_demand_uat_requests_once(
            tenant_id=tenant_id,
            uat_airlock_repo=uat_airlock_repo,
            ground_truth_port=oracle_parser,
            worm_notary=worm_notary,
            overlay_repo=overlay_repo,
            calibration_repo=calibration_repo,
            blob_vault=blob_vault,
            cluster_predictor=_build_independent_canary_cluster_predictor(bound_cartridge),
            prose_evaluator=_evaluate_demand_uat_prose_gate,
        )
    finally:
        if blob_client:
            await blob_client.close()
        if azure_cred:
            await azure_cred.close()
        await db_handle.close()

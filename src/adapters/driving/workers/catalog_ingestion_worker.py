"""Scale-to-Zero Fenced Queue Drain-Until-Empty Worker (`catalog_ingestion_worker.py` — CA-03).

Coordinates (`RULE-03`):
- [Row 5: System of Compliance + Row 6: Ephemeral Scratchpad x Col 4: Ephemeral ACA Event-Driven Job (`minExecutions: 0`)]
- Is It a Sidecar?: HYBRID (`Col 4` ephemeral run-to-completion container woken from `0` replicas by KEDA `postgresql`,
  executing `< 5 ms` DB lease transactions with `0` connections held across slow step I/O).
"""

from __future__ import annotations

import argparse
import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
import os
import socket
import sys
import time
from typing import Any, TextIO
from uuid import UUID

from src.adapters.driving.connectors.external_discovery_connectors import (
    poll_and_stage_discovery_connectors,
)
from src.adapters.driving.workers.ingestion_drain_handlers import (
    OpticalExtractionDrainReport,
    PreemptionSignalTrap,
    QuarantineSasVerificationReport,
    drain_optical_extractions_once as _drain_optical_extractions_with_hooks,
    drain_quarantine_sas_verifications_once,
    parse_claim_check_uri,
    resolve_port_method,
)
from src.bootstrap.container import (
    build_runtime_coordinate_extractor,
    create_ingestion_worker_runtime,
    extract_otel_job_parent_context,
    flush_worker_otel,
    get_optical_normalizer_hooks,
    run_corpus_triage_pass_helper,
)
from src.bootstrap.runtime_env_contract import validate_required_cloud_workload_env
from src.core.contexts.catalog_stewardship.ingestion.upload_contracts import ReExtractMode
from src.core.contexts.platform_operations.fenced_job_lease_policy import (
    BatchExecutionMode,
    FencedJobRecord,
    LeaseFencePolicy,
    SimulatedJobBehavior,
    StaleLeaseFencedError,
    StepWallCeilingExceededError,
)
from src.core.contexts.platform_operations.finops_calculator import FinOpsLifecycleCohort
from src.core.ports.driven.fenced_job_queue_ports import PlatformFencedJobQueuePort
from src.core.ports.driven.optical_extraction_ports import (
    CatalogCoordinateExtractorPort,
    OpticalExtractionRepositoryPort,
)
from src.core.ports.driven.pdf_sandbox_ports import SandboxedMediaParserPort
from src.core.ports.driven.platform_vault_finops_worm_ports import (
    CatalogBlobVaultPort,
    FinOpsTelemetryPort,
)
from src.core.shared_kernel.runtime_environment import evaluate_is_cloud_environment
from src.core.shared_kernel.telemetry_context import parse_or_mint_w3c_trace_ids

StepIoHandler = Callable[[FencedJobRecord, int], Awaitable[dict[str, Any]]]


def has_azure_doc_intelligence_key_configured() -> bool:
    """Checks whether local developer API key override (`AZURE_DOC_INTELLIGENCE_KEY` / `AZURE_DI_KEY`) is set."""
    return bool(
        (os.environ.get("AZURE_DOC_INTELLIGENCE_KEY") or os.environ.get("AZURE_DI_KEY") or "").strip()
    )


@dataclass(frozen=True, slots=True)
class WorkerDrainReport:
    """Summary returned after a `--drain-and-exit` execution pass."""

    worker_id: str
    claimed_count: int
    succeeded_count: int
    retried_or_dead_letter_count: int
    stale_fenced_abort_count: int
    preempted_early: bool
    otel_flushed_ok: bool
    last_w3c_trace_id: str | None


async def _default_rehearsal_step_io(
    job: FencedJobRecord,
    unit_number: int,
    *,
    step_delay_seconds: float,
) -> dict[str, Any]:
    """Default zero-cloud-spend unit step used for heartbeat rehearsal batches."""
    if step_delay_seconds > 0:
        await asyncio.sleep(step_delay_seconds)

    if (
        job.simulated_behavior == SimulatedJobBehavior.TRANSIENT_FAIL_ONCE.value
        and job.attempt_count == 1
        and unit_number == 1
    ):
        raise RuntimeError("SIMULATED_TRANSIENT_WORKER_STALL_ATTEMPT_1")

    if job.simulated_behavior == SimulatedJobBehavior.POISON_FAIL_ALWAYS.value:
        raise RuntimeError(f"SIMULATED_CORRUPT_POISON_INPUT_ATTEMPT_{job.attempt_count}")

    return {
        "unit_number": unit_number,
        "verified_sha256_prefix": job.file_sha256[:12],
    }


async def process_single_claimed_job(
    queue_port: PlatformFencedJobQueuePort,
    job: FencedJobRecord,
    *,
    policy: LeaseFencePolicy = LeaseFencePolicy(),
    step_delay_seconds: float = 0.0,
    step_io_handler: StepIoHandler | None = None,
    preemption_trap: PreemptionSignalTrap | None = None,
    simulated_step_elapsed_seconds: int = 0,
) -> str:
    """Executes one claimed job across `1..total_units` with pre-I/O fencing + sliding `+90s` renewal."""
    tenant_uuid = UUID(job.tenant_id)
    job_uuid = UUID(job.job_id)
    otel_tok = None
    if "opentelemetry" in sys.modules or os.getenv("APPLICATIONINSIGHTS_CONNECTION_STRING"):
        otel_ctx = extract_otel_job_parent_context(job.w3c_traceparent)
        if otel_ctx is not None:
            try:
                from opentelemetry import context as otel_context

                otel_tok = otel_context.attach(otel_ctx)
            except Exception:
                otel_tok = None
    else:
        _ = parse_or_mint_w3c_trace_ids(job.w3c_traceparent)

    from src.core.shared_kernel.workflow_trace_contracts import (
        TracePropagationContext,
        bind_active_trace_context,
        format_w3c_traceparent,
        mint_random_span_id,
        mint_random_trace_id,
        parse_w3c_traceparent,
        reset_active_trace_context,
    )

    parsed_tp = parse_w3c_traceparent(job.w3c_traceparent)
    t_id, p_sid, sampled = parsed_tp if parsed_tp is not None else (mint_random_trace_id(), None, True)
    s_id = mint_random_span_id()
    trace_tok = bind_active_trace_context(
        TracePropagationContext(
            w3c_traceparent=format_w3c_traceparent(t_id, s_id, sampled=sampled),
            w3c_trace_id=t_id,
            w3c_span_id=s_id,
            parent_span_id=p_sid,
            ui_action_id="worker.supply_ingestion",
            tenant_id=tenant_uuid,
        )
    )

    start_unit = max(1, job.completed_units + 1)
    total_units = max(1, job.total_units)
    last_step_meta: dict[str, Any] = {}

    try:
        for unit_idx in range(start_unit, total_units + 1):
            if preemption_trap is not None and preemption_trap.preempt_requested:
                return "PREEMPTED"

            step_t0 = time.monotonic()
            await queue_port.assert_and_renew_lease_fence(
                tenant_uuid,
                job_id=job_uuid,
                lease_token=job.lease_token,
                step_elapsed_seconds=simulated_step_elapsed_seconds,
                completed_units=None,
                policy=policy,
            )

            handler = step_io_handler or (
                lambda j, u: _default_rehearsal_step_io(
                    j, u, step_delay_seconds=step_delay_seconds
                )
            )
            last_step_meta = await asyncio.wait_for(
                handler(job, unit_idx),
                timeout=int(policy.per_http_call_timeout_seconds),
            )

            measured_elapsed = max(simulated_step_elapsed_seconds, int(time.monotonic() - step_t0))
            if unit_idx < total_units:
                await queue_port.assert_and_renew_lease_fence(
                    tenant_uuid,
                    job_id=job_uuid,
                    lease_token=job.lease_token,
                    step_elapsed_seconds=measured_elapsed,
                    completed_units=unit_idx,
                    policy=policy,
                )

        await queue_port.complete_fenced_job(
            tenant_uuid,
            job_id=job_uuid,
            lease_token=job.lease_token,
            completed_units=total_units,
            result_summary={
                "worker_owner": job.lease_owner or "worker",
                "final_lease_token": job.lease_token,
                "attempts_used": job.attempt_count,
                "units_completed": total_units,
                "last_unit": last_step_meta,
            },
        )
        return "SUCCEEDED"

    except StaleLeaseFencedError:
        return "FENCED_ABORTED"
    except StepWallCeilingExceededError as wall_exc:
        try:
            await queue_port.record_fenced_job_failure(
                tenant_uuid,
                job_id=job_uuid,
                lease_token=job.lease_token,
                error_code=f"STEP_WALL_TIMEOUT:{wall_exc}",
            )
        except StaleLeaseFencedError:
            return "FENCED_ABORTED"
        return "FAILED_RECORDED"
    except Exception as exc:
        try:
            await queue_port.record_fenced_job_failure(
                tenant_uuid,
                job_id=job_uuid,
                lease_token=job.lease_token,
                error_code=f"{type(exc).__name__}:{exc}",
            )
        except StaleLeaseFencedError:
            return "FENCED_ABORTED"
        return "FAILED_RECORDED"
    finally:
        reset_active_trace_context(trace_tok)
        if otel_tok is not None:
            try:
                from opentelemetry import context as otel_context

                otel_context.detach(otel_tok)
            except Exception:
                pass


async def drain_fenced_queue_once(
    queue_port: PlatformFencedJobQueuePort,
    *,
    tenant_ids: tuple[UUID, ...] = (),
    worker_id: str | None = None,
    batch_id_filter: UUID | None = None,
    execution_mode_filter: BatchExecutionMode | None = None,
    policy: LeaseFencePolicy = LeaseFencePolicy(),
    step_delay_seconds: float = 0.0,
    step_io_handler: StepIoHandler | None = None,
    preemption_trap: PreemptionSignalTrap | None = None,
    otel_provider: Any = None,
    flush_otel_on_exit: bool = True,
    fallback_stream: TextIO | None = None,
    max_jobs_cap: int = 500,
) -> WorkerDrainReport:
    """Drains all claimable jobs across `tenant_ids` until empty (or preempted by `SIGTERM`), then flushes OTel."""
    resolved_worker = worker_id or f"worker-{socket.gethostname()}-{os.getpid()}"
    eff_tenant_ids = tenant_ids
    if not eff_tenant_ids:
        eff_tenant_ids = tuple(await queue_port.list_active_tenant_ids())

    claimed = 0
    succeeded = 0
    failed = 0
    fenced_aborts = 0
    last_trace_id: str | None = None
    preempted = False

    try:
        while claimed < max_jobs_cap and eff_tenant_ids:
            if preemption_trap is not None and preemption_trap.preempt_requested:
                preempted = True
                break

            claimed_in_round = False
            for tid in eff_tenant_ids:
                if preemption_trap is not None and preemption_trap.preempt_requested:
                    preempted = True
                    break

                job = await queue_port.claim_next_fenced_job(
                    tid,
                    worker_id=resolved_worker,
                    lease_ttl_seconds=policy.lease_ttl_seconds,
                    batch_id_filter=batch_id_filter,
                    execution_mode_filter=execution_mode_filter,
                )
                if job is None:
                    continue

                claimed_in_round = True
                claimed += 1
                _, trace_id, _ = parse_or_mint_w3c_trace_ids(job.w3c_traceparent)
                last_trace_id = trace_id

                outcome = await process_single_claimed_job(
                    queue_port,
                    job,
                    policy=policy,
                    step_delay_seconds=step_delay_seconds,
                    step_io_handler=step_io_handler,
                    preemption_trap=preemption_trap,
                )
                if outcome == "SUCCEEDED":
                    succeeded += 1
                elif outcome == "FAILED_RECORDED":
                    failed += 1
                elif outcome == "FENCED_ABORTED":
                    fenced_aborts += 1
                elif outcome == "PREEMPTED":
                    preempted = True
                    break

            if preempted or not claimed_in_round:
                break
    finally:
        flushed_ok = True
        if flush_otel_on_exit:
            flushed_ok = flush_worker_otel(
                otel_provider,
                timeout_millis=2500,
                w3c_trace_id=last_trace_id,
                jobs_processed=claimed,
                fallback_stream=fallback_stream,
            )

    return WorkerDrainReport(
        worker_id=resolved_worker,
        claimed_count=claimed,
        succeeded_count=succeeded,
        retried_or_dead_letter_count=failed,
        stale_fenced_abort_count=fenced_aborts,
        preempted_early=preempted,
        otel_flushed_ok=flushed_ok,
        last_w3c_trace_id=last_trace_id,
    )


async def drain_optical_extractions_once(
    optical_repo: OpticalExtractionRepositoryPort,
    blob_vault: CatalogBlobVaultPort,
    sandbox_parser: SandboxedMediaParserPort,
    coord_extractor: CatalogCoordinateExtractorPort,
    finops_port: FinOpsTelemetryPort,
    *,
    normalizer_hooks: tuple[int, Callable[..., Any]] | None = None,
    tenant_ids: tuple[UUID, ...] = (),
    worker_id: str | None = None,
    batch_id_filter: UUID | None = None,
    artifact_id_filter: UUID | None = None,
    batch_cap_micro_inr: int | None = None,
    lifecycle_cohort: FinOpsLifecycleCohort = FinOpsLifecycleCohort.SUPPLY_COLD_START_SEED,
    lease_ttl_seconds: int | None = None,
    preemption_trap: PreemptionSignalTrap | None = None,
    max_jobs_cap: int = 250,
) -> OpticalExtractionDrainReport:
    """Entrypoint wrapper binding default normalizer hooks from the composition root."""
    eff_hooks = normalizer_hooks if normalizer_hooks is not None else get_optical_normalizer_hooks()
    return await _drain_optical_extractions_with_hooks(
        optical_repo,
        blob_vault,
        sandbox_parser,
        coord_extractor,
        finops_port,
        normalizer_hooks=eff_hooks,
        tenant_ids=tenant_ids,
        worker_id=worker_id,
        batch_id_filter=batch_id_filter,
        artifact_id_filter=artifact_id_filter,
        batch_cap_micro_inr=batch_cap_micro_inr,
        lifecycle_cohort=lifecycle_cohort,
        lease_ttl_seconds=lease_ttl_seconds,
        preemption_trap=preemption_trap,
        max_jobs_cap=max_jobs_cap,
    )


async def _run_cli_async(args: argparse.Namespace) -> int:
    app_env = os.getenv("APP_ENV", "").strip()
    validate_required_cloud_workload_env("supplyIngestionJob", os.environ, app_env=app_env)
    is_cloud = evaluate_is_cloud_environment(os.environ, app_env_override=app_env)
    dsn = os.getenv("DATABASE_POOL_DSN", "").strip()
    if not dsn:
        if is_cloud:
            raise RuntimeError(
                "FATAL_CLOUD_CONFIG_MISSING: DATABASE_POOL_DSN is required for supplyIngestionJob in cloud runtime."
            )
        print(
            "[catalog_ingestion_worker] DATABASE_POOL_DSN is empty; exiting cleanly (0 work).",
            flush=True,
        )
        return 0

    trap = PreemptionSignalTrap()
    trap.install_posix_handlers()
    runtime = await create_ingestion_worker_runtime(dsn=dsn, app_env=app_env)
    run_triage = bool(args.triage)
    run_poll_d3 = bool(args.poll_discovery_d3)
    explicit_tid_raw = str(args.tenant_id or "").strip()
    explicit_tids: tuple[UUID, ...] = (UUID(explicit_tid_raw),) if explicit_tid_raw else ()

    enqueue_below_rev = max(
        int(args.enqueue_renormalize_below_rev or 0),
        int(os.getenv("SUPPLY_ENQUEUE_RENORMALIZE_BELOW_REV", "0") or 0),
    )
    did_initial_renorm_enqueue = False

    try:
        while True:
            active_tids = (
                explicit_tids
                if explicit_tids
                else tuple(await runtime.fenced_queue_port.list_active_tenant_ids())
            )
            brake_repo = getattr(runtime, "brake_repo", None)
            if brake_repo is not None and active_tids:
                unbraked_tids: list[UUID] = []
                for cand_tid in active_tids:
                    brake_state = await brake_repo.get_brake_state_ro_async(tenant_id=cand_tid)
                    if brake_state.brake_engaged:
                        print(
                            f"[catalog_ingestion_worker] tenant={cand_tid} brake_engaged=True "
                            f"reason={brake_state.reason_code}; skipping pass.",
                            flush=True,
                        )
                    else:
                        unbraked_tids.append(cand_tid)
                active_tids = tuple(unbraked_tids)
            is_final_pass = bool(
                args.drain_and_exit or args.watch_interval_sec <= 0 or trap.preempt_requested
            )

            if not active_tids:
                if is_final_pass:
                    break
                await asyncio.sleep(max(1, int(args.watch_interval_sec)))
                continue

            if enqueue_below_rev > 0 and not did_initial_renorm_enqueue:
                did_initial_renorm_enqueue = True
                enqueue_fn = resolve_port_method(
                    runtime.optical_extraction_repo,
                    "enqueue_optical_extraction",
                    "enqueue_stage_w4_extraction",
                )
                for tid_enq in active_tids:
                    enq_cnt = await enqueue_fn(
                        tenant_id=tid_enq,
                        reextract_mode=ReExtractMode.RENORMALIZE_FROM_RAW_CACHE,
                        wake_keda_background=True,
                        only_below_algo_rev=enqueue_below_rev,
                    )
                    print(
                        f"[catalog_ingestion_worker:renorm-enqueue] tenant={tid_enq} "
                        f"below_algo_rev={enqueue_below_rev} enqueued_jobs={enq_cnt}",
                        flush=True,
                    )

            isolated_d3_only = bool(run_poll_d3 and not run_triage and enqueue_below_rev <= 0)

            if not isolated_d3_only:
                try:
                    sas_rep = await drain_quarantine_sas_verifications_once(
                        runtime.catalog_ingestion_repo,
                        runtime.quarantine_vault,
                        tenant_ids=active_tids,
                        preemption_trap=trap,
                    )
                    if sas_rep.claimed_count > 0:
                        print(
                            f"[catalog_ingestion_worker:sas] claimed={sas_rep.claimed_count} "
                            f"verified={sas_rep.verified_w2_count} quarantined={sas_rep.quarantined_mismatch_count}",
                            flush=True,
                        )
                except Exception as sas_exc:
                    print(f"[catalog_ingestion_worker:sas] error: {sas_exc}", file=sys.stderr, flush=True)
                    if is_cloud:
                        raise

                try:
                    if runtime.coord_extractor is None:
                        runtime.coord_extractor = build_runtime_coordinate_extractor(app_env=app_env)
                    opt_rep = await drain_optical_extractions_once(
                        runtime.optical_extraction_repo,
                        runtime.blob_vault,
                        runtime.sandbox_parser,
                        runtime.coord_extractor,
                        runtime.finops_port,
                        tenant_ids=active_tids,
                        preemption_trap=trap,
                    )
                    if opt_rep.claimed_jobs_count > 0:
                        print(
                            f"[catalog_ingestion_worker:optical] claimed={opt_rep.claimed_jobs_count} "
                            f"completed={opt_rep.completed_jobs_count} halted={opt_rep.halted_jobs_count} "
                            f"billed_pages={opt_rep.billed_pages_count} cache_hits={opt_rep.cache_hit_pages_count} "
                            f"renormalized_pages={opt_rep.renormalized_pages_count} "
                            f"billed_micro_inr={opt_rep.billed_micro_inr} avoided_micro_inr={opt_rep.avoided_micro_inr}",
                            flush=True,
                        )
                except Exception as opt_exc:
                    print(
                        f"[catalog_ingestion_worker:optical] error: {opt_exc}",
                        file=sys.stderr,
                        flush=True,
                    )
                    if is_cloud:
                        raise

            if run_triage or not isolated_d3_only:
                try:
                    for tid_tr in active_tids:
                        if trap.preempt_requested:
                            break
                        if not run_triage:
                            queued_triaging = await runtime.count_queued_triage_jobs_fn(tid_tr)
                            if queued_triaging <= 0:
                                continue

                        total_eval = 0
                        total_green = 0
                        total_amber = 0
                        total_clusters = 0
                        total_stp = 0
                        last_outbox = 0
                        while not trap.preempt_requested:
                            tr_rep = await run_corpus_triage_pass_helper(
                                runtime.corpus_triage_repo,
                                runtime.triage_agent,
                                tenant_id=tid_tr,
                                barrier_repo=runtime.cohort_barrier_repo,
                                max_items=100,
                            )
                            total_eval += tr_rep.evaluated_count
                            total_green += tr_rep.green_auto_staged_count
                            total_amber += tr_rep.amber_parked_count
                            total_clusters += tr_rep.overlap_cluster_count
                            total_stp += tr_rep.stp_committed_count
                            last_outbox = tr_rep.outbox_rows_emitted_count
                            if tr_rep.evaluated_count < 100:
                                break
                        if run_triage or total_eval > 0:
                            print(
                                f"[catalog_ingestion_worker:triage] tenant={tid_tr} "
                                f"adapter={runtime.triage_agent.adapter_name} "
                                f"evaluated={total_eval} green={total_green} "
                                f"amber={total_amber} clusters={total_clusters} "
                                f"stp={total_stp} outbox={last_outbox}",
                                flush=True,
                            )
                except Exception as tr_exc:
                    print(f"[catalog_ingestion_worker:triage] error: {tr_exc}", file=sys.stderr, flush=True)
                    if is_cloud:
                        raise

            if run_poll_d3:
                try:
                    for tid_d3 in active_tids:
                        d3_rep = await poll_and_stage_discovery_connectors(
                            runtime.source_discovery_repo,
                            runtime.discovery_adapters,
                            tenant_id=tid_d3,
                        )
                        err_part = f" errors={list(d3_rep.errors)}" if d3_rep.errors else ""
                        print(
                            f"[catalog_ingestion_worker:d3] tenant={tid_d3} connectors={d3_rep.connectors_polled_count} "
                            f"observed={d3_rep.observed_count} ready={d3_rep.ready_count} "
                            f"draft={d3_rep.flagged_draft_count} cooling={d3_rep.cooling_down_count} "
                            f"ignored={d3_rep.ignored_os_noise_count}{err_part}",
                            flush=True,
                        )
                except Exception as d3_exc:
                    print(f"[catalog_ingestion_worker:d3] error: {d3_exc}", file=sys.stderr, flush=True)
                    if is_cloud:
                        raise

            if isolated_d3_only:
                if is_final_pass:
                    break
                await asyncio.sleep(max(1, int(args.watch_interval_sec)))
                continue

            mode_filter = (
                None if args.all_modes else BatchExecutionMode.KEDA_ACA_JOB
            )
            report = await drain_fenced_queue_once(
                runtime.fenced_queue_port,
                tenant_ids=active_tids,
                execution_mode_filter=mode_filter,
                step_delay_seconds=max(0, int(args.step_delay_ms)) / 1000,
                preemption_trap=trap,
                otel_provider=runtime.otel_provider if is_final_pass else None,
                flush_otel_on_exit=is_final_pass,
            )
            if report.claimed_count > 0 or args.drain_and_exit:
                print(
                    f"[catalog_ingestion_worker] worker={report.worker_id} claimed={report.claimed_count} "
                    f"succeeded={report.succeeded_count} retried_or_dlq={report.retried_or_dead_letter_count} "
                    f"fenced={report.stale_fenced_abort_count} preempted={report.preempted_early}",
                    flush=True,
                )

            if is_final_pass or report.preempted_early:
                break

            await asyncio.sleep(max(1, int(args.watch_interval_sec)))
    finally:
        await runtime.aclose()

    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Scale-to-zero fenced Catalog Ingestion & Platform queue worker."
    )
    parser.add_argument(
        "--tenant-id",
        default=os.getenv("INGESTION_TARGET_TENANT_ID", ""),
        help="Optional explicit tenant UUID filter.",
    )
    parser.add_argument(
        "--drain-and-exit",
        action="store_true",
        help="Drain all runnable queue items until empty, flush OTel spans, and exit 0 (KEDA ACA Job mode).",
    )
    parser.add_argument(
        "--watch-interval-sec",
        type=int,
        default=0,
        help="Optional polling interval in whole seconds for local Docker Compose (0 = run once and exit).",
    )
    parser.add_argument(
        "--step-delay-ms",
        type=int,
        default=350,
        help="Per-unit pacing delay in milliseconds for synthetic rehearsal jobs.",
    )
    parser.add_argument(
        "--all-modes",
        action="store_true",
        help="Claim jobs regardless of batch execution_mode (default claims strictly KEDA_ACA_JOB).",
    )
    parser.add_argument(
        "--enqueue-renormalize-below-rev",
        type=int,
        default=0,
        help="When > 0, enqueues all verified PDFs with normalizer_algo_rev < REV for Rs. 0 cache renormalization.",
    )
    parser.add_argument(
        "--triage",
        "--triage-corpus",
        dest="triage",
        action="store_true",
        help="Run lock-free CorpusTriageUseCase + CAS slice staging (0 outbox rows until cohort seal).",
    )
    parser.add_argument(
        "--poll-discovery-d3",
        action="store_true",
        help="Run metadata-only Door D3 external discovery poll (Blob Drop-Zone / SharePoint Graph, Rs. 0 OCR).",
    )
    parsed = parser.parse_args(argv)
    if parsed.watch_interval_sec <= 0:
        parsed.drain_and_exit = True
    return asyncio.run(_run_cli_async(parsed))


__all__ = [
    "OpticalExtractionDrainReport",
    "PreemptionSignalTrap",
    "QuarantineSasVerificationReport",
    "WorkerDrainReport",
    "build_runtime_coordinate_extractor",
    "drain_fenced_queue_once",
    "drain_optical_extractions_once",
    "drain_quarantine_sas_verifications_once",
    "has_azure_doc_intelligence_key_configured",
    "main",
    "parse_claim_check_uri",
    "process_single_claimed_job",
]

if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

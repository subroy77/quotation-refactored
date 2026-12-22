"""Scale-to-Zero Two-Queue Salsa Catalog Compiler Worker (`CA-09.3` / `catalog_compiler_worker`).

Coordinates (`RULE-03`):
- [Row 2: System of Intelligence + Row 3: System of State & Flow x Col 4: Scale-to-Zero ACA Event-Driven Job]
- Is It a Sidecar?: HYBRID (offline asynchronous KEDA/Manual ACA Job draining Queue 1 `SKIP LOCKED` outbox +
  Queue 2 sorted `pg_advisory_xact_lock` family lowering; `0%` coupling to live customer RFQ path, `Rs. 0` idle).
"""

from __future__ import annotations

import argparse
import asyncio
import os
import socket
import sys
from uuid import UUID

from src.adapters.driving.workers.catalog_ingestion_worker import PreemptionSignalTrap
from src.bootstrap.container import (
    create_compiler_worker_runtime,
    extract_otel_job_parent_context,
)
from src.bootstrap.runtime_env_contract import validate_required_cloud_workload_env
from src.core.shared_kernel.runtime_environment import evaluate_is_cloud_environment
from src.core.shared_kernel.telemetry_context import parse_or_mint_w3c_trace_ids
from src.core.shared_kernel.workflow_trace_contracts import (
    TraceDetailLevel,
    TracePropagationContext,
    bind_active_trace_context,
    reset_active_trace_context,
)


async def _run_compiler_cli_async(args: argparse.Namespace) -> int:
    app_env = os.getenv("APP_ENV", "").strip()
    validate_required_cloud_workload_env("supplyCompilerJob", os.environ, app_env=app_env)
    is_cloud = evaluate_is_cloud_environment(os.environ, app_env_override=app_env)
    dsn = os.getenv("DATABASE_POOL_DSN", "").strip()
    if not dsn:
        if is_cloud:
            raise RuntimeError(
                "FATAL_CLOUD_CONFIG_MISSING: DATABASE_POOL_DSN is required for supplyCompilerJob in cloud runtime."
            )
        print(
            "[catalog_compiler_worker] DATABASE_POOL_DSN is empty; exiting cleanly (0 work).",
            flush=True,
        )
        return 0

    trap = PreemptionSignalTrap()
    trap.install_posix_handlers()
    runtime = await create_compiler_worker_runtime(dsn=dsn, app_env=app_env)
    worker_id = f"compiler-{socket.gethostname()}-{os.getpid()}"
    explicit_tid_raw = str(args.tenant_id or "").strip()
    explicit_tids: tuple[UUID, ...] = (UUID(explicit_tid_raw),) if explicit_tid_raw else ()

    try:
        while True:
            active_tids = (
                explicit_tids
                if explicit_tids
                else tuple(await runtime.fenced_queue_port.list_active_tenant_ids())
            )
            is_final_pass = bool(
                args.drain_and_exit or args.watch_interval_sec <= 0 or trap.preempt_requested
            )

            brake_repo = getattr(runtime, "brake_repo", None)
            for tid in active_tids:
                if trap.preempt_requested:
                    break
                if brake_repo is not None:
                    brake_state = await brake_repo.get_brake_state_ro_async(tenant_id=tid)
                    if brake_state.brake_engaged:
                        print(
                            f"[catalog_compiler_worker] tenant={tid} brake_engaged=True "
                            f"reason={brake_state.reason_code}; skipping pass.",
                            flush=True,
                        )
                        continue
                tp_hdr, trace_id, span_id = parse_or_mint_w3c_trace_ids(None)
                trace_tok = bind_active_trace_context(
                    TracePropagationContext(
                        w3c_traceparent=tp_hdr,
                        w3c_trace_id=trace_id,
                        w3c_span_id=span_id,
                        parent_span_id=None,
                        ui_action_id="worker.supply_compiler.drain",
                        tenant_id=tid,
                        actor_oid=None,
                        trace_detail_level=TraceDetailLevel.FULL_DIFFS,
                    )
                )
                otel_tok = None
                try:
                    from opentelemetry import context as otel_context  # type: ignore[import-not-found]

                    otel_ctx = extract_otel_job_parent_context(tp_hdr)
                    if otel_ctx is not None:
                        otel_tok = otel_context.attach(otel_ctx)
                except Exception:
                    otel_tok = None
                try:
                    guild_runs_completed = 0
                    guild_repo = runtime.guild_repo
                    guild_uc = runtime.guild_compilation_use_case
                    if guild_repo is not None and guild_uc is not None:
                        while not trap.preempt_requested:
                            claimed = await guild_repo.claim_next_pending_guild_reanalysis_async(
                                tenant_id=tid,
                                worker_id=worker_id,
                            )
                            if claimed is None:
                                break
                            run_id = UUID(str(claimed["reanalysis_run_id"]))
                            lease_token = int(claimed["lease_token"])
                            meta = claimed.get("meta") if isinstance(claimed.get("meta"), dict) else {}
                            fam_code = str(meta.get("family_code") or "GENERIC").strip().upper()
                            var_key = str(meta.get("variant_partition_key") or "ROOT").strip().upper()
                            try:
                                slice_id = UUID(str(meta["slice_id"]))
                                new_epoch = int(meta.get("new_family_epoch") or 2)
                            except (KeyError, TypeError, ValueError) as bad_row:
                                # A malformed row is marked failed so it is not re-claimed (and
                                # does not crash the job) on every run; the queue keeps draining.
                                print(
                                    f"[catalog_compiler_worker] guild_reanalysis_malformed tenant={tid} "
                                    f"run_id={run_id} error={type(bad_row).__name__}: {bad_row}",
                                    file=sys.stderr,
                                    flush=True,
                                )
                                await guild_repo.complete_guild_reanalysis_async(
                                    tenant_id=tid,
                                    reanalysis_run_id=run_id,
                                    lease_token=lease_token,
                                    succeeded=False,
                                    failure_code=f"MALFORMED_REANALYSIS_ROW:{type(bad_row).__name__}:{str(bad_row)[:64]}",
                                )
                                continue
                            run_tp_raw = str(claimed.get("w3c_traceparent") or "").strip() or tp_hdr
                            run_tp, run_trace_id, run_span_id = parse_or_mint_w3c_trace_ids(
                                run_tp_raw
                            )
                            run_trace_tok = bind_active_trace_context(
                                TracePropagationContext(
                                    w3c_traceparent=run_tp,
                                    w3c_trace_id=run_trace_id,
                                    w3c_span_id=run_span_id,
                                    parent_span_id=span_id,
                                    ui_action_id="worker.supply_compiler.guild_reanalysis",
                                    tenant_id=tid,
                                    actor_oid=None,
                                    trace_detail_level=TraceDetailLevel.FULL_DIFFS,
                                )
                            )
                            run_otel_tok = None
                            try:
                                from opentelemetry import context as otel_context  # type: ignore[import-not-found]

                                run_otel_ctx = extract_otel_job_parent_context(run_tp)
                                if run_otel_ctx is not None:
                                    run_otel_tok = otel_context.attach(run_otel_ctx)
                            except Exception:
                                run_otel_tok = None
                            try:
                                cached_blocks = await guild_repo.load_slice_cached_blocks_for_guild_async(
                                    tenant_id=tid,
                                    slice_id=slice_id,
                                )
                                raw_ext_gen = meta.get("extraction_gen")
                                if raw_ext_gen is None and cached_blocks:
                                    first_blk = cached_blocks[0]
                                    raw_ext_gen = (
                                        first_blk.get("extraction_gen")
                                        if isinstance(first_blk, dict)
                                        else getattr(first_blk, "extraction_gen", None)
                                    )
                                eff_extraction_gen = max(1, int(raw_ext_gen or 1))
                                await guild_uc.execute_or_resume_slice_guild(
                                    tenant_id=tid,
                                    outbox_seq=None,
                                    lease_token=lease_token,
                                    slice_id=slice_id,
                                    extraction_gen=eff_extraction_gen,
                                    family_epoch=new_epoch,
                                    target_family_code=fam_code,
                                    variant_partition_key=var_key,
                                    slice_blocks=cached_blocks,
                                    w3c_traceparent=run_tp,
                                    steward_rationale=(
                                        str(meta.get("reason_note")).strip()
                                        if meta.get("reason_note")
                                        else None
                                    ),
                                )
                                await guild_repo.complete_guild_reanalysis_async(
                                    tenant_id=tid,
                                    reanalysis_run_id=run_id,
                                    lease_token=lease_token,
                                    succeeded=True,
                                )
                                guild_runs_completed += 1
                            except Exception as exc:
                                print(
                                    f"[catalog_compiler_worker] guild_reanalysis_failed tenant={tid} "
                                    f"run_id={run_id} family={fam_code} error={type(exc).__name__}: {exc}",
                                    file=sys.stderr,
                                    flush=True,
                                )
                                await guild_repo.complete_guild_reanalysis_async(
                                    tenant_id=tid,
                                    reanalysis_run_id=run_id,
                                    lease_token=lease_token,
                                    succeeded=False,
                                    failure_code=f"{type(exc).__name__}:{str(exc)[:96]}",
                                )
                                break
                            finally:
                                if run_otel_tok is not None:
                                    try:
                                        from opentelemetry import context as otel_context  # type: ignore[import-not-found]

                                        otel_context.detach(run_otel_tok)
                                    except Exception:
                                        pass
                                reset_active_trace_context(run_trace_tok)

                    report = await runtime.compiler_repo.run_salsa_compiler_drain(
                        tid,
                        extractor_port=runtime.slice_extractor,
                        worker_id=worker_id,
                        bootstrap_from_active_slices_if_empty=bool(args.bootstrap_if_empty),
                        force_reextract_active_slices=bool(args.force_reextract),
                        max_outbox_events=int(args.max_outbox_events),
                    )
                    if (
                        report.dirty_families_lowered > 0
                        or report.outbox_events_claimed > 0
                        or guild_runs_completed > 0
                    ):
                        safety_stats = await runtime.safety_standards_use_case.relower_all_safety_asts(
                            tid
                        )
                        drg_pref_stats = (
                            await runtime.epoch_release_use_case.relower_drg_and_preference_packs(tid)
                        )
                    else:
                        safety_stats = {}
                        drg_pref_stats = {}
                    print(
                        f"[catalog_compiler_worker] tenant={tid} build_id={report.build_id} "
                        f"consumer={report.consumer_group} claimed={report.outbox_events_claimed} "
                        f"applied={report.outbox_events_applied} skipped={report.outbox_events_skipped_idempotent} "
                        f"seeded={report.bootstrap_seeded_slices} lowered={report.dirty_families_lowered} "
                        f"guild_runs={guild_runs_completed} "
                        f"families={report.compiled_family_count} gate_g2={report.gate_g2_verified_count} "
                        f"oem_rows={report.oem_tuple_row_count} red_conflicts={report.open_red_conflict_count} "
                        f"leaf_c2={safety_stats.get('lowered_family_partitions', 0)} "
                        f"unpinned_hydro={safety_stats.get('unpinned_hydrotest_count', 0)} "
                        f"drg_states={drg_pref_stats.get('drg_total_unique_states', 0)} "
                        f"slot_prefs={drg_pref_stats.get('slot_preference_count', 0)}",
                        flush=True,
                    )
                finally:
                    if otel_tok is not None:
                        try:
                            from opentelemetry import context as otel_context  # type: ignore[import-not-found]

                            otel_context.detach(otel_tok)
                        except Exception:
                            pass
                    reset_active_trace_context(trace_tok)

            if is_final_pass:
                break
            await asyncio.sleep(max(1, int(args.watch_interval_sec)))
    finally:
        await runtime.aclose()

    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Scale-to-zero Two-Queue Salsa Catalog Compiler Worker (CA-09)."
    )
    parser.add_argument(
        "--tenant-id",
        default=os.getenv("COMPILER_TARGET_TENANT_ID", ""),
        help="Optional explicit tenant UUID filter.",
    )
    parser.add_argument(
        "--drain-and-exit",
        action="store_true",
        help="Drain all pending outbox & dirty-family queues once, flush OTel spans, and exit 0.",
    )
    parser.add_argument(
        "--watch-interval-sec",
        type=int,
        default=0,
        help="Optional polling interval in whole seconds for local dev (0 = drain once and exit).",
    )
    parser.add_argument(
        "--bootstrap-if-empty",
        action=argparse.BooleanOptionalAction,
        default=True,
        help=(
            "Bootstrap any unextracted ACTIVE slices from supply_source_slices into the rolling build "
            "(on by default; pass --no-bootstrap-if-empty to turn it off)."
        ),
    )
    parser.add_argument(
        "--force-reextract",
        action="store_true",
        default=False,
        help="Re-extract all ACTIVE supply_source_slices and lower affected families in the rolling build.",
    )
    parser.add_argument(
        "--max-outbox-events",
        type=int,
        default=500,
        help="Maximum outbox delta events to claim per tenant pass.",
    )
    parsed = parser.parse_args(argv)
    if parsed.watch_interval_sec <= 0:
        parsed.drain_and_exit = True
    return asyncio.run(_run_compiler_cli_async(parsed))


__all__ = ["main"]

if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

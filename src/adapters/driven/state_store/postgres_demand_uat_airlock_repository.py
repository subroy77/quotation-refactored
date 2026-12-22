"""Single-Mode Chiral PostgreSQL 16 Demand UAT Airlock Repository (`042`).

Coordinates (`RULE-03`):
- [Row 1: System of Record + Row 2: WORM Audit Vault x Col 1: Chiral `FORCE RLS` Adapter]
- Is It a Sidecar?: NO (separates `quotation_app_runtime` enqueue/read operations from
  `quotation_canary_verifier` `FOR UPDATE SKIP LOCKED` claim and WORM aggregate scorecard writes
  over `migrations/042` `demand_uat_evaluation_requests` and `demand_uat_evaluation_runs`).
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from src.adapters.driven.db.pg_pool import (
    tenant_scoped_read_tx,
    tenant_scoped_tx,
)
from src.core.ports.driven.demand_uat_and_calibration_ports import (
    DemandUatAirlockRepositoryPort,
)
from src.core.ports.driven.demand_use_case_extension_ports import (
    DemandUatAndCalibrationReadExtensionPort,
)
from src.core.shared_kernel.demand_pava_calibration_contracts import (
    ExactBpsIsotonicCalibrationMap,
)
from src.core.shared_kernel.demand.demand_uat_airlock_contracts import (
    DemandUatAggregateScorecard,
    DemandUatEvaluationRequest,
    DemandUatExecutionStatus,
    DemandUatRunScope,
)

_SELECT_REQUEST_COLS = """
    request_id, tenant_id, run_scope,
    trim(cartridge_epoch_sha256), trim(calibration_map_sha256), trim(overlay_bundle_sha256),
    requested_by_entra_oid, requested_auth_mode, status,
    azure_job_execution_name, created_at_utc, worker_execution_id, updated_at_utc
"""

_SELECT_RUN_COLS = """
    uat_run_id, request_id, tenant_id, run_scope,
    trim(cartridge_epoch_sha256), trim(calibration_map_sha256), trim(overlay_bundle_sha256),
    dev55_case_count, dev55_w_exact_bps, dev55_w_cone_bps,
    dev55_w_abstain_bps, dev55_weighted_3warrant_bps,
    holdout_case_count, holdout_weighted_3warrant_bps, delta_gen_bps,
    i_safe_passed, i_prose_passed, ppi_prose_lcb95_bps,
    pass_k_rate_bps, calibration_ece_post_bps, multiplicative_gate_passed,
    blocking_reason_codes, dev55_scorecard_detail_blob_uri,
    notary_key_id, notary_key_role_scope, trim(notary_ed25519_sig_hex),
    created_at_utc
"""


def _ensure_utc(raw: Any) -> datetime:
    if isinstance(raw, datetime):
        return raw.replace(tzinfo=timezone.utc) if raw.tzinfo is None else raw
    parsed = datetime.fromisoformat(str(raw))
    return parsed.replace(tzinfo=timezone.utc) if parsed.tzinfo is None else parsed


def _row_to_request(row: tuple[Any, ...]) -> DemandUatEvaluationRequest:
    return DemandUatEvaluationRequest(
        request_id=UUID(str(row[0])),
        tenant_id=UUID(str(row[1])),
        run_scope=DemandUatRunScope(str(row[2])),
        cartridge_epoch_sha256=str(row[3]).strip().lower(),
        calibration_map_sha256=str(row[4]).strip().lower(),
        overlay_bundle_sha256=str(row[5]).strip().lower(),
        requested_by_entra_oid=UUID(str(row[6])),
        requested_auth_mode=str(row[7]),
        status=DemandUatExecutionStatus(str(row[8])),
        azure_job_execution_name=str(row[9]) if row[9] is not None else None,
        created_at_utc=_ensure_utc(row[10]),
        worker_execution_id=str(row[11]) if row[11] is not None else None,
        updated_at_utc=_ensure_utc(row[12]) if row[12] is not None else None,
    )


def _row_to_scorecard(row: tuple[Any, ...]) -> DemandUatAggregateScorecard:
    raw_reasons = row[21] if row[21] is not None else ()
    return DemandUatAggregateScorecard(
        uat_run_id=UUID(str(row[0])),
        request_id=UUID(str(row[1])),
        tenant_id=UUID(str(row[2])),
        run_scope=DemandUatRunScope(str(row[3])),
        cartridge_epoch_sha256=str(row[4]).strip().lower(),
        calibration_map_sha256=str(row[5]).strip().lower(),
        overlay_bundle_sha256=str(row[6]).strip().lower(),
        dev55_case_count=int(row[7]),
        dev55_w_exact_bps=int(row[8]),
        dev55_w_cone_bps=int(row[9]),
        dev55_w_abstain_bps=int(row[10]),
        dev55_weighted_3warrant_bps=int(row[11]),
        holdout_case_count=int(row[12]),
        holdout_weighted_3warrant_bps=int(row[13]) if row[13] is not None else None,
        delta_gen_bps=int(row[14]),
        i_safe_passed=bool(row[15]),
        i_prose_passed=bool(row[16]),
        ppi_prose_lcb95_bps=int(row[17]),
        pass_k_rate_bps=int(row[18]),
        calibration_ece_post_bps=int(row[19]),
        multiplicative_gate_passed=bool(row[20]),
        blocking_reason_codes=tuple(str(c) for c in raw_reasons),
        dev55_scorecard_detail_blob_uri=str(row[22]) if row[22] is not None else None,
        notary_key_id=str(row[23]),
        notary_key_role_scope=str(row[24]),
        notary_ed25519_sig_hex=str(row[25]).strip().lower(),
        created_at_utc=_ensure_utc(row[26]),
    )


class PostgresDemandUatAirlockRepository(
    DemandUatAirlockRepositoryPort,
    DemandUatAndCalibrationReadExtensionPort,
):
    """Chiral PG16 repository enforcing runtime enqueue/read vs canary claim/WORM-write split."""

    def __init__(
        self,
        runtime_pool: Any,
        *,
        canary_pool: Any | None = None,
        calibration_repo: Any | None = None,
    ) -> None:
        if runtime_pool is None:
            raise RuntimeError("PG_POOL_REQUIRED_SINGLE_MODE")
        self._runtime_pool = runtime_pool
        self._canary_pool = canary_pool if canary_pool is not None else runtime_pool
        self._calibration_repo = calibration_repo

    async def list_calibration_maps_ro_async(
        self,
        *,
        tenant_id: UUID,
    ) -> tuple[ExactBpsIsotonicCalibrationMap, ...]:
        if self._calibration_repo is not None:
            return await self._calibration_repo.list_calibration_maps_ro_async(tenant_id=tenant_id)
        from src.adapters.driven.state_store.postgres_demand_calibration_repository import (
            PostgresDemandCalibrationRepository,
        )

        return await PostgresDemandCalibrationRepository(
            self._runtime_pool
        ).list_calibration_maps_ro_async(tenant_id=tenant_id)

    async def enqueue_demand_uat_request_async(
        self,
        *,
        request: DemandUatEvaluationRequest,
    ) -> DemandUatEvaluationRequest:
        if request.tenant_id is None:
            raise PermissionError("TENANT_ID_REQUIRED_FOR_UAT_AND_CALIBRATION")
        async with tenant_scoped_tx(
            self._runtime_pool,
            request.tenant_id,
            db_role="quotation_app_runtime",
        ) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    f"""
                    INSERT INTO public.demand_uat_evaluation_requests (
                        request_id, tenant_id, run_scope,
                        cartridge_epoch_sha256, calibration_map_sha256, overlay_bundle_sha256,
                        requested_by_entra_oid, requested_auth_mode, status,
                        azure_job_execution_name, worker_execution_id,
                        created_at_utc, updated_at_utc
                    ) VALUES (
                        %s, %s, %s,
                        %s, %s, %s,
                        %s, %s, %s,
                        %s, %s,
                        %s, COALESCE(%s, %s)
                    )
                    RETURNING {_SELECT_REQUEST_COLS}
                    """,
                    (
                        str(request.request_id),
                        str(request.tenant_id),
                        request.run_scope.value,
                        request.cartridge_epoch_sha256,
                        request.calibration_map_sha256,
                        request.overlay_bundle_sha256,
                        str(request.requested_by_entra_oid),
                        request.requested_auth_mode,
                        request.status.value,
                        request.azure_job_execution_name,
                        request.worker_execution_id,
                        request.created_at_utc,
                        request.updated_at_utc,
                        request.created_at_utc,
                    ),
                )
                row = await cur.fetchone()
                if row is None:
                    raise RuntimeError("DEMAND_UAT_REQUEST_ENQUEUE_FAILED")
                return _row_to_request(row)

    async def list_demand_uat_scorecards_ro_async(
        self,
        *,
        tenant_id: UUID,
        limit: int = 25,
    ) -> tuple[DemandUatAggregateScorecard, ...]:
        if tenant_id is None:
            raise PermissionError("TENANT_ID_REQUIRED_FOR_UAT_AND_CALIBRATION")
        if isinstance(limit, bool) or not isinstance(limit, int) or limit < 0:
            raise ValueError("limit must be strict non-negative int")
        if limit == 0:
            return ()

        async with tenant_scoped_read_tx(
            self._runtime_pool,
            tenant_id,
            db_role="quotation_app_runtime",
        ) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    f"""
                    SELECT {_SELECT_RUN_COLS}
                      FROM public.demand_uat_evaluation_runs
                     WHERE tenant_id = %s
                     ORDER BY created_at_utc DESC
                     LIMIT %s
                    """,
                    (str(tenant_id), limit),
                )
                rows = await cur.fetchall()
                return tuple(_row_to_scorecard(r) for r in rows)

    async def list_demand_uat_requests_ro_async(
        self,
        *,
        tenant_id: UUID,
        limit: int = 50,
    ) -> tuple[DemandUatEvaluationRequest, ...]:
        if tenant_id is None:
            raise PermissionError("TENANT_ID_REQUIRED_FOR_UAT_AND_CALIBRATION")
        if isinstance(limit, bool) or not isinstance(limit, int) or limit < 0:
            raise ValueError("limit must be strict non-negative int")
        if limit == 0:
            return ()

        async with tenant_scoped_read_tx(
            self._runtime_pool,
            tenant_id,
            db_role="quotation_app_runtime",
        ) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    f"""
                    SELECT {_SELECT_REQUEST_COLS}
                      FROM public.demand_uat_evaluation_requests
                     WHERE tenant_id = %s
                     ORDER BY created_at_utc DESC
                     LIMIT %s
                    """,
                    (str(tenant_id), limit),
                )
                rows = await cur.fetchall()
                return tuple(_row_to_request(r) for r in rows)

    async def claim_next_queued_demand_uat_request_async(
        self,
        *,
        tenant_id: UUID,
        worker_execution_id: str,
        azure_job_execution_name: str | None = None,
    ) -> DemandUatEvaluationRequest | None:
        if tenant_id is None:
            raise PermissionError("TENANT_ID_REQUIRED_FOR_UAT_AND_CALIBRATION")
        clean_worker = worker_execution_id.strip()
        if not clean_worker:
            raise ValueError("WORKER_EXECUTION_ID_REQUIRED")

        async with tenant_scoped_tx(
            self._canary_pool,
            tenant_id,
            db_role="quotation_canary_verifier",
        ) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    WITH next_req AS (
                        SELECT request_id
                          FROM public.demand_uat_evaluation_requests
                         WHERE tenant_id = %s
                           AND (
                               status = 'QUEUED_FOR_CANARY_JOB'
                               OR (
                                   status = 'RUNNING_IN_AIRLOCK'
                                   AND updated_at_utc < NOW() - INTERVAL '900 seconds'
                               )
                           )
                         ORDER BY created_at_utc ASC
                         FOR UPDATE SKIP LOCKED
                         LIMIT 1
                    )
                    UPDATE public.demand_uat_evaluation_requests AS r
                       SET status = 'RUNNING_IN_AIRLOCK',
                           worker_execution_id = %s,
                           azure_job_execution_name = COALESCE(%s, r.azure_job_execution_name),
                           updated_at_utc = NOW()
                      FROM next_req
                     WHERE r.tenant_id = %s
                       AND r.request_id = next_req.request_id
                    RETURNING r.request_id, r.tenant_id, r.run_scope,
                              trim(r.cartridge_epoch_sha256),
                              trim(r.calibration_map_sha256),
                              trim(r.overlay_bundle_sha256),
                              r.requested_by_entra_oid, r.requested_auth_mode, r.status,
                              r.azure_job_execution_name, r.created_at_utc,
                              r.worker_execution_id, r.updated_at_utc
                    """,
                    (str(tenant_id), clean_worker, azure_job_execution_name, str(tenant_id)),
                )
                row = await cur.fetchone()
                if row is None:
                    return None
                return _row_to_request(row)

    async def record_airlocked_uat_scorecard_worm_async(
        self,
        *,
        scorecard: DemandUatAggregateScorecard,
    ) -> DemandUatAggregateScorecard:
        if scorecard.tenant_id is None:
            raise PermissionError("TENANT_ID_REQUIRED_FOR_UAT_AND_CALIBRATION")
        final_status = (
            DemandUatExecutionStatus.COMPLETED_PASS.value
            if scorecard.multiplicative_gate_passed
            else DemandUatExecutionStatus.COMPLETED_GATE_BLOCKED.value
        )

        async with tenant_scoped_tx(
            self._canary_pool,
            scorecard.tenant_id,
            db_role="quotation_canary_verifier",
        ) as conn:
            async with conn.cursor() as cur:
                # One scorecard per request. A long run can be reclaimed by a second worker; the
                # request row is locked and must still be running, so whichever worker finishes
                # first records the result and the other is refused.
                await cur.execute(
                    """
                    SELECT status
                      FROM public.demand_uat_evaluation_requests
                     WHERE tenant_id = %s
                       AND request_id = %s
                       FOR UPDATE
                    """,
                    (str(scorecard.tenant_id), str(scorecard.request_id)),
                )
                req_row = await cur.fetchone()
                if req_row is None:
                    raise LookupError(f"DEMAND_UAT_REQUEST_NOT_FOUND:{scorecard.request_id}")
                if str(req_row[0]) != "RUNNING_IN_AIRLOCK":
                    raise RuntimeError(f"DEMAND_UAT_REQUEST_NOT_RUNNING:{req_row[0]}")
                await cur.execute(
                    f"""
                    INSERT INTO public.demand_uat_evaluation_runs (
                        uat_run_id, request_id, tenant_id, run_scope,
                        cartridge_epoch_sha256, calibration_map_sha256, overlay_bundle_sha256,
                        dev55_case_count, dev55_w_exact_bps, dev55_w_cone_bps,
                        dev55_w_abstain_bps, dev55_weighted_3warrant_bps,
                        holdout_case_count, holdout_weighted_3warrant_bps, delta_gen_bps,
                        i_safe_passed, i_prose_passed, ppi_prose_lcb95_bps,
                        pass_k_rate_bps, calibration_ece_post_bps, multiplicative_gate_passed,
                        blocking_reason_codes, dev55_scorecard_detail_blob_uri,
                        notary_key_id, notary_key_role_scope, notary_ed25519_sig_hex,
                        created_at_utc
                    ) VALUES (
                        %s, %s, %s, %s,
                        %s, %s, %s,
                        %s, %s, %s,
                        %s, %s,
                        %s, %s, %s,
                        %s, %s, %s,
                        %s, %s, %s,
                        %s::text[], %s,
                        %s, %s, %s,
                        %s
                    )
                    RETURNING {_SELECT_RUN_COLS}
                    """,
                    (
                        str(scorecard.uat_run_id),
                        str(scorecard.request_id),
                        str(scorecard.tenant_id),
                        scorecard.run_scope.value,
                        scorecard.cartridge_epoch_sha256,
                        scorecard.calibration_map_sha256,
                        scorecard.overlay_bundle_sha256,
                        int(scorecard.dev55_case_count),
                        int(scorecard.dev55_w_exact_bps),
                        int(scorecard.dev55_w_cone_bps),
                        int(scorecard.dev55_w_abstain_bps),
                        int(scorecard.dev55_weighted_3warrant_bps),
                        int(scorecard.holdout_case_count),
                        int(scorecard.holdout_weighted_3warrant_bps)
                        if scorecard.holdout_weighted_3warrant_bps is not None
                        else None,
                        int(scorecard.delta_gen_bps),
                        bool(scorecard.i_safe_passed),
                        bool(scorecard.i_prose_passed),
                        int(scorecard.ppi_prose_lcb95_bps),
                        int(scorecard.pass_k_rate_bps),
                        int(scorecard.calibration_ece_post_bps),
                        bool(scorecard.multiplicative_gate_passed),
                        list(scorecard.blocking_reason_codes),
                        scorecard.dev55_scorecard_detail_blob_uri,
                        scorecard.notary_key_id,
                        scorecard.notary_key_role_scope,
                        scorecard.notary_ed25519_sig_hex,
                        scorecard.created_at_utc,
                    ),
                )
                row = await cur.fetchone()
                if row is None:
                    raise RuntimeError("DEMAND_UAT_SCORECARD_WORM_INSERT_FAILED")

                await cur.execute(
                    """
                    UPDATE public.demand_uat_evaluation_requests
                       SET status = %s,
                           updated_at_utc = NOW()
                     WHERE tenant_id = %s
                       AND request_id = %s
                    """,
                    (final_status, str(scorecard.tenant_id), str(scorecard.request_id)),
                )
                return _row_to_scorecard(row)


__all__ = ["PostgresDemandUatAirlockRepository"]

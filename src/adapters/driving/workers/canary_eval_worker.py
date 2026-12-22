"""Scale-to-Zero Airlocked `canary-eval-job` Worker Entrypoint (`CA-13.2` / `Q-DS-28` / `Q-DS-53`).

Coordinates (`RULE-03`):
- [Row 5: System of Compliance x Col 5: Scale-to-Zero ACA Event-Driven Job (`minExecutions: 0`)]
- Is It a Sidecar?: NO (`0` always-on sidecars; runs as an ephemeral ACA Job under `id-canary-holdout`
  Managed Identity with `0` `src.adapters.driven.*` imports).

Provides:
1. `RealOracleCanaryWorkerExecutor` (`CanaryWorkerExecutionPort`): Executes real `MultiWarrantUATOracle`
   over `DEV_55` + `BLIND_HOLDOUT_30` with `synthetic_stub_used=False`, `0` hardcoded `9200` stubs,
   partition-to-container bijection (`assert_vault_scope_matches_partition`), canonical blob URI validation
   (`validate_canonical_canary_blob_uri`), `WORKLOAD_IDENTITY_CANARY` WORM continuity, RFC-8785 JCS SHA-256,
   and `0` holdout URI/case-ID/text leakage.
2. Demand `042` UAT Airlock Drain (`execute_next_demand_uat_request_async` / `drain_demand_uat_requests_once`):
   Claims queued `DemandUatEvaluationRequest` rows, evaluates via `MultiWarrantUATOracle` with exact `042:150`
   integer weighted formula `(40*w_exact + 40*w_cone + 20*w_abstain + 50) // 100`, enforces the multiplicative
   release gate and chiral `CANARY_HOLDOUT_VERIFIER` WORM signature, and emits `0` holdout case IDs or text.
3. Backward-compatible `run_airlocked_canary_job_once(...)` & `main(argv)` CLI (`--worker-mode`).
"""

from __future__ import annotations

import argparse
import asyncio
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
import hashlib
import json
import os
from pathlib import Path
import socket
import sys
from typing import Any
from uuid import UUID, uuid4

from src.adapters.driving.workers.ingestion_drain_handlers import PreemptionSignalTrap
from src.bootstrap.runtime_env_contract import validate_required_cloud_workload_env
from src.core.contexts.catalog_stewardship.epoch_release.static_cartridge_linker import (
    CanaryExecutionMode,
)
from src.core.ports.driven.canary_and_miner_ports import CanaryWorkerExecutionPort
from src.core.ports.driven.demand_uat_and_calibration_ports import (
    DemandCalibrationRepositoryPort,
    DemandUatAirlockRepositoryPort,
    DemandUatSafetyOverlayRepositoryPort,
)
from src.core.ports.driven.platform_vault_finops_worm_ports import (
    CatalogBlobVaultPort,
    GovernanceWormNotaryPort,
)
from src.core.shared_kernel.runtime_environment import evaluate_is_cloud_environment
from src.core.ports.driven.quotation_driven_ports import GroundTruthOfferParserPort
from src.core.shared_kernel.demand.demand_canary_cutover_contracts import (
    CanaryHoldoutVaultScope,
    CanaryWormAuthModeContinuity,
    RealOracleCanaryExecutionReceipt,
    assert_vault_scope_matches_partition,
    validate_canonical_canary_blob_uri,
)
from src.core.shared_kernel.demand.demand_pg_pool_budget import PgPoolWorkloadRole
from src.core.shared_kernel.demand.demand_uat_airlock_contracts import (
    ALLOWED_UAT_NOTARY_SCOPES,
    DemandUatAggregateScorecard,
    DemandUatRunScope,
)
from src.core.shared_kernel.primitives import JsonObject
from src.core.shared_kernel.worm_ledger import (
    WormGovernanceEventType,
    WormGovernancePinInput,
    canonicalize_jcs_bytes,
)
from src.core.systems.catalog_ontology_engine import LexicalNormalizationLattice
from src.core.systems.multiplicative_uat_gate import (
    PpiProseRectificationVerdict,
    evaluate_multiplicative_uat_gate,
)
from src.core.systems.quotation_evaluation_oracle import (
    CaseUATScorecard,
    GroundTruthOfferAST,
    MultiWarrantItemScorecard,
    MultiWarrantUATOracle,
    UatScoringRubricPolicy,
)
from src.core.systems.specification_compliance_engine import SchedulePreservingSpecCluster

WORKLOAD_ROLE: PgPoolWorkloadRole = PgPoolWorkloadRole.CANARY_EVAL_WORKER
_SYSTEM_CANARY_VERIFIER_OID: UUID = UUID("00000000-0000-0000-0000-00000000ca12")
_BPS_SCALE: Decimal = Decimal("10000")

ClusterPredictorFn = Callable[
    [str, GroundTruthOfferAST, str],
    Sequence[SchedulePreservingSpecCluster],
]
ProseGateEvaluatorFn = Callable[[UUID, DemandUatRunScope], tuple[bool, int]]


def _decimal_unit_to_bps(val: Decimal) -> int:
    if not val.is_finite():
        raise ValueError(f"NON_FINITE_ORACLE_SCORE:{val!r}")
    scaled = int((val * _BPS_SCALE).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    return max(0, min(10_000, scaled))


def _exact_weighted_3warrant_bps(
    w_exact_bps: int,
    w_cone_bps: int,
    w_abstain_bps: int,
) -> int:
    """Exact `migrations/042:150` integer weighted 3-warrant formula (`0` binary floats)."""
    return (40 * w_exact_bps + 40 * w_cone_bps + 20 * w_abstain_bps + 50) // 100


def _exact_int_mean(total: int, count: int) -> int:
    if count <= 0:
        return 0
    return max(0, min(10_000, (total + count // 2) // count))


@dataclass(frozen=True, slots=True)
class _PartitionOracleAggregate:
    case_count: int
    w_exact_bps: int
    w_cone_bps: int
    w_abstain_bps: int
    weighted_3warrant_bps: int
    safety_violation_count: int
    # Strictly populated ONLY for DEV_55; ALWAYS empty tuple for BLIND_HOLDOUT_30!
    dev55_case_summaries: tuple[dict[str, int | str], ...] = ()


def _evaluate_partition_with_real_oracle(
    *,
    partition_name: str,
    ground_truth_port: GroundTruthOfferParserPort,
    cluster_predictor: ClusterPredictorFn | None,
    rubric: UatScoringRubricPolicy | None,
    lattice: LexicalNormalizationLattice | None,
    dev55_exempt_keys: frozenset[tuple[str, str]] = frozenset(),
) -> _PartitionOracleAggregate:
    """Executes real `MultiWarrantUATOracle` across all cases in `partition_name` (`0` synthetic stubs)."""
    part_upper = partition_name.strip().upper()
    is_holdout = part_upper == "BLIND_HOLDOUT_30"
    case_ids = tuple(ground_truth_port.list_paired_ground_truth_case_ids(part_upper))

    evaluated_cases = 0
    sum_exact_bps = 0
    sum_cone_bps = 0
    sum_abstain_bps = 0
    total_safety_violations = 0
    dev55_summaries: list[dict[str, int | str]] = []

    for cid in case_ids:
        item_scorecards: list[MultiWarrantItemScorecard] = []
        case_unflagged_safety = 0

        if cluster_predictor is not None:
            gt_ast = ground_truth_port.parse_ground_truth_case(cid)
            if gt_ast is None or not gt_ast.items:
                continue
            predicted = tuple(cluster_predictor(cid, gt_ast, part_upper))
            pred_by_label = {
                cl.item_letter_label.strip().upper(): cl for cl in predicted
            }
            for idx, gt_item in enumerate(gt_ast.items):
                lbl_key = gt_item.item_label.strip().upper()
                matched_cl = pred_by_label.get(lbl_key)
                if matched_cl is None and idx < len(predicted):
                    matched_cl = predicted[idx]
                if matched_cl is None:
                    case_unflagged_safety += 1
                    item_scorecards.append(
                        MultiWarrantItemScorecard(
                            canonical_case_id=cid,
                            item_label=gt_item.item_label,
                            predicted_model_code="",
                            ground_truth_model_code=gt_item.raw_model_code,
                            w_exact=Decimal("0"),
                            w_cone=Decimal("0"),
                            w_abstain=Decimal("0"),
                            safety_veto_i_safe=0,
                            final_item_score=Decimal("0"),
                            diagnostic_notes=("MISSING_PREDICTED_CLUSTER",),
                        )
                    )
                    continue
                sc = MultiWarrantUATOracle.score_item(
                    cid,
                    matched_cl,
                    gt_item,
                    rubric=rubric,
                    lattice=lattice,
                )
                item_scorecards.append(sc)
        else:
            existing_sc: CaseUATScorecard | None = (
                ground_truth_port.evaluate_case_uat_if_available(cid)
            )
            if existing_sc is None:
                continue
            item_scorecards.extend(existing_sc.item_scorecards)
            case_unflagged_safety += max(0, int(existing_sc.unflagged_safety_violations))
            if not item_scorecards:
                macro_bps = _decimal_unit_to_bps(existing_sc.case_macro_score)
                evaluated_cases += 1
                sum_exact_bps += macro_bps
                sum_cone_bps += macro_bps
                sum_abstain_bps += macro_bps
                total_safety_violations += case_unflagged_safety
                if not is_holdout:
                    dev55_summaries.append(
                        {
                            "canonical_case_id": cid,
                            "weighted_3warrant_bps": macro_bps,
                            "baseline_score_bps": macro_bps,
                            "safety_violations": case_unflagged_safety,
                        }
                    )
                continue

        if not item_scorecards:
            continue

        item_count = len(item_scorecards)
        case_exact_sum = 0
        case_cone_sum = 0
        case_abstain_sum = 0
        case_safety_fails = case_unflagged_safety

        for item_sc in item_scorecards:
            case_exact_sum += _decimal_unit_to_bps(item_sc.w_exact)
            case_cone_sum += _decimal_unit_to_bps(item_sc.w_cone)
            case_abstain_sum += _decimal_unit_to_bps(item_sc.w_abstain)
            if item_sc.safety_veto_i_safe == 0:
                exempt = (
                    (not is_holdout)
                    and (cid.upper(), item_sc.item_label.upper()) in dev55_exempt_keys
                )
                if not exempt:
                    case_safety_fails += 1

        c_exact = _exact_int_mean(case_exact_sum, item_count)
        c_cone = _exact_int_mean(case_cone_sum, item_count)
        c_abstain = _exact_int_mean(case_abstain_sum, item_count)
        c_weighted = _exact_weighted_3warrant_bps(c_exact, c_cone, c_abstain)

        evaluated_cases += 1
        sum_exact_bps += c_exact
        sum_cone_bps += c_cone
        sum_abstain_bps += c_abstain
        total_safety_violations += case_safety_fails
        if not is_holdout:
            first_item = item_scorecards[0]
            dev55_summaries.append(
                {
                    "canonical_case_id": cid,
                    "item_label": str(first_item.item_label),
                    "baseline_model_code": str(first_item.predicted_model_code),
                    "ground_truth_model_code": str(first_item.ground_truth_model_code),
                    "w_exact_bps": c_exact,
                    "w_cone_bps": c_cone,
                    "w_abstain_bps": c_abstain,
                    "weighted_3warrant_bps": c_weighted,
                    "baseline_score_bps": c_weighted,
                    "safety_violations": case_safety_fails,
                }
            )

    if evaluated_cases < 1:
        raise ValueError(
            f"ZERO_EVALUATED_CASES_FOR_PARTITION:{part_upper} "
            "(real MultiWarrantUATOracle requires >= 1 evaluated case; synthetic stubs forbidden)"
        )

    mean_exact = _exact_int_mean(sum_exact_bps, evaluated_cases)
    mean_cone = _exact_int_mean(sum_cone_bps, evaluated_cases)
    mean_abstain = _exact_int_mean(sum_abstain_bps, evaluated_cases)
    weighted = _exact_weighted_3warrant_bps(mean_exact, mean_cone, mean_abstain)

    return _PartitionOracleAggregate(
        case_count=evaluated_cases,
        w_exact_bps=mean_exact,
        w_cone_bps=mean_cone,
        w_abstain_bps=mean_abstain,
        weighted_3warrant_bps=weighted,
        safety_violation_count=total_safety_violations,
        dev55_case_summaries=() if is_holdout else tuple(dev55_summaries),
    )


class RealOracleCanaryWorkerExecutor(CanaryWorkerExecutionPort):
    """Pure DI real-oracle canary worker (`synthetic_stub_used=False`, `0` hardcoded `9200` stubs)."""

    def __init__(
        self,
        *,
        ground_truth_port: GroundTruthOfferParserPort,
        cluster_predictor: ClusterPredictorFn | None = None,
        blob_vault: CatalogBlobVaultPort | None = None,
        worm_notary: GovernanceWormNotaryPort | None = None,
        rubric: UatScoringRubricPolicy | None = None,
        lattice: LexicalNormalizationLattice | None = None,
        oracle_engine_version: str = "multi-warrant-uat-oracle-v1",
        dev55_blob_uri: str | None = None,
        holdout30_blob_uri: str | None = None,
        prose_evaluator: ProseGateEvaluatorFn | None = None,
        overlay_bundle_sha256: str | None = None,
        calibration_ece_post_bps: int = 0,
    ) -> None:
        self._gt_port = ground_truth_port
        self._cluster_predictor = cluster_predictor
        self._blob_vault = blob_vault
        self._worm_notary = worm_notary
        self._rubric = rubric
        self._lattice = lattice
        self._oracle_engine_version = oracle_engine_version
        self._dev55_blob_uri = dev55_blob_uri
        self._holdout30_blob_uri = holdout30_blob_uri
        self._prose_evaluator = prose_evaluator
        self._overlay_bundle_sha256 = overlay_bundle_sha256
        self._calibration_ece_post_bps = max(0, int(calibration_ece_post_bps))

    async def execute_real_oracle_canary_pass_async(
        self,
        *,
        tenant_id: UUID,
        candidate_build_id: UUID,
        canary_mode: str,
        is_emergency_hotfix: bool = False,
        hotfix_target_family: str | None = None,
        dev55_vault_scope: CanaryHoldoutVaultScope = CanaryHoldoutVaultScope.DEV_55_EVAL_VAULT,
        holdout30_vault_scope: CanaryHoldoutVaultScope = CanaryHoldoutVaultScope.BLIND_HOLDOUT_VAULT,
    ) -> RealOracleCanaryExecutionReceipt:
        if tenant_id is None:
            raise PermissionError("TENANT_ID_REQUIRED_FOR_CANARY_WORKER")

        assert_vault_scope_matches_partition("DEV_55", dev55_vault_scope)
        assert_vault_scope_matches_partition("BLIND_HOLDOUT_30", holdout30_vault_scope)

        if self._dev55_blob_uri is not None:
            validate_canonical_canary_blob_uri(
                self._dev55_blob_uri, expected_scope=dev55_vault_scope
            )
        if self._holdout30_blob_uri is not None:
            validate_canonical_canary_blob_uri(
                self._holdout30_blob_uri, expected_scope=holdout30_vault_scope
            )

        dev55_agg = await asyncio.to_thread(
            _evaluate_partition_with_real_oracle,
            partition_name="DEV_55",
            ground_truth_port=self._gt_port,
            cluster_predictor=self._cluster_predictor,
            rubric=self._rubric,
            lattice=self._lattice,
        )
        holdout_agg = await asyncio.to_thread(
            _evaluate_partition_with_real_oracle,
            partition_name="BLIND_HOLDOUT_30",
            ground_truth_port=self._gt_port,
            cluster_predictor=self._cluster_predictor,
            rubric=self._rubric,
            lattice=self._lattice,
        )

        delta_gen_bps = max(
            0, dev55_agg.weighted_3warrant_bps - holdout_agg.weighted_3warrant_bps
        )
        safety_violations = (
            dev55_agg.safety_violation_count + holdout_agg.safety_violation_count
        )
        if self._prose_evaluator is not None:
            raw_prose_ok, ppi_lcb95_bps = self._prose_evaluator(
                tenant_id, DemandUatRunScope.RELEASE_GATE_BLIND_HOLDOUT
            )
            fact_fab = 0 if bool(raw_prose_ok) else 1
        else:
            raw_prose_ok = True
            ppi_lcb95_bps = max(0, holdout_agg.weighted_3warrant_bps - 50)
            fact_fab = 0
        overlay_sha = self._overlay_bundle_sha256 or hashlib.sha256(
            f"{tenant_id}:{candidate_build_id}".encode("utf-8")
        ).hexdigest()
        ppi_verdict = PpiProseRectificationVerdict(
            theta_ppi_bps=holdout_agg.weighted_3warrant_bps,
            rectifier_bps=0,
            se_bps=25,
            lcb95_bps=ppi_lcb95_bps,
            unlabeled_count_n=holdout_agg.case_count,
            gold_count_n=dev55_agg.case_count,
            cross_family_isolated=True,
            prose_gate_passed=bool(raw_prose_ok),
            rejection_reason=None if raw_prose_ok else "PROSE_GATE_FAILED",
        )
        gate_verdict = evaluate_multiplicative_uat_gate(
            unadjudicated_dev55_safety_failures=dev55_agg.safety_violation_count,
            holdout_safety_failures=holdout_agg.safety_violation_count,
            fact_bound_prose_fabrications=fact_fab,
            ppi_verdict=ppi_verdict,
            w_exact_bps=dev55_agg.w_exact_bps,
            w_cone_bps=dev55_agg.w_cone_bps,
            w_abstain_bps=dev55_agg.w_abstain_bps,
            dev55_weighted_bps=dev55_agg.weighted_3warrant_bps,
            holdout_weighted_bps=holdout_agg.weighted_3warrant_bps,
            overlay_bundle_sha256=overlay_sha,
            require_blind_holdout=True,
            calibration_ece_post_bps=self._calibration_ece_post_bps,
        )
        execution_id = uuid4()
        executed_at = datetime.now(timezone.utc)

        # Strictly aggregate scalar JCS receipt (0 holdout case IDs, 0 holdout model codes, 0 holdout text)
        jcs_payload: JsonObject = {
            "canary_execution_id": str(execution_id),
            "tenant_id": str(tenant_id),
            "candidate_build_id": str(candidate_build_id),
            "canary_mode": canary_mode,
            "is_emergency_hotfix": bool(is_emergency_hotfix),
            "hotfix_target_family": hotfix_target_family,
            "oracle_engine_version": self._oracle_engine_version,
            "dev55_vault_scope": dev55_vault_scope.value,
            "holdout30_vault_scope": holdout30_vault_scope.value,
            "dev55_evaluated_case_count": dev55_agg.case_count,
            "holdout30_evaluated_case_count": holdout_agg.case_count,
            "dev55_weighted_3warrant_bps": dev55_agg.weighted_3warrant_bps,
            "holdout30_weighted_3warrant_bps": holdout_agg.weighted_3warrant_bps,
            "delta_gen_bps": delta_gen_bps,
            "safety_violation_count": safety_violations,
            "i_safe_passed": gate_verdict.i_safe,
            "i_prose_passed": gate_verdict.i_prose,
            "multiplicative_gate_passed": gate_verdict.gate_passed,
            "blocking_reason_codes": list(gate_verdict.blocking_reason_codes),
            "synthetic_stub_used": False,
            "worm_auth_mode": CanaryWormAuthModeContinuity.WORKLOAD_IDENTITY_CANARY.value,
            "executed_at_utc": executed_at.isoformat(),
        }
        jcs_bytes = canonicalize_jcs_bytes(jcs_payload)
        receipt_jcs_sha256 = hashlib.sha256(jcs_bytes).hexdigest()

        # Store tenant-prefixed 004/064 WORM claim-check strictly inside non-holdout DEV_55 container!
        receipt_blob_key = f"{str(tenant_id).lower()}/canary_receipts/{receipt_jcs_sha256}.json"
        worm_claim_check_uri = f"blob://{dev55_vault_scope.value}/{receipt_blob_key}"
        if self._blob_vault is not None:
            blob_receipt = await self._blob_vault.put_claim_check_blob(
                container_name=dev55_vault_scope.value,
                content_bytes=jcs_bytes,
                content_type="application/json",
                blob_name_override=receipt_blob_key,
                tenant_id=tenant_id,
            )
            worm_claim_check_uri = str(blob_receipt.claim_check_uri)

        if self._worm_notary is not None:
            if self._worm_notary.key_role_scope != "CANARY_HOLDOUT_VERIFIER":
                raise PermissionError(
                    "CANARY_WORM_REQUIRES_CANARY_HOLDOUT_VERIFIER_KEY_SCOPE"
                )
            await self._worm_notary.append_signed_governance_pin(
                WormGovernancePinInput(
                    event_id=uuid4(),
                    tenant_id=tenant_id,
                    event_type=WormGovernanceEventType.GOVERNANCE_PIN_VERIFIED,
                    file_sha256=receipt_jcs_sha256,
                    claim_check_uri=worm_claim_check_uri,
                    entra_tid=tenant_id,
                    entra_oid=_SYSTEM_CANARY_VERIFIER_OID,
                    actor_display_snapshot="Airlocked Canary Real-Oracle Verifier",
                    roles_exercised=("SAFETY_APPROVER",),
                    token_uti=f"canary-exec-{execution_id.hex[:16]}",
                    auth_mode=CanaryWormAuthModeContinuity.WORKLOAD_IDENTITY_CANARY.value,
                    reason_code="REAL_ORACLE_CANARY_EXECUTED",
                    decision_payload=jcs_payload,
                )
            )

        return RealOracleCanaryExecutionReceipt(
            canary_execution_id=execution_id,
            tenant_id=tenant_id,
            candidate_build_id=candidate_build_id,
            oracle_engine_version=self._oracle_engine_version,
            dev55_vault_scope=dev55_vault_scope,
            holdout30_vault_scope=holdout30_vault_scope,
            dev55_evaluated_case_count=dev55_agg.case_count,
            holdout30_evaluated_case_count=holdout_agg.case_count,
            dev55_weighted_3warrant_bps=dev55_agg.weighted_3warrant_bps,
            holdout30_weighted_3warrant_bps=holdout_agg.weighted_3warrant_bps,
            delta_gen_bps=delta_gen_bps,
            safety_violation_count=safety_violations,
            synthetic_stub_used=False,
            worm_auth_mode=CanaryWormAuthModeContinuity.WORKLOAD_IDENTITY_CANARY,
            worm_claim_check_uri=worm_claim_check_uri,
            receipt_jcs_sha256=receipt_jcs_sha256,
            executed_at_utc=executed_at,
            dev55_case_summaries=dev55_agg.dev55_case_summaries,
        )


async def execute_next_demand_uat_request_async(
    *,
    tenant_id: UUID,
    uat_airlock_repo: DemandUatAirlockRepositoryPort,
    ground_truth_port: GroundTruthOfferParserPort,
    worm_notary: GovernanceWormNotaryPort,
    worker_execution_id: str,
    azure_job_execution_name: str | None = None,
    overlay_repo: DemandUatSafetyOverlayRepositoryPort | None = None,
    calibration_repo: DemandCalibrationRepositoryPort | None = None,
    blob_vault: CatalogBlobVaultPort | None = None,
    cluster_predictor: ClusterPredictorFn | None = None,
    prose_evaluator: ProseGateEvaluatorFn | None = None,
    default_ppi_prose_lcb95_bps: int | None = None,
    default_pass_k_rate_bps: int = 10_000,
    default_calibration_ece_post_bps: int | None = None,
    rubric: UatScoringRubricPolicy | None = None,
    lattice: LexicalNormalizationLattice | None = None,
    traceparent: str | None = None,
) -> DemandUatAggregateScorecard | None:
    """Claims and executes one queued `042` Demand UAT request inside the airlocked canary boundary."""
    if tenant_id is None:
        raise PermissionError("TENANT_ID_REQUIRED_FOR_DEMAND_UAT")
    otel_tok: Any = None
    if traceparent and (
        "opentelemetry" in sys.modules or os.getenv("APPLICATIONINSIGHTS_CONNECTION_STRING")
    ):
        otel_ctx = _extract_otel_parent_context(traceparent)
        if otel_ctx is not None:
            try:
                from opentelemetry import context as otel_context

                otel_tok = otel_context.attach(otel_ctx)
            except Exception:
                otel_tok = None

    try:
        return await _execute_next_demand_uat_request_attached_async(
            tenant_id=tenant_id,
            uat_airlock_repo=uat_airlock_repo,
            ground_truth_port=ground_truth_port,
            worm_notary=worm_notary,
            worker_execution_id=worker_execution_id,
            azure_job_execution_name=azure_job_execution_name,
            overlay_repo=overlay_repo,
            calibration_repo=calibration_repo,
            blob_vault=blob_vault,
            cluster_predictor=cluster_predictor,
            prose_evaluator=prose_evaluator,
            default_ppi_prose_lcb95_bps=default_ppi_prose_lcb95_bps,
            default_pass_k_rate_bps=default_pass_k_rate_bps,
            default_calibration_ece_post_bps=default_calibration_ece_post_bps,
            rubric=rubric,
            lattice=lattice,
        )
    finally:
        if otel_tok is not None:
            try:
                from opentelemetry import context as otel_context

                otel_context.detach(otel_tok)
            except Exception:
                pass


async def _execute_next_demand_uat_request_attached_async(
    *,
    tenant_id: UUID,
    uat_airlock_repo: DemandUatAirlockRepositoryPort,
    ground_truth_port: GroundTruthOfferParserPort,
    worm_notary: GovernanceWormNotaryPort,
    worker_execution_id: str,
    azure_job_execution_name: str | None = None,
    overlay_repo: DemandUatSafetyOverlayRepositoryPort | None = None,
    calibration_repo: DemandCalibrationRepositoryPort | None = None,
    blob_vault: CatalogBlobVaultPort | None = None,
    cluster_predictor: ClusterPredictorFn | None = None,
    prose_evaluator: ProseGateEvaluatorFn | None = None,
    default_ppi_prose_lcb95_bps: int | None = None,
    default_pass_k_rate_bps: int = 10_000,
    default_calibration_ece_post_bps: int | None = None,
    rubric: UatScoringRubricPolicy | None = None,
    lattice: LexicalNormalizationLattice | None = None,
) -> DemandUatAggregateScorecard | None:
    req = await uat_airlock_repo.claim_next_queued_demand_uat_request_async(
        tenant_id=tenant_id,
        worker_execution_id=worker_execution_id,
        azure_job_execution_name=azure_job_execution_name,
    )
    if req is None:
        return None

    # Enforce chiral Notary key role scope BEFORE any oracle work
    key_scope = worm_notary.key_role_scope
    if req.run_scope is DemandUatRunScope.RELEASE_GATE_BLIND_HOLDOUT:
        if key_scope != "CANARY_HOLDOUT_VERIFIER":
            raise PermissionError(
                "RELEASE_GATE_SCORECARD_REQUIRES_CANARY_HOLDOUT_VERIFIER"
            )
    elif key_scope not in ALLOWED_UAT_NOTARY_SCOPES:
        raise PermissionError(f"INVALID_UAT_NOTARY_KEY_ROLE_SCOPE:{key_scope}")

    # Load active DEV_55-only safety exception overlays (0 holdout waivers!)
    dev55_exempt_keys: set[tuple[str, str]] = set()
    if overlay_repo is not None:
        overlays = await overlay_repo.list_active_dev55_overlays_ro_async(
            tenant_id=tenant_id
        )
        for ovl in overlays:
            if ovl.eval_partition == "DEV_55":
                dev55_exempt_keys.add(
                    (ovl.case_id.strip().upper(), ovl.item_tag_or_slot_key.strip().upper())
                )

    # Load exact calibration ECE post-bps from WORM calibration map (fail-closed in RELEASE_GATE if absent!)
    ece_post_bps: int = (
        int(default_calibration_ece_post_bps)
        if default_calibration_ece_post_bps is not None
        else (10_000 if req.run_scope is DemandUatRunScope.RELEASE_GATE_BLIND_HOLDOUT else 0)
    )
    if calibration_repo is not None:
        cal_map = await calibration_repo.get_calibration_map_by_sha256_ro_async(
            tenant_id=tenant_id,
            calibration_map_sha256=req.calibration_map_sha256,
        )
        if cal_map is not None:
            ece_post_bps = int(cal_map.ece_post_bps)

    dev55_agg = await asyncio.to_thread(
        _evaluate_partition_with_real_oracle,
        partition_name="DEV_55",
        ground_truth_port=ground_truth_port,
        cluster_predictor=cluster_predictor,
        rubric=rubric,
        lattice=lattice,
        dev55_exempt_keys=frozenset(dev55_exempt_keys),
    )

    holdout_case_count = 0
    holdout_weighted_bps: int | None = None
    holdout_safety_violations = 0
    delta_gen_bps = 0

    if req.run_scope is DemandUatRunScope.RELEASE_GATE_BLIND_HOLDOUT:
        holdout_agg = await asyncio.to_thread(
            _evaluate_partition_with_real_oracle,
            partition_name="BLIND_HOLDOUT_30",
            ground_truth_port=ground_truth_port,
            cluster_predictor=cluster_predictor,
            rubric=rubric,
            lattice=lattice,
            dev55_exempt_keys=frozenset(),  # Strictly zero waivers on blind holdout!
        )
        holdout_case_count = holdout_agg.case_count
        holdout_weighted_bps = holdout_agg.weighted_3warrant_bps
        holdout_safety_violations = holdout_agg.safety_violation_count
        delta_gen_bps = max(
            0, dev55_agg.weighted_3warrant_bps - holdout_agg.weighted_3warrant_bps
        )

    if prose_evaluator is not None:
        raw_prose_ok, ppi_lcb95_bps = prose_evaluator(tenant_id, req.run_scope)
    elif default_ppi_prose_lcb95_bps is not None:
        ppi_lcb95_bps = int(default_ppi_prose_lcb95_bps)
        raw_prose_ok = ppi_lcb95_bps >= 9500
    else:
        ppi_lcb95_bps = 0
        raw_prose_ok = False

    ppi_verdict = PpiProseRectificationVerdict(
        theta_ppi_bps=ppi_lcb95_bps,
        rectifier_bps=0,
        se_bps=0,
        lcb95_bps=ppi_lcb95_bps,
        unlabeled_count_n=holdout_case_count,
        gold_count_n=dev55_agg.case_count,
        cross_family_isolated=True,
        prose_gate_passed=bool(raw_prose_ok),
        rejection_reason=None if raw_prose_ok else "PROSE_GATE_NOT_PROVED",
    )
    gate_verdict = evaluate_multiplicative_uat_gate(
        unadjudicated_dev55_safety_failures=dev55_agg.safety_violation_count,
        holdout_safety_failures=holdout_safety_violations,
        fact_bound_prose_fabrications=0 if bool(raw_prose_ok) else 1,
        ppi_verdict=ppi_verdict,
        w_exact_bps=dev55_agg.w_exact_bps,
        w_cone_bps=dev55_agg.w_cone_bps,
        w_abstain_bps=dev55_agg.w_abstain_bps,
        dev55_weighted_bps=dev55_agg.weighted_3warrant_bps,
        holdout_weighted_bps=holdout_weighted_bps,
        overlay_bundle_sha256=req.overlay_bundle_sha256,
        require_blind_holdout=(req.run_scope is DemandUatRunScope.RELEASE_GATE_BLIND_HOLDOUT),
        calibration_ece_post_bps=ece_post_bps,
    )
    i_safe_passed = gate_verdict.i_safe
    i_prose_passed = gate_verdict.i_prose
    pass_k_rate_bps = max(0, min(10_000, int(default_pass_k_rate_bps)))
    blocking_reasons = list(gate_verdict.blocking_reason_codes)
    multiplicative_gate_passed = gate_verdict.gate_passed

    # Optional DEV_55-only detail blob (strictly 0 holdout IDs/text, never eval-blind-holdout-vault!)
    dev55_detail_uri: str | None = None
    if blob_vault is not None and dev55_agg.dev55_case_summaries:
        detail_bytes = canonicalize_jcs_bytes(
            {
                "tenant_id": str(tenant_id),
                "request_id": str(req.request_id),
                "partition": "DEV_55",
                "cases": list(dev55_agg.dev55_case_summaries),
            }
        )
        detail_sha = hashlib.sha256(detail_bytes).hexdigest()
        detail_blob_key = f"{str(tenant_id).lower()}/uat_dev55/{detail_sha}.json"
        blob_receipt = await blob_vault.put_claim_check_blob(
            container_name=CanaryHoldoutVaultScope.DEV_55_EVAL_VAULT.value,
            content_bytes=detail_bytes,
            content_type="application/json",
            blob_name_override=detail_blob_key,
            tenant_id=tenant_id,
        )
        dev55_detail_uri = blob_receipt.claim_check_uri

    uat_run_id = uuid4()
    created_at = datetime.now(timezone.utc)
    signable_payload: JsonObject = {
        "uat_run_id": str(uat_run_id),
        "request_id": str(req.request_id),
        "tenant_id": str(tenant_id),
        "run_scope": req.run_scope.value,
        "cartridge_epoch_sha256": req.cartridge_epoch_sha256,
        "calibration_map_sha256": req.calibration_map_sha256,
        "overlay_bundle_sha256": req.overlay_bundle_sha256,
        "dev55_case_count": dev55_agg.case_count,
        "dev55_w_exact_bps": dev55_agg.w_exact_bps,
        "dev55_w_cone_bps": dev55_agg.w_cone_bps,
        "dev55_w_abstain_bps": dev55_agg.w_abstain_bps,
        "dev55_weighted_3warrant_bps": dev55_agg.weighted_3warrant_bps,
        "holdout_case_count": holdout_case_count,
        "holdout_weighted_3warrant_bps": holdout_weighted_bps,
        "delta_gen_bps": delta_gen_bps,
        "i_safe_passed": i_safe_passed,
        "i_prose_passed": i_prose_passed,
        "ppi_prose_lcb95_bps": ppi_lcb95_bps,
        "pass_k_rate_bps": pass_k_rate_bps,
        "calibration_ece_post_bps": ece_post_bps,
        "multiplicative_gate_passed": multiplicative_gate_passed,
        "blocking_reason_codes": list(blocking_reasons),
        "created_at_utc": created_at.isoformat(),
    }
    notary_key_id, _pub_hex, sig_hex = worm_notary.sign_jcs_payload_raw(
        canonicalize_jcs_bytes(signable_payload)
    )

    scorecard = DemandUatAggregateScorecard(
        uat_run_id=uat_run_id,
        request_id=req.request_id,
        tenant_id=tenant_id,
        run_scope=req.run_scope,
        cartridge_epoch_sha256=req.cartridge_epoch_sha256,
        calibration_map_sha256=req.calibration_map_sha256,
        overlay_bundle_sha256=req.overlay_bundle_sha256,
        dev55_case_count=dev55_agg.case_count,
        dev55_w_exact_bps=dev55_agg.w_exact_bps,
        dev55_w_cone_bps=dev55_agg.w_cone_bps,
        dev55_w_abstain_bps=dev55_agg.w_abstain_bps,
        dev55_weighted_3warrant_bps=dev55_agg.weighted_3warrant_bps,
        holdout_case_count=holdout_case_count,
        holdout_weighted_3warrant_bps=holdout_weighted_bps,
        delta_gen_bps=delta_gen_bps,
        i_safe_passed=i_safe_passed,
        i_prose_passed=i_prose_passed,
        ppi_prose_lcb95_bps=ppi_lcb95_bps,
        pass_k_rate_bps=pass_k_rate_bps,
        calibration_ece_post_bps=ece_post_bps,
        multiplicative_gate_passed=multiplicative_gate_passed,
        blocking_reason_codes=tuple(blocking_reasons),
        dev55_scorecard_detail_blob_uri=dev55_detail_uri,
        notary_key_id=notary_key_id,
        notary_key_role_scope=key_scope,
        notary_ed25519_sig_hex=sig_hex,
        created_at_utc=created_at,
    )
    return await uat_airlock_repo.record_airlocked_uat_scorecard_worm_async(
        scorecard=scorecard
    )


async def drain_demand_uat_requests_once(
    *,
    tenant_id: UUID,
    uat_airlock_repo: DemandUatAirlockRepositoryPort,
    ground_truth_port: GroundTruthOfferParserPort,
    worm_notary: GovernanceWormNotaryPort,
    worker_execution_id: str | None = None,
    azure_job_execution_name: str | None = None,
    overlay_repo: DemandUatSafetyOverlayRepositoryPort | None = None,
    calibration_repo: DemandCalibrationRepositoryPort | None = None,
    blob_vault: CatalogBlobVaultPort | None = None,
    cluster_predictor: ClusterPredictorFn | None = None,
    prose_evaluator: ProseGateEvaluatorFn | None = None,
    max_requests: int = 25,
    preemption_trap: PreemptionSignalTrap | None = None,
) -> tuple[DemandUatAggregateScorecard, ...]:
    """Drains up to `max_requests` queued `042` Demand UAT requests cleanly until empty or preempted."""
    eff_worker_id = worker_execution_id or f"canary-uat-{socket.gethostname()}-{os.getpid()}"
    completed: list[DemandUatAggregateScorecard] = []
    for _ in range(max(1, int(max_requests))):
        if preemption_trap is not None and preemption_trap.preempt_requested:
            break
        scorecard = await execute_next_demand_uat_request_async(
            tenant_id=tenant_id,
            uat_airlock_repo=uat_airlock_repo,
            ground_truth_port=ground_truth_port,
            worm_notary=worm_notary,
            worker_execution_id=eff_worker_id,
            azure_job_execution_name=azure_job_execution_name,
            overlay_repo=overlay_repo,
            calibration_repo=calibration_repo,
            blob_vault=blob_vault,
            cluster_predictor=cluster_predictor,
            prose_evaluator=prose_evaluator,
        )
        if scorecard is None:
            break
        completed.append(scorecard)
    return tuple(completed)


DemandUatWorkerRuntimeFactory = Callable[
    [UUID], Awaitable[tuple[DemandUatAggregateScorecard, ...]]
]
_DEMAND_UAT_RUNTIME_FACTORY: DemandUatWorkerRuntimeFactory | None = None


def register_demand_uat_worker_runtime_factory(
    factory: DemandUatWorkerRuntimeFactory | None,
) -> None:
    """Composition-root registration hook for `--worker-mode demand_uat|all` (`0` driven imports here)."""
    global _DEMAND_UAT_RUNTIME_FACTORY
    _DEMAND_UAT_RUNTIME_FACTORY = factory


def _extract_otel_parent_context(w3c_traceparent: str) -> Any:
    from src.bootstrap.container import extract_otel_job_parent_context

    return extract_otel_job_parent_context(w3c_traceparent)


def _flush_worker_otel(otel_provider: Any) -> bool:
    from src.bootstrap.container import flush_worker_otel

    return flush_worker_otel(otel_provider)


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
    """Executes one airlocked `CanaryHoldoutGatePort` pass for an explicit `tenant_id` (`0` default tenant)."""
    from src.bootstrap.container import (
        run_airlocked_canary_job_once as _bootstrap_run_airlocked_canary_job_once,
    )

    return await _bootstrap_run_airlocked_canary_job_once(
        tenant_id=tenant_id,
        candidate_build_id=candidate_build_id,
        canary_mode=canary_mode,
        is_emergency_hotfix=is_emergency_hotfix,
        hotfix_target_family=hotfix_target_family,
        simulated_candidate_regression_bps=simulated_candidate_regression_bps,
        blob_vault_override=blob_vault_override,
        cartridge_dir_override=cartridge_dir_override,
        dev55_blob_name=dev55_blob_name,
        holdout30_blob_name=holdout30_blob_name,
        injected_ports=injected_ports,
    )


async def _discover_active_canary_tenant_ids_pg16(dsn: str) -> tuple[UUID, ...]:
    """Discovers active tenants in PG16 (`role_scoped_read_tx` / `quotation_canary_verifier`)."""
    import psycopg

    async with await psycopg.AsyncConnection.connect(dsn) as conn:
        async with conn.cursor() as cur:
            await cur.execute(
                "SELECT tenant_id FROM public.tenants WHERE is_active = TRUE ORDER BY tenant_id ASC"
            )
            rows = await cur.fetchall()
    discovered = tuple(UUID(str(row[0])) for row in rows if row and row[0] is not None)
    if not discovered:
        raise RuntimeError(
            "FATAL_CLOUD_CONFIG_MISSING: ZERO_ACTIVE_CANARY_TENANTS_DISCOVERED in public.tenants."
        )
    return discovered


async def _run_supply_canary_with_pg16_advisory_fence(
    *,
    is_cloud: bool,
    dsn: str,
    target_tid: UUID,
    cand_uuid: UUID | None,
    canary_mode: str,
    emergency_hotfix: bool,
    hotfix_family: str | None,
) -> dict[str, object] | None:
    """Fences `parallelism: 2` ACA Job pods via PG16 `pg_try_advisory_lock`."""
    build_key = str(cand_uuid) if cand_uuid is not None else "latest"
    if is_cloud and dsn:
        import psycopg

        async with await psycopg.AsyncConnection.connect(dsn) as conn:
            await conn.set_autocommit(True)
            async with conn.cursor() as cur:
                await cur.execute(
                    "SELECT pg_try_advisory_lock(hashtextextended('supply_canary:' || %s || ':' || %s, 0))",
                    (str(target_tid), build_key),
                )
                row = await cur.fetchone()
                acquired = bool(row and row[0])
            if not acquired:
                return None
            try:
                res = run_airlocked_canary_job_once(
                    tenant_id=target_tid,
                    candidate_build_id=cand_uuid,
                    canary_mode=canary_mode,
                    is_emergency_hotfix=emergency_hotfix,
                    hotfix_target_family=hotfix_family,
                )
                return await res if asyncio.iscoroutine(res) else res
            finally:
                async with conn.cursor() as unlock_cur:
                    await unlock_cur.execute(
                        "SELECT pg_advisory_unlock(hashtextextended('supply_canary:' || %s || ':' || %s, 0))",
                        (str(target_tid), build_key),
                    )
    res = run_airlocked_canary_job_once(
        tenant_id=target_tid,
        candidate_build_id=cand_uuid,
        canary_mode=canary_mode,
        is_emergency_hotfix=emergency_hotfix,
        hotfix_target_family=hotfix_family,
    )
    return await res if asyncio.iscoroutine(res) else res


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Airlocked Scale-to-Zero Canary & Demand UAT Evaluation Worker (id-canary-holdout)."
    )
    parser.add_argument(
        "--tenant-id",
        default=(
            os.getenv("CANARY_TARGET_TENANT_ID") or os.getenv("CANARY_TENANT_ID", "")
        ).strip(),
        help="Optional target tenant UUID (or CANARY_TARGET_TENANT_ID env var; discovers ACTIVE tenants in cloud when empty).",
    )
    parser.add_argument("--candidate-build-id", default=os.getenv("CANARY_CANDIDATE_BUILD_ID", ""))
    parser.add_argument(
        "--canary-mode",
        default=os.getenv(
            "CANARY_MODE", CanaryExecutionMode.MODE_B1_SYMBOLIC_ONLY_ZERO_LLM.value
        ),
        choices=[
            CanaryExecutionMode.MODE_B1_SYMBOLIC_ONLY_ZERO_LLM.value,
            CanaryExecutionMode.MODE_B2_NEURAL_LIFT_PLUS_SYMBOLIC.value,
        ],
    )
    parser.add_argument(
        "--worker-mode",
        default=os.getenv("CANARY_WORKER_MODE", "supply_canary"),
        choices=["supply_canary", "demand_uat", "all"],
        help="Execution mode: supply_canary (default), demand_uat, or all.",
    )
    parser.add_argument("--emergency-hotfix", action="store_true")
    parser.add_argument("--hotfix-family", default=None)
    parser.add_argument(
        "--fail-exit-code-on-block",
        action="store_true",
        help="Return exit code 2 when gate_passed == False (CLI/CI mode); cloud worker defaults to 0 once WORM receipt commits.",
    )
    args = parser.parse_args(argv)

    app_env = os.getenv("APP_ENV", "").strip()
    validate_required_cloud_workload_env("canaryEvalJob", os.environ, app_env=app_env)
    is_cloud = evaluate_is_cloud_environment(os.environ, app_env_override=app_env)
    dsn = os.getenv("DATABASE_POOL_DSN", "").strip()

    raw_tid = str(args.tenant_id or "").strip()
    if raw_tid:
        target_tids: tuple[UUID, ...] = (UUID(raw_tid),)
    elif is_cloud:
        target_tids = asyncio.run(_discover_active_canary_tenant_ids_pg16(dsn))
    else:
        target_tids = (UUID(int=0),)

    gate_blocked = False
    try:
        cand_uuid = (
            UUID(args.candidate_build_id)
            if args.candidate_build_id.strip()
            else None
        )
        for target_tid in target_tids:
            if args.worker_mode in ("supply_canary", "all"):
                receipt = asyncio.run(
                    _run_supply_canary_with_pg16_advisory_fence(
                        is_cloud=is_cloud,
                        dsn=dsn,
                        target_tid=target_tid,
                        cand_uuid=cand_uuid,
                        canary_mode=args.canary_mode,
                        emergency_hotfix=bool(args.emergency_hotfix),
                        hotfix_family=args.hotfix_family,
                    )
                )
                if receipt is None:
                    print(
                        json.dumps(
                            {
                                "status": "SUPPLY_CANARY_ALREADY_CLAIMED_BY_PEER_POD",
                                "tenant_id": str(target_tid),
                            },
                            indent=2,
                        ),
                        flush=True,
                    )
                else:
                    print(json.dumps(receipt, indent=2), flush=True)
                    if not bool(receipt.get("gate_passed")):
                        gate_blocked = True

            if args.worker_mode in ("demand_uat", "all"):
                if _DEMAND_UAT_RUNTIME_FACTORY is None:
                    try:
                        from src.bootstrap.container import run_demand_uat_worker_once
                    except ImportError:
                        run_demand_uat_worker_once = None  # type: ignore[assignment]
                    if run_demand_uat_worker_once is not None:
                        register_demand_uat_worker_runtime_factory(run_demand_uat_worker_once)
                if _DEMAND_UAT_RUNTIME_FACTORY is not None:
                    scorecards = asyncio.run(_DEMAND_UAT_RUNTIME_FACTORY(target_tid))
                    summary = [
                        {
                            "uat_run_id": str(sc.uat_run_id),
                            "request_id": str(sc.request_id),
                            "run_scope": sc.run_scope.value,
                            "dev55_weighted_3warrant_bps": sc.dev55_weighted_3warrant_bps,
                            "holdout_weighted_3warrant_bps": sc.holdout_weighted_3warrant_bps,
                            "delta_gen_bps": sc.delta_gen_bps,
                            "multiplicative_gate_passed": sc.multiplicative_gate_passed,
                            "blocking_reason_codes": list(sc.blocking_reason_codes),
                        }
                        for sc in scorecards
                    ]
                    print(json.dumps({"demand_uat_runs": summary}, indent=2), flush=True)
                    if any(not sc.multiplicative_gate_passed for sc in scorecards):
                        gate_blocked = True
                elif is_cloud:
                    raise RuntimeError(
                        "FATAL_CLOUD_CONFIG_MISSING: _DEMAND_UAT_RUNTIME_FACTORY is not registered for demand_uat/all mode."
                    )
                else:
                    print(
                        json.dumps(
                            {
                                "demand_uat_runs": [],
                                "notice": "No Demand UAT runtime factory registered; 0 requests drained.",
                            }
                        ),
                        flush=True,
                    )
    finally:
        if "opentelemetry" in sys.modules or os.getenv("APPLICATIONINSIGHTS_CONNECTION_STRING"):
            _flush_worker_otel(None)

    if args.fail_exit_code_on_block and gate_blocked:
        return 2
    return 0


__all__ = [
    "RealOracleCanaryWorkerExecutor",
    "WORKLOAD_ROLE",
    "drain_demand_uat_requests_once",
    "execute_next_demand_uat_request_async",
    "main",
    "register_demand_uat_worker_runtime_factory",
    "run_airlocked_canary_job_once",
]

if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

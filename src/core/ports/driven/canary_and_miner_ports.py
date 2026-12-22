"""Ring 3A Driven Ports for Precedent Miner, Masked Canary Gate & Day-2 Hotfix (`Q-SS-13` / `CA-12..14`).

Pure Python 3.12 Typing Protocols and frozen DTOs (`0` SDKs, `0` floats, `0` `Any`).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol, runtime_checkable
from uuid import UUID

from src.core.contexts.catalog_stewardship.epoch_release.precedent_mining_airlock import (
    PrecedentSourceRecord,
)
from src.core.shared_kernel.demand.demand_canary_cutover_contracts import (
    CanaryHoldoutVaultScope,
    RealOracleCanaryExecutionReceipt,
)
from src.core.shared_kernel.primitives import JsonObject


class HoldoutRuntimeBoundaryViolationError(PermissionError):
    """Raised when non-canary code attempts to read `BLIND_HOLDOUT_30` oracle artifacts."""


class PendingAsyncCanaryError(RuntimeError):
    """Raised when an asynchronous airlocked canary evaluation is still in flight."""

    def __init__(self, message: str = "", *, request_id: str | None = None) -> None:
        super().__init__(message)
        self.request_id = request_id


@dataclass(frozen=True, slots=True)
class Dev55CaseDiffItem:
    """Per-item diff permitted ONLY for `DEV_55` cases (`0` `BLIND_HOLDOUT_30` rows ever instantiate this)."""

    canonical_case_id: str
    item_label: str
    family_code: str
    baseline_model_code: str
    candidate_model_code: str
    ground_truth_model_code: str
    baseline_score_bps: int
    candidate_score_bps: int
    delta_bps: int
    safety_passed: bool


@dataclass(frozen=True, slots=True)
class CanaryEvaluationReceipt:
    """Scalar-masked canary promotion receipt (`0` holdout item model codes or buyer text)."""

    canary_receipt_id: str
    tenant_id: str
    candidate_build_id: str
    baseline_epoch_id: str | None
    baseline_epoch_code: str | None
    canary_mode: str
    is_emergency_hotfix: bool
    dev55_case_count: int
    dev55_baseline_score_bps: int
    dev55_candidate_score_bps: int
    dev55_delta_bps: int
    dev55_item_diffs: tuple[Dev55CaseDiffItem, ...]
    holdout30_case_count: int
    masked_holdout_baseline_bps: int
    masked_holdout_candidate_bps: int
    masked_holdout_delta_bps: int
    masked_holdout_delta_pct_str: str
    candidate_safety_violations: int
    gate_passed: bool
    block_reasons: tuple[str, ...]
    duration_ms: int
    billed_micro_inr: int
    receipt_jcs_sha256: str
    worm_governance_event_id: str | None
    evaluated_at_utc: str


@dataclass(frozen=True, slots=True)
class AnchorShiftRebaseReport:
    """Day-2 cover-page shift anchor rebase receipt (`ocr_spend_micro_inr == 0`)."""

    rebase_receipt_id: str
    tenant_id: str
    family_code: str
    prior_artifact_id: str | None
    new_artifact_id: str
    rebased_anchor_count: int
    unchanged_unit_sha_count: int
    dirty_changed_unit_count: int
    ocr_spend_micro_inr: int
    elapsed_ms: int
    receipt_jcs_sha256: str
    created_at_utc: str


@dataclass(frozen=True, slots=True)
class EmergencyHotfixForkReceipt:
    """1-click `EMERGENCY_SAFETY_HOTFIX_FORK` receipt."""

    hotfix_epoch_id: str
    hotfix_epoch_code: str
    hotfix_merkle_root_sha256: str
    target_family_code: str
    pinned_safety_divisor: str
    paused_feature_build_id: str
    rebased_feature_build_id: str
    canary_receipt: CanaryEvaluationReceipt
    worm_governance_event_id: str
    completed_in_ms: int


@runtime_checkable
class CanaryHoldoutGatePort(Protocol):
    """Airlocked Driven Port (`id-canary-holdout` boundary) returning masked scalar holdout delta."""

    async def evaluate_candidate_build_against_airlocked_holdout(
        self,
        tenant_id: UUID,
        *,
        candidate_build_id: UUID | None = None,
        canary_mode: str = "MODE_B1_SYMBOLIC_ONLY_ZERO_LLM",
        is_emergency_hotfix: bool = False,
        hotfix_target_family: str | None = None,
        simulated_candidate_regression_bps: int = 0,
        simulated_safety_violations: int = 0,
    ) -> CanaryEvaluationReceipt: ...


@runtime_checkable
class PrecedentCanaryRepositoryPort(Protocol):
    """Driven Port: Persists eval split manifests, `DEV_55` dialect candidates, gap tickets, and canary receipts."""

    async def upsert_eval_split_manifest_rows(
        self,
        tenant_id: UUID,
        *,
        rows: Sequence[JsonObject],
    ) -> dict[str, int]: ...

    async def list_eval_split_manifest_rows(
        self,
        tenant_id: UUID,
        *,
        partition_filter: str | None = None,
    ) -> tuple[JsonObject, ...]: ...

    async def save_mined_precedent_candidates_and_gaps(
        self,
        tenant_id: UUID,
        *,
        actor_oid: UUID,
        source_records: Sequence[PrecedentSourceRecord],
        dialect_candidates: Sequence[JsonObject],
        gap_tickets: Sequence[JsonObject],
    ) -> JsonObject: ...

    async def list_dialect_candidates(
        self,
        tenant_id: UUID,
        *,
        status_filter: str | None = None,
    ) -> tuple[JsonObject, ...]: ...

    async def update_dialect_candidate_decision(
        self,
        tenant_id: UUID,
        *,
        actor_oid: UUID,
        dialect_candidate_id: str,
        decision: str,
        rationale: str,
    ) -> JsonObject: ...

    async def list_brochure_gap_tickets(
        self,
        tenant_id: UUID,
        *,
        status_filter: str | None = None,
    ) -> tuple[JsonObject, ...]: ...

    async def update_brochure_gap_ticket_disposition(
        self,
        tenant_id: UUID,
        *,
        actor_oid: UUID,
        gap_ticket_id: str,
        disposition: str,
        resolution_note: str,
    ) -> JsonObject: ...

    async def save_canary_evaluation_receipt(
        self,
        tenant_id: UUID,
        *,
        receipt: CanaryEvaluationReceipt,
    ) -> None: ...

    async def get_latest_canary_receipt(
        self,
        tenant_id: UUID,
    ) -> JsonObject | None: ...

    async def enqueue_async_canary_request(
        self,
        tenant_id: UUID,
        *,
        actor_oid: UUID,
        request_payload: JsonObject,
    ) -> JsonObject: ...

    async def set_family_epoch_holdback(
        self,
        tenant_id: UUID,
        *,
        actor_oid: UUID,
        family_code: str,
        variant_partition_key: str,
        hold_back_to_prior_epoch: bool,
    ) -> JsonObject: ...

    async def list_family_epoch_holdbacks(
        self,
        tenant_id: UUID,
    ) -> dict[tuple[str, str], bool]: ...

    async def save_anchor_shift_rebase_receipt(
        self,
        tenant_id: UUID,
        *,
        report: AnchorShiftRebaseReport,
    ) -> None: ...

    async def save_emergency_hotfix_fork_receipt(
        self,
        tenant_id: UUID,
        *,
        receipt: EmergencyHotfixForkReceipt,
    ) -> None: ...


@runtime_checkable
class CanaryWorkerExecutionPort(Protocol):
    """Airlocked canary-worker execution contract backed strictly by MultiWarrantUATOracle."""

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
    ) -> RealOracleCanaryExecutionReceipt: ...


__all__: tuple[str, ...] = (
    "AnchorShiftRebaseReport",
    "CanaryEvaluationReceipt",
    "CanaryHoldoutGatePort",
    "CanaryWorkerExecutionPort",
    "Dev55CaseDiffItem",
    "EmergencyHotfixForkReceipt",
    "HoldoutRuntimeBoundaryViolationError",
    "PendingAsyncCanaryError",
    "PrecedentCanaryRepositoryPort",
)

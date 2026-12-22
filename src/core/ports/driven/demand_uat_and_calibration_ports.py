"""Ring 3A Driven Ports for Airlocked Demand UAT Dispatch, Safety Overlays & PAVA Calibration (`Q-DS-28`, `Q-DS-29`, `Q-DS-30`).

Pure Python 3.12 Protocols (`0` external SDKs, `0` floats, `0` `Any`, `0` mutable fields).
"""

from __future__ import annotations

from typing import Literal, Protocol, runtime_checkable
from uuid import UUID

from src.core.ports.driven.demand_projection_dtos import Dev55OverlayProposalRecord

from src.core.shared_kernel.demand_pava_calibration_contracts import (
    ExactBpsIsotonicCalibrationMap,
)
from src.core.shared_kernel.demand.demand_uat_airlock_contracts import (
    DemandUatAggregateScorecard,
    DemandUatEvaluationRequest,
    DemandUatRunScope,
)
from src.core.shared_kernel.demand.demand_uat_gate_contracts import (
    Dev55SafetyExceptionOverlayRecord,
)


@runtime_checkable
class AirlockedHoldoutJobDispatchPort(Protocol):
    """Triggers ephemeral canaryEvalJob via Azure ARM SupplyJobStartOperator (jobs/start/action ONLY)."""

    async def dispatch_canary_uat_job_async(
        self,
        *,
        tenant_id: UUID,
        request_id: UUID,
        run_scope: DemandUatRunScope,
    ) -> str: ...


@runtime_checkable
class DemandUatAirlockRepositoryPort(Protocol):
    """Chiral PG16 repository over 042 demand_uat_evaluation_requests and WORM demand_uat_evaluation_runs."""

    async def enqueue_demand_uat_request_async(
        self,
        *,
        request: DemandUatEvaluationRequest,
    ) -> DemandUatEvaluationRequest: ...

    async def list_demand_uat_scorecards_ro_async(
        self,
        *,
        tenant_id: UUID,
        limit: int = 25,
    ) -> tuple[DemandUatAggregateScorecard, ...]: ...

    async def claim_next_queued_demand_uat_request_async(
        self,
        *,
        tenant_id: UUID,
        worker_execution_id: str,
        azure_job_execution_name: str | None = None,
    ) -> DemandUatEvaluationRequest | None: ...

    async def record_airlocked_uat_scorecard_worm_async(
        self,
        *,
        scorecard: DemandUatAggregateScorecard,
    ) -> DemandUatAggregateScorecard: ...


@runtime_checkable
class DemandUatSafetyOverlayRepositoryPort(Protocol):
    """Chiral PG16 repository over append-only WORM 042 demand_uat_safety_exception_overlays."""

    async def list_active_dev55_overlays_ro_async(
        self,
        *,
        tenant_id: UUID,
    ) -> tuple[Dev55SafetyExceptionOverlayRecord, ...]:
        """Returns non-superseded RATIFIED_ACTIVE WORM tip rows inside tenant_scoped_read_tx."""
        ...

    async def append_ratified_dev55_overlay_worm_async(
        self,
        *,
        overlay: Dev55SafetyExceptionOverlayRecord,
    ) -> Dev55SafetyExceptionOverlayRecord: ...


@runtime_checkable
class DemandCalibrationRepositoryPort(Protocol):
    """Chiral PG16 repository over append-only WORM isotonic calibration maps."""

    async def get_calibration_map_by_sha256_ro_async(
        self,
        *,
        tenant_id: UUID,
        calibration_map_sha256: str,
    ) -> ExactBpsIsotonicCalibrationMap | None: ...

    async def get_latest_active_calibration_map_ro_async(
        self,
        *,
        tenant_id: UUID,
        model_slot_name: str,
        model_weight_epoch: str,
    ) -> ExactBpsIsotonicCalibrationMap | None: ...

    async def persist_calibration_map_worm_async(
        self,
        *,
        calibration_map: ExactBpsIsotonicCalibrationMap,
    ) -> ExactBpsIsotonicCalibrationMap: ...


@runtime_checkable
class DemandDev55OverlayProposalRepositoryPort(Protocol):
    """Chiral PG16 repository over `067.sql` `demand_dev55_overlay_proposals` (`BUG-08` / `BUG-28`)."""

    async def create_dev55_overlay_proposal_async(
        self,
        *,
        proposal: Dev55OverlayProposalRecord,
    ) -> Dev55OverlayProposalRecord: ...

    async def get_dev55_overlay_proposal_ro_async(
        self,
        *,
        tenant_id: UUID,
        proposal_id: UUID,
    ) -> Dev55OverlayProposalRecord | None: ...

    async def list_dev55_overlay_proposals_ro_async(
        self,
        *,
        tenant_id: UUID,
        status_filter: Literal["PENDING_PEER_ADJUDICATION", "RATIFIED_ACTIVE", "REJECTED"] | None = None,
    ) -> tuple[Dev55OverlayProposalRecord, ...]: ...

    async def resolve_dev55_overlay_proposal_async(
        self,
        *,
        tenant_id: UUID,
        proposal_id: UUID,
        new_status: Literal["RATIFIED_ACTIVE", "REJECTED"],
        adjudicator_oid: UUID,
        adjudication_note: str = "",
    ) -> Dev55OverlayProposalRecord: ...


__all__: tuple[str, ...] = (
    "AirlockedHoldoutJobDispatchPort",
    "DemandCalibrationRepositoryPort",
    "DemandDev55OverlayProposalRepositoryPort",
    "DemandUatAirlockRepositoryPort",
    "DemandUatSafetyOverlayRepositoryPort",
    "Dev55OverlayProposalRecord",
)

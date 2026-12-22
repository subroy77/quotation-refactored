"""Ring 3A Driving Ports for Demand Control Room Governance, UAT Airlock & PAVA Calibration (`Q-DS-27`, `D-05`, `D-06 § 3.2`).

Pure Python 3.12 Protocols and frozen DTOs (`0` external SDKs, `0` floats, `0` `Any`, `0` mutable fields).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Protocol, runtime_checkable
from uuid import UUID

from src.core.ports.driven.demand_projection_dtos import (
    CalibrationCohortProvenanceLiteral,
    DemandQueueTelemetrySnapshot as DemandQueueTelemetrySnapshot,
    Dev55OverlayProposalRecord as Dev55OverlayProposalRecord,
    UnifiedSafetyCockpitItemRecord as UnifiedSafetyCockpitItemRecord,
    UnifiedSafetyCockpitSnapshot as UnifiedSafetyCockpitSnapshot,
)
from src.core.shared_kernel.demand.demand_autonomy_governance_contracts import (
    DemandAutonomyKillSwitchState,
    DemandControlRoomOverviewSnapshot,
    DemandKillSwitchActionKind,
    DemandKillSwitchAuditEvent,
    DemandQosPolicySpec,
    NurseryRolloutStage,
    QuoteAutonomyTier,
)
from src.core.shared_kernel.demand.demand_finops_contracts import DemandFinOpsEnvelopeSpec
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
    SafetyExceptionAdjudicationStatus,
    SafetyExceptionClass,
)
from src.core.shared_kernel.identity_and_governance import (
    AuthenticatedPrincipal,
    StepUpPrincipalAttestation,
)


@dataclass(frozen=True, slots=True)
class DemandControlRoomReadView:
    """ETag-aware Route #21 Control Room wrapper preserving D-05 DemandControlRoomOverviewSnapshot."""

    weak_etag: str
    not_modified_304: bool = False
    snapshot: DemandControlRoomOverviewSnapshot | None = None


@dataclass(frozen=True, slots=True)
class DemandUatRunsSnapshot:
    """Read-only aggregate UAT evaluation requests and scorecards (zero holdout IDs)."""

    requests: tuple[DemandUatEvaluationRequest, ...]
    scorecards: tuple[DemandUatAggregateScorecard, ...]
    weak_etag: str
    not_modified_304: bool = False


@dataclass(frozen=True, slots=True)
class Dev55SafetyOverlaysSnapshot:
    """Read-only DEV-55 adjudicated safety exception overlay ledger."""

    overlays: tuple[Dev55SafetyExceptionOverlayRecord, ...]
    overlay_bundle_sha256: str
    weak_etag: str
    not_modified_304: bool = False


@dataclass(frozen=True, slots=True)
class CalibrationMapsSnapshot:
    """Read-only isotonic calibration map registry."""

    calibration_maps: tuple[ExactBpsIsotonicCalibrationMap, ...]
    weak_etag: str
    not_modified_304: bool = False


@runtime_checkable
class DemandGovernanceDrivingPort(Protocol):
    """Driving Port (`demand_governance_driving_port.py`): Inbound use-case contract for `/api/v1/governance/demand/**`."""

    async def read_demand_control_room_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        recent_audit_limit: int = 20,
        if_none_match_etag: str | None = None,
    ) -> DemandControlRoomReadView: ...

    async def mutate_demand_kill_switch_or_tier_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        action_kind: DemandKillSwitchActionKind,
        new_autonomy_tier: QuoteAutonomyTier,
        new_nursery_stage: NurseryRolloutStage,
        emergency_kill_switch_engaged: bool,
        reason_text: str,
        revocation_checked_fail_closed: bool,
    ) -> tuple[DemandAutonomyKillSwitchState, DemandKillSwitchAuditEvent]: ...

    async def update_demand_finops_envelope_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        envelope: DemandFinOpsEnvelopeSpec,
        reason_text: str,
        revocation_checked_fail_closed: bool,
    ) -> DemandFinOpsEnvelopeSpec: ...

    async def update_demand_qos_policy_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        qos_policy: DemandQosPolicySpec,
        reason_text: str,
        revocation_checked_fail_closed: bool,
    ) -> tuple[DemandAutonomyKillSwitchState, DemandKillSwitchAuditEvent]: ...


@runtime_checkable
class DemandUatAndCalibrationDrivingPort(Protocol):
    """Inbound Driving Port covering Routes #25-#30 under /api/v1/uat/* (43rd Demand Protocol)."""

    async def enqueue_demand_uat_run_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        run_scope: DemandUatRunScope,
        cartridge_epoch_sha256: str,
        calibration_map_sha256: str,
        overlay_bundle_sha256: str,
        revocation_checked_fail_closed: bool = True,
    ) -> DemandUatEvaluationRequest: ...

    async def list_demand_uat_runs_ro_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        limit: int = 50,
        if_none_match_etag: str | None = None,
    ) -> DemandUatRunsSnapshot: ...

    async def list_dev55_safety_overlays_ro_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        if_none_match_etag: str | None = None,
    ) -> Dev55SafetyOverlaysSnapshot: ...

    async def ratify_dev55_safety_overlay_async(
        self,
        *,
        approver_principal: AuthenticatedPrincipal,
        proposer_attestation: StepUpPrincipalAttestation,
        case_id: str,
        item_tag_or_slot_key: str,
        exception_class: SafetyExceptionClass,
        historical_offer_defect_summary: str,
        expected_safe_system_verdict: str,
        buyer_clause_evidence_sha256: str,
        buyer_clause_evidence_blob_uri: str | None,
        adjudication_status: SafetyExceptionAdjudicationStatus,
        supersedes_overlay_id: UUID | None,
        revocation_checked_fail_closed: bool = True,
    ) -> Dev55SafetyExceptionOverlayRecord: ...

    async def list_calibration_maps_ro_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        if_none_match_etag: str | None = None,
    ) -> CalibrationMapsSnapshot: ...

    async def fit_isotonic_calibration_map_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        model_slot_name: str,
        model_weight_epoch: str,
        cohort_provenance_kind: CalibrationCohortProvenanceLiteral,
        calibration_cohort_manifest_blob_uri: str | None,
        revocation_checked_fail_closed: bool = True,
    ) -> ExactBpsIsotonicCalibrationMap: ...

    async def propose_dev55_safety_overlay_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        case_id: str,
        item_tag_or_slot_key: str,
        exception_class: SafetyExceptionClass,
        historical_offer_defect_summary: str,
        expected_safe_system_verdict: str,
        buyer_clause_evidence_sha256: str,
        buyer_clause_evidence_blob_uri: str | None = None,
        supersedes_overlay_id: UUID | None = None,
        revocation_checked_fail_closed: bool = True,
    ) -> Dev55OverlayProposalRecord: ...

    async def adjudicate_dev55_safety_overlay_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        proposal_id: UUID,
        decision: Literal["RATIFY_ACTIVE", "REJECT"],
        adjudication_note: str = "",
        revocation_checked_fail_closed: bool = True,
    ) -> Dev55OverlayProposalRecord: ...


@runtime_checkable
class DemandSafetyCockpitAndTelemetryDrivingPort(Protocol):
    """Sibling Driving Port for `/api/v1/governance/demand/safety-cockpit` & `/queue-telemetry` (`BUG-07` / `BUG-28`)."""

    async def read_demand_safety_cockpit_ro_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
    ) -> UnifiedSafetyCockpitSnapshot: ...

    async def read_demand_queue_telemetry_ro_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
    ) -> DemandQueueTelemetrySnapshot: ...


__all__: tuple[str, ...] = (
    "CalibrationCohortProvenanceLiteral",
    "CalibrationMapsSnapshot",
    "DemandControlRoomReadView",
    "DemandGovernanceDrivingPort",
    "DemandQueueTelemetrySnapshot",
    "DemandSafetyCockpitAndTelemetryDrivingPort",
    "DemandUatAndCalibrationDrivingPort",
    "DemandUatRunsSnapshot",
    "Dev55OverlayProposalRecord",
    "Dev55SafetyOverlaysSnapshot",
    "UnifiedSafetyCockpitItemRecord",
    "UnifiedSafetyCockpitSnapshot",
)

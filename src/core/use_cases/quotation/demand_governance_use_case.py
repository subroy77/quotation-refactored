"""Ring 3B Use Case: Demand Control Room, UAT Airlock, DEV-55 Overlays & PAVA Calibration (`demand_governance_use_case.py`).

Pure Python 3.12 async orchestrator (`0` external SDKs, `0` adapter imports, `0` floats, `0` `math`,
`0` `Any`, `0` persistence handles, `0` tenant/brand/country literals, `0` holdout IDs). Enforces:
- Asymmetric kill-switch & autonomy tier governance (`validate_kill_switch_mutation_authority`,
  `resolve_effective_quote_autonomy_tier`, `evaluate_demand_qos_aimd_admission`)
- Wall-4 FinOps envelope mutations (`compute_complexity_proxy_case_ceiling_micro_inr`) with Ed25519 signing
- Hardware-airlocked UAT request enqueue & ephemeral canary job dispatch (`DemandUatAirlockRepositoryPort`,
  `AirlockedHoldoutJobDispatchPort`) plus non-compensatory 5-conjunct Multiplicative UAT Gate evaluation
  (`compute_dev55_overlay_bundle_sha256`, `compute_ppi_rectified_prose_verdict`,
  `evaluate_wald_sprt_pass_k_short_circuit`, `evaluate_multiplicative_uat_gate`)
- Distinct two-human DEV-55 safety exception overlay ratification (`Dev55SafetyExceptionOverlayRecord`)
- Exogenous pure-integer PAVA calibration fitting (`fit_exact_integer_pava_knots_bps`,
  `compute_exact_ece_bps`, `compute_exact_brier_bps`, `compute_calibration_map_jcs_sha256`) preserving
  immutable Ring-0 thresholds (`IMMUTABLE_RING0_BAND_THRESHOLDS_BPS`)
- Independent 060 read-audit logging (`CONTROL_ROOM_OVERVIEW_READ`, `UAT_RUNS_READ`,
  `UAT_OVERLAY_READ`, `CALIBRATION_MAP_READ`) strictly outside read-only transactions
- Exact protocol parity with both `DemandGovernanceDrivingPort` and `DemandUatAndCalibrationDrivingPort`
"""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timezone
from decimal import Decimal
import hashlib
import json
import re
from typing import Literal
from uuid import UUID, uuid4

from src.core.contexts.platform_operations.demand_autonomy_and_qos_policy import (
    evaluate_demand_qos_aimd_admission,
    resolve_effective_quote_autonomy_tier,
    validate_kill_switch_mutation_authority,
)
from src.core.contexts.platform_operations.demand_finops_governor import (
    compute_complexity_proxy_case_ceiling_micro_inr,
)
from src.core.ports.driven.demand_control_room_ports import (
    DemandControlRoomRepositoryPort,
    DemandQueueTelemetryReadPort,
)
from src.core.ports.driven.demand_projection_dtos import (
    DemandQueueTelemetrySnapshot,
    Dev55OverlayProposalRecord,
    UnifiedSafetyCockpitItemRecord,
    UnifiedSafetyCockpitSnapshot,
)
from src.core.ports.driven.demand_uat_and_calibration_ports import (
    AirlockedHoldoutJobDispatchPort,
    DemandCalibrationRepositoryPort,
    DemandDev55OverlayProposalRepositoryPort,
    DemandUatAirlockRepositoryPort,
    DemandUatSafetyOverlayRepositoryPort,
)
from src.core.ports.driven.platform_observability_and_ops_ports import (
    SupplyCompilationBrakeRepositoryPort,
    SupplyGovernanceProposalRepositoryPort,
    SupplyProposalStatus,
)
from src.core.ports.driven.platform_vault_finops_worm_ports import (
    CatalogBlobVaultPort,
    GovernanceWormNotaryPort,
)
from src.core.ports.driven.unit_of_work_and_security_ports import (
    ReadAuditEventPort,
    ReadAuditEventRecord,
)
from src.core.ports.driving.demand_governance_driving_port import (
    CalibrationCohortProvenanceLiteral,
    CalibrationMapsSnapshot,
    DemandControlRoomReadView,
    DemandGovernanceDrivingPort,
    DemandSafetyCockpitAndTelemetryDrivingPort,
    DemandUatAndCalibrationDrivingPort,
    DemandUatRunsSnapshot,
    Dev55SafetyOverlaysSnapshot,
)
from src.core.shared_kernel.demand.demand_autonomy_governance_contracts import (
    DemandAutonomyKillSwitchState,
    DemandKillSwitchActionKind,
    DemandKillSwitchAuditEvent,
    DemandQosLane,
    DemandQosPolicySpec,
    NurseryRolloutStage,
    QuoteAutonomyTier,
)
from src.core.shared_kernel.demand.demand_finops_contracts import (
    DemandComplexityProxyCeilingInput,
    DemandFinOpsEnvelopeSpec,
)
from src.core.shared_kernel.demand_pava_calibration_contracts import (
    ExactBpsIsotonicCalibrationMap,
    IMMUTABLE_RING0_BAND_THRESHOLDS_BPS,
    compute_calibration_map_jcs_sha256,
    compute_exact_brier_bps,
    compute_exact_ece_bps,
    evaluate_monotone_step_bps,
    fit_exact_integer_pava_knots_bps,
)
from src.core.shared_kernel.demand.demand_uat_airlock_contracts import (
    ALLOWED_UAT_REQUEST_AUTH_MODES,
    DemandUatEvaluationRequest,
    DemandUatExecutionStatus,
    DemandUatRunScope,
)
from src.core.shared_kernel.demand.demand_uat_gate_contracts import (
    Dev55SafetyExceptionOverlayRecord,
    MultiplicativeUatGateVerdict,
    PassKReliabilitySummary,
    PpiProseRectificationInput,
    PpiProseRectificationVerdict,
    SafetyExceptionAdjudicationStatus,
    SafetyExceptionClass,
)
from src.core.shared_kernel.identity_and_governance import (
    AuthSchemeKind,
    AuthenticatedPrincipal,
    MAX_SAFETY_SIGN_AUTH_AGE_SECONDS,
    StepUpPrincipalAttestation,
    StepUpReauthRequiredError,
    SystemPermission,
    SystemRole,
)
from src.core.shared_kernel.primitives import TenantId
from src.core.shared_kernel.worm_ledger import (
    DEMAND_WORKBENCH_KEY_ROLE_SCOPE,
    canonicalize_jcs_bytes,
)
from src.core.systems.multiplicative_uat_gate import (
    compute_dev55_overlay_bundle_sha256,
    compute_ppi_rectified_prose_verdict,
    evaluate_multiplicative_uat_gate,
    evaluate_wald_sprt_pass_k_short_circuit,
)

_BLOB_URI_RE = re.compile(r"\Ablob://([a-z0-9][a-z0-9-]{2,62})/([^\s]+)\Z", re.ASCII)
_BLIND_HOLDOUT_VAULT_CONTAINER = "eval-blind-holdout-vault"


def _targets_blind_holdout_vault(blob_uri: str) -> bool:
    """True when `blob_uri` names the blind-holdout container, however it is padded or cased.

    Whitespace and case are removed before the comparison, so the answer is the same for the
    value as typed and for the value after the later `strip()`.
    """
    normalized = "".join(blob_uri.split()).lower()
    if not normalized.startswith("blob://"):
        return False
    container = normalized[len("blob://") :].split("/", 1)[0]
    return container == _BLIND_HOLDOUT_VAULT_CONTAINER


from src.core.ports.driven.demand_use_case_extension_ports import (
    CalibrationCohortSamplesReadPort,
    DemandTriageAndReleaseClosurePort,
    DemandUatAndCalibrationReadExtensionPort,
)


def _parse_calibration_manifest_bytes(raw_bytes: bytes) -> tuple[tuple[int, int], ...]:
    parsed = json.loads(raw_bytes.decode("utf-8"))
    if isinstance(parsed, dict):
        raw_samples = parsed.get("samples_bps", [])
    elif isinstance(parsed, list):
        raw_samples = parsed
    else:
        raise ValueError("CALIBRATION_MANIFEST_INVALID_JSON_SHAPE")

    pairs: list[tuple[int, int]] = []
    for entry in raw_samples:
        if isinstance(entry, (list, tuple)) and len(entry) == 2:
            raw_bps, outcome = entry[0], entry[1]
        elif isinstance(entry, dict):
            raw_bps, outcome = entry.get("raw_bps"), entry.get("outcome")
        else:
            raise ValueError("CALIBRATION_MANIFEST_INVALID_SAMPLE_ENTRY")
        if (
            isinstance(raw_bps, bool)
            or not isinstance(raw_bps, int)
            or isinstance(outcome, bool)
            or outcome not in (0, 1)
        ):
            raise ValueError("CALIBRATION_MANIFEST_NON_INTEGER_SAMPLE")
        pairs.append((raw_bps, outcome))
    return tuple(pairs)


def _assert_fresh_step_up(principal: AuthenticatedPrincipal) -> None:
    if (
        isinstance(principal.auth_age_seconds, bool)
        or principal.auth_age_seconds < 0
        or principal.auth_age_seconds > MAX_SAFETY_SIGN_AUTH_AGE_SECONDS
    ):
        raise StepUpReauthRequiredError("GOVERNANCE_STEP_UP_REAUTH_REQUIRED_GT_900S")


class DemandGovernanceUseCase(
    DemandGovernanceDrivingPort,
    DemandUatAndCalibrationDrivingPort,
    DemandSafetyCockpitAndTelemetryDrivingPort,
):
    """Unified 14-route inbound Driving Port for Control Room Governance, Safety Cockpit, Queue Telemetry, UAT Airlock & PAVA Calibration."""

    def __init__(
        self,
        *,
        control_room_repo: DemandControlRoomRepositoryPort,
        worm_notary: GovernanceWormNotaryPort,
        uat_airlock_repo: DemandUatAirlockRepositoryPort | None = None,
        uat_dispatch: AirlockedHoldoutJobDispatchPort | None = None,
        overlay_repo: DemandUatSafetyOverlayRepositoryPort | None = None,
        dev55_proposal_repo: DemandDev55OverlayProposalRepositoryPort | None = None,
        calibration_repo: DemandCalibrationRepositoryPort | None = None,
        calibration_samples_port: CalibrationCohortSamplesReadPort | None = None,
        uat_read_extension_port: DemandUatAndCalibrationReadExtensionPort | None = None,
        queue_telemetry_repo: DemandQueueTelemetryReadPort | None = None,
        triage_closure_repo: DemandTriageAndReleaseClosurePort | None = None,
        supply_proposal_repo: SupplyGovernanceProposalRepositoryPort | None = None,
        supply_brake_repo: SupplyCompilationBrakeRepositoryPort | None = None,
        blob_vault: CatalogBlobVaultPort | None = None,
        read_audit_port: ReadAuditEventPort | None = None,
    ) -> None:
        self._control_room_repo = control_room_repo
        self._worm_notary = worm_notary
        self._uat_airlock_repo = uat_airlock_repo
        self._uat_dispatch = uat_dispatch
        self._overlay_repo = overlay_repo
        self._dev55_proposal_repo = (
            dev55_proposal_repo
            if dev55_proposal_repo is not None
            else (
                overlay_repo
                if isinstance(overlay_repo, DemandDev55OverlayProposalRepositoryPort)
                else None
            )
        )
        self._calibration_repo = calibration_repo
        self._calibration_samples_port = calibration_samples_port
        self._uat_read_extension_port = uat_read_extension_port
        self._queue_telemetry_repo = (
            queue_telemetry_repo
            if queue_telemetry_repo is not None
            else (
                control_room_repo
                if isinstance(control_room_repo, DemandQueueTelemetryReadPort)
                else None
            )
        )
        self._triage_closure_repo = triage_closure_repo
        self._supply_proposal_repo = supply_proposal_repo
        self._supply_brake_repo = supply_brake_repo
        self._blob_vault = blob_vault
        self._read_audit_port = read_audit_port

    async def _append_case_optional_read_audit(
        self,
        *,
        principal: AuthenticatedPrincipal,
        action_code: str,
        resource_digest_sha256: str,
    ) -> None:
        if self._read_audit_port is None:
            return
        await self._read_audit_port.append_read_audit_event_async(
            event=ReadAuditEventRecord(
                event_id=uuid4(),
                tenant_id=TenantId.from_any(principal.tenant_id),
                actor_oid=principal.entra_oid,
                action_code=action_code,
                quote_case_uuid=None,
                revision_label=None,
                resource_digest_sha256=resource_digest_sha256,
            )
        )

    @staticmethod
    def evaluate_uat_release_gate_bundle(
        *,
        ppi_input: PpiProseRectificationInput,
        tier_a_dual_replay_zero_variance: bool,
        tier_b_case_trial_outcomes: tuple[tuple[bool, ...], ...],
        tier_b_trials_k: int,
        unadjudicated_dev55_safety_failures: int,
        holdout_safety_failures: int,
        fact_bound_prose_fabrications: int,
        w_exact_bps: int,
        w_cone_bps: int,
        w_abstain_bps: int,
        dev55_weighted_bps: int,
        holdout_weighted_bps: int | None,
        active_overlays: tuple[Dev55SafetyExceptionOverlayRecord, ...],
        require_blind_holdout: bool = True,
        calibration_ece_post_bps: int = 0,
        max_ece_bps: int = 200,
    ) -> tuple[PpiProseRectificationVerdict, PassKReliabilitySummary, MultiplicativeUatGateVerdict]:
        """Pure deterministic evaluation of PPI prose rectification, Wald SPRT pass^k & 5-conjunct UAT gate."""
        ppi_verdict = compute_ppi_rectified_prose_verdict(ppi_input)
        pass_k_summary = evaluate_wald_sprt_pass_k_short_circuit(
            tier_a_dual_replay_zero_variance=tier_a_dual_replay_zero_variance,
            tier_b_case_trial_outcomes=tier_b_case_trial_outcomes,
            tier_b_trials_k=tier_b_trials_k,
        )
        overlay_bundle_sha = compute_dev55_overlay_bundle_sha256(active_overlays)
        gate_verdict = evaluate_multiplicative_uat_gate(
            unadjudicated_dev55_safety_failures=unadjudicated_dev55_safety_failures,
            holdout_safety_failures=holdout_safety_failures,
            fact_bound_prose_fabrications=fact_bound_prose_fabrications,
            ppi_verdict=ppi_verdict,
            w_exact_bps=w_exact_bps,
            w_cone_bps=w_cone_bps,
            w_abstain_bps=w_abstain_bps,
            dev55_weighted_bps=dev55_weighted_bps,
            holdout_weighted_bps=holdout_weighted_bps,
            overlay_bundle_sha256=overlay_bundle_sha,
            require_blind_holdout=require_blind_holdout,
            calibration_ece_post_bps=calibration_ece_post_bps,
            max_ece_bps=max_ece_bps,
        )
        return ppi_verdict, pass_k_summary, gate_verdict

    async def read_demand_control_room_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        recent_audit_limit: int = 20,
        if_none_match_etag: str | None = None,
    ) -> DemandControlRoomReadView:
        """Read-only Control Room overview with Weak-ETag 304 and CONTROL_ROOM_OVERVIEW_READ audit."""
        if not principal.has_permission(SystemPermission.VIEW_WORKBENCH_AND_INVENTORY):
            raise PermissionError("CONTROL_ROOM_READ_REQUIRES_VIEW_WORKBENCH_AND_INVENTORY")
        if isinstance(recent_audit_limit, bool) or not isinstance(recent_audit_limit, int) or recent_audit_limit < 1:
            raise ValueError("RECENT_AUDIT_LIMIT_MUST_BE_POSITIVE_INT")

        snapshot = await self._control_room_repo.get_control_room_overview(
            principal.tenant_id,
            recent_audit_limit=recent_audit_limit,
        )
        digest = hashlib.sha256(snapshot.snapshot_etag_seed.encode("utf-8")).hexdigest()
        weak_etag = f'W/"ctrl:{digest[:16]}"'

        await self._append_case_optional_read_audit(
            principal=principal,
            action_code="CONTROL_ROOM_OVERVIEW_READ",
            resource_digest_sha256=digest,
        )

        if if_none_match_etag is not None and if_none_match_etag.strip() == weak_etag:
            return DemandControlRoomReadView(
                weak_etag=weak_etag,
                not_modified_304=True,
                snapshot=None,
            )
        return DemandControlRoomReadView(
            weak_etag=weak_etag,
            not_modified_304=False,
            snapshot=snapshot,
        )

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
    ) -> tuple[DemandAutonomyKillSwitchState, DemandKillSwitchAuditEvent]:
        """Enforce asymmetric brake vs step-up authority and atomically record WORM posture mutation."""
        if not reason_text.strip():
            raise ValueError("KILL_SWITCH_MUTATION_REASON_REQUIRED")
        validate_kill_switch_mutation_authority(
            principal=principal,
            action_kind=action_kind,
            revocation_checked_fail_closed=revocation_checked_fail_closed,
        )
        _expected_effective = resolve_effective_quote_autonomy_tier(
            configured_tier=new_autonomy_tier,
            emergency_kill_switch_engaged=emergency_kill_switch_engaged,
        )
        current_state = await self._control_room_repo.get_effective_autonomy_state(
            principal.tenant_id
        )
        token_uti_sha = hashlib.sha256(principal.token_uti.encode("utf-8")).hexdigest()
        new_state, audit_event = await self._control_room_repo.record_autonomy_or_qos_mutation(
            tenant_id=principal.tenant_id,
            action_kind=action_kind,
            new_autonomy_tier=new_autonomy_tier,
            new_nursery_stage=new_nursery_stage,
            emergency_kill_switch_engaged=emergency_kill_switch_engaged,
            qos_policy=current_state.qos_policy,
            reason_text=reason_text.strip(),
            actor_entra_oid=principal.entra_oid,
            actor_auth_mode=principal.auth_scheme,
            actor_token_uti_sha256=token_uti_sha,
            actor_auth_age_seconds=principal.auth_age_seconds,
        )
        if new_state.effective_autonomy_tier is not _expected_effective:
            raise ValueError("EFFECTIVE_AUTONOMY_TIER_PROJECTION_MISMATCH")
        return new_state, audit_event

    async def update_demand_finops_envelope_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        envelope: DemandFinOpsEnvelopeSpec,
        reason_text: str,
        revocation_checked_fail_closed: bool,
    ) -> DemandFinOpsEnvelopeSpec:
        """Validate FinOps step-up authority, C-F01 ceiling sanity, Ed25519 sign, and update 041 envelope."""
        if not reason_text.strip():
            raise ValueError("FINOPS_ENVELOPE_UPDATE_REASON_REQUIRED")
        if envelope.tenant_id != principal.tenant_id:
            raise PermissionError("FINOPS_ENVELOPE_CROSS_TENANT_MUTATION_FORBIDDEN")

        validate_kill_switch_mutation_authority(
            principal=principal,
            action_kind=DemandKillSwitchActionKind.QOS_POLICY_UPDATED,
            revocation_checked_fail_closed=revocation_checked_fail_closed,
        )

        baseline_ceiling = compute_complexity_proxy_case_ceiling_micro_inr(
            DemandComplexityProxyCeilingInput(
                functional_group_count=1,
                uncached_raster_page_count=0,
                has_statutory_regime=False,
                is_cross_pdf_compound_archetype=False,
                envelope=envelope,
            )
        )
        if baseline_ceiling <= 0:
            raise ValueError("COMPUTED_CASE_CEILING_MUST_BE_POSITIVE")

        signable_bytes = canonicalize_jcs_bytes(
            {
                "actor_oid": str(principal.entra_oid),
                "baseline_case_ceiling_micro_inr": baseline_ceiling,
                "daily_demand_soft_cap_micro_inr": envelope.daily_demand_soft_cap_micro_inr,
                "engineer_assist_attention_value_micro_inr": envelope.engineer_assist_attention_value_micro_inr,
                "monthly_demand_ceiling_micro_inr": envelope.monthly_demand_ceiling_micro_inr,
                "per_quote_hard_cap_micro_inr": envelope.per_quote_hard_cap_micro_inr,
                "reason": reason_text.strip(),
                "shadow_canary_monthly_cap_micro_inr": envelope.shadow_canary_monthly_cap_micro_inr,
                "tenant_id": str(envelope.tenant_id),
                "tranche_lease_ttl_seconds": envelope.tranche_lease_ttl_seconds,
            }
        )
        notary_key_id, _pub_hex, ed25519_sig_hex = self._worm_notary.sign_jcs_payload_raw(
            signable_bytes
        )
        return await self._control_room_repo.update_finops_envelope(
            envelope=envelope,
            actor_oid=principal.entra_oid,
            actor_display_name=principal.display_name,
            reason=reason_text.strip(),
            notary_key_id=notary_key_id,
            notary_ed25519_sig_hex=ed25519_sig_hex,
            worm_event_id=uuid4(),
        )

    async def update_demand_qos_policy_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        qos_policy: DemandQosPolicySpec,
        reason_text: str,
        revocation_checked_fail_closed: bool,
    ) -> tuple[DemandAutonomyKillSwitchState, DemandKillSwitchAuditEvent]:
        """Validate FINOPS_ADMIN step-up, non-starvation P0 WFQ/AIMD check & record WORM QoS update."""
        if not reason_text.strip():
            raise ValueError("QOS_POLICY_UPDATE_REASON_REQUIRED")
        validate_kill_switch_mutation_authority(
            principal=principal,
            action_kind=DemandKillSwitchActionKind.QOS_POLICY_UPDATED,
            revocation_checked_fail_closed=revocation_checked_fail_closed,
        )
        p0_decision = evaluate_demand_qos_aimd_admission(
            lane=DemandQosLane.P0_LIVE_INTERACTIVE,
            policy=qos_policy,
            current_worker_ceiling=qos_policy.aimd_max_demand_workers,
            runnable_queue_depth=0,
            throttle_signal_observed=False,
            finops_shed_p2=False,
        )
        if not p0_decision.admitted:
            raise ValueError(f"QOS_POLICY_STARVES_P0_LANE:{p0_decision.reason_code}")

        current_state = await self._control_room_repo.get_effective_autonomy_state(
            principal.tenant_id
        )
        token_uti_sha = hashlib.sha256(principal.token_uti.encode("utf-8")).hexdigest()
        return await self._control_room_repo.record_autonomy_or_qos_mutation(
            tenant_id=principal.tenant_id,
            action_kind=DemandKillSwitchActionKind.QOS_POLICY_UPDATED,
            new_autonomy_tier=current_state.configured_autonomy_tier,
            new_nursery_stage=current_state.nursery_rollout_stage,
            emergency_kill_switch_engaged=current_state.emergency_kill_switch_engaged,
            qos_policy=qos_policy,
            reason_text=reason_text.strip(),
            actor_entra_oid=principal.entra_oid,
            actor_auth_mode=principal.auth_scheme,
            actor_token_uti_sha256=token_uti_sha,
            actor_auth_age_seconds=principal.auth_age_seconds,
        )

    async def enqueue_demand_uat_run_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        run_scope: DemandUatRunScope,
        cartridge_epoch_sha256: str,
        calibration_map_sha256: str,
        overlay_bundle_sha256: str,
        revocation_checked_fail_closed: bool = True,
    ) -> DemandUatEvaluationRequest:
        """Enqueue a tenant-scoped Demand UAT request and trigger the ephemeral airlocked canary job."""
        if not revocation_checked_fail_closed:
            raise PermissionError("UAT_RUN_STRICT_JWT_REVOCATION_CHECK_REQUIRED")
        allowed = (
            principal.has_permission(SystemPermission.GOVERN_FINOPS_BUDGET_AND_KILL_SWITCH)
            or principal.has_permission(SystemPermission.RATIFY_STATUTORY_CERT_OR_SAFETY_REVOKE)
            or principal.has_permission(SystemPermission.PROMOTE_ROUTINE_NON_SAFETY_EPOCH)
        )
        if not allowed:
            raise PermissionError("UAT_RUN_ENQUEUE_REQUIRES_GOVERNANCE_OR_STEWARD_PERMISSION")
        if run_scope is DemandUatRunScope.RELEASE_GATE_BLIND_HOLDOUT:
            _assert_fresh_step_up(principal)
        if self._uat_airlock_repo is None:
            raise RuntimeError("DEMAND_UAT_AIRLOCK_REPOSITORY_PORT_REQUIRED")

        auth_mode = principal.auth_scheme
        if auth_mode not in ALLOWED_UAT_REQUEST_AUTH_MODES:
            raise PermissionError(f"UNSUPPORTED_UAT_REQUEST_AUTH_MODE:{auth_mode}")

        now_utc = datetime.now(timezone.utc)
        req = DemandUatEvaluationRequest(
            request_id=uuid4(),
            tenant_id=principal.tenant_id,
            run_scope=run_scope,
            cartridge_epoch_sha256=cartridge_epoch_sha256.strip().lower(),
            calibration_map_sha256=calibration_map_sha256.strip().lower(),
            overlay_bundle_sha256=overlay_bundle_sha256.strip().lower(),
            requested_by_entra_oid=principal.entra_oid,
            requested_auth_mode=auth_mode,
            status=DemandUatExecutionStatus.QUEUED_FOR_CANARY_JOB,
            azure_job_execution_name=None,
            created_at_utc=now_utc,
        )
        persisted = await self._uat_airlock_repo.enqueue_demand_uat_request_async(request=req)

        if self._uat_dispatch is not None:
            exec_name = await self._uat_dispatch.dispatch_canary_uat_job_async(
                tenant_id=principal.tenant_id,
                request_id=persisted.request_id,
                run_scope=run_scope,
            )
            return replace(persisted, azure_job_execution_name=exec_name)
        return persisted

    async def list_demand_uat_runs_ro_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        limit: int = 50,
        if_none_match_etag: str | None = None,
    ) -> DemandUatRunsSnapshot:
        """Read-only aggregate UAT runs & scorecards (0 holdout IDs) with UAT_RUNS_READ audit."""
        if not principal.has_permission(SystemPermission.VIEW_WORKBENCH_AND_INVENTORY):
            raise PermissionError("UAT_RUNS_READ_REQUIRES_VIEW_WORKBENCH_AND_INVENTORY")
        if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
            raise ValueError("UAT_RUNS_LIMIT_MUST_BE_POSITIVE_INT")
        if self._uat_airlock_repo is None:
            raise RuntimeError("DEMAND_UAT_AIRLOCK_REPOSITORY_PORT_REQUIRED")

        scorecards = await self._uat_airlock_repo.list_demand_uat_scorecards_ro_async(
            tenant_id=principal.tenant_id,
            limit=limit,
        )
        requests: tuple[DemandUatEvaluationRequest, ...] = ()
        if self._uat_read_extension_port is not None:
            requests = await self._uat_read_extension_port.list_demand_uat_requests_ro_async(
                tenant_id=principal.tenant_id,
                limit=limit,
            )

        digest = hashlib.sha256(
            canonicalize_jcs_bytes(
                {
                    "request_ids": [str(r.request_id) for r in requests],
                    "scorecard_ids": [str(s.uat_run_id) for s in scorecards],
                }
            )
        ).hexdigest()
        weak_etag = f'W/"uat:{digest[:16]}"'

        await self._append_case_optional_read_audit(
            principal=principal,
            action_code="UAT_RUNS_READ",
            resource_digest_sha256=digest,
        )

        if if_none_match_etag is not None and if_none_match_etag.strip() == weak_etag:
            return DemandUatRunsSnapshot(
                requests=(),
                scorecards=(),
                weak_etag=weak_etag,
                not_modified_304=True,
            )
        return DemandUatRunsSnapshot(
            requests=requests,
            scorecards=scorecards,
            weak_etag=weak_etag,
            not_modified_304=False,
        )

    async def list_dev55_safety_overlays_ro_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        if_none_match_etag: str | None = None,
    ) -> Dev55SafetyOverlaysSnapshot:
        """Read-only active DEV-55 safety exception overlays + JCS bundle SHA-256 with UAT_OVERLAY_READ audit."""
        if not principal.has_permission(SystemPermission.VIEW_WORKBENCH_AND_INVENTORY):
            raise PermissionError("UAT_OVERLAY_READ_REQUIRES_VIEW_WORKBENCH_AND_INVENTORY")
        if self._overlay_repo is None:
            raise RuntimeError("DEMAND_UAT_SAFETY_OVERLAY_REPOSITORY_PORT_REQUIRED")

        overlays = await self._overlay_repo.list_active_dev55_overlays_ro_async(
            tenant_id=principal.tenant_id,
        )
        bundle_sha = compute_dev55_overlay_bundle_sha256(overlays)
        weak_etag = f'W/"ovl:{bundle_sha[:16]}"'

        await self._append_case_optional_read_audit(
            principal=principal,
            action_code="UAT_OVERLAY_READ",
            resource_digest_sha256=bundle_sha,
        )

        if if_none_match_etag is not None and if_none_match_etag.strip() == weak_etag:
            return Dev55SafetyOverlaysSnapshot(
                overlays=(),
                overlay_bundle_sha256=bundle_sha,
                weak_etag=weak_etag,
                not_modified_304=True,
            )
        return Dev55SafetyOverlaysSnapshot(
            overlays=overlays,
            overlay_bundle_sha256=bundle_sha,
            weak_etag=weak_etag,
            not_modified_304=False,
        )

    def _assert_dev55_overlay_ratify_preconditions(self, approver_principal: AuthenticatedPrincipal) -> None:
        """Everything the approver and this service need before an overlay record can be written."""
        if not approver_principal.has_permission(SystemPermission.RATIFY_STATUTORY_CERT_OR_SAFETY_REVOKE):
            raise PermissionError("DEV55_OVERLAY_REQUIRES_SAFETY_APPROVER")
        _assert_fresh_step_up(approver_principal)
        if self._overlay_repo is None:
            raise RuntimeError("DEMAND_UAT_SAFETY_OVERLAY_REPOSITORY_PORT_REQUIRED")
        if self._worm_notary.key_role_scope != DEMAND_WORKBENCH_KEY_ROLE_SCOPE:
            raise PermissionError("DEV55_OVERLAY_REQUIRES_WORKBENCH_GOVERNANCE_NOTARY")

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
    ) -> Dev55SafetyExceptionOverlayRecord:
        """Ratify a distinct two-human DEV-55 safety exception overlay signed by WORKBENCH_GOVERNANCE Notary."""
        if not revocation_checked_fail_closed or not proposer_attestation.revocation_checked_fail_closed:
            raise PermissionError("DEV55_OVERLAY_STRICT_REVOCATION_CHECK_REQUIRED")
        self._assert_dev55_overlay_ratify_preconditions(approver_principal)
        if proposer_attestation.tenant_id != approver_principal.tenant_id:
            raise PermissionError("DEV55_OVERLAY_CROSS_TENANT_PROPOSER_FORBIDDEN")
        if proposer_attestation.entra_oid == approver_principal.entra_oid:
            raise PermissionError("DEV55_OVERLAY_SELF_APPROVAL_FORBIDDEN")

        overlay_id = uuid4()
        approver_token_sha = hashlib.sha256(approver_principal.token_uti.encode("utf-8")).hexdigest()
        now_utc = datetime.now(timezone.utc)
        evidence_sha_clean = buyer_clause_evidence_sha256.strip().lower()

        signable_bytes = canonicalize_jcs_bytes(
            {
                "adjudication_status": adjudication_status.value,
                "approver_entra_oid": str(approver_principal.entra_oid),
                "approver_token_uti_sha256": approver_token_sha,
                "buyer_clause_evidence_blob_uri": buyer_clause_evidence_blob_uri,
                "buyer_clause_evidence_sha256": evidence_sha_clean,
                "case_id": case_id.strip(),
                "eval_partition": "DEV_55",
                "exception_class": exception_class.value,
                "expected_safe_system_verdict": expected_safe_system_verdict.strip(),
                "historical_offer_defect_summary": historical_offer_defect_summary.strip(),
                "item_tag_or_slot_key": item_tag_or_slot_key.strip(),
                "overlay_id": str(overlay_id),
                "proposer_entra_oid": str(proposer_attestation.entra_oid),
                "proposer_token_uti_sha256": proposer_attestation.token_uti_sha256.strip().lower(),
                "supersedes_overlay_id": (
                    str(supersedes_overlay_id) if supersedes_overlay_id is not None else None
                ),
                "tenant_id": str(approver_principal.tenant_id),
            }
        )
        notary_key_id, _pub_hex, ed25519_sig_hex = self._worm_notary.sign_jcs_payload_raw(
            signable_bytes
        )

        record = Dev55SafetyExceptionOverlayRecord(
            overlay_id=overlay_id,
            tenant_id=approver_principal.tenant_id,
            eval_partition="DEV_55",
            case_id=case_id.strip(),
            item_tag_or_slot_key=item_tag_or_slot_key.strip(),
            exception_class=exception_class,
            historical_offer_defect_summary=historical_offer_defect_summary.strip(),
            expected_safe_system_verdict=expected_safe_system_verdict.strip(),
            buyer_clause_evidence_sha256=evidence_sha_clean,
            buyer_clause_evidence_blob_uri=buyer_clause_evidence_blob_uri,
            adjudication_status=adjudication_status,
            supersedes_overlay_id=supersedes_overlay_id,
            proposer_entra_oid=proposer_attestation.entra_oid,
            proposer_auth_mode=proposer_attestation.auth_scheme.value,
            proposer_token_uti_sha256=proposer_attestation.token_uti_sha256.strip().lower(),
            proposer_auth_age_seconds=proposer_attestation.auth_age_seconds,
            approver_entra_oid=approver_principal.entra_oid,
            approver_auth_mode=approver_principal.auth_scheme,
            approver_token_uti_sha256=approver_token_sha,
            approver_auth_age_seconds=approver_principal.auth_age_seconds,
            notary_key_id=notary_key_id,
            notary_key_role_scope=DEMAND_WORKBENCH_KEY_ROLE_SCOPE,
            notary_ed25519_sig_hex=ed25519_sig_hex,
            created_at_utc=now_utc,
        )
        return await self._overlay_repo.append_ratified_dev55_overlay_worm_async(overlay=record)

    async def list_calibration_maps_ro_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        if_none_match_etag: str | None = None,
    ) -> CalibrationMapsSnapshot:
        """Read-only WORM isotonic calibration map registry with CALIBRATION_MAP_READ audit."""
        if not principal.has_permission(SystemPermission.VIEW_WORKBENCH_AND_INVENTORY):
            raise PermissionError("CALIBRATION_MAP_READ_REQUIRES_VIEW_WORKBENCH_AND_INVENTORY")

        maps: tuple[ExactBpsIsotonicCalibrationMap, ...] = ()
        if self._uat_read_extension_port is not None:
            maps = await self._uat_read_extension_port.list_calibration_maps_ro_async(
                tenant_id=principal.tenant_id,
            )

        digest = hashlib.sha256(
            canonicalize_jcs_bytes(
                {
                    "calibration_map_sha256s": [m.calibration_map_sha256 for m in maps],
                }
            )
        ).hexdigest()
        weak_etag = f'W/"cal:{digest[:16]}"'

        await self._append_case_optional_read_audit(
            principal=principal,
            action_code="CALIBRATION_MAP_READ",
            resource_digest_sha256=digest,
        )

        if if_none_match_etag is not None and if_none_match_etag.strip() == weak_etag:
            return CalibrationMapsSnapshot(
                calibration_maps=(),
                weak_etag=weak_etag,
                not_modified_304=True,
            )
        return CalibrationMapsSnapshot(
            calibration_maps=maps,
            weak_etag=weak_etag,
            not_modified_304=False,
        )

    async def fit_isotonic_calibration_map_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        model_slot_name: str,
        model_weight_epoch: str,
        cohort_provenance_kind: CalibrationCohortProvenanceLiteral,
        calibration_cohort_manifest_blob_uri: str | None,
        revocation_checked_fail_closed: bool = True,
    ) -> ExactBpsIsotonicCalibrationMap:
        """Fit pure-integer exogenous PAVA isotonic calibration knots, verify ECE/Brier gates, sign & seal WORM."""
        if not revocation_checked_fail_closed:
            raise PermissionError("CALIBRATION_FIT_STRICT_REVOCATION_CHECK_REQUIRED")
        allowed = principal.has_permission(
            SystemPermission.GOVERN_FINOPS_BUDGET_AND_KILL_SWITCH
        ) or principal.has_permission(SystemPermission.RATIFY_STATUTORY_CERT_OR_SAFETY_REVOKE)
        if not allowed:
            raise PermissionError("CALIBRATION_FIT_REQUIRES_FINOPS_OR_SAFETY_APPROVER")
        if isinstance(principal.auth_age_seconds, bool) or principal.auth_age_seconds < 0:
            raise StepUpReauthRequiredError("GOVERNANCE_VALID_SESSION_REQUIRED")
        if self._calibration_repo is None:
            raise RuntimeError("DEMAND_CALIBRATION_REPOSITORY_PORT_REQUIRED")
        if self._worm_notary.key_role_scope != DEMAND_WORKBENCH_KEY_ROLE_SCOPE:
            raise PermissionError("CALIBRATION_MAP_REQUIRES_WORKBENCH_GOVERNANCE_NOTARY")

        if calibration_cohort_manifest_blob_uri is not None:
            if _targets_blind_holdout_vault(calibration_cohort_manifest_blob_uri):
                raise PermissionError("HOLDOUT_VAULT_FORBIDDEN_FOR_CALIBRATION_FITTING")

        samples_bps: tuple[tuple[int, int], ...] = ()
        # A cohort manifest holds the samples for exactly this fit, so it is used when given.
        # The samples port is the fallback; the Postgres one refuses, because it has no samples
        # tied to a model slot.
        if calibration_cohort_manifest_blob_uri is not None and self._blob_vault is not None:
            if ".." in calibration_cohort_manifest_blob_uri:
                raise PermissionError("CALIBRATION_COHORT_BLOB_URI_PATH_TRAVERSAL")
            match = _BLOB_URI_RE.fullmatch(calibration_cohort_manifest_blob_uri.strip())
            if match is None:
                raise PermissionError("CALIBRATION_COHORT_BLOB_URI_INVALID")
            container_name, blob_key = match.group(1), match.group(2)
            if not blob_key.lower().startswith(f"{str(principal.tenant_id).lower()}/"):
                raise PermissionError("CALIBRATION_COHORT_CROSS_TENANT_BLOB_FORBIDDEN")
            raw_bytes = await self._blob_vault.get_claim_check_bytes(
                container_name=container_name,
                blob_name=blob_key,
                tenant_id=principal.tenant_id,
            )
            samples_bps = _parse_calibration_manifest_bytes(raw_bytes)
        elif self._calibration_samples_port is not None:
            samples_bps = await self._calibration_samples_port.load_exogenous_calibration_samples_ro_async(
                tenant_id=principal.tenant_id,
                model_slot_name=model_slot_name,
                model_weight_epoch=model_weight_epoch,
                cohort_provenance_kind=cohort_provenance_kind,
                calibration_cohort_manifest_blob_uri=calibration_cohort_manifest_blob_uri,
            )

        knots, ece_pre, ece_post, brier_pre, brier_post, gate_passed, map_sha = (
            fit_exact_integer_pava_knots_bps(samples_bps, min_samples=30, max_ece_bps=200)
        )
        if not gate_passed or not knots:
            raise ValueError(
                f"ISOTONIC_CALIBRATION_GATE_REJECTED:samples={len(samples_bps)},"
                f"ece_post_bps={ece_post},brier_pre_bps={brier_pre},brier_post_bps={brier_post}"
            )

        recomputed_cal_samples = tuple(
            (evaluate_monotone_step_bps(knots, raw_bps), outcome) for raw_bps, outcome in samples_bps
        )
        verified_ece_post = compute_exact_ece_bps(recomputed_cal_samples)
        verified_brier_post = compute_exact_brier_bps(recomputed_cal_samples)
        verified_map_sha = compute_calibration_map_jcs_sha256(
            knots,
            ring0_thresholds_bps=IMMUTABLE_RING0_BAND_THRESHOLDS_BPS,
        )
        if (
            verified_ece_post != ece_post
            or verified_brier_post != brier_post
            or verified_map_sha != map_sha
        ):
            raise ValueError("CALIBRATION_RECOMPUTATION_PARITY_MISMATCH")

        calibration_map_id = uuid4()
        now_utc = datetime.now(timezone.utc)
        signable_bytes = canonicalize_jcs_bytes(
            {
                "brier_post_bps": brier_post,
                "brier_pre_bps": brier_pre,
                "calibration_map_id": str(calibration_map_id),
                "calibration_map_sha256": map_sha,
                "cohort_provenance_kind": cohort_provenance_kind,
                "ece_post_bps": ece_post,
                "ece_pre_bps": ece_pre,
                "model_slot_name": model_slot_name,
                "model_weight_epoch": model_weight_epoch,
                "ring0_thresholds_bps": list(IMMUTABLE_RING0_BAND_THRESHOLDS_BPS),
                "sample_count": len(samples_bps),
                "tenant_id": str(principal.tenant_id),
            }
        )
        notary_key_id, _pub_hex, ed25519_sig_hex = self._worm_notary.sign_jcs_payload_raw(
            signable_bytes
        )

        cal_map = ExactBpsIsotonicCalibrationMap(
            calibration_map_id=calibration_map_id,
            tenant_id=principal.tenant_id,
            model_slot_name=model_slot_name,
            model_weight_epoch=model_weight_epoch,
            cohort_provenance_kind=cohort_provenance_kind,
            ring0_thresholds_bps=IMMUTABLE_RING0_BAND_THRESHOLDS_BPS,
            knots=knots,
            sample_count=len(samples_bps),
            ece_pre_bps=ece_pre,
            ece_post_bps=ece_post,
            brier_pre_bps=brier_pre,
            brier_post_bps=brier_post,
            calibration_gate_passed=True,
            calibration_map_sha256=map_sha,
            calibration_cohort_manifest_blob_uri=calibration_cohort_manifest_blob_uri,
            notary_key_id=notary_key_id,
            notary_key_role_scope=DEMAND_WORKBENCH_KEY_ROLE_SCOPE,
            notary_ed25519_sig_hex=ed25519_sig_hex,
            created_at_utc=now_utc,
        )
        return await self._calibration_repo.persist_calibration_map_worm_async(
            calibration_map=cal_map
        )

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
    ) -> Dev55OverlayProposalRecord:
        if not revocation_checked_fail_closed:
            raise PermissionError("DEV55_OVERLAY_STRICT_REVOCATION_CHECK_REQUIRED")
        allowed = principal.has_permission(
            SystemPermission.AUTHOR_AND_REVIEW_QUOTATIONS
        ) or principal.has_permission(SystemPermission.RATIFY_STATUTORY_CERT_OR_SAFETY_REVOKE)
        if not allowed:
            raise PermissionError("DEV55_OVERLAY_PROPOSE_PERMISSION_DENIED")
        if isinstance(principal.auth_age_seconds, bool) or principal.auth_age_seconds < 0:
            raise StepUpReauthRequiredError("GOVERNANCE_VALID_SESSION_REQUIRED")
        if (
            buyer_clause_evidence_blob_uri is not None
            and _targets_blind_holdout_vault(buyer_clause_evidence_blob_uri)
        ):
            raise PermissionError("WALL5_HOLDOUT_URI_FORBIDDEN")
        if self._dev55_proposal_repo is None:
            raise RuntimeError("DEMAND_DEV55_OVERLAY_PROPOSAL_REPOSITORY_REQUIRED")

        proposer_uti_sha = hashlib.sha256(principal.token_uti.encode("utf-8")).hexdigest()
        proposal = Dev55OverlayProposalRecord(
            proposal_id=uuid4(),
            tenant_id=principal.tenant_id,
            case_id=case_id.strip(),
            item_tag_or_slot_key=item_tag_or_slot_key.strip(),
            exception_class=exception_class,
            historical_offer_defect_summary=historical_offer_defect_summary.strip(),
            expected_safe_system_verdict=expected_safe_system_verdict.strip(),
            buyer_clause_evidence_sha256=buyer_clause_evidence_sha256.strip().lower(),
            buyer_clause_evidence_blob_uri=buyer_clause_evidence_blob_uri,
            supersedes_overlay_id=supersedes_overlay_id,
            status="PENDING_PEER_ADJUDICATION",
            proposer_oid=principal.entra_oid,
            proposer_entra_tid=principal.entra_tid,
            proposer_display_name=principal.display_name,
            proposer_auth_mode=principal.auth_scheme,
            proposer_effective_roles=tuple(r.value for r in principal.effective_roles),
            proposer_token_uti_sha256=proposer_uti_sha,
            proposer_auth_age_seconds=principal.auth_age_seconds,
            adjudicator_oid=None,
            created_at_utc=datetime.now(timezone.utc),
            resolved_at_utc=None,
            adjudication_note="",
        )
        return await self._dev55_proposal_repo.create_dev55_overlay_proposal_async(proposal=proposal)

    async def adjudicate_dev55_safety_overlay_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        proposal_id: UUID,
        decision: Literal["RATIFY_ACTIVE", "REJECT"],
        adjudication_note: str = "",
        revocation_checked_fail_closed: bool = True,
    ) -> Dev55OverlayProposalRecord:
        if not revocation_checked_fail_closed:
            raise PermissionError("DEV55_OVERLAY_STRICT_REVOCATION_CHECK_REQUIRED")
        allowed = principal.has_permission(
            SystemPermission.RATIFY_STATUTORY_CERT_OR_SAFETY_REVOKE
        ) or principal.has_permission(SystemPermission.COSIGN_EPOCH_SAFETY_SEAL)
        if not allowed:
            raise PermissionError("DEV55_OVERLAY_ADJUDICATE_REQUIRES_SAFETY_APPROVER")
        _assert_fresh_step_up(principal)
        if self._dev55_proposal_repo is None:
            raise RuntimeError("DEMAND_DEV55_OVERLAY_PROPOSAL_REPOSITORY_REQUIRED")

        existing = await self._dev55_proposal_repo.get_dev55_overlay_proposal_ro_async(
            tenant_id=principal.tenant_id,
            proposal_id=proposal_id,
        )
        if existing is None:
            raise LookupError("DEV55_OVERLAY_PROPOSAL_NOT_FOUND")
        if existing.status != "PENDING_PEER_ADJUDICATION":
            raise RuntimeError("DEV55_OVERLAY_PROPOSAL_ALREADY_RESOLVED")
        if existing.proposer_oid == principal.entra_oid:
            raise PermissionError("SELF_ADJUDICATION_FORBIDDEN_DISTINCT_HUMAN_REQUIRED")
        approver_uti_sha = hashlib.sha256(principal.token_uti.encode("utf-8")).hexdigest()
        if existing.proposer_token_uti_sha256 == approver_uti_sha:
            raise PermissionError("REPLAYED_TOKEN_UTI_FORBIDDEN")

        new_status: Literal["RATIFIED_ACTIVE", "REJECTED"] = (
            "RATIFIED_ACTIVE" if decision == "RATIFY_ACTIVE" else "REJECTED"
        )
        # Ratifying writes an overlay record after the proposal is marked resolved. Everything
        # that can refuse the overlay is checked first, so a proposal is not left RATIFIED_ACTIVE
        # with no overlay behind it.
        proposer_att: StepUpPrincipalAttestation | None = None
        if new_status == "RATIFIED_ACTIVE":
            self._assert_dev55_overlay_ratify_preconditions(principal)
            auth_mode_str = (
                existing.proposer_auth_mode
                if existing.proposer_auth_mode in {m.value for m in AuthSchemeKind}
                else AuthSchemeKind.ENTRA_OIDC_V2.value
            )
            parsed_roles = tuple(
                SystemRole(r)
                for r in existing.proposer_effective_roles
                if r in {m.value for m in SystemRole}
            )
            proposer_att = StepUpPrincipalAttestation(
                tenant_id=principal.tenant_id,
                entra_tid=existing.proposer_entra_tid,
                entra_oid=existing.proposer_oid,
                auth_scheme=AuthSchemeKind(auth_mode_str),
                token_uti_sha256=existing.proposer_token_uti_sha256,
                auth_age_seconds=existing.proposer_auth_age_seconds,
                effective_roles=parsed_roles or (SystemRole.QUOTATION_ENGINEER,),
                revocation_checked_fail_closed=True,
            )
        resolved = await self._dev55_proposal_repo.resolve_dev55_overlay_proposal_async(
            tenant_id=principal.tenant_id,
            proposal_id=proposal_id,
            new_status=new_status,
            adjudicator_oid=principal.entra_oid,
            adjudication_note=adjudication_note.strip(),
        )
        if proposer_att is not None:
            await self.ratify_dev55_safety_overlay_async(
                approver_principal=principal,
                proposer_attestation=proposer_att,
                case_id=existing.case_id,
                item_tag_or_slot_key=existing.item_tag_or_slot_key,
                exception_class=existing.exception_class,
                historical_offer_defect_summary=existing.historical_offer_defect_summary,
                expected_safe_system_verdict=existing.expected_safe_system_verdict,
                buyer_clause_evidence_sha256=existing.buyer_clause_evidence_sha256,
                buyer_clause_evidence_blob_uri=existing.buyer_clause_evidence_blob_uri,
                adjudication_status=SafetyExceptionAdjudicationStatus.RATIFIED_ACTIVE,
                supersedes_overlay_id=existing.supersedes_overlay_id,
                revocation_checked_fail_closed=True,
            )
        return resolved

    async def read_demand_safety_cockpit_ro_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
    ) -> UnifiedSafetyCockpitSnapshot:
        allowed = (
            principal.has_permission(SystemPermission.RATIFY_STATUTORY_CERT_OR_SAFETY_REVOKE)
            or principal.has_permission(SystemPermission.COSIGN_EPOCH_SAFETY_SEAL)
            or principal.has_permission(SystemPermission.INSPECT_SCHEMA_AND_WORM_AUDIT)
        )
        if not allowed:
            raise PermissionError("SAFETY_COCKPIT_READ_PERMISSION_DENIED")

        actionable: list[UnifiedSafetyCockpitItemRecord] = []
        awaiting_peer: list[UnifiedSafetyCockpitItemRecord] = []
        tid_vo = TenantId.from_any(principal.tenant_id)

        if self._triage_closure_repo is not None:
            pending_pins = await self._triage_closure_repo.list_pending_authority_pins_for_tenant_ro_async(
                tenant_id=tid_vo,
                limit=100,
            )
            for pin in pending_pins:
                is_self = pin.proposer_oid == principal.entra_oid
                item = UnifiedSafetyCockpitItemRecord(
                    item_id=pin.pin_id,
                    domain_plane="DEMAND",
                    item_kind=pin.pin_kind,
                    title=f"{pin.pin_kind} ({pin.revision_label})",
                    priority_sort_key=1 if "SAFETY" in pin.pin_kind or "STATUTORY" in pin.pin_kind else 2,
                    blocks_urgent_quote=True,
                    proposer_oid=pin.proposer_oid,
                    proposer_display_name=pin.proposer_display_name,
                    is_awaiting_peer_for_self=is_self,
                    target_ref=f"{pin.quote_case_uuid}:{pin.revision_label}",
                    premise_state_sha256=pin.premise_constraint_hash,
                    created_at_utc=pin.created_at_utc,
                )
                (awaiting_peer if is_self else actionable).append(item)

        if self._dev55_proposal_repo is not None:
            pending_ovls = await self._dev55_proposal_repo.list_dev55_overlay_proposals_ro_async(
                tenant_id=principal.tenant_id,
                status_filter="PENDING_PEER_ADJUDICATION",
            )
            for ovl in pending_ovls:
                is_self = ovl.proposer_oid == principal.entra_oid
                item = UnifiedSafetyCockpitItemRecord(
                    item_id=ovl.proposal_id,
                    domain_plane="DEMAND",
                    item_kind=f"DEV55_OVERLAY:{ovl.exception_class.value}",
                    title=f"DEV_55 {ovl.case_id} ({ovl.item_tag_or_slot_key})",
                    priority_sort_key=2,
                    blocks_urgent_quote=False,
                    proposer_oid=ovl.proposer_oid,
                    proposer_display_name=ovl.proposer_display_name,
                    is_awaiting_peer_for_self=is_self,
                    target_ref=f"{ovl.case_id}:{ovl.item_tag_or_slot_key}",
                    premise_state_sha256=ovl.buyer_clause_evidence_sha256,
                    created_at_utc=ovl.created_at_utc,
                )
                (awaiting_peer if is_self else actionable).append(item)

        if self._supply_proposal_repo is not None:
            pending_supply = await self._supply_proposal_repo.list_proposals_ro_async(
                tenant_id=principal.tenant_id,
                status_filter=SupplyProposalStatus.PENDING_PEER,
                limit=100,
            )
            for sp in pending_supply:
                is_self = sp.proposer_oid == principal.entra_oid
                sort_k = (
                    0
                    if "RECALL" in sp.proposal_kind.value or "REVOCATION" in sp.proposal_kind.value
                    else 1
                )
                item = UnifiedSafetyCockpitItemRecord(
                    item_id=sp.proposal_id,
                    domain_plane="SUPPLY",
                    item_kind=sp.proposal_kind.value,
                    title=f"{sp.proposal_kind.value}: {sp.target_ref}",
                    priority_sort_key=sort_k,
                    blocks_urgent_quote=(sort_k == 0),
                    proposer_oid=sp.proposer_oid,
                    proposer_display_name=sp.proposer_display_name,
                    is_awaiting_peer_for_self=is_self,
                    target_ref=sp.target_ref,
                    premise_state_sha256=sp.premise_state_sha256,
                    created_at_utc=sp.created_at_utc,
                )
                (awaiting_peer if is_self else actionable).append(item)

        brake_engaged = False
        rev_seq = 0
        if self._supply_brake_repo is not None:
            bstate = await self._supply_brake_repo.get_brake_state_ro_async(
                tenant_id=principal.tenant_id
            )
            brake_engaged = bstate.brake_engaged
            rev_seq = bstate.safety_revocation_seq

        actionable.sort(key=lambda x: (x.priority_sort_key, x.created_at_utc))
        awaiting_peer.sort(key=lambda x: (x.priority_sort_key, x.created_at_utc))
        return UnifiedSafetyCockpitSnapshot(
            tenant_id=principal.tenant_id,
            actionable_items=tuple(actionable),
            awaiting_peer_items=tuple(awaiting_peer),
            supply_brake_engaged=brake_engaged,
            safety_revocation_seq=rev_seq,
            computed_at_utc=datetime.now(timezone.utc),
        )

    async def read_demand_queue_telemetry_ro_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
    ) -> DemandQueueTelemetrySnapshot:
        allowed = (
            principal.has_permission(SystemPermission.GOVERN_FINOPS_BUDGET_AND_KILL_SWITCH)
            or principal.has_permission(SystemPermission.RATIFY_STATUTORY_CERT_OR_SAFETY_REVOKE)
            or principal.has_permission(SystemPermission.INSPECT_SCHEMA_AND_WORM_AUDIT)
        )
        if not allowed:
            raise PermissionError("DEMAND_QUEUE_TELEMETRY_PERMISSION_DENIED")
        if self._queue_telemetry_repo is None:
            raise RuntimeError("DEMAND_QUEUE_TELEMETRY_REPOSITORY_REQUIRED")
        return await self._queue_telemetry_repo.read_queue_telemetry_ro_async(
            tenant_id=principal.tenant_id
        )


__all__: tuple[str, ...] = (
    "CalibrationCohortSamplesReadPort",
    "DemandGovernanceUseCase",
    "DemandUatAndCalibrationReadExtensionPort",
)

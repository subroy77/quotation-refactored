"""Pure PostgreSQL 16 Demand FinOps Tranche Governor & Control-Room Repository (`041` / `003` / `027`).

Coordinates (`RULE-03`):
- [Row 1: System of Record + Row 5: System of Compliance + Row 7: Platform Operations x Col 1: PG16 RLS Repository]
- Is It a Sidecar?: NO (`0` sidecars, `0` dual-mode pool branches, `0` in-memory mutable stores, `0` floats).
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import UTC, datetime
import hashlib
import json
import re
from typing import Any
from uuid import UUID, uuid4

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from src.adapters.driven.db.pg_pool import tenant_scoped_read_tx, tenant_scoped_tx
from src.core.contexts.platform_operations.demand_autonomy_and_qos_policy import (
    resolve_effective_quote_autonomy_tier,
)
from src.core.contexts.platform_operations.demand_finops_governor import (
    compute_complexity_proxy_case_ceiling_micro_inr,
    evaluate_demand_finops_tranche_gate,
)
from src.core.ports.driven.demand_control_room_ports import (
    DemandControlRoomRepositoryPort,
    DemandFinOpsGovernorPort,
    DemandQueueTelemetryReadPort,
)
from src.core.ports.driven.demand_projection_dtos import DemandQueueTelemetrySnapshot
from src.core.ports.driven.platform_vault_finops_worm_ports import GovernanceWormNotaryPort
from src.core.shared_kernel.catalog_studio_signing_contracts import (
    REQUIRED_STUDIO_NOTARY_KEY_ROLE_SCOPE,
    assert_non_forged_ed25519_sig_hex,
)
from src.core.shared_kernel.demand.demand_autonomy_governance_contracts import (
    DemandAutonomyKillSwitchState,
    DemandControlRoomOverviewSnapshot,
    DemandKillSwitchActionKind,
    DemandKillSwitchAuditEvent,
    DemandQosPolicySpec,
    KILL_SWITCH_EMERGENCY_BRAKE_MAX_AUTH_AGE_SECONDS,
    KILL_SWITCH_REARM_MAX_AUTH_AGE_SECONDS,
    NurseryRolloutStage,
    QuoteAutonomyTier,
)
from src.core.shared_kernel.demand.demand_finops_contracts import (
    DemandComplexityProxyCeilingInput,
    DemandComplexityProxyCeilingVerdict,
    DemandFinOpsBand,
    DemandFinOpsEnvelopeSpec,
    DemandFinOpsTrancheReceipt,
    DemandFinOpsTrancheRequest,
    DemandModelSlotBindingView,
    DemandTrancheLeaseStatus,
)
from src.core.shared_kernel.worm_ledger import (
    GENESIS_CHAIN_SHA256,
    NotaryKeyLifecycleState,
    NotaryPublicKeyRecord,
    canonicalize_jcs_bytes,
    compute_worm_row_chain_sha256,
)

DEMAND_FINOPS_LEASE_ADVISORY_LOCK_NS: int = 20260411
DEMAND_KILL_SWITCH_ADVISORY_LOCK_NS: int = 20260412
_REQUIRED_GOVERNANCE_KEY_ROLE_SCOPE: str = REQUIRED_STUDIO_NOTARY_KEY_ROLE_SCOPE
_ALLOWED_KILL_SWITCH_AUTH_MODES: frozenset[str] = frozenset(
    {"ENTRA_OIDC_V2", "EPHEMERAL_OIDC_RS256"}
)
_HEX64_RE = re.compile(r"\A[0-9a-f]{64}\Z", re.ASCII)


def _require_live_pool(pool: Any) -> Any:
    if pool is None:
        raise ValueError("PG_POOL_REQUIRED_FOR_DEMAND_CONTROL_ROOM")
    return pool


def _require_tenant(tenant_id: UUID | None) -> UUID:
    if tenant_id is None:
        raise PermissionError("TENANT_ID_REQUIRED_FOR_CONTROL_ROOM")
    return tenant_id


def _iso_utc(val: Any) -> str:
    if val is None:
        return datetime.now(UTC).isoformat()
    if hasattr(val, "isoformat"):
        return str(val.isoformat())
    return str(val)


def _qos_policy_to_snapshot_dict(qos: DemandQosPolicySpec) -> dict[str, int]:
    return {
        "aimd_max_demand_workers": int(qos.aimd_max_demand_workers),
        "p0_weight_bps": int(qos.p0_weight_bps),
        "p1_weight_bps": int(qos.p1_weight_bps),
        "p2_weight_bps": int(qos.p2_weight_bps),
        "queue_depth_shed_p2_threshold": int(qos.queue_depth_shed_p2_threshold),
    }


def _qos_policy_from_snapshot_json(raw: Any) -> DemandQosPolicySpec:
    data: Mapping[str, Any]
    if isinstance(raw, str):
        parsed = json.loads(raw)
        data = parsed if isinstance(parsed, Mapping) else {}
    elif isinstance(raw, Mapping):
        data = raw
    else:
        data = {}
    return DemandQosPolicySpec(
        p0_weight_bps=int(data.get("p0_weight_bps", 5500)),
        p1_weight_bps=int(data.get("p1_weight_bps", 3500)),
        p2_weight_bps=int(data.get("p2_weight_bps", 1000)),
        aimd_max_demand_workers=int(data.get("aimd_max_demand_workers", 4)),
        queue_depth_shed_p2_threshold=int(data.get("queue_depth_shed_p2_threshold", 8)),
    )


def _default_autonomy_state(tenant_id: UUID) -> DemandAutonomyKillSwitchState:
    return DemandAutonomyKillSwitchState(
        tenant_id=tenant_id,
        configured_autonomy_tier=QuoteAutonomyTier.ASSISTED_DRAFT_T1,
        effective_autonomy_tier=QuoteAutonomyTier.ASSISTED_DRAFT_T1,
        nursery_rollout_stage=NurseryRolloutStage.CANARY_ASSISTED_PILOT,
        emergency_kill_switch_engaged=False,
        kill_switch_reason="Initial nominal Day-1 posture",
        qos_policy=DemandQosPolicySpec(),
        last_audit_event_id=None,
        updated_by_oid=UUID(int=0),
        updated_at_utc=datetime.now(UTC).isoformat(),
    )


def _build_kill_switch_signable_envelope_bytes(
    *,
    audit_event_id: UUID,
    tenant_id: UUID,
    action_kind: DemandKillSwitchActionKind,
    previous_autonomy_tier: QuoteAutonomyTier,
    new_autonomy_tier: QuoteAutonomyTier,
    previous_nursery_stage: NurseryRolloutStage,
    new_nursery_stage: NurseryRolloutStage,
    emergency_kill_switch_engaged: bool,
    qos_policy: DemandQosPolicySpec,
    reason_text: str,
    actor_entra_oid: UUID,
    actor_auth_mode: str,
    actor_token_uti_sha256: str,
    actor_auth_age_seconds: int,
    prev_chain_sha256: str,
    notary_key_id: str,
) -> bytes:
    """Deterministic float-free RFC-8785 JCS envelope signed by `WORKBENCH_GOVERNANCE` Ed25519 notary."""
    envelope = {
        "action_kind": action_kind.value,
        "actor_auth_age_seconds": int(actor_auth_age_seconds),
        "actor_auth_mode": actor_auth_mode,
        "actor_entra_oid": str(actor_entra_oid).lower(),
        "actor_token_uti_sha256": actor_token_uti_sha256.lower(),
        "audit_event_id": str(audit_event_id).lower(),
        "emergency_kill_switch_engaged": bool(emergency_kill_switch_engaged),
        "new_autonomy_tier": new_autonomy_tier.value,
        "new_nursery_stage": new_nursery_stage.value,
        "notary_key_id": notary_key_id,
        "notary_key_role_scope": _REQUIRED_GOVERNANCE_KEY_ROLE_SCOPE,
        "prev_chain_sha256": prev_chain_sha256.lower(),
        "previous_autonomy_tier": previous_autonomy_tier.value,
        "previous_nursery_stage": previous_nursery_stage.value,
        "qos_snapshot": _qos_policy_to_snapshot_dict(qos_policy),
        "reason_text": reason_text,
        "tenant_id": str(tenant_id).lower(),
    }
    return canonicalize_jcs_bytes(envelope)


def _ed25519_verify_raw_hex(public_key_hex: str, message_bytes: bytes, signature_hex: str) -> bool:
    """Pure cryptographic Ed25519 verifier for kill-switch WORM audit chain validation."""
    try:
        pub = Ed25519PublicKey.from_public_bytes(bytes.fromhex(public_key_hex.strip()))
        sig = bytes.fromhex(signature_hex.strip())
        pub.verify(sig, message_bytes)
        return True
    except (ValueError, InvalidSignature):
        return False


def _verify_kill_switch_audit_chain(
    events_ascending: tuple[DemandKillSwitchAuditEvent, ...],
    public_keys_by_id: Mapping[str, NotaryPublicKeyRecord],
) -> tuple[bool, str]:
    """Verifies full hash-chain continuity, chiral non-compromised notary key & Ed25519 signature."""
    if not events_ascending:
        return True, GENESIS_CHAIN_SHA256

    expected_prev = GENESIS_CHAIN_SHA256
    head_hash = GENESIS_CHAIN_SHA256
    for ev in events_ascending:
        if ev.prev_chain_sha256.lower() != expected_prev:
            return False, head_hash
        if ev.notary_key_role_scope != _REQUIRED_GOVERNANCE_KEY_ROLE_SCOPE:
            return False, head_hash
        key_rec = public_keys_by_id.get(ev.notary_key_id)
        if key_rec is None:
            return False, head_hash
        if key_rec.key_role_scope != _REQUIRED_GOVERNANCE_KEY_ROLE_SCOPE:
            return False, head_hash
        if key_rec.lifecycle_state == NotaryKeyLifecycleState.COMPROMISED_REVOKED:
            return False, head_hash

        signable_bytes = _build_kill_switch_signable_envelope_bytes(
            audit_event_id=ev.audit_event_id,
            tenant_id=ev.tenant_id,
            action_kind=ev.action_kind,
            previous_autonomy_tier=ev.previous_autonomy_tier,
            new_autonomy_tier=ev.new_autonomy_tier,
            previous_nursery_stage=ev.previous_nursery_stage,
            new_nursery_stage=ev.new_nursery_stage,
            emergency_kill_switch_engaged=ev.emergency_kill_switch_engaged,
            qos_policy=ev.qos_policy,
            reason_text=ev.reason_text,
            actor_entra_oid=ev.actor_entra_oid,
            actor_auth_mode=ev.actor_auth_mode,
            actor_token_uti_sha256=ev.actor_token_uti_sha256,
            actor_auth_age_seconds=ev.actor_auth_age_seconds,
            prev_chain_sha256=ev.prev_chain_sha256,
            notary_key_id=ev.notary_key_id,
        )
        if not _ed25519_verify_raw_hex(key_rec.public_key_hex, signable_bytes, ev.notary_ed25519_sig_hex):
            return False, head_hash

        recomputed_row_sha = compute_worm_row_chain_sha256(
            prev_chain_sha256=ev.prev_chain_sha256,
            signable_envelope_bytes=signable_bytes,
            notary_ed25519_sig_hex=ev.notary_ed25519_sig_hex,
        )
        if recomputed_row_sha != ev.row_chain_sha256.lower():
            return False, head_hash

        head_hash = ev.row_chain_sha256.lower()
        expected_prev = head_hash

    return True, head_hash


def _build_control_room_etag_seed(
    *,
    tenant_id: UUID,
    envelope: DemandFinOpsEnvelopeSpec,
    mtd_demand_settled_micro_inr: int,
    daily_demand_settled_micro_inr: int,
    mtd_shadow_settled_micro_inr: int,
    active_tranche_leased_micro_inr: int,
    active_tranche_count: int,
    autonomy_state: DemandAutonomyKillSwitchState,
    slot_count: int,
    head_chain_sha256: str,
    audit_chain_valid: bool,
) -> str:
    seed_payload = {
        "active_tranche_count": active_tranche_count,
        "active_tranche_leased_micro_inr": active_tranche_leased_micro_inr,
        "audit_chain_valid": audit_chain_valid,
        "autonomy_effective": autonomy_state.effective_autonomy_tier.value,
        "autonomy_updated_at": autonomy_state.updated_at_utc,
        "daily_demand_settled_micro_inr": daily_demand_settled_micro_inr,
        "head_chain_sha256": head_chain_sha256,
        "monthly_ceiling": envelope.monthly_demand_ceiling_micro_inr,
        "mtd_demand_settled_micro_inr": mtd_demand_settled_micro_inr,
        "mtd_shadow_settled_micro_inr": mtd_shadow_settled_micro_inr,
        "slot_count": slot_count,
        "tenant_id": str(tenant_id).lower(),
    }
    return hashlib.sha256(canonicalize_jcs_bytes(seed_payload)).hexdigest()


class PostgresDemandFinOpsAndControlRoomRepository(
    DemandFinOpsGovernorPort,
    DemandControlRoomRepositoryPort,
    DemandQueueTelemetryReadPort,
):
    """Single-mode PostgreSQL 16 repository implementing `DemandFinOpsGovernorPort`, `DemandControlRoomRepositoryPort` & `DemandQueueTelemetryReadPort`."""

    def __init__(
        self,
        pg_pool: Any,
        *,
        worm_notary: GovernanceWormNotaryPort,
    ) -> None:
        self._pool = _require_live_pool(pg_pool)
        if worm_notary is None:
            raise PermissionError("WORKBENCH_GOVERNANCE_NOTARY_REQUIRED")
        if str(worm_notary.key_role_scope).strip().upper() != _REQUIRED_GOVERNANCE_KEY_ROLE_SCOPE:
            raise PermissionError(
                f"INVALID_NOTARY_KEY_ROLE_SCOPE: expected {_REQUIRED_GOVERNANCE_KEY_ROLE_SCOPE}"
            )
        self._worm_notary = worm_notary

    async def _load_authoritative_envelope_in_cur(
        self,
        cur: Any,
        tenant_id: UUID,
    ) -> DemandFinOpsEnvelopeSpec:
        await cur.execute(
            """
            SELECT monthly_demand_ceiling_micro_inr,
                   daily_demand_soft_cap_micro_inr,
                   per_quote_hard_cap_micro_inr,
                   shadow_canary_monthly_cap_micro_inr,
                   tranche_lease_ttl_seconds,
                   engineer_assist_attention_value_micro_inr
              FROM demand_finops_envelopes
             WHERE tenant_id = %s
             LIMIT 1
            """,
            (tenant_id,),
        )
        row = await cur.fetchone()
        if row is None:
            return DemandFinOpsEnvelopeSpec(tenant_id=tenant_id)
        return DemandFinOpsEnvelopeSpec(
            tenant_id=tenant_id,
            monthly_demand_ceiling_micro_inr=int(row[0]),
            daily_demand_soft_cap_micro_inr=int(row[1]),
            per_quote_hard_cap_micro_inr=int(row[2]),
            shadow_canary_monthly_cap_micro_inr=int(row[3]),
            tranche_lease_ttl_seconds=int(row[4]),
            engineer_assist_attention_value_micro_inr=int(row[5]),
        )

    async def _load_autonomy_state_in_cur(
        self,
        cur: Any,
        tenant_id: UUID,
    ) -> DemandAutonomyKillSwitchState:
        await cur.execute(
            """
            SELECT configured_autonomy_tier,
                   nursery_rollout_stage,
                   emergency_kill_switch_engaged,
                   kill_switch_reason,
                   qos_p0_weight_bps,
                   qos_p1_weight_bps,
                   qos_p2_weight_bps,
                   aimd_max_demand_workers,
                   queue_depth_shed_p2_threshold,
                   last_audit_event_id,
                   updated_by_oid,
                   updated_at_utc
              FROM demand_autonomy_kill_switches
             WHERE tenant_id = %s
             LIMIT 1
            """,
            (tenant_id,),
        )
        row = await cur.fetchone()
        if row is None:
            return _default_autonomy_state(tenant_id)
        configured = QuoteAutonomyTier(str(row[0]))
        engaged = bool(row[2])
        effective = resolve_effective_quote_autonomy_tier(
            configured_tier=configured,
            emergency_kill_switch_engaged=engaged,
        )
        return DemandAutonomyKillSwitchState(
            tenant_id=tenant_id,
            configured_autonomy_tier=configured,
            effective_autonomy_tier=effective,
            nursery_rollout_stage=NurseryRolloutStage(str(row[1])),
            emergency_kill_switch_engaged=engaged,
            kill_switch_reason=str(row[3]),
            qos_policy=DemandQosPolicySpec(
                p0_weight_bps=int(row[4]),
                p1_weight_bps=int(row[5]),
                p2_weight_bps=int(row[6]),
                aimd_max_demand_workers=int(row[7]),
                queue_depth_shed_p2_threshold=int(row[8]),
            ),
            last_audit_event_id=(
                row[9] if isinstance(row[9], UUID) else (UUID(str(row[9])) if row[9] is not None else None)
            ),
            updated_by_oid=(row[10] if isinstance(row[10], UUID) else UUID(str(row[10]))),
            updated_at_utc=_iso_utc(row[11]),
        )

    async def acquire_finops_tranche_lease(
        self,
        request: DemandFinOpsTrancheRequest,
    ) -> DemandFinOpsTrancheReceipt:
        tid = _require_tenant(request.tenant_id)

        # Joint Wald Rs. 0 short-circuit BEFORE acquiring DB connection / advisory lock (`0` DB round-trips)
        req_env = request.case_complexity_input.envelope
        solv_bps = min(10_000, max(0, request.defect_solvability_bps))
        expected_attention_saved = (
            solv_bps * max(0, req_env.engineer_assist_attention_value_micro_inr)
        ) // 10_000
        if solv_bps == 0 or (
            request.estimated_cost_micro_inr > 0
            and request.estimated_cost_micro_inr >= expected_attention_saved
        ):
            short_verdict = evaluate_demand_finops_tranche_gate(
                request=request,
                case_settled_and_leased_micro_inr=0,
                tenant_mtd_demand_settled_and_leased_micro_inr=0,
                tenant_daily_demand_settled_and_leased_micro_inr=0,
                tenant_mtd_shadow_settled_and_leased_micro_inr=0,
            )
            return DemandFinOpsTrancheReceipt(
                admitted=False,
                lease_id=None,
                lease_status=None,
                reserved_micro_inr=0,
                lease_expires_at_utc=None,
                verdict=short_verdict,
            )

        async with tenant_scoped_tx(self._pool, tid) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    "SELECT pg_advisory_xact_lock(%s, hashtext(%s))",
                    (DEMAND_FINOPS_LEASE_ADVISORY_LOCK_NS, str(tid)),
                )
                await cur.execute(
                    """
                    UPDATE demand_finops_tranche_leases
                       SET lease_status = 'EXPIRED_RECLAIMED',
                           resolved_at_utc = NOW()
                     WHERE tenant_id = %s
                       AND lease_status = 'ACTIVE_LEASED'
                       AND lease_expires_at_utc <= NOW()
                    """,
                    (tid,),
                )

                auth_env = await self._load_authoritative_envelope_in_cur(cur, tid)
                effective_complexity_input = DemandComplexityProxyCeilingInput(
                    functional_group_count=request.case_complexity_input.functional_group_count,
                    uncached_raster_page_count=request.case_complexity_input.uncached_raster_page_count,
                    has_statutory_regime=request.case_complexity_input.has_statutory_regime,
                    is_cross_pdf_compound_archetype=request.case_complexity_input.is_cross_pdf_compound_archetype,
                    envelope=auth_env,
                )
                effective_request = DemandFinOpsTrancheRequest(
                    lease_id=request.lease_id,
                    tenant_id=tid,
                    quote_case_uuid=request.quote_case_uuid,
                    revision_label=request.revision_label,
                    logical_slot_code=request.logical_slot_code,
                    lifecycle_cohort=request.lifecycle_cohort,
                    estimated_cost_micro_inr=request.estimated_cost_micro_inr,
                    defect_solvability_bps=request.defect_solvability_bps,
                    case_complexity_input=effective_complexity_input,
                )

                # Idempotent replay check on (tenant_id, lease_id)
                await cur.execute(
                    """
                    SELECT lease_status, estimated_cost_micro_inr, lease_expires_at_utc
                      FROM demand_finops_tranche_leases
                     WHERE tenant_id = %s AND lease_id = %s
                     LIMIT 1
                    """,
                    (tid, request.lease_id),
                )
                existing = await cur.fetchone()
                if existing is not None:
                    ex_status = DemandTrancheLeaseStatus(str(existing[0]))
                    ex_cost = int(existing[1])
                    ex_exp = _iso_utc(existing[2])
                    case_cap = compute_complexity_proxy_case_ceiling_micro_inr(effective_complexity_input)
                    if ex_status is DemandTrancheLeaseStatus.ACTIVE_LEASED:
                        replay_verdict = DemandComplexityProxyCeilingVerdict(
                            case_ceiling_micro_inr=case_cap,
                            wald_solvability_passed=True,
                            wald_short_circuit_zero_rupee=False,
                            admitted=True,
                            band=DemandFinOpsBand.NOMINAL_ALL_LANES,
                            shed_p2_background_lane=False,
                            remaining_case_micro_inr=max(0, case_cap - ex_cost),
                            remaining_monthly_demand_micro_inr=max(
                                0, auth_env.monthly_demand_ceiling_micro_inr - ex_cost
                            ),
                            rejection_code=None,
                        )
                        return DemandFinOpsTrancheReceipt(
                            admitted=True,
                            lease_id=request.lease_id,
                            lease_status=DemandTrancheLeaseStatus.ACTIVE_LEASED,
                            reserved_micro_inr=ex_cost,
                            lease_expires_at_utc=ex_exp,
                            verdict=replay_verdict,
                        )
                    finalized_verdict = DemandComplexityProxyCeilingVerdict(
                        case_ceiling_micro_inr=case_cap,
                        wald_solvability_passed=True,
                        wald_short_circuit_zero_rupee=False,
                        admitted=False,
                        band=DemandFinOpsBand.HARD_CAP_100PCT_DETERMINISTIC_ONLY,
                        shed_p2_background_lane=True,
                        remaining_case_micro_inr=case_cap,
                        remaining_monthly_demand_micro_inr=auth_env.monthly_demand_ceiling_micro_inr,
                        rejection_code=f"FINOPS_TRANCHE_LEASE_ALREADY_{ex_status.value}",
                    )
                    return DemandFinOpsTrancheReceipt(
                        admitted=False,
                        lease_id=request.lease_id,
                        lease_status=ex_status,
                        reserved_micro_inr=0,
                        lease_expires_at_utc=ex_exp,
                        verdict=finalized_verdict,
                    )

                # Aggregate IST MTD / daily / shadow settled spend in finops_usage_ledger
                await cur.execute(
                    """
                    SELECT
                        COALESCE(SUM(billed_cost_micro_inr), 0),
                        COALESCE(
                            SUM(billed_cost_micro_inr) FILTER (
                                WHERE recorded_at >= (date_trunc('day', NOW() AT TIME ZONE 'Asia/Kolkata') AT TIME ZONE 'Asia/Kolkata')
                            ),
                            0
                        ),
                        COALESCE(
                            SUM(billed_cost_micro_inr) FILTER (
                                WHERE lifecycle_cohort = 'DEMAND_SHADOW_CANARY'
                            ),
                            0
                        )
                      FROM finops_usage_ledger
                     WHERE tenant_id = %s
                       AND economic_plane = 'DEMAND_SIDE'
                       AND cache_disposition = 'BILLED_CLOUD_CALL'
                       AND recorded_at >= (date_trunc('month', NOW() AT TIME ZONE 'Asia/Kolkata') AT TIME ZONE 'Asia/Kolkata')
                    """,
                    (tid,),
                )
                settled_row = await cur.fetchone()
                mtd_settled = max(0, int(settled_row[0])) if settled_row and settled_row[0] is not None else 0
                daily_settled = max(0, int(settled_row[1])) if settled_row and settled_row[1] is not None else 0
                shadow_settled = max(0, int(settled_row[2])) if settled_row and settled_row[2] is not None else 0

                await cur.execute(
                    """
                    SELECT COALESCE(SUM(billed_cost_micro_inr), 0)
                      FROM finops_usage_ledger
                     WHERE tenant_id = %s
                       AND economic_plane = 'DEMAND_SIDE'
                       AND cache_disposition = 'BILLED_CLOUD_CALL'
                       AND demand_rfq_id = %s
                    """,
                    (tid, request.quote_case_uuid),
                )
                case_settled_row = await cur.fetchone()
                case_settled = (
                    max(0, int(case_settled_row[0]))
                    if case_settled_row and case_settled_row[0] is not None
                    else 0
                )

                await cur.execute(
                    """
                    SELECT
                        COALESCE(SUM(estimated_cost_micro_inr), 0),
                        COALESCE(
                            SUM(estimated_cost_micro_inr) FILTER (
                                WHERE leased_at_utc >= (date_trunc('day', NOW() AT TIME ZONE 'Asia/Kolkata') AT TIME ZONE 'Asia/Kolkata')
                            ),
                            0
                        ),
                        COALESCE(
                            SUM(estimated_cost_micro_inr) FILTER (
                                WHERE lifecycle_cohort = 'DEMAND_SHADOW_CANARY'
                            ),
                            0
                        ),
                        COALESCE(
                            SUM(estimated_cost_micro_inr) FILTER (
                                WHERE quote_case_uuid = %s
                            ),
                            0
                        )
                      FROM demand_finops_tranche_leases
                     WHERE tenant_id = %s
                       AND lease_status = 'ACTIVE_LEASED'
                       AND lease_expires_at_utc > NOW()
                    """,
                    (request.quote_case_uuid, tid),
                )
                leased_row = await cur.fetchone()
                mtd_leased = max(0, int(leased_row[0])) if leased_row and leased_row[0] is not None else 0
                daily_leased = max(0, int(leased_row[1])) if leased_row and leased_row[1] is not None else 0
                shadow_leased = max(0, int(leased_row[2])) if leased_row and leased_row[2] is not None else 0
                case_leased = max(0, int(leased_row[3])) if leased_row and leased_row[3] is not None else 0

                verdict = evaluate_demand_finops_tranche_gate(
                    request=effective_request,
                    case_settled_and_leased_micro_inr=case_settled + case_leased,
                    tenant_mtd_demand_settled_and_leased_micro_inr=mtd_settled + mtd_leased,
                    tenant_daily_demand_settled_and_leased_micro_inr=daily_settled + daily_leased,
                    tenant_mtd_shadow_settled_and_leased_micro_inr=shadow_settled + shadow_leased,
                )
                if not verdict.admitted:
                    return DemandFinOpsTrancheReceipt(
                        admitted=False,
                        lease_id=None,
                        lease_status=None,
                        reserved_micro_inr=0,
                        lease_expires_at_utc=None,
                        verdict=verdict,
                    )

                await cur.execute(
                    """
                    INSERT INTO demand_finops_tranche_leases (
                        lease_id,
                        tenant_id,
                        quote_case_uuid,
                        revision_label,
                        logical_slot_code,
                        lifecycle_cohort,
                        estimated_cost_micro_inr,
                        lease_status,
                        leased_at_utc,
                        lease_expires_at_utc
                    ) VALUES (
                        %s, %s, %s, %s, %s, %s, %s, 'ACTIVE_LEASED', NOW(),
                        NOW() + make_interval(secs => %s)
                    )
                    RETURNING lease_expires_at_utc
                    """,
                    (
                        effective_request.lease_id,
                        tid,
                        effective_request.quote_case_uuid,
                        effective_request.revision_label,
                        effective_request.logical_slot_code,
                        effective_request.lifecycle_cohort,
                        effective_request.estimated_cost_micro_inr,
                        auth_env.tranche_lease_ttl_seconds,
                    ),
                )
                exp_row = await cur.fetchone()
                expires_iso = _iso_utc(exp_row[0] if exp_row else None)

        return DemandFinOpsTrancheReceipt(
            admitted=True,
            lease_id=effective_request.lease_id,
            lease_status=DemandTrancheLeaseStatus.ACTIVE_LEASED,
            reserved_micro_inr=effective_request.estimated_cost_micro_inr,
            lease_expires_at_utc=expires_iso,
            verdict=verdict,
        )

    async def settle_or_release_tranche_lease(
        self,
        *,
        tenant_id: UUID,
        lease_id: UUID,
        settled: bool,
        settled_usage_event_id: UUID | None = None,
    ) -> None:
        tid = _require_tenant(tenant_id)
        next_status = (
            DemandTrancheLeaseStatus.SETTLED.value
            if settled
            else DemandTrancheLeaseStatus.RELEASED.value
        )
        usage_event_val = settled_usage_event_id if settled else None

        async with tenant_scoped_tx(self._pool, tid) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT lease_status
                      FROM demand_finops_tranche_leases
                     WHERE tenant_id = %s AND lease_id = %s
                       FOR UPDATE
                    """,
                    (tid, lease_id),
                )
                row = await cur.fetchone()
                if row is None:
                    raise KeyError("FINOPS_TRANCHE_LEASE_NOT_FOUND")
                cur_status = str(row[0])
                if cur_status == "EXPIRED_RECLAIMED":
                    # The lease ran past its TTL and its reservation was taken back. The work may
                    # still have finished, so its real spend is linked to the lease; a release of
                    # an already reclaimed lease has nothing left to do.
                    if not settled:
                        return
                elif cur_status != DemandTrancheLeaseStatus.ACTIVE_LEASED.value:
                    raise RuntimeError(f"FINOPS_TRANCHE_LEASE_ALREADY_FINALIZED:{cur_status}")
                await cur.execute(
                    """
                    UPDATE demand_finops_tranche_leases
                       SET lease_status = %s,
                           settled_usage_event_id = %s,
                           resolved_at_utc = NOW()
                     WHERE tenant_id = %s AND lease_id = %s
                    """,
                    (next_status, usage_event_val, tid, lease_id),
                )

    async def get_effective_autonomy_state(
        self,
        tenant_id: UUID,
    ) -> DemandAutonomyKillSwitchState:
        tid = _require_tenant(tenant_id)
        async with tenant_scoped_read_tx(self._pool, tid) as conn:
            async with conn.cursor() as cur:
                return await self._load_autonomy_state_in_cur(cur, tid)

    async def update_finops_envelope(
        self,
        *,
        envelope: DemandFinOpsEnvelopeSpec,
        actor_oid: UUID,
        actor_display_name: str,
        reason: str,
        notary_key_id: str,
        notary_ed25519_sig_hex: str,
        worm_event_id: UUID | None,
        actor_auth_mode: str = "ENTRA_OIDC_V2",
        actor_token_uti_sha256: str = "",
        actor_auth_age_seconds: int = 0,
    ) -> DemandFinOpsEnvelopeSpec:
        _ = (actor_auth_mode, actor_token_uti_sha256, actor_auth_age_seconds)
        tid = _require_tenant(envelope.tenant_id)
        clean_reason = reason.strip()
        clean_actor_display = actor_display_name.strip()
        clean_key_id = notary_key_id.strip()
        if not clean_reason or not clean_actor_display:
            raise ValueError("reason and actor_display_name must be non-blank")
        if not clean_key_id:
            raise ValueError("notary_key_id must be non-blank")
        sig_hex = assert_non_forged_ed25519_sig_hex(
            notary_ed25519_sig_hex,
            field_label="notary_ed25519_sig_hex",
        )
        if envelope.shadow_canary_monthly_cap_micro_inr > 3_000_000_000:
            raise ValueError("WALL4_UAT_SHADOW_MONTHLY_SUBCAP_EXCEEDS_3000_INR")

        async with tenant_scoped_tx(self._pool, tid) as conn:
            async with conn.cursor() as cur:
                eff_worm_event_id = worm_event_id
                if eff_worm_event_id is not None:
                    await cur.execute(
                        """
                        SELECT 1
                          FROM public.supply_governance_worm_ledger
                         WHERE tenant_id = %s
                           AND event_id = %s
                         LIMIT 1
                        """,
                        (str(tid), str(eff_worm_event_id)),
                    )
                    if await cur.fetchone() is None:
                        eff_worm_event_id = None
                await cur.execute(
                    """
                    INSERT INTO demand_finops_envelopes (
                        tenant_id,
                        monthly_demand_ceiling_micro_inr,
                        daily_demand_soft_cap_micro_inr,
                        per_quote_hard_cap_micro_inr,
                        shadow_canary_monthly_cap_micro_inr,
                        tranche_lease_ttl_seconds,
                        engineer_assist_attention_value_micro_inr,
                        notary_key_id,
                        notary_key_role_scope,
                        notary_ed25519_sig_hex,
                        worm_event_id,
                        updated_by_oid,
                        updated_by_display,
                        update_reason,
                        updated_at_utc
                    ) VALUES (
                        %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, NOW()
                    )
                    ON CONFLICT (tenant_id) DO UPDATE SET
                        monthly_demand_ceiling_micro_inr = EXCLUDED.monthly_demand_ceiling_micro_inr,
                        daily_demand_soft_cap_micro_inr = EXCLUDED.daily_demand_soft_cap_micro_inr,
                        per_quote_hard_cap_micro_inr = EXCLUDED.per_quote_hard_cap_micro_inr,
                        shadow_canary_monthly_cap_micro_inr = EXCLUDED.shadow_canary_monthly_cap_micro_inr,
                        tranche_lease_ttl_seconds = EXCLUDED.tranche_lease_ttl_seconds,
                        engineer_assist_attention_value_micro_inr = EXCLUDED.engineer_assist_attention_value_micro_inr,
                        notary_key_id = EXCLUDED.notary_key_id,
                        notary_key_role_scope = EXCLUDED.notary_key_role_scope,
                        notary_ed25519_sig_hex = EXCLUDED.notary_ed25519_sig_hex,
                        worm_event_id = EXCLUDED.worm_event_id,
                        updated_by_oid = EXCLUDED.updated_by_oid,
                        updated_by_display = EXCLUDED.updated_by_display,
                        update_reason = EXCLUDED.update_reason,
                        updated_at_utc = NOW()
                    """,
                    (
                        tid,
                        envelope.monthly_demand_ceiling_micro_inr,
                        envelope.daily_demand_soft_cap_micro_inr,
                        envelope.per_quote_hard_cap_micro_inr,
                        envelope.shadow_canary_monthly_cap_micro_inr,
                        envelope.tranche_lease_ttl_seconds,
                        envelope.engineer_assist_attention_value_micro_inr,
                        clean_key_id,
                        _REQUIRED_GOVERNANCE_KEY_ROLE_SCOPE,
                        sig_hex,
                        eff_worm_event_id,
                        actor_oid,
                        clean_actor_display,
                        clean_reason,
                    ),
                )
        return envelope

    async def record_autonomy_or_qos_mutation(
        self,
        *,
        tenant_id: UUID,
        action_kind: DemandKillSwitchActionKind,
        new_autonomy_tier: QuoteAutonomyTier,
        new_nursery_stage: NurseryRolloutStage,
        emergency_kill_switch_engaged: bool,
        qos_policy: DemandQosPolicySpec,
        reason_text: str,
        actor_entra_oid: UUID,
        actor_auth_mode: str,
        actor_token_uti_sha256: str,
        actor_auth_age_seconds: int,
    ) -> tuple[DemandAutonomyKillSwitchState, DemandKillSwitchAuditEvent]:
        tid = _require_tenant(tenant_id)
        max_age = (
            KILL_SWITCH_EMERGENCY_BRAKE_MAX_AUTH_AGE_SECONDS
            if action_kind is DemandKillSwitchActionKind.KILL_SWITCH_ENGAGED
            else KILL_SWITCH_REARM_MAX_AUTH_AGE_SECONDS
        )
        if (
            isinstance(actor_auth_age_seconds, bool)
            or not isinstance(actor_auth_age_seconds, int)
            or actor_auth_age_seconds < 0
            or actor_auth_age_seconds > max_age
        ):
            raise PermissionError("STEP_UP_AUTH_AGE_EXCEEDED")

        norm_auth_mode = str(actor_auth_mode or "").strip().upper()
        if norm_auth_mode not in _ALLOWED_KILL_SWITCH_AUTH_MODES:
            raise ValueError(f"INVALID_KILL_SWITCH_ACTOR_AUTH_MODE:{actor_auth_mode!r}")

        uti_sha = str(actor_token_uti_sha256 or "").strip().lower()
        if _HEX64_RE.fullmatch(uti_sha) is None:
            raise ValueError("INVALID_ACTOR_TOKEN_UTI_SHA256")

        clean_reason = reason_text.strip()
        if not clean_reason:
            raise ValueError("reason_text must be non-blank")

        if str(self._worm_notary.key_role_scope).strip().upper() != _REQUIRED_GOVERNANCE_KEY_ROLE_SCOPE:
            raise PermissionError(
                f"INVALID_NOTARY_KEY_ROLE_SCOPE: expected {_REQUIRED_GOVERNANCE_KEY_ROLE_SCOPE}"
            )

        audit_event_id = uuid4()

        async with tenant_scoped_tx(self._pool, tid) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    "SELECT pg_advisory_xact_lock(%s, hashtext(%s))",
                    (DEMAND_KILL_SWITCH_ADVISORY_LOCK_NS, str(tid)),
                )

                prev_state = await self._load_autonomy_state_in_cur(cur, tid)

                # Each action changes only its own part of the posture. The other part is taken
                # from the row read under the lock above, never from the caller's earlier read,
                # so a QoS update cannot release a kill switch engaged in the meantime, and a
                # kill-switch or tier change cannot roll back a QoS policy saved in the meantime.
                if action_kind is DemandKillSwitchActionKind.QOS_POLICY_UPDATED:
                    new_autonomy_tier = prev_state.configured_autonomy_tier
                    new_nursery_stage = prev_state.nursery_rollout_stage
                    emergency_kill_switch_engaged = prev_state.emergency_kill_switch_engaged
                else:
                    qos_policy = prev_state.qos_policy
                qos_snapshot_dict = _qos_policy_to_snapshot_dict(qos_policy)
                qos_snapshot_json = canonicalize_jcs_bytes(qos_snapshot_dict).decode("utf-8")

                await cur.execute(
                    """
                    SELECT trim(row_chain_sha256)
                      FROM demand_kill_switch_audit_events
                     WHERE tenant_id = %s
                     ORDER BY audit_seq DESC
                     LIMIT 1
                    """,
                    (tid,),
                )
                tail_row = await cur.fetchone()
                prev_chain_sha256 = (
                    str(tail_row[0]).lower() if tail_row and tail_row[0] else GENESIS_CHAIN_SHA256
                )

                active_key_id = str(self._worm_notary.active_key_id)
                signable_bytes = _build_kill_switch_signable_envelope_bytes(
                    audit_event_id=audit_event_id,
                    tenant_id=tid,
                    action_kind=action_kind,
                    previous_autonomy_tier=prev_state.configured_autonomy_tier,
                    new_autonomy_tier=new_autonomy_tier,
                    previous_nursery_stage=prev_state.nursery_rollout_stage,
                    new_nursery_stage=new_nursery_stage,
                    emergency_kill_switch_engaged=emergency_kill_switch_engaged,
                    qos_policy=qos_policy,
                    reason_text=clean_reason,
                    actor_entra_oid=actor_entra_oid,
                    actor_auth_mode=norm_auth_mode,
                    actor_token_uti_sha256=uti_sha,
                    actor_auth_age_seconds=actor_auth_age_seconds,
                    prev_chain_sha256=prev_chain_sha256,
                    notary_key_id=active_key_id,
                )
                notary_key_id, pub_hex, raw_sig_hex = self._worm_notary.sign_jcs_payload_raw(signable_bytes)
                if notary_key_id != active_key_id:
                    signable_bytes = _build_kill_switch_signable_envelope_bytes(
                        audit_event_id=audit_event_id,
                        tenant_id=tid,
                        action_kind=action_kind,
                        previous_autonomy_tier=prev_state.configured_autonomy_tier,
                        new_autonomy_tier=new_autonomy_tier,
                        previous_nursery_stage=prev_state.nursery_rollout_stage,
                        new_nursery_stage=new_nursery_stage,
                        emergency_kill_switch_engaged=emergency_kill_switch_engaged,
                        qos_policy=qos_policy,
                        reason_text=clean_reason,
                        actor_entra_oid=actor_entra_oid,
                        actor_auth_mode=norm_auth_mode,
                        actor_token_uti_sha256=uti_sha,
                        actor_auth_age_seconds=actor_auth_age_seconds,
                        prev_chain_sha256=prev_chain_sha256,
                        notary_key_id=notary_key_id,
                    )
                    notary_key_id, pub_hex, raw_sig_hex = self._worm_notary.sign_jcs_payload_raw(signable_bytes)
                sig_hex = assert_non_forged_ed25519_sig_hex(
                    raw_sig_hex,
                    field_label="notary_ed25519_sig_hex",
                )

                await cur.execute(
                    """
                    INSERT INTO notary_public_keys (
                        key_id, tenant_id, algorithm, public_key_hex, is_active, key_role_scope
                    )
                    VALUES (%s, %s, 'Ed25519', %s, TRUE, %s)
                    ON CONFLICT (key_id) DO NOTHING
                    """,
                    (notary_key_id, tid, pub_hex, _REQUIRED_GOVERNANCE_KEY_ROLE_SCOPE),
                )
                await cur.execute(
                    """
                    SELECT is_active, retired_at_utc, compromised_revoked_at_utc, key_role_scope
                      FROM notary_public_keys
                     WHERE key_id = %s
                       AND tenant_id = %s
                     LIMIT 1
                    """,
                    (notary_key_id, tid),
                )
                key_row = await cur.fetchone()
                if (
                    key_row is None
                    or not bool(key_row[0])
                    or key_row[1] is not None
                    or key_row[2] is not None
                    or str(key_row[3] or "").strip().upper() != _REQUIRED_GOVERNANCE_KEY_ROLE_SCOPE
                ):
                    raise PermissionError("WORKBENCH_GOVERNANCE_NOTARY_KEY_INACTIVE_OR_REVOKED")

                row_chain_sha256 = compute_worm_row_chain_sha256(
                    prev_chain_sha256=prev_chain_sha256,
                    signable_envelope_bytes=signable_bytes,
                    notary_ed25519_sig_hex=sig_hex,
                )

                await cur.execute(
                    """
                    INSERT INTO demand_kill_switch_audit_events (
                        audit_event_id,
                        tenant_id,
                        action_kind,
                        previous_autonomy_tier,
                        new_autonomy_tier,
                        previous_nursery_stage,
                        new_nursery_stage,
                        emergency_kill_switch_engaged,
                        qos_snapshot_json,
                        reason_text,
                        actor_entra_oid,
                        actor_auth_mode,
                        actor_token_uti_sha256,
                        actor_auth_age_seconds,
                        notary_key_id,
                        notary_key_role_scope,
                        notary_ed25519_sig_hex,
                        prev_chain_sha256,
                        row_chain_sha256
                    ) VALUES (
                        %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
                    )
                    RETURNING audit_seq, recorded_at_utc
                    """,
                    (
                        audit_event_id,
                        tid,
                        action_kind.value,
                        prev_state.configured_autonomy_tier.value,
                        new_autonomy_tier.value,
                        prev_state.nursery_rollout_stage.value,
                        new_nursery_stage.value,
                        bool(emergency_kill_switch_engaged),
                        qos_snapshot_json,
                        clean_reason,
                        actor_entra_oid,
                        norm_auth_mode,
                        uti_sha,
                        actor_auth_age_seconds,
                        notary_key_id,
                        _REQUIRED_GOVERNANCE_KEY_ROLE_SCOPE,
                        sig_hex,
                        prev_chain_sha256,
                        row_chain_sha256,
                    ),
                )
                inserted_row = await cur.fetchone()
                audit_seq = int(inserted_row[0])
                recorded_at_iso = _iso_utc(inserted_row[1])

                await cur.execute(
                    """
                    INSERT INTO demand_autonomy_kill_switches (
                        tenant_id,
                        configured_autonomy_tier,
                        nursery_rollout_stage,
                        emergency_kill_switch_engaged,
                        kill_switch_reason,
                        qos_p0_weight_bps,
                        qos_p1_weight_bps,
                        qos_p2_weight_bps,
                        aimd_max_demand_workers,
                        queue_depth_shed_p2_threshold,
                        last_audit_event_id,
                        updated_by_oid,
                        updated_at_utc
                    ) VALUES (
                        %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, NOW()
                    )
                    ON CONFLICT (tenant_id) DO UPDATE SET
                        configured_autonomy_tier = EXCLUDED.configured_autonomy_tier,
                        nursery_rollout_stage = EXCLUDED.nursery_rollout_stage,
                        emergency_kill_switch_engaged = EXCLUDED.emergency_kill_switch_engaged,
                        kill_switch_reason = EXCLUDED.kill_switch_reason,
                        qos_p0_weight_bps = EXCLUDED.qos_p0_weight_bps,
                        qos_p1_weight_bps = EXCLUDED.qos_p1_weight_bps,
                        qos_p2_weight_bps = EXCLUDED.qos_p2_weight_bps,
                        aimd_max_demand_workers = EXCLUDED.aimd_max_demand_workers,
                        queue_depth_shed_p2_threshold = EXCLUDED.queue_depth_shed_p2_threshold,
                        last_audit_event_id = EXCLUDED.last_audit_event_id,
                        updated_by_oid = EXCLUDED.updated_by_oid,
                        updated_at_utc = NOW()
                    RETURNING updated_at_utc
                    """,
                    (
                        tid,
                        new_autonomy_tier.value,
                        new_nursery_stage.value,
                        bool(emergency_kill_switch_engaged),
                        clean_reason,
                        qos_policy.p0_weight_bps,
                        qos_policy.p1_weight_bps,
                        qos_policy.p2_weight_bps,
                        qos_policy.aimd_max_demand_workers,
                        qos_policy.queue_depth_shed_p2_threshold,
                        audit_event_id,
                        actor_entra_oid,
                    ),
                )
                st_ts_row = await cur.fetchone()
                updated_at_iso = _iso_utc(st_ts_row[0] if st_ts_row else recorded_at_iso)

        effective_tier = resolve_effective_quote_autonomy_tier(
            configured_tier=new_autonomy_tier,
            emergency_kill_switch_engaged=emergency_kill_switch_engaged,
        )
        new_state = DemandAutonomyKillSwitchState(
            tenant_id=tid,
            configured_autonomy_tier=new_autonomy_tier,
            effective_autonomy_tier=effective_tier,
            nursery_rollout_stage=new_nursery_stage,
            emergency_kill_switch_engaged=emergency_kill_switch_engaged,
            kill_switch_reason=clean_reason,
            qos_policy=qos_policy,
            last_audit_event_id=audit_event_id,
            updated_by_oid=actor_entra_oid,
            updated_at_utc=updated_at_iso,
        )
        audit_event = DemandKillSwitchAuditEvent(
            audit_event_id=audit_event_id,
            tenant_id=tid,
            audit_seq=audit_seq,
            action_kind=action_kind,
            previous_autonomy_tier=prev_state.configured_autonomy_tier,
            new_autonomy_tier=new_autonomy_tier,
            previous_nursery_stage=prev_state.nursery_rollout_stage,
            new_nursery_stage=new_nursery_stage,
            emergency_kill_switch_engaged=emergency_kill_switch_engaged,
            qos_policy=qos_policy,
            reason_text=clean_reason,
            actor_entra_oid=actor_entra_oid,
            actor_auth_mode=norm_auth_mode,
            actor_token_uti_sha256=uti_sha,
            actor_auth_age_seconds=actor_auth_age_seconds,
            notary_key_id=notary_key_id,
            notary_key_role_scope=_REQUIRED_GOVERNANCE_KEY_ROLE_SCOPE,
            notary_ed25519_sig_hex=sig_hex,
            prev_chain_sha256=prev_chain_sha256,
            row_chain_sha256=row_chain_sha256,
            recorded_at_utc=recorded_at_iso,
        )
        return new_state, audit_event

    async def get_control_room_overview(
        self,
        tenant_id: UUID,
        *,
        recent_audit_limit: int = 20,
    ) -> DemandControlRoomOverviewSnapshot:
        tid = _require_tenant(tenant_id)
        if (
            not isinstance(recent_audit_limit, int)
            or isinstance(recent_audit_limit, bool)
            or recent_audit_limit < 0
        ):
            raise ValueError("recent_audit_limit must be strict non-negative int")

        async with tenant_scoped_read_tx(self._pool, tid) as conn:
            async with conn.cursor() as cur:
                envelope = await self._load_authoritative_envelope_in_cur(cur, tid)
                autonomy_state = await self._load_autonomy_state_in_cur(cur, tid)

                await cur.execute(
                    """
                    SELECT
                        COALESCE(SUM(billed_cost_micro_inr), 0),
                        COALESCE(
                            SUM(billed_cost_micro_inr) FILTER (
                                WHERE recorded_at >= (date_trunc('day', NOW() AT TIME ZONE 'Asia/Kolkata') AT TIME ZONE 'Asia/Kolkata')
                            ),
                            0
                        ),
                        COALESCE(
                            SUM(billed_cost_micro_inr) FILTER (
                                WHERE lifecycle_cohort = 'DEMAND_SHADOW_CANARY'
                            ),
                            0
                        )
                      FROM finops_usage_ledger
                     WHERE tenant_id = %s
                       AND economic_plane = 'DEMAND_SIDE'
                       AND cache_disposition = 'BILLED_CLOUD_CALL'
                       AND recorded_at >= (date_trunc('month', NOW() AT TIME ZONE 'Asia/Kolkata') AT TIME ZONE 'Asia/Kolkata')
                    """,
                    (tid,),
                )
                spend_row = await cur.fetchone()
                mtd_settled = max(0, int(spend_row[0])) if spend_row and spend_row[0] is not None else 0
                daily_settled = max(0, int(spend_row[1])) if spend_row and spend_row[1] is not None else 0
                shadow_settled = max(0, int(spend_row[2])) if spend_row and spend_row[2] is not None else 0

                await cur.execute(
                    """
                    SELECT COALESCE(SUM(estimated_cost_micro_inr), 0), COUNT(*)
                      FROM demand_finops_tranche_leases
                     WHERE tenant_id = %s
                       AND lease_status = 'ACTIVE_LEASED'
                       AND lease_expires_at_utc > NOW()
                    """,
                    (tid,),
                )
                lease_row = await cur.fetchone()
                active_leased = max(0, int(lease_row[0])) if lease_row and lease_row[0] is not None else 0
                active_count = max(0, int(lease_row[1])) if lease_row and lease_row[1] is not None else 0

                await cur.execute(
                    """
                    SELECT binding_id,
                           tenant_id,
                           plane_quota_pool,
                           logical_slot_code,
                           provider_vendor,
                           azure_region,
                           azure_geography,
                           deployment_sku,
                           deployment_name,
                           model_family_lineage,
                           pinned_model_version,
                           embedding_dimensions,
                           zdr_abuse_opt_out_enabled,
                           tpm_quota_limit,
                           rate_card_id,
                           is_active,
                           created_at_utc
                      FROM v_demand_live_model_slot_bindings
                     WHERE tenant_id = %s
                     ORDER BY logical_slot_code ASC
                    """,
                    (tid,),
                )
                slot_rows = await cur.fetchall()
                live_slots = tuple(
                    DemandModelSlotBindingView(
                        binding_id=r[0] if isinstance(r[0], UUID) else UUID(str(r[0])),
                        tenant_id=r[1] if isinstance(r[1], UUID) else UUID(str(r[1])),
                        plane_quota_pool=str(r[2]),
                        logical_slot_code=str(r[3]),
                        provider_vendor=str(r[4]),
                        azure_region=str(r[5]),
                        azure_geography=str(r[6]),
                        deployment_sku=str(r[7]),
                        deployment_name=str(r[8]),
                        model_family_lineage=str(r[9]),
                        pinned_model_version=str(r[10]),
                        embedding_dimensions=int(r[11]) if r[11] is not None else None,
                        zdr_abuse_opt_out_enabled=bool(r[12]),
                        tpm_quota_limit=int(r[13]),
                        rate_card_id=str(r[14]),
                        is_active=bool(r[15]),
                        created_at_utc=_iso_utc(r[16]),
                    )
                    for r in slot_rows
                )

                await cur.execute(
                    """
                    SELECT key_id,
                           tenant_id,
                           trim(public_key_hex),
                           is_active,
                           activated_at_utc,
                           retired_at_utc,
                           compromised_revoked_at_utc,
                           key_role_scope
                      FROM notary_public_keys
                     WHERE tenant_id = %s
                    """,
                    (tid,),
                )
                key_rows = await cur.fetchall()
                public_keys_by_id: dict[str, NotaryPublicKeyRecord] = {
                    str(kr[0]): NotaryPublicKeyRecord(
                        key_id=str(kr[0]),
                        tenant_id=str(kr[1]),
                        public_key_hex=str(kr[2]).lower(),
                        is_active=bool(kr[3]),
                        activated_at_utc=_iso_utc(kr[4]),
                        retired_at_utc=_iso_utc(kr[5]) if kr[5] is not None else None,
                        compromised_revoked_at_utc=_iso_utc(kr[6]) if kr[6] is not None else None,
                        key_role_scope=str(kr[7] or _REQUIRED_GOVERNANCE_KEY_ROLE_SCOPE).strip().upper(),
                    )
                    for kr in key_rows
                }

                await cur.execute(
                    """
                    SELECT audit_event_id,
                           tenant_id,
                           audit_seq,
                           action_kind,
                           previous_autonomy_tier,
                           new_autonomy_tier,
                           previous_nursery_stage,
                           new_nursery_stage,
                           emergency_kill_switch_engaged,
                           qos_snapshot_json,
                           reason_text,
                           actor_entra_oid,
                           actor_auth_mode,
                           trim(actor_token_uti_sha256),
                           actor_auth_age_seconds,
                           notary_key_id,
                           notary_key_role_scope,
                           trim(notary_ed25519_sig_hex),
                           trim(prev_chain_sha256),
                           trim(row_chain_sha256),
                           recorded_at_utc
                      FROM demand_kill_switch_audit_events
                     WHERE tenant_id = %s
                     ORDER BY audit_seq ASC
                    """,
                    (tid,),
                )
                audit_rows = await cur.fetchall()

        all_events = tuple(
            DemandKillSwitchAuditEvent(
                audit_event_id=r[0] if isinstance(r[0], UUID) else UUID(str(r[0])),
                tenant_id=r[1] if isinstance(r[1], UUID) else UUID(str(r[1])),
                audit_seq=int(r[2]),
                action_kind=DemandKillSwitchActionKind(str(r[3])),
                previous_autonomy_tier=QuoteAutonomyTier(str(r[4])),
                new_autonomy_tier=QuoteAutonomyTier(str(r[5])),
                previous_nursery_stage=NurseryRolloutStage(str(r[6])),
                new_nursery_stage=NurseryRolloutStage(str(r[7])),
                emergency_kill_switch_engaged=bool(r[8]),
                qos_policy=_qos_policy_from_snapshot_json(r[9]),
                reason_text=str(r[10]),
                actor_entra_oid=r[11] if isinstance(r[11], UUID) else UUID(str(r[11])),
                actor_auth_mode=str(r[12]),
                actor_token_uti_sha256=str(r[13]).lower(),
                actor_auth_age_seconds=int(r[14]),
                notary_key_id=str(r[15]),
                notary_key_role_scope=str(r[16]),
                notary_ed25519_sig_hex=str(r[17]).lower(),
                prev_chain_sha256=str(r[18]).lower(),
                row_chain_sha256=str(r[19]).lower(),
                recorded_at_utc=_iso_utc(r[20]),
            )
            for r in audit_rows
        )

        audit_chain_valid, head_chain_sha256 = _verify_kill_switch_audit_chain(
            all_events,
            public_keys_by_id,
        )
        recent_events = () if recent_audit_limit == 0 else all_events[-recent_audit_limit:]
        etag_seed = _build_control_room_etag_seed(
            tenant_id=tid,
            envelope=envelope,
            mtd_demand_settled_micro_inr=mtd_settled,
            daily_demand_settled_micro_inr=daily_settled,
            mtd_shadow_settled_micro_inr=shadow_settled,
            active_tranche_leased_micro_inr=active_leased,
            active_tranche_count=active_count,
            autonomy_state=autonomy_state,
            slot_count=len(live_slots),
            head_chain_sha256=head_chain_sha256,
            audit_chain_valid=audit_chain_valid,
        )
        return DemandControlRoomOverviewSnapshot(
            tenant_id=tid,
            finops_envelope=envelope,
            mtd_demand_settled_micro_inr=mtd_settled,
            daily_demand_settled_micro_inr=daily_settled,
            mtd_shadow_settled_micro_inr=shadow_settled,
            active_tranche_leased_micro_inr=active_leased,
            active_tranche_count=active_count,
            autonomy_state=autonomy_state,
            live_model_slots=live_slots,
            recent_kill_switch_audit_events=recent_events,
            audit_chain_valid=audit_chain_valid,
            snapshot_etag_seed=etag_seed,
        )

    async def read_queue_telemetry_ro_async(
        self,
        *,
        tenant_id: UUID,
    ) -> DemandQueueTelemetrySnapshot:
        tid = _require_tenant(tenant_id)
        async with tenant_scoped_read_tx(self._pool, tid) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT COUNT(*) FILTER (WHERE status = 'QUEUED'),
                           COUNT(*) FILTER (WHERE status = 'RUNNING'),
                           COUNT(*) FILTER (
                               WHERE status IN ('QUEUED', 'RUNNING')
                                 AND job_priority_band = 0
                           ),
                           COALESCE(
                               FLOOR(
                                   EXTRACT(
                                       EPOCH FROM (
                                           NOW() - MIN(created_at) FILTER (WHERE status = 'QUEUED')
                                       )
                                   )
                               )::bigint,
                               0
                           )
                      FROM public.demand_rfq_jobs
                     WHERE tenant_id = %s
                    """,
                    (tid,),
                )
                j_row = await cur.fetchone()
                queued_cnt = max(0, int(j_row[0] or 0)) if j_row is not None else 0
                running_cnt = max(0, int(j_row[1] or 0)) if j_row is not None else 0
                p0_cnt = max(0, int(j_row[2] or 0)) if j_row is not None else 0
                oldest_sec = max(0, int(j_row[3] or 0)) if j_row is not None else 0

                await cur.execute(
                    """
                    SELECT aimd_max_demand_workers
                      FROM public.demand_autonomy_kill_switches
                     WHERE tenant_id = %s
                     LIMIT 1
                    """,
                    (tid,),
                )
                k_row = await cur.fetchone()
                aimd_workers = max(1, int(k_row[0])) if k_row is not None and k_row[0] is not None else 4

        active_total = queued_cnt + running_cnt
        p0_share_bps = min(10_000, (p0_cnt * 10_000) // active_total) if active_total > 0 else 0
        p0_anomaly = bool(active_total >= 3 and p0_share_bps > 4_000)
        return DemandQueueTelemetrySnapshot(
            tenant_id=tid,
            queued_jobs_count=queued_cnt,
            running_jobs_count=running_cnt,
            p0_share_bps=p0_share_bps,
            p0_anomaly_alert=p0_anomaly,
            oldest_queued_age_seconds=oldest_sec,
            aimd_max_demand_workers=aimd_workers,
            computed_at_utc=datetime.now(UTC),
        )


__all__: tuple[str, ...] = (
    "DEMAND_FINOPS_LEASE_ADVISORY_LOCK_NS",
    "DEMAND_KILL_SWITCH_ADVISORY_LOCK_NS",
    "PostgresDemandFinOpsAndControlRoomRepository",
)

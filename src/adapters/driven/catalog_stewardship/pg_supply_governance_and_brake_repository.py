"""PG16 Adapters for `067.sql` Supply Brake, 2-Touch Proposals & Supply-Demand Seam Bridges.

Coordinates (`RULE-03`):
- [Row 3: System of State & Flow x Col 2: PostgreSQL 16 Tenant-RLS Repository & Seam Bridge]
- Is It a Sidecar?: NO (implements `SupplyCompilationBrakeRepositoryPort`, `SupplyGovernanceProposalRepositoryPort`,
  `SupplyEpochSafetyDeltaPort`, and `SupplyDiagnosticsFindingBridgePort`).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import datetime, timedelta, timezone
import hashlib
import json
import re
from typing import Any
from uuid import UUID, uuid4

from src.adapters.driven.db.pg_pool import tenant_scoped_tx
from src.core.ports.driven.platform_observability_and_ops_ports import (
    AtomicCountersignOutcome,
    AtomicSafetyRecallSpec,
    AtomicVerticalPackBindingSpec,
    SupplyCompilationBrakeRepositoryPort,
    SupplyCompilationBrakeStateRecord,
    SupplyGovernanceProposalRecord,
    SupplyGovernanceProposalRepositoryPort,
    SupplyProposalKind,
    SupplyProposalStatus,
)
from src.core.ports.driven.platform_vault_finops_worm_ports import GovernanceWormNotaryPort
from src.core.shared_kernel.demand.demand_finops_parity_contracts import resolve_band_b_policy_actor_oid
from src.core.shared_kernel.worm_ledger import WormGovernancePinInput, canonicalize_jcs_bytes
from src.core.ports.driven.supply_demand_seam_ports import (
    DiagnosticsRcFindingBridgeReceipt,
    FamilySafetyDeltaItem,
    SupplyDiagnosticsFindingBridgePort,
    SupplyEpochSafetyDeltaPort,
    SupplyEpochSafetyDeltaReport,
)
from src.core.shared_kernel.workflow_trace_contracts import RootCauseCategory

_KIND_TO_SQL: dict[SupplyProposalKind, str] = {
    SupplyProposalKind.EPOCH_PROMOTION_SEAL: "LANE2_EPOCH_PROMOTION",
    SupplyProposalKind.LANE2_RULE_OR_JOIN_ACTIVATION: "LANE2_RULE_OR_JOIN",
    SupplyProposalKind.STATUTORY_CERT_RATIFICATION: "STATUTORY_CERT_RATIFY",
    SupplyProposalKind.STATUTORY_CERT_REVOCATION: "STATUTORY_CERT_REVOKE",
    SupplyProposalKind.SAFETY_RECALL_ACTIVATION: "SAFETY_HOLDBACK_OVERRIDE",
    SupplyProposalKind.VERTICAL_PACK_BINDING_MUTATION: "VERTICAL_PACK_BINDING",
    SupplyProposalKind.E0_SOLO_BREAK_GLASS_SEAL: "BREAK_GLASS_SOLO_E0",
}
_SQL_TO_KIND: dict[str, SupplyProposalKind] = {v: k for k, v in _KIND_TO_SQL.items()}
_SQL_TO_KIND["STATIONERY_TEMPLATE_BIND"] = SupplyProposalKind.LANE2_RULE_OR_JOIN_ACTIVATION

_STATUS_TO_SQL: dict[SupplyProposalStatus, str] = {
    SupplyProposalStatus.PENDING_PEER: "PENDING_COUNTERSIGN",
    SupplyProposalStatus.COUNTERSIGNED_COMMITTED: "RATIFIED",
    SupplyProposalStatus.REJECTED: "REJECTED",
    SupplyProposalStatus.EXPIRED: "EXPIRED",
}
_SQL_TO_STATUS: dict[str, SupplyProposalStatus] = {v: k for k, v in _STATUS_TO_SQL.items()}
_SQL_TO_STATUS["SUPERSEDED"] = SupplyProposalStatus.EXPIRED


class PgSupplyCompilationBrakeRepository(SupplyCompilationBrakeRepositoryPort):
    """PostgreSQL 16 async repository over `067.sql` `supply_compilation_brake_state`."""

    def __init__(self, pool: Any) -> None:
        self._pool = pool

    async def get_brake_state_ro_async(
        self,
        *,
        tenant_id: UUID,
    ) -> SupplyCompilationBrakeStateRecord:
        async with tenant_scoped_tx(self._pool, tenant_id, read_only=True) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT is_braked, COALESCE(brake_reason, ''), braked_by_oid,
                           safety_revocation_seq, updated_at_utc
                      FROM public.supply_compilation_brake_state
                     WHERE tenant_id = %s
                    """,
                    (tenant_id,),
                )
                r = await cur.fetchone()
        if r is None:
            return SupplyCompilationBrakeStateRecord(
                tenant_id=tenant_id,
                brake_engaged=False,
                brake_reason="",
                brake_actor_oid=None,
                safety_revocation_seq=0,
                updated_at_utc=datetime.now(timezone.utc),
            )
        return SupplyCompilationBrakeStateRecord(
            tenant_id=tenant_id,
            brake_engaged=bool(r[0]),
            brake_reason=str(r[1] or ""),
            brake_actor_oid=UUID(str(r[2])) if r[2] else None,
            safety_revocation_seq=int(r[3] or 0),
            updated_at_utc=r[4],
        )

    async def set_brake_state_async(
        self,
        *,
        tenant_id: UUID,
        engaged: bool,
        reason: str,
        actor_oid: UUID,
    ) -> SupplyCompilationBrakeStateRecord:
        now_utc = datetime.now(timezone.utc)
        braked_ts = now_utc if engaged else None
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    INSERT INTO public.supply_compilation_brake_state (
                        tenant_id, is_braked, brake_reason, braked_by_oid,
                        braked_at_utc, safety_revocation_seq, updated_at_utc
                    )
                    VALUES (%s, %s, %s, %s, %s, 0, %s)
                    ON CONFLICT (tenant_id) DO UPDATE SET
                        is_braked = EXCLUDED.is_braked,
                        brake_reason = EXCLUDED.brake_reason,
                        braked_by_oid = EXCLUDED.braked_by_oid,
                        braked_at_utc = EXCLUDED.braked_at_utc,
                        updated_at_utc = EXCLUDED.updated_at_utc
                    RETURNING safety_revocation_seq
                    """,
                    (tenant_id, bool(engaged), reason.strip()[:1000], actor_oid, braked_ts, now_utc),
                )
                r = await cur.fetchone()
        return SupplyCompilationBrakeStateRecord(
            tenant_id=tenant_id,
            brake_engaged=bool(engaged),
            brake_reason=reason.strip()[:1000],
            brake_actor_oid=actor_oid,
            safety_revocation_seq=int((r[0] if r else 0) or 0),
            updated_at_utc=now_utc,
        )

    async def increment_safety_revocation_seq_async(
        self,
        *,
        tenant_id: UUID,
        reason: str,
        actor_oid: UUID,
    ) -> SupplyCompilationBrakeStateRecord:
        now_utc = datetime.now(timezone.utc)
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    INSERT INTO public.supply_compilation_brake_state (
                        tenant_id, is_braked, brake_reason, braked_by_oid,
                        safety_revocation_seq, updated_at_utc
                    )
                    VALUES (%s, FALSE, %s, %s, 1, %s)
                    ON CONFLICT (tenant_id) DO UPDATE SET
                        safety_revocation_seq = public.supply_compilation_brake_state.safety_revocation_seq + 1,
                        brake_reason = EXCLUDED.brake_reason,
                        braked_by_oid = EXCLUDED.braked_by_oid,
                        updated_at_utc = EXCLUDED.updated_at_utc
                    RETURNING is_braked, safety_revocation_seq
                    """,
                    (tenant_id, reason.strip()[:1000], actor_oid, now_utc),
                )
                r = await cur.fetchone()
        return SupplyCompilationBrakeStateRecord(
            tenant_id=tenant_id,
            brake_engaged=bool(r[0]) if r else False,
            brake_reason=reason.strip()[:1000],
            brake_actor_oid=actor_oid,
            safety_revocation_seq=int((r[1] if r else 1) or 1),
            updated_at_utc=now_utc,
        )


class PgSupplyGovernanceProposalRepository(SupplyGovernanceProposalRepositoryPort):
    """PostgreSQL 16 native 2-Touch repository over `067.sql` `supply_governance_proposals`."""

    def __init__(
        self,
        pool: Any,
        *,
        worm_notary: GovernanceWormNotaryPort | None = None,
    ) -> None:
        self._pool = pool
        self._worm_notary = worm_notary

    @staticmethod
    def _row_to_record(tenant_id: UUID, r: Any) -> SupplyGovernanceProposalRecord:
        payload_obj = r[3] if isinstance(r[3], dict) else json.loads(str(r[3] or "{}"))
        justification = str(payload_obj.get("_justification") or "")
        proposer_disp = str(payload_obj.get("_proposer_display_name") or str(r[5]))
        cs_disp = payload_obj.get("_countersigner_display_name")
        cs_note = payload_obj.get("_countersign_note")
        return SupplyGovernanceProposalRecord(
            proposal_id=UUID(str(r[0])),
            tenant_id=tenant_id,
            proposal_kind=_SQL_TO_KIND[str(r[1])],
            target_ref=str(r[2]),
            premise_state_sha256=str(r[4]).strip(),
            payload_json=json.dumps(payload_obj, sort_keys=True),
            justification=justification,
            status=_SQL_TO_STATUS[str(r[13])],
            proposer_oid=UUID(str(r[5])),
            proposer_display_name=proposer_disp,
            proposer_roles=tuple(str(x) for x in (r[6] or ())),
            proposer_uti_sha256=str(r[7]).strip(),
            proposer_auth_age_seconds=int(r[8]),
            countersigner_oid=UUID(str(r[9])) if r[9] else None,
            countersigner_display_name=str(cs_disp) if cs_disp else None,
            countersigner_roles=tuple(str(x) for x in (r[10] or ())),
            countersigner_uti_sha256=str(r[11]).strip() if r[11] else None,
            countersigner_auth_age_seconds=int(r[12]) if r[12] is not None else None,
            countersign_note=str(cs_note) if cs_note else (str(r[14]) if r[14] else None),
            worm_event_id=UUID(str(r[15])) if r[15] else None,
            expires_at_utc=r[16],
            created_at_utc=r[18],
            resolved_at_utc=r[17],
        )

    async def create_proposal_async(
        self,
        *,
        tenant_id: UUID,
        proposal_kind: SupplyProposalKind,
        target_ref: str,
        premise_state_sha256: str,
        payload_json: str,
        justification: str,
        proposer_oid: UUID,
        proposer_display_name: str,
        proposer_roles: tuple[str, ...],
        proposer_uti_sha256: str,
        proposer_auth_age_seconds: int,
        ttl_hours: int = 24,
    ) -> SupplyGovernanceProposalRecord:
        pid = uuid4()
        now_utc = datetime.now(timezone.utc)
        exp_utc = now_utc + timedelta(hours=max(1, min(72, int(ttl_hours))))
        try:
            parsed = json.loads(payload_json or "{}")
            if not isinstance(parsed, dict):
                parsed = {"value": parsed}
        except ValueError:
            parsed = {"raw": payload_json}
        parsed["_justification"] = justification.strip()[:600]
        parsed["_proposer_display_name"] = proposer_display_name.strip()[:160]
        sql_kind = _KIND_TO_SQL[proposal_kind]
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    INSERT INTO public.supply_governance_proposals (
                        proposal_id, tenant_id, proposal_kind, target_resource_id,
                        proposal_payload_json, premise_state_sha256,
                        requires_safety_approver, proposer_entra_oid, proposer_roles,
                        proposer_token_uti_sha256, proposer_auth_age_seconds,
                        proposal_status, expires_at_utc, created_at_utc
                    )
                    VALUES (%s, %s, %s, %s, %s::jsonb, %s, TRUE, %s, %s, %s, %s, 'PENDING_COUNTERSIGN', %s, %s)
                    """,
                    (
                        pid,
                        tenant_id,
                        sql_kind,
                        target_ref.strip()[:256],
                        json.dumps(parsed, sort_keys=True),
                        premise_state_sha256.strip().lower(),
                        proposer_oid,
                        list(proposer_roles),
                        proposer_uti_sha256.strip().lower(),
                        int(proposer_auth_age_seconds),
                        exp_utc,
                        now_utc,
                    ),
                )
        return SupplyGovernanceProposalRecord(
            proposal_id=pid,
            tenant_id=tenant_id,
            proposal_kind=proposal_kind,
            target_ref=target_ref.strip()[:256],
            premise_state_sha256=premise_state_sha256.strip().lower(),
            payload_json=json.dumps(parsed, sort_keys=True),
            justification=justification.strip()[:600],
            status=SupplyProposalStatus.PENDING_PEER,
            proposer_oid=proposer_oid,
            proposer_display_name=proposer_display_name.strip()[:160],
            proposer_roles=proposer_roles,
            proposer_uti_sha256=proposer_uti_sha256.strip().lower(),
            proposer_auth_age_seconds=int(proposer_auth_age_seconds),
            countersigner_oid=None,
            countersigner_display_name=None,
            countersigner_roles=(),
            countersigner_uti_sha256=None,
            countersigner_auth_age_seconds=None,
            countersign_note=None,
            worm_event_id=None,
            expires_at_utc=exp_utc,
            created_at_utc=now_utc,
            resolved_at_utc=None,
        )

    async def get_proposal_ro_async(
        self,
        *,
        tenant_id: UUID,
        proposal_id: UUID,
    ) -> SupplyGovernanceProposalRecord | None:
        async with tenant_scoped_tx(self._pool, tenant_id, read_only=True) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT proposal_id, proposal_kind, target_resource_id,
                           proposal_payload_json, premise_state_sha256,
                           proposer_entra_oid, proposer_roles, proposer_token_uti_sha256,
                           proposer_auth_age_seconds, countersigner_entra_oid,
                           countersigner_roles, countersigner_token_uti_sha256,
                           countersigner_auth_age_seconds, proposal_status,
                           rejection_reason, worm_event_id, expires_at_utc,
                           ratified_at_utc, created_at_utc
                      FROM public.supply_governance_proposals
                     WHERE tenant_id = %s AND proposal_id = %s
                    """,
                    (tenant_id, proposal_id),
                )
                r = await cur.fetchone()
        return None if r is None else self._row_to_record(tenant_id, r)

    async def list_proposals_ro_async(
        self,
        *,
        tenant_id: UUID,
        status_filter: SupplyProposalStatus | None = None,
        limit: int = 50,
    ) -> tuple[SupplyGovernanceProposalRecord, ...]:
        eff_limit = max(1, min(200, int(limit)))
        async with tenant_scoped_tx(self._pool, tenant_id, read_only=True) as conn:
            async with conn.cursor() as cur:
                if status_filter is not None:
                    await cur.execute(
                        """
                        SELECT proposal_id, proposal_kind, target_resource_id,
                               proposal_payload_json, premise_state_sha256,
                               proposer_entra_oid, proposer_roles, proposer_token_uti_sha256,
                               proposer_auth_age_seconds, countersigner_entra_oid,
                               countersigner_roles, countersigner_token_uti_sha256,
                               countersigner_auth_age_seconds, proposal_status,
                               rejection_reason, worm_event_id, expires_at_utc,
                               ratified_at_utc, created_at_utc
                          FROM public.supply_governance_proposals
                         WHERE tenant_id = %s AND proposal_status = %s
                         ORDER BY created_at_utc DESC
                         LIMIT %s
                        """,
                        (tenant_id, _STATUS_TO_SQL[status_filter], eff_limit),
                    )
                else:
                    await cur.execute(
                        """
                        SELECT proposal_id, proposal_kind, target_resource_id,
                               proposal_payload_json, premise_state_sha256,
                               proposer_entra_oid, proposer_roles, proposer_token_uti_sha256,
                               proposer_auth_age_seconds, countersigner_entra_oid,
                               countersigner_roles, countersigner_token_uti_sha256,
                               countersigner_auth_age_seconds, proposal_status,
                               rejection_reason, worm_event_id, expires_at_utc,
                               ratified_at_utc, created_at_utc
                          FROM public.supply_governance_proposals
                         WHERE tenant_id = %s
                         ORDER BY created_at_utc DESC
                         LIMIT %s
                        """,
                        (tenant_id, eff_limit),
                    )
                rows = await cur.fetchall()
        return tuple(self._row_to_record(tenant_id, r) for r in rows)

    async def countersign_proposal_async(
        self,
        *,
        tenant_id: UUID,
        proposal_id: UUID,
        expected_premise_state_sha256: str,
        countersigner_oid: UUID,
        countersigner_display_name: str,
        countersigner_roles: tuple[str, ...],
        countersigner_uti_sha256: str,
        countersigner_auth_age_seconds: int,
        countersign_note: str = "",
        worm_event_id: UUID | None = None,
    ) -> SupplyGovernanceProposalRecord:
        now_utc = datetime.now(timezone.utc)
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    UPDATE public.supply_governance_proposals
                       SET countersigner_entra_oid = %s,
                           countersigner_roles = %s,
                           countersigner_token_uti_sha256 = %s,
                           countersigner_auth_age_seconds = %s,
                           proposal_status = 'RATIFIED',
                           worm_event_id = %s,
                           ratified_at_utc = %s,
                           proposal_payload_json = proposal_payload_json || %s::jsonb
                     WHERE tenant_id = %s
                       AND proposal_id = %s
                       AND proposal_status = 'PENDING_COUNTERSIGN'
                       AND premise_state_sha256 = %s
                       AND expires_at_utc > NOW()
                    RETURNING proposal_id, proposal_kind, target_resource_id,
                              proposal_payload_json, premise_state_sha256,
                              proposer_entra_oid, proposer_roles, proposer_token_uti_sha256,
                              proposer_auth_age_seconds, countersigner_entra_oid,
                              countersigner_roles, countersigner_token_uti_sha256,
                              countersigner_auth_age_seconds, proposal_status,
                              rejection_reason, worm_event_id, expires_at_utc,
                              ratified_at_utc, created_at_utc
                    """,
                    (
                        countersigner_oid,
                        list(countersigner_roles),
                        countersigner_uti_sha256.strip().lower(),
                        int(countersigner_auth_age_seconds),
                        worm_event_id,
                        now_utc,
                        json.dumps(
                            {
                                "_countersigner_display_name": countersigner_display_name.strip()[:160],
                                "_countersign_note": countersign_note.strip()[:400],
                            }
                        ),
                        tenant_id,
                        proposal_id,
                        expected_premise_state_sha256.strip().lower(),
                    ),
                )
                r = await cur.fetchone()
        if r is None:
            raise LookupError("PROPOSAL_PREMISE_DRIFT_OR_NOT_PENDING_409")
        return self._row_to_record(tenant_id, r)

    async def countersign_proposal_atomic_async(
        self,
        *,
        tenant_id: UUID,
        proposal_id: UUID,
        expected_premise_state_sha256: str,
        countersigner_oid: UUID,
        countersigner_display_name: str,
        countersigner_roles: tuple[str, ...],
        countersigner_uti_sha256: str,
        countersigner_auth_age_seconds: int,
        countersign_note: str = "",
        worm_pin_input: WormGovernancePinInput | None = None,
        existing_worm_event_id: UUID | None = None,
        vertical_pack_binding: AtomicVerticalPackBindingSpec | None = None,
        safety_recall: AtomicSafetyRecallSpec | None = None,
    ) -> AtomicCountersignOutcome:
        now_utc = datetime.now(timezone.utc)
        norm_premise = expected_premise_state_sha256.strip().lower()
        norm_uti = countersigner_uti_sha256.strip().lower()
        cs_roles_list = list(countersigner_roles)
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT proposal_id, proposal_kind, target_resource_id,
                           proposal_payload_json, premise_state_sha256,
                           proposer_entra_oid, proposer_roles, proposer_token_uti_sha256,
                           proposer_auth_age_seconds, countersigner_entra_oid,
                           countersigner_roles, countersigner_token_uti_sha256,
                           countersigner_auth_age_seconds, proposal_status,
                           rejection_reason, worm_event_id, expires_at_utc,
                           ratified_at_utc, created_at_utc
                      FROM public.supply_governance_proposals
                     WHERE tenant_id = %s AND proposal_id = %s
                     FOR UPDATE
                    """,
                    (tenant_id, proposal_id),
                )
                locked_row = await cur.fetchone()
                if locked_row is None:
                    raise KeyError(f"SUPPLY_PROPOSAL_NOT_FOUND:{proposal_id}")
                existing = self._row_to_record(tenant_id, locked_row)
                if existing.status is not SupplyProposalStatus.PENDING_PEER:
                    raise LookupError(f"SUPPLY_PROPOSAL_NOT_PENDING:{existing.status.value}")
                if now_utc > existing.expires_at_utc:
                    raise LookupError("SUPPLY_PROPOSAL_EXPIRED")
                if existing.proposer_oid == countersigner_oid:
                    raise PermissionError("SELF_COUNTERSIGN_FORBIDDEN_REQUIRES_DISTINCT_ENTRA_OID")
                if existing.proposer_uti_sha256 == norm_uti:
                    raise PermissionError("DISTINCT_TOKEN_UTI_REQUIRED_FOR_2TOUCH_SOD")
                if "SAFETY_APPROVER" not in (set(existing.proposer_roles) | set(countersigner_roles)):
                    raise PermissionError("AT_LEAST_ONE_SAFETY_APPROVER_REQUIRED")
                if existing.premise_state_sha256 != norm_premise:
                    raise LookupError("PROPOSAL_PREMISE_DRIFT_409")

                eff_worm_id = existing_worm_event_id
                eff_wal_lsn = "0/0"
                if worm_pin_input is not None:
                    if self._worm_notary is None:
                        raise RuntimeError("WORM_NOTARY_REQUIRED_FOR_ATOMIC_COUNTERSIGN")
                    receipt = await self._worm_notary.append_signed_governance_pin_in_cur(
                        cur, worm_pin_input
                    )
                    eff_worm_id = UUID(str(receipt.event_id))
                    eff_wal_lsn = f"0/{int(receipt.seq_id):X}"

                if vertical_pack_binding is not None:
                    if eff_worm_id is None:
                        raise RuntimeError("VERTICAL_PACK_BINDING_REQUIRES_WORM_EVENT_ID")
                    clean_slug = vertical_pack_binding.vertical_slug.strip()
                    clean_ver = vertical_pack_binding.pack_semver.strip()
                    band_b_payload = {
                        "vertical_slug": clean_slug,
                        "pack_semver": clean_ver,
                        "pack_jcs_sha256": vertical_pack_binding.pack_jcs_sha256.strip(),
                        "ratification_worm_event_id": str(eff_worm_id),
                        "binding_status": "ACTIVE",
                    }
                    band_b_sha = hashlib.sha256(canonicalize_jcs_bytes(band_b_payload)).hexdigest()
                    actor_oid = resolve_band_b_policy_actor_oid(
                        policy_domain="VERTICAL_PACK_RUNTIME_BINDINGS",
                        actor_oid=countersigner_oid,
                    )
                    await cur.execute(
                        """
                        UPDATE public.tenant_vertical_pack_bindings
                           SET binding_status = 'SUPERSEDED',
                               superseded_at_utc = NOW()
                         WHERE tenant_id = %s
                           AND vertical_slug = %s
                           AND binding_status = 'ACTIVE'
                        """,
                        (tenant_id, clean_slug),
                    )
                    await cur.execute(
                        """
                        INSERT INTO public.tenant_vertical_pack_bindings (
                            tenant_id, vertical_slug, pack_semver, binding_status,
                            proposer_entra_oid, countersigner_entra_oid,
                            proposer_auth_age_seconds, countersigner_auth_age_seconds,
                            ratification_worm_event_id, ratified_at_utc, superseded_at_utc
                        ) VALUES (
                            %s, %s, %s, 'ACTIVE',
                            %s, %s,
                            %s, %s,
                            %s, NOW(), NULL
                        )
                        ON CONFLICT (tenant_id, vertical_slug, pack_semver) DO UPDATE SET
                            binding_status = 'ACTIVE',
                            proposer_entra_oid = EXCLUDED.proposer_entra_oid,
                            countersigner_entra_oid = EXCLUDED.countersigner_entra_oid,
                            proposer_auth_age_seconds = EXCLUDED.proposer_auth_age_seconds,
                            countersigner_auth_age_seconds = EXCLUDED.countersigner_auth_age_seconds,
                            ratification_worm_event_id = EXCLUDED.ratification_worm_event_id,
                            ratified_at_utc = NOW(),
                            superseded_at_utc = NULL
                        """,
                        (
                            tenant_id,
                            clean_slug,
                            clean_ver,
                            existing.proposer_oid,
                            countersigner_oid,
                            int(existing.proposer_auth_age_seconds),
                            int(countersigner_auth_age_seconds),
                            eff_worm_id,
                        ),
                    )
                    await cur.execute(
                        """
                        INSERT INTO public.supply_tenant_band_b_policies (
                            policy_id, tenant_id, policy_domain, market_profile_scope,
                            policy_revision, policy_payload_json, policy_sha256,
                            updated_by_oid, updated_by_display, updated_at_utc
                        ) VALUES (
                            %s, %s, 'VERTICAL_PACK_RUNTIME_BINDINGS', %s,
                            1, %s::jsonb, %s,
                            %s, %s, NOW()
                        )
                        ON CONFLICT (tenant_id, policy_domain, market_profile_scope) DO UPDATE SET
                            policy_revision = public.supply_tenant_band_b_policies.policy_revision + 1,
                            policy_payload_json = EXCLUDED.policy_payload_json,
                            policy_sha256 = EXCLUDED.policy_sha256,
                            updated_by_oid = EXCLUDED.updated_by_oid,
                            updated_by_display = EXCLUDED.updated_by_display,
                            updated_at_utc = NOW()
                        """,
                        (
                            uuid4(),
                            tenant_id,
                            clean_slug,
                            json.dumps(band_b_payload),
                            band_b_sha,
                            actor_oid,
                            vertical_pack_binding.actor_display_name.strip() or "SafetyApprover",
                        ),
                    )

                if safety_recall is not None:
                    fam_u = safety_recall.family_code.strip().upper()
                    bad_ep = safety_recall.bad_epoch_id.strip() or None
                    recall_payload = {"family_code": fam_u, "bad_epoch_id": bad_ep}
                    recall_sha = hashlib.sha256(canonicalize_jcs_bytes(recall_payload)).hexdigest()
                    recall_actor_oid = resolve_band_b_policy_actor_oid(
                        policy_domain="SAFETY_RECALL_LEDGER",
                        actor_oid=countersigner_oid,
                    )
                    if bad_ep:
                        # Named by UUID or by epoch code; a recall that names an epoch must
                        # revoke it, so an unmatched reference fails the ratification.
                        try:
                            epoch_column, epoch_param = "epoch_id", UUID(bad_ep)
                        except ValueError:
                            epoch_column, epoch_param = "epoch_code", bad_ep
                        await cur.execute(
                            f"""
                            UPDATE public.supply_cartridge_epochs
                               SET revocation_mode = 'EMERGENCY_SAFETY_REVOKED'
                             WHERE tenant_id = %s AND {epoch_column} = %s
                            """,
                            (tenant_id, epoch_param),
                        )
                        if (getattr(cur, "rowcount", 1) or 0) < 1:
                            raise LookupError(f"SAFETY_RECALL_BAD_EPOCH_NOT_FOUND:{bad_ep}")
                    await cur.execute(
                        """
                        INSERT INTO public.supply_tenant_band_b_policies (
                            policy_id, tenant_id, policy_domain, market_profile_scope,
                            policy_revision, policy_payload_json, policy_sha256,
                            updated_by_oid, updated_by_display, updated_at_utc
                        ) VALUES (%s, %s, 'SAFETY_RECALL_LEDGER', %s, 1, %s::jsonb, %s, %s, 'SAFETY_RECALL', NOW())
                        ON CONFLICT (tenant_id, policy_domain, market_profile_scope) DO UPDATE SET
                            policy_revision = public.supply_tenant_band_b_policies.policy_revision + 1,
                            policy_payload_json = EXCLUDED.policy_payload_json,
                            policy_sha256 = EXCLUDED.policy_sha256,
                            updated_by_oid = EXCLUDED.updated_by_oid,
                            updated_by_display = EXCLUDED.updated_by_display,
                            updated_at_utc = NOW()
                        """,
                        (
                            uuid4(),
                            tenant_id,
                            fam_u,
                            json.dumps(recall_payload, default=str),
                            recall_sha,
                            recall_actor_oid,
                        ),
                    )

                await cur.execute(
                    """
                    UPDATE public.supply_governance_proposals
                       SET countersigner_entra_oid = %s,
                           countersigner_roles = %s,
                           countersigner_token_uti_sha256 = %s,
                           countersigner_auth_age_seconds = %s,
                           proposal_status = 'RATIFIED',
                           worm_event_id = %s,
                           ratified_at_utc = %s,
                           proposal_payload_json = proposal_payload_json || %s::jsonb
                     WHERE tenant_id = %s
                       AND proposal_id = %s
                       AND proposal_status = 'PENDING_COUNTERSIGN'
                       AND premise_state_sha256 = %s
                    RETURNING proposal_id, proposal_kind, target_resource_id,
                              proposal_payload_json, premise_state_sha256,
                              proposer_entra_oid, proposer_roles, proposer_token_uti_sha256,
                              proposer_auth_age_seconds, countersigner_entra_oid,
                              countersigner_roles, countersigner_token_uti_sha256,
                              countersigner_auth_age_seconds, proposal_status,
                              rejection_reason, worm_event_id, expires_at_utc,
                              ratified_at_utc, created_at_utc
                    """,
                    (
                        countersigner_oid,
                        cs_roles_list,
                        norm_uti,
                        int(countersigner_auth_age_seconds),
                        eff_worm_id,
                        now_utc,
                        json.dumps(
                            {
                                "_countersigner_display_name": countersigner_display_name.strip()[:160],
                                "_countersign_note": countersign_note.strip()[:400],
                            }
                        ),
                        tenant_id,
                        proposal_id,
                        norm_premise,
                    ),
                )
                r_upd = await cur.fetchone()
                if r_upd is None:
                    raise LookupError("PROPOSAL_PREMISE_DRIFT_OR_NOT_PENDING_409")
                if eff_wal_lsn == "0/0":
                    await cur.execute("SELECT pg_current_wal_lsn()::text")
                    lsn_row = await cur.fetchone()
                    if lsn_row and lsn_row[0]:
                        eff_wal_lsn = str(lsn_row[0])
        return AtomicCountersignOutcome(
            ratified_proposal=self._row_to_record(tenant_id, r_upd),
            worm_event_id=eff_worm_id,
            committed_wal_lsn=eff_wal_lsn,
        )

    async def reject_proposal_async(
        self,
        *,
        tenant_id: UUID,
        proposal_id: UUID,
        rejector_oid: UUID,
        reject_reason: str,
    ) -> SupplyGovernanceProposalRecord:
        now_utc = datetime.now(timezone.utc)
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    UPDATE public.supply_governance_proposals
                       SET proposal_status = 'REJECTED',
                           rejection_reason = %s,
                           ratified_at_utc = %s
                     WHERE tenant_id = %s AND proposal_id = %s AND proposal_status = 'PENDING_COUNTERSIGN'
                    RETURNING proposal_id, proposal_kind, target_resource_id,
                              proposal_payload_json, premise_state_sha256,
                              proposer_entra_oid, proposer_roles, proposer_token_uti_sha256,
                              proposer_auth_age_seconds, countersigner_entra_oid,
                              countersigner_roles, countersigner_token_uti_sha256,
                              countersigner_auth_age_seconds, proposal_status,
                              rejection_reason, worm_event_id, expires_at_utc,
                              ratified_at_utc, created_at_utc
                    """,
                    (reject_reason.strip()[:500], now_utc, tenant_id, proposal_id),
                )
                r = await cur.fetchone()
        if r is None:
            raise KeyError(f"SUPPLY_PROPOSAL_NOT_FOUND_OR_RESOLVED:{proposal_id}")
        _ = rejector_oid
        return self._row_to_record(tenant_id, r)


class PgSupplyEpochSafetyDeltaAdapter(SupplyEpochSafetyDeltaPort):
    """Fail-closed PG16 implementation checking whether a Supply epoch jump alters safety/statutory rules."""

    def __init__(self, pool: Any) -> None:
        self._pool = pool

    async def compute_epoch_safety_delta_ro_async(
        self,
        *,
        tenant_id: UUID,
        from_epoch_sha256: str,
        to_epoch_sha256: str | None = None,
        family_codes: tuple[str, ...] = (),
    ) -> SupplyEpochSafetyDeltaReport:
        now_utc = datetime.now(timezone.utc)
        from_sha = from_epoch_sha256.strip().lower()
        target_sha = (to_epoch_sha256 or from_epoch_sha256).strip().lower()
        fam_filter = frozenset(str(f).strip().upper() for f in family_codes if str(f).strip())

        async with tenant_scoped_tx(self._pool, tenant_id, read_only=True) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT COALESCE(safety_revocation_seq, 0), COALESCE(is_braked, FALSE)
                      FROM public.supply_compilation_brake_state
                     WHERE tenant_id = %s
                    """,
                    (tenant_id,),
                )
                br = await cur.fetchone()
                rev_seq = int(br[0] or 0) if br else 0
                is_braked = bool(br[1]) if br else False

                if to_epoch_sha256 is None or not target_sha:
                    await cur.execute(
                        """
                        SELECT trim(merkle_root_sha256)
                          FROM public.supply_cartridge_epochs
                         WHERE tenant_id = %s AND active_flag = TRUE
                         ORDER BY epoch_seq DESC NULLS LAST
                         LIMIT 1
                        """,
                        (tenant_id,),
                    )
                    act_row = await cur.fetchone()
                    if act_row and act_row[0]:
                        target_sha = str(act_row[0]).strip().lower()

                await cur.execute(
                    """
                    SELECT trim(merkle_root_sha256), source_build_id, sealed_at_utc, revocation_mode
                      FROM public.supply_cartridge_epochs
                     WHERE tenant_id = %s
                       AND lower(trim(merkle_root_sha256)) IN (%s, %s)
                    """,
                    (tenant_id, from_sha, target_sha),
                )
                epoch_rows = await cur.fetchall()
                epoch_meta: dict[str, tuple[UUID | None, Any, str]] = {}
                for er in epoch_rows:
                    sha_k = str(er[0] or "").strip().lower()
                    epoch_meta[sha_k] = (
                        UUID(str(er[1])) if er[1] is not None else None,
                        er[2],
                        str(er[3] or "NONE"),
                    )

                await cur.execute(
                    """
                    SELECT market_profile_scope, policy_payload_json
                      FROM public.supply_tenant_band_b_policies
                     WHERE tenant_id = %s AND policy_domain = 'SAFETY_RECALL_LEDGER'
                    """,
                    (tenant_id,),
                )
                recall_rows = await cur.fetchall()

                await cur.execute(
                    """
                    SELECT covered_families
                      FROM public.supply_statutory_cert_artifacts
                     WHERE tenant_id = %s
                       AND (
                           lifecycle_status <> 'ACTIVE'
                           OR (valid_until_date IS NOT NULL AND valid_until_date < CURRENT_DATE)
                       )
                    """,
                    (tenant_id,),
                )
                cert_rows = await cur.fetchall()

                await cur.execute(
                    """
                    SELECT DISTINCT legacy_family_prefix, lifecycle_state
                      FROM public.supply_legacy_replacement_mappings
                     WHERE tenant_id = %s
                       AND is_active = TRUE
                       AND mapping_granularity = 'LEGACY_FAMILY_PREFIX'
                    """,
                    (tenant_id,),
                )
                legacy_rows = await cur.fetchall()

                from_build_id = epoch_meta.get(from_sha, (None, None, "NONE"))[0]
                to_build_id = epoch_meta.get(target_sha, (None, None, "NONE"))[0]
                from_sealed_at = epoch_meta.get(from_sha, (None, None, "NONE"))[1]
                from_rev_mode = epoch_meta.get(from_sha, (None, None, "NONE"))[2]

                retired_slot_rows: Sequence[Any] = ()
                changed_slot_rows: Sequence[Any] = ()
                overlay_safety_rows: Sequence[Any] = ()

                if to_build_id is not None:
                    await cur.execute(
                        """
                        SELECT DISTINCT family_code
                          FROM public.supply_build_family_slots
                         WHERE tenant_id = %s
                           AND build_id = %s
                           AND disposition = 'RETIRED_IN_BUILD'
                        """,
                        (tenant_id, to_build_id),
                    )
                    retired_slot_rows = await cur.fetchall()

                if from_build_id is not None and to_build_id is not None and from_build_id != to_build_id:
                    await cur.execute(
                        """
                        SELECT DISTINCT t.family_code
                          FROM public.supply_build_family_slots t
                          LEFT JOIN public.supply_build_family_slots f
                            ON f.tenant_id = t.tenant_id
                           AND f.build_id = %s
                           AND f.family_code = t.family_code
                           AND f.variant_partition_key = t.variant_partition_key
                         WHERE t.tenant_id = %s
                           AND t.build_id = %s
                           AND (f.slot_hash_sha256 IS NULL OR f.slot_hash_sha256 <> t.slot_hash_sha256)
                        """,
                        (from_build_id, tenant_id, to_build_id),
                    )
                    changed_slot_rows = await cur.fetchall()

                if from_sha != target_sha:
                    if from_sealed_at is not None:
                        await cur.execute(
                            """
                            SELECT DISTINCT family_code, overlay_domain
                              FROM public.supply_steward_curation_overlays
                             WHERE tenant_id = %s
                               AND lifecycle_state = 'ACTIVE'
                               AND is_safety_widening_or_bound = TRUE
                               AND created_at_utc > %s
                            """,
                            (tenant_id, from_sealed_at),
                        )
                    else:
                        await cur.execute(
                            """
                            SELECT DISTINCT family_code, overlay_domain
                              FROM public.supply_steward_curation_overlays
                             WHERE tenant_id = %s
                               AND lifecycle_state = 'ACTIVE'
                               AND is_safety_widening_or_bound = TRUE
                            """,
                            (tenant_id,),
                        )
                    overlay_safety_rows = await cur.fetchall()

        recalled_set: set[str] = set()
        for scope_raw, payload_raw in recall_rows:
            payload_obj = (
                payload_raw
                if isinstance(payload_raw, Mapping)
                else (json.loads(str(payload_raw)) if isinstance(payload_raw, str) and payload_raw.strip().startswith("{") else {})
            )
            if isinstance(payload_obj, Mapping):
                fc_single = str(payload_obj.get("family_code") or "").strip().upper()
                if fc_single:
                    recalled_set.add(fc_single)
                for key_arr in ("recalled_families", "family_codes"):
                    arr_val = payload_obj.get(key_arr)
                    if isinstance(arr_val, Sequence) and not isinstance(arr_val, (str, bytes)):
                        for item in arr_val:
                            s_item = str(item).strip().upper()
                            if s_item:
                                recalled_set.add(s_item)
            scope_s = str(scope_raw or "").strip().upper()
            if scope_s and scope_s not in ("ALL_MARKETS", "DOMESTIC_DEFAULT", "EXPORT_GLOBAL"):
                recalled_set.add(scope_s)

        # `EMERGENCY_SAFETY_REVOKED` is the value every writer uses; the older literal is kept
        # in case stored rows still carry it.
        if from_rev_mode in ("EMERGENCY_SAFETY_REVOKED", "SAFETY_RECALLED_HARD_STOP") and fam_filter:
            recalled_set.update(fam_filter)

        revoked_cert_set: set[str] = set()
        for cr in cert_rows:
            for cf in (cr[0] or ()):
                cf_u = str(cf).strip().upper()
                if cf_u:
                    revoked_cert_set.add(cf_u)

        discontinued_set: set[str] = set()
        safety_banned_legacy: set[str] = set()
        for lr in legacy_rows:
            lf_u = str(lr[0] or "").strip().upper()
            if lf_u:
                discontinued_set.add(lf_u)
                if str(lr[1] or "") == "SAFETY_BANNED_MANDATORY_UPGRADE":
                    safety_banned_legacy.add(lf_u)
                    recalled_set.add(lf_u)
        for rr in retired_slot_rows:
            rf_u = str(rr[0] or "").strip().upper()
            if rf_u:
                discontinued_set.add(rf_u)

        if fam_filter:
            recalled_set &= fam_filter
            revoked_cert_set &= fam_filter
            discontinued_set &= fam_filter

        if from_sha == target_sha and not is_braked and not recalled_set and not revoked_cert_set and not discontinued_set:
            return SupplyEpochSafetyDeltaReport(
                tenant_id=tenant_id,
                from_epoch_sha256=from_epoch_sha256,
                to_epoch_sha256=target_sha,
                recalled_families=frozenset(),
                revoked_cert_families=frozenset(),
                discontinued_families=frozenset(),
                safety_revocation_seq=rev_seq,
                affected_family_deltas=(),
                computed_at_utc=now_utc,
            )

        delta_items: list[FamilySafetyDeltaItem] = []
        seen_delta_keys: set[tuple[str, str]] = set()

        def _push_delta(fam: str, kind: str, sev: str, summary: str) -> None:
            if fam_filter and fam not in fam_filter:
                return
            if (fam, kind) in seen_delta_keys:
                return
            seen_delta_keys.add((fam, kind))
            delta_items.append(
                FamilySafetyDeltaItem(
                    family_code=fam,
                    change_kind=kind,
                    severity=sev,
                    summary_text=summary,
                )
            )

        if is_braked:
            target_brake_fams = sorted(fam_filter) if fam_filter else sorted(recalled_set or {"ALL_FAMILIES"})
            for bf in target_brake_fams:
                _push_delta(
                    bf,
                    "SUPPLY_BRAKE_ENGAGED",
                    "RED",
                    "Supply compilation brake engaged; fail-closed safety review required.",
                )
            if fam_filter:
                recalled_set.update(fam_filter)

        for rf in sorted(recalled_set):
            _push_delta(
                rf,
                "SAFETY_RECALL_ACTIVE",
                "RED",
                f"Family {rf} has an active safety recall or mandatory safety-banned upgrade.",
            )
        for cf in sorted(revoked_cert_set):
            _push_delta(
                cf,
                "STATUTORY_CERT_REVOKED_OR_EXPIRED",
                "RED",
                f"Family {cf} references an expired or non-active statutory certificate.",
            )
        for df in sorted(discontinued_set):
            sev = "RED" if df in safety_banned_legacy else "AMBER"
            _push_delta(
                df,
                "FAMILY_DISCONTINUED_OR_RETIRED",
                sev,
                f"Family {df} is retired or mapped to a replacement series across epochs.",
            )
        for ovr in overlay_safety_rows:
            of_u = str(ovr[0] or "").strip().upper()
            dom_s = str(ovr[1] or "SAFETY_OVERLAY")
            if of_u:
                _push_delta(
                    of_u,
                    "SAFETY_OVERLAY_MUTATION",
                    "AMBER",
                    f"Active safety-bound steward overlay ({dom_s}) modified family {of_u}.",
                )
        for csr in changed_slot_rows:
            cs_u = str(csr[0] or "").strip().upper()
            if cs_u:
                _push_delta(
                    cs_u,
                    "EPOCH_SLOT_HASH_DELTA",
                    "AMBER",
                    f"Compiled slot digest changed for family {cs_u} between epochs.",
                )
        if from_sha != target_sha and fam_filter and not delta_items:
            for fc in sorted(fam_filter):
                _push_delta(
                    fc,
                    "EPOCH_SAFETY_REVALIDATION",
                    "AMBER",
                    "Epoch transition requires safety revalidation.",
                )

        return SupplyEpochSafetyDeltaReport(
            tenant_id=tenant_id,
            from_epoch_sha256=from_epoch_sha256,
            to_epoch_sha256=target_sha,
            recalled_families=frozenset(recalled_set),
            revoked_cert_families=frozenset(revoked_cert_set),
            discontinued_families=frozenset(discontinued_set),
            safety_revocation_seq=rev_seq,
            affected_family_deltas=tuple(delta_items),
            computed_at_utc=now_utc,
        )


class PgSupplyDiagnosticsFindingBridgeAdapter(SupplyDiagnosticsFindingBridgePort):
    """Bridges Dev Trace X-Ray RC findings into `029` `supply_catalog_feedback_notes` (`DIAGNOSTICS_RC_FINDING`)."""

    def __init__(self, pool: Any) -> None:
        self._pool = pool

    async def submit_diagnostics_rc_finding_async(
        self,
        *,
        tenant_id: UUID,
        w3c_trace_id: str,
        root_cause_category: RootCauseCategory,
        summary_text: str,
        family_code: str | None,
        source_case_uuid: UUID | None,
        actor_oid: UUID,
    ) -> DiagnosticsRcFindingBridgeReceipt:
        note_id = uuid4()
        now_utc = datetime.now(timezone.utc)
        fam = (family_code or "PLATFORM").strip().upper()[:64]
        note_text = f"[{root_cause_category.value} | trace={w3c_trace_id[:16]}] {summary_text.strip()[:800]}"
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT trim(merkle_root_sha256)
                      FROM public.supply_cartridge_epochs
                     WHERE tenant_id = %s AND active_flag = TRUE
                     ORDER BY epoch_seq DESC NULLS LAST
                     LIMIT 1
                    """,
                    (tenant_id,),
                )
                ep_row = await cur.fetchone()
                raw_ep = str(ep_row[0]).strip().lower() if (ep_row and ep_row[0]) else ""
                active_epoch_sha = raw_ep if re.fullmatch(r"[0-9a-f]{64}", raw_ep) else ("0" * 64)

                await cur.execute(
                    """
                    SELECT display_name_snapshot
                      FROM public.users
                     WHERE tenant_id = %s AND entra_oid = %s
                     LIMIT 1
                    """,
                    (tenant_id, actor_oid),
                )
                u_row = await cur.fetchone()
                submitted_display = (
                    str(u_row[0]).strip()
                    if (u_row and u_row[0] and str(u_row[0]).strip())
                    else "Platform Diagnostics"
                )

                verified_case_uuid: UUID | None = None
                if source_case_uuid is not None:
                    await cur.execute(
                        """
                        SELECT 1
                          FROM public.demand_quote_cases
                         WHERE tenant_id = %s AND quote_case_uuid = %s
                         LIMIT 1
                        """,
                        (tenant_id, source_case_uuid),
                    )
                    if await cur.fetchone() is not None:
                        verified_case_uuid = source_case_uuid

                await cur.execute(
                    """
                    INSERT INTO public.supply_catalog_feedback_notes (
                        feedback_note_id, tenant_id, active_epoch_sha256, family_code,
                        feedback_kind, note_summary, deep_link_state_hash,
                        submitted_by_entra_oid, submitted_by_display, triage_status,
                        source_case_uuid, created_at_utc
                    )
                    VALUES (
                        %s, %s, %s, %s,
                        'DIAGNOSTICS_RC_FINDING', %s, %s,
                        %s, %s, 'OPEN_IN_STEWARD_INBOX',
                        %s, %s
                    )
                    """,
                    (
                        note_id,
                        tenant_id,
                        active_epoch_sha,
                        fam,
                        note_text,
                        f"trace:{w3c_trace_id.strip().lower()}",
                        actor_oid,
                        submitted_display,
                        verified_case_uuid,
                        now_utc,
                    ),
                )
        return DiagnosticsRcFindingBridgeReceipt(
            feedback_note_id=note_id,
            tenant_id=tenant_id,
            w3c_trace_id=w3c_trace_id.strip().lower(),
            root_cause_category=root_cause_category,
            family_code=fam,
            created_at_utc=now_utc,
        )


__all__ = [
    "PgSupplyCompilationBrakeRepository",
    "PgSupplyDiagnosticsFindingBridgeAdapter",
    "PgSupplyEpochSafetyDeltaAdapter",
    "PgSupplyGovernanceProposalRepository",
]

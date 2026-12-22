"""Single-Mode PostgreSQL 16 WORM DEV_55 Safety Exception Overlay Repository (`042`).

Coordinates (`RULE-03`):
- [Row 2: WORM Audit Vault x Col 1: PostgreSQL 16 `FORCE RLS` Append-Only Adapter]
- Is It a Sidecar?: NO (executes active-tip `NOT EXISTS` reads under `tenant_scoped_read_tx`
  and append-only WORM inserts into `public.demand_uat_safety_exception_overlays`).
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
import json
from typing import Any, Literal
from uuid import UUID

from src.adapters.driven.db.pg_pool import (
    tenant_scoped_read_tx,
    tenant_scoped_tx,
)
from src.core.ports.driven.demand_projection_dtos import Dev55OverlayProposalRecord
from src.core.ports.driven.demand_uat_and_calibration_ports import (
    DemandDev55OverlayProposalRepositoryPort,
    DemandUatSafetyOverlayRepositoryPort,
)
from src.core.shared_kernel.demand.demand_uat_gate_contracts import (
    Dev55SafetyExceptionOverlayRecord,
    SafetyExceptionAdjudicationStatus,
    SafetyExceptionClass,
)

_SELECT_OVERLAY_COLS = """
    o.overlay_id, o.tenant_id, o.eval_partition, o.case_id,
    o.item_tag_or_slot_key, o.exception_class,
    o.historical_offer_defect_summary, o.expected_safe_system_verdict,
    trim(o.buyer_clause_evidence_sha256), o.buyer_clause_evidence_blob_uri,
    o.adjudication_status, o.supersedes_overlay_id,
    o.proposer_entra_oid, o.proposer_auth_mode,
    trim(o.proposer_token_uti_sha256), o.proposer_auth_age_seconds,
    o.approver_entra_oid, o.approver_auth_mode,
    trim(o.approver_token_uti_sha256), o.approver_auth_age_seconds,
    o.notary_key_id, o.notary_key_role_scope,
    trim(o.notary_ed25519_sig_hex), o.created_at_utc
"""


def _ensure_utc(raw: Any) -> datetime:
    if isinstance(raw, datetime):
        return raw.replace(tzinfo=timezone.utc) if raw.tzinfo is None else raw
    parsed = datetime.fromisoformat(str(raw))
    return parsed.replace(tzinfo=timezone.utc) if parsed.tzinfo is None else parsed


def _row_to_overlay(row: tuple[Any, ...]) -> Dev55SafetyExceptionOverlayRecord:
    return Dev55SafetyExceptionOverlayRecord(
        overlay_id=UUID(str(row[0])),
        tenant_id=UUID(str(row[1])),
        eval_partition=str(row[2]),
        case_id=str(row[3]),
        item_tag_or_slot_key=str(row[4]),
        exception_class=SafetyExceptionClass(str(row[5])),
        historical_offer_defect_summary=str(row[6]),
        expected_safe_system_verdict=str(row[7]),
        buyer_clause_evidence_sha256=str(row[8]).strip().lower(),
        buyer_clause_evidence_blob_uri=str(row[9]) if row[9] is not None else None,
        adjudication_status=SafetyExceptionAdjudicationStatus(str(row[10])),
        supersedes_overlay_id=UUID(str(row[11])) if row[11] is not None else None,
        proposer_entra_oid=UUID(str(row[12])),
        proposer_auth_mode=str(row[13]),
        proposer_token_uti_sha256=str(row[14]).strip().lower(),
        proposer_auth_age_seconds=int(row[15]),
        approver_entra_oid=UUID(str(row[16])),
        approver_auth_mode=str(row[17]),
        approver_token_uti_sha256=str(row[18]).strip().lower(),
        approver_auth_age_seconds=int(row[19]),
        notary_key_id=str(row[20]),
        notary_key_role_scope=str(row[21]),
        notary_ed25519_sig_hex=str(row[22]).strip().lower(),
        created_at_utc=_ensure_utc(row[23]),
    )


class PostgresDemandUatSafetyOverlayRepository(
    DemandUatSafetyOverlayRepositoryPort,
    DemandDev55OverlayProposalRepositoryPort,
):
    """Single-mode PostgreSQL 16 WORM & 2-Touch repository over `042` & `067` DEV_55 safety overlays."""

    def __init__(self, pool: Any) -> None:
        if pool is None:
            raise RuntimeError("PG_POOL_REQUIRED_SINGLE_MODE")
        self._pool = pool

    async def list_active_dev55_overlays_ro_async(
        self,
        *,
        tenant_id: UUID,
    ) -> tuple[Dev55SafetyExceptionOverlayRecord, ...]:
        if tenant_id is None:
            raise PermissionError("TENANT_ID_REQUIRED_FOR_UAT_OVERLAY_READ")

        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    f"""
                    SELECT {_SELECT_OVERLAY_COLS}
                      FROM public.demand_uat_safety_exception_overlays AS o
                     WHERE o.tenant_id = %s
                       AND o.adjudication_status = 'RATIFIED_ACTIVE'
                       AND NOT EXISTS (
                           SELECT 1
                             FROM public.demand_uat_safety_exception_overlays AS s
                            WHERE s.tenant_id = o.tenant_id
                              AND s.supersedes_overlay_id = o.overlay_id
                       )
                     ORDER BY o.case_id ASC, o.item_tag_or_slot_key ASC, o.overlay_id ASC
                    """,
                    (str(tenant_id),),
                )
                rows = await cur.fetchall()
                return tuple(_row_to_overlay(r) for r in rows)

    async def append_ratified_dev55_overlay_worm_async(
        self,
        *,
        overlay: Dev55SafetyExceptionOverlayRecord,
    ) -> Dev55SafetyExceptionOverlayRecord:
        if overlay.tenant_id is None:
            raise PermissionError("TENANT_ID_REQUIRED_FOR_UAT_OVERLAY_WRITE")

        try:
            async with tenant_scoped_tx(self._pool, overlay.tenant_id) as conn:
                async with conn.cursor() as cur:
                    await cur.execute(
                        f"""
                        INSERT INTO public.demand_uat_safety_exception_overlays (
                            overlay_id, tenant_id, eval_partition, case_id,
                            item_tag_or_slot_key, exception_class,
                            historical_offer_defect_summary, expected_safe_system_verdict,
                            buyer_clause_evidence_sha256, buyer_clause_evidence_blob_uri,
                            adjudication_status, supersedes_overlay_id,
                            proposer_entra_oid, proposer_auth_mode,
                            proposer_token_uti_sha256, proposer_auth_age_seconds,
                            approver_entra_oid, approver_auth_mode,
                            approver_token_uti_sha256, approver_auth_age_seconds,
                            notary_key_id, notary_key_role_scope,
                            notary_ed25519_sig_hex, created_at_utc
                        ) VALUES (
                            %s, %s, %s, %s,
                            %s, %s,
                            %s, %s,
                            %s, %s,
                            %s, %s,
                            %s, %s,
                            %s, %s,
                            %s, %s,
                            %s, %s,
                            %s, %s,
                            %s, %s
                        )
                        RETURNING {_SELECT_OVERLAY_COLS.replace('o.', '')}
                        """,
                        (
                            str(overlay.overlay_id),
                            str(overlay.tenant_id),
                            overlay.eval_partition,
                            overlay.case_id,
                            overlay.item_tag_or_slot_key,
                            overlay.exception_class.value,
                            overlay.historical_offer_defect_summary,
                            overlay.expected_safe_system_verdict,
                            overlay.buyer_clause_evidence_sha256,
                            overlay.buyer_clause_evidence_blob_uri,
                            overlay.adjudication_status.value,
                            str(overlay.supersedes_overlay_id)
                            if overlay.supersedes_overlay_id is not None
                            else None,
                            str(overlay.proposer_entra_oid),
                            overlay.proposer_auth_mode,
                            overlay.proposer_token_uti_sha256,
                            int(overlay.proposer_auth_age_seconds),
                            str(overlay.approver_entra_oid),
                            overlay.approver_auth_mode,
                            overlay.approver_token_uti_sha256,
                            int(overlay.approver_auth_age_seconds),
                            overlay.notary_key_id,
                            overlay.notary_key_role_scope,
                            overlay.notary_ed25519_sig_hex,
                            overlay.created_at_utc,
                        ),
                    )
                    row = await cur.fetchone()
                    if row is None:
                        raise RuntimeError("DEV55_SAFETY_OVERLAY_WORM_INSERT_FAILED")
                    return _row_to_overlay(row)
        except Exception as exc:
            sqlstate = getattr(exc, "sqlstate", None) or getattr(exc, "pgcode", None)
            if str(sqlstate or "") == "23505":
                raise ValueError("DUPLICATE_SUPERSEDES_ACTIVE_TIP_CONFLICT") from exc
            raise

    @staticmethod
    def _row_to_proposal(row: tuple[Any, ...]) -> Dev55OverlayProposalRecord:
        raw_payload = row[4]
        payload: dict[str, Any]
        if isinstance(raw_payload, dict):
            payload = dict(raw_payload)
        elif isinstance(raw_payload, str) and raw_payload.strip():
            parsed = json.loads(raw_payload)
            payload = dict(parsed) if isinstance(parsed, dict) else {}
        else:
            payload = {}

        sql_status = str(row[12]).strip().upper()
        wire_status: Literal["PENDING_PEER_ADJUDICATION", "RATIFIED_ACTIVE", "REJECTED"]
        if sql_status == "PENDING_COUNTERSIGN":
            wire_status = "PENDING_PEER_ADJUDICATION"
        elif sql_status == "RATIFIED":
            wire_status = "RATIFIED_ACTIVE"
        else:
            wire_status = "REJECTED"

        sup_raw = payload.get("supersedes_overlay_id")
        tid = UUID(str(row[1]))
        entra_tid_raw = payload.get("proposer_entra_tid")
        roles_raw = payload.get("proposer_effective_roles")
        roles_tuple = (
            tuple(str(r) for r in roles_raw)
            if isinstance(roles_raw, (list, tuple))
            else ()
        )
        note_str = str(payload.get("adjudication_note") or row[13] or "")
        return Dev55OverlayProposalRecord(
            proposal_id=UUID(str(row[0])),
            tenant_id=tid,
            case_id=str(row[3]),
            item_tag_or_slot_key=str(payload.get("item_tag_or_slot_key") or row[2]),
            exception_class=SafetyExceptionClass(
                str(payload.get("exception_class") or SafetyExceptionClass.SILENT_EX_DOWNGRADE_VETO.value)
            ),
            historical_offer_defect_summary=str(
                payload.get("historical_offer_defect_summary") or ""
            ),
            expected_safe_system_verdict=str(
                payload.get("expected_safe_system_verdict") or ""
            ),
            buyer_clause_evidence_sha256=str(
                payload.get("buyer_clause_evidence_sha256") or row[5]
            ).strip().lower(),
            buyer_clause_evidence_blob_uri=(
                str(payload["buyer_clause_evidence_blob_uri"])
                if payload.get("buyer_clause_evidence_blob_uri") is not None
                else None
            ),
            supersedes_overlay_id=UUID(str(sup_raw)) if sup_raw else None,
            status=wire_status,
            proposer_oid=UUID(str(row[6])),
            proposer_entra_tid=UUID(str(entra_tid_raw)) if entra_tid_raw else tid,
            proposer_display_name=str(payload.get("proposer_display_name") or "Peer"),
            proposer_auth_mode=str(payload.get("proposer_auth_mode") or "ENTRA_OIDC_V2"),
            proposer_effective_roles=roles_tuple,
            proposer_token_uti_sha256=str(row[7]).strip().lower(),
            proposer_auth_age_seconds=int(row[8]),
            adjudicator_oid=UUID(str(row[9])) if row[9] is not None else None,
            created_at_utc=_ensure_utc(row[16]),
            resolved_at_utc=_ensure_utc(row[15]) if row[15] is not None else None,
            adjudication_note=note_str,
        )

    async def create_dev55_overlay_proposal_async(
        self,
        *,
        proposal: Dev55OverlayProposalRecord,
    ) -> Dev55OverlayProposalRecord:
        if proposal.tenant_id is None:
            raise PermissionError("TENANT_ID_REQUIRED_FOR_DEV55_OVERLAY_PROPOSAL")
        tid = proposal.tenant_id
        overlay_key = f"{proposal.case_id}:{proposal.item_tag_or_slot_key}"[:128]
        target_case_id = proposal.case_id.strip()[:128]
        premise_sha = hashlib.sha256(
            f"{target_case_id}:{proposal.item_tag_or_slot_key}:{proposal.buyer_clause_evidence_sha256.strip().lower()}:{proposal.supersedes_overlay_id or ''}".encode(
                "utf-8"
            )
        ).hexdigest()
        payload_json = json.dumps(
            {
                "adjudication_note": proposal.adjudication_note,
                "buyer_clause_evidence_blob_uri": proposal.buyer_clause_evidence_blob_uri,
                "buyer_clause_evidence_sha256": proposal.buyer_clause_evidence_sha256.strip().lower(),
                "exception_class": proposal.exception_class.value,
                "expected_safe_system_verdict": proposal.expected_safe_system_verdict,
                "historical_offer_defect_summary": proposal.historical_offer_defect_summary,
                "item_tag_or_slot_key": proposal.item_tag_or_slot_key,
                "proposer_auth_mode": proposal.proposer_auth_mode,
                "proposer_display_name": proposal.proposer_display_name,
                "proposer_effective_roles": list(proposal.proposer_effective_roles),
                "proposer_entra_tid": str(proposal.proposer_entra_tid),
                "supersedes_overlay_id": (
                    str(proposal.supersedes_overlay_id)
                    if proposal.supersedes_overlay_id is not None
                    else None
                ),
            },
            sort_keys=True,
            separators=(",", ":"),
        )
        expires_at = _ensure_utc(proposal.created_at_utc) + timedelta(hours=24)
        async with tenant_scoped_tx(self._pool, tid) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    INSERT INTO public.demand_dev55_overlay_proposals (
                        proposal_id, tenant_id, overlay_key, target_case_id,
                        proposal_payload_json, premise_state_sha256,
                        proposer_entra_oid, proposer_token_uti_sha256,
                        proposer_auth_age_seconds, proposal_status,
                        expires_at_utc, created_at_utc
                    ) VALUES (
                        %s, %s, %s, %s,
                        %s::jsonb, %s,
                        %s, %s,
                        %s, 'PENDING_COUNTERSIGN',
                        %s, %s
                    )
                    RETURNING proposal_id, tenant_id, overlay_key, target_case_id,
                              proposal_payload_json, trim(premise_state_sha256),
                              proposer_entra_oid, trim(proposer_token_uti_sha256),
                              proposer_auth_age_seconds, countersigner_entra_oid,
                              trim(countersigner_token_uti_sha256), countersigner_auth_age_seconds,
                              proposal_status, rejection_reason, expires_at_utc,
                              ratified_at_utc, created_at_utc
                    """,
                    (
                        str(proposal.proposal_id),
                        str(tid),
                        overlay_key,
                        target_case_id,
                        payload_json,
                        premise_sha,
                        str(proposal.proposer_oid),
                        proposal.proposer_token_uti_sha256.strip().lower(),
                        max(0, int(proposal.proposer_auth_age_seconds)),
                        expires_at,
                        _ensure_utc(proposal.created_at_utc),
                    ),
                )
                row = await cur.fetchone()
                if row is None:
                    raise RuntimeError("DEV55_OVERLAY_PROPOSAL_INSERT_FAILED")
                return self._row_to_proposal(row)

    async def get_dev55_overlay_proposal_ro_async(
        self,
        *,
        tenant_id: UUID,
        proposal_id: UUID,
    ) -> Dev55OverlayProposalRecord | None:
        if tenant_id is None:
            raise PermissionError("TENANT_ID_REQUIRED_FOR_DEV55_OVERLAY_PROPOSAL")
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT proposal_id, tenant_id, overlay_key, target_case_id,
                           proposal_payload_json, trim(premise_state_sha256),
                           proposer_entra_oid, trim(proposer_token_uti_sha256),
                           proposer_auth_age_seconds, countersigner_entra_oid,
                           trim(countersigner_token_uti_sha256), countersigner_auth_age_seconds,
                           proposal_status, rejection_reason, expires_at_utc,
                           ratified_at_utc, created_at_utc
                      FROM public.demand_dev55_overlay_proposals
                     WHERE tenant_id = %s
                       AND proposal_id = %s
                     LIMIT 1
                    """,
                    (str(tenant_id), str(proposal_id)),
                )
                row = await cur.fetchone()
                if row is None:
                    return None
                return self._row_to_proposal(row)

    async def list_dev55_overlay_proposals_ro_async(
        self,
        *,
        tenant_id: UUID,
        status_filter: Literal["PENDING_PEER_ADJUDICATION", "RATIFIED_ACTIVE", "REJECTED"] | None = None,
    ) -> tuple[Dev55OverlayProposalRecord, ...]:
        if tenant_id is None:
            raise PermissionError("TENANT_ID_REQUIRED_FOR_DEV55_OVERLAY_PROPOSAL")
        sql_filter: str | None = None
        if status_filter == "PENDING_PEER_ADJUDICATION":
            sql_filter = "PENDING_COUNTERSIGN"
        elif status_filter == "RATIFIED_ACTIVE":
            sql_filter = "RATIFIED"
        elif status_filter == "REJECTED":
            sql_filter = "REJECTED"
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                if sql_filter == "PENDING_COUNTERSIGN":
                    await cur.execute(
                        """
                        SELECT proposal_id, tenant_id, overlay_key, target_case_id,
                               proposal_payload_json, trim(premise_state_sha256),
                               proposer_entra_oid, trim(proposer_token_uti_sha256),
                               proposer_auth_age_seconds, countersigner_entra_oid,
                               trim(countersigner_token_uti_sha256), countersigner_auth_age_seconds,
                               proposal_status, rejection_reason, expires_at_utc,
                               ratified_at_utc, created_at_utc
                          FROM public.demand_dev55_overlay_proposals
                         WHERE tenant_id = %s
                           AND proposal_status = 'PENDING_COUNTERSIGN'
                           AND expires_at_utc > NOW()
                         ORDER BY created_at_utc ASC
                        """,
                        (str(tenant_id),),
                    )
                elif sql_filter is not None:
                    await cur.execute(
                        """
                        SELECT proposal_id, tenant_id, overlay_key, target_case_id,
                               proposal_payload_json, trim(premise_state_sha256),
                               proposer_entra_oid, trim(proposer_token_uti_sha256),
                               proposer_auth_age_seconds, countersigner_entra_oid,
                               trim(countersigner_token_uti_sha256), countersigner_auth_age_seconds,
                               proposal_status, rejection_reason, expires_at_utc,
                               ratified_at_utc, created_at_utc
                          FROM public.demand_dev55_overlay_proposals
                         WHERE tenant_id = %s
                           AND proposal_status = %s
                         ORDER BY created_at_utc ASC
                        """,
                        (str(tenant_id), sql_filter),
                    )
                else:
                    await cur.execute(
                        """
                        SELECT proposal_id, tenant_id, overlay_key, target_case_id,
                               proposal_payload_json, trim(premise_state_sha256),
                               proposer_entra_oid, trim(proposer_token_uti_sha256),
                               proposer_auth_age_seconds, countersigner_entra_oid,
                               trim(countersigner_token_uti_sha256), countersigner_auth_age_seconds,
                               proposal_status, rejection_reason, expires_at_utc,
                               ratified_at_utc, created_at_utc
                          FROM public.demand_dev55_overlay_proposals
                         WHERE tenant_id = %s
                         ORDER BY created_at_utc ASC
                        """,
                        (str(tenant_id),),
                    )
                rows = await cur.fetchall()
                return tuple(self._row_to_proposal(r) for r in rows)

    async def resolve_dev55_overlay_proposal_async(
        self,
        *,
        tenant_id: UUID,
        proposal_id: UUID,
        new_status: Literal["RATIFIED_ACTIVE", "REJECTED"],
        adjudicator_oid: UUID,
        adjudication_note: str = "",
    ) -> Dev55OverlayProposalRecord:
        if tenant_id is None:
            raise PermissionError("TENANT_ID_REQUIRED_FOR_DEV55_OVERLAY_PROPOSAL")
        expired_flag = False
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT proposal_status, proposer_entra_oid, expires_at_utc, proposal_payload_json
                      FROM public.demand_dev55_overlay_proposals
                     WHERE tenant_id = %s
                       AND proposal_id = %s
                     FOR UPDATE
                    """,
                    (str(tenant_id), str(proposal_id)),
                )
                row = await cur.fetchone()
                if row is None:
                    raise LookupError("DEV55_OVERLAY_PROPOSAL_NOT_FOUND")
                cur_status = str(row[0]).strip().upper()
                if cur_status != "PENDING_COUNTERSIGN":
                    raise RuntimeError("DEV55_OVERLAY_PROPOSAL_ALREADY_RESOLVED")
                proposer_oid = UUID(str(row[1]))
                if proposer_oid == adjudicator_oid:
                    raise PermissionError("SELF_ADJUDICATION_FORBIDDEN_DISTINCT_HUMAN_REQUIRED")
                expires_at = _ensure_utc(row[2])
                if expires_at <= datetime.now(timezone.utc):
                    await cur.execute(
                        """
                        UPDATE public.demand_dev55_overlay_proposals
                           SET proposal_status = 'EXPIRED',
                               ratified_at_utc = NOW()
                         WHERE tenant_id = %s
                           AND proposal_id = %s
                        """,
                        (str(tenant_id), str(proposal_id)),
                    )
                    expired_flag = True
                else:
                    raw_payload = row[3]
                    payload = (
                        dict(raw_payload)
                        if isinstance(raw_payload, dict)
                        else (json.loads(raw_payload) if isinstance(raw_payload, str) and raw_payload.strip() else {})
                    )
                    payload["adjudication_note"] = adjudication_note
                    sql_target = "RATIFIED" if new_status == "RATIFIED_ACTIVE" else "REJECTED"
                    rej_reason = adjudication_note[:500] if sql_target == "REJECTED" and adjudication_note else None
                    await cur.execute(
                        """
                        UPDATE public.demand_dev55_overlay_proposals
                           SET proposal_status = %s,
                               countersigner_entra_oid = %s,
                               rejection_reason = %s,
                               proposal_payload_json = %s::jsonb,
                               ratified_at_utc = NOW()
                         WHERE tenant_id = %s
                           AND proposal_id = %s
                        RETURNING proposal_id, tenant_id, overlay_key, target_case_id,
                                  proposal_payload_json, trim(premise_state_sha256),
                                  proposer_entra_oid, trim(proposer_token_uti_sha256),
                                  proposer_auth_age_seconds, countersigner_entra_oid,
                                  trim(countersigner_token_uti_sha256), countersigner_auth_age_seconds,
                                  proposal_status, rejection_reason, expires_at_utc,
                                  ratified_at_utc, created_at_utc
                        """,
                        (
                            sql_target,
                            str(adjudicator_oid),
                            rej_reason,
                            json.dumps(payload, sort_keys=True, separators=(",", ":")),
                            str(tenant_id),
                            str(proposal_id),
                        ),
                    )
                    updated_row = await cur.fetchone()
                    if updated_row is None:
                        raise RuntimeError("DEV55_OVERLAY_PROPOSAL_UPDATE_FAILED")
                    resolved_rec = self._row_to_proposal(updated_row)
        if expired_flag:
            raise RuntimeError("DEV55_OVERLAY_PROPOSAL_EXPIRED")
        return resolved_rec


__all__ = ["PostgresDemandUatSafetyOverlayRepository"]

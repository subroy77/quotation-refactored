"""Pure PostgreSQL 16 Driven Repository for Precedent Mining, Eval Splits & Airlocked Canary Receipts (`018..021.sql`).

Coordinates (`RULE-03`):
- [Row 1: System of Record + Row 5: System of Compliance x Col 1: Pure PG16 RLS Repository]
- Is It a Sidecar?: NO (`0` sidecars, `0` dual-mode pool branches, `0` in-memory state dicts, `0` Tenant #1 literals).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from decimal import Decimal
import hashlib
import json
import os
from typing import Any
from uuid import UUID, uuid4

from src.adapters.driven.db.pg_pool import (
    require_pg_pool,
    tenant_scoped_read_tx,
    tenant_scoped_tx,
)
from src.core.contexts.catalog_stewardship.epoch_release.precedent_mining_airlock import (
    PrecedentSourceRecord,
)
from src.core.ports.driven.canary_and_miner_ports import (
    AnchorShiftRebaseReport,
    CanaryEvaluationReceipt,
    Dev55CaseDiffItem,
    EmergencyHotfixForkReceipt,
    HoldoutRuntimeBoundaryViolationError,
    PendingAsyncCanaryError,
    PrecedentCanaryRepositoryPort,
)
from src.core.ports.driven.platform_vault_finops_worm_ports import GovernanceWormNotaryPort
from src.core.shared_kernel.catalog_studio_signing_contracts import (
    REQUIRED_STUDIO_NOTARY_KEY_ROLE_SCOPE,
    assert_non_forged_ed25519_sig_hex,
)
from src.core.shared_kernel.primitives import JsonObject
from src.core.shared_kernel.runtime_environment import evaluate_is_cloud_environment

DEV55_VAULT_CONTAINER: str = "eval-dev55-vault"
BLIND_HOLDOUT_VAULT_CONTAINER: str = "eval-blind-holdout-vault"
_REQUIRED_GOVERNANCE_KEY_ROLE_SCOPE: str = REQUIRED_STUDIO_NOTARY_KEY_ROLE_SCOPE
_ALLOWED_CANARY_REQUEST_AUTH_MODES: frozenset[str] = frozenset(
    {
        "ENTRA_OIDC_V2",
        "EPHEMERAL_OIDC_RS256",
        "LOCAL_DEV_RS256_MOCK",
    }
)


def _is_cloud_runtime() -> bool:
    return evaluate_is_cloud_environment(os.environ)


def _now_utc_iso() -> str:
    return datetime.now(UTC).isoformat()


def _canonical_jcs_bytes(obj: Any) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")


def _sha256_json(obj: Any) -> str:
    return hashlib.sha256(_canonical_jcs_bytes(obj)).hexdigest()


class PostgresPrecedentCanaryRepositoryAdapter(PrecedentCanaryRepositoryPort):
    """Pure PostgreSQL 16 implementation of `PrecedentCanaryRepositoryPort` (`018/020/021.sql`)."""

    def __init__(
        self,
        pg_pool: Any,
        *,
        worm_notary: GovernanceWormNotaryPort | None = None,
    ) -> None:
        self._pool = require_pg_pool(pg_pool, owner="PostgresPrecedentCanaryRepositoryAdapter")
        self._worm_notary = worm_notary
        self._last_wal_lsn: str | None = None

    async def _sign_workbench_governance_payload(
        self,
        cur: Any,
        *,
        tenant_id: UUID,
        payload: Mapping[str, Any],
        field_label: str,
    ) -> tuple[str, str, str]:
        """Signs canonical RFC-8785 JCS payload with real active `WORKBENCH_GOVERNANCE` Ed25519 notary (`Q-DS-52`)."""
        if self._worm_notary is None:
            raise PermissionError("WORKBENCH_GOVERNANCE_NOTARY_REQUIRED")
        if str(self._worm_notary.key_role_scope).strip().upper() != _REQUIRED_GOVERNANCE_KEY_ROLE_SCOPE:
            raise PermissionError(
                f"INVALID_NOTARY_KEY_ROLE_SCOPE: expected {_REQUIRED_GOVERNANCE_KEY_ROLE_SCOPE}"
            )

        payload_bytes = _canonical_jcs_bytes(payload)
        payload_sha = hashlib.sha256(payload_bytes).hexdigest()
        notary_key_id, pub_hex, raw_sig_hex = self._worm_notary.sign_jcs_payload_raw(payload_bytes)
        sig_hex = assert_non_forged_ed25519_sig_hex(raw_sig_hex, field_label=field_label)

        await cur.execute(
            """
            INSERT INTO notary_public_keys (
                key_id, tenant_id, algorithm, public_key_hex, is_active, key_role_scope
            )
            VALUES (%s, %s, 'Ed25519', %s, TRUE, %s)
            ON CONFLICT (key_id) DO NOTHING
            """,
            (notary_key_id, tenant_id, pub_hex, _REQUIRED_GOVERNANCE_KEY_ROLE_SCOPE),
        )
        await cur.execute(
            """
            SELECT is_active, retired_at_utc, compromised_revoked_at_utc, key_role_scope
              FROM notary_public_keys
             WHERE key_id = %s
               AND tenant_id = %s
             LIMIT 1
            """,
            (notary_key_id, tenant_id),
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

        return (sig_hex, notary_key_id, payload_sha)

    async def upsert_eval_split_manifest_rows(
        self,
        tenant_id: UUID,
        *,
        rows: Sequence[JsonObject],
    ) -> dict[str, int]:
        dev_cnt = 0
        holdout_cnt = 0
        seed_sha = _sha256_json(list(rows))
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                for row in rows:
                    part = str(row.get("eval_partition", "DEV_55")).upper()
                    if "HOLDOUT" in part:
                        holdout_cnt += 1
                        default_container = BLIND_HOLDOUT_VAULT_CONTAINER
                    else:
                        dev_cnt += 1
                        default_container = DEV55_VAULT_CONTAINER
                    case_id = str(row.get("canonical_case_id", f"CASE-{uuid4().hex[:8]}"))
                    container_name = str(row.get("blob_container_name") or default_container)
                    raw_uri = str(
                        row.get("blob_uri")
                        or row.get("claim_check_uri")
                        or f"blob://{container_name}/{tenant_id}/{case_id}.json"
                    )
                    file_sha = str(row.get("file_sha256") or row.get("packet_sha256") or _sha256_json(row))
                    await cur.execute(
                        """
                        INSERT INTO supply_eval_split_manifest (
                            manifest_row_id, tenant_id, canonical_case_id, eval_partition,
                            stratification_bucket, blob_container_name, blob_uri,
                            file_sha256, manifest_seed_sha256
                        )
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                        ON CONFLICT (tenant_id, canonical_case_id) DO UPDATE SET
                            eval_partition        = EXCLUDED.eval_partition,
                            stratification_bucket = EXCLUDED.stratification_bucket,
                            blob_container_name   = EXCLUDED.blob_container_name,
                            blob_uri              = EXCLUDED.blob_uri,
                            file_sha256           = EXCLUDED.file_sha256,
                            manifest_seed_sha256  = EXCLUDED.manifest_seed_sha256
                        """,
                        (
                            uuid4(),
                            tenant_id,
                            case_id,
                            part,
                            str(row.get("stratification_bucket") or "GENERAL"),
                            container_name,
                            raw_uri,
                            file_sha,
                            str(row.get("manifest_seed_sha256") or seed_sha),
                        ),
                    )
        return {"dev55_count": dev_cnt, "holdout30_count": holdout_cnt, "total_seeded": len(rows)}

    async def list_eval_split_manifest_rows(
        self,
        tenant_id: UUID,
        *,
        partition_filter: str | None = None,
    ) -> tuple[JsonObject, ...]:
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                if partition_filter:
                    await cur.execute(
                        """
                        SELECT canonical_case_id, eval_partition, stratification_bucket,
                               blob_container_name, blob_uri, trim(file_sha256), trim(manifest_seed_sha256)
                          FROM supply_eval_split_manifest
                         WHERE tenant_id = %s AND eval_partition = %s
                         ORDER BY canonical_case_id ASC
                        """,
                        (tenant_id, partition_filter),
                    )
                else:
                    await cur.execute(
                        """
                        SELECT canonical_case_id, eval_partition, stratification_bucket,
                               blob_container_name, blob_uri, trim(file_sha256), trim(manifest_seed_sha256)
                          FROM supply_eval_split_manifest
                         WHERE tenant_id = %s
                         ORDER BY canonical_case_id ASC
                        """,
                        (tenant_id,),
                    )
                rows = await cur.fetchall()
        return tuple(
            {
                "canonical_case_id": str(r[0]),
                "eval_partition": str(r[1]),
                "stratification_bucket": str(r[2]),
                "blob_container_name": str(r[3]),
                "blob_uri": str(r[4]),
                "file_sha256": str(r[5]),
                "manifest_seed_sha256": str(r[6]),
            }
            for r in rows
        )

    async def save_mined_precedent_candidates_and_gaps(
        self,
        tenant_id: UUID,
        *,
        actor_oid: UUID,
        source_records: Sequence[PrecedentSourceRecord],
        dialect_candidates: Sequence[JsonObject],
        gap_tickets: Sequence[JsonObject],
    ) -> JsonObject:
        del actor_oid
        mining_run_id = uuid4()
        dev_ids = [r.canonical_case_id for r in source_records]
        run_sha = _sha256_json({"dev_ids": dev_ids, "dialects": len(dialect_candidates), "gaps": len(gap_tickets)})
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT build_id
                      FROM supply_compilation_builds
                     WHERE tenant_id = %s AND build_state = 'DRAFT_ROLLING'
                     LIMIT 1
                    """,
                    (tenant_id,),
                )
                b_row = await cur.fetchone()
                build_id = UUID(str(b_row[0])) if b_row else None
                await cur.execute(
                    """
                    INSERT INTO supply_precedent_mining_runs (
                        mining_run_id, tenant_id, build_id, split_manifest_sha256,
                        inspected_dev55_case_ids, inspected_live_exogenous_ids,
                        blocked_non_dev_attempts, holdout_bytes_read,
                        staged_dialect_count, brochure_gap_count,
                        purged_legacy_synonym_count, run_jcs_sha256, worm_governance_event_id
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, 0, 0, %s, %s, 0, %s, NULL)
                    """,
                    (
                        mining_run_id,
                        tenant_id,
                        build_id,
                        run_sha,
                        dev_ids,
                        [],
                        len(dialect_candidates),
                        len(gap_tickets),
                        run_sha,
                    ),
                )
                for dc in dialect_candidates:
                    cand_id_str = str(dc.get("dialect_candidate_id") or "")
                    cand_uuid = UUID(cand_id_str) if len(cand_id_str) == 36 else uuid4()
                    sup_cases = list(dc.get("supporting_exogenous_case_ids") or [])  # type: ignore[arg-type]
                    await cur.execute(
                        """
                        INSERT INTO supply_staged_dialect_candidates (
                            dialect_candidate_id, tenant_id, mining_run_id,
                            source_alias_phrase, target_canonical_concept_id, target_namespace,
                            proposed_fidelity_alpha, supporting_exogenous_case_ids, distinct_case_count
                        )
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                        ON CONFLICT (tenant_id, source_alias_phrase, target_namespace) DO UPDATE SET
                            supporting_exogenous_case_ids = EXCLUDED.supporting_exogenous_case_ids,
                            distinct_case_count           = EXCLUDED.distinct_case_count,
                            updated_at_utc                = NOW()
                        WHERE supply_staged_dialect_candidates.review_status = 'STAGED_AWAITING_STEWARD'
                        """,
                        (
                            cand_uuid,
                            tenant_id,
                            mining_run_id,
                            str(dc.get("source_alias_phrase", "")),
                            str(dc.get("target_canonical_concept_id", "")),
                            str(dc.get("target_namespace", "INSTRUMENT_DIALECT")),
                            Decimal(str(dc.get("proposed_fidelity_alpha", "0.85"))),
                            sup_cases,
                            int(dc.get("distinct_case_count") or max(1, len(sup_cases))),
                        ),
                    )
                for gt in gap_tickets:
                    gap_id_str = str(gt.get("gap_ticket_id") or "")
                    gap_uuid = UUID(gap_id_str) if len(gap_id_str) == 36 else uuid4()
                    await cur.execute(
                        """
                        INSERT INTO supply_brochure_gap_tickets (
                            gap_ticket_id, tenant_id, mining_run_id, exogenous_case_id,
                            inferred_family_code, unmatched_historical_model_code, missing_token_or_pattern
                        )
                        VALUES (%s, %s, %s, %s, %s, %s, %s)
                        ON CONFLICT (tenant_id, exogenous_case_id, unmatched_historical_model_code, missing_token_or_pattern)
                        DO NOTHING
                        """,
                        (
                            gap_uuid,
                            tenant_id,
                            mining_run_id,
                            str(gt.get("exogenous_case_id", "")),
                            str(gt.get("inferred_family_code", "GENERIC")),
                            str(gt.get("unmatched_historical_model_code", "")),
                            str(gt.get("missing_token_or_pattern", "")),
                        ),
                    )
        return {
            "mining_run_id": str(mining_run_id),
            "staged_dialect_count": len(dialect_candidates),
            "brochure_gap_count": len(gap_tickets),
            "run_jcs_sha256": run_sha,
        }

    async def list_dialect_candidates(
        self,
        tenant_id: UUID,
        *,
        status_filter: str | None = None,
    ) -> tuple[JsonObject, ...]:
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                if status_filter:
                    await cur.execute(
                        """
                        SELECT dialect_candidate_id, mining_run_id, source_alias_phrase,
                               target_canonical_concept_id, target_namespace, proposed_fidelity_alpha,
                               supporting_exogenous_case_ids, distinct_case_count, review_status,
                               ratified_by_entra_oid, review_rationale, worm_governance_event_id
                          FROM supply_staged_dialect_candidates
                         WHERE tenant_id = %s AND review_status = %s
                         ORDER BY created_at_utc DESC
                        """,
                        (tenant_id, status_filter),
                    )
                else:
                    await cur.execute(
                        """
                        SELECT dialect_candidate_id, mining_run_id, source_alias_phrase,
                               target_canonical_concept_id, target_namespace, proposed_fidelity_alpha,
                               supporting_exogenous_case_ids, distinct_case_count, review_status,
                               ratified_by_entra_oid, review_rationale, worm_governance_event_id
                          FROM supply_staged_dialect_candidates
                         WHERE tenant_id = %s
                         ORDER BY created_at_utc DESC
                        """,
                        (tenant_id,),
                    )
                rows = await cur.fetchall()
        return tuple(
            {
                "dialect_candidate_id": str(r[0]),
                "mining_run_id": str(r[1]),
                "source_alias_phrase": str(r[2]),
                "target_canonical_concept_id": str(r[3]),
                "target_namespace": str(r[4]),
                "proposed_fidelity_alpha": str(r[5]),
                "supporting_exogenous_case_ids": [str(x) for x in (r[6] or ())],
                "distinct_case_count": int(r[7]),
                "review_status": str(r[8]),
                "ratified_by_entra_oid": str(r[9]) if r[9] else None,
                "review_rationale": str(r[10]) if r[10] else None,
                "worm_governance_event_id": str(r[11]) if r[11] else None,
            }
            for r in rows
        )

    async def update_dialect_candidate_decision(
        self,
        tenant_id: UUID,
        *,
        actor_oid: UUID,
        dialect_candidate_id: str,
        decision: str,
        rationale: str,
    ) -> JsonObject:
        cand_uuid = UUID(str(dialect_candidate_id))
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    UPDATE supply_staged_dialect_candidates
                       SET review_status = %s,
                           ratified_by_entra_oid = %s,
                           review_rationale = %s,
                           updated_at_utc = NOW()
                     WHERE tenant_id = %s AND dialect_candidate_id = %s
                    RETURNING dialect_candidate_id
                    """,
                    (decision, actor_oid, rationale, tenant_id, cand_uuid),
                )
                row = await cur.fetchone()
                if row is None:
                    raise LookupError(f"Dialect candidate {dialect_candidate_id} not found")
        return {
            "dialect_candidate_id": dialect_candidate_id,
            "review_status": decision,
            "ratified_by_entra_oid": str(actor_oid),
            "review_rationale": rationale,
        }

    async def list_brochure_gap_tickets(
        self,
        tenant_id: UUID,
        *,
        status_filter: str | None = None,
    ) -> tuple[JsonObject, ...]:
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT gap_ticket_id, mining_run_id, exogenous_case_id,
                           inferred_family_code, unmatched_historical_model_code,
                           missing_token_or_pattern, resolution_disposition,
                           resolved_by_entra_oid, resolution_note, worm_governance_event_id
                      FROM supply_brochure_gap_tickets
                     WHERE tenant_id = %s
                     ORDER BY created_at_utc DESC
                    """,
                    (tenant_id,),
                )
                rows = await cur.fetchall()
        items = [
            {
                "gap_ticket_id": str(r[0]),
                "mining_run_id": str(r[1]),
                "exogenous_case_id": str(r[2]),
                "inferred_family_code": str(r[3]),
                "unmatched_historical_model_code": str(r[4]),
                "missing_token_or_pattern": str(r[5]),
                "resolution_disposition": str(r[6]),
                "resolved_by_entra_oid": str(r[7]) if r[7] else None,
                "resolution_note": str(r[8]) if r[8] else None,
                "worm_governance_event_id": str(r[9]) if r[9] else None,
            }
            for r in rows
        ]
        if status_filter:
            items = [i for i in items if i["resolution_disposition"] == status_filter]
        return tuple(items)

    async def update_brochure_gap_ticket_disposition(
        self,
        tenant_id: UUID,
        *,
        actor_oid: UUID,
        gap_ticket_id: str,
        disposition: str,
        resolution_note: str,
    ) -> JsonObject:
        gap_uuid = UUID(str(gap_ticket_id))
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    UPDATE supply_brochure_gap_tickets
                       SET resolution_disposition = %s,
                           resolved_by_entra_oid = %s,
                           resolution_note = %s,
                           updated_at_utc = NOW()
                     WHERE tenant_id = %s AND gap_ticket_id = %s
                    RETURNING gap_ticket_id
                    """,
                    (disposition, actor_oid, resolution_note, tenant_id, gap_uuid),
                )
                row = await cur.fetchone()
                if row is None:
                    raise LookupError(f"Gap ticket {gap_ticket_id} not found")
        return {
            "gap_ticket_id": gap_ticket_id,
            "resolution_disposition": disposition,
            "resolved_by_entra_oid": str(actor_oid),
            "resolution_note": resolution_note,
        }

    async def save_canary_evaluation_receipt(
        self,
        tenant_id: UUID,
        *,
        receipt: CanaryEvaluationReceipt,
    ) -> None:
        rec_uuid = UUID(str(receipt.canary_receipt_id)) if len(str(receipt.canary_receipt_id)) == 36 else uuid4()
        cand_bid = UUID(str(receipt.candidate_build_id)) if len(str(receipt.candidate_build_id)) == 36 else uuid4()
        base_eid = (
            UUID(str(receipt.baseline_epoch_id))
            if receipt.baseline_epoch_id and len(str(receipt.baseline_epoch_id)) == 36
            else None
        )
        worm_eid = (
            UUID(str(receipt.worm_governance_event_id))
            if receipt.worm_governance_event_id and len(str(receipt.worm_governance_event_id)) == 36
            else None
        )
        diffs_json = [
            {
                "canonical_case_id": d.canonical_case_id,
                "item_label": d.item_label,
                "family_code": d.family_code,
                "baseline_model_code": d.baseline_model_code,
                "candidate_model_code": d.candidate_model_code,
                "ground_truth_model_code": d.ground_truth_model_code,
                "baseline_score_bps": d.baseline_score_bps,
                "candidate_score_bps": d.candidate_score_bps,
                "delta_bps": d.delta_bps,
                "safety_passed": d.safety_passed,
            }
            for d in receipt.dev55_item_diffs
        ]
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    INSERT INTO supply_canary_promotion_receipts (
                        canary_receipt_id, tenant_id, candidate_build_id, baseline_epoch_id,
                        canary_mode, is_emergency_hotfix, dev55_case_count,
                        dev55_baseline_score_bps, dev55_candidate_score_bps, dev55_delta_bps,
                        dev55_item_diffs_json, holdout30_case_count,
                        masked_holdout_baseline_bps, masked_holdout_candidate_bps,
                        masked_holdout_delta_bps, candidate_safety_violations,
                        gate_passed, block_reasons, duration_ms, billed_micro_inr,
                        receipt_jcs_sha256, worm_governance_event_id
                    )
                    VALUES (
                        %s, %s, %s, %s,
                        %s, %s, %s,
                        %s, %s, %s,
                        %s::jsonb, %s,
                        %s, %s,
                        %s, %s,
                        %s, %s, %s, %s,
                        %s, %s
                    )
                    ON CONFLICT (canary_receipt_id) DO NOTHING
                    """,
                    (
                        rec_uuid,
                        tenant_id,
                        cand_bid,
                        base_eid,
                        receipt.canary_mode,
                        receipt.is_emergency_hotfix,
                        receipt.dev55_case_count,
                        receipt.dev55_baseline_score_bps,
                        receipt.dev55_candidate_score_bps,
                        receipt.dev55_delta_bps,
                        json.dumps(diffs_json),
                        receipt.holdout30_case_count,
                        receipt.masked_holdout_baseline_bps,
                        receipt.masked_holdout_candidate_bps,
                        receipt.masked_holdout_delta_bps,
                        receipt.candidate_safety_violations,
                        receipt.gate_passed,
                        list(receipt.block_reasons),
                        receipt.duration_ms,
                        receipt.billed_micro_inr,
                        receipt.receipt_jcs_sha256,
                        worm_eid,
                    ),
                )
                await cur.execute("SELECT public.supply_post_dml_wal_lsn()")
                lsn_row = await cur.fetchone()
                self._last_wal_lsn = str(lsn_row[0]) if (lsn_row and lsn_row[0] is not None) else None

    async def get_latest_canary_receipt(
        self,
        tenant_id: UUID,
    ) -> JsonObject | None:
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT canary_receipt_id, candidate_build_id, baseline_epoch_id,
                           canary_mode, is_emergency_hotfix, dev55_case_count,
                           dev55_baseline_score_bps, dev55_candidate_score_bps, dev55_delta_bps,
                           dev55_item_diffs_json, holdout30_case_count,
                           masked_holdout_baseline_bps, masked_holdout_candidate_bps,
                           masked_holdout_delta_bps, candidate_safety_violations,
                           gate_passed, block_reasons, duration_ms, billed_micro_inr,
                           trim(receipt_jcs_sha256), worm_governance_event_id, evaluated_at_utc
                      FROM supply_canary_promotion_receipts
                     WHERE tenant_id = %s
                     ORDER BY evaluated_at_utc DESC
                     LIMIT 1
                    """,
                    (tenant_id,),
                )
                row = await cur.fetchone()
                if row is None:
                    return None
                return {
                    "canary_receipt_id": str(row[0]),
                    "candidate_build_id": str(row[1]),
                    "baseline_epoch_id": str(row[2]) if row[2] else None,
                    "canary_mode": str(row[3]),
                    "is_emergency_hotfix": bool(row[4]),
                    "dev55_case_count": int(row[5]),
                    "dev55_baseline_score_bps": int(row[6]),
                    "dev55_candidate_score_bps": int(row[7]),
                    "dev55_delta_bps": int(row[8]),
                    "dev55_item_diffs": row[9] if isinstance(row[9], list) else [],
                    "holdout30_case_count": int(row[10]),
                    "masked_holdout_baseline_bps": int(row[11]),
                    "masked_holdout_candidate_bps": int(row[12]),
                    "masked_holdout_delta_bps": int(row[13]),
                    "candidate_safety_violations": int(row[14]),
                    "gate_passed": bool(row[15]),
                    "block_reasons": [str(x) for x in (row[16] or ())],
                    "duration_ms": int(row[17]),
                    "billed_micro_inr": int(row[18]),
                    "receipt_jcs_sha256": str(row[19]),
                    "worm_governance_event_id": str(row[20]) if row[20] else None,
                    "evaluated_at_utc": row[21].isoformat() if hasattr(row[21], "isoformat") else str(row[21] or ""),
                }

    async def verify_chiral_canary_receipt_in_pg(
        self,
        tenant_id: UUID,
        *,
        candidate_build_id: UUID,
    ) -> JsonObject | None:
        """Verifies chiral `notary_public_keys` + `supply_governance_worm_ledger` linkage (`021.sql`)."""
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT r.canary_receipt_id, r.gate_passed, trim(r.receipt_jcs_sha256),
                           w.decision_payload ->> 'candidate_merkle_root_sha256',
                           k.key_role_scope, k.compromised_revoked_at_utc
                      FROM supply_canary_promotion_receipts r
                      JOIN supply_governance_worm_ledger w
                        ON w.tenant_id = r.tenant_id
                       AND w.event_id  = r.worm_governance_event_id
                      JOIN notary_public_keys k
                        ON k.tenant_id = w.tenant_id
                       AND k.key_id    = w.notary_key_id
                     WHERE r.tenant_id = %s
                       AND r.candidate_build_id = %s
                     ORDER BY r.evaluated_at_utc DESC
                     LIMIT 1
                    """,
                    (tenant_id, candidate_build_id),
                )
                row = await cur.fetchone()
                if row is None:
                    return None
                return {
                    "canary_receipt_id": str(row[0]),
                    "gate_passed": bool(row[1]),
                    "receipt_jcs_sha256": str(row[2]),
                    "candidate_merkle_root_sha256": str(row[3] or ""),
                    "key_role_scope": str(row[4] or ""),
                    "compromised_revoked": row[5] is not None,
                }

    async def promote_ratified_dialect_synonyms_in_pg(
        self,
        tenant_id: UUID,
        *,
        epoch_id: UUID,
        cartridge_epoch_sha: str,
    ) -> int:
        """Promotes `RATIFIED_FOR_CANARY` dialect candidates into `cartridge_lexical_synonyms`."""
        inserted = 0
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT dialect_candidate_id, source_alias_phrase,
                           target_canonical_concept_id, target_namespace, proposed_fidelity_alpha
                      FROM supply_staged_dialect_candidates
                     WHERE tenant_id = %s AND review_status = 'RATIFIED_FOR_CANARY'
                     ORDER BY source_alias_phrase ASC
                    """,
                    (tenant_id,),
                )
                rows = await cur.fetchall()
                for _, raw_alias, canon_term, ns_kind, alpha_dec in rows:
                    bps = int((Decimal(str(alpha_dec)) * Decimal("10000")).to_integral_value())
                    await cur.execute(
                        """
                        INSERT INTO cartridge_lexical_synonyms (
                            synonym_id, tenant_id, epoch_id, cartridge_epoch_sha,
                            namespace_kind, raw_alias, canonical_term, target_family_code,
                            fidelity_bps, provenance_source
                        )
                        VALUES (%s, %s, %s, %s, %s, %s, %s, NULL, %s, 'PRECEDENT_MINER_RATIFIED')
                        ON CONFLICT (cartridge_epoch_sha, tenant_id, namespace_kind, raw_alias) DO NOTHING
                        """,
                        (uuid4(), tenant_id, epoch_id, cartridge_epoch_sha, str(ns_kind), str(raw_alias), str(canon_term), bps),
                    )
                    inserted += 1
        return inserted

    async def enqueue_async_canary_request(
        self,
        tenant_id: UUID,
        *,
        actor_oid: UUID,
        request_payload: JsonObject,
    ) -> JsonObject:
        req_id = uuid4()
        cand_bid_str = str(request_payload.get("candidate_build_id") or "")
        cand_bid = UUID(cand_bid_str) if len(cand_bid_str) == 36 else uuid4()
        merkle_sha = str(request_payload.get("candidate_merkle_root_sha256") or ("0" * 64))
        in_cloud = _is_cloud_runtime()
        raw_auth_mode = str(request_payload.get("auth_mode") or "").strip().upper()
        if not raw_auth_mode:
            resolved_auth_mode = "ENTRA_OIDC_V2" if in_cloud else "EPHEMERAL_OIDC_RS256"
        else:
            resolved_auth_mode = raw_auth_mode
        if resolved_auth_mode not in _ALLOWED_CANARY_REQUEST_AUTH_MODES:
            raise ValueError(
                f"INVALID_CANARY_REQUEST_AUTH_MODE: '{resolved_auth_mode}' must be one of "
                f"{sorted(_ALLOWED_CANARY_REQUEST_AUTH_MODES)}."
            )
        if in_cloud and resolved_auth_mode in ("LOCAL_DEV_RS256_MOCK", "EPHEMERAL_OIDC_RS256"):
            raise PermissionError(
                f"CLOUD_CANARY_REQUEST_AUTH_MODE_FORBIDDEN: '{resolved_auth_mode}' is forbidden in cloud runtime."
            )

        canary_mode = str(request_payload.get("canary_mode") or "MODE_B1_SYMBOLIC_ONLY_ZERO_LLM")
        is_hotfix = bool(request_payload.get("is_emergency_hotfix", False))
        hotfix_fam = str(request_payload.get("hotfix_target_family") or "") or None
        token_uti = str(request_payload.get("token_uti") or f"uti-{req_id.hex[:12]}")
        roles_list = list(request_payload.get("roles_exercised") or ["CATALOG_STEWARD"])
        actor_display = str(request_payload.get("actor_display") or "Steward")

        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                sig_hex, notary_key_id, _p_sha = await self._sign_workbench_governance_payload(
                    cur,
                    tenant_id=tenant_id,
                    payload={
                        "request_id": str(req_id),
                        "tenant_id": str(tenant_id),
                        "candidate_build_id": str(cand_bid),
                        "candidate_merkle_root_sha256": merkle_sha,
                        "canary_mode": canary_mode,
                        "is_emergency_hotfix": is_hotfix,
                        "hotfix_target_family": hotfix_fam,
                        "actor_oid": str(actor_oid),
                        "token_uti": token_uti,
                        "auth_mode": resolved_auth_mode,
                        "roles_exercised": sorted(str(r) for r in roles_list),
                    },
                    field_label="request_attribution_sig_hex",
                )
                await cur.execute(
                    """
                    INSERT INTO supply_canary_eval_requests (
                        request_id, tenant_id, candidate_build_id, candidate_merkle_root_sha256,
                        canary_mode, is_emergency_hotfix, hotfix_target_family, lane3_continuation_json,
                        status, requested_by_entra_tid, requested_by_entra_oid,
                        requested_by_display_snapshot, requested_roles_exercised,
                        requested_token_uti, requested_auth_mode,
                        request_notary_key_id, request_attribution_sig_hex
                    )
                    VALUES (
                        %s, %s, %s, %s,
                        %s, %s, %s, %s::jsonb,
                        'PENDING', %s, %s,
                        %s, %s,
                        %s, %s,
                        %s, %s
                    )
                    """,
                    (
                        req_id,
                        tenant_id,
                        cand_bid,
                        merkle_sha,
                        canary_mode,
                        is_hotfix,
                        hotfix_fam,
                        json.dumps(request_payload.get("lane3_continuation") or {}),
                        tenant_id,
                        actor_oid,
                        actor_display,
                        roles_list,
                        token_uti,
                        resolved_auth_mode,
                        notary_key_id,
                        sig_hex,
                    ),
                )
        return {
            "request_id": str(req_id),
            "candidate_build_id": str(cand_bid),
            "status": "PENDING",
            "queued_at_utc": _now_utc_iso(),
        }

    async def set_family_epoch_holdback(
        self,
        tenant_id: UUID,
        *,
        actor_oid: UUID,
        family_code: str,
        variant_partition_key: str,
        hold_back_to_prior_epoch: bool,
    ) -> JsonObject:
        del actor_oid
        fam_u = family_code.strip().upper()
        disp = "HOLD_BACK_PRIOR_EPOCH" if hold_back_to_prior_epoch else "PROMOTE_CANDIDATE_DELTA"
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT build_id
                      FROM supply_compilation_builds
                     WHERE tenant_id = %s AND build_state = 'DRAFT_ROLLING'
                     LIMIT 1
                    """,
                    (tenant_id,),
                )
                b_row = await cur.fetchone()
                if b_row is not None:
                    await cur.execute(
                        """
                        UPDATE supply_build_family_slots
                           SET disposition = %s,
                               updated_at_utc = NOW()
                         WHERE tenant_id = %s
                           AND build_id = %s
                           AND family_code = %s
                           AND variant_partition_key = %s
                        """,
                        (disp, tenant_id, UUID(str(b_row[0])), fam_u, variant_partition_key),
                    )
        return {
            "family_code": fam_u,
            "variant_partition_key": variant_partition_key,
            "disposition": disp,
            "hold_back_to_prior_epoch": hold_back_to_prior_epoch,
        }

    async def list_family_epoch_holdbacks(
        self,
        tenant_id: UUID,
    ) -> dict[tuple[str, str], bool]:
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT s.family_code, s.variant_partition_key, s.disposition
                      FROM supply_build_family_slots s
                      JOIN supply_compilation_builds b
                        ON b.tenant_id = s.tenant_id AND b.build_id = s.build_id
                     WHERE s.tenant_id = %s AND b.build_state = 'DRAFT_ROLLING'
                    """,
                    (tenant_id,),
                )
                rows = await cur.fetchall()
        return {(str(f), str(v)): (str(d) == "HOLD_BACK_PRIOR_EPOCH") for f, v, d in rows}

    async def save_anchor_shift_rebase_receipt(
        self,
        tenant_id: UUID,
        *,
        report: AnchorShiftRebaseReport,
    ) -> None:
        rec_uuid = UUID(str(report.rebase_receipt_id)) if len(str(report.rebase_receipt_id)) == 36 else uuid4()
        prior_aid = (
            UUID(str(report.prior_artifact_id))
            if report.prior_artifact_id and len(str(report.prior_artifact_id)) == 36
            else None
        )
        new_aid = UUID(str(report.new_artifact_id)) if len(str(report.new_artifact_id)) == 36 else uuid4()
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    INSERT INTO supply_anchor_shift_rebase_receipts (
                        rebase_receipt_id, tenant_id, family_code, prior_artifact_id,
                        new_artifact_id, rebased_anchor_count, unchanged_unit_sha_count,
                        dirty_changed_unit_count, ocr_spend_micro_inr, elapsed_ms,
                        receipt_jcs_sha256
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 0, %s, %s)
                    ON CONFLICT (rebase_receipt_id) DO NOTHING
                    """,
                    (
                        rec_uuid,
                        tenant_id,
                        report.family_code,
                        prior_aid,
                        new_aid,
                        report.rebased_anchor_count,
                        report.unchanged_unit_sha_count,
                        report.dirty_changed_unit_count,
                        report.elapsed_ms,
                        report.receipt_jcs_sha256,
                    ),
                )
                await cur.execute("SELECT public.supply_post_dml_wal_lsn()")
                lsn_row = await cur.fetchone()
                self._last_wal_lsn = str(lsn_row[0]) if (lsn_row and lsn_row[0] is not None) else None

    async def save_emergency_hotfix_fork_receipt(
        self,
        tenant_id: UUID,
        *,
        receipt: EmergencyHotfixForkReceipt,
    ) -> None:
        await self.save_canary_evaluation_receipt(tenant_id, receipt=receipt.canary_receipt)


__all__ = [
    "AnchorShiftRebaseReport",
    "BLIND_HOLDOUT_VAULT_CONTAINER",
    "CanaryEvaluationReceipt",
    "DEV55_VAULT_CONTAINER",
    "Dev55CaseDiffItem",
    "EmergencyHotfixForkReceipt",
    "HoldoutRuntimeBoundaryViolationError",
    "PendingAsyncCanaryError",
    "PostgresPrecedentCanaryRepositoryAdapter",
]

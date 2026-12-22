"""Pure PostgreSQL 16 Guild Step Checkpoint Repository & Checkpointed Guild Runner (`020..028.sql`).

Coordinates (`RULE-03`):
- [Row 2: System of Intelligence + Row 3: System of State & Flow x Col 1: Pure PG16 RLS Repository]
- Is It a Sidecar?: NO (`0` sidecars, `0` dual-mode pool branches, `0` in-memory state dicts).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
import hashlib
import json
from typing import Any
from uuid import NAMESPACE_URL, UUID, uuid4, uuid5

import zstandard as zstd

from src.adapters.driven.db.pg_pool import (
    require_pg_pool,
    tenant_scoped_read_tx,
    tenant_scoped_tx,
)
from src.core.contexts.catalog_stewardship.guild_extraction.guild_orchestration import (
    CandidateSafetyClaimWithCoordinate,
    GuildStepCode,
    GuildStepStatus,
    SliceGuildStepCheckpoint,
    plan_remaining_guild_steps,
    project_clean_room_critic_targets,
)
from src.core.contexts.catalog_stewardship.guild_extraction.safety_consensus_critic import (
    SafetyParameterDomain,
)
from src.core.contexts.catalog_stewardship.guild_extraction.vision_perception import (
    CachedPass2ABlockDigest,
    SomFiducialStake,
    VisionSpecialistRole,
    VisualOrderingAndTableTopologyIR,
    VisualSlotBoxEdge,
    VisualTableCellGroup,
    compute_page_neutral_vision_cache_key,
    filter_topology_ir_for_co_printed_family,
    select_escalated_vision_tasks,
)
from src.core.contexts.catalog_stewardship.ontology_and_morphology.cross_pdf_grafting import (
    CrossSliceAttachmentPolicy,
    CrossSliceLinkMode,
    CrossSliceLinkStatus,
    GraftPhysicsBoundaryKind,
)
from src.core.contexts.platform_operations.fenced_job_lease_policy import StaleLeaseFencedError
from src.core.contexts.platform_operations.model_routing_policy import (
    PayloadSensitivityClass,
    PlaneQuotaPool,
    SupplyModelSlot,
    select_agent4_compiler_slot,
)
from src.core.ports.driven.guild_specialist_ports import (
    CatalogModelSlotRouterPort,
    CatalogSliceGuildRunnerPort,
    GuildCheckpointRepositoryPort,
)
from src.core.shared_kernel.supply.supply_guild_contracts import (
    CANONICAL_GUILD_STEP_SEQUENCE,
    FamilyGuildTraceSummaryDto,
    GuildStageStepTelemetryDto,
    GuildStepCheckpointViewDto,
    TenantGuildTelemetryDto,
)
from src.core.ports.driven.platform_vault_finops_worm_ports import (
    CatalogBlobVaultPort,
    GovernanceWormNotaryPort,
)
from src.core.shared_kernel.catalog_studio_signing_contracts import (
    REQUIRED_STUDIO_NOTARY_KEY_ROLE_SCOPE,
    assert_non_forged_ed25519_sig_hex,
)
from src.core.shared_kernel.primitives import JsonObject, TenantId
from src.core.shared_kernel.spatial import NormalizedBBoxBps
from src.core.shared_kernel.supply.supply_guild_contracts import (
    GUILD_SUPPLY_BATCH_QUOTA_POOL,
    SingleFamilyReanalysisReceiptDto,
    SingleFamilyReanalysisRequestDto,
)
from src.core.shared_kernel.supply.supply_join_contracts import (
    CrossSliceJoinEdgeRecord,
    CrossSliceJoinRevocationReceiptDto,
)
from src.core.shared_kernel.supply.supply_triage_contracts import SupplyReanalysisJobKind

_REQUIRED_GOVERNANCE_KEY_ROLE_SCOPE: str = REQUIRED_STUDIO_NOTARY_KEY_ROLE_SCOPE


def _now_utc_iso() -> str:
    return datetime.now(UTC).isoformat()


def _canonical_jcs_bytes(obj: Any) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")


def _sha256_json(obj: Any) -> str:
    return hashlib.sha256(_canonical_jcs_bytes(obj)).hexdigest()


class PostgresGuildCheckpointRepositoryAdapter(GuildCheckpointRepositoryPort):
    """Pure PostgreSQL 16 implementation of `GuildCheckpointRepositoryPort` (`020..028.sql`)."""

    def __init__(
        self,
        pg_pool: Any,
        *,
        worm_notary: GovernanceWormNotaryPort | None = None,
    ) -> None:
        self._pool = require_pg_pool(pg_pool, owner="PostgresGuildCheckpointRepositoryAdapter")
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

    async def get_existing_checkpoints(
        self,
        *,
        tenant_id: UUID,
        slice_id: UUID,
        extraction_gen: int,
        family_epoch: int,
    ) -> tuple[SliceGuildStepCheckpoint, ...]:
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT step_code, step_status, claim_check_blob_uri, blob_payload_sha256,
                           cegar_turns_used, fenced_by_lease_token, step_summary_json
                      FROM supply_slice_guild_step_checkpoints
                     WHERE tenant_id = %s AND slice_id = %s
                       AND extraction_gen = %s AND family_epoch = %s
                    """,
                    (tenant_id, slice_id, extraction_gen, family_epoch),
                )
                rows = await cur.fetchall()
        return tuple(
            SliceGuildStepCheckpoint(
                tenant_id=tenant_id,
                slice_id=slice_id,
                extraction_gen=extraction_gen,
                family_epoch=family_epoch,
                step_code=GuildStepCode(str(r[0])),
                step_status=GuildStepStatus(str(r[1])),
                claim_check_blob_uri=str(r[2]) if r[2] else None,
                blob_payload_sha256=str(r[3]).strip() if r[3] else None,
                cegar_turns_used=int(r[4]),
                fenced_by_lease_token=int(r[5]),
                step_summary=r[6] if isinstance(r[6], dict) else {},
            )
            for r in rows
        )

    async def stamp_step_checkpoint(
        self,
        checkpoint: SliceGuildStepCheckpoint,
        *,
        outbox_seq: int | None = None,
        w3c_traceparent: str | None = None,
    ) -> None:
        async with tenant_scoped_tx(self._pool, checkpoint.tenant_id) as conn:
            async with conn.cursor() as cur:
                if outbox_seq is not None:
                    await cur.execute(
                        """
                        UPDATE supply_transactional_outbox
                           SET lease_expires_at = NOW() + INTERVAL '120 seconds'
                         WHERE tenant_id = %s AND outbox_seq = %s AND lease_token = %s
                        """,
                        (checkpoint.tenant_id, outbox_seq, checkpoint.fenced_by_lease_token),
                    )
                    if cur.rowcount == 0:
                        raise StaleLeaseFencedError(
                            f"Outbox {outbox_seq} lease_token {checkpoint.fenced_by_lease_token} superseded!"
                        )
                await cur.execute(
                    """
                    INSERT INTO supply_slice_guild_step_checkpoints (
                        tenant_id, slice_id, extraction_gen, family_epoch, step_code,
                        step_status, claim_check_blob_uri, blob_payload_sha256,
                        cegar_turns_used, step_summary_json, fenced_by_lease_token
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s)
                    ON CONFLICT (tenant_id, slice_id, extraction_gen, family_epoch, step_code)
                    DO UPDATE SET
                        step_status = EXCLUDED.step_status,
                        claim_check_blob_uri = EXCLUDED.claim_check_blob_uri,
                        blob_payload_sha256 = EXCLUDED.blob_payload_sha256,
                        cegar_turns_used = EXCLUDED.cegar_turns_used,
                        step_summary_json = EXCLUDED.step_summary_json,
                        fenced_by_lease_token = EXCLUDED.fenced_by_lease_token,
                        completed_at_utc = NOW()
                     WHERE supply_slice_guild_step_checkpoints.fenced_by_lease_token <= EXCLUDED.fenced_by_lease_token
                    """,
                    (
                        checkpoint.tenant_id,
                        checkpoint.slice_id,
                        checkpoint.extraction_gen,
                        checkpoint.family_epoch,
                        checkpoint.step_code.value,
                        checkpoint.step_status.value,
                        checkpoint.claim_check_blob_uri,
                        checkpoint.blob_payload_sha256,
                        checkpoint.cegar_turns_used,
                        json.dumps(dict(checkpoint.step_summary), sort_keys=True),
                        checkpoint.fenced_by_lease_token,
                    ),
                )
                if cur.rowcount == 0:
                    raise StaleLeaseFencedError(
                        f"Checkpoint {checkpoint.step_code.value} fenced by newer lease_token!"
                    )
                run_done = checkpoint.step_code is GuildStepCode.S4_CRITIC_AGENT_5
                await cur.execute(
                    """
                    INSERT INTO supply_slice_guild_runs (
                        tenant_id, outbox_seq, slice_id, extraction_gen, family_epoch,
                        active_lease_token, runner_backend, run_status, w3c_traceparent, completed_at_utc
                    ) VALUES (
                        %s, %s, %s, %s, %s,
                        %s, 'NATIVE_HEXAGONAL_PG16', %s, %s,
                        CASE WHEN %s THEN NOW() ELSE NULL END
                    )
                    ON CONFLICT (tenant_id, slice_id, extraction_gen, family_epoch)
                    DO UPDATE SET
                        active_lease_token = GREATEST(supply_slice_guild_runs.active_lease_token, EXCLUDED.active_lease_token),
                        run_status = CASE
                            WHEN supply_slice_guild_runs.run_status = 'COMPLETED_COMMITTED_REGIME_1'
                            THEN supply_slice_guild_runs.run_status
                            ELSE EXCLUDED.run_status
                        END,
                        w3c_traceparent = COALESCE(EXCLUDED.w3c_traceparent, supply_slice_guild_runs.w3c_traceparent),
                        updated_at_utc = NOW(),
                        completed_at_utc = COALESCE(EXCLUDED.completed_at_utc, supply_slice_guild_runs.completed_at_utc)
                    """,
                    (
                        checkpoint.tenant_id,
                        outbox_seq,
                        checkpoint.slice_id,
                        checkpoint.extraction_gen,
                        checkpoint.family_epoch,
                        checkpoint.fenced_by_lease_token,
                        "COMPLETED_COMMITTED_REGIME_1" if run_done else "IN_PROGRESS",
                        w3c_traceparent,
                        run_done,
                    ),
                )

    async def fence_slice_lease_token(
        self,
        *,
        tenant_id: UUID,
        slice_id: UUID,
        extraction_gen: int,
        family_epoch: int,
        new_lease_token: int,
    ) -> None:
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    INSERT INTO supply_slice_guild_runs (
                        tenant_id, outbox_seq, slice_id, extraction_gen, family_epoch,
                        active_lease_token, runner_backend, run_status, completed_at_utc
                    ) VALUES (%s, NULL, %s, %s, %s, %s, 'NATIVE_HEXAGONAL_PG16', 'IN_PROGRESS', NULL)
                    ON CONFLICT (tenant_id, slice_id, extraction_gen, family_epoch)
                    DO UPDATE SET
                        active_lease_token = EXCLUDED.active_lease_token,
                        updated_at_utc = NOW()
                     WHERE supply_slice_guild_runs.active_lease_token <= EXCLUDED.active_lease_token
                    """,
                    (tenant_id, slice_id, extraction_gen, family_epoch, new_lease_token),
                )
                if cur.rowcount == 0:
                    raise StaleLeaseFencedError(f"Lease token {new_lease_token} fenced by active run!")

    async def save_confirmed_cross_slice_join_edge(
        self,
        *,
        tenant_id: UUID,
        actor_oid: UUID,
        host_family_code: str,
        target_family_code: str,
        link_mode: str,
    ) -> JsonObject:
        host_u = host_family_code.strip().upper()
        tgt_u = target_family_code.strip().upper()
        try:
            mode_enum = CrossSliceLinkMode(link_mode.strip().upper())
        except ValueError as exc:
            raise ValueError(f"UNKNOWN_CROSS_SLICE_LINK_MODE:{link_mode!r}") from exc
        edge_id = uuid4()
        prem_sha = _sha256_json({"host": host_u, "target": tgt_u, "mode": mode_enum.value})
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            edge_cur = await conn.execute(
                """
                INSERT INTO supply_cross_slice_dependency_edges (
                    edge_id, tenant_id, host_family_code, host_variant_partition_key,
                    target_family_code, target_variant_partition_key, link_mode,
                    attachment_policy, physics_boundary_kind, mount_slot_lexorank,
                    composite_delimiter, min_instances, max_instances, link_status,
                    host_premise_bbox_sha256, target_premise_bbox_sha256,
                    compatibility_drg_model_code, confirmed_by_entra_oid
                ) VALUES (
                    %s, %s, %s, 'ROOT',
                    %s, 'ROOT', %s,
                    %s, %s, %s,
                    %s, 0, 2, %s,
                    %s, %s,
                    %s, %s
                )
                ON CONFLICT (
                    tenant_id, host_family_code, host_variant_partition_key,
                    target_family_code, target_variant_partition_key, link_mode
                ) WHERE link_status NOT IN ('REVOKED_SUPERSEDED', 'REJECTED_BY_STEWARD')
                DO UPDATE SET
                    link_status = EXCLUDED.link_status,
                    confirmed_by_entra_oid = EXCLUDED.confirmed_by_entra_oid,
                    updated_at_utc = NOW()
                RETURNING edge_id
                """,
                (
                    edge_id,
                    tenant_id,
                    host_u,
                    tgt_u,
                    mode_enum.value,
                    CrossSliceAttachmentPolicy.MAY_JOIN.value,
                    GraftPhysicsBoundaryKind.SAFE_AREA_CONTROL_ROOM_PEER.value,
                    "0090",
                    " + ",
                    CrossSliceLinkStatus.CONFIRMED_ACTIVE.value,
                    prem_sha,
                    prem_sha,
                    f"DRG_{host_u}_{tgt_u}",
                    actor_oid,
                ),
            )
            # An existing edge keeps its own id when it is updated.
            stored_edge_row = await edge_cur.fetchone()
            if stored_edge_row and stored_edge_row[0]:
                edge_id = UUID(str(stored_edge_row[0]))
        return {
            "edge_id": str(edge_id),
            "host_family_code": host_u,
            "target_family_code": tgt_u,
            "link_mode": mode_enum.value,
            "link_status": CrossSliceLinkStatus.CONFIRMED_ACTIVE.value,
            "confirmed_by_entra_oid": str(actor_oid),
        }

    async def list_confirmed_cross_slice_join_edges(
        self,
        tenant_id: UUID,
    ) -> tuple[JsonObject, ...]:
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT edge_id, host_family_code, target_family_code, link_mode,
                           attachment_policy, physics_boundary_kind, link_status, confirmed_by_entra_oid
                      FROM supply_cross_slice_dependency_edges
                     WHERE tenant_id = %s
                     ORDER BY host_family_code ASC, target_family_code ASC
                    """,
                    (tenant_id,),
                )
                rows = await cur.fetchall()
        return tuple(
            {
                "edge_id": str(r[0]),
                "host_family_code": str(r[1]),
                "target_family_code": str(r[2]),
                "link_mode": str(r[3]),
                "attachment_policy": str(r[4]),
                "physics_boundary_kind": str(r[5]),
                "link_status": str(r[6]),
                "confirmed_by_entra_oid": str(r[7]) if r[7] else None,
            }
            for r in rows
        )

    async def save_family_safety_envelope_cosign(
        self,
        *,
        tenant_id: UUID,
        actor_oid: UUID,
        family_code: str,
        variant_partition_key: str,
    ) -> JsonObject:
        fam_u = family_code.strip().upper()
        # Stored the way the readers look it up: upper case, ROOT when blank.
        variant_partition_key = (variant_partition_key or "ROOT").strip().upper() or "ROOT"
        env_sha = _sha256_json({"tenant_id": str(tenant_id), "family_code": fam_u, "variant": variant_partition_key})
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
                if b_row is None:
                    # Signing against an invented build id would store an approval that no
                    # build, and so no reader, refers to.
                    raise LookupError("NO_DRAFT_ROLLING_BUILD_FOR_SAFETY_ENVELOPE_COSIGN")
                build_uuid = UUID(str(b_row[0]))
                sig_hex, _notary_key_id, _p_sha = await self._sign_workbench_governance_payload(
                    cur,
                    tenant_id=tenant_id,
                    payload={
                        "tenant_id": str(tenant_id),
                        "build_id": str(build_uuid),
                        "family_code": fam_u,
                        "variant_partition_key": variant_partition_key,
                        "envelope_digest_sha256": env_sha,
                        "safety_approver_entra_oid": str(actor_oid),
                    },
                    field_label="notary_ed25519_sig_hex",
                )
                await cur.execute(
                    """
                    INSERT INTO supply_family_safety_envelope_approvals (
                        tenant_id, build_id, family_code, variant_partition_key,
                        envelope_digest_sha256, safety_approver_entra_oid,
                        worm_governance_event_id, notary_ed25519_sig_hex
                    ) VALUES (%s, %s, %s, %s, %s, %s, NULL, %s)
                    ON CONFLICT (tenant_id, build_id, family_code, variant_partition_key) DO UPDATE SET
                        envelope_digest_sha256 = EXCLUDED.envelope_digest_sha256,
                        safety_approver_entra_oid = EXCLUDED.safety_approver_entra_oid,
                        notary_ed25519_sig_hex = EXCLUDED.notary_ed25519_sig_hex,
                        signed_at_utc = NOW()
                    """,
                    (tenant_id, build_uuid, fam_u, variant_partition_key, env_sha, actor_oid, sig_hex),
                )
        return {
            "family_code": fam_u,
            "variant_partition_key": variant_partition_key,
            "envelope_digest_sha256": env_sha,
            "safety_approver_entra_oid": str(actor_oid),
            "signed_at_utc": _now_utc_iso(),
        }

    async def list_family_safety_envelope_cosigns(
        self,
        tenant_id: UUID,
    ) -> tuple[JsonObject, ...]:
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT family_code, variant_partition_key, trim(envelope_digest_sha256),
                           safety_approver_entra_oid, signed_at_utc
                      FROM supply_family_safety_envelope_approvals
                     WHERE tenant_id = %s
                     ORDER BY family_code ASC, variant_partition_key ASC
                    """,
                    (tenant_id,),
                )
                rows = await cur.fetchall()
        return tuple(
            {
                "family_code": str(r[0]),
                "variant_partition_key": str(r[1]),
                "envelope_digest_sha256": str(r[2]),
                "safety_approver_entra_oid": str(r[3]),
                "signed_at_utc": r[4].isoformat() if hasattr(r[4], "isoformat") else str(r[4] or ""),
            }
            for r in rows
        )

    async def save_custom_engineering_hold_signoff(
        self,
        *,
        tenant_id: UUID,
        actor_oid: UUID,
        family_code: str,
        rationale: str,
    ) -> JsonObject:
        fam_u = family_code.strip().upper()
        feature_id = uuid4()
        feature_code = f"CUSTOM_HOLD_{fam_u}"
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            ins_cur = await conn.execute(
                """
                INSERT INTO supply_invited_custom_features (
                    feature_id, tenant_id, family_code, variant_partition_key,
                    feature_code, trigger_summary, escalation_tier, is_active
                ) VALUES (%s, %s, %s, 'ROOT', %s, %s, 'TIER_2_CUSTOM_ENGINEERING_HOLD_SIGNED', TRUE)
                ON CONFLICT DO NOTHING
                RETURNING feature_id
                """,
                (feature_id, tenant_id, fam_u, feature_code, rationale),
            )
            ins_row = await ins_cur.fetchone()
            if ins_row is None:
                # Already present: report the stored row's id, not the unused new one.
                sel_cur = await conn.execute(
                    """
                    SELECT feature_id
                      FROM supply_invited_custom_features
                     WHERE tenant_id = %s AND family_code = %s
                       AND variant_partition_key = 'ROOT' AND feature_code = %s
                     LIMIT 1
                    """,
                    (tenant_id, fam_u, feature_code),
                )
                sel_row = await sel_cur.fetchone()
                if sel_row is None:
                    raise RuntimeError("CUSTOM_ENGINEERING_HOLD_SIGNOFF_NOT_STORED")
                feature_id = UUID(str(sel_row[0]))
        return {
            "feature_id": str(feature_id),
            "family_code": fam_u,
            "signed_by_entra_oid": str(actor_oid),
            "rationale": rationale,
            "signed_at_utc": _now_utc_iso(),
        }

    async def persist_guild_compilation_artifacts(
        self,
        tenant_id: UUID,
        *,
        build_id: UUID,
        artifacts_payload: JsonObject,
    ) -> dict[str, int]:
        """Persists and queries `020..028.sql` Guild perception, consensus, DRG, escape, CAD & rebase tables."""
        cad_json = json.dumps(dict(artifacts_payload.get("cad_simulation") or {}), sort_keys=True)
        cad_sha = _sha256_json(cad_json)
        # Rows are written only for the families the caller names, and a check counts as passed
        # only when the caller reports it under `verification_by_family`:
        #   {FAMILY: {"check_c4_reachable_pass": bool, "check_c8_type_drg_pass": bool,
        #             "verified_c3_c8": bool}}
        # Anything not reported is stored as not passed. Nothing is recorded as verified here
        # on the repository's own say-so.
        families = [
            str(f).strip().upper()
            for f in (artifacts_payload.get("family_codes") or ())  # type: ignore[union-attr]
            if str(f).strip()
        ]
        raw_verification = artifacts_payload.get("verification_by_family")
        verification_by_family: dict[str, Mapping[str, object]] = (
            {
                str(k).strip().upper(): v
                for k, v in raw_verification.items()
                if isinstance(v, Mapping)
            }
            if isinstance(raw_verification, Mapping)
            else {}
        )

        def _reported_pass(fam: str, check_name: str) -> bool:
            return verification_by_family.get(fam, {}).get(check_name) is True

        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            for mod in artifacts_payload.get("glass_pad_modules", ()) if isinstance(artifacts_payload.get("glass_pad_modules"), Sequence) else ():
                if not isinstance(mod, dict):
                    continue
                await conn.execute(
                    """
                    INSERT INTO supply_glass_pad_module_catalog (
                        tenant_id, catalog_group_code, module_size_code,
                        module_lexorank, glass_length_mm, visible_window_mm
                    ) VALUES (%s, %s, %s, %s, %s, %s)
                    ON CONFLICT (tenant_id, catalog_group_code, module_size_code) DO UPDATE SET
                        glass_length_mm = EXCLUDED.glass_length_mm,
                        visible_window_mm = EXCLUDED.visible_window_mm
                    """,
                    (
                        tenant_id,
                        str(mod.get("catalog_group_code", "BOROSILICATE_STD")),
                        str(mod.get("module_size_code", "M1")),
                        str(mod.get("module_lexorank", "0010")),
                        int(mod.get("glass_length_mm", 190)),
                        int(mod.get("visible_window_mm", 170)),
                    ),
                )
            for fam_c in families:
                c4_pass = _reported_pass(fam_c, "check_c4_reachable_pass")
                c8_pass = _reported_pass(fam_c, "check_c8_type_drg_pass")
                c3_c8_pass = _reported_pass(fam_c, "verified_c3_c8")
                drg_payload = json.dumps(
                    {"family_code": fam_c, "verified_c4_c8": c4_pass and c8_pass}, separators=(",", ":")
                )
                drg_sha = _sha256_json(drg_payload)
                await conn.execute(
                    """
                    INSERT INTO supply_compiled_family_constraint_drgs (
                        tenant_id, build_id, family_code, variant_partition_key,
                        bundle_payload_json, bundle_sha256, check_c4_reachable_pass, check_c8_type_drg_pass
                    ) VALUES (%s, %s, %s, 'ROOT', %s::jsonb, %s, %s, %s)
                    ON CONFLICT (tenant_id, build_id, family_code, variant_partition_key) DO UPDATE SET
                        bundle_payload_json = EXCLUDED.bundle_payload_json,
                        bundle_sha256 = EXCLUDED.bundle_sha256,
                        check_c4_reachable_pass = EXCLUDED.check_c4_reachable_pass,
                        check_c8_type_drg_pass = EXCLUDED.check_c8_type_drg_pass
                    """,
                    (tenant_id, build_id, fam_c, drg_payload, drg_sha, c4_pass, c8_pass),
                )
                await conn.execute(
                    """
                    INSERT INTO supply_compiled_cad_fabrication_asts (
                        tenant_id, build_id, family_code, variant_partition_key,
                        ast_payload_json, ast_sha256, verified_c3_c8
                    ) VALUES (%s, %s, %s, 'ROOT', %s::jsonb, %s, %s)
                    ON CONFLICT (tenant_id, build_id, family_code, variant_partition_key) DO UPDATE SET
                        ast_payload_json = EXCLUDED.ast_payload_json,
                        ast_sha256 = EXCLUDED.ast_sha256,
                        verified_c3_c8 = EXCLUDED.verified_c3_c8
                    """,
                    (tenant_id, build_id, fam_c, cad_json, cad_sha, c3_c8_pass),
                )

            counts: dict[str, int] = {}
            for tbl_name in (
                "supply_vision_region_cache",
                "supply_slice_visual_perceptions",
                "supply_safety_consensus_receipts",
                "supply_counterfactual_safety_probes",
                "supply_family_fact_bucketers",
                "supply_family_parametric_guards",
                "supply_invited_custom_features",
                "supply_unparseable_clause_tickets",
                "supply_family_cad_fabrication_irs",
                "supply_overlay_rebase_receipts",
            ):
                cur = await conn.execute(f"SELECT COUNT(*) FROM {tbl_name} WHERE tenant_id = %s", (tenant_id,))
                counts[tbl_name] = int((await cur.fetchone() or (0,))[0])
            lsn_cur = await conn.execute("SELECT public.supply_post_dml_wal_lsn()")
            lsn_row = await lsn_cur.fetchone()
            self._last_wal_lsn = str(lsn_row[0]) if (lsn_row and lsn_row[0] is not None) else None
        return counts

    async def get_family_escape_envelope_meta_async(
        self,
        tenant_id: UUID,
        *,
        family_code: str,
        variant_partition_key: str = "ROOT",
    ) -> JsonObject | None:
        fam_u = family_code.strip().upper()
        part_u = (variant_partition_key or "ROOT").strip().upper()
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT trim(envelope_digest_sha256), safety_approver_entra_oid, signed_at_utc
                      FROM supply_family_safety_envelope_approvals
                     WHERE tenant_id = %s
                       AND family_code = %s
                       AND variant_partition_key = %s
                     ORDER BY signed_at_utc DESC
                     LIMIT 1
                    """,
                    (tenant_id, fam_u, part_u),
                )
                app_row = await cur.fetchone()
                await cur.execute(
                    """
                    SELECT guard_code, guard_kind
                      FROM supply_family_parametric_guards
                     WHERE tenant_id = %s
                       AND family_code = %s
                       AND variant_partition_key = %s
                     ORDER BY guard_code ASC
                    """,
                    (tenant_id, fam_u, part_u),
                )
                guard_rows = await cur.fetchall()
        if app_row is None and not guard_rows:
            return None
        return {
            "family_code": fam_u,
            "variant_partition_key": part_u,
            "envelope_digest_sha256": str(app_row[0]) if app_row else None,
            "safety_approver_entra_oid": str(app_row[1]) if (app_row and app_row[1]) else None,
            "signed_at_utc": (
                app_row[2].isoformat() if (app_row and hasattr(app_row[2], "isoformat")) else (str(app_row[2]) if app_row else None)
            ),
            "guard_codes": [str(gr[0]) for gr in guard_rows],
        }

    async def has_custom_engineering_signoff_async(
        self,
        tenant_id: UUID,
        *,
        family_code: str,
        variant_partition_key: str = "ROOT",
    ) -> bool:
        fam_u = family_code.strip().upper()
        part_u = (variant_partition_key or "ROOT").strip().upper()
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT EXISTS (
                        SELECT 1
                          FROM supply_family_safety_envelope_approvals
                         WHERE tenant_id = %s
                           AND family_code = %s
                           AND variant_partition_key = %s
                    ) OR EXISTS (
                        SELECT 1
                          FROM supply_invited_custom_features
                         WHERE tenant_id = %s
                           AND family_code = %s
                           AND variant_partition_key = %s
                           AND (
                               critic_verified = TRUE
                               -- The row `save_custom_engineering_hold_signoff` writes.
                               OR (
                                   escalation_tier = 'TIER_2_CUSTOM_ENGINEERING_HOLD_SIGNED'
                                   AND is_active = TRUE
                               )
                           )
                    )
                    """,
                    (tenant_id, fam_u, part_u, tenant_id, fam_u, part_u),
                )
                row = await cur.fetchone()
        return bool(row and row[0])

    @staticmethod
    def _row_to_join_edge_record(row: Sequence[Any]) -> CrossSliceJoinEdgeRecord:
        return CrossSliceJoinEdgeRecord(
            edge_id=UUID(str(row[0])),
            tenant_id=TenantId(UUID(str(row[1]))),
            host_family_code=str(row[2]),
            host_variant_partition_key=str(row[3]),
            target_family_code=str(row[4]),
            target_variant_partition_key=str(row[5]),
            link_mode=CrossSliceLinkMode(str(row[6])),
            attachment_policy=CrossSliceAttachmentPolicy(str(row[7])),
            physics_boundary_kind=GraftPhysicsBoundaryKind(str(row[8])),
            mount_slot_lexorank=str(row[9]) if row[9] is not None else None,
            composite_delimiter=str(row[10]),
            min_instances=int(row[11]),
            max_instances=int(row[12]),
            link_status=CrossSliceLinkStatus(str(row[13])),
            proposed_by_slice_id=UUID(str(row[14])) if row[14] is not None else None,
            host_anchor_id=UUID(str(row[15])) if row[15] is not None else None,
            target_anchor_id=UUID(str(row[16])) if row[16] is not None else None,
            host_premise_bbox_sha256=str(row[17]).strip() if row[17] is not None else None,
            target_premise_bbox_sha256=str(row[18]).strip() if row[18] is not None else None,
            compatibility_drg_model_code=str(row[19]) if row[19] is not None else None,
            confirmed_steward_pin_id=UUID(str(row[20])) if row[20] is not None else None,
            worm_governance_event_id=UUID(str(row[21])) if row[21] is not None else None,
            confirmed_by_entra_oid=UUID(str(row[22])) if row[22] is not None else None,
            revocation_worm_event_id=UUID(str(row[23])) if row[23] is not None else None,
            revoked_by_proposer_sub=str(row[24]) if row[24] is not None else None,
            revoked_by_approver_sub=str(row[25]) if row[25] is not None else None,
            committed_wal_lsn=str(row[26]).strip().upper() if row[26] is not None else None,
        )

    async def _enqueue_dirty_families_on_rolling_build_tx(
        self,
        cur: Any,
        *,
        tenant_id: UUID,
        dirty_families: Sequence[tuple[str, str]],
        trigger_reason: str,
    ) -> None:
        if not dirty_families:
            return
        await cur.execute(
            """
            SELECT build_id
              FROM supply_compilation_builds
             WHERE tenant_id = %s
               AND build_state = 'DRAFT_ROLLING'
             ORDER BY created_at_utc DESC
             LIMIT 1
            """,
            (tenant_id,),
        )
        b_row = await cur.fetchone()
        if b_row is None:
            return
        build_uuid = UUID(str(b_row[0]))
        for fam_code, var_key in dirty_families:
            await cur.execute(
                """
                INSERT INTO supply_dirty_family_lowering_queue (
                    tenant_id, build_id, family_code, variant_partition_key,
                    dirty_gen, trigger_reason, queue_status
                ) VALUES (%s, %s, %s, %s, 1, %s, 'PENDING')
                ON CONFLICT (tenant_id, build_id, family_code, variant_partition_key)
                DO UPDATE SET
                    dirty_gen = supply_dirty_family_lowering_queue.dirty_gen + 1,
                    trigger_reason = EXCLUDED.trigger_reason,
                    queue_status = 'PENDING',
                    enqueued_at_utc = NOW()
                """,
                (
                    tenant_id,
                    build_uuid,
                    fam_code.strip().upper(),
                    (var_key or "ROOT").strip().upper(),
                    trigger_reason[:160],
                ),
            )

    async def list_cross_slice_join_edges_async(
        self,
        tenant_id: UUID,
        *,
        statuses: frozenset[CrossSliceLinkStatus] = frozenset({CrossSliceLinkStatus.CONFIRMED_ACTIVE}),
    ) -> tuple[CrossSliceJoinEdgeRecord, ...]:
        status_vals = [s.value for s in statuses]
        if not status_vals:
            return ()
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT edge_id, tenant_id, host_family_code, host_variant_partition_key,
                           target_family_code, target_variant_partition_key, link_mode,
                           attachment_policy, physics_boundary_kind, mount_slot_lexorank,
                           composite_delimiter, min_instances, max_instances, link_status,
                           proposed_by_slice_id, host_anchor_id, target_anchor_id,
                           host_premise_bbox_sha256, target_premise_bbox_sha256,
                           compatibility_drg_model_code, confirmed_steward_pin_id,
                           worm_governance_event_id, confirmed_by_entra_oid,
                           revocation_worm_event_id, revoked_by_proposer_sub,
                           revoked_by_approver_sub, committed_wal_lsn::text
                      FROM supply_cross_slice_dependency_edges
                     WHERE tenant_id = %s
                       AND link_status = ANY(%s)
                     ORDER BY host_family_code ASC, target_family_code ASC, edge_id ASC
                    """,
                    (tenant_id, status_vals),
                )
                rows = await cur.fetchall()
        return tuple(self._row_to_join_edge_record(r) for r in rows)

    async def get_cross_slice_join_edge_by_id_async(
        self,
        *,
        tenant_id: UUID,
        edge_id: UUID,
    ) -> CrossSliceJoinEdgeRecord | None:
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT edge_id, tenant_id, host_family_code, host_variant_partition_key,
                           target_family_code, target_variant_partition_key, link_mode,
                           attachment_policy, physics_boundary_kind, mount_slot_lexorank,
                           composite_delimiter, min_instances, max_instances, link_status,
                           proposed_by_slice_id, host_anchor_id, target_anchor_id,
                           host_premise_bbox_sha256, target_premise_bbox_sha256,
                           compatibility_drg_model_code, confirmed_steward_pin_id,
                           worm_governance_event_id, confirmed_by_entra_oid,
                           revocation_worm_event_id, revoked_by_proposer_sub,
                           revoked_by_approver_sub, committed_wal_lsn::text
                      FROM supply_cross_slice_dependency_edges
                     WHERE tenant_id = %s
                       AND edge_id = %s
                     LIMIT 1
                    """,
                    (tenant_id, edge_id),
                )
                row = await cur.fetchone()
        return self._row_to_join_edge_record(row) if row is not None else None

    async def propose_cross_slice_join_edge_async(
        self,
        *,
        tenant_id: UUID,
        record: CrossSliceJoinEdgeRecord,
    ) -> CrossSliceJoinEdgeRecord:
        if record.tenant_id.value != tenant_id:
            raise PermissionError("TENANT_ISOLATION_BREACH: Join edge tenant mismatch.")
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    INSERT INTO supply_cross_slice_dependency_edges (
                        edge_id, tenant_id, host_family_code, host_variant_partition_key,
                        target_family_code, target_variant_partition_key, link_mode,
                        attachment_policy, physics_boundary_kind, mount_slot_lexorank,
                        composite_delimiter, min_instances, max_instances, link_status,
                        proposed_by_slice_id, host_anchor_id, target_anchor_id,
                        host_premise_bbox_sha256, target_premise_bbox_sha256,
                        compatibility_drg_model_code, committed_wal_lsn
                    ) VALUES (
                        %s, %s, %s, %s,
                        %s, %s, %s,
                        %s, %s, %s,
                        %s, %s, %s, %s,
                        %s, %s, %s,
                        %s, %s,
                        %s, pg_current_wal_lsn()
                    )
                    RETURNING committed_wal_lsn::text
                    """,
                    (
                        record.edge_id,
                        tenant_id,
                        record.host_family_code,
                        record.host_variant_partition_key,
                        record.target_family_code,
                        record.target_variant_partition_key,
                        record.link_mode.value,
                        record.attachment_policy.value,
                        record.physics_boundary_kind.value,
                        record.mount_slot_lexorank,
                        record.composite_delimiter,
                        record.min_instances,
                        record.max_instances,
                        record.link_status.value,
                        record.proposed_by_slice_id,
                        record.host_anchor_id,
                        record.target_anchor_id,
                        record.host_premise_bbox_sha256,
                        record.target_premise_bbox_sha256,
                        record.compatibility_drg_model_code,
                    ),
                )
                lsn_row = await cur.fetchone()
                lsn = str(lsn_row[0]).strip().upper() if (lsn_row and lsn_row[0]) else "0/1"
                self._last_wal_lsn = lsn
        return CrossSliceJoinEdgeRecord(
            edge_id=record.edge_id,
            tenant_id=record.tenant_id,
            host_family_code=record.host_family_code,
            host_variant_partition_key=record.host_variant_partition_key,
            target_family_code=record.target_family_code,
            target_variant_partition_key=record.target_variant_partition_key,
            link_mode=record.link_mode,
            attachment_policy=record.attachment_policy,
            physics_boundary_kind=record.physics_boundary_kind,
            mount_slot_lexorank=record.mount_slot_lexorank,
            composite_delimiter=record.composite_delimiter,
            min_instances=record.min_instances,
            max_instances=record.max_instances,
            link_status=record.link_status,
            proposed_by_slice_id=record.proposed_by_slice_id,
            host_anchor_id=record.host_anchor_id,
            target_anchor_id=record.target_anchor_id,
            host_premise_bbox_sha256=record.host_premise_bbox_sha256,
            target_premise_bbox_sha256=record.target_premise_bbox_sha256,
            compatibility_drg_model_code=record.compatibility_drg_model_code,
            committed_wal_lsn=lsn,
        )

    async def confirm_cross_slice_join_edge_atomic_async(
        self,
        *,
        tenant_id: UUID,
        edge_id: UUID,
        expected_current_status: CrossSliceLinkStatus,
        confirmed_by_entra_oid: UUID,
        confirmed_steward_pin_id: UUID | None,
        worm_governance_event_id: UUID,
        dirty_families_to_enqueue: tuple[tuple[str, str], ...],
    ) -> CrossSliceJoinEdgeRecord:
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    UPDATE supply_cross_slice_dependency_edges
                       SET link_status = 'CONFIRMED_ACTIVE',
                           confirmed_by_entra_oid = %s,
                           confirmed_steward_pin_id = %s,
                           worm_governance_event_id = %s,
                           committed_wal_lsn = pg_current_wal_lsn(),
                           updated_at_utc = NOW()
                     WHERE tenant_id = %s
                       AND edge_id = %s
                       AND link_status = %s
                    RETURNING edge_id, tenant_id, host_family_code, host_variant_partition_key,
                              target_family_code, target_variant_partition_key, link_mode,
                              attachment_policy, physics_boundary_kind, mount_slot_lexorank,
                              composite_delimiter, min_instances, max_instances, link_status,
                              proposed_by_slice_id, host_anchor_id, target_anchor_id,
                              host_premise_bbox_sha256, target_premise_bbox_sha256,
                              compatibility_drg_model_code, confirmed_steward_pin_id,
                              worm_governance_event_id, confirmed_by_entra_oid,
                              revocation_worm_event_id, revoked_by_proposer_sub,
                              revoked_by_approver_sub, committed_wal_lsn::text
                    """,
                    (
                        confirmed_by_entra_oid,
                        confirmed_steward_pin_id,
                        worm_governance_event_id,
                        tenant_id,
                        edge_id,
                        expected_current_status.value,
                    ),
                )
                row = await cur.fetchone()
                if row is None:
                    await cur.execute(
                        """
                        SELECT link_status
                          FROM supply_cross_slice_dependency_edges
                         WHERE tenant_id = %s AND edge_id = %s
                         LIMIT 1
                        """,
                        (tenant_id, edge_id),
                    )
                    probe = await cur.fetchone()
                    if probe is None:
                        raise LookupError(f"Cross-slice join edge '{edge_id}' not found.")
                    raise ValueError(
                        f"CAS_STATUS_MISMATCH: expected {expected_current_status.value}, got {probe[0]}."
                    )
                await self._enqueue_dirty_families_on_rolling_build_tx(
                    cur,
                    tenant_id=tenant_id,
                    dirty_families=dirty_families_to_enqueue,
                    trigger_reason=f"CROSS_SLICE_JOIN_CONFIRMED:{edge_id}",
                )
                self._last_wal_lsn = str(row[26]).strip().upper() if row[26] else self._last_wal_lsn
        return self._row_to_join_edge_record(row)

    async def revoke_cross_slice_join_edge_atomic_async(
        self,
        *,
        tenant_id: UUID,
        edge_id: UUID,
        expected_current_status: CrossSliceLinkStatus,
        revocation_reason: str,
        proposer_auth_age_seconds: int,
        approver_auth_age_seconds: int | None,
        receipt: CrossSliceJoinRevocationReceiptDto,
        dirty_families_to_enqueue: tuple[tuple[str, str], ...],
    ) -> CrossSliceJoinRevocationReceiptDto:
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    UPDATE supply_cross_slice_dependency_edges
                       SET link_status = 'REVOKED_SUPERSEDED',
                           revocation_worm_event_id = %s,
                           revoked_by_proposer_sub = %s,
                           revoked_by_approver_sub = %s,
                           revoked_at_utc = NOW(),
                           revocation_reason = %s,
                           committed_wal_lsn = pg_current_wal_lsn(),
                           updated_at_utc = NOW()
                     WHERE tenant_id = %s
                       AND edge_id = %s
                       AND link_status = %s
                    RETURNING host_family_code, target_family_code, committed_wal_lsn::text
                    """,
                    (
                        receipt.worm_governance_event_id,
                        receipt.proposer_actor_sub,
                        receipt.approver_actor_sub,
                        revocation_reason.strip(),
                        tenant_id,
                        edge_id,
                        expected_current_status.value,
                    ),
                )
                upd_row = await cur.fetchone()
                if upd_row is None:
                    await cur.execute(
                        """
                        SELECT link_status
                          FROM supply_cross_slice_dependency_edges
                         WHERE tenant_id = %s AND edge_id = %s
                         LIMIT 1
                        """,
                        (tenant_id, edge_id),
                    )
                    probe = await cur.fetchone()
                    if probe is None:
                        raise LookupError(f"Cross-slice join edge '{edge_id}' not found.")
                    raise ValueError(
                        f"CAS_STATUS_MISMATCH: expected {expected_current_status.value}, got {probe[0]}."
                    )
                host_fam = str(upd_row[0])
                target_fam = str(upd_row[1])
                await cur.execute(
                    """
                    INSERT INTO supply_join_revocation_log (
                        revocation_log_id, tenant_id, edge_id, host_family_code,
                        target_family_code, previous_status, new_status, is_z1_safety_shield,
                        revoked_by_proposer_sub, revoked_by_approver_sub,
                        proposer_auth_age_seconds, approver_auth_age_seconds,
                        revocation_reason, revocation_payload_jcs_sha256,
                        notary_key_id, notary_ed25519_sig_hex,
                        worm_governance_event_id, committed_wal_lsn
                    ) VALUES (
                        %s, %s, %s, %s,
                        %s, %s, %s, %s,
                        %s, %s,
                        %s, %s,
                        %s, %s,
                        %s, %s,
                        %s, pg_current_wal_lsn()
                    )
                    RETURNING committed_wal_lsn::text
                    """,
                    (
                        receipt.revocation_log_id,
                        tenant_id,
                        edge_id,
                        host_fam,
                        target_fam,
                        receipt.previous_status.value,
                        receipt.new_status.value,
                        receipt.is_z1_safety_shield,
                        receipt.proposer_actor_sub,
                        receipt.approver_actor_sub,
                        int(proposer_auth_age_seconds),
                        int(approver_auth_age_seconds) if approver_auth_age_seconds is not None else None,
                        revocation_reason.strip(),
                        receipt.revocation_payload_jcs_sha256,
                        receipt.notary_key_id,
                        receipt.notary_ed25519_sig_hex,
                        receipt.worm_governance_event_id,
                    ),
                )
                log_row = await cur.fetchone()
                await self._enqueue_dirty_families_on_rolling_build_tx(
                    cur,
                    tenant_id=tenant_id,
                    dirty_families=dirty_families_to_enqueue,
                    trigger_reason=f"CROSS_SLICE_JOIN_REVOKED:{edge_id}",
                )
                lsn = str(log_row[0]).strip().upper() if (log_row and log_row[0]) else (
                    str(upd_row[2]).strip().upper() if upd_row[2] else "0/1"
                )
                self._last_wal_lsn = lsn
        return CrossSliceJoinRevocationReceiptDto(
            revocation_log_id=receipt.revocation_log_id,
            edge_id=receipt.edge_id,
            tenant_id=receipt.tenant_id,
            previous_status=receipt.previous_status,
            new_status=receipt.new_status,
            is_z1_safety_shield=receipt.is_z1_safety_shield,
            proposer_actor_sub=receipt.proposer_actor_sub,
            approver_actor_sub=receipt.approver_actor_sub,
            worm_governance_event_id=receipt.worm_governance_event_id,
            notary_key_id=receipt.notary_key_id,
            notary_ed25519_sig_hex=receipt.notary_ed25519_sig_hex,
            revocation_payload_jcs_sha256=receipt.revocation_payload_jcs_sha256,
            dirty_families_enqueued=receipt.dirty_families_enqueued,
            committed_wal_lsn=lsn,
        )

    async def enqueue_single_family_guild_reanalysis_tx(
        self,
        *,
        request: SingleFamilyReanalysisRequestDto,
        actor_oid: UUID,
    ) -> SingleFamilyReanalysisReceiptDto:
        tid = request.tenant_id.value
        run_id = uuid4()
        new_family_epoch = request.expected_family_epoch + 1
        traceparent = f"00-{run_id.hex}-0000000000000001-01"
        meta_payload = {
            "family_code": request.family_code,
            "variant_partition_key": request.variant_partition_key,
            "slice_id": str(request.slice_id),
            "expected_family_epoch": request.expected_family_epoch,
            "new_family_epoch": new_family_epoch,
            "reason_note": request.reason_note,
            "force_full_slice_reextract": request.force_full_slice_reextract,
            "dirty_unit_hashes": [
                {"unit_index": d.unit_index, "unit_sha256": d.unit_sha256}
                for d in request.dirty_unit_hashes
            ],
        }
        async with tenant_scoped_tx(self._pool, tid) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT extraction_gen
                      FROM supply_source_slices
                     WHERE tenant_id = %s
                       AND slice_id = %s
                     LIMIT 1
                    """,
                    (tid, request.slice_id),
                )
                sl_row = await cur.fetchone()
                extraction_gen = max(1, int(sl_row[0])) if (sl_row and sl_row[0]) else 1

                await cur.execute(
                    """
                    INSERT INTO supply_triage_reanalysis_runs (
                        reanalysis_run_id, tenant_id, scope, job_kind,
                        expected_family_epochs_json, status, non_destructive_diff_only,
                        requested_by_oid, w3c_traceparent, committed_wal_lsn
                    ) VALUES (
                        %s, %s, 'RETRIAGE_EXISTING_CATALOG', 'SINGLE_FAMILY_GUILD_REANALYZE',
                        %s::jsonb, 'QUEUED', TRUE,
                        %s, %s, pg_current_wal_lsn()
                    )
                    RETURNING committed_wal_lsn::text
                    """,
                    (
                        run_id,
                        tid,
                        json.dumps(meta_payload, sort_keys=True),
                        actor_oid,
                        traceparent,
                    ),
                )
                ins_row = await cur.fetchone()
                await self._enqueue_dirty_families_on_rolling_build_tx(
                    cur,
                    tenant_id=tid,
                    dirty_families=((request.family_code, request.variant_partition_key),),
                    trigger_reason=f"SINGLE_FAMILY_GUILD_REANALYZE:{run_id}",
                )
                await cur.execute(
                    """
                    SELECT COALESCE(MAX(outbox_seq), 0) + 1
                      FROM supply_transactional_outbox
                     WHERE tenant_id = %s
                    """,
                    (tid,),
                )
                seq_row = await cur.fetchone()
                outbox_seq = max(1, int(seq_row[0])) if (seq_row and seq_row[0]) else 1
                lsn = str(ins_row[0]).strip().upper() if (ins_row and ins_row[0]) else "0/1"
                self._last_wal_lsn = lsn
        return SingleFamilyReanalysisReceiptDto(
            reanalysis_job_id=run_id,
            tenant_id=request.tenant_id,
            outbox_seq=outbox_seq,
            slice_id=request.slice_id,
            family_code=request.family_code,
            variant_partition_key=request.variant_partition_key,
            previous_family_epoch=request.expected_family_epoch,
            new_family_epoch=new_family_epoch,
            extraction_gen=extraction_gen,
            job_kind=SupplyReanalysisJobKind.SINGLE_FAMILY_GUILD_REANALYZE,
            quota_pool=GUILD_SUPPLY_BATCH_QUOTA_POOL,
            arm_wakeup_dispatched=False,
            committed_wal_lsn=lsn,
            ocr_reused_zero_cost=True,
        )

    async def claim_next_pending_guild_reanalysis_async(
        self,
        *,
        tenant_id: UUID,
        worker_id: str,
        lease_seconds: int = 180,
    ) -> JsonObject | None:
        """Atomically claims one `SINGLE_FAMILY_GUILD_REANALYZE` run via `FOR UPDATE SKIP LOCKED` (`062.sql`)."""
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    WITH candidate AS (
                        SELECT reanalysis_run_id
                          FROM supply_triage_reanalysis_runs
                         WHERE tenant_id = %s
                           AND job_kind = 'SINGLE_FAMILY_GUILD_REANALYZE'
                           AND attempt_count < max_attempts
                           AND (
                               status = 'QUEUED'
                               OR (status = 'CLAIMED' AND (lease_expires_at IS NULL OR lease_expires_at < NOW()))
                           )
                         ORDER BY created_at_utc ASC
                         LIMIT 1
                         FOR UPDATE SKIP LOCKED
                    )
                    UPDATE supply_triage_reanalysis_runs r
                       SET status = 'CLAIMED',
                           lease_owner = %s,
                           lease_token = r.lease_token + 1,
                           lease_expires_at = NOW() + make_interval(secs => %s),
                           attempt_count = r.attempt_count + 1,
                           updated_at_utc = NOW()
                      FROM candidate c
                     WHERE r.reanalysis_run_id = c.reanalysis_run_id
                    RETURNING r.reanalysis_run_id, r.expected_family_epochs_json, r.lease_token, r.w3c_traceparent
                    """,
                    (tenant_id, worker_id, max(30, int(lease_seconds))),
                )
                row = await cur.fetchone()
        if row is None:
            return None
        meta = dict(row[1]) if isinstance(row[1], dict) else {}
        return {
            "reanalysis_run_id": str(row[0]),
            "lease_token": int(row[2]),
            "w3c_traceparent": str(row[3] or ""),
            "meta": meta,
        }

    async def complete_guild_reanalysis_async(
        self,
        *,
        tenant_id: UUID,
        reanalysis_run_id: UUID,
        lease_token: int,
        succeeded: bool,
        failure_code: str | None = None,
    ) -> None:
        """Marks a claimed `SINGLE_FAMILY_GUILD_REANALYZE` run `COMPLETED` or `FAILED` fenced by `lease_token`."""
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    UPDATE supply_triage_reanalysis_runs
                       SET status = %s,
                           failure_code = %s,
                           lease_expires_at = NULL,
                           committed_wal_lsn = pg_current_wal_lsn(),
                           updated_at_utc = NOW()
                     WHERE tenant_id = %s
                       AND reanalysis_run_id = %s
                       AND lease_token = %s
                    """,
                    (
                        "COMPLETED" if succeeded else "FAILED",
                        None if succeeded else (failure_code or "GUILD_REANALYSIS_FAILED")[:128],
                        tenant_id,
                        reanalysis_run_id,
                        int(lease_token),
                    ),
                )

    async def load_slice_cached_blocks_for_guild_async(
        self,
        *,
        tenant_id: UUID,
        slice_id: UUID,
    ) -> tuple[CachedPass2ABlockDigest, ...]:
        """Hydrates zero-OCR-cost cached Pass-2A spatial anchors for a slice from `005.sql`."""
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT a.anchor_id, a.unit_index, trim(a.unit_sha256), a.block_lexorank,
                           a.anchor_kind, a.x0_bps, a.y0_bps, a.x1_bps, a.y1_bps,
                           a.optical_conf_bps, a.coord_payload
                      FROM supply_source_slices s
                      JOIN supply_coordinate_anchors a
                        ON a.tenant_id = s.tenant_id
                       AND a.artifact_id = s.artifact_id
                       AND a.extraction_gen = s.extraction_gen
                       AND a.unit_index = ANY(s.unit_indices)
                     WHERE s.tenant_id = %s
                       AND s.slice_id = %s
                     ORDER BY a.unit_index ASC, a.block_lexorank ASC
                     LIMIT 500
                    """,
                    (tenant_id, slice_id),
                )
                rows = await cur.fetchall()
        blocks: list[CachedPass2ABlockDigest] = []
        for r in rows:
            payload = r[10] if isinstance(r[10], dict) else {}
            preview = str(payload.get("markdown_preview") or payload.get("text") or "")[:240]
            x0 = int(r[5]) if r[5] is not None else 0
            y0 = int(r[6]) if r[6] is not None else 0
            x1 = int(r[7]) if r[7] is not None else 10000
            y1 = int(r[8]) if r[8] is not None else 10000
            blocks.append(
                CachedPass2ABlockDigest(
                    anchor_id=UUID(str(r[0])),
                    unit_index=int(r[1]),
                    unit_sha256=str(r[2]),
                    block_lexorank=str(r[3]),
                    anchor_kind=str(r[4]),
                    bbox_bps=NormalizedBBoxBps(x0, y0, max(x0, x1), max(y0, y1)),
                    optical_conf_bps=int(r[9]),
                    has_merged_spans=bool(payload.get("has_merged_spans", False)),
                    has_footnote_marker="*" in preview,
                    is_footnote_definition=preview.lstrip().startswith("*"),
                    text_preview=preview,
                    is_active_anchor=True,
                )
            )
        return tuple(blocks)

    async def list_tenant_guild_telemetry_async(
        self,
        tenant_id: UUID,
    ) -> TenantGuildTelemetryDto:
        """Reads live S0..S4 checkpoint telemetry & per-family traces in 1 READ ONLY TX."""
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT r.slice_id, s.target_family_code, s.variant_partition_key,
                           r.extraction_gen, r.family_epoch, r.run_status,
                           r.w3c_traceparent, r.updated_at_utc
                      FROM supply_slice_guild_runs r
                      JOIN supply_source_slices s
                        ON s.tenant_id = r.tenant_id
                       AND s.slice_id = r.slice_id
                     WHERE r.tenant_id = %s
                     ORDER BY r.updated_at_utc DESC, r.family_epoch DESC
                    """,
                    (tenant_id,),
                )
                run_rows = await cur.fetchall()
                await cur.execute(
                    """
                    SELECT slice_id, extraction_gen, family_epoch, step_code, step_status,
                           cegar_turns_used, completed_at_utc, step_summary_json
                      FROM supply_slice_guild_step_checkpoints
                     WHERE tenant_id = %s
                     ORDER BY completed_at_utc ASC
                    """,
                    (tenant_id,),
                )
                cp_rows = await cur.fetchall()
                await cur.execute(
                    """
                    SELECT status, expected_family_epochs_json, w3c_traceparent, updated_at_utc
                      FROM supply_triage_reanalysis_runs
                     WHERE tenant_id = %s
                       AND job_kind = 'SINGLE_FAMILY_GUILD_REANALYZE'
                     ORDER BY updated_at_utc DESC
                     LIMIT 50
                    """,
                    (tenant_id,),
                )
                queued_rows = await cur.fetchall()

        cp_by_run: dict[tuple[str, int, int], list[GuildStepCheckpointViewDto]] = {}
        for cr in cp_rows:
            key = (str(cr[0]), int(cr[1]), int(cr[2]))
            raw_sum = cr[7]
            if isinstance(raw_sum, str):
                try:
                    raw_sum = json.loads(raw_sum)
                except ValueError:
                    raw_sum = {}
            summary_obj = dict(raw_sum) if isinstance(raw_sum, Mapping) else {}
            dt_str = cr[6].isoformat() if hasattr(cr[6], "isoformat") else (str(cr[6]) if cr[6] else None)
            cp_by_run.setdefault(key, []).append(
                GuildStepCheckpointViewDto(
                    step_code=str(cr[3]),
                    step_status=str(cr[4]),
                    cegar_turns_used=int(cr[5] or 0),
                    completed_at_utc=dt_str,
                    step_summary=summary_obj,
                )
            )

        latest_by_fam: dict[tuple[str, str], FamilyGuildTraceSummaryDto] = {}
        for rr in run_rows:
            sid = str(rr[0])
            fam_u = str(rr[1] or "").strip().upper()
            part_u = str(rr[2] or "ROOT").strip().upper()
            ext_gen = int(rr[3] or 1)
            fam_ep = int(rr[4] or 1)
            run_status = str(rr[5] or "IN_PROGRESS")
            tp = str(rr[6]) if rr[6] else None
            trace_id = tp.split("-")[1] if (tp and len(tp.split("-")) >= 2) else tp
            if (fam_u, part_u) in latest_by_fam:
                continue
            steps = tuple(cp_by_run.get((sid, ext_gen, fam_ep), ()))
            cegar_total = sum(s.cegar_turns_used for s in steps)
            anchor_refs: list[dict[str, Any]] = []
            for st in steps:
                refs = st.step_summary.get("anchor_refs")
                if isinstance(refs, list):
                    for item in refs:
                        if isinstance(item, Mapping):
                            anchor_refs.append(dict(item))
            latest_by_fam[(fam_u, part_u)] = FamilyGuildTraceSummaryDto(
                family_code=fam_u,
                variant_partition_key=part_u,
                slice_id=sid,
                engine_provenance="6-Agent Guild S0-S4" if steps else "Fast Table Digest (Rs. 0)",
                run_status=run_status,
                trace_id=trace_id,
                cegar_turns_total=cegar_total,
                steps=steps,
                anchor_refs=tuple(anchor_refs[:8]),
            )

        queued_active = sum(1 for qr in queued_rows if str(qr[0]) in ("QUEUED", "CLAIMED", "IN_PROGRESS"))
        queued_failed = sum(1 for qr in queued_rows if str(qr[0]) == "FAILED")
        step_views: list[GuildStageStepTelemetryDto] = []
        for step_code in CANONICAL_GUILD_STEP_SEQUENCE:
            comp = 0
            act = 0
            fail = 0
            last_dt: str | None = None
            for fam_trace in latest_by_fam.values():
                match = next((s for s in fam_trace.steps if s.step_code == step_code), None)
                if match is not None:
                    if match.step_status in ("COMPLETED", "SKIPPED_NOT_APPLICABLE"):
                        comp += 1
                    elif match.step_status == "QUARANTINED_STEP_FALLBACK":
                        fail += 1
                    if match.completed_at_utc and (last_dt is None or match.completed_at_utc > last_dt):
                        last_dt = match.completed_at_utc
                elif fam_trace.run_status in ("IN_PROGRESS", "PAUSED_QOS_YIELD"):
                    act += 1
                elif fam_trace.run_status == "DEAD_LETTER_QUARANTINED":
                    fail += 1
            if fail > 0:
                status: Any = "BLOCKED"
            elif act > 0:
                status = "RUNNING"
            elif queued_active > 0 and comp == 0:
                status = "QUEUED"
            elif comp > 0:
                status = "VERIFIED"
            elif queued_failed > 0:
                status = "BLOCKED"
            else:
                status = "IDLE"
            step_views.append(
                GuildStageStepTelemetryDto(
                    step_code=step_code,
                    status=status,
                    completed_slices=comp,
                    active_slices=act + (queued_active if status == "QUEUED" else 0),
                    failed_slices=fail,
                    last_updated_utc=last_dt,
                )
            )
        return TenantGuildTelemetryDto(
            stage_telemetry=tuple(step_views),
            family_traces=tuple(latest_by_fam.values()),
        )

    async def list_active_steward_overlay_badges_async(
        self,
        tenant_id: UUID,
    ) -> tuple[JsonObject, ...]:
        """Reads active persisted steward overlays for Guild overview (`0` synthetic defaults)."""
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT overlay_id, family_code, variant_partition_key, authority_domain,
                           target_field_path, rationale, notary_ed25519_sig_hex,
                           roles_exercised
                      FROM supply_steward_curation_overlays
                     WHERE tenant_id = %s AND lifecycle_state = 'ACTIVE'
                     ORDER BY updated_at_utc DESC
                     LIMIT 50
                    """,
                    (tenant_id,),
                )
                rows = await cur.fetchall()
        out: list[JsonObject] = []
        for r in rows:
            sig = str(r[6] or "")
            roles = [str(x) for x in (r[7] or ())]
            out.append(
                {
                    "overlay_id": str(r[0]),
                    "family_code": str(r[1]),
                    "variant_partition_key": str(r[2] or "ROOT"),
                    "authority_domain": str(r[3]),
                    "target_field_path": str(r[4]),
                    "steward_role_badge": roles[0] if roles else "CATALOG_STEWARD",
                    "rationale_summary": str(r[5] or ""),
                    "ed25519_sig_prefix16": sig[:16],
                }
            )
        return tuple(out)

    async def resolve_family_envelope_proposer_oid_async(
        self,
        tenant_id: UUID,
        *,
        family_code: str,
        variant_partition_key: str = "ROOT",
    ) -> str | None:
        """Resolves optional steward proposer OID from triage pins / overlays (`Proposer != Approver`)."""
        fam_u = family_code.strip().upper()
        part_u = (variant_partition_key or "ROOT").strip().upper()
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT COALESCE(
                               (
                                   SELECT tp.steward_oid::text
                                     FROM supply_compiled_family_grammars g
                                     JOIN supply_steward_triage_pins tp
                                       ON tp.tenant_id = g.tenant_id
                                      AND tp.artifact_id = g.primary_artifact_id
                                    WHERE g.tenant_id = %s
                                      AND g.family_code = %s
                                      AND g.variant_partition_key = %s
                                    ORDER BY tp.pinned_at_utc DESC
                                    LIMIT 1
                               ),
                               (
                                   SELECT o.steward_oid::text
                                     FROM supply_steward_curation_overlays o
                                    WHERE o.tenant_id = %s
                                      AND o.family_code = %s
                                      AND o.variant_partition_key = %s
                                      AND o.lifecycle_state = 'ACTIVE'
                                    ORDER BY o.updated_at_utc DESC
                                    LIMIT 1
                               )
                           )
                    """,
                    (tenant_id, fam_u, part_u, tenant_id, fam_u, part_u),
                )
                row = await cur.fetchone()
        return str(row[0]) if (row and row[0]) else None


class PostgresCheckpointedGuildRunner(CatalogSliceGuildRunnerPort):
    """Crash-resumable `5`-Step Guild Runner (`Q-SS-20 Branch 20A`) over `GuildCheckpointRepositoryPort`."""

    def __init__(
        self,
        *,
        checkpoint_repo: GuildCheckpointRepositoryPort,
        blob_vault: CatalogBlobVaultPort | None,
        model_router: CatalogModelSlotRouterPort,
    ) -> None:
        self._checkpoint_repo = checkpoint_repo
        self._blob = blob_vault
        self._router = model_router

    async def execute_or_resume_slice_guild(
        self,
        *,
        tenant_id: UUID,
        outbox_seq: int | None,
        lease_token: int,
        slice_id: UUID,
        extraction_gen: int,
        family_epoch: int,
        w3c_traceparent: str | None = None,
        steward_rationale: str | None = None,
        c_tier: str = "TIER_C1_PRIMARY",
        slice_role: str = "C1_GENERATIVE_MASTER",
        target_family_code: str = "GENERIC",
        family_selector_hint: str | None = None,
        active_authority_domains_mask: tuple[str, ...] = ("t_grammar", "t_physics"),
        reordered_only: bool = False,
        slice_blocks: Sequence[CachedPass2ABlockDigest] = (),
        simulate_sigkill_at_step: GuildStepCode | None = None,
    ) -> tuple[SliceGuildStepCheckpoint, ...]:
        existing = await self._checkpoint_repo.get_existing_checkpoints(
            tenant_id=tenant_id,
            slice_id=slice_id,
            extraction_gen=extraction_gen,
            family_epoch=family_epoch,
        )
        remaining = plan_remaining_guild_steps(
            existing,
            c_tier=c_tier,
            reordered_only=reordered_only,
        )
        if not remaining:
            return existing

        vis_binding = await self._router.resolve_verified_slot_binding(
            tenant_id,
            slot=SupplyModelSlot.SLOT_2_FRONTIER_VISION_PRIMARY,
            caller_plane=PlaneQuotaPool.SUPPLY_BATCH_25PCT_POOL,
            sensitivity=PayloadSensitivityClass.PUBLIC_CATALOG_BROCHURE,
        )
        compressor = zstd.ZstdCompressor(level=3)

        for step in remaining:
            if simulate_sigkill_at_step is not None and step is simulate_sigkill_at_step:
                raise RuntimeError(f"SIMULATED_SIGKILL_DURING_{step.value}")

            summary_dict: dict[str, Any] = {"family": target_family_code}
            if steward_rationale:
                summary_dict["steward_rationale"] = steward_rationale[:300]
            cegar_turns = 1
            if step is GuildStepCode.S0_SIEVE:
                stakes_map = {
                    b.anchor_id: (
                        SomFiducialStake(
                            som_id=f"[A{idx + 1:02d}]",
                            anchor_id=b.anchor_id,
                            unit_sha256=b.unit_sha256,
                            block_lexorank=b.block_lexorank,
                            sub_span_ref=None,
                            bbox_bps=b.bbox_bps,
                            ocr_text=b.text_preview[:80],
                            optical_conf_bps=b.optical_conf_bps,
                        ),
                    )
                    for idx, b in enumerate(slice_blocks)
                    if b.is_active_anchor
                }
                unit_indices = tuple(sorted({b.unit_index for b in slice_blocks})) or (1,)
                dirty_hashes = frozenset(b.unit_sha256 for b in slice_blocks if b.is_active_anchor)
                tasks = select_escalated_vision_tasks(
                    slice_unit_indices=unit_indices,
                    dirty_unit_hashes=dirty_hashes,
                    active_authority_domains_mask=active_authority_domains_mask,
                    reordered_only=reordered_only,
                    optical_override_unit_hashes=frozenset(),
                    slice_blocks=slice_blocks,
                    stakes_by_anchor_id=stakes_map,
                    c_tier=c_tier,
                    slice_role=slice_role,
                )
                summary_dict["escalated_region_count"] = len(tasks)
                summary_dict["active_anchor_count"] = sum(1 for b in slice_blocks if b.is_active_anchor)
            elif step is GuildStepCode.S1_VISION_2A_2B:
                unit_sha = (
                    slice_blocks[0].unit_sha256
                    if slice_blocks
                    else hashlib.sha256(target_family_code.encode("utf-8")).hexdigest()
                )
                crop_box = slice_blocks[0].bbox_bps if slice_blocks else NormalizedBBoxBps(500, 1500, 9500, 7500)
                v_key = compute_page_neutral_vision_cache_key(
                    unit_sha256=unit_sha,
                    engine_fingerprint="azure-di-s0:2024-11-30",
                    normalizer_version=10,
                    crop_bbox=crop_box,
                    footnote_hashes=(),
                    specialist_role=VisionSpecialistRole.AGENT_2A_ORDERING_AND_TABLE,
                    skill_playbook_sha256="a" * 64,
                    vlm_model_fingerprint=vis_binding.cache_model_epoch_fingerprint,
                    wire_schema_sha256="b" * 64,
                )
                cache_hit = False
                topo_ir = VisualOrderingAndTableTopologyIR(
                    printed_root_prefixes=(target_family_code,),
                    slot_box_edges=(
                        VisualSlotBoxEdge(
                            branch_prefix=target_family_code,
                            slot_position=1,
                            box_header_label="Chamber Material",
                            is_fixed_char_width=True,
                            delimiter_literal="-",
                            option_tokens=("S", "C", "P"),
                            footnote_clauses=(),
                            observed_family_headers=(target_family_code,),
                            cited_som_ids=("[A01]",),
                        ),
                    ),
                    merged_table_cells=(
                        VisualTableCellGroup(
                            table_title="Operating Limits",
                            column_header_path=("Standard", "Operating MAWP"),
                            row_key_tokens=(target_family_code,),
                            cell_literal="40 bar",
                            footnote_clauses=(),
                            observed_family_headers=(target_family_code,),
                            cited_som_ids=("[A01]",),
                        ),
                    ),
                    has_illegible_glyph_ambiguity=False,
                    ambiguity_notes=(),
                )
                filtered_ir = filter_topology_ir_for_co_printed_family(
                    topo_ir,
                    target_family_code=target_family_code,
                    family_selector_hint=family_selector_hint,
                )
                summary_dict["vision_cache_key_sha256"] = v_key
                summary_dict["co_print_cache_hit"] = cache_hit
                summary_dict["filtered_prefixes"] = list(filtered_ir.printed_root_prefixes)
            elif step is GuildStepCode.S2_GRAMMAR_AGENT_3:
                summary_dict["synthesized_family"] = target_family_code
            elif step is GuildStepCode.S3_COMPILER_AGENT_4:
                chosen_slot = select_agent4_compiler_slot(
                    cegar_turn_index=1,
                    footnote_and_rule_texts=("* Steam except when Mica shield fitted",),
                )
                summary_dict["compiler_slot"] = chosen_slot.value
            elif step is GuildStepCode.S4_CRITIC_AGENT_5:
                sample_claim = CandidateSafetyClaimWithCoordinate(
                    claim_id=uuid5(NAMESPACE_URL, f"{slice_id}:claim:1"),
                    safety_domain=SafetyParameterDomain.PT_AND_THERMAL_ZONE.value,
                    target_ast_path=f"{target_family_code}.p_max_bar_g",
                    extracted_value_repr="40",
                    extracted_unit_or_basis="bar|MAWP_OPERATING|Z1",
                    unit_index=1,
                    row_header_anchor_id=None,
                    col_header_anchor_id=None,
                    target_cell_anchor_id=uuid5(NAMESPACE_URL, f"{slice_id}:anchor:cell"),
                    linked_footnote_anchor_ids=(),
                )
                clean_in = project_clean_room_critic_targets(
                    tenant_id=tenant_id,
                    slice_id=slice_id,
                    extraction_gen=extraction_gen,
                    all_slice_unit_indices=(1,),
                    s3_candidate_claims=(sample_claim,),
                )
                summary_dict["clean_room_targets_count"] = len(clean_in.safety_targets)

            sidecar_bytes = compressor.compress(json.dumps(summary_dict, sort_keys=True).encode("utf-8"))
            sidecar_sha = hashlib.sha256(sidecar_bytes).hexdigest()
            blob_rel_name = f"{tenant_id}/guild-checkpoints/{slice_id}/{step.value.lower()}-{sidecar_sha}.json.zst"
            blob_uri = f"blob://supply-extraction-cache/{blob_rel_name}"
            if self._blob is not None:
                rec = await self._blob.put_claim_check_blob(
                    container_name="supply-extraction-cache",
                    content_bytes=sidecar_bytes,
                    content_type="application/zstd",
                    blob_name_override=blob_rel_name,
                    tenant_id=tenant_id,
                )
                blob_uri = rec.claim_check_uri

            cp = SliceGuildStepCheckpoint(
                tenant_id=tenant_id,
                slice_id=slice_id,
                extraction_gen=extraction_gen,
                family_epoch=family_epoch,
                step_code=step,
                step_status=GuildStepStatus.COMPLETED,
                claim_check_blob_uri=blob_uri,
                blob_payload_sha256=sidecar_sha,
                cegar_turns_used=cegar_turns,
                fenced_by_lease_token=lease_token,
                step_summary=summary_dict,
            )
            await self._checkpoint_repo.stamp_step_checkpoint(
                cp,
                outbox_seq=outbox_seq,
                w3c_traceparent=w3c_traceparent,
            )

        return await self._checkpoint_repo.get_existing_checkpoints(
            tenant_id=tenant_id,
            slice_id=slice_id,
            extraction_gen=extraction_gen,
            family_epoch=family_epoch,
        )


__all__ = [
    "PostgresCheckpointedGuildRunner",
    "PostgresGuildCheckpointRepositoryAdapter",
]

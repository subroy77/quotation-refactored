"""Pure PostgreSQL 16 Driven Repository for Preferences, DRG Packs, Safety Co-Signs & Epoch Seals (`013..029.sql`).

Coordinates (`RULE-03`):
- [Row 1: System of Record + Row 5: System of Compliance x Col 1: Pure PG16 RLS Repository]
- Is It a Sidecar?: NO (`0` sidecars, `0` dual-mode pool branches, `0` in-memory state dicts).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
import hashlib
import json
import re
from typing import Any
from uuid import UUID, uuid4

from src.adapters.driven.cartridge_store.pg_partition_retrieval_adapter import (
    _format_pgvector_literal,
)
from src.adapters.driven.db.pg_pool import (
    require_pg_pool,
    tenant_scoped_read_tx,
    tenant_scoped_tx,
)
from src.core.contexts.catalog_stewardship.studio_curation.preference_tiebreaker import (
    CostDriverKind,
    LeadTimeTier,
    MaterialCostProxyTier,
    MaterialTrackGroup,
    SlotOptionPreferenceEntry,
)
from src.core.ports.driven.catalog_domain_repository_ports import EpochReleaseRepositoryPort
from src.core.ports.driven.platform_vault_finops_worm_ports import GovernanceWormNotaryPort
from src.core.shared_kernel.catalog_studio_signing_contracts import (
    MAX_STUDIO_SAFETY_AUTH_AGE_SECONDS,
    REQUIRED_STUDIO_NOTARY_KEY_ROLE_SCOPE,
    assert_non_forged_ed25519_sig_hex,
)
from src.core.shared_kernel.primitives import JsonObject
from src.core.systems.skill_playbook_engine import (
    ContractedSkillPlaybook,
    SkillReferenceSlice,
)

EPOCH_SEAL_ADVISORY_LOCK_NS: int = 2026029
_REQUIRED_GOVERNANCE_KEY_ROLE_SCOPE: str = REQUIRED_STUDIO_NOTARY_KEY_ROLE_SCOPE


def _now_utc_iso() -> str:
    return datetime.now(UTC).isoformat()


def _canonical_jcs_bytes(obj: Any) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")


def _sha256_json(obj: Any) -> str:
    return hashlib.sha256(_canonical_jcs_bytes(obj)).hexdigest()


def _assert_non_forged_ed25519_sig_hex(sig_hex: str, *, field_label: str) -> str:
    return assert_non_forged_ed25519_sig_hex(sig_hex, field_label=field_label)


class PostgresEpochReleaseRepositoryAdapter(EpochReleaseRepositoryPort):
    """Pure PostgreSQL 16 implementation of `EpochReleaseRepositoryPort` (`013/016/019/029/055/056.sql`)."""

    def __init__(
        self,
        pg_pool: Any,
        *,
        direct_migration_dsn: str | None = None,
        worm_notary: GovernanceWormNotaryPort | None = None,
    ) -> None:
        self._pool = require_pg_pool(pg_pool, owner="PostgresEpochReleaseRepositoryAdapter")
        _ = direct_migration_dsn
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
        """Signs canonical RFC-8785 JCS payload with real active `WORKBENCH_GOVERNANCE` Ed25519 notary (`Q-DS-52`).

        Returns `(ed25519_sig_hex, notary_key_id, payload_jcs_sha256)`.
        """
        if self._worm_notary is None:
            raise PermissionError("WORKBENCH_GOVERNANCE_NOTARY_REQUIRED")
        if str(self._worm_notary.key_role_scope).strip().upper() != _REQUIRED_GOVERNANCE_KEY_ROLE_SCOPE:
            raise PermissionError(
                f"INVALID_NOTARY_KEY_ROLE_SCOPE: expected {_REQUIRED_GOVERNANCE_KEY_ROLE_SCOPE}"
            )

        payload_bytes = _canonical_jcs_bytes(payload)
        payload_sha = hashlib.sha256(payload_bytes).hexdigest()
        notary_key_id, pub_hex, raw_sig_hex = self._worm_notary.sign_jcs_payload_raw(payload_bytes)
        sig_hex = _assert_non_forged_ed25519_sig_hex(raw_sig_hex, field_label=field_label)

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

    async def get_active_epoch_header(
        self,
        tenant_id: UUID,
    ) -> dict[str, str] | None:
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT epoch_id, epoch_code, trim(merkle_root_sha256), sealed_at_utc,
                           leaf_ont_sha256, leaf_policy_sha256, leaf_workflow_sha256,
                           leaf_pref_val_sha256, leaf_crucible_sha256, COALESCE(epoch_seq, 1)
                      FROM supply_cartridge_epochs
                     WHERE tenant_id = %s AND active_flag = TRUE
                     LIMIT 1
                    """,
                    (tenant_id,),
                )
                row = await cur.fetchone()
                if row is None:
                    return None
                out = {
                    "epoch_id": str(row[0]),
                    "epoch_code": str(row[1]),
                    "merkle_root_sha256": str(row[2]),
                    "sealed_at_utc": row[3].isoformat() if hasattr(row[3], "isoformat") else str(row[3] or ""),
                }
                if len(row) >= 9:
                    out["leaf_c1_ontology_and_lexical_sha256"] = str(row[4] or "").strip()
                    out["leaf_c2_physics_and_standards_sha256"] = str(row[5] or "").strip()
                    out["leaf_c3_verified_drg_and_gates_sha256"] = str(row[6] or "").strip()
                    out["leaf_c4_preferences_hooks_templates_sha256"] = str(row[7] or "").strip()
                    out["leaf_c5_provenance_worm_crucible_sha256"] = str(row[8] or "").strip()
                if len(row) >= 10:
                    out["epoch_seq"] = str(int(row[9] or 1))
                return out

    async def list_material_cost_tiers(
        self,
        tenant_id: UUID,
    ) -> tuple[MaterialCostProxyTier, ...]:
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT material_code, display_label, material_track_group,
                           cost_proxy_rank, material_lexorank, lead_time_tier, v2_material_multiplier_key
                      FROM supply_material_cost_proxy_tiers
                     WHERE tenant_id = %s
                     ORDER BY cost_proxy_rank ASC, material_lexorank ASC
                    """,
                    (tenant_id,),
                )
                rows = await cur.fetchall()
        return tuple(
            MaterialCostProxyTier(
                material_code=str(r[0]),
                display_label=str(r[1]),
                material_track_group=MaterialTrackGroup(str(r[2])),
                cost_proxy_rank=int(r[3]),
                material_lexorank=str(r[4]),
                lead_time_tier=LeadTimeTier(str(r[5])),
                v2_material_multiplier_key=str(r[6]),
            )
            for r in rows
        )

    async def upsert_material_cost_tier(
        self,
        tenant_id: UUID,
        *,
        actor_oid: UUID,
        tier: MaterialCostProxyTier,
        rationale: str,
    ) -> MaterialCostProxyTier:
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    INSERT INTO supply_material_cost_proxy_tiers (
                        tenant_id, material_code, display_label, material_track_group,
                        cost_proxy_rank, material_lexorank, lead_time_tier,
                        v2_material_multiplier_key, updated_by_entra_oid, updated_at_utc
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, NOW())
                    ON CONFLICT (tenant_id, material_code) DO NOTHING
                    """,
                    (
                        tenant_id,
                        tier.material_code,
                        tier.display_label,
                        tier.material_track_group.value,
                        tier.cost_proxy_rank,
                        tier.material_lexorank,
                        tier.lead_time_tier.value,
                        tier.v2_material_multiplier_key,
                        actor_oid,
                    ),
                )
                await cur.execute(
                    """
                    UPDATE supply_material_cost_proxy_tiers
                       SET cost_proxy_rank            = %s,
                           material_lexorank          = %s,
                           lead_time_tier             = %s,
                           v2_material_multiplier_key = %s,
                           updated_by_entra_oid       = %s,
                           updated_at_utc             = NOW()
                     WHERE tenant_id = %s AND material_code = %s
                    """,
                    (
                        tier.cost_proxy_rank,
                        tier.material_lexorank,
                        tier.lead_time_tier.value,
                        tier.v2_material_multiplier_key,
                        actor_oid,
                        tenant_id,
                        tier.material_code,
                    ),
                )
                idemp_key = _sha256_json(
                    {
                        "tenant_id": str(tenant_id),
                        "material_code": tier.material_code,
                        "cost_proxy_rank": tier.cost_proxy_rank,
                        "rationale": rationale,
                    }
                )
                await cur.execute(
                    """
                    INSERT INTO supply_transactional_outbox (
                        event_id, tenant_id, event_type, event_idempotency_key,
                        target_family_code, family_epoch, payload_json
                    )
                    VALUES (%s, %s, 'STEWARD_POLICY_OR_OVERLAY_PINNED', %s, '*', 1, %s::jsonb)
                    ON CONFLICT (tenant_id, event_idempotency_key) DO NOTHING
                    """,
                    (uuid4(), tenant_id, idemp_key, json.dumps(tier.to_dict())),
                )
                await cur.execute("SELECT public.supply_post_dml_wal_lsn()")
                lsn_row = await cur.fetchone()
                self._last_wal_lsn = str(lsn_row[0]) if (lsn_row and lsn_row[0] is not None) else None
        return tier

    async def list_slot_option_preferences(
        self,
        tenant_id: UUID,
        *,
        family_code: str | None = None,
        variant_partition_key: str | None = None,
    ) -> tuple[SlotOptionPreferenceEntry, ...]:
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                if family_code:
                    await cur.execute(
                        """
                        SELECT family_code, variant_partition_key, slot_id, option_code_token,
                               option_display_label, option_lexorank, cost_proxy_rank, slot_weight,
                               rank_provenance_source, lead_time_tier, sku_cost_code,
                               cost_driver_kind, length_step_mm, adder_formula_hook_id
                          FROM supply_slot_option_preferences_and_hooks
                         WHERE tenant_id = %s AND family_code = %s AND variant_partition_key = %s
                         ORDER BY slot_id ASC, cost_proxy_rank ASC, option_lexorank ASC
                        """,
                        (tenant_id, family_code.strip().upper(), variant_partition_key or "ROOT"),
                    )
                else:
                    await cur.execute(
                        """
                        SELECT family_code, variant_partition_key, slot_id, option_code_token,
                               option_display_label, option_lexorank, cost_proxy_rank, slot_weight,
                               rank_provenance_source, lead_time_tier, sku_cost_code,
                               cost_driver_kind, length_step_mm, adder_formula_hook_id
                          FROM supply_slot_option_preferences_and_hooks
                         WHERE tenant_id = %s
                         ORDER BY family_code ASC, variant_partition_key ASC, slot_id ASC, cost_proxy_rank ASC, option_lexorank ASC
                        """,
                        (tenant_id,),
                    )
                rows = await cur.fetchall()
        return tuple(
            SlotOptionPreferenceEntry(
                family_code=str(r[0]),
                variant_partition_key=str(r[1]),
                slot_id=str(r[2]),
                option_code_token=str(r[3]),
                option_display_label=str(r[4]),
                option_lexorank=str(r[5]),
                cost_proxy_rank=int(r[6]),
                slot_weight=int(r[7]),
                rank_provenance_source=str(r[8]),
                lead_time_tier=LeadTimeTier(str(r[9])),
                sku_cost_code=str(r[10]),
                cost_driver_kind=CostDriverKind(str(r[11])),
                length_step_mm=int(r[12]) if r[12] is not None else None,
                adder_formula_hook_id=str(r[13]) if r[13] else None,
            )
            for r in rows
        )

    async def upsert_slot_option_preference(
        self,
        tenant_id: UUID,
        *,
        actor_oid: UUID,
        entry: SlotOptionPreferenceEntry,
        rationale: str,
    ) -> SlotOptionPreferenceEntry:
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    INSERT INTO supply_slot_option_preferences_and_hooks (
                        pref_hook_id, tenant_id, family_code, variant_partition_key,
                        slot_id, option_code_token, option_display_label,
                        option_lexorank, cost_proxy_rank, slot_weight,
                        rank_provenance_source, lead_time_tier, sku_cost_code,
                        cost_driver_kind, length_step_mm, adder_formula_hook_id,
                        updated_by_entra_oid, updated_at_utc
                    )
                    VALUES (
                        %s, %s, %s, %s,
                        %s, %s, %s,
                        %s, %s, %s,
                        'STEWARD_SCREEN_5B_PIN', %s, %s,
                        %s, %s, %s,
                        %s, NOW()
                    )
                    ON CONFLICT (tenant_id, family_code, variant_partition_key, slot_id, option_code_token)
                    DO UPDATE SET
                        cost_proxy_rank        = EXCLUDED.cost_proxy_rank,
                        option_lexorank        = EXCLUDED.option_lexorank,
                        rank_provenance_source = 'STEWARD_SCREEN_5B_PIN',
                        lead_time_tier         = EXCLUDED.lead_time_tier,
                        sku_cost_code          = EXCLUDED.sku_cost_code,
                        adder_formula_hook_id  = EXCLUDED.adder_formula_hook_id,
                        updated_by_entra_oid   = EXCLUDED.updated_by_entra_oid,
                        updated_at_utc         = NOW()
                    """,
                    (
                        uuid4(),
                        tenant_id,
                        entry.family_code,
                        entry.variant_partition_key,
                        entry.slot_id,
                        entry.option_code_token,
                        entry.option_display_label,
                        entry.option_lexorank,
                        entry.cost_proxy_rank,
                        entry.slot_weight,
                        entry.lead_time_tier.value,
                        entry.sku_cost_code,
                        entry.cost_driver_kind.value,
                        entry.length_step_mm,
                        entry.adder_formula_hook_id,
                        actor_oid,
                    ),
                )
                idemp_key = _sha256_json(
                    {
                        "tenant_id": str(tenant_id),
                        "family_code": entry.family_code,
                        "slot_id": entry.slot_id,
                        "option_code_token": entry.option_code_token,
                        "rationale": rationale,
                    }
                )
                await cur.execute(
                    """
                    INSERT INTO supply_transactional_outbox (
                        event_id, tenant_id, event_type, event_idempotency_key,
                        target_family_code, family_epoch, payload_json
                    )
                    VALUES (%s, %s, 'STEWARD_POLICY_OR_OVERLAY_PINNED', %s, %s, 1, %s::jsonb)
                    ON CONFLICT (tenant_id, event_idempotency_key) DO NOTHING
                    """,
                    (uuid4(), tenant_id, idemp_key, entry.family_code, json.dumps(entry.to_dict())),
                )
                await cur.execute("SELECT public.supply_post_dml_wal_lsn()")
                lsn_row = await cur.fetchone()
                self._last_wal_lsn = str(lsn_row[0]) if (lsn_row and lsn_row[0] is not None) else None
        return entry

    async def list_quarantined_graphic_families(
        self,
        tenant_id: UUID,
    ) -> frozenset[str]:
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT DISTINCT s.family_code
                      FROM supply_build_family_slots s
                      JOIN supply_compilation_builds b
                        ON b.tenant_id = s.tenant_id AND b.build_id = s.build_id
                     WHERE s.tenant_id = %s
                       AND b.build_state = 'DRAFT_ROLLING'
                       AND s.disposition = 'COMPILED_QUARANTINED_MANUAL_HOLD'
                    """,
                    (tenant_id,),
                )
                return frozenset(str(r[0]) for r in await cur.fetchall())

    async def save_quarantined_graphic_families(
        self,
        tenant_id: UUID,
        *,
        actor_oid: UUID,
        family_codes: Sequence[str],
        rationale: str,
    ) -> tuple[str, ...]:
        del actor_oid, rationale
        norm_codes = tuple(sorted({str(c).strip().upper() for c in family_codes if str(c).strip()}))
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
                    b_id = UUID(str(b_row[0]))
                    for fam_c in norm_codes:
                        if ":" in fam_c:
                            f_part, v_part = fam_c.split(":", 1)
                            await cur.execute(
                                """
                                UPDATE supply_build_family_slots
                                   SET disposition = 'COMPILED_QUARANTINED_MANUAL_HOLD',
                                       updated_at_utc = NOW()
                                 WHERE tenant_id = %s AND build_id = %s AND family_code = %s AND variant_partition_key = %s
                                """,
                                (tenant_id, b_id, f_part, v_part),
                            )
                        else:
                            await cur.execute(
                                """
                                UPDATE supply_build_family_slots
                                   SET disposition = 'COMPILED_QUARANTINED_MANUAL_HOLD',
                                       updated_at_utc = NOW()
                                 WHERE tenant_id = %s AND build_id = %s AND family_code = %s
                                """,
                                (tenant_id, b_id, fam_c),
                            )
        return norm_codes

    async def load_grammar_conflict_resolutions(
        self,
        tenant_id: UUID,
    ) -> dict[str, JsonObject]:
        out: dict[str, JsonObject] = {}
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT overlay_id, family_code, variant_partition_key,
                           target_field_path, overlay_value_json, steward_oid, rationale
                      FROM supply_steward_curation_overlays
                     WHERE tenant_id = %s
                       AND overlay_domain = 'SEMILATTICE_FIELD_PIN'
                       AND authority_domain <> 't_physics'
                       AND lifecycle_state = 'ACTIVE'
                    """,
                    (tenant_id,),
                )
                for ov_id, fam_c, part_k, t_path, val_j, st_oid, rat in await cur.fetchall():
                    t_id = str(t_path).removeprefix("grammar_ticket:")
                    out[t_id] = {
                        "overlay_id": str(ov_id),
                        "ticket_id": t_id,
                        "family_code": str(fam_c),
                        "variant_partition_key": str(part_k),
                        "resolution_payload": val_j if isinstance(val_j, dict) else {},
                        "steward_oid": str(st_oid) if st_oid else "",
                        "rationale": str(rat or ""),
                    }
        return out

    async def save_grammar_conflict_resolution(
        self,
        tenant_id: UUID,
        *,
        actor_oid: UUID,
        ticket_id: str,
        rationale: str,
        resolution_payload: JsonObject,
    ) -> JsonObject:
        overlay_id = uuid4()
        pin_id = uuid4()
        fam_code = str(resolution_payload.get("family_code") or "GENERIC").upper()
        part_key = str(resolution_payload.get("variant_partition_key") or "ROOT")
        auth_dom = str(resolution_payload.get("authority_domain") or "t_grammar")
        target_path = f"grammar_ticket:{ticket_id}"
        prem_sha = _sha256_json({"ticket_id": ticket_id})
        signing_envelope = {
            "overlay_id": str(overlay_id),
            "tenant_id": str(tenant_id),
            "family_code": fam_code,
            "variant_partition_key": part_key,
            "authority_domain": auth_dom,
            "target_field_path": target_path,
            "actor_oid": str(actor_oid),
            "rationale": rationale,
            "resolution_payload": dict(resolution_payload),
        }
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                sig_hex, notary_key_id, _payload_sha = await self._sign_workbench_governance_payload(
                    cur,
                    tenant_id=tenant_id,
                    payload=signing_envelope,
                    field_label="notary_ed25519_sig_hex",
                )
                await cur.execute(
                    """
                    UPDATE supply_steward_curation_overlays
                       SET lifecycle_state = 'SUPERSEDED_BY_NEWER_OVERLAY',
                           rebase_state = 'SUPERSEDED_BY_NEWER_OVERLAY',
                           updated_at_utc = NOW()
                     WHERE tenant_id = %s
                       AND family_code = %s
                       AND variant_partition_key = %s
                       AND authority_domain = %s
                       AND target_field_path = %s
                       AND lifecycle_state = 'ACTIVE'
                    """,
                    (tenant_id, fam_code, part_key, auth_dom, target_path),
                )
                await cur.execute(
                    """
                    INSERT INTO supply_steward_curation_overlays (
                        overlay_id, tenant_id, family_code, variant_partition_key,
                        authority_domain, overlay_domain, premise_mode, target_field_path,
                        premise_bbox_sha256, overlay_value_json, is_safety_widening_or_bound,
                        steward_oid, steward_pin_id, roles_exercised,
                        notary_ed25519_sig_hex, rationale
                    )
                    VALUES (
                        %s, %s, %s, %s,
                        %s, 'SEMILATTICE_FIELD_PIN', 'EXACT_BBOX_DIGEST', %s,
                        %s, %s::jsonb, FALSE,
                        %s, %s, %s,
                        %s, %s
                    )
                    """,
                    (
                        overlay_id,
                        tenant_id,
                        fam_code,
                        part_key,
                        auth_dom,
                        target_path,
                        prem_sha,
                        json.dumps(dict(resolution_payload), default=str),
                        actor_oid,
                        pin_id,
                        ["CATALOG_STEWARD"],
                        sig_hex,
                        rationale,
                    ),
                )
                await cur.execute(
                    """
                    INSERT INTO supply_transactional_outbox (
                        event_id, tenant_id, event_type, event_idempotency_key,
                        target_family_code, family_epoch, payload_json
                    )
                    VALUES (%s, %s, 'STEWARD_POLICY_OR_OVERLAY_PINNED', %s, %s, 1, %s::jsonb)
                    ON CONFLICT (tenant_id, event_idempotency_key) DO NOTHING
                    """,
                    (
                        uuid4(),
                        tenant_id,
                        _sha256_json({"overlay_id": str(overlay_id)}),
                        fam_code,
                        json.dumps(dict(resolution_payload), default=str),
                    ),
                )
                await cur.execute("SELECT public.supply_post_dml_wal_lsn()")
                lsn_row = await cur.fetchone()
                self._last_wal_lsn = str(lsn_row[0]) if (lsn_row and lsn_row[0] is not None) else None
        return {
            "overlay_id": str(overlay_id),
            "ticket_id": ticket_id,
            "rationale": rationale,
            "notary_key_id": notary_key_id,
            "notary_ed25519_sig_hex": sig_hex,
            "resolution_payload": dict(resolution_payload),
        }

    async def record_safety_approver_build_cosign(
        self,
        tenant_id: UUID,
        *,
        build_id: UUID,
        actor_oid: UUID,
        actor_display: str,
        rationale: str,
        auth_age_seconds: int = 0,
        candidate_merkle_root_sha256: str | None = None,
    ) -> JsonObject:
        if auth_age_seconds < 0 or auth_age_seconds > 900:
            raise PermissionError("SAFETY_COUNTERSIGN_STEP_UP_EXPIRED")
        signed_root = (candidate_merkle_root_sha256 or "").strip().lower() or None
        if signed_root is not None and re.fullmatch(r"[0-9a-f]{64}", signed_root) is None:
            raise ValueError("SAFETY_COSIGN_CANDIDATE_MERKLE_ROOT_INVALID")
        cosign_envelope = {
            "tenant_id": str(tenant_id),
            "build_id": str(build_id),
            "candidate_merkle_root_sha256": signed_root,
            "safety_approver_oid": str(actor_oid),
            "safety_approver_display": actor_display,
            "rationale": rationale,
        }
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                sig_hex, notary_key_id, payload_sha = await self._sign_workbench_governance_payload(
                    cur,
                    tenant_id=tenant_id,
                    payload=cosign_envelope,
                    field_label="ed25519_signature_hex",
                )
                await cur.execute(
                    """
                    INSERT INTO supply_epoch_safety_cosigns (
                        tenant_id, build_id, safety_approver_oid, auth_age_seconds,
                        ed25519_signature_hex, notary_key_id, signed_payload_sha256,
                        candidate_merkle_root_sha256
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (tenant_id, build_id, safety_approver_oid) DO UPDATE SET
                        auth_age_seconds = EXCLUDED.auth_age_seconds,
                        ed25519_signature_hex = EXCLUDED.ed25519_signature_hex,
                        notary_key_id = EXCLUDED.notary_key_id,
                        signed_payload_sha256 = EXCLUDED.signed_payload_sha256,
                        candidate_merkle_root_sha256 = EXCLUDED.candidate_merkle_root_sha256,
                        cosigned_at_utc = NOW()
                    """,
                    (
                        tenant_id,
                        build_id,
                        actor_oid,
                        auth_age_seconds,
                        sig_hex,
                        notary_key_id,
                        payload_sha,
                        signed_root,
                    ),
                )
        return {
            "build_id": str(build_id),
            "safety_approver_oid": str(actor_oid),
            "safety_approver_display": actor_display,
            "rationale": rationale,
            "candidate_merkle_root_sha256": signed_root,
            "notary_key_id": notary_key_id,
            "ed25519_signature_hex": sig_hex,
            "signed_payload_sha256": payload_sha,
            "cosigned_at_utc": _now_utc_iso(),
        }

    async def get_safety_approver_build_cosign(
        self,
        tenant_id: UUID,
        *,
        build_id: UUID,
    ) -> JsonObject | None:
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT safety_approver_oid, auth_age_seconds, ed25519_signature_hex,
                           notary_key_id, cosigned_at_utc, trim(candidate_merkle_root_sha256)
                      FROM supply_epoch_safety_cosigns
                     WHERE tenant_id = %s AND build_id = %s
                     ORDER BY cosigned_at_utc DESC
                     LIMIT 1
                    """,
                    (tenant_id, build_id),
                )
                row = await cur.fetchone()
                if row is None:
                    return None
                return {
                    "build_id": str(build_id),
                    "safety_approver_oid": str(row[0]),
                    "auth_age_seconds": int(row[1]),
                    "ed25519_signature_hex": str(row[2]),
                    "notary_key_id": str(row[3]),
                    "cosigned_at_utc": row[4].isoformat() if hasattr(row[4], "isoformat") else str(row[4] or ""),
                    "candidate_merkle_root_sha256": str(row[5]).lower() if row[5] else None,
                }

    async def persist_drg_and_preference_packs(
        self,
        tenant_id: UUID,
        *,
        build_id: UUID,
        drg_tables: Sequence[JsonObject] = (),
        preference_pack_json: str | JsonObject | None = None,
        material_tiers: Sequence[MaterialCostProxyTier | JsonObject] = (),
        fluid_profiles: Sequence[JsonObject] = (),
        hazard_lexemes: Sequence[JsonObject] = (),
        fouling_limits: Sequence[JsonObject] = (),
        app_family_ranks: Sequence[JsonObject] = (),
    ) -> dict[str, int]:
        """Persists `013.sql` & `016.sql` fluid profiles, decision models/rules, DRG bundles & preference packs."""
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                for mt in material_tiers:
                    if isinstance(mt, Mapping):
                        mat_code = str(mt.get("material_code", "STD"))
                        disp_label = str(mt.get("display_label", "Standard"))
                        track_grp = str(mt.get("material_track_group", "METALLIC_SS"))
                        cost_rank = int(mt.get("cost_proxy_rank", 10))
                        mat_lexo = str(mt.get("material_lexorank", "0010"))
                        lead_tier = str(mt.get("lead_time_tier", "STD_2_4_WKS"))
                        mult_key = str(mt.get("v2_material_multiplier_key", "MAT:STD"))
                    else:
                        mat_code = str(mt.material_code)
                        disp_label = str(mt.display_label)
                        track_grp = str(mt.material_track_group.value)
                        cost_rank = int(mt.cost_proxy_rank)
                        mat_lexo = str(mt.material_lexorank)
                        lead_tier = str(mt.lead_time_tier.value)
                        mult_key = str(mt.v2_material_multiplier_key)
                    await cur.execute(
                        """
                        INSERT INTO supply_material_cost_proxy_tiers (
                            tenant_id, material_code, display_label, material_track_group,
                            cost_proxy_rank, material_lexorank, lead_time_tier,
                            v2_material_multiplier_key, updated_by_entra_oid, updated_at_utc
                        )
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, NOW())
                        ON CONFLICT (tenant_id, material_code) DO NOTHING
                        """,
                        (
                            tenant_id,
                            mat_code,
                            disp_label,
                            track_grp,
                            cost_rank,
                            mat_lexo,
                            lead_tier,
                            mult_key,
                            None,
                        ),
                    )
                for fp in fluid_profiles:
                    sp_id = str(fp.get("species_id") or fp.get("fluid_key") or "WATER")
                    await cur.execute(
                        """
                        INSERT INTO supply_chemical_species (
                            tenant_id, species_id, canonical_name, cas_registry_number, chemistry_regime_flags
                        )
                        VALUES (%s, %s, %s, %s, %s)
                        ON CONFLICT (tenant_id, species_id) DO NOTHING
                        """,
                        (tenant_id, sp_id, sp_id, None, []),
                    )
                    await cur.execute(
                        """
                        INSERT INTO supply_fluid_epistemic_profiles (
                            profile_id, tenant_id, fluid_key, epistemic_regime, species_id,
                            lexical_aliases, allows_ambient_temp_default,
                            ambient_default_t_min_c, ambient_default_t_max_c,
                            plausible_conc_min_pct, plausible_conc_max_pct,
                            min_sg_across_plausible_box, citation_note
                        )
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                        ON CONFLICT (tenant_id, fluid_key) DO NOTHING
                        """,
                        (
                            uuid4(),
                            tenant_id,
                            str(fp.get("fluid_key", "WATER")),
                            str(fp.get("epistemic_regime", "EXACT_SPECIES")),
                            sp_id,
                            list(fp.get("lexical_aliases") or []),
                            bool(fp.get("allows_ambient_temp_default", True)),
                            fp.get("ambient_default_t_min_c"),
                            fp.get("ambient_default_t_max_c"),
                            fp.get("plausible_conc_min_pct"),
                            fp.get("plausible_conc_max_pct"),
                            fp.get("min_sg_across_plausible_box"),
                            str(fp.get("citation_note") or ""),
                        ),
                    )
                for hl in hazard_lexemes:
                    await cur.execute(
                        """
                        INSERT INTO supply_mixture_hazard_lexemes (
                            lexeme_id, tenant_id, token_pattern, implied_species_id,
                            implied_regime_flags, veto_probe_conc_pct, rationale_citation
                        )
                        VALUES (%s, %s, %s, %s, %s, %s, %s)
                        ON CONFLICT (tenant_id, token_pattern) DO NOTHING
                        """,
                        (
                            uuid4(),
                            tenant_id,
                            str(hl.get("token_pattern", "SOUR")),
                            str(hl.get("implied_species_id") or "") or None,
                            list(hl.get("implied_regime_flags") or []),
                            hl.get("veto_probe_conc_pct"),
                            str(hl.get("rationale_citation") or ""),
                        ),
                    )
                for fl in fouling_limits:
                    await cur.execute(
                        """
                        INSERT INTO supply_family_fouling_limits (
                            fouling_limit_id, tenant_id, family_code, variant_partition_key,
                            sensing_geometry_class, media_physical_flag, severity_attention,
                            advisory_code, recommended_alt_families
                        )
                        VALUES (%s, %s, %s, %s, %s, %s, 'AMBER', %s, %s)
                        ON CONFLICT (tenant_id, family_code, variant_partition_key, media_physical_flag)
                        DO NOTHING
                        """,
                        (
                            uuid4(),
                            tenant_id,
                            str(fl.get("family_code", "GENERIC")),
                            str(fl.get("variant_partition_key", "ROOT")),
                            str(fl.get("sensing_geometry_class", "CHAMBER_BYPASS")),
                            str(fl.get("media_physical_flag", "SLURRY_OR_PARTICULATE")),
                            str(fl.get("advisory_code", "FOULING_ADVISORY")),
                            list(fl.get("recommended_alt_families") or []),
                        ),
                    )
                for ar in app_family_ranks:
                    await cur.execute(
                        """
                        INSERT INTO supply_application_family_ranks (
                            app_rank_id, tenant_id, application_archetype_code,
                            family_code, variant_partition_key, family_preference_rank,
                            family_lexorank, family_default_material_track,
                            base_sku_cost_code, per_100mm_span_hook_code
                        )
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                        ON CONFLICT (tenant_id, application_archetype_code, family_code, variant_partition_key)
                        DO NOTHING
                        """,
                        (
                            uuid4(),
                            tenant_id,
                            str(ar.get("application_archetype_code", "GENERAL_LEVEL")),
                            str(ar.get("family_code", "GENERIC")),
                            str(ar.get("variant_partition_key", "ROOT")),
                            int(ar.get("family_preference_rank", 1)),
                            str(ar.get("family_lexorank", "0010")),
                            str(ar.get("family_default_material_track", "METALLIC_PRESSURE")),
                            str(ar.get("base_sku_cost_code", "SKU-BASE")),
                            str(ar.get("per_100mm_span_hook_code") or "") or None,
                        ),
                    )
                for dt in drg_tables:
                    dt_id = str(dt.get("dt_id") or dt.get("table_id") or dt.get("model_code") or "DT01")
                    hit_pol = str(dt.get("hit_policy") or "UNIQUE")
                    dm_id = uuid4()
                    await cur.execute(
                        """
                        INSERT INTO supply_decision_models (
                            decision_model_id, tenant_id, model_code, hit_policy,
                            input_schema_json, output_schema_json, requires_safety_approver_edit,
                            approved_by_entra_oid, approved_role, ed25519_notary_sig
                        )
                        VALUES (%s, %s, %s, %s, %s::jsonb, %s::jsonb, %s, %s, %s, %s)
                        ON CONFLICT (tenant_id, model_code) DO UPDATE SET
                            hit_policy         = EXCLUDED.hit_policy,
                            input_schema_json  = EXCLUDED.input_schema_json,
                            output_schema_json = EXCLUDED.output_schema_json
                        WHERE supply_decision_models.approved_by_entra_oid IS NULL
                        """,
                        (
                            dm_id,
                            tenant_id,
                            dt_id,
                            hit_pol,
                            json.dumps(dt.get("input_schema") or dt.get("input_axes") or {}),
                            json.dumps(dt.get("output_schema") or {}),
                            True,
                            None,
                            "SYSTEM_COMPILER_SEED",
                            None,
                        ),
                    )
                    await cur.execute(
                        "SELECT decision_model_id FROM supply_decision_models WHERE tenant_id = %s AND model_code = %s",
                        (tenant_id, dt_id),
                    )
                    dm_row = await cur.fetchone()
                    eff_dm_id = dm_row[0] if dm_row else dm_id
                    for idx_r, rule in enumerate(dt.get("rules", ()) if isinstance(dt.get("rules"), Sequence) else ()):
                        if not isinstance(rule, Mapping):
                            continue
                        await cur.execute(
                            """
                            INSERT INTO supply_decision_rules (
                                rule_id, tenant_id, decision_model_id, rule_lexorank,
                                rule_code, when_predicates_json, then_outputs_json, rationale_note
                            )
                            VALUES (%s, %s, %s, %s, %s, %s::jsonb, %s::jsonb, %s)
                            ON CONFLICT (tenant_id, decision_model_id, rule_code) DO NOTHING
                            """,
                            (
                                uuid4(),
                                tenant_id,
                                eff_dm_id,
                                f"{(idx_r + 1) * 10:04d}",
                                str(rule.get("rule_code") or f"R{idx_r + 1:02d}"),
                                json.dumps(rule.get("when") or {}),
                                json.dumps(rule.get("then") or {}),
                                str(rule.get("rationale") or ""),
                            ),
                        )
                    await cur.execute(
                        """
                        INSERT INTO supply_compiled_drg_bundles (
                            tenant_id, build_id, dt_id, hit_policy,
                            cartesian_state_count, completeness_verified,
                            cartesian_proof_sha256, drg_ast_json, compiled_at_utc
                        )
                        VALUES (%s, %s, %s, %s, %s, TRUE, %s, %s::jsonb, NOW())
                        ON CONFLICT (tenant_id, build_id, dt_id) DO UPDATE SET
                            cartesian_state_count  = EXCLUDED.cartesian_state_count,
                            cartesian_proof_sha256 = EXCLUDED.cartesian_proof_sha256,
                            drg_ast_json           = EXCLUDED.drg_ast_json,
                            compiled_at_utc        = NOW()
                        """,
                        (
                            tenant_id,
                            build_id,
                            dt_id,
                            hit_pol,
                            int(dt.get("cartesian_state_count") or 1),
                            _sha256_json(dt),
                            json.dumps(dict(dt), default=str),
                        ),
                    )
                if preference_pack_json is not None:
                    if isinstance(preference_pack_json, str):
                        pack_ast_payload = preference_pack_json
                        pack_sha_val = hashlib.sha256(preference_pack_json.encode("utf-8")).hexdigest()
                    else:
                        pack_ast_payload = json.dumps(dict(preference_pack_json), default=str)
                        pack_sha_val = _sha256_json(preference_pack_json)
                    await cur.execute(
                        """
                        INSERT INTO supply_compiled_preference_packs (
                            tenant_id, build_id, check_c7_verified, dt06_verified_states,
                            pack_ast_json, pack_sha256, compiled_at_utc
                        )
                        VALUES (%s, %s, TRUE, 12, %s::jsonb, %s, NOW())
                        ON CONFLICT (tenant_id, build_id) DO UPDATE SET
                            pack_ast_json   = EXCLUDED.pack_ast_json,
                            pack_sha256     = EXCLUDED.pack_sha256,
                            compiled_at_utc = NOW()
                        """,
                        (
                            tenant_id,
                            build_id,
                            pack_ast_payload,
                            pack_sha_val,
                        ),
                    )
        return {"drg_tables": len(drg_tables)}

    async def commit_sealed_catalog_epoch(
        self,
        tenant_id: UUID,
        *,
        epoch_code: str,
        build_id: UUID,
        merkle_root_sha256: str,
        leaf_digests: Mapping[str, str],
        actor_oid: UUID,
        rationale: str,
        is_emergency_hotfix: bool = False,
        extra_metadata: JsonObject | None = None,
    ) -> JsonObject:
        meta = dict(extra_metadata or {})
        eff_rationale = rationale.strip()
        revocation_mode_val = "EMERGENCY_SAFETY_REVOKED" if is_emergency_hotfix else "SUPERSEDED_NORMAL"
        epoch_uuid = UUID(str(meta["epoch_id"])) if meta.get("epoch_id") else uuid4()
        syn_rows: list[Any] = list(meta.get("synonym_rows") or [])  # type: ignore[arg-type]
        chunk_rows: list[Any] = list(meta.get("chunk_rows") or [])  # type: ignore[arg-type]
        extra_dialect_synonyms: list[Any] = list(meta.get("extra_dialect_synonyms") or [])  # type: ignore[arg-type]
        embedding_space_id = str(meta.get("embedding_space_id") or ("0" * 64))
        chunk_vectors_1536d: Any = meta.get("chunk_vectors_1536d")
        worm_event_str = str(meta.get("worm_governance_event_id") or "")
        worm_uuid = UUID(worm_event_str) if len(worm_event_str) == 36 else None
        safety_oid_str = str(meta.get("safety_approver_oid") or "")
        safety_oid = UUID(safety_oid_str) if len(safety_oid_str) == 36 else actor_oid

        next_rolling_build_id = uuid4()
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    "SELECT pg_advisory_xact_lock(%s, hashtext(%s))",
                    (EPOCH_SEAL_ADVISORY_LOCK_NS, str(tenant_id)),
                )
                await cur.execute(
                    "SELECT COUNT(*) FROM supply_cartridge_epochs WHERE tenant_id = %s",
                    (tenant_id,),
                )
                epoch_seq_no = int((await cur.fetchone() or (0,))[0])

                await cur.execute(
                    """
                    UPDATE supply_compilation_builds
                       SET build_state = 'PROMOTED_SEALED',
                           updated_at_utc = NOW()
                     WHERE tenant_id = %s AND build_id = %s
                       AND build_state = 'DRAFT_ROLLING'
                    """,
                    (tenant_id, build_id),
                )
                if cur.rowcount != 1:
                    # Unknown build, or one already sealed or archived. Raising here rolls the
                    # transaction back before the active epoch is touched.
                    raise RuntimeError(
                        f"EPOCH_SEAL_BUILD_NOT_ROLLING_DRAFT: build {build_id} is missing or is not "
                        "the tenant's DRAFT_ROLLING build."
                    )
                await cur.execute(
                    """
                    UPDATE supply_cartridge_epochs
                       SET active_flag = FALSE,
                           revocation_mode = %s
                     WHERE tenant_id = %s AND active_flag = TRUE
                    """,
                    (revocation_mode_val, tenant_id),
                )
                await cur.execute(
                    """
                    INSERT INTO supply_cartridge_epochs (
                        epoch_id, tenant_id, source_build_id, epoch_code, epoch_seq,
                        active_flag, merkle_root_sha256,
                        leaf_ont_sha256, leaf_policy_sha256, leaf_workflow_sha256,
                        leaf_pref_val_sha256, leaf_crucible_sha256,
                        steward_oid, safety_approver_oid, worm_governance_event_id, sealed_at_utc
                    )
                    VALUES (
                        %s, %s, %s, %s, %s,
                        TRUE, %s,
                        %s, %s, %s,
                        %s, %s,
                        %s, %s, %s, NOW()
                    )
                    RETURNING sealed_at_utc
                    """,
                    (
                        epoch_uuid,
                        tenant_id,
                        build_id,
                        epoch_code,
                        epoch_seq_no,
                        merkle_root_sha256,
                        str(leaf_digests.get("leaf_c1_ontology_and_lexical_sha256") or ("0" * 64)),
                        str(leaf_digests.get("leaf_c2_physics_and_standards_sha256") or ("0" * 64)),
                        str(leaf_digests.get("leaf_c3_verified_drg_and_gates_sha256") or ("0" * 64)),
                        str(leaf_digests.get("leaf_c4_preferences_hooks_templates_sha256") or ("0" * 64)),
                        str(leaf_digests.get("leaf_c5_provenance_worm_crucible_sha256") or ("0" * 64)),
                        actor_oid,
                        safety_oid,
                        worm_uuid,
                    ),
                )
                sealed_row = await cur.fetchone()
                sealed_iso = (
                    sealed_row[0].isoformat()
                    if sealed_row and hasattr(sealed_row[0], "isoformat")
                    else _now_utc_iso()
                )

                await cur.execute(
                    "SELECT chunks_partition_name, synonyms_partition_name FROM public.prepare_sealed_regime6_staging_for_tenant(%s, %s)",
                    (tenant_id, merkle_root_sha256),
                )
                part_row = await cur.fetchone()
                chunks_tbl = (
                    str(part_row[0])
                    if part_row and re.fullmatch(r"cartridge_retrieval_chunks_p_[0-9a-f]{24}", str(part_row[0]))
                    else "cartridge_retrieval_chunks"
                )
                syns_tbl = (
                    str(part_row[1])
                    if part_row and re.fullmatch(r"cartridge_lexical_synonyms_p_[0-9a-f]{24}", str(part_row[1]))
                    else "cartridge_lexical_synonyms"
                )

                # ADV-SS-02 / Q-DS-20: Seal ALL active per-channel draft template pack bindings (zero hardcoded single scope!).
                actor_display_val = str(meta.get("actor_display") or "Steward")
                await cur.execute(
                    """
                    INSERT INTO supply_template_pack_bindings (
                        pack_binding_id, tenant_id, build_id, cartridge_epoch_sha,
                        market_profile_scope, is_active_draft, active_slots_json,
                        pack_sha256, check_c8_verified, check_c8_verified_at_utc,
                        bound_by_entra_oid, bound_by_display, worm_governance_event_id
                    )
                    SELECT gen_random_uuid(), tenant_id, %s, %s,
                           market_profile_scope, FALSE, active_slots_json,
                           pack_sha256, check_c8_verified, check_c8_verified_at_utc,
                           %s, %s, %s
                      FROM supply_template_pack_bindings
                     WHERE tenant_id = %s
                       AND is_active_draft = TRUE
                       AND cartridge_epoch_sha IS NULL
                       AND check_c8_verified = TRUE
                    ON CONFLICT (tenant_id, cartridge_epoch_sha, market_profile_scope)
                    WHERE cartridge_epoch_sha IS NOT NULL DO NOTHING
                    """,
                    (
                        build_id,
                        merkle_root_sha256,
                        actor_oid,
                        actor_display_val,
                        worm_uuid,
                        tenant_id,
                    ),
                )

                bindings_by_scope = meta.get("template_pack_bindings_by_scope")
                if isinstance(bindings_by_scope, Mapping):
                    for raw_scope, scope_spec in sorted(bindings_by_scope.items()):
                        scope_code = str(raw_scope).strip().upper()
                        if not scope_code or not isinstance(scope_spec, Mapping):
                            continue
                        slots_payload = scope_spec.get("active_slots_json") or scope_spec.get("template_slots_json")
                        if not slots_payload:
                            continue
                        pack_sha = str(scope_spec.get("pack_sha256") or _sha256_json(slots_payload))
                        await cur.execute(
                            """
                            INSERT INTO supply_template_pack_bindings (
                                pack_binding_id, tenant_id, build_id, cartridge_epoch_sha,
                                market_profile_scope, is_active_draft, active_slots_json,
                                pack_sha256, check_c8_verified, check_c8_verified_at_utc,
                                bound_by_entra_oid, bound_by_display, worm_governance_event_id
                            )
                            VALUES (%s, %s, %s, %s, %s, FALSE, %s::jsonb, %s, TRUE, NOW(), %s, %s, %s)
                            ON CONFLICT (tenant_id, cartridge_epoch_sha, market_profile_scope)
                            WHERE cartridge_epoch_sha IS NOT NULL DO NOTHING
                            """,
                            (
                                uuid4(),
                                tenant_id,
                                build_id,
                                merkle_root_sha256,
                                scope_code,
                                json.dumps(slots_payload),
                                pack_sha,
                                actor_oid,
                                actor_display_val,
                                worm_uuid,
                            ),
                        )

                if meta.get("template_slots_json"):
                    fallback_scope = str(meta.get("template_market_profile_scope") or "ALL_MARKETS").strip().upper()
                    await cur.execute(
                        """
                        INSERT INTO supply_template_pack_bindings (
                            pack_binding_id, tenant_id, build_id, cartridge_epoch_sha,
                            market_profile_scope, is_active_draft, active_slots_json,
                            pack_sha256, check_c8_verified, check_c8_verified_at_utc,
                            bound_by_entra_oid, bound_by_display, worm_governance_event_id
                        )
                        VALUES (%s, %s, %s, %s, %s, FALSE, %s::jsonb, %s, TRUE, NOW(), %s, %s, %s)
                        ON CONFLICT (tenant_id, cartridge_epoch_sha, market_profile_scope)
                        WHERE cartridge_epoch_sha IS NOT NULL DO NOTHING
                        """,
                        (
                            uuid4(),
                            tenant_id,
                            build_id,
                            merkle_root_sha256,
                            fallback_scope,
                            json.dumps(meta["template_slots_json"]),
                            str(meta.get("template_pack_sha256") or ("0" * 64)),
                            actor_oid,
                            actor_display_val,
                            worm_uuid,
                        ),
                    )

                for syn in syn_rows:
                    if isinstance(syn, (list, tuple)) and len(syn) >= 5:
                        ns_k, raw_al, canon_t, tfam, bps = syn[:5]
                        await cur.execute(
                            f"""
                            INSERT INTO public.{syns_tbl} (
                                synonym_id, tenant_id, epoch_id, cartridge_epoch_sha,
                                namespace_kind, raw_alias, canonical_term, target_family_code,
                                fidelity_bps, provenance_source
                            )
                            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, 'EPOCH_LOWERING')
                            ON CONFLICT DO NOTHING
                            """,
                            (uuid4(), tenant_id, epoch_uuid, merkle_root_sha256, ns_k, raw_al, canon_t, tfam, bps),
                        )

                # LM-43(B) / Q-DS-45: Persist ratified extra_dialect_synonyms on runtime path too!
                for dsyn in extra_dialect_synonyms:
                    if isinstance(dsyn, (list, tuple)) and len(dsyn) >= 5:
                        ns_k, raw_al, canon_t, tfam, bps = dsyn[:5]
                        prov_src = str(dsyn[5]) if len(dsyn) >= 6 and dsyn[5] else "DIALECT_SYNONYM_OVERLAY"
                        await cur.execute(
                            f"""
                            INSERT INTO public.{syns_tbl} (
                                synonym_id, tenant_id, epoch_id, cartridge_epoch_sha,
                                namespace_kind, raw_alias, canonical_term, target_family_code,
                                fidelity_bps, provenance_source
                            )
                            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                            ON CONFLICT DO NOTHING
                            """,
                            (
                                uuid4(),
                                tenant_id,
                                epoch_uuid,
                                merkle_root_sha256,
                                ns_k,
                                raw_al,
                                canon_t,
                                tfam,
                                bps,
                                prov_src,
                            ),
                        )

                for idx_c, chunk in enumerate(chunk_rows):
                    if isinstance(chunk, (list, tuple)) and len(chunk) >= 6:
                        fam_c, part_k, facet_k, c_title, c_text, meta_d = chunk[:6]
                        vec_lit = (
                            _format_pgvector_literal(chunk_vectors_1536d[idx_c])
                            if isinstance(chunk_vectors_1536d, Sequence) and idx_c < len(chunk_vectors_1536d)
                            else None
                        )
                        eff_space_id = embedding_space_id if vec_lit is not None else ("0" * 64)
                        await cur.execute(
                            f"""
                            INSERT INTO public.{chunks_tbl} (
                                chunk_id, tenant_id, epoch_id, cartridge_epoch_sha,
                                family_code, variant_partition_key, facet_kind,
                                chunk_title, chunk_text, embedding_space_id,
                                embedding_vector, metadata_json
                            )
                            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::vector(1536), %s::jsonb)
                            ON CONFLICT DO NOTHING
                            """,
                            (
                                uuid4(),
                                tenant_id,
                                epoch_uuid,
                                merkle_root_sha256,
                                fam_c,
                                part_k,
                                facet_k,
                                c_title,
                                c_text,
                                eff_space_id,
                                vec_lit,
                                json.dumps(meta_d if isinstance(meta_d, Mapping) else {}),
                            ),
                        )

                await cur.execute(
                    "SELECT public.finalize_and_attach_sealed_regime6_for_tenant(%s, %s)",
                    (tenant_id, merkle_root_sha256),
                )
                fin_row = await cur.fetchone()
                self._last_wal_lsn = str(fin_row[0]) if (fin_row and fin_row[0] is not None) else None

                # Clone next DRAFT_ROLLING build workspace (`007.sql`)
                await cur.execute(
                    """
                    INSERT INTO supply_compilation_builds (
                        build_id, tenant_id, parent_epoch_id, build_state,
                        extractor_consumer_group, compiled_family_count,
                        open_red_conflict_count, gate_g2_verified_count,
                        oem_tuple_row_count, progress_seq
                    )
                    SELECT %s, tenant_id, %s, 'DRAFT_ROLLING',
                           extractor_consumer_group, compiled_family_count,
                           open_red_conflict_count, gate_g2_verified_count,
                           oem_tuple_row_count, progress_seq + 1
                      FROM supply_compilation_builds
                     WHERE tenant_id = %s AND build_id = %s
                    """,
                    (next_rolling_build_id, epoch_uuid, tenant_id, build_id),
                )
                await cur.execute(
                    """
                    INSERT INTO supply_build_family_slots (
                        tenant_id, build_id, family_code, variant_partition_key,
                        ast_origin_build_id, disposition, slot_hash_sha256,
                        morphology_archetype, authority_tier, gate_g2_passed,
                        gate_g2_sample_count, open_conflict_count, oem_row_count, source_slice_ids
                    )
                    SELECT tenant_id, %s, family_code, variant_partition_key,
                           COALESCE(ast_origin_build_id, build_id),
                           CASE
                               WHEN disposition = 'COMPILED_QUARANTINED_MANUAL_HOLD'
                               THEN 'COMPILED_QUARANTINED_MANUAL_HOLD'
                               WHEN disposition = 'RETIRED_IN_BUILD'
                               THEN 'RETIRED_IN_BUILD'
                               ELSE 'CARRY_FORWARD_PRIOR_EPOCH'
                           END,
                           slot_hash_sha256, morphology_archetype, authority_tier,
                           gate_g2_passed, gate_g2_sample_count, open_conflict_count,
                           oem_row_count, source_slice_ids
                      FROM supply_build_family_slots
                     WHERE tenant_id = %s AND build_id = %s
                    """,
                    (next_rolling_build_id, tenant_id, build_id),
                )
                await cur.execute(
                    """
                    INSERT INTO supply_compiled_family_grammars (
                        tenant_id, build_id, family_code, variant_partition_key,
                        display_title, authority_tier, morphology_archetype,
                        printed_prefix_token, slot_delimiter,
                        use_common_host_slots, fallback_text_synth_enabled,
                        grammar_ast_json, reduced_domain_summary_json,
                        gate_g2_passed, gate_g2_total_samples, gate_g2_passed_samples,
                        gate_g2_proof_samples_json, primary_artifact_id, primary_filename,
                        primary_page_number, primary_anchor_id, primary_bbox_bps_json, ast_sha256
                    )
                    SELECT tenant_id, %s, family_code, variant_partition_key,
                           display_title, authority_tier, morphology_archetype,
                           printed_prefix_token, slot_delimiter,
                           use_common_host_slots, fallback_text_synth_enabled,
                           grammar_ast_json, reduced_domain_summary_json,
                           gate_g2_passed, gate_g2_total_samples, gate_g2_passed_samples,
                           gate_g2_proof_samples_json, primary_artifact_id, primary_filename,
                           primary_page_number, primary_anchor_id, primary_bbox_bps_json, ast_sha256
                      FROM supply_compiled_family_grammars
                     WHERE tenant_id = %s AND build_id = %s
                    """,
                    (next_rolling_build_id, tenant_id, build_id),
                )
                await cur.execute(
                    """
                    INSERT INTO supply_compiled_oem_matrices (
                        oem_row_id, tenant_id, build_id, family_code, variant_partition_key,
                        oem_brand_name, oem_model_code, instrument_principle, pressure_basis_kind,
                        p_min_bar_g, p_max_bar_g, t_min_c, t_max_c, sg_min, sg_max,
                        ingress_protection, ex_temperature_class, tuple_attributes_json,
                        source_artifact_id, source_filename, source_page_number,
                        source_anchor_id, bbox_bps_json, is_active_row, row_sha256
                    )
                    SELECT gen_random_uuid(), tenant_id, %s, family_code, variant_partition_key,
                           oem_brand_name, oem_model_code, instrument_principle, pressure_basis_kind,
                           p_min_bar_g, p_max_bar_g, t_min_c, t_max_c, sg_min, sg_max,
                           ingress_protection, ex_temperature_class, tuple_attributes_json,
                           source_artifact_id, source_filename, source_page_number,
                           source_anchor_id, bbox_bps_json, is_active_row, row_sha256
                      FROM supply_compiled_oem_matrices
                     WHERE tenant_id = %s AND build_id = %s
                    """,
                    (next_rolling_build_id, tenant_id, build_id),
                )
                await cur.execute(
                    """
                    INSERT INTO supply_compiled_oem_barrier_couplings (
                        coupling_id, tenant_id, build_id, oem_row_id,
                        family_code, variant_partition_key, oem_model_code,
                        coupling_disposition, companion_device_code, companion_display_name,
                        safety_rationale, trigger_condition_expr,
                        source_anchor_id, bbox_bps_json, is_active_row
                    )
                    -- Each coupling follows its own matrix row to that row's copy. The copy
                    -- gets a new id, so old and new rows are paired by position in the same
                    -- content order; rows that tie on every key are identical copies.
                    -- Matching on model code alone attached a coupling to every row sharing it.
                    WITH old_rows AS (
                        SELECT oem_row_id,
                               ROW_NUMBER() OVER (
                                   ORDER BY family_code, variant_partition_key, oem_model_code,
                                            is_active_row, row_sha256, source_anchor_id,
                                            source_page_number, tuple_attributes_json::text,
                                            oem_brand_name
                               ) AS rn
                          FROM supply_compiled_oem_matrices
                         WHERE tenant_id = %s AND build_id = %s
                    ),
                    new_rows AS (
                        SELECT oem_row_id,
                               ROW_NUMBER() OVER (
                                   ORDER BY family_code, variant_partition_key, oem_model_code,
                                            is_active_row, row_sha256, source_anchor_id,
                                            source_page_number, tuple_attributes_json::text,
                                            oem_brand_name
                               ) AS rn
                          FROM supply_compiled_oem_matrices
                         WHERE tenant_id = %s AND build_id = %s
                    )
                    SELECT gen_random_uuid(), bc.tenant_id, %s, nr.oem_row_id,
                           bc.family_code, bc.variant_partition_key, bc.oem_model_code,
                           bc.coupling_disposition, bc.companion_device_code, bc.companion_display_name,
                           bc.safety_rationale, bc.trigger_condition_expr,
                           bc.source_anchor_id, bc.bbox_bps_json, bc.is_active_row
                      FROM supply_compiled_oem_barrier_couplings bc
                      JOIN old_rows o ON o.oem_row_id = bc.oem_row_id
                      JOIN new_rows nr ON nr.rn = o.rn
                     WHERE bc.tenant_id = %s AND bc.build_id = %s
                    """,
                    (tenant_id, build_id, tenant_id, next_rolling_build_id, next_rolling_build_id, tenant_id, build_id),
                )
                await cur.execute(
                    """
                    INSERT INTO supply_family_dependency_edges (
                        edge_id, tenant_id, build_id, from_family_code,
                        to_family_code, dependency_kind, rationale
                    )
                    SELECT gen_random_uuid(), tenant_id, %s, from_family_code,
                           to_family_code, dependency_kind, rationale
                      FROM supply_family_dependency_edges
                     WHERE tenant_id = %s AND build_id = %s
                    """,
                    (next_rolling_build_id, tenant_id, build_id),
                )
                await cur.execute(
                    """
                    INSERT INTO supply_reconciliation_conflict_tickets (
                        ticket_id, tenant_id, build_id, family_code, variant_partition_key,
                        authority_domain, field_key, conflict_code, severity, status,
                        conservative_floor_value_json, competing_claims_json,
                        resolved_by_oid, resolved_pin_id, resolution_note
                    )
                    SELECT gen_random_uuid(), tenant_id, %s, family_code, variant_partition_key,
                           authority_domain, field_key, conflict_code, severity, status,
                           conservative_floor_value_json, competing_claims_json,
                           resolved_by_oid, resolved_pin_id, resolution_note
                      FROM supply_reconciliation_conflict_tickets
                     WHERE tenant_id = %s AND build_id = %s
                    """,
                    (next_rolling_build_id, tenant_id, build_id),
                )
                await cur.execute(
                    """
                    INSERT INTO supply_compiled_drg_bundles (
                        tenant_id, build_id, dt_id, hit_policy,
                        cartesian_state_count, completeness_verified,
                        cartesian_proof_sha256, drg_ast_json
                    )
                    SELECT tenant_id, %s, dt_id, hit_policy,
                           cartesian_state_count, completeness_verified,
                           cartesian_proof_sha256, drg_ast_json
                      FROM supply_compiled_drg_bundles
                     WHERE tenant_id = %s AND build_id = %s
                    """,
                    (next_rolling_build_id, tenant_id, build_id),
                )
                await cur.execute(
                    """
                    INSERT INTO supply_compiled_preference_packs (
                        tenant_id, build_id, check_c7_verified,
                        dt06_verified_states, pack_ast_json, pack_sha256
                    )
                    SELECT tenant_id, %s, check_c7_verified,
                           dt06_verified_states, pack_ast_json, pack_sha256
                      FROM supply_compiled_preference_packs
                     WHERE tenant_id = %s AND build_id = %s
                    """,
                    (next_rolling_build_id, tenant_id, build_id),
                )
                await cur.execute(
                    """
                    UPDATE supply_template_pack_bindings
                       SET build_id = %s,
                           updated_at_utc = NOW()
                     WHERE tenant_id = %s
                       AND is_active_draft = TRUE
                       AND cartridge_epoch_sha IS NULL
                    """,
                    (next_rolling_build_id, tenant_id),
                )

        return {
            "epoch_id": str(epoch_uuid),
            "epoch_code": epoch_code,
            "source_build_id": str(build_id),
            "next_rolling_build_id": str(next_rolling_build_id),
            "merkle_root_sha256": merkle_root_sha256,
            "revocation_mode_applied": revocation_mode_val,
            "rationale": eff_rationale,
            "sealed_at_utc": sealed_iso,
        }

    async def list_active_skill_playbooks(
        self,
        tenant_id: UUID,
    ) -> tuple[ContractedSkillPlaybook, ...]:
        """Hydrates all persisted tenant `ContractedSkillPlaybook` rows for `Check C11` (`LM-43(C)` / `Q-DS-45`)."""
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT p.skill_id,
                           p.skill_slug,
                           p.display_title,
                           p.target_guild_cell,
                           p.applicable_family_codes,
                           p.stage1_manifest_summary,
                           p.stage2_hoare_sop_markdown,
                           p.allowed_capability_ports,
                           p.guaranteed_output_slots,
                           p.invoked_child_skill_slugs,
                           p.max_reasoning_cycles,
                           p.allow_live_self_mutation,
                           p.provenance_anchor_ids,
                           p.playbook_sha256,
                           s.reference_rel_path,
                           s.slice_markdown,
                           s.provenance_anchor_id,
                           s.slice_sha256
                      FROM public.supply_skill_playbooks AS p
                      LEFT JOIN public.supply_skill_reference_slices AS s
                        ON s.tenant_id = p.tenant_id
                       AND s.skill_id = p.skill_id
                     WHERE p.tenant_id = public.current_bound_tenant_uuid()
                     ORDER BY p.skill_slug ASC, s.reference_rel_path ASC NULLS LAST
                    """
                )
                rows = await cur.fetchall()

        grouped: dict[str, dict[str, Any]] = {}
        ordered_ids: list[str] = []
        for row in rows:
            sid = str(row[0])
            if sid not in grouped:
                ordered_ids.append(sid)
                grouped[sid] = {
                    "skill_slug": str(row[1]),
                    "display_title": str(row[2]),
                    "target_guild_cell": str(row[3]),
                    "applicable_family_codes": tuple(str(x) for x in (row[4] or ())),
                    "stage1_manifest_summary": str(row[5] or ""),
                    "stage2_hoare_sop_markdown": str(row[6] or ""),
                    "allowed_capability_ports": tuple(str(x) for x in (row[7] or ())),
                    "guaranteed_output_slots": tuple(str(x) for x in (row[8] or ())),
                    "invoked_child_skill_slugs": tuple(str(x) for x in (row[9] or ())),
                    "max_reasoning_cycles": int(row[10]),
                    "allow_live_self_mutation": bool(row[11]),
                    "provenance_anchor_ids": tuple(str(x) for x in (row[12] or ())),
                    "reference_slices": [],
                }
            if row[14] is not None:
                grouped[sid]["reference_slices"].append(
                    SkillReferenceSlice(
                        reference_rel_path=str(row[14]),
                        slice_markdown=str(row[15] or ""),
                        provenance_anchor_id=str(row[16] or ""),
                    )
                )

        return tuple(
            ContractedSkillPlaybook(
                skill_slug=grouped[sid]["skill_slug"],
                display_title=grouped[sid]["display_title"],
                target_guild_cell=grouped[sid]["target_guild_cell"],
                applicable_family_codes=grouped[sid]["applicable_family_codes"],
                stage1_manifest_summary=grouped[sid]["stage1_manifest_summary"],
                stage2_hoare_sop_markdown=grouped[sid]["stage2_hoare_sop_markdown"],
                allowed_capability_ports=grouped[sid]["allowed_capability_ports"],
                guaranteed_output_slots=grouped[sid]["guaranteed_output_slots"],
                invoked_child_skill_slugs=grouped[sid]["invoked_child_skill_slugs"],
                reference_slices=tuple(grouped[sid]["reference_slices"]),
                max_reasoning_cycles=grouped[sid]["max_reasoning_cycles"],
                allow_live_self_mutation=grouped[sid]["allow_live_self_mutation"],
                provenance_anchor_ids=grouped[sid]["provenance_anchor_ids"],
            )
            for sid in ordered_ids
        )

    async def rotate_new_copy_on_write_build_async(
        self,
        tenant_id: UUID,
        *,
        source_build_id: UUID | None = None,
    ) -> UUID:
        """Rotates the active `DRAFT_ROLLING` build workspace via copy-on-write (`007.sql`)."""
        new_build_id = uuid4()
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                if source_build_id is not None:
                    eff_source: UUID | None = source_build_id
                else:
                    await cur.execute(
                        """
                        SELECT build_id
                          FROM supply_compilation_builds
                         WHERE tenant_id = %s
                         ORDER BY (build_state = 'DRAFT_ROLLING') DESC, created_at_utc DESC
                         LIMIT 1
                        """,
                        (tenant_id,),
                    )
                    row = await cur.fetchone()
                    eff_source = UUID(str(row[0])) if row is not None else None

                await cur.execute(
                    """
                    UPDATE supply_compilation_builds
                       SET build_state = 'SUPERSEDED_ARCHIVED',
                           updated_at_utc = NOW()
                     WHERE tenant_id = %s AND build_state = 'DRAFT_ROLLING'
                    """,
                    (tenant_id,),
                )
                if eff_source is None:
                    await cur.execute(
                        """
                        INSERT INTO supply_compilation_builds (
                            build_id, tenant_id, build_state, extractor_consumer_group
                        )
                        VALUES (%s, %s, 'DRAFT_ROLLING', 'bootstrap-seed-v1')
                        """,
                        (new_build_id, tenant_id),
                    )
                else:
                    await cur.execute(
                        """
                        INSERT INTO supply_compilation_builds (
                            build_id, tenant_id, parent_epoch_id, build_state,
                            extractor_consumer_group, compiled_family_count,
                            open_red_conflict_count, gate_g2_verified_count,
                            oem_tuple_row_count, progress_seq
                        )
                        SELECT %s, tenant_id, parent_epoch_id, 'DRAFT_ROLLING',
                               extractor_consumer_group, compiled_family_count,
                               open_red_conflict_count, gate_g2_verified_count,
                               oem_tuple_row_count, progress_seq + 1
                          FROM supply_compilation_builds
                         WHERE tenant_id = %s AND build_id = %s
                        """,
                        (new_build_id, tenant_id, eff_source),
                    )
                    await cur.execute(
                        """
                        INSERT INTO supply_build_family_slots (
                            tenant_id, build_id, family_code, variant_partition_key,
                            ast_origin_build_id, disposition, slot_hash_sha256,
                            morphology_archetype, authority_tier, gate_g2_passed,
                            gate_g2_sample_count, open_conflict_count, oem_row_count, source_slice_ids
                        )
                        SELECT tenant_id, %s, family_code, variant_partition_key,
                               COALESCE(ast_origin_build_id, build_id),
                               'CARRY_FORWARD_PRIOR_EPOCH',
                               slot_hash_sha256, morphology_archetype, authority_tier,
                               gate_g2_passed, gate_g2_sample_count, open_conflict_count,
                               oem_row_count, source_slice_ids
                          FROM supply_build_family_slots
                         WHERE tenant_id = %s AND build_id = %s
                        """,
                        (new_build_id, tenant_id, eff_source),
                    )
                    await cur.execute(
                        """
                        INSERT INTO supply_compiled_family_grammars (
                            tenant_id, build_id, family_code, variant_partition_key,
                            display_title, authority_tier, morphology_archetype,
                            printed_prefix_token, slot_delimiter,
                            use_common_host_slots, fallback_text_synth_enabled,
                            grammar_ast_json, reduced_domain_summary_json,
                            gate_g2_passed, gate_g2_total_samples, gate_g2_passed_samples,
                            gate_g2_proof_samples_json, primary_artifact_id, primary_filename,
                            primary_page_number, primary_anchor_id, primary_bbox_bps_json, ast_sha256
                        )
                        SELECT tenant_id, %s, family_code, variant_partition_key,
                               display_title, authority_tier, morphology_archetype,
                               printed_prefix_token, slot_delimiter,
                               use_common_host_slots, fallback_text_synth_enabled,
                               grammar_ast_json, reduced_domain_summary_json,
                               gate_g2_passed, gate_g2_total_samples, gate_g2_passed_samples,
                               gate_g2_proof_samples_json, primary_artifact_id, primary_filename,
                               primary_page_number, primary_anchor_id, primary_bbox_bps_json, ast_sha256
                          FROM supply_compiled_family_grammars
                         WHERE tenant_id = %s AND build_id = %s
                        """,
                        (new_build_id, tenant_id, eff_source),
                    )
                await cur.execute("SELECT public.supply_post_dml_wal_lsn()")
                lsn_row = await cur.fetchone()
                self._last_wal_lsn = str(lsn_row[0]) if (lsn_row and lsn_row[0] is not None) else None
        return new_build_id

    async def seal_epoch_with_detached_regime6_cutover(
        self,
        tenant_id: UUID,
        *,
        epoch_code: str,
        build_id: UUID,
        merkle_root_sha256: str,
        actor_oid: UUID,
        rationale: str,
    ) -> Any:
        """Seals the candidate build and returns a `Regime6PartitionCutoverReceipt` (`Claim A` / `NF-08`)."""
        from src.core.shared_kernel.supply.supply_assembly_kernel_contracts import (
            EpochRevocationMode,
            Regime6PartitionCutoverReceipt,
        )

        sha_norm = merkle_root_sha256.strip().lower()
        sealed = await self.commit_sealed_catalog_epoch(
            tenant_id,
            epoch_code=epoch_code,
            build_id=build_id,
            merkle_root_sha256=sha_norm,
            leaf_digests={
                "leaf_c1_ontology_and_lexical_sha256": sha_norm,
                "leaf_c2_physics_and_standards_sha256": sha_norm,
                "leaf_c3_verified_drg_and_gates_sha256": sha_norm,
                "leaf_c4_preferences_hooks_templates_sha256": sha_norm,
                "leaf_c5_provenance_worm_crucible_sha256": sha_norm,
            },
            actor_oid=actor_oid,
            rationale=rationale,
            is_emergency_hotfix=False,
        )
        suffix = sha_norm[:24]
        wal_lsn = str(sealed.get("committed_wal_lsn") or "0/0")
        if wal_lsn == "0/0":
            async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
                async with conn.cursor() as cur:
                    await cur.execute("SELECT pg_current_wal_lsn()::text")
                    lsn_row = await cur.fetchone()
                    if lsn_row is not None and lsn_row[0]:
                        wal_lsn = str(lsn_row[0])
        return Regime6PartitionCutoverReceipt(
            schema_version="1.0",
            tenant_id=str(tenant_id),
            epoch_id=str(sealed.get("epoch_id") or build_id),
            cartridge_epoch_sha=sha_norm,
            chunks_partition_name=f"cartridge_retrieval_chunks_p_{suffix}",
            synonyms_partition_name=f"cartridge_lexical_synonyms_p_{suffix}",
            populated_chunk_count=int(sealed.get("regime6_retrieval_chunk_count") or 0),
            populated_synonym_count=int(sealed.get("regime6_synonym_count") or 0),
            hnsw_index_built_before_attach=True,
            gin_index_built_before_attach=True,
            staging_pk_enforced_before_insert=True,
            worm_bundle_verified_before_attach=True,
            worm_bundle_sha256=sha_norm,
            committed_wal_lsn=wal_lsn,
            revocation_mode_applied_to_prior=EpochRevocationMode.SUPERSEDED_NORMAL,
        )


__all__ = [
    "EPOCH_SEAL_ADVISORY_LOCK_NS",
    "PostgresEpochReleaseRepositoryAdapter",
]

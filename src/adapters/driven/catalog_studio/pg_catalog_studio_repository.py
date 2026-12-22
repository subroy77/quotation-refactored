"""Pure PostgreSQL 16 Driven Repository & Reference Pack Projector for Catalog Studio (`029.sql` / `058.sql`).

Coordinates (`RULE-03`):
- [Row 1: System of Record + Row 4: System of Engagement x Col 1: Pure PG16 RLS Repository + Gzip Projector]
- Is It a Sidecar?: NO (`0` sidecars, `0` dual-mode pool branches, `0` Tenant #1 literals).
"""

from __future__ import annotations

import asyncio
from collections.abc import Mapping, Sequence
from datetime import UTC, date, datetime, timedelta
from enum import Enum
import gzip
import hashlib
import json
import re
from typing import Any
from uuid import UUID, uuid4

from src.adapters.driven.db.pg_pool import (
    require_pg_pool,
    tenant_scoped_read_tx,
    tenant_scoped_tx,
)
from src.core.contexts.catalog_stewardship.studio_curation.reference_pack_policy import (
    ClientReferencePackEnvelope,
)
from src.core.contexts.catalog_stewardship.studio_curation.steward_rule_studio import (
    RuleSentencePillProjection,
)
from src.core.ports.driven.platform_vault_finops_worm_ports import GovernanceWormNotaryPort
from src.core.ports.driven.studio_lifecycle_ports import (
    CatalogStudioRepositoryPort,
    ClientReferencePackProjectorPort,
    FeedbackFixPreviewRecord,
    FeedbackFixPreviewStorePort,
    ManualQuoteDraftBridgePort,
)
from src.core.shared_kernel.supply.supply_advisory_contracts import (
    AdvisoryQuotaPoolCode,
    CopilotAdvisoryAuditRecord,
    LIVE_DEMAND_PLANE_QUOTA_POOL_NAME,
)
from src.core.shared_kernel.supply.supply_overlay_and_studio_contracts import (
    FeedbackInboxTriageRequestDto,
    FeedbackNoteTriageStatus,
    OverlayRebaseReceiptDto,
    OverlayRebaseVerdict,
)
from src.core.shared_kernel.catalog_studio_signing_contracts import (
    ALLOWED_STUDIO_GOVERNANCE_LANES,
    LANE_1_ROUTINE_STEWARD_1KEY,
    LANE_2_SAFETY_DISTINCT_2KEY,
    LANE_3_EMERGENCY_SOLO_SAFETY_BRAKE,
    MAX_STUDIO_SAFETY_AUTH_AGE_SECONDS,
    REQUIRED_STUDIO_NOTARY_KEY_ROLE_SCOPE,
    CatalogStudioSigningContract,
    ChannelLensPersistenceRecord,
    assert_non_forged_ed25519_sig_hex,
    validate_channel_lens_persistence_record,
)
from src.core.shared_kernel.identity_and_governance import (
    ActorSignatureAttestation,
    BuildSafetyMutationProfile,
)
from src.core.shared_kernel.primitives import JsonObject

_REQUIRED_GOVERNANCE_KEY_ROLE_SCOPE: str = REQUIRED_STUDIO_NOTARY_KEY_ROLE_SCOPE

_PILL_INTENT_TO_OVERLAY_DOMAIN: Mapping[str, str] = {
    "CLAMP_PROCESS_OR_SPAN_BOUND": "PATCH_PHYSICS_BOUND_OR_DIVISOR",
    "BLOCK_INCOMPATIBLE_COMBO": "PATCH_DRG_CONSTRAINT_RULE",
    "INVITE_CUSTOM_ESCAPE_O": "PATCH_DRG_CONSTRAINT_RULE",
    "REQUIRE_COMPANION_INSTRUMENT": "PATCH_DRG_CONSTRAINT_RULE",
    "ADD_MANDATORY_NOTE_OR_OPTION": "ADD_TACIT_SHOP_POLICY_RULE",
}


def _now_utc_iso() -> str:
    return datetime.now(UTC).isoformat()


def _canonical_jcs_bytes(obj: Any) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")


def _sha256_json(obj: Any) -> str:
    return hashlib.sha256(_canonical_jcs_bytes(obj)).hexdigest()


class PostgresCatalogStudioRepositoryAdapter(
    CatalogStudioRepositoryPort,
    ClientReferencePackProjectorPort,
    ManualQuoteDraftBridgePort,
    FeedbackFixPreviewStorePort,
):
    """Pure PostgreSQL 16 implementation of `CatalogStudioRepositoryPort` & `ClientReferencePackProjectorPort`."""

    def __init__(
        self,
        pg_pool: Any,
        *,
        worm_notary: GovernanceWormNotaryPort | None = None,
    ) -> None:
        self._pool = require_pg_pool(pg_pool, owner="PostgresCatalogStudioRepositoryAdapter")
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
            raise PermissionError("NO_ACTIVE_WORKBENCH_GOVERNANCE_NOTARY_KEY")

        return (sig_hex, notary_key_id, payload_sha)

    async def get_or_build_active_reference_pack(
        self,
        tenant_id: UUID,
        *,
        if_none_match_etag: str | None = None,
    ) -> tuple[bool, ClientReferencePackEnvelope, JsonObject | None]:
        """Projects active `Epoch Theta_k` into a `<= 280 KiB` gzipped `Weak-ETag` bundle (`Q-SS-23`, `0` pod-RAM cache)."""
        snap = await self.load_studio_governance_snapshot(tenant_id)
        epoch_code = str(snap.get("active_epoch_code") or "EPOCH-ACTIVE")
        merkle_sha = str(snap.get("active_merkle_root_sha256") or _sha256_json({"tenant_id": str(tenant_id)}))
        ep_seq = int(snap.get("active_epoch_seq") or 1)
        overlays = await self.list_rule_overlays(tenant_id, status_filter="ACTIVE")
        pack_payload: JsonObject = {
            "epoch_code": epoch_code,
            "merkle_root_sha256": merkle_sha,
            "active_families": list(snap.get("active_families") or []),  # type: ignore[arg-type]
            "partner_profiles": list(snap.get("partner_profiles") or []),  # type: ignore[arg-type]
            "legacy_transducers": list(snap.get("legacy_transducers") or []),  # type: ignore[arg-type]
            "consumable_spare_kits": list(snap.get("consumable_spare_kits") or []),  # type: ignore[arg-type]
            "active_steward_overlays": list(overlays),
        }
        raw_json = json.dumps(pack_payload, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
        raw_txt = raw_json.decode("utf-8")
        has_rates = bool(re.search(r'("unit_price"|"inr_price"|\u20b9|\bRs\.\s*\d)', raw_txt))
        has_holdout = "BLIND_HOLDOUT_30" in raw_txt
        gz_bytes = await asyncio.to_thread(gzip.compress, raw_json, 6)
        env = ClientReferencePackEnvelope(
            tenant_id=tenant_id,
            active_epoch_seq=ep_seq,
            merkle_root_sha256=merkle_sha,
            contains_commercial_rates=has_rates,
            contains_holdout_eval_cases=has_holdout,
            payload_gzip_bytes_len=len(gz_bytes),
        )
        env.verify_firewall()
        if if_none_match_etag and if_none_match_etag.strip() == env.weak_etag:
            return (True, env, None)
        return (False, env, pack_payload)

    async def stage_steward_rule_overlay(
        self,
        *,
        tenant_id: UUID,
        proposer_entra_oid: UUID,
        pill_projection: RuleSentencePillProjection,
        authored_via_mode: str,
        human_witness_confirmed: bool,
        resolved_clause_ticket_id: UUID | None = None,
    ) -> JsonObject:
        overlay_id = uuid4()
        from src.core.contexts.catalog_stewardship.studio_curation.steward_rule_studio import (
            classify_rule_intent_governance_lane,
        )

        receipt_id = uuid4()
        pin_id = uuid4()
        fam_u = pill_projection.family_code.strip().upper()
        pill_dict = pill_projection.to_dict() if hasattr(pill_projection, "to_dict") else {"family_code": fam_u}
        prem_sha = _sha256_json(pill_dict)
        lane_val = classify_rule_intent_governance_lane(pill_projection).value
        is_safety = lane_val != LANE_1_ROUTINE_STEWARD_1KEY
        lifecycle_state = "PENDING_SAFETY_COUNTERSIGN" if is_safety else "ACTIVE"
        overlay_domain = _PILL_INTENT_TO_OVERLAY_DOMAIN.get(
            pill_projection.intent_kind.value,
            "ADD_TACIT_SHOP_POLICY_RULE",
        )
        premise_mode = "SHOP_POLICY_DOMAIN_PREMISE"
        rule_addr = f"{pill_projection.intent_kind.value}:{','.join(pill_projection.target_or_blame_slot_ids)}"
        target_path = f"studio_rule:{rule_addr}"
        rationale_txt = pill_projection.consequent_note_or_token or pill_projection.intent_kind.value

        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                sig_hex, notary_key_id, payload_sha = await self._sign_workbench_governance_payload(
                    cur,
                    tenant_id=tenant_id,
                    payload={
                        "tenant_id": str(tenant_id),
                        "overlay_id": str(overlay_id),
                        "family_code": fam_u,
                        "overlay_domain": overlay_domain,
                        "premise_mode": premise_mode,
                        "target_field_path": target_path,
                        "premise_bbox_sha256": prem_sha,
                        "proposer_entra_oid": str(proposer_entra_oid),
                        "governance_lane": lane_val,
                        "pill_projection": pill_dict,
                    },
                    field_label="notary_ed25519_sig_hex",
                )
                if not is_safety:
                    CatalogStudioSigningContract(
                        tenant_id=tenant_id,
                        notary_key_id=notary_key_id,
                        notary_key_role_scope=_REQUIRED_GOVERNANCE_KEY_ROLE_SCOPE,
                        payload_jcs_sha256=payload_sha,
                        governance_lane=LANE_1_ROUTINE_STEWARD_1KEY,
                        proposer_entra_oid=proposer_entra_oid,
                        proposer_ed25519_sig_hex=sig_hex,
                    )
                eff_auth_domain = "t_safety" if is_safety else "t_grammar"
                if lifecycle_state == "ACTIVE":
                    await cur.execute(
                        """
                        UPDATE supply_steward_curation_overlays
                           SET lifecycle_state = 'SUPERSEDED_BY_NEWER_OVERLAY'
                         WHERE tenant_id = %s
                           AND family_code = %s
                           AND variant_partition_key = 'ROOT'
                           AND authority_domain = %s
                           AND target_field_path = %s
                           AND lifecycle_state = 'ACTIVE'
                        """,
                        (tenant_id, fam_u, eff_auth_domain, target_path),
                    )
                await cur.execute(
                    """
                    INSERT INTO supply_steward_curation_overlays (
                        overlay_id, tenant_id, family_code, variant_partition_key,
                        authority_domain, overlay_domain, premise_mode, target_field_path,
                        premise_bbox_sha256, composite_semantic_premise_sha256,
                        overlay_value_json, steward_patched_canonical_val,
                        is_safety_widening_or_bound, lifecycle_state,
                        steward_oid, proposer_entra_oid, steward_pin_id, roles_exercised,
                        notary_ed25519_sig_hex, rationale
                    )
                    VALUES (
                        %s, %s, %s, 'ROOT',
                        %s, %s, %s, %s,
                        %s, %s,
                        %s::jsonb, %s,
                        %s, %s,
                        %s, %s, %s, %s,
                        %s, %s
                    )
                    """,
                    (
                        overlay_id,
                        tenant_id,
                        fam_u,
                        eff_auth_domain,
                        overlay_domain,
                        premise_mode,
                        target_path,
                        prem_sha,
                        prem_sha,
                        json.dumps(pill_dict, default=str),
                        rationale_txt,
                        is_safety,
                        lifecycle_state,
                        proposer_entra_oid,
                        proposer_entra_oid,
                        pin_id,
                        ["CATALOG_STEWARD"],
                        sig_hex,
                        rationale_txt,
                    ),
                )
                await cur.execute(
                    """
                    INSERT INTO supply_steward_rule_authoring_receipts (
                        authoring_receipt_id, tenant_id, overlay_id, family_code,
                        rule_intent_kind, authored_via_mode, resolved_clause_ticket_id,
                        sentence_pill_json, verified_witness_cases_json,
                        witness_cases_claim_check_blob_uri, witness_cases_payload_sha256,
                        dev55_impacted_case_count, routed_governance_lane,
                        check_c4_reachable_pass, check_c8_type_drg_pass,
                        human_witness_confirmed, authored_by_entra_oid
                    )
                    SELECT %s, %s, %s, %s,
                           %s, %s, %s,
                           %s::JSONB, %s::JSONB,
                           NULL, NULL,
                           0, %s,
                           TRUE, TRUE,
                           %s, %s
                     WHERE EXISTS (
                         SELECT 1 FROM supply_steward_curation_overlays WHERE overlay_id = %s
                     )
                    ON CONFLICT (authoring_receipt_id) DO NOTHING
                    """,
                    (
                        receipt_id,
                        tenant_id,
                        overlay_id,
                        fam_u,
                        pill_projection.intent_kind.value,
                        authored_via_mode,
                        resolved_clause_ticket_id,
                        json.dumps(pill_dict, default=str),
                        json.dumps([]),
                        lane_val,
                        human_witness_confirmed,
                        proposer_entra_oid,
                        overlay_id,
                    ),
                )
        overlay_out: JsonObject = {
            "overlay_id": str(overlay_id),
            "authoring_receipt_id": str(receipt_id),
            "family_code": fam_u,
            "lifecycle_state": lifecycle_state,
            "routed_governance_lane": lane_val,
            "proposer_entra_oid": str(proposer_entra_oid),
        }
        return {**overlay_out, "overlay": dict(overlay_out)}

    async def countersign_pending_safety_overlay(
        self,
        *,
        tenant_id: UUID,
        overlay_id: UUID,
        safety_countersigner_entra_oid: UUID,
        safety_auth_age_seconds: int,
    ) -> JsonObject:
        if (
            isinstance(safety_auth_age_seconds, bool)
            or not isinstance(safety_auth_age_seconds, int)
            or not (0 <= safety_auth_age_seconds <= MAX_STUDIO_SAFETY_AUTH_AGE_SECONDS)
        ):
            raise PermissionError("SAFETY_COUNTERSIGN_STEP_UP_EXPIRED")

        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT family_code, variant_partition_key, authority_domain, target_field_path,
                           COALESCE(proposer_entra_oid, steward_oid), trim(notary_ed25519_sig_hex)
                      FROM supply_steward_curation_overlays
                     WHERE tenant_id = %s AND overlay_id = %s
                    """,
                    (tenant_id, overlay_id),
                )
                row = await cur.fetchone()
                if row is None:
                    raise LookupError(f"Overlay {overlay_id} not found")
                fam_c, part_k, auth_d, t_path, proposer_oid_raw, existing_proposer_sig = row
                proposer_oid = UUID(str(proposer_oid_raw))
                if proposer_oid == safety_countersigner_entra_oid:
                    raise PermissionError("CHIRAL_DUAL_CONTROL_VIOLATION: Proposer cannot countersign own safety overlay.")

                sig_hex, notary_key_id, payload_sha = await self._sign_workbench_governance_payload(
                    cur,
                    tenant_id=tenant_id,
                    payload={
                        "tenant_id": str(tenant_id),
                        "overlay_id": str(overlay_id),
                        "proposer_entra_oid": str(proposer_oid),
                        "safety_countersigner_entra_oid": str(safety_countersigner_entra_oid),
                        "safety_auth_age_seconds": safety_auth_age_seconds,
                        "role": "SAFETY_APPROVER",
                    },
                    field_label="safety_countersign_ed25519_sig_hex",
                )
                proposer_sig_norm = assert_non_forged_ed25519_sig_hex(
                    str(existing_proposer_sig or "").strip().lower(),
                    field_label="proposer_ed25519_sig_hex",
                )
                CatalogStudioSigningContract(
                    tenant_id=tenant_id,
                    notary_key_id=notary_key_id,
                    notary_key_role_scope=_REQUIRED_GOVERNANCE_KEY_ROLE_SCOPE,
                    payload_jcs_sha256=payload_sha,
                    governance_lane=LANE_2_SAFETY_DISTINCT_2KEY,
                    proposer_entra_oid=proposer_oid,
                    proposer_ed25519_sig_hex=proposer_sig_norm,
                    countersigner_entra_oid=safety_countersigner_entra_oid,
                    countersigner_auth_age_seconds=safety_auth_age_seconds,
                    countersigner_ed25519_sig_hex=sig_hex,
                )
                await cur.execute(
                    """
                    UPDATE supply_steward_curation_overlays
                       SET lifecycle_state = 'SUPERSEDED_BY_NEWER_OVERLAY'
                     WHERE tenant_id = %s
                       AND family_code = %s
                       AND variant_partition_key = %s
                       AND authority_domain = %s
                       AND target_field_path = %s
                       AND overlay_id <> %s
                       AND lifecycle_state = 'ACTIVE'
                    """,
                    (tenant_id, fam_c, part_k, auth_d, t_path, overlay_id),
                )
                await cur.execute(
                    """
                    UPDATE supply_steward_curation_overlays
                       SET proposer_entra_oid = COALESCE(proposer_entra_oid, steward_oid),
                           safety_countersigner_entra_oid = %s,
                           safety_countersign_ed25519_sig_hex = %s,
                           roles_exercised = %s,
                           lifecycle_state = 'ACTIVE'
                     WHERE tenant_id = %s
                       AND overlay_id = %s
                    """,
                    (
                        safety_countersigner_entra_oid,
                        sig_hex,
                        ["CATALOG_STEWARD", "SAFETY_APPROVER"],
                        tenant_id,
                        overlay_id,
                    ),
                )
        return {
            "overlay_id": str(overlay_id),
            "lifecycle_state": "ACTIVE",
            "safety_countersigner_entra_oid": str(safety_countersigner_entra_oid),
        }

    async def list_rule_overlays(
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
                        SELECT overlay_id, family_code, variant_partition_key, target_field_path,
                               overlay_value_json, lifecycle_state, steward_oid,
                               safety_countersigner_entra_oid, rationale
                          FROM supply_steward_curation_overlays
                         WHERE tenant_id = %s AND lifecycle_state = %s
                         ORDER BY created_at_utc DESC
                        """,
                        (tenant_id, status_filter),
                    )
                else:
                    await cur.execute(
                        """
                        SELECT overlay_id, family_code, variant_partition_key, target_field_path,
                               overlay_value_json, lifecycle_state, steward_oid,
                               safety_countersigner_entra_oid, rationale
                          FROM supply_steward_curation_overlays
                         WHERE tenant_id = %s
                         ORDER BY created_at_utc DESC
                        """,
                        (tenant_id,),
                    )
                rows = await cur.fetchall()
        return tuple(
            {
                "overlay_id": str(r[0]),
                "family_code": str(r[1]),
                "variant_partition_key": str(r[2]),
                "target_field_path": str(r[3]),
                "overlay_value": r[4] if isinstance(r[4], dict) else {},
                "lifecycle_state": str(r[5]),
                "proposer_entra_oid": str(r[6]) if r[6] else None,
                "safety_countersigner_entra_oid": str(r[7]) if r[7] else None,
                "rationale": str(r[8] or ""),
            }
            for r in rows
        )

    async def create_manual_draft_from_reference_cart(
        self,
        *,
        tenant_id: UUID,
        engineer_entra_oid: UUID,
        root_enquiry_id: str,
        line_items: Sequence[JsonObject],
        market_channel_code: str | None = None,
        consultant_profile_id: UUID | None = None,
        buyer_account_profile_id: UUID | None = None,
    ) -> JsonObject:
        draft_id = uuid4()
        valid_until = (date.today() + timedelta(days=30)).isoformat()
        draft_payload: JsonObject = {
            "draft_quote_id": str(draft_id),
            "root_enquiry_id": root_enquiry_id,
            "revision_seq": 1,
            "is_latest_active_revision": True,
            "pinned_epoch_sha256": "0" * 64,
            "pinned_activation_seq": 1,
            "valid_until_date": valid_until,
            "provenance_origin": "MANUAL_DESK_5C_SYNTHESIS",
            "market_channel_code": market_channel_code,
            "consultant_profile_id": str(consultant_profile_id) if consultant_profile_id else None,
            "buyer_account_profile_id": str(buyer_account_profile_id) if buyer_account_profile_id else None,
            "quote_lifecycle_stage": "STAGE_S6_ENGINEERING_DRAFT",
            "line_items": list(line_items),
            "offer_deviation_clauses": [],
            "engineer_entra_oid": str(engineer_entra_oid),
        }
        return await self.save_manual_quote_draft(tenant_id, draft_payload=draft_payload)

    async def record_quote_override_and_settle_stage(
        self,
        *,
        tenant_id: UUID,
        draft_quote_id: UUID,
        engineer_entra_oid: UUID,
        override_payload: JsonObject,
        target_stage: str,
    ) -> JsonObject:
        return await self.update_manual_quote_draft_override(
            tenant_id,
            draft_quote_id=draft_quote_id,
            engineer_entra_oid=engineer_entra_oid,
            override_payload=override_payload,
            target_stage=target_stage,
        )

    async def save_manual_quote_draft(
        self,
        tenant_id: UUID,
        *,
        draft_payload: JsonObject,
    ) -> JsonObject:
        dq_str = str(draft_payload.get("draft_quote_id") or "")
        dq_uuid = UUID(dq_str) if len(dq_str) == 36 else uuid4()
        root_enq = str(draft_payload.get("root_enquiry_id") or f"RFQ-{dq_uuid.hex[:8]}")
        eng_str = str(draft_payload.get("engineer_entra_oid") or "")
        eng_oid = UUID(eng_str) if len(eng_str) == 36 else uuid4()
        cons_str = str(draft_payload.get("consultant_profile_id") or "")
        cons_oid = UUID(cons_str) if len(cons_str) == 36 else None
        buyer_str = str(draft_payload.get("buyer_account_profile_id") or "")
        buyer_oid = UUID(buyer_str) if len(buyer_str) == 36 else None
        valid_until = str(draft_payload.get("valid_until_date") or (date.today() + timedelta(days=30)).isoformat())
        stage = str(draft_payload.get("quote_lifecycle_stage") or "STAGE_S6_ENGINEERING_DRAFT")
        provenance = str(draft_payload.get("provenance_origin") or "MANUAL_DESK_5C_SYNTHESIS")
        raw_channel = str(draft_payload.get("market_channel_code") or "").strip()
        line_json = json.dumps({"line_items": draft_payload.get("line_items") or [], "overrides": draft_payload.get("overrides") or []}, default=str)
        clauses = [str(c) for c in (draft_payload.get("offer_deviation_clauses") or ())]  # type: ignore[union-attr]
        settled_sig = str(draft_payload.get("settled_worm_sig_hex") or "") or None
        settled_at = str(draft_payload.get("settled_at_utc") or "") or None

        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                resolved_channel = raw_channel
                if not resolved_channel:
                    await cur.execute(
                        """
                        SELECT lens_code
                          FROM supply_market_channel_lenses
                         WHERE tenant_id = %s
                           AND is_default_for_tenant = TRUE
                           AND is_active = TRUE
                         LIMIT 1
                        """,
                        (tenant_id,),
                    )
                    ch_row = await cur.fetchone()
                    if ch_row is None:
                        await cur.execute(
                            """
                            SELECT lens_code
                              FROM supply_market_channel_lenses
                             WHERE tenant_id = %s
                               AND is_active = TRUE
                             ORDER BY created_at_utc ASC
                             LIMIT 1
                            """,
                            (tenant_id,),
                        )
                        ch_row = await cur.fetchone()
                    if ch_row is None or not str(ch_row[0] or "").strip():
                        raise LookupError(
                            f"NO_ACTIVE_MARKET_CHANNEL_LENS_FOR_TENANT: tenant_id={tenant_id}"
                        )
                    resolved_channel = str(ch_row[0]).strip()

                await cur.execute(
                    """
                    UPDATE supply_manual_and_sandbox_quote_drafts
                       SET is_latest_active_revision = FALSE
                     WHERE tenant_id = %s
                       AND root_enquiry_id = %s
                       AND draft_quote_id <> %s
                       AND is_latest_active_revision = TRUE
                    """,
                    (tenant_id, root_enq, dq_uuid),
                )
                await cur.execute(
                    """
                    INSERT INTO supply_manual_and_sandbox_quote_drafts (
                        draft_quote_id, tenant_id, root_enquiry_id, revision_seq,
                        is_latest_active_revision, pinned_epoch_sha256, pinned_activation_seq,
                        valid_until_date, provenance_origin, market_channel_code,
                        consultant_profile_id, buyer_account_profile_id, quote_lifecycle_stage,
                        line_items_and_deltas_json, line_items_claim_check_blob_uri, line_items_payload_sha256,
                        offer_deviation_clauses, engineer_entra_oid, settled_worm_sig_hex, settled_at_utc
                    ) VALUES (
                        %s, %s, %s, %s,
                        %s, %s, %s,
                        %s::DATE, %s, %s,
                        %s, %s, %s,
                        %s::JSONB, %s, %s,
                        %s, %s, %s, %s::TIMESTAMPTZ
                    )
                    ON CONFLICT (draft_quote_id) DO UPDATE SET
                        is_latest_active_revision = EXCLUDED.is_latest_active_revision,
                        quote_lifecycle_stage = EXCLUDED.quote_lifecycle_stage,
                        line_items_and_deltas_json = EXCLUDED.line_items_and_deltas_json,
                        offer_deviation_clauses = EXCLUDED.offer_deviation_clauses,
                        settled_worm_sig_hex = EXCLUDED.settled_worm_sig_hex,
                        settled_at_utc = EXCLUDED.settled_at_utc
                    """,
                    (
                        dq_uuid,
                        tenant_id,
                        root_enq,
                        int(draft_payload.get("revision_seq") or 1),
                        bool(draft_payload.get("is_latest_active_revision", True)),
                        str(draft_payload.get("pinned_epoch_sha256") or ("0" * 64)),
                        int(draft_payload.get("pinned_activation_seq") or 1),
                        valid_until,
                        provenance,
                        resolved_channel,
                        cons_oid,
                        buyer_oid,
                        stage,
                        line_json,
                        None,
                        None,
                        clauses,
                        eng_oid,
                        settled_sig,
                        settled_at,
                    ),
                )
        out = dict(draft_payload)
        out["draft_quote_id"] = str(dq_uuid)
        out["root_enquiry_id"] = root_enq
        out["market_channel_code"] = resolved_channel
        out["provenance_origin"] = provenance
        out["quote_lifecycle_stage"] = stage
        return out

    async def list_manual_quote_drafts(
        self,
        tenant_id: UUID,
        *,
        mask_commercial_overrides: bool = False,
    ) -> tuple[JsonObject, ...]:
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT draft_quote_id, root_enquiry_id, revision_seq, is_latest_active_revision,
                           pinned_epoch_sha256, pinned_activation_seq, valid_until_date, provenance_origin,
                           market_channel_code, consultant_profile_id, buyer_account_profile_id,
                           quote_lifecycle_stage, line_items_and_deltas_json, offer_deviation_clauses,
                           engineer_entra_oid, settled_worm_sig_hex, settled_at_utc, created_at_utc
                      FROM supply_manual_and_sandbox_quote_drafts
                     WHERE tenant_id = %s
                     ORDER BY created_at_utc DESC
                    """,
                    (tenant_id,),
                )
                rows = await cur.fetchall()
        out: list[JsonObject] = []
        for r in rows:
            payload_dict = dict(r[12]) if isinstance(r[12], dict) else {}
            if mask_commercial_overrides:
                payload_dict.pop("commercial_discount_pct", None)
                payload_dict.pop("unit_price_inr", None)
            out.append(
                {
                    "draft_quote_id": str(r[0]),
                    "root_enquiry_id": str(r[1]),
                    "revision_seq": int(r[2]),
                    "is_latest_active_revision": bool(r[3]),
                    "pinned_epoch_sha256": str(r[4]).strip(),
                    "pinned_activation_seq": int(r[5]),
                    "valid_until_date": r[6].isoformat() if hasattr(r[6], "isoformat") else str(r[6]),
                    "provenance_origin": str(r[7]),
                    "market_channel_code": str(r[8]),
                    "consultant_profile_id": str(r[9]) if r[9] else None,
                    "buyer_account_profile_id": str(r[10]) if r[10] else None,
                    "quote_lifecycle_stage": str(r[11]),
                    "line_items_and_deltas": payload_dict,
                    "offer_deviation_clauses": [str(x) for x in (r[13] or ())],
                    "engineer_entra_oid": str(r[14]),
                    "settled_worm_sig_hex": str(r[15]) if r[15] else None,
                    "settled_at_utc": r[16].isoformat() if hasattr(r[16], "isoformat") else None,
                    "created_at_utc": r[17].isoformat() if hasattr(r[17], "isoformat") else str(r[17] or ""),
                }
            )
        return tuple(out)

    async def update_manual_quote_draft_override(
        self,
        tenant_id: UUID,
        *,
        draft_quote_id: UUID,
        engineer_entra_oid: UUID,
        override_payload: JsonObject,
        target_stage: str,
    ) -> JsonObject:
        nom_id = uuid4()
        fam_code = str(override_payload.get("family_code") or "GENERIC").upper()
        summary = str(override_payload.get("reason_summary") or "Field override observation")
        fp_sha = _sha256_json({"family": fam_code, "override": dict(override_payload)})
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    UPDATE supply_manual_and_sandbox_quote_drafts
                       SET quote_lifecycle_stage = %s,
                           line_items_and_deltas_json = COALESCE(line_items_and_deltas_json, '{}'::jsonb) || %s::jsonb,
                           settled_at_utc = NOW()
                     WHERE tenant_id = %s AND draft_quote_id = %s
                    """,
                    (target_stage, json.dumps({"latest_override": dict(override_payload)}, default=str), tenant_id, draft_quote_id),
                )
                await cur.execute(
                    """
                    INSERT INTO supply_field_override_nominations (
                        nomination_id, tenant_id, trigger_origin, target_promotion_scope,
                        target_partner_profile_id, candidate_kind, pattern_fingerprint_sha256,
                        family_code, sanitized_trigger_summary, proposed_pill_or_alias_json,
                        distinct_project_ids, distinct_project_count, distinct_engineer_count,
                        distinct_won_po_count, temporal_span_days, short_window_burst_warning,
                        review_status, resolved_by_entra_oid
                    ) VALUES (
                        %s, %s, 'SETTLED_QUOTE_DELTA_RADAR', 'HOUSE_GLOBAL_DEFAULT',
                        NULL, 'PREFERENCE_RANK_SHIFT', %s,
                        %s, %s, %s::JSONB,
                        %s, 1, 1,
                        1, 1, FALSE,
                        'PENDING_STEWARD_REVIEW', NULL
                    )
                    ON CONFLICT (nomination_id) DO NOTHING
                    """,
                    (
                        nom_id,
                        tenant_id,
                        fp_sha,
                        fam_code,
                        summary,
                        json.dumps(dict(override_payload), default=str),
                        [str(draft_quote_id)],
                    ),
                )
        return {
            "draft_quote_id": str(draft_quote_id),
            "quote_lifecycle_stage": target_stage,
            "engineer_entra_oid": str(engineer_entra_oid),
            "nomination_id": str(nom_id),
        }

    async def list_override_nominations(
        self,
        tenant_id: UUID,
    ) -> tuple[JsonObject, ...]:
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT nomination_id, family_code, candidate_kind, sanitized_trigger_summary,
                           distinct_project_count, distinct_engineer_count, distinct_won_po_count,
                           review_status, target_promotion_scope
                      FROM supply_field_override_nominations
                     WHERE tenant_id = %s
                     ORDER BY created_at_utc DESC
                    """,
                    (tenant_id,),
                )
                rows = await cur.fetchall()
        return tuple(
            {
                "nomination_id": str(r[0]),
                "family_code": str(r[1]),
                "candidate_kind": str(r[2]),
                "sanitized_trigger_summary": str(r[3]),
                "distinct_project_count": int(r[4]),
                "distinct_engineer_count": int(r[5]),
                "distinct_won_po_count": int(r[6]),
                "review_status": str(r[7]),
                "target_promotion_scope": str(r[8]),
            }
            for r in rows
        )

    async def save_promoted_nomination(
        self,
        tenant_id: UUID,
        *,
        actor_oid: UUID,
        nomination_id: UUID,
        target_scope: str,
        partner_code: str | None = None,
        slot_overrides: Mapping[str, str] | None = None,
    ) -> JsonObject:
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    UPDATE supply_field_override_nominations
                       SET review_status = 'PROMOTED_TO_SCOPE',
                           target_promotion_scope = %s,
                           resolved_by_entra_oid = %s
                     WHERE tenant_id = %s AND nomination_id = %s
                    """,
                    (target_scope, actor_oid, tenant_id, nomination_id),
                )
                if partner_code:
                    await cur.execute(
                        """
                        INSERT INTO supply_partner_spec_profiles (
                            partner_profile_id, tenant_id, profile_scope_kind,
                            canonical_partner_code, partner_display_name,
                            surface_match_aliases, preference_overrides_json, is_active
                        ) VALUES (%s, %s, 'EPC_CONSULTANT_SPEC', %s, %s, %s, %s::JSONB, TRUE)
                        ON CONFLICT (tenant_id, profile_scope_kind, canonical_partner_code) DO UPDATE SET
                            preference_overrides_json = EXCLUDED.preference_overrides_json
                        """,
                        (
                            uuid4(),
                            tenant_id,
                            partner_code.strip().upper(),
                            partner_code.strip(),
                            [partner_code.strip().upper()],
                            json.dumps(dict(slot_overrides or {})),
                        ),
                    )
        return {
            "nomination_id": str(nomination_id),
            "review_status": "PROMOTED_TO_SCOPE",
            "target_promotion_scope": target_scope,
            "partner_code": partner_code,
        }

    async def record_catalog_feedback_note(
        self,
        tenant_id: UUID,
        *,
        actor_oid: UUID,
        family_code: str,
        feedback_kind: str,
        note_summary: str,
        deep_link_state_hash: str | None = None,
    ) -> JsonObject:
        note_id = uuid4()
        fam_clean = family_code.strip().upper()
        created_iso = _now_utc_iso()
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT trim(merkle_root_sha256)
                      FROM supply_cartridge_epochs
                     WHERE tenant_id = %s AND active_flag = TRUE
                     ORDER BY epoch_seq DESC NULLS LAST
                     LIMIT 1
                    """,
                    (tenant_id,),
                )
                ep_row = await cur.fetchone()
                raw_ep_sha = str(ep_row[0]).strip().lower() if (ep_row and ep_row[0]) else ""
                active_epoch_sha = raw_ep_sha if re.fullmatch(r"[0-9a-f]{64}", raw_ep_sha) else ("0" * 64)

                await cur.execute(
                    """
                    SELECT display_name_snapshot
                      FROM users
                     WHERE tenant_id = %s AND entra_oid = %s
                     LIMIT 1
                    """,
                    (tenant_id, actor_oid),
                )
                u_row = await cur.fetchone()
                submitted_display = (
                    str(u_row[0]).strip()
                    if (u_row and u_row[0] and str(u_row[0]).strip())
                    else "Engineer"
                )

                await cur.execute(
                    """
                    INSERT INTO supply_catalog_feedback_notes (
                        feedback_note_id, tenant_id, active_epoch_sha256, family_code,
                        feedback_kind, note_summary, deep_link_state_hash,
                        submitted_by_entra_oid, submitted_by_display, triage_status
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, 'OPEN_IN_STEWARD_INBOX')
                    ON CONFLICT (feedback_note_id) DO NOTHING
                    """,
                    (
                        note_id,
                        tenant_id,
                        active_epoch_sha,
                        fam_clean,
                        feedback_kind,
                        note_summary,
                        deep_link_state_hash,
                        actor_oid,
                        submitted_display,
                    ),
                )
        return {
            "feedback_note_id": str(note_id),
            "active_epoch_sha256": active_epoch_sha,
            "family_code": fam_clean,
            "feedback_kind": feedback_kind,
            "note_summary": note_summary,
            "deep_link_state_hash": deep_link_state_hash,
            "submitted_by_entra_oid": str(actor_oid),
            "submitted_by_display": submitted_display,
            "triage_status": "OPEN_IN_STEWARD_INBOX",
            "created_at_utc": created_iso,
        }

    async def list_catalog_feedback_notes(
        self,
        tenant_id: UUID,
    ) -> tuple[JsonObject, ...]:
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT feedback_note_id, family_code, feedback_kind, note_summary,
                           deep_link_state_hash, triage_status,
                           submitted_by_entra_oid, submitted_by_display,
                           resolved_overlay_id, triage_rationale, created_at_utc
                      FROM supply_catalog_feedback_notes
                     WHERE tenant_id = %s
                     ORDER BY created_at_utc DESC
                    """,
                    (tenant_id,),
                )
                rows = await cur.fetchall()
        return tuple(
            {
                "feedback_note_id": str(r[0]),
                "family_code": str(r[1]),
                "feedback_kind": str(r[2]),
                "note_summary": str(r[3]),
                "deep_link_state_hash": str(r[4]) if r[4] else None,
                "triage_status": str(r[5]),
                "submitted_by_entra_oid": str(r[6]),
                "submitted_by_display": str(r[7]),
                "resolved_overlay_id": str(r[8]) if r[8] else None,
                "triage_rationale": str(r[9]) if r[9] else None,
                "created_at_utc": r[10].isoformat() if hasattr(r[10], "isoformat") else str(r[10]),
            }
            for r in rows
        )

    async def upsert_studio_catalog_profiles(
        self,
        tenant_id: UUID,
        *,
        market_lenses: Sequence[JsonObject] = (),
        partner_profiles: Sequence[JsonObject] = (),
        spare_kits: Sequence[JsonObject] = (),
        legacy_mappings: Sequence[JsonObject] = (),
        actor_oid: UUID | None = None,
    ) -> dict[str, int]:
        """Persists `supply_market_channel_lenses`, `supply_partner_spec_profiles`, `supply_consumable_spare_kits`, and `supply_legacy_replacement_mappings`."""
        eff_oid = actor_oid or uuid4()
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                for ml in market_lenses:
                    raw_req_tag = ml.get("required_whitelist_scope_tag")
                    raw_boiler = ml.get("auto_promote_boiler_jurisdiction")
                    lens_rec = validate_channel_lens_persistence_record(
                        ChannelLensPersistenceRecord(
                            tenant_id=tenant_id,
                            lens_code=str(ml.get("lens_code") or "").strip().upper(),
                            display_name=str(ml.get("display_name") or "Market Channel Lens").strip(),
                            required_whitelist_scope_tag=(
                                str(raw_req_tag).strip() if raw_req_tag is not None and str(raw_req_tag).strip() else None
                            ),
                            excluded_scope_tags=tuple(
                                str(x).strip() for x in (ml.get("excluded_scope_tags") or ()) if str(x).strip()
                            ),
                            default_unqualified_ex_jurisdiction=str(
                                ml.get("default_unqualified_ex_jurisdiction") or "IECEX_ATEX_GLOBAL"
                            ).strip(),
                            auto_promote_boiler_jurisdiction=(
                                str(raw_boiler).strip() if raw_boiler is not None and str(raw_boiler).strip() else None
                            ),
                            template_pack_binding_code=str(
                                ml.get("template_pack_binding_code") or "ALL_MARKETS"
                            ).strip().upper(),
                            is_default_for_tenant=bool(ml.get("is_default_for_tenant", False)),
                            is_active=bool(ml.get("is_active", True)),
                        )
                    )
                    if lens_rec.is_default_for_tenant and lens_rec.is_active:
                        await cur.execute(
                            """
                            UPDATE supply_market_channel_lenses
                               SET is_default_for_tenant = FALSE
                             WHERE tenant_id = %s
                               AND is_default_for_tenant = TRUE
                               AND is_active = TRUE
                               AND lens_code <> %s
                            """,
                            (tenant_id, lens_rec.lens_code),
                        )
                    await cur.execute(
                        """
                        INSERT INTO supply_market_channel_lenses (
                            tenant_id, lens_code, display_name, required_whitelist_scope_tag,
                            excluded_scope_tags, default_unqualified_ex_jurisdiction,
                            auto_promote_boiler_jurisdiction, template_pack_binding_code,
                            is_default_for_tenant, is_active
                        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                        ON CONFLICT (tenant_id, lens_code) DO UPDATE SET
                            display_name = EXCLUDED.display_name,
                            required_whitelist_scope_tag = EXCLUDED.required_whitelist_scope_tag,
                            excluded_scope_tags = EXCLUDED.excluded_scope_tags,
                            default_unqualified_ex_jurisdiction = EXCLUDED.default_unqualified_ex_jurisdiction,
                            auto_promote_boiler_jurisdiction = EXCLUDED.auto_promote_boiler_jurisdiction,
                            template_pack_binding_code = EXCLUDED.template_pack_binding_code,
                            is_default_for_tenant = EXCLUDED.is_default_for_tenant,
                            is_active = EXCLUDED.is_active
                        """,
                        (
                            lens_rec.tenant_id,
                            lens_rec.lens_code,
                            lens_rec.display_name,
                            lens_rec.required_whitelist_scope_tag,
                            list(lens_rec.excluded_scope_tags),
                            lens_rec.default_unqualified_ex_jurisdiction,
                            lens_rec.auto_promote_boiler_jurisdiction,
                            lens_rec.template_pack_binding_code,
                            lens_rec.is_default_for_tenant,
                            lens_rec.is_active,
                        ),
                    )
                for pp in partner_profiles:
                    await cur.execute(
                        """
                        INSERT INTO supply_partner_spec_profiles (
                            partner_profile_id, tenant_id, profile_scope_kind,
                            canonical_partner_code, partner_display_name,
                            surface_match_aliases, preference_overrides_json, is_active
                        ) VALUES (%s, %s, %s, %s, %s, %s, %s::JSONB, TRUE)
                        ON CONFLICT (tenant_id, profile_scope_kind, canonical_partner_code) DO UPDATE SET
                            partner_display_name = EXCLUDED.partner_display_name,
                            surface_match_aliases = EXCLUDED.surface_match_aliases,
                            preference_overrides_json = EXCLUDED.preference_overrides_json
                        """,
                        (
                            uuid4(),
                            tenant_id,
                            str(pp.get("profile_scope_kind", "CONSULTANT_SPEC_STANDARD")),
                            str(pp.get("canonical_partner_code", "PARTNER_STD")),
                            str(pp.get("partner_display_name", "Partner Profile")),
                            list(pp.get("surface_match_aliases") or []),
                            json.dumps(pp.get("preference_overrides") or {}),
                        ),
                    )
                for sk in spare_kits:
                    await cur.execute(
                        """
                        INSERT INTO supply_consumable_spare_kits (
                            tenant_id, host_family_code, spare_kit_category,
                            kit_code_template, kit_description_template, sizing_parameters_required, is_active
                        ) VALUES (%s, %s, %s, %s, %s, %s, TRUE)
                        ON CONFLICT (tenant_id, host_family_code, spare_kit_category) DO UPDATE SET
                            kit_code_template = EXCLUDED.kit_code_template,
                            kit_description_template = EXCLUDED.kit_description_template,
                            sizing_parameters_required = EXCLUDED.sizing_parameters_required
                        """,
                        (
                            tenant_id,
                            str(sk.get("host_family_code", "GENERIC")),
                            str(sk.get("spare_kit_category", "SPARE_SEAL_OR_GASKET_SET")),
                            str(sk.get("kit_code_template", "SPARE-KIT")),
                            str(sk.get("kit_description_template", "Standard Spare Kit")),
                            list(sk.get("sizing_parameters_required") or []),
                        ),
                    )
                for lm in legacy_mappings:
                    raw_gran = str(lm.get("mapping_granularity") or "LEGACY_FAMILY_PREFIX")
                    raw_inter = str(
                        lm.get("interchangeability_class") or "DROP_IN_1_TO_1_INTERCHANGEABLE"
                    )
                    raw_target_fam = (
                        None
                        if raw_inter == "OBSOLETE_NO_DIRECT_EQUIVALENT_RND_HOLD"
                        else str(lm.get("target_modern_family_code") or "MODERN-SERIES")
                    )
                    raw_warn = str(lm.get("fitment_delta_warning_note") or "").strip()
                    if len(raw_warn) < 8:
                        raw_warn = "Direct replacement verified against catalog."
                    await cur.execute(
                        """
                        INSERT INTO supply_legacy_replacement_mappings (
                            tenant_id, mapping_granularity, legacy_family_prefix,
                            legacy_slot_id, legacy_token_code, lifecycle_state,
                            target_modern_family_code, slot_remap_payload_json,
                            interchangeability_class, fitment_delta_warning_note,
                            routed_governance_lane, is_active, authored_by_entra_oid, safety_countersigned_oid
                        ) VALUES (
                            %s, %s, %s,
                            %s, %s, %s,
                            %s, %s::JSONB,
                            %s, %s,
                            %s, TRUE, %s, NULL
                        )
                        ON CONFLICT DO NOTHING
                        """,
                        (
                            tenant_id,
                            raw_gran,
                            str(lm.get("legacy_family_prefix", "OLD-SERIES")),
                            lm.get("legacy_slot_id") if raw_gran == "RETIRED_SLOT_TOKEN" else None,
                            lm.get("legacy_token_code") if raw_gran == "RETIRED_SLOT_TOKEN" else None,
                            str(lm.get("lifecycle_state", "DEPRECATED_LEGACY_DECODE_ONLY")),
                            raw_target_fam,
                            json.dumps(lm.get("slot_remap_payload") or {}),
                            raw_inter,
                            raw_warn,
                            str(lm.get("routed_governance_lane", LANE_1_ROUTINE_STEWARD_1KEY)),
                            eff_oid,
                        ),
                    )
        return {
            "market_lenses": len(market_lenses),
            "partner_profiles": len(partner_profiles),
            "spare_kits": len(spare_kits),
            "legacy_mappings": len(legacy_mappings),
        }

    async def record_three_lane_epoch_transition(
        self,
        tenant_id: UUID,
        *,
        mutation_profile: BuildSafetyMutationProfile,
        proposer_attestation: ActorSignatureAttestation | None,
        safety_countersigner_attestation: ActorSignatureAttestation | None,
        seal_event_kind: str,
        in_flight_quote_mode: str,
        transition_payload: JsonObject,
    ) -> JsonObject:
        proposal_id = uuid4()
        seal_id = uuid4()
        merkle_sha = str(transition_payload.get("promoted_merkle_root_sha256") or _sha256_json(transition_payload))
        lane_str = str(transition_payload.get("governance_lane") or LANE_1_ROUTINE_STEWARD_1KEY)
        if lane_str not in ALLOWED_STUDIO_GOVERNANCE_LANES:
            raise ValueError(f"INVALID_GOVERNANCE_LANE:{lane_str}")
        prop_status = str(transition_payload.get("proposal_status") or "COUNTERSIGNED_SEALED")
        prop_oid = proposer_attestation.entra_oid if proposer_attestation else None
        prop_age = proposer_attestation.auth_age_seconds if proposer_attestation else 0
        safety_oid = safety_countersigner_attestation.entra_oid if safety_countersigner_attestation else None
        safety_age = safety_countersigner_attestation.auth_age_seconds if safety_countersigner_attestation else None
        break_glass = bool(transition_payload.get("break_glass_dual_hat_used", False))
        seal_sha = _sha256_json({"seal_id": str(seal_id), "merkle": merkle_sha, "kind": seal_event_kind})

        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                if prop_status == "PENDING_SAFETY_COUNTERSIGN":
                    await cur.execute(
                        """
                        UPDATE supply_pending_lane2_epoch_proposals
                           SET proposal_status = 'SUPERSEDED'
                         WHERE tenant_id = %s
                           AND proposal_status = 'PENDING_SAFETY_COUNTERSIGN'
                        """,
                        (tenant_id,),
                    )
                await cur.execute(
                    """
                    INSERT INTO supply_pending_lane2_epoch_proposals (
                        proposal_id, tenant_id, candidate_epoch_id, proposer_entra_oid,
                        proposer_auth_age_seconds, required_lane, mutation_profile_json,
                        proposal_status, countersigned_at_utc
                    ) VALUES (
                        %s, %s, %s, %s,
                        %s, %s, %s::JSONB,
                        %s, CASE WHEN %s = 'COUNTERSIGNED_SEALED' THEN NOW() ELSE NULL END
                    )
                    ON CONFLICT (proposal_id) DO UPDATE SET
                        proposal_status = EXCLUDED.proposal_status,
                        countersigned_at_utc = EXCLUDED.countersigned_at_utc
                    """,
                    (
                        proposal_id,
                        tenant_id,
                        str(transition_payload.get("candidate_epoch_id") or "EPOCH-CANDIDATE"),
                        prop_oid or safety_oid or uuid4(),
                        prop_age,
                        lane_str,
                        json.dumps(mutation_profile.__dict__, default=str),
                        prop_status,
                        prop_status,
                    ),
                )
                if prop_status != "PENDING_SAFETY_COUNTERSIGN":
                    if self._worm_notary is None:
                        raise PermissionError("NO_ACTIVE_WORKBENCH_GOVERNANCE_NOTARY_KEY")

                    proposer_sig_hex: str | None = None
                    safety_sig_hex: str | None = None
                    notary_key_id: str | None = None

                    if prop_oid is not None:
                        proposer_sig_hex, notary_key_id, _p_sha = await self._sign_workbench_governance_payload(
                            cur,
                            tenant_id=tenant_id,
                            payload={
                                "tenant_id": str(tenant_id),
                                "promotion_seal_id": str(seal_id),
                                "seal_event_kind": seal_event_kind,
                                "governance_lane": lane_str,
                                "in_flight_quote_mode": in_flight_quote_mode,
                                "promoted_merkle_root_sha256": merkle_sha,
                                "seal_jcs_sha256": seal_sha,
                                "actor_role": "PROPOSER",
                                "proposer_entra_oid": str(prop_oid),
                            },
                            field_label="proposer_ed25519_sig_hex",
                        )

                    if safety_oid is not None:
                        safety_sig_hex, safety_key_id, _s_sha = await self._sign_workbench_governance_payload(
                            cur,
                            tenant_id=tenant_id,
                            payload={
                                "tenant_id": str(tenant_id),
                                "promotion_seal_id": str(seal_id),
                                "seal_event_kind": seal_event_kind,
                                "governance_lane": lane_str,
                                "in_flight_quote_mode": in_flight_quote_mode,
                                "promoted_merkle_root_sha256": merkle_sha,
                                "seal_jcs_sha256": seal_sha,
                                "actor_role": "SAFETY_APPROVER",
                                "safety_approver_entra_oid": str(safety_oid),
                                "safety_auth_age_seconds": safety_age,
                            },
                            field_label="safety_ed25519_sig_hex",
                        )
                        notary_key_id = notary_key_id or safety_key_id

                    if notary_key_id is None:
                        raise PermissionError("NO_ACTIVE_WORKBENCH_GOVERNANCE_NOTARY_KEY")

                    CatalogStudioSigningContract(
                        tenant_id=tenant_id,
                        notary_key_id=notary_key_id,
                        notary_key_role_scope=_REQUIRED_GOVERNANCE_KEY_ROLE_SCOPE,
                        payload_jcs_sha256=seal_sha,
                        governance_lane=lane_str,
                        proposer_entra_oid=prop_oid,
                        proposer_ed25519_sig_hex=proposer_sig_hex,
                        countersigner_entra_oid=safety_oid,
                        countersigner_auth_age_seconds=safety_age,
                        countersigner_ed25519_sig_hex=safety_sig_hex,
                        break_glass_dual_hat_used=break_glass,
                    )

                    build_id_raw = str(transition_payload.get("build_id") or "")
                    eff_build_id: UUID | None = None
                    if len(build_id_raw) == 36:
                        await cur.execute(
                            "SELECT 1 FROM supply_compilation_builds WHERE tenant_id = %s AND build_id = %s",
                            (tenant_id, UUID(build_id_raw)),
                        )
                        if await cur.fetchone() is not None:
                            eff_build_id = UUID(build_id_raw)
                    await cur.execute(
                        """
                        INSERT INTO supply_epoch_promotion_seals (
                            promotion_seal_id, tenant_id, notary_key_id, seal_event_kind,
                            build_id, promoted_merkle_root_sha256, worm_bundle_blob_uri, worm_bundle_sha256,
                            governance_lane, in_flight_quote_mode, rollback_restored_from_epoch_sha256,
                            proposer_entra_oid, proposer_ed25519_sig_hex,
                            safety_approver_entra_oid, safety_auth_age_seconds, safety_ed25519_sig_hex,
                            break_glass_dual_hat_used, seal_jcs_sha256
                        ) VALUES (
                            %s, %s, %s, %s,
                            %s, %s, %s, %s,
                            %s, %s, %s,
                            %s, %s,
                            %s, %s, %s,
                            %s, %s
                        )
                        ON CONFLICT DO NOTHING
                        """,
                        (
                            seal_id,
                            tenant_id,
                            notary_key_id,
                            seal_event_kind,
                            eff_build_id,
                            merkle_sha,
                            f"blob://supply-worm-templates/{tenant_id}/{merkle_sha}.tar.zst",
                            merkle_sha,
                            lane_str,
                            in_flight_quote_mode,
                            transition_payload.get("rollback_restored_from_epoch_sha256"),
                            prop_oid,
                            proposer_sig_hex,
                            safety_oid,
                            safety_age,
                            safety_sig_hex,
                            break_glass,
                            seal_sha,
                        ),
                    )
        return {
            "proposal_id": str(proposal_id),
            "promotion_seal_id": str(seal_id),
            "seal_event_kind": seal_event_kind,
            "governance_lane": lane_str,
            "proposal_status": prop_status,
            "promoted_merkle_root_sha256": merkle_sha,
        }

    async def get_active_epoch_binding_async(
        self,
        tenant_id: UUID,
    ) -> tuple[str, int]:
        """Returns active `(merkle_root_sha256_or_epoch_code, epoch_seq)` in a read-only transaction."""
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT trim(merkle_root_sha256), COALESCE(epoch_seq, 0)
                      FROM supply_cartridge_epochs
                     WHERE tenant_id = %s AND active_flag = TRUE
                     ORDER BY epoch_seq DESC NULLS LAST
                     LIMIT 1
                    """,
                    (tenant_id,),
                )
                row = await cur.fetchone()
        if row is not None:
            return (str(row[0] or "EPOCH-UNSEALED"), int(row[1] or 0))
        return ("EPOCH-UNSEALED", 0)

    async def load_studio_governance_snapshot(
        self,
        tenant_id: UUID,
    ) -> JsonObject:
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT u.entra_oid,
                           u.display_name_snapshot,
                           u.upn_snapshot,
                           COALESCE(
                               array_agg(g.role_code ORDER BY g.role_code) FILTER (WHERE g.role_code IS NOT NULL),
                               '{}'::TEXT[]
                           ) AS roles
                      FROM users u
                      LEFT JOIN user_role_grants g
                        ON g.tenant_id = u.tenant_id
                       AND g.entra_oid = u.entra_oid
                     WHERE u.tenant_id = %s
                       AND u.is_active = TRUE
                     GROUP BY u.entra_oid, u.display_name_snapshot, u.upn_snapshot
                     ORDER BY u.display_name_snapshot ASC
                    """,
                    (tenant_id,),
                )
                roster_rows = await cur.fetchall()

                await cur.execute(
                    """
                    SELECT epoch_code, trim(merkle_root_sha256), epoch_seq
                      FROM supply_cartridge_epochs
                     WHERE tenant_id = %s AND active_flag = TRUE
                     LIMIT 1
                    """,
                    (tenant_id,),
                )
                ep_row = await cur.fetchone()

                await cur.execute(
                    """
                    SELECT lens_code, display_name, required_whitelist_scope_tag,
                           excluded_scope_tags, default_unqualified_ex_jurisdiction,
                           auto_promote_boiler_jurisdiction, template_pack_binding_code,
                           is_default_for_tenant, is_active
                      FROM supply_market_channel_lenses
                     WHERE tenant_id = %s AND is_active = TRUE
                    """,
                    (tenant_id,),
                )
                lens_rows = await cur.fetchall()

                await cur.execute(
                    """
                    SELECT partner_profile_id, profile_scope_kind, canonical_partner_code,
                           partner_display_name, surface_match_aliases, preference_overrides_json
                      FROM supply_partner_spec_profiles
                     WHERE tenant_id = %s AND is_active = TRUE
                    """,
                    (tenant_id,),
                )
                partner_rows = await cur.fetchall()

                await cur.execute(
                    """
                    SELECT host_family_code, spare_kit_category, kit_code_template,
                           kit_description_template, sizing_parameters_required
                      FROM supply_consumable_spare_kits
                     WHERE tenant_id = %s AND is_active = TRUE
                    """,
                    (tenant_id,),
                )
                kit_rows = await cur.fetchall()

                await cur.execute(
                    """
                    SELECT mapping_granularity, legacy_family_prefix, lifecycle_state,
                           target_modern_family_code, slot_remap_payload_json, interchangeability_class,
                           legacy_slot_id, legacy_token_code, fitment_delta_warning_note
                      FROM supply_legacy_replacement_mappings
                     WHERE tenant_id = %s AND is_active = TRUE
                    """,
                    (tenant_id,),
                )
                leg_rows = await cur.fetchall()

                await cur.execute(
                    """
                    SELECT g.family_code, g.display_title, g.authority_tier,
                           g.morphology_archetype, g.grammar_ast_json,
                           g.primary_filename, g.primary_page_number
                      FROM public.supply_compiled_family_grammars g
                      JOIN public.supply_cartridge_epochs e
                        ON e.tenant_id = g.tenant_id
                       AND e.source_build_id = g.build_id
                     WHERE g.tenant_id = %s
                       AND e.active_flag = TRUE
                     ORDER BY g.family_code ASC
                    """,
                    (tenant_id,),
                )
                sealed_fam_rows = await cur.fetchall()

                await cur.execute(
                    """
                    SELECT g.family_code, g.display_title, g.authority_tier,
                           g.morphology_archetype, g.grammar_ast_json,
                           g.primary_filename, g.primary_page_number
                      FROM public.supply_compiled_family_grammars g
                     WHERE g.tenant_id = %s
                       AND g.build_id = (
                           SELECT b.build_id
                             FROM public.supply_compilation_builds b
                            WHERE b.tenant_id = %s
                            ORDER BY (b.build_state = 'DRAFT_ROLLING') DESC, b.created_at_utc DESC
                            LIMIT 1
                       )
                     ORDER BY g.family_code ASC
                    """,
                    (tenant_id, tenant_id),
                )
                draft_fam_rows = await cur.fetchall()

                await cur.execute(
                    """
                    SELECT proposal_id, candidate_epoch_id, proposer_entra_oid,
                           proposer_auth_age_seconds, required_lane,
                           mutation_profile_json, created_at_utc
                      FROM supply_pending_lane2_epoch_proposals
                     WHERE tenant_id = %s
                       AND proposal_status = 'PENDING_SAFETY_COUNTERSIGN'
                     ORDER BY created_at_utc DESC
                     LIMIT 1
                    """,
                    (tenant_id,),
                )
                pending_prop_row = await cur.fetchone()
                pending_epoch_prop: JsonObject | None = None
                if pending_prop_row is not None:
                    mut_obj = pending_prop_row[5]
                    if isinstance(mut_obj, str):
                        try:
                            mut_obj = json.loads(mut_obj)
                        except ValueError:
                            mut_obj = {}
                    mut_dict = dict(mut_obj) if isinstance(mut_obj, Mapping) else {}
                    pending_epoch_prop = {
                        "proposal_id": str(pending_prop_row[0]),
                        "tenant_id": str(tenant_id),
                        "candidate_epoch_id": str(pending_prop_row[1]),
                        "candidate_state_sha256": str(
                            mut_dict.get("candidate_state_sha256") or pending_prop_row[1] or ""
                        ),
                        "seal_event_kind": str(mut_dict.get("seal_event_kind") or "PROMOTE_NEW_EPOCH"),
                        "proposer_entra_oid": str(pending_prop_row[2]),
                        "proposer_display_name": str(mut_dict.get("proposer_display_name") or ""),
                        "proposer_auth_age_seconds": int(pending_prop_row[3] or 0),
                        "proposer_token_uti": str(mut_dict.get("proposer_token_uti") or ""),
                        "proposer_roles": list(mut_dict.get("proposer_roles") or ()),
                        "required_lane": str(pending_prop_row[4]),
                        "staged_at_utc": (
                            pending_prop_row[6].isoformat()
                            if hasattr(pending_prop_row[6], "isoformat")
                            else str(pending_prop_row[6] or "")
                        ),
                    }

        def _project_grammar_rows(rows_in: Sequence[Sequence[object]]) -> list[JsonObject]:
            projected: list[JsonObject] = []
            for fr in rows_in:
                ast_obj = fr[4] if isinstance(fr[4], Mapping) else {}
                host_slots = ast_obj.get("host_slots") if isinstance(ast_obj, Mapping) else ()
                kws = ast_obj.get("keywords_for_routing") if isinstance(ast_obj, Mapping) else ()
                apps = ast_obj.get("application_descriptions") if isinstance(ast_obj, Mapping) else ()
                dim_rules = ast_obj.get("dimensional_rules") if isinstance(ast_obj, Mapping) else ()
                cited = (
                    [f"{fr[5]} p.{int(fr[6] or 1)}"]  # type: ignore[arg-type]
                    if fr[5]
                    else [f"{str(fr[0]).upper()}.pdf p.1"]
                )
                projected.append(
                    {
                        "family_id": str(fr[0]).upper(),
                        "display_title": str(fr[1] or fr[0]),
                        "authority_tier": str(fr[2] or "TIER_C1_PRIMARY"),
                        "morphology_archetype": str(fr[3] or "M1_POSITIONAL_SLOT_CHAIN"),
                        "host_slots": (
                            list(host_slots)
                            if isinstance(host_slots, Sequence) and not isinstance(host_slots, (str, bytes))
                            else []
                        ),
                        "keywords_for_routing": (
                            [str(k) for k in kws]
                            if isinstance(kws, Sequence) and not isinstance(kws, (str, bytes))
                            else []
                        ),
                        "application_descriptions": (
                            [str(a) for a in apps]
                            if isinstance(apps, Sequence) and not isinstance(apps, (str, bytes))
                            else []
                        ),
                        "dimensional_rules": (
                            list(dim_rules)
                            if isinstance(dim_rules, Sequence) and not isinstance(dim_rules, (str, bytes))
                            else []
                        ),
                        "cited_pages": cited,
                    }
                )
            return projected

        active_fams_out = _project_grammar_rows(sealed_fam_rows)
        draft_fams_out = _project_grammar_rows(draft_fam_rows)

        return {
            "active_epoch_code": str(ep_row[0]) if ep_row else "AWAITING-FIRST-SEAL",
            "active_merkle_root_sha256": str(ep_row[1]) if ep_row else ("0" * 64),
            "active_epoch_seq": max(1, int(ep_row[2] or 1)) if ep_row else 0,
            "pending_epoch_proposal": pending_epoch_prop,
            "promotion_seals": [],
            "active_families": active_fams_out,
            "draft_families": draft_fams_out,
            "roster_members": [
                {
                    "entra_oid": str(r[0]),
                    "display_name": str(r[1]),
                    "upn": str(r[2] or ""),
                    "roles": [str(x) for x in (r[3] or ())],
                }
                for r in roster_rows
            ],
            "market_lenses": [
                {
                    "lens_code": str(r[0]),
                    "display_name": str(r[1]),
                    "required_whitelist_scope_tag": str(r[2]) if r[2] is not None else None,
                    "excluded_scope_tags": [str(x) for x in (r[3] or ())],
                    "default_unqualified_ex_jurisdiction": str(r[4]),
                    "auto_promote_boiler_jurisdiction": str(r[5]) if r[5] is not None else None,
                    "template_pack_binding_code": str(r[6]),
                    "is_default_for_tenant": bool(r[7]),
                    "is_active": bool(r[8]),
                }
                for r in lens_rows
            ],
            "partner_profiles": [
                {
                    "partner_profile_id": str(r[0]),
                    "profile_scope_kind": str(r[1]),
                    "canonical_partner_code": str(r[2]),
                    "partner_display_name": str(r[3]),
                    "surface_match_aliases": [str(x) for x in (r[4] or ())],
                    "preference_overrides": r[5] if isinstance(r[5], dict) else {},
                }
                for r in partner_rows
            ],
            "consumable_spare_kits": [
                {
                    "host_family_code": str(r[0]),
                    "spare_kit_category": str(r[1]),
                    "kit_code_template": str(r[2]),
                    "kit_description_template": str(r[3]),
                    "sizing_parameters_required": [str(x) for x in (r[4] or ())],
                }
                for r in kit_rows
            ],
            "legacy_transducers": [
                {
                    "mapping_granularity": str(r[0]),
                    "legacy_family_prefix": str(r[1]),
                    "lifecycle_state": str(r[2]),
                    "target_modern_family_code": str(r[3]) if r[3] is not None else None,
                    "slot_remap_payload": r[4] if isinstance(r[4], dict) else {},
                    "interchangeability_class": str(r[5]),
                    "legacy_slot_id": str(r[6]) if r[6] is not None else None,
                    "legacy_token_code": str(r[7]) if r[7] is not None else None,
                    "fitment_delta_warning_note": str(r[8] or ""),
                }
                for r in leg_rows
            ],
        }

    async def load_studio_governance_snapshot_typed_async(
        self,
        tenant_id: UUID,
    ) -> Any:
        from src.core.shared_kernel.supply.supply_port_detox_contracts import StudioOverviewDto

        raw = await self.load_studio_governance_snapshot(tenant_id)
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT
                        COUNT(*) FILTER (WHERE lifecycle_state <> 'ACTIVE'),
                        COUNT(*) FILTER (WHERE lifecycle_state = 'PENDING_SAFETY_COUNTERSIGN')
                      FROM public.supply_steward_curation_overlays
                     WHERE tenant_id = %s
                    """,
                    (tenant_id,),
                )
                ov_row = await cur.fetchone()
                pending_ov_cnt = int(ov_row[0] or 0) if ov_row else 0
                pending_safety_cnt = int(ov_row[1] or 0) if ov_row else 0

                await cur.execute(
                    """
                    SELECT COUNT(*)
                      FROM public.supply_catalog_feedback_notes
                     WHERE tenant_id = %s
                       AND triage_status = 'OPEN_IN_STEWARD_INBOX'
                    """,
                    (tenant_id,),
                )
                fb_row = await cur.fetchone()
                open_fb_cnt = int(fb_row[0] or 0) if fb_row else 0

                await cur.execute(
                    """
                    SELECT COUNT(*)
                      FROM public.supply_manual_quote_drafts
                     WHERE tenant_id = %s
                    """,
                    (tenant_id,),
                )
                dr_row = await cur.fetchone()
                draft_cnt = int(dr_row[0] or 0) if dr_row else 0

        return StudioOverviewDto(
            tenant_id=str(tenant_id),
            active_epoch_code=str(raw.get("active_epoch_code") or "EPOCH-UNSEALED"),
            compiled_family_count=len(raw.get("active_families") or ()),
            pending_overlay_count=max(pending_ov_cnt, pending_safety_cnt),
            pending_safety_countersign_count=pending_safety_cnt,
            open_feedback_note_count=open_fb_cnt,
            manual_quote_draft_count=draft_cnt,
            roster_member_count=len(raw.get("roster_members") or ()),
            committed_wal_lsn=self._last_wal_lsn,
        )

    async def save_overlay_rebase_receipts_async(
        self,
        tenant_id: UUID,
        *,
        receipts: Sequence[OverlayRebaseReceiptDto],
    ) -> int:
        if not receipts:
            return 0
        saved = 0
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                for rec in receipts:
                    rec_tid = UUID(str(rec.tenant_id))
                    if rec_tid != tenant_id:
                        raise PermissionError("TENANT_ISOLATION_BREACH:overlay_rebase_receipt")
                    verdict_val = (
                        rec.rebase_verdict.value
                        if isinstance(rec.rebase_verdict, Enum)
                        else str(rec.rebase_verdict)
                    )
                    evaluated_dt = datetime.fromisoformat(
                        str(rec.evaluated_at_utc).replace("Z", "+00:00")
                    )
                    await cur.execute(
                        """
                        INSERT INTO public.supply_overlay_rebase_receipts (
                            rebase_receipt_id, tenant_id, build_id, overlay_id,
                            family_code, variant_partition_key, rebase_verdict,
                            prior_semantic_premise_sha256, new_semantic_premise_sha256,
                            rebound_hover_anchor_id, requires_safety_approver,
                            safety_precedence_override_triggered, resolved_by_overlay_id,
                            evaluated_at_utc
                        ) VALUES (
                            %s, %s, %s, %s,
                            %s, %s, %s,
                            %s, %s,
                            %s, %s,
                            %s, %s,
                            %s
                        )
                        ON CONFLICT (tenant_id, build_id, overlay_id) DO UPDATE SET
                            rebase_verdict = EXCLUDED.rebase_verdict,
                            prior_semantic_premise_sha256 = EXCLUDED.prior_semantic_premise_sha256,
                            new_semantic_premise_sha256 = EXCLUDED.new_semantic_premise_sha256,
                            rebound_hover_anchor_id = EXCLUDED.rebound_hover_anchor_id,
                            requires_safety_approver = EXCLUDED.requires_safety_approver,
                            safety_precedence_override_triggered = EXCLUDED.safety_precedence_override_triggered,
                            resolved_by_overlay_id = EXCLUDED.resolved_by_overlay_id,
                            evaluated_at_utc = EXCLUDED.evaluated_at_utc
                        """,
                        (
                            UUID(str(rec.rebase_receipt_id)),
                            tenant_id,
                            UUID(str(rec.build_id)),
                            UUID(str(rec.overlay_id)),
                            str(rec.family_code).strip().upper(),
                            str(rec.variant_partition_key).strip(),
                            verdict_val,
                            str(rec.prior_semantic_premise_sha256).strip().lower(),
                            (
                                str(rec.new_semantic_premise_sha256).strip().lower()
                                if rec.new_semantic_premise_sha256 is not None
                                else None
                            ),
                            UUID(str(rec.rebound_hover_anchor_id)) if rec.rebound_hover_anchor_id else None,
                            bool(rec.requires_safety_approver),
                            bool(rec.safety_precedence_override_triggered),
                            UUID(str(rec.resolved_by_overlay_id)) if rec.resolved_by_overlay_id else None,
                            evaluated_dt,
                        ),
                    )
                    saved += 1
        return saved

    async def list_overlay_rebase_receipts_async(
        self,
        tenant_id: UUID,
        *,
        build_id: UUID,
        verdict_filter: OverlayRebaseVerdict | None = None,
    ) -> tuple[OverlayRebaseReceiptDto, ...]:
        vf = (
            verdict_filter.value
            if isinstance(verdict_filter, Enum)
            else (str(verdict_filter) if verdict_filter is not None else None)
        )
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT rebase_receipt_id, tenant_id, build_id, overlay_id,
                           family_code, variant_partition_key, rebase_verdict,
                           trim(prior_semantic_premise_sha256),
                           CASE WHEN new_semantic_premise_sha256 IS NULL THEN NULL ELSE trim(new_semantic_premise_sha256) END,
                           rebound_hover_anchor_id, requires_safety_approver,
                           COALESCE(safety_precedence_override_triggered, FALSE),
                           resolved_by_overlay_id, evaluated_at_utc
                      FROM public.supply_overlay_rebase_receipts
                     WHERE tenant_id = %s
                       AND build_id = %s
                       AND (%s::TEXT IS NULL OR rebase_verdict = %s::TEXT)
                     ORDER BY family_code ASC, overlay_id ASC
                    """,
                    (tenant_id, build_id, vf, vf),
                )
                rows = await cur.fetchall()
        out: list[OverlayRebaseReceiptDto] = []
        for r in rows:
            dt_val = r[13]
            if isinstance(dt_val, datetime):
                iso_str = dt_val.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
            else:
                iso_str = str(dt_val)
            out.append(
                OverlayRebaseReceiptDto(
                    rebase_receipt_id=str(r[0]).lower(),
                    tenant_id=str(r[1]).lower(),
                    build_id=str(r[2]).lower(),
                    overlay_id=str(r[3]).lower(),
                    family_code=str(r[4]).strip().upper(),
                    variant_partition_key=str(r[5]).strip(),
                    rebase_verdict=OverlayRebaseVerdict(str(r[6])),
                    prior_semantic_premise_sha256=str(r[7]).lower(),
                    new_semantic_premise_sha256=str(r[8]).lower() if r[8] is not None else None,
                    rebound_hover_anchor_id=str(r[9]).lower() if r[9] is not None else None,
                    requires_safety_approver=bool(r[10]),
                    safety_precedence_override_triggered=bool(r[11]),
                    resolved_by_overlay_id=str(r[12]).lower() if r[12] is not None else None,
                    evaluated_at_utc=iso_str,
                )
            )
        return tuple(out)

    async def triage_feedback_note_to_overlay_async(
        self,
        *,
        request: FeedbackInboxTriageRequestDto,
        resolved_overlay_id: UUID | None,
        new_triage_status: FeedbackNoteTriageStatus,
    ) -> FeedbackNoteTriageStatus:
        tid = UUID(str(request.tenant_id))
        note_id = UUID(str(request.feedback_note_id))
        actor_oid = UUID(str(request.actor_entra_oid))
        linked_prop_id = (
            UUID(str(request.linked_diagnostic_proposal_id))
            if request.linked_diagnostic_proposal_id is not None
            else None
        )
        status_enum = (
            new_triage_status
            if isinstance(new_triage_status, FeedbackNoteTriageStatus)
            else FeedbackNoteTriageStatus(str(new_triage_status))
        )
        status_val = status_enum.value
        preview_next_status = (
            "CONFIRMED"
            if status_enum == FeedbackNoteTriageStatus.RESOLVED_INTO_BUILD
            else "DISMISSED"
        )
        async with tenant_scoped_tx(self._pool, tid) as conn:
            async with conn.cursor() as cur:
                if (
                    resolved_overlay_id is not None
                    and status_enum == FeedbackNoteTriageStatus.RESOLVED_INTO_BUILD
                ):
                    await cur.execute(
                        """
                        SELECT 1
                          FROM public.supply_steward_curation_overlays
                         WHERE tenant_id = %s AND overlay_id = %s
                         LIMIT 1
                        """,
                        (tid, resolved_overlay_id),
                    )
                    existing_ov = await cur.fetchone()
                    if existing_ov is None:
                        fam_u = str(request.family_code).strip().upper()
                        dom_val = (
                            request.target_overlay_domain.value
                            if isinstance(request.target_overlay_domain, Enum)
                            else str(
                                request.target_overlay_domain
                                or "PROMOTE_BUYER_SYNONYM_TO_LEAF_C1"
                            )
                        )
                        is_safety_dom = dom_val in (
                            "PHYSICS_DIVISOR_AND_BOUND_PIN",
                            "PATCH_PHYSICS_BOUND_OR_DIVISOR",
                            "CORROSION_CELL_OVERRIDE",
                            "PATCH_CORROSION_OR_STATUTORY_DISPOSITION",
                            "STATUTORY_SCOPE_PIN",
                            "PATCH_DRG_CONSTRAINT_RULE",
                        )
                        auth_dom = "t_physics" if is_safety_dom else "t_grammar"
                        lc_state = "PENDING_SAFETY_COUNTERSIGN" if is_safety_dom else "ACTIVE"
                        lane_val = (
                            LANE_2_SAFETY_DISTINCT_2KEY
                            if is_safety_dom
                            else LANE_1_ROUTINE_STEWARD_1KEY
                        )
                        patched_val = (
                            str(request.proposed_synonym_phrase).strip()
                            if request.proposed_synonym_phrase
                            else str(request.triage_rationale).strip()
                        )
                        target_path = f"feedback_triage:{dom_val.lower()}:{note_id}"
                        ov_payload: JsonObject = {
                            "feedback_note_id": str(note_id),
                            "disposition": (
                                request.disposition.value
                                if isinstance(request.disposition, Enum)
                                else str(request.disposition)
                            ),
                            "overlay_domain": dom_val,
                            "proposed_synonym_phrase": request.proposed_synonym_phrase,
                            "triage_rationale": str(request.triage_rationale).strip(),
                        }
                        prem_sha = _sha256_json(ov_payload)
                        sig_hex, notary_key_id, payload_sha = (
                            await self._sign_workbench_governance_payload(
                                cur,
                                tenant_id=tid,
                                payload={
                                    "tenant_id": str(tid),
                                    "overlay_id": str(resolved_overlay_id),
                                    "family_code": fam_u,
                                    "overlay_domain": dom_val,
                                    "premise_mode": "SHOP_POLICY_DOMAIN_PREMISE",
                                    "target_field_path": target_path,
                                    "premise_bbox_sha256": prem_sha,
                                    "proposer_entra_oid": str(actor_oid),
                                    "governance_lane": lane_val,
                                    "overlay_value": ov_payload,
                                },
                                field_label="notary_ed25519_sig_hex",
                            )
                        )
                        if not is_safety_dom:
                            CatalogStudioSigningContract(
                                tenant_id=tid,
                                notary_key_id=notary_key_id,
                                notary_key_role_scope=_REQUIRED_GOVERNANCE_KEY_ROLE_SCOPE,
                                payload_jcs_sha256=payload_sha,
                                governance_lane=LANE_1_ROUTINE_STEWARD_1KEY,
                                proposer_entra_oid=actor_oid,
                                proposer_ed25519_sig_hex=sig_hex,
                            )
                        await cur.execute(
                            """
                            INSERT INTO public.supply_steward_curation_overlays (
                                overlay_id, tenant_id, family_code, variant_partition_key,
                                authority_domain, overlay_domain, premise_mode, target_field_path,
                                premise_bbox_sha256, composite_semantic_premise_sha256,
                                overlay_value_json, steward_patched_canonical_val,
                                is_safety_widening_or_bound, lifecycle_state,
                                steward_oid, proposer_entra_oid, steward_pin_id, roles_exercised,
                                notary_ed25519_sig_hex, rationale
                            ) VALUES (
                                %s, %s, %s, 'ROOT',
                                %s, %s, 'SHOP_POLICY_DOMAIN_PREMISE', %s,
                                %s, %s,
                                %s::jsonb, %s,
                                %s, %s,
                                %s, %s, %s, %s,
                                %s, %s
                            )
                            """,
                            (
                                resolved_overlay_id,
                                tid,
                                fam_u,
                                auth_dom,
                                dom_val,
                                target_path,
                                prem_sha,
                                prem_sha,
                                json.dumps(ov_payload, sort_keys=True, default=str),
                                patched_val[:400],
                                is_safety_dom,
                                lc_state,
                                actor_oid,
                                actor_oid,
                                uuid4(),
                                ["CATALOG_STEWARD"],
                                sig_hex,
                                str(request.triage_rationale).strip(),
                            ),
                        )

                await cur.execute(
                    """
                    UPDATE public.supply_catalog_feedback_notes
                       SET triage_status = %s,
                           resolved_overlay_id = COALESCE(%s, resolved_overlay_id),
                           resolved_by_entra_oid = %s,
                           triage_rationale = %s,
                           linked_diagnostic_proposal_id = COALESCE(%s, linked_diagnostic_proposal_id)
                     WHERE tenant_id = %s
                       AND feedback_note_id = %s
                     RETURNING feedback_note_id
                    """,
                    (
                        status_val,
                        resolved_overlay_id,
                        actor_oid,
                        str(request.triage_rationale).strip(),
                        linked_prop_id,
                        tid,
                        note_id,
                    ),
                )
                updated_note = await cur.fetchone()
                if updated_note is None:
                    raise LookupError(f"Feedback note '{request.feedback_note_id}' not found.")
                await cur.execute(
                    """
                    UPDATE public.supply_feedback_fix_previews
                       SET preview_status = %s,
                           confirmed_by_oid = %s,
                           confirmed_at_utc = NOW()
                     WHERE tenant_id = %s
                       AND feedback_note_id = %s
                       AND preview_status = 'DRAFT'
                    """,
                    (preview_next_status, actor_oid, tid, note_id),
                )
        return status_enum

    async def mark_compiler_diagnostic_proposal_accepted_async(
        self,
        *,
        tenant_id: UUID,
        proposal_id: UUID,
        expected_family_epoch: int,
        resolved_overlay_id: UUID,
    ) -> bool:
        allowed_overlay_domains = {
            "SEMILATTICE_FIELD_PIN",
            "PHYSICS_DIVISOR_AND_BOUND_PIN",
            "CORROSION_CELL_OVERRIDE",
            "MORPHOLOGY_ERRATA_PIN",
            "STATUTORY_SCOPE_PIN",
            "PATCH_GRAMMAR_SLOT_OR_TOKEN",
            "PATCH_DRG_CONSTRAINT_RULE",
            "PATCH_PHYSICS_BOUND_OR_DIVISOR",
            "PATCH_CORROSION_OR_STATUTORY_DISPOSITION",
            "PATCH_CAD_FABRICATION_FORMULA",
            "ADD_TACIT_SHOP_POLICY_RULE",
            "PATCH_FAMILY_IDENTITY_AND_LEXICON",
            "PROMOTE_BUYER_SYNONYM_TO_LEAF_C1",
        }
        patch_op_to_domain = {
            "FIX_FAMILY_TITLE": "PATCH_FAMILY_IDENTITY_AND_LEXICON",
            "SPLIT_COPRINT_DISCRIMINATOR": "PATCH_FAMILY_IDENTITY_AND_LEXICON",
            "REPAIR_M7_MATRIX_BIJECTION": "PATCH_GRAMMAR_SLOT_OR_TOKEN",
            "PATCH_FAMILY_IDENTITY_AND_LEXICON": "PATCH_FAMILY_IDENTITY_AND_LEXICON",
            "ADD_PREFIX_FENCE_GUARD": "PATCH_FAMILY_IDENTITY_AND_LEXICON",
            "PIN_CONSUMABLE_SPARE_CLOSURE": "ADD_TACIT_SHOP_POLICY_RULE",
            "RESOLVE_MARKET_LENS_COLLISION": "PATCH_FAMILY_IDENTITY_AND_LEXICON",
        }
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT family_code, proposed_overlay_kind, proposed_patch_op,
                           proposed_payload_json, trim(diagnostic_fingerprint), headline
                      FROM public.supply_compiler_diagnostic_proposals
                     WHERE tenant_id = %s
                       AND proposal_id = %s
                       AND expected_family_epoch = %s
                       AND status = 'OPEN'
                     FOR UPDATE
                    """,
                    (tenant_id, proposal_id, int(expected_family_epoch)),
                )
                prop_row = await cur.fetchone()
                if prop_row is None:
                    return False

                await cur.execute(
                    """
                    SELECT 1
                      FROM public.supply_steward_curation_overlays
                     WHERE tenant_id = %s AND overlay_id = %s
                     LIMIT 1
                    """,
                    (tenant_id, resolved_overlay_id),
                )
                existing_ov = await cur.fetchone()
                if existing_ov is None:
                    fam_u = str(prop_row[0]).strip().upper()
                    raw_kind = str(prop_row[1] or "").strip().upper()
                    raw_patch_op = str(prop_row[2] or "").strip().upper()
                    raw_payload_str = str(prop_row[3] or "{}")
                    diag_fp = str(prop_row[4] or "").strip().lower()
                    headline_txt = str(prop_row[5] or raw_patch_op or "DIAGNOSTIC_ACCEPTANCE").strip()
                    dom_val = (
                        raw_kind
                        if raw_kind in allowed_overlay_domains
                        else patch_op_to_domain.get(raw_patch_op, "MORPHOLOGY_ERRATA_PIN")
                    )
                    is_safety_dom = dom_val in (
                        "PHYSICS_DIVISOR_AND_BOUND_PIN",
                        "PATCH_PHYSICS_BOUND_OR_DIVISOR",
                        "CORROSION_CELL_OVERRIDE",
                        "PATCH_CORROSION_OR_STATUTORY_DISPOSITION",
                        "STATUTORY_SCOPE_PIN",
                        "PATCH_DRG_CONSTRAINT_RULE",
                    )
                    auth_dom = "t_physics" if is_safety_dom else "t_grammar"
                    lc_state = "PENDING_SAFETY_COUNTERSIGN" if is_safety_dom else "ACTIVE"
                    lane_val = (
                        LANE_2_SAFETY_DISTINCT_2KEY
                        if is_safety_dom
                        else LANE_1_ROUTINE_STEWARD_1KEY
                    )
                    await cur.execute(
                        """
                        SELECT entra_oid
                          FROM public.users
                         WHERE tenant_id = %s AND is_active = TRUE
                         ORDER BY entra_oid ASC
                         LIMIT 1
                        """,
                        (tenant_id,),
                    )
                    u_row = await cur.fetchone()
                    steward_oid = UUID(str(u_row[0])) if u_row is not None else tenant_id
                    try:
                        parsed_payload = json.loads(raw_payload_str)
                    except json.JSONDecodeError:
                        parsed_payload = {"raw_payload": raw_payload_str}
                    prem_sha = (
                        diag_fp
                        if (len(diag_fp) == 64 and all(c in "0123456789abcdef" for c in diag_fp))
                        else _sha256_json(parsed_payload)
                    )
                    target_path = f"diagnostic_proposal:{raw_patch_op.lower()}:{proposal_id}"
                    sig_hex, notary_key_id, payload_sha = (
                        await self._sign_workbench_governance_payload(
                            cur,
                            tenant_id=tenant_id,
                            payload={
                                "tenant_id": str(tenant_id),
                                "overlay_id": str(resolved_overlay_id),
                                "proposal_id": str(proposal_id),
                                "family_code": fam_u,
                                "overlay_domain": dom_val,
                                "premise_mode": "BROCHURE_ANCHORED_PREMISE",
                                "target_field_path": target_path,
                                "premise_bbox_sha256": prem_sha,
                                "proposer_entra_oid": str(steward_oid),
                                "governance_lane": lane_val,
                            },
                            field_label="notary_ed25519_sig_hex",
                        )
                    )
                    if not is_safety_dom:
                        CatalogStudioSigningContract(
                            tenant_id=tenant_id,
                            notary_key_id=notary_key_id,
                            notary_key_role_scope=_REQUIRED_GOVERNANCE_KEY_ROLE_SCOPE,
                            payload_jcs_sha256=payload_sha,
                            governance_lane=LANE_1_ROUTINE_STEWARD_1KEY,
                            proposer_entra_oid=steward_oid,
                            proposer_ed25519_sig_hex=sig_hex,
                        )
                    await cur.execute(
                        """
                        INSERT INTO public.supply_steward_curation_overlays (
                            overlay_id, tenant_id, family_code, variant_partition_key,
                            authority_domain, overlay_domain, premise_mode, target_field_path,
                            premise_bbox_sha256, composite_semantic_premise_sha256,
                            overlay_value_json, steward_patched_canonical_val,
                            is_safety_widening_or_bound, lifecycle_state,
                            steward_oid, proposer_entra_oid, steward_pin_id, roles_exercised,
                            notary_ed25519_sig_hex, rationale
                        ) VALUES (
                            %s, %s, %s, 'ROOT',
                            %s, %s, 'BROCHURE_ANCHORED_PREMISE', %s,
                            %s, %s,
                            %s::jsonb, %s,
                            %s, %s,
                            %s, %s, %s, %s,
                            %s, %s
                        )
                        """,
                        (
                            resolved_overlay_id,
                            tenant_id,
                            fam_u,
                            auth_dom,
                            dom_val,
                            target_path,
                            prem_sha,
                            prem_sha,
                            json.dumps(parsed_payload, sort_keys=True, default=str),
                            headline_txt[:240],
                            is_safety_dom,
                            lc_state,
                            steward_oid,
                            steward_oid,
                            uuid4(),
                            ["CATALOG_STEWARD"],
                            sig_hex,
                            headline_txt[:240],
                        ),
                    )

                await cur.execute(
                    """
                    UPDATE public.supply_compiler_diagnostic_proposals
                       SET status = 'ACCEPTED_TO_OVERLAY',
                           resolved_overlay_id = %s,
                           committed_wal_lsn = pg_current_wal_lsn(),
                           updated_at_utc = NOW()
                     WHERE tenant_id = %s
                       AND proposal_id = %s
                       AND expected_family_epoch = %s
                       AND status = 'OPEN'
                    RETURNING proposal_id
                    """,
                    (resolved_overlay_id, tenant_id, proposal_id, int(expected_family_epoch)),
                )
                updated_row = await cur.fetchone()
        return updated_row is not None

    async def load_advisory_quota_window_usage_async(
        self,
        tenant_id: UUID,
        *,
        window_seconds: int = 60,
    ) -> tuple[int, int]:
        eff_secs = max(60, int(window_seconds))
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT COALESCE(SUM(request_count), 0), COALESCE(SUM(tokens_used), 0)
                      FROM public.supply_advisory_quota_buckets
                     WHERE tenant_id = %s
                       AND window_hour_utc >= date_trunc('hour', NOW() - make_interval(secs => %s))
                    """,
                    (tenant_id, eff_secs),
                )
                row = await cur.fetchone()
                if row is None:
                    return (0, 0)
                return (int(row[0] or 0), int(row[1] or 0))

    async def append_advisory_audit_event_async(
        self,
        *,
        record: CopilotAdvisoryAuditRecord,
    ) -> str:
        tid = UUID(str(record.tenant_id))
        actor_oid = UUID(str(record.actor_entra_oid))
        event_id = UUID(str(record.advisory_event_id))
        role_val = record.actor_role.value if isinstance(record.actor_role, Enum) else str(record.actor_role)
        mode_val = record.advisory_mode.value if isinstance(record.advisory_mode, Enum) else str(record.advisory_mode)
        grounding_val = (
            record.grounding_status.value
            if isinstance(record.grounding_status, Enum)
            else str(record.grounding_status)
        )
        pool_val = (
            record.quota_pool.value
            if isinstance(record.quota_pool, Enum)
            else str(record.quota_pool or AdvisoryQuotaPoolCode.INTERACTIVE_LIVE_75_PCT.value)
        )
        total_tokens = max(0, int(record.prompt_tokens) + int(record.completion_tokens))
        async with tenant_scoped_tx(self._pool, tid) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    INSERT INTO public.supply_advisory_audit_events (
                        advisory_event_id, tenant_id, actor_entra_oid, actor_role,
                        advisory_mode, family_code, expected_family_epoch, grounding_status,
                        quota_pool, plane_quota_pool_code, model_slot_used, critic_slot_used,
                        citation_count, normative_citation_count, citations_json,
                        prompt_tokens, completion_tokens, question_sha256, response_jcs_sha256,
                        zero_auto_write_attested, w3c_traceparent, committed_wal_lsn
                    ) VALUES (
                        %s, %s, %s, %s,
                        %s, %s, %s, %s,
                        %s, %s, %s, %s,
                        %s, %s, '[]'::jsonb,
                        %s, %s, %s, %s,
                        %s, %s, pg_current_wal_lsn()
                    )
                    ON CONFLICT (tenant_id, advisory_event_id) DO NOTHING
                    RETURNING committed_wal_lsn::text
                    """,
                    (
                        event_id,
                        tid,
                        actor_oid,
                        role_val,
                        mode_val,
                        str(record.family_code).strip().upper(),
                        int(record.expected_family_epoch),
                        grounding_val,
                        pool_val,
                        LIVE_DEMAND_PLANE_QUOTA_POOL_NAME,
                        str(record.model_slot_used),
                        record.critic_slot_used,
                        int(record.citation_count),
                        int(record.normative_citation_count),
                        int(record.prompt_tokens),
                        int(record.completion_tokens),
                        str(record.question_sha256).lower(),
                        str(record.response_jcs_sha256).lower(),
                        bool(record.zero_auto_write_attested),
                        record.w3c_traceparent,
                    ),
                )
                lsn_row = await cur.fetchone()
                await cur.execute(
                    """
                    INSERT INTO public.supply_advisory_quota_buckets (
                        tenant_id, actor_entra_oid, window_hour_utc, request_count, tokens_used
                    ) VALUES (
                        %s, %s, date_trunc('hour', NOW()), 1, %s
                    )
                    ON CONFLICT (tenant_id, actor_entra_oid, window_hour_utc) DO UPDATE SET
                        request_count = public.supply_advisory_quota_buckets.request_count + 1,
                        tokens_used = public.supply_advisory_quota_buckets.tokens_used + EXCLUDED.tokens_used
                    """,
                    (tid, actor_oid, total_tokens),
                )
                if lsn_row is not None and lsn_row[0]:
                    committed_lsn = str(lsn_row[0])
                else:
                    await cur.execute("SELECT pg_current_wal_lsn()::text")
                    fallback_row = await cur.fetchone()
                    committed_lsn = str(fallback_row[0]) if (fallback_row and fallback_row[0]) else "0/1"
        self._last_wal_lsn = committed_lsn
        return committed_lsn

    async def save_feedback_fix_preview_async(
        self,
        *,
        record: FeedbackFixPreviewRecord,
    ) -> FeedbackFixPreviewRecord:
        diff_payload = {
            "family_code": str(record.family_code).strip().upper(),
            "proposed_rule_summary": str(record.proposed_rule_summary),
            "preview_sha256": str(record.preview_sha256).lower(),
            "requires_safety_countersign": bool(record.requires_safety_countersign),
        }
        async with tenant_scoped_tx(self._pool, record.tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT submitted_by_entra_oid
                      FROM public.supply_catalog_feedback_notes
                     WHERE tenant_id = %s AND feedback_note_id = %s
                     LIMIT 1
                    """,
                    (record.tenant_id, record.feedback_note_id),
                )
                note_row = await cur.fetchone()
                if note_row is None:
                    raise LookupError(f"FEEDBACK_NOTE_NOT_FOUND:{record.feedback_note_id}")
                created_by_oid = UUID(str(note_row[0]))
                await cur.execute(
                    """
                    INSERT INTO public.supply_feedback_fix_previews (
                        preview_id, tenant_id, feedback_note_id, proposed_diff_json,
                        preview_status, created_by_oid, created_at_utc
                    ) VALUES (%s, %s, %s, %s::jsonb, 'DRAFT', %s, %s)
                    ON CONFLICT (tenant_id, preview_id) DO UPDATE SET
                        proposed_diff_json = EXCLUDED.proposed_diff_json
                    """,
                    (
                        record.preview_id,
                        record.tenant_id,
                        record.feedback_note_id,
                        json.dumps(diff_payload, sort_keys=True),
                        created_by_oid,
                        record.created_at_utc,
                    ),
                )
        return record

    async def get_feedback_fix_preview_ro_async(
        self,
        *,
        tenant_id: UUID,
        preview_id: UUID,
    ) -> FeedbackFixPreviewRecord | None:
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT preview_id, tenant_id, feedback_note_id, proposed_diff_json, created_at_utc
                      FROM public.supply_feedback_fix_previews
                     WHERE tenant_id = %s AND preview_id = %s
                     LIMIT 1
                    """,
                    (tenant_id, preview_id),
                )
                row = await cur.fetchone()
        if row is None:
            return None
        diff_obj = row[3] if isinstance(row[3], Mapping) else json.loads(str(row[3] or "{}"))
        created_dt = (
            row[4]
            if isinstance(row[4], datetime)
            else datetime.fromisoformat(str(row[4]).replace("Z", "+00:00"))
        )
        return FeedbackFixPreviewRecord(
            preview_id=UUID(str(row[0])),
            tenant_id=UUID(str(row[1])),
            feedback_note_id=UUID(str(row[2])),
            family_code=str(diff_obj.get("family_code") or "GENERIC").upper(),
            proposed_rule_summary=str(diff_obj.get("proposed_rule_summary") or ""),
            preview_sha256=str(diff_obj.get("preview_sha256") or ("0" * 64)).lower(),
            requires_safety_countersign=bool(diff_obj.get("requires_safety_countersign", False)),
            created_at_utc=created_dt,
        )


__all__ = [
    "PostgresCatalogStudioRepositoryAdapter",
]

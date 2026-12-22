"""PostgreSQL 16 & In-Memory Corporate Output Template Vault, Pack Binding & Outbox Repository (`Q-SS-11` / `017.sql`).

Coordinates (`RULE-03`):
- [Row 1: System of Record + Row 5: System of Compliance + Row 3: System of State & Flow x Col 1: Native PG16 (`017` + `005` Outbox)]
- Is It a Sidecar?: NO (`0` sidecars; executes inside `tenant_scoped_tx` under `NOBYPASSRLS` with WORM triggers,
  paired with `< 1 ms` `InMemorySupplyTemplateRepositoryFake` for `Phase 3A` fitness tests & Stage-1 local runs).

Hardened Concurrency & ACID Atomicity Invariants:
1. Two-Tier Resolution (`TIER_1_STEWARD_UPLOADED_WORM_ASSET ▷ TIER_2_BUILT_IN_CANONICAL_PACK`):
   Day 1 with `0` DB rows resolves the built-in canonical pack (`6/6 Check C8`) seamlessly without blocking quoting.
2. Pre-Blob Fail-Closed `Check C8` Gate: Missing/hidden safety anchors or Wall-1 commercial template uploads raise
   `CheckC8SafetyAnchorError` / `TemplateSecurityRejectedError` BEFORE writing a single byte to Blob or PG16.
3. Draft Pack Serialization & Optimistic CAS (`409`): Every draft pack mutation acquires
   `pg_advisory_xact_lock(88421017, hashtext(tenant_id || '|' || market_profile_scope))` + `SELECT ... FOR UPDATE`
   and honors optional `expected_pack_sha256` CAS (`StaleTemplatePackEtagError` -> `HTTP 409`) so concurrent Steward
   updates on distinct slots never clobber each other.
4. Atomic `M0-02` WORM Pinning (`0` Phantom WORM Pins): Calls `notary.append_signed_governance_pin_in_cur(cur, ...)`
   inside the SAME `tenant_scoped_tx` cursor as `supply_output_template_assets`, `supply_template_pack_bindings`, and
   `supply_transactional_outbox` (`TEMPLATE_ASSET_STAGED`), guaranteeing all-or-nothing commit/rollback.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
from typing import Any
from uuid import NAMESPACE_URL, UUID, uuid4, uuid5

from src.adapters.driven.db.pg_pool import (
    require_pg_pool,
    tenant_scoped_read_tx,
    tenant_scoped_tx,
)
from src.adapters.driven.security.pg_worm_notary_adapter import PostgresWormGovernanceNotaryAdapter
from src.adapters.driven.proposal_renderer.canonical_template_pack_builder import (
    build_tier2_builtin_canonical_manifest,
    get_builtin_canonical_slot_bytes,
)
from src.core.contexts.proposal_closure.output_template_contracts import (
    CANONICAL_CHANNEL_BINDING_CODE_RE,
    CoalescedPlaceholderRecord,
    CorporateTemplateAssetDescriptor,
    CorporateTemplatePackManifest,
    MarketProfileScope,
    SUPPLY_WORM_TEMPLATES_CONTAINER,
    TemplateArtifactSlot,
    TemplatePackBindingRecord,
    TemplateResolutionTier,
    TemplateSanitizationVerdict,
    build_flat_worm_template_uri,
    build_template_asset_staged_outbox_payload,
    normalize_channel_binding_scope,
    verify_check_c8_template_pack_safety_and_closure,
    verify_single_template_asset_check_c8,
)
from src.core.shared_kernel.worm_ledger import (
    WormGovernanceEventType,
    WormGovernancePinInput,
)
from src.core.ports.driven.platform_vault_finops_worm_ports import (
    GovernanceWormNotaryPort,
    CatalogBlobVaultPort,
)
from src.core.ports.driven.proposal_template_ports import (
    CheckC8SafetyAnchorError,
    ProposalTemplateRepositoryPort,
    StaleTemplatePackEtagError,
    StationeryPreviewRecord,
    StationeryPreviewStorePort,
    TemplateAssetNotFoundError,
    TemplateSecurityRejectedError,
)

TEMPLATE_PACK_ADVISORY_LOCK_NS: int = 88421017
_DEFAULT_PACK_BINDING_NS = UUID("5e7d2110-a048-51c2-8c7b-70726f70746d")


def _iso_utc(dt: Any) -> str:
    if dt is None:
        return datetime.now(timezone.utc).isoformat()
    if hasattr(dt, "isoformat"):
        return str(dt.isoformat())
    return str(dt)


def _deserialize_coalesced_placeholders(raw: Any) -> tuple[CoalescedPlaceholderRecord, ...]:
    items = json.loads(raw) if isinstance(raw, str) else (raw or [])
    out: list[CoalescedPlaceholderRecord] = []
    for entry in items:
        if not isinstance(entry, dict):
            continue
        out.append(
            CoalescedPlaceholderRecord(
                raw_token=str(entry.get("raw_token", "")),
                canonical_anchors=tuple(str(a) for a in (entry.get("canonical_anchors") or ())),
                location_part=str(entry.get("location_part", "")),
                was_split_across_runs=bool(entry.get("was_split_across_runs", False)),
                is_hidden_violation=bool(entry.get("is_hidden_violation", False)),
                hidden_reason=(
                    str(entry["hidden_reason"]) if entry.get("hidden_reason") is not None else None
                ),
            )
        )
    return tuple(out)


def _serialize_coalesced_placeholders(records: tuple[CoalescedPlaceholderRecord, ...]) -> list[dict[str, Any]]:
    serialized = [r.to_dict() for r in records]
    while serialized and len(json.dumps(serialized, separators=(",", ":")).encode("utf-8")) > 30_000:
        serialized.pop()
    return serialized


def _coerce_market_profile_scope(
    raw_scope: MarketProfileScope | str,
) -> MarketProfileScope | str:
    """Validates `^[A-Z0-9][A-Z0-9_]{1,47}$` channel binding codes (`ADV-SS-02` / `060:323-348`)."""
    raw = raw_scope.value if isinstance(raw_scope, MarketProfileScope) else str(raw_scope)
    code = raw.strip().upper()
    if not CANONICAL_CHANNEL_BINDING_CODE_RE.fullmatch(code):
        raise ValueError(f"INVALID_MARKET_CHANNEL_BINDING_CODE:{raw_scope!r}")
    try:
        return MarketProfileScope(code)
    except ValueError:
        return code


def _scope_value(scope: MarketProfileScope | str) -> str:
    coerced = _coerce_market_profile_scope(scope)
    return coerced.value if isinstance(coerced, MarketProfileScope) else coerced


def _row_to_asset_descriptor(row: tuple[Any, ...]) -> CorporateTemplateAssetDescriptor:
    return CorporateTemplateAssetDescriptor(
        template_asset_id=str(row[0]),
        template_slot_role=TemplateArtifactSlot(str(row[1])),
        tier_kind=TemplateResolutionTier(str(row[2])),
        original_filename=str(row[3]),
        media_type=str(row[4]),
        asset_sha256=str(row[5]).strip().lower(),
        size_bytes=int(row[6]),
        worm_blob_uri=str(row[7]),
        worm_blob_version_id=str(row[8]) if row[8] is not None else None,
        detected_anchor_slots=frozenset(str(x) for x in (row[9] or ())),
        coalesced_placeholders=_deserialize_coalesced_placeholders(row[10]),
        market_profile_scope=_coerce_market_profile_scope(str(row[11])),
        uploaded_by_display=str(row[12]),
        worm_governance_event_id=str(row[13]) if row[13] is not None else None,
        created_at_utc=_iso_utc(row[14]),
    )


def _serialize_active_slots_map(
    manifest: CorporateTemplatePackManifest,
) -> dict[str, dict[str, Any]]:
    return {
        slot.value: {
            "template_asset_id": desc.template_asset_id,
            "tier_kind": desc.tier_kind.value,
            "asset_sha256": desc.asset_sha256,
            "worm_blob_uri": desc.worm_blob_uri,
            "media_type": desc.media_type,
            "original_filename": desc.original_filename,
        }
        for slot, desc in sorted(manifest.active_slots.items(), key=lambda kv: kv[0].value)
    }


def _validate_upload_preconditions(verdict: TemplateSanitizationVerdict) -> None:
    if verdict.template_slot_role is TemplateArtifactSlot.DEFERRED_COMMERCIAL_BOQ_DOCX:
        raise TemplateSecurityRejectedError(
            [
                "WALL_1_COMMERCIAL_TEMPLATE_PARKED: DEFERRED_COMMERCIAL_BOQ_DOCX is parked in v1 "
                "(Technical Offer Only; pricing_in_scope=False)."
            ]
        )
    if not verdict.is_safe or verdict.sanitized_bytes is None or not verdict.asset_sha256:
        raise TemplateSecurityRejectedError(verdict.rejection_reasons)

    c8_single = verify_single_template_asset_check_c8(
        verdict.template_slot_role,
        verdict.detected_anchor_slots,
        verdict.hidden_anchor_violations,
    )
    if not c8_single.passed:
        raise CheckC8SafetyAnchorError(c8_single)


def _assert_pack_cas_matches(
    expected_pack_sha256: str | None,
    current_pack_sha256: str,
) -> None:
    if expected_pack_sha256 is None:
        return
    norm_exp = expected_pack_sha256.strip().strip('"').lower()
    if norm_exp.startswith("w/"):
        norm_exp = norm_exp[2:].strip('"').lower()
    if norm_exp and norm_exp != current_pack_sha256.strip().lower():
        raise StaleTemplatePackEtagError(norm_exp, current_pack_sha256.strip().lower())


def _overlay_tier1_slots_from_json(
    target_slots: dict[TemplateArtifactSlot, CorporateTemplateAssetDescriptor],
    raw_slots_json: dict[str, Any] | None,
    assets_by_id: dict[str, CorporateTemplateAssetDescriptor],
) -> None:
    if not raw_slots_json:
        return
    for role_key, meta in raw_slots_json.items():
        if not isinstance(meta, dict):
            continue
        try:
            slot_enum = TemplateArtifactSlot(str(role_key))
        except ValueError:
            continue
        if slot_enum is TemplateArtifactSlot.DEFERRED_COMMERCIAL_BOQ_DOCX:
            continue
        tier_val = str(meta.get("tier_kind") or "")
        asset_id = str(meta.get("template_asset_id") or "")
        if (
            tier_val == TemplateResolutionTier.TIER_1_STEWARD_UPLOADED_WORM_ASSET.value
            and asset_id in assets_by_id
        ):
            target_slots[slot_enum] = assets_by_id[asset_id]


def _resolve_manifest_with_overrides(
    *,
    tenant_id: UUID,
    market_profile_scope: MarketProfileScope | str,
    raw_slots_json: dict[str, Any] | None,
    assets_by_id: dict[str, CorporateTemplateAssetDescriptor],
    fallback_all_markets_slots_json: dict[str, Any] | None = None,
    cartridge_dir: Path | None = None,
) -> CorporateTemplatePackManifest:
    """Applies the 4-rung cascade: Tier 1 (L, s) -> Tier 1 (ALL_MARKETS, s) -> Tier 2 (L, s) -> Tier 2 (ALL_MARKETS, s)."""
    resolved_scope = _coerce_market_profile_scope(market_profile_scope)
    # Rung 4: Tier 2 (ALL_MARKETS, s)
    tier2_all = build_tier2_builtin_canonical_manifest(
        tenant_id,
        market_profile_scope=MarketProfileScope.ALL_MARKETS,
        cartridge_dir=cartridge_dir,
    )
    merged: dict[TemplateArtifactSlot, CorporateTemplateAssetDescriptor] = dict(
        tier2_all.active_slots
    )
    # Rung 3: Tier 2 (L, s)
    if _scope_value(resolved_scope) != MarketProfileScope.ALL_MARKETS.value:
        tier2_lens = build_tier2_builtin_canonical_manifest(
            tenant_id,
            market_profile_scope=resolved_scope,
            cartridge_dir=cartridge_dir,
        )
        merged.update(tier2_lens.active_slots)
    # Rung 2: Tier 1 (ALL_MARKETS, s)
    _overlay_tier1_slots_from_json(merged, fallback_all_markets_slots_json, assets_by_id)
    # Rung 1: Tier 1 (L, s)
    _overlay_tier1_slots_from_json(merged, raw_slots_json, assets_by_id)

    return CorporateTemplatePackManifest(
        schema_version="template_pack_manifest_v1",
        tenant_id=str(tenant_id),
        market_profile_scope=resolved_scope,
        active_slots=merged,
    )


def _build_default_pack_binding(
    tenant_id: UUID,
    *,
    market_profile_scope: MarketProfileScope | str,
    cartridge_dir: Path | None = None,
) -> TemplatePackBindingRecord:
    resolved_scope = _coerce_market_profile_scope(market_profile_scope)
    scope_code = _scope_value(resolved_scope)
    manifest = build_tier2_builtin_canonical_manifest(
        tenant_id,
        market_profile_scope=resolved_scope,
        cartridge_dir=cartridge_dir,
    )
    c8_report = verify_check_c8_template_pack_safety_and_closure(manifest, pricing_in_scope=False)
    pack_sha = manifest.canonical_sha256()
    binding_id = str(uuid5(_DEFAULT_PACK_BINDING_NS, f"{tenant_id}|{scope_code}|tier2"))
    return TemplatePackBindingRecord(
        pack_binding_id=binding_id,
        tenant_id=str(tenant_id),
        build_id=None,
        cartridge_epoch_sha=None,
        market_profile_scope=resolved_scope,
        is_active_draft=True,
        manifest=manifest,
        pack_sha256=pack_sha,
        check_c8_report=c8_report,
        check_c8_verified_at_utc="2026-11-23T00:00:00+00:00",
        bound_by_display="Built-In Canonical Pack (Tier 2)",
        worm_governance_event_id=None,
    )


class PostgresProposalTemplateRepositoryAdapter(ProposalTemplateRepositoryPort, StationeryPreviewStorePort):
    """Production PostgreSQL 16 Corporate Output Templates & Pack Bindings Adapter (`migrations/017`)."""

    def __init__(
        self,
        pool: Any,
        blob_vault: CatalogBlobVaultPort,
        notary_port: GovernanceWormNotaryPort,
        *,
        cartridge_dir: Path | None = None,
        preview_container_name: str = "supply-extraction-cache",
    ) -> None:
        self._pool = require_pg_pool(pool, owner="PostgresProposalTemplateRepositoryAdapter")
        self._blob_vault = blob_vault
        self._notary = notary_port
        self._cartridge_dir = cartridge_dir
        self._preview_container = preview_container_name
        self._last_wal_lsn: str | None = None

    async def _acquire_pack_advisory_lock(
        self,
        cur: Any,
        *,
        tenant_id: UUID,
        market_profile_scope: MarketProfileScope | str,
    ) -> None:
        scope_code = _scope_value(market_profile_scope)
        lock_key = f"{tenant_id}|{scope_code}"
        await cur.execute(
            "SELECT pg_advisory_xact_lock(%s, hashtext(%s))",
            (TEMPLATE_PACK_ADVISORY_LOCK_NS, lock_key),
        )

    async def _append_worm_pin_atomically_in_cur(
        self,
        cur: Any,
        pin_input: WormGovernancePinInput,
    ) -> None:
        if isinstance(self._notary, PostgresWormGovernanceNotaryAdapter):
            await self._notary.append_signed_governance_pin_in_cur(cur, pin_input)
        else:
            await self._notary.append_signed_governance_pin(pin_input)

    async def list_template_assets(
        self,
        tenant_id: UUID,
        *,
        slot_role: TemplateArtifactSlot | None = None,
    ) -> tuple[CorporateTemplateAssetDescriptor, ...]:
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                if slot_role is not None:
                    await cur.execute(
                        """
                        SELECT template_asset_id, template_slot_role, tier_kind, original_filename,
                               media_type, asset_sha256, size_bytes, worm_blob_uri, worm_blob_version_id,
                               detected_anchor_slots, coalesced_placeholders_json, market_profile_scope,
                               uploaded_by_display, worm_governance_event_id, created_at_utc
                          FROM supply_output_template_assets
                         WHERE tenant_id = %s AND template_slot_role = %s
                         ORDER BY created_at_utc DESC
                        """,
                        (tenant_id, slot_role.value),
                    )
                else:
                    await cur.execute(
                        """
                        SELECT template_asset_id, template_slot_role, tier_kind, original_filename,
                               media_type, asset_sha256, size_bytes, worm_blob_uri, worm_blob_version_id,
                               detected_anchor_slots, coalesced_placeholders_json, market_profile_scope,
                               uploaded_by_display, worm_governance_event_id, created_at_utc
                          FROM supply_output_template_assets
                         WHERE tenant_id = %s
                         ORDER BY created_at_utc DESC
                        """,
                        (tenant_id,),
                    )
                return tuple(_row_to_asset_descriptor(r) for r in await cur.fetchall())

    async def _fetch_active_draft_row(
        self,
        cur: Any,
        *,
        tenant_id: UUID,
        scope_code: str,
        for_update: bool,
    ) -> tuple[Any, ...] | None:
        lock_clause = " FOR UPDATE" if for_update else ""
        await cur.execute(
            f"""
            SELECT pack_binding_id, build_id, cartridge_epoch_sha, market_profile_scope,
                   is_active_draft, active_slots_json, pack_sha256, check_c8_verified_at_utc,
                   bound_by_display, worm_governance_event_id
              FROM supply_template_pack_bindings
             WHERE tenant_id = %s
               AND market_profile_scope = %s
               AND is_active_draft = TRUE
               AND cartridge_epoch_sha IS NULL
             ORDER BY updated_at_utc DESC
             LIMIT 1{lock_clause}
            """,
            (tenant_id, scope_code),
        )
        return await cur.fetchone()

    async def _load_active_pack_in_cur(
        self,
        cur: Any,
        *,
        tenant_id: UUID,
        market_profile_scope: MarketProfileScope | str,
        for_update: bool = False,
    ) -> TemplatePackBindingRecord:
        resolved_scope = _coerce_market_profile_scope(market_profile_scope)
        scope_code = _scope_value(resolved_scope)
        normalized_code = normalize_channel_binding_scope(scope_code)

        await cur.execute(
            """
            SELECT template_asset_id, template_slot_role, tier_kind, original_filename,
                   media_type, asset_sha256, size_bytes, worm_blob_uri, worm_blob_version_id,
                   detected_anchor_slots, coalesced_placeholders_json, market_profile_scope,
                   uploaded_by_display, worm_governance_event_id, created_at_utc
              FROM supply_output_template_assets
             WHERE tenant_id = %s
            """,
            (tenant_id,),
        )
        assets_by_id = {
            str(r[0]): _row_to_asset_descriptor(r)
            for r in await cur.fetchall()
        }

        # Rung 1: Tier 1 (L, s) — check exact code first, then normalized legacy alias if distinct
        row = await self._fetch_active_draft_row(
            cur, tenant_id=tenant_id, scope_code=scope_code, for_update=for_update
        )
        if row is None and normalized_code != scope_code:
            row = await self._fetch_active_draft_row(
                cur,
                tenant_id=tenant_id,
                scope_code=normalized_code,
                for_update=for_update,
            )

        # Rung 2: Tier 1 (ALL_MARKETS, s) — fallback binding for any slot not explicitly bound on L
        all_markets_row: tuple[Any, ...] | None = None
        if scope_code != MarketProfileScope.ALL_MARKETS.value:
            all_markets_row = await self._fetch_active_draft_row(
                cur,
                tenant_id=tenant_id,
                scope_code=MarketProfileScope.ALL_MARKETS.value,
                for_update=False,
            )

        if row is None and all_markets_row is None:
            return _build_default_pack_binding(
                tenant_id,
                market_profile_scope=resolved_scope,
                cartridge_dir=self._cartridge_dir,
            )

        raw_slots = (
            (json.loads(row[5]) if isinstance(row[5], str) else dict(row[5] or {}))
            if row is not None
            else None
        )
        fallback_slots = (
            (
                json.loads(all_markets_row[5])
                if isinstance(all_markets_row[5], str)
                else dict(all_markets_row[5] or {})
            )
            if all_markets_row is not None
            else None
        )
        manifest = _resolve_manifest_with_overrides(
            tenant_id=tenant_id,
            market_profile_scope=resolved_scope,
            raw_slots_json=raw_slots,
            fallback_all_markets_slots_json=fallback_slots,
            assets_by_id=assets_by_id,
            cartridge_dir=self._cartridge_dir,
        )
        c8_report = verify_check_c8_template_pack_safety_and_closure(manifest, pricing_in_scope=False)
        primary_row = row if row is not None else all_markets_row
        assert primary_row is not None
        return TemplatePackBindingRecord(
            pack_binding_id=str(primary_row[0]),
            tenant_id=str(tenant_id),
            build_id=str(primary_row[1]) if primary_row[1] is not None else None,
            cartridge_epoch_sha=str(primary_row[2]).strip().lower() if primary_row[2] is not None else None,
            market_profile_scope=resolved_scope if row is None else _coerce_market_profile_scope(str(primary_row[3])),
            is_active_draft=bool(primary_row[4]),
            manifest=manifest,
            pack_sha256=manifest.canonical_sha256(),
            check_c8_report=c8_report,
            check_c8_verified_at_utc=_iso_utc(primary_row[7]),
            bound_by_display=str(primary_row[8]),
            worm_governance_event_id=str(primary_row[9]) if primary_row[9] is not None else None,
        )

    async def get_active_pack_binding(
        self,
        tenant_id: UUID,
        *,
        market_profile_scope: MarketProfileScope | str = MarketProfileScope.ALL_MARKETS,
    ) -> TemplatePackBindingRecord:
        resolved_scope = _coerce_market_profile_scope(market_profile_scope)
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                return await self._load_active_pack_in_cur(
                    cur,
                    tenant_id=tenant_id,
                    market_profile_scope=resolved_scope,
                    for_update=False,
                )

    async def _persist_pack_binding_and_outbox_in_cur(
        self,
        cur: Any,
        *,
        tenant_id: UUID,
        market_profile_scope: MarketProfileScope | str,
        manifest: CorporateTemplatePackManifest,
        changed_slot: TemplateArtifactSlot,
        actor_entra_oid: UUID,
        actor_display: str,
        worm_event_id: UUID,
    ) -> TemplatePackBindingRecord:
        resolved_scope = _coerce_market_profile_scope(market_profile_scope)
        scope_code = _scope_value(resolved_scope)
        c8_report = verify_check_c8_template_pack_safety_and_closure(manifest, pricing_in_scope=False)
        if not c8_report.passed:
            raise CheckC8SafetyAnchorError(c8_report)

        pack_sha = manifest.canonical_sha256()
        slots_payload_json = json.dumps(_serialize_active_slots_map(manifest), sort_keys=True, separators=(",", ":"))

        await cur.execute(
            """
            SELECT pack_binding_id
              FROM supply_template_pack_bindings
             WHERE tenant_id = %s
               AND market_profile_scope = %s
               AND is_active_draft = TRUE
               AND cartridge_epoch_sha IS NULL
             LIMIT 1
               FOR UPDATE
            """,
            (tenant_id, scope_code),
        )
        existing = await cur.fetchone()
        if existing is not None:
            binding_id = UUID(str(existing[0]))
            await cur.execute(
                """
                UPDATE supply_template_pack_bindings
                   SET active_slots_json = %s::jsonb,
                       pack_sha256 = %s,
                       check_c8_verified = TRUE,
                       check_c8_verified_at_utc = NOW(),
                       bound_by_entra_oid = %s,
                       bound_by_display = %s,
                       worm_governance_event_id = %s,
                       updated_at_utc = NOW()
                 WHERE pack_binding_id = %s
                   AND tenant_id = %s
                   AND cartridge_epoch_sha IS NULL
                RETURNING check_c8_verified_at_utc
                """,
                (
                    slots_payload_json,
                    pack_sha,
                    actor_entra_oid,
                    actor_display,
                    worm_event_id,
                    binding_id,
                    tenant_id,
                ),
            )
            upd_row = await cur.fetchone()
            verified_at_iso = _iso_utc(upd_row[0] if upd_row else None)
        else:
            binding_id = uuid4()
            await cur.execute(
                """
                INSERT INTO supply_template_pack_bindings (
                    pack_binding_id, tenant_id, build_id, cartridge_epoch_sha,
                    market_profile_scope, is_active_draft, active_slots_json,
                    pack_sha256, check_c8_verified, check_c8_verified_at_utc,
                    bound_by_entra_oid, bound_by_display, worm_governance_event_id
                )
                VALUES (%s, %s, NULL, NULL, %s, TRUE, %s::jsonb, %s, TRUE, NOW(), %s, %s, %s)
                RETURNING check_c8_verified_at_utc
                """,
                (
                    binding_id,
                    tenant_id,
                    scope_code,
                    slots_payload_json,
                    pack_sha,
                    actor_entra_oid,
                    actor_display,
                    worm_event_id,
                ),
            )
            ins_row = await cur.fetchone()
            verified_at_iso = _iso_utc(ins_row[0] if ins_row else None)

        changed_desc = manifest.active_slots[changed_slot]
        idem_key, outbox_payload = build_template_asset_staged_outbox_payload(
            tenant_id=str(tenant_id),
            pack_binding_id=str(binding_id),
            pack_sha256=pack_sha,
            template_slot_role=changed_slot,
            tier_kind=changed_desc.tier_kind,
            asset_sha256=changed_desc.asset_sha256,
            worm_blob_uri=changed_desc.worm_blob_uri,
            market_profile_scope=resolved_scope,
            check_c8_verified=True,
            actor_display=actor_display,
        )
        await cur.execute(
            """
            INSERT INTO supply_transactional_outbox (
                event_id, tenant_id, event_type, event_idempotency_key,
                target_family_code, family_epoch, slice_id, status, payload_json
            )
            VALUES (%s, %s, 'TEMPLATE_ASSET_STAGED', %s, 'CORPORATE_OUTPUT_TEMPLATES', 1, NULL, 'PENDING', %s::jsonb)
            ON CONFLICT (tenant_id, event_idempotency_key) DO NOTHING
            """,
            (
                uuid4(),
                tenant_id,
                idem_key,
                json.dumps(outbox_payload, sort_keys=True, separators=(",", ":")),
            ),
        )
        await cur.execute("SELECT public.supply_post_dml_wal_lsn()")
        lsn_row = await cur.fetchone()
        self._last_wal_lsn = str(lsn_row[0]) if (lsn_row and lsn_row[0] is not None) else None

        return TemplatePackBindingRecord(
            pack_binding_id=str(binding_id),
            tenant_id=str(tenant_id),
            build_id=None,
            cartridge_epoch_sha=None,
            market_profile_scope=resolved_scope,
            is_active_draft=True,
            manifest=manifest,
            pack_sha256=pack_sha,
            check_c8_report=c8_report,
            check_c8_verified_at_utc=verified_at_iso,
            bound_by_display=actor_display,
            worm_governance_event_id=str(worm_event_id),
        )

    async def register_sanitized_template_asset(
        self,
        *,
        tenant_id: UUID,
        verdict: TemplateSanitizationVerdict,
        original_filename: str,
        market_profile_scope: MarketProfileScope | str,
        actor_entra_tid: UUID,
        actor_entra_oid: UUID,
        actor_display: str,
        roles_exercised: tuple[str, ...],
        token_uti: str,
        auth_mode: str,
        auto_bind_active_pack: bool = True,
        expected_pack_sha256: str | None = None,
    ) -> tuple[CorporateTemplateAssetDescriptor, TemplatePackBindingRecord]:
        resolved_scope = _coerce_market_profile_scope(market_profile_scope)
        scope_code = _scope_value(resolved_scope)
        _validate_upload_preconditions(verdict)
        assert verdict.sanitized_bytes is not None and verdict.asset_sha256 is not None

        clean_name = (original_filename or f"template_{verdict.template_slot_role.value.lower()}").strip()[:240]
        receipt = await self._blob_vault.put_claim_check_blob(
            container_name=SUPPLY_WORM_TEMPLATES_CONTAINER,
            content_bytes=verdict.sanitized_bytes,
            content_type=verdict.media_type,
            blob_name_override=verdict.asset_sha256,
        )
        worm_uri = build_flat_worm_template_uri(verdict.asset_sha256)
        assert receipt.claim_check_uri == worm_uri

        worm_event_id = uuid4()
        coalesced_json = json.dumps(
            _serialize_coalesced_placeholders(verdict.coalesced_placeholders),
            sort_keys=True,
            separators=(",", ":"),
        )
        new_asset_id = uuid4()

        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                # 1. Serialize per-(tenant, market_profile_scope) draft mutations & verify optional CAS BEFORE WORM pin
                await self._acquire_pack_advisory_lock(
                    cur,
                    tenant_id=tenant_id,
                    market_profile_scope=resolved_scope,
                )
                current_pack = await self._load_active_pack_in_cur(
                    cur,
                    tenant_id=tenant_id,
                    market_profile_scope=resolved_scope,
                    for_update=True,
                )
                _assert_pack_cas_matches(expected_pack_sha256, current_pack.pack_sha256)

                # 2. Append WORM governance pin INSIDE THE SAME TX CURSOR (`0` phantom WORM pins on rollback!)
                await self._append_worm_pin_atomically_in_cur(
                    cur,
                    WormGovernancePinInput(
                        event_id=worm_event_id,
                        tenant_id=tenant_id,
                        event_type=WormGovernanceEventType.GOVERNANCE_PIN_VERIFIED,
                        file_sha256=verdict.asset_sha256,
                        claim_check_uri=worm_uri,
                        entra_tid=actor_entra_tid,
                        entra_oid=actor_entra_oid,
                        actor_display_snapshot=actor_display,
                        roles_exercised=roles_exercised,
                        token_uti=token_uti,
                        auth_mode=auth_mode,
                        reason_code="TEMPLATE_ASSET_UPLOADED_W2",
                        decision_payload={
                            "template_slot_role": verdict.template_slot_role.value,
                            "tier_kind": TemplateResolutionTier.TIER_1_STEWARD_UPLOADED_WORM_ASSET.value,
                            "asset_sha256": verdict.asset_sha256,
                            "size_bytes": int(verdict.size_bytes),
                            "market_profile_scope": scope_code,
                            "detected_anchor_count": len(verdict.canonical_safety_anchors),
                            "check_c8_passed": True,
                        },
                    ),
                )

                await cur.execute(
                    """
                    INSERT INTO supply_output_template_assets (
                        template_asset_id, tenant_id, template_slot_role, tier_kind,
                        original_filename, media_type, asset_sha256, size_bytes,
                        worm_blob_uri, worm_blob_version_id, macro_and_external_rel_clean,
                        detected_anchor_slots, coalesced_placeholders_json,
                        market_profile_scope, uploaded_by_entra_oid, uploaded_by_display,
                        worm_governance_event_id
                    )
                    VALUES (
                        %s, %s, %s, 'TIER_1_STEWARD_UPLOADED_WORM_ASSET',
                        %s, %s, %s, %s,
                        %s, %s, TRUE,
                        %s, %s::jsonb,
                        %s, %s, %s,
                        %s
                    )
                    ON CONFLICT (tenant_id, asset_sha256, template_slot_role) DO NOTHING
                    """,
                    (
                        new_asset_id,
                        tenant_id,
                        verdict.template_slot_role.value,
                        clean_name,
                        verdict.media_type,
                        verdict.asset_sha256,
                        int(verdict.size_bytes),
                        worm_uri,
                        receipt.version_id,
                        sorted(verdict.detected_anchor_slots),
                        coalesced_json,
                        scope_code,
                        actor_entra_oid,
                        actor_display,
                        worm_event_id,
                    ),
                )
                await cur.execute(
                    """
                    SELECT template_asset_id, template_slot_role, tier_kind, original_filename,
                           media_type, asset_sha256, size_bytes, worm_blob_uri, worm_blob_version_id,
                           detected_anchor_slots, coalesced_placeholders_json, market_profile_scope,
                           uploaded_by_display, worm_governance_event_id, created_at_utc
                      FROM supply_output_template_assets
                     WHERE tenant_id = %s
                       AND asset_sha256 = %s
                       AND template_slot_role = %s
                    """,
                    (tenant_id, verdict.asset_sha256, verdict.template_slot_role.value),
                )
                asset_row = await cur.fetchone()
                assert asset_row is not None
                asset_desc = _row_to_asset_descriptor(asset_row)

                if not auto_bind_active_pack:
                    await cur.execute("SELECT public.supply_post_dml_wal_lsn()")
                    lsn_row = await cur.fetchone()
                    self._last_wal_lsn = str(lsn_row[0]) if (lsn_row and lsn_row[0] is not None) else None
                    return asset_desc, current_pack

                updated_slots = dict(current_pack.manifest.active_slots)
                updated_slots[verdict.template_slot_role] = asset_desc
                next_manifest = CorporateTemplatePackManifest(
                    schema_version="template_pack_manifest_v1",
                    tenant_id=str(tenant_id),
                    market_profile_scope=resolved_scope,
                    active_slots=updated_slots,
                )
                updated_pack = await self._persist_pack_binding_and_outbox_in_cur(
                    cur,
                    tenant_id=tenant_id,
                    market_profile_scope=resolved_scope,
                    manifest=next_manifest,
                    changed_slot=verdict.template_slot_role,
                    actor_entra_oid=actor_entra_oid,
                    actor_display=actor_display,
                    worm_event_id=worm_event_id,
                )
                return asset_desc, updated_pack

    async def bind_active_template_pack_slot(
        self,
        *,
        tenant_id: UUID,
        template_slot_role: TemplateArtifactSlot,
        template_asset_id: UUID | None,
        market_profile_scope: MarketProfileScope | str,
        actor_entra_tid: UUID,
        actor_entra_oid: UUID,
        actor_display: str,
        roles_exercised: tuple[str, ...],
        token_uti: str,
        auth_mode: str,
        expected_pack_sha256: str | None = None,
    ) -> TemplatePackBindingRecord:
        resolved_scope = _coerce_market_profile_scope(market_profile_scope)
        scope_code = _scope_value(resolved_scope)
        if template_slot_role is TemplateArtifactSlot.DEFERRED_COMMERCIAL_BOQ_DOCX:
            raise TemplateSecurityRejectedError(
                ["WALL_1_COMMERCIAL_TEMPLATE_PARKED: DEFERRED_COMMERCIAL_BOQ_DOCX cannot be bound in v1."]
            )

        tier2_base = build_tier2_builtin_canonical_manifest(
            tenant_id,
            market_profile_scope=resolved_scope,
            cartridge_dir=self._cartridge_dir,
        )

        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await self._acquire_pack_advisory_lock(
                    cur,
                    tenant_id=tenant_id,
                    market_profile_scope=resolved_scope,
                )
                current_pack = await self._load_active_pack_in_cur(
                    cur,
                    tenant_id=tenant_id,
                    market_profile_scope=resolved_scope,
                    for_update=True,
                )
                _assert_pack_cas_matches(expected_pack_sha256, current_pack.pack_sha256)

                chosen_desc: CorporateTemplateAssetDescriptor
                if template_asset_id is None:
                    chosen_desc = tier2_base.active_slots[template_slot_role]
                else:
                    await cur.execute(
                        """
                        SELECT template_asset_id, template_slot_role, tier_kind, original_filename,
                               media_type, asset_sha256, size_bytes, worm_blob_uri, worm_blob_version_id,
                               detected_anchor_slots, coalesced_placeholders_json, market_profile_scope,
                               uploaded_by_display, worm_governance_event_id, created_at_utc
                          FROM supply_output_template_assets
                         WHERE tenant_id = %s
                           AND template_slot_role = %s
                           AND template_asset_id = %s
                         LIMIT 1
                        """,
                        (tenant_id, template_slot_role.value, template_asset_id),
                    )
                    found_row = await cur.fetchone()
                    if found_row is None:
                        raise TemplateAssetNotFoundError(
                            f"Template asset '{template_asset_id}' not found for slot '{template_slot_role.value}'."
                        )
                    chosen_desc = _row_to_asset_descriptor(found_row)

                updated_slots = dict(current_pack.manifest.active_slots)
                updated_slots[template_slot_role] = chosen_desc
                next_manifest = CorporateTemplatePackManifest(
                    schema_version="template_pack_manifest_v1",
                    tenant_id=str(tenant_id),
                    market_profile_scope=resolved_scope,
                    active_slots=updated_slots,
                )
                c8_pre = verify_check_c8_template_pack_safety_and_closure(next_manifest, pricing_in_scope=False)
                if not c8_pre.passed:
                    raise CheckC8SafetyAnchorError(c8_pre)

                worm_event_id = uuid4()
                await self._append_worm_pin_atomically_in_cur(
                    cur,
                    WormGovernancePinInput(
                        event_id=worm_event_id,
                        tenant_id=tenant_id,
                        event_type=WormGovernanceEventType.GOVERNANCE_PIN_VERIFIED,
                        file_sha256=chosen_desc.asset_sha256,
                        claim_check_uri=chosen_desc.worm_blob_uri,
                        entra_tid=actor_entra_tid,
                        entra_oid=actor_entra_oid,
                        actor_display_snapshot=actor_display,
                        roles_exercised=roles_exercised,
                        token_uti=token_uti,
                        auth_mode=auth_mode,
                        reason_code="TEMPLATE_PACK_BINDING_UPDATED",
                        decision_payload={
                            "template_slot_role": template_slot_role.value,
                            "tier_kind": chosen_desc.tier_kind.value,
                            "asset_sha256": chosen_desc.asset_sha256,
                            "market_profile_scope": scope_code,
                            "reverted_to_tier2": template_asset_id is None,
                        },
                    ),
                )

                return await self._persist_pack_binding_and_outbox_in_cur(
                    cur,
                    tenant_id=tenant_id,
                    market_profile_scope=resolved_scope,
                    manifest=next_manifest,
                    changed_slot=template_slot_role,
                    actor_entra_oid=actor_entra_oid,
                    actor_display=actor_display,
                    worm_event_id=worm_event_id,
                )

    async def get_template_asset_bytes(
        self,
        tenant_id: UUID,
        *,
        template_slot_role: TemplateArtifactSlot,
        asset_sha256: str,
    ) -> bytes:
        norm_sha = (asset_sha256 or "").strip().lower()
        tier2_manifest = build_tier2_builtin_canonical_manifest(
            tenant_id,
            cartridge_dir=self._cartridge_dir,
        )
        t2_desc = tier2_manifest.active_slots.get(template_slot_role)
        if t2_desc is not None and t2_desc.asset_sha256 == norm_sha:
            return get_builtin_canonical_slot_bytes(template_slot_role, cartridge_dir=self._cartridge_dir)

        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT worm_blob_version_id
                      FROM supply_output_template_assets
                     WHERE tenant_id = %s
                       AND template_slot_role = %s
                       AND asset_sha256 = %s
                     LIMIT 1
                    """,
                    (tenant_id, template_slot_role.value, norm_sha),
                )
                row = await cur.fetchone()
                if row is None:
                    raise TemplateAssetNotFoundError(
                        f"Template bytes for slot '{template_slot_role.value}' sha '{norm_sha}' not found."
                    )
                ver_id = str(row[0]) if row[0] is not None else None
        return await self._blob_vault.get_claim_check_bytes(
            container_name=SUPPLY_WORM_TEMPLATES_CONTAINER,
            blob_name=norm_sha,
            version_id=ver_id,
            tenant_id=tenant_id,
        )

    async def save_stationery_preview_async(
        self,
        *,
        record: StationeryPreviewRecord,
    ) -> StationeryPreviewRecord:
        template_uuid = uuid5(
            NAMESPACE_URL,
            f"stationery-pack:{record.tenant_id}:{record.market_profile_scope}:{record.pack_sha256}",
        )
        blob_name_clean = record.manifest_blob_name.lstrip("/")
        preview_uri = f"blob://{self._preview_container}/{blob_name_clean}"
        expires_at = record.created_at_utc + timedelta(hours=1)
        async with tenant_scoped_tx(self._pool, record.tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    INSERT INTO public.supply_stationery_previews (
                        preview_id, tenant_id, template_id, preview_blob_uri,
                        preview_sha256, created_by_oid, expires_at_utc, created_at_utc
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (tenant_id, preview_id) DO UPDATE SET
                        preview_blob_uri = EXCLUDED.preview_blob_uri,
                        preview_sha256 = EXCLUDED.preview_sha256,
                        expires_at_utc = EXCLUDED.expires_at_utc
                    """,
                    (
                        record.preview_id,
                        record.tenant_id,
                        template_uuid,
                        preview_uri,
                        record.pack_sha256.strip().lower(),
                        record.tenant_id,
                        expires_at,
                        record.created_at_utc,
                    ),
                )
        return record

    async def get_stationery_preview_ro_async(
        self,
        *,
        tenant_id: UUID,
        preview_id: UUID,
    ) -> StationeryPreviewRecord | None:
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT preview_id, tenant_id, preview_blob_uri, trim(preview_sha256), created_at_utc
                      FROM public.supply_stationery_previews
                     WHERE tenant_id = %s
                       AND preview_id = %s
                       AND expires_at_utc > NOW()
                     LIMIT 1
                    """,
                    (tenant_id, preview_id),
                )
                row = await cur.fetchone()
        if row is None:
            return None
        prev_uri = str(row[2])
        pack_sha = str(row[3]).lower()
        created_dt = (
            row[4]
            if isinstance(row[4], datetime)
            else datetime.fromisoformat(str(row[4]).replace("Z", "+00:00"))
        )
        rest = prev_uri.removeprefix("blob://")
        container_name, _, manifest_blob = rest.partition("/")
        base_prefix = manifest_blob.rsplit("/", 1)[0] if "/" in manifest_blob else f"stationery-preview/{tenant_id}/{preview_id}"
        pdf_blob = f"{base_prefix}/preview.pdf"
        docx_blob = f"{base_prefix}/preview.docx"
        xlsx_blob = f"{base_prefix}/preview.xlsx"
        scope_str = "ALL_MARKETS"
        page_cnt = 1
        weak_etag = f'W/"preview-{preview_id}-{pack_sha[:12]}"'
        try:
            manifest_bytes = await self._blob_vault.get_claim_check_bytes(
                container_name=container_name or self._preview_container,
                blob_name=manifest_blob,
                tenant_id=tenant_id,
            )
            manifest_obj = json.loads(manifest_bytes.decode("utf-8"))
            if isinstance(manifest_obj, dict):
                scope_str = str(manifest_obj.get("market_profile_scope") or scope_str)
                page_cnt = max(1, int(manifest_obj.get("page_count") or 1))
                pdf_blob = str(manifest_obj.get("pdf_blob_name") or pdf_blob)
                docx_blob = str(manifest_obj.get("docx_blob_name") or docx_blob)
                xlsx_blob = str(manifest_obj.get("xlsx_blob_name") or xlsx_blob)
                weak_etag = str(manifest_obj.get("weak_etag") or weak_etag)
        except Exception:
            pass
        return StationeryPreviewRecord(
            preview_id=UUID(str(row[0])),
            tenant_id=UUID(str(row[1])),
            market_profile_scope=scope_str,
            pack_sha256=pack_sha,
            manifest_blob_name=manifest_blob,
            pdf_blob_name=pdf_blob,
            docx_blob_name=docx_blob,
            xlsx_blob_name=xlsx_blob,
            page_count=page_cnt,
            weak_etag=weak_etag,
            created_at_utc=created_dt,
        )


PostgresSupplyTemplateRepositoryAdapter = PostgresProposalTemplateRepositoryAdapter

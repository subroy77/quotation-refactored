"""Single-Mode PostgreSQL 16 Tenant & Buyer-NDA Installed-Base Asset History Adapter (`036`).

Coordinates (`RULE-03`):
- [Row 1: System of Record x Col 1: PostgreSQL 16 `FORCE RLS` + Restrictive Buyer NDA Read Adapter]
- Is It a Sidecar?: NO (executes read-only installed-base lookups inside `tenant_scoped_read_tx`
  binding `app.current_buyer_account_id` and failing closed with `()` whenever `buyer_account_id`
  is `None` or all lookup keys are blank).
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date, datetime
import json
from typing import Any
from uuid import UUID

from src.adapters.driven.db.pg_pool import tenant_scoped_read_tx
from src.core.ports.driven.installed_base_ports import (
    InstalledBaseAssetRecord,
    InstalledBaseHistoryPort,
    InstalledBaseLookupConfidence,
)
from src.core.shared_kernel.primitives import TenantId


def _parse_decoded_slot_pairs(raw: Any) -> tuple[tuple[str, str], ...]:
    parsed = json.loads(raw) if isinstance(raw, str) else raw
    if not parsed:
        return ()
    pairs: list[tuple[str, str]] = []
    if isinstance(parsed, Mapping):
        for k, v in sorted(parsed.items()):
            pairs.append((str(k), str(v)))
        return tuple(pairs)
    for item in parsed:
        if isinstance(item, Mapping):
            slot_id = str(item.get("slot_id") or item.get("slot") or "")
            token = str(item.get("token") or item.get("value") or "")
            if slot_id:
                pairs.append((slot_id, token))
        elif isinstance(item, (list, tuple)) and len(item) == 2:
            pairs.append((str(item[0]), str(item[1])))
    return tuple(pairs)


def _coerce_optional_date(raw: Any) -> date | None:
    if raw is None:
        return None
    if isinstance(raw, datetime):
        return raw.date()
    if isinstance(raw, date):
        return raw
    return date.fromisoformat(str(raw)[:10])


class PostgresInstalledBaseHistoryAdapter(InstalledBaseHistoryPort):
    """Fail-closed NDA-isolated PG16 installed-base lookup adapter over `036` and `040/030/034`."""

    def __init__(self, pool: Any) -> None:
        if pool is None:
            raise RuntimeError("PG_POOL_REQUIRED_SINGLE_MODE")
        self._pool = pool

    async def lookup_by_serial_or_work_order_async(
        self,
        *,
        tenant_id: TenantId,
        buyer_account_id: UUID | None,
        serial_number: str | None = None,
        work_order_ref: str | None = None,
        prior_quote_ref: str | None = None,
    ) -> tuple[InstalledBaseAssetRecord, ...]:
        if tenant_id is None:
            raise PermissionError("TENANT_ID_REQUIRED_FOR_INSTALLED_BASE")
        tid = tenant_id.value if isinstance(tenant_id, TenantId) else UUID(str(tenant_id))

        # Fail closed with 0 DB queries when buyer_account_id is absent (never NULL IS NOT DISTINCT FROM NULL).
        if buyer_account_id is None:
            return ()

        clean_sn = serial_number.strip() if isinstance(serial_number, str) and serial_number.strip() else None
        clean_wo = work_order_ref.strip() if isinstance(work_order_ref, str) and work_order_ref.strip() else None
        clean_pq = prior_quote_ref.strip() if isinstance(prior_quote_ref, str) and prior_quote_ref.strip() else None
        if clean_sn is None and clean_wo is None and clean_pq is None:
            return ()

        predicates: list[str] = []
        params: list[Any] = [str(tid), str(buyer_account_id)]
        if clean_sn is not None:
            predicates.append("serial_number = %s")
            params.append(clean_sn)
        if clean_wo is not None:
            predicates.append("work_order_ref = %s")
            params.append(clean_wo)
        if clean_pq is not None:
            predicates.append("prior_quote_ref = %s")
            params.append(clean_pq)

        results: list[InstalledBaseAssetRecord] = []
        async with tenant_scoped_read_tx(self._pool, tid) as conn:
            await conn.execute(
                "SELECT set_config('app.current_buyer_account_id', %s, true)",
                (str(buyer_account_id),),
            )
            async with conn.cursor() as cur:
                await cur.execute(
                    f"""
                    SELECT asset_uuid, buyer_account_id, serial_number, work_order_ref,
                           prior_quote_ref, original_family_code, original_model_code,
                           decoded_slot_pairs_json, original_supply_date
                      FROM public.demand_installed_base_assets
                     WHERE tenant_id = %s
                       AND buyer_account_id = %s
                       AND ({' OR '.join(predicates)})
                     ORDER BY original_supply_date DESC NULLS LAST, created_at_utc DESC
                    """,
                    tuple(params),
                )
                rows = await cur.fetchall()
                for r in rows:
                    row_sn = str(r[2]) if r[2] is not None else None
                    row_wo = str(r[3]) if r[3] is not None else None
                    row_pq = str(r[4]) if r[4] is not None else None
                    exact_match = (
                        (clean_sn is not None and row_sn == clean_sn)
                        or (clean_wo is not None and row_wo == clean_wo)
                    )
                    confidence = (
                        InstalledBaseLookupConfidence.EXACT_SERIAL_OR_WO_MATCH
                        if exact_match
                        else InstalledBaseLookupConfidence.BUYER_PO_REFERENCE_MATCH
                    )
                    results.append(
                        InstalledBaseAssetRecord(
                            asset_uuid=UUID(str(r[0])),
                            tenant_id=TenantId.from_any(tid),
                            buyer_account_id=UUID(str(r[1])) if r[1] is not None else None,
                            serial_number=row_sn,
                            work_order_ref=row_wo,
                            prior_quote_ref=row_pq,
                            original_family_code=str(r[5]),
                            original_model_code=str(r[6]),
                            decoded_slot_pairs=_parse_decoded_slot_pairs(r[7]),
                            original_supply_date=_coerce_optional_date(r[8]),
                            lookup_confidence=confidence,
                        )
                    )

                if not results and clean_pq is not None:
                    await cur.execute(
                        """
                        SELECT cc.configured_cluster_id,
                               r.buyer_account_id,
                               c.external_case_ref,
                               cc.selected_family_code,
                               COALESCE(cc.synthesized_model_code, cc.selected_family_code),
                               s.issued_at_utc
                          FROM public.demand_frozen_quote_snapshots AS s
                          JOIN public.demand_quote_revisions AS r
                            ON r.tenant_id = s.tenant_id
                           AND r.quote_case_uuid = s.quote_case_uuid
                           AND r.revision_label = s.revision_label
                          JOIN public.demand_quote_cases AS c
                            ON c.tenant_id = r.tenant_id
                           AND c.quote_case_uuid = r.quote_case_uuid
                          JOIN public.demand_configured_clusters AS cc
                            ON cc.tenant_id = r.tenant_id
                           AND cc.quote_case_uuid = r.quote_case_uuid
                           AND cc.revision_label = r.revision_label
                         WHERE r.tenant_id = %s
                           AND r.buyer_account_id = %s
                           AND c.external_case_ref = %s
                         ORDER BY s.issued_at_utc DESC, cc.spec_group_id ASC
                        """,
                        (str(tid), str(buyer_account_id), clean_pq),
                    )
                    fallback_rows = await cur.fetchall()
                    for fr in fallback_rows:
                        results.append(
                            InstalledBaseAssetRecord(
                                asset_uuid=UUID(str(fr[0])),
                                tenant_id=TenantId.from_any(tid),
                                buyer_account_id=UUID(str(fr[1])) if fr[1] is not None else None,
                                serial_number=None,
                                work_order_ref=None,
                                prior_quote_ref=str(fr[2]),
                                original_family_code=str(fr[3]),
                                original_model_code=str(fr[4]),
                                decoded_slot_pairs=(),
                                original_supply_date=_coerce_optional_date(fr[5]),
                                lookup_confidence=InstalledBaseLookupConfidence.BUYER_PO_REFERENCE_MATCH,
                            )
                        )

        return tuple(results)


__all__ = ["PostgresInstalledBaseHistoryAdapter"]

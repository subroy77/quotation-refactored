"""Rollback-Proof PostgreSQL 16 & In-Memory Micro-Rupee FinOps Ledger Adapters (`Q-S1P-23` / `Q-SS-36`).

Coordinates (`RULE-03`):
- [Row 4: System of Analysis + Row 5: System of Compliance x Col 1: Native PostgreSQL 16 Append-Only Ledger]
- Is It a Sidecar?: NO (`0` sidecar containers; checks out an independent short-lived connection from `pg_pool`
  and commits immediately so downstream domain rollbacks or worker retries NEVER erase real cloud Rupee charges).
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from src.adapters.driven.db.pg_pool import (
    require_pg_pool,
    role_scoped_read_tx,
    tenant_scoped_read_tx,
    tenant_scoped_tx,
)
from src.core.contexts.platform_operations.finops_calculator import (
    FinOpsCacheDisposition,
    FinOpsSummaryRollup,
    FinOpsUsageLedgerRecord,
    FinOpsUsagePulseInput,
    RateCardSnapshot,
    compute_call_cost_micros,
    summarize_finops_records,
)
from src.core.ports.driven.platform_vault_finops_worm_ports import FinOpsTelemetryPort

CANONICAL_DAY1_RATE_CARDS: dict[str, RateCardSnapshot] = {
    "azure-di:prebuilt-layout:2024-11-30:v1": RateCardSnapshot(
        rate_card_id="azure-di:prebuilt-layout:2024-11-30:v1",
        provider="AZURE_DI",
        model_or_sku="prebuilt-layout-s0",
        price_per_1k_pages_micro_usd=10_000_000,
        price_per_1m_in_uncached_micro_usd=0,
        price_per_1m_in_cached_micro_usd=0,
        price_per_1m_out_micro_usd=0,
        usd_to_inr_bps=865_000,
    ),
    "azure-openai:gpt-4.1:2025-04-14:v1": RateCardSnapshot(
        rate_card_id="azure-openai:gpt-4.1:2025-04-14:v1",
        provider="AZURE_OPENAI",
        model_or_sku="gpt-4.1",
        price_per_1k_pages_micro_usd=0,
        price_per_1m_in_uncached_micro_usd=2_000_000,
        price_per_1m_in_cached_micro_usd=500_000,
        price_per_1m_out_micro_usd=8_000_000,
        usd_to_inr_bps=865_000,
    ),
    "azure-openai:gpt-4.1-mini:2025-04-14:v1": RateCardSnapshot(
        rate_card_id="azure-openai:gpt-4.1-mini:2025-04-14:v1",
        provider="AZURE_OPENAI",
        model_or_sku="gpt-4.1-mini",
        price_per_1k_pages_micro_usd=0,
        price_per_1m_in_uncached_micro_usd=400_000,
        price_per_1m_in_cached_micro_usd=100_000,
        price_per_1m_out_micro_usd=1_600_000,
        usd_to_inr_bps=865_000,
    ),
    "azure-openai:o4-mini:2025-04-16:v1": RateCardSnapshot(
        rate_card_id="azure-openai:o4-mini:2025-04-16:v1",
        provider="AZURE_OPENAI",
        model_or_sku="o4-mini",
        price_per_1k_pages_micro_usd=0,
        price_per_1m_in_uncached_micro_usd=1_100_000,
        price_per_1m_in_cached_micro_usd=275_000,
        price_per_1m_out_micro_usd=4_400_000,
        usd_to_inr_bps=865_000,
    ),
    "azure-openai:gpt-4o:2024-11-20:v1": RateCardSnapshot(
        rate_card_id="azure-openai:gpt-4o:2024-11-20:v1",
        provider="AZURE_OPENAI",
        model_or_sku="gpt-4o-2024-11-20",
        price_per_1k_pages_micro_usd=0,
        price_per_1m_in_uncached_micro_usd=2_500_000,
        price_per_1m_in_cached_micro_usd=1_250_000,
        price_per_1m_out_micro_usd=10_000_000,
        usd_to_inr_bps=865_000,
    ),
    "azure-openai:o3-mini:2025-01-31:v1": RateCardSnapshot(
        rate_card_id="azure-openai:o3-mini:2025-01-31:v1",
        provider="AZURE_OPENAI",
        model_or_sku="o3-mini",
        price_per_1k_pages_micro_usd=0,
        price_per_1m_in_uncached_micro_usd=1_100_000,
        price_per_1m_in_cached_micro_usd=550_000,
        price_per_1m_out_micro_usd=4_400_000,
        usd_to_inr_bps=865_000,
    ),
    "azure-foundry:cross-vendor-critic:v1": RateCardSnapshot(
        rate_card_id="azure-foundry:cross-vendor-critic:v1",
        provider="AZURE_FOUNDRY_CROSS_VENDOR",
        model_or_sku="foundry-multimodal-critic",
        price_per_1k_pages_micro_usd=0,
        price_per_1m_in_uncached_micro_usd=3_000_000,
        price_per_1m_in_cached_micro_usd=750_000,
        price_per_1m_out_micro_usd=12_000_000,
        usd_to_inr_bps=865_000,
    ),
    "azure-openai:text-embedding-3-large:v1": RateCardSnapshot(
        rate_card_id="azure-openai:text-embedding-3-large:v1",
        provider="AZURE_OPENAI",
        model_or_sku="text-embedding-3-large",
        price_per_1k_pages_micro_usd=0,
        price_per_1m_in_uncached_micro_usd=130_000,
        price_per_1m_in_cached_micro_usd=0,
        price_per_1m_out_micro_usd=0,
        usd_to_inr_bps=865_000,
    ),
    "local-offline:zero-cost:v1": RateCardSnapshot(
        rate_card_id="local-offline:zero-cost:v1",
        provider="LOCAL_OFFLINE",
        model_or_sku="deterministic-cpu-zero-cost",
        price_per_1k_pages_micro_usd=0,
        price_per_1m_in_uncached_micro_usd=0,
        price_per_1m_in_cached_micro_usd=0,
        price_per_1m_out_micro_usd=0,
        usd_to_inr_bps=865_000,
    ),
}


def _compute_billed_and_avoided_micros(
    rate: RateCardSnapshot,
    pulse: FinOpsUsagePulseInput,
) -> tuple[int, int, int]:
    micro_usd, micro_inr = compute_call_cost_micros(
        rate,
        ocr_pages=pulse.ocr_pages_count,
        in_uncached_tokens=pulse.input_tokens_uncached,
        in_cached_tokens=pulse.input_tokens_cached,
        out_tokens=pulse.output_tokens,
    )
    if pulse.cache_disposition == FinOpsCacheDisposition.CACHE_HIT_AVOIDED:
        return 0, 0, micro_inr
    return micro_usd, micro_inr, 0


class PostgresFinOpsLedgerAdapter(FinOpsTelemetryPort):
    """PostgreSQL 16 `finops_usage_ledger` adapter (`NOBYPASSRLS` + independent rollback-proof commit)."""

    def __init__(self, pool: Any) -> None:
        self._pool = require_pg_pool(pool, owner="PostgresFinOpsLedgerAdapter")

    async def get_rate_card(self, rate_card_id: str) -> RateCardSnapshot:
        async with role_scoped_read_tx(self._pool) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT rate_card_id, provider, model_or_sku,
                           price_per_1k_pages_micro_usd, price_per_1m_in_uncached_micro_usd,
                           price_per_1m_in_cached_micro_usd, price_per_1m_out_micro_usd,
                           usd_to_inr_bps
                    FROM finops_rate_cards
                    WHERE rate_card_id = %s
                    """,
                    (rate_card_id,),
                )
                row = await cur.fetchone()
        if row is not None:
            return RateCardSnapshot(
                rate_card_id=str(row[0]),
                provider=str(row[1]),
                model_or_sku=str(row[2]),
                price_per_1k_pages_micro_usd=int(row[3]),
                price_per_1m_in_uncached_micro_usd=int(row[4]),
                price_per_1m_in_cached_micro_usd=int(row[5]),
                price_per_1m_out_micro_usd=int(row[6]),
                usd_to_inr_bps=int(row[7]),
            )
        if rate_card_id in CANONICAL_DAY1_RATE_CARDS:
            return CANONICAL_DAY1_RATE_CARDS[rate_card_id]
        raise KeyError(f"Unknown finops_rate_cards.rate_card_id '{rate_card_id}'.")

    async def record_usage_pulse_autocommit(
        self,
        pulse: FinOpsUsagePulseInput,
    ) -> FinOpsUsageLedgerRecord:
        """Commits usage pulse on its OWN pooled connection so domain rollbacks never erase spend."""
        rate = await self.get_rate_card(pulse.rate_card_id)
        billed_usd, billed_inr, avoided_inr = _compute_billed_and_avoided_micros(rate, pulse)

        async with tenant_scoped_tx(self._pool, pulse.tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    INSERT INTO finops_usage_ledger (
                        usage_event_id, tenant_id, idempotency_call_key,
                        economic_plane, lifecycle_cohort, operation_stage, cache_disposition,
                        w3c_trace_id, w3c_span_id,
                        supply_batch_id, supply_job_id, supply_artifact_id, demand_rfq_id, demand_quote_ver_id,
                        rate_card_id, attempt_seq, http_status_code, latency_ms,
                        ocr_pages_count, input_tokens_uncached, input_tokens_cached, output_tokens,
                        billed_cost_micro_usd, billed_cost_micro_inr, avoided_cost_micro_inr
                    )
                    VALUES (
                        %s, %s, %s,
                        %s, %s, %s, %s,
                        %s, %s,
                        %s, %s, %s, %s, %s,
                        %s, %s, %s, %s,
                        %s, %s, %s, %s,
                        %s, %s, %s
                    )
                    ON CONFLICT (tenant_id, idempotency_call_key) DO NOTHING
                    RETURNING recorded_at
                    """,
                    (
                        str(pulse.usage_event_id),
                        str(pulse.tenant_id),
                        pulse.idempotency_call_key,
                        pulse.economic_plane.value,
                        pulse.lifecycle_cohort.value,
                        pulse.operation_stage,
                        pulse.cache_disposition.value,
                        pulse.w3c_trace_id.lower(),
                        pulse.w3c_span_id.lower(),
                        str(pulse.supply_batch_id) if pulse.supply_batch_id else None,
                        str(pulse.supply_job_id) if pulse.supply_job_id else None,
                        str(pulse.supply_artifact_id) if pulse.supply_artifact_id else None,
                        str(pulse.demand_rfq_id) if pulse.demand_rfq_id else None,
                        str(pulse.demand_quote_ver_id) if pulse.demand_quote_ver_id else None,
                        pulse.rate_card_id,
                        pulse.attempt_seq,
                        pulse.http_status_code,
                        pulse.latency_ms,
                        pulse.ocr_pages_count,
                        pulse.input_tokens_uncached,
                        pulse.input_tokens_cached,
                        pulse.output_tokens,
                        billed_usd,
                        billed_inr,
                        avoided_inr,
                    ),
                )
                inserted = await cur.fetchone()
                stored_usage_event_id = str(pulse.usage_event_id)
                if inserted is not None:
                    rec_ts = inserted[0].isoformat() if hasattr(inserted[0], "isoformat") else str(inserted[0])
                else:
                    await cur.execute(
                        """
                        SELECT usage_event_id, recorded_at, billed_cost_micro_usd, billed_cost_micro_inr, avoided_cost_micro_inr
                        FROM finops_usage_ledger
                        WHERE idempotency_call_key = %s
                        """,
                        (pulse.idempotency_call_key,),
                    )
                    existing = await cur.fetchone()
                    if existing is None:
                        rec_ts = datetime.now(timezone.utc).isoformat()
                    else:
                        # Replay: the stored row is the record, including its event id.
                        stored_usage_event_id = str(existing[0])
                        rec_ts = existing[1].isoformat() if hasattr(existing[1], "isoformat") else str(existing[1])
                        billed_usd = int(existing[2])
                        billed_inr = int(existing[3])
                        avoided_inr = int(existing[4])

        return FinOpsUsageLedgerRecord(
            usage_event_id=stored_usage_event_id,
            tenant_id=str(pulse.tenant_id),
            idempotency_call_key=pulse.idempotency_call_key,
            recorded_at_utc=rec_ts,
            economic_plane=pulse.economic_plane.value,
            lifecycle_cohort=pulse.lifecycle_cohort.value,
            operation_stage=pulse.operation_stage,
            cache_disposition=pulse.cache_disposition.value,
            w3c_trace_id=pulse.w3c_trace_id.lower(),
            w3c_span_id=pulse.w3c_span_id.lower(),
            rate_card_id=pulse.rate_card_id,
            attempt_seq=pulse.attempt_seq,
            http_status_code=pulse.http_status_code,
            latency_ms=pulse.latency_ms,
            ocr_pages_count=pulse.ocr_pages_count,
            input_tokens_uncached=pulse.input_tokens_uncached,
            input_tokens_cached=pulse.input_tokens_cached,
            output_tokens=pulse.output_tokens,
            billed_cost_micro_usd=billed_usd,
            billed_cost_micro_inr=billed_inr,
            avoided_cost_micro_inr=avoided_inr,
        )

    async def get_tenant_finops_summary(
        self,
        tenant_id: UUID,
        *,
        recent_limit: int = 20,
    ) -> tuple[FinOpsSummaryRollup, tuple[FinOpsUsageLedgerRecord, ...]]:
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute("SELECT to_regclass('public.finops_usage_ledger') IS NOT NULL")
                exists_row = await cur.fetchone()
                if not exists_row or not exists_row[0]:
                    return summarize_finops_records(tenant_id, ()), ()

                await cur.execute(
                    """
                    SELECT usage_event_id, tenant_id, idempotency_call_key, recorded_at,
                           economic_plane, lifecycle_cohort, operation_stage, cache_disposition,
                           trim(w3c_trace_id), trim(w3c_span_id), rate_card_id,
                           attempt_seq, http_status_code, latency_ms,
                           ocr_pages_count, input_tokens_uncached, input_tokens_cached, output_tokens,
                           billed_cost_micro_usd, billed_cost_micro_inr, avoided_cost_micro_inr
                    FROM finops_usage_ledger
                    WHERE tenant_id = %s
                      AND recorded_at >= (date_trunc('month', NOW() AT TIME ZONE 'Asia/Kolkata') AT TIME ZONE 'Asia/Kolkata')
                    ORDER BY recorded_at DESC
                    """,
                    (str(tenant_id),),
                )
                rows = await cur.fetchall()

        records = tuple(
            FinOpsUsageLedgerRecord(
                usage_event_id=str(r[0]),
                tenant_id=str(r[1]),
                idempotency_call_key=str(r[2]),
                recorded_at_utc=r[3].isoformat() if hasattr(r[3], "isoformat") else str(r[3]),
                economic_plane=str(r[4]),
                lifecycle_cohort=str(r[5]),
                operation_stage=str(r[6]),
                cache_disposition=str(r[7]),
                w3c_trace_id=str(r[8]),
                w3c_span_id=str(r[9]),
                rate_card_id=str(r[10]),
                attempt_seq=int(r[11]),
                http_status_code=int(r[12]),
                latency_ms=int(r[13]),
                ocr_pages_count=int(r[14]),
                input_tokens_uncached=int(r[15]),
                input_tokens_cached=int(r[16]),
                output_tokens=int(r[17]),
                billed_cost_micro_usd=int(r[18]),
                billed_cost_micro_inr=int(r[19]),
                avoided_cost_micro_inr=int(r[20]),
            )
            for r in rows
        )
        summary = summarize_finops_records(tenant_id, records)
        return summary, records[: max(0, recent_limit)]

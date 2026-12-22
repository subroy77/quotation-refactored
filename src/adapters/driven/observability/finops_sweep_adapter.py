"""FinOps Retail Rate-Card Calibration & Claim-Check Orphan Sweep Adapter (`src/adapters/driven/observability/finops_sweep_adapter.py`).

Coordinates (`RULE-03`):
- [Row 4: System of Analysis & FinOps x Col 2: Retail Meter & Orphan Blob Sweep Adapter]
- Is It a Sidecar?: NO (executes FinOps submeter reconciliation and Claim-Check orphan GC).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import asdict
from decimal import Decimal
from typing import Any
from uuid import UUID

from src.adapters.driven.observability.finops_retail_calibrator import (
    fetch_azure_retail_prices_inr,
    parse_azure_retail_prices_to_rate_cards,
    reconcile_submeter_against_invoice_or_sku_hours,
    sweep_orphaned_claim_check_blobs,
)
from src.core.ports.driven.bundle_and_retrieval_ports import ArmSkuUsageHoursSample


async def run_admin_finops_calibration_and_sweep(
    *,
    tenant_id: UUID,
    billing_period_yyyymm: str,
    submeter_ai_estimated_micro_inr: int = 0,
    retail_payload_override: Mapping[str, Any] | None = None,
    cost_management_billed_total_inr: Decimal | None = None,
    csp_sku_hour_samples: Sequence[ArmSkuUsageHoursSample] = (),
    orphan_candidates: Sequence[Any] = (),
    referenced_uris_across_all_tenants: frozenset[str] = frozenset(),
    worm_sealed_uris: frozenset[str] = frozenset(),
    delete_callback: Any | None = None,
) -> dict[str, Any]:
    """Executes FinOps retail rate-card calibration and cross-tenant Claim-Check orphan sweep."""
    retail_payload = (
        dict(retail_payload_override)
        if retail_payload_override is not None
        else await fetch_azure_retail_prices_inr()
    )
    rate_cards = parse_azure_retail_prices_to_rate_cards(retail_payload)
    cal_receipt = reconcile_submeter_against_invoice_or_sku_hours(
        tenant_id=tenant_id,
        billing_period_yyyymm=billing_period_yyyymm,
        submeter_ai_estimated_micro_inr=submeter_ai_estimated_micro_inr,
        cost_management_billed_total_inr=cost_management_billed_total_inr,
        csp_sku_hour_samples=tuple(csp_sku_hour_samples),
        synced_rate_cards=rate_cards,
    )
    sweep_report = await sweep_orphaned_claim_check_blobs(
        candidates=orphan_candidates,
        referenced_uris_across_all_tenants=referenced_uris_across_all_tenants,
        worm_sealed_uris=worm_sealed_uris,
        delete_callback=delete_callback,
    )
    return {
        "calibration_receipt": cal_receipt.to_dict(),
        "orphan_sweep_report": asdict(sweep_report),
    }

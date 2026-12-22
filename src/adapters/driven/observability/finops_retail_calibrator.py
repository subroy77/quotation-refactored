"""Self-Populating FinOps Retail Rate-Card Calibrator, Orphan Blob Reconciler & PG16 Security Posture Verifier (`μ M6-FS1` / `μ M6-FS2`).

Coordinates (`RULE-03`):
- [Row 4: System of Analysis + Row 5: System of Compliance x Col 1/Col 5: Zero-SDK `httpx` Azure Retail Prices Sync + Reconciler]
- Is It a Sidecar?: NO (`0` always-on sidecars; runs on scale-to-zero daily sync or operator trigger at `₹0` idle cost).

Covers:
1. `μ M6-FS1`: Pulls INR prices from `https://prices.azure.com/api/retail/prices?currencyCode=INR` into `:v{k+1}`
   `RateCardEntry` records (`Decimal` arithmetic, `0` binary float drift) and reconciles `Microsoft.CostManagement/Query`
   (or CSP `ARM SKU × hours` fallback) against the `< 5 ms` FinOps sub-meter within `<= ₹50,000/mo` (`Wall 4`).
2. `μ M6-FS2 #2`: Cross-tenant Claim-Check orphan sweeper that verifies zero references across ALL tenants, WORM pins,
   and template bindings before deleting any unsealed orphan blob (protecting shared flat-hash `supply-worm-templates`).
3. `μ M6-FS2 #4`: Runtime verification of zero PostgreSQL superuser / `NOBYPASSRLS` on `quotation_app_runtime`
   plus `pgaudit.log` (`ddl, role`) posture.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
import hashlib
import json
import re
from typing import Any, Mapping, Sequence
from uuid import UUID, uuid4

from urllib.parse import urlparse

import httpx

from src.adapters.driven.db.pg_pool import require_pg_pool, role_scoped_read_tx
from src.core.contexts.platform_operations.finops_calculator import (
    BPS_SCALE,
    DEFAULT_MONTHLY_WALL_CAP_MICRO_INR,
    MICRO_UNITS_PER_RUPEE,
    RateCardSnapshot,
)
from src.core.ports.driven.bundle_and_retrieval_ports import (
    CostManagementActualsPort,
    PricingRetailMetersPort,
)
from src.core.shared_kernel.primitives import JsonObject
from src.core.shared_kernel.worm_ledger import canonicalize_jcs_bytes

AZURE_RETAIL_PRICES_INR_URL: str = "https://prices.azure.com/api/retail/prices?currencyCode=INR"
WALL4_MONTHLY_CEILING_MICRO_INR: int = DEFAULT_MONTHLY_WALL_CAP_MICRO_INR
_PROTECTED_EVAL_CONTAINERS: frozenset[str] = frozenset(
    {
        "eval-blind-holdout-vault",
        "eval-dev55-vault",
    }
)


@dataclass(frozen=True, slots=True)
class ArmSkuUsageHoursSample:
    """CSP `ARM SKU × hours` fallback sample when subscription-level CostManagement API is restricted."""

    resource_label: str
    arm_sku_name: str
    hours_elapsed: Decimal
    unit_rate_inr_per_hour: Decimal

    @property
    def total_micro_inr(self) -> int:
        raw = (self.hours_elapsed * self.unit_rate_inr_per_hour * Decimal(MICRO_UNITS_PER_RUPEE)).quantize(
            Decimal("1"),
            rounding=ROUND_HALF_UP,
        )
        return max(0, int(raw))


@dataclass(frozen=True, slots=True)
class FinOpsInvoiceCalibrationReceipt:
    """Immutable receipt produced by `AzureRetailAndInvoiceCalibrator` (`μ M6-FS1`)."""

    calibration_id: str
    tenant_id: str
    billing_period_yyyymm: str
    calibration_source: str
    submeter_estimated_micro_inr: int
    billed_actual_micro_inr: int
    infra_rent_micro_inr: int
    calibration_drift_bps: int
    calibrated_multiplier_bps: int
    synced_rate_card_ids: tuple[str, ...]
    within_wall4_ceiling: bool
    calibration_jcs_sha256: str
    recorded_at_utc: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "calibration_id": self.calibration_id,
            "tenant_id": self.tenant_id,
            "billing_period_yyyymm": self.billing_period_yyyymm,
            "calibration_source": self.calibration_source,
            "submeter_estimated_micro_inr": self.submeter_estimated_micro_inr,
            "billed_actual_micro_inr": self.billed_actual_micro_inr,
            "infra_rent_micro_inr": self.infra_rent_micro_inr,
            "calibration_drift_bps": self.calibration_drift_bps,
            "calibrated_multiplier_bps": self.calibrated_multiplier_bps,
            "synced_rate_card_ids": list(self.synced_rate_card_ids),
            "within_wall4_ceiling": self.within_wall4_ceiling,
            "calibration_jcs_sha256": self.calibration_jcs_sha256,
            "recorded_at_utc": self.recorded_at_utc,
        }


@dataclass(frozen=True, slots=True)
class CandidateVaultBlobItem:
    """Metadata descriptor for candidate orphan Claim-Check reconciliation (`μ M6-FS2 #2`)."""

    container_name: str
    blob_name: str
    age_seconds: int
    worm_retained_until_utc: str | None = None

    @property
    def claim_check_uri(self) -> str:
        return f"blob://{self.container_name}/{self.blob_name}"


@dataclass(frozen=True, slots=True)
class OrphanBlobSweepReport:
    """Summary of a cross-tenant safe Claim-Check orphan sweep (`μ M6-FS2 #2`)."""

    inspected_count: int
    swept_uris: tuple[str, ...]
    retained_referenced_uris: tuple[str, ...]
    retained_worm_or_grace_uris: tuple[str, ...]
    skipped_protected_eval_uris: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class PgRuntimeSecurityPostureReport:
    """Verification report for `SEC-04` zero-superuser + `NOBYPASSRLS` + `pgaudit` (`μ M6-FS2 #4`)."""

    runtime_role: str
    rolsuper_is_false: bool
    rolbypassrls_is_false: bool
    pgaudit_log_setting: str
    pgaudit_covers_ddl_and_role: bool

    @property
    def passed(self) -> bool:
        return (
            self.rolsuper_is_false
            and self.rolbypassrls_is_false
            and self.pgaudit_covers_ddl_and_role
        )


def parse_azure_retail_prices_to_rate_cards(
    retail_payload: Mapping[str, Any],
    *,
    next_version_number: int = 2,
    usd_to_inr_reference: Decimal = Decimal("86.5000"),
) -> tuple[RateCardSnapshot, ...]:
    """Converts `prices.azure.com/api/retail/prices?currencyCode=INR` JSON items into `:v{k+1}` `RateCardSnapshot` records."""
    ver = max(2, int(next_version_number))
    fx = Decimal(str(usd_to_inr_reference))
    if fx <= Decimal("0"):
        raise ValueError("usd_to_inr_reference must be strictly positive.")
    fx_bps = int((fx * BPS_SCALE).quantize(Decimal("1"), rounding=ROUND_HALF_UP))

    entries: list[RateCardSnapshot] = []
    llm_buckets: dict[str, dict[str, Any]] = {}

    for item in retail_payload.get("Items", []) or []:
        if not isinstance(item, Mapping):
            continue
        currency = str(item.get("currencyCode") or "INR").strip().upper()
        if currency != "INR":
            continue
        raw_price_str = str(item.get("retailPrice") if item.get("retailPrice") is not None else item.get("unitPrice") or "0")
        inr_unit_price = Decimal(raw_price_str)
        if inr_unit_price < Decimal("0"):
            continue

        service_name = str(item.get("serviceName") or "").lower()
        sku_name = str(item.get("skuName") or item.get("armSkuName") or "standard").strip()
        meter_name = str(item.get("meterName") or "").strip()
        product_name = str(item.get("productName") or "").strip()
        combined_desc = f"{service_name} {product_name} {sku_name} {meter_name}".lower()
        uom = str(item.get("unitOfMeasure") or "1K").upper()

        is_doc_intel = (
            "document intelligence" in combined_desc
            or "form recognizer" in combined_desc
            or (
                "cognitive services" in service_name
                and any(k in combined_desc for k in ("prebuilt", "layout", "pages", "s0"))
                and "token" not in combined_desc
            )
        )

        if is_doc_intel:
            # Normalize INR retail price to 1,000 pages (`price_per_1k_pages_micro_usd`)
            per_1k_inr = inr_unit_price if ("1K" in uom or "1000" in uom) else (inr_unit_price * Decimal("1000"))
            micro_usd_1k = int(
                ((per_1k_inr / fx) * Decimal(MICRO_UNITS_PER_RUPEE)).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
            )
            slug = f"azure-di-{sku_name.lower().replace(' ', '-')}:v{ver}"
            entries.append(
                RateCardSnapshot(
                    rate_card_id=slug[:80],
                    provider="AZURE_DI",
                    model_or_sku=sku_name[:80],
                    price_per_1k_pages_micro_usd=max(0, micro_usd_1k),
                    price_per_1m_in_uncached_micro_usd=0,
                    price_per_1m_in_cached_micro_usd=0,
                    price_per_1m_out_micro_usd=0,
                    usd_to_inr_bps=fx_bps,
                )
            )
        elif any(k in service_name for k in ("openai", "foundry", "cognitive services")):
            # Normalize INR retail price to 1,000,000 tokens (`price_per_1m_*_micro_usd`) without fabricated multipliers!
            per_1m_inr = inr_unit_price * Decimal("1000") if ("1K" in uom or "1000" in uom) else inr_unit_price
            micro_usd_1m = max(
                0,
                int(
                    ((per_1m_inr / fx) * Decimal(MICRO_UNITS_PER_RUPEE)).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
                ),
            )
            leg_hint = f"{sku_name} {meter_name}".lower()
            base_sku = sku_name
            for strip_tok in ("cached input", "cached", "output", "completion", "input", "prompt"):
                idx_tok = base_sku.lower().find(strip_tok)
                if idx_tok > 2:
                    base_sku = base_sku[:idx_tok].strip(" -_/")
                    break
            bucket_key = (base_sku or sku_name).lower().replace(" ", "-")
            bucket = llm_buckets.setdefault(
                bucket_key,
                {
                    "sku_label": base_sku or sku_name,
                    "uncached": None,
                    "cached": None,
                    "out": None,
                },
            )
            if "cached" in leg_hint and "uncached" not in leg_hint:
                bucket["cached"] = micro_usd_1m
            elif any(k in leg_hint for k in ("out", "output", "completion")):
                bucket["out"] = micro_usd_1m
            else:
                bucket["uncached"] = micro_usd_1m

    for b_key, b_vals in llm_buckets.items():
        uncached_val = int(b_vals["uncached"]) if b_vals["uncached"] is not None else 0
        cached_val = int(b_vals["cached"]) if b_vals["cached"] is not None else 0
        out_val = int(b_vals["out"]) if b_vals["out"] is not None else 0
        missing_legs: list[str] = []
        if b_vals["uncached"] is None:
            missing_legs.append("IN")
        if b_vals["cached"] is None:
            missing_legs.append("CACHED")
        if b_vals["out"] is None:
            missing_legs.append("OUT")
        sku_label = str(b_vals["sku_label"])
        if missing_legs:
            sku_label = f"{sku_label} [UNCALIBRATED:{','.join(missing_legs)}]"
        slug = f"azure-openai-{b_key[:56]}:v{ver}"
        entries.append(
            RateCardSnapshot(
                rate_card_id=slug[:80],
                provider="AZURE_OPENAI",
                model_or_sku=sku_label[:80],
                price_per_1k_pages_micro_usd=0,
                price_per_1m_in_uncached_micro_usd=uncached_val,
                price_per_1m_in_cached_micro_usd=cached_val,
                price_per_1m_out_micro_usd=out_val,
                usd_to_inr_bps=fx_bps,
            )
        )
    return tuple(entries)


def reconcile_submeter_against_invoice_or_sku_hours(
    *,
    tenant_id: UUID,
    billing_period_yyyymm: str,
    submeter_ai_estimated_micro_inr: int,
    cost_management_billed_total_inr: Decimal | None = None,
    csp_sku_hour_samples: Sequence[ArmSkuUsageHoursSample] = (),
    synced_rate_cards: Sequence[RateCardSnapshot] = (),
) -> FinOpsInvoiceCalibrationReceipt:
    """Reconciles `< 5 ms` AI sub-meter spend + infra rent against `CostManagement/Query` or CSP `ARM SKU × hours`."""
    infra_rent_micro = sum(s.total_micro_inr for s in csp_sku_hour_samples)
    combined_estimated_micro = max(0, int(submeter_ai_estimated_micro_inr)) + infra_rent_micro

    if cost_management_billed_total_inr is not None:
        source = "AZURE_COST_MANAGEMENT_QUERY"
        billed_micro = int(
            (Decimal(str(cost_management_billed_total_inr)) * Decimal(MICRO_UNITS_PER_RUPEE)).quantize(
                Decimal("1"),
                rounding=ROUND_HALF_UP,
            )
        )
    else:
        source = "CSP_ARM_SKU_HOURS_FALLBACK"
        billed_micro = combined_estimated_micro

    billed_micro = max(0, billed_micro)
    if combined_estimated_micro > 0:
        drift_bps = int(
            (
                (Decimal(billed_micro - combined_estimated_micro) * Decimal("10000"))
                / Decimal(combined_estimated_micro)
            ).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
        )
        raw_mult = int(
            ((Decimal(billed_micro) * Decimal("10000")) / Decimal(combined_estimated_micro)).quantize(
                Decimal("1"),
                rounding=ROUND_HALF_UP,
            )
        )
    else:
        drift_bps = 0
        raw_mult = 10_000

    clamped_drift = max(-10_000, min(50_000, drift_bps))
    clamped_mult = max(5_000, min(20_000, raw_mult))
    within_wall4 = billed_micro <= WALL4_MONTHLY_CEILING_MICRO_INR
    card_ids = tuple(c.rate_card_id for c in synced_rate_cards)
    cal_id = str(uuid4())
    rec_ts = datetime.now(timezone.utc).isoformat()

    jcs_payload = {
        "calibration_id": cal_id,
        "tenant_id": str(tenant_id),
        "billing_period_yyyymm": billing_period_yyyymm,
        "calibration_source": source,
        "submeter_estimated_micro_inr": combined_estimated_micro,
        "billed_actual_micro_inr": billed_micro,
        "infra_rent_micro_inr": infra_rent_micro,
        "calibration_drift_bps": clamped_drift,
        "calibrated_multiplier_bps": clamped_mult,
        "synced_rate_card_ids": list(card_ids),
        "within_wall4_ceiling": within_wall4,
    }
    cal_sha = hashlib.sha256(canonicalize_jcs_bytes(jcs_payload)).hexdigest()

    return FinOpsInvoiceCalibrationReceipt(
        calibration_id=cal_id,
        tenant_id=str(tenant_id),
        billing_period_yyyymm=billing_period_yyyymm,
        calibration_source=source,
        submeter_estimated_micro_inr=combined_estimated_micro,
        billed_actual_micro_inr=billed_micro,
        infra_rent_micro_inr=infra_rent_micro,
        calibration_drift_bps=clamped_drift,
        calibrated_multiplier_bps=clamped_mult,
        synced_rate_card_ids=card_ids,
        within_wall4_ceiling=within_wall4,
        calibration_jcs_sha256=cal_sha,
        recorded_at_utc=rec_ts,
    )


MAX_AZURE_RETAIL_PRICE_PAGES: int = 200


def _is_azure_retail_prices_url(url: str) -> bool:
    """True for an https link on the retail-prices host (the API's links carry an explicit `:443`)."""
    parsed = urlparse(url)
    expected = urlparse(AZURE_RETAIL_PRICES_INR_URL)
    return (
        parsed.scheme == "https"
        and parsed.hostname == expected.hostname
        and parsed.port in (None, 443)
        and parsed.path == expected.path
    )


async def fetch_azure_retail_prices_inr(
    *,
    filter_query: str = (
        "serviceName eq 'Cognitive Services' or serviceName eq 'Foundry Tools' or serviceName eq 'Azure OpenAI'"
    ),
    transport: httpx.AsyncBaseTransport | None = None,
    timeout_seconds: int = 15,
) -> JsonObject:
    """Fetches public unauthenticated INR retail prices from `prices.azure.com` (`₹0` idle, `0` secrets, `0` floats)."""
    # The API returns one page at a time and links the next one in `NextPageLink`. Every page is
    # read and merged; a result cut off by the page cap is refused, never returned as complete.
    merged: JsonObject = {"Items": []}
    items: list[Any] = []
    next_url: str | None = AZURE_RETAIL_PRICES_INR_URL
    params: dict[str, str] | None = {"currencyCode": "INR", "$filter": filter_query}
    pages_read = 0
    async with httpx.AsyncClient(transport=transport, timeout=max(1, int(timeout_seconds))) as client:
        while next_url:
            if pages_read >= MAX_AZURE_RETAIL_PRICE_PAGES:
                raise RuntimeError(
                    f"AZURE_RETAIL_PRICES_PAGE_CAP_EXCEEDED: more than {MAX_AZURE_RETAIL_PRICE_PAGES} pages; narrow the filter."
                )
            resp = await client.get(next_url, params=params, headers={"Accept": "application/json"})
            resp.raise_for_status()
            data = json.loads(resp.text, parse_float=str)
            pages_read += 1
            if not isinstance(data, Mapping):
                break
            if pages_read == 1:
                merged = dict(data)
            page_items = data.get("Items")
            if isinstance(page_items, list):
                items.extend(page_items)
            raw_next = data.get("NextPageLink")
            next_url = raw_next.strip() if isinstance(raw_next, str) and raw_next.strip() else None
            if next_url is not None and not _is_azure_retail_prices_url(next_url):
                raise RuntimeError("AZURE_RETAIL_PRICES_UNEXPECTED_NEXT_PAGE_HOST")
            params = None  # the link already carries the query
    merged["Items"] = items
    merged["Count"] = len(items)
    merged["NextPageLink"] = None
    return merged


class HttpAzureRetailMetersAdapter(PricingRetailMetersPort):
    """Concrete `httpx` Driven Adapter implementing `PricingRetailMetersPort` (`BUG-18`, `0` floats)."""

    def __init__(
        self,
        *,
        filter_query: str = (
            "serviceName eq 'Cognitive Services' or serviceName eq 'Foundry Tools' or serviceName eq 'Azure OpenAI'"
        ),
        transport: httpx.AsyncBaseTransport | None = None,
        timeout_seconds: int = 15,
    ) -> None:
        self._filter_query = filter_query
        self._transport = transport
        self._timeout_seconds = max(1, int(timeout_seconds))

    async def fetch_retail_prices_inr(self) -> JsonObject:
        return await fetch_azure_retail_prices_inr(
            filter_query=self._filter_query,
            transport=self._transport,
            timeout_seconds=self._timeout_seconds,
        )


_YYYYMM_RE = re.compile(r"\A20\d{2}(?:0[1-9]|1[0-2])\Z")


class AzureCostManagementActualsAdapter(CostManagementActualsPort):
    """Concrete `httpx` Driven Adapter implementing `CostManagementActualsPort` (`BUG-18`, `0` floats).

    When `subscription_scope` or `bearer_token_provider` is not configured (e.g. CSP/MCA tenants
    without direct subscription `CostManagement Reader` or local scale-to-zero dev), returns `None`
    so `TenantGovernanceAndFinOpsUseCase` deterministically engages the CSP `ARM SKU x hours` /
    sub-meter fallback lane.
    """

    def __init__(
        self,
        *,
        subscription_scope: str = "",
        bearer_token_provider: Callable[[], Awaitable[str | None]] | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
        timeout_seconds: int = 15,
    ) -> None:
        self._subscription_scope = subscription_scope.strip().strip("/")
        self._bearer_token_provider = bearer_token_provider
        self._transport = transport
        self._timeout_seconds = max(1, int(timeout_seconds))

    async def query_billing_period_actuals_inr(
        self,
        *,
        billing_period_yyyymm: str,
    ) -> Decimal | None:
        clean_period = billing_period_yyyymm.strip()
        if not _YYYYMM_RE.fullmatch(clean_period):
            raise ValueError(f"INVALID_BILLING_PERIOD_YYYYMM:{billing_period_yyyymm!r}")
        if not self._subscription_scope or self._bearer_token_provider is None:
            return None
        token = await self._bearer_token_provider()
        if not token or not token.strip():
            return None

        year = int(clean_period[:4])
        month = int(clean_period[4:6])
        if month == 12:
            next_year, next_month = year + 1, 1
        else:
            next_year, next_month = year, month + 1
        from_iso = f"{year:04d}-{month:02d}-01T00:00:00Z"
        to_iso = f"{next_year:04d}-{next_month:02d}-01T00:00:00Z"
        url = (
            f"https://management.azure.com/{self._subscription_scope}"
            "/providers/Microsoft.CostManagement/query?api-version=2023-11-01"
        )
        query_body = {
            "type": "ActualCost",
            "timeframe": "Custom",
            "timePeriod": {"from": from_iso, "to": to_iso},
            "dataset": {
                "granularity": "None",
                "aggregation": {"totalCost": {"name": "PreTaxCost", "function": "Sum"}},
            },
        }
        async with httpx.AsyncClient(transport=self._transport, timeout=self._timeout_seconds) as client:
            resp = await client.post(
                url,
                json=query_body,
                headers={
                    "Authorization": f"Bearer {token.strip()}",
                    "Accept": "application/json",
                },
            )
            if resp.status_code in (401, 403, 404):
                return None
            resp.raise_for_status()
            doc = json.loads(resp.text, parse_float=str)

        props = doc.get("properties") if isinstance(doc, Mapping) else None
        rows = props.get("rows") if isinstance(props, Mapping) else None
        if not isinstance(rows, Sequence) or not rows:
            return Decimal("0")
        total_inr = Decimal("0")
        for row in rows:
            if isinstance(row, Sequence) and row:
                total_inr += Decimal(str(row[0] or "0"))
        return max(Decimal("0"), total_inr)


async def sweep_orphaned_claim_check_blobs(
    *,
    candidates: Sequence[CandidateVaultBlobItem],
    referenced_uris_across_all_tenants: frozenset[str],
    worm_sealed_uris: frozenset[str] = frozenset(),
    min_grace_age_seconds: int = 3600,
    delete_callback: Any | None = None,
) -> OrphanBlobSweepReport:
    """`μ M6-FS2 #2`: Sweeps unsealed, unreferenced orphan Claim-Check blobs ONLY after cross-tenant ref-check.

    Safety invariants:
    1. NEVER touches `eval-blind-holdout-vault` or `eval-dev55-vault` (`Wall 5` airlock).
    2. NEVER touches any blob referenced by ANY tenant (`referenced_uris_across_all_tenants`), preventing
       premature deletion on shared flat-hash `supply-worm-templates/<sha256>` when Tenant A and Tenant B
       upload identical starter/corporate templates!
    3. NEVER touches WORM-retained blobs or young blobs (`age_seconds < min_grace_age_seconds`).
    """
    grace = max(300, int(min_grace_age_seconds))
    swept: list[str] = []
    retained_ref: list[str] = []
    retained_worm_or_grace: list[str] = []
    skipped_eval: list[str] = []

    for item in candidates:
        uri = item.claim_check_uri
        if item.container_name in _PROTECTED_EVAL_CONTAINERS:
            skipped_eval.append(uri)
            continue
        if (
            uri in referenced_uris_across_all_tenants
            or item.blob_name in referenced_uris_across_all_tenants
        ):
            retained_ref.append(uri)
            continue
        if (
            item.worm_retained_until_utc is not None
            or uri in worm_sealed_uris
            or item.age_seconds < grace
        ):
            retained_worm_or_grace.append(uri)
            continue
        if delete_callback is not None:
            await delete_callback(item.container_name, item.blob_name)
        swept.append(uri)

    return OrphanBlobSweepReport(
        inspected_count=len(candidates),
        swept_uris=tuple(swept),
        retained_referenced_uris=tuple(retained_ref),
        retained_worm_or_grace_uris=tuple(retained_worm_or_grace),
        skipped_protected_eval_uris=tuple(skipped_eval),
    )


def evaluate_pg_runtime_security_posture(
    *,
    runtime_role: str,
    rolsuper: bool,
    rolbypassrls: bool,
    pgaudit_log_setting: str,
) -> PgRuntimeSecurityPostureReport:
    """`μ M6-FS2 #4`: Pure verifier checking `rolsuper=FALSE`, `rolbypassrls=FALSE`, and `pgaudit.log` (`ddl, role`)."""
    tokens = {t.strip().lower() for t in (pgaudit_log_setting or "").split(",") if t.strip()}
    covers = ("ddl" in tokens and "role" in tokens) or ("all" in tokens)
    return PgRuntimeSecurityPostureReport(
        runtime_role=runtime_role,
        rolsuper_is_false=(not bool(rolsuper)),
        rolbypassrls_is_false=(not bool(rolbypassrls)),
        pgaudit_log_setting=pgaudit_log_setting,
        pgaudit_covers_ddl_and_role=covers,
    )


async def probe_live_pg_runtime_security_posture(pool: Any) -> dict[str, Any]:
    """Queries live PG16 posture via `066` `probe_pg_audit_posture_ro()` (`LIVE-BUG-02` zero `42501`)."""
    pg_pool = require_pg_pool(pool, owner="probe_live_pg_runtime_security_posture")
    async with role_scoped_read_tx(pg_pool, db_role="quotation_app_runtime") as conn:
        async with conn.cursor() as cur:
            await cur.execute(
                "SELECT to_regprocedure('public.probe_pg_audit_posture_ro()') IS NOT NULL"
            )
            has_probe = await cur.fetchone()
            if has_probe and bool(has_probe[0]):
                await cur.execute(
                    """
                    SELECT runtime_role, rolsuper, rolbypassrls,
                           pgaudit_extension_installed, pgaudit_log_setting,
                           shared_preload_libraries, unforced_rls_table_count
                      FROM public.probe_pg_audit_posture_ro()
                    """
                )
                row = await cur.fetchone()
                if row is None:
                    return {"mode": "POSTGRESQL_16", "passed": False, "unforced_rls_table_count": -1}
                pgaudit_ext = bool(row[3])
                pgaudit_log_str = str(row[4] or "")
                rep = evaluate_pg_runtime_security_posture(
                    runtime_role=str(row[0]),
                    rolsuper=bool(row[1]),
                    rolbypassrls=bool(row[2]),
                    # The real setting: an installed extension with nothing configured logs nothing.
                    pgaudit_log_setting=pgaudit_log_str,
                )
                unforced_cnt = int(row[6] or 0)
                return {
                    "mode": "POSTGRESQL_16",
                    "passed": bool(rep.passed and unforced_cnt == 0),
                    "runtime_role": rep.runtime_role,
                    "rolsuper_is_false": rep.rolsuper_is_false,
                    "rolbypassrls_is_false": rep.rolbypassrls_is_false,
                    "pgaudit_extension_installed": pgaudit_ext,
                    "pgaudit_log_setting": pgaudit_log_str,
                    "shared_preload_libraries": str(row[5] or ""),
                    "unforced_rls_table_count": unforced_cnt,
                }

            await cur.execute(
                """
                SELECT r.rolname, r.rolsuper, r.rolbypassrls,
                       EXISTS(SELECT 1 FROM pg_catalog.pg_extension WHERE extname = 'pgaudit') AS pgaudit_ext,
                       COALESCE(current_setting('pgaudit.log', TRUE), '') AS pgaudit_log_setting,
                       (
                           SELECT COUNT(*)
                             FROM pg_class c
                             JOIN pg_namespace n ON n.oid = c.relnamespace
                            WHERE n.nspname = 'public'
                              AND c.relkind IN ('r', 'p')
                              AND c.relrowsecurity = TRUE
                              AND NOT c.relforcerowsecurity
                       ) AS unforced_rls_cnt
                  FROM pg_roles r
                 WHERE r.rolname = current_user
                """
            )
            row = await cur.fetchone()
            if row is None:
                return {"mode": "POSTGRESQL_16", "passed": False, "unforced_rls_table_count": -1}
            pgaudit_ext = bool(row[3])
            rep = evaluate_pg_runtime_security_posture(
                runtime_role=str(row[0]),
                rolsuper=bool(row[1]),
                rolbypassrls=bool(row[2]),
                pgaudit_log_setting=str(row[4] or ""),
            )
            unforced_cnt = int(row[5] or 0)
            return {
                "mode": "POSTGRESQL_16",
                "passed": bool(rep.passed and unforced_cnt == 0),
                "runtime_role": rep.runtime_role,
                "rolsuper_is_false": rep.rolsuper_is_false,
                "rolbypassrls_is_false": rep.rolbypassrls_is_false,
                "pgaudit_extension_installed": pgaudit_ext,
                "pgaudit_log_setting": rep.pgaudit_log_setting,
                "shared_preload_libraries": "",
                "unforced_rls_table_count": unforced_cnt,
            }


__all__ = [
    "AZURE_RETAIL_PRICES_INR_URL",
    "ArmSkuUsageHoursSample",
    "AzureCostManagementActualsAdapter",
    "CandidateVaultBlobItem",
    "FinOpsInvoiceCalibrationReceipt",
    "HttpAzureRetailMetersAdapter",
    "OrphanBlobSweepReport",
    "PgRuntimeSecurityPostureReport",
    "WALL4_MONTHLY_CEILING_MICRO_INR",
    "evaluate_pg_runtime_security_posture",
    "fetch_azure_retail_prices_inr",
    "parse_azure_retail_prices_to_rate_cards",
    "probe_live_pg_runtime_security_posture",
    "reconcile_submeter_against_invoice_or_sku_hours",
    "sweep_orphaned_claim_check_blobs",
]

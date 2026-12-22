"""Ring 0 Shared Kernel Live FinOps Ledger IST Parity & Band-B Policy Plane Contracts (`Q-DS-54`).

Pure Python stdlib frozen value objects and IST window helpers (`0` upward imports, `0` floats, `0` `Any`).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from enum import StrEnum
import re
from uuid import UUID

IST_OFFSET_MINUTES: int = 330

IST_TIMEZONE = timezone(timedelta(minutes=IST_OFFSET_MINUTES), name="IST")

IST_POSTGRES_TIMEZONE_NAME: str = "Asia/Kolkata"

_BILLING_PERIOD_YYYYMM_RE: re.Pattern[str] = re.compile(
    r"\A[0-9]{4}-(?:0[1-9]|1[0-2])\Z",
    re.ASCII,
)

_RATE_CARD_ID_RE: re.Pattern[str] = re.compile(
    r"\A[^\r\n]+:v[1-9][0-9]*\Z",
    re.ASCII,
)

SYSTEM_BOOTSTRAP_ACTOR_OID: UUID = UUID("00000000-0000-5000-8000-000000000001")

DEFAULT_SUPPLY_DAILY_SOFT_CAP_MICRO_INR: int = 5_000_000_000

DEFAULT_SUPPLY_PER_BATCH_CAP_MICRO_INR: int = 2_500_000_000

DEFAULT_SUPPLY_LANE3_RESERVE_MICRO_INR: int = 250_000_000

CANONICAL_CALIBRATION_SOURCES: frozenset[str] = frozenset(
    {
        "AZURE_COST_MANAGEMENT_QUERY",
        "CSP_ARM_SKU_HOURS_FALLBACK",
        "AZURE_RETAIL_PRICES_SYNC",
    }
)

DEFAULT_RETAIL_CALIBRATION_SOURCE: str = "AZURE_RETAIL_PRICES_SYNC"

CANONICAL_FINOPS_PROVIDERS: frozenset[str] = frozenset(
    {
        "AZURE_DI",
        "AZURE_OPENAI",
        "AZURE_FOUNDRY_CROSS_VENDOR",
        "LOCAL_OFFLINE",
    }
)

CANONICAL_MIGRATION_027_RATE_CARD_IDS: frozenset[str] = frozenset(
    {
        "azure-openai:gpt-4o:2024-11-20:v1",
        "azure-openai:o3-mini:2025-01-31:v1",
        "azure-foundry:cross-vendor-critic:v1",
    }
)


class BandBPolicyDomainExtension(StrEnum):
    """Additive Band-B policy domains extending 054's 10 canonical domains to 13 in 060 (`LM-31` + `Q-DS-06`)."""

    TENANT_BOOTSTRAP_PROFILE = "TENANT_BOOTSTRAP_PROFILE"
    SAFETY_RECALL_LEDGER = "SAFETY_RECALL_LEDGER"
    DEMAND_MISSING_FACT_AND_TOXIC_GUARDS = "DEMAND_MISSING_FACT_AND_TOXIC_GUARDS"


INTERNAL_NON_STEWARD_BAND_B_DOMAINS: frozenset[str] = frozenset(
    {
        BandBPolicyDomainExtension.TENANT_BOOTSTRAP_PROFILE.value,
        BandBPolicyDomainExtension.SAFETY_RECALL_LEDGER.value,
    }
)


@dataclass(frozen=True, slots=True)
class FinOpsIstWindowRange:
    """Exact UTC-anchored instants for the current Asia/Kolkata IST billing month and calendar day (`LM-32`)."""

    as_of_utc_iso: str
    ist_month_start_utc_iso: str
    ist_day_start_utc_iso: str
    ist_billing_period_yyyymm: str
    iana_timezone_name: str = IST_POSTGRES_TIMEZONE_NAME

    def __post_init__(self) -> None:
        if self.iana_timezone_name != IST_POSTGRES_TIMEZONE_NAME:
            raise ValueError("FINOPS_TIMEZONE_MUST_BE_ASIA_KOLKATA")
        if _BILLING_PERIOD_YYYYMM_RE.fullmatch(self.ist_billing_period_yyyymm) is None:
            raise ValueError("INVALID_IST_BILLING_PERIOD_YYYYMM")


@dataclass(frozen=True, slots=True)
class LiveFinOpsBudgetParitySnapshot:
    """Canonical key-aligned budget and live IST spend snapshot closing `LM-29`."""

    tenant_id: UUID
    monthly_ceiling_micro_inr: int
    daily_soft_cap_micro_inr: int
    per_batch_cap_micro_inr: int
    lane3_reserve_micro_inr: int
    mtd_settled_spend_micro_inr: int
    daily_settled_spend_micro_inr: int
    soft_alert_bps: int
    serialize_throttle_bps: int
    ist_window: FinOpsIstWindowRange

    def __post_init__(self) -> None:
        if any(
            isinstance(v, bool) or not isinstance(v, int)
            for v in (
                self.monthly_ceiling_micro_inr,
                self.daily_soft_cap_micro_inr,
                self.per_batch_cap_micro_inr,
                self.lane3_reserve_micro_inr,
                self.mtd_settled_spend_micro_inr,
                self.daily_settled_spend_micro_inr,
                self.soft_alert_bps,
                self.serialize_throttle_bps,
            )
        ):
            raise ValueError("FINOPS_PARITY_SNAPSHOT_REQUIRES_STRICT_INT")
        if self.monthly_ceiling_micro_inr <= 0:
            raise ValueError("MONTHLY_CEILING_MICRO_INR_MUST_BE_POSITIVE")
        if self.daily_soft_cap_micro_inr <= 0 or self.per_batch_cap_micro_inr <= 0:
            raise ValueError("DAILY_AND_BATCH_CAPS_MUST_BE_POSITIVE")
        if self.lane3_reserve_micro_inr < 0:
            raise ValueError("LANE3_RESERVE_CANNOT_BE_NEGATIVE")
        if self.mtd_settled_spend_micro_inr < 0 or self.daily_settled_spend_micro_inr < 0:
            raise ValueError("SETTLED_SPEND_CANNOT_BE_NEGATIVE")
        if self.daily_settled_spend_micro_inr > self.mtd_settled_spend_micro_inr:
            raise ValueError("DAILY_SPEND_CANNOT_EXCEED_MTD_SPEND")
        if not (
            1000 <= self.soft_alert_bps <= 9500
            and 5000 <= self.serialize_throttle_bps <= 9900
            and self.soft_alert_bps < self.serialize_throttle_bps
        ):
            raise ValueError("FINOPS_ALERT_THROTTLE_BPS_ORDERING_INVALID")


@dataclass(frozen=True, slots=True)
class CalibratedRateCardRegistrationCommand:
    """Exact 8-argument command bound 1:1 to `003` `finops_rate_cards` and `060` SQL publisher (`LM-13`/`LM-30`)."""

    rate_card_id: str
    provider: str
    model_or_sku: str
    price_per_1k_pages_micro_usd: int
    price_per_1m_in_uncached_micro_usd: int
    price_per_1m_in_cached_micro_usd: int
    price_per_1m_out_micro_usd: int
    usd_to_inr_bps: int
    calibration_source: str = DEFAULT_RETAIL_CALIBRATION_SOURCE

    def __post_init__(self) -> None:
        if any(
            isinstance(v, bool) or not isinstance(v, int)
            for v in (
                self.price_per_1k_pages_micro_usd,
                self.price_per_1m_in_uncached_micro_usd,
                self.price_per_1m_in_cached_micro_usd,
                self.price_per_1m_out_micro_usd,
                self.usd_to_inr_bps,
            )
        ):
            raise ValueError("INVALID_FINOPS_MICRO_RATE_OR_FX_BPS")
        rc = self.rate_card_id.strip(" ")
        if len(rc) < 4 or _RATE_CARD_ID_RE.fullmatch(rc) is None:
            raise ValueError(f"INVALID_RATE_CARD_VERSION_ID:{self.rate_card_id}")
        if self.provider not in CANONICAL_FINOPS_PROVIDERS:
            raise ValueError(f"UNSUPPORTED_FINOPS_PROVIDER:{self.provider}")
        if not self.model_or_sku.strip(" ") or "\r" in self.model_or_sku or "\n" in self.model_or_sku:
            raise ValueError("EMPTY_FINOPS_MODEL_OR_SKU")
        if (
            self.price_per_1k_pages_micro_usd < 0
            or self.price_per_1m_in_uncached_micro_usd < 0
            or self.price_per_1m_in_cached_micro_usd < 0
            or self.price_per_1m_out_micro_usd < 0
            or self.usd_to_inr_bps <= 0
        ):
            raise ValueError("INVALID_FINOPS_MICRO_RATE_OR_FX_BPS")
        if self.calibration_source not in CANONICAL_CALIBRATION_SOURCES:
            raise ValueError(f"INVALID_CALIBRATION_SOURCE:{self.calibration_source}")


def compute_ist_month_and_day_utc_bounds(as_of_utc: datetime) -> FinOpsIstWindowRange:
    """Computes exact UTC instants matching PostgreSQL `Asia/Kolkata` IST month and day starts."""
    if as_of_utc.tzinfo is None or as_of_utc.utcoffset() is None:
        raise ValueError("NAIVE_DATETIME_FORBIDDEN_FOR_FINOPS_IST_WINDOW")
    utc_dt = as_of_utc.astimezone(timezone.utc)
    ist_dt = utc_dt.astimezone(IST_TIMEZONE)
    ist_month_start = datetime(ist_dt.year, ist_dt.month, 1, 0, 0, 0, tzinfo=IST_TIMEZONE)
    ist_day_start = datetime(ist_dt.year, ist_dt.month, ist_dt.day, 0, 0, 0, tzinfo=IST_TIMEZONE)
    return FinOpsIstWindowRange(
        as_of_utc_iso=utc_dt.isoformat(),
        ist_month_start_utc_iso=ist_month_start.astimezone(timezone.utc).isoformat(),
        ist_day_start_utc_iso=ist_day_start.astimezone(timezone.utc).isoformat(),
        ist_billing_period_yyyymm=f"{ist_dt.year:04d}-{ist_dt.month:02d}",
    )


def project_live_finops_budget_parity_mapping(
    snapshot: LiveFinOpsBudgetParitySnapshot,
) -> dict[str, int | str]:
    """Emits the exact canonical key set consumed by `TenantGovernanceAndFinOpsUseCase` (`LM-29`)."""
    return {
        "monthly_ceiling_micro_inr": snapshot.monthly_ceiling_micro_inr,
        "daily_soft_cap_micro_inr": snapshot.daily_soft_cap_micro_inr,
        "per_batch_cap_micro_inr": snapshot.per_batch_cap_micro_inr,
        "lane3_reserve_micro_inr": snapshot.lane3_reserve_micro_inr,
        "mtd_settled_spend_micro_inr": snapshot.mtd_settled_spend_micro_inr,
        "daily_settled_spend_micro_inr": snapshot.daily_settled_spend_micro_inr,
        "soft_alert_bps": snapshot.soft_alert_bps,
        "serialize_throttle_bps": snapshot.serialize_throttle_bps,
        "ist_billing_period_yyyymm": snapshot.ist_window.ist_billing_period_yyyymm,
    }


def resolve_band_b_policy_actor_oid(
    *,
    policy_domain: str,
    actor_oid: UUID | None,
) -> UUID:
    """Enforces non-null `updated_by_oid` for `supply_tenant_band_b_policies` (`LM-31`)."""
    if actor_oid is not None:
        return actor_oid
    if policy_domain == BandBPolicyDomainExtension.TENANT_BOOTSTRAP_PROFILE.value:
        return SYSTEM_BOOTSTRAP_ACTOR_OID
    raise ValueError(f"UPDATED_BY_OID_REQUIRED_FOR_POLICY_DOMAIN:{policy_domain}")


__all__: tuple[str, ...] = (
    "BandBPolicyDomainExtension",
    "CANONICAL_CALIBRATION_SOURCES",
    "CANONICAL_FINOPS_PROVIDERS",
    "CANONICAL_MIGRATION_027_RATE_CARD_IDS",
    "CalibratedRateCardRegistrationCommand",
    "DEFAULT_RETAIL_CALIBRATION_SOURCE",
    "DEFAULT_SUPPLY_DAILY_SOFT_CAP_MICRO_INR",
    "DEFAULT_SUPPLY_LANE3_RESERVE_MICRO_INR",
    "DEFAULT_SUPPLY_PER_BATCH_CAP_MICRO_INR",
    "FinOpsIstWindowRange",
    "INTERNAL_NON_STEWARD_BAND_B_DOMAINS",
    "IST_OFFSET_MINUTES",
    "IST_POSTGRES_TIMEZONE_NAME",
    "IST_TIMEZONE",
    "LiveFinOpsBudgetParitySnapshot",
    "SYSTEM_BOOTSTRAP_ACTOR_OID",
    "compute_ist_month_and_day_utc_bounds",
    "project_live_finops_budget_parity_mapping",
    "resolve_band_b_policy_actor_oid",
)

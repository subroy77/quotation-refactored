"""Ring-0 Supply Cowlishaw Decimal FinOps, Cross-Suite Alignment and Four-Tier Metrology Contracts.

Pure Python 3.12 standard-library Layer-0 leaf module (zero upward ``src.*`` imports,
zero ``typing.Any``, zero binary ``float``, zero ``math``, zero ``getattr``/``hasattr``/``setattr``,
zero ``del`` statements, zero bare ``assert``, zero mutable dataclass fields, and zero
meta-coordinate or instance-pack bias tokens).

Coordinates:
- [Row 4: System of Analysis + Row 5: System of Compliance + Row 7: Infrastructure Plumbing
   x Col 1: In-Engine Native Pure Python 3.12 Stdlib Ring-0 Contracts]
- Is It a Sidecar?: NO (executes natively in-process at Rs. 0 marginal cloud spend).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
from enum import StrEnum
import re
from typing import Final

# ---------------------------------------------------------------------------
# Pure Numeric, FX, Envelope, Cross-Suite and Metrology Constants
# ---------------------------------------------------------------------------

SUPPLY_FINOPS_ONE_THOUSAND_DEC: Final[Decimal] = Decimal("1000")
SUPPLY_FINOPS_ONE_MILLION_DEC: Final[Decimal] = Decimal("1000000")
SUPPLY_FINOPS_BPS_SCALE_DEC: Final[Decimal] = Decimal("10000")
SUPPLY_FINOPS_MICRO_UNITS_PER_INR: Final[int] = 1_000_000

SUPPLY_FX_BASELINE_USD_TO_INR_BPS: Final[int] = 865_000
SUPPLY_FX_STRESS_USD_TO_INR_BPS: Final[int] = 920_000

SUPPLY_WALL_FOUR_MONTHLY_CEILING_MICRO_INR: Final[int] = 50_000_000_000
SUPPLY_COLD_START_SEED_CAP_MICRO_INR: Final[int] = 3_500_000_000
SUPPLY_MONTHLY_DELTA_CAP_MICRO_INR: Final[int] = 1_500_000_000
SUPPLY_DAILY_SOFT_CAP_MICRO_INR: Final[int] = 300_000_000
SUPPLY_PER_BATCH_CAP_MICRO_INR: Final[int] = 500_000_000
SUPPLY_LANE_THREE_RESERVE_MICRO_INR: Final[int] = 250_000_000

SUPPLY_FIXED_INFRA_HIGH_MICRO_INR: Final[int] = 10_250_000_000
SUPPLY_FIXED_INFRA_LOW_MICRO_INR: Final[int] = 7_550_000_000
SUPPLY_SHADOW_CANARY_RESERVE_MICRO_INR: Final[int] = 1_500_000_000
SUPPLY_DEMAND_BASELINE_QUOTE_COUNT: Final[int] = 1_500
SUPPLY_DEMAND_1500_QUOTES_MICRO_USD: Final[int] = 172_952_250

SUPPLY_COPILOT_MAX_TPM_SHARE_BPS: Final[int] = 1_500
SUPPLY_COPILOT_SLOT_THREE_POOL_TPM: Final[int] = 90_000
SUPPLY_COPILOT_SLOT_FIVE_POOL_TPM: Final[int] = 45_000
SUPPLY_COPILOT_SLOT_THREE_SUBCAP_TPM: Final[int] = 13_500
SUPPLY_COPILOT_SLOT_FIVE_SUBCAP_TPM: Final[int] = 6_750
SUPPLY_COPILOT_SUBCAP_RUPEE_MICRO_INR: Final[int] = 225_000_000

SUPPLY_SLOT_FIVE_CANONICAL_PROVIDER: Final[str] = "AZURE_OPENAI"
SUPPLY_SLOT_FIVE_CANONICAL_LINEAGE: Final[str] = "OPENAI_GPT4O"
SUPPLY_SLOT_FIVE_CANONICAL_VERSION: Final[str] = "2024-11-20"
SUPPLY_SLOT_FIVE_CANONICAL_RATE_CARD_ID: Final[str] = "azure-openai:gpt-4o:2024-11-20:v1"
SUPPLY_SLOT_FIVE_LEGACY_DRIFT_RATE_CARD_ID: Final[str] = "azure-foundry:cross-vendor-critic:v1"

SUPPLY_BAND_B_LIVE_ENUM_FROZEN_COUNT: Final[int] = 10
SUPPLY_BAND_B_CANONICAL_UNION_COUNT: Final[int] = 16
SUPPLY_ALIGNED_FITNESS_SUITE_COUNT: Final[int] = 10
SUPPLY_SHARED_KERNEL_BARREL_MODULE_COUNT: Final[int] = 29

SUPPLY_METROLOGY_TIER_ONE_CEILING_MS: Final[int] = 2_000
SUPPLY_METROLOGY_TIER_TWO_CEILING_MS: Final[int] = 10_000
SUPPLY_METROLOGY_TIER_THREE_CEILING_MS: Final[int] = 12_000
SUPPLY_METROLOGY_TIER_FOUR_CEILING_MS: Final[int] = 75_000

SUPPLY_SENSOR_CATALOG_PRIOR_COUNT: Final[int] = 89
SUPPLY_SENSOR_CATALOG_CURRENT_TURN_COUNT: Final[int] = 11
SUPPLY_SENSOR_CATALOG_TOTAL_COUNT: Final[int] = 100

# Canonical exact-micro-INR verification anchors (Cowlishaw Decimal ROUND_HALF_UP)
CANONICAL_COLD_START_EXPLICIT_MICRO_INR_865: Final[int] = 496_704_672
CANONICAL_COLD_START_EXPLICIT_MICRO_INR_920: Final[int] = 528_287_000
CANONICAL_STEADY_ONE_X_MICRO_INR_865: Final[int] = 224_504_275
CANONICAL_STEADY_ONE_X_MICRO_INR_920: Final[int] = 238_779_100
CANONICAL_STEADY_TWO_X_MICRO_INR_865: Final[int] = 449_008_550
CANONICAL_STEADY_TWO_X_MICRO_INR_920: Final[int] = 477_558_200
CANONICAL_STEADY_THREE_X_MICRO_INR_865: Final[int] = 673_512_825
CANONICAL_STEADY_THREE_X_MICRO_INR_920: Final[int] = 716_337_300

_PG_BIGINT_MAX: Final[int] = 9_223_372_036_854_775_807
_ASCII_TRIMMED_RE: Final[re.Pattern[str]] = re.compile(r"\A[!-~](?:[ -~]*[!-~])?\Z", re.ASCII)
_RFC3339_UTC_RE: Final[re.Pattern[str]] = re.compile(
    r"\A[0-9]{4}-(?:0[1-9]|1[0-2])-(?:0[1-9]|[12][0-9]|3[01])"
    r"T(?:[01][0-9]|2[0-3]):[0-5][0-9]:[0-5][0-9](?:\.[0-9]{1,6})?"
    r"(?:Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])\Z",
    re.ASCII,
)
_FORMATTED_INR_RE: Final[re.Pattern[str]] = re.compile(r"\A[0-9]+\.[0-9]{2}\Z", re.ASCII)
_SENSOR_SUB_ID_RE: Final[re.Pattern[str]] = re.compile(r"\AINV-SR-(?:0[1-9]|1[0-2])[A-Z]\Z", re.ASCII)
_VIOLATION_CODE_RE: Final[re.Pattern[str]] = re.compile(r"\A[A-Z0-9_:-]{1,128}\Z", re.ASCII)
_CONTROL_OR_NONSPACE_WS_RE: Final[re.Pattern[str]] = re.compile(r"[\x00-\x1f\x7f\u00a0\u2028\u2029]")


# ---------------------------------------------------------------------------
# Internal Fail-Closed Validation Helpers (0 Any, 0 float, 0 bare assert)
# ---------------------------------------------------------------------------


def _require_non_bool_int(value: int, field_name: str, *, minimum: int = 0, maximum: int | None = None) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise SupplyDecimalArithmeticError(f"{field_name} must be a non-bool int.")
    if value < minimum:
        raise SupplyDecimalArithmeticError(f"{field_name} must be >= {minimum}, got {value}.")
    if maximum is not None and value > maximum:
        raise SupplyDecimalArithmeticError(f"{field_name} must be <= {maximum}, got {value}.")
    return value


def _require_bool(value: bool, field_name: str) -> bool:
    if not isinstance(value, bool):
        raise SupplyFinOpsContractError(f"{field_name} must be a strict bool.")
    return value


def _require_trimmed_ascii(value: str, field_name: str, *, max_len: int = 160) -> str:
    if not isinstance(value, str):
        raise SupplyFinOpsContractError(f"{field_name} must be a str.")
    if not value or len(value) > max_len:
        raise SupplyFinOpsContractError(f"{field_name} length must be in 1..{max_len}.")
    if _CONTROL_OR_NONSPACE_WS_RE.search(value) is not None or _ASCII_TRIMMED_RE.match(value) is None:
        raise SupplyFinOpsContractError(f"{field_name} must be trimmed printable ASCII with zero control chars.")
    return value


def _require_rfc3339_timestamp(value: str, field_name: str) -> str:
    if not isinstance(value, str):
        raise SupplyFinOpsContractError(f"{field_name} must be an ISO-8601 str.")
    if _CONTROL_OR_NONSPACE_WS_RE.search(value) is not None or _RFC3339_UTC_RE.match(value) is None:
        raise SupplyFinOpsContractError(f"{field_name} must match strict RFC-3339 timestamp grammar.")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise SupplyFinOpsContractError(f"{field_name} is not a valid Gregorian calendar date-time.") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise SupplyFinOpsContractError(f"{field_name} must carry an explicit UTC or offset timezone.")
    return value


def _require_finite_decimal(value: Decimal, field_name: str) -> Decimal:
    if not isinstance(value, Decimal) or not value.is_finite():
        raise SupplyDecimalArithmeticError(f"{field_name} must be a finite Decimal.")
    return value


def _require_string_tuple(values: tuple[str, ...], field_name: str, *, unique: bool = False) -> tuple[str, ...]:
    if not isinstance(values, tuple):
        raise SupplyFinOpsContractError(f"{field_name} must be an immutable tuple[str, ...].")
    seen: set[str] = set()
    for idx, item in enumerate(values):
        _require_trimmed_ascii(item, f"{field_name}[{idx}]", max_len=240)
        if unique:
            if item in seen:
                raise SupplyFinOpsContractError(f"{field_name} contains duplicate entry '{item}'.")
            seen.add(item)
    return values


def _require_violation_tuple(values: tuple[str, ...], field_name: str) -> tuple[str, ...]:
    _require_string_tuple(values, field_name, unique=True)
    for idx, item in enumerate(values):
        if _VIOLATION_CODE_RE.match(item) is None:
            raise SupplyFinOpsContractError(f"{field_name}[{idx}] must match canonical violation token grammar.")
    return values


def _require_safe_repo_paths(values: tuple[str, ...], field_name: str, *, unique: bool = False) -> tuple[str, ...]:
    _require_string_tuple(values, field_name, unique=unique)
    for idx, path_str in enumerate(values):
        if "\\" in path_str or path_str.startswith("/") or path_str.endswith("/"):
            raise SupplyMetrologyBudgetError(f"{field_name}[{idx}] must be a normalized relative POSIX path.")
        for seg in path_str.split("/"):
            if seg in ("", ".", ".."):
                raise SupplyMetrologyBudgetError(f"{field_name}[{idx}] contains illegal traversal segment '{seg}'.")
    return values


def _quantize_micro_inr_2dp(micro_inr: int) -> str:
    rupees = (Decimal(micro_inr) / SUPPLY_FINOPS_ONE_MILLION_DEC).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return f"{rupees:f}"


# ---------------------------------------------------------------------------
# Typed Ring-0 Exceptions (4)
# ---------------------------------------------------------------------------


class SupplyFinOpsContractError(ValueError):
    """Base contract violation for Supply FinOps, cross-suite alignment, and metrology guards."""


class SupplyDecimalArithmeticError(SupplyFinOpsContractError):
    """Raised when exact Cowlishaw Decimal arithmetic or integer scaling invariants fail."""


class SupplyMetrologyBudgetError(SupplyFinOpsContractError):
    """Raised when single-pass AST reuse, tier ceilings, or Read-Only fences are breached."""


class SupplySensorCatalogError(SupplyFinOpsContractError):
    """Raised when the consolidated 100-triple INV-SR sensor registry fails uniqueness or witness checks."""


# ---------------------------------------------------------------------------
# Closed Ring-0 StrEnums (7)
# ---------------------------------------------------------------------------


class SupplyFinOpsCohortKind(StrEnum):
    """Lifecycle cost cohorts in ``finops_usage_ledger``."""

    SUPPLY_COLD_START_SEED = "SUPPLY_COLD_START_SEED"
    SUPPLY_MONTHLY_DELTA = "SUPPLY_MONTHLY_DELTA"
    SUPPLY_REEXTRACT_UPGRADE = "SUPPLY_REEXTRACT_UPGRADE"
    DEMAND_LIVE_QUOTE = "DEMAND_LIVE_QUOTE"
    DEMAND_SHADOW_CANARY = "DEMAND_SHADOW_CANARY"


class SupplyFinOpsPlaneKind(StrEnum):
    """Economic planes in ``finops_usage_ledger``."""

    SUPPLY_SIDE = "SUPPLY_SIDE"
    DEMAND_SIDE = "DEMAND_SIDE"
    GOVERNANCE_AUDIT = "GOVERNANCE_AUDIT"


class SupplyFinOpsRoundingPolicy(StrEnum):
    """Decimal rounding discipline across FinOps calculators, calibrators, and use cases."""

    ROUND_HALF_UP_CANONICAL = "ROUND_HALF_UP_CANONICAL"
    ROUND_HALF_EVEN_DRIFT = "ROUND_HALF_EVEN_DRIFT"
    AMBIENT_CONTEXT_UNSAFE = "AMBIENT_CONTEXT_UNSAFE"


class SupplyDecimalScenarioKind(StrEnum):
    """Five combined monthly platform spend reconciliation scenarios under Wall 4."""

    CONSERVATIVE_BUDGET_CEILING = "CONSERVATIVE_BUDGET_CEILING"
    FX_SCALED_FIXED_INFRA_CEILING = "FX_SCALED_FIXED_INFRA_CEILING"
    PROJECTED_ACTUAL_STEADY_HIGH_SHADOW = "PROJECTED_ACTUAL_STEADY_HIGH_SHADOW"
    PROJECTED_ACTUAL_STEADY_LOW_NO_SHADOW = "PROJECTED_ACTUAL_STEADY_LOW_NO_SHADOW"
    MONTH_ONE_COLD_START_PEAK = "MONTH_ONE_COLD_START_PEAK"


class SupplyMetrologyTierKind(StrEnum):
    """Honest four-tier local CPU metrology budgets replacing the falsified single 10s bundle."""

    FAST_ALGEBRAIC_CORE = "FAST_ALGEBRAIC_CORE"
    HB_AST_STRUCTURAL_CORE = "HB_AST_STRUCTURAL_CORE"
    FULL_PURE_CPU_SINGLE_PASS = "FULL_PURE_CPU_SINGLE_PASS"
    EXTENDED_LOCAL_TOOLING = "EXTENDED_LOCAL_TOOLING"


class SupplyMetrologyAuditVerdict(StrEnum):
    """Outcome classification for the single-pass metrology and read-only preservation gate."""

    PASS = "PASS"
    FAIL_BUDGET_EXCEEDED = "FAIL_BUDGET_EXCEEDED"
    FAIL_REDUNDANT_AST_PARSE = "FAIL_REDUNDANT_AST_PARSE"
    FAIL_READONLY_MUTATION = "FAIL_READONLY_MUTATION"
    FAIL_SENSOR_CATALOG_DRIFT = "FAIL_SENSOR_CATALOG_DRIFT"


class SupplySensorCatalogFamily(StrEnum):
    """Twelve canonical Supply Redo invariant sensor families."""

    INV_SR_01 = "INV-SR-01"
    INV_SR_02 = "INV-SR-02"
    INV_SR_03 = "INV-SR-03"
    INV_SR_04 = "INV-SR-04"
    INV_SR_05 = "INV-SR-05"
    INV_SR_06 = "INV-SR-06"
    INV_SR_07 = "INV-SR-07"
    INV_SR_08 = "INV-SR-08"
    INV_SR_09 = "INV-SR-09"
    INV_SR_10 = "INV-SR-10"
    INV_SR_11 = "INV-SR-11"
    INV_SR_12 = "INV-SR-12"


# ---------------------------------------------------------------------------
# Frozen Ring-0 Value Records / DTOs (11)
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class SupplyDecimalRateCardSpec:
    """Immutable integer micro-USD rate-card specification mirrored from PG16 ``finops_rate_cards``."""

    rate_card_id: str
    provider_vendor: str
    model_or_sku: str
    price_per_1k_pages_micro_usd: int
    price_per_1m_in_uncached_micro_usd: int
    price_per_1m_in_cached_micro_usd: int
    price_per_1m_out_micro_usd: int

    def __post_init__(self) -> None:
        _require_trimmed_ascii(self.rate_card_id, "rate_card_id", max_len=96)
        _require_trimmed_ascii(self.provider_vendor, "provider_vendor", max_len=64)
        _require_trimmed_ascii(self.model_or_sku, "model_or_sku", max_len=64)
        _require_non_bool_int(self.price_per_1k_pages_micro_usd, "price_per_1k_pages_micro_usd")
        _require_non_bool_int(self.price_per_1m_in_uncached_micro_usd, "price_per_1m_in_uncached_micro_usd")
        _require_non_bool_int(self.price_per_1m_in_cached_micro_usd, "price_per_1m_in_cached_micro_usd")
        _require_non_bool_int(self.price_per_1m_out_micro_usd, "price_per_1m_out_micro_usd")


@dataclass(frozen=True, slots=True)
class SupplyDecimalUsageLineSpec:
    """Immutable per-step Supply AI/OCR call usage specification."""

    line_label: str
    rate_card_id: str
    call_count: int
    ocr_pages_per_call: int = 0
    in_uncached_per_call: int = 0
    in_cached_per_call: int = 0
    out_tokens_per_call: int = 0

    def __post_init__(self) -> None:
        _require_trimmed_ascii(self.line_label, "line_label", max_len=96)
        _require_trimmed_ascii(self.rate_card_id, "rate_card_id", max_len=96)
        _require_non_bool_int(self.call_count, "call_count", minimum=0, maximum=1_000_000)
        _require_non_bool_int(self.ocr_pages_per_call, "ocr_pages_per_call", minimum=0, maximum=100_000)
        _require_non_bool_int(self.in_uncached_per_call, "in_uncached_per_call", minimum=0, maximum=100_000_000)
        _require_non_bool_int(self.in_cached_per_call, "in_cached_per_call", minimum=0, maximum=100_000_000)
        _require_non_bool_int(self.out_tokens_per_call, "out_tokens_per_call", minimum=0, maximum=100_000_000)


@dataclass(frozen=True, slots=True)
class SupplyDecimalCostBreakdownDto:
    """Exact Cowlishaw Decimal cost breakdown for a Supply workload profile."""

    profile_name: str
    usd_to_inr_bps: int
    line_items: tuple[tuple[str, int, int, str], ...]
    total_micro_usd: int
    total_micro_inr: int
    formatted_total_inr: str
    envelope_cap_micro_inr: int
    cap_utilization_bps: int
    within_envelope_cap: bool
    rounding_policy: SupplyFinOpsRoundingPolicy
    computed_at_utc: str

    def __post_init__(self) -> None:
        _require_trimmed_ascii(self.profile_name, "profile_name", max_len=96)
        _require_non_bool_int(self.usd_to_inr_bps, "usd_to_inr_bps", minimum=1, maximum=10_000_000)
        if not isinstance(self.line_items, tuple) or not (1 <= len(self.line_items) <= 256):
            raise SupplyDecimalArithmeticError("line_items must be a tuple of 1..256 entries.")
        sum_uusd = 0
        sum_uinr = 0
        for idx, row in enumerate(self.line_items):
            if not isinstance(row, tuple) or len(row) != 4:
                raise SupplyDecimalArithmeticError(f"line_items[{idx}] must be a 4-tuple (label, uUSD, uINR, inr_2dp).")
            lbl, uusd, uinr, inr_txt = row
            _require_trimmed_ascii(lbl, f"line_items[{idx}][0]", max_len=96)
            _require_non_bool_int(uusd, f"line_items[{idx}][1]")
            _require_non_bool_int(uinr, f"line_items[{idx}][2]")
            if not isinstance(inr_txt, str) or _FORMATTED_INR_RE.match(inr_txt) is None:
                raise SupplyDecimalArithmeticError(f"line_items[{idx}][3] must be 2-decimal INR string.")
            if inr_txt != _quantize_micro_inr_2dp(uinr):
                raise SupplyDecimalArithmeticError(
                    f"line_items[{idx}][3] ('{inr_txt}') must match exact ROUND_HALF_UP INR of uINR ({uinr})."
                )
            sum_uusd += uusd
            sum_uinr += uinr
        _require_non_bool_int(self.total_micro_usd, "total_micro_usd")
        _require_non_bool_int(self.total_micro_inr, "total_micro_inr")
        if self.total_micro_usd != sum_uusd or self.total_micro_inr != sum_uinr:
            raise SupplyDecimalArithmeticError("Totals must equal the exact integer sum of line_items.")
        if not isinstance(self.formatted_total_inr, str) or _FORMATTED_INR_RE.match(self.formatted_total_inr) is None:
            raise SupplyDecimalArithmeticError("formatted_total_inr must match exact 2-decimal INR string.")
        if self.formatted_total_inr != _quantize_micro_inr_2dp(self.total_micro_inr):
            raise SupplyDecimalArithmeticError("formatted_total_inr must match exact ROUND_HALF_UP total_micro_inr.")
        _require_non_bool_int(self.envelope_cap_micro_inr, "envelope_cap_micro_inr", minimum=1)
        _require_non_bool_int(self.cap_utilization_bps, "cap_utilization_bps", minimum=0, maximum=_PG_BIGINT_MAX)
        expected_util_bps = int(
            (
                (Decimal(self.total_micro_inr) * SUPPLY_FINOPS_BPS_SCALE_DEC)
                / Decimal(self.envelope_cap_micro_inr)
            ).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
        )
        if self.cap_utilization_bps != expected_util_bps:
            raise SupplyDecimalArithmeticError(
                f"cap_utilization_bps ({self.cap_utilization_bps}) must equal exact ROUND_HALF_UP utilization ({expected_util_bps})."
            )
        _require_bool(self.within_envelope_cap, "within_envelope_cap")
        if self.within_envelope_cap != (self.total_micro_inr <= self.envelope_cap_micro_inr):
            raise SupplyDecimalArithmeticError("within_envelope_cap must match (total_micro_inr <= envelope_cap_micro_inr).")
        if not isinstance(self.rounding_policy, SupplyFinOpsRoundingPolicy):
            raise SupplyFinOpsContractError("rounding_policy must be SupplyFinOpsRoundingPolicy.")
        _require_rfc3339_timestamp(self.computed_at_utc, "computed_at_utc")


@dataclass(frozen=True, slots=True)
class SupplyFinOpsCopilotSubCapReportDto:
    """Two-axis interactive Copilot TPM sub-cap vs Rupee burn and plane-attribution proof."""

    usd_to_inr_bps: int
    monthly_turns: int
    verify_calls: int
    slot_three_tpm_cap: int
    slot_five_tpm_cap: int
    copilot_tpm_share_bps: int
    total_micro_usd: int
    total_micro_inr: int
    formatted_total_inr: str
    spend_share_bps_of_supply_cap: int
    max_turns_within_rupee_subcap: int
    crossover_turn_index: int
    economic_plane: SupplyFinOpsPlaneKind
    lifecycle_cohort: SupplyFinOpsCohortKind
    attribution_valid: bool

    def __post_init__(self) -> None:
        _require_non_bool_int(self.usd_to_inr_bps, "usd_to_inr_bps", minimum=1, maximum=10_000_000)
        _require_non_bool_int(self.monthly_turns, "monthly_turns", minimum=1, maximum=100_000)
        _require_non_bool_int(self.verify_calls, "verify_calls", minimum=0, maximum=100_000)
        _require_non_bool_int(self.slot_three_tpm_cap, "slot_three_tpm_cap", minimum=1)
        _require_non_bool_int(self.slot_five_tpm_cap, "slot_five_tpm_cap", minimum=1)
        _require_non_bool_int(self.copilot_tpm_share_bps, "copilot_tpm_share_bps", minimum=1, maximum=10_000)
        _require_non_bool_int(self.total_micro_usd, "total_micro_usd")
        _require_non_bool_int(self.total_micro_inr, "total_micro_inr")
        if not isinstance(self.formatted_total_inr, str) or _FORMATTED_INR_RE.match(self.formatted_total_inr) is None:
            raise SupplyDecimalArithmeticError("formatted_total_inr must match 2-decimal INR format.")
        if self.formatted_total_inr != _quantize_micro_inr_2dp(self.total_micro_inr):
            raise SupplyDecimalArithmeticError("formatted_total_inr must match exact ROUND_HALF_UP total_micro_inr.")
        _require_non_bool_int(self.spend_share_bps_of_supply_cap, "spend_share_bps_of_supply_cap", minimum=0, maximum=_PG_BIGINT_MAX)
        _require_non_bool_int(self.max_turns_within_rupee_subcap, "max_turns_within_rupee_subcap", minimum=0)
        _require_non_bool_int(self.crossover_turn_index, "crossover_turn_index", minimum=1)
        if self.crossover_turn_index != self.max_turns_within_rupee_subcap + 1:
            raise SupplyDecimalArithmeticError("crossover_turn_index must equal max_turns_within_rupee_subcap + 1.")
        if not isinstance(self.economic_plane, SupplyFinOpsPlaneKind):
            raise SupplyFinOpsContractError("economic_plane must be SupplyFinOpsPlaneKind.")
        if not isinstance(self.lifecycle_cohort, SupplyFinOpsCohortKind):
            raise SupplyFinOpsContractError("lifecycle_cohort must be SupplyFinOpsCohortKind.")
        _require_bool(self.attribution_valid, "attribution_valid")
        expected_attr = (
            self.economic_plane is SupplyFinOpsPlaneKind.SUPPLY_SIDE
            and self.lifecycle_cohort is SupplyFinOpsCohortKind.SUPPLY_MONTHLY_DELTA
            and self.copilot_tpm_share_bps <= SUPPLY_COPILOT_MAX_TPM_SHARE_BPS
        )
        if self.attribution_valid != expected_attr:
            raise SupplyFinOpsContractError(
                "attribution_valid must strictly match SUPPLY_SIDE, SUPPLY_MONTHLY_DELTA, and <= 1500 bps TPM share."
            )


@dataclass(frozen=True, slots=True)
class SupplyFinOpsWallFourProjectionDto:
    """Combined monthly Supply + Demand + Fixed Infra reconciliation against Wall 4 <= Rs. 50,000/mo."""

    scenario_kind: SupplyDecimalScenarioKind
    usd_to_inr_bps: int
    fixed_infra_micro_inr: int
    supply_spend_micro_inr: int
    lane_three_reserve_micro_inr: int
    demand_spend_micro_inr: int
    shadow_canary_micro_inr: int
    combined_total_micro_inr: int
    formatted_combined_inr: str
    wall_four_ceiling_micro_inr: int
    wall_four_utilization_bps: int
    remaining_headroom_micro_inr: int
    within_wall_four: bool

    def __post_init__(self) -> None:
        if not isinstance(self.scenario_kind, SupplyDecimalScenarioKind):
            raise SupplyFinOpsContractError("scenario_kind must be SupplyDecimalScenarioKind.")
        _require_non_bool_int(self.usd_to_inr_bps, "usd_to_inr_bps", minimum=1, maximum=10_000_000)
        _require_non_bool_int(self.fixed_infra_micro_inr, "fixed_infra_micro_inr")
        _require_non_bool_int(self.supply_spend_micro_inr, "supply_spend_micro_inr")
        _require_non_bool_int(self.lane_three_reserve_micro_inr, "lane_three_reserve_micro_inr")
        _require_non_bool_int(self.demand_spend_micro_inr, "demand_spend_micro_inr")
        _require_non_bool_int(self.shadow_canary_micro_inr, "shadow_canary_micro_inr")
        _require_non_bool_int(self.combined_total_micro_inr, "combined_total_micro_inr")
        expected_sum = (
            self.fixed_infra_micro_inr
            + self.supply_spend_micro_inr
            + self.lane_three_reserve_micro_inr
            + self.demand_spend_micro_inr
            + self.shadow_canary_micro_inr
        )
        if self.combined_total_micro_inr != expected_sum:
            raise SupplyDecimalArithmeticError("combined_total_micro_inr must equal exact sum of components.")
        if not isinstance(self.formatted_combined_inr, str) or _FORMATTED_INR_RE.match(self.formatted_combined_inr) is None:
            raise SupplyDecimalArithmeticError("formatted_combined_inr must match 2-decimal INR format.")
        if self.formatted_combined_inr != _quantize_micro_inr_2dp(self.combined_total_micro_inr):
            raise SupplyDecimalArithmeticError("formatted_combined_inr must match exact ROUND_HALF_UP combined_total_micro_inr.")
        _require_non_bool_int(self.wall_four_ceiling_micro_inr, "wall_four_ceiling_micro_inr", minimum=1)
        _require_non_bool_int(self.wall_four_utilization_bps, "wall_four_utilization_bps", minimum=0, maximum=_PG_BIGINT_MAX)
        expected_w4_bps = int(
            (
                (Decimal(self.combined_total_micro_inr) * SUPPLY_FINOPS_BPS_SCALE_DEC)
                / Decimal(self.wall_four_ceiling_micro_inr)
            ).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
        )
        if self.wall_four_utilization_bps != expected_w4_bps:
            raise SupplyDecimalArithmeticError("wall_four_utilization_bps must equal exact ROUND_HALF_UP Wall-4 utilization.")
        if isinstance(self.remaining_headroom_micro_inr, bool) or not isinstance(self.remaining_headroom_micro_inr, int):
            raise SupplyDecimalArithmeticError("remaining_headroom_micro_inr must be a non-bool int.")
        if self.remaining_headroom_micro_inr != (self.wall_four_ceiling_micro_inr - self.combined_total_micro_inr):
            raise SupplyDecimalArithmeticError("remaining_headroom_micro_inr mismatch.")
        _require_bool(self.within_wall_four, "within_wall_four")
        if self.within_wall_four != (self.combined_total_micro_inr <= self.wall_four_ceiling_micro_inr):
            raise SupplyDecimalArithmeticError("within_wall_four boolean mismatch.")


@dataclass(frozen=True, slots=True)
class SupplyFinOpsGovernorAuditSpec:
    """Input configuration snapshot audited against Supply FinOps, SLOT_5 and cross-suite invariants."""

    monthly_ceiling_micro_inr: int
    daily_soft_cap_micro_inr: int
    per_batch_cap_micro_inr: int
    lane_three_reserve_micro_inr: int
    included_monthly_cohorts: tuple[SupplyFinOpsCohortKind, ...]
    slot_five_provider_vendor: str
    slot_five_model_lineage: str
    slot_five_rate_card_id: str
    rounding_policy: SupplyFinOpsRoundingPolicy
    copilot_economic_plane: SupplyFinOpsPlaneKind
    copilot_lifecycle_cohort: SupplyFinOpsCohortKind
    band_b_live_enum_count: int
    band_b_canonical_enum_count: int
    topup_valid_payload_micro_inr: int
    topup_negative_wall_four_witness_micro_inr: int
    audited_at_utc: str

    def __post_init__(self) -> None:
        _require_non_bool_int(self.monthly_ceiling_micro_inr, "monthly_ceiling_micro_inr", minimum=1)
        _require_non_bool_int(self.daily_soft_cap_micro_inr, "daily_soft_cap_micro_inr", minimum=1)
        _require_non_bool_int(self.per_batch_cap_micro_inr, "per_batch_cap_micro_inr", minimum=1)
        _require_non_bool_int(self.lane_three_reserve_micro_inr, "lane_three_reserve_micro_inr", minimum=0)
        if not isinstance(self.included_monthly_cohorts, tuple) or not self.included_monthly_cohorts:
            raise SupplyFinOpsContractError("included_monthly_cohorts must be a non-empty tuple.")
        for idx, cohort in enumerate(self.included_monthly_cohorts):
            if not isinstance(cohort, SupplyFinOpsCohortKind):
                raise SupplyFinOpsContractError(f"included_monthly_cohorts[{idx}] must be SupplyFinOpsCohortKind.")
        _require_trimmed_ascii(self.slot_five_provider_vendor, "slot_five_provider_vendor", max_len=64)
        _require_trimmed_ascii(self.slot_five_model_lineage, "slot_five_model_lineage", max_len=64)
        _require_trimmed_ascii(self.slot_five_rate_card_id, "slot_five_rate_card_id", max_len=96)
        if not isinstance(self.rounding_policy, SupplyFinOpsRoundingPolicy):
            raise SupplyFinOpsContractError("rounding_policy must be SupplyFinOpsRoundingPolicy.")
        if not isinstance(self.copilot_economic_plane, SupplyFinOpsPlaneKind):
            raise SupplyFinOpsContractError("copilot_economic_plane must be SupplyFinOpsPlaneKind.")
        if not isinstance(self.copilot_lifecycle_cohort, SupplyFinOpsCohortKind):
            raise SupplyFinOpsContractError("copilot_lifecycle_cohort must be SupplyFinOpsCohortKind.")
        _require_non_bool_int(self.band_b_live_enum_count, "band_b_live_enum_count", minimum=1, maximum=64)
        _require_non_bool_int(self.band_b_canonical_enum_count, "band_b_canonical_enum_count", minimum=1, maximum=64)
        _require_non_bool_int(self.topup_valid_payload_micro_inr, "topup_valid_payload_micro_inr", minimum=1)
        _require_non_bool_int(
            self.topup_negative_wall_four_witness_micro_inr,
            "topup_negative_wall_four_witness_micro_inr",
            minimum=1,
        )
        _require_rfc3339_timestamp(self.audited_at_utc, "audited_at_utc")


@dataclass(frozen=True, slots=True)
class SupplyFinOpsGovernorAuditReportDto:
    """Deterministic audit verdict closing Supply FinOps defaults, SLOT_5 parity, and cross-suite fences."""

    passed: bool
    violations: tuple[str, ...]
    monthly_ceiling_micro_inr: int
    slot_five_rate_card_id: str
    band_b_live_enum_count: int
    band_b_canonical_enum_count: int
    topup_within_wall_four: bool
    audited_at_utc: str

    def __post_init__(self) -> None:
        _require_bool(self.passed, "passed")
        _require_violation_tuple(self.violations, "violations")
        if self.passed != (len(self.violations) == 0):
            raise SupplyFinOpsContractError("passed must strictly equal (len(violations) == 0).")
        _require_non_bool_int(self.monthly_ceiling_micro_inr, "monthly_ceiling_micro_inr", minimum=1)
        _require_trimmed_ascii(self.slot_five_rate_card_id, "slot_five_rate_card_id", max_len=96)
        _require_non_bool_int(self.band_b_live_enum_count, "band_b_live_enum_count", minimum=1, maximum=64)
        _require_non_bool_int(self.band_b_canonical_enum_count, "band_b_canonical_enum_count", minimum=1, maximum=64)
        _require_bool(self.topup_within_wall_four, "topup_within_wall_four")
        if self.passed and (
            self.monthly_ceiling_micro_inr != SUPPLY_MONTHLY_DELTA_CAP_MICRO_INR
            or self.slot_five_rate_card_id != SUPPLY_SLOT_FIVE_CANONICAL_RATE_CARD_ID
            or self.band_b_live_enum_count != SUPPLY_BAND_B_LIVE_ENUM_FROZEN_COUNT
            or self.band_b_canonical_enum_count != SUPPLY_BAND_B_CANONICAL_UNION_COUNT
            or not self.topup_within_wall_four
        ):
            raise SupplyFinOpsContractError(
                "passed=True requires canonical Supply monthly cap, SLOT_5 gpt-4o card, 10/16 Band-B counts, and Wall-4 top-up."
            )
        _require_rfc3339_timestamp(self.audited_at_utc, "audited_at_utc")


@dataclass(frozen=True, slots=True)
class SupplyMetrologyTierBudgetSpec:
    """Observed wall-clock and single-pass AST reuse record for one local CPU metrology tier."""

    tier_kind: SupplyMetrologyTierKind
    hard_ceiling_ms: int
    observed_ms: int
    snapshot_parse_count: int
    per_test_redundant_rglob_count: int
    external_cli_isolated: bool

    def __post_init__(self) -> None:
        if not isinstance(self.tier_kind, SupplyMetrologyTierKind):
            raise SupplyMetrologyBudgetError("tier_kind must be SupplyMetrologyTierKind.")
        _require_non_bool_int(self.hard_ceiling_ms, "hard_ceiling_ms", minimum=1, maximum=600_000)
        _require_non_bool_int(self.observed_ms, "observed_ms", minimum=0, maximum=600_000)
        _require_non_bool_int(self.snapshot_parse_count, "snapshot_parse_count", minimum=0, maximum=100)
        _require_non_bool_int(self.per_test_redundant_rglob_count, "per_test_redundant_rglob_count", minimum=0, maximum=1_000)
        _require_bool(self.external_cli_isolated, "external_cli_isolated")


@dataclass(frozen=True, slots=True)
class SupplySensorCatalogEntrySpec:
    """One registered witness triple inside the consolidated 100-triple Supply Redo sensor catalog."""

    sub_id: str
    family: SupplySensorCatalogFamily
    owner_module_slug: str
    wave_epoch_label: str
    target_suite: str
    has_deliberate_break_witness: bool

    def __post_init__(self) -> None:
        _require_trimmed_ascii(self.sub_id, "sub_id", max_len=24)
        if _SENSOR_SUB_ID_RE.match(self.sub_id) is None:
            raise SupplySensorCatalogError(f"Invalid sensor sub_id '{self.sub_id}'.")
        if not isinstance(self.family, SupplySensorCatalogFamily):
            raise SupplySensorCatalogError("family must be SupplySensorCatalogFamily.")
        if not self.sub_id.startswith(self.family.value):
            raise SupplySensorCatalogError(f"sub_id '{self.sub_id}' does not belong to family '{self.family.value}'.")
        _require_trimmed_ascii(self.owner_module_slug, "owner_module_slug", max_len=96)
        _require_trimmed_ascii(self.wave_epoch_label, "wave_epoch_label", max_len=24)
        _require_trimmed_ascii(self.target_suite, "target_suite", max_len=128)
        _require_bool(self.has_deliberate_break_witness, "has_deliberate_break_witness")


@dataclass(frozen=True, slots=True)
class SupplySensorCatalogSummaryDto:
    """Aggregated uniqueness and break-witness summary across all 12 INV-SR sensor families."""

    prior_count: int
    current_turn_count: int
    total_unique_count: int
    family_counts: tuple[tuple[str, int], ...]
    duplicate_ids: tuple[str, ...]
    missing_witness_ids: tuple[str, ...]
    unminted_seed_ids: tuple[str, ...]
    catalog_valid: bool

    def __post_init__(self) -> None:
        _require_non_bool_int(self.prior_count, "prior_count", minimum=0, maximum=500)
        _require_non_bool_int(self.current_turn_count, "current_turn_count", minimum=0, maximum=500)
        _require_non_bool_int(self.total_unique_count, "total_unique_count", minimum=0, maximum=500)
        if not isinstance(self.family_counts, tuple) or len(self.family_counts) != 12:
            raise SupplySensorCatalogError("family_counts must contain exact 12 INV-SR family entries.")
        for idx, pair in enumerate(self.family_counts):
            if not isinstance(pair, tuple) or len(pair) != 2:
                raise SupplySensorCatalogError(f"family_counts[{idx}] must be (family_str, count).")
            _require_trimmed_ascii(pair[0], f"family_counts[{idx}][0]", max_len=16)
            _require_non_bool_int(pair[1], f"family_counts[{idx}][1]", minimum=0, maximum=100)
        _require_string_tuple(self.duplicate_ids, "duplicate_ids", unique=True)
        _require_string_tuple(self.missing_witness_ids, "missing_witness_ids", unique=True)
        _require_string_tuple(self.unminted_seed_ids, "unminted_seed_ids", unique=True)
        _require_bool(self.catalog_valid, "catalog_valid")


@dataclass(frozen=True, slots=True)
class SupplyMetrologySinglePassReportDto:
    """Consolidated four-tier local CPU metrology, 100-sensor catalog, barrel, and RO preservation report."""

    tiers: tuple[SupplyMetrologyTierBudgetSpec, ...]
    total_snapshot_builds: int
    total_redundant_ast_loops: int
    readonly_paths_checked_count: int
    readonly_mutated_paths: tuple[str, ...]
    sensor_catalog_total_count: int
    sensor_catalog_duplicate_ids: tuple[str, ...]
    barrel_module_count: int
    aligned_fitness_suite_count: int
    verdict: SupplyMetrologyAuditVerdict
    violations: tuple[str, ...]
    evaluated_at_utc: str

    def __post_init__(self) -> None:
        if not isinstance(self.tiers, tuple) or len(self.tiers) != 4:
            raise SupplyMetrologyBudgetError("tiers must contain exact 4 SupplyMetrologyTierBudgetSpec entries.")
        for idx, tier in enumerate(self.tiers):
            if not isinstance(tier, SupplyMetrologyTierBudgetSpec):
                raise SupplyMetrologyBudgetError(f"tiers[{idx}] must be SupplyMetrologyTierBudgetSpec.")
        _require_non_bool_int(self.total_snapshot_builds, "total_snapshot_builds", minimum=0, maximum=400)
        _require_non_bool_int(self.total_redundant_ast_loops, "total_redundant_ast_loops", minimum=0, maximum=4_000)
        if self.total_snapshot_builds != sum(t.snapshot_parse_count for t in self.tiers):
            raise SupplyMetrologyBudgetError("total_snapshot_builds must equal sum of tier snapshot_parse_count values.")
        if self.total_redundant_ast_loops != sum(t.per_test_redundant_rglob_count for t in self.tiers):
            raise SupplyMetrologyBudgetError("total_redundant_ast_loops must equal sum of tier per_test_redundant_rglob_count values.")
        _require_non_bool_int(self.readonly_paths_checked_count, "readonly_paths_checked_count", minimum=1, maximum=500)
        _require_safe_repo_paths(self.readonly_mutated_paths, "readonly_mutated_paths", unique=True)
        _require_non_bool_int(self.sensor_catalog_total_count, "sensor_catalog_total_count", minimum=0, maximum=500)
        _require_string_tuple(self.sensor_catalog_duplicate_ids, "sensor_catalog_duplicate_ids", unique=True)
        for idx, dup_sid in enumerate(self.sensor_catalog_duplicate_ids):
            if _SENSOR_SUB_ID_RE.match(dup_sid) is None:
                raise SupplySensorCatalogError(f"sensor_catalog_duplicate_ids[{idx}] '{dup_sid}' is not a valid INV-SR sub-ID.")
        _require_non_bool_int(self.barrel_module_count, "barrel_module_count", minimum=0, maximum=200)
        _require_non_bool_int(self.aligned_fitness_suite_count, "aligned_fitness_suite_count", minimum=0, maximum=200)
        if not isinstance(self.verdict, SupplyMetrologyAuditVerdict):
            raise SupplyMetrologyBudgetError("verdict must be SupplyMetrologyAuditVerdict.")
        _require_violation_tuple(self.violations, "violations")
        if (self.verdict is SupplyMetrologyAuditVerdict.PASS) != (len(self.violations) == 0):
            raise SupplyMetrologyBudgetError("verdict == PASS must strictly equal (len(violations) == 0).")
        if self.verdict is SupplyMetrologyAuditVerdict.PASS:
            if frozenset(t.tier_kind for t in self.tiers) != frozenset(SupplyMetrologyTierKind):
                raise SupplyMetrologyBudgetError("verdict == PASS requires all 4 distinct SupplyMetrologyTierKind entries.")
            expected_ceilings = {
                SupplyMetrologyTierKind.FAST_ALGEBRAIC_CORE: SUPPLY_METROLOGY_TIER_ONE_CEILING_MS,
                SupplyMetrologyTierKind.HB_AST_STRUCTURAL_CORE: SUPPLY_METROLOGY_TIER_TWO_CEILING_MS,
                SupplyMetrologyTierKind.FULL_PURE_CPU_SINGLE_PASS: SUPPLY_METROLOGY_TIER_THREE_CEILING_MS,
                SupplyMetrologyTierKind.EXTENDED_LOCAL_TOOLING: SUPPLY_METROLOGY_TIER_FOUR_CEILING_MS,
            }
            for tier in self.tiers:
                if (
                    tier.hard_ceiling_ms != expected_ceilings[tier.tier_kind]
                    or tier.observed_ms >= tier.hard_ceiling_ms
                    or tier.per_test_redundant_rglob_count != 0
                ):
                    raise SupplyMetrologyBudgetError(
                        "verdict == PASS requires canonical tier ceilings, observed_ms < ceiling, and 0 redundant rglob loops."
                    )
                if tier.tier_kind in (
                    SupplyMetrologyTierKind.HB_AST_STRUCTURAL_CORE,
                    SupplyMetrologyTierKind.FULL_PURE_CPU_SINGLE_PASS,
                ) and tier.snapshot_parse_count != 1:
                    raise SupplyMetrologyBudgetError(
                        "verdict == PASS requires snapshot_parse_count == 1 on Tier 2 and Tier 3."
                    )
                if (
                    tier.tier_kind is SupplyMetrologyTierKind.FULL_PURE_CPU_SINGLE_PASS
                    and not tier.external_cli_isolated
                ):
                    raise SupplyMetrologyBudgetError("verdict == PASS requires external_cli_isolated == True on Tier 3.")
            if (
                self.total_redundant_ast_loops != 0
                or self.readonly_paths_checked_count != len(CANONICAL_SUPPLY_ALL_READONLY_PATHS_31)
                or len(self.readonly_mutated_paths) != 0
                or self.sensor_catalog_total_count != SUPPLY_SENSOR_CATALOG_TOTAL_COUNT
                or len(self.sensor_catalog_duplicate_ids) != 0
                or self.barrel_module_count != SUPPLY_SHARED_KERNEL_BARREL_MODULE_COUNT
                or self.aligned_fitness_suite_count != SUPPLY_ALIGNED_FITNESS_SUITE_COUNT
            ):
                raise SupplyMetrologyBudgetError(
                    "verdict == PASS requires 0 redundant loops, 31 RO paths with 0 mutations, 100 unique sensors, 29 barrel modules, and 10 aligned suites."
                )
        _require_rfc3339_timestamp(self.evaluated_at_utc, "evaluated_at_utc")


# ---------------------------------------------------------------------------
# Canonical Frozen Rate Cards, Workloads, 100-Sensor Registry & 31 RO Paths
# ---------------------------------------------------------------------------

CANONICAL_SUPPLY_RATE_CARDS: Final[tuple[SupplyDecimalRateCardSpec, ...]] = (
    SupplyDecimalRateCardSpec(
        rate_card_id="azure-di:prebuilt-layout:2024-11-30:v1",
        provider_vendor="AZURE_DI",
        model_or_sku="prebuilt-layout-s0",
        price_per_1k_pages_micro_usd=10_000_000,
        price_per_1m_in_uncached_micro_usd=0,
        price_per_1m_in_cached_micro_usd=0,
        price_per_1m_out_micro_usd=0,
    ),
    SupplyDecimalRateCardSpec(
        rate_card_id="azure-openai:gpt-4.1-mini:2025-04-14:v1",
        provider_vendor="AZURE_OPENAI",
        model_or_sku="gpt-4.1-mini",
        price_per_1k_pages_micro_usd=0,
        price_per_1m_in_uncached_micro_usd=400_000,
        price_per_1m_in_cached_micro_usd=100_000,
        price_per_1m_out_micro_usd=1_600_000,
    ),
    SupplyDecimalRateCardSpec(
        rate_card_id="azure-openai:gpt-4.1:2025-04-14:v1",
        provider_vendor="AZURE_OPENAI",
        model_or_sku="gpt-4.1",
        price_per_1k_pages_micro_usd=0,
        price_per_1m_in_uncached_micro_usd=2_000_000,
        price_per_1m_in_cached_micro_usd=500_000,
        price_per_1m_out_micro_usd=8_000_000,
    ),
    SupplyDecimalRateCardSpec(
        rate_card_id="azure-openai:o4-mini:2025-04-16:v1",
        provider_vendor="AZURE_OPENAI",
        model_or_sku="o4-mini",
        price_per_1k_pages_micro_usd=0,
        price_per_1m_in_uncached_micro_usd=1_100_000,
        price_per_1m_in_cached_micro_usd=275_000,
        price_per_1m_out_micro_usd=4_400_000,
    ),
    SupplyDecimalRateCardSpec(
        rate_card_id="azure-openai:gpt-4o:2024-11-20:v1",
        provider_vendor="AZURE_OPENAI",
        model_or_sku="gpt-4o-2024-11-20",
        price_per_1k_pages_micro_usd=0,
        price_per_1m_in_uncached_micro_usd=2_500_000,
        price_per_1m_in_cached_micro_usd=1_250_000,
        price_per_1m_out_micro_usd=10_000_000,
    ),
    SupplyDecimalRateCardSpec(
        rate_card_id="azure-foundry:cross-vendor-critic:v1",
        provider_vendor="AZURE_FOUNDRY_CROSS_VENDOR",
        model_or_sku="foundry-multimodal-critic",
        price_per_1k_pages_micro_usd=0,
        price_per_1m_in_uncached_micro_usd=3_000_000,
        price_per_1m_in_cached_micro_usd=750_000,
        price_per_1m_out_micro_usd=12_000_000,
    ),
    SupplyDecimalRateCardSpec(
        rate_card_id="azure-openai:text-embedding-3-large:v1",
        provider_vendor="AZURE_OPENAI",
        model_or_sku="text-embedding-3-large",
        price_per_1k_pages_micro_usd=0,
        price_per_1m_in_uncached_micro_usd=130_000,
        price_per_1m_in_cached_micro_usd=0,
        price_per_1m_out_micro_usd=0,
    ),
    SupplyDecimalRateCardSpec(
        rate_card_id="azure-openai:o3-mini:2025-01-31:v1",
        provider_vendor="AZURE_OPENAI",
        model_or_sku="o3-mini",
        price_per_1k_pages_micro_usd=0,
        price_per_1m_in_uncached_micro_usd=1_100_000,
        price_per_1m_in_cached_micro_usd=550_000,
        price_per_1m_out_micro_usd=4_400_000,
    ),
    SupplyDecimalRateCardSpec(
        rate_card_id="local-offline:zero-cost:v1",
        provider_vendor="LOCAL_OFFLINE",
        model_or_sku="deterministic-cpu-zero-cost",
        price_per_1k_pages_micro_usd=0,
        price_per_1m_in_uncached_micro_usd=0,
        price_per_1m_in_cached_micro_usd=0,
        price_per_1m_out_micro_usd=0,
    ),
)

CANONICAL_COLD_START_EXPLICIT_LINES: Final[tuple[SupplyDecimalUsageLineSpec, ...]] = (
    SupplyDecimalUsageLineSpec("OCR_RASTER_85PG", "azure-di:prebuilt-layout:2024-11-30:v1", 1, ocr_pages_per_call=85),
    SupplyDecimalUsageLineSpec(
        "CORPUS_TRIAGE_105",
        "azure-openai:gpt-4.1-mini:2025-04-14:v1",
        105,
        in_uncached_per_call=3_500,
        out_tokens_per_call=700,
    ),
    SupplyDecimalUsageLineSpec(
        "GUILD_VISION_42",
        "azure-openai:gpt-4.1:2025-04-14:v1",
        42,
        in_uncached_per_call=4_000,
        in_cached_per_call=1_000,
        out_tokens_per_call=1_200,
    ),
    SupplyDecimalUsageLineSpec(
        "GUILD_GRAMMAR_94",
        "azure-openai:gpt-4.1:2025-04-14:v1",
        94,
        in_uncached_per_call=3_500,
        in_cached_per_call=2_500,
        out_tokens_per_call=1_100,
    ),
    SupplyDecimalUsageLineSpec(
        "GUILD_COMPILER_STD_70",
        "azure-openai:gpt-4.1:2025-04-14:v1",
        70,
        in_uncached_per_call=2_000,
        in_cached_per_call=2_500,
        out_tokens_per_call=700,
    ),
    SupplyDecimalUsageLineSpec(
        "GUILD_COMPILER_REASONING_24",
        "azure-openai:o4-mini:2025-04-16:v1",
        24,
        in_uncached_per_call=3_000,
        out_tokens_per_call=2_000,
    ),
    SupplyDecimalUsageLineSpec(
        "GUILD_CRITIC_GPT4O_94",
        "azure-openai:gpt-4o:2024-11-20:v1",
        94,
        in_uncached_per_call=2_000,
        in_cached_per_call=1_500,
        out_tokens_per_call=450,
    ),
    SupplyDecimalUsageLineSpec(
        "EMBEDDINGS_1536D_1120K",
        "azure-openai:text-embedding-3-large:v1",
        1,
        in_uncached_per_call=1_120_000,
    ),
)

CANONICAL_STEADY_STATE_MONTHLY_LINES: Final[tuple[SupplyDecimalUsageLineSpec, ...]] = (
    SupplyDecimalUsageLineSpec("REV_OCR_8PG", "azure-di:prebuilt-layout:2024-11-30:v1", 1, ocr_pages_per_call=8),
    SupplyDecimalUsageLineSpec(
        "REV_TRIAGE_10",
        "azure-openai:gpt-4.1-mini:2025-04-14:v1",
        10,
        in_uncached_per_call=3_500,
        out_tokens_per_call=700,
    ),
    SupplyDecimalUsageLineSpec(
        "REV_VISION_4",
        "azure-openai:gpt-4.1:2025-04-14:v1",
        4,
        in_uncached_per_call=4_000,
        in_cached_per_call=1_000,
        out_tokens_per_call=1_200,
    ),
    SupplyDecimalUsageLineSpec(
        "REV_GRAMMAR_10",
        "azure-openai:gpt-4.1:2025-04-14:v1",
        10,
        in_uncached_per_call=3_500,
        in_cached_per_call=2_500,
        out_tokens_per_call=1_100,
    ),
    SupplyDecimalUsageLineSpec(
        "REV_COMPILER_STD_7",
        "azure-openai:gpt-4.1:2025-04-14:v1",
        7,
        in_uncached_per_call=2_000,
        in_cached_per_call=2_500,
        out_tokens_per_call=700,
    ),
    SupplyDecimalUsageLineSpec(
        "REV_COMPILER_REASONING_3",
        "azure-openai:o4-mini:2025-04-16:v1",
        3,
        in_uncached_per_call=3_000,
        out_tokens_per_call=2_000,
    ),
    SupplyDecimalUsageLineSpec(
        "REV_CRITIC_GPT4O_10",
        "azure-openai:gpt-4o:2024-11-20:v1",
        10,
        in_uncached_per_call=2_000,
        in_cached_per_call=1_500,
        out_tokens_per_call=450,
    ),
    SupplyDecimalUsageLineSpec(
        "REV_EMBEDDINGS_120K",
        "azure-openai:text-embedding-3-large:v1",
        1,
        in_uncached_per_call=120_000,
    ),
    SupplyDecimalUsageLineSpec(
        "RETRIAGE_ZERO_OCR_20",
        "azure-openai:gpt-4.1-mini:2025-04-14:v1",
        20,
        in_uncached_per_call=3_500,
        out_tokens_per_call=700,
    ),
    SupplyDecimalUsageLineSpec(
        "RERUN_VISION_7",
        "azure-openai:gpt-4.1:2025-04-14:v1",
        7,
        in_uncached_per_call=4_000,
        in_cached_per_call=1_000,
        out_tokens_per_call=1_200,
    ),
    SupplyDecimalUsageLineSpec(
        "RERUN_GRAMMAR_15",
        "azure-openai:gpt-4.1:2025-04-14:v1",
        15,
        in_uncached_per_call=3_500,
        in_cached_per_call=2_500,
        out_tokens_per_call=1_100,
    ),
    SupplyDecimalUsageLineSpec(
        "RERUN_COMPILER_STD_11",
        "azure-openai:gpt-4.1:2025-04-14:v1",
        11,
        in_uncached_per_call=2_000,
        in_cached_per_call=2_500,
        out_tokens_per_call=700,
    ),
    SupplyDecimalUsageLineSpec(
        "RERUN_COMPILER_REASONING_4",
        "azure-openai:o4-mini:2025-04-16:v1",
        4,
        in_uncached_per_call=3_000,
        out_tokens_per_call=2_000,
    ),
    SupplyDecimalUsageLineSpec(
        "RERUN_CRITIC_GPT4O_15",
        "azure-openai:gpt-4o:2024-11-20:v1",
        15,
        in_uncached_per_call=2_000,
        in_cached_per_call=1_500,
        out_tokens_per_call=450,
    ),
    SupplyDecimalUsageLineSpec(
        "COPILOT_PRIMARY_GPT41_120",
        "azure-openai:gpt-4.1:2025-04-14:v1",
        120,
        in_uncached_per_call=1_200,
        in_cached_per_call=2_800,
        out_tokens_per_call=600,
    ),
    SupplyDecimalUsageLineSpec(
        "COPILOT_VERIFY_GPT4O_30",
        "azure-openai:gpt-4o:2024-11-20:v1",
        30,
        in_uncached_per_call=1_000,
        in_cached_per_call=1_400,
        out_tokens_per_call=250,
    ),
)

CANONICAL_SUPPLY_READONLY_CORE_PATHS_8: Final[tuple[str, ...]] = (
    "src/adapters/driven/blob_vault/azure_blob_vault_adapter.py",
    "src/adapters/driven/db/__init__.py",
    "src/adapters/driven/db/migrate.py",
    "src/core/shared_kernel/adapter_parity_contracts.py",
    "tests/fakes/demand_control_room_fake.py",
    "tests/fitness/architecture_sensor_engine.py",
    "tests/fitness/test_ca05_seccomp_pdfium_ocr_and_bbox_gates.py",
    "web/index.html",
)

CANONICAL_SUPPLY_READONLY_DEMAND_SPA_PATHS_23: Final[tuple[str, ...]] = (
    "web/src/api/demandGovernanceApi.ts",
    "web/src/api/demandRfqApi.ts",
    "web/src/screens/demand/DemandControlRoomSection.tsx",
    "web/src/screens/demand/DemandProgressPoller.tsx",
    "web/src/screens/demand/DemandUatCrucibleSection.tsx",
    "web/src/screens/demand/EnquiryInboxWorkspace.tsx",
    "web/src/screens/demand/ProposalReleaseGateWorkspace.tsx",
    "web/src/screens/demand/QuotationCopilotWorkspace.tsx",
    "web/src/screens/demand/demandFolderPreflight.ts",
    "web/src/screens/demand/panels/ActionQueueAndBlindSpotPanel.tsx",
    "web/src/screens/demand/panels/DemandAutonomyKillSwitchPanel.tsx",
    "web/src/screens/demand/panels/DemandFinOpsBurnPanel.tsx",
    "web/src/screens/demand/panels/DemandQosAndModelSlotsPanel.tsx",
    "web/src/screens/demand/panels/DemandRecallRadarPanel.tsx",
    "web/src/screens/demand/panels/PavaCalibrationPanel.tsx",
    "web/src/screens/demand/panels/ReasoningGraphExplorerPanel.tsx",
    "web/src/screens/demand/panels/RfiAndExportReleasePanel.tsx",
    "web/src/screens/demand/panels/SafetyExceptionAdjudicationDrawer.tsx",
    "web/src/screens/demand/panels/SpecGroupConfigAndOverrideDrawer.tsx",
    "web/src/screens/demand/panels/TurnNarrativeAndSteeringPanel.tsx",
    "web/src/screens/demand/panels/UatScorecardPanel.tsx",
    "web/src/types/demandGlassbox.ts",
    "web/src/types/generatedDemandApi.ts",
)

CANONICAL_SUPPLY_ALL_READONLY_PATHS_31: Final[tuple[str, ...]] = (
    CANONICAL_SUPPLY_READONLY_CORE_PATHS_8 + CANONICAL_SUPPLY_READONLY_DEMAND_SPA_PATHS_23
)

CANONICAL_SUPPLY_BARREL_MODULES_29: Final[tuple[str, ...]] = (
    "supply_genome_contracts",
    "supply_vertical_pack_contracts",
    "supply_variability_contracts",
    "supply_cover_noise_contracts",
    "supply_lexicon_contracts",
    "supply_triage_contracts",
    "supply_guild_contracts",
    "supply_join_contracts",
    "supply_linker_diagnostic_contracts",
    "supply_assembly_kernel_contracts",
    "supply_advisory_contracts",
    "supply_overlay_and_studio_contracts",
    "supply_sql_closure_contracts",
    "supply_migration_commutativity_contracts",
    "supply_connector_and_repo_hygiene_contracts",
    "supply_distillation_contracts",
    "supply_port_detox_contracts",
    "supply_swappable_port_and_naming_contracts",
    "supply_behavioral_double_contracts",
    "supply_seam_plan_critique_contracts",
    "supply_wire_openapi_contracts",
    "supply_auth_stepup_wire_contracts",
    "supply_spa_purity_and_occ_contracts",
    "supply_glassbox_ux_contracts",
    "supply_ops_control_and_pava_contracts",
    "supply_cloud_runtime_and_ci_contracts",
    "supply_track_c1_intake_and_safety_contracts",
    "supply_finops_and_metrology_contracts",
    "supply_crucible_and_epoch_seal_contracts",
)

CANONICAL_SUPPLY_SENSOR_IDS_PRIOR_89: Final[tuple[str, ...]] = (
    "INV-SR-01A", "INV-SR-01B", "INV-SR-01C", "INV-SR-01D", "INV-SR-01E", "INV-SR-01F",
    "INV-SR-01G", "INV-SR-01H", "INV-SR-01I", "INV-SR-01J", "INV-SR-01K", "INV-SR-01L",
    "INV-SR-02A", "INV-SR-02B", "INV-SR-02C", "INV-SR-02D", "INV-SR-02E", "INV-SR-02F",
    "INV-SR-02G", "INV-SR-02H", "INV-SR-02I", "INV-SR-02J", "INV-SR-02K", "INV-SR-02L",
    "INV-SR-02M",
    "INV-SR-03A", "INV-SR-03B", "INV-SR-03C", "INV-SR-03D", "INV-SR-03E", "INV-SR-03F",
    "INV-SR-03G",
    "INV-SR-04A", "INV-SR-04B", "INV-SR-04C", "INV-SR-04D", "INV-SR-04E", "INV-SR-04F",
    "INV-SR-04G", "INV-SR-04H", "INV-SR-04I", "INV-SR-04J", "INV-SR-04K", "INV-SR-04L",
    "INV-SR-05B", "INV-SR-05C", "INV-SR-05D", "INV-SR-05E", "INV-SR-05F", "INV-SR-05G",
    "INV-SR-05H", "INV-SR-05I",
    "INV-SR-06A", "INV-SR-06B", "INV-SR-06C", "INV-SR-06D", "INV-SR-06E",
    "INV-SR-07A", "INV-SR-07B", "INV-SR-07C", "INV-SR-07D", "INV-SR-07E", "INV-SR-07F",
    "INV-SR-08A", "INV-SR-08B", "INV-SR-08C", "INV-SR-08D", "INV-SR-08E", "INV-SR-08F",
    "INV-SR-08G", "INV-SR-08H", "INV-SR-08I", "INV-SR-08J", "INV-SR-08K", "INV-SR-08L",
    "INV-SR-09A", "INV-SR-09B", "INV-SR-09C", "INV-SR-09D", "INV-SR-09E", "INV-SR-09F",
    "INV-SR-10B", "INV-SR-10C",
    "INV-SR-11A", "INV-SR-11B", "INV-SR-11C", "INV-SR-11D",
    "INV-SR-12A", "INV-SR-12B",
)

CANONICAL_SUPPLY_SENSOR_IDS_WAVE_SIX_11: Final[tuple[str, ...]] = (
    "INV-SR-10D",
    "INV-SR-10E",
    "INV-SR-10F",
    "INV-SR-10G",
    "INV-SR-10H",
    "INV-SR-11E",
    "INV-SR-11F",
    "INV-SR-12C",
    "INV-SR-12D",
    "INV-SR-12E",
    "INV-SR-12F",
)

CANONICAL_SUPPLY_SENSOR_IDS_100: Final[tuple[str, ...]] = tuple(
    sorted(CANONICAL_SUPPLY_SENSOR_IDS_PRIOR_89 + CANONICAL_SUPPLY_SENSOR_IDS_WAVE_SIX_11)
)

CANONICAL_SUPPLY_UNMINTED_SEED_IDS: Final[tuple[str, ...]] = (
    "INV-SR-05A",
    "INV-SR-10A",
)


# ---------------------------------------------------------------------------
# Pure Deterministic Ring-0 Evaluators (8)
# ---------------------------------------------------------------------------


def compute_supply_call_cost_micros(
    rate: SupplyDecimalRateCardSpec,
    *,
    usd_to_inr_bps: int,
    ocr_pages: int = 0,
    in_uncached_tokens: int = 0,
    in_cached_tokens: int = 0,
    out_tokens: int = 0,
) -> tuple[int, int]:
    """Computes exact two-stage Cowlishaw Decimal ``(micro_usd, micro_inr)`` using ``ROUND_HALF_UP``."""
    if not isinstance(rate, SupplyDecimalRateCardSpec):
        raise SupplyDecimalArithmeticError("rate must be SupplyDecimalRateCardSpec.")
    _require_non_bool_int(usd_to_inr_bps, "usd_to_inr_bps", minimum=1, maximum=10_000_000)
    _require_non_bool_int(ocr_pages, "ocr_pages")
    _require_non_bool_int(in_uncached_tokens, "in_uncached_tokens")
    _require_non_bool_int(in_cached_tokens, "in_cached_tokens")
    _require_non_bool_int(out_tokens, "out_tokens")

    exact_micro_usd = _require_finite_decimal(
        (Decimal(ocr_pages) * Decimal(rate.price_per_1k_pages_micro_usd)) / SUPPLY_FINOPS_ONE_THOUSAND_DEC
        + (Decimal(in_uncached_tokens) * Decimal(rate.price_per_1m_in_uncached_micro_usd)) / SUPPLY_FINOPS_ONE_MILLION_DEC
        + (Decimal(in_cached_tokens) * Decimal(rate.price_per_1m_in_cached_micro_usd)) / SUPPLY_FINOPS_ONE_MILLION_DEC
        + (Decimal(out_tokens) * Decimal(rate.price_per_1m_out_micro_usd)) / SUPPLY_FINOPS_ONE_MILLION_DEC,
        "exact_micro_usd",
    )
    rounded_micro_usd = int(exact_micro_usd.quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    fx_multiplier = Decimal(usd_to_inr_bps) / SUPPLY_FINOPS_BPS_SCALE_DEC
    rounded_micro_inr = int(
        (Decimal(rounded_micro_usd) * fx_multiplier).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    )
    return rounded_micro_usd, rounded_micro_inr


def format_supply_micro_inr(micro_inr: int, *, places: int = 2) -> str:
    """Formats non-negative integer micro-INR as a fixed-decimal rupee string using ``ROUND_HALF_UP``."""
    _require_non_bool_int(micro_inr, "micro_inr")
    _require_non_bool_int(places, "places", minimum=0, maximum=6)
    quantum = Decimal("1") if places == 0 else Decimal("1").scaleb(-places)
    rupees = (Decimal(micro_inr) / SUPPLY_FINOPS_ONE_MILLION_DEC).quantize(quantum, rounding=ROUND_HALF_UP)
    return f"{rupees:f}"


def evaluate_supply_decimal_workload_cost(
    profile_name: str,
    lines: tuple[SupplyDecimalUsageLineSpec, ...],
    *,
    usd_to_inr_bps: int,
    envelope_cap_micro_inr: int,
    rate_cards: tuple[SupplyDecimalRateCardSpec, ...] = CANONICAL_SUPPLY_RATE_CARDS,
    volume_multiplier: int = 1,
    computed_at_utc: str = "2026-12-04T00:00:00Z",
) -> SupplyDecimalCostBreakdownDto:
    """Evaluates a multi-line Supply AI/OCR workload using exact Cowlishaw Decimal ``ROUND_HALF_UP``."""
    _require_trimmed_ascii(profile_name, "profile_name", max_len=96)
    _require_non_bool_int(usd_to_inr_bps, "usd_to_inr_bps", minimum=1, maximum=10_000_000)
    _require_non_bool_int(envelope_cap_micro_inr, "envelope_cap_micro_inr", minimum=1)
    _require_non_bool_int(volume_multiplier, "volume_multiplier", minimum=1, maximum=100)
    if not isinstance(lines, tuple) or not lines:
        raise SupplyDecimalArithmeticError("lines must be a non-empty tuple of SupplyDecimalUsageLineSpec.")
    if not isinstance(rate_cards, tuple) or not rate_cards:
        raise SupplyDecimalArithmeticError("rate_cards must be a non-empty tuple of SupplyDecimalRateCardSpec.")

    card_index: dict[str, SupplyDecimalRateCardSpec] = {}
    for card in rate_cards:
        if not isinstance(card, SupplyDecimalRateCardSpec):
            raise SupplyDecimalArithmeticError("rate_cards must contain only SupplyDecimalRateCardSpec.")
        card_index[card.rate_card_id] = card

    rows: list[tuple[str, int, int, str]] = []
    total_uusd = 0
    total_uinr = 0
    for line in lines:
        if not isinstance(line, SupplyDecimalUsageLineSpec):
            raise SupplyDecimalArithmeticError("lines must contain only SupplyDecimalUsageLineSpec.")
        if line.rate_card_id not in card_index:
            raise SupplyDecimalArithmeticError(f"Unknown rate_card_id '{line.rate_card_id}'.")
        per_call_uusd, per_call_uinr = compute_supply_call_cost_micros(
            card_index[line.rate_card_id],
            usd_to_inr_bps=usd_to_inr_bps,
            ocr_pages=line.ocr_pages_per_call,
            in_uncached_tokens=line.in_uncached_per_call,
            in_cached_tokens=line.in_cached_per_call,
            out_tokens=line.out_tokens_per_call,
        )
        effective_calls = line.call_count * volume_multiplier
        line_uusd = per_call_uusd * effective_calls
        line_uinr = per_call_uinr * effective_calls
        rows.append((line.line_label, line_uusd, line_uinr, format_supply_micro_inr(line_uinr, places=2)))
        total_uusd += line_uusd
        total_uinr += line_uinr

    util_bps = int(
        ((Decimal(total_uinr) * SUPPLY_FINOPS_BPS_SCALE_DEC) / Decimal(envelope_cap_micro_inr)).quantize(
            Decimal("1"), rounding=ROUND_HALF_UP
        )
    )
    return SupplyDecimalCostBreakdownDto(
        profile_name=profile_name,
        usd_to_inr_bps=usd_to_inr_bps,
        line_items=tuple(rows),
        total_micro_usd=total_uusd,
        total_micro_inr=total_uinr,
        formatted_total_inr=format_supply_micro_inr(total_uinr, places=2),
        envelope_cap_micro_inr=envelope_cap_micro_inr,
        cap_utilization_bps=util_bps,
        within_envelope_cap=(total_uinr <= envelope_cap_micro_inr),
        rounding_policy=SupplyFinOpsRoundingPolicy.ROUND_HALF_UP_CANONICAL,
        computed_at_utc=computed_at_utc,
    )


def evaluate_supply_copilot_subcap_anatomy(
    *,
    usd_to_inr_bps: int,
    monthly_turns: int = 120,
    verify_ratio_numerator: int = 1,
    verify_ratio_denominator: int = 4,
    copilot_tpm_share_bps: int = SUPPLY_COPILOT_MAX_TPM_SHARE_BPS,
    economic_plane: SupplyFinOpsPlaneKind = SupplyFinOpsPlaneKind.SUPPLY_SIDE,
    lifecycle_cohort: SupplyFinOpsCohortKind = SupplyFinOpsCohortKind.SUPPLY_MONTHLY_DELTA,
    rate_cards: tuple[SupplyDecimalRateCardSpec, ...] = CANONICAL_SUPPLY_RATE_CARDS,
) -> SupplyFinOpsCopilotSubCapReportDto:
    """Proves two-axis interactive Copilot TPM sub-cap vs Rupee burn and mandatory SUPPLY_SIDE attribution.

    ``crossover_turn_index`` reports the exact expected continuous blended crossover (e.g. turn 253 @ 86.50 /
    turn 238 @ 92.00 for a 4:1 SLOT_3/SLOT_5 mix; exact at every 4k turn count, while discrete floored
    ``verify_calls = (monthly_turns * num) // den`` crosses at turn 254 / 239 and ceiling crosses at 253 / 238).
    """
    _require_non_bool_int(usd_to_inr_bps, "usd_to_inr_bps", minimum=1, maximum=10_000_000)
    _require_non_bool_int(monthly_turns, "monthly_turns", minimum=1, maximum=100_000)
    _require_non_bool_int(verify_ratio_numerator, "verify_ratio_numerator", minimum=0, maximum=100)
    _require_non_bool_int(verify_ratio_denominator, "verify_ratio_denominator", minimum=1, maximum=100)
    _require_non_bool_int(copilot_tpm_share_bps, "copilot_tpm_share_bps", minimum=1, maximum=10_000)
    if not isinstance(economic_plane, SupplyFinOpsPlaneKind):
        raise SupplyFinOpsContractError("economic_plane must be SupplyFinOpsPlaneKind.")
    if not isinstance(lifecycle_cohort, SupplyFinOpsCohortKind):
        raise SupplyFinOpsContractError("lifecycle_cohort must be SupplyFinOpsCohortKind.")
    if not isinstance(rate_cards, tuple) or not rate_cards:
        raise SupplyDecimalArithmeticError("rate_cards must be a non-empty tuple of SupplyDecimalRateCardSpec.")

    card_index: dict[str, SupplyDecimalRateCardSpec] = {}
    for card in rate_cards:
        if not isinstance(card, SupplyDecimalRateCardSpec):
            raise SupplyDecimalArithmeticError("rate_cards must contain only SupplyDecimalRateCardSpec.")
        card_index[card.rate_card_id] = card

    slot3_card_id = "azure-openai:gpt-4.1:2025-04-14:v1"
    if slot3_card_id not in card_index:
        raise SupplyDecimalArithmeticError(f"Missing required Copilot primary rate card '{slot3_card_id}'.")
    if SUPPLY_SLOT_FIVE_CANONICAL_RATE_CARD_ID not in card_index:
        raise SupplyDecimalArithmeticError(
            f"Missing required Copilot critic rate card '{SUPPLY_SLOT_FIVE_CANONICAL_RATE_CARD_ID}'."
        )

    slot3_uusd, slot3_uinr = compute_supply_call_cost_micros(
        card_index[slot3_card_id],
        usd_to_inr_bps=usd_to_inr_bps,
        in_uncached_tokens=1_200,
        in_cached_tokens=2_800,
        out_tokens=600,
    )
    slot5_uusd, slot5_uinr = compute_supply_call_cost_micros(
        card_index[SUPPLY_SLOT_FIVE_CANONICAL_RATE_CARD_ID],
        usd_to_inr_bps=usd_to_inr_bps,
        in_uncached_tokens=1_000,
        in_cached_tokens=1_400,
        out_tokens=250,
    )
    verify_calls = (monthly_turns * verify_ratio_numerator) // verify_ratio_denominator
    total_uusd = monthly_turns * slot3_uusd + verify_calls * slot5_uusd
    total_uinr = monthly_turns * slot3_uinr + verify_calls * slot5_uinr

    blended_per_turn_uinr = Decimal(slot3_uinr) + (
        Decimal(slot5_uinr) * Decimal(verify_ratio_numerator) / Decimal(verify_ratio_denominator)
    )
    max_turns_ok = int(Decimal(SUPPLY_COPILOT_SUBCAP_RUPEE_MICRO_INR) // blended_per_turn_uinr)
    spend_share_bps = int(
        ((Decimal(total_uinr) * SUPPLY_FINOPS_BPS_SCALE_DEC) / Decimal(SUPPLY_MONTHLY_DELTA_CAP_MICRO_INR)).quantize(
            Decimal("1"), rounding=ROUND_HALF_UP
        )
    )
    slot3_cap = (SUPPLY_COPILOT_SLOT_THREE_POOL_TPM * copilot_tpm_share_bps) // 10_000
    slot5_cap = (SUPPLY_COPILOT_SLOT_FIVE_POOL_TPM * copilot_tpm_share_bps) // 10_000
    attribution_ok = (
        economic_plane is SupplyFinOpsPlaneKind.SUPPLY_SIDE
        and lifecycle_cohort is SupplyFinOpsCohortKind.SUPPLY_MONTHLY_DELTA
        and copilot_tpm_share_bps <= SUPPLY_COPILOT_MAX_TPM_SHARE_BPS
    )
    return SupplyFinOpsCopilotSubCapReportDto(
        usd_to_inr_bps=usd_to_inr_bps,
        monthly_turns=monthly_turns,
        verify_calls=verify_calls,
        slot_three_tpm_cap=slot3_cap,
        slot_five_tpm_cap=slot5_cap,
        copilot_tpm_share_bps=copilot_tpm_share_bps,
        total_micro_usd=total_uusd,
        total_micro_inr=total_uinr,
        formatted_total_inr=format_supply_micro_inr(total_uinr, places=2),
        spend_share_bps_of_supply_cap=spend_share_bps,
        max_turns_within_rupee_subcap=max_turns_ok,
        crossover_turn_index=max_turns_ok + 1,
        economic_plane=economic_plane,
        lifecycle_cohort=lifecycle_cohort,
        attribution_valid=attribution_ok,
    )


def evaluate_combined_wall_four_projection(
    scenario_kind: SupplyDecimalScenarioKind,
    *,
    usd_to_inr_bps: int,
    supply_cold_start_micro_inr: int,
    supply_steady_micro_inr: int,
) -> SupplyFinOpsWallFourProjectionDto:
    """Reconciles combined monthly Supply + Demand + Fixed Infra spend against Wall 4 <= Rs. 50,000/mo."""
    if not isinstance(scenario_kind, SupplyDecimalScenarioKind):
        raise SupplyFinOpsContractError("scenario_kind must be SupplyDecimalScenarioKind.")
    _require_non_bool_int(usd_to_inr_bps, "usd_to_inr_bps", minimum=1, maximum=10_000_000)
    _require_non_bool_int(supply_cold_start_micro_inr, "supply_cold_start_micro_inr")
    _require_non_bool_int(supply_steady_micro_inr, "supply_steady_micro_inr")

    demand_spend = int(
        (
            Decimal(SUPPLY_DEMAND_1500_QUOTES_MICRO_USD)
            * Decimal(usd_to_inr_bps)
            / SUPPLY_FINOPS_BPS_SCALE_DEC
        ).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    )
    if usd_to_inr_bps == SUPPLY_FX_BASELINE_USD_TO_INR_BPS:
        fixed_high_scaled = SUPPLY_FIXED_INFRA_HIGH_MICRO_INR
    else:
        fx_ratio = Decimal(usd_to_inr_bps) / Decimal(SUPPLY_FX_BASELINE_USD_TO_INR_BPS)
        fixed_high_scaled = int(
            (Decimal(SUPPLY_FIXED_INFRA_HIGH_MICRO_INR) * fx_ratio).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
        )

    if scenario_kind is SupplyDecimalScenarioKind.CONSERVATIVE_BUDGET_CEILING:
        fixed_infra = SUPPLY_FIXED_INFRA_HIGH_MICRO_INR
        supply_spend = SUPPLY_MONTHLY_DELTA_CAP_MICRO_INR
        shadow_spend = SUPPLY_SHADOW_CANARY_RESERVE_MICRO_INR
    elif scenario_kind is SupplyDecimalScenarioKind.FX_SCALED_FIXED_INFRA_CEILING:
        fixed_infra = fixed_high_scaled
        supply_spend = SUPPLY_MONTHLY_DELTA_CAP_MICRO_INR
        shadow_spend = SUPPLY_SHADOW_CANARY_RESERVE_MICRO_INR
    elif scenario_kind is SupplyDecimalScenarioKind.PROJECTED_ACTUAL_STEADY_HIGH_SHADOW:
        fixed_infra = SUPPLY_FIXED_INFRA_HIGH_MICRO_INR
        supply_spend = supply_steady_micro_inr
        shadow_spend = SUPPLY_SHADOW_CANARY_RESERVE_MICRO_INR
    elif scenario_kind is SupplyDecimalScenarioKind.PROJECTED_ACTUAL_STEADY_LOW_NO_SHADOW:
        fixed_infra = SUPPLY_FIXED_INFRA_LOW_MICRO_INR
        supply_spend = supply_steady_micro_inr
        shadow_spend = 0
    else:
        fixed_infra = SUPPLY_FIXED_INFRA_HIGH_MICRO_INR
        supply_spend = supply_cold_start_micro_inr + supply_steady_micro_inr
        shadow_spend = SUPPLY_SHADOW_CANARY_RESERVE_MICRO_INR

    lane_three = SUPPLY_LANE_THREE_RESERVE_MICRO_INR
    combined = fixed_infra + supply_spend + lane_three + demand_spend + shadow_spend
    util_bps = int(
        (
            (Decimal(combined) * SUPPLY_FINOPS_BPS_SCALE_DEC)
            / Decimal(SUPPLY_WALL_FOUR_MONTHLY_CEILING_MICRO_INR)
        ).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    )
    return SupplyFinOpsWallFourProjectionDto(
        scenario_kind=scenario_kind,
        usd_to_inr_bps=usd_to_inr_bps,
        fixed_infra_micro_inr=fixed_infra,
        supply_spend_micro_inr=supply_spend,
        lane_three_reserve_micro_inr=lane_three,
        demand_spend_micro_inr=demand_spend,
        shadow_canary_micro_inr=shadow_spend,
        combined_total_micro_inr=combined,
        formatted_combined_inr=format_supply_micro_inr(combined, places=2),
        wall_four_ceiling_micro_inr=SUPPLY_WALL_FOUR_MONTHLY_CEILING_MICRO_INR,
        wall_four_utilization_bps=util_bps,
        remaining_headroom_micro_inr=SUPPLY_WALL_FOUR_MONTHLY_CEILING_MICRO_INR - combined,
        within_wall_four=(combined <= SUPPLY_WALL_FOUR_MONTHLY_CEILING_MICRO_INR),
    )


def evaluate_supply_finops_governor_and_cross_suite_audit(
    spec: SupplyFinOpsGovernorAuditSpec,
) -> SupplyFinOpsGovernorAuditReportDto:
    """Enforces Supply governor defaults, cohort isolation, SLOT_5 gpt-4o parity, rounding, Band-B and Wall 4."""
    if not isinstance(spec, SupplyFinOpsGovernorAuditSpec):
        raise SupplyFinOpsContractError("spec must be SupplyFinOpsGovernorAuditSpec.")

    violations: list[str] = []
    if spec.monthly_ceiling_micro_inr != SUPPLY_MONTHLY_DELTA_CAP_MICRO_INR:
        violations.append("SUPPLY_MONTHLY_CAP_DEFAULT_DRIFT")
    if spec.daily_soft_cap_micro_inr != SUPPLY_DAILY_SOFT_CAP_MICRO_INR:
        violations.append("SUPPLY_DAILY_SOFT_CAP_DEFAULT_DRIFT")
    if spec.per_batch_cap_micro_inr != SUPPLY_PER_BATCH_CAP_MICRO_INR:
        violations.append("SUPPLY_PER_BATCH_CAP_DEFAULT_DRIFT")
    if spec.lane_three_reserve_micro_inr != SUPPLY_LANE_THREE_RESERVE_MICRO_INR:
        violations.append("SUPPLY_LANE_THREE_RESERVE_DRIFT")

    cohort_set = frozenset(spec.included_monthly_cohorts)
    expected_cohorts = frozenset(
        {
            SupplyFinOpsCohortKind.SUPPLY_MONTHLY_DELTA,
            SupplyFinOpsCohortKind.SUPPLY_REEXTRACT_UPGRADE,
        }
    )
    if SupplyFinOpsCohortKind.SUPPLY_COLD_START_SEED in cohort_set:
        violations.append("COLD_START_SEED_CONFLATED_INTO_MONTHLY_DELTA")
    if cohort_set != expected_cohorts:
        violations.append("MONTHLY_DELTA_COHORT_FILTER_MISMATCH")

    if (
        spec.slot_five_provider_vendor != SUPPLY_SLOT_FIVE_CANONICAL_PROVIDER
        or spec.slot_five_model_lineage != SUPPLY_SLOT_FIVE_CANONICAL_LINEAGE
        or spec.slot_five_rate_card_id != SUPPLY_SLOT_FIVE_CANONICAL_RATE_CARD_ID
    ):
        violations.append("SLOT_FIVE_RATE_CARD_OR_LINEAGE_DRIFT")

    if spec.rounding_policy is not SupplyFinOpsRoundingPolicy.ROUND_HALF_UP_CANONICAL:
        violations.append("FINOPS_ROUNDING_MODE_NOT_ROUND_HALF_UP")

    if (
        spec.copilot_economic_plane is not SupplyFinOpsPlaneKind.SUPPLY_SIDE
        or spec.copilot_lifecycle_cohort is not SupplyFinOpsCohortKind.SUPPLY_MONTHLY_DELTA
    ):
        violations.append("COPILOT_FINOPS_PLANE_ATTRIBUTION_DRIFT")

    if spec.band_b_live_enum_count != SUPPLY_BAND_B_LIVE_ENUM_FROZEN_COUNT:
        violations.append("BAND_B_LIVE_ENUM_COUNT_BREACH")
    if spec.band_b_canonical_enum_count != SUPPLY_BAND_B_CANONICAL_UNION_COUNT:
        violations.append("BAND_B_CANONICAL_UNION_COUNT_BREACH")

    topup_ok = spec.topup_valid_payload_micro_inr <= SUPPLY_WALL_FOUR_MONTHLY_CEILING_MICRO_INR
    if not topup_ok:
        violations.append("TOPUP_VALID_PAYLOAD_EXCEEDS_WALL_FOUR")
    if spec.topup_negative_wall_four_witness_micro_inr <= SUPPLY_WALL_FOUR_MONTHLY_CEILING_MICRO_INR:
        violations.append("TOPUP_NEGATIVE_WITNESS_NOT_ABOVE_WALL_FOUR")

    dedup_violations = tuple(sorted(set(violations)))
    return SupplyFinOpsGovernorAuditReportDto(
        passed=(len(dedup_violations) == 0),
        violations=dedup_violations,
        monthly_ceiling_micro_inr=spec.monthly_ceiling_micro_inr,
        slot_five_rate_card_id=spec.slot_five_rate_card_id,
        band_b_live_enum_count=spec.band_b_live_enum_count,
        band_b_canonical_enum_count=spec.band_b_canonical_enum_count,
        topup_within_wall_four=topup_ok,
        audited_at_utc=spec.audited_at_utc,
    )


def evaluate_supply_sensor_catalog_integrity(
    entries: tuple[SupplySensorCatalogEntrySpec, ...],
    *,
    expected_prior_count: int = SUPPLY_SENSOR_CATALOG_PRIOR_COUNT,
    expected_current_turn_count: int = SUPPLY_SENSOR_CATALOG_CURRENT_TURN_COUNT,
) -> SupplySensorCatalogSummaryDto:
    """Verifies exact 100-triple INV-SR uniqueness (89 + 11), 12-family distribution, and break-witness coverage."""
    if not isinstance(entries, tuple) or not entries:
        raise SupplySensorCatalogError("entries must be a non-empty tuple of SupplySensorCatalogEntrySpec.")
    _require_non_bool_int(expected_prior_count, "expected_prior_count", minimum=0, maximum=500)
    _require_non_bool_int(expected_current_turn_count, "expected_current_turn_count", minimum=0, maximum=500)

    seen_ids: set[str] = set()
    dup_ids: set[str] = set()
    missing_witness: set[str] = set()
    family_tally: dict[str, int] = {fam.value: 0 for fam in SupplySensorCatalogFamily}
    prior_cnt = 0
    curr_cnt = 0

    for entry in entries:
        if not isinstance(entry, SupplySensorCatalogEntrySpec):
            raise SupplySensorCatalogError("entries must contain only SupplySensorCatalogEntrySpec.")
        if entry.sub_id in seen_ids:
            dup_ids.add(entry.sub_id)
        else:
            seen_ids.add(entry.sub_id)
            family_tally[entry.family.value] += 1
            if entry.sub_id in CANONICAL_SUPPLY_SENSOR_IDS_PRIOR_89:
                prior_cnt += 1
            elif entry.sub_id in CANONICAL_SUPPLY_SENSOR_IDS_WAVE_SIX_11:
                curr_cnt += 1
        if not entry.has_deliberate_break_witness:
            missing_witness.add(entry.sub_id)

    unminted_present = tuple(sorted(uid for uid in CANONICAL_SUPPLY_UNMINTED_SEED_IDS if uid not in seen_ids))
    family_counts_tuple = tuple((fam.value, family_tally[fam.value]) for fam in SupplySensorCatalogFamily)
    expected_total = expected_prior_count + expected_current_turn_count
    valid = (
        len(dup_ids) == 0
        and len(missing_witness) == 0
        and len(seen_ids) == expected_total
        and prior_cnt == expected_prior_count
        and curr_cnt == expected_current_turn_count
        and seen_ids == frozenset(CANONICAL_SUPPLY_SENSOR_IDS_100)
    )
    return SupplySensorCatalogSummaryDto(
        prior_count=prior_cnt,
        current_turn_count=curr_cnt,
        total_unique_count=len(seen_ids),
        family_counts=family_counts_tuple,
        duplicate_ids=tuple(sorted(dup_ids)),
        missing_witness_ids=tuple(sorted(missing_witness)),
        unminted_seed_ids=unminted_present,
        catalog_valid=valid,
    )


def evaluate_supply_metrology_single_pass_gate(
    *,
    tiers: tuple[SupplyMetrologyTierBudgetSpec, ...],
    mutated_repo_paths: tuple[str, ...],
    sensor_summary: SupplySensorCatalogSummaryDto,
    barrel_module_count: int = SUPPLY_SHARED_KERNEL_BARREL_MODULE_COUNT,
    aligned_fitness_suite_count: int = SUPPLY_ALIGNED_FITNESS_SUITE_COUNT,
    evaluated_at_utc: str = "2026-12-04T00:00:00Z",
) -> SupplyMetrologySinglePassReportDto:
    """Enforces honest four-tier budgets, single-pass ParsedRepoSnapshot reuse, 31 RO paths, and 100-ID lock."""
    if not isinstance(tiers, tuple) or len(tiers) != 4:
        raise SupplyMetrologyBudgetError("tiers must contain exact 4 SupplyMetrologyTierBudgetSpec entries.")
    _require_safe_repo_paths(mutated_repo_paths, "mutated_repo_paths", unique=False)
    if not isinstance(sensor_summary, SupplySensorCatalogSummaryDto):
        raise SupplyMetrologyBudgetError("sensor_summary must be SupplySensorCatalogSummaryDto.")
    _require_non_bool_int(barrel_module_count, "barrel_module_count", minimum=0, maximum=200)
    _require_non_bool_int(aligned_fitness_suite_count, "aligned_fitness_suite_count", minimum=0, maximum=200)
    _require_rfc3339_timestamp(evaluated_at_utc, "evaluated_at_utc")

    expected_ceilings: dict[SupplyMetrologyTierKind, int] = {
        SupplyMetrologyTierKind.FAST_ALGEBRAIC_CORE: SUPPLY_METROLOGY_TIER_ONE_CEILING_MS,
        SupplyMetrologyTierKind.HB_AST_STRUCTURAL_CORE: SUPPLY_METROLOGY_TIER_TWO_CEILING_MS,
        SupplyMetrologyTierKind.FULL_PURE_CPU_SINGLE_PASS: SUPPLY_METROLOGY_TIER_THREE_CEILING_MS,
        SupplyMetrologyTierKind.EXTENDED_LOCAL_TOOLING: SUPPLY_METROLOGY_TIER_FOUR_CEILING_MS,
    }

    violations: list[str] = []
    seen_tiers: set[SupplyMetrologyTierKind] = set()
    total_snaps = 0
    total_rglobs = 0
    budget_exceeded = False
    redundant_parse = False

    for tier in tiers:
        if not isinstance(tier, SupplyMetrologyTierBudgetSpec):
            raise SupplyMetrologyBudgetError("tiers must contain only SupplyMetrologyTierBudgetSpec.")
        if tier.tier_kind in seen_tiers:
            violations.append(f"DUPLICATE_METROLOGY_TIER:{tier.tier_kind.value}")
        seen_tiers.add(tier.tier_kind)
        if tier.hard_ceiling_ms != expected_ceilings[tier.tier_kind]:
            violations.append(f"TIER_CEILING_CONTRACT_DRIFT:{tier.tier_kind.value}")
            budget_exceeded = True
        if tier.observed_ms >= tier.hard_ceiling_ms:
            violations.append(f"TIER_BUDGET_EXCEEDED:{tier.tier_kind.value}")
            budget_exceeded = True
        if tier.tier_kind in (
            SupplyMetrologyTierKind.HB_AST_STRUCTURAL_CORE,
            SupplyMetrologyTierKind.FULL_PURE_CPU_SINGLE_PASS,
        ):
            if tier.snapshot_parse_count > 1:
                violations.append(f"SINGLE_PASS_SNAPSHOT_PARSED_MORE_THAN_ONCE:{tier.tier_kind.value}")
                redundant_parse = True
            elif tier.snapshot_parse_count == 0:
                violations.append(f"ZERO_AST_SNAPSHOT_VACUOUS_RUN:{tier.tier_kind.value}")
                redundant_parse = True
        if tier.tier_kind is SupplyMetrologyTierKind.FULL_PURE_CPU_SINGLE_PASS and not tier.external_cli_isolated:
            violations.append("EXTERNAL_CLI_LEAKED_INTO_SINGLE_PASS_TIER")
            budget_exceeded = True
        if tier.per_test_redundant_rglob_count > 0:
            violations.append(f"REDUNDANT_RGLOB_AST_LOOP:{tier.tier_kind.value}")
            redundant_parse = True
        total_snaps += tier.snapshot_parse_count
        total_rglobs += tier.per_test_redundant_rglob_count

    for required_tier in SupplyMetrologyTierKind:
        if required_tier not in seen_tiers:
            violations.append(f"MISSING_METROLOGY_TIER:{required_tier.value}")

    readonly_set = frozenset(CANONICAL_SUPPLY_ALL_READONLY_PATHS_31)
    mutated_ro = tuple(sorted(p for p in set(mutated_repo_paths) if p in readonly_set))
    if mutated_ro:
        violations.append("READONLY_PROTECTED_PATH_MUTATED")

    if not sensor_summary.catalog_valid:
        violations.append("SENSOR_CATALOG_INTEGRITY_FAILED")
    if barrel_module_count != SUPPLY_SHARED_KERNEL_BARREL_MODULE_COUNT:
        violations.append("SHARED_KERNEL_BARREL_COUNT_DRIFT")
    if aligned_fitness_suite_count != SUPPLY_ALIGNED_FITNESS_SUITE_COUNT:
        violations.append("ALIGNED_FITNESS_SUITE_COUNT_DRIFT")

    dedup_violations = tuple(sorted(set(violations)))
    if not dedup_violations:
        verdict = SupplyMetrologyAuditVerdict.PASS
    elif mutated_ro:
        verdict = SupplyMetrologyAuditVerdict.FAIL_READONLY_MUTATION
    elif redundant_parse:
        verdict = SupplyMetrologyAuditVerdict.FAIL_REDUNDANT_AST_PARSE
    elif not sensor_summary.catalog_valid:
        verdict = SupplyMetrologyAuditVerdict.FAIL_SENSOR_CATALOG_DRIFT
    else:
        verdict = SupplyMetrologyAuditVerdict.FAIL_BUDGET_EXCEEDED

    return SupplyMetrologySinglePassReportDto(
        tiers=tiers,
        total_snapshot_builds=total_snaps,
        total_redundant_ast_loops=total_rglobs,
        readonly_paths_checked_count=len(CANONICAL_SUPPLY_ALL_READONLY_PATHS_31),
        readonly_mutated_paths=mutated_ro,
        sensor_catalog_total_count=sensor_summary.total_unique_count,
        sensor_catalog_duplicate_ids=sensor_summary.duplicate_ids,
        barrel_module_count=barrel_module_count,
        aligned_fitness_suite_count=aligned_fitness_suite_count,
        verdict=verdict,
        violations=dedup_violations,
        evaluated_at_utc=evaluated_at_utc,
    )


__all__: Final[tuple[str, ...]] = (
    "CANONICAL_COLD_START_EXPLICIT_LINES",
    "CANONICAL_COLD_START_EXPLICIT_MICRO_INR_865",
    "CANONICAL_COLD_START_EXPLICIT_MICRO_INR_920",
    "CANONICAL_STEADY_ONE_X_MICRO_INR_865",
    "CANONICAL_STEADY_ONE_X_MICRO_INR_920",
    "CANONICAL_STEADY_STATE_MONTHLY_LINES",
    "CANONICAL_STEADY_THREE_X_MICRO_INR_865",
    "CANONICAL_STEADY_THREE_X_MICRO_INR_920",
    "CANONICAL_STEADY_TWO_X_MICRO_INR_865",
    "CANONICAL_STEADY_TWO_X_MICRO_INR_920",
    "CANONICAL_SUPPLY_ALL_READONLY_PATHS_31",
    "CANONICAL_SUPPLY_BARREL_MODULES_29",
    "CANONICAL_SUPPLY_RATE_CARDS",
    "CANONICAL_SUPPLY_READONLY_CORE_PATHS_8",
    "CANONICAL_SUPPLY_READONLY_DEMAND_SPA_PATHS_23",
    "CANONICAL_SUPPLY_SENSOR_IDS_100",
    "CANONICAL_SUPPLY_SENSOR_IDS_PRIOR_89",
    "CANONICAL_SUPPLY_SENSOR_IDS_WAVE_SIX_11",
    "CANONICAL_SUPPLY_UNMINTED_SEED_IDS",
    "SUPPLY_ALIGNED_FITNESS_SUITE_COUNT",
    "SUPPLY_BAND_B_CANONICAL_UNION_COUNT",
    "SUPPLY_BAND_B_LIVE_ENUM_FROZEN_COUNT",
    "SUPPLY_COLD_START_SEED_CAP_MICRO_INR",
    "SUPPLY_COPILOT_MAX_TPM_SHARE_BPS",
    "SUPPLY_COPILOT_SLOT_FIVE_POOL_TPM",
    "SUPPLY_COPILOT_SLOT_FIVE_SUBCAP_TPM",
    "SUPPLY_COPILOT_SLOT_THREE_POOL_TPM",
    "SUPPLY_COPILOT_SLOT_THREE_SUBCAP_TPM",
    "SUPPLY_COPILOT_SUBCAP_RUPEE_MICRO_INR",
    "SUPPLY_DAILY_SOFT_CAP_MICRO_INR",
    "SUPPLY_DEMAND_1500_QUOTES_MICRO_USD",
    "SUPPLY_DEMAND_BASELINE_QUOTE_COUNT",
    "SUPPLY_FINOPS_BPS_SCALE_DEC",
    "SUPPLY_FINOPS_MICRO_UNITS_PER_INR",
    "SUPPLY_FINOPS_ONE_MILLION_DEC",
    "SUPPLY_FINOPS_ONE_THOUSAND_DEC",
    "SUPPLY_FIXED_INFRA_HIGH_MICRO_INR",
    "SUPPLY_FIXED_INFRA_LOW_MICRO_INR",
    "SUPPLY_FX_BASELINE_USD_TO_INR_BPS",
    "SUPPLY_FX_STRESS_USD_TO_INR_BPS",
    "SUPPLY_LANE_THREE_RESERVE_MICRO_INR",
    "SUPPLY_METROLOGY_TIER_FOUR_CEILING_MS",
    "SUPPLY_METROLOGY_TIER_ONE_CEILING_MS",
    "SUPPLY_METROLOGY_TIER_THREE_CEILING_MS",
    "SUPPLY_METROLOGY_TIER_TWO_CEILING_MS",
    "SUPPLY_MONTHLY_DELTA_CAP_MICRO_INR",
    "SUPPLY_PER_BATCH_CAP_MICRO_INR",
    "SUPPLY_SENSOR_CATALOG_CURRENT_TURN_COUNT",
    "SUPPLY_SENSOR_CATALOG_PRIOR_COUNT",
    "SUPPLY_SENSOR_CATALOG_TOTAL_COUNT",
    "SUPPLY_SHADOW_CANARY_RESERVE_MICRO_INR",
    "SUPPLY_SHARED_KERNEL_BARREL_MODULE_COUNT",
    "SUPPLY_SLOT_FIVE_CANONICAL_LINEAGE",
    "SUPPLY_SLOT_FIVE_CANONICAL_PROVIDER",
    "SUPPLY_SLOT_FIVE_CANONICAL_RATE_CARD_ID",
    "SUPPLY_SLOT_FIVE_CANONICAL_VERSION",
    "SUPPLY_SLOT_FIVE_LEGACY_DRIFT_RATE_CARD_ID",
    "SUPPLY_WALL_FOUR_MONTHLY_CEILING_MICRO_INR",
    "SupplyDecimalArithmeticError",
    "SupplyDecimalCostBreakdownDto",
    "SupplyDecimalRateCardSpec",
    "SupplyDecimalScenarioKind",
    "SupplyDecimalUsageLineSpec",
    "SupplyFinOpsCohortKind",
    "SupplyFinOpsContractError",
    "SupplyFinOpsCopilotSubCapReportDto",
    "SupplyFinOpsGovernorAuditReportDto",
    "SupplyFinOpsGovernorAuditSpec",
    "SupplyFinOpsPlaneKind",
    "SupplyFinOpsRoundingPolicy",
    "SupplyFinOpsWallFourProjectionDto",
    "SupplyMetrologyAuditVerdict",
    "SupplyMetrologyBudgetError",
    "SupplyMetrologySinglePassReportDto",
    "SupplyMetrologyTierBudgetSpec",
    "SupplyMetrologyTierKind",
    "SupplySensorCatalogEntrySpec",
    "SupplySensorCatalogError",
    "SupplySensorCatalogFamily",
    "SupplySensorCatalogSummaryDto",
    "compute_supply_call_cost_micros",
    "evaluate_combined_wall_four_projection",
    "evaluate_supply_copilot_subcap_anatomy",
    "evaluate_supply_decimal_workload_cost",
    "evaluate_supply_finops_governor_and_cross_suite_audit",
    "evaluate_supply_metrology_single_pass_gate",
    "evaluate_supply_sensor_catalog_integrity",
    "format_supply_micro_inr",
)

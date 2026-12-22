"""Ring 2 Bounded Context: Chiral Spreadsheet Column Redaction & Wire-Safe Masking (`Q-DS-03`, `Q-S1P-18`).

Pure Python 3.12 exact-Decimal structural silhouette masker and column classifier
(`0` external SDKs, `0` floats, `0` `math`, `0` `Any`, `0` lateral context imports, `0` tenant nouns).
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, ROUND_DOWN, ROUND_HALF_UP
import re

from src.core.contexts.intake_triage.aggregates import (
    AirlockPolicyConfig,
    MaskedColumnFingerprint,
)
from src.core.shared_kernel.wall1_commercial_scrubber import WALL1_CELL_CURRENCY_RE
from src.core.systems.excel_formula_ast import parse_excel_formula_ast

WALL1_REDACTED_COLUMN_HEADER: str = "__WALL1_COMMERCIAL_COLUMN_REDACTED__"

_NUMERIC_TOKEN_RE = re.compile(
    r"^\s*([+-]?)\s*([₹$€£]?)\s*([0-9][0-9,]*)(\.[0-9]+)?\s*(%|[A-Za-z/]+)?\s*$"
)
_CURRENCY_FORMAT_OR_VALUE_RE = WALL1_CELL_CURRENCY_RE
_AMBIGUOUS_HEADER_CUE_RE = re.compile(
    r"(?:\b(?:rate|price|cost|amount|amt|val(?:ue)?|std_val|discount|disc|margin|tax|duty|charge|total|net|gross|subtotal)\b|^col[_-]?\d+$)",
    re.IGNORECASE | re.ASCII,
)
_COL_LETTER_RE = re.compile(r"([A-Za-z]{1,3})\s*$")
_COMMERCIAL_TAINTED_PURITY: str = "COMMERCIAL_TAINTED_QUARANTINE"


@dataclass(frozen=True, slots=True)
class SpreadsheetColumnSample:
    """Immutable pre-redaction column sample passed into chiral column classification."""

    column_id: str
    column_coord: str
    sheet_name: str
    header_text: str
    left_neighbor_header: str | None = None
    right_neighbor_header: str | None = None
    excel_number_format: str = "General"
    raw_cell_displays: tuple[str, ...] = ()
    raw_formulas: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class ChiralColumnClassificationResult:
    """Immutable chiral classification verdict with Tier-1 wire-safe masked fingerprints."""

    is_chiral_admissible: bool
    technical_column_ids: tuple[str, ...]
    commercial_column_ids: tuple[str, ...]
    ambiguous_column_ids: tuple[str, ...]
    redacted_column_ids: tuple[str, ...]
    technical_col_count: int
    redacted_col_count: int
    tainted_formula_count: int
    fingerprints: tuple[MaskedColumnFingerprint, ...]
    diagnostic_code: str


def mask_ambiguous_cell_shape(raw_display: str) -> str:
    """Pure server-side wire masker ensuring zero raw prices or 2-digit discounts leak.

    Examples:
      - "14,850.00" -> "1•,•••.00"
      - "35.0%"     -> "••.0%"
      - "0.652"     -> "0.6••"
      - "SS316L"    -> "AA999A"
    """
    match = _NUMERIC_TOKEN_RE.match(raw_display)
    if match is None:
        out: list[str] = []
        for ch in raw_display.strip()[:24]:
            if ch.isalpha():
                out.append("A")
            elif ch.isdigit():
                out.append("9")
            else:
                out.append(ch)
        return "".join(out)

    sign, currency, int_part, dec_part, unit_suffix = match.groups()
    digits_only = int_part.replace(",", "")
    dec_part = dec_part or ""

    if digits_only == "0" and dec_part:
        masked_int = "0"
        # Keep the first decimal as a shape hint only when further digits are hidden behind it;
        # a single-decimal fraction such as `0.3` would otherwise be returned in full.
        if len(dec_part) <= 2:
            masked_dec = "." + ("\u2022" * (len(dec_part) - 1))
        else:
            masked_dec = "." + dec_part[1] + ("\u2022" * (len(dec_part) - 2))
    else:
        keep_first = len(digits_only) >= 3 and not currency and unit_suffix != "%"
        seen_digits = 0
        int_chars: list[str] = []
        for ch in int_part:
            if ch == ",":
                int_chars.append(",")
            else:
                int_chars.append(ch if (keep_first and seen_digits == 0) else "\u2022")
                seen_digits += 1
        masked_int = "".join(int_chars)
        if dec_part in ("", ".0", ".00", ".50"):
            masked_dec = dec_part
        else:
            masked_dec = "." + ("\u2022" * (len(dec_part) - 1))

    prefix = f"{sign}{currency}"
    suffix = f" {unit_suffix}" if (unit_suffix and unit_suffix != "%") else (unit_suffix or "")
    return f"{prefix}{masked_int}{masked_dec}{suffix}"


def _parse_numeric_decimal(raw_display: str) -> Decimal | None:
    match = _NUMERIC_TOKEN_RE.match(raw_display)
    if match is None:
        return None
    sign, _currency, int_part, dec_part, _unit = match.groups()
    cleaned = f"{sign}{int_part.replace(',', '')}{dec_part or ''}"
    try:
        parsed = Decimal(cleaned)
    except InvalidOperation:
        return None
    if not parsed.is_finite():
        return None
    return parsed


def _compute_magnitude_band(values: tuple[Decimal, ...]) -> str:
    if not values:
        return "NON_NUMERIC"
    non_zero = [abs(v) for v in values if v != Decimal("0")]
    if not non_zero:
        return "0"
    exponents = [v.adjusted() for v in non_zero]
    min_exp = min(exponents)
    max_exp = max(exponents)
    if min_exp == max_exp:
        return f"10^{min_exp} .. 10^{min_exp + 1}"
    return f"10^{min_exp} .. 10^{max_exp}"


def _compute_zero_or_fifty_paise_ratio_bps(values: tuple[Decimal, ...]) -> int:
    if not values:
        return 0
    matching = 0
    zero = Decimal("0")
    half = Decimal("0.5")
    for val in values:
        abs_val = abs(val)
        frac = abs_val - abs_val.to_integral_value(rounding=ROUND_DOWN)
        if frac == zero or frac == half:
            matching += 1
    scaled = (Decimal(matching) * Decimal("10000")) / Decimal(len(values))
    return int(scaled.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def _extract_column_letter(column_coord: str) -> str:
    tail = column_coord.rsplit("!", 1)[-1].strip().replace("$", "")
    match = _COL_LETTER_RE.search(tail)
    return match.group(1).upper() if match is not None else ""


def _build_vaulted_coords_set(
    columns: tuple[SpreadsheetColumnSample, ...],
    vaulted_ids: frozenset[str],
) -> frozenset[str]:
    coords: set[str] = set()
    for col in columns:
        if col.column_id not in vaulted_ids:
            continue
        coords.add(col.column_coord)
        col_letter = _extract_column_letter(col.column_coord)
        if not col_letter:
            continue
        sheet = col.sheet_name.strip()
        col_range = f"{col_letter}1:{col_letter}1048576"
        coords.add(col_range)
        if sheet:
            coords.add(f"{sheet}!{col_letter}")
            coords.add(f"{sheet}!{col_range}")
    return frozenset(coords)


def classify_spreadsheet_columns_chiral(
    columns: tuple[SpreadsheetColumnSample, ...],
    *,
    policy: AirlockPolicyConfig,
    defined_names: tuple[tuple[str, str], ...] = (),
) -> ChiralColumnClassificationResult:
    """Classify spreadsheet columns into technical, commercial, and fail-closed ambiguous sets."""
    comm_re = re.compile(policy.commercial_column_header_regex, re.IGNORECASE)
    tech_re = re.compile(policy.technical_column_header_regex, re.IGNORECASE)

    technical_ids: list[str] = []
    commercial_ids: list[str] = []
    ambiguous_ids: list[str] = []

    for col in columns:
        header = col.header_text.strip()
        has_currency_fmt = _CURRENCY_FORMAT_OR_VALUE_RE.search(col.excel_number_format) is not None
        has_currency_val = any(
            _CURRENCY_FORMAT_OR_VALUE_RE.search(cell) is not None
            for cell in col.raw_cell_displays
            if cell
        )
        if comm_re.search(header) is not None or has_currency_fmt or has_currency_val:
            commercial_ids.append(col.column_id)
        elif tech_re.search(header) is not None:
            technical_ids.append(col.column_id)
        else:
            parsed_nums = tuple(
                d for cell in col.raw_cell_displays if (d := _parse_numeric_decimal(cell)) is not None
            )
            if _AMBIGUOUS_HEADER_CUE_RE.search(header) is not None or len(parsed_nums) > 0:
                ambiguous_ids.append(col.column_id)

    redacted_ids = tuple(commercial_ids + ambiguous_ids)
    vaulted_id_set = frozenset(redacted_ids)
    vaulted_coords = _build_vaulted_coords_set(columns, vaulted_id_set)

    total_tainted_formulas = 0
    per_col_tainted: dict[str, int] = {}
    for col in columns:
        col_taint = 0
        for raw_formula in col.raw_formulas:
            if not raw_formula or not raw_formula.strip():
                continue
            envelope = parse_excel_formula_ast(
                raw_formula,
                default_sheet=col.sheet_name,
                defined_names=defined_names,
                vaulted_commercial_coords=vaulted_coords,
            )
            if str(envelope.purity) == _COMMERCIAL_TAINTED_PURITY:
                col_taint += 1
                total_tainted_formulas += 1
        per_col_tainted[col.column_id] = col_taint

    fingerprints: list[MaskedColumnFingerprint] = []
    for col in columns:
        if col.column_id not in vaulted_id_set:
            continue
        non_null_cells = tuple(cell.strip() for cell in col.raw_cell_displays if cell and cell.strip())
        parsed_decimals = tuple(
            d for cell in non_null_cells if (d := _parse_numeric_decimal(cell)) is not None
        )
        fingerprints.append(
            MaskedColumnFingerprint(
                column_id=col.column_id,
                column_coord=col.column_coord,
                header_text=col.header_text,
                left_neighbor_header=col.left_neighbor_header,
                right_neighbor_header=col.right_neighbor_header,
                excel_number_format=col.excel_number_format,
                non_null_row_count=len(non_null_cells),
                magnitude_band=_compute_magnitude_band(parsed_decimals),
                zero_or_fifty_paise_ratio_bps=_compute_zero_or_fifty_paise_ratio_bps(parsed_decimals),
                masked_shape_samples=tuple(mask_ambiguous_cell_shape(val) for val in non_null_cells[:5]),
                tainted_formula_count=per_col_tainted.get(col.column_id, 0),
                break_glass_available=False,
            )
        )

    tech_count = len(technical_ids)
    redacted_count = len(redacted_ids)
    if tech_count < policy.min_technical_columns_for_chiral:
        is_admissible = False
        diag_code = "FAIL_CLOSED_INSUFFICIENT_TECHNICAL_COLUMNS"
    elif redacted_count == 0:
        is_admissible = False
        diag_code = "PURE_TECHNICAL_NO_COMMERCIAL_COLUMNS"
    else:
        is_admissible = True
        diag_code = "CHIRAL_ADMISSIBLE_COMMERCIAL_MASKED"

    return ChiralColumnClassificationResult(
        is_chiral_admissible=is_admissible,
        technical_column_ids=tuple(technical_ids),
        commercial_column_ids=tuple(commercial_ids),
        ambiguous_column_ids=tuple(ambiguous_ids),
        redacted_column_ids=redacted_ids,
        technical_col_count=tech_count,
        redacted_col_count=redacted_count,
        tainted_formula_count=total_tainted_formulas,
        fingerprints=tuple(fingerprints),
        diagnostic_code=diag_code,
    )


__all__: tuple[str, ...] = (
    "ChiralColumnClassificationResult",
    "SpreadsheetColumnSample",
    "WALL1_REDACTED_COLUMN_HEADER",
    "classify_spreadsheet_columns_chiral",
    "mask_ambiguous_cell_shape",
)

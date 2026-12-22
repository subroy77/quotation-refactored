"""Ring 0 Single-Source Wall-1 Commercial & Currency Scrubber (`P-53`, `Wall 1`, `INV-EP-06B`).

Pure Python 3.12 stdlib leaf (`0` floats, `0` `Any`, `0` SDKs, `0` tenant nouns).
Replaces all divergent regex copies across intake redaction, release gates, wire contracts,
and background workers while strictly admitting industrial instrumentation tokens:
`RS 485`, `RS-485`, `RS485`, `RS 232`, `RS 422`, `13% Cr`, `L1=500mm`, `4-20mA`.
"""

from __future__ import annotations

import re

# Single canonical regex admitting industrial RS 485 / RS 232 / RS 422 serial standards
# while rejecting commercial price/currency expressions in Wall-1 v1 text surfaces.
WALL1_FORBIDDEN_COMMERCIAL_PATTERN: str = (
    r"(?:"
    r"\bunit_price\b|\bextended_amount\b|\btotal_price\b|\bcurrency\b|"
    r"\b(?:INR|USD|EUR|GBP|AED)\b|"
    r"\bRs\.\s*[0-9]|"
    r"\bRs\s+(?!(?:485|232|422)\b)[0-9]|"
    r"\u20b9|\u20ac|\u00a3|\$\s*[0-9]"
    r")"
)

WALL1_FORBIDDEN_COMMERCIAL_RE: re.Pattern[str] = re.compile(
    WALL1_FORBIDDEN_COMMERCIAL_PATTERN,
    re.IGNORECASE | re.ASCII,
)

# Narrower numeric/currency cell cue pattern for chiral spreadsheet column detection
# (same RS 485 / RS 232 / RS 422 industrial protocol safe-guard).
WALL1_CELL_CURRENCY_RE: re.Pattern[str] = re.compile(
    r"(?:\u20b9|\u20ac|\u00a3|\$\s*[0-9]|\b(?:INR|USD|EUR|GBP|AED)\b|"
    r"\bRs\.\s*[0-9]|\bRs\s+(?!(?:485|232|422)\b)[0-9])",
    re.IGNORECASE | re.ASCII,
)

WALL1_REDACTED_PLACEHOLDER: str = "[WALL1_COMMERCIAL_REDACTED]"

# Redaction must remove the amount, not just the currency marker that detection stops at
# (`Rs. 2,50,000` matched only `Rs. 2`). These alternatives consume the whole figure on either
# side of the marker; the detection pattern stays last as the catch-all for bare tokens.
_WALL1_AMOUNT: str = r"[0-9]+(?:,[0-9]+)*(?:\.[0-9]+)?(?:\s*/-)?"
_WALL1_CODE: str = r"(?:INR|USD|EUR|GBP|AED)"
WALL1_REDACTION_RE: re.Pattern[str] = re.compile(
    r"(?:"
    rf"\b{_WALL1_AMOUNT}\s*{_WALL1_CODE}\b|"
    rf"\b{_WALL1_CODE}\b\s*{_WALL1_AMOUNT}|"
    rf"(?:\u20b9|\u20ac|\u00a3|\$)\s*{_WALL1_AMOUNT}|"
    rf"\bRs\.\s*{_WALL1_AMOUNT}|"
    rf"\bRs\s+(?!(?:485|232|422)\b){_WALL1_AMOUNT}|"
    rf"{WALL1_FORBIDDEN_COMMERCIAL_PATTERN}"
    r")",
    re.IGNORECASE | re.ASCII,
)


def find_wall1_commercial_match(text: str) -> str | None:
    """Returns the first offending Wall-1 commercial/currency token, or `None` if clean."""
    if not text:
        return None
    m = WALL1_FORBIDDEN_COMMERCIAL_RE.search(text)
    return m.group(0) if m is not None else None


def contains_wall1_commercial_leak(text: str) -> bool:
    """Returns `True` iff `text` contains a forbidden Wall-1 v1 commercial/currency token."""
    return find_wall1_commercial_match(text) is not None


def contains_wall1_cell_currency(text: str) -> bool:
    """Returns `True` iff a spreadsheet cell/format contains a Wall-1 currency token."""
    if not text:
        return False
    return WALL1_CELL_CURRENCY_RE.search(text) is not None


def assert_wall1_commercial_free(text: str, *, field_name: str = "text") -> str:
    """Rejects Wall-1 commercial currency literals while allowing `RS 485`/`13% Cr`/`L1=500mm`."""
    hit = find_wall1_commercial_match(text)
    if hit is not None:
        raise ValueError(f"WALL1_FORBIDDEN_CURRENCY_LITERAL:{field_name}:{hit}")
    return text


def scrub_wall1_commercial_text(text: str) -> str:
    """Deterministically masks any Wall-1 commercial/currency matches in diagnostic prose."""
    if not text:
        return ""
    return WALL1_REDACTION_RE.sub(WALL1_REDACTED_PLACEHOLDER, text)


def redact_wall1_commercial_tokens(text: str) -> tuple[str, int]:
    """Deterministically masks Wall-1 commercial/currency tokens and returns `(redacted, hit_count)`."""
    if not text:
        return "", 0
    return WALL1_REDACTION_RE.subn(WALL1_REDACTED_PLACEHOLDER, text)


__all__: tuple[str, ...] = (
    "WALL1_CELL_CURRENCY_RE",
    "WALL1_FORBIDDEN_COMMERCIAL_PATTERN",
    "WALL1_FORBIDDEN_COMMERCIAL_RE",
    "WALL1_REDACTED_PLACEHOLDER",
    "WALL1_REDACTION_RE",
    "assert_wall1_commercial_free",
    "contains_wall1_cell_currency",
    "contains_wall1_commercial_leak",
    "find_wall1_commercial_match",
    "redact_wall1_commercial_tokens",
    "scrub_wall1_commercial_text",
)

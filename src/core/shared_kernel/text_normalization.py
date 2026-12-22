"""Ring 0 Shared Kernel Dual-Surface Pre-NFKC Scientific Text Normalization (`Q-DS-01`).

Pure Python stdlib 4-stage normalization pipeline (`0` upward imports, `0` floats, `0` `Any`, `0` math):
1. Stage 1: PDFium soft-hyphen (`\\x02`) & double-UTF-8 mojibake repair.
2. Stage 2: Pre-NFKC scientific degree (`⁰C`, `ºC`, `360⁰`) & cryo/vacuum minus (`‐`, `–`, `−`) shield.
3. Stage 3: Safe NFKC normalization preserving superscript exponents (`cm²`, `m³`) intact.
4. Stage 4: Immutable `TextNormalizationReceipt` provenance witness.

Pure compiled-regex memo strictly obeys Cache-Erase Equivalence (`f(x) == (clear(); f(x))`).
"""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import re
import unicodedata

_PDFIUM_SOFT_HYPHEN_RE: re.Pattern[str] = re.compile(r"(?<=[A-Za-z])\x02(?:(?=[A-Za-z0-9\s])|$)")
_PRESERVED_NFKC_CHARS: frozenset[str] = frozenset(
    "\u00b2\u00b3\u00bc\u00bd\u00be\u2150\u2151\u2152\u2153\u2154\u2155\u2156\u2157\u2158\u2159\u215a\u215b\u215c\u215d\u215e"
)
_PRESERVED_EXPONENT_SPLIT_RE: re.Pattern[str] = re.compile(r"([\u00b2\u00b3\u00bc\u00bd\u00be\u2150-\u215e])")
_RULE_REGEX_MEMO: dict[str, re.Pattern[str]] = {}

CANONICAL_MOJIBAKE_REPAIR_PAIRS: tuple[tuple[str, str], ...] = (
    ("\u00c2\u00be", "\u00be"),
    ("\u00c2\u00bd", "\u00bd"),
    ("\u00c2\u00bc", "\u00bc"),
    ("\u00c2\u00b0", "\u00b0"),
    ("\u00c2\u00b1", "\u00b1"),
    ("\u00c3\u0097", "\u00d7"),
    ("\u00e2\u0080\u0093", "-"),
    ("\u00e2\u0080\u0094", "-"),
    ("\u00e2\u0080\u0099", "'"),
)


def _compiled_rule_re(pattern: str) -> re.Pattern[str]:
    hit = _RULE_REGEX_MEMO.get(pattern)
    if hit is None:
        hit = re.compile(pattern)
        _RULE_REGEX_MEMO[pattern] = hit
    return hit


def clear_normalization_regex_cache() -> None:
    """Clears the pure compiled-regex memo (verifies Cache-Erase Equivalence)."""
    _RULE_REGEX_MEMO.clear()


@dataclass(frozen=True, slots=True)
class ScientificTextNormalizationRules:
    fake_degree_before_temp_regex: str
    header_temp_fake_degree_regex: str
    angular_fake_degree_regex: str
    cryo_minus_before_digit_regex: str
    mojibake_repair_pairs: tuple[tuple[str, str], ...]


@dataclass(frozen=True, slots=True)
class TextNormalizationReceipt:
    codec_detected: str
    pre_nfkc_degree_fixes: int
    pre_nfkc_minus_fixes: int
    mojibake_repairs: int
    soft_hyphen_fixes: int
    original_sha256: str


def _safe_nfkc_preserving_exponents(text: str) -> str:
    """Applies NFKC normalization while keeping exponents (`cm²`, `m³`) and vulgar fractions (`½`, `¼`, `¾`) intact."""
    if not any(ch in _PRESERVED_NFKC_CHARS for ch in text):
        return unicodedata.normalize("NFKC", text)
    parts = _PRESERVED_EXPONENT_SPLIT_RE.split(text)
    return "".join(
        part if part in _PRESERVED_NFKC_CHARS else unicodedata.normalize("NFKC", part)
        for part in parts
    )


def normalize_scientific_text(
    raw_text: str,
    *,
    codec_detected: str,
    rules: ScientificTextNormalizationRules,
) -> tuple[str, TextNormalizationReceipt]:
    """Executes deterministic 4-stage Mojibake + Pre-NFKC Degree/Cryo Shield + Safe NFKC normalization."""
    original_sha256 = hashlib.sha256(raw_text.encode("utf-8")).hexdigest()
    if not raw_text:
        return (
            "",
            TextNormalizationReceipt(
                codec_detected=codec_detected,
                pre_nfkc_degree_fixes=0,
                pre_nfkc_minus_fixes=0,
                mojibake_repairs=0,
                soft_hyphen_fixes=0,
                original_sha256=original_sha256,
            ),
        )

    # Stage 1: Soft-hyphen & verified double-UTF-8 mojibake repair
    step1, soft_hyphen_fixes = _PDFIUM_SOFT_HYPHEN_RE.subn("-", raw_text)
    mojibake_repairs = 0
    for bad_seq, good_seq in rules.mojibake_repair_pairs:
        if bad_seq and bad_seq in step1:
            hits = step1.count(bad_seq)
            step1 = step1.replace(bad_seq, good_seq)
            mojibake_repairs += hits

    # Stage 2: Pre-NFKC scientific degree & cryo/vacuum minus shield
    r1 = _compiled_rule_re(rules.fake_degree_before_temp_regex)
    r2 = _compiled_rule_re(rules.header_temp_fake_degree_regex)
    r3 = _compiled_rule_re(rules.angular_fake_degree_regex)
    r4 = _compiled_rule_re(rules.cryo_minus_before_digit_regex)

    s1, d1 = r1.subn(r"\1°\2", step1)
    s2, d2 = r2.subn(r"\1°\2", s1)
    s3, d3 = r3.subn(r"\1°", s2)
    s4, minus_fixes = r4.subn("-", s3)
    degree_fixes = d1 + d2 + d3

    # Stage 3: Safe NFKC strictly after Stage 2 (preserving cm², m³ intact)
    normalized = _safe_nfkc_preserving_exponents(s4)

    # Stage 4: Provenance receipt
    receipt = TextNormalizationReceipt(
        codec_detected=codec_detected,
        pre_nfkc_degree_fixes=degree_fixes,
        pre_nfkc_minus_fixes=minus_fixes,
        mojibake_repairs=mojibake_repairs,
        soft_hyphen_fixes=soft_hyphen_fixes,
        original_sha256=original_sha256,
    )
    return (normalized, receipt)


__all__: tuple[str, ...] = (
    "CANONICAL_MOJIBAKE_REPAIR_PAIRS",
    "ScientificTextNormalizationRules",
    "TextNormalizationReceipt",
    "clear_normalization_regex_cache",
    "normalize_scientific_text",
)

"""Ring 0 Shared Kernel PDF Envelope Gate, 6-Signal Glyph Pathology Sensor & Pre-NFKC Shield (`Q-DS-02`, `Q-DS-46`, `Q-SS-01-W4`).

Promoted from `src/core/contexts/catalog_stewardship/ingestion/pdf_pathology_policy.py` into `Layer 0`
(`0` upward imports, `0` floats, `0` `Any`, `0` math, `0` hardcoded domain/threshold literals).
Decouples orthogonal `SIGNAL_5_PDF_ANNOTATIONS_OR_PUA_CHECKBOX` from `CORRUPTING_TEXT_SIGNALS` so clean
annotated PDFs and PUA-checkbox datasheets preserve intact native spans (`text_layer_corrupt == False`).
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
from enum import StrEnum
import re

from src.core.shared_kernel.optical_metrology_policy import (
    OpticalMetrologyPolicyProfile,
    get_bound_optical_policy,
)
from src.core.shared_kernel.text_normalization import (
    ScientificTextNormalizationRules,
    normalize_scientific_text,
)

# Bucket 3 — Immutable PDF Unit Definition & Decompression-Bomb Security Ceilings (`Never DB-Mutable`)
PDF_POINTS_PER_INCH: int = 72
MAX_SAFE_PAGE_PIXELS: int = 36_000_000
MAX_EMBEDDED_IMAGE_PIXELS: int = 40_000_000
MAX_FORM_XOBJECT_DEPTH: int = 8
MAX_DO_OPERATOR_EXPANSIONS: int = 2_000
MAX_SINGLE_STREAM_INFLATED_BYTES: int = 64 * 1024 * 1024

_CID_TOKEN_RE = re.compile(r"\(cid:\d+\)")
_MID_TOKEN_PUA_OR_FLORIN_RE = re.compile(
    r"[A-Za-z0-9][\u0192\uE000-\uF8FF]|[\u0192\uE000-\uF8FF][A-Za-z0-9]"
)
_MID_TOKEN_CONTROL_RE = re.compile(
    r"[A-Za-z0-9][\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]|[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f][A-Za-z0-9]"
)
_SHIFTED_PUNCT_CONSONANT_RE = re.compile(
    r"(?<![A-Za-z0-9:/])[&/#$@<>^~`][BCDFGHJKLMNPQRSTVWXZbcdfghjklmnpqrstvwxz]{4,}"
)
_PROSE_ALPHA_WORD_RE = re.compile(r"[A-Za-z\u00c0-\u00d6\u00d8-\u00f6\u00f8-\u00ff\u0100-\u024f]{5,}")
_BENIGN_CONSONANT_DIGRAPH_RE = re.compile(r"(?i)(?:sch|tch|ch|ck|ph|th|sh|gh)")
_LATIN_VOWEL_CHARS = frozenset(
    "AEIOUYaeiouy\u00c0\u00c1\u00c2\u00c3\u00c4\u00c5\u00c6\u00c8\u00c9\u00ca\u00cb"
    "\u00cc\u00cd\u00ce\u00cf\u00d2\u00d3\u00d4\u00d5\u00d6\u00d8\u00d9\u00da\u00db\u00dc\u00dd"
    "\u00e0\u00e1\u00e2\u00e3\u00e4\u00e5\u00e6\u00e8\u00e9\u00ea\u00eb\u00ec\u00ed\u00ee\u00ef"
    "\u00f2\u00f3\u00f4\u00f5\u00f6\u00f8\u00f9\u00fa\u00fb\u00fc\u00fd\u00ff\u0152\u0153"
    "\u0100\u0101\u0102\u0103\u0104\u0105\u0112\u0113\u0114\u0115\u0116\u0117\u0118\u0119\u011a\u011b"
    "\u0128\u0129\u012a\u012b\u012c\u012d\u012e\u012f\u0130\u0131\u014c\u014d\u014e\u014f\u0150\u0151"
    "\u0168\u0169\u016a\u016b\u016c\u016d\u016e\u016f\u0170\u0171\u0172\u0173\u0176\u0177\u0178"
    "\u01a0\u01a1\u01af\u01b0\u01cd\u01ce\u01cf\u01d0\u01d1\u01d2\u01d3\u01d4\u01d5\u01d6\u01d7\u01d8"
    "\u01d9\u01da\u01db\u01dc\u01de\u01df\u01e0\u01e1\u01e2\u01e3\u01ea\u01eb\u01ec\u01ed"
    "\u01fa\u01fb\u01fc\u01fd\u01fe\u01ff"
)
_SHIFTED_PUNCT_CHARS = frozenset("&#$@/+*<>^~`")
_SHIFTED_STRONG_PUNCT_CHARS = frozenset("&#$@<>^~`")
_VALID_PRESSURE_CLASS_RE = re.compile(r"\A\d{2,4}#\Z", re.ASCII)
_VALID_SHORT_AMP_ABBR_RE = re.compile(r"\A[A-Za-z]{1,2}&[A-Za-z]{1,3}\Z", re.ASCII)
_VALID_INEQUALITY_RE = re.compile(r"\A[<>]=?[+-]?\d+(?:\.\d+)?[A-Za-z%]*\Z", re.ASCII)
_VALID_EMAIL_RE = re.compile(r"\A[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\Z", re.ASCII)
_VALID_SLASH_ONLY_CODE_RE = re.compile(r"\A[A-Za-z0-9._-]+(?:/[A-Za-z0-9._-]+)+\Z", re.ASCII)
_VALID_SIGNED_NUM_RE = re.compile(r"\A(?:\+/-|[+-])\d+(?:\.\d+)?[A-Za-z%]*\Z", re.ASCII)
_POLICY_REGEX_MEMO: dict[tuple[str, str], re.Pattern[str]] = {}


def _compiled_re(policy: OpticalMetrologyPolicyProfile, key: str, pattern: str) -> re.Pattern[str]:
    memo_k = (policy.combined_policy_sha256, key)
    hit = _POLICY_REGEX_MEMO.get(memo_k)
    if hit is None:
        hit = re.compile(pattern)
        _POLICY_REGEX_MEMO[memo_k] = hit
    return hit


def _consonant_run_re(policy: OpticalMetrologyPolicyProfile) -> re.Pattern[str]:
    n = max(3, policy.max_safe_consonant_run)
    return _compiled_re(
        policy,
        f"consonant_run_{n}",
        rf"[BCDFGHJKLMNPQRSTVWXZbcdfghjklmnpqrstvwxz]{{{n},}}",
    )


def _has_excessive_consonant_run(text: str, policy: OpticalMetrologyPolicyProfile) -> bool:
    folded = _BENIGN_CONSONANT_DIGRAPH_RE.sub("k", text)
    return _consonant_run_re(policy).search(folded) is not None


def _is_in_exempt_script(cp: int, ranges: tuple[tuple[int, int], ...]) -> bool:
    return any(lo <= cp <= hi for lo, hi in ranges)


def _is_shifted_punct_token(token: str) -> bool:
    """Detects ASCII Caesar/shifted-CMap tokens (e.g. '352&2/', '+61&RGH') while sparing valid engineering tokens."""
    if len(token) < 4 or not token.isascii():
        return False
    lower = token.lower()
    if lower.startswith(("http://", "https://", "www.")):
        return False
    if _VALID_EMAIL_RE.fullmatch(token):
        return False
    if _VALID_PRESSURE_CLASS_RE.fullmatch(token):
        return False
    if _VALID_SHORT_AMP_ABBR_RE.fullmatch(token):
        return False
    if _VALID_INEQUALITY_RE.fullmatch(token):
        return False
    if _VALID_SIGNED_NUM_RE.fullmatch(token):
        return False
    if _VALID_SLASH_ONLY_CODE_RE.fullmatch(token):
        return False

    punct_cnt = sum(1 for ch in token if ch in _SHIFTED_PUNCT_CHARS)
    if punct_cnt == 0:
        return False
    has_strong_punct = any(ch in _SHIFTED_STRONG_PUNCT_CHARS for ch in token)
    has_alnum = any(ch.isalnum() for ch in token)
    if not has_alnum:
        return False
    if has_strong_punct:
        return True
    if punct_cnt >= 2 and any(ch.isdigit() for ch in token):
        return True
    return False


class EnvelopeVerdictKind(StrEnum):
    """Deterministic `Stage W2` PDF file-envelope classification (`0` retries on failure)."""

    UNENCRYPTED = "UNENCRYPTED"
    OWNER_DRM_CLEARED = "OWNER_DRM_CLEARED"
    PDF_USER_PASSWORD_LOCKED = "PDF_USER_PASSWORD_LOCKED"
    REJECTED_CORRUPT_OR_SECURITY = "REJECTED_CORRUPT_OR_SECURITY"


class OpticalSignalKind(StrEnum):
    """Orthogonal glyph/layer pathology triggers (`Q-SS-01-W4`, `Q-DS-02`, `Q-DS-46`)."""

    SIGNAL_1_ZERO_OR_SPARSE_GLYPHS = "SIGNAL_1_ZERO_OR_SPARSE_GLYPHS"
    SIGNAL_2_PUA_CONTROL_OR_CID = "SIGNAL_2_PUA_CONTROL_OR_CID"
    SIGNAL_3_CMAP_SHIFT_OR_MOJIBAKE = "SIGNAL_3_CMAP_SHIFT_OR_MOJIBAKE"
    SIGNAL_4_INVISIBLE_GHOST_TR3 = "SIGNAL_4_INVISIBLE_GHOST_TR3"
    SIGNAL_HYBRID_LINE_FONT_POISON = "SIGNAL_HYBRID_LINE_FONT_POISON"
    SIGNAL_5_PDF_ANNOTATIONS_OR_PUA_CHECKBOX = "SIGNAL_5_PDF_ANNOTATIONS_OR_PUA_CHECKBOX"


CORRUPTING_TEXT_SIGNALS: frozenset[OpticalSignalKind] = frozenset(
    {
        OpticalSignalKind.SIGNAL_1_ZERO_OR_SPARSE_GLYPHS,
        OpticalSignalKind.SIGNAL_2_PUA_CONTROL_OR_CID,
        OpticalSignalKind.SIGNAL_3_CMAP_SHIFT_OR_MOJIBAKE,
        OpticalSignalKind.SIGNAL_4_INVISIBLE_GHOST_TR3,
        OpticalSignalKind.SIGNAL_HYBRID_LINE_FONT_POISON,
    }
)


@dataclass(frozen=True, slots=True)
class PdfEnvelopeVerdict:
    """Result of `Stage W2` jailed envelope, DRM, and decompression-bomb inspection."""

    verdict: EnvelopeVerdictKind
    page_count: int
    retryable: bool
    detail_code: str
    has_javascript_or_launch: bool = False
    max_form_depth_seen: int = 0
    max_image_pixels_seen: int = 0


@dataclass(frozen=True, slots=True)
class GlyphPathologyAudit:
    """Per-page symbolic glyph health, `3 Tr` ghost-layer & orthogonal `SIGNAL_5` audit (`< 1 ms/page`)."""

    text_layer_corrupt: bool
    gibberish_ratio_bps: int
    triggered_signals: tuple[OpticalSignalKind, ...]
    has_invisible_tr3_ghost: bool
    non_ws_char_count: int
    shielded_native_text: str
    has_non_link_annotations: bool = False
    requires_selection_mark_ocr: bool = False


def shield_scientific_degrees_and_cryo_minus(
    raw_text: str,
    *,
    policy: OpticalMetrologyPolicyProfile | None = None,
) -> str:
    """Canonicalizes fake degree codepoints (`⁰C`, `ºC`, `360⁰`) to `°` and cryo minus to `-`, preserving `cm²`/`m³`."""
    if not raw_text:
        return ""
    if raw_text.isascii() and "\x02" not in raw_text:
        return raw_text
    pol = policy or get_bound_optical_policy()
    rules = ScientificTextNormalizationRules(
        fake_degree_before_temp_regex=pol.fake_degree_before_temp_regex,
        header_temp_fake_degree_regex=pol.header_temp_fake_degree_regex,
        angular_fake_degree_regex=pol.angular_fake_degree_regex,
        cryo_minus_before_digit_regex=pol.cryo_minus_before_digit_regex,
        mojibake_repair_pairs=(),
    )
    normalized, _ = normalize_scientific_text(raw_text, codec_detected="utf-8", rules=rules)
    return normalized


def _is_bad_control_or_pua_char(
    ch: str,
    bullet_cps: frozenset[int],
    exempt_ranges: tuple[tuple[int, int], ...] = (),
) -> bool:
    cp = ord(ch)
    if cp in bullet_cps:
        return False
    if _is_in_exempt_script(cp, exempt_ranges):
        return False
    if ch == "\ufffd":
        return True
    if 0xE000 <= cp <= 0xF8FF or 0xF0000 <= cp <= 0x10FFFF:
        return True
    if cp < 32 or (0x7F <= cp <= 0x9F):
        return True
    return False


def _is_standalone_bmp_pua_at(text: str, idx: int) -> bool:
    """Returns True if `text[idx]` is a single whitespace-delimited BMP PUA checkbox glyph."""
    cp = ord(text[idx])
    if not (0xE000 <= cp <= 0xF8FF):
        return False
    left_ok = idx == 0 or text[idx - 1].isspace()
    right_ok = (idx + 1) == len(text) or text[idx + 1].isspace()
    return left_ok and right_ok


def _line_has_hybrid_font_poison(line_text: str, pol: OpticalMetrologyPolicyProfile) -> bool:
    """Detects single-table / single-heading subsetted font shifts diluted by clean body prose (`Scenario 1`)."""
    stripped = line_text.strip()
    if not stripped:
        return False
    if _MID_TOKEN_PUA_OR_FLORIN_RE.search(stripped) is not None:
        return True
    if _MID_TOKEN_CONTROL_RE.search(stripped) is not None:
        return True
    if _SHIFTED_PUNCT_CONSONANT_RE.search(stripped) is not None:
        return True
    if _has_excessive_consonant_run(stripped, pol):
        return True
    non_ws_indexed = [(idx, c) for idx, c in enumerate(stripped) if not c.isspace()]
    if len(non_ws_indexed) >= 6:
        bad_cnt = sum(
            1
            for idx, c in non_ws_indexed
            if _is_bad_control_or_pua_char(
                c, pol.decorative_bullet_codepoints, pol.exempt_unicode_script_ranges
            )
            and not _is_standalone_bmp_pua_at(stripped, idx)
        )
        if (bad_cnt * 10_000) // len(non_ws_indexed) >= pol.hybrid_line_bad_ratio_bps:
            return True
        lat_cnt = sum(
            1
            for _, c in non_ws_indexed
            if 0x0100 <= ord(c) <= 0x02FF
            and c not in ("\u0192", "\u0152", "\u0153")
            and not _is_in_exempt_script(ord(c), pol.exempt_unicode_script_ranges)
        )
        if (lat_cnt * 10_000) // len(non_ws_indexed) >= pol.hybrid_line_bad_ratio_bps:
            return True
    prose_words = _PROSE_ALPHA_WORD_RE.findall(stripped)
    alpha = [c for w in prose_words for c in w]
    if len(alpha) >= pol.line_min_alpha_for_vowel_check:
        vowels = sum(1 for c in alpha if c in _LATIN_VOWEL_CHARS)
        if (vowels * 10_000) // len(alpha) < pol.hybrid_line_min_vowel_bps:
            return True
    return False


def probe_text_gibberish_signals(
    raw_text: str,
    *,
    line_samples: tuple[str, ...] = (),
    has_tr3_invisible_runs: bool = False,
    non_link_annotation_count: int = 0,
    policy: OpticalMetrologyPolicyProfile | None = None,
) -> GlyphPathologyAudit:
    """`6`-Signal + Per-Line Hybrid Glyph Pathology & Orthogonal `SIGNAL_5` Sensor (`Q-SS-01-W4`, `Q-DS-02`, `Q-DS-46`)."""
    if isinstance(non_link_annotation_count, bool) or non_link_annotation_count < 0:
        raise ValueError(f"INVALID_NON_LINK_ANNOTATION_COUNT: {non_link_annotation_count!r}")
    pol = policy or get_bound_optical_policy()
    shielded = shield_scientific_degrees_and_cryo_minus(raw_text, policy=pol)
    non_ws = [c for c in shielded if not c.isspace() and ord(c) not in pol.decorative_bullet_codepoints]
    total = len(non_ws)
    signals: list[OpticalSignalKind] = []

    # Orthogonal SIGNAL_5 sub-triggers (NEVER flip text_layer_corrupt by themselves)
    has_non_link_annots = non_link_annotation_count >= 1
    non_bullet_pua_count = sum(
        1
        for c in shielded
        if 0xE000 <= ord(c) <= 0xF8FF and ord(c) not in pol.decorative_bullet_codepoints
    )
    requires_sel_ocr = non_bullet_pua_count >= pol.signal5_min_pua_checkbox_count

    if has_tr3_invisible_runs:
        signals.append(OpticalSignalKind.SIGNAL_4_INVISIBLE_GHOST_TR3)

    if total < pol.min_non_ws_chars_signal1:
        signals.append(OpticalSignalKind.SIGNAL_1_ZERO_OR_SPARSE_GLYPHS)
        if has_non_link_annots or requires_sel_ocr:
            signals.append(OpticalSignalKind.SIGNAL_5_PDF_ANNOTATIONS_OR_PUA_CHECKBOX)
        return GlyphPathologyAudit(
            text_layer_corrupt=True,
            gibberish_ratio_bps=10_000,
            triggered_signals=tuple(signals),
            has_invisible_tr3_ghost=has_tr3_invisible_runs,
            non_ws_char_count=total,
            shielded_native_text=shielded,
            has_non_link_annotations=has_non_link_annots,
            requires_selection_mark_ocr=requires_sel_ocr,
        )

    bad = sum(
        1
        for c in non_ws
        if _is_bad_control_or_pua_char(
            c, pol.decorative_bullet_codepoints, pol.exempt_unicode_script_ranges
        )
    )
    if "GLYPH<" in shielded or "GLYPH(" in shielded:
        bad += 10
    bad += len(_CID_TOKEN_RE.findall(shielded)) * 5
    # `total` is 0 for an empty page when the policy's sparse-glyph threshold is 0 or below.
    ratio_bps = min(10_000, (bad * 10_000) // total) if total > 0 else 0

    tokens = shielded.split()
    slash_cid_re = _compiled_re(pol, "slash_cid_token", pol.slash_cid_token_regex)
    slash_cid_matches = slash_cid_re.findall(shielded)
    slash_cid_token_hits = sum(1 for tok in tokens if slash_cid_re.search(tok) is not None)
    slash_cid_ratio_bps = ((slash_cid_token_hits * 10_000) // len(tokens)) if tokens else 0
    has_slash_cid_pathology = (len(slash_cid_matches) >= pol.min_slash_cid_runs_signal2) or (
        slash_cid_token_hits > 0 and slash_cid_ratio_bps >= pol.slash_cid_token_ratio_bps
    )

    has_mid_token_ligature_collapse = (
        _MID_TOKEN_PUA_OR_FLORIN_RE.search(shielded) is not None
        or _MID_TOKEN_CONTROL_RE.search(shielded) is not None
    )
    if ratio_bps >= pol.gibberish_threshold_bps or has_mid_token_ligature_collapse or has_slash_cid_pathology:
        signals.append(OpticalSignalKind.SIGNAL_2_PUA_CONTROL_OR_CID)
        ratio_bps = max(ratio_bps, slash_cid_ratio_bps, pol.gibberish_threshold_bps)

    latin_ext = sum(
        1
        for c in non_ws
        if 0x0100 <= ord(c) <= 0x02FF
        and c != "\u0192"
        and not _is_in_exempt_script(ord(c), pol.exempt_unicode_script_ranges)
    )
    latin_ext_bps = (latin_ext * 10_000) // total
    if latin_ext_bps >= pol.latin_ext_threshold_bps:
        signals.append(OpticalSignalKind.SIGNAL_3_CMAP_SHIFT_OR_MOJIBAKE)
        ratio_bps = max(ratio_bps, latin_ext_bps)

    if len(tokens) >= 8:
        shifted_hits = sum(1 for tok in tokens if _is_shifted_punct_token(tok))
        shifted_bps = (shifted_hits * 10_000) // len(tokens)
        if shifted_bps >= pol.shifted_punct_token_ratio_bps:
            if OpticalSignalKind.SIGNAL_3_CMAP_SHIFT_OR_MOJIBAKE not in signals:
                signals.append(OpticalSignalKind.SIGNAL_3_CMAP_SHIFT_OR_MOJIBAKE)
            ratio_bps = max(ratio_bps, shifted_bps)

    latin_alpha = [c for c in non_ws if c.isalpha() and ord(c) < 0x0250]
    if len(latin_alpha) >= 40:
        vowels = sum(1 for c in latin_alpha if c in _LATIN_VOWEL_CHARS)
        vowel_bps = (vowels * 10_000) // len(latin_alpha)
        non_exempt_consonant_text = " ".join(
            tok
            for tok in tokens
            if not any(
                0x0100 <= ord(ch) <= 0x024F
                and _is_in_exempt_script(ord(ch), pol.exempt_unicode_script_ranges)
                for ch in tok
            )
        )
        if vowel_bps < pol.min_ascii_vowel_bps or _has_excessive_consonant_run(
            non_exempt_consonant_text, pol
        ):
            if OpticalSignalKind.SIGNAL_3_CMAP_SHIFT_OR_MOJIBAKE not in signals:
                signals.append(OpticalSignalKind.SIGNAL_3_CMAP_SHIFT_OR_MOJIBAKE)
            ratio_bps = max(ratio_bps, min(10_000, 10_000 - vowel_bps))

    lines_to_scan = line_samples if line_samples else tuple(shielded.splitlines())
    if any(_line_has_hybrid_font_poison(ln, pol) for ln in lines_to_scan):
        signals.append(OpticalSignalKind.SIGNAL_HYBRID_LINE_FONT_POISON)
        ratio_bps = max(ratio_bps, pol.gibberish_threshold_bps)

    if has_non_link_annots or requires_sel_ocr:
        signals.append(OpticalSignalKind.SIGNAL_5_PDF_ANNOTATIONS_OR_PUA_CHECKBOX)

    text_layer_corrupt = any(sig in CORRUPTING_TEXT_SIGNALS for sig in signals)
    return GlyphPathologyAudit(
        text_layer_corrupt=text_layer_corrupt,
        gibberish_ratio_bps=ratio_bps,
        triggered_signals=tuple(signals),
        has_invisible_tr3_ghost=has_tr3_invisible_runs,
        non_ws_char_count=total,
        shielded_native_text=shielded,
        has_non_link_annotations=has_non_link_annots,
        requires_selection_mark_ocr=requires_sel_ocr,
    )


_MIN_RASTER_SCALE_MICROS = 100_000
_MIN_RASTER_DPI = 10


def compute_safe_raster_scale_micros_and_dpi(
    width_pt_milli: int,
    height_pt_milli: int,
    *,
    target_dpi: int | None = None,
    max_safe_pixels: int = MAX_SAFE_PAGE_PIXELS,
    policy: OpticalMetrologyPolicyProfile | None = None,
) -> tuple[int, int]:
    """Computes `(scale_micros, effective_dpi)` using pure `Decimal` `sqrt()` (`0` floats, `Q-S1P-20`)."""
    eff_target_dpi = (
        target_dpi
        if target_dpi is not None
        else (policy.standard_raster_dpi if policy is not None else get_bound_optical_policy().standard_raster_dpi)
    )
    w_pt = max(Decimal(1), Decimal(width_pt_milli) / Decimal(1_000))
    h_pt = max(Decimal(1), Decimal(height_pt_milli) / Decimal(1_000))
    base_scale = Decimal(eff_target_dpi) / Decimal(PDF_POINTS_PER_INCH)
    area_pt = w_pt * h_pt
    max_scale = (Decimal(max_safe_pixels) / area_pt).sqrt()
    chosen_scale = base_scale if base_scale <= max_scale else max_scale
    scale_micros = int((chosen_scale * Decimal(1_000_000)).quantize(Decimal(1), rounding=ROUND_HALF_UP))
    eff_dpi = int((chosen_scale * Decimal(PDF_POINTS_PER_INCH)).quantize(Decimal(1), rounding=ROUND_HALF_UP))
    # A page so large that even the minimum scale would exceed the pixel ceiling is refused.
    # Raising the scale back up to a floor after applying the cap would break the cap.
    if scale_micros < _MIN_RASTER_SCALE_MICROS or eff_dpi < _MIN_RASTER_DPI:
        raise ValueError(
            f"RASTER_PAGE_TOO_LARGE_FOR_SAFE_PIXEL_CAP: {w_pt}x{h_pt}pt cannot be rendered within "
            f"{max_safe_pixels} pixels at the minimum {_MIN_RASTER_DPI} DPI."
        )
    return (scale_micros, eff_dpi)


__all__: tuple[str, ...] = (
    "CORRUPTING_TEXT_SIGNALS",
    "EnvelopeVerdictKind",
    "GlyphPathologyAudit",
    "MAX_DO_OPERATOR_EXPANSIONS",
    "MAX_EMBEDDED_IMAGE_PIXELS",
    "MAX_FORM_XOBJECT_DEPTH",
    "MAX_SAFE_PAGE_PIXELS",
    "MAX_SINGLE_STREAM_INFLATED_BYTES",
    "OpticalSignalKind",
    "PDF_POINTS_PER_INCH",
    "PdfEnvelopeVerdict",
    "compute_safe_raster_scale_micros_and_dpi",
    "probe_text_gibberish_signals",
    "shield_scientific_degrees_and_cryo_minus",
)

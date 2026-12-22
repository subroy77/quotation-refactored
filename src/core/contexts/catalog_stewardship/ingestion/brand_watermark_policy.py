from __future__ import annotations

import re
import unicodedata

from src.core.shared_kernel.spatial import BPS_MAX, NormalizedBBoxBps
from src.core.shared_kernel.supply.supply_cover_noise_contracts import (
    LOGO_ONLY_AMBER_CLAMP_BPS,
    MAX_DISPLAY_TITLE_CHARS,
    MIN_CLEAN_TITLE_CHARS,
    UNIVERSAL_SECTION_HEADING_DENY_PHRASES,
    CorpusCoverFrequencySnapshot,
    CorpusIdfCorroboratorKind,
    CoverAnchorCandidate,
    CoverNoiseDiagnosticCode,
    CoverTitleResolutionResult,
    SuppressedCoverCandidate,
    TenantCoverNoisePolicy,
    WatermarkSuppressionReason,
)

_TRADEMARK_SYMBOLS_RE = re.compile(r"[\u00ae\u2122\u00a9]+")
_MULTI_SPACE_RE = re.compile(r"[ \t\r\n\xa0]+")
_EDGE_PUNCT_RE = re.compile(r"^[\s\-:\u2013\u2014|/.,;!?*'\"`()]+|[\s\-:\u2013\u2014|/.,;!?*'\"`()]+$")
_LEADING_CHAPTER_NUM_RE = re.compile(r"^\d+(?:\.\d+)*\s*[.)]?\s+")
_PREFIX_SEP_CHARS: frozenset[str] = frozenset({" ", "-", ":", "\u2013", "\u2014", "|", "/", "\t"})
_POSSESSIVE_SUFFIX_RE = re.compile(r"['\u2019]s$", re.IGNORECASE)
_ATTACHED_PREFIX_SEP_RE = re.compile(r"([\-:\u2013\u2014|/]+)")
_PURE_URL_LINE_RE = re.compile(r"(?:https?://|www\.)\S+")


def _fold_preserving_punct(raw: str) -> str:
    """NFKC + casefold + trademark/space folding preserving internal & trailing punctuation."""
    nfkc = unicodedata.normalize("NFKC", raw or "")
    no_tm = _TRADEMARK_SYMBOLS_RE.sub("", nfkc).casefold()
    return _MULTI_SPACE_RE.sub(" ", no_tm).strip()


def normalize_cover_line(raw: str) -> str:
    """Canonical NFKC + casefold + trademark/edge-punctuation normalization (0 locale drift)."""
    collapsed = _fold_preserving_punct(raw)
    return _EDGE_PUNCT_RE.sub("", collapsed).strip()


def normalize_section_heading(raw: str) -> str:
    """Normalizes a candidate heading while stripping optional chapter numbers & trailing colons."""
    base = normalize_cover_line(raw)
    without_num = _LEADING_CHAPTER_NUM_RE.sub("", base).strip()
    return without_num.rstrip(":").strip()


def _compile_legal_or_url_marker_pattern(raw_marker: str) -> re.Pattern[str] | None:
    """Compiles a punctuation-preserving token-boundary regex (`inc.` never matches `inch`/`pinch`)."""
    folded = _fold_preserving_punct(raw_marker)
    if not folded:
        return None
    if folded in ("www.", "http://", "https://"):
        return re.compile(r"(?<![a-z0-9_])" + re.escape(folded))
    if folded == "http":
        return re.compile(r"(?<![a-z0-9_])https?://")
    if folded.endswith("."):
        stem = folded[:-1].strip()
        if not stem:
            return None
        return re.compile(r"(?<![a-z0-9_])" + re.escape(stem) + r"\.?(?![a-z0-9_])")
    return re.compile(r"(?<![a-z0-9_])" + re.escape(folded) + r"(?![a-z0-9_])")


def _contains_legal_or_url_marker(
    raw_line: str,
    marker_patterns: tuple[re.Pattern[str], ...],
) -> bool:
    """Token-boundary legal/URL corroborator immune to bare-substring collisions."""
    folded = _fold_preserving_punct(raw_line)
    if not folded:
        return False
    return any(pat.search(folded) is not None for pat in marker_patterns)


def _is_exact_legal_or_url_marker(
    raw_line: str,
    exact_norm_markers: frozenset[str],
) -> bool:
    """Matches standalone corporate/cert labels or pure URL lines without substring collisions."""
    folded = _fold_preserving_punct(raw_line)
    if not folded:
        return False
    if _PURE_URL_LINE_RE.fullmatch(folded) is not None:
        return True
    return normalize_cover_line(raw_line) in exact_norm_markers


def is_damerau_levenshtein_le_1(
    candidate: str,
    target: str,
    *,
    min_token_len: int = 6,
) -> bool:
    """Exact O(L) Optimal String Alignment (Damerau-Levenshtein <= 1) over normalized strings.

    Returns True for exact match, 1 substitution, 1 insertion/deletion, or 1 adjacent
    transposition. Strictly returns False for distinct strings when min(len) < min_token_len
    so 2-5-char model codes (`AB`, `XY`, `M10`, `M20`, `S100A`) never fuzzy-collide.
    """
    if candidate == target:
        return True
    len_a = len(candidate)
    len_b = len(target)
    if min(len_a, len_b) < min_token_len:
        return False
    diff = len_a - len_b
    if diff < -1 or diff > 1:
        return False
    if diff == 0:
        for i in range(len_a):
            if candidate[i] != target[i]:
                if candidate[i + 1 :] == target[i + 1 :]:
                    return True
                return (
                    i + 1 < len_a
                    and candidate[i] == target[i + 1]
                    and candidate[i + 1] == target[i]
                    and candidate[i + 2 :] == target[i + 2 :]
                )
        return True
    shorter, longer = (candidate, target) if len_a < len_b else (target, candidate)
    for i in range(len(shorter)):
        if shorter[i] != longer[i]:
            return shorter[i:] == longer[i + 1 :]
    return True


def is_in_peripheral_margin_band(
    bbox: NormalizedBBoxBps,
    policy: TenantCoverNoisePolicy,
) -> CorpusIdfCorroboratorKind | None:
    """Full-span upright containment check (ARB-S1-06): immune to tall body-block misfires."""
    if bbox.y1_bps <= policy.top_margin_y_max_bps:
        return CorpusIdfCorroboratorKind.PERIPHERAL_TOP_MARGIN
    if bbox.y0_bps >= policy.bottom_margin_y_min_bps:
        return CorpusIdfCorroboratorKind.PERIPHERAL_BOTTOM_MARGIN
    return None


def is_corpus_idf_frequent(
    *,
    doc_freq: int,
    total_distinct_family_artifacts: int,
    policy: TenantCoverNoisePolicy,
) -> bool:
    """Ceiling-exact pure-integer IDF predicate (0 binary floats, 0 math.ceil)."""
    return (
        total_distinct_family_artifacts >= policy.idf_min_corpus_artifacts
        and doc_freq >= policy.idf_min_doc_freq_abs
        and (doc_freq * BPS_MAX >= policy.idf_min_doc_freq_bps * total_distinct_family_artifacts)
    )


def _matches_brand_head(
    head_raw: str,
    *,
    brand: str,
    policy: TenantCoverNoisePolicy,
) -> bool:
    """Checks exact or 1-edit brand prefix match after stripping trailing possessive `'s` / `’s`."""
    head_clean = _POSSESSIVE_SUFFIX_RE.sub("", head_raw.strip())
    head_norm = normalize_cover_line(head_clean)
    if not head_norm:
        return False
    if head_norm == brand:
        return True
    return policy.fuzzy_max_edit_distance == 1 and is_damerau_levenshtein_le_1(
        head_norm,
        brand,
        min_token_len=policy.fuzzy_min_token_len,
    )


def _strip_leading_brand_prefix(
    raw_line: str,
    *,
    normalized_brand_phrases: tuple[str, ...],
    policy: TenantCoverNoisePolicy,
) -> tuple[str, bool]:
    """Strips a leading declared brand wordmark (exact, possessive, 1-edit len>=6, or sep-attached)."""
    working = _MULTI_SPACE_RE.sub(" ", unicodedata.normalize("NFKC", raw_line).strip())
    if not working:
        return ("", False)
    tokens = working.split(" ")
    ordered_brands = sorted(normalized_brand_phrases, key=len, reverse=True)
    for brand in ordered_brands:
        brand_words = brand.split(" ")
        k = len(brand_words)
        if len(tokens) > k and _matches_brand_head(
            " ".join(tokens[:k]),
            brand=brand,
            policy=policy,
        ):
            remainder = " ".join(tokens[k:]).lstrip("".join(_PREFIX_SEP_CHARS))
            return (remainder.strip(), True)
        if len(tokens) >= k:
            split_parts = _ATTACHED_PREFIX_SEP_RE.split(tokens[k - 1], maxsplit=1)
            if len(split_parts) == 3 and split_parts[0] and split_parts[2]:
                attached_head = " ".join((*tokens[: k - 1], split_parts[0]))
                if _matches_brand_head(attached_head, brand=brand, policy=policy):
                    tail_tokens = (split_parts[2], *tokens[k:])
                    remainder = " ".join(tail_tokens).lstrip("".join(_PREFIX_SEP_CHARS))
                    return (remainder.strip(), True)
    return (working, False)


def resolve_cover_title(
    *,
    page1_candidates: tuple[CoverAnchorCandidate, ...],
    policy: TenantCoverNoisePolicy,
    corpus_freq: CorpusCoverFrequencySnapshot,
) -> CoverTitleResolutionResult:
    """Deterministic 6-step page-1 cover title resolver (`0` I/O, `0` floats, Cache-Erase pure)."""
    p1_sorted = sorted(
        (c for c in page1_candidates if c.page_number == 1 and c.raw_line_text.strip()),
        key=lambda c: (c.block_lexorank, c.bbox_bps.y0_bps, c.bbox_bps.x0_bps, c.anchor_id),
    )

    norm_brands = tuple(
        b for b in (normalize_cover_line(p) for p in policy.brand_watermark_stop_phrases) if b
    )
    norm_brand_set = frozenset(norm_brands)
    exact_legal_norm_set = frozenset(
        m for m in (normalize_cover_line(p) for p in policy.legal_and_url_markers) if m
    )
    legal_marker_patterns = tuple(
        pat
        for pat in (_compile_legal_or_url_marker_pattern(p) for p in policy.legal_and_url_markers)
        if pat is not None
    )
    section_deny_set = frozenset(
        UNIVERSAL_SECTION_HEADING_DENY_PHRASES
    ) | frozenset(
        h
        for h in (
            normalize_section_heading(p) for p in policy.cover_section_heading_deny_phrases
        )
        if h
    )
    freq_index = {st.normalized_line: st for st in corpus_freq.line_stats}

    skipped: list[SuppressedCoverCandidate] = []

    for cand in p1_sorted:
        verbatim = _MULTI_SPACE_RE.sub(" ", cand.raw_line_text).strip()
        norm_line = normalize_cover_line(verbatim)
        if not norm_line:
            continue

        # Step 1: Universal + tenant Band-B section-heading deny-set (full-line normalized match)
        if normalize_section_heading(verbatim) in section_deny_set:
            skipped.append(
                SuppressedCoverCandidate(
                    anchor_id=cand.anchor_id,
                    verbatim_line=verbatim[:MAX_DISPLAY_TITLE_CHARS],
                    reason=WatermarkSuppressionReason.BAND_B_SECTION_HEADING_DENY,
                )
            )
            continue

        # Step 2: Layer 1 — Exact Band-B brand/boilerplate stop-phrase or standalone legal/URL match
        if norm_line in norm_brand_set or _is_exact_legal_or_url_marker(
            verbatim,
            exact_legal_norm_set,
        ):
            skipped.append(
                SuppressedCoverCandidate(
                    anchor_id=cand.anchor_id,
                    verbatim_line=verbatim[:MAX_DISPLAY_TITLE_CHARS],
                    reason=WatermarkSuppressionReason.BAND_B_EXACT_BRAND_MATCH,
                )
            )
            continue

        # Step 3: Layer 2 — Bounded O(L) Damerau-Levenshtein <= 1 OCR variant (len >= 6)
        if policy.fuzzy_max_edit_distance == 1 and any(
            is_damerau_levenshtein_le_1(
                norm_line,
                brand,
                min_token_len=policy.fuzzy_min_token_len,
            )
            for brand in norm_brands
        ):
            skipped.append(
                SuppressedCoverCandidate(
                    anchor_id=cand.anchor_id,
                    verbatim_line=verbatim[:MAX_DISPLAY_TITLE_CHARS],
                    reason=WatermarkSuppressionReason.BAND_B_FUZZY_LEVENSHTEIN_1,
                )
            )
            continue

        # Step 4: Layer 3 — Statistically safe N >= 10 multi-signal corroborated Corpus-IDF
        stat = freq_index.get(norm_line)
        if stat is not None and is_corpus_idf_frequent(
            doc_freq=stat.doc_freq,
            total_distinct_family_artifacts=corpus_freq.total_distinct_family_artifacts,
            policy=policy,
        ):
            corroborator = is_in_peripheral_margin_band(cand.bbox_bps, policy)
            if corroborator is None and _contains_legal_or_url_marker(
                verbatim,
                legal_marker_patterns,
            ):
                corroborator = CorpusIdfCorroboratorKind.LEGAL_OR_URL_MARKER
            if corroborator is None and cand.appears_verbatim_on_subsequent_page:
                corroborator = CorpusIdfCorroboratorKind.MULTI_PAGE_RUNNING_REPETITION
            if corroborator is None and stat.distinct_root_categories >= 2:
                corroborator = CorpusIdfCorroboratorKind.MULTI_ROOT_CATEGORY_SPAN
            if corroborator is not None:
                skipped.append(
                    SuppressedCoverCandidate(
                        anchor_id=cand.anchor_id,
                        verbatim_line=verbatim[:MAX_DISPLAY_TITLE_CHARS],
                        reason=WatermarkSuppressionReason.CORROBORATED_CORPUS_IDF_WATERMARK,
                        corroborator=corroborator,
                    )
                )
                continue

        # Step 5: Leading brand-prefix stripping + fail-closed post-strip guard
        cleaned_title, stripped = _strip_leading_brand_prefix(
            verbatim,
            normalized_brand_phrases=norm_brands,
            policy=policy,
        )
        if stripped:
            post_norm = normalize_cover_line(cleaned_title)
            post_fuzzy_brand = policy.fuzzy_max_edit_distance == 1 and any(
                is_damerau_levenshtein_le_1(
                    post_norm,
                    brand,
                    min_token_len=policy.fuzzy_min_token_len,
                )
                for brand in norm_brands
            )
            if (
                len(post_norm) < MIN_CLEAN_TITLE_CHARS
                or normalize_section_heading(cleaned_title) in section_deny_set
                or post_norm in norm_brand_set
                or post_fuzzy_brand
                or _is_exact_legal_or_url_marker(cleaned_title, exact_legal_norm_set)
            ):
                skipped.append(
                    SuppressedCoverCandidate(
                        anchor_id=cand.anchor_id,
                        verbatim_line=verbatim[:MAX_DISPLAY_TITLE_CHARS],
                        reason=WatermarkSuppressionReason.BAND_B_EXACT_BRAND_MATCH,
                    )
                )
                continue

        if len(normalize_cover_line(cleaned_title)) < MIN_CLEAN_TITLE_CHARS:
            continue

        # Step 6: Surviving hero title with mandatory NormalizedBBoxBps grounding
        return CoverTitleResolutionResult(
            proposed_display_title=cleaned_title[:MAX_DISPLAY_TITLE_CHARS],
            verbatim_cover_title=verbatim[:MAX_DISPLAY_TITLE_CHARS],
            title_anchor_id=cand.anchor_id,
            title_anchor_page=cand.page_number,
            title_bbox_bps=cand.bbox_bps,
            brand_prefix_stripped=stripped,
            skipped_candidates=tuple(skipped),
            clamped_to_amber=False,
            max_allowed_confidence_bps=BPS_MAX,
            diagnostic_code=None,
        )

    # Logo-only cover (0 non-watermark page-1 survivors) -> mandatory Band-C AMBER <= 8800 clamp
    return CoverTitleResolutionResult(
        proposed_display_title=None,
        verbatim_cover_title=None,
        title_anchor_id=None,
        title_anchor_page=None,
        title_bbox_bps=None,
        brand_prefix_stripped=False,
        skipped_candidates=tuple(skipped),
        clamped_to_amber=True,
        max_allowed_confidence_bps=LOGO_ONLY_AMBER_CLAMP_BPS,
        diagnostic_code=CoverNoiseDiagnosticCode.C12_LOGO_ONLY_TITLE_REQUIRES_STEWARD,
    )

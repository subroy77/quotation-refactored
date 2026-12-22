from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Final

from src.core.shared_kernel.spatial import BPS_MAX, BPS_MIN, NormalizedBBoxBps
from src.core.shared_kernel.supply.supply_variability_contracts import (
    CoPrintDiscriminatorAxis,
    TranslationProvenanceKind,
)

# Band-C constitutional invariant: strictly immutable (aligned with
# corpus_triage_policy.OVERLAP_OR_SPLIT_AMBER_CAP_BPS and
# "amber_clamp_bps_override" in tenant_policy_plane.BAND_C_IMMUTABLE_KEYS).
LOGO_ONLY_AMBER_CLAMP_BPS: Final[int] = 8_800

DEFAULT_LEGAL_AND_URL_MARKERS: Final[tuple[str, ...]] = (
    "inc.",
    "ltd.",
    "pvt.",
    "llp",
    "gmbh",
    "www.",
    "http",
    "iso 9001",
)

# Universal Stratum-alpha cover section headings (matched strictly on full normalized
# line after stripping optional leading chapter numbering and trailing colons).
UNIVERSAL_SECTION_HEADING_DENY_PHRASES: Final[tuple[str, ...]] = (
    "construction & operation",
    "construction and operation",
    "introduction & working",
    "introduction and working",
    "salient features",
    "features",
    "specifications",
    "technical specifications",
    "technical data",
    "ordering information",
    "model identification",
    "how to order",
    "general description",
    "principle of operation",
    "dimensional details",
    "applications",
    "table of contents",
)

# Fail-closed Band-B policy validation bounds (enforced identically in __post_init__ & § 4.3 JSON Schema).
MIN_IDF_CORPUS_ARTIFACTS: Final[int] = 10
MAX_IDF_CORPUS_ARTIFACTS: Final[int] = 10_000
MIN_IDF_DOC_FREQ_ABS: Final[int] = 4
MIN_IDF_DOC_FREQ_BPS: Final[int] = 3_000
MAX_IDF_DOC_FREQ_BPS: Final[int] = 9_000
MIN_TOP_MARGIN_Y_MAX_BPS: Final[int] = 500
MAX_TOP_MARGIN_Y_MAX_BPS: Final[int] = 2_500
MIN_BOTTOM_MARGIN_Y_MIN_BPS: Final[int] = 7_500
MAX_BOTTOM_MARGIN_Y_MIN_BPS: Final[int] = 9_500
MIN_FUZZY_TOKEN_LEN: Final[int] = 6
MAX_FUZZY_TOKEN_LEN: Final[int] = 32
MAX_FUZZY_EDIT_DISTANCE: Final[int] = 1
MAX_POLICY_PHRASE_COUNT: Final[int] = 128
MAX_POLICY_PHRASE_CHARS: Final[int] = 160
MIN_CLEAN_TITLE_CHARS: Final[int] = 3
MAX_DISPLAY_TITLE_CHARS: Final[int] = 140


def _reject_bool_int(value: int, *, field_name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"COVER_NOISE_POLICY_INVALID_BOUNDS:{field_name}_NOT_STRICT_INT")
    return value


def _validate_phrase_tuple(phrases: tuple[str, ...], *, field_name: str) -> None:
    if not isinstance(phrases, tuple):
        raise ValueError(f"COVER_NOISE_POLICY_INVALID_BOUNDS:{field_name}_MUST_BE_TUPLE")
    if len(phrases) > MAX_POLICY_PHRASE_COUNT:
        raise ValueError(
            f"COVER_NOISE_POLICY_INVALID_BOUNDS:{field_name}_EXCEEDS_{MAX_POLICY_PHRASE_COUNT}"
        )
    for idx, raw in enumerate(phrases):
        if not isinstance(raw, str):
            raise ValueError(f"COVER_NOISE_POLICY_INVALID_BOUNDS:{field_name}[{idx}]_NOT_STR")
        cleaned = raw.strip()
        if not cleaned or len(cleaned) > MAX_POLICY_PHRASE_CHARS:
            raise ValueError(
                f"COVER_NOISE_POLICY_INVALID_BOUNDS:{field_name}[{idx}]_LEN_OUT_OF_RANGE"
            )


class WatermarkSuppressionReason(StrEnum):
    """Canonical single-owner watermark suppression reason (ARB-S1-02)."""

    BAND_B_EXACT_BRAND_MATCH = "BAND_B_EXACT_BRAND_MATCH"
    BAND_B_FUZZY_LEVENSHTEIN_1 = "BAND_B_FUZZY_LEVENSHTEIN_1"
    CORROBORATED_CORPUS_IDF_WATERMARK = "CORROBORATED_CORPUS_IDF_WATERMARK"
    BAND_B_SECTION_HEADING_DENY = "BAND_B_SECTION_HEADING_DENY"


class CorpusIdfCorroboratorKind(StrEnum):
    """Structural corroborator proving a corpus-frequent line is a watermark, not a hero title."""

    PERIPHERAL_TOP_MARGIN = "PERIPHERAL_TOP_MARGIN"
    PERIPHERAL_BOTTOM_MARGIN = "PERIPHERAL_BOTTOM_MARGIN"
    LEGAL_OR_URL_MARKER = "LEGAL_OR_URL_MARKER"
    MULTI_PAGE_RUNNING_REPETITION = "MULTI_PAGE_RUNNING_REPETITION"
    MULTI_ROOT_CATEGORY_SPAN = "MULTI_ROOT_CATEGORY_SPAN"


class CoverNoiseDiagnosticCode(StrEnum):
    """Typed Ring-0 / Check C12 diagnostic & policy validation codes."""

    COVER_NOISE_POLICY_INVALID_BOUNDS = "COVER_NOISE_POLICY_INVALID_BOUNDS"
    COVER_NOISE_BAND_C_OVERRIDE_FORBIDDEN = "COVER_NOISE_BAND_C_OVERRIDE_FORBIDDEN"
    C12_BRAND_WATERMARK_TITLE_DETECTED = "C12_BRAND_WATERMARK_TITLE_DETECTED"
    C12_SECTION_HEADING_TITLE_DETECTED = "C12_SECTION_HEADING_TITLE_DETECTED"
    C12_LOGO_ONLY_TITLE_REQUIRES_STEWARD = "C12_LOGO_ONLY_TITLE_REQUIRES_STEWARD"
    C12_MISSING_TITLE_BBOX_ANCHOR = "C12_MISSING_TITLE_BBOX_ANCHOR"
    C12_UNSTRIPPED_BRAND_PREFIX_DETECTED = "C12_UNSTRIPPED_BRAND_PREFIX_DETECTED"


@dataclass(frozen=True, slots=True)
class TenantCoverNoisePolicy:
    """Declarative Band-B Domain #14 (`BRAND_WATERMARK_AND_COVER_NOISE`) tenant policy (ARB-S1-06).

    Hashed into `Leaf C4` (`leaf_c4_policies_and_lenses_sha256`). Intentionally excludes
    `LOGO_ONLY_AMBER_CLAMP_BPS` (Band-C immutable constitutional ceiling = 8800 bps).
    """

    brand_watermark_stop_phrases: tuple[str, ...]
    legal_and_url_markers: tuple[str, ...] = DEFAULT_LEGAL_AND_URL_MARKERS
    cover_section_heading_deny_phrases: tuple[str, ...] = ()
    idf_min_corpus_artifacts: int = 10
    idf_min_doc_freq_abs: int = 4
    idf_min_doc_freq_bps: int = 4_000
    top_margin_y_max_bps: int = 1_500
    bottom_margin_y_min_bps: int = 8_800
    fuzzy_min_token_len: int = 6
    fuzzy_max_edit_distance: int = 1

    def __post_init__(self) -> None:
        _validate_phrase_tuple(
            self.brand_watermark_stop_phrases,
            field_name="brand_watermark_stop_phrases",
        )
        _validate_phrase_tuple(
            self.legal_and_url_markers,
            field_name="legal_and_url_markers",
        )
        _validate_phrase_tuple(
            self.cover_section_heading_deny_phrases,
            field_name="cover_section_heading_deny_phrases",
        )
        min_n = _reject_bool_int(
            self.idf_min_corpus_artifacts,
            field_name="idf_min_corpus_artifacts",
        )
        if not (MIN_IDF_CORPUS_ARTIFACTS <= min_n <= MAX_IDF_CORPUS_ARTIFACTS):
            raise ValueError(
                f"COVER_NOISE_POLICY_INVALID_BOUNDS:idf_min_corpus_artifacts={min_n} outside [{MIN_IDF_CORPUS_ARTIFACTS}, {MAX_IDF_CORPUS_ARTIFACTS}]"
            )
        min_abs = _reject_bool_int(
            self.idf_min_doc_freq_abs,
            field_name="idf_min_doc_freq_abs",
        )
        if min_abs < MIN_IDF_DOC_FREQ_ABS or min_abs > min_n:
            raise ValueError(
                f"COVER_NOISE_POLICY_INVALID_BOUNDS:idf_min_doc_freq_abs={min_abs} outside [{MIN_IDF_DOC_FREQ_ABS}, {min_n}]"
            )
        min_bps = _reject_bool_int(
            self.idf_min_doc_freq_bps,
            field_name="idf_min_doc_freq_bps",
        )
        if not (MIN_IDF_DOC_FREQ_BPS <= min_bps <= MAX_IDF_DOC_FREQ_BPS):
            raise ValueError(
                f"COVER_NOISE_POLICY_INVALID_BOUNDS:idf_min_doc_freq_bps={min_bps} outside [{MIN_IDF_DOC_FREQ_BPS}, {MAX_IDF_DOC_FREQ_BPS}]"
            )
        top_y = _reject_bool_int(
            self.top_margin_y_max_bps,
            field_name="top_margin_y_max_bps",
        )
        bot_y = _reject_bool_int(
            self.bottom_margin_y_min_bps,
            field_name="bottom_margin_y_min_bps",
        )
        if not (MIN_TOP_MARGIN_Y_MAX_BPS <= top_y <= MAX_TOP_MARGIN_Y_MAX_BPS):
            raise ValueError(
                f"COVER_NOISE_POLICY_INVALID_BOUNDS:top_margin_y_max_bps={top_y} outside [{MIN_TOP_MARGIN_Y_MAX_BPS}, {MAX_TOP_MARGIN_Y_MAX_BPS}]"
            )
        if not (MIN_BOTTOM_MARGIN_Y_MIN_BPS <= bot_y <= MAX_BOTTOM_MARGIN_Y_MIN_BPS):
            raise ValueError(
                f"COVER_NOISE_POLICY_INVALID_BOUNDS:bottom_margin_y_min_bps={bot_y} outside [{MIN_BOTTOM_MARGIN_Y_MIN_BPS}, {MAX_BOTTOM_MARGIN_Y_MIN_BPS}]"
            )
        if top_y >= bot_y:
            raise ValueError("COVER_NOISE_POLICY_INVALID_BOUNDS:top_margin_y_max_bps >= bottom_margin_y_min_bps")
        min_len = _reject_bool_int(
            self.fuzzy_min_token_len,
            field_name="fuzzy_min_token_len",
        )
        if not (MIN_FUZZY_TOKEN_LEN <= min_len <= MAX_FUZZY_TOKEN_LEN):
            raise ValueError(
                f"COVER_NOISE_POLICY_INVALID_BOUNDS:fuzzy_min_token_len={min_len} outside [{MIN_FUZZY_TOKEN_LEN}, {MAX_FUZZY_TOKEN_LEN}]"
            )
        max_ed = _reject_bool_int(
            self.fuzzy_max_edit_distance,
            field_name="fuzzy_max_edit_distance",
        )
        if not (0 <= max_ed <= MAX_FUZZY_EDIT_DISTANCE):
            raise ValueError(
                f"COVER_NOISE_POLICY_INVALID_BOUNDS:fuzzy_max_edit_distance={max_ed} outside [0, {MAX_FUZZY_EDIT_DISTANCE}]"
            )


@dataclass(frozen=True, slots=True)
class CoverAnchorCandidate:
    """Single page-1 `PDF_PROSE_BLOCK` text candidate with upright `NormalizedBBoxBps`."""

    anchor_id: str
    page_number: int
    block_lexorank: str
    raw_line_text: str
    bbox_bps: NormalizedBBoxBps
    appears_verbatim_on_subsequent_page: bool = False

    def __post_init__(self) -> None:
        if not self.anchor_id.strip():
            raise ValueError("COVER_NOISE_POLICY_INVALID_BOUNDS:anchor_id_empty")
        pg = _reject_bool_int(self.page_number, field_name="page_number")
        if pg < 1:
            raise ValueError("COVER_NOISE_POLICY_INVALID_BOUNDS:page_number_lt_1")


@dataclass(frozen=True, slots=True)
class CorpusLineFrequencyStat:
    """Pre-aggregated tenant corpus frequency entry for one normalized cover line."""

    normalized_line: str
    doc_freq: int
    distinct_root_categories: int = 1

    def __post_init__(self) -> None:
        if not self.normalized_line.strip():
            raise ValueError("COVER_NOISE_POLICY_INVALID_BOUNDS:normalized_line_empty")
        df = _reject_bool_int(self.doc_freq, field_name="doc_freq")
        cats = _reject_bool_int(
            self.distinct_root_categories,
            field_name="distinct_root_categories",
        )
        if df < 0 or cats < 1:
            raise ValueError("COVER_NOISE_POLICY_INVALID_BOUNDS:invalid_frequency_counts")


@dataclass(frozen=True, slots=True)
class CorpusCoverFrequencySnapshot:
    """Immutable tenant-scoped page-1 line-frequency table (`0` mutable dict fields)."""

    total_distinct_family_artifacts: int
    line_stats: tuple[CorpusLineFrequencyStat, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.line_stats, tuple):
            raise ValueError("COVER_NOISE_POLICY_INVALID_BOUNDS:line_stats_must_be_tuple")
        n = _reject_bool_int(
            self.total_distinct_family_artifacts,
            field_name="total_distinct_family_artifacts",
        )
        if n < 0:
            raise ValueError("COVER_NOISE_POLICY_INVALID_BOUNDS:total_distinct_family_artifacts_negative")
        seen_lines: set[str] = set()
        for st in self.line_stats:
            if st.doc_freq > n:
                raise ValueError("COVER_NOISE_POLICY_INVALID_BOUNDS:doc_freq_exceeds_corpus_n")
            if st.normalized_line in seen_lines:
                raise ValueError("COVER_NOISE_POLICY_INVALID_BOUNDS:duplicate_normalized_line")
            seen_lines.add(st.normalized_line)


@dataclass(frozen=True, slots=True)
class SuppressedCoverCandidate:
    """Provenance record for every suppressed cover-noise line."""

    anchor_id: str
    verbatim_line: str
    reason: WatermarkSuppressionReason
    corroborator: CorpusIdfCorroboratorKind | None = None

    def __post_init__(self) -> None:
        if (
            self.reason is WatermarkSuppressionReason.CORROBORATED_CORPUS_IDF_WATERMARK
            and self.corroborator is None
        ):
            raise ValueError("COVER_NOISE_POLICY_INVALID_BOUNDS:idf_suppression_requires_corroborator")


@dataclass(frozen=True, slots=True)
class CoverTitleResolutionResult:
    """Deterministic page-1 cover title output with mandatory bbox citation or Band-C AMBER clamp."""

    proposed_display_title: str | None
    verbatim_cover_title: str | None
    title_anchor_id: str | None
    title_anchor_page: int | None
    title_bbox_bps: NormalizedBBoxBps | None
    brand_prefix_stripped: bool
    skipped_candidates: tuple[SuppressedCoverCandidate, ...]
    clamped_to_amber: bool
    max_allowed_confidence_bps: int
    diagnostic_code: CoverNoiseDiagnosticCode | None = None

    def __post_init__(self) -> None:
        cap = _reject_bool_int(
            self.max_allowed_confidence_bps,
            field_name="max_allowed_confidence_bps",
        )
        if not (BPS_MIN <= cap <= BPS_MAX):
            raise ValueError("COVER_NOISE_POLICY_INVALID_BOUNDS:max_allowed_confidence_bps_out_of_range")
        if self.proposed_display_title is None:
            if not self.clamped_to_amber or cap > LOGO_ONLY_AMBER_CLAMP_BPS:
                raise ValueError(
                    "COVER_NOISE_BAND_C_OVERRIDE_FORBIDDEN:logo_only_cover_must_clamp_le_8800"
                )
            if self.diagnostic_code is not CoverNoiseDiagnosticCode.C12_LOGO_ONLY_TITLE_REQUIRES_STEWARD:
                raise ValueError(
                    "COVER_NOISE_POLICY_INVALID_BOUNDS:logo_only_cover_requires_c12_diagnostic"
                )
        else:
            if len(self.proposed_display_title.strip()) < MIN_CLEAN_TITLE_CHARS:
                raise ValueError("COVER_NOISE_POLICY_INVALID_BOUNDS:display_title_too_short")
            if (
                not self.title_anchor_id
                or self.title_anchor_page is None
                or _reject_bool_int(self.title_anchor_page, field_name="title_anchor_page") < 1
                or self.title_bbox_bps is None
            ):
                raise ValueError("C12_MISSING_TITLE_BBOX_ANCHOR:surviving_title_requires_page_and_bbox")
            if self.clamped_to_amber and cap > LOGO_ONLY_AMBER_CLAMP_BPS:
                raise ValueError("COVER_NOISE_BAND_C_OVERRIDE_FORBIDDEN:amber_cap_gt_8800")


@dataclass(frozen=True, slots=True)
class AnchorCitedFamilyIdentity:
    """Watermark-free, bbox-grounded family identity shared across Q-SS-43, Q-SS-44, Q-SS-45 & C12."""

    family_code: str
    display_title: str
    verbatim_cover_title: str
    title_anchor_id: str
    title_anchor_page: int
    title_bbox_bps: NormalizedBBoxBps
    prefix_alignment_bps: int
    translation_provenance: TranslationProvenanceKind
    brand_prefix_stripped: bool = False
    coprint_axis: CoPrintDiscriminatorAxis | None = None
    coprint_discriminator_value: str | None = None
    suppressed_candidates: tuple[SuppressedCoverCandidate, ...] = ()

    def __post_init__(self) -> None:
        if not self.family_code.strip():
            raise ValueError("COVER_NOISE_POLICY_INVALID_BOUNDS:family_code_empty")
        if len(self.display_title.strip()) < MIN_CLEAN_TITLE_CHARS:
            raise ValueError("COVER_NOISE_POLICY_INVALID_BOUNDS:display_title_too_short")
        if not self.title_anchor_id.strip():
            raise ValueError("C12_MISSING_TITLE_BBOX_ANCHOR:title_anchor_id_empty")
        pg = _reject_bool_int(self.title_anchor_page, field_name="title_anchor_page")
        if pg < 1:
            raise ValueError("C12_MISSING_TITLE_BBOX_ANCHOR:title_anchor_page_lt_1")
        pa = _reject_bool_int(self.prefix_alignment_bps, field_name="prefix_alignment_bps")
        if not (BPS_MIN <= pa <= BPS_MAX):
            raise ValueError("COVER_NOISE_POLICY_INVALID_BOUNDS:prefix_alignment_bps_out_of_range")
        if (self.coprint_axis is None) != (self.coprint_discriminator_value is None):
            raise ValueError("COVER_NOISE_POLICY_INVALID_BOUNDS:coprint_axis_and_value_must_pair")

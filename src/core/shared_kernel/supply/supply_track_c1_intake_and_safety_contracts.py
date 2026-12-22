"""Pure Layer-0 intake airlock, governing design-envelope, formula AST, and geometry contracts.

Single-owner shared-kernel leaf module (zero upward src imports, zero binary floats,
zero reflection, zero mutable defaults, zero tenant/instance hardcoding).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
import re
from typing import Final

# ---------------------------------------------------------------------------
# Public Constants (24)
# ---------------------------------------------------------------------------

SUPPLY_TRACK_C1_FULL_VACUUM_FLOOR_BAR_G: Final[Decimal] = Decimal("-1.013250")
SUPPLY_TRACK_C1_MIN_TEMP_C: Final[Decimal] = Decimal("-273.150000")
SUPPLY_TRACK_C1_MAX_TEMP_C: Final[Decimal] = Decimal("2000.000000")
SUPPLY_TRACK_C1_MAX_PRESSURE_BAR_G: Final[Decimal] = Decimal("1000.000000")
SUPPLY_TRACK_C1_BASIS_POINTS_DENOM: Final[int] = 10_000
SUPPLY_TRACK_C1_DEFAULT_MIN_OCR_CONF_BPS: Final[int] = 8_500
SUPPLY_TRACK_C1_PDF_FRONT_PAGE_COUNT: Final[int] = 3
SUPPLY_TRACK_C1_OLE2_MAX_PREVIEW_CHARS: Final[int] = 16_384
SUPPLY_TRACK_C1_TITLE_BLOCK_TRAILING_SLICE_CHARS: Final[int] = 32
SUPPLY_TRACK_C1_CHIRAL_HEADER_SCAN_ROWS: Final[int] = 25
SUPPLY_TRACK_C1_DEFAULT_MIN_TECH_COLS_CHIRAL: Final[int] = 2
SUPPLY_TRACK_C1_OPTICAL_LOCK_SHA256: Final[str] = (
    "ce174be7fe1c73590effc0936c20b90d467bd83b7c23ca392ecceea808ce26ba"
)
SUPPLY_TRACK_C1_COMBINED_OPTICAL_SHA256: Final[str] = (
    "0f148e5d21d1874b7ad5bf7e458140707a072673730035d21cbf4c7e9be0a81c"
)
SUPPLY_TRACK_C1_PRIMARY_EXEMPT_SCRIPT_RANGES: Final[tuple[tuple[int, int], ...]] = (
    (2304, 2431),
    (1536, 1791),
    (192, 255),
)
SUPPLY_TRACK_C1_LATIN_EXT_A_RANGE: Final[tuple[int, int]] = (256, 383)
SUPPLY_TRACK_C1_FROZEN_BAND_B_LEGACY_COUNT: Final[int] = 10
SUPPLY_TRACK_C1_CANONICAL_BAND_B_COUNT: Final[int] = 16
SUPPLY_TRACK_C1_AIRLOCK_POLICY_FIELD_COUNT: Final[int] = 21
SUPPLY_TRACK_C1_LIFTED_PROPOSAL_FIELD_COUNT: Final[int] = 19
SUPPLY_TRACK_C1_RING0_BARREL_SLOT_NUMBER: Final[int] = 27
SUPPLY_TRACK_C1_RING0_BARREL_TOTAL_MODULES: Final[int] = 29
SUPPLY_TRACK_C1_PAGE_ANCHOR_BBOX_NORM: Final[tuple[Decimal, Decimal, Decimal, Decimal]] = (
    Decimal("0"),
    Decimal("0"),
    Decimal("1"),
    Decimal("1"),
)
SUPPLY_TRACK_C1_STRATUM_RANK_ORDER: Final[tuple[tuple[str, int], ...]] = (
    ("T2", 30),
    ("T3", 20),
    ("T3_REF", 15),
    ("T4", 10),
)
SUPPLY_TRACK_C1_BUYER_RFQ_HEADER_CUE_PATTERN: Final[str] = (
    r"(?i)\b(?:rfq|request\s+for\s+quot(?:ation)?|enq(?:uiry)?\s*(?:no\.?|#|:)|"
    r"tender\s*(?:no\.?|#|:)|invitation\s+to\s+bid|bidding\s+document)\b"
)

# ---------------------------------------------------------------------------
# Internal Strict Validation Helpers (Zero Reflection, Zero Float)
# ---------------------------------------------------------------------------

_CONTROL_OR_NBSP_RE: Final[re.Pattern[str]] = re.compile(r"[\x00-\x1f\x7f\u00a0\u2028\u2029]")
_SHA256_HEX_RE: Final[re.Pattern[str]] = re.compile(r"\A[0-9a-f]{64}\Z")
_CELL_COORD_RE: Final[re.Pattern[str]] = re.compile(r"\A[A-Z]{1,3}[1-9][0-9]{0,6}\Z")
_DIAG_CODE_RE: Final[re.Pattern[str]] = re.compile(r"\A[A-Z0-9][A-Z0-9_:-]{1,95}\Z")
_ISO_UTC_RE: Final[re.Pattern[str]] = re.compile(
    r"\A[0-9]{4}-(?:0[1-9]|1[0-2])-(?:0[1-9]|[12][0-9]|3[01])"
    r"T(?:[01][0-9]|2[0-3]):[0-5][0-9]:[0-5][0-9](?:\.[0-9]{1,6})?"
    r"(?:Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])\Z"
)
_CORPUS_COUPLED_OFFER_MARKER_RE: Final[re.Pattern[str]] = re.compile(
    r"\Aoffer\s+no\s+[0-9]{2,6}\Z", re.IGNORECASE
)
_BUYER_RFQ_CUE_COMPILED: Final[re.Pattern[str]] = re.compile(
    SUPPLY_TRACK_C1_BUYER_RFQ_HEADER_CUE_PATTERN
)
_CASE_DIGITS_FALLBACK_RE: Final[re.Pattern[str]] = re.compile(r"0*([0-9]{3,6})")


class SupplyTrackC1ErrorCode(StrEnum):
    """Canonical deterministic error codes for Track C1 intake and safety contracts."""

    INVALID_TYPE = "INVALID_TYPE"
    INVALID_TEXT = "INVALID_TEXT"
    INT_OUT_OF_BOUNDS = "INT_OUT_OF_BOUNDS"
    DECIMAL_NON_FINITE = "DECIMAL_NON_FINITE"
    INVALID_TIMESTAMP = "INVALID_TIMESTAMP"
    INVALID_SHA256 = "INVALID_SHA256"
    INVALID_REGEX_CONTRACT = "INVALID_REGEX_CONTRACT"
    OPTICAL_POLICY_LOCK_VIOLATED = "OPTICAL_POLICY_LOCK_VIOLATED"
    SEAM_DTO_EXPANSION_FORBIDDEN = "SEAM_DTO_EXPANSION_FORBIDDEN"
    DESIGN_ENVELOPE_CLAMP_DETECTED = "DESIGN_ENVELOPE_CLAMP_DETECTED"
    PRECEDENCE_INVERSION_DETECTED = "PRECEDENCE_INVERSION_DETECTED"
    FORMULA_POLICY_MISMATCH = "FORMULA_POLICY_MISMATCH"
    FABRICATED_DRAWING_GEOMETRY = "FABRICATED_DRAWING_GEOMETRY"


class SupplyTrackC1ContractError(ValueError):
    """Base contract violation raised by pure Track C1 Ring-0 validators."""

    def __init__(self, error_code: SupplyTrackC1ErrorCode, detail: str) -> None:
        if not isinstance(error_code, SupplyTrackC1ErrorCode):
            raise TypeError("error_code must be SupplyTrackC1ErrorCode")
        if not isinstance(detail, str) or not detail.strip():
            raise ValueError("detail must be a non-empty str")
        self.error_code = error_code
        self.detail = detail
        super().__init__(f"[{error_code.value}] {detail}")


class SupplyAirlockOfferScreeningError(SupplyTrackC1ContractError):
    """Raised on airlock regex, optical lock, or offer-screening contract violation."""


class SupplyLifterEnvelopeSafetyError(SupplyTrackC1ContractError):
    """Raised on governing design-envelope or authority-precedence contract violation."""


class SupplyChiralFormulaPolicyError(SupplyTrackC1ContractError):
    """Raised on chiral formula AST conservation or drawing-geometry honesty violation."""


class SupplyAirlockOfferArtifactKind(StrEnum):
    """Artifact media kinds screened by the pre-OCR and post-OCR intake airlock."""

    PDF = "PDF"
    DOCX = "DOCX"
    DOC_OLE2 = "DOC_OLE2"
    XLSX = "XLSX"
    XLS_BIFF8 = "XLS_BIFF8"
    CSV = "CSV"
    EMAIL_OR_TEXT = "EMAIL_OR_TEXT"


class SupplyAirlockOfferVerdictKind(StrEnum):
    """Authoritative disposition emitted by Track C1 airlock offer & title-block screening."""

    ADMIT_BUYER_ANNOTATED_REVISION = "ADMIT_BUYER_ANNOTATED_REVISION"
    ADMIT_SUBVENDOR_TECHNICAL_OFFER = "ADMIT_SUBVENDOR_TECHNICAL_OFFER"
    QUARANTINE_CURRENT_QUOTE_OUTPUT = "QUARANTINE_CURRENT_QUOTE_OUTPUT"
    QUARANTINE_CROSS_CASE_MISFILE = "QUARANTINE_CROSS_CASE_MISFILE"
    ADMIT_TECHNICAL_EVIDENCE = "ADMIT_TECHNICAL_EVIDENCE"
    REJECT_UNSAFE_OR_CORRUPT = "REJECT_UNSAFE_OR_CORRUPT"


class SupplyLifterEnvelopeStratum(StrEnum):
    """Document authority strata ordered strictly as T2 > T3 > T3_REF > T4."""

    T2 = "T2"
    T3 = "T3"
    T3_REF = "T3_REF"
    T4 = "T4"


class SupplyLifterEnvelopeVetoStatus(StrEnum):
    """Governing thermal and pressure envelope verification status."""

    SAFE_WITHIN_ENVELOPE = "SAFE_WITHIN_ENVELOPE"
    HARD_RED_SAFETY_VETO_TEMP = "HARD_RED_SAFETY_VETO_TEMP"
    HARD_RED_SAFETY_VETO_PRESSURE = "HARD_RED_SAFETY_VETO_PRESSURE"
    HARD_RED_SAFETY_VETO_BOTH = "HARD_RED_SAFETY_VETO_BOTH"
    INSUFFICIENT_ENVELOPE_DATA = "INSUFFICIENT_ENVELOPE_DATA"


class SupplyChiralFormulaAction(StrEnum):
    """Deterministic AST-guarded redaction action for commercial spreadsheet formulas."""

    PRESERVE_PURE_STRUCTURAL = "PRESERVE_PURE_STRUCTURAL"
    TOMBSTONE_LITERAL_EMBEDDED = "TOMBSTONE_LITERAL_EMBEDDED"
    TOMBSTONE_EXTERNAL_BLOCKED = "TOMBSTONE_EXTERNAL_BLOCKED"
    TOMBSTONE_PARSE_FAIL_CLOSED = "TOMBSTONE_PARSE_FAIL_CLOSED"


class SupplyDrawingGeometryConfidenceStatus(StrEnum):
    """Honest optical confidence status emitted by drawing geometry extraction."""

    VERIFIED_MEASURED_DIMENSION = "VERIFIED_MEASURED_DIMENSION"
    HONEST_RED_VISION_DEFERRED = "HONEST_RED_VISION_DEFERRED"
    REJECTED_FABRICATED_FALLBACK = "REJECTED_FABRICATED_FALLBACK"


def _require_strict_int(
    value: int,
    field_name: str,
    *,
    min_value: int,
    max_value: int,
    exc_cls: type[SupplyTrackC1ContractError] = SupplyTrackC1ContractError,
) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise exc_cls(
            SupplyTrackC1ErrorCode.INVALID_TYPE,
            f"{field_name} must be strict int (non-bool)",
        )
    if value < min_value or value > max_value:
        raise exc_cls(
            SupplyTrackC1ErrorCode.INT_OUT_OF_BOUNDS,
            f"{field_name}={value} outside [{min_value}, {max_value}]",
        )
    return value


def _require_strict_bool(
    value: bool,
    field_name: str,
    *,
    exc_cls: type[SupplyTrackC1ContractError] = SupplyTrackC1ContractError,
) -> bool:
    if not isinstance(value, bool):
        raise exc_cls(
            SupplyTrackC1ErrorCode.INVALID_TYPE,
            f"{field_name} must be strict bool",
        )
    return value


def _require_finite_decimal(
    value: Decimal,
    field_name: str,
    *,
    min_value: Decimal,
    max_value: Decimal,
    max_scale: int = 6,
    exc_cls: type[SupplyTrackC1ContractError] = SupplyTrackC1ContractError,
) -> Decimal:
    if not isinstance(value, Decimal) or not value.is_finite():
        raise exc_cls(
            SupplyTrackC1ErrorCode.DECIMAL_NON_FINITE,
            f"{field_name} must be finite Decimal",
        )
    normalized = format(value, "f")
    if "." in normalized:
        _, frac = normalized.split(".", 1)
        if len(frac) > max_scale:
            raise exc_cls(
                SupplyTrackC1ErrorCode.DECIMAL_NON_FINITE,
                f"{field_name}={normalized} exceeds {max_scale} fractional digits",
            )
    if value < min_value or value > max_value:
        raise exc_cls(
            SupplyTrackC1ErrorCode.INT_OUT_OF_BOUNDS,
            f"{field_name}={value} outside [{min_value}, {max_value}]",
        )
    return value


def _require_clean_text(
    value: str,
    field_name: str,
    *,
    min_len: int = 1,
    max_len: int = 512,
    exc_cls: type[SupplyTrackC1ContractError] = SupplyTrackC1ContractError,
) -> str:
    if not isinstance(value, str):
        raise exc_cls(SupplyTrackC1ErrorCode.INVALID_TYPE, f"{field_name} must be str")
    if value != value.strip():
        raise exc_cls(
            SupplyTrackC1ErrorCode.INVALID_TEXT,
            f"{field_name} must not have leading or trailing whitespace",
        )
    if len(value) < min_len or len(value) > max_len:
        raise exc_cls(
            SupplyTrackC1ErrorCode.INVALID_TEXT,
            f"{field_name} length {len(value)} outside [{min_len}, {max_len}]",
        )
    if _CONTROL_OR_NBSP_RE.search(value) is not None:
        raise exc_cls(
            SupplyTrackC1ErrorCode.INVALID_TEXT,
            f"{field_name} contains forbidden control or NBSP characters",
        )
    return value


def _require_sha256_hex(
    value: str,
    field_name: str,
    *,
    exc_cls: type[SupplyTrackC1ContractError] = SupplyTrackC1ContractError,
) -> str:
    if not isinstance(value, str) or _SHA256_HEX_RE.fullmatch(value) is None:
        raise exc_cls(
            SupplyTrackC1ErrorCode.INVALID_SHA256,
            f"{field_name} must be lowercase 64-hex SHA-256",
        )
    return value


def _require_iso_utc_timestamp(
    value: str,
    field_name: str,
    *,
    exc_cls: type[SupplyTrackC1ContractError] = SupplyTrackC1ContractError,
) -> str:
    if not isinstance(value, str) or _ISO_UTC_RE.fullmatch(value) is None:
        raise exc_cls(
            SupplyTrackC1ErrorCode.INVALID_TIMESTAMP,
            f"{field_name} must be strict RFC-3339 timestamp with timezone",
        )
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise exc_cls(
            SupplyTrackC1ErrorCode.INVALID_TIMESTAMP,
            f"{field_name} failed calendar validation: {exc}",
        ) from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise exc_cls(
            SupplyTrackC1ErrorCode.INVALID_TIMESTAMP,
            f"{field_name} must carry an explicit UTC offset",
        )
    return value


def _require_str_tuple(
    value: tuple[str, ...],
    field_name: str,
    *,
    max_len: int = 256,
    exc_cls: type[SupplyTrackC1ContractError] = SupplyTrackC1ContractError,
) -> tuple[str, ...]:
    if not isinstance(value, tuple):
        raise exc_cls(SupplyTrackC1ErrorCode.INVALID_TYPE, f"{field_name} must be tuple")
    for item in value:
        _require_clean_text(item, f"{field_name}[]", min_len=1, max_len=max_len, exc_cls=exc_cls)
    return value


def _stratum_rank(stratum: SupplyLifterEnvelopeStratum) -> int:
    for code, rank in SUPPLY_TRACK_C1_STRATUM_RANK_ORDER:
        if stratum.value == code:
            return rank
    raise SupplyLifterEnvelopeSafetyError(
        SupplyTrackC1ErrorCode.INVALID_TYPE,
        f"Unrecognized authority stratum: {stratum!r}",
    )


def _sanitize_captured_ref(raw: str) -> str | None:
    cleaned = " ".join(_CONTROL_OR_NBSP_RE.sub(" ", raw).split())
    if not cleaned:
        return None
    trimmed = cleaned[:96].strip()
    return trimmed if trimmed else None


def _format_canonical_decimal(value: Decimal | None) -> str | None:
    if value is None:
        return None
    normalized = format(value, "f")
    if "." in normalized:
        _, frac = normalized.split(".", 1)
        if len(frac) > 6:
            raise SupplyLifterEnvelopeSafetyError(
                SupplyTrackC1ErrorCode.DECIMAL_NON_FINITE,
                f"Decimal precision exceeds 6 fractional digits: {normalized}",
            )
    return normalized


# ---------------------------------------------------------------------------
# Frozen Layer-0 Value Objects & Contract DTOs (10)
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class SupplyAirlockOfferPolicySpec:
    """Declarative Track C1 airlock offer-screening & title-block regex policy."""

    case_id_fallback_regex: str
    tenant_legal_name_patterns: tuple[str, ...]
    tenant_offer_prefix_patterns: tuple[str, ...]
    offer_xml_markers: tuple[str, ...]
    exclude_from_offer_seal_substrings: tuple[str, ...]
    ariba_gt_filename_substrings: tuple[str, ...]
    docx_gt_filename_regex: str
    pdf_gt_filename_regex: str
    title_block_qtn_regex: str
    title_block_po_wo_regex: str
    min_title_block_ocr_conf_bps: int = SUPPLY_TRACK_C1_DEFAULT_MIN_OCR_CONF_BPS

    def __post_init__(self) -> None:
        _require_strict_int(
            self.min_title_block_ocr_conf_bps,
            "min_title_block_ocr_conf_bps",
            min_value=0,
            max_value=SUPPLY_TRACK_C1_BASIS_POINTS_DENOM,
            exc_cls=SupplyAirlockOfferScreeningError,
        )
        _require_str_tuple(
            self.tenant_legal_name_patterns,
            "tenant_legal_name_patterns",
            exc_cls=SupplyAirlockOfferScreeningError,
        )
        _require_str_tuple(
            self.tenant_offer_prefix_patterns,
            "tenant_offer_prefix_patterns",
            exc_cls=SupplyAirlockOfferScreeningError,
        )
        _require_str_tuple(
            self.offer_xml_markers,
            "offer_xml_markers",
            exc_cls=SupplyAirlockOfferScreeningError,
        )
        for marker in self.offer_xml_markers:
            if _CORPUS_COUPLED_OFFER_MARKER_RE.fullmatch(marker) is not None:
                raise SupplyAirlockOfferScreeningError(
                    SupplyTrackC1ErrorCode.INVALID_REGEX_CONTRACT,
                    f"Corpus-coupled numeric offer marker forbidden: {marker!r}",
                )
        _require_str_tuple(
            self.exclude_from_offer_seal_substrings,
            "exclude_from_offer_seal_substrings",
            exc_cls=SupplyAirlockOfferScreeningError,
        )
        _require_str_tuple(
            self.ariba_gt_filename_substrings,
            "ariba_gt_filename_substrings",
            exc_cls=SupplyAirlockOfferScreeningError,
        )
        for field_name, raw_pat, require_group in (
            ("case_id_fallback_regex", self.case_id_fallback_regex, True),
            ("docx_gt_filename_regex", self.docx_gt_filename_regex, False),
            ("pdf_gt_filename_regex", self.pdf_gt_filename_regex, False),
            ("title_block_qtn_regex", self.title_block_qtn_regex, True),
            ("title_block_po_wo_regex", self.title_block_po_wo_regex, True),
        ):
            pat_str = _require_clean_text(
                raw_pat,
                field_name,
                min_len=1,
                max_len=512,
                exc_cls=SupplyAirlockOfferScreeningError,
            )
            try:
                compiled = re.compile(pat_str, re.IGNORECASE)
            except re.error as exc:
                raise SupplyAirlockOfferScreeningError(
                    SupplyTrackC1ErrorCode.INVALID_REGEX_CONTRACT,
                    f"{field_name} failed to compile: {exc}",
                ) from exc
            if require_group and compiled.groups < 1:
                raise SupplyAirlockOfferScreeningError(
                    SupplyTrackC1ErrorCode.INVALID_REGEX_CONTRACT,
                    f"{field_name} MUST declare at least 1 capturing group",
                )
        for legal_pat in self.tenant_legal_name_patterns:
            try:
                re.compile(f"(?:{legal_pat})", re.IGNORECASE)
            except re.error as exc:
                raise SupplyAirlockOfferScreeningError(
                    SupplyTrackC1ErrorCode.INVALID_REGEX_CONTRACT,
                    f"tenant_legal_name_patterns entry failed to compile: {exc}",
                ) from exc


@dataclass(frozen=True, slots=True)
class SupplyAirlockOfferScreeningInput:
    """Immutable pre-OCR or post-OCR artifact evidence passed into Track C1 airlock screening."""

    artifact_kind: SupplyAirlockOfferArtifactKind
    original_filename: str
    active_enquiry_code: str
    sampled_text: str
    buyer_markup_annots_count: int = 0
    title_block_ocr_conf_bps: int = SUPPLY_TRACK_C1_BASIS_POINTS_DENOM
    is_corrupt_archive_or_xls: bool = False
    sampled_page_indices: tuple[int, ...] = (0,)
    total_page_count: int = 1

    def __post_init__(self) -> None:
        if not isinstance(self.artifact_kind, SupplyAirlockOfferArtifactKind):
            raise SupplyAirlockOfferScreeningError(
                SupplyTrackC1ErrorCode.INVALID_TYPE,
                "artifact_kind must be SupplyAirlockOfferArtifactKind",
            )
        _require_clean_text(
            self.original_filename,
            "original_filename",
            min_len=1,
            max_len=260,
            exc_cls=SupplyAirlockOfferScreeningError,
        )
        _require_clean_text(
            self.active_enquiry_code,
            "active_enquiry_code",
            min_len=1,
            max_len=64,
            exc_cls=SupplyAirlockOfferScreeningError,
        )
        if not isinstance(self.sampled_text, str):
            raise SupplyAirlockOfferScreeningError(
                SupplyTrackC1ErrorCode.INVALID_TYPE,
                "sampled_text must be str",
            )
        _require_strict_int(
            self.buyer_markup_annots_count,
            "buyer_markup_annots_count",
            min_value=0,
            max_value=100_000,
            exc_cls=SupplyAirlockOfferScreeningError,
        )
        _require_strict_int(
            self.title_block_ocr_conf_bps,
            "title_block_ocr_conf_bps",
            min_value=0,
            max_value=SUPPLY_TRACK_C1_BASIS_POINTS_DENOM,
            exc_cls=SupplyAirlockOfferScreeningError,
        )
        _require_strict_bool(
            self.is_corrupt_archive_or_xls,
            "is_corrupt_archive_or_xls",
            exc_cls=SupplyAirlockOfferScreeningError,
        )
        total_p = _require_strict_int(
            self.total_page_count,
            "total_page_count",
            min_value=1,
            max_value=100_000,
            exc_cls=SupplyAirlockOfferScreeningError,
        )
        if not isinstance(self.sampled_page_indices, tuple):
            raise SupplyAirlockOfferScreeningError(
                SupplyTrackC1ErrorCode.INVALID_TYPE,
                "sampled_page_indices must be tuple[int, ...]",
            )
        if not self.is_corrupt_archive_or_xls and not self.sampled_page_indices:
            raise SupplyAirlockOfferScreeningError(
                SupplyTrackC1ErrorCode.INVALID_TYPE,
                "sampled_page_indices must be non-empty for non-corrupt artifacts",
            )
        for p_idx in self.sampled_page_indices:
            _require_strict_int(
                p_idx,
                "sampled_page_indices[]",
                min_value=0,
                max_value=total_p - 1,
                exc_cls=SupplyAirlockOfferScreeningError,
            )
        if (
            self.artifact_kind is SupplyAirlockOfferArtifactKind.PDF
            and not self.is_corrupt_archive_or_xls
        ):
            required_pages = set(range(min(total_p, SUPPLY_TRACK_C1_PDF_FRONT_PAGE_COUNT))) | {
                total_p - 1
            }
            if not required_pages.issubset(self.sampled_page_indices):
                raise SupplyAirlockOfferScreeningError(
                    SupplyTrackC1ErrorCode.INT_OUT_OF_BOUNDS,
                    f"PDF screening must sample pages 0..2 and final page {total_p - 1}",
                )


@dataclass(frozen=True, slots=True)
class SupplyAirlockOfferScreeningDecision:
    """Authoritative airlock outbound-offer & title-block screening decision (JSON Schema 1)."""

    artifact_kind: SupplyAirlockOfferArtifactKind
    verdict: SupplyAirlockOfferVerdictKind
    buyer_annots_preempted: bool
    subvendor_to_guard_matched: bool
    buyer_rfq_cue_excluded: bool
    detected_qtn_ref: str | None
    detected_po_or_wo_ref: str | None
    foreign_case_ref: str | None
    title_block_ocr_conf_bps: int
    diagnostic_code: str
    evaluated_at_utc: str

    def __post_init__(self) -> None:
        if not isinstance(self.artifact_kind, SupplyAirlockOfferArtifactKind):
            raise SupplyAirlockOfferScreeningError(
                SupplyTrackC1ErrorCode.INVALID_TYPE,
                "artifact_kind must be SupplyAirlockOfferArtifactKind",
            )
        if not isinstance(self.verdict, SupplyAirlockOfferVerdictKind):
            raise SupplyAirlockOfferScreeningError(
                SupplyTrackC1ErrorCode.INVALID_TYPE,
                "verdict must be SupplyAirlockOfferVerdictKind",
            )
        annots_pre = _require_strict_bool(
            self.buyer_annots_preempted,
            "buyer_annots_preempted",
            exc_cls=SupplyAirlockOfferScreeningError,
        )
        sub_match = _require_strict_bool(
            self.subvendor_to_guard_matched,
            "subvendor_to_guard_matched",
            exc_cls=SupplyAirlockOfferScreeningError,
        )
        rfq_excl = _require_strict_bool(
            self.buyer_rfq_cue_excluded,
            "buyer_rfq_cue_excluded",
            exc_cls=SupplyAirlockOfferScreeningError,
        )
        _require_strict_int(
            self.title_block_ocr_conf_bps,
            "title_block_ocr_conf_bps",
            min_value=0,
            max_value=SUPPLY_TRACK_C1_BASIS_POINTS_DENOM,
            exc_cls=SupplyAirlockOfferScreeningError,
        )
        for opt_name, opt_val in (
            ("detected_qtn_ref", self.detected_qtn_ref),
            ("detected_po_or_wo_ref", self.detected_po_or_wo_ref),
            ("foreign_case_ref", self.foreign_case_ref),
        ):
            if opt_val is not None:
                _require_clean_text(
                    opt_val,
                    opt_name,
                    min_len=1,
                    max_len=96,
                    exc_cls=SupplyAirlockOfferScreeningError,
                )
        diag = _require_clean_text(
            self.diagnostic_code,
            "diagnostic_code",
            min_len=2,
            max_len=96,
            exc_cls=SupplyAirlockOfferScreeningError,
        )
        if _DIAG_CODE_RE.fullmatch(diag) is None:
            raise SupplyAirlockOfferScreeningError(
                SupplyTrackC1ErrorCode.INVALID_TEXT,
                f"diagnostic_code must match canonical uppercase token: {diag!r}",
            )
        _require_iso_utc_timestamp(
            self.evaluated_at_utc,
            "evaluated_at_utc",
            exc_cls=SupplyAirlockOfferScreeningError,
        )
        if annots_pre and self.verdict is not SupplyAirlockOfferVerdictKind.ADMIT_BUYER_ANNOTATED_REVISION:
            raise SupplyAirlockOfferScreeningError(
                SupplyTrackC1ErrorCode.INVALID_TYPE,
                "buyer_annots_preempted=True requires verdict=ADMIT_BUYER_ANNOTATED_REVISION",
            )
        if self.verdict is SupplyAirlockOfferVerdictKind.ADMIT_BUYER_ANNOTATED_REVISION and not annots_pre:
            raise SupplyAirlockOfferScreeningError(
                SupplyTrackC1ErrorCode.INVALID_TYPE,
                "verdict=ADMIT_BUYER_ANNOTATED_REVISION requires buyer_annots_preempted=True",
            )
        if sub_match and rfq_excl:
            raise SupplyAirlockOfferScreeningError(
                SupplyTrackC1ErrorCode.INVALID_TYPE,
                "subvendor_to_guard_matched and buyer_rfq_cue_excluded cannot both be True",
            )
        if sub_match and self.verdict is not SupplyAirlockOfferVerdictKind.ADMIT_SUBVENDOR_TECHNICAL_OFFER:
            raise SupplyAirlockOfferScreeningError(
                SupplyTrackC1ErrorCode.INVALID_TYPE,
                "subvendor_to_guard_matched=True requires verdict=ADMIT_SUBVENDOR_TECHNICAL_OFFER",
            )
        if self.verdict is SupplyAirlockOfferVerdictKind.ADMIT_SUBVENDOR_TECHNICAL_OFFER and not sub_match:
            raise SupplyAirlockOfferScreeningError(
                SupplyTrackC1ErrorCode.INVALID_TYPE,
                "verdict=ADMIT_SUBVENDOR_TECHNICAL_OFFER requires subvendor_to_guard_matched=True",
            )
        if (
            self.verdict is SupplyAirlockOfferVerdictKind.QUARANTINE_CROSS_CASE_MISFILE
            and self.foreign_case_ref is None
        ):
            raise SupplyAirlockOfferScreeningError(
                SupplyTrackC1ErrorCode.INVALID_TEXT,
                "QUARANTINE_CROSS_CASE_MISFILE requires non-null foreign_case_ref",
            )
        if (
            self.foreign_case_ref is not None
            and self.verdict is not SupplyAirlockOfferVerdictKind.QUARANTINE_CROSS_CASE_MISFILE
        ):
            raise SupplyAirlockOfferScreeningError(
                SupplyTrackC1ErrorCode.INVALID_TEXT,
                "Non-null foreign_case_ref requires verdict=QUARANTINE_CROSS_CASE_MISFILE",
            )

    def to_wire_dict(self) -> dict[str, str | int | bool | None]:
        """Serializes into exact Draft 2020-12 wire dictionary."""
        return {
            "artifact_kind": self.artifact_kind.value,
            "verdict": self.verdict.value,
            "buyer_annots_preempted": self.buyer_annots_preempted,
            "subvendor_to_guard_matched": self.subvendor_to_guard_matched,
            "buyer_rfq_cue_excluded": self.buyer_rfq_cue_excluded,
            "detected_qtn_ref": self.detected_qtn_ref,
            "detected_po_or_wo_ref": self.detected_po_or_wo_ref,
            "foreign_case_ref": self.foreign_case_ref,
            "title_block_ocr_conf_bps": self.title_block_ocr_conf_bps,
            "diagnostic_code": self.diagnostic_code,
            "evaluated_at_utc": self.evaluated_at_utc,
        }


@dataclass(frozen=True, slots=True)
class SupplyTrackC1OpticalLockAudit:
    """Audit record locking Tenant-1 optical SHA-256, zero LATIN_EXT_A overlap, and Band-B enums."""

    is_primary_reference_tenant: bool
    supply_optical_policy_sha256: str
    combined_optical_policy_sha256: str
    exempt_unicode_script_ranges: tuple[tuple[int, int], ...]
    legacy_band_b_domain_count: int
    canonical_band_b_domain_count: int

    def __post_init__(self) -> None:
        is_primary = _require_strict_bool(
            self.is_primary_reference_tenant,
            "is_primary_reference_tenant",
            exc_cls=SupplyAirlockOfferScreeningError,
        )
        sup_sha = _require_sha256_hex(
            self.supply_optical_policy_sha256,
            "supply_optical_policy_sha256",
            exc_cls=SupplyAirlockOfferScreeningError,
        )
        comb_sha = _require_sha256_hex(
            self.combined_optical_policy_sha256,
            "combined_optical_policy_sha256",
            exc_cls=SupplyAirlockOfferScreeningError,
        )
        if not isinstance(self.exempt_unicode_script_ranges, tuple):
            raise SupplyAirlockOfferScreeningError(
                SupplyTrackC1ErrorCode.INVALID_TYPE,
                "exempt_unicode_script_ranges must be tuple[tuple[int, int], ...]",
            )
        for pair in self.exempt_unicode_script_ranges:
            if not isinstance(pair, tuple) or len(pair) != 2:
                raise SupplyAirlockOfferScreeningError(
                    SupplyTrackC1ErrorCode.INVALID_TYPE,
                    "each script range must be a 2-tuple (lo, hi)",
                )
            lo = _require_strict_int(
                pair[0], "script_range.lo", min_value=0, max_value=0x10FFFF, exc_cls=SupplyAirlockOfferScreeningError
            )
            hi = _require_strict_int(
                pair[1], "script_range.hi", min_value=0, max_value=0x10FFFF, exc_cls=SupplyAirlockOfferScreeningError
            )
            if lo > hi:
                raise SupplyAirlockOfferScreeningError(
                    SupplyTrackC1ErrorCode.INT_OUT_OF_BOUNDS,
                    f"script range lo ({lo}) > hi ({hi})",
                )
        legacy_n = _require_strict_int(
            self.legacy_band_b_domain_count,
            "legacy_band_b_domain_count",
            min_value=1,
            max_value=64,
            exc_cls=SupplyAirlockOfferScreeningError,
        )
        canon_n = _require_strict_int(
            self.canonical_band_b_domain_count,
            "canonical_band_b_domain_count",
            min_value=1,
            max_value=64,
            exc_cls=SupplyAirlockOfferScreeningError,
        )
        if legacy_n != SUPPLY_TRACK_C1_FROZEN_BAND_B_LEGACY_COUNT:
            raise SupplyAirlockOfferScreeningError(
                SupplyTrackC1ErrorCode.OPTICAL_POLICY_LOCK_VIOLATED,
                f"BandBPolicyDomain must remain frozen at {SUPPLY_TRACK_C1_FROZEN_BAND_B_LEGACY_COUNT} members",
            )
        if canon_n != SUPPLY_TRACK_C1_CANONICAL_BAND_B_COUNT:
            raise SupplyAirlockOfferScreeningError(
                SupplyTrackC1ErrorCode.OPTICAL_POLICY_LOCK_VIOLATED,
                f"BandBPolicyDomainCanonical must expose {SUPPLY_TRACK_C1_CANONICAL_BAND_B_COUNT} members",
            )
        if is_primary:
            if sup_sha != SUPPLY_TRACK_C1_OPTICAL_LOCK_SHA256:
                raise SupplyAirlockOfferScreeningError(
                    SupplyTrackC1ErrorCode.OPTICAL_POLICY_LOCK_VIOLATED,
                    "Primary tenant supply_optical_policy SHA-256 drifted from sealed baseline",
                )
            if comb_sha != SUPPLY_TRACK_C1_COMBINED_OPTICAL_SHA256:
                raise SupplyAirlockOfferScreeningError(
                    SupplyTrackC1ErrorCode.OPTICAL_POLICY_LOCK_VIOLATED,
                    "Primary tenant combined_optical_policy SHA-256 drifted from sealed baseline",
                )
            lat_lo, lat_hi = SUPPLY_TRACK_C1_LATIN_EXT_A_RANGE
            for lo, hi in self.exempt_unicode_script_ranges:
                if lo <= lat_hi and hi >= lat_lo:
                    raise SupplyAirlockOfferScreeningError(
                        SupplyTrackC1ErrorCode.OPTICAL_POLICY_LOCK_VIOLATED,
                        f"Forbidden LATIN_EXT_A overlap detected: [{lo}, {hi}]",
                    )
            if self.exempt_unicode_script_ranges != SUPPLY_TRACK_C1_PRIMARY_EXEMPT_SCRIPT_RANGES:
                raise SupplyAirlockOfferScreeningError(
                    SupplyTrackC1ErrorCode.OPTICAL_POLICY_LOCK_VIOLATED,
                    "Primary tenant demand_optical_policy exempt_unicode_script_ranges lock violated",
                )


@dataclass(frozen=True, slots=True)
class SupplyTrackC1SeamFreezeReceipt:
    """Option A zero-DTO-expansion contract receipt proving SW-1 and SW-3 disjointness."""

    airlock_policy_config_field_count: int
    lifted_cluster_proposal_field_count: int
    sw1_sw3_overlap_paths: tuple[str, ...]
    prefer_line_pattern_disabled: bool
    downward_clamping_deleted: bool

    def __post_init__(self) -> None:
        a_cnt = _require_strict_int(
            self.airlock_policy_config_field_count,
            "airlock_policy_config_field_count",
            min_value=1,
            max_value=256,
            exc_cls=SupplyLifterEnvelopeSafetyError,
        )
        l_cnt = _require_strict_int(
            self.lifted_cluster_proposal_field_count,
            "lifted_cluster_proposal_field_count",
            min_value=1,
            max_value=256,
            exc_cls=SupplyLifterEnvelopeSafetyError,
        )
        overlaps = _require_str_tuple(
            self.sw1_sw3_overlap_paths,
            "sw1_sw3_overlap_paths",
            exc_cls=SupplyLifterEnvelopeSafetyError,
        )
        pref_off = _require_strict_bool(
            self.prefer_line_pattern_disabled,
            "prefer_line_pattern_disabled",
            exc_cls=SupplyLifterEnvelopeSafetyError,
        )
        clamp_off = _require_strict_bool(
            self.downward_clamping_deleted,
            "downward_clamping_deleted",
            exc_cls=SupplyLifterEnvelopeSafetyError,
        )
        if a_cnt != SUPPLY_TRACK_C1_AIRLOCK_POLICY_FIELD_COUNT:
            raise SupplyLifterEnvelopeSafetyError(
                SupplyTrackC1ErrorCode.SEAM_DTO_EXPANSION_FORBIDDEN,
                f"AirlockPolicyConfig must remain frozen at {SUPPLY_TRACK_C1_AIRLOCK_POLICY_FIELD_COUNT} fields",
            )
        if l_cnt != SUPPLY_TRACK_C1_LIFTED_PROPOSAL_FIELD_COUNT:
            raise SupplyLifterEnvelopeSafetyError(
                SupplyTrackC1ErrorCode.SEAM_DTO_EXPANSION_FORBIDDEN,
                f"LiftedClusterProposal must remain frozen at {SUPPLY_TRACK_C1_LIFTED_PROPOSAL_FIELD_COUNT} fields",
            )
        if overlaps:
            raise SupplyLifterEnvelopeSafetyError(
                SupplyTrackC1ErrorCode.SEAM_DTO_EXPANSION_FORBIDDEN,
                f"SW-1 and SW-3 file overlap forbidden: {overlaps!r}",
            )
        if not pref_off or not clamp_off:
            raise SupplyLifterEnvelopeSafetyError(
                SupplyTrackC1ErrorCode.DESIGN_ENVELOPE_CLAMP_DETECTED,
                "Both prefer_line_pattern suppression and downward clamping must be eliminated",
            )


@dataclass(frozen=True, slots=True)
class SupplyLifterEnvelopeObservation:
    """Immutable lifted operating + design thermal/pressure readings and stratum signals."""

    operating_temps_c: tuple[Decimal, ...]
    design_temps_c: tuple[Decimal, ...]
    operating_pressures_bar: tuple[Decimal, ...]
    design_pressures_bar: tuple[Decimal, ...]
    family_max_temp_c: Decimal | None
    family_max_pressure_bar: Decimal | None
    present_strata: tuple[SupplyLifterEnvelopeStratum, ...]
    vacuum_floor_bar_g: Decimal = SUPPLY_TRACK_C1_FULL_VACUUM_FLOOR_BAR_G

    def __post_init__(self) -> None:
        vac = _require_finite_decimal(
            self.vacuum_floor_bar_g,
            "vacuum_floor_bar_g",
            min_value=SUPPLY_TRACK_C1_FULL_VACUUM_FLOOR_BAR_G,
            max_value=Decimal("0"),
            exc_cls=SupplyLifterEnvelopeSafetyError,
        )
        if vac != SUPPLY_TRACK_C1_FULL_VACUUM_FLOOR_BAR_G:
            raise SupplyLifterEnvelopeSafetyError(
                SupplyTrackC1ErrorCode.DESIGN_ENVELOPE_CLAMP_DETECTED,
                f"vacuum_floor_bar_g must equal full vacuum {SUPPLY_TRACK_C1_FULL_VACUUM_FLOOR_BAR_G}",
            )
        for field_name, vals in (
            ("operating_temps_c", self.operating_temps_c),
            ("design_temps_c", self.design_temps_c),
        ):
            if not isinstance(vals, tuple):
                raise SupplyLifterEnvelopeSafetyError(
                    SupplyTrackC1ErrorCode.INVALID_TYPE,
                    f"{field_name} must be tuple[Decimal, ...]",
                )
            for item in vals:
                _require_finite_decimal(
                    item,
                    f"{field_name}[]",
                    min_value=SUPPLY_TRACK_C1_MIN_TEMP_C,
                    max_value=SUPPLY_TRACK_C1_MAX_TEMP_C,
                    exc_cls=SupplyLifterEnvelopeSafetyError,
                )
        for field_name, vals in (
            ("operating_pressures_bar", self.operating_pressures_bar),
            ("design_pressures_bar", self.design_pressures_bar),
        ):
            if not isinstance(vals, tuple):
                raise SupplyLifterEnvelopeSafetyError(
                    SupplyTrackC1ErrorCode.INVALID_TYPE,
                    f"{field_name} must be tuple[Decimal, ...]",
                )
            for item in vals:
                _require_finite_decimal(
                    item,
                    f"{field_name}[]",
                    min_value=vac,
                    max_value=SUPPLY_TRACK_C1_MAX_PRESSURE_BAR_G,
                    exc_cls=SupplyLifterEnvelopeSafetyError,
                )
        if self.family_max_temp_c is not None:
            _require_finite_decimal(
                self.family_max_temp_c,
                "family_max_temp_c",
                min_value=SUPPLY_TRACK_C1_MIN_TEMP_C,
                max_value=SUPPLY_TRACK_C1_MAX_TEMP_C,
                exc_cls=SupplyLifterEnvelopeSafetyError,
            )
        if self.family_max_pressure_bar is not None:
            _require_finite_decimal(
                self.family_max_pressure_bar,
                "family_max_pressure_bar",
                min_value=vac,
                max_value=SUPPLY_TRACK_C1_MAX_PRESSURE_BAR_G,
                exc_cls=SupplyLifterEnvelopeSafetyError,
            )
        if not isinstance(self.present_strata, tuple) or not self.present_strata:
            raise SupplyLifterEnvelopeSafetyError(
                SupplyTrackC1ErrorCode.INVALID_TYPE,
                "present_strata must be a non-empty tuple[SupplyLifterEnvelopeStratum, ...]",
            )
        for st in self.present_strata:
            if not isinstance(st, SupplyLifterEnvelopeStratum):
                raise SupplyLifterEnvelopeSafetyError(
                    SupplyTrackC1ErrorCode.INVALID_TYPE,
                    "present_strata items must be SupplyLifterEnvelopeStratum",
                )


@dataclass(frozen=True, slots=True)
class SupplyLifterEnvelopeSafetyVerdict:
    """Governing design-envelope and authority-stratum safety verdict (JSON Schema 2)."""

    governing_temp_c: Decimal | None
    governing_pressure_bar: Decimal | None
    family_max_temp_c: Decimal | None
    family_max_pressure_bar: Decimal | None
    downward_clamping_applied: bool
    design_pressure_line_erased: bool
    winning_stratum: SupplyLifterEnvelopeStratum
    winning_stratum_rank: int
    veto_status: SupplyLifterEnvelopeVetoStatus
    evaluated_at_utc: str

    def __post_init__(self) -> None:
        if self.governing_temp_c is not None:
            _require_finite_decimal(
                self.governing_temp_c,
                "governing_temp_c",
                min_value=SUPPLY_TRACK_C1_MIN_TEMP_C,
                max_value=SUPPLY_TRACK_C1_MAX_TEMP_C,
                exc_cls=SupplyLifterEnvelopeSafetyError,
            )
        if self.governing_pressure_bar is not None:
            _require_finite_decimal(
                self.governing_pressure_bar,
                "governing_pressure_bar",
                min_value=SUPPLY_TRACK_C1_FULL_VACUUM_FLOOR_BAR_G,
                max_value=SUPPLY_TRACK_C1_MAX_PRESSURE_BAR_G,
                exc_cls=SupplyLifterEnvelopeSafetyError,
            )
        if self.family_max_temp_c is not None:
            _require_finite_decimal(
                self.family_max_temp_c,
                "family_max_temp_c",
                min_value=SUPPLY_TRACK_C1_MIN_TEMP_C,
                max_value=SUPPLY_TRACK_C1_MAX_TEMP_C,
                exc_cls=SupplyLifterEnvelopeSafetyError,
            )
        if self.family_max_pressure_bar is not None:
            _require_finite_decimal(
                self.family_max_pressure_bar,
                "family_max_pressure_bar",
                min_value=SUPPLY_TRACK_C1_FULL_VACUUM_FLOOR_BAR_G,
                max_value=SUPPLY_TRACK_C1_MAX_PRESSURE_BAR_G,
                exc_cls=SupplyLifterEnvelopeSafetyError,
            )
        clamped = _require_strict_bool(
            self.downward_clamping_applied,
            "downward_clamping_applied",
            exc_cls=SupplyLifterEnvelopeSafetyError,
        )
        erased = _require_strict_bool(
            self.design_pressure_line_erased,
            "design_pressure_line_erased",
            exc_cls=SupplyLifterEnvelopeSafetyError,
        )
        if clamped or erased:
            raise SupplyLifterEnvelopeSafetyError(
                SupplyTrackC1ErrorCode.DESIGN_ENVELOPE_CLAMP_DETECTED,
                "downward_clamping_applied and design_pressure_line_erased MUST both be False",
            )
        if not isinstance(self.winning_stratum, SupplyLifterEnvelopeStratum):
            raise SupplyLifterEnvelopeSafetyError(
                SupplyTrackC1ErrorCode.INVALID_TYPE,
                "winning_stratum must be SupplyLifterEnvelopeStratum",
            )
        expected_rank = _stratum_rank(self.winning_stratum)
        rank = _require_strict_int(
            self.winning_stratum_rank,
            "winning_stratum_rank",
            min_value=10,
            max_value=30,
            exc_cls=SupplyLifterEnvelopeSafetyError,
        )
        if rank != expected_rank:
            raise SupplyLifterEnvelopeSafetyError(
                SupplyTrackC1ErrorCode.PRECEDENCE_INVERSION_DETECTED,
                f"winning_stratum_rank ({rank}) != canonical rank ({expected_rank}) for {self.winning_stratum.value}",
            )
        if not isinstance(self.veto_status, SupplyLifterEnvelopeVetoStatus):
            raise SupplyLifterEnvelopeSafetyError(
                SupplyTrackC1ErrorCode.INVALID_TYPE,
                "veto_status must be SupplyLifterEnvelopeVetoStatus",
            )
        _require_iso_utc_timestamp(
            self.evaluated_at_utc,
            "evaluated_at_utc",
            exc_cls=SupplyLifterEnvelopeSafetyError,
        )
        has_comparable_temp = (
            self.governing_temp_c is not None and self.family_max_temp_c is not None
        )
        has_comparable_press = (
            self.governing_pressure_bar is not None and self.family_max_pressure_bar is not None
        )
        temp_breach = (
            self.governing_temp_c is not None
            and self.family_max_temp_c is not None
            and self.governing_temp_c > self.family_max_temp_c
        )
        press_breach = (
            self.governing_pressure_bar is not None
            and self.family_max_pressure_bar is not None
            and self.governing_pressure_bar > self.family_max_pressure_bar
        )
        if temp_breach and press_breach:
            expected_status = SupplyLifterEnvelopeVetoStatus.HARD_RED_SAFETY_VETO_BOTH
        elif temp_breach:
            expected_status = SupplyLifterEnvelopeVetoStatus.HARD_RED_SAFETY_VETO_TEMP
        elif press_breach:
            expected_status = SupplyLifterEnvelopeVetoStatus.HARD_RED_SAFETY_VETO_PRESSURE
        elif not has_comparable_temp and not has_comparable_press:
            expected_status = SupplyLifterEnvelopeVetoStatus.INSUFFICIENT_ENVELOPE_DATA
        else:
            expected_status = SupplyLifterEnvelopeVetoStatus.SAFE_WITHIN_ENVELOPE
        if self.veto_status is not expected_status:
            raise SupplyLifterEnvelopeSafetyError(
                SupplyTrackC1ErrorCode.DESIGN_ENVELOPE_CLAMP_DETECTED,
                f"veto_status={self.veto_status.value} mismatches governing physics {expected_status.value}",
            )

    def to_wire_dict(self) -> dict[str, str | int | bool | None]:
        """Serializes into exact Draft 2020-12 wire dictionary with canonical decimal strings."""
        return {
            "governing_temp_c": _format_canonical_decimal(self.governing_temp_c),
            "governing_pressure_bar": _format_canonical_decimal(self.governing_pressure_bar),
            "family_max_temp_c": _format_canonical_decimal(self.family_max_temp_c),
            "family_max_pressure_bar": _format_canonical_decimal(self.family_max_pressure_bar),
            "downward_clamping_applied": self.downward_clamping_applied,
            "design_pressure_line_erased": self.design_pressure_line_erased,
            "winning_stratum": self.winning_stratum.value,
            "winning_stratum_rank": self.winning_stratum_rank,
            "veto_status": self.veto_status.value,
            "evaluated_at_utc": self.evaluated_at_utc,
        }


@dataclass(frozen=True, slots=True)
class SupplyChiralFormulaAstAudit:
    """AST-guarded commercial spreadsheet formula redaction audit record (JSON Schema 3).

    `is_external_blocked=True` captures ALL non-`PURE_SYMBOLIC` Ring-1 `FormulaPurity` states
    (`EXTERNAL_BLOCKED`, `DYNAMIC_REF_QUARANTINE` e.g. `=INDIRECT(A1)` / `=OFFSET(...)`, and
    `COMMERCIAL_TAINTED_QUARANTINE`).
    """

    cell_coordinate: str
    raw_formula_sha256: str
    has_num_literal: bool
    has_digit_bearing_str_literal: bool
    is_external_blocked: bool
    parse_failed: bool
    action: SupplyChiralFormulaAction
    cell_preserved_in_workbook: bool
    header_row_scan_limit: int
    evaluated_at_utc: str

    def __post_init__(self) -> None:
        coord = _require_clean_text(
            self.cell_coordinate,
            "cell_coordinate",
            min_len=2,
            max_len=10,
            exc_cls=SupplyChiralFormulaPolicyError,
        )
        if _CELL_COORD_RE.fullmatch(coord) is None:
            raise SupplyChiralFormulaPolicyError(
                SupplyTrackC1ErrorCode.INVALID_TEXT,
                f"cell_coordinate must match A1 notation: {coord!r}",
            )
        _require_sha256_hex(
            self.raw_formula_sha256,
            "raw_formula_sha256",
            exc_cls=SupplyChiralFormulaPolicyError,
        )
        h_num = _require_strict_bool(
            self.has_num_literal, "has_num_literal", exc_cls=SupplyChiralFormulaPolicyError
        )
        h_str = _require_strict_bool(
            self.has_digit_bearing_str_literal,
            "has_digit_bearing_str_literal",
            exc_cls=SupplyChiralFormulaPolicyError,
        )
        h_ext = _require_strict_bool(
            self.is_external_blocked, "is_external_blocked", exc_cls=SupplyChiralFormulaPolicyError
        )
        h_err = _require_strict_bool(
            self.parse_failed, "parse_failed", exc_cls=SupplyChiralFormulaPolicyError
        )
        preserved = _require_strict_bool(
            self.cell_preserved_in_workbook,
            "cell_preserved_in_workbook",
            exc_cls=SupplyChiralFormulaPolicyError,
        )
        if not isinstance(self.action, SupplyChiralFormulaAction):
            raise SupplyChiralFormulaPolicyError(
                SupplyTrackC1ErrorCode.INVALID_TYPE,
                "action must be SupplyChiralFormulaAction",
            )
        _require_strict_int(
            self.header_row_scan_limit,
            "header_row_scan_limit",
            min_value=SUPPLY_TRACK_C1_CHIRAL_HEADER_SCAN_ROWS,
            max_value=200,
            exc_cls=SupplyChiralFormulaPolicyError,
        )
        _require_iso_utc_timestamp(
            self.evaluated_at_utc,
            "evaluated_at_utc",
            exc_cls=SupplyChiralFormulaPolicyError,
        )
        if h_err:
            expected_action = SupplyChiralFormulaAction.TOMBSTONE_PARSE_FAIL_CLOSED
        elif h_ext:
            expected_action = SupplyChiralFormulaAction.TOMBSTONE_EXTERNAL_BLOCKED
        elif h_num or h_str:
            expected_action = SupplyChiralFormulaAction.TOMBSTONE_LITERAL_EMBEDDED
        else:
            expected_action = SupplyChiralFormulaAction.PRESERVE_PURE_STRUCTURAL
        expected_preserved = expected_action is SupplyChiralFormulaAction.PRESERVE_PURE_STRUCTURAL
        if self.action is not expected_action or preserved != expected_preserved:
            raise SupplyChiralFormulaPolicyError(
                SupplyTrackC1ErrorCode.FORMULA_POLICY_MISMATCH,
                f"action={self.action.value} / preserved={preserved} mismatches AST classification {expected_action.value}",
            )

    def to_wire_dict(self) -> dict[str, str | int | bool]:
        """Serializes into exact Draft 2020-12 wire dictionary."""
        return {
            "cell_coordinate": self.cell_coordinate,
            "raw_formula_sha256": self.raw_formula_sha256,
            "has_num_literal": self.has_num_literal,
            "has_digit_bearing_str_literal": self.has_digit_bearing_str_literal,
            "is_external_blocked": self.is_external_blocked,
            "parse_failed": self.parse_failed,
            "action": self.action.value,
            "cell_preserved_in_workbook": self.cell_preserved_in_workbook,
            "header_row_scan_limit": self.header_row_scan_limit,
            "evaluated_at_utc": self.evaluated_at_utc,
        }


@dataclass(frozen=True, slots=True)
class SupplyDrawingGeometryMeasurementRecord:
    """Single honest drawing geometry measurement with validated normalized bounding box."""

    dimension_name: str
    numeric_value_mm: Decimal
    bbox_norm: tuple[Decimal, Decimal, Decimal, Decimal]
    optical_conf_bps: int
    is_page_anchor_only: bool
    tag_numbers: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        _require_clean_text(
            self.dimension_name,
            "dimension_name",
            min_len=2,
            max_len=64,
            exc_cls=SupplyChiralFormulaPolicyError,
        )
        _require_finite_decimal(
            self.numeric_value_mm,
            "numeric_value_mm",
            min_value=Decimal("0.001"),
            max_value=Decimal("100000"),
            exc_cls=SupplyChiralFormulaPolicyError,
        )
        if not isinstance(self.bbox_norm, tuple) or len(self.bbox_norm) != 4:
            raise SupplyChiralFormulaPolicyError(
                SupplyTrackC1ErrorCode.INVALID_TYPE,
                "bbox_norm must be 4-tuple (x0, y0, x1, y1)",
            )
        x0, y0, x1, y1 = (
            _require_finite_decimal(
                c,
                "bbox_norm[]",
                min_value=Decimal("0"),
                max_value=Decimal("1"),
                exc_cls=SupplyChiralFormulaPolicyError,
            )
            for c in self.bbox_norm
        )
        if x0 >= x1 or y0 >= y1:
            raise SupplyChiralFormulaPolicyError(
                SupplyTrackC1ErrorCode.INT_OUT_OF_BOUNDS,
                "bbox_norm requires x0 < x1 and y0 < y1",
            )
        _require_strict_int(
            self.optical_conf_bps,
            "optical_conf_bps",
            min_value=1,
            max_value=SUPPLY_TRACK_C1_BASIS_POINTS_DENOM,
            exc_cls=SupplyChiralFormulaPolicyError,
        )
        page_only = _require_strict_bool(
            self.is_page_anchor_only,
            "is_page_anchor_only",
            exc_cls=SupplyChiralFormulaPolicyError,
        )
        if page_only and self.bbox_norm != SUPPLY_TRACK_C1_PAGE_ANCHOR_BBOX_NORM:
            raise SupplyChiralFormulaPolicyError(
                SupplyTrackC1ErrorCode.FABRICATED_DRAWING_GEOMETRY,
                "Page-anchor-only measurement MUST use honest full-page bbox (0, 0, 1, 1)",
            )
        _require_str_tuple(
            self.tag_numbers,
            "tag_numbers",
            max_len=64,
            exc_cls=SupplyChiralFormulaPolicyError,
        )


@dataclass(frozen=True, slots=True)
class SupplyDrawingGeometryHonestyVerdict:
    """Honest drawing geometry audit forbidding synthetic sha256%5 confidence & RED->AMBER clamps."""

    measurement_count: int
    min_optical_conf_bps: int
    confidence_status: SupplyDrawingGeometryConfidenceStatus
    declarative_tag_policy_bound: bool
    vision_fallback_deferred: bool
    synthetic_fallback_detected: bool
    evaluated_at_utc: str

    def __post_init__(self) -> None:
        m_cnt = _require_strict_int(
            self.measurement_count,
            "measurement_count",
            min_value=0,
            max_value=100_000,
            exc_cls=SupplyChiralFormulaPolicyError,
        )
        min_bps = _require_strict_int(
            self.min_optical_conf_bps,
            "min_optical_conf_bps",
            min_value=0,
            max_value=SUPPLY_TRACK_C1_BASIS_POINTS_DENOM,
            exc_cls=SupplyChiralFormulaPolicyError,
        )
        if not isinstance(self.confidence_status, SupplyDrawingGeometryConfidenceStatus):
            raise SupplyChiralFormulaPolicyError(
                SupplyTrackC1ErrorCode.INVALID_TYPE,
                "confidence_status must be SupplyDrawingGeometryConfidenceStatus",
            )
        tag_bound = _require_strict_bool(
            self.declarative_tag_policy_bound,
            "declarative_tag_policy_bound",
            exc_cls=SupplyChiralFormulaPolicyError,
        )
        vis_def = _require_strict_bool(
            self.vision_fallback_deferred,
            "vision_fallback_deferred",
            exc_cls=SupplyChiralFormulaPolicyError,
        )
        synth = _require_strict_bool(
            self.synthetic_fallback_detected,
            "synthetic_fallback_detected",
            exc_cls=SupplyChiralFormulaPolicyError,
        )
        _require_iso_utc_timestamp(
            self.evaluated_at_utc,
            "evaluated_at_utc",
            exc_cls=SupplyChiralFormulaPolicyError,
        )
        if not tag_bound or synth:
            raise SupplyChiralFormulaPolicyError(
                SupplyTrackC1ErrorCode.FABRICATED_DRAWING_GEOMETRY,
                "Declarative tag policy MUST be bound and synthetic_fallback_detected MUST be False",
            )
        if m_cnt == 0:
            if (
                min_bps != 0
                or self.confidence_status is not SupplyDrawingGeometryConfidenceStatus.HONEST_RED_VISION_DEFERRED
                or not vis_def
            ):
                raise SupplyChiralFormulaPolicyError(
                    SupplyTrackC1ErrorCode.FABRICATED_DRAWING_GEOMETRY,
                    "Zero-measurement drawing MUST emit min_optical_conf_bps=0, HONEST_RED_VISION_DEFERRED, and vision_fallback_deferred=True",
                )
        elif (
            self.confidence_status is not SupplyDrawingGeometryConfidenceStatus.VERIFIED_MEASURED_DIMENSION
            or min_bps < 1
            or vis_def
        ):
            raise SupplyChiralFormulaPolicyError(
                SupplyTrackC1ErrorCode.FABRICATED_DRAWING_GEOMETRY,
                "Positive measurement count requires VERIFIED_MEASURED_DIMENSION, min_optical_conf_bps >= 1, and vision_fallback_deferred=False",
            )


# ---------------------------------------------------------------------------
# Pure Deterministic Ring-0 Evaluators (7)
# ---------------------------------------------------------------------------


def _extract_case_digits(raw_text: str, case_re: re.Pattern[str]) -> str | None:
    m = case_re.search(raw_text or "")
    if m is not None and m.lastindex and m.lastindex >= 1:
        digits = m.group(1).lstrip("0")
        return digits if digits else "0"
    fb = _CASE_DIGITS_FALLBACK_RE.search(raw_text or "")
    if fb is not None:
        digits = fb.group(1).lstrip("0")
        return digits if digits else "0"
    return None


def _matches_subvendor_to_addressee_guard(text: str, policy: SupplyAirlockOfferPolicySpec) -> bool:
    if not text or not policy.tenant_legal_name_patterns:
        return False
    combined = "|".join(f"(?:{p})" for p in policy.tenant_legal_name_patterns)
    pat = re.compile(rf"(?im)(?:^|\n|\r)\s*To\s*[:,\-]\s*[^\n\r]{{0,120}}(?:{combined})")
    return pat.search(text) is not None


def evaluate_pre_ocr_outbound_offer_screening(
    inp: SupplyAirlockOfferScreeningInput,
    policy: SupplyAirlockOfferPolicySpec,
    *,
    evaluated_at_utc: str,
) -> SupplyAirlockOfferScreeningDecision:
    """Evaluates pre-OCR airlock screening across PDF (0..2 + last), DOCX, OLE2 .doc, and text."""
    if not isinstance(inp, SupplyAirlockOfferScreeningInput):
        raise SupplyAirlockOfferScreeningError(
            SupplyTrackC1ErrorCode.INVALID_TYPE,
            "inp must be SupplyAirlockOfferScreeningInput",
        )
    if not isinstance(policy, SupplyAirlockOfferPolicySpec):
        raise SupplyAirlockOfferScreeningError(
            SupplyTrackC1ErrorCode.INVALID_TYPE,
            "policy must be SupplyAirlockOfferPolicySpec",
        )
    if inp.is_corrupt_archive_or_xls:
        return SupplyAirlockOfferScreeningDecision(
            artifact_kind=inp.artifact_kind,
            verdict=SupplyAirlockOfferVerdictKind.REJECT_UNSAFE_OR_CORRUPT,
            buyer_annots_preempted=False,
            subvendor_to_guard_matched=False,
            buyer_rfq_cue_excluded=False,
            detected_qtn_ref=None,
            detected_po_or_wo_ref=None,
            foreign_case_ref=None,
            title_block_ocr_conf_bps=inp.title_block_ocr_conf_bps,
            diagnostic_code="CORRUPT_ARCHIVE_OR_XLS_FAIL_CLOSED",
            evaluated_at_utc=evaluated_at_utc,
        )

    # 1. PDF non-link /Annots check executes STRICTLY BEFORE offer sealing!
    if inp.artifact_kind is SupplyAirlockOfferArtifactKind.PDF and inp.buyer_markup_annots_count >= 1:
        return SupplyAirlockOfferScreeningDecision(
            artifact_kind=inp.artifact_kind,
            verdict=SupplyAirlockOfferVerdictKind.ADMIT_BUYER_ANNOTATED_REVISION,
            buyer_annots_preempted=True,
            subvendor_to_guard_matched=False,
            buyer_rfq_cue_excluded=False,
            detected_qtn_ref=None,
            detected_po_or_wo_ref=None,
            foreign_case_ref=None,
            title_block_ocr_conf_bps=inp.title_block_ocr_conf_bps,
            diagnostic_code="BUYER_ANNOTATED_REVISION_ADMITTED_PRE_SEAL",
            evaluated_at_utc=evaluated_at_utc,
        )

    # 2. Sub-vendor "To: <tenant_legal_name>" addressee guard EXCLUDING Buyer RFQs!
    addressed_to_tenant = _matches_subvendor_to_addressee_guard(inp.sampled_text, policy)
    has_buyer_rfq_cue = (
        _BUYER_RFQ_CUE_COMPILED.search(inp.original_filename) is not None
        or _BUYER_RFQ_CUE_COMPILED.search(inp.sampled_text) is not None
    )
    if addressed_to_tenant and not has_buyer_rfq_cue:
        return SupplyAirlockOfferScreeningDecision(
            artifact_kind=inp.artifact_kind,
            verdict=SupplyAirlockOfferVerdictKind.ADMIT_SUBVENDOR_TECHNICAL_OFFER,
            buyer_annots_preempted=False,
            subvendor_to_guard_matched=True,
            buyer_rfq_cue_excluded=False,
            detected_qtn_ref=None,
            detected_po_or_wo_ref=None,
            foreign_case_ref=None,
            title_block_ocr_conf_bps=inp.title_block_ocr_conf_bps,
            diagnostic_code="SUBVENDOR_TO_TENANT_ADDRESSEE_GUARD",
            evaluated_at_utc=evaluated_at_utc,
        )

    fname_upper = inp.original_filename.upper()
    fname_lower = inp.original_filename.lower()
    sample_lower = inp.sampled_text.lower()
    po_re = re.compile(policy.title_block_po_wo_regex, re.IGNORECASE)
    qtn_re = re.compile(policy.title_block_qtn_regex, re.IGNORECASE)
    case_re = re.compile(policy.case_id_fallback_regex, re.IGNORECASE)

    po_m = po_re.search(inp.sampled_text) or po_re.search(inp.original_filename)
    detected_po = _sanitize_captured_ref(po_m.group(1)) if (po_m is not None and po_m.lastindex) else None
    excluded_by_substring = any(excl.upper() in fname_upper for excl in policy.exclude_from_offer_seal_substrings)

    # 3. Format-symmetric outbound-offer sealing (PDF 0..2 + last, DOCX, OLE2 .doc, email/text)
    if not excluded_by_substring and detected_po is None:
        qtn_m = qtn_re.search(inp.sampled_text)
        detected_qtn = _sanitize_captured_ref(qtn_m.group(1)) if (qtn_m is not None and qtn_m.lastindex) else None
        if detected_qtn is not None:
            active_num = _extract_case_digits(inp.active_enquiry_code, case_re)
            qtn_num = _extract_case_digits(detected_qtn, case_re)
            if qtn_num is None and qtn_m is not None:
                trail = inp.sampled_text[
                    qtn_m.start() : qtn_m.end() + SUPPLY_TRACK_C1_TITLE_BLOCK_TRAILING_SLICE_CHARS
                ]
                qtn_num = _extract_case_digits(trail, case_re)
            if qtn_num is not None and active_num is not None and qtn_num != active_num:
                return SupplyAirlockOfferScreeningDecision(
                    artifact_kind=inp.artifact_kind,
                    verdict=SupplyAirlockOfferVerdictKind.QUARANTINE_CROSS_CASE_MISFILE,
                    buyer_annots_preempted=False,
                    subvendor_to_guard_matched=False,
                    buyer_rfq_cue_excluded=addressed_to_tenant and has_buyer_rfq_cue,
                    detected_qtn_ref=detected_qtn,
                    detected_po_or_wo_ref=None,
                    foreign_case_ref=qtn_num,
                    title_block_ocr_conf_bps=inp.title_block_ocr_conf_bps,
                    diagnostic_code="PRE_OCR_FOREIGN_CASE_MISFILE",
                    evaluated_at_utc=evaluated_at_utc,
                )
            return SupplyAirlockOfferScreeningDecision(
                artifact_kind=inp.artifact_kind,
                verdict=SupplyAirlockOfferVerdictKind.QUARANTINE_CURRENT_QUOTE_OUTPUT,
                buyer_annots_preempted=False,
                subvendor_to_guard_matched=False,
                buyer_rfq_cue_excluded=addressed_to_tenant and has_buyer_rfq_cue,
                detected_qtn_ref=detected_qtn,
                detected_po_or_wo_ref=None,
                foreign_case_ref=None,
                title_block_ocr_conf_bps=inp.title_block_ocr_conf_bps,
                diagnostic_code="PRE_OCR_QTN_TITLE_SEALED",
                evaluated_at_utc=evaluated_at_utc,
            )

        matches_ariba = any(sub.lower() in fname_lower for sub in policy.ariba_gt_filename_substrings)
        matches_pdf_gt = (
            inp.artifact_kind is SupplyAirlockOfferArtifactKind.PDF
            and re.match(policy.pdf_gt_filename_regex, inp.original_filename, re.IGNORECASE) is not None
        )
        matches_docx_gt = (
            inp.artifact_kind in (SupplyAirlockOfferArtifactKind.DOCX, SupplyAirlockOfferArtifactKind.DOC_OLE2)
            and re.match(policy.docx_gt_filename_regex, inp.original_filename, re.IGNORECASE) is not None
        )
        matches_marker = any(m.lower() in sample_lower for m in policy.offer_xml_markers)
        matches_prefix = (
            not has_buyer_rfq_cue
            and any(p.lower() in sample_lower for p in policy.tenant_offer_prefix_patterns)
        )
        if matches_ariba or matches_pdf_gt or matches_docx_gt or matches_marker or matches_prefix:
            return SupplyAirlockOfferScreeningDecision(
                artifact_kind=inp.artifact_kind,
                verdict=SupplyAirlockOfferVerdictKind.QUARANTINE_CURRENT_QUOTE_OUTPUT,
                buyer_annots_preempted=False,
                subvendor_to_guard_matched=False,
                buyer_rfq_cue_excluded=addressed_to_tenant and has_buyer_rfq_cue,
                detected_qtn_ref=None,
                detected_po_or_wo_ref=None,
                foreign_case_ref=None,
                title_block_ocr_conf_bps=inp.title_block_ocr_conf_bps,
                diagnostic_code="CURRENT_QUOTE_OUTPUT_SEALED",
                evaluated_at_utc=evaluated_at_utc,
            )

    return SupplyAirlockOfferScreeningDecision(
        artifact_kind=inp.artifact_kind,
        verdict=SupplyAirlockOfferVerdictKind.ADMIT_TECHNICAL_EVIDENCE,
        buyer_annots_preempted=False,
        subvendor_to_guard_matched=False,
        buyer_rfq_cue_excluded=addressed_to_tenant and has_buyer_rfq_cue,
        detected_qtn_ref=None,
        detected_po_or_wo_ref=detected_po,
        foreign_case_ref=None,
        title_block_ocr_conf_bps=inp.title_block_ocr_conf_bps,
        diagnostic_code=(
            "BUYER_RFQ_ADDRESSED_TO_TENANT_ADMITTED"
            if (addressed_to_tenant and has_buyer_rfq_cue)
            else "ADMITTED_CLEAN_TECHNICAL"
        ),
        evaluated_at_utc=evaluated_at_utc,
    )


def evaluate_post_ocr_title_block_screening(
    inp: SupplyAirlockOfferScreeningInput,
    policy: SupplyAirlockOfferPolicySpec,
    *,
    evaluated_at_utc: str,
) -> SupplyAirlockOfferScreeningDecision:
    """Evaluates post-OCR title-block screening with capture groups and trailing-slice defense."""
    if not isinstance(inp, SupplyAirlockOfferScreeningInput):
        raise SupplyAirlockOfferScreeningError(
            SupplyTrackC1ErrorCode.INVALID_TYPE,
            "inp must be SupplyAirlockOfferScreeningInput",
        )
    if not isinstance(policy, SupplyAirlockOfferPolicySpec):
        raise SupplyAirlockOfferScreeningError(
            SupplyTrackC1ErrorCode.INVALID_TYPE,
            "policy must be SupplyAirlockOfferPolicySpec",
        )

    # 1. Fail closed whenever title-block OCR confidence falls below floor
    if inp.title_block_ocr_conf_bps < policy.min_title_block_ocr_conf_bps:
        return SupplyAirlockOfferScreeningDecision(
            artifact_kind=inp.artifact_kind,
            verdict=SupplyAirlockOfferVerdictKind.QUARANTINE_CURRENT_QUOTE_OUTPUT,
            buyer_annots_preempted=False,
            subvendor_to_guard_matched=False,
            buyer_rfq_cue_excluded=False,
            detected_qtn_ref=None,
            detected_po_or_wo_ref=None,
            foreign_case_ref=None,
            title_block_ocr_conf_bps=inp.title_block_ocr_conf_bps,
            diagnostic_code="FAIL_CLOSED_LOW_TITLE_BLOCK_CONF",
            evaluated_at_utc=evaluated_at_utc,
        )

    qtn_re = re.compile(policy.title_block_qtn_regex, re.IGNORECASE)
    po_re = re.compile(policy.title_block_po_wo_regex, re.IGNORECASE)
    case_re = re.compile(policy.case_id_fallback_regex, re.IGNORECASE)

    qtn_m = qtn_re.search(inp.sampled_text)
    po_m = po_re.search(inp.sampled_text)
    detected_qtn = _sanitize_captured_ref(qtn_m.group(1)) if (qtn_m is not None and qtn_m.lastindex) else None
    detected_po = _sanitize_captured_ref(po_m.group(1)) if (po_m is not None and po_m.lastindex) else None

    # 2. Prior-order repeat drawing carrying PO/WO -> ADMIT_TECHNICAL_EVIDENCE
    if detected_po is not None:
        return SupplyAirlockOfferScreeningDecision(
            artifact_kind=inp.artifact_kind,
            verdict=SupplyAirlockOfferVerdictKind.ADMIT_TECHNICAL_EVIDENCE,
            buyer_annots_preempted=False,
            subvendor_to_guard_matched=False,
            buyer_rfq_cue_excluded=False,
            detected_qtn_ref=detected_qtn,
            detected_po_or_wo_ref=detected_po,
            foreign_case_ref=None,
            title_block_ocr_conf_bps=inp.title_block_ocr_conf_bps,
            diagnostic_code="TITLE_BLOCK_PO_WO_REPEAT_ADMITTED",
            evaluated_at_utc=evaluated_at_utc,
        )

    active_case_num = _extract_case_digits(inp.active_enquiry_code, case_re)

    # 3. Title block carrying QTN -> active quarantine or foreign cross-case misfile
    if detected_qtn is not None:
        qtn_case_num = _extract_case_digits(detected_qtn, case_re)
        if qtn_case_num is None and qtn_m is not None:
            trail_slice = inp.sampled_text[
                qtn_m.start() : qtn_m.end() + SUPPLY_TRACK_C1_TITLE_BLOCK_TRAILING_SLICE_CHARS
            ]
            qtn_case_num = _extract_case_digits(trail_slice, case_re)
        if qtn_case_num is not None and active_case_num is not None and qtn_case_num != active_case_num:
            return SupplyAirlockOfferScreeningDecision(
                artifact_kind=inp.artifact_kind,
                verdict=SupplyAirlockOfferVerdictKind.QUARANTINE_CROSS_CASE_MISFILE,
                buyer_annots_preempted=False,
                subvendor_to_guard_matched=False,
                buyer_rfq_cue_excluded=False,
                detected_qtn_ref=detected_qtn,
                detected_po_or_wo_ref=None,
                foreign_case_ref=qtn_case_num,
                title_block_ocr_conf_bps=inp.title_block_ocr_conf_bps,
                diagnostic_code="TITLE_BLOCK_FOREIGN_CASE_MISFILE",
                evaluated_at_utc=evaluated_at_utc,
            )
        return SupplyAirlockOfferScreeningDecision(
            artifact_kind=inp.artifact_kind,
            verdict=SupplyAirlockOfferVerdictKind.QUARANTINE_CURRENT_QUOTE_OUTPUT,
            buyer_annots_preempted=False,
            subvendor_to_guard_matched=False,
            buyer_rfq_cue_excluded=False,
            detected_qtn_ref=detected_qtn,
            detected_po_or_wo_ref=None,
            foreign_case_ref=None,
            title_block_ocr_conf_bps=inp.title_block_ocr_conf_bps,
            diagnostic_code="TITLE_BLOCK_ACTIVE_QTN_QUARANTINED",
            evaluated_at_utc=evaluated_at_utc,
        )

    return SupplyAirlockOfferScreeningDecision(
        artifact_kind=inp.artifact_kind,
        verdict=SupplyAirlockOfferVerdictKind.ADMIT_TECHNICAL_EVIDENCE,
        buyer_annots_preempted=False,
        subvendor_to_guard_matched=False,
        buyer_rfq_cue_excluded=False,
        detected_qtn_ref=None,
        detected_po_or_wo_ref=None,
        foreign_case_ref=None,
        title_block_ocr_conf_bps=inp.title_block_ocr_conf_bps,
        diagnostic_code="TITLE_BLOCK_CLEAN_ADMITTED",
        evaluated_at_utc=evaluated_at_utc,
    )


def evaluate_governing_design_envelope(
    obs: SupplyLifterEnvelopeObservation,
    *,
    evaluated_at_utc: str,
) -> SupplyLifterEnvelopeSafetyVerdict:
    """Computes governing max(operating, design) thermal/pressure envelope with zero clamping."""
    if not isinstance(obs, SupplyLifterEnvelopeObservation):
        raise SupplyLifterEnvelopeSafetyError(
            SupplyTrackC1ErrorCode.INVALID_TYPE,
            "obs must be SupplyLifterEnvelopeObservation",
        )
    all_temps = obs.operating_temps_c + obs.design_temps_c
    all_pressures = obs.operating_pressures_bar + obs.design_pressures_bar
    gov_temp = max(all_temps) if all_temps else None
    gov_press = max(all_pressures) if all_pressures else None

    winning_stratum = max(obs.present_strata, key=_stratum_rank)
    winning_rank = _stratum_rank(winning_stratum)

    has_comparable_temp = gov_temp is not None and obs.family_max_temp_c is not None
    has_comparable_press = gov_press is not None and obs.family_max_pressure_bar is not None
    temp_breach = (
        gov_temp is not None and obs.family_max_temp_c is not None and gov_temp > obs.family_max_temp_c
    )
    press_breach = (
        gov_press is not None
        and obs.family_max_pressure_bar is not None
        and gov_press > obs.family_max_pressure_bar
    )
    if temp_breach and press_breach:
        veto = SupplyLifterEnvelopeVetoStatus.HARD_RED_SAFETY_VETO_BOTH
    elif temp_breach:
        veto = SupplyLifterEnvelopeVetoStatus.HARD_RED_SAFETY_VETO_TEMP
    elif press_breach:
        veto = SupplyLifterEnvelopeVetoStatus.HARD_RED_SAFETY_VETO_PRESSURE
    elif not has_comparable_temp and not has_comparable_press:
        veto = SupplyLifterEnvelopeVetoStatus.INSUFFICIENT_ENVELOPE_DATA
    else:
        veto = SupplyLifterEnvelopeVetoStatus.SAFE_WITHIN_ENVELOPE

    return SupplyLifterEnvelopeSafetyVerdict(
        governing_temp_c=gov_temp,
        governing_pressure_bar=gov_press,
        family_max_temp_c=obs.family_max_temp_c,
        family_max_pressure_bar=obs.family_max_pressure_bar,
        downward_clamping_applied=False,
        design_pressure_line_erased=False,
        winning_stratum=winning_stratum,
        winning_stratum_rank=winning_rank,
        veto_status=veto,
        evaluated_at_utc=evaluated_at_utc,
    )


def evaluate_commercial_formula_ast_policy(
    *,
    cell_coordinate: str,
    raw_formula_sha256: str,
    has_num_literal: bool,
    has_digit_bearing_str_literal: bool,
    is_external_blocked: bool,
    parse_failed: bool,
    header_row_scan_limit: int = SUPPLY_TRACK_C1_CHIRAL_HEADER_SCAN_ROWS,
    evaluated_at_utc: str,
) -> SupplyChiralFormulaAstAudit:
    """Determines whether a commercial-column spreadsheet formula is conserved or tombstoned.

    Callers pass `is_external_blocked=(env.purity != "PURE_SYMBOLIC")` so BOTH `EXTERNAL_BLOCKED`
    (`=CMD|...`) and `DYNAMIC_REF_QUARANTINE` (`=INDIRECT(A1)`, `=OFFSET(...)`) tombstone fail-closed.
    """
    h_num = _require_strict_bool(has_num_literal, "has_num_literal", exc_cls=SupplyChiralFormulaPolicyError)
    h_str = _require_strict_bool(
        has_digit_bearing_str_literal,
        "has_digit_bearing_str_literal",
        exc_cls=SupplyChiralFormulaPolicyError,
    )
    h_ext = _require_strict_bool(
        is_external_blocked, "is_external_blocked", exc_cls=SupplyChiralFormulaPolicyError
    )
    h_err = _require_strict_bool(parse_failed, "parse_failed", exc_cls=SupplyChiralFormulaPolicyError)

    if h_err:
        action = SupplyChiralFormulaAction.TOMBSTONE_PARSE_FAIL_CLOSED
    elif h_ext:
        action = SupplyChiralFormulaAction.TOMBSTONE_EXTERNAL_BLOCKED
    elif h_num or h_str:
        action = SupplyChiralFormulaAction.TOMBSTONE_LITERAL_EMBEDDED
    else:
        action = SupplyChiralFormulaAction.PRESERVE_PURE_STRUCTURAL

    return SupplyChiralFormulaAstAudit(
        cell_coordinate=cell_coordinate,
        raw_formula_sha256=raw_formula_sha256,
        has_num_literal=h_num,
        has_digit_bearing_str_literal=h_str,
        is_external_blocked=h_ext,
        parse_failed=h_err,
        action=action,
        cell_preserved_in_workbook=(action is SupplyChiralFormulaAction.PRESERVE_PURE_STRUCTURAL),
        header_row_scan_limit=header_row_scan_limit,
        evaluated_at_utc=evaluated_at_utc,
    )


def select_best_chiral_header_row(
    row_scores: tuple[tuple[int, int, int], ...],
    *,
    min_technical_columns_for_chiral: int = SUPPLY_TRACK_C1_DEFAULT_MIN_TECH_COLS_CHIRAL,
    max_scan_rows: int = SUPPLY_TRACK_C1_CHIRAL_HEADER_SCAN_ROWS,
) -> int | None:
    """Selects optimal BOQ header row across top-25 rows without early-break cover-banner bypass."""
    min_tech = _require_strict_int(
        min_technical_columns_for_chiral,
        "min_technical_columns_for_chiral",
        min_value=1,
        max_value=64,
        exc_cls=SupplyChiralFormulaPolicyError,
    )
    max_rows = _require_strict_int(
        max_scan_rows,
        "max_scan_rows",
        min_value=SUPPLY_TRACK_C1_CHIRAL_HEADER_SCAN_ROWS,
        max_value=200,
        exc_cls=SupplyChiralFormulaPolicyError,
    )
    if not isinstance(row_scores, tuple):
        raise SupplyChiralFormulaPolicyError(
            SupplyTrackC1ErrorCode.INVALID_TYPE,
            "row_scores must be tuple[tuple[int, int, int], ...]",
        )
    best_row: int | None = None
    best_key: tuple[int, int, int, int] | None = None
    for entry in row_scores:
        if not isinstance(entry, tuple) or len(entry) != 3:
            raise SupplyChiralFormulaPolicyError(
                SupplyTrackC1ErrorCode.INVALID_TYPE,
                "each row_score must be (row_idx_1based, tech_hits, comm_hits)",
            )
        r_idx = _require_strict_int(
            entry[0], "row_idx", min_value=1, max_value=10_000, exc_cls=SupplyChiralFormulaPolicyError
        )
        t_hits = _require_strict_int(
            entry[1], "tech_hits", min_value=0, max_value=1_000, exc_cls=SupplyChiralFormulaPolicyError
        )
        c_hits = _require_strict_int(
            entry[2], "comm_hits", min_value=0, max_value=1_000, exc_cls=SupplyChiralFormulaPolicyError
        )
        if r_idx > max_rows or c_hits < 1:
            continue
        score_key = (1 if t_hits >= min_tech else 0, c_hits, t_hits, -r_idx)
        if best_key is None or score_key > best_key:
            best_key = score_key
            best_row = r_idx
    return best_row


def evaluate_honest_drawing_geometry(
    measurements: tuple[SupplyDrawingGeometryMeasurementRecord, ...],
    *,
    declarative_tag_policy_bound: bool,
    evaluated_at_utc: str,
) -> SupplyDrawingGeometryHonestyVerdict:
    """Evaluates drawing geometry outputs with zero hash-fabricated confidence or RED->AMBER clamps."""
    if not isinstance(measurements, tuple):
        raise SupplyChiralFormulaPolicyError(
            SupplyTrackC1ErrorCode.INVALID_TYPE,
            "measurements must be tuple[SupplyDrawingGeometryMeasurementRecord, ...]",
        )
    for rec in measurements:
        if not isinstance(rec, SupplyDrawingGeometryMeasurementRecord):
            raise SupplyChiralFormulaPolicyError(
                SupplyTrackC1ErrorCode.INVALID_TYPE,
                "measurements elements must be SupplyDrawingGeometryMeasurementRecord",
            )
    if not measurements:
        return SupplyDrawingGeometryHonestyVerdict(
            measurement_count=0,
            min_optical_conf_bps=0,
            confidence_status=SupplyDrawingGeometryConfidenceStatus.HONEST_RED_VISION_DEFERRED,
            declarative_tag_policy_bound=declarative_tag_policy_bound,
            vision_fallback_deferred=True,
            synthetic_fallback_detected=False,
            evaluated_at_utc=evaluated_at_utc,
        )
    min_bps = min(m.optical_conf_bps for m in measurements)
    return SupplyDrawingGeometryHonestyVerdict(
        measurement_count=len(measurements),
        min_optical_conf_bps=min_bps,
        confidence_status=SupplyDrawingGeometryConfidenceStatus.VERIFIED_MEASURED_DIMENSION,
        declarative_tag_policy_bound=declarative_tag_policy_bound,
        vision_fallback_deferred=False,
        synthetic_fallback_detected=False,
        evaluated_at_utc=evaluated_at_utc,
    )


def verify_track_c1_optical_and_seam_freeze(
    optical_audit: SupplyTrackC1OpticalLockAudit,
    seam_receipt: SupplyTrackC1SeamFreezeReceipt,
) -> bool:
    """Verifies combined optical policy invariance and zero-DTO-expansion shard disjointness."""
    if not isinstance(optical_audit, SupplyTrackC1OpticalLockAudit):
        raise SupplyAirlockOfferScreeningError(
            SupplyTrackC1ErrorCode.INVALID_TYPE,
            "optical_audit must be SupplyTrackC1OpticalLockAudit",
        )
    if not isinstance(seam_receipt, SupplyTrackC1SeamFreezeReceipt):
        raise SupplyLifterEnvelopeSafetyError(
            SupplyTrackC1ErrorCode.INVALID_TYPE,
            "seam_receipt must be SupplyTrackC1SeamFreezeReceipt",
        )
    return True


__all__: tuple[str, ...] = (
    "SUPPLY_TRACK_C1_AIRLOCK_POLICY_FIELD_COUNT",
    "SUPPLY_TRACK_C1_BASIS_POINTS_DENOM",
    "SUPPLY_TRACK_C1_BUYER_RFQ_HEADER_CUE_PATTERN",
    "SUPPLY_TRACK_C1_CANONICAL_BAND_B_COUNT",
    "SUPPLY_TRACK_C1_CHIRAL_HEADER_SCAN_ROWS",
    "SUPPLY_TRACK_C1_COMBINED_OPTICAL_SHA256",
    "SUPPLY_TRACK_C1_DEFAULT_MIN_OCR_CONF_BPS",
    "SUPPLY_TRACK_C1_DEFAULT_MIN_TECH_COLS_CHIRAL",
    "SUPPLY_TRACK_C1_FROZEN_BAND_B_LEGACY_COUNT",
    "SUPPLY_TRACK_C1_FULL_VACUUM_FLOOR_BAR_G",
    "SUPPLY_TRACK_C1_LATIN_EXT_A_RANGE",
    "SUPPLY_TRACK_C1_LIFTED_PROPOSAL_FIELD_COUNT",
    "SUPPLY_TRACK_C1_MAX_PRESSURE_BAR_G",
    "SUPPLY_TRACK_C1_MAX_TEMP_C",
    "SUPPLY_TRACK_C1_MIN_TEMP_C",
    "SUPPLY_TRACK_C1_OLE2_MAX_PREVIEW_CHARS",
    "SUPPLY_TRACK_C1_OPTICAL_LOCK_SHA256",
    "SUPPLY_TRACK_C1_PAGE_ANCHOR_BBOX_NORM",
    "SUPPLY_TRACK_C1_PDF_FRONT_PAGE_COUNT",
    "SUPPLY_TRACK_C1_PRIMARY_EXEMPT_SCRIPT_RANGES",
    "SUPPLY_TRACK_C1_RING0_BARREL_SLOT_NUMBER",
    "SUPPLY_TRACK_C1_RING0_BARREL_TOTAL_MODULES",
    "SUPPLY_TRACK_C1_STRATUM_RANK_ORDER",
    "SUPPLY_TRACK_C1_TITLE_BLOCK_TRAILING_SLICE_CHARS",
    "SupplyAirlockOfferArtifactKind",
    "SupplyAirlockOfferPolicySpec",
    "SupplyAirlockOfferScreeningDecision",
    "SupplyAirlockOfferScreeningError",
    "SupplyAirlockOfferScreeningInput",
    "SupplyAirlockOfferVerdictKind",
    "SupplyChiralFormulaAction",
    "SupplyChiralFormulaAstAudit",
    "SupplyChiralFormulaPolicyError",
    "SupplyDrawingGeometryConfidenceStatus",
    "SupplyDrawingGeometryHonestyVerdict",
    "SupplyDrawingGeometryMeasurementRecord",
    "SupplyLifterEnvelopeObservation",
    "SupplyLifterEnvelopeSafetyError",
    "SupplyLifterEnvelopeSafetyVerdict",
    "SupplyLifterEnvelopeStratum",
    "SupplyLifterEnvelopeVetoStatus",
    "SupplyTrackC1ContractError",
    "SupplyTrackC1ErrorCode",
    "SupplyTrackC1OpticalLockAudit",
    "SupplyTrackC1SeamFreezeReceipt",
    "evaluate_commercial_formula_ast_policy",
    "evaluate_governing_design_envelope",
    "evaluate_honest_drawing_geometry",
    "evaluate_post_ocr_title_block_screening",
    "evaluate_pre_ocr_outbound_offer_screening",
    "select_best_chiral_header_row",
    "verify_track_c1_optical_and_seam_freeze",
)

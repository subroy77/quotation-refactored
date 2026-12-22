from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
import re
from types import MappingProxyType
from typing import Final, Mapping

from src.core.shared_kernel.spatial import BPS_MAX, BPS_MIN, NormalizedBBoxBps

MAX_TABULAR_MATRIX_CELLS: Final[int] = 4_096
BILINGUAL_SAFETY_AMBER_CLAMP_BPS: Final[int] = 8_800
ORTHOGONAL_ROTATION_TARGET_CDEG: Final[int] = 9_000
ORTHOGONAL_ROTATION_TOLERANCE_CDEG: Final[int] = 300
_ISO639_CODE_RE: Final[re.Pattern[str]] = re.compile(r"^[a-z]{2,3}$")


class MorphologyVariabilityErrorCode(StrEnum):
    COPRINT_ANCHOR_REQUIRED = "COPRINT_ANCHOR_REQUIRED"
    COPRINT_INVALID_PAGE_NUMBER = "COPRINT_INVALID_PAGE_NUMBER"
    COPRINT_EMPTY_INCLUDE_TOKENS = "COPRINT_EMPTY_INCLUDE_TOKENS"
    COPRINT_TOKEN_OVERLAP_FORBIDDEN = "COPRINT_TOKEN_OVERLAP_FORBIDDEN"
    COPRINT_PAGE_ZONE_BBOX_REQUIRED = "COPRINT_PAGE_ZONE_BBOX_REQUIRED"
    COPRINT_SIBLING_DUPLICATE_TITLE = "COPRINT_SIBLING_DUPLICATE_TITLE"
    COPRINT_SIBLING_DUPLICATE_PROJECTION = "COPRINT_SIBLING_DUPLICATE_PROJECTION"
    COPRINT_SIBLING_DUPLICATE_DISCRIMINATOR = "COPRINT_SIBLING_DUPLICATE_DISCRIMINATOR"
    COPRINT_DISCRIMINATOR_MISSING = "COPRINT_DISCRIMINATOR_MISSING"
    MATRIX_EMPTY_AXES = "MATRIX_EMPTY_AXES"
    MATRIX_AXIS_DOMAIN_ARITY_MISMATCH = "MATRIX_AXIS_DOMAIN_ARITY_MISMATCH"
    MATRIX_DUPLICATE_AXIS_NAME = "MATRIX_DUPLICATE_AXIS_NAME"
    MATRIX_EMPTY_OR_DUPLICATE_DOMAIN_VALUE = "MATRIX_EMPTY_OR_DUPLICATE_DOMAIN_VALUE"
    MATRIX_CARDINALITY_LIMIT_EXCEEDED = "MATRIX_CARDINALITY_LIMIT_EXCEEDED"
    MATRIX_CARTESIAN_COVERAGE_INCOMPLETE = "MATRIX_CARTESIAN_COVERAGE_INCOMPLETE"
    MATRIX_DUPLICATE_CELL_COORDINATE = "MATRIX_DUPLICATE_CELL_COORDINATE"
    MATRIX_CELL_COORDINATE_OUT_OF_DOMAIN = "MATRIX_CELL_COORDINATE_OUT_OF_DOMAIN"
    MATRIX_NO_ORDERABLE_CELLS = "MATRIX_NO_ORDERABLE_CELLS"
    MATRIX_DUPLICATE_ORDERABLE_SKU = "MATRIX_DUPLICATE_ORDERABLE_SKU"
    MATRIX_CELL_DISPOSITION_CONTRACT_VIOLATION = "MATRIX_CELL_DISPOSITION_CONTRACT_VIOLATION"
    MATRIX_CELL_INFEASIBLE = "MATRIX_CELL_INFEASIBLE"
    MATRIX_CELL_CONSULT_FACTORY_ESCAPE = "MATRIX_CELL_CONSULT_FACTORY_ESCAPE"
    MATRIX_CELL_COUPLED_ACCESSORY_REQUIRED = "MATRIX_CELL_COUPLED_ACCESSORY_REQUIRED"
    MATRIX_SKU_UNKNOWN = "MATRIX_SKU_UNKNOWN"
    TRANSLATION_INVALID_ISO639_CODE = "TRANSLATION_INVALID_ISO639_CODE"
    TRANSLATION_EMPTY_TOKEN_OR_ANCHOR = "TRANSLATION_EMPTY_TOKEN_OR_ANCHOR"
    TRANSLATION_CONFIDENCE_OUT_OF_BOUNDS = "TRANSLATION_CONFIDENCE_OUT_OF_BOUNDS"
    TRANSLATION_SAFETY_AMBER_CLAMP_EXCEEDED = "TRANSLATION_SAFETY_AMBER_CLAMP_EXCEEDED"


class MorphologyVariabilityContractError(ValueError):
    def __init__(self, code: MorphologyVariabilityErrorCode, detail: str) -> None:
        self.code = code
        super().__init__(f"{code.value}: {detail}")


class MatrixCellInfeasibleError(MorphologyVariabilityContractError):
    def __init__(self, coordinate: tuple[str, ...]) -> None:
        self.coordinate = coordinate
        super().__init__(MorphologyVariabilityErrorCode.MATRIX_CELL_INFEASIBLE, f"{coordinate!r} is INFEASIBLE_BLANK.")


class MatrixCellConsultFactoryEscapeError(MorphologyVariabilityContractError):
    def __init__(self, coordinate: tuple[str, ...], escape_reason_code: str) -> None:
        self.coordinate = coordinate
        self.escape_reason_code = escape_reason_code
        super().__init__(MorphologyVariabilityErrorCode.MATRIX_CELL_CONSULT_FACTORY_ESCAPE, f"{coordinate!r} ({escape_reason_code}).")


class MatrixCellCoupledAccessoryRequiredError(MorphologyVariabilityContractError):
    def __init__(self, coordinate: tuple[str, ...], coupled_peer_family_code: str) -> None:
        self.coordinate = coordinate
        self.coupled_peer_family_code = coupled_peer_family_code
        super().__init__(MorphologyVariabilityErrorCode.MATRIX_CELL_COUPLED_ACCESSORY_REQUIRED, f"{coordinate!r} -> {coupled_peer_family_code}.")


class BilingualSafetyClampViolationError(MorphologyVariabilityContractError):
    def __init__(self, token: str, confidence_bps: int) -> None:
        self.token = token
        self.confidence_bps = confidence_bps
        super().__init__(
            MorphologyVariabilityErrorCode.TRANSLATION_SAFETY_AMBER_CLAMP_EXCEEDED,
            f"'{token}' confidence_bps={confidence_bps} > {BILINGUAL_SAFETY_AMBER_CLAMP_BPS}.",
        )


def _fail(code: MorphologyVariabilityErrorCode, detail: str) -> MorphologyVariabilityContractError:
    return MorphologyVariabilityContractError(code, detail)


class CoPrintDiscriminatorAxis(StrEnum):
    """Canonical 6-axis co-printed family discriminator taxonomy (`ARB-S1-02`)."""

    TABLE_COLUMN_HEADER = "TABLE_COLUMN_HEADER"
    TABLE_ROW_DISCRIMINATOR = "TABLE_ROW_DISCRIMINATOR"
    PREFIX_TOKEN_RANGE = "PREFIX_TOKEN_RANGE"
    PAGE_ZONE_BBOX = "PAGE_ZONE_BBOX"
    SECTION_HEADING = "SECTION_HEADING"
    FOOTNOTE_MARKER = "FOOTNOTE_MARKER"


@dataclass(frozen=True, slots=True)
class CoPrintedFamilyDiscriminator:
    discriminator_anchor_id: str
    page_number: int
    axis: CoPrintDiscriminatorAxis
    include_tokens: tuple[str, ...]
    exclude_tokens: tuple[str, ...] = ()
    discriminator_bbox_bps: NormalizedBBoxBps | None = None

    def __post_init__(self) -> None:
        ec = MorphologyVariabilityErrorCode
        if not self.discriminator_anchor_id.strip():
            raise _fail(ec.COPRINT_ANCHOR_REQUIRED, "discriminator_anchor_id required.")
        if isinstance(self.page_number, bool) or self.page_number < 1:
            raise _fail(ec.COPRINT_INVALID_PAGE_NUMBER, f"page_number={self.page_number!r}.")
        inc = tuple(t.strip().upper() for t in self.include_tokens if t.strip())
        exc = tuple(t.strip().upper() for t in self.exclude_tokens if t.strip())
        if not inc or len(inc) != len(self.include_tokens) or len(exc) != len(self.exclude_tokens):
            raise _fail(ec.COPRINT_EMPTY_INCLUDE_TOKENS, "include_tokens >= 1 non-empty; 0 blank tokens.")
        if set(inc) & set(exc):
            raise _fail(ec.COPRINT_TOKEN_OVERLAP_FORBIDDEN, f"overlap={sorted(set(inc) & set(exc))!r}.")
        if self.axis is CoPrintDiscriminatorAxis.PAGE_ZONE_BBOX and self.discriminator_bbox_bps is None:
            raise _fail(ec.COPRINT_PAGE_ZONE_BBOX_REQUIRED, "PAGE_ZONE_BBOX requires discriminator_bbox_bps.")

    def canonical_discriminator_value(self) -> str:
        """Deterministic bridge string populating `AnchorCitedFamilyIdentity.coprint_discriminator_value` (`Q-SS-44`)."""
        return " | ".join(t.strip().upper() for t in self.include_tokens)


class MatrixCellDisposition(StrEnum):
    """Canonical 4-state cell typing for sparse `M7_TABULAR_MATRIX_SELECTOR` grids (`ARB-S1-02`)."""

    ORDERABLE_SKU = "ORDERABLE_SKU"
    INFEASIBLE_BLANK = "INFEASIBLE_BLANK"
    CONSULT_FACTORY_ESCAPE = "CONSULT_FACTORY_ESCAPE"
    COUPLED_ACCESSORY_REQUIRED = "COUPLED_ACCESSORY_REQUIRED"


@dataclass(frozen=True, slots=True)
class TabularMatrixCellSpec:
    axis_coordinate: tuple[str, ...]
    disposition: MatrixCellDisposition
    canonical_orderable_sku: str | None = None
    escape_reason_code: str | None = None
    coupled_peer_family_code: str | None = None
    source_anchor_id: str = ""

    def __post_init__(self) -> None:
        ec = MorphologyVariabilityErrorCode
        if not self.axis_coordinate or any(not p.strip() for p in self.axis_coordinate):
            raise _fail(ec.MATRIX_CELL_COORDINATE_OUT_OF_DOMAIN, f"axis_coordinate={self.axis_coordinate!r}.")
        sku_ok = bool(self.canonical_orderable_sku and self.canonical_orderable_sku.strip())
        esc_ok = bool(self.escape_reason_code and self.escape_reason_code.strip())
        peer_ok = bool(self.coupled_peer_family_code and self.coupled_peer_family_code.strip())
        anc_ok = bool(self.source_anchor_id.strip())
        d = self.disposition
        if d is MatrixCellDisposition.ORDERABLE_SKU and (not sku_ok or esc_ok or peer_ok or not anc_ok):
            raise _fail(ec.MATRIX_CELL_DISPOSITION_CONTRACT_VIOLATION, "ORDERABLE_SKU requires sku + anchor only.")
        if d is MatrixCellDisposition.INFEASIBLE_BLANK and (sku_ok or esc_ok or peer_ok):
            raise _fail(ec.MATRIX_CELL_DISPOSITION_CONTRACT_VIOLATION, "INFEASIBLE_BLANK forbids sku/escape/peer.")
        if d is MatrixCellDisposition.CONSULT_FACTORY_ESCAPE and (sku_ok or not esc_ok or peer_ok or not anc_ok):
            raise _fail(ec.MATRIX_CELL_DISPOSITION_CONTRACT_VIOLATION, "CONSULT_FACTORY_ESCAPE requires escape + anchor only.")
        if d is MatrixCellDisposition.COUPLED_ACCESSORY_REQUIRED and (not sku_ok or esc_ok or not peer_ok or not anc_ok):
            raise _fail(ec.MATRIX_CELL_DISPOSITION_CONTRACT_VIOLATION, "COUPLED_ACCESSORY_REQUIRED requires sku + peer + anchor.")


@dataclass(frozen=True, slots=True)
class TabularMatrixSelectorAst:
    """First-class `M7_TABULAR_MATRIX_SELECTOR` AST (`100%` Cartesian-complete, `0` floats)."""

    family_code: str
    axis_names: tuple[str, ...]
    axis_domains: tuple[tuple[str, ...], ...]
    cells: tuple[TabularMatrixCellSpec, ...]
    variant_partition_key: str = "ROOT"
    co_print_discriminator: CoPrintedFamilyDiscriminator | None = None

    def __post_init__(self) -> None:
        ec = MorphologyVariabilityErrorCode
        if not self.family_code.strip() or not self.variant_partition_key.strip() or not self.axis_names:
            raise _fail(ec.MATRIX_EMPTY_AXES, "family_code, variant_partition_key, and >= 1 axis required.")
        if len(self.axis_names) != len(self.axis_domains):
            raise _fail(ec.MATRIX_AXIS_DOMAIN_ARITY_MISMATCH, f"{len(self.axis_names)} != {len(self.axis_domains)}.")
        if len(set(self.axis_names)) != len(self.axis_names) or any(not a.strip() for a in self.axis_names):
            raise _fail(ec.MATRIX_DUPLICATE_AXIS_NAME, f"axis_names={self.axis_names!r}.")
        expected_total = 1
        dom_sets: list[frozenset[str]] = []
        for dom in self.axis_domains:
            if not dom or any(not v.strip() for v in dom) or len(set(dom)) != len(dom):
                raise _fail(ec.MATRIX_EMPTY_OR_DUPLICATE_DOMAIN_VALUE, f"dom={dom!r}.")
            expected_total *= len(dom)
            if expected_total > MAX_TABULAR_MATRIX_CELLS:
                raise _fail(ec.MATRIX_CARDINALITY_LIMIT_EXCEEDED, f"cells > {MAX_TABULAR_MATRIX_CELLS}.")
            dom_sets.append(frozenset(dom))
        seen_coords: set[tuple[str, ...]] = set()
        seen_skus: set[str] = set()
        for cell in self.cells:
            if len(cell.axis_coordinate) != len(self.axis_names) or any(
                val not in dom_sets[i] for i, val in enumerate(cell.axis_coordinate)
            ):
                raise _fail(ec.MATRIX_CELL_COORDINATE_OUT_OF_DOMAIN, f"coord={cell.axis_coordinate!r}.")
            if cell.axis_coordinate in seen_coords:
                raise _fail(ec.MATRIX_DUPLICATE_CELL_COORDINATE, f"coord={cell.axis_coordinate!r}.")
            seen_coords.add(cell.axis_coordinate)
            if cell.disposition in (MatrixCellDisposition.ORDERABLE_SKU, MatrixCellDisposition.COUPLED_ACCESSORY_REQUIRED):
                sku = cell.canonical_orderable_sku or ""
                if sku in seen_skus:
                    raise _fail(ec.MATRIX_DUPLICATE_ORDERABLE_SKU, f"duplicate sku='{sku}'.")
                seen_skus.add(sku)
        if len(seen_coords) != expected_total:
            raise _fail(ec.MATRIX_CARTESIAN_COVERAGE_INCOMPLETE, f"{len(seen_coords)} != {expected_total}.")
        if not seen_skus:
            raise _fail(ec.MATRIX_NO_ORDERABLE_CELLS, ">= 1 orderable/coupled cell required.")

    def cell_by_coordinate(self) -> Mapping[tuple[str, ...], TabularMatrixCellSpec]:
        return MappingProxyType({c.axis_coordinate: c for c in self.cells})

    def feasible_orderable_cells(self) -> tuple[TabularMatrixCellSpec, ...]:
        return tuple(
            c for c in self.cells
            if c.disposition in (MatrixCellDisposition.ORDERABLE_SKU, MatrixCellDisposition.COUPLED_ACCESSORY_REQUIRED)
        )


class TranslationProvenanceKind(StrEnum):
    """Canonical 3-state language & translation provenance taxonomy (`ARB-S1-02`)."""

    NATIVE_SOURCE_PRINT = "NATIVE_SOURCE_PRINT"
    EXACT_BILINGUAL_PRINT = "EXACT_BILINGUAL_PRINT"
    LLM_TRANSLATED_AMBER = "LLM_TRANSLATED_AMBER"


@dataclass(frozen=True, slots=True)
class TranslationLexiconEntry:
    source_language_iso639: str
    target_language_iso639: str
    verbatim_source_token: str
    canonical_target_token: str
    source_anchor_id: str
    provenance_kind: TranslationProvenanceKind
    is_safety_bearing: bool
    confidence_bps: int

    def __post_init__(self) -> None:
        ec = MorphologyVariabilityErrorCode
        if _ISO639_CODE_RE.fullmatch(self.source_language_iso639) is None or _ISO639_CODE_RE.fullmatch(self.target_language_iso639) is None:
            raise _fail(ec.TRANSLATION_INVALID_ISO639_CODE, f"({self.source_language_iso639!r}, {self.target_language_iso639!r}).")
        if not self.verbatim_source_token.strip() or not self.canonical_target_token.strip() or not self.source_anchor_id.strip():
            raise _fail(ec.TRANSLATION_EMPTY_TOKEN_OR_ANCHOR, "tokens and source_anchor_id required.")
        if isinstance(self.confidence_bps, bool) or not isinstance(self.confidence_bps, int) or not (BPS_MIN <= self.confidence_bps <= BPS_MAX):
            raise _fail(ec.TRANSLATION_CONFIDENCE_OUT_OF_BOUNDS, f"confidence_bps={self.confidence_bps!r}.")
        if self.provenance_kind is TranslationProvenanceKind.LLM_TRANSLATED_AMBER and self.is_safety_bearing and self.confidence_bps > BILINGUAL_SAFETY_AMBER_CLAMP_BPS:
            raise BilingualSafetyClampViolationError(self.verbatim_source_token, self.confidence_bps)

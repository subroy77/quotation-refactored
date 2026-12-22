"""Single-owner Ring-0 contracts for Supply Glassbox UX, P-53 SPA pre-guard, and zero-code multi-tenant UI.

Module #24 in SW-0 src/core/shared_kernel/__init__.py (expanding 20 -> 25 Supply Ring-0 modules).
Pure Python 3.12 stdlib ONLY (0 src.* imports, |SCC| = 1, 0 Any, 0 float, 0 math, 0 reflection).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
import re
from typing import Final

# ---------------------------------------------------------------------------
# 1. Canonical Public Constants (36 Public Constants)
# ---------------------------------------------------------------------------

PG_BIGINT_MIN: Final[int] = -9223372036854775808
PG_BIGINT_MAX: Final[int] = 9223372036854775807
SUPPLY_GLASSBOX_WORKSPACE_PREFIX_CHARS: Final[int] = 64
SUPPLY_GLASSBOX_MAX_WIN32_PATH_CHARS: Final[int] = 239
SUPPLY_GLASSBOX_MAX_REL_PATH_CHARS: Final[int] = 175
SUPPLY_GLASSBOX_LEAF_MAX_LOC: Final[int] = 400
SUPPLY_GLASSBOX_DAG_MAX_NODES: Final[int] = 128
SUPPLY_GLASSBOX_DAG_MAX_EDGES: Final[int] = 256
SUPPLY_GLASSBOX_DAG_ROUTE_PATH: Final[str] = (
    "/api/v1/supply/compiler/families/{family_code}/causal-proof-dag"
)
SUPPLY_GLASSBOX_ADVISORY_ROUTE_PATH: Final[str] = "/api/v1/supply/studio/advisory/ask"
SUPPLY_GLASSBOX_GENERATED_API_TYPES_PATH: Final[str] = "web/src/generated/supplyApiTypes.ts"
SUPPLY_GLASSBOX_PURE_GUARDS_PATH: Final[str] = "web/src/types/supplyPureGuards.ts"
SUPPLY_GLASSBOX_SHARED_LRU_POOL_MAX_BITMAPS: Final[int] = 3
SUPPLY_GLASSBOX_JOIN_DRY_RUN_MAX_MS: Final[int] = 50
SUPPLY_GLASSBOX_Z1_STEPUP_MAX_AGE_SECONDS: Final[int] = 900
SUPPLY_GLASSBOX_BAND_B_CANONICAL_DOMAIN_COUNT: Final[int] = 16
SUPPLY_GLASSBOX_RETIRED_COORDINATE_DTO_COUNT: Final[int] = 6
SUPPLY_GLASSBOX_TENANT1_BRAND_BASELINE_SITES: Final[int] = 20
SUPPLY_GLASSBOX_RO_DEMAND_EXPORT_COUNT: Final[int] = 46
SUPPLY_GLASSBOX_RO_DEMAND_CORE_UI_EXPORT_COUNT: Final[int] = 24
SUPPLY_GLASSBOX_RO_DEMAND_CLIENT_EXPORT_COUNT: Final[int] = 10
SUPPLY_GLASSBOX_RO_DEMAND_API_TYPE_COUNT: Final[int] = 13
SUPPLY_GLASSBOX_COUSIN_FANOUT_WEIGHTS_BPS: Final[tuple[int, int, int, int]] = (
    9600,
    8600,
    7800,
    7250,
)
SUPPLY_GLASSBOX_CONCEPT_CATEGORY_WEIGHT_BPS: Final[int] = 6500
SUPPLY_GLASSBOX_REQUIRED_C13_STOPWORD_TAGS: Final[tuple[str, ...]] = (
    "OUT",
    "RESET",
    "S" + "ET",
)
SUPPLY_GLASSBOX_CANONICAL_NEW_LEAF_PATHS: Final[tuple[str, ...]] = (
    "web/src/screens/Screen5SupplyStudio/panels/CatalogReTriageControlsPanel.tsx",
    "web/src/screens/Screen5SupplyStudio/panels/CompilerDiagnosticsInboxPanel.tsx",
    "web/src/screens/Screen5SupplyStudio/panels/CrossSliceJoinLifecyclePanel.tsx",
    "web/src/screens/Screen5SupplyStudio/panels/SupplyAdvisoryCopilotDrawer.tsx",
    "web/src/screens/Screen5SupplyStudio/panels/SupplyCausalProofDagPanel.tsx",
)
SUPPLY_GLASSBOX_CANONICAL_AUDITED_PANEL_PATHS: Final[tuple[str, ...]] = (
    "web/src/screens/Screen5SupplyStudio/panels/CatalogReTriageControlsPanel.tsx",
    "web/src/screens/Screen5SupplyStudio/panels/CompilerDiagnosticsInboxPanel.tsx",
    "web/src/screens/Screen5SupplyStudio/panels/CrossSliceJoinLifecyclePanel.tsx",
    "web/src/screens/Screen5SupplyStudio/panels/DialectAndGapInboxPanel.tsx",
    "web/src/screens/Screen5SupplyStudio/panels/SupplyAdvisoryCopilotDrawer.tsx",
    "web/src/screens/Screen5SupplyStudio/panels/SupplyCausalProofDagPanel.tsx",
)
SUPPLY_GLASSBOX_ALLOWED_KEBAB_SVG_ATTRS: Final[frozenset[str]] = frozenset(
    {
        "dominant-baseline",
        "fill-opacity",
        "font-family",
        "font-size",
        "font-weight",
        "marker-end",
        "marker-start",
        "stroke-dasharray",
        "stroke-linecap",
        "stroke-linejoin",
        "stroke-opacity",
        "stroke-width",
        "text-anchor",
    }
)
SUPPLY_GLASSBOX_FORBIDDEN_CAMEL_SVG_ATTRS: Final[frozenset[str]] = frozenset(
    {
        "dominantBaseline",
        "fillOpacity",
        "fontFamily",
        "fontSize",
        "fontWeight",
        "markerEnd",
        "markerStart",
        "strokeDasharray",
        "strokeLinecap",
        "strokeLinejoin",
        "strokeOpacity",
        "strokeWidth",
        "textAnchor",
    }
)
SUPPLY_GLASSBOX_FORBIDDEN_DOM_SINKS: Final[tuple[str, ...]] = (
    ".innerHTML",
    ".outerHTML",
    "dangerouslySetInnerHTML",
    "document.write",
    "eval(",
    "insertAdjacentHTML",
    "localStorage",
    "new Function",
    "sessionStorage",
)
SUPPLY_GLASSBOX_MERKLE_LEAF_CODES: Final[frozenset[str]] = frozenset(
    {"C1", "C2", "C3", "C4", "C5"}
)
SUPPLY_GLASSBOX_VISIBILITY_TIERS: Final[frozenset[str]] = frozenset(
    {"L0_OVERVIEW_BANNER", "L1_STANDARD_TAB", "L2_PROGRESSIVE_DRAWER"}
)
SUPPLY_GLASSBOX_GROUNDING_STATUSES: Final[frozenset[str]] = frozenset(
    {"GROUNDED_CITED", "UNVERIFIED_ABSTAIN"}
)
SUPPLY_GLASSBOX_JOIN_LINK_MODES: Final[frozenset[str]] = frozenset(
    {"G1_VARIANT_ADDENDUM", "G2_COUPLED_ACCESSORY"}
)
SUPPLY_GLASSBOX_WHAT_IF_SIMULATION_MODES: Final[frozenset[str]] = frozenset(
    {
        "ALL",
        "BORE_AND_FLANGE",
        "CORROSION",
        "PT_ENVELOPE",
        "STATUTORY_COMPLIANCE",
    }
)
SUPPLY_GLASSBOX_RETIRED_COORDINATE_DTOS: Final[tuple[str, ...]] = (
    "Screen2QuoteSandboxEvalDto",
    "StageW4OpticalDrainReportDto",
    "StageW5TriageRunReportDto",
    "StageW5TriageRunResponseDto",
    "SupplyStudioClusterCOverviewDto",
    "TriageClusterConflictGroupDto",
)

# Strict SPA Wall-1 superset union of Q-SS-53:140 / Q-SS-55:175 currency regex
# + demandGlassbox.ts:208 commercial nouns, hardened against Rs 485.00 / Rs 485/- / Rs 485,000
# while admitting Modbus RS 485 output, RS 485, 2-wire, and RS 485/HART (ARB-S5-07).
_WALL1_CURRENCY_LITERAL_RE: Final[re.Pattern[str]] = re.compile(
    r"(?:\bunit_price\b|\btotal_price\b|\bextended_amount\b|\bcurrency\b"
    r"|\b(?:INR|USD|EUR|GBP|AED)\b|\bRs\.\s*[0-9]"
    r"|\bRs\s+(?!(?:485|232|422)(?!(?:\.\d|,\d{3}|/-))\b)[0-9]"
    r"|\u20b9|\u20ac|\u00a3|\$\s*[0-9])",
    re.IGNORECASE,
)
_RS_TELEMETRY_PROBE_RE: Final[re.Pattern[str]] = re.compile(
    r"\bRS[\s-]?(?:485|232|422)\b", re.IGNORECASE
)
_CONTROL_OR_NBSP_RE: Final[re.Pattern[str]] = re.compile(
    r"[\x00-\x1f\x7f\u00a0\u2028\u2029]"
)
_FAMILY_CODE_RE: Final[re.Pattern[str]] = re.compile(r"^[A-Z0-9][A-Z0-9_-]{1,31}$")
_ARTIFACT_ID_RE: Final[re.Pattern[str]] = re.compile(r"^[A-Za-z0-9-]{8,64}$")
_IDENTIFIER_RE: Final[re.Pattern[str]] = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:/-]{1,95}$")
_GATE_OR_STEP_REF_RE: Final[re.Pattern[str]] = re.compile(
    r"^(?:S[0-4]|C(?:[1-9]|1[0-5])|LEAF_C[1-5])$"
)
_POSIX_REL_PATH_RE: Final[re.Pattern[str]] = re.compile(
    r"^(?!.*[\r\n])(?!.*//)(?!.*(?:^|/)\.\.(?:/|$))(?!.*(?:^|/)\.(?:/|$))(?!.*/$)"
    r"(?!\.adlc/holdouts(?:/|$))(?!_local_workspace_data(?:/|$))"
    r"(?:\.adlc/)?[a-zA-Z0-9][a-zA-Z0-9_./-]{0,174}$"
)
_UTC_ISO8601_RE: Final[re.Pattern[str]] = re.compile(
    r"^\d{4}-(?:0[1-9]|1[0-2])-(?:0[1-9]|[12]\d|3[01])T(?:[01]\d|2[0-3]):[0-5]\d:[0-5]\d(?:\.\d{1,6})?Z$"
)


# ---------------------------------------------------------------------------
# 2. Closed Layer-0 Enumerations (7 StrEnums)
# ---------------------------------------------------------------------------


class SupplyGlassboxUxErrorCode(StrEnum):
    """Typed Ring-0 violation codes for Supply Glassbox UX & SLM-93 SPA invariants."""

    SVG_CAMELCASE_ATTR_FORBIDDEN = "SVG_CAMELCASE_ATTR_FORBIDDEN"
    UNSAFE_DOM_OR_HTML_SINK = "UNSAFE_DOM_OR_HTML_SINK"
    DAG_TOPOLOGY_OR_COLUMN_INVALID = "DAG_TOPOLOGY_OR_COLUMN_INVALID"
    COPILOT_AUTONOMOUS_WRITE_FORBIDDEN = "COPILOT_AUTONOMOUS_WRITE_FORBIDDEN"
    COPILOT_ROLE_MODE_MISMATCH = "COPILOT_ROLE_MODE_MISMATCH"
    WALL1_CURRENCY_LITERAL_DETECTED = "WALL1_CURRENCY_LITERAL_DETECTED"
    BW03_LEAF_CANVAS_OR_API_IMPORT = "BW03_LEAF_CANVAS_OR_API_IMPORT"
    BW03_LEAF_LOC_BUDGET_EXCEEDED = "BW03_LEAF_LOC_BUDGET_EXCEEDED"
    TENANT1_BRAND_OR_STRATUM_BETA_BLEED = "TENANT1_BRAND_OR_STRATUM_BETA_BLEED"
    STALE_BAND_B_DOMAIN_COUNT = "STALE_BAND_B_DOMAIN_COUNT"
    RETRIEVAL_WEIGHT_SCHEDULE_DRIFT = "RETRIEVAL_WEIGHT_SCHEDULE_DRIFT"
    JOIN_Z1_DUAL_KEY_OR_STEPUP_MISSING = "JOIN_Z1_DUAL_KEY_OR_STEPUP_MISSING"
    CONTRACT_FIELD_VALIDATION_FAILED = "CONTRACT_FIELD_VALIDATION_FAILED"


class SupplyDagColumnKind(StrEnum):
    """Strict 3-column causal proof DAG layout mirroring Demand's ReasoningGraphExplorerPanel."""

    SOURCE_ANCHOR_BBOX = "SOURCE_ANCHOR_BBOX"
    GUILD_STEP_AND_LINKER_GATE = "GUILD_STEP_AND_LINKER_GATE"
    MERKLE_LEAF_AND_SEAL = "MERKLE_LEAF_AND_SEAL"


class SupplyCopilotUiMode(StrEnum):
    """Three read-only Glassbox UI presentation modes mapped 1:1 to Q-SS-52 SupplyAdvisoryMode."""

    EXPLAIN_EXTRACTION_OR_GATE = "EXPLAIN_EXTRACTION_OR_GATE"
    DRAFT_CONSTRAINED_OVERLAY = "DRAFT_CONSTRAINED_OVERLAY"
    SAFETY_WHAT_IF_PREFILL = "SAFETY_WHAT_IF_PREFILL"


class SupplyCopilotUiActorRole(StrEnum):
    """Dual human personas in SupplyAdvisoryCopilotDrawer mapped 1:1 to Q-SS-52 AdvisoryActorRole."""

    CATALOG_STEWARD = "CATALOG_STEWARD"
    SAFETY_APPROVER = "SAFETY_APPROVER"


class SupplyRetriageUiCohortScope(StrEnum):
    """Explicit UPG-02 Cohort Scope toggle retiring hardcoded includeAlreadyTriaged: false."""

    NEW_UPLOADS_ONLY = "NEW_UPLOADS_ONLY"
    RETRIAGE_EXISTING_CATALOG = "RETRIAGE_EXISTING_CATALOG"
    TARGETED_ARTIFACTS = "TARGETED_ARTIFACTS"


class SupplyDiagnosticUiWidgetKind(StrEnum):
    """Closed 6-widget Stratum-alpha taxonomy matching Q-SS-42 AdaptivePanelWidgetKind."""

    NUMERIC_FORMULA_PREVIEW = "NUMERIC_FORMULA_PREVIEW"
    DECISION_TABLE_MATRIX = "DECISION_TABLE_MATRIX"
    STATUTORY_CERT_CHECKLIST = "STATUTORY_CERT_CHECKLIST"
    COUPLING_CLEARANCE_DIAGRAM = "COUPLING_CLEARANCE_DIAGRAM"
    COUPLED_ACCESSORY_STACKUP = "COUPLED_ACCESSORY_STACKUP"
    ENVELOPE_AND_RATING_CHECKER = "ENVELOPE_AND_RATING_CHECKER"


class SupplyGlassboxGateVerdict(StrEnum):
    """Binary fail-closed verdict for Glassbox UX & SLM-93 static/runtime contract checks."""

    PASS = "PASS"
    FAIL = "FAIL"


_ROLE_TO_BACKEND_ROLE: Final[dict[SupplyCopilotUiActorRole, str]] = {
    SupplyCopilotUiActorRole.CATALOG_STEWARD: "CATALOG_STEWARD",
    SupplyCopilotUiActorRole.SAFETY_APPROVER: "SAFETY_ENGINEER",
}
_UI_MODE_TO_ADVISORY_MODE: Final[dict[SupplyCopilotUiMode, str]] = {
    SupplyCopilotUiMode.EXPLAIN_EXTRACTION_OR_GATE: "BROCHURE_IDENTITY_AND_LEXICON_AUDIT",
    SupplyCopilotUiMode.DRAFT_CONSTRAINED_OVERLAY: "JOIN_AND_OVERLAY_REBASE_AUDIT",
    SupplyCopilotUiMode.SAFETY_WHAT_IF_PREFILL: "SAFETY_ENVELOPE_AND_STANDARDS_AUDIT",
}
# Aligned 1:1 with sealed Q-SS-52:101-106 & ARB-S5-07: SAFETY_APPROVER has read-only context
# (stage_draft=False, what_if=False) in Modes 1-2; CATALOG_STEWARD is hard-blocked in Mode 3.
_ROLE_ALLOWED_MODES: Final[dict[SupplyCopilotUiActorRole, frozenset[SupplyCopilotUiMode]]] = {
    SupplyCopilotUiActorRole.CATALOG_STEWARD: frozenset(
        {
            SupplyCopilotUiMode.EXPLAIN_EXTRACTION_OR_GATE,
            SupplyCopilotUiMode.DRAFT_CONSTRAINED_OVERLAY,
        }
    ),
    SupplyCopilotUiActorRole.SAFETY_APPROVER: frozenset(
        {
            SupplyCopilotUiMode.EXPLAIN_EXTRACTION_OR_GATE,
            SupplyCopilotUiMode.DRAFT_CONSTRAINED_OVERLAY,
            SupplyCopilotUiMode.SAFETY_WHAT_IF_PREFILL,
        }
    ),
}
_COLUMN_RANK: Final[dict[SupplyDagColumnKind, int]] = {
    SupplyDagColumnKind.SOURCE_ANCHOR_BBOX: 0,
    SupplyDagColumnKind.GUILD_STEP_AND_LINKER_GATE: 1,
    SupplyDagColumnKind.MERKLE_LEAF_AND_SEAL: 2,
}


# ---------------------------------------------------------------------------
# 3. Typed Ring-0 Exceptions (4 Exceptions)
# ---------------------------------------------------------------------------


class SupplyGlassboxUxContractError(ValueError):
    """Base fail-closed exception for all Supply Glassbox UX Ring-0 contract breaches."""

    def __init__(self, error_code: SupplyGlassboxUxErrorCode, detail: str) -> None:
        if not isinstance(error_code, SupplyGlassboxUxErrorCode):
            raise TypeError("error_code must be a SupplyGlassboxUxErrorCode instance")
        if (
            not isinstance(detail, str)
            or not detail.strip()
            or _CONTROL_OR_NBSP_RE.search(detail) is not None
        ):
            raise TypeError("detail must be a clean non-empty string without control characters")
        self.error_code = error_code
        self.detail = detail
        super().__init__(f"[{error_code.value}] {detail}")


class SupplyDagSvgPurityViolationError(SupplyGlassboxUxContractError):
    """Raised on React camelCase SVG attributes, unsafe DOM sinks, or broken 3-col DAG."""


class SupplyCopilotUiBoundaryViolationError(SupplyGlassboxUxContractError):
    """Raised on autonomous apply controls, chiral role/mode violations, or Wall-1 leaks."""


class SupplyGlassboxTenantBleedError(SupplyGlassboxUxContractError):
    """Raised on Tenant-1 brand bleed, Stratum-beta hardcodes, bw03 breaches, or Band-B drift."""


# ---------------------------------------------------------------------------
# 4. Internal Strict Validation Helpers (Zero Any, Zero float, Zero bare assert)
# ---------------------------------------------------------------------------


def _require_non_bool_int(
    value: object,
    field_name: str,
    *,
    min_value: int = PG_BIGINT_MIN,
    max_value: int = PG_BIGINT_MAX,
) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise SupplyGlassboxUxContractError(
            SupplyGlassboxUxErrorCode.CONTRACT_FIELD_VALIDATION_FAILED,
            f"{field_name} must be a non-bool int",
        )
    if value < min_value or value > max_value:
        raise SupplyGlassboxUxContractError(
            SupplyGlassboxUxErrorCode.CONTRACT_FIELD_VALIDATION_FAILED,
            f"{field_name}={value} out of bounds [{min_value}, {max_value}]",
        )
    return value


def _require_strict_bool(value: object, field_name: str) -> bool:
    if not isinstance(value, bool):
        raise SupplyGlassboxUxContractError(
            SupplyGlassboxUxErrorCode.CONTRACT_FIELD_VALIDATION_FAILED,
            f"{field_name} must be a strict bool",
        )
    return value


def _require_clean_str(
    value: object,
    field_name: str,
    *,
    min_len: int = 1,
    max_len: int = 256,
) -> str:
    if not isinstance(value, str):
        raise SupplyGlassboxUxContractError(
            SupplyGlassboxUxErrorCode.CONTRACT_FIELD_VALIDATION_FAILED,
            f"{field_name} must be a str",
        )
    if len(value) < min_len or len(value) > max_len or value.strip() != value:
        raise SupplyGlassboxUxContractError(
            SupplyGlassboxUxErrorCode.CONTRACT_FIELD_VALIDATION_FAILED,
            f"{field_name} failed length or surrounding-whitespace bounds",
        )
    if _CONTROL_OR_NBSP_RE.search(value) is not None:
        raise SupplyGlassboxUxContractError(
            SupplyGlassboxUxErrorCode.CONTRACT_FIELD_VALIDATION_FAILED,
            f"{field_name} contains forbidden control, newline, or NBSP/LS/PS characters",
        )
    return value


def _require_identifier(
    value: object,
    field_name: str,
    *,
    min_len: int = 2,
    max_len: int = 96,
) -> str:
    text = _require_clean_str(value, field_name, min_len=min_len, max_len=max_len)
    if _IDENTIFIER_RE.fullmatch(text) is None:
        raise SupplyGlassboxUxContractError(
            SupplyGlassboxUxErrorCode.CONTRACT_FIELD_VALIDATION_FAILED,
            f"{field_name} failed canonical identifier format: {text}",
        )
    return text


def _require_utc_iso8601(value: object, field_name: str) -> str:
    text = _require_clean_str(value, field_name, min_len=20, max_len=32)
    if _UTC_ISO8601_RE.fullmatch(text) is None:
        raise SupplyGlassboxUxContractError(
            SupplyGlassboxUxErrorCode.CONTRACT_FIELD_VALIDATION_FAILED,
            f"{field_name} must be strict RFC-3339 UTC ISO-8601 ending in Z",
        )
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError as exc:
        raise SupplyGlassboxUxContractError(
            SupplyGlassboxUxErrorCode.CONTRACT_FIELD_VALIDATION_FAILED,
            f"{field_name} is not a valid calendar date-time: {exc}",
        ) from exc
    if parsed.tzinfo is None:
        raise SupplyGlassboxUxContractError(
            SupplyGlassboxUxErrorCode.CONTRACT_FIELD_VALIDATION_FAILED,
            f"{field_name} must carry UTC timezone information",
        )
    return text


def _require_posix_rel_path(value: object, field_name: str) -> str:
    text = _require_clean_str(
        value,
        field_name,
        min_len=1,
        max_len=SUPPLY_GLASSBOX_MAX_REL_PATH_CHARS,
    )
    if _POSIX_REL_PATH_RE.fullmatch(text) is None:
        raise SupplyGlassboxUxContractError(
            SupplyGlassboxUxErrorCode.CONTRACT_FIELD_VALIDATION_FAILED,
            f"{field_name} failed canonical POSIX path-traversal guard: {text}",
        )
    if SUPPLY_GLASSBOX_WORKSPACE_PREFIX_CHARS + len(text) > SUPPLY_GLASSBOX_MAX_WIN32_PATH_CHARS:
        raise SupplyGlassboxUxContractError(
            SupplyGlassboxUxErrorCode.CONTRACT_FIELD_VALIDATION_FAILED,
            f"{field_name} exceeds Win32 <240-char path ceiling",
        )
    return text


def _require_sorted_unique_str_tuple(
    value: object,
    field_name: str,
    *,
    max_items: int = 256,
    path_mode: bool = False,
) -> tuple[str, ...]:
    if not isinstance(value, tuple):
        raise SupplyGlassboxUxContractError(
            SupplyGlassboxUxErrorCode.CONTRACT_FIELD_VALIDATION_FAILED,
            f"{field_name} must be a strict tuple[str, ...]",
        )
    if len(value) > max_items:
        raise SupplyGlassboxUxContractError(
            SupplyGlassboxUxErrorCode.CONTRACT_FIELD_VALIDATION_FAILED,
            f"{field_name} exceeds max_items={max_items}",
        )
    validated: list[str] = []
    for item in value:
        clean = (
            _require_posix_rel_path(item, field_name)
            if path_mode
            else _require_clean_str(item, field_name, min_len=1, max_len=128)
        )
        validated.append(clean)
    if len(set(validated)) != len(validated) or validated != sorted(validated):
        raise SupplyGlassboxUxContractError(
            SupplyGlassboxUxErrorCode.CONTRACT_FIELD_VALIDATION_FAILED,
            f"{field_name} must be strictly sorted ascending with unique entries",
        )
    return value


# ---------------------------------------------------------------------------
# 5. Frozen Layer-0 Dataclass Contracts (10 Frozen Dataclasses)
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class SupplyDagNodeSpec:
    """Immutable node inside SupplyCausalProofDagPanel's 3-column Preact SVG proof graph."""

    node_id: str
    column_kind: SupplyDagColumnKind
    label: str
    confidence_bps: int
    source_artifact_id: str | None
    source_page_number: int | None
    bbox_clickable: bool
    merkle_leaf_code: str | None

    def __post_init__(self) -> None:
        node_id = _require_clean_str(self.node_id, "node_id", min_len=2, max_len=96)
        if _IDENTIFIER_RE.fullmatch(node_id) is None:
            raise SupplyDagSvgPurityViolationError(
                SupplyGlassboxUxErrorCode.DAG_TOPOLOGY_OR_COLUMN_INVALID,
                f"Invalid node_id format: {node_id}",
            )
        if not isinstance(self.column_kind, SupplyDagColumnKind):
            raise SupplyDagSvgPurityViolationError(
                SupplyGlassboxUxErrorCode.DAG_TOPOLOGY_OR_COLUMN_INVALID,
                "column_kind must be a SupplyDagColumnKind instance",
            )
        _require_clean_str(self.label, "label", min_len=2, max_len=160)
        _require_non_bool_int(self.confidence_bps, "confidence_bps", min_value=0, max_value=10000)
        bbox_click = _require_strict_bool(self.bbox_clickable, "bbox_clickable")

        if self.column_kind is SupplyDagColumnKind.SOURCE_ANCHOR_BBOX:
            if self.source_artifact_id is None or self.source_page_number is None or not bbox_click:
                raise SupplyDagSvgPurityViolationError(
                    SupplyGlassboxUxErrorCode.DAG_TOPOLOGY_OR_COLUMN_INVALID,
                    "SOURCE_ANCHOR_BBOX node requires source_artifact_id, source_page_number, and bbox_clickable=True",
                )
            art_id = _require_clean_str(
                self.source_artifact_id, "source_artifact_id", min_len=8, max_len=64
            )
            if _ARTIFACT_ID_RE.fullmatch(art_id) is None:
                raise SupplyDagSvgPurityViolationError(
                    SupplyGlassboxUxErrorCode.DAG_TOPOLOGY_OR_COLUMN_INVALID,
                    f"source_artifact_id failed canonical ASCII alphanumeric/hyphen pattern: {art_id}",
                )
            _require_non_bool_int(
                self.source_page_number, "source_page_number", min_value=1, max_value=10000
            )
            if self.merkle_leaf_code is not None:
                raise SupplyDagSvgPurityViolationError(
                    SupplyGlassboxUxErrorCode.DAG_TOPOLOGY_OR_COLUMN_INVALID,
                    "SOURCE_ANCHOR_BBOX node cannot carry merkle_leaf_code",
                )
        elif self.column_kind is SupplyDagColumnKind.MERKLE_LEAF_AND_SEAL:
            if (
                not isinstance(self.merkle_leaf_code, str)
                or self.merkle_leaf_code not in SUPPLY_GLASSBOX_MERKLE_LEAF_CODES
            ):
                raise SupplyDagSvgPurityViolationError(
                    SupplyGlassboxUxErrorCode.DAG_TOPOLOGY_OR_COLUMN_INVALID,
                    "MERKLE_LEAF_AND_SEAL node requires merkle_leaf_code in C1..C5",
                )
            if (
                self.source_artifact_id is not None
                or self.source_page_number is not None
                or bbox_click
            ):
                raise SupplyDagSvgPurityViolationError(
                    SupplyGlassboxUxErrorCode.DAG_TOPOLOGY_OR_COLUMN_INVALID,
                    "MERKLE_LEAF_AND_SEAL node cannot carry bbox click or source page coordinates",
                )
        else:
            if (
                self.source_artifact_id is not None
                or self.source_page_number is not None
                or bbox_click
                or self.merkle_leaf_code is not None
            ):
                raise SupplyDagSvgPurityViolationError(
                    SupplyGlassboxUxErrorCode.DAG_TOPOLOGY_OR_COLUMN_INVALID,
                    "GUILD_STEP_AND_LINKER_GATE node must omit bbox and merkle leaf fields",
                )


@dataclass(frozen=True, slots=True)
class SupplyDagEdgeSpec:
    """Directed forward causal edge between adjacent or monotone DAG columns."""

    edge_id: str
    source_node_id: str
    target_node_id: str
    gate_or_step_ref: str

    def __post_init__(self) -> None:
        eid = _require_clean_str(self.edge_id, "edge_id", min_len=2, max_len=96)
        src = _require_clean_str(self.source_node_id, "source_node_id", min_len=2, max_len=96)
        dst = _require_clean_str(self.target_node_id, "target_node_id", min_len=2, max_len=96)
        for fname, fval in (
            ("edge_id", eid),
            ("source_node_id", src),
            ("target_node_id", dst),
        ):
            if _IDENTIFIER_RE.fullmatch(fval) is None:
                raise SupplyDagSvgPurityViolationError(
                    SupplyGlassboxUxErrorCode.DAG_TOPOLOGY_OR_COLUMN_INVALID,
                    f"Invalid {fname} format: {fval}",
                )
        if src == dst:
            raise SupplyDagSvgPurityViolationError(
                SupplyGlassboxUxErrorCode.DAG_TOPOLOGY_OR_COLUMN_INVALID,
                "Self-loop edges are forbidden in causal proof DAG",
            )
        ref = _require_clean_str(self.gate_or_step_ref, "gate_or_step_ref", min_len=2, max_len=16)
        if _GATE_OR_STEP_REF_RE.fullmatch(ref) is None:
            raise SupplyDagSvgPurityViolationError(
                SupplyGlassboxUxErrorCode.DAG_TOPOLOGY_OR_COLUMN_INVALID,
                f"gate_or_step_ref must match S0..S4, C1..C15, or LEAF_C1..C5: {ref}",
            )


@dataclass(frozen=True, slots=True)
class SupplyDagCausalProofViewDto:
    """Verified 3-column Preact kebab-case SVG proof DAG contract backed by route N20."""

    family_code: str
    route_path: str
    rendered_at_utc_iso: str
    nodes: tuple[SupplyDagNodeSpec, ...]
    edges: tuple[SupplyDagEdgeSpec, ...]
    svg_attributes_used: tuple[str, ...]
    raw_receipt_json_toggle_enabled: bool
    bbox_spotlight_callback_wired: bool
    verdict: SupplyGlassboxGateVerdict

    def __post_init__(self) -> None:
        fam = _require_clean_str(self.family_code, "family_code", min_len=2, max_len=32)
        if _FAMILY_CODE_RE.fullmatch(fam) is None:
            raise SupplyDagSvgPurityViolationError(
                SupplyGlassboxUxErrorCode.CONTRACT_FIELD_VALIDATION_FAILED,
                f"Invalid family_code: {fam}",
            )
        if not isinstance(self.route_path, str) or self.route_path != SUPPLY_GLASSBOX_DAG_ROUTE_PATH:
            raise SupplyDagSvgPurityViolationError(
                SupplyGlassboxUxErrorCode.DAG_TOPOLOGY_OR_COLUMN_INVALID,
                f"route_path must equal canonical N20 path {SUPPLY_GLASSBOX_DAG_ROUTE_PATH}",
            )
        _require_utc_iso8601(self.rendered_at_utc_iso, "rendered_at_utc_iso")
        if (
            not isinstance(self.nodes, tuple)
            or not self.nodes
            or len(self.nodes) > SUPPLY_GLASSBOX_DAG_MAX_NODES
        ):
            raise SupplyDagSvgPurityViolationError(
                SupplyGlassboxUxErrorCode.DAG_TOPOLOGY_OR_COLUMN_INVALID,
                f"nodes must be a tuple[SupplyDagNodeSpec, ...] with 1..{SUPPLY_GLASSBOX_DAG_MAX_NODES} items",
            )
        if not isinstance(self.edges, tuple) or len(self.edges) > SUPPLY_GLASSBOX_DAG_MAX_EDGES:
            raise SupplyDagSvgPurityViolationError(
                SupplyGlassboxUxErrorCode.DAG_TOPOLOGY_OR_COLUMN_INVALID,
                f"edges must be a strict tuple[SupplyDagEdgeSpec, ...] with <= {SUPPLY_GLASSBOX_DAG_MAX_EDGES} items",
            )
        node_map: dict[str, SupplyDagNodeSpec] = {}
        for node in self.nodes:
            if not isinstance(node, SupplyDagNodeSpec):
                raise SupplyDagSvgPurityViolationError(
                    SupplyGlassboxUxErrorCode.DAG_TOPOLOGY_OR_COLUMN_INVALID,
                    "Every node must be a SupplyDagNodeSpec instance",
                )
            if node.node_id in node_map:
                raise SupplyDagSvgPurityViolationError(
                    SupplyGlassboxUxErrorCode.DAG_TOPOLOGY_OR_COLUMN_INVALID,
                    f"Duplicate node_id: {node.node_id}",
                )
            node_map[node.node_id] = node
        edge_ids: set[str] = set()
        for edge in self.edges:
            if not isinstance(edge, SupplyDagEdgeSpec):
                raise SupplyDagSvgPurityViolationError(
                    SupplyGlassboxUxErrorCode.DAG_TOPOLOGY_OR_COLUMN_INVALID,
                    "Every edge must be a SupplyDagEdgeSpec instance",
                )
            if edge.edge_id in edge_ids:
                raise SupplyDagSvgPurityViolationError(
                    SupplyGlassboxUxErrorCode.DAG_TOPOLOGY_OR_COLUMN_INVALID,
                    f"Duplicate edge_id: {edge.edge_id}",
                )
            edge_ids.add(edge.edge_id)
            if edge.source_node_id not in node_map or edge.target_node_id not in node_map:
                raise SupplyDagSvgPurityViolationError(
                    SupplyGlassboxUxErrorCode.DAG_TOPOLOGY_OR_COLUMN_INVALID,
                    f"Edge {edge.edge_id} references unknown node",
                )
            if (
                _COLUMN_RANK[node_map[edge.source_node_id].column_kind]
                >= _COLUMN_RANK[node_map[edge.target_node_id].column_kind]
            ):
                raise SupplyDagSvgPurityViolationError(
                    SupplyGlassboxUxErrorCode.DAG_TOPOLOGY_OR_COLUMN_INVALID,
                    f"Edge {edge.edge_id} violates strictly forward 3-column DAG order",
                )
        attrs = _require_sorted_unique_str_tuple(
            self.svg_attributes_used, "svg_attributes_used", max_items=64
        )
        raw_toggle = _require_strict_bool(
            self.raw_receipt_json_toggle_enabled, "raw_receipt_json_toggle_enabled"
        )
        bbox_cb = _require_strict_bool(
            self.bbox_spotlight_callback_wired, "bbox_spotlight_callback_wired"
        )
        if not isinstance(self.verdict, SupplyGlassboxGateVerdict):
            raise SupplyDagSvgPurityViolationError(
                SupplyGlassboxUxErrorCode.CONTRACT_FIELD_VALIDATION_FAILED,
                "verdict must be a SupplyGlassboxGateVerdict instance",
            )
        has_all_three_cols = {n.column_kind for n in self.nodes} == set(SupplyDagColumnKind)
        camel_hits = [a for a in attrs if a in SUPPLY_GLASSBOX_FORBIDDEN_CAMEL_SVG_ATTRS]
        unknown_attrs = [a for a in attrs if a not in SUPPLY_GLASSBOX_ALLOWED_KEBAB_SVG_ATTRS]
        expected_pass = (
            has_all_three_cols
            and len(self.edges) >= 2
            and len(attrs) >= 1
            and not camel_hits
            and not unknown_attrs
            and raw_toggle
            and bbox_cb
        )
        expected_verdict = (
            SupplyGlassboxGateVerdict.PASS if expected_pass else SupplyGlassboxGateVerdict.FAIL
        )
        if self.verdict is not expected_verdict:
            raise SupplyDagSvgPurityViolationError(
                SupplyGlassboxUxErrorCode.SVG_CAMELCASE_ATTR_FORBIDDEN
                if camel_hits
                else SupplyGlassboxUxErrorCode.DAG_TOPOLOGY_OR_COLUMN_INVALID,
                f"Bidirectional verdict mismatch: expected {expected_verdict.value}",
            )


@dataclass(frozen=True, slots=True)
class SupplyCopilotUiActionPolicyDto:
    """Zero-auto-write chiral UI action policy for SupplyAdvisoryCopilotDrawer (UPG-04)."""

    actor_role: SupplyCopilotUiActorRole
    mapped_backend_role: str
    ui_mode: SupplyCopilotUiMode
    mapped_advisory_mode: str
    grounding_status: str
    evaluated_at_utc_iso: str
    citation_chip_count: int
    has_autonomous_apply_button: bool
    stages_draft_overlay_for_human_review: bool
    what_if_prefill_enabled: bool
    p53_prompt_guard_passed: bool
    verdict: SupplyGlassboxGateVerdict

    def __post_init__(self) -> None:
        if not isinstance(self.actor_role, SupplyCopilotUiActorRole):
            raise SupplyCopilotUiBoundaryViolationError(
                SupplyGlassboxUxErrorCode.COPILOT_ROLE_MODE_MISMATCH,
                "actor_role must be a SupplyCopilotUiActorRole instance",
            )
        if not isinstance(self.ui_mode, SupplyCopilotUiMode):
            raise SupplyCopilotUiBoundaryViolationError(
                SupplyGlassboxUxErrorCode.COPILOT_ROLE_MODE_MISMATCH,
                "ui_mode must be a SupplyCopilotUiMode instance",
            )
        if (
            not isinstance(self.mapped_backend_role, str)
            or self.mapped_backend_role != _ROLE_TO_BACKEND_ROLE[self.actor_role]
        ):
            raise SupplyCopilotUiBoundaryViolationError(
                SupplyGlassboxUxErrorCode.COPILOT_ROLE_MODE_MISMATCH,
                f"mapped_backend_role mismatch for {self.actor_role.value}",
            )
        if (
            not isinstance(self.mapped_advisory_mode, str)
            or self.mapped_advisory_mode != _UI_MODE_TO_ADVISORY_MODE[self.ui_mode]
        ):
            raise SupplyCopilotUiBoundaryViolationError(
                SupplyGlassboxUxErrorCode.COPILOT_ROLE_MODE_MISMATCH,
                f"mapped_advisory_mode mismatch for {self.ui_mode.value}",
            )
        if (
            not isinstance(self.grounding_status, str)
            or self.grounding_status not in SUPPLY_GLASSBOX_GROUNDING_STATUSES
        ):
            raise SupplyCopilotUiBoundaryViolationError(
                SupplyGlassboxUxErrorCode.CONTRACT_FIELD_VALIDATION_FAILED,
                f"Unsupported grounding_status: {self.grounding_status}",
            )
        _require_utc_iso8601(self.evaluated_at_utc_iso, "evaluated_at_utc_iso")
        cites = _require_non_bool_int(
            self.citation_chip_count, "citation_chip_count", min_value=0, max_value=256
        )
        auto_apply = _require_strict_bool(
            self.has_autonomous_apply_button, "has_autonomous_apply_button"
        )
        stage_draft = _require_strict_bool(
            self.stages_draft_overlay_for_human_review, "stages_draft_overlay_for_human_review"
        )
        what_if = _require_strict_bool(self.what_if_prefill_enabled, "what_if_prefill_enabled")
        p53_ok = _require_strict_bool(self.p53_prompt_guard_passed, "p53_prompt_guard_passed")
        if not isinstance(self.verdict, SupplyGlassboxGateVerdict):
            raise SupplyCopilotUiBoundaryViolationError(
                SupplyGlassboxUxErrorCode.CONTRACT_FIELD_VALIDATION_FAILED,
                "verdict must be a SupplyGlassboxGateVerdict instance",
            )

        role_mode_ok = self.ui_mode in _ROLE_ALLOWED_MODES[self.actor_role]
        grounding_ok = (
            (self.grounding_status == "GROUNDED_CITED" and cites >= 1)
            or (
                self.grounding_status == "UNVERIFIED_ABSTAIN"
                and not stage_draft
                and not what_if
            )
        )
        mode_action_ok = (
            (
                not stage_draft
                or (
                    self.actor_role is SupplyCopilotUiActorRole.CATALOG_STEWARD
                    and self.ui_mode is SupplyCopilotUiMode.DRAFT_CONSTRAINED_OVERLAY
                )
            )
            and (
                not what_if
                or (
                    self.actor_role is SupplyCopilotUiActorRole.SAFETY_APPROVER
                    and self.ui_mode is SupplyCopilotUiMode.SAFETY_WHAT_IF_PREFILL
                )
            )
        )
        expected_pass = (
            role_mode_ok and grounding_ok and mode_action_ok and (not auto_apply) and p53_ok
        )
        expected_verdict = (
            SupplyGlassboxGateVerdict.PASS if expected_pass else SupplyGlassboxGateVerdict.FAIL
        )
        if self.verdict is not expected_verdict:
            raise SupplyCopilotUiBoundaryViolationError(
                SupplyGlassboxUxErrorCode.COPILOT_AUTONOMOUS_WRITE_FORBIDDEN
                if auto_apply
                else SupplyGlassboxUxErrorCode.COPILOT_ROLE_MODE_MISMATCH,
                f"Bidirectional Copilot verdict mismatch: expected {expected_verdict.value}",
            )


@dataclass(frozen=True, slots=True)
class SupplyRetriageUiDiffViewDto:
    """Non-destructive UPG-02 re-triage UI view contract for CatalogReTriageControlsPanel."""

    reanalysis_run_id: str
    cohort_scope: SupplyRetriageUiCohortScope
    zero_ocr_cost_badge_shown: bool
    async_http_status_code: int
    added_slice_count: int
    removed_slice_count: int
    modified_slice_count: int
    expected_family_epoch_count: int
    amber_clamp_reasons: tuple[str, ...]
    dual_pane_overlap_callback_wired: bool
    imports_bps_canvas_directly: bool

    def __post_init__(self) -> None:
        _require_identifier(self.reanalysis_run_id, "reanalysis_run_id", min_len=8, max_len=64)
        if not isinstance(self.cohort_scope, SupplyRetriageUiCohortScope):
            raise SupplyGlassboxUxContractError(
                SupplyGlassboxUxErrorCode.CONTRACT_FIELD_VALIDATION_FAILED,
                "cohort_scope must be a SupplyRetriageUiCohortScope instance",
            )
        zero_ocr_badge = _require_strict_bool(
            self.zero_ocr_cost_badge_shown, "zero_ocr_cost_badge_shown"
        )
        status_code = _require_non_bool_int(
            self.async_http_status_code, "async_http_status_code", min_value=200, max_value=299
        )
        if self.cohort_scope is not SupplyRetriageUiCohortScope.NEW_UPLOADS_ONLY:
            if status_code != 202:
                raise SupplyGlassboxUxContractError(
                    SupplyGlassboxUxErrorCode.CONTRACT_FIELD_VALIDATION_FAILED,
                    "Existing-catalog and targeted re-triage MUST dispatch async HTTP 202 Accepted",
                )
            if not zero_ocr_badge:
                raise SupplyGlassboxUxContractError(
                    SupplyGlassboxUxErrorCode.CONTRACT_FIELD_VALIDATION_FAILED,
                    "Existing-catalog and targeted re-triage MUST show the Rs. 0 OCR badge",
                )
        _require_non_bool_int(self.added_slice_count, "added_slice_count", min_value=0, max_value=100000)
        _require_non_bool_int(self.removed_slice_count, "removed_slice_count", min_value=0, max_value=100000)
        _require_non_bool_int(self.modified_slice_count, "modified_slice_count", min_value=0, max_value=100000)
        _require_non_bool_int(
            self.expected_family_epoch_count,
            "expected_family_epoch_count",
            min_value=0,
            max_value=100000,
        )
        _require_sorted_unique_str_tuple(self.amber_clamp_reasons, "amber_clamp_reasons", max_items=32)
        _require_strict_bool(
            self.dual_pane_overlap_callback_wired, "dual_pane_overlap_callback_wired"
        )
        imports_canvas = _require_strict_bool(
            self.imports_bps_canvas_directly, "imports_bps_canvas_directly"
        )
        if imports_canvas:
            raise SupplyGlassboxTenantBleedError(
                SupplyGlassboxUxErrorCode.BW03_LEAF_CANVAS_OR_API_IMPORT,
                "CatalogReTriageControlsPanel must NEVER import BpsCanvasViewport directly (bw03 trap)",
            )


@dataclass(frozen=True, slots=True)
class SupplyJoinUiRevokeGateDto:
    """G1/G2 dry-run and Z1 dual-key revocation UI gate for CrossSliceJoinLifecyclePanel."""

    join_id: str
    link_mode: str
    is_z1_or_must_attach: bool
    dry_run_latency_budget_ms: int
    proposer_authorization_header_present: bool
    step_up_auth_age_seconds: int
    rationale_p53_guard_passed: bool
    dual_join_proof_callback_wired: bool
    imports_bps_canvas_directly: bool
    verdict: SupplyGlassboxGateVerdict

    def __post_init__(self) -> None:
        _require_identifier(self.join_id, "join_id", min_len=4, max_len=64)
        if not isinstance(self.link_mode, str) or self.link_mode not in SUPPLY_GLASSBOX_JOIN_LINK_MODES:
            raise SupplyGlassboxUxContractError(
                SupplyGlassboxUxErrorCode.CONTRACT_FIELD_VALIDATION_FAILED,
                f"link_mode must be one of {sorted(SUPPLY_GLASSBOX_JOIN_LINK_MODES)}",
            )
        z1_req = _require_strict_bool(self.is_z1_or_must_attach, "is_z1_or_must_attach")
        dry_ms = _require_non_bool_int(
            self.dry_run_latency_budget_ms, "dry_run_latency_budget_ms", min_value=1, max_value=5000
        )
        has_proposer = _require_strict_bool(
            self.proposer_authorization_header_present, "proposer_authorization_header_present"
        )
        stepup_age = _require_non_bool_int(
            self.step_up_auth_age_seconds, "step_up_auth_age_seconds", min_value=0, max_value=86400
        )
        p53_ok = _require_strict_bool(
            self.rationale_p53_guard_passed, "rationale_p53_guard_passed"
        )
        dual_cb = _require_strict_bool(
            self.dual_join_proof_callback_wired, "dual_join_proof_callback_wired"
        )
        imports_canvas = _require_strict_bool(
            self.imports_bps_canvas_directly, "imports_bps_canvas_directly"
        )
        if not isinstance(self.verdict, SupplyGlassboxGateVerdict):
            raise SupplyGlassboxUxContractError(
                SupplyGlassboxUxErrorCode.CONTRACT_FIELD_VALIDATION_FAILED,
                "verdict must be a SupplyGlassboxGateVerdict instance",
            )
        z1_ok = (not z1_req) or (
            has_proposer and stepup_age <= SUPPLY_GLASSBOX_Z1_STEPUP_MAX_AGE_SECONDS
        )
        expected_pass = (
            z1_ok
            and dry_ms <= SUPPLY_GLASSBOX_JOIN_DRY_RUN_MAX_MS
            and p53_ok
            and dual_cb
            and (not imports_canvas)
        )
        expected_verdict = (
            SupplyGlassboxGateVerdict.PASS if expected_pass else SupplyGlassboxGateVerdict.FAIL
        )
        if self.verdict is not expected_verdict:
            raise SupplyGlassboxUxContractError(
                SupplyGlassboxUxErrorCode.JOIN_Z1_DUAL_KEY_OR_STEPUP_MISSING,
                f"Join UI revoke gate verdict mismatch: expected {expected_verdict.value}",
            )


@dataclass(frozen=True, slots=True)
class SupplyDiagnosticUiPanelRenderSpec:
    """Closed-enum Stratum-alpha render descriptor for AdaptiveVerticalWidgetRenderer."""

    panel_id: str
    widget_kind: SupplyDiagnosticUiWidgetKind
    visibility_tier: str
    has_vertical_noun_hardcode: bool
    has_raw_html_or_eval: bool

    def __post_init__(self) -> None:
        _require_identifier(self.panel_id, "panel_id", min_len=2, max_len=96)
        if not isinstance(self.widget_kind, SupplyDiagnosticUiWidgetKind):
            raise SupplyGlassboxUxContractError(
                SupplyGlassboxUxErrorCode.CONTRACT_FIELD_VALIDATION_FAILED,
                "widget_kind must be a SupplyDiagnosticUiWidgetKind instance",
            )
        if (
            not isinstance(self.visibility_tier, str)
            or self.visibility_tier not in SUPPLY_GLASSBOX_VISIBILITY_TIERS
        ):
            raise SupplyGlassboxUxContractError(
                SupplyGlassboxUxErrorCode.CONTRACT_FIELD_VALIDATION_FAILED,
                f"visibility_tier must be in {sorted(SUPPLY_GLASSBOX_VISIBILITY_TIERS)}",
            )
        _require_strict_bool(self.has_vertical_noun_hardcode, "has_vertical_noun_hardcode")
        _require_strict_bool(self.has_raw_html_or_eval, "has_raw_html_or_eval")


@dataclass(frozen=True, slots=True)
class SupplyGlassboxLeafPurityRecord:
    """Static AST purity observation for one bw03-clean Supply Glassbox leaf panel."""

    rel_posix_path: str
    win32_full_path_len: int
    loc_count: int
    max_loc_budget: int
    direct_or_transitive_api_import_count: int
    imports_bps_canvas_directly: bool
    unsafe_dom_sink_count: int
    camel_case_svg_attr_count: int

    def __post_init__(self) -> None:
        path = _require_posix_rel_path(self.rel_posix_path, "rel_posix_path")
        expected_win32 = SUPPLY_GLASSBOX_WORKSPACE_PREFIX_CHARS + len(path)
        win32_len = _require_non_bool_int(
            self.win32_full_path_len,
            "win32_full_path_len",
            min_value=SUPPLY_GLASSBOX_WORKSPACE_PREFIX_CHARS + 1,
            max_value=SUPPLY_GLASSBOX_MAX_WIN32_PATH_CHARS,
        )
        if win32_len != expected_win32:
            raise SupplyGlassboxUxContractError(
                SupplyGlassboxUxErrorCode.CONTRACT_FIELD_VALIDATION_FAILED,
                f"win32_full_path_len={win32_len} != 64 + len(rel)={expected_win32}",
            )
        _require_non_bool_int(self.loc_count, "loc_count", min_value=1, max_value=10000)
        _require_non_bool_int(
            self.max_loc_budget,
            "max_loc_budget",
            min_value=1,
            max_value=SUPPLY_GLASSBOX_LEAF_MAX_LOC,
        )
        _require_non_bool_int(
            self.direct_or_transitive_api_import_count,
            "direct_or_transitive_api_import_count",
            min_value=0,
            max_value=1000,
        )
        _require_strict_bool(self.imports_bps_canvas_directly, "imports_bps_canvas_directly")
        _require_non_bool_int(
            self.unsafe_dom_sink_count, "unsafe_dom_sink_count", min_value=0, max_value=1000
        )
        _require_non_bool_int(
            self.camel_case_svg_attr_count,
            "camel_case_svg_attr_count",
            min_value=0,
            max_value=1000,
        )


@dataclass(frozen=True, slots=True)
class SupplyGlassboxCousinPhraseTabSpec:
    """UPG-01 Cousin-Shared Phrases tab contract for DialectAndGapInboxPanel.tsx extension."""

    fanout_weights_bps: tuple[int, int, int, int]
    concept_category_weight_bps: int
    blocked_stopword_tags: tuple[str, ...]
    steward_alias_p53_guard_enabled: bool
    panel_loc_after_extension: int

    def __post_init__(self) -> None:
        if (
            not isinstance(self.fanout_weights_bps, tuple)
            or len(self.fanout_weights_bps) != 4
        ):
            raise SupplyGlassboxUxContractError(
                SupplyGlassboxUxErrorCode.RETRIEVAL_WEIGHT_SCHEDULE_DRIFT,
                "fanout_weights_bps must be a 4-tuple of non-bool integers",
            )
        for idx, weight in enumerate(self.fanout_weights_bps):
            _require_non_bool_int(
                weight, f"fanout_weights_bps[{idx}]", min_value=1, max_value=10000
            )
        _require_non_bool_int(
            self.concept_category_weight_bps,
            "concept_category_weight_bps",
            min_value=1,
            max_value=10000,
        )
        _require_sorted_unique_str_tuple(
            self.blocked_stopword_tags, "blocked_stopword_tags", max_items=128
        )
        _require_strict_bool(
            self.steward_alias_p53_guard_enabled, "steward_alias_p53_guard_enabled"
        )
        _require_non_bool_int(
            self.panel_loc_after_extension,
            "panel_loc_after_extension",
            min_value=1,
            max_value=2000,
        )


@dataclass(frozen=True, slots=True)
class SupplyGlassboxUxAuditReportDto:
    """Consolidated SLM-93 and 5-leaf + Dialect purity audit receipt (Schema 3)."""

    evaluated_at_utc_iso: str
    leaf_panels_verified: tuple[str, ...]
    generated_supply_api_types_path: str
    retired_coordinate_dto_count: int
    band_b_ui_domain_count: int
    remaining_tenant1_brand_hits: int
    remaining_stratum_beta_default_hits: int
    remaining_bw03_violations: int
    p53_rs485_safe_guard_verified: bool
    ro_demand_exports_preserved: bool
    verdict: SupplyGlassboxGateVerdict

    def __post_init__(self) -> None:
        _require_utc_iso8601(self.evaluated_at_utc_iso, "evaluated_at_utc_iso")
        leaves = _require_sorted_unique_str_tuple(
            self.leaf_panels_verified, "leaf_panels_verified", max_items=32, path_mode=True
        )
        gen_path = _require_posix_rel_path(
            self.generated_supply_api_types_path, "generated_supply_api_types_path"
        )
        retired_dtos = _require_non_bool_int(
            self.retired_coordinate_dto_count,
            "retired_coordinate_dto_count",
            min_value=0,
            max_value=64,
        )
        band_b_cnt = _require_non_bool_int(
            self.band_b_ui_domain_count, "band_b_ui_domain_count", min_value=1, max_value=64
        )
        brand_hits = _require_non_bool_int(
            self.remaining_tenant1_brand_hits,
            "remaining_tenant1_brand_hits",
            min_value=0,
            max_value=1000,
        )
        beta_hits = _require_non_bool_int(
            self.remaining_stratum_beta_default_hits,
            "remaining_stratum_beta_default_hits",
            min_value=0,
            max_value=1000,
        )
        bw03_hits = _require_non_bool_int(
            self.remaining_bw03_violations,
            "remaining_bw03_violations",
            min_value=0,
            max_value=1000,
        )
        p53_ok = _require_strict_bool(
            self.p53_rs485_safe_guard_verified, "p53_rs485_safe_guard_verified"
        )
        ro_ok = _require_strict_bool(
            self.ro_demand_exports_preserved, "ro_demand_exports_preserved"
        )
        if not isinstance(self.verdict, SupplyGlassboxGateVerdict):
            raise SupplyGlassboxUxContractError(
                SupplyGlassboxUxErrorCode.CONTRACT_FIELD_VALIDATION_FAILED,
                "verdict must be a SupplyGlassboxGateVerdict instance",
            )
        expected_pass = (
            leaves == SUPPLY_GLASSBOX_CANONICAL_AUDITED_PANEL_PATHS
            and gen_path == SUPPLY_GLASSBOX_GENERATED_API_TYPES_PATH
            and retired_dtos == SUPPLY_GLASSBOX_RETIRED_COORDINATE_DTO_COUNT
            and band_b_cnt == SUPPLY_GLASSBOX_BAND_B_CANONICAL_DOMAIN_COUNT
            and brand_hits == 0
            and beta_hits == 0
            and bw03_hits == 0
            and p53_ok
            and ro_ok
        )
        expected_verdict = (
            SupplyGlassboxGateVerdict.PASS if expected_pass else SupplyGlassboxGateVerdict.FAIL
        )
        if self.verdict is not expected_verdict:
            raise SupplyGlassboxTenantBleedError(
                SupplyGlassboxUxErrorCode.TENANT1_BRAND_OR_STRATUM_BETA_BLEED,
                f"Bidirectional SLM-93 audit verdict mismatch: expected {expected_verdict.value}",
            )


# ---------------------------------------------------------------------------
# 6. Pure Deterministic Ring-0 Evaluators (7 Public Pure Functions)
# ---------------------------------------------------------------------------


def find_supply_wall1_currency_violation(input_text: str) -> str | None:
    """Hardened SPA Wall-1 superset scanner (Q-SS-53:140/Q-SS-55:175 + demandGlassbox.ts:208, ARB-S5-07)."""
    if not isinstance(input_text, str):
        raise SupplyCopilotUiBoundaryViolationError(
            SupplyGlassboxUxErrorCode.CONTRACT_FIELD_VALIDATION_FAILED,
            "input_text must be a str",
        )
    match = _WALL1_CURRENCY_LITERAL_RE.search(input_text)
    return match.group(0) if match is not None else None


def validate_supply_dag_causal_proof_view(
    *,
    family_code: str,
    rendered_at_utc_iso: str,
    nodes: tuple[SupplyDagNodeSpec, ...],
    edges: tuple[SupplyDagEdgeSpec, ...],
    svg_attributes_used: tuple[str, ...],
    raw_receipt_json_toggle_enabled: bool,
    bbox_spotlight_callback_wired: bool,
) -> SupplyDagCausalProofViewDto:
    """Validate 3-column SupplyCausalProofDagPanel SVG purity and N20 causal proof wiring."""
    if (
        not isinstance(nodes, tuple)
        or not nodes
        or len(nodes) > SUPPLY_GLASSBOX_DAG_MAX_NODES
    ):
        raise SupplyDagSvgPurityViolationError(
            SupplyGlassboxUxErrorCode.DAG_TOPOLOGY_OR_COLUMN_INVALID,
            f"nodes must be a tuple[SupplyDagNodeSpec, ...] with 1..{SUPPLY_GLASSBOX_DAG_MAX_NODES} items",
        )
    for node in nodes:
        if not isinstance(node, SupplyDagNodeSpec):
            raise SupplyDagSvgPurityViolationError(
                SupplyGlassboxUxErrorCode.DAG_TOPOLOGY_OR_COLUMN_INVALID,
                "Every node must be a SupplyDagNodeSpec instance",
            )
    if not isinstance(edges, tuple) or len(edges) > SUPPLY_GLASSBOX_DAG_MAX_EDGES:
        raise SupplyDagSvgPurityViolationError(
            SupplyGlassboxUxErrorCode.DAG_TOPOLOGY_OR_COLUMN_INVALID,
            f"edges must be a strict tuple[SupplyDagEdgeSpec, ...] with <= {SUPPLY_GLASSBOX_DAG_MAX_EDGES} items",
        )
    for edge in edges:
        if not isinstance(edge, SupplyDagEdgeSpec):
            raise SupplyDagSvgPurityViolationError(
                SupplyGlassboxUxErrorCode.DAG_TOPOLOGY_OR_COLUMN_INVALID,
                "Every edge must be a SupplyDagEdgeSpec instance",
            )
    if not isinstance(svg_attributes_used, tuple):
        raise SupplyDagSvgPurityViolationError(
            SupplyGlassboxUxErrorCode.CONTRACT_FIELD_VALIDATION_FAILED,
            "svg_attributes_used must be a strict tuple[str, ...]",
        )
    clean_attrs: list[str] = []
    for attr in svg_attributes_used:
        clean_attrs.append(_require_clean_str(attr, "svg_attributes_used", min_len=1, max_len=128))
    normalized_attrs = tuple(sorted(set(clean_attrs)))
    raw_toggle = _require_strict_bool(
        raw_receipt_json_toggle_enabled, "raw_receipt_json_toggle_enabled"
    )
    bbox_cb = _require_strict_bool(
        bbox_spotlight_callback_wired, "bbox_spotlight_callback_wired"
    )
    camel_hits = [a for a in normalized_attrs if a in SUPPLY_GLASSBOX_FORBIDDEN_CAMEL_SVG_ATTRS]
    unknown_attrs = [a for a in normalized_attrs if a not in SUPPLY_GLASSBOX_ALLOWED_KEBAB_SVG_ATTRS]
    has_all_three_cols = {n.column_kind for n in nodes} == set(SupplyDagColumnKind)
    passed = (
        has_all_three_cols
        and len(edges) >= 2
        and len(normalized_attrs) >= 1
        and not camel_hits
        and not unknown_attrs
        and raw_toggle
        and bbox_cb
    )
    return SupplyDagCausalProofViewDto(
        family_code=family_code,
        route_path=SUPPLY_GLASSBOX_DAG_ROUTE_PATH,
        rendered_at_utc_iso=rendered_at_utc_iso,
        nodes=nodes,
        edges=edges,
        svg_attributes_used=normalized_attrs,
        raw_receipt_json_toggle_enabled=raw_toggle,
        bbox_spotlight_callback_wired=bbox_cb,
        verdict=SupplyGlassboxGateVerdict.PASS if passed else SupplyGlassboxGateVerdict.FAIL,
    )


def evaluate_supply_copilot_ui_action_policy(
    *,
    actor_role: SupplyCopilotUiActorRole,
    ui_mode: SupplyCopilotUiMode,
    grounding_status: str,
    evaluated_at_utc_iso: str,
    prompt_text: str,
    citation_chip_count: int,
    has_autonomous_apply_button: bool,
    stages_draft_overlay_for_human_review: bool,
    what_if_prefill_enabled: bool,
) -> SupplyCopilotUiActionPolicyDto:
    """Evaluate dual-role zero-auto-write UPG-04 Copilot UI policy with P-53 pre-guard."""
    if not isinstance(actor_role, SupplyCopilotUiActorRole):
        raise SupplyCopilotUiBoundaryViolationError(
            SupplyGlassboxUxErrorCode.COPILOT_ROLE_MODE_MISMATCH,
            "actor_role must be a SupplyCopilotUiActorRole instance",
        )
    if not isinstance(ui_mode, SupplyCopilotUiMode):
        raise SupplyCopilotUiBoundaryViolationError(
            SupplyGlassboxUxErrorCode.COPILOT_ROLE_MODE_MISMATCH,
            "ui_mode must be a SupplyCopilotUiMode instance",
        )
    clean_prompt = _require_clean_str(prompt_text, "prompt_text", min_len=1, max_len=2048)
    p53_hit = find_supply_wall1_currency_violation(clean_prompt)
    p53_ok = p53_hit is None
    cites = _require_non_bool_int(
        citation_chip_count, "citation_chip_count", min_value=0, max_value=256
    )
    auto_apply = _require_strict_bool(has_autonomous_apply_button, "has_autonomous_apply_button")
    stage_draft = _require_strict_bool(
        stages_draft_overlay_for_human_review, "stages_draft_overlay_for_human_review"
    )
    what_if = _require_strict_bool(what_if_prefill_enabled, "what_if_prefill_enabled")
    role_mode_ok = ui_mode in _ROLE_ALLOWED_MODES[actor_role]
    grounding_ok = (
        (grounding_status == "GROUNDED_CITED" and cites >= 1)
        or (grounding_status == "UNVERIFIED_ABSTAIN" and not stage_draft and not what_if)
    )
    mode_action_ok = (
        (
            not stage_draft
            or (
                actor_role is SupplyCopilotUiActorRole.CATALOG_STEWARD
                and ui_mode is SupplyCopilotUiMode.DRAFT_CONSTRAINED_OVERLAY
            )
        )
        and (
            not what_if
            or (
                actor_role is SupplyCopilotUiActorRole.SAFETY_APPROVER
                and ui_mode is SupplyCopilotUiMode.SAFETY_WHAT_IF_PREFILL
            )
        )
    )
    passed = role_mode_ok and grounding_ok and mode_action_ok and (not auto_apply) and p53_ok
    return SupplyCopilotUiActionPolicyDto(
        actor_role=actor_role,
        mapped_backend_role=_ROLE_TO_BACKEND_ROLE[actor_role],
        ui_mode=ui_mode,
        mapped_advisory_mode=_UI_MODE_TO_ADVISORY_MODE[ui_mode],
        grounding_status=grounding_status,
        evaluated_at_utc_iso=evaluated_at_utc_iso,
        citation_chip_count=cites,
        has_autonomous_apply_button=auto_apply,
        stages_draft_overlay_for_human_review=stage_draft,
        what_if_prefill_enabled=what_if,
        p53_prompt_guard_passed=p53_ok,
        verdict=SupplyGlassboxGateVerdict.PASS if passed else SupplyGlassboxGateVerdict.FAIL,
    )


def validate_supply_retriage_ui_diff_view(
    *,
    reanalysis_run_id: str,
    cohort_scope: SupplyRetriageUiCohortScope,
    zero_ocr_cost_badge_shown: bool,
    async_http_status_code: int,
    added_slice_count: int,
    removed_slice_count: int,
    modified_slice_count: int,
    expected_family_epoch_count: int,
    amber_clamp_reasons: tuple[str, ...],
    dual_pane_overlap_callback_wired: bool,
    imports_bps_canvas_directly: bool,
    rationale_note: str,
) -> SupplyRetriageUiDiffViewDto:
    """Validate CatalogReTriageControlsPanel non-destructive diff, P-53 note, and bw03 purity."""
    clean_note = _require_clean_str(rationale_note, "rationale_note", min_len=1, max_len=2048)
    if find_supply_wall1_currency_violation(clean_note) is not None:
        raise SupplyCopilotUiBoundaryViolationError(
            SupplyGlassboxUxErrorCode.WALL1_CURRENCY_LITERAL_DETECTED,
            "Wall-1 commercial or currency literal blocked in re-triage rationale note",
        )
    if not isinstance(amber_clamp_reasons, tuple):
        raise SupplyGlassboxUxContractError(
            SupplyGlassboxUxErrorCode.CONTRACT_FIELD_VALIDATION_FAILED,
            "amber_clamp_reasons must be a strict tuple[str, ...]",
        )
    clean_reasons: list[str] = []
    for reason in amber_clamp_reasons:
        clean_reasons.append(_require_clean_str(reason, "amber_clamp_reasons", min_len=1, max_len=128))
    return SupplyRetriageUiDiffViewDto(
        reanalysis_run_id=reanalysis_run_id,
        cohort_scope=cohort_scope,
        zero_ocr_cost_badge_shown=zero_ocr_cost_badge_shown,
        async_http_status_code=async_http_status_code,
        added_slice_count=added_slice_count,
        removed_slice_count=removed_slice_count,
        modified_slice_count=modified_slice_count,
        expected_family_epoch_count=expected_family_epoch_count,
        amber_clamp_reasons=tuple(sorted(set(clean_reasons))),
        dual_pane_overlap_callback_wired=dual_pane_overlap_callback_wired,
        imports_bps_canvas_directly=imports_bps_canvas_directly,
    )


def evaluate_supply_join_ui_revoke_gate(
    *,
    join_id: str,
    link_mode: str,
    is_z1_or_must_attach: bool,
    dry_run_latency_budget_ms: int,
    proposer_authorization_header_present: bool,
    step_up_auth_age_seconds: int,
    revocation_rationale_text: str,
    dual_join_proof_callback_wired: bool,
    imports_bps_canvas_directly: bool,
) -> SupplyJoinUiRevokeGateDto:
    """Evaluate CrossSliceJoinLifecyclePanel Z1 dual-key, <=900s step-up, and P-53 gate."""
    clean_rationale = _require_clean_str(
        revocation_rationale_text, "revocation_rationale_text", min_len=1, max_len=2048
    )
    p53_ok = find_supply_wall1_currency_violation(clean_rationale) is None
    z1_req = _require_strict_bool(is_z1_or_must_attach, "is_z1_or_must_attach")
    has_proposer = _require_strict_bool(
        proposer_authorization_header_present, "proposer_authorization_header_present"
    )
    stepup_age = _require_non_bool_int(
        step_up_auth_age_seconds, "step_up_auth_age_seconds", min_value=0, max_value=86400
    )
    dry_ms = _require_non_bool_int(
        dry_run_latency_budget_ms, "dry_run_latency_budget_ms", min_value=1, max_value=5000
    )
    dual_cb = _require_strict_bool(
        dual_join_proof_callback_wired, "dual_join_proof_callback_wired"
    )
    imports_canvas = _require_strict_bool(
        imports_bps_canvas_directly, "imports_bps_canvas_directly"
    )
    z1_ok = (not z1_req) or (
        has_proposer and stepup_age <= SUPPLY_GLASSBOX_Z1_STEPUP_MAX_AGE_SECONDS
    )
    passed = (
        z1_ok
        and dry_ms <= SUPPLY_GLASSBOX_JOIN_DRY_RUN_MAX_MS
        and p53_ok
        and dual_cb
        and (not imports_canvas)
    )
    return SupplyJoinUiRevokeGateDto(
        join_id=join_id,
        link_mode=link_mode,
        is_z1_or_must_attach=z1_req,
        dry_run_latency_budget_ms=dry_ms,
        proposer_authorization_header_present=has_proposer,
        step_up_auth_age_seconds=stepup_age,
        rationale_p53_guard_passed=p53_ok,
        dual_join_proof_callback_wired=dual_cb,
        imports_bps_canvas_directly=imports_canvas,
        verdict=SupplyGlassboxGateVerdict.PASS if passed else SupplyGlassboxGateVerdict.FAIL,
    )


def validate_supply_adaptive_widget_and_cousin_tab(
    *,
    widget_specs: tuple[SupplyDiagnosticUiPanelRenderSpec, ...],
    cousin_tab: SupplyGlassboxCousinPhraseTabSpec,
) -> SupplyGlassboxGateVerdict:
    """Verify Q-SS-42 closed 6-widget renderer purity and UPG-01 Cousin-Shared Phrases tab."""
    if not isinstance(widget_specs, tuple) or not widget_specs:
        raise SupplyGlassboxUxContractError(
            SupplyGlassboxUxErrorCode.CONTRACT_FIELD_VALIDATION_FAILED,
            "widget_specs must be a non-empty tuple[SupplyDiagnosticUiPanelRenderSpec, ...]",
        )
    if not isinstance(cousin_tab, SupplyGlassboxCousinPhraseTabSpec):
        raise SupplyGlassboxUxContractError(
            SupplyGlassboxUxErrorCode.CONTRACT_FIELD_VALIDATION_FAILED,
            "cousin_tab must be a SupplyGlassboxCousinPhraseTabSpec instance",
        )
    seen_kinds: set[SupplyDiagnosticUiWidgetKind] = set()
    seen_panel_ids: set[str] = set()
    for spec in widget_specs:
        if not isinstance(spec, SupplyDiagnosticUiPanelRenderSpec):
            raise SupplyGlassboxUxContractError(
                SupplyGlassboxUxErrorCode.CONTRACT_FIELD_VALIDATION_FAILED,
                "Every element of widget_specs must be a SupplyDiagnosticUiPanelRenderSpec",
            )
        if spec.panel_id in seen_panel_ids:
            raise SupplyGlassboxUxContractError(
                SupplyGlassboxUxErrorCode.CONTRACT_FIELD_VALIDATION_FAILED,
                f"Duplicate widget panel_id: {spec.panel_id}",
            )
        seen_panel_ids.add(spec.panel_id)
        if spec.has_vertical_noun_hardcode or spec.has_raw_html_or_eval:
            return SupplyGlassboxGateVerdict.FAIL
        seen_kinds.add(spec.widget_kind)
    all_six_widgets = seen_kinds == set(SupplyDiagnosticUiWidgetKind)
    weights_ok = (
        cousin_tab.fanout_weights_bps == SUPPLY_GLASSBOX_COUSIN_FANOUT_WEIGHTS_BPS
        and cousin_tab.concept_category_weight_bps
        == SUPPLY_GLASSBOX_CONCEPT_CATEGORY_WEIGHT_BPS
    )
    stopwords_ok = set(SUPPLY_GLASSBOX_REQUIRED_C13_STOPWORD_TAGS).issubset(
        set(cousin_tab.blocked_stopword_tags)
    )
    loc_ok = cousin_tab.panel_loc_after_extension <= SUPPLY_GLASSBOX_LEAF_MAX_LOC
    if (
        all_six_widgets
        and weights_ok
        and stopwords_ok
        and cousin_tab.steward_alias_p53_guard_enabled
        and loc_ok
    ):
        return SupplyGlassboxGateVerdict.PASS
    return SupplyGlassboxGateVerdict.FAIL


def audit_supply_glassbox_ux_surface_closure(
    *,
    evaluated_at_utc_iso: str,
    leaf_records: tuple[SupplyGlassboxLeafPurityRecord, ...],
    generated_supply_api_types_path: str,
    retired_coordinate_dto_count: int,
    band_b_ui_domain_count: int,
    remaining_tenant1_brand_hits: int,
    remaining_stratum_beta_default_hits: int,
    p53_probe_admit_text: str,
    p53_probe_reject_texts: tuple[str, ...],
    ro_demand_exports_preserved: bool,
) -> SupplyGlassboxUxAuditReportDto:
    """Audit all 6 Supply Glassbox leaf panels, P-53 RS485 safety, and SLM-93 closure."""
    if not isinstance(leaf_records, tuple) or not leaf_records:
        raise SupplyGlassboxUxContractError(
            SupplyGlassboxUxErrorCode.CONTRACT_FIELD_VALIDATION_FAILED,
            "leaf_records must be a non-empty tuple[SupplyGlassboxLeafPurityRecord, ...]",
        )
    if not isinstance(p53_probe_reject_texts, tuple) or not p53_probe_reject_texts:
        raise SupplyGlassboxUxContractError(
            SupplyGlassboxUxErrorCode.CONTRACT_FIELD_VALIDATION_FAILED,
            "p53_probe_reject_texts must be a non-empty tuple[str, ...]",
        )
    retired_dtos = _require_non_bool_int(
        retired_coordinate_dto_count, "retired_coordinate_dto_count", min_value=0, max_value=64
    )
    band_b_cnt = _require_non_bool_int(
        band_b_ui_domain_count, "band_b_ui_domain_count", min_value=1, max_value=64
    )
    brand_hits = _require_non_bool_int(
        remaining_tenant1_brand_hits, "remaining_tenant1_brand_hits", min_value=0, max_value=1000
    )
    beta_hits = _require_non_bool_int(
        remaining_stratum_beta_default_hits,
        "remaining_stratum_beta_default_hits",
        min_value=0,
        max_value=1000,
    )
    ro_ok = _require_strict_bool(ro_demand_exports_preserved, "ro_demand_exports_preserved")
    clean_admit = _require_clean_str(
        p53_probe_admit_text, "p53_probe_admit_text", min_len=1, max_len=2048
    )
    if _RS_TELEMETRY_PROBE_RE.search(clean_admit) is None:
        raise SupplyGlassboxUxContractError(
            SupplyGlassboxUxErrorCode.CONTRACT_FIELD_VALIDATION_FAILED,
            "p53_probe_admit_text must exercise an RS 485/232/422 serial telemetry token",
        )
    clean_rejects: list[str] = []
    for txt in p53_probe_reject_texts:
        clean_rejects.append(
            _require_clean_str(txt, "p53_probe_reject_texts", min_len=1, max_len=2048)
        )

    bw03_violations = 0
    verified_paths: list[str] = []
    seen_paths: set[str] = set()
    for rec in leaf_records:
        if not isinstance(rec, SupplyGlassboxLeafPurityRecord):
            raise SupplyGlassboxUxContractError(
                SupplyGlassboxUxErrorCode.CONTRACT_FIELD_VALIDATION_FAILED,
                "Every leaf_records item must be a SupplyGlassboxLeafPurityRecord",
            )
        if rec.rel_posix_path in seen_paths:
            raise SupplyGlassboxUxContractError(
                SupplyGlassboxUxErrorCode.CONTRACT_FIELD_VALIDATION_FAILED,
                f"Duplicate leaf_records rel_posix_path: {rec.rel_posix_path}",
            )
        seen_paths.add(rec.rel_posix_path)
        verified_paths.append(rec.rel_posix_path)
        if (
            rec.loc_count > rec.max_loc_budget
            or rec.direct_or_transitive_api_import_count > 0
            or rec.imports_bps_canvas_directly
            or rec.unsafe_dom_sink_count > 0
            or rec.camel_case_svg_attr_count > 0
        ):
            bw03_violations += 1

    p53_admit_clean = find_supply_wall1_currency_violation(clean_admit) is None
    p53_rejects_all = all(
        find_supply_wall1_currency_violation(txt) is not None for txt in clean_rejects
    )
    p53_ok = p53_admit_clean and p53_rejects_all
    sorted_paths = tuple(sorted(verified_paths))
    passed = (
        sorted_paths == SUPPLY_GLASSBOX_CANONICAL_AUDITED_PANEL_PATHS
        and generated_supply_api_types_path == SUPPLY_GLASSBOX_GENERATED_API_TYPES_PATH
        and retired_dtos == SUPPLY_GLASSBOX_RETIRED_COORDINATE_DTO_COUNT
        and band_b_cnt == SUPPLY_GLASSBOX_BAND_B_CANONICAL_DOMAIN_COUNT
        and brand_hits == 0
        and beta_hits == 0
        and bw03_violations == 0
        and p53_ok
        and ro_ok
    )
    return SupplyGlassboxUxAuditReportDto(
        evaluated_at_utc_iso=evaluated_at_utc_iso,
        leaf_panels_verified=sorted_paths,
        generated_supply_api_types_path=generated_supply_api_types_path,
        retired_coordinate_dto_count=retired_dtos,
        band_b_ui_domain_count=band_b_cnt,
        remaining_tenant1_brand_hits=brand_hits,
        remaining_stratum_beta_default_hits=beta_hits,
        remaining_bw03_violations=bw03_violations,
        p53_rs485_safe_guard_verified=p53_ok,
        ro_demand_exports_preserved=ro_ok,
        verdict=SupplyGlassboxGateVerdict.PASS if passed else SupplyGlassboxGateVerdict.FAIL,
    )


__all__: tuple[str, ...] = (
    "PG_BIGINT_MAX",
    "PG_BIGINT_MIN",
    "SUPPLY_GLASSBOX_ADVISORY_ROUTE_PATH",
    "SUPPLY_GLASSBOX_ALLOWED_KEBAB_SVG_ATTRS",
    "SUPPLY_GLASSBOX_BAND_B_CANONICAL_DOMAIN_COUNT",
    "SUPPLY_GLASSBOX_CANONICAL_AUDITED_PANEL_PATHS",
    "SUPPLY_GLASSBOX_CANONICAL_NEW_LEAF_PATHS",
    "SUPPLY_GLASSBOX_CONCEPT_CATEGORY_WEIGHT_BPS",
    "SUPPLY_GLASSBOX_COUSIN_FANOUT_WEIGHTS_BPS",
    "SUPPLY_GLASSBOX_DAG_MAX_EDGES",
    "SUPPLY_GLASSBOX_DAG_MAX_NODES",
    "SUPPLY_GLASSBOX_DAG_ROUTE_PATH",
    "SUPPLY_GLASSBOX_FORBIDDEN_CAMEL_SVG_ATTRS",
    "SUPPLY_GLASSBOX_FORBIDDEN_DOM_SINKS",
    "SUPPLY_GLASSBOX_GENERATED_API_TYPES_PATH",
    "SUPPLY_GLASSBOX_GROUNDING_STATUSES",
    "SUPPLY_GLASSBOX_JOIN_DRY_RUN_MAX_MS",
    "SUPPLY_GLASSBOX_JOIN_LINK_MODES",
    "SUPPLY_GLASSBOX_LEAF_MAX_LOC",
    "SUPPLY_GLASSBOX_MAX_REL_PATH_CHARS",
    "SUPPLY_GLASSBOX_MAX_WIN32_PATH_CHARS",
    "SUPPLY_GLASSBOX_MERKLE_LEAF_CODES",
    "SUPPLY_GLASSBOX_PURE_GUARDS_PATH",
    "SUPPLY_GLASSBOX_REQUIRED_C13_STOPWORD_TAGS",
    "SUPPLY_GLASSBOX_RETIRED_COORDINATE_DTOS",
    "SUPPLY_GLASSBOX_RETIRED_COORDINATE_DTO_COUNT",
    "SUPPLY_GLASSBOX_RO_DEMAND_API_TYPE_COUNT",
    "SUPPLY_GLASSBOX_RO_DEMAND_CLIENT_EXPORT_COUNT",
    "SUPPLY_GLASSBOX_RO_DEMAND_CORE_UI_EXPORT_COUNT",
    "SUPPLY_GLASSBOX_RO_DEMAND_EXPORT_COUNT",
    "SUPPLY_GLASSBOX_SHARED_LRU_POOL_MAX_BITMAPS",
    "SUPPLY_GLASSBOX_TENANT1_BRAND_BASELINE_SITES",
    "SUPPLY_GLASSBOX_VISIBILITY_TIERS",
    "SUPPLY_GLASSBOX_WHAT_IF_SIMULATION_MODES",
    "SUPPLY_GLASSBOX_WORKSPACE_PREFIX_CHARS",
    "SUPPLY_GLASSBOX_Z1_STEPUP_MAX_AGE_SECONDS",
    "SupplyCopilotUiActionPolicyDto",
    "SupplyCopilotUiActorRole",
    "SupplyCopilotUiBoundaryViolationError",
    "SupplyCopilotUiMode",
    "SupplyDagCausalProofViewDto",
    "SupplyDagColumnKind",
    "SupplyDagEdgeSpec",
    "SupplyDagNodeSpec",
    "SupplyDagSvgPurityViolationError",
    "SupplyDiagnosticUiPanelRenderSpec",
    "SupplyDiagnosticUiWidgetKind",
    "SupplyGlassboxCousinPhraseTabSpec",
    "SupplyGlassboxGateVerdict",
    "SupplyGlassboxLeafPurityRecord",
    "SupplyGlassboxTenantBleedError",
    "SupplyGlassboxUxAuditReportDto",
    "SupplyGlassboxUxContractError",
    "SupplyGlassboxUxErrorCode",
    "SupplyJoinUiRevokeGateDto",
    "SupplyRetriageUiCohortScope",
    "SupplyRetriageUiDiffViewDto",
    "audit_supply_glassbox_ux_surface_closure",
    "evaluate_supply_copilot_ui_action_policy",
    "evaluate_supply_join_ui_revoke_gate",
    "find_supply_wall1_currency_violation",
    "validate_supply_adaptive_widget_and_cousin_tab",
    "validate_supply_dag_causal_proof_view",
    "validate_supply_retriage_ui_diff_view",
)

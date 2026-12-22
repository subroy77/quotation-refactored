"""Ring-0 Supply SPA Leaf-Purity, Shared 3-Bitmap VRAM, 409 OCC & Catch-Audit Contracts.

Single-owner SW-0 Layer-0 leaf module (Module #23, registered in SW-0's expanded
20 -> 25 `src/core/shared_kernel/__init__.py` barrel) freezing pure deterministic
contracts and evaluators for:
1. Exact 59-file / 39,740-LOC `web/src/**` disjoint census, read-only `test_ca05`
   (27 + 5 + 2) token preservation, 26-suite SPA fitness lockstep (13 + 3 + 10
   across 47 `.py` files [43 suites + 4 helpers] in `tests/fitness/`), 6 legacy
   filenames + `Screen5SupplyStudio/` directory lock, 46 frozen live RO Demand
   cross-plane exports across 9 shared files (24 core Demand-UI + 22 Demand API /
   poller / preflight), and `bw06` tripwire compliance (0 `*.test.ts*`, exact 5
   live admitted extensions `.docx/.html/.json/.pdf/.xlsx` with 0 `.dxf`/`.msg`
   in `supplyFolderPreflight.ts`);
2. Expanded transitive `bw03` Supply leaf-purity verification (banning `api/` value
   and `import type` imports, `BpsCanvasViewport` leaf imports, direct network
   transports, nested `panels/<subpath>/` escapes, non-canonical net-new paths,
   `> 400`-LOC new leaves, and `hb02` basename leaks) paired with container-shell
   `createSharedPageBitmapLruPool(3)` (`~105 MB` VRAM cap) dual-pane hosting;
3. Unified `409 OCC` single-attempt disjoint auto-rebase evaluation
   (`AUTO_REBASE_READY` on disjoint non-safety edits with `max_attempts == 1`;
   `MANUAL_DIFF_REQUIRED` on safety-critical / Lane-2 / overlapping / exhausted
   edits) plus typed `extractApiErrorCode` verification;
4. `gv08` statement-`catch {}` + Screen 4 `quietConsoleOnly` audit closure with
   explicit benign-fallback allowlist, unified `client.ts` `503`/`401` safety
   classification, and comment/JSX-safe handling of `ClusterD` literal `0 eval()`.

Pure Python 3.12 stdlib only: 0 upward imports, 0 Any, 0 float, 0 math,
0 getattr/hasattr/setattr, 0 bare assert, 0 mutable fields, 0 I/O, 0 proof drivers.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from enum import StrEnum
import re
from typing import Final

# ---------------------------------------------------------------------------
# 1. Canonical Bounds, Regexes & Closed Constants (0 float, 0 Any)
# ---------------------------------------------------------------------------

PG_BIGINT_MIN: Final[int] = -9_223_372_036_854_775_808
PG_BIGINT_MAX: Final[int] = 9_223_372_036_854_775_807
WIN32_MAX_PATH_CHARS: Final[int] = 240
CANONICAL_WORKSPACE_PREFIX_CHARS: Final[int] = 64

CANONICAL_SW0_BARREL_EXPANDED_MODULE_COUNT: Final[int] = 25
CANONICAL_WEB_SRC_TOTAL_FILES: Final[int] = 59
CANONICAL_WEB_SRC_TOTAL_LOC: Final[int] = 39_740
CANONICAL_WEB_SRC_SUPPLY_SHARED_FILES: Final[int] = 36
CANONICAL_WEB_SRC_DEMAND_RO_FILES: Final[int] = 23
CANONICAL_WEB_SRC_GT600_SUPPLY_SHARED: Final[int] = 19
CANONICAL_WEB_SRC_GT600_DEMAND_RO: Final[int] = 2
CANONICAL_WEB_SRC_SCREEN5_BPS_FILES: Final[int] = 17
CANONICAL_WEB_SRC_SCREEN5_BPS_LOC: Final[int] = 18_387
CANONICAL_WEB_SRC_S01_SHARED_FILES: Final[int] = 12
CANONICAL_WEB_SRC_S01_SHARED_LOC: Final[int] = 9_988
CANONICAL_WEB_SRC_PLATFORM_CSS_FILES: Final[int] = 7
CANONICAL_WEB_SRC_PLATFORM_CSS_LOC: Final[int] = 2_885
CANONICAL_WEB_SRC_DEMAND_RO_LOC: Final[int] = 8_480
CANONICAL_WEB_SRC_SUPPLY_OWNERSHIP_FILES: Final[int] = 22
CANONICAL_WEB_SRC_SUPPLY_OWNERSHIP_LOC: Final[int] = 19_769
CANONICAL_WEB_SRC_SHARED_OWNERSHIP_FILES: Final[int] = 14
CANONICAL_WEB_SRC_SHARED_OWNERSHIP_LOC: Final[int] = 11_491

CANONICAL_SPA_FITNESS_TOTAL_SUITES: Final[int] = 26
CANONICAL_SPA_FITNESS_LEGACY_FILENAME_SUITES: Final[int] = 13
CANONICAL_SPA_FITNESS_DIR_PANEL_SUITES: Final[int] = 3
CANONICAL_SPA_FITNESS_OTHER_SUITES: Final[int] = 10
CANONICAL_TEST_CA05_BPS_TOKENS: Final[int] = 27
CANONICAL_TEST_CA05_DRAWER_TOKENS: Final[int] = 5
CANONICAL_TEST_CA05_CLIENT_TOKENS: Final[int] = 2
CANONICAL_RO_DEMAND_EXPORT_COUNT: Final[int] = 46
CANONICAL_RO_DEMAND_CORE_UI_EXPORT_COUNT: Final[int] = 24
CANONICAL_RO_DEMAND_API_UTIL_EXPORT_COUNT: Final[int] = 22

CANONICAL_SHARED_LRU_MAX_BITMAPS: Final[int] = 3
CANONICAL_SHARED_LRU_VRAM_CAP_MB: Final[int] = 105
CANONICAL_NEW_LEAF_PANEL_COUNT: Final[int] = 9
CANONICAL_NEW_LEAF_MAX_LOC: Final[int] = 400
CANONICAL_OCC_MAX_AUTO_REBASE_ATTEMPTS: Final[int] = 1

CANONICAL_LOCKED_LEGACY_SPA_DIR: Final[str] = "web/src/screens/Screen5SupplyStudio"

_CONTROL_OR_UNICODE_SEP_RE: Final[re.Pattern[str]] = re.compile(
    r"[\x00-\x1f\x7f\u00a0\u2028\u2029]"
)
_REL_POSIX_PATH_RE: Final[re.Pattern[str]] = re.compile(
    r"\A[a-zA-Z0-9][a-zA-Z0-9_./-]{0,175}\Z",
    re.ASCII,
)
_TOKEN_ID_RE: Final[re.Pattern[str]] = re.compile(
    r"\A[a-zA-Z0-9][a-zA-Z0-9_.:/-]{0,127}\Z",
    re.ASCII,
)
_TSX_BASENAME_RE: Final[re.Pattern[str]] = re.compile(
    r"\A[A-Za-z][A-Za-z0-9_.-]{0,127}\.tsx\Z",
    re.ASCII,
)
_RO_EXPORT_REF_RE: Final[re.Pattern[str]] = re.compile(
    r"\Aweb/src/[a-zA-Z0-9_./-]+::[a-zA-Z_][a-zA-Z0-9_]*\Z",
    re.ASCII,
)
_PREFLIGHT_EXT_RE: Final[re.Pattern[str]] = re.compile(
    r"\A\.[a-z0-9]{2,8}\Z",
    re.ASCII,
)
_TRANSITIVE_CHAIN_RE: Final[re.Pattern[str]] = re.compile(
    r"\A[a-zA-Z0-9_.-]+(?:/[a-zA-Z0-9_.-]+)*(?:->(?:\.\.?/)*[a-zA-Z0-9_./-]+)+\Z",
    re.ASCII,
)
_TS_IMPORT_SPEC_RE: Final[re.Pattern[str]] = re.compile(
    r"\A(?:\.\.?/|@?[a-zA-Z0-9])[a-zA-Z0-9_./@-]{0,175}\Z",
    re.ASCII,
)
_CALLBACK_PROP_RE: Final[re.Pattern[str]] = re.compile(
    r"\Aon[A-Z][a-zA-Z0-9]{1,63}\Z",
    re.ASCII,
)
_WAL_LSN_RE: Final[re.Pattern[str]] = re.compile(
    r"\A[0-9A-F]{1,8}/[0-9A-F]{1,8}\Z",
    re.ASCII,
)
_RFC3339_UTC_RE: Final[re.Pattern[str]] = re.compile(
    r"\A\d{4}-(?:0[1-9]|1[0-2])-(?:0[1-9]|[12]\d|3[01])T(?:[01]\d|2[0-3]):[0-5]\d:[0-5]\d(?:\.\d{1,6})?(?:Z|\+00:00)\Z",
    re.ASCII,
)
_SITE_LOCATOR_RE: Final[re.Pattern[str]] = re.compile(
    r"\Aweb/src/[a-zA-Z0-9_./-]{1,155}:(?:500000|[1-4][0-9]{5}|[1-9][0-9]{0,4})\Z",
    re.ASCII,
)
_PANEL_LEAF_PATH_RE: Final[re.Pattern[str]] = re.compile(
    r"\Aweb/src/screens/[a-zA-Z0-9_./-]+/panels/[a-zA-Z0-9_./-]+\.tsx\Z",
    re.ASCII,
)
_FORBIDDEN_TRANSPORT_NAMES: Final[frozenset[str]] = frozenset(
    {
        "EventSource",
        "WebSocket",
        "XMLHttpRequest",
        "fetch",
        "navigator.sendBeacon",
    }
)

CANONICAL_LOCKED_SIX_LEGACY_SPA_FILENAMES: Final[tuple[str, ...]] = (
    "ClusterDClosureAndWarmRingPanel.tsx",
    "Screen5ADiscoveryTray.tsx",
    "Screen5ASourceDropDrawer.tsx",
    "Screen5ATriageStudio.tsx",
    "Screen5BCompilerShell.tsx",
    "Screen5BStationeryStudio.tsx",
)

CANONICAL_NINE_NEW_PURE_SUPPLY_PANELS: Final[tuple[str, ...]] = (
    "web/src/screens/Screen5SupplyStudio/panels/CatalogReTriageControlsPanel.tsx",
    "web/src/screens/Screen5SupplyStudio/panels/CompilerDiagnosticsInboxPanel.tsx",
    "web/src/screens/Screen5SupplyStudio/panels/CrossSliceJoinLifecyclePanel.tsx",
    "web/src/screens/Screen5SupplyStudio/panels/PreSealRecallBlastRadiusBanner.tsx",
    "web/src/screens/Screen5SupplyStudio/panels/SupplyAdvisoryCopilotDrawer.tsx",
    "web/src/screens/Screen5SupplyStudio/panels/SupplyCausalProofDagPanel.tsx",
    "web/src/screens/Screen5SupplyStudio/panels/SupplyOccRebaseBanner.tsx",
    "web/src/screens/Screen5SupplyStudio/panels/SupplyOperationsControlPanel.tsx",
    "web/src/screens/Screen5SupplyStudio/panels/SupplyPavaCalibrationCard.tsx",
)

_CANONICAL_NINE_NEW_PANEL_SET: Final[frozenset[str]] = frozenset(
    CANONICAL_NINE_NEW_PURE_SUPPLY_PANELS
)

CANONICAL_RO_DEMAND_FROZEN_EXPORTS_46: Final[tuple[str, ...]] = (
    "web/src/api/client.ts::ApiFetchMetaResult",
    "web/src/api/client.ts::ApiHttpError",
    "web/src/api/client.ts::CSRF_REQUESTED_WITH_VALUE",
    "web/src/api/client.ts::PNG_FETCH_TIMEOUT_MS",
    "web/src/api/client.ts::apiFetchJsonWithMeta",
    "web/src/api/client.ts::extractApiErrorCode",
    "web/src/api/client.ts::extractApiErrorMessage",
    "web/src/api/client.ts::fetchArtifactOpticalManifest",
    "web/src/api/client.ts::fetchManualQuoteDrafts",
    "web/src/api/client.ts::putBlobSasBlocksDirect",
    "web/src/auth/pkceOidcClient.ts::getInMemoryAccessToken",
    "web/src/auth/pkceOidcClient.ts::hasActiveWorkbenchAuth",
    "web/src/auth/pkceOidcClient.ts::setSessionCookieAuthenticated",
    "web/src/components/AdaptiveBatchPoller.tsx::LEADER_LEASE_TTL_MS",
    "web/src/components/AdaptiveBatchPoller.tsx::computePollerGearAndDelayMs",
    "web/src/components/AdaptiveBatchPoller.tsx::shouldForceFullSweepSinceZero",
    "web/src/components/BpsCanvasViewport.tsx::BpsCanvasViewport",
    "web/src/components/BpsCanvasViewport.tsx::DecodedPageDrawable",
    "web/src/components/BpsCanvasViewport.tsx::SharedPageBitmapLruPool",
    "web/src/components/BpsCanvasViewport.tsx::createSharedPageBitmapLruPool",
    "web/src/components/ConfigurationAndPhysicsWorkbench.tsx::ConfigurationAndPhysicsWorkbench",
    "web/src/state/coldWakeStore.ts::reportUiDiagnosticError",
    "web/src/types/api.ts::AdaptivePollerGearCode",
    "web/src/types/api.ts::ArtifactOpticalManifestDto",
    "web/src/types/api.ts::CachedPagePngResult",
    "web/src/types/api.ts::ManualQuoteDraftDto",
    "web/src/types/api.ts::NormalizedBBoxBpsDto",
    "web/src/types/api.ts::PageExtractionCacheSummaryDto",
    "web/src/types/api.ts::PdfSpatialAnchorDto",
    "web/src/types/api.ts::PersonaLensSelection",
    "web/src/types/api.ts::SinglePageOpticalAnchorsDto",
    "web/src/types/api.ts::SpotlightTargetDto",
    "web/src/types/api.ts::SubWordAmberHaloSpanDto",
    "web/src/types/api.ts::TableSpannedCellSidecarDto",
    "web/src/types/api.ts::TokenCalloutRefDto",
    "web/src/utils/supplyFolderPreflight.ts::DIRECT_SAS_HARD_MAX_BYTES",
    "web/src/utils/supplyFolderPreflight.ts::DirectoryReaderLike",
    "web/src/utils/supplyFolderPreflight.ts::FileSystemEntryLike",
    "web/src/utils/supplyFolderPreflight.ts::HarvestedDropResult",
    "web/src/utils/supplyFolderPreflight.ts::MULTIPART_FAST_LANE_MAX_BYTES",
    "web/src/utils/supplyFolderPreflight.ts::STREAM_HASH_CHUNK_BYTES",
    "web/src/utils/supplyFolderPreflight.ts::SUBTLE_FAST_MAX_BYTES",
    "web/src/utils/supplyFolderPreflight.ts::computeFileSha256HybridHex",
    "web/src/utils/supplyFolderPreflight.ts::drainAllDirectoryEntries",
    "web/src/workers/sha256.worker.ts::WorkerHashRequestMessage",
    "web/src/workers/sha256.worker.ts::WorkerHashResponseMessage",
)

CANONICAL_BW06_ADMITTED_PREFLIGHT_EXTENSIONS: Final[tuple[str, ...]] = (
    ".docx",
    ".html",
    ".json",
    ".pdf",
    ".xlsx",
)

CANONICAL_BW06_FORBIDDEN_PREFLIGHT_EXTENSIONS: Final[frozenset[str]] = frozenset(
    {".dxf", ".msg"}
)

# ---------------------------------------------------------------------------
# 2. Closed StrEnums & Allowlist Frozensets (SP-35 Exact-Enum Guarded)
# ---------------------------------------------------------------------------


class SupplySpaContractErrorCode(StrEnum):
    INVALID_IDENTIFIER = "INVALID_IDENTIFIER"
    INVALID_INTEGER_BOUND = "INVALID_INTEGER_BOUND"
    INVALID_TIMESTAMP_UTC = "INVALID_TIMESTAMP_UTC"
    CONTROL_CHAR_FORBIDDEN = "CONTROL_CHAR_FORBIDDEN"
    CENSUS_PARTITION_MISMATCH = "CENSUS_PARTITION_MISMATCH"
    FITNESS_LOCK_BREACH = "FITNESS_LOCK_BREACH"
    BW03_LEAF_IMPURITY = "BW03_LEAF_IMPURITY"
    SHARED_LRU_HOST_VIOLATION = "SHARED_LRU_HOST_VIOLATION"
    OCC_REBASE_POLICY_VIOLATION = "OCC_REBASE_POLICY_VIOLATION"
    CATCH_SWALLOW_VIOLATION = "CATCH_SWALLOW_VIOLATION"
    CLIENT_AUTH_SAFETY_BYPASS = "CLIENT_AUTH_SAFETY_BYPASS"


ALL_SUPPLY_SPA_ERROR_CODES: Final[frozenset[SupplySpaContractErrorCode]] = frozenset(
    SupplySpaContractErrorCode
)


class SupplySpaGateStatus(StrEnum):
    PASS = "PASS"
    FAIL = "FAIL"


ALL_SUPPLY_SPA_GATE_STATUSES: Final[frozenset[SupplySpaGateStatus]] = frozenset(
    SupplySpaGateStatus
)


class SupplyBw03ViolationKind(StrEnum):
    DIRECT_API_VALUE_IMPORT = "DIRECT_API_VALUE_IMPORT"
    DIRECT_API_TYPE_IMPORT = "DIRECT_API_TYPE_IMPORT"
    TRANSITIVE_API_IMPORT_VIA_BPS_CANVAS = "TRANSITIVE_API_IMPORT_VIA_BPS_CANVAS"
    DIRECT_NETWORK_TRANSPORT = "DIRECT_NETWORK_TRANSPORT"
    NESTED_PANELS_SUBPATH_FORBIDDEN = "NESTED_PANELS_SUBPATH_FORBIDDEN"
    NON_CANONICAL_NEW_LEAF_PATH = "NON_CANONICAL_NEW_LEAF_PATH"
    NEW_LEAF_LOC_OVER_CAP = "NEW_LEAF_LOC_OVER_CAP"
    HB02_BASENAME_LEAK = "HB02_BASENAME_LEAK"
    BW06_FORBIDDEN_TEST_FILE = "BW06_FORBIDDEN_TEST_FILE"
    BW06_FORBIDDEN_PREFLIGHT_EXT = "BW06_FORBIDDEN_PREFLIGHT_EXT"


ALL_SUPPLY_BW03_VIOLATION_KINDS: Final[frozenset[SupplyBw03ViolationKind]] = frozenset(
    SupplyBw03ViolationKind
)

_LEAF_SCOPED_BW03_VIOLATION_KINDS: Final[frozenset[SupplyBw03ViolationKind]] = frozenset(
    {
        SupplyBw03ViolationKind.DIRECT_API_VALUE_IMPORT,
        SupplyBw03ViolationKind.DIRECT_API_TYPE_IMPORT,
        SupplyBw03ViolationKind.TRANSITIVE_API_IMPORT_VIA_BPS_CANVAS,
        SupplyBw03ViolationKind.DIRECT_NETWORK_TRANSPORT,
        SupplyBw03ViolationKind.NESTED_PANELS_SUBPATH_FORBIDDEN,
        SupplyBw03ViolationKind.NON_CANONICAL_NEW_LEAF_PATH,
        SupplyBw03ViolationKind.NEW_LEAF_LOC_OVER_CAP,
        SupplyBw03ViolationKind.HB02_BASENAME_LEAK,
    }
)


class SupplySharedLruHostSurface(StrEnum):
    SCREEN5A_SOURCE_DROP_OVERLAP_COMPARE = "SCREEN5A_SOURCE_DROP_OVERLAP_COMPARE"
    SCREEN5B_COMPILER_JOIN_PROOF = "SCREEN5B_COMPILER_JOIN_PROOF"


ALL_SUPPLY_SHARED_LRU_HOST_SURFACES: Final[
    frozenset[SupplySharedLruHostSurface]
] = frozenset(SupplySharedLruHostSurface)


class SupplyOccRebasePhase(StrEnum):
    IDLE = "IDLE"
    AUTO_REBASE_READY = "AUTO_REBASE_READY"
    MANUAL_DIFF_REQUIRED = "MANUAL_DIFF_REQUIRED"


ALL_SUPPLY_OCC_REBASE_PHASES: Final[frozenset[SupplyOccRebasePhase]] = frozenset(
    SupplyOccRebasePhase
)


class SupplyOccRebaseScreenSurface(StrEnum):
    SCREEN5A_TRIAGE_STUDIO = "SCREEN5A_TRIAGE_STUDIO"
    SCREEN5A_DISCOVERY_TRAY = "SCREEN5A_DISCOVERY_TRAY"
    SCREEN5B_STATIONERY_STUDIO = "SCREEN5B_STATIONERY_STUDIO"
    SCREEN5B_COMPILER_SHELL = "SCREEN5B_COMPILER_SHELL"


ALL_SUPPLY_OCC_REBASE_SCREEN_SURFACES: Final[
    frozenset[SupplyOccRebaseScreenSurface]
] = frozenset(SupplyOccRebaseScreenSurface)


class SupplyCatchAuditCategory(StrEnum):
    SUPPLY_API_SWALLOW = "SUPPLY_API_SWALLOW"
    AUTH_COOKIE_SWALLOW = "AUTH_COOKIE_SWALLOW"
    SCREEN4_QUIET_CONSOLE_ONLY = "SCREEN4_QUIET_CONSOLE_ONLY"
    BENIGN_JSON_ERROR_BODY_FALLBACK = "BENIGN_JSON_ERROR_BODY_FALLBACK"
    BENIGN_BROWSER_API_CLEANUP = "BENIGN_BROWSER_API_CLEANUP"
    BENIGN_LOCALSTORAGE_GUARD = "BENIGN_LOCALSTORAGE_GUARD"


ALL_SUPPLY_CATCH_AUDIT_CATEGORIES: Final[
    frozenset[SupplyCatchAuditCategory]
] = frozenset(SupplyCatchAuditCategory)

CANONICAL_ALLOWLISTED_BENIGN_CATCH_CATEGORIES: Final[
    frozenset[SupplyCatchAuditCategory]
] = frozenset(
    {
        SupplyCatchAuditCategory.BENIGN_JSON_ERROR_BODY_FALLBACK,
        SupplyCatchAuditCategory.BENIGN_BROWSER_API_CLEANUP,
        SupplyCatchAuditCategory.BENIGN_LOCALSTORAGE_GUARD,
    }
)

# ---------------------------------------------------------------------------
# 3. Reachable Typed Domain Exceptions (SP-20)
# ---------------------------------------------------------------------------


class SupplySpaContractError(ValueError):
    """Base typed exception for Ring-0 Supply SPA purity & OCC contracts."""

    def __init__(self, code: SupplySpaContractErrorCode, detail: str) -> None:
        if (
            not isinstance(code, SupplySpaContractErrorCode)
            or code not in ALL_SUPPLY_SPA_ERROR_CODES
        ):
            raise ValueError(
                "SupplySpaContractError requires a valid SupplySpaContractErrorCode"
            )
        if (
            not isinstance(detail, str)
            or not detail.strip()
            or detail != detail.strip()
            or _CONTROL_OR_UNICODE_SEP_RE.search(detail)
        ):
            raise ValueError(
                "SupplySpaContractError detail must be a trimmed clean non-empty string"
            )
        self.code: SupplySpaContractErrorCode = code
        self.detail: str = detail
        super().__init__(f"{code.value}: {detail}")


class SupplyBw03PurityViolationError(SupplySpaContractError):
    """Raised when a Supply SPA leaf or fitness lock breaches bw03 / test_ca05 / bw06."""


class SupplyOccRebaseViolationError(SupplySpaContractError):
    """Raised when a Supply 409 OCC rebase transition breaches safety or attempt caps."""


class SupplyCatchAuditViolationError(SupplySpaContractError):
    """Raised when statement-catch audit or client.ts 503/401 invariants are invalid."""


# ---------------------------------------------------------------------------
# 4. Strict Pure-Stdlib Primitive Validators (SP-24..SP-55)
# ---------------------------------------------------------------------------


def _require_strict_bool(value: object, field_name: str) -> bool:
    if type(value) is not bool:
        raise SupplySpaContractError(
            SupplySpaContractErrorCode.INVALID_IDENTIFIER,
            f"{field_name} must be a strict bool",
        )
    return value


def _require_strict_int(
    value: object,
    field_name: str,
    *,
    min_value: int = 0,
    max_value: int = PG_BIGINT_MAX,
) -> int:
    if min_value < PG_BIGINT_MIN or max_value > PG_BIGINT_MAX or min_value > max_value:
        raise SupplySpaContractError(
            SupplySpaContractErrorCode.INVALID_INTEGER_BOUND,
            f"{field_name} configured with invalid PG BIGINT bounds [{min_value}, {max_value}]",
        )
    if isinstance(value, bool) or not isinstance(value, int):
        raise SupplySpaContractError(
            SupplySpaContractErrorCode.INVALID_INTEGER_BOUND,
            f"{field_name} must be a strict non-bool int",
        )
    if value < min_value or value > max_value:
        raise SupplySpaContractError(
            SupplySpaContractErrorCode.INVALID_INTEGER_BOUND,
            f"{field_name} out of bounds [{min_value}, {max_value}]: {value}",
        )
    return value


def _require_clean_str(
    value: object,
    field_name: str,
    *,
    pattern: re.Pattern[str] | None = None,
    allow_empty: bool = False,
    max_len: int = 200,
) -> str:
    if not isinstance(value, str):
        raise SupplySpaContractError(
            SupplySpaContractErrorCode.INVALID_IDENTIFIER,
            f"{field_name} must be a str",
        )
    if _CONTROL_OR_UNICODE_SEP_RE.search(value):
        raise SupplySpaContractError(
            SupplySpaContractErrorCode.CONTROL_CHAR_FORBIDDEN,
            f"{field_name} contains forbidden control or Unicode separator character",
        )
    if not allow_empty and not value:
        raise SupplySpaContractError(
            SupplySpaContractErrorCode.INVALID_IDENTIFIER,
            f"{field_name} must be non-empty",
        )
    if value != value.strip():
        raise SupplySpaContractError(
            SupplySpaContractErrorCode.INVALID_IDENTIFIER,
            f"{field_name} must not have leading or trailing whitespace",
        )
    if len(value) > max_len:
        raise SupplySpaContractError(
            SupplySpaContractErrorCode.INVALID_IDENTIFIER,
            f"{field_name} exceeds max length {max_len}",
        )
    if pattern is not None and value and not pattern.fullmatch(value):
        raise SupplySpaContractError(
            SupplySpaContractErrorCode.INVALID_IDENTIFIER,
            f"{field_name} failed canonical pattern validation: {value}",
        )
    return value


def _require_clean_rel_posix_path(value: object, field_name: str) -> str:
    path_str = _require_clean_str(
        value, field_name, pattern=_REL_POSIX_PATH_RE, max_len=175
    )
    segments = path_str.split("/")
    if (
        ".." in segments
        or "." in segments
        or "//" in path_str
        or "\\" in path_str
        or path_str.startswith("/")
        or path_str.endswith("/")
    ):
        raise SupplySpaContractError(
            SupplySpaContractErrorCode.INVALID_IDENTIFIER,
            f"{field_name} must be a normalized relative POSIX path without traversal: {path_str}",
        )
    if CANONICAL_WORKSPACE_PREFIX_CHARS + len(path_str) >= WIN32_MAX_PATH_CHARS:
        raise SupplySpaContractError(
            SupplySpaContractErrorCode.INVALID_IDENTIFIER,
            f"{field_name} exceeds Win32 240-char safety budget: {path_str}",
        )
    return path_str


def _require_rfc3339_utc(value: object, field_name: str) -> str:
    ts = _require_clean_str(value, field_name, pattern=_RFC3339_UTC_RE, max_len=40)
    try:
        parsed = datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except ValueError as exc:
        raise SupplySpaContractError(
            SupplySpaContractErrorCode.INVALID_TIMESTAMP_UTC,
            f"{field_name} is not a valid calendar RFC3339 UTC timestamp: {ts}",
        ) from exc
    if parsed.tzinfo is None or parsed.utcoffset() != timezone.utc.utcoffset(parsed):
        raise SupplySpaContractError(
            SupplySpaContractErrorCode.INVALID_TIMESTAMP_UTC,
            f"{field_name} must have strictly UTC timezone offset: {ts}",
        )
    return ts


def _require_clean_str_tuple(
    values: object,
    field_name: str,
    *,
    pattern: re.Pattern[str] | None = None,
    rel_path_mode: bool = False,
    require_sorted_unique: bool = False,
    max_len: int = 200,
) -> tuple[str, ...]:
    if not isinstance(values, tuple):
        raise SupplySpaContractError(
            SupplySpaContractErrorCode.INVALID_IDENTIFIER,
            f"{field_name} must be an immutable tuple[str, ...]",
        )
    validated: list[str] = []
    seen: set[str] = set()
    for idx, item in enumerate(values):
        elem = (
            _require_clean_rel_posix_path(item, f"{field_name}[{idx}]")
            if rel_path_mode
            else _require_clean_str(
                item, f"{field_name}[{idx}]", pattern=pattern, max_len=max_len
            )
        )
        if require_sorted_unique and elem in seen:
            raise SupplySpaContractError(
                SupplySpaContractErrorCode.INVALID_IDENTIFIER,
                f"{field_name} contains duplicate entry: {elem}",
            )
        seen.add(elem)
        validated.append(elem)
    if require_sorted_unique and validated != sorted(validated):
        raise SupplySpaContractError(
            SupplySpaContractErrorCode.INVALID_IDENTIFIER,
            f"{field_name} must be strictly sorted in ascending ASCII order",
        )
    return tuple(validated)


def _require_enum_member(
    value: object,
    enum_cls: type[StrEnum],
    allowed: frozenset[StrEnum],
    field_name: str,
) -> StrEnum:
    if not isinstance(value, enum_cls) or value not in allowed:
        raise SupplySpaContractError(
            SupplySpaContractErrorCode.INVALID_IDENTIFIER,
            f"{field_name} must be a canonical {enum_cls.__name__} member",
        )
    return value


def _require_site_locator_tuple(
    values: object, field_name: str
) -> tuple[str, ...]:
    items = _require_clean_str_tuple(
        values,
        field_name,
        pattern=_SITE_LOCATOR_RE,
        require_sorted_unique=True,
        max_len=175,
    )
    for idx, item in enumerate(items):
        rel_part, line_part = item.rsplit(":", 1)
        clean_rel = _require_clean_rel_posix_path(rel_part, f"{field_name}[{idx}].path")
        if not clean_rel.startswith("web/src/"):
            raise SupplyCatchAuditViolationError(
                SupplySpaContractErrorCode.INVALID_IDENTIFIER,
                f"{field_name}[{idx}] path must reside under web/src/: {clean_rel}",
            )
        _require_strict_int(
            int(line_part),
            f"{field_name}[{idx}].line",
            min_value=1,
            max_value=500_000,
        )
    return items


# ---------------------------------------------------------------------------
# 5. Frozen Ring-0 Value Records (9 Pure DTOs — 0 Mutable Fields, 0 assert)
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class SupplySpaCensusPartitionDto:
    screen5_and_bps_files: int
    screen5_and_bps_loc: int
    s01_shared_files: int
    s01_shared_loc: int
    platform_chrome_css_files: int
    platform_chrome_css_loc: int
    demand_only_ro_files: int
    demand_only_ro_loc: int
    supply_specific_ownership_files: int
    supply_specific_ownership_loc: int
    shared_platform_ownership_files: int
    shared_platform_ownership_loc: int
    gt600_supply_shared_files: int
    gt600_demand_only_files: int

    def __post_init__(self) -> None:
        s5_f = _require_strict_int(self.screen5_and_bps_files, "screen5_and_bps_files", max_value=10_000)
        s5_l = _require_strict_int(self.screen5_and_bps_loc, "screen5_and_bps_loc", max_value=10_000_000)
        sh_f = _require_strict_int(self.s01_shared_files, "s01_shared_files", max_value=10_000)
        sh_l = _require_strict_int(self.s01_shared_loc, "s01_shared_loc", max_value=10_000_000)
        pl_f = _require_strict_int(self.platform_chrome_css_files, "platform_chrome_css_files", max_value=10_000)
        pl_l = _require_strict_int(self.platform_chrome_css_loc, "platform_chrome_css_loc", max_value=10_000_000)
        dm_f = _require_strict_int(self.demand_only_ro_files, "demand_only_ro_files", max_value=10_000)
        dm_l = _require_strict_int(self.demand_only_ro_loc, "demand_only_ro_loc", max_value=10_000_000)
        sup_f = _require_strict_int(self.supply_specific_ownership_files, "supply_specific_ownership_files", max_value=10_000)
        sup_l = _require_strict_int(self.supply_specific_ownership_loc, "supply_specific_ownership_loc", max_value=10_000_000)
        sp_f = _require_strict_int(self.shared_platform_ownership_files, "shared_platform_ownership_files", max_value=10_000)
        sp_l = _require_strict_int(self.shared_platform_ownership_loc, "shared_platform_ownership_loc", max_value=10_000_000)
        gt_s = _require_strict_int(self.gt600_supply_shared_files, "gt600_supply_shared_files", max_value=10_000)
        gt_d = _require_strict_int(self.gt600_demand_only_files, "gt600_demand_only_files", max_value=10_000)

        for files_cnt, loc_cnt, label in (
            (s5_f, s5_l, "screen5_and_bps"),
            (sh_f, sh_l, "s01_shared"),
            (pl_f, pl_l, "platform_chrome_css"),
            (dm_f, dm_l, "demand_only_ro"),
            (sup_f, sup_l, "supply_specific_ownership"),
            (sp_f, sp_l, "shared_platform_ownership"),
        ):
            if (files_cnt == 0) != (loc_cnt == 0) or loc_cnt < files_cnt:
                raise SupplySpaContractError(
                    SupplySpaContractErrorCode.CENSUS_PARTITION_MISMATCH,
                    f"{label} partition requires (files == 0) == (loc == 0) and loc >= files",
                )

        non_demand_files = s5_f + sh_f + pl_f
        non_demand_loc = s5_l + sh_l + pl_l
        if sup_f + sp_f != non_demand_files or sup_l + sp_l != non_demand_loc:
            raise SupplySpaContractError(
                SupplySpaContractErrorCode.CENSUS_PARTITION_MISMATCH,
                "Ownership partition (Supply + Shared/Platform) must equal 4-way non-Demand partition",
            )
        if gt_s > non_demand_files or gt_d > dm_f:
            raise SupplySpaContractError(
                SupplySpaContractErrorCode.CENSUS_PARTITION_MISMATCH,
                "Oversized (>600 LOC) counts cannot exceed partition file totals",
            )


@dataclass(frozen=True, slots=True)
class SupplySpaFitnessLockSnapshotDto:
    legacy_filename_suite_count: int
    dir_and_panel_suite_count: int
    other_spa_suite_count: int
    test_ca05_bps_token_count: int
    test_ca05_drawer_token_count: int
    test_ca05_client_token_count: int
    locked_legacy_filenames: tuple[str, ...]
    locked_legacy_dir_path: str
    frozen_ro_demand_exports: tuple[str, ...]
    bw06_forbidden_web_test_file_count: int
    bw06_preflight_admitted_extensions: tuple[str, ...]

    def __post_init__(self) -> None:
        _require_strict_int(self.legacy_filename_suite_count, "legacy_filename_suite_count", max_value=500)
        _require_strict_int(self.dir_and_panel_suite_count, "dir_and_panel_suite_count", max_value=500)
        _require_strict_int(self.other_spa_suite_count, "other_spa_suite_count", max_value=500)
        _require_strict_int(self.test_ca05_bps_token_count, "test_ca05_bps_token_count", max_value=500)
        _require_strict_int(self.test_ca05_drawer_token_count, "test_ca05_drawer_token_count", max_value=500)
        _require_strict_int(self.test_ca05_client_token_count, "test_ca05_client_token_count", max_value=500)
        legacy_names = _require_clean_str_tuple(
            self.locked_legacy_filenames,
            "locked_legacy_filenames",
            pattern=_TSX_BASENAME_RE,
            require_sorted_unique=True,
            max_len=132,
        )
        for idx, fn in enumerate(legacy_names):
            if ".." in fn:
                raise SupplySpaContractError(
                    SupplySpaContractErrorCode.INVALID_IDENTIFIER,
                    f"locked_legacy_filenames[{idx}] must not contain '..': {fn}",
                )
        _require_clean_rel_posix_path(self.locked_legacy_dir_path, "locked_legacy_dir_path")
        ro_exports = _require_clean_str_tuple(
            self.frozen_ro_demand_exports,
            "frozen_ro_demand_exports",
            pattern=_RO_EXPORT_REF_RE,
            require_sorted_unique=True,
        )
        for idx, entry in enumerate(ro_exports):
            rel_part, _sym_part = entry.split("::", 1)
            clean_rel = _require_clean_rel_posix_path(
                rel_part, f"frozen_ro_demand_exports[{idx}].path"
            )
            if not clean_rel.startswith("web/src/"):
                raise SupplySpaContractError(
                    SupplySpaContractErrorCode.INVALID_IDENTIFIER,
                    f"frozen_ro_demand_exports[{idx}] must reside under web/src/: {clean_rel}",
                )
        _require_strict_int(
            self.bw06_forbidden_web_test_file_count,
            "bw06_forbidden_web_test_file_count",
            max_value=10_000,
        )
        _require_clean_str_tuple(
            self.bw06_preflight_admitted_extensions,
            "bw06_preflight_admitted_extensions",
            pattern=_PREFLIGHT_EXT_RE,
            require_sorted_unique=True,
            max_len=10,
        )


@dataclass(frozen=True, slots=True)
class SupplyBw03LeafSpecDto:
    rel_posix_path: str
    loc_count: int
    is_net_new: bool
    direct_api_value_imports: tuple[str, ...]
    direct_api_type_imports: tuple[str, ...]
    transitive_api_chains: tuple[str, ...]
    direct_network_transports: tuple[str, ...]
    imports_bps_canvas_viewport: bool
    has_hb02_basename_leak: bool

    def __post_init__(self) -> None:
        path = _require_clean_rel_posix_path(self.rel_posix_path, "rel_posix_path")
        if not _PANEL_LEAF_PATH_RE.fullmatch(path):
            raise SupplyBw03PurityViolationError(
                SupplySpaContractErrorCode.INVALID_IDENTIFIER,
                f"SupplyBw03LeafSpecDto path must reside under web/src/screens/**/panels/**/*.tsx: {path}",
            )
        _require_strict_int(self.loc_count, "loc_count", min_value=1, max_value=50_000)
        _require_strict_bool(self.is_net_new, "is_net_new")
        _require_clean_str_tuple(
            self.direct_api_value_imports,
            "direct_api_value_imports",
            pattern=_TS_IMPORT_SPEC_RE,
            require_sorted_unique=True,
        )
        _require_clean_str_tuple(
            self.direct_api_type_imports,
            "direct_api_type_imports",
            pattern=_TS_IMPORT_SPEC_RE,
            require_sorted_unique=True,
        )
        _require_clean_str_tuple(
            self.transitive_api_chains,
            "transitive_api_chains",
            pattern=_TRANSITIVE_CHAIN_RE,
            require_sorted_unique=True,
            max_len=190,
        )
        transports = _require_clean_str_tuple(
            self.direct_network_transports,
            "direct_network_transports",
            pattern=_TOKEN_ID_RE,
            require_sorted_unique=True,
        )
        for tr in transports:
            if tr not in _FORBIDDEN_TRANSPORT_NAMES:
                raise SupplyBw03PurityViolationError(
                    SupplySpaContractErrorCode.INVALID_IDENTIFIER,
                    f"Unknown network transport specifier: {tr}",
                )
        _require_strict_bool(self.imports_bps_canvas_viewport, "imports_bps_canvas_viewport")
        _require_strict_bool(self.has_hb02_basename_leak, "has_hb02_basename_leak")


@dataclass(frozen=True, slots=True)
class SupplyBw03AuditReportDto:
    evaluated_at_utc_iso: str
    scanned_panel_count: int
    net_new_panel_count: int
    max_net_new_panel_loc: int
    locked_legacy_dir_preserved: bool
    locked_legacy_filename_count: int
    ro_demand_export_count: int
    bw06_forbidden_test_file_count: int
    bw06_preflight_forbidden_ext_count: int
    test_ca05_required_token_count: int
    violating_paths: tuple[str, ...]
    violation_kinds: tuple[SupplyBw03ViolationKind, ...]
    verdict: SupplySpaGateStatus

    def __post_init__(self) -> None:
        _require_rfc3339_utc(self.evaluated_at_utc_iso, "evaluated_at_utc_iso")
        scanned = _require_strict_int(self.scanned_panel_count, "scanned_panel_count", min_value=1, max_value=500)
        net_new = _require_strict_int(self.net_new_panel_count, "net_new_panel_count", min_value=0, max_value=scanned)
        max_loc = _require_strict_int(self.max_net_new_panel_loc, "max_net_new_panel_loc", min_value=0, max_value=50_000)
        if (net_new == 0) != (max_loc == 0):
            raise SupplyBw03PurityViolationError(
                SupplySpaContractErrorCode.INVALID_INTEGER_BOUND,
                "max_net_new_panel_loc must be 0 if and only if net_new_panel_count is 0",
            )
        legacy_dir_ok = _require_strict_bool(self.locked_legacy_dir_preserved, "locked_legacy_dir_preserved")
        legacy_files = _require_strict_int(self.locked_legacy_filename_count, "locked_legacy_filename_count", min_value=0, max_value=64)
        ro_exports = _require_strict_int(self.ro_demand_export_count, "ro_demand_export_count", min_value=0, max_value=256)
        bw06_tests = _require_strict_int(self.bw06_forbidden_test_file_count, "bw06_forbidden_test_file_count", min_value=0, max_value=10_000)
        bw06_exts = _require_strict_int(self.bw06_preflight_forbidden_ext_count, "bw06_preflight_forbidden_ext_count", min_value=0, max_value=64)
        ca05_tokens = _require_strict_int(self.test_ca05_required_token_count, "test_ca05_required_token_count", min_value=0, max_value=256)
        v_paths = _require_clean_str_tuple(
            self.violating_paths,
            "violating_paths",
            rel_path_mode=True,
            require_sorted_unique=True,
        )
        for idx, vpath in enumerate(v_paths):
            if not _PANEL_LEAF_PATH_RE.fullmatch(vpath):
                raise SupplyBw03PurityViolationError(
                    SupplySpaContractErrorCode.INVALID_IDENTIFIER,
                    f"violating_paths[{idx}] must reside under web/src/screens/**/panels/**/*.tsx: {vpath}",
                )
        if len(v_paths) > scanned:
            raise SupplyBw03PurityViolationError(
                SupplySpaContractErrorCode.BW03_LEAF_IMPURITY,
                "violating_paths count cannot exceed scanned_panel_count",
            )
        if not isinstance(self.violation_kinds, tuple):
            raise SupplyBw03PurityViolationError(
                SupplySpaContractErrorCode.INVALID_IDENTIFIER,
                "violation_kinds must be a tuple[SupplyBw03ViolationKind, ...]",
            )
        seen_kinds: set[SupplyBw03ViolationKind] = set()
        kind_vals: list[str] = []
        for idx, k in enumerate(self.violation_kinds):
            member = _require_enum_member(
                k,
                SupplyBw03ViolationKind,
                ALL_SUPPLY_BW03_VIOLATION_KINDS,
                f"violation_kinds[{idx}]",
            )
            if member in seen_kinds:
                raise SupplyBw03PurityViolationError(
                    SupplySpaContractErrorCode.INVALID_IDENTIFIER,
                    f"Duplicate violation_kinds entry: {member.value}",
                )
            seen_kinds.add(member)
            kind_vals.append(member.value)
        if kind_vals != sorted(kind_vals):
            raise SupplyBw03PurityViolationError(
                SupplySpaContractErrorCode.INVALID_IDENTIFIER,
                "violation_kinds must be strictly sorted by value",
            )
        has_leaf_kind = bool(seen_kinds & _LEAF_SCOPED_BW03_VIOLATION_KINDS)
        if has_leaf_kind != (len(v_paths) > 0):
            raise SupplyBw03PurityViolationError(
                SupplySpaContractErrorCode.BW03_LEAF_IMPURITY,
                "Non-empty violating_paths must correspond bijectively to at least one leaf-scoped SupplyBw03ViolationKind",
            )
        if (bw06_tests > 0) != (SupplyBw03ViolationKind.BW06_FORBIDDEN_TEST_FILE in seen_kinds):
            raise SupplyBw03PurityViolationError(
                SupplySpaContractErrorCode.BW03_LEAF_IMPURITY,
                "BW06_FORBIDDEN_TEST_FILE in violation_kinds must match bw06_forbidden_test_file_count > 0",
            )
        if (bw06_exts > 0) != (SupplyBw03ViolationKind.BW06_FORBIDDEN_PREFLIGHT_EXT in seen_kinds):
            raise SupplyBw03PurityViolationError(
                SupplySpaContractErrorCode.BW03_LEAF_IMPURITY,
                "BW06_FORBIDDEN_PREFLIGHT_EXT in violation_kinds must match bw06_preflight_forbidden_ext_count > 0",
            )
        if (max_loc > CANONICAL_NEW_LEAF_MAX_LOC) != (
            SupplyBw03ViolationKind.NEW_LEAF_LOC_OVER_CAP in seen_kinds
        ):
            raise SupplyBw03PurityViolationError(
                SupplySpaContractErrorCode.BW03_LEAF_IMPURITY,
                "NEW_LEAF_LOC_OVER_CAP in violation_kinds must match max_net_new_panel_loc > 400",
            )
        if max_loc > CANONICAL_NEW_LEAF_MAX_LOC and len(v_paths) == 0:
            raise SupplyBw03PurityViolationError(
                SupplySpaContractErrorCode.BW03_LEAF_IMPURITY,
                "max_net_new_panel_loc > 400 requires at least one violating path",
            )
        verdict = _require_enum_member(
            self.verdict,
            SupplySpaGateStatus,
            ALL_SUPPLY_SPA_GATE_STATUSES,
            "verdict",
        )
        expected_pass = (
            net_new == CANONICAL_NEW_LEAF_PANEL_COUNT
            and 1 <= max_loc <= CANONICAL_NEW_LEAF_MAX_LOC
            and legacy_dir_ok
            and legacy_files == len(CANONICAL_LOCKED_SIX_LEGACY_SPA_FILENAMES)
            and ro_exports == CANONICAL_RO_DEMAND_EXPORT_COUNT
            and bw06_tests == 0
            and bw06_exts == 0
            and ca05_tokens
            == (
                CANONICAL_TEST_CA05_BPS_TOKENS
                + CANONICAL_TEST_CA05_DRAWER_TOKENS
                + CANONICAL_TEST_CA05_CLIENT_TOKENS
            )
            and len(v_paths) == 0
            and len(self.violation_kinds) == 0
        )
        expected_verdict = (
            SupplySpaGateStatus.PASS if expected_pass else SupplySpaGateStatus.FAIL
        )
        if verdict is not expected_verdict:
            raise SupplyBw03PurityViolationError(
                SupplySpaContractErrorCode.BW03_LEAF_IMPURITY,
                f"verdict {verdict.value} contradicts computed bw03 state ({expected_verdict.value})",
            )


@dataclass(frozen=True, slots=True)
class SupplySharedLruPoolSpecDto:
    host_surface: SupplySharedLruHostSurface
    host_rel_posix_path: str
    mounted_pane_count: int
    max_active_bitmaps: int
    estimated_vram_mb_ceiling: int
    shared_pool_prop_wired: bool
    leaf_callback_prop_name: str
    leaf_imports_bps_canvas: bool

    def __post_init__(self) -> None:
        _require_enum_member(
            self.host_surface,
            SupplySharedLruHostSurface,
            ALL_SUPPLY_SHARED_LRU_HOST_SURFACES,
            "host_surface",
        )
        _require_clean_rel_posix_path(self.host_rel_posix_path, "host_rel_posix_path")
        _require_strict_int(self.mounted_pane_count, "mounted_pane_count", min_value=1, max_value=4)
        _require_strict_int(self.max_active_bitmaps, "max_active_bitmaps", min_value=1, max_value=16)
        _require_strict_int(self.estimated_vram_mb_ceiling, "estimated_vram_mb_ceiling", min_value=1, max_value=4096)
        _require_strict_bool(self.shared_pool_prop_wired, "shared_pool_prop_wired")
        _require_clean_str(self.leaf_callback_prop_name, "leaf_callback_prop_name", pattern=_CALLBACK_PROP_RE, max_len=64)
        _require_strict_bool(self.leaf_imports_bps_canvas, "leaf_imports_bps_canvas")


@dataclass(frozen=True, slots=True)
class SupplyOccRebaseConflictInputDto:
    screen_surface: SupplyOccRebaseScreenSurface
    conflict_code: str
    client_expected_epoch_token: str
    server_current_epoch_token: str
    server_wal_lsn: str
    disjoint_rebase_eligible: bool
    overlapping_target_ids: tuple[str, ...]
    is_safety_critical_or_lane2: bool
    prior_rebase_attempts: int
    uses_typed_error_code_extractor: bool

    def __post_init__(self) -> None:
        _require_enum_member(
            self.screen_surface,
            SupplyOccRebaseScreenSurface,
            ALL_SUPPLY_OCC_REBASE_SCREEN_SURFACES,
            "screen_surface",
        )
        _require_clean_str(self.conflict_code, "conflict_code", pattern=_TOKEN_ID_RE, max_len=80)
        _require_clean_str(
            self.client_expected_epoch_token,
            "client_expected_epoch_token",
            pattern=_TOKEN_ID_RE,
            max_len=128,
        )
        _require_clean_str(
            self.server_current_epoch_token,
            "server_current_epoch_token",
            pattern=_TOKEN_ID_RE,
            max_len=128,
        )
        _require_clean_str(self.server_wal_lsn, "server_wal_lsn", pattern=_WAL_LSN_RE, max_len=17)
        _require_strict_bool(self.disjoint_rebase_eligible, "disjoint_rebase_eligible")
        _require_clean_str_tuple(
            self.overlapping_target_ids,
            "overlapping_target_ids",
            pattern=_TOKEN_ID_RE,
            require_sorted_unique=True,
        )
        _require_strict_bool(self.is_safety_critical_or_lane2, "is_safety_critical_or_lane2")
        _require_strict_int(self.prior_rebase_attempts, "prior_rebase_attempts", min_value=0, max_value=16)
        _require_strict_bool(self.uses_typed_error_code_extractor, "uses_typed_error_code_extractor")


@dataclass(frozen=True, slots=True)
class SupplyOccRebaseDecisionDto:
    evaluated_at_utc_iso: str
    screen_surface: SupplyOccRebaseScreenSurface
    phase: SupplyOccRebasePhase
    server_current_epoch_token: str
    server_wal_lsn: str
    next_rebase_attempts: int
    max_auto_rebase_attempts: int
    disjoint_rebase_eligible: bool
    is_safety_critical_or_lane2: bool
    overlapping_target_count: int
    requires_manual_diff_banner: bool
    uses_typed_error_code_extractor: bool
    verdict: SupplySpaGateStatus

    def __post_init__(self) -> None:
        _require_rfc3339_utc(self.evaluated_at_utc_iso, "evaluated_at_utc_iso")
        _require_enum_member(
            self.screen_surface,
            SupplyOccRebaseScreenSurface,
            ALL_SUPPLY_OCC_REBASE_SCREEN_SURFACES,
            "screen_surface",
        )
        phase = _require_enum_member(
            self.phase,
            SupplyOccRebasePhase,
            ALL_SUPPLY_OCC_REBASE_PHASES,
            "phase",
        )
        _require_clean_str(
            self.server_current_epoch_token,
            "server_current_epoch_token",
            pattern=_TOKEN_ID_RE,
            max_len=128,
        )
        _require_clean_str(self.server_wal_lsn, "server_wal_lsn", pattern=_WAL_LSN_RE, max_len=17)
        next_att = _require_strict_int(self.next_rebase_attempts, "next_rebase_attempts", min_value=0, max_value=16)
        max_att = _require_strict_int(
            self.max_auto_rebase_attempts,
            "max_auto_rebase_attempts",
            min_value=CANONICAL_OCC_MAX_AUTO_REBASE_ATTEMPTS,
            max_value=CANONICAL_OCC_MAX_AUTO_REBASE_ATTEMPTS,
        )
        disjoint = _require_strict_bool(self.disjoint_rebase_eligible, "disjoint_rebase_eligible")
        safety = _require_strict_bool(self.is_safety_critical_or_lane2, "is_safety_critical_or_lane2")
        overlap_cnt = _require_strict_int(self.overlapping_target_count, "overlapping_target_count", min_value=0, max_value=10_000)
        manual_banner = _require_strict_bool(self.requires_manual_diff_banner, "requires_manual_diff_banner")
        typed_err = _require_strict_bool(self.uses_typed_error_code_extractor, "uses_typed_error_code_extractor")
        verdict = _require_enum_member(
            self.verdict,
            SupplySpaGateStatus,
            ALL_SUPPLY_SPA_GATE_STATUSES,
            "verdict",
        )
        if phase is SupplyOccRebasePhase.IDLE:
            raise SupplyOccRebaseViolationError(
                SupplySpaContractErrorCode.OCC_REBASE_POLICY_VIOLATION,
                "Active 409 OCC decision phase cannot be IDLE",
            )
        if phase is SupplyOccRebasePhase.AUTO_REBASE_READY:
            if not disjoint or safety or overlap_cnt != 0 or next_att != max_att or manual_banner:
                raise SupplyOccRebaseViolationError(
                    SupplySpaContractErrorCode.OCC_REBASE_POLICY_VIOLATION,
                    "AUTO_REBASE_READY requires disjoint=True, safety=False, overlap=0, next_attempts==1, manual_banner=False",
                )
        elif phase is SupplyOccRebasePhase.MANUAL_DIFF_REQUIRED:
            if not manual_banner:
                raise SupplyOccRebaseViolationError(
                    SupplySpaContractErrorCode.OCC_REBASE_POLICY_VIOLATION,
                    "MANUAL_DIFF_REQUIRED must set requires_manual_diff_banner=True",
                )
            if disjoint and not safety and overlap_cnt == 0 and next_att < max_att:
                raise SupplyOccRebaseViolationError(
                    SupplySpaContractErrorCode.OCC_REBASE_POLICY_VIOLATION,
                    "MANUAL_DIFF_REQUIRED contradicts Theorem 3 when disjoint=True, safety=False, overlap=0, and next_attempts < 1",
                )
        expected_verdict = SupplySpaGateStatus.PASS if typed_err else SupplySpaGateStatus.FAIL
        if verdict is not expected_verdict:
            raise SupplyOccRebaseViolationError(
                SupplySpaContractErrorCode.OCC_REBASE_POLICY_VIOLATION,
                f"verdict {verdict.value} contradicts uses_typed_error_code_extractor={typed_err}",
            )


@dataclass(frozen=True, slots=True)
class SupplyCatchAuditSiteDto:
    rel_posix_path: str
    line_number: int
    category: SupplyCatchAuditCategory
    is_empty_statement_catch: bool
    uses_quiet_console_only: bool
    remediated_with_diagnostic_surface: bool

    def __post_init__(self) -> None:
        path = _require_clean_rel_posix_path(self.rel_posix_path, "rel_posix_path")
        if not path.startswith("web/src/"):
            raise SupplyCatchAuditViolationError(
                SupplySpaContractErrorCode.INVALID_IDENTIFIER,
                f"SupplyCatchAuditSiteDto path must reside under web/src/: {path}",
            )
        _require_strict_int(self.line_number, "line_number", min_value=1, max_value=500_000)
        cat = _require_enum_member(
            self.category,
            SupplyCatchAuditCategory,
            ALL_SUPPLY_CATCH_AUDIT_CATEGORIES,
            "category",
        )
        is_empty = _require_strict_bool(self.is_empty_statement_catch, "is_empty_statement_catch")
        is_quiet = _require_strict_bool(self.uses_quiet_console_only, "uses_quiet_console_only")
        remediated = _require_strict_bool(
            self.remediated_with_diagnostic_surface,
            "remediated_with_diagnostic_surface",
        )
        if is_empty and is_quiet:
            raise SupplyCatchAuditViolationError(
                SupplySpaContractErrorCode.INVALID_IDENTIFIER,
                "A catch site cannot simultaneously be an empty statement catch and a quietConsoleOnly catch",
            )
        if remediated and (is_empty or is_quiet):
            raise SupplyCatchAuditViolationError(
                SupplySpaContractErrorCode.CATCH_SWALLOW_VIOLATION,
                "Remediated catch site cannot simultaneously retain is_empty_statement_catch or uses_quiet_console_only",
            )
        if cat in CANONICAL_ALLOWLISTED_BENIGN_CATCH_CATEGORIES:
            if not is_empty or is_quiet or remediated:
                raise SupplyCatchAuditViolationError(
                    SupplySpaContractErrorCode.CATCH_SWALLOW_VIOLATION,
                    "Allowlisted benign fallback catch requires is_empty=True, uses_quiet_console_only=False, remediated=False",
                )
        elif cat is SupplyCatchAuditCategory.SCREEN4_QUIET_CONSOLE_ONLY:
            if is_empty or (is_quiet == remediated):
                raise SupplyCatchAuditViolationError(
                    SupplySpaContractErrorCode.CATCH_SWALLOW_VIOLATION,
                    "SCREEN4_QUIET_CONSOLE_ONLY requires is_empty=False and exactly one of uses_quiet_console_only or remediated=True",
                )
        else:
            if is_quiet or (is_empty == remediated):
                raise SupplyCatchAuditViolationError(
                    SupplySpaContractErrorCode.CATCH_SWALLOW_VIOLATION,
                    f"{cat.value} requires uses_quiet_console_only=False and exactly one of is_empty_statement_catch or remediated=True",
                )


@dataclass(frozen=True, slots=True)
class SupplyCatchAuditReportDto:
    evaluated_at_utc_iso: str
    total_scanned_catch_sites: int
    unallowlisted_supply_api_swallows: int
    unallowlisted_auth_swallows: int
    unallowlisted_screen4_quiet_swallows: int
    allowlisted_benign_fallbacks: int
    client_ts_503_revocation_guard_closed: bool
    client_ts_401_stepup_cookie_guard_closed: bool
    jsx_literal_eval_false_positive_safe: bool
    violating_sites: tuple[str, ...]
    verdict: SupplySpaGateStatus

    def __post_init__(self) -> None:
        _require_rfc3339_utc(self.evaluated_at_utc_iso, "evaluated_at_utc_iso")
        total = _require_strict_int(self.total_scanned_catch_sites, "total_scanned_catch_sites", min_value=1, max_value=10_000)
        api_sw = _require_strict_int(self.unallowlisted_supply_api_swallows, "unallowlisted_supply_api_swallows", min_value=0, max_value=total)
        auth_sw = _require_strict_int(self.unallowlisted_auth_swallows, "unallowlisted_auth_swallows", min_value=0, max_value=total)
        s4_sw = _require_strict_int(self.unallowlisted_screen4_quiet_swallows, "unallowlisted_screen4_quiet_swallows", min_value=0, max_value=total)
        benign = _require_strict_int(self.allowlisted_benign_fallbacks, "allowlisted_benign_fallbacks", min_value=0, max_value=total)
        if api_sw + auth_sw + s4_sw + benign > total:
            raise SupplyCatchAuditViolationError(
                SupplySpaContractErrorCode.CATCH_SWALLOW_VIOLATION,
                "Sum of unallowlisted + benign catch sites cannot exceed total_scanned_catch_sites",
            )
        guard_503 = _require_strict_bool(self.client_ts_503_revocation_guard_closed, "client_ts_503_revocation_guard_closed")
        guard_401 = _require_strict_bool(self.client_ts_401_stepup_cookie_guard_closed, "client_ts_401_stepup_cookie_guard_closed")
        jsx_safe = _require_strict_bool(self.jsx_literal_eval_false_positive_safe, "jsx_literal_eval_false_positive_safe")
        sites = _require_site_locator_tuple(self.violating_sites, "violating_sites")
        if len(sites) != (api_sw + auth_sw + s4_sw):
            raise SupplyCatchAuditViolationError(
                SupplySpaContractErrorCode.CATCH_SWALLOW_VIOLATION,
                "violating_sites count must equal sum of unallowlisted API + auth + Screen 4 swallows",
            )
        verdict = _require_enum_member(
            self.verdict,
            SupplySpaGateStatus,
            ALL_SUPPLY_SPA_GATE_STATUSES,
            "verdict",
        )
        expected_pass = (
            api_sw == 0
            and auth_sw == 0
            and s4_sw == 0
            and guard_503
            and guard_401
            and jsx_safe
            and len(sites) == 0
        )
        expected_verdict = (
            SupplySpaGateStatus.PASS if expected_pass else SupplySpaGateStatus.FAIL
        )
        if verdict is not expected_verdict:
            raise SupplyCatchAuditViolationError(
                SupplySpaContractErrorCode.CATCH_SWALLOW_VIOLATION,
                f"verdict {verdict.value} contradicts catch/client safety state ({expected_verdict.value})",
            )


# ---------------------------------------------------------------------------
# 6. Six Pure Deterministic Ring-0 Evaluators (0 I/O, 0 Mutable State)
# ---------------------------------------------------------------------------


def validate_supply_spa_census_and_locks(
    census: SupplySpaCensusPartitionDto,
    fitness_lock: SupplySpaFitnessLockSnapshotDto,
) -> SupplySpaGateStatus:
    """Verify exact 59-file disjoint web/src census, 26-suite locks, 46 RO exports & bw06."""
    if not isinstance(census, SupplySpaCensusPartitionDto):
        raise SupplySpaContractError(
            SupplySpaContractErrorCode.INVALID_IDENTIFIER,
            "census must be a SupplySpaCensusPartitionDto",
        )
    if not isinstance(fitness_lock, SupplySpaFitnessLockSnapshotDto):
        raise SupplySpaContractError(
            SupplySpaContractErrorCode.INVALID_IDENTIFIER,
            "fitness_lock must be a SupplySpaFitnessLockSnapshotDto",
        )
    total_files = (
        census.screen5_and_bps_files
        + census.s01_shared_files
        + census.platform_chrome_css_files
        + census.demand_only_ro_files
    )
    total_loc = (
        census.screen5_and_bps_loc
        + census.s01_shared_loc
        + census.platform_chrome_css_loc
        + census.demand_only_ro_loc
    )
    total_suites = (
        fitness_lock.legacy_filename_suite_count
        + fitness_lock.dir_and_panel_suite_count
        + fitness_lock.other_spa_suite_count
    )
    preflight_bad = any(
        ext in CANONICAL_BW06_FORBIDDEN_PREFLIGHT_EXTENSIONS
        for ext in fitness_lock.bw06_preflight_admitted_extensions
    )
    ok = (
        census.screen5_and_bps_files == CANONICAL_WEB_SRC_SCREEN5_BPS_FILES
        and census.screen5_and_bps_loc == CANONICAL_WEB_SRC_SCREEN5_BPS_LOC
        and census.s01_shared_files == CANONICAL_WEB_SRC_S01_SHARED_FILES
        and census.s01_shared_loc == CANONICAL_WEB_SRC_S01_SHARED_LOC
        and census.platform_chrome_css_files == CANONICAL_WEB_SRC_PLATFORM_CSS_FILES
        and census.platform_chrome_css_loc == CANONICAL_WEB_SRC_PLATFORM_CSS_LOC
        and census.demand_only_ro_files == CANONICAL_WEB_SRC_DEMAND_RO_FILES
        and census.demand_only_ro_loc == CANONICAL_WEB_SRC_DEMAND_RO_LOC
        and census.supply_specific_ownership_files == CANONICAL_WEB_SRC_SUPPLY_OWNERSHIP_FILES
        and census.supply_specific_ownership_loc == CANONICAL_WEB_SRC_SUPPLY_OWNERSHIP_LOC
        and census.shared_platform_ownership_files == CANONICAL_WEB_SRC_SHARED_OWNERSHIP_FILES
        and census.shared_platform_ownership_loc == CANONICAL_WEB_SRC_SHARED_OWNERSHIP_LOC
        and total_files == CANONICAL_WEB_SRC_TOTAL_FILES
        and total_loc == CANONICAL_WEB_SRC_TOTAL_LOC
        and (
            census.screen5_and_bps_files
            + census.s01_shared_files
            + census.platform_chrome_css_files
        )
        == CANONICAL_WEB_SRC_SUPPLY_SHARED_FILES
        and census.gt600_supply_shared_files == CANONICAL_WEB_SRC_GT600_SUPPLY_SHARED
        and census.gt600_demand_only_files == CANONICAL_WEB_SRC_GT600_DEMAND_RO
        and fitness_lock.legacy_filename_suite_count == CANONICAL_SPA_FITNESS_LEGACY_FILENAME_SUITES
        and fitness_lock.dir_and_panel_suite_count == CANONICAL_SPA_FITNESS_DIR_PANEL_SUITES
        and fitness_lock.other_spa_suite_count == CANONICAL_SPA_FITNESS_OTHER_SUITES
        and total_suites == CANONICAL_SPA_FITNESS_TOTAL_SUITES
        and fitness_lock.test_ca05_bps_token_count == CANONICAL_TEST_CA05_BPS_TOKENS
        and fitness_lock.test_ca05_drawer_token_count == CANONICAL_TEST_CA05_DRAWER_TOKENS
        and fitness_lock.test_ca05_client_token_count == CANONICAL_TEST_CA05_CLIENT_TOKENS
        and fitness_lock.locked_legacy_filenames == CANONICAL_LOCKED_SIX_LEGACY_SPA_FILENAMES
        and fitness_lock.locked_legacy_dir_path == CANONICAL_LOCKED_LEGACY_SPA_DIR
        and fitness_lock.frozen_ro_demand_exports == CANONICAL_RO_DEMAND_FROZEN_EXPORTS_46
        and fitness_lock.bw06_forbidden_web_test_file_count == 0
        and len(fitness_lock.bw06_preflight_admitted_extensions) > 0
        and fitness_lock.bw06_preflight_admitted_extensions
        == CANONICAL_BW06_ADMITTED_PREFLIGHT_EXTENSIONS
        and not preflight_bad
    )
    return SupplySpaGateStatus.PASS if ok else SupplySpaGateStatus.FAIL


def evaluate_supply_bw03_leaf_purity(
    leaf_specs: tuple[SupplyBw03LeafSpecDto, ...],
    *,
    locked_legacy_dir_preserved: bool,
    locked_legacy_filename_count: int,
    ro_demand_export_count: int,
    bw06_forbidden_test_file_count: int,
    bw06_preflight_forbidden_ext_count: int,
    test_ca05_required_token_count: int,
    evaluated_at_utc_iso: str,
) -> SupplyBw03AuditReportDto:
    """Evaluate expanded transitive bw03 leaf purity across all Supply SPA panels."""
    if not isinstance(leaf_specs, tuple) or len(leaf_specs) == 0:
        raise SupplyBw03PurityViolationError(
            SupplySpaContractErrorCode.INVALID_IDENTIFIER,
            "leaf_specs must be a non-empty tuple[SupplyBw03LeafSpecDto, ...]",
        )
    if len(leaf_specs) > 500:
        raise SupplyBw03PurityViolationError(
            SupplySpaContractErrorCode.INVALID_INTEGER_BOUND,
            f"leaf_specs exceeds max scanned panel bound (500): {len(leaf_specs)}",
        )
    _require_rfc3339_utc(evaluated_at_utc_iso, "evaluated_at_utc_iso")
    _require_strict_bool(locked_legacy_dir_preserved, "locked_legacy_dir_preserved")
    _require_strict_int(locked_legacy_filename_count, "locked_legacy_filename_count", max_value=64)
    _require_strict_int(ro_demand_export_count, "ro_demand_export_count", max_value=256)
    _require_strict_int(bw06_forbidden_test_file_count, "bw06_forbidden_test_file_count", max_value=10_000)
    _require_strict_int(bw06_preflight_forbidden_ext_count, "bw06_preflight_forbidden_ext_count", max_value=64)
    _require_strict_int(test_ca05_required_token_count, "test_ca05_required_token_count", max_value=256)

    seen_paths: set[str] = set()
    net_new_paths: set[str] = set()
    violating: set[str] = set()
    kinds: set[SupplyBw03ViolationKind] = set()
    net_new_count = 0
    max_net_new_loc = 0

    for idx, spec in enumerate(leaf_specs):
        if not isinstance(spec, SupplyBw03LeafSpecDto):
            raise SupplyBw03PurityViolationError(
                SupplySpaContractErrorCode.INVALID_IDENTIFIER,
                f"leaf_specs[{idx}] must be a SupplyBw03LeafSpecDto",
            )
        if spec.rel_posix_path in seen_paths:
            raise SupplyBw03PurityViolationError(
                SupplySpaContractErrorCode.INVALID_IDENTIFIER,
                f"Duplicate leaf_specs path: {spec.rel_posix_path}",
            )
        seen_paths.add(spec.rel_posix_path)

        prefix = f"{CANONICAL_LOCKED_LEGACY_SPA_DIR}/panels/"
        if spec.is_net_new:
            net_new_count += 1
            net_new_paths.add(spec.rel_posix_path)
            if spec.loc_count > max_net_new_loc:
                max_net_new_loc = spec.loc_count
            if spec.loc_count > CANONICAL_NEW_LEAF_MAX_LOC:
                violating.add(spec.rel_posix_path)
                kinds.add(SupplyBw03ViolationKind.NEW_LEAF_LOC_OVER_CAP)
            if not spec.rel_posix_path.startswith(prefix) or "/" in spec.rel_posix_path[len(prefix):]:
                violating.add(spec.rel_posix_path)
                kinds.add(SupplyBw03ViolationKind.NESTED_PANELS_SUBPATH_FORBIDDEN)
            if spec.rel_posix_path not in _CANONICAL_NINE_NEW_PANEL_SET:
                violating.add(spec.rel_posix_path)
                kinds.add(SupplyBw03ViolationKind.NON_CANONICAL_NEW_LEAF_PATH)
            if spec.has_hb02_basename_leak:
                violating.add(spec.rel_posix_path)
                kinds.add(SupplyBw03ViolationKind.HB02_BASENAME_LEAK)
        else:
            after_panels = spec.rel_posix_path.split("/panels/", 1)[1]
            if "/" in after_panels:
                violating.add(spec.rel_posix_path)
                kinds.add(SupplyBw03ViolationKind.NESTED_PANELS_SUBPATH_FORBIDDEN)

        if len(spec.direct_api_value_imports) > 0:
            violating.add(spec.rel_posix_path)
            kinds.add(SupplyBw03ViolationKind.DIRECT_API_VALUE_IMPORT)
        if len(spec.direct_api_type_imports) > 0:
            violating.add(spec.rel_posix_path)
            kinds.add(SupplyBw03ViolationKind.DIRECT_API_TYPE_IMPORT)
        if spec.imports_bps_canvas_viewport or len(spec.transitive_api_chains) > 0:
            violating.add(spec.rel_posix_path)
            kinds.add(SupplyBw03ViolationKind.TRANSITIVE_API_IMPORT_VIA_BPS_CANVAS)
        if len(spec.direct_network_transports) > 0:
            violating.add(spec.rel_posix_path)
            kinds.add(SupplyBw03ViolationKind.DIRECT_NETWORK_TRANSPORT)

    if bw06_forbidden_test_file_count > 0:
        kinds.add(SupplyBw03ViolationKind.BW06_FORBIDDEN_TEST_FILE)
    if bw06_preflight_forbidden_ext_count > 0:
        kinds.add(SupplyBw03ViolationKind.BW06_FORBIDDEN_PREFLIGHT_EXT)

    sorted_paths = tuple(sorted(violating))
    sorted_kinds = tuple(sorted(kinds, key=lambda item: item.value))
    is_pass = (
        net_new_count == CANONICAL_NEW_LEAF_PANEL_COUNT
        and frozenset(net_new_paths) == _CANONICAL_NINE_NEW_PANEL_SET
        and 1 <= max_net_new_loc <= CANONICAL_NEW_LEAF_MAX_LOC
        and locked_legacy_dir_preserved
        and locked_legacy_filename_count == len(CANONICAL_LOCKED_SIX_LEGACY_SPA_FILENAMES)
        and ro_demand_export_count == CANONICAL_RO_DEMAND_EXPORT_COUNT
        and bw06_forbidden_test_file_count == 0
        and bw06_preflight_forbidden_ext_count == 0
        and test_ca05_required_token_count
        == (
            CANONICAL_TEST_CA05_BPS_TOKENS
            + CANONICAL_TEST_CA05_DRAWER_TOKENS
            + CANONICAL_TEST_CA05_CLIENT_TOKENS
        )
        and len(sorted_paths) == 0
        and len(sorted_kinds) == 0
    )
    return SupplyBw03AuditReportDto(
        evaluated_at_utc_iso=evaluated_at_utc_iso,
        scanned_panel_count=len(leaf_specs),
        net_new_panel_count=net_new_count,
        max_net_new_panel_loc=max_net_new_loc,
        locked_legacy_dir_preserved=locked_legacy_dir_preserved,
        locked_legacy_filename_count=locked_legacy_filename_count,
        ro_demand_export_count=ro_demand_export_count,
        bw06_forbidden_test_file_count=bw06_forbidden_test_file_count,
        bw06_preflight_forbidden_ext_count=bw06_preflight_forbidden_ext_count,
        test_ca05_required_token_count=test_ca05_required_token_count,
        violating_paths=sorted_paths,
        violation_kinds=sorted_kinds,
        verdict=SupplySpaGateStatus.PASS if is_pass else SupplySpaGateStatus.FAIL,
    )


def validate_supply_shared_lru_pool_host(
    spec: SupplySharedLruPoolSpecDto,
) -> SupplySpaGateStatus:
    """Validate container-shell hosting of createSharedPageBitmapLruPool(3) (~105 MB cap)."""
    if not isinstance(spec, SupplySharedLruPoolSpecDto):
        raise SupplyBw03PurityViolationError(
            SupplySpaContractErrorCode.SHARED_LRU_HOST_VIOLATION,
            "spec must be a SupplySharedLruPoolSpecDto",
        )
    expected_host_path = (
        "web/src/components/Screen5ASourceDropDrawer.tsx"
        if spec.host_surface is SupplySharedLruHostSurface.SCREEN5A_SOURCE_DROP_OVERLAP_COMPARE
        else "web/src/screens/Screen5SupplyStudio/Screen5BCompilerShell.tsx"
    )
    expected_callback = (
        "onCompareOverlapSideBySide"
        if spec.host_surface is SupplySharedLruHostSurface.SCREEN5A_SOURCE_DROP_OVERLAP_COMPARE
        else "onInspectDualJoinProof"
    )
    ok = (
        spec.host_rel_posix_path == expected_host_path
        and "/panels/" not in spec.host_rel_posix_path
        and spec.mounted_pane_count == 2
        and spec.max_active_bitmaps == CANONICAL_SHARED_LRU_MAX_BITMAPS
        and spec.estimated_vram_mb_ceiling <= CANONICAL_SHARED_LRU_VRAM_CAP_MB
        and spec.shared_pool_prop_wired
        and spec.leaf_callback_prop_name == expected_callback
        and not spec.leaf_imports_bps_canvas
    )
    return SupplySpaGateStatus.PASS if ok else SupplySpaGateStatus.FAIL


def evaluate_supply_epoch_occ_conflict(
    conflict: SupplyOccRebaseConflictInputDto,
    *,
    evaluated_at_utc_iso: str,
) -> SupplyOccRebaseDecisionDto:
    """Pure Ring-0 mirror of SupplyOccRebaseBanner.tsx evaluateSupplyEpochOccConflict()."""
    if not isinstance(conflict, SupplyOccRebaseConflictInputDto):
        raise SupplyOccRebaseViolationError(
            SupplySpaContractErrorCode.OCC_REBASE_POLICY_VIOLATION,
            "conflict must be a SupplyOccRebaseConflictInputDto",
        )
    _require_rfc3339_utc(evaluated_at_utc_iso, "evaluated_at_utc_iso")
    can_auto_rebase = (
        conflict.disjoint_rebase_eligible
        and len(conflict.overlapping_target_ids) == 0
        and not conflict.is_safety_critical_or_lane2
        and conflict.prior_rebase_attempts < CANONICAL_OCC_MAX_AUTO_REBASE_ATTEMPTS
    )
    phase = (
        SupplyOccRebasePhase.AUTO_REBASE_READY
        if can_auto_rebase
        else SupplyOccRebasePhase.MANUAL_DIFF_REQUIRED
    )
    next_attempts = (
        conflict.prior_rebase_attempts + 1
        if can_auto_rebase
        else conflict.prior_rebase_attempts
    )
    return SupplyOccRebaseDecisionDto(
        evaluated_at_utc_iso=evaluated_at_utc_iso,
        screen_surface=conflict.screen_surface,
        phase=phase,
        server_current_epoch_token=conflict.server_current_epoch_token,
        server_wal_lsn=conflict.server_wal_lsn,
        next_rebase_attempts=next_attempts,
        max_auto_rebase_attempts=CANONICAL_OCC_MAX_AUTO_REBASE_ATTEMPTS,
        disjoint_rebase_eligible=conflict.disjoint_rebase_eligible,
        is_safety_critical_or_lane2=conflict.is_safety_critical_or_lane2,
        overlapping_target_count=len(conflict.overlapping_target_ids),
        requires_manual_diff_banner=not can_auto_rebase,
        uses_typed_error_code_extractor=conflict.uses_typed_error_code_extractor,
        verdict=(
            SupplySpaGateStatus.PASS
            if conflict.uses_typed_error_code_extractor
            else SupplySpaGateStatus.FAIL
        ),
    )


def evaluate_supply_catch_audit_and_client_safety(
    sites: tuple[SupplyCatchAuditSiteDto, ...],
    *,
    client_ts_503_revocation_guard_closed: bool,
    client_ts_401_stepup_cookie_guard_closed: bool,
    jsx_literal_eval_false_positive_safe: bool,
    evaluated_at_utc_iso: str,
) -> SupplyCatchAuditReportDto:
    """Audit statement-catch blocks, Screen 4 quietConsoleOnly & client.ts 503/401 guards."""
    if not isinstance(sites, tuple) or len(sites) == 0:
        raise SupplyCatchAuditViolationError(
            SupplySpaContractErrorCode.INVALID_IDENTIFIER,
            "sites must be a non-empty tuple[SupplyCatchAuditSiteDto, ...]",
        )
    if len(sites) > 10_000:
        raise SupplyCatchAuditViolationError(
            SupplySpaContractErrorCode.INVALID_INTEGER_BOUND,
            f"sites exceeds max scanned catch bound (10000): {len(sites)}",
        )
    _require_rfc3339_utc(evaluated_at_utc_iso, "evaluated_at_utc_iso")
    _require_strict_bool(
        client_ts_503_revocation_guard_closed,
        "client_ts_503_revocation_guard_closed",
    )
    _require_strict_bool(
        client_ts_401_stepup_cookie_guard_closed,
        "client_ts_401_stepup_cookie_guard_closed",
    )
    _require_strict_bool(
        jsx_literal_eval_false_positive_safe,
        "jsx_literal_eval_false_positive_safe",
    )

    api_swallows = 0
    auth_swallows = 0
    screen4_quiet = 0
    benign_count = 0
    violating: list[str] = []
    seen_locators: set[str] = set()

    for idx, site in enumerate(sites):
        if not isinstance(site, SupplyCatchAuditSiteDto):
            raise SupplyCatchAuditViolationError(
                SupplySpaContractErrorCode.INVALID_IDENTIFIER,
                f"sites[{idx}] must be a SupplyCatchAuditSiteDto",
            )
        locator = f"{site.rel_posix_path}:{site.line_number}"
        if locator in seen_locators:
            raise SupplyCatchAuditViolationError(
                SupplySpaContractErrorCode.INVALID_IDENTIFIER,
                f"Duplicate catch audit site locator: {locator}",
            )
        seen_locators.add(locator)

        if site.category in CANONICAL_ALLOWLISTED_BENIGN_CATCH_CATEGORIES:
            benign_count += 1
            continue
        if site.remediated_with_diagnostic_surface:
            continue
        if site.category is SupplyCatchAuditCategory.SUPPLY_API_SWALLOW:
            api_swallows += 1
            violating.append(locator)
        elif site.category is SupplyCatchAuditCategory.AUTH_COOKIE_SWALLOW:
            auth_swallows += 1
            violating.append(locator)
        elif site.category is SupplyCatchAuditCategory.SCREEN4_QUIET_CONSOLE_ONLY:
            screen4_quiet += 1
            violating.append(locator)

    sorted_violating = tuple(sorted(violating))
    is_pass = (
        api_swallows == 0
        and auth_swallows == 0
        and screen4_quiet == 0
        and client_ts_503_revocation_guard_closed
        and client_ts_401_stepup_cookie_guard_closed
        and jsx_literal_eval_false_positive_safe
        and len(sorted_violating) == 0
    )
    return SupplyCatchAuditReportDto(
        evaluated_at_utc_iso=evaluated_at_utc_iso,
        total_scanned_catch_sites=len(sites),
        unallowlisted_supply_api_swallows=api_swallows,
        unallowlisted_auth_swallows=auth_swallows,
        unallowlisted_screen4_quiet_swallows=screen4_quiet,
        allowlisted_benign_fallbacks=benign_count,
        client_ts_503_revocation_guard_closed=client_ts_503_revocation_guard_closed,
        client_ts_401_stepup_cookie_guard_closed=client_ts_401_stepup_cookie_guard_closed,
        jsx_literal_eval_false_positive_safe=jsx_literal_eval_false_positive_safe,
        violating_sites=sorted_violating,
        verdict=SupplySpaGateStatus.PASS if is_pass else SupplySpaGateStatus.FAIL,
    )


def evaluate_supply_spa_purity_and_occ_release_gate(
    *,
    census_status: SupplySpaGateStatus,
    bw03_report: SupplyBw03AuditReportDto,
    lru_host_results: tuple[tuple[SupplySharedLruHostSurface, SupplySpaGateStatus], ...],
    occ_decisions: tuple[SupplyOccRebaseDecisionDto, ...],
    catch_report: SupplyCatchAuditReportDto,
) -> SupplySpaGateStatus:
    """Top-level fail-closed SW-5/SW-6 release gate across Q-SS-64 invariants."""
    _require_enum_member(
        census_status,
        SupplySpaGateStatus,
        ALL_SUPPLY_SPA_GATE_STATUSES,
        "census_status",
    )
    if not isinstance(bw03_report, SupplyBw03AuditReportDto):
        raise SupplyBw03PurityViolationError(
            SupplySpaContractErrorCode.INVALID_IDENTIFIER,
            "bw03_report must be a SupplyBw03AuditReportDto",
        )
    if not isinstance(lru_host_results, tuple) or len(lru_host_results) != len(
        ALL_SUPPLY_SHARED_LRU_HOST_SURFACES
    ):
        raise SupplyBw03PurityViolationError(
            SupplySpaContractErrorCode.SHARED_LRU_HOST_VIOLATION,
            "lru_host_results must cover exactly both canonical Supply dual-pane hosts",
        )
    covered_hosts: set[SupplySharedLruHostSurface] = set()
    lru_statuses: list[SupplySpaGateStatus] = []
    for idx, pair in enumerate(lru_host_results):
        if not isinstance(pair, tuple) or len(pair) != 2:
            raise SupplyBw03PurityViolationError(
                SupplySpaContractErrorCode.SHARED_LRU_HOST_VIOLATION,
                f"lru_host_results[{idx}] must be a (SupplySharedLruHostSurface, SupplySpaGateStatus) pair",
            )
        host_surface, host_status = pair
        checked_surface = _require_enum_member(
            host_surface,
            SupplySharedLruHostSurface,
            ALL_SUPPLY_SHARED_LRU_HOST_SURFACES,
            f"lru_host_results[{idx}][0]",
        )
        if checked_surface in covered_hosts:
            raise SupplyBw03PurityViolationError(
                SupplySpaContractErrorCode.SHARED_LRU_HOST_VIOLATION,
                f"Duplicate SupplySharedLruHostSurface in lru_host_results: {checked_surface.value}",
            )
        covered_hosts.add(checked_surface)  # type: ignore[arg-type]
        checked_status = _require_enum_member(
            host_status,
            SupplySpaGateStatus,
            ALL_SUPPLY_SPA_GATE_STATUSES,
            f"lru_host_results[{idx}][1]",
        )
        lru_statuses.append(checked_status)  # type: ignore[arg-type]
    if not isinstance(occ_decisions, tuple) or len(occ_decisions) == 0:
        raise SupplyOccRebaseViolationError(
            SupplySpaContractErrorCode.OCC_REBASE_POLICY_VIOLATION,
            "occ_decisions must be a non-empty tuple[SupplyOccRebaseDecisionDto, ...]",
        )
    covered_surfaces: set[SupplyOccRebaseScreenSurface] = set()
    for idx, dec in enumerate(occ_decisions):
        if not isinstance(dec, SupplyOccRebaseDecisionDto):
            raise SupplyOccRebaseViolationError(
                SupplySpaContractErrorCode.OCC_REBASE_POLICY_VIOLATION,
                f"occ_decisions[{idx}] must be a SupplyOccRebaseDecisionDto",
            )
        covered_surfaces.add(dec.screen_surface)
    if not isinstance(catch_report, SupplyCatchAuditReportDto):
        raise SupplyCatchAuditViolationError(
            SupplySpaContractErrorCode.INVALID_IDENTIFIER,
            "catch_report must be a SupplyCatchAuditReportDto",
        )

    all_pass = (
        census_status is SupplySpaGateStatus.PASS
        and bw03_report.verdict is SupplySpaGateStatus.PASS
        and covered_hosts == ALL_SUPPLY_SHARED_LRU_HOST_SURFACES
        and all(st is SupplySpaGateStatus.PASS for st in lru_statuses)
        and covered_surfaces == ALL_SUPPLY_OCC_REBASE_SCREEN_SURFACES
        and all(dec.verdict is SupplySpaGateStatus.PASS for dec in occ_decisions)
        and catch_report.verdict is SupplySpaGateStatus.PASS
    )
    return SupplySpaGateStatus.PASS if all_pass else SupplySpaGateStatus.FAIL


__all__: Final[tuple[str, ...]] = (
    "ALL_SUPPLY_BW03_VIOLATION_KINDS",
    "ALL_SUPPLY_CATCH_AUDIT_CATEGORIES",
    "ALL_SUPPLY_OCC_REBASE_PHASES",
    "ALL_SUPPLY_OCC_REBASE_SCREEN_SURFACES",
    "ALL_SUPPLY_SHARED_LRU_HOST_SURFACES",
    "ALL_SUPPLY_SPA_ERROR_CODES",
    "ALL_SUPPLY_SPA_GATE_STATUSES",
    "CANONICAL_ALLOWLISTED_BENIGN_CATCH_CATEGORIES",
    "CANONICAL_BW06_ADMITTED_PREFLIGHT_EXTENSIONS",
    "CANONICAL_BW06_FORBIDDEN_PREFLIGHT_EXTENSIONS",
    "CANONICAL_LOCKED_LEGACY_SPA_DIR",
    "CANONICAL_LOCKED_SIX_LEGACY_SPA_FILENAMES",
    "CANONICAL_NEW_LEAF_MAX_LOC",
    "CANONICAL_NEW_LEAF_PANEL_COUNT",
    "CANONICAL_NINE_NEW_PURE_SUPPLY_PANELS",
    "CANONICAL_OCC_MAX_AUTO_REBASE_ATTEMPTS",
    "CANONICAL_RO_DEMAND_API_UTIL_EXPORT_COUNT",
    "CANONICAL_RO_DEMAND_CORE_UI_EXPORT_COUNT",
    "CANONICAL_RO_DEMAND_EXPORT_COUNT",
    "CANONICAL_RO_DEMAND_FROZEN_EXPORTS_46",
    "CANONICAL_SHARED_LRU_MAX_BITMAPS",
    "CANONICAL_SHARED_LRU_VRAM_CAP_MB",
    "CANONICAL_SPA_FITNESS_DIR_PANEL_SUITES",
    "CANONICAL_SPA_FITNESS_LEGACY_FILENAME_SUITES",
    "CANONICAL_SPA_FITNESS_OTHER_SUITES",
    "CANONICAL_SPA_FITNESS_TOTAL_SUITES",
    "CANONICAL_SW0_BARREL_EXPANDED_MODULE_COUNT",
    "CANONICAL_TEST_CA05_BPS_TOKENS",
    "CANONICAL_TEST_CA05_CLIENT_TOKENS",
    "CANONICAL_TEST_CA05_DRAWER_TOKENS",
    "CANONICAL_WEB_SRC_DEMAND_RO_FILES",
    "CANONICAL_WEB_SRC_DEMAND_RO_LOC",
    "CANONICAL_WEB_SRC_GT600_DEMAND_RO",
    "CANONICAL_WEB_SRC_GT600_SUPPLY_SHARED",
    "CANONICAL_WEB_SRC_PLATFORM_CSS_FILES",
    "CANONICAL_WEB_SRC_PLATFORM_CSS_LOC",
    "CANONICAL_WEB_SRC_S01_SHARED_FILES",
    "CANONICAL_WEB_SRC_S01_SHARED_LOC",
    "CANONICAL_WEB_SRC_SCREEN5_BPS_FILES",
    "CANONICAL_WEB_SRC_SCREEN5_BPS_LOC",
    "CANONICAL_WEB_SRC_SHARED_OWNERSHIP_FILES",
    "CANONICAL_WEB_SRC_SHARED_OWNERSHIP_LOC",
    "CANONICAL_WEB_SRC_SUPPLY_OWNERSHIP_FILES",
    "CANONICAL_WEB_SRC_SUPPLY_OWNERSHIP_LOC",
    "CANONICAL_WEB_SRC_SUPPLY_SHARED_FILES",
    "CANONICAL_WEB_SRC_TOTAL_FILES",
    "CANONICAL_WEB_SRC_TOTAL_LOC",
    "CANONICAL_WORKSPACE_PREFIX_CHARS",
    "PG_BIGINT_MAX",
    "PG_BIGINT_MIN",
    "SupplyBw03AuditReportDto",
    "SupplyBw03LeafSpecDto",
    "SupplyBw03PurityViolationError",
    "SupplyBw03ViolationKind",
    "SupplyCatchAuditCategory",
    "SupplyCatchAuditReportDto",
    "SupplyCatchAuditSiteDto",
    "SupplyCatchAuditViolationError",
    "SupplyOccRebaseConflictInputDto",
    "SupplyOccRebaseDecisionDto",
    "SupplyOccRebasePhase",
    "SupplyOccRebaseScreenSurface",
    "SupplyOccRebaseViolationError",
    "SupplySharedLruHostSurface",
    "SupplySharedLruPoolSpecDto",
    "SupplySpaCensusPartitionDto",
    "SupplySpaContractError",
    "SupplySpaContractErrorCode",
    "SupplySpaFitnessLockSnapshotDto",
    "SupplySpaGateStatus",
    "WIN32_MAX_PATH_CHARS",
    "evaluate_supply_bw03_leaf_purity",
    "evaluate_supply_catch_audit_and_client_safety",
    "evaluate_supply_epoch_occ_conflict",
    "evaluate_supply_spa_purity_and_occ_release_gate",
    "validate_supply_shared_lru_pool_host",
    "validate_supply_spa_census_and_locks",
)

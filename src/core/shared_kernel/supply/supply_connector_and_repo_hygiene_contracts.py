"""Single-owner Ring-0 contracts for External Discovery Connector Security,
Drop-Zone Prefix Confinement, Door D3 Non-PDF Routing, Atomic LEASE-HB04
Retirement Verification, and Live PG16 Repository Hygiene.

Layer: src/core/shared_kernel (Layer 0 — pure Python 3.12 stdlib ONLY;
0 upward imports, 0 Any, 0 float, 0 I/O, 0 getattr/hasattr, 0 mutable fields).
Owner: Q-SS-56 (SW-0).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
import ipaddress
import re
from typing import TypeVar

_PURE_PCT_RUN_RE = re.compile(r"(?:%[0-9a-fA-F]{2})+")
_PURE_SCHEME_RE = re.compile(r"\A[A-Za-z][A-Za-z0-9+.-]*\Z", re.ASCII)


@dataclass(frozen=True, slots=True)
class _PureRfc3986SplitResult:
    """Pure-Python RFC 3986 SplitResult replacement (SLM-122)."""

    scheme: str
    netloc: str
    path: str
    query: str
    fragment: str

    def _split_hostinfo(self) -> tuple[str | None, str]:
        if "@" in self.netloc:
            userinfo, hostinfo = self.netloc.rsplit("@", 1)
            return userinfo, hostinfo
        return None, self.netloc

    @property
    def username(self) -> str | None:
        userinfo, _ = self._split_hostinfo()
        if userinfo is None:
            return None
        return userinfo.split(":", 1)[0]

    @property
    def password(self) -> str | None:
        userinfo, _ = self._split_hostinfo()
        if userinfo is None or ":" not in userinfo:
            return None
        return userinfo.split(":", 1)[1]

    @property
    def hostname(self) -> str | None:
        _, hostinfo = self._split_hostinfo()
        if not hostinfo:
            return None
        if hostinfo.startswith("["):
            end_idx = hostinfo.find("]")
            if end_idx == -1:
                raise ValueError("Invalid IPv6 URL")
            host = hostinfo[1:end_idx]
            return host.lower() if host else None
        host = hostinfo.split(":", 1)[0] if ":" in hostinfo else hostinfo
        return host.lower() if host else None

    @property
    def port(self) -> int | None:
        _, hostinfo = self._split_hostinfo()
        if not hostinfo:
            return None
        if hostinfo.startswith("["):
            end_idx = hostinfo.find("]")
            if end_idx == -1:
                raise ValueError("Invalid IPv6 URL")
            after = hostinfo[end_idx + 1 :]
            if not after:
                return None
            if not after.startswith(":"):
                raise ValueError("Invalid IPv6 port separator")
            port_str = after[1:]
        elif ":" in hostinfo:
            port_str = hostinfo.split(":", 1)[1]
        else:
            return None
        if not port_str:
            return None
        if not (port_str.isascii() and port_str.isdigit()):
            raise ValueError(f"Port could not be cast to integer value as {port_str!r}")
        val = int(port_str)
        if val < 0 or val > 65535:
            raise ValueError(f"Port could not be cast to integer value as {port_str!r}")
        return val


def _pure_percent_unquote_utf8(raw: str) -> str:
    """Pure-Python UTF-8 percent-decoder (SLM-122)."""
    if "%" not in raw:
        return raw
    return _PURE_PCT_RUN_RE.sub(
        lambda m: bytes.fromhex(m.group(0).replace("%", "")).decode("utf-8", errors="replace"),
        raw,
    )


def _pure_rfc3986_urlsplit(url: str) -> _PureRfc3986SplitResult:
    """Pure-Python RFC 3986 URL splitter (SLM-122)."""
    rest = url
    fragment = ""
    if "#" in rest:
        rest, fragment = rest.split("#", 1)

    scheme = ""
    colon_idx = rest.find(":")
    if colon_idx > 0:
        slash_idx = rest.find("/")
        q_idx = rest.find("?")
        if (slash_idx == -1 or colon_idx < slash_idx) and (q_idx == -1 or colon_idx < q_idx):
            cand = rest[:colon_idx]
            if _PURE_SCHEME_RE.fullmatch(cand) is not None:
                scheme = cand.lower()
                rest = rest[colon_idx + 1 :]

    netloc = ""
    if rest.startswith("//"):
        rest = rest[2:]
        delim = len(rest)
        for ch in ("/", "?"):
            pos = rest.find(ch)
            if pos != -1 and pos < delim:
                delim = pos
        netloc = rest[:delim]
        rest = rest[delim:]

    if ("[" in netloc and "]" not in netloc) or ("]" in netloc and "[" not in netloc):
        raise ValueError("Invalid IPv6 URL")
    if "[" in netloc:
        l_idx = netloc.find("[")
        r_idx = netloc.find("]")
        if r_idx < l_idx:
            raise ValueError("Invalid IPv6 URL")

    query = ""
    if "?" in rest:
        path, query = rest.split("?", 1)
    else:
        path = rest

    res = _PureRfc3986SplitResult(
        scheme=scheme,
        netloc=netloc,
        path=path,
        query=query,
        fragment=fragment,
    )
    _ = res.hostname
    return res


# ---------------------------------------------------------------------------
# 1. Canonical Constants & Security Allowlists (Zero Floats, Zero Verticals)
# ---------------------------------------------------------------------------

PG_BIGINT_MAX: int = 9_223_372_036_854_775_807
DIRECT_SAS_HARD_MAX_BYTES_CANONICAL: int = 262_144_000  # 250 MiB
SHAREPOINT_STREAM_CHUNK_BYTES: int = 65_536  # 64 KiB
SHAREPOINT_MAX_REDIRECT_HOPS: int = 3
SHAREPOINT_MAX_RETRY_ATTEMPTS: int = 3
SHAREPOINT_MAX_RETRY_AFTER_SECONDS: int = 10
SHAREPOINT_DEFAULT_DELTA_MAX_PAGES: int = 25
SHAREPOINT_MAX_DELTA_PAGES_HARD_CAP: int = 250
SHAREPOINT_CONNECT_TIMEOUT_MS_DEFAULT: int = 5_000
SHAREPOINT_READ_TIMEOUT_MS_DEFAULT: int = 20_000
SHAREPOINT_MIN_TIMEOUT_MS: int = 1_000
SHAREPOINT_MAX_CONNECT_TIMEOUT_MS: int = 30_000
SHAREPOINT_MAX_READ_TIMEOUT_MS: int = 60_000
SHAREPOINT_MIN_STREAM_CHUNK_BYTES: int = 4_096
SHAREPOINT_MAX_STREAM_CHUNK_BYTES: int = 1_048_576
SHAREPOINT_ALLOWED_HTTPS_PORT: int = 443

SHAREPOINT_ALLOWED_DOWNLOAD_HOST_SUFFIXES: tuple[str, ...] = (
    "graph.microsoft.com",
    ".sharepoint.com",
    ".sharepoint.us",
    ".sharepoint.de",
    ".sharepoint.cn",
    ".sharepointonline.com",
    ".svc.ms",
    ".1drv.com",
)

SHAREPOINT_BLOCKED_INTERNAL_SUFFIXES: tuple[str, ...] = (
    ".local",
    ".internal",
    ".localhost",
    ".arpa",
    ".home.arpa",
)

_CGNAT_IPV4_NETWORK: ipaddress.IPv4Network = ipaddress.IPv4Network("100.64.0.0/10")
_RFC1918_172_IPV4_NETWORK: ipaddress.IPv4Network = ipaddress.IPv4Network("172.16.0.0/12")

DROP_ZONE_CANONICAL_CONTAINER: str = "supply-airlock-quarantine"
DROP_ZONE_CANONICAL_ROOT_PREFIX: str = "drop-zone/"
LEASE_HB04_RETIRED_ID: str = "LEASE-HB04-EXTERNAL-DISCOVERY-DROPZONE"
LEASE_HB04_RETIRED_ADAPTER_PATH: str = (
    "src/adapters/driving/connectors/external_discovery_connectors.py"
)
LEASE_HB04_FAKE_MODULE_PATH: str = "tests/fakes/external_discovery_fake.py"
LEASE_HB04_REQUIRED_MIGRATED_TEST_PATHS: frozenset[str] = frozenset(
    {
        "tests/fixtures/local_harness_app.py",
        "tests/fitness/test_ca07_cohort_barrier_outbox_and_discovery.py",
    }
)

SUPPLY_NON_PDF_CATALOG_EXTENSIONS: frozenset[str] = frozenset({".xlsx", ".docx", ".html"})
SUPPLY_CAD_DRAWING_EXTENSIONS: frozenset[str] = frozenset({".dxf"})
SUPPLY_DOOR_D3_ADMITTED_EXTENSIONS: frozenset[str] = frozenset(
    {".pdf", ".docx", ".xlsx", ".html", ".json", ".dxf"}
)
SUPPLY_VAULT_CATALOG_ARTIFACT_CLASSES: frozenset[str] = frozenset(
    {
        "CATALOG_OR_IOM_PDF",
        "QA_STATUTORY_CERT_PDF",
        "CATALOG_SPREADSHEET_OR_DOC",
        "CAD_DRAWING_PACK",
    }
)

SUPPLY_STATIONERY_PATH_MARKERS: tuple[str, ...] = (
    "/04_output_templates/",
    "04_output_templates/",
    "/templates/",
    "templates/",
)
SUPPLY_STATUTORY_CERT_PATH_MARKERS: tuple[str, ...] = (
    "/cert",
    "certificate",
    "statutory",
    "type_approval",
)
SUPPLY_STATIONERY_REDIRECT_CODE: str = "STATIONERY_SINGLE_DOOR_SCREEN_5B_ONLY"
SUPPLY_CATALOG_DOOR_REQUIRED_CODE: str = "CATALOG_REQUIRES_CATALOG_INTAKE_DOOR"
SUPPLY_UNSUPPORTED_EXTENSION_CODE: str = "SUPPLY_UNSUPPORTED_FILE_EXTENSION"

PG_POOL_PEAK_RUNTIME_CONNECTIONS: int = 58
PG_POOL_KEDA_SCALER_RESERVE: int = 3
PG_POOL_ADMIN_RESERVE: int = 3
PG_POOL_STEADY_STATE_TOTAL: int = 64
PG_POOL_USABLE_CEILING_B2S_V2: int = 78

PG_REVOCATION_PURGE_MIN_BATCH: int = 1
PG_REVOCATION_PURGE_MAX_BATCH: int = 50_000
SUPPLY_SANITIZED_ERROR_MAX_CHARS: int = 160
MAX_HYGIENE_RECORD_ITEMS: int = 64

_UUID_LOWER_RE: re.Pattern[str] = re.compile(
    r"\A[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\Z",
    re.ASCII,
)
_REPO_REL_PATH_RE: re.Pattern[str] = re.compile(
    r"\A[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)+\Z",
    re.ASCII,
)
_REASON_CODE_RE: re.Pattern[str] = re.compile(
    r"\A[A-Z][A-Z0-9_]{2,63}\Z",
    re.ASCII,
)
# Printable ASCII RFC 3986 excluding space, control chars, DEL, non-ASCII, and backslash `\` (SP-36 / SP-39)
_SAFE_URL_CHARS_RE: re.Pattern[str] = re.compile(
    r"\A[\x21-\x5b\x5d-\x7e]+\Z",
    re.ASCII,
)
# Strict RFC 1035 / RFC 1123 ASCII DNS hostname (labels 1..63 chars, alphanumeric boundaries, no `_`, `..`, `\`)
_DNS_HOSTNAME_RE: re.Pattern[str] = re.compile(
    r"\A[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+\Z",
    re.ASCII,
)
_FORBIDDEN_DROP_ZONE_PCT_RE: re.Pattern[str] = re.compile(
    r"%(?:2e|2f|5c|00|0a|0d|25)",
    re.IGNORECASE | re.ASCII,
)
_E = TypeVar("_E", bound=StrEnum)


# ---------------------------------------------------------------------------
# 2. Reachable Typed Domain Exceptions (SP-20)
# ---------------------------------------------------------------------------


class SupplyConnectorValidationError(ValueError):
    """Raised on malformed connector policy, pagination, or wire DTO payloads."""


class SharePointDownloadPolicyViolationError(PermissionError):
    """Raised whenever a SharePoint download or redirect hop violates SSRF/CDN policy."""

    def __init__(
        self,
        message: str,
        *,
        decision: SharePointDownloadDecisionStatus | None = None,
    ) -> None:
        super().__init__(message)
        if decision is None:
            resolved = SharePointDownloadDecisionStatus.REJECTED_UNTRUSTED_HOST_SUFFIX
        else:
            if not (
                isinstance(decision, SharePointDownloadDecisionStatus)
                and decision in ALL_SHAREPOINT_DECISION_STATUSES
            ):
                raise SupplyConnectorValidationError(
                    f"decision must be SharePointDownloadDecisionStatus; got {decision!r}"
                )
            resolved = decision
        self.decision: SharePointDownloadDecisionStatus = resolved


class DropZonePrefixEscapeError(PermissionError):
    """Raised whenever an Azure Blob Drop-Zone read attempts cross-prefix or path traversal escape."""


class LeaseHb04IntegrityViolationError(ValueError):
    """Raised when atomic LEASE-HB04 retirement prerequisites or zero-lease postconditions fail."""


class SupplyNonPdfDoorRoutingError(ValueError):
    """Raised on invalid Door D3 / non-PDF artifact classification inputs or contradictions."""


class PgRepoHygieneContractError(ValueError):
    """Raised on invalid PG16 repository hygiene, purge plan, or pool budget contract inputs."""


# ---------------------------------------------------------------------------
# 3. Canonical Ubiquitous Language StrEnums (0 Collisions, 0 Coordinate Warts)
# ---------------------------------------------------------------------------


class SupplyConnectorKindCanonical(StrEnum):
    """Canonical external discovery connector kinds aligned verbatim with sealed 006.sql:25 & ExternalConnectorKind."""

    AZURE_BLOB_DROP_ZONE_PREFIX = "AZURE_BLOB_DROP_ZONE_PREFIX"
    SHAREPOINT_GRAPH_SITE_DRIVE = "SHAREPOINT_GRAPH_SITE_DRIVE"


class SharePointDownloadDecisionStatus(StrEnum):
    """Deterministic per-hop URL policy verdict emitted by Ring-0 SharePoint validator."""

    ALLOWED_GRAPH_API_ORIGIN = "ALLOWED_GRAPH_API_ORIGIN"
    ALLOWED_CDN_HOP = "ALLOWED_CDN_HOP"
    REJECTED_NON_HTTPS = "REJECTED_NON_HTTPS"
    REJECTED_NON_443_PORT = "REJECTED_NON_443_PORT"
    REJECTED_USERINFO_PRESENT = "REJECTED_USERINFO_PRESENT"
    REJECTED_PRIVATE_OR_RESERVED_IP = "REJECTED_PRIVATE_OR_RESERVED_IP"
    REJECTED_INTERNAL_HOSTNAME = "REJECTED_INTERNAL_HOSTNAME"
    REJECTED_UNTRUSTED_HOST_SUFFIX = "REJECTED_UNTRUSTED_HOST_SUFFIX"
    REJECTED_MAX_REDIRECT_HOPS_EXCEEDED = "REJECTED_MAX_REDIRECT_HOPS_EXCEEDED"
    REJECTED_MAX_BYTES_EXCEEDED = "REJECTED_MAX_BYTES_EXCEEDED"


class SharePointErrorCategory(StrEnum):
    """Sanitized connector error taxonomy for DiscoveryPollRunReport.errors (0 raw str(exc))."""

    POLL_AUTH_FAILED = "POLL_AUTH_FAILED"
    POLL_RATE_LIMITED = "POLL_RATE_LIMITED"
    POLL_NETWORK_TIMEOUT = "POLL_NETWORK_TIMEOUT"
    POLL_UPSTREAM_HTTP_ERROR = "POLL_UPSTREAM_HTTP_ERROR"
    DOWNLOAD_POLICY_BLOCKED = "DOWNLOAD_POLICY_BLOCKED"
    DOWNLOAD_VERSION_CONFLICT = "DOWNLOAD_VERSION_CONFLICT"
    DOWNLOAD_NOT_FOUND = "DOWNLOAD_NOT_FOUND"
    DOWNLOAD_SIZE_LIMIT_EXCEEDED = "DOWNLOAD_SIZE_LIMIT_EXCEEDED"
    UNKNOWN_CONNECTOR_ERROR = "UNKNOWN_CONNECTOR_ERROR"


class SupplyNonPdfDoorKind(StrEnum):
    """Canonical Ubiquitous Language arrival door for catalog vs stationery intake routing."""

    WEB_WORKBENCH_CATALOG_DROP = "WEB_WORKBENCH_CATALOG_DROP"
    CLI_AUTHENTICATED_CATALOG_SEEDER = "CLI_AUTHENTICATED_CATALOG_SEEDER"
    EXTERNAL_CONNECTOR_DISCOVERY_DROP = "EXTERNAL_CONNECTOR_DISCOVERY_DROP"
    STATIONERY_STUDIO_TEMPLATE_ONLY = "STATIONERY_STUDIO_TEMPLATE_ONLY"


class SupplyNonPdfArtifactClassCanonical(StrEnum):
    """Six-way Supply artifact class aligned with migrations/062 (Q-SS-47 + Q-SS-56)."""

    CATALOG_OR_IOM_PDF = "CATALOG_OR_IOM_PDF"
    QA_STATUTORY_CERT_PDF = "QA_STATUTORY_CERT_PDF"
    CORPORATE_OUTPUT_TEMPLATE = "CORPORATE_OUTPUT_TEMPLATE"
    NORMATIVE_STANDARD_SEED = "NORMATIVE_STANDARD_SEED"
    CATALOG_SPREADSHEET_OR_DOC = "CATALOG_SPREADSHEET_OR_DOC"
    CAD_DRAWING_PACK = "CAD_DRAWING_PACK"


class LeaseHb04RetirementStepKind(StrEnum):
    """Four mandatory atomic steps required inside SW-0 to retire LEASE-HB04 cleanly."""

    CREATE_EXTERNAL_DISCOVERY_FAKE = "CREATE_EXTERNAL_DISCOVERY_FAKE"
    MIGRATE_HARNESS_AND_CA07_TESTS = "MIGRATE_HARNESS_AND_CA07_TESTS"
    STRIP_ADAPTER_MEM_VAULT_BRANCHES = "STRIP_ADAPTER_MEM_VAULT_BRANCHES"
    PRUNE_MANIFEST_LEASE_AND_RESERVATION = "PRUNE_MANIFEST_LEASE_AND_RESERVATION"


LEASE_HB04_REQUIRED_STEPS: frozenset[LeaseHb04RetirementStepKind] = frozenset(
    {
        LeaseHb04RetirementStepKind.CREATE_EXTERNAL_DISCOVERY_FAKE,
        LeaseHb04RetirementStepKind.MIGRATE_HARNESS_AND_CA07_TESTS,
        LeaseHb04RetirementStepKind.STRIP_ADAPTER_MEM_VAULT_BRANCHES,
        LeaseHb04RetirementStepKind.PRUNE_MANIFEST_LEASE_AND_RESERVATION,
    }
)


class PgRepoHygieneDefectKind(StrEnum):
    """Live PG16 repository defect classes closed under Q-SS-56 (SLM-58 / SLM-59)."""

    PHANTOM_SQL_COLUMN_42703 = "PHANTOM_SQL_COLUMN_42703"
    INVALID_CHECK_LITERAL_23514 = "INVALID_CHECK_LITERAL_23514"
    FORCE_RLS_UNSCOPED_PURGE_ZERO_ROWS = "FORCE_RLS_UNSCOPED_PURGE_ZERO_ROWS"
    MISSING_BLOB_TENANT_ID_GUARD = "MISSING_BLOB_TENANT_ID_GUARD"
    UNREGISTERED_POD_RAM_CACHE = "UNREGISTERED_POD_RAM_CACHE"
    NULLABLE_POOL_MODE_BRANCH = "NULLABLE_POOL_MODE_BRANCH"
    VERTICAL_LITERAL_IN_CORE_SQL = "VERTICAL_LITERAL_IN_CORE_SQL"
    PDF_ONLY_VAULT_FILTER_EXCLUSION = "PDF_ONLY_VAULT_FILTER_EXCLUSION"
    MONKEY_PATCH_LEGACY_ALIAS = "MONKEY_PATCH_LEGACY_ALIAS"
    SILENT_BROAD_EXCEPTION_SWALLOW = "SILENT_BROAD_EXCEPTION_SWALLOW"


class PgRepoPurgeStrategyKind(StrEnum):
    """Complementary FORCE-RLS-safe expired JWT revocation purge strategies (RULE-08)."""

    PER_TENANT_SCOPED_TX_LOOP = "PER_TENANT_SCOPED_TX_LOOP"
    BOUNDED_SECURITY_DEFINER_PURGE = "BOUNDED_SECURITY_DEFINER_PURGE"


ALL_SUPPLY_CONNECTOR_KINDS: frozenset[SupplyConnectorKindCanonical] = frozenset(
    SupplyConnectorKindCanonical
)
ALL_SHAREPOINT_DECISION_STATUSES: frozenset[SharePointDownloadDecisionStatus] = frozenset(
    SharePointDownloadDecisionStatus
)
ALL_SHAREPOINT_ERROR_CATEGORIES: frozenset[SharePointErrorCategory] = frozenset(
    SharePointErrorCategory
)
ALL_SUPPLY_NON_PDF_DOORS: frozenset[SupplyNonPdfDoorKind] = frozenset(SupplyNonPdfDoorKind)
ALL_SUPPLY_NON_PDF_ARTIFACT_CLASSES: frozenset[SupplyNonPdfArtifactClassCanonical] = frozenset(
    SupplyNonPdfArtifactClassCanonical
)
ALL_LEASE_HB04_STEPS: frozenset[LeaseHb04RetirementStepKind] = frozenset(
    LeaseHb04RetirementStepKind
)
ALL_PG_REPO_DEFECT_KINDS: frozenset[PgRepoHygieneDefectKind] = frozenset(
    PgRepoHygieneDefectKind
)
ALL_PG_REPO_PURGE_STRATEGIES: frozenset[PgRepoPurgeStrategyKind] = frozenset(
    PgRepoPurgeStrategyKind
)
SUPPLY_VAULT_CATALOG_ENUM_CLASSES: frozenset[SupplyNonPdfArtifactClassCanonical] = frozenset(
    {
        SupplyNonPdfArtifactClassCanonical.CATALOG_OR_IOM_PDF,
        SupplyNonPdfArtifactClassCanonical.QA_STATUTORY_CERT_PDF,
        SupplyNonPdfArtifactClassCanonical.CATALOG_SPREADSHEET_OR_DOC,
        SupplyNonPdfArtifactClassCanonical.CAD_DRAWING_PACK,
    }
)


# ---------------------------------------------------------------------------
# 4. Strict Validation Primitives (SP-08, SP-17, SP-24, SP-31, SP-35, SP-36)
# ---------------------------------------------------------------------------


def _require_strict_int(
    value: object,
    *,
    field: str,
    min_value: int,
    max_value: int = PG_BIGINT_MAX,
    error_cls: type[ValueError] = SupplyConnectorValidationError,
) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise error_cls(f"{field} must be a strict non-bool int; got {type(value).__name__}")
    if value < min_value or value > max_value:
        raise error_cls(f"{field}={value} out of bounds [{min_value}, {max_value}]")
    return value


def _require_strict_bool(
    value: object,
    *,
    field: str,
    error_cls: type[ValueError] = SupplyConnectorValidationError,
) -> bool:
    if not isinstance(value, bool):
        raise error_cls(f"{field} must be a strict bool; got {type(value).__name__}")
    return value


def _require_single_line_str(
    value: object,
    *,
    field: str,
    min_len: int,
    max_len: int,
    error_cls: type[ValueError] = SupplyConnectorValidationError,
) -> str:
    if not isinstance(value, str):
        raise error_cls(f"{field} must be str; got {type(value).__name__}")
    if "\r" in value or "\n" in value or "\x00" in value:
        raise error_cls(f"{field} must be single-line without CR/LF/NUL")
    if len(value) < min_len or len(value) > max_len:
        raise error_cls(f"{field} raw length {len(value)} outside [{min_len}, {max_len}]")
    if not value.strip():
        raise error_cls(f"{field} must contain non-whitespace characters")
    return value


def _require_regex_str(
    value: object,
    *,
    pattern: re.Pattern[str],
    field: str,
    error_cls: type[ValueError] = SupplyConnectorValidationError,
) -> str:
    if not isinstance(value, str):
        raise error_cls(f"{field} must be str; got {type(value).__name__}")
    if "\r" in value or "\n" in value:
        raise error_cls(f"{field} must not contain CR/LF")
    if pattern.fullmatch(value) is None:
        raise error_cls(f"{field} failed strict pattern validation")
    return value


def _coerce_strict_enum(
    value: object,
    enum_cls: type[_E],
    *,
    field: str,
    error_cls: type[ValueError] = SupplyConnectorValidationError,
) -> _E:
    if isinstance(value, enum_cls) and value in enum_cls:
        return value
    if isinstance(value, str):
        try:
            coerced = enum_cls(value)
        except ValueError as exc:
            raise error_cls(f"{field} has invalid {enum_cls.__name__} value {value!r}") from exc
        if isinstance(coerced, enum_cls) and coerced in enum_cls:
            return coerced
    raise error_cls(f"{field} must be {enum_cls.__name__} or str; got {type(value).__name__}")


def _require_repo_rel_path(
    value: object,
    *,
    field: str,
    error_cls: type[ValueError] = SupplyConnectorValidationError,
) -> str:
    path_s = _require_regex_str(
        value,
        pattern=_REPO_REL_PATH_RE,
        field=field,
        error_cls=error_cls,
    )
    segments = path_s.split("/")
    if any(seg in ("", ".", "..") for seg in segments):
        raise error_cls(f"{field} contains forbidden path traversal segment '.' or '..'")
    return path_s


def _is_allowed_sharepoint_cdn_host(host: str) -> bool:
    if not host or len(host) > 253 or _DNS_HOSTNAME_RE.fullmatch(host) is None:
        return False
    if host == "localhost" or any(
        host.endswith(sfx) for sfx in SHAREPOINT_BLOCKED_INTERNAL_SUFFIXES
    ):
        return False
    return any(
        host.endswith(sfx) and len(host) > len(sfx)
        for sfx in SHAREPOINT_ALLOWED_DOWNLOAD_HOST_SUFFIXES
        if sfx.startswith(".")
    )


def _assert_no_drop_zone_smuggling(
    raw: str,
    *,
    field_label: str,
) -> tuple[str, str, str]:
    if "\\" in raw or any(ord(ch) < 32 or ord(ch) == 127 for ch in raw):
        raise DropZonePrefixEscapeError(
            f"DROP_ZONE_{field_label}_BACKSLASH_OR_CTRL_FORBIDDEN: backslash or C0/DEL control byte rejected"
        )
    if _FORBIDDEN_DROP_ZONE_PCT_RE.search(raw) is not None:
        raise DropZonePrefixEscapeError(
            f"DROP_ZONE_{field_label}_PERCENT_ESCAPE_FORBIDDEN: encoded traversal/CR/LF/separator rejected"
        )
    d1 = _pure_percent_unquote_utf8(raw)
    d2 = _pure_percent_unquote_utf8(d1)
    for variant in (raw, d1, d2):
        if "\\" in variant or any(ord(ch) < 32 or ord(ch) == 127 for ch in variant):
            raise DropZonePrefixEscapeError(
                f"DROP_ZONE_{field_label}_DECODED_SMUGGLING_FORBIDDEN: decoded backslash or C0/DEL control byte rejected"
            )
        segs = variant.split("/")
        if any(seg in (".", "..") for seg in segs):
            raise DropZonePrefixEscapeError(
                f"DROP_ZONE_{field_label}_TRAVERSAL_FORBIDDEN: '.' or '..' segment rejected"
            )
    return raw, d1, d2


def _require_immutable_str_tuple(
    value: object,
    *,
    field: str,
    min_items: int,
    max_items: int,
    item_min_len: int = 1,
    item_max_len: int = 256,
    error_cls: type[ValueError] = SupplyConnectorValidationError,
) -> tuple[str, ...]:
    if not isinstance(value, tuple):
        raise error_cls(f"{field} must be an immutable tuple; got {type(value).__name__}")
    if len(value) < min_items or len(value) > max_items:
        raise error_cls(f"{field} length {len(value)} outside [{min_items}, {max_items}]")
    out: list[str] = []
    for idx, item in enumerate(value):
        out.append(
            _require_single_line_str(
                item,
                field=f"{field}[{idx}]",
                min_len=item_min_len,
                max_len=item_max_len,
                error_cls=error_cls,
            )
        )
    return tuple(out)


# ---------------------------------------------------------------------------
# 5. Deeply Immutable Frozen Value Contracts (DTO(**json) 3-Way Bijection)
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class SharePointDownloadHopPolicyRequestDto:
    """Single-hop SharePoint download policy validation request (0 pod-RAM cache)."""

    url: str
    hop_index: int
    declared_content_length_bytes: int | None
    strip_authorization_header: bool
    allow_graph_api_origin: bool

    def __post_init__(self) -> None:
        _require_single_line_str(self.url, field="url", min_len=8, max_len=2_048)
        _require_regex_str(self.url, pattern=_SAFE_URL_CHARS_RE, field="url")
        hop = _require_strict_int(
            self.hop_index,
            field="hop_index",
            min_value=0,
            max_value=SHAREPOINT_MAX_REDIRECT_HOPS,
        )
        if self.declared_content_length_bytes is not None:
            _require_strict_int(
                self.declared_content_length_bytes,
                field="declared_content_length_bytes",
                min_value=0,
                max_value=DIRECT_SAS_HARD_MAX_BYTES_CANONICAL,
            )
        strip_auth = _require_strict_bool(
            self.strip_authorization_header,
            field="strip_authorization_header",
        )
        allow_graph = _require_strict_bool(
            self.allow_graph_api_origin,
            field="allow_graph_api_origin",
        )
        # Bidirectional security invariant:
        #   - Redirect hops (hop_index > 0) MUST strip Authorization & forbid Graph origin.
        #   - Graph API origin (allow_graph_api_origin=True) is legal ONLY at hop 0 with Authorization intact.
        #   - Sending Authorization (strip_authorization_header=False) is legal ONLY at hop 0 to Graph origin.
        if hop > 0 and (not strip_auth or allow_graph):
            raise SupplyConnectorValidationError(
                "Redirect hops (hop_index > 0) require strip_authorization_header=True and allow_graph_api_origin=False"
            )
        if allow_graph and (hop != 0 or strip_auth):
            raise SupplyConnectorValidationError(
                "allow_graph_api_origin=True requires hop_index==0 and strip_authorization_header=False"
            )
        if not strip_auth and (hop != 0 or not allow_graph):
            raise SupplyConnectorValidationError(
                "strip_authorization_header=False requires hop_index==0 and allow_graph_api_origin=True"
            )


@dataclass(frozen=True, slots=True)
class SharePointDownloadHopVerdictDto:
    """Immutable verdict emitted by validate_sharepoint_download_url."""

    decision: SharePointDownloadDecisionStatus
    normalized_host: str
    hop_index: int
    strip_authorization_header: bool
    reason_code: str

    def __post_init__(self) -> None:
        dec = _coerce_strict_enum(
            self.decision,
            SharePointDownloadDecisionStatus,
            field="decision",
        )
        if not (isinstance(dec, SharePointDownloadDecisionStatus) and dec in ALL_SHAREPOINT_DECISION_STATUSES):
            raise SupplyConnectorValidationError(f"Unsupported decision status {dec!r}")
        object.__setattr__(self, "decision", dec)
        host = _require_single_line_str(self.normalized_host, field="normalized_host", min_len=3, max_len=253)
        hop = _require_strict_int(
            self.hop_index,
            field="hop_index",
            min_value=0,
            max_value=SHAREPOINT_MAX_REDIRECT_HOPS,
        )
        strip_auth = _require_strict_bool(self.strip_authorization_header, field="strip_authorization_header")
        _require_regex_str(self.reason_code, pattern=_REASON_CODE_RE, field="reason_code")
        # Fail-closed cross-field verdict invariants (Q56-R1-08 / SP-35)
        if dec is SharePointDownloadDecisionStatus.ALLOWED_GRAPH_API_ORIGIN:
            if hop != 0 or host != "graph.microsoft.com" or strip_auth:
                raise SupplyConnectorValidationError(
                    "ALLOWED_GRAPH_API_ORIGIN requires hop_index==0, normalized_host=='graph.microsoft.com', and strip_authorization_header=False"
                )
        elif dec is SharePointDownloadDecisionStatus.ALLOWED_CDN_HOP:
            if not strip_auth or not _is_allowed_sharepoint_cdn_host(host):
                raise SupplyConnectorValidationError(
                    "ALLOWED_CDN_HOP requires strip_authorization_header=True and an allowlisted RFC-1123 Microsoft CDN host"
                )
        elif isinstance(dec, SharePointDownloadDecisionStatus) and dec in ALL_SHAREPOINT_DECISION_STATUSES:
            if hop > 0 and not strip_auth:
                raise SupplyConnectorValidationError(
                    "Rejected redirect hops (hop_index > 0) must still enforce strip_authorization_header=True"
                )
        else:
            raise SupplyConnectorValidationError(f"Unhandled SharePointDownloadDecisionStatus {dec!r}")


@dataclass(frozen=True, slots=True)
class SharePointDeltaPaginationPolicyDto:
    """Bounded pagination, retry, timeout, and streaming envelope for SharePoint delta polling."""

    max_pages_per_poll: int = SHAREPOINT_DEFAULT_DELTA_MAX_PAGES
    max_retry_attempts: int = SHAREPOINT_MAX_RETRY_ATTEMPTS
    max_retry_after_seconds: int = SHAREPOINT_MAX_RETRY_AFTER_SECONDS
    connect_timeout_ms: int = SHAREPOINT_CONNECT_TIMEOUT_MS_DEFAULT
    read_timeout_ms: int = SHAREPOINT_READ_TIMEOUT_MS_DEFAULT
    stream_chunk_bytes: int = SHAREPOINT_STREAM_CHUNK_BYTES
    hard_max_bytes: int = DIRECT_SAS_HARD_MAX_BYTES_CANONICAL
    resume_via_next_link_on_page_cap: bool = True

    def __post_init__(self) -> None:
        _require_strict_int(
            self.max_pages_per_poll,
            field="max_pages_per_poll",
            min_value=1,
            max_value=SHAREPOINT_MAX_DELTA_PAGES_HARD_CAP,
        )
        _require_strict_int(
            self.max_retry_attempts,
            field="max_retry_attempts",
            min_value=1,
            max_value=SHAREPOINT_MAX_RETRY_ATTEMPTS,
        )
        _require_strict_int(
            self.max_retry_after_seconds,
            field="max_retry_after_seconds",
            min_value=1,
            max_value=SHAREPOINT_MAX_RETRY_AFTER_SECONDS,
        )
        _require_strict_int(
            self.connect_timeout_ms,
            field="connect_timeout_ms",
            min_value=SHAREPOINT_MIN_TIMEOUT_MS,
            max_value=SHAREPOINT_MAX_CONNECT_TIMEOUT_MS,
        )
        _require_strict_int(
            self.read_timeout_ms,
            field="read_timeout_ms",
            min_value=SHAREPOINT_MIN_TIMEOUT_MS,
            max_value=SHAREPOINT_MAX_READ_TIMEOUT_MS,
        )
        chunk_b = _require_strict_int(
            self.stream_chunk_bytes,
            field="stream_chunk_bytes",
            min_value=SHAREPOINT_MIN_STREAM_CHUNK_BYTES,
            max_value=SHAREPOINT_MAX_STREAM_CHUNK_BYTES,
        )
        hard_b = _require_strict_int(
            self.hard_max_bytes,
            field="hard_max_bytes",
            min_value=1,
            max_value=DIRECT_SAS_HARD_MAX_BYTES_CANONICAL,
        )
        if hard_b < chunk_b:
            raise SupplyConnectorValidationError(
                f"hard_max_bytes ({hard_b}) must be >= stream_chunk_bytes ({chunk_b})"
            )
        resume = _require_strict_bool(
            self.resume_via_next_link_on_page_cap,
            field="resume_via_next_link_on_page_cap",
        )
        if not resume:
            raise SupplyConnectorValidationError(
                "resume_via_next_link_on_page_cap must be True to forbid silent 25-page truncation"
            )


@dataclass(frozen=True, slots=True)
class DropZonePrefixConfinementRequestDto:
    """Validation input proving a Drop-Zone read stays strictly inside its connector prefix."""

    remote_scope_locator: str
    candidate_blob_name: str
    declared_byte_size: int
    expected_version_fingerprint: str

    def __post_init__(self) -> None:
        _require_single_line_str(
            self.remote_scope_locator,
            field="remote_scope_locator",
            min_len=1,
            max_len=512,
        )
        _require_single_line_str(
            self.candidate_blob_name,
            field="candidate_blob_name",
            min_len=1,
            max_len=1_024,
        )
        _require_strict_int(
            self.declared_byte_size,
            field="declared_byte_size",
            min_value=1,
            max_value=DIRECT_SAS_HARD_MAX_BYTES_CANONICAL,
        )
        _require_single_line_str(
            self.expected_version_fingerprint,
            field="expected_version_fingerprint",
            min_len=1,
            max_len=256,
        )


@dataclass(frozen=True, slots=True)
class DropZonePrefixConfinementVerdictDto:
    """Immutable confined container/prefix/blob tuple returned by validate_drop_zone_blob_confinement."""

    container_name: str
    normalized_prefix: str
    confined_blob_name: str
    max_allowed_bytes: int

    def __post_init__(self) -> None:
        cont = _require_single_line_str(self.container_name, field="container_name", min_len=3, max_len=63)
        pref = _require_single_line_str(self.normalized_prefix, field="normalized_prefix", min_len=1, max_len=512)
        blob = _require_single_line_str(self.confined_blob_name, field="confined_blob_name", min_len=2, max_len=1_024)
        _require_strict_int(
            self.max_allowed_bytes,
            field="max_allowed_bytes",
            min_value=1,
            max_value=DIRECT_SAS_HARD_MAX_BYTES_CANONICAL,
        )
        # Fail-closed direct-construction confinement invariants (Q56-R1-08)
        if cont != DROP_ZONE_CANONICAL_CONTAINER:
            raise DropZonePrefixEscapeError(
                f"DROP_ZONE_INVALID_CONTAINER: verdict container_name must equal {DROP_ZONE_CANONICAL_CONTAINER!r}"
            )
        if pref != pref.strip() or not pref.startswith(DROP_ZONE_CANONICAL_ROOT_PREFIX) or not pref.endswith("/"):
            raise DropZonePrefixEscapeError(
                f"DROP_ZONE_INVALID_PREFIX: verdict normalized_prefix {pref!r} must start with {DROP_ZONE_CANONICAL_ROOT_PREFIX!r} and end with '/'"
            )
        if blob != blob.strip() or blob.startswith("/"):
            raise DropZonePrefixEscapeError(
                "DROP_ZONE_BLOB_PATH_MALFORMED: verdict confined_blob_name must have no leading/trailing whitespace or leading '/'"
            )
        _, pref_d1, pref_d2 = _assert_no_drop_zone_smuggling(pref, field_label="VERDICT_PREFIX")
        if any(seg in ("", ".", "..") for seg in pref.rstrip("/").split("/")):
            raise DropZonePrefixEscapeError("DROP_ZONE_VERDICT_PREFIX_EMPTY_SEGMENT")
        raw_b, b_d1, b_d2 = _assert_no_drop_zone_smuggling(blob, field_label="VERDICT_BLOB")
        for b_var, p_var in ((raw_b, pref), (b_d1, pref_d1), (b_d2, pref_d2)):
            if any(seg in ("", ".", "..") for seg in b_var.split("/")):
                raise DropZonePrefixEscapeError("DROP_ZONE_VERDICT_BLOB_TRAVERSAL")
            if not b_var.startswith(p_var) or len(b_var) <= len(p_var):
                raise DropZonePrefixEscapeError(
                    f"DROP_ZONE_VERDICT_ESCAPE: blob {blob!r} escapes prefix {pref!r}"
                )


@dataclass(frozen=True, slots=True)
class SupplyNonPdfDoorRoutingRequestDto:
    """Pure Ring-0 input for Door D3 / Screen 5A multi-format catalog vs stationery classification."""

    door_kind: SupplyNonPdfDoorKind
    relative_path: str
    declared_byte_size: int
    is_stationery_template_path: bool
    explicit_artifact_class: SupplyNonPdfArtifactClassCanonical | None = None

    def __post_init__(self) -> None:
        door = _coerce_strict_enum(
            self.door_kind,
            SupplyNonPdfDoorKind,
            field="door_kind",
            error_cls=SupplyNonPdfDoorRoutingError,
        )
        if not (isinstance(door, SupplyNonPdfDoorKind) and door in ALL_SUPPLY_NON_PDF_DOORS):
            raise SupplyNonPdfDoorRoutingError(f"Unsupported door_kind {door!r}")
        object.__setattr__(self, "door_kind", door)
        _require_single_line_str(
            self.relative_path,
            field="relative_path",
            min_len=1,
            max_len=1_024,
            error_cls=SupplyNonPdfDoorRoutingError,
        )
        _require_strict_int(
            self.declared_byte_size,
            field="declared_byte_size",
            min_value=1,
            max_value=DIRECT_SAS_HARD_MAX_BYTES_CANONICAL,
            error_cls=SupplyNonPdfDoorRoutingError,
        )
        _require_strict_bool(
            self.is_stationery_template_path,
            field="is_stationery_template_path",
            error_cls=SupplyNonPdfDoorRoutingError,
        )
        if self.explicit_artifact_class is not None:
            cls_coerced = _coerce_strict_enum(
                self.explicit_artifact_class,
                SupplyNonPdfArtifactClassCanonical,
                field="explicit_artifact_class",
                error_cls=SupplyNonPdfDoorRoutingError,
            )
            if not (isinstance(cls_coerced, SupplyNonPdfArtifactClassCanonical) and cls_coerced in ALL_SUPPLY_NON_PDF_ARTIFACT_CLASSES):
                raise SupplyNonPdfDoorRoutingError(f"Unsupported explicit_artifact_class {cls_coerced!r}")
            object.__setattr__(self, "explicit_artifact_class", cls_coerced)


@dataclass(frozen=True, slots=True)
class SupplyNonPdfDoorRoutingDecisionDto:
    """Deterministic Door D3 / Screen 5A routing verdict preserving Stationery Studio single-door."""

    door_kind: SupplyNonPdfDoorKind
    resolved_artifact_class: SupplyNonPdfArtifactClassCanonical
    admitted_to_door: bool
    requires_stationery_studio_redirect: bool
    vault_browser_visible: bool
    rejection_code: str | None = None

    def __post_init__(self) -> None:
        door = _coerce_strict_enum(
            self.door_kind,
            SupplyNonPdfDoorKind,
            field="door_kind",
            error_cls=SupplyNonPdfDoorRoutingError,
        )
        if not (isinstance(door, SupplyNonPdfDoorKind) and door in ALL_SUPPLY_NON_PDF_DOORS):
            raise SupplyNonPdfDoorRoutingError(f"Unsupported door_kind {door!r}")
        art_cls = _coerce_strict_enum(
            self.resolved_artifact_class,
            SupplyNonPdfArtifactClassCanonical,
            field="resolved_artifact_class",
            error_cls=SupplyNonPdfDoorRoutingError,
        )
        if not (isinstance(art_cls, SupplyNonPdfArtifactClassCanonical) and art_cls in ALL_SUPPLY_NON_PDF_ARTIFACT_CLASSES):
            raise SupplyNonPdfDoorRoutingError(f"Unsupported resolved_artifact_class {art_cls!r}")
        object.__setattr__(self, "door_kind", door)
        object.__setattr__(self, "resolved_artifact_class", art_cls)
        admitted = _require_strict_bool(
            self.admitted_to_door,
            field="admitted_to_door",
            error_cls=SupplyNonPdfDoorRoutingError,
        )
        redirect = _require_strict_bool(
            self.requires_stationery_studio_redirect,
            field="requires_stationery_studio_redirect",
            error_cls=SupplyNonPdfDoorRoutingError,
        )
        visible = _require_strict_bool(
            self.vault_browser_visible,
            field="vault_browser_visible",
            error_cls=SupplyNonPdfDoorRoutingError,
        )
        if self.rejection_code is not None:
            _require_regex_str(
                self.rejection_code,
                pattern=_REASON_CODE_RE,
                field="rejection_code",
                error_cls=SupplyNonPdfDoorRoutingError,
            )
        # Bidirectional invariants matching Draft 2020-12 Schema 4.2 allOf 1:1 (SP-17 / SP-39)
        if admitted and self.rejection_code is not None:
            raise SupplyNonPdfDoorRoutingError(
                "admitted_to_door=True requires rejection_code=None"
            )
        if not admitted and self.rejection_code is None:
            raise SupplyNonPdfDoorRoutingError(
                "admitted_to_door=False requires a non-null rejection_code"
            )
        if redirect and (
            door is SupplyNonPdfDoorKind.STATIONERY_STUDIO_TEMPLATE_ONLY
            or art_cls is not SupplyNonPdfArtifactClassCanonical.CORPORATE_OUTPUT_TEMPLATE
            or admitted
            or self.rejection_code != SUPPLY_STATIONERY_REDIRECT_CODE
            or visible
        ):
            raise SupplyNonPdfDoorRoutingError(
                "requires_stationery_studio_redirect=True requires a non-stationery door, "
                "CORPORATE_OUTPUT_TEMPLATE, admitted_to_door=False, vault_browser_visible=False, "
                "and STATIONERY_SINGLE_DOOR_SCREEN_5B_ONLY"
            )
        if self.rejection_code == SUPPLY_STATIONERY_REDIRECT_CODE and not redirect:
            raise SupplyNonPdfDoorRoutingError(
                "rejection_code=STATIONERY_SINGLE_DOOR_SCREEN_5B_ONLY requires requires_stationery_studio_redirect=True"
            )
        if (
            art_cls is SupplyNonPdfArtifactClassCanonical.CORPORATE_OUTPUT_TEMPLATE
            and door is not SupplyNonPdfDoorKind.STATIONERY_STUDIO_TEMPLATE_ONLY
            and (admitted or not redirect or self.rejection_code != SUPPLY_STATIONERY_REDIRECT_CODE or visible)
        ):
            raise SupplyNonPdfDoorRoutingError(
                "CORPORATE_OUTPUT_TEMPLATE on non-stationery doors must reject with stationery redirect"
            )
        if (
            door is SupplyNonPdfDoorKind.STATIONERY_STUDIO_TEMPLATE_ONLY
            and art_cls is not SupplyNonPdfArtifactClassCanonical.CORPORATE_OUTPUT_TEMPLATE
            and (admitted or redirect or visible)
        ):
            raise SupplyNonPdfDoorRoutingError(
                "Non-stationery artifacts on STATIONERY_STUDIO_TEMPLATE_ONLY must be rejected with redirect=False and visible=False"
            )
        if not admitted and visible:
            raise SupplyNonPdfDoorRoutingError(
                "Rejected artifacts (admitted_to_door=False) cannot be vault_browser_visible=True"
            )
        if (
            admitted
            and isinstance(art_cls, SupplyNonPdfArtifactClassCanonical)
            and art_cls in SUPPLY_VAULT_CATALOG_ENUM_CLASSES
            and not visible
        ):
            raise SupplyNonPdfDoorRoutingError(
                "Admitted catalog/cert/spreadsheet/CAD artifacts must be vault_browser_visible=True"
            )
        if (
            art_cls not in SUPPLY_VAULT_CATALOG_ENUM_CLASSES
            and visible
        ):
            raise SupplyNonPdfDoorRoutingError(
                "Stationery templates and normative seeds must have vault_browser_visible=False"
            )


@dataclass(frozen=True, slots=True)
class LeaseHb04AtomicRetirementReceiptDto:
    """Immutable SW-0 attestation proving LEASE-HB04 retired atomically with 0 stale leases."""

    lease_id: str
    retired_adapter_path: str
    fake_module_path: str
    migrated_test_paths: tuple[str, ...]
    completed_steps: frozenset[LeaseHb04RetirementStepKind]
    remaining_manifest_leases_count: int
    mem_vault_refs_remaining: int
    reserved_hb04_path_pruned: bool

    def __post_init__(self) -> None:
        _require_single_line_str(
            self.lease_id,
            field="lease_id",
            min_len=8,
            max_len=80,
            error_cls=LeaseHb04IntegrityViolationError,
        )
        if self.lease_id != LEASE_HB04_RETIRED_ID:
            raise LeaseHb04IntegrityViolationError(
                f"lease_id must equal {LEASE_HB04_RETIRED_ID!r}; got {self.lease_id!r}"
            )
        retired_p = _require_repo_rel_path(
            self.retired_adapter_path,
            field="retired_adapter_path",
            error_cls=LeaseHb04IntegrityViolationError,
        )
        if retired_p != LEASE_HB04_RETIRED_ADAPTER_PATH:
            raise LeaseHb04IntegrityViolationError(
                f"retired_adapter_path must equal {LEASE_HB04_RETIRED_ADAPTER_PATH!r}; got {retired_p!r}"
            )
        fake_p = _require_repo_rel_path(
            self.fake_module_path,
            field="fake_module_path",
            error_cls=LeaseHb04IntegrityViolationError,
        )
        if fake_p != LEASE_HB04_FAKE_MODULE_PATH:
            raise LeaseHb04IntegrityViolationError(
                f"fake_module_path must equal {LEASE_HB04_FAKE_MODULE_PATH!r}; got {fake_p!r}"
            )
        migrated = _require_immutable_str_tuple(
            self.migrated_test_paths,
            field="migrated_test_paths",
            min_items=2,
            max_items=8,
            item_min_len=5,
            item_max_len=180,
            error_cls=LeaseHb04IntegrityViolationError,
        )
        for p in migrated:
            _require_repo_rel_path(
                p,
                field="migrated_test_paths[]",
                error_cls=LeaseHb04IntegrityViolationError,
            )
        if len(set(migrated)) != len(migrated):
            raise LeaseHb04IntegrityViolationError(
                "migrated_test_paths must not contain duplicate paths"
            )
        if not isinstance(self.completed_steps, frozenset):
            raise LeaseHb04IntegrityViolationError(
                f"completed_steps must be frozenset[LeaseHb04RetirementStepKind]; got {type(self.completed_steps).__name__}"
            )
        for st in self.completed_steps:
            if not (isinstance(st, LeaseHb04RetirementStepKind) and st in ALL_LEASE_HB04_STEPS):
                raise LeaseHb04IntegrityViolationError(
                    f"completed_steps contains non-LeaseHb04RetirementStepKind element: {st!r}"
                )
        _require_strict_int(
            self.remaining_manifest_leases_count,
            field="remaining_manifest_leases_count",
            min_value=0,
            max_value=64,
            error_cls=LeaseHb04IntegrityViolationError,
        )
        _require_strict_int(
            self.mem_vault_refs_remaining,
            field="mem_vault_refs_remaining",
            min_value=0,
            max_value=1_000,
            error_cls=LeaseHb04IntegrityViolationError,
        )
        _require_strict_bool(
            self.reserved_hb04_path_pruned,
            field="reserved_hb04_path_pruned",
            error_cls=LeaseHb04IntegrityViolationError,
        )


@dataclass(frozen=True, slots=True)
class PgRepoRevocationPurgePlanDto:
    """FORCE-RLS-compliant execution plan for expired auth_revoked_jwt_tokens reclamation."""

    strategy: PgRepoPurgeStrategyKind
    now_epoch_seconds: int
    target_tenant_id: str | None
    batch_limit_per_tenant: int
    requires_tenant_scoped_tx: bool
    audit_reason_code: str

    def __post_init__(self) -> None:
        strat = _coerce_strict_enum(
            self.strategy,
            PgRepoPurgeStrategyKind,
            field="strategy",
            error_cls=PgRepoHygieneContractError,
        )
        if not (isinstance(strat, PgRepoPurgeStrategyKind) and strat in ALL_PG_REPO_PURGE_STRATEGIES):
            raise PgRepoHygieneContractError(f"Unsupported purge strategy {strat!r}")
        object.__setattr__(self, "strategy", strat)
        _require_strict_int(
            self.now_epoch_seconds,
            field="now_epoch_seconds",
            min_value=1,
            max_value=PG_BIGINT_MAX,
            error_cls=PgRepoHygieneContractError,
        )
        if self.target_tenant_id is not None:
            _require_regex_str(
                self.target_tenant_id,
                pattern=_UUID_LOWER_RE,
                field="target_tenant_id",
                error_cls=PgRepoHygieneContractError,
            )
        _require_strict_int(
            self.batch_limit_per_tenant,
            field="batch_limit_per_tenant",
            min_value=PG_REVOCATION_PURGE_MIN_BATCH,
            max_value=PG_REVOCATION_PURGE_MAX_BATCH,
            error_cls=PgRepoHygieneContractError,
        )
        req_tx = _require_strict_bool(
            self.requires_tenant_scoped_tx,
            field="requires_tenant_scoped_tx",
            error_cls=PgRepoHygieneContractError,
        )
        _require_regex_str(
            self.audit_reason_code,
            pattern=_REASON_CODE_RE,
            field="audit_reason_code",
            error_cls=PgRepoHygieneContractError,
        )
        # Bidirectional FORCE-RLS safety invariants
        if strat is PgRepoPurgeStrategyKind.PER_TENANT_SCOPED_TX_LOOP and not req_tx:
            raise PgRepoHygieneContractError(
                "PER_TENANT_SCOPED_TX_LOOP requires requires_tenant_scoped_tx=True"
            )
        if strat is PgRepoPurgeStrategyKind.BOUNDED_SECURITY_DEFINER_PURGE and (
            req_tx or self.target_tenant_id is not None
        ):
            raise PgRepoHygieneContractError(
                "BOUNDED_SECURITY_DEFINER_PURGE requires target_tenant_id=None and requires_tenant_scoped_tx=False"
            )
        if self.target_tenant_id is not None and (
            strat is not PgRepoPurgeStrategyKind.PER_TENANT_SCOPED_TX_LOOP or not req_tx
        ):
            raise PgRepoHygieneContractError(
                "Single-tenant purge requires PER_TENANT_SCOPED_TX_LOOP and requires_tenant_scoped_tx=True"
            )


@dataclass(frozen=True, slots=True)
class PgRepoHygieneRemediationSpecDto:
    """Declarative audit ledger item binding one live PG16 repository defect to its closure invariant."""

    defect_kind: PgRepoHygieneDefectKind
    target_file_path: str
    sqlstate_or_invariant: str
    tenant_isolation_required: bool
    uses_read_only_tx: bool
    uses_savepoint: bool
    pool_guard_via_helper: bool
    remediation_summary: str

    def __post_init__(self) -> None:
        dk = _coerce_strict_enum(
            self.defect_kind,
            PgRepoHygieneDefectKind,
            field="defect_kind",
            error_cls=PgRepoHygieneContractError,
        )
        if not (isinstance(dk, PgRepoHygieneDefectKind) and dk in ALL_PG_REPO_DEFECT_KINDS):
            raise PgRepoHygieneContractError(f"Unsupported defect_kind {dk!r}")
        object.__setattr__(self, "defect_kind", dk)
        _require_repo_rel_path(
            self.target_file_path,
            field="target_file_path",
            error_cls=PgRepoHygieneContractError,
        )
        _require_single_line_str(
            self.sqlstate_or_invariant,
            field="sqlstate_or_invariant",
            min_len=3,
            max_len=64,
            error_cls=PgRepoHygieneContractError,
        )
        _require_strict_bool(
            self.tenant_isolation_required,
            field="tenant_isolation_required",
            error_cls=PgRepoHygieneContractError,
        )
        _require_strict_bool(
            self.uses_read_only_tx,
            field="uses_read_only_tx",
            error_cls=PgRepoHygieneContractError,
        )
        uses_sp = _require_strict_bool(
            self.uses_savepoint,
            field="uses_savepoint",
            error_cls=PgRepoHygieneContractError,
        )
        uses_helper = _require_strict_bool(
            self.pool_guard_via_helper,
            field="pool_guard_via_helper",
            error_cls=PgRepoHygieneContractError,
        )
        if uses_sp:
            raise PgRepoHygieneContractError(
                "SAVEPOINT privilege-error masking is strictly forbidden (INV-EP-05)"
            )
        if not uses_helper:
            raise PgRepoHygieneContractError(
                "Pool constructor validation must route through pg_pool.require_pg_pool helper (hb04)"
            )
        _require_single_line_str(
            self.remediation_summary,
            field="remediation_summary",
            min_len=8,
            max_len=320,
            error_cls=PgRepoHygieneContractError,
        )


@dataclass(frozen=True, slots=True)
class SupplyConnectorPollErrorSanitizedDto:
    """API-safe sanitized error entry for DiscoveryPollRunReport.errors (0 raw str(exc) leakage)."""

    connector_id: str
    error_category: SharePointErrorCategory
    http_status_code: int | None
    retry_after_seconds: int | None
    safe_message: str

    def __post_init__(self) -> None:
        _require_regex_str(
            self.connector_id,
            pattern=_UUID_LOWER_RE,
            field="connector_id",
        )
        cat = _coerce_strict_enum(
            self.error_category,
            SharePointErrorCategory,
            field="error_category",
        )
        if not (isinstance(cat, SharePointErrorCategory) and cat in ALL_SHAREPOINT_ERROR_CATEGORIES):
            raise SupplyConnectorValidationError(f"Unsupported error_category {cat!r}")
        object.__setattr__(self, "error_category", cat)
        if self.http_status_code is not None:
            _require_strict_int(
                self.http_status_code,
                field="http_status_code",
                min_value=100,
                max_value=599,
            )
        if self.retry_after_seconds is not None:
            _require_strict_int(
                self.retry_after_seconds,
                field="retry_after_seconds",
                min_value=0,
                max_value=SHAREPOINT_MAX_RETRY_AFTER_SECONDS,
            )
        msg = _require_single_line_str(
            self.safe_message,
            field="safe_message",
            min_len=4,
            max_len=SUPPLY_SANITIZED_ERROR_MAX_CHARS,
        )
        low_msg = msg.lower()
        for forbidden_tok in (
            "bearer ",
            "sig=",
            "http://",
            "https://",
            "traceback",
            "authorization:",
            "accountkey=",
            "accesskey=",
            "sharedaccesssignature=",
        ):
            if forbidden_tok in low_msg:
                raise SupplyConnectorValidationError(
                    f"safe_message contains forbidden sensitive token {forbidden_tok!r}"
                )


# ---------------------------------------------------------------------------
# 6. Pure Ring-0 Validators & Policy Evaluators (0 I/O, 0 Any, 0 Float)
# ---------------------------------------------------------------------------


def _is_forbidden_ip_address(ip_obj: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    """Returns True for every private, RFC1918, CGNAT, loopback, link-local, reserved, or mapped IP."""
    if isinstance(ip_obj, ipaddress.IPv6Address):
        mapped = ip_obj.ipv4_mapped
        if mapped is not None:
            return _is_forbidden_ip_address(mapped)
        return (
            ip_obj.is_private
            or ip_obj.is_loopback
            or ip_obj.is_link_local
            or ip_obj.is_reserved
            or ip_obj.is_multicast
            or ip_obj.is_unspecified
        )
    return (
        ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_link_local
        or ip_obj.is_reserved
        or ip_obj.is_multicast
        or ip_obj.is_unspecified
        or (ip_obj in _CGNAT_IPV4_NETWORK)
        or (ip_obj in _RFC1918_172_IPV4_NETWORK)
    )


def validate_sharepoint_download_url(
    request: SharePointDownloadHopPolicyRequestDto,
) -> SharePointDownloadHopVerdictDto:
    """Validates ONE SharePoint Graph API or redirect-hop CDN URL against strict SSRF & host policy."""
    if not isinstance(request, SharePointDownloadHopPolicyRequestDto):
        raise SupplyConnectorValidationError(
            "request must be SharePointDownloadHopPolicyRequestDto"
        )
    if request.hop_index > SHAREPOINT_MAX_REDIRECT_HOPS:
        raise SharePointDownloadPolicyViolationError(
            f"SHAREPOINT_MAX_REDIRECT_HOPS_EXCEEDED: hop {request.hop_index} > {SHAREPOINT_MAX_REDIRECT_HOPS}",
            decision=SharePointDownloadDecisionStatus.REJECTED_MAX_REDIRECT_HOPS_EXCEEDED,
        )
    if (
        request.declared_content_length_bytes is not None
        and request.declared_content_length_bytes > DIRECT_SAS_HARD_MAX_BYTES_CANONICAL
    ):
        raise SharePointDownloadPolicyViolationError(
            f"SHAREPOINT_MAX_BYTES_EXCEEDED: {request.declared_content_length_bytes} > {DIRECT_SAS_HARD_MAX_BYTES_CANONICAL}",
            decision=SharePointDownloadDecisionStatus.REJECTED_MAX_BYTES_EXCEEDED,
        )

    try:
        parsed = _pure_rfc3986_urlsplit(request.url)
    except ValueError as exc:
        raise SharePointDownloadPolicyViolationError(
            f"SHAREPOINT_URL_MALFORMED: invalid URL syntax on hop {request.hop_index}",
            decision=SharePointDownloadDecisionStatus.REJECTED_UNTRUSTED_HOST_SUFFIX,
        ) from exc

    if parsed.scheme.lower() != "https":
        raise SharePointDownloadPolicyViolationError(
            f"SHAREPOINT_URL_NON_HTTPS: scheme '{parsed.scheme}' rejected on hop {request.hop_index}",
            decision=SharePointDownloadDecisionStatus.REJECTED_NON_HTTPS,
        )
    if parsed.username is not None or parsed.password is not None or "@" in parsed.netloc:
        raise SharePointDownloadPolicyViolationError(
            f"SHAREPOINT_URL_USERINFO_FORBIDDEN: embedded credentials rejected on hop {request.hop_index}",
            decision=SharePointDownloadDecisionStatus.REJECTED_USERINFO_PRESENT,
        )
    if parsed.netloc.endswith(":"):
        raise SharePointDownloadPolicyViolationError(
            f"SHAREPOINT_URL_EMPTY_PORT: empty port separator rejected on hop {request.hop_index}",
            decision=SharePointDownloadDecisionStatus.REJECTED_NON_443_PORT,
        )
    try:
        parsed_port = parsed.port
    except ValueError as exc:
        raise SharePointDownloadPolicyViolationError(
            f"SHAREPOINT_URL_INVALID_PORT: malformed port on hop {request.hop_index}",
            decision=SharePointDownloadDecisionStatus.REJECTED_NON_443_PORT,
        ) from exc
    if parsed_port is not None and parsed_port != SHAREPOINT_ALLOWED_HTTPS_PORT:
        raise SharePointDownloadPolicyViolationError(
            f"SHAREPOINT_URL_NON_443_PORT: port {parsed_port} rejected on hop {request.hop_index}",
            decision=SharePointDownloadDecisionStatus.REJECTED_NON_443_PORT,
        )
    if parsed.fragment:
        raise SharePointDownloadPolicyViolationError(
            f"SHAREPOINT_URL_FRAGMENT_FORBIDDEN: fragment rejected on hop {request.hop_index}",
            decision=SharePointDownloadDecisionStatus.REJECTED_UNTRUSTED_HOST_SUFFIX,
        )
    if not parsed.path or not parsed.path.startswith("/"):
        raise SharePointDownloadPolicyViolationError(
            f"SHAREPOINT_URL_EMPTY_PATH: non-empty '/' resource path required on hop {request.hop_index}",
            decision=SharePointDownloadDecisionStatus.REJECTED_UNTRUSTED_HOST_SUFFIX,
        )

    raw_host = (parsed.hostname or "").strip().lower()
    if not raw_host or raw_host.endswith(".."):
        raise SharePointDownloadPolicyViolationError(
            f"SHAREPOINT_URL_EMPTY_OR_MALFORMED_HOST: malformed hostname on hop {request.hop_index}",
            decision=SharePointDownloadDecisionStatus.REJECTED_UNTRUSTED_HOST_SUFFIX,
        )
    host = raw_host[:-1] if raw_host.endswith(".") else raw_host
    if not host:
        raise SharePointDownloadPolicyViolationError(
            f"SHAREPOINT_URL_EMPTY_HOST: empty hostname on hop {request.hop_index}",
            decision=SharePointDownloadDecisionStatus.REJECTED_UNTRUSTED_HOST_SUFFIX,
        )

    # Reject ALL raw IP literals (and classify private/CGNAT/loopback/link-local/IPv6/mapped explicitly).
    try:
        ip_obj = ipaddress.ip_address(host)
    except ValueError:
        ip_obj = None
    if ip_obj is not None:
        if _is_forbidden_ip_address(ip_obj):
            raise SharePointDownloadPolicyViolationError(
                f"SHAREPOINT_URL_FORBIDDEN_IP_LITERAL: private/reserved IP '{host}' blocked on hop {request.hop_index}",
                decision=SharePointDownloadDecisionStatus.REJECTED_PRIVATE_OR_RESERVED_IP,
            )
        raise SharePointDownloadPolicyViolationError(
            f"SHAREPOINT_URL_RAW_IP_FORBIDDEN: raw IP literal '{host}' outside Microsoft DNS allowlist",
            decision=SharePointDownloadDecisionStatus.REJECTED_UNTRUSTED_HOST_SUFFIX,
        )

    if host == "localhost" or any(
        host.endswith(sfx) for sfx in SHAREPOINT_BLOCKED_INTERNAL_SUFFIXES
    ):
        raise SharePointDownloadPolicyViolationError(
            f"SHAREPOINT_URL_INTERNAL_HOST_BLOCKED: '{host}' rejected on hop {request.hop_index}",
            decision=SharePointDownloadDecisionStatus.REJECTED_INTERNAL_HOSTNAME,
        )

    if len(host) > 253 or _DNS_HOSTNAME_RE.fullmatch(host) is None:
        raise SharePointDownloadPolicyViolationError(
            f"SHAREPOINT_URL_INVALID_DNS_HOSTNAME: '{host}' failed strict RFC 1035/1123 ASCII DNS validation",
            decision=SharePointDownloadDecisionStatus.REJECTED_UNTRUSTED_HOST_SUFFIX,
        )

    if host == "graph.microsoft.com":
        if request.hop_index != 0 or not request.allow_graph_api_origin:
            raise SharePointDownloadPolicyViolationError(
                "SHAREPOINT_REDIRECT_TO_GRAPH_ORIGIN_FORBIDDEN: redirect hop may not target graph.microsoft.com",
                decision=SharePointDownloadDecisionStatus.REJECTED_UNTRUSTED_HOST_SUFFIX,
            )
        return SharePointDownloadHopVerdictDto(
            decision=SharePointDownloadDecisionStatus.ALLOWED_GRAPH_API_ORIGIN,
            normalized_host=host,
            hop_index=request.hop_index,
            strip_authorization_header=False,
            reason_code="GRAPH_API_ORIGIN_VERIFIED",
        )

    if not _is_allowed_sharepoint_cdn_host(host):
        raise SharePointDownloadPolicyViolationError(
            f"SHAREPOINT_URL_HOST_NOT_ALLOWLISTED: '{host}' is outside Microsoft SharePoint/OneDrive CDN allowlist",
            decision=SharePointDownloadDecisionStatus.REJECTED_UNTRUSTED_HOST_SUFFIX,
        )

    if not request.strip_authorization_header:
        raise SharePointDownloadPolicyViolationError(
            "SHAREPOINT_CDN_HOP_MUST_STRIP_AUTHORIZATION: Bearer token may never be forwarded to CDN host",
            decision=SharePointDownloadDecisionStatus.REJECTED_UNTRUSTED_HOST_SUFFIX,
        )

    return SharePointDownloadHopVerdictDto(
        decision=SharePointDownloadDecisionStatus.ALLOWED_CDN_HOP,
        normalized_host=host,
        hop_index=request.hop_index,
        strip_authorization_header=True,
        reason_code="MICROSOFT_CDN_HOST_VERIFIED",
    )


def validate_drop_zone_blob_confinement(
    request: DropZonePrefixConfinementRequestDto,
) -> DropZonePrefixConfinementVerdictDto:
    """Enforces strict container + prefix confinement & zero raw/percent-encoded traversal for Azure Blob Drop-Zone reads."""
    if not isinstance(request, DropZonePrefixConfinementRequestDto):
        raise SupplyConnectorValidationError(
            "request must be DropZonePrefixConfinementRequestDto"
        )

    raw_loc = request.remote_scope_locator.strip()
    _assert_no_drop_zone_smuggling(raw_loc, field_label="LOCATOR")
    cleaned_loc = raw_loc.lstrip("/")
    loc_body = cleaned_loc.rstrip("/")
    if not loc_body or any(seg in ("", ".", "..") for seg in loc_body.split("/")):
        raise DropZonePrefixEscapeError(
            "DROP_ZONE_LOCATOR_TRAVERSAL_FORBIDDEN: empty, '.', or '..' segment rejected"
        )
    parts = cleaned_loc.split("/", 1)
    first = parts[0]
    if first == DROP_ZONE_CANONICAL_CONTAINER:
        container_name = DROP_ZONE_CANONICAL_CONTAINER
        prefix = parts[1].lstrip("/") if len(parts) > 1 else ""
    elif first == "drop-zone":
        container_name = DROP_ZONE_CANONICAL_CONTAINER
        prefix = cleaned_loc
    else:
        raise DropZonePrefixEscapeError(
            f"DROP_ZONE_INVALID_CONTAINER: locator must live under '{DROP_ZONE_CANONICAL_CONTAINER}/{DROP_ZONE_CANONICAL_ROOT_PREFIX}'"
        )

    if prefix and not prefix.endswith("/"):
        prefix = f"{prefix}/"
    if not prefix.startswith(DROP_ZONE_CANONICAL_ROOT_PREFIX):
        raise DropZonePrefixEscapeError(
            f"DROP_ZONE_INVALID_PREFIX: prefix '{prefix}' must start with '{DROP_ZONE_CANONICAL_ROOT_PREFIX}'"
        )
    if any(seg in ("", ".", "..") for seg in prefix.rstrip("/").split("/")):
        raise DropZonePrefixEscapeError(
            "DROP_ZONE_PREFIX_EMPTY_SEGMENT_FORBIDDEN: double slash or traversal rejected"
        )
    _, prefix_d1, prefix_d2 = _assert_no_drop_zone_smuggling(prefix, field_label="PREFIX")

    blob_name = request.candidate_blob_name
    if blob_name != blob_name.strip():
        raise DropZonePrefixEscapeError(
            "DROP_ZONE_BLOB_WHITESPACE_FORBIDDEN: leading or trailing whitespace rejected"
        )
    if blob_name.startswith("/"):
        raise DropZonePrefixEscapeError(
            "DROP_ZONE_BLOB_PATH_MALFORMED: leading slash rejected"
        )
    raw_b, b_d1, b_d2 = _assert_no_drop_zone_smuggling(blob_name, field_label="BLOB")
    for b_var, p_var in ((raw_b, prefix), (b_d1, prefix_d1), (b_d2, prefix_d2)):
        if b_var.startswith("/"):
            raise DropZonePrefixEscapeError(
                "DROP_ZONE_BLOB_PATH_MALFORMED: decoded leading slash rejected"
            )
        if any(seg in ("", ".", "..") for seg in b_var.split("/")):
            raise DropZonePrefixEscapeError(
                "DROP_ZONE_BLOB_TRAVERSAL_FORBIDDEN: empty, '.', or '..' segment rejected"
            )
        if not b_var.startswith(p_var) or len(b_var) <= len(p_var):
            raise DropZonePrefixEscapeError(
                f"DROP_ZONE_CROSS_PREFIX_ESCAPE: blob '{blob_name}' escapes connector prefix '{prefix}'"
            )

    return DropZonePrefixConfinementVerdictDto(
        container_name=container_name,
        normalized_prefix=prefix,
        confined_blob_name=blob_name,
        max_allowed_bytes=DIRECT_SAS_HARD_MAX_BYTES_CANONICAL,
    )


def classify_supply_non_pdf_door_route(
    request: SupplyNonPdfDoorRoutingRequestDto,
) -> SupplyNonPdfDoorRoutingDecisionDto:
    """Classifies PDF, .xlsx, .docx, .html, .dxf, and .json artifacts across Supply doors enforcing bidirectional Screen 5B single-door."""
    if not isinstance(request, SupplyNonPdfDoorRoutingRequestDto):
        raise SupplyNonPdfDoorRoutingError(
            "request must be SupplyNonPdfDoorRoutingRequestDto"
        )
    if not (isinstance(request.door_kind, SupplyNonPdfDoorKind) and request.door_kind in ALL_SUPPLY_NON_PDF_DOORS):
        raise SupplyNonPdfDoorRoutingError(f"Unsupported door_kind {request.door_kind!r}")

    norm_path = request.relative_path.strip().replace("\\", "/")
    path_segments = norm_path.lstrip("/").lower().split("/")
    if any(seg in (".", "..") for seg in path_segments) or not path_segments[-1]:
        raise SupplyNonPdfDoorRoutingError(
            "SUPPLY_RELATIVE_PATH_TRAVERSAL_FORBIDDEN: relative_path must not contain '.', '..', or empty filename"
        )
    low_path = norm_path.lower()
    basename = path_segments[-1]
    dot_idx = basename.rfind(".")
    suffix = basename[dot_idx:] if dot_idx > 0 else ""

    if suffix not in SUPPLY_DOOR_D3_ADMITTED_EXTENSIONS:
        fallback_cls = (
            SupplyNonPdfArtifactClassCanonical.CORPORATE_OUTPUT_TEMPLATE
            if request.door_kind is SupplyNonPdfDoorKind.STATIONERY_STUDIO_TEMPLATE_ONLY
            else SupplyNonPdfArtifactClassCanonical.CATALOG_OR_IOM_PDF
        )
        return SupplyNonPdfDoorRoutingDecisionDto(
            door_kind=request.door_kind,
            resolved_artifact_class=fallback_cls,
            admitted_to_door=False,
            requires_stationery_studio_redirect=False,
            vault_browser_visible=False,
            rejection_code=SUPPLY_UNSUPPORTED_EXTENSION_CODE,
        )

    dir_segments = path_segments[:-1]
    is_stationery_hint = (
        request.explicit_artifact_class is SupplyNonPdfArtifactClassCanonical.CORPORATE_OUTPUT_TEMPLATE
        or request.is_stationery_template_path
        or any(seg in ("04_output_templates", "templates") for seg in dir_segments)
    )
    if is_stationery_hint:
        if request.door_kind is SupplyNonPdfDoorKind.STATIONERY_STUDIO_TEMPLATE_ONLY:
            return SupplyNonPdfDoorRoutingDecisionDto(
                door_kind=request.door_kind,
                resolved_artifact_class=SupplyNonPdfArtifactClassCanonical.CORPORATE_OUTPUT_TEMPLATE,
                admitted_to_door=True,
                requires_stationery_studio_redirect=False,
                vault_browser_visible=False,
                rejection_code=None,
            )
        return SupplyNonPdfDoorRoutingDecisionDto(
            door_kind=request.door_kind,
            resolved_artifact_class=SupplyNonPdfArtifactClassCanonical.CORPORATE_OUTPUT_TEMPLATE,
            admitted_to_door=False,
            requires_stationery_studio_redirect=True,
            vault_browser_visible=False,
            rejection_code=SUPPLY_STATIONERY_REDIRECT_CODE,
        )

    if request.explicit_artifact_class is not None:
        if not (
            isinstance(request.explicit_artifact_class, SupplyNonPdfArtifactClassCanonical)
            and request.explicit_artifact_class in ALL_SUPPLY_NON_PDF_ARTIFACT_CLASSES
        ):
            raise SupplyNonPdfDoorRoutingError(
                f"Unsupported explicit_artifact_class {request.explicit_artifact_class!r}"
            )
        resolved = request.explicit_artifact_class
    elif suffix in SUPPLY_CAD_DRAWING_EXTENSIONS:
        resolved = SupplyNonPdfArtifactClassCanonical.CAD_DRAWING_PACK
    elif suffix in SUPPLY_NON_PDF_CATALOG_EXTENSIONS:
        resolved = SupplyNonPdfArtifactClassCanonical.CATALOG_SPREADSHEET_OR_DOC
    elif suffix == ".json" and ("normative" in low_path or "seed" in low_path):
        resolved = SupplyNonPdfArtifactClassCanonical.NORMATIVE_STANDARD_SEED
    elif suffix == ".json":
        return SupplyNonPdfDoorRoutingDecisionDto(
            door_kind=request.door_kind,
            resolved_artifact_class=SupplyNonPdfArtifactClassCanonical.NORMATIVE_STANDARD_SEED,
            admitted_to_door=False,
            requires_stationery_studio_redirect=False,
            vault_browser_visible=False,
            rejection_code="JSON_REQUIRES_NORMATIVE_SEED_SCOPE",
        )
    elif any(tok in low_path for tok in SUPPLY_STATUTORY_CERT_PATH_MARKERS):
        resolved = SupplyNonPdfArtifactClassCanonical.QA_STATUTORY_CERT_PDF
    elif suffix == ".pdf":
        resolved = SupplyNonPdfArtifactClassCanonical.CATALOG_OR_IOM_PDF
    else:
        raise SupplyNonPdfDoorRoutingError(f"Unhandled admitted suffix {suffix!r}")

    # Reverse single-door enforcement: Stationery Studio NEVER admits non-stationery catalog/CAD/cert/seed files (Q56-R1-05)
    if request.door_kind is SupplyNonPdfDoorKind.STATIONERY_STUDIO_TEMPLATE_ONLY:
        return SupplyNonPdfDoorRoutingDecisionDto(
            door_kind=request.door_kind,
            resolved_artifact_class=resolved,
            admitted_to_door=False,
            requires_stationery_studio_redirect=False,
            vault_browser_visible=False,
            rejection_code=SUPPLY_CATALOG_DOOR_REQUIRED_CODE,
        )

    return SupplyNonPdfDoorRoutingDecisionDto(
        door_kind=request.door_kind,
        resolved_artifact_class=resolved,
        admitted_to_door=True,
        requires_stationery_studio_redirect=False,
        vault_browser_visible=(resolved in SUPPLY_VAULT_CATALOG_ENUM_CLASSES),
        rejection_code=None,
    )


def sanitize_connector_error_summary(
    *,
    connector_id: str,
    error_category: SharePointErrorCategory,
    http_status_code: int | None = None,
    retry_after_seconds: int | None = None,
) -> SupplyConnectorPollErrorSanitizedDto:
    """Produces a deterministic, credential-free API error record for DiscoveryPollRunReport.errors."""
    cat = _coerce_strict_enum(
        error_category,
        SharePointErrorCategory,
        field="error_category",
    )
    capped_retry: int | None = None
    if retry_after_seconds is not None:
        raw_retry = _require_strict_int(
            retry_after_seconds,
            field="retry_after_seconds",
            min_value=0,
            max_value=3_600,
        )
        capped_retry = min(raw_retry, SHAREPOINT_MAX_RETRY_AFTER_SECONDS)

    parts = [f"CONNECTOR_ERR:{cat.value}"]
    if http_status_code is not None:
        code = _require_strict_int(
            http_status_code,
            field="http_status_code",
            min_value=100,
            max_value=599,
        )
        parts.append(f"status={code}")
    else:
        code = None
    if capped_retry is not None:
        parts.append(f"retry_after_s={capped_retry}")
    safe_msg = " ".join(parts)

    return SupplyConnectorPollErrorSanitizedDto(
        connector_id=connector_id,
        error_category=cat,
        http_status_code=code,
        retry_after_seconds=capped_retry,
        safe_message=safe_msg,
    )


def verify_lease_hb04_atomic_retirement(
    receipt: LeaseHb04AtomicRetirementReceiptDto,
) -> bool:
    """Fail-closed verifier proving all 4 atomic SW-0 retirement steps completed with 0 stale leases."""
    if not isinstance(receipt, LeaseHb04AtomicRetirementReceiptDto):
        raise LeaseHb04IntegrityViolationError(
            "receipt must be LeaseHb04AtomicRetirementReceiptDto"
        )
    missing_steps = LEASE_HB04_REQUIRED_STEPS - receipt.completed_steps
    if missing_steps:
        names = ", ".join(sorted(s.value for s in missing_steps))
        raise LeaseHb04IntegrityViolationError(
            f"LEASE_HB04_INCOMPLETE_RETIREMENT: missing atomic SW-0 steps: {names}"
        )
    missing_callers = LEASE_HB04_REQUIRED_MIGRATED_TEST_PATHS - set(receipt.migrated_test_paths)
    if missing_callers:
        names = ", ".join(sorted(missing_callers))
        raise LeaseHb04IntegrityViolationError(
            f"LEASE_HB04_MISSING_MIGRATED_CALLERS: required test callers not migrated: {names}"
        )
    if receipt.remaining_manifest_leases_count != 0:
        raise LeaseHb04IntegrityViolationError(
            f"LEASE_HB04_STALE_MANIFEST_LEASE: remaining_manifest_leases_count={receipt.remaining_manifest_leases_count}"
        )
    if receipt.mem_vault_refs_remaining != 0:
        raise LeaseHb04IntegrityViolationError(
            f"LEASE_HB04_RESIDUAL_MEM_VAULT: mem_vault_refs_remaining={receipt.mem_vault_refs_remaining}"
        )
    if not receipt.reserved_hb04_path_pruned:
        raise LeaseHb04IntegrityViolationError(
            "LEASE_HB04_RESERVATION_NOT_PRUNED: demand_naming_and_poset_contracts.py:71 still lists connector path"
        )
    return True


def verify_pg_pool_budget_headroom(
    *,
    runtime_peak: int = PG_POOL_PEAK_RUNTIME_CONNECTIONS,
    keda_reserve: int = PG_POOL_KEDA_SCALER_RESERVE,
    admin_reserve: int = PG_POOL_ADMIN_RESERVE,
    usable_ceiling: int = PG_POOL_USABLE_CEILING_B2S_V2,
) -> int:
    """Verifies PG16 steady-state connection budget (58 + 3 + 3 = 64 <= 78) and returns exact headroom."""
    r = _require_strict_int(
        runtime_peak,
        field="runtime_peak",
        min_value=1,
        max_value=1_000,
        error_cls=PgRepoHygieneContractError,
    )
    k = _require_strict_int(
        keda_reserve,
        field="keda_reserve",
        min_value=0,
        max_value=100,
        error_cls=PgRepoHygieneContractError,
    )
    a = _require_strict_int(
        admin_reserve,
        field="admin_reserve",
        min_value=0,
        max_value=100,
        error_cls=PgRepoHygieneContractError,
    )
    ceil = _require_strict_int(
        usable_ceiling,
        field="usable_ceiling",
        min_value=1,
        max_value=2_000,
        error_cls=PgRepoHygieneContractError,
    )
    total = r + k + a
    if total > ceil:
        raise PgRepoHygieneContractError(
            f"PG_POOL_CEILING_EXCEEDED: {r} + {k} + {a} = {total} > usable ceiling {ceil}"
        )
    return ceil - total


__all__: tuple[str, ...] = (
    "ALL_LEASE_HB04_STEPS",
    "ALL_PG_REPO_DEFECT_KINDS",
    "ALL_PG_REPO_PURGE_STRATEGIES",
    "ALL_SHAREPOINT_DECISION_STATUSES",
    "ALL_SHAREPOINT_ERROR_CATEGORIES",
    "ALL_SUPPLY_CONNECTOR_KINDS",
    "ALL_SUPPLY_NON_PDF_ARTIFACT_CLASSES",
    "ALL_SUPPLY_NON_PDF_DOORS",
    "DIRECT_SAS_HARD_MAX_BYTES_CANONICAL",
    "DROP_ZONE_CANONICAL_CONTAINER",
    "DROP_ZONE_CANONICAL_ROOT_PREFIX",
    "DropZonePrefixConfinementRequestDto",
    "DropZonePrefixConfinementVerdictDto",
    "DropZonePrefixEscapeError",
    "LEASE_HB04_FAKE_MODULE_PATH",
    "LEASE_HB04_REQUIRED_MIGRATED_TEST_PATHS",
    "LEASE_HB04_REQUIRED_STEPS",
    "LEASE_HB04_RETIRED_ADAPTER_PATH",
    "LEASE_HB04_RETIRED_ID",
    "LeaseHb04AtomicRetirementReceiptDto",
    "LeaseHb04IntegrityViolationError",
    "LeaseHb04RetirementStepKind",
    "MAX_HYGIENE_RECORD_ITEMS",
    "PG_BIGINT_MAX",
    "PG_POOL_ADMIN_RESERVE",
    "PG_POOL_KEDA_SCALER_RESERVE",
    "PG_POOL_PEAK_RUNTIME_CONNECTIONS",
    "PG_POOL_STEADY_STATE_TOTAL",
    "PG_POOL_USABLE_CEILING_B2S_V2",
    "PG_REVOCATION_PURGE_MAX_BATCH",
    "PG_REVOCATION_PURGE_MIN_BATCH",
    "PgRepoHygieneContractError",
    "PgRepoHygieneDefectKind",
    "PgRepoHygieneRemediationSpecDto",
    "PgRepoPurgeStrategyKind",
    "PgRepoRevocationPurgePlanDto",
    "SHAREPOINT_ALLOWED_DOWNLOAD_HOST_SUFFIXES",
    "SHAREPOINT_ALLOWED_HTTPS_PORT",
    "SHAREPOINT_BLOCKED_INTERNAL_SUFFIXES",
    "SHAREPOINT_CONNECT_TIMEOUT_MS_DEFAULT",
    "SHAREPOINT_DEFAULT_DELTA_MAX_PAGES",
    "SHAREPOINT_MAX_CONNECT_TIMEOUT_MS",
    "SHAREPOINT_MAX_DELTA_PAGES_HARD_CAP",
    "SHAREPOINT_MAX_READ_TIMEOUT_MS",
    "SHAREPOINT_MAX_REDIRECT_HOPS",
    "SHAREPOINT_MAX_RETRY_AFTER_SECONDS",
    "SHAREPOINT_MAX_RETRY_ATTEMPTS",
    "SHAREPOINT_MAX_STREAM_CHUNK_BYTES",
    "SHAREPOINT_MIN_STREAM_CHUNK_BYTES",
    "SHAREPOINT_MIN_TIMEOUT_MS",
    "SHAREPOINT_READ_TIMEOUT_MS_DEFAULT",
    "SHAREPOINT_STREAM_CHUNK_BYTES",
    "SUPPLY_CAD_DRAWING_EXTENSIONS",
    "SUPPLY_CATALOG_DOOR_REQUIRED_CODE",
    "SUPPLY_DOOR_D3_ADMITTED_EXTENSIONS",
    "SUPPLY_NON_PDF_CATALOG_EXTENSIONS",
    "SUPPLY_SANITIZED_ERROR_MAX_CHARS",
    "SUPPLY_STATIONERY_PATH_MARKERS",
    "SUPPLY_STATIONERY_REDIRECT_CODE",
    "SUPPLY_STATUTORY_CERT_PATH_MARKERS",
    "SUPPLY_UNSUPPORTED_EXTENSION_CODE",
    "SUPPLY_VAULT_CATALOG_ARTIFACT_CLASSES",
    "SUPPLY_VAULT_CATALOG_ENUM_CLASSES",
    "SharePointDeltaPaginationPolicyDto",
    "SharePointDownloadDecisionStatus",
    "SharePointDownloadHopPolicyRequestDto",
    "SharePointDownloadHopVerdictDto",
    "SharePointDownloadPolicyViolationError",
    "SharePointErrorCategory",
    "SupplyConnectorKindCanonical",
    "SupplyConnectorPollErrorSanitizedDto",
    "SupplyConnectorValidationError",
    "SupplyNonPdfArtifactClassCanonical",
    "SupplyNonPdfDoorKind",
    "SupplyNonPdfDoorRoutingDecisionDto",
    "SupplyNonPdfDoorRoutingError",
    "SupplyNonPdfDoorRoutingRequestDto",
    "classify_supply_non_pdf_door_route",
    "sanitize_connector_error_summary",
    "validate_drop_zone_blob_confinement",
    "validate_sharepoint_download_url",
    "verify_lease_hb04_atomic_retirement",
    "verify_pg_pool_budget_headroom",
)

"""Ring 0 Shared Kernel Inbound JWT Revocation Failure Policy & Binary Stream Contracts (`Q-DS-50`).

Pure Python stdlib frozen value objects and helpers (`0` upward imports, `0` floats, `0` `Any`, `0` math).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class RevocationFailurePolicyKind(StrEnum):
    """Explicit failure policy when TokenRevocationRepositoryPort (058) is unreachable."""

    FAIL_CLOSED_HTTP_503 = "FAIL_CLOSED_HTTP_503"
    FAIL_OPEN_READ_ONLY_NON_SENSITIVE = "FAIL_OPEN_READ_ONLY_NON_SENSITIVE"


class RevocationStoreUnavailableError(RuntimeError):
    """Raised when JWT revocation verification or logout persistence fails under FAIL_CLOSED_HTTP_503."""


@dataclass(frozen=True, slots=True)
class DemandPageStreamRouteSpec:
    """Declarative GZip bypass and RO streaming specification for suffix-less binary routes."""

    precompressed_binary_suffixes: tuple[str, ...]
    exact_bypass_prefixes: tuple[str, ...]
    bypass_path_substrings: tuple[str, ...]
    require_read_only_tx_for_page_reads: bool = True
    require_wall1_positive_allowlist: bool = True


DEFAULT_DEMAND_STREAM_ROUTE_SPEC = DemandPageStreamRouteSpec(
    precompressed_binary_suffixes=(
        ".png",
        ".jpg",
        ".jpeg",
        ".webp",
        ".zst",
        ".gz",
        ".zip",
        ".pdf",
        ".docx",
        ".xlsx",
    ),
    exact_bypass_prefixes=(
        "/api/v1/branding/",
        "/api/v1/quotes/pages/",
        "/api/v1/supply/templates/starter/",
        "/api/v1/supply/templates/upload",
        "/api/v1/supply/uploads/multipart",
        "/api/v1/ops/sync-daemons/cli-kit",
    ),
    bypass_path_substrings=(
        "/artifacts/stream",
        "/daemon-ingest/packets/stream",
        "/po/upload-and-redact",
        "/download/",
        "/exports/",
        "/exports-pack",
    ),
    require_read_only_tx_for_page_reads=True,
    require_wall1_positive_allowlist=True,
)


def should_bypass_http_gzip_for_path(
    request_path: str,
    *,
    spec: DemandPageStreamRouteSpec = DEFAULT_DEMAND_STREAM_ROUTE_SPEC,
) -> bool:
    """Returns True when ASGI middleware must bypass GZip compression for binary/streaming routes."""
    normalized = request_path.strip().lower()
    if normalized.endswith(spec.precompressed_binary_suffixes):
        return True
    if any(normalized.startswith(prefix) for prefix in spec.exact_bypass_prefixes):
        return True
    if any(segment in normalized for segment in spec.bypass_path_substrings):
        return True
    return False


def resolve_revocation_failure_policy(
    *,
    is_mutating_or_governance_route: bool,
    explicit_strict_revocation: bool = True,
) -> RevocationFailurePolicyKind:
    """Mandates FAIL_CLOSED_HTTP_503 for every mutation, governance, export, and replay endpoint."""
    if is_mutating_or_governance_route or explicit_strict_revocation:
        return RevocationFailurePolicyKind.FAIL_CLOSED_HTTP_503
    return RevocationFailurePolicyKind.FAIL_OPEN_READ_ONLY_NON_SENSITIVE


__all__: tuple[str, ...] = (
    "DEFAULT_DEMAND_STREAM_ROUTE_SPEC",
    "DemandPageStreamRouteSpec",
    "RevocationFailurePolicyKind",
    "RevocationStoreUnavailableError",
    "resolve_revocation_failure_policy",
    "should_bypass_http_gzip_for_path",
)

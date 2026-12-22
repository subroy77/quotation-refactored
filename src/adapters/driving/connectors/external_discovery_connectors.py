"""Door D3 Complementary External Source Discovery Adapters & Steward Admission Orchestrator (`Q-SS-12` / `RULE-08`).

Coordinates (`RULE-03`):
- [Row 6: System of Interaction + Row 7: Infrastructure Plumbing x Col 1/Col 5: Zero-SDK `httpx` Graph `/delta` & Azure Blob Drop-Zone Adapters]
- Is It a Sidecar?: NO (`0` sidecars, `0` 4th scheduled ACA job; runs on demand via `POST /api/v1/supply/discovery/poll`
  or CLI `catalog_ingestion_worker.py --poll-discovery-d3`, preserving `Rs. 0` idle cost).
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import os
from pathlib import PurePosixPath
import re
from typing import Any
from urllib.parse import unquote, urlparse
from uuid import UUID

import httpx

from src.core.contexts.catalog_stewardship.ingestion.ingestion_outbox_events import (
    DiscoveredExternalCandidateRecord,
    ExternalConnectorKind,
    ExternalConnectorRecord,
)
from src.core.contexts.catalog_stewardship.ingestion.source_ingestion_contracts import (
    DiscoveredRemoteFileMetadata,
    DiscoveryStabilityState,
    SupplyArtifactClass,
    SupplyIngestionDoorKind,
    can_principal_upload_artifact_class,
    infer_mime_type_from_path,
    verify_artifact_magic_header_bytes,
)
from src.core.contexts.catalog_stewardship.ingestion.upload_contracts import (
    CandidateFileHashCheck,
    DIRECT_SAS_HARD_MAX_BYTES,
    PreFlightDisposition,
    ReExtractMode,
    STREAM_READ_CHUNK_BYTES,
)
from src.core.ports.driven.catalog_ingestion_ports import (
    CatalogIngestionRepositoryPort,
    QuarantineUploadVaultPort,
)
from src.core.ports.driven.cohort_discovery_ports import (
    CandidateCoolingDownError,
    DraftOverrideRequiredError,
    ExternalSourceDiscoveryPort,
    RemoteCandidateVersionChangedError,
    RemoteSourceNotFoundError,
    SecurityRejectedCandidateError,
    SourceDiscoveryRepositoryPort,
)
from src.core.shared_kernel.identity_and_governance import AuthenticatedPrincipal
from src.core.shared_kernel.supply.supply_connector_and_repo_hygiene_contracts import (
    DropZonePrefixConfinementRequestDto,
    DropZonePrefixEscapeError,
    SHAREPOINT_DEFAULT_DELTA_MAX_PAGES,
    SHAREPOINT_MAX_REDIRECT_HOPS,
    SHAREPOINT_MAX_RETRY_AFTER_SECONDS,
    SHAREPOINT_MAX_RETRY_ATTEMPTS,
    SharePointDownloadDecisionStatus,
    SharePointDownloadHopPolicyRequestDto,
    SharePointDownloadPolicyViolationError,
    SharePointErrorCategory,
    SupplyConnectorValidationError,
    sanitize_connector_error_summary,
    validate_drop_zone_blob_confinement,
    validate_sharepoint_download_url,
)

TokenProviderFn = Callable[[], Awaitable[str]]
ALLOWED_DROP_ZONE_CONTAINER: str = "supply-airlock-quarantine"
ALLOWED_DROP_ZONE_ROOT_PREFIX: str = "drop-zone/"
_PCT_SMUGGLE_RE = re.compile(r"%(?:2e|2f|5c|25)", re.IGNORECASE)


class DropZoneLocatorValidationError(SupplyConnectorValidationError, DropZonePrefixEscapeError):
    """Raised on malformed/escaping `Door D3` locator strings (`ValueError` for HTTP 422 + `DropZonePrefixEscapeError` parity)."""


def parse_blob_drop_zone_locator(
    remote_scope_locator: str,
    *,
    tenant_id: UUID | None = None,
) -> tuple[str, str]:
    """Strictly validates and splits a `Door D3` drop-zone locator into `(container_name, normalized_prefix)`."""
    raw = remote_scope_locator.strip()
    if _PCT_SMUGGLE_RE.search(raw):
        raise DropZoneLocatorValidationError(
            f"INVALID_DROP_ZONE_LOCATOR: percent-encoded smuggling forbidden in '{remote_scope_locator}'."
        )
    decoded_once = unquote(raw)
    if "\\" in raw or "\\" in decoded_once or "%" in raw:
        if _PCT_SMUGGLE_RE.search(decoded_once) or "\\" in raw:
            raise DropZoneLocatorValidationError(
                f"INVALID_DROP_ZONE_LOCATOR: backslash or double-encoded segment forbidden in '{remote_scope_locator}'."
            )
    cleaned = raw.replace("\\", "/").lstrip("/")
    tenant_root_prefix = (
        f"{ALLOWED_DROP_ZONE_ROOT_PREFIX}{str(tenant_id).lower()}/"
        if tenant_id is not None
        else ALLOWED_DROP_ZONE_ROOT_PREFIX
    )
    if not cleaned:
        return (ALLOWED_DROP_ZONE_CONTAINER, tenant_root_prefix)

    if "//" in cleaned:
        raise DropZoneLocatorValidationError(
            f"INVALID_DROP_ZONE_LOCATOR: empty path segment forbidden in '{remote_scope_locator}'."
        )
    raw_segments = [seg for seg in cleaned.split("/") if seg]
    if any(seg in (".", "..") for seg in raw_segments):
        raise DropZoneLocatorValidationError(
            f"INVALID_DROP_ZONE_LOCATOR: path traversal segment forbidden in '{remote_scope_locator}'."
        )

    parts = cleaned.split("/", 1)
    first = parts[0]
    if first == ALLOWED_DROP_ZONE_CONTAINER:
        container = ALLOWED_DROP_ZONE_CONTAINER
        prefix = parts[1].lstrip("/") if len(parts) > 1 else ""
    elif first == "drop-zone":
        container = ALLOWED_DROP_ZONE_CONTAINER
        prefix = cleaned
    else:
        raise DropZoneLocatorValidationError(
            f"INVALID_DROP_ZONE_LOCATOR: '{remote_scope_locator}' must live strictly under "
            f"'{ALLOWED_DROP_ZONE_CONTAINER}/{ALLOWED_DROP_ZONE_ROOT_PREFIX}' "
            "(eval vaults, sanitized WORM vaults, extraction cache, and staging prefixes are forbidden)."
        )

    if prefix and not prefix.endswith("/"):
        prefix = f"{prefix}/"
    if not prefix.startswith(ALLOWED_DROP_ZONE_ROOT_PREFIX):
        raise DropZoneLocatorValidationError(
            f"INVALID_DROP_ZONE_LOCATOR: prefix '{prefix}' must start with '{ALLOWED_DROP_ZONE_ROOT_PREFIX}' "
            f"inside '{ALLOWED_DROP_ZONE_CONTAINER}'."
        )
    if tenant_id is not None:
        if prefix == ALLOWED_DROP_ZONE_ROOT_PREFIX:
            prefix = tenant_root_prefix
        elif not prefix.startswith(tenant_root_prefix):
            raise DropZoneLocatorValidationError(
                f"INVALID_DROP_ZONE_LOCATOR: tenant-scoped prefix '{prefix}' must start with '{tenant_root_prefix}' "
                f"inside '{ALLOWED_DROP_ZONE_CONTAINER}'."
            )
    return (container, prefix)


class AzureBlobDropZoneDiscoveryAdapter(ExternalSourceDiscoveryPort):
    """Day-1 Zero-Extra-Cost `Door D3` Azure Blob Drop-Zone adapter (`AZURE_BLOB_DROP_ZONE_PREFIX`)."""

    def __init__(
        self,
        *,
        blob_service_client: Any | None = None,
    ) -> None:
        self._blob_client = blob_service_client

    @property
    def connector_kind(self) -> ExternalConnectorKind:
        return ExternalConnectorKind.AZURE_BLOB_DROP_ZONE_PREFIX

    async def poll_remote_changes(
        self,
        connector: ExternalConnectorRecord,
    ) -> tuple[tuple[DiscoveredRemoteFileMetadata, ...], str | None]:
        container_name, prefix = parse_blob_drop_zone_locator(
            connector.remote_scope_locator,
            tenant_id=connector.tenant_id,
        )
        default_cls = SupplyArtifactClass(connector.default_artifact_class)
        discovered: list[DiscoveredRemoteFileMetadata] = []

        if self._blob_client is not None:
            container_client = self._blob_client.get_container_client(container_name)
            async for props in container_client.list_blobs(name_starts_with=prefix or None):
                blob_name = str(getattr(props, "name", "") or "")
                if not blob_name or blob_name.endswith("/"):
                    continue
                size = int(getattr(props, "size", 0) or 0)
                etag = str(getattr(props, "etag", "") or "").strip('"') or f"size:{size}"
                lm_raw = getattr(props, "last_modified", None) or datetime.now(timezone.utc)
                lm = (
                    lm_raw.replace(tzinfo=timezone.utc)
                    if lm_raw.tzinfo is None
                    else lm_raw.astimezone(timezone.utc)
                )
                rel = (
                    blob_name[len(prefix) :]
                    if prefix and blob_name.startswith(prefix)
                    else blob_name
                )
                p = PurePosixPath(rel)
                folder = str(p.parent) if str(p.parent) != "." else ""
                discovered.append(
                    DiscoveredRemoteFileMetadata(
                        connector_id=connector.connector_id,
                        remote_item_id=blob_name,
                        remote_version_fingerprint=etag,
                        relative_folder_path=folder,
                        original_filename=p.name,
                        declared_byte_size=size,
                        remote_last_modified_utc=lm,
                        connector_default_class=default_cls,
                    )
                )

        cursor_token = f"blob-scan:{container_name}/{prefix}:{datetime.now(timezone.utc).isoformat()}"
        return tuple(discovered), cursor_token

    async def read_candidate_bytes(
        self,
        connector: ExternalConnectorRecord,
        candidate: DiscoveredExternalCandidateRecord,
    ) -> AsyncIterator[bytes]:
        _, tenant_prefix = parse_blob_drop_zone_locator(
            connector.remote_scope_locator,
            tenant_id=connector.tenant_id,
        )
        verdict = validate_drop_zone_blob_confinement(
            DropZonePrefixConfinementRequestDto(
                remote_scope_locator=f"{ALLOWED_DROP_ZONE_CONTAINER}/{tenant_prefix}",
                candidate_blob_name=candidate.remote_item_id,
                declared_byte_size=max(1, int(candidate.declared_byte_size or 1)),
                expected_version_fingerprint=candidate.remote_version_fingerprint or "size:0",
            )
        )
        container_name = verdict.container_name
        blob_name = verdict.confined_blob_name
        if not blob_name.startswith(tenant_prefix):
            raise DropZoneLocatorValidationError(
                f"INVALID_DROP_ZONE_LOCATOR: candidate blob '{blob_name}' escapes tenant drop-zone prefix '{tenant_prefix}'."
            )

        if self._blob_client is not None:
            from azure.core import MatchConditions
            from azure.core.exceptions import ResourceModifiedError, ResourceNotFoundError

            blob_client = self._blob_client.get_blob_client(
                container=container_name, blob=blob_name
            )
            dl_kwargs: dict[str, Any] = {}
            fp = candidate.remote_version_fingerprint.strip().strip('"')
            if fp and not fp.startswith("size:"):
                dl_kwargs["etag"] = f'"{fp}"'
                dl_kwargs["match_condition"] = MatchConditions.IfNotModified
            try:
                downloader = await blob_client.download_blob(**dl_kwargs)
                bytes_seen = 0
                async for chunk in downloader.chunks():
                    if chunk:
                        bytes_seen += len(chunk)
                        if bytes_seen > verdict.max_allowed_bytes:
                            raise ValueError(
                                f"DROP_ZONE_OVERSIZE: '{candidate.original_filename}' exceeded {verdict.max_allowed_bytes} B ceiling."
                            )
                        yield bytes(chunk)
            except ResourceNotFoundError as exc:
                raise RemoteSourceNotFoundError(
                    f"REMOTE_SOURCE_DELETED_OR_EXPIRED: Drop-zone blob missing: {container_name}/{blob_name}"
                ) from exc
            except ResourceModifiedError as exc:
                raise RemoteCandidateVersionChangedError(
                    f"REMOTE_CANDIDATE_VERSION_CHANGED: '{candidate.original_filename}' was modified after scan; re-scan and wait 120s."
                ) from exc
            return

        raise RuntimeError(
            "Azure Blob client is not configured for Door D3 Drop-Zone."
        )


def _assert_strict_microsoft_graph_https_url(url: str, *, context: str) -> str:
    """Enforces strict `https://graph.microsoft.com/` host allowlist on all Bearer-authenticated URLs."""
    cleaned = (url or "").strip()
    try:
        validate_sharepoint_download_url(
            SharePointDownloadHopPolicyRequestDto(
                url=cleaned,
                hop_index=0,
                declared_content_length_bytes=None,
                strip_authorization_header=False,
                allow_graph_api_origin=True,
            )
        )
    except ValueError as exc:
        dec = (
            exc.decision
            if isinstance(exc, SharePointDownloadPolicyViolationError)
            else SharePointDownloadDecisionStatus.REJECTED_UNTRUSTED_HOST_SUFFIX
        )
        raise SharePointDownloadPolicyViolationError(
            f"SHAREPOINT_GRAPH_SSRF_HOST_BLOCKED ({context}): {exc}",
            decision=dec,
        ) from exc
    parsed = urlparse(cleaned)
    host = (parsed.hostname or "").lower()
    if host != "graph.microsoft.com":
        raise ValueError(
            f"SHAREPOINT_GRAPH_SSRF_HOST_BLOCKED ({context}): URL must target 'https://graph.microsoft.com/'."
        )
    return cleaned


def _assert_safe_graph_content_download_url(
    url: str,
    *,
    hop_index: int = 1,
    declared_content_length_bytes: int | None = None,
) -> str:
    """Validates pre-authenticated `@microsoft.graph.downloadUrl` or redirect hop against Microsoft CDN allowlist & SSRF."""
    cleaned = (url or "").strip()
    validate_sharepoint_download_url(
        SharePointDownloadHopPolicyRequestDto(
            url=cleaned,
            hop_index=max(1, hop_index),
            declared_content_length_bytes=declared_content_length_bytes,
            strip_authorization_header=True,
            allow_graph_api_origin=False,
        )
    )
    return cleaned


def _parse_sharepoint_scope_locator(remote_scope_locator: str) -> tuple[str, str]:
    """Parses `'sites/{site_id}/drives/{drive_id}'` or `'https://graph.microsoft.com/v1.0/...'` into delta URL."""
    loc = remote_scope_locator.strip()
    if "://" in loc or loc.startswith("//"):
        verified = _assert_strict_microsoft_graph_https_url(loc, context="remote_scope_locator")
        base = verified.rstrip("/")
        delta_url = base if base.endswith("/delta") or "delta" in base else f"{base}/root/delta"
        return base, _assert_strict_microsoft_graph_https_url(delta_url, context="initial_delta_url")
    cleaned = loc.strip("/")
    if ".." in cleaned.split("/") or "@" in cleaned:
        raise ValueError(f"SHAREPOINT_GRAPH_INVALID_REL_LOCATOR: '{remote_scope_locator}'.")
    base = f"https://graph.microsoft.com/v1.0/{cleaned}"
    return (
        _assert_strict_microsoft_graph_https_url(base, context="base_url"),
        _assert_strict_microsoft_graph_https_url(f"{base}/root/delta", context="initial_delta_url"),
    )


class SharePointGraphDeltaDiscoveryAdapter(ExternalSourceDiscoveryPort):
    """Zero-SDK `httpx.AsyncClient` Microsoft Graph `/delta` SharePoint Discovery Adapter (`Q-SS-12`, `0` pod-RAM URL cache)."""

    def __init__(
        self,
        *,
        token_provider: TokenProviderFn | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
        timeout_seconds: float = 20.0,
        max_delta_pages: int = SHAREPOINT_DEFAULT_DELTA_MAX_PAGES,
    ) -> None:
        self._token_provider = token_provider
        self._transport = transport
        self._timeout_seconds = timeout_seconds
        self._max_delta_pages = max(1, int(max_delta_pages))
        self._credential: Any | None = None

    @property
    def connector_kind(self) -> ExternalConnectorKind:
        return ExternalConnectorKind.SHAREPOINT_GRAPH_SITE_DRIVE

    async def aclose(self) -> None:
        """Closes cached singleton Entra credential if initialized."""
        if self._credential is not None:
            close_fn = getattr(self._credential, "close", None)
            self._credential = None
            if callable(close_fn):
                res = close_fn()
                if asyncio.iscoroutine(res):
                    await res

    async def _resolve_bearer_token(self) -> str:
        if self._token_provider is not None:
            return await self._token_provider()
        env_tok = os.getenv("SHAREPOINT_GRAPH_BEARER_TOKEN", "").strip()
        if env_tok:
            return env_tok
        if self._credential is None:
            from azure.identity.aio import DefaultAzureCredential

            self._credential = DefaultAzureCredential(
                managed_identity_client_id=os.getenv("AZURE_CLIENT_ID") or None
            )
        tok = await self._credential.get_token("https://graph.microsoft.com/.default")
        return str(tok.token)

    async def _get_json_with_retry(
        self,
        client: httpx.AsyncClient,
        url: str,
        *,
        headers: Mapping[str, str],
    ) -> httpx.Response:
        last_exc: Exception | None = None
        for attempt in range(1, SHAREPOINT_MAX_RETRY_ATTEMPTS + 1):
            try:
                resp = await client.get(url, headers=headers)
                if resp.status_code in (429, 503, 504) and attempt < SHAREPOINT_MAX_RETRY_ATTEMPTS:
                    raw_ra = resp.headers.get("Retry-After", "").strip()
                    wait_s = 1
                    if raw_ra.isdigit():
                        wait_s = min(int(raw_ra), SHAREPOINT_MAX_RETRY_AFTER_SECONDS)
                    await asyncio.sleep(min(wait_s, 1))
                    continue
                resp.raise_for_status()
                return resp
            except httpx.TransportError as exc:
                last_exc = exc
                if attempt >= SHAREPOINT_MAX_RETRY_ATTEMPTS:
                    raise
                await asyncio.sleep(0.1 * attempt)
        if last_exc is not None:
            raise last_exc
        raise RuntimeError("SharePoint Graph GET retry loop exhausted unexpectedly.")

    async def poll_remote_changes(
        self,
        connector: ExternalConnectorRecord,
    ) -> tuple[tuple[DiscoveredRemoteFileMetadata, ...], str | None]:
        token = await self._resolve_bearer_token()
        _base_url, initial_delta_url = _parse_sharepoint_scope_locator(
            connector.remote_scope_locator
        )
        raw_start = connector.delta_cursor_token or initial_delta_url
        next_url: str | None = _assert_strict_microsoft_graph_https_url(
            raw_start, context="delta_cursor_token"
        )
        new_delta_link: str | None = connector.delta_cursor_token
        default_cls = SupplyArtifactClass(connector.default_artifact_class)
        discovered: list[DiscoveredRemoteFileMetadata] = []
        headers = {"Authorization": f"Bearer {token}", "Accept": "application/json"}

        async with httpx.AsyncClient(
            transport=self._transport,
            timeout=httpx.Timeout(self._timeout_seconds, connect=10.0),
            follow_redirects=False,
        ) as client:
            pages_fetched = 0
            while next_url and pages_fetched < self._max_delta_pages:
                pages_fetched += 1
                resp = await self._get_json_with_retry(client, next_url, headers=headers)
                data = resp.json()
                for item in data.get("value", []) or []:
                    if not isinstance(item, dict):
                        continue
                    if item.get("deleted") or item.get("folder") or not item.get("file"):
                        continue
                    item_id = str(item.get("id") or "").strip()
                    name = str(item.get("name") or "").strip()
                    size = int(item.get("size") or 0)
                    if not item_id or not name:
                        continue
                    file_meta = item.get("file") or {}
                    hashes = file_meta.get("hashes") or {}
                    fingerprint = str(
                        hashes.get("quickXorHash")
                        or hashes.get("sha256Hash")
                        or item.get("eTag")
                        or item.get("cTag")
                        or f"size:{size}"
                    ).strip('"')
                    lm_raw = str(item.get("lastModifiedDateTime") or "")
                    lm_dt = (
                        datetime.fromisoformat(lm_raw.replace("Z", "+00:00"))
                        if lm_raw
                        else datetime.now(timezone.utc)
                    )
                    if lm_dt.tzinfo is None:
                        lm_dt = lm_dt.replace(tzinfo=timezone.utc)
                    parent_path = str((item.get("parentReference") or {}).get("path") or "")
                    if "root:" in parent_path:
                        rel_folder = parent_path.split("root:", 1)[1].lstrip("/")
                    else:
                        rel_folder = parent_path.lstrip("/")

                    dl_url = str(item.get("@microsoft.graph.downloadUrl") or "").strip()
                    if dl_url:
                        _assert_safe_graph_content_download_url(
                            dl_url,
                            hop_index=1,
                            declared_content_length_bytes=size if size >= 0 else None,
                        )

                    discovered.append(
                        DiscoveredRemoteFileMetadata(
                            connector_id=connector.connector_id,
                            remote_item_id=item_id,
                            remote_version_fingerprint=fingerprint,
                            relative_folder_path=rel_folder,
                            original_filename=name,
                            declared_byte_size=size,
                            remote_last_modified_utc=lm_dt,
                            connector_default_class=default_cls,
                        )
                    )

                if data.get("@odata.deltaLink"):
                    new_delta_link = _assert_strict_microsoft_graph_https_url(
                        str(data["@odata.deltaLink"]),
                        context="@odata.deltaLink",
                    )
                    next_url = None
                elif data.get("@odata.nextLink"):
                    next_url = _assert_strict_microsoft_graph_https_url(
                        str(data["@odata.nextLink"]),
                        context="@odata.nextLink",
                    )
                    new_delta_link = next_url
                else:
                    next_url = None

        return tuple(discovered), new_delta_link

    async def read_candidate_bytes(
        self,
        connector: ExternalConnectorRecord,
        candidate: DiscoveredExternalCandidateRecord,
    ) -> AsyncIterator[bytes]:
        token = await self._resolve_bearer_token()
        base_url, _ = _parse_sharepoint_scope_locator(connector.remote_scope_locator)
        if "/" in candidate.remote_item_id or ".." in candidate.remote_item_id or not candidate.remote_item_id.strip():
            raise ValueError(f"SHAREPOINT_INVALID_ITEM_ID: '{candidate.remote_item_id}'.")

        current_url = _assert_strict_microsoft_graph_https_url(
            f"{base_url}/items/{candidate.remote_item_id}/content",
            context="item_content_url",
        )
        req_headers: dict[str, str] = {"Authorization": f"Bearer {token}"}

        async with httpx.AsyncClient(
            transport=self._transport,
            timeout=httpx.Timeout(self._timeout_seconds, connect=10.0),
            follow_redirects=False,
        ) as client:
            for hop_index in range(0, SHAREPOINT_MAX_REDIRECT_HOPS + 1):
                async with client.stream("GET", current_url, headers=req_headers) as resp:
                    if resp.status_code in (301, 302, 303, 307, 308):
                        loc = str(resp.headers.get("Location") or "").strip()
                        if not loc:
                            raise ValueError("SHAREPOINT_REDIRECT_MISSING_LOCATION")
                        next_hop = hop_index + 1
                        current_url = _assert_safe_graph_content_download_url(
                            loc,
                            hop_index=next_hop,
                            declared_content_length_bytes=(
                                candidate.declared_byte_size
                                if getattr(candidate, "declared_byte_size", None)
                                else None
                            ),
                        )
                        req_headers = {}
                        continue

                    if resp.status_code == 404:
                        raise RemoteSourceNotFoundError(
                            f"REMOTE_SOURCE_DELETED_OR_EXPIRED: SharePoint item '{candidate.remote_item_id}' returned 404."
                        )
                    resp.raise_for_status()
                    raw_cl = resp.headers.get("Content-Length", "").strip()
                    if raw_cl.isdigit() and int(raw_cl) > DIRECT_SAS_HARD_MAX_BYTES:
                        raise ValueError(
                            f"DOOR_D3_OVERSIZE: '{candidate.original_filename}' Content-Length {raw_cl} > {DIRECT_SAS_HARD_MAX_BYTES}."
                        )
                    bytes_seen = 0
                    async for chunk in resp.aiter_bytes(chunk_size=STREAM_READ_CHUNK_BYTES):
                        if chunk:
                            bytes_seen += len(chunk)
                            if bytes_seen > DIRECT_SAS_HARD_MAX_BYTES:
                                raise ValueError(
                                    f"DOOR_D3_OVERSIZE: '{candidate.original_filename}' streamed > {DIRECT_SAS_HARD_MAX_BYTES} B."
                                )
                            yield chunk
                    return

            raise SharePointDownloadPolicyViolationError(
                f"SHAREPOINT_MAX_REDIRECT_HOPS_EXCEEDED: > {SHAREPOINT_MAX_REDIRECT_HOPS} redirects",
                decision=SharePointDownloadDecisionStatus.REJECTED_MAX_REDIRECT_HOPS_EXCEEDED,
            )


@dataclass(frozen=True, slots=True)
class DiscoveryPollRunReport:
    """Summary returned by one on-demand or CLI `Door D3` discovery poll (`0` OCR spend)."""

    tenant_id: str
    connectors_polled_count: int
    observed_count: int
    ignored_os_noise_count: int
    cooling_down_count: int
    flagged_draft_count: int
    ready_count: int
    dedup_existing_count: int
    errors: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "tenant_id": self.tenant_id,
            "connectors_polled_count": self.connectors_polled_count,
            "observed_count": self.observed_count,
            "ignored_os_noise_count": self.ignored_os_noise_count,
            "cooling_down_count": self.cooling_down_count,
            "flagged_draft_count": self.flagged_draft_count,
            "ready_count": self.ready_count,
            "dedup_existing_count": self.dedup_existing_count,
            "errors": list(self.errors),
        }


async def poll_and_stage_discovery_connectors(
    discovery_repo: SourceDiscoveryRepositoryPort,
    adapters_by_kind: Mapping[ExternalConnectorKind, ExternalSourceDiscoveryPort],
    *,
    tenant_id: UUID,
    connector_id_filter: UUID | None = None,
    observed_at_utc: datetime | None = None,
) -> DiscoveryPollRunReport:
    """Polls enabled `Door D3` connectors into the `Rs. 0` staging tray (`0` paid OCR)."""
    obs = observed_at_utc or datetime.now(timezone.utc)
    connectors = await discovery_repo.list_connectors(tenant_id)
    targets = [
        c
        for c in connectors
        if c.is_enabled
        and (connector_id_filter is None or c.connector_id == str(connector_id_filter))
    ]
    polled = 0
    totals = {
        "observed_count": 0,
        "ignored_os_noise_count": 0,
        "cooling_down_count": 0,
        "flagged_draft_count": 0,
        "ready_count": 0,
        "dedup_existing_count": 0,
    }
    errors: list[str] = []

    for conn in targets:
        try:
            kind = ExternalConnectorKind(conn.connector_kind)
            adapter = adapters_by_kind.get(kind)
            if adapter is None:
                errors.append(f"NO_ADAPTER_REGISTERED:{conn.connector_kind}:{conn.connector_id}")
                continue
            remote_files, next_cursor = await adapter.poll_remote_changes(conn)
            delta = await discovery_repo.record_polled_candidates(
                tenant_id=tenant_id,
                connector_id=UUID(conn.connector_id),
                remote_files=remote_files,
                next_delta_cursor_token=next_cursor,
                observed_at_utc=obs,
            )
            polled += 1
            for k in totals:
                totals[k] += int(delta.get(k, 0))
        except httpx.HTTPStatusError as http_exc:
            code = http_exc.response.status_code
            if code in (401, 403):
                cat = SharePointErrorCategory.POLL_AUTH_FAILED
            elif code == 429:
                cat = SharePointErrorCategory.POLL_RATE_LIMITED
            else:
                cat = SharePointErrorCategory.POLL_UPSTREAM_HTTP_ERROR
            sanitized = sanitize_connector_error_summary(
                connector_id=conn.connector_id,
                error_category=cat,
                http_status_code=code,
            )
            errors.append(f"{conn.connector_display_name}: {sanitized.safe_message}")
        except httpx.TimeoutException:
            sanitized = sanitize_connector_error_summary(
                connector_id=conn.connector_id,
                error_category=SharePointErrorCategory.POLL_NETWORK_TIMEOUT,
            )
            errors.append(f"{conn.connector_display_name}: {sanitized.safe_message}")
        except (SharePointDownloadPolicyViolationError, DropZonePrefixEscapeError):
            sanitized = sanitize_connector_error_summary(
                connector_id=conn.connector_id,
                error_category=SharePointErrorCategory.DOWNLOAD_POLICY_BLOCKED,
            )
            errors.append(f"{conn.connector_display_name}: {sanitized.safe_message}")
        except Exception:
            sanitized = sanitize_connector_error_summary(
                connector_id=conn.connector_id,
                error_category=SharePointErrorCategory.UNKNOWN_CONNECTOR_ERROR,
            )
            errors.append(f"{conn.connector_display_name}: {sanitized.safe_message}")

    return DiscoveryPollRunReport(
        tenant_id=str(tenant_id),
        connectors_polled_count=polled,
        observed_count=totals["observed_count"],
        ignored_os_noise_count=totals["ignored_os_noise_count"],
        cooling_down_count=totals["cooling_down_count"],
        flagged_draft_count=totals["flagged_draft_count"],
        ready_count=totals["ready_count"],
        dedup_existing_count=totals["dedup_existing_count"],
        errors=tuple(errors),
    )


@dataclass(frozen=True, slots=True)
class DiscoveryAdmitOutcome:
    """Result returned when Steward explicitly admits `1..N` `Door D3` candidates into quarantine."""

    batch_id: str
    batch_release_policy: str
    admitted_count: int
    admitted_job_ids: tuple[str, ...]
    admitted_artifact_ids: tuple[str, ...]
    admitted_candidate_ids: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "batch_id": self.batch_id,
            "batch_release_policy": self.batch_release_policy,
            "admitted_count": self.admitted_count,
            "admitted_job_ids": list(self.admitted_job_ids),
            "admitted_artifact_ids": list(self.admitted_artifact_ids),
            "admitted_candidate_ids": list(self.admitted_candidate_ids),
        }


async def admit_discovered_candidates_to_quarantine(
    *,
    discovery_repo: SourceDiscoveryRepositoryPort,
    adapters_by_kind: Mapping[ExternalConnectorKind, ExternalSourceDiscoveryPort],
    intake_repo: CatalogIngestionRepositoryPort,
    quarantine_vault: QuarantineUploadVaultPort,
    principal: AuthenticatedPrincipal,
    candidate_ids: Sequence[UUID],
    allow_draft_override: bool = False,
    w3c_traceparent: str = "00-00000000000000000000000000000001-0000000000000001-01",
    observed_at_utc: datetime | None = None,
) -> DiscoveryAdmitOutcome:
    """Steward-gated `Door D3` quarantine admission (`120s` debounce + draft gate + `4`-class RBAC + `O(64 KiB)` stream)."""
    if not candidate_ids:
        raise ValueError("candidate_ids must be non-empty.")

    obs = observed_at_utc or datetime.now(timezone.utc)
    resolved_pairs: list[
        tuple[ExternalConnectorRecord, DiscoveredExternalCandidateRecord, ExternalSourceDiscoveryPort]
    ] = []

    for cid in candidate_ids:
        pair = await discovery_repo.get_candidate(
            principal.tenant_id,
            candidate_id=cid,
            observed_at_utc=obs,
        )
        if pair is None:
            raise KeyError(f"Discovery candidate '{cid}' not found.")
        conn, cand = pair
        if cand.stability_state == DiscoveryStabilityState.ADMITTED_TO_STAGE_W1.value:
            raise ValueError(f"Candidate '{cand.original_filename}' is already admitted.")
        if cand.stability_state == DiscoveryStabilityState.DISMISSED_BY_STEWARD.value:
            raise ValueError(
                f"Candidate '{cand.original_filename}' was dismissed or superseded and cannot be admitted."
            )
        if cand.stability_state == DiscoveryStabilityState.COOLING_DOWN_ACTIVE_EDIT.value:
            raise CandidateCoolingDownError(
                f"CANDIDATE_COOLING_DOWN: '{cand.original_filename}' was modified recently "
                f"({cand.seconds_until_ready}s remaining in 120s quiet window)."
            )
        if (
            cand.stability_state == DiscoveryStabilityState.FLAGGED_DRAFT_UNCHECKED.value
            and not allow_draft_override
        ):
            raise DraftOverrideRequiredError(
                f"DRAFT_OVERRIDE_REQUIRED: '{cand.original_filename}' matched WIP/DRAFT sieve; "
                "pass allow_draft_override=true to deliberately admit."
            )

        art_cls = SupplyArtifactClass(cand.artifact_class)
        if art_cls is SupplyArtifactClass.CORPORATE_OUTPUT_TEMPLATE:
            raise ValueError(
                f"STATIONERY_SINGLE_DOOR_SCREEN_5B_ONLY: '{cand.original_filename}' is a corporate output template "
                "and must be uploaded via Stationery Studio (/api/v1/supply/templates/upload) for Check C8 & OpenXML verification."
            )
        if not can_principal_upload_artifact_class(principal, art_cls):
            raise PermissionError(
                f"RBAC_UPLOAD_FORBIDDEN: Effective roles {sorted(r.value for r in principal.effective_roles)} "
                f"lack upload permission for '{art_cls.value}' ({cand.original_filename})."
            )

        kind = ExternalConnectorKind(conn.connector_kind)
        adapter = adapters_by_kind.get(kind)
        if adapter is None:
            raise RuntimeError(f"No discovery adapter configured for '{conn.connector_kind}'.")
        resolved_pairs.append((conn, cand, adapter))

    staged_meta: list[
        tuple[
            ExternalConnectorRecord,
            DiscoveredExternalCandidateRecord,
            ExternalSourceDiscoveryPort,
            str,
            int,
            str,
            str,
        ]
    ] = []
    preflight_checks: list[CandidateFileHashCheck] = []

    for conn, cand, adapter in resolved_pairs:
        hasher = hashlib.sha256()
        head_buf = bytearray()
        byte_size = 0
        async for chunk in adapter.read_candidate_bytes(conn, cand):
            if not chunk:
                continue
            byte_size += len(chunk)
            if byte_size > DIRECT_SAS_HARD_MAX_BYTES:
                raise ValueError(
                    f"DOOR_D3_OVERSIZE: '{cand.original_filename}' exceeds {DIRECT_SAS_HARD_MAX_BYTES} B (250 MiB) ceiling."
                )
            hasher.update(chunk)
            if len(head_buf) < 1024:
                needed = 1024 - len(head_buf)
                head_buf.extend(chunk[:needed])
        if byte_size <= 0:
            raise ValueError(f"DOOR_D3_EMPTY_FILE: '{cand.original_filename}' returned 0 bytes.")

        sha_hex = hasher.hexdigest()
        rel_path = (
            f"{cand.relative_folder_path.rstrip('/')}/{cand.original_filename}"
            if cand.relative_folder_path
            else cand.original_filename
        )
        art_cls = SupplyArtifactClass(cand.artifact_class)
        magic_ok, magic_reason = verify_artifact_magic_header_bytes(
            art_cls, rel_path, bytes(head_buf)
        )
        if not magic_ok:
            raise ValueError(
                f"DOOR_D3_MAGIC_HEADER_REJECTED ({cand.original_filename}): {magic_reason}"
            )

        mime_type = infer_mime_type_from_path(rel_path)
        preflight_checks.append(
            CandidateFileHashCheck(
                client_sha256=sha_hex,
                byte_size=byte_size,
                relative_path=rel_path,
                explicit_artifact_class=art_cls,
            )
        )
        staged_meta.append((conn, cand, adapter, rel_path, byte_size, sha_hex, mime_type))

    plan = await intake_repo.create_preflight_batch_and_classify(
        tenant_id=principal.tenant_id,
        actor_oid=principal.entra_oid,
        actor_display=principal.display_name,
        door_kind=SupplyIngestionDoorKind.D3_EXTERNAL_CONNECTOR_DISCOVERY,
        batch_label=f"Door D3 Admitted ({len(staged_meta)} source(s))",
        reextract_mode=ReExtractMode.NONE_SKIP_DUPLICATE,
        w3c_traceparent=w3c_traceparent,
        candidates=tuple(preflight_checks),
    )

    for (_conn, cand, _adapter, _rel, _sz, _sha, _mime), decision in zip(
        staged_meta, plan.decisions, strict=True
    ):
        if decision.disposition is PreFlightDisposition.BLOCKED_PREVIOUSLY_SECURITY_REJECTED:
            raise SecurityRejectedCandidateError(
                f"BLOCKED_PREVIOUSLY_SECURITY_REJECTED: '{cand.original_filename}' matches a previously "
                "security-rejected SHA-256 and cannot be admitted."
            )

    batch_uuid = UUID(plan.batch_id)
    admitted_jobs: list[str] = []
    admitted_arts: list[str] = []
    admitted_cands: list[str] = []
    record_arrival_fn = getattr(intake_repo, "record_inline_verified_arrival", None) or getattr(
        intake_repo, "record_h1a_verified_arrival", None
    )
    if not callable(record_arrival_fn):
        raise RuntimeError(
            "CatalogIngestionRepositoryPort does not expose record_inline_verified_arrival."
        )

    for (conn, cand, adapter, rel_path, byte_size, sha_hex, mime_type), decision in zip(
        staged_meta, plan.decisions, strict=True
    ):
        if decision.disposition in (
            PreFlightDisposition.SKIP_ALREADY_COMMITTED,
            PreFlightDisposition.ATTACH_IN_FLIGHT_JOB,
        ):
            if not decision.job_id:
                raise RuntimeError(
                    f"Preflight disposition '{decision.disposition.value}' missing job_id for '{cand.original_filename}'."
                )
            await discovery_repo.mark_candidate_admitted(
                tenant_id=principal.tenant_id,
                candidate_id=UUID(cand.candidate_id),
                admitted_by_entra_oid=principal.entra_oid,
                admitted_job_id=UUID(decision.job_id),
            )
            admitted_jobs.append(decision.job_id)
            if decision.existing_artifact_id:
                admitted_arts.append(decision.existing_artifact_id)
            admitted_cands.append(cand.candidate_id)
            continue

        receipt, _head = await quarantine_vault.stream_quarantine_blob_verified(
            tenant_id=principal.tenant_id,
            expected_sha256_hex=sha_hex,
            max_bytes=DIRECT_SAS_HARD_MAX_BYTES,
            content_type=mime_type,
            chunk_iter=adapter.read_candidate_bytes(conn, cand),
        )
        job_uuid = UUID(decision.job_id) if decision.job_id else None
        art_rec, job_rec = await record_arrival_fn(
            tenant_id=principal.tenant_id,
            batch_id=batch_uuid,
            job_id=job_uuid,
            actor_oid=principal.entra_oid,
            actor_display=principal.display_name,
            door_kind=SupplyIngestionDoorKind.D3_EXTERNAL_CONNECTOR_DISCOVERY,
            relative_path=rel_path,
            declared_mime_type=mime_type,
            byte_size=byte_size,
            verified_sha256_hex=receipt.sha256_hex,
            quarantine_blob_uri=receipt.claim_check_uri,
            explicit_artifact_class=SupplyArtifactClass(cand.artifact_class),
            w3c_traceparent=w3c_traceparent,
        )
        await discovery_repo.mark_candidate_admitted(
            tenant_id=principal.tenant_id,
            candidate_id=UUID(cand.candidate_id),
            admitted_by_entra_oid=principal.entra_oid,
            admitted_job_id=UUID(job_rec.job_id),
        )
        admitted_jobs.append(job_rec.job_id)
        admitted_arts.append(art_rec.artifact_id)
        admitted_cands.append(cand.candidate_id)

    return DiscoveryAdmitOutcome(
        batch_id=plan.batch_id,
        batch_release_policy=plan.batch_release_policy,
        admitted_count=len(admitted_cands),
        admitted_job_ids=tuple(admitted_jobs),
        admitted_artifact_ids=tuple(admitted_arts),
        admitted_candidate_ids=tuple(admitted_cands),
    )


admit_discovered_candidates_to_stage_w1 = admit_discovered_candidates_to_quarantine

__all__ = [
    "ALLOWED_DROP_ZONE_CONTAINER",
    "ALLOWED_DROP_ZONE_ROOT_PREFIX",
    "AzureBlobDropZoneDiscoveryAdapter",
    "DiscoveryAdmitOutcome",
    "DiscoveryPollRunReport",
    "SharePointGraphDeltaDiscoveryAdapter",
    "admit_discovered_candidates_to_quarantine",
    "admit_discovered_candidates_to_stage_w1",
    "parse_blob_drop_zone_locator",
    "poll_and_stage_discovery_connectors",
]

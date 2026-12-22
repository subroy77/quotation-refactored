"""Unified Async Azure Blob & Azurite Claim-Check Vault Adapter + In-Memory Fake (`Q-S1P-19` / `Q-S1P-05` / `Q-S1P-11`).

Coordinates (`RULE-03`):
- [Row 1: System of Record + Row 5: System of Compliance x Col 4: Stage-1 Azurite Peer Container -> Col 5: Stage-2 Azure Blob Storage]
- Is It a Sidecar?: NO (`0` sidecar containers; lifespan-singleton `azure.storage.blob.aio.BlobServiceClient`
  authenticating via `DefaultAzureCredential` Managed Identity RBAC in Azure, `azurite-blob:10000` in Stage-1 Docker,
  and `< 1 ms` `InMemoryBlobVaultFake` in Phase 3A fitness tests).

Core Invariants:
1. All `6` Canonical Day-1 Private Containers (`public_access=None`) + Parked Phase-2 Commercial Container.
2. Cloud Fail-Closed Fuse (`assert_azurite_mode_never_runs_in_cloud`): Immediately terminates (`SystemExit`) if
   `AZURITE_DEV_KEY`, `devstoreaccount1`, or `http://` is configured in cloud or non-local runtime.
3. Split-Horizon SAS URL Builder (`rewrite_internal_to_public_sas_url`): Rewrites internal Docker bridge host
   (`http://azurite-blob:10000`) to browser-reachable `http://localhost:10000` without invalidating Azure SAS HMAC.
4. Version-Level WORM Bridge (`Q-S1P-05`): Applies native `ImmutabilityPolicy` in Azure and stamps immutable
   metadata + delete-refusal guard on Azurite / `InMemoryBlobVaultFake`.
5. Adaptive Dual-Lane Quarantine Airlock (`Q-S1P-11`):
   - `Lane H1-A` (`<= 25 MiB`): Streams `AsyncIterator[bytes]` in bounded `4 MiB` block buffers (`0` `/tmp` disk),
     verifying `SHA-256` before committing write-once content-addressed quarantine storage.
   - `Lane H1-B` (`> 25..250 MiB`): Mints rolling-1h-cached Entra `User Delegation SAS` (`sp=cw` write-only, `15m` TTL),
     enforces `0`-download `HEAD` byte-size fence at `/sas-commit`, and re-hashes quarantine bytes in `Stage W2`.
"""

from __future__ import annotations

import asyncio
import base64
from datetime import datetime, timedelta, timezone
import hashlib
import logging
import os
import re
from typing import Any, AsyncIterator
from urllib.parse import urlparse, urlunparse
from uuid import UUID

from src.core.contexts.catalog_stewardship.ingestion.upload_contracts import SAS_BLOCK_CHUNK_BYTES
from src.core.ports.driven.catalog_ingestion_ports import (
    QuarantineSasGrant,
    QuarantineUploadVaultPort,
)
from src.core.ports.driven.platform_vault_finops_worm_ports import (
    BlobClaimCheckReceipt,
    CatalogBlobVaultPort,
)
from src.core.shared_kernel.runtime_environment import (
    CLOUD_ENV_MARKERS,
    evaluate_is_cloud_environment,
)

logger = logging.getLogger(__name__)

CANONICAL_DAY1_SUPPLY_CONTAINERS: tuple[str, ...] = (
    "supply-airlock-quarantine",
    "supply-sources-sanitized",
    "supply-extraction-cache",
    "supply-worm-templates",
    "eval-dev55-vault",
    "eval-blind-holdout-vault",
)

CANONICAL_DEMAND_CONTAINERS: tuple[str, ...] = (
    "demand-rfq-quarantine",
    "demand-rfq-sanitized",
    "demand-issued-worm-offers",
)

CANONICAL_PLATFORM_TRACE_CONTAINERS: tuple[str, ...] = (
    "platform-trace-witnesses",
)

PARKED_PHASE2_CONTAINERS: tuple[str, ...] = (
    "supply-v2-commercial-vault",
)

ALL_CANONICAL_VAULT_CONTAINERS: frozenset[str] = frozenset(
    CANONICAL_DAY1_SUPPLY_CONTAINERS
    + CANONICAL_DEMAND_CONTAINERS
    + CANONICAL_PLATFORM_TRACE_CONTAINERS
    + PARKED_PHASE2_CONTAINERS
)

LOCAL_ALLOWED_AZURITE_HOSTS: frozenset[str] = frozenset(
    {
        "azurite-blob",
        "azurite",
        "localhost",
        "127.0.0.1",
    }
)

MAX_CLAIM_CHECK_URI_BYTES: int = 4096
_SAFE_BLOB_NAME_RE = re.compile(r"\A[A-Za-z0-9._/\-]{1,512}\Z", re.ASCII)
_SHA256_HEX64_RE = re.compile(r"\A[0-9a-f]{64}\Z", re.ASCII)
_AZURITE_DEV_ACCOUNT_NAME = "devstoreaccount1"
_AZURITE_DEV_ACCOUNT_KEY = (
    "Eby8vdM02xNOcqFlqUwJPLlmEtlCDXJ1OUzFT50uSRZ6IFsuFq2UVErCz4I6tq/K1SZFPTOtr/KBHBeksoGMGw=="
)


class BlobVaultError(RuntimeError):
    """Base error raised by `SupplyBlobVaultPort` adapters."""


class BlobWormImmutableError(PermissionError):
    """Raised (`409` equivalent) when attempting to delete or overwrite a Version-Level WORM-sealed blob."""


class BlobDigestIntegrityError(BlobVaultError):
    """Raised when streamed or downloaded blob bytes fail `SHA-256` verification."""


class BlobOversizeStreamError(BlobVaultError):
    """Raised (`413` equivalent) when streamed or SAS-staged bytes exceed declared/lane bounds."""


class BlobCircuitOpenError(BlobVaultError):
    """Raised when `BlobCircuitBreaker` trips open after repeated transient Azure Blob failures (`μ M6-FS2 #5`)."""


_DETERMINISTIC_BLOB_RESPONSE_ERROR_NAMES: frozenset[str] = frozenset(
    {"ResourceExistsError", "ResourceNotFoundError"}
)


def _is_deterministic_blob_response_error(exc: BaseException) -> bool:
    """True for storage answers that say "already there" / "not there": the service is healthy.

    Matched by class name through the MRO so this module keeps importing the Azure SDK lazily.
    """
    return any(cls.__name__ in _DETERMINISTIC_BLOB_RESPONSE_ERROR_NAMES for cls in type(exc).__mro__)


class BlobCircuitBreaker:
    """Bounded async retry + half-open circuit breaker for external Blob I/O outside DB transactions (`μ M6-FS2 #5`)."""

    def __init__(
        self,
        *,
        failure_threshold: int = 4,
        cooldown_seconds: float = 20.0,
        max_retries: int = 2,
        base_backoff_seconds: float = 0.05,
        clock_fn: Any | None = None,
    ) -> None:
        import time

        self._failure_threshold = max(1, int(failure_threshold))
        self._cooldown_seconds = max(0.5, float(cooldown_seconds))
        self._max_retries = max(0, min(4, int(max_retries)))
        self._base_backoff_seconds = max(0.0, float(base_backoff_seconds))
        self._clock_fn = clock_fn or time.monotonic
        self._consecutive_failures: int = 0
        self._open_until_mono: float = 0.0

    @property
    def is_open(self) -> bool:
        return bool(self._open_until_mono > 0.0 and self._clock_fn() < self._open_until_mono)

    async def call(self, op_coro_factory: Any) -> Any:
        now = float(self._clock_fn())
        if self._open_until_mono > 0.0 and now < self._open_until_mono:
            raise BlobCircuitOpenError(
                f"BLOB_CIRCUIT_BREAKER_OPEN: external Blob I/O paused for {self._open_until_mono - now:.1f}s cooldown."
            )
        last_exc: Exception | None = None
        for attempt in range(self._max_retries + 1):
            try:
                result = await op_coro_factory()
                self._consecutive_failures = 0
                self._open_until_mono = 0.0
                return result
            except (
                BlobWormImmutableError,
                BlobDigestIntegrityError,
                BlobOversizeStreamError,
                ValueError,
                TypeError,
                FileNotFoundError,
            ):
                # Deterministic client/integrity/WORM errors NEVER trip or retry the transport breaker
                raise
            except Exception as exc:
                if _is_deterministic_blob_response_error(exc):
                    # The service answered; a duplicate write or a missing blob is not an outage.
                    self._consecutive_failures = 0
                    self._open_until_mono = 0.0
                    raise
                last_exc = exc
                self._consecutive_failures += 1
                if self._consecutive_failures >= self._failure_threshold:
                    self._open_until_mono = float(self._clock_fn()) + self._cooldown_seconds
                    raise BlobCircuitOpenError(
                        f"BLOB_CIRCUIT_BREAKER_TRIPPED: {self._consecutive_failures} consecutive Blob transport failures ({exc})."
                    ) from exc
                if attempt < self._max_retries and self._base_backoff_seconds > 0.0:
                    await asyncio.sleep(self._base_backoff_seconds * (2**attempt))
        assert last_exc is not None
        raise last_exc


def assert_azurite_mode_never_runs_in_cloud(
    auth_mode: str,
    internal_endpoint: str,
    *,
    app_env: str | None = None,
    env_map: dict[str, str] | None = None,
) -> None:
    """Hard boot fuse (`Q-S1P-19`): calls `SystemExit` if Azurite dev-key or HTTP blob endpoint runs in cloud."""
    lookup = env_map if env_map is not None else os.environ
    is_cloud = evaluate_is_cloud_environment(lookup, app_env_override=app_env)

    parsed = urlparse(internal_endpoint.strip()) if internal_endpoint.strip() else None
    host = (parsed.hostname or "").lower() if parsed else ""
    scheme = (parsed.scheme or "").lower() if parsed else ""

    norm_mode = auth_mode.strip().upper()
    uses_dev_emulator = (
        norm_mode == "AZURITE_DEV_KEY"
        or "devstoreaccount1" in internal_endpoint.lower()
        or scheme == "http"
    )
    if uses_dev_emulator:
        if is_cloud or (host and host not in LOCAL_ALLOWED_AZURITE_HOSTS):
            raise SystemExit(
                "FATAL_SECURITY_FUSE: AZURITE_DEV_KEY / HTTP blob storage mode is physically forbidden "
                "in cloud or non-local environments!"
            )


def rewrite_internal_to_public_sas_url(
    internal_sas_url: str,
    internal_endpoint: str,
    public_sas_endpoint: str,
) -> str:
    """Split-horizon SAS URL rewriter (`http://azurite-blob:10000` -> `http://localhost:10000`, `Q-S1P-19`)."""
    if not public_sas_endpoint.strip() or internal_endpoint.strip() == public_sas_endpoint.strip():
        return internal_sas_url
    src = urlparse(internal_sas_url)
    pub = urlparse(public_sas_endpoint.strip())
    if not pub.scheme or not pub.netloc:
        return internal_sas_url
    return urlunparse((pub.scheme, pub.netloc, src.path, src.params, src.query, src.fragment))


def _validate_container_and_blob_name(container_name: str, blob_name: str) -> None:
    if container_name not in ALL_CANONICAL_VAULT_CONTAINERS:
        raise ValueError(
            f"Unsupported vault container '{container_name}'; must be one of {sorted(ALL_CANONICAL_VAULT_CONTAINERS)}."
        )
    if not blob_name or blob_name.startswith("/") or ".." in blob_name or not _SAFE_BLOB_NAME_RE.match(blob_name):
        raise ValueError(f"Unsafe or malformed blob_name '{blob_name}'.")


def _format_block_id(index: int) -> str:
    return base64.b64encode(f"blk-{index:06d}".encode("ascii")).decode("ascii")


def _close_stream_internal_response_quietly(obj: Any) -> None:
    """Closes underlying `aiohttp.ClientResponse` / `requests.Response` on `BaseException` (`CancelledError`)."""
    for candidate in (
        obj,
        getattr(obj, "_response", None),
        getattr(getattr(obj, "_response", None), "response", None),
        getattr(obj, "response", None),
    ):
        if candidate is None:
            continue
        for attr_name in ("internal_response", "_internal_response"):
            raw_resp = getattr(candidate, attr_name, None)
            if raw_resp is not None:
                close_fn = getattr(raw_resp, "close", None)
                if callable(close_fn):
                    try:
                        close_fn()
                    except Exception:
                        logger.warning(
                            "Failed closing underlying blob stream HTTP response during cancellation cleanup",
                            exc_info=True,
                        )


def build_resilient_azure_async_transport(
    *,
    block_size: int = 262_144,
    connection_timeout: float = 15.0,
    read_timeout: float = 45.0,
) -> Any:
    """Constructs a `256 KiB` `CancelledError`-safe async HTTP transport (`AioHttpTransport` primary).

    Eliminates `AsyncioRequestsTransport`'s shared non-thread-safe `requests.Session` + `4 KiB` executor hops,
    and closes the underlying socket immediately on `asyncio.CancelledError` (`BaseException`) when a browser
    aborts an in-flight `300-DPI` PNG stream.
    """
    try:
        import aiohttp  # noqa: F401
        from azure.core.pipeline.transport._aiohttp import (
            AioHttpStreamDownloadGenerator,
            AioHttpTransport,
        )

        class _CancelSafeAioHttpStreamGenerator(AioHttpStreamDownloadGenerator):
            async def __anext__(self) -> bytes:
                try:
                    return await super().__anext__()
                except StopAsyncIteration:
                    raise
                except BaseException:
                    _close_stream_internal_response_quietly(self.response)
                    raise

        class _CancelSafeAioHttpTransport(AioHttpTransport):
            async def send(self, request: Any, *, stream: bool = False, **config: Any) -> Any:
                resp = await super().send(request, stream=stream, **config)
                if stream and resp is not None:
                    if hasattr(resp, "_stream_download_generator"):
                        resp._stream_download_generator = _CancelSafeAioHttpStreamGenerator
                    orig_sd = getattr(resp, "stream_download", None)
                    if callable(orig_sd):

                        def _wrapped_stream_download(pipeline: Any, **sd_kwargs: Any) -> Any:
                            return _CancelSafeAioHttpStreamGenerator(pipeline, resp, **sd_kwargs)

                        resp.stream_download = _wrapped_stream_download
                return resp

        return _CancelSafeAioHttpTransport(
            connection_data_block_size=max(16_384, int(block_size)),
            connection_timeout=float(connection_timeout),
            read_timeout=float(read_timeout),
        )
    except ImportError:
        from azure.core.pipeline.transport import AsyncioRequestsTransport

        return AsyncioRequestsTransport(
            connection_data_block_size=max(16_384, int(block_size)),
            connection_timeout=float(connection_timeout),
            read_timeout=float(read_timeout),
        )


async def ensure_blob_vault_topology(
    client: Any,
    *,
    is_azurite: bool,
    allowed_cors_origins: list[str] | None = None,
    containers: tuple[str, ...] = CANONICAL_DAY1_SUPPLY_CONTAINERS + CANONICAL_DEMAND_CONTAINERS,
) -> None:
    """Idempotently creates the `9` private active Supply + Demand containers (`public_access=None`) and Azurite CORS."""
    for name in containers:
        container = client.get_container_client(name)
        if not await container.exists():
            await container.create_container(public_access=None)

    if is_azurite and allowed_cors_origins:
        from azure.storage.blob import CorsRule

        cors = CorsRule(
            allowed_origins=allowed_cors_origins,
            allowed_methods=["PUT", "OPTIONS"],
            allowed_headers=[
                "content-type",
                "content-length",
                "x-ms-blob-type",
                "x-ms-blob-content-type",
                "x-ms-blob-content-disposition",
                "x-ms-version",
                "x-ms-client-request-id",
            ],
            exposed_headers=["ETag", "x-ms-request-id"],
            max_age_in_seconds=3600,
        )
        await client.set_service_properties(cors=[cors])


_UUID_PREFIX_RE = re.compile(
    r"\A([0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})/",
    re.ASCII,
)


def _enforce_tenant_blob_prefix_guard(
    container_name: str,
    blob_name: str,
    tenant_id: UUID | None,
    *,
    auto_prefix_on_write: bool = False,
) -> str:
    """Enforces `{tenant_id}/` namespace isolation and blocks cross-tenant confused-deputy access."""
    if container_name in CANONICAL_DEMAND_CONTAINERS:
        if tenant_id is None:
            raise PermissionError(
                f"TENANT_ID_REQUIRED_FOR_DEMAND_VAULT: container '{container_name}' requires explicit tenant_id."
            )
        tid_str = str(tenant_id).strip().lower()
        norm = blob_name.lstrip("/")
        if container_name == "demand-rfq-quarantine":
            if norm.lower().startswith(f"staging/{tid_str}/"):
                return norm
            if norm.lower().startswith("staging/"):
                rem = norm[len("staging/") :]
                m_st = _UUID_PREFIX_RE.match(rem)
                if m_st is not None and m_st.group(1).lower() != tid_str:
                    raise PermissionError(
                        f"CONFUSED_DEPUTY_TENANT_BLOB_PREFIX_MISMATCH: tenant '{tid_str}' forbidden from accessing "
                        f"blob://{container_name}/{norm}."
                    )
            if auto_prefix_on_write:
                return f"staging/{tid_str}/{norm}"
            raise PermissionError(
                f"CONFUSED_DEPUTY_TENANT_BLOB_PREFIX_MISMATCH: blob://{container_name}/{norm} "
                f"must start with 'staging/{tid_str}/'."
            )
        if norm.lower().startswith(f"{tid_str}/"):
            return norm
        m_other = _UUID_PREFIX_RE.match(norm)
        if m_other is not None and m_other.group(1).lower() != tid_str:
            raise PermissionError(
                f"CONFUSED_DEPUTY_TENANT_BLOB_PREFIX_MISMATCH: tenant '{tid_str}' forbidden from accessing "
                f"blob://{container_name}/{norm} owned by '{m_other.group(1).lower()}'."
            )
        if auto_prefix_on_write:
            return f"{tid_str}/{norm}"
        raise PermissionError(
            f"CONFUSED_DEPUTY_TENANT_BLOB_PREFIX_MISMATCH: blob://{container_name}/{norm} "
            f"lacks '{tid_str}/' prefix."
        )

    if tenant_id is None or container_name == "supply-worm-templates":
        return blob_name
    tid_str = str(tenant_id).strip().lower()
    norm = blob_name.lstrip("/")
    if norm.lower().startswith(f"{tid_str}/") or norm.lower().startswith(f"staging/{tid_str}/"):
        return norm
    m_other = _UUID_PREFIX_RE.match(norm)
    if m_other is not None and m_other.group(1).lower() != tid_str:
        raise PermissionError(
            f"CONFUSED_DEPUTY_TENANT_BLOB_PREFIX_MISMATCH: tenant '{tid_str}' forbidden from accessing "
            f"blob://{container_name}/{norm} owned by '{m_other.group(1).lower()}'."
        )
    if norm.lower().startswith("staging/"):
        rem = norm[len("staging/") :]
        m_st = _UUID_PREFIX_RE.match(rem)
        if m_st is not None and m_st.group(1).lower() != tid_str:
            raise PermissionError(
                f"CONFUSED_DEPUTY_TENANT_BLOB_PREFIX_MISMATCH: tenant '{tid_str}' forbidden from accessing "
                f"blob://{container_name}/{norm}."
            )
    if auto_prefix_on_write:
        return f"{tid_str}/{norm}"
    raise PermissionError(
        f"CONFUSED_DEPUTY_TENANT_BLOB_PREFIX_MISMATCH: blob://{container_name}/{norm} lacks '{tid_str}/' prefix."
    )


class AzureBlobClaimCheckVaultAdapter(CatalogBlobVaultPort, QuarantineUploadVaultPort):
    """Production async `azure.storage.blob.aio` Claim-Check & Dual-Lane Quarantine Vault (`Q-S1P-19` / `Q-S1P-11`)."""

    def __init__(
        self,
        blob_service_client: Any,
        *,
        is_azurite: bool = False,
        internal_endpoint: str = "",
        public_sas_endpoint: str = "",
    ) -> None:
        self._client = blob_service_client
        self._is_azurite = is_azurite
        self._internal_endpoint = internal_endpoint
        self._public_sas_endpoint = public_sas_endpoint
        self._cached_udk: Any = None
        self._cached_udk_refresh_after: datetime | None = None
        self._circuit_breaker = BlobCircuitBreaker()

    @property
    def circuit_breaker(self) -> BlobCircuitBreaker:
        return self._circuit_breaker

    async def _get_cached_user_delegation_key(self, now_utc: datetime) -> Any:
        """Caches Entra Managed Identity `UserDelegationKey` for ~45m of its 1h validity (`Q-S1P-11 § 4.2`)."""
        if (
            self._cached_udk is not None
            and self._cached_udk_refresh_after is not None
            and now_utc < self._cached_udk_refresh_after
        ):
            return self._cached_udk

        start_t = now_utc - timedelta(minutes=2)
        expiry_t = now_utc + timedelta(hours=1)
        udk = await self._client.get_user_delegation_key(
            key_start_time=start_t,
            key_expiry_time=expiry_t,
        )
        self._cached_udk = udk
        self._cached_udk_refresh_after = now_utc + timedelta(minutes=45)
        return udk

    async def put_claim_check_blob(
        self,
        *,
        container_name: str,
        content_bytes: bytes,
        content_type: str = "application/octet-stream",
        blob_name_override: str | None = None,
        tenant_id: UUID | None = None,
    ) -> BlobClaimCheckReceipt:
        if not isinstance(content_bytes, (bytes, bytearray, memoryview)):
            raise TypeError("content_bytes must be bytes-like.")
        raw = bytes(content_bytes)
        sha256_hex = hashlib.sha256(raw).hexdigest()
        if blob_name_override is not None and sha256_hex not in blob_name_override.lower():
            raise ValueError(
                f"NON_CONTENT_ADDRESSED_BLOB_FORBIDDEN: blob_name_override '{blob_name_override}' "
                f"must embed content sha256 '{sha256_hex}' to prevent zombie/retry overwrites."
            )
        raw_blob_name = blob_name_override if blob_name_override is not None else sha256_hex
        blob_name = _enforce_tenant_blob_prefix_guard(
            container_name,
            raw_blob_name,
            tenant_id,
            auto_prefix_on_write=(blob_name_override is None),
        )
        _validate_container_and_blob_name(container_name, blob_name)

        claim_uri = f"blob://{container_name}/{blob_name}"
        if len(claim_uri.encode("utf-8")) > MAX_CLAIM_CHECK_URI_BYTES:
            raise ValueError(f"Claim-Check URI exceeds {MAX_CLAIM_CHECK_URI_BYTES} bytes ceiling.")

        from azure.core.exceptions import ResourceExistsError
        from azure.storage.blob import ContentSettings

        blob_client = self._client.get_blob_client(container=container_name, blob=blob_name)
        try:
            resp: dict[str, Any] = await self._circuit_breaker.call(
                lambda: blob_client.upload_blob(
                    raw,
                    overwrite=False,
                    content_settings=ContentSettings(content_type=content_type),
                    metadata={"sha256_hex": sha256_hex},
                )
            )
            etag_val = str(resp.get("etag")) if resp.get("etag") is not None else None
            ver_val = str(resp.get("version_id")) if resp.get("version_id") is not None else None
        except ResourceExistsError:
            # Write-once content-addressed idempotency (`G-Test 2`): 0 duplicate Blob version!
            props = await self._circuit_breaker.call(blob_client.get_blob_properties)
            meta = dict(getattr(props, "metadata", None) or {})
            existing_sha = str(meta.get("sha256_hex") or "").lower()
            if existing_sha and existing_sha != sha256_hex:
                raise BlobDigestIntegrityError(
                    f"Content-addressed collision on blob://{container_name}/{blob_name}: "
                    f"existing={existing_sha} vs incoming={sha256_hex}."
                )
            etag_val = str(getattr(props, "etag", "")) or None
            ver_val = str(getattr(props, "version_id", "")) or None

        return BlobClaimCheckReceipt(
            container_name=container_name,
            blob_name=blob_name,
            claim_check_uri=claim_uri,
            sha256_hex=sha256_hex,
            byte_length=len(raw),
            content_type=content_type,
            etag=etag_val,
            version_id=ver_val,
        )

    async def stream_quarantine_blob_verified(
        self,
        *,
        tenant_id: UUID,
        expected_sha256_hex: str,
        max_bytes: int,
        content_type: str,
        chunk_iter: AsyncIterator[bytes],
        target_quarantine_container: str = "supply-airlock-quarantine",
        target_sanitized_container: str = "supply-sources-sanitized",
        sanitized_blob_name_override: str | None = None,
    ) -> tuple[BlobClaimCheckReceipt, bytes]:
        """`Lane H1-A` (`<= 25 MiB`): Zero-`/tmp` streaming upload with inline `SHA-256` & `max_bytes` fence.

        Verified arrivals land in durable `{target_sanitized_container}/{tenant_id}/raw-verified/{sha256}.bin`
        (or `sanitized_blob_name_override`) so `24h` quarantine auto-purge rules never delete staged sources.
        """
        if tenant_id is None and (
            target_quarantine_container in CANONICAL_DEMAND_CONTAINERS
            or target_sanitized_container in CANONICAL_DEMAND_CONTAINERS
        ):
            raise PermissionError(
                "TENANT_ID_REQUIRED_FOR_DEMAND_VAULT: streaming quarantine upload requires explicit tenant_id."
            )
        if target_quarantine_container not in ALL_CANONICAL_VAULT_CONTAINERS:
            raise ValueError(f"Unsupported vault container '{target_quarantine_container}'.")
        if target_sanitized_container not in ALL_CANONICAL_VAULT_CONTAINERS:
            raise ValueError(f"Unsupported vault container '{target_sanitized_container}'.")

        norm_expected = expected_sha256_hex.strip().lower()
        if not _SHA256_HEX64_RE.match(norm_expected):
            raise ValueError(f"INVALID_EXPECTED_SHA256_HEX: {expected_sha256_hex!r}")

        container_name = target_sanitized_container
        raw_blob_name = (
            sanitized_blob_name_override
            if sanitized_blob_name_override is not None
            else f"{tenant_id}/raw-verified/{norm_expected}.bin"
        )
        if sanitized_blob_name_override is not None and norm_expected not in sanitized_blob_name_override.lower():
            raise ValueError(
                f"NON_CONTENT_ADDRESSED_BLOB_FORBIDDEN: sanitized_blob_name_override "
                f"'{sanitized_blob_name_override}' must embed content sha256 '{norm_expected}'."
            )
        blob_name = _enforce_tenant_blob_prefix_guard(
            container_name,
            raw_blob_name,
            tenant_id,
            auto_prefix_on_write=False,
        )
        _validate_container_and_blob_name(container_name, blob_name)

        from azure.core.exceptions import ResourceExistsError
        from azure.storage.blob import BlobBlock, ContentSettings

        blob_client = self._client.get_blob_client(container=container_name, blob=blob_name)
        already_exists = await blob_client.exists()

        hasher = hashlib.sha256()
        head_buf = bytearray()
        block_buf = bytearray()
        staged_blocks: list[BlobBlock] = []
        block_idx = 0
        total_bytes = 0

        async for chunk in chunk_iter:
            if not chunk:
                continue
            total_bytes += len(chunk)
            if total_bytes > max_bytes:
                raise BlobOversizeStreamError(
                    f"LANE_H1A_STREAM_OVERSIZE: streamed bytes ({total_bytes}) exceeded {max_bytes} ceiling."
                )
            hasher.update(chunk)
            if len(head_buf) < 1024:
                needed = 1024 - len(head_buf)
                head_buf.extend(chunk[:needed])

            if not already_exists:
                block_buf.extend(chunk)
                while len(block_buf) >= SAS_BLOCK_CHUNK_BYTES:
                    slice_bytes = bytes(block_buf[:SAS_BLOCK_CHUNK_BYTES])
                    del block_buf[:SAS_BLOCK_CHUNK_BYTES]
                    block_idx += 1
                    bid = _format_block_id(block_idx)
                    await blob_client.stage_block(block_id=bid, data=slice_bytes)
                    staged_blocks.append(BlobBlock(block_id=bid))

        if total_bytes <= 0:
            raise BlobOversizeStreamError("EMPTY_UPLOAD_STREAM: received 0 bytes.")

        computed_sha = hasher.hexdigest()
        if computed_sha != norm_expected:
            raise BlobDigestIntegrityError(
                f"CLIENT_SHA256_MISMATCH: declared={norm_expected} vs server_computed={computed_sha}."
            )

        claim_uri = f"blob://{container_name}/{blob_name}"
        etag_val: str | None = None
        ver_val: str | None = None

        if already_exists:
            props = await blob_client.get_blob_properties()
            etag_val = str(getattr(props, "etag", "")) or None
            ver_val = str(getattr(props, "version_id", "")) or None
        elif not staged_blocks:
            # Single-shot `<= 4 MiB` fast path (`1` Blob RTT, `overwrite=False`)
            try:
                resp = await blob_client.upload_blob(
                    bytes(block_buf),
                    overwrite=False,
                    content_settings=ContentSettings(content_type=content_type),
                    metadata={"sha256_hex": computed_sha},
                )
                etag_val = str(resp.get("etag")) if resp.get("etag") is not None else None
                ver_val = str(resp.get("version_id")) if resp.get("version_id") is not None else None
            except ResourceExistsError:
                props = await blob_client.get_blob_properties()
                etag_val = str(getattr(props, "etag", "")) or None
                ver_val = str(getattr(props, "version_id", "")) or None
        else:
            if block_buf:
                block_idx += 1
                bid = _format_block_id(block_idx)
                await blob_client.stage_block(block_id=bid, data=bytes(block_buf))
                staged_blocks.append(BlobBlock(block_id=bid))
            try:
                resp = await blob_client.commit_block_list(
                    staged_blocks,
                    content_settings=ContentSettings(content_type=content_type),
                    metadata={"sha256_hex": computed_sha},
                    if_none_match="*",
                )
                etag_val = str(resp.get("etag")) if resp.get("etag") is not None else None
                ver_val = str(resp.get("version_id")) if resp.get("version_id") is not None else None
            except ResourceExistsError:
                props = await blob_client.get_blob_properties()
                etag_val = str(getattr(props, "etag", "")) or None
                ver_val = str(getattr(props, "version_id", "")) or None

        receipt = BlobClaimCheckReceipt(
            container_name=container_name,
            blob_name=blob_name,
            claim_check_uri=claim_uri,
            sha256_hex=computed_sha,
            byte_length=total_bytes,
            content_type=content_type,
            etag=etag_val,
            version_id=ver_val,
        )
        return receipt, bytes(head_buf)

    async def mint_quarantine_upload_sas(
        self,
        *,
        tenant_id: UUID,
        upload_id: UUID,
        client_sha256_hex: str,
        ttl_minutes: int = 15,
        target_quarantine_container: str = "supply-airlock-quarantine",
    ) -> QuarantineSasGrant:
        """Mints a `15m` write-only (`sp=cw`) quarantine SAS URL (`User Delegation Key` in Azure, `0` AccountKey)."""
        from azure.storage.blob import BlobSasPermissions, generate_blob_sas

        container_name = target_quarantine_container
        if tenant_id is None and container_name in CANONICAL_DEMAND_CONTAINERS:
            raise PermissionError(
                f"TENANT_ID_REQUIRED_FOR_DEMAND_VAULT: SAS mint on '{container_name}' requires explicit tenant_id."
            )
        norm_sha = client_sha256_hex.strip().lower()
        if not _SHA256_HEX64_RE.match(norm_sha):
            raise ValueError(f"INVALID_CLIENT_SHA256_HEX: {client_sha256_hex!r}")
        staging_blob_name = f"staging/{tenant_id}/{upload_id}-{norm_sha}.bin"
        staging_blob_name = _enforce_tenant_blob_prefix_guard(
            container_name,
            staging_blob_name,
            tenant_id,
            auto_prefix_on_write=False,
        )
        _validate_container_and_blob_name(container_name, staging_blob_name)

        now_utc = datetime.now(timezone.utc)
        expires_at = now_utc + timedelta(minutes=max(1, ttl_minutes))
        account_name = str(getattr(self._client, "account_name", "") or _AZURITE_DEV_ACCOUNT_NAME)

        if self._is_azurite:
            assert_azurite_mode_never_runs_in_cloud("AZURITE_DEV_KEY", self._internal_endpoint)
            sas_token = generate_blob_sas(
                account_name=account_name,
                container_name=container_name,
                blob_name=staging_blob_name,
                account_key=_AZURITE_DEV_ACCOUNT_KEY,
                permission=BlobSasPermissions(create=True, write=True),
                expiry=expires_at,
                start=now_utc - timedelta(minutes=2),
            )
            base_ep = (self._internal_endpoint or f"http://localhost:10000/{account_name}").rstrip("/")
            internal_url = f"{base_ep}/{container_name}/{staging_blob_name}?{sas_token}"
            public_url = rewrite_internal_to_public_sas_url(
                internal_url,
                self._internal_endpoint,
                self._public_sas_endpoint,
            )
        else:
            udk = await self._get_cached_user_delegation_key(now_utc)
            sas_token = generate_blob_sas(
                account_name=account_name,
                container_name=container_name,
                blob_name=staging_blob_name,
                user_delegation_key=udk,
                permission=BlobSasPermissions(create=True, write=True),
                expiry=expires_at,
                start=now_utc - timedelta(minutes=2),
                protocol="https",
            )
            base_ep = (self._public_sas_endpoint or self._internal_endpoint or f"https://{account_name}.blob.core.windows.net").rstrip("/")
            public_url = f"{base_ep}/{container_name}/{staging_blob_name}?{sas_token}"

        return QuarantineSasGrant(
            container_name=container_name,
            staging_blob_name=staging_blob_name,
            sas_upload_url=public_url,
            expires_at_utc_iso=expires_at.isoformat(),
            block_chunk_bytes=SAS_BLOCK_CHUNK_BYTES,
        )

    async def verify_quarantine_staging_head_size(
        self,
        *,
        staging_blob_name: str,
        declared_byte_size: int,
        hard_max_bytes: int,
        tenant_id: UUID | None = None,
        target_quarantine_container: str = "supply-airlock-quarantine",
    ) -> int:
        """`0`-download `HEAD` size check at `/sas-commit` (`deletes oversize/mismatched blobs immediately`)."""
        container_name = target_quarantine_container
        staging_blob_name = _enforce_tenant_blob_prefix_guard(
            container_name,
            staging_blob_name,
            tenant_id,
            auto_prefix_on_write=False,
        )
        _validate_container_and_blob_name(container_name, staging_blob_name)
        blob_client = self._client.get_blob_client(container=container_name, blob=staging_blob_name)
        props = await blob_client.get_blob_properties()
        actual_size = int(getattr(props, "size", 0))
        if actual_size <= 0 or actual_size > hard_max_bytes or actual_size != declared_byte_size:
            await blob_client.delete_blob(delete_snapshots="include")
            raise BlobOversizeStreamError(
                f"SAS_COMMIT_HEAD_SIZE_VIOLATION: actual={actual_size}, declared={declared_byte_size}, max={hard_max_bytes}."
            )
        return actual_size

    async def stream_rehash_and_promote_quarantine_sas_blob(
        self,
        *,
        tenant_id: UUID,
        staging_blob_name: str,
        expected_sha256_hex: str,
        content_type: str,
        target_quarantine_container: str = "supply-airlock-quarantine",
        target_sanitized_container: str = "supply-sources-sanitized",
        sanitized_blob_name_override: str | None = None,
    ) -> tuple[BlobClaimCheckReceipt, bytes]:
        """`Stage W2` server-attested `SHA-256` verification + zero-reupload server-side copy promote (`Q-S1P-11`)."""
        from azure.core.exceptions import ResourceExistsError
        from azure.storage.blob import BlobSasPermissions, ContentSettings, generate_blob_sas

        quarantine_container = target_quarantine_container
        dest_container = target_sanitized_container
        norm_expected = expected_sha256_hex.strip().lower()
        if not _SHA256_HEX64_RE.match(norm_expected):
            raise ValueError(f"INVALID_EXPECTED_SHA256_HEX: {expected_sha256_hex!r}")
        raw_dest_blob_name = (
            sanitized_blob_name_override
            if sanitized_blob_name_override is not None
            else f"{tenant_id}/raw-verified/{norm_expected}.bin"
        )
        if norm_expected not in raw_dest_blob_name.lower():
            raise ValueError(
                f"NON_CONTENT_ADDRESSED_BLOB_FORBIDDEN: sanitized_blob_name_override '{raw_dest_blob_name}' "
                f"must embed content sha256 '{norm_expected}'."
            )
        staging_blob_name = _enforce_tenant_blob_prefix_guard(
            quarantine_container,
            staging_blob_name,
            tenant_id,
            auto_prefix_on_write=False,
        )
        dest_blob_name = _enforce_tenant_blob_prefix_guard(
            dest_container,
            raw_dest_blob_name,
            tenant_id,
            auto_prefix_on_write=False,
        )
        _validate_container_and_blob_name(quarantine_container, staging_blob_name)
        _validate_container_and_blob_name(dest_container, dest_blob_name)

        staging_client = self._client.get_blob_client(container=quarantine_container, blob=staging_blob_name)
        dest_client = self._client.get_blob_client(container=dest_container, blob=dest_blob_name)

        hasher = hashlib.sha256()
        head_buf = bytearray()
        total_bytes = 0
        max_bytes = 250 * 1024 * 1024

        try:
            stream = await staging_client.download_blob()
            async for raw_chunk in stream.chunks():
                if not raw_chunk:
                    continue
                chunk = bytes(raw_chunk)
                total_bytes += len(chunk)
                if total_bytes > max_bytes:
                    raise BlobOversizeStreamError(
                        f"STAGE_W2_SAS_OVERSIZE: streamed bytes ({total_bytes}) exceeded {max_bytes} ceiling."
                    )
                hasher.update(chunk)
                if len(head_buf) < 1024:
                    head_buf.extend(chunk[: 1024 - len(head_buf)])

            if total_bytes <= 0:
                raise BlobOversizeStreamError("STAGE_W2_SAS_EMPTY: staging blob has 0 bytes.")

            computed_sha = hasher.hexdigest()
            if computed_sha != norm_expected:
                raise BlobDigestIntegrityError(
                    f"STAGE_W2_SAS_SHA256_MISMATCH: declared={norm_expected} vs server_computed={computed_sha}."
                )

            etag_val: str | None = None
            ver_val: str | None = None
            if await dest_client.exists():
                props = await dest_client.get_blob_properties()
                etag_val = str(getattr(props, "etag", "")) or None
                ver_val = str(getattr(props, "version_id", "")) or None
            else:
                now_utc = datetime.now(timezone.utc)
                account_name = str(getattr(self._client, "account_name", "") or _AZURITE_DEV_ACCOUNT_NAME)
                if self._is_azurite:
                    assert_azurite_mode_never_runs_in_cloud("AZURITE_DEV_KEY", self._internal_endpoint)
                    read_sas = generate_blob_sas(
                        account_name=account_name,
                        container_name=quarantine_container,
                        blob_name=staging_blob_name,
                        account_key=_AZURITE_DEV_ACCOUNT_KEY,
                        permission=BlobSasPermissions(read=True),
                        expiry=now_utc + timedelta(minutes=5),
                        start=now_utc - timedelta(minutes=2),
                    )
                    base_ep = (self._internal_endpoint or f"http://localhost:10000/{account_name}").rstrip("/")
                    src_copy_url = f"{base_ep}/{quarantine_container}/{staging_blob_name}?{read_sas}"
                else:
                    udk = await self._get_cached_user_delegation_key(now_utc)
                    read_sas = generate_blob_sas(
                        account_name=account_name,
                        container_name=quarantine_container,
                        blob_name=staging_blob_name,
                        user_delegation_key=udk,
                        permission=BlobSasPermissions(read=True),
                        expiry=now_utc + timedelta(minutes=5),
                        start=now_utc - timedelta(minutes=2),
                        protocol="https",
                    )
                    base_ep = (
                        self._internal_endpoint
                        or self._public_sas_endpoint
                        or f"https://{account_name}.blob.core.windows.net"
                    ).rstrip("/")
                    src_copy_url = f"{base_ep}/{quarantine_container}/{staging_blob_name}?{read_sas}"

                try:
                    # Synchronous intra-account Put Blob From URL (<= 256 MiB): 0 worker re-upload bytes!
                    resp = await dest_client.upload_blob_from_url(
                        source_url=src_copy_url,
                        overwrite=False,
                        metadata={"sha256_hex": computed_sha},
                    )
                    await dest_client.set_http_headers(
                        content_settings=ContentSettings(content_type=content_type)
                    )
                    etag_val = str(resp.get("etag")) if isinstance(resp, dict) and resp.get("etag") else None
                    ver_val = str(resp.get("version_id")) if isinstance(resp, dict) and resp.get("version_id") else None
                except ResourceExistsError:
                    props = await dest_client.get_blob_properties()
                    etag_val = str(getattr(props, "etag", "")) or None
                    ver_val = str(getattr(props, "version_id", "")) or None
        except (BlobDigestIntegrityError, BlobOversizeStreamError, ValueError, TypeError):
            # The upload itself is bad (wrong digest, empty, oversize, rejected content): retrying
            # cannot succeed, so the staging blob is removed. Any other failure (timeout,
            # throttling, key fetch, header update) leaves it in place so the commit can be retried.
            try:
                await staging_client.delete_blob(delete_snapshots="include")
            except Exception:
                logger.warning(
                    "Failed deleting quarantine staging blob '%s/%s' after promotion error",
                    quarantine_container,
                    staging_blob_name,
                    exc_info=True,
                )
            raise

        try:
            await staging_client.delete_blob(delete_snapshots="include")
        except Exception:
            logger.warning(
                "Failed deleting quarantine staging blob '%s/%s' after successful promotion",
                quarantine_container,
                staging_blob_name,
                exc_info=True,
            )

        receipt = BlobClaimCheckReceipt(
            container_name=dest_container,
            blob_name=dest_blob_name,
            claim_check_uri=f"blob://{dest_container}/{dest_blob_name}",
            sha256_hex=computed_sha,
            byte_length=total_bytes,
            content_type=content_type,
            etag=etag_val,
            version_id=ver_val,
        )
        return receipt, bytes(head_buf)

    async def get_claim_check_bytes(
        self,
        *,
        container_name: str,
        blob_name: str,
        version_id: str | None = None,
        tenant_id: UUID | None = None,
    ) -> bytes:
        blob_name = _enforce_tenant_blob_prefix_guard(container_name, blob_name, tenant_id)
        _validate_container_and_blob_name(container_name, blob_name)
        blob_client = self._client.get_blob_client(container=container_name, blob=blob_name)
        stream: Any = None
        try:
            stream = await asyncio.wait_for(
                blob_client.download_blob(version_id=version_id),
                timeout=35.0,
            )
            data = bytes(await asyncio.wait_for(stream.readall(), timeout=35.0))
        except BaseException:
            if stream is not None:
                _close_stream_internal_response_quietly(stream)
            raise
        props = stream.properties
        meta = dict(getattr(props, "metadata", None) or {})
        expected_sha = meta.get("sha256_hex")
        if expected_sha and hashlib.sha256(data).hexdigest() != expected_sha.lower():
            raise BlobDigestIntegrityError(
                f"SHA-256 mismatch on blob://{container_name}/{blob_name}: expected {expected_sha}."
            )
        return data

    async def delete_unsealed_blob(
        self,
        *,
        container_name: str,
        blob_name: str,
        tenant_id: UUID | None = None,
    ) -> None:
        blob_name = _enforce_tenant_blob_prefix_guard(container_name, blob_name, tenant_id)
        _validate_container_and_blob_name(container_name, blob_name)
        if container_name == "supply-worm-templates":
            raise BlobWormImmutableError(
                f"FLAT_HASH_WORM_TEMPLATE_DELETE_FORBIDDEN: direct delete_unsealed_blob is forbidden on shared "
                f"flat-hash container 'supply-worm-templates' ({blob_name}); orphan sweep deferred to M6-FS2."
            )
        blob_client = self._client.get_blob_client(container=container_name, blob=blob_name)
        props = await blob_client.get_blob_properties()
        meta = dict(getattr(props, "metadata", None) or {})
        immutability = getattr(props, "immutability_policy", None)
        expiry = getattr(immutability, "expiry_time", None) if immutability is not None else None
        if expiry is not None or meta.get("worm_retain_until_utc"):
            raise BlobWormImmutableError(
                f"409_ARTIFACT_SEALED_IN_EPOCH_WORM: blob://{container_name}/{blob_name} is sealed and cannot be deleted."
            )
        await blob_client.delete_blob()

    async def arm_epoch_worm_lock(
        self,
        *,
        container_name: str,
        blob_name: str,
        version_id: str | None,
        retain_until_utc_iso: str,
        lock_mode: Any = "UNLOCKED",
    ) -> BlobClaimCheckReceipt:
        _validate_container_and_blob_name(container_name, blob_name)
        raw_mode = getattr(lock_mode, "value", lock_mode)
        norm_mode = str(raw_mode).strip().upper()
        if norm_mode not in ("LOCKED", "UNLOCKED"):
            raise ValueError(
                f"INVALID_WORM_LOCK_MODE: {lock_mode!r}; expected 'LOCKED' or 'UNLOCKED'."
            )

        blob_client = self._client.get_blob_client(container=container_name, blob=blob_name)
        props = await blob_client.get_blob_properties(version_id=version_id)
        meta = dict(getattr(props, "metadata", None) or {})
        sha256_hex = str(meta.get("sha256_hex") or ("0" * 64))
        size = int(getattr(props, "size", 0))
        ctype = str(getattr(getattr(props, "content_settings", None), "content_type", None) or "application/octet-stream")
        etag = str(getattr(props, "etag", "")) or None
        resolved_ver = version_id or (str(getattr(props, "version_id", "")) or None)

        if self._is_azurite:
            # Q-S1P-19 § 1.3(4): Azurite returns 501 on set_immutability_policy; stamp metadata fence!
            updated_meta = {
                **meta,
                "worm_retain_until_utc": retain_until_utc_iso,
                "worm_lock_mode": norm_mode,
            }
            await blob_client.set_blob_metadata(metadata=updated_meta)
        else:
            from azure.storage.blob import BlobImmutabilityPolicyMode, ImmutabilityPolicy

            policy_mode = (
                BlobImmutabilityPolicyMode.LOCKED
                if norm_mode == "LOCKED"
                else BlobImmutabilityPolicyMode.UNLOCKED
            )
            retain_dt = datetime.fromisoformat(retain_until_utc_iso.replace("Z", "+00:00"))
            await blob_client.set_immutability_policy(
                immutability_policy=ImmutabilityPolicy(
                    expiry_time=retain_dt,
                    policy_mode=policy_mode,
                ),
                version_id=resolved_ver,
            )

        return BlobClaimCheckReceipt(
            container_name=container_name,
            blob_name=blob_name,
            claim_check_uri=f"blob://{container_name}/{blob_name}",
            sha256_hex=sha256_hex,
            byte_length=size,
            content_type=ctype,
            etag=etag,
            version_id=resolved_ver,
            worm_retained_until_utc=retain_until_utc_iso,
        )

    def store_claim_check_artifact(
        self,
        filename: str,
        content_bytes: bytes,
        *,
        tenant_id: UUID | None = None,
        container_name: str = "demand-rfq-sanitized",
    ) -> tuple[str, str]:
        """Sync `ArtifactBlobVaultPort` bridge failing closed if invoked inside a running event loop."""
        del filename
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            receipt = asyncio.run(
                self.put_claim_check_blob(
                    container_name=container_name,
                    content_bytes=content_bytes,
                    tenant_id=tenant_id,
                )
            )
            return receipt.claim_check_uri, receipt.sha256_hex
        raise RuntimeError(
            "ASYNC_EVENT_LOOP_ACTIVE: call `await put_claim_check_blob(...)` instead of sync `store_claim_check_artifact`."
        )

    def resolve_claim_check_bytes(
        self,
        claim_check_uri: str,
        *,
        tenant_id: UUID | None = None,
    ) -> bytes:
        """Sync `ArtifactBlobVaultPort` bridge parsing `blob://<container>/<blob_name>` and failing closed in async loops."""
        raw_uri = claim_check_uri.strip()
        if not raw_uri.startswith("blob://"):
            raise ValueError(f"INVALID_CLAIM_CHECK_URI: expected 'blob://<container>/<blob_name>', got {claim_check_uri!r}.")
        remainder = raw_uri[len("blob://") :]
        if "/" not in remainder:
            raise ValueError(f"INVALID_CLAIM_CHECK_URI: missing blob path in {claim_check_uri!r}.")
        container_name, blob_name = remainder.split("/", 1)
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            return asyncio.run(
                self.get_claim_check_bytes(
                    container_name=container_name,
                    blob_name=blob_name,
                    tenant_id=tenant_id,
                )
            )
        raise RuntimeError(
            "ASYNC_EVENT_LOOP_ACTIVE: call `await get_claim_check_bytes(...)` instead of sync `resolve_claim_check_bytes`."
        )


AzureBlobVaultAdapter = AzureBlobClaimCheckVaultAdapter

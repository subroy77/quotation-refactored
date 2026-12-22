"""Composition-Root Explicit 4-Shape Port Trace Interceptor (`src/bootstrap/port_trace_interceptor.py`).

Compliant with `architecture_manifest.json:82-97` (`composition_root`):
- `0` `float` literals/annotations (integer `time.monotonic_ns() // 1000` microseconds)
- `0` `typing.Any`
- `0` `getattr` / `inspect.signature` dynamic dispatch (`S5` / `D5` cleanroom mandate)
- `0` relative imports
- Handles all 4 Ring 3A port method shapes explicitly:
  1. Synchronous call (`trace_sync_port_call`)
  2. Async coroutine (`trace_async_port_call`)
  3. Async generator (`trace_async_gen_port_call`)
  4. Async context manager (`trace_async_cm_port_call`)
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Awaitable, Callable, Mapping
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from datetime import datetime, timezone
import asyncio
import time
from typing import TypeVar
from uuid import UUID

from src.core.contexts.platform_operations.finops_calculator import (
    FinOpsSummaryRollup,
    FinOpsUsageLedgerRecord,
    FinOpsUsagePulseInput,
    RateCardSnapshot,
)
from src.core.ports.driven.catalog_ingestion_ports import (
    QuarantineSasGrant,
)
from src.core.ports.driven.platform_observability_and_ops_ports import (
    EntraTidTenantResolverPort,
)
from src.core.ports.driven.platform_vault_finops_worm_ports import (
    BlobClaimCheckReceipt,
    CatalogBlobVaultPort,
    FinOpsTelemetryPort,
    GovernanceWormNotaryPort,
)
from src.core.shared_kernel.workflow_trace_contracts import (
    RingLayerKind,
    TraceDetailLevel,
    TracePropagationContext,
    bind_active_trace_context,
    build_span_envelope_from_context,
    get_active_trace_context,
    get_observed_wal_lsn,
    record_span_in_active_buffer,
    reset_active_trace_context,
)
from src.core.shared_kernel.worm_ledger import (
    WormChainVerificationReport,
    WormGovernanceLedgerRow,
    WormGovernancePinInput,
)

_T = TypeVar("_T")


def _classify_exception_status(exc: BaseException) -> tuple[str, str]:
    exc_name = type(exc).__name__
    # Cancellation and an early-closed stream are how a caller stops waiting, not port failures.
    if isinstance(exc, (asyncio.CancelledError, GeneratorExit)):
        return "OK", exc_name
    # Classified by exception type or an explicit HTTP status attribute, never by digits that
    # happen to appear in the message (ids, counts and hashes contain "409" and "429" too).
    http_status = getattr(exc, "status_code", None)
    if isinstance(http_status, bool) or not isinstance(http_status, int):
        http_status = None
    if "Conflict" in exc_name or "Stale" in exc_name or http_status == 409:
        return "CONFLICT_409", exc_name
    if "RateLimit" in exc_name or "TooManyRequests" in exc_name or http_status == 429:
        return "RATE_LIMITED", exc_name
    if "Abstain" in exc_name:
        return "ABSTAINED", exc_name
    return "ERROR", exc_name


def _emit_child_span(
    child_ctx: TracePropagationContext,
    *,
    service_name: str,
    ring_layer: RingLayerKind,
    port_or_stage: str,
    operation_name: str,
    started_at_utc: datetime,
    start_ns: int,
    status_code: str,
    input_summary: Mapping[str, object] | None = None,
    output_summary: Mapping[str, object] | None = None,
    error_code: str | None = None,
) -> None:
    if child_ctx.trace_detail_level is TraceDetailLevel.MINIMAL_ERRORS and status_code == "OK":
        return
    duration_us = max(0, (time.monotonic_ns() - start_ns) // 1000)
    span = build_span_envelope_from_context(
        child_ctx,
        service_name=service_name,
        ring_layer=ring_layer,
        port_or_stage=port_or_stage,
        operation_name=operation_name,
        status_code=status_code,
        started_at_utc=started_at_utc,
        duration_us=duration_us,
        wal_lsn_after=get_observed_wal_lsn(),
        input_summary=input_summary,
        output_summary=output_summary,
        error_code=error_code,
    )
    if span is not None:
        record_span_in_active_buffer(span)


def trace_sync_port_call(
    *,
    service_name: str,
    ring_layer: RingLayerKind,
    port_or_stage: str,
    operation_name: str,
    fn: Callable[[], _T],
    input_summary: Mapping[str, object] | None = None,
) -> _T:
    """Shape 1: Synchronous Ring 3A port call wrapper (`0` floats, `0` reflection)."""
    parent_ctx = get_active_trace_context()
    if parent_ctx is None:
        return fn()
    child_ctx = parent_ctx.child_context()
    token = bind_active_trace_context(child_ctx)
    started_at_utc = datetime.now(timezone.utc)
    start_ns = time.monotonic_ns()
    status_code = "OK"
    error_code: str | None = None
    try:
        return fn()
    except BaseException as exc:
        status_code, error_code = _classify_exception_status(exc)
        raise
    finally:
        reset_active_trace_context(token)
        _emit_child_span(
            child_ctx,
            service_name=service_name,
            ring_layer=ring_layer,
            port_or_stage=port_or_stage,
            operation_name=operation_name,
            started_at_utc=started_at_utc,
            start_ns=start_ns,
            status_code=status_code,
            input_summary=input_summary,
            error_code=error_code,
        )


async def trace_async_port_call(
    *,
    service_name: str,
    ring_layer: RingLayerKind,
    port_or_stage: str,
    operation_name: str,
    coro_factory: Callable[[], Awaitable[_T]],
    input_summary: Mapping[str, object] | None = None,
) -> _T:
    """Shape 2: Async coroutine Ring 3A port call wrapper (`0` floats, `0` reflection)."""
    parent_ctx = get_active_trace_context()
    if parent_ctx is None:
        return await coro_factory()
    child_ctx = parent_ctx.child_context()
    token = bind_active_trace_context(child_ctx)
    started_at_utc = datetime.now(timezone.utc)
    start_ns = time.monotonic_ns()
    status_code = "OK"
    error_code: str | None = None
    try:
        return await coro_factory()
    except BaseException as exc:
        status_code, error_code = _classify_exception_status(exc)
        raise
    finally:
        reset_active_trace_context(token)
        _emit_child_span(
            child_ctx,
            service_name=service_name,
            ring_layer=ring_layer,
            port_or_stage=port_or_stage,
            operation_name=operation_name,
            started_at_utc=started_at_utc,
            start_ns=start_ns,
            status_code=status_code,
            input_summary=input_summary,
            error_code=error_code,
        )


async def trace_async_gen_port_call(
    *,
    service_name: str,
    ring_layer: RingLayerKind,
    port_or_stage: str,
    operation_name: str,
    gen_factory: Callable[[], AsyncIterator[_T]],
    input_summary: Mapping[str, object] | None = None,
) -> AsyncIterator[_T]:
    """Shape 3: Async generator / streaming Ring 3A port wrapper preserving context across yields."""
    parent_ctx = get_active_trace_context()
    if parent_ctx is None:
        async for item in gen_factory():
            yield item
        return
    child_ctx = parent_ctx.child_context()
    started_at_utc = datetime.now(timezone.utc)
    start_ns = time.monotonic_ns()
    yielded_count = 0
    status_code = "OK"
    error_code: str | None = None
    iterator = gen_factory()
    try:
        while True:
            token = bind_active_trace_context(child_ctx)
            try:
                item = await anext(iterator)
            except StopAsyncIteration:
                break
            finally:
                reset_active_trace_context(token)
            yielded_count += 1
            yield item
    except BaseException as exc:
        status_code, error_code = _classify_exception_status(exc)
        raise
    finally:
        _emit_child_span(
            child_ctx,
            service_name=service_name,
            ring_layer=ring_layer,
            port_or_stage=port_or_stage,
            operation_name=operation_name,
            started_at_utc=started_at_utc,
            start_ns=start_ns,
            status_code=status_code,
            input_summary=input_summary,
            output_summary={"yielded_chunks": yielded_count},
            error_code=error_code,
        )


@asynccontextmanager
async def trace_async_cm_port_call(
    *,
    service_name: str,
    ring_layer: RingLayerKind,
    port_or_stage: str,
    operation_name: str,
    cm_factory: Callable[[], AbstractAsyncContextManager[_T]],
    input_summary: Mapping[str, object] | None = None,
) -> AsyncIterator[_T]:
    """Shape 4: Async context-manager Ring 3A port wrapper (`async with` UoW / lock / stream)."""
    parent_ctx = get_active_trace_context()
    if parent_ctx is None:
        async with cm_factory() as resource:
            yield resource
        return
    child_ctx = parent_ctx.child_context()
    token = bind_active_trace_context(child_ctx)
    started_at_utc = datetime.now(timezone.utc)
    start_ns = time.monotonic_ns()
    status_code = "OK"
    error_code: str | None = None
    try:
        async with cm_factory() as resource:
            yield resource
    except BaseException as exc:
        status_code, error_code = _classify_exception_status(exc)
        raise
    finally:
        reset_active_trace_context(token)
        _emit_child_span(
            child_ctx,
            service_name=service_name,
            ring_layer=ring_layer,
            port_or_stage=port_or_stage,
            operation_name=operation_name,
            started_at_utc=started_at_utc,
            start_ns=start_ns,
            status_code=status_code,
            input_summary=input_summary,
            error_code=error_code,
        )


class TracedCatalogBlobVaultProxy:
    """Explicitly typed tracing proxy over `CatalogBlobVaultPort`, `QuarantineUploadVaultPort`, & `ArtifactBlobVaultPort` (`0` reflection)."""

    def __init__(
        self,
        inner: CatalogBlobVaultPort,
        *,
        service_name: str = "platform-workbench-api",
    ) -> None:
        self._inner = inner
        self._service_name = service_name

    @property
    def circuit_breaker(self) -> object:
        return self._inner.circuit_breaker  # type: ignore[attr-defined]

    async def put_claim_check_blob(
        self,
        *,
        container_name: str,
        content_bytes: bytes,
        content_type: str = "application/octet-stream",
        blob_name_override: str | None = None,
        tenant_id: UUID | None = None,
    ) -> BlobClaimCheckReceipt:
        return await trace_async_port_call(
            service_name=self._service_name,
            ring_layer=RingLayerKind.BLOB_VAULT,
            port_or_stage="CatalogBlobVaultPort",
            operation_name="put_claim_check_blob",
            input_summary={
                "container_name": container_name,
                "byte_length": len(content_bytes),
                "content_type": content_type,
            },
            coro_factory=lambda: self._inner.put_claim_check_blob(
                container_name=container_name,
                content_bytes=content_bytes,
                content_type=content_type,
                blob_name_override=blob_name_override,
                tenant_id=tenant_id,
            ),
        )

    async def get_claim_check_bytes(
        self,
        *,
        container_name: str,
        blob_name: str,
        version_id: str | None = None,
        tenant_id: UUID | None = None,
    ) -> bytes:
        return await trace_async_port_call(
            service_name=self._service_name,
            ring_layer=RingLayerKind.BLOB_VAULT,
            port_or_stage="CatalogBlobVaultPort",
            operation_name="get_claim_check_bytes",
            input_summary={"container_name": container_name, "blob_name": blob_name},
            coro_factory=lambda: self._inner.get_claim_check_bytes(
                container_name=container_name,
                blob_name=blob_name,
                version_id=version_id,
                tenant_id=tenant_id,
            ),
        )

    async def delete_unsealed_blob(
        self,
        *,
        container_name: str,
        blob_name: str,
        tenant_id: UUID | None = None,
    ) -> None:
        await trace_async_port_call(
            service_name=self._service_name,
            ring_layer=RingLayerKind.BLOB_VAULT,
            port_or_stage="CatalogBlobVaultPort",
            operation_name="delete_unsealed_blob",
            input_summary={"container_name": container_name, "blob_name": blob_name},
            coro_factory=lambda: self._inner.delete_unsealed_blob(
                container_name=container_name,
                blob_name=blob_name,
                tenant_id=tenant_id,
            ),
        )

    async def arm_epoch_worm_lock(
        self,
        *,
        container_name: str,
        blob_name: str,
        version_id: str | None,
        retain_until_utc_iso: str,
        lock_mode: object | None = None,
    ) -> BlobClaimCheckReceipt:
        return await trace_async_port_call(
            service_name=self._service_name,
            ring_layer=RingLayerKind.BLOB_VAULT,
            port_or_stage="CatalogBlobVaultPort",
            operation_name="arm_epoch_worm_lock",
            input_summary={
                "container_name": container_name,
                "blob_name": blob_name,
                "retain_until_utc_iso": retain_until_utc_iso,
            },
            coro_factory=(
                (
                    lambda: self._inner.arm_epoch_worm_lock(
                        container_name=container_name,
                        blob_name=blob_name,
                        version_id=version_id,
                        retain_until_utc_iso=retain_until_utc_iso,
                    )
                )
                if lock_mode is None
                else (
                    lambda: self._inner.arm_epoch_worm_lock(  # type: ignore[call-arg]
                        container_name=container_name,
                        blob_name=blob_name,
                        version_id=version_id,
                        retain_until_utc_iso=retain_until_utc_iso,
                        lock_mode=lock_mode,
                    )
                )
            ),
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
        return await trace_async_port_call(
            service_name=self._service_name,
            ring_layer=RingLayerKind.BLOB_VAULT,
            port_or_stage="QuarantineUploadVaultPort",
            operation_name="stream_quarantine_blob_verified",
            input_summary={
                "target_quarantine_container": target_quarantine_container,
                "target_sanitized_container": target_sanitized_container,
                "max_bytes": max_bytes,
            },
            coro_factory=lambda: self._inner.stream_quarantine_blob_verified(  # type: ignore[attr-defined]
                tenant_id=tenant_id,
                expected_sha256_hex=expected_sha256_hex,
                max_bytes=max_bytes,
                content_type=content_type,
                chunk_iter=chunk_iter,
                target_quarantine_container=target_quarantine_container,
                target_sanitized_container=target_sanitized_container,
                sanitized_blob_name_override=sanitized_blob_name_override,
            ),
        )

    async def mint_quarantine_upload_sas(
        self,
        *,
        tenant_id: UUID,
        upload_id: UUID,
        client_sha256_hex: str,
        ttl_minutes: int = 15,
        target_quarantine_container: str = "supply-airlock-quarantine",
    ) -> QuarantineSasGrant:
        return await trace_async_port_call(
            service_name=self._service_name,
            ring_layer=RingLayerKind.BLOB_VAULT,
            port_or_stage="QuarantineUploadVaultPort",
            operation_name="mint_quarantine_upload_sas",
            input_summary={
                "target_quarantine_container": target_quarantine_container,
                "ttl_minutes": ttl_minutes,
            },
            coro_factory=lambda: self._inner.mint_quarantine_upload_sas(  # type: ignore[attr-defined]
                tenant_id=tenant_id,
                upload_id=upload_id,
                client_sha256_hex=client_sha256_hex,
                ttl_minutes=ttl_minutes,
                target_quarantine_container=target_quarantine_container,
            ),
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
        return await trace_async_port_call(
            service_name=self._service_name,
            ring_layer=RingLayerKind.BLOB_VAULT,
            port_or_stage="QuarantineUploadVaultPort",
            operation_name="verify_quarantine_staging_head_size",
            input_summary={
                "target_quarantine_container": target_quarantine_container,
                "declared_byte_size": declared_byte_size,
            },
            coro_factory=lambda: self._inner.verify_quarantine_staging_head_size(  # type: ignore[attr-defined]
                staging_blob_name=staging_blob_name,
                declared_byte_size=declared_byte_size,
                hard_max_bytes=hard_max_bytes,
                tenant_id=tenant_id,
                target_quarantine_container=target_quarantine_container,
            ),
        )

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
        return await trace_async_port_call(
            service_name=self._service_name,
            ring_layer=RingLayerKind.BLOB_VAULT,
            port_or_stage="QuarantineUploadVaultPort",
            operation_name="stream_rehash_and_promote_quarantine_sas_blob",
            input_summary={
                "target_quarantine_container": target_quarantine_container,
                "target_sanitized_container": target_sanitized_container,
            },
            coro_factory=lambda: self._inner.stream_rehash_and_promote_quarantine_sas_blob(  # type: ignore[attr-defined]
                tenant_id=tenant_id,
                staging_blob_name=staging_blob_name,
                expected_sha256_hex=expected_sha256_hex,
                content_type=content_type,
                target_quarantine_container=target_quarantine_container,
                target_sanitized_container=target_sanitized_container,
                sanitized_blob_name_override=sanitized_blob_name_override,
            ),
        )

    def store_claim_check_artifact(
        self,
        filename: str,
        content_bytes: bytes,
        *,
        tenant_id: UUID | None = None,
        container_name: str = "demand-rfq-sanitized",
    ) -> tuple[str, str]:
        return trace_sync_port_call(
            service_name=self._service_name,
            ring_layer=RingLayerKind.BLOB_VAULT,
            port_or_stage="ArtifactBlobVaultPort",
            operation_name="store_claim_check_artifact",
            input_summary={"container_name": container_name, "byte_length": len(content_bytes)},
            fn=lambda: self._inner.store_claim_check_artifact(  # type: ignore[attr-defined]
                filename,
                content_bytes,
                tenant_id=tenant_id,
                container_name=container_name,
            ),
        )

    def resolve_claim_check_bytes(
        self,
        claim_check_uri: str,
        *,
        tenant_id: UUID | None = None,
    ) -> bytes:
        return trace_sync_port_call(
            service_name=self._service_name,
            ring_layer=RingLayerKind.BLOB_VAULT,
            port_or_stage="ArtifactBlobVaultPort",
            operation_name="resolve_claim_check_bytes",
            input_summary={"claim_check_uri": claim_check_uri},
            fn=lambda: self._inner.resolve_claim_check_bytes(  # type: ignore[attr-defined]
                claim_check_uri,
                tenant_id=tenant_id,
            ),
        )


class TracedGovernanceWormNotaryProxy:
    """Explicitly typed tracing proxy over `GovernanceWormNotaryPort` (preserving sync `sign_jcs_payload_raw`)."""

    def __init__(
        self,
        inner: GovernanceWormNotaryPort,
        *,
        service_name: str = "platform-workbench-api",
    ) -> None:
        self._inner = inner
        self._service_name = service_name

    @property
    def key_role_scope(self) -> str:
        return self._inner.key_role_scope

    @property
    def active_key_id(self) -> str:
        return self._inner.active_key_id

    @property
    def active_public_key_hex(self) -> str:
        return self._inner.active_public_key_hex

    def sign_jcs_payload_raw(self, payload_jcs_bytes: bytes) -> tuple[str, str, str]:
        return trace_sync_port_call(
            service_name=self._service_name,
            ring_layer=RingLayerKind.WORM_NOTARY,
            port_or_stage="GovernanceWormNotaryPort",
            operation_name="sign_jcs_payload_raw",
            input_summary={"payload_byte_length": len(payload_jcs_bytes)},
            fn=lambda: self._inner.sign_jcs_payload_raw(payload_jcs_bytes),
        )

    async def append_signed_governance_pin(
        self,
        pin_input: WormGovernancePinInput,
    ) -> WormGovernanceLedgerRow:
        return await trace_async_port_call(
            service_name=self._service_name,
            ring_layer=RingLayerKind.WORM_NOTARY,
            port_or_stage="GovernanceWormNotaryPort",
            operation_name="append_signed_governance_pin",
            input_summary={"event_type": str(pin_input.event_type)},
            coro_factory=lambda: self._inner.append_signed_governance_pin(pin_input),
        )

    async def append_signed_governance_pin_in_cur(
        self,
        cur: object,
        pin_input: WormGovernancePinInput,
    ) -> WormGovernanceLedgerRow:
        return await trace_async_port_call(
            service_name=self._service_name,
            ring_layer=RingLayerKind.WORM_NOTARY,
            port_or_stage="GovernanceWormNotaryPort",
            operation_name="append_signed_governance_pin_in_cur",
            input_summary={"event_type": str(pin_input.event_type)},
            coro_factory=lambda: self._inner.append_signed_governance_pin_in_cur(  # type: ignore[attr-defined]
                cur,
                pin_input,
            ),
        )

    async def list_and_verify_recent_pins(
        self,
        tenant_id: UUID,
        *,
        limit: int = 25,
        offset: int = 0,
        event_type: str | None = None,
        search_query: str | None = None,
    ) -> tuple[tuple[WormGovernanceLedgerRow, ...], WormChainVerificationReport]:
        return await trace_async_port_call(
            service_name=self._service_name,
            ring_layer=RingLayerKind.WORM_NOTARY,
            port_or_stage="GovernanceWormNotaryPort",
            operation_name="list_and_verify_recent_pins",
            input_summary={"limit": limit, "offset": offset, "event_type": event_type},
            coro_factory=lambda: self._inner.list_and_verify_recent_pins(
                tenant_id,
                limit=limit,
                offset=offset,
                event_type=event_type,
                search_query=search_query,
            ),
        )


class TracedFinOpsTelemetryProxy:
    """Explicitly typed tracing proxy over `FinOpsTelemetryPort`."""

    def __init__(
        self,
        inner: FinOpsTelemetryPort,
        *,
        service_name: str = "platform-workbench-api",
    ) -> None:
        self._inner = inner
        self._service_name = service_name

    async def get_rate_card(self, rate_card_id: str) -> RateCardSnapshot:
        return await trace_async_port_call(
            service_name=self._service_name,
            ring_layer=RingLayerKind.RING_3A_DRIVEN_PORT,
            port_or_stage="FinOpsTelemetryPort",
            operation_name="get_rate_card",
            input_summary={"rate_card_id": rate_card_id},
            coro_factory=lambda: self._inner.get_rate_card(rate_card_id),
        )

    async def record_usage_pulse_autocommit(
        self,
        pulse: FinOpsUsagePulseInput,
    ) -> FinOpsUsageLedgerRecord:
        return await trace_async_port_call(
            service_name=self._service_name,
            ring_layer=RingLayerKind.RING_3A_DRIVEN_PORT,
            port_or_stage="FinOpsTelemetryPort",
            operation_name="record_usage_pulse_autocommit",
            input_summary={
                "economic_plane": str(pulse.economic_plane),
                "operation_stage": str(pulse.operation_stage),
            },
            coro_factory=lambda: self._inner.record_usage_pulse_autocommit(pulse),
        )

    async def get_tenant_finops_summary(
        self,
        tenant_id: UUID,
        *,
        recent_limit: int = 20,
    ) -> tuple[FinOpsSummaryRollup, tuple[FinOpsUsageLedgerRecord, ...]]:
        return await trace_async_port_call(
            service_name=self._service_name,
            ring_layer=RingLayerKind.RING_3A_DRIVEN_PORT,
            port_or_stage="FinOpsTelemetryPort",
            operation_name="get_tenant_finops_summary",
            input_summary={"recent_limit": recent_limit},
            coro_factory=lambda: self._inner.get_tenant_finops_summary(
                tenant_id,
                recent_limit=recent_limit,
            ),
        )


class TracedEntraTidTenantResolverProxy:
    """Explicitly typed tracing proxy over async `EntraTidTenantResolverPort`."""

    def __init__(
        self,
        inner: EntraTidTenantResolverPort,
        *,
        service_name: str = "platform-workbench-api",
    ) -> None:
        self._inner = inner
        self._service_name = service_name

    async def resolve_tenant_id_async(self, entra_tid: UUID) -> UUID | None:
        return await trace_async_port_call(
            service_name=self._service_name,
            ring_layer=RingLayerKind.PG16_SQL,
            port_or_stage="EntraTidTenantResolverPort",
            operation_name="resolve_tenant_id_async",
            input_summary={"entra_tid": str(entra_tid)},
            coro_factory=lambda: self._inner.resolve_tenant_id_async(entra_tid),
        )


__all__: tuple[str, ...] = (
    "TracedCatalogBlobVaultProxy",
    "TracedEntraTidTenantResolverProxy",
    "TracedFinOpsTelemetryProxy",
    "TracedGovernanceWormNotaryProxy",
    "trace_async_cm_port_call",
    "trace_async_gen_port_call",
    "trace_async_port_call",
    "trace_sync_port_call",
)

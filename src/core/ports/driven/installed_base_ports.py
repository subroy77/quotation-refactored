"""Ring 3A Driven Port for Tenant & Buyer-Scoped Installed-Base Asset History Lookups (`Q-DS-13`).

Pure Python 3.12 Protocol, StrEnum, and frozen DTO (`0` external SDKs, `0` floats, `0` `Any`, `0` mutable fields).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from enum import StrEnum
from typing import Protocol, runtime_checkable
from uuid import UUID

from src.core.shared_kernel.primitives import TenantId


class InstalledBaseLookupConfidence(StrEnum):
    """Exact verification grade of an installed-base historical asset lookup."""

    EXACT_SERIAL_OR_WO_MATCH = "EXACT_SERIAL_OR_WO_MATCH"
    BUYER_PO_REFERENCE_MATCH = "BUYER_PO_REFERENCE_MATCH"
    NOT_FOUND_REQUIRES_NAMEPLATE_RFI = "NOT_FOUND_REQUIRES_NAMEPLATE_RFI"


@dataclass(frozen=True, slots=True)
class InstalledBaseAssetRecord:
    """Immutable historical site asset hydrated under tenant FORCE RLS and strict buyer_account_id scope."""

    asset_uuid: UUID
    tenant_id: TenantId
    buyer_account_id: UUID | None
    serial_number: str | None
    work_order_ref: str | None
    prior_quote_ref: str | None
    original_family_code: str
    original_model_code: str
    decoded_slot_pairs: tuple[tuple[str, str], ...]
    original_supply_date: date | None
    lookup_confidence: InstalledBaseLookupConfidence


@runtime_checkable
class InstalledBaseHistoryPort(Protocol):
    """Async read-only port resolving site serial numbers, work orders & prior POs under FORCE RLS.

    Fail-closed contract:
    - If `buyer_account_id is None`, implementations MUST return `()` immediately with 0 DB queries
      (never matching `NULL IS NOT DISTINCT FROM NULL` across unlinked customer accounts).
    - On 0 verified matches, implementations MUST return `()` (never fabricating a sentinel
      `InstalledBaseAssetRecord`); callers map `()` -> `NOT_FOUND_REQUIRES_NAMEPLATE_RFI`.
    """

    async def lookup_by_serial_or_work_order_async(
        self,
        *,
        tenant_id: TenantId,
        buyer_account_id: UUID | None,
        serial_number: str | None = None,
        work_order_ref: str | None = None,
        prior_quote_ref: str | None = None,
    ) -> tuple[InstalledBaseAssetRecord, ...]: ...


__all__: tuple[str, ...] = (
    "InstalledBaseAssetRecord",
    "InstalledBaseHistoryPort",
    "InstalledBaseLookupConfidence",
)

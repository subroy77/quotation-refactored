"""Ring 3A Driven Port for Swappable `CPQRuleGraphPort` (`Q-SS-09` / `RULE-08`).

Pure Python 3.12 Protocol (`0` DB/Graph SDKs, `0` `typing.Any`, `0` floats).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Protocol, runtime_checkable
from uuid import UUID

from src.core.contexts.catalog_stewardship.safety_engineering.statutory_cert_evaluator import (
    StatutoryCertificateRecord,
)
from src.core.shared_kernel.primitives import JsonValue


@dataclass(frozen=True, slots=True)
class CertificateExpiryBannerItem:
    """Single certificate row surfaced in the `60/30/0`-day expiry banner (`0` cron jobs)."""

    cert_id: str
    cert_number: str
    jurisdiction_code: str
    issuing_notified_body: str
    valid_until_date: str | None
    lifecycle_status: str
    days_remaining: int | None
    alert_band: str
    covered_families: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, JsonValue]:
        return {
            "cert_id": self.cert_id,
            "cert_number": self.cert_number,
            "jurisdiction_code": self.jurisdiction_code,
            "issuing_notified_body": self.issuing_notified_body,
            "valid_until_date": self.valid_until_date,
            "lifecycle_status": self.lifecycle_status,
            "days_remaining": self.days_remaining,
            "alert_band": self.alert_band,
            "covered_families": list(self.covered_families),
        }


@dataclass(frozen=True, slots=True)
class CertificateExpiryBannerSummary:
    """Zero-cron `60/30/0`-day SQL expiry rollup."""

    evaluation_date_utc: str
    expired_or_revoked_red_count: int
    expiring_30d_urgent_count: int
    expiring_60d_amber_count: int
    active_clear_green_count: int
    items: tuple[CertificateExpiryBannerItem, ...] = ()

    def to_dict(self) -> dict[str, JsonValue]:
        return {
            "evaluation_date_utc": self.evaluation_date_utc,
            "expired_or_revoked_red_count": self.expired_or_revoked_red_count,
            "expiring_30d_urgent_count": self.expiring_30d_urgent_count,
            "expiring_60d_amber_count": self.expiring_60d_amber_count,
            "active_clear_green_count": self.active_clear_green_count,
            "items": [i.to_dict() for i in self.items],
        }


@dataclass(frozen=True, slots=True)
class CertificateBlastRadiusReport:
    """Impacted families & hyperedge grants computed when a certificate expires or is revoked."""

    cert_id: str
    impacted_families: tuple[str, ...]
    impacted_grant_count: int

    def to_dict(self) -> dict[str, JsonValue]:
        return {
            "cert_id": self.cert_id,
            "impacted_families": list(self.impacted_families),
            "impacted_grant_count": self.impacted_grant_count,
        }


@runtime_checkable
class CPQRuleGraphPort(Protocol):
    """Swappable Hexagonal Driven Port for statutory/poset graph traversal & expiry blast radius."""

    async def traverse_subsumption_closure(
        self,
        tenant_id: UUID,
        *,
        start_node_id: str,
        edge_predicate: str,
        max_hops: int = 6,
    ) -> tuple[str, ...]: ...

    async def resolve_ibr_or_upgrade_cousins(
        self,
        tenant_id: UUID,
        *,
        root_family_code: str,
        build_id: UUID | None = None,
    ) -> tuple[str, ...]: ...

    async def compute_certificate_blast_radius(
        self,
        tenant_id: UUID,
        *,
        cert_id: UUID,
    ) -> CertificateBlastRadiusReport: ...

    async def query_expiring_certificates_banner(
        self,
        tenant_id: UUID,
        *,
        evaluation_date_utc: date,
    ) -> CertificateExpiryBannerSummary: ...

    async def upsert_statutory_certificate_async(
        self,
        tenant_id: UUID,
        *,
        actor_oid: UUID,
        certificate: StatutoryCertificateRecord,
    ) -> StatutoryCertificateRecord: ...


CatalogRuleGraphPort = CPQRuleGraphPort

__all__ = [
    "CPQRuleGraphPort",
    "CatalogRuleGraphPort",
    "CertificateBlastRadiusReport",
    "CertificateExpiryBannerItem",
    "CertificateExpiryBannerSummary",
]

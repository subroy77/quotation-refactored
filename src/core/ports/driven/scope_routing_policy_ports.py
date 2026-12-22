"""Ring 3A Driven Ports for Cartridge-Driven Portfolio Scope Routing & Tag Conservation (`Q-DS-05`).

Pure Python 3.12 Protocols (`0` external SDKs, `0` floats, `0` `Any`, `0` mutable fields).
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable
from uuid import UUID

from src.core.shared_kernel.primitives import TenantId
from src.core.shared_kernel.scope_routing_models import (
    PortfolioScopePolicy,
    ScopeRoutingDecision,
    TagConservationReport,
)


@runtime_checkable
class PortfolioScopePolicyPort(Protocol):
    """Read-only port loading the tenant cartridge portfolio scope routing policy."""

    async def load_portfolio_scope_policy(
        self,
        *,
        tenant_id: TenantId,
        pinned_epoch_sha256: str,
    ) -> PortfolioScopePolicy: ...


@runtime_checkable
class ScopeRoutingRepositoryPort(Protocol):
    """Persistence port for 5-way portfolio scope routing decisions and tag conservation receipts."""

    async def save_scope_routing_decisions(
        self,
        *,
        tenant_id: TenantId,
        quote_case_uuid: UUID,
        decisions: tuple[ScopeRoutingDecision, ...],
    ) -> None: ...

    async def list_scope_routing_decisions(
        self,
        *,
        tenant_id: TenantId,
        quote_case_uuid: UUID,
    ) -> tuple[ScopeRoutingDecision, ...]: ...

    async def save_tag_conservation_receipt(
        self,
        *,
        tenant_id: TenantId,
        quote_case_uuid: UUID,
        report: TagConservationReport,
    ) -> None: ...

    async def get_latest_tag_conservation_receipt(
        self,
        *,
        tenant_id: TenantId,
        quote_case_uuid: UUID,
    ) -> TagConservationReport | None: ...


__all__: tuple[str, ...] = (
    "PortfolioScopePolicyPort",
    "ScopeRoutingRepositoryPort",
)

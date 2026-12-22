"""Pure Driving View Contracts for Catalog Studio (`studio_view_contracts.py`).

Coordinates (`RULE-03`):
- [Row 6: System of Interaction x Col 1: Pure Driving DTO & Enum Contracts]
- Is It a Sidecar?: NO (`0` `Screen5*` coordinate warts, `0` `src.adapters.driven` imports).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class CatalogStudioViewMode(StrEnum):
    """Canonical Ubiquitous-Language view modes for Catalog Stewardship Studio & Reference Desk."""

    SOURCE_INGESTION_AND_TRIAGE = "SOURCE_INGESTION_AND_TRIAGE"
    COMPILER_AND_EPOCH_STUDIO = "COMPILER_AND_EPOCH_STUDIO"
    CATALOG_REFERENCE_DESK = "CATALOG_REFERENCE_DESK"
    TENANT_GOVERNANCE_AND_FINOPS = "TENANT_GOVERNANCE_AND_FINOPS"


@dataclass(frozen=True, slots=True)
class CatalogStudioNavigationDescriptor:
    """View metadata returned to the Zero-Node SPA shell."""

    view_mode: CatalogStudioViewMode
    display_label: str
    requires_steward_permission: bool


__all__ = [
    "CatalogStudioNavigationDescriptor",
    "CatalogStudioViewMode",
]

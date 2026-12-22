"""Driving Web API Gateway & HTTP Router Package (`src/adapters/driving/web_api`)."""

from __future__ import annotations

import importlib
from typing import Any

from src.adapters.driving.web_api.catalog_cohort_discovery_router import (
    build_catalog_cohort_discovery_router,
)
from src.adapters.driving.web_api.catalog_compiler_router import (
    build_catalog_compiler_router,
)
from src.adapters.driving.web_api.catalog_guild_router import build_catalog_guild_router
from src.adapters.driving.web_api.catalog_studio_router import build_catalog_studio_router
from src.adapters.driving.web_api.catalog_template_router import (
    build_catalog_template_router,
)
from src.adapters.driving.web_api.catalog_triage_router import build_catalog_triage_router
from src.adapters.driving.web_api.catalog_upload_router import build_catalog_upload_router
from src.adapters.driving.web_api.demand_governance_router import (
    build_demand_governance_router,
)
from src.adapters.driving.web_api.manual_draft_bridge_router import (
    build_manual_draft_bridge_router,
)
from src.adapters.driving.web_api.normative_pack_studio_router import (
    build_normative_pack_studio_router,
)
from src.adapters.driving.web_api.ops_user_access_router import (
    build_ops_user_access_router,
)
from src.adapters.driving.web_api.quotation_rfq_router import build_quotation_rfq_router
from src.adapters.driving.web_api.quotation_wire_contracts import OccTurnConflictError
from src.adapters.driving.web_api.studio_view_contracts import (
    CatalogStudioNavigationDescriptor,
    CatalogStudioViewMode,
)
from src.adapters.driving.web_api.supply_wire_contracts import TenantOnboardingRequest
from src.adapters.driving.web_api.tenant_governance_router import (
    build_tenant_governance_router,
)

__all__ = [
    "CatalogStudioNavigationDescriptor",
    "CatalogStudioViewMode",
    "GatewaySettings",
    "OccTurnConflictError",
    "TenantOnboardingRequest",
    "build_catalog_cohort_discovery_router",
    "build_catalog_compiler_router",
    "build_catalog_guild_router",
    "build_catalog_studio_router",
    "build_catalog_template_router",
    "build_catalog_triage_router",
    "build_catalog_upload_router",
    "build_demand_governance_router",
    "build_manual_draft_bridge_router",
    "build_normative_pack_studio_router",
    "build_ops_user_access_router",
    "build_quotation_rfq_router",
    "build_tenant_governance_router",
    "create_app",
]


def __getattr__(name: str) -> Any:
    if name in ("GatewaySettings", "create_app"):
        app_mod = importlib.import_module("src.adapters.driving.web_api.app")
        return getattr(app_mod, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")

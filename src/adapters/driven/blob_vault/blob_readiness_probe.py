"""Azure Blob / Azurite Readiness Probe Adapter (`src/adapters/driven/blob_vault/blob_readiness_probe.py`).

Coordinates (`RULE-03`):
- [Row 1: System of Record (Immutable Blob Vault) x Col 2: Object Storage Readiness Probe]
- Is It a Sidecar?: NO (stateless container/service readiness check for `/api/v1/healthz`).
"""

from __future__ import annotations

from collections.abc import Sequence
import logging
from typing import Any

logger = logging.getLogger(__name__)


async def probe_blob_vault_readiness(
    blob_client: Any,
    *,
    quarantine_container_client: Any = None,
    is_azurite_conn_str: bool = False,
    forbidden_cloud_azurite: bool = False,
    required_containers: Sequence[str] | None = None,
) -> str:
    """Probes Azure Blob / Azurite singleton client readiness for `/api/v1/healthz`."""
    if forbidden_cloud_azurite:
        return "FORBIDDEN_CLOUD_DEV_KEY"
    if quarantine_container_client is not None:
        try:
            exists = await quarantine_container_client.exists()
            return "CONNECTED_OK" if exists else "CONTAINER_MISSING"
        except Exception:
            logger.warning("Quarantine container readiness probe failed", exc_info=True)
            return "UNREACHABLE"
    if not blob_client:
        return "UNCONFIGURED"
    try:
        if is_azurite_conn_str:
            props = await blob_client.get_service_properties()
            if props is None:
                return "DEGRADED"
            if required_containers:
                for cname in required_containers:
                    container = blob_client.get_container_client(cname)
                    if not await container.exists():
                        return "CONTAINER_MISSING"
            return "CONNECTED_OK"
        targets = tuple(required_containers) if required_containers else ("supply-airlock-quarantine",)
        for cname in targets:
            container = blob_client.get_container_client(cname)
            if not await container.exists():
                return "CONTAINER_MISSING"
        return "CONNECTED_OK"
    except Exception:
        logger.warning("Blob vault readiness probe failed", exc_info=True)
        return "UNREACHABLE"

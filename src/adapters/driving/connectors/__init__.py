"""Door D3 External Discovery Connectors Package (`Q-SS-12` / `RULE-08`)."""

from __future__ import annotations

from src.adapters.driving.connectors.external_discovery_connectors import (
    AzureBlobDropZoneDiscoveryAdapter,
    DiscoveryAdmitOutcome,
    DiscoveryPollRunReport,
    SharePointGraphDeltaDiscoveryAdapter,
    admit_discovered_candidates_to_quarantine,
    parse_blob_drop_zone_locator,
    poll_and_stage_discovery_connectors,
)

__all__ = [
    "AzureBlobDropZoneDiscoveryAdapter",
    "DiscoveryAdmitOutcome",
    "DiscoveryPollRunReport",
    "SharePointGraphDeltaDiscoveryAdapter",
    "admit_discovered_candidates_to_quarantine",
    "parse_blob_drop_zone_locator",
    "poll_and_stage_discovery_connectors",
]

"""Demand-Side Frontier Vision & Hardware/CAD Inspection Adapters (`SLOT_2` / `DEMAND_LIVE_75PCT_POOL`)."""

from __future__ import annotations

from src.adapters.driven.demand_vision.foundry_demand_vision_adapter import (
    DEMAND_VISION_RATE_CARD_ID,
    FoundryDemandVisionAdapter,
    HardwarePhotoAndCadVisionWorker,
    VISION_ALLOWED_DISPOSITIONS,
    VISION_ALLOWED_POST_OCR_STATES,
)

__all__ = [
    "DEMAND_VISION_RATE_CARD_ID",
    "FoundryDemandVisionAdapter",
    "HardwarePhotoAndCadVisionWorker",
    "VISION_ALLOWED_DISPOSITIONS",
    "VISION_ALLOWED_POST_OCR_STATES",
]

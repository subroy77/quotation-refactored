"""Ring 3A Driven Port for Demand Visual Artifact & PUA Checkbox Inspection (`Q-DS-46`).

Pure Python 3.12 Protocol (`0` external SDKs, `0` floats, `0` `Any`, `0` mutable fields).
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from src.core.shared_kernel.pdf_visual_signals import (
    DemandVisionInspectionRequest,
    DemandVisionInspectionResult,
)


@runtime_checkable
class DemandVisionInspectionPort(Protocol):
    """Async Driven Port (0 float, 0 Any) registered in architecture_manifest.json:swappable_adapter_ports.

    Supersedes sync DrawingGeometryVisionPort via LEASE-QDS46-DRAWING-VISION-SHIM (expires_at_epoch='epoch_0015').
    """

    async def inspect_visual_artifact(
        self,
        request: DemandVisionInspectionRequest,
    ) -> DemandVisionInspectionResult: ...


__all__: tuple[str, ...] = (
    "DemandVisionInspectionPort",
)

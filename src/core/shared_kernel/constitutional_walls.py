"""Ring 0 Shared Kernel Five-Wall Constitutional Taxonomy & Wall-1 Quarantine Exception (`Q-DS-06`, `Q-DS-39`).

Strictly Layer 0 (`P-48`: `from __future__ import annotations` + `StrEnum` ONLY — ZERO Layer > 0 imports).
"""

from __future__ import annotations

from enum import StrEnum


class Wall1QuarantineBypassError(PermissionError):
    """Fail-closed Wall-1 error raised if a non-admitted or unverified artifact enters compliance lifting."""


class ConstitutionalWallCode(StrEnum):
    """Canonical ADLC-Telos-Tree § 1 five-wall safety & governance taxonomy."""

    WALL_1_NO_PRICING = "WALL_1_NO_PRICING"
    WALL_2_NO_AUTO_SEND = "WALL_2_NO_AUTO_SEND"
    WALL_3_NO_GUESSING = "WALL_3_NO_GUESSING"
    WALL_4_FINOPS_CEILING = "WALL_4_FINOPS_CEILING"
    WALL_5_HOLDOUT_AIRLOCK = "WALL_5_HOLDOUT_AIRLOCK"


WALL_1_COMMERCIAL_SCOPE_NOTICE: str = (
    "Wall 1: Technical Scope Only — Commercial Pricing Abstained in v1"
)

__all__: tuple[str, ...] = (
    "ConstitutionalWallCode",
    "WALL_1_COMMERCIAL_SCOPE_NOTICE",
    "Wall1QuarantineBypassError",
)

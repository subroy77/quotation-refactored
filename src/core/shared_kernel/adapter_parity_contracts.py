"""Ring 0 Shared Kernel Swappable Adapter Parity Contracts (`Q-DS-42`).

Pure Python stdlib frozen value objects (`0` upward imports, `0` floats, `0` `Any`, `0` math).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class AdapterSubstrateTierKind(StrEnum):
    """Canonical evolutionary deployment tier separating PG16-native from enterprise adapters."""

    STAGE_ONE_LOCAL_DOCKER = "STAGE_ONE_LOCAL_DOCKER"
    STAGE_TWO_CLOUD_NATIVE_PG = "STAGE_TWO_CLOUD_NATIVE_PG"
    STAGE_THREE_ENTERPRISE_DEDICATED = "STAGE_THREE_ENTERPRISE_DEDICATED"
    STAGE_FOUR_MULTI_REGION_FEDERATED = "STAGE_FOUR_MULTI_REGION_FEDERATED"


@dataclass(frozen=True, slots=True)
class SwappablePortParityBinding:
    """Declarative parity contract binding a frozen driven Protocol to default, planned enterprise, and test fakes."""

    port_protocol_name: str
    port_module_path: str
    default_adapter_class_path: str
    enterprise_adapter_class_paths: tuple[str, ...]
    default_substrate_tier: AdapterSubstrateTierKind
    enterprise_substrate_tier: AdapterSubstrateTierKind
    cache_erase_equivalence_required: bool
    single_mode_substrate_required: bool
    behavioral_fake_module_path: str

    def __post_init__(self) -> None:
        if not self.port_protocol_name.endswith("Port"):
            raise ValueError("SWAPPABLE_PORT_NAME_MUST_END_WITH_PORT")
        if not self.port_module_path.startswith("src/core/ports/driven/"):
            raise ValueError("SWAPPABLE_PORT_MUST_LIVE_IN_DRIVEN_PORTS")
        if not self.default_adapter_class_path.startswith("src/adapters/driven/"):
            raise ValueError("DEFAULT_ADAPTER_MUST_LIVE_IN_DRIVEN_ADAPTERS")
        if not self.enterprise_adapter_class_paths:
            raise ValueError("ENTERPRISE_ADAPTER_CANDIDATE_REQUIRED")
        if not self.behavioral_fake_module_path.startswith("tests/fakes/"):
            raise ValueError("BEHAVIORAL_FAKE_MUST_LIVE_IN_TESTS_FAKES")
        if not self.single_mode_substrate_required:
            raise ValueError("SINGLE_MODE_SUBSTRATE_IS_NON_NEGOTIABLE")


__all__: tuple[str, ...] = (
    "AdapterSubstrateTierKind",
    "SwappablePortParityBinding",
)

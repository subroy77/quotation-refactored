"""Ring 2 Bounded Context: Technical Engineering & Configuration (`src/core/contexts/technical_engineering/aggregates.py`).

Single writer of `v_bom` in `CompositeVersionVector` (`INV-2.4`).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
import re
from uuid import UUID

from src.core.shared_kernel.primitives import (
    HumanCorrectionEvent,
    HumanCorrectionScope,
)
from src.core.systems.quote_state_projections import TechnicalConfigurationProjection
from src.core.systems.specification_compliance_engine import SchedulePreservingSpecCluster

_WALL_ONE_CURRENCY_RE: re.Pattern[str] = re.compile(
    r"(\bunit_price\b|\bextended_amount\b|\bINR\b|\bUSD\b|\bEUR\b|\bRs\.\s*[0-9]|\bRs\s+[0-9]|\bcurrency\b|₹|€|£|\$\s*[0-9])",
    re.IGNORECASE | re.ASCII,
)


class NonCodedOptionKind(StrEnum):
    """Taxonomy of engineering modifiers not represented as catalog model-code slot tokens."""

    ELECTRICAL_ACCESSORY_MODIFIER = "ELECTRICAL_ACCESSORY_MODIFIER"
    MECHANICAL_MOUNTING_MODIFIER = "MECHANICAL_MOUNTING_MODIFIER"
    CALIBRATION_OR_TESTING_MODIFIER = "CALIBRATION_OR_TESTING_MODIFIER"
    DOCUMENTATION_OR_TAGGING_MODIFIER = "DOCUMENTATION_OR_TAGGING_MODIFIER"


@dataclass(frozen=True, slots=True)
class NonCodedOptionDelta:
    """First-class engineering modifier not encoded inside the catalog model-code string."""

    option_delta_id: UUID
    option_code: str
    option_kind: NonCodedOptionKind
    display_label: str
    technical_note: str
    v2_pricing_adder_hook_code: str | None
    source_span_ids: tuple[str, ...]
    introduced_in_revision_label: str

    def __post_init__(self) -> None:
        if not self.option_code.strip():
            raise ValueError("NON_CODED_OPTION_EMPTY_CODE")
        if not self.display_label.strip():
            raise ValueError("NON_CODED_OPTION_EMPTY_LABEL")
        if not self.introduced_in_revision_label.strip():
            raise ValueError("NON_CODED_OPTION_EMPTY_REVISION_LABEL")
        for field_text in (
            self.option_code,
            self.display_label,
            self.technical_note,
            self.v2_pricing_adder_hook_code or "",
        ):
            match = _WALL_ONE_CURRENCY_RE.search(field_text)
            if match is not None:
                raise ValueError(f"WALL1_CURRENCY_TOKEN_FORBIDDEN_IN_DELTA:{match.group(0)}")


class SlotReviewDisposition(StrEnum):
    """Socio-technical workbench human review dispositions."""

    AUTO_VERIFIED_GREEN = "AUTO_VERIFIED_GREEN"
    PHYSICS_DERIVED_AMBER = "PHYSICS_DERIVED_AMBER"
    OPTICAL_CROP_CONFIRMED = "OPTICAL_CROP_CONFIRMED"
    RATIFIED_CONDITIONAL_SPECIFY = "RATIFIED_CONDITIONAL_SPECIFY"
    RATIFIED_OPEN_WORLD_O = "RATIFIED_OPEN_WORLD_O"
    ENGINEER_MANUAL_OVERRIDE = "ENGINEER_MANUAL_OVERRIDE"
    ROUTED_TO_BUYER_RFI_S3 = "ROUTED_TO_BUYER_RFI_S3"


@dataclass(frozen=True, slots=True)
class TechnicalConfigurationAggregate(TechnicalConfigurationProjection):
    """Technical Configuration & Coupled BOM Aggregate Root — Single writer of `v_bom`."""

    canonical_case_id: str
    v_bom: int
    v_intake_basis: int
    v_compliance_basis: int
    spec_clusters: tuple[SchedulePreservingSpecCluster, ...]
    non_coded_option_deltas: tuple[NonCodedOptionDelta, ...] = ()

    @property
    def all_clusters_safe(self) -> bool:
        return all(c.safety_veto_passed for c in self.spec_clusters)


EngineeringBillOfMaterialsAggregate = TechnicalConfigurationAggregate
CatalogStewardshipCorrectionEvent = HumanCorrectionEvent

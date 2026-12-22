"""Ring 0 Shared Kernel Portfolio Scope Routing & Tag Conservation Contracts (`Q-DS-05`).

Pure Python stdlib frozen value objects and enums (`0` upward imports, `0` floats, `0` `Any`, `0` math).
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from uuid import UUID

from src.core.shared_kernel.primitives import TenantId


class LineScopeDisposition(StrEnum):
    IN_HOUSE_CATALOG = "IN_HOUSE_CATALOG"           # -> InstrumentConfigurationSolver (v_bom)
    BOUGHT_OUT_VENDOR_RFQ = "BOUGHT_OUT_VENDOR_RFQ" # -> TechnicalSourcingAndLeadTimeResolver (v_sourcing)
    FOREIGN_RMA_REPAIR = "FOREIGN_RMA_REPAIR"       # -> RMA repair workflow + tailored RTB warranty
    AFTERMARKET_SPARES = "AFTERMARKET_SPARES"       # -> InstalledBaseHistoryPort + spares kit explosion
    OUT_OF_SCOPE_REGRET = "OUT_OF_SCOPE_REGRET"     # -> Explicit Regret Schedule w/ deterministic reason code


class SubLineRole(StrEnum):
    PRIMARY_INSTRUMENT = "PRIMARY_INSTRUMENT"
    COUPLED_COMPANION = "COUPLED_COMPANION"
    AFTERMARKET_SPARE_COMPONENT = "AFTERMARKET_SPARE_COMPONENT"
    RMA_REPAIR_UNIT = "RMA_REPAIR_UNIT"
    OUT_OF_SCOPE_ITEM = "OUT_OF_SCOPE_ITEM"


class OptionSelectionMode(StrEnum):
    """Single canonical owner across shared_kernel (`Q-DS-08` imports from `scope_routing_models.py`; 0 duplicates)."""

    MANDATORY = "MANDATORY"
    MUTUALLY_EXCLUSIVE_XOR = "MUTUALLY_EXCLUSIVE_XOR"
    OPTIONAL_ADDON = "OPTIONAL_ADDON"


class TagConservationStatus(StrEnum):
    CONSERVED = "CONSERVED"
    VIOLATED_MISSING_TAGS = "VIOLATED_MISSING_TAGS"
    VIOLATED_DUPLICATE_PARTITION = "VIOLATED_DUPLICATE_PARTITION"
    VIOLATED_QUANTITY_MISMATCH = "VIOLATED_QUANTITY_MISMATCH"


@dataclass(frozen=True, slots=True)
class PortfolioScopeRule:
    rule_id: str
    disposition: LineScopeDisposition
    isa_prefixes: tuple[str, ...]
    keywords: tuple[str, ...]
    excluded_isa_prefixes: tuple[str, ...]
    priority_rank: int
    rationale_template: str


@dataclass(frozen=True, slots=True)
class PartnerOemScopeSummary:
    """Read-only shared-kernel projection of `oem_tuple_matrix.py` (0 hb01 sibling-context import)."""

    oem_brand_name: str
    oem_model_prefixes: tuple[str, ...]
    family_code: str
    country_of_origin: str


@dataclass(frozen=True, slots=True)
class PortfolioScopePolicy:
    policy_version: str
    abstention_floor_bps: int
    rules: tuple[PortfolioScopeRule, ...]
    partner_oem_summaries: tuple[PartnerOemScopeSummary, ...]


@dataclass(frozen=True, slots=True)
class InputTagIdentity:
    tag_uuid: UUID
    raw_tag_label: str
    source_doc_sha256: str
    source_page_or_row: str
    expanded_quantity: Decimal
    option_group_id: str | None
    option_selection_mode: OptionSelectionMode


@dataclass(frozen=True, slots=True)
class DecomposedTagUnit:
    source_tag_uuid: UUID
    sub_line_role: SubLineRole
    leaf_quantity: Decimal
    option_group_id: str | None
    option_selection_mode: OptionSelectionMode


@dataclass(frozen=True, slots=True)
class ScopeRoutingDecision:
    tenant_id: TenantId
    quote_case_uuid: UUID
    pinned_epoch_sha256: str
    source_tag_uuid: UUID
    sub_line_role: SubLineRole
    disposition: LineScopeDisposition
    confidence_bps: int
    matched_cartridge_rule_id: str | None
    regret_or_route_rationale: str
    citation_span_ids: tuple[str, ...]
    requires_engineer_confirmation: bool
    confirmed_by_principal_oid: str | None = None

    def __post_init__(self) -> None:
        if (
            isinstance(self.confidence_bps, bool)
            or not isinstance(self.confidence_bps, int)
            or not (0 <= self.confidence_bps <= 10_000)
        ):
            raise ValueError(f"SCOPE_ROUTING_CONFIDENCE_BPS_OUT_OF_RANGE: {self.confidence_bps!r}")


@dataclass(frozen=True, slots=True)
class TagConservationViolation:
    violation_code: str
    affected_tag_uuids: tuple[UUID, ...]
    expected_quantity: Decimal | None
    actual_quantity: Decimal | None
    option_group_id: str | None
    detail: str


@dataclass(frozen=True, slots=True)
class TagConservationReport:
    status: TagConservationStatus
    input_tag_count: int
    leaf_unit_count: int
    partition_counts: tuple[tuple[LineScopeDisposition, int], ...]
    violations: tuple[TagConservationViolation, ...]


__all__: tuple[str, ...] = (
    "DecomposedTagUnit",
    "InputTagIdentity",
    "LineScopeDisposition",
    "OptionSelectionMode",
    "PartnerOemScopeSummary",
    "PortfolioScopePolicy",
    "PortfolioScopeRule",
    "ScopeRoutingDecision",
    "SubLineRole",
    "TagConservationReport",
    "TagConservationStatus",
    "TagConservationViolation",
)

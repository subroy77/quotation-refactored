"""Ring 2 Bounded Context: Deontic Compliance Three-Tier Missing-Fact & Vacuum Guards (`Q-DS-06`).

Coordinates (`RULE-03`):
- [Row 5: System of Compliance x Col 1: Pure Python 3.12 Immutable Domain Contracts]
- Is It a Sidecar?: NO (`0` SDKs, `0` floats, `0` math, `0` Any, `0` lateral context imports).
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum

from src.core.shared_kernel.primitives import TrafficLightAttention
from src.core.systems.specification_compliance_engine import DeonticComplianceVerdict


class MissingFactTier(StrEnum):
    """Three-tier missing-fact epistemic deferral taxonomy (`Q-DS-06`)."""

    TIER_A_SPECIFY_PRE_PO = "TIER_A_SPECIFY_PRE_PO"
    TIER_B_PHYSICS_DERIVED_OR_RATIFIED_DEFAULT = "TIER_B_PHYSICS_DERIVED_OR_RATIFIED_DEFAULT"
    TIER_C_SAFETY_OR_SIZING_DEFERRAL = "TIER_C_SAFETY_OR_SIZING_DEFERRAL"


class TableOpticalVerdict(StrEnum):
    """Correlated optical alignment verdict for buyer specification tables."""

    GREEN_TABLE_PASS = "GREEN_TABLE_PASS"
    AMBER_TABLE_ALIGNMENT_VERIFY = "AMBER_TABLE_ALIGNMENT_VERIFY"
    RED_CORRELATED_SCAN_REJECT = "RED_CORRELATED_SCAN_REJECT"


class ToxicAnomalyCode(StrEnum):
    """Deterministic toxic-input, phase-mismatch & intra-doc contradiction taxonomy."""

    TOXIC_PHYSICAL_BOUND_VIOLATION = "TOXIC_PHYSICAL_BOUND_VIOLATION"
    PHASE_MISMATCH_VETO = "PHASE_MISMATCH_VETO"
    SIBLING_TAG_PROPERTY_CONFLICT = "SIBLING_TAG_PROPERTY_CONFLICT"
    INTRA_DOC_CONTRADICTION_RED = "INTRA_DOC_CONTRADICTION_RED"
    SWITCH_ACTION_POLARITY_CONFLICT = "SWITCH_ACTION_POLARITY_CONFLICT"
    AMBER_LOCALE_DECIMAL_DISAMBIGUATE = "AMBER_LOCALE_DECIMAL_DISAMBIGUATE"


class IntrinsicSafetyBarrierDisposition(StrEnum):
    """Hazardous-area Ex/IS barrier compliance disposition."""

    NOT_APPLICABLE_SAFE_AREA = "NOT_APPLICABLE_SAFE_AREA"
    CERTIFIED_DIRECT_HAZARDOUS_ENCLOSURE = "CERTIFIED_DIRECT_HAZARDOUS_ENCLOSURE"
    LAWFUL_IS_BARRIER_WP_OVERRIDE_COQUOTED = "LAWFUL_IS_BARRIER_WP_OVERRIDE_COQUOTED"
    LAWFUL_IS_BARRIER_WP_OVERRIDE_PURCHASER_SUPPLIED = "LAWFUL_IS_BARRIER_WP_OVERRIDE_PURCHASER_SUPPLIED"
    UNCONDITIONAL_EX_DOWNGRADE_VETO = "UNCONDITIONAL_EX_DOWNGRADE_VETO"


@dataclass(frozen=True, slots=True)
class MissingFactSlotRule:
    """Declarative per-(family, attribute) missing-fact deferral rule."""

    family_code: str
    attribute_key: str
    tier: MissingFactTier
    derivation_rule_id: str | None = None
    pre_po_confirmation_template: str | None = None


@dataclass(frozen=True, slots=True)
class MissingFactPolicyProfile:
    """Cartridge-hydrated missing-fact deferral profile (`0` inline domain defaults)."""

    policy_version_sha256: str
    rules: tuple[MissingFactSlotRule, ...]
    default_unlisted_attribute_tier: MissingFactTier = MissingFactTier.TIER_C_SAFETY_OR_SIZING_DEFERRAL


@dataclass(frozen=True, slots=True)
class SwitchPolarityRule:
    """Alarm keyword to expected level-switch actuation polarity rule."""

    alarm_keyword: str
    expected_action: str  # e.g. "FALLING" | "RISING"


@dataclass(frozen=True, slots=True)
class ToxicInputGuardPolicyProfile:
    """Exact Decimal physical-bound, vacuum-floor & switch-polarity guard profile."""

    policy_version_sha256: str
    min_pressure_bar_g: Decimal
    max_pressure_bar_g: Decimal
    min_temperature_c: Decimal
    max_temperature_c: Decimal
    max_intra_doc_range_ratio_bps: int
    solid_phase_service_tokens: tuple[str, ...]
    liquid_only_family_codes: tuple[str, ...]
    switch_polarity_rules: tuple[SwitchPolarityRule, ...]

    def __post_init__(self) -> None:
        for attr_name, val in (
            ("min_pressure_bar_g", self.min_pressure_bar_g),
            ("max_pressure_bar_g", self.max_pressure_bar_g),
            ("min_temperature_c", self.min_temperature_c),
            ("max_temperature_c", self.max_temperature_c),
        ):
            if not isinstance(val, Decimal) or not val.is_finite():
                raise ValueError(f"TOXIC_GUARD_NON_FINITE_DECIMAL:{attr_name}")
        if (
            isinstance(self.max_intra_doc_range_ratio_bps, bool)
            or not isinstance(self.max_intra_doc_range_ratio_bps, int)
            or self.max_intra_doc_range_ratio_bps <= 0
        ):
            raise ValueError("TOXIC_GUARD_INVALID_RANGE_RATIO_BPS")


@dataclass(frozen=True, slots=True)
class ExplicitTechnicalAssumptionRecord:
    """Auditable Tier-B derived/ratified technical assumption disclosed in the offer schedule."""

    assumption_id: str
    line_uuid: str
    attribute_key: str
    derived_or_default_value: str
    unit_code: str | None
    derivation_or_policy_id: str
    disclosed_in_assumption_schedule: bool = True
    assumption_jcs_sha256: str = ""


@dataclass(frozen=True, slots=True)
class ToxicInputAnomalyCard:
    """Surfaced toxic-input or contradiction anomaly card blocking unsafe synthesis."""

    anomaly_id: str
    line_uuid: str
    code: ToxicAnomalyCode
    attention: TrafficLightAttention
    observed_raw_value: str
    violated_bound_or_peer_ref: str
    source_span_ids: tuple[str, ...]
    blocks_solver: bool


@dataclass(frozen=True, slots=True)
class CorrelatedTableOpticalReport:
    """Per-table optical alignment quality summary."""

    table_id: str
    cell_count: int
    low_conf_cell_count: int
    mean_confidence_bps: int
    verdict: TableOpticalVerdict


@dataclass(frozen=True, slots=True)
class DeonticComplianceEvaluationResult:
    """Complete immutable output of `requirements_compliance` (`v_compliance`) evaluation."""

    v_intake_basis: int
    table_reports: tuple[CorrelatedTableOpticalReport, ...]
    verdicts: tuple[DeonticComplianceVerdict, ...]
    assumptions: tuple[ExplicitTechnicalAssumptionRecord, ...]
    anomalies: tuple[ToxicInputAnomalyCard, ...]
    ex_barrier_dispositions: tuple[tuple[str, IntrinsicSafetyBarrierDisposition], ...]
    wald_short_circuit_triggered: bool
    requires_engineer_assist: bool
    requires_buyer_rfi: bool


__all__ = [
    "CorrelatedTableOpticalReport",
    "DeonticComplianceEvaluationResult",
    "ExplicitTechnicalAssumptionRecord",
    "IntrinsicSafetyBarrierDisposition",
    "MissingFactPolicyProfile",
    "MissingFactSlotRule",
    "MissingFactTier",
    "SwitchPolarityRule",
    "TableOpticalVerdict",
    "ToxicAnomalyCode",
    "ToxicInputAnomalyCard",
    "ToxicInputGuardPolicyProfile",
]

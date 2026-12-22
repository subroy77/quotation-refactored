"""Pure Core Epistemic Fluid-Fog Humility, Interval-Cover Dominance & `DT-01..03` DRG Engine (`Q-SS-07` / `CA-11.2`).

Coordinates (`RULE-03`):
- [Row 2: System of Intelligence + Row 5: System of Compliance x Col 1: Pure Symbolic Kernel]
- Is It a Sidecar?: NO (`0` external SDKs, `0` binary floats, `0` hardcoded chemical/material/family strings;
  verifies `192/192` `DT-01` Cartesian states + `COLLECT_SET` `DT-02` & `DT-03` at compile time).
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
import re
from typing import Mapping, Sequence

from src.core.contexts.catalog_stewardship.safety_engineering.corrosion_evaluator import (
    CompiledCorrosionMatrixAST,
    CorrosionVerdictState,
    FluidOperatingDemand,
    IsocorrosionEnvelopeBand,
    ResolvedWettedComponentBinding,
    evaluate_wetted_vector_corrosion,
)
from src.core.systems.decision_table_engine import (
    WILDCARD_TOKEN,
    DecisionHitPolicy,
    DeclarativeDecisionRule,
    DeclarativeDecisionTableAST,
    evaluate_decision_table,
    evaluate_decision_table_collect,
    verify_decision_table_completeness_and_safety,
)
from src.core.shared_kernel.primitives import (
    JsonValue,
    SlotEpistemicModality,
    TrafficLightAttention,
)


class FluidEpistemicRegimeKind(StrEnum):
    F1_UTILITY_CONC_FREE = "F1_UTILITY_CONC_FREE"
    F2_SPECIES_PARTIAL_BOX = "F2_SPECIES_PARTIAL_BOX"
    F3_MIXTURE_OR_UNLISTED_FOG = "F3_MIXTURE_OR_UNLISTED_FOG"


class IntervalDominanceState(StrEnum):
    FULL_LOWEST_COST_COVER = "FULL_LOWEST_COST_COVER"
    ECONOMIC_CONCENTRATION_SPLIT = "ECONOMIC_CONCENTRATION_SPLIT"
    UNBOUNDED_TEMP_OR_NO_COVER = "UNBOUNDED_TEMP_OR_NO_COVER"
    NOT_APPLICABLE_F3 = "NOT_APPLICABLE_F3"


class WettedRoleGroupKind(StrEnum):
    PRIMARY_STRUCTURAL_WETTED = "PRIMARY_STRUCTURAL_WETTED"
    COMPANION_SEAL_OR_SHIELD = "COMPANION_SEAL_OR_SHIELD"


class BuyerMocPostureKind(StrEnum):
    BUYER_EXPLICIT = "BUYER_EXPLICIT"
    VENDOR_BLANK = "VENDOR_BLANK"


class QuoteHumilityModeKind(StrEnum):
    STRICT_RFQ = "STRICT_RFQ"
    PROVISIONAL_BUDGETARY = "PROVISIONAL_BUDGETARY"


class MaterialSelectionActionKind(StrEnum):
    REJECT_KNOWN_HAZARD_OR_PT_VETO = "REJECT_KNOWN_HAZARD_OR_PT_VETO"
    KEEP_BUYER_EXPLICIT_MOC = "KEEP_BUYER_EXPLICIT_MOC"
    PICK_MIN_COST_DOMINANT_MOC = "PICK_MIN_COST_DOMINANT_MOC"
    PICK_INERT_COMPANION_SEAL = "PICK_INERT_COMPANION_SEAL"
    PICK_PROVISIONAL_CONSERVATIVE_MOC = "PICK_PROVISIONAL_CONSERVATIVE_MOC"
    ABSTAIN_SLOT_SPECIFY = "ABSTAIN_SLOT_SPECIFY"


class FluidTqPromptCode(StrEnum):
    ASK_CONC_WT_PCT = "ASK_CONC_WT_PCT"
    ASK_OP_AND_DESIGN_TEMP_C = "ASK_OP_AND_DESIGN_TEMP_C"
    ASK_MIXTURE_COMPOSITION_TRACE_HAZARDS = "ASK_MIXTURE_COMPOSITION_TRACE_HAZARDS"
    ASK_MIN_SG_AND_SOLIDS_PCT = "ASK_MIN_SG_AND_SOLIDS_PCT"
    CONFIRM_BUYER_MOC_OVERRIDE_AGAINST_VETO = "CONFIRM_BUYER_MOC_OVERRIDE_AGAINST_VETO"


class SensingGeometryClass(StrEnum):
    BYPASS_FLOAT_CAGE = "BYPASS_FLOAT_CAGE"
    TUBULAR_OR_FLAT_SIGHT_GLASS = "TUBULAR_OR_FLAT_SIGHT_GLASS"
    VENTED_HYDROSTATIC_CAPILLARY = "VENTED_HYDROSTATIC_CAPILLARY"
    ULTRASONIC_AIR_ACOUSTIC = "ULTRASONIC_AIR_ACOUSTIC"
    TUNING_FORK_VIBRATING = "TUNING_FORK_VIBRATING"
    FLUSH_DIAPHRAGM_TRANSMITTER = "FLUSH_DIAPHRAGM_TRANSMITTER"
    NON_CONTACT_RADAR = "NON_CONTACT_RADAR"
    CONDUCTIVITY_CAPACITANCE_PROBE = "CONDUCTIVITY_CAPACITANCE_PROBE"


class ProcessMediaPhysicalFlag(StrEnum):
    SLURRY_SUSPENDED_SOLIDS = "SLURRY_SUSPENDED_SOLIDS"
    VISCOUS_STICKY_COATING = "VISCOUS_STICKY_COATING"
    CRYSTALLIZING_SCALING = "CRYSTALLIZING_SCALING"
    HEAVY_FOAM_AGITATION = "HEAVY_FOAM_AGITATION"
    LOW_DIELECTRIC_MEDIA = "LOW_DIELECTRIC_MEDIA"


@dataclass(frozen=True, slots=True)
class FluidEpistemicProfile:
    """Declarative fluid epistemic profile injected from `Stratum-beta/gamma` (`0` core literals)."""

    fluid_key: str
    epistemic_regime: FluidEpistemicRegimeKind
    species_id: str | None
    lexical_aliases: tuple[str, ...] = ()
    allows_ambient_temp_default: bool = False
    ambient_default_t_min_c: Decimal | None = None
    ambient_default_t_max_c: Decimal | None = None
    plausible_conc_min_pct: Decimal | None = None
    plausible_conc_max_pct: Decimal | None = None
    min_sg_across_plausible_box: Decimal | None = None
    citation_note: str = ""

    def to_dict(self) -> dict[str, JsonValue]:
        return {
            "fluid_key": self.fluid_key,
            "epistemic_regime": self.epistemic_regime.value,
            "species_id": self.species_id,
            "lexical_aliases": list(self.lexical_aliases),
            "allows_ambient_temp_default": self.allows_ambient_temp_default,
            "ambient_default_t_min_c": str(self.ambient_default_t_min_c) if self.ambient_default_t_min_c is not None else None,
            "ambient_default_t_max_c": str(self.ambient_default_t_max_c) if self.ambient_default_t_max_c is not None else None,
            "plausible_conc_min_pct": str(self.plausible_conc_min_pct) if self.plausible_conc_min_pct is not None else None,
            "plausible_conc_max_pct": str(self.plausible_conc_max_pct) if self.plausible_conc_max_pct is not None else None,
            "min_sg_across_plausible_box": (
                str(self.min_sg_across_plausible_box) if self.min_sg_across_plausible_box is not None else None
            ),
            "citation_note": self.citation_note,
        }


@dataclass(frozen=True, slots=True)
class MixtureHazardLexeme:
    """Lexeme mapping embedded constituent hazard phrases in `F3` mixtures to lower-bound vetoes."""

    token_pattern: str
    implied_species_id: str | None
    implied_regime_flags: frozenset[str] = frozenset()
    veto_probe_conc_pct: Decimal = Decimal("5.00")
    rationale_citation: str = ""

    def to_dict(self) -> dict[str, JsonValue]:
        return {
            "token_pattern": self.token_pattern,
            "implied_species_id": self.implied_species_id,
            "implied_regime_flags": sorted(self.implied_regime_flags),
            "veto_probe_conc_pct": str(self.veto_probe_conc_pct),
            "rationale_citation": self.rationale_citation,
        }


@dataclass(frozen=True, slots=True)
class FamilyFoulingLimitRule:
    """Sensor-geometry vs physical media fouling rule (`DT-03` row input)."""

    family_code: str
    sensing_geometry_class: SensingGeometryClass
    media_physical_flag: ProcessMediaPhysicalFlag
    severity_attention: TrafficLightAttention
    advisory_code: str
    recommended_alt_families: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, JsonValue]:
        return {
            "family_code": self.family_code,
            "sensing_geometry_class": self.sensing_geometry_class.value,
            "media_physical_flag": self.media_physical_flag.value,
            "severity_attention": self.severity_attention.value,
            "advisory_code": self.advisory_code,
            "recommended_alt_families": list(self.recommended_alt_families),
        }


@dataclass(frozen=True, slots=True)
class CandidateMaterialRankSpec:
    """Single candidate wetted material with ordinal cost-proxy rank and P-T / buoyancy gates."""

    material_code: str
    cost_proxy_rank: int
    pt_admissible: bool = True
    min_float_sg_required: Decimal | None = None
    liner_thickness_mm: Decimal | None = None
    substrate_material_code: str | None = None
    shield_code: str | None = None


@dataclass(frozen=True, slots=True)
class IntervalDominanceResult:
    """Outcome of exact `Decimal` interval-cover & economic-split sweep (`Q-SS-07 § 2.3`)."""

    state: IntervalDominanceState
    dominant_min_cost_material: str | None
    cheapest_partial_material: str | None
    split_boundary_conc_pct: Decimal | None = None

    def to_dict(self) -> dict[str, JsonValue]:
        return {
            "state": self.state.value,
            "dominant_min_cost_material": self.dominant_min_cost_material,
            "cheapest_partial_material": self.cheapest_partial_material,
            "split_boundary_conc_pct": (
                str(self.split_boundary_conc_pct) if self.split_boundary_conc_pct is not None else None
            ),
        }


@dataclass(frozen=True, slots=True)
class WettedRoleHumilityInput:
    """Per-role buyer vs vendor posture & candidate tokens (`0` domain literals in Core)."""

    wetted_role: str
    role_group: WettedRoleGroupKind
    buyer_explicit_material: str | None = None
    inert_companion_material: str | None = None
    provisional_conservative_material: str | None = None
    abstention_token: str = "Specify"
    shield_code: str | None = None
    pt_breached: bool = False


@dataclass(frozen=True, slots=True)
class RoleHumilityDecisionOutcome:
    """Verified `DT-01` + `DT-02` outcome for a single wetted component role."""

    wetted_role: str
    role_group: WettedRoleGroupKind
    selected_material_or_token: str
    modality: SlotEpistemicModality
    attention: TrafficLightAttention
    action: MaterialSelectionActionKind
    offer_clause_code: str
    matched_rule_id: str
    triggered_hazard_species: tuple[str, ...]

    def to_dict(self) -> dict[str, JsonValue]:
        return {
            "wetted_role": self.wetted_role,
            "role_group": self.role_group.value,
            "selected_material_or_token": self.selected_material_or_token,
            "modality": self.modality.value,
            "attention": self.attention.value,
            "action": self.action.value,
            "offer_clause_code": self.offer_clause_code,
            "matched_rule_id": self.matched_rule_id,
            "triggered_hazard_species": list(self.triggered_hazard_species),
        }


@dataclass(frozen=True, slots=True)
class FoulingAdvisoryHit:
    """Matched `DT-03` sensor-fouling suitability advisory or veto."""

    media_flag: ProcessMediaPhysicalFlag
    geometry_class: SensingGeometryClass
    attention: TrafficLightAttention
    advisory_code: str
    recommended_alt_families: tuple[str, ...]

    def to_dict(self) -> dict[str, JsonValue]:
        return {
            "media_flag": self.media_flag.value,
            "geometry_class": self.geometry_class.value,
            "attention": self.attention.value,
            "advisory_code": self.advisory_code,
            "recommended_alt_families": list(self.recommended_alt_families),
        }


@dataclass(frozen=True, slots=True)
class FluidHumilityEvaluationReport:
    """Complete `Q-SS-07` multi-role fluid-humility, pinpoint `TQ` & fouling report."""

    raw_fluid_text: str
    resolved_fluid_key: str
    fluid_regime: FluidEpistemicRegimeKind
    interval_dominance: IntervalDominanceResult
    overall_attention: TrafficLightAttention
    role_outcomes: tuple[RoleHumilityDecisionOutcome, ...]
    tq_prompts: tuple[FluidTqPromptCode, ...]
    tq_messages: tuple[str, ...]
    fouling_advisories: tuple[FoulingAdvisoryHit, ...]

    def to_dict(self) -> dict[str, JsonValue]:
        return {
            "raw_fluid_text": self.raw_fluid_text,
            "resolved_fluid_key": self.resolved_fluid_key,
            "fluid_regime": self.fluid_regime.value,
            "interval_dominance": self.interval_dominance.to_dict(),
            "overall_attention": self.overall_attention.value,
            "role_outcomes": [r.to_dict() for r in self.role_outcomes],
            "tq_prompts": [p.value for p in self.tq_prompts],
            "tq_messages": list(self.tq_messages),
            "fouling_advisories": [f.to_dict() for f in self.fouling_advisories],
        }


_NON_FULL_DOMINANCE_SET: frozenset[str] = frozenset(
    {
        IntervalDominanceState.ECONOMIC_CONCENTRATION_SPLIT.value,
        IntervalDominanceState.UNBOUNDED_TEMP_OR_NO_COVER.value,
        IntervalDominanceState.NOT_APPLICABLE_F3.value,
    }
)


def build_canonical_dt01_wetted_role_modality_table() -> DeclarativeDecisionTableAST:
    """Builds & proves canonical `DT-01` (`192/192` `UNIQUE` states, `R01` hard `RED` veto floor)."""
    axes: tuple[tuple[str, tuple[str, ...]], ...] = (
        ("fluid_regime", tuple(e.value for e in FluidEpistemicRegimeKind)),
        ("has_known_veto_or_pt_breach", ("TRUE", "FALSE")),
        ("interval_dominance", tuple(e.value for e in IntervalDominanceState)),
        ("role_group", tuple(e.value for e in WettedRoleGroupKind)),
        ("buyer_moc_posture", tuple(e.value for e in BuyerMocPostureKind)),
        ("quote_mode", tuple(e.value for e in QuoteHumilityModeKind)),
    )
    rules: tuple[DeclarativeDecisionRule, ...] = (
        # R01: Known P-T breach or constituent/band veto -> Hard RED Quarantine (96 states)
        DeclarativeDecisionRule(
            rule_id="R01_HARD_PHYSICS_OR_CONSTITUENT_VETO",
            rule_lexorank="0010",
            condition_vector=(
                WILDCARD_TOKEN,
                "TRUE",
                WILDCARD_TOKEN,
                WILDCARD_TOKEN,
                WILDCARD_TOKEN,
                WILDCARD_TOKEN,
            ),
            output_modality=SlotEpistemicModality.UNKNOWN_ABSTAINED_SPECIFY,
            output_attention=TrafficLightAttention.RED,
            action_code=MaterialSelectionActionKind.REJECT_KNOWN_HAZARD_OR_PT_VETO.value,
            extra_outputs=(("offer_clause_code", "VETO_KNOWN_HAZARD_OR_PT_BREACH"),),
            rationale="Non-compensatory constituent or P-T safety veto overrides even explicit buyer MOC.",
        ),
        # R02: Buyer Explicit MOC + Full Lowest-Cost Cover Proven -> Clean GREEN (12 states)
        DeclarativeDecisionRule(
            rule_id="R02_BUYER_EXPLICIT_PROVEN_COVER",
            rule_lexorank="0020",
            condition_vector=(
                WILDCARD_TOKEN,
                "FALSE",
                IntervalDominanceState.FULL_LOWEST_COST_COVER.value,
                WILDCARD_TOKEN,
                BuyerMocPostureKind.BUYER_EXPLICIT.value,
                WILDCARD_TOKEN,
            ),
            output_modality=SlotEpistemicModality.EXPLICIT_BUYER_FACT,
            output_attention=TrafficLightAttention.GREEN,
            action_code=MaterialSelectionActionKind.KEEP_BUYER_EXPLICIT_MOC.value,
            extra_outputs=(("offer_clause_code", ""),),
            rationale="Buyer explicit MOC verified across full concentration/temperature envelope.",
        ),
        # R03: Buyer Explicit MOC under Fluid Fog / Split (0 known vetoes) -> AMBER Clause (36 states)
        DeclarativeDecisionRule(
            rule_id="R03_BUYER_EXPLICIT_UNDER_FLUID_FOG",
            rule_lexorank="0030",
            condition_vector=(
                WILDCARD_TOKEN,
                "FALSE",
                _NON_FULL_DOMINANCE_SET,
                WILDCARD_TOKEN,
                BuyerMocPostureKind.BUYER_EXPLICIT.value,
                WILDCARD_TOKEN,
            ),
            output_modality=SlotEpistemicModality.EXPLICIT_BUYER_FACT,
            output_attention=TrafficLightAttention.AMBER,
            action_code=MaterialSelectionActionKind.KEEP_BUYER_EXPLICIT_MOC.value,
            extra_outputs=(("offer_clause_code", "CLAR_BUYER_SPEC_MOC_UNCHARACTERIZED_STREAM"),),
            rationale="Honors explicit EPC buyer MOC with zero known constituent vetoes under contractual responsibility note.",
        ),
        # R04: Vendor Blank MOC + Full Lowest-Cost Interval Dominance -> Auto-Select GREEN (12 states)
        DeclarativeDecisionRule(
            rule_id="R04_VENDOR_UNIVERSAL_DOMINANCE_GREEN",
            rule_lexorank="0040",
            condition_vector=(
                WILDCARD_TOKEN,
                "FALSE",
                IntervalDominanceState.FULL_LOWEST_COST_COVER.value,
                WILDCARD_TOKEN,
                BuyerMocPostureKind.VENDOR_BLANK.value,
                WILDCARD_TOKEN,
            ),
            output_modality=SlotEpistemicModality.DETERMINISTIC_PHYSICS_DERIVED,
            output_attention=TrafficLightAttention.GREEN,
            action_code=MaterialSelectionActionKind.PICK_MIN_COST_DOMINANT_MOC.value,
            extra_outputs=(("offer_clause_code", "NOTE_INTERVAL_DOMINANCE_VERIFIED"),),
            rationale="Lowest-cost admissible material covers 100% of commercial concentration & SG box.",
        ),
        # R05: Vendor Blank Companion Seal/Shield under Fog -> Inert Companion Seal Hold (18 states)
        DeclarativeDecisionRule(
            rule_id="R05_COMPANION_INERT_SEAL_UNDER_FOG",
            rule_lexorank="0050",
            condition_vector=(
                WILDCARD_TOKEN,
                "FALSE",
                _NON_FULL_DOMINANCE_SET,
                WettedRoleGroupKind.COMPANION_SEAL_OR_SHIELD.value,
                BuyerMocPostureKind.VENDOR_BLANK.value,
                WILDCARD_TOKEN,
            ),
            output_modality=SlotEpistemicModality.CONDITIONAL_BUYER_SPECIFY_HOLD,
            output_attention=TrafficLightAttention.AMBER_RATIFIED_HOLD,
            action_code=MaterialSelectionActionKind.PICK_INERT_COMPANION_SEAL.value,
            extra_outputs=(("offer_clause_code", "HOLD_COMPANION_INERT_SEAL_DISCLOSURE"),),
            rationale="Binds inert fluoropolymer companion seal instead of elastomer under uncharacterized stream.",
        ),
        # R06: Primary Wetted Blank + Non-Dominant Fog + STRICT_RFQ -> Abstain Specify + Pinpoint TQ (9 states)
        DeclarativeDecisionRule(
            rule_id="R06_PRIMARY_STRICT_ABSTAIN_SPECIFY",
            rule_lexorank="0060",
            condition_vector=(
                WILDCARD_TOKEN,
                "FALSE",
                _NON_FULL_DOMINANCE_SET,
                WettedRoleGroupKind.PRIMARY_STRUCTURAL_WETTED.value,
                BuyerMocPostureKind.VENDOR_BLANK.value,
                QuoteHumilityModeKind.STRICT_RFQ.value,
            ),
            output_modality=SlotEpistemicModality.UNKNOWN_ABSTAINED_SPECIFY,
            output_attention=TrafficLightAttention.AMBER_RATIFIED_HOLD,
            action_code=MaterialSelectionActionKind.ABSTAIN_SLOT_SPECIFY.value,
            extra_outputs=(("offer_clause_code", "TQ_REQUIRED_WETTED_FLUID_PREMISE"),),
            rationale="Refuses to guess or silently 4x over-engineer primary wetted MOC under STRICT_RFQ.",
        ),
        # R07: Primary Wetted Blank + Non-Dominant Fog + PROVISIONAL_BUDGETARY -> Conservative Hold (9 states)
        DeclarativeDecisionRule(
            rule_id="R07_PRIMARY_PROVISIONAL_BUDGETARY_HOLD",
            rule_lexorank="0070",
            condition_vector=(
                WILDCARD_TOKEN,
                "FALSE",
                _NON_FULL_DOMINANCE_SET,
                WettedRoleGroupKind.PRIMARY_STRUCTURAL_WETTED.value,
                BuyerMocPostureKind.VENDOR_BLANK.value,
                QuoteHumilityModeKind.PROVISIONAL_BUDGETARY.value,
            ),
            output_modality=SlotEpistemicModality.CONDITIONAL_BUYER_SPECIFY_HOLD,
            output_attention=TrafficLightAttention.AMBER_RATIFIED_HOLD,
            action_code=MaterialSelectionActionKind.PICK_PROVISIONAL_CONSERVATIVE_MOC.value,
            extra_outputs=(("offer_clause_code", "BANNER_PROVISIONAL_CONSERVATIVE_MOC_ASSUMPTION"),),
            rationale="Proposes conservative envelope material under explicit Screen-2 ratification hold.",
        ),
    )
    table = DeclarativeDecisionTableAST(
        table_id="DT01_WETTED_ROLE_MODALITY",
        hit_policy=DecisionHitPolicy.UNIQUE,
        input_axes=axes,
        rules=rules,
    )
    verified = verify_decision_table_completeness_and_safety(
        table,
        safety_veto_axis_index=1,
        safety_veto_token="TRUE",
    )
    if verified != 192:
        raise AssertionError(f"Expected 192 DT-01 states, got {verified}")
    return table


def build_canonical_dt02_fluid_fog_tq_table() -> DeclarativeDecisionTableAST:
    """Builds & verifies `DT-02` (`COLLECT_SET` delta-minimal pinpoint Technical Query collector)."""
    axes: tuple[tuple[str, tuple[str, ...]], ...] = (
        ("fluid_regime", tuple(e.value for e in FluidEpistemicRegimeKind)),
        ("interval_dominance", tuple(e.value for e in IntervalDominanceState)),
        ("conc_missing", ("TRUE", "FALSE")),
        ("temp_missing", ("TRUE", "FALSE")),
        ("sg_missing_on_float", ("TRUE", "FALSE")),
        ("buyer_moc_vetoed", ("TRUE", "FALSE")),
    )
    rules: tuple[DeclarativeDecisionRule, ...] = (
        DeclarativeDecisionRule(
            rule_id="TQ01_CONFIRM_VETO_OVERRIDE",
            rule_lexorank="0010",
            condition_vector=(WILDCARD_TOKEN, WILDCARD_TOKEN, WILDCARD_TOKEN, WILDCARD_TOKEN, WILDCARD_TOKEN, "TRUE"),
            output_modality=SlotEpistemicModality.UNKNOWN_ABSTAINED_SPECIFY,
            output_attention=TrafficLightAttention.RED,
            action_code=FluidTqPromptCode.CONFIRM_BUYER_MOC_OVERRIDE_AGAINST_VETO.value,
            rationale="Buyer MOC conflicts with a detected chemical or P-T hard veto.",
        ),
        DeclarativeDecisionRule(
            rule_id="TQ02_ASK_CONC_ON_SPLIT_OR_UNBOUNDED",
            rule_lexorank="0020",
            condition_vector=(
                FluidEpistemicRegimeKind.F2_SPECIES_PARTIAL_BOX.value,
                frozenset(
                    {
                        IntervalDominanceState.ECONOMIC_CONCENTRATION_SPLIT.value,
                        IntervalDominanceState.UNBOUNDED_TEMP_OR_NO_COVER.value,
                    }
                ),
                "TRUE",
                WILDCARD_TOKEN,
                WILDCARD_TOKEN,
                WILDCARD_TOKEN,
            ),
            output_modality=SlotEpistemicModality.UNKNOWN_ABSTAINED_SPECIFY,
            output_attention=TrafficLightAttention.AMBER_RATIFIED_HOLD,
            action_code=FluidTqPromptCode.ASK_CONC_WT_PCT.value,
            rationale="Concentration wt% splits material tier or safety compatibility.",
        ),
        DeclarativeDecisionRule(
            rule_id="TQ03_ASK_TEMP_WHEN_MISSING",
            rule_lexorank="0030",
            condition_vector=(WILDCARD_TOKEN, _NON_FULL_DOMINANCE_SET, WILDCARD_TOKEN, "TRUE", WILDCARD_TOKEN, WILDCARD_TOKEN),
            output_modality=SlotEpistemicModality.UNKNOWN_ABSTAINED_SPECIFY,
            output_attention=TrafficLightAttention.AMBER_RATIFIED_HOLD,
            action_code=FluidTqPromptCode.ASK_OP_AND_DESIGN_TEMP_C.value,
            rationale="Operating and design temperature required to bound corrosion and P-T envelope.",
        ),
        DeclarativeDecisionRule(
            rule_id="TQ04_ASK_MIXTURE_COMPOSITION",
            rule_lexorank="0040",
            condition_vector=(
                FluidEpistemicRegimeKind.F3_MIXTURE_OR_UNLISTED_FOG.value,
                WILDCARD_TOKEN,
                WILDCARD_TOKEN,
                WILDCARD_TOKEN,
                WILDCARD_TOKEN,
                WILDCARD_TOKEN,
            ),
            output_modality=SlotEpistemicModality.UNKNOWN_ABSTAINED_SPECIFY,
            output_attention=TrafficLightAttention.AMBER_RATIFIED_HOLD,
            action_code=FluidTqPromptCode.ASK_MIXTURE_COMPOSITION_TRACE_HAZARDS.value,
            rationale="Unlisted/mixture stream requires constituent acids, halides, fluorides, and solvents.",
        ),
        DeclarativeDecisionRule(
            rule_id="TQ05_ASK_FLOAT_MIN_SG",
            rule_lexorank="0050",
            condition_vector=(WILDCARD_TOKEN, WILDCARD_TOKEN, WILDCARD_TOKEN, WILDCARD_TOKEN, "TRUE", WILDCARD_TOKEN),
            output_modality=SlotEpistemicModality.UNKNOWN_ABSTAINED_SPECIFY,
            output_attention=TrafficLightAttention.AMBER_RATIFIED_HOLD,
            action_code=FluidTqPromptCode.ASK_MIN_SG_AND_SOLIDS_PCT.value,
            rationale="Buoyancy instrument requires minimum liquid specific gravity at operating temperature.",
        ),
    )
    table = DeclarativeDecisionTableAST(
        table_id="DT02_FLUID_FOG_TQ_COLLECTOR",
        hit_policy=DecisionHitPolicy.COLLECT_SET,
        input_axes=axes,
        rules=rules,
    )
    verify_decision_table_completeness_and_safety(table)
    return table


def build_canonical_dt03_process_fouling_guard_table() -> DeclarativeDecisionTableAST:
    """Builds & verifies `DT-03` (`COLLECT_SET` sensor-geometry fouling suitability guard)."""
    axes: tuple[tuple[str, tuple[str, ...]], ...] = (
        ("sensing_geometry_class", tuple(e.value for e in SensingGeometryClass)),
        ("media_physical_flag", tuple(e.value for e in ProcessMediaPhysicalFlag)),
    )
    rules: tuple[DeclarativeDecisionRule, ...] = (
        DeclarativeDecisionRule(
            rule_id="FL01_CAGE_SLURRY_OR_CRYSTALLIZING",
            rule_lexorank="0010",
            condition_vector=(
                SensingGeometryClass.BYPASS_FLOAT_CAGE.value,
                frozenset(
                    {
                        ProcessMediaPhysicalFlag.SLURRY_SUSPENDED_SOLIDS.value,
                        ProcessMediaPhysicalFlag.CRYSTALLIZING_SCALING.value,
                        ProcessMediaPhysicalFlag.VISCOUS_STICKY_COATING.value,
                    }
                ),
            ),
            output_modality=SlotEpistemicModality.CONDITIONAL_BUYER_SPECIFY_HOLD,
            output_attention=TrafficLightAttention.AMBER,
            action_code="SLURRY_CAGE_FLUSH_DRAIN_ADVISORY",
            rationale="Bypass float chamber risks solids bridging without full-bore drain and flushing port.",
        ),
        DeclarativeDecisionRule(
            rule_id="FL02_SIGHT_GLASS_FOULING",
            rule_lexorank="0020",
            condition_vector=(
                SensingGeometryClass.TUBULAR_OR_FLAT_SIGHT_GLASS.value,
                frozenset(
                    {
                        ProcessMediaPhysicalFlag.SLURRY_SUSPENDED_SOLIDS.value,
                        ProcessMediaPhysicalFlag.VISCOUS_STICKY_COATING.value,
                        ProcessMediaPhysicalFlag.CRYSTALLIZING_SCALING.value,
                    }
                ),
            ),
            output_modality=SlotEpistemicModality.CONDITIONAL_BUYER_SPECIFY_HOLD,
            output_attention=TrafficLightAttention.AMBER,
            action_code="OPTICAL_FOULING_GAUGE_COCK_PLUGGING_ADVISORY",
            rationale="Opaque/viscous/scaling media coats optical window and plugs narrow gauge-cock passages.",
        ),
        DeclarativeDecisionRule(
            rule_id="FL03_VENTED_CAPILLARY_SLURRY_VETO",
            rule_lexorank="0030",
            condition_vector=(
                SensingGeometryClass.VENTED_HYDROSTATIC_CAPILLARY.value,
                frozenset(
                    {
                        ProcessMediaPhysicalFlag.SLURRY_SUSPENDED_SOLIDS.value,
                        ProcessMediaPhysicalFlag.CRYSTALLIZING_SCALING.value,
                    }
                ),
            ),
            output_modality=SlotEpistemicModality.UNKNOWN_ABSTAINED_SPECIFY,
            output_attention=TrafficLightAttention.RED,
            action_code="SUBMERGED_CAPILLARY_DIAPHRAGM_CLOG_VETO",
            rationale="Open nose-cone hydrostatic transmitter clogs in heavy slurry/crystallizing solids.",
        ),
        DeclarativeDecisionRule(
            rule_id="FL04_ULTRASONIC_HEAVY_FOAM_VETO",
            rule_lexorank="0040",
            condition_vector=(
                SensingGeometryClass.ULTRASONIC_AIR_ACOUSTIC.value,
                ProcessMediaPhysicalFlag.HEAVY_FOAM_AGITATION.value,
            ),
            output_modality=SlotEpistemicModality.UNKNOWN_ABSTAINED_SPECIFY,
            output_attention=TrafficLightAttention.RED,
            action_code="ACOUSTIC_FOAM_ABSORPTION_VETO",
            rationale="Heavy surface foam absorbs air-acoustic ultrasonic pulses.",
        ),
        DeclarativeDecisionRule(
            rule_id="FL05_CONDUCTIVITY_LOW_DIELECTRIC_VETO",
            rule_lexorank="0050",
            condition_vector=(
                SensingGeometryClass.CONDUCTIVITY_CAPACITANCE_PROBE.value,
                ProcessMediaPhysicalFlag.LOW_DIELECTRIC_MEDIA.value,
            ),
            output_modality=SlotEpistemicModality.UNKNOWN_ABSTAINED_SPECIFY,
            output_attention=TrafficLightAttention.AMBER,
            action_code="LOW_DIELECTRIC_CONDUCTIVITY_ADVISORY",
            rationale="Non-conductive / low-dielectric media requires insulated capacitance or float/radar principle.",
        ),
    )
    table = DeclarativeDecisionTableAST(
        table_id="DT03_PROCESS_FOULING_GEOMETRY_GUARD",
        hit_policy=DecisionHitPolicy.COLLECT_SET,
        input_axes=axes,
        rules=rules,
    )
    verify_decision_table_completeness_and_safety(table)
    return table


DT01_WETTED_ROLE_MODALITY_TABLE: DeclarativeDecisionTableAST = build_canonical_dt01_wetted_role_modality_table()
DT02_FLUID_FOG_TQ_TABLE: DeclarativeDecisionTableAST = build_canonical_dt02_fluid_fog_tq_table()
DT03_PROCESS_FOULING_GUARD_TABLE: DeclarativeDecisionTableAST = build_canonical_dt03_process_fouling_guard_table()


def _normalize_phrase(text: str) -> str:
    return re.sub(r"[^A-Z0-9%+\-]+", " ", (text or "").strip().upper()).strip()


def classify_fluid_epistemic_profile(
    raw_fluid_text: str,
    profiles: Sequence[FluidEpistemicProfile],
) -> FluidEpistemicProfile:
    """Matches buyer fluid text to `F1 / F2 / F3`; unrecognized inputs fail closed to `F3` (`Wall 3`)."""
    norm = _normalize_phrase(raw_fluid_text)
    if not norm:
        return FluidEpistemicProfile(
            fluid_key="UNSPECIFIED_FLUID_FOG",
            epistemic_regime=FluidEpistemicRegimeKind.F3_MIXTURE_OR_UNLISTED_FOG,
            species_id=None,
        )

    # 1. Exact key or alias match first (prevents mixture phrases like 'Acidic HF Effluent' matching pure 'HF')
    for prof in profiles:
        candidates = (prof.fluid_key, *(prof.lexical_aliases or ()))
        for cand in candidates:
            if _normalize_phrase(cand) == norm:
                return prof

    # 2. Check explicit F3 mixture keywords before partial species substrings
    padded = f" {norm} "
    for prof in profiles:
        if prof.epistemic_regime is not FluidEpistemicRegimeKind.F3_MIXTURE_OR_UNLISTED_FOG:
            continue
        for cand in (prof.fluid_key, *(prof.lexical_aliases or ())):
            c_norm = _normalize_phrase(cand)
            if c_norm and f" {c_norm} " in padded:
                return prof

    # 3. Single-species qualified phrase (e.g. 'Aqueous Hydrochloric Acid 30%') without mixture words
    mixture_words = ("EFFLUENT", "MIXTURE", "MIX", "SLURRY", "WASH", "LIQUOR", "WASTE", "SOLVENT MIX")
    if not any(f" {mw} " in padded for mw in mixture_words):
        for prof in profiles:
            for cand in (prof.fluid_key, *(prof.lexical_aliases or ())):
                c_norm = _normalize_phrase(cand)
                if len(c_norm) >= 2 and f" {c_norm} " in padded:
                    return prof

    return FluidEpistemicProfile(
        fluid_key="UNLISTED_PROPRIETARY_OR_MIXTURE_FOG",
        epistemic_regime=FluidEpistemicRegimeKind.F3_MIXTURE_OR_UNLISTED_FOG,
        species_id=None,
    )


def covers_concentration_interval_exactly(
    bands: Sequence[IsocorrosionEnvelopeBand],
    *,
    conc_lo_pct: Decimal,
    conc_hi_pct: Decimal,
    temp_lo_c: Decimal,
    temp_hi_c: Decimal,
) -> tuple[bool, Decimal | None]:
    """Exact sorted `Decimal` interval-cover sweep returning `(covers_full_box, max_contiguous_conc_pct)`."""
    valid_spans: list[tuple[Decimal, Decimal]] = []
    for b in bands:
        if b.verdict_state is not CorrosionVerdictState.COMPATIBLE_A:
            continue
        if b.t_min_c <= temp_lo_c and temp_hi_c <= b.t_max_c:
            valid_spans.append((b.conc_min_pct, b.conc_max_pct))

    if not valid_spans:
        return False, None

    valid_spans.sort(key=lambda pair: (pair[0], pair[1]))
    covered_until = conc_lo_pct
    started = False

    for c_min, c_max in valid_spans:
        if c_max < covered_until:
            continue
        if c_min > covered_until:
            return False, (covered_until if started else None)
        started = True
        if c_max > covered_until:
            covered_until = c_max
        if covered_until >= conc_hi_pct:
            return True, covered_until

    return (started and covered_until >= conc_hi_pct), (covered_until if started else None)


def _max_compatible_subband_ceiling(
    bands: Sequence[IsocorrosionEnvelopeBand],
    *,
    conc_lo_pct: Decimal,
    conc_hi_pct: Decimal,
    temp_lo_c: Decimal,
    temp_hi_c: Decimal,
) -> Decimal | None:
    best_hi: Decimal | None = None
    for b in bands:
        if b.verdict_state is not CorrosionVerdictState.COMPATIBLE_A:
            continue
        if b.t_min_c <= temp_lo_c and temp_hi_c <= b.t_max_c:
            lo = max(b.conc_min_pct, conc_lo_pct)
            hi = min(b.conc_max_pct, conc_hi_pct)
            if lo <= hi and (best_hi is None or hi > best_hi):
                best_hi = hi
    return best_hi


def quantify_interval_dominance(
    corrosion_ast: CompiledCorrosionMatrixAST,
    *,
    species_id: str,
    conc_lo_pct: Decimal,
    conc_hi_pct: Decimal,
    temp_lo_c: Decimal | None,
    temp_hi_c: Decimal | None,
    effective_min_fluid_sg: Decimal | None,
    candidates: Sequence[CandidateMaterialRankSpec],
) -> IntervalDominanceResult:
    """Computes `FULL_LOWEST_COST_COVER` vs `ECONOMIC_CONCENTRATION_SPLIT` vs `UNBOUNDED_TEMP_OR_NO_COVER`."""
    if temp_lo_c is None or temp_hi_c is None:
        return IntervalDominanceResult(
            state=IntervalDominanceState.UNBOUNDED_TEMP_OR_NO_COVER,
            dominant_min_cost_material=None,
            cheapest_partial_material=None,
            split_boundary_conc_pct=None,
        )

    sp_up = species_id.strip().upper()
    full_survivors: list[tuple[int, str]] = []
    partial_survivors: list[tuple[int, str, Decimal]] = []

    for cand in candidates:
        if not cand.pt_admissible:
            continue
        if cand.min_float_sg_required is not None:
            if effective_min_fluid_sg is None or effective_min_fluid_sg < cand.min_float_sg_required:
                continue

        mat_up = cand.material_code.strip().upper()
        bands = tuple(
            b
            for b in corrosion_ast.bands
            if b.species_id.strip().upper() == sp_up and b.material_code.strip().upper() == mat_up
        )
        full_ok, contig_hi = covers_concentration_interval_exactly(
            bands,
            conc_lo_pct=conc_lo_pct,
            conc_hi_pct=conc_hi_pct,
            temp_lo_c=temp_lo_c,
            temp_hi_c=temp_hi_c,
        )
        if full_ok:
            full_survivors.append((cand.cost_proxy_rank, mat_up))
            partial_survivors.append((cand.cost_proxy_rank, mat_up, conc_hi_pct))
        else:
            sub_hi = contig_hi or _max_compatible_subband_ceiling(
                bands,
                conc_lo_pct=conc_lo_pct,
                conc_hi_pct=conc_hi_pct,
                temp_lo_c=temp_lo_c,
                temp_hi_c=temp_hi_c,
            )
            if sub_hi is not None:
                partial_survivors.append((cand.cost_proxy_rank, mat_up, sub_hi))

    if not full_survivors:
        partial_survivors.sort(key=lambda item: (item[0], item[1]))
        cheapest_part = partial_survivors[0][1] if partial_survivors else None
        split_at = partial_survivors[0][2] if partial_survivors else None
        return IntervalDominanceResult(
            state=IntervalDominanceState.UNBOUNDED_TEMP_OR_NO_COVER,
            dominant_min_cost_material=None,
            cheapest_partial_material=cheapest_part,
            split_boundary_conc_pct=split_at,
        )

    full_survivors.sort(key=lambda item: (item[0], item[1]))
    partial_survivors.sort(key=lambda item: (item[0], item[1]))
    best_full_rank, best_full_mat = full_survivors[0]
    best_part_rank, best_part_mat, best_part_hi = partial_survivors[0]

    if best_part_rank < best_full_rank:
        return IntervalDominanceResult(
            state=IntervalDominanceState.ECONOMIC_CONCENTRATION_SPLIT,
            dominant_min_cost_material=best_full_mat,
            cheapest_partial_material=best_part_mat,
            split_boundary_conc_pct=best_part_hi,
        )

    return IntervalDominanceResult(
        state=IntervalDominanceState.FULL_LOWEST_COST_COVER,
        dominant_min_cost_material=best_full_mat,
        cheapest_partial_material=best_part_mat,
        split_boundary_conc_pct=None,
    )


def scan_constituent_hazard_veto(
    corrosion_ast: CompiledCorrosionMatrixAST,
    lexemes: Sequence[MixtureHazardLexeme],
    *,
    raw_fluid_text: str,
    wetted_role: str,
    material_code: str,
    probe_temp_c: Decimal,
    shield_code: str | None = None,
    liner_thickness_mm: Decimal | None = None,
    substrate_material_code: str | None = None,
) -> tuple[bool, tuple[str, ...]]:
    """Projects lower-bound constituent vetoes out of `F3` mixture text (e.g., `HF` on optical glass)."""
    padded = f" {_normalize_phrase(raw_fluid_text)} "
    triggered: list[str] = []

    for lex in lexemes:
        pat = _normalize_phrase(lex.token_pattern)
        if not pat or f" {pat} " not in padded:
            continue
        if lex.implied_species_id is None:
            continue
        verdict = evaluate_wetted_vector_corrosion(
            corrosion_ast,
            FluidOperatingDemand(
                species_id=lex.implied_species_id,
                concentration_pct=lex.veto_probe_conc_pct,
                operating_temp_c=probe_temp_c,
            ),
            role_bindings_override=(
                ResolvedWettedComponentBinding(
                    wetted_role=wetted_role,
                    material_code=material_code,
                    shield_code=shield_code,
                    liner_thickness_mm=liner_thickness_mm,
                    substrate_material_code=substrate_material_code,
                ),
            ),
        )
        if verdict.overall_verdict is CorrosionVerdictState.INCOMPATIBLE_VETO:
            triggered.append(lex.implied_species_id)

    return (len(triggered) > 0, tuple(dict.fromkeys(triggered)))


_ATTENTION_WORST_ORDER: dict[TrafficLightAttention, int] = {
    TrafficLightAttention.RED: 0,
    TrafficLightAttention.AMBER_RATIFIED_HOLD: 1,
    TrafficLightAttention.AMBER: 2,
    TrafficLightAttention.GREEN: 3,
}


def evaluate_wetted_fluid_humility(
    *,
    raw_fluid_text: str,
    profiles: Sequence[FluidEpistemicProfile],
    hazard_lexemes: Sequence[MixtureHazardLexeme],
    corrosion_ast: CompiledCorrosionMatrixAST,
    candidates: Sequence[CandidateMaterialRankSpec],
    role_inputs: Sequence[WettedRoleHumilityInput],
    stated_conc_pct: Decimal | None = None,
    operating_temp_c: Decimal | None = None,
    operating_sg: Decimal | None = None,
    requires_float_buoyancy_sg: bool = False,
    quote_mode: QuoteHumilityModeKind = QuoteHumilityModeKind.STRICT_RFQ,
    sensing_geometry_class: SensingGeometryClass | None = None,
    media_physical_flags: Sequence[ProcessMediaPhysicalFlag] = (),
    family_fouling_rules: Sequence[FamilyFoulingLimitRule] = (),
    dt01_table: DeclarativeDecisionTableAST = DT01_WETTED_ROLE_MODALITY_TABLE,
    dt02_table: DeclarativeDecisionTableAST = DT02_FLUID_FOG_TQ_TABLE,
    dt03_table: DeclarativeDecisionTableAST = DT03_PROCESS_FOULING_GUARD_TABLE,
) -> FluidHumilityEvaluationReport:
    """Evaluates `Q-SS-07` fluid regime, interval dominance, constituent vetoes, `DT-01`, `DT-02` & `DT-03`."""
    prof = classify_fluid_epistemic_profile(raw_fluid_text, profiles)
    eff_t_lo = operating_temp_c
    eff_t_hi = operating_temp_c
    if operating_temp_c is None and prof.allows_ambient_temp_default:
        eff_t_lo = prof.ambient_default_t_min_c
        eff_t_hi = prof.ambient_default_t_max_c

    probe_temp = eff_t_hi if eff_t_hi is not None else Decimal("40.00")
    eff_sg = operating_sg if operating_sg is not None else prof.min_sg_across_plausible_box

    if prof.epistemic_regime is FluidEpistemicRegimeKind.F1_UTILITY_CONC_FREE:
        if eff_t_hi is not None and prof.species_id is not None:
            dom = quantify_interval_dominance(
                corrosion_ast,
                species_id=prof.species_id,
                conc_lo_pct=Decimal("0.00"),
                conc_hi_pct=Decimal("100.00"),
                temp_lo_c=eff_t_lo,
                temp_hi_c=eff_t_hi,
                effective_min_fluid_sg=eff_sg,
                candidates=candidates,
            )
        elif eff_t_hi is not None:
            avail = [c for c in candidates if c.pt_admissible]
            avail.sort(key=lambda c: (c.cost_proxy_rank, c.material_code))
            best = avail[0].material_code if avail else None
            dom = IntervalDominanceResult(
                state=(
                    IntervalDominanceState.FULL_LOWEST_COST_COVER
                    if best is not None
                    else IntervalDominanceState.UNBOUNDED_TEMP_OR_NO_COVER
                ),
                dominant_min_cost_material=best,
                cheapest_partial_material=best,
            )
        else:
            dom = IntervalDominanceResult(
                state=IntervalDominanceState.UNBOUNDED_TEMP_OR_NO_COVER,
                dominant_min_cost_material=None,
                cheapest_partial_material=None,
            )
    elif prof.epistemic_regime is FluidEpistemicRegimeKind.F2_SPECIES_PARTIAL_BOX and prof.species_id is not None:
        c_lo = stated_conc_pct if stated_conc_pct is not None else (prof.plausible_conc_min_pct or Decimal("0.10"))
        c_hi = stated_conc_pct if stated_conc_pct is not None else (prof.plausible_conc_max_pct or Decimal("100.00"))
        dom = quantify_interval_dominance(
            corrosion_ast,
            species_id=prof.species_id,
            conc_lo_pct=c_lo,
            conc_hi_pct=c_hi,
            temp_lo_c=eff_t_lo,
            temp_hi_c=eff_t_hi,
            effective_min_fluid_sg=eff_sg,
            candidates=candidates,
        )
    else:
        dom = IntervalDominanceResult(
            state=IntervalDominanceState.NOT_APPLICABLE_F3,
            dominant_min_cost_material=None,
            cheapest_partial_material=None,
        )

    role_outcomes: list[RoleHumilityDecisionOutcome] = []
    any_buyer_vetoed = False

    for r_in in role_inputs:
        posture = (
            BuyerMocPostureKind.BUYER_EXPLICIT
            if r_in.buyer_explicit_material is not None and r_in.buyer_explicit_material.strip() != ""
            else BuyerMocPostureKind.VENDOR_BLANK
        )
        candidate_mat_for_veto = (
            r_in.buyer_explicit_material.strip().upper()
            if posture is BuyerMocPostureKind.BUYER_EXPLICIT and r_in.buyer_explicit_material is not None
            else (dom.dominant_min_cost_material or r_in.inert_companion_material or "")
        )

        has_veto = bool(r_in.pt_breached)
        hazard_hits: tuple[str, ...] = ()
        if candidate_mat_for_veto:
            c_veto, h_species = scan_constituent_hazard_veto(
                corrosion_ast,
                hazard_lexemes,
                raw_fluid_text=raw_fluid_text,
                wetted_role=r_in.wetted_role,
                material_code=candidate_mat_for_veto,
                probe_temp_c=probe_temp,
                shield_code=r_in.shield_code,
            )
            if c_veto:
                has_veto = True
                hazard_hits = h_species

            if (
                not has_veto
                and posture is BuyerMocPostureKind.BUYER_EXPLICIT
                and prof.species_id is not None
                and stated_conc_pct is not None
                and eff_t_hi is not None
            ):
                direct_v = evaluate_wetted_vector_corrosion(
                    corrosion_ast,
                    FluidOperatingDemand(
                        species_id=prof.species_id,
                        concentration_pct=stated_conc_pct,
                        operating_temp_c=eff_t_hi,
                    ),
                    role_bindings_override=(
                        ResolvedWettedComponentBinding(
                            wetted_role=r_in.wetted_role,
                            material_code=candidate_mat_for_veto,
                            shield_code=r_in.shield_code,
                        ),
                    ),
                )
                if direct_v.overall_verdict is CorrosionVerdictState.INCOMPATIBLE_VETO:
                    has_veto = True
                    hazard_hits = (prof.species_id,)

        if has_veto and posture is BuyerMocPostureKind.BUYER_EXPLICIT:
            any_buyer_vetoed = True

        dt01_rule = evaluate_decision_table(
            dt01_table,
            {
                "fluid_regime": prof.epistemic_regime.value,
                "has_known_veto_or_pt_breach": "TRUE" if has_veto else "FALSE",
                "interval_dominance": dom.state.value,
                "role_group": r_in.role_group.value,
                "buyer_moc_posture": posture.value,
                "quote_mode": quote_mode.value,
            },
        )
        act = MaterialSelectionActionKind(dt01_rule.action_code)
        extra_map = dict(dt01_rule.extra_outputs)

        action_token_map: dict[MaterialSelectionActionKind, str] = {
            MaterialSelectionActionKind.REJECT_KNOWN_HAZARD_OR_PT_VETO: r_in.abstention_token,
            MaterialSelectionActionKind.KEEP_BUYER_EXPLICIT_MOC: (r_in.buyer_explicit_material or r_in.abstention_token),
            MaterialSelectionActionKind.PICK_MIN_COST_DOMINANT_MOC: (
                dom.dominant_min_cost_material or r_in.inert_companion_material or r_in.abstention_token
            ),
            MaterialSelectionActionKind.PICK_INERT_COMPANION_SEAL: (
                r_in.inert_companion_material or r_in.abstention_token
            ),
            MaterialSelectionActionKind.PICK_PROVISIONAL_CONSERVATIVE_MOC: (
                dom.dominant_min_cost_material
                or r_in.provisional_conservative_material
                or r_in.abstention_token
            ),
            MaterialSelectionActionKind.ABSTAIN_SLOT_SPECIFY: r_in.abstention_token,
        }
        chosen_tok = action_token_map[act]

        role_outcomes.append(
            RoleHumilityDecisionOutcome(
                wetted_role=r_in.wetted_role,
                role_group=r_in.role_group,
                selected_material_or_token=chosen_tok,
                modality=dt01_rule.output_modality,
                attention=dt01_rule.output_attention,
                action=act,
                offer_clause_code=extra_map.get("offer_clause_code", ""),
                matched_rule_id=dt01_rule.rule_id,
                triggered_hazard_species=hazard_hits,
            )
        )

    dt02_hits = evaluate_decision_table_collect(
        dt02_table,
        {
            "fluid_regime": prof.epistemic_regime.value,
            "interval_dominance": dom.state.value,
            "conc_missing": "TRUE" if stated_conc_pct is None else "FALSE",
            "temp_missing": "TRUE" if eff_t_hi is None else "FALSE",
            "sg_missing_on_float": "TRUE" if (requires_float_buoyancy_sg and eff_sg is None) else "FALSE",
            "buyer_moc_vetoed": "TRUE" if any_buyer_vetoed else "FALSE",
        },
    )
    tq_codes = tuple(FluidTqPromptCode(r.action_code) for r in dt02_hits)
    tq_msgs: list[str] = []
    for code in tq_codes:
        if (
            code is FluidTqPromptCode.ASK_CONC_WT_PCT
            and dom.state is IntervalDominanceState.ECONOMIC_CONCENTRATION_SPLIT
            and dom.cheapest_partial_material is not None
            and dom.dominant_min_cost_material is not None
            and dom.split_boundary_conc_pct is not None
        ):
            tq_msgs.append(
                f"Please confirm exact concentration (wt%): {dom.cheapest_partial_material} covers up to "
                f"{dom.split_boundary_conc_pct}% whereas {dom.dominant_min_cost_material} is required above "
                f"{dom.split_boundary_conc_pct}%."
            )
        else:
             matching_r = next(r for r in dt02_hits if r.action_code == code.value)
             tq_msgs.append(matching_r.rationale)

    fouling_hits: list[FoulingAdvisoryHit] = []
    alt_by_flag: Mapping[ProcessMediaPhysicalFlag, FamilyFoulingLimitRule] = {
        fr.media_physical_flag: fr for fr in family_fouling_rules
    }
    if sensing_geometry_class is not None:
        for m_flag in media_physical_flags:
            fl_rules = evaluate_decision_table_collect(
                dt03_table,
                {
                    "sensing_geometry_class": sensing_geometry_class.value,
                    "media_physical_flag": m_flag.value,
                },
            )
            ov = alt_by_flag.get(m_flag)
            for fl_r in fl_rules:
                fouling_hits.append(
                    FoulingAdvisoryHit(
                        media_flag=m_flag,
                        geometry_class=sensing_geometry_class,
                        attention=ov.severity_attention if ov is not None else fl_r.output_attention,
                        advisory_code=ov.advisory_code if ov is not None else fl_r.action_code,
                        recommended_alt_families=ov.recommended_alt_families if ov is not None else (),
                    )
                )

    all_attentions = [r.attention for r in role_outcomes] + [f.attention for f in fouling_hits]
    overall_att = (
        min(all_attentions, key=lambda a: _ATTENTION_WORST_ORDER[a])
        if all_attentions
        else TrafficLightAttention.GREEN
    )

    return FluidHumilityEvaluationReport(
        raw_fluid_text=raw_fluid_text,
        resolved_fluid_key=prof.fluid_key,
        fluid_regime=prof.epistemic_regime,
        interval_dominance=dom,
        overall_attention=overall_att,
        role_outcomes=tuple(role_outcomes),
        tq_prompts=tq_codes,
        tq_messages=tuple(tq_msgs),
        fouling_advisories=tuple(fouling_hits),
    )

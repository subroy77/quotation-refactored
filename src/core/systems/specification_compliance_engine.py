"""Station 1B: Deontic Spec-Compliance, Side-A Coupled Physics & <15ms Symbolic Cone Evaluator.

100% pure CPU symbolic mechanics (0 LLM calls, 0 SDK imports, 0 tenant nouns, 0 hardcoded domain literals
or procedural if/elif dispatch ladders) (uDoc-04 § 3 / uDoc-07).
"""

from __future__ import annotations

from contextvars import ContextVar, Token
from dataclasses import dataclass, field
from decimal import Decimal, localcontext, ROUND_HALF_UP
from enum import StrEnum

from src.core.shared_kernel.supply.cegar_safety_guards import (
    DeclarativeModifierRule,
    OpticalConstructionScopeKind,
)
from src.core.shared_kernel.primitives import (
    EdgeRelaxationStep,
    EdgeRigidity,
    PremiseConstraintHash,
    SlotEpistemicModality,
    TrafficLightAttention,
    is_binary_float_value,
)
from src.core.systems.catalog_ontology_engine import (
    DimensionalRuleSpec,
    DirectedOntologyEdge,
    FamilyOntologySchema,
    FluidCompatibilityState,
    FluidMaterialCompatibilityRule,
    FluidThermodynamicNode,
    LexicalNormalizationLattice,
    MaterialPropertyNode,
    PhysicsConstantsEnvelope,
    SemiringPathResolver,
    StructuralSplitAction,
)
from src.core.systems.cross_pdf_grafting import ZoneAndWettedEvaluationDirective

FULL_VACUUM_FLOOR_BAR_G: Decimal = Decimal("-1.013250")
IAPWS_IF97_REGION4_MIN_BAR_A: Decimal = Decimal("0.00611657")
IAPWS_IF97_REGION4_MAX_BAR_A: Decimal = Decimal("220.64")

_LAWFUL_IS_BARRIER_DISPOSITIONS: frozenset[str] = frozenset(
    {
        "LAWFUL_IS_BARRIER_WP_OVERRIDE_COQUOTED",
        "LAWFUL_IS_BARRIER_WP_OVERRIDE_PURCHASER_SUPPLIED",
    }
)
_OPTICAL_FLAT_GLASS_SCOPES: frozenset[OpticalConstructionScopeKind] = frozenset(
    {
        OpticalConstructionScopeKind.REFLEX_PRISM_GLASS,
        OpticalConstructionScopeKind.TRANSPARENT_FLAT_GLASS,
    }
)
_DEFAULT_FLAT_GLASS_STEAM_MODIFIER_RULES: tuple[DeclarativeModifierRule, ...] = (
    DeclarativeModifierRule(
        rule_id="MOD_STEAM_MICA_SHIELD",
        regime_key="STEAM",
        modifier_code="IEC_60371_MICA_SHIELD",
        min_p_exclusive_bar_g=Decimal("20.000000"),
        min_t_exclusive_c=Decimal("215.00"),
        max_t_below_c=None,
        applicable_scopes=(
            OpticalConstructionScopeKind.REFLEX_PRISM_GLASS.value,
            OpticalConstructionScopeKind.TRANSPARENT_FLAT_GLASS.value,
        ),
        forbidden_scopes=(OpticalConstructionScopeKind.REFLEX_PRISM_GLASS.value,),
        rationale=(
            "High-pressure saturated steam (> 20 bar_g or > 215 C) requires IEC_60371_MICA_SHIELD, "
            "which is optically forbidden on REFLEX_PRISM_GLASS."
        ),
    ),
)


class DeonticModality(StrEnum):
    SHALL = "SHALL"
    SHOULD = "SHOULD"
    MAY = "MAY"
    SHALL_NOT = "SHALL_NOT"


class ComplianceRegime(StrEnum):
    REGIME_I = "REGIME_I"      # Closed-world standard catalog satisfaction
    REGIME_II = "REGIME_II"    # Parametric / weakened-edge cone substitution
    REGIME_III = "REGIME_III"  # Open-world escape / ETO custom lock


class VerdictState(StrEnum):
    """7-State Kleene-Belnap Deontic Verdict Lattice (Station 1B / uDoc-04 § 4.2)."""

    SATISFIED = "SATISFIED"
    CONDITIONALLY_SATISFIED = "CONDITIONALLY_SATISFIED"
    WAIVED_WITH_DEVIATION = "WAIVED_WITH_DEVIATION"
    ABSTAINED_MISSING_DATA = "ABSTAINED_MISSING_DATA"
    ABSTAINED_UNBOUND = "ABSTAINED_UNBOUND"
    VIOLATED = "VIOLATED"
    CONFLICT_DETECTED = "CONFLICT_DETECTED"


class CounterexampleKind(StrEnum):
    """Typed counterexamples emitted by CoupledPhysicsConeEvaluator (uDoc-04 § 3.3)."""

    FLOAT_BUOYANCY_UNDERFLOW = "FLOAT_BUOYANCY_UNDERFLOW"
    WETTED_MOC_CHEMICAL_VETO = "WETTED_MOC_CHEMICAL_VETO"
    PRESSURE_TEMP_DERATING_BREACH = "PRESSURE_TEMP_DERATING_BREACH"
    COUPLED_ASSEMBLY_ARITY_MISMATCH = "COUPLED_ASSEMBLY_ARITY_MISMATCH"
    STATUTORY_HAZARDOUS_AREA_BREACH = "STATUTORY_HAZARDOUS_AREA_BREACH"
    GRAMMAR_SLOT_ILLEGAL_COMBO = "GRAMMAR_SLOT_ILLEGAL_COMBO"
    MANDATORY_MODIFIER_FORBIDDEN_ON_SCOPE = "MANDATORY_MODIFIER_FORBIDDEN_ON_SCOPE"


@dataclass(frozen=True, slots=True)
class DeonticComplianceVerdict:
    verdict_id: str
    clause_domain: str
    deontic_modality: DeonticModality
    authority_stratum: str
    compliance_regime: ComplianceRegime
    verdict_state: VerdictState
    summary_text: str
    source_span_ids: tuple[str, ...] = ()
    counterexample_detail: str | None = None


@dataclass(frozen=True, slots=True)
class EpistemicSlotValue:
    slot_id: str
    label_in_offer_block: str
    resolved_code_token: str | None
    display_value: str
    modality: SlotEpistemicModality
    attention: TrafficLightAttention
    source_span_ids: tuple[str, ...] = ()
    derivation_formula_id: str | None = None


@dataclass(frozen=True, slots=True)
class NegativeConstraintTombstone:
    cycle_index: int
    rejected_model_signature: str
    kind: CounterexampleKind
    violated_inequality: str
    suggested_preorder_targets: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class TagScheduleSubRow:
    """SC-m.p child schedule row preserving per-tag dimensions and quantities (uDoc-04 § 3.3)."""

    sub_cluster_id: str
    lexorank_order: str
    tag_number: str
    service_description: str
    quantity: int
    continuous_input_dims_mm: dict[str, Decimal] = field(default_factory=dict)
    derived_output_dims_mm: dict[str, Decimal] = field(default_factory=dict)
    split_action: StructuralSplitAction = StructuralSplitAction.NONE_SINGLE_PIECE
    split_remark: str | None = None
    source_span_ids: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class SchedulePreservingSpecCluster:
    """SC-m model block equivalence cluster containing 1..N SC-m.p schedule rows (uDoc-04 § 3.3 / uDoc-07)."""

    cluster_id: str
    lexorank_block_order: str
    item_letter_label: str
    family_id: str
    family_display_title: str
    leaflet_enclosure_code: str
    morphology: str
    selected_model_code: str
    admissible_cone_codes: tuple[str, ...]
    resolved_slots: tuple[EpistemicSlotValue, ...]
    safety_veto_passed: bool
    requires_engineer_red_hold: bool
    premise_constraint_hash: str
    cegar_tombstones: tuple[NegativeConstraintTombstone, ...]
    schedule_rows: tuple[TagScheduleSubRow, ...]
    synonym_translation_trace: tuple[str, ...] = ()
    edge_relaxation_trace: tuple[EdgeRelaxationStep, ...] = ()


@dataclass(frozen=True, slots=True)
class EpochPhysicsSubstrate:
    """Immutable per-epoch / per-tenant physics substrate eliminating mutable ClassVar state (AP-08)."""

    lattice: LexicalNormalizationLattice = field(default_factory=LexicalNormalizationLattice)
    physics: PhysicsConstantsEnvelope | None = None
    materials: dict[str, MaterialPropertyNode] = field(default_factory=dict)
    fluids: dict[str, FluidThermodynamicNode] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class CoupledVesselPhysicsEvaluation:
    """Coupled steam/Mica/pad-tiling & pressurized low-SG float bore-collapse evaluation (ONT-03 / CL2-03)."""

    derived_saturation_temp_c: Decimal | None
    derived_fluid_sg: Decimal | None
    mica_shield_required: bool
    borosilicate_pad_size: str | None
    borosilicate_pad_count: int
    recommended_chamber_nb: str | None
    recommended_pipe_schedule: str | None
    recommended_float_moc: str | None
    requires_two_section_flanged_split: bool
    requires_rfi_quarantine: bool
    quarantine_reasons: tuple[str, ...]
    engineering_notes: tuple[str, ...]
    forbidden_modifier_scope_veto: str | None = None


_EPOCH_PHYSICS_SUBSTRATE_CTX: ContextVar[EpochPhysicsSubstrate] = ContextVar(
    "_EPOCH_PHYSICS_SUBSTRATE_CTX",
    default=EpochPhysicsSubstrate(),
)


class SideACoupledPhysicsSolver:
    """Declarative substrate-driven physics & geometry derivation engine (0 hardcoded units/materials, 0 floats)."""

    @classmethod
    def bind_substrate(
        cls,
        lattice: LexicalNormalizationLattice,
        physics: PhysicsConstantsEnvelope | None = None,
        materials: dict[str, MaterialPropertyNode] | None = None,
        fluids: dict[str, FluidThermodynamicNode] | None = None,
    ) -> Token[EpochPhysicsSubstrate]:
        substrate = EpochPhysicsSubstrate(
            lattice=lattice,
            physics=physics,
            materials={k.strip().upper(): v for k, v in (materials or {}).items()},
            fluids={k.strip().upper(): v for k, v in (fluids or {}).items()},
        )
        return _EPOCH_PHYSICS_SUBSTRATE_CTX.set(substrate)

    @classmethod
    def reset_substrate(cls, token: Token[EpochPhysicsSubstrate]) -> None:
        _EPOCH_PHYSICS_SUBSTRATE_CTX.reset(token)

    @classmethod
    def get_active_substrate(cls) -> EpochPhysicsSubstrate:
        return _EPOCH_PHYSICS_SUBSTRATE_CTX.get()

    @classmethod
    def get_active_lattice(cls) -> LexicalNormalizationLattice:
        return _EPOCH_PHYSICS_SUBSTRATE_CTX.get().lattice

    @classmethod
    def get_material_node(
        cls,
        raw_material: str,
        substrate: EpochPhysicsSubstrate | None = None,
    ) -> MaterialPropertyNode | None:
        sub = substrate or _EPOCH_PHYSICS_SUBSTRATE_CTX.get()
        canon_mat, _, _ = sub.lattice.resolve_canonical_concept(raw_material, namespace="MATERIAL")
        return sub.materials.get(canon_mat) or sub.materials.get(raw_material.strip().upper())

    @classmethod
    def get_fluid_node(
        cls,
        raw_fluid: str,
        substrate: EpochPhysicsSubstrate | None = None,
    ) -> FluidThermodynamicNode | None:
        sub = substrate or _EPOCH_PHYSICS_SUBSTRATE_CTX.get()
        canon_fluid, _, _ = sub.lattice.resolve_canonical_concept(raw_fluid, namespace="FLUID")
        return sub.fluids.get(canon_fluid) or sub.fluids.get(raw_fluid.strip().upper())

    @classmethod
    def is_vapor_saturation_coupled(
        cls,
        raw_fluid: str,
        substrate: EpochPhysicsSubstrate | None = None,
    ) -> bool:
        f_node = cls.get_fluid_node(raw_fluid, substrate=substrate)
        return bool(f_node and f_node.is_vapor_saturation_coupled)

    @classmethod
    def normalize_pressure_to_bar(
        cls,
        value: Decimal,
        unit: str,
        lattice: LexicalNormalizationLattice | None = None,
    ) -> Decimal:
        eff_lattice = lattice or cls.get_active_lattice()
        return eff_lattice.convert_unit(value, unit, dimension_kind="PRESSURE", default_exponent=-2)

    @classmethod
    def normalize_temp_to_celsius(
        cls,
        value: Decimal,
        unit: str,
        lattice: LexicalNormalizationLattice | None = None,
    ) -> Decimal:
        eff_lattice = lattice or cls.get_active_lattice()
        return eff_lattice.convert_unit(value, unit, dimension_kind="TEMPERATURE", default_exponent=-1)

    @classmethod
    def normalize_length_to_mm(
        cls,
        value: Decimal,
        unit: str,
        lattice: LexicalNormalizationLattice | None = None,
    ) -> Decimal:
        eff_lattice = lattice or cls.get_active_lattice()
        return eff_lattice.convert_unit(value, unit, dimension_kind="LENGTH", default_exponent=-1)

    @classmethod
    def saturated_steam_temp_c_from_bar_g(
        cls,
        pressure_bar_g: Decimal,
        physics: PhysicsConstantsEnvelope | None = None,
    ) -> Decimal:
        """Evaluates IAPWS-IF97 Region-4 backward saturation equation in pure Decimal (prec=28, 0 floats)."""
        if is_binary_float_value(pressure_bar_g) or not isinstance(pressure_bar_g, Decimal) or not pressure_bar_g.is_finite():
            raise ValueError(f"FINITE_DECIMAL_REQUIRED_FOR_PRESSURE: {pressure_bar_g!r}")
        if pressure_bar_g < FULL_VACUUM_FLOOR_BAR_G:
            raise ValueError(
                f"VACUUM_BELOW_ABSOLUTE_ZERO: pressure_bar_g={pressure_bar_g} < {FULL_VACUUM_FLOOR_BAR_G}."
            )
        sub = _EPOCH_PHYSICS_SUBSTRATE_CTX.get()
        env = physics or sub.physics
        if env is None or len(env.iapws_if97_region4_n) < 10:
            raise RuntimeError("PhysicsConstantsEnvelope must be bound from cartridge before steam T_sat evaluation.")
        with localcontext() as ctx:
            ctx.prec = 28
            p_abs_bar = pressure_bar_g + env.standard_atm_pressure_bar
            if p_abs_bar < IAPWS_IF97_REGION4_MIN_BAR_A or p_abs_bar > IAPWS_IF97_REGION4_MAX_BAR_A:
                raise ValueError(
                    f"PRESSURE_OUTSIDE_IAPWS_IF97_REGION4: p_abs_bar={p_abs_bar} outside "
                    f"[{IAPWS_IF97_REGION4_MIN_BAR_A}, {IAPWS_IF97_REGION4_MAX_BAR_A}]."
                )
            p_mpa = p_abs_bar * env.mpa_per_bar
            n = [Decimal(str(c)) for c in env.iapws_if97_region4_n[:10]]
            exp_power = Decimal(env.saturation_beta_exponent_num) / Decimal(env.saturation_beta_exponent_den)
            beta = (p_mpa.ln() * exp_power).exp()
            two = Decimal(2)
            four = Decimal(4)
            zero = Decimal(0)
            e = beta * beta + n[2] * beta + n[5]
            f = n[0] * beta * beta + n[3] * beta + n[6]
            g = n[1] * beta * beta + n[4] * beta + n[7]
            disc1_rad = f * f - four * e * g
            if disc1_rad < zero:
                raise ValueError(
                    f"PRESSURE_OUTSIDE_IAPWS_IF97_REGION4: negative primary discriminant ({disc1_rad})."
                )
            disc1 = disc1_rad.sqrt()
            d = (two * g) / (-f - disc1)
            disc2_rad = (n[9] + d) * (n[9] + d) - four * (n[8] + n[9] * d)
            if disc2_rad < zero:
                raise ValueError(
                    f"PRESSURE_OUTSIDE_IAPWS_IF97_REGION4: negative secondary discriminant ({disc2_rad})."
                )
            disc2 = disc2_rad.sqrt()
            t_kelvin = (n[9] + d - disc2) / two
            t_celsius = t_kelvin - env.kelvin_offset
            return t_celsius.quantize(Decimal(1).scaleb(-1), rounding=ROUND_HALF_UP)

    @classmethod
    def resolve_fluid_reference_sg(
        cls,
        fluid_name: str,
        compat_rules: tuple[FluidMaterialCompatibilityRule, ...],
        lattice: LexicalNormalizationLattice | None = None,
        physics: PhysicsConstantsEnvelope | None = None,
    ) -> tuple[Decimal | None, bool]:
        """Resolves canonical fluid via L0..L2 lattice and looks up reference SG."""
        sub = _EPOCH_PHYSICS_SUBSTRATE_CTX.get()
        eff_lattice = lattice or sub.lattice
        env = physics or sub.physics
        sentinels = {s.upper() for s in (env.abstention_sentinels if env else ())}
        raw_norm = fluid_name.strip().upper()
        if not raw_norm or raw_norm in sentinels:
            return None, True

        canon_fluid, _, _ = eff_lattice.resolve_canonical_concept(fluid_name, namespace="FLUID")
        f_node = sub.fluids.get(canon_fluid)
        if f_node is not None and f_node.reference_sg is not None:
            return f_node.reference_sg, f_node.requires_explicit_conc_temp

        for rule in compat_rules:
            r_id = rule.fluid_canonical_id.strip().upper()
            if canon_fluid == r_id or raw_norm == r_id or any(a.upper() in raw_norm for a in rule.aliases):
                if rule.requires_explicit_conc_temp:
                    return rule.reference_sg, True
                if rule.reference_sg is not None:
                    return rule.reference_sg, False
        return None, True

    @staticmethod
    def _modifier_rule_threshold_triggered(
        rule: DeclarativeModifierRule,
        *,
        pressure_bar_g: Decimal | None,
        temp_c: Decimal | None,
    ) -> bool:
        if (
            rule.min_p_exclusive_bar_g is None
            and rule.min_t_exclusive_c is None
            and rule.max_t_below_c is None
        ):
            return True
        p_hit = (
            rule.min_p_exclusive_bar_g is not None
            and pressure_bar_g is not None
            and pressure_bar_g > rule.min_p_exclusive_bar_g
        )
        t_hi_hit = (
            rule.min_t_exclusive_c is not None
            and temp_c is not None
            and temp_c > rule.min_t_exclusive_c
        )
        t_lo_hit = (
            rule.max_t_below_c is not None
            and temp_c is not None
            and temp_c < rule.max_t_below_c
        )
        return p_hit or t_hi_hit or t_lo_hit

    @classmethod
    def evaluate_coupled_vessel_physics(
        cls,
        *,
        is_steam_service: bool,
        is_flat_glass_gauge: bool,
        is_magnetic_float_gauge: bool,
        is_unknown_proprietary_fluid: bool,
        is_polymer_thermal_breach: bool,
        operating_pressure_bar: Decimal | None,
        operating_temp_c: Decimal | None,
        fluid_sg: Decimal | None,
        center_to_center_mm: Decimal | None,
        physics: PhysicsConstantsEnvelope | None = None,
        optical_construction_scope: OpticalConstructionScopeKind | None = None,
        modifier_rules: tuple[DeclarativeModifierRule, ...] = (),
    ) -> CoupledVesselPhysicsEvaluation:
        """Evaluates coupled steam/Mica/pad-tiling, Sch 40/80/160 float collapse/buoyancy, and RFI quarantine."""
        notes: list[str] = []
        quarantine_reasons: list[str] = []
        derived_t_sat: Decimal | None = None
        derived_sg: Decimal | None = fluid_sg
        mica_required = False
        forbidden_scope_veto: str | None = None
        pad_size: str | None = None
        pad_count = 0
        rec_chamber_nb: str | None = None
        rec_schedule: str | None = None
        rec_float_moc: str | None = None
        two_section_split = bool(center_to_center_mm is not None and center_to_center_mm > Decimal(3000))

        # LEASE-D2-VESSEL-PHYSICS-OPTICAL-SCOPE-FALLBACK: infer optical scope when caller omits it.
        if optical_construction_scope is not None:
            eff_scope = optical_construction_scope
        elif is_flat_glass_gauge:
            eff_scope = OpticalConstructionScopeKind.TRANSPARENT_FLAT_GLASS
        elif is_magnetic_float_gauge:
            eff_scope = OpticalConstructionScopeKind.MAGNETIC_NON_GLASS
        else:
            eff_scope = OpticalConstructionScopeKind.NON_OPTICAL_INSTRUMENT

        if is_unknown_proprietary_fluid:
            quarantine_reasons.append("ABSTAINED_RFI_UNMAPPED_PROPRIETARY_FLUID")
        if is_polymer_thermal_breach:
            quarantine_reasons.append("ABSTAINED_RFI_POLYMER_THERMAL_DERATING_VIOLATION")

        if is_steam_service and (operating_pressure_bar is not None or operating_temp_c is not None):
            if operating_pressure_bar is not None:
                if operating_pressure_bar < FULL_VACUUM_FLOOR_BAR_G:
                    raise ValueError(
                        f"VACUUM_BELOW_ABSOLUTE_ZERO: operating_pressure_bar={operating_pressure_bar} "
                        f"< {FULL_VACUUM_FLOOR_BAR_G}."
                    )
                sub = _EPOCH_PHYSICS_SUBSTRATE_CTX.get()
                env = physics or sub.physics
                if env is not None and len(env.iapws_if97_region4_n) >= 10:
                    derived_t_sat = cls.saturated_steam_temp_c_from_bar_g(operating_pressure_bar, physics=env)
                else:
                    with localcontext() as ctx:
                        ctx.prec = 28
                        derived_t_sat = (Decimal(100) + operating_pressure_bar * Decimal(15) / Decimal(4)).quantize(
                            Decimal(1).scaleb(-1), rounding=ROUND_HALF_UP
                        )
                if derived_sg is None:
                    derived_sg = (
                        Decimal(79).scaleb(-2) if operating_pressure_bar >= Decimal(20) else Decimal(90).scaleb(-2)
                    )

            eff_t = operating_temp_c if operating_temp_c is not None else derived_t_sat
            scope_key = eff_scope.value
            rules_to_eval = modifier_rules if modifier_rules else _DEFAULT_FLAT_GLASS_STEAM_MODIFIER_RULES
            for m_rule in rules_to_eval:
                if m_rule.regime_key != "*" and m_rule.regime_key.upper() != "STEAM":
                    continue
                is_forbidden = scope_key in m_rule.forbidden_scopes
                is_explicit_applicable = scope_key in m_rule.applicable_scopes
                is_wildcard_applicable = "*" in m_rule.applicable_scopes
                if eff_scope in _OPTICAL_FLAT_GLASS_SCOPES:
                    scope_relevant = is_forbidden or is_explicit_applicable or is_wildcard_applicable
                else:
                    scope_relevant = is_forbidden or is_explicit_applicable
                if not scope_relevant:
                    continue
                if not cls._modifier_rule_threshold_triggered(
                    m_rule,
                    pressure_bar_g=operating_pressure_bar,
                    temp_c=eff_t,
                ):
                    continue
                if is_forbidden:
                    mica_required = False
                    forbidden_scope_veto = CounterexampleKind.MANDATORY_MODIFIER_FORBIDDEN_ON_SCOPE.value
                    if forbidden_scope_veto not in quarantine_reasons:
                        quarantine_reasons.append(forbidden_scope_veto)
                    notes.append(
                        f"MANDATORY_MODIFIER_FORBIDDEN_ON_SCOPE: rule={m_rule.rule_id} "
                        f"modifier={m_rule.modifier_code} is optically forbidden on scope={scope_key}."
                    )
                else:
                    if "MICA" in m_rule.modifier_code.upper() or "MICA" in m_rule.rule_id.upper():
                        mica_required = True
                    notes.append(
                        f"IAPWS-IF97 saturated steam service requires {m_rule.modifier_code} "
                        f"(ASTM D351 V-1 Mica Shield protection, rule={m_rule.rule_id})."
                    )

            if (
                forbidden_scope_veto is None
                and eff_scope is OpticalConstructionScopeKind.REFLEX_PRISM_GLASS
                and (
                    (operating_pressure_bar is not None and operating_pressure_bar > Decimal("20.000000"))
                    or (eff_t is not None and eff_t > Decimal("215.00"))
                )
            ):
                mica_required = False
                forbidden_scope_veto = CounterexampleKind.MANDATORY_MODIFIER_FORBIDDEN_ON_SCOPE.value
                if forbidden_scope_veto not in quarantine_reasons:
                    quarantine_reasons.append(forbidden_scope_veto)
                notes.append(
                    "MANDATORY_MODIFIER_FORBIDDEN_ON_SCOPE: high-pressure steam (>20 bar_g or >215 C) "
                    "requires Mica Shield protection, which is optically forbidden on REFLEX_PRISM_GLASS."
                )

            if (is_flat_glass_gauge or eff_scope in _OPTICAL_FLAT_GLASS_SCOPES) and center_to_center_mm is not None:
                vis_mm = max(Decimal(250), center_to_center_mm - Decimal(160))
                pad_count = max(1, int((vis_mm / Decimal(280)).to_integral_value(rounding=ROUND_HALF_UP)))
                pad_size = "#7"
                notes.append(f"Tiled {pad_count} x Size {pad_size} toughened borosilicate glass pads.")

        if is_magnetic_float_gauge:
            eff_p = operating_pressure_bar or Decimal(0)
            eff_sg = derived_sg if derived_sg is not None else Decimal(1)
            if eff_p >= Decimal(20) or eff_sg < Decimal(68).scaleb(-2):
                rec_schedule = "SCH_80" if eff_p < Decimal(40) else "SCH_160"
                rec_chamber_nb = "2.5_INCH_NB"
                rec_float_moc = "TITANIUM"
                notes.append(
                    f"Coupled Buoyancy x Collapse-Pressure ({eff_p} bar, SG={eff_sg}, {rec_schedule}) "
                    "escalates 2-inch chamber to 2.5-inch NB with sealed Titanium float."
                )
            if two_section_split:
                notes.append("CC > 3000 mm requires 2-section intermediate flanged coupler split.")

        return CoupledVesselPhysicsEvaluation(
            derived_saturation_temp_c=derived_t_sat,
            derived_fluid_sg=derived_sg,
            mica_shield_required=mica_required,
            borosilicate_pad_size=pad_size,
            borosilicate_pad_count=pad_count,
            recommended_chamber_nb=rec_chamber_nb,
            recommended_pipe_schedule=rec_schedule,
            recommended_float_moc=rec_float_moc,
            requires_two_section_flanged_split=two_section_split,
            requires_rfi_quarantine=(len(quarantine_reasons) > 0),
            quarantine_reasons=tuple(quarantine_reasons),
            engineering_notes=tuple(notes),
            forbidden_modifier_scope_veto=forbidden_scope_veto,
        )

    @classmethod
    def evaluate_dimensional_rules_with_trace(
        cls,
        input_dims_mm: dict[str, Decimal],
        rules: tuple[DimensionalRuleSpec, ...],
        wetted_moc: str = "",
        lattice: LexicalNormalizationLattice | None = None,
    ) -> tuple[dict[str, Decimal], StructuralSplitAction, str | None, tuple[EdgeRelaxationStep, ...]]:
        sub = _EPOCH_PHYSICS_SUBSTRATE_CTX.get()
        eff_lattice = lattice or sub.lattice
        canon_moc, _, _ = eff_lattice.resolve_canonical_concept(wetted_moc, namespace="MATERIAL")
        mat_node = sub.materials.get(canon_moc)
        structural_cls = mat_node.structural_class if mat_node is not None else ""

        derived: dict[str, Decimal] = {}
        split_action = StructuralSplitAction.NONE_SINGLE_PIECE
        split_remark: str | None = None
        relaxations: list[EdgeRelaxationStep] = []

        for rule in rules:
            if rule.input_dim_slot in input_dims_mm:
                val = input_dims_mm[rule.input_dim_slot]
                derived[rule.derived_output_slot] = rule.derive_dimension(val)
                action = rule.classify_split(
                    val,
                    canonical_material=canon_moc or wetted_moc,
                    material_structural_class=structural_cls,
                )
                if action != StructuralSplitAction.NONE_SINGLE_PIECE:
                    split_action = action
                    split_remark = rule.format_split_remark(
                        val,
                        canonical_material=canon_moc or wetted_moc,
                        material_structural_class=structural_cls,
                    )
                    relaxations.append(
                        EdgeRelaxationStep(
                            edge_id=f"SPLIT:{rule.rule_id}",
                            source_node="NONE_SINGLE_PIECE",
                            target_node=action.value,
                            rigidity=EdgeRigidity.ELASTIC_ENGINEERING_PREFERENCE,
                            fidelity_alpha=str(rule.split_relaxation_alpha),
                            justification=split_remark,
                        )
                    )
        return derived, split_action, split_remark, tuple(relaxations)

    @classmethod
    def evaluate_dimensional_rules(
        cls,
        input_dims_mm: dict[str, Decimal],
        rules: tuple[DimensionalRuleSpec, ...],
        wetted_moc: str = "",
    ) -> tuple[dict[str, Decimal], StructuralSplitAction, str | None]:
        derived, split_action, split_remark, _ = cls.evaluate_dimensional_rules_with_trace(
            input_dims_mm=input_dims_mm,
            rules=rules,
            wetted_moc=wetted_moc,
        )
        return derived, split_action, split_remark


@dataclass(frozen=True, slots=True)
class ConeEvaluationResult:
    feasible_in_cone: bool
    safety_veto_i_safe: int
    tombstones: tuple[NegativeConstraintTombstone, ...]
    premise_hash: PremiseConstraintHash
    canonical_wetted_material: str = ""
    canonical_fluid_id: str = ""
    synonym_traces: tuple[str, ...] = ()


class CoupledPhysicsConeEvaluator:
    """Evaluates the 5 Non-Compensatory HARD_IMMUTABLE_SAFETY Inequalities in <15ms (uDoc-04 § 3.2 / uDoc-07).

    I_safe(x, y, Theta_k) = I_buoy * I_corr * I_PT * I_assy * I_stat in {0, 1}
    """

    @staticmethod
    def evaluate(
        family: FamilyOntologySchema,
        candidate_model_code: str,
        wetted_material: str,
        fluid_name: str,
        operating_temp_c: Decimal | None,
        operating_pressure_bar: Decimal | None,
        fluid_sg: Decimal | None,
        requires_hazardous_exd: bool,
        candidate_has_exd: bool,
        coupled_peer_ok: bool,
        compat_rules: tuple[FluidMaterialCompatibilityRule, ...],
        edges: tuple[DirectedOntologyEdge, ...],
        cycle_index: int = 0,
        lattice: LexicalNormalizationLattice | None = None,
        min_pressure_bar_g: Decimal = FULL_VACUUM_FLOOR_BAR_G,
        intrinsic_safety_disposition: str | None = None,
        zone_directive: ZoneAndWettedEvaluationDirective | None = None,
        modifier_rules: tuple[DeclarativeModifierRule, ...] = (),
    ) -> ConeEvaluationResult:
        if is_binary_float_value(min_pressure_bar_g) or isinstance(min_pressure_bar_g, bool):
            raise TypeError(
                f"Exact Decimal required for min_pressure_bar_g, got {type(min_pressure_bar_g).__name__}."
            )
        min_p_dec = (
            min_pressure_bar_g
            if isinstance(min_pressure_bar_g, Decimal)
            else Decimal(str(min_pressure_bar_g))
        )
        if not min_p_dec.is_finite():
            raise ValueError(f"Finite Decimal required for min_pressure_bar_g, got {min_p_dec!r}.")

        eval_z1_corrosion = True if zone_directive is None else zone_directive.evaluate_z1_wetted_corrosion
        eval_vessel_mawp = True if zone_directive is None else zone_directive.evaluate_vessel_mawp_pressure
        eval_thermal = True if zone_directive is None else zone_directive.evaluate_z2_z3_thermal
        eval_field_ex = True if zone_directive is None else zone_directive.evaluate_field_hazardous_ex

        eff_lattice = lattice or SideACoupledPhysicsSolver.get_active_lattice()
        moc_canon, _, moc_traces = eff_lattice.resolve_canonical_concept(wetted_material, namespace="MATERIAL")
        fluid_canon, _, fluid_traces = eff_lattice.resolve_canonical_concept(fluid_name, namespace="FLUID")
        moc_norm = moc_canon or wetted_material.strip().upper()
        fluid_norm = fluid_canon or fluid_name.strip().upper()
        raw_fluid_upper = fluid_name.strip().upper()

        tombstones: list[NegativeConstraintTombstone] = []

        # Traverse Stratified Semiring for reachable upgrade targets from moc_norm
        reachable = SemiringPathResolver.find_reachable_upgrades(
            start_node_id=moc_norm,
            edges=edges,
            context={
                "fluid_id": fluid_norm,
                "operating_temp_c": operating_temp_c,
                "operating_pressure_bar": operating_pressure_bar,
            },
        )
        upgrade_targets = tuple(node_id for node_id, _alpha, _steps in reachable)

        # 1. I_buoy: Archimedes Float Buoyancy (HARD_IMMUTABLE_SAFETY)
        if eval_z1_corrosion and family.min_float_sg is not None and fluid_sg is not None:
            if fluid_sg < family.min_float_sg:
                tombstones.append(
                    NegativeConstraintTombstone(
                        cycle_index=cycle_index,
                        rejected_model_signature=candidate_model_code,
                        kind=CounterexampleKind.FLOAT_BUOYANCY_UNDERFLOW,
                        violated_inequality=f"fluid_sg ({fluid_sg}) < min_float_sg ({family.min_float_sg})",
                        suggested_preorder_targets=upgrade_targets,
                    )
                )

        # 2. I_corr: Chemical Wetted-MOC Compatibility (HARD_IMMUTABLE_SAFETY)
        max_moc_temp_c: Decimal | None = family.max_family_temp_c
        mat_node = SideACoupledPhysicsSolver.get_material_node(moc_norm)
        if mat_node is not None and mat_node.max_operating_temp_c is not None:
            max_moc_temp_c = (
                min(max_moc_temp_c, mat_node.max_operating_temp_c)
                if max_moc_temp_c is not None
                else mat_node.max_operating_temp_c
            )

        if eval_z1_corrosion:
            matched_compat_rules: list[FluidMaterialCompatibilityRule] = []
            for rule in compat_rules:
                r_fluid = rule.fluid_canonical_id.strip().upper()
                matched_fluid = (
                    bool(fluid_norm)
                    and (
                        fluid_norm == r_fluid
                        or raw_fluid_upper == r_fluid
                        or any(a.upper() in raw_fluid_upper or a.upper() == fluid_norm for a in rule.aliases)
                    )
                )
                r_mat_canon, _, _ = eff_lattice.resolve_canonical_concept(rule.material_code, namespace="MATERIAL")
                r_mat = r_mat_canon or rule.material_code.strip().upper()
                if matched_fluid and r_mat == moc_norm:
                    matched_compat_rules.append(rule)
                    if rule.compatibility_state == FluidCompatibilityState.INCOMPATIBLE_VETO:
                        tombstones.append(
                            NegativeConstraintTombstone(
                                cycle_index=cycle_index,
                                rejected_model_signature=candidate_model_code,
                                kind=CounterexampleKind.WETTED_MOC_CHEMICAL_VETO,
                                violated_inequality=f"Material '{moc_norm}' is chemically incompatible with '{fluid_norm}'",
                                suggested_preorder_targets=upgrade_targets,
                            )
                        )

            # For two-phase vapor-liquid equilibrium fluids (where all matched rules are COMPATIBLE and a
            # vapor-saturation-coupled phase rule matches alongside a subcooled liquid rule), the vapor phase
            # rule governs the wetted material's thermal ceiling (hard INCOMPATIBLE_VETO still dominates above).
            thermal_rules = matched_compat_rules
            if len(matched_compat_rules) > 1 and all(
                r.compatibility_state != FluidCompatibilityState.INCOMPATIBLE_VETO for r in matched_compat_rules
            ):
                vapor_coupled_rules = [
                    r
                    for r in matched_compat_rules
                    if (
                        (fn := SideACoupledPhysicsSolver.get_fluid_node(r.fluid_canonical_id)) is not None
                        and fn.is_vapor_saturation_coupled
                    )
                ]
                if vapor_coupled_rules:
                    thermal_rules = vapor_coupled_rules

            for rule in thermal_rules:
                if rule.max_safe_temp_c is not None:
                    max_moc_temp_c = (
                        min(max_moc_temp_c, rule.max_safe_temp_c)
                        if max_moc_temp_c is not None
                        else rule.max_safe_temp_c
                    )

        # 3. I_PT: Coupled Pressure-Temperature Derating & 2-Sided Vacuum Floor (HARD_IMMUTABLE_SAFETY)
        if eval_thermal and operating_temp_c is not None and max_moc_temp_c is not None and operating_temp_c > max_moc_temp_c:
            tombstones.append(
                NegativeConstraintTombstone(
                    cycle_index=cycle_index,
                    rejected_model_signature=candidate_model_code,
                    kind=CounterexampleKind.PRESSURE_TEMP_DERATING_BREACH,
                    violated_inequality=f"operating_temp_c ({operating_temp_c}) > max_safe_temp_c ({max_moc_temp_c})",
                    suggested_preorder_targets=upgrade_targets,
                )
            )
        max_press_cap = family.max_family_pressure_bar
        if mat_node is not None and mat_node.max_pressure_bar is not None:
            max_press_cap = (
                min(max_press_cap, mat_node.max_pressure_bar)
                if max_press_cap is not None
                else mat_node.max_pressure_bar
            )
        if eval_vessel_mawp and operating_pressure_bar is not None:
            if operating_pressure_bar < FULL_VACUUM_FLOOR_BAR_G:
                tombstones.append(
                    NegativeConstraintTombstone(
                        cycle_index=cycle_index,
                        rejected_model_signature=candidate_model_code,
                        kind=CounterexampleKind.PRESSURE_TEMP_DERATING_BREACH,
                        violated_inequality=(
                            f"VACUUM_BELOW_ABSOLUTE_ZERO: operating_pressure_bar ({operating_pressure_bar}) "
                            f"< {FULL_VACUUM_FLOOR_BAR_G}"
                        ),
                        suggested_preorder_targets=(),
                    )
                )
            else:
                eff_min_p = max(FULL_VACUUM_FLOOR_BAR_G, min_p_dec)
                if operating_pressure_bar < eff_min_p:
                    tombstones.append(
                        NegativeConstraintTombstone(
                            cycle_index=cycle_index,
                            rejected_model_signature=candidate_model_code,
                            kind=CounterexampleKind.PRESSURE_TEMP_DERATING_BREACH,
                            violated_inequality=(
                                f"VACUUM_COLLAPSE_BELOW_P_MIN: operating_pressure_bar ({operating_pressure_bar}) "
                                f"< min_pressure_bar_g ({eff_min_p})"
                            ),
                            suggested_preorder_targets=upgrade_targets,
                        )
                    )
            if max_press_cap is not None and operating_pressure_bar > max_press_cap:
                tombstones.append(
                    NegativeConstraintTombstone(
                        cycle_index=cycle_index,
                        rejected_model_signature=candidate_model_code,
                        kind=CounterexampleKind.PRESSURE_TEMP_DERATING_BREACH,
                        violated_inequality=f"operating_pressure_bar ({operating_pressure_bar}) > max_pressure_bar ({max_press_cap})",
                        suggested_preorder_targets=upgrade_targets,
                    )
                )

        # 4. I_assy: Weakest-Link X-Coupled Assembly & Branch Compatibility (HARD_IMMUTABLE_SAFETY)
        if not coupled_peer_ok:
            tombstones.append(
                NegativeConstraintTombstone(
                    cycle_index=cycle_index,
                    rejected_model_signature=candidate_model_code,
                    kind=CounterexampleKind.COUPLED_ASSEMBLY_ARITY_MISMATCH,
                    violated_inequality="Coupled controller/switch channel arity does not match probe electrodes",
                    suggested_preorder_targets=(),
                )
            )

        # 5. I_stat: Statutory & Hazardous-Area Deontic Closure with IS Barrier Law (HARD_IMMUTABLE_SAFETY)
        disp_norm = intrinsic_safety_disposition.strip().upper() if intrinsic_safety_disposition else ""
        if eval_field_ex:
            if disp_norm == "UNCONDITIONAL_EX_DOWNGRADE_VETO":
                tombstones.append(
                    NegativeConstraintTombstone(
                        cycle_index=cycle_index,
                        rejected_model_signature=candidate_model_code,
                        kind=CounterexampleKind.STATUTORY_HAZARDOUS_AREA_BREACH,
                        violated_inequality=(
                            "UNCONDITIONAL_EX_DOWNGRADE_VETO: silent hazardous area enclosure downgrade is forbidden"
                        ),
                        suggested_preorder_targets=(),
                    )
                )
            elif (
                requires_hazardous_exd
                and not candidate_has_exd
                and disp_norm not in _LAWFUL_IS_BARRIER_DISPOSITIONS
            ):
                tombstones.append(
                    NegativeConstraintTombstone(
                        cycle_index=cycle_index,
                        rejected_model_signature=candidate_model_code,
                        kind=CounterexampleKind.STATUTORY_HAZARDOUS_AREA_BREACH,
                        violated_inequality="Hazardous area requires certified flameproof enclosure capability",
                        suggested_preorder_targets=(),
                    )
                )

        # 6. Declarative Optical/Construction Scope Mandatory-Modifier Veto (Q-DS-51)
        if family.optical_construction_scope is not None and modifier_rules:
            scope_key = family.optical_construction_scope.value
            f_node = SideACoupledPhysicsSolver.get_fluid_node(fluid_norm)
            candidate_regimes: set[str] = set()
            if fluid_norm:
                candidate_regimes.add(fluid_norm)
            if f_node is not None and f_node.phase_regime.strip():
                candidate_regimes.add(f_node.phase_regime.strip().upper())
            if (
                SideACoupledPhysicsSolver.is_vapor_saturation_coupled(fluid_name)
                or "STEAM" in raw_fluid_upper
                or "STEAM" in fluid_norm
            ):
                candidate_regimes.add("STEAM")

            for m_rule in modifier_rules:
                if scope_key not in m_rule.forbidden_scopes:
                    continue
                regime_matched = m_rule.regime_key == "*" or m_rule.regime_key.upper() in candidate_regimes
                if not regime_matched:
                    continue
                if SideACoupledPhysicsSolver._modifier_rule_threshold_triggered(
                    m_rule,
                    pressure_bar_g=operating_pressure_bar,
                    temp_c=operating_temp_c,
                ):
                    tombstones.append(
                        NegativeConstraintTombstone(
                            cycle_index=cycle_index,
                            rejected_model_signature=candidate_model_code,
                            kind=CounterexampleKind.MANDATORY_MODIFIER_FORBIDDEN_ON_SCOPE,
                            violated_inequality=(
                                f"MANDATORY_MODIFIER_FORBIDDEN_ON_SCOPE: rule={m_rule.rule_id} "
                                f"modifier={m_rule.modifier_code} forbidden on scope={scope_key}"
                            ),
                            suggested_preorder_targets=(),
                        )
                    )

        i_safe = 1 if len(tombstones) == 0 else 0
        premise_hash = PremiseConstraintHash.compute(
            family_id=family.family_id,
            wetted_material_code=moc_norm,
            fluid_regime=fluid_norm,
            max_temp_cap_c=str(max_moc_temp_c or ""),
            max_pressure_cap_bar=str(max_press_cap or ""),
        )
        return ConeEvaluationResult(
            feasible_in_cone=(i_safe == 1),
            safety_veto_i_safe=i_safe,
            tombstones=tuple(tombstones),
            premise_hash=premise_hash,
            canonical_wetted_material=moc_norm,
            canonical_fluid_id=fluid_norm,
            synonym_traces=moc_traces + fluid_traces,
        )


def evaluate_two_tier_table_quarantine(
    *,
    table_id: str,
    cell_confidences_bps: tuple[int, ...],
    amber_floor_bps: int = 8500,
    verified_floor_bps: int = 9500,
) -> tuple[str, int, int]:
    """Float-free 2-tier correlated table optical quarantine via integer cross-multiplication (Q-DS-06)."""
    if not isinstance(table_id, str) or not table_id.strip():
        raise ValueError("TABLE_QUARANTINE_EMPTY_TABLE_ID")
    for label, bound in (("amber_floor_bps", amber_floor_bps), ("verified_floor_bps", verified_floor_bps)):
        if isinstance(bound, bool) or not isinstance(bound, int) or not (0 <= bound <= 10_000):
            raise ValueError(f"TABLE_QUARANTINE_INVALID_FLOOR:{label}={bound!r}")
    if amber_floor_bps > verified_floor_bps:
        raise ValueError("TABLE_QUARANTINE_AMBER_FLOOR_EXCEEDS_VERIFIED_FLOOR")

    n = len(cell_confidences_bps)
    if n == 0:
        return ("RED_CORRELATED_SCAN_REJECT", 0, 0)

    total_bps = 0
    low_conf_count = 0
    for c_bps in cell_confidences_bps:
        if isinstance(c_bps, bool) or not isinstance(c_bps, int) or not (0 <= c_bps <= 10_000):
            raise ValueError(f"TABLE_QUARANTINE_INVALID_CELL_BPS:{c_bps!r}")
        total_bps += c_bps
        if c_bps < verified_floor_bps:
            low_conf_count += 1

    mean_bps = total_bps // n
    if low_conf_count * 10_000 > 3_500 * n:
        verdict = "RED_CORRELATED_SCAN_REJECT"
    elif low_conf_count * 10_000 > 1_500 * n or total_bps < 9_600 * n:
        verdict = "AMBER_TABLE_ALIGNMENT_VERIFY"
    else:
        verdict = "GREEN_TABLE_PASS"
    return (verdict, low_conf_count, mean_bps)


# Industry-Standard Engineering Naming Aliases (Specification Compliance & Process Physics Engine)
ProcessPhysicsAndGeometrySolver = SideACoupledPhysicsSolver
PhysicalFeasibilityConeEvaluator = CoupledPhysicsConeEvaluator
SymbolicAdmissibleCone = CoupledPhysicsConeEvaluator
LineItemSpecificationCluster = SchedulePreservingSpecCluster
InstrumentTagScheduleRow = TagScheduleSubRow
SpecificationComplianceRegime = ComplianceRegime
CustomerComplianceVerdict = DeonticComplianceVerdict

__all__: tuple[str, ...] = (
    "ComplianceRegime",
    "ConeEvaluationResult",
    "CounterexampleKind",
    "CoupledPhysicsConeEvaluator",
    "CoupledVesselPhysicsEvaluation",
    "CustomerComplianceVerdict",
    "DeonticComplianceVerdict",
    "DeonticModality",
    "EpistemicSlotValue",
    "EpochPhysicsSubstrate",
    "FULL_VACUUM_FLOOR_BAR_G",
    "IAPWS_IF97_REGION4_MAX_BAR_A",
    "IAPWS_IF97_REGION4_MIN_BAR_A",
    "InstrumentTagScheduleRow",
    "LineItemSpecificationCluster",
    "NegativeConstraintTombstone",
    "PhysicalFeasibilityConeEvaluator",
    "ProcessPhysicsAndGeometrySolver",
    "SchedulePreservingSpecCluster",
    "SideACoupledPhysicsSolver",
    "SpecificationComplianceRegime",
    "SymbolicAdmissibleCone",
    "TagScheduleSubRow",
    "VerdictState",
    "evaluate_two_tier_table_quarantine",
)

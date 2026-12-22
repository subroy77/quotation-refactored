"""Pure Core Statutory Hypergraph, `Ex/IBR` Poset, `60/30/0`-Day Expiry & `DT-05` Evaluator (`Q-SS-09` / `CA-10.2` / `C7`).

Coordinates (`RULE-03`):
- [Row 2: System of Intelligence + Row 5: System of Compliance x Col 1: Pure Symbolic & Decimal Kernel]
- Is It a Sidecar?: NO (`0` SDKs, `0` floats, `0` `datetime.now()`, `0` hardcoded gas/country/tenant strings;
  receives `StatutoryPosetRuleset` from `Stratum-beta`, verifies `16/16` `DT-05` states, enforces
  `T-Class` neck auto-ignition & `N`-ary tuple grants, and promotes `IBR` boiler cousins).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from enum import StrEnum
import hashlib
import json
from typing import Mapping, Sequence

from src.core.systems.decision_table_engine import (
    DecisionHitPolicy,
    DeclarativeDecisionRule,
    DeclarativeDecisionTableAST,
    evaluate_decision_table,
    verify_decision_table_completeness_and_safety,
)
from src.core.shared_kernel.primitives import (
    JsonValue,
    SlotEpistemicModality,
    TrafficLightAttention,
    is_binary_float_value,
)


class AtmosphereMediumKind(StrEnum):
    """Non-crossover hazardous medium (`GAS_VAPOUR_G != COMBUSTIBLE_DUST_D`)."""

    GAS_VAPOUR_G = "GAS_VAPOUR_G"
    COMBUSTIBLE_DUST_D = "COMBUSTIBLE_DUST_D"
    STEAM_PRESSURE_VESSEL = "STEAM_PRESSURE_VESSEL"


class EquipmentIgnitionClass(StrEnum):
    """Distinguishes active electrical instruments from passive non-electrical / simple thermowells."""

    ELECTRICAL_ACTIVE = "ELECTRICAL_ACTIVE"
    NON_ELECTRICAL_MECHANICAL_PASSIVE = "NON_ELECTRICAL_MECHANICAL_PASSIVE"
    SIMPLE_PASSIVE_THERMOWELL_ACCESSORY = "SIMPLE_PASSIVE_THERMOWELL_ACCESSORY"


class CertEvidenceState(StrEnum):
    """4-State certificate evidence & lifecycle status (`Q-SS-09 § 2.4`)."""

    T1_ACTIVE_CLEAR = "T1_ACTIVE_CLEAR"
    T1_EXPIRING_WITHIN_60D = "T1_EXPIRING_WITHIN_60D"
    T2_BROCHURE_CLAIM_UNUPLOADED_CERT = "T2_BROCHURE_CLAIM_UNUPLOADED_CERT"
    EXPIRED_REVOKED_OR_MISSING = "EXPIRED_REVOKED_OR_MISSING"


def _dec_temp(val: Decimal | int | str, field_name: str) -> Decimal:
    if is_binary_float_value(val) or isinstance(val, bool):
        raise TypeError(f"Exact Decimal required for '{field_name}', got {type(val).__name__}.")
    return val if isinstance(val, Decimal) else Decimal(str(val))


@dataclass(frozen=True, slots=True)
class StatutoryPosetRuleset:
    """`Stratum-beta` statutory poset & gas lexicon (`C7` — `0` gas-specific booleans or country enums in Core!)."""

    epl_dominance_rank: Mapping[str, int]
    group_subsumption_closure: Mapping[str, frozenset[str]]
    temp_class_ceilings_c: Mapping[str, Decimal]
    gas_to_group_lexicon: Mapping[str, str] = field(default_factory=dict)
    steam_statutory_jurisdictions: frozenset[str] = frozenset()
    expiry_warning_window_days: int = 60
    expiry_urgent_window_days: int = 30

    def group_dominates(self, granted_group: str | None, required_group: str | None) -> bool:
        if not required_group:
            return True
        if not granted_group:
            return False
        g_up = granted_group.upper()
        r_up = required_group.upper()
        if g_up == r_up:
            return True
        covered = self.group_subsumption_closure.get(g_up, frozenset())
        return r_up in covered

    def epl_dominates(self, granted_epl: str | None, required_epl: str | None) -> bool:
        if not required_epl:
            return True
        if not granted_epl:
            return False
        g_rank = self.epl_dominance_rank.get(granted_epl.upper())
        r_rank = self.epl_dominance_rank.get(required_epl.upper())
        if g_rank is None or r_rank is None:
            return granted_epl.upper() == required_epl.upper()
        return g_rank >= r_rank

    def resolve_required_group(self, explicit_group: str | None, named_gas_code: str | None) -> str | None:
        gas_group = self.gas_to_group_lexicon.get(named_gas_code.strip().upper()) if named_gas_code else None
        if explicit_group and gas_group:
            if self.group_dominates(explicit_group, gas_group):
                return explicit_group.upper()
            return gas_group
        return gas_group or (explicit_group.upper() if explicit_group else None)

    def to_dict(self) -> dict[str, JsonValue]:
        return {
            "epl_dominance_rank": dict(sorted(self.epl_dominance_rank.items())),
            "group_subsumption_closure": {
                k: sorted(v) for k, v in sorted(self.group_subsumption_closure.items())
            },
            "temp_class_ceilings_c": {
                k: str(v) for k, v in sorted(self.temp_class_ceilings_c.items())
            },
            "gas_to_group_lexicon": dict(sorted(self.gas_to_group_lexicon.items())),
            "steam_statutory_jurisdictions": sorted(self.steam_statutory_jurisdictions),
            "expiry_warning_window_days": self.expiry_warning_window_days,
            "expiry_urgent_window_days": self.expiry_urgent_window_days,
        }


@dataclass(frozen=True, slots=True)
class StatutoryCertificateRecord:
    """`Tier T1` uploaded statutory certificate artifact (`valid_until_date` evaluated purely vs `evaluation_date_utc`)."""

    cert_id: str
    cert_number: str
    jurisdiction_code: str
    issuing_notified_body: str
    valid_from_date: date
    valid_until_date: date | None
    lifecycle_status: str = "ACTIVE"
    covered_families: tuple[str, ...] = ()

    def days_remaining(self, evaluation_date_utc: date) -> int | None:
        if self.valid_until_date is None:
            return None
        return (self.valid_until_date - evaluation_date_utc).days

    def to_dict(self) -> dict[str, JsonValue]:
        return {
            "cert_id": self.cert_id,
            "cert_number": self.cert_number,
            "jurisdiction_code": self.jurisdiction_code,
            "issuing_notified_body": self.issuing_notified_body,
            "valid_from_date": self.valid_from_date.isoformat(),
            "valid_until_date": self.valid_until_date.isoformat() if self.valid_until_date is not None else None,
            "lifecycle_status": self.lifecycle_status,
            "covered_families": list(self.covered_families),
        }


@dataclass(frozen=True, slots=True)
class StatutoryGrantHyperedgeAST:
    """N-ary `(Family x Series x Enclosure x Wetted Material -> Legal Statutory Grant)` hyperedge."""

    grant_id: str
    evidence_tier: str
    family_code: str
    jurisdiction_code: str
    atmosphere_medium: AtmosphereMediumKind
    protection_concept: str
    equipment_ignition_class: EquipmentIgnitionClass = EquipmentIgnitionClass.ELECTRICAL_ACTIVE
    cert_id: str | None = None
    allowed_series_tokens: tuple[str, ...] = ("*",)
    allowed_enclosure_tokens: tuple[str, ...] = ("*",)
    allowed_wetted_materials: tuple[str, ...] = ("*",)
    required_gland_tokens: tuple[str, ...] = ()
    requires_safe_area_is_barrier: bool = False
    granted_epl_zone: str | None = None
    granted_ignition_group: str | None = None
    granted_temp_class: str | None = None
    cert_amb_min_c: Decimal = Decimal("-20.00")
    cert_amb_max_c: Decimal = Decimal("60.00")
    cert_process_neck_max_c: Decimal = Decimal("80.00")
    self_heating_rise_k: Decimal = Decimal("5.00")
    anchor_id: str | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "cert_amb_min_c", _dec_temp(self.cert_amb_min_c, "cert_amb_min_c"))
        object.__setattr__(self, "cert_amb_max_c", _dec_temp(self.cert_amb_max_c, "cert_amb_max_c"))
        object.__setattr__(self, "cert_process_neck_max_c", _dec_temp(self.cert_process_neck_max_c, "cert_process_neck_max_c"))
        object.__setattr__(self, "self_heating_rise_k", _dec_temp(self.self_heating_rise_k, "self_heating_rise_k"))

    def matches_configuration_tuple(
        self,
        *,
        series_token: str,
        enclosure_token: str,
        wetted_material_code: str,
    ) -> bool:
        s_ok = "*" in self.allowed_series_tokens or series_token.upper() in {t.upper() for t in self.allowed_series_tokens}
        e_ok = "*" in self.allowed_enclosure_tokens or enclosure_token.upper() in {t.upper() for t in self.allowed_enclosure_tokens}
        m_ok = "*" in self.allowed_wetted_materials or wetted_material_code.upper() in {t.upper() for t in self.allowed_wetted_materials}
        return s_ok and e_ok and m_ok

    def to_dict(self) -> dict[str, JsonValue]:
        return {
            "grant_id": self.grant_id,
            "evidence_tier": self.evidence_tier,
            "family_code": self.family_code,
            "jurisdiction_code": self.jurisdiction_code,
            "atmosphere_medium": self.atmosphere_medium.value,
            "protection_concept": self.protection_concept,
            "equipment_ignition_class": self.equipment_ignition_class.value,
            "cert_id": self.cert_id,
            "allowed_series_tokens": list(self.allowed_series_tokens),
            "allowed_enclosure_tokens": list(self.allowed_enclosure_tokens),
            "allowed_wetted_materials": list(self.allowed_wetted_materials),
            "required_gland_tokens": list(self.required_gland_tokens),
            "requires_safe_area_is_barrier": self.requires_safe_area_is_barrier,
            "granted_epl_zone": self.granted_epl_zone,
            "granted_ignition_group": self.granted_ignition_group,
            "granted_temp_class": self.granted_temp_class,
            "cert_amb_min_c": str(self.cert_amb_min_c),
            "cert_amb_max_c": str(self.cert_amb_max_c),
            "cert_process_neck_max_c": str(self.cert_process_neck_max_c),
            "self_heating_rise_k": str(self.self_heating_rise_k),
            "anchor_id": self.anchor_id,
        }


@dataclass(frozen=True, slots=True)
class BuyerStatutoryDemand:
    """Buyer hazardous-area or pressure-vessel statutory compliance demand."""

    requires_statutory_approval: bool
    jurisdiction_code: str | None = None
    atmosphere_medium: AtmosphereMediumKind = AtmosphereMediumKind.GAS_VAPOUR_G
    required_epl_zone: str | None = None
    required_ignition_group: str | None = None
    named_gas_code: str | None = None
    required_temp_class: str | None = None
    series_token: str = "*"
    enclosure_token: str = "*"
    wetted_material_code: str = "*"
    ambient_temp_c: Decimal = Decimal("40.00")
    process_neck_temp_c: Decimal = Decimal("40.00")
    evaluation_date_utc: date = date(2026, 11, 24)


@dataclass(frozen=True, slots=True)
class StatutoryEvaluationVerdict:
    """Outcome of `evaluate_statutory_compliance_and_ibr_cousin`."""

    admissible: bool
    modality: SlotEpistemicModality
    attention: TrafficLightAttention
    evidence_state: CertEvidenceState
    matched_grant_id: str | None
    matched_cert_number: str | None
    days_until_expiry: int | None
    mandatory_gland_tokens: tuple[str, ...]
    requires_safe_area_is_barrier: bool
    promoted_ibr_cousin_families: tuple[str, ...]
    witness_notes: tuple[str, ...]
    blame_codes: tuple[str, ...]
    detail: str

    def to_dict(self) -> dict[str, JsonValue]:
        return {
            "admissible": self.admissible,
            "modality": self.modality.value,
            "attention": self.attention.value,
            "evidence_state": self.evidence_state.value,
            "matched_grant_id": self.matched_grant_id,
            "matched_cert_number": self.matched_cert_number,
            "days_until_expiry": self.days_until_expiry,
            "mandatory_gland_tokens": list(self.mandatory_gland_tokens),
            "requires_safe_area_is_barrier": self.requires_safe_area_is_barrier,
            "promoted_ibr_cousin_families": list(self.promoted_ibr_cousin_families),
            "witness_notes": list(self.witness_notes),
            "blame_codes": list(self.blame_codes),
            "detail": self.detail,
        }


def build_canonical_dt05_statutory_modality_table() -> DeclarativeDecisionTableAST:
    """Constructs & compile-time verifies `DT-05` (`2 x 4 x 2 = 16` Cartesian states)."""
    req_states = ("SAFE_AREA_NO_STATUTORY", "STATUTORY_REQUIRED")
    ev_states = tuple(s.value for s in CertEvidenceState)
    poset_states = ("POSET_AND_THERMAL_OK", "POSET_OR_THERMAL_FAILED")

    rules = (
        DeclarativeDecisionRule(
            rule_id="DT05_R01_SAFE_AREA",
            condition_vector=("SAFE_AREA_NO_STATUTORY", "*", "*"),
            output_modality=SlotEpistemicModality.CATALOG_ENGINEERING_DEFAULT,
            output_attention=TrafficLightAttention.GREEN,
            action_code="SAFE_AREA_WEATHERPROOF_CLEAR",
            rationale="Buyer tag requires no hazardous-area or boiler statutory certification.",
        ),
        DeclarativeDecisionRule(
            rule_id="DT05_R02_POSET_OR_THERMAL_VETO",
            condition_vector=("STATUTORY_REQUIRED", "*", "POSET_OR_THERMAL_FAILED"),
            output_modality=SlotEpistemicModality.DETERMINISTIC_PHYSICS_DERIVED,
            output_attention=TrafficLightAttention.RED,
            action_code="VETO_STATUTORY_POSET_OR_THERMAL_IGNITION",
            rationale="Jurisdiction mismatch, medium mismatch, group/EPL insufficiency, or T-Class neck auto-ignition.",
        ),
        DeclarativeDecisionRule(
            rule_id="DT05_R03_EXPIRED_OR_REVOKED_VETO",
            condition_vector=(
                "STATUTORY_REQUIRED",
                CertEvidenceState.EXPIRED_REVOKED_OR_MISSING.value,
                "POSET_AND_THERMAL_OK",
            ),
            output_modality=SlotEpistemicModality.DETERMINISTIC_PHYSICS_DERIVED,
            output_attention=TrafficLightAttention.RED,
            action_code="VETO_EXPIRED_OR_REVOKED_STATUTORY_CERT",
            rationale="Certificate is expired (`valid_until_date < evaluation_date_utc`), suspended, or emergency-revoked.",
        ),
        DeclarativeDecisionRule(
            rule_id="DT05_R04_T1_ACTIVE_CLEAR",
            condition_vector=(
                "STATUTORY_REQUIRED",
                CertEvidenceState.T1_ACTIVE_CLEAR.value,
                "POSET_AND_THERMAL_OK",
            ),
            output_modality=SlotEpistemicModality.DETERMINISTIC_PHYSICS_DERIVED,
            output_attention=TrafficLightAttention.GREEN,
            action_code="CERTIFIED_T1_STATUTORY_GRANT",
            rationale="Verified T1 certificate PDF active with > 60 days validity and full poset/thermal margin.",
        ),
        DeclarativeDecisionRule(
            rule_id="DT05_R05_T1_EXPIRING_SOON_AMBER",
            condition_vector=(
                "STATUTORY_REQUIRED",
                CertEvidenceState.T1_EXPIRING_WITHIN_60D.value,
                "POSET_AND_THERMAL_OK",
            ),
            output_modality=SlotEpistemicModality.DETERMINISTIC_PHYSICS_DERIVED,
            output_attention=TrafficLightAttention.AMBER,
            action_code="WARN_CERT_EXPIRING_WITHIN_60_DAYS",
            rationale="T1 certificate is currently valid at quote date but expires within 60 days; warn before shipment.",
        ),
        DeclarativeDecisionRule(
            rule_id="DT05_R06_T2_BROCHURE_CLAIM_HOLD",
            condition_vector=(
                "STATUTORY_REQUIRED",
                CertEvidenceState.T2_BROCHURE_CLAIM_UNUPLOADED_CERT.value,
                "POSET_AND_THERMAL_OK",
            ),
            output_modality=SlotEpistemicModality.CONDITIONAL_BUYER_SPECIFY_HOLD,
            output_attention=TrafficLightAttention.AMBER_RATIFIED_HOLD,
            action_code="HOLD_ATTACH_T1_CERT_BEFORE_STAGE_S8",
            rationale="Brochure text claims approval (`Tier T2`), but signed `Tier T1` certificate PDF is not yet linked.",
        ),
    )

    table = DeclarativeDecisionTableAST(
        table_id="DT05_STATUTORY_CERT_MODALITY",
        hit_policy=DecisionHitPolicy.FIRST,
        input_axes=(
            ("statutory_requirement", req_states),
            ("cert_evidence_state", ev_states),
            ("poset_and_thermal_state", poset_states),
        ),
        rules=rules,
    )
    verified = verify_decision_table_completeness_and_safety(table)
    if verified != 16:
        raise AssertionError(f"Expected 16 verified states in DT-05, got {verified}.")
    return table


DT05_STATUTORY_MODALITY_TABLE: DeclarativeDecisionTableAST = build_canonical_dt05_statutory_modality_table()


def classify_cert_evidence_state(
    grant: StatutoryGrantHyperedgeAST,
    certs_by_id: Mapping[str, StatutoryCertificateRecord],
    *,
    evaluation_date_utc: date,
    warning_window_days: int = 60,
) -> tuple[CertEvidenceState, StatutoryCertificateRecord | None, int | None]:
    """Classifies `T1_ACTIVE_CLEAR`, `T1_EXPIRING_WITHIN_60D`, `T2_BROCHURE_CLAIM`, or `EXPIRED_REVOKED`."""
    if grant.evidence_tier == "T2_BROCHURE_TEXT_CLAIM" and grant.cert_id is None:
        return CertEvidenceState.T2_BROCHURE_CLAIM_UNUPLOADED_CERT, None, None

    if grant.cert_id is None:
        return CertEvidenceState.EXPIRED_REVOKED_OR_MISSING, None, None
    cert = certs_by_id.get(grant.cert_id)
    if cert is None or cert.lifecycle_status != "ACTIVE":
        return CertEvidenceState.EXPIRED_REVOKED_OR_MISSING, cert, None

    if evaluation_date_utc < cert.valid_from_date:
        return CertEvidenceState.EXPIRED_REVOKED_OR_MISSING, cert, None

    rem = cert.days_remaining(evaluation_date_utc)
    if rem is not None and rem < 0:
        return CertEvidenceState.EXPIRED_REVOKED_OR_MISSING, cert, rem
    if rem is not None and rem <= warning_window_days:
        return CertEvidenceState.T1_EXPIRING_WITHIN_60D, cert, rem
    return CertEvidenceState.T1_ACTIVE_CLEAR, cert, rem


def grant_satisfies_hazardous_demand(
    grant: StatutoryGrantHyperedgeAST,
    demand: BuyerStatutoryDemand,
    ruleset: StatutoryPosetRuleset,
) -> tuple[bool, tuple[str, ...]]:
    """Verifies jurisdiction, medium, N-ary tuple, EPL, gas/dust group, and `T-Class` neck auto-ignition."""
    blames: list[str] = []

    if demand.jurisdiction_code and grant.jurisdiction_code.upper() != demand.jurisdiction_code.upper():
        blames.append("STATUTORY_JURISDICTION_NON_EQUIVALENT")

    if grant.atmosphere_medium is not demand.atmosphere_medium:
        blames.append("ATMOSPHERE_MEDIUM_MISMATCH_GAS_VS_DUST")

    if not grant.matches_configuration_tuple(
        series_token=demand.series_token,
        enclosure_token=demand.enclosure_token,
        wetted_material_code=demand.wetted_material_code,
    ):
        blames.append("DISJOINT_TUPLE_CHIMERA_FORBIDDEN_ON_GRANT")

    if not ruleset.epl_dominates(grant.granted_epl_zone, demand.required_epl_zone):
        blames.append("EPL_ZONE_PROTECTION_INSUFFICIENT")

    eff_req_group = ruleset.resolve_required_group(demand.required_ignition_group, demand.named_gas_code)
    if not ruleset.group_dominates(grant.granted_ignition_group, eff_req_group):
        blames.append("IGNITION_GROUP_SUBSUMPTION_FAILED")

    t_amb = _dec_temp(demand.ambient_temp_c, "ambient_temp_c")
    t_neck = _dec_temp(demand.process_neck_temp_c, "process_neck_temp_c")
    if t_amb < grant.cert_amb_min_c or t_amb > grant.cert_amb_max_c:
        blames.append("CERT_AMBIENT_TEMP_OUTSIDE_TA_RANGE")
    if t_neck > grant.cert_process_neck_max_c:
        blames.append("PROCESS_NECK_EXCEEDS_CERT_THERMAL_LIMIT")

    # Surface auto-ignition ceiling check (`max(T_amb, T_neck) + self_heating_rise_k <= T_ceiling`)
    effective_t_class = demand.required_temp_class or grant.granted_temp_class
    if effective_t_class:
        req_ceiling = ruleset.temp_class_ceilings_c.get(effective_t_class.upper())
        grant_ceiling = (
            ruleset.temp_class_ceilings_c.get(grant.granted_temp_class.upper())
            if grant.granted_temp_class
            else None
        )
        if req_ceiling is not None and grant_ceiling is not None and grant_ceiling > req_ceiling:
            blames.append("GRANTED_TEMP_CLASS_HOTTER_THAN_REQUIRED")
        active_ceiling = min(c for c in (req_ceiling, grant_ceiling) if c is not None) if (req_ceiling is not None or grant_ceiling is not None) else None
        if active_ceiling is not None:
            surface_temp = max(t_amb, t_neck) + grant.self_heating_rise_k
            if surface_temp > active_ceiling:
                blames.append("SURFACE_TEMP_AUTO_IGNITION_VETO")

    return (len(blames) == 0), tuple(blames)


@dataclass(frozen=True, slots=True)
class CompiledStatutoryHypergraphAST:
    """Lowered `Leaf C2` Statutory Hypergraph & `IBR` Cousin Promotion AST (`DT-05` `16/16` verified)."""

    family_code: str
    variant_partition_key: str
    grants: tuple[StatutoryGrantHyperedgeAST, ...]
    certificates: Mapping[str, StatutoryCertificateRecord]
    ruleset: StatutoryPosetRuleset
    ibr_cousin_candidates: tuple[str, ...] = ()
    dt05_verified_states: int = 16

    @property
    def ast_sha256(self) -> str:
        raw = json.dumps(self.to_dict(), sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(raw).hexdigest()

    def to_dict(self) -> dict[str, JsonValue]:
        return {
            "family_code": self.family_code,
            "variant_partition_key": self.variant_partition_key,
            "grants": [g.to_dict() for g in self.grants],
            "certificates": {k: v.to_dict() for k, v in sorted(self.certificates.items())},
            "ruleset": self.ruleset.to_dict(),
            "ibr_cousin_candidates": list(self.ibr_cousin_candidates),
            "dt05_verified_states": self.dt05_verified_states,
        }


def evaluate_statutory_compliance_and_ibr_cousin(
    ast: CompiledStatutoryHypergraphAST,
    demand: BuyerStatutoryDemand,
) -> StatutoryEvaluationVerdict:
    """Evaluates statutory poset, `60/30/0`-day cert lifecycle, gland/barrier locks & `IBR` cousin promotion."""
    if not demand.requires_statutory_approval:
        dt_rule = evaluate_decision_table(
            DT05_STATUTORY_MODALITY_TABLE,
            {
                "statutory_requirement": "SAFE_AREA_NO_STATUTORY",
                "cert_evidence_state": CertEvidenceState.T1_ACTIVE_CLEAR.value,
                "poset_and_thermal_state": "POSET_AND_THERMAL_OK",
            },
        )
        return StatutoryEvaluationVerdict(
            admissible=True,
            modality=dt_rule.output_modality,
            attention=dt_rule.output_attention,
            evidence_state=CertEvidenceState.T1_ACTIVE_CLEAR,
            matched_grant_id=None,
            matched_cert_number=None,
            days_until_expiry=None,
            mandatory_gland_tokens=(),
            requires_safe_area_is_barrier=False,
            promoted_ibr_cousin_families=(),
            witness_notes=(),
            blame_codes=(),
            detail=dt_rule.rationale,
        )

    best_failed_blames: tuple[str, ...] = ("NO_STATUTORY_GRANT_FOR_FAMILY",)
    candidates_ok: list[
        tuple[int, StatutoryGrantHyperedgeAST, CertEvidenceState, StatutoryCertificateRecord | None, int | None]
    ] = []

    ev_priority = {
        CertEvidenceState.T1_ACTIVE_CLEAR: 3,
        CertEvidenceState.T1_EXPIRING_WITHIN_60D: 2,
        CertEvidenceState.T2_BROCHURE_CLAIM_UNUPLOADED_CERT: 1,
        CertEvidenceState.EXPIRED_REVOKED_OR_MISSING: 0,
    }

    for grant in ast.grants:
        poset_ok, blames = grant_satisfies_hazardous_demand(grant, demand, ast.ruleset)
        if not poset_ok:
            best_failed_blames = blames
            continue
        ev_state, cert_rec, rem_days = classify_cert_evidence_state(
            grant,
            ast.certificates,
            evaluation_date_utc=demand.evaluation_date_utc,
            warning_window_days=ast.ruleset.expiry_warning_window_days,
        )
        candidates_ok.append((ev_priority[ev_state], grant, ev_state, cert_rec, rem_days))

    if candidates_ok:
        candidates_ok.sort(key=lambda item: item[0], reverse=True)
        _, win_grant, win_ev, win_cert, win_rem = candidates_ok[0]
        dt_rule = evaluate_decision_table(
            DT05_STATUTORY_MODALITY_TABLE,
            {
                "statutory_requirement": "STATUTORY_REQUIRED",
                "cert_evidence_state": win_ev.value,
                "poset_and_thermal_state": "POSET_AND_THERMAL_OK",
            },
        )
        admissible = dt_rule.output_attention is not TrafficLightAttention.RED
        witness: list[str] = []
        if win_grant.jurisdiction_code.upper() in ast.ruleset.steam_statutory_jurisdictions:
            witness.append(
                f"Mandatory {win_grant.jurisdiction_code} Boiler Inspector hydrotest witness & Form III-C material dossier required."
            )
        blame_out = ("STATUTORY_CERTIFICATE_EXPIRED_OR_REVOKED",) if not admissible else ()
        return StatutoryEvaluationVerdict(
            admissible=admissible,
            modality=dt_rule.output_modality,
            attention=dt_rule.output_attention,
            evidence_state=win_ev,
            matched_grant_id=win_grant.grant_id,
            matched_cert_number=win_cert.cert_number if win_cert else None,
            days_until_expiry=win_rem,
            mandatory_gland_tokens=win_grant.required_gland_tokens,
            requires_safe_area_is_barrier=win_grant.requires_safe_area_is_barrier,
            promoted_ibr_cousin_families=(),
            witness_notes=tuple(witness),
            blame_codes=blame_out,
            detail=dt_rule.rationale,
        )

    # Check if statutory steam/boiler demand triggers forged-metal `IBR_BOILER_COUSIN` promotion!
    is_steam_statutory = (
        demand.atmosphere_medium is AtmosphereMediumKind.STEAM_PRESSURE_VESSEL
        or (
            demand.jurisdiction_code is not None
            and demand.jurisdiction_code.upper() in ast.ruleset.steam_statutory_jurisdictions
        )
    )
    promoted = ast.ibr_cousin_candidates if (is_steam_statutory and ast.ibr_cousin_candidates) else ()
    witness_notes = (
        (
            f"Root family '{ast.family_code}' lacks statutory steam construction; auto-promote to forged boiler cousin "
            f"{', '.join(promoted)} with Inspector Form III-C hydrotest witness.",
        )
        if promoted
        else ()
    )
    dt_fail = evaluate_decision_table(
        DT05_STATUTORY_MODALITY_TABLE,
        {
            "statutory_requirement": "STATUTORY_REQUIRED",
            "cert_evidence_state": CertEvidenceState.EXPIRED_REVOKED_OR_MISSING.value,
            "poset_and_thermal_state": "POSET_OR_THERMAL_FAILED",
        },
    )
    return StatutoryEvaluationVerdict(
        admissible=False,
        modality=dt_fail.output_modality,
        attention=dt_fail.output_attention,
        evidence_state=CertEvidenceState.EXPIRED_REVOKED_OR_MISSING,
        matched_grant_id=None,
        matched_cert_number=None,
        days_until_expiry=None,
        mandatory_gland_tokens=(),
        requires_safe_area_is_barrier=False,
        promoted_ibr_cousin_families=promoted,
        witness_notes=witness_notes,
        blame_codes=best_failed_blames,
        detail=(
            witness_notes[0]
            if witness_notes
            else f"Statutory check failed on '{ast.family_code}': {', '.join(best_failed_blames)}."
        ),
    )

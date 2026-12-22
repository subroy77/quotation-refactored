"""Pure Core Hexagon 3-Witness Clean-Room Safety Consensus & Agent 5 Critic (`Q-SS-15`).

Coordinates (`RULE-03`):
- [Row 5: System of Compliance x Col 1: Pure Python 3.12 Stdlib Decimal & Enum Verifier]
- Is It a Sidecar?: NO (`0` external SDKs, `0` binary floats, `0` tenant/domain strings).
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from enum import StrEnum
import hashlib
import re
from typing import Callable, Sequence
from uuid import UUID

SAFETY_OPTICAL_CONFIDENCE_FLOOR_BPS: int = 9500

PRESSURE_TO_BAR_FACTORS: dict[str, Decimal] = {
    "bar": Decimal("1"),
    "barg": Decimal("1"),
    "bar_g": Decimal("1"),
    "kg/cm2": Decimal("0.980665"),
    "kg/cm²": Decimal("0.980665"),
    "kgf/cm2": Decimal("0.980665"),
    "mpa": Decimal("10"),
    "kpa": Decimal("0.01"),
}

_NUMERIC_RE = re.compile(r"^[+-]?\d+(?:\.\d+)?$")
_OPEN_INVITATION_RE = re.compile(
    r"\b(consult\s+factory|on\s+request|others|special\s+execution|custom|specify)\b",
    re.IGNORECASE,
)


class SafetyParameterDomain(StrEnum):
    PT_AND_THERMAL_ZONE = "PT_AND_THERMAL_ZONE"
    MIN_SPECIFIC_GRAVITY = "MIN_SPECIFIC_GRAVITY"
    WETTED_CORROSION_CLAIM = "WETTED_CORROSION_CLAIM"
    MECHANICAL_BORE_CLEARANCE = "MECHANICAL_BORE_CLEARANCE"
    STATUTORY_EX_IBR_GRANT = "STATUTORY_EX_IBR_GRANT"
    PARTNER_OEM_SAFETY_TUPLE = "PARTNER_OEM_SAFETY_TUPLE"
    CAD_FABRICATION_CONSTANT = "CAD_FABRICATION_CONSTANT"


class SafetyConsensusVerdict(StrEnum):
    THREE_WAY_VERIFIED = "THREE_WAY_VERIFIED"
    RED_DIGIT_OR_BASIS_MISMATCH = "RED_DIGIT_OR_BASIS_MISMATCH"
    RED_LOW_OPTICAL_CONFIDENCE = "RED_LOW_OPTICAL_CONFIDENCE"
    RED_BLIND_APERTURE_ILLEGIBLE = "RED_BLIND_APERTURE_ILLEGIBLE"


@dataclass(frozen=True, slots=True)
class CanonicalSafetyClaimValue:
    domain: SafetyParameterDomain
    numeric_value: Decimal | None
    unit_token: str
    basis_or_zone_tag: str
    discrete_enum_token: str | None


@dataclass(frozen=True, slots=True)
class BlindCropCriticReading:
    """Strict output of Agent 5 Pass-5A (0 visibility into Agent 4's claim)."""

    is_aperture_legible: bool
    printed_value_literal: str
    printed_unit_literal: str
    basis_or_zone_tag: str
    discrete_enum_token: str | None


@dataclass(frozen=True, slots=True)
class CounterfactualSafetyProbe:
    """Strict output of Agent 5 Pass-5B from raw footnote/warning prose."""

    footnote_anchor_id: UUID
    probe_description: str
    slot_assignments: tuple[tuple[str, str], ...]
    process_temp_c: Decimal | None
    process_pressure_bar_g: Decimal | None
    process_sg: Decimal | None
    service_regime_tag: str | None
    expected_admissible: bool


@dataclass(frozen=True, slots=True)
class BlindEscapeClauseAuditReading:
    """Strict output of Agent 5 Pass-5C blind 'Consult Factory' invitation & anti-backdoor check."""

    rule_code: str
    anchor_id: UUID
    printed_clause_text: str
    has_printed_open_invitation: bool
    forbids_tier_c3_oem_widening: bool
    requires_metallic_or_high_grade_substrate: bool


def canonicalize_unit_token(raw_unit: str) -> str:
    cleaned = raw_unit.strip().lower().replace(" ", "").replace("°c", "c").replace("degc", "c")
    unit_aliases = {
        "kg/cm²": "kg/cm2",
        "kgf/cm2": "kg/cm2",
        "kg/cm2g": "kg/cm2",
        "barg": "bar",
        "bar(g)": "bar",
        "bar_g": "bar",
    }
    return unit_aliases.get(cleaned, cleaned)


def _parse_exact_decimal(raw: str) -> Decimal | None:
    s = raw.strip().replace(",", "")
    if s.lower() in ("full vacuum", "full_vacuum", "fullvacuum"):
        return Decimal("-1")
    if not _NUMERIC_RE.match(s):
        return None
    try:
        return Decimal(s)
    except InvalidOperation:
        return None


def evaluate_three_way_safety_consensus(
    *,
    witness1_ocr_text: str,
    witness1_optical_conf_bps: int,
    witness2_contextual: CanonicalSafetyClaimValue,
    witness3_blind: BlindCropCriticReading,
) -> tuple[SafetyConsensusVerdict, str]:
    """Zero-ulp 3-witness safety judge: any 1-digit, sign, unit, or basis mismatch -> RED."""
    if not witness3_blind.is_aperture_legible:
        return (SafetyConsensusVerdict.RED_BLIND_APERTURE_ILLEGIBLE, "BLIND_APERTURE_UNREADABLE")

    if witness1_optical_conf_bps < SAFETY_OPTICAL_CONFIDENCE_FLOOR_BPS:
        return (
            SafetyConsensusVerdict.RED_LOW_OPTICAL_CONFIDENCE,
            f"OCR_CONF_{witness1_optical_conf_bps}_LT_{SAFETY_OPTICAL_CONFIDENCE_FLOOR_BPS}",
        )

    if witness2_contextual.basis_or_zone_tag != witness3_blind.basis_or_zone_tag:
        return (
            SafetyConsensusVerdict.RED_DIGIT_OR_BASIS_MISMATCH,
            f"BASIS_MISMATCH:{witness2_contextual.basis_or_zone_tag}!={witness3_blind.basis_or_zone_tag}",
        )

    if witness2_contextual.numeric_value is not None:
        blind_dec = _parse_exact_decimal(witness3_blind.printed_value_literal)
        if blind_dec is None:
            return (SafetyConsensusVerdict.RED_DIGIT_OR_BASIS_MISMATCH, "BLIND_NON_NUMERIC")

        u_ctx = canonicalize_unit_token(witness2_contextual.unit_token)
        u_blind = canonicalize_unit_token(witness3_blind.printed_unit_literal)
        if u_ctx != u_blind:
            if u_ctx in PRESSURE_TO_BAR_FACTORS and u_blind in PRESSURE_TO_BAR_FACTORS:
                v_ctx_bar = witness2_contextual.numeric_value * PRESSURE_TO_BAR_FACTORS[u_ctx]
                v_blind_bar = blind_dec * PRESSURE_TO_BAR_FACTORS[u_blind]
                if v_ctx_bar != v_blind_bar:
                    return (SafetyConsensusVerdict.RED_DIGIT_OR_BASIS_MISMATCH, "PRESSURE_VALUE_MISMATCH")
            else:
                return (SafetyConsensusVerdict.RED_DIGIT_OR_BASIS_MISMATCH, f"UNIT_MISMATCH:{u_ctx}!={u_blind}")
        elif witness2_contextual.numeric_value != blind_dec:
            return (
                SafetyConsensusVerdict.RED_DIGIT_OR_BASIS_MISMATCH,
                f"DIGIT_MISMATCH:{witness2_contextual.numeric_value}!={blind_dec}",
            )

        ocr_low = witness1_ocr_text.lower()
        is_full_vac = blind_dec == Decimal("-1") and "vacuum" in ocr_low
        ocr_nums = {
            Decimal(m)
            for m in re.findall(r"[+-]?\d+(?:\.\d+)?", witness1_ocr_text.replace(",", ""))
        }
        if not is_full_vac and blind_dec not in ocr_nums:
            return (SafetyConsensusVerdict.RED_DIGIT_OR_BASIS_MISMATCH, "WITNESS1_OCR_TOKEN_ABSENT")
        return (SafetyConsensusVerdict.THREE_WAY_VERIFIED, "OK")

    if (witness2_contextual.discrete_enum_token or "") != (witness3_blind.discrete_enum_token or ""):
        return (
            SafetyConsensusVerdict.RED_DIGIT_OR_BASIS_MISMATCH,
            f"ENUM_MISMATCH:{witness2_contextual.discrete_enum_token}!={witness3_blind.discrete_enum_token}",
        )
    return (SafetyConsensusVerdict.THREE_WAY_VERIFIED, "OK")


def execute_counterfactual_safety_probes(
    probes: Sequence[CounterfactualSafetyProbe],
    candidate_admissibility_fn: Callable[[CounterfactualSafetyProbe], bool],
) -> tuple[CounterfactualSafetyProbe, ...]:
    """Returns failed probes where candidate IR falsely admitted a footnote-forbidden state."""
    return tuple(p for p in probes if candidate_admissibility_fn(p) != p.expected_admissible)


def verify_escape_clause_pass5c_blind_audit(
    reading: BlindEscapeClauseAuditReading,
    *,
    is_tier_c3_oem: bool,
    has_non_empty_substrate_whitelist: bool,
) -> tuple[bool, str]:
    """Pass-5C anti-backdoor check: verifies printed invitation, Tier-C3 lock, and substrate whitelist."""
    if not reading.has_printed_open_invitation and not _OPEN_INVITATION_RE.search(reading.printed_clause_text):
        return (False, "ESCAPE_UNCITED_NO_OPEN_INVITATION")
    if is_tier_c3_oem and not reading.forbids_tier_c3_oem_widening:
        return (False, "ESCAPE_TIER_C3_OEM_SAFETY_WIDENING_FORBIDDEN")
    if reading.requires_metallic_or_high_grade_substrate and not has_non_empty_substrate_whitelist:
        return (False, "ESCAPE_MISSING_SUBSTRATE_WHITELIST")
    return (True, "OK")


def compute_critic_cache_key_sha256(
    *,
    unit_sha256: str,
    target_ast_path: str,
    anchor_id: UUID,
    critic_model_fingerprint: str,
) -> str:
    raw = f"{unit_sha256}|{target_ast_path}|{anchor_id}|{critic_model_fingerprint}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()

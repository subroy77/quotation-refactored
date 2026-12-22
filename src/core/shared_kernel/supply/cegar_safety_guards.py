"""Ring 0 Shared Kernel Skills Merkle Binding & CEGAR Hard-Veto Safety Guards (`Q-DS-51`).

Pure Python stdlib frozen value objects and deterministic Merkle fold evaluators (`0` upward imports,
`0` floats, `0` `Any`, `0` math). Enforces `P-44` (`\\A...\\Z` + `re.ASCII`) and `P-47` finite-Decimal guards.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
import re

from src.core.shared_kernel.primitives import is_binary_float_value
from src.core.shared_kernel.supply.supply_assembly_kernel_contracts import (
    SkillsMerkleFoldReceipt,
    compute_skills_merkle_fold_receipt,
)


def _ensure_exact_decimal(val: Decimal | int | str, label: str) -> Decimal:
    if is_binary_float_value(val) or isinstance(val, bool):
        raise TypeError(f"Exact Decimal required for '{label}', got {type(val).__name__}.")
    dec = val if isinstance(val, Decimal) else Decimal(str(val))
    if not dec.is_finite():
        raise ValueError(f"Finite Decimal required for '{label}', got {dec!r}.")
    return dec


class OpticalConstructionScopeKind(StrEnum):
    """Domain-agnostic optical/construction scope bound declaratively in Cartridge Leaf C2."""

    REFLEX_PRISM_GLASS = "REFLEX_PRISM_GLASS"
    TRANSPARENT_FLAT_GLASS = "TRANSPARENT_FLAT_GLASS"
    TUBULAR_GLASS = "TUBULAR_GLASS"
    MAGNETIC_NON_GLASS = "MAGNETIC_NON_GLASS"
    NON_OPTICAL_INSTRUMENT = "NON_OPTICAL_INSTRUMENT"


@dataclass(frozen=True, slots=True)
class DeclarativeModifierRule:
    """Data-driven modifier requirement promoted from pt_envelope_evaluator.py (0 Any, 0 float)."""

    rule_id: str
    regime_key: str
    modifier_code: str
    min_p_exclusive_bar_g: Decimal | None = None
    min_t_exclusive_c: Decimal | None = None
    max_t_below_c: Decimal | None = None
    applicable_scopes: tuple[str, ...] = ("*",)
    forbidden_scopes: tuple[str, ...] = ()
    rationale: str = ""

    def __post_init__(self) -> None:
        if not self.rule_id.strip():
            raise ValueError("MODIFIER_RULE_EMPTY_RULE_ID")
        if not self.regime_key.strip():
            raise ValueError("MODIFIER_RULE_EMPTY_REGIME_KEY")
        if not self.modifier_code.strip():
            raise ValueError("MODIFIER_RULE_EMPTY_MODIFIER_CODE")
        if self.min_p_exclusive_bar_g is not None:
            object.__setattr__(
                self,
                "min_p_exclusive_bar_g",
                _ensure_exact_decimal(self.min_p_exclusive_bar_g, "min_p_exclusive_bar_g"),
            )
        if self.min_t_exclusive_c is not None:
            object.__setattr__(
                self,
                "min_t_exclusive_c",
                _ensure_exact_decimal(self.min_t_exclusive_c, "min_t_exclusive_c"),
            )
        if self.max_t_below_c is not None:
            object.__setattr__(
                self,
                "max_t_below_c",
                _ensure_exact_decimal(self.max_t_below_c, "max_t_below_c"),
            )

    def triggers_for(
        self,
        *,
        regime_key: str,
        scope_key: str,
        pressure_bar_g: Decimal,
        temp_c: Decimal,
    ) -> bool:
        if self.regime_key != "*" and self.regime_key.upper() != regime_key.upper():
            return False
        if "*" not in self.applicable_scopes and scope_key not in self.applicable_scopes:
            return False
        p_hit = self.min_p_exclusive_bar_g is not None and pressure_bar_g > self.min_p_exclusive_bar_g
        t_hi_hit = self.min_t_exclusive_c is not None and temp_c > self.min_t_exclusive_c
        t_lo_hit = self.max_t_below_c is not None and temp_c < self.max_t_below_c
        if self.min_p_exclusive_bar_g is None and self.min_t_exclusive_c is None and self.max_t_below_c is None:
            return True
        return p_hit or t_hi_hit or t_lo_hit

    def to_dict(self) -> dict[str, str | list[str] | None]:
        return {
            "rule_id": self.rule_id,
            "regime_key": self.regime_key,
            "modifier_code": self.modifier_code,
            "min_p_exclusive_bar_g": (
                str(self.min_p_exclusive_bar_g) if self.min_p_exclusive_bar_g is not None else None
            ),
            "min_t_exclusive_c": str(self.min_t_exclusive_c) if self.min_t_exclusive_c is not None else None,
            "max_t_below_c": str(self.max_t_below_c) if self.max_t_below_c is not None else None,
            "applicable_scopes": list(self.applicable_scopes),
            "forbidden_scopes": list(self.forbidden_scopes),
            "rationale": self.rationale,
        }


@dataclass(frozen=True, slots=True)
class CegarHardVetoEscapeGuardInput:
    """Fail-closed hard-veto boundary checked BEFORE CEGAR may invoke Open-World 'O' DRG."""

    family_code: str
    target_slot_id: str
    optical_construction_scope: OpticalConstructionScopeKind | None
    has_hard_polymer_melting_or_brittle_fracture_veto: bool
    has_hard_corrosion_or_constituent_veto: bool
    has_hard_statutory_or_zone_veto: bool
    is_foreign_tier_c3_pt_or_atex_breach: bool
    has_forbidden_optical_modifier_scope_veto: bool
    unhealed_counterexample_codes: tuple[str, ...]

    def __post_init__(self) -> None:
        if not self.family_code.strip():
            raise ValueError("CEGAR_GUARD_EMPTY_FAMILY_CODE")
        if not self.target_slot_id.strip():
            raise ValueError("CEGAR_GUARD_EMPTY_TARGET_SLOT_ID")


def has_blocking_cegar_hard_veto(guard_input: CegarHardVetoEscapeGuardInput) -> tuple[bool, str | None]:
    """Enforces Q-SS-17 Hard-Veto Dominance & C-F19 optical scope veto prior to any 'O' escape."""
    checks: tuple[tuple[bool, str], ...] = (
        (
            guard_input.has_forbidden_optical_modifier_scope_veto,
            "MANDATORY_MODIFIER_FORBIDDEN_ON_SCOPE",
        ),
        (
            guard_input.has_hard_polymer_melting_or_brittle_fracture_veto,
            "HARD_POLYMER_MELTING_OR_BRITTLE_FRACTURE_VETO",
        ),
        (
            guard_input.has_hard_corrosion_or_constituent_veto,
            "HARD_CORROSION_OR_CONSTITUENT_VETO",
        ),
        (
            guard_input.has_hard_statutory_or_zone_veto,
            "HARD_STATUTORY_OR_ZONE_VETO",
        ),
        (
            guard_input.is_foreign_tier_c3_pt_or_atex_breach,
            "FOREIGN_TIER_C3_OEM_SEALED_ENVELOPE",
        ),
    )
    for is_blocked, reason_code in checks:
        if is_blocked:
            return (True, reason_code)
    return (False, None)


__all__: tuple[str, ...] = (
    "CegarHardVetoEscapeGuardInput",
    "DeclarativeModifierRule",
    "OpticalConstructionScopeKind",
    "SkillsMerkleFoldReceipt",
    "compute_skills_merkle_fold_receipt",
    "has_blocking_cegar_hard_veto",
)

"""Pure Core Zero-History Synthetic Crucible & Shadowing Gate (`src/core/domain/supply_zero_history_family_crucible.py` — Q-SS-33).

Coordinates (`RULE-03`):
- [Row 4: System of Analysis + Row 5: System of Compliance x Col 1: In-Engine Pure Symbolic Core]
- Is It a Sidecar?: NO (`0` SDKs, `0` floats, `0` tenant/domain strings; enforces `20`-probe `4`-stratum gate for `< 3`-history families).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


SPARSE_HISTORY_MAX_PRECEDENT_COUNT: int = 2
CRUCIBLE_PROBES_PER_STRATUM: int = 5
CRUCIBLE_TOTAL_PROBES: int = 20


class CrucibleStratumKind(StrEnum):
    """Four-stratum (`4 x 5 = 20`) deterministic probe design for sparse/zero-history families (`Q-SS-33 § 2`)."""

    S1_CLEAN_NOMINAL = "S1_CLEAN_NOMINAL"
    S2_BOUNDARY_AND_COUPLED_SPLIT = "S2_BOUNDARY_AND_COUPLED_SPLIT"
    S3_SAFETY_CONFLICT_INJECTION = "S3_SAFETY_CONFLICT_INJECTION"
    S4_UNDERSPECIFIED_HUMILITY = "S4_UNDERSPECIFIED_HUMILITY"


class AuthorityTierDiscoveryPolicy(StrEnum):
    """Catalog authority tier governing standalone crucible obligation (`Q-SS-33 § 2.4`)."""

    C1_PRIMARY_FIRST_CLASS = "C1_PRIMARY_FIRST_CLASS"
    C2_SUBCOMPONENT_JOIN_ONLY = "C2_SUBCOMPONENT_JOIN_ONLY"
    C3_ANCILLARY_ACCESSORY = "C3_ANCILLARY_ACCESSORY"
    C4_NON_QUOTABLE_DOC = "C4_NON_QUOTABLE_DOC"


class FamilyCrucibleDisposition(StrEnum):
    """Epoch promotion eligibility verdict for a zero/sparse-history product family."""

    PROMOTE_ELIGIBLE = "PROMOTE_ELIGIBLE"
    HOLD_BACK_FROM_EPOCH = "HOLD_BACK_FROM_EPOCH"
    EXEMPT_NON_STANDALONE_TIER = "EXEMPT_NON_STANDALONE_TIER"


@dataclass(frozen=True, slots=True)
class TwoSpeedCrucibleCacheKey:
    """Content-addressed cache key ensuring incremental builds re-run Crucibles ONLY on changed families (`Q-SS-33 § 3.2`)."""

    family_code: str
    leaf_ont_family_sha256: str
    leaf_policy_family_sha256: str
    template_pack_sha256: str


@dataclass(frozen=True, slots=True)
class CrucibleProbeSampleCard:
    """Human-readable synthetic probe card surfaced on `Screen 5B View 3` (`3` representative cards per family)."""

    probe_id: str
    stratum: CrucibleStratumKind
    synthetic_buyer_prompt: str
    expected_outcome_code: str
    actual_outcome_code: str
    isa20_dry_render_ok: bool
    passed: bool
    synthetic_self_generated: bool = True

    def __post_init__(self) -> None:
        if not self.synthetic_self_generated:
            raise ValueError(
                f"ANTI_AUTOPHAGY_BREACH: Synthetic crucible probe '{self.probe_id}' must keep synthetic_self_generated=True!"
            )


@dataclass(frozen=True, slots=True)
class ZeroHistoryFamilyCrucibleScorecard:
    """Complete `20`-probe `4`-stratum + `ISA-20` dry-render + shadowing audit scorecard (`Q-SS-33 § 2.3`)."""

    family_code: str
    authority_tier: AuthorityTierDiscoveryPolicy
    precedent_case_count: int
    cache_key: TwoSpeedCrucibleCacheKey
    s1_nominal_passed: int
    s2_boundary_passed: int
    s3_safety_veto_passed: int
    s4_humility_abstain_passed: int
    isa20_dry_render_passed: int
    orphan_shadowed_option_tokens: tuple[str, ...]
    sample_cards: tuple[CrucibleProbeSampleCard, ...]
    cache_hit: bool = False
    synthetic_self_generated: bool = True

    def __post_init__(self) -> None:
        if not self.synthetic_self_generated:
            raise ValueError(
                f"ANTI_AUTOPHAGY_BREACH: Scorecard for '{self.family_code}' must keep synthetic_self_generated=True (INV-5.6)!"
            )

    @property
    def total_probes(self) -> int:
        return CRUCIBLE_TOTAL_PROBES

    @property
    def requires_standalone_crucible(self) -> bool:
        return (
            self.authority_tier == AuthorityTierDiscoveryPolicy.C1_PRIMARY_FIRST_CLASS
            and self.precedent_case_count <= SPARSE_HISTORY_MAX_PRECEDENT_COUNT
        )

    @property
    def disposition(self) -> FamilyCrucibleDisposition:
        if self.authority_tier != AuthorityTierDiscoveryPolicy.C1_PRIMARY_FIRST_CLASS:
            return FamilyCrucibleDisposition.EXEMPT_NON_STANDALONE_TIER
        if self.precedent_case_count > SPARSE_HISTORY_MAX_PRECEDENT_COUNT and not self.orphan_shadowed_option_tokens:
            return FamilyCrucibleDisposition.PROMOTE_ELIGIBLE

        all_strata_green = (
            self.s1_nominal_passed == CRUCIBLE_PROBES_PER_STRATUM
            and self.s2_boundary_passed == CRUCIBLE_PROBES_PER_STRATUM
            and self.s3_safety_veto_passed == CRUCIBLE_PROBES_PER_STRATUM
            and self.s4_humility_abstain_passed == CRUCIBLE_PROBES_PER_STRATUM
            and self.isa20_dry_render_passed == CRUCIBLE_TOTAL_PROBES
            and len(self.orphan_shadowed_option_tokens) == 0
        )
        return (
            FamilyCrucibleDisposition.PROMOTE_ELIGIBLE
            if all_strata_green
            else FamilyCrucibleDisposition.HOLD_BACK_FROM_EPOCH
        )

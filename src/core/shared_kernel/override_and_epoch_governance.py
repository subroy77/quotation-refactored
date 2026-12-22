"""Ring 0 Shared Kernel Override Nomination Airlock, Epoch Governance & PO Reconciliation (`Q-DS-24`, `Q-DS-49`).

Pure Python stdlib frozen value objects and evaluators (`0` upward imports, `0` floats, `0` `Any`, `0` math).
Enforces `P-47` tz-aware timestamp and strict non-bool integer validation.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import InitVar, dataclass
from datetime import datetime
from enum import StrEnum
from types import MappingProxyType
from uuid import UUID

MIN_IMPLICIT_DISTINCT_PROJECTS: int = 3

STOCKOUT_BURST_WINDOW_DAYS: int = 14

SETTLED_OVERRIDE_STAGE_TOKENS: frozenset[str] = frozenset(
    {
        "S8_FROZEN_PROPOSAL_ISSUED",
        "S10_CLOSED_WON_PO_RECONCILED",
        "STAGE_S8_ISSUED_WORM",
        "STAGE_S10_WON_PO",
    }
)

WON_PO_SETTLED_STAGE_TOKENS: frozenset[str] = frozenset(
    {
        "S10_CLOSED_WON_PO_RECONCILED",
        "STAGE_S10_WON_PO",
    }
)


def is_settled_override_stage(lifecycle_stage_token: str) -> bool:
    """Harmonizes sealed 029 SQL literals and Demand LifecycleStage values for K >= 3 override radar."""
    return lifecycle_stage_token.strip().upper() in SETTLED_OVERRIDE_STAGE_TOKENS


def is_won_po_settled_stage(lifecycle_stage_token: str) -> bool:
    """Identifies settled won-PO observations across sealed 029 SQL and Demand stage vocabularies."""
    return lifecycle_stage_token.strip().upper() in WON_PO_SETTLED_STAGE_TOKENS


class EpochCutoverImpactTier(StrEnum):
    """Single-owned three-tier epoch transition impact lattice promoted from bitemporal_epoch_switchgear.py:18-24."""

    TIER_1_ADDITIVE_BACKWARD_COMPATIBLE = "TIER_1_ADDITIVE_BACKWARD_COMPATIBLE"
    TIER_2_COMMERCIAL_OR_GRAMMAR_DEPRECATION = "TIER_2_COMMERCIAL_OR_GRAMMAR_DEPRECATION"
    TIER_3_MANDATORY_SAFETY_RECALL = "TIER_3_MANDATORY_SAFETY_RECALL"


class QuoteTransitionAction(StrEnum):
    """Single-owned per-line action promoted from bitemporal_epoch_switchgear.py:33-38."""

    PINNED_CONTINUE_SEAMLESS = "PINNED_CONTINUE_SEAMLESS"
    WARN_DISCONTINUED_ALLOW_GRACE_FINISH = "WARN_DISCONTINUED_ALLOW_GRACE_FINISH"
    HARD_BLOCK_RECALL_LINE_PREEMPT = "HARD_BLOCK_RECALL_LINE_PREEMPT"


class QuoteOverrideReasonKind(StrEnum):
    """Canonical 4-chip override taxonomy promoted from override_nomination_airlock.py:20-24."""

    ONE_OFF_CUSTOMER_OR_PRICE_CONCESSION = "ONE_OFF_CUSTOMER_OR_PRICE_CONCESSION"
    SHOP_STOCK_OR_LEADTIME_WORKAROUND = "SHOP_STOCK_OR_LEADTIME_WORKAROUND"
    BROWNFIELD_EXISTING_SITE_HARDWARE = "BROWNFIELD_EXISTING_SITE_HARDWARE"
    NOMINATE_REUSABLE_CATALOG_OR_SPEC_RULE = "NOMINATE_REUSABLE_CATALOG_OR_SPEC_RULE"


class OverridePromotionScope(StrEnum):
    """Canonical override promotion scope promoted from override_nomination_airlock.py:27-30."""

    GLOBAL_TENANT_CATALOG = "GLOBAL_TENANT_CATALOG"
    CONSULTANT_SPEC_STANDARD = "CONSULTANT_SPEC_STANDARD"
    BUYER_OR_END_USER_ACCOUNT = "BUYER_OR_END_USER_ACCOUNT"


@dataclass(frozen=True, slots=True)
class OverlayCitationBadge:
    """Single-owned badge promoted from steward_overlay_rebaser.py:50-72 (0 Any, 0 float; Q-DS-34 imports verbatim)."""

    overlay_id: UUID
    family_code: str
    target_field_path: str
    brochure_hover_anchor_id: UUID | None
    steward_role_badge: str
    rationale_summary: str
    ed25519_sig_prefix16: str

    def to_scalar_pairs(self) -> tuple[tuple[str, str | None], ...]:
        return (
            ("overlay_id", str(self.overlay_id)),
            ("family_code", self.family_code),
            ("target_field_path", self.target_field_path),
            (
                "brochure_hover_anchor_id",
                str(self.brochure_hover_anchor_id) if self.brochure_hover_anchor_id is not None else None,
            ),
            ("steward_role_badge", self.steward_role_badge),
            ("rationale_summary", self.rationale_summary),
            ("ed25519_sig_prefix16", self.ed25519_sig_prefix16),
        )

    def to_dict(self) -> dict[str, str | None]:
        """Exact non-Any serializer preserving live guild_compilation_use_case.py:607,896 callers."""
        return {k: v for k, v in self.to_scalar_pairs()}


@dataclass(frozen=True, slots=True)
class PartnerSpecProfileSpec:
    """Deeply immutable partner spec profile (LEASE-D2-PARTNER-PROFILE-DICT-VIEW, expires_at_epoch=epoch_0015)."""

    partner_profile_id: UUID
    profile_scope_kind: OverridePromotionScope
    canonical_partner_code: str
    partner_display_name: str
    surface_match_aliases: tuple[str, ...]
    slot_preference_override_pairs: tuple[tuple[str, str], ...] = ()
    mandatory_notes: tuple[str, ...] = ()
    slot_preference_overrides: InitVar[Mapping[str, str] | None] = None

    def __post_init__(self, slot_preference_overrides: Mapping[str, str] | None) -> None:
        if isinstance(slot_preference_overrides, Mapping) and not self.slot_preference_override_pairs:
            frozen = tuple(sorted((str(k), str(v)) for k, v in slot_preference_overrides.items()))
            object.__setattr__(self, "slot_preference_override_pairs", frozen)

    @property
    def slot_preference_overrides(self) -> MappingProxyType[str, str]:
        """Read-only view preserving override_nomination_airlock.py:168,171 under LEASE-D2-PARTNER-PROFILE-DICT-VIEW."""
        return MappingProxyType(dict(self.slot_preference_override_pairs))

    def to_dict(self) -> dict[str, str | list[str] | dict[str, str]]:
        """Exact non-Any serializer preserving live catalog_studio_use_case.py:500,1722 callers."""
        return {
            "partner_profile_id": str(self.partner_profile_id),
            "profile_scope_kind": self.profile_scope_kind.value,
            "canonical_partner_code": self.canonical_partner_code,
            "partner_display_name": self.partner_display_name,
            "surface_match_aliases": list(self.surface_match_aliases),
            "slot_preference_overrides": dict(self.slot_preference_override_pairs),
            "mandatory_notes": list(self.mandatory_notes),
        }


@dataclass(frozen=True, slots=True)
class SettledQuoteOverrideObservation:
    """Promoted K >= 3 radar observation record from override_nomination_airlock.py:56-65."""

    root_enquiry_id: str
    quote_lifecycle_stage: str
    is_latest_active_revision: bool
    engineer_entra_oid: UUID
    reason_chip: QuoteOverrideReasonKind
    explicit_scope_choice: OverridePromotionScope | None
    strips_mandatory_companion: bool
    weakens_safety_or_red_veto: bool
    settled_at_utc: datetime

    def __post_init__(self) -> None:
        if (
            not isinstance(self.settled_at_utc, datetime)
            or self.settled_at_utc.tzinfo is None
            or self.settled_at_utc.utcoffset() is None
        ):
            raise ValueError("NAIVE_SETTLED_AT_UTC_FORBIDDEN")


@dataclass(frozen=True, slots=True)
class ImplicitRadarEligibilityVerdict:
    """Promoted K >= 3 radar eligibility verdict from override_nomination_airlock.py:69-76."""

    admissible_to_steward_inbox: bool
    distinct_project_count: int
    distinct_engineer_count: int
    distinct_won_po_count: int
    temporal_span_days: int
    short_window_burst_warning: bool
    blocked_reason: str | None


def render_protective_offer_deviation_clause(reason: QuoteOverrideReasonKind) -> str | None:
    """Promoted protective Offer note generator from override_nomination_airlock.py:79-91 (imported by Q-DS-19/22)."""
    if reason == QuoteOverrideReasonKind.SHOP_STOCK_OR_LEADTIME_WORKAROUND:
        return (
            "NOTE: Offered alternate/upgraded stocked execution as a one-time delivery "
            "expedite; standard catalog specification applies on future orders."
        )
    if reason == QuoteOverrideReasonKind.BROWNFIELD_EXISTING_SITE_HARDWARE:
        return (
            "NOTE: Quoted instrument insert/sub-assembly only per buyer request; buyer to verify "
            "dimensional bore, pressure rating, and mating thread compatibility of existing site hardware."
        )
    return None


def is_observation_eligible_for_implicit_radar(obs: SettledQuoteOverrideObservation) -> bool:
    """Harmonized eligibility filter accepting both sealed 029 SQL and Demand LifecycleStage settled tokens."""
    if not obs.is_latest_active_revision:
        return False
    if not is_settled_override_stage(obs.quote_lifecycle_stage):
        return False
    # Situational overrides say nothing about the catalog, so they never nominate a rule. A
    # one-off customer or price concession is one of them, as in the episodic-memory filter.
    if obs.reason_chip in (
        QuoteOverrideReasonKind.SHOP_STOCK_OR_LEADTIME_WORKAROUND,
        QuoteOverrideReasonKind.BROWNFIELD_EXISTING_SITE_HARDWARE,
        QuoteOverrideReasonKind.ONE_OFF_CUSTOMER_OR_PRICE_CONCESSION,
    ):
        return False
    if obs.strips_mandatory_companion or obs.weakens_safety_or_red_veto:
        return False
    return True


def evaluate_project_deduped_k3_radar(
    observations: tuple[SettledQuoteOverrideObservation, ...],
) -> ImplicitRadarEligibilityVerdict:
    """Harmonized project-deduped K >= 3 consensus evaluator accepting both Supply and Demand settled stages."""
    valid = [o for o in observations if is_observation_eligible_for_implicit_radar(o)]
    if not valid:
        return ImplicitRadarEligibilityVerdict(False, 0, 0, 0, 0, False, "NO_ELIGIBLE_SETTLED_S8_QUOTES")

    projects = {o.root_enquiry_id for o in valid}
    engineers = {o.engineer_entra_oid for o in valid}
    won_pos = {o.root_enquiry_id for o in valid if is_won_po_settled_stage(o.quote_lifecycle_stage)}

    timestamps = [o.settled_at_utc for o in valid]
    span_days = max(0, (max(timestamps) - min(timestamps)).days)
    burst_warn = span_days < STOCKOUT_BURST_WINDOW_DAYS

    if len(projects) < MIN_IMPLICIT_DISTINCT_PROJECTS:
        return ImplicitRadarEligibilityVerdict(
            False, len(projects), len(engineers), len(won_pos), span_days, burst_warn, "BELOW_3_DISTINCT_PROJECTS"
        )
    if len(engineers) < 2 and len(won_pos) < 2:
        return ImplicitRadarEligibilityVerdict(
            False,
            len(projects),
            len(engineers),
            len(won_pos),
            span_days,
            burst_warn,
            "SINGLE_ENGINEER_WITHOUT_MULTI_PO_CONFIRMATION",
        )
    return ImplicitRadarEligibilityVerdict(
        True, len(projects), len(engineers), len(won_pos), span_days, burst_warn, None
    )


FORBIDDEN_AUTOPHAGY_MODALITIES: frozenset[str] = frozenset(
    {
        "CATALOG_ENGINEERING_DEFAULT",
        "ASSUMED_DEFAULT_DEVIATION",
        "DETERMINISTIC_PHYSICS_DERIVED",
    }
)

ADMITTED_EPISODIC_REASON_CHIPS: frozenset[QuoteOverrideReasonKind] = frozenset(
    {
        QuoteOverrideReasonKind.BROWNFIELD_EXISTING_SITE_HARDWARE,
        QuoteOverrideReasonKind.NOMINATE_REUSABLE_CATALOG_OR_SPEC_RULE,
    }
)


class PoCommercialSeverabilityMode(StrEnum):
    """Commercial severability mode stamped on P4 PO reconciliation receipts (Wall 1 lock)."""

    DEFERRED_WALL1_V1 = "DEFERRED_WALL1_V1"
    COMMERCIAL_V2_ACTIVE = "COMMERCIAL_V2_ACTIVE"


class PoReconciliationVerdictKind(StrEnum):
    """Purchase Order reconciliation verdict across P1..P4 hyperedges and epoch safety fence."""

    CLOSED_WON_VERIFIED = "CLOSED_WON_VERIFIED"
    BLOCKED_EPOCH_SAFETY_RECALL = "BLOCKED_EPOCH_SAFETY_RECALL"
    BLOCKED_OPEN_CONDITIONAL_HOLDS = "BLOCKED_OPEN_CONDITIONAL_HOLDS"
    REJECTED_PO_TECHNICAL_DRIFT_REQUIRES_ADDENDUM_FORK = (
        "REJECTED_PO_TECHNICAL_DRIFT_REQUIRES_ADDENDUM_FORK"
    )
    REJECTED_WAIVER_STRIPPED_BY_PO = "REJECTED_WAIVER_STRIPPED_BY_PO"
    # The PO matches technically but changes a GTC clause. Needs migration 074 where the stored
    # verdict column restricts its values.
    REJECTED_PO_GTC_CLAUSE_MISALIGNED = "REJECTED_PO_GTC_CLAUSE_MISALIGNED"
    REJECTED_TAG_OR_LOT_CONSERVATION_MISMATCH = (
        "REJECTED_TAG_OR_LOT_CONSERVATION_MISMATCH"
    )


@dataclass(frozen=True, slots=True)
class PoReconciliationHyperedgeResult:
    """Deterministic P1..P4 evaluation receipt persisted into 038 demand_po_reconciliations."""

    reconciliation_id: UUID
    quote_case_uuid: UUID
    revision_label: str
    po_reference_no: str
    verdict: PoReconciliationVerdictKind
    p1_technical_containment_passed: bool
    p2_waiver_survival_passed: bool
    p3_gtc_and_zero_holds_passed: bool
    p4_physical_lot_conservation_passed: bool
    commercial_severability_mode: PoCommercialSeverabilityMode
    epoch_fence_passed: bool
    mismatch_details: tuple[str, ...]
    episodic_eligible_slot_ids: tuple[str, ...]


def evaluate_po_reconciliation_hyperedges(
    *,
    reconciliation_id: UUID,
    quote_case_uuid: UUID,
    revision_label: str,
    po_reference_no: str,
    epoch_fence_passed: bool,
    open_conditional_holds_count: int,
    p1_technical_containment_passed: bool,
    p2_waiver_survival_passed: bool,
    p3_gtc_clauses_aligned: bool,
    p4_physical_lot_conservation_passed: bool,
    mismatch_details: tuple[str, ...],
    episodic_eligible_slot_ids: tuple[str, ...],
    commercial_severability_mode: PoCommercialSeverabilityMode = (
        PoCommercialSeverabilityMode.DEFERRED_WALL1_V1
    ),
) -> PoReconciliationHyperedgeResult:
    """Evaluates non-compensatory PO reconciliation gate: Safety Recall > Holds > P1 > P2 > P3 > P4."""
    if (
        isinstance(open_conditional_holds_count, bool)
        or not isinstance(open_conditional_holds_count, int)
        or open_conditional_holds_count < 0
    ):
        raise ValueError("NEGATIVE_CONDITIONAL_HOLDS_COUNT")
    p3_passed = (open_conditional_holds_count == 0) and p3_gtc_clauses_aligned
    if not epoch_fence_passed:
        verdict = PoReconciliationVerdictKind.BLOCKED_EPOCH_SAFETY_RECALL
    elif open_conditional_holds_count > 0:
        verdict = PoReconciliationVerdictKind.BLOCKED_OPEN_CONDITIONAL_HOLDS
    elif not p1_technical_containment_passed:
        verdict = (
            PoReconciliationVerdictKind.REJECTED_PO_TECHNICAL_DRIFT_REQUIRES_ADDENDUM_FORK
        )
    elif not p2_waiver_survival_passed:
        verdict = PoReconciliationVerdictKind.REJECTED_WAIVER_STRIPPED_BY_PO
    elif not p3_passed:
        # Open holds were handled above, so P3 fails here only on misaligned GTC clauses.
        verdict = PoReconciliationVerdictKind.REJECTED_PO_GTC_CLAUSE_MISALIGNED
    elif not p4_physical_lot_conservation_passed:
        verdict = PoReconciliationVerdictKind.REJECTED_TAG_OR_LOT_CONSERVATION_MISMATCH
    else:
        verdict = PoReconciliationVerdictKind.CLOSED_WON_VERIFIED

    admitted_slots = (
        episodic_eligible_slot_ids
        if verdict is PoReconciliationVerdictKind.CLOSED_WON_VERIFIED
        else ()
    )
    return PoReconciliationHyperedgeResult(
        reconciliation_id=reconciliation_id,
        quote_case_uuid=quote_case_uuid,
        revision_label=revision_label,
        po_reference_no=po_reference_no,
        verdict=verdict,
        p1_technical_containment_passed=p1_technical_containment_passed,
        p2_waiver_survival_passed=p2_waiver_survival_passed,
        p3_gtc_and_zero_holds_passed=p3_passed,
        p4_physical_lot_conservation_passed=p4_physical_lot_conservation_passed,
        commercial_severability_mode=commercial_severability_mode,
        epoch_fence_passed=epoch_fence_passed,
        mismatch_details=mismatch_details,
        episodic_eligible_slot_ids=admitted_slots,
    )


def filter_episodic_anti_autophagy_eligible_slots(
    slot_records: tuple[
        tuple[
            str,
            str,
            QuoteOverrideReasonKind | None,
            OverridePromotionScope | None,
            bool,
        ],
        ...,
    ],
) -> tuple[str, ...]:
    """Law CG-C1 filter over (slot_id, source_modality, reason_chip, promotion_scope, synthetic_self_generated)."""
    admitted: list[str] = []
    for slot_id, modality, reason_chip, promotion_scope, is_synthetic in slot_records:
        if is_synthetic:
            continue
        if modality.strip().upper() in FORBIDDEN_AUTOPHAGY_MODALITIES:
            continue
        if reason_chip not in ADMITTED_EPISODIC_REASON_CHIPS:
            continue
        if (
            reason_chip is QuoteOverrideReasonKind.BROWNFIELD_EXISTING_SITE_HARDWARE
            and promotion_scope is not OverridePromotionScope.BUYER_OR_END_USER_ACCOUNT
        ):
            continue
        admitted.append(slot_id)
    return tuple(admitted)


__all__: tuple[str, ...] = (
    "ADMITTED_EPISODIC_REASON_CHIPS",
    "EpochCutoverImpactTier",
    "FORBIDDEN_AUTOPHAGY_MODALITIES",
    "ImplicitRadarEligibilityVerdict",
    "MIN_IMPLICIT_DISTINCT_PROJECTS",
    "OverlayCitationBadge",
    "OverridePromotionScope",
    "PartnerSpecProfileSpec",
    "PoCommercialSeverabilityMode",
    "PoReconciliationHyperedgeResult",
    "PoReconciliationVerdictKind",
    "QuoteOverrideReasonKind",
    "QuoteTransitionAction",
    "SETTLED_OVERRIDE_STAGE_TOKENS",
    "STOCKOUT_BURST_WINDOW_DAYS",
    "SettledQuoteOverrideObservation",
    "WON_PO_SETTLED_STAGE_TOKENS",
    "evaluate_po_reconciliation_hyperedges",
    "evaluate_project_deduped_k3_radar",
    "filter_episodic_anti_autophagy_eligible_slots",
    "is_observation_eligible_for_implicit_radar",
    "is_settled_override_stage",
    "is_won_po_settled_stage",
    "render_protective_offer_deviation_clause",
)

"""Ring 0 Shared Kernel Receipt-Compiled 5-Facet Glassbox & Fact-Bound Prose Contracts (`Q-DS-34`).

Pure Python stdlib frozen value objects and enums (`0` upward imports, `0` floats, `0` `Any`, `0` math).
Enforces `P-47` finite-Decimal and strict non-bool integer validation.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from uuid import UUID

from src.core.shared_kernel.compliance_precedence_contracts import AuthorityTier
from src.core.shared_kernel.demand.demand_copilot_enums import (
    AssistReasonKind,
    TurnExecutionStatus,
)
from src.core.shared_kernel.override_and_epoch_governance import OverlayCitationBadge
from src.core.shared_kernel.primitives import CompositeVersionVector, WalLsn
from src.core.shared_kernel.spatial import NormalizedBBoxBps

GLASSBOX_INLINE_OVERFLOW_TRIGGER_BYTES: int = 56320

GLASSBOX_SQL_INLINE_HARD_CAP_BYTES: int = 65536


class EvidenceSourceKind(StrEnum):
    """Canonical dual-evidence side indicator for synchronized viewport plates."""

    BUYER_ARTIFACT = "BUYER_ARTIFACT"
    CATALOG_BROCHURE = "CATALOG_BROCHURE"


class PhysicsConstraintDomain(StrEnum):
    """Canonical physical law domain backing a deterministic Decimal inequality witness."""

    BUOYANCY_COLLAPSE = "BUOYANCY_COLLAPSE"
    PT_DERATING = "PT_DERATING"
    CORROSION_FIVE_ROLE = "CORROSION_FIVE_ROLE"
    STEAM_MICA = "STEAM_MICA"
    SECTION_SPLIT = "SECTION_SPLIT"


class FeedbackAttributionKind(StrEnum):
    """Exact 5 provenance sources eligible to influence a quotation synthesis turn."""

    SKILL_PLAYBOOK = "SKILL_PLAYBOOK"
    STEWARD_OVERLAY = "STEWARD_OVERLAY"
    PLANT_EPISODE = "PLANT_EPISODE"
    CHANNEL_LENS = "CHANNEL_LENS"
    PARTNER_PROFILE = "PARTNER_PROFILE"


class AttributionControlState(StrEnum):
    """Non-mutating per-enquiry attribution toggle state."""

    KEPT_APPLIED = "KEPT_APPLIED"
    EXCLUDED_FOR_THIS_ENQUIRY = "EXCLUDED_FOR_THIS_ENQUIRY"


class ProseGateStatus(StrEnum):
    """Verification disposition emitted by FactBoundProseGate."""

    DETERMINISTIC_TEMPLATE_ONLY = "DETERMINISTIC_TEMPLATE_ONLY"
    VERIFIED_FACT_BOUND_PROSE = "VERIFIED_FACT_BOUND_PROSE"
    FALLBACK_TO_DETERMINISTIC_TEMPLATE = "FALLBACK_TO_DETERMINISTIC_TEMPLATE"


class BlindSpotProbeCode(StrEnum):
    """Exact 6 independent blind-spot probes evaluated on every turn."""

    UNCONSUMED_SPAN = "UNCONSUMED_SPAN"
    RASTER_CAP_OVERFLOW = "RASTER_CAP_OVERFLOW"
    MISSING_REFERENCED_SPEC = "MISSING_REFERENCED_SPEC"
    SITE_EMAIL_COUPLING = "SITE_EMAIL_COUPLING"
    NEAR_MARGIN_ASSUMPTION = "NEAR_MARGIN_ASSUMPTION"
    COMMERCIAL_GTC_HANDOFF = "COMMERCIAL_GTC_HANDOFF"


class BlindSpotSeverity(StrEnum):
    """Severity tier for blind-spot radar items."""

    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    INFO = "INFO"


@dataclass(frozen=True, slots=True)
class SpatialEvidenceCitation:
    """Verified spatial plate anchor linking a buyer span or catalog brochure rule."""

    source_kind: EvidenceSourceKind
    document_id: str
    document_label: str
    authority_tier: AuthorityTier | None
    page_number: int
    bbox_bps: NormalizedBBoxBps
    verbatim_excerpt: str
    calibrated_conf_bps: int

    def __post_init__(self) -> None:
        if (
            isinstance(self.page_number, bool)
            or not isinstance(self.page_number, int)
            or self.page_number < 1
        ):
            raise ValueError(f"GLASSBOX_INVALID_PAGE_NUMBER: {self.page_number!r}")
        if (
            isinstance(self.calibrated_conf_bps, bool)
            or not isinstance(self.calibrated_conf_bps, int)
            or not (0 <= self.calibrated_conf_bps <= 10_000)
        ):
            raise ValueError(f"GLASSBOX_INVALID_CALIBRATED_CONF_BPS: {self.calibrated_conf_bps!r}")


@dataclass(frozen=True, slots=True)
class VerifiedBuyerCitationReceipt:
    """Conjunctive P-15 admission carrier minted at use_cases/quotation/ for pure systems compilation."""

    citation: SpatialEvidenceCitation
    airlock_disposition_admitted: bool
    post_ocr_state_admitted: bool
    uses_redacted_chiral_projection: bool = True


@dataclass(frozen=True, slots=True)
class PhysicsProofWitness:
    """Exact Decimal inequality witness emitted by deterministic physics solvers."""

    rule_or_formula_id: str
    constraint_domain: PhysicsConstraintDomain
    lhs_expression: str
    lhs_value: Decimal
    comparator: str
    rhs_value: Decimal
    satisfied: bool
    human_summary: str

    def __post_init__(self) -> None:
        if not isinstance(self.lhs_value, Decimal) or not self.lhs_value.is_finite():
            raise ValueError(f"PHYSICS_PROOF_NON_FINITE_LHS: {self.lhs_value!r}")
        if not isinstance(self.rhs_value, Decimal) or not self.rhs_value.is_finite():
            raise ValueError(f"PHYSICS_PROOF_NON_FINITE_RHS: {self.rhs_value!r}")


@dataclass(frozen=True, slots=True)
class AppliedFeedbackAttribution:
    """Explicit provenance badge for playbooks, steward overlays, lenses, profiles, and episodes."""

    attribution_kind: FeedbackAttributionKind
    source_record_id: str
    digest_sha256: str
    title: str
    effect_summary: str
    engineer_exclusion_allowed: bool
    control_state: AttributionControlState = AttributionControlState.KEPT_APPLIED
    affected_spec_group_ids: tuple[str, ...] = ()
    overlay_badge: OverlayCitationBadge | None = None


@dataclass(frozen=True, slots=True)
class EngineerAssistPromptCard:
    """Decision-value ranked human clarification or conflict resolution prompt card."""

    prompt_id: str
    spec_group_id: str
    affected_tag_numbers: tuple[str, ...]
    unblocking_tag_count: int
    reason_kind: AssistReasonKind
    question_headline: str
    engineering_context: str
    candidate_choices: tuple[str, ...]
    citations: tuple[SpatialEvidenceCitation, ...]
    allow_promote_to_buyer_rfi: bool
    is_safety_or_conflict_blocker: bool = False
    confidence_deficit_bps: int = 0
    lexorank_order: str = "0|hzzzzz:"

    def __post_init__(self) -> None:
        if (
            isinstance(self.unblocking_tag_count, bool)
            or not isinstance(self.unblocking_tag_count, int)
            or self.unblocking_tag_count < 1
        ):
            raise ValueError(f"GLASSBOX_INVALID_UNBLOCKING_TAG_COUNT: {self.unblocking_tag_count!r}")
        if (
            isinstance(self.confidence_deficit_bps, bool)
            or not isinstance(self.confidence_deficit_bps, int)
            or not (0 <= self.confidence_deficit_bps <= 10_000)
        ):
            raise ValueError(f"GLASSBOX_INVALID_CONFIDENCE_DEFICIT_BPS: {self.confidence_deficit_bps!r}")


@dataclass(frozen=True, slots=True)
class BlindSpotRadarItem:
    """Single finding emitted by the independent clean-room blind-spot critic."""

    probe_code: BlindSpotProbeCode
    severity: BlindSpotSeverity
    headline: str
    detail: str
    citations: tuple[SpatialEvidenceCitation, ...]
    affected_spec_group_ids: tuple[str, ...] = ()
    blocks_frozen_issuance: bool = False


@dataclass(frozen=True, slots=True)
class TurnGlassboxEnvelope:
    """Complete 5-facet receipt-compiled turn envelope persisted inline or via Claim-Check."""

    quote_case_uuid: UUID
    revision_label: str
    turn_seq: int
    v_live: CompositeVersionVector
    turn_status: TurnExecutionStatus
    what_agent_just_did: tuple[str, ...]
    causal_citations: tuple[SpatialEvidenceCitation, ...]
    physics_proofs: tuple[PhysicsProofWitness, ...]
    applied_feedback_learnings: tuple[AppliedFeedbackAttribution, ...]
    what_agent_plans_next: str
    prioritized_human_actions: tuple[EngineerAssistPromptCard, ...]
    blind_spot_radar: tuple[BlindSpotRadarItem, ...]
    committed_wal_lsn: str | None = None
    prose_gate_status: ProseGateStatus = ProseGateStatus.DETERMINISTIC_TEMPLATE_ONLY
    ungrounded_tokens_rejected: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        """Validate turn_seq and wire-projected canonical PG_LSN string via WalLsn.parse (0 raw str ordering)."""
        if (
            isinstance(self.turn_seq, bool)
            or not isinstance(self.turn_seq, int)
            or self.turn_seq < 0
        ):
            raise ValueError(f"GLASSBOX_INVALID_TURN_SEQ: {self.turn_seq!r}")
        if self.committed_wal_lsn is not None:
            parsed = WalLsn.parse(self.committed_wal_lsn)
            if self.committed_wal_lsn != parsed.canonical_str:
                raise ValueError(
                    f"NON_CANONICAL_GLASSBOX_WAL_LSN: {self.committed_wal_lsn!r}"
                )


__all__: tuple[str, ...] = (
    "AppliedFeedbackAttribution",
    "AttributionControlState",
    "BlindSpotProbeCode",
    "BlindSpotRadarItem",
    "BlindSpotSeverity",
    "EngineerAssistPromptCard",
    "EvidenceSourceKind",
    "FeedbackAttributionKind",
    "GLASSBOX_INLINE_OVERFLOW_TRIGGER_BYTES",
    "GLASSBOX_SQL_INLINE_HARD_CAP_BYTES",
    "PhysicsConstraintDomain",
    "PhysicsProofWitness",
    "ProseGateStatus",
    "SpatialEvidenceCitation",
    "TurnGlassboxEnvelope",
    "VerifiedBuyerCitationReceipt",
)

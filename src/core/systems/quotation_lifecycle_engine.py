"""Ring 1 Stateless Quotation Lifecycle Statechart & Bitemporal Revision Fork Engine (`Q-DS-23`, `Q-DS-24`).

Enforces `Act I (S1-S3) -> Act II (S4-S7) -> Stage S8 WORM Pivot -> Act III (S8-S10)`
plus Dual-Regime Revision Chronophysics (`IN_FLIGHT_PRE_S8` vs. `POST_S8_FORK`),
slot-bound `PremiseConstraintHash` fork invalidation, and orthogonal `CommercialQuotingArchetype`
(`0` external SDKs, `0` floats, `0` upward imports).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
import re
from types import MappingProxyType

from src.core.shared_kernel.primitives import (
    CompositeVersionVector,
    GuardrailCommitGrant,
    RatifiedConditionalHold,
)


def _next_revision_label(prior_revision_label: str, revision_prefix: str) -> str:
    """The label after `prior_revision_label`: `<prefix><n>` becomes `<prefix><n+1>`.

    A label that does not have that form is refused. Guessing `R1` for it could repeat or go
    behind a revision label that already exists.
    """
    match = re.fullmatch(
        rf"{re.escape(revision_prefix)}(\d+)",
        prior_revision_label.strip(),
        flags=re.IGNORECASE,
    )
    if match is None:
        raise ValueError(f"UNPARSEABLE_PRIOR_REVISION_LABEL:{prior_revision_label!r}")
    return f"{revision_prefix}{int(match.group(1)) + 1}"


class LifecycleStage(StrEnum):
    """Canonical 10-Stage Commercial Quoting Lifecycle."""

    S1_ENQUIRY_INGESTED = "S1_ENQUIRY_INGESTED"
    S2_CLASSIFIED_AND_TRIAGED = "S2_CLASSIFIED_AND_TRIAGED"
    S3_BUYER_RFI_HOLD = "S3_BUYER_RFI_HOLD"
    S4_TECHNICAL_SYNTHESIS_DRAFT = "S4_TECHNICAL_SYNTHESIS_DRAFT"
    S5_SOURCING_LEADTIME_RESOLVED = "S5_SOURCING_LEADTIME_RESOLVED"
    S6_VALUATION_AND_TERMS_RESOLVED = "S6_VALUATION_AND_TERMS_RESOLVED"
    S7_ENGINEER_WORKBENCH_REVIEW = "S7_ENGINEER_WORKBENCH_REVIEW"
    S8_FROZEN_PROPOSAL_ISSUED = "S8_FROZEN_PROPOSAL_ISSUED"
    S9_ADDENDUM_REVISION_FORK = "S9_ADDENDUM_REVISION_FORK"
    S10_CLOSED_WON_PO_RECONCILED = "S10_CLOSED_WON_PO_RECONCILED"


class RevisionDeltaClassification(StrEnum):
    """4-Case Addendum Delta Algebra for Stage S9."""

    EQUIVALENT_NOOP = "EQUIVALENT_NOOP"
    MONOTONIC_NARROWING = "MONOTONIC_NARROWING"
    ENVELOPE_WIDENING = "ENVELOPE_WIDENING"
    DISJOINT_SHIFT = "DISJOINT_SHIFT"


class RevisionTriggerRegime(StrEnum):
    """Orthogonal trigger regime covering initial intake, pre-S8 preemption, and post-S8 forks."""

    INITIAL_INTAKE = "INITIAL_INTAKE"
    IN_FLIGHT_PRE_S8 = "IN_FLIGHT_PRE_S8"
    POST_S8_FORK = "POST_S8_FORK"


class CommercialQuotingArchetype(StrEnum):
    """Selling-physics archetype, strictly orthogonal to Supply CorpusMorphologyArchetype (M1..M6)."""

    ARCHETYPE_A_CATALOG = "ARCHETYPE_A_CATALOG"
    ARCHETYPE_B_MODULAR_CPQ = "ARCHETYPE_B_MODULAR_CPQ"
    ARCHETYPE_C_ETO_CUSTOM = "ARCHETYPE_C_ETO_CUSTOM"
    ARCHETYPE_D_SERVICES_EPC = "ARCHETYPE_D_SERVICES_EPC"


class PinDeltaDisposition(StrEnum):
    """Deterministic Station 1B Delta_deontic action applied to existing 036 authority pins."""

    CARRY_FORWARD_ACTIVE = "CARRY_FORWARD_ACTIVE"
    MARK_STALE_REQUIRES_RECONFIRMATION = "MARK_STALE_REQUIRES_RECONFIRMATION"
    PURGE_TOMBSTONES_AND_REOPTIMIZE = "PURGE_TOMBSTONES_AND_REOPTIMIZE"
    INVALIDATE_ALL_DERIVED_AND_PINS = "INVALIDATE_ALL_DERIVED_AND_PINS"


class LifecycleTransitionError(ValueError):
    """Raised when a Harel S1-S10 transition violates a guard predicate."""


# Strict positive allowlist (P-15): rejects S1, S8, S9, and S10 fail-closed.
IN_FLIGHT_PREEMPTABLE_STAGES: frozenset[LifecycleStage] = frozenset(
    {
        LifecycleStage.S2_CLASSIFIED_AND_TRIAGED,
        LifecycleStage.S3_BUYER_RFI_HOLD,
        LifecycleStage.S4_TECHNICAL_SYNTHESIS_DRAFT,
        LifecycleStage.S5_SOURCING_LEADTIME_RESOLVED,
        LifecycleStage.S6_VALUATION_AND_TERMS_RESOLVED,
        LifecycleStage.S7_ENGINEER_WORKBENCH_REVIEW,
    }
)

# Additive HarelLifecycleStatechart.ALLOWED_TRANSITIONS edges merged so S5/S6
# in-flight preemption returns cleanly to S4_TECHNICAL_SYNTHESIS_DRAFT (preserving test_fg07).
IN_FLIGHT_PREEMPTION_TRANSITION_ADDITIONS: tuple[tuple[LifecycleStage, LifecycleStage], ...] = (
    (LifecycleStage.S5_SOURCING_LEADTIME_RESOLVED, LifecycleStage.S4_TECHNICAL_SYNTHESIS_DRAFT),
    (LifecycleStage.S6_VALUATION_AND_TERMS_RESOLVED, LifecycleStage.S4_TECHNICAL_SYNTHESIS_DRAFT),
)


def validate_in_flight_preemption(
    current_stage: LifecycleStage,
    current_preemption_epoch: int,
) -> int:
    """Exposed both at module level and as HarelLifecycleStatechart.validate_in_flight_preemption."""
    if isinstance(current_preemption_epoch, bool) or not isinstance(current_preemption_epoch, int) or current_preemption_epoch < 1:
        raise LifecycleTransitionError(
            f"Invalid preemption_epoch {current_preemption_epoch}: must be >= 1."
        )
    if current_stage not in IN_FLIGHT_PREEMPTABLE_STAGES:
        raise LifecycleTransitionError(
            f"IN_FLIGHT_PRE_S8 preemption forbidden at stage {current_stage.value}; "
            "requires S2..S7 positive allowlist (use POST_S8_FORK at S8)."
        )
    return current_preemption_epoch + 1


class HarelLifecycleStatechart:
    """Pure deterministic `< 1 ms` state machine enforcing S1-S10 transition guards."""

    ALLOWED_TRANSITIONS: Mapping[LifecycleStage, frozenset[LifecycleStage]] = MappingProxyType(
        {
            LifecycleStage.S1_ENQUIRY_INGESTED: frozenset({LifecycleStage.S2_CLASSIFIED_AND_TRIAGED}),
            LifecycleStage.S2_CLASSIFIED_AND_TRIAGED: frozenset(
                {
                    LifecycleStage.S3_BUYER_RFI_HOLD,
                    LifecycleStage.S4_TECHNICAL_SYNTHESIS_DRAFT,
                }
            ),
            LifecycleStage.S3_BUYER_RFI_HOLD: frozenset({LifecycleStage.S4_TECHNICAL_SYNTHESIS_DRAFT}),
            LifecycleStage.S4_TECHNICAL_SYNTHESIS_DRAFT: frozenset(
                {
                    LifecycleStage.S3_BUYER_RFI_HOLD,
                    LifecycleStage.S5_SOURCING_LEADTIME_RESOLVED,
                    LifecycleStage.S7_ENGINEER_WORKBENCH_REVIEW,
                }
            ),
            LifecycleStage.S5_SOURCING_LEADTIME_RESOLVED: frozenset(
                {
                    LifecycleStage.S4_TECHNICAL_SYNTHESIS_DRAFT,
                    LifecycleStage.S6_VALUATION_AND_TERMS_RESOLVED,
                }
            ),
            LifecycleStage.S6_VALUATION_AND_TERMS_RESOLVED: frozenset(
                {
                    LifecycleStage.S4_TECHNICAL_SYNTHESIS_DRAFT,
                    LifecycleStage.S7_ENGINEER_WORKBENCH_REVIEW,
                }
            ),
            LifecycleStage.S7_ENGINEER_WORKBENCH_REVIEW: frozenset(
                {
                    LifecycleStage.S3_BUYER_RFI_HOLD,
                    LifecycleStage.S4_TECHNICAL_SYNTHESIS_DRAFT,
                    LifecycleStage.S8_FROZEN_PROPOSAL_ISSUED,
                }
            ),
            LifecycleStage.S8_FROZEN_PROPOSAL_ISSUED: frozenset(
                {
                    LifecycleStage.S9_ADDENDUM_REVISION_FORK,
                    LifecycleStage.S10_CLOSED_WON_PO_RECONCILED,
                }
            ),
            LifecycleStage.S9_ADDENDUM_REVISION_FORK: frozenset(
                {
                    LifecycleStage.S4_TECHNICAL_SYNTHESIS_DRAFT,
                    LifecycleStage.S7_ENGINEER_WORKBENCH_REVIEW,
                }
            ),
            LifecycleStage.S10_CLOSED_WON_PO_RECONCILED: frozenset(),
        }
    )

    @classmethod
    def validate_in_flight_preemption(
        cls,
        current_stage: LifecycleStage,
        current_preemption_epoch: int,
    ) -> int:
        return validate_in_flight_preemption(current_stage, current_preemption_epoch)

    @classmethod
    def validate_transition(
        cls,
        current_stage: LifecycleStage,
        target_stage: LifecycleStage,
        *,
        safety_veto_passed: bool = True,
        unratified_red_holds_count: int = 0,
        notary_commit_grant: GuardrailCommitGrant | None = None,
        conditional_holds_count: int = 0,
    ) -> LifecycleStage:
        allowed = cls.ALLOWED_TRANSITIONS.get(current_stage, frozenset())
        if target_stage not in allowed:
            raise LifecycleTransitionError(
                f"Illegal Harel lifecycle transition: {current_stage.value} -> {target_stage.value}"
            )

        if target_stage == LifecycleStage.S8_FROZEN_PROPOSAL_ISSUED:
            if not safety_veto_passed:
                raise LifecycleTransitionError("Stage S8 blocked: Hard Safety Veto I_safe == 0.")
            if unratified_red_holds_count > 0:
                raise LifecycleTransitionError(
                    f"Stage S8 blocked: {unratified_red_holds_count} unratified RED holds remain."
                )
            if notary_commit_grant is None or not notary_commit_grant.ed25519_signature_hex:
                raise LifecycleTransitionError("Stage S8 blocked: Missing Beat-6 Ed25519 GuardrailCommitGrant.")

        if target_stage == LifecycleStage.S10_CLOSED_WON_PO_RECONCILED and conditional_holds_count > 0:
            raise LifecycleTransitionError(
                f"Stage S10 PO release hardware-blocked: {conditional_holds_count} open conditional holds "
                "must be resolved via Stage S9 revision fork first."
            )

        return target_stage


@dataclass(frozen=True, slots=True)
class RevisionParityDiffReceipt:
    """Explicit revision-over-revision conservation receipt preventing silent tag/header/option drift."""

    parent_revision_label: str
    child_revision_label: str
    expected_offer_header_revision_label: str
    trigger_regime: RevisionTriggerRegime
    preemption_epoch: int
    parent_tag_count: int
    child_tag_count: int
    added_tag_numbers: tuple[str, ...]
    removed_tag_numbers: tuple[str, ...]
    modified_tag_numbers: tuple[str, ...]
    non_coded_option_deltas: tuple[str, ...]
    stale_pin_ids: tuple[str, ...]
    purged_tombstone_count: int

    def __post_init__(self) -> None:
        if self.trigger_regime not in {
            RevisionTriggerRegime.IN_FLIGHT_PRE_S8,
            RevisionTriggerRegime.POST_S8_FORK,
        }:
            raise ValueError(
                f"RevisionParityDiffReceipt requires IN_FLIGHT_PRE_S8 or POST_S8_FORK, "
                f"got {self.trigger_regime.value}."
            )
        if (
            isinstance(self.preemption_epoch, bool)
            or not isinstance(self.preemption_epoch, int)
            or self.preemption_epoch < 1
        ):
            raise ValueError("REVISION_PARITY_PREEMPTION_EPOCH_MUST_BE_POSITIVE")
        for count_val in (self.parent_tag_count, self.child_tag_count, self.purged_tombstone_count):
            if isinstance(count_val, bool) or not isinstance(count_val, int) or count_val < 0:
                raise ValueError("REVISION_PARITY_NEGATIVE_COUNT_FORBIDDEN")
        if (
            self.parent_tag_count + len(self.added_tag_numbers) - len(self.removed_tag_numbers)
            != self.child_tag_count
        ):
            raise ValueError("REVISION_PARITY_TAG_COUNT_CONSERVATION_VIOLATION")
        child_norm = self.child_revision_label.strip()
        parent_norm = self.parent_revision_label.strip()
        header_norm = self.expected_offer_header_revision_label.strip()
        if not child_norm or header_norm != child_norm:
            raise ValueError("REVISION_PARITY_OFFER_HEADER_LABEL_MISMATCH")
        if self.trigger_regime is RevisionTriggerRegime.POST_S8_FORK and child_norm == parent_norm:
            raise ValueError("POST_S8_FORK_MUST_ADVANCE_REVISION_LABEL")


@dataclass(frozen=True, slots=True)
class BitemporalForkOutcome:
    new_revision_label: str
    parent_snapshot_id: str
    forked_v_live: CompositeVersionVector
    delta_classification: RevisionDeltaClassification
    retained_holds: tuple[RatifiedConditionalHold, ...]
    revoked_holds: tuple[RatifiedConditionalHold, ...]


def classify_pin_delta_disposition(
    delta_classification: RevisionDeltaClassification,
    *,
    premise_hash_matched: bool,
) -> PinDeltaDisposition:
    """Maps 4-case Delta_deontic classification + slot-bound H_premise match to deterministic pin state."""
    if delta_classification is RevisionDeltaClassification.DISJOINT_SHIFT:
        return PinDeltaDisposition.INVALIDATE_ALL_DERIVED_AND_PINS
    if delta_classification is RevisionDeltaClassification.ENVELOPE_WIDENING:
        return PinDeltaDisposition.PURGE_TOMBSTONES_AND_REOPTIMIZE
    if delta_classification is RevisionDeltaClassification.MONOTONIC_NARROWING:
        if premise_hash_matched:
            return PinDeltaDisposition.CARRY_FORWARD_ACTIVE
        return PinDeltaDisposition.MARK_STALE_REQUIRES_RECONFIRMATION
    if not premise_hash_matched:
        return PinDeltaDisposition.MARK_STALE_REQUIRES_RECONFIRMATION
    return PinDeltaDisposition.CARRY_FORWARD_ACTIVE


def fork_revision_slot_bound(
    parent_snapshot_id: str,
    prior_revision_label: str,
    prior_v_live: CompositeVersionVector,
    prior_ratified_holds: tuple[RatifiedConditionalHold, ...],
    updated_slot_premise_hashes: tuple[tuple[str, str, str], ...],
    delta_classification: RevisionDeltaClassification,
    revision_prefix: str = "R",
) -> BitemporalForkOutcome:
    """Additive @classmethod on ValidityGatedBitemporalFork keyed by (cluster_id, slot_id).

    Eliminates multi-slot collisions in legacy cluster_id-only fork_revision() while keeping
    legacy fork_revision() intact under LEASE-FORK-REVISION-LEGACY-CLUSTER-DICT.
    """
    slot_hash_lookup: dict[tuple[str, str], str] = {}
    for cluster_id, slot_id, digest_hex in updated_slot_premise_hashes:
        key = (cluster_id.strip(), slot_id.strip().upper())
        if not key[0] or not key[1]:
            raise ValueError("SLOT_BOUND_FORK_KEY_REQUIRED")
        if key in slot_hash_lookup:
            raise ValueError(f"DUPLICATE_SLOT_PREMISE_HASH_KEY:{key[0]}:{key[1]}")
        slot_hash_lookup[key] = digest_hex.strip().lower()

    new_rev_label = _next_revision_label(prior_revision_label, revision_prefix)

    retained: list[RatifiedConditionalHold] = []
    revoked: list[RatifiedConditionalHold] = []
    for hold in prior_ratified_holds:
        key = (hold.cluster_id.strip(), hold.slot_id.strip().upper())
        current_hash = slot_hash_lookup.get(key)
        premise_matched = (
            current_hash is not None
            and current_hash == hold.premise_constraint_hash.strip().lower()
        )
        disposition = classify_pin_delta_disposition(
            delta_classification,
            premise_hash_matched=premise_matched,
        )
        if disposition is PinDeltaDisposition.CARRY_FORWARD_ACTIVE:
            retained.append(hold)
        else:
            revoked.append(hold)

    forked_v = prior_v_live.bump_slot("v_intake")
    return BitemporalForkOutcome(
        new_revision_label=new_rev_label,
        parent_snapshot_id=parent_snapshot_id,
        forked_v_live=forked_v,
        delta_classification=delta_classification,
        retained_holds=tuple(retained),
        revoked_holds=tuple(revoked),
    )


class ValidityGatedBitemporalFork:
    """Stage S9 O(1) structural-sharing revision fork with `H_premise` invalidation."""

    HOLD_PRESERVING_DELTAS: frozenset[RevisionDeltaClassification] = frozenset(
        {
            RevisionDeltaClassification.EQUIVALENT_NOOP,
            RevisionDeltaClassification.MONOTONIC_NARROWING,
        }
    )

    @classmethod
    def fork_revision_slot_bound(
        cls,
        parent_snapshot_id: str,
        prior_revision_label: str,
        prior_v_live: CompositeVersionVector,
        prior_ratified_holds: tuple[RatifiedConditionalHold, ...],
        updated_slot_premise_hashes: tuple[tuple[str, str, str], ...],
        delta_classification: RevisionDeltaClassification,
        revision_prefix: str = "R",
    ) -> BitemporalForkOutcome:
        return fork_revision_slot_bound(
            parent_snapshot_id=parent_snapshot_id,
            prior_revision_label=prior_revision_label,
            prior_v_live=prior_v_live,
            prior_ratified_holds=prior_ratified_holds,
            updated_slot_premise_hashes=updated_slot_premise_hashes,
            delta_classification=delta_classification,
            revision_prefix=revision_prefix,
        )

    @classmethod
    def fork_revision(
        cls,
        parent_snapshot_id: str,
        prior_revision_label: str,
        prior_v_live: CompositeVersionVector,
        prior_ratified_holds: tuple[RatifiedConditionalHold, ...],
        updated_cluster_premise_hashes: dict[str, str],
        delta_classification: RevisionDeltaClassification,
        revision_prefix: str = "R",
    ) -> BitemporalForkOutcome:
        new_rev_label = _next_revision_label(prior_revision_label, revision_prefix)

        retained: list[RatifiedConditionalHold] = []
        revoked: list[RatifiedConditionalHold] = []
        for hold in prior_ratified_holds:
            current_hash = updated_cluster_premise_hashes.get(hold.cluster_id)
            if (
                current_hash is not None
                and current_hash == hold.premise_constraint_hash
                and delta_classification in cls.HOLD_PRESERVING_DELTAS
            ):
                retained.append(hold)
            else:
                revoked.append(hold)

        forked_v = prior_v_live.bump_slot("v_intake")
        return BitemporalForkOutcome(
            new_revision_label=new_rev_label,
            parent_snapshot_id=parent_snapshot_id,
            forked_v_live=forked_v,
            delta_classification=delta_classification,
            retained_holds=tuple(retained),
            revoked_holds=tuple(revoked),
        )


QuotationLifecycleStage = LifecycleStage
QuotationLifecycleStateMachine = HarelLifecycleStatechart
RevisionBranchingEngine = ValidityGatedBitemporalFork
RevisionForkEngine = ValidityGatedBitemporalFork

__all__: tuple[str, ...] = (
    "BitemporalForkOutcome",
    "CommercialQuotingArchetype",
    "HarelLifecycleStatechart",
    "IN_FLIGHT_PREEMPTABLE_STAGES",
    "IN_FLIGHT_PREEMPTION_TRANSITION_ADDITIONS",
    "LifecycleStage",
    "LifecycleTransitionError",
    "PinDeltaDisposition",
    "QuotationLifecycleStage",
    "QuotationLifecycleStateMachine",
    "RevisionBranchingEngine",
    "RevisionDeltaClassification",
    "RevisionForkEngine",
    "RevisionParityDiffReceipt",
    "RevisionTriggerRegime",
    "ValidityGatedBitemporalFork",
    "classify_pin_delta_disposition",
    "fork_revision_slot_bound",
    "validate_in_flight_preemption",
)

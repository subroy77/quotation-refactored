"""Pure Core Canary Causal Attribution & Spec-Evolution Classifier (`src/core/domain/supply_canary_causal_attribution.py` — Q-SS-29).

Coordinates (`RULE-03`):
- [Row 4: System of Analysis + Row 5: System of Compliance x Col 1: In-Engine Pure Symbolic Core]
- Is It a Sidecar?: NO (`0` SDKs, `0` floats, `0` tenant/domain strings; pure semantic equivalence `Phi(y)` & narrow `tau_m(x)` classifier).
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
import re


class CanaryDiffBucket(StrEnum):
    """Three-bucket partition of candidate-vs-baseline Canary evaluation transitions (`Q-SS-29 § 2`)."""

    BENIGN_EQUIVALENT_REORDER = "BENIGN_EQUIVALENT_REORDER"
    EXPLAINED_INTENTIONAL_EVOLUTION = "EXPLAINED_INTENTIONAL_EVOLUTION"
    UNEXPLAINED_COLLATERAL_REGRESSION = "UNEXPLAINED_COLLATERAL_REGRESSION"


class CausalTriggerKind(StrEnum):
    """Declared supply-side mutation species capable of justifying a narrow `tau_m(x)` delta."""

    STEWARD_DRG_OVERLAY = "STEWARD_DRG_OVERLAY"
    SAFETY_ENVELOPE_WIDENING_OR_DIVISOR = "SAFETY_ENVELOPE_WIDENING_OR_DIVISOR"
    MORPHOLOGY_REBASE_SHIFT = "MORPHOLOGY_REBASE_SHIFT"
    PRECEDENT_DIALECT_PROMOTION = "PRECEDENT_DIALECT_PROMOTION"
    HOUSE_TIEBREAKER_REORDER = "HOUSE_TIEBREAKER_REORDER"
    OBSOLESCENCE_SUPERSESSION_REDIRECT = "OBSOLESCENCE_SUPERSESSION_REDIRECT"


_WS_RE = re.compile(r"\s+")


def _norm_token(val: str) -> str:
    return _WS_RE.sub(" ", val.strip()).upper()


@dataclass(frozen=True, slots=True)
class SemanticInstrumentEquivalenceVector:
    """Formatting-invariant semantic projection `Phi(y)` of a solved technical instrument line (`Q-SS-29 § 2.1`)."""

    family_code: str
    resolved_slot_assignments: tuple[tuple[str, str], ...]
    derived_dimensions_mm: tuple[tuple[str, Decimal], ...] = ()
    coupled_companion_families: tuple[str, ...] = ()
    wetted_material_roles: tuple[tuple[str, str], ...] = ()
    safety_and_statutory_flags: tuple[str, ...] = ()
    abstention_or_escape_state: str = "NOMINAL_EXACT"

    def canonical_semantic_tuple(self) -> tuple[object, ...]:
        """Canonicalizes order-independent tuples and normalizes Decimal precision so benign prose/delimiter shifts compare equal."""
        norm_slots = tuple(
            sorted((_norm_token(k), _norm_token(v)) for k, v in self.resolved_slot_assignments)
        )
        norm_dims = tuple(
            sorted((_norm_token(k), v.normalize()) for k, v in self.derived_dimensions_mm)
        )
        norm_peers = tuple(sorted(_norm_token(p) for p in self.coupled_companion_families))
        norm_roles = tuple(
            sorted((_norm_token(r), _norm_token(m)) for r, m in self.wetted_material_roles)
        )
        norm_flags = tuple(sorted(_norm_token(f) for f in self.safety_and_statutory_flags))
        return (
            _norm_token(self.family_code),
            norm_slots,
            norm_dims,
            norm_peers,
            norm_roles,
            norm_flags,
            _norm_token(self.abstention_or_escape_state),
        )


@dataclass(frozen=True, slots=True)
class DeclaredCausalPredicate:
    """Narrowly scoped causal footprint `tau_m(x)` emitted by a Steward or Safety Approver change (`Q-SS-29 § 2.2`)."""

    predicate_id: str
    trigger_kind: CausalTriggerKind
    signed_pin_id: str
    target_family_codes: frozenset[str]
    affected_slot_ids: frozenset[str] = frozenset()
    expected_old_tokens: frozenset[str] = frozenset()
    expected_new_tokens: frozenset[str] = frozenset()
    allows_family_redirect_to: frozenset[str] = frozenset()
    allows_abstention_transition: bool = False
    is_tenant_wide_wildcard: bool = False

    def __post_init__(self) -> None:
        if self.is_tenant_wide_wildcard:
            raise ValueError(
                f"CAUSAL_WILDCARD_FORBIDDEN: Predicate '{self.predicate_id}' attempted tenant-wide wildcard attribution!"
            )
        cleaned_families = frozenset(
            _norm_token(f) for f in self.target_family_codes if _norm_token(f) and _norm_token(f) != "*"
        )
        if not cleaned_families:
            raise ValueError(
                f"CAUSAL_TARGET_EMPTY: Predicate '{self.predicate_id}' must bind >= 1 explicit target family code!"
            )
        if not self.signed_pin_id.strip():
            raise ValueError(
                f"CAUSAL_UNSIGNED_PREDICATE: Predicate '{self.predicate_id}' must cite a signed governance pin!"
            )
        object.__setattr__(self, "target_family_codes", cleaned_families)
        object.__setattr__(
            self,
            "affected_slot_ids",
            frozenset(_norm_token(s) for s in self.affected_slot_ids if _norm_token(s)),
        )
        object.__setattr__(
            self,
            "expected_old_tokens",
            frozenset(_norm_token(t) for t in self.expected_old_tokens if _norm_token(t)),
        )
        object.__setattr__(
            self,
            "expected_new_tokens",
            frozenset(_norm_token(t) for t in self.expected_new_tokens if _norm_token(t)),
        )
        object.__setattr__(
            self,
            "allows_family_redirect_to",
            frozenset(_norm_token(f) for f in self.allows_family_redirect_to if _norm_token(f)),
        )


@dataclass(frozen=True, slots=True)
class CanaryItemCausalTrace:
    """Single-tag transition verdict (materialized externally ONLY for `DEV_55`, never `BLIND_HOLDOUT_30`)."""

    item_key: str
    bucket: CanaryDiffBucket
    matched_predicate_ids: tuple[str, ...]
    changed_slot_ids: tuple[str, ...]
    family_changed: bool
    candidate_introduced_safety_violation: bool


@dataclass(frozen=True, slots=True)
class CanaryCausalVaultReceipt:
    """Airlocked Canary summary combining full `DEV_55` item traces with scalar-only `BLIND_HOLDOUT_30` bucket counts (`Q-SS-29 § 3`)."""

    baseline_epoch_sha256: str
    candidate_epoch_sha256: str
    dev55_benign_equivalent_count: int
    dev55_explained_count: int
    dev55_unexplained_regression_count: int
    holdout30_benign_equivalent_count: int
    holdout30_explained_count: int
    holdout30_unexplained_regression_count: int
    holdout30_safety_violation_count: int
    holdout30_raw_score_delta_bps: int
    promotion_eligible_standard: bool
    requires_dual_lane2_spec_evolution_override: bool
    dev55_item_traces: tuple[CanaryItemCausalTrace, ...]


def classify_single_tag_epoch_transition(
    *,
    item_key: str,
    baseline_vec: SemanticInstrumentEquivalenceVector,
    candidate_vec: SemanticInstrumentEquivalenceVector,
    declared_predicates: tuple[DeclaredCausalPredicate, ...],
    candidate_introduced_safety_violation: bool = False,
) -> CanaryItemCausalTrace:
    """Classifies `(y_base, y_cand)` via `Phi(y)` equivalence and narrow `tau_m(x)` causal footprint matching."""
    if candidate_introduced_safety_violation:
        return CanaryItemCausalTrace(
            item_key=item_key,
            bucket=CanaryDiffBucket.UNEXPLAINED_COLLATERAL_REGRESSION,
            matched_predicate_ids=(),
            changed_slot_ids=(),
            family_changed=_norm_token(baseline_vec.family_code) != _norm_token(candidate_vec.family_code),
            candidate_introduced_safety_violation=True,
        )

    if baseline_vec.canonical_semantic_tuple() == candidate_vec.canonical_semantic_tuple():
        return CanaryItemCausalTrace(
            item_key=item_key,
            bucket=CanaryDiffBucket.BENIGN_EQUIVALENT_REORDER,
            matched_predicate_ids=(),
            changed_slot_ids=(),
            family_changed=False,
            candidate_introduced_safety_violation=False,
        )

    base_fam = _norm_token(baseline_vec.family_code)
    cand_fam = _norm_token(candidate_vec.family_code)
    family_changed = base_fam != cand_fam

    base_slots = {_norm_token(k): _norm_token(v) for k, v in baseline_vec.resolved_slot_assignments}
    cand_slots = {_norm_token(k): _norm_token(v) for k, v in candidate_vec.resolved_slot_assignments}
    all_slot_keys = sorted(set(base_slots) | set(cand_slots))
    changed_slots = tuple(k for k in all_slot_keys if base_slots.get(k) != cand_slots.get(k))
    abstention_changed = _norm_token(baseline_vec.abstention_or_escape_state) != _norm_token(
        candidate_vec.abstention_or_escape_state
    )

    # Every changed dimension must be covered by >= 1 narrow DeclaredCausalPredicate on `base_fam`
    covering_pred_ids: list[str] = []
    family_covered = not family_changed
    abstention_covered = not abstention_changed
    uncovered_slots = set(changed_slots)

    for pred in declared_predicates:
        if base_fam not in pred.target_family_codes:
            continue
        pred_matched_any = False
        if family_changed and cand_fam in pred.allows_family_redirect_to:
            family_covered = True
            pred_matched_any = True
        if abstention_changed and pred.allows_abstention_transition:
            abstention_covered = True
            pred_matched_any = True

        for slot_id in list(uncovered_slots):
            if pred.affected_slot_ids and slot_id not in pred.affected_slot_ids:
                continue
            old_tok = base_slots.get(slot_id, "")
            new_tok = cand_slots.get(slot_id, "")
            old_ok = (not pred.expected_old_tokens) or (old_tok in pred.expected_old_tokens)
            new_ok = (not pred.expected_new_tokens) or (new_tok in pred.expected_new_tokens)
            if old_ok and new_ok:
                uncovered_slots.discard(slot_id)
                pred_matched_any = True

        # Non-slot derived-dimension or material-role shift under an explicit family-scoped safety/tiebreaker pin
        if (
            not family_changed
            and not changed_slots
            and not abstention_changed
            and not pred.affected_slot_ids
        ):
            pred_matched_any = True

        if pred_matched_any:
            covering_pred_ids.append(pred.predicate_id)

    fully_explained = (
        family_covered
        and abstention_covered
        and len(uncovered_slots) == 0
        and len(covering_pred_ids) > 0
    )
    bucket = (
        CanaryDiffBucket.EXPLAINED_INTENTIONAL_EVOLUTION
        if fully_explained
        else CanaryDiffBucket.UNEXPLAINED_COLLATERAL_REGRESSION
    )
    return CanaryItemCausalTrace(
        item_key=item_key,
        bucket=bucket,
        matched_predicate_ids=tuple(sorted(set(covering_pred_ids))),
        changed_slot_ids=changed_slots,
        family_changed=family_changed,
        candidate_introduced_safety_violation=False,
    )


def build_canary_causal_vault_receipt(
    *,
    baseline_epoch_sha256: str,
    candidate_epoch_sha256: str,
    dev55_traces: tuple[CanaryItemCausalTrace, ...],
    holdout30_Internal_traces_masked: tuple[CanaryItemCausalTrace, ...],
    holdout30_raw_score_delta_bps: int,
    spec_evolution_dual_lane2_approved: bool = False,
) -> CanaryCausalVaultReceipt:
    """Aggregates `DEV_55` traces + masked scalar `BLIND_HOLDOUT_30` bucket counts (`0` holdout item keys leaked!)."""
    d_benign = sum(1 for t in dev55_traces if t.bucket == CanaryDiffBucket.BENIGN_EQUIVALENT_REORDER)
    d_expl = sum(1 for t in dev55_traces if t.bucket == CanaryDiffBucket.EXPLAINED_INTENTIONAL_EVOLUTION)
    d_unexpl = sum(1 for t in dev55_traces if t.bucket == CanaryDiffBucket.UNEXPLAINED_COLLATERAL_REGRESSION)

    h_benign = sum(
        1 for t in holdout30_Internal_traces_masked if t.bucket == CanaryDiffBucket.BENIGN_EQUIVALENT_REORDER
    )
    h_expl = sum(
        1 for t in holdout30_Internal_traces_masked if t.bucket == CanaryDiffBucket.EXPLAINED_INTENTIONAL_EVOLUTION
    )
    h_unexpl = sum(
        1
        for t in holdout30_Internal_traces_masked
        if t.bucket == CanaryDiffBucket.UNEXPLAINED_COLLATERAL_REGRESSION
    )
    h_safety = sum(1 for t in holdout30_Internal_traces_masked if t.candidate_introduced_safety_violation)

    zero_unexplained_or_safety = (d_unexpl == 0) and (h_unexpl == 0) and (h_safety == 0)
    needs_spec_evolution_override = (
        zero_unexplained_or_safety and holdout30_raw_score_delta_bps < 0 and (h_expl > 0 or d_expl > 0)
    )
    eligible = zero_unexplained_or_safety and (
        holdout30_raw_score_delta_bps >= 0
        or (needs_spec_evolution_override and spec_evolution_dual_lane2_approved)
    )

    return CanaryCausalVaultReceipt(
        baseline_epoch_sha256=baseline_epoch_sha256,
        candidate_epoch_sha256=candidate_epoch_sha256,
        dev55_benign_equivalent_count=d_benign,
        dev55_explained_count=d_expl,
        dev55_unexplained_regression_count=d_unexpl,
        holdout30_benign_equivalent_count=h_benign,
        holdout30_explained_count=h_expl,
        holdout30_unexplained_regression_count=h_unexpl,
        holdout30_safety_violation_count=h_safety,
        holdout30_raw_score_delta_bps=holdout30_raw_score_delta_bps,
        promotion_eligible_standard=eligible,
        requires_dual_lane2_spec_evolution_override=needs_spec_evolution_override,
        dev55_item_traces=dev55_traces,
    )

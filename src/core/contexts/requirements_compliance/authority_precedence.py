"""Ring 2 Bounded Context: Six-Tier Authority Precedence Lattice & Tarjan UNSAT_CORE (`Q-DS-07`).

Pure Python 3.12 deterministic precedence resolver (`T1 < T2 < T3A < T3B_REF < T4 < T5`,
unverified verbal assertions ranked strictly below `T5`) with Tarjan SCC conflict extraction
(`0` SDKs, `0` floats, `0` `math`, `0` `Any`, `0` ambient clock, `0` lateral context imports).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from uuid import NAMESPACE_URL, UUID, uuid5

from src.core.shared_kernel.compliance_precedence_contracts import (
    AuthoritySupersessionReceipt,
    AuthorityTier,
    ConflictResolutionDecision,
    PrecedenceConflictAssistCard,
)

_VERBAL_UNVERIFIED_RANK: int = int(AuthorityTier.T5_INDUSTRY_BASELINE_CODE) + 1
_EPOCH_FLOOR_UTC: datetime = datetime(1970, 1, 1, tzinfo=timezone.utc)


def _require_tz_aware(field_name: str, dt: datetime) -> None:
    if not isinstance(dt, datetime) or dt.tzinfo is None or dt.utcoffset() is None:
        raise ValueError(f"NAIVE_DATETIME_FORBIDDEN:{field_name}")


@dataclass(frozen=True, slots=True)
class AuthorityClauseAssertion:
    """Single extracted specification assertion anchored to a clause reference and authority tier."""

    clause_ref: str
    attribute_key: str
    canonical_value: str
    authority_tier: AuthorityTier
    is_verbal_unverified: bool = False
    revision_seq: int = 0
    message_timestamp_utc: datetime | None = None
    numeric_min: Decimal | None = None
    numeric_max: Decimal | None = None
    contradicts_clause_refs: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not self.clause_ref.strip():
            raise ValueError("AUTHORITY_CLAUSE_REF_REQUIRED")
        if not self.attribute_key.strip():
            raise ValueError("AUTHORITY_ATTRIBUTE_KEY_REQUIRED")
        if isinstance(self.revision_seq, bool) or not isinstance(self.revision_seq, int) or self.revision_seq < 0:
            raise ValueError("AUTHORITY_REVISION_SEQ_INVALID")
        if self.message_timestamp_utc is not None:
            _require_tz_aware("message_timestamp_utc", self.message_timestamp_utc)
        for label, bound in (("numeric_min", self.numeric_min), ("numeric_max", self.numeric_max)):
            if bound is not None and (not isinstance(bound, Decimal) or not bound.is_finite()):
                raise ValueError(f"AUTHORITY_NON_FINITE_DECIMAL:{label}")
        if (
            self.numeric_min is not None
            and self.numeric_max is not None
            and self.numeric_min > self.numeric_max
        ):
            raise ValueError("AUTHORITY_NUMERIC_BOUNDS_INVERTED")


@dataclass(frozen=True, slots=True)
class AuthorityPrecedenceResolution:
    """Deterministic output of six-tier precedence resolution for a set of clause assertions."""

    winning_assertions: tuple[AuthorityClauseAssertion, ...]
    supersession_receipts: tuple[AuthoritySupersessionReceipt, ...]
    conflict_cards: tuple[PrecedenceConflictAssistCard, ...]
    has_unresolved_conflicts: bool


def find_strongly_connected_components_tarjan(
    nodes: tuple[str, ...],
    edges: tuple[tuple[str, str], ...],
) -> tuple[tuple[str, ...], ...]:
    """Deterministic pure-Python Tarjan strongly connected components algorithm."""
    node_set: set[str] = set(nodes)
    adjacency: dict[str, list[str]] = {n: [] for n in sorted(node_set)}
    for src, dst in edges:
        if src in node_set and dst in node_set:
            adjacency[src].append(dst)
    for src in adjacency:
        adjacency[src] = sorted(set(adjacency[src]))

    index_counter = 0
    indices: dict[str, int] = {}
    lowlink: dict[str, int] = {}
    stack: list[str] = []
    on_stack: set[str] = set()
    components: list[tuple[str, ...]] = []

    def strongconnect(node: str) -> None:
        nonlocal index_counter
        indices[node] = index_counter
        lowlink[node] = index_counter
        index_counter += 1
        stack.append(node)
        on_stack.add(node)

        for neighbor in adjacency[node]:
            if neighbor not in indices:
                strongconnect(neighbor)
                lowlink[node] = min(lowlink[node], lowlink[neighbor])
            elif neighbor in on_stack:
                lowlink[node] = min(lowlink[node], indices[neighbor])

        if lowlink[node] == indices[node]:
            scc: list[str] = []
            while True:
                popped = stack.pop()
                on_stack.remove(popped)
                scc.append(popped)
                if popped == node:
                    break
            components.append(tuple(sorted(scc)))

    for node in sorted(node_set):
        if node not in indices:
            strongconnect(node)

    return tuple(sorted(components))


def _effective_authority_rank(assertion: AuthorityClauseAssertion) -> int:
    if assertion.is_verbal_unverified:
        return _VERBAL_UNVERIFIED_RANK
    return int(assertion.authority_tier)


def _deterministic_uuid(seed: str) -> UUID:
    return uuid5(NAMESPACE_URL, seed)


def _has_disjoint_numeric_intervals(assertions: list[AuthorityClauseAssertion]) -> bool:
    mins = [a.numeric_min for a in assertions if a.numeric_min is not None]
    maxs = [a.numeric_max for a in assertions if a.numeric_max is not None]
    if not mins or not maxs:
        return False
    return max(mins) > min(maxs)


def _compute_numeric_meet_summary(assertions: list[AuthorityClauseAssertion]) -> str | None:
    mins = [a.numeric_min for a in assertions if a.numeric_min is not None]
    maxs = [a.numeric_max for a in assertions if a.numeric_max is not None]
    if not mins and not maxs:
        return None
    meet_lo = max(mins) if mins else None
    meet_hi = min(maxs) if maxs else None
    if meet_lo is not None and meet_hi is not None and meet_lo > meet_hi:
        return f"DISJOINT_NUMERIC_INTERVALS:[min_required={meet_lo} > max_allowed={meet_hi}]"
    return f"NUMERIC_MEET:[{meet_lo if meet_lo is not None else '-INF'}, {meet_hi if meet_hi is not None else '+INF'}]"


def resolve_authority_precedence(
    *,
    assertions: tuple[AuthorityClauseAssertion, ...],
    prior_resolutions: tuple[ConflictResolutionDecision, ...] = (),
    evaluated_at_utc: datetime,
) -> AuthorityPrecedenceResolution:
    """Resolve clause assertions across the 6-tier precedence lattice with Tarjan UNSAT_CORE."""
    _require_tz_aware("evaluated_at_utc", evaluated_at_utc)

    grouped: dict[str, list[AuthorityClauseAssertion]] = {}
    for item in assertions:
        grouped.setdefault(item.attribute_key, []).append(item)

    resolutions_by_conflict_id = {r.conflict_id: r for r in prior_resolutions}
    winning: list[AuthorityClauseAssertion] = []
    receipts: list[AuthoritySupersessionReceipt] = []
    conflict_cards: list[PrecedenceConflictAssistCard] = []

    for attr_key in sorted(grouped):
        group = sorted(grouped[attr_key], key=lambda a: (_effective_authority_rank(a), a.clause_ref))
        best_rank = min(_effective_authority_rank(a) for a in group)
        top_tier = [a for a in group if _effective_authority_rank(a) == best_rank]
        lower_tiers = [a for a in group if _effective_authority_rank(a) > best_rank]

        superseded_same_tier: list[tuple[AuthorityClauseAssertion, str]] = []

        # Chronological supersession strictly within T1 by (revision_seq, message_timestamp_utc).
        if best_rank == int(AuthorityTier.T1_BUYER_RFI_OR_ADDENDUM) and len(top_tier) > 1:
            def _t1_chrono_key(a: AuthorityClauseAssertion) -> tuple[int, datetime]:
                return (a.revision_seq, a.message_timestamp_utc or _EPOCH_FLOOR_UTC)

            latest_key = max(_t1_chrono_key(a) for a in top_tier)
            latest_t1 = [a for a in top_tier if _t1_chrono_key(a) == latest_key]
            older_t1 = [a for a in top_tier if _t1_chrono_key(a) < latest_key]
            for older in older_t1:
                superseded_same_tier.append((older, "T1_CHRONOLOGICAL_REVISION_SUPERSESSION"))
            top_tier = latest_t1

        # Build same-tier contradiction graph for Tarjan SCC extraction.
        top_by_ref = {a.clause_ref: a for a in top_tier}
        top_nodes = tuple(sorted(top_by_ref))
        edges: list[tuple[str, str]] = []
        disjoint_numeric = _has_disjoint_numeric_intervals(top_tier)

        for idx, left in enumerate(top_tier):
            for explicit_target in left.contradicts_clause_refs:
                if explicit_target in top_by_ref and explicit_target != left.clause_ref:
                    edges.append((left.clause_ref, explicit_target))
            for right in top_tier[idx + 1 :]:
                values_conflict = (
                    left.canonical_value.strip().upper() != right.canonical_value.strip().upper()
                )
                pair_disjoint = _has_disjoint_numeric_intervals([left, right])
                if values_conflict or pair_disjoint or disjoint_numeric:
                    edges.append((left.clause_ref, right.clause_ref))
                    edges.append((right.clause_ref, left.clause_ref))

        sccs = find_strongly_connected_components_tarjan(top_nodes, tuple(edges))
        conflict_sccs = [scc for scc in sccs if len(scc) >= 2]

        winner: AuthorityClauseAssertion | None = None
        if conflict_sccs:
            core_refs = conflict_sccs[0]
            core_assertions = [top_by_ref[ref] for ref in core_refs]
            tier = core_assertions[0].authority_tier
            conflict_id = _deterministic_uuid(
                f"precedence-conflict:{attr_key}:{int(tier)}:{'|'.join(core_refs)}"
            )
            # Only a decision recorded for this exact conflict applies. A decision for another
            # attribute that happens to name the same clause must not settle this one.
            matched_resolution = resolutions_by_conflict_id.get(conflict_id)

            if matched_resolution is not None and matched_resolution.selected_clause_ref in top_by_ref:
                winner = top_by_ref[matched_resolution.selected_clause_ref]
                for other in top_tier:
                    if other.clause_ref != winner.clause_ref:
                        superseded_same_tier.append((other, "ENGINEER_CONFLICT_RESOLUTION"))
            else:
                conflict_cards.append(
                    PrecedenceConflictAssistCard(
                        conflict_id=conflict_id,
                        attribute_key=attr_key,
                        authority_tier=tier,
                        unsat_core_clause_refs=core_refs,
                        recommended_strictest_meet_summary=_compute_numeric_meet_summary(core_assertions),
                        numeric_bounds_decimal=tuple(
                            (a.clause_ref, a.numeric_min, a.numeric_max) for a in core_assertions
                        ),
                        requires_engineer_pick=True,
                    )
                )
        else:
            winner = top_tier[0]

        if winner is not None:
            winning.append(winner)
            for superseded, waiver_code in superseded_same_tier:
                receipts.append(
                    AuthoritySupersessionReceipt(
                        receipt_id=_deterministic_uuid(
                            f"supersession:{attr_key}:{winner.clause_ref}:{superseded.clause_ref}:{waiver_code}"
                        ),
                        attribute_key=attr_key,
                        winning_tier=winner.authority_tier,
                        superseded_tier=superseded.authority_tier,
                        winning_clause_ref=winner.clause_ref,
                        superseded_clause_ref=superseded.clause_ref,
                        waiver_code=waiver_code,
                        winning_value_canonical=winner.canonical_value,
                        superseded_value_canonical=superseded.canonical_value,
                        created_at_utc=evaluated_at_utc,
                    )
                )
            for lower in lower_tiers:
                waiver = (
                    "VERBAL_ASSERTION_SUPERSEDED_BY_SIGNED_TIER"
                    if lower.is_verbal_unverified
                    else "BINDING_PRECEDENCE_ASSUMPTION_WAIVER"
                )
                receipts.append(
                    AuthoritySupersessionReceipt(
                        receipt_id=_deterministic_uuid(
                            f"supersession:{attr_key}:{winner.clause_ref}:{lower.clause_ref}:{waiver}"
                        ),
                        attribute_key=attr_key,
                        winning_tier=winner.authority_tier,
                        superseded_tier=lower.authority_tier,
                        winning_clause_ref=winner.clause_ref,
                        superseded_clause_ref=lower.clause_ref,
                        waiver_code=waiver,
                        winning_value_canonical=winner.canonical_value,
                        superseded_value_canonical=lower.canonical_value,
                        created_at_utc=evaluated_at_utc,
                    )
                )

    return AuthorityPrecedenceResolution(
        winning_assertions=tuple(winning),
        supersession_receipts=tuple(receipts),
        conflict_cards=tuple(conflict_cards),
        has_unresolved_conflicts=len(conflict_cards) > 0,
    )


__all__: tuple[str, ...] = (
    "AuthorityClauseAssertion",
    "AuthorityPrecedenceResolution",
    "find_strongly_connected_components_tarjan",
    "resolve_authority_precedence",
)

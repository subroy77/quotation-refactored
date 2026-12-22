"""Pure Core Bitemporal Epoch Cutover, Hybrid Commit Fence & `120d` Recall Radar (`Q-SS-30` / `Q-DS-10` / `Q-DS-49`).

Coordinates (`RULE-03`):
- [Row 3: System of State & Flow + Row 5: System of Compliance x Col 1: Ring-1 Pure Symbolic Systems Engine]
- Is It a Sidecar?: NO (`0` SDKs, `0` floats, `0` math, `0` Any, `0` upward imports; `< 2 ms` commit fence + line-scoped preemption).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from src.core.shared_kernel.epoch_dependency_pin import (
    FamilyLeafDependencyDigest,
    InFlightQuoteCutoverMode,
    QuoteCommitTransitionKind,
)
from src.core.shared_kernel.override_and_epoch_governance import (
    EpochCutoverImpactTier as EpochCutoverImpactTier,
    QuoteTransitionAction as QuoteTransitionAction,
)

RECALL_RADAR_OPEN_VALIDITY_DAYS: int = 120

_IMPACT_SEVERITY_RANK: dict[EpochCutoverImpactTier, int] = {
    EpochCutoverImpactTier.TIER_1_ADDITIVE_BACKWARD_COMPATIBLE: 1,
    EpochCutoverImpactTier.TIER_2_COMMERCIAL_OR_GRAMMAR_DEPRECATION: 2,
    EpochCutoverImpactTier.TIER_3_MANDATORY_SAFETY_RECALL: 3,
}

_TIER_TO_SQL_CUTOVER_MODE: dict[EpochCutoverImpactTier, InFlightQuoteCutoverMode] = {
    EpochCutoverImpactTier.TIER_1_ADDITIVE_BACKWARD_COMPATIBLE: InFlightQuoteCutoverMode.BENIGN_ROUTINE_PIN_PRESERVING,
    EpochCutoverImpactTier.TIER_2_COMMERCIAL_OR_GRAMMAR_DEPRECATION: (
        InFlightQuoteCutoverMode.SUPPLY_DISCONTINUED_TRANSITION_WARN
    ),
    EpochCutoverImpactTier.TIER_3_MANDATORY_SAFETY_RECALL: InFlightQuoteCutoverMode.SAFETY_OR_STATUTORY_RECALL_PREEMPT,
}

_SQL_CUTOVER_MODE_TO_TIER: dict[InFlightQuoteCutoverMode, EpochCutoverImpactTier] = {
    mode: tier for tier, mode in _TIER_TO_SQL_CUTOVER_MODE.items()
}


@dataclass(frozen=True, slots=True)
class QuoteLineActiveEpochCheck:
    """Line-item descriptor evaluated against active safety recalls and commercial deprecations (`Q-SS-30 § 2.3`)."""

    line_number: int
    tag_number: str
    family_code: str
    selected_option_tokens: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class QuoteLineEpochDisposition:
    """Line-level outcome preserving untouched sibling lines (`Tag #17` blocked, `Tags #1..16, #18..60` intact!)."""

    line_number: int
    tag_number: str
    action: QuoteTransitionAction
    badge_code: str | None
    remedy_hint: str | None


@dataclass(frozen=True, slots=True)
class QuoteCommitEpochFenceVerdict:
    """`< 2 ms` `Stage S8`/`S9`/`S10` commit fence verdict (`Q-SS-30 § 3.1` + `Q-DS-10 § 4.2`)."""

    export_commit_allowed: bool
    fast_path_seq_matched: bool
    blocked_line_numbers: tuple[int, ...]
    warning_line_numbers: tuple[int, ...]
    line_dispositions: tuple[QuoteLineEpochDisposition, ...]
    http_error_code: str | None = None


def impact_tier_to_sql_cutover_mode(tier: EpochCutoverImpactTier) -> InFlightQuoteCutoverMode:
    """Bijective `ADV-SS-05` projection from Python `EpochCutoverImpactTier` to SQL `InFlightQuoteCutoverMode`."""
    return _TIER_TO_SQL_CUTOVER_MODE[tier]


def sql_cutover_mode_to_impact_tier(mode: InFlightQuoteCutoverMode) -> EpochCutoverImpactTier:
    """Bijective `ADV-SS-05` inverse projection from SQL `InFlightQuoteCutoverMode` to `EpochCutoverImpactTier`."""
    return _SQL_CUTOVER_MODE_TO_TIER[mode]


def resolve_non_downgradable_cutover_tier(
    *,
    compiler_detected_tier: EpochCutoverImpactTier,
    human_requested_tier: EpochCutoverImpactTier | None = None,
) -> EpochCutoverImpactTier:
    """Monotone join: humans may escalate (`Tier 1 -> Tier 3`), NEVER downgrade compiler-detected `Tier 2` or `Tier 3` (`Q-SS-30 § 2.2`)."""
    if human_requested_tier is None:
        return compiler_detected_tier
    if _IMPACT_SEVERITY_RANK[human_requested_tier] < _IMPACT_SEVERITY_RANK[compiler_detected_tier]:
        raise ValueError(
            f"CUTOVER_TIER_DOWNGRADE_FORBIDDEN: Cannot downgrade compiler-detected '{compiler_detected_tier.value}' "
            f"to '{human_requested_tier.value}'!"
        )
    return human_requested_tier


def _safety_recall_http_error_code(transition_kind: QuoteCommitTransitionKind) -> str:
    if transition_kind is QuoteCommitTransitionKind.RECONCILE_PURCHASE_ORDER:
        return "409_PO_RECONCILIATION_BLOCKED_BY_SAFETY_RECALL_REQUIRES_ADDENDUM"
    return "409_QUOTE_LINE_SAFETY_RECALLED_REQUIRES_UPGRADE"


def _is_valid_positive_seq(seq: int | None) -> bool:
    return seq is not None and not isinstance(seq, bool) and isinstance(seq, int) and seq > 0


def evaluate_hybrid_quote_commit_epoch_fence(
    *,
    quote_pinned_activation_seq: int,
    active_tenant_activation_seq: int | None,
    lines: tuple[QuoteLineActiveEpochCheck, ...],
    line_leaf_digests: tuple[tuple[int, FamilyLeafDependencyDigest], ...] = (),
    pinned_epoch_is_revoked: bool = False,
    transition_kind: QuoteCommitTransitionKind = QuoteCommitTransitionKind.ISSUE_FROZEN_OFFER,
    quote_validity_expired: bool = False,
    recalled_families: frozenset[str] = frozenset(),
    recalled_family_tokens: frozenset[tuple[str, str]] = frozenset(),
    recalled_family_leaf_digests: frozenset[tuple[str, str]] = frozenset(),
    discontinued_families: frozenset[str] = frozenset(),
    supersession_remedy_pairs: tuple[tuple[str, str], ...] = (),
) -> QuoteCommitEpochFenceVerdict:
    """Evaluates `< 2 ms` hybrid commit-time epoch fence (`Q-DS-10 § 4.2`).

    - `line_leaf_digests`: `(line_number, FamilyLeafDependencyDigest)` pairs so multi-partition families
      sharing one `family_code` across distinct `variant_partition_key` values never collide.
    - `recalled_family_leaf_digests`: `(family_code_upper, leaf_sha256_lower)` pairs matched against
      all four `C1..C4` SHA-256 digests on each line's bound `FamilyLeafDependencyDigest`.
    """
    if not _is_valid_positive_seq(active_tenant_activation_seq) or not _is_valid_positive_seq(
        quote_pinned_activation_seq
    ):
        locked_all = tuple(
            QuoteLineEpochDisposition(
                line_number=ln.line_number,
                tag_number=ln.tag_number,
                action=QuoteTransitionAction.HARD_BLOCK_RECALL_LINE_PREEMPT,
                badge_code="NO_ACTIVE_VERIFIED_EPOCH",
                remedy_hint="No active verified cartridge epoch available; commit blocked until a verified epoch is mounted.",
            )
            for ln in lines
        )
        return QuoteCommitEpochFenceVerdict(
            export_commit_allowed=False,
            fast_path_seq_matched=False,
            blocked_line_numbers=tuple(ln.line_number for ln in lines),
            warning_line_numbers=(),
            line_dispositions=locked_all,
            http_error_code="503_NO_ACTIVE_VERIFIED_CARTRIDGE_EPOCH",
        )

    assert active_tenant_activation_seq is not None
    remedies: dict[str, str] = {fam.strip().upper(): hint for fam, hint in supersession_remedy_pairs if fam.strip()}
    norm_recalled_fams = {f.strip().upper() for f in recalled_families if f.strip()}
    norm_recalled_toks = {(f.strip().upper(), t.strip().upper()) for f, t in recalled_family_tokens}
    norm_recalled_digests = {(f.strip().upper(), d.strip().lower()) for f, d in recalled_family_leaf_digests}
    norm_disc_fams = {f.strip().upper() for f in discontinued_families if f.strip()}
    digest_by_line: dict[int, FamilyLeafDependencyDigest] = {ln_no: dig for ln_no, dig in line_leaf_digests}

    has_any_recall_selector = bool(norm_recalled_fams or norm_recalled_toks or norm_recalled_digests)

    # A quote pinned to a revoked epoch is blocked on every line, whatever the recall selectors
    # say (decided 2026-12-17). Selectors narrow a recall on a live epoch; they never let a
    # line through from an epoch that has itself been revoked.
    if pinned_epoch_is_revoked:
        blanket_locked = tuple(
            QuoteLineEpochDisposition(
                line_number=ln.line_number,
                tag_number=ln.tag_number,
                action=QuoteTransitionAction.HARD_BLOCK_RECALL_LINE_PREEMPT,
                badge_code="PINNED_EPOCH_EMERGENCY_REVOKED",
                remedy_hint=remedies.get(
                    ln.family_code.strip().upper(),
                    "Pinned cartridge epoch was emergency-revoked; re-solve all lines under a verified active epoch.",
                ),
            )
            for ln in lines
        )
        return QuoteCommitEpochFenceVerdict(
            export_commit_allowed=False,
            fast_path_seq_matched=False,
            blocked_line_numbers=tuple(ln.line_number for ln in lines),
            warning_line_numbers=(),
            line_dispositions=blanket_locked,
            http_error_code=_safety_recall_http_error_code(transition_kind),
        )

    seq_matches_active = (not pinned_epoch_is_revoked) and (
        quote_pinned_activation_seq == active_tenant_activation_seq
    )
    stale_expired_repin_required = (
        quote_validity_expired
        and quote_pinned_activation_seq < active_tenant_activation_seq
        and transition_kind
        in (
            QuoteCommitTransitionKind.FORK_ADDENDUM_REVISION,
            QuoteCommitTransitionKind.RECONCILE_PURCHASE_ORDER,
        )
    )

    if seq_matches_active and not has_any_recall_selector and not norm_disc_fams:
        seamless = tuple(
            QuoteLineEpochDisposition(
                line_number=ln.line_number,
                tag_number=ln.tag_number,
                action=QuoteTransitionAction.PINNED_CONTINUE_SEAMLESS,
                badge_code=None,
                remedy_hint=None,
            )
            for ln in lines
        )
        return QuoteCommitEpochFenceVerdict(
            export_commit_allowed=True,
            fast_path_seq_matched=True,
            blocked_line_numbers=(),
            warning_line_numbers=(),
            line_dispositions=seamless,
            http_error_code=None,
        )

    blocked: list[int] = []
    warnings: list[int] = []
    dispositions: list[QuoteLineEpochDisposition] = []
    has_safety_recall_block = False
    has_discontinued_block = False
    has_stale_validity_block = False

    for ln in lines:
        fam_u = ln.family_code.strip().upper()
        tok_hit = any((fam_u, tok.strip().upper()) in norm_recalled_toks for tok in ln.selected_option_tokens)
        line_digest = digest_by_line.get(ln.line_number)
        digest_hit = False
        if line_digest is not None and norm_recalled_digests:
            digest_fam_u = line_digest.family_code.strip().upper()
            for c_sha in (
                line_digest.c1_morphology_sha256,
                line_digest.c2_physics_and_cert_sha256,
                line_digest.c3_escape_and_drg_sha256,
                line_digest.c4_preference_and_template_sha256,
            ):
                sha_l = c_sha.strip().lower()
                if (fam_u, sha_l) in norm_recalled_digests or (digest_fam_u, sha_l) in norm_recalled_digests:
                    digest_hit = True
                    break

        if fam_u in norm_recalled_fams or tok_hit or digest_hit:
            blocked.append(ln.line_number)
            has_safety_recall_block = True
            dispositions.append(
                QuoteLineEpochDisposition(
                    line_number=ln.line_number,
                    tag_number=ln.tag_number,
                    action=QuoteTransitionAction.HARD_BLOCK_RECALL_LINE_PREEMPT,
                    badge_code="SAFETY_RECALLED",
                    remedy_hint=remedies.get(fam_u, "Re-solve affected line under latest safety-sealed epoch."),
                )
            )
        elif fam_u in norm_disc_fams:
            if quote_validity_expired or transition_kind is QuoteCommitTransitionKind.FORK_ADDENDUM_REVISION:
                blocked.append(ln.line_number)
                has_discontinued_block = True
                dispositions.append(
                    QuoteLineEpochDisposition(
                        line_number=ln.line_number,
                        tag_number=ln.tag_number,
                        action=QuoteTransitionAction.HARD_BLOCK_RECALL_LINE_PREEMPT,
                        badge_code="DISCONTINUED_REQUIRES_UPGRADE",
                        remedy_hint=remedies.get(
                            fam_u,
                            "Discontinued family requires modern transduction under latest verified epoch.",
                        ),
                    )
                )
            else:
                warnings.append(ln.line_number)
                dispositions.append(
                    QuoteLineEpochDisposition(
                        line_number=ln.line_number,
                        tag_number=ln.tag_number,
                        action=QuoteTransitionAction.WARN_DISCONTINUED_ALLOW_GRACE_FINISH,
                        badge_code="DISCONTINUED_MODEL",
                        remedy_hint=remedies.get(fam_u, "Successor family available for one-click upgrade."),
                    )
                )
        elif stale_expired_repin_required:
            blocked.append(ln.line_number)
            has_stale_validity_block = True
            dispositions.append(
                QuoteLineEpochDisposition(
                    line_number=ln.line_number,
                    tag_number=ln.tag_number,
                    action=QuoteTransitionAction.HARD_BLOCK_RECALL_LINE_PREEMPT,
                    badge_code="STALE_EPOCH_EXPIRED_VALIDITY_REPIN_REQUIRED",
                    remedy_hint=remedies.get(
                        fam_u,
                        "Quote validity expired on stale epoch; re-pin to active verified epoch before commit.",
                    ),
                )
            )
        else:
            dispositions.append(
                QuoteLineEpochDisposition(
                    line_number=ln.line_number,
                    tag_number=ln.tag_number,
                    action=QuoteTransitionAction.PINNED_CONTINUE_SEAMLESS,
                    badge_code=None,
                    remedy_hint=None,
                )
            )

    if has_safety_recall_block:
        http_err: str | None = _safety_recall_http_error_code(transition_kind)
    elif has_discontinued_block:
        http_err = "409_DISCONTINUED_OPTION_REQUIRES_MODERN_TRANSDUCTION"
    elif has_stale_validity_block or (stale_expired_repin_required and not lines):
        http_err = "409_EXPIRED_VALIDITY_STALE_EPOCH_REPIN_REQUIRED"
    else:
        http_err = None

    return QuoteCommitEpochFenceVerdict(
        export_commit_allowed=(len(blocked) == 0 and http_err is None),
        fast_path_seq_matched=seq_matches_active,
        blocked_line_numbers=tuple(blocked),
        warning_line_numbers=tuple(warnings),
        line_dispositions=tuple(dispositions),
        http_error_code=http_err,
    )


def evaluate_quote_commit_epoch_fence(
    *,
    quote_pinned_activation_seq: int,
    active_tenant_activation_seq: int | None,
    lines: tuple[QuoteLineActiveEpochCheck, ...],
    recalled_families: frozenset[str] = frozenset(),
    recalled_family_tokens: frozenset[tuple[str, str]] = frozenset(),
    discontinued_families: frozenset[str] = frozenset(),
    supersession_remedy_by_family: dict[str, str] | None = None,
) -> QuoteCommitEpochFenceVerdict:
    """Backwards-compatible Supply M6 wrapper (`LEASE-D2-SWITCHGEAR-M6-ENUM-BRIDGE`, `expires_at_epoch="epoch_0015"`)."""
    remedy_pairs = tuple(
        sorted((str(k), str(v)) for k, v in (supersession_remedy_by_family or {}).items())
    )
    return evaluate_hybrid_quote_commit_epoch_fence(
        quote_pinned_activation_seq=quote_pinned_activation_seq,
        active_tenant_activation_seq=active_tenant_activation_seq,
        lines=lines,
        recalled_families=recalled_families,
        recalled_family_tokens=recalled_family_tokens,
        discontinued_families=discontinued_families,
        supersession_remedy_pairs=remedy_pairs,
    )


def is_issued_s8_quote_in_recall_radar_window(
    *,
    issued_date: date,
    valid_until_date: date | None,
    evaluation_date: date,
    already_converted_to_s10_po: bool = False,
    max_lookback_days: int = RECALL_RADAR_OPEN_VALIDITY_DAYS,
) -> bool:
    """Flags issued `Stage S8` offers still inside their commercial validity window (`<= 120d`) for proactive `S9` revision."""
    if already_converted_to_s10_po:
        return False
    if valid_until_date is not None:
        return valid_until_date >= evaluation_date
    age_days = (evaluation_date - issued_date).days
    return 0 <= age_days <= max_lookback_days


__all__ = [
    "EpochCutoverImpactTier",
    "QuoteCommitEpochFenceVerdict",
    "QuoteLineActiveEpochCheck",
    "QuoteLineEpochDisposition",
    "QuoteTransitionAction",
    "RECALL_RADAR_OPEN_VALIDITY_DAYS",
    "evaluate_hybrid_quote_commit_epoch_fence",
    "evaluate_quote_commit_epoch_fence",
    "impact_tier_to_sql_cutover_mode",
    "is_issued_s8_quote_in_recall_radar_window",
    "resolve_non_downgradable_cutover_tier",
    "sql_cutover_mode_to_impact_tier",
]

"""Pure Core Cluster-D Complete Epoch Promotion Gate & `Check C10` Market-Lens Linker (`src/core/domain/supply_cluster_d_workflow_closure.py`).

Coordinates (`RULE-03`):
- [Row 5: System of Compliance x Col 1: In-Engine Pure Symbolic Core]
- Is It a Sidecar?: NO (`0` SDKs, `0` floats, `0` tenant/domain strings; composes `Checks C1..C10`, Causal Canary, Crucible, Bundle, Two-Link & FinOps).
"""

from __future__ import annotations

from dataclasses import dataclass

from src.core.contexts.catalog_stewardship.epoch_release.bitemporal_epoch_switchgear import (
    EpochCutoverImpactTier,
    resolve_non_downgradable_cutover_tier,
)
from src.core.contexts.catalog_stewardship.epoch_release.canary_causal_attribution import CanaryCausalVaultReceipt
from src.core.contexts.catalog_stewardship.epoch_release.cartridge_bundle_manifest import (
    PromotionPersistencePhase,
    assert_write_ahead_promotion_preconditions,
)
from src.core.contexts.catalog_stewardship.epoch_release.epoch_seal_verifier import (
    CartridgeMountHealthState,
    TwoLinkMountVerificationResult,
)
from src.core.contexts.catalog_stewardship.studio_curation.market_channel_lens import MarketChannelLensSpec
from src.core.shared_kernel.primitives import FinOpsAdmissionVerdictLike as FinOpsAdmissionVerdictLike
from src.core.contexts.catalog_stewardship.epoch_release.zero_history_family_crucible import (
    FamilyCrucibleDisposition,
    ZeroHistoryFamilyCrucibleScorecard,
)


@dataclass(frozen=True, slots=True)
class MarketLensClosureReport:
    """`Check C10` (`StaticCartridgeLinker`) validation report for `MarketChannelLensSpec` declarations (`Q-SS-38 § 3.2`)."""

    passed: bool
    default_channel_count: int
    unknown_family_refs: tuple[str, ...]
    unknown_statutory_refs: tuple[str, ...]
    colliding_partner_prefixes: tuple[str, ...]
    overlapping_allowed_excluded_families: tuple[str, ...] = ()
    cross_lens_prefix_collisions: tuple[str, ...] = ()


def verify_check_c10_market_channel_lens_closure(
    *,
    lenses: tuple[MarketChannelLensSpec, ...],
    promoted_family_codes: frozenset[str],
    known_statutory_regime_codes: frozenset[str],
) -> MarketLensClosureReport:
    """Verifies `Check C10`: referential closure of channel family filters, statutory regimes, disjointness & cross-lens prefix non-collision."""
    known_fams = {f.strip().upper() for f in promoted_family_codes if f.strip()}
    known_stats = {s.strip().upper() for s in known_statutory_regime_codes if s.strip()}

    default_count = sum(1 for ln in lenses if ln.is_default_channel)
    unknown_fams: list[str] = []
    unknown_stats: list[str] = []
    colliding_prefixes: list[str] = []
    overlapping_allowed_excluded: list[str] = []
    cross_lens_collisions: list[str] = []
    seen_rebrand_dst_owner: dict[str, tuple[str, str]] = {}

    for ln in lenses:
        allowed_up = {f.strip().upper() for f in ln.allowed_family_codes if f.strip() and f.strip() != "*"}
        excluded_up = {f.strip().upper() for f in ln.excluded_family_codes if f.strip()}
        for f_overlap in sorted(allowed_up & excluded_up):
            overlapping_allowed_excluded.append(f"{ln.channel_code}:{f_overlap}")
        for f_ref in tuple(ln.allowed_family_codes) + tuple(ln.excluded_family_codes):
            fu = f_ref.strip().upper()
            if fu and fu != "*" and fu not in known_fams:
                unknown_fams.append(f"{ln.channel_code}:{fu}")
        for st_ref in ln.default_statutory_regime_codes:
            su = st_ref.strip().upper()
            if su and su not in known_stats:
                unknown_stats.append(f"{ln.channel_code}:{su}")
        for src_pref, dst_pref in ln.partner_rebrand_prefix_map:
            su_src = src_pref.strip().upper()
            su_dst = dst_pref.strip().upper()
            if su_src not in known_fams:
                unknown_fams.append(f"{ln.channel_code}:rebrand_src:{su_src}")
            if su_dst in known_fams and su_dst != su_src:
                colliding_prefixes.append(f"{ln.channel_code}:{su_src}->{su_dst}")
            prev = seen_rebrand_dst_owner.get(su_dst)
            if prev is not None and prev != (ln.channel_code, su_src):
                cross_lens_collisions.append(
                    f"{prev[0]}:{prev[1]}->{su_dst} vs {ln.channel_code}:{su_src}->{su_dst}"
                )
            else:
                seen_rebrand_dst_owner[su_dst] = (ln.channel_code, su_src)

    passed = (
        len(lenses) >= 1
        and default_count == 1
        and not unknown_fams
        and not unknown_stats
        and not colliding_prefixes
        and not overlapping_allowed_excluded
        and not cross_lens_collisions
    )
    return MarketLensClosureReport(
        passed=passed,
        default_channel_count=default_count,
        unknown_family_refs=tuple(sorted(set(unknown_fams))),
        unknown_statutory_refs=tuple(sorted(set(unknown_stats))),
        colliding_partner_prefixes=tuple(sorted(set(colliding_prefixes))),
        overlapping_allowed_excluded_families=tuple(sorted(set(overlapping_allowed_excluded))),
        cross_lens_prefix_collisions=tuple(sorted(set(cross_lens_collisions))),
    )


@dataclass(frozen=True, slots=True)
class ReleaseRolloutPromotionGateInput:
    """Complete pre-activation evidence bundle required to seal & flip `activation_seq` in Cluster D."""

    linker_checks_c1_to_c15_passed: bool
    check_c10_report: MarketLensClosureReport
    canary_receipt: CanaryCausalVaultReceipt
    crucible_scorecards: tuple[ZeroHistoryFamilyCrucibleScorecard, ...]
    two_link_mount_result: TwoLinkMountVerificationResult
    finops_verdict: FinOpsAdmissionVerdictLike
    worm_bundle_blob_verified: bool
    worm_bundle_sha256: str
    detached_chunks_partition_built: bool
    detached_hnsw_and_gin_indexes_built: bool
    detached_synonyms_partition_built: bool
    compiler_detected_cutover_tier: EpochCutoverImpactTier
    human_requested_cutover_tier: EpochCutoverImpactTier | None = None
    linker_checks_c1_to_c9_passed: bool | None = None


@dataclass(frozen=True, slots=True)
class ReleaseRolloutPromotionGateVerdict:
    """Unified Cluster-D promotion verdict."""

    promote_allowed: bool
    effective_cutover_tier: EpochCutoverImpactTier
    persistence_phase: PromotionPersistencePhase | None
    held_back_sparse_families: tuple[str, ...]
    blocking_reasons: tuple[str, ...]


def evaluate_release_rollout_promotion_gate(
    gate_in: ReleaseRolloutPromotionGateInput,
) -> ReleaseRolloutPromotionGateVerdict:
    """Evaluates all Cluster-D promotion invariants (`C1..C15`, Causal Canary, Crucible, Write-Ahead Bundle, Two-Link, Cutover, FinOps)."""
    reasons: list[str] = []
    if not gate_in.linker_checks_c1_to_c15_passed or gate_in.linker_checks_c1_to_c9_passed is False:
        reasons.append("STATIC_LINKER_C1_C15_FAILED")
    if not gate_in.check_c10_report.passed:
        reasons.append("STATIC_LINKER_CHECK_C10_MARKET_LENS_FAILED")
    if not gate_in.canary_receipt.promotion_eligible_standard:
        reasons.append("CANARY_CAUSAL_OR_HOLDOUT_GATE_BLOCKED")
    if gate_in.two_link_mount_result.health_state != CartridgeMountHealthState.MOUNT_VERIFIED_HEALTHY:
        reasons.append(f"TWO_LINK_SEAL_INVALID:{gate_in.two_link_mount_result.failure_code}")
    if not gate_in.finops_verdict.admitted:
        reasons.append(f"FINOPS_GATE_PAUSED:{gate_in.finops_verdict.rejection_code}")

    held_back = tuple(
        sorted(
            sc.family_code
            for sc in gate_in.crucible_scorecards
            if sc.disposition == FamilyCrucibleDisposition.HOLD_BACK_FROM_EPOCH
        )
    )
    if held_back:
        reasons.append(f"ZERO_HISTORY_CRUCIBLE_HELD_BACK:{','.join(held_back)}")

    try:
        effective_tier = resolve_non_downgradable_cutover_tier(
            compiler_detected_tier=gate_in.compiler_detected_cutover_tier,
            human_requested_tier=gate_in.human_requested_cutover_tier,
        )
    except ValueError as exc:
        effective_tier = gate_in.compiler_detected_cutover_tier
        reasons.append(str(exc))

    phase: PromotionPersistencePhase | None = None
    try:
        phase = assert_write_ahead_promotion_preconditions(
            worm_bundle_blob_verified=gate_in.worm_bundle_blob_verified,
            worm_bundle_sha256=gate_in.worm_bundle_sha256,
            detached_chunks_partition_built=gate_in.detached_chunks_partition_built,
            detached_hnsw_and_gin_indexes_built=gate_in.detached_hnsw_and_gin_indexes_built,
            detached_synonyms_partition_built=gate_in.detached_synonyms_partition_built,
        )
    except ValueError as exc:
        reasons.append(str(exc))

    return ReleaseRolloutPromotionGateVerdict(
        promote_allowed=(len(reasons) == 0),
        effective_cutover_tier=effective_tier,
        persistence_phase=phase,
        held_back_sparse_families=held_back,
        blocking_reasons=tuple(reasons),
    )

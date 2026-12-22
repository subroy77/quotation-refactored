"""Pure Core Hexagon Cluster-C Workflow, `Check C9` & `3`-Lane `Stage W10` Promotion Closure.

Coordinates (`RULE-03`):
- [Row 2: System of Intelligence + Row 5: System of Compliance x Col 1: Pure Python 3.12 Symbolic Kernel]
- Is It a Sidecar?: NO (`0` SDKs, `0` IEEE-754 floats, `0` tenant/domain literals — `FG-01` & `FG-09`).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from types import MappingProxyType
from uuid import UUID

from src.core.shared_kernel.identity_and_governance import (
    ActorSignatureAttestation,
    BuildSafetyMutationProfile,
    GovernanceLane,
    verify_three_lane_promotion_signatures,
)
from src.core.shared_kernel.supply.supply_linker_diagnostic_contracts import ConsumableSpareRequirementSpec
from src.core.contexts.catalog_stewardship.ontology_and_morphology.legacy_obsolescence_mapper import (
    CatalogLifecycleState,
    InterchangeabilityClass,
    LegacyToModernTransducerSpec,
    MappingGranularity,
)
from src.core.contexts.catalog_stewardship.studio_curation.reference_pack_policy import MAX_CLIENT_REFERENCE_PACK_GZIP_BYTES


@dataclass(frozen=True, slots=True)
class ConsumableSpareKitClosureEntry:
    host_family_code: str
    spare_kit_category: str
    sizing_parameters_required: tuple[str, ...]


def verify_check_c9_legacy_transducer_and_spare_closure(
    *,
    transducers: tuple[LegacyToModernTransducerSpec, ...],
    spare_kits: tuple[ConsumableSpareKitClosureEntry, ...] = (),
    family_lifecycle_states: Mapping[str, CatalogLifecycleState],
    active_family_slot_tokens: Mapping[str, frozenset[tuple[str, str]]],
    required_cad_profile_by_spare_category: Mapping[str, str] = MappingProxyType({}),
    family_cad_profile_codes: Mapping[str, frozenset[str]] = MappingProxyType({}),
    spare_requirements: Sequence[ConsumableSpareRequirementSpec] = (),
    family_capability_tags: Mapping[str, frozenset[str]] = MappingProxyType({}),
) -> tuple[bool, tuple[str, ...]]:
    """`Stage W9 Check C9`: proves `1`-hop Legacy->Active closure, `0` retired pass-throughs & vertical-pure spare capability closure."""
    errors: list[str] = []
    legacy_family_prefixes = {
        t.legacy_family_prefix
        for t in transducers
        if t.mapping_granularity == MappingGranularity.LEGACY_FAMILY_PREFIX
    }

    for spec in transducers:
        if spec.mapping_granularity == MappingGranularity.LEGACY_FAMILY_PREFIX:
            if (
                family_lifecycle_states.get(spec.legacy_family_prefix)
                == CatalogLifecycleState.ACTIVE_FOR_NEW_SYNTHESIS
            ):
                errors.append(f"C9_LEGACY_FAMILY_STILL_MARKED_ACTIVE:{spec.legacy_family_prefix}")

        if spec.interchangeability_class == InterchangeabilityClass.OBSOLETE_NO_DIRECT_EQUIVALENT_RND_HOLD:
            if spec.target_modern_family_code is not None:
                errors.append(f"C9_RND_HOLD_MUST_NOT_NAME_TARGET:{spec.legacy_family_prefix}")
            continue

        target = spec.target_modern_family_code
        if not target:
            errors.append(f"C9_MISSING_MODERN_TARGET:{spec.legacy_family_prefix}")
            continue
        if target in legacy_family_prefixes or (
            family_lifecycle_states.get(target) != CatalogLifecycleState.ACTIVE_FOR_NEW_SYNTHESIS
        ):
            errors.append(f"C9_TARGET_NOT_ACTIVE_OR_CHAIN_CYCLE:{spec.legacy_family_prefix}->{target}")
            continue

        valid_pairs = active_family_slot_tokens.get(target, frozenset())
        if spec.mapping_granularity == MappingGranularity.RETIRED_SLOT_TOKEN:
            if not spec.legacy_slot_id or not spec.legacy_token_code:
                errors.append(f"C9_RETIRED_TOKEN_MISSING_COORDS:{spec.legacy_family_prefix}")
                continue
            retired_pair = (spec.legacy_slot_id, spec.legacy_token_code)
            host_active_pairs = active_family_slot_tokens.get(spec.legacy_family_prefix, frozenset())
            if retired_pair in host_active_pairs:
                errors.append(
                    f"C9_RETIRED_TOKEN_STILL_IN_GREENFIELD_DOMAIN:{spec.legacy_family_prefix}:{retired_pair}"
                )
            if retired_pair not in spec.slot_token_remaps:
                errors.append(
                    f"C9_RETIRED_TOKEN_MISSING_EXPLICIT_REMAP_PASSTHROUGH_LEAK:{spec.legacy_family_prefix}:{retired_pair}"
                )
            elif spec.slot_token_remaps[retired_pair] == retired_pair:
                errors.append(f"C9_RETIRED_TOKEN_SELF_REMAP_FORBIDDEN:{spec.legacy_family_prefix}:{retired_pair}")

        for (_old_slot, _old_tok), new_pair in spec.slot_token_remaps.items():
            if new_pair not in valid_pairs:
                errors.append(
                    f"C9_DANGLING_MODERN_SLOT_TOKEN:{spec.legacy_family_prefix}->{target}:{new_pair[0]}={new_pair[1]}"
                )

    for kit in spare_kits:
        if family_lifecycle_states.get(kit.host_family_code) != CatalogLifecycleState.ACTIVE_FOR_NEW_SYNTHESIS:
            errors.append(f"C9_SPARE_KIT_HOST_NOT_ACTIVE:{kit.host_family_code}")
        required_profile = required_cad_profile_by_spare_category.get(kit.spare_kit_category)
        if required_profile and required_profile not in family_cad_profile_codes.get(kit.host_family_code, frozenset()):
            errors.append(f"C9_SPARE_KIT_MISSING_REQUIRED_CAD_PROFILE:{kit.host_family_code}:{required_profile}")

    kits_by_cat: dict[str, list[ConsumableSpareKitClosureEntry]] = {}
    for kit in spare_kits:
        kits_by_cat.setdefault(kit.spare_kit_category, []).append(kit)

    for req in spare_requirements:
        matching_kits = kits_by_cat.get(req.spare_kit_category, [])
        if matching_kits:
            for kit in matching_kits:
                caps = family_capability_tags.get(kit.host_family_code, frozenset())
                if req.required_host_capability_tag not in caps:
                    errors.append(
                        f"C9_MANDATORY_SPARE_CAPABILITY_MISSING:{kit.host_family_code}:{req.required_host_capability_tag}"
                    )
                missing_params = [
                    p for p in req.mandatory_sizing_params if p not in kit.sizing_parameters_required
                ]
                if missing_params:
                    errors.append(
                        f"C9_MANDATORY_SPARE_CAPABILITY_MISSING:{kit.host_family_code}:{req.spare_kit_category}:PARAMS={','.join(missing_params)}"
                    )
        else:
            has_capable_active_host = any(
                state == CatalogLifecycleState.ACTIVE_FOR_NEW_SYNTHESIS
                and req.required_host_capability_tag in family_capability_tags.get(fam, frozenset())
                for fam, state in family_lifecycle_states.items()
            )
            if not has_capable_active_host:
                errors.append(
                    f"C9_MANDATORY_SPARE_CAPABILITY_MISSING:{req.spare_kit_category}:{req.required_host_capability_tag}"
                )

    return (len(errors) == 0, tuple(errors))


@dataclass(frozen=True, slots=True)
class StudioEpochPromotionGateInput:
    """Reconciled Stage W10 Epoch Promotion Gate (superset of `GuildEpochPromotionGateInput`)."""

    build_id: UUID
    open_red_safety_or_critic_tickets_in_promoted_families: int
    open_unparseable_clause_tickets_in_promoted_families: int
    unresolved_vision_or_step_quarantines_in_promoted_families: int
    unconfirmed_or_stale_joins_in_promoted_families: int
    unresolved_rebase_conflicts_in_promoted_families: int
    pending_safety_countersign_overlays_in_promoted_families: int
    unapproved_modified_family_safety_cards_in_promoted_families: int
    post_overlay_checks_c1_to_c9_passed: bool
    post_overlay_composite_gate_g2_passed: bool
    fg09_zero_prototype_seed_refs_passed: bool
    client_reference_pack_gzip_bytes: int
    client_reference_pack_zero_secrets_verified: bool
    unflagged_canary_safety_violations: int
    masked_holdout_delta_pct: Decimal
    mutation_profile: BuildSafetyMutationProfile
    proposer_attestation: ActorSignatureAttestation | None
    safety_countersigner_attestation: ActorSignatureAttestation | None
    post_overlay_checks_c1_to_c15_passed: bool | None = None
    single_executive_break_glass_enabled: bool = False


def evaluate_studio_epoch_promotion_gate(
    gate: StudioEpochPromotionGateInput,
) -> tuple[bool, GovernanceLane, tuple[str, ...]]:
    """Evaluates all `Stage W9/W10` invariants + `Q-SS-24` `3`-Lane Distinct-OID & Step-Up Governance."""
    blockers: list[str] = []

    if gate.open_red_safety_or_critic_tickets_in_promoted_families > 0:
        blockers.append("OPEN_RED_SAFETY_OR_CRITIC_TICKETS_IN_PROMOTED_FAMILIES")
    if gate.open_unparseable_clause_tickets_in_promoted_families > 0:
        blockers.append("UNRESOLVED_UNPARSEABLE_BROCHURE_CLAUSES_IN_PROMOTED_FAMILIES")
    if gate.unresolved_vision_or_step_quarantines_in_promoted_families > 0:
        blockers.append("UNRESOLVED_GUILD_STEP_OR_VISION_QUARANTINES_IN_PROMOTED_FAMILIES")
    if gate.unconfirmed_or_stale_joins_in_promoted_families > 0:
        blockers.append("UNCONFIRMED_OR_STALE_CROSS_PDF_JOINS_IN_PROMOTED_FAMILIES")
    if gate.unresolved_rebase_conflicts_in_promoted_families > 0:
        blockers.append("UNRESOLVED_STEWARD_OVERLAY_REBASE_CONFLICTS_IN_PROMOTED_FAMILIES")
    if gate.pending_safety_countersign_overlays_in_promoted_families > 0:
        blockers.append("AWAITING_LANE2_SAFETY_COUNTERSIGNATURE_ON_STAGED_OVERLAYS")
    if gate.unapproved_modified_family_safety_cards_in_promoted_families > 0:
        blockers.append("MISSING_PER_FAMILY_SAFETY_ENVELOPE_CARD_APPROVAL")
    if gate.post_overlay_checks_c1_to_c15_passed is False or (
        gate.post_overlay_checks_c1_to_c15_passed is None and not gate.post_overlay_checks_c1_to_c9_passed
    ):
        blockers.append("POST_OVERLAY_STATIC_LINKER_C1_TO_C15_FAILED")
    if not gate.post_overlay_composite_gate_g2_passed:
        blockers.append("POST_OVERLAY_COMPOSITE_GATE_G2_ROUNDTRIP_FAILED")
    if not gate.fg09_zero_prototype_seed_refs_passed:
        blockers.append("FG09_LEGACY_PROTOTYPE_SEED_MANIFEST_IMPORT_DETECTED")
    if (
        gate.client_reference_pack_gzip_bytes > MAX_CLIENT_REFERENCE_PACK_GZIP_BYTES
        or not gate.client_reference_pack_zero_secrets_verified
    ):
        blockers.append("CLIENT_REFERENCE_PACK_BUDGET_OR_SECRET_FIREWALL_FAILED")
    if gate.unflagged_canary_safety_violations > 0:
        blockers.append("CANARY_UNFLAGGED_SAFETY_VIOLATION")
    if gate.masked_holdout_delta_pct < Decimal("0.00"):
        blockers.append(f"HOLDOUT_REGRESSION_BELOW_ZERO:{gate.masked_holdout_delta_pct}")

    sig_ok, lane, sig_errors = verify_three_lane_promotion_signatures(
        gate.mutation_profile,
        proposer=gate.proposer_attestation,
        safety_countersigner=gate.safety_countersigner_attestation,
        single_executive_break_glass_enabled=gate.single_executive_break_glass_enabled,
    )
    if not sig_ok:
        blockers.extend(sig_errors)

    return (len(blockers) == 0, lane, tuple(blockers))

"""Ring 3B Use Case: Dual-Regime Revision Preemption & Post-S8 Addendum Fork (`fork_quote_revision_use_case.py`).

Pure Python 3.12 async orchestrator (`0` external SDKs, `0` adapter imports, `0` floats,
`0` `Any`, `0` persistence handles, `0` tenant/brand/country literals). Enforces:
- In-flight pre-issuance preemption (`IN_FLIGHT_PRE_S8` on `S2..S7`): validates via
  `validate_in_flight_preemption`, bumps `preemption_epoch` in-place with zero fake `S8` snapshots
- Post-issuance addendum fork (`POST_S8_FORK` on `S8_FROZEN_PROPOSAL_ISSUED`): validates Harel transitions
  (`S8 -> S9 -> S4`), runs `< 2 ms` `evaluate_hybrid_quote_commit_epoch_fence` (`FORK_ADDENDUM_REVISION`)
  blocking recalled/discontinued lines, runs `fork_revision_slot_bound` + `classify_pin_delta_disposition`
  + `PremiseConstraintHash.compute_slot_bound`, compiles `RevisionParityDiffReceipt` with non-coded option
  deltas, and seeds the child revision `R(n+1)` via `DemandQuoteCaseRepositoryPort`
- Fail-closed `LifecycleTransitionError` on `S1`, `S9`, or `S10` stages
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
from uuid import UUID

from src.core.ports.driven.demand_projection_dtos import ForkPreviewSnapshot
from src.core.ports.driven.demand_quote_case_repository_port import (
    DemandQuoteCaseRepositoryPort,
    QuoteCaseCreationRecord,
    QuoteRevisionSeedRecord,
    UpdatedQuoteSubAggregates,
)
from src.core.ports.driven.platform_vault_finops_worm_ports import GovernanceWormNotaryPort
from src.core.ports.driven.supply_demand_seam_ports import (
    SupplyEpochSafetyDeltaPort,
    SupplyEpochSafetyDeltaReport,
)
from src.core.ports.driving.quotation_copilot_driving_port import (
    RevisionForkReceipt,
    UploadedArtifactDescriptor,
)
from src.core.shared_kernel.demand.demand_copilot_enums import TurnExecutionStatus
from src.core.shared_kernel.demand.demand_glassbox_models import (
    EvidenceSourceKind,
    TurnGlassboxEnvelope,
    VerifiedBuyerCitationReceipt,
)
from src.core.shared_kernel.epoch_dependency_pin import (
    FamilyLeafDependencyDigest,
    HybridEpochDependencyPin,
    QuoteCommitTransitionKind,
)
from src.core.shared_kernel.identity_and_governance import (
    AuthenticatedPrincipal,
    SystemPermission,
)
from src.core.shared_kernel.primitives import (
    CompositeVersionVector,
    PremiseConstraintHash,
    RatifiedConditionalHold,
    TenantId,
)
from src.core.shared_kernel.worm_ledger import canonicalize_jcs_bytes
from src.core.systems.bitemporal_epoch_switchgear import (
    QuoteCommitEpochFenceVerdict,
    QuoteLineActiveEpochCheck,
    evaluate_hybrid_quote_commit_epoch_fence,
)
from src.core.systems.epistemic_glassbox_compiler import EpistemicGlassboxCompiler
from src.core.systems.quotation_lifecycle_engine import (
    BitemporalForkOutcome,
    HarelLifecycleStatechart,
    IN_FLIGHT_PREEMPTABLE_STAGES,
    LifecycleStage,
    LifecycleTransitionError,
    PinDeltaDisposition,
    RevisionDeltaClassification,
    RevisionParityDiffReceipt,
    RevisionTriggerRegime,
    classify_pin_delta_disposition,
    fork_revision_slot_bound,
    validate_in_flight_preemption,
)


from src.core.ports.driven.demand_use_case_extension_ports import (
    ActiveEpochFenceContext,
    ForkEpochFenceReadPort,
)


@dataclass(frozen=True, slots=True)
class RevisionDeltaComputationInput:
    """Explicit structured input for slot-bound revision delta and parity computation."""

    parent_snapshot_id: str
    parent_revision_label: str
    prior_v_live: CompositeVersionVector
    pinned_epoch_sha256: str
    prior_ratified_holds: tuple[RatifiedConditionalHold, ...]
    delta_classification: RevisionDeltaClassification
    parent_tag_numbers: tuple[str, ...]
    child_tag_numbers: tuple[str, ...]
    modified_tag_numbers: tuple[str, ...] = ()
    non_coded_option_delta_tuples: tuple[tuple[str, str, str, str | None], ...] = ()
    updated_slot_premise_hashes: tuple[tuple[str, str, str], ...] = ()
    purged_tombstone_count: int = 0
    trigger_regime: RevisionTriggerRegime = RevisionTriggerRegime.POST_S8_FORK
    preemption_epoch: int = 1


def _build_default_lines_from_pin(
    epoch_pin: HybridEpochDependencyPin,
) -> tuple[tuple[QuoteLineActiveEpochCheck, ...], tuple[tuple[int, FamilyLeafDependencyDigest], ...]]:
    line_checks: list[QuoteLineActiveEpochCheck] = []
    leaf_pairs: list[tuple[int, FamilyLeafDependencyDigest]] = []
    for idx, leaf in enumerate(epoch_pin.family_leaf_digests, start=1):
        line_checks.append(
            QuoteLineActiveEpochCheck(
                line_number=idx,
                tag_number=f"LINE-{idx:03d}",
                family_code=leaf.family_code,
                selected_option_tokens=(leaf.variant_partition_key,),
            )
        )
        leaf_pairs.append((idx, leaf))
    return tuple(line_checks), tuple(leaf_pairs)


@dataclass(frozen=True, slots=True)
class StagedAddendumNameRef:
    """Name of a staged addendum: all the carry-over preview reads from an addendum."""

    original_filename: str
    normalized_relative_path: str = ""


def _derive_addendum_group_partition(
    *,
    prior_envelope: TurnGlassboxEnvelope | None,
    addendum_artifacts: tuple[UploadedArtifactDescriptor | StagedAddendumNameRef, ...],
    fork_rationale: str,
) -> tuple[tuple[str, ...], tuple[str, ...]]:
    known_groups: set[str] = set()
    if prior_envelope is not None:
        for card in prior_envelope.prioritized_human_actions:
            known_groups.add(card.spec_group_id)
        for item in prior_envelope.blind_spot_radar:
            known_groups.update(item.affected_spec_group_ids)
        for attr in prior_envelope.applied_feedback_learnings:
            known_groups.update(attr.affected_spec_group_ids)

    if not known_groups:
        if addendum_artifacts:
            return (), ("ADDENDUM-DELTA-SCOPE",)
        return (), ()

    rationale_u = fork_rationale.upper()
    artifact_tokens_u = " ".join(
        f"{art.original_filename} {art.normalized_relative_path}".upper()
        for art in addendum_artifacts
    )
    combined_signal = f"{rationale_u} {artifact_tokens_u}"

    invalidated: list[str] = []
    carried: list[str] = []
    for group_id in sorted(known_groups):
        if group_id.upper() in combined_signal or not addendum_artifacts:
            invalidated.append(group_id)
        else:
            carried.append(group_id)

    if addendum_artifacts and not invalidated:
        invalidated = sorted(known_groups)
        carried = []

    return tuple(carried), tuple(invalidated)


class ForkQuoteRevisionUseCase:
    """Async use case enforcing Dual-Regime Revision Chronophysics (`IN_FLIGHT_PRE_S8` vs `POST_S8_FORK`)."""

    def __init__(
        self,
        *,
        case_repository: DemandQuoteCaseRepositoryPort,
        worm_notary: GovernanceWormNotaryPort,
        epoch_fence_port: ForkEpochFenceReadPort | None = None,
        safety_delta_port: SupplyEpochSafetyDeltaPort | None = None,
        supersede_jobs_fn: Callable[..., Awaitable[int]] | None = None,
        glassbox_compiler: EpistemicGlassboxCompiler | None = None,
        default_lease_token: int = 1,
    ) -> None:
        if isinstance(default_lease_token, bool) or not isinstance(default_lease_token, int) or default_lease_token < 1:
            raise ValueError("DEFAULT_LEASE_TOKEN_MUST_BE_POSITIVE_INT")
        self._case_repository = case_repository
        self._worm_notary = worm_notary
        self._epoch_fence_port = epoch_fence_port
        self._safety_delta_port = safety_delta_port
        self._supersede_jobs_fn = supersede_jobs_fn
        self._glassbox_compiler = glassbox_compiler or EpistemicGlassboxCompiler()
        self._default_lease_token = default_lease_token

    async def preview_quote_revision_fork_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        quote_case_uuid: UUID,
        source_revision_label: str,
        addendum_artifacts: tuple[UploadedArtifactDescriptor | StagedAddendumNameRef, ...] = (),
        fork_rationale: str = "",
        keep_parent_epoch: bool = False,
    ) -> dict[str, object]:
        """Dry-run pre-fork diff (`< 100ms`, `₹0` LLM) checking Supply epoch safety delta & carry-over."""
        self._assert_author_permission(principal)
        tenant_id_vo = TenantId.from_any(principal.tenant_id)
        snap = await self._case_repository.load_case_for_turn_async(
            tenant_id=tenant_id_vo,
            quote_case_uuid=quote_case_uuid,
            revision_label=source_revision_label,
        )
        if snap is None:
            raise LookupError(f"QUOTE_CASE_REVISION_NOT_FOUND:{quote_case_uuid}:{source_revision_label}")
        carried_groups, invalidated_groups = _derive_addendum_group_partition(
            prior_envelope=snap.latest_glassbox_envelope,
            addendum_artifacts=addendum_artifacts,
            fork_rationale=fork_rationale,
        )
        safety_report: SupplyEpochSafetyDeltaReport | None = None
        if self._safety_delta_port is not None and snap.epoch_pin is not None:
            safety_report = await self._safety_delta_port.compute_epoch_safety_delta_ro_async(
                tenant_id=principal.tenant_id,
                from_epoch_sha256=snap.epoch_pin.pinned_epoch_sha256,
            )
        recalled = sorted(safety_report.recalled_families) if safety_report else []
        revoked = sorted(safety_report.revoked_cert_families) if safety_report else []
        discontinued = sorted(safety_report.discontinued_families) if safety_report else []
        safety_rebase_required = bool(recalled or revoked or (snap.epoch_pin and snap.epoch_pin.pinned_epoch_is_revoked))
        if keep_parent_epoch and safety_rebase_required:
            raise PermissionError("SAFETY_REBASE_REQUIRED:cannot_keep_recalled_or_revoked_parent_epoch")
        next_label = (
            source_revision_label
            if snap.lifecycle_stage in IN_FLIGHT_PREEMPTABLE_STAGES
            else f"R{int(source_revision_label[1:]) + 1}"
            if source_revision_label.startswith("R") and source_revision_label[1:].isdigit()
            else f"{source_revision_label}.1"
        )
        return {
            "quote_case_uuid": str(quote_case_uuid),
            "source_revision_label": source_revision_label,
            "projected_target_revision_label": next_label,
            "trigger_regime": (
                "IN_FLIGHT_PRE_S8"
                if snap.lifecycle_stage in IN_FLIGHT_PREEMPTABLE_STAGES
                else "POST_S8_FORK"
            ),
            "safety_rebase_required": safety_rebase_required,
            "keep_parent_epoch_allowed": not safety_rebase_required,
            "recalled_families": recalled,
            "revoked_cert_families": revoked,
            "discontinued_families": discontinued,
            "carried_forward_group_ids": list(carried_groups),
            "invalidated_group_ids": list(invalidated_groups),
            "senior_review_pin_stripped": True,
            "all_safety_pins_stripped": bool(safety_rebase_required or not carried_groups),
        }

    async def preview_quote_revision_fork_ro_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        quote_case_uuid: UUID,
        source_revision_label: str,
        fork_rationale: str = "",
        keep_parent_epoch: bool = False,
        staged_addendum_ids: tuple[UUID, ...] = (),
        staged_addendum_filenames: tuple[str, ...] | None = None,
    ) -> ForkPreviewSnapshot:
        """Typed read-only `ForkPreviewSnapshot` projection (`QuotationCopilotDrivingPort` Route #37).

        `staged_addendum_filenames` are the source filenames of `staged_addendum_ids`, resolved by
        the caller. The carry-over is computed from them, as it is at the real fork.
        """
        if staged_addendum_ids and staged_addendum_filenames is None:
            # Previewing as if there were no addenda would report every group as invalidated.
            raise ValueError("FORK_PREVIEW_STAGED_ADDENDA_NOT_RESOLVED")
        addendum_refs = tuple(
            StagedAddendumNameRef(original_filename=name) for name in (staged_addendum_filenames or ())
        )
        preview_map = await self.preview_quote_revision_fork_async(
            principal=principal,
            quote_case_uuid=quote_case_uuid,
            source_revision_label=source_revision_label,
            addendum_artifacts=addendum_refs,
            fork_rationale=fork_rationale,
            keep_parent_epoch=keep_parent_epoch,
        )
        recalled_raw = preview_map.get("recalled_families")
        revoked_raw = preview_map.get("revoked_cert_families")
        discontinued_raw = preview_map.get("discontinued_families")
        carried_raw = preview_map.get("carried_forward_group_ids")
        invalidated_raw = preview_map.get("invalidated_group_ids")
        return ForkPreviewSnapshot(
            quote_case_uuid=quote_case_uuid,
            source_revision_label=source_revision_label,
            projected_target_revision_label=str(preview_map["projected_target_revision_label"]),
            trigger_regime=str(preview_map["trigger_regime"]),
            safety_rebase_required=bool(preview_map["safety_rebase_required"]),
            keep_parent_epoch_allowed=bool(preview_map["keep_parent_epoch_allowed"]),
            recalled_families=(
                tuple(str(x) for x in recalled_raw) if isinstance(recalled_raw, list) else ()
            ),
            revoked_cert_families=(
                tuple(str(x) for x in revoked_raw) if isinstance(revoked_raw, list) else ()
            ),
            discontinued_families=(
                tuple(str(x) for x in discontinued_raw) if isinstance(discontinued_raw, list) else ()
            ),
            carried_forward_group_ids=(
                tuple(str(x) for x in carried_raw) if isinstance(carried_raw, list) else ()
            ),
            invalidated_group_ids=(
                tuple(str(x) for x in invalidated_raw) if isinstance(invalidated_raw, list) else ()
            ),
            senior_review_pin_stripped=bool(preview_map["senior_review_pin_stripped"]),
            all_safety_pins_stripped=bool(preview_map["all_safety_pins_stripped"]),
        )

    @staticmethod
    def _assert_author_permission(principal: AuthenticatedPrincipal) -> None:
        if not principal.has_permission(SystemPermission.AUTHOR_AND_REVIEW_QUOTATIONS):
            raise PermissionError("FORK_QUOTE_REVISION_REQUIRES_AUTHOR_AND_REVIEW_QUOTATIONS")

    @staticmethod
    def evaluate_revision_parity_and_pin_deltas(
        delta_input: RevisionDeltaComputationInput,
    ) -> tuple[BitemporalForkOutcome, RevisionParityDiffReceipt]:
        """Pure slot-bound H_premise invalidation, PinDeltaDisposition & tag-conservation receipt builder."""
        computed_slot_hashes = list(delta_input.updated_slot_premise_hashes)
        if not computed_slot_hashes and delta_input.prior_ratified_holds:
            for hold in delta_input.prior_ratified_holds:
                recomputed = PremiseConstraintHash.compute_slot_bound(
                    slot_id=hold.slot_id,
                    pinned_epoch_sha256=delta_input.pinned_epoch_sha256,
                    family_id=hold.cluster_id,
                    wetted_material_code=hold.rendered_proposal_token or "UNSPECIFIED",
                    fluid_regime="ADDENDUM_EVAL",
                    max_temp_cap_c="UNSPECIFIED",
                    max_pressure_cap_bar="UNSPECIFIED",
                    non_coded_option_delta_tuples=delta_input.non_coded_option_delta_tuples,
                )
                computed_slot_hashes.append((hold.cluster_id, hold.slot_id, recomputed.digest_hex))

        fork_outcome = fork_revision_slot_bound(
            parent_snapshot_id=delta_input.parent_snapshot_id,
            prior_revision_label=delta_input.parent_revision_label,
            prior_v_live=delta_input.prior_v_live,
            prior_ratified_holds=delta_input.prior_ratified_holds,
            updated_slot_premise_hashes=tuple(computed_slot_hashes),
            delta_classification=delta_input.delta_classification,
        )

        slot_hash_map = {
            (cid.strip(), sid.strip().upper()): digest.strip().lower()
            for cid, sid, digest in computed_slot_hashes
        }
        stale_pin_ids: list[str] = []
        for hold in delta_input.prior_ratified_holds:
            matched = (
                slot_hash_map.get((hold.cluster_id.strip(), hold.slot_id.strip().upper()))
                == hold.premise_constraint_hash.strip().lower()
            )
            disp = classify_pin_delta_disposition(
                delta_input.delta_classification,
                premise_hash_matched=matched,
            )
            if disp is not PinDeltaDisposition.CARRY_FORWARD_ACTIVE:
                stale_pin_ids.append(hold.hold_id)

        parent_tags_set = {t.strip().upper() for t in delta_input.parent_tag_numbers if t.strip()}
        child_tags_set = {t.strip().upper() for t in delta_input.child_tag_numbers if t.strip()}
        added_tags = tuple(sorted(child_tags_set - parent_tags_set))
        removed_tags = tuple(sorted(parent_tags_set - child_tags_set))
        modified_tags = tuple(sorted({t.strip().upper() for t in delta_input.modified_tag_numbers if t.strip()}))
        non_coded_labels = tuple(
            f"{code}:{kind}:{label}"
            for code, kind, label, _hook in delta_input.non_coded_option_delta_tuples
        )

        child_label = (
            delta_input.parent_revision_label
            if delta_input.trigger_regime is RevisionTriggerRegime.IN_FLIGHT_PRE_S8
            else fork_outcome.new_revision_label
        )
        parity_receipt = RevisionParityDiffReceipt(
            parent_revision_label=delta_input.parent_revision_label,
            child_revision_label=child_label,
            expected_offer_header_revision_label=child_label,
            trigger_regime=delta_input.trigger_regime,
            preemption_epoch=delta_input.preemption_epoch,
            parent_tag_count=len(parent_tags_set),
            child_tag_count=len(child_tags_set),
            added_tag_numbers=added_tags,
            removed_tag_numbers=removed_tags,
            modified_tag_numbers=modified_tags,
            non_coded_option_deltas=non_coded_labels,
            stale_pin_ids=tuple(sorted(stale_pin_ids)),
            purged_tombstone_count=delta_input.purged_tombstone_count,
        )
        return fork_outcome, parity_receipt

    async def fork_quote_revision_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        quote_case_uuid: UUID,
        source_revision_label: str,
        expected_v_live: CompositeVersionVector,
        addendum_artifacts: tuple[UploadedArtifactDescriptor, ...],
        fork_rationale: str = "",
    ) -> RevisionForkReceipt:
        """Execute IN_FLIGHT_PRE_S8 preemption on S2..S7 or POST_S8_FORK R(n+1) creation on S8."""
        self._assert_author_permission(principal)
        tenant_id_vo = TenantId.from_any(principal.tenant_id)
        snap = await self._case_repository.load_case_for_turn_async(
            tenant_id=tenant_id_vo,
            quote_case_uuid=quote_case_uuid,
            revision_label=source_revision_label,
        )
        if snap is None:
            raise LookupError(f"QUOTE_CASE_REVISION_NOT_FOUND:{quote_case_uuid}:{source_revision_label}")

        if snap.v_live != expected_v_live:
            raise ValueError(
                f"OCC_VERSION_VECTOR_MISMATCH_ON_FORK:expected={expected_v_live.as_tuple()},"
                f"server={snap.v_live.as_tuple()}"
            )

        carried_groups, invalidated_groups = _derive_addendum_group_partition(
            prior_envelope=snap.latest_glassbox_envelope,
            addendum_artifacts=addendum_artifacts,
            fork_rationale=fork_rationale,
        )

        # Regime 1: In-flight preemption (S2..S7) — zero fake S8 snapshots, bump preemption_epoch in place.
        if snap.lifecycle_stage in IN_FLIGHT_PREEMPTABLE_STAGES:
            if snap.epoch_pin is None:
                raise PermissionError("PRE_E0_CASE_AWAITING_INITIAL_EPOCH_SEAL")
            new_preemption_epoch = validate_in_flight_preemption(
                snap.lifecycle_stage,
                snap.preemption_epoch,
            )
            delta_input = RevisionDeltaComputationInput(
                parent_snapshot_id=f"{quote_case_uuid}:{source_revision_label}:t{snap.turn_seq}",
                parent_revision_label=source_revision_label,
                prior_v_live=expected_v_live,
                pinned_epoch_sha256=snap.epoch_pin.pinned_epoch_sha256,
                prior_ratified_holds=(),
                delta_classification=RevisionDeltaClassification.MONOTONIC_NARROWING,
                parent_tag_numbers=(),
                child_tag_numbers=(),
                non_coded_option_delta_tuples=tuple(
                    (art.sha256[:12], "ADDENDUM_ARTIFACT", art.original_filename, None)
                    for art in addendum_artifacts
                ),
                trigger_regime=RevisionTriggerRegime.IN_FLIGHT_PRE_S8,
                preemption_epoch=new_preemption_epoch,
            )
            _fork_outcome, parity_receipt = self.evaluate_revision_parity_and_pin_deltas(delta_input)

            next_v_live = expected_v_live.bump_slot("v_intake")
            next_stage = (
                LifecycleStage.S4_TECHNICAL_SYNTHESIS_DRAFT
                if snap.lifecycle_stage is not LifecycleStage.S2_CLASSIFIED_AND_TRIAGED
                else LifecycleStage.S2_CLASSIFIED_AND_TRIAGED
            )
            prior_env = snap.latest_glassbox_envelope
            prior_citations = prior_env.causal_citations if prior_env is not None else ()
            citation_receipts = tuple(
                VerifiedBuyerCitationReceipt(
                    citation=cite,
                    airlock_disposition_admitted=True,
                    post_ocr_state_admitted=True,
                    uses_redacted_chiral_projection=(cite.source_kind is EvidenceSourceKind.BUYER_ARTIFACT),
                )
                for cite in prior_citations
            )
            summary_line = (
                f"In-flight preemption bumped preemption_epoch={new_preemption_epoch} on "
                f"{source_revision_label} with {len(addendum_artifacts)} addendum artifact(s)."
            )
            preempt_envelope = self._glassbox_compiler.compile_turn_envelope(
                quote_case_uuid=quote_case_uuid,
                revision_label=source_revision_label,
                turn_seq=snap.turn_seq + 1,
                v_live=next_v_live,
                turn_status=TurnExecutionStatus.SUPERSEDED_IN_FLIGHT,
                deterministic_summary_lines=(summary_line,),
                citation_receipts=citation_receipts,
                physics_proofs=prior_env.physics_proofs if prior_env is not None else (),
                applied_feedback_learnings=prior_env.applied_feedback_learnings if prior_env is not None else (),
                what_agent_plans_next="Re-evaluate invalidated specification groups under updated preemption epoch.",
                prioritized_human_actions=prior_env.prioritized_human_actions if prior_env is not None else (),
                blind_spot_radar=prior_env.blind_spot_radar if prior_env is not None else (),
            )
            sub_digest_bytes = canonicalize_jcs_bytes(
                {
                    "addendum_sha256s": [art.sha256 for art in addendum_artifacts],
                    "fork_rationale": fork_rationale,
                    "new_preemption_epoch": new_preemption_epoch,
                    "parity_header_rev": parity_receipt.expected_offer_header_revision_label,
                    "quote_case_uuid": str(quote_case_uuid),
                    "revision_label": source_revision_label,
                    "trigger_regime": "IN_FLIGHT_PRE_S8",
                }
            )
            sub_digest_sha = hashlib.sha256(sub_digest_bytes).hexdigest()
            notary_key_id, _pub_hex, sig_hex = self._worm_notary.sign_jcs_payload_raw(sub_digest_bytes)
            updated_sub = UpdatedQuoteSubAggregates(
                next_v_live=next_v_live,
                next_turn_status=TurnExecutionStatus.SUPERSEDED_IN_FLIGHT,
                next_lifecycle_stage=next_stage,
                expected_preemption_epoch=snap.preemption_epoch,
                notary_key_id=notary_key_id,
                notary_ed25519_sig_hex=sig_hex,
                mutated_spec_group_ids=invalidated_groups,
                sub_aggregate_digest_sha256=sub_digest_sha,
                worm_entry_kind="IN_FLIGHT_PREEMPTION_COMMIT",
                proposer_auth_mode=principal.auth_scheme,
                expected_prev_worm_sha256=snap.latest_worm_chain_sha256,
            )
            idem_key = hashlib.sha256(
                f"preempt:{quote_case_uuid}:{source_revision_label}:{snap.turn_seq}:{new_preemption_epoch}".encode(
                    "utf-8"
                )
            ).hexdigest()
            commit_receipt = await self._case_repository.commit_copilot_turn_cas_async(
                tenant_id=tenant_id_vo,
                quote_case_uuid=quote_case_uuid,
                revision_label=source_revision_label,
                expected_v_live=expected_v_live,
                expected_turn_seq=snap.turn_seq,
                lease_token=self._default_lease_token,
                updated_sub_aggregates=updated_sub,
                glassbox_envelope=preempt_envelope,
                idempotency_key=idem_key,
            )
            if not commit_receipt.committed:
                raise ValueError(
                    f"IN_FLIGHT_PREEMPTION_COMMIT_CONFLICT:{commit_receipt.conflict_code or 'CONFLICT'}"
                )
            if self._supersede_jobs_fn is not None:
                await self._supersede_jobs_fn(
                    tenant_id=principal.tenant_id,
                    quote_case_uuid=quote_case_uuid,
                    revision_label=source_revision_label,
                    min_active_preemption_epoch=new_preemption_epoch,
                )
            return RevisionForkReceipt(
                quote_case_uuid=quote_case_uuid,
                source_revision_label=source_revision_label,
                target_revision_label=source_revision_label,
                trigger_regime="IN_FLIGHT_PRE_S8",
                new_preemption_epoch=new_preemption_epoch,
                carried_forward_group_ids=carried_groups,
                invalidated_group_ids=invalidated_groups,
                committed_wal_lsn=commit_receipt.committed_wal_lsn or snap.committed_wal_lsn,
                created_at_utc=datetime.now(timezone.utc),
            )

        # Regime 2: Post-S8 frozen addendum fork -> Harel S8 -> S9 -> S4 + < 2ms Epoch Fence + child revision seed.
        if snap.lifecycle_stage is LifecycleStage.S8_FROZEN_PROPOSAL_ISSUED:
            if snap.epoch_pin is None:
                raise PermissionError("PRE_E0_CASE_AWAITING_INITIAL_EPOCH_SEAL")
            HarelLifecycleStatechart.validate_transition(
                LifecycleStage.S8_FROZEN_PROPOSAL_ISSUED,
                LifecycleStage.S9_ADDENDUM_REVISION_FORK,
            )
            HarelLifecycleStatechart.validate_transition(
                LifecycleStage.S9_ADDENDUM_REVISION_FORK,
                LifecycleStage.S4_TECHNICAL_SYNTHESIS_DRAFT,
            )

            if self._epoch_fence_port is not None:
                fence_ctx = await self._epoch_fence_port.load_active_epoch_fence_context_ro_async(
                    tenant_id=tenant_id_vo,
                    quote_case_uuid=quote_case_uuid,
                    revision_label=source_revision_label,
                )
            else:
                default_lines, default_digests = _build_default_lines_from_pin(snap.epoch_pin)
                fence_ctx = ActiveEpochFenceContext(
                    active_tenant_activation_seq=snap.epoch_pin.pinned_activation_seq,
                    active_epoch_pin=snap.epoch_pin,
                    line_checks=default_lines,
                    line_leaf_digests=default_digests,
                )

            fence_verdict: QuoteCommitEpochFenceVerdict = evaluate_hybrid_quote_commit_epoch_fence(
                quote_pinned_activation_seq=snap.epoch_pin.pinned_activation_seq,
                active_tenant_activation_seq=fence_ctx.active_tenant_activation_seq,
                lines=fence_ctx.line_checks,
                line_leaf_digests=fence_ctx.line_leaf_digests,
                pinned_epoch_is_revoked=snap.epoch_pin.pinned_epoch_is_revoked,
                transition_kind=QuoteCommitTransitionKind.FORK_ADDENDUM_REVISION,
                quote_validity_expired=fence_ctx.quote_validity_expired,
                recalled_families=fence_ctx.recalled_families,
                recalled_family_tokens=fence_ctx.recalled_family_tokens,
                recalled_family_leaf_digests=fence_ctx.recalled_family_leaf_digests,
                discontinued_families=fence_ctx.discontinued_families,
                supersession_remedy_pairs=fence_ctx.supersession_remedy_pairs,
            )
            if not fence_verdict.export_commit_allowed:
                raise PermissionError(
                    f"FORK_EPOCH_FENCE_BLOCKED:{fence_verdict.http_error_code or 'EPOCH_FENCE_DENIED'}:"
                    f"blocked_lines={fence_verdict.blocked_line_numbers}"
                )

            child_epoch_pin = fence_ctx.active_epoch_pin or snap.epoch_pin
            delta_input = RevisionDeltaComputationInput(
                parent_snapshot_id=f"{quote_case_uuid}:{source_revision_label}:t{snap.turn_seq}",
                parent_revision_label=source_revision_label,
                prior_v_live=expected_v_live,
                pinned_epoch_sha256=child_epoch_pin.pinned_epoch_sha256,
                prior_ratified_holds=(),
                delta_classification=RevisionDeltaClassification.MONOTONIC_NARROWING,
                parent_tag_numbers=(),
                child_tag_numbers=(),
                non_coded_option_delta_tuples=tuple(
                    (art.sha256[:12], "ADDENDUM_ARTIFACT", art.original_filename, None)
                    for art in addendum_artifacts
                ),
                trigger_regime=RevisionTriggerRegime.POST_S8_FORK,
                preemption_epoch=1,
            )
            fork_outcome, _parity_receipt = self.evaluate_revision_parity_and_pin_deltas(delta_input)

            case_record = QuoteCaseCreationRecord(
                quote_case_uuid=quote_case_uuid,
                external_case_ref=snap.external_case_ref,
                enquiry_title=fork_rationale.strip()[:512] or f"Addendum {fork_outcome.new_revision_label}",
                customer_name_display="ADDENDUM_REVISION_HOLDER",
                created_by_entra_oid=principal.entra_oid,
            )
            revision_seed = QuoteRevisionSeedRecord(
                revision_label=fork_outcome.new_revision_label,
                epoch_pin=child_epoch_pin,
                parent_revision_label=source_revision_label,
                trigger_regime="POST_S8_FORK",
            )
            head_receipt = await self._case_repository.create_or_import_case_async(
                tenant_id=tenant_id_vo,
                case_record=case_record,
                initial_revision=revision_seed,
            )
            return RevisionForkReceipt(
                quote_case_uuid=quote_case_uuid,
                source_revision_label=source_revision_label,
                target_revision_label=head_receipt.revision_label,
                trigger_regime="POST_S8_FORK",
                new_preemption_epoch=head_receipt.preemption_epoch,
                carried_forward_group_ids=carried_groups,
                invalidated_group_ids=invalidated_groups,
                committed_wal_lsn=head_receipt.committed_wal_lsn,
                created_at_utc=head_receipt.created_at_utc,
            )

        raise LifecycleTransitionError(
            f"REVISION_FORK_FORBIDDEN_AT_STAGE:{snap.lifecycle_stage.value}:"
            "requires IN_FLIGHT_PRE_S8 (S2..S7) or POST_S8_FORK (S8_FROZEN_PROPOSAL_ISSUED)"
        )


__all__: tuple[str, ...] = (
    "ActiveEpochFenceContext",
    "ForkEpochFenceReadPort",
    "ForkQuoteRevisionUseCase",
    "RevisionDeltaComputationInput",
)

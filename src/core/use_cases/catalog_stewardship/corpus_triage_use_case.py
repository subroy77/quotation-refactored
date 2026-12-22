"""Ring 3B Use Case: Lock-Free Corpus Triage, CAS Slice Staging & Non-Destructive UPG-02 Re-Triage.

Orchestrates lock-free corpus classification over `CatalogCorpusTriagePort` followed by
`< 25 ms` sorted advisory-lock CAS slice staging over `CorpusTriageRepositoryPort`,
optional `SINGLE_ITEM_STP` promotion over `CohortBarrierRepositoryPort`, and `UPG-02`
zero-OCR re-triage diff workflows (`0` SQL, `0` floats, `0` Any).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
from decimal import Decimal
import hashlib
import time
from uuid import UUID

from src.core.contexts.catalog_stewardship.ingestion.brand_watermark_policy import (
    resolve_cover_title,
)
from src.core.contexts.catalog_stewardship.ingestion.corpus_triage_policy import (
    ArtifactTriageDigestInput,
    BatchTriageQueueSnapshot,
    ReadyTriagePageSnapshot,
    SourceTriageProposal,
    StewardTriageReproposalResult,
    StewardTriageResolutionCommand,
    TriageOutcomeStatus,
    detect_cohort_c1_overlaps_and_clamp,
    is_proposal_green_auto_stageable,
)
from src.core.ports.driven.bundle_and_retrieval_ports import DirectCatalogJobWakeupPort
from src.core.ports.driven.cohort_discovery_ports import CohortBarrierRepositoryPort
from src.core.ports.driven.corpus_triage_ports import (
    CatalogCorpusTriagePort,
    CorpusTriageRepositoryPort,
    StaleTriageEpochError,
    StewardTriageResolutionOutcome,
)
from src.core.ports.driven.studio_lifecycle_ports import SupplyGlassboxAdvisoryPort
from src.core.ports.driving.catalog_ingestion_driving_ports import CorpusTriageUseCasePort
from src.core.shared_kernel.identity_and_governance import (
    AuthenticatedPrincipal,
    SystemPermission,
)
from src.core.shared_kernel.primitives import JsonObject, JsonValue
from src.core.shared_kernel.spatial import NormalizedBBoxBps
from src.core.shared_kernel.supply.supply_advisory_contracts import (
    AdvisoryActorRole,
    AdvisoryGroundingStatus,
    AdvisoryQuotaPoolCode,
    CopilotAdvisoryAuditRecord,
    SupplyAdvisoryMode,
)
from src.core.shared_kernel.supply.supply_cover_noise_contracts import (
    CorpusCoverFrequencySnapshot,
    CoverAnchorCandidate,
    TenantCoverNoisePolicy,
)
from src.core.shared_kernel.supply.supply_triage_contracts import (
    DirectArmWakeupReceiptDto,
    DirectWakeupJobKind,
    TriageReanalysisCandidateDiffDto,
    TriageReanalysisCommitRequestDto,
    TriageReanalysisDiffSummaryDto,
    TriageReanalysisRequestDto,
    TriageReanalysisRunReceiptDto,
    TriageReanalysisRunStatus,
    validate_reanalysis_commit_cas,
)
from src.core.shared_kernel.worm_ledger import canonicalize_jcs_bytes


@dataclass(frozen=True, slots=True)
class CorpusTriageRunReport:
    """Summary returned by one lock-free corpus triage + CAS slice staging pass."""

    tenant_id: str
    batch_id: str | None
    adapter_name: str
    evaluated_count: int
    green_auto_staged_count: int
    amber_parked_count: int
    overlap_cluster_count: int
    epoch_race_demoted_count: int
    quarantined_count: int
    outbox_rows_emitted_count: int = 0
    stp_committed_count: int = 0

    def to_dict(self) -> dict[str, JsonValue]:
        return {
            "tenant_id": self.tenant_id,
            "batch_id": self.batch_id,
            "adapter_name": self.adapter_name,
            "evaluated_count": self.evaluated_count,
            "green_auto_staged_count": self.green_auto_staged_count,
            "amber_parked_count": self.amber_parked_count,
            "overlap_cluster_count": self.overlap_cluster_count,
            "epoch_race_demoted_count": self.epoch_race_demoted_count,
            "quarantined_count": self.quarantined_count,
            "outbox_rows_emitted_count": self.outbox_rows_emitted_count,
            "stp_committed_count": self.stp_committed_count,
        }


def _apply_corpus_cover_title_resolution(
    digest: ArtifactTriageDigestInput,
    proposal: SourceTriageProposal,
    cover_frequency_snapshot: CorpusCoverFrequencySnapshot | None,
    tenant_cover_policy: TenantCoverNoisePolicy | None,
) -> SourceTriageProposal:
    if cover_frequency_snapshot is None:
        return proposal
    p1 = next((p for p in digest.pages if p.unit_index == 1), None)
    if p1 is None:
        return proposal
    cands: list[CoverAnchorCandidate] = []
    for idx_a, anc in enumerate(p1.anchors):
        lex = anc.block_lexorank or f"p1-a{idx_a:04d}"
        cands.append(
            CoverAnchorCandidate(
                anchor_id=lex,
                page_number=1,
                block_lexorank=lex,
                bbox_bps=NormalizedBBoxBps(1000, 1500 + idx_a * 400, 8500, 1850 + idx_a * 400),
                raw_line_text=anc.markdown_preview,
            )
        )
    if not cands:
        return proposal
    res = resolve_cover_title(
        page1_candidates=tuple(cands),
        policy=tenant_cover_policy or TenantCoverNoisePolicy(brand_watermark_stop_phrases=()),
        corpus_freq=cover_frequency_snapshot,
    )
    if res.clamped_to_amber and not proposal.cover_title_clamped_to_amber:
        reasons = tuple(dict.fromkeys([*proposal.clamp_reasons, "COVER_TITLE_LOGO_ONLY_AMBER_CLAMP"]))
        return replace(
            proposal,
            clamp_reasons=reasons,
            cover_title_clamped_to_amber=True,
        )
    return proposal


async def run_corpus_triage_and_slice_staging(
    triage_repo: CorpusTriageRepositoryPort,
    triage_agent: CatalogCorpusTriagePort,
    *,
    tenant_id: UUID,
    batch_id: UUID | None = None,
    artifact_ids: Sequence[UUID] | None = None,
    include_already_triaged: bool = False,
    barrier_repo: CohortBarrierRepositoryPort | None = None,
    max_items: int | None = None,
    cover_frequency_snapshot: CorpusCoverFrequencySnapshot | None = None,
    tenant_cover_policy: TenantCoverNoisePolicy | None = None,
) -> CorpusTriageRunReport:
    """Executes lock-free corpus triage classification followed by `< 25 ms` CAS slice commits."""
    digests = await triage_repo.load_triage_digest_inputs(
        tenant_id,
        batch_id=batch_id,
        artifact_ids=artifact_ids,
        include_already_triaged=include_already_triaged,
        max_items=max_items,
    )
    if not digests:
        outbox_cnt = await triage_repo.count_outbox_rows_for_tenant(tenant_id, batch_id=batch_id)
        return CorpusTriageRunReport(
            tenant_id=str(tenant_id),
            batch_id=str(batch_id) if batch_id else None,
            adapter_name=triage_agent.adapter_name,
            evaluated_count=0,
            green_auto_staged_count=0,
            amber_parked_count=0,
            overlap_cluster_count=0,
            epoch_race_demoted_count=0,
            quarantined_count=0,
            outbox_rows_emitted_count=outbox_cnt,
        )

    raw_proposals = [await triage_agent.propose_triage(d) for d in digests]
    enriched_proposals = [
        _apply_corpus_cover_title_resolution(d, p, cover_frequency_snapshot, tenant_cover_policy)
        for d, p in zip(digests, raw_proposals, strict=True)
    ]
    existing_slices = digests[0].existing_active_slices
    clamped_proposals, conflicting_keys = detect_cohort_c1_overlaps_and_clamp(
        enriched_proposals,
        existing_slices,
    )

    green_cnt = 0
    amber_cnt = 0
    race_demoted_cnt = 0
    quarantined_cnt = 0
    stp_committed_cnt = 0
    running_family_epochs: dict[str, int] = {}

    for digest, proposal in zip(digests, clamped_proposals, strict=True):
        effective_basis_epochs: dict[str, int] = dict(digest.basis_family_epochs)
        for fam, live_ep in running_family_epochs.items():
            if fam in effective_basis_epochs or any(
                s.target_family_code.strip().upper() == fam for s in proposal.proposed_slices
            ):
                effective_basis_epochs[fam] = max(effective_basis_epochs.get(fam, 0), live_ep)

        if is_proposal_green_auto_stageable(proposal):
            outcome = await triage_repo.commit_green_slices_cas(
                tenant_id=tenant_id,
                job_id=UUID(digest.job_id),
                artifact_id=UUID(digest.artifact_id),
                extraction_gen=digest.extraction_gen,
                proposal=proposal,
                basis_family_epochs=effective_basis_epochs,
            )
            if outcome.committed:
                green_cnt += 1
                if outcome.updated_family_epochs:
                    for fam_k, new_ep in outcome.updated_family_epochs.items():
                        running_family_epochs[str(fam_k)] = max(running_family_epochs.get(str(fam_k), 0), int(new_ep))
                if barrier_repo is not None:
                    stp_emitted = await barrier_repo.commit_single_item_stp_if_eligible(
                        tenant_id=tenant_id,
                        job_id=UUID(digest.job_id),
                        artifact_id=UUID(digest.artifact_id),
                    )
                    if stp_emitted > 0:
                        stp_committed_cnt += 1
            else:
                race_demoted_cnt += 1
                amber_cnt += 1
        else:
            reason_code = (
                proposal.invariant_violations[0]
                if proposal.invariant_violations
                else (
                    proposal.clamp_reasons[0]
                    if proposal.clamp_reasons
                    else "BELOW_9500_BPS_AUTO_STAGE_THRESHOLD"
                )
            )
            await triage_repo.park_amber_triage_proposal(
                tenant_id=tenant_id,
                job_id=UUID(digest.job_id),
                artifact_id=UUID(digest.artifact_id),
                proposal=proposal,
                reason_code=reason_code,
            )
            amber_cnt += 1
            if proposal.outcome_status != TriageOutcomeStatus.PROPOSED_CLEAN:
                quarantined_cnt += 1

    outbox_cnt = await triage_repo.count_outbox_rows_for_tenant(tenant_id, batch_id=batch_id)
    return CorpusTriageRunReport(
        tenant_id=str(tenant_id),
        batch_id=str(batch_id) if batch_id else None,
        adapter_name=triage_agent.adapter_name,
        evaluated_count=len(digests),
        green_auto_staged_count=green_cnt,
        amber_parked_count=amber_cnt,
        overlap_cluster_count=len(conflicting_keys),
        epoch_race_demoted_count=race_demoted_cnt,
        quarantined_count=quarantined_cnt,
        outbox_rows_emitted_count=outbox_cnt,
        stp_committed_count=stp_committed_cnt,
    )


class CorpusTriageUseCase(CorpusTriageUseCasePort):
    """Stateless Use Case implementing `CorpusTriageUseCasePort` over `CorpusTriageRepositoryPort`."""

    def __init__(
        self,
        *,
        triage_repo: CorpusTriageRepositoryPort,
        triage_agent: CatalogCorpusTriagePort,
        barrier_repo: CohortBarrierRepositoryPort | None = None,
        job_wakeup: DirectCatalogJobWakeupPort | None = None,
        advisory_port: SupplyGlassboxAdvisoryPort | None = None,
    ) -> None:
        self._triage_repo = triage_repo
        self._triage_agent = triage_agent
        self._barrier_repo = barrier_repo
        self._job_wakeup = job_wakeup
        self._advisory_port = advisory_port

    async def run_corpus_triage_pass(
        self,
        tenant_id: UUID,
        *,
        batch_id: UUID | None = None,
        artifact_ids: Sequence[UUID] | None = None,
        include_already_triaged: bool = False,
        max_items: int | None = None,
        cover_frequency_snapshot: CorpusCoverFrequencySnapshot | None = None,
        tenant_cover_policy: TenantCoverNoisePolicy | None = None,
    ) -> JsonObject:
        report = await run_corpus_triage_and_slice_staging(
            self._triage_repo,
            self._triage_agent,
            tenant_id=tenant_id,
            batch_id=batch_id,
            artifact_ids=artifact_ids,
            include_already_triaged=include_already_triaged,
            barrier_repo=self._barrier_repo,
            max_items=max_items,
            cover_frequency_snapshot=cover_frequency_snapshot,
            tenant_cover_policy=tenant_cover_policy,
        )
        return report.to_dict()

    async def enqueue_triage_reanalysis_async(
        self,
        principal: AuthenticatedPrincipal,
        *,
        request: TriageReanalysisRequestDto,
    ) -> TriageReanalysisRunReceiptDto:
        if not principal.has_permission(SystemPermission.CURATE_GRAMMAR_PREFERENCES_AND_TEMPLATES):
            raise PermissionError("CATALOG_STEWARD permission required to enqueue UPG-02 re-triage.")
        if request.tenant_id != principal.tenant_id:
            raise PermissionError("TENANT_ISOLATION_VIOLATION: request.tenant_id mismatch.")

        if request.expected_family_epochs:
            fams = tuple(fam for fam, _ in request.expected_family_epochs)
            live_pairs = await self._triage_repo.read_family_epoch_pairs_unlocked(
                principal.tenant_id,
                fams,
            )
            cas_ok, stale_fams = validate_reanalysis_commit_cas(
                request.expected_family_epochs,
                live_pairs,
            )
            if not cas_ok:
                raise StaleTriageEpochError(
                    "STALE_FAMILY_EPOCH_ON_RETRIAGE_ENQUEUE",
                    stale_families=stale_fams,
                    current_family_epochs=dict(live_pairs),
                )

        run_id, enqueued_count, affected_batches, wal_lsn = await self._triage_repo.enqueue_triage_reanalysis_run(
            request=request,
            requested_by_oid=principal.entra_oid,
            w3c_traceparent="",
        )
        dispatched = False
        debounced = True
        if self._job_wakeup is not None:
            dispatched = await self._job_wakeup.request_debounced_job_start_async(
                tenant_id=principal.tenant_id,
                job_kind=DirectWakeupJobKind.CORPUS_TRIAGE_REANALYZE.value,
                monotonic_now_seconds=Decimal(str(int(time.monotonic()))),
            )
            debounced = not dispatched

        wakeup_receipt = DirectArmWakeupReceiptDto(
            tenant_id=principal.tenant_id,
            job_kind=DirectWakeupJobKind.CORPUS_TRIAGE_REANALYZE,
            dispatched=dispatched,
            debounced=debounced,
            target_resource_id=None,
            http_status_code=202 if dispatched else None,
        )
        return TriageReanalysisRunReceiptDto(
            reanalysis_run_id=run_id,
            tenant_id=principal.tenant_id,
            scope=request.scope,
            job_kind=request.job_kind,
            status=TriageReanalysisRunStatus.QUEUED,
            http_status_code=202,
            enqueued_artifact_count=enqueued_count,
            affected_batch_ids=affected_batches,
            arm_wakeup_receipt=wakeup_receipt,
            committed_wal_lsn=wal_lsn,
        )

    async def get_triage_reanalysis_diff_summary_async(
        self,
        principal: AuthenticatedPrincipal,
        *,
        reanalysis_run_id: UUID,
    ) -> tuple[TriageReanalysisDiffSummaryDto, tuple[TriageReanalysisCandidateDiffDto, ...]]:
        return await self._triage_repo.load_non_destructive_retriage_candidates(
            principal.tenant_id,
            reanalysis_run_id=reanalysis_run_id,
        )

    async def commit_triage_reanalysis_candidates_async(
        self,
        principal: AuthenticatedPrincipal,
        *,
        command: TriageReanalysisCommitRequestDto,
    ) -> StewardTriageResolutionOutcome:
        if not principal.has_permission(SystemPermission.CURATE_GRAMMAR_PREFERENCES_AND_TEMPLATES):
            raise PermissionError("CATALOG_STEWARD permission required to commit UPG-02 re-triage candidates.")
        if command.tenant_id != principal.tenant_id:
            raise PermissionError("TENANT_ISOLATION_VIOLATION: command.tenant_id mismatch.")
        return await self._triage_repo.commit_reanalysis_candidates_cas(
            tenant_id=principal.tenant_id,
            steward_oid=principal.entra_oid,
            steward_display=principal.display_name,
            roles_exercised=tuple(sorted(r.value for r in principal.effective_roles)),
            command=command,
        )

    async def get_batch_triage_queue(
        self,
        tenant_id: UUID,
        *,
        batch_id: UUID | None = None,
        include_green: bool = True,
    ) -> BatchTriageQueueSnapshot:
        return await self._triage_repo.get_batch_triage_queue(
            tenant_id,
            batch_id=batch_id,
            include_green=include_green,
        )

    async def list_ready_triage_page(
        self,
        tenant_id: UUID,
        *,
        batch_id: UUID | None = None,
        limit: int = 50,
        offset: int = 0,
        search_query: str | None = None,
        status_filter: str = "all",
        role_filter: str | None = None,
        group_by: str = "family",
    ) -> ReadyTriagePageSnapshot:
        return await self._triage_repo.list_ready_triage_page(
            tenant_id,
            batch_id=batch_id,
            limit=limit,
            offset=offset,
            search_query=search_query,
            status_filter=status_filter,
            role_filter=role_filter,
            group_by=group_by,
        )

    async def resolve_steward_triage(
        self,
        principal: AuthenticatedPrincipal,
        *,
        command: StewardTriageResolutionCommand,
    ) -> StewardTriageResolutionOutcome:
        return await self._triage_repo.resolve_steward_triage_cas(
            tenant_id=principal.tenant_id,
            steward_oid=principal.entra_oid,
            steward_display=principal.display_name,
            roles_exercised=tuple(sorted(r.value for r in principal.effective_roles)),
            command=command,
        )

    async def enqueue_corpus_triage_job(
        self,
        tenant_id: UUID,
        *,
        batch_id: UUID | None = None,
    ) -> tuple[int, tuple[str, ...]]:
        return await self._triage_repo.enqueue_corpus_triage_job(
            tenant_id,
            batch_id=batch_id,
        )

    async def ask_or_repropose_steward_triage(
        self,
        principal: AuthenticatedPrincipal,
        *,
        job_id: UUID,
        steward_instruction: str,
        w3c_traceparent: str | None = None,
    ) -> StewardTriageReproposalResult:
        """Bounded zero-write Steward 'Ask / Re-propose' pass (`SET LOCAL READ ONLY` context + advisory audit only)."""
        if not (
            principal.has_permission(SystemPermission.RATIFY_STANDARD_TRIAGE_PIN)
            or principal.has_permission(SystemPermission.CURATE_GRAMMAR_PREFERENCES_AND_TEMPLATES)
        ):
            raise PermissionError(
                "CATALOG_STEWARD permission required for Stage W5 Ask / Re-propose."
            )
        clean_instr = steward_instruction.strip()
        if len(clean_instr) < 3 or len(clean_instr) > 1200:
            raise ValueError("STEWARD_INSTRUCTION_LENGTH_OUT_OF_RANGE")
        if self._advisory_port is None:
            raise RuntimeError("SUPPLY_GLASSBOX_ADVISORY_PORT_UNAVAILABLE")

        ctx = await self._triage_repo.load_job_triage_advisory_context_ro_async(
            principal.tenant_id,
            job_id=job_id,
        )
        if ctx is None:
            raise KeyError(f"TRIAGE_JOB_NOT_FOUND:{job_id}")

        result = await self._advisory_port.propose_steward_triage_reproposal_async(
            tenant_id=principal.tenant_id,
            job_id=job_id,
            digest=ctx.digest_input,
            current_proposal=ctx.current_proposal,
            steward_instruction=clean_instr,
            w3c_traceparent=w3c_traceparent,
        )
        cited_ranks = tuple(
            dict.fromkeys(
                r
                for sl in result.proposed_slices
                for r in sl.cited_block_lexoranks
                if r
            )
        )
        cit_count = min(32, len(cited_ranks))
        question_sha = hashlib.sha256(clean_instr.encode("utf-8")).hexdigest()
        response_sha = hashlib.sha256(
            canonicalize_jcs_bytes(
                {
                    "advisory_event_id": str(result.advisory_event_id),
                    "job_id": result.job_id,
                    "triage_rationale_summary": result.triage_rationale_summary,
                    "proposed_slices": [s.to_dict() for s in result.proposed_slices],
                }
            )
        ).hexdigest()
        audit_rec = CopilotAdvisoryAuditRecord(
            advisory_event_id=result.advisory_event_id,
            tenant_id=principal.tenant_id,
            actor_entra_oid=principal.entra_oid,
            actor_role=AdvisoryActorRole.CATALOG_STEWARD,
            advisory_mode=SupplyAdvisoryMode.TRIAGE_STEWARD_REPROPOSAL_AUDIT,
            family_code=ctx.family_code,
            expected_family_epoch=ctx.expected_family_epoch,
            grounding_status=(
                AdvisoryGroundingStatus.GROUNDED_CITED
                if cit_count >= 1
                else AdvisoryGroundingStatus.UNVERIFIED_ABSTAIN
            ),
            quota_pool=AdvisoryQuotaPoolCode.INTERACTIVE_LIVE_75_PCT,
            model_slot_used=result.model_slot_used,
            critic_slot_used=None,
            citation_count=cit_count,
            normative_citation_count=0,
            prompt_tokens=max(0, int(result.prompt_tokens)),
            completion_tokens=max(0, int(result.completion_tokens)),
            question_sha256=question_sha,
            response_jcs_sha256=response_sha,
            zero_auto_write_attested=True,
            w3c_traceparent=w3c_traceparent,
        )
        await self._triage_repo.record_triage_advisory_audit_async(audit=audit_rec)
        return result


__all__ = [
    "CorpusTriageRunReport",
    "CorpusTriageUseCase",
    "run_corpus_triage_and_slice_staging",
]

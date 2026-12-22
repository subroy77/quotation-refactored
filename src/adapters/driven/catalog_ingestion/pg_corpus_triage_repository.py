"""PostgreSQL 16 & In-Memory Stage W5/W6a Triage, Virtual Slice & Ed25519 Pin Repository (`Q-S1P-03` / `Q-S1P-16`).

Coordinates (`RULE-03`):
- [Row 1: System of Record + Row 3: System of State & Flow + Row 5: System of Compliance x Col 1: Native PG16 (`005`)]
- Is It a Sidecar?: NO (`0` sidecars; lock-free W5 reads + `< 25 ms` W6a sorted 64-bit `pg_advisory_xact_lock` CAS).
"""

from __future__ import annotations

import asyncio
from dataclasses import asdict, replace
from datetime import datetime, timedelta, timezone
from enum import Enum
import hashlib
import json
import re
from typing import Any, Mapping, Sequence
from uuid import NAMESPACE_URL, UUID, uuid4, uuid5

from src.adapters.driven.db.pg_pool import require_pg_pool, tenant_scoped_read_tx, tenant_scoped_tx
from src.core.shared_kernel.supply.supply_triage_contracts import (
    CorpusReTriageScope,
    CorpusTriageProposalDto,
    SupplyReanalysisJobKind,
    TRIAGE_PROPOSAL_INLINE_MAX_BYTES,
    TriageExecutionDispatchMode,
    TriageLeaseClaimToken,
    TriageProposalBlobClaimCheckRef,
    TriageReanalysisCandidateDiffDto,
    TriageReanalysisCandidateDisposition,
    TriageReanalysisCommitRequestDto,
    TriageReanalysisDiffSummaryDto,
    TriageReanalysisRequestDto,
    build_triage_reanalysis_diff_summary,
    compute_triage_proposal_blob_key,
)
from src.core.contexts.catalog_stewardship.ingestion.corpus_triage_policy import (
    MAX_ERROR_DETAIL_JSON_BYTES,
    AnchorDigestSnippet,
    ArtifactTriageDigestInput,
    BatchTriageQueueSnapshot,
    CommittedSourceSliceRecord,
    ExistingActiveSliceSummary,
    OverlapResolutionMode,
    PageTriageDigestSnippet,
    ProposedArtifactSlice,
    ReadyTriageFamilyFacet,
    ReadyTriagePageSnapshot,
    SliceAuthorityRole,
    SliceLifecycleStatus,
    SliceTopology,
    SourceTriageProposal,
    StewardTriagePinRecord,
    StewardTriageResolutionCommand,
    TriageExplainabilityProvenance,
    TriageOverlapConflictGroup,
    TriageQueueItemCard,
    build_steward_triage_pin_jcs_payload,
    recommend_overlap_resolution_mode,
    validate_steward_resolution_command,
)
from src.core.contexts.catalog_stewardship.ingestion.upload_contracts import SupplyIngestionJobStatus
from src.core.ports.driven.corpus_triage_ports import (
    GreenSliceCommitOutcome,
    StaleTriageEpochError,
    StewardTriageAdvisoryContext,
    StewardTriageResolutionOutcome,
    CorpusTriageRepositoryPort,
)
from src.core.shared_kernel.supply.supply_advisory_contracts import (
    AdvisoryQuotaPoolCode,
    CopilotAdvisoryAuditRecord,
    LIVE_DEMAND_PLANE_QUOTA_POOL_NAME,
)

# Canonical Stage W6a sorted 64-bit advisory lock SQL (`Q-S1P-03` / `D5 Option 1`)
SQL_SET_LOCAL_LOCK_TIMEOUT = "SET LOCAL lock_timeout = '2000ms'"
SQL_ACQUIRE_SORTED_FAMILY_ADVISORY_LOCKS = """
SELECT pg_advisory_xact_lock(hashtextextended(%s || ':' || fam, 0))
  FROM unnest(%s::text[]) AS fam
 ORDER BY fam ASC
"""


TRIAGE_PROPOSAL_BLOB_SPILL_THRESHOLD_BYTES: int = 12_288  # `μ M6-FS4 #3`: > 12 KB Claim-Check spill


async def spill_large_triage_proposal_to_blob(
    proposal: SourceTriageProposal,
    *,
    reason_code: str,
    tenant_id: UUID,
    blob_vault: Any | None,
    spill_threshold_bytes: int = TRIAGE_PROPOSAL_BLOB_SPILL_THRESHOLD_BYTES,
) -> str:
    """`μ M6-FS4 #3`: Spills `> 12 KB` triage proposals (`> 100`-page compendiums) into `supply-extraction-cache` Claim-Check."""
    payload: dict[str, Any] = {
        "error_code": reason_code[:120],
        "triage_proposal": proposal.to_dict(),
    }
    raw_bytes = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    if len(raw_bytes) <= spill_threshold_bytes or blob_vault is None:
        return _compact_error_detail_json(proposal, reason_code=reason_code)

    import hashlib

    sha_hex = hashlib.sha256(raw_bytes).hexdigest()
    blob_name = f"triage-proposals/{tenant_id}/{sha_hex}.json"
    receipt = await blob_vault.put_claim_check_blob(
        container_name="supply-extraction-cache",
        content_bytes=raw_bytes,
        content_type="application/json",
        blob_name_override=blob_name,
    )
    stub = {
        "error_code": reason_code[:120],
        "spilled_to_blob": True,
        "claim_check_uri": receipt.claim_check_uri,
        "container_name": receipt.container_name,
        "blob_name": receipt.blob_name,
        "proposal_sha256": receipt.sha256_hex,
        "original_byte_length": len(raw_bytes),
    }
    return json.dumps(stub, ensure_ascii=False, separators=(",", ":"))


async def hydrate_spilled_triage_proposal_from_blob(
    detail: Mapping[str, Any],
    *,
    blob_vault: Any | None,
    tenant_id: UUID | None = None,
) -> SourceTriageProposal | None:
    """Hydrates either an inline `triage_proposal` or a `> 12 KB` Blob-spilled Claim-Check (`μ M6-FS4 #3`)."""
    inline = detail.get("triage_proposal")
    if isinstance(inline, Mapping):
        return SourceTriageProposal.from_dict(inline)
    if detail.get("spilled_to_blob") and blob_vault is not None:
        container = str(detail.get("container_name") or "supply-extraction-cache")
        blob_name = str(detail.get("blob_name") or "")
        if blob_name:
            resolved_tid = tenant_id if tenant_id is not None else detail.get("tenant_id")
            raw = await blob_vault.get_claim_check_bytes(
                container_name=container,
                blob_name=blob_name,
                tenant_id=resolved_tid,
            )
            parsed = json.loads(raw.decode("utf-8"))
            if isinstance(parsed, Mapping) and isinstance(parsed.get("triage_proposal"), Mapping):
                return SourceTriageProposal.from_dict(parsed["triage_proposal"])
    return None


def _compact_error_detail_json(
    proposal: SourceTriageProposal,
    *,
    reason_code: str,
) -> str:
    """Serializes amber proposal into `<= 14 KiB` JSON fitting `005.sql`'s `16384 B` CHECK constraint."""
    payload: dict[str, Any] = {
        "error_code": reason_code[:120],
        "triage_proposal": proposal.to_dict(),
    }
    raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    if len(raw.encode("utf-8")) <= MAX_ERROR_DETAIL_JSON_BYTES:
        return raw
    # Compact rationales & cited lexoranks if very large multi-slice compendium
    slim_slices = []
    for sl in payload["triage_proposal"]["proposed_slices"]:
        slim_slices.append(
            {
                **sl,
                "cited_block_lexoranks": sl.get("cited_block_lexoranks", [])[:4],
                "rationale_summary": str(sl.get("rationale_summary", ""))[:180],
            }
        )
    payload["triage_proposal"]["proposed_slices"] = slim_slices
    raw2 = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    return raw2[:MAX_ERROR_DETAIL_JSON_BYTES]


def _authority_matrix_for_slice(sl: ProposedArtifactSlice) -> dict[str, Any]:
    mat: dict[str, Any] = {
        **sl.authority_vector.to_dict(),
        "density_score": sl.density_score.to_dict(),
    }
    if sl.cited_block_lexoranks:
        mat["cited_block_lexoranks"] = list(sl.cited_block_lexoranks)
    if sl.supersedes_artifact_id:
        mat["supersedes_artifact_id"] = sl.supersedes_artifact_id
    if sl.suggested_variant_partition_key:
        mat["suggested_variant_partition_key"] = sl.suggested_variant_partition_key
    if sl.cousin_taxonomy_edge_hint:
        mat["cousin_taxonomy_edge_hint"] = dict(sl.cousin_taxonomy_edge_hint)
    if sl.rationale_summary:
        mat["rationale_summary"] = sl.rationale_summary[:600]
    return mat


def _build_triage_provenance_json_str(proposal: SourceTriageProposal) -> str:
    prov = TriageExplainabilityProvenance(
        triage_tier=proposal.triage_tier,
        adapter_name=proposal.adapter_name,
        model_deployment_name=proposal.model_deployment_name,
        triage_rationale_summary=proposal.triage_rationale_summary[:600],
        tier_a_hint_delta=proposal.tier_a_hint_delta,
        w3c_trace_id=proposal.w3c_trace_id,
        slice_rationales=tuple(
            sl.rationale_summary[:240]
            for sl in proposal.proposed_slices
            if sl.rationale_summary
        )[:16],
    )
    raw = json.dumps(prov.to_dict(), ensure_ascii=False, separators=(",", ":"))
    if len(raw.encode("utf-8")) <= 65536:
        return raw
    slim = TriageExplainabilityProvenance(
        triage_tier=prov.triage_tier,
        adapter_name=prov.adapter_name,
        model_deployment_name=prov.model_deployment_name,
        triage_rationale_summary=prov.triage_rationale_summary[:320],
        tier_a_hint_delta=prov.tier_a_hint_delta,
        w3c_trace_id=prov.w3c_trace_id,
        slice_rationales=prov.slice_rationales[:4],
    )
    return json.dumps(slim.to_dict(), ensure_ascii=False, separators=(",", ":"))[:65536]


def _slice_density_for_family(
    card: TriageQueueItemCard,
    target_family_code: str,
    variant_partition_key: str,
) -> tuple[int, int, int, str]:
    """Ranks cluster candidates by the density & page count of THIS cluster's slice (`Bug #5`: never foreign slice[0]!)."""
    fam_u = target_family_code.strip().upper()
    part_u = variant_partition_key.strip() or "ROOT"
    if card.proposal is None:
        return (0, 0, card.total_units, card.original_filename)
    matching = [
        sl
        for sl in card.proposal.proposed_slices
        if sl.slice_role == SliceAuthorityRole.C1_GENERATIVE_MASTER
        and sl.target_family_code.upper() == fam_u
        and (sl.variant_partition_key or "ROOT") == part_u
    ]
    if not matching:
        matching = [
            sl
            for sl in card.proposal.proposed_slices
            if sl.target_family_code.upper() == fam_u
        ]
    if matching:
        best = max(matching, key=lambda sl: (sl.density_score.score_points, len(sl.unit_indices)))
        return (
            int(best.density_score.score_points),
            len(best.unit_indices),
            card.total_units,
            card.original_filename,
        )
    return (int(card.proposal.primary_density_points), 0, card.total_units, card.original_filename)


def _format_unit_range_compact(units: Sequence[int]) -> str:
    """Formats sorted 1-based page indices as `'p. 5'` or `'pp. 17-22'` or `'pp. 1-16, 23-30'` (`B3`)."""
    clean = sorted({int(u) for u in units if int(u) >= 1})
    if not clean:
        return "p. ?"
    if len(clean) == 1:
        return f"p. {clean[0]}"
    runs: list[str] = []
    start = prev = clean[0]
    for u in clean[1:]:
        if u == prev + 1:
            prev = u
        else:
            runs.append(f"{start}" if start == prev else f"{start}-{prev}")
            start = prev = u
    runs.append(f"{start}" if start == prev else f"{start}-{prev}")
    return f"pp. {', '.join(runs)}"


def _build_split_triage_queue_snapshot(
    *,
    tenant_id: str,
    batch_id: str | None,
    amber_cards: Sequence[TriageQueueItemCard],
    green_cards: Sequence[TriageQueueItemCard],
    existing_active_slices: Sequence[ExistingActiveSliceSummary],
    current_family_epochs: Mapping[str, int],
    pending_w5_count: int,
    outbox_rows_emitted_count: int,
    green_staged_total_count: int | None = None,
    include_green: bool = True,
) -> BatchTriageQueueSnapshot:
    """Groups amber cards into multi-brochure overlap clusters vs single-artifact slice/typo cards."""
    by_c1_key: dict[tuple[str, str], list[TriageQueueItemCard]] = {}
    existing_by_c1_key: dict[tuple[str, str], list[ExistingActiveSliceSummary]] = {}
    # B3: Index all C2_EXTENSION_SUPPLEMENT slices across amber, green & existing active slices
    c2_sources_by_fam: dict[str, dict[tuple[str, str], str]] = {}

    def _register_c2_source(fam_code: str, artifact_id: str, filename: str, units: Sequence[int]) -> None:
        fam_u = fam_code.strip().upper()
        rng = _format_unit_range_compact(units)
        c2_sources_by_fam.setdefault(fam_u, {})[(artifact_id, rng)] = f"{filename} ({rng})"

    for ex in existing_active_slices:
        if ex.slice_role == SliceAuthorityRole.C1_GENERATIVE_MASTER:
            k = (ex.target_family_code.upper(), ex.variant_partition_key or "ROOT")
            existing_by_c1_key.setdefault(k, []).append(ex)
        elif ex.slice_role == SliceAuthorityRole.C2_EXTENSION_SUPPLEMENT:
            _register_c2_source(ex.target_family_code, ex.artifact_id, ex.original_filename, ex.unit_indices)

    for gcard in green_cards:
        for sl in gcard.committed_slices:
            if sl.slice_role == SliceAuthorityRole.C2_EXTENSION_SUPPLEMENT:
                _register_c2_source(sl.target_family_code, gcard.artifact_id, gcard.original_filename, sl.unit_indices)

    for card in amber_cards:
        if card.proposal is None:
            continue
        for sl in card.proposal.proposed_slices:
            if sl.slice_role == SliceAuthorityRole.C1_GENERATIVE_MASTER:
                k = (sl.target_family_code.upper(), sl.variant_partition_key or "ROOT")
                by_c1_key.setdefault(k, []).append(card)
            elif sl.slice_role == SliceAuthorityRole.C2_EXTENSION_SUPPLEMENT:
                _register_c2_source(sl.target_family_code, card.artifact_id, card.original_filename, sl.unit_indices)

    overlap_clusters: list[TriageOverlapConflictGroup] = []
    clustered_job_ids: set[str] = set()

    for key in sorted(by_c1_key.keys()):
        fam, part = key
        cands_raw = by_c1_key[key]
        # Deduplicate by job_id
        dedup_cands = list({c.job_id: c for c in cands_raw}.values())
        ext_hits = [
            e
            for e in existing_by_c1_key.get(key, ())
            if e.artifact_id not in {c.artifact_id for c in dedup_cands}
        ]
        if len(dedup_cands) >= 2 or (len(dedup_cands) >= 1 and len(ext_hits) >= 1):
            dedup_cands.sort(
                key=lambda c: _slice_density_for_family(c, fam, part),
                reverse=True,
            )
            rec_mode, rec_reason = recommend_overlap_resolution_mode(
                dedup_cands,
                ext_hits,
                target_family_code=fam,
            )
            cluster_fams = {fam}
            for c in dedup_cands:
                if c.proposal:
                    for sl in c.proposal.proposed_slices:
                        cluster_fams.add(sl.target_family_code.upper())
            cluster_epochs = {f: int(current_family_epochs.get(f, 0)) for f in sorted(cluster_fams)}
            overlap_clusters.append(
                TriageOverlapConflictGroup(
                    cluster_key=f"{fam}::{part}",
                    target_family_code=fam,
                    variant_partition_key=part,
                    recommended_mode=rec_mode,
                    recommendation_reason=rec_reason,
                    current_family_epochs=cluster_epochs,
                    candidates=tuple(dedup_cands),
                    existing_active_slices=tuple(ext_hits),
                )
            )
            for c in dedup_cands:
                clustered_job_ids.add(c.job_id)

    raw_single_cards = sorted(
        (c for c in amber_cards if c.job_id not in clustered_job_ids),
        key=lambda c: c.original_filename,
    )
    enriched_singles: list[TriageQueueItemCard] = []
    for c in raw_single_cards:
        sib_labels: list[str] = []
        if c.proposal is not None:
            seen_lbl: set[str] = set()
            for sl in c.proposal.proposed_slices:
                if sl.slice_role == SliceAuthorityRole.C2_EXTENSION_SUPPLEMENT:
                    fam_u = sl.target_family_code.upper()
                    for (other_aid, _rng), label in sorted(
                        c2_sources_by_fam.get(fam_u, {}).items(),
                        key=lambda kv: kv[1],
                    ):
                        if other_aid != c.artifact_id and label not in seen_lbl:
                            seen_lbl.add(label)
                            sib_labels.append(label)
        enriched_singles.append(
            replace(c, sibling_c2_sources=tuple(sib_labels)) if sib_labels else c
        )
    single_cards = tuple(enriched_singles)
    green_sorted = tuple(sorted(green_cards, key=lambda c: c.original_filename)) if include_green else ()
    return BatchTriageQueueSnapshot(
        tenant_id=tenant_id,
        batch_id=batch_id,
        amber_overlap_clusters=tuple(overlap_clusters),
        amber_single_cards=single_cards,
        green_staged_items=green_sorted,
        current_family_epochs={str(k): int(v) for k, v in sorted(current_family_epochs.items())},
        pending_w5_count=pending_w5_count,
        outbox_rows_emitted_count=outbox_rows_emitted_count,
        green_staged_total_count=(
            green_staged_total_count if green_staged_total_count is not None else len(green_cards)
        ),
        green_items_included=include_green,
    )


def _extract_heading_lines_from_anchors(anchors: Sequence[AnchorDigestSnippet]) -> tuple[str, ...]:
    heads: list[str] = []
    for a in anchors:
        if not a.markdown_preview:
            continue
        first_line = a.markdown_preview.splitlines()[0].strip()
        if first_line and first_line not in heads:
            heads.append(first_line[:140])
            if len(heads) >= 8:
                break
    return tuple(heads)


class PostgresCorpusTriageRepositoryAdapter(CorpusTriageRepositoryPort):
    """Production PostgreSQL 16 Stage W5/W6a Triage & Virtual Slice Repository (`005.sql` + `NOBYPASSRLS`)."""

    def __init__(self, pool: Any, notary_port: Any, *, blob_vault: Any | None = None) -> None:
        self._pool = require_pg_pool(pool, owner="PostgresCorpusTriageRepositoryAdapter")
        self._notary = notary_port
        self._blob_vault = blob_vault
        self._last_wal_lsn: str | None = None

    async def _record_post_dml_wal_lsn(self, cur: Any) -> str | None:
        await cur.execute("SELECT public.supply_post_dml_wal_lsn()")
        row = await cur.fetchone()
        lsn = str(row[0]).strip().upper() if row and row[0] is not None and str(row[0]).strip() else None
        self._last_wal_lsn = lsn
        return lsn

    async def read_family_epochs_unlocked(
        self,
        tenant_id: UUID,
        family_codes: Sequence[str],
    ) -> dict[str, int]:
        clean = sorted({str(c).strip().upper() for c in family_codes if str(c).strip()})
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                if clean:
                    await cur.execute(
                        """
                        SELECT target_family_code, family_epoch
                          FROM supply_family_revision_heads
                         WHERE tenant_id = %s
                           AND target_family_code = ANY(%s)
                        """,
                        (tenant_id, clean),
                    )
                else:
                    await cur.execute(
                        """
                        SELECT target_family_code, family_epoch
                          FROM supply_family_revision_heads
                         WHERE tenant_id = %s
                        """,
                        (tenant_id,),
                    )
                rows = await cur.fetchall()
        found = {str(r[0]).upper(): int(r[1]) for r in rows}
        for c in clean:
            found.setdefault(c, 0)
        return found

    async def read_family_epoch_pairs_unlocked(
        self,
        tenant_id: UUID,
        family_codes: Sequence[str],
    ) -> tuple[tuple[str, int], ...]:
        epochs = await self.read_family_epochs_unlocked(tenant_id, family_codes)
        return tuple(sorted((str(k), int(v)) for k, v in epochs.items() if int(v) >= 1))

    async def claim_next_triage_work_wave_fenced(
        self,
        tenant_id: UUID,
        *,
        worker_id: str,
        lease_ttl_seconds: int = 300,
    ) -> TriageLeaseClaimToken | None:
        ttl = max(30, min(3_600, int(lease_ttl_seconds)))
        worker_clean = worker_id.strip()[:120] or "triage-worker"
        expires_dt = datetime.now(timezone.utc) + timedelta(seconds=ttl)
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    WITH candidate_jobs AS (
                        SELECT j.job_id
                          FROM public.supply_ingestion_jobs j
                          JOIN public.supply_source_artifacts a
                            ON a.tenant_id = j.tenant_id
                           AND a.artifact_id = j.artifact_id
                         WHERE j.tenant_id = %s
                           AND a.artifact_status <> 'PURGED_PRE_EPOCH'
                           AND (
                                   j.status = 'TRIAGING_AUTHORITY'
                                OR (
                                       j.status = 'ARRIVED_VERIFIED_W2'
                                   AND a.active_extractor_version <> 'pending-stage-w4'
                                )
                           )
                           AND (j.lease_expires_at IS NULL OR j.lease_expires_at <= NOW())
                           AND j.attempt_count < j.max_attempts
                         ORDER BY j.priority DESC, j.created_at_utc ASC
                         LIMIT 32
                         FOR UPDATE OF j SKIP LOCKED
                    ),
                    wave_token AS (
                        SELECT nextval('supply_job_progress_seq') AS tok
                    )
                    UPDATE public.supply_ingestion_jobs j
                       SET status = 'TRIAGING_AUTHORITY',
                           lease_owner = %s,
                           lease_token = wt.tok,
                           lease_expires_at = %s,
                           step_started_at = COALESCE(j.step_started_at, NOW()),
                           last_progress_at = NOW(),
                           attempt_count = j.attempt_count + 1,
                           progress_seq = nextval('supply_job_progress_seq'),
                           updated_at_utc = NOW()
                      FROM candidate_jobs cj, wave_token wt
                     WHERE j.tenant_id = %s
                       AND j.job_id = cj.job_id
                    RETURNING j.job_id, j.lease_token, j.lease_expires_at
                    """,
                    (tenant_id, worker_clean, expires_dt, tenant_id),
                )
                rows = await cur.fetchall()
                if not rows:
                    return None
                await self._record_post_dml_wal_lsn(cur)
        claimed_ids = tuple(UUID(str(r[0])) for r in rows)
        lease_tok = int(rows[0][1])
        exp_val = rows[0][2]
        exp_iso = (
            exp_val.astimezone(timezone.utc).isoformat()
            if isinstance(exp_val, datetime)
            else expires_dt.isoformat()
        )
        return TriageLeaseClaimToken(
            tenant_id=tenant_id,
            worker_id=worker_clean,
            lease_token=lease_tok,
            claimed_job_ids=claimed_ids,
            claimed_reanalysis_run_id=None,
            lease_expires_at_iso=exp_iso,
            lease_ttl_seconds=ttl,
        )

    async def release_or_complete_triage_lease(
        self,
        *,
        tenant_id: UUID,
        lease_token: TriageLeaseClaimToken,
        succeeded: bool,
        failure_code: str | None = None,
    ) -> str:
        if lease_token.tenant_id != tenant_id:
            raise PermissionError("TENANT_ISOLATION_BREACH: Triage lease belongs to another tenant.")
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                if lease_token.claimed_reanalysis_run_id is not None:
                    next_status = "COMPLETED" if succeeded else "FAILED"
                    await cur.execute(
                        """
                        UPDATE public.supply_triage_reanalysis_runs
                           SET status = %s,
                               lease_owner = NULL,
                               lease_expires_at = NULL,
                               failure_code = %s,
                               committed_wal_lsn = pg_current_wal_lsn(),
                               updated_at_utc = NOW()
                         WHERE tenant_id = %s
                           AND reanalysis_run_id = %s
                           AND lease_token = %s
                        RETURNING reanalysis_run_id
                        """,
                        (
                            next_status,
                            (failure_code or "").strip()[:120] or None if not succeeded else None,
                            tenant_id,
                            lease_token.claimed_reanalysis_run_id,
                            int(lease_token.lease_token),
                        ),
                    )
                    if await cur.fetchone() is None:
                        raise RuntimeError("STALE_TRIAGE_LEASE_TOKEN")
                elif lease_token.claimed_job_ids:
                    await cur.execute(
                        """
                        UPDATE public.supply_ingestion_jobs
                           SET lease_owner = NULL,
                               lease_expires_at = NULL,
                               status = CASE
                                   WHEN %s THEN status
                                   WHEN attempt_count >= max_attempts THEN 'DEAD_LETTER_STEWARD_ALERT'
                                   ELSE 'ARRIVED_VERIFIED_W2'
                               END,
                               progress_seq = nextval('supply_job_progress_seq'),
                               updated_at_utc = NOW()
                         WHERE tenant_id = %s
                           AND job_id = ANY(%s)
                           AND lease_token = %s
                        RETURNING job_id
                        """,
                        (
                            bool(succeeded),
                            tenant_id,
                            list(lease_token.claimed_job_ids),
                            int(lease_token.lease_token),
                        ),
                    )
                    if not await cur.fetchall():
                        raise RuntimeError("STALE_TRIAGE_LEASE_TOKEN")
                lsn = await self._record_post_dml_wal_lsn(cur)
        return lsn or "0/1"

    async def enqueue_triage_reanalysis_run(
        self,
        *,
        request: TriageReanalysisRequestDto,
        requested_by_oid: UUID,
        w3c_traceparent: str,
    ) -> tuple[UUID, int, tuple[UUID, ...], str]:
        tid = request.tenant_id
        run_id = uuid4()
        trace_clean = (w3c_traceparent or "").strip() or f"00-{run_id.hex}-{run_id.hex[:16]}-01"
        epochs_dict = {str(f).strip().upper(): int(ep) for f, ep in request.expected_family_epochs}
        async with tenant_scoped_tx(self._pool, tid) as conn:
            async with conn.cursor() as cur:
                if request.artifact_ids:
                    target_art_ids = list(request.artifact_ids)
                elif request.batch_id is not None:
                    await cur.execute(
                        """
                        SELECT DISTINCT j.artifact_id
                          FROM public.supply_ingestion_jobs j
                          JOIN public.supply_source_artifacts a
                            ON a.tenant_id = j.tenant_id AND a.artifact_id = j.artifact_id
                         WHERE j.tenant_id = %s
                           AND j.batch_id = %s
                           AND j.artifact_id IS NOT NULL
                           AND a.artifact_status <> 'PURGED_PRE_EPOCH'
                         ORDER BY j.artifact_id ASC
                         LIMIT 500
                        """,
                        (tid, request.batch_id),
                    )
                    target_art_ids = [UUID(str(r[0])) for r in await cur.fetchall()]
                else:
                    await cur.execute(
                        """
                        SELECT artifact_id
                          FROM public.supply_source_artifacts
                         WHERE tenant_id = %s
                           AND artifact_status <> 'PURGED_PRE_EPOCH'
                         ORDER BY created_at_utc DESC
                         LIMIT 500
                        """,
                        (tid,),
                    )
                    target_art_ids = [UUID(str(r[0])) for r in await cur.fetchall()]

                if target_art_ids:
                    await cur.execute(
                        """
                        SELECT DISTINCT batch_id
                          FROM public.supply_ingestion_jobs
                         WHERE tenant_id = %s
                           AND artifact_id = ANY(%s)
                        """,
                        (tid, target_art_ids),
                    )
                    batch_rows = await cur.fetchall()
                    affected_batches = tuple(UUID(str(r[0])) for r in batch_rows if r[0] is not None)
                elif request.batch_id is not None:
                    affected_batches = (request.batch_id,)
                else:
                    affected_batches = ()

                await cur.execute(
                    """
                    INSERT INTO public.supply_triage_reanalysis_runs (
                        reanalysis_run_id, tenant_id, scope, job_kind, batch_id,
                        target_artifact_ids, expected_family_epochs_json, status,
                        non_destructive_diff_only, requested_by_oid, w3c_traceparent,
                        committed_wal_lsn
                    ) VALUES (
                        %s, %s, %s, %s, %s,
                        %s, %s::jsonb, 'QUEUED',
                        %s, %s, %s,
                        pg_current_wal_lsn()
                    )
                    """,
                    (
                        run_id,
                        tid,
                        request.scope.value,
                        request.job_kind.value,
                        request.batch_id,
                        target_art_ids,
                        json.dumps(epochs_dict, sort_keys=True),
                        bool(request.non_destructive_diff_only),
                        requested_by_oid,
                        trace_clean,
                    ),
                )
                lsn = await self._record_post_dml_wal_lsn(cur)
        return (run_id, len(target_art_ids), affected_batches, lsn or "0/1")

    async def claim_next_triage_reanalysis_run_fenced(
        self,
        tenant_id: UUID,
        *,
        worker_id: str,
        lease_ttl_seconds: int = 300,
    ) -> tuple[TriageLeaseClaimToken, TriageReanalysisRequestDto] | None:
        ttl = max(30, min(3_600, int(lease_ttl_seconds)))
        worker_clean = worker_id.strip()[:120] or "triage-reanalysis-worker"
        expires_dt = datetime.now(timezone.utc) + timedelta(seconds=ttl)
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    WITH next_run AS (
                        SELECT reanalysis_run_id
                          FROM public.supply_triage_reanalysis_runs
                         WHERE tenant_id = %s
                           AND job_kind = 'CORPUS_TRIAGE_REANALYZE'
                           AND (
                               status = 'QUEUED'
                               OR (status = 'CLAIMED' AND lease_expires_at IS NOT NULL AND lease_expires_at <= NOW())
                           )
                           AND attempt_count < max_attempts
                         ORDER BY created_at_utc ASC
                         LIMIT 1
                         FOR UPDATE SKIP LOCKED
                    )
                    UPDATE public.supply_triage_reanalysis_runs r
                       SET status = 'CLAIMED',
                           lease_owner = %s,
                           lease_token = r.lease_token + 1,
                           lease_expires_at = %s,
                           attempt_count = r.attempt_count + 1,
                           committed_wal_lsn = pg_current_wal_lsn(),
                           updated_at_utc = NOW()
                      FROM next_run nr
                     WHERE r.tenant_id = %s
                       AND r.reanalysis_run_id = nr.reanalysis_run_id
                    RETURNING r.reanalysis_run_id, r.scope, r.job_kind, r.batch_id,
                              r.target_artifact_ids, r.expected_family_epochs_json,
                              r.non_destructive_diff_only, r.lease_token, r.lease_expires_at
                    """,
                    (tenant_id, worker_clean, expires_dt, tenant_id),
                )
                row = await cur.fetchone()
                if row is None:
                    return None
                await self._record_post_dml_wal_lsn(cur)

        run_id = UUID(str(row[0]))
        scope_enum = CorpusReTriageScope(str(row[1]))
        job_kind_enum = SupplyReanalysisJobKind(str(row[2]))
        batch_uuid = UUID(str(row[3])) if row[3] is not None else None
        art_ids = tuple(UUID(str(a)) for a in (row[4] or ()))
        raw_ep = row[5] if isinstance(row[5], Mapping) else json.loads(str(row[5] or "{}"))
        ep_pairs = tuple(
            sorted((str(k).strip().upper(), int(v)) for k, v in raw_ep.items() if int(v) >= 1)
        )
        non_dest = bool(row[6])
        lease_tok = int(row[7])
        exp_val = row[8]
        exp_iso = (
            exp_val.astimezone(timezone.utc).isoformat()
            if isinstance(exp_val, datetime)
            else expires_dt.isoformat()
        )
        token = TriageLeaseClaimToken(
            tenant_id=tenant_id,
            worker_id=worker_clean,
            lease_token=lease_tok,
            claimed_job_ids=(),
            claimed_reanalysis_run_id=run_id,
            lease_expires_at_iso=exp_iso,
            lease_ttl_seconds=ttl,
        )
        req_dto = TriageReanalysisRequestDto(
            tenant_id=tenant_id,
            scope=scope_enum,
            batch_id=batch_uuid,
            artifact_ids=art_ids,
            expected_family_epochs=ep_pairs,
            dispatch_mode=TriageExecutionDispatchMode.ASYNC_WORKER_JOB,
            job_kind=job_kind_enum,
            non_destructive_diff_only=non_dest,
        )
        return (token, req_dto)

    async def save_non_destructive_retriage_candidate(
        self,
        *,
        tenant_id: UUID,
        candidate: TriageReanalysisCandidateDiffDto,
        proposal: CorpusTriageProposalDto,
    ) -> str:
        proposal_json_str = json.dumps(asdict(proposal), sort_keys=True, separators=(",", ":"), default=str)
        proposal_bytes = proposal_json_str.encode("utf-8")
        inline_json: str | None = None
        proposal_blob_uri: str | None = None
        if candidate.proposal_spill_ref is not None:
            proposal_blob_uri = candidate.proposal_spill_ref.claim_check_uri
            if self._blob_vault is not None:
                await self._blob_vault.put_claim_check_blob(
                    container_name=candidate.proposal_spill_ref.container_name,
                    content_bytes=proposal_bytes,
                    content_type="application/json",
                    blob_name_override=candidate.proposal_spill_ref.blob_name,
                )
        elif len(proposal_bytes) <= TRIAGE_PROPOSAL_INLINE_MAX_BYTES:
            inline_json = proposal_json_str
        else:
            sha_hex = hashlib.sha256(proposal_bytes).hexdigest()
            blob_name, claim_uri = compute_triage_proposal_blob_key(tenant_id, sha_hex)
            if self._blob_vault is not None:
                await self._blob_vault.put_claim_check_blob(
                    container_name="supply-extraction-cache",
                    content_bytes=proposal_bytes,
                    content_type="application/json",
                    blob_name_override=blob_name,
                )
            proposal_blob_uri = claim_uri

        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    INSERT INTO public.supply_triage_reanalysis_candidates (
                        candidate_id, tenant_id, reanalysis_run_id, artifact_id,
                        disposition, family_code, variant_partition_key,
                        before_role, after_role, before_units, after_units,
                        before_display_title, after_display_title,
                        before_confidence_bps, after_confidence_bps,
                        inline_proposal_json, proposal_blob_uri, summary_note
                    ) VALUES (
                        %s, %s, %s, %s,
                        %s, %s, %s,
                        %s, %s, %s::smallint[], %s::smallint[],
                        %s, %s,
                        %s, %s,
                        %s::jsonb, %s, %s
                    )
                    ON CONFLICT (candidate_id) DO UPDATE SET
                        disposition = EXCLUDED.disposition,
                        after_role = EXCLUDED.after_role,
                        after_units = EXCLUDED.after_units,
                        after_display_title = EXCLUDED.after_display_title,
                        after_confidence_bps = EXCLUDED.after_confidence_bps,
                        inline_proposal_json = EXCLUDED.inline_proposal_json,
                        proposal_blob_uri = EXCLUDED.proposal_blob_uri,
                        summary_note = EXCLUDED.summary_note
                    """,
                    (
                        candidate.candidate_id,
                        tenant_id,
                        candidate.reanalysis_run_id,
                        candidate.artifact_id,
                        candidate.disposition.value,
                        candidate.family_code,
                        candidate.variant_partition_key,
                        candidate.before_role,
                        candidate.after_role,
                        list(candidate.before_units),
                        list(candidate.after_units),
                        candidate.before_display_title,
                        candidate.after_display_title,
                        candidate.before_confidence_bps,
                        int(candidate.after_confidence_bps),
                        inline_json,
                        proposal_blob_uri,
                        candidate.summary_note,
                    ),
                )
                lsn = await self._record_post_dml_wal_lsn(cur)
        return lsn or "0/1"

    async def load_non_destructive_retriage_candidates(
        self,
        tenant_id: UUID,
        *,
        reanalysis_run_id: UUID,
    ) -> tuple[TriageReanalysisDiffSummaryDto, tuple[TriageReanalysisCandidateDiffDto, ...]]:
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT candidate_id, reanalysis_run_id, artifact_id, disposition,
                           family_code, variant_partition_key, before_role, after_role,
                           before_units, after_units, before_display_title, after_display_title,
                           before_confidence_bps, after_confidence_bps, proposal_blob_uri, summary_note
                      FROM public.supply_triage_reanalysis_candidates
                     WHERE tenant_id = %s
                       AND reanalysis_run_id = %s
                     ORDER BY family_code ASC, candidate_id ASC
                    """,
                    (tenant_id, reanalysis_run_id),
                )
                rows = await cur.fetchall()
        cands: list[TriageReanalysisCandidateDiffDto] = []
        fam_codes: set[str] = set()
        for r in rows:
            fam_c = str(r[4]).strip().upper()
            fam_codes.add(fam_c)
            spill_uri = str(r[14]).strip() if r[14] is not None else None
            spill_ref: TriageProposalBlobClaimCheckRef | None = None
            if spill_uri is not None:
                rest = spill_uri.removeprefix("blob://")
                c_name, _, b_name = rest.partition("/")
                sha_part = b_name.rsplit("/", 1)[-1].removesuffix(".json")
                spill_ref = TriageProposalBlobClaimCheckRef(
                    container_name=c_name,
                    blob_name=b_name,
                    claim_check_uri=spill_uri,
                    proposal_sha256=sha_part,
                    original_byte_length=TRIAGE_PROPOSAL_INLINE_MAX_BYTES + 1,
                )
            cands.append(
                TriageReanalysisCandidateDiffDto(
                    candidate_id=UUID(str(r[0])),
                    reanalysis_run_id=UUID(str(r[1])),
                    artifact_id=UUID(str(r[2])),
                    disposition=TriageReanalysisCandidateDisposition(str(r[3])),
                    family_code=fam_c,
                    variant_partition_key=str(r[5]),
                    before_role=str(r[6]) if r[6] is not None else None,
                    after_role=str(r[7]) if r[7] is not None else None,
                    before_units=tuple(sorted(int(u) for u in (r[8] or ()))),
                    after_units=tuple(sorted(int(u) for u in (r[9] or ()))),
                    before_display_title=str(r[10]) if r[10] is not None else None,
                    after_display_title=str(r[11]) if r[11] is not None else None,
                    before_confidence_bps=int(r[12]) if r[12] is not None else None,
                    after_confidence_bps=int(r[13]),
                    proposal_spill_ref=spill_ref,
                    summary_note=str(r[15]),
                )
            )
        epoch_pairs = await self.read_family_epoch_pairs_unlocked(tenant_id, tuple(sorted(fam_codes)))
        cand_tuple = tuple(cands)
        summary = build_triage_reanalysis_diff_summary(
            reanalysis_run_id=reanalysis_run_id,
            tenant_id=tenant_id,
            candidates=cand_tuple,
            expected_family_epochs=epoch_pairs,
        )
        return (summary, cand_tuple)

    async def commit_reanalysis_candidates_cas(
        self,
        *,
        tenant_id: UUID,
        steward_oid: UUID,
        steward_display: str,
        roles_exercised: Sequence[str],
        command: TriageReanalysisCommitRequestDto,
    ) -> StewardTriageResolutionOutcome:
        _ = (steward_oid, steward_display, roles_exercised)
        if command.tenant_id != tenant_id:
            raise PermissionError("TENANT_ISOLATION_BREACH: Reanalysis commit tenant mismatch.")
        expected_map = {str(f).strip().upper(): int(ep) for f, ep in command.expected_family_epochs}
        sorted_fams = sorted(expected_map)
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(SQL_SET_LOCAL_LOCK_TIMEOUT)
                if sorted_fams:
                    await cur.execute(
                        SQL_ACQUIRE_SORTED_FAMILY_ADVISORY_LOCKS,
                        (str(tenant_id), sorted_fams),
                    )
                    await cur.execute(
                        """
                        SELECT target_family_code, family_epoch
                          FROM public.supply_family_revision_heads
                         WHERE tenant_id = %s
                           AND target_family_code = ANY(%s)
                        """,
                        (tenant_id, sorted_fams),
                    )
                    live_rows = await cur.fetchall()
                    live_map = {str(r[0]).upper(): int(r[1]) for r in live_rows}
                    stale = tuple(
                        fam for fam in sorted_fams if live_map.get(fam, 0) != expected_map[fam]
                    )
                    if stale:
                        raise StaleTriageEpochError(
                            f"Stale family_epoch for {', '.join(stale)}",
                            stale_families=stale,
                            current_family_epochs={fam: live_map.get(fam, 0) for fam in stale},
                        )

                await cur.execute(
                    """
                    UPDATE public.supply_triage_reanalysis_runs
                       SET status = 'COMMITTED_BY_STEWARD',
                           lease_owner = NULL,
                           lease_expires_at = NULL,
                           committed_wal_lsn = pg_current_wal_lsn(),
                           updated_at_utc = NOW()
                     WHERE tenant_id = %s
                       AND reanalysis_run_id = %s
                    """,
                    (tenant_id, command.reanalysis_run_id),
                )
                outbox_cnt = await self._count_outbox_with_cur(cur, tenant_id)
                lsn = await self._record_post_dml_wal_lsn(cur)
        return StewardTriageResolutionOutcome(
            triage_pins=(),
            committed_slices=(),
            superseded_slice_ids=(),
            updated_family_epochs={},
            transitioned_job_ids=(),
            outbox_rows_emitted_count=outbox_cnt,
            committed_wal_lsn=lsn,
        )

    async def load_triage_digest_inputs(
        self,
        tenant_id: UUID,
        *,
        batch_id: UUID | None = None,
        artifact_ids: Sequence[UUID] | None = None,
        include_already_triaged: bool = False,
        max_items: int | None = None,
    ) -> tuple[ArtifactTriageDigestInput, ...]:
        allowed_statuses = (
            [
                SupplyIngestionJobStatus.ARRIVED_VERIFIED_W2.value,
                SupplyIngestionJobStatus.TRIAGING_AUTHORITY.value,
                SupplyIngestionJobStatus.AWAITING_STEWARD_TRIAGE.value,
                SupplyIngestionJobStatus.TRIAGE_VERIFIED_AWAITING_BATCH_BARRIER.value,
            ]
            if include_already_triaged
            else [
                SupplyIngestionJobStatus.ARRIVED_VERIFIED_W2.value,
                SupplyIngestionJobStatus.TRIAGING_AUTHORITY.value,
                SupplyIngestionJobStatus.AWAITING_STEWARD_TRIAGE.value,
            ]
        )

        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                # 1. Load active slices across tenant for overlap awareness
                await cur.execute(
                    """
                    SELECT s.slice_id, s.artifact_id, a.original_filename,
                           s.target_family_code, s.variant_partition_key,
                           s.slice_role, s.slice_topology, s.unit_indices,
                           s.authority_matrix_json
                      FROM supply_source_slices s
                      JOIN supply_source_artifacts a
                        ON a.tenant_id = s.tenant_id AND a.artifact_id = s.artifact_id
                     WHERE s.tenant_id = %s
                       AND s.slice_status = 'ACTIVE'
                    """,
                    (tenant_id,),
                )
                ex_rows = await cur.fetchall()
                existing_slices = tuple(
                    ExistingActiveSliceSummary(
                        slice_id=str(r[0]),
                        artifact_id=str(r[1]),
                        original_filename=str(r[2]),
                        target_family_code=str(r[3]).upper(),
                        variant_partition_key=str(r[4]),
                        slice_role=SliceAuthorityRole(str(r[5])),
                        slice_topology=SliceTopology(str(r[6])),
                        unit_indices=tuple(int(u) for u in (r[7] or ())),
                        density_points=int(
                            ((r[8] or {}).get("density_score") or {}).get("score_points", 0)
                        ),
                        cousin_taxonomy_edge_hint=(
                            dict((r[8] or {}).get("cousin_taxonomy_edge_hint"))
                            if isinstance((r[8] or {}).get("cousin_taxonomy_edge_hint"), Mapping)
                            else None
                        ),
                    )
                    for r in ex_rows
                )

                # 2. Load unlocked family revision epochs (`INV-4.3` Zero-Lock W5 Read)
                await cur.execute(
                    """
                    SELECT target_family_code, family_epoch
                      FROM supply_family_revision_heads
                     WHERE tenant_id = %s
                    """,
                    (tenant_id,),
                )
                all_epochs = {str(r[0]).upper(): int(r[1]) for r in await cur.fetchall()}

                # 3. Pick latest verified extracted PDF job per artifact
                await cur.execute(
                    """
                    SELECT DISTINCT ON (j.artifact_id)
                           j.job_id, j.batch_id, j.artifact_id,
                           a.active_extraction_gen, a.original_filename, a.relative_path,
                           a.artifact_class, trim(a.file_sha256),
                           COALESCE(a.page_or_unit_count, j.total_units, 1)
                      FROM supply_ingestion_jobs j
                      JOIN supply_source_artifacts a
                        ON a.tenant_id = j.tenant_id AND a.artifact_id = j.artifact_id
                     WHERE j.tenant_id = %s
                       AND j.artifact_id IS NOT NULL
                       AND a.artifact_status <> 'PURGED_PRE_EPOCH'
                       AND a.active_extractor_version <> 'pending-stage-w4'
                       AND j.status = ANY(%s)
                       AND (%s::uuid IS NULL OR j.batch_id = %s::uuid)
                       AND (%s::uuid[] IS NULL OR j.artifact_id = ANY(%s::uuid[]))
                     ORDER BY j.artifact_id, j.progress_seq DESC
                    """,
                    (
                        tenant_id,
                        allowed_statuses,
                        batch_id,
                        batch_id,
                        list(artifact_ids) if artifact_ids else None,
                        list(artifact_ids) if artifact_ids else None,
                    ),
                )
                target_rows = await cur.fetchall()
                if not target_rows:
                    return ()
                if max_items is not None and max_items > 0 and len(target_rows) > max_items:
                    target_rows = sorted(target_rows, key=lambda r: str(r[4]))[: int(max_items)]

                target_art_ids = [r[2] for r in target_rows]
                # 4. Load page cache digests & coordinate anchors for target artifacts
                await cur.execute(
                    """
                    SELECT r.artifact_id, r.extraction_gen, r.unit_index,
                           c.optical_conf_bps, c.structural_digest_json
                      FROM supply_artifact_unit_refs r
                      JOIN supply_page_extraction_cache c
                        ON c.tenant_id = r.tenant_id AND c.unit_sha256 = r.unit_sha256
                     WHERE r.tenant_id = %s
                       AND r.artifact_id = ANY(%s)
                       AND r.is_active_ref = TRUE
                     ORDER BY r.artifact_id, r.unit_index ASC, c.normalizer_version DESC
                    """,
                    (tenant_id, target_art_ids),
                )
                page_meta: dict[tuple[str, int, int], tuple[int, dict[str, Any]]] = {}
                for pr in await cur.fetchall():
                    pk = (str(pr[0]), int(pr[1]), int(pr[2]))
                    if pk not in page_meta:
                        dig = json.loads(pr[4]) if isinstance(pr[4], str) else dict(pr[4] or {})
                        page_meta[pk] = (int(pr[3]), dig)

                await cur.execute(
                    """
                    SELECT artifact_id, extraction_gen, unit_index, block_lexorank,
                           anchor_kind, optical_conf_bps, coord_payload
                      FROM supply_coordinate_anchors
                     WHERE tenant_id = %s
                       AND artifact_id = ANY(%s)
                       AND is_active_anchor = TRUE
                     ORDER BY artifact_id, unit_index ASC, block_lexorank ASC
                    """,
                    (tenant_id, target_art_ids),
                )
                anchors_by_key: dict[tuple[str, int, int], list[AnchorDigestSnippet]] = {}
                for ar in await cur.fetchall():
                    cp = json.loads(ar[6]) if isinstance(ar[6], str) else dict(ar[6] or {})
                    ak = (str(ar[0]), int(ar[1]), int(ar[2]))
                    facets = cp.get("table_facets") or []
                    anchors_by_key.setdefault(ak, []).append(
                        AnchorDigestSnippet(
                            unit_index=int(ar[2]),
                            block_lexorank=str(ar[3]),
                            anchor_kind=str(ar[4]),
                            optical_conf_bps=int(ar[5]),
                            markdown_preview=str(cp.get("markdown_preview") or ""),
                            table_archetype_hint=str(cp.get("primary_archetype") or cp.get("table_archetype_hint"))
                            if (cp.get("primary_archetype") or cp.get("table_archetype_hint"))
                            else None,
                            has_dimensional_mm="HAS_DIMENSIONAL_MM" in facets,
                        )
                    )

        digests: list[ArtifactTriageDigestInput] = []
        for tr in target_rows:
            aid_s = str(tr[2])
            gen = int(tr[3])
            total_u = max(1, int(tr[8]))
            pages: list[PageTriageDigestSnippet] = []
            for u in range(1, total_u + 1):
                opt_conf, dig = page_meta.get((aid_s, gen, u), (10_000, {}))
                a_list = tuple(anchors_by_key.get((aid_s, gen, u), ()))
                text_parts = [a.markdown_preview for a in a_list if a.markdown_preview]
                pages.append(
                    PageTriageDigestSnippet(
                        unit_index=u,
                        optical_conf_bps=opt_conf,
                        ordering_box_count=int(dig.get("ordering_box_count", 0)),
                        spec_table_count=int(dig.get("spec_table_count", 0)),
                        status_watermarks=tuple(str(w) for w in dig.get("status_watermarks", ())),
                        heading_lines=_extract_heading_lines_from_anchors(a_list),
                        full_text_excerpt="\n".join(text_parts)[:2400],
                        anchors=a_list,
                    )
                )
            digests.append(
                ArtifactTriageDigestInput(
                    tenant_id=str(tenant_id),
                    job_id=str(tr[0]),
                    batch_id=str(tr[1]),
                    artifact_id=aid_s,
                    extraction_gen=gen,
                    original_filename=str(tr[4]),
                    relative_path=str(tr[5]),
                    artifact_class=str(tr[6]),
                    file_sha256=str(tr[7]).lower(),
                    total_units=total_u,
                    pages=tuple(pages),
                    existing_active_slices=existing_slices,
                    basis_family_epochs=dict(all_epochs),
                )
            )
        return tuple(digests)

    async def commit_green_slices_cas(
        self,
        *,
        tenant_id: UUID,
        job_id: UUID,
        artifact_id: UUID,
        extraction_gen: int,
        proposal: SourceTriageProposal,
        basis_family_epochs: Mapping[str, int],
    ) -> GreenSliceCommitOutcome:
        touched_fams = sorted({sl.target_family_code.strip().upper() for sl in proposal.proposed_slices})
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(SQL_SET_LOCAL_LOCK_TIMEOUT)
                await cur.execute(SQL_ACQUIRE_SORTED_FAMILY_ADVISORY_LOCKS, (str(tenant_id), touched_fams))

                await cur.execute(
                    """
                    SELECT target_family_code, family_epoch
                      FROM supply_family_revision_heads
                     WHERE tenant_id = %s
                       AND target_family_code = ANY(%s)
                    """,
                    (tenant_id, touched_fams),
                )
                db_epochs = {str(r[0]).upper(): int(r[1]) for r in await cur.fetchall()}

                # CAS check: if ANY family advanced concurrently, demote to AWAITING_STEWARD_TRIAGE!
                stale = [
                    f for f in touched_fams if db_epochs.get(f, 0) != int(basis_family_epochs.get(f, 0))
                ]
                if stale:
                    demoted_prop = replace(
                        proposal,
                        has_authority_conflict_with_existing=True,
                        triage_confidence_bps=min(proposal.triage_confidence_bps, 8800),
                        clamp_reasons=tuple(list(proposal.clamp_reasons) + ["CONCURRENT_FAMILY_EPOCH_RACE"]),
                    )
                    await cur.execute(
                        """
                        UPDATE supply_ingestion_jobs
                           SET status = %s,
                               lease_expires_at = NULL,
                               error_detail_json = %s::jsonb,
                               progress_seq = nextval('supply_job_progress_seq'),
                               updated_at_utc = NOW()
                         WHERE tenant_id = %s AND job_id = %s
                        """,
                        (
                            SupplyIngestionJobStatus.AWAITING_STEWARD_TRIAGE.value,
                            _compact_error_detail_json(demoted_prop, reason_code="CONCURRENT_FAMILY_REVISION_RACE"),
                            tenant_id,
                            job_id,
                        ),
                    )
                    return GreenSliceCommitOutcome(
                        committed=False,
                        job_id=str(job_id),
                        artifact_id=str(artifact_id),
                        job_status=SupplyIngestionJobStatus.AWAITING_STEWARD_TRIAGE.value,
                        demotion_reason=f"CONCURRENT_FAMILY_REVISION_RACE:{','.join(stale)}",
                    )

                # Guard against concurrent active C1_GENERATIVE_MASTER collision
                for sl in proposal.proposed_slices:
                    if sl.slice_role == SliceAuthorityRole.C1_GENERATIVE_MASTER:
                        await cur.execute(
                            """
                            SELECT artifact_id
                              FROM supply_source_slices
                             WHERE tenant_id = %s
                               AND target_family_code = %s
                               AND variant_partition_key = %s
                               AND slice_role = 'C1_GENERATIVE_MASTER'
                               AND slice_status = 'ACTIVE'
                               AND artifact_id <> %s
                             LIMIT 1
                            """,
                            (tenant_id, sl.target_family_code.upper(), sl.variant_partition_key, artifact_id),
                        )
                        if await cur.fetchone() is not None:
                            demoted_prop = replace(
                                proposal,
                                has_authority_conflict_with_existing=True,
                                triage_confidence_bps=min(proposal.triage_confidence_bps, 8800),
                            )
                            await cur.execute(
                                """
                                UPDATE supply_ingestion_jobs
                                   SET status = %s,
                                       lease_expires_at = NULL,
                                       error_detail_json = %s::jsonb,
                                       triage_provenance_json = %s::jsonb,
                                       progress_seq = nextval('supply_job_progress_seq'),
                                       updated_at_utc = NOW()
                                 WHERE tenant_id = %s AND job_id = %s
                                """,
                                (
                                    SupplyIngestionJobStatus.AWAITING_STEWARD_TRIAGE.value,
                                    _compact_error_detail_json(demoted_prop, reason_code="ACTIVE_C1_MASTER_CONFLICT"),
                                    _build_triage_provenance_json_str(demoted_prop),
                                    tenant_id,
                                    job_id,
                                ),
                            )
                            return GreenSliceCommitOutcome(
                                committed=False,
                                job_id=str(job_id),
                                artifact_id=str(artifact_id),
                                job_status=SupplyIngestionJobStatus.AWAITING_STEWARD_TRIAGE.value,
                                demotion_reason="ACTIVE_C1_MASTER_CONFLICT",
                            )

                committed: list[CommittedSourceSliceRecord] = []
                for sl in proposal.proposed_slices:
                    sl_id = uuid5(
                        NAMESPACE_URL,
                        f"supply-slice:{tenant_id}:{artifact_id}:{extraction_gen}:{sl.target_family_code.upper()}:{sl.variant_partition_key}:{sl.slice_role.value}",
                    )
                    mat = _authority_matrix_for_slice(sl)
                    await cur.execute(
                        """
                        INSERT INTO supply_source_slices (
                            slice_id, tenant_id, artifact_id, extraction_gen,
                            target_family_code, variant_partition_key, slice_role, slice_topology,
                            unit_indices, family_selector_hint, market_scope_tags, slice_status,
                            authority_matrix_json, triage_confidence_bps
                        )
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s::smallint[], %s, %s::text[], 'ACTIVE', %s::jsonb, %s)
                        ON CONFLICT (tenant_id, artifact_id, extraction_gen, target_family_code, variant_partition_key, slice_role)
                        DO UPDATE SET
                            slice_topology        = EXCLUDED.slice_topology,
                            unit_indices          = EXCLUDED.unit_indices,
                            family_selector_hint  = EXCLUDED.family_selector_hint,
                            market_scope_tags     = EXCLUDED.market_scope_tags,
                            slice_status          = 'ACTIVE',
                            authority_matrix_json = EXCLUDED.authority_matrix_json,
                            triage_confidence_bps = EXCLUDED.triage_confidence_bps
                        RETURNING slice_id, unit_start, unit_end, created_at_utc
                        """,
                        (
                            sl_id,
                            tenant_id,
                            artifact_id,
                            extraction_gen,
                            sl.target_family_code.upper(),
                            sl.variant_partition_key,
                            sl.slice_role.value,
                            sl.slice_topology.value,
                            list(sl.unit_indices),
                            sl.family_selector_hint,
                            [t.value for t in sl.market_scope_tags],
                            json.dumps(mat, ensure_ascii=False),
                            proposal.triage_confidence_bps,
                        ),
                    )
                    ins = await cur.fetchone()
                    committed.append(
                        CommittedSourceSliceRecord(
                            slice_id=str(ins[0]),
                            tenant_id=str(tenant_id),
                            artifact_id=str(artifact_id),
                            extraction_gen=extraction_gen,
                            target_family_code=sl.target_family_code.upper(),
                            variant_partition_key=sl.variant_partition_key,
                            slice_role=sl.slice_role,
                            slice_topology=sl.slice_topology,
                            unit_indices=sl.unit_indices,
                            unit_start=int(ins[1]),
                            unit_end=int(ins[2]),
                            family_selector_hint=sl.family_selector_hint,
                            market_scope_tags=tuple(t.value for t in sl.market_scope_tags),
                            slice_status=SliceLifecycleStatus.ACTIVE,
                            authority_matrix_json=mat,
                            triage_confidence_bps=proposal.triage_confidence_bps,
                            created_at_utc=ins[3].isoformat() if hasattr(ins[3], "isoformat") else str(ins[3]),
                            rationale_summary=sl.rationale_summary,
                        )
                    )

                new_epochs: dict[str, int] = {}
                for fam in touched_fams:
                    await cur.execute(
                        """
                        INSERT INTO supply_family_revision_heads (
                            tenant_id, target_family_code, family_epoch, last_artifact_id
                        )
                        VALUES (%s, %s, 1, %s)
                        ON CONFLICT (tenant_id, target_family_code)
                        DO UPDATE SET
                            family_epoch     = supply_family_revision_heads.family_epoch + 1,
                            last_artifact_id = EXCLUDED.last_artifact_id,
                            updated_at_utc   = NOW()
                        RETURNING family_epoch
                        """,
                        (tenant_id, fam, artifact_id),
                    )
                    ep_row = await cur.fetchone()
                    new_epochs[fam] = int(ep_row[0])

                # Park cleanly at batch barrier with 0 outbox rows (`#07` owns cohort seal & outbox!)
                await cur.execute(
                    """
                    UPDATE supply_ingestion_jobs
                       SET status = %s,
                           lease_expires_at = NULL,
                           error_detail_json = '{}'::jsonb,
                           triage_provenance_json = %s::jsonb,
                           progress_seq = nextval('supply_job_progress_seq'),
                           updated_at_utc = NOW()
                     WHERE tenant_id = %s AND job_id = %s
                    """,
                    (
                        SupplyIngestionJobStatus.TRIAGE_VERIFIED_AWAITING_BATCH_BARRIER.value,
                        _build_triage_provenance_json_str(proposal),
                        tenant_id,
                        job_id,
                    ),
                )

        return GreenSliceCommitOutcome(
            committed=True,
            job_id=str(job_id),
            artifact_id=str(artifact_id),
            job_status=SupplyIngestionJobStatus.TRIAGE_VERIFIED_AWAITING_BATCH_BARRIER.value,
            committed_slices=tuple(committed),
            updated_family_epochs=new_epochs,
        )

    async def park_amber_triage_proposal(
        self,
        *,
        tenant_id: UUID,
        job_id: UUID,
        artifact_id: UUID,
        proposal: SourceTriageProposal,
        reason_code: str,
    ) -> None:
        del artifact_id
        detail_str = _compact_error_detail_json(proposal, reason_code=reason_code)
        prov_str = _build_triage_provenance_json_str(proposal)
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    UPDATE supply_ingestion_jobs
                       SET status = %s,
                           lease_expires_at = NULL,
                           error_detail_json = %s::jsonb,
                           triage_provenance_json = %s::jsonb,
                           progress_seq = nextval('supply_job_progress_seq'),
                           updated_at_utc = NOW()
                     WHERE tenant_id = %s AND job_id = %s
                    """,
                    (
                        SupplyIngestionJobStatus.AWAITING_STEWARD_TRIAGE.value,
                        detail_str,
                        prov_str,
                        tenant_id,
                        job_id,
                    ),
                )

    async def resolve_steward_triage_cas(
        self,
        *,
        tenant_id: UUID,
        steward_oid: UUID,
        steward_display: str,
        roles_exercised: Sequence[str],
        command: StewardTriageResolutionCommand,
    ) -> StewardTriageResolutionOutcome:
        touched_fams = sorted(
            {
                sl.target_family_code.strip().upper()
                for item in command.items
                for sl in item.slices
            }
            | {str(k).strip().upper() for k in command.expected_family_epochs.keys()}
        )
        art_ids = [UUID(it.artifact_id) for it in command.items]

        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(SQL_SET_LOCAL_LOCK_TIMEOUT)
                await cur.execute(SQL_ACQUIRE_SORTED_FAMILY_ADVISORY_LOCKS, (str(tenant_id), touched_fams))

                # Load total units per target artifact & validate command structurally
                await cur.execute(
                    """
                    SELECT artifact_id, COALESCE(page_or_unit_count, 1)
                      FROM supply_source_artifacts
                     WHERE tenant_id = %s AND artifact_id = ANY(%s)
                    """,
                    (tenant_id, art_ids),
                )
                unit_map = {str(r[0]): max(1, int(r[1])) for r in await cur.fetchall()}
                cmd_errs = validate_steward_resolution_command(command, artifact_total_units=unit_map)
                if cmd_errs:
                    raise ValueError(f"INVALID_STEWARD_RESOLUTION: {'; '.join(cmd_errs)}")

                # Defense-in-depth (`B4`): pre-#07 staged jobs may be re-edited; sealed COMMITTED_REGIME_1 jobs are immutable
                job_uuids = [UUID(it.job_id) for it in command.items]
                await cur.execute(
                    """
                    SELECT job_id, status
                      FROM supply_ingestion_jobs
                     WHERE tenant_id = %s AND job_id = ANY(%s)
                    """,
                    (tenant_id, job_uuids),
                )
                for jid_r, st_r in await cur.fetchall():
                    if str(st_r) == SupplyIngestionJobStatus.COMMITTED_REGIME_1.value:
                        raise ValueError(
                            f"JOB_ALREADY_SEALED_REGIME_1: job '{jid_r}' is already sealed and cannot be re-opened."
                        )

                # Strict CAS check on expected_family_epochs (`409 STALE_TRIAGE_EPOCH` on mismatch!)
                await cur.execute(
                    """
                    SELECT target_family_code, family_epoch
                      FROM supply_family_revision_heads
                     WHERE tenant_id = %s AND target_family_code = ANY(%s)
                    """,
                    (tenant_id, touched_fams),
                )
                db_epochs = {str(r[0]).upper(): int(r[1]) for r in await cur.fetchall()}
                for f in touched_fams:
                    db_epochs.setdefault(f, 0)
                stale_fams = tuple(
                    f
                    for f in touched_fams
                    if f in {k.upper() for k in command.expected_family_epochs}
                    and db_epochs[f] != int(command.expected_family_epochs.get(f, 0))
                )
                if stale_fams:
                    raise StaleTriageEpochError(
                        f"Stale family_epoch for {', '.join(stale_fams)}; reload Screen 5A triage card.",
                        stale_families=stale_fams,
                        current_family_epochs=db_epochs,
                    )

                # Supersede prior slices first (Mode 3) so unique active C1 index never collides
                superseded_ids: list[str] = []
                if command.superseded_slice_ids:
                    sup_uuids = [UUID(s) for s in command.superseded_slice_ids]
                    await cur.execute(
                        """
                        UPDATE supply_source_slices
                           SET slice_status = 'SUPERSEDED_BY_REVISION'
                         WHERE tenant_id = %s
                           AND slice_id = ANY(%s)
                           AND slice_status = 'ACTIVE'
                        RETURNING slice_id
                        """,
                        (tenant_id, sup_uuids),
                    )
                    superseded_ids = [str(r[0]) for r in await cur.fetchall()]

                # Commit approved slices
                committed: list[CommittedSourceSliceRecord] = []
                for item in command.items:
                    for sl in item.slices:
                        sl_id = uuid5(
                            NAMESPACE_URL,
                            f"supply-slice:{tenant_id}:{item.artifact_id}:{item.extraction_gen}:{sl.target_family_code.upper()}:{sl.variant_partition_key}:{sl.slice_role.value}",
                        )
                        mat = _authority_matrix_for_slice(sl)
                        await cur.execute(
                            """
                            INSERT INTO supply_source_slices (
                                slice_id, tenant_id, artifact_id, extraction_gen,
                                target_family_code, variant_partition_key, slice_role, slice_topology,
                                unit_indices, family_selector_hint, market_scope_tags, slice_status,
                                authority_matrix_json, triage_confidence_bps
                            )
                            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s::smallint[], %s, %s::text[], 'ACTIVE', %s::jsonb, 10000)
                            ON CONFLICT (tenant_id, artifact_id, extraction_gen, target_family_code, variant_partition_key, slice_role)
                            DO UPDATE SET
                                slice_topology        = EXCLUDED.slice_topology,
                                unit_indices          = EXCLUDED.unit_indices,
                                family_selector_hint  = EXCLUDED.family_selector_hint,
                                market_scope_tags     = EXCLUDED.market_scope_tags,
                                slice_status          = 'ACTIVE',
                                authority_matrix_json = EXCLUDED.authority_matrix_json,
                                triage_confidence_bps = 10000
                            RETURNING slice_id, unit_start, unit_end, created_at_utc
                            """,
                            (
                                sl_id,
                                tenant_id,
                                UUID(item.artifact_id),
                                item.extraction_gen,
                                sl.target_family_code.upper(),
                                sl.variant_partition_key,
                                sl.slice_role.value,
                                sl.slice_topology.value,
                                list(sl.unit_indices),
                                sl.family_selector_hint,
                                [t.value for t in sl.market_scope_tags],
                                json.dumps(mat, ensure_ascii=False),
                            ),
                        )
                        ins = await cur.fetchone()
                        committed.append(
                            CommittedSourceSliceRecord(
                                slice_id=str(ins[0]),
                                tenant_id=str(tenant_id),
                                artifact_id=item.artifact_id,
                                extraction_gen=item.extraction_gen,
                                target_family_code=sl.target_family_code.upper(),
                                variant_partition_key=sl.variant_partition_key,
                                slice_role=sl.slice_role,
                                slice_topology=sl.slice_topology,
                                unit_indices=sl.unit_indices,
                                unit_start=int(ins[1]),
                                unit_end=int(ins[2]),
                                family_selector_hint=sl.family_selector_hint,
                                market_scope_tags=tuple(t.value for t in sl.market_scope_tags),
                                slice_status=SliceLifecycleStatus.ACTIVE,
                                authority_matrix_json=mat,
                                triage_confidence_bps=10_000,
                                created_at_utc=ins[3].isoformat() if hasattr(ins[3], "isoformat") else str(ins[3]),
                                rationale_summary=sl.rationale_summary,
                            )
                        )

                # Advance family_epoch for all touched families
                new_epochs: dict[str, int] = {}
                last_art_uuid = UUID(command.items[-1].artifact_id)
                for fam in touched_fams:
                    await cur.execute(
                        """
                        INSERT INTO supply_family_revision_heads (
                            tenant_id, target_family_code, family_epoch, last_artifact_id
                        )
                        VALUES (%s, %s, 1, %s)
                        ON CONFLICT (tenant_id, target_family_code)
                        DO UPDATE SET
                            family_epoch     = supply_family_revision_heads.family_epoch + 1,
                            last_artifact_id = EXCLUDED.last_artifact_id,
                            updated_at_utc   = NOW()
                        RETURNING family_epoch
                        """,
                        (tenant_id, fam, last_art_uuid),
                    )
                    ep_row = await cur.fetchone()
                    new_epochs[fam] = int(ep_row[0])

                # Ensure active Ed25519 notary key registered in notary_public_keys (`005.sql:549` FK)
                payload_dict, jcs_bytes, jcs_sha = build_steward_triage_pin_jcs_payload(
                    tenant_id=str(tenant_id),
                    steward_oid=str(steward_oid),
                    steward_display=steward_display,
                    roles_exercised=roles_exercised,
                    command=command,
                    committed_slice_ids=[c.slice_id for c in committed],
                    new_family_epochs=new_epochs,
                )
                key_id, pub_hex, sig_hex = self._notary.sign_jcs_payload_raw(jcs_bytes)
                await cur.execute(
                    """
                    INSERT INTO notary_public_keys (key_id, tenant_id, algorithm, public_key_hex, is_active)
                    VALUES (%s, %s, 'Ed25519', %s, TRUE)
                    ON CONFLICT (key_id) DO NOTHING
                    """,
                    (key_id, tenant_id, pub_hex),
                )
                await cur.execute(
                    "SELECT compromised_revoked_at_utc FROM notary_public_keys WHERE key_id = %s",
                    (key_id,),
                )
                krow = await cur.fetchone()
                if krow is not None and krow[0] is not None:
                    raise PermissionError(f"NOTARY_KEY_COMPROMISED: '{key_id}'!")

                pins: list[StewardTriagePinRecord] = []
                transitioned_jids: list[str] = []
                roles_sorted = tuple(sorted(str(r) for r in roles_exercised))
                for item in command.items:
                    pin_id = uuid4()
                    await cur.execute(
                        """
                        INSERT INTO supply_steward_triage_pins (
                            triage_pin_id, tenant_id, job_id, artifact_id,
                            steward_oid, steward_display, roles_exercised, resolution_kind,
                            pin_payload_jcs_json, pin_jcs_sha256, notary_key_id, ed25519_sig_hex
                        )
                        VALUES (%s, %s, %s, %s, %s, %s, %s::text[], %s, %s::jsonb, %s, %s, %s)
                        RETURNING pinned_at_utc
                        """,
                        (
                            pin_id,
                            tenant_id,
                            UUID(item.job_id),
                            UUID(item.artifact_id),
                            steward_oid,
                            steward_display,
                            list(roles_sorted),
                            command.resolution_mode.value,
                            jcs_bytes.decode("utf-8"),
                            jcs_sha,
                            key_id,
                            sig_hex,
                        ),
                    )
                    prow = await cur.fetchone()
                    pins.append(
                        StewardTriagePinRecord(
                            triage_pin_id=str(pin_id),
                            tenant_id=str(tenant_id),
                            job_id=item.job_id,
                            artifact_id=item.artifact_id,
                            steward_oid=str(steward_oid),
                            steward_display=steward_display,
                            roles_exercised=roles_sorted,
                            resolution_kind=command.resolution_mode.value,
                            pin_payload_jcs_json=payload_dict,
                            pin_jcs_sha256=jcs_sha,
                            notary_key_id=key_id,
                            ed25519_sig_hex=sig_hex,
                            pinned_at_utc=prow[0].isoformat() if hasattr(prow[0], "isoformat") else str(prow[0]),
                        )
                    )
                    await cur.execute(
                        """
                        UPDATE supply_ingestion_jobs
                           SET status = %s,
                               resolved_triage_pin_id = %s,
                               lease_expires_at = NULL,
                               error_detail_json = '{}'::jsonb,
                               progress_seq = nextval('supply_job_progress_seq'),
                               updated_at_utc = NOW()
                         WHERE tenant_id = %s AND job_id = %s
                        """,
                        (
                            SupplyIngestionJobStatus.TRIAGE_VERIFIED_AWAITING_BATCH_BARRIER.value,
                            pin_id,
                            tenant_id,
                            UUID(item.job_id),
                        ),
                    )
                    transitioned_jids.append(item.job_id)

        return StewardTriageResolutionOutcome(
            triage_pins=tuple(pins),
            committed_slices=tuple(committed),
            superseded_slice_ids=tuple(superseded_ids),
            updated_family_epochs=new_epochs,
            transitioned_job_ids=tuple(transitioned_jids),
            outbox_rows_emitted_count=0,
        )

    async def get_batch_triage_queue(
        self,
        tenant_id: UUID,
        *,
        batch_id: UUID | None = None,
        include_green: bool = True,
    ) -> BatchTriageQueueSnapshot:
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT target_family_code, family_epoch
                      FROM supply_family_revision_heads
                     WHERE tenant_id = %s
                    """,
                    (tenant_id,),
                )
                epochs = {str(r[0]).upper(): int(r[1]) for r in await cur.fetchall()}

                await cur.execute(
                    """
                    SELECT s.slice_id, s.tenant_id, s.artifact_id, s.extraction_gen,
                           s.target_family_code, s.variant_partition_key, s.slice_role,
                           s.slice_topology, s.unit_indices, s.unit_start, s.unit_end,
                           s.family_selector_hint, s.market_scope_tags, s.slice_status,
                           s.authority_matrix_json, s.triage_confidence_bps, s.created_at_utc,
                           a.original_filename
                      FROM supply_source_slices s
                      JOIN supply_source_artifacts a
                        ON a.tenant_id = s.tenant_id AND a.artifact_id = s.artifact_id
                     WHERE s.tenant_id = %s AND s.slice_status = 'ACTIVE'
                    """,
                    (tenant_id,),
                )
                slices_by_art: dict[str, list[CommittedSourceSliceRecord]] = {}
                existing_summaries: list[ExistingActiveSliceSummary] = []
                for sr in await cur.fetchall():
                    mat = json.loads(sr[14]) if isinstance(sr[14], str) else dict(sr[14] or {})
                    rec = CommittedSourceSliceRecord(
                        slice_id=str(sr[0]),
                        tenant_id=str(sr[1]),
                        artifact_id=str(sr[2]),
                        extraction_gen=int(sr[3]),
                        target_family_code=str(sr[4]).upper(),
                        variant_partition_key=str(sr[5]),
                        slice_role=SliceAuthorityRole(str(sr[6])),
                        slice_topology=SliceTopology(str(sr[7])),
                        unit_indices=tuple(int(u) for u in (sr[8] or ())),
                        unit_start=int(sr[9]),
                        unit_end=int(sr[10]),
                        family_selector_hint=str(sr[11]) if sr[11] is not None else None,
                        market_scope_tags=tuple(str(t) for t in (sr[12] or ())),
                        slice_status=SliceLifecycleStatus(str(sr[13])),
                        authority_matrix_json=mat,
                        triage_confidence_bps=int(sr[15]),
                        created_at_utc=sr[16].isoformat() if hasattr(sr[16], "isoformat") else str(sr[16]),
                        rationale_summary=str(mat.get("rationale_summary", "")),
                    )
                    if include_green:
                        slices_by_art.setdefault(rec.artifact_id, []).append(rec)
                    existing_summaries.append(
                        ExistingActiveSliceSummary(
                            slice_id=rec.slice_id,
                            artifact_id=rec.artifact_id,
                            original_filename=str(sr[17]),
                            target_family_code=rec.target_family_code,
                            variant_partition_key=rec.variant_partition_key,
                            slice_role=rec.slice_role,
                            slice_topology=rec.slice_topology,
                            unit_indices=rec.unit_indices,
                            density_points=int((mat.get("density_score") or {}).get("score_points", 0)),
                        )
                    )

                await cur.execute(
                    """
                    SELECT DISTINCT ON (j.artifact_id)
                           j.job_id, j.batch_id, j.artifact_id,
                           a.active_extraction_gen, a.original_filename, a.relative_path,
                           COALESCE(a.page_or_unit_count, j.total_units, 1),
                           j.status, j.error_detail_json, j.resolved_triage_pin_id,
                           a.active_extractor_version, j.triage_provenance_json
                      FROM supply_ingestion_jobs j
                      JOIN supply_source_artifacts a
                        ON a.tenant_id = j.tenant_id AND a.artifact_id = j.artifact_id
                     WHERE j.tenant_id = %s
                       AND j.artifact_id IS NOT NULL
                       AND a.artifact_status <> 'PURGED_PRE_EPOCH'
                       AND (%s::uuid IS NULL OR j.batch_id = %s::uuid)
                     ORDER BY j.artifact_id, j.progress_seq DESC
                    """,
                    (tenant_id, batch_id, batch_id),
                )
                job_rows = await cur.fetchall()
                outbox_cnt = await self._count_outbox_with_cur(cur, tenant_id)

        amber_cards: list[TriageQueueItemCard] = []
        green_cards: list[TriageQueueItemCard] = []
        green_total_cnt = 0
        pending_w5 = 0
        for jr in job_rows:
            st = str(jr[7])
            if st in (
                SupplyIngestionJobStatus.TRIAGE_VERIFIED_AWAITING_BATCH_BARRIER.value,
                SupplyIngestionJobStatus.COMMITTED_REGIME_1.value,
            ):
                green_total_cnt += 1
                if not include_green:
                    continue
            elif (
                st in (
                    SupplyIngestionJobStatus.ARRIVED_VERIFIED_W2.value,
                    SupplyIngestionJobStatus.TRIAGING_AUTHORITY.value,
                )
                and str(jr[10]) != "pending-stage-w4"
            ):
                pending_w5 += 1
                continue
            elif st != SupplyIngestionJobStatus.AWAITING_STEWARD_TRIAGE.value:
                continue

            detail = json.loads(jr[8]) if isinstance(jr[8], str) else dict(jr[8] or {})
            prop_raw = detail.get("triage_proposal")
            prop = SourceTriageProposal.from_dict(prop_raw) if isinstance(prop_raw, Mapping) else None
            if prop is None and detail.get("spilled_to_blob"):
                prop = await hydrate_spilled_triage_proposal_from_blob(
                    detail, blob_vault=self._blob_vault, tenant_id=tenant_id
                )
            prov_raw = jr[11]
            if isinstance(prov_raw, str) and prov_raw.strip():
                prov_raw = json.loads(prov_raw)
            prov = (
                TriageExplainabilityProvenance.from_dict(prov_raw)
                if isinstance(prov_raw, Mapping) and prov_raw
                else None
            )
            eff_trace_id = (
                (prov.w3c_trace_id if prov is not None else None)
                or (prop.w3c_trace_id if prop is not None else None)
            )
            card = TriageQueueItemCard(
                job_id=str(jr[0]),
                batch_id=str(jr[1]),
                artifact_id=str(jr[2]),
                extraction_gen=int(jr[3]),
                original_filename=str(jr[4]),
                relative_path=str(jr[5]),
                total_units=max(1, int(jr[6])),
                job_status=st,
                error_code=str(detail.get("error_code")) if detail.get("error_code") else None,
                proposal=prop,
                committed_slices=tuple(slices_by_art.get(str(jr[2]), ())),
                resolved_triage_pin_id=str(jr[9]) if jr[9] is not None else None,
                page1_heading=prop.page1_heading if prop is not None else None,
                triage_provenance=prov,
                w3c_trace_id=eff_trace_id,
            )
            if st == SupplyIngestionJobStatus.AWAITING_STEWARD_TRIAGE.value:
                amber_cards.append(card)
            else:
                green_cards.append(card)

        return _build_split_triage_queue_snapshot(
            tenant_id=str(tenant_id),
            batch_id=str(batch_id) if batch_id else None,
            amber_cards=amber_cards,
            green_cards=green_cards,
            existing_active_slices=existing_summaries,
            current_family_epochs=epochs,
            pending_w5_count=pending_w5,
            outbox_rows_emitted_count=outbox_cnt,
            green_staged_total_count=green_total_cnt,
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
        clamped_limit = max(1, min(200, int(limit)))
        clamped_offset = max(0, int(offset))
        norm_q = (search_query or "").strip()
        like_pat = f"%{norm_q}%" if norm_q else None
        norm_status = (status_filter or "all").strip().lower()
        norm_role = (role_filter or "").strip().upper() or None
        norm_group = "flat" if (group_by or "").strip().lower() == "flat" else "family"
        order_sql = (
            "ORDER BY rb.original_filename ASC"
            if norm_group == "flat"
            else "ORDER BY COALESCE(rb.primary_family, '~') ASC, rb.original_filename ASC"
        )

        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                base_cte = """
                    WITH latest_jobs AS (
                        SELECT DISTINCT ON (j.artifact_id)
                               j.job_id, j.batch_id, j.artifact_id,
                               a.active_extraction_gen, a.original_filename, a.relative_path,
                               COALESCE(a.page_or_unit_count, j.total_units, 1) AS total_units,
                               j.status AS job_status, j.resolved_triage_pin_id,
                               j.triage_provenance_json
                          FROM supply_ingestion_jobs j
                          JOIN supply_source_artifacts a
                            ON a.tenant_id = j.tenant_id AND a.artifact_id = j.artifact_id
                         WHERE j.tenant_id = %s
                           AND j.artifact_id IS NOT NULL
                           AND a.artifact_status <> 'PURGED_PRE_EPOCH'
                           AND (%s::uuid IS NULL OR j.batch_id = %s::uuid)
                         ORDER BY j.artifact_id, j.progress_seq DESC
                    ),
                    ready_base AS (
                        SELECT lj.*,
                               (
                                   SELECT UPPER(s.target_family_code)
                                     FROM supply_source_slices s
                                    WHERE s.tenant_id = %s
                                      AND s.artifact_id = lj.artifact_id
                                      AND s.slice_status = 'ACTIVE'
                                    ORDER BY (s.slice_role = 'C1_GENERATIVE_MASTER') DESC,
                                             UPPER(s.target_family_code) ASC
                                    LIMIT 1
                               ) AS primary_family
                          FROM latest_jobs lj
                         WHERE lj.job_status IN ('TRIAGE_VERIFIED_AWAITING_BATCH_BARRIER', 'COMMITTED_REGIME_1')
                    )
                """
                filter_where = """
                    WHERE (
                           %s = 'all'
                        OR (%s = 'staged' AND rb.job_status = 'TRIAGE_VERIFIED_AWAITING_BATCH_BARRIER')
                        OR (%s = 'sealed' AND rb.job_status = 'COMMITTED_REGIME_1')
                    )
                      AND (
                           %s::text IS NULL
                        OR EXISTS (
                            SELECT 1
                              FROM supply_source_slices sr
                             WHERE sr.tenant_id = %s
                               AND sr.artifact_id = rb.artifact_id
                               AND sr.slice_status = 'ACTIVE'
                               AND sr.slice_role = %s
                        )
                    )
                      AND (
                           %s::text IS NULL
                        OR rb.original_filename ILIKE %s
                        OR rb.relative_path ILIKE %s
                        OR COALESCE(rb.primary_family, '') ILIKE %s
                        OR EXISTS (
                            SELECT 1
                              FROM supply_source_slices sq
                             WHERE sq.tenant_id = %s
                               AND sq.artifact_id = rb.artifact_id
                               AND sq.slice_status = 'ACTIVE'
                               AND sq.target_family_code ILIKE %s
                        )
                    )
                """
                await cur.execute(
                    base_cte
                    + """
                    SELECT
                        COUNT(*),
                        COUNT(*) FILTER (WHERE job_status = 'TRIAGE_VERIFIED_AWAITING_BATCH_BARRIER'),
                        COUNT(*) FILTER (WHERE job_status = 'COMMITTED_REGIME_1')
                      FROM ready_base
                    """,
                    (tenant_id, batch_id, batch_id, tenant_id),
                )
                cnt_row = await cur.fetchone()
                total_cnt = int(cnt_row[0]) if cnt_row else 0
                staged_cnt = int(cnt_row[1]) if cnt_row else 0
                sealed_cnt = int(cnt_row[2]) if cnt_row else 0

                filter_params = (
                    norm_status,
                    norm_status,
                    norm_status,
                    norm_role,
                    tenant_id,
                    norm_role,
                    like_pat,
                    like_pat,
                    like_pat,
                    like_pat,
                    tenant_id,
                    like_pat,
                )
                await cur.execute(
                    base_cte
                    + " SELECT COALESCE(rb.primary_family, 'UNASSIGNED') AS fam, COUNT(*) FROM ready_base rb "
                    + filter_where
                    + " GROUP BY 1 ORDER BY 1 ASC",
                    (tenant_id, batch_id, batch_id, tenant_id, *filter_params),
                )
                facet_rows = await cur.fetchall()
                family_facets = tuple(
                    ReadyTriageFamilyFacet(family_code=str(fr[0]), count=int(fr[1]))
                    for fr in facet_rows
                )
                filtered_cnt = sum(f.count for f in family_facets)

                await cur.execute(
                    base_cte
                    + """
                    SELECT rb.job_id, rb.batch_id, rb.artifact_id, rb.active_extraction_gen,
                           rb.original_filename, rb.relative_path, rb.total_units,
                           rb.job_status, rb.resolved_triage_pin_id, rb.triage_provenance_json
                      FROM ready_base rb
                    """
                    + filter_where
                    + f" {order_sql} LIMIT %s OFFSET %s",
                    (tenant_id, batch_id, batch_id, tenant_id, *filter_params, clamped_limit, clamped_offset),
                )
                page_rows = await cur.fetchall()

                slices_by_art: dict[str, list[CommittedSourceSliceRecord]] = {}
                if page_rows:
                    page_art_ids = [r[2] for r in page_rows]
                    await cur.execute(
                        """
                        SELECT s.slice_id, s.tenant_id, s.artifact_id, s.extraction_gen,
                               s.target_family_code, s.variant_partition_key, s.slice_role,
                               s.slice_topology, s.unit_indices, s.unit_start, s.unit_end,
                               s.family_selector_hint, s.market_scope_tags, s.slice_status,
                               s.authority_matrix_json, s.triage_confidence_bps, s.created_at_utc
                          FROM supply_source_slices s
                         WHERE s.tenant_id = %s
                           AND s.artifact_id = ANY(%s)
                           AND s.slice_status = 'ACTIVE'
                         ORDER BY UPPER(s.target_family_code) ASC, s.unit_start ASC
                        """,
                        (tenant_id, page_art_ids),
                    )
                    for sr in await cur.fetchall():
                        mat = json.loads(sr[14]) if isinstance(sr[14], str) else dict(sr[14] or {})
                        rec = CommittedSourceSliceRecord(
                            slice_id=str(sr[0]),
                            tenant_id=str(sr[1]),
                            artifact_id=str(sr[2]),
                            extraction_gen=int(sr[3]),
                            target_family_code=str(sr[4]).upper(),
                            variant_partition_key=str(sr[5]),
                            slice_role=SliceAuthorityRole(str(sr[6])),
                            slice_topology=SliceTopology(str(sr[7])),
                            unit_indices=tuple(int(u) for u in (sr[8] or ())),
                            unit_start=int(sr[9]),
                            unit_end=int(sr[10]),
                            family_selector_hint=str(sr[11]) if sr[11] is not None else None,
                            market_scope_tags=tuple(str(t) for t in (sr[12] or ())),
                            slice_status=SliceLifecycleStatus(str(sr[13])),
                            authority_matrix_json=mat,
                            triage_confidence_bps=int(sr[15]),
                            created_at_utc=sr[16].isoformat() if hasattr(sr[16], "isoformat") else str(sr[16]),
                            rationale_summary=str(mat.get("rationale_summary", "")),
                        )
                        slices_by_art.setdefault(rec.artifact_id, []).append(rec)

        cards_list: list[TriageQueueItemCard] = []
        for pr in page_rows:
            prov_raw = pr[9]
            if isinstance(prov_raw, str) and prov_raw.strip():
                prov_raw = json.loads(prov_raw)
            prov = (
                TriageExplainabilityProvenance.from_dict(prov_raw)
                if isinstance(prov_raw, Mapping) and prov_raw
                else None
            )
            cards_list.append(
                TriageQueueItemCard(
                    job_id=str(pr[0]),
                    batch_id=str(pr[1]),
                    artifact_id=str(pr[2]),
                    extraction_gen=int(pr[3]),
                    original_filename=str(pr[4]),
                    relative_path=str(pr[5]),
                    total_units=max(1, int(pr[6])),
                    job_status=str(pr[7]),
                    error_code=None,
                    proposal=None,
                    committed_slices=tuple(slices_by_art.get(str(pr[2]), ())),
                    resolved_triage_pin_id=str(pr[8]) if pr[8] is not None else None,
                    page1_heading=None,
                    triage_provenance=prov,
                    w3c_trace_id=prov.w3c_trace_id if prov is not None else None,
                )
            )
        cards = tuple(cards_list)
        return ReadyTriagePageSnapshot(
            tenant_id=str(tenant_id),
            batch_id=str(batch_id) if batch_id else None,
            group_by=norm_group,
            total_count=total_cnt,
            staged_count=staged_cnt,
            sealed_count=sealed_cnt,
            filtered_count=filtered_cnt,
            offset=clamped_offset,
            limit=clamped_limit,
            has_more=(clamped_offset + len(cards)) < filtered_cnt,
            items=cards,
            family_facets=family_facets,
        )

    async def enqueue_corpus_triage_job(
        self,
        tenant_id: UUID,
        *,
        batch_id: UUID | None = None,
    ) -> tuple[int, tuple[str, ...]]:
        """Marks pending W5 jobs `TRIAGING_AUTHORITY` with `lease_expires_at < NOW()` so `050.sql` wakes KEDA."""
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    WITH latest_pending AS (
                        SELECT DISTINCT ON (j.artifact_id)
                               j.job_id, j.batch_id, j.status, a.active_extractor_version
                          FROM supply_ingestion_jobs j
                          JOIN supply_source_artifacts a
                            ON a.tenant_id = j.tenant_id AND a.artifact_id = j.artifact_id
                         WHERE j.tenant_id = %s
                           AND j.artifact_id IS NOT NULL
                           AND a.artifact_status <> 'PURGED_PRE_EPOCH'
                           AND (%s::uuid IS NULL OR j.batch_id = %s::uuid)
                         ORDER BY j.artifact_id, j.progress_seq DESC
                    )
                    UPDATE supply_ingestion_jobs target
                       SET status           = 'TRIAGING_AUTHORITY',
                           lease_owner      = NULL,
                           lease_expires_at = NOW() - interval '1 second',
                           progress_seq     = nextval('supply_job_progress_seq'),
                           updated_at_utc   = NOW()
                      FROM latest_pending lp
                     WHERE target.tenant_id = %s
                       AND target.job_id = lp.job_id
                       AND lp.status IN ('ARRIVED_VERIFIED_W2', 'TRIAGING_AUTHORITY')
                       AND lp.active_extractor_version <> 'pending-stage-w4'
                    RETURNING target.batch_id
                    """,
                    (tenant_id, batch_id, batch_id, tenant_id),
                )
                rows = await cur.fetchall()
                await self._record_post_dml_wal_lsn(cur)
                batch_ids = tuple(dict.fromkeys(str(r[0]) for r in rows if r[0] is not None))
                return len(rows), batch_ids

    async def _count_outbox_with_cur(self, cur: Any, tenant_id: UUID) -> int:
        await cur.execute("SELECT to_regclass('public.supply_transactional_outbox')")
        reg = await cur.fetchone()
        if not reg or reg[0] is None:
            return 0
        await cur.execute(
            "SELECT COUNT(*) FROM supply_transactional_outbox WHERE tenant_id = %s",
            (tenant_id,),
        )
        row = await cur.fetchone()
        return int(row[0]) if row else 0

    async def load_job_triage_advisory_context_ro_async(
        self,
        tenant_id: UUID,
        *,
        job_id: UUID,
    ) -> StewardTriageAdvisoryContext | None:
        """Strictly read-only (`SET LOCAL TRANSACTION READ ONLY`) job + digest context load for 5A Ask/Re-propose."""
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT j.job_id, j.batch_id, j.artifact_id,
                           a.active_extraction_gen, a.original_filename, a.relative_path,
                           a.artifact_class, trim(a.file_sha256),
                           COALESCE(a.page_or_unit_count, j.total_units, 1),
                           j.error_detail_json, j.triage_provenance_json
                      FROM supply_ingestion_jobs j
                      JOIN supply_source_artifacts a
                        ON a.tenant_id = j.tenant_id AND a.artifact_id = j.artifact_id
                     WHERE j.tenant_id = %s
                       AND j.job_id = %s
                       AND a.artifact_status <> 'PURGED_PRE_EPOCH'
                     LIMIT 1
                    """,
                    (tenant_id, job_id),
                )
                jr = await cur.fetchone()
                if jr is None or jr[2] is None:
                    return None
                art_uuid = jr[2]
                gen = int(jr[3])
                total_u = max(1, int(jr[8]))

                await cur.execute(
                    """
                    SELECT s.slice_id, s.artifact_id, a.original_filename,
                           s.target_family_code, s.variant_partition_key,
                           s.slice_role, s.slice_topology, s.unit_indices,
                           s.authority_matrix_json
                      FROM supply_source_slices s
                      JOIN supply_source_artifacts a
                        ON a.tenant_id = s.tenant_id AND a.artifact_id = s.artifact_id
                     WHERE s.tenant_id = %s
                       AND s.slice_status = 'ACTIVE'
                    """,
                    (tenant_id,),
                )
                ex_rows = await cur.fetchall()
                existing_slices = tuple(
                    ExistingActiveSliceSummary(
                        slice_id=str(r[0]),
                        artifact_id=str(r[1]),
                        original_filename=str(r[2]),
                        target_family_code=str(r[3]).upper(),
                        variant_partition_key=str(r[4]),
                        slice_role=SliceAuthorityRole(str(r[5])),
                        slice_topology=SliceTopology(str(r[6])),
                        unit_indices=tuple(int(u) for u in (r[7] or ())),
                        density_points=int(
                            ((r[8] or {}).get("density_score") or {}).get("score_points", 0)
                        ),
                        cousin_taxonomy_edge_hint=(
                            dict((r[8] or {}).get("cousin_taxonomy_edge_hint"))
                            if isinstance((r[8] or {}).get("cousin_taxonomy_edge_hint"), Mapping)
                            else None
                        ),
                    )
                    for r in ex_rows
                )

                await cur.execute(
                    """
                    SELECT target_family_code, family_epoch
                      FROM supply_family_revision_heads
                     WHERE tenant_id = %s
                    """,
                    (tenant_id,),
                )
                all_epochs = {str(r[0]).upper(): int(r[1]) for r in await cur.fetchall()}

                await cur.execute(
                    """
                    SELECT s.slice_id, s.tenant_id, s.artifact_id, s.extraction_gen,
                           s.target_family_code, s.variant_partition_key, s.slice_role,
                           s.slice_topology, s.unit_indices, s.unit_start, s.unit_end,
                           s.family_selector_hint, s.market_scope_tags, s.slice_status,
                           s.authority_matrix_json, s.triage_confidence_bps, s.created_at_utc
                      FROM supply_source_slices s
                     WHERE s.tenant_id = %s
                       AND s.artifact_id = %s
                       AND s.slice_status = 'ACTIVE'
                     ORDER BY s.unit_start ASC, UPPER(s.target_family_code) ASC
                    """,
                    (tenant_id, art_uuid),
                )
                art_committed: list[CommittedSourceSliceRecord] = []
                for sr in await cur.fetchall():
                    mat = json.loads(sr[14]) if isinstance(sr[14], str) else dict(sr[14] or {})
                    art_committed.append(
                        CommittedSourceSliceRecord(
                            slice_id=str(sr[0]),
                            tenant_id=str(sr[1]),
                            artifact_id=str(sr[2]),
                            extraction_gen=int(sr[3]),
                            target_family_code=str(sr[4]).upper(),
                            variant_partition_key=str(sr[5]),
                            slice_role=SliceAuthorityRole(str(sr[6])),
                            slice_topology=SliceTopology(str(sr[7])),
                            unit_indices=tuple(int(u) for u in (sr[8] or ())),
                            unit_start=int(sr[9]),
                            unit_end=int(sr[10]),
                            family_selector_hint=str(sr[11]) if sr[11] is not None else None,
                            market_scope_tags=tuple(str(t) for t in (sr[12] or ())),
                            slice_status=SliceLifecycleStatus(str(sr[13])),
                            authority_matrix_json=mat,
                            triage_confidence_bps=int(sr[15]),
                            created_at_utc=sr[16].isoformat() if hasattr(sr[16], "isoformat") else str(sr[16]),
                            rationale_summary=str(mat.get("rationale_summary", "")),
                        )
                    )

                await cur.execute(
                    """
                    SELECT r.unit_index, c.optical_conf_bps, c.structural_digest_json
                      FROM supply_artifact_unit_refs r
                      JOIN supply_page_extraction_cache c
                        ON c.tenant_id = r.tenant_id AND c.unit_sha256 = r.unit_sha256
                     WHERE r.tenant_id = %s
                       AND r.artifact_id = %s
                       AND r.extraction_gen = %s
                       AND r.is_active_ref = TRUE
                     ORDER BY r.unit_index ASC, c.normalizer_version DESC
                    """,
                    (tenant_id, art_uuid, gen),
                )
                page_meta: dict[int, tuple[int, dict[str, Any]]] = {}
                for pr in await cur.fetchall():
                    ui = int(pr[0])
                    if ui not in page_meta:
                        dig = json.loads(pr[2]) if isinstance(pr[2], str) else dict(pr[2] or {})
                        page_meta[ui] = (int(pr[1]), dig)

                await cur.execute(
                    """
                    SELECT unit_index, block_lexorank, anchor_kind, optical_conf_bps, coord_payload
                      FROM supply_coordinate_anchors
                     WHERE tenant_id = %s
                       AND artifact_id = %s
                       AND extraction_gen = %s
                       AND is_active_anchor = TRUE
                     ORDER BY unit_index ASC, block_lexorank ASC
                    """,
                    (tenant_id, art_uuid, gen),
                )
                anchors_by_unit: dict[int, list[AnchorDigestSnippet]] = {}
                for ar in await cur.fetchall():
                    cp = json.loads(ar[4]) if isinstance(ar[4], str) else dict(ar[4] or {})
                    facets = cp.get("table_facets") or []
                    anchors_by_unit.setdefault(int(ar[0]), []).append(
                        AnchorDigestSnippet(
                            unit_index=int(ar[0]),
                            block_lexorank=str(ar[1]),
                            anchor_kind=str(ar[2]),
                            optical_conf_bps=int(ar[3]),
                            markdown_preview=str(cp.get("markdown_preview") or ""),
                            table_archetype_hint=(
                                str(cp.get("primary_archetype") or cp.get("table_archetype_hint"))
                                if (cp.get("primary_archetype") or cp.get("table_archetype_hint"))
                                else None
                            ),
                            has_dimensional_mm="HAS_DIMENSIONAL_MM" in facets,
                        )
                    )

        detail = json.loads(jr[9]) if isinstance(jr[9], str) else dict(jr[9] or {})
        prop_raw = detail.get("triage_proposal")
        prop = SourceTriageProposal.from_dict(prop_raw) if isinstance(prop_raw, Mapping) else None
        if prop is None and detail.get("spilled_to_blob"):
            prop = await hydrate_spilled_triage_proposal_from_blob(
                detail, blob_vault=self._blob_vault, tenant_id=tenant_id
            )
        prov_raw = jr[10]
        if isinstance(prov_raw, str) and prov_raw.strip():
            prov_raw = json.loads(prov_raw)
        prov = (
            TriageExplainabilityProvenance.from_dict(prov_raw)
            if isinstance(prov_raw, Mapping) and prov_raw
            else None
        )
        pages: list[PageTriageDigestSnippet] = []
        for u in range(1, total_u + 1):
            opt_conf, dig = page_meta.get(u, (10_000, {}))
            a_list = tuple(anchors_by_unit.get(u, ()))
            text_parts = [a.markdown_preview for a in a_list if a.markdown_preview]
            pages.append(
                PageTriageDigestSnippet(
                    unit_index=u,
                    optical_conf_bps=opt_conf,
                    ordering_box_count=int(dig.get("ordering_box_count", 0)),
                    spec_table_count=int(dig.get("spec_table_count", 0)),
                    status_watermarks=tuple(str(w) for w in dig.get("status_watermarks", ())),
                    heading_lines=_extract_heading_lines_from_anchors(a_list),
                    full_text_excerpt="\n".join(text_parts)[:2400],
                    anchors=a_list,
                )
            )
        digest_input = ArtifactTriageDigestInput(
            tenant_id=str(tenant_id),
            job_id=str(jr[0]),
            batch_id=str(jr[1]),
            artifact_id=str(art_uuid),
            extraction_gen=gen,
            original_filename=str(jr[4]),
            relative_path=str(jr[5]),
            artifact_class=str(jr[6]),
            file_sha256=str(jr[7]).lower(),
            total_units=total_u,
            pages=tuple(pages),
            existing_active_slices=existing_slices,
            basis_family_epochs=dict(all_epochs),
        )
        raw_fam = (
            prop.proposed_slices[0].target_family_code
            if prop is not None and prop.proposed_slices
            else (
                art_committed[0].target_family_code
                if art_committed
                else str(jr[4]).rsplit(".", 1)[0]
            )
        )
        clean_fam = re.sub(r"[^A-Z0-9_-]+", "_", str(raw_fam).strip().upper()).strip("_-")[:64] or "UNCLASSIFIED"
        if not clean_fam[0].isalnum():
            clean_fam = f"F_{clean_fam}"[:64]
        return StewardTriageAdvisoryContext(
            job_id=UUID(str(jr[0])),
            batch_id=UUID(str(jr[1])),
            artifact_id=UUID(str(art_uuid)),
            extraction_gen=gen,
            original_filename=str(jr[4]),
            total_units=total_u,
            page1_heading=prop.page1_heading if prop is not None else None,
            digest_input=digest_input,
            current_proposal=prop,
            existing_committed_slices=tuple(art_committed),
            family_code=clean_fam,
            expected_family_epoch=int(all_epochs.get(clean_fam, 0)),
            w3c_trace_id=(
                (prov.w3c_trace_id if prov is not None else None)
                or (prop.w3c_trace_id if prop is not None else None)
            ),
        )

    async def record_triage_advisory_audit_async(
        self,
        *,
        audit: CopilotAdvisoryAuditRecord,
    ) -> str:
        """Persists append-only zero-auto-write advisory audit row into `supply_advisory_audit_events`."""
        role_val = audit.actor_role.value if isinstance(audit.actor_role, Enum) else str(audit.actor_role)
        mode_val = audit.advisory_mode.value if isinstance(audit.advisory_mode, Enum) else str(audit.advisory_mode)
        grounding_val = (
            audit.grounding_status.value
            if isinstance(audit.grounding_status, Enum)
            else str(audit.grounding_status)
        )
        pool_val = (
            audit.quota_pool.value
            if isinstance(audit.quota_pool, Enum)
            else str(audit.quota_pool or AdvisoryQuotaPoolCode.INTERACTIVE_LIVE_75_PCT.value)
        )
        fam_clean = re.sub(r"[^A-Z0-9_-]+", "_", str(audit.family_code).strip().upper()).strip("_-")[:64] or "UNCLASSIFIED"
        async with tenant_scoped_tx(self._pool, audit.tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    INSERT INTO public.supply_advisory_audit_events (
                        advisory_event_id, tenant_id, actor_entra_oid, actor_role,
                        advisory_mode, family_code, expected_family_epoch, grounding_status,
                        quota_pool, plane_quota_pool_code, model_slot_used, critic_slot_used,
                        citation_count, normative_citation_count, citations_json,
                        prompt_tokens, completion_tokens, question_sha256, response_jcs_sha256,
                        zero_auto_write_attested, w3c_traceparent, committed_wal_lsn
                    ) VALUES (
                        %s, %s, %s, %s,
                        %s, %s, %s, %s,
                        %s, %s, %s, %s,
                        %s, %s, '[]'::jsonb,
                        %s, %s, %s, %s,
                        %s, %s, pg_current_wal_lsn()
                    )
                    ON CONFLICT (tenant_id, advisory_event_id) DO NOTHING
                    RETURNING committed_wal_lsn::text
                    """,
                    (
                        audit.advisory_event_id,
                        audit.tenant_id,
                        audit.actor_entra_oid,
                        role_val,
                        mode_val,
                        fam_clean,
                        int(audit.expected_family_epoch),
                        grounding_val,
                        pool_val,
                        LIVE_DEMAND_PLANE_QUOTA_POOL_NAME,
                        str(audit.model_slot_used),
                        audit.critic_slot_used,
                        int(audit.citation_count),
                        int(audit.normative_citation_count),
                        int(audit.prompt_tokens),
                        int(audit.completion_tokens),
                        str(audit.question_sha256).lower(),
                        str(audit.response_jcs_sha256).lower(),
                        bool(audit.zero_auto_write_attested),
                        audit.w3c_traceparent,
                    ),
                )
                lsn_row = await cur.fetchone()
                wal_lsn = str(lsn_row[0]) if lsn_row and lsn_row[0] else await self._record_post_dml_wal_lsn(cur)
                return str(wal_lsn or "0/0")

    async def count_outbox_rows_for_tenant(
        self,
        tenant_id: UUID,
        *,
        batch_id: UUID | None = None,
    ) -> int:
        _ = batch_id
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                return await self._count_outbox_with_cur(cur, tenant_id)

PostgresCorpusTriageRepositoryAdapter.commit_green_slices_w6a_cas = PostgresCorpusTriageRepositoryAdapter.commit_green_slices_cas  # type: ignore[attr-defined]
PostgresCorpusTriageRepositoryAdapter.enqueue_stage_w5_triage_keda = PostgresCorpusTriageRepositoryAdapter.enqueue_corpus_triage_job  # type: ignore[attr-defined]
PostgresSupplyTriageRepositoryAdapter = PostgresCorpusTriageRepositoryAdapter

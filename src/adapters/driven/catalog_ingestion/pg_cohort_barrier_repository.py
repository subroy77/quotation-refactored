"""PostgreSQL 16 & In-Memory `CS-1` Cohort Barrier Ratification, Pre-Commit `.manifest.json.zst` & `5`-Species Outbox Adapter (`CA-07`).

Coordinates (`RULE-03`):
- [Row 1: System of Record + Row 3: System of State & Flow + Row 5: System of Compliance x Col 1: Native PG16 (`005`)]
- Is It a Sidecar?: NO (`0` sidecars; pre-uploads `.manifest.json.zst` outside DB transactions per `INV-4.3`,
  then seals `supply_batch_manifest_pins` + `COMMITTED_REGIME_1` + `supply_transactional_outbox` inside `< 25 ms`
  advisory-locked `tenant_scoped_tx` under `NOBYPASSRLS`).
"""

from __future__ import annotations

import asyncio
from dataclasses import replace
from datetime import datetime, timezone
import hashlib
import json
from typing import Any, Mapping, Sequence
from uuid import UUID, uuid4
import zstandard as zstd

from src.adapters.driven.db.pg_pool import require_pg_pool, tenant_scoped_read_tx, tenant_scoped_tx
from src.core.contexts.catalog_stewardship.ingestion.ingestion_outbox_events import (
    MANIFEST_VAULT_CONTAINER,
    BatchManifestPinRecord,
    BlockingCohortJobCard,
    CohortBarrierStatusSnapshot,
    CohortManifestSourceEntry,
    CohortRatificationOutcome,
    ExcludedJobManifestEntry,
    JobExclusionOutcome,
    OutboxRowPreview,
    OutboxSummarySnapshot,
    SliceContextManifestUnitEntry,
    SliceUnitDeltaRef,
    SubstrateDeltaEventKind,
    SupplySubstrateDeltaEventV1,
    build_cohort_manifest_jcs_payload,
    build_content_addressed_manifest_blob_name,
    build_slice_context_manifest_jcs,
    compute_cohort_state_etag,
    compute_outbox_event_idempotency_key,
    compute_slice_three_way_delta,
    extract_active_authority_domains_mask,
    infer_c_tier_from_slice_role,
)
from src.core.contexts.catalog_stewardship.ingestion.corpus_triage_policy import SliceLifecycleStatus
from src.core.contexts.catalog_stewardship.ingestion.upload_contracts import (
    BatchReleasePolicy,
    SupplyIngestionJobStatus,
)
from src.core.shared_kernel.worm_ledger import (
    WormGovernanceEventType,
    WormGovernancePinInput,
)
from src.core.ports.driven.platform_vault_finops_worm_ports import (
    GovernanceWormNotaryPort,
    CatalogBlobVaultPort,
)
from src.core.ports.driven.cohort_discovery_ports import (
    BarrierNotReadyError,
    StaleCohortManifestEtagError,
    CohortBarrierRepositoryPort,
)

_MANIFEST_ZSTD_COMPRESSOR = zstd.ZstdCompressor(level=3)

_ERROR_BLOCKING_STATUSES: tuple[str, ...] = (
    SupplyIngestionJobStatus.QUARANTINED_HASH_MISMATCH.value,
    SupplyIngestionJobStatus.REJECTED_CORRUPT_OR_SECURITY.value,
    SupplyIngestionJobStatus.DEAD_LETTER_STEWARD_ALERT.value,
)

_IN_FLIGHT_BARRIER_STATUSES: tuple[str, ...] = (
    SupplyIngestionJobStatus.AWAITING_CLIENT_UPLOAD.value,
    SupplyIngestionJobStatus.RECEIVED_CLAIM_CHECK.value,
    SupplyIngestionJobStatus.AIRLOCK_SANITIZING.value,
    SupplyIngestionJobStatus.EXTRACTING_COORDINATES.value,
    SupplyIngestionJobStatus.TRIAGING_AUTHORITY.value,
)

_PDF_TRIAGE_CLASSES: frozenset[str] = frozenset(
    {"CATALOG_OR_IOM_PDF", "QA_STATUTORY_CERT_PDF"}
)

SQL_ACQUIRE_COHORT_SEAL_LOCK = """
SELECT pg_advisory_xact_lock(hashtextextended(%s || ':COHORT_SEAL', 0))
"""


def _iso_utc(dt: Any) -> str:
    if dt is None:
        return ""
    if hasattr(dt, "isoformat"):
        return str(dt.isoformat())
    return str(dt)


def _synthetic_unit_sha256(artifact_id: str, extraction_gen: int, unit_index: int) -> str:
    """Deterministic `CHAR(64)` fallback hash only when unit cache rows are absent in minimal synthetic tests."""
    return hashlib.sha256(f"unit:{artifact_id}:g{extraction_gen}:u{unit_index}".encode("utf-8")).hexdigest()


def _parse_engine_norm_sig(extractor_version: str | None) -> tuple[str, int]:
    raw = (extractor_version or "default-engine|norm-v1").strip()
    if "|norm-v" in raw:
        eng, _, ver_s = raw.partition("|norm-v")
        try:
            return (eng.strip() or "default-engine", max(1, int(ver_s.strip())))
        except ValueError:
            return (eng.strip() or "default-engine", 1)
    return (raw or "default-engine", 1)


def _build_blocker_summary(
    *,
    in_flight_count: int,
    awaiting_triage_count: int,
    unexcluded_error_count: int,
    staged_ready_count: int,
    committed_regime_1_count: int,
) -> str | None:
    reasons: list[str] = []
    if in_flight_count > 0:
        reasons.append(f"{in_flight_count} source(s) still uploading, extracting, or awaiting Stage W5 triage")
    if awaiting_triage_count > 0:
        reasons.append(f"{awaiting_triage_count} amber triage card(s) awaiting Steward resolution")
    if unexcluded_error_count > 0:
        reasons.append(
            f"{unexcluded_error_count} corrupt/rejected source(s) must be explicitly excluded by a Steward"
        )
    if reasons:
        return " · ".join(reasons) + "."
    if staged_ready_count <= 0:
        if committed_regime_1_count > 0:
            return "Cohort already sealed (0 pending staged sources awaiting barrier release)."
        return "No staged sources ready to commit."
    return None


def _row_to_manifest_pin(row: tuple[Any, ...]) -> BatchManifestPinRecord:
    raw_json = row[7]
    j_dict = json.loads(raw_json) if isinstance(raw_json, str) else dict(raw_json or {})
    seal_id = str(j_dict.get("cohort_seal_id")) if j_dict.get("cohort_seal_id") else None
    return BatchManifestPinRecord(
        manifest_pin_id=str(row[0]),
        tenant_id=str(row[1]),
        batch_id=str(row[2]),
        cohort_seal_id=seal_id,
        steward_oid=str(row[3]),
        steward_display=str(row[4]),
        committed_job_count=int(row[5]),
        excluded_job_count=int(row[6]),
        manifest_jcs_sha256=str(row[8]).strip().lower(),
        notary_key_id=str(row[9]),
        ed25519_sig_hex=str(row[10]).strip().lower(),
        ratified_at_utc=_iso_utc(row[11]),
    )


class _PreUploadedSliceArtifact:
    """Intermediate pre-commit manifest upload + `3`-way delta calculation (`INV-4.3`)."""

    __slots__ = (
        "slice_id",
        "artifact_id",
        "batch_id",
        "extraction_gen",
        "target_family_code",
        "variant_partition_key",
        "slice_role",
        "slice_topology",
        "unit_indices",
        "family_selector_hint",
        "authority_matrix_json",
        "previous_slice_id",
        "delta",
        "slice_manifest_blob_uri",
        "manifest_jcs_sha256",
    )

    def __init__(
        self,
        *,
        slice_id: str,
        artifact_id: str,
        batch_id: str,
        extraction_gen: int,
        target_family_code: str,
        variant_partition_key: str,
        slice_role: str,
        slice_topology: str,
        unit_indices: tuple[int, ...],
        family_selector_hint: str | None,
        authority_matrix_json: dict[str, Any],
        previous_slice_id: str | None,
        delta: Any,
        slice_manifest_blob_uri: str,
        manifest_jcs_sha256: str,
    ) -> None:
        self.slice_id = slice_id
        self.artifact_id = artifact_id
        self.batch_id = batch_id
        self.extraction_gen = extraction_gen
        self.target_family_code = target_family_code
        self.variant_partition_key = variant_partition_key
        self.slice_role = slice_role
        self.slice_topology = slice_topology
        self.unit_indices = unit_indices
        self.family_selector_hint = family_selector_hint
        self.authority_matrix_json = authority_matrix_json
        self.previous_slice_id = previous_slice_id
        self.delta = delta
        self.slice_manifest_blob_uri = slice_manifest_blob_uri
        self.manifest_jcs_sha256 = manifest_jcs_sha256


class PostgresCohortBarrierRepositoryAdapter(CohortBarrierRepositoryPort):
    """Production PostgreSQL 16 `CS-1` Cohort Seal, `5`-Species Outbox & `SINGLE_ITEM_STP` Adapter."""

    def __init__(
        self,
        pool: Any,
        blob_vault: CatalogBlobVaultPort,
        notary_port: GovernanceWormNotaryPort,
    ) -> None:
        self._pool = require_pg_pool(pool, owner="PostgresCohortBarrierRepositoryAdapter")
        self._blob_vault = blob_vault
        self._notary = notary_port
        self._last_wal_lsn: str | None = None

    async def _record_post_dml_wal_lsn(self, cur: Any) -> str | None:
        await cur.execute("SELECT public.supply_post_dml_wal_lsn()")
        row = await cur.fetchone()
        lsn = str(row[0]).strip().upper() if row and row[0] is not None and str(row[0]).strip() else None
        self._last_wal_lsn = lsn
        return lsn

    async def _has_active_sealed_epoch_cur(self, cur: Any, tenant_id: UUID) -> bool:
        await cur.execute("SELECT to_regclass('public.supply_cartridge_epochs')")
        reg = await cur.fetchone()
        if not reg or reg[0] is None:
            return False
        await cur.execute(
            "SELECT EXISTS (SELECT 1 FROM supply_cartridge_epochs WHERE tenant_id = %s AND active_flag = TRUE)",
            (tenant_id,),
        )
        row = await cur.fetchone()
        return bool(row and row[0])

    async def _compute_barrier_status_in_cur(
        self,
        cur: Any,
        *,
        tenant_id: UUID,
        batch_id: UUID | None,
    ) -> tuple[
        CohortBarrierStatusSnapshot,
        list[CohortManifestSourceEntry],
        list[ExcludedJobManifestEntry],
        dict[str, str],
    ]:
        has_epoch = await self._has_active_sealed_epoch_cur(cur, tenant_id)

        if batch_id is not None:
            await cur.execute(
                """
                SELECT batch_id, batch_release_policy, ratified_manifest_pin_id
                  FROM supply_upload_batches
                 WHERE tenant_id = %s AND batch_id = %s
                """,
                (tenant_id, batch_id),
            )
            b_rows = await cur.fetchall()
            if not b_rows:
                raise KeyError(f"Supply upload batch '{batch_id}' not found for tenant '{tenant_id}'.")
            policy_by_batch = {str(r[0]): str(r[1]) for r in b_rows}
            scope_policy = str(b_rows[0][1])
            unratified_batch_ids = [str(r[0]) for r in b_rows if r[2] is None]
        else:
            await cur.execute(
                """
                SELECT batch_id, batch_release_policy, ratified_manifest_pin_id
                  FROM supply_upload_batches
                 WHERE tenant_id = %s
                 ORDER BY created_at_utc ASC
                """,
                (tenant_id,),
            )
            b_rows = await cur.fetchall()
            policy_by_batch = {str(r[0]): str(r[1]) for r in b_rows}
            scope_policy = BatchReleasePolicy.COHORT_BARRIER.value
            unratified_batch_ids = [str(r[0]) for r in b_rows if r[2] is None]

        if batch_id is not None:
            await cur.execute(
                """
                SELECT j.job_id, j.batch_id, j.artifact_id, j.original_filename,
                       j.artifact_class, j.status, j.explicitly_excluded_by_steward,
                       j.resolved_triage_pin_id, j.error_detail_json, j.updated_at_utc,
                       trim(COALESCE(a.file_sha256, j.verified_file_sha256, j.client_claimed_sha256)),
                       b.ratified_manifest_pin_id
                  FROM supply_ingestion_jobs j
                  JOIN supply_upload_batches b
                    ON b.tenant_id = j.tenant_id AND b.batch_id = j.batch_id
                  LEFT JOIN supply_source_artifacts a
                    ON a.tenant_id = j.tenant_id AND a.artifact_id = j.artifact_id
                 WHERE j.tenant_id = %s
                   AND j.batch_id = %s::uuid
                   AND j.status <> 'DEDUP_SKIPPED'
                   AND (a.artifact_id IS NULL OR a.artifact_status <> 'PURGED_PRE_EPOCH')
                 ORDER BY j.created_at_utc ASC, j.item_index ASC
                """,
                (tenant_id, batch_id),
            )
        else:
            # Tenant-wide CS-1 cohort view (`F1=A`): mirror `Screen 5A Triage Studio`
            # (`pg_supply_triage_repository.py` `DISTINCT ON (artifact_id) ORDER BY progress_seq DESC`)
            # so superseded historical re-upload / `RENORMALIZE_FROM_RAW_CACHE` jobs pointing to an
            # already-newer `artifact_id` never permanently deadlock the Cohort Barrier or emit
            # duplicate seal pins, while preserving 100% of `artifact_id IS NULL` (in-flight/corrupt) jobs!
            await cur.execute(
                """
                SELECT j.job_id, j.batch_id, j.artifact_id, j.original_filename,
                       j.artifact_class, j.status, j.explicitly_excluded_by_steward,
                       j.resolved_triage_pin_id, j.error_detail_json, j.updated_at_utc,
                       trim(COALESCE(a.file_sha256, j.verified_file_sha256, j.client_claimed_sha256)),
                       b.ratified_manifest_pin_id
                  FROM (
                      (
                          SELECT DISTINCT ON (j1.artifact_id) j1.*
                            FROM supply_ingestion_jobs j1
                           WHERE j1.tenant_id = %s
                             AND j1.status <> 'DEDUP_SKIPPED'
                             AND j1.artifact_id IS NOT NULL
                           ORDER BY j1.artifact_id, j1.progress_seq DESC, j1.updated_at_utc DESC, j1.job_id DESC
                      )
                      UNION ALL
                      (
                          SELECT j2.*
                            FROM supply_ingestion_jobs j2
                           WHERE j2.tenant_id = %s
                             AND j2.status <> 'DEDUP_SKIPPED'
                             AND j2.artifact_id IS NULL
                      )
                  ) j
                  JOIN supply_upload_batches b
                    ON b.tenant_id = j.tenant_id AND b.batch_id = j.batch_id
                  LEFT JOIN supply_source_artifacts a
                    ON a.tenant_id = j.tenant_id AND a.artifact_id = j.artifact_id
                 WHERE a.artifact_id IS NULL OR a.artifact_status <> 'PURGED_PRE_EPOCH'
                 ORDER BY j.created_at_utc ASC, j.item_index ASC
                """,
                (tenant_id, tenant_id),
            )
        job_rows = await cur.fetchall()

        await cur.execute(
            """
            SELECT artifact_id, slice_id, target_family_code
              FROM supply_source_slices
             WHERE tenant_id = %s
               AND slice_status = 'ACTIVE'
            """,
            (tenant_id,),
        )
        slices_by_art: dict[str, list[tuple[str, str]]] = {}
        for sr in await cur.fetchall():
            slices_by_art.setdefault(str(sr[0]), []).append((str(sr[1]), str(sr[2]).upper()))

        in_flight = 0
        awaiting_triage = 0
        unexcluded_err = 0
        excluded_err = 0
        staged_ready = 0
        committed_r1 = 0
        blocking_cards: list[BlockingCohortJobCard] = []
        staged_entries: list[CohortManifestSourceEntry] = []
        excluded_entries: list[ExcludedJobManifestEntry] = []
        active_unratified_batches: set[str] = set()

        for jr in job_rows:
            jid_s = str(jr[0])
            bid_s = str(jr[1])
            aid_s = str(jr[2]) if jr[2] is not None else None
            fname = str(jr[3])
            art_cls = str(jr[4])
            st = str(jr[5])
            excl = bool(jr[6])
            tpin_s = str(jr[7]) if jr[7] is not None else None
            err_dict = json.loads(jr[8]) if isinstance(jr[8], str) else dict(jr[8] or {})
            err_code = str(err_dict.get("code") or err_dict.get("error_code") or "") or None
            upd_iso = _iso_utc(jr[9])
            sha_hex = str(jr[10] or ("0" * 64)).strip().lower()
            batch_already_pinned = jr[11] is not None

            if st == SupplyIngestionJobStatus.COMMITTED_REGIME_1.value:
                committed_r1 += 1
                continue

            if st in _IN_FLIGHT_BARRIER_STATUSES or (
                st == SupplyIngestionJobStatus.ARRIVED_VERIFIED_W2.value
                and art_cls in _PDF_TRIAGE_CLASSES
            ):
                if not batch_already_pinned:
                    active_unratified_batches.add(bid_s)
                in_flight += 1
            elif st == SupplyIngestionJobStatus.AWAITING_STEWARD_TRIAGE.value:
                if not batch_already_pinned:
                    active_unratified_batches.add(bid_s)
                awaiting_triage += 1
            elif st in _ERROR_BLOCKING_STATUSES:
                if excl:
                    excluded_err += 1
                    excluded_entries.append(
                        ExcludedJobManifestEntry(
                            batch_id=bid_s,
                            job_id=jid_s,
                            original_filename=fname,
                            status=st,
                            error_code=err_code,
                        )
                    )
                else:
                    if not batch_already_pinned:
                        active_unratified_batches.add(bid_s)
                    unexcluded_err += 1
                    blocking_cards.append(
                        BlockingCohortJobCard(
                            job_id=jid_s,
                            batch_id=bid_s,
                            original_filename=fname,
                            status=st,
                            error_code=err_code,
                            explicitly_excluded_by_steward=False,
                            updated_at_utc=upd_iso,
                        )
                    )
            elif st == SupplyIngestionJobStatus.TRIAGE_VERIFIED_AWAITING_BATCH_BARRIER.value:
                if not batch_already_pinned:
                    active_unratified_batches.add(bid_s)
                staged_ready += 1
                sl_pairs = slices_by_art.get(aid_s or "", [])
                staged_entries.append(
                    CohortManifestSourceEntry(
                        batch_id=bid_s,
                        job_id=jid_s,
                        artifact_id=aid_s or "",
                        file_sha256=sha_hex,
                        original_filename=fname,
                        triage_pin_id=tpin_s,
                        slice_ids=tuple(sorted(p[0] for p in sl_pairs)),
                        family_codes=tuple(sorted({p[1] for p in sl_pairs})),
                    )
                )

        await cur.execute(
            """
            SELECT COUNT(*), COUNT(*) FILTER (WHERE status = 'PENDING')
              FROM supply_transactional_outbox
             WHERE tenant_id = %s
            """,
            (tenant_id,),
        )
        ob_row = await cur.fetchone()
        total_ob = int(ob_row[0]) if ob_row else 0
        pending_ob = int(ob_row[1]) if ob_row else 0

        await cur.execute(
            """
            SELECT manifest_pin_id, tenant_id, batch_id, steward_oid, steward_display,
                   committed_job_count, excluded_job_count, manifest_jcs_json,
                   trim(manifest_jcs_sha256), notary_key_id, trim(ed25519_sig_hex),
                   ratified_at_utc
              FROM supply_batch_manifest_pins
             WHERE tenant_id = %s
               AND (%s::uuid IS NULL OR batch_id = %s::uuid)
             ORDER BY ratified_at_utc DESC
             LIMIT 12
            """,
            (tenant_id, batch_id, batch_id),
        )
        pin_rows = await cur.fetchall()
        recent_pins = tuple(_row_to_manifest_pin(r) for r in pin_rows)

        scope_key = str(batch_id) if batch_id is not None else f"tenant:{tenant_id}"
        cohort_etag = compute_cohort_state_etag(
            scope_key=scope_key,
            staged_entries=staged_entries,
            excluded_entries=excluded_entries,
            in_flight_count=in_flight,
            awaiting_triage_count=awaiting_triage,
            unexcluded_error_count=unexcluded_err,
        )
        ready = (
            in_flight == 0
            and awaiting_triage == 0
            and unexcluded_err == 0
            and staged_ready >= 1
        )
        blocker_summary = _build_blocker_summary(
            in_flight_count=in_flight,
            awaiting_triage_count=awaiting_triage,
            unexcluded_error_count=unexcluded_err,
            staged_ready_count=staged_ready,
            committed_regime_1_count=committed_r1,
        )
        ordered_unratified = tuple(
            bid for bid in unratified_batch_ids if bid in active_unratified_batches
        )
        snap = CohortBarrierStatusSnapshot(
            tenant_id=str(tenant_id),
            batch_id=str(batch_id) if batch_id is not None else None,
            cohort_etag=cohort_etag,
            has_active_sealed_epoch=has_epoch,
            batch_release_policy=scope_policy,
            unratified_batch_ids=ordered_unratified,
            in_flight_count=in_flight,
            awaiting_triage_count=awaiting_triage,
            unexcluded_error_count=unexcluded_err,
            excluded_error_count=excluded_err,
            staged_ready_count=staged_ready,
            committed_regime_1_count=committed_r1,
            pending_outbox_count=pending_ob,
            total_outbox_count=total_ob,
            ready_to_ratify=ready,
            blocker_summary=blocker_summary,
            blocking_error_jobs=tuple(blocking_cards),
            recent_manifest_pins=recent_pins,
        )
        return snap, staged_entries, excluded_entries, policy_by_batch

    async def get_cohort_barrier_status(
        self,
        tenant_id: UUID,
        *,
        batch_id: UUID | None = None,
    ) -> CohortBarrierStatusSnapshot:
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                snap, _, _, _ = await self._compute_barrier_status_in_cur(
                    cur,
                    tenant_id=tenant_id,
                    batch_id=batch_id,
                )
                return snap

    async def _preupload_slice_manifests_pg(
        self,
        *,
        tenant_id: UUID,
        staged_entries: Sequence[CohortManifestSourceEntry],
    ) -> list[_PreUploadedSliceArtifact]:
        """Reads slice units in a short read tx, then uploads `.manifest.json.zst` outside any DB tx (`INV-4.3`)."""
        art_to_batch: dict[str, str] = {
            e.artifact_id: e.batch_id for e in staged_entries if e.artifact_id
        }
        art_uuids = [UUID(aid) for aid in sorted(art_to_batch.keys())]
        if not art_uuids:
            return []

        slice_specs: list[dict[str, Any]] = []
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT s.slice_id, s.artifact_id, s.extraction_gen, s.target_family_code,
                           s.variant_partition_key, s.slice_role, s.slice_topology,
                           s.unit_indices, s.family_selector_hint, s.authority_matrix_json,
                           a.active_extractor_version
                      FROM supply_source_slices s
                      JOIN supply_source_artifacts a
                        ON a.tenant_id = s.tenant_id AND a.artifact_id = s.artifact_id
                     WHERE s.tenant_id = %s
                       AND s.artifact_id = ANY(%s)
                       AND s.slice_status = 'ACTIVE'
                     ORDER BY s.target_family_code ASC, s.slice_role ASC, s.slice_id ASC
                    """,
                    (tenant_id, art_uuids),
                )
                active_rows = await cur.fetchall()
                if not active_rows:
                    return []

                # Load previous superseded slice per (family, partition, role) in 1 batched DISTINCT ON query (`0` N+1 loop)
                active_slice_uuids = [ar[0] for ar in active_rows]
                target_families = sorted({str(ar[3]).upper() for ar in active_rows})
                wanted_keys3 = {(str(ar[3]).upper(), str(ar[4]), str(ar[5])) for ar in active_rows}
                prev_map: dict[tuple[str, str, str], tuple[str, str, int, tuple[int, ...], str]] = {}
                if target_families:
                    await cur.execute(
                        """
                        SELECT DISTINCT ON (UPPER(s.target_family_code), s.variant_partition_key, s.slice_role)
                               UPPER(s.target_family_code), s.variant_partition_key, s.slice_role,
                               s.slice_id, s.artifact_id, s.extraction_gen, s.unit_indices,
                               a.active_extractor_version
                          FROM supply_source_slices s
                          JOIN supply_source_artifacts a
                            ON a.tenant_id = s.tenant_id AND a.artifact_id = s.artifact_id
                         WHERE s.tenant_id = %s
                           AND UPPER(s.target_family_code) = ANY(%s)
                           AND s.slice_status = 'SUPERSEDED_BY_REVISION'
                           AND NOT (s.slice_id = ANY(%s))
                         ORDER BY UPPER(s.target_family_code), s.variant_partition_key, s.slice_role,
                                  s.created_at_utc DESC
                        """,
                        (tenant_id, target_families, active_slice_uuids),
                    )
                    for pr in await cur.fetchall():
                        key3 = (str(pr[0]).upper(), str(pr[1]), str(pr[2]))
                        if key3 in wanted_keys3:
                            prev_map[key3] = (
                                str(pr[3]),
                                str(pr[4]),
                                int(pr[5]),
                                tuple(int(u) for u in (pr[6] or ())),
                                str(pr[7] or ""),
                            )

                all_ref_art_uuids = list(
                    {UUID(str(ar[1])) for ar in active_rows}
                    | {UUID(v[1]) for v in prev_map.values()}
                )
                await cur.execute(
                    """
                    SELECT DISTINCT ON (r.artifact_id, r.extraction_gen, r.unit_index)
                           r.artifact_id, r.extraction_gen, r.unit_index, trim(r.unit_sha256),
                           c.png_blob_uri, c.anchors_blob_uri,
                           COALESCE(c.anchor_count, 0), COALESCE(c.optical_conf_bps, 10000),
                           c.engine_fingerprint, COALESCE(c.normalizer_version, 1)
                      FROM supply_artifact_unit_refs r
                      LEFT JOIN supply_page_extraction_cache c
                        ON c.tenant_id = r.tenant_id AND c.unit_sha256 = r.unit_sha256
                      WHERE r.tenant_id = %s
                        AND r.artifact_id = ANY(%s)
                        AND r.is_active_ref = TRUE
                      ORDER BY r.artifact_id, r.extraction_gen, r.unit_index ASC,
                               c.normalizer_version DESC NULLS LAST, c.created_at_utc DESC NULLS LAST
                    """,
                    (tenant_id, all_ref_art_uuids),
                )
                unit_lookup: dict[tuple[str, int, int], tuple[str, str | None, str | None, int, int, str | None, int]] = {}
                for ur in await cur.fetchall():
                    unit_lookup[(str(ur[0]), int(ur[1]), int(ur[2]))] = (
                        str(ur[3]).lower(),
                        str(ur[4]) if ur[4] else None,
                        str(ur[5]) if ur[5] else None,
                        int(ur[6]),
                        int(ur[7]),
                        str(ur[8]) if ur[8] else None,
                        int(ur[9]),
                    )

                for ar in active_rows:
                    sid_s = str(ar[0])
                    aid_s = str(ar[1])
                    gen = int(ar[2])
                    fam = str(ar[3]).upper()
                    part = str(ar[4])
                    role = str(ar[5])
                    topo = str(ar[6])
                    u_indices = tuple(int(u) for u in (ar[7] or ()))
                    hint = str(ar[8]) if ar[8] is not None else None
                    mat = json.loads(ar[9]) if isinstance(ar[9], str) else dict(ar[9] or {})
                    ext_ver = str(ar[10] or "")

                    curr_refs: list[SliceUnitDeltaRef] = []
                    manifest_entries: list[SliceContextManifestUnitEntry] = []
                    curr_sig = _parse_engine_norm_sig(ext_ver)
                    for u_idx in u_indices:
                        u_hit = unit_lookup.get((aid_s, gen, u_idx))
                        if u_hit is not None:
                            u_sha, png_u, anc_u, b_cnt, conf_bps, eng_fp, norm_v = u_hit
                            if eng_fp:
                                curr_sig = (eng_fp, norm_v)
                        else:
                            u_sha = _synthetic_unit_sha256(aid_s, gen, u_idx)
                            png_u, anc_u, b_cnt, conf_bps = None, None, 0, 10_000
                        curr_refs.append(SliceUnitDeltaRef(unit_index=u_idx, unit_sha256=u_sha))
                        manifest_entries.append(
                            SliceContextManifestUnitEntry(
                                unit_index=u_idx,
                                unit_sha256=u_sha,
                                png_blob_uri=png_u,
                                anchors_blob_uri=anc_u,
                                block_count=b_cnt,
                                min_optical_conf_bps=conf_bps,
                            )
                        )

                    prev_entry = prev_map.get((fam, part, role))
                    prev_slice_id: str | None = None
                    prev_refs: list[SliceUnitDeltaRef] | None = None
                    prev_sig: tuple[str, int] | None = None
                    if prev_entry is not None:
                        prev_slice_id, p_aid, p_gen, p_indices, p_ext_ver = prev_entry
                        prev_sig = _parse_engine_norm_sig(p_ext_ver)
                        prev_refs = []
                        for pu in p_indices:
                            p_hit = unit_lookup.get((p_aid, p_gen, pu))
                            if p_hit is not None:
                                p_sha = p_hit[0]
                                if p_hit[5]:
                                    prev_sig = (p_hit[5], p_hit[6])
                            else:
                                p_sha = _synthetic_unit_sha256(p_aid, p_gen, pu)
                            prev_refs.append(SliceUnitDeltaRef(unit_index=pu, unit_sha256=p_sha))

                    slice_specs.append(
                        {
                            "slice_id": sid_s,
                            "artifact_id": aid_s,
                            "batch_id": art_to_batch[aid_s],
                            "extraction_gen": gen,
                            "target_family_code": fam,
                            "variant_partition_key": part,
                            "slice_role": role,
                            "slice_topology": topo,
                            "unit_indices": u_indices,
                            "family_selector_hint": hint,
                            "authority_matrix_json": mat,
                            "previous_slice_id": prev_slice_id,
                            "curr_refs": curr_refs,
                            "prev_refs": prev_refs,
                            "curr_sig": curr_sig,
                            "prev_sig": prev_sig,
                            "manifest_entries": manifest_entries,
                        }
                    )

        # Outside DB transaction (`INV-4.3`): compress & upload `.manifest.json.zst` to WORM-capable Blob Vault!
        # Bounded concurrency (`k=16`) seals `1,000+` slice manifests rapidly without saturating sockets.
        sem = asyncio.Semaphore(16)

        async def _upload_one_manifest(sp: dict[str, Any]) -> _PreUploadedSliceArtifact:
            delta = compute_slice_three_way_delta(
                curr_units=sp["curr_refs"],
                prev_units=sp["prev_refs"],
                curr_engine_norm_sig=sp["curr_sig"],
                prev_engine_norm_sig=sp["prev_sig"],
            )
            prev_hash_set = {u.unit_sha256.lower() for u in (sp["prev_refs"] or ())}
            curr_hash_set = {u.unit_sha256.lower() for u in sp["curr_refs"]}
            full_dirty = (
                sp["curr_refs"]
                if sp["prev_refs"] is None or sp["prev_sig"] != sp["curr_sig"]
                else [u for u in sp["curr_refs"] if u.unit_sha256.lower() not in prev_hash_set]
            )
            full_removed = sorted(prev_hash_set - curr_hash_set) if sp["prev_refs"] is not None else []
            _, jcs_bytes, manifest_jcs_sha, _ = build_slice_context_manifest_jcs(
                tenant_id=tenant_id,
                artifact_id=sp["artifact_id"],
                slice_id=sp["slice_id"],
                extraction_gen=sp["extraction_gen"],
                target_family_code=sp["target_family_code"],
                variant_partition_key=sp["variant_partition_key"],
                slice_role=sp["slice_role"],
                slice_topology=sp["slice_topology"],
                unit_indices=sp["unit_indices"],
                family_selector_hint=sp["family_selector_hint"],
                unit_entries=sp["manifest_entries"],
                full_dirty_units=full_dirty,
                full_removed_unit_hashes=full_removed,
                delta_kind=delta.delta_kind,
                reordered_only=delta.reordered_only,
            )
            zst_bytes = _MANIFEST_ZSTD_COMPRESSOR.compress(jcs_bytes)
            zst_sha = hashlib.sha256(zst_bytes).hexdigest()
            blob_name = build_content_addressed_manifest_blob_name(
                tenant_id=tenant_id,
                slice_id=sp["slice_id"],
                extraction_gen=sp["extraction_gen"],
                compressed_zst_sha256=zst_sha,
            )
            async with sem:
                receipt = await self._blob_vault.put_claim_check_blob(
                    container_name=MANIFEST_VAULT_CONTAINER,
                    content_bytes=zst_bytes,
                    content_type="application/zstd",
                    blob_name_override=blob_name,
                )
            return _PreUploadedSliceArtifact(
                slice_id=sp["slice_id"],
                artifact_id=sp["artifact_id"],
                batch_id=sp["batch_id"],
                extraction_gen=sp["extraction_gen"],
                target_family_code=sp["target_family_code"],
                variant_partition_key=sp["variant_partition_key"],
                slice_role=sp["slice_role"],
                slice_topology=sp["slice_topology"],
                unit_indices=sp["unit_indices"],
                family_selector_hint=sp["family_selector_hint"],
                authority_matrix_json=sp["authority_matrix_json"],
                previous_slice_id=sp["previous_slice_id"],
                delta=delta,
                slice_manifest_blob_uri=receipt.claim_check_uri,
                manifest_jcs_sha256=manifest_jcs_sha,
            )

        uploaded = list(await asyncio.gather(*(_upload_one_manifest(sp) for sp in slice_specs)))
        return uploaded

    async def ratify_cohort_barrier(
        self,
        *,
        tenant_id: UUID,
        steward_oid: UUID,
        steward_display: str,
        roles_exercised: Sequence[str],
        batch_id: UUID | None = None,
        expected_cohort_etag: str | None = None,
        steward_note: str = "",
    ) -> CohortRatificationOutcome:
        # 1. Lock-free pre-check & idempotent replay fast path
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                if batch_id is not None:
                    await cur.execute(
                        """
                        SELECT p.manifest_pin_id, p.tenant_id, p.batch_id, p.steward_oid, p.steward_display,
                               p.committed_job_count, p.excluded_job_count, p.manifest_jcs_json,
                               trim(p.manifest_jcs_sha256), p.notary_key_id, trim(p.ed25519_sig_hex),
                               p.ratified_at_utc
                          FROM supply_batch_manifest_pins p
                         WHERE p.tenant_id = %s AND p.batch_id = %s
                        """,
                        (tenant_id, batch_id),
                    )
                    existing_pin = await cur.fetchone()
                    if existing_pin is not None:
                        rec = _row_to_manifest_pin(existing_pin)
                        return CohortRatificationOutcome(
                            cohort_seal_id=rec.cohort_seal_id or rec.manifest_pin_id,
                            tenant_id=str(tenant_id),
                            ratified_batch_ids=(rec.batch_id,),
                            manifest_pins=(rec,),
                            committed_jobs_count=rec.committed_job_count,
                            excluded_jobs_count=rec.excluded_job_count,
                            emitted_outbox_rows_count=0,
                            uploaded_manifests_count=0,
                            idempotent_replay=True,
                        )

                pre_snap, pre_staged, _, _ = await self._compute_barrier_status_in_cur(
                    cur,
                    tenant_id=tenant_id,
                    batch_id=batch_id,
                )

        if (
            batch_id is None
            and pre_snap.staged_ready_count == 0
            and pre_snap.in_flight_count == 0
            and pre_snap.awaiting_triage_count == 0
            and pre_snap.unexcluded_error_count == 0
            and pre_snap.recent_manifest_pins
        ):
            latest_seal = pre_snap.recent_manifest_pins[0].cohort_seal_id or pre_snap.recent_manifest_pins[0].manifest_pin_id
            grouped = tuple(
                p for p in pre_snap.recent_manifest_pins
                if (p.cohort_seal_id or p.manifest_pin_id) == latest_seal
            )
            return CohortRatificationOutcome(
                cohort_seal_id=latest_seal,
                tenant_id=str(tenant_id),
                ratified_batch_ids=tuple(p.batch_id for p in grouped),
                manifest_pins=grouped,
                committed_jobs_count=sum(p.committed_job_count for p in grouped),
                excluded_jobs_count=sum(p.excluded_job_count for p in grouped),
                emitted_outbox_rows_count=0,
                uploaded_manifests_count=0,
                idempotent_replay=True,
            )

        if not pre_snap.ready_to_ratify:
            raise BarrierNotReadyError(
                pre_snap.blocker_summary or "BARRIER_NOT_READY: cohort has open blockers.",
                in_flight_count=pre_snap.in_flight_count,
                awaiting_triage_count=pre_snap.awaiting_triage_count,
                unexcluded_error_count=pre_snap.unexcluded_error_count,
                staged_ready_count=pre_snap.staged_ready_count,
            )

        if expected_cohort_etag and expected_cohort_etag.strip() != pre_snap.cohort_etag:
            raise StaleCohortManifestEtagError(
                "STALE_COHORT_MANIFEST_ETAG: Cohort state changed since Screen 5A loaded; refresh before sealing.",
                expected_etag=expected_cohort_etag.strip(),
                current_etag=pre_snap.cohort_etag,
            )

        # 2. Pre-commit `.manifest.json.zst` uploads BEFORE DB lock/tx (`INV-4.3` Zero-RPC-in-Tx!)
        pre_uploaded = await self._preupload_slice_manifests_pg(
            tenant_id=tenant_id,
            staged_entries=pre_staged,
        )

        # 3. `< 25 ms` advisory-locked ACID seal + outbox emission
        cohort_seal_uuid = uuid4()
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute("SET LOCAL lock_timeout = '2000ms'")
                await cur.execute(SQL_ACQUIRE_COHORT_SEAL_LOCK, (str(tenant_id),))

                if batch_id is not None:
                    await cur.execute(
                        """
                        SELECT p.manifest_pin_id, p.tenant_id, p.batch_id, p.steward_oid, p.steward_display,
                               p.committed_job_count, p.excluded_job_count, p.manifest_jcs_json,
                               trim(p.manifest_jcs_sha256), p.notary_key_id, trim(p.ed25519_sig_hex),
                               p.ratified_at_utc
                          FROM supply_batch_manifest_pins p
                         WHERE p.tenant_id = %s AND p.batch_id = %s
                        """,
                        (tenant_id, batch_id),
                    )
                    existing_pin = await cur.fetchone()
                    if existing_pin is not None:
                        rec = _row_to_manifest_pin(existing_pin)
                        return CohortRatificationOutcome(
                            cohort_seal_id=rec.cohort_seal_id or rec.manifest_pin_id,
                            tenant_id=str(tenant_id),
                            ratified_batch_ids=(rec.batch_id,),
                            manifest_pins=(rec,),
                            committed_jobs_count=rec.committed_job_count,
                            excluded_jobs_count=rec.excluded_job_count,
                            emitted_outbox_rows_count=0,
                            uploaded_manifests_count=len(pre_uploaded),
                            idempotent_replay=True,
                        )

                snap, staged_entries, excluded_entries, policy_by_batch = (
                    await self._compute_barrier_status_in_cur(
                        cur,
                        tenant_id=tenant_id,
                        batch_id=batch_id,
                    )
                )
                if (
                    batch_id is None
                    and snap.staged_ready_count == 0
                    and snap.in_flight_count == 0
                    and snap.awaiting_triage_count == 0
                    and snap.unexcluded_error_count == 0
                    and snap.recent_manifest_pins
                ):
                    latest_seal = (
                        snap.recent_manifest_pins[0].cohort_seal_id
                        or snap.recent_manifest_pins[0].manifest_pin_id
                    )
                    grouped = tuple(
                        p for p in snap.recent_manifest_pins
                        if (p.cohort_seal_id or p.manifest_pin_id) == latest_seal
                    )
                    return CohortRatificationOutcome(
                        cohort_seal_id=latest_seal,
                        tenant_id=str(tenant_id),
                        ratified_batch_ids=tuple(p.batch_id for p in grouped),
                        manifest_pins=grouped,
                        committed_jobs_count=sum(p.committed_job_count for p in grouped),
                        excluded_jobs_count=sum(p.excluded_job_count for p in grouped),
                        emitted_outbox_rows_count=0,
                        uploaded_manifests_count=len(pre_uploaded),
                        idempotent_replay=True,
                    )
                if not snap.ready_to_ratify:
                    raise BarrierNotReadyError(
                        snap.blocker_summary or "BARRIER_NOT_READY: cohort changed while locking.",
                        in_flight_count=snap.in_flight_count,
                        awaiting_triage_count=snap.awaiting_triage_count,
                        unexcluded_error_count=snap.unexcluded_error_count,
                        staged_ready_count=snap.staged_ready_count,
                    )
                if expected_cohort_etag and expected_cohort_etag.strip() != snap.cohort_etag:
                    raise StaleCohortManifestEtagError(
                        "STALE_COHORT_MANIFEST_ETAG: Cohort state mutated concurrently; refresh Screen 5A.",
                        expected_etag=expected_cohort_etag.strip(),
                        current_etag=snap.cohort_etag,
                    )

                # Group staged & excluded jobs per batch_id (`005.sql:576 CHECK committed_job_count >= 1`).
                # Attach excluded jobs from corrupt-only batches onto the primary cohort manifest pin (`B7`)
                # so every excluded job is cryptographically signed and replay counts stay exact!
                staged_by_batch: dict[str, list[CohortManifestSourceEntry]] = {}
                for se in staged_entries:
                    staged_by_batch.setdefault(se.batch_id, []).append(se)
                excl_by_batch: dict[str, list[ExcludedJobManifestEntry]] = {}
                orphan_excluded: list[ExcludedJobManifestEntry] = []
                for ex in excluded_entries:
                    if ex.batch_id in staged_by_batch:
                        excl_by_batch.setdefault(ex.batch_id, []).append(ex)
                    else:
                        orphan_excluded.append(ex)

                # Load current family epochs for outbox events
                await cur.execute(
                    "SELECT target_family_code, family_epoch FROM supply_family_revision_heads WHERE tenant_id = %s",
                    (tenant_id,),
                )
                fam_epochs = {str(r[0]).upper(): max(1, int(r[1])) for r in await cur.fetchall()}

                created_pins: list[BatchManifestPinRecord] = []
                pin_id_by_batch: dict[str, UUID] = {}
                notary_registered = False

                for batch_idx, bid_s in enumerate(sorted(staged_by_batch.keys())):
                    b_sources = staged_by_batch[bid_s]
                    b_excl = list(excl_by_batch.get(bid_s, []))
                    if batch_idx == 0 and orphan_excluded:
                        b_excl.extend(orphan_excluded)
                    b_policy = policy_by_batch.get(bid_s, BatchReleasePolicy.COHORT_BARRIER.value)
                    _payload, jcs_bytes, jcs_sha = build_cohort_manifest_jcs_payload(
                        tenant_id=tenant_id,
                        batch_id=bid_s,
                        cohort_seal_id=cohort_seal_uuid,
                        batch_release_policy=b_policy,
                        expected_cohort_etag=snap.cohort_etag,
                        steward_oid=steward_oid,
                        steward_display=steward_display,
                        roles_exercised=roles_exercised,
                        sources=b_sources,
                        excluded_jobs=b_excl,
                        steward_note=steward_note,
                    )
                    key_id, pub_hex, sig_hex = self._notary.sign_jcs_payload_raw(jcs_bytes)
                    if not notary_registered:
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
                        if krow is None:
                            raise PermissionError(
                                f"NOTARY_KEY_TENANT_CONFLICT: '{key_id}' is not visible under active tenant RLS!"
                            )
                        if krow[0] is not None:
                            raise PermissionError(f"NOTARY_KEY_COMPROMISED: '{key_id}'!")
                        notary_registered = True

                    pin_uuid = uuid4()
                    await cur.execute(
                        """
                        INSERT INTO supply_batch_manifest_pins (
                            manifest_pin_id, tenant_id, batch_id, steward_oid, steward_display,
                            committed_job_count, excluded_job_count, manifest_jcs_json,
                            manifest_jcs_sha256, notary_key_id, ed25519_sig_hex
                        )
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s, %s, %s)
                        RETURNING ratified_at_utc
                        """,
                        (
                            pin_uuid,
                            tenant_id,
                            UUID(bid_s),
                            steward_oid,
                            steward_display,
                            len(b_sources),
                            len(b_excl),
                            jcs_bytes.decode("utf-8"),
                            jcs_sha,
                            key_id,
                            sig_hex,
                        ),
                    )
                    r_row = await cur.fetchone()
                    rat_iso = _iso_utc(r_row[0]) if r_row else datetime.now(timezone.utc).isoformat()
                    pin_id_by_batch[bid_s] = pin_uuid
                    created_pins.append(
                        BatchManifestPinRecord(
                            manifest_pin_id=str(pin_uuid),
                            tenant_id=str(tenant_id),
                            batch_id=bid_s,
                            cohort_seal_id=str(cohort_seal_uuid),
                            steward_oid=str(steward_oid),
                            steward_display=steward_display,
                            committed_job_count=len(b_sources),
                            excluded_job_count=len(b_excl),
                            manifest_jcs_sha256=jcs_sha,
                            notary_key_id=key_id,
                            ed25519_sig_hex=sig_hex,
                            ratified_at_utc=rat_iso,
                        )
                    )
                    await cur.execute(
                        """
                        UPDATE supply_upload_batches
                           SET ratified_manifest_pin_id = %s,
                               progress_seq             = nextval('supply_job_progress_seq'),
                               updated_at_utc           = NOW()
                         WHERE tenant_id = %s AND batch_id = %s
                        """,
                        (pin_uuid, tenant_id, UUID(bid_s)),
                    )

                committed_job_uuids = [UUID(e.job_id) for e in staged_entries]
                committed_art_uuids = list({UUID(e.artifact_id) for e in staged_entries if e.artifact_id})

                await cur.execute(
                    """
                    UPDATE supply_ingestion_jobs
                       SET status         = 'COMMITTED_REGIME_1',
                           lease_expires_at = NULL,
                           progress_seq   = nextval('supply_job_progress_seq'),
                           updated_at_utc = NOW()
                     WHERE tenant_id = %s
                       AND job_id = ANY(%s)
                       AND status = 'TRIAGE_VERIFIED_AWAITING_BATCH_BARRIER'
                    """,
                    (tenant_id, committed_job_uuids),
                )
                if committed_art_uuids:
                    await cur.execute(
                        """
                        UPDATE supply_source_artifacts
                           SET artifact_status = 'REGISTERED_STAGED',
                               updated_at_utc  = NOW()
                         WHERE tenant_id = %s
                           AND artifact_id = ANY(%s)
                           AND artifact_status <> 'PURGED_PRE_EPOCH'
                        """,
                        (tenant_id, committed_art_uuids),
                    )

                emitted_ob = 0
                for sl_art in pre_uploaded:
                    await cur.execute(
                        """
                        UPDATE supply_source_slices
                           SET manifest_blob_uri = %s
                         WHERE tenant_id = %s AND slice_id = %s
                        """,
                        (sl_art.slice_manifest_blob_uri, tenant_id, UUID(sl_art.slice_id)),
                    )
                    fam_ep = fam_epochs.get(sl_art.target_family_code, 1)
                    idem_key = compute_outbox_event_idempotency_key(
                        tenant_id=tenant_id,
                        event_type=SubstrateDeltaEventKind.SLICE_REGISTERED,
                        entity_id=sl_art.slice_id,
                        extraction_gen=sl_art.extraction_gen,
                        family_epoch=fam_ep,
                        delta_kind=sl_art.delta.delta_kind.value,
                    )
                    ev = SupplySubstrateDeltaEventV1(
                        event_id=uuid4(),
                        tenant_id=tenant_id,
                        event_type=SubstrateDeltaEventKind.SLICE_REGISTERED,
                        event_idempotency_key=idem_key,
                        target_family_code=sl_art.target_family_code,
                        family_epoch=fam_ep,
                        delta_kind=sl_art.delta.delta_kind.value,
                        artifact_id=UUID(sl_art.artifact_id),
                        extraction_gen=sl_art.extraction_gen,
                        slice_id=UUID(sl_art.slice_id),
                        previous_slice_id=UUID(sl_art.previous_slice_id) if sl_art.previous_slice_id else None,
                        variant_partition_key=sl_art.variant_partition_key,
                        c_tier=infer_c_tier_from_slice_role(sl_art.slice_role),
                        slice_role=sl_art.slice_role,
                        slice_topology=sl_art.slice_topology,
                        active_authority_domains_mask=extract_active_authority_domains_mask(
                            sl_art.authority_matrix_json
                        ),
                        unit_indices=sl_art.unit_indices,
                        unit_start=sl_art.unit_indices[0] if sl_art.unit_indices else 0,
                        unit_end=sl_art.unit_indices[-1] if sl_art.unit_indices else 0,
                        family_selector_hint=sl_art.family_selector_hint,
                        dirty_added_or_modified_units=sl_art.delta.dirty_added_or_modified_units,
                        removed_unit_hashes=sl_art.delta.removed_unit_hashes,
                        unchanged_unit_count=sl_art.delta.unchanged_unit_count,
                        reordered_only=sl_art.delta.reordered_only,
                        delta_truncated_to_manifest=sl_art.delta.delta_truncated_to_manifest,
                        slice_manifest_blob_uri=sl_art.slice_manifest_blob_uri,
                        manifest_sha256=sl_art.manifest_jcs_sha256,
                        batch_id=UUID(sl_art.batch_id),
                        manifest_pin_id=pin_id_by_batch.get(sl_art.batch_id),
                        cohort_seal_id=cohort_seal_uuid,
                    )
                    payload_str = ev.to_outbox_payload_json_str()
                    await cur.execute(
                        """
                        INSERT INTO supply_transactional_outbox (
                            event_id, tenant_id, event_type, event_idempotency_key,
                            target_family_code, family_epoch, slice_id, status, payload_json
                        )
                        VALUES (%s, %s, %s, %s, %s, %s, %s, 'PENDING', %s::jsonb)
                        ON CONFLICT (tenant_id, event_idempotency_key) DO NOTHING
                        RETURNING outbox_seq
                        """,
                        (
                            ev.event_id,
                            tenant_id,
                            ev.event_type.value,
                            ev.event_idempotency_key,
                            ev.target_family_code,
                            ev.family_epoch,
                            ev.slice_id,
                            payload_str,
                        ),
                    )
                    if await cur.fetchone() is not None:
                        emitted_ob += 1
                await self._record_post_dml_wal_lsn(cur)

        return CohortRatificationOutcome(
            cohort_seal_id=str(cohort_seal_uuid),
            tenant_id=str(tenant_id),
            ratified_batch_ids=tuple(p.batch_id for p in created_pins),
            manifest_pins=tuple(created_pins),
            committed_jobs_count=len(staged_entries),
            excluded_jobs_count=len(excluded_entries),
            emitted_outbox_rows_count=emitted_ob,
            uploaded_manifests_count=len(pre_uploaded),
            idempotent_replay=False,
        )

    async def commit_single_item_stp_if_eligible(
        self,
        *,
        tenant_id: UUID,
        job_id: UUID,
        artifact_id: UUID,
    ) -> int:
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT j.batch_id, j.status, j.original_filename, j.resolved_triage_pin_id,
                           b.batch_release_policy,
                           trim(COALESCE(a.file_sha256, j.verified_file_sha256, j.client_claimed_sha256))
                      FROM supply_ingestion_jobs j
                      JOIN supply_upload_batches b
                        ON b.tenant_id = j.tenant_id AND b.batch_id = j.batch_id
                      LEFT JOIN supply_source_artifacts a
                        ON a.tenant_id = j.tenant_id AND a.artifact_id = j.artifact_id
                     WHERE j.tenant_id = %s AND j.job_id = %s
                    """,
                    (tenant_id, job_id),
                )
                row = await cur.fetchone()
                if row is None:
                    return 0
                batch_id_s = str(row[0])
                status_s = str(row[1])
                policy_s = str(row[4])
                if (
                    policy_s != BatchReleasePolicy.SINGLE_ITEM_STP.value
                    or status_s != SupplyIngestionJobStatus.TRIAGE_VERIFIED_AWAITING_BATCH_BARRIER.value
                ):
                    return 0
                entry = CohortManifestSourceEntry(
                    batch_id=batch_id_s,
                    job_id=str(job_id),
                    artifact_id=str(artifact_id),
                    file_sha256=str(row[5] or ("0" * 64)).strip().lower(),
                    original_filename=str(row[2]),
                    triage_pin_id=str(row[3]) if row[3] is not None else None,
                    slice_ids=(),
                    family_codes=(),
                )

        pre_uploaded = await self._preupload_slice_manifests_pg(
            tenant_id=tenant_id,
            staged_entries=(entry,),
        )
        if not pre_uploaded:
            return 0

        emitted = 0
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute("SET LOCAL lock_timeout = '2000ms'")
                await cur.execute(SQL_ACQUIRE_COHORT_SEAL_LOCK, (str(tenant_id),))
                await cur.execute(
                    """
                    UPDATE supply_ingestion_jobs
                       SET status           = 'COMMITTED_REGIME_1',
                           lease_expires_at = NULL,
                           progress_seq     = nextval('supply_job_progress_seq'),
                           updated_at_utc   = NOW()
                     WHERE tenant_id = %s AND job_id = %s
                       AND status = 'TRIAGE_VERIFIED_AWAITING_BATCH_BARRIER'
                    RETURNING job_id
                    """,
                    (tenant_id, job_id),
                )
                if await cur.fetchone() is None:
                    return 0
                await cur.execute(
                    "SELECT target_family_code, family_epoch FROM supply_family_revision_heads WHERE tenant_id = %s",
                    (tenant_id,),
                )
                fam_epochs = {str(r[0]).upper(): max(1, int(r[1])) for r in await cur.fetchall()}

                await cur.execute(
                    """
                    UPDATE supply_source_artifacts
                       SET artifact_status = 'REGISTERED_STAGED',
                           updated_at_utc  = NOW()
                     WHERE tenant_id = %s AND artifact_id = %s
                       AND artifact_status <> 'PURGED_PRE_EPOCH'
                    """,
                    (tenant_id, artifact_id),
                )
                for sl_art in pre_uploaded:
                    await cur.execute(
                        "UPDATE supply_source_slices SET manifest_blob_uri = %s WHERE tenant_id = %s AND slice_id = %s",
                        (sl_art.slice_manifest_blob_uri, tenant_id, UUID(sl_art.slice_id)),
                    )
                    fam_ep = fam_epochs.get(sl_art.target_family_code, 1)
                    idem_key = compute_outbox_event_idempotency_key(
                        tenant_id=tenant_id,
                        event_type=SubstrateDeltaEventKind.SLICE_REGISTERED,
                        entity_id=sl_art.slice_id,
                        extraction_gen=sl_art.extraction_gen,
                        family_epoch=fam_ep,
                        delta_kind=sl_art.delta.delta_kind.value,
                    )
                    ev = SupplySubstrateDeltaEventV1(
                        event_id=uuid4(),
                        tenant_id=tenant_id,
                        event_type=SubstrateDeltaEventKind.SLICE_REGISTERED,
                        event_idempotency_key=idem_key,
                        target_family_code=sl_art.target_family_code,
                        family_epoch=fam_ep,
                        delta_kind=sl_art.delta.delta_kind.value,
                        artifact_id=UUID(sl_art.artifact_id),
                        extraction_gen=sl_art.extraction_gen,
                        slice_id=UUID(sl_art.slice_id),
                        previous_slice_id=UUID(sl_art.previous_slice_id) if sl_art.previous_slice_id else None,
                        variant_partition_key=sl_art.variant_partition_key,
                        c_tier=infer_c_tier_from_slice_role(sl_art.slice_role),
                        slice_role=sl_art.slice_role,
                        slice_topology=sl_art.slice_topology,
                        active_authority_domains_mask=extract_active_authority_domains_mask(
                            sl_art.authority_matrix_json
                        ),
                        unit_indices=sl_art.unit_indices,
                        unit_start=sl_art.unit_indices[0] if sl_art.unit_indices else 0,
                        unit_end=sl_art.unit_indices[-1] if sl_art.unit_indices else 0,
                        family_selector_hint=sl_art.family_selector_hint,
                        dirty_added_or_modified_units=sl_art.delta.dirty_added_or_modified_units,
                        removed_unit_hashes=sl_art.delta.removed_unit_hashes,
                        unchanged_unit_count=sl_art.delta.unchanged_unit_count,
                        reordered_only=sl_art.delta.reordered_only,
                        delta_truncated_to_manifest=sl_art.delta.delta_truncated_to_manifest,
                        slice_manifest_blob_uri=sl_art.slice_manifest_blob_uri,
                        manifest_sha256=sl_art.manifest_jcs_sha256,
                        batch_id=UUID(sl_art.batch_id),
                    )
                    payload_str = ev.to_outbox_payload_json_str()
                    await cur.execute(
                        """
                        INSERT INTO supply_transactional_outbox (
                            event_id, tenant_id, event_type, event_idempotency_key,
                            target_family_code, family_epoch, slice_id, status, payload_json
                        )
                        VALUES (%s, %s, %s, %s, %s, %s, %s, 'PENDING', %s::jsonb)
                        ON CONFLICT (tenant_id, event_idempotency_key) DO NOTHING
                        RETURNING outbox_seq
                        """,
                        (
                            ev.event_id,
                            tenant_id,
                            ev.event_type.value,
                            ev.event_idempotency_key,
                            ev.target_family_code,
                            ev.family_epoch,
                            ev.slice_id,
                            payload_str,
                        ),
                    )
                    if await cur.fetchone() is not None:
                        emitted += 1
                await self._record_post_dml_wal_lsn(cur)
        return emitted

    async def exclude_corrupt_or_rejected_job(
        self,
        *,
        tenant_id: UUID,
        job_id: UUID,
        steward_oid: UUID,
        steward_display: str,
        entra_tid: UUID,
        roles_exercised: Sequence[str],
        token_uti: str,
        auth_mode: str,
        reason_code: str,
    ) -> JobExclusionOutcome:
        clean_reason = reason_code.strip()[:120]
        if not clean_reason:
            raise ValueError("reason_code must be non-empty when excluding a corrupt or rejected job.")

        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT batch_id, artifact_id, status,
                           trim(COALESCE(verified_file_sha256, client_claimed_sha256)),
                           explicitly_excluded_by_steward
                      FROM supply_ingestion_jobs
                     WHERE tenant_id = %s AND job_id = %s
                    """,
                    (tenant_id, job_id),
                )
                row = await cur.fetchone()
                if row is None:
                    raise KeyError(f"Supply ingestion job '{job_id}' not found.")
                batch_id_s = str(row[0])
                art_uuid = UUID(str(row[1])) if row[1] is not None else None
                status_s = str(row[2])
                file_sha = str(row[3] or ("0" * 64)).strip().lower()
                already_excluded = bool(row[4])
                if already_excluded:
                    await cur.execute(
                        """
                        SELECT event_id
                          FROM supply_governance_worm_ledger
                         WHERE tenant_id = %s
                           AND event_type = 'GOVERNANCE_PIN_VERIFIED'
                           AND decision_payload->>'job_id' = %s
                         ORDER BY seq_id DESC
                         LIMIT 1
                        """,
                        (tenant_id, str(job_id)),
                    )
                    wrow = await cur.fetchone()
                    existing_worm_id = str(wrow[0]) if wrow is not None else str(job_id)
                    return JobExclusionOutcome(
                        job_id=str(job_id),
                        batch_id=batch_id_s,
                        status=status_s,
                        explicitly_excluded_by_steward=True,
                        worm_event_id=existing_worm_id,
                        reason_code=clean_reason,
                    )

        if status_s not in _ERROR_BLOCKING_STATUSES:
            raise ValueError(
                f"JOB_NOT_EXCLUDABLE: job '{job_id}' has status '{status_s}'; only corrupt/rejected/dead-letter jobs may be excluded."
            )

        worm_event_id = uuid4()
        # Note (`004.sql:36-38` CHECK): pass `claim_check_uri=None` (raw staging paths fail `^(blob|claim)://[a-z0-9_-]+/[0-9a-f]{64}$`);
        # `file_sha256` already provides cryptographic content attribution with 0 NDA leakage.
        await self._notary.append_signed_governance_pin(
            WormGovernancePinInput(
                event_id=worm_event_id,
                tenant_id=tenant_id,
                event_type=WormGovernanceEventType.GOVERNANCE_PIN_VERIFIED,
                file_sha256=file_sha,
                claim_check_uri=None,
                artifact_id=art_uuid,
                entra_tid=entra_tid,
                entra_oid=steward_oid,
                actor_display_snapshot=steward_display,
                roles_exercised=tuple(sorted(str(r) for r in roles_exercised)),
                token_uti=token_uti,
                auth_mode=auth_mode,
                reason_code=f"STEWARD_EXCLUDE_JOB:{clean_reason}"[:120],
                decision_payload={
                    "action": "STEWARD_EXCLUDE_CORRUPT_OR_REJECTED_JOB",
                    "batch_id": batch_id_s,
                    "job_id": str(job_id),
                    "job_status": status_s,
                    "reason_code": clean_reason,
                },
            )
        )

        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    UPDATE supply_ingestion_jobs
                       SET explicitly_excluded_by_steward = TRUE,
                           progress_seq                   = nextval('supply_job_progress_seq'),
                           updated_at_utc                 = NOW()
                     WHERE tenant_id = %s AND job_id = %s
                    """,
                    (tenant_id, job_id),
                )
                await self._record_post_dml_wal_lsn(cur)

        return JobExclusionOutcome(
            job_id=str(job_id),
            batch_id=batch_id_s,
            status=status_s,
            explicitly_excluded_by_steward=True,
            worm_event_id=str(worm_event_id),
            reason_code=clean_reason,
        )

    async def emit_substrate_delta_event(
        self,
        event: SupplySubstrateDeltaEventV1,
    ) -> bool:
        payload_str = event.to_outbox_payload_json_str()
        async with tenant_scoped_tx(self._pool, event.tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    INSERT INTO supply_transactional_outbox (
                        event_id, tenant_id, event_type, event_idempotency_key,
                        target_family_code, family_epoch, slice_id, status, payload_json
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, 'PENDING', %s::jsonb)
                    ON CONFLICT (tenant_id, event_idempotency_key) DO NOTHING
                    RETURNING outbox_seq
                    """,
                    (
                        event.event_id,
                        event.tenant_id,
                        event.event_type.value,
                        event.event_idempotency_key,
                        event.target_family_code,
                        event.family_epoch,
                        event.slice_id,
                        payload_str,
                    ),
                )
                inserted = (await cur.fetchone()) is not None
                await self._record_post_dml_wal_lsn(cur)
                return inserted

    async def get_outbox_summary(
        self,
        tenant_id: UUID,
        *,
        limit: int = 25,
        offset: int = 0,
        event_type: str | None = None,
        status_filter: str | None = None,
        search_query: str | None = None,
    ) -> OutboxSummarySnapshot:
        clamped_limit = max(1, min(200, int(limit)))
        clamped_offset = max(0, int(offset))
        norm_et = (event_type or "").strip().upper() or None
        norm_st = (status_filter or "").strip().upper() or None
        norm_q = (search_query or "").strip()
        like_pat = f"%{norm_q}%" if norm_q else None

        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT event_type,
                           COUNT(*),
                           COUNT(*) FILTER (WHERE status = 'PENDING'),
                           COUNT(*) FILTER (WHERE status = 'PROCESSED')
                      FROM supply_transactional_outbox
                     WHERE tenant_id = %s
                     GROUP BY event_type
                    """,
                    (tenant_id,),
                )
                counts_by_type: dict[str, int] = {}
                total_cnt = 0
                pending_cnt = 0
                processed_cnt = 0
                for r in await cur.fetchall():
                    et = str(r[0])
                    c_all = int(r[1])
                    counts_by_type[et] = c_all
                    total_cnt += c_all
                    pending_cnt += int(r[2])
                    processed_cnt += int(r[3])

                await cur.execute(
                    """
                    SELECT COUNT(*)
                      FROM supply_transactional_outbox
                     WHERE tenant_id = %s
                       AND (%s::text IS NULL OR event_type = %s)
                       AND (%s::text IS NULL OR status = %s)
                       AND (
                           %s::text IS NULL
                           OR target_family_code ILIKE %s
                           OR event_id::text ILIKE %s
                           OR COALESCE(slice_id::text, '') ILIKE %s
                           OR COALESCE(payload_json->>'delta_kind', '') ILIKE %s
                       )
                    """,
                    (
                        tenant_id,
                        norm_et,
                        norm_et,
                        norm_st,
                        norm_st,
                        like_pat,
                        like_pat,
                        like_pat,
                        like_pat,
                        like_pat,
                    ),
                )
                filt_row = await cur.fetchone()
                filtered_cnt = int(filt_row[0]) if filt_row else 0

                await cur.execute(
                    """
                    SELECT outbox_seq, event_id, event_type, trim(event_idempotency_key),
                           target_family_code, family_epoch, slice_id, status,
                           payload_json, octet_length(payload_json::text), created_at_utc
                      FROM supply_transactional_outbox
                     WHERE tenant_id = %s
                       AND (%s::text IS NULL OR event_type = %s)
                       AND (%s::text IS NULL OR status = %s)
                       AND (
                           %s::text IS NULL
                           OR target_family_code ILIKE %s
                           OR event_id::text ILIKE %s
                           OR COALESCE(slice_id::text, '') ILIKE %s
                           OR COALESCE(payload_json->>'delta_kind', '') ILIKE %s
                       )
                     ORDER BY outbox_seq DESC
                     LIMIT %s OFFSET %s
                    """,
                    (
                        tenant_id,
                        norm_et,
                        norm_et,
                        norm_st,
                        norm_st,
                        like_pat,
                        like_pat,
                        like_pat,
                        like_pat,
                        like_pat,
                        clamped_limit,
                        clamped_offset,
                    ),
                )
                recent: list[OutboxRowPreview] = []
                for rr in await cur.fetchall():
                    p = json.loads(rr[8]) if isinstance(rr[8], str) else dict(rr[8] or {})
                    recent.append(
                        OutboxRowPreview(
                            outbox_seq=int(rr[0]),
                            event_id=str(rr[1]),
                            event_type=str(rr[2]),
                            event_idempotency_key=str(rr[3]).lower(),
                            target_family_code=str(rr[4]).upper(),
                            family_epoch=int(rr[5]),
                            slice_id=str(rr[6]) if rr[6] is not None else None,
                            status=str(rr[7]),
                            delta_kind=str(p.get("delta_kind") or "INITIAL_SLICE"),
                            dirty_units_count=len(p.get("dirty_added_or_modified_units") or ()),
                            removed_hashes_count=len(p.get("removed_unit_hashes") or ()),
                            reordered_only=bool(p.get("reordered_only", False)),
                            slice_manifest_blob_uri=str(p.get("slice_manifest_blob_uri"))
                            if p.get("slice_manifest_blob_uri")
                            else None,
                            payload_bytes=int(rr[9]),
                            created_at_utc=_iso_utc(rr[10]),
                        )
                    )

        return OutboxSummarySnapshot(
            tenant_id=str(tenant_id),
            total_count=total_cnt,
            pending_count=pending_cnt,
            processed_count=processed_cnt,
            counts_by_event_type=counts_by_type,
            recent_rows=tuple(recent),
            filtered_count=filtered_cnt,
            offset=clamped_offset,
            limit=clamped_limit,
            has_more=(clamped_offset + len(recent)) < filtered_cnt,
        )

PostgresSupplyCohortBarrierRepositoryAdapter = PostgresCohortBarrierRepositoryAdapter

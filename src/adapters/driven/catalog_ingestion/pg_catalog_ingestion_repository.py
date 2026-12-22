"""PostgreSQL 16 & In-Memory Supply-Side 3-Door Arrival, Preflight & Quarantine Adapter (`CA-04`).

Coordinates (`RULE-03`):
- [Row 1: System of Record + Row 3: System of State & Flow + Row 5: System of Compliance x Col 1: Native PostgreSQL 16 Tables (`005`)]
- Is It a Sidecar?: NO (`0` sidecar daemons; executes inside `tenant_scoped_tx` under `SET LOCAL ROLE quotation_app_runtime`
  + `NOBYPASSRLS` over `:6432`/`:5432` transaction pool, paired with `< 1 ms` `InMemorySupplyIntakeRepositoryFake`).
"""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta, timezone
import json
from pathlib import PurePosixPath
from typing import Any
from uuid import UUID, uuid4

from src.adapters.driven.db.pg_pool import require_pg_pool, tenant_scoped_read_tx, tenant_scoped_tx
from src.core.contexts.platform_operations.fenced_job_lease_policy import StaleLeaseFencedError
from src.core.contexts.catalog_stewardship.ingestion.source_ingestion_contracts import (
    SupplyArtifactClass,
    SupplyIngestionDoorKind,
    infer_mime_type_from_path,
    infer_supply_artifact_class,
    resolve_artifact_pipeline_route,
)
from src.core.contexts.catalog_stewardship.ingestion.upload_contracts import (
    BatchReleasePolicy,
    CandidateFileHashCheck,
    ExistingSha256LedgerState,
    IN_FLIGHT_SUPPLY_JOB_STATUSES,
    MAX_ACTIVE_SAS_SESSIONS_PER_ACTOR,
    MAX_PREFLIGHT_BATCH_ITEMS,
    PreFlightBatchPlan,
    PreFlightDisposition,
    PreFlightHashDecision,
    ReExtractMode,
    SECURITY_REJECTED_JOB_STATUSES,
    SupplyBatchProgressCounts,
    SupplyBatchProgressSnapshot,
    SupplyIngestionJobStatus,
    SupplyIngestionJobSummary,
    SupplySourceArtifactRecord,
    SupplyUploadSessionRecord,
    UploadLaneKind,
    classify_single_preflight_state,
    compute_supply_batch_weak_etag,
    select_batch_release_policy,
    validate_sha256_hex,
)
from src.core.ports.driven.catalog_ingestion_ports import CatalogIngestionRepositoryPort


class TooManyActiveSasSessionsError(PermissionError):
    """Raised (`429`) when an actor exceeds `MAX_ACTIVE_SAS_SESSIONS_PER_ACTOR` open `SAS_ISSUED` sessions."""


def _iso_utc(dt: Any) -> str:
    if dt is None:
        return ""
    if hasattr(dt, "isoformat"):
        return str(dt.isoformat())
    return str(dt)


def _basename_from_rel_path(relative_path: str) -> str:
    norm = relative_path.strip().replace("\\", "/")
    name = PurePosixPath(norm).name
    return name if name else norm


def _has_durable_sanitized_blob(sanitized_uri: str | None, quarantine_uri: str | None) -> bool:
    """True iff the staged/registered artifact points to durable `supply-sources-sanitized` storage (immune to 24h GC)."""
    for candidate_uri in (sanitized_uri, quarantine_uri):
        if candidate_uri and candidate_uri.startswith("blob://supply-sources-sanitized/"):
            return True
    return False


def _row_to_artifact(r: tuple[Any, ...]) -> SupplySourceArtifactRecord:
    return SupplySourceArtifactRecord(
        artifact_id=str(r[0]),
        tenant_id=str(r[1]),
        file_sha256=str(r[2]).strip().lower(),
        original_filename=str(r[3]),
        relative_path=str(r[4]),
        declared_mime_type=str(r[5]),
        byte_size=int(r[6]),
        artifact_class=str(r[7]),
        pipeline_target=str(r[8]),
        door_kind=str(r[9]),
        quarantine_blob_uri=str(r[10]) if r[10] is not None else None,
        sanitized_blob_uri=str(r[11]) if r[11] is not None else None,
        page_or_unit_count=int(r[12]) if r[12] is not None else None,
        active_extraction_gen=int(r[13]),
        active_extractor_version=str(r[14]),
        artifact_status=str(r[15]),
        requires_safety_countersign=bool(r[16]),
        uploaded_by_oid=str(r[17]),
        uploaded_by_display=str(r[18]),
        worm_sealed_at_utc=_iso_utc(r[19]) if r[19] is not None else None,
        created_at_utc=_iso_utc(r[20]),
        updated_at_utc=_iso_utc(r[21]),
    )


def _row_to_job_summary(r: tuple[Any, ...]) -> SupplyIngestionJobSummary:
    raw_err = r[23]
    err_dict = json.loads(raw_err) if isinstance(raw_err, str) else dict(raw_err or {})
    err_code = str(err_dict.get("code")) if err_dict.get("code") else None
    return SupplyIngestionJobSummary(
        job_id=str(r[0]),
        batch_id=str(r[1]),
        tenant_id=str(r[2]),
        artifact_id=str(r[3]) if r[3] is not None else None,
        item_index=int(r[4]),
        original_filename=str(r[5]),
        relative_path=str(r[6]),
        artifact_class=str(r[7]),
        door_kind=str(r[8]),
        upload_lane=str(r[9]),
        declared_byte_size=int(r[10]),
        client_claimed_sha256=str(r[11]).strip().lower(),
        verified_file_sha256=str(r[12]).strip().lower() if r[12] is not None else None,
        hash_verified_by_server=bool(r[13]),
        quarantine_blob_uri=str(r[14]) if r[14] is not None else None,
        status=str(r[15]),
        lease_token=int(r[16]),
        attempt_count=int(r[17]),
        max_attempts=int(r[18]),
        completed_units=int(r[19]),
        total_units=int(r[20]),
        progress_seq=int(r[21]),
        w3c_traceparent=str(r[22]),
        error_code=err_code,
        updated_at_utc=_iso_utc(r[24]),
    )


def _row_to_session(r: tuple[Any, ...]) -> SupplyUploadSessionRecord:
    return SupplyUploadSessionRecord(
        upload_id=str(r[0]),
        batch_id=str(r[1]),
        tenant_id=str(r[2]),
        actor_oid=str(r[3]),
        door_kind=str(r[4]),
        artifact_class=str(r[5]),
        original_filename=str(r[6]),
        relative_path=str(r[7]),
        declared_mime_type=str(r[8]),
        declared_byte_size=int(r[9]),
        client_claimed_sha256=str(r[10]).strip().lower(),
        upload_lane=str(r[11]),
        staging_blob_path=str(r[12]),
        session_status=str(r[13]),
        sas_expires_at_utc=_iso_utc(r[14]),
        enqueued_job_id=str(r[15]) if r[15] is not None else None,
        created_at_utc=_iso_utc(r[16]),
        committed_at_utc=_iso_utc(r[17]) if r[17] is not None else None,
    )


_ARTIFACT_COLS = """
    artifact_id, tenant_id, trim(file_sha256), original_filename, relative_path,
    declared_mime_type, byte_size, artifact_class, pipeline_target, door_kind,
    quarantine_blob_uri, sanitized_blob_uri, page_or_unit_count,
    active_extraction_gen, active_extractor_version, artifact_status,
    requires_safety_countersign, uploaded_by_oid, uploaded_by_display,
    worm_sealed_at_utc, created_at_utc, updated_at_utc
"""

_JOB_SUMMARY_COLS = """
    job_id, batch_id, tenant_id, artifact_id, item_index, original_filename,
    relative_path, artifact_class, door_kind, upload_lane, declared_byte_size,
    trim(client_claimed_sha256), trim(verified_file_sha256), hash_verified_by_server,
    quarantine_blob_uri, status, lease_token, attempt_count, max_attempts,
    completed_units, total_units, progress_seq, w3c_traceparent,
    error_detail_json, updated_at_utc
"""

_SESSION_COLS = """
    upload_id, batch_id, tenant_id, actor_oid, door_kind, artifact_class,
    original_filename, relative_path, declared_mime_type, declared_byte_size,
    trim(client_claimed_sha256), upload_lane, staging_blob_path, session_status,
    sas_expires_at_utc, enqueued_job_id, created_at_utc, committed_at_utc
"""


class PostgresCatalogIngestionRepositoryAdapter(CatalogIngestionRepositoryPort):
    """Production PostgreSQL 16 Supply-Side Arrival, `/check-hashes`, SAS Session & Inventory Adapter."""

    def __init__(self, pool: Any) -> None:
        self._pool = require_pg_pool(pool, owner="PostgresCatalogIngestionRepositoryAdapter")

    async def _has_active_sealed_epoch(self, cur: Any, tenant_id: UUID) -> bool:
        """Checks whether a live sealed cartridge epoch exists (`Q-SS-01-W1` Cold-Start vs Maintenance)."""
        await cur.execute("SELECT to_regclass('public.supply_cartridge_epochs')")
        reg = await cur.fetchone()
        if not reg or reg[0] is None:
            return False
        await cur.execute(
            """
            SELECT EXISTS (
                SELECT 1
                  FROM supply_cartridge_epochs
                 WHERE tenant_id = %s
                   AND active_flag = TRUE
            )
            """,
            (tenant_id,),
        )
        row = await cur.fetchone()
        return bool(row and row[0])

    async def create_preflight_batch_and_classify(
        self,
        *,
        tenant_id: UUID,
        actor_oid: UUID,
        actor_display: str,
        door_kind: SupplyIngestionDoorKind,
        batch_label: str,
        reextract_mode: ReExtractMode,
        w3c_traceparent: str,
        candidates: tuple[CandidateFileHashCheck, ...],
        force_sas_lane: bool = False,
        append_to_batch_id: UUID | None = None,
    ) -> PreFlightBatchPlan:
        """Classifies the candidates and reserves their jobs in a batch.

        A new batch is created unless `append_to_batch_id` names one. One request holds at most
        `MAX_PREFLIGHT_BATCH_ITEMS` files, so a larger drop is sent in several requests; passing
        the first request's batch id on the later ones keeps the whole drop in one batch. The
        counts in the returned plan cover this request's candidates only.
        """
        if not candidates or len(candidates) > MAX_PREFLIGHT_BATCH_ITEMS:
            raise ValueError(f"candidates length must be between 1 and {MAX_PREFLIGHT_BATCH_ITEMS}.")

        unique_hashes = sorted({validate_sha256_hex(c.client_sha256) for c in candidates})
        batch_uuid = append_to_batch_id or uuid4()
        item_index_offset = 0
        appended_batch_policy: BatchReleasePolicy | None = None

        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                if append_to_batch_id is not None:
                    # Lock the batch row so two requests adding to it number their jobs in turn.
                    await cur.execute(
                        """
                        SELECT created_by_oid, door_kind, batch_release_policy, ratified_manifest_pin_id
                          FROM supply_upload_batches
                         WHERE tenant_id = %s AND batch_id = %s
                           FOR UPDATE
                        """,
                        (tenant_id, append_to_batch_id),
                    )
                    batch_row = await cur.fetchone()
                    if batch_row is None:
                        raise LookupError(f"SUPPLY_UPLOAD_BATCH_NOT_FOUND:{append_to_batch_id}")
                    if str(batch_row[0]).strip().lower() != str(actor_oid).strip().lower():
                        raise PermissionError("SUPPLY_UPLOAD_BATCH_APPEND_FORBIDDEN:batch was created by another user")
                    if str(batch_row[1]) != door_kind.value:
                        raise ValueError("SUPPLY_UPLOAD_BATCH_APPEND_REFUSED:door kind differs from the batch")
                    if batch_row[3] is not None:
                        raise ValueError("SUPPLY_UPLOAD_BATCH_APPEND_REFUSED:batch manifest is already ratified")
                    appended_batch_policy = BatchReleasePolicy(str(batch_row[2]))
                    if appended_batch_policy is BatchReleasePolicy.SINGLE_ITEM_STP:
                        raise ValueError("SUPPLY_UPLOAD_BATCH_APPEND_REFUSED:batch is a single-item batch")
                    await cur.execute(
                        "SELECT COALESCE(MAX(item_index), 0) FROM supply_ingestion_jobs WHERE tenant_id = %s AND batch_id = %s",
                        (tenant_id, append_to_batch_id),
                    )
                    max_idx_row = await cur.fetchone()
                    item_index_offset = int(max_idx_row[0]) if max_idx_row else 0

                # 1. Single indexed ANY($2::char(64)[]) scan on supply_source_artifacts (< 2 ms)
                await cur.execute(
                    """
                    SELECT trim(file_sha256), artifact_id, artifact_status, quarantine_blob_uri, sanitized_blob_uri
                      FROM supply_source_artifacts
                     WHERE tenant_id = %s
                       AND file_sha256 = ANY(%s::char(64)[])
                    """,
                    (tenant_id, unique_hashes),
                )
                art_rows = await cur.fetchall()
                art_by_sha: dict[str, tuple[UUID, str, str | None, str | None]] = {
                    str(r[0]).lower(): (
                        UUID(str(r[1])),
                        str(r[2]),
                        str(r[3]) if r[3] else None,
                        str(r[4]) if r[4] else None,
                    )
                    for r in art_rows
                }

                # 2. Single indexed ANY($2::char(64)[]) scan on supply_ingestion_jobs (< 2 ms)
                #    CRITICAL (`Aha! Bug #2`): Only block hashes where `hash_verified_by_server = TRUE` and
                #    `verified_file_sha256 = client_claimed_sha256` failed security/magic checks — never let a
                #    dropped Wi-Fi stream (`QUARANTINED_HASH_MISMATCH`, `hash_verified_by_server = FALSE`) poison
                #    future uploads of a legitimate PDF!
                await cur.execute(
                    """
                    SELECT trim(client_claimed_sha256), job_id, status,
                           hash_verified_by_server, trim(verified_file_sha256)
                      FROM supply_ingestion_jobs
                     WHERE tenant_id = %s
                       AND client_claimed_sha256 = ANY(%s::char(64)[])
                       AND (
                               status IN (
                                   'RECEIVED_CLAIM_CHECK',
                                   'AIRLOCK_SANITIZING',
                                   'EXTRACTING_COORDINATES',
                                   'TRIAGING_AUTHORITY'
                               )
                               OR (
                                   status = 'REJECTED_CORRUPT_OR_SECURITY'
                                   AND hash_verified_by_server = TRUE
                               )
                           )
                     ORDER BY created_at_utc DESC
                    """,
                    (tenant_id, unique_hashes),
                )
                job_rows = await cur.fetchall()
                in_flight_by_sha: dict[str, UUID] = {}
                sec_rejected_by_sha: dict[str, UUID] = {}
                for jr in job_rows:
                    sha_k = str(jr[0]).lower()
                    jid = UUID(str(jr[1]))
                    st = str(jr[2])
                    verified_flag = bool(jr[3])
                    ver_sha = str(jr[4]).lower() if jr[4] else None
                    if (
                        st in SECURITY_REJECTED_JOB_STATUSES
                        and verified_flag
                        and ver_sha == sha_k
                    ):
                        sec_rejected_by_sha.setdefault(sha_k, jid)
                    elif (
                        st in IN_FLIGHT_SUPPLY_JOB_STATUSES
                        and st != SupplyIngestionJobStatus.AWAITING_CLIENT_UPLOAD.value
                    ):
                        in_flight_by_sha.setdefault(sha_k, jid)

                seen_in_batch: dict[str, int] = {}
                decisions: list[PreFlightHashDecision] = []
                jobs_to_insert: list[tuple[Any, ...]] = []

                upload_req = 0
                dedup_skip = 0
                reproc_cnt = 0
                attach_cnt = 0
                blocked_cnt = 0
                intra_dup_cnt = 0

                for idx, cand in enumerate(candidates, start=item_index_offset + 1):
                    sha_hex = validate_sha256_hex(cand.client_sha256)
                    fname = _basename_from_rel_path(cand.relative_path)
                    art_cls = infer_supply_artifact_class(cand.relative_path, cand.explicit_artifact_class)
                    route = resolve_artifact_pipeline_route(art_cls)
                    art_entry = art_by_sha.get(sha_hex)

                    if sha_hex in seen_in_batch:
                        first_idx = seen_in_batch[sha_hex]
                        intra_dup_cnt += 1
                        dedup_skip += 1
                        dup_job_id = uuid4()
                        jobs_to_insert.append(
                            (
                                dup_job_id,
                                batch_uuid,
                                tenant_id,
                                art_entry[0] if art_entry else None,
                                idx,
                                fname,
                                cand.relative_path,
                                art_cls.value,
                                door_kind.value,
                                UploadLaneKind.NONE.value,
                                cand.byte_size,
                                sha_hex,
                                sha_hex if art_entry else None,
                                bool(art_entry),
                                art_entry[2] if art_entry else None,
                                reextract_mode.value,
                                SupplyIngestionJobStatus.DEDUP_SKIPPED.value,
                                1,
                                1,
                                w3c_traceparent,
                                actor_oid,
                            )
                        )
                        decisions.append(
                            PreFlightHashDecision(
                                item_index=idx,
                                relative_path=cand.relative_path,
                                original_filename=fname,
                                byte_size=cand.byte_size,
                                client_sha256=sha_hex,
                                artifact_class=art_cls,
                                pipeline_target=route.pipeline_target,
                                disposition=PreFlightDisposition.SKIP_ALREADY_COMMITTED,
                                recommended_lane=UploadLaneKind.NONE,
                                job_id=str(dup_job_id),
                                existing_artifact_id=str(art_entry[0]) if art_entry else None,
                                intra_batch_duplicate_of_index=first_idx,
                            )
                        )
                        continue

                    seen_in_batch[sha_hex] = idx
                    disp, lane = classify_single_preflight_state(
                        byte_size=cand.byte_size,
                        reextract_mode=reextract_mode,
                        ledger_state=ExistingSha256LedgerState(
                            existing_artifact_id=art_entry[0] if art_entry else None,
                            existing_artifact_status=art_entry[1] if art_entry else None,
                            existing_has_durable_blob=_has_durable_sanitized_blob(
                                art_entry[3] if art_entry else None,
                                art_entry[2] if art_entry else None,
                            )
                            if art_entry
                            else True,
                            in_flight_job_id=in_flight_by_sha.get(sha_hex),
                            security_rejected_job_id=sec_rejected_by_sha.get(sha_hex),
                        ),
                        force_sas_lane=force_sas_lane,
                    )

                    if disp is PreFlightDisposition.UPLOAD_REQUIRED:
                        upload_req += 1
                        new_jid = uuid4()
                        jobs_to_insert.append(
                            (
                                new_jid,
                                batch_uuid,
                                tenant_id,
                                None,
                                idx,
                                fname,
                                cand.relative_path,
                                art_cls.value,
                                door_kind.value,
                                lane.value,
                                cand.byte_size,
                                sha_hex,
                                None,
                                False,
                                None,
                                reextract_mode.value,
                                SupplyIngestionJobStatus.AWAITING_CLIENT_UPLOAD.value,
                                0,
                                1,
                                w3c_traceparent,
                                actor_oid,
                            )
                        )
                        resolved_jid: str | None = str(new_jid)
                    elif disp is PreFlightDisposition.SKIP_ALREADY_COMMITTED:
                        dedup_skip += 1
                        skip_jid = uuid4()
                        jobs_to_insert.append(
                            (
                                skip_jid,
                                batch_uuid,
                                tenant_id,
                                art_entry[0] if art_entry else None,
                                idx,
                                fname,
                                cand.relative_path,
                                art_cls.value,
                                door_kind.value,
                                UploadLaneKind.NONE.value,
                                cand.byte_size,
                                sha_hex,
                                sha_hex,
                                True,
                                art_entry[2] if art_entry else None,
                                reextract_mode.value,
                                SupplyIngestionJobStatus.DEDUP_SKIPPED.value,
                                1,
                                1,
                                w3c_traceparent,
                                actor_oid,
                            )
                        )
                        resolved_jid = str(skip_jid)
                    elif disp is PreFlightDisposition.REPROCESS_SERVER_CACHED_NO_UPLOAD:
                        reproc_cnt += 1
                        reproc_jid = uuid4()
                        jobs_to_insert.append(
                            (
                                reproc_jid,
                                batch_uuid,
                                tenant_id,
                                art_entry[0] if art_entry else None,
                                idx,
                                fname,
                                cand.relative_path,
                                art_cls.value,
                                door_kind.value,
                                UploadLaneKind.NONE.value,
                                cand.byte_size,
                                sha_hex,
                                sha_hex,
                                True,
                                art_entry[2] if art_entry else None,
                                reextract_mode.value,
                                SupplyIngestionJobStatus.ARRIVED_VERIFIED_W2.value,
                                1,
                                1,
                                w3c_traceparent,
                                actor_oid,
                            )
                        )
                        resolved_jid = str(reproc_jid)
                    elif disp is PreFlightDisposition.ATTACH_IN_FLIGHT_JOB:
                        attach_cnt += 1
                        resolved_jid = str(in_flight_by_sha[sha_hex])
                    else:
                        blocked_cnt += 1
                        resolved_jid = None

                    decisions.append(
                        PreFlightHashDecision(
                            item_index=idx,
                            relative_path=cand.relative_path,
                            original_filename=fname,
                            byte_size=cand.byte_size,
                            client_sha256=sha_hex,
                            artifact_class=art_cls,
                            pipeline_target=route.pipeline_target,
                            disposition=disp,
                            recommended_lane=lane,
                            job_id=resolved_jid,
                            existing_artifact_id=str(art_entry[0]) if art_entry else None,
                        )
                    )

                if appended_batch_policy is not None:
                    policy = appended_batch_policy
                    await cur.execute(
                        """
                        UPDATE supply_upload_batches
                           SET total_candidates      = total_candidates + %s,
                               upload_required_count = upload_required_count + %s,
                               dedup_skipped_count   = dedup_skipped_count + %s
                         WHERE tenant_id = %s AND batch_id = %s
                        """,
                        (len(candidates), upload_req, dedup_skip, tenant_id, batch_uuid),
                    )
                else:
                    has_epoch = await self._has_active_sealed_epoch(cur, tenant_id)
                    policy = select_batch_release_policy(
                        has_active_sealed_epoch=has_epoch,
                        effective_upload_count=max(1, upload_req + reproc_cnt),
                    )

                if appended_batch_policy is None:
                    await cur.execute(
                        """
                        INSERT INTO supply_upload_batches (
                            batch_id, tenant_id, created_by_oid, created_by_display,
                            door_kind, batch_label, batch_release_policy, reextract_mode,
                            total_candidates, upload_required_count, dedup_skipped_count,
                            w3c_traceparent
                        )
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                        """,
                        (
                            batch_uuid,
                            tenant_id,
                            actor_oid,
                            actor_display,
                            door_kind.value,
                            batch_label,
                            policy.value,
                            reextract_mode.value,
                            len(candidates),
                            upload_req,
                            dedup_skip,
                            w3c_traceparent,
                        ),
                    )

                if jobs_to_insert:
                    await cur.executemany(
                        """
                        INSERT INTO supply_ingestion_jobs (
                            job_id, batch_id, tenant_id, artifact_id, item_index,
                            original_filename, relative_path, artifact_class, door_kind,
                            upload_lane, declared_byte_size, client_claimed_sha256,
                            verified_file_sha256, hash_verified_by_server, quarantine_blob_uri,
                            reextract_mode, status, completed_units, total_units,
                            w3c_traceparent, uploaded_by_oid
                        )
                        VALUES (
                            %s, %s, %s, %s, %s,
                            %s, %s, %s, %s,
                            %s, %s, %s,
                            %s, %s, %s,
                            %s, %s, %s, %s,
                            %s, %s
                        )
                        """,
                        jobs_to_insert,
                    )

        return PreFlightBatchPlan(
            batch_id=str(batch_uuid),
            tenant_id=str(tenant_id),
            door_kind=door_kind,
            batch_release_policy=policy,
            reextract_mode=reextract_mode,
            total_candidates=len(candidates),
            upload_required_count=upload_req,
            dedup_skipped_count=dedup_skip,
            reprocess_cached_count=reproc_cnt,
            attached_in_flight_count=attach_cnt,
            blocked_security_count=blocked_cnt,
            intra_batch_dedup_count=intra_dup_cnt,
            decisions=tuple(decisions),
        )

    async def record_inline_verified_arrival(
        self,
        *,
        tenant_id: UUID,
        batch_id: UUID,
        job_id: UUID | None,
        actor_oid: UUID,
        actor_display: str,
        door_kind: SupplyIngestionDoorKind,
        relative_path: str,
        declared_mime_type: str,
        byte_size: int,
        verified_sha256_hex: str,
        quarantine_blob_uri: str,
        explicit_artifact_class: SupplyArtifactClass | None,
        w3c_traceparent: str,
    ) -> tuple[SupplySourceArtifactRecord, SupplyIngestionJobSummary]:
        norm_sha = validate_sha256_hex(verified_sha256_hex)
        fname = _basename_from_rel_path(relative_path)
        art_cls = infer_supply_artifact_class(relative_path, explicit_artifact_class)
        route = resolve_artifact_pipeline_route(art_cls)
        mime_val = declared_mime_type.strip() or infer_mime_type_from_path(relative_path)
        new_art_uuid = uuid4()
        sanitized_uri = (
            quarantine_blob_uri
            if quarantine_blob_uri.startswith("blob://supply-sources-sanitized/")
            else None
        )

        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    f"""
                    INSERT INTO supply_source_artifacts (
                        artifact_id, tenant_id, file_sha256, original_filename, relative_path,
                        declared_mime_type, byte_size, artifact_class, pipeline_target, door_kind,
                        quarantine_blob_uri, sanitized_blob_uri, artifact_status, requires_safety_countersign,
                        uploaded_by_oid, uploaded_by_display
                    )
                    VALUES (
                        %s, %s, %s, %s, %s,
                        %s, %s, %s, %s, %s,
                        %s, %s, 'ARRIVED_STAGED_W2', %s,
                        %s, %s
                    )
                    ON CONFLICT (tenant_id, file_sha256)
                    DO UPDATE SET
                        quarantine_blob_uri = EXCLUDED.quarantine_blob_uri,
                        sanitized_blob_uri  = COALESCE(EXCLUDED.sanitized_blob_uri, supply_source_artifacts.sanitized_blob_uri),
                        updated_at_utc      = NOW()
                    RETURNING {_ARTIFACT_COLS}
                    """,
                    (
                        new_art_uuid,
                        tenant_id,
                        norm_sha,
                        fname,
                        relative_path,
                        mime_val,
                        byte_size,
                        art_cls.value,
                        route.pipeline_target.value,
                        door_kind.value,
                        quarantine_blob_uri,
                        sanitized_uri,
                        route.requires_safety_approver_countersign,
                        actor_oid,
                        actor_display,
                    ),
                )
                art_row = await cur.fetchone()
                assert art_row is not None
                artifact_rec = _row_to_artifact(art_row)
                resolved_art_uuid = UUID(artifact_rec.artifact_id)

                job_row = None
                if job_id is not None:
                    await cur.execute(
                        f"""
                        UPDATE supply_ingestion_jobs
                           SET artifact_id             = %s,
                               verified_file_sha256    = %s,
                               hash_verified_by_server = TRUE,
                               quarantine_blob_uri     = %s,
                               status                  = 'ARRIVED_VERIFIED_W2',
                               completed_units         = 1,
                               progress_seq            = nextval('supply_job_progress_seq'),
                               updated_at_utc          = NOW()
                         WHERE tenant_id = %s AND batch_id = %s AND job_id = %s
                        RETURNING {_JOB_SUMMARY_COLS}
                        """,
                        (
                            resolved_art_uuid,
                            norm_sha,
                            quarantine_blob_uri,
                            tenant_id,
                            batch_id,
                            job_id,
                        ),
                    )
                    job_row = await cur.fetchone()

                if job_row is None:
                    await cur.execute(
                        "SELECT COALESCE(MAX(item_index), 0) + 1 FROM supply_ingestion_jobs WHERE tenant_id = %s AND batch_id = %s",
                        (tenant_id, batch_id),
                    )
                    next_idx_row = await cur.fetchone()
                    next_idx = int(next_idx_row[0]) if next_idx_row else 1
                    ins_jid = job_id or uuid4()
                    await cur.execute(
                        f"""
                        INSERT INTO supply_ingestion_jobs (
                            job_id, batch_id, tenant_id, artifact_id, item_index,
                            original_filename, relative_path, artifact_class, door_kind,
                            upload_lane, declared_byte_size, client_claimed_sha256,
                            verified_file_sha256, hash_verified_by_server, quarantine_blob_uri,
                            status, completed_units, total_units, w3c_traceparent, uploaded_by_oid
                        )
                        VALUES (
                            %s, %s, %s, %s, %s,
                            %s, %s, %s, %s,
                            'H1A_GATEWAY_MULTIPART', %s, %s,
                            %s, TRUE, %s,
                            'ARRIVED_VERIFIED_W2', 1, 1, %s, %s
                        )
                        RETURNING {_JOB_SUMMARY_COLS}
                        """,
                        (
                            ins_jid,
                            batch_id,
                            tenant_id,
                            resolved_art_uuid,
                            next_idx,
                            fname,
                            relative_path,
                            art_cls.value,
                            door_kind.value,
                            byte_size,
                            norm_sha,
                            norm_sha,
                            quarantine_blob_uri,
                            w3c_traceparent,
                            actor_oid,
                        ),
                    )
                    job_row = await cur.fetchone()

                assert job_row is not None
                return artifact_rec, _row_to_job_summary(job_row)

    async def reject_arrival_corrupt_or_mismatch(
        self,
        *,
        tenant_id: UUID,
        batch_id: UUID,
        job_id: UUID | None,
        error_code: str,
        quarantine_mismatch: bool = False,
        verified_sha256_hex: str | None = None,
    ) -> None:
        if job_id is None:
            return
        norm_ver = validate_sha256_hex(verified_sha256_hex) if verified_sha256_hex else None
        is_verified_security_reject = norm_ver is not None
        target_status = (
            SupplyIngestionJobStatus.REJECTED_CORRUPT_OR_SECURITY.value
            if is_verified_security_reject or not quarantine_mismatch
            else SupplyIngestionJobStatus.QUARANTINED_HASH_MISMATCH.value
        )
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            await conn.execute(
                """
                UPDATE supply_ingestion_jobs
                   SET status                  = %s,
                       verified_file_sha256    = %s,
                       hash_verified_by_server = %s,
                       error_detail_json       = jsonb_build_object('code', %s::text),
                       progress_seq            = nextval('supply_job_progress_seq'),
                       updated_at_utc          = NOW()
                 WHERE tenant_id = %s AND batch_id = %s AND job_id = %s
                """,
                (
                    target_status,
                    norm_ver,
                    is_verified_security_reject,
                    error_code[:240],
                    tenant_id,
                    batch_id,
                    job_id,
                ),
            )

    async def cancel_abandoned_batch_uploads(
        self,
        *,
        tenant_id: UUID,
        batch_id: UUID,
        actor_oid: UUID,
    ) -> int:
        del actor_oid
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    UPDATE supply_upload_sessions
                       SET session_status = 'EXPIRED_ABANDONED'
                     WHERE tenant_id = %s AND batch_id = %s AND session_status = 'SAS_ISSUED'
                    """,
                    (tenant_id, batch_id),
                )
                await cur.execute(
                    """
                    UPDATE supply_ingestion_jobs
                       SET status                         = 'DEDUP_SKIPPED',
                           explicitly_excluded_by_steward = TRUE,
                           error_detail_json              = '{"code":"OPERATOR_CANCELLED_UPLOAD"}'::jsonb,
                           progress_seq                   = nextval('supply_job_progress_seq'),
                           updated_at_utc                 = NOW()
                     WHERE tenant_id = %s
                       AND batch_id = %s
                       AND status = 'AWAITING_CLIENT_UPLOAD'
                    RETURNING job_id
                    """,
                    (tenant_id, batch_id),
                )
                rows = await cur.fetchall()
                return len(rows)

    async def create_quarantine_sas_session(
        self,
        *,
        upload_id: UUID,
        tenant_id: UUID,
        batch_id: UUID,
        job_id: UUID | None,
        actor_oid: UUID,
        door_kind: SupplyIngestionDoorKind,
        artifact_class: SupplyArtifactClass,
        relative_path: str,
        declared_mime_type: str,
        declared_byte_size: int,
        client_claimed_sha256: str,
        staging_blob_path: str,
        sas_expires_at_utc_iso: str,
    ) -> SupplyUploadSessionRecord:
        norm_sha = validate_sha256_hex(client_claimed_sha256)
        fname = _basename_from_rel_path(relative_path)
        exp_dt = datetime.fromisoformat(sas_expires_at_utc_iso.replace("Z", "+00:00"))

        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT COUNT(*)
                      FROM supply_upload_sessions
                     WHERE tenant_id = %s
                       AND actor_oid = %s
                       AND session_status = 'SAS_ISSUED'
                       AND sas_expires_at_utc > NOW()
                    """,
                    (tenant_id, actor_oid),
                )
                cnt_row = await cur.fetchone()
                active_cnt = int(cnt_row[0]) if cnt_row else 0
                if active_cnt >= MAX_ACTIVE_SAS_SESSIONS_PER_ACTOR:
                    raise TooManyActiveSasSessionsError(
                        f"Actor already holds {active_cnt} active SAS_ISSUED upload sessions (cap={MAX_ACTIVE_SAS_SESSIONS_PER_ACTOR})."
                    )

                await cur.execute(
                    f"""
                    INSERT INTO supply_upload_sessions (
                        upload_id, batch_id, tenant_id, actor_oid, door_kind, artifact_class,
                        original_filename, relative_path, declared_mime_type, declared_byte_size,
                        client_claimed_sha256, upload_lane, staging_blob_path, session_status,
                        sas_expires_at_utc, enqueued_job_id
                    )
                    VALUES (
                        %s, %s, %s, %s, %s, %s,
                        %s, %s, %s, %s,
                        %s, 'H1B_PRESIGNED_BLOB_SAS', %s, 'SAS_ISSUED',
                        %s, %s
                    )
                    RETURNING {_SESSION_COLS}
                    """,
                    (
                        upload_id,
                        batch_id,
                        tenant_id,
                        actor_oid,
                        door_kind.value,
                        artifact_class.value,
                        fname,
                        relative_path,
                        declared_mime_type,
                        declared_byte_size,
                        norm_sha,
                        staging_blob_path,
                        exp_dt,
                        job_id,
                    ),
                )
                row = await cur.fetchone()
                assert row is not None
                return _row_to_session(row)

    async def get_upload_session(
        self,
        tenant_id: UUID,
        *,
        upload_id: UUID,
    ) -> SupplyUploadSessionRecord | None:
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    f"SELECT {_SESSION_COLS} FROM supply_upload_sessions WHERE tenant_id = %s AND upload_id = %s",
                    (tenant_id, upload_id),
                )
                row = await cur.fetchone()
                return _row_to_session(row) if row is not None else None

    async def commit_quarantine_sas_session_enqueued(
        self,
        *,
        tenant_id: UUID,
        upload_id: UUID,
        quarantine_blob_uri: str,
        w3c_traceparent: str,
    ) -> SupplyIngestionJobSummary:
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    f"SELECT {_SESSION_COLS} FROM supply_upload_sessions WHERE tenant_id = %s AND upload_id = %s FOR UPDATE",
                    (tenant_id, upload_id),
                )
                s_row = await cur.fetchone()
                if s_row is None:
                    raise KeyError(f"Upload session '{upload_id}' not found.")
                sess = _row_to_session(s_row)
                batch_uuid = UUID(sess.batch_id)
                actor_uuid = UUID(sess.actor_oid)

                # Idempotency fence (S1 / INV-3.2): never regress an already-committed session's job!
                if sess.session_status == "COMMITTED_ENQUEUED" and sess.enqueued_job_id:
                    await cur.execute(
                        f"SELECT {_JOB_SUMMARY_COLS} FROM supply_ingestion_jobs WHERE tenant_id = %s AND job_id = %s",
                        (tenant_id, UUID(sess.enqueued_job_id)),
                    )
                    existing_job_row = await cur.fetchone()
                    if existing_job_row is not None:
                        return _row_to_job_summary(existing_job_row)

                job_row = None
                if sess.enqueued_job_id:
                    await cur.execute(
                        f"""
                        UPDATE supply_ingestion_jobs
                           SET quarantine_blob_uri     = %s,
                               hash_verified_by_server = FALSE,
                               status                  = 'RECEIVED_CLAIM_CHECK',
                               progress_seq            = nextval('supply_job_progress_seq'),
                               updated_at_utc          = NOW()
                         WHERE tenant_id = %s AND job_id = %s
                        RETURNING {_JOB_SUMMARY_COLS}
                        """,
                        (quarantine_blob_uri, tenant_id, UUID(sess.enqueued_job_id)),
                    )
                    job_row = await cur.fetchone()

                if job_row is None:
                    await cur.execute(
                        "SELECT COALESCE(MAX(item_index), 0) + 1 FROM supply_ingestion_jobs WHERE tenant_id = %s AND batch_id = %s",
                        (tenant_id, batch_uuid),
                    )
                    idx_r = await cur.fetchone()
                    next_idx = int(idx_r[0]) if idx_r else 1
                    new_jid = uuid4()
                    await cur.execute(
                        f"""
                        INSERT INTO supply_ingestion_jobs (
                            job_id, batch_id, tenant_id, item_index,
                            original_filename, relative_path, artifact_class, door_kind,
                            upload_lane, declared_byte_size, client_claimed_sha256,
                            hash_verified_by_server, quarantine_blob_uri,
                            status, completed_units, total_units, w3c_traceparent, uploaded_by_oid
                        )
                        VALUES (
                            %s, %s, %s, %s,
                            %s, %s, %s, %s,
                            'H1B_PRESIGNED_BLOB_SAS', %s, %s,
                            FALSE, %s,
                            'RECEIVED_CLAIM_CHECK', 0, 1, %s, %s
                        )
                        RETURNING {_JOB_SUMMARY_COLS}
                        """,
                        (
                            new_jid,
                            batch_uuid,
                            tenant_id,
                            next_idx,
                            sess.original_filename,
                            sess.relative_path,
                            sess.artifact_class,
                            sess.door_kind,
                            sess.declared_byte_size,
                            sess.client_claimed_sha256,
                            quarantine_blob_uri,
                            w3c_traceparent,
                            actor_uuid,
                        ),
                    )
                    job_row = await cur.fetchone()

                assert job_row is not None
                job_summary = _row_to_job_summary(job_row)

                await cur.execute(
                    """
                    UPDATE supply_upload_sessions
                       SET session_status   = 'COMMITTED_ENQUEUED',
                           enqueued_job_id  = %s,
                           committed_at_utc = NOW()
                     WHERE tenant_id = %s AND upload_id = %s
                    """,
                    (UUID(job_summary.job_id), tenant_id, upload_id),
                )
                return job_summary

    async def mark_quarantine_sas_session_rejected(
        self,
        *,
        tenant_id: UUID,
        upload_id: UUID,
        error_code: str,
    ) -> None:
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    UPDATE supply_upload_sessions
                       SET session_status = 'REJECTED_OVERSIZE_OR_HASH'
                     WHERE tenant_id = %s AND upload_id = %s
                    RETURNING batch_id, enqueued_job_id
                    """,
                    (tenant_id, upload_id),
                )
                row = await cur.fetchone()
                if row and row[1] is not None:
                    await cur.execute(
                        """
                        UPDATE supply_ingestion_jobs
                           SET status            = 'REJECTED_CORRUPT_OR_SECURITY',
                               error_detail_json = jsonb_build_object('code', %s::text),
                               progress_seq      = nextval('supply_job_progress_seq'),
                               updated_at_utc    = NOW()
                         WHERE tenant_id = %s AND batch_id = %s AND job_id = %s
                        """,
                        (error_code[:240], tenant_id, row[0], row[1]),
                    )

    async def claim_next_unverified_sas_job(
        self,
        tenant_id: UUID,
        *,
        worker_id: str,
        lease_ttl_seconds: int = 90,
        batch_id_filter: UUID | None = None,
    ) -> SupplyIngestionJobSummary | None:
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    f"""
                    WITH candidate AS (
                        SELECT job_id AS cand_job_id
                          FROM supply_ingestion_jobs
                         WHERE tenant_id = %s
                           AND (%s::uuid IS NULL OR batch_id = %s::uuid)
                           AND hash_verified_by_server = FALSE
                           AND (
                                   status = 'RECEIVED_CLAIM_CHECK'
                                   OR (status = 'AIRLOCK_SANITIZING' AND lease_expires_at < NOW())
                               )
                           AND attempt_count < max_attempts
                         ORDER BY priority DESC, created_at_utc ASC
                         FOR UPDATE SKIP LOCKED
                         LIMIT 1
                    )
                    UPDATE supply_ingestion_jobs j
                       SET status           = 'AIRLOCK_SANITIZING',
                           lease_owner      = %s,
                           lease_token      = j.lease_token + 1,
                           lease_expires_at = NOW() + make_interval(secs => %s),
                           step_started_at  = NOW(),
                           last_progress_at = NOW(),
                           attempt_count    = j.attempt_count + 1,
                           progress_seq     = nextval('supply_job_progress_seq'),
                           updated_at_utc   = NOW()
                      FROM candidate c
                     WHERE j.tenant_id = %s AND j.job_id = c.cand_job_id
                    RETURNING {_JOB_SUMMARY_COLS}
                    """,
                    (
                        tenant_id,
                        batch_id_filter,
                        batch_id_filter,
                        worker_id,
                        max(15, lease_ttl_seconds),
                        tenant_id,
                    ),
                )
                row = await cur.fetchone()
                return _row_to_job_summary(row) if row is not None else None

    async def complete_quarantine_sas_verification(
        self,
        *,
        tenant_id: UUID,
        job_id: UUID,
        lease_token: int,
        verified_sha256_hex: str,
        verified_quarantine_uri: str,
        declared_mime_type: str,
        actor_display: str,
    ) -> tuple[SupplySourceArtifactRecord, SupplyIngestionJobSummary]:
        norm_sha = validate_sha256_hex(verified_sha256_hex)
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT original_filename, relative_path, artifact_class, door_kind,
                           declared_byte_size, uploaded_by_oid, lease_token
                      FROM supply_ingestion_jobs
                     WHERE tenant_id = %s AND job_id = %s
                     FOR UPDATE
                    """,
                    (tenant_id, job_id),
                )
                jmeta = await cur.fetchone()
                if jmeta is None or int(jmeta[6]) != lease_token:
                    raise StaleLeaseFencedError(
                        f"Stale lease_token={lease_token} on supply_ingestion_jobs '{job_id}'."
                    )

                fname = str(jmeta[0])
                rel_path = str(jmeta[1])
                art_cls = SupplyArtifactClass(str(jmeta[2]))
                door_k = SupplyIngestionDoorKind(str(jmeta[3]))
                bsize = int(jmeta[4])
                up_oid = UUID(str(jmeta[5]))
                route = resolve_artifact_pipeline_route(art_cls)
                mime_val = declared_mime_type.strip() or infer_mime_type_from_path(rel_path)
                sanitized_uri = (
                    verified_quarantine_uri
                    if verified_quarantine_uri.startswith("blob://supply-sources-sanitized/")
                    else None
                )

                await cur.execute(
                    f"""
                    INSERT INTO supply_source_artifacts (
                        artifact_id, tenant_id, file_sha256, original_filename, relative_path,
                        declared_mime_type, byte_size, artifact_class, pipeline_target, door_kind,
                        quarantine_blob_uri, sanitized_blob_uri, artifact_status, requires_safety_countersign,
                        uploaded_by_oid, uploaded_by_display
                    )
                    VALUES (
                        %s, %s, %s, %s, %s,
                        %s, %s, %s, %s, %s,
                        %s, %s, 'ARRIVED_STAGED_W2', %s,
                        %s, %s
                    )
                    ON CONFLICT (tenant_id, file_sha256)
                    DO UPDATE SET
                        quarantine_blob_uri = EXCLUDED.quarantine_blob_uri,
                        sanitized_blob_uri  = COALESCE(EXCLUDED.sanitized_blob_uri, supply_source_artifacts.sanitized_blob_uri),
                        updated_at_utc      = NOW()
                    RETURNING {_ARTIFACT_COLS}
                    """,
                    (
                        uuid4(),
                        tenant_id,
                        norm_sha,
                        fname,
                        rel_path,
                        mime_val,
                        bsize,
                        art_cls.value,
                        route.pipeline_target.value,
                        door_k.value,
                        verified_quarantine_uri,
                        sanitized_uri,
                        route.requires_safety_approver_countersign,
                        up_oid,
                        actor_display,
                    ),
                )
                art_row = await cur.fetchone()
                assert art_row is not None
                art_rec = _row_to_artifact(art_row)

                await cur.execute(
                    f"""
                    UPDATE supply_ingestion_jobs
                       SET artifact_id             = %s,
                           verified_file_sha256    = %s,
                           hash_verified_by_server = TRUE,
                           quarantine_blob_uri     = %s,
                           status                  = 'ARRIVED_VERIFIED_W2',
                           lease_expires_at        = NULL,
                           completed_units         = 1,
                           progress_seq            = nextval('supply_job_progress_seq'),
                           updated_at_utc          = NOW()
                     WHERE tenant_id = %s AND job_id = %s AND lease_token = %s
                    RETURNING {_JOB_SUMMARY_COLS}
                    """,
                    (
                        UUID(art_rec.artifact_id),
                        norm_sha,
                        verified_quarantine_uri,
                        tenant_id,
                        job_id,
                        lease_token,
                    ),
                )
                upd_row = await cur.fetchone()
                if upd_row is None:
                    raise StaleLeaseFencedError(f"Lease lost during Stage W2 commit for job '{job_id}'.")
                return art_rec, _row_to_job_summary(upd_row)

    async def quarantine_sas_digest_mismatch(
        self,
        *,
        tenant_id: UUID,
        job_id: UUID,
        lease_token: int,
        error_code: str,
        verified_sha256_hex: str | None = None,
    ) -> SupplyIngestionJobSummary:
        norm_ver = validate_sha256_hex(verified_sha256_hex) if verified_sha256_hex else None
        is_ver_sec = norm_ver is not None
        target_st = (
            SupplyIngestionJobStatus.REJECTED_CORRUPT_OR_SECURITY.value
            if is_ver_sec
            else SupplyIngestionJobStatus.QUARANTINED_HASH_MISMATCH.value
        )
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    f"""
                    UPDATE supply_ingestion_jobs
                       SET status                  = %s,
                           verified_file_sha256    = %s,
                           hash_verified_by_server = %s,
                           lease_expires_at        = NULL,
                           error_detail_json       = jsonb_build_object('code', %s::text),
                           progress_seq            = nextval('supply_job_progress_seq'),
                           updated_at_utc          = NOW()
                     WHERE tenant_id = %s AND job_id = %s AND lease_token = %s
                    RETURNING {_JOB_SUMMARY_COLS}
                    """,
                    (target_st, norm_ver, is_ver_sec, error_code[:240], tenant_id, job_id, lease_token),
                )
                row = await cur.fetchone()
                if row is None:
                    raise StaleLeaseFencedError(
                        f"Stale lease_token={lease_token} while quarantining job '{job_id}'."
                    )
                return _row_to_job_summary(row)

    async def query_supply_batch_progress(
        self,
        tenant_id: UUID,
        *,
        batch_id: UUID,
        since_seq: int = 0,
        if_none_match: str | None = None,
    ) -> SupplyBatchProgressSnapshot | None:
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT batch_id, tenant_id, batch_label, door_kind, batch_release_policy,
                           created_by_display, created_at_utc, ratified_manifest_pin_id
                      FROM supply_upload_batches
                     WHERE tenant_id = %s AND batch_id = %s
                    """,
                    (tenant_id, batch_id),
                )
                b_row = await cur.fetchone()
                if b_row is None:
                    return None

                await cur.execute(
                    """
                    SELECT
                        COUNT(*),
                        COUNT(*) FILTER (WHERE status IN (
                            'AWAITING_CLIENT_UPLOAD', 'RECEIVED_CLAIM_CHECK',
                            'AIRLOCK_SANITIZING', 'EXTRACTING_COORDINATES', 'TRIAGING_AUTHORITY'
                        )),
                        COUNT(*) FILTER (WHERE status = 'AWAITING_CLIENT_UPLOAD'),
                        COUNT(*) FILTER (WHERE status IN ('RECEIVED_CLAIM_CHECK', 'AIRLOCK_SANITIZING')),
                        COUNT(*) FILTER (WHERE status IN ('ARRIVED_VERIFIED_W2', 'TRIAGE_VERIFIED_AWAITING_BATCH_BARRIER')),
                        COUNT(*) FILTER (WHERE status = 'DEDUP_SKIPPED'),
                        COUNT(*) FILTER (WHERE status IN (
                            'QUARANTINED_HASH_MISMATCH', 'REJECTED_CORRUPT_OR_SECURITY', 'DEAD_LETTER_STEWARD_ALERT'
                        )),
                        COUNT(*) FILTER (WHERE status = 'COMMITTED_REGIME_1'),
                        COALESCE(MAX(progress_seq), 0),
                        COUNT(*) FILTER (WHERE status = 'AWAITING_STEWARD_TRIAGE'),
                        COUNT(*) FILTER (WHERE status = 'TRIAGE_VERIFIED_AWAITING_BATCH_BARRIER'),
                        COUNT(*) FILTER (WHERE explicitly_excluded_by_steward = TRUE AND status IN (
                            'QUARANTINED_HASH_MISMATCH', 'REJECTED_CORRUPT_OR_SECURITY', 'DEAD_LETTER_STEWARD_ALERT'
                        ))
                      FROM supply_ingestion_jobs
                     WHERE tenant_id = %s AND batch_id = %s
                    """,
                    (tenant_id, batch_id),
                )
                agg = await cur.fetchone()
                assert agg is not None
                counts = SupplyBatchProgressCounts(
                    total=int(agg[0]),
                    in_flight=int(agg[1]),
                    awaiting_upload=int(agg[2]),
                    received_claim_check=int(agg[3]),
                    arrived_verified_w2=int(agg[4]),
                    dedup_skipped=int(agg[5]),
                    quarantined_or_rejected=int(agg[6]),
                    committed_regime_1=int(agg[7]),
                    awaiting_triage=int(agg[9]),
                    green_staged=int(agg[10]),
                    excluded_by_steward=int(agg[11]),
                )
                cursor_seq = int(agg[8])
                ratified_pin_id = str(b_row[7]) if b_row[7] is not None else None
                weak_etag = compute_supply_batch_weak_etag(str(batch_id), cursor_seq, counts)
                quiescent = counts.in_flight == 0

                if if_none_match and since_seq > 0 and if_none_match.strip() == weak_etag:
                    return SupplyBatchProgressSnapshot(
                        batch_id=str(b_row[0]),
                        tenant_id=str(b_row[1]),
                        batch_label=str(b_row[2]),
                        door_kind=str(b_row[3]),
                        batch_release_policy=str(b_row[4]),
                        created_by_display=str(b_row[5]),
                        created_at_utc=_iso_utc(b_row[6]),
                        cursor_seq=cursor_seq,
                        weak_etag=weak_etag,
                        quiescent=quiescent,
                        not_modified_304=True,
                        counts=counts,
                        changed_jobs=(),
                        ratified_manifest_pin_id=ratified_pin_id,
                    )

                await cur.execute(
                    f"""
                    SELECT {_JOB_SUMMARY_COLS}
                      FROM supply_ingestion_jobs
                     WHERE tenant_id = %s AND batch_id = %s AND progress_seq > %s
                     ORDER BY item_index ASC
                    """,
                    (tenant_id, batch_id, max(0, since_seq)),
                )
                delta_rows = await cur.fetchall()
                return SupplyBatchProgressSnapshot(
                    batch_id=str(b_row[0]),
                    tenant_id=str(b_row[1]),
                    batch_label=str(b_row[2]),
                    door_kind=str(b_row[3]),
                    batch_release_policy=str(b_row[4]),
                    created_by_display=str(b_row[5]),
                    created_at_utc=_iso_utc(b_row[6]),
                    cursor_seq=cursor_seq,
                    weak_etag=weak_etag,
                    quiescent=quiescent,
                    not_modified_304=False,
                    counts=counts,
                    changed_jobs=tuple(_row_to_job_summary(r) for r in delta_rows),
                    ratified_manifest_pin_id=ratified_pin_id,
                )

    async def get_latest_supply_batch_id(self, tenant_id: UUID) -> str | None:
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT batch_id
                      FROM supply_upload_batches
                     WHERE tenant_id = %s
                     ORDER BY created_at_utc DESC
                     LIMIT 1
                    """,
                    (tenant_id,),
                )
                row = await cur.fetchone()
                return str(row[0]) if row is not None else None

    async def get_artifact_by_id(
        self,
        tenant_id: UUID,
        artifact_id: UUID,
    ) -> SupplySourceArtifactRecord | None:
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    f"""
                    SELECT {_ARTIFACT_COLS}
                      FROM supply_source_artifacts
                     WHERE tenant_id = %s
                       AND artifact_id = %s
                       AND artifact_status <> 'PURGED_PRE_EPOCH'
                     LIMIT 1
                    """,
                    (tenant_id, artifact_id),
                )
                row = await cur.fetchone()
                return _row_to_artifact(row) if row is not None else None

    async def list_supply_source_artifacts(
        self,
        tenant_id: UUID,
        *,
        limit: int = 200,
        offset: int = 0,
        search_query: str | None = None,
        status_filter: str | None = None,
        sort: str = "recent",
        folder_filter: str | None = None,
    ) -> tuple[SupplySourceArtifactRecord, ...]:
        clamped_limit = max(1, min(500, limit))
        clamped_offset = max(0, offset)
        norm_q = (search_query or "").strip()
        like_pat = f"%{norm_q}%" if norm_q else None
        norm_status = (status_filter or "ALL").strip().upper()
        norm_folder = (folder_filter or "").strip().strip("/") if folder_filter is not None else None
        sort_whitelist = {
            "recent": "created_at_utc DESC, original_filename ASC",
            "name_asc": "LOWER(original_filename) ASC, created_at_utc DESC",
            "name_desc": "LOWER(original_filename) DESC, created_at_utc DESC",
            "size_desc": "byte_size DESC, original_filename ASC",
            "pages_desc": "COALESCE(page_or_unit_count, 0) DESC, original_filename ASC",
            "folder_asc": "relative_path ASC, original_filename ASC",
        }
        order_clause = sort_whitelist.get((sort or "recent").strip().lower(), sort_whitelist["recent"])
        folder_expr = "CASE WHEN position('/' IN relative_path) > 0 THEN regexp_replace(relative_path, '/[^/]+$', '') ELSE '' END"

        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    f"""
                    SELECT {_ARTIFACT_COLS}
                      FROM supply_source_artifacts
                     WHERE tenant_id = %s
                       AND artifact_status <> 'PURGED_PRE_EPOCH'
                       AND (
                               %s = 'ALL'
                            OR (%s = 'STUDIO_READY' AND active_extractor_version <> 'pending-stage-w4')
                            OR (%s = 'PENDING_OCR' AND active_extractor_version = 'pending-stage-w4')
                            OR (%s = 'CERTS_STANDARDS' AND (artifact_class IN ('QA_STATUTORY_CERT_PDF', 'NORMATIVE_STANDARD_SEED') OR requires_safety_countersign = TRUE))
                       )
                       AND (
                               %s::text IS NULL
                            OR {folder_expr} = %s
                       )
                       AND (
                               %s::text IS NULL
                            OR original_filename ILIKE %s
                            OR relative_path ILIKE %s
                            OR file_sha256 ILIKE %s
                            OR artifact_class ILIKE %s
                       )
                     ORDER BY {order_clause}
                     LIMIT %s OFFSET %s
                    """,
                    (
                        tenant_id,
                        norm_status,
                        norm_status,
                        norm_status,
                        norm_status,
                        norm_folder,
                        norm_folder,
                        like_pat,
                        like_pat,
                        like_pat,
                        like_pat,
                        like_pat,
                        clamped_limit,
                        clamped_offset,
                    ),
                )
                rows = await cur.fetchall()
                return tuple(_row_to_artifact(r) for r in rows)

    async def count_supply_source_artifacts_summary(
        self,
        tenant_id: UUID,
        *,
        search_query: str | None = None,
        status_filter: str | None = None,
        folder_filter: str | None = None,
        include_folders: bool = False,
    ) -> dict[str, Any]:
        norm_q = (search_query or "").strip()
        like_pat = f"%{norm_q}%" if norm_q else None
        norm_status = (status_filter or "ALL").strip().upper()
        norm_folder = (folder_filter or "").strip().strip("/") if folder_filter is not None else None
        folder_expr = "CASE WHEN position('/' IN relative_path) > 0 THEN regexp_replace(relative_path, '/[^/]+$', '') ELSE '' END"

        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    f"""
                    SELECT
                        COUNT(*),
                        COALESCE(SUM(byte_size), 0),
                        COUNT(*) FILTER (
                            WHERE active_extractor_version <> 'pending-stage-w4'
                        ),
                        COUNT(*) FILTER (
                            WHERE active_extractor_version = 'pending-stage-w4'
                        ),
                        COUNT(*) FILTER (
                            WHERE artifact_class IN ('QA_STATUTORY_CERT_PDF', 'NORMATIVE_STANDARD_SEED')
                               OR requires_safety_countersign = TRUE
                        ),
                        COUNT(*) FILTER (
                            WHERE (
                                    %s = 'ALL'
                                 OR (%s = 'STUDIO_READY' AND active_extractor_version <> 'pending-stage-w4')
                                 OR (%s = 'PENDING_OCR' AND active_extractor_version = 'pending-stage-w4')
                                 OR (%s = 'CERTS_STANDARDS' AND (artifact_class IN ('QA_STATUTORY_CERT_PDF', 'NORMATIVE_STANDARD_SEED') OR requires_safety_countersign = TRUE))
                            )
                              AND (
                                    %s::text IS NULL
                                 OR {folder_expr} = %s
                              )
                              AND (
                                    %s::text IS NULL
                                 OR original_filename ILIKE %s
                                 OR relative_path ILIKE %s
                                 OR file_sha256 ILIKE %s
                                 OR artifact_class ILIKE %s
                            )
                        )
                      FROM supply_source_artifacts
                     WHERE tenant_id = %s
                       AND artifact_status <> 'PURGED_PRE_EPOCH'
                    """,
                    (
                        norm_status,
                        norm_status,
                        norm_status,
                        norm_status,
                        norm_folder,
                        norm_folder,
                        like_pat,
                        like_pat,
                        like_pat,
                        like_pat,
                        like_pat,
                        tenant_id,
                    ),
                )
                row = await cur.fetchone()
                folders_out: list[dict[str, Any]] = []
                if include_folders:
                    await cur.execute(
                        f"""
                        SELECT {folder_expr} AS folder_path, COUNT(*)
                          FROM supply_source_artifacts
                         WHERE tenant_id = %s
                           AND artifact_status <> 'PURGED_PRE_EPOCH'
                         GROUP BY 1
                         ORDER BY 1 ASC
                        """,
                        (tenant_id,),
                    )
                    folders_out = [
                        {"folder_path": str(fr[0]), "count": int(fr[1])} for fr in await cur.fetchall()
                    ]
                if row is None:
                    res: dict[str, Any] = {
                        "total_count": 0,
                        "total_bytes": 0,
                        "studio_ready_count": 0,
                        "pending_ocr_count": 0,
                        "certs_standards_count": 0,
                        "filtered_count": 0,
                    }
                    if include_folders:
                        res["folders"] = folders_out
                    return res
                res = {
                    "total_count": int(row[0]),
                    "total_bytes": int(row[1]),
                    "studio_ready_count": int(row[2]),
                    "pending_ocr_count": int(row[3]),
                    "certs_standards_count": int(row[4]),
                    "filtered_count": int(row[5]),
                }
                if include_folders:
                    res["folders"] = folders_out
                return res

    async def count_queued_triaging_jobs(self, tenant_id: UUID) -> int:
        """Counts jobs currently in `TRIAGING_AUTHORITY` status under tenant RLS."""
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT COUNT(*)
                      FROM supply_ingestion_jobs
                     WHERE tenant_id = %s
                       AND status = 'TRIAGING_AUTHORITY'
                    """,
                    (tenant_id,),
                )
                row_cnt = await cur.fetchone()
                return int(row_cnt[0]) if row_cnt else 0


PostgresCatalogIngestionRepositoryAdapter.record_h1a_verified_arrival = PostgresCatalogIngestionRepositoryAdapter.record_inline_verified_arrival  # type: ignore[attr-defined]
PostgresCatalogIngestionRepositoryAdapter.create_h1b_sas_session = PostgresCatalogIngestionRepositoryAdapter.create_quarantine_sas_session  # type: ignore[attr-defined]
PostgresCatalogIngestionRepositoryAdapter.commit_h1b_sas_session_enqueued = PostgresCatalogIngestionRepositoryAdapter.commit_quarantine_sas_session_enqueued  # type: ignore[attr-defined]
PostgresCatalogIngestionRepositoryAdapter.mark_h1b_sas_session_rejected = PostgresCatalogIngestionRepositoryAdapter.mark_quarantine_sas_session_rejected  # type: ignore[attr-defined]
PostgresCatalogIngestionRepositoryAdapter.complete_stage_w2_sas_verification = PostgresCatalogIngestionRepositoryAdapter.complete_quarantine_sas_verification  # type: ignore[attr-defined]
PostgresCatalogIngestionRepositoryAdapter.quarantine_stage_w2_sas_mismatch = PostgresCatalogIngestionRepositoryAdapter.quarantine_sas_digest_mismatch  # type: ignore[attr-defined]
PostgresSupplyIntakeRepositoryAdapter = PostgresCatalogIngestionRepositoryAdapter

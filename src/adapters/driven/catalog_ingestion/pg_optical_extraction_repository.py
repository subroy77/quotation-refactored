"""PostgreSQL 16 & In-Memory Two-Tier Page Cache, `N = 5` Fenced Checkpoint & Studio Read Adapter (`Q-S1P-02, 08, 09`).

Coordinates (`RULE-03`):
- [Row 1: System of Record + Row 3: System of State & Flow + Row 5: System of Compliance x Col 1: Native PostgreSQL 16 (`005`)]
- Is It a Sidecar?: NO (`0` sidecar containers; executes inside `tenant_scoped_tx` under `NOBYPASSRLS`, paired with
  `< 1 ms` `InMemorySupplyOpticalRepositoryFake` for `Phase 3A` fitness tests & Stage-1 memory mode).
"""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta, timezone
import json
from typing import Any
from uuid import UUID, uuid5, NAMESPACE_URL

from src.adapters.driven.db.pg_pool import require_pg_pool, tenant_scoped_read_tx, tenant_scoped_tx
from src.adapters.driven.catalog_ingestion.optical_policy_loader import (
    get_neutral_stratum_alpha_optical_policy,
    hydrate_optical_policy_from_sql_rows,
)
from src.core.contexts.platform_operations.fenced_job_lease_policy import StaleLeaseFencedError
from src.core.contexts.platform_operations.finops_calculator import format_micro_inr_as_rupees
from src.core.contexts.catalog_stewardship.ingestion.spatial_anchors import (
    PageExtractionCacheSummary,
    PdfAnchorKind,
    PdfSpatialAnchorRecord,
    TableArchetypeHint,
    TableFacetTag,
)
from src.core.shared_kernel.spatial import (
    NormalizedBBoxBps,
)
from src.core.contexts.catalog_stewardship.ingestion.optical_metrology_policy import SupplyOpticalPolicyProfile
from src.core.contexts.catalog_stewardship.ingestion.upload_contracts import ReExtractMode, SupplyIngestionJobStatus
from src.core.ports.driven.optical_extraction_ports import (
    ArtifactOpticalStudioManifest,
    CachedPageLookupHit,
    ClaimedOpticalExtractionJob,
    PersistedUnitCheckpointInput,
    SinglePageOpticalAnchorsSnapshot,
    OpticalExtractionRepositoryPort,
)

class PostgresOpticalExtractionRepositoryAdapter(OpticalExtractionRepositoryPort):
    """Production PostgreSQL 16 Two-Tier `unit_sha256` Cache, Anchor Cloner & `N = 5` Fenced Checkpointer."""

    def __init__(self, pool: Any) -> None:
        self._pool = require_pg_pool(pool, owner="PostgresOpticalExtractionRepositoryAdapter")
        self._last_wal_lsn: str | None = None

    async def _record_post_dml_wal_lsn(self, cur: Any) -> str | None:
        await cur.execute("SELECT public.supply_post_dml_wal_lsn()")
        row = await cur.fetchone()
        lsn = str(row[0]).strip().upper() if row and row[0] is not None and str(row[0]).strip() else None
        self._last_wal_lsn = lsn
        return lsn

    def invalidate_policy_cache(self, tenant_id: UUID | None = None) -> None:
        _ = tenant_id

    async def get_active_optical_policy(
        self,
        tenant_id: UUID,
    ) -> SupplyOpticalPolicyProfile:
        """Hydrates the active tenant `SupplyOpticalPolicyProfile` from PG16 `051` RLS policy tables (`0` pod cache, `0` disk fallback)."""
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute("SELECT to_regclass('public.supply_optical_policy_profiles')")
                reg_row = await cur.fetchone()
                if not reg_row or reg_row[0] is None:
                    return get_neutral_stratum_alpha_optical_policy()  # the class has no defaults

                await cur.execute(
                    """
                    SELECT
                        policy_version,
                        batch_cap_micro_inr, subbatch_pages_count, lease_ttl_seconds,
                        cli_instant_drain_max_jobs, cli_instant_drain_max_rounds, studio_eager_sidecar_hydrate_max_pages,
                        standard_raster_dpi, skew_poly_threshold_bps, span_angle_poly_threshold_cdeg, default_roi_padding_bps,
                        numeric_effective_dpi_amber_floor, amber_conflict_conf_cap_bps, word_conf_high_floor_bps,
                        min_non_ws_chars_signal1, gibberish_threshold_bps, latin_ext_threshold_bps, min_ascii_vowel_bps,
                        max_safe_consonant_run, line_min_alpha_for_vowel_check, hybrid_line_bad_ratio_bps, hybrid_line_min_vowel_bps,
                        vector_grid_snap_tol_bps, ray_angle_cluster_cdeg, ray_perp_tol_bps, ray_short_syllable_gap_bps,
                        band_perp_merge_tol_bps, table_caption_max_gap_bps, borderless_kv_min_rows,
                        spanning_banner_min_width_bps, column_band_width_bps,
                        default_table_conf_bps, default_kv_conf_bps, default_prose_conf_bps, default_callout_conf_bps
                      FROM supply_optical_policy_profiles
                     WHERE tenant_id = %s
                       AND is_active = TRUE
                     ORDER BY policy_version DESC
                     LIMIT 1
                    """,
                    (tenant_id,),
                )
                prof_row = await cur.fetchone()
                if prof_row is None:
                    return get_neutral_stratum_alpha_optical_policy()  # the class has no defaults

                pol_ver = int(prof_row[0])
                await cur.execute(
                    """
                    SELECT rule_category, rule_key, rule_value
                      FROM supply_optical_lexical_rules
                     WHERE tenant_id = %s
                       AND policy_version = %s
                       AND is_enabled = TRUE
                     ORDER BY sort_order ASC, rule_key ASC
                    """,
                    (tenant_id, pol_ver),
                )
                lex_rows = await cur.fetchall()

        return hydrate_optical_policy_from_sql_rows(
            prof_row,
            lex_rows,
            fallback_base=get_neutral_stratum_alpha_optical_policy(),
        )

    async def enqueue_optical_extraction(
        self,
        *,
        tenant_id: UUID,
        batch_id: UUID | None = None,
        artifact_id: UUID | None = None,
        reextract_mode: ReExtractMode = ReExtractMode.NONE_SKIP_DUPLICATE,
        wake_keda_background: bool = False,
        only_below_algo_rev: int | None = None,
    ) -> int:
        """Marks target PDF ingestion jobs `EXTRACTING_COORDINATES`.

        - `wake_keda_background=False` (`inline drain`): sets `lease_expires_at = NULL` so `050` KEDA stays `0`.
        - `wake_keda_background=True` (`background KEDA Job`): sets `lease_expires_at = NOW() - 1s` so `050` wakes KEDA.
        - `only_below_algo_rev`: when `> 0`, enqueues only PDFs still `pending-stage-w4` or having any active page
          with `normalizer_algo_rev < only_below_algo_rev` (`idempotent ₹0 server-wide upgrade`).
        """
        below_rev_val = int(only_below_algo_rev) if (only_below_algo_rev is not None and only_below_algo_rev > 0) else 0
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                # Pick latest verified job per target PDF artifact (including DEDUP_SKIPPED jobs whose artifact is still
                # `pending-stage-w4` or when explicit `reextract_mode != NONE_SKIP_DUPLICATE` / `artifact_id` is passed).
                force_reextract = (reextract_mode != ReExtractMode.NONE_SKIP_DUPLICATE) or (artifact_id is not None)
                await cur.execute(
                    """
                    WITH latest_job_per_artifact AS (
                        SELECT DISTINCT ON (j.artifact_id)
                               j.job_id,
                               a.active_extractor_version
                          FROM supply_ingestion_jobs j
                          JOIN supply_source_artifacts a
                            ON a.tenant_id = j.tenant_id
                           AND a.artifact_id = j.artifact_id
                         WHERE j.tenant_id = %s
                           AND (%s::uuid IS NULL OR j.batch_id = %s::uuid)
                           AND (%s::uuid IS NULL OR j.artifact_id = %s::uuid)
                           AND a.artifact_status <> 'PURGED_PRE_EPOCH'
                           AND j.hash_verified_by_server = TRUE
                           AND j.status IN ('ARRIVED_VERIFIED_W2', 'DEDUP_SKIPPED', 'AWAITING_STEWARD_TRIAGE')
                           AND (%s::boolean = TRUE OR a.active_extractor_version = 'pending-stage-w4')
                           AND (
                               %s::int <= 0
                               OR a.active_extractor_version = 'pending-stage-w4'
                               OR NOT EXISTS (
                                   SELECT 1
                                     FROM supply_artifact_unit_refs r0
                                    WHERE r0.tenant_id = a.tenant_id
                                      AND r0.artifact_id = a.artifact_id
                                      AND r0.extraction_gen = a.active_extraction_gen
                                      AND r0.is_active_ref = TRUE
                               )
                               OR EXISTS (
                                   SELECT 1
                                     FROM supply_artifact_unit_refs r
                                     JOIN supply_page_extraction_cache c
                                       ON c.tenant_id = r.tenant_id
                                      AND c.unit_sha256 = r.unit_sha256
                                    WHERE r.tenant_id = a.tenant_id
                                      AND r.artifact_id = a.artifact_id
                                      AND r.extraction_gen = a.active_extraction_gen
                                      AND r.is_active_ref = TRUE
                                      AND c.extractor_version = a.active_extractor_version
                                      AND COALESCE((c.structural_digest_json->>'normalizer_algo_rev')::int, 1) < %s::int
                               )
                           )
                         ORDER BY j.artifact_id, j.created_at_utc DESC
                    )
                    UPDATE supply_ingestion_jobs target
                       SET status           = 'EXTRACTING_COORDINATES',
                           reextract_mode   = %s,
                           lease_owner      = NULL,
                           lease_expires_at = CASE WHEN %s::boolean THEN NOW() - interval '1 second' ELSE NULL END,
                           attempt_count    = 0,
                           completed_units  = 0,
                           error_detail_json = '{}'::jsonb,
                           progress_seq     = nextval('supply_job_progress_seq'),
                           updated_at_utc   = NOW()
                      FROM latest_job_per_artifact cand
                     WHERE target.tenant_id = %s
                       AND target.job_id = cand.job_id
                    RETURNING target.job_id
                    """,
                    (
                        tenant_id,
                        batch_id,
                        batch_id,
                        artifact_id,
                        artifact_id,
                        force_reextract,
                        below_rev_val,
                        below_rev_val,
                        reextract_mode.value,
                        wake_keda_background,
                        tenant_id,
                    ),
                )
                rows = await cur.fetchall()
                return len(rows)

    async def claim_next_optical_job(
        self,
        tenant_id: UUID,
        *,
        worker_id: str,
        lease_ttl_seconds: int = 90,
        batch_id_filter: UUID | None = None,
        artifact_id_filter: UUID | None = None,
    ) -> ClaimedOpticalExtractionJob | None:
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    WITH candidate AS (
                        SELECT j.job_id
                          FROM supply_ingestion_jobs j
                         WHERE j.tenant_id = %s
                           AND (%s::uuid IS NULL OR j.batch_id = %s::uuid)
                           AND (%s::uuid IS NULL OR j.artifact_id = %s::uuid)
                           AND j.status = 'EXTRACTING_COORDINATES'
                           AND (j.lease_expires_at IS NULL OR j.lease_expires_at < NOW())
                           AND j.attempt_count < j.max_attempts
                         ORDER BY j.priority DESC, j.created_at_utc ASC
                         FOR UPDATE SKIP LOCKED
                         LIMIT 1
                    )
                    UPDATE supply_ingestion_jobs j
                       SET lease_owner      = %s,
                           lease_token      = j.lease_token + 1,
                           lease_expires_at = NOW() + make_interval(secs => %s),
                           step_started_at  = NOW(),
                           last_progress_at = NOW(),
                           attempt_count    = j.attempt_count + 1,
                           progress_seq     = nextval('supply_job_progress_seq'),
                           updated_at_utc   = NOW()
                      FROM candidate c,
                           supply_source_artifacts a
                     WHERE j.tenant_id = %s
                       AND j.job_id = c.job_id
                       AND a.tenant_id = j.tenant_id
                       AND a.artifact_id = j.artifact_id
                    RETURNING
                        j.job_id, j.batch_id, j.tenant_id, j.artifact_id,
                        a.original_filename, a.relative_path, a.artifact_class,
                        trim(a.file_sha256), COALESCE(a.sanitized_blob_uri, a.quarantine_blob_uri),
                        a.active_extraction_gen, j.reextract_mode,
                        j.lease_token, j.completed_units, j.total_units, j.w3c_traceparent
                    """,
                    (
                        tenant_id,
                        batch_id_filter,
                        batch_id_filter,
                        artifact_id_filter,
                        artifact_id_filter,
                        worker_id,
                        max(15, lease_ttl_seconds),
                        tenant_id,
                    ),
                )
                row = await cur.fetchone()
                if row is None or not row[8]:
                    return None
                re_mode = ReExtractMode(str(row[10]))
                next_gen = (
                    int(row[9]) + 1
                    if re_mode == ReExtractMode.UPGRADE_ENGINE_DELIBERATE
                    else int(row[9])
                )
                return ClaimedOpticalExtractionJob(
                    job_id=str(row[0]),
                    batch_id=str(row[1]),
                    tenant_id=str(row[2]),
                    artifact_id=str(row[3]),
                    original_filename=str(row[4]),
                    relative_path=str(row[5]),
                    artifact_class=str(row[6]),
                    file_sha256=str(row[7]).lower(),
                    source_blob_uri=str(row[8]),
                    extraction_gen=next_gen,
                    reextract_mode=re_mode,
                    lease_token=int(row[11]),
                    completed_units=int(row[12]),
                    total_units=int(row[13]),
                    w3c_traceparent=str(row[14]),
                )

    async def lookup_cached_units(
        self,
        tenant_id: UUID,
        *,
        engine_fingerprint: str,
        unit_hashes: tuple[str, ...],
    ) -> dict[str, tuple[CachedPageLookupHit, ...]]:
        if not unit_hashes:
            return {}
        uniq = sorted({h.strip().lower() for h in unit_hashes if h.strip()})
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT trim(unit_sha256), engine_fingerprint, normalizer_version,
                           extractor_version, png_blob_uri, raw_engine_blob_uri,
                           anchors_blob_uri, structural_digest_json::text,
                           anchor_count, optical_conf_bps
                      FROM supply_page_extraction_cache
                     WHERE tenant_id = %s
                       AND engine_fingerprint = %s
                       AND unit_sha256 = ANY(%s::char(64)[])
                     ORDER BY normalizer_version DESC
                    """,
                    (tenant_id, engine_fingerprint, uniq),
                )
                rows = await cur.fetchall()
                grouped: dict[str, list[CachedPageLookupHit]] = {}
                for r in rows:
                    sha_k = str(r[0]).lower()
                    grouped.setdefault(sha_k, []).append(
                        CachedPageLookupHit(
                            unit_sha256=sha_k,
                            engine_fingerprint=str(r[1]),
                            normalizer_version=int(r[2]),
                            extractor_version=str(r[3]),
                            png_blob_uri=str(r[4]) if r[4] else None,
                            raw_engine_blob_uri=str(r[5]),
                            anchors_blob_uri=str(r[6]),
                            structural_digest_json=str(r[7]),
                            anchor_count=int(r[8]),
                            optical_conf_bps=int(r[9]),
                        )
                    )
                return {k: tuple(v) for k, v in grouped.items()}

    async def checkpoint_optical_subbatch(
        self,
        *,
        tenant_id: UUID,
        job_id: UUID,
        artifact_id: UUID,
        extraction_gen: int,
        lease_token: int,
        lease_ttl_seconds: int,
        completed_units: int,
        total_units: int,
        units: tuple[PersistedUnitCheckpointInput, ...],
    ) -> None:
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT lease_token
                      FROM supply_ingestion_jobs
                     WHERE tenant_id = %s AND job_id = %s
                     FOR UPDATE
                    """,
                    (tenant_id, job_id),
                )
                jrow = await cur.fetchone()
                if jrow is None or int(jrow[0]) != lease_token:
                    raise StaleLeaseFencedError(
                        f"Stale lease_token={lease_token} while checkpointing Stage W4 job '{job_id}'."
                    )

                for u in units:
                    await cur.execute(
                        """
                        INSERT INTO supply_page_extraction_cache (
                            tenant_id, unit_sha256, engine_fingerprint, normalizer_version,
                            unit_kind, png_blob_uri, raw_engine_blob_uri, anchors_blob_uri,
                            structural_digest_json, anchor_count, optical_conf_bps
                        )
                        VALUES (
                            %s, %s, %s, %s,
                            'PDF_PAGE_300DPI', %s, %s, %s,
                            %s::jsonb, %s, %s
                        )
                        ON CONFLICT (tenant_id, unit_sha256, engine_fingerprint, normalizer_version)
                        DO UPDATE SET
                            png_blob_uri           = COALESCE(EXCLUDED.png_blob_uri, supply_page_extraction_cache.png_blob_uri),
                            anchors_blob_uri       = EXCLUDED.anchors_blob_uri,
                            structural_digest_json = EXCLUDED.structural_digest_json,
                            anchor_count           = EXCLUDED.anchor_count,
                            optical_conf_bps       = EXCLUDED.optical_conf_bps
                        """,
                        (
                            tenant_id,
                            u.unit_sha256,
                            u.engine_fingerprint,
                            u.normalizer_version,
                            u.png_blob_uri,
                            u.raw_engine_blob_uri,
                            u.anchors_blob_uri,
                            u.structural_digest_json,
                            len(u.anchors),
                            u.optical_conf_bps,
                        ),
                    )

                    await cur.execute(
                        """
                        INSERT INTO supply_artifact_unit_refs (
                            tenant_id, artifact_id, extraction_gen, unit_index,
                            unit_sha256, is_active_ref, optical_signal_flags_json
                        )
                        VALUES (%s, %s, %s, %s, %s, TRUE, %s::jsonb)
                        ON CONFLICT (tenant_id, artifact_id, extraction_gen, unit_index)
                        DO UPDATE SET
                            unit_sha256               = EXCLUDED.unit_sha256,
                            is_active_ref             = TRUE,
                            optical_signal_flags_json = EXCLUDED.optical_signal_flags_json
                        """,
                        (
                            tenant_id,
                            artifact_id,
                            extraction_gen,
                            u.unit_index,
                            u.unit_sha256,
                            u.optical_signal_flags_json,
                        ),
                    )

                    if u.anchors:
                        anchor_rows: list[tuple[Any, ...]] = []
                        for a_rec, c_json in zip(u.anchors, u.inline_coord_payloads_json, strict=True):
                            det_uuid = uuid5(
                                NAMESPACE_URL,
                                f"pg-anchor:{tenant_id}:{artifact_id}:{extraction_gen}:{u.unit_index}:{a_rec.block_lexorank}",
                            )
                            anchor_rows.append(
                                (
                                    det_uuid,
                                    tenant_id,
                                    artifact_id,
                                    extraction_gen,
                                    u.unit_index,
                                    u.unit_sha256,
                                    a_rec.block_lexorank,
                                    a_rec.anchor_kind.value,
                                    a_rec.bbox_bps.x0_bps,
                                    a_rec.bbox_bps.y0_bps,
                                    a_rec.bbox_bps.x1_bps,
                                    a_rec.bbox_bps.y1_bps,
                                    a_rec.optical_conf_bps,
                                    c_json,
                                )
                            )
                        await cur.executemany(
                            """
                            INSERT INTO supply_coordinate_anchors (
                                anchor_id, tenant_id, artifact_id, extraction_gen,
                                unit_index, unit_sha256, block_lexorank, anchor_kind,
                                x0_bps, y0_bps, x1_bps, y1_bps, optical_conf_bps, coord_payload,
                                is_active_anchor
                            )
                            VALUES (
                                %s, %s, %s, %s,
                                %s, %s, %s, %s,
                                %s, %s, %s, %s, %s, %s::jsonb,
                                TRUE
                            )
                            ON CONFLICT (tenant_id, artifact_id, extraction_gen, unit_index, block_lexorank)
                            DO UPDATE SET
                                unit_sha256      = EXCLUDED.unit_sha256,
                                anchor_kind      = EXCLUDED.anchor_kind,
                                x0_bps           = EXCLUDED.x0_bps,
                                y0_bps           = EXCLUDED.y0_bps,
                                x1_bps           = EXCLUDED.x1_bps,
                                y1_bps           = EXCLUDED.y1_bps,
                                optical_conf_bps = EXCLUDED.optical_conf_bps,
                                coord_payload    = EXCLUDED.coord_payload,
                                is_active_anchor = TRUE
                            """,
                            anchor_rows,
                        )
                        last_lexo = u.anchors[-1].block_lexorank
                        await cur.execute(
                            """
                            UPDATE supply_coordinate_anchors
                               SET is_active_anchor = FALSE
                             WHERE tenant_id = %s
                               AND artifact_id = %s
                               AND extraction_gen = %s
                               AND unit_index = %s
                               AND block_lexorank > %s
                               AND is_active_anchor = TRUE
                            """,
                            (tenant_id, artifact_id, extraction_gen, u.unit_index, last_lexo),
                        )
                    else:
                        await cur.execute(
                            """
                            UPDATE supply_coordinate_anchors
                               SET is_active_anchor = FALSE
                             WHERE tenant_id = %s
                               AND artifact_id = %s
                               AND extraction_gen = %s
                               AND unit_index = %s
                               AND is_active_anchor = TRUE
                            """,
                            (tenant_id, artifact_id, extraction_gen, u.unit_index),
                        )

                await cur.execute(
                    """
                    UPDATE supply_ingestion_jobs
                       SET lease_expires_at = NOW() + make_interval(secs => %s),
                           last_progress_at = NOW(),
                           completed_units  = %s,
                           total_units      = %s,
                           progress_seq     = nextval('supply_job_progress_seq'),
                           updated_at_utc   = NOW()
                     WHERE tenant_id = %s AND job_id = %s AND lease_token = %s
                    """,
                    (
                        max(15, lease_ttl_seconds),
                        completed_units,
                        max(1, total_units),
                        tenant_id,
                        job_id,
                        lease_token,
                    ),
                )

    async def complete_optical_job_quiescent(
        self,
        *,
        tenant_id: UUID,
        job_id: UUID,
        artifact_id: UUID,
        extraction_gen: int,
        lease_token: int,
        page_count: int,
        extractor_version: str,
    ) -> None:
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    UPDATE supply_ingestion_jobs
                       SET status           = 'ARRIVED_VERIFIED_W2',
                           lease_expires_at = NULL,
                           completed_units  = %s,
                           total_units      = %s,
                           progress_seq     = nextval('supply_job_progress_seq'),
                           updated_at_utc   = NOW()
                     WHERE tenant_id = %s AND job_id = %s AND lease_token = %s
                    RETURNING job_id
                    """,
                    (max(1, page_count), max(1, page_count), tenant_id, job_id, lease_token),
                )
                j_upd = await cur.fetchone()
                if j_upd is None:
                    raise StaleLeaseFencedError(f"Lease lost completing Stage W4 job '{job_id}'.")

                await cur.execute(
                    """
                    UPDATE supply_source_artifacts
                       SET page_or_unit_count       = %s,
                           active_extraction_gen    = %s,
                           active_extractor_version = %s,
                           updated_at_utc           = NOW()
                     WHERE tenant_id = %s AND artifact_id = %s
                    """,
                    (max(1, page_count), extraction_gen, extractor_version, tenant_id, artifact_id),
                )

    async def halt_optical_job_deterministic(
        self,
        *,
        tenant_id: UUID,
        job_id: UUID,
        lease_token: int,
        target_status: str,
        error_code: str,
    ) -> None:
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    UPDATE supply_ingestion_jobs
                       SET status            = %s,
                           lease_expires_at  = NULL,
                           attempt_count     = max_attempts,
                           error_detail_json = jsonb_build_object('code', %s::text),
                           progress_seq      = nextval('supply_job_progress_seq'),
                           updated_at_utc    = NOW()
                     WHERE tenant_id = %s AND job_id = %s AND lease_token = %s
                    RETURNING job_id
                    """,
                    (target_status, error_code[:240], tenant_id, job_id, lease_token),
                )
                if await cur.fetchone() is None:
                    raise StaleLeaseFencedError(f"Stale lease_token={lease_token} halting job '{job_id}'.")

    async def record_ephemeral_unlocked_derivative(
        self,
        *,
        tenant_id: UUID,
        artifact_id: UUID,
        sanitized_blob_uri: str,
        page_count: int,
    ) -> int:
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    UPDATE supply_source_artifacts
                       SET sanitized_blob_uri = %s,
                           page_or_unit_count = %s,
                           updated_at_utc     = NOW()
                     WHERE tenant_id = %s AND artifact_id = %s
                    """,
                    (sanitized_blob_uri, max(1, page_count), tenant_id, artifact_id),
                )
                await cur.execute(
                    """
                    UPDATE supply_ingestion_jobs
                       SET status            = 'EXTRACTING_COORDINATES',
                           lease_expires_at  = NULL,
                           attempt_count     = 0,
                           completed_units   = 0,
                           total_units       = %s,
                           error_detail_json = '{"code":"EPHEMERAL_PASSPHRASE_UNLOCKED"}'::jsonb,
                           progress_seq      = nextval('supply_job_progress_seq'),
                           updated_at_utc    = NOW()
                     WHERE tenant_id = %s AND artifact_id = %s
                    RETURNING job_id
                    """,
                    (max(1, page_count), tenant_id, artifact_id),
                )
                return len(await cur.fetchall())

    async def get_cached_page_png_uri(
        self,
        tenant_id: UUID,
        *,
        unit_sha256: str,
    ) -> str | None:
        norm_sha = unit_sha256.strip().lower()
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT png_blob_uri
                      FROM supply_page_extraction_cache
                     WHERE tenant_id = %s
                       AND unit_sha256 = %s
                       AND png_blob_uri IS NOT NULL
                     ORDER BY normalizer_version DESC
                     LIMIT 1
                    """,
                    (tenant_id, norm_sha),
                )
                row = await cur.fetchone()
                return str(row[0]) if row and row[0] else None

    async def get_artifact_optical_manifest(
        self,
        tenant_id: UUID,
        *,
        artifact_id: UUID,
        focus_page_only: int | None = None,
    ) -> ArtifactOpticalStudioManifest | None:
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT artifact_id, original_filename, trim(file_sha256), artifact_status,
                           active_extraction_gen, active_extractor_version, COALESCE(page_or_unit_count, 0)
                      FROM supply_source_artifacts
                     WHERE tenant_id = %s AND artifact_id = %s
                    """,
                    (tenant_id, artifact_id),
                )
                art_row = await cur.fetchone()
                if art_row is None:
                    return None

                active_gen = int(art_row[4])
                active_ext_ver = str(art_row[5])

                await cur.execute(
                    """
                    SELECT DISTINCT ON (r.unit_index)
                           r.unit_index, trim(r.unit_sha256), r.optical_signal_flags_json,
                           c.engine_fingerprint, c.normalizer_version, c.extractor_version,
                           c.png_blob_uri, c.raw_engine_blob_uri, c.anchors_blob_uri,
                           c.structural_digest_json, c.anchor_count, c.optical_conf_bps
                      FROM supply_artifact_unit_refs r
                      JOIN supply_page_extraction_cache c
                        ON c.tenant_id = r.tenant_id
                       AND c.unit_sha256 = r.unit_sha256
                     WHERE r.tenant_id = %s
                       AND r.artifact_id = %s
                       AND r.extraction_gen = %s
                       AND r.is_active_ref = TRUE
                     ORDER BY r.unit_index ASC,
                              (c.extractor_version = %s) DESC,
                              c.normalizer_version DESC
                    """,
                    (tenant_id, artifact_id, active_gen, active_ext_ver),
                )
                unit_rows = await cur.fetchall()

                if focus_page_only is not None:
                    target_unit = max(1, int(focus_page_only))
                    await cur.execute(
                        """
                        SELECT anchor_id, unit_index, block_lexorank, anchor_kind,
                               COALESCE(x0_bps, 0), COALESCE(y0_bps, 0),
                               COALESCE(x1_bps, 10000), COALESCE(y1_bps, 10000),
                               optical_conf_bps, coord_payload
                          FROM supply_coordinate_anchors
                         WHERE tenant_id = %s
                           AND artifact_id = %s
                           AND extraction_gen = %s
                           AND unit_index = %s
                           AND is_active_anchor = TRUE
                         ORDER BY block_lexorank ASC
                        """,
                        (tenant_id, artifact_id, active_gen, target_unit),
                    )
                else:
                    await cur.execute(
                        """
                        SELECT anchor_id, unit_index, block_lexorank, anchor_kind,
                               COALESCE(x0_bps, 0), COALESCE(y0_bps, 0),
                               COALESCE(x1_bps, 10000), COALESCE(y1_bps, 10000),
                               optical_conf_bps, coord_payload
                          FROM supply_coordinate_anchors
                         WHERE tenant_id = %s
                           AND artifact_id = %s
                           AND extraction_gen = %s
                           AND is_active_anchor = TRUE
                         ORDER BY unit_index ASC, block_lexorank ASC
                        """,
                        (tenant_id, artifact_id, active_gen),
                    )
                anchor_rows = await cur.fetchall()

                await cur.execute(
                    """
                    SELECT
                        COALESCE(SUM(ocr_pages_count) FILTER (WHERE cache_disposition = 'BILLED_CLOUD_CALL'), 0),
                        COALESCE(SUM(ocr_pages_count) FILTER (WHERE cache_disposition = 'CACHE_HIT_AVOIDED'), 0),
                        COALESCE(SUM(billed_cost_micro_inr), 0),
                        COALESCE(SUM(avoided_cost_micro_inr), 0)
                      FROM finops_usage_ledger
                     WHERE tenant_id = %s
                       AND supply_artifact_id = %s
                    """,
                    (tenant_id, artifact_id),
                )
                fin_row = await cur.fetchone()

        billed_pages = int(fin_row[0]) if fin_row else 0
        avoided_pages = int(fin_row[1]) if fin_row else 0
        billed_micro = int(fin_row[2]) if fin_row else 0
        avoided_micro = int(fin_row[3]) if fin_row else 0

        pages_list: list[PageExtractionCacheSummary] = []
        for ur in unit_rows:
            sig_dict = ur[2] if isinstance(ur[2], dict) else json.loads(str(ur[2] or "{}"))
            dig_dict = ur[9] if isinstance(ur[9], dict) else json.loads(str(ur[9] or "{}"))
            pages_list.append(
                PageExtractionCacheSummary(
                    unit_index=int(ur[0]),
                    unit_sha256=str(ur[1]),
                    engine_fingerprint=str(ur[3]),
                    normalizer_version=int(ur[4]),
                    extractor_version=str(ur[5]),
                    png_blob_uri=str(ur[6] or ""),
                    raw_engine_blob_uri=str(ur[7]),
                    anchors_blob_uri=str(ur[8]),
                    width_px=int(sig_dict.get("width_px", 2480)),
                    height_px=int(sig_dict.get("height_px", 3508)),
                    effective_dpi=int(sig_dict.get("effective_dpi", dig_dict.get("effective_dpi", 300))),
                    content_angle_cdeg=int(dig_dict.get("content_angle_cdeg", 0)),
                    text_layer_corrupt=bool(sig_dict.get("text_layer_corrupt", False)),
                    gibberish_ratio_bps=int(sig_dict.get("gibberish_ratio_bps", 0)),
                    triggered_signals=tuple(str(s) for s in sig_dict.get("triggered_signals", [])),
                    optical_conf_bps=int(ur[11]),
                    anchor_count=int(ur[10]),
                    cache_disposition=str(sig_dict.get("cache_disposition", "BILLED_CLOUD_CALL")),
                    status_watermarks=tuple(str(w) for w in dig_dict.get("status_watermarks", [])),
                    normalizer_algo_rev=int(dig_dict.get("normalizer_algo_rev", 1)),
                    word_coverage_bps=int(dig_dict.get("word_coverage_bps", 10_000)),
                )
            )

        anchors_by_page: dict[int, list[PdfSpatialAnchorRecord]] = {}
        for ar in anchor_rows:
            u_idx = int(ar[1])
            cp = ar[9] if isinstance(ar[9], dict) else json.loads(str(ar[9] or "{}"))
            raw_poly = cp.get("poly8_bps")
            poly_t = (
                tuple(int(v) for v in raw_poly)
                if isinstance(raw_poly, list) and len(raw_poly) == 8
                else None
            )
            arch_raw = cp.get("table_archetype_hint")
            arch_enum = TableArchetypeHint(str(arch_raw)) if arch_raw else None
            facets_t = tuple(TableFacetTag(str(f)) for f in cp.get("table_facets", []) if f)
            anchors_by_page.setdefault(u_idx, []).append(
                PdfSpatialAnchorRecord(
                    anchor_id=str(ar[0]),
                    block_lexorank=str(ar[2]),
                    anchor_kind=PdfAnchorKind(str(ar[3])),
                    bbox_bps=NormalizedBBoxBps(
                        x0_bps=int(ar[4]),
                        y0_bps=int(ar[5]),
                        x1_bps=int(ar[6]),
                        y1_bps=int(ar[7]),
                        poly8_bps=poly_t,  # type: ignore[arg-type]
                    ),
                    optical_conf_bps=int(ar[8]),
                    content_angle_cdeg=int(cp.get("content_angle_cdeg", 0)),
                    span_angle_cdeg=int(cp.get("span_angle_cdeg", 0)),
                    markdown_preview=str(cp.get("markdown_preview", "")),
                    glyph_premise_sha256=str(cp.get("glyph_premise_sha256", "")),
                    row_count=int(cp.get("row_count", 0)),
                    col_count=int(cp.get("col_count", 0)),
                    has_merged_spans=bool(cp.get("has_merged_spans", False)),
                    primary_archetype=arch_enum,
                    table_facets=facets_t,
                    table_label=str(cp["table_label"]) if cp.get("table_label") else None,
                    continuation_candidate=bool(cp.get("continuation_candidate", False)),
                    is_engineering_footnote=bool(cp.get("is_engineering_footnote", False)),
                    is_shared_legend=bool(cp.get("is_shared_legend", False)),
                    footnote_markers=tuple(str(m) for m in cp.get("footnote_markers", [])),
                    unresolved_callout_markers=tuple(str(m) for m in cp.get("unresolved_callout_markers", [])),
                    cross_ref_hints=tuple(str(h) for h in cp.get("cross_ref_hints", [])),
                    watermark_flags=tuple(str(w) for w in cp.get("watermark_flags", [])),
                    dual_witness_conflicts=tuple(str(c) for c in cp.get("dual_witness_conflicts", [])),
                    is_visual_figure=bool(cp.get("is_visual_figure", False)),
                    heading_level=int(cp.get("heading_level", 0)),
                )
            )

        return ArtifactOpticalStudioManifest(
            tenant_id=str(tenant_id),
            artifact_id=str(art_row[0]),
            original_filename=str(art_row[1]),
            file_sha256=str(art_row[2]).lower(),
            artifact_status=str(art_row[3]),
            extraction_gen=active_gen,
            active_extractor_version=active_ext_ver,
            page_count=int(art_row[6]) or len(pages_list),
            billed_pages_count=billed_pages,
            cache_avoided_pages_count=avoided_pages,
            billed_micro_inr=billed_micro,
            avoided_micro_inr=avoided_micro,
            formatted_billed_inr=format_micro_inr_as_rupees(billed_micro, places=2),
            formatted_avoided_inr=format_micro_inr_as_rupees(avoided_micro, places=2),
            pages=tuple(pages_list),
            anchors_by_page={k: tuple(v) for k, v in anchors_by_page.items()},
        )

    async def get_artifact_single_page_anchors(
        self,
        tenant_id: UUID,
        *,
        artifact_id: UUID,
        unit_index: int,
    ) -> SinglePageOpticalAnchorsSnapshot | None:
        target_unit = max(1, int(unit_index))
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT active_extraction_gen, active_extractor_version
                      FROM supply_source_artifacts
                     WHERE tenant_id = %s AND artifact_id = %s
                    """,
                    (tenant_id, artifact_id),
                )
                art_row = await cur.fetchone()
                if art_row is None:
                    return None
                active_gen = int(art_row[0])
                active_ext_ver = str(art_row[1])

                await cur.execute(
                    """
                    SELECT r.unit_index, trim(r.unit_sha256), r.optical_signal_flags_json,
                           c.engine_fingerprint, c.normalizer_version, c.extractor_version,
                           c.png_blob_uri, c.raw_engine_blob_uri, c.anchors_blob_uri,
                           c.structural_digest_json, c.anchor_count, c.optical_conf_bps
                      FROM supply_artifact_unit_refs r
                      JOIN supply_page_extraction_cache c
                        ON c.tenant_id = r.tenant_id
                       AND c.unit_sha256 = r.unit_sha256
                     WHERE r.tenant_id = %s
                       AND r.artifact_id = %s
                       AND r.extraction_gen = %s
                       AND r.unit_index = %s
                       AND r.is_active_ref = TRUE
                     ORDER BY (c.extractor_version = %s) DESC,
                              c.normalizer_version DESC
                     LIMIT 1
                    """,
                    (tenant_id, artifact_id, active_gen, target_unit, active_ext_ver),
                )
                ur = await cur.fetchone()
                if ur is None:
                    return None

                await cur.execute(
                    """
                    SELECT anchor_id, unit_index, block_lexorank, anchor_kind,
                           COALESCE(x0_bps, 0), COALESCE(y0_bps, 0),
                           COALESCE(x1_bps, 10000), COALESCE(y1_bps, 10000),
                           optical_conf_bps, coord_payload
                      FROM supply_coordinate_anchors
                     WHERE tenant_id = %s
                       AND artifact_id = %s
                       AND extraction_gen = %s
                       AND unit_index = %s
                       AND is_active_anchor = TRUE
                     ORDER BY block_lexorank ASC
                    """,
                    (tenant_id, artifact_id, active_gen, target_unit),
                )
                anchor_rows = await cur.fetchall()

        sig_dict = ur[2] if isinstance(ur[2], dict) else json.loads(str(ur[2] or "{}"))
        dig_dict = ur[9] if isinstance(ur[9], dict) else json.loads(str(ur[9] or "{}"))
        page_summary = PageExtractionCacheSummary(
            unit_index=int(ur[0]),
            unit_sha256=str(ur[1]),
            engine_fingerprint=str(ur[3]),
            normalizer_version=int(ur[4]),
            extractor_version=str(ur[5]),
            png_blob_uri=str(ur[6] or ""),
            raw_engine_blob_uri=str(ur[7]),
            anchors_blob_uri=str(ur[8]),
            width_px=int(sig_dict.get("width_px", 2480)),
            height_px=int(sig_dict.get("height_px", 3508)),
            effective_dpi=int(sig_dict.get("effective_dpi", dig_dict.get("effective_dpi", 300))),
            content_angle_cdeg=int(dig_dict.get("content_angle_cdeg", 0)),
            text_layer_corrupt=bool(sig_dict.get("text_layer_corrupt", False)),
            gibberish_ratio_bps=int(sig_dict.get("gibberish_ratio_bps", 0)),
            triggered_signals=tuple(str(s) for s in sig_dict.get("triggered_signals", [])),
            optical_conf_bps=int(ur[11]),
            anchor_count=int(ur[10]),
            cache_disposition=str(sig_dict.get("cache_disposition", "BILLED_CLOUD_CALL")),
            status_watermarks=tuple(str(w) for w in dig_dict.get("status_watermarks", [])),
            normalizer_algo_rev=int(dig_dict.get("normalizer_algo_rev", 1)),
            word_coverage_bps=int(dig_dict.get("word_coverage_bps", 10_000)),
        )
        anchors_out: list[PdfSpatialAnchorRecord] = []
        for ar in anchor_rows:
            cp = ar[9] if isinstance(ar[9], dict) else json.loads(str(ar[9] or "{}"))
            raw_poly = cp.get("poly8_bps")
            poly_t = (
                tuple(int(v) for v in raw_poly)
                if isinstance(raw_poly, list) and len(raw_poly) == 8
                else None
            )
            arch_raw = cp.get("table_archetype_hint")
            arch_enum = TableArchetypeHint(str(arch_raw)) if arch_raw else None
            facets_t = tuple(TableFacetTag(str(f)) for f in cp.get("table_facets", []) if f)
            anchors_out.append(
                PdfSpatialAnchorRecord(
                    anchor_id=str(ar[0]),
                    block_lexorank=str(ar[2]),
                    anchor_kind=PdfAnchorKind(str(ar[3])),
                    bbox_bps=NormalizedBBoxBps(
                        x0_bps=int(ar[4]),
                        y0_bps=int(ar[5]),
                        x1_bps=int(ar[6]),
                        y1_bps=int(ar[7]),
                        poly8_bps=poly_t,  # type: ignore[arg-type]
                    ),
                    optical_conf_bps=int(ar[8]),
                    content_angle_cdeg=int(cp.get("content_angle_cdeg", 0)),
                    span_angle_cdeg=int(cp.get("span_angle_cdeg", 0)),
                    markdown_preview=str(cp.get("markdown_preview", "")),
                    glyph_premise_sha256=str(cp.get("glyph_premise_sha256", "")),
                    row_count=int(cp.get("row_count", 0)),
                    col_count=int(cp.get("col_count", 0)),
                    has_merged_spans=bool(cp.get("has_merged_spans", False)),
                    primary_archetype=arch_enum,
                    table_facets=facets_t,
                    table_label=str(cp["table_label"]) if cp.get("table_label") else None,
                    continuation_candidate=bool(cp.get("continuation_candidate", False)),
                    is_engineering_footnote=bool(cp.get("is_engineering_footnote", False)),
                    is_shared_legend=bool(cp.get("is_shared_legend", False)),
                    footnote_markers=tuple(str(m) for m in cp.get("footnote_markers", [])),
                    unresolved_callout_markers=tuple(str(m) for m in cp.get("unresolved_callout_markers", [])),
                    cross_ref_hints=tuple(str(h) for h in cp.get("cross_ref_hints", [])),
                    watermark_flags=tuple(str(w) for w in cp.get("watermark_flags", [])),
                    dual_witness_conflicts=tuple(str(c) for c in cp.get("dual_witness_conflicts", [])),
                    is_visual_figure=bool(cp.get("is_visual_figure", False)),
                    heading_level=int(cp.get("heading_level", 0)),
                )
            )
        return SinglePageOpticalAnchorsSnapshot(
            tenant_id=str(tenant_id),
            artifact_id=str(artifact_id),
            extraction_gen=active_gen,
            page_summary=page_summary,
            anchors=tuple(anchors_out),
        )

    async def find_active_optical_batch_ids(
        self,
        tenant_id: UUID,
        *,
        artifact_id: UUID | None = None,
    ) -> tuple[str, ...]:
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT j.batch_id::text
                      FROM supply_ingestion_jobs j
                     WHERE j.tenant_id = %s
                       AND (%s::uuid IS NULL OR j.artifact_id = %s::uuid)
                       AND j.status = 'EXTRACTING_COORDINATES'
                     GROUP BY j.batch_id
                     ORDER BY MAX(j.updated_at_utc) DESC
                     LIMIT 25
                    """,
                    (tenant_id, artifact_id, artifact_id),
                )
                rows = await cur.fetchall()
                return tuple(str(r[0]) for r in rows if r and r[0])

    async def escalate_queued_optical_to_keda(
        self,
        tenant_id: UUID,
        *,
        batch_id: UUID | None = None,
        artifact_id: UUID | None = None,
    ) -> int:
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    UPDATE supply_ingestion_jobs
                       SET lease_expires_at = NOW() - interval '1 second',
                           progress_seq     = nextval('supply_job_progress_seq'),
                           updated_at_utc   = NOW()
                     WHERE tenant_id = %s
                       AND (%s::uuid IS NULL OR batch_id = %s::uuid)
                       AND (%s::uuid IS NULL OR artifact_id = %s::uuid)
                       AND status = 'EXTRACTING_COORDINATES'
                       AND lease_owner IS NULL
                       AND lease_expires_at IS NULL
                    RETURNING job_id
                    """,
                    (tenant_id, batch_id, batch_id, artifact_id, artifact_id),
                )
                job_rows = await cur.fetchall()
                await self._record_post_dml_wal_lsn(cur)
                return len(job_rows)

PostgresOpticalExtractionRepositoryAdapter.enqueue_stage_w4_extraction = PostgresOpticalExtractionRepositoryAdapter.enqueue_optical_extraction  # type: ignore[attr-defined]
PostgresOpticalExtractionRepositoryAdapter.claim_next_stage_w4_job = PostgresOpticalExtractionRepositoryAdapter.claim_next_optical_job  # type: ignore[attr-defined]
PostgresOpticalExtractionRepositoryAdapter.checkpoint_stage_w4_subbatch = PostgresOpticalExtractionRepositoryAdapter.checkpoint_optical_subbatch  # type: ignore[attr-defined]
PostgresOpticalExtractionRepositoryAdapter.complete_stage_w4_job_quiescent = PostgresOpticalExtractionRepositoryAdapter.complete_optical_job_quiescent  # type: ignore[attr-defined]
PostgresOpticalExtractionRepositoryAdapter.halt_stage_w4_job_deterministic = PostgresOpticalExtractionRepositoryAdapter.halt_optical_job_deterministic  # type: ignore[attr-defined]
PostgresOpticalExtractionRepositoryAdapter.find_active_w4_batch_ids = PostgresOpticalExtractionRepositoryAdapter.find_active_optical_batch_ids  # type: ignore[attr-defined]
PostgresOpticalExtractionRepositoryAdapter.escalate_queued_w4_to_keda = PostgresOpticalExtractionRepositoryAdapter.escalate_queued_optical_to_keda  # type: ignore[attr-defined]
PostgresSupplyOpticalRepositoryAdapter = PostgresOpticalExtractionRepositoryAdapter

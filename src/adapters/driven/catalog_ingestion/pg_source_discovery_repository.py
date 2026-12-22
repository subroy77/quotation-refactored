"""PostgreSQL 16 & In-Memory `Door D3` External Discovery Connector & Staging Tray Repository (`Q-SS-12` / `006.sql`).

Coordinates (`RULE-03`):
- [Row 1: System of Record + Row 3: System of State & Flow x Col 1: Native PG16 (`006`)]
- Is It a Sidecar?: NO (`0` sidecars; executes inside `tenant_scoped_tx` under `NOBYPASSRLS` with `REVOKE DELETE`,
  paired with `< 1 ms` `InMemorySupplyDiscoveryRepositoryFake` for `Phase 3A` fitness tests & Stage-1 local mode).
"""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta, timezone
from typing import Any, Sequence
from uuid import UUID, uuid4

from src.adapters.driven.db.pg_pool import require_pg_pool, tenant_scoped_read_tx, tenant_scoped_tx
from src.core.contexts.catalog_stewardship.ingestion.ingestion_outbox_events import (
    DiscoveredExternalCandidateRecord,
    ExternalConnectorKind,
    ExternalConnectorRecord,
)
from src.core.contexts.catalog_stewardship.ingestion.source_ingestion_contracts import (
    QUIET_WINDOW_SECONDS,
    DiscoveredRemoteFileMetadata,
    DiscoveryStabilityState,
    SupplyArtifactClass,
    classify_external_discovery_entry,
)
from src.core.ports.driven.cohort_discovery_ports import SourceDiscoveryRepositoryPort


def _iso_utc(dt: Any) -> str:
    if dt is None:
        return ""
    if hasattr(dt, "isoformat"):
        return str(dt.isoformat())
    return str(dt)


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _compute_live_stability_and_countdown(
    *,
    stored_state: str,
    remote_last_modified_utc: datetime,
    relative_folder_path: str,
    original_filename: str,
    declared_byte_size: int,
    artifact_class: str,
    connector_id: str,
    remote_item_id: str,
    remote_version_fingerprint: str,
    observed_at_utc: datetime,
) -> tuple[str, int]:
    """Re-evaluates `120s` quiet-window maturation dynamically on tray reads without mutating resolved rows."""
    if stored_state != DiscoveryStabilityState.COOLING_DOWN_ACTIVE_EDIT.value:
        return stored_state, 0
    obs = _ensure_utc(observed_at_utc)
    lm = _ensure_utc(remote_last_modified_utc)
    elapsed_sec = int((obs - lm).total_seconds())
    if elapsed_sec < QUIET_WINDOW_SECONDS:
        return stored_state, max(1, QUIET_WINDOW_SECONDS - max(0, elapsed_sec))

    meta = DiscoveredRemoteFileMetadata(
        connector_id=connector_id,
        remote_item_id=remote_item_id,
        remote_version_fingerprint=remote_version_fingerprint,
        relative_folder_path=relative_folder_path,
        original_filename=original_filename,
        declared_byte_size=declared_byte_size,
        remote_last_modified_utc=lm,
        connector_default_class=SupplyArtifactClass(artifact_class),
    )
    matured_state, _ = classify_external_discovery_entry(meta, observed_at_utc=obs)
    if matured_state == DiscoveryStabilityState.IGNORED_OS_OR_TEMP_LOCK:
        return stored_state, 0
    return matured_state.value, 0


def _row_to_connector(r: tuple[Any, ...]) -> ExternalConnectorRecord:
    return ExternalConnectorRecord(
        connector_id=str(r[0]),
        tenant_id=str(r[1]),
        connector_kind=str(r[2]),
        connector_display_name=str(r[3]),
        remote_scope_locator=str(r[4]),
        default_artifact_class=str(r[5]),
        delta_cursor_token=str(r[6]) if r[6] is not None else None,
        is_enabled=bool(r[7]),
        last_polled_at_utc=_iso_utc(r[8]) if r[8] is not None else None,
        created_at_utc=_iso_utc(r[9]),
        updated_at_utc=_iso_utc(r[10]),
    )


def _row_to_candidate(
    r: tuple[Any, ...],
    *,
    observed_at_utc: datetime,
) -> DiscoveredExternalCandidateRecord:
    lm_raw = r[8]
    lm_dt = (
        _ensure_utc(lm_raw)
        if isinstance(lm_raw, datetime)
        else _ensure_utc(datetime.fromisoformat(str(lm_raw).replace("Z", "+00:00")))
    )
    eff_state, sec_left = _compute_live_stability_and_countdown(
        stored_state=str(r[10]),
        remote_last_modified_utc=lm_dt,
        relative_folder_path=str(r[5]),
        original_filename=str(r[6]),
        declared_byte_size=int(r[7]),
        artifact_class=str(r[9]),
        connector_id=str(r[2]),
        remote_item_id=str(r[3]),
        remote_version_fingerprint=str(r[4]),
        observed_at_utc=observed_at_utc,
    )
    return DiscoveredExternalCandidateRecord(
        candidate_id=str(r[0]),
        tenant_id=str(r[1]),
        connector_id=str(r[2]),
        connector_kind=str(r[17]),
        connector_display_name=str(r[18]),
        remote_item_id=str(r[3]),
        remote_version_fingerprint=str(r[4]),
        relative_folder_path=str(r[5]),
        original_filename=str(r[6]),
        declared_byte_size=int(r[7]),
        remote_last_modified_utc=lm_dt.isoformat(),
        artifact_class=str(r[9]),
        stability_state=eff_state,
        seconds_until_ready=sec_left,
        admitted_by_entra_oid=str(r[11]) if r[11] is not None else None,
        admitted_job_id=str(r[12]) if r[12] is not None else None,
        dismissed_by_entra_oid=str(r[13]) if r[13] is not None else None,
        dismiss_reason=str(r[14]) if r[14] is not None else None,
        discovered_at_utc=_iso_utc(r[15]),
        updated_at_utc=_iso_utc(r[16]),
    )


class PostgresSourceDiscoveryRepositoryAdapter(SourceDiscoveryRepositoryPort):
    """Production PostgreSQL 16 `Door D3` Discovery Connector & Staging Tray Repository (`006.sql`)."""

    def __init__(self, pool: Any) -> None:
        self._pool = require_pg_pool(pool, owner="PostgresSourceDiscoveryRepositoryAdapter")
        self._last_wal_lsn: str | None = None

    async def _record_post_dml_wal_lsn(self, cur: Any) -> str | None:
        await cur.execute("SELECT public.supply_post_dml_wal_lsn()")
        row = await cur.fetchone()
        lsn = str(row[0]).strip().upper() if row and row[0] is not None and str(row[0]).strip() else None
        self._last_wal_lsn = lsn
        return lsn

    async def list_connectors(
        self,
        tenant_id: UUID,
    ) -> tuple[ExternalConnectorRecord, ...]:
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT connector_id, tenant_id, connector_kind, connector_display_name,
                           remote_scope_locator, default_artifact_class, delta_cursor_token,
                           is_enabled, last_polled_at_utc, created_at_utc, updated_at_utc
                      FROM supply_connector_sync_cursors
                     WHERE tenant_id = %s
                     ORDER BY created_at_utc ASC
                    """,
                    (tenant_id,),
                )
                return tuple(_row_to_connector(r) for r in await cur.fetchall())

    async def upsert_connector(
        self,
        *,
        tenant_id: UUID,
        connector_kind: ExternalConnectorKind,
        connector_display_name: str,
        remote_scope_locator: str,
        default_artifact_class: SupplyArtifactClass = SupplyArtifactClass.CATALOG_OR_IOM_PDF,
        is_enabled: bool = True,
    ) -> ExternalConnectorRecord:
        disp = connector_display_name.strip()[:160]
        loc = remote_scope_locator.strip()[:512]
        if not disp or not loc:
            raise ValueError("connector_display_name and remote_scope_locator must be non-empty.")

        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    INSERT INTO supply_connector_sync_cursors (
                        connector_id, tenant_id, connector_kind, connector_display_name,
                        remote_scope_locator, default_artifact_class, is_enabled
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (tenant_id, connector_kind, remote_scope_locator)
                    DO UPDATE SET
                        connector_display_name = EXCLUDED.connector_display_name,
                        default_artifact_class = EXCLUDED.default_artifact_class,
                        is_enabled             = EXCLUDED.is_enabled,
                        updated_at_utc         = NOW()
                    RETURNING connector_id, tenant_id, connector_kind, connector_display_name,
                              remote_scope_locator, default_artifact_class, delta_cursor_token,
                              is_enabled, last_polled_at_utc, created_at_utc, updated_at_utc
                    """,
                    (
                        uuid4(),
                        tenant_id,
                        connector_kind.value,
                        disp,
                        loc,
                        default_artifact_class.value,
                        bool(is_enabled),
                    ),
                )
                row = await cur.fetchone()
                assert row is not None
                await self._record_post_dml_wal_lsn(cur)
                return _row_to_connector(row)

    async def record_polled_candidates(
        self,
        *,
        tenant_id: UUID,
        connector_id: UUID,
        remote_files: Sequence[DiscoveredRemoteFileMetadata],
        next_delta_cursor_token: str | None,
        observed_at_utc: datetime,
    ) -> dict[str, int]:
        obs = _ensure_utc(observed_at_utc)
        counts = {
            "observed_count": len(remote_files),
            "ignored_os_noise_count": 0,
            "cooling_down_count": 0,
            "flagged_draft_count": 0,
            "ready_count": 0,
            "dedup_existing_count": 0,
        }

        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                for rf in remote_files:
                    state, art_cls = classify_external_discovery_entry(rf, observed_at_utc=obs)
                    if state == DiscoveryStabilityState.IGNORED_OS_OR_TEMP_LOCK:
                        counts["ignored_os_noise_count"] += 1
                        continue

                    await cur.execute(
                        """
                        SELECT candidate_id, stability_state
                          FROM supply_discovered_external_candidates
                         WHERE tenant_id = %s
                           AND connector_id = %s
                           AND remote_item_id = %s
                           AND remote_version_fingerprint = %s
                        """,
                        (tenant_id, connector_id, rf.remote_item_id, rf.remote_version_fingerprint),
                    )
                    existing = await cur.fetchone()
                    if existing is not None:
                        ex_id, ex_state = existing[0], str(existing[1])
                        if ex_state == DiscoveryStabilityState.COOLING_DOWN_ACTIVE_EDIT.value and state.value != ex_state:
                            await cur.execute(
                                """
                                UPDATE supply_discovered_external_candidates
                                   SET stability_state = %s,
                                       artifact_class  = %s,
                                       updated_at_utc  = NOW()
                                 WHERE tenant_id = %s AND candidate_id = %s
                                """,
                                (state.value, art_cls.value, tenant_id, ex_id),
                            )
                            if state == DiscoveryStabilityState.FLAGGED_DRAFT_UNCHECKED:
                                counts["flagged_draft_count"] += 1
                            elif state == DiscoveryStabilityState.READY_FOR_STEWARD_ADMIT:
                                counts["ready_count"] += 1
                        else:
                            counts["dedup_existing_count"] += 1
                        continue

                    # B8: Supersede any older pre-admit version of this same remote item so double-edits
                    # reset the 120s quiet window cleanly and never leave stale duplicate rows in the tray!
                    await cur.execute(
                        """
                        UPDATE supply_discovered_external_candidates
                           SET stability_state = 'DISMISSED_BY_STEWARD',
                               dismiss_reason  = 'SUPERSEDED_BY_NEWER_REMOTE_VERSION',
                               updated_at_utc  = NOW()
                         WHERE tenant_id = %s
                           AND connector_id = %s
                           AND remote_item_id = %s
                           AND remote_version_fingerprint <> %s
                           AND stability_state IN (
                               'COOLING_DOWN_ACTIVE_EDIT',
                               'FLAGGED_DRAFT_UNCHECKED',
                               'READY_FOR_STEWARD_ADMIT'
                           )
                        """,
                        (tenant_id, connector_id, rf.remote_item_id, rf.remote_version_fingerprint),
                    )

                    await cur.execute(
                        """
                        INSERT INTO supply_discovered_external_candidates (
                            candidate_id, tenant_id, connector_id, remote_item_id,
                            remote_version_fingerprint, relative_folder_path, original_filename,
                            declared_byte_size, remote_last_modified_utc, artifact_class, stability_state
                        )
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                        ON CONFLICT (tenant_id, connector_id, remote_item_id, remote_version_fingerprint)
                        DO NOTHING
                        """,
                        (
                            uuid4(),
                            tenant_id,
                            connector_id,
                            rf.remote_item_id,
                            rf.remote_version_fingerprint,
                            rf.relative_folder_path,
                            rf.original_filename,
                            rf.declared_byte_size,
                            _ensure_utc(rf.remote_last_modified_utc),
                            art_cls.value,
                            state.value,
                        ),
                    )
                    if state == DiscoveryStabilityState.COOLING_DOWN_ACTIVE_EDIT:
                        counts["cooling_down_count"] += 1
                    elif state == DiscoveryStabilityState.FLAGGED_DRAFT_UNCHECKED:
                        counts["flagged_draft_count"] += 1
                    elif state == DiscoveryStabilityState.READY_FOR_STEWARD_ADMIT:
                        counts["ready_count"] += 1

                await cur.execute(
                    """
                    UPDATE supply_connector_sync_cursors
                       SET delta_cursor_token = COALESCE(%s, delta_cursor_token),
                           last_polled_at_utc = %s,
                           updated_at_utc     = NOW()
                     WHERE tenant_id = %s AND connector_id = %s
                    """,
                    (next_delta_cursor_token, obs, tenant_id, connector_id),
                )
                await self._record_post_dml_wal_lsn(cur)
        return counts

    async def list_discovery_tray(
        self,
        tenant_id: UUID,
        *,
        observed_at_utc: datetime,
        include_resolved: bool = False,
        limit: int = 200,
        offset: int = 0,
        search_query: str | None = None,
        state_filter: str | None = None,
        connector_id: UUID | None = None,
    ) -> tuple[DiscoveredExternalCandidateRecord, ...]:
        obs = _ensure_utc(observed_at_utc)
        clamped_limit = max(1, min(500, int(limit)))
        clamped_offset = max(0, int(offset))
        norm_q = (search_query or "").strip()
        like_pat = f"%{norm_q}%" if norm_q else None
        norm_state = (state_filter or "").strip().upper() or None
        cutoff = obs - timedelta(seconds=QUIET_WINDOW_SECONDS)

        state_sql = "TRUE"
        state_params: list[Any] = []
        if norm_state == DiscoveryStabilityState.COOLING_DOWN_ACTIVE_EDIT.value:
            state_sql = "d.stability_state = 'COOLING_DOWN_ACTIVE_EDIT' AND d.remote_last_modified_utc > %s"
            state_params = [cutoff]
        elif norm_state in (
            DiscoveryStabilityState.READY_FOR_STEWARD_ADMIT.value,
            DiscoveryStabilityState.FLAGGED_DRAFT_UNCHECKED.value,
        ):
            state_sql = (
                "(d.stability_state = %s OR (d.stability_state = 'COOLING_DOWN_ACTIVE_EDIT' AND d.remote_last_modified_utc <= %s))"
            )
            state_params = [norm_state, cutoff]
        elif norm_state in (
            DiscoveryStabilityState.ADMITTED_TO_STAGE_W1.value,
            DiscoveryStabilityState.DISMISSED_BY_STEWARD.value,
        ):
            state_sql = "d.stability_state = %s"
            state_params = [norm_state]

        needs_post_filter = norm_state in (
            DiscoveryStabilityState.READY_FOR_STEWARD_ADMIT.value,
            DiscoveryStabilityState.FLAGGED_DRAFT_UNCHECKED.value,
        )
        eff_include_resolved = bool(include_resolved) or (
            norm_state
            in (
                DiscoveryStabilityState.ADMITTED_TO_STAGE_W1.value,
                DiscoveryStabilityState.DISMISSED_BY_STEWARD.value,
            )
        )

        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                base_sql = f"""
                    SELECT d.candidate_id, d.tenant_id, d.connector_id,
                           d.remote_item_id, d.remote_version_fingerprint,
                           d.relative_folder_path, d.original_filename,
                           d.declared_byte_size, d.remote_last_modified_utc,
                           d.artifact_class, d.stability_state,
                           d.admitted_by_entra_oid, d.admitted_job_id,
                           d.dismissed_by_entra_oid, d.dismiss_reason,
                           d.discovered_at_utc, d.updated_at_utc,
                           c.connector_kind, c.connector_display_name
                      FROM supply_discovered_external_candidates d
                      JOIN supply_connector_sync_cursors c
                        ON c.tenant_id = d.tenant_id AND c.connector_id = d.connector_id
                     WHERE d.tenant_id = %s
                       AND (%s::uuid IS NULL OR d.connector_id = %s::uuid)
                       AND (
                           %s::boolean = TRUE
                           OR d.stability_state IN (
                               'COOLING_DOWN_ACTIVE_EDIT',
                               'FLAGGED_DRAFT_UNCHECKED',
                               'READY_FOR_STEWARD_ADMIT'
                           )
                       )
                       AND ({state_sql})
                       AND (
                           %s::text IS NULL
                           OR d.original_filename ILIKE %s
                           OR d.relative_folder_path ILIKE %s
                           OR c.connector_display_name ILIKE %s
                       )
                     ORDER BY d.remote_last_modified_utc DESC, d.original_filename ASC
                """
                params: list[Any] = [
                    tenant_id,
                    connector_id,
                    connector_id,
                    eff_include_resolved,
                    *state_params,
                    like_pat,
                    like_pat,
                    like_pat,
                    like_pat,
                ]
                if not needs_post_filter:
                    base_sql += " LIMIT %s OFFSET %s"
                    params.extend([clamped_limit, clamped_offset])
                await cur.execute(base_sql, tuple(params))
                hydrated = [_row_to_candidate(r, observed_at_utc=obs) for r in await cur.fetchall()]
                if needs_post_filter:
                    hydrated = [c for c in hydrated if c.stability_state == norm_state]
                    return tuple(hydrated[clamped_offset : clamped_offset + clamped_limit])
                return tuple(hydrated)

    async def count_discovery_tray_filtered(
        self,
        tenant_id: UUID,
        *,
        observed_at_utc: datetime,
        include_resolved: bool = False,
        search_query: str | None = None,
        state_filter: str | None = None,
        connector_id: UUID | None = None,
    ) -> int:
        obs = _ensure_utc(observed_at_utc)
        norm_q = (search_query or "").strip()
        like_pat = f"%{norm_q}%" if norm_q else None
        norm_state = (state_filter or "").strip().upper() or None
        cutoff = obs - timedelta(seconds=QUIET_WINDOW_SECONDS)
        eff_include_resolved = bool(include_resolved) or (
            norm_state
            in (
                DiscoveryStabilityState.ADMITTED_TO_STAGE_W1.value,
                DiscoveryStabilityState.DISMISSED_BY_STEWARD.value,
            )
        )

        if norm_state in (
            DiscoveryStabilityState.READY_FOR_STEWARD_ADMIT.value,
            DiscoveryStabilityState.FLAGGED_DRAFT_UNCHECKED.value,
        ):
            # Exact live 120s maturation count matching `list_discovery_tray` & `get_discovery_tray_summary`
            async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
                async with conn.cursor() as cur:
                    await cur.execute(
                        """
                        SELECT d.candidate_id, d.tenant_id, d.connector_id,
                               d.remote_item_id, d.remote_version_fingerprint,
                               d.relative_folder_path, d.original_filename,
                               d.declared_byte_size, d.remote_last_modified_utc,
                               d.artifact_class, d.stability_state,
                               d.admitted_by_entra_oid, d.admitted_job_id,
                               d.dismissed_by_entra_oid, d.dismiss_reason,
                               d.discovered_at_utc, d.updated_at_utc,
                               c.connector_kind, c.connector_display_name
                          FROM supply_discovered_external_candidates d
                          JOIN supply_connector_sync_cursors c
                            ON c.tenant_id = d.tenant_id AND c.connector_id = d.connector_id
                         WHERE d.tenant_id = %s
                           AND (%s::uuid IS NULL OR d.connector_id = %s::uuid)
                           AND (d.stability_state = %s OR (d.stability_state = 'COOLING_DOWN_ACTIVE_EDIT' AND d.remote_last_modified_utc <= %s))
                           AND (
                               %s::text IS NULL
                               OR d.original_filename ILIKE %s
                               OR d.relative_folder_path ILIKE %s
                               OR c.connector_display_name ILIKE %s
                           )
                        """,
                        (
                            tenant_id,
                            connector_id,
                            connector_id,
                            norm_state,
                            cutoff,
                            like_pat,
                            like_pat,
                            like_pat,
                            like_pat,
                        ),
                    )
                    return sum(
                        1
                        for r in await cur.fetchall()
                        if _row_to_candidate(r, observed_at_utc=obs).stability_state == norm_state
                    )

        state_sql = "TRUE"
        state_params: list[Any] = []
        if norm_state == DiscoveryStabilityState.COOLING_DOWN_ACTIVE_EDIT.value:
            state_sql = "d.stability_state = 'COOLING_DOWN_ACTIVE_EDIT' AND d.remote_last_modified_utc > %s"
            state_params = [cutoff]
        elif norm_state in (
            DiscoveryStabilityState.ADMITTED_TO_STAGE_W1.value,
            DiscoveryStabilityState.DISMISSED_BY_STEWARD.value,
        ):
            state_sql = "d.stability_state = %s"
            state_params = [norm_state]

        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    f"""
                    SELECT COUNT(*)
                      FROM supply_discovered_external_candidates d
                      JOIN supply_connector_sync_cursors c
                        ON c.tenant_id = d.tenant_id AND c.connector_id = d.connector_id
                     WHERE d.tenant_id = %s
                       AND (%s::uuid IS NULL OR d.connector_id = %s::uuid)
                       AND (
                           %s::boolean = TRUE
                           OR d.stability_state IN (
                               'COOLING_DOWN_ACTIVE_EDIT',
                               'FLAGGED_DRAFT_UNCHECKED',
                               'READY_FOR_STEWARD_ADMIT'
                           )
                       )
                       AND ({state_sql})
                       AND (
                           %s::text IS NULL
                           OR d.original_filename ILIKE %s
                           OR d.relative_folder_path ILIKE %s
                           OR c.connector_display_name ILIKE %s
                       )
                    """,
                    (
                        tenant_id,
                        connector_id,
                        connector_id,
                        eff_include_resolved,
                        *state_params,
                        like_pat,
                        like_pat,
                        like_pat,
                        like_pat,
                    ),
                )
                row = await cur.fetchone()
                return int(row[0]) if row else 0

    async def get_discovery_tray_summary(
        self,
        tenant_id: UUID,
        *,
        observed_at_utc: datetime,
    ) -> dict[str, int]:
        """Tenant-wide unfiltered Door D3 summary counts (including live 120s cooldown maturation)."""
        obs = _ensure_utc(observed_at_utc)
        summary = {
            "total_count": 0,
            "ready_count": 0,
            "flagged_draft_count": 0,
            "cooling_down_count": 0,
            "admitted_count": 0,
            "dismissed_count": 0,
        }
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT stability_state, COUNT(*)
                      FROM supply_discovered_external_candidates
                     WHERE tenant_id = %s
                       AND stability_state <> 'COOLING_DOWN_ACTIVE_EDIT'
                     GROUP BY stability_state
                    """,
                    (tenant_id,),
                )
                for st_raw, cnt_raw in await cur.fetchall():
                    st = str(st_raw)
                    cnt = int(cnt_raw)
                    summary["total_count"] += cnt
                    if st == DiscoveryStabilityState.READY_FOR_STEWARD_ADMIT.value:
                        summary["ready_count"] += cnt
                    elif st == DiscoveryStabilityState.FLAGGED_DRAFT_UNCHECKED.value:
                        summary["flagged_draft_count"] += cnt
                    elif st == DiscoveryStabilityState.ADMITTED_TO_STAGE_W1.value:
                        summary["admitted_count"] += cnt
                    elif st == DiscoveryStabilityState.DISMISSED_BY_STEWARD.value:
                        summary["dismissed_count"] += cnt

                await cur.execute(
                    """
                    SELECT connector_id, remote_item_id, remote_version_fingerprint,
                           relative_folder_path, original_filename, declared_byte_size,
                           remote_last_modified_utc, artifact_class
                      FROM supply_discovered_external_candidates
                     WHERE tenant_id = %s
                       AND stability_state = 'COOLING_DOWN_ACTIVE_EDIT'
                    """,
                    (tenant_id,),
                )
                for cr in await cur.fetchall():
                    lm_raw = cr[6]
                    lm_dt = (
                        _ensure_utc(lm_raw)
                        if isinstance(lm_raw, datetime)
                        else _ensure_utc(datetime.fromisoformat(str(lm_raw).replace("Z", "+00:00")))
                    )
                    eff_state, _ = _compute_live_stability_and_countdown(
                        stored_state=DiscoveryStabilityState.COOLING_DOWN_ACTIVE_EDIT.value,
                        remote_last_modified_utc=lm_dt,
                        relative_folder_path=str(cr[3]),
                        original_filename=str(cr[4]),
                        declared_byte_size=int(cr[5]),
                        artifact_class=str(cr[7]),
                        connector_id=str(cr[0]),
                        remote_item_id=str(cr[1]),
                        remote_version_fingerprint=str(cr[2]),
                        observed_at_utc=obs,
                    )
                    summary["total_count"] += 1
                    if eff_state == DiscoveryStabilityState.COOLING_DOWN_ACTIVE_EDIT.value:
                        summary["cooling_down_count"] += 1
                    elif eff_state == DiscoveryStabilityState.FLAGGED_DRAFT_UNCHECKED.value:
                        summary["flagged_draft_count"] += 1
                    elif eff_state == DiscoveryStabilityState.READY_FOR_STEWARD_ADMIT.value:
                        summary["ready_count"] += 1
        return summary

    async def get_candidate(
        self,
        tenant_id: UUID,
        *,
        candidate_id: UUID,
        observed_at_utc: datetime,
    ) -> tuple[ExternalConnectorRecord, DiscoveredExternalCandidateRecord] | None:
        obs = _ensure_utc(observed_at_utc)
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT d.candidate_id, d.tenant_id, d.connector_id,
                           d.remote_item_id, d.remote_version_fingerprint,
                           d.relative_folder_path, d.original_filename,
                           d.declared_byte_size, d.remote_last_modified_utc,
                           d.artifact_class, d.stability_state,
                           d.admitted_by_entra_oid, d.admitted_job_id,
                           d.dismissed_by_entra_oid, d.dismiss_reason,
                           d.discovered_at_utc, d.updated_at_utc,
                           c.connector_kind, c.connector_display_name,
                           c.remote_scope_locator, c.default_artifact_class,
                           c.delta_cursor_token, c.is_enabled,
                           c.last_polled_at_utc, c.created_at_utc, c.updated_at_utc
                      FROM supply_discovered_external_candidates d
                      JOIN supply_connector_sync_cursors c
                        ON c.tenant_id = d.tenant_id AND c.connector_id = d.connector_id
                     WHERE d.tenant_id = %s AND d.candidate_id = %s
                    """,
                    (tenant_id, candidate_id),
                )
                r = await cur.fetchone()
                if r is None:
                    return None
                cand = _row_to_candidate(r[:19], observed_at_utc=obs)
                conn_rec = ExternalConnectorRecord(
                    connector_id=str(r[2]),
                    tenant_id=str(r[1]),
                    connector_kind=str(r[17]),
                    connector_display_name=str(r[18]),
                    remote_scope_locator=str(r[19]),
                    default_artifact_class=str(r[20]),
                    delta_cursor_token=str(r[21]) if r[21] is not None else None,
                    is_enabled=bool(r[22]),
                    last_polled_at_utc=_iso_utc(r[23]) if r[23] is not None else None,
                    created_at_utc=_iso_utc(r[24]),
                    updated_at_utc=_iso_utc(r[25]),
                )
                return conn_rec, cand

    async def mark_candidate_admitted(
        self,
        *,
        tenant_id: UUID,
        candidate_id: UUID,
        admitted_by_entra_oid: UUID,
        admitted_job_id: UUID,
    ) -> DiscoveredExternalCandidateRecord:
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    UPDATE supply_discovered_external_candidates
                       SET stability_state       = 'ADMITTED_TO_STAGE_W1',
                           admitted_by_entra_oid = %s,
                           admitted_job_id       = %s,
                           updated_at_utc        = NOW()
                     WHERE tenant_id = %s AND candidate_id = %s
                    RETURNING candidate_id
                    """,
                    (admitted_by_entra_oid, admitted_job_id, tenant_id, candidate_id),
                )
                if await cur.fetchone() is None:
                    raise KeyError(f"Discovery candidate '{candidate_id}' not found.")
                await self._record_post_dml_wal_lsn(cur)

        pair = await self.get_candidate(
            tenant_id,
            candidate_id=candidate_id,
            observed_at_utc=datetime.now(timezone.utc),
        )
        assert pair is not None
        return pair[1]

    async def dismiss_candidate(
        self,
        *,
        tenant_id: UUID,
        candidate_id: UUID,
        dismissed_by_entra_oid: UUID,
        dismiss_reason: str,
    ) -> DiscoveredExternalCandidateRecord:
        clean_reason = dismiss_reason.strip()[:240] or "DISMISSED_BY_STEWARD"
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    UPDATE supply_discovered_external_candidates
                       SET stability_state        = 'DISMISSED_BY_STEWARD',
                           dismissed_by_entra_oid = %s,
                           dismiss_reason         = %s,
                           updated_at_utc         = NOW()
                     WHERE tenant_id = %s
                       AND candidate_id = %s
                       AND stability_state <> 'ADMITTED_TO_STAGE_W1'
                    RETURNING candidate_id
                    """,
                    (dismissed_by_entra_oid, clean_reason, tenant_id, candidate_id),
                )
                if await cur.fetchone() is None:
                    raise KeyError(f"Discovery candidate '{candidate_id}' not found or already admitted.")
                await self._record_post_dml_wal_lsn(cur)

        pair = await self.get_candidate(
            tenant_id,
            candidate_id=candidate_id,
            observed_at_utc=datetime.now(timezone.utc),
        )
        assert pair is not None
        return pair[1]

PostgresSupplyDiscoveryRepositoryAdapter = PostgresSourceDiscoveryRepositoryAdapter

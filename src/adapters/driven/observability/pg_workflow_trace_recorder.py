"""PG16 Adapter for `066.sql` Platform Workflow Flight Recorder & Trace X-Ray (`WorkflowTraceRecorderPort`).

Coordinates (`RULE-03`):
- [Row 3: System of State & Flow x Col 2: PostgreSQL 16 Partitioned RLS Append-Only Journal]
- Is It a Sidecar?: NO (direct async `psycopg_pool` adapter using `tenant_scoped_tx` / `tenant_scoped_ro_tx`).
"""

from __future__ import annotations

from datetime import datetime, timezone
import json
import re
from typing import Any
from uuid import UUID, uuid4

from src.adapters.driven.db.pg_pool import tenant_scoped_tx
from src.core.ports.driven.platform_observability_and_ops_ports import (
    EvalCaseCaptureInput,
    EvalCaseCaptureRecord,
    TraceDetailSnapshot,
    TracePromptRevealAuditRecord,
    TraceRuntimeControlRecord,
    TraceSummaryRow,
    TraceWormLinkRow,
    WorkflowTraceRecorderPort,
)
from src.core.shared_kernel.workflow_trace_contracts import (
    CognitiveAccuracyWitness,
    MutationDiffRecord,
    RagCandidateTraceItem,
    RingLayerKind,
    RootCauseCategory,
    TraceDetailLevel,
    WorkflowSpanEnvelope,
)

_WALL5_FORBIDDEN_RE = re.compile(
    r"(?i)(BLIND_HOLDOUT_30|UNPAIRED_ARCHIVE_15|\.adlc/holdouts/)"
)


def _bound_json_str(raw: str, max_bytes: int) -> str:
    txt = (raw or "{}").strip()
    if not txt:
        return "{}"
    enc = txt.encode("utf-8")
    if len(enc) <= max_bytes:
        return txt
    return json.dumps({"truncated": True, "original_bytes": len(enc)})


class PgWorkflowTraceRecorder(WorkflowTraceRecorderPort):
    """PostgreSQL 16 implementation of `WorkflowTraceRecorderPort` over `066.sql` tables."""

    def __init__(self, pool: Any) -> None:
        self._pool = pool

    async def record_span_batch_async(
        self,
        *,
        tenant_id: UUID,
        spans: tuple[WorkflowSpanEnvelope, ...],
    ) -> int:
        if not spans:
            return 0
        rows = [
            (
                tenant_id,
                s.w3c_trace_id,
                s.w3c_span_id,
                s.parent_span_id,
                s.service_name[:80],
                s.ring_layer.value,
                s.port_or_stage[:128],
                s.operation_name[:160],
                s.ui_action_id[:96],
                s.actor_oid,
                str(s.status_code),
                s.started_at_utc,
                max(0, int(s.duration_us)),
                s.wal_lsn_after,
                _bound_json_str(s.input_summary_json, 8000),
                _bound_json_str(s.output_summary_json, 8000),
                s.error_code[:128] if s.error_code else None,
                s.cartridge_epoch_sha,
                s.build_git_sha[:64],
            )
            for s in spans
        ]
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.executemany(
                    """
                    INSERT INTO public.workflow_trace_spans (
                        tenant_id, w3c_trace_id, w3c_span_id, parent_span_id,
                        service_name, ring_layer, port_or_stage, operation_name,
                        ui_action_id, actor_oid, status_code, started_at_utc,
                        duration_us, wal_lsn_after, input_summary_jsonb,
                        output_summary_jsonb, error_code, cartridge_epoch_sha, build_git_sha
                    )
                    VALUES (
                        %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                        %s::pg_lsn, %s::jsonb, %s::jsonb, %s, %s, %s
                    )
                    ON CONFLICT DO NOTHING
                    """,
                    rows,
                )
        return len(rows)

    async def record_cognitive_witness_async(
        self,
        *,
        witness: CognitiveAccuracyWitness,
    ) -> None:
        async with tenant_scoped_tx(self._pool, witness.tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    INSERT INTO public.workflow_cognitive_witnesses (
                        witness_id, tenant_id, w3c_trace_id, w3c_span_id,
                        specialist_stage, model_slot, model_deployment,
                        cartridge_epoch_sha, cognitive_prefix_sha256,
                        rag_candidates_jsonb, symbolic_verdict,
                        pre_pava_confidence_bps, post_pava_confidence_bps,
                        physics_proof_summary_json, prompt_claim_blob_uri,
                        prompt_claim_sha256, micro_inr_cost, recorded_at_utc
                    )
                    VALUES (
                        %s, %s, %s, %s, %s, %s, %s, %s, %s,
                        %s::jsonb, %s, %s, %s, %s::jsonb, %s, %s, %s, %s
                    )
                    """,
                    (
                        witness.witness_id,
                        witness.tenant_id,
                        witness.w3c_trace_id,
                        witness.w3c_span_id,
                        witness.specialist_stage[:96],
                        witness.model_slot[:64],
                        witness.model_deployment[:128],
                        witness.cartridge_epoch_sha,
                        witness.cognitive_prefix_sha256,
                        _bound_json_str(
                            json.dumps(
                                [
                                    {
                                        "rank": int(rc.rank),
                                        "chunk_or_family_id": rc.chunk_or_family_id,
                                        "bm25_score_bps": int(rc.bm25_score_bps),
                                        "vector_sim_bps": int(rc.vector_sim_bps),
                                        "rrf_score_bps": int(rc.rrf_score_bps),
                                        "selected_into_context": bool(rc.selected_into_context),
                                        "exclusion_reason": rc.exclusion_reason,
                                    }
                                    for rc in witness.rag_candidates
                                ]
                            ),
                            32000,
                        ),
                        str(witness.symbolic_verdict),
                        witness.pre_pava_confidence_bps,
                        witness.post_pava_confidence_bps,
                        _bound_json_str(witness.physics_proof_summary_json, 16000),
                        witness.prompt_claim_blob_uri,
                        witness.prompt_claim_sha256,
                        max(0, int(witness.micro_inr_cost)),
                        witness.recorded_at_utc,
                    ),
                )

    async def get_trace_detail_level_ro_async(
        self,
        *,
        tenant_id: UUID,
    ) -> TraceRuntimeControlRecord:
        async with tenant_scoped_tx(self._pool, tenant_id, read_only=True) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT trace_detail_level, updated_by_oid, update_reason, updated_at_utc
                      FROM public.tenant_trace_runtime_controls
                     WHERE tenant_id = %s
                    """,
                    (tenant_id,),
                )
                row = await cur.fetchone()
        if row is None:
            return TraceRuntimeControlRecord(
                tenant_id=tenant_id,
                trace_detail_level=TraceDetailLevel.FULL_DIFFS,
                updated_by_oid=None,
                updated_reason="DEFAULT_FULL_DIFFS",
                updated_at_utc=datetime.now(timezone.utc),
            )
        return TraceRuntimeControlRecord(
            tenant_id=tenant_id,
            trace_detail_level=TraceDetailLevel(str(row[0])),
            updated_by_oid=UUID(str(row[1])) if row[1] else None,
            updated_reason=str(row[2] or ""),
            updated_at_utc=row[3],
        )

    async def set_trace_detail_level_async(
        self,
        *,
        tenant_id: UUID,
        detail_level: TraceDetailLevel,
        actor_oid: UUID,
        reason: str,
        worm_event_id: UUID | None = None,
    ) -> TraceRuntimeControlRecord:
        _ = worm_event_id
        clean_reason = (reason or "FINOPS_CIRCUIT_BREAKER").strip()[:500]
        now_utc = datetime.now(timezone.utc)
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    INSERT INTO public.tenant_trace_runtime_controls (
                        tenant_id, trace_detail_level, updated_by_oid, update_reason, updated_at_utc
                    )
                    VALUES (%s, %s, %s, %s, %s)
                    ON CONFLICT (tenant_id) DO UPDATE SET
                        trace_detail_level = EXCLUDED.trace_detail_level,
                        updated_by_oid = EXCLUDED.updated_by_oid,
                        update_reason = EXCLUDED.update_reason,
                        updated_at_utc = EXCLUDED.updated_at_utc
                    """,
                    (tenant_id, detail_level.value, actor_oid, clean_reason, now_utc),
                )
        return TraceRuntimeControlRecord(
            tenant_id=tenant_id,
            trace_detail_level=detail_level,
            updated_by_oid=actor_oid,
            updated_reason=clean_reason,
            updated_at_utc=now_utc,
        )

    async def list_traces_ro_async(
        self,
        *,
        tenant_id: UUID,
        limit: int = 50,
        offset: int = 0,
        status_filter: str | None = None,
        ui_action_filter: str | None = None,
        w3c_trace_id_prefix: str | None = None,
        error_only: bool = False,
    ) -> tuple[tuple[TraceSummaryRow, ...], int]:
        eff_limit = max(1, min(200, int(limit)))
        eff_offset = max(0, int(offset))
        where_parts = ["s.tenant_id = %s"]
        params: list[Any] = [tenant_id]
        if status_filter and status_filter.strip():
            where_parts.append("s.status_code = %s")
            params.append(status_filter.strip().upper())
        if error_only:
            where_parts.append("s.status_code <> 'OK'")
        if ui_action_filter and ui_action_filter.strip():
            where_parts.append("s.ui_action_id ILIKE %s")
            params.append(f"%{ui_action_filter.strip()}%")
        if w3c_trace_id_prefix and w3c_trace_id_prefix.strip():
            where_parts.append("s.w3c_trace_id LIKE %s")
            params.append(f"{w3c_trace_id_prefix.strip().lower()}%")
        where_sql = " AND ".join(where_parts)

        async with tenant_scoped_tx(self._pool, tenant_id, read_only=True) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    f"""
                    SELECT COUNT(DISTINCT s.w3c_trace_id)
                      FROM public.workflow_trace_spans AS s
                     WHERE {where_sql}
                    """,
                    tuple(params),
                )
                cnt_row = await cur.fetchone()
                total = int(cnt_row[0]) if cnt_row and cnt_row[0] is not None else 0

                await cur.execute(
                    f"""
                    SELECT s.w3c_trace_id,
                           MIN(s.ui_action_id) AS root_ui_action,
                           MIN(s.operation_name) AS root_op,
                           CASE
                               WHEN BOOL_OR(s.status_code = 'ERROR') THEN 'ERROR'
                               ELSE COALESCE(MAX(s.status_code) FILTER (WHERE s.status_code <> 'OK'), 'OK')
                           END AS agg_status,
                           MAX(s.actor_oid::text) AS actor_oid_txt,
                           MIN(s.started_at_utc) AS first_started,
                           COALESCE(SUM(s.duration_us), 0) AS total_us,
                           COUNT(*) AS span_cnt,
                           (
                               SELECT COUNT(*)
                                 FROM public.workflow_mutation_diffs AS d
                                WHERE d.tenant_id = %s
                                  AND d.w3c_trace_id = s.w3c_trace_id
                           ) AS diff_cnt,
                           (
                               SELECT COUNT(*)
                                 FROM public.workflow_trace_worm_links AS w
                                WHERE w.tenant_id = %s
                                  AND w.w3c_trace_id = s.w3c_trace_id
                           ) AS worm_cnt,
                           MAX(s.error_code) AS agg_error_code,
                           MAX(s.cartridge_epoch_sha) AS agg_epoch_sha
                      FROM public.workflow_trace_spans AS s
                     WHERE {where_sql}
                     GROUP BY s.w3c_trace_id
                     ORDER BY MIN(s.started_at_utc) DESC
                     LIMIT %s OFFSET %s
                    """,
                    tuple([tenant_id, tenant_id, *params, eff_limit, eff_offset]),
                )
                rows = await cur.fetchall()

        summaries = tuple(
            TraceSummaryRow(
                tenant_id=tenant_id,
                w3c_trace_id=str(r[0]).strip(),
                root_ui_action_id=str(r[1] or ""),
                root_operation_name=str(r[2] or ""),
                root_status_code=str(r[3] or "OK"),
                actor_oid=UUID(str(r[4])) if r[4] else None,
                started_at_utc=r[5],
                total_duration_us=int(r[6] or 0),
                span_count=int(r[7] or 0),
                mutation_diff_count=int(r[8] or 0),
                worm_link_count=int(r[9] or 0),
                error_code=str(r[10]) if r[10] else None,
                cartridge_epoch_sha=str(r[11]) if r[11] else None,
            )
            for r in rows
        )
        return summaries, total

    async def get_trace_detail_ro_async(
        self,
        *,
        tenant_id: UUID,
        w3c_trace_id: str,
    ) -> TraceDetailSnapshot | None:
        tid_hex = w3c_trace_id.strip().lower()
        async with tenant_scoped_tx(self._pool, tenant_id, read_only=True) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT w3c_trace_id, w3c_span_id, parent_span_id, service_name,
                           ring_layer, port_or_stage, operation_name, ui_action_id,
                           actor_oid, status_code, started_at_utc, duration_us,
                           wal_lsn_after::text, input_summary_jsonb::text,
                           output_summary_jsonb::text, error_code,
                           cartridge_epoch_sha, build_git_sha
                      FROM public.workflow_trace_spans
                     WHERE tenant_id = %s AND w3c_trace_id = %s
                     ORDER BY started_at_utc ASC
                    """,
                    (tenant_id, tid_hex),
                )
                span_rows = await cur.fetchall()
                if not span_rows:
                    return None

                await cur.execute(
                    """
                    SELECT diff_seq_id, w3c_trace_id, w3c_span_id, tx_id, wal_lsn::text,
                           table_name, op_kind, row_pk_jsonb::text,
                           changed_fields_jsonb::text, redacted_columns,
                           truncated, recorded_at_utc
                      FROM public.workflow_mutation_diffs
                     WHERE tenant_id = %s AND w3c_trace_id = %s
                     ORDER BY diff_seq_id ASC
                    """,
                    (tenant_id, tid_hex),
                )
                diff_rows = await cur.fetchall()

                await cur.execute(
                    """
                    SELECT witness_id, w3c_trace_id, w3c_span_id, specialist_stage,
                           model_slot, model_deployment, cartridge_epoch_sha,
                           cognitive_prefix_sha256, rag_candidates_jsonb::text,
                           symbolic_verdict, pre_pava_confidence_bps,
                           post_pava_confidence_bps, physics_proof_summary_json::text,
                           prompt_claim_blob_uri, prompt_claim_sha256,
                           micro_inr_cost, recorded_at_utc
                      FROM public.workflow_cognitive_witnesses
                     WHERE tenant_id = %s AND w3c_trace_id = %s
                     ORDER BY recorded_at_utc ASC
                    """,
                    (tenant_id, tid_hex),
                )
                wit_rows = await cur.fetchall()

                await cur.execute(
                    """
                    SELECT link_id, w3c_trace_id, w3c_span_id, worm_table_name,
                           worm_row_key, COALESCE(row_chain_sha256, ''), recorded_at_utc
                      FROM public.workflow_trace_worm_links
                     WHERE tenant_id = %s AND w3c_trace_id = %s
                     ORDER BY recorded_at_utc ASC
                    """,
                    (tenant_id, tid_hex),
                )
                worm_rows = await cur.fetchall()

        spans = tuple(
            WorkflowSpanEnvelope(
                tenant_id=tenant_id,
                w3c_trace_id=str(r[0]).strip(),
                w3c_span_id=str(r[1]).strip(),
                parent_span_id=str(r[2]).strip() if r[2] else None,
                service_name=str(r[3]),
                ring_layer=RingLayerKind(str(r[4])),
                port_or_stage=str(r[5]),
                operation_name=str(r[6]),
                ui_action_id=str(r[7]),
                actor_oid=UUID(str(r[8])) if r[8] else None,
                status_code=str(r[9]),
                started_at_utc=r[10],
                duration_us=int(r[11] or 0),
                wal_lsn_after=str(r[12]) if r[12] else None,
                input_summary_json=str(r[13] or "{}"),
                output_summary_json=str(r[14] or "{}"),
                error_code=str(r[15]) if r[15] else None,
                cartridge_epoch_sha=str(r[16]).strip() if r[16] else None,
                build_git_sha=str(r[17]),
            )
            for r in span_rows
        )
        diffs = tuple(
            MutationDiffRecord(
                diff_seq_id=int(r[0]),
                tenant_id=tenant_id,
                w3c_trace_id=str(r[1]).strip(),
                w3c_span_id=str(r[2]).strip() if r[2] else None,
                tx_id=int(r[3]),
                wal_lsn=str(r[4]),
                table_name=str(r[5]),
                op_kind=str(r[6]),
                row_pk_json=str(r[7] or "{}"),
                changed_fields_json=str(r[8] or "{}"),
                redacted_columns=tuple(str(c) for c in (r[9] or ())),
                truncated=bool(r[10]),
                recorded_at_utc=r[11],
            )
            for r in diff_rows
        )
        witnesses = tuple(
            CognitiveAccuracyWitness(
                witness_id=UUID(str(r[0])),
                tenant_id=tenant_id,
                w3c_trace_id=str(r[1]).strip(),
                w3c_span_id=str(r[2]).strip(),
                specialist_stage=str(r[3]),
                model_slot=str(r[4]),
                model_deployment=str(r[5]),
                cartridge_epoch_sha=str(r[6]).strip() if r[6] else None,
                cognitive_prefix_sha256=str(r[7]).strip() if r[7] else None,
                rag_candidates=tuple(
                    RagCandidateTraceItem(
                        rank=int(item.get("rank") if item.get("rank") is not None else idx + 1),
                        chunk_or_family_id=str(
                            item.get("chunk_or_family_id") or item.get("family_code") or ""
                        ),
                        bm25_score_bps=int(item.get("bm25_score_bps") or 0),
                        vector_sim_bps=int(item.get("vector_sim_bps") or 0),
                        rrf_score_bps=int(item.get("rrf_score_bps") or 0),
                        selected_into_context=bool(item.get("selected_into_context", False)),
                        exclusion_reason=(
                            str(item["exclusion_reason"])
                            if item.get("exclusion_reason") is not None
                            else None
                        ),
                    )
                    for idx, item in enumerate(
                        json.loads(str(r[8] or "[]")) if isinstance(r[8], str) else ()
                    )
                    if isinstance(item, dict)
                ),
                symbolic_verdict=str(r[9]),
                pre_pava_confidence_bps=int(r[10]) if r[10] is not None else None,
                post_pava_confidence_bps=int(r[11]) if r[11] is not None else None,
                physics_proof_summary_json=str(r[12] or "{}"),
                prompt_claim_blob_uri=str(r[13]) if r[13] else None,
                prompt_claim_sha256=str(r[14]).strip() if r[14] else None,
                micro_inr_cost=int(r[15] or 0),
                recorded_at_utc=r[16],
            )
            for r in wit_rows
        )
        worm_links = tuple(
            TraceWormLinkRow(
                link_id=UUID(str(r[0])),
                tenant_id=tenant_id,
                w3c_trace_id=str(r[1]).strip(),
                w3c_span_id=str(r[2]).strip() if r[2] else None,
                worm_table_name=str(r[3]),
                worm_row_pk=str(r[4]),
                worm_chain_sha256=str(r[5]),
                linked_at_utc=r[6],
            )
            for r in worm_rows
        )
        return TraceDetailSnapshot(
            tenant_id=tenant_id,
            w3c_trace_id=tid_hex,
            spans=spans,
            mutation_diffs=diffs,
            cognitive_witnesses=witnesses,
            worm_links=worm_links,
        )

    async def capture_eval_case_async(
        self,
        *,
        capture: EvalCaseCaptureInput,
    ) -> EvalCaseCaptureRecord:
        if (
            _WALL5_FORBIDDEN_RE.search(capture.target_cohort_slug)
            or _WALL5_FORBIDDEN_RE.search(capture.title)
            or _WALL5_FORBIDDEN_RE.search(capture.expected_invariant_summary)
            or (
                capture.sanitized_fixture_blob_uri is not None
                and _WALL5_FORBIDDEN_RE.search(capture.sanitized_fixture_blob_uri)
            )
        ):
            raise ValueError("WALL5_BLIND_HOLDOUT_REFERENCE_FORBIDDEN")
        cap_id = uuid4()
        now_utc = datetime.now(timezone.utc)
        corpus = (
            capture.target_cohort_slug
            if capture.target_cohort_slug in ("DEV_SANDBOX_REGRESSION", "STEWARD_CANDIDATE_QUEUE")
            else "DEV_SANDBOX_REGRESSION"
        )
        clean_title = capture.title.strip()[:200] or f"Trace {capture.w3c_trace_id.strip().lower()[:12]}"
        clean_uri = (
            capture.sanitized_fixture_blob_uri.strip()[:254]
            if capture.sanitized_fixture_blob_uri and capture.sanitized_fixture_blob_uri.strip()
            else None
        )
        clean_epoch = (
            capture.cartridge_epoch_sha.strip().lower()
            if capture.cartridge_epoch_sha and capture.cartridge_epoch_sha.strip()
            else None
        )
        if clean_epoch is not None and not re.fullmatch(r"[0-9a-f]{64}", clean_epoch):
            raise ValueError("INVALID_CARTRIDGE_EPOCH_SHA")
        expected_doc: dict[str, Any] = {"title": clean_title}
        if clean_uri is not None:
            expected_doc["sanitized_fixture_blob_uri"] = clean_uri
        async with tenant_scoped_tx(self._pool, capture.tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    INSERT INTO public.workflow_eval_case_captures (
                        capture_id, tenant_id, source_w3c_trace_id, root_cause_category,
                        target_eval_corpus, expected_behavior_jsonb, operator_notes,
                        captured_by_oid, cartridge_epoch_sha, review_status,
                        created_at_utc, updated_at_utc
                    )
                    VALUES (
                        %s, %s, %s, %s, %s, %s::jsonb, %s, %s, %s,
                        'STAGED_AWAITING_STEWARD_REVIEW', %s, %s
                    )
                    """,
                    (
                        cap_id,
                        capture.tenant_id,
                        capture.w3c_trace_id.strip().lower(),
                        capture.root_cause_category.value,
                        corpus,
                        json.dumps(expected_doc),
                        capture.expected_invariant_summary.strip()[:2000],
                        capture.captured_by_oid,
                        clean_epoch,
                        now_utc,
                        now_utc,
                    ),
                )
        return EvalCaseCaptureRecord(
            capture_id=cap_id,
            tenant_id=capture.tenant_id,
            w3c_trace_id=capture.w3c_trace_id.strip().lower(),
            root_cause_category=capture.root_cause_category,
            target_cohort_slug=corpus,
            title=clean_title,
            expected_invariant_summary=capture.expected_invariant_summary.strip()[:2000],
            review_status="STAGED_AWAITING_STEWARD_REVIEW",
            captured_by_oid=capture.captured_by_oid,
            sanitized_fixture_blob_uri=clean_uri,
            created_at_utc=now_utc,
            cartridge_epoch_sha=clean_epoch,
        )

    async def list_eval_cases_ro_async(
        self,
        *,
        tenant_id: UUID,
        limit: int = 50,
    ) -> tuple[EvalCaseCaptureRecord, ...]:
        eff_limit = max(1, min(200, int(limit)))
        async with tenant_scoped_tx(self._pool, tenant_id, read_only=True) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT capture_id, source_w3c_trace_id, root_cause_category,
                           target_eval_corpus, expected_behavior_jsonb::text,
                           operator_notes, review_status, captured_by_oid,
                           cartridge_epoch_sha, created_at_utc
                      FROM public.workflow_eval_case_captures
                     WHERE tenant_id = %s
                     ORDER BY created_at_utc DESC
                     LIMIT %s
                    """,
                    (tenant_id, eff_limit),
                )
                rows = await cur.fetchall()
        out: list[EvalCaseCaptureRecord] = []
        for r in rows:
            tid_str = str(r[1]).strip()
            beh_raw = r[4]
            beh: dict[str, Any] = {}
            if isinstance(beh_raw, str) and beh_raw.strip():
                try:
                    parsed = json.loads(beh_raw)
                    if isinstance(parsed, dict):
                        beh = parsed
                except ValueError:
                    beh = {}
            title_val = str(beh.get("title") or "").strip() or f"Trace {tid_str[:12]}"
            fixture_uri = (
                str(beh["sanitized_fixture_blob_uri"]).strip()
                if beh.get("sanitized_fixture_blob_uri")
                else None
            )
            out.append(
                EvalCaseCaptureRecord(
                    capture_id=UUID(str(r[0])),
                    tenant_id=tenant_id,
                    w3c_trace_id=tid_str,
                    root_cause_category=RootCauseCategory(str(r[2])),
                    target_cohort_slug=str(r[3]),
                    title=title_val,
                    expected_invariant_summary=str(r[5] or ""),
                    review_status=str(r[6]),
                    captured_by_oid=UUID(str(r[7])),
                    sanitized_fixture_blob_uri=fixture_uri,
                    created_at_utc=r[9],
                    cartridge_epoch_sha=str(r[8]).strip() if r[8] else None,
                )
            )
        return tuple(out)

    async def list_diagnostics_audit_ro_async(
        self,
        *,
        tenant_id: UUID,
        limit: int = 50,
    ) -> tuple[TracePromptRevealAuditRecord, ...]:
        eff_limit = max(1, min(200, int(limit)))
        async with tenant_scoped_tx(self._pool, tenant_id, read_only=True) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT event_id, entra_oid, reason_code, decision_payload::text, recorded_at
                      FROM public.supply_governance_worm_ledger
                     WHERE tenant_id = %s
                       AND reason_code IN ('DEV_RAW_PROMPT_EXPOSURE_AUDIT', 'TRACE_DETAIL_LEVEL_CHANGED')
                     ORDER BY recorded_at DESC
                     LIMIT %s
                    """,
                    (tenant_id, eff_limit),
                )
                rows = await cur.fetchall()
        out: list[TracePromptRevealAuditRecord] = []
        for r in rows:
            payload: dict[str, Any] = {}
            if isinstance(r[3], str) and r[3].strip():
                try:
                    parsed = json.loads(r[3])
                    if isinstance(parsed, dict):
                        payload = parsed
                except ValueError:
                    payload = {}
            trace_id_val = (
                str(payload["w3c_trace_id"]).strip()
                if payload.get("w3c_trace_id")
                else None
            )
            summary_val = (
                str(payload.get("justification") or payload.get("reason") or r[2] or "").strip()
                or str(r[2])
            )
            out.append(
                TracePromptRevealAuditRecord(
                    audit_event_id=UUID(str(r[0])),
                    tenant_id=tenant_id,
                    actor_oid=UUID(str(r[1])),
                    w3c_trace_id=trace_id_val,
                    action_code=str(r[2]),
                    reason_summary=summary_val,
                    recorded_at_utc=r[4],
                )
            )
        return tuple(out)


__all__ = ["PgWorkflowTraceRecorder"]

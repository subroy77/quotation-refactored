"""PostgreSQL 16 & In-Memory Rolling `build_id` & Salsa 2-Queue Compiler Repository (`CA-09.3` / `CA-09.5`).

Coordinates (`RULE-03`):
- [Row 1: System of Record + Row 3: System of State & Flow x Col 1: Native PG16 (`007..010`, `053`)]
- Is It a Sidecar?: NO (`0` sidecars; Queue 1 `SKIP LOCKED` + WORM `supply_consumer_inbox`, Queue 2 sorted
  `pg_advisory_xact_lock` family lowering under `NOBYPASSRLS`).
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import json
import logging
from typing import Any, Mapping, Sequence
from uuid import NAMESPACE_URL, UUID, uuid4, uuid5
import zstandard as zstd

from src.adapters.driven.db.pg_pool import (
    require_pg_pool,
    tenant_scoped_read_tx,
    tenant_scoped_tx,
)
from src.adapters.driven.catalog_compiler.brochure_slice_extractor_adapter import (
    BrochureSpatialSliceExtractorAdapter,
    load_cached_pdf_anchors_for_local_slice,
)
from src.core.ports.driven.platform_vault_finops_worm_ports import CatalogBlobVaultPort
from src.adapters.driven.catalog_compiler.bundle_serializer import (
    as_json_dict,
    as_json_list,
    bundle_from_storage_dict,
    conflict_ticket_from_row,
    gate_g2_from_columns,
    morphology_ast_from_dict,
    oem_tuple_from_dict,
    provenance_from_dict,
)
from src.core.contexts.catalog_stewardship.ingestion.spatial_anchors import (
    PdfAnchorKind,
    PdfSpatialAnchorRecord,
    TableArchetypeHint,
)
from src.core.shared_kernel.spatial import (
    NormalizedBBoxBps,
)
from src.core.contexts.catalog_stewardship.ontology_and_morphology.morphology_ast import prove_morphology_bijection_gate_g2
from src.core.contexts.catalog_stewardship.ontology_and_morphology.oem_tuple_matrix import (
    BarrierCouplingDisposition,
    CompiledOemOperatingTuple,
)
from src.core.contexts.catalog_stewardship.ingestion.ingestion_outbox_events import (
    SubstrateDeltaEventKind,
    extract_active_authority_domains_mask,
)
from src.core.contexts.catalog_stewardship.ontology_and_morphology.semilattice_reducer import (
    AuthorityDomainKey,
    OverlayRebaseOutcome,
    OverlayRebaseState,
    ReconciliationConflictTicket,
    StewardCurationOverlayRecord,
    canonical_json_sha256,
    normalize_compiler_authority_tier,
    reduce_partition_semilattice,
)
from src.core.contexts.catalog_stewardship.ingestion.corpus_triage_policy import MarketScopeTag
from src.core.ports.driven.slice_extractor_ports import (
    BOOTSTRAP_SEED_CONSUMER_GROUP,
    CadGeometryCapabilitiesDto,
    CatalogBuildNotFoundError,
    CatalogCompilerRepositoryPort,
    CatalogSliceExtractorPort,
    CatalogStudioStageReadiness,
    CompiledFamilyExplorerCard,
    CompiledFamilyExplorerDetail,
    CompilerDrainRunReport,
    ExtractedDependencyEdgeSpec,
    ExtractedSliceDomainBundle,
    RollingBuildWorkspaceSummary,
    SliceExtractionContext,
)

MAX_COMPILER_OUTBOX_ATTEMPTS: int = 5

_COMPILER_EVENT_TYPES: tuple[str, ...] = (
    "SupplySliceRegisteredV1",
    SubstrateDeltaEventKind.SLICE_REGISTERED.value,
    SubstrateDeltaEventKind.STATUTORY_CERT_CHANGED.value,
    SubstrateDeltaEventKind.NORMATIVE_PACK_RATIFIED.value,
    SubstrateDeltaEventKind.STEWARD_POLICY_OR_OVERLAY_PINNED.value,
)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _iso_or_now(val: Any) -> str:
    if val is None:
        return _now_iso()
    if hasattr(val, "isoformat"):
        return str(val.isoformat())
    return str(val)


def _expand_reverse_blast_radius(
    seed_families: set[tuple[str, str]],
    edges: Sequence[ExtractedDependencyEdgeSpec],
) -> set[tuple[str, str]]:
    """Expands dirty `(family_code, variant_partition_key)` across `C2->C1`, `X`-couplings & `IBR` cousins."""
    expanded = set(seed_families)
    changed = True
    while changed:
        changed = False
        active_codes = {fam for fam, _ in expanded}
        for edge in edges:
            src = edge.from_family_code.upper()
            dst = edge.to_family_code.upper()
            if src in active_codes and (dst, "ROOT") not in expanded:
                expanded.add((dst, "ROOT"))
                changed = True
            if (
                edge.dependency_kind
                in (
                    "C2_ACCESSORY_TO_C1_HOST",
                    "X_COUPLED_PEER",
                    "IBR_BOILER_COUSIN",
                    "COUPLED_COMPANION",
                    "COUSIN_OR_SHARED_NORM_DEPENDENCY",
                    "STATUTORY_COUSIN",
                )
                and dst in active_codes
            ):
                if (src, "ROOT") not in expanded:
                    expanded.add((src, "ROOT"))
                    changed = True
    return expanded


def _bfs_connected_dependency_subgraph(
    seed_family: str,
    all_edges: Sequence[ExtractedDependencyEdgeSpec],
    *,
    max_hops: int = 3,
) -> tuple[ExtractedDependencyEdgeSpec, ...]:
    """Computes the `<= max_hops` connected assembly & cousin subgraph around `seed_family` (`Q-SS-18`)."""
    root = seed_family.strip().upper()
    if not root or not all_edges:
        return ()
    visited: set[str] = {root}
    frontier: set[str] = {root}
    for _ in range(max(1, max_hops)):
        next_frontier: set[str] = set()
        for ed in all_edges:
            u = ed.from_family_code.strip().upper()
            v = ed.to_family_code.strip().upper()
            if u in frontier and v not in visited:
                visited.add(v)
                next_frontier.add(v)
            if v in frontier and u not in visited:
                visited.add(u)
                next_frontier.add(u)
        if not next_frontier:
            break
        frontier = next_frontier
    dedup: dict[tuple[str, str, str], ExtractedDependencyEdgeSpec] = {}
    for ed in all_edges:
        u = ed.from_family_code.strip().upper()
        v = ed.to_family_code.strip().upper()
        if u in visited and v in visited:
            dedup[(u, v, ed.dependency_kind)] = ExtractedDependencyEdgeSpec(
                from_family_code=u,
                to_family_code=v,
                dependency_kind=ed.dependency_kind,
                rationale=ed.rationale,
            )
    return tuple(dedup[k] for k in sorted(dedup.keys()))


def _summarize_bundle_source_slices(
    bundles: Sequence[ExtractedSliceDomainBundle],
) -> tuple[Mapping[str, Any], ...]:
    seen: set[str] = set()
    rows: list[dict[str, Any]] = []
    for idx, b in enumerate(bundles):
        prov = b.primary_provenance
        first_claim = b.claims[0] if b.claims else None
        raw_sid = first_claim.slice_id.split("#", 1)[0] if first_claim else f"slice-{idx + 1}"
        if raw_sid in seen:
            continue
        seen.add(raw_sid)
        rows.append(
            {
                "slice_id": raw_sid,
                "artifact_id": prov.artifact_id if prov else (first_claim.artifact_id if first_claim else None),
                "filename": prov.filename if prov else "",
                "c_tier": first_claim.c_tier if first_claim else b.morphology_ast.authority_tier if b.morphology_ast else "TIER_C1_PRIMARY",
                "slice_role": first_claim.slice_role if first_claim else "PRIMARY_CATALOG",
                "market_scope": first_claim.market_scope.value if first_claim else "GLOBAL_ALL",
                "page_number": prov.page_number if prov else 1,
                "anchor_id": prov.anchor_id if prov else None,
                "bbox_bps": prov.to_bbox_dict() if prov else {"x0_bps": 0, "y0_bps": 0, "x1_bps": 10000, "y1_bps": 10000},
                "unit_indices": [],
            }
        )
    return tuple(rows)


def _lower_partition_bundles(
    *,
    build_id: str,
    family_code: str,
    variant_partition_key: str,
    bundles: Sequence[ExtractedSliceDomainBundle],
    overlays: Sequence[StewardCurationOverlayRecord] = (),
) -> tuple[CompiledFamilyExplorerDetail | None, tuple[OverlayRebaseOutcome, ...]]:
    if not bundles:
        return None, ()
    all_claims = [c for b in bundles for c in b.claims]
    reduction = reduce_partition_semilattice(
        build_id=build_id,
        family_code=family_code,
        variant_partition_key=variant_partition_key,
        claims=all_claims,
        steward_overlays=overlays,
    )

    from dataclasses import replace as _dc_replace

    chosen_ast = next((b.morphology_ast for b in bundles if b.morphology_ast is not None), None)
    if chosen_ast is None:
        return None, reduction.overlay_outcomes
    if len(bundles) > 1 and chosen_ast.discrete_skus:
        merged_skus: dict[str, Any] = {}
        for b in bundles:
            if b.morphology_ast is not None:
                for sk in b.morphology_ast.discrete_skus:
                    merged_skus.setdefault(sk.sku_code, sk)
        chosen_ast = _dc_replace(chosen_ast, discrete_skus=tuple(merged_skus.values()))
    g2_report = prove_morphology_bijection_gate_g2(chosen_ast, sample_target=20)

    oem_by_model: dict[str, CompiledOemOperatingTuple] = {}
    for b in bundles:
        for row in b.oem_tuples:
            oem_by_model[row.oem_model_code] = row

    edge_by_key: dict[tuple[str, str, str], ExtractedDependencyEdgeSpec] = {}
    for b in bundles:
        for edge in b.dependency_edges:
            edge_by_key[(edge.from_family_code, edge.to_family_code, edge.dependency_kind)] = edge

    return (
        CompiledFamilyExplorerDetail(
            build_id=build_id,
            family_code=family_code,
            variant_partition_key=variant_partition_key,
            display_title=chosen_ast.display_title,
            authority_tier=chosen_ast.authority_tier,
            morphology_ast=chosen_ast,
            gate_g2_report=g2_report,
            oem_tuples=tuple(oem_by_model[k] for k in sorted(oem_by_model.keys())),
            reduced_domains=reduction.resolved_by_domain,
            domain_provenance=reduction.provenance_by_domain_field,
            conflict_tickets=reduction.conflict_tickets,
            dependency_edges=tuple(edge_by_key[k] for k in sorted(edge_by_key.keys())),
            source_slices=_summarize_bundle_source_slices(bundles),
        ),
        reduction.overlay_outcomes,
    )


def _detail_to_card(detail: CompiledFamilyExplorerDetail) -> CompiledFamilyExplorerCard:
    ast = detail.morphology_ast
    must_attach_cnt = sum(
        1
        for r in detail.oem_tuples
        for b in r.barrier_couplings
        if b.coupling_disposition is BarrierCouplingDisposition.MUST_ATTACH
    )
    open_conflicts = sum(
        1 for t in detail.conflict_tickets if t.status.value == "OPEN"
    )
    return CompiledFamilyExplorerCard(
        family_code=detail.family_code,
        variant_partition_key=detail.variant_partition_key,
        display_title=detail.display_title,
        authority_tier=detail.authority_tier,
        morphology_archetype=ast.morphology_archetype.value,
        printed_prefix_token=ast.printed_prefix_token,
        slot_count=len(ast.slots) + len(ast.peer_slots),
        discrete_sku_count=len(ast.discrete_skus),
        eto_field_count=len(ast.eto_fields),
        oem_row_count=len(detail.oem_tuples),
        must_attach_barrier_count=must_attach_cnt,
        gate_g2_passed=detail.gate_g2_report.passed,
        gate_g2_passed_samples=detail.gate_g2_report.passed_samples,
        gate_g2_total_samples=detail.gate_g2_report.total_samples,
        open_conflict_count=open_conflicts,
        primary_provenance=ast.primary_provenance,
    )


_LOGGER = logging.getLogger(__name__)


class PostgresCatalogCompilerRepositoryAdapter(CatalogCompilerRepositoryPort):
    """Production PostgreSQL 16 Rolling `build_id` & Salsa 2-Queue Compiler Repository (`007..010`, `053`)."""

    def __init__(self, pool: Any, *, blob_vault: CatalogBlobVaultPort | None = None) -> None:
        self._pool = require_pg_pool(pool, owner="PostgresCatalogCompilerRepositoryAdapter")
        self._blob_vault = blob_vault
        self._zstd_decompressor = zstd.ZstdDecompressor()
        self._last_wal_lsn: str | None = None

    async def _ensure_rolling_build_in_cur(
        self,
        cur: Any,
        tenant_id: UUID,
        consumer_group: str = BOOTSTRAP_SEED_CONSUMER_GROUP,
    ) -> UUID:
        await cur.execute(
            """
            SELECT build_id
              FROM supply_compilation_builds
             WHERE tenant_id = %s AND build_state = 'DRAFT_ROLLING'
             LIMIT 1
            """,
            (tenant_id,),
        )
        row = await cur.fetchone()
        if row is not None:
            bid = UUID(str(row[0]))
        else:
            candidate = uuid4()
            await cur.execute(
                """
                INSERT INTO supply_compilation_builds (
                    build_id, tenant_id, build_state, extractor_consumer_group
                )
                VALUES (%s, %s, 'DRAFT_ROLLING', %s)
                ON CONFLICT (tenant_id) WHERE build_state = 'DRAFT_ROLLING' DO NOTHING
                RETURNING build_id
                """,
                (candidate, tenant_id, consumer_group),
            )
            ins = await cur.fetchone()
            if ins is not None:
                bid = UUID(str(ins[0]))
            else:
                await cur.execute(
                    """
                    SELECT build_id
                      FROM supply_compilation_builds
                     WHERE tenant_id = %s AND build_state = 'DRAFT_ROLLING'
                     LIMIT 1
                    """,
                    (tenant_id,),
                )
                r2 = await cur.fetchone()
                bid = UUID(str(r2[0]))

        # Bind `#08` active corporate stationery draft pack onto rolling `build_id` (`053` FK verified!)
        await cur.execute("SELECT to_regclass('public.supply_template_pack_bindings')")
        reg = await cur.fetchone()
        if reg and reg[0] is not None:
            await cur.execute(
                """
                UPDATE supply_template_pack_bindings
                   SET build_id = %s
                 WHERE tenant_id = %s
                   AND is_active_draft = TRUE
                   AND cartridge_epoch_sha IS NULL
                   AND build_id IS NULL
                """,
                (bid, tenant_id),
            )
        return bid

    async def _find_rolling_build_id_readonly_in_cur(
        self,
        cur: Any,
        tenant_id: UUID,
    ) -> UUID | None:
        await cur.execute(
            """
            SELECT build_id
              FROM supply_compilation_builds
             WHERE tenant_id = %s AND build_state = 'DRAFT_ROLLING'
             LIMIT 1
            """,
            (tenant_id,),
        )
        row = await cur.fetchone()
        return UUID(str(row[0])) if row is not None else None

    async def _read_build_summary_in_cur(
        self,
        cur: Any,
        tenant_id: UUID,
        build_id: UUID | None,
    ) -> RollingBuildWorkspaceSummary:
        b_row = None
        if build_id is not None:
            await cur.execute(
                """
                SELECT build_state, extractor_consumer_group, compiled_family_count,
                       gate_g2_verified_count, oem_tuple_row_count, open_red_conflict_count,
                       progress_seq, updated_at_utc
                  FROM supply_compilation_builds
                 WHERE tenant_id = %s AND build_id = %s
                """,
                (tenant_id, build_id),
            )
            b_row = await cur.fetchone()
        await cur.execute(
            """
            SELECT epoch_code, trim(merkle_root_sha256)
              FROM supply_cartridge_epochs
             WHERE tenant_id = %s AND active_flag = TRUE
             LIMIT 1
            """,
            (tenant_id,),
        )
        ep_row = await cur.fetchone()
        await cur.execute(
            """
            SELECT COUNT(*)
              FROM supply_transactional_outbox
             WHERE tenant_id = %s
               AND event_type = ANY(%s)
               AND attempt_count < %s
               AND (status = 'PENDING' OR (status = 'LEASED' AND lease_expires_at < NOW()))
            """,
            (tenant_id, list(_COMPILER_EVENT_TYPES), MAX_COMPILER_OUTBOX_ATTEMPTS),
        )
        ob_cnt = int((await cur.fetchone() or (0,))[0])
        dirty_cnt = 0
        if build_id is not None:
            await cur.execute(
                """
                SELECT COUNT(*)
                  FROM supply_dirty_family_lowering_queue
                 WHERE tenant_id = %s AND build_id = %s AND queue_status = 'PENDING'
                """,
                (tenant_id, build_id),
            )
            dirty_cnt = int((await cur.fetchone() or (0,))[0])

        await cur.execute(
            """
            SELECT
                COUNT(*) FILTER (
                    WHERE EXISTS (
                        SELECT 1
                          FROM supply_ingestion_jobs j
                         WHERE j.tenant_id = s.tenant_id
                           AND j.artifact_id = s.artifact_id
                           AND j.status = 'COMMITTED_REGIME_1'
                           AND j.explicitly_excluded_by_steward = FALSE
                    )
                ),
                COUNT(*) FILTER (
                    WHERE NOT EXISTS (
                        SELECT 1
                          FROM supply_ingestion_jobs j
                         WHERE j.tenant_id = s.tenant_id
                           AND j.artifact_id = s.artifact_id
                           AND j.status = 'COMMITTED_REGIME_1'
                           AND j.explicitly_excluded_by_steward = FALSE
                    )
                )
              FROM supply_source_slices s
             WHERE s.tenant_id = %s AND s.slice_status = 'ACTIVE'
            """,
            (tenant_id,),
        )
        cs1_row = await cur.fetchone() or (0, 0)
        committed_slice_cnt = int(cs1_row[0] or 0)
        uncommitted_slice_cnt = int(cs1_row[1] or 0)
        is_persisted = build_id is not None and b_row is not None
        eff_bid_str = (
            str(build_id)
            if build_id is not None
            else str(uuid5(NAMESPACE_URL, f"uninitialized-preview-build:{tenant_id}"))
        )
        stage_readiness = await self._read_stage_readiness_in_cur(
            cur,
            tenant_id=tenant_id,
            build_id=build_id if is_persisted else None,
        )

        return RollingBuildWorkspaceSummary(
            tenant_id=str(tenant_id),
            build_id=eff_bid_str,
            build_state=str(b_row[0]) if b_row else "UNINITIALIZED_PREVIEW",
            extractor_consumer_group=str(b_row[1]) if b_row else BOOTSTRAP_SEED_CONSUMER_GROUP,
            active_epoch_code=str(ep_row[0]) if ep_row else None,
            active_epoch_merkle_root=str(ep_row[1]) if ep_row else None,
            compiled_family_count=int(b_row[2]) if b_row else 0,
            gate_g2_verified_count=int(b_row[3]) if b_row else 0,
            oem_tuple_row_count=int(b_row[4]) if b_row else 0,
            open_red_conflict_count=int(b_row[5]) if b_row else 0,
            pending_outbox_count=ob_cnt,
            pending_dirty_family_count=dirty_cnt,
            progress_seq=int(b_row[6]) if b_row else 1,
            updated_at_utc=_iso_or_now(b_row[7] if b_row else None),
            committed_cohort_slice_count=committed_slice_cnt,
            uncommitted_staged_slice_count=uncommitted_slice_cnt,
            is_persisted_build=is_persisted,
            stage_readiness=stage_readiness,
        )

    async def _read_stage_readiness_in_cur(
        self,
        cur: Any,
        *,
        tenant_id: UUID,
        build_id: UUID | None,
    ) -> CatalogStudioStageReadiness:
        """Reads all Catalog Studio stage readiness flags in 1 batched READ ONLY scalar query."""
        await cur.execute(
            """
            SELECT
                (
                    SELECT vertical_slug || '@' || pack_semver
                      FROM tenant_vertical_pack_bindings
                     WHERE tenant_id = %s AND binding_status = 'ACTIVE'
                     ORDER BY ratified_at_utc DESC
                     LIMIT 1
                ),
                (
                    SELECT COALESCE(
                               NULLIF(policy_payload_json->>'vertical_slug', ''),
                               NULLIF(market_profile_scope, '')
                           ) || CASE
                                    WHEN NULLIF(policy_payload_json->>'pack_semver', '') IS NOT NULL
                                    THEN '@' || (policy_payload_json->>'pack_semver')
                                    ELSE ''
                                END
                      FROM supply_tenant_band_b_policies
                     WHERE tenant_id = %s AND policy_domain = 'VERTICAL_PACK_RUNTIME_BINDINGS'
                     ORDER BY updated_at_utc DESC
                     LIMIT 1
                ),
                EXISTS (SELECT 1 FROM supply_normative_pt_curves WHERE tenant_id = %s AND worm_governance_event_id IS NOT NULL),
                EXISTS (SELECT 1 FROM supply_normative_corrosion_sources WHERE tenant_id = %s),
                EXISTS (SELECT 1 FROM supply_normative_flange_drillings WHERE tenant_id = %s),
                EXISTS (SELECT 1 FROM supply_statutory_kg_nodes WHERE tenant_id = %s),
                (
                    SELECT check_c8_verified
                      FROM supply_template_pack_bindings
                     WHERE tenant_id = %s
                       AND market_profile_scope = 'ALL_MARKETS'
                       AND is_active_draft = TRUE
                       AND cartridge_epoch_sha IS NULL
                     ORDER BY updated_at_utc DESC
                     LIMIT 1
                ),
                (
                    SELECT active_slots_json
                      FROM supply_template_pack_bindings
                     WHERE tenant_id = %s
                       AND market_profile_scope = 'ALL_MARKETS'
                       AND is_active_draft = TRUE
                       AND cartridge_epoch_sha IS NULL
                     ORDER BY updated_at_utc DESC
                     LIMIT 1
                ),
                (SELECT COUNT(*) FROM supply_statutory_cert_artifacts WHERE tenant_id = %s AND lifecycle_status <> 'SUPERSEDED'),
                (
                    SELECT COUNT(*)
                      FROM supply_statutory_cert_artifacts
                     WHERE tenant_id = %s
                       AND (
                           lifecycle_status IN ('SUSPENDED', 'EMERGENCY_REVOKED')
                           OR (lifecycle_status = 'ACTIVE' AND valid_until_date < CURRENT_DATE)
                       )
                ),
                (
                    SELECT COUNT(*)
                      FROM supply_statutory_cert_artifacts
                     WHERE tenant_id = %s
                       AND lifecycle_status = 'ACTIVE'
                       AND valid_until_date BETWEEN CURRENT_DATE AND CURRENT_DATE + INTERVAL '60 days'
                ),
                (
                    SELECT COUNT(*)
                      FROM supply_steward_curation_overlays
                     WHERE tenant_id = %s AND lifecycle_state = 'PENDING_SAFETY_COUNTERSIGN'
                ),
                (
                    SELECT COUNT(*)
                      FROM supply_pending_lane2_epoch_proposals
                     WHERE tenant_id = %s AND proposal_status = 'PENDING_SAFETY_COUNTERSIGN'
                ),
                (
                    SELECT COUNT(*)
                      FROM supply_physics_ir_nodes p
                     WHERE p.tenant_id = %s
                       AND p.pressure_basis_kind = 'HYDROSTATIC_TEST_ONLY'
                       AND p.is_active_row = TRUE
                       AND NOT EXISTS (
                           SELECT 1
                             FROM supply_steward_curation_overlays o
                            WHERE o.tenant_id = p.tenant_id
                              AND o.overlay_domain = 'PHYSICS_DIVISOR_AND_BOUND_PIN'
                              AND o.lifecycle_state = 'ACTIVE'
                              AND o.family_code = p.target_family_code
                              -- pg_safety_compiler_repository writes 'hydrotest_divisor:<key>'
                              AND o.target_field_path IN (
                                  p.scope_tuple_key, 'hydrotest_divisor:' || p.scope_tuple_key
                              )
                       )
                ),
                CASE
                    WHEN %s::uuid IS NULL THEN 0
                    ELSE (
                        SELECT COUNT(*)
                          FROM supply_reconciliation_conflict_tickets
                         WHERE tenant_id = %s AND build_id = %s AND status = 'OPEN'
                    )
                END,
                CASE
                    WHEN %s::uuid IS NULL THEN 0
                    ELSE (
                        SELECT COUNT(*)
                          FROM supply_compiled_family_grammars g
                         WHERE g.tenant_id = %s
                           AND g.build_id = %s
                           AND NOT EXISTS (
                               SELECT 1
                                 FROM supply_family_safety_envelope_approvals a
                                WHERE a.tenant_id = g.tenant_id
                                  AND a.build_id = g.build_id
                                  AND a.family_code = g.family_code
                                  AND a.variant_partition_key = g.variant_partition_key
                           )
                    )
                END,
                CASE
                    WHEN %s::uuid IS NULL THEN 0
                    ELSE (
                        SELECT COUNT(*)
                          FROM supply_compiler_diagnostic_proposals
                         WHERE tenant_id = %s AND build_id = %s AND status = 'OPEN'
                    )
                END,
                (
                    SELECT COUNT(*)
                      FROM supply_brochure_gap_tickets
                     WHERE tenant_id = %s AND resolution_disposition = 'OPEN_INSPECT_BROCHURE'
                ),
                (
                    SELECT COUNT(*)
                      FROM supply_field_override_nominations
                     WHERE tenant_id = %s AND review_status = 'OPEN_IN_STEWARD_INBOX'
                ),
                (
                    SELECT COUNT(*)
                      FROM supply_catalog_feedback_notes
                     WHERE tenant_id = %s AND triage_status = 'OPEN_IN_STEWARD_INBOX'
                ),
                (
                    SELECT COUNT(*)
                      FROM supply_governance_proposals
                     WHERE tenant_id = %s
                       AND proposal_kind = 'VERTICAL_PACK_BINDING'
                       AND proposal_status = 'PENDING_COUNTERSIGN'
                ),
                (
                    SELECT COUNT(*)
                      FROM supply_normative_pack_drafts
                     WHERE tenant_id = %s AND draft_status = 'PROVEN_READY_FOR_PEER'
                ),
                ARRAY(
                    SELECT material_code
                      FROM supply_material_cost_proxy_tiers
                     WHERE tenant_id = %s
                     ORDER BY cost_proxy_rank ASC, material_lexorank ASC
                     LIMIT 19
                )
            """,
            (
                tenant_id,
                tenant_id,
                tenant_id,
                tenant_id,
                tenant_id,
                tenant_id,
                tenant_id,
                tenant_id,
                tenant_id,
                tenant_id,
                tenant_id,
                tenant_id,
                tenant_id,
                tenant_id,
                build_id,
                tenant_id,
                build_id,
                build_id,
                tenant_id,
                build_id,
                build_id,
                tenant_id,
                build_id,
                tenant_id,
                tenant_id,
                tenant_id,
                tenant_id,
                tenant_id,
                tenant_id,
            ),
        )
        r = await cur.fetchone()
        if not r:
            return CatalogStudioStageReadiness()
        active_pack = str(r[0]) if r[0] else (str(r[1]) if r[1] else None)
        bound = bool(active_pack)
        all_ratified = bound and bool(r[2]) and bool(r[3]) and bool(r[4]) and bool(r[5])
        c8_passed = True if r[6] is None else bool(r[6])
        slots_obj = r[7]
        if isinstance(slots_obj, str):
            try:
                slots_obj = json.loads(slots_obj)
            except ValueError:
                slots_obj = None
        verified_anchors = len(slots_obj) if isinstance(slots_obj, (dict, list)) else 6
        pending_safety = int(r[11] or 0)
        pending_epoch = int(r[12] or 0)
        unpinned_hydro = int(r[13] or 0)
        open_conflicts = int(r[14] or 0)
        unsigned_envelopes = int(r[15] or 0)
        open_diags = int(r[16] or 0)
        open_gaps = int(r[17] or 0)
        open_noms = int(r[18] or 0)
        open_fb = int(r[19] or 0)
        raw_mats = r[22] or ()
        mat_preview = tuple(str(m) for m in raw_mats if m)
        return CatalogStudioStageReadiness(
            vertical_pack_bound=bound,
            active_pack_ref=active_pack,
            all_packs_ratified=all_ratified,
            stationery_c8_passed=c8_passed,
            stationery_verified_anchors=verified_anchors,
            stationery_required_anchors=6,
            statutory_cert_count=int(r[8] or 0),
            expired_or_revoked_cert_count=int(r[9] or 0),
            expiring_soon_cert_count=int(r[10] or 0),
            safety_red_queue_count=(
                pending_safety + pending_epoch + unpinned_hydro + open_conflicts + unsigned_envelopes
            ),
            steward_amber_queue_count=(open_diags + open_gaps + open_noms + open_fb),
            pending_pack_proposal_count=int(r[20] or 0),
            pending_normative_draft_count=int(r[21] or 0),
            unpinned_hydrotest_count=unpinned_hydro,
            open_safety_conflict_count=open_conflicts,
            unsigned_safety_envelope_count=unsigned_envelopes,
            open_diagnostic_count=open_diags,
            open_brochure_gap_count=open_gaps,
            material_pick_order_preview=mat_preview,
        )

    async def get_or_create_rolling_build_summary(
        self,
        tenant_id: UUID,
    ) -> RollingBuildWorkspaceSummary:
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                bid = await self._ensure_rolling_build_in_cur(cur, tenant_id)
                return await self._read_build_summary_in_cur(cur, tenant_id, bid)

    async def rotate_new_copy_on_write_build_async(
        self,
        tenant_id: UUID,
        *,
        source_build_id: UUID | None = None,
    ) -> UUID:
        """Rotates the active `DRAFT_ROLLING` build workspace via copy-on-write (`007.sql`)."""
        new_build_id = uuid4()
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                if source_build_id is not None:
                    eff_source: UUID | None = source_build_id
                else:
                    await cur.execute(
                        """
                        SELECT build_id
                          FROM supply_compilation_builds
                         WHERE tenant_id = %s
                         ORDER BY (build_state = 'DRAFT_ROLLING') DESC, created_at_utc DESC
                         LIMIT 1
                        """,
                        (tenant_id,),
                    )
                    row = await cur.fetchone()
                    eff_source = UUID(str(row[0])) if row is not None else None

                await cur.execute(
                    """
                    UPDATE supply_compilation_builds
                       SET build_state = 'SUPERSEDED_ARCHIVED',
                           updated_at_utc = NOW()
                     WHERE tenant_id = %s AND build_state = 'DRAFT_ROLLING'
                    """,
                    (tenant_id,),
                )
                if eff_source is None:
                    await cur.execute(
                        """
                        INSERT INTO supply_compilation_builds (
                            build_id, tenant_id, build_state, extractor_consumer_group
                        )
                        VALUES (%s, %s, 'DRAFT_ROLLING', %s)
                        """,
                        (new_build_id, tenant_id, BOOTSTRAP_SEED_CONSUMER_GROUP),
                    )
                else:
                    await cur.execute(
                        """
                        INSERT INTO supply_compilation_builds (
                            build_id, tenant_id, parent_epoch_id, build_state,
                            extractor_consumer_group, compiled_family_count,
                            open_red_conflict_count, gate_g2_verified_count,
                            oem_tuple_row_count, progress_seq
                        )
                        SELECT %s, tenant_id, parent_epoch_id, 'DRAFT_ROLLING',
                               extractor_consumer_group, compiled_family_count,
                               open_red_conflict_count, gate_g2_verified_count,
                               oem_tuple_row_count, progress_seq + 1
                          FROM supply_compilation_builds
                         WHERE tenant_id = %s AND build_id = %s
                        """,
                        (new_build_id, tenant_id, eff_source),
                    )
                    await cur.execute(
                        """
                        INSERT INTO supply_build_family_slots (
                            tenant_id, build_id, family_code, variant_partition_key,
                            ast_origin_build_id, disposition, slot_hash_sha256,
                            morphology_archetype, authority_tier, gate_g2_passed,
                            gate_g2_sample_count, open_conflict_count, oem_row_count, source_slice_ids
                        )
                        SELECT tenant_id, %s, family_code, variant_partition_key,
                               COALESCE(ast_origin_build_id, build_id),
                               'CARRY_FORWARD_PRIOR_EPOCH',
                               slot_hash_sha256, morphology_archetype, authority_tier,
                               gate_g2_passed, gate_g2_sample_count, open_conflict_count,
                               oem_row_count, source_slice_ids
                          FROM supply_build_family_slots
                         WHERE tenant_id = %s AND build_id = %s
                        """,
                        (new_build_id, tenant_id, eff_source),
                    )
                    await cur.execute(
                        """
                        INSERT INTO supply_compiled_family_grammars (
                            tenant_id, build_id, family_code, variant_partition_key,
                            display_title, authority_tier, morphology_archetype,
                            printed_prefix_token, slot_delimiter,
                            use_common_host_slots, fallback_text_synth_enabled,
                            grammar_ast_json, reduced_domain_summary_json,
                            gate_g2_passed, gate_g2_total_samples, gate_g2_passed_samples,
                            gate_g2_proof_samples_json, primary_artifact_id, primary_filename,
                            primary_page_number, primary_anchor_id, primary_bbox_bps_json, ast_sha256
                        )
                        SELECT tenant_id, %s, family_code, variant_partition_key,
                               display_title, authority_tier, morphology_archetype,
                               printed_prefix_token, slot_delimiter,
                               use_common_host_slots, fallback_text_synth_enabled,
                               grammar_ast_json, reduced_domain_summary_json,
                               gate_g2_passed, gate_g2_total_samples, gate_g2_passed_samples,
                               gate_g2_proof_samples_json, primary_artifact_id, primary_filename,
                               primary_page_number, primary_anchor_id, primary_bbox_bps_json, ast_sha256
                          FROM supply_compiled_family_grammars
                         WHERE tenant_id = %s AND build_id = %s
                        """,
                        (new_build_id, tenant_id, eff_source),
                    )
                await cur.execute("SELECT public.supply_post_dml_wal_lsn()")
                lsn_row = await cur.fetchone()
                self._last_wal_lsn = str(lsn_row[0]) if (lsn_row and lsn_row[0] is not None) else None
        return new_build_id

    async def get_rolling_build_summary_readonly(
        self,
        tenant_id: UUID,
        *,
        build_id: UUID | None = None,
    ) -> RollingBuildWorkspaceSummary:
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                if build_id is not None:
                    await self._assert_build_exists_in_cur(cur, tenant_id, build_id)
                    eff_bid: UUID | None = build_id
                else:
                    eff_bid = await self._find_rolling_build_id_readonly_in_cur(cur, tenant_id)
                return await self._read_build_summary_in_cur(cur, tenant_id, eff_bid)

    async def _load_slice_context_and_anchors(
        self,
        *,
        tenant_id: UUID,
        slice_id: UUID,
        outbox_seq: int | None = None,
        lease_token: int | None = None,
        family_epoch: int | None = None,
    ) -> tuple[SliceExtractionContext, tuple[PdfSpatialAnchorRecord, ...]] | None:
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT s.slice_id, s.artifact_id, a.original_filename, s.extraction_gen,
                           s.target_family_code, s.variant_partition_key, s.slice_role,
                           s.market_scope_tags, s.authority_matrix_json, s.unit_indices,
                           s.family_selector_hint, s.slice_status
                      FROM supply_source_slices s
                      JOIN supply_source_artifacts a
                        ON a.tenant_id = s.tenant_id AND a.artifact_id = s.artifact_id
                     WHERE s.tenant_id = %s AND s.slice_id = %s
                       AND EXISTS (
                           SELECT 1
                             FROM supply_ingestion_jobs j
                            WHERE j.tenant_id = s.tenant_id
                              AND j.artifact_id = s.artifact_id
                              AND j.status = 'COMMITTED_REGIME_1'
                              AND j.explicitly_excluded_by_steward = FALSE
                       )
                    """,
                    (tenant_id, slice_id),
                )
                s_row = await cur.fetchone()
                if s_row is None or str(s_row[11] or "") != "ACTIVE":
                    return None

                art_uuid = UUID(str(s_row[1]))
                ext_gen = int(s_row[3])
                u_indices = tuple(int(u) for u in (s_row[9] or ()))
                mat_dict = as_json_dict(s_row[8])
                mask = extract_active_authority_domains_mask(mat_dict)
                role_str = str(s_row[6])
                raw_scope_tags = s_row[7]
                first_scope = (
                    str(raw_scope_tags[0]).strip().upper()
                    if isinstance(raw_scope_tags, (list, tuple)) and raw_scope_tags
                    else str(raw_scope_tags or MarketScopeTag.GLOBAL_ALL.value).strip().upper()
                )
                ms = (
                    MarketScopeTag(first_scope)
                    if first_scope in MarketScopeTag._value2member_map_
                    else MarketScopeTag.GLOBAL_ALL
                )

                # `052.sql` invariant: filter `is_active_anchor = TRUE` + exact slice `unit_indices` in SQL!
                u_arr = list(u_indices)
                await cur.execute(
                    """
                    SELECT anchor_id, block_lexorank, anchor_kind,
                           COALESCE(x0_bps, 0), COALESCE(y0_bps, 0),
                           COALESCE(x1_bps, 10000), COALESCE(y1_bps, 10000),
                           optical_conf_bps, coord_payload, unit_index
                      FROM supply_coordinate_anchors
                     WHERE tenant_id = %s
                       AND artifact_id = %s
                       AND extraction_gen = %s
                       AND is_active_anchor = TRUE
                       AND (
                               cardinality(%s::smallint[]) = 0
                            OR unit_index = ANY(%s::smallint[])
                            OR unit_index = 0
                       )
                     ORDER BY unit_index ASC, block_lexorank ASC
                     LIMIT 2500
                    """,
                    (tenant_id, art_uuid, ext_gen, u_arr, u_arr),
                )
                anc_rows = await cur.fetchall()

                unit_blob_uris: list[tuple[int, str]] = []
                if self._blob_vault is not None:
                    await cur.execute(
                        """
                        SELECT DISTINCT ON (r.unit_index) r.unit_index, c.anchors_blob_uri
                          FROM supply_artifact_unit_refs r
                          JOIN supply_page_extraction_cache c
                            ON c.tenant_id = r.tenant_id
                           AND c.unit_sha256 = r.unit_sha256
                         WHERE r.tenant_id = %s
                           AND r.artifact_id = %s
                           AND r.extraction_gen = %s
                           AND r.is_active_ref = TRUE
                           AND (
                                   cardinality(%s::smallint[]) = 0
                                OR r.unit_index = ANY(%s::smallint[])
                           )
                         ORDER BY r.unit_index ASC, c.normalizer_version DESC
                        """,
                        (tenant_id, art_uuid, ext_gen, u_arr, u_arr),
                    )
                    unit_blob_uris = [
                        (int(ur[0]), str(ur[1]))
                        for ur in await cur.fetchall()
                        if ur[1] and str(ur[1]).startswith("blob://")
                    ]

        # Hydrate full `.anchors.json.zst` `cells[]` & `borderless_kv_rows` outside DB transaction (`0` held connections!)
        sidecar_by_unit_lexo: dict[tuple[int, str], dict[str, Any]] = {}
        if self._blob_vault is not None and unit_blob_uris:
            sem = asyncio.Semaphore(8)

            async def _fetch_unit_sidecar(u_no: int, uri: str) -> tuple[int, list[dict[str, Any]]]:
                without_scheme = uri[len("blob://") :]
                container_name, sep, blob_name = without_scheme.partition("/")
                if not sep or not container_name or not blob_name:
                    return u_no, []
                async with sem:
                    try:
                        zst_bytes = await self._blob_vault.get_claim_check_bytes(  # type: ignore[union-attr]
                            container_name=container_name,
                            blob_name=blob_name,
                            tenant_id=tenant_id,
                        )
                        parsed_sidecar = json.loads(
                            zstd.ZstdDecompressor().decompress(zst_bytes).decode("utf-8")
                        )
                        return u_no, list(parsed_sidecar.get("anchors") or [])
                    except Exception as exc:
                        _LOGGER.warning("Sidecar anchor read skipped (%s/%s): %s", container_name, blob_name, exc)
                        return u_no, []

            fetched_pages = await asyncio.gather(
                *(_fetch_unit_sidecar(u_no, uri) for u_no, uri in unit_blob_uris)
            )
            for u_no, blk_list in fetched_pages:
                for blk in blk_list:
                    if isinstance(blk, Mapping) and blk.get("block_lexorank"):
                        sidecar_by_unit_lexo[(u_no, str(blk["block_lexorank"]))] = dict(blk)

        unit_set = set(u_indices)
        anchors: list[PdfSpatialAnchorRecord] = []
        for ar in anc_rows:
            u_idx = int(ar[9])
            if unit_set and u_idx != 0 and u_idx not in unit_set:
                continue
            eff_u = max(1, u_idx)
            lexo = str(ar[1])
            cp = as_json_dict(ar[8])
            sc = sidecar_by_unit_lexo.get((eff_u, lexo), {})
            kind_s = str(ar[2])
            kind = (
                PdfAnchorKind(kind_s)
                if kind_s in PdfAnchorKind._value2member_map_
                else PdfAnchorKind.PDF_PROSE_BLOCK
            )
            arch_raw = str(sc.get("primary_archetype") or cp.get("primary_archetype") or "")
            arch = (
                TableArchetypeHint(arch_raw)
                if arch_raw in TableArchetypeHint._value2member_map_
                else None
            )
            raw_cells = tuple(
                dict(c) for c in (sc.get("cells") or ()) if isinstance(c, Mapping)
            )
            raw_kv = tuple(
                (str(r[0]), str(r[1]))
                for r in (sc.get("borderless_kv_rows") or ())
                if isinstance(r, (list, tuple)) and len(r) >= 2
            )
            md_full = str(
                sc.get("markdown_preview")
                or cp.get("markdown_preview")
                or cp.get("text")
                or ""
            )
            x0, y0, x1, y1 = int(ar[3]), int(ar[4]), int(ar[5]), int(ar[6])
            anchors.append(
                PdfSpatialAnchorRecord(
                    anchor_id=str(ar[0]),
                    block_lexorank=lexo,
                    anchor_kind=kind,
                    bbox_bps=NormalizedBBoxBps(
                        x0_bps=max(0, min(x0, 10000)),
                        y0_bps=max(0, min(y0, 10000)),
                        x1_bps=max(x0, min(x1, 10000)),
                        y1_bps=max(y0, min(y1, 10000)),
                    ),
                    optical_conf_bps=int(ar[7]),
                    content_angle_cdeg=int(sc.get("content_angle_cdeg") or 0),
                    span_angle_cdeg=int(sc.get("span_angle_cdeg") or 0),
                    markdown_preview=md_full,
                    glyph_premise_sha256=str(
                        sc.get("glyph_premise_sha256")
                        or cp.get("glyph_premise_sha256")
                        or canonical_json_sha256([str(ar[0]), x0, y0, x1, y1])
                    ),
                    row_count=int(sc.get("row_count") or cp.get("row_count") or 0),
                    col_count=int(sc.get("col_count") or cp.get("col_count") or 0),
                    has_merged_spans=bool(sc.get("has_merged_spans") or cp.get("has_merged_spans") or False),
                    primary_archetype=arch,
                    table_label=str(sc["table_label"]) if sc.get("table_label") else (str(cp["table_label"]) if cp.get("table_label") else None),
                    continuation_candidate=bool(sc.get("continuation_candidate") or cp.get("continuation_candidate") or False),
                    is_engineering_footnote=bool(sc.get("is_engineering_footnote") or cp.get("is_engineering_footnote") or False),
                    html_table_preview=str(sc["html_table_preview"]) if sc.get("html_table_preview") else None,
                    is_visual_figure=bool(sc.get("is_visual_figure") or cp.get("is_visual_figure") or False),
                    heading_level=int(sc.get("heading_level") or cp.get("heading_level") or 0),
                    unit_index=eff_u,
                    cells=raw_cells,
                    borderless_kv_rows=raw_kv,
                )
            )

        ctx = SliceExtractionContext(
            tenant_id=tenant_id,
            slice_id=UUID(str(s_row[0])),
            artifact_id=art_uuid,
            original_filename=str(s_row[2]),
            extraction_gen=ext_gen,
            target_family_code=str(s_row[4]).strip().upper(),
            variant_partition_key=str(s_row[5] or "ROOT").strip().upper(),
            c_tier=normalize_compiler_authority_tier(role_str),
            slice_role=role_str,
            market_scope=ms,
            edition_rank=1,
            active_authority_domains_mask=tuple(mask),
            unit_indices=u_indices,
            outbox_seq=outbox_seq,
            lease_token=lease_token,
            family_epoch=family_epoch,
            family_selector_hint=str(s_row[10]) if s_row[10] else None,
        )
        return ctx, tuple(anchors)

    async def _persist_slice_bundle_in_cur(
        self,
        cur: Any,
        *,
        tenant_id: UUID,
        build_id: UUID,
        slice_ctx: SliceExtractionContext,
        bundle: ExtractedSliceDomainBundle,
    ) -> set[tuple[str, str]]:
        prov = bundle.primary_provenance
        anc_uuid = UUID(prov.anchor_id) if (prov and prov.anchor_id) else None
        bbox_json = json.dumps(
            prov.to_bbox_dict() if prov else {"x0_bps": 0, "y0_bps": 0, "x1_bps": 10000, "y1_bps": 10000},
            separators=(",", ":"),
        )
        storage_dict = bundle.to_storage_dict()
        bundle_sha = canonical_json_sha256(storage_dict)

        await cur.execute(
            """
            INSERT INTO supply_extracted_slice_irs (
                slice_ir_id, tenant_id, slice_id, artifact_id, extraction_gen,
                consumer_group, target_family_code, variant_partition_key, c_tier,
                slice_role, market_scope, active_domains_mask, extracted_bundle_json,
                bundle_sha256, primary_page_number, primary_anchor_id, primary_bbox_bps_json
            )
            VALUES (
                %s, %s, %s, %s, %s,
                %s, %s, %s, %s,
                %s, %s, %s, %s::jsonb,
                %s, %s, %s, %s::jsonb
            )
            ON CONFLICT (tenant_id, slice_id, extraction_gen, consumer_group) DO UPDATE
               SET extracted_bundle_json = EXCLUDED.extracted_bundle_json,
                   bundle_sha256         = EXCLUDED.bundle_sha256,
                   primary_anchor_id     = EXCLUDED.primary_anchor_id,
                   primary_bbox_bps_json = EXCLUDED.primary_bbox_bps_json
            """,
            (
                uuid4(),
                tenant_id,
                slice_ctx.slice_id,
                slice_ctx.artifact_id,
                slice_ctx.extraction_gen,
                bundle.consumer_group,
                bundle.target_family_code,
                bundle.variant_partition_key,
                slice_ctx.c_tier,
                slice_ctx.slice_role,
                slice_ctx.market_scope.value,
                list(slice_ctx.active_authority_domains_mask),
                json.dumps(storage_dict, separators=(",", ":"), default=str),
                bundle_sha,
                prov.page_number if prov else 1,
                anc_uuid,
                bbox_json,
            ),
        )

        for edge in bundle.dependency_edges:
            await cur.execute(
                """
                INSERT INTO supply_family_dependency_edges (
                    edge_id, tenant_id, build_id, from_family_code,
                    to_family_code, dependency_kind, rationale
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (tenant_id, build_id, from_family_code, to_family_code, dependency_kind)
                DO NOTHING
                """,
                (
                    uuid4(),
                    tenant_id,
                    build_id,
                    edge.from_family_code,
                    edge.to_family_code,
                    edge.dependency_kind,
                    edge.rationale,
                ),
            )

        await cur.execute(
            """
            SELECT from_family_code, to_family_code, dependency_kind, rationale
              FROM supply_family_dependency_edges
             WHERE tenant_id = %s AND build_id = %s
            """,
            (tenant_id, build_id),
        )
        all_edges = [
            ExtractedDependencyEdgeSpec(
                from_family_code=str(r[0]),
                to_family_code=str(r[1]),
                dependency_kind=str(r[2]),
                rationale=str(r[3] or ""),
            )
            for r in await cur.fetchall()
        ]
        affected = _expand_reverse_blast_radius(
            {(bundle.target_family_code, bundle.variant_partition_key)},
            all_edges,
        )
        seq_list = [slice_ctx.outbox_seq] if slice_ctx.outbox_seq is not None else []
        for fam_c, part_k in sorted(affected):
            await cur.execute(
                """
                INSERT INTO supply_dirty_family_lowering_queue (
                    tenant_id, build_id, family_code, variant_partition_key,
                    trigger_reason, source_outbox_seqs, queue_status, enqueued_at_utc
                )
                VALUES (%s, %s, %s, %s, %s, %s::bigint[], 'PENDING', NOW())
                ON CONFLICT (tenant_id, build_id, family_code, variant_partition_key) DO UPDATE
                   SET queue_status       = 'PENDING',
                       dirty_gen          = supply_dirty_family_lowering_queue.dirty_gen + 1,
                       trigger_reason     = EXCLUDED.trigger_reason,
                       enqueued_at_utc    = NOW(),
                       last_error_detail  = NULL
                """,
                (
                    tenant_id,
                    build_id,
                    fam_c,
                    part_k,
                    f"SLICE_DELTA:{slice_ctx.target_family_code}",
                    seq_list,
                ),
            )
        return affected

    async def run_salsa_compiler_drain(
        self,
        tenant_id: UUID,
        *,
        extractor_port: CatalogSliceExtractorPort,
        worker_id: str = "compiler-worker",
        bootstrap_from_active_slices_if_empty: bool = True,
        force_reextract_active_slices: bool = False,
        max_outbox_events: int = 250,
    ) -> CompilerDrainRunReport:
        cg = extractor_port.consumer_group
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                build_id = await self._ensure_rolling_build_in_cur(cur, tenant_id, cg)
                # Quarantine exhausted poison-pill outbox rows (`attempt_count >= MAX_COMPILER_OUTBOX_ATTEMPTS`)
                await cur.execute(
                    """
                    UPDATE supply_transactional_outbox
                       SET status = 'DEAD_LETTER',
                           lease_expires_at = NULL
                     WHERE tenant_id = %s
                       AND event_type = ANY(%s)
                       AND attempt_count >= %s
                       AND (status = 'PENDING' OR (status = 'LEASED' AND lease_expires_at IS NOT NULL AND lease_expires_at < NOW()))
                    """,
                    (tenant_id, list(_COMPILER_EVENT_TYPES), MAX_COMPILER_OUTBOX_ATTEMPTS),
                )

        claimed = 0
        applied = 0
        skipped = 0
        seeded = 0

        # Queue 1: Claim runnable outbox events in waves via `FOR UPDATE SKIP LOCKED`
        while claimed < max_outbox_events:
            batch_limit = min(50, max_outbox_events - claimed)
            async with tenant_scoped_tx(self._pool, tenant_id) as conn:
                async with conn.cursor() as cur:
                    await cur.execute(
                        """
                        WITH candidates AS (
                            SELECT outbox_seq
                              FROM supply_transactional_outbox
                             WHERE tenant_id = %s
                               AND event_type = ANY(%s)
                               AND attempt_count < %s
                               AND (
                                       status = 'PENDING'
                                    OR (status = 'LEASED' AND lease_expires_at IS NOT NULL AND lease_expires_at < NOW())
                               )
                             ORDER BY created_at_utc ASC, outbox_seq ASC
                             LIMIT %s
                             FOR UPDATE SKIP LOCKED
                        )
                        UPDATE supply_transactional_outbox o
                           SET status           = 'LEASED',
                               lease_owner      = %s,
                               lease_token      = nextval('supply_outbox_lease_token_seq'),
                               lease_expires_at = NOW() + INTERVAL '120 seconds',
                               attempt_count    = o.attempt_count + 1
                          FROM candidates c
                         WHERE o.outbox_seq = c.outbox_seq
                        RETURNING o.outbox_seq, trim(o.event_idempotency_key), o.event_type,
                                  o.target_family_code, o.family_epoch, o.slice_id, o.lease_token,
                                  o.payload_json
                        """,
                        (
                            tenant_id,
                            list(_COMPILER_EVENT_TYPES),
                            MAX_COMPILER_OUTBOX_ATTEMPTS,
                            batch_limit,
                            worker_id,
                        ),
                    )
                    leased_rows = await cur.fetchall()

            if not leased_rows:
                break

            for lr in leased_rows:
                claimed += 1
                ob_seq = int(lr[0])
                idem_key = str(lr[1]).lower()
                ev_type = str(lr[2])
                raw_target_fam = str(lr[3]).strip().upper()
                target_fam = (
                    extractor_port.resolve_canonical_family_code(raw_target_fam)
                    if isinstance(extractor_port, BrochureSpatialSliceExtractorAdapter)
                    else raw_target_fam
                )
                fam_ep = int(lr[4])
                sl_uuid = UUID(str(lr[5])) if lr[5] is not None else None
                l_tok = int(lr[6])
                payload_dict = as_json_dict(lr[7])
                dirty_unit_hashes = tuple(
                    str(h)
                    for h in (payload_dict.get("dirty_added_or_modified_units") or ())
                    if h
                )

                # Check WORM `supply_consumer_inbox` first (`002.sql` — `UPDATE/DELETE` revoked!)
                async with tenant_scoped_tx(self._pool, tenant_id) as conn:
                    async with conn.cursor() as cur:
                        await cur.execute(
                            """
                            SELECT 1
                              FROM supply_consumer_inbox
                             WHERE consumer_group = %s AND event_idempotency_key = %s
                            """,
                            (cg, idem_key),
                        )
                        already_in_inbox = (await cur.fetchone()) is not None
                        if already_in_inbox:
                            await cur.execute(
                                """
                                UPDATE supply_transactional_outbox
                                   SET status = 'PROCESSED',
                                       lease_expires_at = NULL,
                                       processed_at = NOW()
                                 WHERE tenant_id = %s AND outbox_seq = %s AND lease_token = %s
                                """,
                                (tenant_id, ob_seq, l_tok),
                            )
                            skipped += 1
                            continue

                if sl_uuid is None or ev_type in (
                    SubstrateDeltaEventKind.STEWARD_POLICY_OR_OVERLAY_PINNED.value,
                    SubstrateDeltaEventKind.STATUTORY_CERT_CHANGED.value,
                    SubstrateDeltaEventKind.NORMATIVE_PACK_RATIFIED.value,
                ):
                    async with tenant_scoped_tx(self._pool, tenant_id) as conn:
                        async with conn.cursor() as cur:
                            await cur.execute(
                                """
                                INSERT INTO supply_consumer_inbox (
                                    consumer_group, event_idempotency_key, tenant_id, outbox_seq, outcome_status
                                )
                                VALUES (%s, %s, %s, %s, 'APPLIED_DELTA')
                                ON CONFLICT (consumer_group, event_idempotency_key) DO NOTHING
                                """,
                                (cg, idem_key, tenant_id, ob_seq),
                            )
                            if target_fam:
                                await cur.execute(
                                    """
                                    INSERT INTO supply_dirty_family_lowering_queue (
                                        tenant_id, build_id, family_code, variant_partition_key,
                                        trigger_reason, source_outbox_seqs, queue_status
                                    )
                                    VALUES (%s, %s, %s, 'ROOT', %s, %s::bigint[], 'PENDING')
                                    ON CONFLICT (tenant_id, build_id, family_code, variant_partition_key) DO UPDATE
                                       SET queue_status = 'PENDING',
                                           dirty_gen = supply_dirty_family_lowering_queue.dirty_gen + 1,
                                           enqueued_at_utc = NOW(),
                                           last_error_detail = NULL
                                    """,
                                    (tenant_id, build_id, target_fam, ev_type, [ob_seq]),
                                )
                            await cur.execute(
                                """
                                UPDATE supply_transactional_outbox
                                   SET status = 'PROCESSED', lease_expires_at = NULL, processed_at = NOW()
                                 WHERE tenant_id = %s AND outbox_seq = %s AND lease_token = %s
                                """,
                                (tenant_id, ob_seq, l_tok),
                            )
                            applied += 1
                    continue

                loaded = await self._load_slice_context_and_anchors(
                    tenant_id=tenant_id,
                    slice_id=sl_uuid,
                    outbox_seq=ob_seq,
                    lease_token=l_tok,
                    family_epoch=fam_ep,
                )
                if loaded is None:
                    async with tenant_scoped_tx(self._pool, tenant_id) as conn:
                        async with conn.cursor() as cur:
                            await cur.execute(
                                """
                                INSERT INTO supply_consumer_inbox (
                                    consumer_group, event_idempotency_key, tenant_id, outbox_seq, outcome_status
                                )
                                VALUES (%s, %s, %s, %s, 'SKIPPED_ZERO_AUTHORITY')
                                ON CONFLICT (consumer_group, event_idempotency_key) DO NOTHING
                                """,
                                (cg, idem_key, tenant_id, ob_seq),
                            )
                            if target_fam:
                                await cur.execute(
                                    """
                                    INSERT INTO supply_dirty_family_lowering_queue (
                                        tenant_id, build_id, family_code, variant_partition_key,
                                        trigger_reason, source_outbox_seqs, queue_status
                                    )
                                    VALUES (%s, %s, %s, 'ROOT', 'SLICE_INACTIVE_OR_RETIRED', %s::bigint[], 'PENDING')
                                    ON CONFLICT (tenant_id, build_id, family_code, variant_partition_key) DO UPDATE
                                       SET queue_status = 'PENDING',
                                           dirty_gen = supply_dirty_family_lowering_queue.dirty_gen + 1,
                                           enqueued_at_utc = NOW(),
                                           last_error_detail = NULL
                                    """,
                                    (tenant_id, build_id, target_fam, [ob_seq]),
                                )
                            await cur.execute(
                                """
                                UPDATE supply_transactional_outbox
                                   SET status = 'PROCESSED', lease_expires_at = NULL, processed_at = NOW()
                                 WHERE tenant_id = %s AND outbox_seq = %s AND lease_token = %s
                                """,
                                (tenant_id, ob_seq, l_tok),
                            )
                            skipped += 1
                    continue

                s_ctx, anchors = loaded
                bundle = await extractor_port.extract_slice_domain_ir(
                    slice_ctx=s_ctx,
                    dirty_unit_hashes=dirty_unit_hashes,
                    full_footnote_anchors=anchors,
                )

                async with tenant_scoped_tx(self._pool, tenant_id) as conn:
                    async with conn.cursor() as cur:
                        await cur.execute(
                            """
                            INSERT INTO supply_consumer_inbox (
                                consumer_group, event_idempotency_key, tenant_id, outbox_seq, outcome_status
                            )
                            VALUES (%s, %s, %s, %s, 'APPLIED_DELTA')
                            ON CONFLICT (consumer_group, event_idempotency_key) DO NOTHING
                            RETURNING outbox_seq
                            """,
                            (cg, idem_key, tenant_id, ob_seq),
                        )
                        if await cur.fetchone() is not None:
                            await self._persist_slice_bundle_in_cur(
                                cur,
                                tenant_id=tenant_id,
                                build_id=build_id,
                                slice_ctx=s_ctx,
                                bundle=bundle,
                            )
                            applied += 1
                        else:
                            skipped += 1
                        await cur.execute(
                            """
                            UPDATE supply_transactional_outbox
                               SET status = 'PROCESSED', lease_expires_at = NULL, processed_at = NOW()
                             WHERE tenant_id = %s AND outbox_seq = %s AND lease_token = %s
                            """,
                            (tenant_id, ob_seq, l_tok),
                        )

        # Bootstrap any unextracted (or force-reextract all) `ACTIVE` slices in `supply_source_slices`
        if force_reextract_active_slices or bootstrap_from_active_slices_if_empty:
            async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
                async with conn.cursor() as cur:
                    if force_reextract_active_slices:
                        await cur.execute(
                            """
                            SELECT s.slice_id
                              FROM supply_source_slices s
                             WHERE s.tenant_id = %s
                               AND s.slice_status = 'ACTIVE'
                               AND EXISTS (
                                   SELECT 1
                                     FROM supply_ingestion_jobs j
                                    WHERE j.tenant_id = s.tenant_id
                                      AND j.artifact_id = s.artifact_id
                                      AND j.status = 'COMMITTED_REGIME_1'
                                      AND j.explicitly_excluded_by_steward = FALSE
                               )
                             ORDER BY s.target_family_code ASC, s.slice_id ASC
                            """,
                            (tenant_id,),
                        )
                    else:
                        await cur.execute(
                            """
                            SELECT s.slice_id
                              FROM supply_source_slices s
                             WHERE s.tenant_id = %s
                               AND s.slice_status = 'ACTIVE'
                               AND EXISTS (
                                   SELECT 1
                                     FROM supply_ingestion_jobs j
                                    WHERE j.tenant_id = s.tenant_id
                                      AND j.artifact_id = s.artifact_id
                                      AND j.status = 'COMMITTED_REGIME_1'
                                      AND j.explicitly_excluded_by_steward = FALSE
                               )
                               AND NOT EXISTS (
                                   SELECT 1
                                     FROM supply_extracted_slice_irs ir
                                    WHERE ir.tenant_id = s.tenant_id
                                      AND ir.slice_id = s.slice_id
                                      AND ir.extraction_gen = s.extraction_gen
                                      AND ir.consumer_group = %s
                               )
                             ORDER BY s.target_family_code ASC, s.slice_id ASC
                            """,
                            (tenant_id, cg),
                        )
                    missing_slice_ids = [UUID(str(r[0])) for r in await cur.fetchall()]

            for m_sid in missing_slice_ids:
                loaded = await self._load_slice_context_and_anchors(
                    tenant_id=tenant_id,
                    slice_id=m_sid,
                )
                if loaded is None:
                    continue
                s_ctx, anchors = loaded
                bundle = await extractor_port.extract_slice_domain_ir(
                    slice_ctx=s_ctx,
                    dirty_unit_hashes=(),
                    full_footnote_anchors=anchors,
                )
                async with tenant_scoped_tx(self._pool, tenant_id) as conn:
                    async with conn.cursor() as cur:
                        await self._persist_slice_bundle_in_cur(
                            cur,
                            tenant_id=tenant_id,
                            build_id=build_id,
                            slice_ctx=s_ctx,
                            bundle=bundle,
                        )
                        seeded += 1

        # Queue 2: Lower all `PENDING` dirty families in strictly sorted order (`0` deadlocks!)
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT family_code, variant_partition_key
                      FROM supply_dirty_family_lowering_queue
                     WHERE tenant_id = %s AND build_id = %s AND queue_status = 'PENDING'
                     ORDER BY family_code ASC, variant_partition_key ASC
                    """,
                    (tenant_id, build_id),
                )
                dirty_pairs = [(str(r[0]), str(r[1])) for r in await cur.fetchall()]

        lowered_cnt = 0
        for fam_code, part_key in dirty_pairs:
            try:
                did_lower = await self._lower_single_family_partition_pg(
                    tenant_id=tenant_id,
                    build_id=build_id,
                    consumer_group=cg,
                    family_code=fam_code,
                    variant_partition_key=part_key,
                )
                if did_lower:
                    lowered_cnt += 1
            except Exception as exc:
                async with tenant_scoped_tx(self._pool, tenant_id) as conn:
                    async with conn.cursor() as cur:
                        await cur.execute(
                            """
                            UPDATE supply_dirty_family_lowering_queue
                               SET queue_status = 'FAILED',
                                   last_error_detail = %s
                             WHERE tenant_id = %s AND build_id = %s
                               AND family_code = %s AND variant_partition_key = %s
                            """,
                            (str(exc)[:1000], tenant_id, build_id, fam_code, part_key),
                        )

        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    UPDATE supply_compilation_builds b
                       SET compiled_family_count = (
                               SELECT COUNT(*) FROM supply_compiled_family_grammars g
                               LEFT JOIN supply_build_family_slots s
                                 ON s.tenant_id = g.tenant_id
                                AND s.build_id = g.build_id
                                AND s.family_code = g.family_code
                                AND s.variant_partition_key = g.variant_partition_key
                                WHERE g.tenant_id = b.tenant_id AND g.build_id = b.build_id
                                  AND COALESCE(s.disposition, 'PROMOTE_CANDIDATE_DELTA') <> 'RETIRED_IN_BUILD'
                           ),
                           gate_g2_verified_count = (
                               SELECT COUNT(*) FROM supply_compiled_family_grammars g
                               LEFT JOIN supply_build_family_slots s
                                 ON s.tenant_id = g.tenant_id
                                AND s.build_id = g.build_id
                                AND s.family_code = g.family_code
                                AND s.variant_partition_key = g.variant_partition_key
                                WHERE g.tenant_id = b.tenant_id AND g.build_id = b.build_id
                                  AND g.gate_g2_passed = TRUE
                                  AND COALESCE(s.disposition, 'PROMOTE_CANDIDATE_DELTA') <> 'RETIRED_IN_BUILD'
                           ),
                           oem_tuple_row_count = (
                               SELECT COUNT(*) FROM supply_compiled_oem_matrices m
                                WHERE m.tenant_id = b.tenant_id AND m.build_id = b.build_id
                                  AND m.is_active_row = TRUE
                           ),
                           open_red_conflict_count = (
                               SELECT COUNT(*) FROM supply_reconciliation_conflict_tickets t
                                WHERE t.tenant_id = b.tenant_id AND t.build_id = b.build_id
                                  AND t.status = 'OPEN' AND t.severity = 'RED_BLOCKING'
                           ),
                           progress_seq = b.progress_seq + 1,
                           updated_at_utc = NOW()
                     WHERE b.tenant_id = %s AND b.build_id = %s
                    """,
                    (tenant_id, build_id),
                )
                post_sum = await self._read_build_summary_in_cur(cur, tenant_id, build_id)

        return CompilerDrainRunReport(
            tenant_id=str(tenant_id),
            build_id=str(build_id),
            consumer_group=cg,
            outbox_events_claimed=claimed,
            outbox_events_applied=applied,
            outbox_events_skipped_idempotent=skipped,
            bootstrap_seeded_slices=seeded,
            dirty_families_lowered=lowered_cnt,
            compiled_family_count=post_sum.compiled_family_count,
            gate_g2_verified_count=post_sum.gate_g2_verified_count,
            oem_tuple_row_count=post_sum.oem_tuple_row_count,
            open_red_conflict_count=post_sum.open_red_conflict_count,
        )

    async def _lower_single_family_partition_pg(
        self,
        *,
        tenant_id: UUID,
        build_id: UUID,
        consumer_group: str,
        family_code: str,
        variant_partition_key: str,
    ) -> bool:
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute("SET LOCAL lock_timeout = '3000ms'")
                await cur.execute(
                    "SELECT pg_advisory_xact_lock(hashtextextended(%s || ':LOWER:' || %s || ':' || %s, 0))",
                    (str(tenant_id), family_code, variant_partition_key),
                )
                await cur.execute(
                    """
                    SELECT ir.extracted_bundle_json, ir.slice_id
                      FROM supply_extracted_slice_irs ir
                      JOIN supply_source_slices s
                        ON s.tenant_id = ir.tenant_id
                       AND s.slice_id = ir.slice_id
                       AND s.extraction_gen = ir.extraction_gen
                     WHERE ir.tenant_id = %s
                       AND ir.consumer_group = %s
                       AND ir.target_family_code = %s
                       AND ir.variant_partition_key = %s
                       AND s.slice_status = 'ACTIVE'
                       AND EXISTS (
                           SELECT 1
                             FROM supply_ingestion_jobs j
                            WHERE j.tenant_id = s.tenant_id
                              AND j.artifact_id = s.artifact_id
                              AND j.status = 'COMMITTED_REGIME_1'
                              AND j.explicitly_excluded_by_steward = FALSE
                       )
                     ORDER BY ir.created_at_utc ASC, ir.slice_id ASC
                    """,
                    (tenant_id, consumer_group, family_code, variant_partition_key),
                )
                ir_rows = await cur.fetchall()
                if not ir_rows:
                    await cur.execute(
                        """
                        UPDATE supply_build_family_slots
                           SET disposition = 'RETIRED_IN_BUILD',
                               open_conflict_count = 0,
                               oem_row_count = 0,
                               updated_at_utc = NOW()
                         WHERE tenant_id = %s AND build_id = %s
                           AND family_code = %s AND variant_partition_key = %s
                        """,
                        (tenant_id, build_id, family_code, variant_partition_key),
                    )
                    await cur.execute(
                        """
                        UPDATE supply_compiled_oem_matrices
                           SET is_active_row = FALSE
                         WHERE tenant_id = %s AND build_id = %s
                           AND family_code = %s AND variant_partition_key = %s
                        """,
                        (tenant_id, build_id, family_code, variant_partition_key),
                    )
                    await cur.execute(
                        """
                        UPDATE supply_compiled_oem_barrier_couplings
                           SET is_active_row = FALSE
                         WHERE tenant_id = %s AND build_id = %s
                           AND family_code = %s AND variant_partition_key = %s
                        """,
                        (tenant_id, build_id, family_code, variant_partition_key),
                    )
                    await cur.execute(
                        """
                        UPDATE supply_reconciliation_conflict_tickets
                           SET status = 'AUTO_SUPERSEDED'
                         WHERE tenant_id = %s AND build_id = %s
                           AND family_code = %s AND variant_partition_key = %s
                           AND status = 'OPEN'
                        """,
                        (tenant_id, build_id, family_code, variant_partition_key),
                    )
                    await cur.execute(
                        """
                        UPDATE supply_dirty_family_lowering_queue
                           SET queue_status = 'LOWERED', lowered_at_utc = NOW(), last_error_detail = NULL
                         WHERE tenant_id = %s AND build_id = %s
                           AND family_code = %s AND variant_partition_key = %s
                        """,
                        (tenant_id, build_id, family_code, variant_partition_key),
                    )
                    return False

                bundles = [bundle_from_storage_dict(as_json_dict(r[0])) for r in ir_rows]
                slice_uuids = [UUID(str(r[1])) for r in ir_rows]

                await cur.execute(
                    """
                    SELECT overlay_id, authority_domain, target_field_path,
                           trim(premise_bbox_sha256), overlay_value_json,
                           steward_oid, steward_pin_id, rationale
                      FROM supply_steward_curation_overlays
                     WHERE tenant_id = %s
                       AND family_code = %s
                       AND variant_partition_key = %s
                       AND lifecycle_state = 'ACTIVE'
                       AND rebase_state = 'ACTIVE_CLEAN'
                    """,
                    (tenant_id, family_code, variant_partition_key),
                )
                overlays = [
                    StewardCurationOverlayRecord(
                        overlay_id=str(orow[0]),
                        family_code=family_code,
                        variant_partition_key=variant_partition_key,
                        authority_domain=AuthorityDomainKey(str(orow[1])),
                        target_field_path=str(orow[2]),
                        premise_bbox_sha256=str(orow[3]),
                        overlay_value=json.loads(orow[4]) if isinstance(orow[4], str) else orow[4],
                        steward_oid=str(orow[5]),
                        steward_pin_id=str(orow[6]),
                        rationale=str(orow[7] or ""),
                    )
                    for orow in await cur.fetchall()
                ]

                detail, overlay_outcomes = _lower_partition_bundles(
                    build_id=str(build_id),
                    family_code=family_code,
                    variant_partition_key=variant_partition_key,
                    bundles=bundles,
                    overlays=overlays,
                )
                for outc in overlay_outcomes:
                    if outc.rebase_state is OverlayRebaseState.STALE_NEEDS_REVIEW:
                        await cur.execute(
                            """
                            UPDATE supply_steward_curation_overlays
                               SET rebase_state = 'STALE_NEEDS_REVIEW',
                                   updated_at_utc = NOW()
                             WHERE tenant_id = %s AND overlay_id = %s
                            """,
                            (tenant_id, UUID(outc.overlay_id)),
                        )
                if detail is None:
                    await cur.execute(
                        """
                        UPDATE supply_dirty_family_lowering_queue
                           SET queue_status = 'LOWERED', lowered_at_utc = NOW(), last_error_detail = NULL
                         WHERE tenant_id = %s AND build_id = %s
                           AND family_code = %s AND variant_partition_key = %s
                        """,
                        (tenant_id, build_id, family_code, variant_partition_key),
                    )
                    return False

                ast = detail.morphology_ast
                g2 = detail.gate_g2_report
                prov = ast.primary_provenance
                p_art_id = UUID(prov.artifact_id) if (prov and prov.artifact_id) else None
                p_anc_id = UUID(prov.anchor_id) if (prov and prov.anchor_id) else None
                p_bbox = json.dumps(
                    prov.to_bbox_dict() if prov else {"x0_bps": 0, "y0_bps": 0, "x1_bps": 10000, "y1_bps": 10000},
                    separators=(",", ":"),
                )
                reduced_summary = {
                    "domains": {k: dict(v) for k, v in detail.reduced_domains.items()},
                    "provenance": {k: v.to_dict() for k, v in detail.domain_provenance.items()},
                }

                await cur.execute(
                    """
                    INSERT INTO supply_compiled_family_grammars (
                        tenant_id, build_id, family_code, variant_partition_key,
                        display_title, authority_tier, morphology_archetype,
                        printed_prefix_token, slot_delimiter,
                        use_common_host_slots, fallback_text_synth_enabled,
                        grammar_ast_json, reduced_domain_summary_json,
                        gate_g2_passed, gate_g2_total_samples, gate_g2_passed_samples,
                        gate_g2_proof_samples_json, primary_artifact_id, primary_filename,
                        primary_page_number, primary_anchor_id, primary_bbox_bps_json,
                        ast_sha256, compiled_at_utc
                    )
                    VALUES (
                        %s, %s, %s, %s,
                        %s, %s, %s,
                        %s, %s,
                        FALSE, FALSE,
                        %s::jsonb, %s::jsonb,
                        %s, %s, %s,
                        %s::jsonb, %s, %s,
                        %s, %s, %s::jsonb,
                        %s, NOW()
                    )
                    ON CONFLICT (tenant_id, build_id, family_code, variant_partition_key) DO UPDATE
                       SET display_title               = EXCLUDED.display_title,
                           authority_tier              = EXCLUDED.authority_tier,
                           morphology_archetype        = EXCLUDED.morphology_archetype,
                           printed_prefix_token        = EXCLUDED.printed_prefix_token,
                           slot_delimiter              = EXCLUDED.slot_delimiter,
                           grammar_ast_json            = EXCLUDED.grammar_ast_json,
                           reduced_domain_summary_json = EXCLUDED.reduced_domain_summary_json,
                           gate_g2_passed              = EXCLUDED.gate_g2_passed,
                           gate_g2_total_samples       = EXCLUDED.gate_g2_total_samples,
                           gate_g2_passed_samples      = EXCLUDED.gate_g2_passed_samples,
                           gate_g2_proof_samples_json  = EXCLUDED.gate_g2_proof_samples_json,
                           primary_artifact_id         = EXCLUDED.primary_artifact_id,
                           primary_filename            = EXCLUDED.primary_filename,
                           primary_page_number         = EXCLUDED.primary_page_number,
                           primary_anchor_id           = EXCLUDED.primary_anchor_id,
                           primary_bbox_bps_json       = EXCLUDED.primary_bbox_bps_json,
                           ast_sha256                  = EXCLUDED.ast_sha256,
                           compiled_at_utc             = NOW()
                    """,
                    (
                        tenant_id,
                        build_id,
                        family_code,
                        variant_partition_key,
                        detail.display_title,
                        detail.authority_tier,
                        ast.morphology_archetype.value,
                        ast.printed_prefix_token,
                        ast.slot_delimiter,
                        json.dumps(ast.to_dict(), separators=(",", ":")),
                        json.dumps(reduced_summary, separators=(",", ":"), default=str),
                        g2.passed,
                        g2.total_samples,
                        g2.passed_samples,
                        json.dumps([s.to_dict() for s in g2.samples], separators=(",", ":")),
                        p_art_id,
                        prov.filename if prov else "",
                        prov.page_number if prov else 1,
                        p_anc_id,
                        p_bbox,
                        ast.ast_sha256,
                    ),
                )

                await cur.execute(
                    """
                    UPDATE supply_compiled_oem_matrices
                       SET is_active_row = FALSE
                     WHERE tenant_id = %s AND build_id = %s
                       AND family_code = %s AND variant_partition_key = %s
                    """,
                    (tenant_id, build_id, family_code, variant_partition_key),
                )
                await cur.execute(
                    """
                    UPDATE supply_compiled_oem_barrier_couplings
                       SET is_active_row = FALSE
                     WHERE tenant_id = %s AND build_id = %s
                       AND family_code = %s AND variant_partition_key = %s
                    """,
                    (tenant_id, build_id, family_code, variant_partition_key),
                )

                for oem_row in detail.oem_tuples:
                    r_prov = oem_row.provenance
                    r_art_id = UUID(r_prov.artifact_id) if (r_prov and r_prov.artifact_id) else None
                    r_anc_id = UUID(r_prov.anchor_id) if (r_prov and r_prov.anchor_id) else None
                    r_bbox = json.dumps(
                        r_prov.to_bbox_dict() if r_prov else {"x0_bps": 0, "y0_bps": 0, "x1_bps": 10000, "y1_bps": 10000},
                        separators=(",", ":"),
                    )
                    db_oem_id = uuid5(
                        NAMESPACE_URL,
                        f"pg-oem:{build_id}:{family_code}:{variant_partition_key}:{oem_row.oem_model_code}",
                    )
                    await cur.execute(
                        """
                        INSERT INTO supply_compiled_oem_matrices (
                            oem_row_id, tenant_id, build_id, family_code, variant_partition_key,
                            oem_brand_name, oem_model_code, instrument_principle, pressure_basis_kind,
                            p_min_bar_g, p_max_bar_g, t_min_c, t_max_c, sg_min, sg_max,
                            ingress_protection, ex_temperature_class, tuple_attributes_json,
                            source_artifact_id, source_filename, source_page_number,
                            source_anchor_id, bbox_bps_json, is_active_row, row_sha256, compiled_at_utc
                        )
                        VALUES (
                            %s, %s, %s, %s, %s,
                            %s, %s, %s, %s,
                            %s, %s, %s, %s, %s, %s,
                            %s, %s, %s::jsonb,
                            %s, %s, %s,
                            %s, %s::jsonb, TRUE, %s, NOW()
                        )
                        ON CONFLICT (tenant_id, build_id, family_code, variant_partition_key, oem_model_code)
                        DO UPDATE SET
                            oem_brand_name        = EXCLUDED.oem_brand_name,
                            instrument_principle  = EXCLUDED.instrument_principle,
                            pressure_basis_kind   = EXCLUDED.pressure_basis_kind,
                            p_min_bar_g           = EXCLUDED.p_min_bar_g,
                            p_max_bar_g           = EXCLUDED.p_max_bar_g,
                            t_min_c               = EXCLUDED.t_min_c,
                            t_max_c               = EXCLUDED.t_max_c,
                            sg_min                = EXCLUDED.sg_min,
                            sg_max                = EXCLUDED.sg_max,
                            ingress_protection    = EXCLUDED.ingress_protection,
                            ex_temperature_class  = EXCLUDED.ex_temperature_class,
                            tuple_attributes_json = EXCLUDED.tuple_attributes_json,
                            source_artifact_id    = EXCLUDED.source_artifact_id,
                            source_filename       = EXCLUDED.source_filename,
                            source_page_number    = EXCLUDED.source_page_number,
                            source_anchor_id      = EXCLUDED.source_anchor_id,
                            bbox_bps_json         = EXCLUDED.bbox_bps_json,
                            is_active_row         = TRUE,
                            row_sha256            = EXCLUDED.row_sha256,
                            compiled_at_utc       = NOW()
                        RETURNING oem_row_id
                        """,
                        (
                            db_oem_id,
                            tenant_id,
                            build_id,
                            family_code,
                            variant_partition_key,
                            oem_row.oem_brand_name,
                            oem_row.oem_model_code,
                            oem_row.instrument_principle,
                            oem_row.pressure_basis_kind.value,
                            oem_row.p_min_bar_g,
                            oem_row.p_max_bar_g,
                            oem_row.t_min_c,
                            oem_row.t_max_c,
                            oem_row.sg_min,
                            oem_row.sg_max,
                            oem_row.ingress_protection,
                            oem_row.ex_temperature_class,
                            json.dumps(dict(oem_row.tuple_attributes), separators=(",", ":"), default=str),
                            r_art_id,
                            r_prov.filename if r_prov else "",
                            r_prov.page_number if r_prov else 1,
                            r_anc_id,
                            r_bbox,
                            oem_row.row_sha256,
                        ),
                    )
                    ret_oem_id = UUID(str((await cur.fetchone())[0]))
                    for bc in oem_row.barrier_couplings:
                        b_prov = bc.provenance or r_prov
                        b_anc_id = UUID(b_prov.anchor_id) if (b_prov and b_prov.anchor_id) else None
                        b_bbox = json.dumps(
                            b_prov.to_bbox_dict() if b_prov else {"x0_bps": 0, "y0_bps": 0, "x1_bps": 10000, "y1_bps": 10000},
                            separators=(",", ":"),
                        )
                        await cur.execute(
                            """
                            INSERT INTO supply_compiled_oem_barrier_couplings (
                                coupling_id, tenant_id, build_id, oem_row_id,
                                family_code, variant_partition_key, oem_model_code, coupling_disposition,
                                companion_device_code, companion_display_name,
                                safety_rationale, trigger_condition_expr,
                                source_anchor_id, bbox_bps_json, is_active_row
                            )
                            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, TRUE)
                            ON CONFLICT (tenant_id, build_id, oem_row_id, companion_device_code)
                            DO UPDATE SET
                                variant_partition_key  = EXCLUDED.variant_partition_key,
                                coupling_disposition   = EXCLUDED.coupling_disposition,
                                companion_display_name = EXCLUDED.companion_display_name,
                                safety_rationale       = EXCLUDED.safety_rationale,
                                trigger_condition_expr = EXCLUDED.trigger_condition_expr,
                                source_anchor_id       = EXCLUDED.source_anchor_id,
                                bbox_bps_json          = EXCLUDED.bbox_bps_json,
                                is_active_row          = TRUE,
                                compiled_at_utc        = NOW()
                            """,
                            (
                                uuid4(),
                                tenant_id,
                                build_id,
                                ret_oem_id,
                                family_code,
                                variant_partition_key,
                                oem_row.oem_model_code,
                                bc.coupling_disposition.value,
                                bc.companion_device_code,
                                bc.companion_display_name,
                                bc.safety_rationale,
                                bc.trigger_condition_expr,
                                b_anc_id,
                                b_bbox,
                            ),
                        )

                # Mark previous open tickets superseded before upserting current reduction tickets (`DELETE` revoked)
                await cur.execute(
                    """
                    UPDATE supply_reconciliation_conflict_tickets
                       SET status = 'AUTO_SUPERSEDED'
                     WHERE tenant_id = %s AND build_id = %s
                       AND family_code = %s AND variant_partition_key = %s
                       AND status = 'OPEN'
                    """,
                    (tenant_id, build_id, family_code, variant_partition_key),
                )
                open_conflict_cnt = 0
                for ticket in detail.conflict_tickets:
                    if ticket.status.value == "OPEN":
                        open_conflict_cnt += 1
                    await cur.execute(
                        """
                        INSERT INTO supply_reconciliation_conflict_tickets (
                            ticket_id, tenant_id, build_id, family_code, variant_partition_key,
                            authority_domain, field_key, conflict_code, severity, status,
                            conservative_floor_value_json, competing_claims_json,
                            resolved_by_oid, resolved_pin_id, resolution_note
                        )
                        VALUES (
                            %s, %s, %s, %s, %s,
                            %s, %s, %s, %s, %s,
                            %s::jsonb, %s::jsonb,
                            %s, %s, %s
                        )
                        ON CONFLICT (
                            tenant_id, build_id, family_code, variant_partition_key,
                            authority_domain, field_key, conflict_code
                        ) DO UPDATE SET
                            severity                      = EXCLUDED.severity,
                            status                        = EXCLUDED.status,
                            conservative_floor_value_json = EXCLUDED.conservative_floor_value_json,
                            competing_claims_json         = EXCLUDED.competing_claims_json,
                            resolved_by_oid               = EXCLUDED.resolved_by_oid,
                            resolved_pin_id               = EXCLUDED.resolved_pin_id,
                            resolution_note               = EXCLUDED.resolution_note
                        """,
                        (
                            UUID(ticket.ticket_id),
                            tenant_id,
                            build_id,
                            family_code,
                            variant_partition_key,
                            ticket.authority_domain.value,
                            ticket.field_key,
                            ticket.conflict_code.value,
                            ticket.severity.value,
                            ticket.status.value,
                            json.dumps(ticket.conservative_floor_value, separators=(",", ":"), default=str),
                            json.dumps(list(ticket.competing_claims), separators=(",", ":"), default=str),
                            UUID(ticket.resolved_by_oid) if ticket.resolved_by_oid else None,
                            UUID(ticket.resolved_pin_id) if ticket.resolved_pin_id else None,
                            ticket.resolution_note,
                        ),
                    )

                slot_sha = canonical_json_sha256(
                    [ast.ast_sha256, [r.row_sha256 for r in detail.oem_tuples], open_conflict_cnt]
                )
                await cur.execute(
                    """
                    INSERT INTO supply_build_family_slots (
                        tenant_id, build_id, family_code, variant_partition_key,
                        ast_origin_build_id, disposition,
                        slot_hash_sha256, morphology_archetype, authority_tier,
                        gate_g2_passed, gate_g2_sample_count, open_conflict_count,
                        oem_row_count, source_slice_ids, updated_at_utc
                    )
                    VALUES (
                        %s, %s, %s, %s,
                        %s, 'PROMOTE_CANDIDATE_DELTA',
                        %s, %s, %s,
                        %s, %s, %s,
                        %s, %s::uuid[], NOW()
                    )
                    ON CONFLICT (tenant_id, build_id, family_code, variant_partition_key) DO UPDATE SET
                        ast_origin_build_id  = EXCLUDED.ast_origin_build_id,
                        disposition          = CASE
                            WHEN supply_build_family_slots.disposition = 'COMPILED_QUARANTINED_MANUAL_HOLD'
                                 AND NOT EXCLUDED.gate_g2_passed
                            THEN 'COMPILED_QUARANTINED_MANUAL_HOLD'
                            ELSE 'PROMOTE_CANDIDATE_DELTA'
                        END,
                        slot_hash_sha256     = EXCLUDED.slot_hash_sha256,
                        morphology_archetype = EXCLUDED.morphology_archetype,
                        authority_tier       = EXCLUDED.authority_tier,
                        gate_g2_passed       = EXCLUDED.gate_g2_passed,
                        gate_g2_sample_count = EXCLUDED.gate_g2_sample_count,
                        open_conflict_count  = EXCLUDED.open_conflict_count,
                        oem_row_count        = EXCLUDED.oem_row_count,
                        source_slice_ids     = EXCLUDED.source_slice_ids,
                        updated_at_utc       = NOW()
                    """,
                    (
                        tenant_id,
                        build_id,
                        family_code,
                        variant_partition_key,
                        build_id,
                        slot_sha,
                        ast.morphology_archetype.value,
                        detail.authority_tier,
                        g2.passed,
                        g2.total_samples,
                        open_conflict_cnt,
                        len(detail.oem_tuples),
                        slice_uuids,
                    ),
                )

                await cur.execute(
                    """
                    UPDATE supply_dirty_family_lowering_queue
                       SET queue_status = 'LOWERED', lowered_at_utc = NOW(), last_error_detail = NULL
                     WHERE tenant_id = %s AND build_id = %s
                       AND family_code = %s AND variant_partition_key = %s
                    """,
                    (tenant_id, build_id, family_code, variant_partition_key),
                )
                return True

    async def _assert_build_exists_in_cur(
        self,
        cur: Any,
        tenant_id: UUID,
        build_id: UUID,
    ) -> None:
        await cur.execute(
            """
            SELECT 1
              FROM supply_compilation_builds
             WHERE tenant_id = %s AND build_id = %s
             LIMIT 1
            """,
            (tenant_id, build_id),
        )
        if await cur.fetchone() is None:
            raise CatalogBuildNotFoundError(f"Compilation build '{build_id}' not found.")

    async def list_compiled_families(
        self,
        tenant_id: UUID,
        *,
        build_id: UUID | None = None,
        morphology_filter: str | None = None,
        tier_filter: str | None = None,
        query_text: str | None = None,
    ) -> tuple[RollingBuildWorkspaceSummary, tuple[CompiledFamilyExplorerCard, ...]]:
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                if build_id is not None:
                    await self._assert_build_exists_in_cur(cur, tenant_id, build_id)
                    eff_bid: UUID | None = build_id
                else:
                    eff_bid = await self._find_rolling_build_id_readonly_in_cur(cur, tenant_id)
                summary = await self._read_build_summary_in_cur(cur, tenant_id, eff_bid)
                if eff_bid is None:
                    return summary, ()
                await cur.execute(
                    """
                    SELECT g.family_code, g.variant_partition_key, g.display_title,
                           g.authority_tier, g.morphology_archetype, g.printed_prefix_token,
                           g.grammar_ast_json, g.gate_g2_passed, g.gate_g2_passed_samples,
                           g.gate_g2_total_samples, COALESCE(s.open_conflict_count, 0),
                           COALESCE(s.oem_row_count, 0),
                           (
                               SELECT COUNT(*)
                                 FROM supply_compiled_oem_barrier_couplings bc
                                WHERE bc.tenant_id = g.tenant_id
                                  AND bc.build_id = g.build_id
                                  AND bc.family_code = g.family_code
                                  AND bc.variant_partition_key = g.variant_partition_key
                                  AND bc.is_active_row = TRUE
                                  AND bc.coupling_disposition = 'MUST_ATTACH'
                           ),
                           COALESCE(
                               (
                                   SELECT tp.steward_oid::text
                                     FROM supply_steward_triage_pins tp
                                    WHERE tp.tenant_id = g.tenant_id
                                      AND g.primary_artifact_id IS NOT NULL
                                      AND tp.artifact_id = g.primary_artifact_id
                                    ORDER BY tp.pinned_at_utc DESC
                                    LIMIT 1
                               ),
                               (
                                   SELECT o.steward_oid::text
                                     FROM supply_steward_curation_overlays o
                                    WHERE o.tenant_id = g.tenant_id
                                      AND o.family_code = g.family_code
                                      AND o.variant_partition_key = g.variant_partition_key
                                      AND o.lifecycle_state = 'ACTIVE'
                                    ORDER BY o.updated_at_utc DESC
                                    LIMIT 1
                               )
                           )
                      FROM supply_compiled_family_grammars g
                      LEFT JOIN supply_build_family_slots s
                        ON s.tenant_id = g.tenant_id
                       AND s.build_id = g.build_id
                       AND s.family_code = g.family_code
                       AND s.variant_partition_key = g.variant_partition_key
                     WHERE g.tenant_id = %s AND g.build_id = %s
                       AND COALESCE(s.disposition, 'PROMOTE_CANDIDATE_DELTA') <> 'RETIRED_IN_BUILD'
                     ORDER BY g.family_code ASC, g.variant_partition_key ASC
                    """,
                    (tenant_id, eff_bid),
                )
                rows = await cur.fetchall()

        q_norm = (query_text or "").strip().lower()
        cards: list[CompiledFamilyExplorerCard] = []
        for r in rows:
            fam_c = str(r[0])
            part_k = str(r[1])
            title = str(r[2])
            tier = str(r[3])
            arch = str(r[4])
            pref = str(r[5])
            if morphology_filter and morphology_filter != "ALL" and arch != morphology_filter:
                continue
            if tier_filter and tier_filter != "ALL" and tier != tier_filter:
                continue
            if q_norm and not (
                q_norm in fam_c.lower() or q_norm in title.lower() or q_norm in pref.lower()
            ):
                continue
            ast_dict = as_json_dict(r[6])
            slots_len = len(ast_dict.get("slots") or ()) + len(ast_dict.get("peer_slots") or ())
            skus_len = len(ast_dict.get("discrete_skus") or ())
            eto_len = len(ast_dict.get("eto_fields") or ())
            prov = provenance_from_dict(ast_dict.get("primary_provenance"))
            cards.append(
                CompiledFamilyExplorerCard(
                    family_code=fam_c,
                    variant_partition_key=part_k,
                    display_title=title,
                    authority_tier=tier,
                    morphology_archetype=arch,
                    printed_prefix_token=pref,
                    slot_count=slots_len,
                    discrete_sku_count=skus_len,
                    eto_field_count=eto_len,
                    oem_row_count=int(r[11]),
                    must_attach_barrier_count=int(r[12]),
                    gate_g2_passed=bool(r[7]),
                    gate_g2_passed_samples=int(r[8]),
                    gate_g2_total_samples=int(r[9]),
                    open_conflict_count=int(r[10]),
                    primary_provenance=prov,
                    proposer_entra_oid=str(r[13]) if len(r) > 13 and r[13] else None,
                )
            )
        return summary, tuple(cards)

    async def get_compiled_family_detail(
        self,
        tenant_id: UUID,
        *,
        family_code: str,
        variant_partition_key: str = "ROOT",
        build_id: UUID | None = None,
    ) -> CompiledFamilyExplorerDetail | None:
        fam_norm = family_code.strip().upper()
        part_norm = (variant_partition_key or "ROOT").strip().upper()
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                if build_id is not None:
                    await self._assert_build_exists_in_cur(cur, tenant_id, build_id)
                    eff_bid: UUID | None = build_id
                else:
                    eff_bid = await self._find_rolling_build_id_readonly_in_cur(cur, tenant_id)
                if eff_bid is None:
                    return None
                await cur.execute(
                    """
                    SELECT g.display_title, g.authority_tier, g.morphology_archetype,
                           g.grammar_ast_json, g.reduced_domain_summary_json,
                           g.gate_g2_passed, g.gate_g2_total_samples, g.gate_g2_passed_samples,
                           g.gate_g2_proof_samples_json
                      FROM supply_compiled_family_grammars g
                      LEFT JOIN supply_build_family_slots s
                        ON s.tenant_id = g.tenant_id
                       AND s.build_id = g.build_id
                       AND s.family_code = g.family_code
                       AND s.variant_partition_key = g.variant_partition_key
                     WHERE g.tenant_id = %s AND g.build_id = %s
                       AND g.family_code = %s AND g.variant_partition_key = %s
                       AND COALESCE(s.disposition, 'PROMOTE_CANDIDATE_DELTA') <> 'RETIRED_IN_BUILD'
                    """,
                    (tenant_id, eff_bid, fam_norm, part_norm),
                )
                g_row = await cur.fetchone()
                if g_row is None:
                    return None

                await cur.execute(
                    """
                    SELECT oem_row_id, oem_brand_name, oem_model_code, instrument_principle,
                           pressure_basis_kind, p_min_bar_g, p_max_bar_g, t_min_c, t_max_c,
                           sg_min, sg_max, ingress_protection, ex_temperature_class,
                           tuple_attributes_json, source_artifact_id, source_filename,
                           source_page_number, source_anchor_id, bbox_bps_json
                      FROM supply_compiled_oem_matrices
                     WHERE tenant_id = %s AND build_id = %s
                       AND family_code = %s AND variant_partition_key = %s
                       AND is_active_row = TRUE
                     ORDER BY oem_model_code ASC
                    """,
                    (tenant_id, eff_bid, fam_norm, part_norm),
                )
                oem_rows_db = await cur.fetchall()

                await cur.execute(
                    """
                    SELECT oem_row_id, companion_device_code, companion_display_name,
                           coupling_disposition, safety_rationale, trigger_condition_expr,
                           source_anchor_id, bbox_bps_json
                      FROM supply_compiled_oem_barrier_couplings
                     WHERE tenant_id = %s AND build_id = %s
                       AND family_code = %s AND variant_partition_key = %s
                       AND is_active_row = TRUE
                    """,
                    (tenant_id, eff_bid, fam_norm, part_norm),
                )
                bc_by_oem: dict[str, list[dict[str, Any]]] = {}
                for br in await cur.fetchall():
                    bc_by_oem.setdefault(str(br[0]), []).append(
                        {
                            "companion_device_code": str(br[1]),
                            "companion_display_name": str(br[2]),
                            "coupling_disposition": str(br[3]),
                            "safety_rationale": str(br[4]),
                            "trigger_condition_expr": str(br[5]),
                            "provenance": {
                                "artifact_id": None,
                                "filename": "",
                                "page_number": 1,
                                "anchor_id": str(br[6]) if br[6] else None,
                                "bbox_bps": as_json_dict(br[7]),
                            },
                        }
                    )

                await cur.execute(
                    """
                    SELECT ticket_id, family_code, variant_partition_key, authority_domain,
                           field_key, conflict_code, severity, status,
                           conservative_floor_value_json, competing_claims_json,
                           resolved_by_oid, resolved_pin_id, resolution_note
                      FROM supply_reconciliation_conflict_tickets
                     WHERE tenant_id = %s AND build_id = %s
                       AND family_code = %s AND variant_partition_key = %s
                     ORDER BY created_at_utc DESC
                    """,
                    (tenant_id, eff_bid, fam_norm, part_norm),
                )
                ticket_rows = await cur.fetchall()

                await cur.execute(
                    """
                    SELECT from_family_code, to_family_code, dependency_kind, rationale
                      FROM supply_family_dependency_edges
                     WHERE tenant_id = %s AND build_id = %s
                     ORDER BY from_family_code ASC, to_family_code ASC
                    """,
                    (tenant_id, eff_bid),
                )
                all_edge_rows = await cur.fetchall()

                await cur.execute(
                    """
                    SELECT ast_payload_json
                      FROM supply_compiled_cad_fabrication_asts
                     WHERE tenant_id = %s AND build_id = %s
                       AND family_code = %s AND variant_partition_key = %s
                     LIMIT 1
                    """,
                    (tenant_id, eff_bid, fam_norm, part_norm),
                )
                cad_row = await cur.fetchone()

                await cur.execute(
                    """
                    SELECT COALESCE(
                               (
                                   SELECT tp.steward_oid::text
                                     FROM supply_compiled_family_grammars g2
                                     JOIN supply_steward_triage_pins tp
                                       ON tp.tenant_id = g2.tenant_id
                                      AND tp.artifact_id = g2.primary_artifact_id
                                    WHERE g2.tenant_id = %s
                                      AND g2.build_id = %s
                                      AND g2.family_code = %s
                                      AND g2.variant_partition_key = %s
                                    ORDER BY tp.pinned_at_utc DESC
                                    LIMIT 1
                               ),
                               (
                                   SELECT o.steward_oid::text
                                     FROM supply_steward_curation_overlays o
                                    WHERE o.tenant_id = %s
                                      AND o.family_code = %s
                                      AND o.variant_partition_key = %s
                                      AND o.lifecycle_state = 'ACTIVE'
                                    ORDER BY o.updated_at_utc DESC
                                    LIMIT 1
                               )
                           )
                    """,
                    (tenant_id, eff_bid, fam_norm, part_norm, tenant_id, fam_norm, part_norm),
                )
                prop_row = await cur.fetchone()
                proposer_oid = str(prop_row[0]) if (prop_row and prop_row[0]) else None

                await cur.execute(
                    """
                    SELECT ir.slice_id, ir.artifact_id, a.original_filename,
                           ir.c_tier, ir.slice_role, ir.market_scope,
                           ir.primary_page_number, ir.primary_anchor_id,
                           ir.primary_bbox_bps_json, s.unit_indices
                      FROM supply_extracted_slice_irs ir
                      JOIN supply_source_slices s
                        ON s.tenant_id = ir.tenant_id
                       AND s.slice_id = ir.slice_id
                       AND s.extraction_gen = ir.extraction_gen
                      JOIN supply_source_artifacts a
                        ON a.tenant_id = ir.tenant_id
                       AND a.artifact_id = ir.artifact_id
                     WHERE ir.tenant_id = %s
                       AND ir.target_family_code = %s
                       AND ir.variant_partition_key = %s
                       AND s.slice_status = 'ACTIVE'
                       AND EXISTS (
                           SELECT 1
                             FROM supply_ingestion_jobs j
                            WHERE j.tenant_id = s.tenant_id
                              AND j.artifact_id = s.artifact_id
                              AND j.status = 'COMMITTED_REGIME_1'
                              AND j.explicitly_excluded_by_steward = FALSE
                       )
                     ORDER BY ir.created_at_utc ASC, ir.slice_id ASC
                    """,
                    (tenant_id, fam_norm, part_norm),
                )
                slice_rows_db = await cur.fetchall()

        ast = morphology_ast_from_dict(as_json_dict(g_row[3]))
        red_sum = as_json_dict(g_row[4])
        domains_map: Mapping[str, Mapping[str, Any]] = {
            str(k): dict(v) for k, v in as_json_dict(red_sum.get("domains")).items()
        }
        prov_map = {}
        for pk, pv in as_json_dict(red_sum.get("provenance")).items():
            pr = provenance_from_dict(as_json_dict(pv))
            if pr is not None:
                prov_map[str(pk)] = pr

        g2_report = gate_g2_from_columns(
            family_code=fam_norm,
            archetype_str=str(g_row[2]),
            passed=bool(g_row[5]),
            total_samples=int(g_row[6]),
            passed_samples=int(g_row[7]),
            samples_raw=as_json_list(g_row[8]),
        )

        oem_tuples: list[CompiledOemOperatingTuple] = []
        for mr in oem_rows_db:
            oid_s = str(mr[0])
            oem_tuples.append(
                oem_tuple_from_dict(
                    {
                        "oem_row_id": oid_s,
                        "family_code": fam_norm,
                        "variant_partition_key": part_norm,
                        "oem_brand_name": str(mr[1]),
                        "oem_model_code": str(mr[2]),
                        "instrument_principle": str(mr[3]),
                        "pressure_basis_kind": str(mr[4]),
                        "p_min_bar_g": str(mr[5]),
                        "p_max_bar_g": str(mr[6]),
                        "t_min_c": str(mr[7]),
                        "t_max_c": str(mr[8]),
                        "sg_min": str(mr[9]) if mr[9] is not None else None,
                        "sg_max": str(mr[10]) if mr[10] is not None else None,
                        "ingress_protection": str(mr[11]) if mr[11] else None,
                        "ex_temperature_class": str(mr[12]) if mr[12] else None,
                        "tuple_attributes": as_json_dict(mr[13]),
                        "barrier_couplings": bc_by_oem.get(oid_s, []),
                        "provenance": {
                            "artifact_id": str(mr[14]) if mr[14] else None,
                            "filename": str(mr[15] or ""),
                            "page_number": int(mr[16] or 1),
                            "anchor_id": str(mr[17]) if mr[17] else None,
                            "bbox_bps": as_json_dict(mr[18]),
                        },
                    }
                )
            )

        all_build_edges = [
            ExtractedDependencyEdgeSpec(
                from_family_code=str(er[0]),
                to_family_code=str(er[1]),
                dependency_kind=str(er[2]),
                rationale=str(er[3] or ""),
            )
            for er in all_edge_rows
        ]
        subgraph_edges = _bfs_connected_dependency_subgraph(fam_norm, all_build_edges, max_hops=3)

        source_slices_out: list[dict[str, Any]] = []
        seen_sids: set[str] = set()
        for sr in slice_rows_db:
            sid_s = str(sr[0])
            if sid_s in seen_sids:
                continue
            seen_sids.add(sid_s)
            source_slices_out.append(
                {
                    "slice_id": sid_s,
                    "artifact_id": str(sr[1]) if sr[1] else None,
                    "filename": str(sr[2] or ""),
                    "c_tier": str(sr[3] or "TIER_C1_PRIMARY"),
                    "slice_role": str(sr[4] or "PRIMARY_CATALOG"),
                    "market_scope": str(sr[5] or "GLOBAL_ALL"),
                    "page_number": int(sr[6] or 1),
                    "anchor_id": str(sr[7]) if sr[7] else None,
                    "bbox_bps": as_json_dict(sr[8]),
                    "unit_indices": [int(u) for u in (sr[9] or ())],
                }
            )

        cad_payload = as_json_dict(cad_row[0]) if cad_row else {}
        dim_tokens = " ".join(
            [
                " ".join(str(s.slot_id) + " " + str(s.slot_label) for s in ast.slots),
                " ".join(str(e) for e in ast.eto_fields),
                " ".join(str(k) for k in domains_map.keys()),
            ]
        ).lower()
        has_span_token = any(
            tok in dim_tokens
            for tok in ("cc_mm", "center_to_center", "visible_span", "span", "immersion", "standout", "length")
        )
        cad_caps = CadGeometryCapabilitiesDto(
            has_affine_span=bool(cad_payload.get("affine_span_spec")) or has_span_token,
            has_pad_tiler=bool(cad_payload.get("pad_tiler_spec")) or ("pad" in dim_tokens and "glass" in dim_tokens),
            has_chamber_split=bool(cad_payload.get("split_spec")) or ("chamber" in dim_tokens or "split" in dim_tokens),
            has_coupled_stackup=bool(cad_payload.get("tw_stackup_spec"))
            or ast.morphology_archetype.value == "M4_COUPLED_PEER_ASSEMBLY"
            or any(
                e.dependency_kind in ("COUPLED_COMPANION", "X_COUPLED_PEER")
                for e in subgraph_edges
            ),
        )

        return CompiledFamilyExplorerDetail(
            build_id=str(eff_bid),
            family_code=fam_norm,
            variant_partition_key=part_norm,
            display_title=str(g_row[0]),
            authority_tier=str(g_row[1]),
            morphology_ast=ast,
            gate_g2_report=g2_report,
            oem_tuples=tuple(oem_tuples),
            reduced_domains=domains_map,
            domain_provenance=prov_map,
            conflict_tickets=tuple(conflict_ticket_from_row(tr) for tr in ticket_rows),
            dependency_edges=subgraph_edges,
            source_slices=tuple(source_slices_out),
            cad_geometry_capabilities=cad_caps,
            proposer_entra_oid=proposer_oid,
        )

    async def list_conflict_tickets(
        self,
        tenant_id: UUID,
        *,
        build_id: UUID | None = None,
        only_open: bool = False,
    ) -> tuple[ReconciliationConflictTicket, ...]:
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                if build_id is not None:
                    await self._assert_build_exists_in_cur(cur, tenant_id, build_id)
                    eff_bid: UUID | None = build_id
                else:
                    eff_bid = await self._find_rolling_build_id_readonly_in_cur(cur, tenant_id)
                if eff_bid is None:
                    return ()
                await cur.execute(
                    """
                    SELECT ticket_id, family_code, variant_partition_key, authority_domain,
                           field_key, conflict_code, severity, status,
                           conservative_floor_value_json, competing_claims_json,
                           resolved_by_oid, resolved_pin_id, resolution_note
                      FROM supply_reconciliation_conflict_tickets
                     WHERE tenant_id = %s AND build_id = %s
                       AND (%s = FALSE OR status = 'OPEN')
                     ORDER BY severity DESC, family_code ASC, created_at_utc DESC
                    """,
                    (tenant_id, eff_bid, only_open),
                )
                return tuple(conflict_ticket_from_row(r) for r in await cur.fetchall())

PostgresSupplyCompilerRepositoryAdapter = PostgresCatalogCompilerRepositoryAdapter

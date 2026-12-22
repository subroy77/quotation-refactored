"""Driven Adapter: PostgreSQL 16 LIST-Partitioned `Regime 6` Hydrator & Single-Mode Async `CatalogRetrievalPort` (`Q-SS-31, 34, 35`, `Q-DS-09`).

Coordinates (`RULE-03`):
- [Row 1: System of Record + Row 6: Ephemeral Scratchpad x Col 2: In-Engine PostgreSQL 16 `pgvector` + `GIN` Extension]
- Is It a Sidecar?: NO (`0` external vector-DB sidecars, `0` dual-mode in-memory fallbacks; `:5432` handles detached
  `P3a/P3b` partition DDL & `autocommit=True` `DETACH PARTITION CONCURRENTLY`, while `:6432` executes read-only
  `cartridge_epoch_sha`-pruned `4`-facet integer RRF with fail-closed NDA partner alias isolation).
"""

from __future__ import annotations

import asyncio
from collections.abc import Mapping, Sequence
from decimal import Decimal
import json
import re
import time
from uuid import UUID, uuid4

from src.adapters.driven.db.migrate import (
    detach_warm_regime6_epoch_partition_concurrently,
    validate_direct_migration_dsn,
)
from src.adapters.driven.db.pg_pool import tenant_scoped_read_tx
from src.core.contexts.catalog_stewardship.ontology_and_morphology.hybrid_retrieval_contract import (
    RRF_INTEGER_SCALE,
    RRF_RANK_CONSTANT_K,
    WEIGHT_FULL_DENSE_BPS,
    WEIGHT_FULL_GRAPH_BPS,
    WEIGHT_FULL_LEXICAL_BPS,
    WEIGHT_OFFLINE_GRAPH_BPS,
    WEIGHT_OFFLINE_LEXICAL_BPS,
    FacetChannelHit,
    HybridRetrievalMode,
    RankedFamilyCandidate,
    RetrievalCardFacetKind,
    canonicalize_retrieval_facet_kind,
    fuse_family_grouped_rrf,
)
from src.core.contexts.catalog_stewardship.studio_curation.market_channel_lens import (
    MarketChannelLensSpec,
    is_family_scope_visible_under_market_lens,
    is_family_visible_under_market_lens,
    lens_filters_by_scope_tag,
)
from src.core.ports.driven.bundle_and_retrieval_ports import (
    AliasMatchScope,
    CatalogRetrievalPort,
    CatalogRetrievalQuery,
    CatalogRetrievalResult,
    EmbeddingBatchProviderPort,
    EmbeddingRateLimitError,
    EmbeddingTransportUnavailableError,
    RankedCatalogCandidate,
    RetrievalExecutionMode,
)
from src.core.shared_kernel.primitives import JsonObject
from src.core.shared_kernel.supply.supply_lexicon_contracts import WeightedLexiconEntry

_EPOCH_SHA_RE = re.compile(r"\A[0-9a-f]{64}\Z", re.ASCII)

_MAX_FULL_RRF_INT: int = (
    (WEIGHT_FULL_DENSE_BPS * RRF_INTEGER_SCALE) // (10_000 * (RRF_RANK_CONSTANT_K + 1))
    + (WEIGHT_FULL_LEXICAL_BPS * RRF_INTEGER_SCALE) // (10_000 * (RRF_RANK_CONSTANT_K + 1))
    + (WEIGHT_FULL_GRAPH_BPS * RRF_INTEGER_SCALE) // (10_000 * (RRF_RANK_CONSTANT_K + 1))
)

_MAX_OFFLINE_RRF_INT: int = (
    (WEIGHT_OFFLINE_LEXICAL_BPS * RRF_INTEGER_SCALE) // (10_000 * (RRF_RANK_CONSTANT_K + 1))
    + (WEIGHT_OFFLINE_GRAPH_BPS * RRF_INTEGER_SCALE) // (10_000 * (RRF_RANK_CONSTANT_K + 1))
)


def _require_live_pool(pool: object) -> object:
    if pool is None:
        raise ValueError("POSTGRES_POOL_REQUIRED_FOR_PARTITION_RETRIEVAL")
    return pool


def _format_pgvector_literal(vec: Sequence[float | Decimal]) -> str:
    return "[" + ",".join(f"{float(v):.8f}" for v in vec) + "]"


def _normalize_rrf_score_bps(fused_score_scaled_int: int, *, dense_channel_available: bool) -> int:
    max_possible = _MAX_FULL_RRF_INT if dense_channel_available else _MAX_OFFLINE_RRF_INT
    if max_possible <= 0:
        return 0
    return min(10_000, max(0, (int(fused_score_scaled_int) * 10_000) // max_possible))


class DirectPort5432Regime6PartitionHydrator:
    """`:5432`-only detached staging (`Step P3a`), zero-scan attach (`Step P3b`), and `N = 3` concurrent eviction (`Q-SS-31`)."""

    def __init__(self, dsn_port_5432: str) -> None:
        self._dsn_5432 = validate_direct_migration_dsn(dsn_port_5432)

    @property
    def dsn_port_5432(self) -> str:
        return self._dsn_5432

    def stage_and_attach_epoch_partitions_sync(
        self,
        *,
        tenant_id: UUID,
        epoch_id: UUID,
        cartridge_epoch_sha: str,
        synonym_rows: Sequence[tuple[str, str, str, str | None, int]],
        chunk_rows: Sequence[tuple[str, str, str, str, str, JsonObject]],
        embedding_space_id: str = "0" * 64,
        chunk_vectors_1536d: Sequence[Sequence[Decimal | float]] | None = None,
        extra_dialect_rows: Sequence[tuple[str, str, str, str | None, int, str]] = (),
        weighted_lexicon_entries: Sequence[WeightedLexiconEntry] = (),
    ) -> JsonObject:
        """Executes `Step P3a` (unattached table load + offline HNSW/GIN build) -> `Step P3b` (`< 10 ms` `ATTACH PARTITION`)."""
        sha_norm = cartridge_epoch_sha.strip().lower()
        if _EPOCH_SHA_RE.match(sha_norm) is None:
            raise ValueError(f"Invalid cartridge_epoch_sha '{cartridge_epoch_sha}'.")
        if chunk_vectors_1536d is not None and len(chunk_vectors_1536d) != len(chunk_rows):
            raise ValueError(
                f"chunk_vectors_1536d length ({len(chunk_vectors_1536d)}) != chunk_rows length ({len(chunk_rows)})."
            )

        suffix = sha_norm[:24]
        crc_part = f"cartridge_retrieval_chunks_p_{suffix}"
        cls_part = f"cartridge_lexical_synonyms_p_{suffix}"

        import psycopg
        from psycopg import sql

        # Step P3a.2 prep: Pre-insert deduplication by (namespace_kind, raw_alias, canonical_term) keeping max (bps, pinned)
        dedup_syns: dict[
            tuple[str, str, str],
            tuple[str, str, str, str | None, int, str, int, UUID | None, bool],
        ] = {}

        def _offer_syn(
            ns_k: str,
            raw_al: str,
            canon_t: str,
            tfam: str | None,
            bps: int,
            prov_src: str,
            fanout_cnt: int,
            anchor_id: UUID | None,
            is_pinned: bool,
        ) -> None:
            key = (ns_k, raw_al, canon_t)
            cand = (ns_k, raw_al, canon_t, tfam, bps, prov_src, fanout_cnt, anchor_id, is_pinned)
            prev = dedup_syns.get(key)
            if prev is None or (bps, 1 if is_pinned else 0) > (prev[4], 1 if prev[8] else 0):
                dedup_syns[key] = cand

        for ns_k, raw_al, canon_t, tfam, bps in synonym_rows:
            _offer_syn(ns_k, raw_al, canon_t, tfam, bps, "EPOCH_LOWERING", 1, None, False)
        for ns_k, raw_al, canon_t, tfam, bps, prov_src in extra_dialect_rows:
            _offer_syn(ns_k, raw_al, canon_t, tfam, bps, prov_src, 1, None, False)
        for w_entry in weighted_lexicon_entries:
            _offer_syn(
                w_entry.namespace.value,
                w_entry.alias_token,
                w_entry.canonical_concept_id,
                w_entry.target_family_code,
                w_entry.fidelity_bps,
                w_entry.provenance.value,
                w_entry.owner_fanout_count,
                w_entry.source_anchor_id,
                w_entry.is_steward_pinned,
            )

        combined_syns = [
            dedup_syns[k]
            for k in sorted(dedup_syns)
        ]

        with psycopg.connect(self._dsn_5432, autocommit=False) as conn:
            with conn.cursor() as cur:
                # Bind tenant GUC so RLS WITH CHECK passes even if caller role is subject to FORCE RLS
                cur.execute(
                    "SELECT set_config('app.current_tenant_id', %s, true)",
                    (str(tenant_id),),
                )
                # Step P3a.1: Create unattached staging tables with immediate FORCE RLS
                cur.execute("SELECT public.stage_detached_regime6_epoch_tables(%s)", (sha_norm,))

                insert_cls_sql = sql.SQL(
                    """
                    INSERT INTO public.{} (
                        synonym_id, tenant_id, epoch_id, cartridge_epoch_sha,
                        namespace_kind, raw_alias, canonical_term, target_family_code,
                        fidelity_bps, provenance_source, cousin_fanout_count,
                        source_anchor_id, is_steward_pinned
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT DO NOTHING
                    """
                ).format(sql.Identifier(cls_part))
                for ns_k, raw_al, canon_t, tfam, bps, prov_src, fanout_cnt, anchor_id, is_pinned in combined_syns:
                    cur.execute(
                        insert_cls_sql,
                        (
                            uuid4(),
                            tenant_id,
                            epoch_id,
                            sha_norm,
                            ns_k,
                            raw_al,
                            canon_t,
                            tfam,
                            bps,
                            prov_src,
                            fanout_cnt,
                            anchor_id,
                            is_pinned,
                        ),
                    )

                # Step P3a.3: Load 4-facet retrieval chunks (+ 1536d vectors when populated) into detached table
                insert_crc_sql = sql.SQL(
                    """
                    INSERT INTO public.{} (
                        chunk_id, tenant_id, epoch_id, cartridge_epoch_sha,
                        family_code, variant_partition_key, facet_kind,
                        chunk_title, chunk_text, embedding_space_id,
                        embedding_vector, metadata_json
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::vector(1536), %s::jsonb)
                    ON CONFLICT DO NOTHING
                    """
                ).format(sql.Identifier(crc_part))
                for idx, (fam_c, part_k, facet_k, c_title, c_text, meta_d) in enumerate(chunk_rows):
                    vec_lit = (
                        _format_pgvector_literal(chunk_vectors_1536d[idx])
                        if chunk_vectors_1536d is not None
                        else None
                    )
                    eff_space = embedding_space_id if vec_lit is not None else ("0" * 64)
                    cur.execute(
                        insert_crc_sql,
                        (
                            uuid4(),
                            tenant_id,
                            epoch_id,
                            sha_norm,
                            fam_c,
                            part_k,
                            facet_k,
                            c_title,
                            c_text,
                            eff_space,
                            vec_lit,
                            json.dumps(meta_d, separators=(",", ":")),
                        ),
                    )

                # Step P3a.4: Build offline PK / UNIQUE / HNSW / GIN / pg_trgm + pre-validated CHECK constraints
                cur.execute("SELECT public.finalize_detached_regime6_epoch_tables(%s)", (sha_norm,))

                # Step P3b: < 10 ms metadata-only ATTACH PARTITION (zero table scan because CHECK is validated!)
                cur.execute("SELECT public.attach_regime6_epoch_partition(%s)", (sha_norm,))
            conn.commit()

        return {
            "cartridge_epoch_sha": sha_norm,
            "chunks_partition": crc_part,
            "synonyms_partition": cls_part,
            "staged_synonym_count": len(combined_syns),
            "staged_chunk_count": len(chunk_rows),
            "dense_1536d_populated": chunk_vectors_1536d is not None,
        }

    def evict_epoch_partition_concurrently(self, cartridge_epoch_sha: str) -> JsonObject:
        """Detaches an idle `> N=3` warm partition over `:5432` `autocommit=True` without blocking live queries."""
        return detach_warm_regime6_epoch_partition_concurrently(self._dsn_5432, cartridge_epoch_sha)


class PostgresPartitionRetrievalAdapter(CatalogRetrievalPort):
    """Single-mode async PostgreSQL 16 `CatalogRetrievalPort` over `LIST (cartridge_epoch_sha)` partitions (`Q-DS-09`)."""

    def __init__(
        self,
        pg_pool: object,
        *,
        lenses_by_code: Mapping[str, MarketChannelLensSpec] | None = None,
        embedding_provider: EmbeddingBatchProviderPort | None = None,
        dense_timeout_seconds: Decimal | int | str = Decimal("0.8"),
    ) -> None:
        self._pool = _require_live_pool(pg_pool)
        self._lenses_by_code: dict[str, MarketChannelLensSpec] = {
            str(k).strip().upper(): v for k, v in (lenses_by_code or {}).items()
        }
        self._embedding_provider = embedding_provider
        timeout_dec = dense_timeout_seconds if isinstance(dense_timeout_seconds, Decimal) else Decimal(str(dense_timeout_seconds))
        self._dense_timeout_seconds = max(Decimal("0.05"), timeout_dec)

    async def _load_family_market_scope_tags(
        self,
        tenant_id: UUID,
        family_codes: set[str],
    ) -> dict[str, frozenset[str]]:
        """Market scope tags per family: the union over its active source document slices."""
        wanted = sorted({f.strip().upper() for f in family_codes if f.strip()})
        if not wanted:
            return {}
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT upper(trim(target_family_code)), market_scope_tags
                      FROM supply_source_slices
                     WHERE tenant_id = %s
                       AND slice_status = 'ACTIVE'
                       AND upper(trim(target_family_code)) = ANY(%s)
                    """,
                    (tenant_id, wanted),
                )
                rows = await cur.fetchall()
        tags_by_family: dict[str, set[str]] = {}
        for fam, tags in rows:
            bucket = tags_by_family.setdefault(str(fam), set())
            for tag in tags or ():
                tag_u = str(tag).strip().upper()
                if tag_u:
                    bucket.add(tag_u)
        return {fam: frozenset(tags) for fam, tags in tags_by_family.items()}

    async def retrieve_candidates(
        self,
        query: CatalogRetrievalQuery,
    ) -> CatalogRetrievalResult:
        """Executes single-tx read-only partition-pruned 3-channel (HNSW 1536d + FTS + Synonyms/NDA) integer RRF."""
        t0 = time.monotonic()
        if query.tenant_id is None:
            raise PermissionError("TENANT_ID_REQUIRED_FOR_DEMAND_RETRIEVAL")
        if not isinstance(query.top_k, int) or isinstance(query.top_k, bool) or query.top_k < 1:
            raise ValueError("top_k must be strict int >= 1")
        sha_norm = query.cartridge_epoch_sha.strip().lower()
        if _EPOCH_SHA_RE.fullmatch(sha_norm) is None:
            raise ValueError(f"INVALID_CARTRIDGE_EPOCH_SHA: {query.cartridge_epoch_sha!r}")

        expected_space_norm: str | None = None
        if query.expected_embedding_space_id is not None:
            cand_space = query.expected_embedding_space_id.strip().lower()
            if _EPOCH_SHA_RE.fullmatch(cand_space) is None:
                raise ValueError(
                    f"INVALID_EXPECTED_EMBEDDING_SPACE_ID: {query.expected_embedding_space_id!r}"
                )
            expected_space_norm = cand_space

        dense_vec: Sequence[Decimal] | None = query.dense_query_vector
        fallback_reason: str | None = None
        if dense_vec is not None and len(dense_vec) != 1536:
            raise ValueError(
                f"DENSE_QUERY_VECTOR_DIMENSION_MISMATCH: expected 1536d, got {len(dense_vec)}d"
            )

        if dense_vec is None and self._embedding_provider is not None and query.query_text.strip():
            try:
                async with asyncio.timeout(float(self._dense_timeout_seconds)):
                    embedded = await self._embedding_provider.embed_texts_batch(
                        tenant_id=query.tenant_id,
                        texts=(query.query_text,),
                    )
                if embedded and len(embedded[0]) == 1536:
                    dense_vec = embedded[0]
                else:
                    fallback_reason = "EMBEDDING_PROVIDER_EMPTY_OR_NON_1536D"
            except (
                TimeoutError,
                EmbeddingRateLimitError,
                EmbeddingTransportUnavailableError,
            ) as exc:
                dense_vec = None
                fallback_reason = f"DENSE_EMBEDDING_DEGRADED:{type(exc).__name__}"

        effective_parts = [query.query_text.strip()]
        if query.raw_model_hint and query.raw_model_hint.strip():
            effective_parts.append(query.raw_model_hint.strip())
        if query.normalized_tokens:
            effective_parts.append(" ".join(t.strip() for t in query.normalized_tokens if t.strip()))
        alias_search_text = " ".join(p for p in effective_parts if p)
        fts_query_text = query.query_text.strip() or alias_search_text

        partner_alias_rows: list[tuple[object, ...]] = []
        lex_rows: list[tuple[object, ...]] = []
        syn_rows: list[tuple[object, ...]] = []
        dense_rows: list[tuple[object, ...]] = []
        active_lens: MarketChannelLensSpec | None = None

        async with tenant_scoped_read_tx(self._pool, query.tenant_id) as conn:
            async with conn.cursor() as cur:
                # 1. Partner NDA alias query (`036` + metacharacter-safe word boundary)
                if query.partner_profile_id is not None and alias_search_text:
                    await cur.execute(
                        "SELECT set_config('app.current_partner_profile_id', %s, true)",
                        (str(query.partner_profile_id),),
                    )
                    await cur.execute(
                        r"""
                        SELECT alias_id, canonical_family_code, raw_alias_norm
                          FROM partner_scoped_lexical_aliases
                         WHERE tenant_id = %s
                           AND partner_profile_id = %s
                           AND is_active = TRUE
                           AND position(raw_alias_norm in lower(%s)) > 0
                           AND lower(%s) ~ (
                               '(^|[^a-z0-9_])'
                               || regexp_replace(raw_alias_norm, '([.^$*+?()[\]{}|\\])', '\\\1', 'g')
                               || '($|[^a-z0-9_])'
                           )
                         ORDER BY char_length(raw_alias_norm) DESC, canonical_family_code ASC
                         LIMIT 25
                        """,
                        (query.tenant_id, query.partner_profile_id, alias_search_text, alias_search_text),
                    )
                    partner_alias_rows = list(await cur.fetchall())

                # 2. Market channel lens filter (`supply_market_channel_lenses` incl. `partner_rebrand_prefix_map_json`)
                if query.market_channel_code and query.market_channel_code.strip():
                    lens_code_u = query.market_channel_code.strip().upper()
                    active_lens = self._lenses_by_code.get(lens_code_u)
                    if active_lens is None:
                        await cur.execute(
                            """
                            SELECT lens_code, display_name, required_whitelist_scope_tag,
                                   excluded_scope_tags, default_unqualified_ex_jurisdiction,
                                   auto_promote_boiler_jurisdiction, template_pack_binding_code,
                                   is_default_for_tenant, partner_rebrand_prefix_map_json
                              FROM supply_market_channel_lenses
                             WHERE tenant_id = %s
                               AND lens_code = %s
                               AND is_active = TRUE
                             LIMIT 1
                            """,
                            (query.tenant_id, lens_code_u),
                        )
                        l_row = await cur.fetchone()
                        if l_row is not None:
                            req_tag = str(l_row[2]).strip() if l_row[2] else None
                            excl_tags = tuple(str(x) for x in (l_row[3] or ()))
                            raw_rebrand = l_row[8] if len(l_row) > 8 and l_row[8] else {}
                            if isinstance(raw_rebrand, str):
                                raw_rebrand = json.loads(raw_rebrand)
                            rebrand_map = (
                                tuple(sorted((str(k), str(v)) for k, v in raw_rebrand.items()))
                                if isinstance(raw_rebrand, Mapping)
                                else ()
                            )
                            active_lens = MarketChannelLensSpec(
                                channel_code=str(l_row[0]),
                                display_label=str(l_row[1]),
                                # The row holds market scope tags, not family codes. Families are
                                # filtered by tag further down, from their source documents.
                                allowed_family_codes=frozenset({"*"}),
                                excluded_family_codes=frozenset(),
                                is_default_channel=bool(l_row[7]),
                                partner_rebrand_prefix_map=rebrand_map,
                                required_whitelist_scope_tag=req_tag,
                                excluded_scope_tags=excl_tags,
                                default_unqualified_ex_jurisdiction=str(l_row[4]),
                                auto_promote_boiler_jurisdiction=str(l_row[5]) if l_row[5] else None,
                                template_pack_binding_code=str(l_row[6]),
                            )

                # 3. Channel 1: Partition-pruned FTS (`cartridge_retrieval_chunks`)
                if fts_query_text:
                    await cur.execute(
                        """
                        SELECT family_code, facet_kind,
                               ROW_NUMBER() OVER (
                                   ORDER BY ts_rank_cd(search_tsv, websearch_to_tsquery('simple', %s)) DESC,
                                            family_code ASC, facet_kind ASC
                               ) AS lex_rk
                          FROM cartridge_retrieval_chunks
                         WHERE tenant_id = %s
                           AND cartridge_epoch_sha = %s
                           AND search_tsv @@ websearch_to_tsquery('simple', %s)
                         LIMIT 60
                        """,
                        (fts_query_text, query.tenant_id, sha_norm, fts_query_text),
                    )
                    lex_rows = list(await cur.fetchall())

                # 4. Channel 2: Partition-pruned global synonyms (`cartridge_lexical_synonyms`, tie-preserving `DENSE_RANK()`)
                if alias_search_text:
                    await cur.execute(
                        r"""
                        WITH matched_global AS (
                            SELECT target_family_code,
                                   MAX(fidelity_bps) AS best_fidelity_bps
                              FROM cartridge_lexical_synonyms
                             WHERE tenant_id = %s
                               AND cartridge_epoch_sha = %s
                               AND target_family_code IS NOT NULL
                               AND namespace_kind IN ('FAMILY', 'CONCEPT_CATEGORY', 'FAMILY_PREFIX', 'APPLICATION_DUTY')
                               AND position(lower(raw_alias) in lower(%s)) > 0
                               AND lower(%s) ~ (
                                   '(^|[^a-z0-9_])'
                                   || regexp_replace(lower(raw_alias), '([.^$*+?()[\]{}|\\])', '\\\1', 'g')
                                   || '($|[^a-z0-9_])'
                               )
                             GROUP BY target_family_code
                        )
                        SELECT target_family_code,
                               best_fidelity_bps,
                               DENSE_RANK() OVER (ORDER BY best_fidelity_bps DESC) AS tier3_dense_rk
                          FROM matched_global
                         ORDER BY tier3_dense_rk ASC, target_family_code ASC
                         LIMIT 25
                        """,
                        (query.tenant_id, sha_norm, alias_search_text, alias_search_text),
                    )
                    syn_rows = list(await cur.fetchall())

                # 5. Channel 3: Optional 1536d HNSW cosine rank (guarded by `embedding_space_id`)
                if dense_vec is not None and len(dense_vec) == 1536:
                    vec_lit = _format_pgvector_literal(dense_vec)
                    if expected_space_norm is not None:
                        await cur.execute(
                            """
                            SELECT family_code, facet_kind,
                                   ROW_NUMBER() OVER (
                                       ORDER BY (embedding_vector <=> %s::vector(1536)) ASC,
                                                family_code ASC, facet_kind ASC
                                   ) AS dense_rk
                              FROM cartridge_retrieval_chunks
                             WHERE tenant_id = %s
                               AND cartridge_epoch_sha = %s
                               AND embedding_vector IS NOT NULL
                               AND trim(embedding_space_id) = %s
                             ORDER BY (embedding_vector <=> %s::vector(1536)) ASC
                             LIMIT 60
                            """,
                            (
                                vec_lit,
                                query.tenant_id,
                                sha_norm,
                                expected_space_norm,
                                vec_lit,
                            ),
                        )
                    else:
                        await cur.execute(
                            """
                            SELECT family_code, facet_kind,
                                   ROW_NUMBER() OVER (
                                       ORDER BY (embedding_vector <=> %s::vector(1536)) ASC,
                                                family_code ASC, facet_kind ASC
                                   ) AS dense_rk
                              FROM cartridge_retrieval_chunks
                             WHERE tenant_id = %s
                               AND cartridge_epoch_sha = %s
                               AND embedding_vector IS NOT NULL
                             ORDER BY (embedding_vector <=> %s::vector(1536)) ASC
                             LIMIT 60
                            """,
                            (vec_lit, query.tenant_id, sha_norm, vec_lit),
                        )
                    dense_rows = list(await cur.fetchall())

        dense_available = len(dense_rows) > 0
        if dense_vec is not None and not dense_available and fallback_reason is None:
            fallback_reason = "DENSE_VECTOR_PARTITION_UNPOPULATED_OR_SPACE_MISMATCH"

        partner_alias_by_fam: dict[str, UUID] = {}
        graph_rank_map: dict[str, int] = {}
        next_graph_rank = 1
        for alias_id_raw, fam_raw, _raw_alias in partner_alias_rows:
            f_up = str(fam_raw).strip().upper()
            if not f_up:
                continue
            if f_up not in partner_alias_by_fam:
                partner_alias_by_fam[f_up] = UUID(str(alias_id_raw))
            if f_up not in graph_rank_map:
                graph_rank_map[f_up] = next_graph_rank
                next_graph_rank += 1

        # Tier 2: Market-channel partner rebrand reverse prefix lookup (after Tier 1, before Tier 3)
        if active_lens is not None and active_lens.partner_rebrand_prefix_map and alias_search_text:
            sorted_rebrands = sorted(
                active_lens.partner_rebrand_prefix_map,
                key=lambda kv: (-len(kv[1].strip()), kv[0].strip().upper()),
            )
            for internal_prefix, partner_prefix in sorted_rebrands:
                p_clean = partner_prefix.strip()
                f_up = internal_prefix.strip().upper()
                if not p_clean or not f_up:
                    continue
                pat = re.compile(
                    r"(?<![A-Za-z0-9_])" + re.escape(p_clean) + r"(?![A-Za-z0-9_])",
                    re.IGNORECASE,
                )
                if pat.search(alias_search_text) and f_up not in graph_rank_map:
                    graph_rank_map[f_up] = next_graph_rank
                    next_graph_rank += 1

        # Tier 3: Global Leaf C1 synonyms with tie-preserving DENSE_RANK() offset after Tier 1 & Tier 2
        base_offset = max(graph_rank_map.values(), default=0)
        global_syn_fams: set[str] = set()
        for syn_row in syn_rows:
            fam_raw = syn_row[0]
            tier3_rk_raw = syn_row[2] if len(syn_row) > 2 else 1
            if not fam_raw:
                continue
            f_up = str(fam_raw).strip().upper()
            if not f_up:
                continue
            global_syn_fams.add(f_up)
            if f_up not in graph_rank_map:
                graph_rank_map[f_up] = base_offset + int(str(tier3_rk_raw))

        hit_map: dict[tuple[str, RetrievalCardFacetKind], tuple[int | None, int | None, int | None]] = {}
        for fam_c, facet_raw, lex_rk in lex_rows:
            fk = canonicalize_retrieval_facet_kind(str(facet_raw))
            f_up = str(fam_c).strip().upper()
            hit_map[(f_up, fk)] = (None, int(lex_rk), graph_rank_map.get(f_up))

        for fam_c, facet_raw, d_rk in dense_rows:
            fk = canonicalize_retrieval_facet_kind(str(facet_raw))
            f_up = str(fam_c).strip().upper()
            prev = hit_map.get((f_up, fk), (None, None, graph_rank_map.get(f_up)))
            hit_map[(f_up, fk)] = (int(d_rk), prev[1], prev[2])

        for f_up, g_rk in graph_rank_map.items():
            key = (f_up, RetrievalCardFacetKind.FACET_1_IDENTITY_AND_ALIASES)
            if key not in hit_map:
                hit_map[key] = (None, None, g_rk)

        hits = tuple(
            FacetChannelHit(
                family_code=f_up,
                facet_kind=fk,
                dense_rank=d_r,
                lexical_rank=l_r,
                graph_rank=g_r,
            )
            for (f_up, fk), (d_r, l_r, g_r) in hit_map.items()
        )

        allowed_fams: frozenset[str] | None = None
        if active_lens is not None:
            observed_fams = {h.family_code for h in hits}
            visible_fams = {f for f in observed_fams if is_family_visible_under_market_lens(f, active_lens)}
            if visible_fams and lens_filters_by_scope_tag(active_lens):
                tags_by_family = await self._load_family_market_scope_tags(query.tenant_id, visible_fams)
                visible_fams = {
                    f
                    for f in visible_fams
                    if is_family_scope_visible_under_market_lens(
                        tags_by_family.get(f.strip().upper(), ()), active_lens
                    )
                }
            allowed_fams = frozenset(visible_fams)

        fused = fuse_family_grouped_rrf(
            hits,
            dense_channel_available=dense_available,
            allowed_family_codes=allowed_fams,
            top_k=query.top_k,
        )

        raw_hint_u = (query.raw_model_hint or "").strip().upper()
        candidates: list[RankedCatalogCandidate] = []
        for cand in fused:
            if cand.family_code in partner_alias_by_fam:
                scope = AliasMatchScope.PARTNER_SCOPED
                alias_id: UUID | None = partner_alias_by_fam[cand.family_code]
            elif cand.family_code in global_syn_fams:
                scope = AliasMatchScope.GLOBAL_CARTRIDGE
                alias_id = None
            elif raw_hint_u and raw_hint_u.startswith(cand.family_code):
                scope = AliasMatchScope.TIER0_PREFIX_NORMALIZED
                alias_id = None
            else:
                scope = AliasMatchScope.NONE
                alias_id = None

            candidates.append(
                RankedCatalogCandidate(
                    family_code=cand.family_code,
                    model_prefix=cand.family_code,
                    fused_score_scaled_int=cand.fused_score_scaled_int,
                    rrf_score_bps=_normalize_rrf_score_bps(
                        cand.fused_score_scaled_int,
                        dense_channel_available=dense_available,
                    ),
                    best_dense_rank=cand.best_dense_rank,
                    best_lexical_rank=cand.best_lexical_rank,
                    best_graph_rank=cand.best_graph_rank,
                    winning_facet=cand.winning_facet,
                    matched_alias_scope=scope,
                    matched_alias_id=alias_id,
                )
            )

        elapsed_ms = max(0, int((time.monotonic() - t0) * 1000))
        return CatalogRetrievalResult(
            candidates=tuple(candidates),
            execution_mode=(
                RetrievalExecutionMode.HYBRID_1536D_RRF
                if dense_available
                else RetrievalExecutionMode.OFFLINE_LEXICAL_GRAPH_RRF
            ),
            rrf_profile=(
                HybridRetrievalMode.FULL_THREE_CHANNEL_4000_3500_2500
                if dense_available
                else HybridRetrievalMode.OFFLINE_LEXICAL_GRAPH_5500_4500
            ),
            elapsed_ms=elapsed_ms,
            fallback_reason=fallback_reason,
        )


__all__ = [
    "DirectPort5432Regime6PartitionHydrator",
    "EmbeddingRateLimitError",
    "EmbeddingTransportUnavailableError",
    "PostgresPartitionRetrievalAdapter",
    "_format_pgvector_literal",
]

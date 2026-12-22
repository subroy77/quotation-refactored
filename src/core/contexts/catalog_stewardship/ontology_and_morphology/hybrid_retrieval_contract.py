"""Pure Core `4`-Facet Family-Grouped Integer RRF & Offline Fallback (`src/core/domain/supply_hybrid_retrieval_contract.py` — Q-SS-35).

Coordinates (`RULE-03`):
- [Row 2: System of Intelligence + Row 6: Ephemeral Scratchpad x Col 1: In-Engine Pure Symbolic Core]
- Is It a Sidecar?: NO (`0` SDKs, `0` floats, `0` tenant/domain strings; deterministic integer-scaled `k = 60` RRF).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


RRF_RANK_CONSTANT_K: int = 60
RRF_INTEGER_SCALE: int = 1_000_000

WEIGHT_FULL_DENSE_BPS: int = 4000
WEIGHT_FULL_LEXICAL_BPS: int = 3500
WEIGHT_FULL_GRAPH_BPS: int = 2500

WEIGHT_OFFLINE_LEXICAL_BPS: int = 5500
WEIGHT_OFFLINE_GRAPH_BPS: int = 4500


class RetrievalCardFacetKind(StrEnum):
    """Four structured retrieval cards emitted per quotable family (`Q-SS-35 § 2.1`)."""

    FACET_1_IDENTITY_AND_ALIASES = "FACET_1_IDENTITY_AND_ALIASES"
    FACET_2_APPLICATION_AND_SERVICE = "FACET_2_APPLICATION_AND_SERVICE"
    FACET_3_OPERATING_ENVELOPE_SUMMARY = "FACET_3_OPERATING_ENVELOPE_SUMMARY"
    FACET_4_COUPLED_SYSTEM_TOPOLOGY = "FACET_4_COUPLED_SYSTEM_TOPOLOGY"


_SQL_FACET_ALIAS_MAP: dict[str, RetrievalCardFacetKind] = {
    "FACET_1_IDENTITY_AND_ALIASES": RetrievalCardFacetKind.FACET_1_IDENTITY_AND_ALIASES,
    "FACET_2_APPLICATION_AND_SERVICE": RetrievalCardFacetKind.FACET_2_APPLICATION_AND_SERVICE,
    "FACET_3_OPERATING_ENVELOPE_SUMMARY": RetrievalCardFacetKind.FACET_3_OPERATING_ENVELOPE_SUMMARY,
    "FACET_4_COUPLED_SYSTEM_TOPOLOGY": RetrievalCardFacetKind.FACET_4_COUPLED_SYSTEM_TOPOLOGY,
    "F1_DUTY_AND_PRINCIPLE": RetrievalCardFacetKind.FACET_1_IDENTITY_AND_ALIASES,
    "F1_SENSING_PRINCIPLE_AND_DUTY": RetrievalCardFacetKind.FACET_1_IDENTITY_AND_ALIASES,
    "F2_APPLICATION_AND_BUYER_DIALECT": RetrievalCardFacetKind.FACET_2_APPLICATION_AND_SERVICE,
    "F2_ENVELOPE_AND_MATERIALS": RetrievalCardFacetKind.FACET_3_OPERATING_ENVELOPE_SUMMARY,
    "F3_MORPHOLOGY_AND_CONNECTIONS": RetrievalCardFacetKind.FACET_2_APPLICATION_AND_SERVICE,
    "F3_CROSSOVER_AND_LEGACY_TRANSDUCER": RetrievalCardFacetKind.FACET_4_COUPLED_SYSTEM_TOPOLOGY,
    "F4_COUPLINGS_AND_CERTIFICATES": RetrievalCardFacetKind.FACET_4_COUPLED_SYSTEM_TOPOLOGY,
    "F4_CLEAN_BROCHURE_SPEC_SECTION": RetrievalCardFacetKind.FACET_3_OPERATING_ENVELOPE_SUMMARY,
}


def canonicalize_retrieval_facet_kind(raw_token: str) -> RetrievalCardFacetKind:
    """Maps SQL/compiler `F1..F4` or canonical `FACET_1..4` tokens into `RetrievalCardFacetKind` (`0` floats, pure core)."""
    cleaned = raw_token.strip().upper()
    if cleaned in _SQL_FACET_ALIAS_MAP:
        return _SQL_FACET_ALIAS_MAP[cleaned]
    raise ValueError(f"Unknown retrieval facet kind '{raw_token}'.")


class HybridRetrievalMode(StrEnum):
    """Active RRF weight profile (`4000/3500/2500` full 3-channel vs `5500/4500` zero-API offline fallback)."""

    FULL_THREE_CHANNEL_4000_3500_2500 = "FULL_THREE_CHANNEL_4000_3500_2500"
    OFFLINE_LEXICAL_GRAPH_5500_4500 = "OFFLINE_LEXICAL_GRAPH_5500_4500"


@dataclass(frozen=True, slots=True)
class FacetChannelHit:
    """Single facet-card rank observation prior to pre-RRF family `min_rank` collapse."""

    family_code: str
    facet_kind: RetrievalCardFacetKind
    dense_rank: int | None
    lexical_rank: int | None
    graph_rank: int | None


@dataclass(frozen=True, slots=True)
class RankedFamilyCandidate:
    """Family-grouped RRF winner free of multi-chunk verbosity inflation (`Q-SS-35 § 2.2`)."""

    family_code: str
    fused_score_scaled_int: int
    best_dense_rank: int | None
    best_lexical_rank: int | None
    best_graph_rank: int | None
    winning_facet: RetrievalCardFacetKind
    retrieval_mode: HybridRetrievalMode


def fuse_family_grouped_rrf(
    hits: tuple[FacetChannelHit, ...],
    *,
    dense_channel_available: bool,
    allowed_family_codes: frozenset[str] | None = None,
    top_k: int = 5,
    rrf_k: int = RRF_RANK_CONSTANT_K,
) -> tuple[RankedFamilyCandidate, ...]:
    """Collapses `4` facet cards per family via `min_rank` BEFORE integer-scaled RRF (`0` floats, deterministic tie-break)."""
    if not hits or top_k <= 0:
        return ()

    mode = (
        HybridRetrievalMode.FULL_THREE_CHANNEL_4000_3500_2500
        if dense_channel_available
        else HybridRetrievalMode.OFFLINE_LEXICAL_GRAPH_5500_4500
    )
    allowed_norm = (
        {f.strip().upper() for f in allowed_family_codes} if allowed_family_codes is not None else None
    )

    grouped: dict[str, list[FacetChannelHit]] = {}
    for hit in hits:
        fam_u = hit.family_code.strip().upper()
        if not fam_u:
            continue
        if allowed_norm is not None and fam_u not in allowed_norm:
            continue
        grouped.setdefault(fam_u, []).append(hit)

    candidates: list[RankedFamilyCandidate] = []
    for fam_u, fam_hits in grouped.items():
        dense_ranks = [h.dense_rank for h in fam_hits if h.dense_rank is not None and h.dense_rank > 0]
        lex_ranks = [h.lexical_rank for h in fam_hits if h.lexical_rank is not None and h.lexical_rank > 0]
        graph_ranks = [h.graph_rank for h in fam_hits if h.graph_rank is not None and h.graph_rank > 0]

        best_d = min(dense_ranks) if (dense_channel_available and dense_ranks) else None
        best_l = min(lex_ranks) if lex_ranks else None
        best_g = min(graph_ranks) if graph_ranks else None

        if best_d is None and best_l is None and best_g is None:
            continue

        score_int = 0
        if mode == HybridRetrievalMode.FULL_THREE_CHANNEL_4000_3500_2500:
            if best_d is not None:
                score_int += (WEIGHT_FULL_DENSE_BPS * RRF_INTEGER_SCALE) // (10000 * (rrf_k + best_d))
            if best_l is not None:
                score_int += (WEIGHT_FULL_LEXICAL_BPS * RRF_INTEGER_SCALE) // (10000 * (rrf_k + best_l))
            if best_g is not None:
                score_int += (WEIGHT_FULL_GRAPH_BPS * RRF_INTEGER_SCALE) // (10000 * (rrf_k + best_g))
        else:
            if best_l is not None:
                score_int += (WEIGHT_OFFLINE_LEXICAL_BPS * RRF_INTEGER_SCALE) // (10000 * (rrf_k + best_l))
            if best_g is not None:
                score_int += (WEIGHT_OFFLINE_GRAPH_BPS * RRF_INTEGER_SCALE) // (10000 * (rrf_k + best_g))

        # Pick facet card with best single channel rank for provenance snippet display
        winning_hit = min(
            fam_hits,
            key=lambda h: (
                min(
                    r
                    for r in (
                        h.dense_rank if dense_channel_available else None,
                        h.lexical_rank,
                        h.graph_rank,
                        999_999,
                    )
                    if r is not None and r > 0
                ),
                h.facet_kind.value,
            ),
        )
        candidates.append(
            RankedFamilyCandidate(
                family_code=fam_u,
                fused_score_scaled_int=score_int,
                best_dense_rank=best_d,
                best_lexical_rank=best_l,
                best_graph_rank=best_g,
                winning_facet=winning_hit.facet_kind,
                retrieval_mode=mode,
            )
        )

    candidates.sort(key=lambda c: (-c.fused_score_scaled_int, c.family_code))
    return tuple(candidates[:top_k])

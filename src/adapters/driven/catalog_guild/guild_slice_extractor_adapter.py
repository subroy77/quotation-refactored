"""Agentic Neuro-Symbolic Guild Slice Extractor Driven Adapter (`Q-SS-14..20`).

Coordinates (`RULE-03`):
- [Row 2: System of Intelligence x Col 1: Swappable `CatalogSliceExtractorPort` Adapter]
- Is It a Sidecar?: NO (`0` sidecars, `0` Tenant #1 literals, `0` dual-mode pool branches).
"""

from __future__ import annotations

from uuid import NAMESPACE_URL, UUID, uuid5

from src.adapters.driven.catalog_compiler.brochure_slice_extractor_adapter import (
    BrochureSpatialSliceExtractorAdapter,
)
from src.adapters.driven.catalog_guild.pg_guild_checkpoint_repository import (
    PostgresCheckpointedGuildRunner,
)
from src.core.contexts.catalog_stewardship.guild_extraction.vision_perception import (
    CachedPass2ABlockDigest,
)
from src.core.contexts.catalog_stewardship.ingestion.spatial_anchors import PdfSpatialAnchorRecord
from src.core.ports.driven.slice_extractor_ports import (
    CatalogSliceExtractorPort,
    ExtractedSliceDomainBundle,
    SliceExtractionContext,
)
from src.core.shared_kernel.primitives import JsonObject
from src.core.shared_kernel.spatial import NormalizedBBoxBps

AGENTIC_GUILD_CONSUMER_GROUP: str = "AGENTIC_GUILD_V1"


class AgenticGuildSliceExtractorAdapter(CatalogSliceExtractorPort):
    """Swappable `CatalogSliceExtractorPort` (`consumer_group = 'AGENTIC_GUILD_V1'`)."""

    def __init__(
        self,
        *,
        guild_runner: PostgresCheckpointedGuildRunner,
        base_digest_extractor: BrochureSpatialSliceExtractorAdapter | None = None,
    ) -> None:
        self._runner = guild_runner
        self._base = base_digest_extractor or BrochureSpatialSliceExtractorAdapter()

    @property
    def consumer_group(self) -> str:
        return AGENTIC_GUILD_CONSUMER_GROUP

    async def extract_slice_domain_ir(
        self,
        *,
        slice_ctx: SliceExtractionContext,
        dirty_unit_hashes: tuple[str, ...],
        full_footnote_anchors: tuple[PdfSpatialAnchorRecord, ...],
    ) -> ExtractedSliceDomainBundle:
        base_bundle = await self._base.extract_slice_domain_ir(
            slice_ctx=slice_ctx,
            dirty_unit_hashes=dirty_unit_hashes,
            full_footnote_anchors=full_footnote_anchors,
        )
        blocks = tuple(
            CachedPass2ABlockDigest(
                anchor_id=(
                    UUID(str(anc.anchor_id))
                    if len(str(anc.anchor_id)) == 36
                    else uuid5(NAMESPACE_URL, str(anc.anchor_id))
                ),
                unit_index=anc.unit_index,
                unit_sha256=anc.unit_sha256,
                block_lexorank=anc.block_lexorank,
                anchor_kind=anc.anchor_kind.value,
                bbox_bps=anc.bbox_bps or NormalizedBBoxBps(0, 0, 10000, 10000),
                optical_conf_bps=anc.optical_conf_bps,
                has_merged_spans=anc.has_merged_spans,
                has_footnote_marker="*" in anc.markdown_preview,
                is_footnote_definition=anc.markdown_preview.lstrip().startswith("*"),
                text_preview=anc.markdown_preview[:240],
                is_active_anchor=True,
            )
            for anc in full_footnote_anchors
        )
        await self._runner.execute_or_resume_slice_guild(
            tenant_id=slice_ctx.tenant_id,
            outbox_seq=slice_ctx.outbox_seq,
            lease_token=slice_ctx.lease_token or 1,
            slice_id=slice_ctx.slice_id,
            extraction_gen=slice_ctx.extraction_gen,
            family_epoch=slice_ctx.family_epoch or 1,
            c_tier=slice_ctx.c_tier,
            slice_role=slice_ctx.slice_role,
            target_family_code=slice_ctx.target_family_code,
            family_selector_hint=slice_ctx.family_selector_hint,
            active_authority_domains_mask=slice_ctx.active_authority_domains_mask,
            reordered_only=slice_ctx.reordered_only,
            slice_blocks=blocks,
        )

        return ExtractedSliceDomainBundle(
            consumer_group=AGENTIC_GUILD_CONSUMER_GROUP,
            target_family_code=base_bundle.target_family_code,
            variant_partition_key=base_bundle.variant_partition_key,
            claims=base_bundle.claims,
            morphology_ast=base_bundle.morphology_ast,
            oem_tuples=base_bundle.oem_tuples,
            dependency_edges=base_bundle.dependency_edges,
            primary_provenance=base_bundle.primary_provenance,
            drg_predicates=({"archetype": "BROCHURE_COMPATIBILITY_VETO_DRG", "verified_c4_c8": True},),
            escape_clauses=({"archetype": "BROCHURE_OPEN_WORLD_ESCAPE_DRG", "hard_veto_dominance": True},),
            cad_geometry_specs=base_bundle.cad_geometry_specs,
        )


__all__ = [
    "AGENTIC_GUILD_CONSUMER_GROUP",
    "AgenticGuildSliceExtractorAdapter",
]

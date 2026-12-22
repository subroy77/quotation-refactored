"""Ring 3A Driven Ports for Swappable Catalog Slice Extraction & Rolling Compiler Workspace (`CA-09.2` / `CA-09.3`).

Pure Python 3.12 Typing Protocols and frozen DTOs (`0` Cloud/DB SDK imports, `0` floats, `0` `Any`).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Protocol, runtime_checkable
from uuid import UUID

from src.core.contexts.catalog_stewardship.ingestion.corpus_triage_policy import MarketScopeTag
from src.core.contexts.catalog_stewardship.ingestion.spatial_anchors import PdfSpatialAnchorRecord
from src.core.contexts.catalog_stewardship.ontology_and_morphology.morphology_ast import (
    CompiledFamilyMorphologyAst,
    GateG2BijectiveProofReport,
)
from src.core.contexts.catalog_stewardship.ontology_and_morphology.oem_tuple_matrix import (
    CompiledOemOperatingTuple,
)
from src.core.contexts.catalog_stewardship.ontology_and_morphology.semilattice_reducer import (
    ReconciliationConflictTicket,
    SliceDomainClaim,
    SpatialProvenanceRef,
    canonical_json_sha256,
)
from src.core.shared_kernel.primitives import JsonValue
from src.core.shared_kernel.supply.supply_guild_contracts import CompiledSafetyDrgBundle
from src.core.shared_kernel.supply.supply_port_detox_contracts import (
    ReducedDomainProjectionDto,
    SourceSliceRefDto,
)

BOOTSTRAP_SEED_CONSUMER_GROUP: str = "BOOTSTRAP_SEED_V0"


class CatalogBuildNotFoundError(LookupError):
    """Raised when a caller requests a specific `build_id` that does not exist for the tenant."""


SupplyBuildNotFoundError = CatalogBuildNotFoundError


@dataclass(frozen=True, slots=True)
class SliceExtractionContext:
    """Slice execution context passed into `CatalogSliceExtractorPort.extract_slice_domain_ir()`."""

    tenant_id: UUID
    slice_id: UUID
    artifact_id: UUID
    original_filename: str
    extraction_gen: int
    target_family_code: str
    variant_partition_key: str = "ROOT"
    c_tier: str = "TIER_C1_PRIMARY"
    slice_role: str = "PRIMARY_CATALOG"
    market_scope: MarketScopeTag = MarketScopeTag.GLOBAL_ALL
    edition_rank: int = 1
    active_authority_domains_mask: tuple[str, ...] = ()
    unit_indices: tuple[int, ...] = ()
    outbox_seq: int | None = None
    lease_token: int | None = None
    family_epoch: int | None = None
    family_selector_hint: str | None = None
    reordered_only: bool = False
    force_full_slice_reextract: bool = False


@dataclass(frozen=True, slots=True)
class ExtractedDependencyEdgeSpec:
    """Reverse-dependency edge (`C2 -> C1`, `X`-coupling, statutory cousin, upgrade sibling) emitted per slice."""

    from_family_code: str
    to_family_code: str
    dependency_kind: str
    rationale: str = ""

    def to_dict(self) -> dict[str, str]:
        return {
            "from_family_code": self.from_family_code,
            "to_family_code": self.to_family_code,
            "dependency_kind": self.dependency_kind,
            "rationale": self.rationale,
        }


@dataclass(frozen=True, slots=True)
class ExtractedSliceDomainBundle:
    """Relocatable `.o` per-slice domain bundle returned by `CatalogSliceExtractorPort`."""

    consumer_group: str
    target_family_code: str
    variant_partition_key: str
    claims: tuple[SliceDomainClaim, ...]
    morphology_ast: CompiledFamilyMorphologyAst | None = None
    oem_tuples: tuple[CompiledOemOperatingTuple, ...] = ()
    dependency_edges: tuple[ExtractedDependencyEdgeSpec, ...] = ()
    primary_provenance: SpatialProvenanceRef | None = None
    drg_predicates: tuple[CompiledSafetyDrgBundle, ...] = ()
    escape_clauses: tuple[ReducedDomainProjectionDto, ...] = ()
    cad_geometry_specs: tuple[ReducedDomainProjectionDto, ...] = ()

    @property
    def bundle_sha256(self) -> str:
        return canonical_json_sha256(self.to_storage_dict())

    def to_storage_dict(self) -> dict[str, JsonValue]:
        def _entry_to_json(entry: object) -> dict[str, JsonValue]:
            if isinstance(entry, Mapping):
                return dict(entry)
            if isinstance(entry, CompiledSafetyDrgBundle):
                return {
                    "tenant_id": str(entry.tenant_id),
                    "slice_id": str(entry.slice_id),
                    "family_code": entry.family_code,
                    "variant_partition_key": entry.variant_partition_key,
                    "candidate_claim_count": entry.candidate_claim_count,
                    "cegar_turns_used": entry.cegar_turns_used,
                    "compiler_slot_used": entry.compiler_slot_used,
                    "bundle_sha256": entry.bundle_sha256,
                }
            if isinstance(entry, ReducedDomainProjectionDto):
                return {
                    "slot_key": entry.slot_key,
                    "canonical_value_tokens": list(entry.canonical_value_tokens),
                    "domain_cardinality": entry.domain_cardinality,
                    "is_closed_enumeration": entry.is_closed_enumeration,
                    "primary_anchor_sha256": entry.primary_anchor_sha256,
                }
            raise TypeError(f"Unsupported slice bundle entry type: {type(entry).__name__}")

        return {
            "consumer_group": self.consumer_group,
            "target_family_code": self.target_family_code,
            "variant_partition_key": self.variant_partition_key,
            "claims": [
                {
                    "slice_id": c.slice_id,
                    "artifact_id": c.artifact_id,
                    "extraction_gen": c.extraction_gen,
                    "c_tier": c.c_tier,
                    "slice_role": c.slice_role,
                    "market_scope": c.market_scope.value,
                    "edition_rank": c.edition_rank,
                    "authority_domain": c.authority_domain.value,
                    "field_key": c.field_key,
                    "claim_value": c.claim_value,
                    "numeric_ceiling": str(c.numeric_ceiling) if c.numeric_ceiling is not None else None,
                    "numeric_floor": str(c.numeric_floor) if c.numeric_floor is not None else None,
                    "mutates_host_slot": c.mutates_host_slot,
                    "active_domains_mask": list(c.active_domains_mask),
                    "provenance": c.provenance.to_dict() if c.provenance is not None else None,
                }
                for c in self.claims
            ],
            "morphology_ast": self.morphology_ast.to_dict() if self.morphology_ast is not None else None,
            "oem_tuples": [r.to_dict() for r in self.oem_tuples],
            "dependency_edges": [e.to_dict() for e in self.dependency_edges],
            "primary_provenance": (
                self.primary_provenance.to_dict() if self.primary_provenance is not None else None
            ),
            "drg_predicates": [_entry_to_json(d) for d in self.drg_predicates],
            "escape_clauses": [_entry_to_json(e) for e in self.escape_clauses],
            "cad_geometry_specs": [_entry_to_json(g) for g in self.cad_geometry_specs],
        }


@runtime_checkable
class CatalogSliceExtractorPort(Protocol):
    """Driven Port (`CA-09.2`): Swappable slice reader (`BrochureSpatialDigest` -> `AgenticGuild`)."""

    @property
    def consumer_group(self) -> str: ...

    async def extract_slice_domain_ir(
        self,
        *,
        slice_ctx: SliceExtractionContext,
        dirty_unit_hashes: tuple[str, ...],
        full_footnote_anchors: tuple[PdfSpatialAnchorRecord, ...],
    ) -> ExtractedSliceDomainBundle: ...


SupplySliceExtractorPort = CatalogSliceExtractorPort


@dataclass(frozen=True, slots=True)
class CatalogStudioStageReadiness:
    """PG16-derived Catalog Studio progressive stage readiness (`FR-09A-02` / `INV-EP-08`)."""

    vertical_pack_bound: bool = False
    active_pack_ref: str | None = None
    all_packs_ratified: bool = False
    stationery_c8_passed: bool = True
    stationery_verified_anchors: int = 6
    stationery_required_anchors: int = 6
    statutory_cert_count: int = 0
    expired_or_revoked_cert_count: int = 0
    expiring_soon_cert_count: int = 0
    safety_red_queue_count: int = 0
    steward_amber_queue_count: int = 0
    pending_pack_proposal_count: int = 0
    pending_normative_draft_count: int = 0
    unpinned_hydrotest_count: int = 0
    open_safety_conflict_count: int = 0
    unsigned_safety_envelope_count: int = 0
    open_diagnostic_count: int = 0
    open_brochure_gap_count: int = 0
    material_pick_order_preview: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, JsonValue]:
        return {
            "vertical_pack_bound": self.vertical_pack_bound,
            "active_pack_ref": self.active_pack_ref,
            "all_packs_ratified": self.all_packs_ratified,
            "stationery_c8_passed": self.stationery_c8_passed,
            "stationery_verified_anchors": self.stationery_verified_anchors,
            "stationery_required_anchors": self.stationery_required_anchors,
            "statutory_cert_count": self.statutory_cert_count,
            "expired_or_revoked_cert_count": self.expired_or_revoked_cert_count,
            "expiring_soon_cert_count": self.expiring_soon_cert_count,
            "safety_red_queue_count": self.safety_red_queue_count,
            "steward_amber_queue_count": self.steward_amber_queue_count,
            "pending_pack_proposal_count": self.pending_pack_proposal_count,
            "pending_normative_draft_count": self.pending_normative_draft_count,
            "unpinned_hydrotest_count": self.unpinned_hydrotest_count,
            "open_safety_conflict_count": self.open_safety_conflict_count,
            "unsigned_safety_envelope_count": self.unsigned_safety_envelope_count,
            "open_diagnostic_count": self.open_diagnostic_count,
            "open_brochure_gap_count": self.open_brochure_gap_count,
            "material_pick_order_preview": list(self.material_pick_order_preview),
        }


@dataclass(frozen=True, slots=True)
class CadGeometryCapabilitiesDto:
    """Domain-agnostic CAD geometry applicability flags (`LAW-2.4` / `INV-2.5`)."""

    has_affine_span: bool = False
    has_pad_tiler: bool = False
    has_chamber_split: bool = False
    has_coupled_stackup: bool = False

    def to_dict(self) -> dict[str, bool]:
        return {
            "has_affine_span": self.has_affine_span,
            "has_pad_tiler": self.has_pad_tiler,
            "has_chamber_split": self.has_chamber_split,
            "has_coupled_stackup": self.has_coupled_stackup,
        }


@dataclass(frozen=True, slots=True)
class RollingBuildWorkspaceSummary:
    """Summary of the active `DRAFT_ROLLING` build workspace & sealed epoch header."""

    tenant_id: str
    build_id: str
    build_state: str
    extractor_consumer_group: str
    active_epoch_code: str | None
    active_epoch_merkle_root: str | None
    compiled_family_count: int
    gate_g2_verified_count: int
    oem_tuple_row_count: int
    open_red_conflict_count: int
    pending_outbox_count: int
    pending_dirty_family_count: int
    progress_seq: int
    updated_at_utc: str
    committed_cohort_slice_count: int = 0
    uncommitted_staged_slice_count: int = 0
    is_persisted_build: bool = True
    stage_readiness: CatalogStudioStageReadiness = field(
        default_factory=CatalogStudioStageReadiness
    )

    def to_dict(self) -> dict[str, JsonValue]:
        return {
            "tenant_id": self.tenant_id,
            "build_id": self.build_id,
            "build_state": self.build_state,
            "extractor_consumer_group": self.extractor_consumer_group,
            "active_epoch_code": self.active_epoch_code,
            "active_epoch_merkle_root": self.active_epoch_merkle_root,
            "compiled_family_count": self.compiled_family_count,
            "gate_g2_verified_count": self.gate_g2_verified_count,
            "oem_tuple_row_count": self.oem_tuple_row_count,
            "open_red_conflict_count": self.open_red_conflict_count,
            "pending_outbox_count": self.pending_outbox_count,
            "pending_dirty_family_count": self.pending_dirty_family_count,
            "progress_seq": self.progress_seq,
            "updated_at_utc": self.updated_at_utc,
            "committed_cohort_slice_count": self.committed_cohort_slice_count,
            "uncommitted_staged_slice_count": self.uncommitted_staged_slice_count,
            "is_persisted_build": self.is_persisted_build,
            "stage_readiness": self.stage_readiness.to_dict(),
        }


@dataclass(frozen=True, slots=True)
class CompiledFamilyExplorerCard:
    """List card for Catalog Studio Family Ontology, Morphology & OEM Explorer."""

    family_code: str
    variant_partition_key: str
    display_title: str
    authority_tier: str
    morphology_archetype: str
    printed_prefix_token: str
    slot_count: int
    discrete_sku_count: int
    eto_field_count: int
    oem_row_count: int
    must_attach_barrier_count: int
    gate_g2_passed: bool
    gate_g2_passed_samples: int
    gate_g2_total_samples: int
    open_conflict_count: int
    primary_provenance: SpatialProvenanceRef | None = None
    proposer_entra_oid: str | None = None

    def to_dict(self) -> dict[str, JsonValue]:
        return {
            "family_code": self.family_code,
            "variant_partition_key": self.variant_partition_key,
            "display_title": self.display_title,
            "authority_tier": self.authority_tier,
            "morphology_archetype": self.morphology_archetype,
            "printed_prefix_token": self.printed_prefix_token,
            "slot_count": self.slot_count,
            "discrete_sku_count": self.discrete_sku_count,
            "eto_field_count": self.eto_field_count,
            "oem_row_count": self.oem_row_count,
            "must_attach_barrier_count": self.must_attach_barrier_count,
            "gate_g2_passed": self.gate_g2_passed,
            "gate_g2_passed_samples": self.gate_g2_passed_samples,
            "gate_g2_total_samples": self.gate_g2_total_samples,
            "open_conflict_count": self.open_conflict_count,
            "primary_provenance": (
                self.primary_provenance.to_dict() if self.primary_provenance is not None else None
            ),
            "proposer_entra_oid": self.proposer_entra_oid,
        }


@dataclass(frozen=True, slots=True)
class CompiledFamilyExplorerDetail:
    """Full compiled detail for one `(family_code, variant_partition_key)` in Catalog Studio."""

    build_id: str
    family_code: str
    variant_partition_key: str
    display_title: str
    authority_tier: str
    morphology_ast: CompiledFamilyMorphologyAst
    gate_g2_report: GateG2BijectiveProofReport
    oem_tuples: tuple[CompiledOemOperatingTuple, ...]
    reduced_domains: Mapping[str, ReducedDomainProjectionDto]
    domain_provenance: Mapping[str, SpatialProvenanceRef]
    conflict_tickets: tuple[ReconciliationConflictTicket, ...]
    dependency_edges: tuple[ExtractedDependencyEdgeSpec, ...] = field(default_factory=tuple)
    source_slices: tuple[SourceSliceRefDto, ...] = field(default_factory=tuple)
    cad_geometry_capabilities: CadGeometryCapabilitiesDto | None = None
    proposer_entra_oid: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.reduced_domains, MappingProxyType):
            object.__setattr__(
                self,
                "reduced_domains",
                MappingProxyType(dict(self.reduced_domains)),
            )
        if not isinstance(self.domain_provenance, MappingProxyType):
            object.__setattr__(
                self,
                "domain_provenance",
                MappingProxyType(dict(self.domain_provenance)),
            )

    def to_dict(self) -> dict[str, JsonValue]:
        def _rd_to_dict(v: object) -> dict[str, JsonValue]:
            if isinstance(v, Mapping):
                return dict(v)
            if isinstance(v, ReducedDomainProjectionDto):
                return {
                    "slot_key": v.slot_key,
                    "canonical_value_tokens": list(v.canonical_value_tokens),
                    "domain_cardinality": v.domain_cardinality,
                    "is_closed_enumeration": v.is_closed_enumeration,
                    "primary_anchor_sha256": v.primary_anchor_sha256,
                }
            raise TypeError(f"Unsupported reduced domain type: {type(v).__name__}")

        def _slice_to_dict(s: object) -> dict[str, JsonValue]:
            if isinstance(s, Mapping):
                return dict(s)
            if isinstance(s, SourceSliceRefDto):
                return {
                    "slice_id": s.slice_id,
                    "artifact_id": s.artifact_id,
                    "family_code": s.family_code,
                    "variant_partition_key": s.variant_partition_key,
                    "page_start_index": s.page_start_index,
                    "page_end_index": s.page_end_index,
                    "bundle_sha256": s.bundle_sha256,
                }
            raise TypeError(f"Unsupported source slice ref type: {type(s).__name__}")

        return {
            "build_id": self.build_id,
            "family_code": self.family_code,
            "variant_partition_key": self.variant_partition_key,
            "display_title": self.display_title,
            "authority_tier": self.authority_tier,
            "morphology_ast": self.morphology_ast.to_dict(),
            "gate_g2_report": self.gate_g2_report.to_dict(),
            "oem_tuples": [r.to_dict() for r in self.oem_tuples],
            "reduced_domains": {k: _rd_to_dict(v) for k, v in self.reduced_domains.items()},
            "domain_provenance": {k: v.to_dict() for k, v in self.domain_provenance.items()},
            "conflict_tickets": [t.to_dict() for t in self.conflict_tickets],
            "dependency_edges": [e.to_dict() for e in self.dependency_edges],
            "source_slices": [_slice_to_dict(s) for s in self.source_slices],
            "cad_geometry_capabilities": (
                self.cad_geometry_capabilities.to_dict()
                if self.cad_geometry_capabilities is not None
                else None
            ),
            "proposer_entra_oid": self.proposer_entra_oid,
        }


@dataclass(frozen=True, slots=True)
class CompilerDrainRunReport:
    """Execution summary of one Queue 1 + Queue 2 Salsa compilation pass."""

    tenant_id: str
    build_id: str
    consumer_group: str
    outbox_events_claimed: int
    outbox_events_applied: int
    outbox_events_skipped_idempotent: int
    bootstrap_seeded_slices: int
    dirty_families_lowered: int
    compiled_family_count: int
    gate_g2_verified_count: int
    oem_tuple_row_count: int
    open_red_conflict_count: int

    def to_dict(self) -> dict[str, JsonValue]:
        return {
            "tenant_id": self.tenant_id,
            "build_id": self.build_id,
            "consumer_group": self.consumer_group,
            "outbox_events_claimed": self.outbox_events_claimed,
            "outbox_events_applied": self.outbox_events_applied,
            "outbox_events_skipped_idempotent": self.outbox_events_skipped_idempotent,
            "bootstrap_seeded_slices": self.bootstrap_seeded_slices,
            "dirty_families_lowered": self.dirty_families_lowered,
            "compiled_family_count": self.compiled_family_count,
            "gate_g2_verified_count": self.gate_g2_verified_count,
            "oem_tuple_row_count": self.oem_tuple_row_count,
            "open_red_conflict_count": self.open_red_conflict_count,
        }


@runtime_checkable
class CatalogCompilerRepositoryPort(Protocol):
    """Driven Port (`CA-09.3` / `CA-09.5`): Rolling `build_id`, Salsa Queue 1/2 & Explorer Read Port."""

    async def get_or_create_rolling_build_summary(
        self,
        tenant_id: UUID,
    ) -> RollingBuildWorkspaceSummary: ...

    async def get_rolling_build_summary_readonly(
        self,
        tenant_id: UUID,
        *,
        build_id: UUID | None = None,
    ) -> RollingBuildWorkspaceSummary: ...

    async def run_salsa_compiler_drain(
        self,
        tenant_id: UUID,
        *,
        extractor_port: CatalogSliceExtractorPort,
        worker_id: str = "compiler-worker",
        bootstrap_from_active_slices_if_empty: bool = True,
        force_reextract_active_slices: bool = False,
        max_outbox_events: int = 250,
    ) -> CompilerDrainRunReport: ...

    async def list_compiled_families(
        self,
        tenant_id: UUID,
        *,
        build_id: UUID | None = None,
        morphology_filter: str | None = None,
        tier_filter: str | None = None,
        query_text: str | None = None,
    ) -> tuple[RollingBuildWorkspaceSummary, tuple[CompiledFamilyExplorerCard, ...]]: ...

    async def get_compiled_family_detail(
        self,
        tenant_id: UUID,
        *,
        family_code: str,
        variant_partition_key: str = "ROOT",
        build_id: UUID | None = None,
    ) -> CompiledFamilyExplorerDetail | None: ...

    async def list_conflict_tickets(
        self,
        tenant_id: UUID,
        *,
        build_id: UUID | None = None,
        only_open: bool = False,
    ) -> tuple[ReconciliationConflictTicket, ...]: ...

    async def rotate_new_copy_on_write_build_async(
        self,
        tenant_id: UUID,
        *,
        source_build_id: UUID | None = None,
    ) -> UUID: ...


SupplyCompilerRepositoryPort = CatalogCompilerRepositoryPort

__all__ = [
    "BOOTSTRAP_SEED_CONSUMER_GROUP",
    "CadGeometryCapabilitiesDto",
    "CatalogBuildNotFoundError",
    "CatalogCompilerRepositoryPort",
    "CatalogSliceExtractorPort",
    "CatalogStudioStageReadiness",
    "CompiledFamilyExplorerCard",
    "CompiledFamilyExplorerDetail",
    "CompilerDrainRunReport",
    "ExtractedDependencyEdgeSpec",
    "ExtractedSliceDomainBundle",
    "RollingBuildWorkspaceSummary",
    "SliceExtractionContext",
    "SupplyBuildNotFoundError",
    "SupplyCompilerRepositoryPort",
    "SupplySliceExtractorPort",
]

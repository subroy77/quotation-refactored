"""Ring 3A Driven Ports for Quotation Synthesis, Intake, Notary, Repository & Rendering.

Pure Python 3.12 Protocols and frozen DTOs (`0` external SDKs, `0` `typing.Any`, `0` floats,
`0` upward imports to `use_cases`).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from types import MappingProxyType
from typing import Protocol, runtime_checkable
from uuid import UUID

# Finding C-03 (Zero Shadow Enum): Re-export live UploadLaneKind — 0 duplicate class definition!
from src.core.contexts.catalog_stewardship.ingestion.upload_contracts import (
    UploadLaneKind as UploadLaneKind,
)
from src.core.contexts.commercial_pricing.aggregates import CommercialPricingAggregate
from src.core.contexts.commercial_terms_risk.aggregates import CommercialTermsRiskAggregate
from src.core.contexts.intake_triage.aggregates import (
    EnquiryIntakeAggregate,
    EvalSplitPartition,
    PacketArtifactClassification,
    SourceSpanAnchor,
)
from src.core.contexts.proposal_closure.aggregates import (
    RenderedArtifactBundle,
    WholeQuoteAggregateState,
)
from src.core.contexts.sourcing_costing.aggregates import VendorSourcingAggregate
from src.core.contexts.technical_engineering.aggregates import HumanCorrectionEvent
from src.core.shared_kernel.lyapunov_and_attention_contracts import ReversibleStateHandle
from src.core.shared_kernel.primitives import (
    ApprovalGrant,
    CompositeVersionVector,
    FrozenQuoteSnapshot,
    GuardrailCommitGrant,
    JsonObject,
    RatifiedConditionalHold,
    TenantId,
    WalLsn,
)
from src.core.systems.catalog_ontology_engine import (
    DirectedOntologyEdge,
    FamilyOntologySchema,
    FluidMaterialCompatibilityRule,
    FluidThermodynamicNode,
    GrammarSlotNode,
    LexicalNormalizationLattice,
    LinkerVerificationReport,
    MaterialPropertyNode,
    PhysicsConstantsEnvelope,
)
from src.core.systems.configuration_synthesis_engine import (
    LiftedClusterProposal,
    PrunedDualGraphSlice,
)
from src.core.systems.quotation_evaluation_oracle import (
    CaseEvaluationScorecard,
    CaseUATScorecard,
    GroundTruthOfferAST,
)
from src.core.systems.specification_compliance_engine import SchedulePreservingSpecCluster


@dataclass(frozen=True, slots=True)
class CartridgeEpochMetadata:
    cartridge_epoch_id: str
    tenant_id: str
    merkle_root_sha256: str
    leaf_ont_sha256: str
    leaf_policy_sha256: str
    leaf_workflow_sha256: str
    leaf_pref_val_sha256: str
    leaf_crucible_sha256: str
    lifecycle_state: str
    catalog_pdf_count: int


@runtime_checkable
class CartridgeRegistryPort(Protocol):
    """Driven Port: Loads sealed 5-Leaf Merkle Tenant Cartridge epochs."""

    def get_active_epoch_metadata(self) -> CartridgeEpochMetadata: ...
    def get_all_families(self) -> tuple[FamilyOntologySchema, ...]: ...
    def get_family_by_id(self, family_id: str) -> FamilyOntologySchema | None: ...
    def get_subgrammars(self) -> dict[str, tuple[GrammarSlotNode, ...]]: ...
    def get_directed_edges(self) -> tuple[DirectedOntologyEdge, ...]: ...
    def get_fluid_compatibility_rules(self) -> tuple[FluidMaterialCompatibilityRule, ...]: ...
    def get_lexical_lattice(self) -> LexicalNormalizationLattice: ...
    def get_physics_envelope(self) -> PhysicsConstantsEnvelope: ...
    def get_material_nodes(self) -> dict[str, MaterialPropertyNode]: ...
    def get_fluid_nodes(self) -> dict[str, FluidThermodynamicNode]: ...
    def get_runtime_policies(self) -> JsonObject: ...
    def run_static_linker_check(self) -> LinkerVerificationReport: ...
    def get_eval_split_partition(self, canonical_case_id: str) -> EvalSplitPartition: ...


@runtime_checkable
class DualGraphRetrievalPort(Protocol):
    """Driven Port: Hybrid RRF (Dense Vector + BM25 + Graph Walk) -> pruned Dual-Graph slice (`0` floats)."""

    def retrieve_pruned_neighborhood(
        self,
        query_text: str,
        explicit_family_hint: str | None = None,
        top_k: int = 3,
    ) -> PrunedDualGraphSlice: ...

    def score_slot_options_rrf(
        self,
        family_id: str,
        slot: GrammarSlotNode,
        query_text: str,
    ) -> tuple[tuple[str, Decimal, tuple[str, ...]], ...]: ...


@runtime_checkable
class DocumentIntakeAirlockPort(Protocol):
    """Driven Port: Deterministic Pre-Ingestion Airlock & Canonical Case Normalizer."""

    def normalize_case_id(self, raw_filename_or_folder: str) -> tuple[str, str]: ...
    def classify_and_airlock_files(
        self,
        canonical_case_id: str,
        file_paths: tuple[str, ...],
    ) -> tuple[tuple[PacketArtifactClassification, ...], tuple[PacketArtifactClassification, ...]]: ...


@runtime_checkable
class DocumentLayoutExtractionPort(Protocol):
    """Driven Port: Frugal 3-Tier Multimodal Extractor with `< 3 pt` injection stripping."""

    def ingest_case_packet(
        self,
        canonical_case_id: str,
        pinned_cartridge_sha256: str,
        file_paths: tuple[str, ...],
    ) -> EnquiryIntakeAggregate: ...


@runtime_checkable
class DrawingGeometryExtractionPort(Protocol):
    """Driven Port: Targeted `-DRG.pdf` and nameplate image dimension extractor."""

    def extract_drawing_spans(
        self,
        artifact_id: str,
        file_path: str,
        doc_sha256: str,
    ) -> tuple[SourceSpanAnchor, ...]: ...


@runtime_checkable
class ArtifactBlobVaultPort(Protocol):
    """Driven Port: Off-heap Claim-Check binary and polygon vault (`<= 64 KB` URIs)."""

    def store_claim_check_artifact(self, filename: str, content_bytes: bytes) -> tuple[str, str]:
        """Stores the bytes and returns `(claim_check_uri, sha256_hex)`, in that order."""
        ...
    def resolve_claim_check_bytes(self, claim_check_uri: str) -> bytes: ...


@runtime_checkable
class SemanticSlotLifterPort(Protocol):
    """Driven Port: Ontology + Vector/BM25 RRF Semantic Slot Lifter."""

    def lift_intake_to_cluster_proposals(
        self,
        intake: EnquiryIntakeAggregate,
        dual_graph_port: DualGraphRetrievalPort,
        cartridge_port: CartridgeRegistryPort,
    ) -> tuple[LiftedClusterProposal, ...]: ...


@runtime_checkable
class DeferredCommercialScopePort(Protocol):
    """Driven Port: Evaluates Sourcing, Pricing & Commercial Terms scope boundaries."""

    def evaluate_deferred_commercial_scope(
        self,
        canonical_case_id: str,
        v_live: CompositeVersionVector,
        clusters: tuple[SchedulePreservingSpecCluster, ...],
    ) -> tuple[VendorSourcingAggregate, CommercialPricingAggregate, CommercialTermsRiskAggregate]: ...


@runtime_checkable
class GuardrailNotarySidecarPort(Protocol):
    """Driven Port: Isolated Ed25519 Cryptographic Policy & Commit Notary."""

    def verify_and_issue_commit_grant(
        self,
        state: WholeQuoteAggregateState,
        approval_grant: ApprovalGrant,
        snapshot_sha256: str,
    ) -> GuardrailCommitGrant: ...

    def sign_engineer_approval_grant(
        self,
        canonical_case_id: str,
        revision_label: str,
        engineer_id: str,
        client_view_lsn: WalLsn | int,
        expected_v_live: CompositeVersionVector,
        ratified_holds: tuple[RatifiedConditionalHold, ...],
    ) -> ApprovalGrant: ...


@runtime_checkable
class QuoteStateRepositoryPort(Protocol):
    """Driven Port: Transactional 7-Slot OCC SoR + Append-Only Hash-Chained WORM Store."""

    def save_draft_turn_state(self, state: WholeQuoteAggregateState) -> WholeQuoteAggregateState: ...
    def load_quote_state(self, canonical_case_id: str) -> WholeQuoteAggregateState | None: ...
    def commit_verified_quote_turn(
        self,
        state: WholeQuoteAggregateState,
        commit_grant: GuardrailCommitGrant,
        snapshot_payload_json: str,
    ) -> FrozenQuoteSnapshot: ...
    def load_frozen_snapshot(self, snapshot_id: str) -> FrozenQuoteSnapshot | None: ...
    def record_human_correction_event(self, event: HumanCorrectionEvent) -> None: ...


@runtime_checkable
class ProposalDocumentRendererPort(Protocol):
    """Driven Port: Read-Only Native `.docx`, `.pdf` & `.xlsx` Projector (`0` LLM calls)."""

    def render_proposal_bundle(
        self,
        snapshot: FrozenQuoteSnapshot,
        state: WholeQuoteAggregateState,
    ) -> RenderedArtifactBundle: ...


@runtime_checkable
class GroundTruthOfferParserPort(Protocol):
    """Driven Port: Airlocked Ground-Truth `.docx` AST Parser for UAT Oracle."""

    def parse_ground_truth_case(self, canonical_case_id: str) -> GroundTruthOfferAST | None: ...
    def list_paired_ground_truth_case_ids(self, partition_filter: str | None = None) -> tuple[str, ...]: ...
    def evaluate_case_uat_if_available(self, canonical_case_id: str) -> CaseUATScorecard | None: ...


@dataclass(frozen=True, slots=True)
class DocumentLayoutSpan:
    """Single table cell, key-value pair, or text block extracted by `DocumentLayoutIntelligencePort` (`0` floats)."""

    page_number: int
    section_role: str
    text_content: str
    bbox_norm: tuple[Decimal, Decimal, Decimal, Decimal]
    optical_confidence: Decimal
    confidence_band: str
    row_index: int | None = None
    column_header: str | None = None

    def __post_init__(self) -> None:
        coerced_bbox = tuple(
            x if isinstance(x, Decimal) else Decimal(str(x))
            for x in self.bbox_norm
        )
        if len(coerced_bbox) != 4:
            raise ValueError(f"DocumentLayoutSpan.bbox_norm requires 4 coordinates, got {len(coerced_bbox)}.")
        object.__setattr__(self, "bbox_norm", coerced_bbox)
        if not isinstance(self.optical_confidence, Decimal):
            object.__setattr__(self, "optical_confidence", Decimal(str(self.optical_confidence)))


@dataclass(frozen=True, slots=True)
class DocumentLayoutExtractionResult:
    """Structured output of `DocumentLayoutIntelligencePort` (`0` floats)."""

    document_id: str
    filename: str
    media_type: str
    page_count: int
    min_optical_confidence: Decimal
    overall_confidence_band: str
    extracted_markdown: str
    spans: tuple[DocumentLayoutSpan, ...] = ()
    extracted_key_values: Mapping[str, str] | None = None
    extracted_table_rows: tuple[Mapping[str, str], ...] = ()
    quarantined_spans: tuple[DocumentLayoutSpan, ...] = ()
    provider_name: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.min_optical_confidence, Decimal):
            object.__setattr__(
                self, "min_optical_confidence", Decimal(str(self.min_optical_confidence))
            )
        if self.extracted_key_values is not None and not isinstance(
            self.extracted_key_values, MappingProxyType
        ):
            object.__setattr__(
                self,
                "extracted_key_values",
                MappingProxyType(dict(self.extracted_key_values)),
            )
        object.__setattr__(
            self,
            "extracted_table_rows",
            tuple(
                r if isinstance(r, MappingProxyType) else MappingProxyType(dict(r))
                for r in self.extracted_table_rows
            ),
        )


@dataclass(frozen=True, slots=True)
class DrawingGeometryMeasurement:
    """Single geometric dimension or nozzle callout extracted from an engineering drawing (`0` floats)."""

    dimension_name: str
    numeric_value_mm: Decimal | None
    raw_callout_text: str
    page_number: int
    bbox_norm: tuple[Decimal, Decimal, Decimal, Decimal]
    optical_confidence: Decimal
    confidence_band: str

    def __post_init__(self) -> None:
        coerced_bbox = tuple(
            x if isinstance(x, Decimal) else Decimal(str(x))
            for x in self.bbox_norm
        )
        if len(coerced_bbox) != 4:
            raise ValueError(f"DrawingGeometryMeasurement.bbox_norm requires 4 coordinates, got {len(coerced_bbox)}.")
        object.__setattr__(self, "bbox_norm", coerced_bbox)
        if not isinstance(self.optical_confidence, Decimal):
            object.__setattr__(self, "optical_confidence", Decimal(str(self.optical_confidence)))


@dataclass(frozen=True, slots=True)
class DrawingGeometryExtractionResult:
    """Structured output of `DrawingGeometryVisionPort` (`0` floats)."""

    document_id: str
    filename: str
    measurements: tuple[DrawingGeometryMeasurement, ...] = ()
    detected_tag_numbers: tuple[str, ...] = ()
    detected_material_callouts: tuple[str, ...] = ()
    detected_connection_callouts: tuple[str, ...] = ()
    min_optical_confidence: Decimal = Decimal("1.0000")
    provider_name: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.min_optical_confidence, Decimal):
            object.__setattr__(self, "min_optical_confidence", Decimal(str(self.min_optical_confidence)))


@runtime_checkable
class DocumentLayoutIntelligencePort(Protocol):
    """Driven Port: Document Layout & Table Intelligence Extractor."""

    def analyze_document_layout(
        self,
        file_path_str: str,
        document_id: str,
    ) -> DocumentLayoutExtractionResult: ...


@runtime_checkable
class DrawingGeometryVisionPort(Protocol):
    """Driven Port: Engineering Drawing & Nameplate Geometry Vision Extractor."""

    def extract_drawing_geometry(
        self,
        file_path_str: str,
        document_id: str,
    ) -> DrawingGeometryExtractionResult: ...


class DemandPreflightDisposition(StrEnum):
    SKIP_ALREADY_COMMITTED = "SKIP_ALREADY_COMMITTED"
    DEDUP_ALIAS_LINKED_NO_UPLOAD = "DEDUP_ALIAS_LINKED_NO_UPLOAD"
    ATTACH_IN_FLIGHT_JOB = "ATTACH_IN_FLIGHT_JOB"
    BLOCKED_PREVIOUSLY_SECURITY_REJECTED = "BLOCKED_PREVIOUSLY_SECURITY_REJECTED"
    UPLOAD_REQUIRED = "UPLOAD_REQUIRED"


@dataclass(frozen=True, slots=True)
class DemandArtifactPreflightCandidate:
    client_sha256: str           # 64 lowercase hex chars
    byte_size: int               # 1 .. 262_144_000 (250 MiB)
    normalized_relative_path: str
    declared_mime_type: str


@dataclass(frozen=True, slots=True)
class DemandArtifactPreflightDecision:
    client_sha256: str
    normalized_relative_path: str
    disposition: DemandPreflightDisposition
    recommended_lane: UploadLaneKind
    existing_artifact_id: UUID | None
    existing_job_id: UUID | None


@runtime_checkable
class SanitizedStateHandlePort(Protocol):
    """Async port storing and expanding <= 400-tok sanitized cognitive excerpts from demand-rfq-sanitized."""

    async def persist_sanitized_projection_async(
        self,
        *,
        tenant_id: TenantId,
        quote_case_uuid: UUID,
        turn_seq: int,
        sanitized_json_zst_bytes: bytes,
        proj_sha256: str,
    ) -> ReversibleStateHandle: ...

    async def expand_state_handle_async(
        self,
        *,
        tenant_id: TenantId,
        quote_case_uuid: UUID,
        handle: ReversibleStateHandle,
        subgroup_filter: tuple[str, ...],
    ) -> str: ...


@runtime_checkable
class HoldoutScorecardSanitizerPort(Protocol):
    """Airlock guard sanitizing UAT scorecards according to evaluation mode (`BUG-21`)."""

    def sanitize_scorecard_for_mode(
        self,
        scorecard: CaseEvaluationScorecard,
        *,
        evaluation_mode: object,
    ) -> CaseEvaluationScorecard: ...


@runtime_checkable
class GroundTruthHoldoutGuardPort(Protocol):
    """Typed extension on `GroundTruthOfferParserPort` exposing `holdout_guard` (`BUG-21`)."""

    @property
    def holdout_guard(self) -> HoldoutScorecardSanitizerPort | None: ...


@runtime_checkable
class QuoteStateAuditExtensionPort(Protocol):
    """Typed extension on `QuoteStateRepositoryPort` for correction ledger & WORM chain checks (`BUG-21`)."""

    def list_human_correction_events(self) -> tuple[HumanCorrectionEvent, ...]: ...
    def verify_worm_hash_chain(self) -> bool: ...


@runtime_checkable
class NotaryPublicKeyInspectionPort(Protocol):
    """Typed extension on `GuardrailNotarySidecarPort` exposing `notary_public_key_hex` (`BUG-21`)."""

    @property
    def notary_public_key_hex(self) -> str: ...


@runtime_checkable
class ProviderNamedAdapterPort(Protocol):
    """Typed extension exposing `PROVIDER_NAME` metadata without `getattr` reflection (`BUG-21`)."""

    @property
    def PROVIDER_NAME(self) -> str: ...


CatalogCartridgeRegistryPort = CartridgeRegistryPort
HybridCatalogRetrievalPort = DualGraphRetrievalPort
FourGateAirlockPort = DocumentIntakeAirlockPort
StructuredSemanticSlotLifterPort = SemanticSlotLifterPort
CommercialV1StubPort = DeferredCommercialScopePort
ComplianceNotaryPort = GuardrailNotarySidecarPort
QuotationStateRepositoryPort = QuoteStateRepositoryPort
TechnicalProposalExporterPort = ProposalDocumentRendererPort
ReferenceOfferParserPort = GroundTruthOfferParserPort

__all__: tuple[str, ...] = (
    "ArtifactBlobVaultPort",
    "CartridgeEpochMetadata",
    "CartridgeRegistryPort",
    "CatalogCartridgeRegistryPort",
    "CommercialV1StubPort",
    "ComplianceNotaryPort",
    "DeferredCommercialScopePort",
    "DemandArtifactPreflightCandidate",
    "DemandArtifactPreflightDecision",
    "DemandPreflightDisposition",
    "DocumentIntakeAirlockPort",
    "DocumentLayoutExtractionPort",
    "DocumentLayoutExtractionResult",
    "DocumentLayoutIntelligencePort",
    "DocumentLayoutSpan",
    "DrawingGeometryExtractionPort",
    "DrawingGeometryExtractionResult",
    "DrawingGeometryMeasurement",
    "DrawingGeometryVisionPort",
    "DualGraphRetrievalPort",
    "FourGateAirlockPort",
    "GroundTruthHoldoutGuardPort",
    "GroundTruthOfferParserPort",
    "GuardrailNotarySidecarPort",
    "HoldoutScorecardSanitizerPort",
    "HybridCatalogRetrievalPort",
    "NotaryPublicKeyInspectionPort",
    "ProposalDocumentRendererPort",
    "ProviderNamedAdapterPort",
    "QuotationStateRepositoryPort",
    "QuoteStateAuditExtensionPort",
    "QuoteStateRepositoryPort",
    "ReferenceOfferParserPort",
    "SanitizedStateHandlePort",
    "SemanticSlotLifterPort",
    "StructuredSemanticSlotLifterPort",
    "TechnicalProposalExporterPort",
    "UploadLaneKind",
)

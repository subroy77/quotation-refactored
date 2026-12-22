"""Ring 3B Use Case: Sole `v_intake` Writer & Parallel Read-Only Multimodal Intake Coordinator (`intake_dossier_coordinator.py`).

Pure Python 3.12 async orchestrator (`0` external SDKs, `0` adapter imports, `0` floats,
`0` `Any`, `0` persistence handles, `0` tenant/brand/country literals). Enforces:
- Conjunctive 4-set `v_intake` positive allowlist (plus mandatory `redacted_projection_blob_uri`
  for chiral turnaround workbooks) failing closed via `Wall1QuarantineBypassError`
- Strict 2-set positive allowlist before any `DemandVisionInspectionPort` call
- Parallel read-only `DocumentExtractionWorkerPort` and `VisionCadExtractionWorkerPort` fan-out
  under `asyncio.TaskGroup` with deterministic `(source_doc_sha256, page_num, lexo_rank)` ordering
- Tier-0 model-string normalization (`normalize_model_string_tier0`), 1536d hybrid retrieval
  (`CatalogRetrievalPort.retrieve_candidates`), PDF annotation classification
  (`classify_page_annotations`), 5-way portfolio scope routing & 100% tag conservation
  (`PortfolioScopeRouter`, `TagConservationVerifier`), and two-tier quotient compaction
  (`FunctionalGroupingAndQuotientEngine`, `TriOrganSeverabilityGuard`)
- Sole `v_intake` durable commit via `IntakeDossierCommitPort.commit_intake_dossier_async`
"""

from __future__ import annotations

import asyncio
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from uuid import UUID

from src.core.contexts.intake_triage.aggregates import (
    AirlockDisposition,
    PacketArtifactClassification,
    PostOcrVerificationState,
)
from src.core.ports.driven.bundle_and_retrieval_ports import (
    CatalogRetrievalPort,
    CatalogRetrievalQuery,
    CatalogRetrievalResult,
)
from src.core.ports.driven.buyer_packet_extraction_port import (
    BuyerPacketExtractionPort,
    ExtractedArtifactLayout,
    PacketArtifactRef,
)
from src.core.ports.driven.demand_vision_ports import DemandVisionInspectionPort
from src.core.ports.driven.intake_extraction_ports import (
    DocumentExtractionWorkerPort,
    ExtractedArtifactFragment,
    IntakeDossierCommitPort,
    VisionCadExtractionWorkerPort,
)
from src.core.ports.driven.quotation_driven_ports import CartridgeRegistryPort
from src.core.ports.driven.scope_routing_policy_ports import (
    PortfolioScopePolicyPort,
    ScopeRoutingRepositoryPort,
)
from src.core.shared_kernel.constitutional_walls import Wall1QuarantineBypassError
from src.core.shared_kernel.optical_metrology_policy import OpticalMetrologyPolicyProfile
from src.core.shared_kernel.pdf_visual_signals import (
    ClassifiedPdfAnnotation,
    DemandVisionInspectionRequest,
    DemandVisionInspectionResult,
    PdfAnnotationWitness,
)
from src.core.shared_kernel.primitives import TenantId
from src.core.shared_kernel.schedule_quotient_models import (
    FunctionalEngineeringGroup,
    HazardousAreaEnvelope,
    NormalizedRequirementLine,
    OperatingEnvironmentEnvelope,
    TwoTierQuotientPlan,
)
from src.core.shared_kernel.scope_routing_models import (
    DecomposedTagUnit,
    InputTagIdentity,
    LineScopeDisposition,
    PortfolioScopePolicy,
    ScopeRoutingDecision,
    TagConservationReport,
)
from src.core.systems.legacy_obsolescence_mapper import LegacyToModernTransducerSpec
from src.core.systems.model_string_normalizer import (
    ModelStringNormalizationResult,
    normalize_model_string_tier0,
)
from src.core.systems.pdf_annotation_classifier import (
    PageTextSpanBBox,
    classify_page_annotations,
)
from src.core.systems.portfolio_scope_router import (
    PortfolioScopeRouter,
    TagConservationVerifier,
)
from src.core.systems.schedule_quotient_engine import (
    FunctionalGroupingAndQuotientEngine,
    TriOrganSeverabilityGuard,
)

ALLOWED_INTAKE_AIRLOCK_DISPOSITIONS: frozenset[AirlockDisposition] = frozenset(
    {
        AirlockDisposition.ADMIT_TECHNICAL_EVIDENCE,
        AirlockDisposition.CHIRAL_TURNAROUND_SCHEDULE,
        AirlockDisposition.ADMIT_BUYER_ANNOTATED_REVISION,
        AirlockDisposition.ADMIT_SUBVENDOR_TECHNICAL_OFFER,
    }
)

ALLOWED_INTAKE_POST_OCR_STATES: frozenset[PostOcrVerificationState] = frozenset(
    {
        PostOcrVerificationState.NOT_REQUIRED,
        PostOcrVerificationState.VERIFIED_ADMITTED,
    }
)

ALLOWED_VISION_AIRLOCK_DISPOSITIONS: frozenset[AirlockDisposition] = frozenset(
    {
        AirlockDisposition.ADMIT_TECHNICAL_EVIDENCE,
        AirlockDisposition.ADMIT_BUYER_ANNOTATED_REVISION,
    }
)


@dataclass(frozen=True, slots=True)
class AdmittedIntakeArtifactEnvelope:
    """Typed artifact input carrying explicit chiral redaction projection URI for P-15 enforcement."""

    classification: PacketArtifactClassification
    redacted_projection_blob_uri: str | None = None
    media_type: str = "application/pdf"
    ocr_page_budget: int = 25


@dataclass(frozen=True, slots=True)
class ScopeRoutingTagInput:
    """Single decomposed buyer tag unit paired with description text for 5-way portfolio routing."""

    input_tag: InputTagIdentity
    decomposed_unit: DecomposedTagUnit
    description_text: str
    citation_span_ids: tuple[str, ...]
    airlock_disposition: AirlockDisposition = AirlockDisposition.ADMIT_TECHNICAL_EVIDENCE
    post_ocr_state: PostOcrVerificationState = PostOcrVerificationState.NOT_REQUIRED


@dataclass(frozen=True, slots=True)
class IntakeDossierCoordinationResult:
    """Immutable dossier output committed under the sole `v_intake` ownership lock."""

    quote_case_uuid: UUID
    revision_label: str
    committed_v_intake: int
    sorted_fragments: tuple[ExtractedArtifactFragment, ...]
    extracted_layouts: tuple[ExtractedArtifactLayout, ...]
    vision_results: tuple[DemandVisionInspectionResult, ...]
    classified_annotations: tuple[ClassifiedPdfAnnotation, ...]
    normalized_model_hits: tuple[ModelStringNormalizationResult, ...]
    retrieval_results: tuple[CatalogRetrievalResult, ...]
    scope_decisions: tuple[ScopeRoutingDecision, ...]
    tag_conservation_report: TagConservationReport | None
    quotient_plan: TwoTierQuotientPlan | None


class IntakeDossierCoordinator:
    """Sole `v_intake` writer coordinating parallel read-only extraction, routing, and quotient compaction."""

    def __init__(
        self,
        *,
        document_worker_port: DocumentExtractionWorkerPort,
        vision_cad_worker_port: VisionCadExtractionWorkerPort | None,
        intake_commit_port: IntakeDossierCommitPort,
        packet_extraction_port: BuyerPacketExtractionPort | None = None,
        vision_inspection_port: DemandVisionInspectionPort | None = None,
        catalog_retrieval_port: CatalogRetrievalPort | None = None,
        cartridge_registry_port: CartridgeRegistryPort | None = None,
        scope_policy_port: PortfolioScopePolicyPort | None = None,
        scope_repository_port: ScopeRoutingRepositoryPort | None = None,
    ) -> None:
        self._doc_worker = document_worker_port
        self._vision_cad_worker = vision_cad_worker_port
        self._commit_port = intake_commit_port
        self._packet_extractor = packet_extraction_port
        self._vision_port = vision_inspection_port
        self._retrieval_port = catalog_retrieval_port
        self._cartridge_port = cartridge_registry_port
        self._scope_policy_port = scope_policy_port
        self._scope_repo_port = scope_repository_port

    @staticmethod
    def assert_intake_allowlist(
        *,
        tenant_id: TenantId,
        envelopes: Sequence[AdmittedIntakeArtifactEnvelope],
    ) -> None:
        """Fail-closed conjunctive 4-set `v_intake` allowlist and chiral redaction URI verification."""
        sanitized_prefix = f"blob://demand-rfq-sanitized/{str(tenant_id.value).lower()}/"
        for env in envelopes:
            cls_item = env.classification
            if cls_item.disposition not in ALLOWED_INTAKE_AIRLOCK_DISPOSITIONS:
                raise Wall1QuarantineBypassError(
                    f"V_INTAKE_UNADMITTED_DISPOSITION:{cls_item.artifact_id}:{cls_item.disposition.value}"
                )
            if cls_item.post_ocr_state not in ALLOWED_INTAKE_POST_OCR_STATES:
                raise Wall1QuarantineBypassError(
                    f"V_INTAKE_UNVERIFIED_POST_OCR:{cls_item.artifact_id}:{cls_item.post_ocr_state.value}"
                )
            if cls_item.disposition is AirlockDisposition.CHIRAL_TURNAROUND_SCHEDULE:
                redacted_uri = (env.redacted_projection_blob_uri or "").strip()
                if not redacted_uri or ".." in redacted_uri or not redacted_uri.startswith(sanitized_prefix):
                    raise Wall1QuarantineBypassError(
                        f"V_INTAKE_CHIRAL_MISSING_REDACTED_PROJECTION:{cls_item.artifact_id}"
                    )
            else:
                uri = cls_item.claim_check_blob_uri.strip()
                if ".." in uri or not uri.startswith(sanitized_prefix):
                    raise Wall1QuarantineBypassError(
                        f"V_INTAKE_NON_SANITIZED_URI:{cls_item.artifact_id}"
                    )

    @staticmethod
    def assert_vision_allowlist(
        *,
        request: DemandVisionInspectionRequest,
        artifact_by_id: Mapping[str, AdmittedIntakeArtifactEnvelope],
    ) -> None:
        """Fail-closed strict 2-set allowlist before any `DemandVisionInspectionPort` invocation."""
        env = artifact_by_id.get(request.artifact_id)
        if env is None:
            raise Wall1QuarantineBypassError(
                f"VISION_UNREGISTERED_ARTIFACT:{request.artifact_id}"
            )
        cls_item = env.classification
        if cls_item.disposition not in ALLOWED_VISION_AIRLOCK_DISPOSITIONS:
            raise Wall1QuarantineBypassError(
                f"VISION_DISALLOWED_DISPOSITION:{request.artifact_id}:{cls_item.disposition.value}"
            )
        if cls_item.post_ocr_state not in ALLOWED_INTAKE_POST_OCR_STATES:
            raise Wall1QuarantineBypassError(
                f"VISION_UNVERIFIED_POST_OCR:{request.artifact_id}:{cls_item.post_ocr_state.value}"
            )

    async def coordinate_intake_dossier_async(
        self,
        *,
        tenant_id: TenantId,
        quote_case_uuid: UUID,
        revision_label: str,
        expected_v_intake: int,
        pinned_epoch_sha256: str,
        pinned_activation_seq: int,
        admitted_envelopes: tuple[AdmittedIntakeArtifactEnvelope, ...],
        vision_requests: tuple[DemandVisionInspectionRequest, ...] = (),
        pdf_annotation_batches: tuple[
            tuple[tuple[PdfAnnotationWitness, ...], tuple[PageTextSpanBBox, ...], bool],
            ...,
        ] = (),
        optical_policy: OpticalMetrologyPolicyProfile | None = None,
        raw_model_hints: tuple[str, ...] = (),
        legacy_specs: tuple[LegacyToModernTransducerSpec, ...] = (),
        retrieval_query_texts: tuple[str, ...] = (),
        market_channel_code: str | None = None,
        partner_profile_id: UUID | None = None,
        scope_tag_inputs: tuple[ScopeRoutingTagInput, ...] = (),
        scope_policy_override: PortfolioScopePolicy | None = None,
        deferred_rfi_tag_uuids: frozenset[UUID] = frozenset(),
        requirement_lines: tuple[NormalizedRequirementLine, ...] = (),
        functional_groups: tuple[FunctionalEngineeringGroup, ...] = (),
        line_operating_envelopes: Mapping[UUID, OperatingEnvironmentEnvelope] | None = None,
        line_hazardous_envelopes: Mapping[UUID, HazardousAreaEnvelope] | None = None,
        line_family_candidates: Mapping[UUID, str | None] | None = None,
        line_quantized_dims_mm: Mapping[UUID, tuple[tuple[str, Decimal], ...]] | None = None,
        physical_topology_disjoint: bool = False,
        deontic_partial_bid_permitted: bool = False,
        lot_pool_and_commercial_severable: bool = False,
    ) -> IntakeDossierCoordinationResult:
        """Executes read-only parallel extraction, routing, and quotienting, then commits `v_intake`."""
        if isinstance(expected_v_intake, bool) or not isinstance(expected_v_intake, int) or expected_v_intake < 0:
            raise ValueError("EXPECTED_V_INTAKE_MUST_BE_NON_NEGATIVE_INT")

        self.assert_intake_allowlist(tenant_id=tenant_id, envelopes=admitted_envelopes)
        artifact_by_id = {env.classification.artifact_id: env for env in admitted_envelopes}
        for v_req in vision_requests:
            if v_req.tenant_id != tenant_id.value:
                raise PermissionError(f"VISION_REQUEST_CROSS_TENANT:{v_req.artifact_id}")
            self.assert_vision_allowlist(request=v_req, artifact_by_id=artifact_by_id)

        artifact_classifications = tuple(env.classification for env in admitted_envelopes)

        async with asyncio.TaskGroup() as group:
            doc_task = group.create_task(
                self._doc_worker.extract_document_fragments(
                    tenant_id=tenant_id.value,
                    quote_case_uuid=quote_case_uuid,
                    artifacts=artifact_classifications,
                )
            )
            vision_cad_task = (
                group.create_task(
                    self._vision_cad_worker.extract_vision_and_cad_fragments(
                        tenant_id=tenant_id.value,
                        quote_case_uuid=quote_case_uuid,
                        artifacts=artifact_classifications,
                    )
                )
                if self._vision_cad_worker is not None
                else None
            )

        combined_fragments = doc_task.result() + (
            vision_cad_task.result() if vision_cad_task is not None else ()
        )
        sorted_fragments = tuple(
            sorted(
                combined_fragments,
                key=lambda frag: (
                    frag.source_doc_sha256,
                    frag.page_num,
                    frag.lexo_rank,
                    frag.fragment_id,
                ),
            )
        )

        extracted_layouts: list[ExtractedArtifactLayout] = []
        if self._packet_extractor is not None:
            for env in admitted_envelopes:
                cls_item = env.classification
                sanitized_uri = (
                    env.redacted_projection_blob_uri
                    if cls_item.disposition is AirlockDisposition.CHIRAL_TURNAROUND_SCHEDULE
                    and env.redacted_projection_blob_uri is not None
                    else cls_item.claim_check_blob_uri
                )
                art_uuid = UUID(cls_item.artifact_id)
                ref = PacketArtifactRef(
                    artifact_id=art_uuid,
                    quote_case_uuid=quote_case_uuid,
                    revision_label=revision_label,
                    original_filename=cls_item.original_filename,
                    media_type=env.media_type,
                    doc_sha256=cls_item.doc_sha256,
                    airlock_disposition=cls_item.disposition,
                    post_ocr_state=cls_item.post_ocr_state,
                    sanitized_blob_uri=sanitized_uri,
                )
                layout = await self._packet_extractor.extract_artifact_layout_async(
                    tenant_id=tenant_id,
                    artifact_ref=ref,
                    sanitized_blob_uri=sanitized_uri,
                    ocr_page_budget=env.ocr_page_budget,
                )
                extracted_layouts.append(layout)

        vision_results: list[DemandVisionInspectionResult] = []
        if self._vision_port is not None and vision_requests:
            for v_req in vision_requests:
                vision_results.append(await self._vision_port.inspect_visual_artifact(v_req))

        classified_annotations: list[ClassifiedPdfAnnotation] = []
        if pdf_annotation_batches and optical_policy is not None:
            for witnesses, page_spans, is_drg in pdf_annotation_batches:
                classified_annotations.extend(
                    classify_page_annotations(
                        witnesses,
                        page_text_spans=page_spans,
                        policy=optical_policy,
                        is_drawing_page=is_drg,
                    )
                )

        all_model_hints: list[str] = list(raw_model_hints)
        for v_res in vision_results:
            all_model_hints.extend(v_res.nameplate_serial_or_model_codes)

        normalized_hits: list[ModelStringNormalizationResult] = []
        if all_model_hints and self._cartridge_port is not None:
            families = self._cartridge_port.get_all_families()
            lattice = self._cartridge_port.get_lexical_lattice()
            for raw_code in all_model_hints:
                if not raw_code.strip():
                    continue
                normalized_hits.append(
                    normalize_model_string_tier0(
                        raw_model_code=raw_code,
                        families=families,
                        legacy_specs=legacy_specs,
                        family_synonyms=lattice.synonyms,
                        optical_policy=optical_policy,
                    )
                )

        retrieval_results: list[CatalogRetrievalResult] = []
        if self._retrieval_port is not None and retrieval_query_texts:
            first_model_hint = (
                normalized_hits[0].compact_normalized_code if normalized_hits else None
            )
            for q_text in retrieval_query_texts:
                if not q_text.strip():
                    continue
                retrieval_results.append(
                    await self._retrieval_port.retrieve_candidates(
                        CatalogRetrievalQuery(
                            tenant_id=tenant_id.value,
                            cartridge_epoch_sha=pinned_epoch_sha256,
                            pinned_activation_seq=pinned_activation_seq,
                            query_text=q_text.strip(),
                            raw_model_hint=first_model_hint,
                            market_channel_code=market_channel_code,
                            partner_profile_id=partner_profile_id,
                            top_k=5,
                        )
                    )
                )

        scope_decisions: list[ScopeRoutingDecision] = []
        tag_conservation_report: TagConservationReport | None = None
        if scope_tag_inputs:
            eff_scope_policy = scope_policy_override
            if eff_scope_policy is None and self._scope_policy_port is not None:
                eff_scope_policy = await self._scope_policy_port.load_portfolio_scope_policy(
                    tenant_id=tenant_id,
                    pinned_epoch_sha256=pinned_epoch_sha256,
                )
            if eff_scope_policy is None:
                raise RuntimeError("PORTFOLIO_SCOPE_POLICY_REQUIRED_FOR_TAG_ROUTING")

            for item in scope_tag_inputs:
                decision = PortfolioScopeRouter.route_line(
                    tenant_id=tenant_id,
                    quote_case_uuid=quote_case_uuid,
                    pinned_epoch_sha256=pinned_epoch_sha256,
                    tag_unit=item.decomposed_unit,
                    raw_tag_label=item.input_tag.raw_tag_label,
                    description_text=item.description_text,
                    policy=eff_scope_policy,
                    citation_span_ids=item.citation_span_ids,
                    airlock_disposition=item.airlock_disposition.value,
                    post_ocr_state=item.post_ocr_state.value,
                )
                scope_decisions.append(decision)

            unique_input_tags = tuple(
                {item.input_tag.tag_uuid: item.input_tag for item in scope_tag_inputs}.values()
            )
            leaf_units = tuple(item.decomposed_unit for item in scope_tag_inputs)
            tag_conservation_report = TagConservationVerifier.verify_conservation(
                input_tags=unique_input_tags,
                leaves=leaf_units,
                decisions=tuple(scope_decisions),
                deferred_rfi_tag_uuids=deferred_rfi_tag_uuids,
            )
            if self._scope_repo_port is not None:
                await self._scope_repo_port.save_scope_routing_decisions(
                    tenant_id=tenant_id,
                    quote_case_uuid=quote_case_uuid,
                    decisions=tuple(scope_decisions),
                )
                await self._scope_repo_port.save_tag_conservation_receipt(
                    tenant_id=tenant_id,
                    quote_case_uuid=quote_case_uuid,
                    report=tag_conservation_report,
                )

        quotient_plan: TwoTierQuotientPlan | None = None
        if requirement_lines:
            severability = TriOrganSeverabilityGuard.evaluate(
                physical_topology_disjoint=physical_topology_disjoint,
                deontic_partial_bid_permitted=deontic_partial_bid_permitted,
                lot_pool_and_commercial_severable=lot_pool_and_commercial_severable,
            )
            quotient_plan = FunctionalGroupingAndQuotientEngine.build_two_tier_quotient(
                lines=requirement_lines,
                groups=functional_groups,
                line_operating_envelopes=line_operating_envelopes,
                line_hazardous_envelopes=line_hazardous_envelopes,
                line_family_candidates=line_family_candidates,
                line_quantized_dims_mm=line_quantized_dims_mm,
                lot_severability=severability,
                include_scope_dispositions=frozenset({LineScopeDisposition.IN_HOUSE_CATALOG}),
            )

        committed_v_intake = await self._commit_port.commit_intake_dossier_async(
            tenant_id=tenant_id,
            quote_case_uuid=quote_case_uuid,
            revision_label=revision_label,
            expected_v_intake=expected_v_intake,
            fragments=sorted_fragments,
        )

        return IntakeDossierCoordinationResult(
            quote_case_uuid=quote_case_uuid,
            revision_label=revision_label,
            committed_v_intake=committed_v_intake,
            sorted_fragments=sorted_fragments,
            extracted_layouts=tuple(extracted_layouts),
            vision_results=tuple(vision_results),
            classified_annotations=tuple(classified_annotations),
            normalized_model_hits=tuple(normalized_hits),
            retrieval_results=tuple(retrieval_results),
            scope_decisions=tuple(scope_decisions),
            tag_conservation_report=tag_conservation_report,
            quotient_plan=quotient_plan,
        )


__all__: tuple[str, ...] = (
    "ALLOWED_INTAKE_AIRLOCK_DISPOSITIONS",
    "ALLOWED_INTAKE_POST_OCR_STATES",
    "ALLOWED_VISION_AIRLOCK_DISPOSITIONS",
    "AdmittedIntakeArtifactEnvelope",
    "IntakeDossierCoordinationResult",
    "IntakeDossierCoordinator",
    "ScopeRoutingTagInput",
)

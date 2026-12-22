"""Ring 3B Use Case: Sole `v_compliance` Writer & Deontic Precedence Mediator (`deontic_compliance_mediator.py`).

Pure Python 3.12 async orchestrator (`0` external SDKs, `0` adapter imports, `0` floats,
`0` `Any`, `0` persistence handles, `0` tenant/brand/country literals). Enforces:
- Strict 3-set buyer-demand positive allowlist (`ALLOWED_COMPLIANCE_AIRLOCK_DISPOSITIONS` &
  `ALLOWED_POST_OCR_STATES`), explicitly rejecting `ADMIT_SUBVENDOR_TECHNICAL_OFFER` and any
  quarantined or unverified artifacts via `Wall1QuarantineBypassError`
- Declarative `MissingFactPolicyProfile` & `ToxicInputGuardPolicyProfile` policy hydration
- Multiplicative Joint Wald zero-cost short-circuit when mandatory buyer facts are missing
- Correlated two-tier table optical quarantine (`evaluate_two_tier_table_quarantine`)
- Six-tier authority precedence & Tarjan UNSAT_CORE (`resolve_authority_precedence`),
  four-party EPC strictest-safety meet & dual-date certificate validity (`resolve_epc_strictest_safety_meet`,
  `evaluate_certificate_dual_date_validity`, `get_party_by_role`), chiral GTC partitioning
  (`partition_gtc_clauses`), 5-way portfolio scope routing & tag conservation (`PortfolioScopeRouter`,
  `TagConservationVerifier`), and two-tier quotient planning (`FunctionalGroupingAndQuotientEngine`,
  `TriOrganSeverabilityGuard`)
- Sole `v_compliance` persistence via `DeonticCompliancePersistencePort` & `CompliancePrecedenceRepositoryPort`,
  emitting clean `CommercialHandoffClausePointer` records for downstream `v_terms` ownership
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from src.core.contexts.intake_triage.aggregates import AirlockDisposition
from src.core.contexts.requirements_compliance.authority_precedence import (
    AuthorityClauseAssertion,
    AuthorityPrecedenceResolution,
    resolve_authority_precedence,
)
from src.core.contexts.requirements_compliance.chiral_gtc_partitioner import (
    GtcPartitionResult,
    RawGtcClauseInput,
    partition_gtc_clauses,
)
from src.core.contexts.requirements_compliance.deontic_compliance_guards import (
    CorrelatedTableOpticalReport,
    DeonticComplianceEvaluationResult,
    ExplicitTechnicalAssumptionRecord,
    IntrinsicSafetyBarrierDisposition,
    TableOpticalVerdict,
    ToxicInputAnomalyCard,
)
from src.core.contexts.requirements_compliance.epc_party_meet import (
    evaluate_certificate_dual_date_validity,
    get_party_by_role,
    resolve_epc_strictest_safety_meet,
)
from src.core.ports.driven.compliance_precedence_ports import (
    CompliancePrecedenceRepositoryPort,
    OemOriginAndCertificateReadPort,
)
from src.core.ports.driven.demand_semantic_lifter_port import (
    DemandSemanticLifterPort,
    LiftedSpecGroupBatchReceipt,
    SemanticComputeTier,
)
from src.core.ports.driven.deontic_compliance_ports import (
    ALLOWED_COMPLIANCE_AIRLOCK_DISPOSITIONS,
    ALLOWED_POST_OCR_STATES,
    AdmittedBuyerSpanBatch,
    AsyncSemanticSlotLifterPort,
    DeonticCompliancePersistencePort,
    DeonticCompliancePolicyRepositoryPort,
    LiftedRequirementSlotProposal,
)
from src.core.ports.driven.schedule_quotient_ports import (
    CrossEnquiryLineageQueryPort,
    ScheduleStructureExtractorPort,
)
from src.core.shared_kernel.compliance_precedence_contracts import (
    CasePartyGraph,
    CasePartyRole,
    CertificateMetadataProjection,
    CertificateSpeciesKind,
    CertificateValidityCheckResult,
    CommercialHandoffClausePointer,
    ConflictResolutionDecision,
    OemOriginProjection,
)
from src.core.shared_kernel.constitutional_walls import Wall1QuarantineBypassError
from src.core.shared_kernel.lyapunov_and_attention_contracts import FourZoneAttentionFrame
from src.core.shared_kernel.primitives import TenantId
from src.core.shared_kernel.schedule_quotient_models import (
    CrossEnquiryLineageRef,
    FunctionalEngineeringGroup,
    HazardousAreaEnvelope,
    NormalizedRequirementLine,
    OperatingEnvironmentEnvelope,
    TwoTierQuotientPlan,
    VerbalSalesAssertionReceipt,
)
from src.core.shared_kernel.scope_routing_models import (
    DecomposedTagUnit,
    InputTagIdentity,
    LineScopeDisposition,
    PortfolioScopePolicy,
    ScopeRoutingDecision,
    TagConservationReport,
)
from src.core.systems.portfolio_scope_router import (
    PortfolioScopeRouter,
    TagConservationVerifier,
)
from src.core.systems.schedule_quotient_engine import (
    FunctionalGroupingAndQuotientEngine,
    TriOrganSeverabilityGuard,
)
from src.core.systems.specification_compliance_engine import (
    ComplianceRegime,
    DeonticComplianceVerdict,
    DeonticModality,
    VerdictState,
    evaluate_two_tier_table_quarantine,
)


@dataclass(frozen=True, slots=True)
class EpcSafetyBoundInput:
    """Bounded numeric safety-meet inputs across the four-party EPC hierarchy."""

    attribute_key: str
    leaf_c2_bound: Decimal | None = None
    explicit_buyer_bound: Decimal | None = None
    end_user_bound: Decimal | None = None
    consultant_bound: Decimal | None = None
    channel_lens_bound: Decimal | None = None
    house_pref_bound: Decimal | None = None
    strictest_is_max: bool = True


@dataclass(frozen=True, slots=True)
class TableOpticalSampleInput:
    """Table cell basis-point confidences evaluated under two-tier correlated table quarantine."""

    table_id: str
    cell_confidences_bps: tuple[int, ...]


@dataclass(frozen=True, slots=True)
class CertificateRequirementInput:
    """Required certificate species and scheme evaluated against active Supply projections."""

    family_code: str
    required_species: CertificateSpeciesKind
    required_scheme_code: str | None = None


@dataclass(frozen=True, slots=True)
class DeonticComplianceMediationResult:
    """Complete immutable output committed to `v_compliance` plus handoff pointers for `v_terms`."""

    quote_case_uuid: UUID
    revision_label: str
    v_compliance: int
    evaluation_result: DeonticComplianceEvaluationResult
    lifted_proposals: tuple[LiftedRequirementSlotProposal, ...]
    lifter_batch_receipt: LiftedSpecGroupBatchReceipt | None
    precedence_resolution: AuthorityPrecedenceResolution
    epc_meet_resolutions: tuple[tuple[str, Decimal | None, str], ...]
    certificate_checks: tuple[CertificateValidityCheckResult, ...]
    oem_origin_projections: tuple[OemOriginProjection, ...]
    gtc_partition: GtcPartitionResult
    commercial_handoff_pointers: tuple[CommercialHandoffClausePointer, ...]
    extracted_lines: tuple[NormalizedRequirementLine, ...]
    resolved_lineage_refs: tuple[CrossEnquiryLineageRef, ...]
    verbal_assertions: tuple[VerbalSalesAssertionReceipt, ...]
    scope_decisions: tuple[ScopeRoutingDecision, ...]
    tag_conservation_report: TagConservationReport | None
    quotient_plan: TwoTierQuotientPlan | None


class DeonticComplianceMediator:
    """Sole `v_compliance` writer enforcing strict 3-set buyer-demand isolation & deontic precedence."""

    def __init__(
        self,
        *,
        policy_repository: DeonticCompliancePolicyRepositoryPort,
        persistence_port: DeonticCompliancePersistencePort,
        precedence_repository: CompliancePrecedenceRepositoryPort,
        slot_lifter_port: AsyncSemanticSlotLifterPort | None = None,
        demand_lifter_port: DemandSemanticLifterPort | None = None,
        schedule_extractor_port: ScheduleStructureExtractorPort | None = None,
        lineage_query_port: CrossEnquiryLineageQueryPort | None = None,
        oem_and_cert_read_port: OemOriginAndCertificateReadPort | None = None,
    ) -> None:
        self._policy_repo = policy_repository
        self._persistence = persistence_port
        self._precedence_repo = precedence_repository
        self._slot_lifter = slot_lifter_port
        self._demand_lifter = demand_lifter_port
        self._schedule_extractor = schedule_extractor_port
        self._lineage_query = lineage_query_port
        self._oem_cert_read = oem_and_cert_read_port

    @staticmethod
    def assert_strict_buyer_demand_allowlist(
        *,
        tenant_id: TenantId,
        batches: tuple[AdmittedBuyerSpanBatch, ...],
    ) -> None:
        """Fail-closed 3-set buyer-demand allowlist rejecting subvendor offers & quarantined bytes."""
        sanitized_prefix = f"blob://demand-rfq-sanitized/{str(tenant_id.value).lower()}/"
        for batch in batches:
            if batch.airlock_disposition is AirlockDisposition.ADMIT_SUBVENDOR_TECHNICAL_OFFER:
                raise Wall1QuarantineBypassError(
                    f"COMPLIANCE_SUBVENDOR_OFFER_FORBIDDEN:{batch.artifact_id}"
                )
            if batch.airlock_disposition not in ALLOWED_COMPLIANCE_AIRLOCK_DISPOSITIONS:
                raise Wall1QuarantineBypassError(
                    f"COMPLIANCE_UNADMITTED_DISPOSITION:{batch.artifact_id}:{batch.airlock_disposition.value}"
                )
            if batch.post_ocr_state not in ALLOWED_POST_OCR_STATES:
                raise Wall1QuarantineBypassError(
                    f"COMPLIANCE_UNVERIFIED_POST_OCR:{batch.artifact_id}:{batch.post_ocr_state.value}"
                )
            uri = batch.sanitized_blob_uri.strip()
            if ".." in uri or not uri.startswith(sanitized_prefix):
                raise Wall1QuarantineBypassError(
                    f"COMPLIANCE_NON_SANITIZED_URI:{batch.artifact_id}"
                )

    async def mediate_deontic_compliance_async(
        self,
        *,
        tenant_id: TenantId,
        quote_case_uuid: UUID,
        revision_label: str,
        v_intake_basis: int,
        v_compliance: int,
        pinned_epoch_sha256: str,
        admitted_batches: tuple[AdmittedBuyerSpanBatch, ...],
        evaluated_at_utc: datetime,
        evaluation_date_utc: date,
        quote_valid_until_date: date,
        mandatory_buyer_params_missing: bool = False,
        attention_frame: FourZoneAttentionFrame | None = None,
        compute_tier: SemanticComputeTier = SemanticComputeTier.TIER_A_DETERMINISTIC_SYMBOLIC,
        tranche_lease_id: UUID | None = None,
        table_optical_samples: tuple[TableOpticalSampleInput, ...] = (),
        clause_assertions: tuple[AuthorityClauseAssertion, ...] = (),
        prior_conflict_resolutions: tuple[ConflictResolutionDecision, ...] = (),
        party_graph: CasePartyGraph | None = None,
        epc_safety_bounds: tuple[EpcSafetyBoundInput, ...] = (),
        certificate_requirements: tuple[CertificateRequirementInput, ...] = (),
        oem_lookup_build_id: UUID | None = None,
        oem_lookup_family_codes: tuple[str, ...] = (),
        raw_gtc_clauses: tuple[RawGtcClauseInput, ...] = (),
        scope_policy: PortfolioScopePolicy | None = None,
        input_tags: tuple[InputTagIdentity, ...] = (),
        decomposed_units: tuple[DecomposedTagUnit, ...] = (),
        tag_descriptions_by_uuid: Mapping[UUID, str] | None = None,
        functional_groups: tuple[FunctionalEngineeringGroup, ...] = (),
        line_operating_envelopes: Mapping[UUID, OperatingEnvironmentEnvelope] | None = None,
        line_hazardous_envelopes: Mapping[UUID, HazardousAreaEnvelope] | None = None,
        physical_topology_disjoint: bool = False,
        deontic_partial_bid_permitted: bool = False,
        lot_pool_and_commercial_severable: bool = False,
        ex_barrier_dispositions: tuple[tuple[str, IntrinsicSafetyBarrierDisposition], ...] = (),
        assumptions: tuple[ExplicitTechnicalAssumptionRecord, ...] = (),
    ) -> DeonticComplianceMediationResult:
        """Evaluates compliance guards, precedence, party meet, GTC partition & commits `v_compliance`."""
        self.assert_strict_buyer_demand_allowlist(tenant_id=tenant_id, batches=admitted_batches)

        _missing_fact_policy = await self._policy_repo.load_missing_fact_policy(
            tenant_id=tenant_id.value,
            pinned_epoch_sha256=pinned_epoch_sha256,
        )
        toxic_guard_policy = await self._policy_repo.load_toxic_input_guard_policy(
            tenant_id=tenant_id.value,
            pinned_epoch_sha256=pinned_epoch_sha256,
        )

        # 1. Two-tier correlated table optical quarantine
        table_reports: list[CorrelatedTableOpticalReport] = []
        for sample in table_optical_samples:
            verdict_str, low_cnt, mean_bps = evaluate_two_tier_table_quarantine(
                table_id=sample.table_id,
                cell_confidences_bps=sample.cell_confidences_bps,
            )
            table_reports.append(
                CorrelatedTableOpticalReport(
                    table_id=sample.table_id,
                    cell_count=len(sample.cell_confidences_bps),
                    low_conf_cell_count=low_cnt,
                    mean_confidence_bps=mean_bps,
                    verdict=TableOpticalVerdict(verdict_str),
                )
            )

        # 2. Multiplicative Joint Wald Rs. 0 short-circuit vs semantic slot lifting
        lifted_proposals: list[LiftedRequirementSlotProposal] = []
        anomalies: list[ToxicInputAnomalyCard] = []
        lifter_batch_receipt: LiftedSpecGroupBatchReceipt | None = None
        wald_short_circuit_triggered = bool(mandatory_buyer_params_missing)

        if not wald_short_circuit_triggered:
            if self._slot_lifter is not None and admitted_batches:
                props, lifted_anoms = await self._slot_lifter.lift_admitted_buyer_spans(
                    tenant_id=tenant_id.value,
                    quote_case_uuid=quote_case_uuid,
                    pinned_epoch_sha256=pinned_epoch_sha256,
                    batches=admitted_batches,
                    guard_policy=toxic_guard_policy,
                )
                lifted_proposals.extend(props)
                anomalies.extend(lifted_anoms)
            if self._demand_lifter is not None and attention_frame is not None:
                lifter_batch_receipt = await self._demand_lifter.lift_ambiguous_spec_groups_async(
                    tenant_id=tenant_id,
                    attention_frame_zones=attention_frame,
                    compute_tier=compute_tier,
                    tranche_lease_id=tranche_lease_id or uuid4(),
                )
                if lifter_batch_receipt.wald_short_circuit_halted:
                    wald_short_circuit_triggered = True
                else:
                    lifted_proposals.extend(lifter_batch_receipt.proposals)

        # 3. Schedule structure extraction + cross-enquiry lineage resolution
        extracted_lines: list[NormalizedRequirementLine] = []
        raw_lineage_refs: list[CrossEnquiryLineageRef] = []
        verbal_assertions: list[VerbalSalesAssertionReceipt] = []
        if self._schedule_extractor is not None:
            for batch in admitted_batches:
                lines_b, refs_b, verbals_b = await self._schedule_extractor.extract_schedule_structures_async(
                    tenant_id=tenant_id,
                    quote_case_uuid=quote_case_uuid,
                    revision_label=revision_label,
                    airlock_disposition=batch.airlock_disposition,
                    post_ocr_state=batch.post_ocr_state,
                    sanitized_blob_uri=batch.sanitized_blob_uri,
                    pinned_epoch_sha256=pinned_epoch_sha256,
                )
                extracted_lines.extend(lines_b)
                raw_lineage_refs.extend(refs_b)
                verbal_assertions.extend(verbals_b)

        resolved_lineage_refs: list[CrossEnquiryLineageRef] = []
        if self._lineage_query is not None:
            for ref in raw_lineage_refs:
                resolved = await self._lineage_query.resolve_prior_enquiry_snapshot_async(
                    tenant_id=tenant_id,
                    partner_profile_id=ref.partner_profile_id,
                    prior_enquiry_ref=ref.prior_enquiry_ref,
                    prior_revision_tag=ref.prior_revision_tag,
                )
                resolved_lineage_refs.append(resolved if resolved is not None else ref)
        else:
            resolved_lineage_refs.extend(raw_lineage_refs)

        # 4. Six-tier authority precedence & Tarjan UNSAT_CORE
        precedence_resolution = resolve_authority_precedence(
            assertions=clause_assertions,
            prior_resolutions=prior_conflict_resolutions,
            evaluated_at_utc=evaluated_at_utc,
        )

        # 5. Four-party EPC strictest-safety meet & dual-date certificate validity
        if party_graph is not None:
            await self._precedence_repo.upsert_case_party_graph(
                tenant_id=tenant_id.value,
                graph=party_graph,
            )
            _ordering_party = get_party_by_role(party_graph, CasePartyRole.ORDERING_BILL_TO)

        epc_meet_resolutions: list[tuple[str, Decimal | None, str]] = []
        for bound_inp in epc_safety_bounds:
            val, origin_label = resolve_epc_strictest_safety_meet(
                leaf_c2_bound=bound_inp.leaf_c2_bound,
                explicit_buyer_bound=bound_inp.explicit_buyer_bound,
                end_user_bound=bound_inp.end_user_bound,
                consultant_bound=bound_inp.consultant_bound,
                channel_lens_bound=bound_inp.channel_lens_bound,
                house_pref_bound=bound_inp.house_pref_bound,
                strictest_is_max=bound_inp.strictest_is_max,
            )
            epc_meet_resolutions.append((bound_inp.attribute_key, val, origin_label))

        oem_projections: list[OemOriginProjection] = []
        certificate_checks: list[CertificateValidityCheckResult] = []
        if self._oem_cert_read is not None:
            if oem_lookup_build_id is not None:
                for fam_code in oem_lookup_family_codes:
                    oem_projections.extend(
                        await self._oem_cert_read.get_oem_origin_projections(
                            tenant_id=tenant_id.value,
                            build_id=oem_lookup_build_id,
                            family_code=fam_code,
                        )
                    )
            for cert_req in certificate_requirements:
                active_certs: tuple[CertificateMetadataProjection, ...] = (
                    await self._oem_cert_read.list_active_certificates(
                        tenant_id=tenant_id.value,
                        family_code=cert_req.family_code,
                        certificate_species=cert_req.required_species,
                    )
                )
                matched_cert = next(
                    (
                        c
                        for c in active_certs
                        if cert_req.required_scheme_code is None
                        or (c.scheme_code or "").strip().upper()
                        == cert_req.required_scheme_code.strip().upper()
                    ),
                    active_certs[0] if active_certs else None,
                )
                certificate_checks.append(
                    evaluate_certificate_dual_date_validity(
                        cert=matched_cert,
                        required_species=cert_req.required_species,
                        required_scheme_code=cert_req.required_scheme_code,
                        evaluation_date_utc=evaluation_date_utc,
                        quote_valid_until_date=quote_valid_until_date,
                    )
                )

        # 6. Chiral GTC partitioning (emits CommercialHandoffClausePointer for v_terms owner)
        gtc_partition = partition_gtc_clauses(raw_gtc_clauses)

        # 7. Portfolio scope routing, 100% tag conservation & two-tier quotient compaction
        scope_decisions: list[ScopeRoutingDecision] = []
        tag_conservation_report: TagConservationReport | None = None
        if scope_policy is not None and input_tags and decomposed_units:
            tag_by_uuid = {t.tag_uuid: t for t in input_tags}
            desc_map = tag_descriptions_by_uuid or {}
            for unit in decomposed_units:
                parent_tag = tag_by_uuid.get(unit.source_tag_uuid)
                raw_label = parent_tag.raw_tag_label if parent_tag is not None else str(unit.source_tag_uuid)
                scope_decisions.append(
                    PortfolioScopeRouter.route_line(
                        tenant_id=tenant_id,
                        quote_case_uuid=quote_case_uuid,
                        pinned_epoch_sha256=pinned_epoch_sha256,
                        tag_unit=unit,
                        raw_tag_label=raw_label,
                        description_text=desc_map.get(unit.source_tag_uuid, ""),
                        policy=scope_policy,
                        citation_span_ids=(),
                    )
                )
            tag_conservation_report = TagConservationVerifier.verify_conservation(
                input_tags=input_tags,
                leaves=decomposed_units,
                decisions=tuple(scope_decisions),
            )

        quotient_plan: TwoTierQuotientPlan | None = None
        if extracted_lines:
            severability = TriOrganSeverabilityGuard.evaluate(
                physical_topology_disjoint=physical_topology_disjoint,
                deontic_partial_bid_permitted=deontic_partial_bid_permitted,
                lot_pool_and_commercial_severable=lot_pool_and_commercial_severable,
            )
            quotient_plan = FunctionalGroupingAndQuotientEngine.build_two_tier_quotient(
                lines=tuple(extracted_lines),
                groups=functional_groups,
                line_operating_envelopes=line_operating_envelopes,
                line_hazardous_envelopes=line_hazardous_envelopes,
                lot_severability=severability,
                include_scope_dispositions=frozenset({LineScopeDisposition.IN_HOUSE_CATALOG}),
            )

        # 8. Assemble DeonticComplianceVerdicts & persist sole v_compliance ownership
        verdicts: list[DeonticComplianceVerdict] = []
        for idx, card in enumerate(precedence_resolution.conflict_cards, start=1):
            verdicts.append(
                DeonticComplianceVerdict(
                    verdict_id=f"VRD-CONFLICT-{idx:03d}",
                    clause_domain=card.attribute_key,
                    deontic_modality=DeonticModality.SHALL,
                    authority_stratum=f"T{int(card.authority_tier)}",
                    compliance_regime=ComplianceRegime.REGIME_III,
                    verdict_state=VerdictState.CONFLICT_DETECTED,
                    summary_text=f"Same-tier precedence conflict on {card.attribute_key}",
                    source_span_ids=card.unsat_core_clause_refs,
                    counterexample_detail=card.recommended_strictest_meet_summary,
                )
            )
        for idx, rep in enumerate(table_reports, start=1):
            if rep.verdict is TableOpticalVerdict.RED_CORRELATED_SCAN_REJECT:
                verdicts.append(
                    DeonticComplianceVerdict(
                        verdict_id=f"VRD-OPTICAL-{idx:03d}",
                        clause_domain="OPTICAL_TABLE_QUALITY",
                        deontic_modality=DeonticModality.SHALL,
                        authority_stratum="T2",
                        compliance_regime=ComplianceRegime.REGIME_III,
                        verdict_state=VerdictState.ABSTAINED_MISSING_DATA,
                        summary_text=f"Correlated low-confidence scan rejected on table {rep.table_id}",
                        source_span_ids=(rep.table_id,),
                    )
                )

        has_red_table = any(
            rep.verdict is TableOpticalVerdict.RED_CORRELATED_SCAN_REJECT for rep in table_reports
        )
        has_blocking_anomaly = any(card.blocks_solver for card in anomalies)
        requires_assist = (
            precedence_resolution.has_unresolved_conflicts
            or has_blocking_anomaly
            or has_red_table
            or len(gtc_partition.ambiguous_review_clause_refs) > 0
        )
        requires_rfi = wald_short_circuit_triggered or has_red_table

        evaluation_result = DeonticComplianceEvaluationResult(
            v_intake_basis=v_intake_basis,
            table_reports=tuple(table_reports),
            verdicts=tuple(verdicts),
            assumptions=assumptions,
            anomalies=tuple(anomalies),
            ex_barrier_dispositions=ex_barrier_dispositions,
            wald_short_circuit_triggered=wald_short_circuit_triggered,
            requires_engineer_assist=requires_assist,
            requires_buyer_rfi=requires_rfi,
        )

        if precedence_resolution.supersession_receipts:
            await self._precedence_repo.append_supersession_receipts(
                tenant_id=tenant_id.value,
                quote_case_uuid=quote_case_uuid,
                revision_label=revision_label,
                receipts=precedence_resolution.supersession_receipts,
            )
        if precedence_resolution.conflict_cards:
            await self._precedence_repo.record_conflict_cards(
                tenant_id=tenant_id.value,
                quote_case_uuid=quote_case_uuid,
                revision_label=revision_label,
                cards=precedence_resolution.conflict_cards,
            )

        await self._persistence.persist_compliance_evaluation(
            tenant_id=tenant_id.value,
            quote_case_uuid=quote_case_uuid,
            revision_label=revision_label,
            v_compliance=v_compliance,
            result=evaluation_result,
        )

        return DeonticComplianceMediationResult(
            quote_case_uuid=quote_case_uuid,
            revision_label=revision_label,
            v_compliance=v_compliance,
            evaluation_result=evaluation_result,
            lifted_proposals=tuple(lifted_proposals),
            lifter_batch_receipt=lifter_batch_receipt,
            precedence_resolution=precedence_resolution,
            epc_meet_resolutions=tuple(epc_meet_resolutions),
            certificate_checks=tuple(certificate_checks),
            oem_origin_projections=tuple(oem_projections),
            gtc_partition=gtc_partition,
            commercial_handoff_pointers=gtc_partition.commercial_handoff_pointers,
            extracted_lines=tuple(extracted_lines),
            resolved_lineage_refs=tuple(resolved_lineage_refs),
            verbal_assertions=tuple(verbal_assertions),
            scope_decisions=tuple(scope_decisions),
            tag_conservation_report=tag_conservation_report,
            quotient_plan=quotient_plan,
        )


__all__: tuple[str, ...] = (
    "CertificateRequirementInput",
    "DeonticComplianceMediationResult",
    "DeonticComplianceMediator",
    "EpcSafetyBoundInput",
    "TableOpticalSampleInput",
)

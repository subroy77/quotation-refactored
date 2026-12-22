"""JSON Serialization & Reconstruction Helpers for Supply Compiler Domain Bundles (`CA-09.3`).

Coordinates (`RULE-03`):
- [Row 1: System of Record x Col 1: Pure Dataclass <-> PG16 JSONB Codec]
- Is It a Sidecar?: NO (`0` external SDKs; keeps `pg_supply_compiler_repository.py` modular `<= 800`L).
"""

from __future__ import annotations

from decimal import Decimal
import json
from collections.abc import Mapping

from src.core.contexts.catalog_stewardship.ontology_and_morphology.morphology_ast import (
    CompiledFamilyMorphologyAst,
    CorpusMorphologyArchetype,
    DiscreteCatalogSkuAst,
    EtoQuestionnaireFieldAst,
    GateG2BijectiveProofReport,
    GateG2SampleWitness,
    MorphologySlotAst,
    MorphologySlotOptionAst,
)
from src.core.contexts.catalog_stewardship.ontology_and_morphology.oem_tuple_matrix import (
    BarrierCouplingDisposition,
    CompiledOemOperatingTuple,
    OemBarrierCouplingSpec,
    OemPressureBasisKind,
)
from src.core.contexts.catalog_stewardship.ontology_and_morphology.semilattice_reducer import (
    AuthorityDomainKey,
    ConflictCode,
    ConflictSeverity,
    ConflictTicketStatus,
    ReconciliationConflictTicket,
    SliceDomainClaim,
    SpatialProvenanceRef,
)
from src.core.contexts.catalog_stewardship.ingestion.corpus_triage_policy import MarketScopeTag
from src.core.ports.driven.slice_extractor_ports import (
    ExtractedDependencyEdgeSpec,
    ExtractedSliceDomainBundle,
)


def as_json_dict(val: object) -> dict[str, object]:
    if val is None:
        return {}
    if isinstance(val, str):
        return dict(json.loads(val)) if val.strip() else {}
    if isinstance(val, Mapping):
        return dict(val)
    return {}


def as_json_list(val: object) -> list[object]:
    if val is None:
        return []
    if isinstance(val, str):
        return list(json.loads(val)) if val.strip() else []
    if isinstance(val, (list, tuple)):
        return list(val)
    return []


def provenance_from_dict(raw: Mapping[str, object] | None) -> SpatialProvenanceRef | None:
    if not raw:
        return None
    b_raw = dict(raw.get("bbox_bps") or {})
    bbox = (
        int(b_raw.get("x0_bps", 0)),
        int(b_raw.get("y0_bps", 0)),
        int(b_raw.get("x1_bps", 10000)),
        int(b_raw.get("y1_bps", 10000)),
    )
    return SpatialProvenanceRef(
        artifact_id=str(raw["artifact_id"]) if raw.get("artifact_id") else None,
        filename=str(raw.get("filename", "")),
        page_number=max(1, int(raw.get("page_number", 1))),
        anchor_id=str(raw["anchor_id"]) if raw.get("anchor_id") else None,
        bbox_bps=bbox,
        premise_sha256=str(raw.get("premise_sha256", "")),
    )


def slot_ast_from_dict(raw: Mapping[str, object]) -> MorphologySlotAst:
    opts = tuple(
        MorphologySlotOptionAst(
            code_token=str(o["code_token"]),
            display_label=str(o["display_label"]),
            provenance=provenance_from_dict(o.get("provenance")),
        )
        for o in (raw.get("options") or ())
    )
    tails = {
        str(k): tuple(slot_ast_from_dict(s) for s in v)
        for k, v in dict(raw.get("branch_tail_slots") or {}).items()
    }
    return MorphologySlotAst(
        slot_id=str(raw["slot_id"]),
        lexorank_order=str(raw["lexorank_order"]),
        slot_label=str(raw["slot_label"]),
        options=opts,
        is_branch_discriminator=bool(raw.get("is_branch_discriminator", False)),
        branch_tail_slots=tails,
    )


def morphology_ast_from_dict(raw: Mapping[str, object]) -> CompiledFamilyMorphologyAst:
    return CompiledFamilyMorphologyAst(
        family_code=str(raw["family_code"]),
        variant_partition_key=str(raw.get("variant_partition_key", "ROOT")),
        display_title=str(raw["display_title"]),
        authority_tier=str(raw["authority_tier"]),
        morphology_archetype=CorpusMorphologyArchetype(str(raw["morphology_archetype"])),
        printed_prefix_token=str(raw["printed_prefix_token"]),
        slot_delimiter=str(raw.get("slot_delimiter", "-")),
        coupled_join_operator=str(raw.get("coupled_join_operator", " X ")),
        use_common_host_slots=bool(raw.get("use_common_host_slots", False)),
        fallback_text_synth_enabled=bool(raw.get("fallback_text_synth_enabled", False)),
        slots=tuple(slot_ast_from_dict(s) for s in (raw.get("slots") or ())),
        peer_family_code=str(raw["peer_family_code"]) if raw.get("peer_family_code") else None,
        peer_prefix_token=str(raw["peer_prefix_token"]) if raw.get("peer_prefix_token") else None,
        peer_slots=tuple(slot_ast_from_dict(s) for s in (raw.get("peer_slots") or ())),
        discrete_skus=tuple(
            DiscreteCatalogSkuAst(
                sku_code=str(k["sku_code"]),
                description=str(k["description"]),
                attributes={str(ak): str(av) for ak, av in dict(k.get("attributes") or {}).items()},
                provenance=provenance_from_dict(k.get("provenance")),
            )
            for k in (raw.get("discrete_skus") or ())
        ),
        eto_fields=tuple(
            EtoQuestionnaireFieldAst(
                field_id=str(f["field_id"]),
                question_label=str(f["question_label"]),
                allowed_values=tuple(str(v) for v in (f.get("allowed_values") or ())),
                mandatory=bool(f.get("mandatory", True)),
            )
            for f in (raw.get("eto_fields") or ())
        ),
        primary_provenance=provenance_from_dict(raw.get("primary_provenance")),
    )


def oem_tuple_from_dict(raw: Mapping[str, object]) -> CompiledOemOperatingTuple:
    return CompiledOemOperatingTuple(
        oem_row_id=str(raw["oem_row_id"]),
        family_code=str(raw["family_code"]),
        variant_partition_key=str(raw.get("variant_partition_key", "ROOT")),
        oem_brand_name=str(raw["oem_brand_name"]),
        oem_model_code=str(raw["oem_model_code"]),
        instrument_principle=str(raw["instrument_principle"]),
        pressure_basis_kind=OemPressureBasisKind(str(raw["pressure_basis_kind"])),
        p_min_bar_g=Decimal(str(raw["p_min_bar_g"])),
        p_max_bar_g=Decimal(str(raw["p_max_bar_g"])),
        t_min_c=Decimal(str(raw["t_min_c"])),
        t_max_c=Decimal(str(raw["t_max_c"])),
        sg_min=Decimal(str(raw["sg_min"])) if raw.get("sg_min") is not None else None,
        sg_max=Decimal(str(raw["sg_max"])) if raw.get("sg_max") is not None else None,
        ingress_protection=str(raw["ingress_protection"]) if raw.get("ingress_protection") else None,
        ex_temperature_class=str(raw["ex_temperature_class"]) if raw.get("ex_temperature_class") else None,
        tuple_attributes=dict(raw.get("tuple_attributes") or {}),
        barrier_couplings=tuple(
            OemBarrierCouplingSpec(
                companion_device_code=str(b["companion_device_code"]),
                companion_display_name=str(b["companion_display_name"]),
                coupling_disposition=BarrierCouplingDisposition(str(b["coupling_disposition"])),
                safety_rationale=str(b["safety_rationale"]),
                trigger_condition_expr=str(b.get("trigger_condition_expr", "ALWAYS")),
                provenance=provenance_from_dict(b.get("provenance")),
            )
            for b in (raw.get("barrier_couplings") or ())
        ),
        provenance=provenance_from_dict(raw.get("provenance")),
    )


def claim_from_dict(raw: Mapping[str, object]) -> SliceDomainClaim:
    ms_raw = str(raw.get("market_scope", MarketScopeTag.GLOBAL_ALL.value))
    ms = (
        MarketScopeTag(ms_raw)
        if ms_raw in MarketScopeTag._value2member_map_
        else MarketScopeTag.GLOBAL_ALL
    )
    return SliceDomainClaim(
        slice_id=str(raw["slice_id"]),
        artifact_id=str(raw["artifact_id"]),
        extraction_gen=int(raw["extraction_gen"]),
        c_tier=str(raw["c_tier"]),
        slice_role=str(raw["slice_role"]),
        market_scope=ms,
        edition_rank=int(raw.get("edition_rank", 1)),
        authority_domain=AuthorityDomainKey(str(raw["authority_domain"])),
        field_key=str(raw["field_key"]),
        claim_value=raw.get("claim_value"),
        numeric_ceiling=(
            Decimal(str(raw["numeric_ceiling"])) if raw.get("numeric_ceiling") is not None else None
        ),
        numeric_floor=(
            Decimal(str(raw["numeric_floor"])) if raw.get("numeric_floor") is not None else None
        ),
        mutates_host_slot=bool(raw.get("mutates_host_slot", False)),
        active_domains_mask=tuple(str(x) for x in (raw.get("active_domains_mask") or ())),
        provenance=provenance_from_dict(raw.get("provenance")),
    )


def bundle_from_storage_dict(raw: Mapping[str, object]) -> ExtractedSliceDomainBundle:
    m_raw = raw.get("morphology_ast")
    return ExtractedSliceDomainBundle(
        consumer_group=str(raw["consumer_group"]),
        target_family_code=str(raw["target_family_code"]),
        variant_partition_key=str(raw.get("variant_partition_key", "ROOT")),
        claims=tuple(claim_from_dict(c) for c in (raw.get("claims") or ())),
        morphology_ast=morphology_ast_from_dict(m_raw) if isinstance(m_raw, Mapping) else None,
        oem_tuples=tuple(oem_tuple_from_dict(r) for r in (raw.get("oem_tuples") or ())),
        dependency_edges=tuple(
            ExtractedDependencyEdgeSpec(
                from_family_code=str(e["from_family_code"]),
                to_family_code=str(e["to_family_code"]),
                dependency_kind=str(e["dependency_kind"]),
                rationale=str(e.get("rationale", "")),
            )
            for e in (raw.get("dependency_edges") or ())
        ),
        primary_provenance=provenance_from_dict(raw.get("primary_provenance")),
        drg_predicates=tuple(dict(d) for d in (raw.get("drg_predicates") or ())),
        escape_clauses=tuple(dict(e) for e in (raw.get("escape_clauses") or ())),
        cad_geometry_specs=tuple(dict(g) for g in (raw.get("cad_geometry_specs") or ())),
    )


def gate_g2_from_columns(
    *,
    family_code: str,
    archetype_str: str,
    passed: bool,
    total_samples: int,
    passed_samples: int,
    samples_raw: list[object],
) -> GateG2BijectiveProofReport:
    return GateG2BijectiveProofReport(
        family_code=family_code,
        morphology_archetype=CorpusMorphologyArchetype(archetype_str),
        total_samples=total_samples,
        passed_samples=passed_samples,
        passed=passed,
        samples=tuple(
            GateG2SampleWitness(
                sample_index=int(s["sample_index"]),
                source_assignment=dict(s.get("source_assignment") or {}),
                encoded_representation=str(s.get("encoded_representation", "")),
                parsed_assignment=dict(s.get("parsed_assignment") or {}),
                matched=bool(s.get("matched", False)),
            )
            for s in samples_raw
            if isinstance(s, Mapping)
        ),
    )


def conflict_ticket_from_row(row: tuple[object, ...]) -> ReconciliationConflictTicket:
    return ReconciliationConflictTicket(
        ticket_id=str(row[0]),
        family_code=str(row[1]),
        variant_partition_key=str(row[2]),
        authority_domain=AuthorityDomainKey(str(row[3])),
        field_key=str(row[4]),
        conflict_code=ConflictCode(str(row[5])),
        severity=ConflictSeverity(str(row[6])),
        status=ConflictTicketStatus(str(row[7])),
        conservative_floor_value=json.loads(row[8]) if isinstance(row[8], str) else row[8],
        competing_claims=tuple(as_json_list(row[9])),
        resolved_by_oid=str(row[10]) if row[10] else None,
        resolved_pin_id=str(row[11]) if row[11] else None,
        resolution_note=str(row[12]) if row[12] else None,
    )

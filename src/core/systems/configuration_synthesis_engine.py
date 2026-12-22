"""Ring 1 Stateless Technical Configuration Synthesis & CEGAR Engine (`configuration_synthesis_engine.py`).

Enforces 100% clean-room & zero-hardcode discipline:
- Zero external SDK imports, zero upward imports into `contexts` or `ports`, zero tenant nouns, zero floats.
- `PrunedDualGraphSlice` & `LiftedClusterProposal`: Pure synthesis input value objects with exact `Decimal` scores.
- `PrefixInvariantAttentionFrame`: 4-Zone prompt-cache frame parameterized by `CognitiveAttentionPolicy`.
- `SchedulePreservingCompactor`: Compacts line/tag requirements into `SC-m > SC-m.p` schedule rows with `LexoRank` keys.
- `HermeticCegarSynthesizer`: Resolves slots via `SlotSemanticRole`, heals counterexamples along Stratified
  Edge-Weakening Semiring (`SemiringPathResolver`), and records `synonym_translation_trace` + `edge_relaxation_trace`.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from contextvars import ContextVar
from dataclasses import dataclass, field, replace
from decimal import Decimal
import hashlib
import json
import re

from src.core.shared_kernel.supply.cegar_safety_guards import (
    CegarHardVetoEscapeGuardInput,
    DeclarativeModifierRule,
    has_blocking_cegar_hard_veto,
)
from src.core.shared_kernel.lyapunov_and_attention_contracts import (
    FORBIDDEN_ZONE_THREE_AND_HANDLE_KEYS,
    FourZoneAttentionFrame as FourZoneAttentionFrame,
    ZONE_1_MAX_TOKENS,
    ZONE_2_MAX_TOKENS,
    ZONE_2_PER_SUBGROUP_MAX_TOKENS,
    ZONE_3_MAX_TOKENS,
    ZONE_4_MAX_TOKENS,
)
from src.core.shared_kernel.primitives import (
    EdgeRelaxationStep,
    EdgeRigidity,
    LexoRank,
    SlotEpistemicModality,
    SlotSemanticRole,
    TrafficLightAttention,
)
from src.core.systems.catalog_ontology_engine import (
    CatalogAuthorityTier,
    DirectedOntologyEdge,
    EngineeringPreferenceOrder,
    FamilyOntologySchema,
    FluidMaterialCompatibilityRule,
    GrammarMorphology,
    GrammarSlotNode,
    SemiringPathResolver,
    SlotKind,
    SlotOptionSpec,
    StructuralSplitAction,
)
from src.core.systems.cross_pdf_grafting import (
    CrossSliceJoinEdge,
    CrossSliceLinkMode,
    CrossSliceLinkStatus,
    ZoneAndWettedEvaluationDirective,
    format_and_verify_composite_graft_roundtrip,
)
from src.core.systems.decision_table_engine import DeclarativeDecisionTableAST
from src.core.systems.open_world_escape_drg import (
    EscapeRuleMetadata,
    evaluate_open_world_consult_factory_drg,
)
from src.core.systems.skill_playbook_engine import estimate_deterministic_subword_tokens
from src.core.systems.specification_compliance_engine import (
    CounterexampleKind,
    CoupledPhysicsConeEvaluator,
    EpistemicSlotValue,
    NegativeConstraintTombstone,
    SchedulePreservingSpecCluster,
    SideACoupledPhysicsSolver,
    TagScheduleSubRow,
)


@dataclass(frozen=True, slots=True)
class PrunedDualGraphSlice:
    """Pruned Dual-Graph + Hybrid Vector/BM25 RRF neighborhood mounted into Zone 2 (`0` floats)."""

    cartridge_epoch_id: str
    candidate_families: tuple[FamilyOntologySchema, ...]
    grafted_subgrammars: dict[str, tuple[GrammarSlotNode, ...]]
    directed_edges: tuple[DirectedOntologyEdge, ...]
    fluid_compat_rules: tuple[FluidMaterialCompatibilityRule, ...]
    provenance_chunks: tuple[dict[str, object], ...]
    rrf_scores: dict[str, Decimal] = field(default_factory=dict)
    synonym_translation_traces: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if self.rrf_scores:
            coerced = {
                str(k): (v if isinstance(v, Decimal) else Decimal(str(v)))
                for k, v in self.rrf_scores.items()
            }
            object.__setattr__(self, "rrf_scores", coerced)


@dataclass(frozen=True, slots=True)
class LiftedClusterProposal:
    """Untrusted semantic lift output before symbolic cone verification (`Ring 1` synthesis input)."""

    cluster_id: str
    family_id: str
    proposed_slot_tokens: dict[str, str]
    explicit_buyer_slots: tuple[str, ...]
    abstained_specify_slots: tuple[str, ...]
    open_world_o_descriptions: dict[str, str]
    fluid_name: str
    operating_temp_c: Decimal | None
    operating_pressure_bar: Decimal | None
    fluid_sg: Decimal | None
    requires_hazardous_exd: bool
    coupled_peer_family_id: str | None = None
    coupled_peer_slot_tokens: dict[str, str] | None = None
    explicit_model_code: str | None = None
    synonym_translation_trace: tuple[str, ...] = ()
    edge_relaxation_trace: tuple[EdgeRelaxationStep, ...] = ()
    continuous_dims_mm: dict[str, Decimal] = field(default_factory=dict)
    tag_numbers: tuple[str, ...] = ()
    total_quantity: int = 1


@dataclass(frozen=True, slots=True)
class CognitiveAttentionPolicy:
    """Declarative cartridge-injected policy governing attention frames & CEGAR synthesis."""

    frozen_skill_header: str = "SKILL_CONTRACT_V1"
    zone_2_max_tokens: int = ZONE_2_MAX_TOKENS
    chars_per_token_estimate: int = 4
    max_candidate_families: int = 3
    max_edges_in_prompt: int = 8
    max_cegar_cycles: int = 3
    coupled_join_delimiter: str = " X "
    default_open_world_token: str = ""
    default_abstention_token: str = ""
    default_service_label: str = ""
    hazardous_capability_flag: str = "HAZARDOUS_EXD"
    zone_1_max_tokens: int = ZONE_1_MAX_TOKENS
    zone_2_per_subgroup_max_tokens: int = ZONE_2_PER_SUBGROUP_MAX_TOKENS
    zone_3_max_tokens: int = ZONE_3_MAX_TOKENS
    zone_4_max_tokens: int = ZONE_4_MAX_TOKENS


MATERIAL_SEMANTIC_ROLES: frozenset[SlotSemanticRole] = frozenset(
    {
        SlotSemanticRole.WETTED_MATERIAL_ROLE,
        SlotSemanticRole.CHAMBER_MATERIAL_ROLE,
        SlotSemanticRole.FLOAT_DISPLACER_ROLE,
    }
)


_ATTENTION_POLICY_CTX: ContextVar[CognitiveAttentionPolicy] = ContextVar(
    "_ATTENTION_POLICY_CTX",
    default=CognitiveAttentionPolicy(),
)


def _reject_forbidden_zone_three_keys(payload: object) -> None:
    """Recursively enforces C-11 blindness in Zone 3 against money/quantity/WORM URI keys."""
    if isinstance(payload, Mapping):
        for raw_key, val in payload.items():
            key_norm = str(raw_key).strip().lower()
            if key_norm in FORBIDDEN_ZONE_THREE_AND_HANDLE_KEYS:
                raise ValueError(f"FORBIDDEN_ZONE_THREE_KEY_DETECTED:{key_norm}")
            _reject_forbidden_zone_three_keys(val)
    elif isinstance(payload, Sequence) and not isinstance(payload, (str, bytes, bytearray)):
        for item in payload:
            _reject_forbidden_zone_three_keys(item)


def _preserve_or_assign_lexorank(existing_rank: str, fallback_idx: int) -> str:
    """Preserves valid incoming LexoRank keys instead of destructively re-indexing."""
    cleaned = existing_rank.strip()
    if cleaned and all(c.isalnum() or c in "._-" for c in cleaned):
        return cleaned
    return LexoRank.from_index(fallback_idx).key


@dataclass(frozen=True, slots=True)
class PrefixInvariantAttentionFrame:
    """4-Zone Prompt-Cache Frame with BP_1 SHA-256 prefix pinned strictly to Zone 1."""

    zone_1_frozen_skill_header: str
    zone_2_pruned_dual_graph_json: str
    zone_3_compacted_cluster_json: str
    zone_4_output_schema_and_tombstones_json: str
    zone_2_estimated_tokens: int
    prefix_sha256: str
    frame_sha256: str

    @classmethod
    def bind_policy(cls, policy: CognitiveAttentionPolicy) -> None:
        _ATTENTION_POLICY_CTX.set(policy)

    @classmethod
    def build(
        cls,
        dual_graph_slice: PrunedDualGraphSlice,
        cluster_context: Mapping[str, object] | SchedulePreservingSpecCluster | LiftedClusterProposal,
        tombstones: tuple[NegativeConstraintTombstone, ...] = (),
        skill_header: str | None = None,
        policy: CognitiveAttentionPolicy | None = None,
    ) -> PrefixInvariantAttentionFrame:
        cfg = policy or _ATTENTION_POLICY_CTX.get()
        z1 = (skill_header or cfg.frozen_skill_header).strip()

        families_summary = [
            {
                "family_id": f.family_id,
                "prefix": f.prefix_token,
                "delimiter": f.delimiter,
                "morphology": f.morphology.value,
                "max_t": str(f.max_family_temp_c or ""),
                "max_p": str(f.max_family_pressure_bar or ""),
                "slots": [
                    {
                        "id": s.slot_id,
                        "role": s.semantic_role.value,
                        "req": s.is_mandatory_from_buyer,
                        "def": s.default_code_token,
                        "opts": [o.code_token for o in s.options],
                    }
                    for s in f.host_slots
                ],
            }
            for f in dual_graph_slice.candidate_families[: cfg.max_candidate_families]
        ]
        edges_summary = [
            {
                "k": e.edge_kind.value,
                "s": e.source_node_id,
                "t": e.target_node_id,
                "r": e.rigidity.value,
                "a": str(e.fidelity_alpha),
            }
            for e in dual_graph_slice.directed_edges[: cfg.max_edges_in_prompt]
        ]
        # Omit outer 5-leaf cartridge_epoch_id from Zone 2 so commercial/workflow refreshes do not pollute cognitive state.
        z2_dict = {
            "families": families_summary,
            "edges": edges_summary,
        }
        z2_json = json.dumps(z2_dict, sort_keys=True, separators=(",", ":"))
        z2_budget = max(1, cfg.zone_2_max_tokens)
        est_tokens = estimate_deterministic_subword_tokens(z2_json)
        if est_tokens > z2_budget:
            lo_len = 0
            hi_len = len(z2_json)
            while lo_len < hi_len:
                mid_len = (lo_len + hi_len + 1) // 2
                if estimate_deterministic_subword_tokens(z2_json[:mid_len]) <= z2_budget:
                    lo_len = mid_len
                else:
                    hi_len = mid_len - 1
            z2_json = z2_json[:lo_len]
            est_tokens = estimate_deterministic_subword_tokens(z2_json)

        if isinstance(cluster_context, SchedulePreservingSpecCluster):
            z3_dict: dict[str, object] = {
                "cluster_id": cluster_context.cluster_id,
                "family_id": cluster_context.family_id,
                "selected_model_code": cluster_context.selected_model_code,
            }
        elif isinstance(cluster_context, LiftedClusterProposal):
            z3_dict = {
                "cluster_id": cluster_context.cluster_id,
                "family_id": cluster_context.family_id,
                "proposed_slots": dict(sorted(cluster_context.proposed_slot_tokens.items())),
                "fluid": cluster_context.fluid_name,
            }
        elif isinstance(cluster_context, Mapping):
            _reject_forbidden_zone_three_keys(cluster_context)
            z3_dict = dict(cluster_context)
        else:
            raise TypeError(
                f"Unsupported Zone-3 cluster_context type: {type(cluster_context).__name__}."
            )
        _reject_forbidden_zone_three_keys(z3_dict)

        z3_json = json.dumps(z3_dict, sort_keys=True, separators=(",", ":"))
        z4_dict = {
            "schema": "SchedulePreservingSpecCluster_v2",
            "tombstones": [
                {
                    "cycle": t.cycle_index,
                    "rejected": t.rejected_model_signature,
                    "kind": t.kind.value,
                    "ineq": t.violated_inequality,
                    "targets": list(t.suggested_preorder_targets),
                }
                for t in tombstones
            ],
        }
        z4_json = json.dumps(z4_dict, sort_keys=True, separators=(",", ":"))

        # BP_1 strictly terminates after Zone 1 so micro-batch/Zone-2 shifts preserve 100% KV-cache prefix parity.
        prefix_payload = z1.encode("utf-8")
        full_payload = f"{z1}\n---\n{z2_json}\n---\n{z3_json}\n---\n{z4_json}".encode("utf-8")

        return cls(
            zone_1_frozen_skill_header=z1,
            zone_2_pruned_dual_graph_json=z2_json,
            zone_3_compacted_cluster_json=z3_json,
            zone_4_output_schema_and_tombstones_json=z4_json,
            zone_2_estimated_tokens=est_tokens,
            prefix_sha256=hashlib.sha256(prefix_payload).hexdigest(),
            frame_sha256=hashlib.sha256(full_payload).hexdigest(),
        )


@dataclass(frozen=True, slots=True)
class RawTagRequirement:
    """Input line/tag requirement to be compacted into `SC-m > SC-m.p`."""

    tag_number: str
    service_description: str
    family_id: str
    quantity: int = 1
    wetted_moc: str = ""
    continuous_dims_mm: dict[str, Decimal] = field(default_factory=dict)
    discrete_slot_signature: tuple[tuple[str, str], ...] = ()
    source_span_ids: tuple[str, ...] = ()
    lexorank_order: str = ""


class SchedulePreservingCompactor:
    """Compacts extracted tag requirements into `SC-m` blocks with preserved `LexoRank` keys."""

    @staticmethod
    def _extract_cluster_material(
        cluster: SchedulePreservingSpecCluster,
        family: FamilyOntologySchema | None,
    ) -> str:
        role_by_slot: dict[str, SlotSemanticRole] = {}
        if family is not None:
            role_by_slot = {s.slot_id: s.semantic_role for s in family.host_slots}
        for slot in cluster.resolved_slots:
            if role_by_slot.get(slot.slot_id) in MATERIAL_SEMANTIC_ROLES:
                return slot.display_value or slot.resolved_code_token or ""
        return ""

    @staticmethod
    def build_schedule_subrows(
        raw_tags: tuple[RawTagRequirement, ...],
        family: FamilyOntologySchema,
        wetted_moc: str = "",
    ) -> tuple[TagScheduleSubRow, ...]:
        subrows: list[TagScheduleSubRow] = []
        for idx, tag in enumerate(raw_tags):
            rank_str = _preserve_or_assign_lexorank(tag.lexorank_order, idx)
            eff_moc = tag.wetted_moc or wetted_moc
            derived, split_action, split_remark = SideACoupledPhysicsSolver.evaluate_dimensional_rules(
                input_dims_mm=tag.continuous_dims_mm,
                rules=family.dimensional_rules,
                wetted_moc=eff_moc,
            )
            subrows.append(
                TagScheduleSubRow(
                    sub_cluster_id=f"SC-SUB-{idx + 1:03d}",
                    lexorank_order=rank_str,
                    tag_number=tag.tag_number,
                    service_description=tag.service_description,
                    quantity=max(1, int(tag.quantity)),
                    continuous_input_dims_mm=dict(tag.continuous_dims_mm),
                    derived_output_dims_mm=derived,
                    split_action=split_action,
                    split_remark=split_remark,
                    source_span_ids=tag.source_span_ids,
                )
            )
        return tuple(subrows)

    @classmethod
    def compact_and_split_clusters(
        cls,
        clusters: tuple[SchedulePreservingSpecCluster, ...],
        families_by_id: dict[str, FamilyOntologySchema],
    ) -> tuple[SchedulePreservingSpecCluster, ...]:
        compacted: list[SchedulePreservingSpecCluster] = []
        block_counter = 0

        for cluster in clusters:
            fam = families_by_id.get(cluster.family_id)
            wetted_moc = cls._extract_cluster_material(cluster, fam)
            extra_relaxations: list[EdgeRelaxationStep] = list(cluster.edge_relaxation_trace)

            evaluated_rows: list[TagScheduleSubRow] = []
            for r_idx, row in enumerate(cluster.schedule_rows):
                row_rank = _preserve_or_assign_lexorank(row.lexorank_order, r_idx)
                if fam is not None and row.continuous_input_dims_mm:
                    derived, split_action, split_remark, row_relax = (
                        SideACoupledPhysicsSolver.evaluate_dimensional_rules_with_trace(
                            input_dims_mm=row.continuous_input_dims_mm,
                            rules=fam.dimensional_rules,
                            wetted_moc=wetted_moc,
                        )
                    )
                    for st in row_relax:
                        if st not in extra_relaxations:
                            extra_relaxations.append(st)
                    evaluated_rows.append(
                        replace(
                            row,
                            lexorank_order=row_rank,
                            derived_output_dims_mm=derived,
                            split_action=split_action,
                            split_remark=split_remark,
                        )
                    )
                else:
                    evaluated_rows.append(replace(row, lexorank_order=row_rank))

            single_rows = [r for r in evaluated_rows if r.split_action == StructuralSplitAction.NONE_SINGLE_PIECE]
            split_rows = [r for r in evaluated_rows if r.split_action != StructuralSplitAction.NONE_SINGLE_PIECE]

            base_block_rank = _preserve_or_assign_lexorank(cluster.lexorank_block_order, block_counter)
            if single_rows and split_rows:
                for sub_idx, group in enumerate((single_rows, split_rows), start=1):
                    block_rank = base_block_rank if sub_idx == 1 else f"{base_block_rank}.{sub_idx}"
                    block_counter += 1
                    compacted.append(
                        replace(
                            cluster,
                            cluster_id=f"{cluster.cluster_id}-{sub_idx}",
                            lexorank_block_order=block_rank,
                            item_letter_label=f"{cluster.item_letter_label}{sub_idx}",
                            schedule_rows=tuple(group),
                            edge_relaxation_trace=tuple(extra_relaxations),
                        )
                    )
            else:
                block_counter += 1
                compacted.append(
                    replace(
                        cluster,
                        lexorank_block_order=base_block_rank,
                        schedule_rows=tuple(evaluated_rows),
                        edge_relaxation_trace=tuple(extra_relaxations),
                    )
                )

        return tuple(compacted)


_CEGAR_POLICY_CTX: ContextVar[CognitiveAttentionPolicy] = ContextVar(
    "_CEGAR_POLICY_CTX",
    default=CognitiveAttentionPolicy(),
)


class HermeticCegarSynthesizer:
    """Hermetic CEGAR Symbolic Synthesizer driven by `SlotSemanticRole` & `SemiringPathResolver`."""

    @classmethod
    def bind_policy(cls, policy: CognitiveAttentionPolicy) -> None:
        _CEGAR_POLICY_CTX.set(policy)

    @staticmethod
    def _find_material_slot_and_value(
        family: FamilyOntologySchema,
        tokens: dict[str, str],
    ) -> tuple[str | None, str]:
        lattice = SideACoupledPhysicsSolver.get_active_lattice()
        for slot_node in family.host_slots:
            if slot_node.semantic_role in MATERIAL_SEMANTIC_ROLES or any(
                opt.material_tag for opt in slot_node.options
            ):
                tok = tokens.get(slot_node.slot_id, "")
                if tok:
                    for opt in slot_node.options:
                        if opt.code_token.upper() == tok.upper() or opt.display_specification.upper() == tok.upper():
                            raw_mat = opt.material_tag or opt.display_specification
                            canon, _, _ = lattice.resolve_canonical_concept(raw_mat, namespace="MATERIAL")
                            return slot_node.slot_id, (canon or raw_mat)
                    canon_tok, _, _ = lattice.resolve_canonical_concept(tok, namespace="MATERIAL")
                    return slot_node.slot_id, (canon_tok or tok)
        for slot_node in family.host_slots:
            tok = tokens.get(slot_node.slot_id, "")
            for opt in slot_node.options:
                if opt.code_token.upper() == tok.upper() or opt.display_specification.upper() == tok.upper():
                    if SideACoupledPhysicsSolver.get_material_node(opt.display_specification) is not None:
                        return slot_node.slot_id, opt.display_specification
        return None, ""

    @staticmethod
    def _iter_active_subgrammar_slot_tokens(
        family: FamilyOntologySchema,
        tokens: dict[str, str],
        subgrammars: dict[str, tuple[GrammarSlotNode, ...]] | None,
    ) -> list[tuple[GrammarSlotNode, str, list[str], int, GrammarSlotNode, str]]:
        if not subgrammars:
            return []
        active: list[tuple[GrammarSlotNode, str, list[str], int, GrammarSlotNode, str]] = []
        joiner = family.delimiter if family.delimiter else "-"
        for host_slot in family.host_slots:
            if not host_slot.branch_subgrammar_map:
                continue
            raw_val = tokens.get(host_slot.slot_id, "")
            if not raw_val:
                continue
            parts = (
                [p.strip() for p in raw_val.split(joiner) if p.strip()]
                if joiner in raw_val
                else [p.strip() for p in re.split(r"\s*[-–]\s*", raw_val) if p.strip()]
            )
            if not parts:
                continue
            sg_id = host_slot.branch_subgrammar_map.get(parts[0])
            if not sg_id:
                continue
            sub_slots = subgrammars.get(sg_id, ())
            for idx, sub_slot in enumerate(sub_slots):
                part_idx = idx + 1
                while len(parts) <= part_idx:
                    parts.append(sub_slot.default_code_token or "")
                active.append((host_slot, joiner, parts, part_idx, sub_slot, parts[part_idx]))
        return active

    @classmethod
    def _assembly_has_enclosure_role(
        cls,
        family: FamilyOntologySchema,
        tokens: dict[str, str],
        subgrammars: dict[str, tuple[GrammarSlotNode, ...]] | None,
        capability_flag: str,
    ) -> bool:
        cap_u = capability_flag.strip().upper()
        for slot_node in family.host_slots:
            if slot_node.semantic_role == SlotSemanticRole.HAZARDOUS_ENCLOSURE_ROLE:
                return True
            if any(c.upper() == cap_u for opt in slot_node.options for c in opt.capabilities_granted):
                return True
        for _hs, _jn, _pts, _pi, sub_slot, _st in cls._iter_active_subgrammar_slot_tokens(
            family, tokens, subgrammars
        ):
            if sub_slot.semantic_role == SlotSemanticRole.HAZARDOUS_ENCLOSURE_ROLE:
                return True
            if any(c.upper() == cap_u for opt in sub_slot.options for c in opt.capabilities_granted):
                return True
        return False

    @classmethod
    def _candidate_has_capability(
        cls,
        family: FamilyOntologySchema,
        tokens: dict[str, str],
        capability_flag: str,
        subgrammars: dict[str, tuple[GrammarSlotNode, ...]] | None = None,
    ) -> bool:
        cap_u = capability_flag.strip().upper()
        for slot_node in family.host_slots:
            tok = tokens.get(slot_node.slot_id, "")
            if not tok:
                continue
            for opt in slot_node.options:
                if opt.code_token.upper() == tok.upper() or opt.display_specification.upper() == tok.upper():
                    if any(c.upper() == cap_u for c in opt.capabilities_granted):
                        return True
        for _hs, _jn, _pts, _pi, sub_slot, sub_tok in cls._iter_active_subgrammar_slot_tokens(
            family, tokens, subgrammars
        ):
            if not sub_tok:
                continue
            for opt in sub_slot.options:
                if opt.code_token.upper() == sub_tok.upper() or opt.display_specification.upper() == sub_tok.upper():
                    if any(c.upper() == cap_u for c in opt.capabilities_granted):
                        return True
        return False

    @staticmethod
    def format_composite_graft_code(
        host_code: str,
        grafted_modules: Sequence[tuple[int, str]],
        *,
        delimiter: str = " + ",
    ) -> str:
        """Formats and verifies delimited or zero-delimiter composite grafts without empty-separator errors."""
        active_grafts = tuple((q, m) for q, m in grafted_modules if q > 0 and m)
        if not active_grafts:
            return host_code
        if delimiter == "":
            rendered = "".join([host_code, *(f"{q}x{m}" if q > 1 else m for q, m in active_grafts)])
            if not rendered.startswith(host_code):
                raise ValueError("COMPOSITE_GRAFT_ZERO_DELIMITER_ROUNDTRIP_MISMATCH")
            return rendered
        rendered, (parsed_host, parsed_grafts) = format_and_verify_composite_graft_roundtrip(
            host_code,
            active_grafts,
            delimiter=delimiter,
        )
        if parsed_host != host_code or parsed_grafts != active_grafts:
            raise ValueError(
                f"COMPOSITE_GRAFT_ROUNDTRIP_MISMATCH: expected ({host_code!r}, {active_grafts!r}), "
                f"got ({parsed_host!r}, {parsed_grafts!r})."
            )
        return rendered

    @classmethod
    def synthesize_cluster(
        cls,
        proposal: LiftedClusterProposal,
        family: FamilyOntologySchema,
        compat_rules: tuple[FluidMaterialCompatibilityRule, ...],
        edges: tuple[DirectedOntologyEdge, ...],
        schedule_rows: tuple[TagScheduleSubRow, ...] = (),
        item_letter_label: str = "A",
        cluster_index: int = 0,
        subgrammars: dict[str, tuple[GrammarSlotNode, ...]] | None = None,
        policy: CognitiveAttentionPolicy | None = None,
        escape_drg: DeclarativeDecisionTableAST | None = None,
        escape_metadata_by_rule_code: Mapping[str, EscapeRuleMetadata] | None = None,
        modifier_rules: tuple[DeclarativeModifierRule, ...] = (),
        cross_slice_edges: Sequence[CrossSliceJoinEdge] = (),
        intrinsic_safety_disposition: str | None = None,
        zone_directive: ZoneAndWettedEvaluationDirective | None = None,
        is_foreign_tier_c3_pt_or_atex_breach: bool = False,
        coupled_peer_negation_regex: str | None = None,
        buyer_requirement_text: str = "",
        escape_facts: Mapping[str, str] | None = None,
    ) -> SchedulePreservingSpecCluster:
        cfg = policy or _CEGAR_POLICY_CTX.get()
        lattice = SideACoupledPhysicsSolver.get_active_lattice()
        esc_token = family.open_world_escape_token or cfg.default_open_world_token
        abs_token = family.abstention_token or cfg.default_abstention_token

        working_tokens = dict(proposal.proposed_slot_tokens)
        explicit_set = set(proposal.explicit_buyer_slots)
        abstained_set = set(proposal.abstained_specify_slots)
        open_o_map = dict(proposal.open_world_o_descriptions)
        synonym_traces: list[str] = list(proposal.synonym_translation_trace)
        relaxation_steps: list[EdgeRelaxationStep] = list(proposal.edge_relaxation_trace)
        healed_slots: set[str] = set()

        eff_temp_c = proposal.operating_temp_c
        eff_pressure_bar = proposal.operating_pressure_bar
        eff_sg = proposal.fluid_sg
        derived_temp_from_vapor = False
        derived_sg_from_fluid = False

        if (
            eff_temp_c is None
            and eff_pressure_bar is not None
            and SideACoupledPhysicsSolver.is_vapor_saturation_coupled(proposal.fluid_name)
        ):
            eff_temp_c = SideACoupledPhysicsSolver.saturated_steam_temp_c_from_bar_g(eff_pressure_bar)
            derived_temp_from_vapor = True

        if eff_sg is None and proposal.fluid_name.strip():
            ref_sg, is_mixture = SideACoupledPhysicsSolver.resolve_fluid_reference_sg(
                proposal.fluid_name, compat_rules
            )
            if ref_sg is not None and not is_mixture:
                eff_sg = ref_sg
                derived_sg_from_fluid = True

        pref: EngineeringPreferenceOrder = family.preference_order
        for slot_node in family.host_slots:
            s_id = slot_node.slot_id
            if s_id not in working_tokens and s_id not in abstained_set and s_id not in open_o_map:
                if s_id in pref.default_slot_overrides:
                    working_tokens[s_id] = pref.default_slot_overrides[s_id]
                elif slot_node.default_code_token is not None and not slot_node.is_mandatory_from_buyer:
                    working_tokens[s_id] = slot_node.default_code_token

        # Gate G2 coupled-peer evaluation (negation regex + confirmed G2 cross-slice edges + family join rules)
        peer_join_blocked_by_negation = bool(
            coupled_peer_negation_regex
            and buyer_requirement_text
            and re.search(coupled_peer_negation_regex, buyer_requirement_text, flags=re.IGNORECASE)
        )
        matched_g2_edge: CrossSliceJoinEdge | None = None
        if cross_slice_edges and proposal.coupled_peer_family_id:
            host_u = family.family_id.strip().upper()
            peer_u = proposal.coupled_peer_family_id.strip().upper()
            for edge in cross_slice_edges:
                if (
                    edge.host_family_code.strip().upper() == host_u
                    and edge.target_family_code.strip().upper() == peer_u
                    and edge.link_mode is CrossSliceLinkMode.G2_ARCHETYPE_B_SYSTEM_JOIN
                    and edge.link_status is CrossSliceLinkStatus.CONFIRMED_ACTIVE
                ):
                    matched_g2_edge = edge
                    break

        def _evaluate_peer_join_state() -> tuple[bool, bool, str]:
            """Returns (emit_peer_join, coupled_peer_ok, join_delimiter)."""
            if not (
                family.morphology == GrammarMorphology.COUPLED_ASSEMBLY_JOIN
                and proposal.coupled_peer_family_id
            ):
                return (False, True, cfg.coupled_join_delimiter)
            if peer_join_blocked_by_negation:
                return (False, True, cfg.coupled_join_delimiter)
            if family.coupled_peer_join_rules and proposal.coupled_peer_family_id not in family.coupled_peer_join_rules:
                return (False, False, cfg.coupled_join_delimiter)
            if cross_slice_edges:
                if matched_g2_edge is None:
                    return (False, False, cfg.coupled_join_delimiter)
                join_delim = (
                    matched_g2_edge.composite_delimiter
                    if matched_g2_edge.composite_delimiter is not None
                    else cfg.coupled_join_delimiter
                )
                return (True, True, join_delim)
            return (True, True, cfg.coupled_join_delimiter)

        emit_peer_join, peer_join_ok, active_join_delimiter = _evaluate_peer_join_state()

        def _match_option(slot_node: GrammarSlotNode, raw_tok: str) -> SlotOptionSpec | None:
            if not raw_tok:
                return None
            rt_u = raw_tok.strip().upper()
            for opt in slot_node.options:
                if opt.code_token.upper() == rt_u or opt.display_specification.upper() == rt_u:
                    return opt
                if any(a.upper() == rt_u for a in opt.option_aliases):
                    return opt
            canon_rt, _, _ = lattice.resolve_canonical_concept(raw_tok)
            if canon_rt:
                for opt in slot_node.options:
                    opt_ref = (opt.material_tag or opt.display_specification).strip().upper()
                    if opt_ref == canon_rt or opt.code_token.upper() == canon_rt:
                        return opt
            return None

        def _build_peer_code() -> str:
            assert proposal.coupled_peer_family_id is not None
            peer_parts = [proposal.coupled_peer_family_id]
            if proposal.coupled_peer_slot_tokens:
                peer_parts.extend(v for v in proposal.coupled_peer_slot_tokens.values() if v)
            return "-".join(peer_parts)

        def _assemble_model_code(tokens: dict[str, str]) -> str:
            parts: list[str] = [family.prefix_token] if family.prefix_token else []
            ordered_slots = sorted(family.host_slots, key=lambda s: LexoRank(s.lexorank_order))
            for s_node in ordered_slots:
                if s_node.slot_kind == SlotKind.CONTINUOUS_SCHEDULE_DIM:
                    continue
                s_id = s_node.slot_id
                if s_id in open_o_map and esc_token:
                    parts.append(esc_token)
                elif (s_id in abstained_set or (s_node.is_mandatory_from_buyer and s_id not in tokens)) and abs_token:
                    parts.append(abs_token)
                else:
                    tok = tokens.get(s_id, s_node.default_code_token or "")
                    if tok:
                        m_opt = _match_option(s_node, tok)
                        parts.append(m_opt.code_token if m_opt is not None else tok)
            host_code = family.delimiter.join(parts) if family.delimiter is not None else "-".join(parts)
            if emit_peer_join and proposal.coupled_peer_family_id:
                peer_code = _build_peer_code()
                return cls.format_composite_graft_code(
                    host_code,
                    ((1, peer_code),),
                    delimiter=active_join_delimiter,
                )
            return host_code

        accumulated_tombstones: list[NegativeConstraintTombstone] = []
        cone_eval = None
        eff_requires_exd = False

        for cycle in range(max(1, cfg.max_cegar_cycles)):
            moc_slot_id, current_moc = cls._find_material_slot_and_value(family, working_tokens)
            eff_requires_exd = proposal.requires_hazardous_exd and cls._assembly_has_enclosure_role(
                family, working_tokens, subgrammars, cfg.hazardous_capability_flag
            )
            has_exd = cls._candidate_has_capability(
                family, working_tokens, cfg.hazardous_capability_flag, subgrammars=subgrammars
            )
            candidate_code = _assemble_model_code(working_tokens)

            cone_eval = CoupledPhysicsConeEvaluator.evaluate(
                family=family,
                candidate_model_code=candidate_code,
                wetted_material=current_moc,
                fluid_name=proposal.fluid_name,
                operating_temp_c=eff_temp_c,
                operating_pressure_bar=eff_pressure_bar,
                fluid_sg=eff_sg,
                requires_hazardous_exd=eff_requires_exd,
                candidate_has_exd=has_exd,
                coupled_peer_ok=peer_join_ok,
                compat_rules=compat_rules,
                edges=edges,
                cycle_index=cycle,
                intrinsic_safety_disposition=intrinsic_safety_disposition,
                zone_directive=zone_directive,
                modifier_rules=modifier_rules,
            )
            for tr in cone_eval.synonym_traces:
                if tr not in synonym_traces:
                    synonym_traces.append(tr)

            if cone_eval.feasible_in_cone:
                break

            accumulated_tombstones.extend(cone_eval.tombstones)
            healed_in_cycle = False
            needs_moc_heal = any(
                t.kind
                in (
                    CounterexampleKind.WETTED_MOC_CHEMICAL_VETO,
                    CounterexampleKind.PRESSURE_TEMP_DERATING_BREACH,
                )
                for t in cone_eval.tombstones
            )

            if needs_moc_heal and moc_slot_id is not None and current_moc:
                reachable_paths = SemiringPathResolver.find_reachable_upgrades(
                    start_node_id=cone_eval.canonical_wetted_material or current_moc,
                    edges=edges,
                    context={
                        "fluid_id": cone_eval.canonical_fluid_id,
                        "operating_temp_c": eff_temp_c,
                        "operating_pressure_bar": eff_pressure_bar,
                    },
                )
                slot_node = next((s for s in family.host_slots if s.slot_id == moc_slot_id), None)
                if slot_node is not None:
                    for target_mat, _alpha, path_steps in reachable_paths:
                        m_opt = _match_option(slot_node, target_mat)
                        if m_opt is None or m_opt.code_token == working_tokens.get(moc_slot_id):
                            continue
                        cand_mat = m_opt.material_tag or m_opt.display_specification
                        cand_check = CoupledPhysicsConeEvaluator.evaluate(
                            family=family,
                            candidate_model_code=f"{family.prefix_token}-{m_opt.code_token}",
                            wetted_material=cand_mat,
                            fluid_name=proposal.fluid_name,
                            operating_temp_c=eff_temp_c,
                            operating_pressure_bar=eff_pressure_bar,
                            fluid_sg=None,
                            requires_hazardous_exd=False,
                            candidate_has_exd=True,
                            coupled_peer_ok=True,
                            compat_rules=compat_rules,
                            edges=edges,
                            cycle_index=cycle,
                            zone_directive=zone_directive,
                            modifier_rules=modifier_rules,
                        )
                        if cand_check.feasible_in_cone:
                            working_tokens[moc_slot_id] = m_opt.code_token
                            healed_slots.add(moc_slot_id)
                            for st in path_steps:
                                if st not in relaxation_steps:
                                    relaxation_steps.append(st)
                            healed_in_cycle = True
                            break

            if not healed_in_cycle and eff_requires_exd and not has_exd:
                for s_node in family.host_slots:
                    for opt in s_node.options:
                        if any(c.upper() == cfg.hazardous_capability_flag.upper() for c in opt.capabilities_granted):
                            prev_tok = working_tokens.get(s_node.slot_id, "")
                            working_tokens[s_node.slot_id] = opt.code_token
                            healed_slots.add(s_node.slot_id)
                            relaxation_steps.append(
                                EdgeRelaxationStep(
                                    edge_id=f"CAP_UPGRADE:{s_node.slot_id}",
                                    source_node=prev_tok or "DEFAULT",
                                    target_node=opt.code_token,
                                    rigidity=EdgeRigidity.ASYMMETRIC_PREORDER_DOMINANCE,
                                    fidelity_alpha="1",
                                    justification=f"Upgraded {s_node.slot_id} to grant {cfg.hazardous_capability_flag}",
                                )
                            )
                            healed_in_cycle = True
                            break
                    if healed_in_cycle:
                        break
                if not healed_in_cycle:
                    for host_slot, joiner, parts, part_idx, sub_slot, prev_sub in cls._iter_active_subgrammar_slot_tokens(
                        family, working_tokens, subgrammars
                    ):
                        for opt in sub_slot.options:
                            if any(
                                c.upper() == cfg.hazardous_capability_flag.upper() for c in opt.capabilities_granted
                            ):
                                parts[part_idx] = opt.code_token
                                working_tokens[host_slot.slot_id] = joiner.join(p for p in parts if p)
                                healed_slots.add(host_slot.slot_id)
                                relaxation_steps.append(
                                    EdgeRelaxationStep(
                                        edge_id=f"CAP_UPGRADE:{sub_slot.slot_id}",
                                        source_node=prev_sub or "DEFAULT",
                                        target_node=opt.code_token,
                                        rigidity=EdgeRigidity.ASYMMETRIC_PREORDER_DOMINANCE,
                                        fidelity_alpha="1",
                                        justification=(
                                            f"Upgraded {sub_slot.slot_id} to grant {cfg.hazardous_capability_flag}"
                                        ),
                                    )
                                )
                                healed_in_cycle = True
                                break
                        if healed_in_cycle:
                            break

            if not healed_in_cycle:
                break

        # 5-Flag Hard-Veto Dominance BEFORE any Open-World 'O' DRG invocation (Q-DS-11 / Q-DS-14 / Q-DS-51).
        # Never re-evaluate CoupledPhysicsConeEvaluator(..., wetted_material='O') to launder a failed veto!
        if cone_eval is not None and not cone_eval.feasible_in_cone:
            moc_slot_id, current_moc = cls._find_material_slot_and_value(family, working_tokens)
            target_slot_for_guard = moc_slot_id or (
                family.host_slots[0].slot_id if family.host_slots else "UNSPECIFIED_SLOT"
            )
            tomb_kinds = {t.kind for t in cone_eval.tombstones}
            has_forbidden_optical_veto = CounterexampleKind.MANDATORY_MODIFIER_FORBIDDEN_ON_SCOPE in tomb_kinds
            has_corrosion_veto = CounterexampleKind.WETTED_MOC_CHEMICAL_VETO in tomb_kinds
            has_statutory_veto = CounterexampleKind.STATUTORY_HAZARDOUS_AREA_BREACH in tomb_kinds
            has_pt_breach = CounterexampleKind.PRESSURE_TEMP_DERATING_BREACH in tomb_kinds

            mat_node = SideACoupledPhysicsSolver.get_material_node(
                cone_eval.canonical_wetted_material or current_moc
            )
            mat_struct_cls = mat_node.structural_class.strip().upper() if mat_node is not None else ""
            has_polymer_or_brittle_pt_veto = has_pt_breach and (
                "POLYMER" in mat_struct_cls
                or "PLASTIC" in mat_struct_cls
                or "FLUOROPOLYMER" in mat_struct_cls
                or "ELASTOMER" in mat_struct_cls
                or "GLASS" in mat_struct_cls
                or any(
                    "VACUUM_BELOW_ABSOLUTE_ZERO" in t.violated_inequality
                    or "VACUUM_COLLAPSE_BELOW_P_MIN" in t.violated_inequality
                    for t in cone_eval.tombstones
                    if t.kind is CounterexampleKind.PRESSURE_TEMP_DERATING_BREACH
                )
                or (
                    mat_node is not None
                    and mat_node.max_operating_temp_c is not None
                    and eff_temp_c is not None
                    and eff_temp_c > mat_node.max_operating_temp_c
                )
            )
            eff_foreign_tier_c3_breach = is_foreign_tier_c3_pt_or_atex_breach or (
                family.authority_tier is CatalogAuthorityTier.TIER_C3_PARTNER_OEM
                and (has_pt_breach or has_statutory_veto)
            )

            guard_input = CegarHardVetoEscapeGuardInput(
                family_code=family.family_id,
                target_slot_id=target_slot_for_guard,
                optical_construction_scope=family.optical_construction_scope,
                has_hard_polymer_melting_or_brittle_fracture_veto=has_polymer_or_brittle_pt_veto,
                has_hard_corrosion_or_constituent_veto=has_corrosion_veto,
                has_hard_statutory_or_zone_veto=has_statutory_veto,
                is_foreign_tier_c3_pt_or_atex_breach=eff_foreign_tier_c3_breach,
                has_forbidden_optical_modifier_scope_veto=has_forbidden_optical_veto,
                unhealed_counterexample_codes=tuple(t.kind.value for t in cone_eval.tombstones),
            )
            is_hard_veto_blocked, _blocked_reason = has_blocking_cegar_hard_veto(guard_input)

            if not is_hard_veto_blocked and escape_drg is not None:
                eff_facts: dict[str, str] = {
                    "family_id": family.family_id,
                    "fluid_name": proposal.fluid_name,
                    "wetted_material": cone_eval.canonical_wetted_material or current_moc,
                    "target_slot_id": target_slot_for_guard,
                }
                if escape_facts:
                    eff_facts.update({str(k): str(v) for k, v in escape_facts.items()})
                drg_eval = evaluate_open_world_consult_factory_drg(
                    escape_drg,
                    escape_metadata_by_rule_code or {},
                    facts=eff_facts,
                    slot_assignment=working_tokens,
                    has_hard_corrosion_or_constituent_veto=has_corrosion_veto,
                    has_hard_statutory_or_zone_veto=has_statutory_veto,
                    is_foreign_tier_c3_pt_or_atex_breach=eff_foreign_tier_c3_breach,
                    has_hard_polymer_melting_or_brittle_fracture_veto=has_polymer_or_brittle_pt_veto,
                )
                if drg_eval.escape_admissible and not drg_eval.blocked_by_hard_safety_veto:
                    for trig in drg_eval.triggered_escapes:
                        prev_val = working_tokens.get(trig.target_slot_id, "")
                        working_tokens[trig.target_slot_id] = trig.bound_token
                        open_o_map[trig.target_slot_id] = trig.mandatory_review_reason
                        relaxation_steps.append(
                            EdgeRelaxationStep(
                                edge_id=f"OPEN_WORLD_ESCAPE:{trig.rule_code}:{trig.target_slot_id}",
                                source_node=prev_val or trig.target_slot_id,
                                target_node=trig.bound_token,
                                rigidity=EdgeRigidity.ELASTIC_ENGINEERING_PREFERENCE,
                                fidelity_alpha="1",
                                justification=trig.mandatory_review_reason,
                            )
                        )

        assert cone_eval is not None

        resolved_slots: list[EpistemicSlotValue] = []
        ordered_slots = sorted(family.host_slots, key=lambda s: LexoRank(s.lexorank_order))
        for s_node in ordered_slots:
            s_id = s_node.slot_id
            if s_id in open_o_map:
                custom_desc = open_o_map[s_id]
                resolved_slots.append(
                    EpistemicSlotValue(
                        slot_id=s_id,
                        label_in_offer_block=s_node.label_in_offer_block,
                        resolved_code_token=esc_token or None,
                        display_value=custom_desc if custom_desc else esc_token,
                        modality=SlotEpistemicModality.REGIME_III_OPEN_WORLD_O,
                        attention=TrafficLightAttention.RED,
                    )
                )
                continue

            if s_id in abstained_set or (s_node.is_mandatory_from_buyer and s_id not in working_tokens):
                resolved_slots.append(
                    EpistemicSlotValue(
                        slot_id=s_id,
                        label_in_offer_block=s_node.label_in_offer_block,
                        resolved_code_token=None,
                        display_value=abs_token,
                        modality=SlotEpistemicModality.UNKNOWN_ABSTAINED_SPECIFY,
                        attention=TrafficLightAttention.RED,
                    )
                )
                continue

            raw_tok = working_tokens.get(s_id, s_node.default_code_token or "")
            matched_opt = _match_option(s_node, raw_tok)

            if matched_opt is not None and matched_opt.is_open_world_escape:
                resolved_slots.append(
                    EpistemicSlotValue(
                        slot_id=s_id,
                        label_in_offer_block=s_node.label_in_offer_block,
                        resolved_code_token=matched_opt.code_token,
                        display_value=open_o_map.get(s_id, matched_opt.display_specification),
                        modality=SlotEpistemicModality.REGIME_III_OPEN_WORLD_O,
                        attention=TrafficLightAttention.RED,
                    )
                )
            else:
                code_val = matched_opt.code_token if matched_opt is not None else (raw_tok or None)
                disp_val = matched_opt.display_specification if matched_opt is not None else raw_tok
                if s_id in healed_slots:
                    modality = SlotEpistemicModality.WEAKENED_ONTOLOGY_EDGE_DERIVED
                    attention = TrafficLightAttention.AMBER
                    formula_id: str | None = "SEMIRING_PREORDER_RELAXATION"
                elif s_id in explicit_set and synonym_traces:
                    modality = SlotEpistemicModality.SYNONYM_OR_TRANSLATION_RESOLVED
                    attention = TrafficLightAttention.GREEN
                    formula_id = "L1_L2_LEXICAL_SYNONYM_LATTICE"
                elif s_id in explicit_set:
                    modality = SlotEpistemicModality.EXPLICIT_BUYER_FACT
                    attention = TrafficLightAttention.GREEN
                    formula_id = None
                else:
                    modality = SlotEpistemicModality.CATALOG_ENGINEERING_DEFAULT
                    attention = TrafficLightAttention.GREEN
                    formula_id = None

                resolved_slots.append(
                    EpistemicSlotValue(
                        slot_id=s_id,
                        label_in_offer_block=s_node.label_in_offer_block,
                        resolved_code_token=code_val,
                        display_value=disp_val,
                        modality=modality,
                        attention=attention,
                        derivation_formula_id=formula_id,
                    )
                )

        host_slot_ids = {s_node.slot_id for s_node in ordered_slots}
        for extra_abstained_sid in sorted(abstained_set - host_slot_ids):
            resolved_slots.append(
                EpistemicSlotValue(
                    slot_id=extra_abstained_sid,
                    label_in_offer_block=extra_abstained_sid.replace("_", " ").title(),
                    resolved_code_token=None,
                    display_value=abs_token,
                    modality=SlotEpistemicModality.UNKNOWN_ABSTAINED_SPECIFY,
                    attention=TrafficLightAttention.AMBER,
                )
            )

        if derived_temp_from_vapor and eff_temp_c is not None:
            resolved_slots.append(
                EpistemicSlotValue(
                    slot_id="operating_temp_c",
                    label_in_offer_block="Operating Temperature",
                    resolved_code_token=str(eff_temp_c),
                    display_value=f"{eff_temp_c}",
                    modality=SlotEpistemicModality.DETERMINISTIC_PHYSICS_DERIVED,
                    attention=TrafficLightAttention.AMBER,
                    derivation_formula_id="IAPWS_IF97_VAPOR_TSAT",
                )
            )
        if derived_sg_from_fluid and eff_sg is not None:
            resolved_slots.append(
                EpistemicSlotValue(
                    slot_id="fluid_sg",
                    label_in_offer_block="Specific Gravity",
                    resolved_code_token=str(eff_sg),
                    display_value=str(eff_sg),
                    modality=SlotEpistemicModality.DETERMINISTIC_PHYSICS_DERIVED,
                    attention=TrafficLightAttention.AMBER,
                    derivation_formula_id="STRATUM_BETA_FLUID_SG_LOOKUP",
                )
            )

        synthesized_code = _assemble_model_code(working_tokens)
        winning_code = synthesized_code
        if (
            proposal.explicit_model_code
            and cone_eval.feasible_in_cone
            and not healed_slots
            and not open_o_map
            and not abstained_set
        ):
            exp_code = proposal.explicit_model_code.strip()
            if (
                emit_peer_join
                and proposal.coupled_peer_family_id
                and (not active_join_delimiter.strip() or active_join_delimiter.strip() not in exp_code)
            ):
                peer_code = _build_peer_code()
                winning_code = cls.format_composite_graft_code(
                    exp_code,
                    ((1, peer_code),),
                    delimiter=active_join_delimiter,
                )
            else:
                winning_code = exp_code

        admissible_cone_raw = cls._enumerate_admissible_cone_codes(
            family=family,
            working_tokens=working_tokens,
            winning_code=winning_code,
            fluid_name=proposal.fluid_name,
            eff_temp_c=eff_temp_c,
            eff_pressure_bar=eff_pressure_bar,
            eff_sg=eff_sg,
            requires_exd=eff_requires_exd,
            compat_rules=compat_rules,
            edges=edges,
            cfg=cfg,
            subgrammars=subgrammars,
            intrinsic_safety_disposition=intrinsic_safety_disposition,
            zone_directive=zone_directive,
            modifier_rules=modifier_rules,
        )
        admissible_cone = (
            admissible_cone_raw
            if synthesized_code in admissible_cone_raw
            else (*admissible_cone_raw, synthesized_code)
        )

        _, final_moc = cls._find_material_slot_and_value(family, working_tokens)
        final_rows: list[TagScheduleSubRow] = []
        if schedule_rows:
            for r_idx, row in enumerate(schedule_rows):
                derived_dims, split_act, split_rem, row_relax = (
                    SideACoupledPhysicsSolver.evaluate_dimensional_rules_with_trace(
                        input_dims_mm=row.continuous_input_dims_mm,
                        rules=family.dimensional_rules,
                        wetted_moc=final_moc,
                    )
                )
                for st in row_relax:
                    if st not in relaxation_steps:
                        relaxation_steps.append(st)
                final_rows.append(
                    replace(
                        row,
                        lexorank_order=_preserve_or_assign_lexorank(row.lexorank_order, r_idx),
                        derived_output_dims_mm=derived_dims or row.derived_output_dims_mm,
                        split_action=split_act if row.continuous_input_dims_mm else row.split_action,
                        split_remark=split_rem or row.split_remark,
                    )
                )
        else:
            input_dims = dict(proposal.continuous_dims_mm)
            derived_dims, split_act, split_rem, row_relax = (
                SideACoupledPhysicsSolver.evaluate_dimensional_rules_with_trace(
                    input_dims_mm=input_dims,
                    rules=family.dimensional_rules,
                    wetted_moc=final_moc,
                )
                if input_dims
                else ({}, StructuralSplitAction.NONE_SINGLE_PIECE, None, ())
            )
            for st in row_relax:
                if st not in relaxation_steps:
                    relaxation_steps.append(st)
            tags = proposal.tag_numbers or (f"TAG-{item_letter_label}-01",)
            per_row_qty = max(1, proposal.total_quantity // max(1, len(tags)))
            for r_idx, t_no in enumerate(tags):
                final_rows.append(
                    TagScheduleSubRow(
                        sub_cluster_id=f"{proposal.cluster_id}-R{r_idx + 1}",
                        lexorank_order=LexoRank.from_index(r_idx).key,
                        tag_number=t_no,
                        service_description=proposal.fluid_name or cfg.default_service_label,
                        quantity=per_row_qty,
                        continuous_input_dims_mm=dict(input_dims),
                        derived_output_dims_mm=dict(derived_dims),
                        split_action=split_act,
                        split_remark=split_rem,
                    )
                )

        needs_red_hold = (not cone_eval.feasible_in_cone) or any(
            s.attention == TrafficLightAttention.RED
            or s.modality
            in (
                SlotEpistemicModality.UNKNOWN_ABSTAINED_SPECIFY,
                SlotEpistemicModality.REGIME_III_OPEN_WORLD_O,
            )
            for s in resolved_slots
        )

        return SchedulePreservingSpecCluster(
            cluster_id=proposal.cluster_id,
            lexorank_block_order=LexoRank.from_index(cluster_index).key,
            item_letter_label=item_letter_label,
            family_id=family.family_id,
            family_display_title=family.display_title,
            leaflet_enclosure_code=family.leaflet_enclosure_code,
            morphology=family.morphology.value,
            selected_model_code=winning_code,
            admissible_cone_codes=admissible_cone,
            resolved_slots=tuple(resolved_slots),
            safety_veto_passed=cone_eval.feasible_in_cone,
            requires_engineer_red_hold=needs_red_hold,
            premise_constraint_hash=cone_eval.premise_hash.digest_hex,
            cegar_tombstones=tuple(accumulated_tombstones),
            schedule_rows=tuple(final_rows),
            synonym_translation_trace=tuple(synonym_traces),
            edge_relaxation_trace=tuple(relaxation_steps),
        )

    @classmethod
    def _enumerate_admissible_cone_codes(
        cls,
        family: FamilyOntologySchema,
        working_tokens: dict[str, str],
        winning_code: str,
        fluid_name: str,
        eff_temp_c: Decimal | None,
        eff_pressure_bar: Decimal | None,
        eff_sg: Decimal | None,
        requires_exd: bool,
        compat_rules: tuple[FluidMaterialCompatibilityRule, ...],
        edges: tuple[DirectedOntologyEdge, ...],
        cfg: CognitiveAttentionPolicy,
        subgrammars: dict[str, tuple[GrammarSlotNode, ...]] | None = None,
        intrinsic_safety_disposition: str | None = None,
        zone_directive: ZoneAndWettedEvaluationDirective | None = None,
        modifier_rules: tuple[DeclarativeModifierRule, ...] = (),
    ) -> tuple[str, ...]:
        cone: list[str] = [winning_code]
        moc_slot_id, _ = cls._find_material_slot_and_value(family, working_tokens)
        moc_slot = next((s for s in family.host_slots if s.slot_id == moc_slot_id), None)
        if moc_slot is None:
            return tuple(cone)

        ordered_slots = sorted(family.host_slots, key=lambda s: LexoRank(s.lexorank_order))
        has_exd = cls._candidate_has_capability(
            family, working_tokens, cfg.hazardous_capability_flag, subgrammars=subgrammars
        )
        for opt in moc_slot.options:
            if opt.is_open_world_escape and family.preference_order.prefer_standard_over_open_world_o:
                continue
            cand_mat = opt.material_tag or opt.display_specification
            res = CoupledPhysicsConeEvaluator.evaluate(
                family=family,
                candidate_model_code=f"{family.prefix_token}-{opt.code_token}",
                wetted_material=cand_mat,
                fluid_name=fluid_name,
                operating_temp_c=eff_temp_c,
                operating_pressure_bar=eff_pressure_bar,
                fluid_sg=eff_sg,
                requires_hazardous_exd=requires_exd,
                candidate_has_exd=(has_exd or not requires_exd),
                coupled_peer_ok=True,
                compat_rules=compat_rules,
                edges=edges,
                intrinsic_safety_disposition=intrinsic_safety_disposition,
                zone_directive=zone_directive,
                modifier_rules=modifier_rules,
            )
            if res.feasible_in_cone:
                alt_tokens = dict(working_tokens)
                alt_tokens[moc_slot.slot_id] = opt.code_token
                parts = [family.prefix_token] if family.prefix_token else []
                for s_node in ordered_slots:
                    if s_node.slot_kind == SlotKind.CONTINUOUS_SCHEDULE_DIM:
                        continue
                    parts.append(alt_tokens.get(s_node.slot_id, s_node.default_code_token or opt.code_token))
                alt_code = family.delimiter.join(parts) if family.delimiter is not None else "-".join(parts)
                if alt_code not in cone:
                    cone.append(alt_code)
        return tuple(cone)


# LEASE-QDS41-PREFIX-FRAME-REEXPORT: FourZoneAttentionFrame is re-exported canonically from shared_kernel.
PromptCacheAttentionFrame = PrefixInvariantAttentionFrame
InstrumentTagScheduleCompactor = SchedulePreservingCompactor
SchedulePreservingSubRowCompactor = SchedulePreservingCompactor
CounterexampleGuidedConfigurationSynthesizer = HermeticCegarSynthesizer
HermeticCEGARLoop = HermeticCegarSynthesizer

__all__: tuple[str, ...] = (
    "CognitiveAttentionPolicy",
    "CounterexampleGuidedConfigurationSynthesizer",
    "FourZoneAttentionFrame",
    "HermeticCEGARLoop",
    "HermeticCegarSynthesizer",
    "InstrumentTagScheduleCompactor",
    "LiftedClusterProposal",
    "MATERIAL_SEMANTIC_ROLES",
    "PrefixInvariantAttentionFrame",
    "PromptCacheAttentionFrame",
    "PrunedDualGraphSlice",
    "RawTagRequirement",
    "SchedulePreservingCompactor",
    "SchedulePreservingSubRowCompactor",
)

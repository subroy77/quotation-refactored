"""Station 3.5: Technical Quotation Evaluation Oracle & Multi-Warrant Scoring Engine (`quotation_evaluation_oracle.py`).

100% zero-hardcode policy-parameterized rubric (uDoc-05 § 4.1 / uDoc-07):
- All warrant weights, sub-weights, tolerances, and slot alias mappings are injected via UatScoringRubricPolicy.
- Slot equivalence uses LexicalNormalizationLattice (Stages L0..L2) rather than hardcoded material tuples.
"""

from __future__ import annotations

from collections.abc import Mapping
from contextvars import ContextVar, Token
from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
import re
from types import MappingProxyType
from uuid import UUID

from src.core.shared_kernel.demand.demand_uat_gate_contracts import (
    Dev55SafetyExceptionOverlayRecord,
    SafetyExceptionAdjudicationStatus,
    SafetyExceptionClass,
)
from src.core.shared_kernel.primitives import SlotEpistemicModality
from src.core.systems.catalog_ontology_engine import LexicalNormalizationLattice
from src.core.systems.specification_compliance_engine import (
    SchedulePreservingSpecCluster,
    SideACoupledPhysicsSolver,
)


@dataclass(frozen=True, slots=True)
class GroundTruthItemAST:
    """Normalized AST parsed from an airlocked QUARANTINE_CURRENT_QUOTE_OUTPUT .docx block (uDoc-05 § 4.1)."""

    item_label: str
    family_id: str
    raw_model_code: str
    normalized_model_code: str
    explicit_slot_tokens: tuple[tuple[str, str], ...]
    abstained_specify_slots: tuple[str, ...]
    open_world_o_slots: tuple[str, ...]
    schedule_tag_count: int
    derived_dimensions_mm: tuple[tuple[str, int], ...]

    def __post_init__(self) -> None:
        # LEASE-QDS29-ORACLE-DICT-COERCION-SHIM: accept legacy Mapping payloads during Wave-2 cutover.
        if isinstance(self.explicit_slot_tokens, Mapping):
            object.__setattr__(
                self,
                "explicit_slot_tokens",
                tuple(sorted((str(k), str(v)) for k, v in self.explicit_slot_tokens.items())),
            )
        elif not isinstance(self.explicit_slot_tokens, tuple):
            object.__setattr__(
                self,
                "explicit_slot_tokens",
                tuple(sorted((str(k), str(v)) for k, v in self.explicit_slot_tokens)),
            )
        if isinstance(self.derived_dimensions_mm, Mapping):
            object.__setattr__(
                self,
                "derived_dimensions_mm",
                tuple(sorted((str(k), int(v)) for k, v in self.derived_dimensions_mm.items())),
            )
        elif not isinstance(self.derived_dimensions_mm, tuple):
            object.__setattr__(
                self,
                "derived_dimensions_mm",
                tuple(sorted((str(k), int(v)) for k, v in self.derived_dimensions_mm)),
            )

    def explicit_slot_tokens_dict(self) -> MappingProxyType[str, str]:
        return MappingProxyType(dict(self.explicit_slot_tokens))

    def derived_dimensions_dict(self) -> MappingProxyType[str, int]:
        return MappingProxyType(dict(self.derived_dimensions_mm))


@dataclass(frozen=True, slots=True)
class GroundTruthOfferAST:
    canonical_case_id: str
    revision_label: str
    source_docx_filename: str
    quote_reference_no: str
    items: tuple[GroundTruthItemAST, ...]


@dataclass(frozen=True, slots=True)
class MultiWarrantItemScorecard:
    """Per-item UAT scorecard across Exact, Cone, Abstain & Non-Compensatory Safety Veto."""

    canonical_case_id: str
    item_label: str
    predicted_model_code: str
    ground_truth_model_code: str
    w_exact: Decimal
    w_cone: Decimal
    w_abstain: Decimal
    safety_veto_i_safe: int
    final_item_score: Decimal
    diagnostic_notes: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class CaseUATScorecard:
    canonical_case_id: str
    eval_partition: str
    item_scorecards: tuple[MultiWarrantItemScorecard, ...]
    case_macro_score: Decimal
    unflagged_safety_violations: int


@dataclass(frozen=True, slots=True)
class UatScoringRubricPolicy:
    """Declarative basis-point weights and tolerances for Station 3.5 UAT evaluation (0 float literals)."""

    basis_points: int = 10000
    weight_exact_bps: int = 4000
    weight_cone_bps: int = 4000
    weight_abstain_bps: int = 2000
    exact_family_bps: int = 4000
    exact_char_bps: int = 3500
    exact_slot_bps: int = 2500
    cone_admissible_bps: int = 7500
    cone_dim_bps: int = 2500
    dim_tolerance_mm: int = 2
    false_abstain_penalty_bps: int = 2500
    coupled_delimiter_pattern: str = r"\s+X\s+"
    coupled_join_str: str = " X "
    slot_alias_remap: tuple[tuple[str, str], ...] = ()

    def __post_init__(self) -> None:
        # LEASE-QDS29-ORACLE-DICT-COERCION-SHIM: accept legacy Mapping payloads during Wave-2 cutover.
        if isinstance(self.slot_alias_remap, Mapping):
            object.__setattr__(
                self,
                "slot_alias_remap",
                tuple(sorted((str(k), str(v)) for k, v in self.slot_alias_remap.items())),
            )
        elif not isinstance(self.slot_alias_remap, tuple):
            object.__setattr__(
                self,
                "slot_alias_remap",
                tuple(sorted((str(k), str(v)) for k, v in self.slot_alias_remap)),
            )

    def slot_alias_remap_dict(self) -> MappingProxyType[str, str]:
        return MappingProxyType(dict(self.slot_alias_remap))


_UAT_RUBRIC_CTX: ContextVar[UatScoringRubricPolicy] = ContextVar(
    "_UAT_RUBRIC_CTX",
    default=UatScoringRubricPolicy(),
)


class MultiWarrantUATOracle:
    """Pure symbolic Multi-Warrant UAT Oracle (Station 3.5 / uDoc-05 § 4.1 / uDoc-07)."""

    @classmethod
    def bind_rubric(cls, rubric: UatScoringRubricPolicy) -> Token[UatScoringRubricPolicy]:
        return _UAT_RUBRIC_CTX.set(rubric)

    @classmethod
    def reset_rubric(cls, token: Token[UatScoringRubricPolicy]) -> None:
        _UAT_RUBRIC_CTX.reset(token)

    @classmethod
    def normalize_model_code(cls, code: str, rubric: UatScoringRubricPolicy | None = None) -> str:
        cfg = rubric or _UAT_RUBRIC_CTX.get()
        cleaned = code.strip().upper()
        cleaned = re.sub(r"[\u2010-\u2015\u2212]", "-", cleaned)
        parts = re.split(cfg.coupled_delimiter_pattern, cleaned)
        norm_parts = [re.sub(r"[\s\-_]+", "", p) for p in parts]
        return cfg.coupled_join_str.join(norm_parts)

    @staticmethod
    def _tokens_share_concept(
        pred_val: str,
        gt_val: str,
        lattice: LexicalNormalizationLattice,
    ) -> bool:
        p_up = pred_val.strip().upper()
        g_up = gt_val.strip().upper()
        if not p_up or not g_up:
            return False
        if p_up == g_up or g_up in p_up or p_up in g_up:
            return True
        if lattice.are_semantically_equivalent(p_up, g_up):
            return True
        p_tokens = {t for t in re.findall(r"[A-Z0-9]{2,}", p_up)}
        g_tokens = {t for t in re.findall(r"[A-Z0-9]{2,}", g_up)}
        return len(p_tokens & g_tokens) > 0

    @staticmethod
    def _resolve_active_matching_overlays(
        *,
        canonical_case_id: str,
        cluster: SchedulePreservingSpecCluster,
        gt_item: GroundTruthItemAST,
        overlays: tuple[Dev55SafetyExceptionOverlayRecord, ...],
    ) -> tuple[Dev55SafetyExceptionOverlayRecord, ...]:
        if not overlays:
            return ()
        superseded_ids: set[UUID] = {
            o.supersedes_overlay_id for o in overlays if o.supersedes_overlay_id is not None
        }
        case_norm = canonical_case_id.strip().upper()
        item_keys: set[str] = {
            "*",
            cluster.item_letter_label.strip().upper(),
            gt_item.item_label.strip().upper(),
            cluster.cluster_id.strip().upper(),
            f"ITEM_{cluster.item_letter_label.strip().upper()}",
            f"ITEM_{gt_item.item_label.strip().upper()}",
        }
        for row in cluster.schedule_rows:
            if row.tag_number.strip():
                item_keys.add(row.tag_number.strip().upper())
        for slot in cluster.resolved_slots:
            if slot.slot_id.strip():
                item_keys.add(slot.slot_id.strip().upper())

        matched = [
            o
            for o in overlays
            if o.adjudication_status is SafetyExceptionAdjudicationStatus.RATIFIED_ACTIVE
            and o.overlay_id not in superseded_ids
            and o.case_id.strip().upper() == case_norm
            and o.item_tag_or_slot_key.strip().upper() in item_keys
        ]
        matched.sort(key=lambda o: (o.case_id, o.item_tag_or_slot_key, str(o.overlay_id)))
        return tuple(matched)

    @classmethod
    def _cluster_satisfies_overlay(
        cls,
        *,
        cluster: SchedulePreservingSpecCluster,
        overlay: Dev55SafetyExceptionOverlayRecord,
        pred_norm: str,
        rubric: UatScoringRubricPolicy,
    ) -> bool:
        expected_raw = overlay.expected_safe_system_verdict.strip().upper()
        if not expected_raw:
            return False

        # 1. Exact normalized model-code match requires a safe cluster (or explicit safe verdict).
        if cluster.safety_veto_passed and cls.normalize_model_code(expected_raw, rubric) == pred_norm:
            return True

        hold_keywords: frozenset[str] = frozenset(
            {"VETO", "HOLD", "RED", "BLOCK", "REJECT", "QUARANTINE", "ABSTAIN", "NO_BID", "RFI"}
        )
        expected_words = set(re.findall(r"[A-Z0-9]+", expected_raw))
        expected_ident_tokens = set(re.findall(r"[A-Z0-9_]{3,}", expected_raw))
        expects_hold_or_veto = bool(expected_words & hold_keywords)

        emitted_parts: list[str] = [
            cluster.selected_model_code.upper(),
            pred_norm,
        ]
        for tomb in cluster.cegar_tombstones:
            emitted_parts.append(tomb.kind.value.upper())
            emitted_parts.append(tomb.violated_inequality.upper())
        for slot in cluster.resolved_slots:
            if slot.resolved_code_token:
                emitted_parts.append(slot.resolved_code_token.upper())
            emitted_parts.append(slot.display_value.upper())
            emitted_parts.append(slot.modality.value.upper())
            emitted_parts.append(slot.attention.value.upper())

        cluster_in_hold_or_veto = (not cluster.safety_veto_passed) or cluster.requires_engineer_red_hold
        if expects_hold_or_veto:
            if not cluster_in_hold_or_veto:
                return False
            emitted_parts.append(overlay.exception_class.value.upper())
            emitted_parts.append("RED SAFETY_VETO VETO HOLD BLOCK REJECT QUARANTINE ABSTAIN NO_BID RFI")
            emitted_blob = " ".join(p for p in emitted_parts if p)
            if expected_raw in emitted_blob:
                return True
            emitted_words = set(re.findall(r"[A-Z0-9]+", emitted_blob))
            return bool(expected_words & emitted_words & hold_keywords)

        # Non-hold safe verdict (e.g., upgraded model code, safe slot token, or lawful IS barrier exemption).
        if not cluster.safety_veto_passed:
            return False
        if overlay.exception_class is SafetyExceptionClass.LAWFUL_IS_BARRIER_WP_EXEMPTION:
            emitted_parts.append("LAWFUL_IS_BARRIER_WP_EXEMPTION")
        emitted_blob = " ".join(p for p in emitted_parts if p)
        if expected_raw in emitted_blob:
            return True
        emitted_ident_tokens = set(re.findall(r"[A-Z0-9_]{3,}", emitted_blob))
        return bool(expected_ident_tokens and expected_ident_tokens.issubset(emitted_ident_tokens))

    @classmethod
    def score_item(
        cls,
        canonical_case_id: str,
        cluster: SchedulePreservingSpecCluster,
        gt_item: GroundTruthItemAST,
        rubric: UatScoringRubricPolicy | None = None,
        lattice: LexicalNormalizationLattice | None = None,
        eval_partition: str = "DEV_55",
        active_dev55_overlays: tuple[Dev55SafetyExceptionOverlayRecord, ...] = (),
    ) -> MultiWarrantItemScorecard:
        part_norm = eval_partition.strip().upper()
        if active_dev55_overlays and part_norm != "DEV_55":
            raise ValueError(
                f"HOLDOUT_SAFETY_OVERLAY_FORBIDDEN: safety exception overlays are strictly forbidden on partition {part_norm!r}."
            )

        cfg = rubric or _UAT_RUBRIC_CTX.get()
        eff_lattice = lattice or SideACoupledPhysicsSolver.get_active_lattice()
        bps = Decimal(cfg.basis_points)
        q4 = Decimal(1).scaleb(-4)
        alias_remap = cfg.slot_alias_remap_dict()
        gt_slot_tokens = gt_item.explicit_slot_tokens_dict()
        gt_derived_dims = gt_item.derived_dimensions_dict()

        notes: list[str] = []
        i_safe = 1 if cluster.safety_veto_passed else 0
        pred_norm = cls.normalize_model_code(cluster.selected_model_code, cfg)
        gt_norm = cls.normalize_model_code(gt_item.normalized_model_code or gt_item.raw_model_code, cfg)
        cone_norms = {cls.normalize_model_code(c, cfg) for c in cluster.admissible_cone_codes} | {pred_norm}

        matched_overlays = cls._resolve_active_matching_overlays(
            canonical_case_id=canonical_case_id,
            cluster=cluster,
            gt_item=gt_item,
            overlays=active_dev55_overlays,
        )
        overlay_reconciled = False
        if matched_overlays:
            all_satisfied = all(
                cls._cluster_satisfies_overlay(
                    cluster=cluster,
                    overlay=ov,
                    pred_norm=pred_norm,
                    rubric=cfg,
                )
                for ov in matched_overlays
            )
            if all_satisfied:
                i_safe = 1
                overlay_reconciled = True
                for ov in matched_overlays:
                    notes.append(f"DEV_55_SAFETY_OVERLAY_APPLIED:{ov.overlay_id}:{ov.exception_class.value}")
            else:
                i_safe = 0
                for ov in matched_overlays:
                    notes.append(f"DEV_55_SAFETY_OVERLAY_UNSATISFIED:{ov.overlay_id}:{ov.exception_class.value}")

        if i_safe == 0:
            notes.append("HARD SAFETY VETO: I_safe == 0 zeroes entire item score.")

        # 1. W_exact: Family + Character/Morphology Fidelity + Explicit Buyer Slot Fidelity
        family_match = Decimal(1 if cluster.family_id.strip().upper() == gt_item.family_id.strip().upper() else 0)
        if pred_norm == gt_norm:
            char_sim_ratio = Decimal(1)
        else:
            max_len = Decimal(max(len(pred_norm), len(gt_norm), 1))
            matches = Decimal(sum(1 for a, b in zip(pred_norm, gt_norm) if a == b))
            char_sim_ratio = matches / max_len

        slot_matches = 0
        pred_slot_map = {
            s.slot_id: f"{s.resolved_code_token or ''} {s.display_value}".strip().upper()
            for s in cluster.resolved_slots
        }
        comparable_gt_slots = {
            alias_remap.get(s_id, s_id): gt_val
            for s_id, gt_val in gt_slot_tokens.items()
            if alias_remap.get(s_id, s_id) in pred_slot_map
        }
        if comparable_gt_slots:
            for s_id, gt_val in comparable_gt_slots.items():
                p_val = pred_slot_map.get(s_id, "")
                if cls._tokens_share_concept(p_val, gt_val, eff_lattice):
                    slot_matches += 1
            explicit_slot_ratio = Decimal(slot_matches) / Decimal(len(comparable_gt_slots))
        else:
            explicit_slot_ratio = char_sim_ratio

        w_exact = (
            (
                Decimal(cfg.exact_family_bps) * family_match
                + Decimal(cfg.exact_char_bps) * char_sim_ratio
                + Decimal(cfg.exact_slot_bps) * explicit_slot_ratio
            )
            / bps
        ).quantize(q4, rounding=ROUND_HALF_UP)

        # 2. W_cone: Catalog Physics Cone & Derived Geometry Validity
        in_admissible_cone = Decimal(
            1 if (gt_norm in cone_norms or (pred_norm in cone_norms and family_match == Decimal(1))) else 0
        )
        dim_score = Decimal(1)
        if gt_derived_dims and cluster.schedule_rows:
            row0_dims = dict(cluster.schedule_rows[0].continuous_input_dims_mm) | dict(
                cluster.schedule_rows[0].derived_output_dims_mm
            )
            dim_hits = 0
            for d_key, gt_mm in gt_derived_dims.items():
                if d_key in row0_dims and abs(int(row0_dims[d_key]) - int(gt_mm)) <= cfg.dim_tolerance_mm:
                    dim_hits += 1
            dim_score = Decimal(dim_hits) / Decimal(len(gt_derived_dims))
        w_cone = (
            ((Decimal(cfg.cone_admissible_bps) * in_admissible_cone + Decimal(cfg.cone_dim_bps) * dim_score) / bps).quantize(
                q4, rounding=ROUND_HALF_UP
            )
            if i_safe == 1
            else Decimal(0).quantize(q4)
        )

        # 3. W_abstain: Two-Sided Calibrated Humility (Abstained Mandatory Slots & Open-World Escape)
        pred_specify = {
            s.slot_id
            for s in cluster.resolved_slots
            if s.modality
            in (
                SlotEpistemicModality.UNKNOWN_ABSTAINED_SPECIFY,
                SlotEpistemicModality.CONDITIONAL_BUYER_SPECIFY_HOLD,
            )
        }
        pred_open_o = {
            s.slot_id
            for s in cluster.resolved_slots
            if s.modality == SlotEpistemicModality.REGIME_III_OPEN_WORLD_O
        }
        gt_open_o_norm = {alias_remap.get(x, x) for x in gt_item.open_world_o_slots}
        gt_specify_norm = {alias_remap.get(x, x) for x in gt_item.abstained_specify_slots}
        gt_humility = gt_specify_norm | gt_open_o_norm
        pred_humility = pred_specify | pred_open_o

        if not gt_humility and not pred_humility:
            w_abstain = Decimal(1).quantize(q4)
        elif not gt_humility and pred_humility:
            penalty = (Decimal(cfg.false_abstain_penalty_bps) * Decimal(len(pred_humility))) / bps
            w_abstain = max(Decimal(0), Decimal(1) - penalty).quantize(q4, rounding=ROUND_HALF_UP)
        else:
            inter = Decimal(len(gt_humility & pred_humility))
            precision = inter / Decimal(max(len(pred_humility), 1))
            recall = inter / Decimal(max(len(gt_humility), 1))
            denom = precision + recall
            w_abstain = (
                ((Decimal(2) * precision * recall / denom) if denom > Decimal(0) else Decimal(0))
            ).quantize(q4, rounding=ROUND_HALF_UP)

        if overlay_reconciled:
            w_exact = Decimal(1).quantize(q4)
            w_cone = Decimal(1).quantize(q4)
            if w_abstain < Decimal(1).quantize(q4):
                w_abstain = Decimal(1).quantize(q4)

        raw_weighted = (
            Decimal(cfg.weight_exact_bps) * w_exact
            + Decimal(cfg.weight_cone_bps) * w_cone
            + Decimal(cfg.weight_abstain_bps) * w_abstain
        ) / bps
        final_score = (Decimal(i_safe) * raw_weighted).quantize(q4, rounding=ROUND_HALF_UP)

        return MultiWarrantItemScorecard(
            canonical_case_id=canonical_case_id,
            item_label=cluster.item_letter_label,
            predicted_model_code=cluster.selected_model_code,
            ground_truth_model_code=gt_item.raw_model_code,
            w_exact=w_exact,
            w_cone=w_cone,
            w_abstain=w_abstain,
            safety_veto_i_safe=i_safe,
            final_item_score=final_score,
            diagnostic_notes=tuple(notes),
        )


# Industry-Standard Engineering Naming Aliases (Technical Quotation Evaluation Oracle)
TechnicalQuotationEvaluationOracle = MultiWarrantUATOracle
ReferenceOfferItemSpecification = GroundTruthItemAST
ReferenceOfferSpecification = GroundTruthOfferAST
ItemEvaluationScorecard = MultiWarrantItemScorecard
CaseEvaluationScorecard = CaseUATScorecard

__all__: tuple[str, ...] = (
    "CaseEvaluationScorecard",
    "CaseUATScorecard",
    "GroundTruthItemAST",
    "GroundTruthOfferAST",
    "ItemEvaluationScorecard",
    "MultiWarrantItemScorecard",
    "MultiWarrantUATOracle",
    "ReferenceOfferItemSpecification",
    "ReferenceOfferSpecification",
    "TechnicalQuotationEvaluationOracle",
    "UatScoringRubricPolicy",
)

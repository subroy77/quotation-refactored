"""Pure Core Hexagon `6`-Variant Corpus Morphology AST & `Gate G2` `20`-Sample Bijective Prover (`Q-SS-04`).

Coordinates (`RULE-03`):
- [Row 2: System of Intelligence + Row 5: System of Compliance x Col 1: Pure Python Bijective AST & Prover]
- Is It a Sidecar?: NO (`0` cloud/DB SDKs, `0` IEEE-754 floats, `0` tenant nouns; enforced by `FG-01` & `FG-09`).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from itertools import product
from types import MappingProxyType
from typing import Callable, Mapping, Sequence

from src.core.contexts.catalog_stewardship.ontology_and_morphology.semilattice_reducer import (
    SpatialProvenanceRef,
    canonical_json_sha256,
)
from src.core.shared_kernel.supply.supply_variability_contracts import (
    CoPrintedFamilyDiscriminator,
    MatrixCellConsultFactoryEscapeError,
    MatrixCellCoupledAccessoryRequiredError,
    MatrixCellDisposition,
    MatrixCellInfeasibleError,
    MorphologyVariabilityContractError,
    MorphologyVariabilityErrorCode,
    TabularMatrixCellSpec,
    TabularMatrixSelectorAst,
    TranslationLexiconEntry,
)


class CorpusMorphologyArchetype(StrEnum):
    """Seven empirical ordering morphologies across industrial instrument catalogs (`Q-SS-04` + `Q-SS-43`)."""

    M1_POSITIONAL_SLOT_CHAIN = "M1_POSITIONAL_SLOT_CHAIN"
    M2_DISCRETE_CATALOG_SKU = "M2_DISCRETE_CATALOG_SKU"
    M3_ETO_QUESTIONNAIRE_SYSTEM = "M3_ETO_QUESTIONNAIRE_SYSTEM"
    M4_COUPLED_PEER_ASSEMBLY = "M4_COUPLED_PEER_ASSEMBLY"
    M5_BRANCHING_HOST_SUBGRAMMAR = "M5_BRANCHING_HOST_SUBGRAMMAR"
    M6_PARTNER_OEM_TUPLE_REF = "M6_PARTNER_OEM_TUPLE_REF"
    M7_TABULAR_MATRIX_SELECTOR = "M7_TABULAR_MATRIX_SELECTOR"


class MorphologyAntiCheatViolationError(ValueError):
    """Raised if `use_common_host_slots` or `fallback_text_synth_enabled` is enabled (`Q-SS-04`)."""


@dataclass(frozen=True, slots=True)
class MorphologySlotOptionAst:
    """Single printed code option inside a positional or branching slot."""

    code_token: str
    display_label: str
    provenance: SpatialProvenanceRef | None = None

    def to_dict(self) -> dict[str, object]:
        return {
            "code_token": self.code_token,
            "display_label": self.display_label,
            "provenance": self.provenance.to_dict() if self.provenance is not None else None,
        }


@dataclass(frozen=True, slots=True)
class MorphologySlotAst:
    """Ordered slot inside `M1`, `M4`, or `M5` morphology ASTs."""

    slot_id: str
    lexorank_order: str
    slot_label: str
    options: tuple[MorphologySlotOptionAst, ...]
    is_branch_discriminator: bool = False
    branch_tail_slots: Mapping[str, tuple["MorphologySlotAst", ...]] = field(
        default_factory=lambda: MappingProxyType({})
    )

    def __post_init__(self) -> None:
        frozen_tails = MappingProxyType(
            {str(k): tuple(v) for k, v in self.branch_tail_slots.items()}
        )
        object.__setattr__(self, "branch_tail_slots", frozen_tails)

    def to_dict(self) -> dict[str, object]:
        return {
            "slot_id": self.slot_id,
            "lexorank_order": self.lexorank_order,
            "slot_label": self.slot_label,
            "options": [o.to_dict() for o in self.options],
            "is_branch_discriminator": self.is_branch_discriminator,
            "branch_tail_slots": {
                k: [s.to_dict() for s in tail] for k, tail in self.branch_tail_slots.items()
            },
        }


@dataclass(frozen=True, slots=True)
class DiscreteCatalogSkuAst:
    """Enumerated fixed catalog SKU code (`M2_DISCRETE_CATALOG_SKU` / `M6_PARTNER_OEM_TUPLE_REF`)."""

    sku_code: str
    description: str
    attributes: Mapping[str, str] = field(default_factory=lambda: MappingProxyType({}))
    provenance: SpatialProvenanceRef | None = None

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "attributes",
            MappingProxyType({str(k): str(v) for k, v in self.attributes.items()}),
        )

    def to_dict(self) -> dict[str, object]:
        return {
            "sku_code": self.sku_code,
            "description": self.description,
            "attributes": dict(self.attributes),
            "provenance": self.provenance.to_dict() if self.provenance is not None else None,
        }


@dataclass(frozen=True, slots=True)
class EtoQuestionnaireFieldAst:
    """Structured engineering questionnaire parameter (`M3_ETO_QUESTIONNAIRE_SYSTEM`)."""

    field_id: str
    question_label: str
    allowed_values: tuple[str, ...]
    mandatory: bool = True

    def to_dict(self) -> dict[str, object]:
        return {
            "field_id": self.field_id,
            "question_label": self.question_label,
            "allowed_values": list(self.allowed_values),
            "mandatory": self.mandatory,
        }


@dataclass(frozen=True, slots=True)
class CompiledFamilyMorphologyAst:
    """Self-contained morphology-faithful family AST (`Q-SS-04`)."""

    family_code: str
    variant_partition_key: str
    display_title: str
    authority_tier: str
    morphology_archetype: CorpusMorphologyArchetype
    printed_prefix_token: str
    slot_delimiter: str = "-"
    coupled_join_operator: str = " X "
    use_common_host_slots: bool = False
    fallback_text_synth_enabled: bool = False
    slots: tuple[MorphologySlotAst, ...] = ()
    peer_family_code: str | None = None
    peer_prefix_token: str | None = None
    peer_slots: tuple[MorphologySlotAst, ...] = ()
    discrete_skus: tuple[DiscreteCatalogSkuAst, ...] = ()
    eto_fields: tuple[EtoQuestionnaireFieldAst, ...] = ()
    primary_provenance: SpatialProvenanceRef | None = None
    tabular_matrix: TabularMatrixSelectorAst | None = None
    co_print_discriminator: CoPrintedFamilyDiscriminator | None = None
    translation_lexicon: tuple[TranslationLexiconEntry, ...] = ()

    def __post_init__(self) -> None:
        if self.use_common_host_slots or self.fallback_text_synth_enabled:
            raise MorphologyAntiCheatViolationError(
                f"MORPHOLOGY_ANTI_CHEAT_VIOLATION: family '{self.family_code}' enabled "
                f"use_common_host_slots={self.use_common_host_slots} or "
                f"fallback_text_synth_enabled={self.fallback_text_synth_enabled}."
            )
        if self.morphology_archetype is CorpusMorphologyArchetype.M7_TABULAR_MATRIX_SELECTOR and self.tabular_matrix is None:
            raise ValueError(
                f"M7_TABULAR_MATRIX_SELECTOR family '{self.family_code}' requires non-None tabular_matrix."
            )
        if self.morphology_archetype is not CorpusMorphologyArchetype.M7_TABULAR_MATRIX_SELECTOR and self.tabular_matrix is not None:
            raise ValueError(
                f"Non-M7 family '{self.family_code}' cannot carry tabular_matrix."
            )

    @property
    def ast_sha256(self) -> str:
        return canonical_json_sha256(self.to_dict(include_hash=False))

    def to_dict(self, *, include_hash: bool = True) -> dict[str, object]:
        payload: dict[str, object] = {
            "family_code": self.family_code,
            "variant_partition_key": self.variant_partition_key,
            "display_title": self.display_title,
            "authority_tier": self.authority_tier,
            "morphology_archetype": self.morphology_archetype.value,
            "printed_prefix_token": self.printed_prefix_token,
            "slot_delimiter": self.slot_delimiter,
            "coupled_join_operator": self.coupled_join_operator,
            "use_common_host_slots": self.use_common_host_slots,
            "fallback_text_synth_enabled": self.fallback_text_synth_enabled,
            "slots": [s.to_dict() for s in self.slots],
            "peer_family_code": self.peer_family_code,
            "peer_prefix_token": self.peer_prefix_token,
            "peer_slots": [s.to_dict() for s in self.peer_slots],
            "discrete_skus": [k.to_dict() for k in self.discrete_skus],
            "eto_fields": [f.to_dict() for f in self.eto_fields],
            "primary_provenance": (
                self.primary_provenance.to_dict() if self.primary_provenance is not None else None
            ),
            "co_print_discriminator": (
                {
                    "discriminator_anchor_id": self.co_print_discriminator.discriminator_anchor_id,
                    "page_number": self.co_print_discriminator.page_number,
                    "axis": self.co_print_discriminator.axis.value,
                    "include_tokens": list(self.co_print_discriminator.include_tokens),
                    "exclude_tokens": list(self.co_print_discriminator.exclude_tokens),
                }
                if self.co_print_discriminator is not None
                else None
            ),
            "tabular_matrix_axis_names": list(self.tabular_matrix.axis_names) if self.tabular_matrix else None,
            "translation_lexicon_count": len(self.translation_lexicon),
        }
        if include_hash:
            payload["ast_sha256"] = canonical_json_sha256(payload)
        return payload


@dataclass(frozen=True, slots=True)
class GateG2SampleWitness:
    """Single witness case inside the `20`-sample `Gate G2` bijective round-trip proof."""

    sample_index: int
    source_assignment: Mapping[str, str]
    encoded_representation: str
    parsed_assignment: Mapping[str, str]
    matched: bool

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "source_assignment",
            MappingProxyType({str(k): str(v) for k, v in self.source_assignment.items()}),
        )
        object.__setattr__(
            self,
            "parsed_assignment",
            MappingProxyType({str(k): str(v) for k, v in self.parsed_assignment.items()}),
        )

    def to_dict(self) -> dict[str, object]:
        return {
            "sample_index": self.sample_index,
            "source_assignment": dict(self.source_assignment),
            "encoded_representation": self.encoded_representation,
            "parsed_assignment": dict(self.parsed_assignment),
            "matched": self.matched,
        }


@dataclass(frozen=True, slots=True)
class GateG2BijectiveProofReport:
    """`Gate G2` `AST -> ModelCode -> Parser -> AST` round-trip proof report (`Q-SS-04`)."""

    family_code: str
    morphology_archetype: CorpusMorphologyArchetype
    total_samples: int
    passed_samples: int
    passed: bool
    samples: tuple[GateG2SampleWitness, ...]

    def to_dict(self) -> dict[str, object]:
        return {
            "family_code": self.family_code,
            "morphology_archetype": self.morphology_archetype.value,
            "total_samples": self.total_samples,
            "passed_samples": self.passed_samples,
            "passed": self.passed,
            "samples": [s.to_dict() for s in self.samples],
        }


def _encode_m1(ast: CompiledFamilyMorphologyAst, assignment: Mapping[str, str]) -> str:
    parts = [ast.printed_prefix_token]
    for slot in ast.slots:
        parts.append(assignment[slot.slot_id])
    return ast.slot_delimiter.join(parts)


def _consume_slot_chain(
    slots: Sequence[MorphologySlotAst],
    remainder: str,
    delimiter: str,
) -> tuple[dict[str, str], str]:
    cursor = remainder
    out: dict[str, str] = {}
    for idx, slot in enumerate(slots):
        if idx > 0:
            if delimiter and not cursor.startswith(delimiter):
                raise ValueError(f"Expected delimiter '{delimiter}' before slot '{slot.slot_id}' in '{remainder}'.")
            cursor = cursor[len(delimiter) :]
        ordered_opts = sorted(slot.options, key=lambda o: len(o.code_token), reverse=True)
        matched_tok: str | None = None
        for opt in ordered_opts:
            cand = opt.code_token
            if not cursor.startswith(cand):
                continue
            after = cursor[len(cand) :]
            if after == "" or (delimiter and after.startswith(delimiter)) or not delimiter:
                matched_tok = cand
                cursor = after
                break
        if matched_tok is None:
            raise ValueError(f"No valid option matched slot '{slot.slot_id}' at '{cursor}'.")
        out[slot.slot_id] = matched_tok
    return out, cursor


def _parse_m1(ast: CompiledFamilyMorphologyAst, encoded: str) -> dict[str, str]:
    pref = ast.printed_prefix_token
    delim = ast.slot_delimiter
    if not ast.slots:
        if encoded != pref:
            raise ValueError(f"M1 exact prefix mismatch on '{encoded}'.")
        return {}
    head = f"{pref}{delim}"
    if not encoded.startswith(head):
        raise ValueError(f"M1 prefix mismatch on '{encoded}' (expected '{head}').")
    out, trailing = _consume_slot_chain(ast.slots, encoded[len(head) :], delim)
    if trailing != "":
        raise ValueError(f"M1 unconsumed trailing tokens '{trailing}' in '{encoded}'.")
    return out


def _encode_m2_or_m6(ast: CompiledFamilyMorphologyAst, assignment: Mapping[str, str]) -> str:
    sku = assignment["sku_code"]
    unit_tag = assignment.get("unit_tag", "")
    return f"{sku}::{unit_tag}" if unit_tag else sku


def _parse_m2_or_m6(ast: CompiledFamilyMorphologyAst, encoded: str) -> dict[str, str]:
    sku_part, has_sep, unit_tag = encoded.partition("::")
    valid_skus = {s.sku_code for s in ast.discrete_skus}
    if sku_part not in valid_skus:
        raise ValueError(f"Unknown discrete SKU '{sku_part}' for '{ast.family_code}'.")
    out = {"sku_code": sku_part}
    if has_sep:
        out["unit_tag"] = unit_tag
    return out


def _encode_m3(ast: CompiledFamilyMorphologyAst, assignment: Mapping[str, str]) -> str:
    kv_pairs = [f"{f.field_id}={assignment[f.field_id]}" for f in ast.eto_fields]
    return f"ETO[{ast.printed_prefix_token}|" + ";".join(kv_pairs) + "]"


def _parse_m3(ast: CompiledFamilyMorphologyAst, encoded: str) -> dict[str, str]:
    header = f"ETO[{ast.printed_prefix_token}|"
    if not encoded.startswith(header) or not encoded.endswith("]"):
        raise ValueError(f"Invalid M3 ETO envelope '{encoded}'.")
    body = encoded[len(header) : -1]
    kv_map: dict[str, str] = {}
    for item in body.split(";"):
        k, sep, v = item.partition("=")
        if not sep:
            raise ValueError(f"Malformed M3 field '{item}'.")
        kv_map[k] = v
    out: dict[str, str] = {}
    for f in ast.eto_fields:
        val = kv_map.get(f.field_id, "")
        if val not in set(f.allowed_values):
            raise ValueError(f"Invalid M3 value '{val}' for '{f.field_id}'.")
        out[f.field_id] = val
    return out


def _encode_m4(ast: CompiledFamilyMorphologyAst, assignment: Mapping[str, str]) -> str:
    host_parts = [ast.printed_prefix_token, *(assignment[s.slot_id] for s in ast.slots)]
    peer_pref = ast.peer_prefix_token or (ast.peer_family_code or "PEER")
    peer_parts = [peer_pref, *(assignment[f"peer.{s.slot_id}"] for s in ast.peer_slots)]
    return (
        ast.slot_delimiter.join(host_parts)
        + ast.coupled_join_operator
        + ast.slot_delimiter.join(peer_parts)
    )


def _parse_m4(ast: CompiledFamilyMorphologyAst, encoded: str) -> dict[str, str]:
    host_str, sep, peer_str = encoded.partition(ast.coupled_join_operator)
    if not sep:
        raise ValueError(f"Missing coupled operator '{ast.coupled_join_operator}' in '{encoded}'.")
    out = _parse_m1(ast, host_str)
    peer_pref = ast.peer_prefix_token or (ast.peer_family_code or "PEER")
    delim = ast.slot_delimiter
    if not ast.peer_slots:
        if peer_str != peer_pref:
            raise ValueError(f"M4 peer prefix mismatch on '{peer_str}'.")
        return out
    peer_head = f"{peer_pref}{delim}"
    if not peer_str.startswith(peer_head):
        raise ValueError(f"M4 peer prefix mismatch on '{peer_str}'.")
    peer_map, trailing = _consume_slot_chain(ast.peer_slots, peer_str[len(peer_head) :], delim)
    if trailing != "":
        raise ValueError(f"M4 peer trailing tokens '{trailing}' in '{peer_str}'.")
    for k, v in peer_map.items():
        out[f"peer.{k}"] = v
    return out


def _encode_m5(ast: CompiledFamilyMorphologyAst, assignment: Mapping[str, str]) -> str:
    parts = [ast.printed_prefix_token]
    tail_slots: tuple[MorphologySlotAst, ...] = ()
    for slot in ast.slots:
        chosen = assignment[slot.slot_id]
        parts.append(chosen)
        if slot.is_branch_discriminator:
            tail_slots = slot.branch_tail_slots.get(chosen, ())
    for t_slot in tail_slots:
        parts.append(assignment[t_slot.slot_id])
    return ast.slot_delimiter.join(parts)


def _parse_m5(ast: CompiledFamilyMorphologyAst, encoded: str) -> dict[str, str]:
    pref = ast.printed_prefix_token
    delim = ast.slot_delimiter
    if not ast.slots:
        if encoded != pref:
            raise ValueError(f"M5 prefix mismatch on '{encoded}'.")
        return {}
    head = f"{pref}{delim}"
    if not encoded.startswith(head):
        raise ValueError(f"M5 prefix mismatch on '{encoded}'.")
    host_map, rem = _consume_slot_chain(ast.slots, encoded[len(head) :], delim)
    tail_slots: tuple[MorphologySlotAst, ...] = ()
    for slot in ast.slots:
        if slot.is_branch_discriminator:
            chosen = host_map[slot.slot_id]
            tail_slots = slot.branch_tail_slots.get(chosen, ())
            break
    if tail_slots:
        if delim and not rem.startswith(delim):
            raise ValueError(f"M5 missing branch delimiter in '{encoded}'.")
        rem_body = rem[len(delim) :] if delim else rem
        tail_map, trailing = _consume_slot_chain(tail_slots, rem_body, delim)
        if trailing != "":
            raise ValueError(f"M5 trailing tokens '{trailing}' in '{encoded}'.")
        host_map.update(tail_map)
    elif rem != "":
        raise ValueError(f"M5 unexpected tail '{rem}' in '{encoded}'.")
    return host_map


def _encode_m7(ast: CompiledFamilyMorphologyAst, assignment: Mapping[str, str]) -> str:
    if ast.tabular_matrix is None:
        raise ValueError(f"M7 family '{ast.family_code}' lacks tabular_matrix.")
    coord = tuple(assignment[name] for name in ast.tabular_matrix.axis_names)
    cell = ast.tabular_matrix.cell_by_coordinate().get(coord)
    is_coupled = cell is not None and cell.disposition is MatrixCellDisposition.COUPLED_ACCESSORY_REQUIRED
    return encode_m7_matrix_coordinate(
        ast.tabular_matrix,
        assignment,
        coupled_peer_present=is_coupled,
    )


def _parse_m7(ast: CompiledFamilyMorphologyAst, encoded: str) -> dict[str, str]:
    if ast.tabular_matrix is None:
        raise ValueError(f"M7 family '{ast.family_code}' lacks tabular_matrix.")
    return parse_m7_matrix_sku(ast.tabular_matrix, encoded)


def _sample_m7(ast: CompiledFamilyMorphologyAst, count: int) -> list[dict[str, str]]:
    if ast.tabular_matrix is None:
        return []
    return list(sample_m7_feasible_assignments(ast.tabular_matrix, sample_target=count))


_ENCODER_DISPATCH: Mapping[
    CorpusMorphologyArchetype, Callable[[CompiledFamilyMorphologyAst, Mapping[str, str]], str]
] = MappingProxyType(
    {
        CorpusMorphologyArchetype.M1_POSITIONAL_SLOT_CHAIN: _encode_m1,
        CorpusMorphologyArchetype.M2_DISCRETE_CATALOG_SKU: _encode_m2_or_m6,
        CorpusMorphologyArchetype.M3_ETO_QUESTIONNAIRE_SYSTEM: _encode_m3,
        CorpusMorphologyArchetype.M4_COUPLED_PEER_ASSEMBLY: _encode_m4,
        CorpusMorphologyArchetype.M5_BRANCHING_HOST_SUBGRAMMAR: _encode_m5,
        CorpusMorphologyArchetype.M6_PARTNER_OEM_TUPLE_REF: _encode_m2_or_m6,
        CorpusMorphologyArchetype.M7_TABULAR_MATRIX_SELECTOR: _encode_m7,
    }
)

_PARSER_DISPATCH: Mapping[
    CorpusMorphologyArchetype, Callable[[CompiledFamilyMorphologyAst, str], dict[str, str]]
] = MappingProxyType(
    {
        CorpusMorphologyArchetype.M1_POSITIONAL_SLOT_CHAIN: _parse_m1,
        CorpusMorphologyArchetype.M2_DISCRETE_CATALOG_SKU: _parse_m2_or_m6,
        CorpusMorphologyArchetype.M3_ETO_QUESTIONNAIRE_SYSTEM: _parse_m3,
        CorpusMorphologyArchetype.M4_COUPLED_PEER_ASSEMBLY: _parse_m4,
        CorpusMorphologyArchetype.M5_BRANCHING_HOST_SUBGRAMMAR: _parse_m5,
        CorpusMorphologyArchetype.M6_PARTNER_OEM_TUPLE_REF: _parse_m2_or_m6,
        CorpusMorphologyArchetype.M7_TABULAR_MATRIX_SELECTOR: _parse_m7,
    }
)


def encode_ast_assignment_to_model_code(
    ast: CompiledFamilyMorphologyAst,
    assignment: Mapping[str, str],
) -> str:
    """Deterministically encodes an AST slot/SKU/questionnaire assignment into its canonical representation."""
    return _ENCODER_DISPATCH[ast.morphology_archetype](ast, assignment)


def parse_model_code_to_ast_assignment(
    ast: CompiledFamilyMorphologyAst,
    encoded_representation: str,
) -> dict[str, str]:
    """Deterministically parses a canonical model code / ETO envelope back into its AST assignment."""
    return _PARSER_DISPATCH[ast.morphology_archetype](ast, encoded_representation)


def _generate_slot_cartesian_samples(
    slots: Sequence[MorphologySlotAst],
    limit: int,
) -> list[dict[str, str]]:
    if not slots:
        return [{}]
    option_lists = [[o.code_token for o in s.options] for s in slots]
    if any(not opts for opts in option_lists):
        return []
    out: list[dict[str, str]] = []
    for combo in product(*option_lists):
        out.append({s.slot_id: tok for s, tok in zip(slots, combo)})
        if len(out) >= limit:
            break
    return out


def _sample_m1(ast: CompiledFamilyMorphologyAst, count: int) -> list[dict[str, str]]:
    if not ast.slots:
        return []
    return _generate_slot_cartesian_samples(ast.slots, count)


def _sample_m2_or_m6(ast: CompiledFamilyMorphologyAst, count: int) -> list[dict[str, str]]:
    if not ast.discrete_skus:
        return []
    unit_tags = ("", "MM", "PCT", "BAR", "DEG_C", "M3_HR", "KG_HR", "MA")
    out: list[dict[str, str]] = []
    for ut in unit_tags:
        for sku in ast.discrete_skus:
            row = {"sku_code": sku.sku_code}
            if ut:
                row["unit_tag"] = ut
            out.append(row)
            if len(out) >= count:
                return out
    return out


def _sample_m3(ast: CompiledFamilyMorphologyAst, count: int) -> list[dict[str, str]]:
    if not ast.eto_fields:
        return []
    val_lists = [list(f.allowed_values) for f in ast.eto_fields]
    if any(not vals for vals in val_lists):
        return []
    out: list[dict[str, str]] = []
    for combo in product(*val_lists):
        out.append({f.field_id: val for f, val in zip(ast.eto_fields, combo)})
        if len(out) >= count:
            break
    return out


def _sample_m4(ast: CompiledFamilyMorphologyAst, count: int) -> list[dict[str, str]]:
    if not ast.slots and not ast.peer_slots:
        return []
    host_samples = _generate_slot_cartesian_samples(ast.slots, count)
    peer_samples = _generate_slot_cartesian_samples(ast.peer_slots, count)
    out: list[dict[str, str]] = []
    for h in host_samples:
        for p in peer_samples:
            merged = dict(h)
            for pk, pv in p.items():
                merged[f"peer.{pk}"] = pv
            out.append(merged)
            if len(out) >= count:
                return out
    return out


def _sample_m5(ast: CompiledFamilyMorphologyAst, count: int) -> list[dict[str, str]]:
    if not ast.slots:
        return []
    disc_slots = [s for s in ast.slots if s.is_branch_discriminator]
    if not disc_slots:
        return _generate_slot_cartesian_samples(ast.slots, count)
    disc = disc_slots[0]
    base_non_disc = [s for s in ast.slots if not s.is_branch_discriminator]
    base_samples = _generate_slot_cartesian_samples(base_non_disc, count)
    out: list[dict[str, str]] = []
    for d_opt in disc.options:
        tails = disc.branch_tail_slots.get(d_opt.code_token, ())
        tail_samples = _generate_slot_cartesian_samples(tails, count)
        for b_row in base_samples:
            for t_row in tail_samples:
                merged = dict(b_row)
                merged[disc.slot_id] = d_opt.code_token
                merged.update(t_row)
                out.append(merged)
                if len(out) >= count:
                    return out
    return out


_SAMPLER_DISPATCH: Mapping[
    CorpusMorphologyArchetype, Callable[[CompiledFamilyMorphologyAst, int], list[dict[str, str]]]
] = MappingProxyType(
    {
        CorpusMorphologyArchetype.M1_POSITIONAL_SLOT_CHAIN: _sample_m1,
        CorpusMorphologyArchetype.M2_DISCRETE_CATALOG_SKU: _sample_m2_or_m6,
        CorpusMorphologyArchetype.M3_ETO_QUESTIONNAIRE_SYSTEM: _sample_m3,
        CorpusMorphologyArchetype.M4_COUPLED_PEER_ASSEMBLY: _sample_m4,
        CorpusMorphologyArchetype.M5_BRANCHING_HOST_SUBGRAMMAR: _sample_m5,
        CorpusMorphologyArchetype.M6_PARTNER_OEM_TUPLE_REF: _sample_m2_or_m6,
        CorpusMorphologyArchetype.M7_TABULAR_MATRIX_SELECTOR: _sample_m7,
    }
)


@dataclass(frozen=True, slots=True)
class M7MatrixGateG2AuditReport:
    family_code: str
    total_cartesian_cells: int
    feasible_cells_tested: int
    feasible_cells_passed: int
    infeasible_cells_rejected: int
    escape_cells_routed: int
    coupled_cells_verified: int
    passed: bool
    failure_codes: tuple[str, ...] = ()


def encode_m7_matrix_coordinate(
    matrix: TabularMatrixSelectorAst,
    assignment: Mapping[str, str],
    *,
    coupled_peer_present: bool = False,
) -> str:
    coord = tuple(assignment[name] for name in matrix.axis_names)
    cell = matrix.cell_by_coordinate().get(coord)
    if cell is None:
        raise MorphologyVariabilityContractError(
            MorphologyVariabilityErrorCode.MATRIX_CELL_COORDINATE_OUT_OF_DOMAIN,
            f"{coord!r}.",
        )
    if cell.disposition is MatrixCellDisposition.INFEASIBLE_BLANK:
        raise MatrixCellInfeasibleError(coord)
    if cell.disposition is MatrixCellDisposition.CONSULT_FACTORY_ESCAPE:
        raise MatrixCellConsultFactoryEscapeError(coord, cell.escape_reason_code or "UNSPECIFIED")
    if cell.disposition is MatrixCellDisposition.COUPLED_ACCESSORY_REQUIRED:
        if not coupled_peer_present:
            raise MatrixCellCoupledAccessoryRequiredError(coord, cell.coupled_peer_family_code or "UNSPECIFIED")
        return cell.canonical_orderable_sku or ""
    return cell.canonical_orderable_sku or ""


def parse_m7_matrix_sku(matrix: TabularMatrixSelectorAst, encoded_sku: str) -> dict[str, str]:
    for cell in matrix.feasible_orderable_cells():
        if cell.canonical_orderable_sku == encoded_sku:
            return {n: v for n, v in zip(matrix.axis_names, cell.axis_coordinate, strict=True)}
    raise MorphologyVariabilityContractError(MorphologyVariabilityErrorCode.MATRIX_SKU_UNKNOWN, f"'{encoded_sku}'.")


def sample_m7_feasible_assignments(
    matrix: TabularMatrixSelectorAst,
    sample_target: int = 20,
) -> tuple[dict[str, str], ...]:
    feasible = matrix.feasible_orderable_cells()
    if not feasible:
        return ()
    limit = max(1, sample_target)
    if len(feasible) <= limit:
        selected: tuple[TabularMatrixCellSpec, ...] = feasible
    elif limit == 1:
        selected = (feasible[0],)
    else:
        span = len(feasible) - 1
        denom = limit - 1
        selected = tuple(feasible[(i * span) // denom] for i in range(limit))
    return tuple({n: v for n, v in zip(matrix.axis_names, c.axis_coordinate, strict=True)} for c in selected)


def verify_m7_matrix_gate_g2(matrix: TabularMatrixSelectorAst, *, sample_target: int = 20) -> M7MatrixGateG2AuditReport:
    failures: list[str] = []
    cell_map = matrix.cell_by_coordinate()
    assignments = sample_m7_feasible_assignments(matrix, sample_target=sample_target)
    passed_ok = 0
    for assign in assignments:
        coord = tuple(assign[name] for name in matrix.axis_names)
        cell = cell_map[coord]
        try:
            is_coupled = cell.disposition is MatrixCellDisposition.COUPLED_ACCESSORY_REQUIRED
            sku = encode_m7_matrix_coordinate(matrix, assign, coupled_peer_present=is_coupled)
            if parse_m7_matrix_sku(matrix, sku) == assign:
                passed_ok += 1
            else:
                failures.append(f"BIJECTION_MISMATCH:{assign!r}")
        except Exception as exc:
            failures.append(f"FEASIBLE_ERROR:{exc}")
    infeasible_ok = 0
    escape_ok = 0
    coupled_ok = 0
    for cell in matrix.cells:
        assign = {n: v for n, v in zip(matrix.axis_names, cell.axis_coordinate, strict=True)}
        if cell.disposition is MatrixCellDisposition.INFEASIBLE_BLANK:
            try:
                encode_m7_matrix_coordinate(matrix, assign)
                failures.append(f"INFEASIBLE_NOT_REJECTED:{cell.axis_coordinate!r}")
            except MatrixCellInfeasibleError:
                infeasible_ok += 1
        elif cell.disposition is MatrixCellDisposition.CONSULT_FACTORY_ESCAPE:
            try:
                encode_m7_matrix_coordinate(matrix, assign)
                failures.append(f"ESCAPE_NOT_ROUTED:{cell.axis_coordinate!r}")
            except MatrixCellConsultFactoryEscapeError:
                escape_ok += 1
        elif cell.disposition is MatrixCellDisposition.COUPLED_ACCESSORY_REQUIRED:
            missing_peer_rejected = False
            try:
                encode_m7_matrix_coordinate(matrix, assign, coupled_peer_present=False)
                failures.append(f"COUPLED_MISSING_PEER_NOT_REJECTED:{cell.axis_coordinate!r}")
            except MatrixCellCoupledAccessoryRequiredError:
                missing_peer_rejected = True
            if missing_peer_rejected:
                sku = encode_m7_matrix_coordinate(matrix, assign, coupled_peer_present=True)
                if parse_m7_matrix_sku(matrix, sku) == assign:
                    coupled_ok += 1
                else:
                    failures.append(f"COUPLED_BIJECTION_MISMATCH:{cell.axis_coordinate!r}")
    return M7MatrixGateG2AuditReport(
        family_code=matrix.family_code,
        total_cartesian_cells=len(matrix.cells),
        feasible_cells_tested=len(assignments),
        feasible_cells_passed=passed_ok,
        infeasible_cells_rejected=infeasible_ok,
        escape_cells_routed=escape_ok,
        coupled_cells_verified=coupled_ok,
        passed=(not failures and passed_ok == len(assignments) and len(assignments) >= 1),
        failure_codes=tuple(failures),
    )


@dataclass(frozen=True, slots=True)
class CoPrintSiblingProjection:
    family_code: str
    source_artifact_sha256: str
    display_title: str
    option_fingerprint_sha256: str
    discriminator: CoPrintedFamilyDiscriminator | None


def verify_coprint_sibling_distinctness(siblings: tuple[CoPrintSiblingProjection, ...]) -> tuple[bool, tuple[str, ...]]:
    by_art: dict[str, list[CoPrintSiblingProjection]] = {}
    for item in siblings:
        by_art.setdefault(item.source_artifact_sha256, []).append(item)
    violations: list[str] = []
    ec = MorphologyVariabilityErrorCode
    for art_sha, group in by_art.items():
        if len(group) < 2:
            continue
        titles: dict[str, str] = {}
        projs: dict[str, str] = {}
        disc_keys: dict[tuple[str, str, tuple[int, int, int, int] | None], str] = {}
        for fam in group:
            if fam.discriminator is None:
                violations.append(f"{ec.COPRINT_DISCRIMINATOR_MISSING.value}:{fam.family_code}@{art_sha[:12]}")
            else:
                box = fam.discriminator.discriminator_bbox_bps
                box_key = (box.x0_bps, box.y0_bps, box.x1_bps, box.y1_bps) if box is not None else None
                dkey = (
                    fam.discriminator.axis.value,
                    fam.discriminator.canonical_discriminator_value(),
                    box_key,
                )
                if dkey in disc_keys:
                    violations.append(
                        f"{ec.COPRINT_SIBLING_DUPLICATE_DISCRIMINATOR.value}:{disc_keys[dkey]}=={fam.family_code}"
                    )
                else:
                    disc_keys[dkey] = fam.family_code
            nt = " ".join(fam.display_title.strip().upper().split())
            if nt in titles:
                violations.append(f"{ec.COPRINT_SIBLING_DUPLICATE_TITLE.value}:{titles[nt]}=={fam.family_code}")
            else:
                titles[nt] = fam.family_code
            if fam.option_fingerprint_sha256 in projs:
                violations.append(
                    f"{ec.COPRINT_SIBLING_DUPLICATE_PROJECTION.value}:{projs[fam.option_fingerprint_sha256]}=={fam.family_code}"
                )
            else:
                projs[fam.option_fingerprint_sha256] = fam.family_code
    return (not violations, tuple(violations))


def prove_morphology_bijection_gate_g2(
    ast: CompiledFamilyMorphologyAst,
    *,
    sample_target: int = 20,
) -> GateG2BijectiveProofReport:
    """Runs `Gate G2`: `20`-sample `AST -> ModelCode -> Parser -> AST` bijective round-trip verification."""
    target = max(1, int(sample_target))
    base_pool = _SAMPLER_DISPATCH[ast.morphology_archetype](ast, target)
    if not base_pool:
        return GateG2BijectiveProofReport(
            family_code=ast.family_code,
            morphology_archetype=ast.morphology_archetype,
            total_samples=target,
            passed_samples=0,
            passed=False,
            samples=(),
        )

    witnesses: list[GateG2SampleWitness] = []
    passed_cnt = 0
    for idx in range(target):
        src_assign = dict(base_pool[idx % len(base_pool)])
        try:
            encoded = encode_ast_assignment_to_model_code(ast, src_assign)
            parsed = parse_model_code_to_ast_assignment(ast, encoded)
            matched = parsed == src_assign
        except Exception as exc:
            encoded = f"<ENCODE_OR_PARSE_ERROR:{exc}>"
            parsed = {}
            matched = False
        if matched:
            passed_cnt += 1
        witnesses.append(
            GateG2SampleWitness(
                sample_index=idx + 1,
                source_assignment=src_assign,
                encoded_representation=encoded,
                parsed_assignment=parsed,
                matched=matched,
            )
        )

    return GateG2BijectiveProofReport(
        family_code=ast.family_code,
        morphology_archetype=ast.morphology_archetype,
        total_samples=target,
        passed_samples=passed_cnt,
        passed=(passed_cnt == target),
        samples=tuple(witnesses),
    )

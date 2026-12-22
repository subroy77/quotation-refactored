"""Pure Core Hexagon Multimodal Visual Perception, 4-Trigger Sieve & SoM Binder (`Q-SS-14`).

Coordinates (`RULE-03`):
- [Row 2: System of Intelligence + Row 5: System of Compliance x Col 1: Pure Python 3.12 Stdlib]
- Is It a Sidecar?: NO (`0` external SDKs, `0` Pillow/Azure imports, `0` floats, `0` tenant/domain strings).
- Includes `CLASH-01` fix: case-insensitive `active_authority_domains_mask` normalization across
  `t_grammar`, `t_physics`, `t_geometry`, `t_statutory`, and `t_enclosure` so `C4_MARKET_COMPENDIUM`
  (`t_marketing` only) skips at `0` VLM tokens while `C1..C3` brochures never silently skip!
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
import hashlib
from uuid import UUID

from src.core.contexts.catalog_stewardship.ingestion.spatial_anchors import BPS_MAX, BPS_MIN, NormalizedBBoxBps
from src.core.shared_kernel.supply.supply_variability_contracts import CoPrintedFamilyDiscriminator

CROP_CONTEXT_MARGIN_BPS: int = 250
OPTICAL_CONFIDENCE_FLOOR_BPS: int = 9500
MAX_LOUPE_SUBCROP_TURNS: int = 2

STRUCTURAL_EXTRACTION_DOMAIN_KEYS_LOWER: frozenset[str] = frozenset(
    {
        "t_grammar",
        "t_physics",
        "t_geometry",
        "t_statutory",
        "t_enclosure",
    }
)

ORDERING_HEADER_LEXEMES: tuple[str, ...] = (
    "how to order",
    "model identification",
    "ordering information",
    "ordering code",
    "model selection",
    "selection code",
)

CAD_AND_WIRING_LEXEMES: tuple[str, ...] = (
    "mm",
    "pcd",
    "nb",
    "nps",
    "ø",
    "dia",
    "flange",
    "bore",
    "din",
    "ansi",
    "nema",
    "ip65",
    "ip67",
    "relay",
    "barrier",
    "terminal",
    "wiring",
)


class VisionTriggerKind(StrEnum):
    V1_ORDERING_BOX_TREE = "V1_ORDERING_BOX_TREE"
    V2_CAD_OR_WIRING_FIGURE = "V2_CAD_OR_WIRING_FIGURE"
    V3_COMPLEX_OR_LOWCONF_TABLE = "V3_COMPLEX_OR_LOWCONF_TABLE"
    V4_OPTICAL_OVERRIDE_PAGE = "V4_OPTICAL_OVERRIDE_PAGE"


class VisionSpecialistRole(StrEnum):
    AGENT_2A_ORDERING_AND_TABLE = "AGENT_2A_ORDERING_AND_TABLE"
    AGENT_2B_CAD_AND_SCHEMATIC = "AGENT_2B_CAD_AND_SCHEMATIC"


class VisionPerceptionStatus(StrEnum):
    VERIFIED_SOM_BOUND = "VERIFIED_SOM_BOUND"
    QUARANTINED_VISUAL_AMBIGUITY = "QUARANTINED_VISUAL_AMBIGUITY"
    QUARANTINED_SOM_INVARIANT_VIOLATION = "QUARANTINED_SOM_INVARIANT_VIOLATION"
    QUARANTINED_VLM_REFUSAL_OR_TRUNCATION = "QUARANTINED_VLM_REFUSAL_OR_TRUNCATION"


@dataclass(frozen=True, slots=True)
class CachedPass2ABlockDigest:
    anchor_id: UUID
    unit_index: int
    unit_sha256: str
    block_lexorank: str
    anchor_kind: str
    bbox_bps: NormalizedBBoxBps
    optical_conf_bps: int
    has_merged_spans: bool
    has_footnote_marker: bool
    is_footnote_definition: bool
    text_preview: str
    is_active_anchor: bool = True


@dataclass(frozen=True, slots=True)
class SomFiducialStake:
    som_id: str
    anchor_id: UUID
    unit_sha256: str
    block_lexorank: str
    sub_span_ref: str | None
    bbox_bps: NormalizedBBoxBps
    ocr_text: str
    optical_conf_bps: int

    def to_dict(self) -> dict[str, object]:
        return {
            "som_id": self.som_id,
            "anchor_id": str(self.anchor_id),
            "unit_sha256": self.unit_sha256,
            "block_lexorank": self.block_lexorank,
            "sub_span_ref": self.sub_span_ref,
            "bbox_bps": {
                "x0_bps": self.bbox_bps.x0_bps,
                "y0_bps": self.bbox_bps.y0_bps,
                "x1_bps": self.bbox_bps.x1_bps,
                "y1_bps": self.bbox_bps.y1_bps,
            },
            "ocr_text": self.ocr_text,
            "optical_conf_bps": self.optical_conf_bps,
        }


@dataclass(frozen=True, slots=True)
class EscalatedVisionRegionTask:
    unit_index: int
    unit_sha256: str
    specialist_role: VisionSpecialistRole
    trigger_kind: VisionTriggerKind
    padded_crop_bbox_bps: NormalizedBBoxBps
    masked_exclusion_bboxes_bps: tuple[NormalizedBBoxBps, ...]
    coupled_footnote_blocks: tuple[CachedPass2ABlockDigest, ...]
    som_stakes: tuple[SomFiducialStake, ...]


@dataclass(frozen=True, slots=True)
class VisualSlotBoxEdge:
    branch_prefix: str
    slot_position: int
    box_header_label: str
    is_fixed_char_width: bool
    delimiter_literal: str
    option_tokens: tuple[str, ...]
    footnote_clauses: tuple[str, ...]
    observed_family_headers: tuple[str, ...]
    cited_som_ids: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class VisualTableCellGroup:
    table_title: str
    column_header_path: tuple[str, ...]
    row_key_tokens: tuple[str, ...]
    cell_literal: str
    footnote_clauses: tuple[str, ...]
    observed_family_headers: tuple[str, ...]
    cited_som_ids: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class VisualOrderingAndTableTopologyIR:
    printed_root_prefixes: tuple[str, ...]
    slot_box_edges: tuple[VisualSlotBoxEdge, ...]
    merged_table_cells: tuple[VisualTableCellGroup, ...]
    has_illegible_glyph_ambiguity: bool
    ambiguity_notes: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class VisualCadDimensionOrLoopEdge:
    observation_kind: str
    lhs_symbol: str
    relation_operator: str
    rhs_expression_tokens: tuple[str, ...]
    unit_literal: str | None
    mounting_or_zone_note: str | None
    observed_family_headers: tuple[str, ...]
    cited_som_ids: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class VisualCadAndWiringObservationIR:
    observations: tuple[VisualCadDimensionOrLoopEdge, ...]
    has_illegible_glyph_ambiguity: bool
    ambiguity_notes: tuple[str, ...]


def pad_bbox_bps(box: NormalizedBBoxBps, margin_bps: int = CROP_CONTEXT_MARGIN_BPS) -> NormalizedBBoxBps:
    return NormalizedBBoxBps(
        x0_bps=max(BPS_MIN, box.x0_bps - margin_bps),
        y0_bps=max(BPS_MIN, box.y0_bps - margin_bps),
        x1_bps=min(BPS_MAX, box.x1_bps + margin_bps),
        y1_bps=min(BPS_MAX, box.y1_bps + margin_bps),
    )


def should_skip_slice_guild_at_zero_tokens(
    *,
    c_tier: str,
    slice_role: str,
    active_authority_domains_mask: Sequence[str],
    reordered_only: bool,
) -> bool:
    """Short-circuits `C4_MARKET_COMPENDIUM` and `reordered_only` cover-shifts at `0` VLM tokens (`CLASH-01`)."""
    if reordered_only:
        return True
    c_up = c_tier.strip().upper()
    r_up = slice_role.strip().upper()
    if c_up in ("C4", "TIER_C4_OVERVIEW_COMPENDIUM", "C4_MARKET_COMPENDIUM") or r_up.startswith("C4_"):
        return True
    normalized_mask = {str(d).strip().lower() for d in active_authority_domains_mask if str(d).strip()}
    if not normalized_mask:
        # Default C1/C2/C3 slices with empty explicit mask still hold structural authority
        return False
    return not bool(STRUCTURAL_EXTRACTION_DOMAIN_KEYS_LOWER & normalized_mask)


def select_escalated_vision_tasks(
    *,
    slice_unit_indices: tuple[int, ...],
    dirty_unit_hashes: frozenset[str],
    active_authority_domains_mask: tuple[str, ...],
    reordered_only: bool,
    optical_override_unit_hashes: frozenset[str],
    slice_blocks: Sequence[CachedPass2ABlockDigest],
    stakes_by_anchor_id: Mapping[UUID, tuple[SomFiducialStake, ...]],
    c_tier: str = "TIER_C1_PRIMARY",
    slice_role: str = "C1_GENERATIVE_MASTER",
    stratum_beta_cad_lexemes: Sequence[str] = (),
) -> tuple[EscalatedVisionRegionTask, ...]:
    """< 1 ms CPU Escalation Sieve enforcing C4, reordered_only, is_active_anchor (`CLASH-06`) & V1..V4 rules."""
    if should_skip_slice_guild_at_zero_tokens(
        c_tier=c_tier,
        slice_role=slice_role,
        active_authority_domains_mask=active_authority_domains_mask,
        reordered_only=reordered_only,
    ):
        return ()

    effective_cad_lexemes = tuple(CAD_AND_WIRING_LEXEMES) + tuple(
        str(tok).strip().lower() for tok in stratum_beta_cad_lexemes if str(tok).strip()
    )
    valid_units = frozenset(slice_unit_indices)
    active_blocks = [b for b in slice_blocks if b.is_active_anchor and b.unit_index in valid_units]
    slice_footnotes = tuple(b for b in active_blocks if b.is_footnote_definition)
    dirty_blocks = [
        b for b in active_blocks if (not dirty_unit_hashes or b.unit_sha256 in dirty_unit_hashes)
    ]

    cad_bboxes_by_unit: dict[int, list[NormalizedBBoxBps]] = {}
    for b in dirty_blocks:
        low = b.text_preview.lower()
        if b.anchor_kind == "PDF_FIGURE_CALLOUT" and any(tok in low for tok in effective_cad_lexemes):
            cad_bboxes_by_unit.setdefault(b.unit_index, []).append(b.bbox_bps)

    tasks: list[EscalatedVisionRegionTask] = []
    for b in dirty_blocks:
        low = b.text_preview.lower()
        stakes = tuple(stakes_by_anchor_id.get(b.anchor_id, ()))
        is_ordering = b.anchor_kind == "PDF_ORDERING_BOX" or any(h in low for h in ORDERING_HEADER_LEXEMES)
        is_cad = b.anchor_kind == "PDF_FIGURE_CALLOUT" and any(tok in low for tok in effective_cad_lexemes)
        is_opt_override = b.unit_sha256 in optical_override_unit_hashes
        is_complex_table = b.anchor_kind == "PDF_SPEC_TABLE" and (
            b.optical_conf_bps < OPTICAL_CONFIDENCE_FLOOR_BPS
            or b.has_merged_spans
            or b.has_footnote_marker
        )

        if is_ordering:
            tasks.append(
                EscalatedVisionRegionTask(
                    unit_index=b.unit_index,
                    unit_sha256=b.unit_sha256,
                    specialist_role=VisionSpecialistRole.AGENT_2A_ORDERING_AND_TABLE,
                    trigger_kind=VisionTriggerKind.V1_ORDERING_BOX_TREE,
                    padded_crop_bbox_bps=pad_bbox_bps(b.bbox_bps),
                    masked_exclusion_bboxes_bps=tuple(cad_bboxes_by_unit.get(b.unit_index, ())),
                    coupled_footnote_blocks=slice_footnotes,
                    som_stakes=stakes,
                )
            )
        elif is_cad:
            tasks.append(
                EscalatedVisionRegionTask(
                    unit_index=b.unit_index,
                    unit_sha256=b.unit_sha256,
                    specialist_role=VisionSpecialistRole.AGENT_2B_CAD_AND_SCHEMATIC,
                    trigger_kind=VisionTriggerKind.V2_CAD_OR_WIRING_FIGURE,
                    padded_crop_bbox_bps=pad_bbox_bps(b.bbox_bps),
                    masked_exclusion_bboxes_bps=(),
                    coupled_footnote_blocks=(),
                    som_stakes=stakes,
                )
            )
        elif is_opt_override or is_complex_table:
            trig = (
                VisionTriggerKind.V4_OPTICAL_OVERRIDE_PAGE
                if is_opt_override
                else VisionTriggerKind.V3_COMPLEX_OR_LOWCONF_TABLE
            )
            tasks.append(
                EscalatedVisionRegionTask(
                    unit_index=b.unit_index,
                    unit_sha256=b.unit_sha256,
                    specialist_role=VisionSpecialistRole.AGENT_2A_ORDERING_AND_TABLE,
                    trigger_kind=trig,
                    padded_crop_bbox_bps=pad_bbox_bps(b.bbox_bps),
                    masked_exclusion_bboxes_bps=(),
                    coupled_footnote_blocks=slice_footnotes,
                    som_stakes=stakes,
                )
            )
    return tuple(tasks)


def filter_topology_ir_for_co_printed_family(
    topology_ir: VisualOrderingAndTableTopologyIR,
    *,
    target_family_code: str,
    family_selector_hint: str | None,
    coprint_discriminator: CoPrintedFamilyDiscriminator | None = None,
) -> VisualOrderingAndTableTopologyIR:
    """Filters shared page-neutral `.vlm.json.zst` perceptions to the active co-printed family at Rs. 0."""
    target_up = target_family_code.strip().upper()
    hint_tokens = {
        tok.strip().upper()
        for tok in (family_selector_hint or "").replace(",", " ").replace("|", " ").split()
        if len(tok.strip()) >= 2
    }
    accepted_headers = {target_up} | (hint_tokens if target_up in hint_tokens else set())
    excluded_headers: set[str] = set()
    if coprint_discriminator is not None:
        accepted_headers |= {tok.strip().upper() for tok in coprint_discriminator.include_tokens if tok.strip()}
        excluded_headers |= {tok.strip().upper() for tok in coprint_discriminator.exclude_tokens if tok.strip()}

    def _matches_headers(observed: tuple[str, ...]) -> bool:
        if not observed:
            return True
        obs_up = {h.strip().upper() for h in observed if h.strip()}
        if not obs_up:
            return True
        if excluded_headers and (obs_up & excluded_headers) and not (obs_up & accepted_headers):
            return False
        return bool(obs_up & accepted_headers)

    filtered_slots = tuple(e for e in topology_ir.slot_box_edges if _matches_headers(e.observed_family_headers))
    filtered_cells = tuple(c for c in topology_ir.merged_table_cells if _matches_headers(c.observed_family_headers))
    filtered_prefixes = tuple(
        p for p in topology_ir.printed_root_prefixes if p.strip().upper() == target_up or not topology_ir.printed_root_prefixes
    ) or (target_up,)
    return VisualOrderingAndTableTopologyIR(
        printed_root_prefixes=filtered_prefixes,
        slot_box_edges=filtered_slots,
        merged_table_cells=filtered_cells,
        has_illegible_glyph_ambiguity=topology_ir.has_illegible_glyph_ambiguity,
        ambiguity_notes=topology_ir.ambiguity_notes,
    )


def bind_and_verify_som_citations(
    cited_som_ids: Sequence[str],
    valid_stakes: Sequence[SomFiducialStake],
    fallback_figure_anchor_id: UUID | None = None,
) -> tuple[VisionPerceptionStatus, tuple[UUID, ...]]:
    """Symbolic SoM post-gate: zero free-hand coordinates; quarantines phantom SoM tags."""
    stake_map = {s.som_id: s.anchor_id for s in valid_stakes}
    if not cited_som_ids:
        if fallback_figure_anchor_id is not None:
            return (VisionPerceptionStatus.VERIFIED_SOM_BOUND, (fallback_figure_anchor_id,))
        return (VisionPerceptionStatus.QUARANTINED_SOM_INVARIANT_VIOLATION, ())

    resolved: list[UUID] = []
    for sid in cited_som_ids:
        aid = stake_map.get(sid)
        if aid is None:
            return (VisionPerceptionStatus.QUARANTINED_SOM_INVARIANT_VIOLATION, ())
        if aid not in resolved:
            resolved.append(aid)
    return (VisionPerceptionStatus.VERIFIED_SOM_BOUND, tuple(resolved))


def compute_page_neutral_vision_cache_key(
    *,
    unit_sha256: str,
    engine_fingerprint: str,
    normalizer_version: int,
    crop_bbox: NormalizedBBoxBps,
    footnote_hashes: Sequence[str],
    specialist_role: VisionSpecialistRole,
    skill_playbook_sha256: str,
    vlm_model_fingerprint: str,
    wire_schema_sha256: str,
) -> str:
    """Page-neutral cache key shared 1x across CO_PRINTED_SHARED_PAGES sibling slices."""
    fn_digest = hashlib.sha256("|".join(sorted(footnote_hashes)).encode("utf-8")).hexdigest()
    bbox_key = f"{crop_bbox.x0_bps}:{crop_bbox.y0_bps}:{crop_bbox.x1_bps}:{crop_bbox.y1_bps}"
    raw = "|".join(
        (
            unit_sha256,
            engine_fingerprint,
            str(normalizer_version),
            bbox_key,
            fn_digest,
            specialist_role.value,
            skill_playbook_sha256,
            vlm_model_fingerprint,
            wire_schema_sha256,
        )
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()

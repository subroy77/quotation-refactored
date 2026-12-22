"""Ring 1: Pure Stage W5 Corpus Triage, Virtual Page-Set Slicing & 4-Mode Overlap Resolution (`Q-S1P-10` / `Q-SS-01-W2` / `Q-SS-02` / `Q-S1P-03`).

Coordinates (`RULE-03`):
- [Row 2: System of Intelligence + Row 3: System of State & Flow x Col 1: Pure Python Pure-Stdlib Core (`0` SDKs, `0` Floats, `0` Tenant Nouns)]
- Is It a Sidecar?: NO (`100%` deterministic pure domain math, invariant clamping, density scoring & RFC-8785 pin payloads).
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from enum import StrEnum
import hashlib
import re
from collections.abc import Mapping, Sequence
from uuid import UUID

from src.core.shared_kernel.worm_ledger import canonicalize_jcs_bytes

# Locked thresholds (`D3 = 9500`, aligning `00 C-09`, `00C INV-5.4`, `Q-S1P-10 L72`)
GREEN_AUTO_STAGE_THRESHOLD_BPS: int = 9500
OVERLAP_OR_SPLIT_AMBER_CAP_BPS: int = 8800
MIN_CO_PRINTED_SELECTOR_HINT_LEN: int = 8
MAX_ERROR_DETAIL_JSON_BYTES: int = 14_336

# Exact locked `GenerativeSlotDensityScore` coefficients (`D2 = Q-SS-02 L109`)
DENSITY_ORDERING_BOX_WEIGHT: int = 10_000
DENSITY_SLOT_COUNT_WEIGHT: int = 400
DENSITY_OPTION_TOKEN_CHAR_WEIGHT: int = 50
DENSITY_CAD_FORMULA_WEIGHT: int = 300
DENSITY_SPEC_TABLE_WEIGHT: int = 150


class SliceAuthorityRole(StrEnum):
    """Sealed `migrations/005.sql` `supply_source_slices.slice_role` enum (`100%` DB parity)."""

    C1_GENERATIVE_MASTER = "C1_GENERATIVE_MASTER"
    C1_SUMMARY_COMPANION = "C1_SUMMARY_COMPANION"
    C2_EXTENSION_SUPPLEMENT = "C2_EXTENSION_SUPPLEMENT"
    C3_PARTNER_OEM_MASTER = "C3_PARTNER_OEM_MASTER"
    C4_MARKET_COMPENDIUM = "C4_MARKET_COMPENDIUM"
    S1_2_IOM_MANUAL = "S1_2_IOM_MANUAL"
    S1_3_SIZING_WORKBOOK = "S1_3_SIZING_WORKBOOK"
    S1_4_ERP_MASTER = "S1_4_ERP_MASTER"
    S1_5_CAD_GA = "S1_5_CAD_GA"
    S1_6_STATUTORY_CERT = "S1_6_STATUTORY_CERT"
    S1_7_ECN_BULLETIN = "S1_7_ECN_BULLETIN"


class SliceTopology(StrEnum):
    """Sealed `migrations/005.sql` `supply_source_slices.slice_topology` enum (`D1`)."""

    FULL_ARTIFACT = "FULL_ARTIFACT"
    CONTIGUOUS_RANGE = "CONTIGUOUS_RANGE"
    SPARSE_PAGE_SET = "SPARSE_PAGE_SET"
    CO_PRINTED_SHARED_PAGES = "CO_PRINTED_SHARED_PAGES"


class SliceLifecycleStatus(StrEnum):
    """Sealed `migrations/005.sql` `supply_source_slices.slice_status` enum."""

    ACTIVE = "ACTIVE"
    SUPERSEDED_BY_REVISION = "SUPERSEDED_BY_REVISION"
    EMERGENCY_SAFETY_REVOKED = "EMERGENCY_SAFETY_REVOKED"


class MarketScopeTag(StrEnum):
    """Canonical brochure market scope tags (`supply_source_slices.market_scope_tags`)."""

    GLOBAL_ALL = "GLOBAL_ALL"
    DOMESTIC_HOME = "DOMESTIC_HOME"
    OVERSEAS_EXPORT = "OVERSEAS_EXPORT"
    PARTNER_CHANNEL = "PARTNER_CHANNEL"


class AuthorityLevel(StrEnum):
    """Six-domain authority precedence lattice (`GOVERN > ENRICH > CITE_ONLY > NONE`)."""

    GOVERN = "GOVERN"
    ENRICH = "ENRICH"
    CITE_ONLY = "CITE_ONLY"
    NONE = "NONE"


class EvidenceBand(StrEnum):
    """Discrete wire evidence band mapped deterministically in Python to integer bps (`Q-S1P-10 L72`)."""

    EXACT_TITLE_AND_CODE_MATCH = "EXACT_TITLE_AND_CODE_MATCH"
    STRONG_STRUCTURAL_MATCH = "STRONG_STRUCTURAL_MATCH"
    INFERRED_OR_FUZZY_MATCH = "INFERRED_OR_FUZZY_MATCH"
    AMBIGUOUS_OR_CONFLICT = "AMBIGUOUS_OR_CONFLICT"


EVIDENCE_BAND_TO_BPS: dict[EvidenceBand, int] = {
    EvidenceBand.EXACT_TITLE_AND_CODE_MATCH: 9700,
    EvidenceBand.STRONG_STRUCTURAL_MATCH: 9100,
    EvidenceBand.INFERRED_OR_FUZZY_MATCH: 8000,
    EvidenceBand.AMBIGUOUS_OR_CONFLICT: 6000,
}


class TriageOutcomeStatus(StrEnum):
    """Deterministic Stage W5 outcome classification."""

    PROPOSED_CLEAN = "PROPOSED_CLEAN"
    QUARANTINED_LLM_SCHEMA_OR_REFUSAL = "QUARANTINED_LLM_SCHEMA_OR_REFUSAL"
    QUARANTINED_INVARIANT_VIOLATION = "QUARANTINED_INVARIANT_VIOLATION"


class OverlapResolutionMode(StrEnum):
    """Steward 4-mode overlap resolution choices + single-artifact slice confirmation (`Q-SS-02`)."""

    MODE_1_PRIMARY_AND_SUMMARY = "MODE_1_PRIMARY_AND_SUMMARY"
    MODE_2_VARIANT_PARTITION = "MODE_2_VARIANT_PARTITION"
    MODE_3_SUPERSEDE_PRIOR = "MODE_3_SUPERSEDE_PRIOR"
    MODE_4_SEPARATE_COUSIN_FAMILY = "MODE_4_SEPARATE_COUSIN_FAMILY"
    SINGLE_ARTIFACT_SLICE_PIN = "SINGLE_ARTIFACT_SLICE_PIN"


@dataclass(frozen=True, slots=True)
class SixDomainAuthorityVector:
    """Six orthogonal compilation domains governed per virtual slice (`Q-SS-02`)."""

    t_grammar: AuthorityLevel
    t_physics: AuthorityLevel
    t_statutory: AuthorityLevel
    t_accessories: AuthorityLevel
    t_marketing: AuthorityLevel
    t_enclosure: AuthorityLevel

    def to_dict(self) -> dict[str, str]:
        return {
            "t_grammar": self.t_grammar.value,
            "t_physics": self.t_physics.value,
            "t_statutory": self.t_statutory.value,
            "t_accessories": self.t_accessories.value,
            "t_marketing": self.t_marketing.value,
            "t_enclosure": self.t_enclosure.value,
        }

    @classmethod
    def from_dict(cls, raw: Mapping[str, object]) -> SixDomainAuthorityVector:
        return cls(
            t_grammar=AuthorityLevel(str(raw.get("t_grammar", AuthorityLevel.NONE.value))),
            t_physics=AuthorityLevel(str(raw.get("t_physics", AuthorityLevel.NONE.value))),
            t_statutory=AuthorityLevel(str(raw.get("t_statutory", AuthorityLevel.NONE.value))),
            t_accessories=AuthorityLevel(str(raw.get("t_accessories", AuthorityLevel.NONE.value))),
            t_marketing=AuthorityLevel(str(raw.get("t_marketing", AuthorityLevel.NONE.value))),
            t_enclosure=AuthorityLevel(str(raw.get("t_enclosure", AuthorityLevel.NONE.value))),
        )


DEFAULT_AUTHORITY_BY_ROLE: dict[SliceAuthorityRole, SixDomainAuthorityVector] = {
    SliceAuthorityRole.C1_GENERATIVE_MASTER: SixDomainAuthorityVector(
        t_grammar=AuthorityLevel.GOVERN,
        t_physics=AuthorityLevel.GOVERN,
        t_statutory=AuthorityLevel.CITE_ONLY,
        t_accessories=AuthorityLevel.ENRICH,
        t_marketing=AuthorityLevel.GOVERN,
        t_enclosure=AuthorityLevel.GOVERN,
    ),
    SliceAuthorityRole.C1_SUMMARY_COMPANION: SixDomainAuthorityVector(
        t_grammar=AuthorityLevel.CITE_ONLY,
        t_physics=AuthorityLevel.CITE_ONLY,
        t_statutory=AuthorityLevel.CITE_ONLY,
        t_accessories=AuthorityLevel.ENRICH,
        t_marketing=AuthorityLevel.ENRICH,
        t_enclosure=AuthorityLevel.ENRICH,
    ),
    SliceAuthorityRole.C2_EXTENSION_SUPPLEMENT: SixDomainAuthorityVector(
        t_grammar=AuthorityLevel.ENRICH,
        t_physics=AuthorityLevel.ENRICH,
        t_statutory=AuthorityLevel.CITE_ONLY,
        t_accessories=AuthorityLevel.GOVERN,
        t_marketing=AuthorityLevel.ENRICH,
        t_enclosure=AuthorityLevel.ENRICH,
    ),
    SliceAuthorityRole.C3_PARTNER_OEM_MASTER: SixDomainAuthorityVector(
        t_grammar=AuthorityLevel.GOVERN,
        t_physics=AuthorityLevel.GOVERN,
        t_statutory=AuthorityLevel.CITE_ONLY,
        t_accessories=AuthorityLevel.ENRICH,
        t_marketing=AuthorityLevel.GOVERN,
        t_enclosure=AuthorityLevel.GOVERN,
    ),
    SliceAuthorityRole.C4_MARKET_COMPENDIUM: SixDomainAuthorityVector(
        t_grammar=AuthorityLevel.NONE,
        t_physics=AuthorityLevel.NONE,
        t_statutory=AuthorityLevel.NONE,
        t_accessories=AuthorityLevel.CITE_ONLY,
        t_marketing=AuthorityLevel.ENRICH,
        t_enclosure=AuthorityLevel.ENRICH,
    ),
    SliceAuthorityRole.S1_2_IOM_MANUAL: SixDomainAuthorityVector(
        t_grammar=AuthorityLevel.NONE,
        t_physics=AuthorityLevel.ENRICH,
        t_statutory=AuthorityLevel.CITE_ONLY,
        t_accessories=AuthorityLevel.ENRICH,
        t_marketing=AuthorityLevel.NONE,
        t_enclosure=AuthorityLevel.ENRICH,
    ),
    SliceAuthorityRole.S1_6_STATUTORY_CERT: SixDomainAuthorityVector(
        t_grammar=AuthorityLevel.NONE,
        t_physics=AuthorityLevel.ENRICH,
        t_statutory=AuthorityLevel.GOVERN,
        t_accessories=AuthorityLevel.NONE,
        t_marketing=AuthorityLevel.NONE,
        t_enclosure=AuthorityLevel.GOVERN,
    ),
}


def default_authority_vector_for_role(role: SliceAuthorityRole) -> SixDomainAuthorityVector:
    """Returns canonical 6-domain authority defaults for a given slice role."""
    return DEFAULT_AUTHORITY_BY_ROLE.get(
        role,
        SixDomainAuthorityVector(
            t_grammar=AuthorityLevel.CITE_ONLY,
            t_physics=AuthorityLevel.CITE_ONLY,
            t_statutory=AuthorityLevel.CITE_ONLY,
            t_accessories=AuthorityLevel.CITE_ONLY,
            t_marketing=AuthorityLevel.CITE_ONLY,
            t_enclosure=AuthorityLevel.CITE_ONLY,
        ),
    )


@dataclass(frozen=True, slots=True)
class GenerativeSlotDensityScore:
    """Deterministic brochure richness metric (`D2 = Q-SS-02 L109`, pure integer arithmetic)."""

    has_ordering_box: bool
    slot_count: int
    total_option_token_chars: int
    cad_formula_count: int
    spec_table_count: int

    def __post_init__(self) -> None:
        if (
            self.slot_count < 0
            or self.total_option_token_chars < 0
            or self.cad_formula_count < 0
            or self.spec_table_count < 0
        ):
            raise ValueError("GenerativeSlotDensityScore counters must be non-negative integers.")

    @property
    def score_points(self) -> int:
        return (
            (DENSITY_ORDERING_BOX_WEIGHT if self.has_ordering_box else 0)
            + DENSITY_SLOT_COUNT_WEIGHT * self.slot_count
            + DENSITY_OPTION_TOKEN_CHAR_WEIGHT * self.total_option_token_chars
            + DENSITY_CAD_FORMULA_WEIGHT * self.cad_formula_count
            + DENSITY_SPEC_TABLE_WEIGHT * self.spec_table_count
        )

    def to_dict(self) -> dict[str, object]:
        return {
            "has_ordering_box": self.has_ordering_box,
            "slot_count": self.slot_count,
            "total_option_token_chars": self.total_option_token_chars,
            "cad_formula_count": self.cad_formula_count,
            "spec_table_count": self.spec_table_count,
            "score_points": self.score_points,
        }

    @classmethod
    def from_dict(cls, raw: Mapping[str, object]) -> GenerativeSlotDensityScore:
        return cls(
            has_ordering_box=bool(raw.get("has_ordering_box", False)),
            slot_count=max(0, int(raw.get("slot_count", 0))),
            total_option_token_chars=max(0, int(raw.get("total_option_token_chars", 0))),
            cad_formula_count=max(0, int(raw.get("cad_formula_count", 0))),
            spec_table_count=max(0, int(raw.get("spec_table_count", 0))),
        )


@dataclass(frozen=True, slots=True)
class ProposedArtifactSlice:
    """Virtual page-set slice targeting one family partition inside an artifact (`D1`, `005.sql:413-464`)."""

    target_family_code: str
    slice_role: SliceAuthorityRole
    slice_topology: SliceTopology
    unit_indices: tuple[int, ...]
    authority_vector: SixDomainAuthorityVector
    density_score: GenerativeSlotDensityScore
    variant_partition_key: str = "ROOT"
    family_selector_hint: str | None = None
    market_scope_tags: tuple[MarketScopeTag, ...] = (MarketScopeTag.GLOBAL_ALL,)
    cited_block_lexoranks: tuple[str, ...] = ()
    supersedes_artifact_id: str | None = None
    rationale_summary: str = ""
    suggested_variant_partition_key: str | None = None
    cousin_taxonomy_edge_hint: dict[str, str] | None = None

    @property
    def unit_start(self) -> int:
        return self.unit_indices[0] if self.unit_indices else 0

    @property
    def unit_end(self) -> int:
        return self.unit_indices[-1] if self.unit_indices else 0

    def to_dict(self) -> dict[str, object]:
        return {
            "target_family_code": self.target_family_code,
            "variant_partition_key": self.variant_partition_key,
            "slice_role": self.slice_role.value,
            "slice_topology": self.slice_topology.value,
            "unit_indices": list(self.unit_indices),
            "unit_start": self.unit_start,
            "unit_end": self.unit_end,
            "family_selector_hint": self.family_selector_hint,
            "market_scope_tags": [t.value for t in self.market_scope_tags],
            "authority_vector": self.authority_vector.to_dict(),
            "density_score": self.density_score.to_dict(),
            "cited_block_lexoranks": list(self.cited_block_lexoranks),
            "supersedes_artifact_id": self.supersedes_artifact_id,
            "rationale_summary": self.rationale_summary,
            "suggested_variant_partition_key": self.suggested_variant_partition_key,
            "cousin_taxonomy_edge_hint": dict(self.cousin_taxonomy_edge_hint)
            if self.cousin_taxonomy_edge_hint
            else None,
        }

    @classmethod
    def from_dict(cls, raw: Mapping[str, object]) -> ProposedArtifactSlice:
        tags_raw = raw.get("market_scope_tags") or [MarketScopeTag.GLOBAL_ALL.value]
        tags = tuple(MarketScopeTag(str(t)) for t in tags_raw)
        cousin = raw.get("cousin_taxonomy_edge_hint")
        return cls(
            target_family_code=str(raw["target_family_code"]).strip().upper(),
            variant_partition_key=str(raw.get("variant_partition_key") or "ROOT").strip() or "ROOT",
            slice_role=SliceAuthorityRole(str(raw["slice_role"])),
            slice_topology=SliceTopology(str(raw["slice_topology"])),
            unit_indices=tuple(int(u) for u in raw.get("unit_indices", ())),
            family_selector_hint=str(raw["family_selector_hint"]).strip()
            if raw.get("family_selector_hint") is not None
            else None,
            market_scope_tags=tags,
            authority_vector=SixDomainAuthorityVector.from_dict(raw.get("authority_vector", {})),
            density_score=GenerativeSlotDensityScore.from_dict(raw.get("density_score", {})),
            cited_block_lexoranks=tuple(str(x) for x in raw.get("cited_block_lexoranks", ())),
            supersedes_artifact_id=str(raw["supersedes_artifact_id"])
            if raw.get("supersedes_artifact_id")
            else None,
            rationale_summary=str(raw.get("rationale_summary", "")),
            suggested_variant_partition_key=str(raw["suggested_variant_partition_key"]).strip()
            if raw.get("suggested_variant_partition_key")
            else None,
            cousin_taxonomy_edge_hint={str(k): str(v) for k, v in cousin.items()}
            if isinstance(cousin, Mapping)
            else None,
        )


@dataclass(frozen=True, slots=True)
class TierAHintDelta:
    """Deterministic Tier-A baseline snapshot & delta compared against Tier-B LLM output."""

    tier_a_evidence_band: str
    tier_a_confidence_bps: int
    tier_a_family_codes: tuple[str, ...] = ()
    tier_a_slice_roles: tuple[str, ...] = ()
    tier_a_is_multi_family_split: bool = False
    tier_a_has_typo_correction: bool = False
    delta_summary: str = ""

    def to_dict(self) -> dict[str, object]:
        return {
            "tier_a_evidence_band": self.tier_a_evidence_band,
            "tier_a_confidence_bps": self.tier_a_confidence_bps,
            "tier_a_family_codes": list(self.tier_a_family_codes),
            "tier_a_slice_roles": list(self.tier_a_slice_roles),
            "tier_a_is_multi_family_split": self.tier_a_is_multi_family_split,
            "tier_a_has_typo_correction": self.tier_a_has_typo_correction,
            "delta_summary": self.delta_summary,
        }

    @classmethod
    def from_dict(cls, raw: Mapping[str, object]) -> TierAHintDelta:
        return cls(
            tier_a_evidence_band=str(raw.get("tier_a_evidence_band", "")),
            tier_a_confidence_bps=int(raw.get("tier_a_confidence_bps", 0)),
            tier_a_family_codes=tuple(str(x) for x in (raw.get("tier_a_family_codes") or ())),
            tier_a_slice_roles=tuple(str(x) for x in (raw.get("tier_a_slice_roles") or ())),
            tier_a_is_multi_family_split=bool(raw.get("tier_a_is_multi_family_split", False)),
            tier_a_has_typo_correction=bool(raw.get("tier_a_has_typo_correction", False)),
            delta_summary=str(raw.get("delta_summary", "")),
        )


@dataclass(frozen=True, slots=True)
class TriageExplainabilityProvenance:
    """Durable non-wiped explainability provenance persisted for Stage W5 Amber & Ready cards."""

    triage_tier: str
    adapter_name: str
    model_deployment_name: str | None = None
    triage_rationale_summary: str = ""
    tier_a_hint_delta: TierAHintDelta | None = None
    w3c_trace_id: str | None = None
    slice_rationales: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, object]:
        return {
            "triage_tier": self.triage_tier,
            "adapter_name": self.adapter_name,
            "model_deployment_name": self.model_deployment_name,
            "triage_rationale_summary": self.triage_rationale_summary,
            "tier_a_hint_delta": self.tier_a_hint_delta.to_dict() if self.tier_a_hint_delta is not None else None,
            "w3c_trace_id": self.w3c_trace_id,
            "slice_rationales": list(self.slice_rationales),
        }

    @classmethod
    def from_dict(cls, raw: Mapping[str, object]) -> TriageExplainabilityProvenance:
        raw_delta = raw.get("tier_a_hint_delta")
        return cls(
            triage_tier=str(raw.get("triage_tier", "TIER_A")),
            adapter_name=str(raw.get("adapter_name", "structural_local")),
            model_deployment_name=(
                str(raw["model_deployment_name"]) if raw.get("model_deployment_name") else None
            ),
            triage_rationale_summary=str(raw.get("triage_rationale_summary", "")),
            tier_a_hint_delta=TierAHintDelta.from_dict(raw_delta) if isinstance(raw_delta, Mapping) else None,
            w3c_trace_id=str(raw["w3c_trace_id"]) if raw.get("w3c_trace_id") else None,
            slice_rationales=tuple(str(x) for x in (raw.get("slice_rationales") or ())),
        )


@dataclass(frozen=True, slots=True)
class StewardTriageReproposalResult:
    """Zero-write Steward interactive 'Ask / Re-propose' output validated against `WIRE_TRIAGE_SCHEMA`."""

    advisory_event_id: UUID
    job_id: str
    artifact_id: str
    triage_tier: str
    model_slot_used: str
    model_deployment_name: str | None
    answer_summary: str
    triage_rationale_summary: str
    proposed_slices: tuple[ProposedArtifactSlice, ...]
    evidence_band: EvidenceBand
    is_multi_family_compendium_split: bool
    has_lexical_typo_correction: bool
    has_authority_conflict_with_existing: bool
    zero_auto_write_attested: bool
    w3c_trace_id: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    rate_card_id: str = "azure-openai:gpt-4.1-mini:2025-04-14:v1"


@dataclass(frozen=True, slots=True)
class SourceTriageProposal:
    """Complete deterministic Stage W5 proposal for a single verified artifact."""

    artifact_id: str
    original_filename: str
    total_units: int
    evidence_band: EvidenceBand
    triage_confidence_bps: int
    outcome_status: TriageOutcomeStatus
    proposed_slices: tuple[ProposedArtifactSlice, ...]
    has_lexical_typo_correction: bool = False
    is_multi_family_compendium_split: bool = False
    has_authority_conflict_with_existing: bool = False
    adapter_name: str = "structural_local"
    wire_schema_sha256: str | None = None
    clamp_reasons: tuple[str, ...] = ()
    invariant_violations: tuple[str, ...] = ()
    basis_family_epochs: dict[str, int] = field(default_factory=dict)
    min_optical_conf_bps: int = 10_000
    page1_heading: str | None = None
    triage_tier: str = "TIER_A"
    model_deployment_name: str | None = None
    triage_rationale_summary: str = ""
    tier_a_hint_delta: TierAHintDelta | None = None
    w3c_trace_id: str | None = None

    @property
    def primary_density_points(self) -> int:
        if not self.proposed_slices:
            return 0
        return max(s.density_score.score_points for s in self.proposed_slices)

    def to_dict(self) -> dict[str, object]:
        return {
            "artifact_id": self.artifact_id,
            "original_filename": self.original_filename,
            "total_units": self.total_units,
            "evidence_band": self.evidence_band.value,
            "triage_confidence_bps": self.triage_confidence_bps,
            "outcome_status": self.outcome_status.value,
            "proposed_slices": [s.to_dict() for s in self.proposed_slices],
            "has_lexical_typo_correction": self.has_lexical_typo_correction,
            "is_multi_family_compendium_split": self.is_multi_family_compendium_split,
            "has_authority_conflict_with_existing": self.has_authority_conflict_with_existing,
            "adapter_name": self.adapter_name,
            "wire_schema_sha256": self.wire_schema_sha256,
            "clamp_reasons": list(self.clamp_reasons),
            "invariant_violations": list(self.invariant_violations),
            "basis_family_epochs": {str(k): int(v) for k, v in self.basis_family_epochs.items()},
            "min_optical_conf_bps": self.min_optical_conf_bps,
            "primary_density_points": self.primary_density_points,
            "page1_heading": self.page1_heading,
            "triage_tier": self.triage_tier,
            "model_deployment_name": self.model_deployment_name,
            "triage_rationale_summary": self.triage_rationale_summary,
            "tier_a_hint_delta": self.tier_a_hint_delta.to_dict() if self.tier_a_hint_delta is not None else None,
            "w3c_trace_id": self.w3c_trace_id,
        }

    @classmethod
    def from_dict(cls, raw: Mapping[str, object]) -> SourceTriageProposal:
        raw_delta = raw.get("tier_a_hint_delta")
        return cls(
            artifact_id=str(raw["artifact_id"]),
            original_filename=str(raw.get("original_filename", "")),
            total_units=max(1, int(raw.get("total_units", 1))),
            evidence_band=EvidenceBand(
                str(raw.get("evidence_band", EvidenceBand.AMBIGUOUS_OR_CONFLICT.value))
            ),
            triage_confidence_bps=int(raw.get("triage_confidence_bps", 0)),
            outcome_status=TriageOutcomeStatus(
                str(raw.get("outcome_status", TriageOutcomeStatus.PROPOSED_CLEAN.value))
            ),
            proposed_slices=tuple(
                ProposedArtifactSlice.from_dict(s) for s in raw.get("proposed_slices", ())
            ),
            has_lexical_typo_correction=bool(raw.get("has_lexical_typo_correction", False)),
            is_multi_family_compendium_split=bool(raw.get("is_multi_family_compendium_split", False)),
            has_authority_conflict_with_existing=bool(
                raw.get("has_authority_conflict_with_existing", False)
            ),
            adapter_name=str(raw.get("adapter_name", "structural_local")),
            wire_schema_sha256=str(raw["wire_schema_sha256"])
            if raw.get("wire_schema_sha256")
            else None,
            clamp_reasons=tuple(str(r) for r in raw.get("clamp_reasons", ())),
            invariant_violations=tuple(str(v) for v in raw.get("invariant_violations", ())),
            basis_family_epochs={
                str(k): int(v) for k, v in (raw.get("basis_family_epochs") or {}).items()
            },
            min_optical_conf_bps=int(raw.get("min_optical_conf_bps", 10_000)),
            page1_heading=str(raw["page1_heading"]) if raw.get("page1_heading") else None,
            triage_tier=str(
                raw.get(
                    "triage_tier",
                    "TIER_B" if str(raw.get("adapter_name", "")).startswith("llm") else "TIER_A",
                )
            ),
            model_deployment_name=(
                str(raw["model_deployment_name"]) if raw.get("model_deployment_name") else None
            ),
            triage_rationale_summary=str(raw.get("triage_rationale_summary", "")),
            tier_a_hint_delta=TierAHintDelta.from_dict(raw_delta) if isinstance(raw_delta, Mapping) else None,
            w3c_trace_id=str(raw["w3c_trace_id"]) if raw.get("w3c_trace_id") else None,
        )


@dataclass(frozen=True, slots=True)
class AnchorDigestSnippet:
    """Compact semantic-block snippet passed from `#05` anchors into Stage W5 triage."""

    unit_index: int
    block_lexorank: str
    anchor_kind: str
    optical_conf_bps: int
    markdown_preview: str
    table_archetype_hint: str | None = None
    has_dimensional_mm: bool = False


@dataclass(frozen=True, slots=True)
class PageTriageDigestSnippet:
    """Per-page structural digest extracted from `#05` cache rows."""

    unit_index: int
    optical_conf_bps: int
    ordering_box_count: int
    spec_table_count: int
    status_watermarks: tuple[str, ...] = ()
    heading_lines: tuple[str, ...] = ()
    full_text_excerpt: str = ""
    anchors: tuple[AnchorDigestSnippet, ...] = ()


@dataclass(frozen=True, slots=True)
class ExistingActiveSliceSummary:
    """Summary of already-active `supply_source_slices` for conflict detection & live per-tenant auto-learning."""

    slice_id: str
    artifact_id: str
    original_filename: str
    target_family_code: str
    variant_partition_key: str
    slice_role: SliceAuthorityRole
    slice_topology: SliceTopology
    unit_indices: tuple[int, ...]
    density_points: int
    cousin_taxonomy_edge_hint: dict[str, str] | None = None


@dataclass(frozen=True, slots=True)
class ArtifactTriageDigestInput:
    """Complete lock-free input bundle read in Stage W5 for a single artifact."""

    tenant_id: str
    job_id: str
    batch_id: str
    artifact_id: str
    extraction_gen: int
    original_filename: str
    relative_path: str
    artifact_class: str
    file_sha256: str
    total_units: int
    pages: tuple[PageTriageDigestSnippet, ...]
    existing_active_slices: tuple[ExistingActiveSliceSummary, ...] = ()
    basis_family_epochs: dict[str, int] = field(default_factory=dict)

    @property
    def min_optical_conf_bps(self) -> int:
        if not self.pages:
            return 10_000
        return min(p.optical_conf_bps for p in self.pages)

    @property
    def valid_block_lexoranks(self) -> frozenset[str]:
        out: set[str] = set()
        for p in self.pages:
            for a in p.anchors:
                if a.block_lexorank:
                    out.add(a.block_lexorank)
        return frozenset(out)

    @property
    def existing_artifact_ids(self) -> frozenset[str]:
        return frozenset(s.artifact_id for s in self.existing_active_slices)


@dataclass(frozen=True, slots=True)
class TriageLexiconPolicy:
    """Declarative Track-2 tenant triage lexicon (`0` tenant words hardcoded in `src/core/`!)."""

    policy_version: int
    known_family_codes: frozenset[str]
    extension_supplement_codes: frozenset[str]
    partner_oem_prefixes: tuple[str, ...]
    compendium_title_patterns: tuple[str, ...]
    filename_typo_aliases: dict[str, str]
    variant_partition_patterns: tuple[tuple[str, str, str], ...]  # (regex, root_family, partition_group_or_label)
    cousin_family_parents: dict[str, str]  # cousin_code -> parent_family_code
    back_cover_marker_phrases: tuple[str, ...]
    embedded_supplement_markers: tuple[tuple[str, str], ...]  # (marker_phrase_upper, supplement_family_code)
    market_scope_filename_markers: tuple[tuple[str, MarketScopeTag], ...]
    explicit_stem_typo_flags: frozenset[str] = field(default_factory=frozenset)
    co_printed_stem_separators: frozenset[str] = field(default_factory=frozenset)
    ordering_heading_phrases: tuple[str, ...] = ()
    technical_keep_phrases: tuple[str, ...] = ()
    cad_dimensional_phrases: tuple[str, ...] = ()
    model_prefix_word: str = ""
    catalog_manifest_overrides: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class CommittedSourceSliceRecord:
    """Persisted `supply_source_slices` row returned to callers and Screen 5A."""

    slice_id: str
    tenant_id: str
    artifact_id: str
    extraction_gen: int
    target_family_code: str
    variant_partition_key: str
    slice_role: SliceAuthorityRole
    slice_topology: SliceTopology
    unit_indices: tuple[int, ...]
    unit_start: int
    unit_end: int
    family_selector_hint: str | None
    market_scope_tags: tuple[str, ...]
    slice_status: SliceLifecycleStatus
    authority_matrix_json: dict[str, object]
    triage_confidence_bps: int
    created_at_utc: str
    rationale_summary: str = ""

    def to_dict(self) -> dict[str, object]:
        return {
            "slice_id": self.slice_id,
            "tenant_id": self.tenant_id,
            "artifact_id": self.artifact_id,
            "extraction_gen": self.extraction_gen,
            "target_family_code": self.target_family_code,
            "variant_partition_key": self.variant_partition_key,
            "slice_role": self.slice_role.value,
            "slice_topology": self.slice_topology.value,
            "unit_indices": list(self.unit_indices),
            "unit_start": self.unit_start,
            "unit_end": self.unit_end,
            "family_selector_hint": self.family_selector_hint,
            "market_scope_tags": list(self.market_scope_tags),
            "slice_status": self.slice_status.value,
            "authority_matrix_json": dict(self.authority_matrix_json),
            "triage_confidence_bps": self.triage_confidence_bps,
            "created_at_utc": self.created_at_utc,
            "rationale_summary": self.rationale_summary
            or str(self.authority_matrix_json.get("rationale_summary", "")),
        }


@dataclass(frozen=True, slots=True)
class StewardTriagePinRecord:
    """Append-only Ed25519-signed `supply_steward_triage_pins` row (`005.sql:538-567`)."""

    triage_pin_id: str
    tenant_id: str
    job_id: str
    artifact_id: str
    steward_oid: str
    steward_display: str
    roles_exercised: tuple[str, ...]
    resolution_kind: str
    pin_payload_jcs_json: dict[str, object]
    pin_jcs_sha256: str
    notary_key_id: str
    ed25519_sig_hex: str
    pinned_at_utc: str

    def to_dict(self) -> dict[str, object]:
        return {
            "triage_pin_id": self.triage_pin_id,
            "tenant_id": self.tenant_id,
            "job_id": self.job_id,
            "artifact_id": self.artifact_id,
            "steward_oid": self.steward_oid,
            "steward_display": self.steward_display,
            "roles_exercised": list(self.roles_exercised),
            "resolution_kind": self.resolution_kind,
            "pin_payload_jcs_json": dict(self.pin_payload_jcs_json),
            "pin_jcs_sha256": self.pin_jcs_sha256,
            "notary_key_id": self.notary_key_id,
            "ed25519_sig_hex": self.ed25519_sig_hex,
            "pinned_at_utc": self.pinned_at_utc,
        }


@dataclass(frozen=True, slots=True)
class StewardSliceCommitItem:
    """Single artifact's Steward-approved slices within a `StewardTriageResolutionCommand`."""

    job_id: str
    artifact_id: str
    extraction_gen: int
    slices: tuple[ProposedArtifactSlice, ...]


@dataclass(frozen=True, slots=True)
class StewardTriageResolutionCommand:
    """Command submitted from `Screen 5A` `POST /api/v1/supply/triage/resolve`."""

    resolution_mode: OverlapResolutionMode
    items: tuple[StewardSliceCommitItem, ...]
    expected_family_epochs: dict[str, int]
    superseded_slice_ids: tuple[str, ...] = ()
    steward_note: str = ""


@dataclass(frozen=True, slots=True)
class TriageQueueItemCard:
    """One artifact card in Screen 5A triage deck (amber or green staged)."""

    job_id: str
    batch_id: str
    artifact_id: str
    extraction_gen: int
    original_filename: str
    relative_path: str
    total_units: int
    job_status: str
    error_code: str | None
    proposal: SourceTriageProposal | None
    committed_slices: tuple[CommittedSourceSliceRecord, ...] = ()
    resolved_triage_pin_id: str | None = None
    sibling_c2_sources: tuple[str, ...] = ()
    page1_heading: str | None = None
    triage_provenance: TriageExplainabilityProvenance | None = None
    w3c_trace_id: str | None = None

    def to_dict(self) -> dict[str, object]:
        eff_prov = self.triage_provenance
        if eff_prov is None and self.proposal is not None:
            eff_prov = TriageExplainabilityProvenance(
                triage_tier=self.proposal.triage_tier,
                adapter_name=self.proposal.adapter_name,
                model_deployment_name=self.proposal.model_deployment_name,
                triage_rationale_summary=self.proposal.triage_rationale_summary,
                tier_a_hint_delta=self.proposal.tier_a_hint_delta,
                w3c_trace_id=self.w3c_trace_id or self.proposal.w3c_trace_id,
                slice_rationales=tuple(s.rationale_summary for s in self.proposal.proposed_slices if s.rationale_summary),
            )
        return {
            "job_id": self.job_id,
            "batch_id": self.batch_id,
            "artifact_id": self.artifact_id,
            "extraction_gen": self.extraction_gen,
            "original_filename": self.original_filename,
            "relative_path": self.relative_path,
            "total_units": self.total_units,
            "job_status": self.job_status,
            "error_code": self.error_code,
            "proposal": self.proposal.to_dict() if self.proposal is not None else None,
            "committed_slices": [s.to_dict() for s in self.committed_slices],
            "resolved_triage_pin_id": self.resolved_triage_pin_id,
            "sibling_c2_sources": list(self.sibling_c2_sources),
            "page1_heading": self.page1_heading
            or (self.proposal.page1_heading if self.proposal is not None else None),
            "triage_provenance": eff_prov.to_dict() if eff_prov is not None else None,
            "w3c_trace_id": self.w3c_trace_id
            or (self.proposal.w3c_trace_id if self.proposal is not None else None)
            or (eff_prov.w3c_trace_id if eff_prov is not None else None),
        }


@dataclass(frozen=True, slots=True)
class TriageOverlapConflictGroup:
    """Multi-brochure `C1` overlap cluster rendered by Screen 5A's 4-Mode Overlap Resolution Card."""

    cluster_key: str
    target_family_code: str
    variant_partition_key: str
    recommended_mode: OverlapResolutionMode
    recommendation_reason: str
    current_family_epochs: dict[str, int]
    candidates: tuple[TriageQueueItemCard, ...]
    existing_active_slices: tuple[ExistingActiveSliceSummary, ...] = ()

    def to_dict(self) -> dict[str, object]:
        return {
            "cluster_key": self.cluster_key,
            "target_family_code": self.target_family_code,
            "variant_partition_key": self.variant_partition_key,
            "recommended_mode": self.recommended_mode.value,
            "recommendation_reason": self.recommendation_reason,
            "current_family_epochs": {str(k): int(v) for k, v in self.current_family_epochs.items()},
            "candidates": [c.to_dict() for c in self.candidates],
            "existing_active_slices": [
                {
                    "slice_id": e.slice_id,
                    "artifact_id": e.artifact_id,
                    "original_filename": e.original_filename,
                    "target_family_code": e.target_family_code,
                    "variant_partition_key": e.variant_partition_key,
                    "slice_role": e.slice_role.value,
                    "slice_topology": e.slice_topology.value,
                    "unit_indices": list(e.unit_indices),
                    "density_points": e.density_points,
                }
                for e in self.existing_active_slices
            ],
        }


@dataclass(frozen=True, slots=True)
class ReadyTriageFamilyFacet:
    """Count of ready/published brochures per product family (`GET /triage-queue/ready`)."""

    family_code: str
    count: int

    def to_dict(self) -> dict[str, object]:
        return {"family_code": self.family_code, "count": self.count}


@dataclass(frozen=True, slots=True)
class ReadyTriagePageSnapshot:
    """Server-paginated Ready / Published brochure page (`Part 2D` `1,000+`-file scale)."""

    tenant_id: str
    batch_id: str | None
    group_by: str
    total_count: int
    staged_count: int
    sealed_count: int
    filtered_count: int
    offset: int
    limit: int
    has_more: bool
    items: tuple[TriageQueueItemCard, ...]
    family_facets: tuple[ReadyTriageFamilyFacet, ...] = ()

    def to_dict(self) -> dict[str, object]:
        return {
            "tenant_id": self.tenant_id,
            "batch_id": self.batch_id,
            "group_by": self.group_by,
            "total_count": self.total_count,
            "staged_count": self.staged_count,
            "sealed_count": self.sealed_count,
            "filtered_count": self.filtered_count,
            "offset": self.offset,
            "limit": self.limit,
            "has_more": self.has_more,
            "items": [it.to_dict() for it in self.items],
            "family_facets": [f.to_dict() for f in self.family_facets],
        }


@dataclass(frozen=True, slots=True)
class BatchTriageQueueSnapshot:
    """Split Screen 5A Stage W5 triage queue: Amber cards vs Green auto-staged drawer."""

    tenant_id: str
    batch_id: str | None
    amber_overlap_clusters: tuple[TriageOverlapConflictGroup, ...]
    amber_single_cards: tuple[TriageQueueItemCard, ...]
    green_staged_items: tuple[TriageQueueItemCard, ...]
    current_family_epochs: dict[str, int]
    pending_w5_count: int
    outbox_rows_emitted_count: int = 0
    green_staged_total_count: int | None = None
    green_items_included: bool = True

    def to_dict(self) -> dict[str, object]:
        amber_total = sum(len(c.candidates) for c in self.amber_overlap_clusters) + len(
            self.amber_single_cards
        )
        green_total = (
            self.green_staged_total_count
            if self.green_staged_total_count is not None
            else len(self.green_staged_items)
        )
        return {
            "tenant_id": self.tenant_id,
            "batch_id": self.batch_id,
            "counts": {
                "amber_overlap_cluster_count": len(self.amber_overlap_clusters),
                "amber_single_card_count": len(self.amber_single_cards),
                "amber_total_items": amber_total,
                "green_staged_count": green_total,
                "pending_w5_count": self.pending_w5_count,
                "outbox_rows_emitted_count": self.outbox_rows_emitted_count,
            },
            "green_items_included": self.green_items_included,
            "current_family_epochs": {str(k): int(v) for k, v in self.current_family_epochs.items()},
            "amber_overlap_clusters": [c.to_dict() for c in self.amber_overlap_clusters],
            "amber_single_cards": [c.to_dict() for c in self.amber_single_cards],
            "green_staged_items": [g.to_dict() for g in self.green_staged_items],
        }


# ---------------------------------------------------------------------------
# Pure Deterministic Slot Density Extraction (`D2 = Q-SS-02 L109`)
# ---------------------------------------------------------------------------

_RE_SLOT_HEADER = re.compile(
    r"(?:^|\|)\s*(?:[0-9]{1,2}\s*[.)]|slot\s*[0-9]{1,2}|[A-Z]{1,3}\s*[:\-])\s*[A-Za-z]",
    re.IGNORECASE,
)
_RE_OPTION_CODE_LINE = re.compile(
    r"(?:^|\|)\s*([A-Z0-9]{1,6}(?:[-/][A-Z0-9]{1,6})?)\s*(?:\||:|—|-)\s*[A-Za-z0-9]",
)
_RE_CAD_FORMULA_SYMBOLIC = re.compile(
    r"\b(?:CC|PCD|ID|OD|L|H|W|D)\s*(?:=|\+|-)\s*[0-9A-Za-z+\-*/() ]{2,24}\b",
    re.IGNORECASE,
)


def _count_cad_signals(text: str, cad_dimensional_phrases: Sequence[str]) -> int:
    hits = len(_RE_CAD_FORMULA_SYMBOLIC.findall(text))
    if cad_dimensional_phrases:
        upper = text.upper()
        for phrase in cad_dimensional_phrases:
            if phrase and phrase in upper:
                hits += 1
    return hits


def extract_generative_slot_density_from_pages(
    pages: Sequence[PageTriageDigestSnippet],
    *,
    unit_indices: Sequence[int] | None = None,
    ordering_heading_phrases: Sequence[str] = (),
    cad_dimensional_phrases: Sequence[str] = (),
) -> GenerativeSlotDensityScore:
    """Deterministically scans `#05` anchors & page previews to score `GenerativeSlotDensityScore` (`D2`)."""
    allowed = frozenset(unit_indices) if unit_indices is not None else None
    ord_phrases = tuple(p.strip().upper() for p in ordering_heading_phrases if p.strip())
    cad_phrases = tuple(p.strip().upper() for p in cad_dimensional_phrases if p.strip())
    has_ordering_box = False
    slot_keys: set[str] = set()
    option_token_chars = 0
    cad_formula_hits = 0
    spec_table_count = 0

    for page in pages:
        if allowed is not None and page.unit_index not in allowed:
            continue
        if page.ordering_box_count > 0:
            has_ordering_box = True
        spec_table_count += max(0, int(page.spec_table_count))

        anchor_spec_tables = 0
        for anch in page.anchors:
            kind_up = anch.anchor_kind.upper()
            preview = anch.markdown_preview or ""
            if kind_up == "PDF_ORDERING_BOX":
                has_ordering_box = True
                for line_idx, raw_line in enumerate(preview.splitlines()):
                    line = raw_line.strip()
                    if not line:
                        continue
                    if _RE_SLOT_HEADER.search(line):
                        slot_keys.add(f"p{page.unit_index}:{line_idx}:{line[:24].upper()}")
                    for opt_match in _RE_OPTION_CODE_LINE.finditer(line):
                        tok = opt_match.group(1).strip()
                        option_token_chars += len(tok)
            elif kind_up == "PDF_SPEC_TABLE":
                anchor_spec_tables += 1
                c_cnt = _count_cad_signals(preview, cad_phrases)
                if anch.has_dimensional_mm or c_cnt > 0:
                    cad_formula_hits += max(1, c_cnt)
            elif kind_up in ("PDF_FIGURE_CALLOUT", "PDF_PROSE_BLOCK"):
                cad_formula_hits += _count_cad_signals(preview, cad_phrases)

        if page.spec_table_count == 0 and anchor_spec_tables > 0:
            spec_table_count += anchor_spec_tables

        # Fallback scan on page text excerpt when anchors were compact summaries (`0` hardcoded English words!)
        if not page.anchors and page.full_text_excerpt:
            norm_txt = page.full_text_excerpt.replace("\xa0", " ")
            upper_txt = re.sub(r"[ \t]+", " ", norm_txt).upper()
            if ord_phrases and any(p in upper_txt for p in ord_phrases):
                has_ordering_box = True
            for line_idx, raw_line in enumerate(norm_txt.splitlines()):
                line = re.sub(r"[ \t]+", " ", raw_line).strip()
                if not line:
                    continue
                if has_ordering_box and _RE_SLOT_HEADER.search(line):
                    slot_keys.add(f"txt:{page.unit_index}:{line_idx}:{line[:24].upper()}")
                if has_ordering_box:
                    for opt_match in _RE_OPTION_CODE_LINE.finditer(line):
                        option_token_chars += len(opt_match.group(1).strip())
            cad_formula_hits += _count_cad_signals(norm_txt, cad_phrases)

    return GenerativeSlotDensityScore(
        has_ordering_box=has_ordering_box,
        slot_count=len(slot_keys),
        total_option_token_chars=option_token_chars,
        cad_formula_count=cad_formula_hits,
        spec_table_count=spec_table_count,
    )


# ---------------------------------------------------------------------------
# Pure Invariant Enforcement & Clamping (`D1`, `D3`, `D4 Option 2`, `Q-S1P-10`)
# ---------------------------------------------------------------------------


def is_strictly_increasing_units(unit_indices: Sequence[int], *, total_units: int) -> bool:
    """Mirrors `migrations/005.sql:396-411` `supply_is_strictly_increasing_smallint_array` + upper bound."""
    if not unit_indices:
        return False
    prev = 0
    for u in unit_indices:
        if not isinstance(u, int) or isinstance(u, bool):
            return False
        if u < 1 or u > total_units or u <= prev:
            return False
        prev = u
    return True


def infer_slice_topology(
    unit_indices: Sequence[int],
    *,
    total_units: int,
    co_printed: bool = False,
) -> SliceTopology:
    """Deterministically classifies canonical `SliceTopology` for any valid `unit_indices`."""
    if co_printed:
        return SliceTopology.CO_PRINTED_SHARED_PAGES
    if len(unit_indices) == total_units and tuple(unit_indices) == tuple(range(1, total_units + 1)):
        return SliceTopology.FULL_ARTIFACT
    if unit_indices and tuple(unit_indices) == tuple(range(unit_indices[0], unit_indices[-1] + 1)):
        return SliceTopology.CONTIGUOUS_RANGE
    return SliceTopology.SPARSE_PAGE_SET


def compute_and_enforce_triage_invariants(
    *,
    artifact_id: str,
    original_filename: str,
    total_units: int,
    evidence_band: EvidenceBand,
    proposed_slices: Sequence[ProposedArtifactSlice],
    has_lexical_typo_correction: bool = False,
    is_multi_family_compendium_split: bool = False,
    has_authority_conflict_with_existing: bool = False,
    valid_block_lexoranks: frozenset[str] | None = None,
    valid_existing_artifact_ids: frozenset[str] | None = None,
    min_optical_conf_bps: int = 10_000,
    basis_family_epochs: Mapping[str, int] | None = None,
    adapter_name: str = "structural_local",
    wire_schema_sha256: str | None = None,
    page1_heading: str | None = None,
    cover_title_clamped_to_amber: bool = False,
    triage_tier: str | None = None,
    model_deployment_name: str | None = None,
    triage_rationale_summary: str = "",
    tier_a_hint_delta: TierAHintDelta | None = None,
    w3c_trace_id: str | None = None,
) -> SourceTriageProposal:
    """Pure Python owner of `triage_confidence_bps`, Depth Law `D1`, `D3`, and `D4 Option 2` clamping.

    - Maps `evidence_band` -> base bps (`EXACT=9700`, `STRONG=9100`, `INFERRED=8000`, `AMBIGUOUS=6000`).
    - Clamps `C4_MARKET_COMPENDIUM` slices to `t_grammar=NONE, t_physics=NONE, t_statutory=NONE` (`Depth Law D1`).
    - Validates `unit_indices` strictly increasing within `[1..total_units]`, `CO_PRINTED_SHARED_PAGES`
      `len(family_selector_hint.strip()) >= 8`, non-empty `target_family_code` & `variant_partition_key`,
      and optional FK membership of `supersedes_artifact_id` & `cited_block_lexoranks`.
    - On ANY broken invariant -> quarantines (`triage_confidence_bps = 0`, `QUARANTINED_INVARIANT_VIOLATION`).
    - On ANY `D4 Option 2` trigger (`typo`, `multi_split`, `conflict`, `len(slices) > 1`, or
      `any(s.slice_topology != FULL_ARTIFACT)`) -> clamps `triage_confidence_bps <= 8800`.
    """
    safe_total = max(1, int(total_units))
    violations: list[str] = []
    clamp_reasons: list[str] = []
    normalized_slices: list[ProposedArtifactSlice] = []

    if not proposed_slices:
        violations.append("EMPTY_PROPOSED_SLICES")

    seen_unique_slice_keys: set[tuple[str, str, str]] = set()
    for idx, sl in enumerate(proposed_slices, start=1):
        fam = sl.target_family_code.strip().upper()
        part = sl.variant_partition_key.strip() or "ROOT"
        if not fam:
            violations.append(f"SLICE_{idx}_EMPTY_FAMILY_CODE")
        if not is_strictly_increasing_units(sl.unit_indices, total_units=safe_total):
            violations.append(f"SLICE_{idx}_INVALID_UNIT_INDICES:{list(sl.unit_indices)}/{safe_total}")

        if sl.slice_topology == SliceTopology.CO_PRINTED_SHARED_PAGES:
            hint_clean = (sl.family_selector_hint or "").strip()
            if len(hint_clean) < MIN_CO_PRINTED_SELECTOR_HINT_LEN:
                violations.append(f"SLICE_{idx}_CO_PRINTED_SELECTOR_HINT_TOO_SHORT")

        if valid_existing_artifact_ids is not None and sl.supersedes_artifact_id:
            if sl.supersedes_artifact_id not in valid_existing_artifact_ids:
                violations.append(f"SLICE_{idx}_UNKNOWN_SUPERSEDES_ARTIFACT_ID:{sl.supersedes_artifact_id}")

        if valid_block_lexoranks is not None and valid_block_lexoranks and sl.cited_block_lexoranks:
            unknown_ranks = [r for r in sl.cited_block_lexoranks if r not in valid_block_lexoranks]
            if unknown_ranks:
                violations.append(f"SLICE_{idx}_UNKNOWN_CITED_LEXORANKS:{','.join(unknown_ranks[:3])}")

        uniq_key = (fam, part, sl.slice_role.value)
        if uniq_key in seen_unique_slice_keys:
            violations.append(f"SLICE_{idx}_DUPLICATE_FAMILY_PARTITION_ROLE:{uniq_key}")
        seen_unique_slice_keys.add(uniq_key)

        # Depth Law D1: C4_MARKET_COMPENDIUM must never govern/enrich grammar, physics, or statutory certs!
        auth_vec = sl.authority_vector
        if sl.slice_role == SliceAuthorityRole.C4_MARKET_COMPENDIUM:
            if (
                auth_vec.t_grammar != AuthorityLevel.NONE
                or auth_vec.t_physics != AuthorityLevel.NONE
                or auth_vec.t_statutory != AuthorityLevel.NONE
            ):
                clamp_reasons.append("DEPTH_LAW_D1_C4_COMPENDIUM_CLAMPED")
            auth_vec = SixDomainAuthorityVector(
                t_grammar=AuthorityLevel.NONE,
                t_physics=AuthorityLevel.NONE,
                t_statutory=AuthorityLevel.NONE,
                t_accessories=auth_vec.t_accessories
                if auth_vec.t_accessories in (AuthorityLevel.CITE_ONLY, AuthorityLevel.NONE)
                else AuthorityLevel.CITE_ONLY,
                t_marketing=auth_vec.t_marketing,
                t_enclosure=auth_vec.t_enclosure,
            )

        normalized_slices.append(
            replace(
                sl,
                target_family_code=fam,
                variant_partition_key=part,
                authority_vector=auth_vec,
                market_scope_tags=sl.market_scope_tags or (MarketScopeTag.GLOBAL_ALL,),
            )
        )

    eff_tier = triage_tier or ("TIER_B" if adapter_name.startswith("llm") else "TIER_A")
    eff_rationale = triage_rationale_summary.strip() or (
        normalized_slices[0].rationale_summary if normalized_slices else ""
    )

    if violations:
        fallback_slice = ProposedArtifactSlice(
            target_family_code="UNCLASSIFIED_QUARANTINE",
            variant_partition_key="ROOT",
            slice_role=SliceAuthorityRole.C1_SUMMARY_COMPANION,
            slice_topology=SliceTopology.FULL_ARTIFACT,
            unit_indices=tuple(range(1, safe_total + 1)),
            authority_vector=default_authority_vector_for_role(SliceAuthorityRole.C1_SUMMARY_COMPANION),
            density_score=GenerativeSlotDensityScore(False, 0, 0, 0, 0),
            rationale_summary="Quarantined due to Stage W5 invariant violation; Steward review required.",
        )
        return SourceTriageProposal(
            artifact_id=artifact_id,
            original_filename=original_filename,
            total_units=safe_total,
            evidence_band=EvidenceBand.AMBIGUOUS_OR_CONFLICT,
            triage_confidence_bps=0,
            outcome_status=TriageOutcomeStatus.QUARANTINED_INVARIANT_VIOLATION,
            proposed_slices=tuple(normalized_slices) if normalized_slices else (fallback_slice,),
            has_lexical_typo_correction=has_lexical_typo_correction,
            is_multi_family_compendium_split=is_multi_family_compendium_split,
            has_authority_conflict_with_existing=has_authority_conflict_with_existing,
            adapter_name=adapter_name,
            wire_schema_sha256=wire_schema_sha256,
            clamp_reasons=tuple(clamp_reasons),
            invariant_violations=tuple(violations),
            basis_family_epochs=dict(basis_family_epochs or {}),
            min_optical_conf_bps=min_optical_conf_bps,
            page1_heading=page1_heading,
            triage_tier=eff_tier,
            model_deployment_name=model_deployment_name,
            triage_rationale_summary=eff_rationale,
            tier_a_hint_delta=tier_a_hint_delta,
            w3c_trace_id=w3c_trace_id,
        )

    conf_bps = EVIDENCE_BAND_TO_BPS[evidence_band]

    # Locked D4 Option 2 clamping rules (`<= 8800 bps` -> forces Steward Amber review!)
    if has_lexical_typo_correction:
        clamp_reasons.append("LEXICAL_TYPO_CORRECTION")
    if is_multi_family_compendium_split or len(normalized_slices) > 1:
        clamp_reasons.append("MULTI_FAMILY_OR_MULTI_SLICE_SPLIT")
    if has_authority_conflict_with_existing:
        clamp_reasons.append("C1_AUTHORITY_CONFLICT")
    if any(s.slice_topology != SliceTopology.FULL_ARTIFACT for s in normalized_slices):
        clamp_reasons.append("NON_FULL_ARTIFACT_TOPOLOGY_REQUIRES_STEWARD_PIN")
    # Per Q-S1P-10 L72/L242 + live 428-page rev=10 proof (`hsgu6u2`): single-anchor CAD/Dual-Witness
    # OCR dips (< 9500 bps on 82.5% of real pages) belong to Stage W8 `#15` `Q-SS-14` `2x` VLM zoom,
    # NOT Stage W5 file/page-set sorting. Keep `min_optical_conf_bps` as telemetry and clamp W5 only
    # when the scan itself is unreadable (`<= 0 bps`).
    if min_optical_conf_bps <= 0:
        clamp_reasons.append("OPTICAL_SCAN_UNREADABLE")
    if cover_title_clamped_to_amber:
        clamp_reasons.append("COVER_TITLE_LOGO_ONLY_AMBER_CLAMP")

    if clamp_reasons:
        # Depth Law D1 alone does not imply ambiguity on a clean single FULL_ARTIFACT C4 compendium,
        # unless another D4 trigger also fired.
        non_depth_triggers = [r for r in clamp_reasons if r != "DEPTH_LAW_D1_C4_COMPENDIUM_CLAMPED"]
        if non_depth_triggers:
            conf_bps = min(conf_bps, OVERLAP_OR_SPLIT_AMBER_CAP_BPS)

    return SourceTriageProposal(
        artifact_id=artifact_id,
        original_filename=original_filename,
        total_units=safe_total,
        evidence_band=evidence_band,
        triage_confidence_bps=conf_bps,
        outcome_status=TriageOutcomeStatus.PROPOSED_CLEAN,
        proposed_slices=tuple(normalized_slices),
        has_lexical_typo_correction=has_lexical_typo_correction,
        is_multi_family_compendium_split=is_multi_family_compendium_split or len(normalized_slices) > 1,
        has_authority_conflict_with_existing=has_authority_conflict_with_existing,
        adapter_name=adapter_name,
        wire_schema_sha256=wire_schema_sha256,
        clamp_reasons=tuple(clamp_reasons),
        invariant_violations=(),
        basis_family_epochs=dict(basis_family_epochs or {}),
        min_optical_conf_bps=min_optical_conf_bps,
        page1_heading=page1_heading,
        triage_tier=eff_tier,
        model_deployment_name=model_deployment_name,
        triage_rationale_summary=eff_rationale,
        tier_a_hint_delta=tier_a_hint_delta,
        w3c_trace_id=w3c_trace_id,
    )


def is_proposal_green_auto_stageable(proposal: SourceTriageProposal) -> bool:
    """Returns True iff proposal passes locked `D3 (9500 bps)` + `D4 Option 2` green bar."""
    if proposal.outcome_status != TriageOutcomeStatus.PROPOSED_CLEAN:
        return False
    if proposal.triage_confidence_bps < GREEN_AUTO_STAGE_THRESHOLD_BPS:
        return False
    if proposal.min_optical_conf_bps <= 0:
        return False
    if proposal.has_lexical_typo_correction or proposal.is_multi_family_compendium_split:
        return False
    if proposal.has_authority_conflict_with_existing:
        return False
    if len(proposal.proposed_slices) != 1:
        return False
    if proposal.proposed_slices[0].slice_topology != SliceTopology.FULL_ARTIFACT:
        return False
    return True


def detect_cohort_c1_overlaps_and_clamp(
    proposals: Sequence[SourceTriageProposal],
    existing_active_slices: Sequence[ExistingActiveSliceSummary] = (),
) -> tuple[tuple[SourceTriageProposal, ...], dict[tuple[str, str], tuple[str, ...]]]:
    """Detects intra-cohort AND existing-DB `C1_GENERATIVE_MASTER` collisions and clamps all competitors `<= 8800 bps`."""
    existing_c1_by_key: dict[tuple[str, str], list[str]] = {}
    for ex in existing_active_slices:
        if ex.slice_role == SliceAuthorityRole.C1_GENERATIVE_MASTER:
            k = (ex.target_family_code.strip().upper(), ex.variant_partition_key.strip() or "ROOT")
            existing_c1_by_key.setdefault(k, []).append(ex.artifact_id)

    cohort_c1_by_key: dict[tuple[str, str], list[str]] = {}
    for prop in proposals:
        for sl in prop.proposed_slices:
            if sl.slice_role == SliceAuthorityRole.C1_GENERATIVE_MASTER:
                k = (sl.target_family_code.strip().upper(), sl.variant_partition_key.strip() or "ROOT")
                cohort_c1_by_key.setdefault(k, []).append(prop.artifact_id)

    conflicting_keys: dict[tuple[str, str], tuple[str, ...]] = {}
    for key, art_ids in cohort_c1_by_key.items():
        distinct_new = set(art_ids)
        distinct_existing = {aid for aid in existing_c1_by_key.get(key, ()) if aid not in distinct_new}
        if len(distinct_new) >= 2 or (len(distinct_new) >= 1 and len(distinct_existing) >= 1):
            conflicting_keys[key] = tuple(sorted(distinct_new | distinct_existing))

    updated: list[SourceTriageProposal] = []
    for prop in proposals:
        hit_keys = [
            (sl.target_family_code.strip().upper(), sl.variant_partition_key.strip() or "ROOT")
            for sl in prop.proposed_slices
            if sl.slice_role == SliceAuthorityRole.C1_GENERATIVE_MASTER
            and (sl.target_family_code.strip().upper(), sl.variant_partition_key.strip() or "ROOT")
            in conflicting_keys
        ]
        if hit_keys:
            reasons = list(prop.clamp_reasons)
            if "C1_AUTHORITY_CONFLICT" not in reasons:
                reasons.append("C1_AUTHORITY_CONFLICT")
            updated.append(
                replace(
                    prop,
                    triage_confidence_bps=min(prop.triage_confidence_bps, OVERLAP_OR_SPLIT_AMBER_CAP_BPS),
                    has_authority_conflict_with_existing=True,
                    clamp_reasons=tuple(reasons),
                )
            )
        else:
            updated.append(prop)
    return tuple(updated), conflicting_keys


def recommend_overlap_resolution_mode(
    candidates: Sequence[TriageQueueItemCard],
    existing_active_slices: Sequence[ExistingActiveSliceSummary] = (),
    *,
    target_family_code: str | None = None,
) -> tuple[OverlapResolutionMode, str]:
    """Deterministically recommends the best of the 4 Overlap Resolution modes for Screen 5A."""
    fam_upper = target_family_code.strip().upper() if target_family_code else None

    def _matching_slices(card: TriageQueueItemCard) -> tuple[ProposedArtifactSlice, ...]:
        if card.proposal is None:
            return ()
        if not fam_upper:
            return card.proposal.proposed_slices
        matched = tuple(s for s in card.proposal.proposed_slices if s.target_family_code.upper() == fam_upper)
        return matched if matched else card.proposal.proposed_slices

    # Mode 2 check (`A3`): candidates carry >= 1 distinct sub-series partition key alongside a base brochure
    # (or >= 2 distinct sub-series keys) -> keep all as distinct C1 Masters (`Q-SS-02 § 2.2`)!
    suggested_parts = {
        sl.suggested_variant_partition_key
        for c in candidates
        for sl in _matching_slices(c)
        if sl.suggested_variant_partition_key and sl.suggested_variant_partition_key != "ROOT"
    }
    if (len(candidates) >= 2 and len(suggested_parts) >= 1) or len(suggested_parts) >= 2:
        return (
            OverlapResolutionMode.MODE_2_VARIANT_PARTITION,
            f"Detected sub-series partition key(s) ({', '.join(sorted(suggested_parts))}); keep each variant as a C1 Master.",
        )

    # Mode 4 check (`A2`): recommend Separate Cousin Family ONLY when candidates resolve to distinct family codes
    # (never when >= 2 candidates ALREADY share the same cousin code — that's Mode 1 Primary + Summary!).
    cousin_hints = [
        sl.cousin_taxonomy_edge_hint
        for c in candidates
        for sl in _matching_slices(c)
        if sl.cousin_taxonomy_edge_hint
    ]
    if cousin_hints:
        resolved_codes = {
            str(
                (sl.cousin_taxonomy_edge_hint or {}).get("cousin_family_code")
                or sl.target_family_code
            )
            .strip()
            .upper()
            for c in candidates
            for sl in _matching_slices(c)
        }
        has_distinct_cousin_separation = len(resolved_codes) >= 2 or (
            fam_upper is not None and any(code != fam_upper for code in resolved_codes)
        )
        if has_distinct_cousin_separation:
            return (
                OverlapResolutionMode.MODE_4_SEPARATE_COUSIN_FAMILY,
                "Distinct cousin family prefix detected; keep standalone family code and record cousin link.",
            )

    # Mode 3 check: single incoming candidate colliding with an already-committed DB slice
    if len(candidates) == 1 and existing_active_slices:
        return (
            OverlapResolutionMode.MODE_3_SUPERSEDE_PRIOR,
            "New upload overlaps an existing active C1 master; supersede prior revision or demote to summary.",
        )

    # Default Mode 1: highest GenerativeSlotDensityScore brochure as C1 Master, companion as C1 Summary
    def _cluster_pts(card: TriageQueueItemCard) -> int:
        ms = _matching_slices(card)
        if ms:
            return max(s.density_score.score_points for s in ms)
        return card.proposal.primary_density_points if card.proposal else 0

    ranked = sorted(
        candidates,
        key=lambda c: (_cluster_pts(c), c.total_units),
        reverse=True,
    )
    if ranked:
        top = ranked[0]
        top_pts = _cluster_pts(top)
        return (
            OverlapResolutionMode.MODE_1_PRIMARY_AND_SUMMARY,
            f"Recommend '{top.original_filename}' as C1 Primary Master ({top_pts} density pts) and companions as C1 Summary.",
        )
    return (
        OverlapResolutionMode.MODE_1_PRIMARY_AND_SUMMARY,
        "Recommend highest-density brochure as C1 Primary Master.",
    )


# ---------------------------------------------------------------------------
# Steward 4-Mode Validation & RFC-8785 Pin Payload Builder (`Q-S1P-16`)
# ---------------------------------------------------------------------------


def validate_steward_resolution_command(
    command: StewardTriageResolutionCommand,
    *,
    artifact_total_units: Mapping[str, int],
) -> tuple[str, ...]:
    """Validates Mode 1..4 / single-artifact Steward resolution invariants before DB lock acquisition."""
    errors: list[str] = []
    if not command.items:
        return ("EMPTY_RESOLUTION_ITEMS",)

    active_c1_keys: set[tuple[str, str]] = set()
    all_slices: list[tuple[str, ProposedArtifactSlice]] = []

    for item in command.items:
        total_u = artifact_total_units.get(item.artifact_id)
        if total_u is None:
            errors.append(f"UNKNOWN_ARTIFACT_ID:{item.artifact_id}")
            continue
        if not item.slices:
            errors.append(f"EMPTY_SLICES_FOR_ARTIFACT:{item.artifact_id}")
            continue
        seen_local: set[tuple[str, str, str]] = set()
        for idx, sl in enumerate(item.slices, start=1):
            fam = sl.target_family_code.strip().upper()
            part = sl.variant_partition_key.strip() or "ROOT"
            if not fam:
                errors.append(f"{item.artifact_id}:SLICE_{idx}_EMPTY_FAMILY")
            if not is_strictly_increasing_units(sl.unit_indices, total_units=total_u):
                errors.append(f"{item.artifact_id}:SLICE_{idx}_INVALID_UNITS")
            if sl.slice_topology == SliceTopology.CO_PRINTED_SHARED_PAGES:
                if len((sl.family_selector_hint or "").strip()) < MIN_CO_PRINTED_SELECTOR_HINT_LEN:
                    errors.append(f"{item.artifact_id}:SLICE_{idx}_CO_PRINTED_HINT_LT_8")
            local_k = (fam, part, sl.slice_role.value)
            if local_k in seen_local:
                errors.append(f"{item.artifact_id}:DUPLICATE_SLICE_ROLE:{local_k}")
            seen_local.add(local_k)
            if sl.slice_role == SliceAuthorityRole.C1_GENERATIVE_MASTER:
                c1_k = (fam, part)
                if c1_k in active_c1_keys:
                    errors.append(f"DUPLICATE_C1_GENERATIVE_MASTER_IN_RESOLUTION:{c1_k}")
                active_c1_keys.add(c1_k)
            all_slices.append((item.artifact_id, sl))

    # Mode-specific structural guardrails (`dict` dispatch, zero 3+ string `if/elif` chains)
    def _check_direct_generative_mode() -> None:
        roles = {sl.slice_role for _, sl in all_slices}
        if SliceAuthorityRole.C1_GENERATIVE_MASTER not in roles:
            errors.append("MODE_1_REQUIRES_AT_LEAST_ONE_C1_GENERATIVE_MASTER")

    def _check_variant_partition_mode() -> None:
        c1_parts = [
            sl.variant_partition_key.strip()
            for _, sl in all_slices
            if sl.slice_role == SliceAuthorityRole.C1_GENERATIVE_MASTER
        ]
        if len(c1_parts) < 2 or len(set(c1_parts)) < 2:
            errors.append("MODE_2_REQUIRES_DISTINCT_VARIANT_PARTITION_KEYS")

    def _check_supersede_prior_mode() -> None:
        if not command.superseded_slice_ids:
            errors.append("MODE_3_REQUIRES_SUPERSEDED_SLICE_IDS")

    def _check_separate_cousin_mode() -> None:
        c1_fams = {
            sl.target_family_code.strip().upper()
            for _, sl in all_slices
            if sl.slice_role == SliceAuthorityRole.C1_GENERATIVE_MASTER
        }
        if not c1_fams:
            errors.append("MODE_4_REQUIRES_STANDALONE_COUSIN_FAMILY_CODE")
        for _, sl in all_slices:
            if sl.variant_partition_key.strip() != "ROOT":
                errors.append("MODE_4_REQUIRES_ROOT_VARIANT_PARTITION_KEY")

    def _check_single() -> None:
        return None

    mode_validators = {
        OverlapResolutionMode.MODE_1_PRIMARY_AND_SUMMARY: _check_direct_generative_mode,
        OverlapResolutionMode.MODE_2_VARIANT_PARTITION: _check_variant_partition_mode,
        OverlapResolutionMode.MODE_3_SUPERSEDE_PRIOR: _check_supersede_prior_mode,
        OverlapResolutionMode.MODE_4_SEPARATE_COUSIN_FAMILY: _check_separate_cousin_mode,
        OverlapResolutionMode.SINGLE_ARTIFACT_SLICE_PIN: _check_single,
    }
    mode_validators[command.resolution_mode]()
    return tuple(errors)


def build_steward_triage_pin_jcs_payload(
    *,
    tenant_id: str,
    steward_oid: str,
    steward_display: str,
    roles_exercised: Sequence[str],
    command: StewardTriageResolutionCommand,
    committed_slice_ids: Sequence[str],
    new_family_epochs: Mapping[str, int],
) -> tuple[dict[str, object], bytes, str]:
    """Builds canonical `RFC-8785` `pin_payload_jcs_json`, raw JCS bytes, and `SHA-256` digest."""
    payload: dict[str, object] = {
        "schema_version": "supply.triage.pin.v1",
        "tenant_id": tenant_id,
        "resolution_mode": command.resolution_mode.value,
        "steward_oid": steward_oid,
        "steward_display": steward_display,
        "roles_exercised": sorted(str(r) for r in roles_exercised),
        "expected_family_epochs": {
            str(k).upper(): int(v) for k, v in sorted(command.expected_family_epochs.items())
        },
        "new_family_epochs": {
            str(k).upper(): int(v) for k, v in sorted(new_family_epochs.items())
        },
        "superseded_slice_ids": sorted(str(s) for s in command.superseded_slice_ids),
        "committed_slice_ids": sorted(str(s) for s in committed_slice_ids),
        "steward_note": command.steward_note.strip()[:512],
        "items": [
            {
                "job_id": it.job_id,
                "artifact_id": it.artifact_id,
                "extraction_gen": it.extraction_gen,
                "slices": [
                    {
                        "target_family_code": sl.target_family_code.strip().upper(),
                        "variant_partition_key": sl.variant_partition_key.strip() or "ROOT",
                        "slice_role": sl.slice_role.value,
                        "slice_topology": sl.slice_topology.value,
                        "unit_indices": list(sl.unit_indices),
                        "family_selector_hint": sl.family_selector_hint,
                        "market_scope_tags": [t.value for t in sl.market_scope_tags],
                        "authority_vector": sl.authority_vector.to_dict(),
                        "cousin_taxonomy_edge_hint": sl.cousin_taxonomy_edge_hint,
                    }
                    for sl in it.slices
                ],
            }
            for it in command.items
        ],
    }
    jcs_bytes = canonicalize_jcs_bytes(payload)
    jcs_sha = hashlib.sha256(jcs_bytes).hexdigest()
    return payload, jcs_bytes, jcs_sha

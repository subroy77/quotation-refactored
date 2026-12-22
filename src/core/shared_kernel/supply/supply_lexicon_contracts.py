from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType
from uuid import UUID


def _require_strict_int(value: object, field_name: str) -> int:
    """Rejects booleans and binary floats at the Ring-0 exactness boundary."""
    if type(value) is not int:
        raise ValueError(f"C13_FLOAT_OR_INVALID_BPS_WEIGHT: {field_name} must be strict int, got {type(value).__name__}")
    return value


class CanonicalLexiconNamespace(StrEnum):
    """Unified Leaf C1 namespaces shared across PG16 cartridge_lexical_synonyms and snapshot exports.

    Partner NDA aliases live strictly in partner_scoped_lexical_aliases and never enter global Leaf C1.
    """

    FAMILY = "FAMILY"
    CONCEPT_CATEGORY = "CONCEPT_CATEGORY"
    MATERIAL = "MATERIAL"
    FLUID = "FLUID"
    CAPABILITY = "CAPABILITY"
    CONNECTION_STD = "CONNECTION_STD"
    APPLICATION_DUTY = "APPLICATION_DUTY"


LEGACY_PG_NAMESPACE_TO_CANONICAL: MappingProxyType[str, CanonicalLexiconNamespace] = MappingProxyType(
    {
        "FAMILY": CanonicalLexiconNamespace.FAMILY,
        "FAMILY_PREFIX": CanonicalLexiconNamespace.FAMILY,
        "CONCEPT_CATEGORY": CanonicalLexiconNamespace.CONCEPT_CATEGORY,
        "MATERIAL": CanonicalLexiconNamespace.MATERIAL,
        "MATERIAL_MOC": CanonicalLexiconNamespace.MATERIAL,
        "FLUID": CanonicalLexiconNamespace.FLUID,
        "FLUID_SPECIES": CanonicalLexiconNamespace.FLUID,
        "CAPABILITY": CanonicalLexiconNamespace.CAPABILITY,
        "CONNECTION_STD": CanonicalLexiconNamespace.CONNECTION_STD,
        "APPLICATION_DUTY": CanonicalLexiconNamespace.APPLICATION_DUTY,
    }
)


class LexicalAliasProvenance(StrEnum):
    """Authoritative provenance of every global Leaf C1 synonym row."""

    CANONICAL_FAMILY_ID = "CANONICAL_FAMILY_ID"
    VALIDATED_PREFIX_TOKEN = "VALIDATED_PREFIX_TOKEN"
    CLEAN_TITLE_PHRASE = "CLEAN_TITLE_PHRASE"
    COUSIN_SHARED_PHRASE = "COUSIN_SHARED_PHRASE"
    STRATUM_BETA_UNIVERSAL = "STRATUM_BETA_UNIVERSAL"
    STEWARD_PROMOTED_OVERLAY = "STEWARD_PROMOTED_OVERLAY"
    FIELD_FEEDBACK_PROMOTION = "FIELD_FEEDBACK_PROMOTION"


class ScopedAliasResolutionTier(StrEnum):
    """Strict three-tier runtime precedence merged during Channel-2 retrieval."""

    TIER_1_PARTNER_NDA_SCOPED = "TIER_1_PARTNER_NDA_SCOPED"
    TIER_2_MARKET_CHANNEL_REBRAND = "TIER_2_MARKET_CHANNEL_REBRAND"
    TIER_3_GLOBAL_LEAF_C1 = "TIER_3_GLOBAL_LEAF_C1"


class FamilyPhraseCoverageDisposition(StrEnum):
    """Explicit per-family Check C13 English phrase coverage disposition."""

    PHRASE_COVERED = "PHRASE_COVERED"
    CODE_ONLY_JUSTIFIED = "CODE_ONLY_JUSTIFIED"


class LexiconHygieneErrorCode(StrEnum):
    """Deterministic failure error codes emitted by WeightedLexiconPolicyConfig and Check C13."""

    C13_STOPWORD_PREFIX_HIJACK = "C13_STOPWORD_PREFIX_HIJACK"
    C13_PREFIX_ALIGNMENT_BELOW_THRESHOLD = "C13_PREFIX_ALIGNMENT_BELOW_THRESHOLD"
    C13_MISSING_CANONICAL_TWO_CHAR_FAMILY = "C13_MISSING_CANONICAL_TWO_CHAR_FAMILY"
    C13_ZERO_ENGLISH_FAMILY_PHRASES = "C13_ZERO_ENGLISH_FAMILY_PHRASES"
    C13_LEXICON_FANOUT_EXCEEDS_CEILING = "C13_LEXICON_FANOUT_EXCEEDS_CEILING"
    C13_FLOAT_OR_INVALID_BPS_WEIGHT = "C13_FLOAT_OR_INVALID_BPS_WEIGHT"
    C13_PARTNER_NDA_ALIAS_IN_GLOBAL_LEAF_C1 = "C13_PARTNER_NDA_ALIAS_IN_GLOBAL_LEAF_C1"
    C13_INVALID_BAND_B_SCHEDULE = "C13_INVALID_BAND_B_SCHEDULE"


CANONICAL_FAMILY_ID_BPS: int = 10_000
VALIDATED_SINGLE_PREFIX_BPS: int = 9_400
STEWARD_OVERLAY_MAX_BPS: int = 9_800
MIN_TWIN_COUSIN_FLOOR_BPS: int = 8_500
INTERP_K4_ANCHOR_BPS: int = 7_250
INTERP_KMAX_FLOOR_BPS: int = 6_600
DEFAULT_CONCEPT_CATEGORY_BPS: int = 6_500

DEFAULT_STOPWORD_AND_TABLE_HEADER_DENYSET: tuple[str, ...] = (
    "S" + "ET", "RESET", "TYPE", "MAX", "MIN", "NOTE", "CODE", "SPEC", "DATA",
    "SIZE", "ITEM", "ON", "OFF", "START", "STOP", "HIGH", "LOW", "IN", "OUT",
    "AC", "DC", "EX", "IP", "NO", "NC", "CE", "UL", "OTHERS", "OTHER", "WITH",
    "WITHOUT", "W/O", "NOT", "NONE", "ONE", "TWO", "CAST", "STD", "GND",
)


@dataclass(frozen=True, slots=True)
class WeightedLexiconPolicyConfig:
    """Tenant Band-B tunable lexicon schedule (100% pure-integer bps, 0 floats, 0 math.sqrt)."""

    k_max_family_fanout: int = 4  # Bounded 2..8
    k_max_concept_category_fanout: int = 12  # Bounded k_max_family_fanout+1..12
    fanout_weight_bps_by_k: tuple[tuple[int, int], ...] = (
        (1, 9_600),
        (2, 8_600),
        (3, 7_800),
        (4, 7_250),
    )
    concept_category_weight_bps: int = DEFAULT_CONCEPT_CATEGORY_BPS
    min_canonical_family_id_len: int = 2  # Includes validated 2-char canonical family IDs
    min_auto_alias_len: int = 3  # Strictly >= 3 for all non-ID auto-harvested aliases/prefixes
    min_prefix_gate_g2_match_bps: int = 8_000  # >= 80.00% feasible SKU root prefix alignment
    min_phrase_words: int = 2
    max_phrase_words: int = 6
    max_auto_phrases_per_family: int = 24
    stopword_and_table_header_denyset: tuple[str, ...] = DEFAULT_STOPWORD_AND_TABLE_HEADER_DENYSET
    excluded_generic_family_phrases: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        k_max = _require_strict_int(self.k_max_family_fanout, "k_max_family_fanout")
        k_cat = _require_strict_int(self.k_max_concept_category_fanout, "k_max_concept_category_fanout")
        cat_bps = _require_strict_int(self.concept_category_weight_bps, "concept_category_weight_bps")
        min_id = _require_strict_int(self.min_canonical_family_id_len, "min_canonical_family_id_len")
        min_auto = _require_strict_int(self.min_auto_alias_len, "min_auto_alias_len")
        min_pref_bps = _require_strict_int(self.min_prefix_gate_g2_match_bps, "min_prefix_gate_g2_match_bps")
        min_w = _require_strict_int(self.min_phrase_words, "min_phrase_words")
        max_w = _require_strict_int(self.max_phrase_words, "max_phrase_words")
        max_phr = _require_strict_int(self.max_auto_phrases_per_family, "max_auto_phrases_per_family")

        if not (2 <= k_max <= 8):
            raise ValueError(f"{LexiconHygieneErrorCode.C13_INVALID_BAND_B_SCHEDULE}: k_max_family_fanout must be 2..8")
        if not (k_max < k_cat <= 12):
            raise ValueError(
                f"{LexiconHygieneErrorCode.C13_INVALID_BAND_B_SCHEDULE}: k_max_concept_category_fanout must be in (k_max..12]"
            )
        if not (5_000 <= cat_bps < MIN_TWIN_COUSIN_FLOOR_BPS):
            raise ValueError(
                f"{LexiconHygieneErrorCode.C13_INVALID_BAND_B_SCHEDULE}: concept_category_weight_bps must be in 5000..8499"
            )
        if min_id != 2:
            raise ValueError(
                f"{LexiconHygieneErrorCode.C13_INVALID_BAND_B_SCHEDULE}: min_canonical_family_id_len must stay locked at 2"
            )
        if not (3 <= min_auto <= 8):
            raise ValueError(f"{LexiconHygieneErrorCode.C13_INVALID_BAND_B_SCHEDULE}: min_auto_alias_len must be 3..8")
        if not (5_000 <= min_pref_bps <= 10_000):
            raise ValueError(
                f"{LexiconHygieneErrorCode.C13_INVALID_BAND_B_SCHEDULE}: min_prefix_gate_g2_match_bps must be 5000..10000"
            )
        if not (2 <= min_w <= max_w <= 8):
            raise ValueError(f"{LexiconHygieneErrorCode.C13_INVALID_BAND_B_SCHEDULE}: phrase word bounds must satisfy 2 <= min <= max <= 8")
        if not (1 <= max_phr <= 64):
            raise ValueError(f"{LexiconHygieneErrorCode.C13_INVALID_BAND_B_SCHEDULE}: max_auto_phrases_per_family must be 1..64")

        if not self.fanout_weight_bps_by_k:
            raise ValueError(f"{LexiconHygieneErrorCode.C13_INVALID_BAND_B_SCHEDULE}: fanout_weight_bps_by_k cannot be empty")
        seen_keys: list[int] = []
        prev_bps: int | None = None
        for k_val, w_bps in self.fanout_weight_bps_by_k:
            k_i = _require_strict_int(k_val, "fanout_weight_bps_by_k.k")
            w_i = _require_strict_int(w_bps, "fanout_weight_bps_by_k.bps")
            if not (cat_bps < w_i <= STEWARD_OVERLAY_MAX_BPS):
                raise ValueError(
                    f"{LexiconHygieneErrorCode.C13_INVALID_BAND_B_SCHEDULE}: schedule weight {w_i} must satisfy concept_category_bps < w <= 9800"
                )
            if prev_bps is not None and w_i >= prev_bps:
                raise ValueError(
                    f"{LexiconHygieneErrorCode.C13_INVALID_BAND_B_SCHEDULE}: fanout_weight_bps_by_k must be strictly monotonically decreasing"
                )
            seen_keys.append(k_i)
            prev_bps = w_i

        expected_anchor_max = min(k_max, 4) if len(seen_keys) <= 4 and k_max > 4 else k_max
        if tuple(seen_keys) != tuple(range(1, expected_anchor_max + 1)):
            raise ValueError(
                f"{LexiconHygieneErrorCode.C13_INVALID_BAND_B_SCHEDULE}: schedule keys {seen_keys} must cover contiguous 1..{expected_anchor_max}"
            )
        weight_map = dict(self.fanout_weight_bps_by_k)
        if weight_map[2] < MIN_TWIN_COUSIN_FLOOR_BPS:
            raise ValueError(
                f"{LexiconHygieneErrorCode.C13_INVALID_BAND_B_SCHEDULE}: k=2 twin weight {weight_map[2]} must be >= {MIN_TWIN_COUSIN_FLOOR_BPS}"
            )
        if k_max > 4 and len(seen_keys) == 4:
            k_max_floor = max(cat_bps + 100, INTERP_KMAX_FLOOR_BPS)
            steps = k_max - 4
            if k_max_floor > weight_map[4] - steps:
                raise ValueError(
                    f"{LexiconHygieneErrorCode.C13_INVALID_BAND_B_SCHEDULE}: interpolation floor {k_max_floor} "
                    f"leaves insufficient strict-monotonic headroom below k=4 anchor {weight_map[4]} for k_max={k_max}"
                )
        for tok in self.stopword_and_table_header_denyset:
            if type(tok) is not str or not tok.strip():
                raise ValueError(
                    f"{LexiconHygieneErrorCode.C13_INVALID_BAND_B_SCHEDULE}: stopword_and_table_header_denyset entries must be non-empty str"
                )
        for phrase in self.excluded_generic_family_phrases:
            if type(phrase) is not str or not phrase.strip():
                raise ValueError(
                    f"{LexiconHygieneErrorCode.C13_INVALID_BAND_B_SCHEDULE}: excluded_generic_family_phrases entries must be non-empty str"
                )


@dataclass(frozen=True, slots=True)
class WeightedLexiconEntry:
    """Single canonical 1-edge-per-row Leaf C1 entry shared across PG16 and snapshot JSON."""

    alias_token: str
    canonical_concept_id: str
    target_family_code: str | None
    namespace: CanonicalLexiconNamespace
    provenance: LexicalAliasProvenance
    fidelity_bps: int
    owner_fanout_count: int
    source_anchor_id: UUID | None = None
    is_steward_pinned: bool = False

    def __post_init__(self) -> None:
        if not self.alias_token or not self.alias_token.strip():
            raise ValueError("WeightedLexiconEntry.alias_token must be non-empty")
        if not self.canonical_concept_id or not self.canonical_concept_id.strip():
            raise ValueError("WeightedLexiconEntry.canonical_concept_id must be non-empty")
        if self.target_family_code is not None and not self.target_family_code.strip():
            raise ValueError("WeightedLexiconEntry.target_family_code must be None or non-empty")
        if type(self.is_steward_pinned) is not bool:
            raise ValueError("WeightedLexiconEntry.is_steward_pinned must be strict bool")
        bps = _require_strict_int(self.fidelity_bps, "fidelity_bps")
        fanout = _require_strict_int(self.owner_fanout_count, "owner_fanout_count")
        if not (1 <= fanout <= 12):
            raise ValueError(f"{LexiconHygieneErrorCode.C13_LEXICON_FANOUT_EXCEEDS_CEILING}: owner_fanout_count={fanout}")
        if self.namespace is CanonicalLexiconNamespace.FAMILY:
            if not self.target_family_code or not self.target_family_code.strip():
                raise ValueError("FAMILY namespace entry requires non-empty target_family_code")
        if self.provenance is LexicalAliasProvenance.CANONICAL_FAMILY_ID:
            if self.namespace is not CanonicalLexiconNamespace.FAMILY:
                raise ValueError("CANONICAL_FAMILY_ID must use CanonicalLexiconNamespace.FAMILY")
            if bps != CANONICAL_FAMILY_ID_BPS or fanout != 1:
                raise ValueError("CANONICAL_FAMILY_ID must carry fidelity_bps == 10000 and owner_fanout_count == 1")
        elif self.provenance is LexicalAliasProvenance.CLEAN_TITLE_PHRASE:
            if fanout != 1:
                raise ValueError("CLEAN_TITLE_PHRASE requires owner_fanout_count == 1")
            if not (DEFAULT_CONCEPT_CATEGORY_BPS <= bps <= CANONICAL_FAMILY_ID_BPS):
                raise ValueError(
                    f"{LexiconHygieneErrorCode.C13_FLOAT_OR_INVALID_BPS_WEIGHT}: fidelity_bps={bps} out of 6500..10000"
                )
        elif self.provenance is LexicalAliasProvenance.COUSIN_SHARED_PHRASE:
            if fanout < 2:
                raise ValueError("COUSIN_SHARED_PHRASE requires owner_fanout_count >= 2")
            if not (DEFAULT_CONCEPT_CATEGORY_BPS <= bps <= CANONICAL_FAMILY_ID_BPS):
                raise ValueError(
                    f"{LexiconHygieneErrorCode.C13_FLOAT_OR_INVALID_BPS_WEIGHT}: fidelity_bps={bps} out of 6500..10000"
                )
        elif self.provenance in (
            LexicalAliasProvenance.STEWARD_PROMOTED_OVERLAY,
            LexicalAliasProvenance.FIELD_FEEDBACK_PROMOTION,
        ):
            if not (DEFAULT_CONCEPT_CATEGORY_BPS <= bps <= STEWARD_OVERLAY_MAX_BPS):
                raise ValueError(
                    f"{LexiconHygieneErrorCode.C13_FLOAT_OR_INVALID_BPS_WEIGHT}: Steward/feedback fidelity_bps={bps} must be 6500..9800"
                )
        else:
            if not (DEFAULT_CONCEPT_CATEGORY_BPS <= bps <= CANONICAL_FAMILY_ID_BPS):
                raise ValueError(
                    f"{LexiconHygieneErrorCode.C13_FLOAT_OR_INVALID_BPS_WEIGHT}: fidelity_bps={bps} out of 6500..10000"
                )


@dataclass(frozen=True, slots=True)
class PrefixAlignmentVerdict:
    """Deterministic Check C13 Structural Prefix Alignment result (0 binary floats)."""

    candidate_prefix: str
    canonical_family_code: str
    aligned_sample_count: int
    total_feasible_samples: int
    alignment_bps: int
    admitted: bool
    rejection_code: LexiconHygieneErrorCode | None = None

    def __post_init__(self) -> None:
        aligned = _require_strict_int(self.aligned_sample_count, "aligned_sample_count")
        total = _require_strict_int(self.total_feasible_samples, "total_feasible_samples")
        bps = _require_strict_int(self.alignment_bps, "alignment_bps")
        if aligned < 0 or total < 0 or aligned > total:
            raise ValueError("PrefixAlignmentVerdict requires 0 <= aligned_sample_count <= total_feasible_samples")
        if not (0 <= bps <= 10_000):
            raise ValueError("PrefixAlignmentVerdict.alignment_bps must be in 0..10000")
        if self.admitted and self.rejection_code is not None:
            raise ValueError("Admitted PrefixAlignmentVerdict cannot carry a rejection_code")
        if not self.admitted and self.rejection_code is None:
            raise ValueError("Rejected PrefixAlignmentVerdict must carry an explicit LexiconHygieneErrorCode")

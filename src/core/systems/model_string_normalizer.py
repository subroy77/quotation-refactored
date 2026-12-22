"""Ring 1 Deterministic Tier-0 Cartridge-Driven Model-String Normalizer (`Q-DS-09`).

Pure Python stdlib + `shared_kernel` + `systems` prefix/homoglyph normalizer (`0` I/O, `0` floats,
`0` `math`, `0` `Any`, `0` hardcoded homoglyph pairs or tenant/family nouns). Resolves spaced,
delimiter-noisy, or OCR-homoglyph-perturbed buyer model strings strictly against Cartridge-injected
`FamilyOntologySchema`, `LegacyToModernTransducerSpec`, `SynonymConceptBridge`, and
`OpticalMetrologyPolicyProfile.homoglyph_skeleton_pairs`.
"""

from __future__ import annotations

from collections import deque
from collections.abc import Sequence
from dataclasses import dataclass
import re
from typing import Literal
import unicodedata

from src.core.shared_kernel.optical_metrology_policy import OpticalMetrologyPolicyProfile
from src.core.systems.catalog_ontology_engine import (
    FamilyOntologySchema,
    SynonymConceptBridge,
)
from src.core.systems.legacy_obsolescence_mapper import LegacyToModernTransducerSpec

ModelNormalizationSource = Literal[
    "ACTIVE_FAMILY_ONTOLOGY",
    "LEGACY_OBSOLESCENCE_PREFIX",
    "CARTRIDGE_FAMILY_SYNONYM",
    "UNMATCHED",
]

_NON_ALNUM_RE = re.compile(r"[^A-Z0-9]+", re.ASCII)


@dataclass(frozen=True, slots=True)
class ModelStringNormalizationResult:
    """Immutable Tier-0 prefix & homoglyph normalization outcome (0 hardcoded family nouns)."""

    raw_model_code: str
    compact_normalized_code: str
    matched_family_id: str | None
    matched_prefix_token: str | None
    match_source: ModelNormalizationSource
    is_legacy_prefix: bool
    homoglyph_variant_used: str | None
    evaluated_variants: tuple[str, ...]
    confidence_bps: int

    def __post_init__(self) -> None:
        if (
            isinstance(self.confidence_bps, bool)
            or not isinstance(self.confidence_bps, int)
            or not (0 <= self.confidence_bps <= 10_000)
        ):
            raise ValueError(f"MODEL_NORMALIZER_CONFIDENCE_BPS_OUT_OF_RANGE:{self.confidence_bps!r}")


def strip_model_delimiters(raw_model_code: str) -> str:
    """Applies NFKC normalization, uppercasing, and delimiter stripping into a compact alphanumeric token."""
    if not isinstance(raw_model_code, str):
        raise ValueError("RAW_MODEL_CODE_MUST_BE_STR")
    normalized = unicodedata.normalize("NFKC", raw_model_code).upper()
    return _NON_ALNUM_RE.sub("", normalized)


def generate_homoglyph_skeleton_variants(
    compact_code: str,
    *,
    homoglyph_skeleton_pairs: tuple[tuple[str, str], ...],
    max_variants: int = 32,
) -> tuple[str, ...]:
    """Deterministically expands OCR homoglyph skeleton variants strictly from Cartridge-supplied pairs."""
    if isinstance(max_variants, bool) or not isinstance(max_variants, int) or max_variants < 1:
        raise ValueError(f"INVALID_HOMOGLYPH_MAX_VARIANTS:{max_variants!r}")
    base = strip_model_delimiters(compact_code)
    if not base:
        return ()

    substitutions: dict[str, list[str]] = {}
    for left, right in homoglyph_skeleton_pairs:
        l_clean = strip_model_delimiters(left)
        r_clean = strip_model_delimiters(right)
        if not l_clean or not r_clean or l_clean == r_clean:
            continue
        if len(l_clean) == 1 and len(r_clean) == 1:
            l_targets = substitutions.setdefault(l_clean, [])
            if r_clean not in l_targets:
                l_targets.append(r_clean)
            r_targets = substitutions.setdefault(r_clean, [])
            if l_clean not in r_targets:
                r_targets.append(l_clean)

    for targets in substitutions.values():
        targets.sort()

    variants: list[str] = [base]
    seen: set[str] = {base}
    queue: deque[str] = deque([base])

    while queue and len(variants) < max_variants:
        current = queue.popleft()
        for idx, ch in enumerate(current):
            alts = substitutions.get(ch)
            if not alts:
                continue
            for alt in alts:
                cand = f"{current[:idx]}{alt}{current[idx + 1:]}"
                if cand not in seen:
                    seen.add(cand)
                    variants.append(cand)
                    if len(variants) >= max_variants:
                        return tuple(variants)
                    queue.append(cand)

    return tuple(variants)


def _find_longest_prefix_entry(
    candidate: str,
    entries: tuple[tuple[str, str, str], ...],
) -> tuple[str, str, str] | None:
    """First entry whose compact prefix starts `candidate`; `entries` are sorted longest first."""
    for entry in entries:
        if candidate.startswith(entry[0]):
            return entry
    return None


def normalize_model_string_tier0(
    *,
    raw_model_code: str,
    families: Sequence[FamilyOntologySchema],
    legacy_specs: Sequence[LegacyToModernTransducerSpec] = (),
    family_synonyms: Sequence[SynonymConceptBridge] = (),
    homoglyph_skeleton_pairs: tuple[tuple[str, str], ...] = (),
    optical_policy: OpticalMetrologyPolicyProfile | None = None,
    max_variants: int = 32,
) -> ModelStringNormalizationResult:
    """Resolves a raw model string against active families, legacy prefixes, and family-prefix synonyms."""
    compact = strip_model_delimiters(raw_model_code)
    if not compact:
        return ModelStringNormalizationResult(
            raw_model_code=raw_model_code,
            compact_normalized_code="",
            matched_family_id=None,
            matched_prefix_token=None,
            match_source="UNMATCHED",
            is_legacy_prefix=False,
            homoglyph_variant_used=None,
            evaluated_variants=(),
            confidence_bps=0,
        )

    eff_pairs = (
        homoglyph_skeleton_pairs
        if homoglyph_skeleton_pairs
        else (optical_policy.homoglyph_skeleton_pairs if optical_policy is not None else ())
    )
    variants = generate_homoglyph_skeleton_variants(
        compact,
        homoglyph_skeleton_pairs=eff_pairs,
        max_variants=max_variants,
    )

    active_entries_list: list[tuple[str, str, str]] = []
    for fam in families:
        pfx_compact = strip_model_delimiters(fam.prefix_token)
        if pfx_compact:
            active_entries_list.append((pfx_compact, fam.family_id.strip().upper(), fam.prefix_token))
        id_compact = strip_model_delimiters(fam.family_id)
        if id_compact and id_compact != pfx_compact:
            active_entries_list.append((id_compact, fam.family_id.strip().upper(), fam.family_id))
    active_entries = tuple(
        sorted(active_entries_list, key=lambda item: (-len(item[0]), item[1], item[2]))
    )

    legacy_entries_list: list[tuple[str, str, str]] = []
    for spec in legacy_specs:
        leg_compact = strip_model_delimiters(spec.legacy_family_prefix)
        if not leg_compact:
            continue
        target_fam = (
            spec.target_modern_family_code.strip().upper()
            if spec.target_modern_family_code and spec.target_modern_family_code.strip()
            else spec.legacy_family_prefix.strip().upper()
        )
        legacy_entries_list.append((leg_compact, target_fam, spec.legacy_family_prefix))
    legacy_entries = tuple(
        sorted(legacy_entries_list, key=lambda item: (-len(item[0]), item[1], item[2]))
    )

    synonym_entries_list: list[tuple[str, str, str]] = []
    for syn in family_synonyms:
        ns_u = syn.namespace.strip().upper()
        if ns_u not in ("FAMILY", "FAMILY_PREFIX"):
            continue
        alias_compact = strip_model_delimiters(syn.alias_token)
        if not alias_compact:
            continue
        synonym_entries_list.append(
            (alias_compact, syn.canonical_concept_id.strip().upper(), syn.alias_token)
        )
    synonym_entries = tuple(
        sorted(synonym_entries_list, key=lambda item: (-len(item[0]), item[1], item[2]))
    )

    for idx, cand in enumerate(variants):
        is_exact = idx == 0
        used_variant = None if is_exact else cand

        # The most specific (longest) prefix wins across all three sources. A short active-family
        # prefix must not hide a longer legacy or synonym prefix; source order only breaks ties.
        best: tuple[int, int, str, str, str, bool, int, int] | None = None
        for order, (entries, source, is_legacy, conf_exact, conf_variant) in enumerate(
            (
                (active_entries, "ACTIVE_FAMILY_ONTOLOGY", False, 10_000, 9200),
                (legacy_entries, "LEGACY_OBSOLESCENCE_PREFIX", True, 9600, 9000),
                (synonym_entries, "CARTRIDGE_FAMILY_SYNONYM", False, 9400, 8800),
            )
        ):
            hit = _find_longest_prefix_entry(cand, entries)
            if hit is None:
                continue
            rank = (-len(hit[0]), order)
            if best is None or rank < (best[0], best[1]):
                best = (rank[0], rank[1], hit[1], hit[2], source, is_legacy, conf_exact, conf_variant)
        if best is not None:
            return ModelStringNormalizationResult(
                raw_model_code=raw_model_code,
                compact_normalized_code=compact,
                matched_family_id=best[2],
                matched_prefix_token=best[3],
                match_source=best[4],  # type: ignore[arg-type]
                is_legacy_prefix=best[5],
                homoglyph_variant_used=used_variant,
                evaluated_variants=variants,
                confidence_bps=best[6] if is_exact else best[7],
            )

    return ModelStringNormalizationResult(
        raw_model_code=raw_model_code,
        compact_normalized_code=compact,
        matched_family_id=None,
        matched_prefix_token=None,
        match_source="UNMATCHED",
        is_legacy_prefix=False,
        homoglyph_variant_used=None,
        evaluated_variants=variants,
        confidence_bps=0,
    )


__all__: tuple[str, ...] = (
    "ModelNormalizationSource",
    "ModelStringNormalizationResult",
    "generate_homoglyph_skeleton_variants",
    "normalize_model_string_tier0",
    "strip_model_delimiters",
)

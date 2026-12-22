"""Pure Core Weighted Disambiguated Leaf C1 Lexicon Compiler & Structural Prefix Alignment (`Q-SS-45`).

Coordinates (`RULE-03`):
- [Row 2: System of Intelligence + Row 5: System of Compliance x Col 1: Pure Python 3.12 Integer Kernel]
- Is It a Sidecar?: NO (`0` I/O, `0` SDKs, `0` binary floats, `0` `math.*`, `0` `typing.Any`).
"""

from __future__ import annotations

from dataclasses import dataclass
import re
import unicodedata
from uuid import UUID

from src.core.shared_kernel.supply.supply_lexicon_contracts import (
    CANONICAL_FAMILY_ID_BPS,
    CanonicalLexiconNamespace,
    FamilyPhraseCoverageDisposition,
    INTERP_K4_ANCHOR_BPS,
    INTERP_KMAX_FLOOR_BPS,
    LexicalAliasProvenance,
    LexiconHygieneErrorCode,
    PrefixAlignmentVerdict,
    VALIDATED_SINGLE_PREFIX_BPS,
    WeightedLexiconEntry,
    WeightedLexiconPolicyConfig,
)

_ETO_ENVELOPE_PREFIX_RE = re.compile(r"^ETO\[([^|\]]+)\|")
_HYPHEN_WS_RE = re.compile(r"\s*-\s*")
_MULTI_WS_RE = re.compile(r"\s+")
_PHRASE_TOKEN_RE = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")


def compute_family_fanout_weight_bps(
    owner_count: int,
    config: WeightedLexiconPolicyConfig,
) -> tuple[CanonicalLexiconNamespace, int] | None:
    """Pure-integer monotone cousin weight resolver (`0` binary floats, `0` `math.sqrt`)."""
    if type(owner_count) is not int or owner_count < 1:
        raise ValueError(f"{LexiconHygieneErrorCode.C13_FLOAT_OR_INVALID_BPS_WEIGHT}: owner_count must be int >= 1")
    if owner_count > config.k_max_concept_category_fanout:
        return None
    if owner_count > config.k_max_family_fanout:
        return (CanonicalLexiconNamespace.CONCEPT_CATEGORY, config.concept_category_weight_bps)

    explicit = dict(config.fanout_weight_bps_by_k)
    if owner_count in explicit:
        return (CanonicalLexiconNamespace.FAMILY, explicit[owner_count])

    k4_anchor = explicit.get(4, INTERP_K4_ANCHOR_BPS)
    k_max_floor = max(config.concept_category_weight_bps + 100, INTERP_KMAX_FLOOR_BPS)
    span_bps = k4_anchor - k_max_floor
    steps = config.k_max_family_fanout - 4
    weight_bps = k4_anchor - ((span_bps * (owner_count - 4)) // steps)
    return (CanonicalLexiconNamespace.FAMILY, weight_bps)


def normalize_gate_g2_model_string(raw_encoded_model: str, *, is_eto_questionnaire: bool = False) -> str:
    """Normalizes Gate G2 feasible model strings across `M1..M7`, unwrapping `M3` ETO envelopes."""
    cleaned = unicodedata.normalize("NFKC", raw_encoded_model).strip().upper()
    if is_eto_questionnaire:
        match = _ETO_ENVELOPE_PREFIX_RE.match(cleaned)
        if match is not None:
            cleaned = match.group(1).strip()
    cleaned = _HYPHEN_WS_RE.sub("-", cleaned)
    return _MULTI_WS_RE.sub(" ", cleaned)


def evaluate_structural_prefix_alignment(
    *,
    candidate_prefix: str,
    canonical_family_code: str,
    feasible_model_strings: tuple[str, ...],
    config: WeightedLexiconPolicyConfig,
    extra_denyset_tokens: frozenset[str] = frozenset(),
    slot_delimiter: str = "-",
    is_eto_questionnaire: bool = False,
) -> PrefixAlignmentVerdict:
    """Dual-condition Check C13 Structural Prefix Alignment gate (pure integer, fail-closed)."""
    cand_norm = _HYPHEN_WS_RE.sub("-", unicodedata.normalize("NFKC", candidate_prefix).strip().upper())
    fam_norm = _HYPHEN_WS_RE.sub("-", unicodedata.normalize("NFKC", canonical_family_code).strip().upper())
    denyset = frozenset(t.strip().upper() for t in config.stopword_and_table_header_denyset) | frozenset(
        t.strip().upper() for t in extra_denyset_tokens
    )

    if cand_norm in denyset:
        return PrefixAlignmentVerdict(
            candidate_prefix=cand_norm,
            canonical_family_code=fam_norm,
            aligned_sample_count=0,
            total_feasible_samples=len(feasible_model_strings),
            alignment_bps=0,
            admitted=False,
            rejection_code=LexiconHygieneErrorCode.C13_STOPWORD_PREFIX_HIJACK,
        )

    is_canonical_id = cand_norm == fam_norm
    min_len = config.min_canonical_family_id_len if is_canonical_id else config.min_auto_alias_len
    if len(cand_norm) < min_len:
        return PrefixAlignmentVerdict(
            candidate_prefix=cand_norm,
            canonical_family_code=fam_norm,
            aligned_sample_count=0,
            total_feasible_samples=len(feasible_model_strings),
            alignment_bps=0,
            admitted=False,
            rejection_code=LexiconHygieneErrorCode.C13_STOPWORD_PREFIX_HIJACK,
        )

    if is_canonical_id:
        total = len(feasible_model_strings)
        return PrefixAlignmentVerdict(
            candidate_prefix=cand_norm,
            canonical_family_code=fam_norm,
            aligned_sample_count=total,
            total_feasible_samples=total,
            alignment_bps=10_000,
            admitted=True,
            rejection_code=None,
        )

    total = len(feasible_model_strings)
    if total == 0:
        return PrefixAlignmentVerdict(
            candidate_prefix=cand_norm,
            canonical_family_code=fam_norm,
            aligned_sample_count=0,
            total_feasible_samples=0,
            alignment_bps=0,
            admitted=False,
            rejection_code=LexiconHygieneErrorCode.C13_PREFIX_ALIGNMENT_BELOW_THRESHOLD,
        )

    aligned = 0
    delim_clean = slot_delimiter.strip()
    for raw_sku in feasible_model_strings:
        norm_sku = normalize_gate_g2_model_string(raw_sku, is_eto_questionnaire=is_eto_questionnaire)
        if (
            norm_sku == cand_norm
            or norm_sku.startswith(cand_norm + "-")
            or norm_sku.startswith(cand_norm + " ")
            or norm_sku.startswith(cand_norm + "/")
            or (delim_clean == "" and len(cand_norm) >= 3 and norm_sku.startswith(cand_norm))
        ):
            aligned += 1

    alignment_bps = (aligned * 10_000) // total
    passed = (aligned * 10_000) >= (config.min_prefix_gate_g2_match_bps * total)
    return PrefixAlignmentVerdict(
        candidate_prefix=cand_norm,
        canonical_family_code=fam_norm,
        aligned_sample_count=aligned,
        total_feasible_samples=total,
        alignment_bps=alignment_bps,
        admitted=passed,
        rejection_code=None if passed else LexiconHygieneErrorCode.C13_PREFIX_ALIGNMENT_BELOW_THRESHOLD,
    )


def expand_hyphen_and_space_variants(
    phrase: str,
    *,
    denyset_upper: frozenset[str],
) -> tuple[str, ...]:
    """Deterministic hyphen/space/joined variant generator for multi-word industrial phrases."""
    norm = _MULTI_WS_RE.sub(" ", unicodedata.normalize("NFKC", phrase).strip().lower())
    tokens = _PHRASE_TOKEN_RE.findall(norm)
    if not tokens:
        return ()
    variants: list[str] = [" ".join(tokens)]
    if any("-" in tok for tok in tokens):
        spaced = " ".join(tok.replace("-", " ") for tok in tokens)
        if spaced not in variants:
            variants.append(spaced)
        joined_tokens: list[str] = []
        for tok in tokens:
            if "-" in tok:
                parts = [p for p in tok.split("-") if p]
                joined = "".join(parts)
                if len(parts) == 2 and len(parts[0]) >= 2 and len(parts[1]) >= 2 and joined.upper() not in denyset_upper:
                    joined_tokens.append(joined)
                else:
                    joined_tokens.append(tok)
            else:
                joined_tokens.append(tok)
        joined_phrase = " ".join(joined_tokens)
        if joined_phrase not in variants:
            variants.append(joined_phrase)
    return tuple(variants)


@dataclass(frozen=True, slots=True)
class FamilyLexiconBuildInput:
    """Immutable per-family input bundle fed by CartridgeAssemblyKernel into WeightedLexiconGraphBuilder."""

    family_code: str
    clean_display_title: str
    feasible_model_strings: tuple[str, ...] = ()
    printed_prefix_candidates: tuple[str, ...] = ()
    routing_phrases: tuple[str, ...] = ()
    steward_phrases: tuple[str, ...] = ()
    slot_delimiter: str = "-"
    is_eto_questionnaire: bool = False
    phrase_coverage_disposition: FamilyPhraseCoverageDisposition = FamilyPhraseCoverageDisposition.PHRASE_COVERED
    title_anchor_id: UUID | None = None

    def __post_init__(self) -> None:
        if not self.family_code or not self.family_code.strip():
            raise ValueError("FamilyLexiconBuildInput.family_code must be non-empty")
        if type(self.is_eto_questionnaire) is not bool:
            raise ValueError("FamilyLexiconBuildInput.is_eto_questionnaire must be strict bool")


@dataclass(frozen=True, slots=True)
class WeightedLexiconBuildResult:
    """Deterministic Leaf C1 build output shared across PG16 hydration, snapshot JSON, and Check C13."""

    entries: tuple[WeightedLexiconEntry, ...]
    prefix_verdicts: tuple[PrefixAlignmentVerdict, ...]
    diagnostics: tuple[tuple[str, LexiconHygieneErrorCode, str], ...]
    covered_family_codes: frozenset[str]


class WeightedLexiconGraphBuilder:
    """Pure Ring-0 deterministic Leaf C1 lexicon compiler (`0` I/O, `0` floats, `0` `Any`, `0` mutable state)."""

    def __init__(
        self,
        config: WeightedLexiconPolicyConfig,
        *,
        extra_denyset_tokens: frozenset[str] = frozenset(),
        extra_excluded_generic_phrases: frozenset[str] = frozenset(),
    ) -> None:
        self._config = config
        self._denyset_upper: frozenset[str] = frozenset(
            t.strip().upper() for t in config.stopword_and_table_header_denyset
        ) | frozenset(t.strip().upper() for t in extra_denyset_tokens if t.strip())
        self._excluded_phrases_lower: frozenset[str] = frozenset(
            _MULTI_WS_RE.sub(" ", p.strip().lower()) for p in config.excluded_generic_family_phrases
        ) | frozenset(_MULTI_WS_RE.sub(" ", p.strip().lower()) for p in extra_excluded_generic_phrases if p.strip())

    def _strip_trailing_family_code(self, title: str, family_code_u: str) -> str:
        norm = _MULTI_WS_RE.sub(" ", unicodedata.normalize("NFKC", title).strip())
        if not norm:
            return ""
        escaped = re.escape(family_code_u)
        stripped = re.sub(rf"(?:\s*[-–—:/]\s*|\s*\(\s*){escaped}\s*\)?$", "", norm, flags=re.IGNORECASE)
        return stripped.strip()

    def _extract_family_phrases(self, fam: FamilyLexiconBuildInput, fam_code_u: str) -> tuple[str, ...]:
        raw_sources: list[str] = []
        clean_title = self._strip_trailing_family_code(fam.clean_display_title, fam_code_u)
        if clean_title:
            raw_sources.append(clean_title)
        raw_sources.extend(fam.routing_phrases)
        raw_sources.extend(fam.steward_phrases)

        min_w = self._config.min_phrase_words
        max_w = self._config.max_phrase_words
        candidates: set[str] = set()
        for src in raw_sources:
            norm = _MULTI_WS_RE.sub(" ", unicodedata.normalize("NFKC", src).strip().lower())
            base_tokens = _PHRASE_TOKEN_RE.findall(norm)
            if not base_tokens:
                continue
            spans: list[str] = []
            if min_w <= len(base_tokens) <= max_w:
                spans.append(" ".join(base_tokens))
            elif len(base_tokens) > max_w:
                for start in range(0, len(base_tokens) - min_w + 1):
                    end_limit = min(len(base_tokens), start + max_w)
                    for end in range(start + min_w, end_limit + 1):
                        spans.append(" ".join(base_tokens[start:end]))
            for span in spans:
                for variant in expand_hyphen_and_space_variants(span, denyset_upper=self._denyset_upper):
                    word_count = len(variant.split())
                    if not (min_w <= word_count <= max_w):
                        continue
                    if variant in self._excluded_phrases_lower:
                        continue
                    if variant.upper() in self._denyset_upper:
                        continue
                    candidates.add(variant)

        ordered = sorted(candidates, key=lambda phrase: (-len(phrase.split()), phrase))
        return tuple(ordered[: self._config.max_auto_phrases_per_family])

    def build(
        self,
        families: tuple[FamilyLexiconBuildInput, ...],
        *,
        stratum_beta_entries: tuple[WeightedLexiconEntry, ...] = (),
        steward_overlay_entries: tuple[WeightedLexiconEntry, ...] = (),
    ) -> WeightedLexiconBuildResult:
        raw_entries: list[WeightedLexiconEntry] = []
        verdicts: list[PrefixAlignmentVerdict] = []
        diagnostics: list[tuple[str, LexiconHygieneErrorCode, str]] = []
        covered_families: set[str] = set()

        anchor_by_family: dict[str, UUID | None] = {}
        phrase_owners: dict[str, set[str]] = {}
        prefix_owners: dict[str, set[str]] = {}

        for fam in sorted(families, key=lambda item: item.family_code.strip().upper()):
            fam_code_u = _HYPHEN_WS_RE.sub("-", unicodedata.normalize("NFKC", fam.family_code).strip().upper())
            anchor_by_family[fam_code_u] = fam.title_anchor_id

            id_verdict = evaluate_structural_prefix_alignment(
                candidate_prefix=fam_code_u,
                canonical_family_code=fam_code_u,
                feasible_model_strings=fam.feasible_model_strings,
                config=self._config,
                extra_denyset_tokens=self._denyset_upper,
                slot_delimiter=fam.slot_delimiter,
                is_eto_questionnaire=fam.is_eto_questionnaire,
            )
            verdicts.append(id_verdict)
            if not id_verdict.admitted:
                err_code = (
                    LexiconHygieneErrorCode.C13_STOPWORD_PREFIX_HIJACK
                    if fam_code_u in self._denyset_upper
                    else LexiconHygieneErrorCode.C13_MISSING_CANONICAL_TWO_CHAR_FAMILY
                )
                diagnostics.append((fam_code_u, err_code, f"Canonical family ID '{fam_code_u}' rejected"))
            else:
                raw_entries.append(
                    WeightedLexiconEntry(
                        alias_token=fam_code_u,
                        canonical_concept_id=fam_code_u,
                        target_family_code=fam_code_u,
                        namespace=CanonicalLexiconNamespace.FAMILY,
                        provenance=LexicalAliasProvenance.CANONICAL_FAMILY_ID,
                        fidelity_bps=CANONICAL_FAMILY_ID_BPS,
                        owner_fanout_count=1,
                        source_anchor_id=fam.title_anchor_id,
                        is_steward_pinned=False,
                    )
                )

            seen_prefixes: set[str] = set()
            for raw_cand in fam.printed_prefix_candidates:
                cand_u = _HYPHEN_WS_RE.sub("-", unicodedata.normalize("NFKC", raw_cand).strip().upper())
                if not cand_u or cand_u == fam_code_u or cand_u in seen_prefixes:
                    continue
                seen_prefixes.add(cand_u)
                pref_verdict = evaluate_structural_prefix_alignment(
                    candidate_prefix=cand_u,
                    canonical_family_code=fam_code_u,
                    feasible_model_strings=fam.feasible_model_strings,
                    config=self._config,
                    extra_denyset_tokens=self._denyset_upper,
                    slot_delimiter=fam.slot_delimiter,
                    is_eto_questionnaire=fam.is_eto_questionnaire,
                )
                verdicts.append(pref_verdict)
                if pref_verdict.admitted:
                    prefix_owners.setdefault(cand_u, set()).add(fam_code_u)
                elif pref_verdict.rejection_code is not None:
                    diagnostics.append(
                        (
                            f"{fam_code_u}:{cand_u}",
                            pref_verdict.rejection_code,
                            f"Prefix '{cand_u}' aligned {pref_verdict.alignment_bps} bps (< {self._config.min_prefix_gate_g2_match_bps})",
                        )
                    )

            for phrase in self._extract_family_phrases(fam, fam_code_u):
                phrase_owners.setdefault(phrase, set()).add(fam_code_u)

        for pref_u in sorted(prefix_owners):
            owners = sorted(prefix_owners[pref_u])
            k = len(owners)
            if k == 1:
                owner = owners[0]
                raw_entries.append(
                    WeightedLexiconEntry(
                        alias_token=pref_u,
                        canonical_concept_id=owner,
                        target_family_code=owner,
                        namespace=CanonicalLexiconNamespace.FAMILY,
                        provenance=LexicalAliasProvenance.VALIDATED_PREFIX_TOKEN,
                        fidelity_bps=VALIDATED_SINGLE_PREFIX_BPS,
                        owner_fanout_count=1,
                        source_anchor_id=anchor_by_family.get(owner),
                        is_steward_pinned=False,
                    )
                )
            else:
                resolved = compute_family_fanout_weight_bps(k, self._config)
                if resolved is None:
                    diagnostics.append(
                        (pref_u, LexiconHygieneErrorCode.C13_LEXICON_FANOUT_EXCEEDS_CEILING, f"Prefix fanout {k} > 12")
                    )
                    continue
                ns, weight_bps = resolved
                for owner in owners:
                    raw_entries.append(
                        WeightedLexiconEntry(
                            alias_token=pref_u,
                            canonical_concept_id=owner,
                            target_family_code=owner,
                            namespace=ns,
                            provenance=LexicalAliasProvenance.VALIDATED_PREFIX_TOKEN,
                            fidelity_bps=weight_bps,
                            owner_fanout_count=k,
                            source_anchor_id=anchor_by_family.get(owner),
                            is_steward_pinned=False,
                        )
                    )

        for phrase in sorted(phrase_owners):
            owners = sorted(phrase_owners[phrase])
            k = len(owners)
            resolved = compute_family_fanout_weight_bps(k, self._config)
            if resolved is None:
                diagnostics.append(
                    (
                        phrase,
                        LexiconHygieneErrorCode.C13_LEXICON_FANOUT_EXCEEDS_CEILING,
                        f"Phrase '{phrase}' spans {k} families (> {self._config.k_max_concept_category_fanout})",
                    )
                )
                continue
            ns, weight_bps = resolved
            prov = (
                LexicalAliasProvenance.CLEAN_TITLE_PHRASE
                if k == 1
                else LexicalAliasProvenance.COUSIN_SHARED_PHRASE
            )
            for owner in owners:
                raw_entries.append(
                    WeightedLexiconEntry(
                        alias_token=phrase,
                        canonical_concept_id=owner,
                        target_family_code=owner,
                        namespace=ns,
                        provenance=prov,
                        fidelity_bps=weight_bps,
                        owner_fanout_count=k,
                        source_anchor_id=anchor_by_family.get(owner),
                        is_steward_pinned=False,
                    )
                )
                covered_families.add(owner)

        for ext_entry in (*stratum_beta_entries, *steward_overlay_entries):
            alias_u = ext_entry.alias_token.strip().upper()
            if ext_entry.namespace is CanonicalLexiconNamespace.FAMILY and alias_u in self._denyset_upper:
                diagnostics.append(
                    (
                        f"{ext_entry.canonical_concept_id}:{alias_u}",
                        LexiconHygieneErrorCode.C13_STOPWORD_PREFIX_HIJACK,
                        f"Overlay/universal alias '{alias_u}' collides with stopword denyset",
                    )
                )
                continue
            raw_entries.append(ext_entry)
            if (
                ext_entry.namespace in (CanonicalLexiconNamespace.FAMILY, CanonicalLexiconNamespace.CONCEPT_CATEGORY)
                and ext_entry.target_family_code is not None
                and len(ext_entry.alias_token.split()) >= self._config.min_phrase_words
            ):
                covered_families.add(ext_entry.target_family_code.strip().upper())

        for fam in sorted(families, key=lambda item: item.family_code.strip().upper()):
            fam_code_u = _HYPHEN_WS_RE.sub("-", unicodedata.normalize("NFKC", fam.family_code).strip().upper())
            if (
                fam.phrase_coverage_disposition is FamilyPhraseCoverageDisposition.PHRASE_COVERED
                and fam_code_u not in covered_families
            ):
                diagnostics.append(
                    (
                        fam_code_u,
                        LexiconHygieneErrorCode.C13_ZERO_ENGLISH_FAMILY_PHRASES,
                        f"Active family '{fam_code_u}' has 0 English multi-word phrases and is not CODE_ONLY_JUSTIFIED",
                    )
                )

        deduped: dict[tuple[CanonicalLexiconNamespace, str, str], WeightedLexiconEntry] = {}
        for entry in raw_entries:
            key = (entry.namespace, entry.alias_token.strip().lower(), entry.canonical_concept_id.strip().upper())
            prev = deduped.get(key)
            if prev is None or (entry.fidelity_bps, 1 if entry.is_steward_pinned else 0) > (
                prev.fidelity_bps,
                1 if prev.is_steward_pinned else 0,
            ):
                deduped[key] = entry

        ordered_entries = tuple(
            sorted(
                deduped.values(),
                key=lambda item: (
                    item.namespace.value,
                    item.alias_token.strip().lower(),
                    -item.fidelity_bps,
                    item.canonical_concept_id.strip().upper(),
                ),
            )
        )
        return WeightedLexiconBuildResult(
            entries=ordered_entries,
            prefix_verdicts=tuple(verdicts),
            diagnostics=tuple(diagnostics),
            covered_family_codes=frozenset(covered_families),
        )


__all__ = [
    "FamilyLexiconBuildInput",
    "WeightedLexiconBuildResult",
    "WeightedLexiconGraphBuilder",
    "compute_family_fanout_weight_bps",
    "evaluate_structural_prefix_alignment",
    "expand_hyphen_and_space_variants",
    "normalize_gate_g2_model_string",
]

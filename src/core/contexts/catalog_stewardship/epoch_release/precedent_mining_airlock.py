"""Pure Core 4-Fence Exogenous Precedent Miner Airlock, Masked Canary Gate & Day-2 Anchor Shift Rebaser (`Q-SS-13` / `Q-DS-39` / `CA-12..14`).

Coordinates (`RULE-03`):
- [Row 2: System of Intelligence + Row 5: System of Compliance x Col 1: Pure In-Engine Symbolic Kernel]
- Is It a Sidecar?: NO (`0` cloud SDKs, `0` floats, `0` Any, `0` tenant/domain strings; `100%` `Stratum-α` pure symbolic kernel).

Governing Invariants:
1. Precedent Airlock Fence 1 (`Wall 5 (INV-5.6)` `ZeroHoldoutLeakageByDefaultDeny`): Strips non-leaf `<lo>-<hi>`
   range-bucket dirs, extracts every candidate case stem across the full archive path, and fails closed unless
   `len(matched) == 1` and `matched <= dev_55_ids` (`0` bytes read on `BLIND_HOLDOUT_30` or `UNPAIRED_ARCHIVE_15`,
   including renamed files like `'Copy of 9100.docx'`).
2. Precedent Airlock Fence 2 (`ExogenousOnlyAntiAutophagy`, `INV-3.5` / `LAW-5.5`): Rejects
   `synthetic_self_generated == True`, unedited `T_3` autonomous quotes, and single-quote commercial concessions.
3. Precedent Airlock Fence 3 (`DepthLawD1PrecedentClamp`): Clamps mined `T_lexical` synonym fidelity `<= Decimal("0.9800")`
   and routes unmatched historical model tokens strictly to `BrochureGapDiagnosticTicket` (`0` `T_grammar`/`T_physics`).
4. Precedent Airlock Fence 4 (`EpisodicLexicalSanitizer`): Rejects tag IDs, numeric ranges, currency literals, PII,
   vessel words lacking a sensing-principle noun, cross-standard flange/thread shortcuts, and sovereign family collapses.
5. Day-2 Cover-Page Shift Anchor Rebaser (`#14`): Pure `O(N)` `(unit_sha256, block_lexorank)` remapper that
   shifts `unit_index` (`p -> p + delta`) in `< 5 ms` with `0` OCR spend and `0` broken `[bbox]` pointers.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from enum import StrEnum
from pathlib import PurePosixPath
import re

from src.core.shared_kernel.supply.supply_overlay_and_studio_contracts import (
    WALL1_COMMERCIAL_LEXEME_EXTENSION_RE,
    WALL1_CURRENCY_FORBIDDEN_RE,
)

RANGE_BUCKET_DIR_RE = re.compile(r"^(\d{4,})-(\d{4,})$")
CASE_FOLDER_SEGMENT_RE = re.compile(r"^0*(\d{4,})(?:[\s_\-]*R\d+)?$", re.IGNORECASE)
DEFAULT_NUMERIC_CASE_ID_TOKEN_RE = re.compile(
    r"(?:^|[^0-9])0*(\d{4,})(?:[\s_\-]*R\d+)?(?=$|[^0-9])",
    re.IGNORECASE,
)
CASE_ID_TOKEN_RE = DEFAULT_NUMERIC_CASE_ID_TOKEN_RE
_REVISION_SUFFIX_RE = re.compile(r"[\s_\-]*R\d+$", re.IGNORECASE)
TAG_OR_RANGE_NOISE_RE = re.compile(
    r"(?i)(?:\b(?:LT|LG|LS|LI|LIT|LSH|LSL|TT|TW|PT|FT)[\s\-]*\d+"
    r"|\b\d+\s*(?:\-|–|to)\s*\d+\s*(?:m|mm|cm|bar|c|kg)\b"
    r"|\b\d{3,5}\s*mm\b)"
)
CURRENCY_OR_PRICE_RE = WALL1_CURRENCY_FORBIDDEN_RE

MAX_MINED_SYNONYM_FIDELITY = Decimal("0.9800")
MIN_MINED_SYNONYM_FIDELITY = Decimal("0.5000")
ZERO_DECIMAL = Decimal("0.00")

ALLOWED_DIALECT_NAMESPACES: frozenset[str] = frozenset(
    {
        "FAMILY",
        "MATERIAL",
        "FLUID",
        "CONNECTION",
        "ERP_MATERIAL_MASTER",
    }
)


class HoldoutPartitionAccessDeniedError(PermissionError):
    """Raised fail-closed whenever `DEV_MINING` touches non-`DEV_55` or ambiguous archive paths."""


class PrecedentProvenanceKind(StrEnum):
    HISTORICAL_HUMAN_DEV55 = "HISTORICAL_HUMAN_DEV55"
    WORKBENCH_HUMAN_INVARIANT_PIN = "WORKBENCH_HUMAN_INVARIANT_PIN"
    STAGE_S10_WON_PURCHASE_ORDER = "STAGE_S10_WON_PURCHASE_ORDER"
    UNEDITED_T3_AUTONOMOUS_QUOTE = "UNEDITED_T3_AUTONOMOUS_QUOTE"
    SINGLE_QUOTE_COMMERCIAL_EXCEPTION = "SINGLE_QUOTE_COMMERCIAL_EXCEPTION"


ADMISSIBLE_EXOGENOUS_PROVENANCE_KINDS: frozenset[PrecedentProvenanceKind] = frozenset(
    {
        PrecedentProvenanceKind.HISTORICAL_HUMAN_DEV55,
        PrecedentProvenanceKind.WORKBENCH_HUMAN_INVARIANT_PIN,
        PrecedentProvenanceKind.STAGE_S10_WON_PURCHASE_ORDER,
    }
)


class SanitizerVerdict(StrEnum):
    ACCEPTED_FOR_STEWARD_STAGING = "ACCEPTED_FOR_STEWARD_STAGING"
    REJECTED_PURGED_LEGACY_VIOLATION = "REJECTED_PURGED_LEGACY_VIOLATION"
    REJECTED_TAG_RANGE_OR_PRICE_LEAK = "REJECTED_TAG_RANGE_OR_PRICE_LEAK"
    REJECTED_EPISODIC_VESSEL_WITHOUT_PRINCIPLE = "REJECTED_EPISODIC_VESSEL_WITHOUT_PRINCIPLE"
    REJECTED_CROSS_STANDARD_OR_COUSIN_COLLAPSE = "REJECTED_CROSS_STANDARD_OR_COUSIN_COLLAPSE"
    REJECTED_UNKNOWN_TARGET_CONCEPT = "REJECTED_UNKNOWN_TARGET_CONCEPT"
    REJECTED_INSUFFICIENT_CASE_SUPPORT = "REJECTED_INSUFFICIENT_CASE_SUPPORT"


class DialectReviewStatus(StrEnum):
    STAGED_AWAITING_STEWARD = "STAGED_AWAITING_STEWARD"
    RATIFIED_FOR_CANARY = "RATIFIED_FOR_CANARY"
    REJECTED_BY_STEWARD = "REJECTED_BY_STEWARD"


class BrochureGapDisposition(StrEnum):
    OPEN_INSPECT_BROCHURE = "OPEN_INSPECT_BROCHURE"
    RESOLVED_BROCHURE_FOOTNOTE_ANCHORED = "RESOLVED_BROCHURE_FOOTNOTE_ANCHORED"
    CLASSIFIED_LEGACY_OBSOLETE_SPARE = "CLASSIFIED_LEGACY_OBSOLETE_SPARE"
    DISMISSED_HISTORICAL_ESTIMATOR_TYPO = "DISMISSED_HISTORICAL_ESTIMATOR_TYPO"


@dataclass(frozen=True, slots=True)
class LexicalSanitizerPolicy:
    """Port-injected `Stratum-β/γ` lexical hygiene policy (`0` hardcoded domain nouns in `src/core/`)."""

    vessel_location_words: frozenset[str] = field(default_factory=frozenset)
    sensing_principle_words: frozenset[str] = field(default_factory=frozenset)
    purged_legacy_seed_aliases: frozenset[tuple[str, str]] = field(default_factory=frozenset)
    disjoint_connection_pairs: tuple[tuple[str, str], ...] = ()
    sovereign_family_codes: frozenset[str] = field(default_factory=frozenset)
    min_distinct_cases: int = 2


@dataclass(frozen=True, slots=True)
class PrecedentSourceRecord:
    canonical_case_id: str
    provenance_kind: PrecedentProvenanceKind
    synthetic_self_generated: bool
    override_scope: str = "INVARIANT_CANDIDATE"
    is_live_db_origin: bool = False
    archive_relative_path: str | None = None


@dataclass(frozen=True, slots=True)
class StagedLexicalDialectCandidate:
    dialect_candidate_id: str
    mining_run_id: str
    source_alias_phrase: str
    target_canonical_concept_id: str
    target_namespace: str
    proposed_fidelity_alpha: Decimal
    supporting_exogenous_case_ids: tuple[str, ...]
    distinct_case_count: int
    review_status: DialectReviewStatus = DialectReviewStatus.STAGED_AWAITING_STEWARD
    ratified_by_entra_oid: str | None = None
    review_rationale: str | None = None
    worm_governance_event_id: str | None = None


@dataclass(frozen=True, slots=True)
class BrochureGapDiagnosticTicket:
    gap_ticket_id: str
    mining_run_id: str
    exogenous_case_id: str
    inferred_family_code: str
    unmatched_historical_model_code: str
    missing_token_or_pattern: str
    resolution_disposition: BrochureGapDisposition = BrochureGapDisposition.OPEN_INSPECT_BROCHURE
    resolved_by_entra_oid: str | None = None
    resolution_note: str | None = None
    worm_governance_event_id: str | None = None


@dataclass(frozen=True, slots=True)
class PageUnitDigestEntry:
    unit_index: int
    unit_sha256: str


@dataclass(frozen=True, slots=True)
class ShiftedAnchorPointer:
    anchor_id: str
    unit_sha256: str
    block_lexorank: str
    prior_unit_index: int
    rebased_unit_index: int


@dataclass(frozen=True, slots=True)
class PageShiftRebaseOutcome:
    rebased_pointers: tuple[ShiftedAnchorPointer, ...]
    unchanged_unit_hashes: tuple[str, ...]
    dirty_added_or_modified_units: tuple[str, ...]
    removed_unit_hashes: tuple[str, ...]
    ocr_spend_micro_inr: int = 0


@dataclass(frozen=True, slots=True)
class CanaryGateEvaluationInput:
    linker_passed: bool
    candidate_safety_violations: int
    masked_holdout_delta_bps: int
    is_emergency_safety_hotfix: bool = False
    unaffected_families_holdout_delta_bps: int = 0


@dataclass(frozen=True, slots=True)
class CanaryGateVerdict:
    passed: bool
    block_reasons: tuple[str, ...]


def strip_non_leaf_range_bucket_dirs(path_or_identifier: str) -> str:
    """Normalizes Windows/POSIX separators and drops strictly non-leaf `<lo>-<hi>` range-bucket dirs (`lo < hi`)."""
    raw = (path_or_identifier or "").strip().replace("\\", "/")
    if "/" not in raw:
        return raw
    parts = PurePosixPath(raw).parts
    if len(parts) <= 1:
        return raw
    kept_dirs: list[str] = []
    for seg in parts[:-1]:
        m = RANGE_BUCKET_DIR_RE.fullmatch(seg)
        if m and int(m.group(1)) < int(m.group(2)):
            continue
        kept_dirs.append(seg)
    return "/".join((*kept_dirs, parts[-1]))


def _normalize_case_stem_set(case_ids: frozenset[str]) -> frozenset[str]:
    normalized: set[str] = set()
    for raw_id in case_ids:
        cleaned = _REVISION_SUFFIX_RE.sub("", (raw_id or "").strip())
        if not cleaned:
            continue
        normalized.add(cleaned.lstrip("0").upper() or "0")
    return frozenset(normalized)


def extract_all_case_stems(
    path_or_identifier: str,
    *,
    known_case_ids: frozenset[str] | None = None,
    case_id_pattern: re.Pattern[str] | None = None,
) -> frozenset[str]:
    """Tenant-neutral stem extractor after stripping non-leaf `<lo>-<hi>` batch-range directories.

    Avoids false-tripping on years (`2026`) or dimensions (`1200mm`) when `known_case_ids` is supplied,
    while capturing standalone unknown numeric folder segments (e.g., `/9999/`) so unknown folders still fail closed.
    """
    sanitized = strip_non_leaf_range_bucket_dirs(path_or_identifier)
    if case_id_pattern is not None:
        return frozenset(m.group(1).lstrip("0").upper() or "0" for m in case_id_pattern.finditer(sanitized))
    if known_case_ids is not None:
        norm_known = _normalize_case_stem_set(known_case_ids)
        matched = {
            k
            for k in norm_known
            if re.search(rf"(?i)(?:^|[^A-Z0-9])0*{re.escape(k)}(?:[\s_\-]*R\d+)?(?=$|[^A-Z0-9])", sanitized)
        }
        for seg in PurePosixPath(sanitized).parts[:-1]:
            fm = CASE_FOLDER_SEGMENT_RE.fullmatch(seg)
            if fm:
                matched.add(fm.group(1).lstrip("0").upper() or "0")
        return frozenset(matched)
    return frozenset(
        m.group(1).lstrip("0").upper() or "0" for m in DEFAULT_NUMERIC_CASE_ID_TOKEN_RE.finditer(sanitized)
    )


def assert_archive_path_allowed_for_dev_mining(
    archive_relative_path: str,
    *,
    dev_55_ids: frozenset[str],
    blind_holdout_30_ids: frozenset[str],
    unpaired_15_ids: frozenset[str],
) -> str:
    """Precedent Airlock Fence 1 (`Wall 5 / INV-5.6`): Default-deny positive-allowlist fence (`ADV-SS-01`)."""
    norm_dev = _normalize_case_stem_set(dev_55_ids)
    norm_holdout = _normalize_case_stem_set(blind_holdout_30_ids)
    norm_unpaired = _normalize_case_stem_set(unpaired_15_ids)
    forbidden_ids = norm_holdout | norm_unpaired
    matched_base_ids = extract_all_case_stems(
        archive_relative_path,
        known_case_ids=(norm_dev | forbidden_ids),
    )

    if not matched_base_ids:
        raise HoldoutPartitionAccessDeniedError(
            f"WALL_5_HOLDOUT_AIRLOCK_BREACH: no explicit case stem in {archive_relative_path!r}."
        )
    if matched_base_ids & forbidden_ids:
        raise HoldoutPartitionAccessDeniedError(
            f"WALL_5_HOLDOUT_AIRLOCK_BREACH (INV-5.6): path {archive_relative_path!r} references protected "
            f"holdout/unpaired ID(s) {sorted(matched_base_ids & forbidden_ids)}."
        )
    if len(matched_base_ids) != 1 or not matched_base_ids.issubset(norm_dev):
        raise HoldoutPartitionAccessDeniedError(
            f"WALL_5_HOLDOUT_AIRLOCK_BREACH: ambiguous or non-allowlisted case ID(s) {sorted(matched_base_ids)}."
        )
    return next(iter(matched_base_ids))


def is_record_admissible_for_precedent_mining(
    rec: PrecedentSourceRecord,
    *,
    dev_55_ids: frozenset[str],
    blind_holdout_30_ids: frozenset[str],
    unpaired_15_ids: frozenset[str],
) -> bool:
    """Precedent Airlock Fences 1 + 2 (`Wall 5 / INV-5.6` + Exogenous Anti-Autophagy)."""
    if rec.synthetic_self_generated:
        return False
    if rec.provenance_kind not in ADMISSIBLE_EXOGENOUS_PROVENANCE_KINDS:
        return False
    if rec.override_scope.strip().upper() == "SINGLE_QUOTE_OVERRIDE":
        return False

    if not rec.is_live_db_origin:
        path_to_check = rec.archive_relative_path or rec.canonical_case_id
        assert_archive_path_allowed_for_dev_mining(
            path_to_check,
            dev_55_ids=dev_55_ids,
            blind_holdout_30_ids=blind_holdout_30_ids,
            unpaired_15_ids=unpaired_15_ids,
        )
    return True


def clamp_mined_synonym_fidelity(raw_fidelity: Decimal) -> Decimal:
    """Caps mined historical synonym fidelity `<= 0.9800` so exact `1.0000` brochure tokens always win."""
    return min(MAX_MINED_SYNONYM_FIDELITY, max(MIN_MINED_SYNONYM_FIDELITY, raw_fidelity))


def validate_candidate_dialect_synonym(
    alias_phrase: str,
    target_concept_id: str,
    namespace: str,
    *,
    known_canonical_concepts_in_namespace: frozenset[str],
    distinct_case_count: int,
    policy: LexicalSanitizerPolicy,
    steward_explicit_pin: bool = False,
    known_buyer_names_upper: frozenset[str] = frozenset(),
) -> SanitizerVerdict:
    """Precedent Airlock Fences 3 + 4: Clamps to existing `Leaf C1` concepts & blocks tag/PII/cross-spec contamination."""
    norm_alias = " ".join(alias_phrase.strip().upper().split())
    norm_target = target_concept_id.strip().upper()
    norm_ns = namespace.strip().upper()

    if not norm_alias or norm_ns not in ALLOWED_DIALECT_NAMESPACES:
        return SanitizerVerdict.REJECTED_UNKNOWN_TARGET_CONCEPT

    if (norm_alias, norm_ns) in policy.purged_legacy_seed_aliases:
        return SanitizerVerdict.REJECTED_PURGED_LEGACY_VIOLATION

    if norm_target not in known_canonical_concepts_in_namespace:
        return SanitizerVerdict.REJECTED_UNKNOWN_TARGET_CONCEPT

    if (
        TAG_OR_RANGE_NOISE_RE.search(norm_alias)
        or CURRENCY_OR_PRICE_RE.search(norm_alias)
        or WALL1_COMMERCIAL_LEXEME_EXTENSION_RE.search(norm_alias)
    ):
        return SanitizerVerdict.REJECTED_TAG_RANGE_OR_PRICE_LEAK

    if any(b_name and b_name in norm_alias for b_name in known_buyer_names_upper):
        return SanitizerVerdict.REJECTED_TAG_RANGE_OR_PRICE_LEAK

    if norm_ns == "CONNECTION":
        for left_tok, right_tok in policy.disjoint_connection_pairs:
            if (left_tok in norm_alias and right_tok in norm_target) or (
                right_tok in norm_alias and left_tok in norm_target
            ):
                return SanitizerVerdict.REJECTED_CROSS_STANDARD_OR_COUSIN_COLLAPSE

    if norm_ns == "FAMILY":
        sovereign_set = known_canonical_concepts_in_namespace | policy.sovereign_family_codes
        if norm_alias in sovereign_set and norm_alias != norm_target:
            return SanitizerVerdict.REJECTED_CROSS_STANDARD_OR_COUSIN_COLLAPSE

        tokens = frozenset(re.findall(r"[A-Z0-9]+", norm_alias))
        if (tokens & policy.vessel_location_words) and not (tokens & policy.sensing_principle_words):
            return SanitizerVerdict.REJECTED_EPISODIC_VESSEL_WITHOUT_PRINCIPLE

    if distinct_case_count < policy.min_distinct_cases and not steward_explicit_pin:
        return SanitizerVerdict.REJECTED_INSUFFICIENT_CASE_SUPPORT

    return SanitizerVerdict.ACCEPTED_FOR_STEWARD_STAGING


def rebase_page_shifted_anchors(
    *,
    prior_pages: tuple[PageUnitDigestEntry, ...],
    updated_pages: tuple[PageUnitDigestEntry, ...],
    prior_anchors: tuple[tuple[str, int, str], ...],
) -> PageShiftRebaseOutcome:
    """`#14` `< 5 ms` `Rs. 0` `(unit_sha256, block_lexorank)` cover-page shift anchor rebaser.

    `prior_anchors` items are `(anchor_id, prior_unit_index, block_lexorank)`.
    Matches pages strictly by content-addressed `unit_sha256` so prepending or inserting pages shifts
    `unit_index` (`p -> p + k`) with `0` Azure DI calls and `0` broken `[bbox]` citations.
    """
    prior_sha_by_unit = {p.unit_index: p.unit_sha256.lower() for p in prior_pages}
    prior_units_by_sha: dict[str, list[int]] = {}
    for p in prior_pages:
        prior_units_by_sha.setdefault(p.unit_sha256.lower(), []).append(p.unit_index)

    updated_units_by_sha: dict[str, list[int]] = {}
    for p in updated_pages:
        updated_units_by_sha.setdefault(p.unit_sha256.lower(), []).append(p.unit_index)

    prior_sha_set = set(prior_units_by_sha.keys())
    updated_sha_set = set(updated_units_by_sha.keys())
    unchanged_shas = tuple(sorted(prior_sha_set & updated_sha_set))
    dirty_added = tuple(sorted(updated_sha_set - prior_sha_set))
    removed_shas = tuple(sorted(prior_sha_set - updated_sha_set))

    rebased: list[ShiftedAnchorPointer] = []
    for anchor_id, old_unit, lexorank in prior_anchors:
        u_sha = prior_sha_by_unit.get(old_unit)
        if u_sha is None or u_sha not in updated_units_by_sha:
            continue
        old_occurrences = prior_units_by_sha[u_sha]
        new_occurrences = updated_units_by_sha[u_sha]
        occ_idx = old_occurrences.index(old_unit) if old_unit in old_occurrences else 0
        mapped_unit = new_occurrences[min(occ_idx, len(new_occurrences) - 1)]
        rebased.append(
            ShiftedAnchorPointer(
                anchor_id=anchor_id,
                unit_sha256=u_sha,
                block_lexorank=lexorank,
                prior_unit_index=old_unit,
                rebased_unit_index=mapped_unit,
            )
        )

    return PageShiftRebaseOutcome(
        rebased_pointers=tuple(rebased),
        unchanged_unit_hashes=unchanged_shas,
        dirty_added_or_modified_units=dirty_added,
        removed_unit_hashes=removed_shas,
        ocr_spend_micro_inr=0,
    )


def evaluate_canary_promotion_gate(gate_input: CanaryGateEvaluationInput) -> CanaryGateVerdict:
    """Evaluates `#13` / `#14` masked blind-holdout canary promotion invariants."""
    reasons: list[str] = []
    if not gate_input.linker_passed:
        reasons.append("LINKER_CHECKS_FAILED: StaticCartridgeLinker C1..C8 must pass before canary promotion.")
    if gate_input.candidate_safety_violations > 0:
        reasons.append(
            f"SAFETY_VIOLATIONS_DETECTED: Candidate produced {gate_input.candidate_safety_violations} "
            "unflagged safety violation(s) (must equal 0)."
        )
    if gate_input.is_emergency_safety_hotfix:
        if gate_input.unaffected_families_holdout_delta_bps < 0:
            reasons.append(
                f"HOTFIX_COLLATERAL_REGRESSION: Non-affected families regressed by "
                f"{gate_input.unaffected_families_holdout_delta_bps} bps on BLIND_HOLDOUT_30."
            )
    elif gate_input.masked_holdout_delta_bps < 0:
        reasons.append(
            f"BLIND_HOLDOUT_REGRESSION: Candidate regressed by {gate_input.masked_holdout_delta_bps} bps "
            "(< 0 bps floor) on sealed BLIND_HOLDOUT_30."
        )
    return CanaryGateVerdict(passed=len(reasons) == 0, block_reasons=tuple(reasons))

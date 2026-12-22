"""Single-owner Ring-0 contracts for Closed-Loop Steward Overlays, Safety-First Rebase,
Async Reference Desk, Band-B Policy Domain Alignment, WORM Notary Verification & Cross-Engine Wall-1 Guard.

Layer: src/core/shared_kernel (Layer 0 — 0 upward imports, 0 float, 0 Any, 0 mutable fields).
Owner: Q-SS-53 (SW-0).
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
import re
from uuid import UUID

from src.core.shared_kernel.catalog_studio_signing_contracts import (
    REQUIRED_STUDIO_NOTARY_KEY_ROLE_SCOPE,
    assert_non_forged_ed25519_sig_hex,
)
from src.core.shared_kernel.override_and_epoch_governance import OverlayCitationBadge

# ---------------------------------------------------------------------------
# 1. Canonical Cross-Engine Wall-1 Currency Guard (P-53 — 0 Lookbehind!)
# ---------------------------------------------------------------------------

WALL1_CURRENCY_FORBIDDEN_PYTHON_PATTERN: str = (
    r"(?i)(\bINR\b|\bUSD\b|\bEUR\b|\bGBP\b|\bAED\b"
    r"|\bRs\.\s*[0-9]|\bRs\s+(?!(?:485|232|422)\b)[0-9]"
    r"|₹|€|£|\$\s*[0-9])"
)

WALL1_CURRENCY_FORBIDDEN_RE: re.Pattern[str] = re.compile(
    WALL1_CURRENCY_FORBIDDEN_PYTHON_PATTERN
)

# Exact PG16 POSIX ARE equivalent (evaluated with `~*` / `!~*`, 0 lookbehind).
WALL1_CURRENCY_FORBIDDEN_PG_POSIX_ARE: str = (
    r"(\mINR\M|\mUSD\M|\mEUR\M|\mGBP\M|\mAED\M"
    r"|\mRs\.\s*[0-9]|\mRs\s+(?!(?:485|232|422)\M)[0-9]"
    r"|₹|€|£|\$\s*[0-9])"
)

# Optional commercial-lexeme superset strictly for precedent mining airlock (`precedent_mining_airlock.py:44`).
WALL1_COMMERCIAL_LEXEME_EXTENSION_RE: re.Pattern[str] = re.compile(
    r"(?i)(\bprice\b|\brate\b|\bdiscount\b|\"unit_price\"|\"inr_price\")"
)

_HEX_64_RE: re.Pattern[str] = re.compile(r"\A[0-9a-f]{64}\Z", re.ASCII)
_UUID_LOWER_RE: re.Pattern[str] = re.compile(
    r"\A[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\Z",
    re.ASCII,
)
_FAMILY_CODE_RE: re.Pattern[str] = re.compile(r"\A[A-Z0-9][A-Z0-9_-]{1,31}\Z", re.ASCII)
_ISO_UTC_RE: re.Pattern[str] = re.compile(
    r"\A\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?Z\Z",
    re.ASCII,
)
_LEXORANK_RE: re.Pattern[str] = re.compile(r"\A[A-Za-z0-9._-]{1,32}\Z", re.ASCII)

MIN_REFERENCE_DESK_TOP_K: int = 1
MAX_REFERENCE_DESK_TOP_K: int = 20
MAX_OMNIBOX_QUERY_CHARS: int = 512
MIN_TRIAGE_RATIONALE_CHARS: int = 8
MAX_TRIAGE_RATIONALE_CHARS: int = 1_000
MAX_SYNONYM_PHRASE_CHARS: int = 160
MIN_SYNONYM_PHRASE_CHARS: int = 2
BPS_MIN: int = 0
BPS_MAX: int = 10_000
MAX_EXPECTED_EPOCH: int = 1_000_000


# ---------------------------------------------------------------------------
# 2. Reachable Typed Domain Exceptions (SP-20)
# ---------------------------------------------------------------------------


class Wall1CurrencyLeakViolationError(ValueError):
    """Raised whenever a Supply-Side payload, overlay, snippet, or query violates Wall-1."""


class StrictIntegerCoercionError(ValueError):
    """Raised whenever a bool, float, non-integer, or out-of-bounds integer enters a governed field."""


class OverlayRebaseSignatureError(PermissionError):
    """Raised when an overlay carries a missing, malformed, or forged Ed25519 signature."""


class OverlaySafetyTighteningBlockedError(PermissionError):
    """Raised when a caller attempts to auto-carry a safety-tightened overlay without Safety Approver sign-off."""


class WormNotarySignatureRequiredError(PermissionError):
    """Raised when a governance artifact lacks a verified GovernanceWormNotaryPort signature."""


# ---------------------------------------------------------------------------
# 3. Downward-Promoted Closed StrEnums (0 hb02 Coordinate Warts on Identifiers!)
# ---------------------------------------------------------------------------


class OverlayDomainKind(StrEnum):
    """Canonical 13-member Steward Curation Overlay domains (re-exported by steward_overlay_rebaser.py)."""

    SEMILATTICE_FIELD_PIN = "SEMILATTICE_FIELD_PIN"
    PHYSICS_DIVISOR_AND_BOUND_PIN = "PHYSICS_DIVISOR_AND_BOUND_PIN"
    CORROSION_CELL_OVERRIDE = "CORROSION_CELL_OVERRIDE"
    MORPHOLOGY_ERRATA_PIN = "MORPHOLOGY_ERRATA_PIN"
    STATUTORY_SCOPE_PIN = "STATUTORY_SCOPE_PIN"
    PATCH_GRAMMAR_SLOT_OR_TOKEN = "PATCH_GRAMMAR_SLOT_OR_TOKEN"
    PATCH_DRG_CONSTRAINT_RULE = "PATCH_DRG_CONSTRAINT_RULE"
    PATCH_PHYSICS_BOUND_OR_DIVISOR = "PATCH_PHYSICS_BOUND_OR_DIVISOR"
    PATCH_CORROSION_OR_STATUTORY_DISPOSITION = "PATCH_CORROSION_OR_STATUTORY_DISPOSITION"
    PATCH_CAD_FABRICATION_FORMULA = "PATCH_CAD_FABRICATION_FORMULA"
    ADD_TACIT_SHOP_POLICY_RULE = "ADD_TACIT_SHOP_POLICY_RULE"
    PATCH_FAMILY_IDENTITY_AND_LEXICON = "PATCH_FAMILY_IDENTITY_AND_LEXICON"
    PROMOTE_BUYER_SYNONYM_TO_LEAF_C1 = "PROMOTE_BUYER_SYNONYM_TO_LEAF_C1"


class OverlayPremiseMode(StrEnum):
    """Downward-promoted 6-member premise anchoring modes (re-exported by steward_overlay_rebaser.py)."""

    EXACT_BBOX_DIGEST = "EXACT_BBOX_DIGEST"
    GLYPH_NORMALIZED_TEXT = "GLYPH_NORMALIZED_TEXT"
    DIRECTIONAL_SAFETY_FLOOR = "DIRECTIONAL_SAFETY_FLOOR"
    UNCONDITIONAL_HOUSE_LAW = "UNCONDITIONAL_HOUSE_LAW"
    BROCHURE_ANCHORED_PREMISE = "BROCHURE_ANCHORED_PREMISE"
    SHOP_POLICY_DOMAIN_PREMISE = "SHOP_POLICY_DOMAIN_PREMISE"


class OverlayRebaseVerdict(StrEnum):
    """Downward-promoted 5-case directional rebase verdicts (028.sql:145-153)."""

    AUTO_CARRIED_GREEN = "AUTO_CARRIED_GREEN"
    AUTO_ABSORBED_RETIRED_GREEN = "AUTO_ABSORBED_RETIRED_GREEN"
    STALE_PREMISE_AMBER_REVIEW = "STALE_PREMISE_AMBER_REVIEW"
    DIRECTIONAL_SAFETY_TIGHTENING_RED = "DIRECTIONAL_SAFETY_TIGHTENING_RED"
    DANGLING_TARGET_TOMBSTONED_RED = "DANGLING_TARGET_TOMBSTONED_RED"


class SupplyStudioViewLane(StrEnum):
    """Canonical 4-member Ubiquitous-Language Studio View Lane (ARB-S2-02).

    Replaces conflicting reference_pack_policy.py MODE_5A/5B/5C enum without duplicating
    permanently sealed Q-SS-41:429 CatalogStudioViewMode (`CatalogStudioViewMode = SupplyStudioViewLane`
    compatibility alias bound in reference_pack_policy.py [SW-1] and studio_view_contracts.py [SW-4]).
    """

    SOURCE_INGESTION_AND_TRIAGE = "SOURCE_INGESTION_AND_TRIAGE"
    COMPILER_AND_EPOCH_STUDIO = "COMPILER_AND_EPOCH_STUDIO"
    CATALOG_REFERENCE_DESK = "CATALOG_REFERENCE_DESK"
    TENANT_GOVERNANCE_AND_FINOPS = "TENANT_GOVERNANCE_AND_FINOPS"


class FeedbackTriageDisposition(StrEnum):
    """Closed Steward triage dispositions closing Demand/Reference-Desk feedback into overlays."""

    PROMOTE_TO_BUYER_SYNONYM_OVERLAY = "PROMOTE_TO_BUYER_SYNONYM_OVERLAY"
    PROMOTE_TO_IDENTITY_LEXICON_OVERLAY = "PROMOTE_TO_IDENTITY_LEXICON_OVERLAY"
    STAGE_RULE_STUDIO_OVERLAY = "STAGE_RULE_STUDIO_OVERLAY"
    DISMISS_WITH_RATIONALE = "DISMISS_WITH_RATIONALE"


class FeedbackNoteTriageStatus(StrEnum):
    """Exact 1:1 bijection with 029.sql:78-82 supply_catalog_feedback_notes.triage_status CHECK."""

    OPEN_IN_STEWARD_INBOX = "OPEN_IN_STEWARD_INBOX"
    RESOLVED_INTO_BUILD = "RESOLVED_INTO_BUILD"
    DISMISSED_WITH_NOTE = "DISMISSED_WITH_NOTE"


class ReferenceDeskVerdictLevel(StrEnum):
    """Pure Stratum-alpha Reference Desk verdict levels (0 commercial pricing)."""

    GREEN_GROUNDED = "GREEN_GROUNDED"
    CALIBRATED_AMBER_ABSTAIN = "CALIBRATED_AMBER_ABSTAIN"
    RED_SAFETY_VETO = "RED_SAFETY_VETO"


class BandBPolicyDomainCanonical(StrEnum):
    """Complete 16-domain canonical Band-B inventory (054 x10 + 060 x3 + 061 x3).

    Python member identifiers use pure Ubiquitous Language (`0` coordinate warts); string values
    preserve `100%` backward compatibility with sealed 054/060 SQL rows (`SealedHistory > INV-EP-03`).
    """

    CORPORATE_STATIONERY_AND_BRAND_THEME = "CORPORATE_STATIONERY_AND_BRAND_THEME"
    CORPUS_TRIAGE_LEXICON_POLICY = "STAGE_W5_CORPUS_TRIAGE_LEXICON"
    OPTICAL_AND_METROLOGY_POLICY = "STAGE_W4_OPTICAL_AND_METROLOGY"
    DEMAND_AIRLOCK_AND_ROLE_TRIAGE = "DEMAND_AIRLOCK_AND_ROLE_TRIAGE"
    MARKET_CHANNEL_LENSES_AND_BOOTSTRAP = "MARKET_CHANNEL_LENSES_AND_BOOTSTRAP"
    HOUSE_TIE_BREAKER_PREFERENCES = "HOUSE_TIE_BREAKER_PREFERENCES"
    EPC_CONSULTANT_STANDING_PROFILES = "EPC_CONSULTANT_STANDING_PROFILES"
    RETRIEVAL_TAG_AND_ATTENTION_BOUNDS = "RETRIEVAL_TAG_AND_ATTENTION_BOUNDS"
    FINOPS_BUDGET_ENVELOPES_AND_RATES = "FINOPS_BUDGET_ENVELOPES_AND_RATES"
    UAT_RUBRIC_SYNONYMS_AND_UNITS = "UAT_RUBRIC_SYNONYMS_AND_UNITS"
    TENANT_BOOTSTRAP_PROFILE = "TENANT_BOOTSTRAP_PROFILE"
    SAFETY_RECALL_LEDGER = "SAFETY_RECALL_LEDGER"
    DEMAND_MISSING_FACT_AND_TOXIC_GUARDS = "DEMAND_MISSING_FACT_AND_TOXIC_GUARDS"
    BRAND_WATERMARK_AND_COVER_NOISE = "BRAND_WATERMARK_AND_COVER_NOISE"
    COPILOT_QUOTA_AND_LEXICON_CAP = "COPILOT_QUOTA_AND_LEXICON_CAP"
    OUTBOUND_OFFER_AIRLOCK_POLICY = "OUTBOUND_OFFER_AIRLOCK_POLICY"


BAND_C_IMMUTABLE_KEYS_CANONICAL: frozenset[str] = frozenset(
    {
        "pricing_in_scope",
        "commercial_in_scope",
        "disable_check_c8",
        "bypass_check_c8_anchors",
        "bypass_blind_holdout",
        "expose_blind_holdout",
        "raw_css_override",
        "raw_html_override",
        "disable_seccomp_sandbox",
        "disable_worm_ledger",
        "amber_clamp_bps_override",
        "green_floor_bps_override",
        "bypass_two_person_safety_seal",
        "relax_leaf_c2_safety_veto",
        "logo_only_amber_clamp_bps",
        "copilot_bypass_citation_gate",
        "copilot_auto_write_enabled",
        "copilot_use_batch_pool",
        "copilot_tpm_share_bps_ceiling_override",
    }
)

_DISPOSITION_TO_OVERLAY_DOMAIN: dict[FeedbackTriageDisposition, OverlayDomainKind | None] = {
    FeedbackTriageDisposition.PROMOTE_TO_BUYER_SYNONYM_OVERLAY: (
        OverlayDomainKind.PROMOTE_BUYER_SYNONYM_TO_LEAF_C1
    ),
    FeedbackTriageDisposition.PROMOTE_TO_IDENTITY_LEXICON_OVERLAY: (
        OverlayDomainKind.PATCH_FAMILY_IDENTITY_AND_LEXICON
    ),
    FeedbackTriageDisposition.STAGE_RULE_STUDIO_OVERLAY: (
        OverlayDomainKind.ADD_TACIT_SHOP_POLICY_RULE
    ),
    FeedbackTriageDisposition.DISMISS_WITH_RATIONALE: None,
}


# ---------------------------------------------------------------------------
# 4. Internal Validators & Canonical Pure Functions
# ---------------------------------------------------------------------------


def validate_strict_non_bool_int(
    raw_value: object,
    *,
    field_name: str,
    min_value: int | None = None,
    max_value: int | None = None,
) -> int:
    """Rejects bool, float, Decimal, str, None, and out-of-range ints (`P-47` / `INV-EP-06B`)."""
    if isinstance(raw_value, bool) or not isinstance(raw_value, int):
        raise StrictIntegerCoercionError(
            f"STRICT_NON_BOOL_INT_REQUIRED:{field_name}:got={type(raw_value).__name__}"
        )
    if min_value is not None and raw_value < min_value:
        raise StrictIntegerCoercionError(
            f"STRICT_INT_BELOW_MIN:{field_name}:{raw_value}<{min_value}"
        )
    if max_value is not None and raw_value > max_value:
        raise StrictIntegerCoercionError(
            f"STRICT_INT_ABOVE_MAX:{field_name}:{raw_value}>{max_value}"
        )
    return raw_value


def assert_zero_wall1_currency(
    text: str,
    *,
    field_label: str,
    forbid_commercial_lexemes: bool = False,
) -> str:
    """Cross-engine P-53 Wall-1 currency guard (allows RS485/RS232/RS422/RS0/RS100/$PATH; blocks currency)."""
    if not isinstance(text, str):
        raise Wall1CurrencyLeakViolationError(
            f"WALL1_NON_STRING_PAYLOAD:{field_label}"
        )
    match = WALL1_CURRENCY_FORBIDDEN_RE.search(text)
    if match is not None:
        raise Wall1CurrencyLeakViolationError(
            f"WALL1_CURRENCY_TOKEN_FORBIDDEN:{field_label}:matched={match.group(0)!r}"
        )
    if forbid_commercial_lexemes:
        lex_match = WALL1_COMMERCIAL_LEXEME_EXTENSION_RE.search(text)
        if lex_match is not None:
            raise Wall1CurrencyLeakViolationError(
                f"WALL1_COMMERCIAL_LEXEME_FORBIDDEN:{field_label}:matched={lex_match.group(0)!r}"
            )
    return text


def assert_worm_notary_signed_event(
    *,
    notary_key_id: str,
    notary_key_role_scope: str,
    payload_jcs_sha256: str,
    ed25519_sig_hex: str,
    expected_role_scope: str = REQUIRED_STUDIO_NOTARY_KEY_ROLE_SCOPE,
) -> str:
    """Enforces GovernanceWormNotaryPort signing provenance (`SLM-25` / `INV-SR-06E`)."""
    if not isinstance(notary_key_id, str) or not notary_key_id.strip():
        raise WormNotarySignatureRequiredError("WORM_NOTARY_KEY_ID_REQUIRED")
    if notary_key_role_scope != expected_role_scope:
        raise WormNotarySignatureRequiredError(
            f"WORM_NOTARY_ROLE_SCOPE_MISMATCH:expected={expected_role_scope}:got={notary_key_role_scope!r}"
        )
    if not isinstance(payload_jcs_sha256, str) or not _HEX_64_RE.fullmatch(payload_jcs_sha256):
        raise WormNotarySignatureRequiredError("WORM_NOTARY_INVALID_PAYLOAD_JCS_SHA256")
    try:
        return assert_non_forged_ed25519_sig_hex(
            ed25519_sig_hex,
            field_label="ed25519_sig_hex",
        )
    except (ValueError, PermissionError) as exc:
        raise WormNotarySignatureRequiredError(f"WORM_NOTARY_SIGNATURE_REJECTED:{exc}") from exc


def _require_uuid_str(value: str, *, field_name: str) -> str:
    if not isinstance(value, str) or not _UUID_LOWER_RE.fullmatch(value):
        raise ValueError(f"INVALID_CANONICAL_UUID:{field_name}:{value!r}")
    # Double-check RFC 4122 structural parse
    UUID(value)
    return value


def _require_hex64(value: str, *, field_name: str) -> str:
    if not isinstance(value, str) or not _HEX_64_RE.fullmatch(value):
        raise ValueError(f"INVALID_SHA256_HEX:{field_name}")
    return value


def _require_non_empty_str(
    value: str,
    *,
    field_name: str,
    min_len: int = 1,
    max_len: int = 256,
) -> str:
    if not isinstance(value, str):
        raise ValueError(f"STRING_REQUIRED:{field_name}")
    stripped = value.strip()
    if len(stripped) < min_len or len(value) > max_len:
        raise ValueError(
            f"STRING_LENGTH_OUT_OF_RANGE:{field_name}:raw_len={len(value)}:stripped_len={len(stripped)}:bounds=[{min_len},{max_len}]"
        )
    return value


def _require_slot_token_pairs_tuple(
    pairs: tuple[tuple[str, str], ...],
    *,
    field_name: str,
) -> tuple[tuple[str, str], ...]:
    if not isinstance(pairs, tuple):
        raise ValueError(f"IMMUTABLE_TUPLE_REQUIRED:{field_name}:got={type(pairs).__name__}")
    for idx, pair in enumerate(pairs):
        if not isinstance(pair, tuple) or len(pair) != 2:
            raise ValueError(f"INVALID_SLOT_TOKEN_PAIR:{field_name}[{idx}]")
        slot_id, token_val = pair
        _require_non_empty_str(slot_id, field_name=f"{field_name}[{idx}].slot_id", min_len=1, max_len=96)
        _require_non_empty_str(token_val, field_name=f"{field_name}[{idx}].token_val", min_len=1, max_len=128)
    return pairs


def _require_decimal_or_none(value: Decimal | None, *, field_name: str) -> Decimal | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, Decimal) or not value.is_finite():
        raise ValueError(f"FINITE_DECIMAL_REQUIRED:{field_name}")
    return value


# ---------------------------------------------------------------------------
# 5. Deeply Immutable Frozen Ring-0 DTOs (0 float, 0 Any, 0 mutable fields)
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class OverlaySafetyRebaseInput:
    """Pure Ring-0 input to the Safety-First 5-Case Directional Rebaser (`SLM-50`)."""

    overlay_id: str
    family_code: str
    variant_partition_key: str
    overlay_domain: OverlayDomainKind
    premise_mode: OverlayPremiseMode
    target_field_path: str
    overlay_lexorank: str
    composite_semantic_premise_sha256: str
    referenced_slot_tokens: tuple[tuple[str, str], ...]
    steward_patched_canonical_val: str
    pinned_upper_safety_bound: Decimal | None
    pinned_lower_safety_bound: Decimal | None
    is_safety_widening_or_bound: bool
    ed25519_sig_hex: str
    available_slot_tokens: tuple[tuple[str, str], ...]
    target_schema_removed: bool
    new_semantic_premise_sha256: str | None
    new_extracted_canonical_val: str | None
    new_extracted_upper_safety_bound: Decimal | None = None
    new_extracted_lower_safety_bound: Decimal | None = None

    def __post_init__(self) -> None:
        _require_uuid_str(self.overlay_id, field_name="overlay_id")
        if not isinstance(self.family_code, str) or not _FAMILY_CODE_RE.fullmatch(self.family_code):
            raise ValueError(f"INVALID_FAMILY_CODE:{self.family_code!r}")
        _require_non_empty_str(self.variant_partition_key, field_name="variant_partition_key", max_len=64)
        object.__setattr__(self, "overlay_domain", OverlayDomainKind(self.overlay_domain))
        object.__setattr__(self, "premise_mode", OverlayPremiseMode(self.premise_mode))
        _require_non_empty_str(self.target_field_path, field_name="target_field_path", max_len=160)
        if not isinstance(self.overlay_lexorank, str) or not _LEXORANK_RE.fullmatch(self.overlay_lexorank):
            raise ValueError(f"INVALID_OVERLAY_LEXORANK:{self.overlay_lexorank!r}")
        _require_hex64(
            self.composite_semantic_premise_sha256,
            field_name="composite_semantic_premise_sha256",
        )
        _require_slot_token_pairs_tuple(
            self.referenced_slot_tokens,
            field_name="referenced_slot_tokens",
        )
        _require_slot_token_pairs_tuple(
            self.available_slot_tokens,
            field_name="available_slot_tokens",
        )
        assert_zero_wall1_currency(
            self.steward_patched_canonical_val,
            field_label="steward_patched_canonical_val",
        )
        _require_decimal_or_none(self.pinned_upper_safety_bound, field_name="pinned_upper_safety_bound")
        _require_decimal_or_none(self.pinned_lower_safety_bound, field_name="pinned_lower_safety_bound")
        _require_decimal_or_none(
            self.new_extracted_upper_safety_bound,
            field_name="new_extracted_upper_safety_bound",
        )
        _require_decimal_or_none(
            self.new_extracted_lower_safety_bound,
            field_name="new_extracted_lower_safety_bound",
        )
        if not isinstance(self.is_safety_widening_or_bound, bool):
            raise ValueError("BOOL_REQUIRED:is_safety_widening_or_bound")
        if not isinstance(self.target_schema_removed, bool):
            raise ValueError("BOOL_REQUIRED:target_schema_removed")
        if self.new_semantic_premise_sha256 is not None:
            _require_hex64(self.new_semantic_premise_sha256, field_name="new_semantic_premise_sha256")
        if self.new_extracted_canonical_val is not None:
            assert_zero_wall1_currency(
                self.new_extracted_canonical_val,
                field_label="new_extracted_canonical_val",
            )


@dataclass(frozen=True, slots=True)
class OverlayRebaseEvaluationResult:
    """Deterministic output of evaluate_overlay_rebase_with_safety_precedence."""

    overlay_id: str
    rebase_verdict: OverlayRebaseVerdict
    requires_safety_approver: bool
    safety_precedence_override_triggered: bool
    reason_code: str

    def __post_init__(self) -> None:
        _require_uuid_str(self.overlay_id, field_name="overlay_id")
        object.__setattr__(self, "rebase_verdict", OverlayRebaseVerdict(self.rebase_verdict))
        if not isinstance(self.requires_safety_approver, bool):
            raise ValueError("BOOL_REQUIRED:requires_safety_approver")
        if not isinstance(self.safety_precedence_override_triggered, bool):
            raise ValueError("BOOL_REQUIRED:safety_precedence_override_triggered")
        _require_non_empty_str(self.reason_code, field_name="reason_code", max_len=96)
        if (
            self.rebase_verdict == OverlayRebaseVerdict.DIRECTIONAL_SAFETY_TIGHTENING_RED
            and not self.requires_safety_approver
        ):
            raise ValueError("DIRECTIONAL_SAFETY_TIGHTENING_REQUIRES_SAFETY_APPROVER")
        if (
            self.safety_precedence_override_triggered
            and self.rebase_verdict != OverlayRebaseVerdict.DIRECTIONAL_SAFETY_TIGHTENING_RED
        ):
            raise ValueError("SAFETY_PRECEDENCE_OVERRIDE_ONLY_LAWFUL_ON_TIGHTENING_RED")


def evaluate_overlay_rebase_with_safety_precedence(
    inp: OverlaySafetyRebaseInput,
) -> OverlayRebaseEvaluationResult:
    """Pure <0.1 ms Safety-First 5-Case Rebase Evaluator (Case 5 -> Case 4 -> Premise).

    Closes SLM-50: Case 5 (dangling slot / schema removal) and Case 4 (directional safety
    tightening) ALWAYS execute BEFORE SHOP_POLICY_DOMAIN_PREMISE auto-carry and premise-hash
    equality, and forged/missing Ed25519 signatures fail closed via OverlayRebaseSignatureError.
    """
    # Step 0: Fail-closed non-forged signature check (eliminates `"0" * 16` masking at L75).
    try:
        assert_non_forged_ed25519_sig_hex(inp.ed25519_sig_hex, field_label="overlay.ed25519_sig_hex")
    except (ValueError, PermissionError) as exc:
        raise OverlayRebaseSignatureError(f"OVERLAY_REBASE_SIGNATURE_INVALID:{exc}") from exc

    # Step 1 (Case 5): Target schema removed OR any referenced slot token vanished.
    if inp.target_schema_removed:
        return OverlayRebaseEvaluationResult(
            overlay_id=inp.overlay_id,
            rebase_verdict=OverlayRebaseVerdict.DANGLING_TARGET_TOMBSTONED_RED,
            requires_safety_approver=inp.is_safety_widening_or_bound,
            safety_precedence_override_triggered=False,
            reason_code="CASE5_TARGET_SCHEMA_REMOVED",
        )
    available_slot_set = frozenset(inp.available_slot_tokens)
    for req_pair in inp.referenced_slot_tokens:
        if req_pair not in available_slot_set:
            return OverlayRebaseEvaluationResult(
                overlay_id=inp.overlay_id,
                rebase_verdict=OverlayRebaseVerdict.DANGLING_TARGET_TOMBSTONED_RED,
                requires_safety_approver=inp.is_safety_widening_or_bound,
                safety_precedence_override_triggered=False,
                reason_code="CASE5_REFERENCED_SLOT_TOKEN_VANISHED",
            )

    # Step 2 (Case 4): Directional safety tightening STRICTLY BEFORE shop-policy & premise equality!
    upper_tightened = (
        inp.pinned_upper_safety_bound is not None
        and inp.new_extracted_upper_safety_bound is not None
        and inp.pinned_upper_safety_bound > inp.new_extracted_upper_safety_bound
    )
    lower_tightened = (
        inp.pinned_lower_safety_bound is not None
        and inp.new_extracted_lower_safety_bound is not None
        and inp.pinned_lower_safety_bound < inp.new_extracted_lower_safety_bound
    )
    if upper_tightened or lower_tightened:
        was_would_have_auto_carried = inp.premise_mode in (
            OverlayPremiseMode.SHOP_POLICY_DOMAIN_PREMISE,
            OverlayPremiseMode.UNCONDITIONAL_HOUSE_LAW,
        ) or (
            inp.new_semantic_premise_sha256 is not None
            and inp.new_semantic_premise_sha256 == inp.composite_semantic_premise_sha256
        )
        return OverlayRebaseEvaluationResult(
            overlay_id=inp.overlay_id,
            rebase_verdict=OverlayRebaseVerdict.DIRECTIONAL_SAFETY_TIGHTENING_RED,
            requires_safety_approver=True,
            safety_precedence_override_triggered=was_would_have_auto_carried,
            reason_code=(
                "CASE4_UPPER_SAFETY_BOUND_TIGHTENED"
                if upper_tightened
                else "CASE4_LOWER_SAFETY_BOUND_TIGHTENED"
            ),
        )

    # Step 3: Safe shop-policy / unconditional house-law auto-carry (ONLY after Case 5 & Case 4 pass!).
    if inp.premise_mode in (
        OverlayPremiseMode.SHOP_POLICY_DOMAIN_PREMISE,
        OverlayPremiseMode.UNCONDITIONAL_HOUSE_LAW,
    ):
        return OverlayRebaseEvaluationResult(
            overlay_id=inp.overlay_id,
            rebase_verdict=OverlayRebaseVerdict.AUTO_CARRIED_GREEN,
            requires_safety_approver=False,
            safety_precedence_override_triggered=False,
            reason_code="CASE1_SHOP_POLICY_SAFE_AUTO_CARRY",
        )

    # Step 4: Missing brochure premise digest on brochure-anchored overlay -> Case 5 tombstone.
    if inp.new_semantic_premise_sha256 is None:
        return OverlayRebaseEvaluationResult(
            overlay_id=inp.overlay_id,
            rebase_verdict=OverlayRebaseVerdict.DANGLING_TARGET_TOMBSTONED_RED,
            requires_safety_approver=inp.is_safety_widening_or_bound,
            safety_precedence_override_triggered=False,
            reason_code="CASE5_MISSING_NEW_PREMISE_DIGEST",
        )

    # Step 5 (Case 1): Exact premise digest preserved (and Case 4 already verified clean).
    if inp.new_semantic_premise_sha256 == inp.composite_semantic_premise_sha256:
        return OverlayRebaseEvaluationResult(
            overlay_id=inp.overlay_id,
            rebase_verdict=OverlayRebaseVerdict.AUTO_CARRIED_GREEN,
            requires_safety_approver=False,
            safety_precedence_override_triggered=False,
            reason_code="CASE1_PREMISE_DIGEST_UNCHANGED",
        )

    # Step 6 (Case 2): Upstream brochure absorbed steward correction identically.
    if (
        inp.new_extracted_canonical_val is not None
        and inp.new_extracted_canonical_val.strip() == inp.steward_patched_canonical_val.strip()
    ):
        return OverlayRebaseEvaluationResult(
            overlay_id=inp.overlay_id,
            rebase_verdict=OverlayRebaseVerdict.AUTO_ABSORBED_RETIRED_GREEN,
            requires_safety_approver=False,
            safety_precedence_override_triggered=False,
            reason_code="CASE2_ABSORBED_BY_UPSTREAM_BROCHURE",
        )

    # Step 7 (Case 3): Non-tightening premise drift -> AMBER steward review.
    return OverlayRebaseEvaluationResult(
        overlay_id=inp.overlay_id,
        rebase_verdict=OverlayRebaseVerdict.STALE_PREMISE_AMBER_REVIEW,
        requires_safety_approver=inp.is_safety_widening_or_bound,
        safety_precedence_override_triggered=False,
        reason_code="CASE3_STALE_PREMISE_AMBER_REVIEW",
    )


def assert_rebase_verdict_safe_for_auto_carry(result: OverlayRebaseEvaluationResult) -> None:
    """Fail-closed guard blocking auto-carry whenever Case-4 tightening fired (`SP-20`)."""
    if result.rebase_verdict == OverlayRebaseVerdict.DIRECTIONAL_SAFETY_TIGHTENING_RED:
        raise OverlaySafetyTighteningBlockedError(
            f"OVERLAY_SAFETY_TIGHTENING_BLOCKED:{result.overlay_id}:{result.reason_code}"
        )


@dataclass(frozen=True, slots=True)
class OverlayRebaseReceiptDto:
    """Exact 1:1 bijection with PG16 `supply_overlay_rebase_receipts` (028.sql:138-167) & Draft 2020-12 Schema."""

    rebase_receipt_id: str
    tenant_id: str
    build_id: str
    overlay_id: str
    family_code: str
    variant_partition_key: str
    rebase_verdict: OverlayRebaseVerdict
    prior_semantic_premise_sha256: str
    new_semantic_premise_sha256: str | None
    rebound_hover_anchor_id: str | None
    requires_safety_approver: bool
    safety_precedence_override_triggered: bool
    resolved_by_overlay_id: str | None
    evaluated_at_utc: str

    def __post_init__(self) -> None:
        _require_uuid_str(self.rebase_receipt_id, field_name="rebase_receipt_id")
        _require_uuid_str(self.tenant_id, field_name="tenant_id")
        _require_uuid_str(self.build_id, field_name="build_id")
        _require_uuid_str(self.overlay_id, field_name="overlay_id")
        if not isinstance(self.family_code, str) or not _FAMILY_CODE_RE.fullmatch(self.family_code):
            raise ValueError(f"INVALID_FAMILY_CODE:{self.family_code!r}")
        _require_non_empty_str(self.variant_partition_key, field_name="variant_partition_key", max_len=64)
        object.__setattr__(self, "rebase_verdict", OverlayRebaseVerdict(self.rebase_verdict))
        _require_hex64(self.prior_semantic_premise_sha256, field_name="prior_semantic_premise_sha256")
        if self.new_semantic_premise_sha256 is not None:
            _require_hex64(self.new_semantic_premise_sha256, field_name="new_semantic_premise_sha256")
        if self.rebound_hover_anchor_id is not None:
            _require_uuid_str(self.rebound_hover_anchor_id, field_name="rebound_hover_anchor_id")
        if not isinstance(self.requires_safety_approver, bool):
            raise ValueError("BOOL_REQUIRED:requires_safety_approver")
        if not isinstance(self.safety_precedence_override_triggered, bool):
            raise ValueError("BOOL_REQUIRED:safety_precedence_override_triggered")
        if self.resolved_by_overlay_id is not None:
            _require_uuid_str(self.resolved_by_overlay_id, field_name="resolved_by_overlay_id")
        if not isinstance(self.evaluated_at_utc, str) or not _ISO_UTC_RE.fullmatch(self.evaluated_at_utc):
            raise ValueError(f"INVALID_ISO_UTC_TIMESTAMP:{self.evaluated_at_utc!r}")
        if (
            self.rebase_verdict == OverlayRebaseVerdict.DIRECTIONAL_SAFETY_TIGHTENING_RED
            and not self.requires_safety_approver
        ):
            raise ValueError("DIRECTIONAL_SAFETY_TIGHTENING_REQUIRES_SAFETY_APPROVER")
        if (
            self.safety_precedence_override_triggered
            and self.rebase_verdict != OverlayRebaseVerdict.DIRECTIONAL_SAFETY_TIGHTENING_RED
        ):
            raise ValueError("SAFETY_PRECEDENCE_OVERRIDE_ONLY_LAWFUL_ON_TIGHTENING_RED")


@dataclass(frozen=True, slots=True)
class FeedbackInboxTriageRequestDto:
    """Exact 1:1 bijection with Draft 2020-12 Schema closing Demand feedback & Q-SS-50 diagnostics to overlays."""

    tenant_id: str
    feedback_note_id: str
    actor_entra_oid: str
    family_code: str
    disposition: FeedbackTriageDisposition
    triage_rationale: str
    expected_family_epoch: int
    proposed_synonym_phrase: str | None = None
    linked_diagnostic_proposal_id: str | None = None
    target_overlay_domain: OverlayDomainKind | None = None

    def __post_init__(self) -> None:
        _require_uuid_str(self.tenant_id, field_name="tenant_id")
        _require_uuid_str(self.feedback_note_id, field_name="feedback_note_id")
        _require_uuid_str(self.actor_entra_oid, field_name="actor_entra_oid")
        if not isinstance(self.family_code, str) or not _FAMILY_CODE_RE.fullmatch(self.family_code):
            raise ValueError(f"INVALID_FAMILY_CODE:{self.family_code!r}")
        disp = FeedbackTriageDisposition(self.disposition)
        object.__setattr__(self, "disposition", disp)
        _require_non_empty_str(
            self.triage_rationale,
            field_name="triage_rationale",
            min_len=MIN_TRIAGE_RATIONALE_CHARS,
            max_len=MAX_TRIAGE_RATIONALE_CHARS,
        )
        assert_zero_wall1_currency(self.triage_rationale, field_label="triage_rationale")
        validate_strict_non_bool_int(
            self.expected_family_epoch,
            field_name="expected_family_epoch",
            min_value=0,
            max_value=MAX_EXPECTED_EPOCH,
        )
        if self.proposed_synonym_phrase is not None:
            _require_non_empty_str(
                self.proposed_synonym_phrase,
                field_name="proposed_synonym_phrase",
                min_len=MIN_SYNONYM_PHRASE_CHARS,
                max_len=MAX_SYNONYM_PHRASE_CHARS,
            )
            assert_zero_wall1_currency(
                self.proposed_synonym_phrase,
                field_label="proposed_synonym_phrase",
            )
        if self.linked_diagnostic_proposal_id is not None:
            _require_uuid_str(
                self.linked_diagnostic_proposal_id,
                field_name="linked_diagnostic_proposal_id",
            )
        expected_domain = _DISPOSITION_TO_OVERLAY_DOMAIN[disp]
        if disp == FeedbackTriageDisposition.PROMOTE_TO_BUYER_SYNONYM_OVERLAY:
            if self.proposed_synonym_phrase is None:
                raise ValueError("PROPOSED_SYNONYM_PHRASE_REQUIRED_FOR_SYNONYM_PROMOTION")
        if self.target_overlay_domain is not None:
            dom = OverlayDomainKind(self.target_overlay_domain)
            object.__setattr__(self, "target_overlay_domain", dom)
            if disp == FeedbackTriageDisposition.DISMISS_WITH_RATIONALE:
                raise ValueError("DISMISS_DISPOSITION_FORBIDS_TARGET_OVERLAY_DOMAIN")
            if (
                disp != FeedbackTriageDisposition.STAGE_RULE_STUDIO_OVERLAY
                and expected_domain is not None
                and dom != expected_domain
            ):
                raise ValueError(
                    f"DISPOSITION_DOMAIN_MISMATCH:{disp.value}:expected={expected_domain.value}:got={dom.value}"
                )
        elif expected_domain is not None:
            object.__setattr__(self, "target_overlay_domain", expected_domain)


@dataclass(frozen=True, slots=True)
class ReferenceDeskSolveQueryDto:
    """100% Stratum-alpha deterministic async Reference Desk query (0 vertical nouns, 0 Wall-1 prices)."""

    tenant_id: str
    omnibox_query: str
    strict_rfq_mode: bool = True
    market_channel_code: str = "DOMESTIC_DEFAULT"
    consultant_profile_id: str | None = None
    buyer_account_profile_id: str | None = None
    top_k: int = 5

    def __post_init__(self) -> None:
        _require_uuid_str(self.tenant_id, field_name="tenant_id")
        _require_non_empty_str(
            self.omnibox_query,
            field_name="omnibox_query",
            min_len=1,
            max_len=MAX_OMNIBOX_QUERY_CHARS,
        )
        assert_zero_wall1_currency(self.omnibox_query, field_label="omnibox_query")
        if not isinstance(self.strict_rfq_mode, bool):
            raise ValueError("BOOL_REQUIRED:strict_rfq_mode")
        _require_non_empty_str(self.market_channel_code, field_name="market_channel_code", max_len=48)
        if self.consultant_profile_id is not None:
            _require_uuid_str(self.consultant_profile_id, field_name="consultant_profile_id")
        if self.buyer_account_profile_id is not None:
            _require_uuid_str(self.buyer_account_profile_id, field_name="buyer_account_profile_id")
        validate_strict_non_bool_int(
            self.top_k,
            field_name="top_k",
            min_value=MIN_REFERENCE_DESK_TOP_K,
            max_value=MAX_REFERENCE_DESK_TOP_K,
        )


@dataclass(frozen=True, slots=True)
class ReferenceDeskSolveCandidateDto:
    """Single deterministic Stratum-alpha Reference Desk match in pure integer bps (0 floats)."""

    family_code: str
    display_title: str
    rrf_score_bps: int
    verdict_level: ReferenceDeskVerdictLevel
    matched_alias_scope: str
    active_widget_kinds: tuple[str, ...] = ()
    citation_badges: tuple[OverlayCitationBadge, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.family_code, str) or not _FAMILY_CODE_RE.fullmatch(self.family_code):
            raise ValueError(f"INVALID_FAMILY_CODE:{self.family_code!r}")
        _require_non_empty_str(self.display_title, field_name="display_title", max_len=200)
        assert_zero_wall1_currency(self.display_title, field_label="display_title")
        validate_strict_non_bool_int(
            self.rrf_score_bps,
            field_name="rrf_score_bps",
            min_value=BPS_MIN,
            max_value=BPS_MAX,
        )
        object.__setattr__(self, "verdict_level", ReferenceDeskVerdictLevel(self.verdict_level))
        _require_non_empty_str(self.matched_alias_scope, field_name="matched_alias_scope", max_len=64)
        if not isinstance(self.active_widget_kinds, tuple):
            raise ValueError(
                f"IMMUTABLE_TUPLE_REQUIRED:active_widget_kinds:got={type(self.active_widget_kinds).__name__}"
            )
        for idx, wk in enumerate(self.active_widget_kinds):
            _require_non_empty_str(wk, field_name=f"active_widget_kinds[{idx}]", max_len=96)
        if not isinstance(self.citation_badges, tuple):
            raise ValueError(
                f"IMMUTABLE_TUPLE_REQUIRED:citation_badges:got={type(self.citation_badges).__name__}"
            )
        for idx, badge in enumerate(self.citation_badges):
            if not isinstance(badge, OverlayCitationBadge):
                raise ValueError(f"INVALID_OVERLAY_CITATION_BADGE:citation_badges[{idx}]")


@dataclass(frozen=True, slots=True)
class ReferenceDeskSolveResultDto:
    """Deterministic async Reference Desk result bound to a real 64-hex active epoch (0 Wall-1 prices)."""

    tenant_id: str
    active_epoch_sha256: str
    pinned_activation_seq: int
    verdict_level: ReferenceDeskVerdictLevel
    candidates: tuple[ReferenceDeskSolveCandidateDto, ...]
    wall1_zero_currency_verified: bool = True

    def __post_init__(self) -> None:
        _require_uuid_str(self.tenant_id, field_name="tenant_id")
        _require_hex64(self.active_epoch_sha256, field_name="active_epoch_sha256")
        validate_strict_non_bool_int(
            self.pinned_activation_seq,
            field_name="pinned_activation_seq",
            min_value=1,
            max_value=1_000_000_000,
        )
        object.__setattr__(self, "verdict_level", ReferenceDeskVerdictLevel(self.verdict_level))
        if not isinstance(self.candidates, tuple):
            raise ValueError(
                f"IMMUTABLE_TUPLE_REQUIRED:candidates:got={type(self.candidates).__name__}"
            )
        for idx, cand in enumerate(self.candidates):
            if not isinstance(cand, ReferenceDeskSolveCandidateDto):
                raise ValueError(f"INVALID_CANDIDATE_DTO:candidates[{idx}]")
        if self.wall1_zero_currency_verified is not True:
            raise Wall1CurrencyLeakViolationError("REFERENCE_DESK_WALL1_VERIFICATION_REQUIRED")


__all__: tuple[str, ...] = (
    "BAND_C_IMMUTABLE_KEYS_CANONICAL",
    "BandBPolicyDomainCanonical",
    "FeedbackInboxTriageRequestDto",
    "FeedbackNoteTriageStatus",
    "FeedbackTriageDisposition",
    "OverlayDomainKind",
    "OverlayPremiseMode",
    "OverlayRebaseEvaluationResult",
    "OverlayRebaseReceiptDto",
    "OverlayRebaseSignatureError",
    "OverlayRebaseVerdict",
    "OverlaySafetyRebaseInput",
    "OverlaySafetyTighteningBlockedError",
    "ReferenceDeskSolveCandidateDto",
    "ReferenceDeskSolveQueryDto",
    "ReferenceDeskSolveResultDto",
    "ReferenceDeskVerdictLevel",
    "StrictIntegerCoercionError",
    "SupplyStudioViewLane",
    "WALL1_COMMERCIAL_LEXEME_EXTENSION_RE",
    "WALL1_CURRENCY_FORBIDDEN_PG_POSIX_ARE",
    "WALL1_CURRENCY_FORBIDDEN_PYTHON_PATTERN",
    "WALL1_CURRENCY_FORBIDDEN_RE",
    "Wall1CurrencyLeakViolationError",
    "WormNotarySignatureRequiredError",
    "assert_rebase_verdict_safe_for_auto_carry",
    "assert_worm_notary_signed_event",
    "assert_zero_wall1_currency",
    "evaluate_overlay_rebase_with_safety_precedence",
    "validate_strict_non_bool_int",
)

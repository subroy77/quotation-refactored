# Target File (SW-0, net-new, Ring-0 Module #16):
# src/core/shared_kernel/supply/supply_distillation_contracts.py
"""Ring 0 Shared Kernel Phase 7C K >= 3 Anonymized Stratum-gamma -> Stratum-beta Distillation Contracts.

Pure Python 3.12 stdlib + sibling shared_kernel imports ONLY (`0` Any, `0` float, `0` math,
`0` I/O, `0` getattr/hasattr, `0` bare assert, `0` upward imports, `0` vertical nouns).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from enum import StrEnum
import hashlib
import re
from uuid import UUID

from src.core.shared_kernel.demand_pava_calibration_contracts import (
    AntiAutophagyConsolidationDisposition,
    PartnerLexicalAliasFederationVerdict,
    evaluate_partner_lexical_federation_gate,
)
from src.core.shared_kernel.override_and_epoch_governance import (
    STOCKOUT_BURST_WINDOW_DAYS,
    OverridePromotionScope,
)
from src.core.shared_kernel.primitives import JsonValue
from src.core.shared_kernel.supply.supply_lexicon_contracts import (
    DEFAULT_STOPWORD_AND_TABLE_HEADER_DENYSET,
    LEGACY_PG_NAMESPACE_TO_CANONICAL,
    CanonicalLexiconNamespace,
)
from src.core.shared_kernel.supply.supply_overlay_and_studio_contracts import (
    WALL1_CURRENCY_FORBIDDEN_RE,
    Wall1CurrencyLeakViolationError,
    assert_zero_wall1_currency,
    validate_strict_non_bool_int,
)
from src.core.shared_kernel.supply.supply_vertical_pack_contracts import (
    STRATUM_BETA_PACK_SCHEMA_VERSION_V2,
    STRATUM_BETA_SIGNING_DOMAIN_SEP_V2,
    STRATUM_BETA_SIGNING_KEY_ROLE_SCOPE,
    ComponentFileDigestEntry,
    build_pack_signable_jcs_bytes,
)
from src.core.shared_kernel.worm_ledger import canonicalize_jcs_bytes

# ---------------------------------------------------------------------------
# 1. Canonical Bounds, Closed Allowlists & Deterministic Scrubber Regexes
# ---------------------------------------------------------------------------

DISTILLATION_PG_BIGINT_MAX: int = 9_223_372_036_854_775_807
DISTILLATION_MIN_DISTINCT_TENANTS: int = 3
DISTILLATION_MIN_DISTINCT_ORG_ROOTS: int = 3
DISTILLATION_MIN_DISTINCT_NOTARY_KEY_ROOTS: int = 3
DISTILLATION_MIN_TEMPORAL_SPAN_DAYS: int = STOCKOUT_BURST_WINDOW_DAYS  # 14 days
DISTILLATION_MAX_TEMPORAL_SPAN_DAYS: int = 365_000
DISTILLATION_MIN_FIDELITY_BPS: int = 5_000
DISTILLATION_MAX_FIDELITY_BPS: int = 9_600
DISTILLATION_MIN_FIDELITY_DECIMAL: Decimal = Decimal("0.5000")
DISTILLATION_MAX_FIDELITY_DECIMAL: Decimal = Decimal("0.9600")
DISTILLATION_MAX_RATIFICATION_AUTH_AGE_SECONDS: int = 900
DISTILLATION_MIN_ALIAS_CHARS: int = 2
DISTILLATION_MAX_ALIAS_CHARS: int = 128
DISTILLATION_MIN_CONCEPT_ID_CHARS: int = 2
DISTILLATION_MAX_CONCEPT_ID_CHARS: int = 96
DISTILLATION_FUZZY_MIN_TOKEN_LEN: int = 6
DISTILLATION_MAX_CORROBORATIONS_PER_CANDIDATE: int = 10_000
DISTILLATION_MAX_ENTRIES_PER_PR_BUNDLE: int = 5_000
DISTILLATION_MAX_HELD_COUNT: int = 100_000
DISTILLATION_MAX_REJECTED_COUNT: int = 1_000_000

DISTILLATION_PR_BUNDLE_DOMAIN_SEP_V1: str = "STRATUM_BETA_K3_DISTILLATION_PR_BUNDLE_V1"
DISTILLATION_UNIVERSAL_SYNONYM_SCOPE: str = "K3_CROSS_TENANT_DISTILLED"

DISTILLATION_ELIGIBLE_NAMESPACES: frozenset[CanonicalLexiconNamespace] = frozenset(
    {
        CanonicalLexiconNamespace.MATERIAL,
        CanonicalLexiconNamespace.FLUID,
        CanonicalLexiconNamespace.CAPABILITY,
    }
)

DISTILLATION_FORBIDDEN_NAMESPACE_LABELS: frozenset[str] = frozenset(
    {
        "FAMILY",
        "FAMILY_PREFIX",
        "CONCEPT_CATEGORY",
        "CONNECTION",
        "CONNECTION_STD",
        "APPLICATION_DUTY",
        "ERP_MATERIAL_MASTER",
    }
)

# Downward-promoted Ring-0 mirror of precedent_mining_airlock.py:38-42 (0 upward imports!).
DISTILLATION_TAG_OR_RANGE_NOISE_RE: re.Pattern[str] = re.compile(
    r"(?i)(?:\b(?:LT|LG|LS|LI|LIT|LSH|LSL|TT|TW|PT|FT|XV|BV|GV|CV|PCV|FCV)[\s\-]*\d+"
    r"|\b\d+\s*(?:\-|–|to)\s*\d+\s*(?:m|mm|cm|bar|barg|psi|c|degc|kg)\b"
    r"|\b\d{3,5}\s*mm\b)"
)

DISTILLATION_CORPORATE_ENTITY_RE: re.Pattern[str] = re.compile(
    r"(?i)\b(?:PVT|LTD|LIMITED|LLC|LLP|GMBH|INC|CORP|CORPORATION|EPC|REFINERY|PLANT|PROJECT|WORKS)\b"
)

DISTILLATION_CONTACT_AND_TAX_PII_RE: re.Pattern[str] = re.compile(
    r"(?i)(?:"
    r"[a-z0-9._%+\-]+@[a-z0-9.\-]+\.[a-z]{2,}"
    r"|https?://\S+"
    r"|\bwww\.[a-z0-9.\-]+\.[a-z]{2,}"
    r"|\b\d{2}[a-z]{5}\d{4}[a-z][1-9a-z]z[0-9a-z]\b"
    r"|\b[a-z]{5}\d{4}[a-z]\b"
    r"|\b[a-z]{2}\d{2}[a-z0-9]{11,30}\b"
    r")"
)

# Engineering standards explicitly exempted from digit-counting phone PII detection (SP-36, SP-40).
# Base digits bounded to 1..5 (?!\d); ambiguous "IS" requires an explicit 4-digit year (19xx|20xx)
# so English "CONTACT IS 9876543210" / "NUMBER IS 98765-43210" / "ISO 9876543210" NEVER mask phones!
_DISTILL_ENG_STD_CODE_RE: re.Pattern[str] = re.compile(
    r"(?i)\b(?:ISO|IEC|EN|ASTM|ASME|ANSI|API|DIN|BS|ISA|IEEE|NACE|MSS|AWWA)\s+"
    r"[A-Z]{0,2}\d{1,5}(?:[.\-]\d{1,3}){0,2}(?:[\-\s](?:19|20)\d{2})?(?!\d)"
    r"|\bIS\s+\d{3,5}(?:[.\-]\d{1,3}){0,2}[\-\s](?:19|20)\d{2}(?!\d)"
)
_DISTILL_PHONE_CANDIDATE_RE: re.Pattern[str] = re.compile(
    r"(?<![A-Za-z0-9])(?:\+\s*)?\(?\d[\d\s\-().]{6,22}\d(?![A-Za-z0-9])"
)
_DISTILL_FORBIDDEN_UNICODE_SEP_CHARS: tuple[str, ...] = ("\u00a0", "\u2028", "\u2029")
_DISTILL_ASCII_NORM_ALIAS_RE: re.Pattern[str] = re.compile(
    r"\A(?! )(?!.* \Z)(?!.*  )[\x20-\x40\x5b-\x7e]{2,128}\Z",
    re.ASCII,
)

DISTILLATION_EXTRA_COMMERCIAL_LEXEME_RE: re.Pattern[str] = re.compile(
    r"(?i)\b(?:margin|costing|quotation|invoice|mrp)\b"
)

DISTILLATION_HOLDOUT_PROVENANCE_RE: re.Pattern[str] = re.compile(
    r"(?i)(?:holdout|blind_holdout|unpaired_archive|eval-blind-holdout-vault|\.adlc/holdouts|_local_workspace_data)"
)

_DISTILL_VERTICAL_SLUG_RE: re.Pattern[str] = re.compile(r"\A[a-z][a-z0-9_]{2,63}\Z", re.ASCII)
_DISTILL_SEMVER_RE: re.Pattern[str] = re.compile(
    r"\A(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\Z",
    re.ASCII,
)
_DISTILL_HEX64_RE: re.Pattern[str] = re.compile(r"\A[0-9a-f]{64}\Z", re.ASCII)
_DISTILL_HEX128_RE: re.Pattern[str] = re.compile(r"\A[0-9a-f]{128}\Z", re.ASCII)
_DISTILL_UUID_LOWER_RE: re.Pattern[str] = re.compile(
    r"\A[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\Z",
    re.ASCII,
)
_DISTILL_ISO_UTC_RE: re.Pattern[str] = re.compile(
    r"\A\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?Z\Z",
    re.ASCII,
)
_DISTILL_CONCEPT_ID_RE: re.Pattern[str] = re.compile(r"\A[A-Z0-9][A-Z0-9_.:/\-]{1,95}\Z", re.ASCII)
_DISTILL_FIDELITY_ALPHA_RE: re.Pattern[str] = re.compile(
    r"\A0\.(?:5[0-9]{3}|[6-8][0-9]{3}|9[0-5][0-9]{2}|9600)\Z",
    re.ASCII,
)
_DISTILL_SCOPE_RE: re.Pattern[str] = re.compile(r"\A[A-Z0-9][A-Z0-9_]{2,63}\Z", re.ASCII)
_DISTILL_ALNUM_TOKEN_RE: re.Pattern[str] = re.compile(r"[a-z0-9]+", re.ASCII)


# ---------------------------------------------------------------------------
# 2. Typed Domain Exceptions (Distinct Prefixes — 0 Collisions)
# ---------------------------------------------------------------------------


class SupplyDistillationContractError(ValueError):
    """Raised on schema, strict-type, immutability, semver, or invariant violations."""


class SupplyDistillationAirlockError(PermissionError):
    """Raised fail-closed on NDA, Wall-1, Wall-5, Sybil, dual-human, or chiral key breaches."""


# ---------------------------------------------------------------------------
# 3. Closed StrEnums (Distinct Prefixes — 0 hb02 Coordinate Warts)
# ---------------------------------------------------------------------------


class SupplyDistillationSourceMode(StrEnum):
    """Dual complementary ingestion modes (RULE-08 Option A primary + Option B Stage 3-4)."""

    CONSENT_EXPORTS_OPTION_A = "CONSENT_EXPORTS_OPTION_A"
    PG16_K3_AGGREGATOR_OPTION_B = "PG16_K3_AGGREGATOR_OPTION_B"


class SupplyDistillationOriginTable(StrEnum):
    """Explicit origin classification separating lawful Stratum-gamma rows from NDA/private origins."""

    STEWARD_CURATION_OVERLAY = "STEWARD_CURATION_OVERLAY"
    STAGED_DIALECT_CANDIDATE = "STAGED_DIALECT_CANDIDATE"
    FIELD_OVERRIDE_NOMINATION = "FIELD_OVERRIDE_NOMINATION"
    CARTRIDGE_LEXICAL_SYNONYM = "CARTRIDGE_LEXICAL_SYNONYM"
    PARTNER_SCOPED_LEXICAL_ALIAS = "PARTNER_SCOPED_LEXICAL_ALIAS"
    PARTNER_SPEC_PROFILE = "PARTNER_SPEC_PROFILE"
    SINGLE_QUOTE_OVERRIDE = "SINGLE_QUOTE_OVERRIDE"


DISTILLATION_ADMISSIBLE_ORIGIN_TABLES: frozenset[SupplyDistillationOriginTable] = frozenset(
    {
        SupplyDistillationOriginTable.STEWARD_CURATION_OVERLAY,
        SupplyDistillationOriginTable.STAGED_DIALECT_CANDIDATE,
        SupplyDistillationOriginTable.FIELD_OVERRIDE_NOMINATION,
        SupplyDistillationOriginTable.CARTRIDGE_LEXICAL_SYNONYM,
    }
)

DISTILLATION_PARTNER_QUARANTINE_ORIGINS: frozenset[SupplyDistillationOriginTable] = frozenset(
    {
        SupplyDistillationOriginTable.PARTNER_SCOPED_LEXICAL_ALIAS,
        SupplyDistillationOriginTable.PARTNER_SPEC_PROFILE,
    }
)


class DistillationScrubberFilterLayer(StrEnum):
    """Six mandatory deterministic zero-leakage scrubber layers."""

    LAYER_1_TENANT_IDENTITY_AND_BRAND_STOP_PHRASE = (
        "LAYER_1_TENANT_IDENTITY_AND_BRAND_STOP_PHRASE"
    )
    LAYER_2_OEM_FAMILY_PARTNER_AND_TAG_NOISE = (
        "LAYER_2_OEM_FAMILY_PARTNER_AND_TAG_NOISE"
    )
    LAYER_3_CORPORATE_PII_AND_STOPWORD_DENYSET = (
        "LAYER_3_CORPORATE_PII_AND_STOPWORD_DENYSET"
    )
    LAYER_4_WALL1_COMMERCIAL_CURRENCY = "LAYER_4_WALL1_COMMERCIAL_CURRENCY"
    LAYER_5_WALL5_HOLDOUT_AIRLOCK = "LAYER_5_WALL5_HOLDOUT_AIRLOCK"
    LAYER_6_FIDELITY_CLAMP_AND_CONCEPT_ANCHOR = (
        "LAYER_6_FIDELITY_CLAMP_AND_CONCEPT_ANCHOR"
    )


class StratumBetaDistillationDisposition(StrEnum):
    """Closed deterministic evaluation disposition for every Phase 7C candidate."""

    PROMOTE_TO_STRATUM_BETA_PR_BUNDLE = "PROMOTE_TO_STRATUM_BETA_PR_BUNDLE"
    HELD_SHORT_WINDOW_BURST_REVIEW = "HELD_SHORT_WINDOW_BURST_REVIEW"
    REJECTED_BELOW_K3_INDEPENDENCE = "REJECTED_BELOW_K3_INDEPENDENCE"
    REJECTED_FORBIDDEN_NAMESPACE_OR_MUTATION = "REJECTED_FORBIDDEN_NAMESPACE_OR_MUTATION"
    REJECTED_UNKNOWN_TARGET_CONCEPT_ANCHOR = "REJECTED_UNKNOWN_TARGET_CONCEPT_ANCHOR"
    REJECTED_MISSING_OPT_IN_OR_NDA_PARTNER = "REJECTED_MISSING_OPT_IN_OR_NDA_PARTNER"
    REJECTED_SYNTHETIC_AUTOPHAGY_OR_UNRATIFIED = "REJECTED_SYNTHETIC_AUTOPHAGY_OR_UNRATIFIED"
    QUARANTINED_ZERO_LEAKAGE_SCRUBBER_HIT = "QUARANTINED_ZERO_LEAKAGE_SCRUBBER_HIT"


class DistillationPrBundleBumpKind(StrEnum):
    """Permitted monotonic Stratum-beta pack version bumps (never overwrite, never major)."""

    MINOR = "MINOR"
    PATCH = "PATCH"


_ALL_DISTILLATION_SOURCE_MODES: frozenset[SupplyDistillationSourceMode] = frozenset(
    SupplyDistillationSourceMode
)
_ALL_DISTILLATION_ORIGIN_TABLES: frozenset[SupplyDistillationOriginTable] = frozenset(
    SupplyDistillationOriginTable
)
_ALL_DISTILLATION_SCRUBBER_LAYERS: frozenset[DistillationScrubberFilterLayer] = frozenset(
    DistillationScrubberFilterLayer
)
_ALL_DISTILLATION_DISPOSITIONS: frozenset[StratumBetaDistillationDisposition] = frozenset(
    StratumBetaDistillationDisposition
)
_ALL_DISTILLATION_BUMP_KINDS: frozenset[DistillationPrBundleBumpKind] = frozenset(
    DistillationPrBundleBumpKind
)
_ALL_OVERRIDE_PROMOTION_SCOPES: frozenset[OverridePromotionScope] = frozenset(
    OverridePromotionScope
)


# ---------------------------------------------------------------------------
# 4. Internal Strict Validators (Non-Bool Int, Strict Bool, Single-Line Str)
# ---------------------------------------------------------------------------


def _require_strict_bool(raw_value: object, *, field_name: str) -> bool:
    if type(raw_value) is not bool:
        raise SupplyDistillationContractError(
            f"STRICT_BOOL_REQUIRED:{field_name}:got={type(raw_value).__name__}"
        )
    return raw_value


def _require_strict_int(
    raw_value: object,
    *,
    field_name: str,
    min_value: int,
    max_value: int,
) -> int:
    try:
        return validate_strict_non_bool_int(
            raw_value,
            field_name=field_name,
            min_value=min_value,
            max_value=max_value,
        )
    except ValueError as exc:
        raise SupplyDistillationContractError(str(exc)) from exc


def _has_forbidden_control_or_sep(raw_value: str) -> bool:
    return any(
        ord(ch) < 32 or ord(ch) == 127 or ch in _DISTILL_FORBIDDEN_UNICODE_SEP_CHARS
        for ch in raw_value
    )


def _require_single_line_str(
    raw_value: object,
    *,
    field_name: str,
    min_len: int,
    max_len: int,
) -> str:
    if type(raw_value) is not str:
        raise SupplyDistillationContractError(
            f"STRING_REQUIRED:{field_name}:got={type(raw_value).__name__}"
        )
    if _has_forbidden_control_or_sep(raw_value):
        raise SupplyDistillationContractError(f"MULTILINE_OR_CONTROL_CHAR_FORBIDDEN:{field_name}")
    if len(raw_value) < min_len or len(raw_value) > max_len:
        raise SupplyDistillationContractError(
            f"STRING_LENGTH_OUT_OF_RANGE:{field_name}:len={len(raw_value)}:allowed={min_len}..{max_len}"
        )
    if not raw_value.strip():
        raise SupplyDistillationContractError(f"WHITESPACE_ONLY_STRING_FORBIDDEN:{field_name}")
    return raw_value


def _require_trimmed_single_line_str(
    raw_value: object,
    *,
    field_name: str,
    min_len: int,
    max_len: int,
) -> str:
    val = _require_single_line_str(
        raw_value,
        field_name=field_name,
        min_len=min_len,
        max_len=max_len,
    )
    if val != val.strip():
        raise SupplyDistillationContractError(f"LEADING_OR_TRAILING_WHITESPACE_FORBIDDEN:{field_name}")
    return val


def _require_pattern_str(
    raw_value: object,
    *,
    field_name: str,
    pattern: re.Pattern[str],
) -> str:
    if type(raw_value) is not str:
        raise SupplyDistillationContractError(
            f"STRING_REQUIRED:{field_name}:got={type(raw_value).__name__}"
        )
    if _has_forbidden_control_or_sep(raw_value):
        raise SupplyDistillationContractError(f"MULTILINE_OR_CONTROL_CHAR_FORBIDDEN:{field_name}")
    if not pattern.fullmatch(raw_value):
        raise SupplyDistillationContractError(f"INVALID_FORMAT:{field_name}:{raw_value!r}")
    return raw_value


def _require_uuid_str(raw_value: object, *, field_name: str) -> str:
    val = _require_pattern_str(raw_value, field_name=field_name, pattern=_DISTILL_UUID_LOWER_RE)
    try:
        UUID(val)
    except ValueError as exc:
        raise SupplyDistillationContractError(f"INVALID_UUID:{field_name}:{val!r}") from exc
    return val


def _require_str_tuple(
    raw_value: object,
    *,
    field_name: str,
    max_items: int,
    max_item_len: int = 160,
) -> tuple[str, ...]:
    if type(raw_value) is not tuple:
        raise SupplyDistillationContractError(
            f"IMMUTABLE_TUPLE_REQUIRED:{field_name}:got={type(raw_value).__name__}"
        )
    if len(raw_value) > max_items:
        raise SupplyDistillationContractError(
            f"TUPLE_EXCEEDS_MAX_ITEMS:{field_name}:{len(raw_value)}>{max_items}"
        )
    for idx, item in enumerate(raw_value):
        _require_single_line_str(
            item,
            field_name=f"{field_name}[{idx}]",
            min_len=1,
            max_len=max_item_len,
        )
    return raw_value


def _parse_iso_utc_strict(ts_str: str, *, field_name: str) -> datetime:
    _require_pattern_str(ts_str, field_name=field_name, pattern=_DISTILL_ISO_UTC_RE)
    iso = ts_str[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(iso)
    except ValueError as exc:
        raise SupplyDistillationContractError(
            f"INVALID_ISO_UTC_DATETIME:{field_name}:{ts_str!r}"
        ) from exc
    return parsed.astimezone(timezone.utc)


def _contains_phone_number_pii(raw_text: str) -> bool:
    """Digit-counting phone detector exempting industrial engineering standard codes (SP-36)."""
    masked = _DISTILL_ENG_STD_CODE_RE.sub(" ", raw_text)
    for match in _DISTILL_PHONE_CANDIDATE_RE.finditer(masked):
        token = match.group(0)
        digit_count = sum(1 for ch in token if ch.isdigit())
        if token.lstrip().startswith("+") and digit_count >= 8:
            return True
        if digit_count >= 10:
            return True
    return False


def _parse_semver_tuple(semver: str, *, field_name: str) -> tuple[int, int, int]:
    _require_pattern_str(semver, field_name=field_name, pattern=_DISTILL_SEMVER_RE)
    parts = semver.split(".")
    return (int(parts[0]), int(parts[1]), int(parts[2]))


# ---------------------------------------------------------------------------
# 5. Pure Algorithmic Helpers (Damerau-Levenshtein <= 1, Normalization, Semver)
# ---------------------------------------------------------------------------


def is_distillation_damerau_levenshtein_le_1(left: str, right: str) -> bool:
    """Pure-integer O(L) Optimal String Alignment distance <= 1 (exact, 1 sub/ins/del/transpose)."""
    if type(left) is not str or type(right) is not str:
        raise SupplyDistillationContractError("DAMERAU_INPUTS_MUST_BE_STR")
    a = left.lower()
    b = right.lower()
    if a == b:
        return True
    la, lb = len(a), len(b)
    if abs(la - lb) > 1:
        return False
    if la == lb:
        diffs: list[int] = []
        for idx in range(la):
            if a[idx] != b[idx]:
                diffs.append(idx)
                if len(diffs) > 2:
                    return False
        if len(diffs) == 1:
            return True
        if len(diffs) == 2:
            i, j = diffs[0], diffs[1]
            return (j == i + 1) and (a[i] == b[j]) and (a[j] == b[i])
        return False
    # Insertion or deletion of exactly 1 character
    shorter, longer = (a, b) if la < lb else (b, a)
    si = 0
    li = 0
    skipped = False
    while si < len(shorter) and li < len(longer):
        if shorter[si] == longer[li]:
            si += 1
            li += 1
        else:
            if skipped:
                return False
            skipped = True
            li += 1
    return True


def normalize_distillation_alias_norm(raw_alias: str) -> str:
    """Returns canonical single-space lowercase alias key for K>=3 grouping & gate checks."""
    clean = _require_single_line_str(
        raw_alias,
        field_name="raw_alias",
        min_len=DISTILLATION_MIN_ALIAS_CHARS,
        max_len=DISTILLATION_MAX_ALIAS_CHARS,
    )
    collapsed = " ".join(clean.strip().split()).lower()
    if len(collapsed) < DISTILLATION_MIN_ALIAS_CHARS:
        raise SupplyDistillationContractError("NORMALIZED_ALIAS_BELOW_MIN_LENGTH")
    return collapsed


def format_universal_synonym_alias_token(raw_alias: str) -> str:
    """Formats normalized alias into canonical uppercase physics_and_lexicon.json alias_token."""
    return normalize_distillation_alias_norm(raw_alias).upper()


def normalize_distillation_namespace(raw_namespace: str) -> CanonicalLexiconNamespace | None:
    """Maps raw/legacy PG16 namespace onto closed 3-member allowlist {MATERIAL, FLUID, CAPABILITY}."""
    if type(raw_namespace) is not str or not raw_namespace.strip():
        return None
    key = raw_namespace.strip().upper()
    if key in DISTILLATION_FORBIDDEN_NAMESPACE_LABELS:
        return None
    canonical = LEGACY_PG_NAMESPACE_TO_CANONICAL.get(key)
    if canonical is None or canonical not in DISTILLATION_ELIGIBLE_NAMESPACES:
        return None
    return canonical


def clamp_distillation_fidelity_bps(raw_fidelity_bps: int) -> tuple[int, str]:
    """Clamps integer bps strictly into [5000..9600] -> exact Decimal('0.5000')..Decimal('0.9600')."""
    bps = _require_strict_int(
        raw_fidelity_bps,
        field_name="raw_fidelity_bps",
        min_value=0,
        max_value=10_000,
    )
    clamped = max(DISTILLATION_MIN_FIDELITY_BPS, min(DISTILLATION_MAX_FIDELITY_BPS, bps))
    dec = (Decimal(clamped) / Decimal(10_000)).quantize(Decimal("0.0001"))
    return clamped, f"{dec:.4f}"


def bump_stratum_beta_pack_semver(
    base_semver: str,
    bump_kind: DistillationPrBundleBumpKind,
) -> str:
    """Computes strictly monotonic minor or patch semver bump (never overwrites published semver)."""
    major, minor, patch = _parse_semver_tuple(base_semver, field_name="base_semver")
    if type(bump_kind) is str:
        try:
            kind = DistillationPrBundleBumpKind(bump_kind)
        except ValueError as exc:
            raise SupplyDistillationContractError(f"INVALID_BUMP_KIND:{bump_kind!r}") from exc
    elif isinstance(bump_kind, DistillationPrBundleBumpKind) and bump_kind in _ALL_DISTILLATION_BUMP_KINDS:
        kind = bump_kind
    else:
        raise SupplyDistillationContractError(f"INVALID_BUMP_KIND_TYPE:{type(bump_kind).__name__}")
    if kind is DistillationPrBundleBumpKind.MINOR:
        return f"{major}.{minor + 1}.0"
    if kind is DistillationPrBundleBumpKind.PATCH:
        return f"{major}.{minor}.{patch + 1}"
    raise SupplyDistillationContractError(f"UNHANDLED_BUMP_KIND:{kind!r}")


def assert_valid_minor_or_patch_semver_bump(
    base_semver: str,
    next_semver: str,
) -> DistillationPrBundleBumpKind:
    """Fails closed unless next_semver is strictly a +1 minor or +1 patch bump over base_semver."""
    b_maj, b_min, b_pat = _parse_semver_tuple(base_semver, field_name="base_pack_semver")
    n_maj, n_min, n_pat = _parse_semver_tuple(next_semver, field_name="next_pack_semver")
    if (n_maj, n_min, n_pat) == (b_maj, b_min + 1, 0):
        return DistillationPrBundleBumpKind.MINOR
    if (n_maj, n_min, n_pat) == (b_maj, b_min, b_pat + 1):
        return DistillationPrBundleBumpKind.PATCH
    raise SupplyDistillationContractError(
        f"ILLEGAL_SEMVER_BUMP:base={base_semver}:next={next_semver}:expected_minor_or_patch_plus_1"
    )


def _matches_denylist_with_bounded_fuzzy(
    candidate_lower: str,
    candidate_tokens: tuple[str, ...],
    denylist: tuple[str, ...],
    *,
    allow_fuzzy_ge_6: bool,
) -> str | None:
    """Exact token-boundary, separator-normalized & 1..3-token collapsed fuzzy DL<=1 (len>=6) check (SP-36)."""
    candidate_space_norm = " ".join(candidate_tokens)
    joined_spans_list: list[str] = []
    n_tok = len(candidate_tokens)
    for k in (1, 2, 3):
        for i in range(0, max(0, n_tok - k + 1)):
            joined_spans_list.append("".join(candidate_tokens[i : i + k]))
    candidate_joined_spans = tuple(joined_spans_list)

    for raw_entry in denylist:
        entry_clean = " ".join(raw_entry.strip().lower().split())
        if len(entry_clean) < 2:
            continue
        boundary_re = re.compile(
            rf"(?<![a-z0-9]){re.escape(entry_clean)}(?![a-z0-9])",
            re.ASCII,
        )
        if boundary_re.search(candidate_lower):
            return entry_clean
        entry_subtokens = tuple(_DISTILL_ALNUM_TOKEN_RE.findall(entry_clean))
        entry_space_norm = " ".join(entry_subtokens)
        if len(entry_space_norm) >= 2 and entry_space_norm != entry_clean:
            norm_re = re.compile(
                rf"(?<![a-z0-9]){re.escape(entry_space_norm)}(?![a-z0-9])",
                re.ASCII,
            )
            if norm_re.search(candidate_space_norm):
                return entry_space_norm
        entry_collapsed = "".join(entry_subtokens)
        if len(entry_collapsed) >= 4:
            for span in candidate_joined_spans:
                if span == entry_collapsed:
                    return entry_collapsed
        if allow_fuzzy_ge_6:
            # Check full phrase fuzzy match if both >= 6 chars
            if (
                len(entry_clean) >= DISTILLATION_FUZZY_MIN_TOKEN_LEN
                and len(candidate_lower) >= DISTILLATION_FUZZY_MIN_TOKEN_LEN
                and is_distillation_damerau_levenshtein_le_1(candidate_lower, entry_clean)
            ):
                return entry_clean
            # Check delimiter-collapsed fuzzy match against 1..3-token contiguous joins
            if len(entry_collapsed) >= DISTILLATION_FUZZY_MIN_TOKEN_LEN:
                for span in candidate_joined_spans:
                    if len(span) < DISTILLATION_FUZZY_MIN_TOKEN_LEN:
                        continue
                    if is_distillation_damerau_levenshtein_le_1(span, entry_collapsed):
                        return entry_collapsed
            # Check token-level fuzzy match against every >= 6-char sub-token
            for etok in entry_subtokens:
                if len(etok) < DISTILLATION_FUZZY_MIN_TOKEN_LEN:
                    continue
                for ctok in candidate_tokens:
                    if len(ctok) < DISTILLATION_FUZZY_MIN_TOKEN_LEN:
                        continue
                    if is_distillation_damerau_levenshtein_le_1(ctok, etok):
                        return etok
    return None


# ---------------------------------------------------------------------------
# 6. Deeply Immutable Frozen Contracts (0 Any, 0 Float, 0 Mutable Fields)
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class DistillationScrubberContext:
    """Frozen denylists & target signed Stratum-beta concept anchors for 6-layer scrubbing."""

    tenant_slugs_and_names: tuple[str, ...]
    hb07_instance_pack_tokens: tuple[str, ...]
    brand_watermark_stop_phrases: tuple[str, ...]
    oem_family_codes_and_prefixes: tuple[str, ...]
    partner_codes_and_aliases: tuple[str, ...]
    target_pack_known_concepts_by_namespace: tuple[
        tuple[CanonicalLexiconNamespace, tuple[str, ...]],
        ...,
    ]
    extra_stopword_denyset: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        _require_str_tuple(self.tenant_slugs_and_names, field_name="tenant_slugs_and_names", max_items=50_000)
        _require_str_tuple(self.hb07_instance_pack_tokens, field_name="hb07_instance_pack_tokens", max_items=50_000)
        _require_str_tuple(self.brand_watermark_stop_phrases, field_name="brand_watermark_stop_phrases", max_items=50_000)
        _require_str_tuple(self.oem_family_codes_and_prefixes, field_name="oem_family_codes_and_prefixes", max_items=50_000)
        _require_str_tuple(self.partner_codes_and_aliases, field_name="partner_codes_and_aliases", max_items=50_000)
        _require_str_tuple(self.extra_stopword_denyset, field_name="extra_stopword_denyset", max_items=10_000)
        if type(self.target_pack_known_concepts_by_namespace) is not tuple:
            raise SupplyDistillationContractError(
                "IMMUTABLE_TUPLE_REQUIRED:target_pack_known_concepts_by_namespace"
            )
        seen_ns: set[CanonicalLexiconNamespace] = set()
        for idx, pair in enumerate(self.target_pack_known_concepts_by_namespace):
            if type(pair) is not tuple or len(pair) != 2:
                raise SupplyDistillationContractError(
                    f"INVALID_CONCEPT_MAP_PAIR:target_pack_known_concepts_by_namespace[{idx}]"
                )
            ns, concepts = pair
            if not isinstance(ns, CanonicalLexiconNamespace) or ns not in DISTILLATION_ELIGIBLE_NAMESPACES:
                raise SupplyDistillationContractError(
                    f"FORBIDDEN_CONCEPT_ANCHOR_NAMESPACE:{ns!r}"
                )
            if ns in seen_ns:
                raise SupplyDistillationContractError(
                    f"DUPLICATE_CONCEPT_ANCHOR_NAMESPACE:{ns.value}"
                )
            seen_ns.add(ns)
            if type(concepts) is not tuple:
                raise SupplyDistillationContractError(
                    f"IMMUTABLE_TUPLE_REQUIRED:concepts[{ns.value}]"
                )
            for cidx, cid in enumerate(concepts):
                _require_pattern_str(
                    cid,
                    field_name=f"concepts[{ns.value}][{cidx}]",
                    pattern=_DISTILL_CONCEPT_ID_RE,
                )

    def known_concepts_for(self, namespace: CanonicalLexiconNamespace) -> frozenset[str]:
        for ns, concepts in self.target_pack_known_concepts_by_namespace:
            if ns is namespace:
                return frozenset(concepts)
        return frozenset()


@dataclass(frozen=True, slots=True)
class DistillationScrubberVerdict:
    """Deterministic result of running all 6 zero-leakage scrubber layers."""

    normalized_alias: str
    passed_all_six_layers: bool
    triggered_layers: tuple[DistillationScrubberFilterLayer, ...]
    reason_codes: tuple[str, ...]
    clamped_fidelity_bps: int | None
    clamped_fidelity_decimal_str: str | None

    def __post_init__(self) -> None:
        norm = _require_trimmed_single_line_str(
            self.normalized_alias,
            field_name="normalized_alias",
            min_len=DISTILLATION_MIN_ALIAS_CHARS,
            max_len=DISTILLATION_MAX_ALIAS_CHARS,
        )
        if norm != normalize_distillation_alias_norm(norm):
            raise SupplyDistillationContractError("NON_CANONICAL_NORMALIZED_ALIAS")
        passed = _require_strict_bool(self.passed_all_six_layers, field_name="passed_all_six_layers")
        if type(self.triggered_layers) is not tuple:
            raise SupplyDistillationContractError("IMMUTABLE_TUPLE_REQUIRED:triggered_layers")
        seen_layers: set[DistillationScrubberFilterLayer] = set()
        for idx, layer in enumerate(self.triggered_layers):
            if not (
                isinstance(layer, DistillationScrubberFilterLayer)
                and layer in _ALL_DISTILLATION_SCRUBBER_LAYERS
            ):
                raise SupplyDistillationContractError(f"INVALID_SCRUBBER_LAYER:triggered_layers[{idx}]")
            if layer in seen_layers:
                raise SupplyDistillationContractError(
                    f"DUPLICATE_TRIGGERED_SCRUBBER_LAYER:{layer.value}"
                )
            seen_layers.add(layer)
        _require_str_tuple(self.reason_codes, field_name="reason_codes", max_items=64)
        if passed:
            if self.triggered_layers or self.reason_codes:
                raise SupplyDistillationContractError("PASSED_SCRUBBER_CANNOT_CARRY_TRIGGERS_OR_REASONS")
            if self.clamped_fidelity_bps is None or self.clamped_fidelity_decimal_str is None:
                raise SupplyDistillationContractError("PASSED_SCRUBBER_REQUIRES_CLAMPED_FIDELITY")
            bps = _require_strict_int(
                self.clamped_fidelity_bps,
                field_name="clamped_fidelity_bps",
                min_value=DISTILLATION_MIN_FIDELITY_BPS,
                max_value=DISTILLATION_MAX_FIDELITY_BPS,
            )
            _, expected_str = clamp_distillation_fidelity_bps(bps)
            if self.clamped_fidelity_decimal_str != expected_str:
                raise SupplyDistillationContractError("CLAMPED_FIDELITY_DECIMAL_MISMATCH")
        else:
            if not self.triggered_layers or not self.reason_codes:
                raise SupplyDistillationContractError("FAILED_SCRUBBER_REQUIRES_TRIGGERED_LAYER_AND_REASON")
            if self.clamped_fidelity_bps is not None or self.clamped_fidelity_decimal_str is not None:
                raise SupplyDistillationContractError("FAILED_SCRUBBER_MUST_NULL_CLAMPED_FIDELITY")


@dataclass(frozen=True, slots=True)
class K3AnonymizedTenantCorroboration:
    """Single anonymized tenant export corroboration (Option A — 0 raw tenant IDs/names)."""

    salted_tenant_digest_sha256: str
    salted_org_root_digest_sha256: str
    salted_notary_key_root_sha256: str
    tenant_is_active: bool
    tenant_sealed_epoch_count: int
    allow_anonymized_k3_distillation: bool
    raw_namespace_label: str
    raw_alias_token: str
    canonical_concept_id: str
    proposed_fidelity_bps: int
    ratified_at_utc: str
    origin_table: SupplyDistillationOriginTable
    promotion_scope: OverridePromotionScope = OverridePromotionScope.GLOBAL_TENANT_CATALOG
    is_nda_partner: bool = True  # Fail-closed default whenever absent!
    synthetic_self_generated: bool = False
    is_single_quote_override: bool = False
    source_provenance_uri: str | None = None

    def __post_init__(self) -> None:
        _require_pattern_str(
            self.salted_tenant_digest_sha256,
            field_name="salted_tenant_digest_sha256",
            pattern=_DISTILL_HEX64_RE,
        )
        _require_pattern_str(
            self.salted_org_root_digest_sha256,
            field_name="salted_org_root_digest_sha256",
            pattern=_DISTILL_HEX64_RE,
        )
        _require_pattern_str(
            self.salted_notary_key_root_sha256,
            field_name="salted_notary_key_root_sha256",
            pattern=_DISTILL_HEX64_RE,
        )
        _require_strict_bool(self.tenant_is_active, field_name="tenant_is_active")
        _require_strict_int(
            self.tenant_sealed_epoch_count,
            field_name="tenant_sealed_epoch_count",
            min_value=0,
            max_value=DISTILLATION_PG_BIGINT_MAX,
        )
        _require_strict_bool(
            self.allow_anonymized_k3_distillation,
            field_name="allow_anonymized_k3_distillation",
        )
        _require_strict_bool(self.is_nda_partner, field_name="is_nda_partner")
        _require_strict_bool(self.synthetic_self_generated, field_name="synthetic_self_generated")
        _require_strict_bool(self.is_single_quote_override, field_name="is_single_quote_override")
        _require_single_line_str(
            self.raw_namespace_label,
            field_name="raw_namespace_label",
            min_len=2,
            max_len=64,
        )
        _require_single_line_str(
            self.raw_alias_token,
            field_name="raw_alias_token",
            min_len=DISTILLATION_MIN_ALIAS_CHARS,
            max_len=DISTILLATION_MAX_ALIAS_CHARS,
        )
        _require_pattern_str(
            self.canonical_concept_id,
            field_name="canonical_concept_id",
            pattern=_DISTILL_CONCEPT_ID_RE,
        )
        _require_strict_int(
            self.proposed_fidelity_bps,
            field_name="proposed_fidelity_bps",
            min_value=0,
            max_value=10_000,
        )
        _parse_iso_utc_strict(self.ratified_at_utc, field_name="ratified_at_utc")
        if type(self.origin_table) is str:
            try:
                coerced_origin = SupplyDistillationOriginTable(self.origin_table)
            except ValueError as exc:
                raise SupplyDistillationContractError(
                    f"INVALID_ORIGIN_TABLE_ENUM:{self.origin_table!r}"
                ) from exc
            object.__setattr__(self, "origin_table", coerced_origin)
        elif not (
            isinstance(self.origin_table, SupplyDistillationOriginTable)
            and self.origin_table in _ALL_DISTILLATION_ORIGIN_TABLES
        ):
            raise SupplyDistillationContractError("INVALID_ORIGIN_TABLE_ENUM")
        if type(self.promotion_scope) is str:
            try:
                coerced_scope = OverridePromotionScope(self.promotion_scope)
            except ValueError as exc:
                raise SupplyDistillationContractError(
                    f"INVALID_PROMOTION_SCOPE_ENUM:{self.promotion_scope!r}"
                ) from exc
            object.__setattr__(self, "promotion_scope", coerced_scope)
        elif not (
            isinstance(self.promotion_scope, OverridePromotionScope)
            and self.promotion_scope in _ALL_OVERRIDE_PROMOTION_SCOPES
        ):
            raise SupplyDistillationContractError("INVALID_PROMOTION_SCOPE_ENUM")
        if self.source_provenance_uri is not None:
            _require_single_line_str(
                self.source_provenance_uri,
                field_name="source_provenance_uri",
                min_len=1,
                max_len=254,
            )


@dataclass(frozen=True, slots=True)
class K3SybilIndependenceSummary:
    """Quadruple anti-Sybil independence summary (1:1 bijection with Draft 2020-12 Schema & Option B SQL)."""

    vertical_slug: str
    canonical_namespace: CanonicalLexiconNamespace
    normalized_alias: str
    canonical_concept_id: str
    distinct_tenant_count: int
    distinct_org_root_count: int
    distinct_notary_key_root_count: int
    temporal_span_days: int
    quadruple_gate_passed: bool
    short_window_burst_held: bool

    def __post_init__(self) -> None:
        _require_pattern_str(
            self.vertical_slug,
            field_name="vertical_slug",
            pattern=_DISTILL_VERTICAL_SLUG_RE,
        )
        if type(self.canonical_namespace) is str:
            try:
                ns = CanonicalLexiconNamespace(self.canonical_namespace)
            except ValueError as exc:
                raise SupplyDistillationContractError(
                    f"INVALID_CANONICAL_NAMESPACE:{self.canonical_namespace!r}"
                ) from exc
            object.__setattr__(self, "canonical_namespace", ns)
        elif not isinstance(self.canonical_namespace, CanonicalLexiconNamespace):
            raise SupplyDistillationContractError("INVALID_CANONICAL_NAMESPACE_TYPE")
        if not (
            isinstance(self.canonical_namespace, CanonicalLexiconNamespace)
            and self.canonical_namespace in DISTILLATION_ELIGIBLE_NAMESPACES
        ):
            raise SupplyDistillationContractError(
                f"FORBIDDEN_DISTILLATION_NAMESPACE:{self.canonical_namespace!r}"
            )
        norm_alias = _require_trimmed_single_line_str(
            self.normalized_alias,
            field_name="normalized_alias",
            min_len=DISTILLATION_MIN_ALIAS_CHARS,
            max_len=DISTILLATION_MAX_ALIAS_CHARS,
        )
        if not _DISTILL_ASCII_NORM_ALIAS_RE.fullmatch(norm_alias) or norm_alias != normalize_distillation_alias_norm(norm_alias):
            raise SupplyDistillationContractError(
                f"NON_CANONICAL_NORMALIZED_ALIAS:{self.normalized_alias!r}"
            )
        _require_pattern_str(
            self.canonical_concept_id,
            field_name="canonical_concept_id",
            pattern=_DISTILL_CONCEPT_ID_RE,
        )
        t_cnt = _require_strict_int(
            self.distinct_tenant_count,
            field_name="distinct_tenant_count",
            min_value=0,
            max_value=DISTILLATION_PG_BIGINT_MAX,
        )
        o_cnt = _require_strict_int(
            self.distinct_org_root_count,
            field_name="distinct_org_root_count",
            min_value=0,
            max_value=DISTILLATION_PG_BIGINT_MAX,
        )
        k_cnt = _require_strict_int(
            self.distinct_notary_key_root_count,
            field_name="distinct_notary_key_root_count",
            min_value=0,
            max_value=DISTILLATION_PG_BIGINT_MAX,
        )
        span = _require_strict_int(
            self.temporal_span_days,
            field_name="temporal_span_days",
            min_value=0,
            max_value=DISTILLATION_MAX_TEMPORAL_SPAN_DAYS,
        )
        if o_cnt > t_cnt:
            raise SupplyDistillationContractError(
                f"ORG_ROOT_COUNT_EXCEEDS_TENANT_COUNT:{o_cnt}>{t_cnt}"
            )
        if k_cnt > t_cnt:
            raise SupplyDistillationContractError(
                f"NOTARY_KEY_ROOT_COUNT_EXCEEDS_TENANT_COUNT:{k_cnt}>{t_cnt}"
            )
        q_passed = _require_strict_bool(self.quadruple_gate_passed, field_name="quadruple_gate_passed")
        burst_held = _require_strict_bool(self.short_window_burst_held, field_name="short_window_burst_held")

        triple_k3 = (
            t_cnt >= DISTILLATION_MIN_DISTINCT_TENANTS
            and o_cnt >= DISTILLATION_MIN_DISTINCT_ORG_ROOTS
            and k_cnt >= DISTILLATION_MIN_DISTINCT_NOTARY_KEY_ROOTS
        )
        expected_passed = triple_k3 and (span >= DISTILLATION_MIN_TEMPORAL_SPAN_DAYS)
        expected_burst = triple_k3 and (span < DISTILLATION_MIN_TEMPORAL_SPAN_DAYS)
        if q_passed != expected_passed:
            raise SupplyDistillationContractError(
                f"QUADRUPLE_GATE_BICONDITIONAL_MISMATCH:expected={expected_passed}:got={q_passed}"
            )
        if burst_held != expected_burst:
            raise SupplyDistillationContractError(
                f"SHORT_WINDOW_BURST_BICONDITIONAL_MISMATCH:expected={expected_burst}:got={burst_held}"
            )


@dataclass(frozen=True, slots=True)
class StratumBetaDistillationDecision:
    """Auditable Phase 7C decision uniting live K>=3 predicate, Sybil gate & 6-layer scrubber."""

    vertical_slug: str
    raw_namespace_label: str
    canonical_namespace: CanonicalLexiconNamespace | None
    normalized_alias: str
    canonical_concept_id: str
    disposition: StratumBetaDistillationDisposition
    base_federation_verdict: PartnerLexicalAliasFederationVerdict | None
    sybil_summary: K3SybilIndependenceSummary | None
    scrubber_verdict: DistillationScrubberVerdict | None
    promoted_fidelity_bps: int | None
    promoted_fidelity_alpha_str: str | None
    rejection_reason_codes: tuple[str, ...]

    def __post_init__(self) -> None:
        _require_pattern_str(
            self.vertical_slug,
            field_name="vertical_slug",
            pattern=_DISTILL_VERTICAL_SLUG_RE,
        )
        _require_single_line_str(self.raw_namespace_label, field_name="raw_namespace_label", min_len=1, max_len=64)
        _require_single_line_str(
            self.normalized_alias,
            field_name="normalized_alias",
            min_len=1,
            max_len=DISTILLATION_MAX_ALIAS_CHARS,
        )
        _require_single_line_str(
            self.canonical_concept_id,
            field_name="canonical_concept_id",
            min_len=1,
            max_len=DISTILLATION_MAX_CONCEPT_ID_CHARS,
        )
        if self.canonical_namespace is not None and not (
            isinstance(self.canonical_namespace, CanonicalLexiconNamespace)
            and self.canonical_namespace in DISTILLATION_ELIGIBLE_NAMESPACES
        ):
            raise SupplyDistillationContractError(
                f"INVALID_DECISION_CANONICAL_NAMESPACE:{self.canonical_namespace!r}"
            )
        if not (
            isinstance(self.disposition, StratumBetaDistillationDisposition)
            and self.disposition in _ALL_DISTILLATION_DISPOSITIONS
        ):
            raise SupplyDistillationContractError("INVALID_DISTILLATION_DISPOSITION")
        if self.base_federation_verdict is not None and not isinstance(
            self.base_federation_verdict, PartnerLexicalAliasFederationVerdict
        ):
            raise SupplyDistillationContractError("INVALID_BASE_FEDERATION_VERDICT_TYPE")
        if self.sybil_summary is not None and not isinstance(
            self.sybil_summary, K3SybilIndependenceSummary
        ):
            raise SupplyDistillationContractError("INVALID_SYBIL_SUMMARY_TYPE")
        if self.scrubber_verdict is not None and not isinstance(
            self.scrubber_verdict, DistillationScrubberVerdict
        ):
            raise SupplyDistillationContractError("INVALID_SCRUBBER_VERDICT_TYPE")
        _require_str_tuple(self.rejection_reason_codes, field_name="rejection_reason_codes", max_items=64)
        if self.disposition is StratumBetaDistillationDisposition.PROMOTE_TO_STRATUM_BETA_PR_BUNDLE:
            if self.canonical_namespace not in DISTILLATION_ELIGIBLE_NAMESPACES:
                raise SupplyDistillationContractError("PROMOTION_REQUIRES_ELIGIBLE_NAMESPACE")
            if (
                self.base_federation_verdict is None
                or not self.base_federation_verdict.eligible_for_shared_normative_pack
            ):
                raise SupplyDistillationContractError("PROMOTION_REQUIRES_BASE_FEDERATION_PASS")
            if self.sybil_summary is None or not self.sybil_summary.quadruple_gate_passed:
                raise SupplyDistillationContractError("PROMOTION_REQUIRES_QUADRUPLE_SYBIL_PASS")
            if self.scrubber_verdict is None or not self.scrubber_verdict.passed_all_six_layers:
                raise SupplyDistillationContractError("PROMOTION_REQUIRES_SIX_LAYER_SCRUBBER_PASS")
            if self.promoted_fidelity_bps is None or self.promoted_fidelity_alpha_str is None:
                raise SupplyDistillationContractError("PROMOTION_REQUIRES_CLAMPED_FIDELITY")
            bps = _require_strict_int(
                self.promoted_fidelity_bps,
                field_name="promoted_fidelity_bps",
                min_value=DISTILLATION_MIN_FIDELITY_BPS,
                max_value=DISTILLATION_MAX_FIDELITY_BPS,
            )
            _, expected_alpha = clamp_distillation_fidelity_bps(bps)
            if self.promoted_fidelity_alpha_str != expected_alpha:
                raise SupplyDistillationContractError("PROMOTED_FIDELITY_ALPHA_MISMATCH")
            if self.rejection_reason_codes:
                raise SupplyDistillationContractError("PROMOTION_CANNOT_CARRY_REJECTION_REASONS")
        else:
            if self.promoted_fidelity_bps is not None or self.promoted_fidelity_alpha_str is not None:
                raise SupplyDistillationContractError("NON_PROMOTED_DECISION_MUST_NULL_FIDELITY")
            if not self.rejection_reason_codes:
                raise SupplyDistillationContractError("NON_PROMOTED_DECISION_REQUIRES_REASON_CODE")


@dataclass(frozen=True, slots=True)
class DistillationPrBundleSynonymEntry:
    """Single universal_synonyms[] entry emitted into physics_and_lexicon.json (1:1 Schema bijection)."""

    alias_token: str
    canonical_concept_id: str
    namespace: CanonicalLexiconNamespace
    scope: str
    fidelity_bps: int
    fidelity_alpha: str
    distinct_tenant_count: int
    distinct_org_root_count: int
    distinct_notary_key_root_count: int
    temporal_span_days: int

    def __post_init__(self) -> None:
        _require_trimmed_single_line_str(
            self.alias_token,
            field_name="alias_token",
            min_len=DISTILLATION_MIN_ALIAS_CHARS,
            max_len=DISTILLATION_MAX_ALIAS_CHARS,
        )
        _require_pattern_str(
            self.canonical_concept_id,
            field_name="canonical_concept_id",
            pattern=_DISTILL_CONCEPT_ID_RE,
        )
        if type(self.namespace) is str:
            try:
                ns = CanonicalLexiconNamespace(self.namespace)
            except ValueError as exc:
                raise SupplyDistillationContractError(f"INVALID_ENTRY_NAMESPACE:{self.namespace!r}") from exc
            object.__setattr__(self, "namespace", ns)
        elif not isinstance(self.namespace, CanonicalLexiconNamespace):
            raise SupplyDistillationContractError("INVALID_ENTRY_NAMESPACE_TYPE")
        if not (
            isinstance(self.namespace, CanonicalLexiconNamespace)
            and self.namespace in DISTILLATION_ELIGIBLE_NAMESPACES
        ):
            raise SupplyDistillationContractError(
                f"FORBIDDEN_PR_ENTRY_NAMESPACE:{self.namespace!r}"
            )
        _require_pattern_str(self.scope, field_name="scope", pattern=_DISTILL_SCOPE_RE)
        bps = _require_strict_int(
            self.fidelity_bps,
            field_name="fidelity_bps",
            min_value=DISTILLATION_MIN_FIDELITY_BPS,
            max_value=DISTILLATION_MAX_FIDELITY_BPS,
        )
        _require_pattern_str(
            self.fidelity_alpha,
            field_name="fidelity_alpha",
            pattern=_DISTILL_FIDELITY_ALPHA_RE,
        )
        _, expected_alpha = clamp_distillation_fidelity_bps(bps)
        if self.fidelity_alpha != expected_alpha:
            raise SupplyDistillationContractError(
                f"FIDELITY_ALPHA_BPS_MISMATCH:bps={bps}:alpha={self.fidelity_alpha!r}:expected={expected_alpha!r}"
            )
        t_cnt = _require_strict_int(
            self.distinct_tenant_count,
            field_name="distinct_tenant_count",
            min_value=DISTILLATION_MIN_DISTINCT_TENANTS,
            max_value=DISTILLATION_PG_BIGINT_MAX,
        )
        o_cnt = _require_strict_int(
            self.distinct_org_root_count,
            field_name="distinct_org_root_count",
            min_value=DISTILLATION_MIN_DISTINCT_ORG_ROOTS,
            max_value=DISTILLATION_PG_BIGINT_MAX,
        )
        k_cnt = _require_strict_int(
            self.distinct_notary_key_root_count,
            field_name="distinct_notary_key_root_count",
            min_value=DISTILLATION_MIN_DISTINCT_NOTARY_KEY_ROOTS,
            max_value=DISTILLATION_PG_BIGINT_MAX,
        )
        if o_cnt > t_cnt or k_cnt > t_cnt:
            raise SupplyDistillationContractError("ENTRY_ROOT_COUNT_EXCEEDS_TENANT_COUNT")
        _require_strict_int(
            self.temporal_span_days,
            field_name="temporal_span_days",
            min_value=DISTILLATION_MIN_TEMPORAL_SPAN_DAYS,
            max_value=DISTILLATION_MAX_TEMPORAL_SPAN_DAYS,
        )

    def to_physics_pack_synonym_dict(self) -> dict[str, JsonValue]:
        """Projects strictly onto the 5-key physics_and_lexicon.json universal_synonyms schema (0 tenant metadata)."""
        return {
            "alias_token": self.alias_token,
            "canonical_concept_id": self.canonical_concept_id,
            "fidelity_alpha": self.fidelity_alpha,
            "namespace": self.namespace.value,
            "scope": self.scope,
        }


@dataclass(frozen=True, slots=True)
class DualHumanPlatformRatificationReceipt:
    """Two-human platform-owner release receipt binding PR bundle + chiral STRATUM_BETA_PACK_SIGNING Ed25519."""

    ratification_receipt_id: str
    vertical_slug: str
    base_pack_semver: str
    next_pack_semver: str
    candidate_bundle_sha256: str
    platform_proposer_oid: str
    platform_countersigner_oid: str
    proposer_auth_age_seconds: int
    countersigner_auth_age_seconds: int
    signer_key_id: str
    signer_key_role_scope: str
    pack_jcs_sha256: str
    ed25519_sig_hex: str
    ratified_at_utc: str

    def __post_init__(self) -> None:
        _require_uuid_str(self.ratification_receipt_id, field_name="ratification_receipt_id")
        _require_pattern_str(
            self.vertical_slug,
            field_name="vertical_slug",
            pattern=_DISTILL_VERTICAL_SLUG_RE,
        )
        assert_valid_minor_or_patch_semver_bump(self.base_pack_semver, self.next_pack_semver)
        _require_pattern_str(
            self.candidate_bundle_sha256,
            field_name="candidate_bundle_sha256",
            pattern=_DISTILL_HEX64_RE,
        )
        prop_oid = _require_uuid_str(self.platform_proposer_oid, field_name="platform_proposer_oid")
        cs_oid = _require_uuid_str(self.platform_countersigner_oid, field_name="platform_countersigner_oid")
        if prop_oid.strip().lower() == cs_oid.strip().lower():
            raise SupplyDistillationAirlockError(
                "DUAL_HUMAN_PLATFORM_RATIFICATION_REQUIRES_DISTINCT_OIDS"
            )
        _require_strict_int(
            self.proposer_auth_age_seconds,
            field_name="proposer_auth_age_seconds",
            min_value=0,
            max_value=DISTILLATION_MAX_RATIFICATION_AUTH_AGE_SECONDS,
        )
        _require_strict_int(
            self.countersigner_auth_age_seconds,
            field_name="countersigner_auth_age_seconds",
            min_value=0,
            max_value=DISTILLATION_MAX_RATIFICATION_AUTH_AGE_SECONDS,
        )
        _require_trimmed_single_line_str(self.signer_key_id, field_name="signer_key_id", min_len=4, max_len=128)
        if self.signer_key_role_scope != STRATUM_BETA_SIGNING_KEY_ROLE_SCOPE:
            raise SupplyDistillationAirlockError(
                f"CHIRAL_SIGNER_KEY_SCOPE_FORBIDDEN:expected={STRATUM_BETA_SIGNING_KEY_ROLE_SCOPE}:got={self.signer_key_role_scope!r}"
            )
        _require_pattern_str(self.pack_jcs_sha256, field_name="pack_jcs_sha256", pattern=_DISTILL_HEX64_RE)
        sig = _require_pattern_str(
            self.ed25519_sig_hex,
            field_name="ed25519_sig_hex",
            pattern=_DISTILL_HEX128_RE,
        )
        if sig[:64] == sig[64:]:
            raise SupplyDistillationAirlockError("DOUBLED_SHA256_SIGNATURE_SUBSTITUTE_FORBIDDEN")
        _parse_iso_utc_strict(self.ratified_at_utc, field_name="ratified_at_utc")


@dataclass(frozen=True, slots=True)
class DistillationPrBundleManifest:
    """Deterministic RFC-8785 JCS PR bundle emitted by offline tools/normative_packs CLI."""

    schema_version: str
    domain_sep: str
    source_mode: SupplyDistillationSourceMode
    vertical_slug: str
    base_pack_semver: str
    next_pack_semver: str
    bump_kind: DistillationPrBundleBumpKind
    base_physics_dataset_sha256: str
    next_physics_dataset_sha256: str
    promoted_entries: tuple[DistillationPrBundleSynonymEntry, ...]
    held_short_window_count: int
    quarantined_or_rejected_count: int
    wall5_zero_holdout_bytes_verified: bool
    hb06_hb07_purity_verified: bool
    candidate_bundle_sha256: str
    ratification_receipt: DualHumanPlatformRatificationReceipt | None = None

    def __post_init__(self) -> None:
        if self.schema_version != STRATUM_BETA_PACK_SCHEMA_VERSION_V2:
            raise SupplyDistillationContractError(
                f"EXPECTED_STRATUM_BETA_V2_SCHEMA:got={self.schema_version!r}"
            )
        if self.domain_sep != DISTILLATION_PR_BUNDLE_DOMAIN_SEP_V1:
            raise SupplyDistillationContractError(
                f"INVALID_PR_BUNDLE_DOMAIN_SEP:got={self.domain_sep!r}"
            )
        if not (
            isinstance(self.source_mode, SupplyDistillationSourceMode)
            and self.source_mode in _ALL_DISTILLATION_SOURCE_MODES
        ):
            raise SupplyDistillationContractError("INVALID_SOURCE_MODE")
        _require_pattern_str(
            self.vertical_slug,
            field_name="vertical_slug",
            pattern=_DISTILL_VERTICAL_SLUG_RE,
        )
        inferred_bump = assert_valid_minor_or_patch_semver_bump(
            self.base_pack_semver,
            self.next_pack_semver,
        )
        if not (
            isinstance(self.bump_kind, DistillationPrBundleBumpKind)
            and self.bump_kind in _ALL_DISTILLATION_BUMP_KINDS
            and self.bump_kind is inferred_bump
        ):
            raise SupplyDistillationContractError(
                f"BUMP_KIND_MISMATCH:declared={self.bump_kind!r}:inferred={inferred_bump.value}"
            )
        _require_pattern_str(
            self.base_physics_dataset_sha256,
            field_name="base_physics_dataset_sha256",
            pattern=_DISTILL_HEX64_RE,
        )
        _require_pattern_str(
            self.next_physics_dataset_sha256,
            field_name="next_physics_dataset_sha256",
            pattern=_DISTILL_HEX64_RE,
        )
        if self.base_physics_dataset_sha256 == self.next_physics_dataset_sha256:
            raise SupplyDistillationContractError("NOOP_PHYSICS_DATASET_SHA256_UNCHANGED")
        if type(self.promoted_entries) is not tuple:
            raise SupplyDistillationContractError("IMMUTABLE_TUPLE_REQUIRED:promoted_entries")
        if not (1 <= len(self.promoted_entries) <= DISTILLATION_MAX_ENTRIES_PER_PR_BUNDLE):
            raise SupplyDistillationContractError(
                f"PROMOTED_ENTRIES_COUNT_OUT_OF_RANGE:{len(self.promoted_entries)}"
            )
        sort_keys: list[tuple[str, str, str]] = []
        seen_keys: set[tuple[str, str, str]] = set()
        for idx, entry in enumerate(self.promoted_entries):
            if not isinstance(entry, DistillationPrBundleSynonymEntry):
                raise SupplyDistillationContractError(f"INVALID_PR_ENTRY_TYPE:promoted_entries[{idx}]")
            k = (entry.namespace.value, entry.alias_token, entry.canonical_concept_id)
            if k in seen_keys:
                raise SupplyDistillationContractError(f"DUPLICATE_PR_BUNDLE_ENTRY:{k!r}")
            seen_keys.add(k)
            sort_keys.append(k)
        if sort_keys != sorted(sort_keys):
            raise SupplyDistillationContractError("PROMOTED_ENTRIES_NOT_LEXICOGRAPHICALLY_SORTED")
        _require_strict_int(
            self.held_short_window_count,
            field_name="held_short_window_count",
            min_value=0,
            max_value=DISTILLATION_MAX_HELD_COUNT,
        )
        _require_strict_int(
            self.quarantined_or_rejected_count,
            field_name="quarantined_or_rejected_count",
            min_value=0,
            max_value=DISTILLATION_MAX_REJECTED_COUNT,
        )
        if _require_strict_bool(
            self.wall5_zero_holdout_bytes_verified,
            field_name="wall5_zero_holdout_bytes_verified",
        ) is not True:
            raise SupplyDistillationAirlockError("WALL5_ZERO_HOLDOUT_VERIFICATION_REQUIRED")
        if _require_strict_bool(
            self.hb06_hb07_purity_verified,
            field_name="hb06_hb07_purity_verified",
        ) is not True:
            raise SupplyDistillationAirlockError("HB06_HB07_PURITY_VERIFICATION_REQUIRED")
        expected_sha = compute_distillation_pr_bundle_sha256(
            vertical_slug=self.vertical_slug,
            base_pack_semver=self.base_pack_semver,
            next_pack_semver=self.next_pack_semver,
            base_physics_dataset_sha256=self.base_physics_dataset_sha256,
            next_physics_dataset_sha256=self.next_physics_dataset_sha256,
            promoted_entries=self.promoted_entries,
        )
        if self.candidate_bundle_sha256 != expected_sha:
            raise SupplyDistillationContractError(
                f"CANDIDATE_BUNDLE_SHA256_MISMATCH:expected={expected_sha}:got={self.candidate_bundle_sha256!r}"
            )
        if self.ratification_receipt is not None:
            if not isinstance(self.ratification_receipt, DualHumanPlatformRatificationReceipt):
                raise SupplyDistillationContractError("INVALID_RATIFICATION_RECEIPT_TYPE")
            rcpt = self.ratification_receipt
            if (
                rcpt.vertical_slug != self.vertical_slug
                or rcpt.base_pack_semver != self.base_pack_semver
                or rcpt.next_pack_semver != self.next_pack_semver
                or rcpt.candidate_bundle_sha256 != self.candidate_bundle_sha256
            ):
                raise SupplyDistillationAirlockError("RATIFICATION_RECEIPT_BUNDLE_BINDING_MISMATCH")


# ---------------------------------------------------------------------------
# 7. Six-Layer Scrubber, Option A/B Evaluators & JCS Bundle Digest Builder
# ---------------------------------------------------------------------------


def scrub_distillation_candidate(
    *,
    raw_alias: str,
    canonical_namespace: CanonicalLexiconNamespace,
    canonical_concept_id: str,
    proposed_fidelity_bps: int,
    scrubber_context: DistillationScrubberContext,
    source_provenance_uris: tuple[str, ...] = (),
) -> DistillationScrubberVerdict:
    """Executes all 6 deterministic zero-leakage scrubber layers (fail-closed on any hit)."""
    if not isinstance(scrubber_context, DistillationScrubberContext):
        raise SupplyDistillationContractError("INVALID_SCRUBBER_CONTEXT_TYPE")
    if not (
        isinstance(canonical_namespace, CanonicalLexiconNamespace)
        and canonical_namespace in DISTILLATION_ELIGIBLE_NAMESPACES
    ):
        raise SupplyDistillationContractError(
            f"FORBIDDEN_OR_INVALID_SCRUBBER_NAMESPACE:{canonical_namespace!r}"
        )
    _require_pattern_str(
        canonical_concept_id,
        field_name="canonical_concept_id",
        pattern=_DISTILL_CONCEPT_ID_RE,
    )
    _require_str_tuple(
        source_provenance_uris,
        field_name="source_provenance_uris",
        max_items=DISTILLATION_MAX_CORROBORATIONS_PER_CANDIDATE,
        max_item_len=254,
    )
    _require_strict_int(
        proposed_fidelity_bps,
        field_name="proposed_fidelity_bps",
        min_value=0,
        max_value=10_000,
    )
    norm_alias = normalize_distillation_alias_norm(raw_alias)
    cand_tokens = tuple(_DISTILL_ALNUM_TOKEN_RE.findall(norm_alias))
    triggered: list[DistillationScrubberFilterLayer] = []
    reasons: list[str] = []

    # Layer 1: Tenant slugs/display_names + hb07 instance tokens + Band-B brand watermark phrases
    # (exact token boundary, separator-normalized & 1..3-token collapsed DL <= 1 for length >= 6)
    layer1_deny = (
        scrubber_context.tenant_slugs_and_names
        + scrubber_context.hb07_instance_pack_tokens
        + scrubber_context.brand_watermark_stop_phrases
    )
    l1_hit = _matches_denylist_with_bounded_fuzzy(
        norm_alias,
        cand_tokens,
        layer1_deny,
        allow_fuzzy_ge_6=True,
    )
    if l1_hit is not None:
        triggered.append(DistillationScrubberFilterLayer.LAYER_1_TENANT_IDENTITY_AND_BRAND_STOP_PHRASE)
        reasons.append("SCRUB_L1_TENANT_BRAND_OR_HB07_TOKEN_HIT")

    # Layer 2: OEM family codes/prefixes, partner codes/aliases + ISA tag / numeric range noise
    layer2_deny = (
        scrubber_context.oem_family_codes_and_prefixes
        + scrubber_context.partner_codes_and_aliases
    )
    l2_hit = _matches_denylist_with_bounded_fuzzy(
        norm_alias,
        cand_tokens,
        layer2_deny,
        allow_fuzzy_ge_6=True,
    )
    if l2_hit is not None or DISTILLATION_TAG_OR_RANGE_NOISE_RE.search(raw_alias) is not None:
        triggered.append(DistillationScrubberFilterLayer.LAYER_2_OEM_FAMILY_PARTNER_AND_TAG_NOISE)
        reasons.append(
            "SCRUB_L2_OEM_OR_PARTNER_ALIAS_HIT" if l2_hit is not None else "SCRUB_L2_ISA_TAG_OR_RANGE_NOISE"
        )

    # Layer 3: Corporate suffixes, case-insensitive emails/URLs/GSTIN/PAN/IBAN, digit-counted phones & stopwords
    stopword_set = frozenset(
        tok.strip().lower()
        for tok in (DEFAULT_STOPWORD_AND_TABLE_HEADER_DENYSET + scrubber_context.extra_stopword_denyset)
        if tok.strip()
    )
    corp_hit = DISTILLATION_CORPORATE_ENTITY_RE.search(raw_alias) is not None
    pii_hit = (
        DISTILLATION_CONTACT_AND_TAX_PII_RE.search(raw_alias) is not None
        or _contains_phone_number_pii(raw_alias)
    )
    stop_hit = (norm_alias in stopword_set) or (len(cand_tokens) == 1 and cand_tokens[0] in stopword_set)
    if corp_hit or pii_hit or stop_hit:
        triggered.append(DistillationScrubberFilterLayer.LAYER_3_CORPORATE_PII_AND_STOPWORD_DENYSET)
        if corp_hit:
            reasons.append("SCRUB_L3_CORPORATE_ENTITY_SUFFIX")
        if pii_hit:
            reasons.append("SCRUB_L3_CONTACT_OR_TAX_PII_TOKEN")
        if stop_hit:
            reasons.append("SCRUB_L3_STOPWORD_DENYSET_TOKEN")

    # Layer 4: Canonical Q-SS-53 P-53 Wall-1 currency guard (preserves RS485/RS232/RS422;
    # intentionally fail-closed blocks standalone commercial lexeme "rate" via forbid_commercial_lexemes=True!)
    wall1_failed = False
    try:
        assert_zero_wall1_currency(
            raw_alias,
            field_label="distillation_alias",
            forbid_commercial_lexemes=True,
        )
    except Wall1CurrencyLeakViolationError:
        wall1_failed = True
    if not wall1_failed and (
        WALL1_CURRENCY_FORBIDDEN_RE.search(raw_alias) is not None
        or DISTILLATION_EXTRA_COMMERCIAL_LEXEME_RE.search(raw_alias) is not None
    ):
        wall1_failed = True
    if wall1_failed:
        triggered.append(DistillationScrubberFilterLayer.LAYER_4_WALL1_COMMERCIAL_CURRENCY)
        reasons.append("SCRUB_L4_WALL1_CURRENCY_OR_COMMERCIAL_TOKEN")

    # Layer 5: Wall-5 zero-holdout airlock across alias, concept ID & provenance URIs
    holdout_hit = (
        DISTILLATION_HOLDOUT_PROVENANCE_RE.search(raw_alias) is not None
        or DISTILLATION_HOLDOUT_PROVENANCE_RE.search(canonical_concept_id) is not None
        or any(DISTILLATION_HOLDOUT_PROVENANCE_RE.search(uri) is not None for uri in source_provenance_uris)
    )
    if holdout_hit:
        triggered.append(DistillationScrubberFilterLayer.LAYER_5_WALL5_HOLDOUT_AIRLOCK)
        reasons.append("SCRUB_L5_WALL5_HOLDOUT_PROVENANCE_FORBIDDEN")

    # Layer 6: Existing target signed Stratum-beta concept anchor + [5000..9600] bps fidelity clamp
    known_concepts = scrubber_context.known_concepts_for(canonical_namespace)
    concept_anchored = canonical_concept_id in known_concepts
    if not concept_anchored:
        triggered.append(DistillationScrubberFilterLayer.LAYER_6_FIDELITY_CLAMP_AND_CONCEPT_ANCHOR)
        reasons.append("SCRUB_L6_UNKNOWN_TARGET_PACK_CONCEPT_ANCHOR")

    if triggered:
        return DistillationScrubberVerdict(
            normalized_alias=norm_alias,
            passed_all_six_layers=False,
            triggered_layers=tuple(triggered),
            reason_codes=tuple(reasons),
            clamped_fidelity_bps=None,
            clamped_fidelity_decimal_str=None,
        )

    clamped_bps, clamped_dec_str = clamp_distillation_fidelity_bps(proposed_fidelity_bps)
    return DistillationScrubberVerdict(
        normalized_alias=norm_alias,
        passed_all_six_layers=True,
        triggered_layers=(),
        reason_codes=(),
        clamped_fidelity_bps=clamped_bps,
        clamped_fidelity_decimal_str=clamped_dec_str,
    )


def evaluate_k3_distillation_from_consent_exports(
    *,
    vertical_slug: str,
    raw_namespace_label: str,
    raw_alias: str,
    canonical_concept_id: str,
    corroborations: tuple[K3AnonymizedTenantCorroboration, ...],
    scrubber_context: DistillationScrubberContext,
) -> StratumBetaDistillationDecision:
    """Option A primary evaluator: 1-per-tenant deduped Sybil gate + 6-layer scrubber + live K>=3 predicate."""
    _require_pattern_str(vertical_slug, field_name="vertical_slug", pattern=_DISTILL_VERTICAL_SLUG_RE)
    _require_single_line_str(raw_namespace_label, field_name="raw_namespace_label", min_len=1, max_len=64)
    norm_alias = normalize_distillation_alias_norm(raw_alias)
    _require_pattern_str(
        canonical_concept_id,
        field_name="canonical_concept_id",
        pattern=_DISTILL_CONCEPT_ID_RE,
    )
    if type(corroborations) is not tuple:
        raise SupplyDistillationContractError("IMMUTABLE_TUPLE_REQUIRED:corroborations")
    if len(corroborations) > DISTILLATION_MAX_CORROBORATIONS_PER_CANDIDATE:
        raise SupplyDistillationContractError("CORROBORATIONS_EXCEED_MAX_LIMIT")
    if not isinstance(scrubber_context, DistillationScrubberContext):
        raise SupplyDistillationContractError("INVALID_SCRUBBER_CONTEXT_TYPE")
    for idx, rec in enumerate(corroborations):
        if not isinstance(rec, K3AnonymizedTenantCorroboration):
            raise SupplyDistillationContractError(f"INVALID_CORROBORATION_RECORD_TYPE:corroborations[{idx}]")

    canonical_ns = normalize_distillation_namespace(raw_namespace_label)
    if canonical_ns is None:
        return StratumBetaDistillationDecision(
            vertical_slug=vertical_slug,
            raw_namespace_label=raw_namespace_label,
            canonical_namespace=None,
            normalized_alias=norm_alias,
            canonical_concept_id=canonical_concept_id,
            disposition=StratumBetaDistillationDisposition.REJECTED_FORBIDDEN_NAMESPACE_OR_MUTATION,
            base_federation_verdict=None,
            sybil_summary=None,
            scrubber_verdict=None,
            promoted_fidelity_bps=None,
            promoted_fidelity_alpha_str=None,
            rejection_reason_codes=("DISTILL_FORBIDDEN_NAMESPACE_OUTSIDE_MATERIAL_FLUID_CAPABILITY",),
        )

    any_nda_or_partner_taint = False
    any_missing_opt_in = False
    any_synthetic_or_unratified = False
    # Strict 1-per-tenant deduplication & Sybil root consistency map (SP-37):
    # salted_tenant_digest -> (org_root_digest, notary_key_root_digest)
    seen_tenant_roots: dict[str, tuple[str, str]] = {}
    # salted_tenant_digest -> (org_root_digest, notary_key_root_digest, first_ratified_at_utc, max_fidelity_bps)
    per_tenant: dict[str, tuple[str, str, datetime, int]] = {}
    provenance_uris: list[str] = []

    for rec in corroborations:
        # Validate candidate identity match FIRST before provenance/NDA taint aggregation (SP-37)
        rec_ns = normalize_distillation_namespace(rec.raw_namespace_label)
        if (
            rec_ns is not canonical_ns
            or normalize_distillation_alias_norm(rec.raw_alias_token) != norm_alias
            or rec.canonical_concept_id != canonical_concept_id
        ):
            raise SupplyDistillationContractError("CORROBORATION_CANDIDATE_IDENTITY_MISMATCH")
        # Enforce 1-to-1 tenant -> (org_root, notary_key_root) binding across all rows (anti-Sybil)
        prev_roots = seen_tenant_roots.get(rec.salted_tenant_digest_sha256)
        cur_roots = (rec.salted_org_root_digest_sha256, rec.salted_notary_key_root_sha256)
        if prev_roots is not None and prev_roots != cur_roots:
            raise SupplyDistillationAirlockError("CONFLICTING_TENANT_SYBIL_ROOT_DIGESTS")
        seen_tenant_roots[rec.salted_tenant_digest_sha256] = cur_roots

        if rec.source_provenance_uri is not None:
            provenance_uris.append(rec.source_provenance_uri)
        # Check structural NDA & partner quarantine (fail-closed taint!)
        if (
            rec.is_nda_partner
            or rec.origin_table in DISTILLATION_PARTNER_QUARANTINE_ORIGINS
            or rec.promotion_scope is not OverridePromotionScope.GLOBAL_TENANT_CATALOG
        ):
            any_nda_or_partner_taint = True
            continue
        if not rec.allow_anonymized_k3_distillation:
            any_missing_opt_in = True
            continue
        if (
            rec.synthetic_self_generated
            or rec.is_single_quote_override
            or rec.origin_table not in DISTILLATION_ADMISSIBLE_ORIGIN_TABLES
            or not rec.tenant_is_active
            or rec.tenant_sealed_epoch_count < 1
        ):
            any_synthetic_or_unratified = True
            continue

        rec_ts = _parse_iso_utc_strict(rec.ratified_at_utc, field_name="ratified_at_utc")
        existing = per_tenant.get(rec.salted_tenant_digest_sha256)
        if existing is None:
            per_tenant[rec.salted_tenant_digest_sha256] = (
                rec.salted_org_root_digest_sha256,
                rec.salted_notary_key_root_sha256,
                rec_ts,
                rec.proposed_fidelity_bps,
            )
        else:
            per_tenant[rec.salted_tenant_digest_sha256] = (
                existing[0],
                existing[1],
                min(existing[2], rec_ts),
                max(existing[3], rec.proposed_fidelity_bps),
            )

    t_cnt = len(per_tenant)
    o_cnt = len({row[0] for row in per_tenant.values()})
    k_cnt = len({row[1] for row in per_tenant.values()})
    if per_tenant:
        first_timestamps = [row[2] for row in per_tenant.values()]
        span_days = max(0, (max(first_timestamps) - min(first_timestamps)).days)
        sorted_bps = sorted(row[3] for row in per_tenant.values())
        mid = len(sorted_bps) // 2
        median_bps = (
            sorted_bps[mid]
            if len(sorted_bps) % 2 == 1
            else (sorted_bps[mid - 1] + sorted_bps[mid]) // 2
        )
    else:
        span_days = 0
        median_bps = DISTILLATION_MIN_FIDELITY_BPS

    triple_k3 = (
        t_cnt >= DISTILLATION_MIN_DISTINCT_TENANTS
        and o_cnt >= DISTILLATION_MIN_DISTINCT_ORG_ROOTS
        and k_cnt >= DISTILLATION_MIN_DISTINCT_NOTARY_KEY_ROOTS
    )
    scrubber_verdict = scrub_distillation_candidate(
        raw_alias=raw_alias,
        canonical_namespace=canonical_ns,
        canonical_concept_id=canonical_concept_id,
        proposed_fidelity_bps=median_bps,
        scrubber_context=scrubber_context,
        source_provenance_uris=tuple(provenance_uris),
    )

    sybil_summary: K3SybilIndependenceSummary | None = (
        K3SybilIndependenceSummary(
            vertical_slug=vertical_slug,
            canonical_namespace=canonical_ns,
            normalized_alias=norm_alias,
            canonical_concept_id=canonical_concept_id,
            distinct_tenant_count=t_cnt,
            distinct_org_root_count=o_cnt,
            distinct_notary_key_root_count=k_cnt,
            temporal_span_days=span_days,
            quadruple_gate_passed=triple_k3 and span_days >= DISTILLATION_MIN_TEMPORAL_SPAN_DAYS,
            short_window_burst_held=triple_k3 and span_days < DISTILLATION_MIN_TEMPORAL_SPAN_DAYS,
        )
        if _DISTILL_ASCII_NORM_ALIAS_RE.fullmatch(norm_alias)
        else None
    )

    non_anchor_scrubber_hit = any(
        layer is not DistillationScrubberFilterLayer.LAYER_6_FIDELITY_CLAMP_AND_CONCEPT_ANCHOR
        for layer in scrubber_verdict.triggered_layers
    )
    base_verdict = evaluate_partner_lexical_federation_gate(
        raw_alias_norm=norm_alias,
        distinct_non_nda_tenants=t_cnt,
        any_source_nda_restricted=any_nda_or_partner_taint,
        contains_proper_noun_or_site_tag=non_anchor_scrubber_hit,
    )

    if any_nda_or_partner_taint:
        return StratumBetaDistillationDecision(
            vertical_slug=vertical_slug,
            raw_namespace_label=raw_namespace_label,
            canonical_namespace=canonical_ns,
            normalized_alias=norm_alias,
            canonical_concept_id=canonical_concept_id,
            disposition=StratumBetaDistillationDisposition.REJECTED_MISSING_OPT_IN_OR_NDA_PARTNER,
            base_federation_verdict=base_verdict,
            sybil_summary=sybil_summary,
            scrubber_verdict=scrubber_verdict,
            promoted_fidelity_bps=None,
            promoted_fidelity_alpha_str=None,
            rejection_reason_codes=("QUARANTINE_PARTNER_NDA_BOUNDARY_TAINT",),
        )

    if non_anchor_scrubber_hit:
        return StratumBetaDistillationDecision(
            vertical_slug=vertical_slug,
            raw_namespace_label=raw_namespace_label,
            canonical_namespace=canonical_ns,
            normalized_alias=norm_alias,
            canonical_concept_id=canonical_concept_id,
            disposition=StratumBetaDistillationDisposition.QUARANTINED_ZERO_LEAKAGE_SCRUBBER_HIT,
            base_federation_verdict=base_verdict,
            sybil_summary=sybil_summary,
            scrubber_verdict=scrubber_verdict,
            promoted_fidelity_bps=None,
            promoted_fidelity_alpha_str=None,
            rejection_reason_codes=scrubber_verdict.reason_codes,
        )

    if sybil_summary is None:
        raise SupplyDistillationContractError(f"NON_ASCII_NORMALIZED_ALIAS_FORBIDDEN:{norm_alias!r}")

    if not scrubber_verdict.passed_all_six_layers:
        return StratumBetaDistillationDecision(
            vertical_slug=vertical_slug,
            raw_namespace_label=raw_namespace_label,
            canonical_namespace=canonical_ns,
            normalized_alias=norm_alias,
            canonical_concept_id=canonical_concept_id,
            disposition=StratumBetaDistillationDisposition.REJECTED_UNKNOWN_TARGET_CONCEPT_ANCHOR,
            base_federation_verdict=base_verdict,
            sybil_summary=sybil_summary,
            scrubber_verdict=scrubber_verdict,
            promoted_fidelity_bps=None,
            promoted_fidelity_alpha_str=None,
            rejection_reason_codes=scrubber_verdict.reason_codes,
        )

    if sybil_summary.short_window_burst_held:
        return StratumBetaDistillationDecision(
            vertical_slug=vertical_slug,
            raw_namespace_label=raw_namespace_label,
            canonical_namespace=canonical_ns,
            normalized_alias=norm_alias,
            canonical_concept_id=canonical_concept_id,
            disposition=StratumBetaDistillationDisposition.HELD_SHORT_WINDOW_BURST_REVIEW,
            base_federation_verdict=base_verdict,
            sybil_summary=sybil_summary,
            scrubber_verdict=scrubber_verdict,
            promoted_fidelity_bps=None,
            promoted_fidelity_alpha_str=None,
            rejection_reason_codes=("HELD_TEMPORAL_SPAN_BELOW_14_DAYS",),
        )

    if not sybil_summary.quadruple_gate_passed:
        reasons_low: list[str] = []
        if any_missing_opt_in and t_cnt == 0:
            return StratumBetaDistillationDecision(
                vertical_slug=vertical_slug,
                raw_namespace_label=raw_namespace_label,
                canonical_namespace=canonical_ns,
                normalized_alias=norm_alias,
                canonical_concept_id=canonical_concept_id,
                disposition=StratumBetaDistillationDisposition.REJECTED_MISSING_OPT_IN_OR_NDA_PARTNER,
                base_federation_verdict=base_verdict,
                sybil_summary=sybil_summary,
                scrubber_verdict=scrubber_verdict,
                promoted_fidelity_bps=None,
                promoted_fidelity_alpha_str=None,
                rejection_reason_codes=("OPT_IN_ALLOW_ANONYMIZED_K3_REQUIRED",),
            )
        if any_synthetic_or_unratified and t_cnt == 0:
            return StratumBetaDistillationDecision(
                vertical_slug=vertical_slug,
                raw_namespace_label=raw_namespace_label,
                canonical_namespace=canonical_ns,
                normalized_alias=norm_alias,
                canonical_concept_id=canonical_concept_id,
                disposition=StratumBetaDistillationDisposition.REJECTED_SYNTHETIC_AUTOPHAGY_OR_UNRATIFIED,
                base_federation_verdict=base_verdict,
                sybil_summary=sybil_summary,
                scrubber_verdict=scrubber_verdict,
                promoted_fidelity_bps=None,
                promoted_fidelity_alpha_str=None,
                rejection_reason_codes=("SYNTHETIC_AUTOPHAGY_OR_UNRATIFIED_SOURCE_REJECTED",),
            )
        if t_cnt < DISTILLATION_MIN_DISTINCT_TENANTS:
            reasons_low.append("BELOW_3_DISTINCT_ACTIVE_OPTED_IN_TENANTS")
        if o_cnt < DISTILLATION_MIN_DISTINCT_ORG_ROOTS:
            reasons_low.append("BELOW_3_DISTINCT_ENTRA_ORG_ROOTS_SYBIL_GUARD")
        if k_cnt < DISTILLATION_MIN_DISTINCT_NOTARY_KEY_ROOTS:
            reasons_low.append("BELOW_3_DISTINCT_NOTARY_KEY_ROOTS_SYBIL_GUARD")
        return StratumBetaDistillationDecision(
            vertical_slug=vertical_slug,
            raw_namespace_label=raw_namespace_label,
            canonical_namespace=canonical_ns,
            normalized_alias=norm_alias,
            canonical_concept_id=canonical_concept_id,
            disposition=StratumBetaDistillationDisposition.REJECTED_BELOW_K3_INDEPENDENCE,
            base_federation_verdict=base_verdict,
            sybil_summary=sybil_summary,
            scrubber_verdict=scrubber_verdict,
            promoted_fidelity_bps=None,
            promoted_fidelity_alpha_str=None,
            rejection_reason_codes=tuple(reasons_low),
        )

    if base_verdict.disposition is not AntiAutophagyConsolidationDisposition.PROMOTE_CROSS_TENANT_K3_LEXICAL:
        raise SupplyDistillationAirlockError(
            f"BASE_FEDERATION_GATE_INVARIANT_MISMATCH:{base_verdict.disposition.value}"
        )
    return StratumBetaDistillationDecision(
        vertical_slug=vertical_slug,
        raw_namespace_label=raw_namespace_label,
        canonical_namespace=canonical_ns,
        normalized_alias=norm_alias,
        canonical_concept_id=canonical_concept_id,
        disposition=StratumBetaDistillationDisposition.PROMOTE_TO_STRATUM_BETA_PR_BUNDLE,
        base_federation_verdict=base_verdict,
        sybil_summary=sybil_summary,
        scrubber_verdict=scrubber_verdict,
        promoted_fidelity_bps=scrubber_verdict.clamped_fidelity_bps,
        promoted_fidelity_alpha_str=scrubber_verdict.clamped_fidelity_decimal_str,
        rejection_reason_codes=(),
    )


def evaluate_k3_distillation_from_pg16_aggregate(
    *,
    summary: K3SybilIndependenceSummary,
    median_fidelity_bps: int,
    scrubber_context: DistillationScrubberContext,
) -> StratumBetaDistillationDecision:
    """Option B complementary evaluator over one row from query_anonymized_k3_stratum_beta_candidates."""
    if not isinstance(summary, K3SybilIndependenceSummary):
        raise SupplyDistillationContractError("INVALID_SYBIL_SUMMARY_TYPE")
    if not isinstance(scrubber_context, DistillationScrubberContext):
        raise SupplyDistillationContractError("INVALID_SCRUBBER_CONTEXT_TYPE")
    _require_strict_int(
        median_fidelity_bps,
        field_name="median_fidelity_bps",
        min_value=0,
        max_value=10_000,
    )
    scrubber_verdict = scrub_distillation_candidate(
        raw_alias=summary.normalized_alias,
        canonical_namespace=summary.canonical_namespace,
        canonical_concept_id=summary.canonical_concept_id,
        proposed_fidelity_bps=median_fidelity_bps,
        scrubber_context=scrubber_context,
    )
    non_anchor_hit = any(
        layer is not DistillationScrubberFilterLayer.LAYER_6_FIDELITY_CLAMP_AND_CONCEPT_ANCHOR
        for layer in scrubber_verdict.triggered_layers
    )
    base_verdict = evaluate_partner_lexical_federation_gate(
        raw_alias_norm=summary.normalized_alias,
        distinct_non_nda_tenants=summary.distinct_tenant_count,
        any_source_nda_restricted=False,
        contains_proper_noun_or_site_tag=non_anchor_hit,
    )
    if non_anchor_hit:
        return StratumBetaDistillationDecision(
            vertical_slug=summary.vertical_slug,
            raw_namespace_label=summary.canonical_namespace.value,
            canonical_namespace=summary.canonical_namespace,
            normalized_alias=summary.normalized_alias,
            canonical_concept_id=summary.canonical_concept_id,
            disposition=StratumBetaDistillationDisposition.QUARANTINED_ZERO_LEAKAGE_SCRUBBER_HIT,
            base_federation_verdict=base_verdict,
            sybil_summary=summary,
            scrubber_verdict=scrubber_verdict,
            promoted_fidelity_bps=None,
            promoted_fidelity_alpha_str=None,
            rejection_reason_codes=scrubber_verdict.reason_codes,
        )
    if not scrubber_verdict.passed_all_six_layers:
        return StratumBetaDistillationDecision(
            vertical_slug=summary.vertical_slug,
            raw_namespace_label=summary.canonical_namespace.value,
            canonical_namespace=summary.canonical_namespace,
            normalized_alias=summary.normalized_alias,
            canonical_concept_id=summary.canonical_concept_id,
            disposition=StratumBetaDistillationDisposition.REJECTED_UNKNOWN_TARGET_CONCEPT_ANCHOR,
            base_federation_verdict=base_verdict,
            sybil_summary=summary,
            scrubber_verdict=scrubber_verdict,
            promoted_fidelity_bps=None,
            promoted_fidelity_alpha_str=None,
            rejection_reason_codes=scrubber_verdict.reason_codes,
        )
    if summary.short_window_burst_held:
        return StratumBetaDistillationDecision(
            vertical_slug=summary.vertical_slug,
            raw_namespace_label=summary.canonical_namespace.value,
            canonical_namespace=summary.canonical_namespace,
            normalized_alias=summary.normalized_alias,
            canonical_concept_id=summary.canonical_concept_id,
            disposition=StratumBetaDistillationDisposition.HELD_SHORT_WINDOW_BURST_REVIEW,
            base_federation_verdict=base_verdict,
            sybil_summary=summary,
            scrubber_verdict=scrubber_verdict,
            promoted_fidelity_bps=None,
            promoted_fidelity_alpha_str=None,
            rejection_reason_codes=("HELD_TEMPORAL_SPAN_BELOW_14_DAYS",),
        )
    if not summary.quadruple_gate_passed:
        return StratumBetaDistillationDecision(
            vertical_slug=summary.vertical_slug,
            raw_namespace_label=summary.canonical_namespace.value,
            canonical_namespace=summary.canonical_namespace,
            normalized_alias=summary.normalized_alias,
            canonical_concept_id=summary.canonical_concept_id,
            disposition=StratumBetaDistillationDisposition.REJECTED_BELOW_K3_INDEPENDENCE,
            base_federation_verdict=base_verdict,
            sybil_summary=summary,
            scrubber_verdict=scrubber_verdict,
            promoted_fidelity_bps=None,
            promoted_fidelity_alpha_str=None,
            rejection_reason_codes=("BELOW_QUADRUPLE_SYBIL_INDEPENDENCE_THRESHOLD",),
        )
    return StratumBetaDistillationDecision(
        vertical_slug=summary.vertical_slug,
        raw_namespace_label=summary.canonical_namespace.value,
        canonical_namespace=summary.canonical_namespace,
        normalized_alias=summary.normalized_alias,
        canonical_concept_id=summary.canonical_concept_id,
        disposition=StratumBetaDistillationDisposition.PROMOTE_TO_STRATUM_BETA_PR_BUNDLE,
        base_federation_verdict=base_verdict,
        sybil_summary=summary,
        scrubber_verdict=scrubber_verdict,
        promoted_fidelity_bps=scrubber_verdict.clamped_fidelity_bps,
        promoted_fidelity_alpha_str=scrubber_verdict.clamped_fidelity_decimal_str,
        rejection_reason_codes=(),
    )


def compute_distillation_pr_bundle_sha256(
    *,
    vertical_slug: str,
    base_pack_semver: str,
    next_pack_semver: str,
    base_physics_dataset_sha256: str,
    next_physics_dataset_sha256: str,
    promoted_entries: tuple[DistillationPrBundleSynonymEntry, ...],
) -> str:
    """Computes deterministic RFC-8785 JCS SHA-256 over the sorted promoted PR bundle (0 floats)."""
    sorted_entries = sorted(
        promoted_entries,
        key=lambda e: (e.namespace.value, e.alias_token, e.canonical_concept_id),
    )
    payload: dict[str, JsonValue] = {
        "base_pack_semver": base_pack_semver,
        "base_physics_dataset_sha256": base_physics_dataset_sha256,
        "domain_sep": DISTILLATION_PR_BUNDLE_DOMAIN_SEP_V1,
        "next_pack_semver": next_pack_semver,
        "next_physics_dataset_sha256": next_physics_dataset_sha256,
        "promoted_entries": [
            {
                "alias_token": e.alias_token,
                "canonical_concept_id": e.canonical_concept_id,
                "distinct_notary_key_root_count": e.distinct_notary_key_root_count,
                "distinct_org_root_count": e.distinct_org_root_count,
                "distinct_tenant_count": e.distinct_tenant_count,
                "fidelity_alpha": e.fidelity_alpha,
                "fidelity_bps": e.fidelity_bps,
                "namespace": e.namespace.value,
                "scope": e.scope,
                "temporal_span_days": e.temporal_span_days,
            }
            for e in sorted_entries
        ],
        "schema_version": STRATUM_BETA_PACK_SCHEMA_VERSION_V2,
        "vertical_slug": vertical_slug,
    }
    return hashlib.sha256(canonicalize_jcs_bytes(payload)).hexdigest()


def build_distillation_pr_bundle_manifest(
    *,
    source_mode: SupplyDistillationSourceMode,
    vertical_slug: str,
    base_pack_semver: str,
    bump_kind: DistillationPrBundleBumpKind,
    base_physics_dataset_sha256: str,
    next_physics_dataset_sha256: str,
    decisions: tuple[StratumBetaDistillationDecision, ...],
    wall5_zero_holdout_bytes_verified: bool,
    hb06_hb07_purity_verified: bool,
    ratification_receipt: DualHumanPlatformRatificationReceipt | None = None,
) -> DistillationPrBundleManifest:
    """Assembles sorted RFC-8785 JCS PR bundle strictly from PROMOTE_TO_STRATUM_BETA_PR_BUNDLE decisions."""
    if not (
        isinstance(source_mode, SupplyDistillationSourceMode)
        and source_mode in _ALL_DISTILLATION_SOURCE_MODES
    ):
        raise SupplyDistillationContractError("INVALID_SOURCE_MODE")
    if type(decisions) is not tuple:
        raise SupplyDistillationContractError("IMMUTABLE_TUPLE_REQUIRED:decisions")
    next_semver = bump_stratum_beta_pack_semver(base_pack_semver, bump_kind)
    promoted_list: list[DistillationPrBundleSynonymEntry] = []
    held_cnt = 0
    rej_cnt = 0
    for dec in decisions:
        if not isinstance(dec, StratumBetaDistillationDecision):
            raise SupplyDistillationContractError("INVALID_DECISION_ELEMENT")
        if dec.vertical_slug != vertical_slug:
            raise SupplyDistillationContractError("VERTICAL_SLUG_MISMATCH_IN_DECISION_BATCH")
        if dec.disposition is StratumBetaDistillationDisposition.PROMOTE_TO_STRATUM_BETA_PR_BUNDLE:
            if (
                dec.canonical_namespace is None
                or dec.sybil_summary is None
                or dec.promoted_fidelity_bps is None
                or dec.promoted_fidelity_alpha_str is None
            ):
                raise SupplyDistillationContractError("PROMOTED_DECISION_MISSING_REQUIRED_FIELDS")
            promoted_list.append(
                DistillationPrBundleSynonymEntry(
                    alias_token=format_universal_synonym_alias_token(dec.normalized_alias),
                    canonical_concept_id=dec.canonical_concept_id,
                    namespace=dec.canonical_namespace,
                    scope=DISTILLATION_UNIVERSAL_SYNONYM_SCOPE,
                    fidelity_bps=dec.promoted_fidelity_bps,
                    fidelity_alpha=dec.promoted_fidelity_alpha_str,
                    distinct_tenant_count=dec.sybil_summary.distinct_tenant_count,
                    distinct_org_root_count=dec.sybil_summary.distinct_org_root_count,
                    distinct_notary_key_root_count=dec.sybil_summary.distinct_notary_key_root_count,
                    temporal_span_days=dec.sybil_summary.temporal_span_days,
                )
            )
        elif dec.disposition is StratumBetaDistillationDisposition.HELD_SHORT_WINDOW_BURST_REVIEW:
            held_cnt += 1
        else:
            rej_cnt += 1

    sorted_entries = tuple(
        sorted(
            promoted_list,
            key=lambda e: (e.namespace.value, e.alias_token, e.canonical_concept_id),
        )
    )
    bundle_sha = compute_distillation_pr_bundle_sha256(
        vertical_slug=vertical_slug,
        base_pack_semver=base_pack_semver,
        next_pack_semver=next_semver,
        base_physics_dataset_sha256=base_physics_dataset_sha256,
        next_physics_dataset_sha256=next_physics_dataset_sha256,
        promoted_entries=sorted_entries,
    )
    return DistillationPrBundleManifest(
        schema_version=STRATUM_BETA_PACK_SCHEMA_VERSION_V2,
        domain_sep=DISTILLATION_PR_BUNDLE_DOMAIN_SEP_V1,
        source_mode=source_mode,
        vertical_slug=vertical_slug,
        base_pack_semver=base_pack_semver,
        next_pack_semver=next_semver,
        bump_kind=bump_kind,
        base_physics_dataset_sha256=base_physics_dataset_sha256,
        next_physics_dataset_sha256=next_physics_dataset_sha256,
        promoted_entries=sorted_entries,
        held_short_window_count=held_cnt,
        quarantined_or_rejected_count=rej_cnt,
        wall5_zero_holdout_bytes_verified=wall5_zero_holdout_bytes_verified,
        hb06_hb07_purity_verified=hb06_hb07_purity_verified,
        candidate_bundle_sha256=bundle_sha,
        ratification_receipt=ratification_receipt,
    )


def build_distilled_pack_signable_bytes_v2(
    *,
    vertical_slug: str,
    next_pack_semver: str,
    signer_key_id: str,
    pack_jcs_sha256: str,
    component_files: tuple[ComponentFileDigestEntry, ...],
) -> bytes:
    """Delegates directly to Q-SS-42 build_pack_signable_jcs_bytes (STRATUM_BETA_PACK_SIGNING_V2)."""
    _parse_semver_tuple(next_pack_semver, field_name="next_pack_semver")
    return build_pack_signable_jcs_bytes(
        schema_version=STRATUM_BETA_PACK_SCHEMA_VERSION_V2,
        vertical_slug=vertical_slug,
        pack_semver=next_pack_semver,
        signer_key_id=signer_key_id,
        pack_jcs_sha256=pack_jcs_sha256,
        component_files=component_files,
    )


__all__: tuple[str, ...] = (
    "DISTILLATION_ADMISSIBLE_ORIGIN_TABLES",
    "DISTILLATION_CONTACT_AND_TAX_PII_RE",
    "DISTILLATION_CORPORATE_ENTITY_RE",
    "DISTILLATION_ELIGIBLE_NAMESPACES",
    "DISTILLATION_EXTRA_COMMERCIAL_LEXEME_RE",
    "DISTILLATION_FORBIDDEN_NAMESPACE_LABELS",
    "DISTILLATION_FUZZY_MIN_TOKEN_LEN",
    "DISTILLATION_HOLDOUT_PROVENANCE_RE",
    "DISTILLATION_MAX_ALIAS_CHARS",
    "DISTILLATION_MAX_CONCEPT_ID_CHARS",
    "DISTILLATION_MAX_CORROBORATIONS_PER_CANDIDATE",
    "DISTILLATION_MAX_ENTRIES_PER_PR_BUNDLE",
    "DISTILLATION_MAX_FIDELITY_BPS",
    "DISTILLATION_MAX_FIDELITY_DECIMAL",
    "DISTILLATION_MAX_HELD_COUNT",
    "DISTILLATION_MAX_RATIFICATION_AUTH_AGE_SECONDS",
    "DISTILLATION_MAX_REJECTED_COUNT",
    "DISTILLATION_MAX_TEMPORAL_SPAN_DAYS",
    "DISTILLATION_MIN_ALIAS_CHARS",
    "DISTILLATION_MIN_CONCEPT_ID_CHARS",
    "DISTILLATION_MIN_DISTINCT_NOTARY_KEY_ROOTS",
    "DISTILLATION_MIN_DISTINCT_ORG_ROOTS",
    "DISTILLATION_MIN_DISTINCT_TENANTS",
    "DISTILLATION_MIN_FIDELITY_BPS",
    "DISTILLATION_MIN_FIDELITY_DECIMAL",
    "DISTILLATION_MIN_TEMPORAL_SPAN_DAYS",
    "DISTILLATION_PARTNER_QUARANTINE_ORIGINS",
    "DISTILLATION_PG_BIGINT_MAX",
    "DISTILLATION_PR_BUNDLE_DOMAIN_SEP_V1",
    "DISTILLATION_TAG_OR_RANGE_NOISE_RE",
    "DISTILLATION_UNIVERSAL_SYNONYM_SCOPE",
    "STRATUM_BETA_SIGNING_DOMAIN_SEP_V2",
    "DistillationPrBundleBumpKind",
    "DistillationPrBundleManifest",
    "DistillationPrBundleSynonymEntry",
    "DistillationScrubberContext",
    "DistillationScrubberFilterLayer",
    "DistillationScrubberVerdict",
    "DualHumanPlatformRatificationReceipt",
    "K3AnonymizedTenantCorroboration",
    "K3SybilIndependenceSummary",
    "StratumBetaDistillationDecision",
    "StratumBetaDistillationDisposition",
    "SupplyDistillationAirlockError",
    "SupplyDistillationContractError",
    "SupplyDistillationOriginTable",
    "SupplyDistillationSourceMode",
    "assert_valid_minor_or_patch_semver_bump",
    "build_distillation_pr_bundle_manifest",
    "build_distilled_pack_signable_bytes_v2",
    "bump_stratum_beta_pack_semver",
    "clamp_distillation_fidelity_bps",
    "compute_distillation_pr_bundle_sha256",
    "evaluate_k3_distillation_from_consent_exports",
    "evaluate_k3_distillation_from_pg16_aggregate",
    "format_universal_synonym_alias_token",
    "is_distillation_damerau_levenshtein_le_1",
    "normalize_distillation_alias_norm",
    "normalize_distillation_namespace",
    "scrub_distillation_candidate",
)

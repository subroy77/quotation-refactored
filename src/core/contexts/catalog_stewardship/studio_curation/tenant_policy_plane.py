"""Pure Core 3-Band Multi-Tenant Policy Plane & `leaf_policy_sha256` Verifier (`Q-SS-38 § 6` / `μ M6-FS4`).

Coordinates (`RULE-03`):
- [Row 5: System of Compliance + Row 1: System of Record x Col 1: Pure Symbolic `src/core/` Policy Verifier]
- Is It a Sidecar?: NO (`0` SDKs, `0` floats, `0` tenant proper nouns; enforces `Band-A / Band-B / Band-C`
  constitutional boundaries, `WCAG >= 4.5` exact `Decimal` contrast locks, zero raw CSS/HTML injection,
  ReDoS-safe regex guards, append-only `explicit_stem_typo_flags`, and `leaf_policy_sha256` Merkle sealing).
"""

from __future__ import annotations

from src.core.shared_kernel.primitives import is_binary_float_value
from src.core.shared_kernel.supply.supply_overlay_and_studio_contracts import (
    BAND_C_IMMUTABLE_KEYS_CANONICAL,
    BandBPolicyDomainCanonical as BandBPolicyDomainCanonical,
    validate_strict_non_bool_int,
)

from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_EVEN
from enum import Enum
import hashlib
import json
import re
from types import MappingProxyType
from typing import Callable, Mapping, Sequence

_HEX_COLOR_6_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
_SAFE_FONT_ALLOWLIST: frozenset[str] = frozenset(
    {
        "DejaVu Sans",
        "Liberation Sans",
        "DejaVu Sans Mono",
        "Inter",
        "System Sans",
    }
)
_SAFE_PAGE_SIZES: frozenset[str] = frozenset({"A4", "LETTER"})
_FORBIDDEN_INJECTION_SUBSTRINGS: tuple[str, ...] = (
    "<script",
    "</script",
    "<style",
    "</style",
    "javascript:",
    "vbscript:",
    "@import",
    "expression(",
    "url(",
    "<iframe",
    "onerror=",
    "onload=",
)
# Catches nested quantifiers such as `(a+)+`, `(.*)+`, `([a-z]+)*` or backreferences `\1`
_REDOS_NESTED_QUANTIFIER_RE = re.compile(r"\([^()]*[+*][^()]*\)[+*?{]")
_REDOS_BACKREF_RE = re.compile(r"\\[1-9]")

MIN_WCAG_AA_CONTRAST_RATIO: Decimal = Decimal("4.5")
WHITE_LUMINANCE: Decimal = Decimal("1")
_SRGB_THRESHOLD: Decimal = Decimal("0.04045")
_SRGB_LOW_DIVISOR: Decimal = Decimal("12.92")
_SRGB_OFFSET: Decimal = Decimal("0.055")
_SRGB_DENOM: Decimal = Decimal("1.055")
_SRGB_GAMMA: Decimal = Decimal("2.4")
_BYTE_MAX: Decimal = Decimal("255")


class PolicyGovernanceBand(str, Enum):
    """Three-band tenant configurability classification (`Q-SS-38 § 6`)."""

    BAND_A_AUTO_LEARNED = "BAND_A_AUTO_LEARNED"
    BAND_B_STEWARD_CONFIGURABLE = "BAND_B_STEWARD_CONFIGURABLE"
    BAND_C_HARD_LOCKED_CONSTITUTIONAL = "BAND_C_HARD_LOCKED_CONSTITUTIONAL"


class BandBPolicyDomain(str, Enum):
    """Complete `10`-domain `Band-B` Steward-configurable policy inventory (`Q-SS-38 § 6`)."""

    CORPORATE_STATIONERY_AND_BRAND_THEME = "CORPORATE_STATIONERY_AND_BRAND_THEME"
    STAGE_W5_CORPUS_TRIAGE_LEXICON = "STAGE_W5_CORPUS_TRIAGE_LEXICON"
    STAGE_W4_OPTICAL_AND_METROLOGY = "STAGE_W4_OPTICAL_AND_METROLOGY"
    DEMAND_AIRLOCK_AND_ROLE_TRIAGE = "DEMAND_AIRLOCK_AND_ROLE_TRIAGE"
    MARKET_CHANNEL_LENSES_AND_BOOTSTRAP = "MARKET_CHANNEL_LENSES_AND_BOOTSTRAP"
    HOUSE_TIE_BREAKER_PREFERENCES = "HOUSE_TIE_BREAKER_PREFERENCES"
    EPC_CONSULTANT_STANDING_PROFILES = "EPC_CONSULTANT_STANDING_PROFILES"
    RETRIEVAL_TAG_AND_ATTENTION_BOUNDS = "RETRIEVAL_TAG_AND_ATTENTION_BOUNDS"
    FINOPS_BUDGET_ENVELOPES_AND_RATES = "FINOPS_BUDGET_ENVELOPES_AND_RATES"
    UAT_RUBRIC_SYNONYMS_AND_UNITS = "UAT_RUBRIC_SYNONYMS_AND_UNITS"


BAND_C_IMMUTABLE_KEYS: frozenset[str] = BAND_C_IMMUTABLE_KEYS_CANONICAL


class PolicyPlaneValidationError(ValueError):
    """Raised when a proposed `Band-B` policy payload fails structural, security, or contrast gates."""


class BandCImmutableLawViolationError(PolicyPlaneValidationError):
    """Raised (`HTTP 422`) when any caller attempts to mutate a `Band-C` constitutional or safety lock."""


def _srgb_channel_linear_decimal(byte_val: int) -> Decimal:
    norm = Decimal(byte_val) / _BYTE_MAX
    if norm <= _SRGB_THRESHOLD:
        return norm / _SRGB_LOW_DIVISOR
    base = (norm + _SRGB_OFFSET) / _SRGB_DENOM
    return (_SRGB_GAMMA * base.ln()).exp()


def compute_wcag_contrast_vs_white_decimal(hex_color: str) -> Decimal:
    """Computes exact pure-`Decimal` WCAG 2.1 contrast ratio against `#FFFFFF` (`0` binary floats)."""
    cleaned = (hex_color or "").strip()
    if not _HEX_COLOR_6_RE.match(cleaned):
        raise PolicyPlaneValidationError(
            f"INVALID_HEX_COLOR: '{hex_color}' must match strict 6-hex-digit '#RRGGBB' format."
        )
    r_int = int(cleaned[1:3], 16)
    g_int = int(cleaned[3:5], 16)
    b_int = int(cleaned[5:7], 16)
    rel_lum = (
        Decimal("0.2126") * _srgb_channel_linear_decimal(r_int)
        + Decimal("0.7152") * _srgb_channel_linear_decimal(g_int)
        + Decimal("0.0722") * _srgb_channel_linear_decimal(b_int)
    )
    lighter = max(WHITE_LUMINANCE, rel_lum)
    darker = min(WHITE_LUMINANCE, rel_lum)
    ratio = (lighter + Decimal("0.05")) / (darker + Decimal("0.05"))
    return ratio.quantize(Decimal("0.01"), rounding=ROUND_HALF_EVEN)


def validate_redos_safe_regex_pattern(pattern: str, *, field_name: str = "regex") -> str:
    """Rejects catastrophic backtracking (`ReDoS`), backreferences, and invalid/oversize patterns."""
    cleaned = (pattern or "").strip()
    if not cleaned or len(cleaned) > 240:
        raise PolicyPlaneValidationError(
            f"INVALID_REGEX_BOUND: '{field_name}' must be 1..240 chars (got {len(cleaned)})."
        )
    if _REDOS_NESTED_QUANTIFIER_RE.search(cleaned) or _REDOS_BACKREF_RE.search(cleaned):
        raise PolicyPlaneValidationError(
            f"REDOS_UNSAFE_REGEX_REJECTED: '{field_name}' contains nested quantifiers or backreferences: {cleaned!r}"
        )
    try:
        re.compile(cleaned)
    except re.error as exc:
        raise PolicyPlaneValidationError(
            f"MALFORMED_REGEX_PATTERN: '{field_name}' failed compilation: {exc}"
        ) from exc
    return cleaned


def _scan_no_band_c_or_injection_recursive(node: object, path_prefix: str = "") -> None:
    if is_binary_float_value(node):
        raise PolicyPlaneValidationError(
            f"BINARY_FLOAT_FORBIDDEN_IN_POLICY: '{path_prefix or '<root>'}' must use integer/string/Decimal representation."
        )
    if isinstance(node, str):
        low = node.lower()
        for bad in _FORBIDDEN_INJECTION_SUBSTRINGS:
            if bad in low:
                raise PolicyPlaneValidationError(
                    f"RAW_CSS_OR_HTML_INJECTION_BLOCKED: forbidden token '{bad}' in '{path_prefix}'."
                )
        return
    if isinstance(node, Mapping):
        for k_raw, val in node.items():
            key = str(k_raw).strip()
            key_low = key.lower()
            sub_path = f"{path_prefix}.{key}" if path_prefix else key
            if key_low in BAND_C_IMMUTABLE_KEYS:
                raise BandCImmutableLawViolationError(
                    f"BAND_C_IMMUTABLE_LAW_VIOLATION: '{key}' belongs to Band-C constitutional physics and cannot be edited."
                )
            if key_low.endswith("_regex") and isinstance(val, str):
                validate_redos_safe_regex_pattern(val, field_name=sub_path)
            if key_low.endswith("_regexes") and isinstance(val, Sequence) and not isinstance(val, (str, bytes)):
                for idx, item in enumerate(val):
                    if isinstance(item, str):
                        validate_redos_safe_regex_pattern(item, field_name=f"{sub_path}[{idx}]")
            _scan_no_band_c_or_injection_recursive(val, sub_path)
        return
    if isinstance(node, Sequence) and not isinstance(node, (str, bytes, bytearray)):
        for idx, elem in enumerate(node):
            _scan_no_band_c_or_injection_recursive(elem, f"{path_prefix}[{idx}]")


def _validate_stationery_brand_theme(
    payload: Mapping[str, object],
    _previous: Mapping[str, object] | None,
) -> None:
    for hex_key in ("primary_hex", "accent_hex"):
        if hex_key in payload and payload[hex_key] is not None:
            contrast = compute_wcag_contrast_vs_white_decimal(str(payload[hex_key]))
            if contrast < MIN_WCAG_AA_CONTRAST_RATIO:
                raise PolicyPlaneValidationError(
                    f"INSUFFICIENT_WCAG_CONTRAST: {hex_key}={payload[hex_key]!r} has contrast {contrast}:1 "
                    f"against #FFFFFF (minimum {MIN_WCAG_AA_CONTRAST_RATIO}:1 required)."
                )
    if "page_size" in payload and payload["page_size"] is not None:
        ps = str(payload["page_size"]).strip().upper()
        if ps not in _SAFE_PAGE_SIZES:
            raise PolicyPlaneValidationError(f"UNSUPPORTED_PAGE_SIZE: '{payload['page_size']}' (allowed: A4, Letter).")
    if "margins_mm" in payload and payload["margins_mm"] is not None:
        m_val = validate_strict_non_bool_int(payload["margins_mm"], field_name="margins_mm")
        if m_val < 10 or m_val > 30:
            raise PolicyPlaneValidationError(f"MARGINS_MM_OUT_OF_RANGE: {m_val} must be within 10..30 mm.")
    if "font_family" in payload and payload["font_family"] is not None:
        ff = str(payload["font_family"]).strip()
        if ff not in _SAFE_FONT_ALLOWLIST:
            raise PolicyPlaneValidationError(
                f"UNALLOWLISTED_FONT_FAMILY: '{ff}' must be one of {sorted(_SAFE_FONT_ALLOWLIST)}."
            )


def _validate_triage_lexicon(
    payload: Mapping[str, object],
    previous: Mapping[str, object] | None,
) -> None:
    prev_flags: set[str] = set()
    if previous and isinstance(previous.get("explicit_stem_typo_flags"), Sequence):
        prev_flags = {str(x).strip() for x in previous["explicit_stem_typo_flags"] if str(x).strip()}
    if prev_flags and "explicit_stem_typo_flags" in payload:
        raw_new = payload.get("explicit_stem_typo_flags")
        if not isinstance(raw_new, Sequence) or isinstance(raw_new, (str, bytes)):
            raise PolicyPlaneValidationError("explicit_stem_typo_flags must be a sequence of strings.")
        new_flags = {str(x).strip() for x in raw_new if str(x).strip()}
        missing = sorted(prev_flags - new_flags)
        if missing:
            raise PolicyPlaneValidationError(
                f"APPEND_ONLY_TYPO_FLAGS_VIOLATION: cannot remove existing explicit_stem_typo_flags {missing}."
            )
    vp_patterns = payload.get("variant_partition_patterns")
    if isinstance(vp_patterns, Mapping):
        for part_key, pat in vp_patterns.items():
            validate_redos_safe_regex_pattern(str(pat), field_name=f"variant_partition_patterns.{part_key}")


def _validate_finops_envelopes(
    payload: Mapping[str, object],
    _previous: Mapping[str, object] | None,
) -> None:
    if "monthly_ceiling_inr" in payload and payload["monthly_ceiling_inr"] is not None:
        cap = validate_strict_non_bool_int(payload["monthly_ceiling_inr"], field_name="monthly_ceiling_inr")
        if cap <= 0 or cap > 50_000:
            raise PolicyPlaneValidationError(
                f"WALL_4_MONTHLY_CEILING_EXCEEDED: monthly_ceiling_inr={cap} must remain within 1..50000 INR."
            )


def _validate_generic_domain(
    _payload: Mapping[str, object],
    _previous: Mapping[str, object] | None,
) -> None:
    return None


_DOMAIN_VALIDATORS: MappingProxyType[
    BandBPolicyDomain | BandBPolicyDomainCanonical,
    Callable[[Mapping[str, object], Mapping[str, object] | None], None],
] = MappingProxyType(
    {
        BandBPolicyDomain.CORPORATE_STATIONERY_AND_BRAND_THEME: _validate_stationery_brand_theme,
        BandBPolicyDomain.STAGE_W5_CORPUS_TRIAGE_LEXICON: _validate_triage_lexicon,
        BandBPolicyDomain.STAGE_W4_OPTICAL_AND_METROLOGY: _validate_generic_domain,
        BandBPolicyDomain.DEMAND_AIRLOCK_AND_ROLE_TRIAGE: _validate_generic_domain,
        BandBPolicyDomain.MARKET_CHANNEL_LENSES_AND_BOOTSTRAP: _validate_generic_domain,
        BandBPolicyDomain.HOUSE_TIE_BREAKER_PREFERENCES: _validate_generic_domain,
        BandBPolicyDomain.EPC_CONSULTANT_STANDING_PROFILES: _validate_generic_domain,
        BandBPolicyDomain.RETRIEVAL_TAG_AND_ATTENTION_BOUNDS: _validate_generic_domain,
        BandBPolicyDomain.FINOPS_BUDGET_ENVELOPES_AND_RATES: _validate_finops_envelopes,
        BandBPolicyDomain.UAT_RUBRIC_SYNONYMS_AND_UNITS: _validate_generic_domain,
        BandBPolicyDomainCanonical.CORPORATE_STATIONERY_AND_BRAND_THEME: _validate_stationery_brand_theme,
        BandBPolicyDomainCanonical.CORPUS_TRIAGE_LEXICON_POLICY: _validate_triage_lexicon,
        BandBPolicyDomainCanonical.OPTICAL_AND_METROLOGY_POLICY: _validate_generic_domain,
        BandBPolicyDomainCanonical.DEMAND_AIRLOCK_AND_ROLE_TRIAGE: _validate_generic_domain,
        BandBPolicyDomainCanonical.MARKET_CHANNEL_LENSES_AND_BOOTSTRAP: _validate_generic_domain,
        BandBPolicyDomainCanonical.HOUSE_TIE_BREAKER_PREFERENCES: _validate_generic_domain,
        BandBPolicyDomainCanonical.EPC_CONSULTANT_STANDING_PROFILES: _validate_generic_domain,
        BandBPolicyDomainCanonical.RETRIEVAL_TAG_AND_ATTENTION_BOUNDS: _validate_generic_domain,
        BandBPolicyDomainCanonical.FINOPS_BUDGET_ENVELOPES_AND_RATES: _validate_finops_envelopes,
        BandBPolicyDomainCanonical.UAT_RUBRIC_SYNONYMS_AND_UNITS: _validate_generic_domain,
        BandBPolicyDomainCanonical.TENANT_BOOTSTRAP_PROFILE: _validate_generic_domain,
        BandBPolicyDomainCanonical.SAFETY_RECALL_LEDGER: _validate_generic_domain,
        BandBPolicyDomainCanonical.DEMAND_MISSING_FACT_AND_TOXIC_GUARDS: _validate_generic_domain,
        BandBPolicyDomainCanonical.BRAND_WATERMARK_AND_COVER_NOISE: _validate_generic_domain,
        BandBPolicyDomainCanonical.COPILOT_QUOTA_AND_LEXICON_CAP: _validate_generic_domain,
        BandBPolicyDomainCanonical.OUTBOUND_OFFER_AIRLOCK_POLICY: _validate_generic_domain,
    }
)


def canonical_policy_json_bytes(obj: object) -> bytes:
    """Deterministic UTF-8 JSON canonicalization (`sort_keys=True`, compact separators)."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


@dataclass(frozen=True, slots=True)
class ValidatedBandBPolicyRecord:
    """Immutable validated `Band-B` tenant policy record sealed into `leaf_policy_sha256`."""

    tenant_id: str
    policy_domain: BandBPolicyDomain | BandBPolicyDomainCanonical
    market_profile_scope: str
    policy_revision: int
    policy_payload_canonical_json: str
    policy_sha256: str
    worm_event_id: str | None = None

    @property
    def policy_payload(self) -> MappingProxyType[str, object]:
        return MappingProxyType(json.loads(self.policy_payload_canonical_json))

    def to_dict(self) -> dict[str, object]:
        return {
            "tenant_id": self.tenant_id,
            "policy_domain": self.policy_domain.value,
            "governance_band": PolicyGovernanceBand.BAND_B_STEWARD_CONFIGURABLE.value,
            "market_profile_scope": self.market_profile_scope,
            "policy_revision": self.policy_revision,
            "policy_payload": json.loads(self.policy_payload_canonical_json),
            "policy_sha256": self.policy_sha256,
            "worm_event_id": self.worm_event_id,
        }


def validate_and_seal_band_b_policy(
    *,
    tenant_id: str,
    policy_domain: BandBPolicyDomain | BandBPolicyDomainCanonical,
    policy_payload: Mapping[str, object],
    market_profile_scope: str = "ALL_MARKETS",
    policy_revision: int = 1,
    previous_payload: Mapping[str, object] | None = None,
    worm_event_id: str | None = None,
) -> ValidatedBandBPolicyRecord:
    """Validates a `Band-B` policy mutation against all `Band-C` & security locks and computes `policy_sha256`."""
    if not isinstance(policy_payload, Mapping):
        raise PolicyPlaneValidationError("policy_payload must be a mapping.")
    _scan_no_band_c_or_injection_recursive(policy_payload)
    validator = _DOMAIN_VALIDATORS[policy_domain]
    validator(policy_payload, previous_payload)

    clean_scope = (market_profile_scope or "ALL_MARKETS").strip().upper() or "ALL_MARKETS"
    clean_rev = max(1, validate_strict_non_bool_int(policy_revision, field_name="policy_revision"))
    canonical_bytes = canonical_policy_json_bytes(dict(policy_payload))
    canonical_json = canonical_bytes.decode("utf-8")
    normalized_dict = json.loads(canonical_json)
    envelope = {
        "tenant_id": str(tenant_id).strip(),
        "policy_domain": policy_domain.value,
        "market_profile_scope": clean_scope,
        "policy_revision": clean_rev,
        "policy_payload": normalized_dict,
    }
    sha_hex = hashlib.sha256(canonical_policy_json_bytes(envelope)).hexdigest()
    return ValidatedBandBPolicyRecord(
        tenant_id=str(tenant_id).strip(),
        policy_domain=policy_domain,
        market_profile_scope=clean_scope,
        policy_revision=clean_rev,
        policy_payload_canonical_json=canonical_json,
        policy_sha256=sha_hex,
        worm_event_id=worm_event_id,
    )


def compute_leaf_policy_bundle_sha256(records: Sequence[ValidatedBandBPolicyRecord]) -> str:
    """Computes the deterministic `leaf_policy_sha256` root across a tenant's active `Band-B` policies (`INV-1.2`)."""
    ordered = sorted(
        records,
        key=lambda r: (r.policy_domain.value, r.market_profile_scope, r.policy_revision),
    )
    leaves = [
        {
            "domain": r.policy_domain.value,
            "scope": r.market_profile_scope,
            "revision": r.policy_revision,
            "policy_sha256": r.policy_sha256,
        }
        for r in ordered
    ]
    return hashlib.sha256(canonical_policy_json_bytes({"band_b_policies": leaves})).hexdigest()

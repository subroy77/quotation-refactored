# Target File (SW-0, net-new): src/core/shared_kernel/supply/supply_vertical_pack_contracts.py
from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
import hashlib
import re
from uuid import UUID

from src.core.shared_kernel.primitives import JsonValue
from src.core.shared_kernel.supply.supply_genome_contracts import (
    GenomeStratum,
    StratumBetaPackPin,
)
from src.core.shared_kernel.worm_ledger import canonicalize_jcs_bytes

STRATUM_BETA_PACK_SCHEMA_VERSION_V2: str = "stratum-beta-pack/v2"
STRATUM_BETA_SIGNING_KEY_ROLE_SCOPE: str = "STRATUM_BETA_PACK_SIGNING"
STRATUM_BETA_SIGNING_DOMAIN_SEP_V2: str = "STRATUM_BETA_PACK_SIGNING_V2"
STRATUM_BETA_RATIFICATION_REASON_CODE: str = "STRATUM_BETA_SAFETY_PACK_RATIFIED"

MANDATORY_PACK_COMPONENT_FILES: tuple[str, ...] = (
    "physics_and_lexicon.json",
    "safety_standards.json",
    "tax_and_kyc_standards.json",
)
OPTIONAL_PACK_COMPONENT_FILES: tuple[str, ...] = (
    "fluid_and_preferences.json",
    "precedent_miner_lexicon.json",
)
ALLOWED_PACK_COMPONENT_FILES: frozenset[str] = frozenset(
    MANDATORY_PACK_COMPONENT_FILES + OPTIONAL_PACK_COMPONENT_FILES
)

_VERTICAL_SLUG_RE = re.compile(r"\A[a-z][a-z0-9_]{2,63}\Z", re.ASCII)
_SEMVER_RE = re.compile(r"\A(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\Z", re.ASCII)
_NAMESPACED_ID_RE = re.compile(r"\A[a-z][a-z0-9_]{2,63}\.[a-z][a-z0-9_]{1,62}\Z", re.ASCII)
_VERTICAL_EXT_KEY_RE = re.compile(r"\A[a-z][a-z0-9_]{2,63}_v[1-9]\d*\Z", re.ASCII)
_DECISION_TABLE_ID_RE = re.compile(r"\A[A-Za-z0-9_.-]{3,96}\Z", re.ASCII)
_PACK_KEY_RE = re.compile(
    r"\A[a-z][a-z0-9_]{2,63}@(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\Z",
    re.ASCII,
)
_ATTR_KEY_RE = re.compile(r"\A[a-z][a-z0-9_]{1,62}\Z", re.ASCII)
_HEX64_RE = re.compile(r"\A[0-9a-f]{64}\Z", re.ASCII)
_HEX128_RE = re.compile(r"\A[0-9a-f]{128}\Z", re.ASCII)
_DECIMAL_STR_RE = re.compile(r"\A-?(?:0|[1-9]\d*)(?:\.\d+)?\Z", re.ASCII)

_FORBIDDEN_UI_XSS_TOKENS: tuple[str, ...] = (
    "<",
    ">",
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
    "eval(",
)


class VerticalPackValidationErrorCode(StrEnum):
    """Closed deterministic error taxonomy for Stratum-beta pack loading & composition."""

    PACK_SCHEMA_VALIDATION_FAILED = "PACK_SCHEMA_VALIDATION_FAILED"
    PACK_JCS_DIGEST_MISMATCH = "PACK_JCS_DIGEST_MISMATCH"
    PACK_COMPONENT_HASH_MISMATCH = "PACK_COMPONENT_HASH_MISMATCH"
    PACK_SIGNATURE_INVALID = "PACK_SIGNATURE_INVALID"
    PACK_SIGNATURE_DOUBLED_SHA256_FORBIDDEN = "PACK_SIGNATURE_DOUBLED_SHA256_FORBIDDEN"
    PACK_KEY_SCOPE_FORBIDDEN = "PACK_KEY_SCOPE_FORBIDDEN"
    PACK_KEY_COMPROMISED_OR_UNKNOWN = "PACK_KEY_COMPROMISED_OR_UNKNOWN"
    VERTICAL_PACK_SYMBOL_COLLISION = "VERTICAL_PACK_SYMBOL_COLLISION"
    UI_MANIFEST_XSS_TOKEN_BLOCKED = "UI_MANIFEST_XSS_TOKEN_BLOCKED"
    UI_MANIFEST_UNRESOLVED_REF_ID = "UI_MANIFEST_UNRESOLVED_REF_ID"
    UNBOUND_VERTICAL_PACK_FORBIDDEN = "UNBOUND_VERTICAL_PACK_FORBIDDEN"
    PACK_BINARY_FLOAT_FORBIDDEN = "PACK_BINARY_FLOAT_FORBIDDEN"


class VerticalPackValidationError(ValueError):
    """Typed domain error carrying a closed VerticalPackValidationErrorCode."""

    def __init__(self, code: VerticalPackValidationErrorCode, detail: str) -> None:
        self.code = code
        self.detail = detail
        super().__init__(f"{code.value}: {detail}")


class PlatformSigningKeyLifecycleState(StrEnum):
    """Lifecycle states of platform_pack_signing_keys rows (001/056/061 WORM parity)."""

    ACTIVE = "ACTIVE"
    RETIRED_VALID_FOR_HISTORY = "RETIRED_VALID_FOR_HISTORY"
    COMPROMISED_REVOKED = "COMPROMISED_REVOKED"


@dataclass(frozen=True, slots=True)
class PlatformPackSigningKeyRecord:
    """Immutable platform trust-root record from migrations/061 platform_pack_signing_keys."""

    signer_key_id: str
    public_key_hex: str
    key_role_scope: str
    lifecycle_state: PlatformSigningKeyLifecycleState
    activated_at_utc: str
    retired_at_utc: str | None = None
    compromised_revoked_at_utc: str | None = None

    def __post_init__(self) -> None:
        if len(self.signer_key_id.strip()) < 4 or len(self.signer_key_id) > 128:
            raise VerticalPackValidationError(
                VerticalPackValidationErrorCode.PACK_KEY_COMPROMISED_OR_UNKNOWN,
                "signer_key_id must be 4..128 characters.",
            )
        if not _HEX64_RE.fullmatch(self.public_key_hex):
            raise VerticalPackValidationError(
                VerticalPackValidationErrorCode.PACK_KEY_COMPROMISED_OR_UNKNOWN,
                "public_key_hex must be 64 lowercase hex characters.",
            )
        if self.key_role_scope != STRATUM_BETA_SIGNING_KEY_ROLE_SCOPE:
            raise VerticalPackValidationError(
                VerticalPackValidationErrorCode.PACK_KEY_SCOPE_FORBIDDEN,
                f"Expected key_role_scope={STRATUM_BETA_SIGNING_KEY_ROLE_SCOPE}, got {self.key_role_scope!r}.",
            )
        if not self.activated_at_utc.strip():
            raise VerticalPackValidationError(
                VerticalPackValidationErrorCode.PACK_KEY_COMPROMISED_OR_UNKNOWN,
                "activated_at_utc must be non-blank.",
            )
        if self.lifecycle_state == PlatformSigningKeyLifecycleState.ACTIVE and (
            self.retired_at_utc is not None or self.compromised_revoked_at_utc is not None
        ):
            raise VerticalPackValidationError(
                VerticalPackValidationErrorCode.PACK_KEY_COMPROMISED_OR_UNKNOWN,
                "ACTIVE signing key cannot carry retired_at_utc or compromised_revoked_at_utc.",
            )
        if (
            self.lifecycle_state == PlatformSigningKeyLifecycleState.RETIRED_VALID_FOR_HISTORY
            and self.compromised_revoked_at_utc is not None
        ):
            raise VerticalPackValidationError(
                VerticalPackValidationErrorCode.PACK_KEY_COMPROMISED_OR_UNKNOWN,
                "RETIRED_VALID_FOR_HISTORY signing key cannot carry compromised_revoked_at_utc.",
            )

    @property
    def is_valid_for_new_signing(self) -> bool:
        return (
            self.lifecycle_state == PlatformSigningKeyLifecycleState.ACTIVE
            and self.retired_at_utc is None
            and self.compromised_revoked_at_utc is None
        )

    @property
    def is_valid_for_historical_replay(self) -> bool:
        return (
            self.lifecycle_state
            in (
                PlatformSigningKeyLifecycleState.ACTIVE,
                PlatformSigningKeyLifecycleState.RETIRED_VALID_FOR_HISTORY,
            )
            and self.compromised_revoked_at_utc is None
        )


class AdaptivePanelWidgetKind(StrEnum):
    """Closed pure Stratum-alpha widget taxonomy (0 vertical nouns, 0 HTML/JS, CSP 'self')."""

    NUMERIC_FORMULA_PREVIEW = "NUMERIC_FORMULA_PREVIEW"
    DECISION_TABLE_MATRIX = "DECISION_TABLE_MATRIX"
    STATUTORY_CERT_CHECKLIST = "STATUTORY_CERT_CHECKLIST"
    COUPLING_CLEARANCE_DIAGRAM = "COUPLING_CLEARANCE_DIAGRAM"
    COUPLED_ACCESSORY_STACKUP = "COUPLED_ACCESSORY_STACKUP"
    ENVELOPE_AND_RATING_CHECKER = "ENVELOPE_AND_RATING_CHECKER"


_REF_REQUIRED_WIDGET_KINDS: frozenset[AdaptivePanelWidgetKind] = frozenset(
    {
        AdaptivePanelWidgetKind.NUMERIC_FORMULA_PREVIEW,
        AdaptivePanelWidgetKind.DECISION_TABLE_MATRIX,
        AdaptivePanelWidgetKind.ENVELOPE_AND_RATING_CHECKER,
    }
)


class PanelVisibilityTier(StrEnum):
    """Progressive disclosure tiers matching live reference_pack_policy.py L0/L1/L2."""

    L0_OVERVIEW_BANNER = "L0_OVERVIEW_BANNER"
    L1_STANDARD_TAB = "L1_STANDARD_TAB"
    L2_PROGRESSIVE_DRAWER = "L2_PROGRESSIVE_DRAWER"


def _assert_xss_clean(field_name: str, value: str) -> None:
    low = value.lower()
    for bad in _FORBIDDEN_UI_XSS_TOKENS:
        if bad in low:
            raise VerticalPackValidationError(
                VerticalPackValidationErrorCode.UI_MANIFEST_XSS_TOKEN_BLOCKED,
                f"Forbidden XSS/injection token {bad!r} in {field_name}.",
            )


@dataclass(frozen=True, slots=True)
class AdaptiveProgressivePanelDescriptor:
    """Data-only UI panel manifest rendered by Stratum-alpha Preact SPA (0 raw HTML/JS)."""

    panel_id: str
    widget_kind: AdaptivePanelWidgetKind
    visibility_tier: PanelVisibilityTier
    display_label: str
    activation_attribute_key: str
    activation_expected_values: tuple[str, ...]
    formula_or_table_ref_id: str | None = None

    def __post_init__(self) -> None:
        if not _NAMESPACED_ID_RE.fullmatch(self.panel_id):
            raise VerticalPackValidationError(
                VerticalPackValidationErrorCode.PACK_SCHEMA_VALIDATION_FAILED,
                f"panel_id must be '<vertical_slug>.<panel_key>', got {self.panel_id!r}.",
            )
        clean_label = self.display_label.strip()
        if not (1 <= len(clean_label) <= 80):
            raise VerticalPackValidationError(
                VerticalPackValidationErrorCode.PACK_SCHEMA_VALIDATION_FAILED,
                "display_label must be 1..80 non-blank characters.",
            )
        _assert_xss_clean("display_label", clean_label)
        if not _ATTR_KEY_RE.fullmatch(self.activation_attribute_key):
            raise VerticalPackValidationError(
                VerticalPackValidationErrorCode.PACK_SCHEMA_VALIDATION_FAILED,
                f"Invalid activation_attribute_key {self.activation_attribute_key!r}.",
            )
        if not (1 <= len(self.activation_expected_values) <= 32):
            raise VerticalPackValidationError(
                VerticalPackValidationErrorCode.PACK_SCHEMA_VALIDATION_FAILED,
                "activation_expected_values must contain 1..32 tokens.",
            )
        for tok in self.activation_expected_values:
            if not (1 <= len(tok.strip()) <= 64):
                raise VerticalPackValidationError(
                    VerticalPackValidationErrorCode.PACK_SCHEMA_VALIDATION_FAILED,
                    "Each activation_expected_values entry must be 1..64 characters.",
                )
            _assert_xss_clean("activation_expected_values", tok)
        if self.widget_kind in _REF_REQUIRED_WIDGET_KINDS and not self.formula_or_table_ref_id:
            raise VerticalPackValidationError(
                VerticalPackValidationErrorCode.UI_MANIFEST_UNRESOLVED_REF_ID,
                f"widget_kind={self.widget_kind.value} requires a non-empty formula_or_table_ref_id.",
            )
        if self.formula_or_table_ref_id is not None:
            _assert_xss_clean("formula_or_table_ref_id", self.formula_or_table_ref_id)


@dataclass(frozen=True, slots=True)
class ComponentFileDigestEntry:
    """Content-addressed digest of one registered JSON component file inside a vertical pack."""

    filename: str
    dataset_sha256: str
    is_mandatory: bool

    def __post_init__(self) -> None:
        if self.filename not in ALLOWED_PACK_COMPONENT_FILES:
            raise VerticalPackValidationError(
                VerticalPackValidationErrorCode.PACK_SCHEMA_VALIDATION_FAILED,
                f"Unregistered component file {self.filename!r}.",
            )
        if not _HEX64_RE.fullmatch(self.dataset_sha256):
            raise VerticalPackValidationError(
                VerticalPackValidationErrorCode.PACK_COMPONENT_HASH_MISMATCH,
                f"Component '{self.filename}' dataset_sha256 must be 64 lowercase hex chars.",
            )
        if not isinstance(self.is_mandatory, bool):
            raise VerticalPackValidationError(
                VerticalPackValidationErrorCode.PACK_SCHEMA_VALIDATION_FAILED,
                f"Component '{self.filename}' is_mandatory must be a strict boolean.",
            )
        expected_mandatory = self.filename in MANDATORY_PACK_COMPONENT_FILES
        if self.is_mandatory != expected_mandatory:
            raise VerticalPackValidationError(
                VerticalPackValidationErrorCode.PACK_SCHEMA_VALIDATION_FAILED,
                f"Component '{self.filename}' must have is_mandatory={expected_mandatory}.",
            )


@dataclass(frozen=True, slots=True)
class SignedVerticalPackEnvelope:
    """Canonical verified header of pack_manifest.json (stratum-beta-pack/v2)."""

    schema_version: str
    vertical_slug: str
    pack_semver: str
    pack_jcs_sha256: str
    signer_key_id: str
    ed25519_sig_hex: str
    registered_component_files: tuple[ComponentFileDigestEntry, ...]
    vertical_extensions: tuple[str, ...]
    adaptive_ui_panels: tuple[AdaptiveProgressivePanelDescriptor, ...]
    declarative_formulas: tuple[str, ...]
    declarative_decision_tables: tuple[str, ...]
    declared_unit_symbols: tuple[str, ...]
    genome_stratum: GenomeStratum = GenomeStratum.STRATUM_BETA_SIGNED_VERTICAL_PACK

    def __post_init__(self) -> None:
        if self.schema_version != STRATUM_BETA_PACK_SCHEMA_VERSION_V2:
            raise VerticalPackValidationError(
                VerticalPackValidationErrorCode.PACK_SCHEMA_VALIDATION_FAILED,
                f"Expected schema_version={STRATUM_BETA_PACK_SCHEMA_VERSION_V2!r}, got {self.schema_version!r}.",
            )
        if self.genome_stratum != GenomeStratum.STRATUM_BETA_SIGNED_VERTICAL_PACK:
            raise VerticalPackValidationError(
                VerticalPackValidationErrorCode.PACK_SCHEMA_VALIDATION_FAILED,
                "SignedVerticalPackEnvelope must reside strictly in STRATUM_BETA_SIGNED_VERTICAL_PACK.",
            )
        if not _VERTICAL_SLUG_RE.fullmatch(self.vertical_slug):
            raise VerticalPackValidationError(
                VerticalPackValidationErrorCode.PACK_SCHEMA_VALIDATION_FAILED,
                f"Invalid vertical_slug {self.vertical_slug!r}.",
            )
        if not _SEMVER_RE.fullmatch(self.pack_semver):
            raise VerticalPackValidationError(
                VerticalPackValidationErrorCode.PACK_SCHEMA_VALIDATION_FAILED,
                f"Invalid pack_semver {self.pack_semver!r}.",
            )
        if not _HEX64_RE.fullmatch(self.pack_jcs_sha256):
            raise VerticalPackValidationError(
                VerticalPackValidationErrorCode.PACK_JCS_DIGEST_MISMATCH,
                "pack_jcs_sha256 must be 64 lowercase hex chars.",
            )
        if len(self.signer_key_id.strip()) < 4:
            raise VerticalPackValidationError(
                VerticalPackValidationErrorCode.PACK_KEY_COMPROMISED_OR_UNKNOWN,
                "signer_key_id must be >= 4 characters.",
            )
        if not _HEX128_RE.fullmatch(self.ed25519_sig_hex):
            raise VerticalPackValidationError(
                VerticalPackValidationErrorCode.PACK_SIGNATURE_INVALID,
                "ed25519_sig_hex must be 128 lowercase hex chars.",
            )
        if self.ed25519_sig_hex[:64] == self.ed25519_sig_hex[64:]:
            raise VerticalPackValidationError(
                VerticalPackValidationErrorCode.PACK_SIGNATURE_DOUBLED_SHA256_FORBIDDEN,
                "Doubled SHA-256 digest substitute rejected in ed25519_sig_hex.",
            )
        present_files = {entry.filename for entry in self.registered_component_files}
        missing_mandatory = [f for f in MANDATORY_PACK_COMPONENT_FILES if f not in present_files]
        if missing_mandatory:
            raise VerticalPackValidationError(
                VerticalPackValidationErrorCode.PACK_SCHEMA_VALIDATION_FAILED,
                f"Missing mandatory component files: {missing_mandatory}.",
            )
        if len(present_files) != len(self.registered_component_files):
            raise VerticalPackValidationError(
                VerticalPackValidationErrorCode.PACK_SCHEMA_VALIDATION_FAILED,
                "Duplicate component filenames in registered_component_files.",
            )
        seen_extensions: set[str] = set()
        for ext_key in self.vertical_extensions:
            if not _VERTICAL_EXT_KEY_RE.fullmatch(ext_key):
                raise VerticalPackValidationError(
                    VerticalPackValidationErrorCode.PACK_SCHEMA_VALIDATION_FAILED,
                    f"Invalid vertical_extensions key {ext_key!r}.",
                )
            if ext_key in seen_extensions:
                raise VerticalPackValidationError(
                    VerticalPackValidationErrorCode.PACK_SCHEMA_VALIDATION_FAILED,
                    f"Duplicate vertical_extensions key {ext_key!r}.",
                )
            seen_extensions.add(ext_key)
        expected_prefix = f"{self.vertical_slug}."
        seen_formulas: set[str] = set()
        for fid in self.declarative_formulas:
            if not _NAMESPACED_ID_RE.fullmatch(fid) or not fid.startswith(expected_prefix):
                raise VerticalPackValidationError(
                    VerticalPackValidationErrorCode.PACK_SCHEMA_VALIDATION_FAILED,
                    f"Formula ID {fid!r} must match '<vertical_slug>.<key>' with prefix {expected_prefix!r}.",
                )
            if fid in seen_formulas:
                raise VerticalPackValidationError(
                    VerticalPackValidationErrorCode.VERTICAL_PACK_SYMBOL_COLLISION,
                    f"Duplicate declarative_formulas entry {fid!r}.",
                )
            seen_formulas.add(fid)
        seen_tables: set[str] = set()
        for tid in self.declarative_decision_tables:
            if not _DECISION_TABLE_ID_RE.fullmatch(tid):
                raise VerticalPackValidationError(
                    VerticalPackValidationErrorCode.PACK_SCHEMA_VALIDATION_FAILED,
                    f"Invalid declarative_decision_tables ID {tid!r}.",
                )
            _assert_xss_clean("declarative_decision_tables", tid)
            if tid in seen_tables:
                raise VerticalPackValidationError(
                    VerticalPackValidationErrorCode.VERTICAL_PACK_SYMBOL_COLLISION,
                    f"Duplicate declarative_decision_tables entry {tid!r}.",
                )
            seen_tables.add(tid)
        seen_units: set[str] = set()
        for unit_sym in self.declared_unit_symbols:
            clean_unit = unit_sym.strip()
            if not (1 <= len(clean_unit) <= 24) or clean_unit != unit_sym:
                raise VerticalPackValidationError(
                    VerticalPackValidationErrorCode.PACK_SCHEMA_VALIDATION_FAILED,
                    f"Invalid declared_unit_symbols entry {unit_sym!r}.",
                )
            if unit_sym in seen_units:
                raise VerticalPackValidationError(
                    VerticalPackValidationErrorCode.VERTICAL_PACK_SYMBOL_COLLISION,
                    f"Duplicate declared_unit_symbols entry {unit_sym!r}.",
                )
            seen_units.add(unit_sym)
        known_refs = frozenset(seen_formulas) | frozenset(seen_tables)
        seen_panels: set[str] = set()
        for panel in self.adaptive_ui_panels:
            if not panel.panel_id.startswith(expected_prefix):
                raise VerticalPackValidationError(
                    VerticalPackValidationErrorCode.PACK_SCHEMA_VALIDATION_FAILED,
                    f"Panel ID {panel.panel_id!r} must be namespaced with {expected_prefix!r}.",
                )
            if panel.panel_id in seen_panels:
                raise VerticalPackValidationError(
                    VerticalPackValidationErrorCode.VERTICAL_PACK_SYMBOL_COLLISION,
                    f"Duplicate adaptive_ui_panels panel_id {panel.panel_id!r}.",
                )
            seen_panels.add(panel.panel_id)
            if panel.formula_or_table_ref_id is not None and panel.formula_or_table_ref_id not in known_refs:
                raise VerticalPackValidationError(
                    VerticalPackValidationErrorCode.UI_MANIFEST_UNRESOLVED_REF_ID,
                    f"Panel '{panel.panel_id}' references unknown formula/table '{panel.formula_or_table_ref_id}'.",
                )

    def to_pack_pin(self, *, ratification_worm_event_id: UUID | None = None) -> StratumBetaPackPin:
        """Projects verified envelope onto single-owner StratumBetaPackPin (Q-SS-41)."""
        return StratumBetaPackPin(
            vertical_slug=self.vertical_slug,
            pack_semver=self.pack_semver,
            pack_jcs_sha256=self.pack_jcs_sha256,
            signer_key_id=self.signer_key_id,
            ed25519_sig_hex=self.ed25519_sig_hex,
            ratification_worm_event_id=ratification_worm_event_id,
        )


@dataclass(frozen=True, slots=True)
class CanonicalUnitDefinition:
    """Pure-Decimal SI conversion definition used for M:N idempotent merge vs. conflict check."""

    unit_symbol: str
    si_dimension_signature: str
    si_scale_factor_decimal: str
    si_offset_decimal: str = "0"

    def __post_init__(self) -> None:
        if not self.unit_symbol.strip():
            raise VerticalPackValidationError(
                VerticalPackValidationErrorCode.PACK_SCHEMA_VALIDATION_FAILED,
                "unit_symbol must be non-blank.",
            )
        if not self.si_dimension_signature.strip():
            raise VerticalPackValidationError(
                VerticalPackValidationErrorCode.PACK_SCHEMA_VALIDATION_FAILED,
                "si_dimension_signature must be non-blank.",
            )
        if not _DECIMAL_STR_RE.fullmatch(self.si_scale_factor_decimal):
            raise VerticalPackValidationError(
                VerticalPackValidationErrorCode.PACK_BINARY_FLOAT_FORBIDDEN,
                f"si_scale_factor_decimal must be exact decimal string, got {self.si_scale_factor_decimal!r}.",
            )
        if not _DECIMAL_STR_RE.fullmatch(self.si_offset_decimal):
            raise VerticalPackValidationError(
                VerticalPackValidationErrorCode.PACK_BINARY_FLOAT_FORBIDDEN,
                f"si_offset_decimal must be exact decimal string, got {self.si_offset_decimal!r}.",
            )

    def canonical_jcs_sha256(self) -> str:
        payload: dict[str, JsonValue] = {
            "si_dimension_signature": self.si_dimension_signature,
            "si_offset_decimal": self.si_offset_decimal,
            "si_scale_factor_decimal": self.si_scale_factor_decimal,
            "unit_symbol": self.unit_symbol,
        }
        return hashlib.sha256(canonicalize_jcs_bytes(payload)).hexdigest()


@dataclass(frozen=True, slots=True)
class PackSymbolDigestBinding:
    """Single symbol (formula, decision table, panel, or unit) owned by one bound pack."""

    pack_key: str  # "<vertical_slug>@<pack_semver>"
    namespace_kind: str  # "UNIT_SYMBOL" | "FORMULA_ID" | "DECISION_TABLE_ID" | "PANEL_ID"
    symbol_id: str
    canonical_definition_sha256: str

    def __post_init__(self) -> None:
        if not _PACK_KEY_RE.fullmatch(self.pack_key):
            raise VerticalPackValidationError(
                VerticalPackValidationErrorCode.PACK_SCHEMA_VALIDATION_FAILED,
                f"pack_key must match '<vertical_slug>@<pack_semver>', got {self.pack_key!r}.",
            )
        if self.namespace_kind not in ("UNIT_SYMBOL", "FORMULA_ID", "DECISION_TABLE_ID", "PANEL_ID"):
            raise VerticalPackValidationError(
                VerticalPackValidationErrorCode.PACK_SCHEMA_VALIDATION_FAILED,
                f"Invalid symbol namespace_kind {self.namespace_kind!r}.",
            )
        if not self.symbol_id.strip():
            raise VerticalPackValidationError(
                VerticalPackValidationErrorCode.PACK_SCHEMA_VALIDATION_FAILED,
                "symbol_id must be non-blank.",
            )
        if not _HEX64_RE.fullmatch(self.canonical_definition_sha256):
            raise VerticalPackValidationError(
                VerticalPackValidationErrorCode.PACK_JCS_DIGEST_MISMATCH,
                "canonical_definition_sha256 must be 64 lowercase hex chars.",
            )


def build_pack_signable_jcs_bytes(
    *,
    schema_version: str,
    vertical_slug: str,
    pack_semver: str,
    signer_key_id: str,
    pack_jcs_sha256: str,
    component_files: tuple[ComponentFileDigestEntry, ...],
) -> bytes:
    """Builds exact domain-separated UTF-8 RFC-8785 JCS bytes signed by STRATUM_BETA_PACK_SIGNING."""
    sorted_components: dict[str, JsonValue] = {
        entry.filename: entry.dataset_sha256
        for entry in sorted(component_files, key=lambda e: e.filename)
    }
    envelope: dict[str, JsonValue] = {
        "component_files_sha256": sorted_components,
        "domain_sep": STRATUM_BETA_SIGNING_DOMAIN_SEP_V2,
        "pack_jcs_sha256": pack_jcs_sha256,
        "pack_semver": pack_semver,
        "schema_version": schema_version,
        "signer_key_id": signer_key_id,
        "vertical_slug": vertical_slug,
    }
    return canonicalize_jcs_bytes(envelope)


def assert_disjoint_or_idempotent_pack_composition(
    symbol_bindings: tuple[PackSymbolDigestBinding, ...],
) -> None:
    """Enforces M:N composition law: idempotent byte-identical SI units merge; conflicts fail closed."""
    seen: dict[tuple[str, str], PackSymbolDigestBinding] = {}
    for binding in symbol_bindings:
        key = (binding.namespace_kind, binding.symbol_id)
        prior = seen.get(key)
        if prior is None:
            seen[key] = binding
            continue
        if binding.namespace_kind == "UNIT_SYMBOL":
            if prior.canonical_definition_sha256 == binding.canonical_definition_sha256:
                continue  # Idempotent SI identity merge (e.g., bar == 100000 Pa in both packs)
            raise VerticalPackValidationError(
                VerticalPackValidationErrorCode.VERTICAL_PACK_SYMBOL_COLLISION,
                f"Conflicting UNIT_SYMBOL '{binding.symbol_id}' between {prior.pack_key} and {binding.pack_key}.",
            )
        raise VerticalPackValidationError(
            VerticalPackValidationErrorCode.VERTICAL_PACK_SYMBOL_COLLISION,
            f"Duplicate {binding.namespace_kind} '{binding.symbol_id}' declared by {prior.pack_key} and {binding.pack_key}.",
        )

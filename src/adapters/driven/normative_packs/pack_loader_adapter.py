"""Driven Adapter: Externalized `Stratum-beta` JSON Normative Standards Pack Loader (`v2` Single-Mode).

Loads vertical-scoped normative JSON packs from `cartridges/normative_packs/<vertical_slug>/*.json`
with:
1. Exact `Decimal` parsing (`json.loads(..., parse_float=Decimal)` — `0` IEEE-754 binary floats),
2. Draft 2020-12 `jsonschema` structural validation (`stratum-beta-pack/v2` + `*.v2` components),
3. `RFC-8785` JCS `SHA-256` cryptographic `pack_jcs_sha256` & `dataset_sha256` verification,
4. Trust-root Ed25519 signature verification (`ed25519_verify_raw_hex`, rejecting doubled-SHA256
   signatures, compromised/revoked keys, or wrong `key_role_scope`),
5. Disjoint M:N SI unit / formula / table symbol-collision checks (`assert_disjoint_or_idempotent_pack_composition`),
6. Immutable in-memory `MappingProxyType` caching keyed by `(vertical_slug, pack_semver, digest)`, and
7. Pure data-driven hydrators (`0` hardcoded vertical slugs, `0` hardcoded Tenant #1 nouns, `0` `typing.Any`).
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
import hashlib
import json
import os
from pathlib import Path
import re
from types import MappingProxyType
from uuid import UUID

import jsonschema
from jsonschema import Draft202012Validator

from src.adapters.driven.security.pg_worm_notary_adapter import ed25519_verify_raw_hex
from src.core.contexts.catalog_stewardship.epoch_release.precedent_mining_airlock import (
    LexicalSanitizerPolicy,
)
from src.core.contexts.catalog_stewardship.epoch_release.static_cartridge_linker import (
    DisjointConnectionProbePair,
)
from src.core.contexts.catalog_stewardship.ontology_and_morphology.morphology_ast import (
    CompiledFamilyMorphologyAst,
    MorphologySlotAst,
)
from src.core.contexts.catalog_stewardship.safety_engineering.connection_clearance_evaluator import (
    ClearancePolicyDefaults,
    ConnectionKind,
    FlangeFacingOrThreadForm,
    MechanicalConnectionSpec,
    NormativeFlangeDrillingRow,
    PipeScheduleBoreSpec,
    ThreadGeometrySpec,
)
from src.core.contexts.catalog_stewardship.safety_engineering.corrosion_evaluator import (
    BoundaryShieldRule,
    ChemicalSpeciesNode,
    CorrosionAuthorityTier,
    CorrosionVerdictState,
    GuardedMaterialUpgradeEdge,
    IsocorrosionEnvelopeBand,
    PermeationBarrierPolicy,
)
from src.core.contexts.catalog_stewardship.safety_engineering.fluid_humility_evaluator import (
    FluidEpistemicProfile,
    FluidEpistemicRegimeKind,
    MixtureHazardLexeme,
    SensingGeometryClass,
)
from src.core.contexts.catalog_stewardship.safety_engineering.pt_envelope_evaluator import (
    CurveInterpolationMode,
    DeclarativeModifierRule,
    NormativeDeratingCurve,
    NormativePTKnot,
)
from src.core.contexts.catalog_stewardship.safety_engineering.statutory_cert_evaluator import (
    StatutoryPosetRuleset,
)
from src.core.contexts.catalog_stewardship.studio_curation.preference_tiebreaker import (
    CostDriverKind,
    FamilyDefaultMaterialTrack,
    LeadTimeTier,
    MaterialCostProxyTier,
    MaterialTrackGroup,
    PricingHookDescriptor,
    SlotOptionPreferenceEntry,
)
from src.core.ports.driven.unit_of_work_and_security_ports import (
    NormativePackDescriptorRecord,
    NormativeStandardsPackPort,
)
from src.core.shared_kernel.primitives import (
    JsonObject,
    JsonValue,
    get_current_tenant_execution_context,
)
from src.core.shared_kernel.runtime_environment import (
    CLOUD_ENV_MARKERS,
    evaluate_is_cloud_environment,
)
from src.core.shared_kernel.supply.supply_genome_contracts import StratumBetaPackPin
from src.core.shared_kernel.workflow_trace_contracts import get_active_trace_context
from src.core.shared_kernel.supply.supply_vertical_pack_contracts import (
    ALLOWED_PACK_COMPONENT_FILES,
    MANDATORY_PACK_COMPONENT_FILES,
    STRATUM_BETA_PACK_SCHEMA_VERSION_V2,
    STRATUM_BETA_SIGNING_KEY_ROLE_SCOPE,
    AdaptivePanelWidgetKind,
    AdaptiveProgressivePanelDescriptor,
    ComponentFileDigestEntry,
    PackSymbolDigestBinding,
    PanelVisibilityTier,
    PlatformPackSigningKeyRecord,
    PlatformSigningKeyLifecycleState,
    SignedVerticalPackEnvelope,
    VerticalPackValidationError,
    VerticalPackValidationErrorCode,
    assert_disjoint_or_idempotent_pack_composition,
    build_pack_signable_jcs_bytes,
)
from src.core.shared_kernel.worm_ledger import canonicalize_jcs_bytes

DEFAULT_NORMATIVE_PACKS_ROOT: Path = (
    Path(__file__).resolve().parents[4] / "cartridges" / "normative_packs"
)
EXACT_KGF_CM2_TO_BAR: Decimal = Decimal("0.980665")

DEFAULT_PLATFORM_SIGNER_KEY_ID: str = "platform-stratum-beta-k1"
DEFAULT_PLATFORM_TRUST_ROOT_PUB_HEX: str = (
    "4171519f171d57134135d40db5551ad831ceaf0b2575bf5123baabf11224b742"
)
DEFAULT_PLATFORM_SIGNER_KEY_ID_K2: str = "platform-stratum-beta-k2"
DEFAULT_PLATFORM_TRUST_ROOT_PUB_HEX_K2: str = (
    "03dced0b32ade597650e304d46776002497e351dc562e6af27fd15cfa116ba55"
)

_DEFAULT_TRUST_ROOT_KEYS: Mapping[str, PlatformPackSigningKeyRecord] = MappingProxyType(
    {
        DEFAULT_PLATFORM_SIGNER_KEY_ID: PlatformPackSigningKeyRecord(
            signer_key_id=DEFAULT_PLATFORM_SIGNER_KEY_ID,
            public_key_hex=DEFAULT_PLATFORM_TRUST_ROOT_PUB_HEX,
            key_role_scope=STRATUM_BETA_SIGNING_KEY_ROLE_SCOPE,
            lifecycle_state=PlatformSigningKeyLifecycleState.ACTIVE,
            activated_at_utc="2026-11-01T00:00:00Z",
        ),
        DEFAULT_PLATFORM_SIGNER_KEY_ID_K2: PlatformPackSigningKeyRecord(
            signer_key_id=DEFAULT_PLATFORM_SIGNER_KEY_ID_K2,
            public_key_hex=DEFAULT_PLATFORM_TRUST_ROOT_PUB_HEX_K2,
            key_role_scope=STRATUM_BETA_SIGNING_KEY_ROLE_SCOPE,
            lifecycle_state=PlatformSigningKeyLifecycleState.ACTIVE,
            activated_at_utc="2026-12-07T00:00:00Z",
        ),
    }
)

NormativePackDescriptor = NormativePackDescriptorRecord


class TenantPackPinsUnresolvedError(RuntimeError):
    """The tenant's pack pins could not be read or verified.

    This is different from the tenant having no pins. Treating it as "no pins" would make the
    loader use the unpinned default pack version without anyone noticing.
    """


class NormativePackIntegrityError(VerticalPackValidationError):
    """Raised when a `Stratum-beta` pack fails schema, JCS SHA-256, or Ed25519 verification."""

    def __init__(
        self,
        detail: str,
        code: VerticalPackValidationErrorCode = VerticalPackValidationErrorCode.PACK_SCHEMA_VALIDATION_FAILED,
    ) -> None:
        super().__init__(code, detail)


def _is_exact_json_number(_checker: object, instance: object) -> bool:
    return isinstance(instance, (int, Decimal)) and not isinstance(instance, bool)


_DECIMAL_TYPE_CHECKER = Draft202012Validator.TYPE_CHECKER.redefine("number", _is_exact_json_number)
_DecimalDraft202012Validator = jsonschema.validators.extend(
    Draft202012Validator,
    type_checker=_DECIMAL_TYPE_CHECKER,
)

_SHA256_HEX_PATTERN = "^[0-9a-f]{64}$"
_HEX128_PATTERN = "^[0-9a-f]{128}$"
_SEMVER_PATTERN = r"^(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)$"
_SLUG_RE = re.compile(r"\A[a-z][a-z0-9_]{2,63}\Z", re.ASCII)

_PACK_SCHEMAS: dict[str, dict[str, object]] = {
    "pack_manifest.json": {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "type": "object",
        "required": [
            "schema_version",
            "vertical_slug",
            "pack_semver",
            "vertical_extensions",
            "linker_profile",
            "declarative_formulas",
            "declarative_decision_tables",
            "adaptive_ui_panels",
            "subpack_digest_rules",
            "registered_component_files",
            "pack_jcs_sha256",
            "signer_key_id",
            "ed25519_sig_hex",
        ],
        "properties": {
            "schema_version": {"const": STRATUM_BETA_PACK_SCHEMA_VERSION_V2},
            "vertical_slug": {"type": "string", "minLength": 3},
            "pack_semver": {"type": "string", "pattern": _SEMVER_PATTERN},
            "vertical_extensions": {"type": "object"},
            "linker_profile": {"type": "object"},
            "declarative_formulas": {"type": "array"},
            "declarative_decision_tables": {"type": "array"},
            "declared_unit_symbols": {"type": "array", "items": {"type": "string"}},
            "adaptive_ui_panels": {"type": "array"},
            "subpack_digest_rules": {"type": "array"},
            "registered_component_files": {
                "type": "array",
                "minItems": 3,
                "items": {
                    "type": "object",
                    "required": ["filename", "dataset_sha256", "is_mandatory"],
                    "properties": {
                        "filename": {"type": "string", "minLength": 1},
                        "dataset_sha256": {"type": "string", "pattern": _SHA256_HEX_PATTERN},
                        "is_mandatory": {"type": "boolean"},
                    },
                    "additionalProperties": False,
                },
            },
            "pack_jcs_sha256": {"type": "string", "pattern": _SHA256_HEX_PATTERN},
            "signer_key_id": {"type": "string", "minLength": 1},
            "ed25519_sig_hex": {"type": "string", "pattern": _HEX128_PATTERN},
        },
        "additionalProperties": False,
    },
    "physics_and_lexicon.json": {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "type": "object",
        "required": [
            "schema_version",
            "vertical_slug",
            "dataset_sha256",
            "global_policy_attributes",
            "material_preference_order",
            "physics_constants",
            "unit_conversions",
            "material_nodes",
            "fluid_nodes",
            "fluid_compatibility_rules",
            "auto_synonym_policy",
            "generic_brochure_headers",
            "surface_rules",
            "cross_standard_translations",
            "universal_synonyms",
            "material_upgrade_edges",
        ],
        "properties": {
            "schema_version": {"const": "stratum_beta.physics_and_lexicon.v2"},
            "vertical_slug": {"type": "string", "minLength": 1},
            "pack_semver": {"type": "string", "pattern": _SEMVER_PATTERN},
            "dataset_sha256": {"type": "string", "pattern": _SHA256_HEX_PATTERN},
            "global_policy_attributes": {"type": "array", "items": {"type": "string"}},
            "material_preference_order": {"type": "array", "items": {"type": "string"}},
            "physics_constants": {
                "type": "object",
                "required": ["standard_atm_pressure_bar", "kelvin_offset", "mpa_per_bar"],
            },
            "unit_conversions": {"type": "array", "minItems": 1},
            "material_nodes": {"type": "array", "minItems": 1},
            "fluid_nodes": {"type": "array", "minItems": 1},
            "fluid_compatibility_rules": {"type": "array"},
            "auto_synonym_policy": {"type": "object"},
            "generic_brochure_headers": {"type": "object"},
            "surface_rules": {"type": "array"},
            "cross_standard_translations": {"type": "array"},
            "universal_synonyms": {"type": "array"},
            "material_upgrade_edges": {"type": "array"},
        },
        "additionalProperties": False,
    },
    "safety_standards.json": {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "type": "object",
        "required": [
            "schema_version",
            "vertical_slug",
            "dataset_sha256",
            "exact_kgf_cm2_to_bar",
            "pack_descriptors",
            "pt_curves",
            "chemical_species",
            "isocorrosion_bands",
            "shield_rules",
            "permeation_policies",
            "upgrade_edges",
            "clearance_policy",
            "flange_drillings",
            "pipe_schedules",
            "thread_specs",
            "statutory_poset",
            "kg_nodes",
            "kg_edges",
        ],
        "properties": {
            "schema_version": {"const": "stratum_beta.safety_standards.v2"},
            "vertical_slug": {"type": "string", "minLength": 1},
            "pack_semver": {"type": "string", "pattern": _SEMVER_PATTERN},
            "dataset_sha256": {"type": "string", "pattern": _SHA256_HEX_PATTERN},
            "exact_kgf_cm2_to_bar": {"type": "string"},
            "pack_descriptors": {
                "type": "array",
                "minItems": 1,
                "items": {
                    "type": "object",
                    "required": [
                        "pack_code",
                        "domain_label",
                        "title",
                        "bibliographic_citation",
                        "dataset_sha256",
                        "item_count",
                    ],
                },
            },
            "pt_curves": {"type": "object"},
            "chemical_species": {"type": "object"},
            "isocorrosion_bands": {"type": "array"},
            "shield_rules": {"type": "object"},
            "permeation_policies": {"type": "array"},
            "upgrade_edges": {"type": "array"},
            "clearance_policy": {"type": "object"},
            "flange_drillings": {"type": "array"},
            "pipe_schedules": {"type": "array"},
            "thread_specs": {"type": "array"},
            "statutory_poset": {"type": "object"},
            "kg_nodes": {"type": "array"},
            "kg_edges": {"type": "array"},
        },
        "additionalProperties": False,
    },
    "tax_and_kyc_standards.json": {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "type": "object",
        "required": [
            "schema_version",
            "vertical_slug",
            "dataset_sha256",
            "tax_id_validation_schemas",
            "currency_token_families",
            "tax_regime_rule_codes",
        ],
        "properties": {
            "schema_version": {"const": "stratum_beta.tax_and_kyc_standards.v2"},
            "vertical_slug": {"type": "string", "minLength": 1},
            "pack_semver": {"type": "string", "pattern": _SEMVER_PATTERN},
            "dataset_sha256": {"type": "string", "pattern": _SHA256_HEX_PATTERN},
            "tax_id_validation_schemas": {"type": "array", "minItems": 1},
            "currency_token_families": {"type": "array", "minItems": 1},
            "tax_regime_rule_codes": {"type": "array", "items": {"type": "string"}},
        },
        "additionalProperties": False,
    },
    "fluid_and_preferences.json": {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "type": "object",
        "required": [
            "schema_version",
            "vertical_slug",
            "dataset_sha256",
            "fluid_epistemic_profiles",
            "mixture_hazard_lexemes",
            "material_cost_tiers",
            "disjoint_connection_probes",
        ],
        "properties": {
            "schema_version": {"const": "stratum_beta.fluid_and_preferences.v2"},
            "vertical_slug": {"type": "string", "minLength": 1},
            "pack_semver": {"type": "string", "pattern": _SEMVER_PATTERN},
            "dataset_sha256": {"type": "string", "pattern": _SHA256_HEX_PATTERN},
            "fluid_epistemic_profiles": {"type": "array", "minItems": 1},
            "mixture_hazard_lexemes": {"type": "array", "minItems": 1},
            "material_cost_tiers": {"type": "array", "minItems": 1},
            "disjoint_connection_probes": {"type": "array", "minItems": 1},
        },
        "additionalProperties": False,
    },
    "precedent_miner_lexicon.json": {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "type": "object",
        "required": [
            "schema_version",
            "vertical_slug",
            "dataset_sha256",
            "min_distinct_cases",
            "disjoint_connection_pairs",
        ],
        "properties": {
            "schema_version": {"const": "stratum_beta.precedent_miner_lexicon.v2"},
            "vertical_slug": {"type": "string", "minLength": 1},
            "pack_semver": {"type": "string", "pattern": _SEMVER_PATTERN},
            "dataset_sha256": {"type": "string", "pattern": _SHA256_HEX_PATTERN},
            "min_distinct_cases": {"type": "integer", "minimum": 1},
            "disjoint_connection_pairs": {"type": "array"},
        },
        "additionalProperties": False,
    },
}

_COMPILED_VALIDATORS: dict[str, Draft202012Validator] = {
    fname: _DecimalDraft202012Validator(schema) for fname, schema in _PACK_SCHEMAS.items()
}


def _require_vertical_slug(vertical_slug: str) -> str:
    clean = (vertical_slug or "").strip()
    if not clean:
        raise ValueError("VERTICAL_SLUG_REQUIRED: explicit vertical_slug is required.")
    if "/" in clean or "\\" in clean or ".." in clean or not _SLUG_RE.match(clean):
        raise ValueError(f"Invalid normative vertical_slug: {vertical_slug!r}")
    return clean


def _normalize_for_jcs(value: object) -> JsonValue:
    """Converts exact `Decimal` numbers into decimal strings before RFC-8785 JCS hashing."""
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, Mapping):
        return {str(k): _normalize_for_jcs(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_normalize_for_jcs(v) for v in value]
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    return str(value)


def _compute_jcs_dataset_sha256(doc: Mapping[str, object]) -> str:
    body_without_sha = {
        str(k): _normalize_for_jcs(v)
        for k, v in doc.items()
        if k != "dataset_sha256"
    }
    canonical_bytes = canonicalize_jcs_bytes(body_without_sha)
    return hashlib.sha256(canonical_bytes).hexdigest()


def _compute_manifest_pack_jcs_sha256(doc: Mapping[str, object]) -> str:
    body_without_sig = {
        str(k): _normalize_for_jcs(v)
        for k, v in doc.items()
        if k not in ("pack_jcs_sha256", "signer_key_id", "ed25519_sig_hex")
    }
    canonical_bytes = canonicalize_jcs_bytes(body_without_sig)
    return hashlib.sha256(canonical_bytes).hexdigest()


def _as_dict(value: object, label: str) -> dict[str, object]:
    if not isinstance(value, Mapping):
        raise NormativePackIntegrityError(f"Expected JSON object for {label}, got {type(value).__name__}.")
    return {str(k): v for k, v in value.items()}


def _as_list(value: object, label: str) -> list[object]:
    if not isinstance(value, list):
        raise NormativePackIntegrityError(f"Expected JSON array for {label}, got {type(value).__name__}.")
    return list(value)


def _opt_dec(val: object) -> Decimal | None:
    if val is None:
        return None
    if isinstance(val, bool) or isinstance(val, float):
        raise TypeError(f"Exact Decimal required, got {type(val).__name__}.")
    return val if isinstance(val, Decimal) else Decimal(str(val))


def _hydrate_mechanical_conn(raw: Mapping[str, object]) -> MechanicalConnectionSpec:
    return MechanicalConnectionSpec(
        connection_kind=ConnectionKind(str(raw["connection_kind"])),
        norm_standard=str(raw["norm_standard"]),
        nominal_dn=int(str(raw["nominal_dn"])),
        rating_or_table_code=str(raw["rating_or_table_code"]),
        facing_or_thread_form=FlangeFacingOrThreadForm(str(raw["facing_or_thread_form"])),
        schedule_code=str(raw["schedule_code"]) if raw.get("schedule_code") is not None else None,
        flange_material_code=str(raw.get("flange_material_code", "")),
        nozzle_liner_radial_mm=Decimal(str(raw.get("nozzle_liner_radial_mm", "0.00"))),
        weld_bead_radial_mm=_opt_dec(raw.get("weld_bead_radial_mm")),
        nozzle_standoff_length_mm=_opt_dec(raw.get("nozzle_standoff_length_mm")),
    )


@dataclass(frozen=True, slots=True)
class HydratedSafetyStandardsTables:
    """Typed deeply-immutable domain objects hydrated from `safety_standards.json` + `pack_manifest.json`."""

    dataset_sha256: str
    exact_kgf_cm2_to_bar: Decimal
    pack_descriptors: tuple[NormativePackDescriptorRecord, ...]
    pt_curves: Mapping[str, NormativeDeratingCurve]
    flat_glass_steam_modifier_rules: tuple[DeclarativeModifierRule, ...]
    chemical_species: Mapping[str, ChemicalSpeciesNode]
    isocorrosion_bands: tuple[IsocorrosionEnvelopeBand, ...]
    shield_rules: Mapping[str, BoundaryShieldRule]
    permeation_policies: tuple[PermeationBarrierPolicy, ...]
    upgrade_edges: tuple[GuardedMaterialUpgradeEdge, ...]
    clearance_policy: ClearancePolicyDefaults
    flange_drillings: tuple[NormativeFlangeDrillingRow, ...]
    pipe_schedules: tuple[PipeScheduleBoreSpec, ...]
    thread_specs: tuple[ThreadGeometrySpec, ...]
    statutory_poset: StatutoryPosetRuleset
    kg_nodes: tuple[tuple[str, str, str, Decimal | None, int | None], ...]
    kg_edges: tuple[tuple[str, str, str, str], ...]


@dataclass(frozen=True, slots=True)
class HydratedFluidAndPreferenceTables:
    """Typed immutable domain objects hydrated from `fluid_and_preferences.json`."""

    dataset_sha256: str
    fluid_epistemic_profiles: tuple[FluidEpistemicProfile, ...]
    mixture_hazard_lexemes: tuple[MixtureHazardLexeme, ...]
    material_cost_tiers: tuple[MaterialCostProxyTier, ...]
    disjoint_connection_probes: tuple[DisjointConnectionProbePair, ...]


class JsonNormativeStandardsPackAdapter(NormativeStandardsPackPort):
    """Driven Adapter implementing `NormativeStandardsPackPort` over signed `stratum-beta-pack/v2` JSON packs."""

    def __init__(
        self,
        packs_root_dir: Path | None = None,
        *,
        trusted_signing_keys: Mapping[str, PlatformPackSigningKeyRecord] | None = None,
        tenant_pack_pins_by_tenant: Mapping[UUID, tuple[StratumBetaPackPin, ...]] | None = None,
        tenant_pack_pin_resolver: Callable[[UUID], tuple[StratumBetaPackPin, ...]] | None = None,
    ) -> None:
        self._packs_root = packs_root_dir if packs_root_dir is not None else DEFAULT_NORMATIVE_PACKS_ROOT
        self._trusted_signing_keys: Mapping[str, PlatformPackSigningKeyRecord] = (
            MappingProxyType(dict(trusted_signing_keys))
            if trusted_signing_keys is not None
            else _DEFAULT_TRUST_ROOT_KEYS
        )
        self._tenant_pins_by_tenant: Mapping[UUID, tuple[StratumBetaPackPin, ...]] = (
            MappingProxyType(dict(tenant_pack_pins_by_tenant))
            if tenant_pack_pins_by_tenant is not None
            else MappingProxyType({})
        )
        self._tenant_pin_resolver = tenant_pack_pin_resolver
        self._raw_cache_by_digest: dict[tuple[str, str], JsonObject] = {}
        self._digest_by_file_key: dict[tuple[str, str, str], str] = {}
        self._manifest_cache: dict[tuple[str, str], dict[str, object]] = {}
        self._envelope_cache: dict[tuple[str, str, str], SignedVerticalPackEnvelope] = {}
        self._safety_hydrated_cache: dict[tuple[str, str], HydratedSafetyStandardsTables] = {}
        self._fluid_hydrated_cache: dict[tuple[str, str], HydratedFluidAndPreferenceTables] = {}
        self._sanitizer_cache: dict[tuple[str, str], LexicalSanitizerPolicy] = {}

    def clear_cache(self) -> None:
        self._raw_cache_by_digest.clear()
        self._digest_by_file_key.clear()
        self._manifest_cache.clear()
        self._envelope_cache.clear()
        self._safety_hydrated_cache.clear()
        self._fluid_hydrated_cache.clear()
        self._sanitizer_cache.clear()

    def _validate_with_schema(self, filename: str, parsed: Mapping[str, object]) -> None:
        validator = _COMPILED_VALIDATORS.get(filename)
        if validator is None:
            raise KeyError(f"No Draft 2020-12 JSON schema registered for pack file '{filename}'.")
        errors = sorted(validator.iter_errors(parsed), key=lambda e: list(e.absolute_path))
        if errors:
            first = errors[0]
            path_str = ".".join(str(p) for p in first.absolute_path) or "<root>"
            raise NormativePackIntegrityError(
                f"Schema validation failed for '{filename}' at '{path_str}': {first.message}",
                VerticalPackValidationErrorCode.PACK_SCHEMA_VALIDATION_FAILED,
            )

    def _resolve_active_context_tenant_id(self) -> UUID | None:
        exec_ctx = get_current_tenant_execution_context()
        if exec_ctx is not None:
            return exec_ctx.tenant_id.value
        trace_ctx = get_active_trace_context()
        if trace_ctx is not None and trace_ctx.tenant_id is not None:
            return trace_ctx.tenant_id
        return None

    def _resolve_tenant_bound_semver(self, clean_slug: str) -> str | None:
        tid = self._resolve_active_context_tenant_id()
        if tid is None:
            return None
        pins = self._tenant_pins_by_tenant.get(tid)
        if not pins and self._tenant_pin_resolver is not None:
            try:
                pins = self._tenant_pin_resolver(tid)
            except TenantPackPinsUnresolvedError:
                raise
            except Exception:
                pins = ()
        for pin in pins or ():
            if pin.vertical_slug == clean_slug and pin.pack_semver.strip():
                return pin.pack_semver.strip()
        return None

    def _resolve_pack_directory(
        self,
        clean_slug: str,
        *,
        expected_semver: str | None = None,
    ) -> Path:
        slug_dir = self._packs_root / clean_slug
        req_semver = (expected_semver or "").strip() or self._resolve_tenant_bound_semver(clean_slug)
        if req_semver:
            if "/" in req_semver or "\\" in req_semver or ".." in req_semver:
                raise NormativePackIntegrityError(
                    f"Invalid pack_semver path token '{req_semver}'.",
                    VerticalPackValidationErrorCode.PACK_SCHEMA_VALIDATION_FAILED,
                )
            for cand_dir in (
                slug_dir / f"v{req_semver}",
                slug_dir / "versions" / req_semver,
                slug_dir / req_semver,
            ):
                if (cand_dir / "pack_manifest.json").is_file():
                    return cand_dir
        return slug_dir

    def _discover_version_directories_for_slug(self, clean_slug: str) -> tuple[Path, ...]:
        slug_dir = self._packs_root / clean_slug
        if not slug_dir.is_dir():
            return ()
        dirs: list[Path] = []
        if (slug_dir / "pack_manifest.json").is_file():
            dirs.append(slug_dir)
        for child in sorted(slug_dir.iterdir()):
            if not child.is_dir() or child.name.startswith("."):
                continue
            if child.name == "versions":
                for vchild in sorted(child.iterdir()):
                    if vchild.is_dir() and (vchild / "pack_manifest.json").is_file():
                        dirs.append(vchild)
            elif (child / "pack_manifest.json").is_file():
                dirs.append(child)
        return tuple(dirs)

    def list_available_vertical_packs(self) -> tuple[SignedVerticalPackEnvelope, ...]:
        """Discovers and cryptographically verifies all on-disk `(vertical_slug, pack_semver)` packs (`FR-06`)."""
        if not self._packs_root.is_dir():
            return ()
        envelopes: list[SignedVerticalPackEnvelope] = []
        seen_keys: set[tuple[str, str]] = set()
        for slug_dir in sorted(self._packs_root.iterdir()):
            if not slug_dir.is_dir() or slug_dir.name.startswith(".") or not _SLUG_RE.match(slug_dir.name):
                continue
            clean_slug = slug_dir.name
            for ver_dir in self._discover_version_directories_for_slug(clean_slug):
                raw_manifest = json.loads(
                    (ver_dir / "pack_manifest.json").read_text(encoding="utf-8"),
                    parse_float=Decimal,
                )
                if not isinstance(raw_manifest, Mapping):
                    continue
                sem = str(raw_manifest.get("pack_semver") or "").strip()
                if not sem or (clean_slug, sem) in seen_keys:
                    continue
                env = self.load_signed_pack_envelope(vertical_slug=clean_slug, pack_semver=sem)
                seen_keys.add((clean_slug, env.pack_semver))
                envelopes.append(env)

        def _semver_sort_key(e: SignedVerticalPackEnvelope) -> tuple[str, tuple[int, ...]]:
            parts = tuple(int(x) for x in e.pack_semver.split(".") if x.isdigit())
            return (e.vertical_slug, parts)

        return tuple(sorted(envelopes, key=_semver_sort_key))

    def _load_and_verify_manifest(
        self,
        vertical_slug: str,
        *,
        expected_semver: str | None = None,
    ) -> dict[str, object]:
        clean_slug = _require_vertical_slug(vertical_slug)
        eff_semver = (expected_semver or "").strip() or self._resolve_tenant_bound_semver(clean_slug)
        if eff_semver and (clean_slug, eff_semver) in self._manifest_cache:
            return self._manifest_cache[(clean_slug, eff_semver)]
        pack_dir = self._resolve_pack_directory(clean_slug, expected_semver=eff_semver)
        manifest_path = pack_dir / "pack_manifest.json"
        if not manifest_path.is_file():
            raise FileNotFoundError(f"Missing Stratum-beta v2 pack_manifest.json: {manifest_path}")

        raw_text = manifest_path.read_text(encoding="utf-8")
        try:
            parsed_obj = json.loads(raw_text, parse_float=Decimal)
        except Exception as exc:
            raise NormativePackIntegrityError(
                f"Invalid JSON in '{manifest_path.name}': {exc}",
                VerticalPackValidationErrorCode.PACK_SCHEMA_VALIDATION_FAILED,
            ) from exc

        parsed = _as_dict(parsed_obj, "pack_manifest.json")
        self._validate_with_schema("pack_manifest.json", parsed)

        if str(parsed["vertical_slug"]) != clean_slug:
            raise NormativePackIntegrityError(
                f"Vertical slug mismatch in 'pack_manifest.json': expected '{clean_slug}', got '{parsed['vertical_slug']}'.",
                VerticalPackValidationErrorCode.PACK_SCHEMA_VALIDATION_FAILED,
            )

        actual_semver = str(parsed["pack_semver"])
        if eff_semver is not None and eff_semver and actual_semver != eff_semver:
            raise NormativePackIntegrityError(
                f"Pack semver mismatch for '{clean_slug}': requested '{eff_semver}', found '{actual_semver}'.",
                VerticalPackValidationErrorCode.PACK_SCHEMA_VALIDATION_FAILED,
            )

        declared_jcs = str(parsed["pack_jcs_sha256"])
        computed_jcs = _compute_manifest_pack_jcs_sha256(parsed)
        if computed_jcs != declared_jcs:
            raise NormativePackIntegrityError(
                f"pack_manifest.json JCS SHA-256 mismatch for '{clean_slug}': "
                f"declared={declared_jcs} != computed={computed_jcs}.",
                VerticalPackValidationErrorCode.PACK_JCS_DIGEST_MISMATCH,
            )

        signer_key_id = str(parsed["signer_key_id"])
        sig_hex = str(parsed["ed25519_sig_hex"])
        key_rec = self._trusted_signing_keys.get(signer_key_id)
        if (
            key_rec is None
            or key_rec.lifecycle_state is PlatformSigningKeyLifecycleState.COMPROMISED_REVOKED
            or key_rec.compromised_revoked_at_utc is not None
            or key_rec.lifecycle_state
            not in (
                PlatformSigningKeyLifecycleState.ACTIVE,
                PlatformSigningKeyLifecycleState.RETIRED_VALID_FOR_HISTORY,
            )
        ):
            raise NormativePackIntegrityError(
                f"Signing key '{signer_key_id}' is unknown, revoked, or compromised.",
                VerticalPackValidationErrorCode.PACK_KEY_COMPROMISED_OR_UNKNOWN,
            )
        if key_rec.key_role_scope != STRATUM_BETA_SIGNING_KEY_ROLE_SCOPE:
            raise NormativePackIntegrityError(
                f"Signing key '{signer_key_id}' has forbidden key_role_scope='{key_rec.key_role_scope}'.",
                VerticalPackValidationErrorCode.PACK_KEY_SCOPE_FORBIDDEN,
            )

        reg_entries: list[ComponentFileDigestEntry] = []
        seen_files: set[str] = set()
        for raw_entry in _as_list(parsed["registered_component_files"], "registered_component_files"):
            ed = _as_dict(raw_entry, "registered_component_files[]")
            fname = str(ed["filename"])
            if fname not in ALLOWED_PACK_COMPONENT_FILES:
                raise NormativePackIntegrityError(
                    f"Component file '{fname}' is outside ALLOWED_PACK_COMPONENT_FILES.",
                    VerticalPackValidationErrorCode.PACK_SCHEMA_VALIDATION_FAILED,
                )
            seen_files.add(fname)
            reg_entries.append(
                ComponentFileDigestEntry(
                    filename=fname,
                    dataset_sha256=str(ed["dataset_sha256"]),
                    is_mandatory=bool(ed["is_mandatory"]),
                )
            )
        for mandatory_name in MANDATORY_PACK_COMPONENT_FILES:
            if mandatory_name not in seen_files:
                raise NormativePackIntegrityError(
                    f"pack_manifest.json for '{clean_slug}' omits mandatory component '{mandatory_name}'.",
                    VerticalPackValidationErrorCode.PACK_SCHEMA_VALIDATION_FAILED,
                )

        signable_bytes = build_pack_signable_jcs_bytes(
            schema_version=str(parsed["schema_version"]),
            vertical_slug=clean_slug,
            pack_semver=actual_semver,
            signer_key_id=signer_key_id,
            pack_jcs_sha256=declared_jcs,
            component_files=tuple(reg_entries),
        )
        doubled_sha_digest = hashlib.sha256(signable_bytes).digest()
        if ed25519_verify_raw_hex(key_rec.public_key_hex, doubled_sha_digest, sig_hex):
            raise NormativePackIntegrityError(
                f"Doubled-SHA256 signature rejected on Stratum-beta pack '{clean_slug}@{actual_semver}'.",
                VerticalPackValidationErrorCode.PACK_SIGNATURE_DOUBLED_SHA256_FORBIDDEN,
            )
        if not ed25519_verify_raw_hex(key_rec.public_key_hex, signable_bytes, sig_hex):
            raise NormativePackIntegrityError(
                f"Ed25519 signature verification failed on Stratum-beta pack '{clean_slug}@{actual_semver}'.",
                VerticalPackValidationErrorCode.PACK_SIGNATURE_INVALID,
            )

        self._manifest_cache[(clean_slug, actual_semver)] = parsed
        return parsed

    def _load_and_verify_json_pack(
        self,
        vertical_slug: str,
        filename: str,
        *,
        pack_semver: str | None = None,
    ) -> JsonObject:
        clean_slug = _require_vertical_slug(vertical_slug)
        manifest = self._load_and_verify_manifest(clean_slug, expected_semver=pack_semver)
        manifest_semver = str(manifest["pack_semver"])

        reg_map: dict[str, ComponentFileDigestEntry] = {}
        for raw_entry in _as_list(manifest["registered_component_files"], "registered_component_files"):
            ed = _as_dict(raw_entry, "registered_component_files[]")
            reg_map[str(ed["filename"])] = ComponentFileDigestEntry(
                filename=str(ed["filename"]),
                dataset_sha256=str(ed["dataset_sha256"]),
                is_mandatory=bool(ed["is_mandatory"]),
            )
        reg_entry = reg_map.get(filename)
        if reg_entry is None:
            raise FileNotFoundError(
                f"Component file '{filename}' is not registered in pack_manifest.json for '{clean_slug}'."
            )

        file_key = (clean_slug, manifest_semver, filename)
        cached_sha = self._digest_by_file_key.get(file_key)
        if cached_sha is not None:
            cached_doc = self._raw_cache_by_digest.get((clean_slug, cached_sha))
            if cached_doc is not None:
                return cached_doc

        pack_dir = self._resolve_pack_directory(clean_slug, expected_semver=manifest_semver)
        pack_path = pack_dir / filename
        if not pack_path.is_file():
            raise FileNotFoundError(f"Missing Stratum-beta normative JSON pack: {pack_path}")

        raw_text = pack_path.read_text(encoding="utf-8")
        parsed_obj = json.loads(raw_text, parse_float=Decimal)
        parsed = _as_dict(parsed_obj, filename)
        self._validate_with_schema(filename, parsed)

        if str(parsed.get("vertical_slug")) != clean_slug:
            raise NormativePackIntegrityError(
                f"Vertical slug mismatch in '{pack_path.name}': expected '{clean_slug}', got '{parsed.get('vertical_slug')}'.",
                VerticalPackValidationErrorCode.PACK_SCHEMA_VALIDATION_FAILED,
            )

        declared_sha = str(parsed["dataset_sha256"])
        computed_sha = _compute_jcs_dataset_sha256(parsed)
        if computed_sha != declared_sha or declared_sha != reg_entry.dataset_sha256:
            raise NormativePackIntegrityError(
                f"RFC-8785 JCS SHA-256 mismatch for '{pack_path.name}': "
                f"declared={declared_sha}, computed={computed_sha}, manifest={reg_entry.dataset_sha256}.",
                VerticalPackValidationErrorCode.PACK_COMPONENT_HASH_MISMATCH,
            )

        doc_obj: JsonObject = parsed  # type: ignore[assignment]
        self._raw_cache_by_digest[(clean_slug, declared_sha)] = doc_obj
        self._digest_by_file_key[file_key] = declared_sha
        return doc_obj

    def load_signed_pack_envelope(
        self,
        *,
        vertical_slug: str,
        pack_semver: str,
    ) -> SignedVerticalPackEnvelope:
        clean_slug = _require_vertical_slug(vertical_slug)
        manifest = self._load_and_verify_manifest(clean_slug, expected_semver=pack_semver)
        actual_semver = str(manifest["pack_semver"])
        pack_jcs_sha = str(manifest["pack_jcs_sha256"])
        cache_key = (clean_slug, actual_semver, pack_jcs_sha)
        cached = self._envelope_cache.get(cache_key)
        if cached is not None:
            return cached

        reg_entries: list[ComponentFileDigestEntry] = []
        for raw_entry in _as_list(manifest["registered_component_files"], "registered_component_files"):
            ed = _as_dict(raw_entry, "registered_component_files[]")
            fname = str(ed["filename"])
            reg_entries.append(
                ComponentFileDigestEntry(
                    filename=fname,
                    dataset_sha256=str(ed["dataset_sha256"]),
                    is_mandatory=bool(ed["is_mandatory"]),
                )
            )
            self._load_and_verify_json_pack(clean_slug, fname, pack_semver=actual_semver)

        phys_raw = self.load_physics_and_lexicon_pack(clean_slug, pack_semver=actual_semver)
        linker_profile = _as_dict(manifest["linker_profile"], "linker_profile")
        formula_defs = _as_list(manifest["declarative_formulas"], "declarative_formulas")
        table_defs = _as_list(manifest["declarative_decision_tables"], "declarative_decision_tables")
        unit_rows = _as_list(phys_raw.get("unit_conversions", []), "unit_conversions")
        unit_symbols = tuple(
            sorted(
                {
                    str(_as_dict(u, "unit_conversions[]").get("source_unit", "")).strip()
                    for u in unit_rows
                    if str(_as_dict(u, "unit_conversions[]").get("source_unit", "")).strip()
                }
                | {str(u).strip() for u in (manifest.get("declared_unit_symbols") or []) if str(u).strip()}
            )
        )
        ext_map = _as_dict(manifest["vertical_extensions"], "vertical_extensions")
        ext_keys = tuple(sorted(ext_map.keys()))

        formula_codes = tuple(
            str(_as_dict(f, "declarative_formulas[]")["formula_code"]) for f in formula_defs
        )
        dt_ids_from_tables = tuple(
            str(_as_dict(t, "declarative_decision_tables[]")["table_id"]) for t in table_defs
        )
        expected_dt_ids = tuple(
            str(x) for x in _as_list(linker_profile.get("expected_decision_table_ids", []), "expected_decision_table_ids")
        )
        known_ref_ids = set(formula_codes) | set(dt_ids_from_tables) | set(expected_dt_ids)

        panels: list[AdaptiveProgressivePanelDescriptor] = []
        for raw_p in _as_list(manifest["adaptive_ui_panels"], "adaptive_ui_panels"):
            pd = _as_dict(raw_p, "adaptive_ui_panels[]")
            ref_id = str(pd["formula_or_table_ref_id"]) if pd.get("formula_or_table_ref_id") is not None else None
            panel = AdaptiveProgressivePanelDescriptor(
                panel_id=str(pd["panel_id"]),
                widget_kind=AdaptivePanelWidgetKind(str(pd["widget_kind"])),
                visibility_tier=PanelVisibilityTier(str(pd["visibility_tier"])),
                display_label=str(pd["display_label"]),
                activation_attribute_key=str(pd["activation_attribute_key"]),
                activation_expected_values=tuple(str(v) for v in _as_list(pd["activation_expected_values"], "activation_expected_values")),
                formula_or_table_ref_id=ref_id,
            )
            if ref_id is not None and ref_id not in known_ref_ids:
                raise NormativePackIntegrityError(
                    f"Adaptive UI panel '{panel.panel_id}' references unknown formula_or_table_ref_id '{ref_id}'.",
                    VerticalPackValidationErrorCode.UI_MANIFEST_UNRESOLVED_REF_ID,
                )
            panels.append(panel)

        pack_key = f"{clean_slug}@{actual_semver}"
        bindings: list[PackSymbolDigestBinding] = []
        for f_raw in formula_defs:
            fd = _as_dict(f_raw, "declarative_formulas[]")
            f_sha = hashlib.sha256(canonicalize_jcs_bytes(_normalize_for_jcs(fd))).hexdigest()
            bindings.append(
                PackSymbolDigestBinding(
                    pack_key=pack_key,
                    namespace_kind="FORMULA_ID",
                    symbol_id=str(fd["formula_code"]),
                    canonical_definition_sha256=f_sha,
                )
            )
        for t_raw in table_defs:
            td = _as_dict(t_raw, "declarative_decision_tables[]")
            t_sha = hashlib.sha256(canonicalize_jcs_bytes(_normalize_for_jcs(td))).hexdigest()
            bindings.append(
                PackSymbolDigestBinding(
                    pack_key=pack_key,
                    namespace_kind="DECISION_TABLE_ID",
                    symbol_id=str(td["table_id"]),
                    canonical_definition_sha256=t_sha,
                )
            )
        for u_raw in unit_rows:
            ud = _as_dict(u_raw, "unit_conversions[]")
            u_sym = str(ud.get("source_unit", "")).strip()
            if u_sym:
                u_sha = hashlib.sha256(canonicalize_jcs_bytes(_normalize_for_jcs(ud))).hexdigest()
                bindings.append(
                    PackSymbolDigestBinding(
                        pack_key=pack_key,
                        namespace_kind="UNIT_SYMBOL",
                        symbol_id=u_sym,
                        canonical_definition_sha256=u_sha,
                    )
                )
        for p_obj in panels:
            p_sha = hashlib.sha256(
                canonicalize_jcs_bytes(
                    {
                        "panel_id": p_obj.panel_id,
                        "widget_kind": p_obj.widget_kind.value,
                        "visibility_tier": p_obj.visibility_tier.value,
                        "display_label": p_obj.display_label,
                        "activation_attribute_key": p_obj.activation_attribute_key,
                        "activation_expected_values": list(p_obj.activation_expected_values),
                        "formula_or_table_ref_id": p_obj.formula_or_table_ref_id,
                    }
                )
            ).hexdigest()
            bindings.append(
                PackSymbolDigestBinding(
                    pack_key=pack_key,
                    namespace_kind="PANEL_ID",
                    symbol_id=p_obj.panel_id,
                    canonical_definition_sha256=p_sha,
                )
            )
        assert_disjoint_or_idempotent_pack_composition(tuple(bindings))

        envelope = SignedVerticalPackEnvelope(
            schema_version=str(manifest["schema_version"]),
            vertical_slug=clean_slug,
            pack_semver=actual_semver,
            pack_jcs_sha256=pack_jcs_sha,
            signer_key_id=str(manifest["signer_key_id"]),
            ed25519_sig_hex=str(manifest["ed25519_sig_hex"]),
            registered_component_files=tuple(reg_entries),
            vertical_extensions=ext_keys,
            adaptive_ui_panels=tuple(panels),
            declarative_formulas=formula_codes,
            declarative_decision_tables=dt_ids_from_tables,
            declared_unit_symbols=unit_symbols,
        )
        self._envelope_cache[cache_key] = envelope
        return envelope

    def load_physics_and_lexicon_pack(
        self,
        vertical_slug: str = "",
        *,
        pack_semver: str | None = None,
    ) -> JsonObject:
        return self._load_and_verify_json_pack(
            vertical_slug,
            "physics_and_lexicon.json",
            pack_semver=pack_semver,
        )

    def load_safety_standards_pack(
        self,
        vertical_slug: str = "",
        *,
        pack_semver: str | None = None,
    ) -> JsonObject:
        return self._load_and_verify_json_pack(
            vertical_slug,
            "safety_standards.json",
            pack_semver=pack_semver,
        )

    def load_tax_and_kyc_standards_pack(
        self,
        *,
        vertical_slug: str,
        pack_semver: str = "",
    ) -> JsonObject:
        return self._load_and_verify_json_pack(
            vertical_slug,
            "tax_and_kyc_standards.json",
            pack_semver=pack_semver.strip() or None,
        )

    def load_fluid_and_preferences_pack(
        self,
        vertical_slug: str = "",
        *,
        pack_semver: str | None = None,
    ) -> JsonObject | None:
        clean_slug = _require_vertical_slug(vertical_slug)
        manifest = self._load_and_verify_manifest(clean_slug, expected_semver=pack_semver)
        manifest_semver = str(manifest["pack_semver"])
        reg_names = {
            str(_as_dict(e, "registered_component_files[]")["filename"])
            for e in _as_list(manifest["registered_component_files"], "registered_component_files")
        }
        pack_dir = self._resolve_pack_directory(clean_slug, expected_semver=manifest_semver)
        pack_path = pack_dir / "fluid_and_preferences.json"
        if "fluid_and_preferences.json" not in reg_names and not pack_path.is_file():
            return None
        return self._load_and_verify_json_pack(
            clean_slug,
            "fluid_and_preferences.json",
            pack_semver=manifest_semver,
        )

    def load_precedent_miner_lexicon_pack(
        self,
        vertical_slug: str = "",
        *,
        pack_semver: str | None = None,
    ) -> JsonObject | None:
        clean_slug = _require_vertical_slug(vertical_slug)
        manifest = self._load_and_verify_manifest(clean_slug, expected_semver=pack_semver)
        manifest_semver = str(manifest["pack_semver"])
        reg_names = {
            str(_as_dict(e, "registered_component_files[]")["filename"])
            for e in _as_list(manifest["registered_component_files"], "registered_component_files")
        }
        pack_dir = self._resolve_pack_directory(clean_slug, expected_semver=manifest_semver)
        pack_path = pack_dir / "precedent_miner_lexicon.json"
        if "precedent_miner_lexicon.json" not in reg_names and not pack_path.is_file():
            return None
        return self._load_and_verify_json_pack(
            clean_slug,
            "precedent_miner_lexicon.json",
            pack_semver=manifest_semver,
        )

    def load_vertical_extension_payload(
        self,
        vertical_slug: str,
        *,
        pack_semver: str | None = None,
    ) -> dict[str, object]:
        clean_slug = _require_vertical_slug(vertical_slug)
        manifest = self._load_and_verify_manifest(clean_slug, expected_semver=pack_semver)
        exts = _as_dict(manifest.get("vertical_extensions", {}), "vertical_extensions")
        preferred_key = f"{clean_slug}_v1"
        if preferred_key in exts:
            return _as_dict(exts[preferred_key], preferred_key)
        for val in exts.values():
            if isinstance(val, Mapping):
                return {str(k): v for k, v in val.items()}
        return {}

    def list_pack_descriptors(
        self,
        vertical_slug: str = "",
        *,
        pack_semver: str | None = None,
    ) -> tuple[NormativePackDescriptorRecord, ...]:
        hydrated = self.load_hydrated_safety_standards_tables(vertical_slug, pack_semver=pack_semver)
        return hydrated.pack_descriptors

    def load_hydrated_safety_standards_tables(
        self,
        vertical_slug: str = "",
        *,
        pack_semver: str | None = None,
    ) -> HydratedSafetyStandardsTables:
        clean_slug = _require_vertical_slug(vertical_slug)
        manifest = self._load_and_verify_manifest(clean_slug, expected_semver=pack_semver)
        manifest_semver = str(manifest["pack_semver"])
        raw_obj = self.load_safety_standards_pack(clean_slug, pack_semver=manifest_semver)
        raw = _as_dict(raw_obj, "safety_standards.json")
        cache_key = (clean_slug, str(raw["dataset_sha256"]))
        cached = self._safety_hydrated_cache.get(cache_key)
        if cached is not None:
            return cached

        pt_curves: dict[str, NormativeDeratingCurve] = {}
        for cid, c_raw in _as_dict(raw["pt_curves"], "pt_curves").items():
            cdict = _as_dict(c_raw, f"pt_curves[{cid}]")
            knots = tuple(
                NormativePTKnot(
                    temp_c=Decimal(str(_as_dict(k, "knot")["temp_c"])),
                    p_max_bar_g=Decimal(str(_as_dict(k, "knot")["p_max_bar_g"])),
                )
                for k in _as_list(cdict["knots"], f"pt_curves[{cid}].knots")
            )
            pt_curves[str(cid)] = NormativeDeratingCurve(
                curve_id=str(cdict["curve_id"]),
                standard_code=str(cdict["standard_code"]),
                rating_class_key=str(cdict["rating_class_key"]),
                material_group_key=str(cdict["material_group_key"]),
                interpolation_mode=CurveInterpolationMode(str(cdict["interpolation_mode"])),
                p_min_bar_g=Decimal(str(cdict["p_min_bar_g"])),
                t_min_c=Decimal(str(cdict["t_min_c"])),
                t_max_c=Decimal(str(cdict["t_max_c"])),
                knots=knots,
                min_test_to_mawp_divisor=Decimal(str(cdict.get("min_test_to_mawp_divisor", "1.500"))),
                citation=str(cdict.get("citation", "")),
            )

        ext_payload = self.load_vertical_extension_payload(clean_slug, pack_semver=manifest_semver)
        raw_mod_rules = ext_payload.get("flat_glass_steam_modifier_rules", [])
        modifier_rules = tuple(
            DeclarativeModifierRule(
                rule_id=str(rd["rule_id"]),
                regime_key=str(rd["regime_key"]),
                modifier_code=str(rd["modifier_code"]),
                min_p_exclusive_bar_g=_opt_dec(rd.get("min_p_exclusive_bar_g")),
                min_t_exclusive_c=_opt_dec(rd.get("min_t_exclusive_c")),
                max_t_below_c=_opt_dec(rd.get("max_t_below_c")),
                applicable_scopes=tuple(str(s) for s in _as_list(rd.get("applicable_scopes", ["*"]), "applicable_scopes")),
                forbidden_scopes=tuple(str(s) for s in _as_list(rd.get("forbidden_scopes", []), "forbidden_scopes")),
                rationale=str(rd.get("rationale", "")),
            )
            for rd in (_as_dict(r, "modifier_rule") for r in _as_list(raw_mod_rules, "flat_glass_steam_modifier_rules"))
        )

        chemical_species: dict[str, ChemicalSpeciesNode] = {}
        for sid, s_raw in _as_dict(raw["chemical_species"], "chemical_species").items():
            sd = _as_dict(s_raw, f"chemical_species[{sid}]")
            chemical_species[str(sid)] = ChemicalSpeciesNode(
                species_id=str(sd["species_id"]),
                canonical_name=str(sd["canonical_name"]),
                cas_registry_number=str(sd["cas_registry_number"]),
                regime_flags=frozenset(str(f) for f in _as_list(sd.get("regime_flags", []), "regime_flags")),
            )

        isocorrosion_bands = tuple(
            IsocorrosionEnvelopeBand(
                band_id=str(bd["band_id"]),
                authority_tier=CorrosionAuthorityTier(str(bd["authority_tier"])),
                species_id=str(bd["species_id"]),
                material_code=str(bd["material_code"]),
                conc_min_pct=Decimal(str(bd["conc_min_pct"])),
                conc_max_pct=Decimal(str(bd["conc_max_pct"])),
                t_min_c=Decimal(str(bd["t_min_c"])),
                t_max_c=Decimal(str(bd["t_max_c"])),
                verdict_state=CorrosionVerdictState(str(bd["verdict_state"])),
                degradation_mechanism=str(bd["degradation_mechanism"]),
                guard_code=str(bd.get("guard_code", "NONE")),
                max_halide_ppm=_opt_dec(bd.get("max_halide_ppm")),
                max_h2s_partial_kpa=_opt_dec(bd.get("max_h2s_partial_kpa")),
                citation_ref=str(bd.get("citation_ref", "")),
            )
            for bd in (_as_dict(b, "band") for b in _as_list(raw["isocorrosion_bands"], "isocorrosion_bands"))
        )

        shield_rules: dict[str, BoundaryShieldRule] = {}
        for scode, sr_raw in _as_dict(raw["shield_rules"], "shield_rules").items():
            sr = _as_dict(sr_raw, f"shield_rules[{scode}]")
            shield_rules[str(scode)] = BoundaryShieldRule(
                shield_code=str(sr["shield_code"]),
                substituted_material_code=str(sr["substituted_material_code"]),
                bypassed_by_regime_tags=frozenset(
                    str(t) for t in _as_list(sr.get("bypassed_by_regime_tags", []), "bypassed_by_regime_tags")
                ),
                description=str(sr.get("description", "")),
            )

        permeation_policies = tuple(
            PermeationBarrierPolicy(
                policy_id=str(pd["policy_id"]),
                permeating_regime_tag=str(pd["permeating_regime_tag"]),
                lined_material_tags=frozenset(
                    str(t) for t in _as_list(pd.get("lined_material_tags", []), "lined_material_tags")
                ),
                min_barrier_thickness_mm=Decimal(str(pd["min_barrier_thickness_mm"])),
                onset_temp_c=Decimal(str(pd["onset_temp_c"])),
                degradation_mechanism=str(pd["degradation_mechanism"]),
                guard_code=str(pd["guard_code"]),
            )
            for pd in (_as_dict(p, "permeation_policy") for p in _as_list(raw["permeation_policies"], "permeation_policies"))
        )

        upgrade_edges = tuple(
            GuardedMaterialUpgradeEdge(
                wetted_role=str(ed["wetted_role"]),
                from_material_code=str(ed["from_material_code"]),
                to_material_code=str(ed["to_material_code"]),
                allowed_regime_flags=frozenset(
                    str(f) for f in _as_list(ed.get("allowed_regime_flags", []), "allowed_regime_flags")
                ),
                forbidden_regime_flags=frozenset(
                    str(f) for f in _as_list(ed.get("forbidden_regime_flags", []), "forbidden_regime_flags")
                ),
                step_cost_proxy_rank=int(str(ed.get("step_cost_proxy_rank", 1))),
            )
            for ed in (_as_dict(e, "upgrade_edge") for e in _as_list(raw["upgrade_edges"], "upgrade_edges"))
        )

        cp_raw = _as_dict(raw["clearance_policy"], "clearance_policy")
        clr_ext = _as_dict(ext_payload.get("clearance_extensions", {}), "clearance_extensions") if ext_payload.get("clearance_extensions") is not None else {}
        clearance_policy = ClearancePolicyDefaults(
            default_weld_bead_radial_mm=Decimal(str(cp_raw["default_weld_bead_radial_mm"])),
            default_min_radial_clearance_mm=Decimal(str(cp_raw["default_min_radial_clearance_mm"])),
            coaxial_radial_gap_min_mm=Decimal(
                str(cp_raw.get("coaxial_radial_gap_min_mm", clr_ext.get("coaxial_radial_gap_min_mm", "0.25")))
            ),
            coaxial_radial_gap_max_mm=Decimal(
                str(cp_raw.get("coaxial_radial_gap_max_mm", clr_ext.get("coaxial_radial_gap_max_mm", "1.00")))
            ),
            brittle_flange_materials=frozenset(
                str(m) for m in _as_list(cp_raw.get("brittle_flange_materials", []), "brittle_flange_materials")
            ),
        )

        flange_drillings = tuple(
            NormativeFlangeDrillingRow(
                norm_standard=str(fd["norm_standard"]),
                nominal_dn=int(str(fd["nominal_dn"])),
                nps_label=str(fd["nps_label"]),
                rating_or_table_code=str(fd["rating_or_table_code"]),
                default_facing=FlangeFacingOrThreadForm(str(fd["default_facing"])),
                flange_od_mm=Decimal(str(fd["flange_od_mm"])),
                pcd_mm=Decimal(str(fd["pcd_mm"])),
                bolt_count=int(str(fd["bolt_count"])),
                bolt_hole_dia_mm=Decimal(str(fd["bolt_hole_dia_mm"])),
                flange_thickness_mm=Decimal(str(fd["flange_thickness_mm"])),
                raised_face_height_mm=Decimal(str(fd.get("raised_face_height_mm", "0.00"))),
                rtj_ring_number=str(fd["rtj_ring_number"]) if fd.get("rtj_ring_number") is not None else None,
                citation=str(fd.get("citation", "")),
            )
            for fd in (_as_dict(f, "flange_drilling") for f in _as_list(raw["flange_drillings"], "flange_drillings"))
        )

        pipe_schedules = tuple(
            PipeScheduleBoreSpec(
                pipe_standard=str(sd["pipe_standard"]),
                nominal_dn=int(str(sd["nominal_dn"])),
                nps_label=str(sd["nps_label"]),
                schedule_code=str(sd["schedule_code"]),
                pipe_od_mm=Decimal(str(sd["pipe_od_mm"])),
                wall_thickness_mm=Decimal(str(sd["wall_thickness_mm"])),
                citation=str(sd.get("citation", "")),
            )
            for sd in (_as_dict(s, "pipe_schedule") for s in _as_list(raw["pipe_schedules"], "pipe_schedules"))
        )

        thread_specs = tuple(
            ThreadGeometrySpec(
                thread_standard=str(td["thread_standard"]),
                size_code=str(td["size_code"]),
                nominal_dn=int(str(td["nominal_dn"])),
                is_tapered=bool(td["is_tapered"]),
                flank_angle_deg=Decimal(str(td["flank_angle_deg"])),
                tpi_or_pitch_mm=Decimal(str(td["tpi_or_pitch_mm"])),
                major_od_mm=Decimal(str(td["major_od_mm"])),
                minor_clear_id_mm=Decimal(str(td["minor_clear_id_mm"])),
                citation=str(td.get("citation", "")),
            )
            for td in (_as_dict(t, "thread_spec") for t in _as_list(raw["thread_specs"], "thread_specs"))
        )

        sp_raw = _as_dict(raw["statutory_poset"], "statutory_poset")
        statutory_poset = StatutoryPosetRuleset(
            epl_dominance_rank={
                str(k): int(str(v))
                for k, v in _as_dict(sp_raw["epl_dominance_rank"], "epl_dominance_rank").items()
            },
            group_subsumption_closure={
                str(k): frozenset(str(x) for x in _as_list(vals, "group_subsumption_closure[]"))
                for k, vals in _as_dict(sp_raw["group_subsumption_closure"], "group_subsumption_closure").items()
            },
            temp_class_ceilings_c={
                str(k): Decimal(str(v))
                for k, v in _as_dict(sp_raw["temp_class_ceilings_c"], "temp_class_ceilings_c").items()
            },
            gas_to_group_lexicon={
                str(k): str(v)
                for k, v in _as_dict(sp_raw.get("gas_to_group_lexicon", {}), "gas_to_group_lexicon").items()
            },
            steam_statutory_jurisdictions=frozenset(
                str(j) for j in _as_list(sp_raw.get("steam_statutory_jurisdictions", []), "steam_statutory_jurisdictions")
            ),
            expiry_warning_window_days=int(str(sp_raw.get("expiry_warning_window_days", 60))),
            expiry_urgent_window_days=int(str(sp_raw.get("expiry_urgent_window_days", 30))),
        )

        kg_nodes = tuple(
            (
                str(nd["node_id"]),
                str(nd["node_kind"]),
                str(nd["display_label"]),
                _opt_dec(nd.get("numeric_ceiling")),
                int(str(nd["dominance_rank"])) if nd.get("dominance_rank") is not None else None,
            )
            for nd in (_as_dict(n, "kg_node") for n in _as_list(raw["kg_nodes"], "kg_nodes"))
        )
        kg_edges = tuple(
            (str(el[0]), str(el[1]), str(el[2]), str(el[3]))
            for el in (_as_list(e, "kg_edge") for e in _as_list(raw["kg_edges"], "kg_edges"))
        )

        # Verify declarative subpack digests using pack_manifest.json:subpack_digest_rules
        expected_subpack_shas: dict[str, str] = {}
        for raw_rule in _as_list(manifest.get("subpack_digest_rules", []), "subpack_digest_rules"):
            rule = _as_dict(raw_rule, "subpack_digest_rules[]")
            rule_file = str(rule["component_file"])
            sec_keys = [str(k) for k in _as_list(rule["json_section_keys"], "json_section_keys")]
            target_doc = raw if rule_file == "safety_standards.json" else _as_dict(
                self._load_and_verify_json_pack(clean_slug, rule_file, pack_semver=manifest_semver), rule_file
            )
            section_payload = {k: _normalize_for_jcs(target_doc[k]) for k in sec_keys}
            expected_subpack_shas[str(rule["pack_code"])] = hashlib.sha256(
                canonicalize_jcs_bytes(section_payload)
            ).hexdigest()

        descriptors: list[NormativePackDescriptorRecord] = []
        for raw_d in _as_list(raw["pack_descriptors"], "pack_descriptors"):
            dd = _as_dict(raw_d, "pack_descriptor")
            pcode = str(dd["pack_code"])
            declared_sub_sha = str(dd["dataset_sha256"])
            expected_sub = expected_subpack_shas.get(pcode)
            if expected_sub is not None and expected_sub != declared_sub_sha:
                raise NormativePackIntegrityError(
                    f"Sub-pack descriptor '{pcode}' SHA-256 mismatch: "
                    f"declared={declared_sub_sha} != computed={expected_sub}.",
                    VerticalPackValidationErrorCode.PACK_COMPONENT_HASH_MISMATCH,
                )
            descriptors.append(
                NormativePackDescriptorRecord(
                    pack_code=pcode,
                    domain_label=str(dd["domain_label"]),
                    title=str(dd["title"]),
                    bibliographic_citation=str(dd["bibliographic_citation"]),
                    dataset_sha256=declared_sub_sha,
                    item_count=int(str(dd["item_count"])),
                )
            )

        hydrated = HydratedSafetyStandardsTables(
            dataset_sha256=str(raw["dataset_sha256"]),
            exact_kgf_cm2_to_bar=Decimal(str(raw["exact_kgf_cm2_to_bar"])),
            pack_descriptors=tuple(descriptors),
            pt_curves=MappingProxyType(pt_curves),
            flat_glass_steam_modifier_rules=modifier_rules,
            chemical_species=MappingProxyType(chemical_species),
            isocorrosion_bands=isocorrosion_bands,
            shield_rules=MappingProxyType(shield_rules),
            permeation_policies=permeation_policies,
            upgrade_edges=upgrade_edges,
            clearance_policy=clearance_policy,
            flange_drillings=flange_drillings,
            pipe_schedules=pipe_schedules,
            thread_specs=thread_specs,
            statutory_poset=statutory_poset,
            kg_nodes=kg_nodes,
            kg_edges=kg_edges,
        )
        self._safety_hydrated_cache[cache_key] = hydrated
        return hydrated

    def load_hydrated_fluid_and_preference_tables(
        self,
        vertical_slug: str = "",
        *,
        pack_semver: str | None = None,
    ) -> HydratedFluidAndPreferenceTables:
        clean_slug = _require_vertical_slug(vertical_slug)
        raw_obj = self.load_fluid_and_preferences_pack(clean_slug, pack_semver=pack_semver)
        if raw_obj is None:
            return HydratedFluidAndPreferenceTables(
                dataset_sha256="",
                fluid_epistemic_profiles=(),
                mixture_hazard_lexemes=(),
                material_cost_tiers=(),
                disjoint_connection_probes=(),
            )
        raw = _as_dict(raw_obj, "fluid_and_preferences.json")
        cache_key = (clean_slug, str(raw["dataset_sha256"]))
        cached = self._fluid_hydrated_cache.get(cache_key)
        if cached is not None:
            return cached

        profiles = tuple(
            FluidEpistemicProfile(
                fluid_key=str(pd["fluid_key"]),
                epistemic_regime=FluidEpistemicRegimeKind(str(pd["epistemic_regime"])),
                species_id=str(pd["species_id"]) if pd.get("species_id") is not None else None,
                lexical_aliases=tuple(str(a) for a in _as_list(pd.get("lexical_aliases", []), "lexical_aliases")),
                allows_ambient_temp_default=bool(pd.get("allows_ambient_temp_default", False)),
                ambient_default_t_min_c=_opt_dec(pd.get("ambient_default_t_min_c")),
                ambient_default_t_max_c=_opt_dec(pd.get("ambient_default_t_max_c")),
                plausible_conc_min_pct=_opt_dec(pd.get("plausible_conc_min_pct")),
                plausible_conc_max_pct=_opt_dec(pd.get("plausible_conc_max_pct")),
                min_sg_across_plausible_box=_opt_dec(pd.get("min_sg_across_plausible_box")),
                citation_note=str(pd.get("citation_note", "")),
            )
            for pd in (_as_dict(p, "fluid_epistemic_profile") for p in _as_list(raw["fluid_epistemic_profiles"], "fluid_epistemic_profiles"))
        )

        lexemes = tuple(
            MixtureHazardLexeme(
                token_pattern=str(ld["token_pattern"]),
                implied_species_id=str(ld["implied_species_id"]) if ld.get("implied_species_id") is not None else None,
                implied_regime_flags=frozenset(
                    str(f) for f in _as_list(ld.get("implied_regime_flags", []), "implied_regime_flags")
                ),
                veto_probe_conc_pct=Decimal(str(ld["veto_probe_conc_pct"])),
                rationale_citation=str(ld.get("rationale_citation", "")),
            )
            for ld in (_as_dict(lx, "mixture_hazard_lexeme") for lx in _as_list(raw["mixture_hazard_lexemes"], "mixture_hazard_lexemes"))
        )

        cost_tiers = tuple(
            MaterialCostProxyTier(
                material_code=str(td["material_code"]),
                display_label=str(td["display_label"]),
                material_track_group=MaterialTrackGroup(str(td["material_track_group"])),
                cost_proxy_rank=int(str(td["cost_proxy_rank"])),
                material_lexorank=str(td["material_lexorank"]),
                lead_time_tier=LeadTimeTier(str(td["lead_time_tier"])),
                v2_material_multiplier_key=str(td["v2_material_multiplier_key"]),
            )
            for td in (_as_dict(t, "material_cost_tier") for t in _as_list(raw["material_cost_tiers"], "material_cost_tiers"))
        )

        probes = tuple(
            DisjointConnectionProbePair(
                probe_label=str(prd["probe_label"]),
                buyer_conn=_hydrate_mechanical_conn(_as_dict(prd["buyer_conn"], "buyer_conn")),
                instrument_conn=_hydrate_mechanical_conn(_as_dict(prd["instrument_conn"], "instrument_conn")),
            )
            for prd in (_as_dict(pr, "disjoint_connection_probe") for pr in _as_list(raw["disjoint_connection_probes"], "disjoint_connection_probes"))
        )

        hydrated = HydratedFluidAndPreferenceTables(
            dataset_sha256=str(raw["dataset_sha256"]),
            fluid_epistemic_profiles=profiles,
            mixture_hazard_lexemes=lexemes,
            material_cost_tiers=cost_tiers,
            disjoint_connection_probes=probes,
        )
        self._fluid_hydrated_cache[cache_key] = hydrated
        return hydrated

    def load_hydrated_precedent_sanitizer_policy(
        self,
        vertical_slug: str = "",
        *,
        pack_semver: str | None = None,
    ) -> LexicalSanitizerPolicy:
        clean_slug = _require_vertical_slug(vertical_slug)
        raw_obj = self.load_precedent_miner_lexicon_pack(clean_slug, pack_semver=pack_semver)
        ext_payload = self.load_vertical_extension_payload(clean_slug, pack_semver=pack_semver)
        miner_ext = (
            _as_dict(ext_payload.get("miner_domain_lexicon", {}), "miner_domain_lexicon")
            if ext_payload.get("miner_domain_lexicon") is not None
            else {}
        )
        raw = _as_dict(raw_obj, "precedent_miner_lexicon.json") if raw_obj is not None else {}
        sha_key = str(raw.get("dataset_sha256") or "NO_MINER_PACK")
        cache_key = (clean_slug, sha_key)
        cached = self._sanitizer_cache.get(cache_key)
        if cached is not None:
            return cached

        vessel_words = frozenset(
            str(w) for w in _as_list(miner_ext.get("vessel_location_words", []), "vessel_location_words")
        )
        sensing_words = frozenset(
            str(w) for w in _as_list(miner_ext.get("sensing_principle_words", []), "sensing_principle_words")
        )
        purged_aliases = frozenset(
            (str(pl[0]), str(pl[1]))
            for pl in (_as_list(pair, "purged_legacy_seed_aliases[]") for pair in _as_list(miner_ext.get("purged_legacy_seed_aliases", []), "purged_legacy_seed_aliases"))
        )
        disjoint_pairs = tuple(
            (str(pl[0]), str(pl[1]))
            for pl in (_as_list(pair, "disjoint_connection_pairs[]") for pair in _as_list(raw.get("disjoint_connection_pairs", []), "disjoint_connection_pairs"))
        )
        sov_families = frozenset(
            str(c) for c in _as_list(miner_ext.get("sovereign_family_codes", []), "sovereign_family_codes")
        )
        min_cases = int(str(raw.get("min_distinct_cases", 2)))

        policy = LexicalSanitizerPolicy(
            vessel_location_words=vessel_words,
            sensing_principle_words=sensing_words,
            purged_legacy_seed_aliases=purged_aliases,
            disjoint_connection_pairs=disjoint_pairs,
            sovereign_family_codes=sov_families,
            min_distinct_cases=min_cases,
        )
        self._sanitizer_cache[cache_key] = policy
        return policy

    async def load_verified_tenant_pack_pins_async(
        self,
        *,
        tenant_id: UUID,
    ) -> tuple[StratumBetaPackPin, ...]:
        def _resolve() -> tuple[StratumBetaPackPin, ...]:
            if self._tenant_pin_resolver is not None:
                pins = self._tenant_pin_resolver(tenant_id)
            else:
                pins = self._tenant_pins_by_tenant.get(tenant_id, ())
            verified: list[StratumBetaPackPin] = []
            for pin in pins:
                env = self.load_signed_pack_envelope(
                    vertical_slug=pin.vertical_slug,
                    pack_semver=pin.pack_semver,
                )
                if env.pack_jcs_sha256 != pin.pack_jcs_sha256:
                    raise NormativePackIntegrityError(
                        f"Tenant pack pin SHA-256 mismatch for '{pin.vertical_slug}@{pin.pack_semver}'.",
                        VerticalPackValidationErrorCode.PACK_JCS_DIGEST_MISMATCH,
                    )
                verified.append(pin)
            return tuple(verified)

        return await asyncio.to_thread(_resolve)

    async def load_pack_payload_json_async(
        self,
        *,
        vertical_slug: str,
        pack_semver: str,
        expected_pack_jcs_sha256: str,
    ) -> str:
        def _load_json() -> str:
            env = self.load_signed_pack_envelope(
                vertical_slug=vertical_slug,
                pack_semver=pack_semver,
            )
            if env.pack_jcs_sha256 != expected_pack_jcs_sha256:
                raise NormativePackIntegrityError(
                    f"Pack payload JCS SHA-256 mismatch for '{vertical_slug}@{pack_semver}': "
                    f"expected={expected_pack_jcs_sha256} != actual={env.pack_jcs_sha256}.",
                    VerticalPackValidationErrorCode.PACK_JCS_DIGEST_MISMATCH,
                )
            manifest = self._manifest_cache[(env.vertical_slug, env.pack_semver)]
            return json.dumps(_normalize_for_jcs(manifest), sort_keys=True, separators=(",", ":"))

        return await asyncio.to_thread(_load_json)

    async def load_adaptive_ui_panels_for_tenant_async(
        self,
        *,
        tenant_id: UUID,
    ) -> tuple[AdaptiveProgressivePanelDescriptor, ...]:
        pins = await self.load_verified_tenant_pack_pins_async(tenant_id=tenant_id)
        if not pins:
            raise NormativePackIntegrityError(
                f"Tenant '{tenant_id}' has no verified Stratum-beta pack pins bound.",
                VerticalPackValidationErrorCode.UNBOUND_VERTICAL_PACK_FORBIDDEN,
            )
        panels: list[AdaptiveProgressivePanelDescriptor] = []
        seen_ids: set[str] = set()
        for pin in pins:
            env = await asyncio.to_thread(
                self.load_signed_pack_envelope,
                vertical_slug=pin.vertical_slug,
                pack_semver=pin.pack_semver,
            )
            for p in env.adaptive_ui_panels:
                if p.panel_id not in seen_ids:
                    seen_ids.add(p.panel_id)
                    panels.append(p)
        return tuple(panels)


_DEFAULT_PACK_LOADER = JsonNormativeStandardsPackAdapter()


def get_default_normative_pack_loader() -> JsonNormativeStandardsPackAdapter:
    """Returns the shared process-wide immutable JSON normative pack loader."""
    return _DEFAULT_PACK_LOADER


def list_stratum_beta_pack_descriptors(
    vertical_slug: str = "",
) -> tuple[NormativePackDescriptorRecord, ...]:
    """Returns deterministic SHA-256 descriptors for the ratifiable `Stratum-beta` packs."""
    return _DEFAULT_PACK_LOADER.list_pack_descriptors(vertical_slug)


def build_flange_lookup_map(
    vertical_slug: str = "",
) -> dict[tuple[str, int, str], NormativeFlangeDrillingRow]:
    tables = _DEFAULT_PACK_LOADER.load_hydrated_safety_standards_tables(vertical_slug)
    return {
        (r.norm_standard.upper(), r.nominal_dn, r.rating_or_table_code.upper()): r
        for r in tables.flange_drillings
    }


def build_schedules_by_dn_map(
    vertical_slug: str = "",
) -> dict[int, tuple[PipeScheduleBoreSpec, ...]]:
    tables = _DEFAULT_PACK_LOADER.load_hydrated_safety_standards_tables(vertical_slug)
    grouped: dict[int, list[PipeScheduleBoreSpec]] = {}
    for sc in tables.pipe_schedules:
        grouped.setdefault(sc.nominal_dn, []).append(sc)
    return {dn: tuple(rows) for dn, rows in grouped.items()}


def build_thread_lookup_map(
    vertical_slug: str = "",
) -> dict[tuple[str, str], ThreadGeometrySpec]:
    tables = _DEFAULT_PACK_LOADER.load_hydrated_safety_standards_tables(vertical_slug)
    return {
        (t.thread_standard.upper(), t.size_code.upper()): t
        for t in tables.thread_specs
    }


def _is_explicit_cloud_environment() -> bool:
    if any(os.environ.get(marker, "").strip() for marker in CLOUD_ENV_MARKERS):
        return True
    if os.environ.get("APP_ENV", "").strip():
        return evaluate_is_cloud_environment(os.environ)
    return False


def _discover_local_precedent_miner_vertical_slug(packs_root: Path) -> str:
    candidates = (
        sorted(
            p.parent.name
            for p in packs_root.glob("*/precedent_miner_lexicon.json")
            if p.is_file()
        )
        if packs_root.is_dir()
        else []
    )
    if len(candidates) != 1:
        raise ValueError(
            "VERTICAL_SLUG_REQUIRED: explicit vertical_slug is required when normative packs cannot be uniquely discovered."
        )
    return candidates[0]


def _merge_local_stratum_gamma_sanitizer_overrides(
    base_policy: LexicalSanitizerPolicy,
    *,
    packs_root: Path,
) -> LexicalSanitizerPolicy:
    cartridges_root = packs_root.parent
    if not cartridges_root.is_dir():
        return base_policy

    purged_aliases = set(base_policy.purged_legacy_seed_aliases)
    sovereign_codes = set(base_policy.sovereign_family_codes)
    packs_root_resolved = packs_root.resolve()

    for child in sorted(cartridges_root.iterdir()):
        if not child.is_dir() or child.name.startswith("."):
            continue
        if child.resolve() == packs_root_resolved:
            continue

        rt_path = child / "runtime_policies.json"
        if rt_path.is_file():
            rt_doc = json.loads(rt_path.read_text(encoding="utf-8"))
            if isinstance(rt_doc, Mapping):
                overrides = rt_doc.get("precedent_sanitizer_overrides")
                if isinstance(overrides, Mapping):
                    raw_purged = overrides.get("purged_legacy_seed_aliases", ())
                    if isinstance(raw_purged, Sequence) and not isinstance(raw_purged, (str, bytes)):
                        for pair in raw_purged:
                            if (
                                isinstance(pair, Sequence)
                                and not isinstance(pair, (str, bytes))
                                and len(pair) >= 2
                            ):
                                alias_norm = " ".join(str(pair[0]).strip().upper().split())
                                ns_norm = str(pair[1]).strip().upper()
                                if alias_norm and ns_norm:
                                    purged_aliases.add((alias_norm, ns_norm))
                    raw_sov = overrides.get("sovereign_family_codes", ())
                    if isinstance(raw_sov, Sequence) and not isinstance(raw_sov, (str, bytes)):
                        for code in raw_sov:
                            clean_code = str(code).strip().upper()
                            if clean_code:
                                sovereign_codes.add(clean_code)

        fam_path = child / "families_ontology.json"
        if fam_path.is_file():
            fam_doc = json.loads(fam_path.read_text(encoding="utf-8"))
            if isinstance(fam_doc, Mapping):
                raw_fams = fam_doc.get("families", ())
                if isinstance(raw_fams, Sequence) and not isinstance(raw_fams, (str, bytes)):
                    for fam in raw_fams:
                        if isinstance(fam, Mapping):
                            fid = str(fam.get("family_id") or "").strip().upper()
                            if fid:
                                sovereign_codes.add(fid)

    return LexicalSanitizerPolicy(
        vessel_location_words=base_policy.vessel_location_words,
        sensing_principle_words=base_policy.sensing_principle_words,
        purged_legacy_seed_aliases=frozenset(purged_aliases),
        disjoint_connection_pairs=base_policy.disjoint_connection_pairs,
        sovereign_family_codes=frozenset(sovereign_codes),
        min_distinct_cases=base_policy.min_distinct_cases,
    )


def build_default_precedent_sanitizer_policy(
    vertical_slug: str = "",
) -> LexicalSanitizerPolicy:
    """Returns the `LexicalSanitizerPolicy` hydrated from `pack_manifest.json` + `precedent_miner_lexicon.json`."""
    is_cloud = _is_explicit_cloud_environment()
    clean_slug = (vertical_slug or "").strip()
    if not clean_slug:
        if is_cloud:
            return _DEFAULT_PACK_LOADER.load_hydrated_precedent_sanitizer_policy("")
        clean_slug = _discover_local_precedent_miner_vertical_slug(_DEFAULT_PACK_LOADER._packs_root)
    base_policy = _DEFAULT_PACK_LOADER.load_hydrated_precedent_sanitizer_policy(clean_slug)
    if is_cloud:
        return base_policy
    return _merge_local_stratum_gamma_sanitizer_overrides(
        base_policy,
        packs_root=_DEFAULT_PACK_LOADER._packs_root,
    )


def _match_classification_rules(
    *,
    vertical_slug: str,
    classification_rules: Mapping[str, object] | None,
    rule_bucket: str,
    text: str,
    output_key: str,
) -> str | None:
    rules = classification_rules
    if rules is None and vertical_slug.strip():
        ext = _DEFAULT_PACK_LOADER.load_vertical_extension_payload(vertical_slug)
        raw_rules = ext.get("family_classification_rules")
        if isinstance(raw_rules, Mapping):
            rules = {str(k): v for k, v in raw_rules.items()}
    if not rules:
        return None
    bucket = rules.get(rule_bucket)
    if not isinstance(bucket, Sequence) or isinstance(bucket, (str, bytes)):
        return None
    low = text.lower()
    for entry in bucket:
        if not isinstance(entry, Mapping):
            continue
        keywords = entry.get("keywords", ())
        if isinstance(keywords, Sequence) and not isinstance(keywords, (str, bytes)):
            if any(str(kw).lower() in low for kw in keywords if str(kw).strip()):
                val = entry.get(output_key)
                if val is not None:
                    return str(val)
    return None


def infer_family_default_material_track(
    display_title: str,
    morphology_archetype: str,
    *,
    option_labels: Sequence[str] = (),
    vertical_slug: str = "",
    classification_rules: Mapping[str, object] | None = None,
) -> FamilyDefaultMaterialTrack:
    """Data-driven material track classifier delegated to `vertical_extensions.<slug>_v1.family_classification_rules`."""
    _ = morphology_archetype
    joined_text = f"{display_title or ''} {' '.join(option_labels)}"
    matched = _match_classification_rules(
        vertical_slug=vertical_slug,
        classification_rules=classification_rules,
        rule_bucket="material_track",
        text=joined_text,
        output_key="track",
    )
    if matched and matched in FamilyDefaultMaterialTrack._value2member_map_:
        return FamilyDefaultMaterialTrack(matched)
    return FamilyDefaultMaterialTrack.INDUSTRIAL_SS_NATIVE


def infer_family_sensing_geometry_class(
    display_title: str,
    morphology_archetype: str,
    *,
    vertical_slug: str = "",
    classification_rules: Mapping[str, object] | None = None,
) -> SensingGeometryClass:
    """Data-driven sensing geometry classifier delegated to `vertical_extensions.<slug>_v1.family_classification_rules`."""
    _ = morphology_archetype
    matched = _match_classification_rules(
        vertical_slug=vertical_slug,
        classification_rules=classification_rules,
        rule_bucket="sensing_geometry",
        text=display_title or "",
        output_key="geometry",
    )
    if matched and matched in SensingGeometryClass._value2member_map_:
        return SensingGeometryClass(matched)
    return SensingGeometryClass.FLUSH_DIAPHRAGM_TRANSMITTER


def infer_application_archetype_code(
    display_title: str,
    morphology_archetype: str,
    *,
    vertical_slug: str = "",
    classification_rules: Mapping[str, object] | None = None,
) -> str:
    """Data-driven duty archetype classifier (`M3_ETO_QUESTIONNAIRE_SYSTEM` -> `MULTI_TANK_MONITORING_SYSTEM`)."""
    if morphology_archetype == "M3_ETO_QUESTIONNAIRE_SYSTEM":
        return "MULTI_TANK_MONITORING_SYSTEM"
    matched = _match_classification_rules(
        vertical_slug=vertical_slug,
        classification_rules=classification_rules,
        rule_bucket="application_archetype",
        text=display_title or "",
        output_key="archetype",
    )
    if matched:
        return matched
    return "GENERIC_INDUSTRIAL"


def _clean_hook_slug(raw: str) -> str:
    cleaned = re.sub(r"[^A-Z0-9_]+", "_", (raw or "").strip().upper()).strip("_")
    return cleaned[:28] or "STD"


def _infer_option_cost_and_hook(
    *,
    family_code: str,
    slot_id: str,
    slot_label: str,
    option_code: str,
    option_label: str,
    ordinal_index: int,
    mat_rank_by_code: dict[str, MaterialCostProxyTier],
) -> tuple[int, int, str, LeadTimeTier, PricingHookDescriptor]:
    s_low = f"{slot_id} {slot_label}".lower()
    o_low = option_label.lower()
    fam_slug = _clean_hook_slug(family_code)
    slot_slug = _clean_hook_slug(slot_id)
    opt_slug = _clean_hook_slug(option_code)

    is_material_slot = any(kw in s_low for kw in ("material", "moc", "chamber", "float", "wetted", "lining"))
    is_conn_slot = any(kw in s_low for kw in ("connection", "flange", "mounting", "process"))
    is_cert_slot = any(kw in s_low for kw in ("enclosure", "weather", "flameproof", "explosion", "cert", "protection"))

    if is_material_slot:
        matched_tier: MaterialCostProxyTier | None = None
        for tier in sorted(
            mat_rank_by_code.values(),
            key=lambda t: (-t.cost_proxy_rank, -len(t.material_code)),
        ):
            code_low = tier.material_code.lower()
            lbl_low = tier.display_label.lower()
            grade_suffix = re.sub(r"^ss", "", code_low)
            if (
                code_low in o_low
                or (len(grade_suffix) >= 3 and grade_suffix in o_low)
                or ("hastelloy" in lbl_low and ("hastelloy" in o_low or "c-276" in o_low or "c276" in o_low))
                or ("monel" in lbl_low and "monel" in o_low)
                or ("virgin" in lbl_low and ("ptfe" in o_low or "teflon" in o_low))
                or ("polypropylene" in lbl_low and ("polypropylene" in o_low or bool(re.search(r"\bpp\b", o_low))))
                or ("carbon steel" in lbl_low and ("carbon steel" in o_low or "a105" in o_low or bool(re.search(r"\bcs\b", o_low))))
            ):
                matched_tier = tier
                break

        if matched_tier is not None:
            return (
                matched_tier.cost_proxy_rank,
                3,
                "STRATUM_BETA_MIN_SUFFICIENCY",
                matched_tier.lead_time_tier,
                PricingHookDescriptor(
                    sku_cost_code=f"{matched_tier.v2_material_multiplier_key}:{fam_slug}:{opt_slug}",
                    cost_driver_kind=CostDriverKind.MATERIAL_MULTIPLIER,
                    lead_time_tier=matched_tier.lead_time_tier,
                ),
            )

    if is_conn_slot:
        rank = 10 + ordinal_index * 5
        if "600" in o_low or "rtj" in o_low:
            rank = 60 + ordinal_index
        elif "300" in o_low or "pn40" in o_low or "pn 40" in o_low:
            rank = 40 + ordinal_index
        elif "150" in o_low or "pn16" in o_low or "pn 16" in o_low:
            rank = 25 + ordinal_index
        elif "screwed" in o_low or "npt" in o_low or "bsp" in o_low:
            rank = 12 + ordinal_index
        return (
            rank,
            2,
            "STAGE_W3_ORDINAL_TRANSDUCER",
            LeadTimeTier.STD_2_4_WKS,
            PricingHookDescriptor(
                sku_cost_code=f"ADD:CONN:{fam_slug}:{slot_slug}:{opt_slug}",
                cost_driver_kind=CostDriverKind.CONNECTION_FIXED_ADDER,
                lead_time_tier=LeadTimeTier.STD_2_4_WKS,
            ),
        )

    if is_cert_slot:
        is_ex = any(k in o_low for k in ("flameproof", "ex d", "explosion", "intrinsically", "iic", "iib"))
        rank = (35 + ordinal_index * 5) if is_ex else (10 + ordinal_index * 5)
        driver = CostDriverKind.COMPLIANCE_OR_TEST_ADDER if is_ex else CostDriverKind.INCLUDED_IN_BASE
        prefix = "ADD:CERT" if is_ex else "INC:ENC"
        return (
            rank,
            2,
            "BROCHURE_STANDARD_BADGE" if not is_ex else "STAGE_W3_ORDINAL_TRANSDUCER",
            LeadTimeTier.EXT_4_6_WKS if is_ex else LeadTimeTier.STD_2_4_WKS,
            PricingHookDescriptor(
                sku_cost_code=f"{prefix}:{fam_slug}:{opt_slug}",
                cost_driver_kind=driver,
                lead_time_tier=LeadTimeTier.EXT_4_6_WKS if is_ex else LeadTimeTier.STD_2_4_WKS,
            ),
        )

    is_std = "standard" in o_low or "none" in o_low or "without" in o_low
    rank = (5 + ordinal_index * 2) if is_std else (15 + ordinal_index * 5)
    prov = "BROCHURE_STANDARD_BADGE" if is_std else "STAGE_W3_ORDINAL_TRANSDUCER"
    return (
        rank,
        1,
        prov,
        LeadTimeTier.STD_2_4_WKS,
        PricingHookDescriptor(
            sku_cost_code=f"OPT:{fam_slug}:{slot_slug}:{opt_slug}",
            cost_driver_kind=CostDriverKind.INCLUDED_IN_BASE if is_std else CostDriverKind.COMPANION_ASSEMBLY_ADDER,
            lead_time_tier=LeadTimeTier.STD_2_4_WKS,
        ),
    )


def derive_default_slot_option_preferences(
    morphology_ast: CompiledFamilyMorphologyAst,
    material_tiers: Sequence[MaterialCostProxyTier] | None = None,
    *,
    vertical_slug: str = "",
) -> tuple[SlotOptionPreferenceEntry, ...]:
    """Builds `Check C7`-compliant `SlotOptionPreferenceEntry` rows for a compiled family AST."""
    effective_tiers: Sequence[MaterialCostProxyTier]
    if material_tiers is not None:
        effective_tiers = material_tiers
    else:
        effective_tiers = _DEFAULT_PACK_LOADER.load_hydrated_fluid_and_preference_tables(
            vertical_slug
        ).material_cost_tiers
    mat_by_code = {m.material_code.upper(): m for m in effective_tiers}
    fam = morphology_ast.family_code.strip().upper()
    part = (morphology_ast.variant_partition_key or "ROOT").strip().upper()
    out: list[SlotOptionPreferenceEntry] = []

    all_slots: list[tuple[str, MorphologySlotAst]] = [(s.slot_id, s) for s in morphology_ast.slots]
    seen_slot_ids: set[str] = {s.slot_id for s in morphology_ast.slots}
    for s in morphology_ast.slots:
        if s.is_branch_discriminator:
            for tail_list in s.branch_tail_slots.values():
                for ts in tail_list:
                    if ts.slot_id not in seen_slot_ids:
                        seen_slot_ids.add(ts.slot_id)
                        all_slots.append((ts.slot_id, ts))
    for ps in morphology_ast.peer_slots:
        pid = f"peer.{ps.slot_id}"
        if pid not in seen_slot_ids:
            seen_slot_ids.add(pid)
            all_slots.append((pid, ps))

    for slot_id, slot_obj in all_slots:
        seen_tokens: set[str] = set()
        for idx, opt in enumerate(slot_obj.options, start=1):
            tok = opt.code_token.strip()
            if not tok or tok in seen_tokens:
                continue
            seen_tokens.add(tok)
            rank, weight, prov_src, _lt, hook = _infer_option_cost_and_hook(
                family_code=fam,
                slot_id=slot_id,
                slot_label=slot_obj.slot_label,
                option_code=tok,
                option_label=opt.display_label,
                ordinal_index=idx,
                mat_rank_by_code=mat_by_code,
            )
            out.append(
                SlotOptionPreferenceEntry(
                    family_code=fam,
                    variant_partition_key=part,
                    slot_id=slot_id,
                    option_code_token=tok,
                    option_display_label=opt.display_label,
                    option_lexorank=f"{idx * 10:04d}",
                    cost_proxy_rank=rank,
                    slot_weight=weight,
                    rank_provenance_source=prov_src,
                    pricing_hook=hook,
                )
            )

    if not all_slots and morphology_ast.discrete_skus:
        for idx, sku in enumerate(morphology_ast.discrete_skus, start=1):
            sku_slug = _clean_hook_slug(sku.sku_code)
            out.append(
                SlotOptionPreferenceEntry(
                    family_code=fam,
                    variant_partition_key=part,
                    slot_id="discrete_sku",
                    option_code_token=sku.sku_code,
                    option_display_label=sku.description,
                    option_lexorank=f"{idx * 10:04d}",
                    cost_proxy_rank=10 + idx * 5,
                    slot_weight=1,
                    rank_provenance_source="STAGE_W3_ORDINAL_TRANSDUCER",
                    pricing_hook=PricingHookDescriptor(
                        sku_cost_code=f"BASE:SKU:{_clean_hook_slug(fam)}:{sku_slug}",
                        cost_driver_kind=CostDriverKind.BASE_FAMILY_UNIT,
                        lead_time_tier=LeadTimeTier.STD_2_4_WKS,
                    ),
                )
            )

    return tuple(out)


__all__ = [
    "DEFAULT_NORMATIVE_PACKS_ROOT",
    "DEFAULT_PLATFORM_SIGNER_KEY_ID",
    "DEFAULT_PLATFORM_SIGNER_KEY_ID_K2",
    "DEFAULT_PLATFORM_TRUST_ROOT_PUB_HEX",
    "DEFAULT_PLATFORM_TRUST_ROOT_PUB_HEX_K2",
    "EXACT_KGF_CM2_TO_BAR",
    "HydratedFluidAndPreferenceTables",
    "HydratedSafetyStandardsTables",
    "JsonNormativeStandardsPackAdapter",
    "NormativePackDescriptor",
    "NormativePackIntegrityError",
    "build_default_precedent_sanitizer_policy",
    "build_flange_lookup_map",
    "build_schedules_by_dn_map",
    "build_thread_lookup_map",
    "derive_default_slot_option_preferences",
    "get_default_normative_pack_loader",
    "infer_application_archetype_code",
    "infer_family_default_material_track",
    "infer_family_sensing_geometry_class",
    "list_stratum_beta_pack_descriptors",
]

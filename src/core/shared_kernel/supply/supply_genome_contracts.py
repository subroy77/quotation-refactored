"""Ring-0 Shared-Kernel Three-Stratum Genome & Vertical Purity Boundary Contracts.

Pure Python 3.12 stdlib + `primitives.TenantId` (`0` floats, `0` `typing.Any`,
`0` mutable containers inside frozen dataclasses, `0` tenant/vertical nouns).
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
import re
from uuid import UUID

from src.core.shared_kernel.primitives import TenantId

_VERTICAL_SLUG_RE = re.compile(r"\A[a-z][a-z0-9_]{2,63}\Z", re.ASCII)
_PACK_SEMVER_RE = re.compile(r"\A(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\Z", re.ASCII)
_SHA256_HEX_RE = re.compile(r"\A[0-9a-f]{64}\Z", re.ASCII)
_ED25519_SIG_HEX_RE = re.compile(r"\A[0-9a-f]{128}\Z", re.ASCII)
_UPPER_CODE_RE = re.compile(r"\A[A-Z][A-Z0-9_]{1,63}\Z", re.ASCII)
_MM_PER_TEN_THOUSAND_BPS = Decimal(10_000)


def _require_strict_non_negative_int(value: int, field_name: str, code: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"{code}: {field_name} must be a non-negative integer, got {value!r}.")


class GenomeStratum(StrEnum):
    """Canonical 3-Stratum Hereditary Genome partition (`00C INV-2.5`)."""

    STRATUM_ALPHA_UNIVERSAL_CORE = "STRATUM_ALPHA_UNIVERSAL_CORE"
    STRATUM_BETA_SIGNED_VERTICAL_PACK = "STRATUM_BETA_SIGNED_VERTICAL_PACK"
    STRATUM_GAMMA_TENANT_CARTRIDGE = "STRATUM_GAMMA_TENANT_CARTRIDGE"


class GenomePurityViolationCode(StrEnum):
    """Deterministic fail-closed error codes across genome loading, linking & isolation."""

    INVALID_VERTICAL_SLUG = "INVALID_VERTICAL_SLUG"
    INVALID_PACK_SEMVER = "INVALID_PACK_SEMVER"
    INVALID_SHA256_HEX = "INVALID_SHA256_HEX"
    INVALID_ED25519_SIG_HEX = "INVALID_ED25519_SIG_HEX"
    DOUBLED_SHA256_SIGNATURE_REJECTED = "DOUBLED_SHA256_SIGNATURE_REJECTED"
    INVALID_SIGNER_KEY_ID = "INVALID_SIGNER_KEY_ID"
    INVALID_PROBE_SPEC = "INVALID_PROBE_SPEC"
    INVALID_CLEARANCE_MM_BPS = "INVALID_CLEARANCE_MM_BPS"
    INVALID_DRG_STATE_COUNT = "INVALID_DRG_STATE_COUNT"
    MISSING_BOUND_VERTICAL_PACK = "MISSING_BOUND_VERTICAL_PACK"
    DUPLICATE_BOUND_VERTICAL_SLUG = "DUPLICATE_BOUND_VERTICAL_SLUG"
    LINKER_PROFILE_BINDING_MISMATCH = "LINKER_PROFILE_BINDING_MISMATCH"
    UNREGISTERED_TENANT_CARTRIDGE = "UNREGISTERED_TENANT_CARTRIDGE"
    UNRESET_AMBIENT_CONTEXT_MUTATION = "UNRESET_AMBIENT_CONTEXT_MUTATION"
    STRATUM_ALPHA_VERTICAL_NOUN_LEAK = "STRATUM_ALPHA_VERTICAL_NOUN_LEAK"
    STRATUM_BETA_TENANT_TOKEN_LEAK = "STRATUM_BETA_TENANT_TOKEN_LEAK"


@dataclass(frozen=True, slots=True)
class StratumBetaPackPin:
    """Immutable Ed25519-verified vertical pack binding hashed into `Leaf C2` (`Q-SS-41`/`Q-SS-42`)."""

    vertical_slug: str
    pack_semver: str
    pack_jcs_sha256: str
    signer_key_id: str
    ed25519_sig_hex: str
    ratification_worm_event_id: UUID | None = None

    def __post_init__(self) -> None:
        if not _VERTICAL_SLUG_RE.match(self.vertical_slug):
            raise ValueError(
                f"{GenomePurityViolationCode.INVALID_VERTICAL_SLUG}: {self.vertical_slug!r}"
            )
        if not _PACK_SEMVER_RE.match(self.pack_semver):
            raise ValueError(
                f"{GenomePurityViolationCode.INVALID_PACK_SEMVER}: {self.pack_semver!r}"
            )
        if not _SHA256_HEX_RE.match(self.pack_jcs_sha256):
            raise ValueError(
                f"{GenomePurityViolationCode.INVALID_SHA256_HEX}: pack_jcs_sha256={self.pack_jcs_sha256!r}"
            )
        clean_key_id = self.signer_key_id.strip()
        if not (4 <= len(clean_key_id) <= 128):
            raise ValueError(
                f"{GenomePurityViolationCode.INVALID_SIGNER_KEY_ID}: "
                f"signer_key_id must be 4..128 non-blank chars, got {self.signer_key_id!r}."
            )
        if not _ED25519_SIG_HEX_RE.match(self.ed25519_sig_hex):
            raise ValueError(
                f"{GenomePurityViolationCode.INVALID_ED25519_SIG_HEX}: expected 128 lowercase hex chars."
            )
        if (
            self.ed25519_sig_hex[:64] == self.ed25519_sig_hex[64:]
            or self.ed25519_sig_hex == self.pack_jcs_sha256 + self.pack_jcs_sha256
        ):
            raise ValueError(
                f"{GenomePurityViolationCode.DOUBLED_SHA256_SIGNATURE_REJECTED}: "
                "digest-for-signature substitute forbidden by INV-EP-06A."
            )


@dataclass(frozen=True, slots=True)
class GeometryClearanceProbeSpec:
    """Stratum-beta-supplied probe parameterizing StaticCartridgeLinker C3 (`1 mm == 10_000 bps`)."""

    probe_id: str
    geometry_class_code: str
    mounting_topology_code: str
    insertion_direction_code: str
    rigid_insertion_od_mm_bps: int
    min_clearance_mm_bps: int = 0
    mandatory: bool = True

    def __post_init__(self) -> None:
        if not self.probe_id.strip():
            raise ValueError(f"{GenomePurityViolationCode.INVALID_PROBE_SPEC}: probe_id required.")
        for fname, val in (
            ("geometry_class_code", self.geometry_class_code),
            ("mounting_topology_code", self.mounting_topology_code),
            ("insertion_direction_code", self.insertion_direction_code),
        ):
            if not _UPPER_CODE_RE.match(val):
                raise ValueError(
                    f"{GenomePurityViolationCode.INVALID_PROBE_SPEC}: invalid {fname}={val!r}"
                )
        _require_strict_non_negative_int(
            self.rigid_insertion_od_mm_bps,
            "rigid_insertion_od_mm_bps",
            GenomePurityViolationCode.INVALID_CLEARANCE_MM_BPS,
        )
        _require_strict_non_negative_int(
            self.min_clearance_mm_bps,
            "min_clearance_mm_bps",
            GenomePurityViolationCode.INVALID_CLEARANCE_MM_BPS,
        )

    def rigid_insertion_od_mm_decimal(self) -> Decimal:
        """Exact Decimal millimeter conversion (`0` binary floats)."""
        return Decimal(self.rigid_insertion_od_mm_bps) / _MM_PER_TEN_THOUSAND_BPS

    def min_clearance_mm_decimal(self) -> Decimal:
        """Exact Decimal millimeter conversion (`0` binary floats)."""
        return Decimal(self.min_clearance_mm_bps) / _MM_PER_TEN_THOUSAND_BPS


@dataclass(frozen=True, slots=True)
class VerticalLinkerProfile:
    """Injected from each bound Stratum-beta pack into StaticCartridgeLinker C3/C7 & INV-SR-01A."""

    vertical_slug: str
    pack_semver: str
    expected_decision_table_ids: tuple[str, ...] = ()
    expected_total_drg_states: int = 0
    geometry_clearance_probes: tuple[GeometryClearanceProbeSpec, ...] = ()
    statutory_cousin_regime_codes: tuple[str, ...] = ()
    vertical_vocabulary_blocklist_for_alpha_ast: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not _VERTICAL_SLUG_RE.match(self.vertical_slug):
            raise ValueError(
                f"{GenomePurityViolationCode.INVALID_VERTICAL_SLUG}: {self.vertical_slug!r}"
            )
        if not _PACK_SEMVER_RE.match(self.pack_semver):
            raise ValueError(
                f"{GenomePurityViolationCode.INVALID_PACK_SEMVER}: {self.pack_semver!r}"
            )
        _require_strict_non_negative_int(
            self.expected_total_drg_states,
            "expected_total_drg_states",
            GenomePurityViolationCode.INVALID_DRG_STATE_COUNT,
        )
        # Coerce JSON-deserialized sequences into immutable tuples cleanly (0 mutable containers retained)
        object.__setattr__(self, "expected_decision_table_ids", tuple(self.expected_decision_table_ids))
        object.__setattr__(self, "statutory_cousin_regime_codes", tuple(self.statutory_cousin_regime_codes))
        object.__setattr__(
            self,
            "vertical_vocabulary_blocklist_for_alpha_ast",
            tuple(self.vertical_vocabulary_blocklist_for_alpha_ast),
        )
        hydrated_probes = tuple(
            p if isinstance(p, GeometryClearanceProbeSpec) else GeometryClearanceProbeSpec(**p)
            for p in self.geometry_clearance_probes
        )
        object.__setattr__(self, "geometry_clearance_probes", hydrated_probes)
        if len(set(self.expected_decision_table_ids)) != len(self.expected_decision_table_ids):
            raise ValueError(
                f"{GenomePurityViolationCode.INVALID_PROBE_SPEC}: duplicate expected_decision_table_ids."
            )
        probe_ids = tuple(p.probe_id for p in self.geometry_clearance_probes)
        if len(set(probe_ids)) != len(probe_ids):
            raise ValueError(
                f"{GenomePurityViolationCode.INVALID_PROBE_SPEC}: duplicate geometry_clearance_probes.probe_id."
            )
        if len(self.vertical_vocabulary_blocklist_for_alpha_ast) < 1:
            raise ValueError(
                f"{GenomePurityViolationCode.INVALID_PROBE_SPEC}: "
                "vertical_vocabulary_blocklist_for_alpha_ast requires >= 1 token (SP-06 / Q-SS-42)."
            )
        for token in self.vertical_vocabulary_blocklist_for_alpha_ast:
            if len(token.strip()) < 2:
                raise ValueError(
                    f"{GenomePurityViolationCode.INVALID_PROBE_SPEC}: "
                    f"vocabulary blocklist token must have len >= 2, got {token!r}."
                )


@dataclass(frozen=True, slots=True)
class TenantExecutionSubstrateScope:
    """Immutable per-invocation tenant genome scope replacing un-reset ambient ContextVar binds."""

    tenant_id: TenantId
    cartridge_epoch_sha: str
    bound_vertical_packs: tuple[StratumBetaPackPin, ...]
    linker_profiles: tuple[VerticalLinkerProfile, ...]
    optical_combined_policy_sha256: str

    def __post_init__(self) -> None:
        if not isinstance(self.tenant_id, TenantId):
            raise TypeError("tenant_id must be a Ring-0 TenantId instance.")
        if not _SHA256_HEX_RE.match(self.cartridge_epoch_sha):
            raise ValueError(
                f"{GenomePurityViolationCode.INVALID_SHA256_HEX}: cartridge_epoch_sha={self.cartridge_epoch_sha!r}"
            )
        if not _SHA256_HEX_RE.match(self.optical_combined_policy_sha256):
            raise ValueError(
                f"{GenomePurityViolationCode.INVALID_SHA256_HEX}: "
                f"optical_combined_policy_sha256={self.optical_combined_policy_sha256!r}"
            )
        if not self.bound_vertical_packs:
            raise ValueError(
                f"{GenomePurityViolationCode.MISSING_BOUND_VERTICAL_PACK}: "
                "at least one Ed25519-verified StratumBetaPackPin is required."
            )
        pack_slugs = tuple(p.vertical_slug for p in self.bound_vertical_packs)
        if len(set(pack_slugs)) != len(pack_slugs):
            raise ValueError(
                f"{GenomePurityViolationCode.DUPLICATE_BOUND_VERTICAL_SLUG}: {pack_slugs!r}"
            )
        profile_slugs = tuple(p.vertical_slug for p in self.linker_profiles)
        if set(profile_slugs) != set(pack_slugs) or len(profile_slugs) != len(pack_slugs):
            raise ValueError(
                f"{GenomePurityViolationCode.LINKER_PROFILE_BINDING_MISMATCH}: "
                f"packs={pack_slugs!r} != profiles={profile_slugs!r}"
            )

    def bound_vertical_slugs(self) -> frozenset[str]:
        return frozenset(p.vertical_slug for p in self.bound_vertical_packs)

    def profile_for_vertical(self, vertical_slug: str) -> VerticalLinkerProfile:
        for prof in self.linker_profiles:
            if prof.vertical_slug == vertical_slug:
                return prof
        raise KeyError(
            f"{GenomePurityViolationCode.LINKER_PROFILE_BINDING_MISMATCH}: {vertical_slug!r} not bound."
        )

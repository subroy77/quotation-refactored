"""Ring 0 Shared Kernel Catalog Studio Signing & Channel Lens Persistence Contracts (`Q-DS-52`).

Pure Python stdlib frozen value objects and anti-forgery guards (`0` upward imports, `0` floats, `0` `Any`).
Enforces `P-44` (`\\A...\\Z` + `re.ASCII`) and `P-47` strict non-bool integer ingress validation.
"""

from __future__ import annotations

from dataclasses import dataclass
import re
from uuid import UUID

_HEX_64_RE = re.compile(r"\A[0-9a-f]{64}\Z", re.ASCII)

_HEX_128_RE = re.compile(r"\A[0-9a-f]{128}\Z", re.ASCII)

_BINDING_CODE_RE = re.compile(r"\A[A-Z0-9][A-Z0-9_]{1,47}\Z", re.ASCII)

REQUIRED_STUDIO_NOTARY_KEY_ROLE_SCOPE: str = "WORKBENCH_GOVERNANCE"

MAX_STUDIO_SAFETY_AUTH_AGE_SECONDS: int = 900

LANE_1_ROUTINE_STEWARD_1KEY: str = "LANE_1_ROUTINE_STEWARD_1KEY"

LANE_2_SAFETY_DISTINCT_2KEY: str = "LANE_2_SAFETY_DISTINCT_2KEY"

LANE_3_EMERGENCY_SOLO_SAFETY_BRAKE: str = "LANE_3_EMERGENCY_SOLO_SAFETY_BRAKE"

ALLOWED_STUDIO_GOVERNANCE_LANES: frozenset[str] = frozenset(
    {
        LANE_1_ROUTINE_STEWARD_1KEY,
        LANE_2_SAFETY_DISTINCT_2KEY,
        LANE_3_EMERGENCY_SOLO_SAFETY_BRAKE,
    }
)


def assert_non_forged_ed25519_sig_hex(sig_hex: str, *, field_label: str) -> str:
    """Rejects non-canonical, malformed, doubled-SHA256 (sha256 * 2), and degenerate constant stubs."""
    if not isinstance(sig_hex, str):
        raise ValueError(f"INVALID_ED25519_SIG_HEX_FORMAT:{field_label}")
    normalized = sig_hex.strip().lower()
    if sig_hex != normalized or not _HEX_128_RE.fullmatch(sig_hex):
        raise ValueError(f"INVALID_ED25519_SIG_HEX_FORMAT:{field_label}")
    if sig_hex[:64] == sig_hex[64:]:
        raise PermissionError(f"FORGED_DOUBLED_SHA256_SIGNATURE_REJECTED:{field_label}")
    if len(set(sig_hex)) <= 2:
        raise PermissionError(f"FORGED_DEGENERATE_SIGNATURE_REJECTED:{field_label}")
    return sig_hex


@dataclass(frozen=True, slots=True)
class CatalogStudioSigningContract:
    """Verified RFC-8032 Ed25519 + Entra OIDC signing envelope covering all 3 governance lanes (LM-24)."""

    tenant_id: UUID
    notary_key_id: str
    notary_key_role_scope: str
    payload_jcs_sha256: str
    governance_lane: str
    proposer_entra_oid: UUID | None = None
    proposer_ed25519_sig_hex: str | None = None
    countersigner_entra_oid: UUID | None = None
    countersigner_auth_age_seconds: int | None = None
    countersigner_ed25519_sig_hex: str | None = None
    break_glass_dual_hat_used: bool = False

    def __post_init__(self) -> None:
        if not self.notary_key_id.strip():
            raise ValueError("EMPTY_NOTARY_KEY_ID")
        if self.notary_key_role_scope != REQUIRED_STUDIO_NOTARY_KEY_ROLE_SCOPE:
            raise PermissionError(
                f"INVALID_NOTARY_KEY_ROLE_SCOPE: expected {REQUIRED_STUDIO_NOTARY_KEY_ROLE_SCOPE}"
            )
        if not isinstance(self.payload_jcs_sha256, str) or not _HEX_64_RE.fullmatch(
            self.payload_jcs_sha256
        ):
            raise ValueError("INVALID_PAYLOAD_JCS_SHA256")
        if self.governance_lane not in ALLOWED_STUDIO_GOVERNANCE_LANES:
            raise ValueError(f"INVALID_GOVERNANCE_LANE:{self.governance_lane}")

        if (self.proposer_entra_oid is None) != (self.proposer_ed25519_sig_hex is None):
            raise ValueError("UNPAIRED_PROPOSER_SIGNATURE_ENVELOPE")
        if (self.countersigner_entra_oid is None) != (self.countersigner_ed25519_sig_hex is None):
            raise ValueError("UNPAIRED_COUNTERSIGNER_SIGNATURE_ENVELOPE")
        if self.countersigner_entra_oid is None and self.countersigner_auth_age_seconds is not None:
            raise ValueError("UNPAIRED_COUNTERSIGNER_AUTH_AGE")

        if self.proposer_ed25519_sig_hex is not None:
            assert_non_forged_ed25519_sig_hex(
                self.proposer_ed25519_sig_hex,
                field_label="proposer_ed25519_sig_hex",
            )
        if self.countersigner_ed25519_sig_hex is not None:
            if (
                self.countersigner_auth_age_seconds is None
                or isinstance(self.countersigner_auth_age_seconds, bool)
                or not isinstance(self.countersigner_auth_age_seconds, int)
                or not (0 <= self.countersigner_auth_age_seconds <= MAX_STUDIO_SAFETY_AUTH_AGE_SECONDS)
            ):
                raise PermissionError("SAFETY_COUNTERSIGN_STEP_UP_EXPIRED")
            assert_non_forged_ed25519_sig_hex(
                self.countersigner_ed25519_sig_hex,
                field_label="countersigner_ed25519_sig_hex",
            )

        if self.governance_lane == LANE_1_ROUTINE_STEWARD_1KEY:
            if self.proposer_entra_oid is None:
                raise PermissionError("LANE_1_PROPOSER_SIGNATURE_REQUIRED")
        elif self.governance_lane == LANE_2_SAFETY_DISTINCT_2KEY:
            if self.proposer_entra_oid is None:
                raise PermissionError("LANE_2_PROPOSER_SIGNATURE_REQUIRED")
            if self.countersigner_entra_oid is None:
                raise PermissionError("LANE_2_SAFETY_COUNTERSIGN_REQUIRED")
            if (
                self.countersigner_entra_oid == self.proposer_entra_oid
                and not self.break_glass_dual_hat_used
            ):
                raise PermissionError("CHIRAL_DUAL_CONTROL_VIOLATION:SELF_COUNTERSIGN")
        elif self.governance_lane == LANE_3_EMERGENCY_SOLO_SAFETY_BRAKE:
            if self.countersigner_entra_oid is None:
                raise PermissionError("LANE_3_SAFETY_APPROVER_SIGNATURE_REQUIRED")


@dataclass(frozen=True, slots=True)
class ChannelLensPersistenceRecord:
    """Complete lossless 9-column record for supply_market_channel_lenses (Migration 029:376-390)."""

    tenant_id: UUID
    lens_code: str
    display_name: str
    required_whitelist_scope_tag: str | None
    excluded_scope_tags: tuple[str, ...]
    default_unqualified_ex_jurisdiction: str
    auto_promote_boiler_jurisdiction: str | None
    template_pack_binding_code: str
    is_default_for_tenant: bool
    is_active: bool


def validate_channel_lens_persistence_record(
    record: ChannelLensPersistenceRecord,
) -> ChannelLensPersistenceRecord:
    """Rejects legacy invalid defaults ('STANDARD') and validates Migration 017/029/060 binding invariants."""
    if not isinstance(record.lens_code, str) or not _BINDING_CODE_RE.fullmatch(record.lens_code):
        raise ValueError(f"INVALID_LENS_CODE: {record.lens_code!r}")
    if not record.display_name.strip():
        raise ValueError("EMPTY_LENS_DISPLAY_NAME")
    if not record.default_unqualified_ex_jurisdiction.strip():
        raise ValueError("EMPTY_DEFAULT_UNQUALIFIED_EX_JURISDICTION")
    if record.template_pack_binding_code == "STANDARD":
        raise ValueError(
            "FORBIDDEN_LEGACY_TEMPLATE_BINDING_STANDARD: use 'ALL_MARKETS' or canonical binding code"
        )
    if not isinstance(record.template_pack_binding_code, str) or not _BINDING_CODE_RE.fullmatch(
        record.template_pack_binding_code
    ):
        raise ValueError(f"INVALID_TEMPLATE_PACK_BINDING_CODE: {record.template_pack_binding_code!r}")
    return record


__all__: tuple[str, ...] = (
    "ALLOWED_STUDIO_GOVERNANCE_LANES",
    "CatalogStudioSigningContract",
    "ChannelLensPersistenceRecord",
    "LANE_1_ROUTINE_STEWARD_1KEY",
    "LANE_2_SAFETY_DISTINCT_2KEY",
    "LANE_3_EMERGENCY_SOLO_SAFETY_BRAKE",
    "MAX_STUDIO_SAFETY_AUTH_AGE_SECONDS",
    "REQUIRED_STUDIO_NOTARY_KEY_ROLE_SCOPE",
    "assert_non_forged_ed25519_sig_hex",
    "validate_channel_lens_persistence_record",
)

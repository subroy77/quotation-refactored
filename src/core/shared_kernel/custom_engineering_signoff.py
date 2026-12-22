"""Ring 0 Shared Kernel Open-World Custom Engineering Sign-Off Contracts (`Q-DS-14`).

Pure Python stdlib frozen value objects and enums (`0` upward imports, `0` floats, `0` `Any`, `0` math).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from uuid import UUID

from src.core.shared_kernel.identity_and_governance import (
    AuthSchemeKind,
    MAX_SAFETY_SIGN_AUTH_AGE_SECONDS,
    SystemRole,
)
from src.core.shared_kernel.primitives import (
    PremiseConstraintHash,
    TenantId,
    ThreeAxisAuthorityVector,
)

_HEX_CHARS = frozenset("0123456789abcdef")


def _assert_lower_hex(value: str, expected_len: int, field_name: str) -> None:
    if len(value) != expected_len or any(ch not in _HEX_CHARS for ch in value):
        raise ValueError(f"CUSTOM_SIGNOFF_INVALID_HEX:{field_name}")


def _assert_valid_auth_age(age_seconds: int, error_code: str) -> None:
    if isinstance(age_seconds, bool) or not (0 <= age_seconds <= MAX_SAFETY_SIGN_AUTH_AGE_SECONDS):
        raise ValueError(error_code)


def _assert_valid_nonneg_auth_age(age_seconds: int, error_code: str) -> None:
    if isinstance(age_seconds, bool) or age_seconds < 0:
        raise ValueError(error_code)


class EscapeEscalationTier(StrEnum):
    """Single-owner promoted escalation tier re-exported by open_world_escape_drg & 036 DDL."""

    AMBER_SHOP_OPTION_REVIEW = "AMBER_SHOP_OPTION_REVIEW"
    RED_RND_FEASIBILITY_HOLD = "RED_RND_FEASIBILITY_HOLD"


class CustomSignOffLifecycleState(StrEnum):
    """Exact 1:1 wire mirror of migrations/036_demand_authority_pins_and_episodic_precedents.sql pin_lifecycle_state."""

    PENDING_RND_COUNTERSIGN = "PENDING_RND_COUNTERSIGN"
    RATIFIED_ACTIVE = "RATIFIED_ACTIVE"
    STALE_PREMISE_REQUIRES_RECONFIRM = "STALE_PREMISE_REQUIRES_RECONFIRM"
    SUPERSEDED = "SUPERSEDED"
    REVOKED = "REVOKED"


@dataclass(frozen=True, slots=True)
class ChecklistPromptAnswer:
    """Single answered factory checklist prompt required before custom-escape ratification."""

    prompt_text: str
    engineering_answer: str

    def __post_init__(self) -> None:
        if not self.prompt_text.strip() or not self.engineering_answer.strip():
            raise ValueError("CUSTOM_SIGNOFF_BLANK_CHECKLIST_ITEM")


@dataclass(frozen=True, slots=True)
class RatifiedCustomEngineeringSignOff:
    """Cryptographically notarized sign-off unblocking Open-World 'O' consult-factory escapes."""

    signoff_id: UUID
    tenant_id: TenantId
    quote_case_uuid: UUID
    revision_label: str
    spec_group_id: str
    rule_code: str
    target_slot_id: str
    escalation_tier: EscapeEscalationTier
    brochure_anchor_id: UUID
    premise_constraint_hash: PremiseConstraintHash
    pinned_epoch_sha256: str
    checklist_answers: tuple[ChecklistPromptAnswer, ...]
    engineering_justification: str
    custom_spec_description: str
    proposer_entra_oid: UUID
    proposer_auth_mode: AuthSchemeKind
    proposer_token_uti_sha256: str
    proposer_auth_age_seconds: int
    countersigner_entra_oid: UUID | None
    countersigner_token_uti_sha256: str | None
    countersigner_auth_age_seconds: int | None
    countersigner_roles: frozenset[SystemRole]
    required_authority_vector: ThreeAxisAuthorityVector
    notary_key_id: str
    ed25519_sig_hex: str
    pin_lifecycle_state: CustomSignOffLifecycleState
    ratified_at_utc: datetime

    def __post_init__(self) -> None:
        if not self.target_slot_id.strip():
            raise ValueError("CUSTOM_SIGNOFF_EMPTY_TARGET_SLOT_ID")
        if not self.checklist_answers:
            raise ValueError("CUSTOM_SIGNOFF_EMPTY_CHECKLIST")
        if not self.engineering_justification.strip():
            raise ValueError("CUSTOM_SIGNOFF_EMPTY_JUSTIFICATION")
        if not self.custom_spec_description.strip():
            raise ValueError("CUSTOM_SIGNOFF_EMPTY_CUSTOM_SPEC_DESCRIPTION")
        if not isinstance(self.proposer_auth_mode, AuthSchemeKind):
            raise ValueError("CUSTOM_SIGNOFF_UNSUPPORTED_AUTH_MODE")
        _assert_valid_nonneg_auth_age(
            self.proposer_auth_age_seconds,
            "CUSTOM_SIGNOFF_PROPOSER_STEP_UP_REAUTH_REQUIRED",
        )
        if self.required_authority_vector.comm_rank != 0:
            raise ValueError("WALL1_COMMERCIAL_AUTHORITY_RANK_MUST_BE_ZERO")
        _assert_lower_hex(
            self.premise_constraint_hash.digest_hex,
            64,
            "premise_constraint_hash",
        )
        _assert_lower_hex(self.pinned_epoch_sha256, 64, "pinned_epoch_sha256")
        _assert_lower_hex(self.proposer_token_uti_sha256, 64, "proposer_token_uti_sha256")
        _assert_lower_hex(self.ed25519_sig_hex, 128, "ed25519_sig_hex")
        if self.ed25519_sig_hex[:64] == self.ed25519_sig_hex[64:]:
            raise ValueError("CUSTOM_SIGNOFF_FORGED_DOUBLED_SHA256_SIG")
        if not self.notary_key_id.strip():
            raise ValueError("CUSTOM_SIGNOFF_EMPTY_NOTARY_KEY_ID")
        if self.ratified_at_utc.tzinfo is None or self.ratified_at_utc.utcoffset() is None:
            raise ValueError("CUSTOM_SIGNOFF_NAIVE_TIMESTAMP_FORBIDDEN")
        if self.countersigner_token_uti_sha256 is not None:
            _assert_lower_hex(
                self.countersigner_token_uti_sha256,
                64,
                "countersigner_token_uti_sha256",
            )
        if (
            self.countersigner_entra_oid is not None
            and self.countersigner_entra_oid == self.proposer_entra_oid
        ):
            raise ValueError("RED_RND_SIGNOFF_SELF_COUNTERSIGN_FORBIDDEN")
        if self.countersigner_auth_age_seconds is not None:
            _assert_valid_auth_age(
                self.countersigner_auth_age_seconds,
                "RED_RND_SIGNOFF_STEP_UP_REAUTH_REQUIRED",
            )
        if (
            self.escalation_tier is EscapeEscalationTier.RED_RND_FEASIBILITY_HOLD
            and self.pin_lifecycle_state is CustomSignOffLifecycleState.RATIFIED_ACTIVE
        ):
            if (
                self.countersigner_entra_oid is None
                or self.countersigner_token_uti_sha256 is None
                or self.countersigner_auth_age_seconds is None
            ):
                raise ValueError("RED_RND_SIGNOFF_REQUIRES_SAFETY_APPROVER_COUNTERSIGN")
            if SystemRole.SAFETY_APPROVER not in self.countersigner_roles:
                raise ValueError("RED_RND_SIGNOFF_REQUIRES_SAFETY_APPROVER_ROLE")


__all__: tuple[str, ...] = (
    "ChecklistPromptAnswer",
    "CustomSignOffLifecycleState",
    "EscapeEscalationTier",
    "RatifiedCustomEngineeringSignOff",
)

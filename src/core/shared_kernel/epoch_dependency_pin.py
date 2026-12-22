"""Ring 0 Shared Kernel Hybrid Epoch Dependency Pin & Cutover Mode Contracts (`Q-DS-10`).

Pure Python stdlib frozen value objects and enums (`0` upward imports, `0` floats, `0` `Any`, `0` math).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

_HEX_CHARS = frozenset("0123456789abcdef")


def _validate_sha256_hex(value: str, field_name: str) -> None:
    if len(value) != 64 or any(ch not in _HEX_CHARS for ch in value):
        raise ValueError(f"INVALID_SHA256_HEX:{field_name}")


class InFlightQuoteCutoverMode(StrEnum):
    """Exact 1:1 mirror of migrations/029_supply_steward_studio_and_lifecycle_cluster_c.sql supply_epoch_promotion_seals.in_flight_quote_mode."""

    BENIGN_ROUTINE_PIN_PRESERVING = "BENIGN_ROUTINE_PIN_PRESERVING"
    SUPPLY_DISCONTINUED_TRANSITION_WARN = "SUPPLY_DISCONTINUED_TRANSITION_WARN"
    SAFETY_OR_STATUTORY_RECALL_PREEMPT = "SAFETY_OR_STATUTORY_RECALL_PREEMPT"


class QuoteCommitTransitionKind(StrEnum):
    """Macro commercial commit transition verified by the commit-time epoch fence."""

    ISSUE_FROZEN_OFFER = "ISSUE_FROZEN_OFFER"
    FORK_ADDENDUM_REVISION = "FORK_ADDENDUM_REVISION"
    RECONCILE_PURCHASE_ORDER = "RECONCILE_PURCHASE_ORDER"


@dataclass(frozen=True, slots=True)
class FamilyLeafDependencyDigest:
    """Per-family C1..C4 cryptographic dependency hashes enabling surgical line-level recall precision."""

    family_code: str
    variant_partition_key: str
    c1_morphology_sha256: str
    c2_physics_and_cert_sha256: str
    c3_escape_and_drg_sha256: str
    c4_preference_and_template_sha256: str

    def __post_init__(self) -> None:
        if not self.family_code.strip():
            raise ValueError("FAMILY_LEAF_DIGEST_EMPTY_FAMILY_CODE")
        if not self.variant_partition_key.strip():
            raise ValueError("FAMILY_LEAF_DIGEST_EMPTY_VARIANT_PARTITION_KEY")
        _validate_sha256_hex(self.c1_morphology_sha256, "c1_morphology_sha256")
        _validate_sha256_hex(self.c2_physics_and_cert_sha256, "c2_physics_and_cert_sha256")
        _validate_sha256_hex(self.c3_escape_and_drg_sha256, "c3_escape_and_drg_sha256")
        _validate_sha256_hex(self.c4_preference_and_template_sha256, "c4_preference_and_template_sha256")


@dataclass(frozen=True, slots=True)
class HybridEpochDependencyPin:
    """Global dual-pin (merkle_root + activation_seq + revocation flag) plus per-family C1..C4 leaf digests."""

    pinned_epoch_sha256: str
    pinned_activation_seq: int
    pinned_epoch_is_revoked: bool
    leaf_ont_sha256: str
    leaf_policy_sha256: str
    leaf_workflow_sha256: str
    leaf_pref_val_sha256: str
    leaf_crucible_sha256: str
    family_leaf_digests: tuple[FamilyLeafDependencyDigest, ...]

    def __post_init__(self) -> None:
        if isinstance(self.pinned_activation_seq, bool) or self.pinned_activation_seq <= 0:
            raise ValueError("HYBRID_EPOCH_PIN_NON_POSITIVE_ACTIVATION_SEQ")
        _validate_sha256_hex(self.pinned_epoch_sha256, "pinned_epoch_sha256")
        _validate_sha256_hex(self.leaf_ont_sha256, "leaf_ont_sha256")
        _validate_sha256_hex(self.leaf_policy_sha256, "leaf_policy_sha256")
        _validate_sha256_hex(self.leaf_workflow_sha256, "leaf_workflow_sha256")
        _validate_sha256_hex(self.leaf_pref_val_sha256, "leaf_pref_val_sha256")
        _validate_sha256_hex(self.leaf_crucible_sha256, "leaf_crucible_sha256")


__all__: tuple[str, ...] = (
    "FamilyLeafDependencyDigest",
    "HybridEpochDependencyPin",
    "InFlightQuoteCutoverMode",
    "QuoteCommitTransitionKind",
)

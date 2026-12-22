"""Pure Core Every-Mount Merkle & Ed25519 Seal Verifier (`Q-SS-32` / `Q-DS-10` / `Q-DS-45`).

Coordinates (`RULE-03`):
- [Row 5: System of Compliance x Col 1: In-Engine Pure Symbolic Core]
- Is It a Sidecar?: NO (`0` SDKs, `0` floats, `0` Any, `0` tenant/domain strings; `< 2.5 ms` Two-Link verifier w/ per-plane `503` tamper lock).
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from enum import StrEnum
import hashlib
import json
import re

from src.core.shared_kernel.supply.supply_assembly_kernel_contracts import compute_five_leaf_merkle_root
from src.core.shared_kernel.worm_ledger import NotaryKeyLifecycleState

_SHA256_LOWER_HEX_RE = re.compile(r"\A[0-9a-f]{64}\Z", re.ASCII)


class CartridgeMountHealthState(StrEnum):
    """Plane-isolated mount health state (`Quote Plane -> 503` while `Screen 4 / 5B -> 200 OK` recovery stays up)."""

    MOUNT_VERIFIED_HEALTHY = "MOUNT_VERIFIED_HEALTHY"
    DEGRADED_TAMPER_LOCK_QUOTE_503 = "DEGRADED_TAMPER_LOCK_QUOTE_503"


@dataclass(frozen=True, slots=True)
class NotaryKeyRecord:
    """Trusted `Ed25519` public key entry in the verifier keyring."""

    key_id: str
    public_key_hex: str
    lifecycle_state: NotaryKeyLifecycleState
    environment_issuer_id: str


@dataclass(frozen=True, slots=True)
class EpochPromotionSealEnvelope:
    """Canonical `MANIFEST.sig.json` Two-Link seal payload (`5`-Leaf Merkle root + environment-bound `Ed25519` signature).

    `families_c1_c4_digests_sha256` (`LEASE-D2-SEAL-ENVELOPE-OPTIONAL-C1C4`, `expires_at_epoch="epoch_0015"`)
    is validated as strict 64-lower-hex whenever `is not None` and included in `canonical_signing_bytes()`
    strictly when `is not None` so pre-D2 seals preserve byte-identical signing payloads.
    """

    tenant_id: str
    cartridge_epoch_id: str
    activation_seq: int
    environment_issuer_id: str
    notary_key_id: str
    leaf_ont_sha256: str
    leaf_policy_sha256: str
    leaf_workflow_sha256: str
    leaf_pref_val_sha256: str
    leaf_crucible_sha256: str
    merkle_root_sha256: str
    ed25519_signature_hex: str
    families_c1_c4_digests_sha256: str | None = None

    def __post_init__(self) -> None:
        if self.families_c1_c4_digests_sha256 is not None:
            if not isinstance(self.families_c1_c4_digests_sha256, str) or not _SHA256_LOWER_HEX_RE.fullmatch(
                self.families_c1_c4_digests_sha256
            ):
                raise ValueError("INVALID_SHA256_HEX:families_c1_c4_digests_sha256")

    def canonical_signing_bytes(self) -> bytes:
        """RFC-8785 deterministic JSON payload signed by `notary_key_id` (binds `environment_issuer_id` against Dev->Prod replay)."""
        body: dict[str, str | int] = {
            "activation_seq": self.activation_seq,
            "cartridge_epoch_id": self.cartridge_epoch_id,
            "environment_issuer_id": self.environment_issuer_id,
            "leaf_crucible_sha256": self.leaf_crucible_sha256,
            "leaf_ont_sha256": self.leaf_ont_sha256,
            "leaf_policy_sha256": self.leaf_policy_sha256,
            "leaf_pref_val_sha256": self.leaf_pref_val_sha256,
            "leaf_workflow_sha256": self.leaf_workflow_sha256,
            "merkle_root_sha256": self.merkle_root_sha256,
            "notary_key_id": self.notary_key_id,
            "tenant_id": self.tenant_id,
        }
        if self.families_c1_c4_digests_sha256 is not None:
            body["families_c1_c4_digests_sha256"] = self.families_c1_c4_digests_sha256
        return json.dumps(body, separators=(",", ":"), sort_keys=True).encode("utf-8")


@dataclass(frozen=True, slots=True)
class TwoLinkMountVerificationResult:
    """Outcome of `< 2.5 ms` Every-Mount Two-Link verification (`Q-SS-32 § 3`)."""

    health_state: CartridgeMountHealthState
    quote_plane_http_status: int
    recovery_plane_http_status: int
    failure_code: str | None
    recomputed_merkle_root_sha256: str


def assert_key_eligible_for_new_seal_signing(key_record: NotaryKeyRecord) -> None:
    """Enforces that ONLY `ACTIVE` keys may sign new epoch promotion seals (`RETIRED` is verify-only; `COMPROMISED` is dead)."""
    if key_record.lifecycle_state != NotaryKeyLifecycleState.ACTIVE:
        raise ValueError(
            f"NOTARY_SIGNING_KEY_NOT_ACTIVE: Key '{key_record.key_id}' is in state '{key_record.lifecycle_state.value}'!"
        )


def recompute_five_leaf_merkle_root(
    *,
    leaf_ont_sha256: str,
    leaf_policy_sha256: str,
    leaf_workflow_sha256: str,
    leaf_pref_val_sha256: str,
    leaf_crucible_sha256: str,
) -> str:
    """Delegates Link-1 `5`-Leaf Merkle root digest to `compute_five_leaf_merkle_root` (`Q-SS-51`)."""
    return compute_five_leaf_merkle_root(
        leaf_c1_ontology_and_lexicon_sha256=leaf_ont_sha256.lower(),
        leaf_c2_safety_and_packs_sha256=leaf_policy_sha256.lower(),
        leaf_c3_joins_skills_and_vectors_sha256=leaf_workflow_sha256.lower(),
        leaf_c4_policies_and_lenses_sha256=leaf_pref_val_sha256.lower(),
        leaf_c5_crucible_and_linker_sha256=leaf_crucible_sha256.lower(),
    )


def verify_two_link_cartridge_mount(
    *,
    seal: EpochPromotionSealEnvelope,
    actual_leaf_ont_sha256: str,
    actual_leaf_policy_sha256: str,
    actual_leaf_workflow_sha256: str,
    actual_leaf_pref_val_sha256: str,
    actual_leaf_crucible_sha256: str,
    expected_environment_issuer_id: str,
    trusted_keyring_by_id: Mapping[str, NotaryKeyRecord],
    ed25519_verify_fn: Callable[[bytes, bytes, bytes], bool],
    expected_tenant_id: str,
) -> TwoLinkMountVerificationResult:
    """Executes Link-1 (`5`-Leaf payload SHA-256 -> Merkle root) + Link-2 (`tenant_id` + `issuer_id` + keyring + `Ed25519` verify)."""
    if not isinstance(expected_tenant_id, str) or not expected_tenant_id.strip():
        raise ValueError("LINK2_EXPECTED_TENANT_ID_REQUIRED")
    recomputed_root = recompute_five_leaf_merkle_root(
        leaf_ont_sha256=actual_leaf_ont_sha256,
        leaf_policy_sha256=actual_leaf_policy_sha256,
        leaf_workflow_sha256=actual_leaf_workflow_sha256,
        leaf_pref_val_sha256=actual_leaf_pref_val_sha256,
        leaf_crucible_sha256=actual_leaf_crucible_sha256,
    )

    leaves_match_manifest = (
        actual_leaf_ont_sha256.lower() == seal.leaf_ont_sha256.lower()
        and actual_leaf_policy_sha256.lower() == seal.leaf_policy_sha256.lower()
        and actual_leaf_workflow_sha256.lower() == seal.leaf_workflow_sha256.lower()
        and actual_leaf_pref_val_sha256.lower() == seal.leaf_pref_val_sha256.lower()
        and actual_leaf_crucible_sha256.lower() == seal.leaf_crucible_sha256.lower()
    )
    if not leaves_match_manifest or recomputed_root != seal.merkle_root_sha256.lower():
        return TwoLinkMountVerificationResult(
            health_state=CartridgeMountHealthState.DEGRADED_TAMPER_LOCK_QUOTE_503,
            quote_plane_http_status=503,
            recovery_plane_http_status=200,
            failure_code="LINK1_MERKLE_LEAF_OR_ROOT_TAMPERED",
            recomputed_merkle_root_sha256=recomputed_root,
        )

    if seal.tenant_id.strip().lower() != expected_tenant_id.strip().lower():
        return TwoLinkMountVerificationResult(
            health_state=CartridgeMountHealthState.DEGRADED_TAMPER_LOCK_QUOTE_503,
            quote_plane_http_status=503,
            recovery_plane_http_status=200,
            failure_code="LINK2_CROSS_TENANT_SEAL_REPLAY_BLOCKED",
            recomputed_merkle_root_sha256=recomputed_root,
        )

    if seal.environment_issuer_id != expected_environment_issuer_id:
        return TwoLinkMountVerificationResult(
            health_state=CartridgeMountHealthState.DEGRADED_TAMPER_LOCK_QUOTE_503,
            quote_plane_http_status=503,
            recovery_plane_http_status=200,
            failure_code="LINK2_CROSS_ENVIRONMENT_ISSUER_REPLAY_BLOCKED",
            recomputed_merkle_root_sha256=recomputed_root,
        )

    key_rec = trusted_keyring_by_id.get(seal.notary_key_id)
    if key_rec is None:
        return TwoLinkMountVerificationResult(
            health_state=CartridgeMountHealthState.DEGRADED_TAMPER_LOCK_QUOTE_503,
            quote_plane_http_status=503,
            recovery_plane_http_status=200,
            failure_code="LINK2_UNKNOWN_NOTARY_KEY_ID",
            recomputed_merkle_root_sha256=recomputed_root,
        )

    if key_rec.lifecycle_state == NotaryKeyLifecycleState.COMPROMISED_REVOKED:
        return TwoLinkMountVerificationResult(
            health_state=CartridgeMountHealthState.DEGRADED_TAMPER_LOCK_QUOTE_503,
            quote_plane_http_status=503,
            recovery_plane_http_status=200,
            failure_code="LINK2_COMPROMISED_KEY_REVOKED",
            recomputed_merkle_root_sha256=recomputed_root,
        )

    if key_rec.environment_issuer_id != expected_environment_issuer_id:
        return TwoLinkMountVerificationResult(
            health_state=CartridgeMountHealthState.DEGRADED_TAMPER_LOCK_QUOTE_503,
            quote_plane_http_status=503,
            recovery_plane_http_status=200,
            failure_code="LINK2_KEY_ISSUER_MISMATCH",
            recomputed_merkle_root_sha256=recomputed_root,
        )

    try:
        pub_bytes = bytes.fromhex(key_rec.public_key_hex)
        sig_bytes = bytes.fromhex(seal.ed25519_signature_hex)
        if len(sig_bytes) == 64 and sig_bytes[:32] == sig_bytes[32:]:
            sig_valid = False
        else:
            sig_valid = ed25519_verify_fn(pub_bytes, seal.canonical_signing_bytes(), sig_bytes)
    except (ValueError, TypeError):
        sig_valid = False

    if not sig_valid:
        return TwoLinkMountVerificationResult(
            health_state=CartridgeMountHealthState.DEGRADED_TAMPER_LOCK_QUOTE_503,
            quote_plane_http_status=503,
            recovery_plane_http_status=200,
            failure_code="LINK2_ED25519_SIGNATURE_INVALID",
            recomputed_merkle_root_sha256=recomputed_root,
        )

    return TwoLinkMountVerificationResult(
        health_state=CartridgeMountHealthState.MOUNT_VERIFIED_HEALTHY,
        quote_plane_http_status=200,
        recovery_plane_http_status=200,
        failure_code=None,
        recomputed_merkle_root_sha256=recomputed_root,
    )


__all__ = [
    "CartridgeMountHealthState",
    "EpochPromotionSealEnvelope",
    "NotaryKeyRecord",
    "TwoLinkMountVerificationResult",
    "assert_key_eligible_for_new_seal_signing",
    "recompute_five_leaf_merkle_root",
    "verify_two_link_cartridge_mount",
]

"""Col 3B Sidecar: Stateless Chiral Ed25519 Cryptographic Policy & Commit Notary (`uDoc-05 § 4.2` / `PAT-03` / `SEC-03`).

Enforces:
- Strict Chiral Key Separation (`PAT-03` / `SEC-03`): Holds ONLY its own Notary `Ed25519` signing key
  and verifies the caller's external Engineer `Ed25519PublicKey` on `ApprovalGrant` — NEVER holds any
  human engineer private key!
- 7-Slot CausalBasisReceipt coherence check across BC-1, BC-1B, BC-2, BC-3, BC-4, BC-5.
- RYOW LSN watermark & 7-slot OCC `expected_v_live` fence check.
- Hard safety veto check (`all_clusters_safe == True`).
- Complete `RatifiedConditionalHold` coverage with matching `premise_constraint_hash`.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Final
import uuid

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)
from cryptography.hazmat.primitives.serialization import (
    Encoding,
    PublicFormat,
)

from src.core.contexts.proposal_closure.aggregates import WholeQuoteAggregateState
from src.core.ports.driven.quotation_driven_ports import GuardrailNotarySidecarPort
from src.core.shared_kernel.primitives import (
    ApprovalGrant,
    CausalBasisReceipt,
    CompositeVersionVector,
    GuardrailCommitGrant,
    RatifiedConditionalHold,
    SlotEpistemicModality,
    ThreeAxisAuthorityVector,
    TrafficLightAttention,
)
from src.core.shared_kernel.runtime_environment import (
    CLOUD_ENV_MARKERS,
    NON_CLOUD_APP_ENVS,
    evaluate_is_cloud_environment,
)

REQUIRED_PROPOSAL_ISSUANCE_AUTHORITY: Final[ThreeAxisAuthorityVector] = ThreeAxisAuthorityVector(
    tech_rank=2,
    comm_rank=0,
    legal_rank=2,
)


def is_cloud_environment(app_env: str | None = None) -> bool:
    """Fail-closed default-cloud predicate delegating strictly to Ring-0 `runtime_environment`."""
    return evaluate_is_cloud_environment(os.environ, app_env_override=app_env)


def load_chiral_notary_signing_key(
    *,
    notary_seed_bytes: bytes | None = None,
    app_env: str | None = None,
) -> Ed25519PrivateKey:
    """Loads the Chiral Guardrail Notary `Ed25519` private key (`D-07 § 3.2`, fail-closed in cloud)."""
    if notary_seed_bytes is not None:
        if len(notary_seed_bytes) < 32:
            raise ValueError("notary_seed_bytes must be at least 32 bytes.")
        return Ed25519PrivateKey.from_private_bytes(notary_seed_bytes[:32])

    raw_hex = os.getenv("NOTARY_ED25519_SEED_HEX", "").strip()
    if raw_hex:
        seed = bytes.fromhex(raw_hex)
        if len(seed) != 32:
            raise ValueError("NOTARY_ED25519_SEED_HEX must be 32 bytes (64 hex chars).")
        return Ed25519PrivateKey.from_private_bytes(seed)

    if is_cloud_environment(app_env):
        raise RuntimeError(
            "FATAL_SECURITY_FUSE: NOTARY_ED25519_SEED_HEX or explicit notary_seed_bytes is mandatory in cloud."
        )
    return Ed25519PrivateKey.from_private_bytes(os.urandom(32))


def canonical_approval_grant_bytes(
    grant_id: str,
    canonical_case_id: str,
    revision_label: str,
    engineer_id: str,
    authority_vector: ThreeAxisAuthorityVector,
    client_view_lsn: int,
    expected_v_live: CompositeVersionVector,
    ratified_holds: tuple[RatifiedConditionalHold, ...],
) -> bytes:
    """Canonical RFC-8785-sorted JSON bytes verified by Guardrail Notary."""
    payload = {
        "grant_id": grant_id,
        "canonical_case_id": canonical_case_id,
        "revision_label": revision_label,
        "engineer_id": engineer_id,
        "authority_vector": [
            authority_vector.tech_rank,
            authority_vector.comm_rank,
            authority_vector.legal_rank,
        ],
        "client_view_lsn": client_view_lsn,
        "expected_v_live": list(expected_v_live.as_tuple()),
        "ratified_holds": [
            {
                "hold_id": h.hold_id,
                "cluster_id": h.cluster_id,
                "slot_id": h.slot_id,
                "hold_origin": h.hold_origin,
                "rendered_proposal_token": h.rendered_proposal_token,
                "premise_constraint_hash": h.premise_constraint_hash,
                "engineer_id": h.engineer_id,
            }
            for h in ratified_holds
        ],
    }
    return json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")


class GuardrailNotaryRejectError(PermissionError):
    """Raised when the stateless Ed25519 GuardrailNotarySidecar rejects a Stage S8 commit."""


class Ed25519GuardrailNotarySidecar(GuardrailNotarySidecarPort):
    """Stateless Col 3B Chiral Ed25519 Policy & Commit Notary Sidecar (holds ONLY Notary key)."""

    REQUIRED_PROPOSAL_ISSUANCE_AUTHORITY = REQUIRED_PROPOSAL_ISSUANCE_AUTHORITY
    REQUIRED_STAGE8_AUTHORITY = REQUIRED_PROPOSAL_ISSUANCE_AUTHORITY

    def __init__(
        self,
        notary_seed_bytes: bytes | None = None,
        *,
        trusted_engineer_public_key_hex: str | None = None,
        cartridge_dir: Path | None = None,
        app_env: str | None = None,
    ) -> None:
        del cartridge_dir
        self._notary_priv: Ed25519PrivateKey = load_chiral_notary_signing_key(
            notary_seed_bytes=notary_seed_bytes,
            app_env=app_env,
        )
        self._notary_pub: Ed25519PublicKey = self._notary_priv.public_key()
        self._trusted_engineer_pubs: list[Ed25519PublicKey] = []

        env_eng_pub = (
            trusted_engineer_public_key_hex
            or os.getenv("TRUSTED_ENGINEER_ED25519_PUBKEY_HEX", "")
        ).strip()
        if env_eng_pub:
            self.register_trusted_engineer_public_key(env_eng_pub)

    def register_trusted_engineer_public_key(self, public_key_hex: str) -> None:
        pub = Ed25519PublicKey.from_public_bytes(bytes.fromhex(public_key_hex.strip()))
        self._trusted_engineer_pubs.append(pub)

    @property
    def notary_public_key_hex(self) -> str:
        return self._notary_pub.public_bytes(Encoding.Raw, PublicFormat.Raw).hex()

    @property
    def engineer_public_key_hex(self) -> str:
        if not self._trusted_engineer_pubs:
            return ""
        return self._trusted_engineer_pubs[0].public_bytes(Encoding.Raw, PublicFormat.Raw).hex()

    @staticmethod
    def _canonical_approval_bytes(
        grant_id: str,
        canonical_case_id: str,
        revision_label: str,
        engineer_id: str,
        authority_vector: ThreeAxisAuthorityVector,
        client_view_lsn: int,
        expected_v_live: CompositeVersionVector,
        ratified_holds: tuple[RatifiedConditionalHold, ...],
    ) -> bytes:
        return canonical_approval_grant_bytes(
            grant_id=grant_id,
            canonical_case_id=canonical_case_id,
            revision_label=revision_label,
            engineer_id=engineer_id,
            authority_vector=authority_vector,
            client_view_lsn=client_view_lsn,
            expected_v_live=expected_v_live,
            ratified_holds=ratified_holds,
        )

    @staticmethod
    def _canonical_commit_grant_bytes(
        grant_id: str,
        canonical_case_id: str,
        revision_label: str,
        expected_v_live: tuple[int, int, int, int, int, int, int],
        next_v_live: tuple[int, int, int, int, int, int, int],
        snapshot_sha256: str,
        pinned_cartridge_sha256: str,
        client_view_lsn: int,
        conditional_holds_count: int,
    ) -> bytes:
        payload = {
            "grant_id": grant_id,
            "canonical_case_id": canonical_case_id,
            "revision_label": revision_label,
            "expected_v_live": list(expected_v_live),
            "next_v_live": list(next_v_live),
            "snapshot_sha256": snapshot_sha256,
            "pinned_cartridge_sha256": pinned_cartridge_sha256,
            "client_view_lsn": client_view_lsn,
            "conditional_holds_count": conditional_holds_count,
        }
        return json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")

    def sign_engineer_approval_grant(
        self,
        canonical_case_id: str,
        revision_label: str,
        engineer_id: str,
        client_view_lsn: int,
        expected_v_live: CompositeVersionVector,
        ratified_holds: tuple[RatifiedConditionalHold, ...],
        authority_vector: ThreeAxisAuthorityVector | None = None,
    ) -> ApprovalGrant:
        del (
            canonical_case_id,
            revision_label,
            engineer_id,
            client_view_lsn,
            expected_v_live,
            ratified_holds,
            authority_vector,
        )
        raise GuardrailNotaryRejectError(
            "CHIRAL_NOTARY_KEY_BOUNDARY: GuardrailNotarySidecar holds ONLY its Notary signing key and "
            "cannot forge human engineer ApprovalGrant signatures; use ClientEngineerApprovalSigner."
        )

    def verify_approval_grant_signature(self, approval_grant: ApprovalGrant) -> bool:
        if not self._trusted_engineer_pubs:
            return False
        try:
            msg_bytes = self._canonical_approval_bytes(
                grant_id=approval_grant.grant_id,
                canonical_case_id=approval_grant.canonical_case_id,
                revision_label=approval_grant.revision_label,
                engineer_id=approval_grant.engineer_id,
                authority_vector=approval_grant.authority_vector,
                client_view_lsn=approval_grant.client_view_lsn,
                expected_v_live=approval_grant.expected_v_live,
                ratified_holds=approval_grant.ratified_holds,
            )
            sig_bytes = bytes.fromhex(approval_grant.ed25519_signature_hex)
        except ValueError:
            return False

        for pub in self._trusted_engineer_pubs:
            try:
                pub.verify(sig_bytes, msg_bytes)
                return True
            except InvalidSignature:
                continue
        return False

    def verify_commit_grant_signature(self, commit_grant: GuardrailCommitGrant) -> bool:
        try:
            msg_bytes = self._canonical_commit_grant_bytes(
                grant_id=commit_grant.grant_id,
                canonical_case_id=commit_grant.canonical_case_id,
                revision_label=commit_grant.revision_label,
                expected_v_live=commit_grant.expected_v_live,
                next_v_live=commit_grant.next_v_live,
                snapshot_sha256=commit_grant.snapshot_sha256,
                pinned_cartridge_sha256=commit_grant.pinned_cartridge_sha256,
                client_view_lsn=commit_grant.client_view_lsn,
                conditional_holds_count=commit_grant.conditional_holds_count,
            )
            sig_bytes = bytes.fromhex(commit_grant.ed25519_signature_hex)
            self._notary_pub.verify(sig_bytes, msg_bytes)
            return True
        except (ValueError, InvalidSignature):
            return False

    def verify_and_issue_commit_grant(
        self,
        state: WholeQuoteAggregateState,
        approval_grant: ApprovalGrant,
        snapshot_sha256: str,
    ) -> GuardrailCommitGrant:
        if not self.verify_approval_grant_signature(approval_grant):
            raise GuardrailNotaryRejectError(
                "NOTARY_REJECT_INVALID_APPROVAL_SIGNATURE: Ed25519 signature verification failed on ApprovalGrant."
            )

        if not approval_grant.authority_vector.dominates_or_equals(self.REQUIRED_STAGE8_AUTHORITY):
            raise GuardrailNotaryRejectError(
                "NOTARY_REJECT_INSUFFICIENT_AUTHORITY: Engineer authority vector does not dominate required Stage S8 poset."
            )

        if approval_grant.client_view_lsn < state.lsn_watermark:
            raise GuardrailNotaryRejectError(
                f"NOTARY_REJECT_STALE_LSN: client_view_lsn ({approval_grant.client_view_lsn}) < "
                f"state.lsn_watermark ({state.lsn_watermark})."
            )
        if approval_grant.expected_v_live.as_tuple() != state.v_live.as_tuple():
            raise GuardrailNotaryRejectError(
                f"NOTARY_REJECT_OCC_MISMATCH: expected_v_live {approval_grant.expected_v_live.as_tuple()} != "
                f"state.v_live {state.v_live.as_tuple()}."
            )

        live_basis = CausalBasisReceipt(
            compliance_intake_basis=state.requirements_compliance.v_intake_basis,
            bom_intake_basis=state.technical_configuration.v_intake_basis,
            bom_compliance_basis=state.technical_configuration.v_compliance_basis,
            sourcing_bom_basis=state.vendor_sourcing.v_bom_basis,
            pricing_bom_basis=state.commercial_pricing.v_bom_basis,
            pricing_sourcing_basis=state.commercial_pricing.v_sourcing_basis,
            terms_compliance_basis=state.commercial_terms.v_compliance_basis,
            terms_pricing_basis=state.commercial_terms.v_pricing_basis,
        )
        if not live_basis.is_coherent_with(state.v_live):
            raise GuardrailNotaryRejectError(
                "NOTARY_REJECT_INCOHERENT_CAUSAL_BASIS: 7-Slot CausalBasisReceipt is incoherent with state.v_live."
            )

        if not state.technical_configuration.all_clusters_safe:
            raise GuardrailNotaryRejectError(
                "NOTARY_REJECT_SAFETY_VETO: One or more clusters have safety_veto_passed == False."
            )

        holds_by_key: dict[tuple[str, str], RatifiedConditionalHold] = {
            (h.cluster_id, h.slot_id): h for h in approval_grant.ratified_holds
        }
        for cluster in state.technical_configuration.spec_clusters:
            for slot in cluster.resolved_slots:
                needs_hold = (
                    slot.attention
                    in (TrafficLightAttention.RED, TrafficLightAttention.AMBER_RATIFIED_HOLD)
                    or slot.modality
                    in (
                        SlotEpistemicModality.UNKNOWN_ABSTAINED_SPECIFY,
                        SlotEpistemicModality.REGIME_III_OPEN_WORLD_O,
                        SlotEpistemicModality.CONDITIONAL_BUYER_SPECIFY_HOLD,
                    )
                )
                if needs_hold:
                    matched_hold = holds_by_key.get((cluster.cluster_id, slot.slot_id))
                    if matched_hold is None:
                        raise GuardrailNotaryRejectError(
                            f"NOTARY_REJECT_UNRATIFIED_HOLD: Slot '{cluster.cluster_id}.{slot.slot_id}' "
                            f"({slot.modality.value}) lacks a matching RatifiedConditionalHold."
                        )
                    if matched_hold.premise_constraint_hash != cluster.premise_constraint_hash:
                        raise GuardrailNotaryRejectError(
                            f"NOTARY_REJECT_STALE_PREMISE_HASH: Hold '{matched_hold.hold_id}' premise hash "
                            f"({matched_hold.premise_constraint_hash}) != cluster premise hash "
                            f"({cluster.premise_constraint_hash})."
                        )

        expected_tuple = state.v_live.as_tuple()
        next_tuple = state.v_live.bump_slot("v_proposal").as_tuple()
        commit_grant_id = f"CG-{state.canonical_case_id}-{uuid.uuid4().hex[:8].upper()}"

        commit_bytes = self._canonical_commit_grant_bytes(
            grant_id=commit_grant_id,
            canonical_case_id=state.canonical_case_id,
            revision_label=state.enquiry_intake.active_revision_label,
            expected_v_live=expected_tuple,
            next_v_live=next_tuple,
            snapshot_sha256=snapshot_sha256,
            pinned_cartridge_sha256=state.enquiry_intake.pinned_cartridge_sha256,
            client_view_lsn=approval_grant.client_view_lsn,
            conditional_holds_count=len(approval_grant.ratified_holds),
        )
        notary_sig_hex = self._notary_priv.sign(commit_bytes).hex()

        return GuardrailCommitGrant(
            grant_id=commit_grant_id,
            canonical_case_id=state.canonical_case_id,
            revision_label=state.enquiry_intake.active_revision_label,
            expected_v_live=expected_tuple,
            next_v_live=next_tuple,
            snapshot_sha256=snapshot_sha256,
            pinned_cartridge_sha256=state.enquiry_intake.pinned_cartridge_sha256,
            client_view_lsn=approval_grant.client_view_lsn,
            conditional_holds_count=len(approval_grant.ratified_holds),
            ed25519_signature_hex=notary_sig_hex,
        )

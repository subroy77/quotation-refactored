"""Ring 0 Single-Source Frozen Quote Snapshot Signing & WORM Chain Verifier (`LIVE-BUG-10`, `D3`).

Pure Python 3.12 stdlib leaf (`0` floats, `0` `Any`, `0` SDKs, `0` tenant nouns).
Guarantees byte-for-byte identity between `IssueFrozenQuoteUseCase` (Writer),
`060.sql` / `067.sql` `commit_verified_copilot_turn` (SQL), and `VerifyOfflineReplayUseCase` (Reader):
  * Excludes ephemeral `client_view_lsn` (never persisted in `demand_frozen_quote_snapshots`)
  * Binds `kleppmann_fencing_token = expected_turn_seq + 1` matching `060:935` `v_next_turn`
  * Mirrors `060:834-842` SHA-256 WORM chain digest formula verbatim
"""

from __future__ import annotations

import hashlib
import json
from uuid import UUID

from src.core.shared_kernel.worm_ledger import (
    CryptographicReproducibilityVector,
    canonicalize_jcs_bytes,
    compute_reproducibility_vector_jcs_sha256,
)


def _reject_json_float_token(raw_token: str) -> int:
    raise ValueError(f"BINARY_FLOAT_TOKEN_FORBIDDEN_IN_LIFTED_ENVELOPE:{raw_token}")


def build_demand_frozen_snapshot_signable_bytes(
    *,
    tenant_id: UUID,
    quote_case_uuid: UUID,
    revision_label: str,
    repro_vector: CryptographicReproducibilityVector,
) -> tuple[str, bytes]:
    """Builds canonical RFC-8785 JCS signable bytes using ONLY persisted 040 snapshot columns."""
    repro_vector_sha256 = compute_reproducibility_vector_jcs_sha256(repro_vector)
    signable_bytes = canonicalize_jcs_bytes(
        {
            "authority_grant_chain_sha256": repro_vector.authority_grant_chain_sha256,
            "kleppmann_fencing_token": repro_vector.kleppmann_fencing_token,
            "prev_worm_chain_sha256": repro_vector.prev_worm_chain_sha256,
            "quote_case_uuid": str(quote_case_uuid),
            "reproducibility_vector_sha256": repro_vector_sha256,
            "revision_label": revision_label,
            "tenant_id": str(tenant_id),
            "v_live_sealed": list(repro_vector.v_live_sealed),
        }
    )
    return repro_vector_sha256, signable_bytes


def compute_sql_060_worm_row_chain_sha256(
    *,
    prev_worm_chain_sha256: str,
    turn_payload_sha256: str,
    notary_ed25519_sig_hex: str,
) -> str:
    """Exact mirror of `060.sql:834-842`: `sha256(prev || ':' || turn_payload_sha || ':' || sig)`."""
    preimage = f"{prev_worm_chain_sha256}:{turn_payload_sha256}:{notary_ed25519_sig_hex}"
    return hashlib.sha256(preimage.encode("utf-8")).hexdigest()


def verify_sql_060_worm_row_chain_sha256(
    *,
    expected_row_chain_sha256: str,
    prev_worm_chain_sha256: str,
    turn_payload_sha256: str,
    notary_ed25519_sig_hex: str,
) -> bool:
    """Returns `True` iff persisted `worm_chain_sha256` matches `060.sql:834-842`."""
    computed = compute_sql_060_worm_row_chain_sha256(
        prev_worm_chain_sha256=prev_worm_chain_sha256,
        turn_payload_sha256=turn_payload_sha256,
        notary_ed25519_sig_hex=notary_ed25519_sig_hex,
    )
    return computed == expected_row_chain_sha256.strip().lower()


def verify_deterministic_lifted_envelope_replay(
    repro_vector: CryptographicReproducibilityVector,
    canonical_envelope_bytes: bytes,
) -> bool:
    """Zero-RPC deterministic RFC-8785 JCS & 10-Tuple cross-check for `VerifyOfflineReplayUseCase`."""
    if not canonical_envelope_bytes:
        return False
    try:
        decoded_text = canonical_envelope_bytes.decode("utf-8")
        parsed = json.loads(decoded_text, parse_float=_reject_json_float_token)
    except (UnicodeDecodeError, ValueError, TypeError):
        return False
    if not isinstance(parsed, dict):
        return False
    try:
        recomputed_jcs = canonicalize_jcs_bytes(parsed)
    except (ValueError, TypeError):
        return False
    if recomputed_jcs != canonical_envelope_bytes:
        return False
    if hashlib.sha256(recomputed_jcs).hexdigest() != repro_vector.lifted_symbolic_envelope_merkle_root:
        return False
    if "v_live_sealed" in parsed and parsed["v_live_sealed"] != list(repro_vector.v_live_sealed):
        return False
    if (
        "pinned_epoch_sha256" in parsed
        and str(parsed["pinned_epoch_sha256"]).strip().lower() != repro_vector.cartridge_merkle_root
    ):
        return False
    return True


__all__: tuple[str, ...] = (
    "build_demand_frozen_snapshot_signable_bytes",
    "compute_sql_060_worm_row_chain_sha256",
    "verify_deterministic_lifted_envelope_replay",
    "verify_sql_060_worm_row_chain_sha256",
)

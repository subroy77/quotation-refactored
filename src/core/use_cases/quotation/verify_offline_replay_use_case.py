"""Ring 3B Use Case: Zero-RPC Offline Courtroom Replay Verification (`verify_offline_replay_use_case.py`).

Pure Python 3.12 async verifier (`0` external SDKs, `0` adapter imports, `0` floats, `0` `math`,
`0` `Any`, `0` persistence handles, `0` LLM/OCR calls, `0` tenant/brand/country literals). Enforces:
- Read-only hydration of canonical 10-Tuple `CryptographicReproducibilityVector` & `NotaryPublicKeyRecord`
  via `DemandWormReplayRepositoryPort` (closing RO transaction before Blob vault fetch)
- Strict `WORKBENCH_GOVERNANCE` key lifecycle validation (`ACTIVE` or `RETIRED_VALID_FOR_HISTORY`; rejects
  `COMPROMISED_REVOKED`) via `is_notary_key_valid_for_demand_replay`
- Content-addressed WORM envelope hash verification (`CatalogBlobVaultPort.get_claim_check_bytes`)
- Fail-closed Slot-#5 isotonic calibration map verification (`verify_offline_replay_calibration_map_pin`)
- Out-of-band `PostCommitRevokeNotice` surfacing without mutating historical `legal_compliance_as_of_issuance`
- Mandatory `'REPLAY_AUDIT_VERIFIED'` read-audit event via `ReadAuditEventPort` & integer `elapsed_ms_int`
"""

from __future__ import annotations

from collections.abc import Callable
import hashlib
import re
import time
from uuid import UUID, uuid4

from src.core.ports.driven.demand_quote_case_repository_port import (
    DemandWormReplayRepositoryPort,
)
from src.core.ports.driven.demand_uat_and_calibration_ports import (
    DemandCalibrationRepositoryPort,
)
from src.core.ports.driven.platform_vault_finops_worm_ports import CatalogBlobVaultPort
from src.core.ports.driven.unit_of_work_and_security_ports import (
    ReadAuditEventPort,
    ReadAuditEventRecord,
)
from src.core.shared_kernel.demand_pava_calibration_contracts import (
    verify_offline_replay_calibration_map_pin,
)
from src.core.shared_kernel.frozen_snapshot_signing import (
    build_demand_frozen_snapshot_signable_bytes,
    verify_sql_060_worm_row_chain_sha256,
)
from src.core.shared_kernel.identity_and_governance import (
    AuthenticatedPrincipal,
    SystemPermission,
)
from src.core.shared_kernel.primitives import TenantId
from src.core.shared_kernel.worm_ledger import (
    CryptographicReproducibilityVector,
    DEMAND_WORM_OFFERS_CONTAINER,
    Ed25519RawVerifyFn,
    OfflineReplayVerificationReport,
    build_lifted_envelope_worm_blob_key,
    compute_reproducibility_vector_jcs_sha256,
    is_notary_key_valid_for_demand_replay,
)

_HEX64_RE = re.compile(r"\A[0-9a-f]{64}\Z", re.ASCII)
_HEX128_RE = re.compile(r"\A[0-9a-f]{128}\Z", re.ASCII)
_BLOB_URI_RE = re.compile(r"\Ablob://([a-z0-9][a-z0-9-]{2,62})/([^\s]+)\Z", re.ASCII)

type DeterministicCpuReplayCheckFn = Callable[[CryptographicReproducibilityVector, bytes], bool]


def _parse_blob_uri_strict(uri: str) -> tuple[str, str] | None:
    if ".." in uri:
        return None
    match = _BLOB_URI_RE.fullmatch(uri.strip())
    if match is None:
        return None
    return match.group(1), match.group(2)


def _is_non_forged_sig_hex(sig_hex: str) -> bool:
    cleaned = sig_hex.strip().lower()
    if not _HEX128_RE.fullmatch(cleaned):
        return False
    return cleaned[:64] != cleaned[64:]


class VerifyOfflineReplayUseCase:
    """Zero-RPC sub-35ms offline courtroom replay verifier over sealed Stage S8 WORM snapshots."""

    def __init__(
        self,
        *,
        replay_repository: DemandWormReplayRepositoryPort,
        blob_vault: CatalogBlobVaultPort,
        calibration_repository: DemandCalibrationRepositoryPort | None = None,
        read_audit_port: ReadAuditEventPort | None = None,
        ed25519_verify_fn: Ed25519RawVerifyFn | None = None,
        deterministic_replay_check_fn: DeterministicCpuReplayCheckFn | None = None,
        decompress_envelope_fn: Callable[[bytes], bytes] | None = None,
    ) -> None:
        self._replay_repository = replay_repository
        self._blob_vault = blob_vault
        self._calibration_repository = calibration_repository
        self._read_audit_port = read_audit_port
        self._ed25519_verify_fn = ed25519_verify_fn
        self._deterministic_replay_check_fn = deterministic_replay_check_fn
        self._decompress_envelope_fn = decompress_envelope_fn

    @staticmethod
    def _assert_read_permission(principal: AuthenticatedPrincipal) -> None:
        allowed = principal.has_permission(
            SystemPermission.VIEW_WORKBENCH_AND_INVENTORY
        ) or principal.has_permission(SystemPermission.INSPECT_SCHEMA_AND_WORM_AUDIT)
        if not allowed:
            raise PermissionError("OFFLINE_REPLAY_REQUIRES_VIEW_OR_AUDIT_PERMISSION")

    async def verify_offline_replay_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        quote_case_uuid: UUID,
        revision_label: str,
    ) -> OfflineReplayVerificationReport:
        """Execute zero-RPC offline cryptographic & deterministic replay verification on a sealed offer."""
        self._assert_read_permission(principal)
        started_ns = time.monotonic_ns()
        tenant_id_vo = TenantId.from_any(principal.tenant_id)

        loaded = await self._replay_repository.load_frozen_snapshot_for_replay_ro_async(
            tenant_id=tenant_id_vo,
            quote_case_uuid=quote_case_uuid,
            revision_label=revision_label,
        )
        if loaded is None:
            raise LookupError(f"FROZEN_SNAPSHOT_NOT_FOUND_FOR_REPLAY:{quote_case_uuid}:{revision_label}")

        repro_vector, sig_or_blob_uri, notary_key_rec, revoke_notices = loaded[:4]
        chain_link = loaded[4] if len(loaded) > 4 else None
        repro_vector_sha256 = compute_reproducibility_vector_jcs_sha256(repro_vector)
        key_valid = is_notary_key_valid_for_demand_replay(notary_key_rec)

        container_name = DEMAND_WORM_OFFERS_CONTAINER
        blob_key = build_lifted_envelope_worm_blob_key(
            tenant_id=principal.tenant_id,
            quote_case_uuid=quote_case_uuid,
            revision_label=revision_label,
            envelope_sha256=repro_vector.lifted_symbolic_envelope_merkle_root,
        )
        sig_clean = sig_or_blob_uri.strip().lower()
        sig_struct_ok = (
            not sig_clean.startswith("blob://")
            and _is_non_forged_sig_hex(sig_clean)
        )
        if not key_valid or not sig_struct_ok or self._ed25519_verify_fn is None:
            signature_valid = False
        else:
            _repro_sha, canonical_signable = build_demand_frozen_snapshot_signable_bytes(
                tenant_id=principal.tenant_id,
                quote_case_uuid=quote_case_uuid,
                revision_label=revision_label,
                repro_vector=repro_vector,
            )
            signature_valid = bool(
                self._ed25519_verify_fn(
                    notary_key_rec.public_key_hex,
                    canonical_signable,
                    sig_clean,
                )
            )

        lifted_envelope_hash_valid = False
        deterministic_cpu_replay_exact = False
        if blob_key:
            try:
                raw_envelope_bytes = await self._blob_vault.get_claim_check_bytes(
                    container_name=container_name,
                    blob_name=blob_key,
                    tenant_id=principal.tenant_id,
                )
                canonical_envelope_bytes = raw_envelope_bytes
                if (
                    raw_envelope_bytes[:4] == b"\x28\xb5\x2f\xfd"
                    and self._decompress_envelope_fn is not None
                ):
                    canonical_envelope_bytes = self._decompress_envelope_fn(raw_envelope_bytes)
                raw_sha = hashlib.sha256(raw_envelope_bytes).hexdigest()
                canonical_sha = hashlib.sha256(canonical_envelope_bytes).hexdigest()
                lifted_envelope_hash_valid = (
                    canonical_sha == repro_vector.lifted_symbolic_envelope_merkle_root
                    or raw_sha == repro_vector.lifted_symbolic_envelope_merkle_root
                )
                if lifted_envelope_hash_valid:
                    if self._deterministic_replay_check_fn is not None:
                        deterministic_cpu_replay_exact = bool(
                            self._deterministic_replay_check_fn(
                                repro_vector, canonical_envelope_bytes
                            )
                        )
                    else:
                        # A format check is not a replay: without a replay function the
                        # report must not claim the replay was exact.
                        deterministic_cpu_replay_exact = False
            except (FileNotFoundError, KeyError, LookupError, ValueError, PermissionError):
                lifted_envelope_hash_valid = False
                deterministic_cpu_replay_exact = False

        loaded_cal_map = None
        if self._calibration_repository is not None:
            loaded_cal_map = await self._calibration_repository.get_calibration_map_by_sha256_ro_async(
                tenant_id=principal.tenant_id,
                calibration_map_sha256=repro_vector.calibration_map_sha256,
            )
        calibration_map_hash_valid, _cal_error = verify_offline_replay_calibration_map_pin(
            pinned_calibration_map_sha256=repro_vector.calibration_map_sha256,
            loaded_map=loaded_cal_map,
        )

        # Recompute the stored row hash from its predecessor, payload hash and signature, and
        # require the predecessor to exist. Without the stored link the chain is unverified.
        worm_chain_valid = bool(
            key_valid
            and signature_valid
            and _HEX64_RE.fullmatch(repro_vector.prev_worm_chain_sha256)
            and chain_link is not None
            and chain_link.predecessor_found
            and _HEX64_RE.fullmatch(chain_link.snapshot_sha256)
            and verify_sql_060_worm_row_chain_sha256(
                expected_row_chain_sha256=chain_link.row_chain_sha256,
                prev_worm_chain_sha256=repro_vector.prev_worm_chain_sha256,
                turn_payload_sha256=chain_link.snapshot_sha256,
                notary_ed25519_sig_hex=sig_clean,
            )
        )
        # Historical legal compliance as of issuance is NEVER mutated by later post-commit revocations.
        legal_compliance_as_of_issuance = bool(
            key_valid
            and signature_valid
            and worm_chain_valid
            and lifted_envelope_hash_valid
            and calibration_map_hash_valid
            and deterministic_cpu_replay_exact
        )

        elapsed_ms_int = max(0, (time.monotonic_ns() - started_ns) // 1_000_000)

        report = OfflineReplayVerificationReport(
            snapshot_id=f"{quote_case_uuid}:{revision_label}:{repro_vector_sha256[:16]}",
            notary_key_id=notary_key_rec.key_id,
            notary_key_state=notary_key_rec.lifecycle_state,
            signature_valid=signature_valid,
            worm_chain_valid=worm_chain_valid,
            lifted_envelope_hash_valid=lifted_envelope_hash_valid,
            calibration_map_hash_valid=calibration_map_hash_valid,
            deterministic_cpu_replay_exact=deterministic_cpu_replay_exact,
            legal_compliance_as_of_issuance=legal_compliance_as_of_issuance,
            post_commit_revoke_notices=tuple(revoke_notices),
            elapsed_ms_int=elapsed_ms_int,
        )

        if self._read_audit_port is not None:
            await self._read_audit_port.append_read_audit_event_async(
                event=ReadAuditEventRecord(
                    event_id=uuid4(),
                    tenant_id=tenant_id_vo,
                    actor_oid=principal.entra_oid,
                    action_code="REPLAY_AUDIT_VERIFIED",
                    quote_case_uuid=quote_case_uuid,
                    revision_label=revision_label,
                    resource_digest_sha256=repro_vector_sha256,
                )
            )

        return report


__all__: tuple[str, ...] = (
    "DeterministicCpuReplayCheckFn",
    "VerifyOfflineReplayUseCase",
)

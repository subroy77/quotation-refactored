"""Ring 0 Shared Kernel Hash-Chained Governance WORM Ledger & RFC-8785 JCS Verifier.

Pure Python stdlib `hashlib` + `json` canonicalization (`0` Crypto SDKs, `0` floats, `0` `Any`,
`0` tenant strings); cryptographic `Ed25519` signing/verification is injected across the port boundary.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
import hashlib
import json
import re
from uuid import UUID, uuid4

from src.core.shared_kernel.primitives import JsonObject, JsonValue, is_binary_float_value

GENESIS_CHAIN_SHA256: str = "0" * 64
_HEX40_RE = re.compile(r"\A[0-9a-f]{40}\Z", re.ASCII)
_HEX64_RE = re.compile(r"\A[0-9a-f]{64}\Z", re.ASCII)
_SAFE_REVISION_LABEL_RE = re.compile(r"\A[A-Za-z0-9][A-Za-z0-9._-]{0,15}\Z", re.ASCII)
DEMAND_WORM_OFFERS_CONTAINER: str = "demand-issued-worm-offers"
MAX_DEMAND_WORM_BLOB_KEY_CHARS: int = 221
MAX_DEMAND_WORM_CLAIM_URI_CHARS: int = 254
DEMAND_WORKBENCH_KEY_ROLE_SCOPE: str = "WORKBENCH_GOVERNANCE"

type Ed25519RawVerifyFn = Callable[[str, bytes, str], bool]


class WormGovernanceEventType(StrEnum):
    """Canonical `event_type` values enforced by Migrations `004` & `067`."""

    GOVERNANCE_PIN_VERIFIED = "GOVERNANCE_PIN_VERIFIED"
    PRE_EPOCH_CRYPTO_PURGE = "PRE_EPOCH_CRYPTO_PURGE"
    EPOCH_WORM_SEALED = "EPOCH_WORM_SEALED"
    COMMERCIAL_SUPERSEDED = "COMMERCIAL_SUPERSEDED"
    EXPIRED_CERTIFICATE_BLOCKED = "EXPIRED_CERTIFICATE_BLOCKED"
    EMERGENCY_SAFETY_REVOKED = "EMERGENCY_SAFETY_REVOKED"
    FINOPS_ENVELOPE_TOPUP = "FINOPS_ENVELOPE_TOPUP"
    SYNC_DAEMON_GOVERNANCE_CHANGE = "SYNC_DAEMON_GOVERNANCE_CHANGE"
    ROUTING_ROSTER_POLICY_CHANGED = "ROUTING_ROSTER_POLICY_CHANGED"
    FINOPS_CASE_CAP_EXTENDED = "FINOPS_CASE_CAP_EXTENDED"
    LANE2_RULE_OR_JOIN_ACTIVATED = "LANE2_RULE_OR_JOIN_ACTIVATED"
    STATUTORY_CERT_RATIFIED = "STATUTORY_CERT_RATIFIED"
    STATUTORY_CERT_REVOKED = "STATUTORY_CERT_REVOKED"
    SAFETY_RECALL_TRIGGERED = "SAFETY_RECALL_TRIGGERED"
    E0_BREAK_GLASS_SOLO_SEAL = "E0_BREAK_GLASS_SOLO_SEAL"
    SUPPLY_COMPILATION_BRAKE_MUTATED = "SUPPLY_COMPILATION_BRAKE_MUTATED"
    DEV_RAW_PROMPT_EXPOSURE_AUDIT = "DEV_RAW_PROMPT_EXPOSURE_AUDIT"
    TRACE_DETAIL_LEVEL_CHANGED = "TRACE_DETAIL_LEVEL_CHANGED"
    USER_ACCESS_ROLE_PROPOSED = "USER_ACCESS_ROLE_PROPOSED"
    USER_ACCESS_ROLE_GRANTED = "USER_ACCESS_ROLE_GRANTED"
    USER_ACCESS_REVOKED = "USER_ACCESS_REVOKED"
    NORMATIVE_PACK_RELEASE_SEALED = "NORMATIVE_PACK_RELEASE_SEALED"


class NotaryKeyLifecycleState(StrEnum):
    """Three-state `notary_public_keys` lifecycle (`Q-SS-32`)."""

    ACTIVE = "ACTIVE"
    RETIRED_VALID_FOR_HISTORY = "RETIRED_VALID_FOR_HISTORY"
    RETIRED_VERIFY_ONLY = "RETIRED_VALID_FOR_HISTORY"
    COMPROMISED_REVOKED = "COMPROMISED_REVOKED"


@dataclass(frozen=True, slots=True)
class NotaryPublicKeyRecord:
    """Immutable view of a `notary_public_keys` row."""

    key_id: str
    tenant_id: str
    public_key_hex: str
    is_active: bool
    activated_at_utc: str
    retired_at_utc: str | None = None
    compromised_revoked_at_utc: str | None = None
    key_role_scope: str = "WORKBENCH_GOVERNANCE"

    @property
    def lifecycle_state(self) -> NotaryKeyLifecycleState:
        if self.compromised_revoked_at_utc is not None:
            return NotaryKeyLifecycleState.COMPROMISED_REVOKED
        if not self.is_active or self.retired_at_utc is not None:
            return NotaryKeyLifecycleState.RETIRED_VALID_FOR_HISTORY
        return NotaryKeyLifecycleState.ACTIVE


@dataclass(frozen=True, slots=True)
class WormGovernancePinInput:
    """Command input for appending a signed row to `supply_governance_worm_ledger`."""

    event_id: UUID
    tenant_id: UUID
    event_type: WormGovernanceEventType
    file_sha256: str
    entra_tid: UUID
    entra_oid: UUID
    actor_display_snapshot: str
    roles_exercised: tuple[str, ...]
    token_uti: str
    auth_mode: str
    reason_code: str
    decision_payload: JsonObject
    claim_check_uri: str | None = None
    artifact_id: UUID | None = None
    epoch_id: str | None = None


def build_governance_pin_not_applied_input(
    original: WormGovernancePinInput,
    *,
    failure: BaseException,
) -> WormGovernancePinInput:
    """Follow-up pin recording that the action announced by `original` was not applied.

    Governance pins are appended before the guarded state change (the change stores the pin's
    event id), so a rejected change would otherwise leave a signed record of something that
    never happened. The ledger is append-only: the correction is a second signed row that
    names the first.
    """
    payload: JsonObject = {
        "action": "GOVERNANCE_ACTION_NOT_APPLIED",
        "voided_event_id": str(original.event_id),
        "voided_reason_code": original.reason_code,
        "voided_file_sha256": original.file_sha256,
        "failure_kind": type(failure).__name__,
        "failure_detail": str(failure)[:300],
    }
    return WormGovernancePinInput(
        event_id=uuid4(),
        tenant_id=original.tenant_id,
        event_type=original.event_type,
        file_sha256=hashlib.sha256(canonicalize_jcs_bytes(payload)).hexdigest(),
        entra_tid=original.entra_tid,
        entra_oid=original.entra_oid,
        actor_display_snapshot=original.actor_display_snapshot,
        roles_exercised=original.roles_exercised,
        token_uti=original.token_uti,
        auth_mode=original.auth_mode,
        reason_code=f"NOT_APPLIED:{original.reason_code}",
        decision_payload=payload,
        artifact_id=original.artifact_id,
        epoch_id=original.epoch_id,
    )


async def apply_or_void_governance_pin_async[T](
    worm_notary: object,
    pin_input: WormGovernancePinInput,
    guarded_change: Awaitable[T],
) -> T:
    """Await the state change a pin announced; if it fails, append a `NOT_APPLIED` pin and re-raise."""
    try:
        return await guarded_change
    except Exception as failure:
        try:
            await worm_notary.append_signed_governance_pin(  # type: ignore[attr-defined]
                build_governance_pin_not_applied_input(pin_input, failure=failure)
            )
        except Exception:  # noqa: BLE001 - the original failure is the one the caller must see
            pass
        raise


@dataclass(frozen=True, slots=True)
class WormGovernanceLedgerRow:
    """Persisted, hash-chained, and `Ed25519`-signed row from `supply_governance_worm_ledger`."""

    seq_id: int
    event_id: str
    tenant_id: str
    event_type: str
    file_sha256: str
    claim_check_uri: str | None
    artifact_id: str | None
    epoch_id: str | None
    entra_tid: str
    entra_oid: str
    actor_display_snapshot: str
    roles_exercised: tuple[str, ...]
    token_uti: str
    auth_mode: str
    reason_code: str
    decision_payload: JsonObject
    payload_jcs_sha256: str
    notary_key_id: str
    notary_ed25519_sig_hex: str
    prev_chain_sha256: str
    row_chain_sha256: str
    recorded_at_utc: str
    signature_verified: bool = True


@dataclass(frozen=True, slots=True)
class WormChainVerificationReport:
    """Audit verification result over an ordered sequence of `WormGovernanceLedgerRow` entries."""

    chain_valid: bool
    checked_row_count: int
    head_chain_sha256: str
    failure_reason: str | None = None
    total_count: int | None = None
    filtered_count: int | None = None


def _reject_floats_recursive(val: JsonValue | object) -> None:
    if is_binary_float_value(val):
        raise TypeError("Floating-point values are forbidden in RFC-8785 JCS governance payloads; use int or str.")
    if isinstance(val, Mapping):
        for k, v in val.items():
            if not isinstance(k, str):
                raise TypeError("Governance JSON object keys must be strings.")
            _reject_floats_recursive(v)
    elif isinstance(val, Sequence) and not isinstance(val, (str, bytes, bytearray)):
        for item in val:
            _reject_floats_recursive(item)


def _jcs_key_ordered(val: object) -> object:
    """Copies `val` with every mapping's keys in RFC 8785 order (by UTF-16 code unit).

    Sorting Python strings orders by code point. The two orders differ only when a key holds a
    character above U+FFFF next to one in U+E000..U+FFFF; for every other key, ASCII included,
    the output is byte-for-byte what `sort_keys=True` produced.
    """
    if isinstance(val, Mapping):
        if all(isinstance(k, str) for k in val):
            ordered = sorted(val.items(), key=lambda kv: kv[0].encode("utf-16-be", "surrogatepass"))
        else:
            ordered = sorted(val.items())
        return {k: _jcs_key_ordered(v) for k, v in ordered}
    if isinstance(val, (list, tuple)):
        return [_jcs_key_ordered(item) for item in val]
    return val


def canonicalize_jcs_bytes(obj: JsonObject | JsonValue) -> bytes:
    """Deterministic RFC-8785 JCS UTF-8 serializer over float-free JSON mappings/sequences/primitives.

    One deliberate difference from RFC 8785: integers are written exactly at any size. The RFC
    formats numbers as ECMAScript doubles, which loses precision above 2**53; a verifier in
    another language must treat such values as exact integers too.
    """
    _reject_floats_recursive(obj)
    return json.dumps(
        _jcs_key_ordered(obj),
        ensure_ascii=False,
        sort_keys=False,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")


def build_signable_worm_envelope(
    *,
    event_id: str,
    tenant_id: str,
    event_type: str,
    file_sha256: str,
    claim_check_uri: str | None,
    artifact_id: str | None,
    epoch_id: str | None,
    entra_tid: str,
    entra_oid: str,
    roles_exercised: tuple[str, ...],
    token_uti: str,
    auth_mode: str,
    reason_code: str,
    payload_jcs_sha256: str,
    prev_chain_sha256: str,
    notary_key_id: str,
) -> bytes:
    """Builds exact canonical UTF-8 message bytes signed by `Ed25519` and hashed into `row_chain_sha256`."""
    envelope: dict[str, JsonValue] = {
        "artifact_id": artifact_id,
        "auth_mode": auth_mode,
        "claim_check_uri": claim_check_uri,
        "entra_oid": entra_oid.lower(),
        "entra_tid": entra_tid.lower(),
        "epoch_id": epoch_id,
        "event_id": event_id.lower(),
        "event_type": event_type,
        "file_sha256": file_sha256.lower(),
        "notary_key_id": notary_key_id,
        "payload_jcs_sha256": payload_jcs_sha256.lower(),
        "prev_chain_sha256": prev_chain_sha256.lower(),
        "reason_code": reason_code,
        "roles_exercised": sorted(roles_exercised),
        "tenant_id": tenant_id.lower(),
        "token_uti": token_uti,
    }
    return canonicalize_jcs_bytes(envelope)


def compute_worm_row_chain_sha256(
    *,
    prev_chain_sha256: str,
    signable_envelope_bytes: bytes,
    notary_ed25519_sig_hex: str,
) -> str:
    """Computes `SHA-256(prev_chain_sha256 || ':' || sha256(envelope) || ':' || sig_hex)`."""
    env_sha = hashlib.sha256(signable_envelope_bytes).hexdigest()
    material = f"{prev_chain_sha256.lower()}:{env_sha}:{notary_ed25519_sig_hex.lower()}".encode("utf-8")
    return hashlib.sha256(material).hexdigest()


def verify_worm_ledger_chain_and_signatures(
    rows_ascending: tuple[WormGovernanceLedgerRow, ...],
    public_keys_by_id: Mapping[str, NotaryPublicKeyRecord],
    ed25519_verify_fn: Ed25519RawVerifyFn,
    *,
    expected_start_prev_sha256: str | None = GENESIS_CHAIN_SHA256,
) -> WormChainVerificationReport:
    """Verifies JCS payload digest, `prev -> row` hash continuity, key non-compromise, and `Ed25519` signatures."""
    if not rows_ascending:
        return WormChainVerificationReport(
            chain_valid=True,
            checked_row_count=0,
            head_chain_sha256=expected_start_prev_sha256 or GENESIS_CHAIN_SHA256,
        )

    expected_prev = expected_start_prev_sha256
    last_hash = GENESIS_CHAIN_SHA256

    for idx, row in enumerate(rows_ascending):
        if expected_prev is not None and row.prev_chain_sha256.lower() != expected_prev.lower():
            return WormChainVerificationReport(
                chain_valid=False,
                checked_row_count=idx,
                head_chain_sha256=last_hash,
                failure_reason=(
                    f"HASH_CHAIN_BREAK at seq_id={row.seq_id}: expected prev_chain_sha256={expected_prev}, "
                    f"found {row.prev_chain_sha256}."
                ),
            )

        recomputed_payload_sha = hashlib.sha256(canonicalize_jcs_bytes(row.decision_payload)).hexdigest()
        if recomputed_payload_sha != row.payload_jcs_sha256.lower():
            return WormChainVerificationReport(
                chain_valid=False,
                checked_row_count=idx,
                head_chain_sha256=last_hash,
                failure_reason=f"PAYLOAD_JCS_TAMPERED at seq_id={row.seq_id}.",
            )

        key_rec = public_keys_by_id.get(row.notary_key_id)
        if key_rec is None:
            return WormChainVerificationReport(
                chain_valid=False,
                checked_row_count=idx,
                head_chain_sha256=last_hash,
                failure_reason=f"UNKNOWN_NOTARY_KEY_ID '{row.notary_key_id}' at seq_id={row.seq_id}.",
            )
        if str(key_rec.tenant_id).strip().lower() != str(row.tenant_id).strip().lower():
            return WormChainVerificationReport(
                chain_valid=False,
                checked_row_count=idx,
                head_chain_sha256=last_hash,
                failure_reason=f"NOTARY_KEY_TENANT_MISMATCH '{row.notary_key_id}' at seq_id={row.seq_id}.",
            )
        if key_rec.lifecycle_state == NotaryKeyLifecycleState.COMPROMISED_REVOKED:
            return WormChainVerificationReport(
                chain_valid=False,
                checked_row_count=idx,
                head_chain_sha256=last_hash,
                failure_reason=f"COMPROMISED_NOTARY_KEY '{row.notary_key_id}' at seq_id={row.seq_id}.",
            )

        signable_bytes = build_signable_worm_envelope(
            event_id=row.event_id,
            tenant_id=row.tenant_id,
            event_type=row.event_type,
            file_sha256=row.file_sha256,
            claim_check_uri=row.claim_check_uri,
            artifact_id=row.artifact_id,
            epoch_id=row.epoch_id,
            entra_tid=row.entra_tid,
            entra_oid=row.entra_oid,
            roles_exercised=row.roles_exercised,
            token_uti=row.token_uti,
            auth_mode=row.auth_mode,
            reason_code=row.reason_code,
            payload_jcs_sha256=row.payload_jcs_sha256,
            prev_chain_sha256=row.prev_chain_sha256,
            notary_key_id=row.notary_key_id,
        )
        if not ed25519_verify_fn(key_rec.public_key_hex, signable_bytes, row.notary_ed25519_sig_hex):
            return WormChainVerificationReport(
                chain_valid=False,
                checked_row_count=idx,
                head_chain_sha256=last_hash,
                failure_reason=f"ED25519_SIGNATURE_INVALID at seq_id={row.seq_id}.",
            )

        recomputed_row_sha = compute_worm_row_chain_sha256(
            prev_chain_sha256=row.prev_chain_sha256,
            signable_envelope_bytes=signable_bytes,
            notary_ed25519_sig_hex=row.notary_ed25519_sig_hex,
        )
        if recomputed_row_sha != row.row_chain_sha256.lower():
            return WormChainVerificationReport(
                chain_valid=False,
                checked_row_count=idx,
                head_chain_sha256=last_hash,
                failure_reason=f"ROW_CHAIN_DIGEST_MISMATCH at seq_id={row.seq_id}.",
            )

        last_hash = row.row_chain_sha256.lower()
        expected_prev = last_hash

    return WormChainVerificationReport(
        chain_valid=True,
        checked_row_count=len(rows_ascending),
        head_chain_sha256=last_hash,
    )


def _require_lower_hex(field_name: str, value: str, pattern: re.Pattern[str]) -> None:
    if not isinstance(value, str) or not pattern.fullmatch(value):
        raise ValueError(f"INVALID_HEX_DIGEST:{field_name}")


def _is_strict_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


@dataclass(frozen=True, slots=True)
class CryptographicReproducibilityVector:
    """Canonical 10-Tuple reproducibility seal enabling sub-35ms 0-RPC 5-year offline replay."""

    kernel_git_sha: str
    cartridge_merkle_root: str
    demand_evidence_merkle_root: str
    lifted_symbolic_envelope_merkle_root: str
    calibration_map_sha256: str
    v_live_sealed: tuple[int, int, int, int, int, int, int]
    compliance_and_scope_envelope_sha256: str
    authority_grant_chain_sha256: str
    prev_worm_chain_sha256: str
    kleppmann_fencing_token: int

    def __post_init__(self) -> None:
        _require_lower_hex("kernel_git_sha", self.kernel_git_sha, _HEX40_RE)
        _require_lower_hex("cartridge_merkle_root", self.cartridge_merkle_root, _HEX64_RE)
        _require_lower_hex(
            "demand_evidence_merkle_root",
            self.demand_evidence_merkle_root,
            _HEX64_RE,
        )
        _require_lower_hex(
            "lifted_symbolic_envelope_merkle_root",
            self.lifted_symbolic_envelope_merkle_root,
            _HEX64_RE,
        )
        _require_lower_hex("calibration_map_sha256", self.calibration_map_sha256, _HEX64_RE)
        _require_lower_hex(
            "compliance_and_scope_envelope_sha256",
            self.compliance_and_scope_envelope_sha256,
            _HEX64_RE,
        )
        _require_lower_hex(
            "authority_grant_chain_sha256",
            self.authority_grant_chain_sha256,
            _HEX64_RE,
        )
        _require_lower_hex("prev_worm_chain_sha256", self.prev_worm_chain_sha256, _HEX64_RE)
        if len(self.v_live_sealed) != 7 or any(
            not _is_strict_int(slot) or slot < 0 for slot in self.v_live_sealed
        ):
            raise ValueError("INVALID_SEVEN_SLOT_V_LIVE_SEALED")
        if not _is_strict_int(self.kleppmann_fencing_token) or self.kleppmann_fencing_token < 1:
            raise ValueError("INVALID_KLEPPMANN_FENCING_TOKEN")


@dataclass(frozen=True, slots=True)
class PostCommitRevokeNotice:
    """Out-of-band safety notice when B_revoke(t_now) minus B_revoke(t_issued) is non-empty."""

    revoked_epoch_sha256: str
    revoked_at_utc: str
    affected_spec_group_ids: tuple[str, ...]
    advisory_summary: str


@dataclass(frozen=True, slots=True)
class FrozenSnapshotChainLink:
    """Stored hash-chain link of a frozen snapshot, as needed to re-verify it offline."""

    row_chain_sha256: str
    snapshot_sha256: str
    predecessor_found: bool


@dataclass(frozen=True, slots=True)
class OfflineReplayVerificationReport:
    """Sub-35ms 0-RPC offline courtroom verification receipt returned by GET .../replay-verify."""

    snapshot_id: str
    notary_key_id: str
    notary_key_state: NotaryKeyLifecycleState | None
    signature_valid: bool
    worm_chain_valid: bool
    lifted_envelope_hash_valid: bool
    calibration_map_hash_valid: bool
    deterministic_cpu_replay_exact: bool
    legal_compliance_as_of_issuance: bool
    post_commit_revoke_notices: tuple[PostCommitRevokeNotice, ...]
    elapsed_ms_int: int


def is_notary_key_valid_for_demand_replay(record: NotaryPublicKeyRecord | None) -> bool:
    """Accepts only WORKBENCH_GOVERNANCE keys in ACTIVE or RETIRED_VALID_FOR_HISTORY state."""
    if record is None:
        return False
    if record.key_role_scope != DEMAND_WORKBENCH_KEY_ROLE_SCOPE:
        return False
    return record.lifecycle_state in (
        NotaryKeyLifecycleState.ACTIVE,
        NotaryKeyLifecycleState.RETIRED_VALID_FOR_HISTORY,
    )


def compute_reproducibility_vector_jcs_sha256(
    vector: CryptographicReproducibilityVector,
) -> str:
    """Computes float-free RFC-8785 JCS SHA-256 digest of the canonical 10-Tuple."""
    payload: dict[str, JsonValue] = {
        "kernel_git_sha": vector.kernel_git_sha,
        "cartridge_merkle_root": vector.cartridge_merkle_root,
        "demand_evidence_merkle_root": vector.demand_evidence_merkle_root,
        "lifted_symbolic_envelope_merkle_root": vector.lifted_symbolic_envelope_merkle_root,
        "calibration_map_sha256": vector.calibration_map_sha256,
        "v_live_sealed": list(vector.v_live_sealed),
        "compliance_and_scope_envelope_sha256": vector.compliance_and_scope_envelope_sha256,
        "authority_grant_chain_sha256": vector.authority_grant_chain_sha256,
        "prev_worm_chain_sha256": vector.prev_worm_chain_sha256,
        "kleppmann_fencing_token": vector.kleppmann_fencing_token,
    }
    return hashlib.sha256(canonicalize_jcs_bytes(payload)).hexdigest()


def build_lifted_envelope_worm_blob_key(
    *,
    tenant_id: UUID | None,
    quote_case_uuid: UUID,
    revision_label: str,
    envelope_sha256: str,
) -> str:
    """Builds leading tenant-prefixed full-64-hex container-relative blob_name (<= 221 chars)."""
    if tenant_id is None:
        raise PermissionError("TENANT_ID_REQUIRED_FOR_DEMAND_VAULT")
    clean_rev = revision_label.strip()
    if ".." in clean_rev or not _SAFE_REVISION_LABEL_RE.fullmatch(clean_rev):
        raise ValueError("INVALID_REVISION_LABEL_FOR_WORM_BLOB_KEY")
    clean_sha = envelope_sha256.strip().lower()
    if not _HEX64_RE.fullmatch(clean_sha):
        raise ValueError("NON_CONTENT_ADDRESSED_BLOB_FORBIDDEN")
    key = (
        f"{str(tenant_id).lower()}/offers/{str(quote_case_uuid).lower()}/{clean_rev}/"
        f"lifted_envelope-{clean_sha}.json.zst"
    )
    if len(key) > MAX_DEMAND_WORM_BLOB_KEY_CHARS:
        raise ValueError("WORM_BLOB_KEY_EXCEEDS_221_CHAR_LIMIT")
    return key


def build_lifted_envelope_worm_blob_uri(
    *,
    tenant_id: UUID | None,
    quote_case_uuid: UUID,
    revision_label: str,
    envelope_sha256: str,
) -> str:
    """Builds canonical PG16 blob://demand-issued-worm-offers/... Claim-Check URI (<= 254 chars)."""
    blob_key = build_lifted_envelope_worm_blob_key(
        tenant_id=tenant_id,
        quote_case_uuid=quote_case_uuid,
        revision_label=revision_label,
        envelope_sha256=envelope_sha256,
    )
    uri = f"blob://{DEMAND_WORM_OFFERS_CONTAINER}/{blob_key}"
    if len(uri) > MAX_DEMAND_WORM_CLAIM_URI_CHARS:
        raise ValueError("WORM_CLAIM_URI_EXCEEDS_254_CHAR_LIMIT")
    return uri


__all__: tuple[str, ...] = (
    "CryptographicReproducibilityVector",
    "DEMAND_WORKBENCH_KEY_ROLE_SCOPE",
    "DEMAND_WORM_OFFERS_CONTAINER",
    "Ed25519RawVerifyFn",
    "FrozenSnapshotChainLink",
    "apply_or_void_governance_pin_async",
    "build_governance_pin_not_applied_input",
    "GENESIS_CHAIN_SHA256",
    "MAX_DEMAND_WORM_BLOB_KEY_CHARS",
    "MAX_DEMAND_WORM_CLAIM_URI_CHARS",
    "NotaryKeyLifecycleState",
    "NotaryPublicKeyRecord",
    "OfflineReplayVerificationReport",
    "PostCommitRevokeNotice",
    "WormChainVerificationReport",
    "WormGovernanceEventType",
    "WormGovernanceLedgerRow",
    "WormGovernancePinInput",
    "build_lifted_envelope_worm_blob_key",
    "build_lifted_envelope_worm_blob_uri",
    "build_signable_worm_envelope",
    "canonicalize_jcs_bytes",
    "compute_reproducibility_vector_jcs_sha256",
    "compute_worm_row_chain_sha256",
    "is_notary_key_valid_for_demand_replay",
    "verify_worm_ledger_chain_and_signatures",
)

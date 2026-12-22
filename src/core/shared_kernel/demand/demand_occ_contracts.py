"""Ring 0 Shared Kernel Client If-Match 7-Slot OCC, Rebase & Claim-Check Contracts (`Q-DS-36`).

Pure Python stdlib frozen value objects and helpers (`0` upward imports, `0` floats, `0` `Any`, `0` math).
Enforces `P-44` (`\\A...\\Z` + `re.ASCII`) and `P-47` strict non-bool integer validation.
"""

from __future__ import annotations

from dataclasses import dataclass
import re
from uuid import UUID

from src.core.shared_kernel.primitives import CompositeVersionVector, WalLsn

_IF_MATCH_TOKEN_RE = re.compile(
    r'\A"?v:(\d+)\.(\d+)\.(\d+)\.(\d+)\.(\d+)\.(\d+)\.(\d+):t:(\d+)"?\Z',
    re.ASCII,
)

_SHA256_LOWER_HEX_RE = re.compile(r"\A[0-9a-f]{64}\Z", re.ASCII)

MAX_SAFE_BLOB_KEY_CHARS: int = 221

INLINE_GLASSBOX_OVERFLOW_TRIGGER_BYTES: int = 56320

INLINE_GLASSBOX_SQL_HARD_CAP_BYTES: int = 65536


@dataclass(frozen=True, slots=True)
class IfMatchConcurrencyToken:
    """Client-supplied full 7-slot version vector and turn sequence OCC concurrency token."""

    expected_v_live: CompositeVersionVector
    expected_turn_seq: int

    def __post_init__(self) -> None:
        if (
            isinstance(self.expected_turn_seq, bool)
            or not isinstance(self.expected_turn_seq, int)
            or self.expected_turn_seq < 0
        ):
            raise ValueError(f"INVALID_NEGATIVE_TURN_SEQ: {self.expected_turn_seq}")
        if any(
            isinstance(slot, bool) or not isinstance(slot, int) or slot < 0
            for slot in self.expected_v_live.as_tuple()
        ):
            raise ValueError("INVALID_NEGATIVE_VERSION_VECTOR_SLOT")

    @classmethod
    def parse_http_header(cls, raw_header: str) -> IfMatchConcurrencyToken:
        if not isinstance(raw_header, str):
            raise ValueError(f"INVALID_IF_MATCH_CONCURRENCY_TOKEN: {raw_header!r}")
        match = _IF_MATCH_TOKEN_RE.fullmatch(raw_header.strip())
        if not match:
            raise ValueError(f"INVALID_IF_MATCH_CONCURRENCY_TOKEN: {raw_header!r}")
        slots = tuple(int(match.group(idx)) for idx in range(1, 8))
        turn_seq = int(match.group(8))
        return cls(
            expected_v_live=CompositeVersionVector.from_tuple(slots),
            expected_turn_seq=turn_seq,
        )

    def to_http_etag(self) -> str:
        slots = ".".join(str(v) for v in self.expected_v_live.as_tuple())
        return f'"v:{slots}:t:{self.expected_turn_seq}"'


@dataclass(frozen=True, slots=True)
class OccTurnConflictDetail:
    """Structured HTTP 409 payload detailing 7-slot OCC, preemption, or stale-screen LSN conflict."""

    quote_case_uuid: UUID
    revision_label: str
    conflict_code: str
    client_expected_v_live: CompositeVersionVector
    client_expected_turn_seq: int
    server_v_live: CompositeVersionVector
    server_turn_seq: int
    server_preemption_epoch: int
    server_wal_lsn: WalLsn | None
    conflicting_spec_group_ids: tuple[str, ...]
    server_mutated_spec_group_ids: tuple[str, ...]
    disjoint_rebase_eligible: bool


@dataclass(frozen=True, slots=True)
class ClaimCheckOverflowReceipt:
    """Content-addressed pre-tx zstd Claim-Check receipt stored when Glassbox exceeds 56,320 B."""

    tenant_id: UUID
    quote_case_uuid: UUID
    container_name: str
    blob_key: str
    compressed_sha256: str
    uncompressed_byte_length: int
    compressed_byte_length: int


def build_turn_claim_check_blob_key(
    *,
    tenant_id: UUID | None,
    quote_case_uuid: UUID,
    compressed_sha256: str,
) -> str:
    """Build container-relative leading-tenant 64-hex blob_name (153 <= 221 chars); put_claim_check_blob returns blob://demand-rfq-sanitized/{key} (181 chars)."""
    if tenant_id is None:
        raise PermissionError("TENANT_ID_REQUIRED_FOR_DEMAND_VAULT")
    if not isinstance(compressed_sha256, str) or not _SHA256_LOWER_HEX_RE.fullmatch(compressed_sha256):
        raise ValueError("NON_CONTENT_ADDRESSED_BLOB_FORBIDDEN")
    key = f"{tenant_id}/turns/{quote_case_uuid}/{compressed_sha256}.json.zst"
    if len(key) > MAX_SAFE_BLOB_KEY_CHARS:
        raise ValueError(f"BLOB_KEY_EXCEEDS_MAX_LENGTH: {len(key)}")
    return key


def evaluate_disjoint_rebase_eligibility(
    *,
    human_target_spec_group_ids: tuple[str, ...],
    server_mutated_spec_group_ids: tuple[str, ...],
    expected_v_intake: int,
    server_v_intake: int,
    expected_epoch_sha256: str,
    server_epoch_sha256: str,
) -> tuple[bool, tuple[str, ...]]:
    """Determine whether a 409 OCC conflict qualifies for safe 1-click disjoint group rebase."""
    overlap = tuple(
        sorted(set(human_target_spec_group_ids).intersection(server_mutated_spec_group_ids))
    )
    eligible = (
        len(overlap) == 0
        and expected_v_intake == server_v_intake
        and expected_epoch_sha256 == server_epoch_sha256
    )
    return eligible, overlap


__all__: tuple[str, ...] = (
    "ClaimCheckOverflowReceipt",
    "INLINE_GLASSBOX_OVERFLOW_TRIGGER_BYTES",
    "INLINE_GLASSBOX_SQL_HARD_CAP_BYTES",
    "IfMatchConcurrencyToken",
    "MAX_SAFE_BLOB_KEY_CHARS",
    "OccTurnConflictDetail",
    "build_turn_claim_check_blob_key",
    "evaluate_disjoint_rebase_eligibility",
)

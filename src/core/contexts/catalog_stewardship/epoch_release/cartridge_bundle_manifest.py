"""Pure Core Unidirectional `.tar.zst` Cartridge Bundle & Detached Partition Hydration Contracts (`src/core/domain/supply_cartridge_bundle_manifest.py` — Q-SS-34).

Coordinates (`RULE-03`):
- [Row 1: System of Record + Row 7: Infrastructure Plumbing x Col 1: In-Engine Pure Symbolic Core]
- Is It a Sidecar?: NO (`0` SDKs, `0` floats, `0` tenant/domain strings; enforces Write-Ahead `.tar.zst` -> PG16 `ATTACH PARTITION` order).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
import json
import re

from src.core.shared_kernel.supply.supply_assembly_kernel_contracts import (
    CANONICAL_ARCHIVE_ENTRY_PATHS,
    CANONICAL_SKILL_ENTRY_RE,
    validate_tar_zst_member_allowlist,
)

_CANONICAL_SKILL_ENTRY_RE = CANONICAL_SKILL_ENTRY_RE
_SHA256_LOWER_HEX_RE = re.compile(r"\A[0-9a-f]{64}\Z", re.ASCII)

MAX_DECOMPRESSED_BUNDLE_BYTES: int = 134_217_728  # 128 MiB zstd decompression-bomb ceiling
MAX_PINNED_LOCKFILE_BYTES: int = 2048  # <= 2 KB Git-tracked pointer lockfile


class PromotionPersistencePhase(StrEnum):
    """Strict unidirectional Write-Ahead persistence ordering (`Q-SS-34 § 2`)."""

    PHASE_1_WORM_BUNDLE_SEALED = "PHASE_1_WORM_BUNDLE_SEALED"
    PHASE_2_DETACHED_PARTITIONS_INDEXED = "PHASE_2_DETACHED_PARTITIONS_INDEXED"
    PHASE_3_ATTACHED_AND_POINTER_FLIPPED = "PHASE_3_ATTACHED_AND_POINTER_FLIPPED"


class VectorBinaryEncodingKind(StrEnum):
    """Zero-JSON IEEE-754 little-endian binary shard format for `vectors_fp32.bin` (`Q-SS-34 § 2.3`)."""

    IEEE754_FP32_LITTLE_ENDIAN = "IEEE754_FP32_LITTLE_ENDIAN"


@dataclass(frozen=True, slots=True)
class BinaryVectorShardDescriptor:
    """Metadata header validating `vectors_fp32.bin` byte geometry (`vector_count * dimension * 4`)."""

    entry_path: str
    encoding: VectorBinaryEncodingKind
    vector_count: int
    dimension: int
    byte_length: int
    sha256_hex: str

    def __post_init__(self) -> None:
        if self.entry_path != "vectors_fp32.bin":
            raise ValueError(f"Expected entry_path='vectors_fp32.bin', got '{self.entry_path}'.")
        if self.vector_count < 0 or self.dimension <= 0:
            raise ValueError("Vector count must be >= 0 and dimension must be > 0.")
        expected_bytes = self.vector_count * self.dimension * 4
        if self.byte_length != expected_bytes:
            raise ValueError(
                f"VECTOR_SHARD_SIZE_MISMATCH: byte_length={self.byte_length} != {self.vector_count}*{self.dimension}*4 ({expected_bytes})!"
            )
        if not _SHA256_LOWER_HEX_RE.fullmatch(self.sha256_hex):
            raise ValueError("sha256_hex must be a 64-character lowercase hex digest.")


@dataclass(frozen=True, slots=True)
class PinnedEpochGitLockfile:
    """`<= 2 KB` Git-tracked pointer (`pinned_epoch.lock.json`) eliminating `40 MB` Git JSON merge diffs (`Q-SS-34 § 2.4`)."""

    schema_version: str
    tenant_id: str
    cartridge_epoch_id: str
    activation_seq: int
    merkle_root_sha256: str
    worm_bundle_blob_uri: str
    worm_bundle_sha256: str
    environment_issuer_id: str
    notary_key_id: str

    def to_canonical_json(self) -> str:
        payload = {
            "activation_seq": self.activation_seq,
            "cartridge_epoch_id": self.cartridge_epoch_id,
            "environment_issuer_id": self.environment_issuer_id,
            "merkle_root_sha256": self.merkle_root_sha256,
            "notary_key_id": self.notary_key_id,
            "schema_version": self.schema_version,
            "tenant_id": self.tenant_id,
            "worm_bundle_blob_uri": self.worm_bundle_blob_uri,
            "worm_bundle_sha256": self.worm_bundle_sha256,
        }
        rendered = json.dumps(payload, indent=2, sort_keys=True) + "\n"
        if len(rendered.encode("utf-8")) > MAX_PINNED_LOCKFILE_BYTES:
            raise ValueError(
                f"LOCKFILE_BUDGET_EXCEEDED: pinned_epoch.lock.json exceeded {MAX_PINNED_LOCKFILE_BYTES} bytes!"
            )
        return rendered


def validate_archive_entry_allowlist(entry_paths_in_order: tuple[str, ...]) -> None:
    """Enforces `MANIFEST.sig.json` at index `0` and rejects Zip-Slip / unknown archive entries (`Q-SS-34` / `Q-SS-51`)."""
    validate_tar_zst_member_allowlist(entry_paths_in_order)


def assert_write_ahead_promotion_preconditions(
    *,
    worm_bundle_blob_verified: bool,
    worm_bundle_sha256: str,
    detached_chunks_partition_built: bool,
    detached_hnsw_and_gin_indexes_built: bool,
    detached_synonyms_partition_built: bool,
) -> PromotionPersistencePhase:
    """Blocks PG16 `ATTACH PARTITION` & active-epoch pointer flip unless WORM `.tar.zst` and detached indexes are sealed (`Q-SS-34 § 3`)."""
    if not worm_bundle_blob_verified or not _SHA256_LOWER_HEX_RE.fullmatch(worm_bundle_sha256):
        raise ValueError(
            "WRITE_AHEAD_BUNDLE_MISSING: Sealed `.tar.zst` WORM bundle must be verified in Blob Storage before PG16 promotion!"
        )
    if not (
        detached_chunks_partition_built
        and detached_hnsw_and_gin_indexes_built
        and detached_synonyms_partition_built
    ):
        raise ValueError(
            "DETACHED_PARTITION_UNINDEXED: Detached retrieval/synonym partitions and HNSW+GIN indexes must finish outside lock before ATTACH PARTITION!"
        )
    return PromotionPersistencePhase.PHASE_3_ATTACHED_AND_POINTER_FLIPPED

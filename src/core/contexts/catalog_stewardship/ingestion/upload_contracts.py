"""Pure Core Hexagon Dual-Lane Upload (`25 MiB / 250 MiB`), Hash Preflight (`5` Dispositions) & Progress Contracts (`Q-S1P-11` / `Q-S1P-17`).

Coordinates (`RULE-03`):
- [Row 3: System of State & Flow + Row 5: System of Compliance x Col 1: Pure In-Engine Symbolic Kernel (`0` SDK Imports, `0` Floats, `0` Tenant Nouns)]
- Is It a Sidecar?: NO (`100%` pure Python stdlib domain contracts enforced by `FG-01` & `FG-09`).

Core Invariants:
1. Deterministic `25 MiB` Transport Pivot (`250 MiB` Hard Ceiling):
   - `1 .. 26,214,400` bytes (`<= 25 MiB`) -> `H1A_GATEWAY_MULTIPART` (`64 KiB` zero-`/tmp` stream).
   - `26,214,401 .. 262,144,000` bytes (`> 25..250 MiB`) -> `H1B_PRESIGNED_BLOB_SAS` (`15m` `sp=cw` SAS + `HEAD` size fence + `Stage W2` re-hash).
2. `5`-Disposition Bulk Hash Preflight (`Q-S1P-17`):
   - `SKIP_ALREADY_COMMITTED` (`0 B` upload when already staged/committed under `NONE_SKIP_DUPLICATE`).
   - `REPROCESS_SERVER_CACHED_NO_UPLOAD` (`0 B` upload on deliberate `Q-S1P-09` re-extraction).
   - `ATTACH_IN_FLIGHT_JOB` (`0 B` upload when an active worker job already owns the hash).
   - `BLOCKED_PREVIOUSLY_SECURITY_REJECTED` (`0 B` upload when previously quarantined for spoof/bomb).
   - `UPLOAD_REQUIRED` (genuinely new hash; intra-batch duplicate paths collapsed to `1` upload).
3. Stage W1/W2 KEDA Spin-Loop Guard:
   - Server-verified arrivals park in `ARRIVED_VERIFIED_W2` (`in_flight == 0`, `quiescent == True`),
     keeping `count_runnable_ingestion_work_items() == 0` until `Stage W4` OCR is invoked.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
import hashlib
import re
from uuid import UUID

from src.core.contexts.catalog_stewardship.ingestion.source_ingestion_contracts import (
    ProcessingPipelineTarget,
    SupplyArtifactClass,
    SupplyIngestionDoorKind,
)

SUBTLE_CRYPTO_FAST_MAX_BYTES: int = 16 * 1024 * 1024     # 16 MiB client WebWorker pivot
MULTIPART_FAST_LANE_MAX_BYTES: int = 25 * 1024 * 1024    # 25 MiB H1-A -> H1-B lane pivot
DIRECT_SAS_HARD_MAX_BYTES: int = 250 * 1024 * 1024       # 250 MiB absolute ceiling
STREAM_READ_CHUNK_BYTES: int = 64 * 1024                 # 64 KiB zero-spool RAM slice
SAS_BLOCK_CHUNK_BYTES: int = 4 * 1024 * 1024             # 4 MiB resumable PutBlock size
SAS_TTL_MINUTES: int = 15
MAX_PREFLIGHT_BATCH_ITEMS: int = 500
MAX_ACTIVE_SAS_SESSIONS_PER_ACTOR: int = 10
MAX_CONCURRENT_FILE_UPLOADS: int = 4
MAX_CONCURRENT_BLOCK_CHUNKS: int = 6

_SHA256_HEX_RE = re.compile(r"^[0-9a-f]{64}$")


class UploadLaneKind(StrEnum):
    """Transport lane selected deterministically by byte size."""

    NONE = "NONE"
    H1A_GATEWAY_MULTIPART = "H1A_GATEWAY_MULTIPART"
    H1B_PRESIGNED_BLOB_SAS = "H1B_PRESIGNED_BLOB_SAS"


class PreFlightDisposition(StrEnum):
    """5 deterministic `/check-hashes` outcomes (`Q-S1P-17 § 4.2`)."""

    SKIP_ALREADY_COMMITTED = "SKIP_ALREADY_COMMITTED"
    REPROCESS_SERVER_CACHED_NO_UPLOAD = "REPROCESS_SERVER_CACHED_NO_UPLOAD"
    ATTACH_IN_FLIGHT_JOB = "ATTACH_IN_FLIGHT_JOB"
    BLOCKED_PREVIOUSLY_SECURITY_REJECTED = "BLOCKED_PREVIOUSLY_SECURITY_REJECTED"
    UPLOAD_REQUIRED = "UPLOAD_REQUIRED"


class ReExtractMode(StrEnum):
    """Deliberate cache/engine re-extraction directive (`Q-S1P-09`)."""

    NONE_SKIP_DUPLICATE = "NONE_SKIP_DUPLICATE"
    RENORMALIZE_FROM_RAW_CACHE = "RENORMALIZE_FROM_RAW_CACHE"
    UPGRADE_ENGINE_DELIBERATE = "UPGRADE_ENGINE_DELIBERATE"


class BatchReleasePolicy(StrEnum):
    """Rhythm-aware cohort release mode (`Q-SS-01-W1`)."""

    COHORT_BARRIER = "COHORT_BARRIER"
    SINGLE_ITEM_STP = "SINGLE_ITEM_STP"


class SupplyIngestionJobStatus(StrEnum):
    """Execution states of `supply_ingestion_jobs` (`Q-S1P-01` / `Q-S1P-11` / `Q-SS-01-W1`)."""

    AWAITING_CLIENT_UPLOAD = "AWAITING_CLIENT_UPLOAD"
    DEDUP_SKIPPED = "DEDUP_SKIPPED"
    RECEIVED_CLAIM_CHECK = "RECEIVED_CLAIM_CHECK"
    ARRIVED_VERIFIED_W2 = "ARRIVED_VERIFIED_W2"
    QUARANTINED_HASH_MISMATCH = "QUARANTINED_HASH_MISMATCH"
    AIRLOCK_SANITIZING = "AIRLOCK_SANITIZING"
    REJECTED_CORRUPT_OR_SECURITY = "REJECTED_CORRUPT_OR_SECURITY"
    EXTRACTING_COORDINATES = "EXTRACTING_COORDINATES"
    TRIAGING_AUTHORITY = "TRIAGING_AUTHORITY"
    AWAITING_STEWARD_TRIAGE = "AWAITING_STEWARD_TRIAGE"
    TRIAGE_VERIFIED_AWAITING_BATCH_BARRIER = "TRIAGE_VERIFIED_AWAITING_BATCH_BARRIER"
    COMMITTED_REGIME_1 = "COMMITTED_REGIME_1"
    DEAD_LETTER_STEWARD_ALERT = "DEAD_LETTER_STEWARD_ALERT"


IN_FLIGHT_SUPPLY_JOB_STATUSES: frozenset[str] = frozenset(
    {
        SupplyIngestionJobStatus.AWAITING_CLIENT_UPLOAD.value,
        SupplyIngestionJobStatus.RECEIVED_CLAIM_CHECK.value,
        SupplyIngestionJobStatus.AIRLOCK_SANITIZING.value,
        SupplyIngestionJobStatus.EXTRACTING_COORDINATES.value,
        SupplyIngestionJobStatus.TRIAGING_AUTHORITY.value,
    }
)

SECURITY_REJECTED_JOB_STATUSES: frozenset[str] = frozenset(
    {
        SupplyIngestionJobStatus.REJECTED_CORRUPT_OR_SECURITY.value,
    }
)


def validate_sha256_hex(raw_sha256: str) -> str:
    """Normalizes and validates a 64-character lowercase hexadecimal SHA-256 digest."""
    norm = raw_sha256.strip().lower()
    if not _SHA256_HEX_RE.match(norm):
        raise ValueError(f"Invalid SHA-256 hex digest '{raw_sha256}'.")
    return norm


def select_upload_lane_for_size(
    byte_size: int,
    *,
    force_sas_lane: bool = False,
) -> UploadLaneKind:
    """Selects `H1A_GATEWAY_MULTIPART` (`<= 25 MiB`) vs `H1B_PRESIGNED_BLOB_SAS` (`> 25..250 MiB` or daemon)."""
    if byte_size <= 0 or byte_size > DIRECT_SAS_HARD_MAX_BYTES:
        raise ValueError(
            f"File byte_size={byte_size} outside allowed 1..{DIRECT_SAS_HARD_MAX_BYTES} (250 MiB) bounds."
        )
    if force_sas_lane:
        return UploadLaneKind.H1B_PRESIGNED_BLOB_SAS
    if byte_size <= MULTIPART_FAST_LANE_MAX_BYTES:
        return UploadLaneKind.H1A_GATEWAY_MULTIPART
    return UploadLaneKind.H1B_PRESIGNED_BLOB_SAS


def select_batch_release_policy(
    *,
    has_active_sealed_epoch: bool,
    effective_upload_count: int,
) -> BatchReleasePolicy:
    """Bohr correspondence (`Q-SS-01-W1`): `SINGLE_ITEM_STP` iff steady-state epoch exists and `N == 1`."""
    if has_active_sealed_epoch and effective_upload_count == 1:
        return BatchReleasePolicy.SINGLE_ITEM_STP
    return BatchReleasePolicy.COHORT_BARRIER


@dataclass(frozen=True, slots=True)
class CandidateFileHashCheck:
    """Single candidate submitted to `POST /api/v1/supply/uploads/check-hashes`."""

    client_sha256: str
    byte_size: int
    relative_path: str
    explicit_artifact_class: SupplyArtifactClass | None = None

    def __post_init__(self) -> None:
        _ = validate_sha256_hex(self.client_sha256)
        if self.byte_size <= 0 or self.byte_size > DIRECT_SAS_HARD_MAX_BYTES:
            raise ValueError(
                f"Candidate '{self.relative_path}' byte_size={self.byte_size} outside 1..{DIRECT_SAS_HARD_MAX_BYTES}."
            )
        if not self.relative_path.strip():
            raise ValueError("relative_path must be non-empty.")


@dataclass(frozen=True, slots=True)
class ExistingSha256LedgerState:
    """Existing database state for one `file_sha256` within a tenant."""

    existing_artifact_id: UUID | None = None
    existing_artifact_status: str | None = None
    existing_has_durable_blob: bool = True
    in_flight_job_id: UUID | None = None
    security_rejected_job_id: UUID | None = None


@dataclass(frozen=True, slots=True)
class PreFlightHashDecision:
    """Per-file preflight routing decision returned by `/check-hashes`."""

    item_index: int
    relative_path: str
    original_filename: str
    byte_size: int
    client_sha256: str
    artifact_class: SupplyArtifactClass
    pipeline_target: ProcessingPipelineTarget
    disposition: PreFlightDisposition
    recommended_lane: UploadLaneKind
    job_id: str | None
    existing_artifact_id: str | None
    intra_batch_duplicate_of_index: int | None = None


def classify_single_preflight_state(
    *,
    byte_size: int,
    reextract_mode: ReExtractMode,
    ledger_state: ExistingSha256LedgerState,
    force_sas_lane: bool = False,
) -> tuple[PreFlightDisposition, UploadLaneKind]:
    """Pure 5-disposition classifier (`Q-S1P-17 § 1.3 #3`)."""
    if ledger_state.security_rejected_job_id is not None:
        return (PreFlightDisposition.BLOCKED_PREVIOUSLY_SECURITY_REJECTED, UploadLaneKind.NONE)

    if ledger_state.in_flight_job_id is not None:
        return (PreFlightDisposition.ATTACH_IN_FLIGHT_JOB, UploadLaneKind.NONE)

    has_live_artifact = (
        ledger_state.existing_artifact_id is not None
        and ledger_state.existing_artifact_status not in (None, "PURGED_PRE_EPOCH")
        and ledger_state.existing_has_durable_blob
    )
    if has_live_artifact:
        if reextract_mode is ReExtractMode.NONE_SKIP_DUPLICATE:
            return (PreFlightDisposition.SKIP_ALREADY_COMMITTED, UploadLaneKind.NONE)
        return (PreFlightDisposition.REPROCESS_SERVER_CACHED_NO_UPLOAD, UploadLaneKind.NONE)

    return (
        PreFlightDisposition.UPLOAD_REQUIRED,
        select_upload_lane_for_size(byte_size, force_sas_lane=force_sas_lane),
    )


@dataclass(frozen=True, slots=True)
class PreFlightBatchPlan:
    """Complete batch envelope + per-item decisions returned by `/check-hashes`."""

    batch_id: str
    tenant_id: str
    door_kind: SupplyIngestionDoorKind
    batch_release_policy: BatchReleasePolicy
    reextract_mode: ReExtractMode
    total_candidates: int
    upload_required_count: int
    dedup_skipped_count: int
    reprocess_cached_count: int
    attached_in_flight_count: int
    blocked_security_count: int
    intra_batch_dedup_count: int
    decisions: tuple[PreFlightHashDecision, ...]


@dataclass(frozen=True, slots=True)
class SupplySourceArtifactRecord:
    """Registered or staged Supply-Side source artifact row (`supply_source_artifacts`)."""

    artifact_id: str
    tenant_id: str
    file_sha256: str
    original_filename: str
    relative_path: str
    declared_mime_type: str
    byte_size: int
    artifact_class: str
    pipeline_target: str
    door_kind: str
    quarantine_blob_uri: str | None
    sanitized_blob_uri: str | None
    page_or_unit_count: int | None
    active_extraction_gen: int
    active_extractor_version: str
    artifact_status: str
    requires_safety_countersign: bool
    uploaded_by_oid: str
    uploaded_by_display: str
    worm_sealed_at_utc: str | None
    created_at_utc: str
    updated_at_utc: str


@dataclass(frozen=True, slots=True)
class SupplyUploadSessionRecord:
    """Upload session row (`supply_upload_sessions`) for `Lane H1-B` SAS transfers."""

    upload_id: str
    batch_id: str
    tenant_id: str
    actor_oid: str
    door_kind: str
    artifact_class: str
    original_filename: str
    relative_path: str
    declared_mime_type: str
    declared_byte_size: int
    client_claimed_sha256: str
    upload_lane: str
    staging_blob_path: str
    session_status: str
    sas_expires_at_utc: str
    enqueued_job_id: str | None
    created_at_utc: str
    committed_at_utc: str | None


@dataclass(frozen=True, slots=True)
class SupplyIngestionJobSummary:
    """Per-job row returned by Supply batch progress & Stage W2 verification."""

    job_id: str
    batch_id: str
    tenant_id: str
    artifact_id: str | None
    item_index: int
    original_filename: str
    relative_path: str
    artifact_class: str
    door_kind: str
    upload_lane: str
    declared_byte_size: int
    client_claimed_sha256: str
    verified_file_sha256: str | None
    hash_verified_by_server: bool
    quarantine_blob_uri: str | None
    status: str
    lease_token: int
    attempt_count: int
    max_attempts: int
    completed_units: int
    total_units: int
    progress_seq: int
    w3c_traceparent: str
    error_code: str | None
    updated_at_utc: str


@dataclass(frozen=True, slots=True)
class SupplyBatchProgressCounts:
    """Aggregated counts across a `supply_upload_batches` cohort."""

    total: int
    in_flight: int
    awaiting_upload: int
    received_claim_check: int
    arrived_verified_w2: int
    dedup_skipped: int
    quarantined_or_rejected: int
    committed_regime_1: int
    awaiting_triage: int = 0
    green_staged: int = 0
    excluded_by_steward: int = 0


@dataclass(frozen=True, slots=True)
class SupplyBatchProgressSnapshot:
    """Stateless `Weak-ETag` (`304`) + `since_seq` delta payload for `supply_upload_batches`."""

    batch_id: str
    tenant_id: str
    batch_label: str
    door_kind: str
    batch_release_policy: str
    created_by_display: str
    created_at_utc: str
    cursor_seq: int
    weak_etag: str
    quiescent: bool
    not_modified_304: bool
    counts: SupplyBatchProgressCounts
    changed_jobs: tuple[SupplyIngestionJobSummary, ...]
    ratified_manifest_pin_id: str | None = None


def compute_supply_batch_weak_etag(
    batch_id: str,
    cursor_seq: int,
    counts: SupplyBatchProgressCounts,
) -> str:
    """Computes deterministic `W/"..."` ETag over monotonic `cursor_seq` + status counts."""
    raw = (
        f"{batch_id}:{cursor_seq}:{counts.total}:{counts.in_flight}:"
        f"{counts.awaiting_upload}:{counts.received_claim_check}:"
        f"{counts.arrived_verified_w2}:{counts.dedup_skipped}:"
        f"{counts.quarantined_or_rejected}:{counts.committed_regime_1}:"
        f"{counts.awaiting_triage}:{counts.green_staged}:{counts.excluded_by_steward}"
    )
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:20]
    return f'W/"sup-{cursor_seq}-{digest}"'

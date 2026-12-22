"""Pure Core Hexagon `5`-Species Substrate Delta Outbox, `3`-Way Deleted-Page Delta,
Pre-Commit `.manifest.json.zst` Claim-Check & `CS-1` Cohort Manifest Contracts
(`Q-S1P-14` / `Q-SS-01-W1` / `Q-SS-12` / `[Q-SS-CA-W1]` — `CA-07`).

Coordinates (`RULE-03`):
- [Row 1: System of Record + Row 3: System of State & Flow + Row 5: System of Compliance
   x Col 1: Pure Python Stdlib Symbolic Core (`0` SDKs, `0` Floats, `0` Tenant Nouns)]
- Is It a Sidecar?: NO (`100%` pure deterministic domain contracts enforced by `FG-01` & `FG-09`).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
import hashlib
import json
from collections.abc import Mapping, Sequence
from uuid import UUID

from src.core.contexts.catalog_stewardship.ingestion.upload_contracts import validate_sha256_hex
from src.core.shared_kernel.worm_ledger import canonicalize_jcs_bytes

MAX_INLINE_DELTA_UNITS: int = 64
MAX_OUTBOX_PAYLOAD_BYTES: int = 32_768
MAX_BLOB_NAME_LEN: int = 221
MANIFEST_VAULT_CONTAINER: str = "supply-sources-sanitized"


class SubstrateDeltaEventKind(StrEnum):
    """Unified `5`-species Supply Substrate Delta outbox event kinds (`[Q-SS-CA-W1]` & `005.sql:635-642`)."""

    SLICE_REGISTERED = "SLICE_REGISTERED"
    TEMPLATE_ASSET_STAGED = "TEMPLATE_ASSET_STAGED"
    STATUTORY_CERT_CHANGED = "STATUTORY_CERT_CHANGED"
    NORMATIVE_PACK_RATIFIED = "NORMATIVE_PACK_RATIFIED"
    STEWARD_POLICY_OR_OVERLAY_PINNED = "STEWARD_POLICY_OR_OVERLAY_PINNED"


class SliceDeltaKind(StrEnum):
    """Deterministic `3`-way structural & generation delta taxonomy (`Q-S1P-14 § 4.1`)."""

    INITIAL_SLICE = "INITIAL_SLICE"
    UNIT_CONTENT_DELTA = "UNIT_CONTENT_DELTA"
    EXTRACTION_GEN_UPGRADE = "EXTRACTION_GEN_UPGRADE"
    STEWARD_TRIAGE_REPIN = "STEWARD_TRIAGE_REPIN"
    SLICE_REVOKED_OR_SUPERSEDED = "SLICE_REVOKED_OR_SUPERSEDED"


class ExternalConnectorKind(StrEnum):
    """Supported `Door D3` external discovery adapters (`Q-SS-12 § 4` / `006.sql`)."""

    SHAREPOINT_GRAPH_SITE_DRIVE = "SHAREPOINT_GRAPH_SITE_DRIVE"
    AZURE_BLOB_DROP_ZONE_PREFIX = "AZURE_BLOB_DROP_ZONE_PREFIX"


@dataclass(frozen=True, slots=True)
class SliceUnitDeltaRef:
    """One `1`-based page/unit coordinate + canonical `unit_sha256` inside a slice delta."""

    unit_index: int
    unit_sha256: str

    def __post_init__(self) -> None:
        if self.unit_index < 1:
            raise ValueError(f"unit_index must be >= 1, got {self.unit_index}.")
        _ = validate_sha256_hex(self.unit_sha256)

    def to_dict(self) -> dict[str, object]:
        return {"unit_index": self.unit_index, "unit_sha256": self.unit_sha256.lower()}


@dataclass(frozen=True, slots=True)
class SliceContextManifestUnitEntry:
    """Full per-unit Claim-Check map entry stored inside pre-commit `.manifest.json.zst` (`Q-S1P-14`)."""

    unit_index: int
    unit_sha256: str
    png_blob_uri: str | None
    anchors_blob_uri: str | None
    block_count: int
    min_optical_conf_bps: int

    def to_dict(self) -> dict[str, object]:
        return {
            "unit_index": self.unit_index,
            "unit_sha256": self.unit_sha256.lower(),
            "png_blob_uri": self.png_blob_uri,
            "anchors_blob_uri": self.anchors_blob_uri,
            "block_count": self.block_count,
            "min_optical_conf_bps": self.min_optical_conf_bps,
        }


@dataclass(frozen=True, slots=True)
class ThreeWaySliceDeltaResult:
    """Output of deterministic `3`-way slice delta computation (fixes deleted-page ghost-SKU blindspot)."""

    delta_kind: SliceDeltaKind
    dirty_added_or_modified_units: tuple[SliceUnitDeltaRef, ...]
    removed_unit_hashes: tuple[str, ...]
    full_dirty_count: int
    full_removed_count: int
    unchanged_unit_count: int
    reordered_only: bool
    delta_truncated_to_manifest: bool


def compute_slice_three_way_delta(
    *,
    curr_units: Sequence[SliceUnitDeltaRef],
    prev_units: Sequence[SliceUnitDeltaRef] | None,
    curr_engine_norm_sig: tuple[str, int],
    prev_engine_norm_sig: tuple[str, int] | None,
    slice_revoked_or_superseded: bool = False,
) -> ThreeWaySliceDeltaResult:
    """Pure `Q-S1P-14 § 4.3` `3`-way structural & generation delta builder.

    - Catches deleted pages (`removed_unit_hashes`) even when surviving pages are untouched.
    - Catches same-hash normalizer/extractor upgrades (`EXTRACTION_GEN_UPGRADE`).
    - Catches cover-page index shifts (`reordered_only == True`, `Rs. 0` VLM re-extraction).
    - Bounds inline lists to `MAX_INLINE_DELTA_UNITS (64)` and flags `delta_truncated_to_manifest`.
    """
    curr_tuple = tuple(curr_units)

    if slice_revoked_or_superseded:
        prev_hashes = tuple(sorted({u.unit_sha256.lower() for u in (prev_units or curr_tuple)}))
        return ThreeWaySliceDeltaResult(
            delta_kind=SliceDeltaKind.SLICE_REVOKED_OR_SUPERSEDED,
            dirty_added_or_modified_units=(),
            removed_unit_hashes=prev_hashes[:MAX_INLINE_DELTA_UNITS],
            full_dirty_count=0,
            full_removed_count=len(prev_hashes),
            unchanged_unit_count=0,
            reordered_only=False,
            delta_truncated_to_manifest=len(prev_hashes) > MAX_INLINE_DELTA_UNITS,
        )

    if prev_units is None:
        return ThreeWaySliceDeltaResult(
            delta_kind=SliceDeltaKind.INITIAL_SLICE,
            dirty_added_or_modified_units=curr_tuple[:MAX_INLINE_DELTA_UNITS],
            removed_unit_hashes=(),
            full_dirty_count=len(curr_tuple),
            full_removed_count=0,
            unchanged_unit_count=0,
            reordered_only=False,
            delta_truncated_to_manifest=len(curr_tuple) > MAX_INLINE_DELTA_UNITS,
        )

    prev_tuple = tuple(prev_units)
    prev_hash_set = {u.unit_sha256.lower() for u in prev_tuple}
    curr_hash_set = {u.unit_sha256.lower() for u in curr_tuple}
    removed_all = tuple(sorted(prev_hash_set - curr_hash_set))

    if prev_engine_norm_sig != curr_engine_norm_sig:
        return ThreeWaySliceDeltaResult(
            delta_kind=SliceDeltaKind.EXTRACTION_GEN_UPGRADE,
            dirty_added_or_modified_units=curr_tuple[:MAX_INLINE_DELTA_UNITS],
            removed_unit_hashes=removed_all[:MAX_INLINE_DELTA_UNITS],
            full_dirty_count=len(curr_tuple),
            full_removed_count=len(removed_all),
            unchanged_unit_count=0,
            reordered_only=False,
            delta_truncated_to_manifest=(
                len(curr_tuple) > MAX_INLINE_DELTA_UNITS
                or len(removed_all) > MAX_INLINE_DELTA_UNITS
            ),
        )

    dirty_all = tuple(u for u in curr_tuple if u.unit_sha256.lower() not in prev_hash_set)
    unchanged_count = sum(1 for u in curr_tuple if u.unit_sha256.lower() in prev_hash_set)
    reordered_only = (
        len(dirty_all) == 0
        and len(removed_all) == 0
        and tuple((u.unit_index, u.unit_sha256.lower()) for u in curr_tuple)
        != tuple((u.unit_index, u.unit_sha256.lower()) for u in prev_tuple)
    )
    delta_kind = (
        SliceDeltaKind.UNIT_CONTENT_DELTA
        if (dirty_all or removed_all or reordered_only)
        else SliceDeltaKind.STEWARD_TRIAGE_REPIN
    )
    truncated = (
        len(dirty_all) > MAX_INLINE_DELTA_UNITS
        or len(removed_all) > MAX_INLINE_DELTA_UNITS
    )
    return ThreeWaySliceDeltaResult(
        delta_kind=delta_kind,
        dirty_added_or_modified_units=dirty_all[:MAX_INLINE_DELTA_UNITS],
        removed_unit_hashes=removed_all[:MAX_INLINE_DELTA_UNITS],
        full_dirty_count=len(dirty_all),
        full_removed_count=len(removed_all),
        unchanged_unit_count=unchanged_count,
        reordered_only=reordered_only,
        delta_truncated_to_manifest=truncated,
    )


CANONICAL_AUTHORITY_DOMAIN_KEYS: frozenset[str] = frozenset(
    {
        "t_grammar",
        "t_physics",
        "t_statutory",
        "t_accessories",
        "t_marketing",
        "t_enclosure",
    }
)
ACTIVE_AUTHORITY_LEVELS: frozenset[str] = frozenset({"GOVERN", "ENRICH", "CITE_ONLY"})


def extract_active_authority_domains_mask(
    authority_matrix_json: Mapping[str, object] | None,
) -> tuple[str, ...]:
    """Extracts sorted canonical authority domains in `{GOVERN, ENRICH, CITE_ONLY}` (`Rs. 0` C4 pruning).

    Strictly whitelists `CANONICAL_AUTHORITY_DOMAIN_KEYS` so co-stored slice metadata keys
    (`density_score`, `cited_block_lexoranks`, `supersedes_artifact_id`, etc.) never pollute the mask.
    """
    if not authority_matrix_json:
        return ()
    active: list[str] = []
    for k, v in sorted(authority_matrix_json.items()):
        key_clean = str(k).strip().lower()
        if key_clean not in CANONICAL_AUTHORITY_DOMAIN_KEYS:
            continue
        if isinstance(v, str) and v.strip().upper() in ACTIVE_AUTHORITY_LEVELS:
            active.append(key_clean)
    return tuple(active)


def infer_c_tier_from_slice_role(slice_role: str) -> str:
    """Maps sealed `supply_source_slices.slice_role` to compact `C1..C4` / `S1_*` tier code."""
    up = slice_role.strip().upper()
    role_prefix_map = {
        "C1_": "C1",
        "C2_": "C2",
        "C3_": "C3",
        "C4_": "C4",
    }
    for prefix, tier in role_prefix_map.items():
        if up.startswith(prefix):
            return tier
    return up or "C1"


def compute_outbox_event_idempotency_key(
    *,
    tenant_id: UUID | str,
    event_type: SubstrateDeltaEventKind,
    entity_id: UUID | str,
    extraction_gen: int,
    family_epoch: int,
    delta_kind: str,
) -> str:
    """Deterministic `CHAR(64)` idempotency key defeating at-least-once crash-retry duplicates (`Q-S1P-14`)."""
    raw = f"{str(tenant_id).lower()}:{event_type.value}:{str(entity_id).lower()}:gen{extraction_gen}:epoch{family_epoch}:{delta_kind}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def build_slice_context_manifest_jcs(
    *,
    tenant_id: UUID | str,
    artifact_id: UUID | str,
    slice_id: UUID | str,
    extraction_gen: int,
    target_family_code: str,
    variant_partition_key: str,
    slice_role: str,
    slice_topology: str,
    unit_indices: Sequence[int],
    family_selector_hint: str | None,
    unit_entries: Sequence[SliceContextManifestUnitEntry],
    full_dirty_units: Sequence[SliceUnitDeltaRef],
    full_removed_unit_hashes: Sequence[str],
    delta_kind: SliceDeltaKind,
    reordered_only: bool,
) -> tuple[dict[str, object], bytes, str, str]:
    """Builds canonical `RFC-8785` slice context manifest + content-addressed Blob path (`<= 221` chars).

    Blob path embeds `manifest_sha256` to satisfy write-once `AzureBlobClaimCheckVaultAdapter`
    (`NON_CONTENT_ADDRESSED_BLOB_FORBIDDEN`) while keeping every path strictly `<= 221` chars:
    `{tenant_id}/manifests/{slice_id}-g{extraction_gen}-{manifest_sha256}.manifest.json.zst` (`~168` chars).
    """
    ordered_units = tuple(int(u) for u in unit_indices)
    payload: dict[str, object] = {
        "schema": "supply.slice_context_manifest.v1",
        "schema_version": 1,
        "tenant_id": str(tenant_id),
        "artifact_id": str(artifact_id),
        "slice_id": str(slice_id),
        "extraction_gen": int(extraction_gen),
        "target_family_code": target_family_code.strip().upper(),
        "variant_partition_key": (variant_partition_key.strip() or "ROOT"),
        "slice_role": slice_role.strip(),
        "slice_topology": slice_topology.strip(),
        "unit_indices": list(ordered_units),
        "unit_start": ordered_units[0] if ordered_units else 0,
        "unit_end": ordered_units[-1] if ordered_units else 0,
        "family_selector_hint": family_selector_hint,
        "delta_kind": delta_kind.value,
        "reordered_only": bool(reordered_only),
        "units": [e.to_dict() for e in sorted(unit_entries, key=lambda x: x.unit_index)],
        "full_dirty_added_or_modified_units": [u.to_dict() for u in full_dirty_units],
        "full_removed_unit_hashes": sorted(h.lower() for h in full_removed_unit_hashes),
    }
    jcs_bytes = canonicalize_jcs_bytes(payload)
    manifest_sha = hashlib.sha256(jcs_bytes).hexdigest()
    blob_name = f"{str(tenant_id).lower()}/manifests/{str(slice_id).lower()}-g{int(extraction_gen)}-{manifest_sha}.manifest.json.zst"
    if len(blob_name) > MAX_BLOB_NAME_LEN:
        raise ValueError(f"Manifest blob_name length {len(blob_name)} exceeds {MAX_BLOB_NAME_LEN} ceiling.")
    return payload, jcs_bytes, manifest_sha, blob_name


def build_content_addressed_manifest_blob_name(
    *,
    tenant_id: UUID | str,
    slice_id: UUID | str,
    extraction_gen: int,
    compressed_zst_sha256: str,
) -> str:
    """Computes final write-once Blob key embedding the compressed `.zst` byte SHA-256 (`<= 221` chars).

    Note (`Q-S1P-14` verification semantics): Blob filename embeds `compressed_zst_sha256` (satisfying
    write-once `AzureBlobClaimCheckVaultAdapter`), whereas `SupplySubstrateDeltaEventV1.manifest_sha256`
    carries the SHA-256 of the *uncompressed* canonical `RFC-8785` JCS JSON bytes (verified after Zstd
    decompression by downstream `#09` compilers).
    """
    norm_sha = validate_sha256_hex(compressed_zst_sha256)
    blob_name = f"{str(tenant_id).lower()}/manifests/{str(slice_id).lower()}-g{int(extraction_gen)}-{norm_sha}.manifest.json.zst"
    if len(blob_name) > MAX_BLOB_NAME_LEN:
        raise ValueError(f"Manifest blob_name length {len(blob_name)} exceeds {MAX_BLOB_NAME_LEN} ceiling.")
    return blob_name


@dataclass(frozen=True, slots=True)
class SupplySubstrateDeltaEventV1:
    """Unified `5`-species Handoff `H4` outbox event (`Q-S1P-14` + `[Q-SS-CA-W1]`, strictly `<= 32 KB`)."""

    event_id: UUID
    tenant_id: UUID
    event_type: SubstrateDeltaEventKind
    event_idempotency_key: str
    target_family_code: str
    family_epoch: int
    delta_kind: str
    schema_version: int = 1
    artifact_id: UUID | None = None
    extraction_gen: int = 1
    slice_id: UUID | None = None
    previous_slice_id: UUID | None = None
    variant_partition_key: str = "ROOT"
    channel_code: str = "S1_1"
    c_tier: str = "C1"
    slice_role: str | None = None
    slice_topology: str | None = None
    active_authority_domains_mask: tuple[str, ...] = ()
    unit_indices: tuple[int, ...] = ()
    unit_start: int = 0
    unit_end: int = 0
    family_selector_hint: str | None = None
    dirty_added_or_modified_units: tuple[SliceUnitDeltaRef, ...] = ()
    removed_unit_hashes: tuple[str, ...] = ()
    unchanged_unit_count: int = 0
    reordered_only: bool = False
    delta_truncated_to_manifest: bool = False
    slice_manifest_blob_uri: str | None = None
    manifest_sha256: str | None = None
    batch_id: UUID | None = None
    manifest_pin_id: UUID | None = None
    cohort_seal_id: UUID | None = None
    species_payload: dict[str, object] = field(default_factory=dict)

    def __post_init__(self) -> None:
        _ = validate_sha256_hex(self.event_idempotency_key)
        if self.manifest_sha256 is not None:
            _ = validate_sha256_hex(self.manifest_sha256)
        if not self.target_family_code.strip():
            raise ValueError("target_family_code must be non-empty.")
        if self.family_epoch < 1:
            raise ValueError(f"family_epoch must be >= 1, got {self.family_epoch}.")

    def to_payload_dict(self) -> dict[str, object]:
        base: dict[str, object] = {
            "schema": (
                "SupplySliceRegisteredV1"
                if self.event_type == SubstrateDeltaEventKind.SLICE_REGISTERED
                else "SupplySubstrateDeltaEventV1"
            ),
            "schema_version": self.schema_version,
            "event_id": str(self.event_id),
            "event_type": self.event_type.value,
            "event_idempotency_key": self.event_idempotency_key.lower(),
            "tenant_id": str(self.tenant_id),
            "target_family_code": self.target_family_code.strip().upper(),
            "variant_partition_key": self.variant_partition_key.strip() or "ROOT",
            "family_epoch": int(self.family_epoch),
            "delta_kind": self.delta_kind,
            "artifact_id": str(self.artifact_id) if self.artifact_id else None,
            "extraction_gen": int(self.extraction_gen),
            "slice_id": str(self.slice_id) if self.slice_id else None,
            "previous_slice_id": str(self.previous_slice_id) if self.previous_slice_id else None,
            "batch_id": str(self.batch_id) if self.batch_id else None,
            "manifest_pin_id": str(self.manifest_pin_id) if self.manifest_pin_id else None,
            "cohort_seal_id": str(self.cohort_seal_id) if self.cohort_seal_id else None,
            "channel_code": self.channel_code,
            "c_tier": self.c_tier,
            "slice_role": self.slice_role,
            "slice_topology": self.slice_topology,
            "active_authority_domains_mask": list(self.active_authority_domains_mask),
            "unit_indices": list(self.unit_indices[:MAX_INLINE_DELTA_UNITS]),
            "unit_indices_truncated": len(self.unit_indices) > MAX_INLINE_DELTA_UNITS,
            "unit_start": int(self.unit_start),
            "unit_end": int(self.unit_end),
            "family_selector_hint": self.family_selector_hint,
            "dirty_added_or_modified_units": [u.to_dict() for u in self.dirty_added_or_modified_units],
            "removed_unit_hashes": [h.lower() for h in self.removed_unit_hashes],
            "unchanged_unit_count": int(self.unchanged_unit_count),
            "reordered_only": bool(self.reordered_only),
            "delta_truncated_to_manifest": bool(self.delta_truncated_to_manifest),
            "slice_manifest_blob_uri": self.slice_manifest_blob_uri,
            "manifest_sha256": self.manifest_sha256.lower() if self.manifest_sha256 else None,
        }
        if self.species_payload:
            base["species_payload"] = dict(self.species_payload)
        return base

    def to_outbox_payload_json_str(self) -> str:
        """Serializes compact JSON and enforces `005.sql` `<= 32768 B` inline ceiling (`INV-3.3`)."""
        encoded = json.dumps(self.to_payload_dict(), separators=(",", ":"), sort_keys=True)
        byte_len = len(encoded.encode("utf-8"))
        if byte_len > MAX_OUTBOX_PAYLOAD_BYTES:
            raise ValueError(
                f"OUTBOX_PAYLOAD_EXCEEDS_32KB: {byte_len} bytes > {MAX_OUTBOX_PAYLOAD_BYTES} ceiling (INV-3.3)."
            )
        return encoded


@dataclass(frozen=True, slots=True)
class CohortManifestSourceEntry:
    """Deterministic per-job entry hashed into `supply_batch_manifest_pins.manifest_jcs_json`."""

    batch_id: str
    job_id: str
    artifact_id: str
    file_sha256: str
    original_filename: str
    triage_pin_id: str | None
    slice_ids: tuple[str, ...]
    family_codes: tuple[str, ...]

    def to_dict(self) -> dict[str, object]:
        return {
            "artifact_id": self.artifact_id,
            "batch_id": self.batch_id,
            "family_codes": sorted(set(self.family_codes)),
            "file_sha256": self.file_sha256.lower(),
            "job_id": self.job_id,
            "original_filename": self.original_filename,
            "slice_ids": sorted(self.slice_ids),
            "triage_pin_id": self.triage_pin_id,
        }


@dataclass(frozen=True, slots=True)
class ExcludedJobManifestEntry:
    """Explicitly excluded corrupt/security-rejected job recorded inside the cohort manifest."""

    batch_id: str
    job_id: str
    original_filename: str
    status: str
    error_code: str | None

    def to_dict(self) -> dict[str, object]:
        return {
            "batch_id": self.batch_id,
            "error_code": self.error_code,
            "job_id": self.job_id,
            "original_filename": self.original_filename,
            "status": self.status,
        }


def compute_cohort_state_etag(
    *,
    scope_key: str,
    staged_entries: Sequence[CohortManifestSourceEntry],
    excluded_entries: Sequence[ExcludedJobManifestEntry],
    in_flight_count: int,
    awaiting_triage_count: int,
    unexcluded_error_count: int,
) -> str:
    """Computes optimistic CAS `W/"cohort-..."` ETag so Steward never signs a mutated cohort (`409`)."""
    canonical_obj = {
        "awaiting_triage_count": int(awaiting_triage_count),
        "excluded": sorted((e.job_id, e.status) for e in excluded_entries),
        "in_flight_count": int(in_flight_count),
        "scope_key": scope_key,
        "staged": sorted(
            (e.job_id, e.artifact_id, e.triage_pin_id or "", tuple(sorted(e.slice_ids)))
            for e in staged_entries
        ),
        "unexcluded_error_count": int(unexcluded_error_count),
    }
    digest = hashlib.sha256(canonicalize_jcs_bytes(canonical_obj)).hexdigest()[:20]
    return f'W/"cohort-{len(staged_entries)}-{digest}"'


def build_cohort_manifest_jcs_payload(
    *,
    tenant_id: UUID | str,
    batch_id: UUID | str,
    cohort_seal_id: UUID | str,
    batch_release_policy: str,
    expected_cohort_etag: str,
    steward_oid: UUID | str,
    steward_display: str,
    roles_exercised: Sequence[str],
    sources: Sequence[CohortManifestSourceEntry],
    excluded_jobs: Sequence[ExcludedJobManifestEntry] = (),
    steward_note: str = "",
) -> tuple[dict[str, object], bytes, str]:
    """Builds canonical `RFC-8785` cohort manifest JSON + UTF-8 JCS bytes + `CHAR(64)` SHA-256 (`Q-SS-01-W1`)."""
    sorted_sources = sorted(sources, key=lambda s: (s.file_sha256.lower(), s.job_id))
    sorted_excluded = sorted(excluded_jobs, key=lambda e: e.job_id)
    payload: dict[str, object] = {
        "schema": "supply.batch_manifest.v1",
        "schema_version": 1,
        "tenant_id": str(tenant_id),
        "batch_id": str(batch_id),
        "cohort_seal_id": str(cohort_seal_id),
        "batch_release_policy": batch_release_policy,
        "expected_cohort_etag": expected_cohort_etag,
        "steward_oid": str(steward_oid),
        "steward_display": steward_display,
        "roles_exercised": sorted(str(r) for r in roles_exercised),
        "committed_job_count": len(sorted_sources),
        "excluded_job_count": len(sorted_excluded),
        "steward_note": steward_note.strip()[:512],
        "sources": [s.to_dict() for s in sorted_sources],
        "excluded_jobs": [e.to_dict() for e in sorted_excluded],
    }
    jcs_bytes = canonicalize_jcs_bytes(payload)
    jcs_sha = hashlib.sha256(jcs_bytes).hexdigest()
    return payload, jcs_bytes, jcs_sha


@dataclass(frozen=True, slots=True)
class BlockingCohortJobCard:
    """One unresolved corrupt/security/dead-letter or in-flight job blocking cohort seal."""

    job_id: str
    batch_id: str
    original_filename: str
    status: str
    error_code: str | None
    explicitly_excluded_by_steward: bool
    updated_at_utc: str

    def to_dict(self) -> dict[str, object]:
        return {
            "job_id": self.job_id,
            "batch_id": self.batch_id,
            "original_filename": self.original_filename,
            "status": self.status,
            "error_code": self.error_code,
            "explicitly_excluded_by_steward": self.explicitly_excluded_by_steward,
            "updated_at_utc": self.updated_at_utc,
        }


@dataclass(frozen=True, slots=True)
class BatchManifestPinRecord:
    """Append-only `Ed25519`-signed `supply_batch_manifest_pins` receipt (`005.sql:570-583`)."""

    manifest_pin_id: str
    tenant_id: str
    batch_id: str
    cohort_seal_id: str | None
    steward_oid: str
    steward_display: str
    committed_job_count: int
    excluded_job_count: int
    manifest_jcs_sha256: str
    notary_key_id: str
    ed25519_sig_hex: str
    ratified_at_utc: str

    def to_dict(self) -> dict[str, object]:
        return {
            "manifest_pin_id": self.manifest_pin_id,
            "tenant_id": self.tenant_id,
            "batch_id": self.batch_id,
            "cohort_seal_id": self.cohort_seal_id,
            "steward_oid": self.steward_oid,
            "steward_display": self.steward_display,
            "committed_job_count": self.committed_job_count,
            "excluded_job_count": self.excluded_job_count,
            "manifest_jcs_sha256": self.manifest_jcs_sha256,
            "notary_key_id": self.notary_key_id,
            "ed25519_sig_hex": self.ed25519_sig_hex,
            "ratified_at_utc": self.ratified_at_utc,
        }


@dataclass(frozen=True, slots=True)
class CohortBarrierStatusSnapshot:
    """Live `Screen 5A` Cohort Seal Bar telemetry (`F1` single-batch OR tenant-cohort scope)."""

    tenant_id: str
    batch_id: str | None
    cohort_etag: str
    has_active_sealed_epoch: bool
    batch_release_policy: str
    unratified_batch_ids: tuple[str, ...]
    in_flight_count: int
    awaiting_triage_count: int
    unexcluded_error_count: int
    excluded_error_count: int
    staged_ready_count: int
    committed_regime_1_count: int
    pending_outbox_count: int
    total_outbox_count: int
    ready_to_ratify: bool
    blocker_summary: str | None
    blocking_error_jobs: tuple[BlockingCohortJobCard, ...] = ()
    recent_manifest_pins: tuple[BatchManifestPinRecord, ...] = ()

    def to_dict(self) -> dict[str, object]:
        return {
            "tenant_id": self.tenant_id,
            "batch_id": self.batch_id,
            "cohort_etag": self.cohort_etag,
            "has_active_sealed_epoch": self.has_active_sealed_epoch,
            "batch_release_policy": self.batch_release_policy,
            "unratified_batch_ids": list(self.unratified_batch_ids),
            "counts": {
                "in_flight_count": self.in_flight_count,
                "awaiting_triage_count": self.awaiting_triage_count,
                "unexcluded_error_count": self.unexcluded_error_count,
                "excluded_error_count": self.excluded_error_count,
                "staged_ready_count": self.staged_ready_count,
                "committed_regime_1_count": self.committed_regime_1_count,
                "pending_outbox_count": self.pending_outbox_count,
                "total_outbox_count": self.total_outbox_count,
            },
            "ready_to_ratify": self.ready_to_ratify,
            "blocker_summary": self.blocker_summary,
            "blocking_error_jobs": [j.to_dict() for j in self.blocking_error_jobs],
            "recent_manifest_pins": [p.to_dict() for p in self.recent_manifest_pins],
        }


@dataclass(frozen=True, slots=True)
class CohortRatificationOutcome:
    """Result returned by `POST /batches/{batch_id}/ratify` or `POST /cohort/ratify`."""

    cohort_seal_id: str
    tenant_id: str
    ratified_batch_ids: tuple[str, ...]
    manifest_pins: tuple[BatchManifestPinRecord, ...]
    committed_jobs_count: int
    excluded_jobs_count: int
    emitted_outbox_rows_count: int
    uploaded_manifests_count: int
    idempotent_replay: bool = False

    def to_dict(self) -> dict[str, object]:
        return {
            "cohort_seal_id": self.cohort_seal_id,
            "tenant_id": self.tenant_id,
            "ratified_batch_ids": list(self.ratified_batch_ids),
            "manifest_pins": [p.to_dict() for p in self.manifest_pins],
            "committed_jobs_count": self.committed_jobs_count,
            "excluded_jobs_count": self.excluded_jobs_count,
            "emitted_outbox_rows_count": self.emitted_outbox_rows_count,
            "uploaded_manifests_count": self.uploaded_manifests_count,
            "idempotent_replay": self.idempotent_replay,
        }


@dataclass(frozen=True, slots=True)
class JobExclusionOutcome:
    """Result of Steward explicitly excluding a corrupt/rejected job (`005.sql:207`)."""

    job_id: str
    batch_id: str
    status: str
    explicitly_excluded_by_steward: bool
    worm_event_id: str
    reason_code: str

    def to_dict(self) -> dict[str, object]:
        return {
            "job_id": self.job_id,
            "batch_id": self.batch_id,
            "status": self.status,
            "explicitly_excluded_by_steward": self.explicitly_excluded_by_steward,
            "worm_event_id": self.worm_event_id,
            "reason_code": self.reason_code,
        }


@dataclass(frozen=True, slots=True)
class OutboxRowPreview:
    """Compact read-only preview of one `supply_transactional_outbox` row."""

    outbox_seq: int
    event_id: str
    event_type: str
    event_idempotency_key: str
    target_family_code: str
    family_epoch: int
    slice_id: str | None
    status: str
    delta_kind: str
    dirty_units_count: int
    removed_hashes_count: int
    reordered_only: bool
    slice_manifest_blob_uri: str | None
    payload_bytes: int
    created_at_utc: str

    def to_dict(self) -> dict[str, object]:
        return {
            "outbox_seq": self.outbox_seq,
            "event_id": self.event_id,
            "event_type": self.event_type,
            "event_idempotency_key": self.event_idempotency_key,
            "target_family_code": self.target_family_code,
            "family_epoch": self.family_epoch,
            "slice_id": self.slice_id,
            "status": self.status,
            "delta_kind": self.delta_kind,
            "dirty_units_count": self.dirty_units_count,
            "removed_hashes_count": self.removed_hashes_count,
            "reordered_only": self.reordered_only,
            "slice_manifest_blob_uri": self.slice_manifest_blob_uri,
            "payload_bytes": self.payload_bytes,
            "created_at_utc": self.created_at_utc,
        }


@dataclass(frozen=True, slots=True)
class OutboxSummarySnapshot:
    """Read-only `Screen 5A` telemetry proving `5`-species outbox rows & `<= 32 KB` framing."""

    tenant_id: str
    total_count: int
    pending_count: int
    processed_count: int
    counts_by_event_type: dict[str, int]
    recent_rows: tuple[OutboxRowPreview, ...]
    filtered_count: int | None = None
    offset: int = 0
    limit: int = 25
    has_more: bool = False

    def to_dict(self) -> dict[str, object]:
        eff_filtered = self.filtered_count if self.filtered_count is not None else self.total_count
        return {
            "tenant_id": self.tenant_id,
            "total_count": self.total_count,
            "filtered_count": eff_filtered,
            "pending_count": self.pending_count,
            "processed_count": self.processed_count,
            "offset": self.offset,
            "limit": self.limit,
            "has_more": self.has_more,
            "counts_by_event_type": dict(self.counts_by_event_type),
            "recent_rows": [r.to_dict() for r in self.recent_rows],
        }


@dataclass(frozen=True, slots=True)
class ExternalConnectorRecord:
    """Persisted `Door D3` discovery connector row (`supply_connector_sync_cursors`, `006.sql`)."""

    connector_id: str
    tenant_id: str
    connector_kind: str
    connector_display_name: str
    remote_scope_locator: str
    default_artifact_class: str
    delta_cursor_token: str | None
    is_enabled: bool
    last_polled_at_utc: str | None
    created_at_utc: str
    updated_at_utc: str

    def to_dict(self) -> dict[str, object]:
        return {
            "connector_id": self.connector_id,
            "tenant_id": self.tenant_id,
            "connector_kind": self.connector_kind,
            "connector_display_name": self.connector_display_name,
            "remote_scope_locator": self.remote_scope_locator,
            "default_artifact_class": self.default_artifact_class,
            "delta_cursor_token": self.delta_cursor_token,
            "is_enabled": self.is_enabled,
            "last_polled_at_utc": self.last_polled_at_utc,
            "created_at_utc": self.created_at_utc,
            "updated_at_utc": self.updated_at_utc,
        }


@dataclass(frozen=True, slots=True)
class DiscoveredExternalCandidateRecord:
    """Persisted `Door D3` staging tray candidate (`supply_discovered_external_candidates`, `006.sql`)."""

    candidate_id: str
    tenant_id: str
    connector_id: str
    connector_kind: str
    connector_display_name: str
    remote_item_id: str
    remote_version_fingerprint: str
    relative_folder_path: str
    original_filename: str
    declared_byte_size: int
    remote_last_modified_utc: str
    artifact_class: str
    stability_state: str
    seconds_until_ready: int
    admitted_by_entra_oid: str | None
    admitted_job_id: str | None
    dismissed_by_entra_oid: str | None
    dismiss_reason: str | None
    discovered_at_utc: str
    updated_at_utc: str

    def to_dict(self) -> dict[str, object]:
        return {
            "candidate_id": self.candidate_id,
            "tenant_id": self.tenant_id,
            "connector_id": self.connector_id,
            "connector_kind": self.connector_kind,
            "connector_display_name": self.connector_display_name,
            "remote_item_id": self.remote_item_id,
            "remote_version_fingerprint": self.remote_version_fingerprint,
            "relative_folder_path": self.relative_folder_path,
            "original_filename": self.original_filename,
            "declared_byte_size": self.declared_byte_size,
            "remote_last_modified_utc": self.remote_last_modified_utc,
            "artifact_class": self.artifact_class,
            "stability_state": self.stability_state,
            "seconds_until_ready": self.seconds_until_ready,
            "admitted_by_entra_oid": self.admitted_by_entra_oid,
            "admitted_job_id": self.admitted_job_id,
            "dismissed_by_entra_oid": self.dismissed_by_entra_oid,
            "dismiss_reason": self.dismiss_reason,
            "discovered_at_utc": self.discovered_at_utc,
            "updated_at_utc": self.updated_at_utc,
        }

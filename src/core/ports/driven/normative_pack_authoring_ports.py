"""Ring 3A Driven Ports for UI-Native Stratum-Beta Normative Pack Drafts & WORM Releases (`FR-07` / `071.sql`).

Pure Python 3.12 Protocols and frozen DTOs (`0` external SDKs, `0` `typing.Any`, `0` floats, `0` brand literals).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Protocol, runtime_checkable
from uuid import UUID

from src.core.ports.driven.unit_of_work_and_security_ports import NormativeStandardsPackPort
from src.core.shared_kernel.primitives import JsonObject, JsonValue


class NormativePackDraftStatus(StrEnum):
    """Lifecycle status of a tenant-scoped `071.sql` `supply_normative_pack_drafts` row."""

    DRAFT_PENDING_PROOF = "DRAFT_PENDING_PROOF"
    PROVEN_READY_FOR_PEER = "PROVEN_READY_FOR_PEER"
    SEALED_PROMOTED = "SEALED_PROMOTED"
    REJECTED = "REJECTED"


@dataclass(frozen=True, slots=True)
class CandidatePackDiffSummary:
    """Typed summary populating `distillation_governance.candidate_pack_diff` (`FR-07 CLAIM-FR07-03`)."""

    draft_id: str | None
    vertical_slug: str
    base_pack_semver: str
    target_pack_semver: str
    added_flange_count: int
    added_pt_curve_count: int
    added_fluid_count: int
    added_material_or_corrosion_count: int
    added_synonym_count: int
    has_safety_relaxation_warning: bool
    chiral_signing_key_id: str


@dataclass(frozen=True, slots=True)
class NormativePackDraftRecord:
    """Persisted `071.sql` `supply_normative_pack_drafts` row."""

    draft_id: UUID
    tenant_id: UUID
    vertical_slug: str
    base_pack_semver: str
    target_pack_semver: str
    draft_status: NormativePackDraftStatus
    flange_drillings_delta: tuple[JsonObject, ...]
    pt_curves_delta: tuple[JsonObject, ...]
    fluid_profiles_delta: tuple[JsonObject, ...]
    materials_and_corrosion_delta: JsonObject
    bibliographic_citation: str
    source_anchor_sha256: str | None
    source_bbox_json: JsonObject | None
    symbolic_proof_receipt_json: JsonObject
    has_safety_relaxation_warning: bool
    safety_relaxation_justification: str | None
    proposer_entra_oid: UUID
    proposer_display_name: str
    proposer_auth_age_seconds: int
    reject_reason: str | None
    created_at_utc: datetime
    updated_at_utc: datetime


@dataclass(frozen=True, slots=True)
class NormativePackReleaseRecord:
    """Persisted `071.sql` `supply_normative_pack_releases` append-only WORM row."""

    release_id: UUID
    tenant_id: UUID
    vertical_slug: str
    pack_semver: str
    base_pack_semver: str
    source_draft_id: UUID | None
    pack_jcs_sha256: str
    worm_blob_uri: str
    compiled_pack_bundle_json: JsonObject
    signer_key_id: str
    ed25519_sig_hex: str
    proposer_entra_oid: UUID
    countersigner_entra_oid: UUID
    proposer_auth_age_seconds: int
    countersigner_auth_age_seconds: int
    ratification_worm_event_id: UUID
    sealed_at_utc: datetime


@dataclass(frozen=True, slots=True)
class CompiledSignedPackBundleReceipt:
    """Immutable receipt returned by `NormativePackReleaseCompilerPort.compile_and_sign_release_bundle`."""

    compiled_bundle: JsonObject
    pack_jcs_sha256: str
    signer_key_id: str
    ed25519_sig_hex: str
    compressed_zst_bytes: bytes


@runtime_checkable
class TenantNormativePackReleaseRepositoryPort(Protocol):
    """Driven Port: Persists tenant-isolated `Stratum-beta` pack drafts & 2-Touch WORM releases (`071.sql`)."""

    async def upsert_normative_pack_draft_async(
        self,
        *,
        tenant_id: UUID,
        draft_id: UUID | None,
        vertical_slug: str,
        base_pack_semver: str,
        target_pack_semver: str,
        draft_status: NormativePackDraftStatus,
        flange_drillings_delta: tuple[JsonObject, ...],
        pt_curves_delta: tuple[JsonObject, ...],
        fluid_profiles_delta: tuple[JsonObject, ...],
        materials_and_corrosion_delta: JsonObject,
        bibliographic_citation: str,
        source_anchor_sha256: str | None,
        source_bbox_json: JsonObject | None,
        symbolic_proof_receipt_json: JsonObject,
        has_safety_relaxation_warning: bool,
        safety_relaxation_justification: str | None,
        proposer_entra_oid: UUID,
        proposer_display_name: str,
        proposer_auth_age_seconds: int,
    ) -> tuple[NormativePackDraftRecord, str]: ...

    async def get_normative_pack_draft_ro_async(
        self,
        *,
        tenant_id: UUID,
        draft_id: UUID,
    ) -> NormativePackDraftRecord | None: ...

    async def list_normative_pack_drafts_ro_async(
        self,
        *,
        tenant_id: UUID,
        vertical_slug: str | None = None,
    ) -> tuple[NormativePackDraftRecord, ...]: ...

    async def seal_normative_pack_release_async(
        self,
        *,
        tenant_id: UUID,
        vertical_slug: str,
        pack_semver: str,
        base_pack_semver: str,
        source_draft_id: UUID | None,
        pack_jcs_sha256: str,
        worm_blob_uri: str,
        compiled_pack_bundle_json: JsonObject,
        signer_key_id: str,
        ed25519_sig_hex: str,
        proposer_entra_oid: UUID,
        countersigner_entra_oid: UUID,
        proposer_auth_age_seconds: int,
        countersigner_auth_age_seconds: int,
        ratification_worm_event_id: UUID,
    ) -> tuple[NormativePackReleaseRecord, str]: ...

    async def list_tenant_sealed_pack_releases_ro_async(
        self,
        *,
        tenant_id: UUID,
        vertical_slug: str | None = None,
    ) -> tuple[NormativePackReleaseRecord, ...]: ...

    async def get_tenant_sealed_pack_release_ro_async(
        self,
        *,
        tenant_id: UUID,
        vertical_slug: str,
        pack_semver: str,
    ) -> NormativePackReleaseRecord | None: ...


@runtime_checkable
class NormativePackReleaseCompilerPort(Protocol):
    """Driven Port: Compiles & signs `BasePack ⊕ DraftDelta` bundles and updates layered pack caches."""

    @property
    def signer_key_id(self) -> str: ...

    def compile_and_sign_release_bundle(
        self,
        *,
        base_pack_port: NormativeStandardsPackPort,
        draft: NormativePackDraftRecord,
        base_bundle_override: Mapping[str, JsonValue] | None = None,
    ) -> CompiledSignedPackBundleReceipt: ...

    async def persist_ratified_pack_binding_if_supported_async(
        self,
        *,
        release_repo: TenantNormativePackReleaseRepositoryPort,
        tenant_id: UUID,
        vertical_slug: str,
        pack_semver: str,
        pack_jcs_sha256: str,
        proposer_entra_oid: UUID,
        countersigner_entra_oid: UUID,
        proposer_auth_age_seconds: int,
        countersigner_auth_age_seconds: int,
        ratification_worm_event_id: UUID,
        actor_display_name: str,
    ) -> str | None: ...

    async def refresh_tenant_layered_pack_cache_async(
        self,
        *,
        pack_port: NormativeStandardsPackPort,
        tenant_id: UUID,
    ) -> None: ...


def candidate_pack_diff_to_dict(diff: CandidatePackDiffSummary) -> dict[str, JsonValue]:
    """Serializes `CandidatePackDiffSummary` into wire-safe JSON value map."""
    return {
        "draft_id": diff.draft_id,
        "vertical_slug": diff.vertical_slug,
        "base_pack_semver": diff.base_pack_semver,
        "target_pack_semver": diff.target_pack_semver,
        "added_flange_count": diff.added_flange_count,
        "added_pt_curve_count": diff.added_pt_curve_count,
        "added_fluid_count": diff.added_fluid_count,
        "added_material_or_corrosion_count": diff.added_material_or_corrosion_count,
        "added_synonym_count": diff.added_synonym_count,
        "has_safety_relaxation_warning": diff.has_safety_relaxation_warning,
        "chiral_signing_key_id": diff.chiral_signing_key_id,
    }


def _count_materials_and_synonyms_delta(mc_delta: Mapping[str, JsonValue]) -> tuple[int, int]:
    mat_cnt = 0
    for key in ("chemical_species", "isocorrosion_bands", "material_cost_tiers", "material_nodes"):
        val = mc_delta.get(key)
        if isinstance(val, (Mapping, list, tuple)):
            mat_cnt += len(val)
    syn_cnt = 0
    for key in ("universal_synonyms", "synonym_clusters", "disjoint_connection_pairs"):
        val = mc_delta.get(key)
        if isinstance(val, (Mapping, list, tuple)):
            syn_cnt += len(val)
    return (mat_cnt, syn_cnt)


async def compute_candidate_pack_diff_for_tenant_async(
    *,
    tenant_id: UUID,
    release_repo: TenantNormativePackReleaseRepositoryPort,
    pack_port: NormativeStandardsPackPort,
    vertical_slug: str = "",
    chiral_signing_key_id: str = "",
) -> dict[str, JsonValue] | None:
    """Computes live `distillation_governance.candidate_pack_diff` purely via Ring-3A ports (`CLAIM-FR07-03`)."""
    pins = await pack_port.load_verified_tenant_pack_pins_async(tenant_id=tenant_id)
    eff_slug = vertical_slug.strip() or (pins[0].vertical_slug if pins else "")
    current_semver = pins[0].pack_semver if pins else "1.0.0"
    current_sha = pins[0].pack_jcs_sha256 if pins else ""

    drafts = await release_repo.list_normative_pack_drafts_ro_async(
        tenant_id=tenant_id,
        vertical_slug=eff_slug or None,
    )
    active_draft: NormativePackDraftRecord | None = None
    for d in drafts:
        if d.draft_status == NormativePackDraftStatus.PROVEN_READY_FOR_PEER:
            active_draft = d
            break
    if active_draft is None:
        for d in drafts:
            if d.draft_status in (
                NormativePackDraftStatus.DRAFT_PENDING_PROOF,
                NormativePackDraftStatus.SEALED_PROMOTED,
            ):
                active_draft = d
                break

    if active_draft is None:
        return None

    eff_key_id = chiral_signing_key_id.strip() or "tenant-stratum-beta-chiral"
    mat_cnt, syn_cnt = _count_materials_and_synonyms_delta(active_draft.materials_and_corrosion_delta)
    summary = CandidatePackDiffSummary(
        draft_id=str(active_draft.draft_id),
        vertical_slug=active_draft.vertical_slug,
        base_pack_semver=active_draft.base_pack_semver,
        target_pack_semver=active_draft.target_pack_semver,
        added_flange_count=len(active_draft.flange_drillings_delta),
        added_pt_curve_count=len(active_draft.pt_curves_delta),
        added_fluid_count=len(active_draft.fluid_profiles_delta),
        added_material_or_corrosion_count=mat_cnt,
        added_synonym_count=syn_cnt,
        has_safety_relaxation_warning=active_draft.has_safety_relaxation_warning,
        chiral_signing_key_id=eff_key_id,
    )

    sealed_match = await release_repo.get_tenant_sealed_pack_release_ro_async(
        tenant_id=tenant_id,
        vertical_slug=active_draft.vertical_slug,
        pack_semver=active_draft.target_pack_semver,
    )
    if sealed_match is not None and not chiral_signing_key_id.strip():
        eff_key_id = sealed_match.signer_key_id
    receipt_sha = str(
        active_draft.symbolic_proof_receipt_json.get("proof_digest_sha256")
        or active_draft.symbolic_proof_receipt_json.get("proof_sha256")
        or ""
    )
    candidate_sha = sealed_match.pack_jcs_sha256 if sealed_match is not None else receipt_sha

    wire_dict = candidate_pack_diff_to_dict(summary)
    wire_dict["chiral_signing_key_id"] = eff_key_id
    wire_dict["current_pack_semver"] = current_semver or active_draft.base_pack_semver
    wire_dict["candidate_pack_semver"] = active_draft.target_pack_semver
    wire_dict["current_pack_jcs_sha256"] = current_sha
    wire_dict["candidate_pack_jcs_sha256"] = candidate_sha
    wire_dict["dual_human_platform_ratified"] = bool(sealed_match is not None)
    wire_dict["draft_status"] = active_draft.draft_status.value
    wire_dict["bibliographic_citation"] = active_draft.bibliographic_citation
    return wire_dict


__all__: tuple[str, ...] = (
    "CandidatePackDiffSummary",
    "CompiledSignedPackBundleReceipt",
    "NormativePackDraftRecord",
    "NormativePackDraftStatus",
    "NormativePackReleaseCompilerPort",
    "NormativePackReleaseRecord",
    "TenantNormativePackReleaseRepositoryPort",
    "candidate_pack_diff_to_dict",
    "compute_candidate_pack_diff_for_tenant_async",
)

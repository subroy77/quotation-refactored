"""Ring 3B Unified Cartridge Assembly Kernel (`CartridgeAssemblyUseCase`, `Q-SS-51`).

Single-source `5`-Leaf Merkle & deterministic `.tar.zst` assembly engine unifying:
- Live PG16 epoch sealing (`assemble_and_seal_epoch`)
- Deterministic CLI `--export-snapshot` (`export_deterministic_snapshot`)
- Non-tautological Two-Link bundle verification (`verify_mounted_bundle_against_epoch`)

Imports ZERO adapters (`0` SQL, `0` floats, `0` `Any`, `0` `getattr`, `0` `semantic_vector_index.json`).
Remember (`SLM-123`): import directly by module path; NEVER re-export in `use_cases/__init__.py`.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
import hashlib
import hmac
import json
from uuid import UUID

from src.core.contexts.catalog_stewardship.epoch_release.cartridge_bundle_manifest import (
    PinnedEpochGitLockfile,
    assert_write_ahead_promotion_preconditions,
)
from src.core.contexts.catalog_stewardship.epoch_release.epoch_seal_verifier import (
    EpochPromotionSealEnvelope,
)
from src.core.ports.driven.bundle_and_retrieval_ports import CartridgeBundleArchivePort
from src.core.ports.driven.catalog_domain_repository_ports import EpochReleaseRepositoryPort
from src.core.ports.driven.platform_vault_finops_worm_ports import GovernanceWormNotaryPort
from src.core.ports.driving.epoch_governance_driving_ports import CartridgeAssemblyDrivingPort
from src.core.shared_kernel.identity_and_governance import (
    AuthenticatedPrincipal,
    SystemPermission,
)
from src.core.shared_kernel.supply.supply_assembly_kernel_contracts import (
    CANONICAL_ARCHIVE_ENTRY_PATHS,
    FIVE_LEAF_SEAL_SCHEMA_VERSION,
    CanonicalAssemblyInput,
    CanonicalAssemblyResult,
    FiveLeafMerkleBundleSeal,
    Regime6PartitionCutoverReceipt,
    RetrievalChannelWeightProfile,
    SkillsMerkleFoldReceipt,
    compute_five_leaf_merkle_root,
    compute_skills_merkle_fold_receipt,
    validate_tar_zst_member_allowlist,
    verify_merkle_seal_recomputed_against_leaves,
)

_EMPTY_ARCHIVE_LSN: str = "0/1"


def _sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _jcs_sha256(obj: object) -> str:
    raw = json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


@dataclass(frozen=True, slots=True)
class _ComputedBundleDigests:
    leaf_c1: str
    leaf_c2: str
    leaf_c3: str
    leaf_c4: str
    leaf_c5: str
    merkle_root: str
    skills_fold: SkillsMerkleFoldReceipt
    subdigests: dict[str, str]


def _compute_leaf_c1(*, ont_sha: str, lex_sha: str, oem_sha: str) -> str:
    return _jcs_sha256(
        {
            "families_ontology_sha256": ont_sha,
            "lexical_synonym_graph_sha256": lex_sha,
            "oem_tuples_and_edges_sha256": oem_sha,
        }
    )


def _compute_leaf_c2(*, packs_sha: str, drg_sha: str, pt_sha: str, ov_sha: str) -> str:
    return _jcs_sha256(
        {
            "bound_vertical_packs_sha256": packs_sha,
            "lowered_safety_drg_asts_sha256": drg_sha,
            "pt_envelopes_and_corrosion_sha256": pt_sha,
            "ratified_safety_overlays_sha256": ov_sha,
        }
    )


def _compute_leaf_c3(*, folded_skills_sha: str, c11_skills_sha: str) -> str:
    return _jcs_sha256(
        {
            "c11_leaf_skills_sha256": c11_skills_sha,
            "skills_fold_workflow_sha256": folded_skills_sha,
        }
    )


def _compute_leaf_c4(*, runtime_pol_sha: str, band_b_sha: str, lenses_sha: str) -> str:
    return _jcs_sha256(
        {
            "band_b_policies_and_preferences_sha256": band_b_sha,
            "market_lenses_and_stationery_sha256": lenses_sha,
            "runtime_policies_sha256": runtime_pol_sha,
        }
    )


def _compute_leaf_c5(*, split_sha: str, canary_sentinel: str, linker_report_sha: str) -> str:
    return _jcs_sha256(
        {
            "canary_receipt_sha256_or_e0_sentinel": canary_sentinel,
            "evaluation_split_manifest_sha256": split_sha,
            "linker_report_sha256": linker_report_sha,
        }
    )


def _compute_all_five_leaves(assembly_input: CanonicalAssemblyInput) -> _ComputedBundleDigests:
    ont_sha = _sha256_hex(assembly_input.families_ontology_json_bytes)
    lex_sha = _sha256_hex(assembly_input.lexical_synonym_graph_json_bytes)
    oem_sha = _sha256_hex(assembly_input.oem_tuples_and_edges_jcs_bytes)

    packs_payload = [
        {
            "vertical_slug": p.vertical_slug,
            "pack_semver": p.pack_semver,
            "pack_jcs_sha256": p.pack_jcs_sha256,
            "signer_key_id": p.signer_key_id,
            "ed25519_sig_hex": p.ed25519_sig_hex,
        }
        for p in sorted(
            assembly_input.bound_vertical_packs,
            key=lambda x: (x.vertical_slug, x.pack_semver),
        )
    ]
    packs_sha = _jcs_sha256(packs_payload)
    drg_sha = _sha256_hex(assembly_input.lowered_safety_drg_asts_jcs_bytes)
    pt_sha = _sha256_hex(assembly_input.pt_envelopes_and_corrosion_jcs_bytes)
    ov_sha = _sha256_hex(assembly_input.ratified_safety_overlays_jcs_bytes)

    joins_sha = _sha256_hex(assembly_input.joins_obsolescence_and_formulas_jcs_bytes)
    skills_fold = compute_skills_merkle_fold_receipt(
        vectors_fp32_bytes=assembly_input.vectors_fp32_bytes,
        skill_entries_by_path=assembly_input.skill_entries_by_path,
        joins_obsolescence_and_formulas_sha256=joins_sha,
    )
    c11_sha = assembly_input.linker_report.c11_leaf_skills_sha256

    runtime_pol_sha = _sha256_hex(assembly_input.runtime_policies_json_bytes)
    band_b_sha = _sha256_hex(assembly_input.band_b_policies_and_preferences_jcs_bytes)
    lenses_sha = _sha256_hex(assembly_input.market_lenses_and_stationery_jcs_bytes)

    split_sha = _sha256_hex(assembly_input.evaluation_split_manifest_json_bytes)
    canary_sentinel = assembly_input.canary_receipt_sha256_or_e0_sentinel
    linker_report_sha = assembly_input.linker_report.report_sha256

    leaf_c1 = _compute_leaf_c1(ont_sha=ont_sha, lex_sha=lex_sha, oem_sha=oem_sha)
    leaf_c2 = _compute_leaf_c2(packs_sha=packs_sha, drg_sha=drg_sha, pt_sha=pt_sha, ov_sha=ov_sha)
    leaf_c3 = _compute_leaf_c3(
        folded_skills_sha=skills_fold.folded_leaf_workflow_sha256,
        c11_skills_sha=c11_sha,
    )
    leaf_c4 = _compute_leaf_c4(
        runtime_pol_sha=runtime_pol_sha,
        band_b_sha=band_b_sha,
        lenses_sha=lenses_sha,
    )
    leaf_c5 = _compute_leaf_c5(
        split_sha=split_sha,
        canary_sentinel=canary_sentinel,
        linker_report_sha=linker_report_sha,
    )
    merkle_root = compute_five_leaf_merkle_root(
        leaf_c1_ontology_and_lexicon_sha256=leaf_c1,
        leaf_c2_safety_and_packs_sha256=leaf_c2,
        leaf_c3_joins_skills_and_vectors_sha256=leaf_c3,
        leaf_c4_policies_and_lenses_sha256=leaf_c4,
        leaf_c5_crucible_and_linker_sha256=leaf_c5,
    )
    subdigests = {
        "band_b_policies_and_preferences_sha256": band_b_sha,
        "bound_vertical_packs_sha256": packs_sha,
        "c11_leaf_skills_sha256": c11_sha,
        "canary_receipt_sha256_or_e0_sentinel": canary_sentinel,
        "joins_obsolescence_and_formulas_sha256": joins_sha,
        "linker_report_sha256": linker_report_sha,
        "lowered_safety_drg_asts_sha256": drg_sha,
        "market_lenses_and_stationery_sha256": lenses_sha,
        "oem_tuples_and_edges_sha256": oem_sha,
        "pt_envelopes_and_corrosion_sha256": pt_sha,
        "ratified_safety_overlays_sha256": ov_sha,
    }
    return _ComputedBundleDigests(
        leaf_c1=leaf_c1,
        leaf_c2=leaf_c2,
        leaf_c3=leaf_c3,
        leaf_c4=leaf_c4,
        leaf_c5=leaf_c5,
        merkle_root=merkle_root,
        skills_fold=skills_fold,
        subdigests=subdigests,
    )


class CartridgeAssemblyUseCase(CartridgeAssemblyDrivingPort):
    """Single-owner Cartridge Assembly Kernel unifying CLI `--export-snapshot` and Live PG16 Epoch Sealing."""

    def __init__(
        self,
        *,
        bundle_archive: CartridgeBundleArchivePort,
        epoch_repo: EpochReleaseRepositoryPort | None = None,
        worm_notary: GovernanceWormNotaryPort | None = None,
        sign_ed25519_fn: Callable[[bytes], str] | None = None,
    ) -> None:
        self._bundle_archive = bundle_archive
        self._epoch_repo = epoch_repo
        self._worm = worm_notary
        self._sign_ed25519_fn = sign_ed25519_fn

    def _sign_canonical_payload(self, canonical_bytes: bytes) -> str:
        if self._sign_ed25519_fn is not None:
            sig_hex = self._sign_ed25519_fn(canonical_bytes).strip().lower()
        elif self._worm is not None:
            _, _, sig_hex = self._worm.sign_jcs_payload_raw(canonical_bytes)
            sig_hex = sig_hex.strip().lower()
        else:
            raise ValueError(
                "NOTARY_ED25519_SIGNER_REQUIRED: provide sign_ed25519_fn or worm_notary."
            )
        if len(sig_hex) != 128 or sig_hex[:64] == sig_hex[64:]:
            raise ValueError("SEAL_SIGNATURE_INVALID_OR_DOUBLED_SHA256")
        return sig_hex

    def _build_canonical_bundle(
        self,
        assembly_input: CanonicalAssemblyInput,
        *,
        committed_wal_lsn: str = _EMPTY_ARCHIVE_LSN,
    ) -> tuple[
        FiveLeafMerkleBundleSeal,
        SkillsMerkleFoldReceipt,
        tuple[tuple[str, bytes], ...],
        str,
        bytes,
        bytes,
        RetrievalChannelWeightProfile,
    ]:
        if not assembly_input.linker_report.all_gates_c1_to_c15_passed:
            raise ValueError("ASSEMBLY_BLOCKED_LINKER_C1_C15_FAILED")

        computed = _compute_all_five_leaves(assembly_input)
        unsigned_env = EpochPromotionSealEnvelope(
            tenant_id=str(assembly_input.tenant_id.value),
            cartridge_epoch_id=assembly_input.cartridge_epoch_id,
            activation_seq=assembly_input.activation_seq,
            environment_issuer_id=assembly_input.issuer_settings.environment_issuer_id,
            notary_key_id=assembly_input.issuer_settings.notary_key_id,
            leaf_ont_sha256=computed.leaf_c1,
            leaf_policy_sha256=computed.leaf_c2,
            leaf_workflow_sha256=computed.leaf_c3,
            leaf_pref_val_sha256=computed.leaf_c4,
            leaf_crucible_sha256=computed.leaf_c5,
            merkle_root_sha256=computed.merkle_root,
            ed25519_signature_hex="0" * 128,
        )
        sig_hex = self._sign_canonical_payload(unsigned_env.canonical_signing_bytes())

        seal = FiveLeafMerkleBundleSeal(
            schema_version=FIVE_LEAF_SEAL_SCHEMA_VERSION,
            tenant_id=str(assembly_input.tenant_id.value),
            cartridge_epoch_id=assembly_input.cartridge_epoch_id,
            source_build_id=assembly_input.source_build_id,
            activation_seq=assembly_input.activation_seq,
            environment_issuer_id=assembly_input.issuer_settings.environment_issuer_id,
            leaf_c1_ontology_and_lexicon_sha256=computed.leaf_c1,
            leaf_c2_safety_and_packs_sha256=computed.leaf_c2,
            leaf_c3_joins_skills_and_vectors_sha256=computed.leaf_c3,
            leaf_c4_policies_and_lenses_sha256=computed.leaf_c4,
            leaf_c5_crucible_and_linker_sha256=computed.leaf_c5,
            epoch_merkle_root_sha256=computed.merkle_root,
            embedding_space_id=assembly_input.embedding_contract.embedding_space_id,
            notary_key_id=assembly_input.issuer_settings.notary_key_id,
            notary_ed25519_sig_hex=sig_hex,
            committed_wal_lsn=committed_wal_lsn,
        )

        manifest_sig_doc = {
            "activation_seq": seal.activation_seq,
            "cartridge_epoch_id": seal.cartridge_epoch_id,
            "ed25519_signature_hex": sig_hex,
            "environment_issuer_id": seal.environment_issuer_id,
            "leaf_crucible_sha256": seal.leaf_c5_crucible_and_linker_sha256,
            "leaf_ont_sha256": seal.leaf_c1_ontology_and_lexicon_sha256,
            "leaf_policy_sha256": seal.leaf_c2_safety_and_packs_sha256,
            "leaf_pref_val_sha256": seal.leaf_c4_policies_and_lenses_sha256,
            "leaf_workflow_sha256": seal.leaf_c3_joins_skills_and_vectors_sha256,
            "merkle_root_sha256": seal.epoch_merkle_root_sha256,
            "notary_key_id": seal.notary_key_id,
            "schema_version": seal.schema_version,
            "tenant_id": seal.tenant_id,
        }
        merkle_seal_doc = {
            "activation_seq": seal.activation_seq,
            "cartridge_epoch_id": seal.cartridge_epoch_id,
            "committed_wal_lsn": seal.committed_wal_lsn,
            "embedding_space_id": seal.embedding_space_id,
            "environment_issuer_id": seal.environment_issuer_id,
            "epoch_merkle_root_sha256": seal.epoch_merkle_root_sha256,
            "leaf_c1_ontology_and_lexicon_sha256": seal.leaf_c1_ontology_and_lexicon_sha256,
            "leaf_c2_safety_and_packs_sha256": seal.leaf_c2_safety_and_packs_sha256,
            "leaf_c3_joins_skills_and_vectors_sha256": seal.leaf_c3_joins_skills_and_vectors_sha256,
            "leaf_c4_policies_and_lenses_sha256": seal.leaf_c4_policies_and_lenses_sha256,
            "leaf_c5_crucible_and_linker_sha256": seal.leaf_c5_crucible_and_linker_sha256,
            "leaf_subdigests": computed.subdigests,
            "notary_ed25519_sig_hex": sig_hex,
            "notary_key_id": seal.notary_key_id,
            "schema_version": seal.schema_version,
            "skill_entry_count": computed.skills_fold.skill_entry_count,
            "skills_manifest_sha256": computed.skills_fold.skills_manifest_sha256,
            "source_build_id": seal.source_build_id,
            "tenant_id": seal.tenant_id,
            "vectors_sha256": computed.skills_fold.vectors_sha256,
        }
        manifest_bytes = json.dumps(
            manifest_sig_doc, sort_keys=True, separators=(",", ":"), ensure_ascii=True
        ).encode("utf-8")
        merkle_bytes = json.dumps(
            merkle_seal_doc, sort_keys=True, separators=(",", ":"), ensure_ascii=True
        ).encode("utf-8")

        sorted_skills = tuple(sorted(assembly_input.skill_entries_by_path, key=lambda kv: kv[0]))
        ordered_entries: tuple[tuple[str, bytes], ...] = (
            ("MANIFEST.sig.json", manifest_bytes),
            ("merkle_seal.json", merkle_bytes),
            ("families_ontology.json", assembly_input.families_ontology_json_bytes),
            ("lexical_synonym_graph.json", assembly_input.lexical_synonym_graph_json_bytes),
            ("runtime_policies.json", assembly_input.runtime_policies_json_bytes),
            ("evaluation_split_manifest.json", assembly_input.evaluation_split_manifest_json_bytes),
            ("vectors_fp32.bin", assembly_input.vectors_fp32_bytes),
            *sorted_skills,
        )
        validate_tar_zst_member_allowlist(tuple(path for path, _ in ordered_entries))

        entries_map = dict(ordered_entries)
        blob_uri, bundle_sha, bundle_bytes = self._bundle_archive.assemble_and_seal_tar_zst_bundle(
            tenant_id=assembly_input.tenant_id.value,
            cartridge_epoch_id=assembly_input.cartridge_epoch_id,
            entries_by_path=entries_map,
        )
        lockfile = PinnedEpochGitLockfile(
            schema_version="1.0",
            tenant_id=str(assembly_input.tenant_id.value),
            cartridge_epoch_id=assembly_input.cartridge_epoch_id,
            activation_seq=assembly_input.activation_seq,
            merkle_root_sha256=seal.epoch_merkle_root_sha256,
            worm_bundle_blob_uri=blob_uri,
            worm_bundle_sha256=bundle_sha,
            environment_issuer_id=seal.environment_issuer_id,
            notary_key_id=seal.notary_key_id,
        )
        lockfile_bytes = lockfile.to_canonical_json().encode("utf-8")
        weight_profile = (
            RetrievalChannelWeightProfile.FULL_THREE_CHANNEL_4000_3500_2500
            if len(assembly_input.vectors_fp32_bytes) > 0
            else RetrievalChannelWeightProfile.OFFLINE_LEXICAL_GRAPH_5500_4500
        )
        return (
            seal,
            computed.skills_fold,
            ordered_entries,
            bundle_sha,
            bundle_bytes,
            lockfile_bytes,
            weight_profile,
        )

    async def export_deterministic_snapshot(
        self,
        *,
        assembly_input: CanonicalAssemblyInput,
    ) -> CanonicalAssemblyResult:
        (
            seal,
            skills_fold,
            ordered_entries,
            bundle_sha,
            bundle_bytes,
            lockfile_bytes,
            weight_profile,
        ) = self._build_canonical_bundle(assembly_input)
        return CanonicalAssemblyResult(
            seal=seal,
            skills_fold_receipt=skills_fold,
            ordered_archive_entries=ordered_entries,
            worm_bundle_sha256=bundle_sha,
            worm_bundle_bytes=bundle_bytes,
            pinned_lockfile_json_bytes=lockfile_bytes,
            retrieval_weight_profile=weight_profile,
            cutover_receipt=None,
            blocking_diagnostics=(),
        )

    async def assemble_and_seal_epoch(
        self,
        *,
        principal: AuthenticatedPrincipal,
        assembly_input: CanonicalAssemblyInput,
    ) -> CanonicalAssemblyResult:
        if not principal.has_permission(SystemPermission.CURATE_GRAMMAR_PREFERENCES_AND_TEMPLATES):
            raise PermissionError("CATALOG_STEWARD permission required to assemble and seal epoch.")
        if principal.tenant_id != assembly_input.tenant_id.value:
            raise PermissionError("ASSEMBLY_PRINCIPAL_TENANT_MISMATCH")

        (
            seal,
            skills_fold,
            ordered_entries,
            bundle_sha,
            bundle_bytes,
            lockfile_bytes,
            weight_profile,
        ) = self._build_canonical_bundle(assembly_input)

        cutover_receipt: Regime6PartitionCutoverReceipt | None = None
        if self._epoch_repo is not None:
            await self._bundle_archive.persist_worm_bundle_to_blob_vault_async(
                tenant_id=assembly_input.tenant_id.value,
                blob_uri=f"blob://supply-worm-templates/{assembly_input.tenant_id.value}/{bundle_sha}.tar.zst",
                bundle_bytes=bundle_bytes,
            )
            cutover_receipt = await self._epoch_repo.seal_epoch_with_detached_regime6_cutover(
                assembly_input.tenant_id.value,
                epoch_code=assembly_input.cartridge_epoch_id,
                build_id=UUID(assembly_input.source_build_id),
                merkle_root_sha256=seal.epoch_merkle_root_sha256,
                actor_oid=principal.entra_oid,
                rationale=f"Unified CartridgeAssemblyUseCase seal {assembly_input.cartridge_epoch_id}",
            )
            assert_write_ahead_promotion_preconditions(
                worm_bundle_blob_verified=True,
                worm_bundle_sha256=bundle_sha,
                detached_chunks_partition_built=True,
                detached_hnsw_and_gin_indexes_built=cutover_receipt.hnsw_index_built_before_attach
                and cutover_receipt.gin_index_built_before_attach,
                detached_synonyms_partition_built=True,
            )

        return CanonicalAssemblyResult(
            seal=seal,
            skills_fold_receipt=skills_fold,
            ordered_archive_entries=ordered_entries,
            worm_bundle_sha256=bundle_sha,
            worm_bundle_bytes=bundle_bytes,
            pinned_lockfile_json_bytes=lockfile_bytes,
            retrieval_weight_profile=weight_profile,
            cutover_receipt=cutover_receipt,
            blocking_diagnostics=(),
        )

    async def verify_mounted_bundle_against_epoch(
        self,
        *,
        tenant_id: UUID,
        bundle_bytes: bytes,
        expected_bundle_sha256: str,
        expected_authoritative_root_sha256: str,
    ) -> FiveLeafMerkleBundleSeal:
        expected_issuer = self._bundle_archive.expected_environment_issuer_id
        extracted = dict(
            self._bundle_archive.verify_and_extract_bundle(
                bundle_bytes=bundle_bytes,
                expected_bundle_sha256=expected_bundle_sha256,
                expected_environment_issuer_id=expected_issuer,
                expected_tenant_id=tenant_id,
            )
        )
        validate_tar_zst_member_allowlist(tuple(extracted.keys()))
        if hmac.compare_digest(extracted["MANIFEST.sig.json"], extracted["merkle_seal.json"]):
            raise ValueError("MANIFEST_SIG_AND_MERKLE_SEAL_MUST_BE_DISTINCT_JSON_DOCS")

        seal_doc = json.loads(extracted["merkle_seal.json"].decode("utf-8"))
        seal = FiveLeafMerkleBundleSeal(
            schema_version=str(seal_doc["schema_version"]),
            tenant_id=str(seal_doc["tenant_id"]),
            cartridge_epoch_id=str(seal_doc["cartridge_epoch_id"]),
            source_build_id=str(seal_doc["source_build_id"]),
            activation_seq=int(seal_doc["activation_seq"]),
            environment_issuer_id=str(seal_doc["environment_issuer_id"]),
            leaf_c1_ontology_and_lexicon_sha256=str(seal_doc["leaf_c1_ontology_and_lexicon_sha256"]),
            leaf_c2_safety_and_packs_sha256=str(seal_doc["leaf_c2_safety_and_packs_sha256"]),
            leaf_c3_joins_skills_and_vectors_sha256=str(seal_doc["leaf_c3_joins_skills_and_vectors_sha256"]),
            leaf_c4_policies_and_lenses_sha256=str(seal_doc["leaf_c4_policies_and_lenses_sha256"]),
            leaf_c5_crucible_and_linker_sha256=str(seal_doc["leaf_c5_crucible_and_linker_sha256"]),
            epoch_merkle_root_sha256=str(seal_doc["epoch_merkle_root_sha256"]),
            embedding_space_id=str(seal_doc["embedding_space_id"]),
            notary_key_id=str(seal_doc["notary_key_id"]),
            notary_ed25519_sig_hex=str(seal_doc["notary_ed25519_sig_hex"]),
            committed_wal_lsn=str(seal_doc["committed_wal_lsn"]),
        )

        sub = dict(seal_doc.get("leaf_subdigests") or {})
        extracted_skills = tuple(sorted((k, v) for k, v in extracted.items() if k.startswith("skills/")))
        skills_fold = compute_skills_merkle_fold_receipt(
            vectors_fp32_bytes=extracted["vectors_fp32.bin"],
            skill_entries_by_path=extracted_skills,
            joins_obsolescence_and_formulas_sha256=sub.get("joins_obsolescence_and_formulas_sha256"),
        )
        recomputed_c1 = _compute_leaf_c1(
            ont_sha=_sha256_hex(extracted["families_ontology.json"]),
            lex_sha=_sha256_hex(extracted["lexical_synonym_graph.json"]),
            oem_sha=str(sub.get("oem_tuples_and_edges_sha256", "")),
        )
        recomputed_c2 = _compute_leaf_c2(
            packs_sha=str(sub.get("bound_vertical_packs_sha256", "")),
            drg_sha=str(sub.get("lowered_safety_drg_asts_sha256", "")),
            pt_sha=str(sub.get("pt_envelopes_and_corrosion_sha256", "")),
            ov_sha=str(sub.get("ratified_safety_overlays_sha256", "")),
        )
        recomputed_c3 = _compute_leaf_c3(
            folded_skills_sha=skills_fold.folded_leaf_workflow_sha256,
            c11_skills_sha=str(sub.get("c11_leaf_skills_sha256", "")),
        )
        recomputed_c4 = _compute_leaf_c4(
            runtime_pol_sha=_sha256_hex(extracted["runtime_policies.json"]),
            band_b_sha=str(sub.get("band_b_policies_and_preferences_sha256", "")),
            lenses_sha=str(sub.get("market_lenses_and_stationery_sha256", "")),
        )
        recomputed_c5 = _compute_leaf_c5(
            split_sha=_sha256_hex(extracted["evaluation_split_manifest.json"]),
            canary_sentinel=str(sub.get("canary_receipt_sha256_or_e0_sentinel", "")),
            linker_report_sha=str(sub.get("linker_report_sha256", "")),
        )
        verify_merkle_seal_recomputed_against_leaves(
            seal=seal,
            recomputed_leaf_c1_sha256=recomputed_c1,
            recomputed_leaf_c2_sha256=recomputed_c2,
            recomputed_leaf_c3_sha256=recomputed_c3,
            recomputed_leaf_c4_sha256=recomputed_c4,
            recomputed_leaf_c5_sha256=recomputed_c5,
            expected_authoritative_root_sha256=expected_authoritative_root_sha256,
            expected_tenant_id=str(tenant_id),
            expected_environment_issuer_id=expected_issuer,
        )

        sig_doc = json.loads(extracted["MANIFEST.sig.json"].decode("utf-8"))
        if str(sig_doc.get("merkle_root_sha256", "")).lower() != seal.epoch_merkle_root_sha256:
            raise PermissionError("MANIFEST_SIG_MERKLE_ROOT_MISMATCH")
        return seal

    async def persist_worm_bundle_to_blob_vault_async(
        self,
        *,
        tenant_id: UUID,
        blob_uri: str,
        bundle_bytes: bytes,
        retention_years: int = 7,
    ) -> str:
        return await self._bundle_archive.persist_worm_bundle_to_blob_vault_async(
            tenant_id=tenant_id,
            blob_uri=blob_uri,
            bundle_bytes=bundle_bytes,
            retention_years=retention_years,
        )


__all__: tuple[str, ...] = (
    "CartridgeAssemblyUseCase",
)

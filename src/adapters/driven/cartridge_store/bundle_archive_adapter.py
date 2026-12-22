"""Driven Adapter: `.tar.zst` Cartridge Bundle Archive, `< 2.5 ms` Two-Link Verifier, `N = 3` Warm Ring & `mmap` Retriever (`Q-SS-31, 32, 34, 35`).

Coordinates (`RULE-03`):
- [Row 1: System of Record + Row 5: System of Compliance + Row 6: Ephemeral Scratchpad x Col 1/Col 5: Local `mmap` & Azure WORM Blob]
- Is It a Sidecar?: NO (In-process `zstandard` + `tarfile` `filter='data'` + `Ed25519` + `array('f')`/`mmap` adapter).
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP
import hashlib
import io
import json
import logging
import mmap
import os
from pathlib import Path
import re
import tarfile
import tempfile
import time
from uuid import UUID

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)
from cryptography.hazmat.primitives.serialization import (
    Encoding,
    PublicFormat,
)
import zstandard as zstd

from src.adapters.driven.cartridge_store.azure_foundry_embedding_adapter import (
    pack_decimal_vectors_to_fp32_le_wire,
    unpack_fp32_le_wire_to_decimals,
)
from src.core.contexts.catalog_stewardship.epoch_release.cartridge_bundle_manifest import (
    CANONICAL_ARCHIVE_ENTRY_PATHS,
    MAX_DECOMPRESSED_BUNDLE_BYTES,
    BinaryVectorShardDescriptor,
    PinnedEpochGitLockfile,
    VectorBinaryEncodingKind,
    _CANONICAL_SKILL_ENTRY_RE,
    validate_archive_entry_allowlist,
)
from src.core.contexts.catalog_stewardship.epoch_release.epoch_seal_verifier import (
    CartridgeMountHealthState,
    EpochPromotionSealEnvelope,
    NotaryKeyRecord,
    TwoLinkMountVerificationResult,
    assert_key_eligible_for_new_seal_signing,
    recompute_five_leaf_merkle_root,
    verify_two_link_cartridge_mount,
)
from src.core.contexts.catalog_stewardship.epoch_release.warm_epoch_rollback import (
    WARM_PARTITION_RING_CAPACITY,
    RollbackGateVerdict,
    WarmEpochBankDescriptor,
    evaluate_rollback_eligibility_and_lane,
    select_evictable_warm_partitions,
)
from src.core.contexts.catalog_stewardship.ontology_and_morphology.hybrid_retrieval_contract import (
    FacetChannelHit,
    HybridRetrievalMode,
    RankedFamilyCandidate,
    RetrievalCardFacetKind,
    fuse_family_grouped_rrf,
)
from src.core.contexts.catalog_stewardship.studio_curation.market_channel_lens import (
    MarketChannelLensSpec,
    is_family_visible_under_market_lens,
)
from src.core.ports.driven.bundle_and_retrieval_ports import (
    AliasMatchScope,
    CartridgeBundleArchivePort,
    CatalogRetrievalPort,
    CatalogRetrievalQuery,
    CatalogRetrievalResult,
    RankedCatalogCandidate,
    RetrievalExecutionMode,
)
from src.core.shared_kernel.supply.cegar_safety_guards import (
    SkillsMerkleFoldReceipt,
    compute_skills_merkle_fold_receipt,
)
from src.core.shared_kernel.demand.demand_supply_seam_receipts import (
    EpochBundleSealVerificationReceipt,
    verify_epoch_bundle_seal_receipt,
)
from src.core.shared_kernel.primitives import JsonObject, JsonValue
from src.core.shared_kernel.runtime_environment import evaluate_is_cloud_environment
from src.core.shared_kernel.supply.supply_assembly_kernel_contracts import (
    FIVE_LEAF_SEAL_SCHEMA_VERSION,
    FiveLeafMerkleBundleSeal,
    verify_merkle_seal_recomputed_against_leaves,
)
from src.core.shared_kernel.worm_ledger import NotaryKeyLifecycleState


class TenantEpochIsolationError(PermissionError):
    """Raised when a retrieval call violates bound `(tenant_id, cartridge_epoch_sha)` isolation (`Q-DS-09`)."""


_LOGGER = logging.getLogger(__name__)


def _is_cloud_environment(app_env: str | None = None) -> bool:
    return evaluate_is_cloud_environment({}, app_env_override=app_env)


def _discover_canonical_skill_entries(cartridge_dir: Path) -> tuple[tuple[str, bytes], ...]:
    """Discovers lexicographically sorted canonical `skills/*` files under `cartridge_dir` (`Q-DS-51`)."""
    skills_root = cartridge_dir / "skills"
    if not skills_root.is_dir():
        return ()
    discovered: list[tuple[str, bytes]] = []
    for path_obj in sorted(skills_root.rglob("*.md")):
        if not path_obj.is_file():
            continue
        rel_posix = path_obj.relative_to(cartridge_dir).as_posix()
        if not _CANONICAL_SKILL_ENTRY_RE.match(rel_posix):
            raise ValueError(f"ARCHIVE_UNEXPECTED_SKILL_ENTRY_BLOCKED: '{rel_posix}'")
        discovered.append((rel_posix, path_obj.read_bytes()))
    discovered.sort(key=lambda item: item[0])
    return tuple(discovered)


def derive_ed25519_keypair_hex(seed_bytes_32: bytes) -> tuple[str, str]:
    """Deterministically derives `(private_seed_hex, public_key_hex)` from a 32-byte seed."""
    if len(seed_bytes_32) != 32:
        raise ValueError("Ed25519 seed must be exactly 32 bytes.")
    priv = Ed25519PrivateKey.from_private_bytes(seed_bytes_32)
    pub_bytes = priv.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
    return (seed_bytes_32.hex(), pub_bytes.hex())


def verify_ed25519_raw(pub_bytes: bytes, message: bytes, sig_bytes: bytes) -> bool:
    """Pure cryptographic callback injected into `verify_two_link_cartridge_mount`."""
    try:
        pub = Ed25519PublicKey.from_public_bytes(pub_bytes)
        pub.verify(sig_bytes, message)
        return True
    except (InvalidSignature, ValueError, TypeError):
        return False


def sign_epoch_seal_envelope(
    *,
    private_seed_hex: str,
    key_record: NotaryKeyRecord,
    tenant_id: str,
    cartridge_epoch_id: str,
    activation_seq: int,
    leaf_ont_sha256: str,
    leaf_policy_sha256: str,
    leaf_workflow_sha256: str,
    leaf_pref_val_sha256: str,
    leaf_crucible_sha256: str,
) -> EpochPromotionSealEnvelope:
    """Verifies `key_record` is `ACTIVE`, computes Link-1 `5`-Leaf Merkle root, and signs Link-2 `Ed25519` envelope."""
    assert_key_eligible_for_new_seal_signing(key_record)
    merkle_root = recompute_five_leaf_merkle_root(
        leaf_ont_sha256=leaf_ont_sha256,
        leaf_policy_sha256=leaf_policy_sha256,
        leaf_workflow_sha256=leaf_workflow_sha256,
        leaf_pref_val_sha256=leaf_pref_val_sha256,
        leaf_crucible_sha256=leaf_crucible_sha256,
    )
    unsigned_env = EpochPromotionSealEnvelope(
        tenant_id=tenant_id,
        cartridge_epoch_id=cartridge_epoch_id,
        activation_seq=activation_seq,
        environment_issuer_id=key_record.environment_issuer_id,
        notary_key_id=key_record.key_id,
        leaf_ont_sha256=leaf_ont_sha256.lower(),
        leaf_policy_sha256=leaf_policy_sha256.lower(),
        leaf_workflow_sha256=leaf_workflow_sha256.lower(),
        leaf_pref_val_sha256=leaf_pref_val_sha256.lower(),
        leaf_crucible_sha256=leaf_crucible_sha256.lower(),
        merkle_root_sha256=merkle_root,
        ed25519_signature_hex="",
    )
    priv = Ed25519PrivateKey.from_private_bytes(bytes.fromhex(private_seed_hex))
    sig_hex = priv.sign(unsigned_env.canonical_signing_bytes()).hex()
    return EpochPromotionSealEnvelope(
        tenant_id=unsigned_env.tenant_id,
        cartridge_epoch_id=unsigned_env.cartridge_epoch_id,
        activation_seq=unsigned_env.activation_seq,
        environment_issuer_id=unsigned_env.environment_issuer_id,
        notary_key_id=unsigned_env.notary_key_id,
        leaf_ont_sha256=unsigned_env.leaf_ont_sha256,
        leaf_policy_sha256=unsigned_env.leaf_policy_sha256,
        leaf_workflow_sha256=unsigned_env.leaf_workflow_sha256,
        leaf_pref_val_sha256=unsigned_env.leaf_pref_val_sha256,
        leaf_crucible_sha256=unsigned_env.leaf_crucible_sha256,
        merkle_root_sha256=unsigned_env.merkle_root_sha256,
        ed25519_signature_hex=sig_hex,
    )


EMBEDDING_DIMENSION_1536: int = 1536


def pack_vectors_fp32_le(
    vectors: Sequence[Sequence[Decimal | int | str]],
) -> tuple[bytes, BinaryVectorShardDescriptor]:
    """Packs `N x 1536` exact `Decimal` vectors into zero-JSON IEEE-754 little-endian `vectors_fp32.bin` (`Q-SS-34 § 2.3`)."""
    dim = len(vectors[0]) if vectors else EMBEDDING_DIMENSION_1536
    dec_vectors: list[tuple[Decimal, ...]] = []
    for vec in vectors:
        if len(vec) != dim:
            raise ValueError(f"Inconsistent vector dimension {len(vec)} != {dim}.")
        dec_vectors.append(tuple(v if isinstance(v, Decimal) else Decimal(str(v)) for v in vec))
    raw_bytes = pack_decimal_vectors_to_fp32_le_wire(dec_vectors, dimension=dim)
    desc = BinaryVectorShardDescriptor(
        entry_path="vectors_fp32.bin",
        encoding=VectorBinaryEncodingKind.IEEE754_FP32_LITTLE_ENDIAN,
        vector_count=len(vectors),
        dimension=dim,
        byte_length=len(raw_bytes),
        sha256_hex=hashlib.sha256(raw_bytes).hexdigest(),
    )
    return (raw_bytes, desc)


@dataclass
class MountedWarmBundleSlot:
    """Verified warm-ring epoch slot ready for `< 50 ms` pointer switch and `< 2.5 ms` mount checks."""

    cartridge_epoch_id: str
    epoch_sha256: str
    activation_seq: int
    worm_bundle_blob_uri: str
    worm_bundle_sha256: str
    seal_envelope: EpochPromotionSealEnvelope
    extracted_entries: dict[str, bytes]
    mount_verification: TwoLinkMountVerificationResult
    has_active_safety_recall: bool = False
    had_safety_tightening: bool = False
    had_safety_widening: bool = False
    open_quote_draft_refcount: int = 0
    partition_attached: bool = True
    seal_verification_receipt: EpochBundleSealVerificationReceipt | None = None


class CartridgeBundleArchiveAdapter(CartridgeBundleArchivePort):
    """Unidirectional `.tar.zst` archive builder, pre-unpack `MANIFEST.sig.json` verifier, and `N = 3` warm ring."""

    def __init__(
        self,
        *,
        expected_environment_issuer_id: str = "quotation-prod-india",
        ring_capacity: int = WARM_PARTITION_RING_CAPACITY,
        signing_seed_hex: str | None = None,
        app_env: str | None = None,
        blob_vault: Any | None = None,
    ) -> None:
        self._expected_issuer_id = expected_environment_issuer_id
        self._ring_capacity = ring_capacity
        self._is_cloud = _is_cloud_environment(app_env)
        self._blob_vault = blob_vault
        self._keyring: dict[str, NotaryKeyRecord] = {}
        self._tenant_key_ids: dict[UUID, set[str]] = {}
        self._worm_blobs: dict[str, bytes] = {}
        self._warm_slots_by_tenant: dict[UUID, dict[str, MountedWarmBundleSlot]] = {}
        self._active_epoch_by_tenant: dict[UUID, str] = {}
        self._max_activation_seq_by_tenant: dict[UUID, int] = {}
        self._plane_mount_health_by_tenant: dict[UUID, TwoLinkMountVerificationResult] = {}

        raw_seed_hex = (signing_seed_hex or "").strip()
        if raw_seed_hex:
            seed_bytes = bytes.fromhex(raw_seed_hex)
            if len(seed_bytes) != 32:
                raise ValueError("signing_seed_hex must decode to exactly 32 bytes.")
        elif self._is_cloud:
            raise RuntimeError(
                "FATAL_SECURITY_FUSE: explicit signing_seed_hex is mandatory in cloud runtime."
            )
        else:
            seed_bytes = os.urandom(32)

        self._default_seed_hex, default_pub_hex = derive_ed25519_keypair_hex(seed_bytes)
        default_key_id = "notary-ed25519-k1-active"
        self._active_signing_key_id = default_key_id
        self.register_notary_key(
            NotaryKeyRecord(
                key_id=default_key_id,
                public_key_hex=default_pub_hex,
                lifecycle_state=NotaryKeyLifecycleState.ACTIVE,
                environment_issuer_id=expected_environment_issuer_id,
            )
        )

    @property
    def expected_environment_issuer_id(self) -> str:
        return self._expected_issuer_id

    @property
    def expected_issuer_id(self) -> str:
        return self._expected_issuer_id

    @property
    def default_active_seed_hex(self) -> str:
        return self._default_seed_hex

    def register_notary_key(
        self,
        record: NotaryKeyRecord,
        *,
        tenant_id: UUID | None = None,
    ) -> None:
        self._keyring[record.key_id] = record
        if tenant_id is not None:
            self._tenant_key_ids.setdefault(tenant_id, set()).add(record.key_id)

    def transition_notary_key_state(
        self,
        key_id: str,
        new_state: NotaryKeyLifecycleState | str,
        *,
        tenant_id: UUID | None = None,
    ) -> NotaryKeyRecord:
        if tenant_id is not None:
            self._tenant_key_ids.setdefault(tenant_id, set()).add(key_id)
        coerced_state = (
            new_state
            if isinstance(new_state, NotaryKeyLifecycleState)
            else NotaryKeyLifecycleState(str(new_state).strip().upper())
        )
        existing = self._keyring[key_id]
        updated = NotaryKeyRecord(
            key_id=existing.key_id,
            public_key_hex=existing.public_key_hex,
            lifecycle_state=coerced_state,
            environment_issuer_id=existing.environment_issuer_id,
        )
        self._keyring[key_id] = updated
        return updated

    async def transition_notary_key_state_async(
        self,
        key_id: str,
        new_state: NotaryKeyLifecycleState | str,
        *,
        tenant_id: UUID | None = None,
    ) -> NotaryKeyRecord:
        return self.transition_notary_key_state(key_id, new_state, tenant_id=tenant_id)

    def list_keyring(self, tenant_id: UUID | None = None) -> tuple[NotaryKeyRecord, ...]:
        if tenant_id is None:
            return tuple(self._keyring[k] for k in sorted(self._keyring))
        owned = self._tenant_key_ids.get(tenant_id, set())
        other_tenant_keys = {
            kid
            for other_tid, kset in self._tenant_key_ids.items()
            if other_tid != tenant_id
            for kid in kset
        }
        return tuple(
            self._keyring[k]
            for k in sorted(self._keyring)
            if k in owned or k not in other_tenant_keys
        )

    def get_tenant_mount_health(self, tenant_id: UUID) -> TwoLinkMountVerificationResult:
        return self._plane_mount_health_by_tenant.get(
            tenant_id,
            TwoLinkMountVerificationResult(
                health_state=CartridgeMountHealthState.MOUNT_VERIFIED_HEALTHY,
                quote_plane_http_status=200,
                recovery_plane_http_status=200,
                failure_code=None,
                recomputed_merkle_root_sha256="",
            ),
        )

    def build_bundle_from_cartridge_dir(
        self,
        *,
        tenant_id: UUID,
        cartridge_dir: Path,
        cartridge_epoch_id: str | None = None,
        activation_seq: int | None = None,
        signing_key_id: str = "notary-ed25519-k1-active",
        signing_seed_hex: str | None = None,
    ) -> tuple[str, str, bytes, PinnedEpochGitLockfile]:
        """Packages a cartridge directory into a deterministic `.tar.zst` bundle + `< 2 KB` `PinnedEpochGitLockfile`."""
        ont_b = (cartridge_dir / "families_ontology.json").read_bytes()
        pol_b = (cartridge_dir / "runtime_policies.json").read_bytes()
        lex_b = (cartridge_dir / "lexical_synonym_graph.json").read_bytes()
        split_b = (cartridge_dir / "evaluation_split_manifest.json").read_bytes()
        seal_orig = json.loads((cartridge_dir / "merkle_seal.json").read_text(encoding="utf-8"))

        epoch_id = cartridge_epoch_id or str(seal_orig["cartridge_epoch_id"])
        next_seq = (
            activation_seq
            if activation_seq is not None
            else (self._max_activation_seq_by_tenant.get(tenant_id, 0) + 1)
        )

        # Read compact binary fp32 shard from vectors_fp32.bin (0 semantic_vector_index.json!)
        vec_bin_path = cartridge_dir / "vectors_fp32.bin"
        if vec_bin_path.is_file():
            vec_bin_bytes = vec_bin_path.read_bytes()
        else:
            vec_bin_bytes, _vec_desc = pack_vectors_fp32_le(())

        discovered_skill_entries = _discover_canonical_skill_entries(cartridge_dir)
        fold_receipt = compute_skills_merkle_fold_receipt(
            vectors_fp32_bytes=vec_bin_bytes,
            skill_entries_by_path=discovered_skill_entries,
        )

        l_ont = hashlib.sha256(ont_b).hexdigest()
        l_pol = hashlib.sha256(pol_b).hexdigest()
        l_wf = fold_receipt.folded_leaf_workflow_sha256
        l_pref = hashlib.sha256(lex_b).hexdigest()
        l_cruc = hashlib.sha256(split_b).hexdigest()

        eff_signing_key_id = (
            signing_key_id
            if (
                signing_key_id in self._keyring
                or signing_key_id != "notary-ed25519-k1-active"
            )
            else self._active_signing_key_id
        )
        key_rec = self._keyring[eff_signing_key_id]
        eff_seed = signing_seed_hex if signing_seed_hex is not None else self._default_seed_hex
        seal_env = sign_epoch_seal_envelope(
            private_seed_hex=eff_seed,
            key_record=key_rec,
            tenant_id=str(tenant_id),
            cartridge_epoch_id=epoch_id,
            activation_seq=next_seq,
            leaf_ont_sha256=l_ont,
            leaf_policy_sha256=l_pol,
            leaf_workflow_sha256=l_wf,
            leaf_pref_val_sha256=l_pref,
            leaf_crucible_sha256=l_cruc,
        )

        merkle_seal_payload: JsonObject = {
            "activation_seq": next_seq,
            "catalog_pdf_count": int(seal_orig.get("catalog_pdf_count", 105)),
            "cartridge_epoch_id": epoch_id,
            "environment_issuer_id": seal_env.environment_issuer_id,
            "leaf_crucible_sha256": l_cruc,
            "leaf_ont_sha256": l_ont,
            "leaf_policy_sha256": l_pol,
            "leaf_pref_val_sha256": l_pref,
            "leaf_workflow_sha256": l_wf,
            "lifecycle_state": "ACTIVE_PINNED",
            "merkle_root_sha256": seal_env.merkle_root_sha256,
            "notary_key_id": seal_env.notary_key_id,
            "skill_entry_count": fold_receipt.skill_entry_count,
            "skills_manifest_sha256": fold_receipt.skills_manifest_sha256,
            "tenant_id": str(tenant_id),
        }
        merkle_seal_bytes = json.dumps(
            merkle_seal_payload,
            indent=2,
            sort_keys=True,
        ).encode("utf-8")

        manifest_sig_bytes = json.dumps(
            {
                "activation_seq": seal_env.activation_seq,
                "cartridge_epoch_id": seal_env.cartridge_epoch_id,
                "ed25519_signature_hex": seal_env.ed25519_signature_hex,
                "environment_issuer_id": seal_env.environment_issuer_id,
                "leaf_crucible_sha256": seal_env.leaf_crucible_sha256,
                "leaf_ont_sha256": seal_env.leaf_ont_sha256,
                "leaf_policy_sha256": seal_env.leaf_policy_sha256,
                "leaf_pref_val_sha256": seal_env.leaf_pref_val_sha256,
                "leaf_workflow_sha256": seal_env.leaf_workflow_sha256,
                "merkle_root_sha256": seal_env.merkle_root_sha256,
                "notary_key_id": seal_env.notary_key_id,
                "tenant_id": seal_env.tenant_id,
            },
            indent=2,
            sort_keys=True,
        ).encode("utf-8")

        entries: dict[str, bytes] = {
            "MANIFEST.sig.json": manifest_sig_bytes,
            "merkle_seal.json": merkle_seal_bytes,
            "families_ontology.json": ont_b,
            "lexical_synonym_graph.json": lex_b,
            "runtime_policies.json": pol_b,
            "evaluation_split_manifest.json": split_b,
            "vectors_fp32.bin": vec_bin_bytes,
        }
        for rel_path, payload in discovered_skill_entries:
            entries[rel_path] = payload

        blob_uri, bundle_sha, raw_bundle = self.assemble_and_seal_tar_zst_bundle(
            tenant_id=tenant_id,
            cartridge_epoch_id=epoch_id,
            entries_by_path=entries,
        )
        lockfile = PinnedEpochGitLockfile(
            schema_version="1.0",
            tenant_id=str(tenant_id),
            cartridge_epoch_id=epoch_id,
            activation_seq=next_seq,
            merkle_root_sha256=seal_env.merkle_root_sha256,
            worm_bundle_blob_uri=blob_uri,
            worm_bundle_sha256=bundle_sha,
            environment_issuer_id=seal_env.environment_issuer_id,
            notary_key_id=seal_env.notary_key_id,
        )
        return (blob_uri, bundle_sha, raw_bundle, lockfile)

    def assemble_and_seal_tar_zst_bundle(
        self,
        *,
        tenant_id: UUID,
        cartridge_epoch_id: str,
        entries_by_path: Mapping[str, bytes],
    ) -> tuple[str, str, bytes]:
        if not isinstance(tenant_id, UUID):
            raise ValueError("BUNDLE_SEAL_INVALID_TENANT_ID")
        epoch_clean = cartridge_epoch_id.strip()
        if not epoch_clean:
            raise ValueError("BUNDLE_SEAL_EMPTY_CARTRIDGE_EPOCH_ID")

        ordered_names = tuple(
            p for p in CANONICAL_ARCHIVE_ENTRY_PATHS if p in entries_by_path
        ) + tuple(sorted(k for k in entries_by_path if k not in CANONICAL_ARCHIVE_ENTRY_PATHS))
        validate_archive_entry_allowlist(ordered_names)

        # Fail-closed validation binding MANIFEST.sig.json (tenant_id, cartridge_epoch_id) to caller arguments (`Q-DS-51`).
        sig_doc = json.loads(entries_by_path["MANIFEST.sig.json"].decode("utf-8"))
        manifest_tid = str(sig_doc.get("tenant_id", "")).strip().lower()
        manifest_epoch = str(sig_doc.get("cartridge_epoch_id", "")).strip()
        if manifest_tid != str(tenant_id).lower():
            raise PermissionError(
                f"BUNDLE_SEAL_TENANT_MISMATCH: manifest='{manifest_tid}' != expected='{str(tenant_id).lower()}'"
            )
        if manifest_epoch != epoch_clean:
            raise ValueError(
                f"BUNDLE_SEAL_EPOCH_MISMATCH: manifest='{manifest_epoch}' != expected='{epoch_clean}'"
            )

        tar_buf = io.BytesIO()
        with tarfile.open(fileobj=tar_buf, mode="w:") as tf:
            for name in ordered_names:
                payload = entries_by_path[name]
                info = tarfile.TarInfo(name=name)
                info.size = len(payload)
                info.mtime = 0
                info.uid = 0
                info.gid = 0
                info.uname = ""
                info.gname = ""
                info.mode = 0o444
                tf.addfile(info, io.BytesIO(payload))

        compressor = zstd.ZstdCompressor(level=3)
        compressed_bytes = compressor.compress(tar_buf.getvalue())
        bundle_sha = hashlib.sha256(compressed_bytes).hexdigest()
        blob_uri = f"blob://supply-worm-templates/{bundle_sha}"
        self._worm_blobs[blob_uri] = compressed_bytes
        _LOGGER.debug(
            "Sealed cartridge tar.zst bundle tenant=%s epoch=%s entries=%d sha=%s",
            str(tenant_id),
            epoch_clean,
            len(ordered_names),
            bundle_sha[:12],
        )
        return (blob_uri, bundle_sha, compressed_bytes)

    async def persist_worm_bundle_to_blob_vault_async(
        self,
        *,
        tenant_id: UUID,
        blob_uri: str,
        bundle_bytes: bytes,
        retention_years: int = 7,
    ) -> str:
        """Persists sealed `.tar.zst` bundle to Azure Blob WORM storage (`0` RAM-only cloud persistence)."""
        if self._blob_vault is None:
            if self._is_cloud:
                raise RuntimeError(
                    "FATAL_WORM_BLOB_VAULT_REQUIRED_IN_CLOUD: CartridgeBundleArchiveAdapter requires "
                    "a bound CatalogBlobVaultPort to persist .tar.zst bundles in cloud runtime."
                )
            uri_clean = blob_uri.strip()
            _container, sep, blob_name = uri_clean[len("blob://") :].partition("/")
            if not uri_clean.startswith("blob://") or ".." in uri_clean or not sep or not blob_name:
                raise ValueError(f"INVALID_WORM_BUNDLE_BLOB_URI:{blob_uri!r}")
            self._worm_blobs[uri_clean] = bundle_bytes
            return uri_clean
        # With a vault bound, the blob name is derived from the tenant and the bundle hash, so
        # the caller's `blob_uri` cannot point the write at another tenant's path.
        bundle_sha = hashlib.sha256(bundle_bytes).hexdigest()
        container_name = "supply-worm-templates"
        blob_name = f"{str(tenant_id).lower()}/epochs/{bundle_sha}.tar.zst"
        receipt = await self._blob_vault.put_claim_check_blob(
            container_name=container_name,
            content_bytes=bundle_bytes,
            content_type="application/zstd",
            blob_name_override=blob_name,
            tenant_id=tenant_id,
        )
        retain_until = (
            datetime.now(UTC) + timedelta(days=365 * max(1, int(retention_years)) + 2)
        ).isoformat()
        await self._blob_vault.arm_epoch_worm_lock(
            container_name=container_name,
            blob_name=receipt.blob_name,
            version_id=receipt.version_id,
            retain_until_utc_iso=retain_until,
        )
        self._worm_blobs[receipt.claim_check_uri] = bundle_bytes
        return str(receipt.claim_check_uri)

    def _decompress_zstd_bounded(self, bundle_bytes: bytes) -> bytes:
        """Streams zstd decompression with a hard `128 MiB` decompression-bomb fuse (`Q-SS-34 § 4.1`)."""
        dctx = zstd.ZstdDecompressor()
        out_chunks: list[bytes] = []
        total = 0
        with dctx.stream_reader(io.BytesIO(bundle_bytes)) as reader:
            while True:
                chunk = reader.read(65536)
                if not chunk:
                    break
                total += len(chunk)
                if total > MAX_DECOMPRESSED_BUNDLE_BYTES:
                    raise ValueError(
                        f"ZSTD_DECOMPRESSION_BOMB_EXCEEDED_128MIB: Decompressed stream exceeded {MAX_DECOMPRESSED_BUNDLE_BYTES} bytes!"
                    )
                out_chunks.append(chunk)
        return b"".join(out_chunks)

    def verify_and_extract_bundle(
        self,
        *,
        bundle_bytes: bytes,
        expected_bundle_sha256: str,
        expected_environment_issuer_id: str | None = None,
        tenant_id_for_health: UUID | None = None,
        expected_tenant_id: UUID | None = None,
    ) -> Mapping[str, bytes]:
        issuer = expected_environment_issuer_id or self._expected_issuer_id
        eff_tid = expected_tenant_id or tenant_id_for_health
        if eff_tid is None:
            raise ValueError("EXPECTED_TENANT_ID_REQUIRED")
        actual_bundle_sha = hashlib.sha256(bundle_bytes).hexdigest()
        if actual_bundle_sha != expected_bundle_sha256.lower():
            tamper = TwoLinkMountVerificationResult(
                health_state=CartridgeMountHealthState.DEGRADED_TAMPER_LOCK_QUOTE_503,
                quote_plane_http_status=503,
                recovery_plane_http_status=200,
                failure_code="BUNDLE_OUTER_SHA256_MISMATCH",
                recomputed_merkle_root_sha256="",
            )
            self._plane_mount_health_by_tenant[eff_tid] = tamper
            raise ValueError("BUNDLE_OUTER_SHA256_MISMATCH")

        tar_bytes = self._decompress_zstd_bounded(bundle_bytes)
        with tarfile.open(fileobj=io.BytesIO(tar_bytes), mode="r:") as tf:
            members = tf.getmembers()
            for m in members:
                if not m.isfile():
                    raise ValueError(f"ARCHIVE_NON_REGULAR_MEMBER_BLOCKED: '{m.name}' is not a regular file!")
            validate_archive_entry_allowlist(tuple(m.name for m in members))

            # STEP 1: Read & verify MANIFEST.sig.json BEFORE unpacking remaining entries!
            sig_member = members[0]
            sig_fp = tf.extractfile(sig_member)
            assert sig_fp is not None
            sig_doc = json.loads(sig_fp.read().decode("utf-8"))
            seal_env = EpochPromotionSealEnvelope(
                tenant_id=str(sig_doc["tenant_id"]),
                cartridge_epoch_id=str(sig_doc["cartridge_epoch_id"]),
                activation_seq=int(sig_doc["activation_seq"]),
                environment_issuer_id=str(sig_doc["environment_issuer_id"]),
                notary_key_id=str(sig_doc["notary_key_id"]),
                leaf_ont_sha256=str(sig_doc["leaf_ont_sha256"]),
                leaf_policy_sha256=str(sig_doc["leaf_policy_sha256"]),
                leaf_workflow_sha256=str(sig_doc["leaf_workflow_sha256"]),
                leaf_pref_val_sha256=str(sig_doc["leaf_pref_val_sha256"]),
                leaf_crucible_sha256=str(sig_doc["leaf_crucible_sha256"]),
                merkle_root_sha256=str(sig_doc["merkle_root_sha256"]),
                ed25519_signature_hex=str(sig_doc["ed25519_signature_hex"]),
            )

            # LM-42(A) / Q-DS-45: Fail-closed cross-tenant seal replay check & tenant-scoped keyring!
            if seal_env.tenant_id.strip().lower() != str(eff_tid).lower():
                cross_tenant_fail = TwoLinkMountVerificationResult(
                    health_state=CartridgeMountHealthState.DEGRADED_TAMPER_LOCK_QUOTE_503,
                    quote_plane_http_status=503,
                    recovery_plane_http_status=200,
                    failure_code="LINK2_CROSS_TENANT_SEAL_REPLAY_BLOCKED",
                    recomputed_merkle_root_sha256=recompute_five_leaf_merkle_root(
                        leaf_ont_sha256=seal_env.leaf_ont_sha256,
                        leaf_policy_sha256=seal_env.leaf_policy_sha256,
                        leaf_workflow_sha256=seal_env.leaf_workflow_sha256,
                        leaf_pref_val_sha256=seal_env.leaf_pref_val_sha256,
                        leaf_crucible_sha256=seal_env.leaf_crucible_sha256,
                    ),
                )
                self._plane_mount_health_by_tenant[eff_tid] = cross_tenant_fail
                raise PermissionError("PRE_UNPACK_SEAL_REJECTED:LINK2_CROSS_TENANT_SEAL_REPLAY_BLOCKED")

            scoped_keyring = {k.key_id: k for k in self.list_keyring(eff_tid)}

            # Pre-unpack Link-2 check using manifest's declared leaves
            pre_unpack_check = verify_two_link_cartridge_mount(
                seal=seal_env,
                actual_leaf_ont_sha256=seal_env.leaf_ont_sha256,
                actual_leaf_policy_sha256=seal_env.leaf_policy_sha256,
                actual_leaf_workflow_sha256=seal_env.leaf_workflow_sha256,
                actual_leaf_pref_val_sha256=seal_env.leaf_pref_val_sha256,
                actual_leaf_crucible_sha256=seal_env.leaf_crucible_sha256,
                expected_environment_issuer_id=issuer,
                trusted_keyring_by_id=scoped_keyring,
                ed25519_verify_fn=verify_ed25519_raw,
                expected_tenant_id=str(eff_tid),
            )
            if pre_unpack_check.health_state != CartridgeMountHealthState.MOUNT_VERIFIED_HEALTHY:
                self._plane_mount_health_by_tenant[eff_tid] = pre_unpack_check
                raise PermissionError(
                    f"PRE_UNPACK_SEAL_REJECTED:{pre_unpack_check.failure_code}"
                )

            # STEP 2: Safe extraction through Python 3.12 `tarfile.data_filter` + Link-1 actual payload SHA-256 verify
            extracted: dict[str, bytes] = {}
            virtual_dest = str(Path(tempfile.gettempdir()) / "qbundle_verified_root")
            for m in members:
                safe_m = tarfile.data_filter(m, virtual_dest)
                f_obj = tf.extractfile(safe_m)
                assert f_obj is not None
                extracted[safe_m.name] = f_obj.read()

        extracted_skills = tuple(
            sorted((k, v) for k, v in extracted.items() if k.startswith("skills/"))
        )
        seal_meta = json.loads(extracted["merkle_seal.json"].decode("utf-8"))
        if str(seal_meta.get("schema_version") or "") == FIVE_LEAF_SEAL_SCHEMA_VERSION and isinstance(
            seal_meta.get("leaf_subdigests"), dict
        ):
            sub = dict(seal_meta["leaf_subdigests"])
            verify_fold_receipt = compute_skills_merkle_fold_receipt(
                vectors_fp32_bytes=extracted["vectors_fp32.bin"],
                skill_entries_by_path=extracted_skills,
                joins_obsolescence_and_formulas_sha256=sub.get("joins_obsolescence_and_formulas_sha256"),
            )

            def _jcs_h(obj: object) -> str:
                return hashlib.sha256(
                    json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")
                ).hexdigest()

            leaf_ont_act = _jcs_h(
                {
                    "families_ontology_sha256": hashlib.sha256(extracted["families_ontology.json"]).hexdigest(),
                    "lexical_synonym_graph_sha256": hashlib.sha256(extracted["lexical_synonym_graph.json"]).hexdigest(),
                    "oem_tuples_and_edges_sha256": str(sub.get("oem_tuples_and_edges_sha256", "")),
                }
            )
            leaf_pol_act = _jcs_h(
                {
                    "bound_vertical_packs_sha256": str(sub.get("bound_vertical_packs_sha256", "")),
                    "lowered_safety_drg_asts_sha256": str(sub.get("lowered_safety_drg_asts_sha256", "")),
                    "pt_envelopes_and_corrosion_sha256": str(sub.get("pt_envelopes_and_corrosion_sha256", "")),
                    "ratified_safety_overlays_sha256": str(sub.get("ratified_safety_overlays_sha256", "")),
                }
            )
            leaf_wf_act = _jcs_h(
                {
                    "c11_leaf_skills_sha256": str(sub.get("c11_leaf_skills_sha256", "")),
                    "skills_fold_workflow_sha256": verify_fold_receipt.folded_leaf_workflow_sha256,
                }
            )
            leaf_pref_act = _jcs_h(
                {
                    "band_b_policies_and_preferences_sha256": str(sub.get("band_b_policies_and_preferences_sha256", "")),
                    "market_lenses_and_stationery_sha256": str(sub.get("market_lenses_and_stationery_sha256", "")),
                    "runtime_policies_sha256": hashlib.sha256(extracted["runtime_policies.json"]).hexdigest(),
                }
            )
            leaf_cruc_act = _jcs_h(
                {
                    "canary_receipt_sha256_or_e0_sentinel": str(sub.get("canary_receipt_sha256_or_e0_sentinel", "")),
                    "evaluation_split_manifest_sha256": hashlib.sha256(extracted["evaluation_split_manifest.json"]).hexdigest(),
                    "linker_report_sha256": str(sub.get("linker_report_sha256", "")),
                }
            )
        else:
            verify_fold_receipt = compute_skills_merkle_fold_receipt(
                vectors_fp32_bytes=extracted["vectors_fp32.bin"],
                skill_entries_by_path=extracted_skills,
            )
            leaf_ont_act = hashlib.sha256(extracted["families_ontology.json"]).hexdigest()
            leaf_pol_act = hashlib.sha256(extracted["runtime_policies.json"]).hexdigest()
            leaf_wf_act = verify_fold_receipt.folded_leaf_workflow_sha256
            leaf_pref_act = hashlib.sha256(extracted["lexical_synonym_graph.json"]).hexdigest()
            leaf_cruc_act = hashlib.sha256(extracted["evaluation_split_manifest.json"]).hexdigest()

        full_check = verify_two_link_cartridge_mount(
            seal=seal_env,
            actual_leaf_ont_sha256=leaf_ont_act,
            actual_leaf_policy_sha256=leaf_pol_act,
            actual_leaf_workflow_sha256=leaf_wf_act,
            actual_leaf_pref_val_sha256=leaf_pref_act,
            actual_leaf_crucible_sha256=leaf_cruc_act,
            expected_environment_issuer_id=issuer,
            trusted_keyring_by_id=scoped_keyring,
            ed25519_verify_fn=verify_ed25519_raw,
            expected_tenant_id=str(eff_tid),
        )
        self._plane_mount_health_by_tenant[eff_tid] = full_check
        if full_check.health_state != CartridgeMountHealthState.MOUNT_VERIFIED_HEALTHY:
            raise PermissionError(f"POST_UNPACK_MERKLE_TAMPERED:{full_check.failure_code}")

        return extracted

    def mount_bundle_into_warm_ring(
        self,
        *,
        tenant_id: UUID,
        blob_uri: str,
        bundle_bytes: bytes,
        expected_bundle_sha256: str,
        open_quote_draft_refcount: int = 0,
        has_active_safety_recall: bool = False,
        expected_pg_merkle_root_sha256: str | None = None,
    ) -> MountedWarmBundleSlot:
        """Verifies `.tar.zst` Two-Link seal, mounts into `N = 3` warm ring, flips active pointer, and detaches idle elders."""
        extracted = dict(
            self.verify_and_extract_bundle(
                bundle_bytes=bundle_bytes,
                expected_bundle_sha256=expected_bundle_sha256,
                expected_tenant_id=tenant_id,
                tenant_id_for_health=tenant_id,
            )
        )
        sig_doc = json.loads(extracted["MANIFEST.sig.json"].decode("utf-8"))
        next_seq = max(self._max_activation_seq_by_tenant.get(tenant_id, 0) + 1, int(sig_doc["activation_seq"]))
        self._max_activation_seq_by_tenant[tenant_id] = next_seq

        seal_env = EpochPromotionSealEnvelope(
            tenant_id=str(sig_doc["tenant_id"]),
            cartridge_epoch_id=str(sig_doc["cartridge_epoch_id"]),
            activation_seq=int(sig_doc["activation_seq"]),
            environment_issuer_id=str(sig_doc["environment_issuer_id"]),
            notary_key_id=str(sig_doc["notary_key_id"]),
            leaf_ont_sha256=str(sig_doc["leaf_ont_sha256"]),
            leaf_policy_sha256=str(sig_doc["leaf_policy_sha256"]),
            leaf_workflow_sha256=str(sig_doc["leaf_workflow_sha256"]),
            leaf_pref_val_sha256=str(sig_doc["leaf_pref_val_sha256"]),
            leaf_crucible_sha256=str(sig_doc["leaf_crucible_sha256"]),
            merkle_root_sha256=str(sig_doc["merkle_root_sha256"]),
            ed25519_signature_hex=str(sig_doc["ed25519_signature_hex"]),
        )
        extracted_skills = tuple(
            sorted((k, v) for k, v in extracted.items() if k.startswith("skills/"))
        )
        mounted_fold = compute_skills_merkle_fold_receipt(
            vectors_fp32_bytes=extracted["vectors_fp32.bin"],
            skill_entries_by_path=extracted_skills,
        )
        mount_health = self.get_tenant_mount_health(tenant_id)
        authoritative_root = (
            expected_pg_merkle_root_sha256.strip().lower()
            if expected_pg_merkle_root_sha256 is not None
            else mount_health.recomputed_merkle_root_sha256
        )
        seal_receipt = verify_epoch_bundle_seal_receipt(
            receipt=EpochBundleSealVerificationReceipt(
                tenant_id_str=seal_env.tenant_id,
                cartridge_epoch_id=seal_env.cartridge_epoch_id,
                unified_merkle_root_sha256=seal_env.merkle_root_sha256,
                skills_manifest_sha256=mounted_fold.skills_manifest_sha256,
                skill_entry_count=mounted_fold.skill_entry_count,
                tenant_bound_verified=(seal_env.tenant_id.lower() == str(tenant_id).lower()),
                issuer_bound_verified=(seal_env.environment_issuer_id == self._expected_issuer_id),
            ),
            expected_tenant_id_str=str(tenant_id),
            expected_pg_merkle_root_sha256=authoritative_root,
        )
        slot = MountedWarmBundleSlot(
            cartridge_epoch_id=seal_env.cartridge_epoch_id,
            epoch_sha256=seal_env.merkle_root_sha256,
            activation_seq=next_seq,
            worm_bundle_blob_uri=blob_uri,
            worm_bundle_sha256=expected_bundle_sha256,
            seal_envelope=seal_env,
            extracted_entries=extracted,
            mount_verification=self.get_tenant_mount_health(tenant_id),
            has_active_safety_recall=has_active_safety_recall,
            open_quote_draft_refcount=open_quote_draft_refcount,
            partition_attached=True,
            seal_verification_receipt=seal_receipt,
        )
        tenant_ring = self._warm_slots_by_tenant.setdefault(tenant_id, {})
        tenant_ring[slot.cartridge_epoch_id] = slot
        self._active_epoch_by_tenant[tenant_id] = slot.cartridge_epoch_id
        self._evict_overflow_warm_slots(tenant_id)
        return slot

    def _evict_overflow_warm_slots(self, tenant_id: UUID) -> tuple[str, ...]:
        tenant_ring = self._warm_slots_by_tenant.get(tenant_id, {})
        descriptors = tuple(
            WarmEpochBankDescriptor(
                cartridge_epoch_id=s.cartridge_epoch_id,
                epoch_sha256=s.epoch_sha256,
                latest_activation_seq=s.activation_seq,
                has_active_safety_recall=s.has_active_safety_recall,
                open_quote_draft_refcount=s.open_quote_draft_refcount,
                partition_attached=s.partition_attached,
            )
            for s in tenant_ring.values()
        )
        evict_ids = select_evictable_warm_partitions(descriptors, ring_capacity=self._ring_capacity)
        for eid in evict_ids:
            tenant_ring[eid].partition_attached = False
        return evict_ids

    def rollback_to_warm_epoch(
        self,
        *,
        tenant_id: UUID,
        target_epoch_id: str,
        emergency_safety_brake: bool = False,
        lane2_distinct_cosigned: bool = False,
    ) -> tuple[RollbackGateVerdict, Decimal]:
        """Executes `< 50 ms` warm-ring pointer rollback with strictly increasing `activation_seq` (`Q-SS-31`)."""
        t0_ns = time.perf_counter_ns()
        tenant_ring = self._warm_slots_by_tenant.get(tenant_id, {})
        if target_epoch_id not in tenant_ring:
            raise KeyError(f"Unknown warm epoch '{target_epoch_id}'.")
        slot = tenant_ring[target_epoch_id]
        active_id = self._active_epoch_by_tenant.get(tenant_id)
        active_slot = tenant_ring.get(active_id) if active_id is not None else None
        cur_max = self._max_activation_seq_by_tenant.get(tenant_id, 0)
        verdict = evaluate_rollback_eligibility_and_lane(
            current_max_activation_seq=cur_max,
            target_bank=WarmEpochBankDescriptor(
                cartridge_epoch_id=slot.cartridge_epoch_id,
                epoch_sha256=slot.epoch_sha256,
                latest_activation_seq=slot.activation_seq,
                has_active_safety_recall=slot.has_active_safety_recall,
                open_quote_draft_refcount=slot.open_quote_draft_refcount,
                partition_attached=slot.partition_attached,
            ),
            emergency_safety_brake=emergency_safety_brake,
            current_epoch_had_safety_tightening=bool(active_slot and active_slot.had_safety_tightening),
            current_epoch_had_safety_widening=bool(active_slot and active_slot.had_safety_widening),
            lane2_distinct_cosigned=lane2_distinct_cosigned,
        )
        if verdict.allowed:
            slot.activation_seq = verdict.next_monotonic_activation_seq
            self._max_activation_seq_by_tenant[tenant_id] = verdict.next_monotonic_activation_seq
            self._active_epoch_by_tenant[tenant_id] = target_epoch_id
            self._evict_overflow_warm_slots(tenant_id)
        elapsed_ms = (Decimal(time.perf_counter_ns() - t0_ns) / Decimal(1_000_000)).quantize(
            Decimal("0.001"),
            rounding=ROUND_HALF_UP,
        )
        return (verdict, elapsed_ms)

    def mark_epoch_safety_recalled(self, tenant_id: UUID, epoch_id: str) -> None:
        slot = self._warm_slots_by_tenant.get(tenant_id, {}).get(epoch_id)
        if slot is not None:
            slot.has_active_safety_recall = True

    def mark_epoch_safety_mutation(
        self,
        tenant_id: UUID,
        epoch_id: str,
        *,
        had_safety_tightening: bool = False,
        had_safety_widening: bool = False,
    ) -> None:
        slot = self._warm_slots_by_tenant.get(tenant_id, {}).get(epoch_id)
        if slot is not None:
            slot.had_safety_tightening = slot.had_safety_tightening or had_safety_tightening
            slot.had_safety_widening = slot.had_safety_widening or had_safety_widening

    def hydrate_warm_ring_from_sealed_epochs(
        self,
        tenant_id: UUID,
        epoch_rows: Sequence[Mapping[str, object]],
    ) -> list[JsonObject]:
        """Hydrates the `N = 3` warm ring from PG16 `supply_cartridge_epochs` rows (`CLAIM-08`, `Cache-Erase Equivalence`)."""
        if not epoch_rows:
            return self.list_warm_ring_status(tenant_id)
        existing_ring = self._warm_slots_by_tenant.get(tenant_id, {})
        new_ring: dict[str, MountedWarmBundleSlot] = {}
        active_code: str | None = None
        max_seq = self._max_activation_seq_by_tenant.get(tenant_id, 0)
        for idx, row in enumerate(epoch_rows[: self._ring_capacity]):
            ep_code = str(row.get("cartridge_epoch_id") or row.get("epoch_code") or "").strip()
            if not ep_code:
                continue
            ep_sha = str(row.get("epoch_sha256") or row.get("merkle_root_sha256") or ("0" * 64)).strip().lower()
            act_seq = int(str(row.get("activation_seq") or row.get("epoch_seq") or max(1, len(epoch_rows) - idx)))
            is_act = bool(row.get("is_active", False))
            has_recall = bool(row.get("has_active_safety_recall", False))
            open_drafts = int(str(row.get("open_quote_draft_refcount") or 0))
            part_attached = bool(row.get("partition_attached", True))
            blob_uri = str(row.get("worm_bundle_blob_uri") or "")
            bundle_sha = str(row.get("worm_bundle_sha256") or ep_sha)
            prev_slot = existing_ring.get(ep_code)
            if prev_slot is not None:
                prev_slot.activation_seq = max(prev_slot.activation_seq, act_seq)
                prev_slot.has_active_safety_recall = prev_slot.has_active_safety_recall or has_recall
                prev_slot.open_quote_draft_refcount = open_drafts
                prev_slot.partition_attached = part_attached
                if blob_uri:
                    prev_slot.worm_bundle_blob_uri = blob_uri
                new_ring[ep_code] = prev_slot
                max_seq = max(max_seq, prev_slot.activation_seq)
            else:
                z64 = "0" * 64
                seal_env = EpochPromotionSealEnvelope(
                    tenant_id=str(tenant_id),
                    cartridge_epoch_id=ep_code,
                    activation_seq=act_seq,
                    environment_issuer_id=self._expected_issuer_id,
                    notary_key_id=str(row.get("notary_key_id") or next(iter(self._keyring), "notary-ed25519-k1-active")),
                    leaf_ont_sha256=str(row.get("leaf_ont_sha256") or z64),
                    leaf_policy_sha256=str(row.get("leaf_policy_sha256") or z64),
                    leaf_workflow_sha256=str(row.get("leaf_workflow_sha256") or z64),
                    leaf_pref_val_sha256=str(row.get("leaf_pref_val_sha256") or z64),
                    leaf_crucible_sha256=str(row.get("leaf_crucible_sha256") or z64),
                    merkle_root_sha256=ep_sha,
                    ed25519_signature_hex=str(row.get("notary_ed25519_sig_hex") or ""),
                )
                new_ring[ep_code] = MountedWarmBundleSlot(
                    cartridge_epoch_id=ep_code,
                    epoch_sha256=ep_sha,
                    activation_seq=act_seq,
                    worm_bundle_blob_uri=blob_uri,
                    worm_bundle_sha256=bundle_sha,
                    seal_envelope=seal_env,
                    extracted_entries={},
                    mount_verification=self.get_tenant_mount_health(tenant_id),
                    has_active_safety_recall=has_recall,
                    had_safety_tightening=bool(row.get("had_safety_tightening", False)),
                    had_safety_widening=bool(row.get("had_safety_widening", False)),
                    open_quote_draft_refcount=open_drafts,
                    partition_attached=part_attached,
                )
                max_seq = max(max_seq, act_seq)
            if is_act and active_code is None:
                active_code = ep_code
        if new_ring:
            self._warm_slots_by_tenant[tenant_id] = new_ring
            self._max_activation_seq_by_tenant[tenant_id] = max_seq
            if active_code is not None:
                self._active_epoch_by_tenant[tenant_id] = active_code
            else:
                self._active_epoch_by_tenant.pop(tenant_id, None)
        return self.list_warm_ring_status(tenant_id)

    def list_warm_ring_status(self, tenant_id: UUID) -> list[JsonObject]:
        active_id = self._active_epoch_by_tenant.get(tenant_id)
        slots = sorted(
            self._warm_slots_by_tenant.get(tenant_id, {}).values(),
            key=lambda s: -s.activation_seq,
        )
        return [
            {
                "cartridge_epoch_id": s.cartridge_epoch_id,
                "epoch_sha256": s.epoch_sha256,
                "activation_seq": s.activation_seq,
                "is_active": s.cartridge_epoch_id == active_id,
                "partition_attached": s.partition_attached,
                "has_active_safety_recall": s.has_active_safety_recall,
                "had_safety_tightening": s.had_safety_tightening,
                "had_safety_widening": s.had_safety_widening,
                "open_quote_draft_refcount": s.open_quote_draft_refcount,
                "worm_bundle_blob_uri": s.worm_bundle_blob_uri,
            }
            for s in slots
        ]

    def clear_warm_ring_for_cache_erase_equivalence(self, tenant_id: UUID | None = None) -> None:
        """Clears warm-ring RAM state for Cache-Erase Equivalence (`INV-EP-01`); remount from WORM restores parity."""
        if tenant_id is None:
            self._warm_slots_by_tenant.clear()
            self._active_epoch_by_tenant.clear()
            return
        self._warm_slots_by_tenant.pop(tenant_id, None)
        self._active_epoch_by_tenant.pop(tenant_id, None)

    def get_active_retriever_for_tenant(
        self,
        tenant_id: UUID,
        *,
        lenses_by_code: Mapping[str, MarketChannelLensSpec] | None = None,
    ) -> CatalogRetrievalPort | None:
        active_id = self._active_epoch_by_tenant.get(tenant_id)
        if active_id is None:
            return None
        slot = self._warm_slots_by_tenant.get(tenant_id, {}).get(active_id)
        if slot is None:
            return None
        # A slot rebuilt from database rows carries the epoch's identity but not the bundle's
        # files, so there is nothing here to search. The caller then has no local retriever.
        if "families_ontology.json" not in slot.extracted_entries:
            return None
        return LocalMmapBundleRetrievalAdapter(
            extracted_entries=slot.extracted_entries,
            lenses_by_code=lenses_by_code,
            bound_tenant_id=tenant_id,
            bound_cartridge_epoch_sha=slot.epoch_sha256,
        )


_TOKEN_RE = re.compile(r"[a-z0-9]+")


def _toks(text: str) -> list[str]:
    return [t for t in _TOKEN_RE.findall(text.lower()) if len(t) >= 2]


class LocalMmapBundleRetrievalAdapter(CatalogRetrievalPort):
    """`< 10 ms` zero-DB `mmap` + `4`-facet integer-scaled RRF retriever (`Q-SS-35` & `Q-DS-09` isolation)."""

    def __init__(
        self,
        *,
        extracted_entries: Mapping[str, bytes],
        lenses_by_code: Mapping[str, MarketChannelLensSpec] | None = None,
        bound_tenant_id: UUID | None = None,
        bound_cartridge_epoch_sha: str | None = None,
    ) -> None:
        ont_doc = json.loads(extracted_entries["families_ontology.json"].decode("utf-8"))
        self._lenses = dict(lenses_by_code or {})
        self._families = list(ont_doc.get("families") or ())
        self._edges = list(ont_doc.get("directed_edges") or ())

        # Bind (tenant_id, cartridge_epoch_sha) from explicit kwargs or sealed MANIFEST.sig.json (`Q-DS-09`).
        sig_raw = extracted_entries.get("MANIFEST.sig.json")
        sig_doc: JsonObject = json.loads(sig_raw.decode("utf-8")) if sig_raw else {}
        if bound_tenant_id is not None:
            self._bound_tenant_id: UUID | None = bound_tenant_id
        elif sig_doc.get("tenant_id"):
            self._bound_tenant_id = UUID(str(sig_doc["tenant_id"]))
        else:
            self._bound_tenant_id = None

        if bound_cartridge_epoch_sha is not None:
            self._bound_cartridge_epoch_sha: str | None = bound_cartridge_epoch_sha.strip().lower()
        elif sig_doc.get("merkle_root_sha256"):
            self._bound_cartridge_epoch_sha = str(sig_doc["merkle_root_sha256"]).strip().lower()
        else:
            self._bound_cartridge_epoch_sha = None

        # Build 4 structured facet cards per family (`Q-SS-35 § 2.1`)
        self._facet_cards: list[tuple[str, RetrievalCardFacetKind, list[str]]] = []
        for fam in self._families:
            fid = str(fam["family_id"]).upper()
            title = str(fam.get("display_title", ""))
            kws = " ".join(str(x) for x in (fam.get("keywords_for_routing") or ()))
            apps = " ".join(str(x) for x in (fam.get("application_descriptions") or ()))
            max_t = str(fam.get("max_family_temp_c") or "")
            max_p = str(fam.get("max_family_pressure_bar") or "")
            peers = " ".join(str(x) for x in (fam.get("coupled_peer_join_rules") or ()))
            slots_txt = " ".join(
                f"{s.get('label_in_offer_block', '')} "
                + " ".join(str(o.get("display_specification", "")) for o in (s.get("options") or ()))
                for s in (fam.get("host_slots") or ())
            )
            self._facet_cards.append((fid, RetrievalCardFacetKind.FACET_1_IDENTITY_AND_ALIASES, _toks(f"{fid} {title} {kws}")))
            self._facet_cards.append((fid, RetrievalCardFacetKind.FACET_2_APPLICATION_AND_SERVICE, _toks(f"{apps} {kws}")))
            self._facet_cards.append((fid, RetrievalCardFacetKind.FACET_3_OPERATING_ENVELOPE_SUMMARY, _toks(f"{max_t} {max_p} {slots_txt}")))
            self._facet_cards.append((fid, RetrievalCardFacetKind.FACET_4_COUPLED_SYSTEM_TOPOLOGY, _toks(f"{fid} {peers}")))

        # Write vectors_fp32.bin to anonymous OS mmap buffer (`fileno=-1`, zero disk temp-file I/O)
        raw_vec_bytes = extracted_entries.get("vectors_fp32.bin", b"")
        n_fams = max(1, len(self._families))
        self._has_dense_vectors = len(raw_vec_bytes) >= (n_fams * 4)
        buf_bytes = raw_vec_bytes if raw_vec_bytes else b"\x00" * (EMBEDDING_DIMENSION_1536 * 4)
        self._mmap = mmap.mmap(-1, len(buf_bytes))
        self._mmap.write(buf_bytes)
        self._mmap.seek(0)
        total_f32 = len(raw_vec_bytes) // 4
        self._vec_dim = (total_f32 // n_fams) if self._has_dense_vectors else EMBEDDING_DIMENSION_1536

    def close(self) -> None:
        self._mmap.close()

    def _enforce_tenant_and_epoch_binding(
        self,
        *,
        tenant_id: UUID,
        cartridge_epoch_sha: str,
    ) -> None:
        if self._bound_tenant_id is not None and tenant_id != self._bound_tenant_id:
            raise TenantEpochIsolationError(
                f"TENANT_EPOCH_ISOLATION_VIOLATION: requested tenant '{tenant_id}' != bound '{self._bound_tenant_id}'."
            )
        norm_epoch = cartridge_epoch_sha.strip().lower()
        if self._bound_cartridge_epoch_sha is not None and norm_epoch != self._bound_cartridge_epoch_sha:
            raise TenantEpochIsolationError(
                f"TENANT_EPOCH_ISOLATION_VIOLATION: requested epoch '{norm_epoch}' != bound '{self._bound_cartridge_epoch_sha}'."
            )

    def _score_mmap_ranked_families(
        self,
        *,
        tenant_id: UUID,
        cartridge_epoch_sha: str,
        query_text: str,
        dense_query_vector: Sequence[Decimal] | None = None,
        market_channel_code: str | None = None,
        top_k: int = 5,
    ) -> Sequence[RankedFamilyCandidate]:
        self._enforce_tenant_and_epoch_binding(
            tenant_id=tenant_id,
            cartridge_epoch_sha=cartridge_epoch_sha,
        )
        q_tokens = _toks(query_text)
        q_counts = Counter(q_tokens)

        allowed_fams: frozenset[str] | None = None
        if market_channel_code and market_channel_code in self._lenses:
            lens = self._lenses[market_channel_code]
            allowed_fams = frozenset(
                str(f["family_id"]).upper()
                for f in self._families
                if is_family_visible_under_market_lens(str(f["family_id"]), lens)
            )

        # Lexical scoring per facet card (pure exact integer scoring)
        lex_scored: list[tuple[int, int]] = []
        seed_fams: set[str] = set()
        for idx, (fid, _fkind, doc_toks) in enumerate(self._facet_cards):
            overlap = sum(q_counts[t] for t in set(doc_toks) if t in q_counts)
            if fid.lower() in q_counts:
                overlap += 5
            if overlap > 0:
                seed_fams.add(fid)
            lex_scored.append((idx, overlap))

        ordered_lex = sorted(lex_scored, key=lambda kv: (-kv[1], kv[0]))
        lex_rank_by_idx = {
            idx: rank for rank, (idx, sc) in enumerate(ordered_lex, start=1) if sc > 0
        }

        # Graph walk boost across coupled/synonym edges
        graph_mass: dict[str, int] = {f: 2 for f in seed_fams}
        for e in self._edges:
            s_id = str(e.get("source_node_id", "")).upper()
            t_id = str(e.get("target_node_id", "")).upper()
            if s_id in seed_fams and t_id not in graph_mass:
                graph_mass[t_id] = 1
        ordered_graph = sorted(graph_mass.items(), key=lambda kv: (-kv[1], kv[0]))
        graph_rank_by_fam = {fid: rk for rk, (fid, _) in enumerate(ordered_graph, start=1)}

        # Optional dense cosine via mmap IEEE-754 wire buffer decoded to exact Decimal (`1536d`)
        dense_available = (
            self._has_dense_vectors
            and dense_query_vector is not None
            and len(dense_query_vector) > 0
        )
        dense_rank_by_fam: dict[str, int] = {}
        if dense_available and dense_query_vector is not None:
            qd = [v if isinstance(v, Decimal) else Decimal(str(v)) for v in dense_query_vector[: self._vec_dim]]
            qsq = sum(v * v for v in qd)
            qnorm = qsq.sqrt() if qsq > Decimal(0) else Decimal(1)
            decoded_vecs = unpack_fp32_le_wire_to_decimals(self._mmap[:], dimension=self._vec_dim)
            fam_cos: list[tuple[str, Decimal]] = []
            for f_i, fam in enumerate(self._families):
                fid = str(fam["family_id"]).upper()
                if f_i >= len(decoded_vecs):
                    continue
                seg = decoded_vecs[f_i][: len(qd)]
                if not seg:
                    continue
                dot = sum(a * b for a, b in zip(qd, seg))
                fam_cos.append((fid, dot / qnorm))
            fam_cos.sort(key=lambda kv: (-kv[1], kv[0]))
            dense_rank_by_fam = {fid: rk for rk, (fid, sc) in enumerate(fam_cos, start=1) if sc > Decimal(0)}

        hits: list[FacetChannelHit] = []
        for idx, (fid, fkind, _dtoks) in enumerate(self._facet_cards):
            hits.append(
                FacetChannelHit(
                    family_code=fid,
                    facet_kind=fkind,
                    dense_rank=dense_rank_by_fam.get(fid),
                    lexical_rank=lex_rank_by_idx.get(idx),
                    graph_rank=graph_rank_by_fam.get(fid),
                )
            )

        return fuse_family_grouped_rrf(
            tuple(hits),
            dense_channel_available=dense_available,
            allowed_family_codes=allowed_fams,
            top_k=top_k,
        )

    async def retrieve_candidates(
        self,
        query: CatalogRetrievalQuery,
    ) -> CatalogRetrievalResult:
        """Async `CatalogRetrievalPort` implementation over verified `.tar.zst` `mmap` bundle (`Q-DS-09`)."""
        t0 = time.perf_counter()
        self._enforce_tenant_and_epoch_binding(
            tenant_id=query.tenant_id,
            cartridge_epoch_sha=query.cartridge_epoch_sha,
        )
        ranked = tuple(
            self._score_mmap_ranked_families(
                tenant_id=query.tenant_id,
                cartridge_epoch_sha=query.cartridge_epoch_sha,
                query_text=query.query_text,
                dense_query_vector=query.dense_query_vector,
                market_channel_code=query.market_channel_code,
                top_k=query.top_k,
            )
        )
        prefix_by_fam = {
            str(f["family_id"]).upper(): str(f.get("prefix_token") or "") or None
            for f in self._families
        }
        max_rrf_int = 16_393
        candidates = tuple(
            RankedCatalogCandidate(
                family_code=c.family_code,
                model_prefix=prefix_by_fam.get(c.family_code.upper()),
                fused_score_scaled_int=c.fused_score_scaled_int,
                rrf_score_bps=min(10_000, max(0, (c.fused_score_scaled_int * 10_000) // max_rrf_int)),
                best_dense_rank=c.best_dense_rank,
                best_lexical_rank=c.best_lexical_rank,
                best_graph_rank=c.best_graph_rank,
                winning_facet=c.winning_facet,
                matched_alias_scope=AliasMatchScope.GLOBAL_CARTRIDGE,
                matched_alias_id=None,
            )
            for c in ranked
        )
        rrf_profile = (
            ranked[0].retrieval_mode
            if ranked
            else (
                HybridRetrievalMode.FULL_THREE_CHANNEL_4000_3500_2500
                if (self._has_dense_vectors and query.dense_query_vector)
                else HybridRetrievalMode.OFFLINE_LEXICAL_GRAPH_5500_4500
            )
        )
        elapsed_ms = max(0, int((time.perf_counter() - t0) * 1000))
        return CatalogRetrievalResult(
            candidates=candidates,
            execution_mode=RetrievalExecutionMode.MMAP_WORM_BUNDLE_REPLAY,
            rrf_profile=rrf_profile,
            elapsed_ms=elapsed_ms,
            fallback_reason=None,
        )

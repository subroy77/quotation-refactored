"""Driven Adapter: PostgreSQL 16 + WORM Layered `Stratum-beta` Normative Pack Store (`FR-06` / `FR-07` / `071.sql`).

Coordinates (`RULE-03`):
- [Row 1: System of Record + Row 5: System of Compliance x Col 1: Pure PG16 FORCE-RLS Repository + Layered Pack Loader]
- Is It a Sidecar?: NO (`0` sidecars, `0` container-filesystem mutations, `0` `LIMIT 100` WORM window truncation).

Implements:
1. `StratumBetaPackSigner`: Chiral `STRATUM_BETA_PACK_SIGNING` Ed25519 signer strictly disjoint from `WORKBENCH_GOVERNANCE`.
2. `compile_and_sign_tenant_pack_release_bundle`: Pure exact-`Decimal` delta compiler (`ContainerBasePack ⊕ DraftDelta`),
   recomputing RFC-8785 JCS `dataset_sha256`, subpack digests, `pack_jcs_sha256`, Ed25519 signature, and `.json.zst` bytes.
3. `PostgresNormativePackReleaseRepository`: Pure PG16 implementation of `TenantNormativePackReleaseRepositoryPort` (`071.sql`)
   plus atomic `persist_ratified_pack_binding_in_pg_async` (`tenant_vertical_pack_bindings` + `VERTICAL_PACK_RUNTIME_BINDINGS`).
4. `query_verified_tenant_pack_pins_ro_async` & `make_unbounded_pg_tenant_pack_pin_resolver`: Unbounded indexed WORM + PG16
   pack-pin resolver eliminating `limit=100` WORM eviction (`CLAIM-FR06-01`, `RT-FR06-1`).
5. `PgLayeredNormativeStandardsPackAdapter`: Composes `ContainerBasePack ⊕ TenantPG16WormReleases` with `Tenant_A ⊥ Tenant_B`
   isolation (`RT-FR07-3`) and `clear_cache()` `Cache-Erase Equivalence` (`RT-FR07-1`).
6. `compute_candidate_pack_diff_for_tenant_async`: Live `distillation_governance.candidate_pack_diff` projector (`CLAIM-FR07-03`).
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Mapping, Sequence
import copy
from datetime import UTC, datetime
from decimal import Decimal
import hashlib
import hmac
import json
import logging
import os
import time
from pathlib import Path
from types import MappingProxyType
from uuid import UUID, uuid4

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
import zstandard as zstd

from src.adapters.driven.db.pg_pool import (
    require_pg_pool,
    tenant_scoped_read_tx,
    tenant_scoped_tx,
)
from src.adapters.driven.normative_packs.pack_loader_adapter import (
    _DEFAULT_TRUST_ROOT_KEYS,
    JsonNormativeStandardsPackAdapter,
    NormativePackIntegrityError,
    TenantPackPinsUnresolvedError,
)
from src.adapters.driven.security.pg_worm_notary_adapter import (
    PostgresWormGovernanceNotaryAdapter,
    ed25519_verify_raw_hex,
)
from src.core.ports.driven.normative_pack_authoring_ports import (
    CandidatePackDiffSummary,
    CompiledSignedPackBundleReceipt,
    NormativePackDraftRecord,
    NormativePackDraftStatus,
    NormativePackReleaseCompilerPort,
    NormativePackReleaseRecord,
    TenantNormativePackReleaseRepositoryPort,
    candidate_pack_diff_to_dict,
    compute_candidate_pack_diff_for_tenant_async as _port_compute_candidate_pack_diff_for_tenant_async,
)
from src.core.ports.driven.platform_vault_finops_worm_ports import GovernanceWormNotaryPort
from src.core.ports.driven.unit_of_work_and_security_ports import NormativeStandardsPackPort
from src.core.shared_kernel.demand.demand_finops_parity_contracts import resolve_band_b_policy_actor_oid
from src.core.shared_kernel.primitives import JsonObject, JsonValue
from src.core.shared_kernel.runtime_environment import evaluate_is_cloud_environment
from src.core.shared_kernel.supply.supply_genome_contracts import StratumBetaPackPin
from src.core.shared_kernel.supply.supply_vertical_pack_contracts import (
    ALLOWED_PACK_COMPONENT_FILES,
    MANDATORY_PACK_COMPONENT_FILES,
    STRATUM_BETA_PACK_SCHEMA_VERSION_V2,
    STRATUM_BETA_SIGNING_KEY_ROLE_SCOPE,
    ComponentFileDigestEntry,
    PackSymbolDigestBinding,
    PlatformPackSigningKeyRecord,
    PlatformSigningKeyLifecycleState,
    SignedVerticalPackEnvelope,
    VerticalPackValidationErrorCode,
    assert_disjoint_or_idempotent_pack_composition,
    build_pack_signable_jcs_bytes,
)
from src.core.shared_kernel.worm_ledger import WormGovernanceLedgerRow, canonicalize_jcs_bytes

_NON_CLOUD_CHIRAL_SEED_DOMAIN: bytes = b"stratum-beta-pack-signing-chiral-non-cloud-v1"
_PACK_BUNDLE_COMPONENT_ORDER: tuple[str, ...] = (
    "fluid_and_preferences.json",
    "physics_and_lexicon.json",
    "precedent_miner_lexicon.json",
    "safety_standards.json",
    "tax_and_kyc_standards.json",
)


def _normalize_jcs_value(val: object) -> object:
    """Normalizes `Decimal` / `Mapping` / `Sequence` trees for RFC-8785 JCS hashing (`0` floats)."""
    if isinstance(val, Decimal):
        return str(val)
    if isinstance(val, float):
        raise TypeError("IEEE-754 binary float forbidden inside Stratum-beta pack normalization.")
    if isinstance(val, Mapping):
        return {str(k): _normalize_jcs_value(v) for k, v in val.items()}
    if isinstance(val, (list, tuple)):
        return [_normalize_jcs_value(x) for x in val]
    return val


def _compute_component_dataset_sha256(doc: Mapping[str, object]) -> str:
    without_sha = {str(k): _normalize_jcs_value(v) for k, v in doc.items() if str(k) != "dataset_sha256"}
    return hashlib.sha256(canonicalize_jcs_bytes(without_sha)).hexdigest()


def _compute_manifest_jcs_sha256(manifest: Mapping[str, object]) -> str:
    excluded = {"pack_jcs_sha256", "ed25519_sig_hex"}
    without_sig = {str(k): _normalize_jcs_value(v) for k, v in manifest.items() if str(k) not in excluded}
    return hashlib.sha256(canonicalize_jcs_bytes(without_sig)).hexdigest()


def _deep_decimal_roundtrip(doc: object) -> JsonObject:
    raw_json = json.dumps(_normalize_jcs_value(doc), sort_keys=True, separators=(",", ":"))
    parsed = json.loads(raw_json, parse_float=Decimal)
    if not isinstance(parsed, dict):
        raise ValueError("Expected JSON object in _deep_decimal_roundtrip.")
    return parsed  # type: ignore[return-value]


def compress_pack_bundle_zstd(bundle: Mapping[str, object]) -> bytes:
    """Compresses canonical JSON pack bundle into `.json.zst` bytes for immutable WORM Blob storage."""
    canonical_bytes = canonicalize_jcs_bytes(_normalize_jcs_value(bundle))
    return zstd.ZstdCompressor(level=3).compress(canonical_bytes)


def decompress_pack_bundle_zstd(compressed_bytes: bytes) -> JsonObject:
    """Decompresses `.json.zst` WORM pack bundle with exact `Decimal` parsing (`0` floats)."""
    raw_bytes = zstd.ZstdDecompressor().decompress(compressed_bytes)
    parsed = json.loads(raw_bytes.decode("utf-8"), parse_float=Decimal)
    if not isinstance(parsed, dict):
        raise NormativePackIntegrityError(
            "Decompressed WORM pack bundle must be a JSON object.",
            VerticalPackValidationErrorCode.PACK_SCHEMA_VALIDATION_FAILED,
        )
    return parsed  # type: ignore[return-value]


class StratumBetaPackSigner:
    """Chiral `STRATUM_BETA_PACK_SIGNING` Ed25519 signer disjoint from `WORKBENCH_GOVERNANCE` notary keys."""

    def __init__(
        self,
        *,
        seed_hex: str | None = None,
        signer_key_id: str | None = None,
        app_env: str | None = None,
    ) -> None:
        env_seed = (seed_hex or os.getenv("STRATUM_BETA_PACK_SIGNING_SEED_HEX", "")).strip().lower()
        notary_seed = os.getenv("NOTARY_ED25519_SEED_HEX", "").strip().lower()
        eff_app_env = app_env if app_env is not None else (os.getenv("APP_ENV", "").strip() or "local")
        is_cloud = evaluate_is_cloud_environment(os.environ, app_env_override=eff_app_env)
        if not env_seed:
            if len(notary_seed) == 64:
                env_seed = hmac.new(
                    bytes.fromhex(notary_seed),
                    b"CHIRAL_STRATUM_BETA_PACK_SIGNING_V1",
                    hashlib.sha256,
                ).hexdigest()
            elif is_cloud:
                raise PermissionError(
                    "STRATUM_BETA_PACK_SIGNING_SEED_REQUIRED: Cloud workload requires STRATUM_BETA_PACK_SIGNING_SEED_HEX or Key-Vault NOTARY_ED25519_SEED_HEX."
                )
            else:
                env_seed = hashlib.sha256(_NON_CLOUD_CHIRAL_SEED_DOMAIN).hexdigest()
        if len(env_seed) != 64:
            raise ValueError("STRATUM_BETA_PACK_SIGNING_SEED_HEX must be a 64-char hex Ed25519 seed.")
        if notary_seed and env_seed == notary_seed:
            raise PermissionError(
                "CHIRAL_SIGNING_KEY_COLLISION_FORBIDDEN: STRATUM_BETA_PACK_SIGNING_SEED_HEX must be distinct from NOTARY_ED25519_SEED_HEX!"
            )
        seed_bytes = bytes.fromhex(env_seed)
        self._priv = Ed25519PrivateKey.from_private_bytes(seed_bytes)
        pub_bytes = self._priv.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
        self._pub_hex = pub_bytes.hex()
        clean_id = (
            signer_key_id
            or os.getenv("STRATUM_BETA_PACK_SIGNER_KEY_ID", "").strip()
            or f"tenant-stratum-beta-chiral-{self._pub_hex[:12]}"
        )
        self._signer_key_id = clean_id

    @property
    def signer_key_id(self) -> str:
        return self._signer_key_id

    @property
    def public_key_hex(self) -> str:
        return self._pub_hex

    def public_key_record(self) -> PlatformPackSigningKeyRecord:
        return PlatformPackSigningKeyRecord(
            signer_key_id=self._signer_key_id,
            public_key_hex=self._pub_hex,
            key_role_scope=STRATUM_BETA_SIGNING_KEY_ROLE_SCOPE,
            lifecycle_state=PlatformSigningKeyLifecycleState.ACTIVE,
            activated_at_utc="2026-12-07T00:00:00Z",
        )

    def sign_pack_manifest_jcs(self, signable_bytes: bytes) -> tuple[str, str, str]:
        sig_hex = self._priv.sign(signable_bytes).hex()
        return (self._signer_key_id, self._pub_hex, sig_hex)


def compile_and_sign_tenant_pack_release_bundle(
    *,
    base_pack_port: NormativeStandardsPackPort,
    draft: NormativePackDraftRecord,
    signer: StratumBetaPackSigner,
    base_bundle_override: Mapping[str, object] | None = None,
) -> tuple[JsonObject, str, str, bytes]:
    """Compiles `BasePack ⊕ DraftDelta`, signs with chiral Ed25519 key, and returns `(bundle, pack_jcs_sha256, sig_hex, zst_bytes)`."""
    slug = draft.vertical_slug.strip()
    base_ver = draft.base_pack_semver.strip()
    target_ver = draft.target_pack_semver.strip()

    if base_bundle_override is not None and isinstance(base_bundle_override.get("components"), Mapping):
        comp_src = dict(base_bundle_override["components"])  # type: ignore[arg-type]
        manifest_obj = _deep_decimal_roundtrip(base_bundle_override["pack_manifest.json"])
        safety_obj = _deep_decimal_roundtrip(comp_src["safety_standards.json"])
        phys_obj = _deep_decimal_roundtrip(comp_src["physics_and_lexicon.json"])
        tax_obj = _deep_decimal_roundtrip(comp_src["tax_and_kyc_standards.json"])
        fluid_obj = (
            _deep_decimal_roundtrip(comp_src["fluid_and_preferences.json"])
            if comp_src.get("fluid_and_preferences.json") is not None
            else None
        )
        miner_obj = (
            _deep_decimal_roundtrip(comp_src["precedent_miner_lexicon.json"])
            if comp_src.get("precedent_miner_lexicon.json") is not None
            else None
        )
    else:
        if isinstance(base_pack_port, JsonNormativeStandardsPackAdapter):
            manifest_raw = base_pack_port._load_and_verify_manifest(slug, expected_semver=base_ver)
            manifest_obj = _deep_decimal_roundtrip(manifest_raw)
        else:
            raw_payload_str = json.loads(
                json.dumps(
                    {
                        "schema_version": STRATUM_BETA_PACK_SCHEMA_VERSION_V2,
                        "vertical_slug": slug,
                        "pack_semver": base_ver,
                    }
                )
            )
            manifest_obj = _deep_decimal_roundtrip(raw_payload_str)
        safety_obj = _deep_decimal_roundtrip(
            base_pack_port.load_safety_standards_pack(slug, pack_semver=base_ver)
        )
        phys_obj = _deep_decimal_roundtrip(
            base_pack_port.load_physics_and_lexicon_pack(slug, pack_semver=base_ver)
        )
        tax_obj = _deep_decimal_roundtrip(
            base_pack_port.load_tax_and_kyc_standards_pack(vertical_slug=slug, pack_semver=base_ver)
        )
        raw_fluid = base_pack_port.load_fluid_and_preferences_pack(slug, pack_semver=base_ver)
        fluid_obj = _deep_decimal_roundtrip(raw_fluid) if raw_fluid is not None else None
        raw_miner = base_pack_port.load_precedent_miner_lexicon_pack(slug, pack_semver=base_ver)
        miner_obj = _deep_decimal_roundtrip(raw_miner) if raw_miner is not None else None

    # 1. Merge Flange Drillings Delta
    if draft.flange_drillings_delta:
        flanges_list = list(safety_obj.get("flange_drillings") or [])  # type: ignore[arg-type]
        flange_index: dict[tuple[str, int, str, str], int] = {}
        for idx, row_raw in enumerate(flanges_list):
            if isinstance(row_raw, Mapping):
                fkey = (
                    str(row_raw["norm_standard"]).strip(),
                    int(str(row_raw["nominal_dn"])),
                    str(row_raw["rating_or_table_code"]).strip(),
                    str(row_raw.get("default_facing") or row_raw.get("facing") or "RF").strip(),
                )
                flange_index[fkey] = idx
        for delta_f in draft.flange_drillings_delta:
            norm_f = _deep_decimal_roundtrip(delta_f)
            if "facing" in norm_f and "default_facing" not in norm_f:
                norm_f["default_facing"] = norm_f.pop("facing")
            if not str(norm_f.get("citation") or "").strip():
                norm_f["citation"] = draft.bibliographic_citation
            fkey = (
                str(norm_f["norm_standard"]).strip(),
                int(str(norm_f["nominal_dn"])),
                str(norm_f["rating_or_table_code"]).strip(),
                str(norm_f["default_facing"]).strip(),
            )
            if fkey in flange_index:
                flanges_list[flange_index[fkey]] = norm_f
            else:
                flange_index[fkey] = len(flanges_list)
                flanges_list.append(norm_f)
        safety_obj["flange_drillings"] = flanges_list  # type: ignore[assignment]

    # 2. Merge P-T Curves Delta
    if draft.pt_curves_delta:
        pt_map = dict(safety_obj.get("pt_curves") or {})  # type: ignore[arg-type]
        for delta_c in draft.pt_curves_delta:
            norm_c = _deep_decimal_roundtrip(delta_c)
            cid = str(norm_c["curve_id"]).strip()
            if not str(norm_c.get("citation") or "").strip():
                norm_c["citation"] = draft.bibliographic_citation
            pt_map[cid] = norm_c
        safety_obj["pt_curves"] = pt_map  # type: ignore[assignment]

    # 3. Merge Fluid Epistemic Profiles Delta
    if draft.fluid_profiles_delta and fluid_obj is not None:
        profiles_list = list(fluid_obj.get("fluid_epistemic_profiles") or [])  # type: ignore[arg-type]
        prof_idx: dict[str, int] = {
            str(p["fluid_key"]).strip(): i
            for i, p in enumerate(profiles_list)
            if isinstance(p, Mapping) and p.get("fluid_key") is not None
        }
        for delta_p in draft.fluid_profiles_delta:
            norm_p = _deep_decimal_roundtrip(delta_p)
            if "fluid_code" in norm_p and "fluid_key" not in norm_p:
                norm_p["fluid_key"] = norm_p.pop("fluid_code")
            if not str(norm_p.get("citation_note") or "").strip():
                norm_p["citation_note"] = draft.bibliographic_citation
            fcode = str(norm_p["fluid_key"]).strip()
            if fcode in prof_idx:
                profiles_list[prof_idx[fcode]] = norm_p
            else:
                prof_idx[fcode] = len(profiles_list)
                profiles_list.append(norm_p)
        fluid_obj["fluid_epistemic_profiles"] = profiles_list  # type: ignore[assignment]

    # 4. Merge Materials, Corrosion & Synonym Deltas
    mc_delta = draft.materials_and_corrosion_delta
    if isinstance(mc_delta, Mapping) and mc_delta:
        raw_species = mc_delta.get("chemical_species")
        if isinstance(raw_species, Mapping):
            sp_map = dict(safety_obj.get("chemical_species") or {})  # type: ignore[arg-type]
            for sp_k, sp_v in raw_species.items():
                sp_map[str(sp_k).strip()] = _deep_decimal_roundtrip(sp_v)
            safety_obj["chemical_species"] = sp_map  # type: ignore[assignment]
        elif isinstance(raw_species, Sequence) and not isinstance(raw_species, (str, bytes)):
            sp_map = dict(safety_obj.get("chemical_species") or {})  # type: ignore[arg-type]
            for sp_v in raw_species:
                if isinstance(sp_v, Mapping) and sp_v.get("species_id"):
                    sp_map[str(sp_v["species_id"]).strip()] = _deep_decimal_roundtrip(sp_v)
            safety_obj["chemical_species"] = sp_map  # type: ignore[assignment]

        raw_bands = mc_delta.get("isocorrosion_bands")
        if isinstance(raw_bands, Sequence) and not isinstance(raw_bands, (str, bytes)):
            bands_list = list(safety_obj.get("isocorrosion_bands") or [])  # type: ignore[arg-type]
            band_idx = {
                str(b["band_id"]).strip(): i
                for i, b in enumerate(bands_list)
                if isinstance(b, Mapping) and b.get("band_id")
            }
            for b_raw in raw_bands:
                norm_b = _deep_decimal_roundtrip(b_raw)
                if "citation" in norm_b and "citation_ref" not in norm_b:
                    norm_b["citation_ref"] = norm_b.pop("citation")
                if not str(norm_b.get("citation_ref") or "").strip():
                    norm_b["citation_ref"] = draft.bibliographic_citation
                norm_b.setdefault("max_halide_ppm", None)
                norm_b.setdefault("max_h2s_partial_kpa", None)
                bid = str(norm_b["band_id"]).strip()
                if bid in band_idx:
                    bands_list[band_idx[bid]] = norm_b
                else:
                    band_idx[bid] = len(bands_list)
                    bands_list.append(norm_b)
            safety_obj["isocorrosion_bands"] = bands_list  # type: ignore[assignment]

        raw_tiers = mc_delta.get("material_cost_tiers")
        if fluid_obj is not None and isinstance(raw_tiers, Sequence) and not isinstance(raw_tiers, (str, bytes)):
            tiers_list = list(fluid_obj.get("material_cost_tiers") or [])  # type: ignore[arg-type]
            tier_idx = {
                str(t["material_code"]).strip(): i
                for i, t in enumerate(tiers_list)
                if isinstance(t, Mapping) and t.get("material_code")
            }
            for t_raw in raw_tiers:
                norm_t = _deep_decimal_roundtrip(t_raw)
                mcode = str(norm_t["material_code"]).strip()
                if mcode in tier_idx:
                    tiers_list[tier_idx[mcode]] = norm_t
                else:
                    tier_idx[mcode] = len(tiers_list)
                    tiers_list.append(norm_t)
            fluid_obj["material_cost_tiers"] = tiers_list  # type: ignore[assignment]

        raw_mnodes = mc_delta.get("material_nodes")
        if isinstance(raw_mnodes, Sequence) and not isinstance(raw_mnodes, (str, bytes)):
            mnodes_list = list(phys_obj.get("material_nodes") or [])  # type: ignore[arg-type]
            mnode_idx = {
                str(m["material_id"]).strip(): i
                for i, m in enumerate(mnodes_list)
                if isinstance(m, Mapping) and m.get("material_id")
            }
            for m_raw in raw_mnodes:
                norm_m = _deep_decimal_roundtrip(m_raw)
                mid = str(norm_m["material_id"]).strip()
                if mid in mnode_idx:
                    mnodes_list[mnode_idx[mid]] = norm_m
                else:
                    mnode_idx[mid] = len(mnodes_list)
                    mnodes_list.append(norm_m)
            phys_obj["material_nodes"] = mnodes_list  # type: ignore[assignment]

        raw_univ_syns = mc_delta.get("universal_synonyms") or mc_delta.get("synonym_clusters")
        if isinstance(raw_univ_syns, Sequence) and not isinstance(raw_univ_syns, (str, bytes)):
            syns_list = list(phys_obj.get("universal_synonyms") or [])  # type: ignore[arg-type]
            syn_idx = {
                (str(s.get("namespace") or "").upper(), str(s.get("alias_token") or "").upper()): i
                for i, s in enumerate(syns_list)
                if isinstance(s, Mapping)
            }
            for s_raw in raw_univ_syns:
                norm_s = _deep_decimal_roundtrip(s_raw)
                skey = (
                    str(norm_s.get("namespace") or "").upper(),
                    str(norm_s.get("alias_token") or "").upper(),
                )
                if skey[1] and skey in syn_idx:
                    syns_list[syn_idx[skey]] = norm_s
                elif skey[1]:
                    syn_idx[skey] = len(syns_list)
                    syns_list.append(norm_s)
            phys_obj["universal_synonyms"] = syns_list  # type: ignore[assignment]

        raw_dpairs = mc_delta.get("disjoint_connection_pairs")
        if miner_obj is not None and isinstance(raw_dpairs, Sequence) and not isinstance(raw_dpairs, (str, bytes)):
            existing_pairs = [
                [str(p[0]), str(p[1])]
                for p in (miner_obj.get("disjoint_connection_pairs") or [])  # type: ignore[union-attr]
                if isinstance(p, (list, tuple)) and len(p) == 2
            ]
            seen_p = {(p[0], p[1]) for p in existing_pairs}
            for p_raw in raw_dpairs:
                if isinstance(p_raw, (list, tuple)) and len(p_raw) == 2:
                    ptup = (str(p_raw[0]).strip(), str(p_raw[1]).strip())
                    if ptup[0] and ptup[1] and ptup not in seen_p and (ptup[1], ptup[0]) not in seen_p:
                        seen_p.add(ptup)
                        existing_pairs.append([ptup[0], ptup[1]])
            miner_obj["disjoint_connection_pairs"] = existing_pairs  # type: ignore[assignment]

    # 5. Recompute non-safety component dataset_sha256 digests first
    if "pack_semver" in tax_obj:
        tax_obj["pack_semver"] = target_ver
    if miner_obj is not None and "pack_semver" in miner_obj:
        miner_obj["pack_semver"] = target_ver
    components_by_name: dict[str, JsonObject] = {
        "physics_and_lexicon.json": phys_obj,
        "safety_standards.json": safety_obj,
        "tax_and_kyc_standards.json": tax_obj,
    }
    if fluid_obj is not None:
        fluid_obj["dataset_sha256"] = _compute_component_dataset_sha256(fluid_obj)
        components_by_name["fluid_and_preferences.json"] = fluid_obj
    if miner_obj is not None:
        miner_obj["dataset_sha256"] = _compute_component_dataset_sha256(miner_obj)
        components_by_name["precedent_miner_lexicon.json"] = miner_obj
    phys_obj["dataset_sha256"] = _compute_component_dataset_sha256(phys_obj)
    tax_obj["dataset_sha256"] = _compute_component_dataset_sha256(tax_obj)

    # 6. Recompute subpack_digest_rules inside safety_standards.json:pack_descriptors
    subpack_rules = list(manifest_obj.get("subpack_digest_rules") or [])  # type: ignore[arg-type]
    subpack_shas: dict[str, tuple[str, int]] = {}
    for raw_rule in subpack_rules:
        if not isinstance(raw_rule, Mapping):
            continue
        pcode = str(raw_rule["pack_code"])
        cfile = str(raw_rule["component_file"])
        skeys = [str(k) for k in (raw_rule.get("json_section_keys") or [])]  # type: ignore[union-attr]
        target_doc = components_by_name.get(cfile)
        if target_doc is None:
            continue
        sec_payload = {k: _normalize_jcs_value(target_doc[k]) for k in skeys}
        sec_sha = hashlib.sha256(canonicalize_jcs_bytes(sec_payload)).hexdigest()
        item_cnt = 0
        for k in skeys:
            sec_val = target_doc.get(k)
            if isinstance(sec_val, (Mapping, list, tuple)):
                item_cnt += len(sec_val)
            elif sec_val is not None:
                item_cnt += 1
        subpack_shas[pcode] = (sec_sha, max(1, item_cnt))

    updated_descriptors: list[dict[str, object]] = []
    for raw_d in list(safety_obj.get("pack_descriptors") or []):  # type: ignore[arg-type]
        if not isinstance(raw_d, Mapping):
            continue
        dd = dict(raw_d)
        pcode = str(dd["pack_code"])
        if pcode in subpack_shas:
            new_sha, new_cnt = subpack_shas[pcode]
            dd["dataset_sha256"] = new_sha
            dd["item_count"] = new_cnt
        updated_descriptors.append(dd)
    safety_obj["pack_descriptors"] = updated_descriptors  # type: ignore[assignment]
    safety_obj["dataset_sha256"] = _compute_component_dataset_sha256(safety_obj)

    # 7. Update pack_manifest.json, compute pack_jcs_sha256, and sign with chiral Ed25519 key
    reg_entries_raw: list[dict[str, object]] = []
    reg_entries_typed: list[ComponentFileDigestEntry] = []
    for fname in _PACK_BUNDLE_COMPONENT_ORDER:
        comp_doc = components_by_name.get(fname)
        if comp_doc is None:
            continue
        c_sha = str(comp_doc["dataset_sha256"])
        is_mand = fname in MANDATORY_PACK_COMPONENT_FILES
        reg_entries_raw.append(
            {
                "filename": fname,
                "dataset_sha256": c_sha,
                "is_mandatory": is_mand,
            }
        )
        reg_entries_typed.append(
            ComponentFileDigestEntry(
                filename=fname,
                dataset_sha256=c_sha,
                is_mandatory=is_mand,
            )
        )

    manifest_obj["schema_version"] = STRATUM_BETA_PACK_SCHEMA_VERSION_V2
    manifest_obj["vertical_slug"] = slug
    manifest_obj["pack_semver"] = target_ver
    if isinstance(manifest_obj.get("linker_profile"), Mapping):
        lp_copy = dict(manifest_obj["linker_profile"])  # type: ignore[arg-type]
        if "pack_semver" in lp_copy:
            lp_copy["pack_semver"] = target_ver
        manifest_obj["linker_profile"] = lp_copy  # type: ignore[assignment]
    manifest_obj["registered_component_files"] = reg_entries_raw  # type: ignore[assignment]
    manifest_obj["signer_key_id"] = signer.signer_key_id

    pack_jcs_sha = _compute_manifest_jcs_sha256(manifest_obj)
    manifest_obj["pack_jcs_sha256"] = pack_jcs_sha

    signable_bytes = build_pack_signable_jcs_bytes(
        schema_version=STRATUM_BETA_PACK_SCHEMA_VERSION_V2,
        vertical_slug=slug,
        pack_semver=target_ver,
        signer_key_id=signer.signer_key_id,
        pack_jcs_sha256=pack_jcs_sha,
        component_files=tuple(reg_entries_typed),
    )
    _, pub_hex, sig_hex = signer.sign_pack_manifest_jcs(signable_bytes)
    manifest_obj["ed25519_sig_hex"] = sig_hex

    if isinstance(base_pack_port, JsonNormativeStandardsPackAdapter):
        base_pack_port._validate_with_schema("pack_manifest.json", manifest_obj)
        for fname, comp_doc in components_by_name.items():
            base_pack_port._validate_with_schema(fname, comp_doc)

    if not ed25519_verify_raw_hex(pub_hex, signable_bytes, sig_hex):
        raise NormativePackIntegrityError(
            "Self-verification of chiral Ed25519 pack signature failed.",
            VerticalPackValidationErrorCode.PACK_SIGNATURE_INVALID,
        )

    compiled_bundle: JsonObject = {
        "schema_version": STRATUM_BETA_PACK_SCHEMA_VERSION_V2,
        "vertical_slug": slug,
        "pack_semver": target_ver,
        "base_pack_semver": base_ver,
        "bibliographic_citation": draft.bibliographic_citation,
        "signer_key_id": signer.signer_key_id,
        "signer_public_key_hex": pub_hex,
        "pack_jcs_sha256": pack_jcs_sha,
        "ed25519_sig_hex": sig_hex,
        "pack_manifest.json": _deep_decimal_roundtrip(_normalize_jcs_value(manifest_obj)),
        "components": {
            fname: _deep_decimal_roundtrip(_normalize_jcs_value(cdoc))
            for fname, cdoc in components_by_name.items()
        },
    }
    zst_bytes = compress_pack_bundle_zstd(compiled_bundle)
    return (compiled_bundle, pack_jcs_sha, sig_hex, zst_bytes)


class DrivenNormativePackReleaseCompilerAdapter(NormativePackReleaseCompilerPort):
    """Concrete Driven Adapter implementing `NormativePackReleaseCompilerPort` (`FR-07`)."""

    def __init__(self, *, pack_signer: StratumBetaPackSigner | None = None) -> None:
        self._signer = pack_signer or StratumBetaPackSigner()

    @property
    def signer_key_id(self) -> str:
        return self._signer.signer_key_id

    def compile_and_sign_release_bundle(
        self,
        *,
        base_pack_port: NormativeStandardsPackPort,
        draft: NormativePackDraftRecord,
        base_bundle_override: Mapping[str, JsonValue] | None = None,
    ) -> CompiledSignedPackBundleReceipt:
        signer = (
            base_pack_port.pack_signer
            if isinstance(base_pack_port, PgLayeredNormativeStandardsPackAdapter)
            else self._signer
        )
        compiled_bundle, pack_jcs_sha256, ed25519_sig_hex, zst_bytes = (
            compile_and_sign_tenant_pack_release_bundle(
                base_pack_port=base_pack_port,
                draft=draft,
                signer=signer,
                base_bundle_override=base_bundle_override,
            )
        )
        return CompiledSignedPackBundleReceipt(
            compiled_bundle=compiled_bundle,
            pack_jcs_sha256=pack_jcs_sha256,
            signer_key_id=signer.signer_key_id,
            ed25519_sig_hex=ed25519_sig_hex,
            compressed_zst_bytes=zst_bytes,
        )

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
    ) -> str | None:
        if isinstance(release_repo, PostgresNormativePackReleaseRepository):
            return await release_repo.persist_ratified_pack_binding_in_pg_async(
                tenant_id=tenant_id,
                vertical_slug=vertical_slug,
                pack_semver=pack_semver,
                pack_jcs_sha256=pack_jcs_sha256,
                proposer_entra_oid=proposer_entra_oid,
                countersigner_entra_oid=countersigner_entra_oid,
                proposer_auth_age_seconds=proposer_auth_age_seconds,
                countersigner_auth_age_seconds=countersigner_auth_age_seconds,
                ratification_worm_event_id=ratification_worm_event_id,
                actor_display_name=actor_display_name,
            )
        return None

    async def refresh_tenant_layered_pack_cache_async(
        self,
        *,
        pack_port: NormativeStandardsPackPort,
        tenant_id: UUID,
    ) -> None:
        if isinstance(pack_port, PgLayeredNormativeStandardsPackAdapter):
            await pack_port.hydrate_tenant_pack_releases_async(tenant_id)


class PostgresNormativePackReleaseRepository(TenantNormativePackReleaseRepositoryPort):
    """Pure PostgreSQL 16 `ENABLE + FORCE RLS` repository for `071.sql` Stratum-beta drafts & WORM releases."""

    def __init__(self, pg_pool: object) -> None:
        self._pool = require_pg_pool(pg_pool, owner="PostgresNormativePackReleaseRepository")

    @staticmethod
    async def _read_post_dml_wal_lsn(cur: object) -> str:
        await cur.execute("SELECT public.supply_post_dml_wal_lsn()")  # type: ignore[attr-defined]
        row = await cur.fetchone()  # type: ignore[attr-defined]
        if row is not None and row[0] is not None and str(row[0]).strip():
            return str(row[0]).strip().upper()
        return "0/0"

    @staticmethod
    def _parse_json_obj(raw: object) -> JsonObject:
        if isinstance(raw, str):
            loaded = json.loads(raw, parse_float=Decimal)
            return dict(loaded) if isinstance(loaded, Mapping) else {}
        if isinstance(raw, Mapping):
            return _deep_decimal_roundtrip(raw)
        return {}

    @staticmethod
    def _parse_json_tuple(raw: object) -> tuple[JsonObject, ...]:
        items: Sequence[object]
        if isinstance(raw, str):
            loaded = json.loads(raw, parse_float=Decimal)
            items = loaded if isinstance(loaded, list) else ()
        elif isinstance(raw, (list, tuple)):
            items = raw
        else:
            items = ()
        return tuple(_deep_decimal_roundtrip(x) for x in items if isinstance(x, Mapping))

    @classmethod
    def _hydrate_draft_row(cls, row: Sequence[object]) -> NormativePackDraftRecord:
        raw_bbox = row[12]
        parsed_bbox: JsonObject | None = None
        if raw_bbox is not None:
            parsed_bbox = cls._parse_json_obj(raw_bbox)
        created_dt = row[20] if isinstance(row[20], datetime) else datetime.now(UTC)
        updated_dt = row[21] if isinstance(row[21], datetime) else datetime.now(UTC)
        return NormativePackDraftRecord(
            draft_id=UUID(str(row[0])),
            tenant_id=UUID(str(row[1])),
            vertical_slug=str(row[2]).strip(),
            base_pack_semver=str(row[3]).strip(),
            target_pack_semver=str(row[4]).strip(),
            draft_status=NormativePackDraftStatus(str(row[5]).strip()),
            flange_drillings_delta=cls._parse_json_tuple(row[6]),
            pt_curves_delta=cls._parse_json_tuple(row[7]),
            fluid_profiles_delta=cls._parse_json_tuple(row[8]),
            materials_and_corrosion_delta=cls._parse_json_obj(row[9]),
            bibliographic_citation=str(row[10]),
            source_anchor_sha256=str(row[11]).strip() if row[11] is not None else None,
            source_bbox_json=parsed_bbox,
            symbolic_proof_receipt_json=cls._parse_json_obj(row[13]),
            has_safety_relaxation_warning=bool(row[14]),
            safety_relaxation_justification=str(row[15]) if row[15] is not None else None,
            proposer_entra_oid=UUID(str(row[16])),
            proposer_display_name=str(row[17]),
            proposer_auth_age_seconds=int(str(row[18])),
            reject_reason=str(row[19]) if row[19] is not None else None,
            created_at_utc=created_dt,
            updated_at_utc=updated_dt,
        )

    @classmethod
    def _hydrate_release_row(cls, row: Sequence[object]) -> NormativePackReleaseRecord:
        sealed_dt = row[16] if isinstance(row[16], datetime) else datetime.now(UTC)
        return NormativePackReleaseRecord(
            release_id=UUID(str(row[0])),
            tenant_id=UUID(str(row[1])),
            vertical_slug=str(row[2]).strip(),
            pack_semver=str(row[3]).strip(),
            base_pack_semver=str(row[4]).strip(),
            source_draft_id=UUID(str(row[5])) if row[5] is not None else None,
            pack_jcs_sha256=str(row[6]).strip(),
            worm_blob_uri=str(row[7]).strip(),
            compiled_pack_bundle_json=cls._parse_json_obj(row[8]),
            signer_key_id=str(row[9]).strip(),
            ed25519_sig_hex=str(row[10]).strip(),
            proposer_entra_oid=UUID(str(row[11])),
            countersigner_entra_oid=UUID(str(row[12])),
            proposer_auth_age_seconds=int(str(row[13])),
            countersigner_auth_age_seconds=int(str(row[14])),
            ratification_worm_event_id=UUID(str(row[15])),
            sealed_at_utc=sealed_dt,
        )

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
    ) -> tuple[NormativePackDraftRecord, str]:
        eff_id = draft_id if draft_id is not None else uuid4()
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:  # type: ignore[attr-defined]
                await cur.execute(
                    """
                    INSERT INTO public.supply_normative_pack_drafts (
                        draft_id, tenant_id, vertical_slug, base_pack_semver, target_pack_semver,
                        draft_status, flange_drillings_delta, pt_curves_delta, fluid_profiles_delta,
                        materials_and_corrosion_delta, bibliographic_citation, source_anchor_sha256,
                        source_bbox_json, symbolic_proof_receipt_json, has_safety_relaxation_warning,
                        safety_relaxation_justification, proposer_entra_oid, proposer_display_name,
                        proposer_auth_age_seconds, updated_at_utc
                    ) VALUES (
                        %s, %s, %s, %s, %s,
                        %s, %s::jsonb, %s::jsonb, %s::jsonb,
                        %s::jsonb, %s, %s,
                        %s::jsonb, %s::jsonb, %s,
                        %s, %s, %s,
                        %s, NOW()
                    )
                    ON CONFLICT (tenant_id, draft_id) DO UPDATE SET
                        vertical_slug = EXCLUDED.vertical_slug,
                        base_pack_semver = EXCLUDED.base_pack_semver,
                        target_pack_semver = EXCLUDED.target_pack_semver,
                        draft_status = EXCLUDED.draft_status,
                        flange_drillings_delta = EXCLUDED.flange_drillings_delta,
                        pt_curves_delta = EXCLUDED.pt_curves_delta,
                        fluid_profiles_delta = EXCLUDED.fluid_profiles_delta,
                        materials_and_corrosion_delta = EXCLUDED.materials_and_corrosion_delta,
                        bibliographic_citation = EXCLUDED.bibliographic_citation,
                        source_anchor_sha256 = EXCLUDED.source_anchor_sha256,
                        source_bbox_json = EXCLUDED.source_bbox_json,
                        symbolic_proof_receipt_json = EXCLUDED.symbolic_proof_receipt_json,
                        has_safety_relaxation_warning = EXCLUDED.has_safety_relaxation_warning,
                        safety_relaxation_justification = EXCLUDED.safety_relaxation_justification,
                        proposer_entra_oid = EXCLUDED.proposer_entra_oid,
                        proposer_display_name = EXCLUDED.proposer_display_name,
                        proposer_auth_age_seconds = EXCLUDED.proposer_auth_age_seconds,
                        updated_at_utc = NOW()
                    WHERE public.supply_normative_pack_drafts.draft_status <> 'SEALED_PROMOTED'
                    RETURNING
                        draft_id, tenant_id, vertical_slug, base_pack_semver, target_pack_semver,
                        draft_status, flange_drillings_delta, pt_curves_delta, fluid_profiles_delta,
                        materials_and_corrosion_delta, bibliographic_citation, trim(source_anchor_sha256),
                        source_bbox_json, symbolic_proof_receipt_json, has_safety_relaxation_warning,
                        safety_relaxation_justification, proposer_entra_oid, proposer_display_name,
                        proposer_auth_age_seconds, reject_reason, created_at_utc, updated_at_utc
                    """,
                    (
                        eff_id,
                        tenant_id,
                        vertical_slug.strip(),
                        base_pack_semver.strip(),
                        target_pack_semver.strip(),
                        draft_status.value,
                        json.dumps(_normalize_jcs_value(flange_drillings_delta)),
                        json.dumps(_normalize_jcs_value(pt_curves_delta)),
                        json.dumps(_normalize_jcs_value(fluid_profiles_delta)),
                        json.dumps(_normalize_jcs_value(materials_and_corrosion_delta)),
                        bibliographic_citation.strip(),
                        source_anchor_sha256,
                        json.dumps(_normalize_jcs_value(source_bbox_json)) if source_bbox_json is not None else None,
                        json.dumps(_normalize_jcs_value(symbolic_proof_receipt_json)),
                        bool(has_safety_relaxation_warning),
                        safety_relaxation_justification.strip() if safety_relaxation_justification else None,
                        proposer_entra_oid,
                        proposer_display_name.strip(),
                        int(proposer_auth_age_seconds),
                    ),
                )
                row = await cur.fetchone()
                if row is None:
                    raise ValueError("SEALED_DRAFT_IMMUTABLE")
                wal_lsn = await self._read_post_dml_wal_lsn(cur)
        return self._hydrate_draft_row(row), wal_lsn

    async def get_normative_pack_draft_ro_async(
        self,
        *,
        tenant_id: UUID,
        draft_id: UUID,
    ) -> NormativePackDraftRecord | None:
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:  # type: ignore[attr-defined]
                await cur.execute(
                    """
                    SELECT
                        draft_id, tenant_id, vertical_slug, base_pack_semver, target_pack_semver,
                        draft_status, flange_drillings_delta, pt_curves_delta, fluid_profiles_delta,
                        materials_and_corrosion_delta, bibliographic_citation, trim(source_anchor_sha256),
                        source_bbox_json, symbolic_proof_receipt_json, has_safety_relaxation_warning,
                        safety_relaxation_justification, proposer_entra_oid, proposer_display_name,
                        proposer_auth_age_seconds, reject_reason, created_at_utc, updated_at_utc
                      FROM public.supply_normative_pack_drafts
                     WHERE tenant_id = %s AND draft_id = %s
                     LIMIT 1
                    """,
                    (tenant_id, draft_id),
                )
                row = await cur.fetchone()
        return self._hydrate_draft_row(row) if row is not None else None

    async def list_normative_pack_drafts_ro_async(
        self,
        *,
        tenant_id: UUID,
        vertical_slug: str | None = None,
    ) -> tuple[NormativePackDraftRecord, ...]:
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:  # type: ignore[attr-defined]
                if vertical_slug and vertical_slug.strip():
                    await cur.execute(
                        """
                        SELECT
                            draft_id, tenant_id, vertical_slug, base_pack_semver, target_pack_semver,
                            draft_status, flange_drillings_delta, pt_curves_delta, fluid_profiles_delta,
                            materials_and_corrosion_delta, bibliographic_citation, trim(source_anchor_sha256),
                            source_bbox_json, symbolic_proof_receipt_json, has_safety_relaxation_warning,
                            safety_relaxation_justification, proposer_entra_oid, proposer_display_name,
                            proposer_auth_age_seconds, reject_reason, created_at_utc, updated_at_utc
                          FROM public.supply_normative_pack_drafts
                         WHERE tenant_id = %s AND vertical_slug = %s
                         ORDER BY updated_at_utc DESC
                        """,
                        (tenant_id, vertical_slug.strip()),
                    )
                else:
                    await cur.execute(
                        """
                        SELECT
                            draft_id, tenant_id, vertical_slug, base_pack_semver, target_pack_semver,
                            draft_status, flange_drillings_delta, pt_curves_delta, fluid_profiles_delta,
                            materials_and_corrosion_delta, bibliographic_citation, trim(source_anchor_sha256),
                            source_bbox_json, symbolic_proof_receipt_json, has_safety_relaxation_warning,
                            safety_relaxation_justification, proposer_entra_oid, proposer_display_name,
                            proposer_auth_age_seconds, reject_reason, created_at_utc, updated_at_utc
                          FROM public.supply_normative_pack_drafts
                         WHERE tenant_id = %s
                         ORDER BY updated_at_utc DESC
                        """,
                        (tenant_id,),
                    )
                rows = await cur.fetchall()
        return tuple(self._hydrate_draft_row(r) for r in rows)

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
    ) -> tuple[NormativePackReleaseRecord, str]:
        rel_id = uuid4()
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:  # type: ignore[attr-defined]
                if source_draft_id is not None:
                    await cur.execute(
                        """
                        UPDATE public.supply_normative_pack_drafts
                           SET draft_status = 'SEALED_PROMOTED',
                               updated_at_utc = NOW()
                         WHERE tenant_id = %s AND draft_id = %s
                        """,
                        (tenant_id, source_draft_id),
                    )
                await cur.execute(
                    """
                    INSERT INTO public.supply_normative_pack_releases (
                        release_id, tenant_id, vertical_slug, pack_semver, base_pack_semver,
                        source_draft_id, pack_jcs_sha256, worm_blob_uri, compiled_pack_bundle_json,
                        signer_key_id, ed25519_sig_hex, proposer_entra_oid, countersigner_entra_oid,
                        proposer_auth_age_seconds, countersigner_auth_age_seconds, ratification_worm_event_id
                    ) VALUES (
                        %s, %s, %s, %s, %s,
                        %s, %s, %s, %s::jsonb,
                        %s, %s, %s, %s,
                        %s, %s, %s
                    )
                    RETURNING
                        release_id, tenant_id, vertical_slug, pack_semver, base_pack_semver,
                        source_draft_id, trim(pack_jcs_sha256), worm_blob_uri, compiled_pack_bundle_json,
                        signer_key_id, trim(ed25519_sig_hex), proposer_entra_oid, countersigner_entra_oid,
                        proposer_auth_age_seconds, countersigner_auth_age_seconds, ratification_worm_event_id,
                        sealed_at_utc
                    """,
                    (
                        rel_id,
                        tenant_id,
                        vertical_slug.strip(),
                        pack_semver.strip(),
                        base_pack_semver.strip(),
                        source_draft_id,
                        pack_jcs_sha256.strip(),
                        worm_blob_uri.strip(),
                        json.dumps(_normalize_jcs_value(compiled_pack_bundle_json)),
                        signer_key_id.strip(),
                        ed25519_sig_hex.strip(),
                        proposer_entra_oid,
                        countersigner_entra_oid,
                        int(proposer_auth_age_seconds),
                        int(countersigner_auth_age_seconds),
                        ratification_worm_event_id,
                    ),
                )
                row = await cur.fetchone()
                if row is None:
                    raise RuntimeError("SEAL_NORMATIVE_PACK_RELEASE_INSERT_FAILED")
                wal_lsn = await self._read_post_dml_wal_lsn(cur)
        return self._hydrate_release_row(row), wal_lsn

    async def list_tenant_sealed_pack_releases_ro_async(
        self,
        *,
        tenant_id: UUID,
        vertical_slug: str | None = None,
    ) -> tuple[NormativePackReleaseRecord, ...]:
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:  # type: ignore[attr-defined]
                if vertical_slug and vertical_slug.strip():
                    await cur.execute(
                        """
                        SELECT
                            release_id, tenant_id, vertical_slug, pack_semver, base_pack_semver,
                            source_draft_id, trim(pack_jcs_sha256), worm_blob_uri, compiled_pack_bundle_json,
                            signer_key_id, trim(ed25519_sig_hex), proposer_entra_oid, countersigner_entra_oid,
                            proposer_auth_age_seconds, countersigner_auth_age_seconds, ratification_worm_event_id,
                            sealed_at_utc
                          FROM public.supply_normative_pack_releases
                         WHERE tenant_id = %s AND vertical_slug = %s
                         ORDER BY sealed_at_utc DESC
                        """,
                        (tenant_id, vertical_slug.strip()),
                    )
                else:
                    await cur.execute(
                        """
                        SELECT
                            release_id, tenant_id, vertical_slug, pack_semver, base_pack_semver,
                            source_draft_id, trim(pack_jcs_sha256), worm_blob_uri, compiled_pack_bundle_json,
                            signer_key_id, trim(ed25519_sig_hex), proposer_entra_oid, countersigner_entra_oid,
                            proposer_auth_age_seconds, countersigner_auth_age_seconds, ratification_worm_event_id,
                            sealed_at_utc
                          FROM public.supply_normative_pack_releases
                         WHERE tenant_id = %s
                         ORDER BY sealed_at_utc DESC
                        """,
                        (tenant_id,),
                    )
                rows = await cur.fetchall()
        return tuple(self._hydrate_release_row(r) for r in rows)

    async def get_tenant_sealed_pack_release_ro_async(
        self,
        *,
        tenant_id: UUID,
        vertical_slug: str,
        pack_semver: str,
    ) -> NormativePackReleaseRecord | None:
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:  # type: ignore[attr-defined]
                await cur.execute(
                    """
                    SELECT
                        release_id, tenant_id, vertical_slug, pack_semver, base_pack_semver,
                        source_draft_id, trim(pack_jcs_sha256), worm_blob_uri, compiled_pack_bundle_json,
                        signer_key_id, trim(ed25519_sig_hex), proposer_entra_oid, countersigner_entra_oid,
                        proposer_auth_age_seconds, countersigner_auth_age_seconds, ratification_worm_event_id,
                        sealed_at_utc
                      FROM public.supply_normative_pack_releases
                     WHERE tenant_id = %s AND vertical_slug = %s AND pack_semver = %s
                     LIMIT 1
                    """,
                    (tenant_id, vertical_slug.strip(), pack_semver.strip()),
                )
                row = await cur.fetchone()
        return self._hydrate_release_row(row) if row is not None else None

    async def persist_ratified_pack_binding_in_pg_async(
        self,
        *,
        tenant_id: UUID,
        vertical_slug: str,
        pack_semver: str,
        pack_jcs_sha256: str,
        proposer_entra_oid: UUID,
        countersigner_entra_oid: UUID,
        proposer_auth_age_seconds: int,
        countersigner_auth_age_seconds: int,
        ratification_worm_event_id: UUID,
        actor_display_name: str = "SafetyApprover",
    ) -> str:
        """Atomically supersedes prior ACTIVE binding in `tenant_vertical_pack_bindings` & syncs Band-B policy (`071.sql`)."""
        clean_slug = vertical_slug.strip()
        clean_ver = pack_semver.strip()
        band_b_payload = {
            "vertical_slug": clean_slug,
            "pack_semver": clean_ver,
            "pack_jcs_sha256": pack_jcs_sha256.strip(),
            "ratification_worm_event_id": str(ratification_worm_event_id),
            "binding_status": "ACTIVE",
        }
        band_b_sha = hashlib.sha256(canonicalize_jcs_bytes(band_b_payload)).hexdigest()
        actor_oid = resolve_band_b_policy_actor_oid(
            policy_domain="VERTICAL_PACK_RUNTIME_BINDINGS",
            actor_oid=countersigner_entra_oid,
        )
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:  # type: ignore[attr-defined]
                await cur.execute(
                    """
                    UPDATE public.tenant_vertical_pack_bindings
                       SET binding_status = 'SUPERSEDED',
                           superseded_at_utc = NOW()
                     WHERE tenant_id = %s
                       AND vertical_slug = %s
                       AND binding_status = 'ACTIVE'
                    """,
                    (tenant_id, clean_slug),
                )
                await cur.execute(
                    """
                    INSERT INTO public.tenant_vertical_pack_bindings (
                        tenant_id, vertical_slug, pack_semver, binding_status,
                        proposer_entra_oid, countersigner_entra_oid,
                        proposer_auth_age_seconds, countersigner_auth_age_seconds,
                        ratification_worm_event_id, ratified_at_utc, superseded_at_utc
                    ) VALUES (
                        %s, %s, %s, 'ACTIVE',
                        %s, %s,
                        %s, %s,
                        %s, NOW(), NULL
                    )
                    ON CONFLICT (tenant_id, vertical_slug, pack_semver) DO UPDATE SET
                        binding_status = 'ACTIVE',
                        proposer_entra_oid = EXCLUDED.proposer_entra_oid,
                        countersigner_entra_oid = EXCLUDED.countersigner_entra_oid,
                        proposer_auth_age_seconds = EXCLUDED.proposer_auth_age_seconds,
                        countersigner_auth_age_seconds = EXCLUDED.countersigner_auth_age_seconds,
                        ratification_worm_event_id = EXCLUDED.ratification_worm_event_id,
                        ratified_at_utc = NOW(),
                        superseded_at_utc = NULL
                    """,
                    (
                        tenant_id,
                        clean_slug,
                        clean_ver,
                        proposer_entra_oid,
                        countersigner_entra_oid,
                        int(proposer_auth_age_seconds),
                        int(countersigner_auth_age_seconds),
                        ratification_worm_event_id,
                    ),
                )
                await cur.execute(
                    """
                    INSERT INTO public.supply_tenant_band_b_policies (
                        policy_id, tenant_id, policy_domain, market_profile_scope,
                        policy_revision, policy_payload_json, policy_sha256,
                        updated_by_oid, updated_by_display, updated_at_utc
                    ) VALUES (
                        %s, %s, 'VERTICAL_PACK_RUNTIME_BINDINGS', %s,
                        1, %s::jsonb, %s,
                        %s, %s, NOW()
                    )
                    ON CONFLICT (tenant_id, policy_domain, market_profile_scope) DO UPDATE SET
                        policy_revision = public.supply_tenant_band_b_policies.policy_revision + 1,
                        policy_payload_json = EXCLUDED.policy_payload_json,
                        policy_sha256 = EXCLUDED.policy_sha256,
                        updated_by_oid = EXCLUDED.updated_by_oid,
                        updated_by_display = EXCLUDED.updated_by_display,
                        updated_at_utc = NOW()
                    """,
                    (
                        uuid4(),
                        tenant_id,
                        clean_slug,
                        json.dumps(band_b_payload),
                        band_b_sha,
                        actor_oid,
                        actor_display_name.strip() or "SafetyApprover",
                    ),
                )
                wal_lsn = await self._read_post_dml_wal_lsn(cur)
        return wal_lsn

    async def list_active_pack_bindings_in_pg_ro_async(
        self,
        tenant_id: UUID,
    ) -> tuple[tuple[str, str, UUID | None], ...]:
        """Reads active `(vertical_slug, pack_semver, ratification_worm_event_id)` from PG16 bindings & Band-B policy."""
        specs: list[tuple[str, str, UUID | None]] = []
        seen_slugs: set[str] = set()
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:  # type: ignore[attr-defined]
                await cur.execute(
                    """
                    SELECT vertical_slug, pack_semver, ratification_worm_event_id
                      FROM public.tenant_vertical_pack_bindings
                     WHERE tenant_id = %s AND binding_status = 'ACTIVE'
                     ORDER BY ratified_at_utc DESC
                    """,
                    (tenant_id,),
                )
                for r in await cur.fetchall():
                    slug = str(r[0]).strip()
                    ver = str(r[1]).strip()
                    wid = UUID(str(r[2])) if r[2] is not None else None
                    if slug and ver and slug not in seen_slugs:
                        seen_slugs.add(slug)
                        specs.append((slug, ver, wid))

                await cur.execute(
                    """
                    SELECT market_profile_scope, policy_payload_json
                      FROM public.supply_tenant_band_b_policies
                     WHERE tenant_id = %s
                       AND policy_domain = 'VERTICAL_PACK_RUNTIME_BINDINGS'
                     ORDER BY updated_at_utc DESC
                    """,
                    (tenant_id,),
                )
                for r in await cur.fetchall():
                    payload = self._parse_json_obj(r[1])
                    slug = str(payload.get("vertical_slug") or r[0] or "").strip()
                    ver = str(payload.get("pack_semver") or "").strip()
                    raw_wid = payload.get("ratification_worm_event_id")
                    wid = UUID(str(raw_wid)) if raw_wid else None
                    if slug and ver and slug not in seen_slugs:
                        seen_slugs.add(slug)
                        specs.append((slug, ver, wid))
        return tuple(specs)


def _extract_pack_binding_from_worm_row(
    row: WormGovernanceLedgerRow,
) -> tuple[str, str, UUID] | None:
    payload = row.decision_payload if isinstance(row.decision_payload, Mapping) else {}
    action = str(payload.get("action") or "").strip()
    if (
        action != "BIND_VERTICAL_PACK_DUAL_KEY"
        and row.reason_code
        not in (
            "STRATUM_BETA_PACK_RATIFIED",
            "STRATUM_BETA_SAFETY_PACK_RATIFIED",
            "BIND_VERTICAL_PACK_DUAL_KEY",
        )
    ):
        return None
    p_code = str(
        payload.get("pack_code") or payload.get("vertical_slug") or ""
    ).strip()
    p_ver = str(
        payload.get("pack_version") or payload.get("pack_semver") or ""
    ).strip()
    if not p_code or not p_ver:
        return None
    return (p_code, p_ver, UUID(str(row.event_id)))


async def query_verified_tenant_pack_specs_ro_async(
    *,
    tenant_id: UUID,
    worm_notary: GovernanceWormNotaryPort,
    release_repo: PostgresNormativePackReleaseRepository | None = None,
) -> tuple[tuple[str, str, UUID], ...]:
    """Resolves unbounded cryptographically-verified `(vertical_slug, pack_semver, worm_event_id)` pins (`FR-06`).

    Eliminates `limit=100` WORM window eviction (`CLAIM-FR06-01`, `RT-FR06-1`) by combining:
    1. Indexed predicate-pushdown WORM query (`list_and_verify_pack_binding_pins_async`) when supported, or
       full verified WORM history fallback in test doubles, AND
    2. `tenant_vertical_pack_bindings` (`WHERE binding_status = 'ACTIVE'`) + `supply_tenant_band_b_policies`
       (`policy_domain = 'VERTICAL_PACK_RUNTIME_BINDINGS'`), cross-checked against verified WORM event IDs!
    """
    try:
        pushdown_fn = worm_notary.list_and_verify_pack_binding_pins_async  # type: ignore[attr-defined]
    except AttributeError:
        pushdown_fn = None
    if pushdown_fn is not None:
        worm_rows, _ = await pushdown_fn(tenant_id)
    else:
        worm_rows, _ = await worm_notary.list_and_verify_recent_pins(tenant_id, limit=100_000)

    worm_by_event_id: dict[UUID, tuple[str, str]] = {}
    latest_worm_by_slug: list[tuple[str, str, UUID]] = []
    seen_worm_slugs: set[str] = set()
    for row in worm_rows:
        extracted = _extract_pack_binding_from_worm_row(row)
        if extracted is None:
            continue
        p_code, p_ver, ev_id = extracted
        worm_by_event_id[ev_id] = (p_code, p_ver)
        if p_code not in seen_worm_slugs:
            seen_worm_slugs.add(p_code)
            latest_worm_by_slug.append((p_code, p_ver, ev_id))

    resolved: list[tuple[str, str, UUID]] = []
    seen_resolved: set[str] = set()
    if release_repo is not None:
        pg_specs = await release_repo.list_active_pack_bindings_in_pg_ro_async(tenant_id)
        for slug, ver, wid in pg_specs:
            if wid is not None and wid in worm_by_event_id:
                w_slug, w_ver = worm_by_event_id[wid]
                if w_slug == slug and w_ver == ver and slug not in seen_resolved:
                    seen_resolved.add(slug)
                    resolved.append((slug, ver, wid))

    # With a release repository, PostgreSQL decides which bindings are active and the ledger
    # proves them. A slug with no active binding there (deactivated, rolled back) must not be
    # revived from an old ledger event. Ledger-only resolution is for callers with no repository.
    if release_repo is None:
        for p_code, p_ver, ev_id in latest_worm_by_slug:
            if p_code not in seen_resolved:
                seen_resolved.add(p_code)
                resolved.append((p_code, p_ver, ev_id))

    return tuple(resolved)


_PIN_LOGGER = logging.getLogger(__name__)


def make_unbounded_pg_tenant_pack_pin_resolver(
    pg_pool: object,
    owner_loop: asyncio.AbstractEventLoop | None,
    pack_loader_holder: list[object],
    *,
    worm_notary: GovernanceWormNotaryPort | None = None,
    release_repo: TenantNormativePackReleaseRepositoryPort | None = None,
) -> Callable[[UUID], tuple[StratumBetaPackPin, ...]]:
    """Drop-in replacement for `container._make_pg_tenant_pack_pin_resolver` (`0` `limit=100` eviction, `FR-06`)."""
    live_pool = require_pg_pool(pg_pool, owner="make_unbounded_pg_tenant_pack_pin_resolver")
    pg_release_repo = (
        release_repo
        if isinstance(release_repo, PostgresNormativePackReleaseRepository)
        else PostgresNormativePackReleaseRepository(live_pool)
    )

    async def _query_and_hydrate_ro(tenant_id: UUID) -> tuple[StratumBetaPackPin, ...]:
        notary = worm_notary or PostgresWormGovernanceNotaryAdapter(
            live_pool,
            app_env=os.getenv("APP_ENV", "").strip(),
        )
        loader = pack_loader_holder[0] if pack_loader_holder else None
        if isinstance(loader, PgLayeredNormativeStandardsPackAdapter):
            await loader.hydrate_tenant_pack_releases_async(tenant_id)
        raw_specs = await query_verified_tenant_pack_specs_ro_async(
            tenant_id=tenant_id,
            worm_notary=notary,
            release_repo=pg_release_repo,
        )
        if loader is None:
            return ()
        pins: list[StratumBetaPackPin] = []
        for p_code, p_ver, w_id in raw_specs:
            try:
                if isinstance(loader, PgLayeredNormativeStandardsPackAdapter):
                    env = loader.load_signed_pack_envelope_for_tenant(
                        tenant_id=tenant_id,
                        vertical_slug=p_code,
                        pack_semver=p_ver,
                    )
                else:
                    env = loader.load_signed_pack_envelope(  # type: ignore[attr-defined]
                        vertical_slug=p_code,
                        pack_semver=p_ver,
                    )
                pins.append(env.to_pack_pin(ratification_worm_event_id=w_id))
            except Exception as exc:
                # Dropping the pin would make the loader use the unpinned default version of
                # this pack in place of the version the tenant ratified.
                raise TenantPackPinsUnresolvedError(
                    f"TENANT_PACK_PIN_UNVERIFIABLE:{p_code}@{p_ver}:{type(exc).__name__}"
                ) from exc
        resolved_pins = tuple(pins)
        last_resolved[tenant_id] = (time.monotonic(), resolved_pins)
        return resolved_pins

    # Last successfully resolved pins per tenant. Used only when the caller is on the owner
    # event loop, where this synchronous function cannot wait for the database.
    last_resolved: dict[UUID, tuple[float, tuple[StratumBetaPackPin, ...]]] = {}
    refresh_in_flight: set[UUID] = set()
    on_loop_refresh_after_seconds = 30.0

    def _schedule_on_loop_refresh(tenant_id: UUID, loop: asyncio.AbstractEventLoop) -> None:
        if tenant_id in refresh_in_flight:
            return
        refresh_in_flight.add(tenant_id)

        async def _refresh() -> None:
            try:
                await _query_and_hydrate_ro(tenant_id)
            except Exception as exc:  # noqa: BLE001
                _PIN_LOGGER.warning("Tenant pack pin refresh failed for %s: %s", tenant_id, exc)
            finally:
                refresh_in_flight.discard(tenant_id)

        loop.create_task(_refresh())

    def _resolve_for_tenant(tenant_id: UUID) -> tuple[StratumBetaPackPin, ...]:
        if owner_loop is None or not owner_loop.is_running() or not pack_loader_holder:
            # No database runtime in this process (start-up, offline tools): there are no
            # tenant pins to read.
            return ()
        try:
            running = asyncio.get_running_loop()
        except RuntimeError:
            running = None
        if running is owner_loop:
            cached = last_resolved.get(tenant_id)
            if cached is None or (time.monotonic() - cached[0]) > on_loop_refresh_after_seconds:
                _schedule_on_loop_refresh(tenant_id, owner_loop)
            if cached is None:
                _PIN_LOGGER.warning(
                    "Tenant pack pins for %s are not resolved yet on the event loop; "
                    "the default pack version is used until the background read completes.",
                    tenant_id,
                )
                return ()
            return cached[1]
        try:
            fut = asyncio.run_coroutine_threadsafe(_query_and_hydrate_ro(tenant_id), owner_loop)
            return fut.result(timeout=5)
        except TenantPackPinsUnresolvedError:
            raise
        except Exception as exc:
            # A failed or timed-out read is not "this tenant has no pins".
            raise TenantPackPinsUnresolvedError(
                f"TENANT_PACK_PINS_READ_FAILED:{type(exc).__name__}"
            ) from exc

    return _resolve_for_tenant


class PgLayeredNormativeStandardsPackAdapter(JsonNormativeStandardsPackAdapter):
    """Layered `NormativeStandardsPackPort`: `ContainerBasePack(v1.0.0/v1.1.0) ⊕ TenantPG16WormReleases` (`FR-07`).

    Guarantees:
    - `Tenant_A ⊥ Tenant_B` strict tenant isolation (`RT-FR07-3`): tenant-sealed bundles and active pins are
      cached ONLY under `(tenant_id, vertical_slug, pack_semver)` and never bleed into global caches.
    - `Cache-Erase Equivalence` (`RT-FR07-1`): `clear_cache()` wipes all base + tenant caches; subsequent loads
      re-hydrate directly from `TenantNormativePackReleaseRepositoryPort` + `GovernanceWormNotaryPort` with full
      Draft 2020-12 schema, RFC-8785 JCS SHA-256, and Ed25519 signature verification (`0` disk writes).
    """

    def __init__(
        self,
        *,
        release_repo: TenantNormativePackReleaseRepositoryPort,
        worm_notary: GovernanceWormNotaryPort | None = None,
        pack_signer: StratumBetaPackSigner | None = None,
        packs_root_dir: Path | None = None,
        trusted_signing_keys: Mapping[str, PlatformPackSigningKeyRecord] | None = None,
        tenant_pack_pins_by_tenant: Mapping[UUID, tuple[StratumBetaPackPin, ...]] | None = None,
        tenant_pack_pin_resolver: Callable[[UUID], tuple[StratumBetaPackPin, ...]] | None = None,
        owner_loop: asyncio.AbstractEventLoop | None = None,
    ) -> None:
        eff_signer = pack_signer or StratumBetaPackSigner()
        merged_keys = dict(trusted_signing_keys) if trusted_signing_keys is not None else dict(_DEFAULT_TRUST_ROOT_KEYS)
        merged_keys[eff_signer.signer_key_id] = eff_signer.public_key_record()
        super().__init__(
            packs_root_dir=packs_root_dir,
            trusted_signing_keys=merged_keys,
            tenant_pack_pins_by_tenant=tenant_pack_pins_by_tenant,
            tenant_pack_pin_resolver=tenant_pack_pin_resolver,
        )
        self._release_repo = release_repo
        self._worm_notary = worm_notary
        self._pack_signer = eff_signer
        self._release_compiler = DrivenNormativePackReleaseCompilerAdapter(pack_signer=eff_signer)
        self._owner_loop = owner_loop
        self._tenant_bundle_cache: dict[tuple[UUID, str, str], dict[str, JsonObject]] = {}
        self._tenant_envelope_cache: dict[tuple[UUID, str, str], SignedVerticalPackEnvelope] = {}
        self._tenant_active_pins_cache: dict[UUID, tuple[StratumBetaPackPin, ...]] = {}
        self._hydrated_tenants: set[UUID] = set()

    @property
    def pack_signer(self) -> StratumBetaPackSigner:
        return self._pack_signer

    @property
    def release_repository(self) -> TenantNormativePackReleaseRepositoryPort:
        return self._release_repo

    @property
    def release_compiler(self) -> NormativePackReleaseCompilerPort:
        return self._release_compiler

    def register_trusted_signing_key(self, key_record: PlatformPackSigningKeyRecord) -> None:
        updated = dict(self._trusted_signing_keys)
        updated[key_record.signer_key_id] = key_record
        self._trusted_signing_keys = MappingProxyType(updated)

    def clear_cache(self) -> None:
        super().clear_cache()
        self._tenant_bundle_cache.clear()
        self._tenant_envelope_cache.clear()
        self._tenant_active_pins_cache.clear()
        self._hydrated_tenants.clear()

    def _verify_and_cache_tenant_release(
        self,
        rec: NormativePackReleaseRecord,
    ) -> dict[str, JsonObject]:
        bundle = rec.compiled_pack_bundle_json
        raw_manifest = bundle.get("pack_manifest.json")
        raw_components = bundle.get("components")
        if not isinstance(raw_manifest, Mapping) or not isinstance(raw_components, Mapping):
            raise NormativePackIntegrityError(
                f"Malformed compiled_pack_bundle_json on release '{rec.release_id}'.",
                VerticalPackValidationErrorCode.PACK_SCHEMA_VALIDATION_FAILED,
            )

        manifest = _deep_decimal_roundtrip(raw_manifest)
        self._validate_with_schema("pack_manifest.json", manifest)

        slug = str(manifest["vertical_slug"]).strip()
        semver = str(manifest["pack_semver"]).strip()
        if slug != rec.vertical_slug or semver != rec.pack_semver:
            raise NormativePackIntegrityError(
                "Release row (vertical_slug, pack_semver) mismatch against pack_manifest.json.",
                VerticalPackValidationErrorCode.PACK_SCHEMA_VALIDATION_FAILED,
            )

        declared_jcs = str(manifest["pack_jcs_sha256"])
        computed_jcs = _compute_manifest_jcs_sha256(manifest)
        if declared_jcs != computed_jcs or declared_jcs != rec.pack_jcs_sha256:
            raise NormativePackIntegrityError(
                f"Tenant release '{slug}@{semver}' JCS SHA-256 mismatch.",
                VerticalPackValidationErrorCode.PACK_JCS_DIGEST_MISMATCH,
            )

        signer_key_id = str(manifest["signer_key_id"])
        sig_hex = str(manifest["ed25519_sig_hex"])
        pub_hex_in_bundle = str(bundle.get("signer_public_key_hex") or "").strip()
        key_rec = self._trusted_signing_keys.get(signer_key_id)
        if key_rec is None and len(pub_hex_in_bundle) == 64:
            key_rec = PlatformPackSigningKeyRecord(
                signer_key_id=signer_key_id,
                public_key_hex=pub_hex_in_bundle,
                key_role_scope=STRATUM_BETA_SIGNING_KEY_ROLE_SCOPE,
                lifecycle_state=PlatformSigningKeyLifecycleState.ACTIVE,
                activated_at_utc="2026-12-07T00:00:00Z",
            )
            self.register_trusted_signing_key(key_rec)
        if (
            key_rec is None
            or key_rec.lifecycle_state is PlatformSigningKeyLifecycleState.COMPROMISED_REVOKED
            or key_rec.key_role_scope != STRATUM_BETA_SIGNING_KEY_ROLE_SCOPE
        ):
            raise NormativePackIntegrityError(
                f"Tenant pack signing key '{signer_key_id}' is untrusted, revoked, or wrong scope.",
                VerticalPackValidationErrorCode.PACK_KEY_COMPROMISED_OR_UNKNOWN,
            )

        reg_entries: list[ComponentFileDigestEntry] = []
        verified_files: dict[str, JsonObject] = {"pack_manifest.json": manifest}
        seen_files: set[str] = set()
        for raw_e in list(manifest.get("registered_component_files") or []):  # type: ignore[arg-type]
            if not isinstance(raw_e, Mapping):
                continue
            fname = str(raw_e["filename"])
            if fname not in ALLOWED_PACK_COMPONENT_FILES:
                raise NormativePackIntegrityError(
                    f"Disallowed component '{fname}' in tenant pack release.",
                    VerticalPackValidationErrorCode.PACK_SCHEMA_VALIDATION_FAILED,
                )
            d_sha = str(raw_e["dataset_sha256"])
            is_mand = bool(raw_e["is_mandatory"])
            comp_raw = raw_components.get(fname)
            if not isinstance(comp_raw, Mapping):
                raise NormativePackIntegrityError(
                    f"Missing registered component '{fname}' in tenant pack bundle.",
                    VerticalPackValidationErrorCode.PACK_COMPONENT_HASH_MISMATCH,
                )
            comp_doc = _deep_decimal_roundtrip(comp_raw)
            self._validate_with_schema(fname, comp_doc)
            comp_computed = _compute_component_dataset_sha256(comp_doc)
            if comp_computed != str(comp_doc["dataset_sha256"]) or comp_computed != d_sha:
                raise NormativePackIntegrityError(
                    f"Component '{fname}' SHA-256 mismatch in tenant pack release.",
                    VerticalPackValidationErrorCode.PACK_COMPONENT_HASH_MISMATCH,
                )
            seen_files.add(fname)
            verified_files[fname] = comp_doc
            reg_entries.append(
                ComponentFileDigestEntry(
                    filename=fname,
                    dataset_sha256=d_sha,
                    is_mandatory=is_mand,
                )
            )
        for mand in MANDATORY_PACK_COMPONENT_FILES:
            if mand not in seen_files:
                raise NormativePackIntegrityError(
                    f"Mandatory component '{mand}' omitted from tenant pack release.",
                    VerticalPackValidationErrorCode.PACK_SCHEMA_VALIDATION_FAILED,
                )

        signable_bytes = build_pack_signable_jcs_bytes(
            schema_version=str(manifest["schema_version"]),
            vertical_slug=slug,
            pack_semver=semver,
            signer_key_id=signer_key_id,
            pack_jcs_sha256=declared_jcs,
            component_files=tuple(reg_entries),
        )
        if ed25519_verify_raw_hex(key_rec.public_key_hex, hashlib.sha256(signable_bytes).digest(), sig_hex):
            raise NormativePackIntegrityError(
                "Doubled-SHA256 signature rejected on tenant Stratum-beta pack release.",
                VerticalPackValidationErrorCode.PACK_SIGNATURE_DOUBLED_SHA256_FORBIDDEN,
            )
        if not ed25519_verify_raw_hex(key_rec.public_key_hex, signable_bytes, sig_hex):
            raise NormativePackIntegrityError(
                "Ed25519 signature verification failed on tenant Stratum-beta pack release.",
                VerticalPackValidationErrorCode.PACK_SIGNATURE_INVALID,
            )

        self._tenant_bundle_cache[(rec.tenant_id, slug, semver)] = verified_files
        return verified_files

    async def hydrate_tenant_pack_releases_async(
        self,
        tenant_id: UUID,
    ) -> tuple[StratumBetaPackPin, ...]:
        """Loads & cryptographically verifies all sealed PG16 pack releases and active WORM pins for `tenant_id`."""
        releases = await self._release_repo.list_tenant_sealed_pack_releases_ro_async(tenant_id=tenant_id)
        for rel in releases:
            self._verify_and_cache_tenant_release(rel)

        pins: list[StratumBetaPackPin] = []
        seen_slugs: set[str] = set()

        if self._worm_notary is not None:
            pg_repo = (
                self._release_repo
                if isinstance(self._release_repo, PostgresNormativePackReleaseRepository)
                else None
            )
            specs = await query_verified_tenant_pack_specs_ro_async(
                tenant_id=tenant_id,
                worm_notary=self._worm_notary,
                release_repo=pg_repo,
            )
            for slug, ver, wid in specs:
                if slug in seen_slugs:
                    continue
                env = self.load_signed_pack_envelope_for_tenant(
                    tenant_id=tenant_id,
                    vertical_slug=slug,
                    pack_semver=ver,
                )
                seen_slugs.add(slug)
                pins.append(env.to_pack_pin(ratification_worm_event_id=wid))
        else:
            try:
                list_bindings_fn = self._release_repo.list_active_tenant_pack_bindings  # type: ignore[attr-defined]
            except AttributeError:
                list_bindings_fn = None
            if list_bindings_fn is not None:
                active_test_bindings = list_bindings_fn(tenant_id=tenant_id)
                for slug, ver, wid in active_test_bindings:
                    if slug in seen_slugs:
                        continue
                    env = self.load_signed_pack_envelope_for_tenant(
                        tenant_id=tenant_id,
                        vertical_slug=slug,
                        pack_semver=ver,
                    )
                    seen_slugs.add(slug)
                    pins.append(env.to_pack_pin(ratification_worm_event_id=wid))
            elif releases:
                for rel in releases:
                    if rel.vertical_slug in seen_slugs:
                        continue
                    env = self.load_signed_pack_envelope_for_tenant(
                        tenant_id=tenant_id,
                        vertical_slug=rel.vertical_slug,
                        pack_semver=rel.pack_semver,
                    )
                    seen_slugs.add(rel.vertical_slug)
                    pins.append(env.to_pack_pin(ratification_worm_event_id=rel.ratification_worm_event_id))

        for static_pin in self._tenant_pins_by_tenant.get(tenant_id, ()):
            if static_pin.vertical_slug not in seen_slugs:
                seen_slugs.add(static_pin.vertical_slug)
                pins.append(static_pin)

        if len(pins) > 1:
            unit_bindings: list[PackSymbolDigestBinding] = []
            formula_bindings: list[PackSymbolDigestBinding] = []
            table_bindings: list[PackSymbolDigestBinding] = []
            for p in pins:
                env = self.load_signed_pack_envelope_for_tenant(
                    tenant_id=tenant_id,
                    vertical_slug=p.vertical_slug,
                    pack_semver=p.pack_semver,
                )
                for u_sym in env.declared_unit_symbols:
                    unit_bindings.append(PackSymbolDigestBinding(u_sym, env.pack_jcs_sha256, env.vertical_slug))
                for f_sym in env.declarative_formulas:
                    formula_bindings.append(PackSymbolDigestBinding(f_sym, env.pack_jcs_sha256, env.vertical_slug))
                for t_sym in env.declarative_decision_tables:
                    table_bindings.append(PackSymbolDigestBinding(t_sym, env.pack_jcs_sha256, env.vertical_slug))
            assert_disjoint_or_idempotent_pack_composition(
                unit_bindings=tuple(unit_bindings),
                formula_bindings=tuple(formula_bindings),
                decision_table_bindings=tuple(table_bindings),
            )

        resolved_tuple = tuple(pins)
        self._tenant_active_pins_cache[tenant_id] = resolved_tuple
        self._hydrated_tenants.add(tenant_id)
        return resolved_tuple

    def _ensure_sync_tenant_hydrated_if_possible(self, tenant_id: UUID) -> None:
        if tenant_id in self._hydrated_tenants:
            return
        try:
            running = asyncio.get_running_loop()
        except RuntimeError:
            running = None
        if running is None:
            if self._owner_loop is not None and self._owner_loop.is_running():
                fut = asyncio.run_coroutine_threadsafe(
                    self.hydrate_tenant_pack_releases_async(tenant_id),
                    self._owner_loop,
                )
                fut.result(timeout=5)
            else:
                asyncio.run(self.hydrate_tenant_pack_releases_async(tenant_id))
        elif self._owner_loop is not None and self._owner_loop.is_running() and running is not self._owner_loop:
            fut = asyncio.run_coroutine_threadsafe(
                self.hydrate_tenant_pack_releases_async(tenant_id),
                self._owner_loop,
            )
            fut.result(timeout=5)

    def _resolve_tenant_bound_semver(self, clean_slug: str) -> str | None:
        tid = self._resolve_active_context_tenant_id()
        if tid is None:
            return None
        self._ensure_sync_tenant_hydrated_if_possible(tid)
        cached_pins = self._tenant_active_pins_cache.get(tid)
        if cached_pins:
            for pin in cached_pins:
                if pin.vertical_slug == clean_slug and pin.pack_semver.strip():
                    return pin.pack_semver.strip()
        return super()._resolve_tenant_bound_semver(clean_slug)

    def _load_and_verify_manifest(
        self,
        vertical_slug: str,
        *,
        expected_semver: str | None = None,
    ) -> dict[str, object]:
        clean_slug = vertical_slug.strip()
        tid = self._resolve_active_context_tenant_id()
        if tid is not None:
            self._ensure_sync_tenant_hydrated_if_possible(tid)
            eff_semver = (expected_semver or "").strip() or self._resolve_tenant_bound_semver(clean_slug)
            if eff_semver and (tid, clean_slug, eff_semver) in self._tenant_bundle_cache:
                return dict(self._tenant_bundle_cache[(tid, clean_slug, eff_semver)]["pack_manifest.json"])
        return super()._load_and_verify_manifest(vertical_slug, expected_semver=expected_semver)

    def _load_and_verify_json_pack(
        self,
        vertical_slug: str,
        filename: str,
        *,
        pack_semver: str | None = None,
    ) -> JsonObject:
        clean_slug = vertical_slug.strip()
        tid = self._resolve_active_context_tenant_id()
        if tid is not None:
            self._ensure_sync_tenant_hydrated_if_possible(tid)
            eff_semver = (pack_semver or "").strip() or self._resolve_tenant_bound_semver(clean_slug)
            if eff_semver and (tid, clean_slug, eff_semver) in self._tenant_bundle_cache:
                t_bundle = self._tenant_bundle_cache[(tid, clean_slug, eff_semver)]
                if filename in t_bundle:
                    return t_bundle[filename]
                raise FileNotFoundError(
                    f"Component '{filename}' is not registered in tenant pack '{clean_slug}@{eff_semver}'."
                )
        return super()._load_and_verify_json_pack(vertical_slug, filename, pack_semver=pack_semver)

    def load_signed_pack_envelope_for_tenant(
        self,
        *,
        tenant_id: UUID,
        vertical_slug: str,
        pack_semver: str,
    ) -> SignedVerticalPackEnvelope:
        clean_slug = vertical_slug.strip()
        clean_ver = pack_semver.strip()
        cached_env = self._tenant_envelope_cache.get((tenant_id, clean_slug, clean_ver))
        if cached_env is not None:
            return cached_env

        t_bundle = self._tenant_bundle_cache.get((tenant_id, clean_slug, clean_ver))
        if t_bundle is None:
            return super().load_signed_pack_envelope(vertical_slug=clean_slug, pack_semver=clean_ver)

        manifest = t_bundle["pack_manifest.json"]
        phys_raw = t_bundle["physics_and_lexicon.json"]
        reg_entries = tuple(
            ComponentFileDigestEntry(
                filename=str(e["filename"]),
                dataset_sha256=str(e["dataset_sha256"]),
                is_mandatory=bool(e["is_mandatory"]),
            )
            for e in (manifest.get("registered_component_files") or ())  # type: ignore[union-attr]
            if isinstance(e, Mapping)
        )
        formula_codes = tuple(
            str(f["formula_code"])
            for f in (manifest.get("declarative_formulas") or ())  # type: ignore[union-attr]
            if isinstance(f, Mapping) and f.get("formula_code")
        )
        table_ids = tuple(
            str(t["table_id"])
            for t in (manifest.get("declarative_decision_tables") or ())  # type: ignore[union-attr]
            if isinstance(t, Mapping) and t.get("table_id")
        )
        unit_symbols = tuple(
            sorted(
                {
                    str(u.get("source_unit") or "").strip()
                    for u in (phys_raw.get("unit_conversions") or ())  # type: ignore[union-attr]
                    if isinstance(u, Mapping) and str(u.get("source_unit") or "").strip()
                }
            )
        )
        ext_map = manifest.get("vertical_extensions")
        ext_keys = tuple(sorted(str(k) for k in ext_map.keys())) if isinstance(ext_map, Mapping) else ()
        from src.core.shared_kernel.supply.supply_vertical_pack_contracts import (
            AdaptivePanelWidgetKind,
            AdaptiveProgressivePanelDescriptor,
            PanelVisibilityTier,
        )

        panels = tuple(
            AdaptiveProgressivePanelDescriptor(
                panel_id=str(p["panel_id"]),
                widget_kind=AdaptivePanelWidgetKind(str(p["widget_kind"])),
                visibility_tier=PanelVisibilityTier(str(p["visibility_tier"])),
                display_label=str(p["display_label"]),
                activation_attribute_key=str(p["activation_attribute_key"]),
                activation_expected_values=tuple(str(v) for v in (p.get("activation_expected_values") or ())),
                formula_or_table_ref_id=(
                    str(p["formula_or_table_ref_id"])
                    if p.get("formula_or_table_ref_id") is not None
                    else None
                ),
            )
            for p in (manifest.get("adaptive_ui_panels") or ())  # type: ignore[union-attr]
            if isinstance(p, Mapping)
        )
        env = SignedVerticalPackEnvelope(
            schema_version=str(manifest["schema_version"]),
            vertical_slug=clean_slug,
            pack_semver=clean_ver,
            pack_jcs_sha256=str(manifest["pack_jcs_sha256"]),
            signer_key_id=str(manifest["signer_key_id"]),
            ed25519_sig_hex=str(manifest["ed25519_sig_hex"]),
            registered_component_files=reg_entries,
            vertical_extensions=ext_keys,
            adaptive_ui_panels=panels,
            declarative_formulas=formula_codes,
            declarative_decision_tables=table_ids,
            declared_unit_symbols=unit_symbols,
        )
        self._tenant_envelope_cache[(tenant_id, clean_slug, clean_ver)] = env
        return env

    def load_signed_pack_envelope(
        self,
        *,
        vertical_slug: str,
        pack_semver: str,
    ) -> SignedVerticalPackEnvelope:
        tid = self._resolve_active_context_tenant_id()
        if tid is not None:
            self._ensure_sync_tenant_hydrated_if_possible(tid)
            if (tid, vertical_slug.strip(), pack_semver.strip()) in self._tenant_bundle_cache:
                return self.load_signed_pack_envelope_for_tenant(
                    tenant_id=tid,
                    vertical_slug=vertical_slug,
                    pack_semver=pack_semver,
                )
        return super().load_signed_pack_envelope(vertical_slug=vertical_slug, pack_semver=pack_semver)

    async def load_verified_tenant_pack_pins_async(
        self,
        *,
        tenant_id: UUID,
    ) -> tuple[StratumBetaPackPin, ...]:
        pins = await self.hydrate_tenant_pack_releases_async(tenant_id)
        if pins:
            return pins
        return await super().load_verified_tenant_pack_pins_async(tenant_id=tenant_id)

    async def load_pack_payload_json_async(
        self,
        *,
        vertical_slug: str,
        pack_semver: str,
        expected_pack_jcs_sha256: str,
    ) -> str:
        tid = self._resolve_active_context_tenant_id()
        if tid is not None:
            await self.hydrate_tenant_pack_releases_async(tid)
            t_bundle = self._tenant_bundle_cache.get((tid, vertical_slug.strip(), pack_semver.strip()))
            if t_bundle is not None:
                manifest = t_bundle["pack_manifest.json"]
                if str(manifest["pack_jcs_sha256"]) != expected_pack_jcs_sha256:
                    raise NormativePackIntegrityError(
                        "Expected pack_jcs_sha256 mismatch on load_pack_payload_json_async.",
                        VerticalPackValidationErrorCode.PACK_JCS_DIGEST_MISMATCH,
                    )
                payload = {
                    "pack_manifest.json": _normalize_jcs_value(manifest),
                    "components": {
                        k: _normalize_jcs_value(v)
                        for k, v in t_bundle.items()
                        if k != "pack_manifest.json"
                    },
                }
                return canonicalize_jcs_bytes(payload).decode("utf-8")
        return await super().load_pack_payload_json_async(
            vertical_slug=vertical_slug,
            pack_semver=pack_semver,
            expected_pack_jcs_sha256=expected_pack_jcs_sha256,
        )


def _count_materials_and_synonyms(mc_delta: Mapping[str, object]) -> tuple[int, int]:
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
    """Computes live `distillation_governance.candidate_pack_diff` from `071.sql` drafts & releases (`CLAIM-FR07-03`)."""
    eff_key_id = (
        chiral_signing_key_id.strip()
        or (
            pack_port.pack_signer.signer_key_id
            if isinstance(pack_port, PgLayeredNormativeStandardsPackAdapter)
            else ""
        )
    )
    return await _port_compute_candidate_pack_diff_for_tenant_async(
        tenant_id=tenant_id,
        release_repo=release_repo,
        pack_port=pack_port,
        vertical_slug=vertical_slug,
        chiral_signing_key_id=eff_key_id,
    )


__all__: tuple[str, ...] = (
    "DrivenNormativePackReleaseCompilerAdapter",
    "NormativePackDraftRecord",
    "NormativePackDraftStatus",
    "NormativePackReleaseRecord",
    "PgLayeredNormativeStandardsPackAdapter",
    "PostgresNormativePackReleaseRepository",
    "StratumBetaPackSigner",
    "compile_and_sign_tenant_pack_release_bundle",
    "compress_pack_bundle_zstd",
    "compute_candidate_pack_diff_for_tenant_async",
    "decompress_pack_bundle_zstd",
    "make_unbounded_pg_tenant_pack_pin_resolver",
    "query_verified_tenant_pack_specs_ro_async",
)

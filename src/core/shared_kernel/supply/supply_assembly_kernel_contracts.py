"""Single-owner Ring-0 contracts for Unified Cartridge Assembly, Harmonized 5-Leaf Merkle Seal & Regime 6 Cutover.

Layer 0 (`shared_kernel`): imports ONLY Python stdlib + `primitives` + `supply_genome_contracts`
+ `supply_linker_diagnostic_contracts` (`0` upward imports, `0` floats, `0` math, `0` Any, `0` mutable fields).
Coordinates (`RULE-03`): [Row 1 + Row 2 + Row 5 x Col 1 Pure In-Process Ring-0 Core]; Sidecar: NO.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
import hashlib
import hmac
import json
import re
from typing import Final

from src.core.shared_kernel.primitives import TenantId, WalLsn
from src.core.shared_kernel.supply.supply_genome_contracts import StratumBetaPackPin
from src.core.shared_kernel.supply.supply_linker_diagnostic_contracts import (
    CompilerDiagnosticProposalDto,
    StaticCartridgeLinkerReportDto,
)

CANONICAL_ARCHIVE_ENTRY_PATHS: Final[tuple[str, ...]] = (
    "MANIFEST.sig.json",
    "merkle_seal.json",
    "families_ontology.json",
    "lexical_synonym_graph.json",
    "runtime_policies.json",
    "evaluation_split_manifest.json",
    "vectors_fp32.bin",
)

CANONICAL_SKILL_ENTRY_RE: Final[re.Pattern[str]] = re.compile(
    r"\Askills/[a-z0-9][a-z0-9_-]{0,63}/(?:SKILL\.md|REFERENCES/[A-Za-z0-9][A-Za-z0-9._-]{0,96}\.md)\Z",
    re.ASCII,
)

FIVE_LEAF_SEAL_SCHEMA_VERSION: Final[str] = "5leaf-merkle-seal/v2"
REGIME6_CUTOVER_RECEIPT_SCHEMA_VERSION: Final[str] = "regime6-cutover-receipt/v2"
MAX_PINNED_LOCKFILE_BYTES: Final[int] = 2048
CANONICAL_EMBEDDING_DIMENSIONS: Final[int] = 1536
MAX_POPULATED_REGIME6_ROWS: Final[int] = 10_000_000
MAX_ACTIVATION_SEQ: Final[int] = 9_223_372_036_854_775_807

_ZERO_SHA256_SENTINEL: Final[str] = "0" * 64

_HEX_64_RE: Final[re.Pattern[str]] = re.compile(r"\A[0-9a-f]{64}\Z", re.ASCII)
_HEX_128_RE: Final[re.Pattern[str]] = re.compile(r"\A[0-9a-f]{128}\Z", re.ASCII)
_UUID_LOWER_RE: Final[re.Pattern[str]] = re.compile(
    r"\A[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\Z",
    re.ASCII,
)
_ISSUER_OR_KEY_ID_RE: Final[re.Pattern[str]] = re.compile(r"\A[a-z0-9][a-z0-9._-]{2,63}\Z", re.ASCII)
_EPOCH_ID_RE: Final[re.Pattern[str]] = re.compile(r"\A[A-Za-z0-9][A-Za-z0-9._:-]{0,127}\Z", re.ASCII)
_PROVIDER_MODEL_RE: Final[re.Pattern[str]] = re.compile(r"\A[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}\Z", re.ASCII)
_WAL_LSN_RE: Final[re.Pattern[str]] = re.compile(
    r"\A(?:0|[1-9A-F][0-9A-F]{0,7})/(?:0|[1-9A-F][0-9A-F]{0,7})\Z",
    re.ASCII,
)
_CHUNKS_PART_RE: Final[re.Pattern[str]] = re.compile(
    r"\Acartridge_retrieval_chunks_p_[0-9a-f]{24}\Z",
    re.ASCII,
)
_SYNONYMS_PART_RE: Final[re.Pattern[str]] = re.compile(
    r"\Acartridge_lexical_synonyms_p_[0-9a-f]{24}\Z",
    re.ASCII,
)


def _assert_non_bool_int(value: int, field_name: str, *, minimum: int, maximum: int | None = None) -> None:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"INVALID_NON_BOOL_INT:{field_name}")
    if value < minimum:
        raise ValueError(f"INT_BELOW_MINIMUM:{field_name}:{value}<{minimum}")
    if maximum is not None and value > maximum:
        raise ValueError(f"INT_ABOVE_MAXIMUM:{field_name}:{value}>{maximum}")


def _assert_sha256_hex(value: str, field_name: str) -> None:
    if not isinstance(value, str) or not _HEX_64_RE.fullmatch(value):
        raise ValueError(f"INVALID_SHA256_HEX:{field_name}")


def _assert_sealed_embedding_space_id(value: str, field_name: str) -> None:
    _assert_sha256_hex(value, field_name)
    if hmac.compare_digest(value, _ZERO_SHA256_SENTINEL):
        raise ValueError("EMBEDDING_SPACE_OFFLINE_SENTINEL_FORBIDDEN")


def _assert_strict_bytes(value: bytes, field_name: str) -> None:
    if type(value) is not bytes:
        raise ValueError(f"INVALID_STRICT_BYTES:{field_name}")


def _assert_strict_skill_entries(entries: tuple[tuple[str, bytes], ...], field_name: str) -> None:
    if not isinstance(entries, tuple):
        raise ValueError(f"INVALID_IMMUTABLE_TUPLE:{field_name}")
    seen: set[str] = set()
    for item in entries:
        if not isinstance(item, tuple) or len(item) != 2:
            raise ValueError(f"INVALID_SKILL_ENTRY_PAIR:{field_name}")
        rel_path, payload = item
        if not isinstance(rel_path, str) or "\\" in rel_path or not CANONICAL_SKILL_ENTRY_RE.fullmatch(rel_path):
            raise ValueError(f"INVALID_SKILL_ARCHIVE_ENTRY_PATH:{rel_path!r}")
        if type(payload) is not bytes:
            raise ValueError(f"INVALID_SKILL_PAYLOAD_BYTES:{rel_path!r}")
        if rel_path in seen:
            raise ValueError(f"DUPLICATE_SKILL_ARCHIVE_ENTRY_PATH:{rel_path!r}")
        seen.add(rel_path)


def _assert_pattern(value: str, pattern: re.Pattern[str], field_name: str) -> None:
    if not isinstance(value, str) or not pattern.fullmatch(value):
        raise ValueError(f"INVALID_FORMAT:{field_name}")


def _assert_canonical_wal_lsn(value: str, field_name: str) -> None:
    _assert_pattern(value, _WAL_LSN_RE, field_name)
    parsed = WalLsn.parse(value)
    if parsed.canonical_str != value:
        raise ValueError(f"NON_CANONICAL_WAL_LSN:{field_name}")


class EpochRevocationMode(StrEnum):
    """Exact live PG16 `migrations/007:70-76` CHECK literals for `supply_cartridge_epochs.revocation_mode`."""

    SUPERSEDED_NORMAL = "SUPERSEDED_NORMAL"
    EMERGENCY_SAFETY_REVOKED = "EMERGENCY_SAFETY_REVOKED"
    ROLLED_BACK = "ROLLED_BACK"


class RetrievalChannelWeightProfile(StrEnum):
    """Canonical RRF channel profiles retiring phantom `HYBRID_1536D_4000_3500_2500` (`bundle_archive_adapter.py:1134`)."""

    FULL_THREE_CHANNEL_4000_3500_2500 = "FULL_THREE_CHANNEL_4000_3500_2500"
    OFFLINE_LEXICAL_GRAPH_5500_4500 = "OFFLINE_LEXICAL_GRAPH_5500_4500"


@dataclass(frozen=True, slots=True)
class SupplyIssuerSettings:
    """Single-authority security issuer configuration eliminating the 4-way `environment_issuer_id` schism."""

    environment_issuer_id: str
    notary_key_id: str
    require_live_embedding_provider: bool = True

    def __post_init__(self) -> None:
        _assert_pattern(self.environment_issuer_id, _ISSUER_OR_KEY_ID_RE, "environment_issuer_id")
        _assert_pattern(self.notary_key_id, _ISSUER_OR_KEY_ID_RE, "notary_key_id")
        if not isinstance(self.require_live_embedding_provider, bool):
            raise ValueError("INVALID_BOOL:require_live_embedding_provider")


@dataclass(frozen=True, slots=True)
class EmbeddingSpaceContract:
    """Immutable descriptor locking `1536d` dense embedding space identity and integer bps norm scaling."""

    embedding_space_id: str
    provider_model_name: str
    embedding_dimensions: int = CANONICAL_EMBEDDING_DIMENSIONS
    quantization_scale_factor: int = 10_000
    vector_binary_encoding: str = "IEEE754_FP32_LITTLE_ENDIAN"

    def __post_init__(self) -> None:
        _assert_sealed_embedding_space_id(self.embedding_space_id, "embedding_space_id")
        _assert_pattern(self.provider_model_name, _PROVIDER_MODEL_RE, "provider_model_name")
        _assert_non_bool_int(
            self.embedding_dimensions,
            "embedding_dimensions",
            minimum=CANONICAL_EMBEDDING_DIMENSIONS,
            maximum=CANONICAL_EMBEDDING_DIMENSIONS,
        )
        _assert_non_bool_int(
            self.quantization_scale_factor,
            "quantization_scale_factor",
            minimum=1000,
            maximum=1_000_000,
        )
        if self.vector_binary_encoding != "IEEE754_FP32_LITTLE_ENDIAN":
            raise ValueError("UNSUPPORTED_VECTOR_BINARY_ENCODING")


@dataclass(frozen=True, slots=True)
class SkillsMerkleFoldReceipt:
    """Single-owner `Leaf C3` fold proof binding `vectors_fp32.bin`, sorted `skills/*`, and optional joins/obsolescence/formulas."""

    vectors_sha256: str
    skills_manifest_sha256: str | None
    folded_leaf_workflow_sha256: str
    skill_entry_paths: tuple[str, ...]
    skill_entry_count: int
    joins_obsolescence_and_formulas_sha256: str | None = None

    def __post_init__(self) -> None:
        _assert_sha256_hex(self.vectors_sha256, "vectors_sha256")
        _assert_sha256_hex(self.folded_leaf_workflow_sha256, "folded_leaf_workflow_sha256")
        if self.joins_obsolescence_and_formulas_sha256 is not None:
            _assert_sha256_hex(self.joins_obsolescence_and_formulas_sha256, "joins_obsolescence_and_formulas_sha256")
        _assert_non_bool_int(self.skill_entry_count, "skill_entry_count", minimum=0)
        if not isinstance(self.skill_entry_paths, tuple) or self.skill_entry_count != len(self.skill_entry_paths):
            raise ValueError("SKILLS_FOLD_ENTRY_COUNT_MISMATCH")
        if self.skill_entry_count == 0:
            if self.skills_manifest_sha256 is not None:
                raise ValueError("SKILLS_FOLD_NON_NULL_MANIFEST_ON_EMPTY")
            if (
                self.joins_obsolescence_and_formulas_sha256 is None
                and self.folded_leaf_workflow_sha256 != self.vectors_sha256
            ):
                raise ValueError("SKILLS_FOLD_EMPTY_IDENTITY_VIOLATED")
        else:
            if self.skills_manifest_sha256 is None:
                raise ValueError("SKILLS_FOLD_MISSING_SKILLS_MANIFEST_SHA256")
            _assert_sha256_hex(self.skills_manifest_sha256, "skills_manifest_sha256")
            for rel_path in self.skill_entry_paths:
                _assert_pattern(rel_path, CANONICAL_SKILL_ENTRY_RE, "skill_entry_paths")
            if self.skill_entry_paths != tuple(sorted(set(self.skill_entry_paths))):
                raise ValueError("SKILLS_FOLD_UNSORTED_OR_DUPLICATE_PATHS")


def compute_five_leaf_merkle_root(
    *,
    leaf_c1_ontology_and_lexicon_sha256: str,
    leaf_c2_safety_and_packs_sha256: str,
    leaf_c3_joins_skills_and_vectors_sha256: str,
    leaf_c4_policies_and_lenses_sha256: str,
    leaf_c5_crucible_and_linker_sha256: str,
) -> str:
    """Computes canonical RFC-8785 JCS SHA-256 root over all 5 harmonized leaves (wire-identical to `epoch_seal_verifier.py`)."""
    _assert_sha256_hex(leaf_c1_ontology_and_lexicon_sha256, "leaf_c1_ontology_and_lexicon_sha256")
    _assert_sha256_hex(leaf_c2_safety_and_packs_sha256, "leaf_c2_safety_and_packs_sha256")
    _assert_sha256_hex(leaf_c3_joins_skills_and_vectors_sha256, "leaf_c3_joins_skills_and_vectors_sha256")
    _assert_sha256_hex(leaf_c4_policies_and_lenses_sha256, "leaf_c4_policies_and_lenses_sha256")
    _assert_sha256_hex(leaf_c5_crucible_and_linker_sha256, "leaf_c5_crucible_and_linker_sha256")
    canonical_bytes = json.dumps(
        {
            "leaf_crucible_sha256": leaf_c5_crucible_and_linker_sha256,
            "leaf_ont_sha256": leaf_c1_ontology_and_lexicon_sha256,
            "leaf_policy_sha256": leaf_c2_safety_and_packs_sha256,
            "leaf_pref_val_sha256": leaf_c4_policies_and_lenses_sha256,
            "leaf_workflow_sha256": leaf_c3_joins_skills_and_vectors_sha256,
        },
        separators=(",", ":"),
        sort_keys=True,
        ensure_ascii=True,
    ).encode("utf-8")
    return hashlib.sha256(canonical_bytes).hexdigest()


@dataclass(frozen=True, slots=True)
class FiveLeafMerkleBundleSeal:
    """Canonical cross-plane 5-Leaf Merkle & Ed25519 seal envelope (`Compile_CLI == Compile_Live`)."""

    schema_version: str
    tenant_id: str
    cartridge_epoch_id: str
    source_build_id: str
    activation_seq: int
    environment_issuer_id: str
    leaf_c1_ontology_and_lexicon_sha256: str
    leaf_c2_safety_and_packs_sha256: str
    leaf_c3_joins_skills_and_vectors_sha256: str
    leaf_c4_policies_and_lenses_sha256: str
    leaf_c5_crucible_and_linker_sha256: str
    epoch_merkle_root_sha256: str
    embedding_space_id: str
    notary_key_id: str
    notary_ed25519_sig_hex: str
    committed_wal_lsn: str

    def __post_init__(self) -> None:
        if self.schema_version != FIVE_LEAF_SEAL_SCHEMA_VERSION:
            raise ValueError(f"UNSUPPORTED_SEAL_SCHEMA_VERSION:{self.schema_version}")
        _assert_pattern(self.tenant_id, _UUID_LOWER_RE, "tenant_id")
        _assert_pattern(self.cartridge_epoch_id, _EPOCH_ID_RE, "cartridge_epoch_id")
        _assert_pattern(self.source_build_id, _UUID_LOWER_RE, "source_build_id")
        _assert_non_bool_int(self.activation_seq, "activation_seq", minimum=1, maximum=MAX_ACTIVATION_SEQ)
        _assert_pattern(self.environment_issuer_id, _ISSUER_OR_KEY_ID_RE, "environment_issuer_id")
        _assert_sha256_hex(self.leaf_c1_ontology_and_lexicon_sha256, "leaf_c1_ontology_and_lexicon_sha256")
        _assert_sha256_hex(self.leaf_c2_safety_and_packs_sha256, "leaf_c2_safety_and_packs_sha256")
        _assert_sha256_hex(self.leaf_c3_joins_skills_and_vectors_sha256, "leaf_c3_joins_skills_and_vectors_sha256")
        _assert_sha256_hex(self.leaf_c4_policies_and_lenses_sha256, "leaf_c4_policies_and_lenses_sha256")
        _assert_sha256_hex(self.leaf_c5_crucible_and_linker_sha256, "leaf_c5_crucible_and_linker_sha256")
        _assert_sha256_hex(self.epoch_merkle_root_sha256, "epoch_merkle_root_sha256")
        _assert_sealed_embedding_space_id(self.embedding_space_id, "embedding_space_id")
        _assert_pattern(self.notary_key_id, _ISSUER_OR_KEY_ID_RE, "notary_key_id")
        _assert_pattern(self.notary_ed25519_sig_hex, _HEX_128_RE, "notary_ed25519_sig_hex")
        if hmac.compare_digest(self.notary_ed25519_sig_hex[:64], self.notary_ed25519_sig_hex[64:]):
            raise ValueError("SEAL_SIGNATURE_DOUBLED_SHA256_FORBIDDEN")
        _assert_canonical_wal_lsn(self.committed_wal_lsn, "committed_wal_lsn")
        expected_root = compute_five_leaf_merkle_root(
            leaf_c1_ontology_and_lexicon_sha256=self.leaf_c1_ontology_and_lexicon_sha256,
            leaf_c2_safety_and_packs_sha256=self.leaf_c2_safety_and_packs_sha256,
            leaf_c3_joins_skills_and_vectors_sha256=self.leaf_c3_joins_skills_and_vectors_sha256,
            leaf_c4_policies_and_lenses_sha256=self.leaf_c4_policies_and_lenses_sha256,
            leaf_c5_crucible_and_linker_sha256=self.leaf_c5_crucible_and_linker_sha256,
        )
        if not hmac.compare_digest(self.epoch_merkle_root_sha256, expected_root):
            raise ValueError("SEAL_MERKLE_ROOT_MISMATCH_WITH_LEAVES")


@dataclass(frozen=True, slots=True)
class Regime6PartitionCutoverReceipt:
    """Immutable proof of populate-before-index-before-attach Regime 6 cutover and post-DML WAL LSN."""

    schema_version: str
    tenant_id: str
    epoch_id: str
    cartridge_epoch_sha: str
    chunks_partition_name: str
    synonyms_partition_name: str
    populated_chunk_count: int
    populated_synonym_count: int
    hnsw_index_built_before_attach: bool
    gin_index_built_before_attach: bool
    staging_pk_enforced_before_insert: bool
    worm_bundle_verified_before_attach: bool
    worm_bundle_sha256: str
    committed_wal_lsn: str
    revocation_mode_applied_to_prior: EpochRevocationMode | None = None

    def __post_init__(self) -> None:
        if self.schema_version != REGIME6_CUTOVER_RECEIPT_SCHEMA_VERSION:
            raise ValueError(f"UNSUPPORTED_CUTOVER_RECEIPT_SCHEMA:{self.schema_version}")
        _assert_pattern(self.tenant_id, _UUID_LOWER_RE, "tenant_id")
        _assert_pattern(self.epoch_id, _UUID_LOWER_RE, "epoch_id")
        _assert_sha256_hex(self.cartridge_epoch_sha, "cartridge_epoch_sha")
        _assert_pattern(self.chunks_partition_name, _CHUNKS_PART_RE, "chunks_partition_name")
        _assert_pattern(self.synonyms_partition_name, _SYNONYMS_PART_RE, "synonyms_partition_name")
        expected_suffix = self.cartridge_epoch_sha[:24]
        if not self.chunks_partition_name.endswith(expected_suffix) or not self.synonyms_partition_name.endswith(
            expected_suffix
        ):
            raise ValueError("PARTITION_NAME_SUFFIX_MISMATCH_EPOCH_SHA")
        _assert_non_bool_int(
            self.populated_chunk_count, "populated_chunk_count", minimum=0, maximum=MAX_POPULATED_REGIME6_ROWS
        )
        _assert_non_bool_int(
            self.populated_synonym_count, "populated_synonym_count", minimum=0, maximum=MAX_POPULATED_REGIME6_ROWS
        )
        for flag_name, flag_val in (
            ("hnsw_index_built_before_attach", self.hnsw_index_built_before_attach),
            ("gin_index_built_before_attach", self.gin_index_built_before_attach),
            ("staging_pk_enforced_before_insert", self.staging_pk_enforced_before_insert),
            ("worm_bundle_verified_before_attach", self.worm_bundle_verified_before_attach),
        ):
            if flag_val is not True:
                raise ValueError(f"WRITE_AHEAD_PRECONDITION_UNSATISFIED:{flag_name}")
        _assert_sha256_hex(self.worm_bundle_sha256, "worm_bundle_sha256")
        if hmac.compare_digest(self.worm_bundle_sha256, self.cartridge_epoch_sha):
            raise ValueError("WORM_BUNDLE_SHA_MUST_NOT_EQUAL_MERKLE_ROOT_PLACEHOLDER")
        _assert_canonical_wal_lsn(self.committed_wal_lsn, "committed_wal_lsn")
        if self.revocation_mode_applied_to_prior is not None:
            if isinstance(self.revocation_mode_applied_to_prior, str) and not isinstance(
                self.revocation_mode_applied_to_prior, EpochRevocationMode
            ):
                try:
                    coerced = EpochRevocationMode(self.revocation_mode_applied_to_prior)
                except ValueError as exc:
                    raise ValueError("INVALID_EPOCH_REVOCATION_MODE") from exc
                object.__setattr__(self, "revocation_mode_applied_to_prior", coerced)
            elif not isinstance(self.revocation_mode_applied_to_prior, EpochRevocationMode):
                raise ValueError("INVALID_EPOCH_REVOCATION_MODE")


@dataclass(frozen=True, slots=True)
class CanonicalAssemblyInput:
    """Single immutable input envelope accepted by `CartridgeAssemblyUseCase` across CLI, PG16, Onboard & Studio."""

    tenant_id: TenantId
    source_build_id: str
    cartridge_epoch_id: str
    activation_seq: int
    issuer_settings: SupplyIssuerSettings
    embedding_contract: EmbeddingSpaceContract
    bound_vertical_packs: tuple[StratumBetaPackPin, ...]
    linker_report: StaticCartridgeLinkerReportDto
    families_ontology_json_bytes: bytes
    lexical_synonym_graph_json_bytes: bytes
    oem_tuples_and_edges_jcs_bytes: bytes
    runtime_policies_json_bytes: bytes
    lowered_safety_drg_asts_jcs_bytes: bytes
    pt_envelopes_and_corrosion_jcs_bytes: bytes
    ratified_safety_overlays_jcs_bytes: bytes
    vectors_fp32_bytes: bytes
    skill_entries_by_path: tuple[tuple[str, bytes], ...]
    joins_obsolescence_and_formulas_jcs_bytes: bytes
    band_b_policies_and_preferences_jcs_bytes: bytes
    market_lenses_and_stationery_jcs_bytes: bytes
    evaluation_split_manifest_json_bytes: bytes
    canary_receipt_sha256_or_e0_sentinel: str
    prior_epoch_revocation_mode: EpochRevocationMode = EpochRevocationMode.SUPERSEDED_NORMAL

    def __post_init__(self) -> None:
        if not isinstance(self.tenant_id, TenantId):
            raise ValueError("INVALID_TENANT_ID_TYPE")
        _assert_pattern(self.source_build_id, _UUID_LOWER_RE, "source_build_id")
        _assert_pattern(self.cartridge_epoch_id, _EPOCH_ID_RE, "cartridge_epoch_id")
        _assert_non_bool_int(self.activation_seq, "activation_seq", minimum=1, maximum=MAX_ACTIVATION_SEQ)
        if not isinstance(self.issuer_settings, SupplyIssuerSettings):
            raise ValueError("INVALID_ISSUER_SETTINGS_TYPE")
        if not isinstance(self.embedding_contract, EmbeddingSpaceContract):
            raise ValueError("INVALID_EMBEDDING_CONTRACT_TYPE")
        if (
            not isinstance(self.bound_vertical_packs, tuple)
            or not self.bound_vertical_packs
            or not all(isinstance(pin, StratumBetaPackPin) for pin in self.bound_vertical_packs)
        ):
            raise ValueError("ASSEMBLY_REQUIRES_AT_LEAST_ONE_SIGNED_VERTICAL_PACK")
        if not isinstance(self.linker_report, StaticCartridgeLinkerReportDto):
            raise ValueError("INVALID_LINKER_REPORT_TYPE")
        if not self.linker_report.all_gates_c1_to_c15_passed:
            raise ValueError("ASSEMBLY_BLOCKED_LINKER_C1_C15_FAILED")
        if self.linker_report.tenant_id != self.tenant_id.value:
            raise ValueError("ASSEMBLY_LINKER_REPORT_TENANT_MISMATCH")
        if str(self.linker_report.build_id) != self.source_build_id:
            raise ValueError("ASSEMBLY_LINKER_REPORT_BUILD_MISMATCH")
        for payload_field_name, payload_val in (
            ("families_ontology_json_bytes", self.families_ontology_json_bytes),
            ("lexical_synonym_graph_json_bytes", self.lexical_synonym_graph_json_bytes),
            ("oem_tuples_and_edges_jcs_bytes", self.oem_tuples_and_edges_jcs_bytes),
            ("runtime_policies_json_bytes", self.runtime_policies_json_bytes),
            ("lowered_safety_drg_asts_jcs_bytes", self.lowered_safety_drg_asts_jcs_bytes),
            ("pt_envelopes_and_corrosion_jcs_bytes", self.pt_envelopes_and_corrosion_jcs_bytes),
            ("ratified_safety_overlays_jcs_bytes", self.ratified_safety_overlays_jcs_bytes),
            ("vectors_fp32_bytes", self.vectors_fp32_bytes),
            ("joins_obsolescence_and_formulas_jcs_bytes", self.joins_obsolescence_and_formulas_jcs_bytes),
            ("band_b_policies_and_preferences_jcs_bytes", self.band_b_policies_and_preferences_jcs_bytes),
            ("market_lenses_and_stationery_jcs_bytes", self.market_lenses_and_stationery_jcs_bytes),
            ("evaluation_split_manifest_json_bytes", self.evaluation_split_manifest_json_bytes),
        ):
            _assert_strict_bytes(payload_val, payload_field_name)
        _assert_strict_skill_entries(self.skill_entries_by_path, "skill_entries_by_path")
        if not isinstance(self.canary_receipt_sha256_or_e0_sentinel, str) or not (
            self.canary_receipt_sha256_or_e0_sentinel == "E0_COLD_START_BOOTSTRAP_SENTINEL"
            or _HEX_64_RE.fullmatch(self.canary_receipt_sha256_or_e0_sentinel)
        ):
            raise ValueError("INVALID_CANARY_RECEIPT_OR_E0_SENTINEL")
        if not isinstance(self.prior_epoch_revocation_mode, EpochRevocationMode):
            raise ValueError("INVALID_EPOCH_REVOCATION_MODE")


@dataclass(frozen=True, slots=True)
class CanonicalAssemblyResult:
    """Bit-identical output emitted by `CartridgeAssemblyUseCase` for live PG16 promotion and CLI `--export-snapshot`."""

    seal: FiveLeafMerkleBundleSeal
    skills_fold_receipt: SkillsMerkleFoldReceipt
    ordered_archive_entries: tuple[tuple[str, bytes], ...]
    worm_bundle_sha256: str
    worm_bundle_bytes: bytes
    pinned_lockfile_json_bytes: bytes
    retrieval_weight_profile: RetrievalChannelWeightProfile
    cutover_receipt: Regime6PartitionCutoverReceipt | None = None
    blocking_diagnostics: tuple[CompilerDiagnosticProposalDto, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.seal, FiveLeafMerkleBundleSeal):
            raise ValueError("INVALID_SEAL_TYPE")
        if not isinstance(self.skills_fold_receipt, SkillsMerkleFoldReceipt):
            raise ValueError("INVALID_SKILLS_FOLD_RECEIPT_TYPE")
        if not isinstance(self.retrieval_weight_profile, RetrievalChannelWeightProfile):
            raise ValueError("INVALID_RETRIEVAL_WEIGHT_PROFILE_TYPE")
        if self.cutover_receipt is not None and not isinstance(self.cutover_receipt, Regime6PartitionCutoverReceipt):
            raise ValueError("INVALID_CUTOVER_RECEIPT_TYPE")
        if not isinstance(self.blocking_diagnostics, tuple) or not all(
            isinstance(diag, CompilerDiagnosticProposalDto) for diag in self.blocking_diagnostics
        ):
            raise ValueError("INVALID_BLOCKING_DIAGNOSTICS_TYPE")
        if self.blocking_diagnostics:
            raise ValueError("CANONICAL_ASSEMBLY_RESULT_MUST_HAVE_ZERO_BLOCKING_DIAGNOSTICS")
        _assert_strict_bytes(self.worm_bundle_bytes, "worm_bundle_bytes")
        _assert_strict_bytes(self.pinned_lockfile_json_bytes, "pinned_lockfile_json_bytes")
        if not isinstance(self.ordered_archive_entries, tuple):
            raise ValueError("INVALID_IMMUTABLE_TUPLE:ordered_archive_entries")
        for entry in self.ordered_archive_entries:
            if (
                not isinstance(entry, tuple)
                or len(entry) != 2
                or not isinstance(entry[0], str)
                or type(entry[1]) is not bytes
            ):
                raise ValueError("INVALID_ARCHIVE_ENTRY_PAIR:ordered_archive_entries")
        validate_tar_zst_member_allowlist(tuple(path for path, _ in self.ordered_archive_entries))
        entries_map = dict(self.ordered_archive_entries)
        if hmac.compare_digest(entries_map["MANIFEST.sig.json"], entries_map["merkle_seal.json"]):
            raise ValueError("MANIFEST_SIG_AND_MERKLE_SEAL_MUST_BE_DISTINCT_JSON_DOCS")
        _assert_sha256_hex(self.worm_bundle_sha256, "worm_bundle_sha256")
        if hmac.compare_digest(self.worm_bundle_sha256, self.seal.epoch_merkle_root_sha256):
            raise ValueError("WORM_BUNDLE_SHA_MUST_NOT_EQUAL_MERKLE_ROOT_PLACEHOLDER")
        if not hmac.compare_digest(hashlib.sha256(self.worm_bundle_bytes).hexdigest(), self.worm_bundle_sha256):
            raise ValueError("WORM_BUNDLE_BYTES_SHA256_MISMATCH")
        if len(self.pinned_lockfile_json_bytes) == 0 or len(self.pinned_lockfile_json_bytes) > MAX_PINNED_LOCKFILE_BYTES:
            raise ValueError("PINNED_LOCKFILE_EXCEEDS_2048_BYTE_BUDGET")


def validate_tar_zst_member_allowlist(entry_paths_in_order: tuple[str, ...]) -> tuple[str, ...]:
    """Enforces closed 7-file allowlist, `MANIFEST.sig.json` at index `0`, and `\\A...\\Z` ASCII skill fence (`P-44`)."""
    if not isinstance(entry_paths_in_order, tuple) or not entry_paths_in_order:
        raise ValueError("BUNDLE_EMPTY_ARCHIVE")
    if entry_paths_in_order[0] != "MANIFEST.sig.json":
        raise ValueError(f"ARCHIVE_ENTRY_0_MUST_BE_MANIFEST_SIG_JSON:{entry_paths_in_order[0]}")
    allowed_core = frozenset(CANONICAL_ARCHIVE_ENTRY_PATHS)
    seen: set[str] = set()
    for member_path in entry_paths_in_order:
        if not isinstance(member_path, str):
            raise ValueError("ARCHIVE_MEMBER_NON_STRING")
        if ".." in member_path or member_path.startswith("/") or "\\" in member_path or "\x00" in member_path:
            raise ValueError(f"ARCHIVE_PATH_TRAVERSAL_BLOCKED:{member_path!r}")
        if member_path not in allowed_core and not CANONICAL_SKILL_ENTRY_RE.fullmatch(member_path):
            raise ValueError(f"ARCHIVE_UNEXPECTED_ENTRY_BLOCKED:{member_path!r}")
        if member_path in seen:
            raise ValueError(f"ARCHIVE_DUPLICATE_ENTRY_BLOCKED:{member_path!r}")
        seen.add(member_path)
    missing = sorted(allowed_core - seen)
    if missing:
        raise ValueError(f"ARCHIVE_MISSING_REQUIRED_ENTRIES:{','.join(missing)}")
    return entry_paths_in_order


def compute_skills_merkle_fold_receipt(
    *,
    vectors_fp32_bytes: bytes,
    skill_entries_by_path: tuple[tuple[str, bytes], ...],
    joins_obsolescence_and_formulas_sha256: str | None = None,
) -> SkillsMerkleFoldReceipt:
    """Folds `vectors_fp32.bin` + sorted `skills/*` + optional joins/obsolescence/formulas digest into `Leaf C3`."""
    _assert_strict_bytes(vectors_fp32_bytes, "vectors_fp32_bytes")
    _assert_strict_skill_entries(skill_entries_by_path, "skill_entries_by_path")
    vectors_sha = hashlib.sha256(vectors_fp32_bytes).hexdigest()
    if joins_obsolescence_and_formulas_sha256 is not None:
        _assert_sha256_hex(joins_obsolescence_and_formulas_sha256, "joins_obsolescence_and_formulas_sha256")
    validated_pairs = sorted(skill_entries_by_path, key=lambda item: item[0])
    ordered_paths = tuple(rel_path for rel_path, _ in validated_pairs)
    skills_sha: str | None = None
    if validated_pairs:
        digest_map = {rel_path: hashlib.sha256(payload).hexdigest() for rel_path, payload in validated_pairs}
        canonical_skills_json = json.dumps(digest_map, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")
        skills_sha = hashlib.sha256(canonical_skills_json).hexdigest()
    if joins_obsolescence_and_formulas_sha256 is None:
        folded_sha = vectors_sha if skills_sha is None else hashlib.sha256(f"{vectors_sha}:{skills_sha}".encode("ascii")).hexdigest()
    else:
        canonical_c3 = json.dumps(
            {
                "joins_obsolescence_and_formulas_sha256": joins_obsolescence_and_formulas_sha256,
                "skills_manifest_sha256": skills_sha,
                "vectors_sha256": vectors_sha,
            },
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=True,
        ).encode("utf-8")
        folded_sha = hashlib.sha256(canonical_c3).hexdigest()
    return SkillsMerkleFoldReceipt(
        vectors_sha256=vectors_sha,
        skills_manifest_sha256=skills_sha,
        folded_leaf_workflow_sha256=folded_sha,
        skill_entry_paths=ordered_paths,
        skill_entry_count=len(ordered_paths),
        joins_obsolescence_and_formulas_sha256=joins_obsolescence_and_formulas_sha256,
    )


def verify_merkle_seal_recomputed_against_leaves(
    *,
    seal: FiveLeafMerkleBundleSeal,
    recomputed_leaf_c1_sha256: str,
    recomputed_leaf_c2_sha256: str,
    recomputed_leaf_c3_sha256: str,
    recomputed_leaf_c4_sha256: str,
    recomputed_leaf_c5_sha256: str,
    expected_authoritative_root_sha256: str,
    expected_tenant_id: str,
    expected_environment_issuer_id: str,
) -> str:
    """Non-tautological constant-time verifier comparing raw recomputed leaves against seal AND external PG16/lockfile root."""
    if not isinstance(seal, FiveLeafMerkleBundleSeal):
        raise ValueError("INVALID_SEAL_TYPE")
    _assert_sha256_hex(expected_authoritative_root_sha256, "expected_authoritative_root_sha256")
    _assert_pattern(expected_tenant_id, _UUID_LOWER_RE, "expected_tenant_id")
    _assert_pattern(expected_environment_issuer_id, _ISSUER_OR_KEY_ID_RE, "expected_environment_issuer_id")
    if not hmac.compare_digest(seal.tenant_id, expected_tenant_id):
        raise PermissionError("LINK2_CROSS_TENANT_SEAL_REPLAY_BLOCKED")
    if not hmac.compare_digest(seal.environment_issuer_id, expected_environment_issuer_id):
        raise PermissionError("LINK2_CROSS_ENVIRONMENT_ISSUER_REPLAY_BLOCKED")
    leaf_pairs: tuple[tuple[str, str, str], ...] = (
        ("C1", recomputed_leaf_c1_sha256, seal.leaf_c1_ontology_and_lexicon_sha256),
        ("C2", recomputed_leaf_c2_sha256, seal.leaf_c2_safety_and_packs_sha256),
        ("C3", recomputed_leaf_c3_sha256, seal.leaf_c3_joins_skills_and_vectors_sha256),
        ("C4", recomputed_leaf_c4_sha256, seal.leaf_c4_policies_and_lenses_sha256),
        ("C5", recomputed_leaf_c5_sha256, seal.leaf_c5_crucible_and_linker_sha256),
    )
    for leaf_label, actual_hex, sealed_hex in leaf_pairs:
        _assert_sha256_hex(actual_hex, f"recomputed_leaf_{leaf_label.lower()}_sha256")
        if not hmac.compare_digest(actual_hex, sealed_hex):
            raise PermissionError(f"MERKLE_LEAF_DIGEST_MISMATCH:{leaf_label}")
    recomputed_root = compute_five_leaf_merkle_root(
        leaf_c1_ontology_and_lexicon_sha256=recomputed_leaf_c1_sha256,
        leaf_c2_safety_and_packs_sha256=recomputed_leaf_c2_sha256,
        leaf_c3_joins_skills_and_vectors_sha256=recomputed_leaf_c3_sha256,
        leaf_c4_policies_and_lenses_sha256=recomputed_leaf_c4_sha256,
        leaf_c5_crucible_and_linker_sha256=recomputed_leaf_c5_sha256,
    )
    if not hmac.compare_digest(recomputed_root, seal.epoch_merkle_root_sha256):
        raise PermissionError("MERKLE_ROOT_SEAL_MISMATCH")
    if not hmac.compare_digest(recomputed_root, expected_authoritative_root_sha256):
        raise PermissionError("MERKLE_ROOT_AUTHORITATIVE_MISMATCH")
    return recomputed_root


__all__: tuple[str, ...] = (
    "CANONICAL_ARCHIVE_ENTRY_PATHS",
    "CANONICAL_EMBEDDING_DIMENSIONS",
    "CANONICAL_SKILL_ENTRY_RE",
    "CanonicalAssemblyInput",
    "CanonicalAssemblyResult",
    "EmbeddingSpaceContract",
    "EpochRevocationMode",
    "FIVE_LEAF_SEAL_SCHEMA_VERSION",
    "FiveLeafMerkleBundleSeal",
    "MAX_ACTIVATION_SEQ",
    "MAX_PINNED_LOCKFILE_BYTES",
    "MAX_POPULATED_REGIME6_ROWS",
    "REGIME6_CUTOVER_RECEIPT_SCHEMA_VERSION",
    "Regime6PartitionCutoverReceipt",
    "RetrievalChannelWeightProfile",
    "SkillsMerkleFoldReceipt",
    "SupplyIssuerSettings",
    "compute_five_leaf_merkle_root",
    "compute_skills_merkle_fold_receipt",
    "validate_tar_zst_member_allowlist",
    "verify_merkle_seal_recomputed_against_leaves",
)

"""Driven Adapters for CartridgeRegistryPort, DualGraphRetrievalPort & CartridgeBundleArchivePort."""

from __future__ import annotations

from src.adapters.driven.cartridge_store.azure_foundry_embedding_adapter import (
    AzureFoundryEmbeddingBatchAdapter,
    compute_sealed_embedding_space_id,
    normalize_decimal_vector_l2,
    pack_decimal_vectors_to_fp32_le_wire,
    unpack_fp32_le_wire_to_decimals,
)
from src.adapters.driven.cartridge_store.bundle_archive_adapter import (
    CartridgeBundleArchiveAdapter,
    LocalMmapBundleRetrievalAdapter,
    MountedWarmBundleSlot,
    derive_ed25519_keypair_hex,
    pack_vectors_fp32_le,
    sign_epoch_seal_envelope,
    verify_ed25519_raw,
)
from src.adapters.driven.cartridge_store.catalog_cartridge_adapter import (
    CatalogCartridgeRegistryAdapter,
    TenantCartridgeRegistryAdapter,
    compute_hashed_dense_vector,
    discover_active_cartridge_dir,
    scoped_tenant_substrate,
    tokenize_for_retrieval,
)
from src.adapters.driven.cartridge_store.pg_partition_retrieval_adapter import (
    DirectPort5432Regime6PartitionHydrator,
    PostgresPartitionRetrievalAdapter,
)

__all__ = [
    "AzureFoundryEmbeddingBatchAdapter",
    "CartridgeBundleArchiveAdapter",
    "CatalogCartridgeRegistryAdapter",
    "DirectPort5432Regime6PartitionHydrator",
    "LocalMmapBundleRetrievalAdapter",
    "MountedWarmBundleSlot",
    "PostgresPartitionRetrievalAdapter",
    "TenantCartridgeRegistryAdapter",
    "compute_hashed_dense_vector",
    "compute_sealed_embedding_space_id",
    "derive_ed25519_keypair_hex",
    "discover_active_cartridge_dir",
    "normalize_decimal_vector_l2",
    "pack_decimal_vectors_to_fp32_le_wire",
    "pack_vectors_fp32_le",
    "scoped_tenant_substrate",
    "sign_epoch_seal_envelope",
    "tokenize_for_retrieval",
    "unpack_fp32_le_wire_to_decimals",
    "verify_ed25519_raw",
]

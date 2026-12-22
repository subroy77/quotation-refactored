# CR-047 — Assemble a cartridge pack

- **Kind:** capability
- **Proposed name:** Validate a pack
- **Goal:** Assemble a knowledge cartridge into a deterministic, content-addressed bundle (Merkle-sealed `.tar.zst`) and verify a mounted bundle against its sealed epoch.
- **Non-goals:** Activating the epoch as live (CR-022); authoring the content (CR-021).
- **Observed input and output:** In: a sealed epoch's content. Out: a deterministic `.tar.zst` bundle with a 5-leaf Merkle seal + a non-tautological two-link verification result.
- **Evidence:** `src/core/use_cases/catalog_stewardship/cartridge_assembly_use_case.py` (Q-SS-51) — `assemble_and_seal_epoch`, `export_deterministic_snapshot`, `verify_mounted_bundle_against_epoch`, `persist_worm_bundle_to_blob_vault_async`; `cartridges/techtrol/merkle_seal.json`.
- **Code quality verdict:** reuse — deterministic, Merkle-sealed, zero-adapter bundle assembly is exactly the "versioned and packaged" cartridge intent (microkernel + cartridges), and is cleanly isolated. Strong candidate.
- **Nearest entry in CAPABILITY_MAP.md:** config/04 (Validate a pack) — proposed baseline.
- **New terms:** cartridge bundle; Merkle seal; deterministic snapshot; two-link verification. LEXICON has Product pack, Configuration version.

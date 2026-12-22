# CR-038 — Join cross-slice ontology

- **Kind:** capability
- **Proposed name:** Project the knowledge graph
- **Goal:** Propose, confirm and revoke typed join edges between catalogue slices/families, with a dry-run and dual-key revocation, so the knowledge graph projects consistent relations.
- **Non-goals:** Retrieval (CR-037); grammar compilation (CR-016).
- **Observed input and output:** In: candidate join edges across slices. Out: confirmed/revoked graph edges, WORM-notarised; dry-run preview. Dual-key (Z1) revocation.
- **Evidence:** `src/core/use_cases/catalog_stewardship/cross_slice_join_lifecycle_use_case.py` (Q-SS-49) — `dry_run_cross_slice_join_async`, `propose_cross_slice_join_async`, `confirm_cross_slice_join_async`, `revoke_cross_slice_join_async`; `contexts/.../ontology_and_morphology/cross_pdf_grafting.py`.
- **Code quality verdict:** adapt — propose→confirm→revoke with dual-key control is a governance-clean lifecycle and reusable; confirm whether "cross-slice join" is a genuine Techtrol need or incidental to this attempt's catalogue model.
- **Nearest entry in CAPABILITY_MAP.md:** knowledge/01 (Project the knowledge graph) — proposed baseline.
- **New terms:** cross-slice join; cross-PDF grafting; dual-key revocation. LEXICON has Knowledge graph.

# CR-017 — Synthesize a configuration

- **Kind:** capability
- **Proposed name:** Configure a line item
- **Goal:** Given a requirement cluster and a family grammar, synthesize a valid characteristic-value selection (a model code) within constraints, using counterexample-guided refinement.
- **Non-goals:** Compiling the grammar (CR-016); validating a finished code (CR-018); engineering safety checks (CR-023..026), though the engine currently calls them inline.
- **Observed input and output:** In: `LiftedClusterProposal`, `FamilyOntologySchema`, `FluidMaterialCompatibilityRule[]`, ontology `edges`, grammar slots, decision-table escape rules. Out: a synthesized cluster configuration. (Entry method takes ~20 parameters — see note.)
- **Evidence:** `src/core/systems/configuration_synthesis_engine.py` (1,333 lines) — `synthesize_cluster`, `LiftedClusterProposal`, `CognitiveAttentionPolicy`, `PrefixInvariantAttentionFrame`.
- **Code quality verdict:** adapt — the CEGAR synthesis core is powerful and float-free, but `synthesize_cluster`'s ~20-argument signature folds configuration, compatibility, PT/ATEX breach and cross-slice joins into one call; decompose into a thin configure verb that depends on the checks (CR-023..026) via ports.
- **Nearest entry in CAPABILITY_MAP.md:** configuration/02 (Configure a line item) — proposed baseline.
- **New terms:** CEGAR (counterexample-guided synthesis); attention frame; lifted cluster proposal. Not in LEXICON.

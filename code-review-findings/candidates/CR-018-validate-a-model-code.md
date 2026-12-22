# CR-018 — Validate a model code

- **Kind:** capability
- **Proposed name:** Validate a model code
- **Goal:** Check that a model code is well-formed against its family grammar and that its characteristic values satisfy the family's constraints.
- **Non-goals:** Normalising a raw string (CR-007); synthesizing a code from requirements (CR-017).
- **Observed input and output:** In: a model code + family grammar AST. Out: valid/invalid with the failing slot/constraint. Uses the morphology AST.
- **Evidence:** `src/core/contexts/catalog_stewardship/ontology_and_morphology/morphology_ast.py`; `src/core/systems/catalog_ontology_engine.py` (slot/value resolution); constraint evaluation via `catalog_ontology_engine.evaluate` (predicate AST).
- **Code quality verdict:** reuse/adapt — validation reuses the same grammar AST as CR-016/017; expose as its own verb so the UI and the synthesizer share one validator.
- **Nearest entry in CAPABILITY_MAP.md:** configuration/03 (Validate a model code) — proposed baseline.
- **New terms:** morphology AST; predicate AST. Not in LEXICON.

# CR-067 — Prove product-space coverage

- **Provenance (old code):**
  - Callers (path → function): `src/core/use_cases/catalog_stewardship/safety_standards_use_case.py`.
  - Real Techtrol data: proves coverage over a compiled family's option space (`cartridges/techtrol/families_ontology.json`); no shipped example run.
  - Tests / fixtures: none.
  - Source each rule cites: internal coverage/discriminator rule (no dead options, graphic-chute Gate G2); no external standard.
- **Kind:** capability
- **Proposed name:** Validate a configuration version
- **Goal:** Prove that a compiled configuration model covers its product space — every reachable option combination resolves, with no co-printed discriminator gaps or dead options — before the model is released.
- **Non-goals:** Compiling the model (CR-016); configuring one line (CR-017).
- **Observed input and output:** In: a compiled family grammar/option space. Out: a coverage proof or the uncovered region. Pure Ring-2 prover.
- **Evidence:** `src/core/contexts/catalog_stewardship/safety_engineering/product_space_coverage_prover.py` — co-printed discriminator + Gate G2 coverage prover.
- **Code quality verdict:** reuse — a coverage/completeness prover is exactly the release-time invariant a configuration model needs; strong fit for validating a configuration version.
- **Nearest entry in CAPABILITY_MAP.md:** config/04 (Validate a configuration version); proves catalogue/05 output.
- **New terms:** product-space coverage; co-printed discriminator; dead option; Gate G2. Not in LEXICON.

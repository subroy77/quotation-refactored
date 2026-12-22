# CR-039 — Mine precedent

- **Kind:** capability
- **Proposed name:** Release for learning
- **Goal:** Mine closed/won cases as precedent (dialect candidates, brochure-gap tickets) behind a masked airlock, so past quotes inform future ones without leaking competing data.
- **Non-goals:** Measuring accuracy (CR-040); canary promotion of an epoch (part of CR-022).
- **Observed input and output:** In: closed cases + holdout manifest. Out: reviewed precedent candidates; candidate-build evaluated against an airlocked holdout.
- **Evidence:** `src/core/use_cases/catalog_stewardship/precedent_and_canary_use_case.py` (1,202 lines) — `run_dev55_precedent_miner`, `review_dialect_candidate`, `evaluate_candidate_build_against_airlocked_holdout`; `contexts/.../epoch_release/precedent_mining_airlock.py`.
- **Code quality verdict:** adapt — the masked-airlock precedent mining enforces the information barrier (a core governance intent) and is reusable in shape; the "DEV-55 / canary / crucible" naming is heavy and the use case oversized.
- **Nearest entry in CAPABILITY_MAP.md:** learning/04 (Release for learning) + knowledge (Historical quote) — proposed baselines.
- **New terms:** precedent airlock; holdout; dialect candidate. LEXICON has Historical quote, Learning release.

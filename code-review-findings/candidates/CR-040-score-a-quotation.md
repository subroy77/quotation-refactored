# CR-040 — Score a quotation

- **Kind:** capability
- **Proposed name:** Measure accuracy
- **Goal:** Score an agent-produced quotation against a ground-truth offer with a policy-parameterised, multi-warrant rubric, to measure accuracy for earned autonomy.
- **Non-goals:** Capturing a single correction; the autonomy grant decision itself.
- **Observed input and output:** In: `GroundTruthOfferAST` + the produced quote. Out: `CaseUATScorecard` / `MultiWarrantItemScorecard` (per-item scores). Zero-hardcode rubric (parameters injected), multiplicative gate.
- **Evidence:** `src/core/systems/quotation_evaluation_oracle.py` (496 lines) — `GroundTruthItemAST`, `GroundTruthOfferAST`, `MultiWarrantItemScorecard`, `CaseUATScorecard`; `src/core/systems/multiplicative_uat_gate.py`; fixtures `cartridges/techtrol/ground_truth_offers_ast.json`.
- **Code quality verdict:** reuse — a zero-hardcode, parameterised evaluation oracle plus shipped ground-truth fixtures is a strong foundation for the project's eval-first, accuracy-over-cost intent. Keep and build on.
- **Nearest entry in CAPABILITY_MAP.md:** learning/02 (Measure accuracy) — proposed baseline.
- **New terms:** multi-warrant scorecard; UAT oracle; multiplicative gate; ground-truth offer AST. LEXICON has Earned autonomy, Correction.

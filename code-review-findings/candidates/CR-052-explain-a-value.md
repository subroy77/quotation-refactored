# CR-052 — Explain a value

- **Provenance (old code):**
  - Callers (path → function): `src/core/use_cases/quotation/execute_copilot_turn_use_case.py`, `issue_frozen_quote_use_case.py`, `fork_quote_revision_use_case.py` (FactBoundProseGate before any prose reaches the buyer).
  - Real Techtrol data: runs on the receipts/citations assembled during a quote turn; no shipped example run.
  - Tests / fixtures: none.
  - Source each rule cites: internal grounding rule (every claim must cite an admitted receipt token); no external standard.
- **Kind:** capability
- **Proposed name:** Explain a value
- **Goal:** Verify that every sentence of agent-produced prose is bound to a cited, admitted source token — blocking ungrounded ("hallucinated") claims — and emit the grounded explanation.
- **Non-goals:** Producing the value itself; retrieval (CR-037).
- **Observed input and output:** In: generated prose + the receipt ground-truth tokens. Out: a pass/fail grounding verdict with the unbound tokens. Pure symbolic verifier, 0 LLM.
- **Evidence:** `src/core/systems/epistemic_glassbox_compiler.py` — `verify_fact_bound_prose`, `extract_grounded_tokens`, `extract_receipt_ground_truth_tokens`, `FactBoundProseGate`.
- **Code quality verdict:** reuse — a compact, LLM-free "no claim without a citation" gate; exactly the provenance/explainability primitive the project's accuracy-first intent needs.
- **Nearest entry in CAPABILITY_MAP.md:** knowledge/04 (Explain a value).
- **New terms:** fact-bound prose gate; grounded token; glassbox receipt. Not in LEXICON (LEXICON has Provenance).

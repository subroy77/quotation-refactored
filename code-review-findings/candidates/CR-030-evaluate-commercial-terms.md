# CR-030 — Evaluate commercial terms

- **Kind:** capability
- **Proposed name:** Apply standard terms
- **Goal:** Derive the warranty, tax routing (bill-to jurisdiction) and channel/agent-suppression terms for a quote from scope and party, deterministically.
- **Non-goals:** Pricing (CR-028); overriding a single term with a reason (a sibling verb).
- **Observed input and output:** In: scope + bill-to party + jurisdiction-neutral policy. Out: resolved warranty + GST/tax type + agent-suppression flags. Sole `v_terms` writer sub-evaluator.
- **Evidence:** `src/core/contexts/commercial_terms_risk/terms_policy_evaluator.py` ("Scope-Tailored Warranty, Bill-To Tax Routing & Agent Suppression", Q-DS-15/22).
- **Code quality verdict:** adapt — jurisdiction-neutral, deterministic term derivation is reusable and correctly parameterised (no hardcoded tax literals); split "determine tax type" out as its own verb (maps to pricing/02).
- **Nearest entry in CAPABILITY_MAP.md:** commercial/03 (Apply standard terms) + commercial/04 (Override a term); tax routing maps to pricing/02 (Determine tax type).
- **New terms:** bill-to tax routing; agent suppression. LEXICON has Standard terms, GST type, Term override.

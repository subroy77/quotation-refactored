# CR-025 — Check hazardous area

- **Kind:** capability
- **Proposed name:** Check hazardous area
- **Goal:** Decide whether an item's statutory certification (Ex / IBR etc.) dominates the required class for its area, and whether the evidence is valid and unexpired.
- **Non-goals:** P-T (CR-023); material (CR-024); issuing the quote.
- **Observed input and output:** In: required ignition class/atmosphere + held certificates with dates + a clock. Out: a dominance verdict + `60/30/0`-day expiry state. Symbolic poset dominance.
- **Evidence:** `src/core/contexts/catalog_stewardship/safety_engineering/statutory_cert_evaluator.py` ("Statutory Hypergraph, Ex/IBR Poset, 60/30/0-Day Expiry & DT-05") — `StatutoryPosetRuleset.group_dominates`, `epl_dominates`, `CertEvidenceState`.
- **Code quality verdict:** reuse/adapt — the poset-dominance + expiry logic is sound and reusable; verify the specific Ex/IBR groupings against current Indian statutory requirements with the product owner.
- **Nearest entry in CAPABILITY_MAP.md:** checks/03 (Check hazardous area) — proposed baseline.
- **New terms:** statutory poset; EPL dominance; equipment ignition class. Not in LEXICON.

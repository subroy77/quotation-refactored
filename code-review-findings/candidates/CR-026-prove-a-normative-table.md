# CR-026 — Prove a normative table

- **Kind:** capability
- **Proposed name:** Resolve the strictest requirement
- **Goal:** Validate normative standards tables (CSV/TSV) and prove that a resolved value does not weaken any applicable standard — returning a symbolic proof receipt.
- **Non-goals:** Importing/ratifying the standard pack (CR-027); the physical checks (CR-023..025).
- **Observed input and output:** In: parsed normative table sections + candidate values. Out: `NormativeSymbolicProofReceipt` (as JSON) or `NormativePhysicsInvariantViolationError`. Exact `Decimal`/int parsers, Ring-2 symbolic kernel.
- **Evidence:** `src/core/contexts/catalog_stewardship/safety_engineering/normative_table_prover.py` ("Symbolic Standards Validator, CSV/TSV Parser & Non-Weakening Safety Prover", FR-07) — `NormativeSymbolicProofReceipt`, `parse_exact_decimal`, `parse_strict_int`.
- **Code quality verdict:** reuse — a non-weakening prover with an explicit proof receipt is exactly the "resolve the strictest requirement, with provenance" verb; strong fit, add fixtures.
- **Nearest entry in CAPABILITY_MAP.md:** reference/03 (Resolve the strictest requirement) — proposed baseline.
- **New terms:** non-weakening proof; proof receipt; physics invariant. LEXICON has Normative pack, Normative conflict.

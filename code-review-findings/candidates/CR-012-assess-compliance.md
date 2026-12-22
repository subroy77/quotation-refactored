# CR-012 — Assess compliance

- **Kind:** capability
- **Proposed name:** Assess compliance
- **Goal:** Decide, per asked clause or required value, whether the offer complies, with a verdict, a counterexample when it does not, and a trace.
- **Non-goals:** Extracting clauses (CR-011); compiling the deviation schedule (CR-013).
- **Observed input and output:** In: required values/clauses + offered configuration + normalised units. Out: `VerdictState` per item with `CounterexampleKind` and a dimensional trace; `<15 ms` symbolic cone evaluator, 0 LLM calls.
- **Evidence:** `src/core/systems/specification_compliance_engine.py` (1,032 lines) — `DeonticModality`, `ComplianceRegime`, `VerdictState`, `evaluate_dimensional_rules_with_trace`, `normalize_pressure_to_bar` / `_temp_to_celsius` / `_length_to_mm`; writer `src/core/use_cases/quotation/deontic_compliance_mediator.py`.
- **Code quality verdict:** adapt — the pure symbolic engine (unit normalisation + traced verdicts + counterexamples, zero floats/LLM) is high quality and reusable; the `deontic_compliance_mediator` "sole v_compliance writer" wrapper is the over-centralised part to redo.
- **Nearest entry in CAPABILITY_MAP.md:** compliance/02 (Assess compliance) — proposed baseline.
- **New terms:** deontic modality; compliance regime; counterexample-guided (CEGAR) verdict; symbolic cone. Not in LEXICON.

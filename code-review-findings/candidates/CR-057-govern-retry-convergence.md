# CR-057 — Govern retry convergence

- **Provenance (old code):**
  - Callers (path → function): `src/core/use_cases/quotation/execute_copilot_turn_use_case.py` and `turn_mediator.py` (bounds re-entry/retry of a turn).
  - Real Techtrol data: governs retries of live quote turns; no shipped example.
  - Tests / fixtures: none.
  - Source each rule cites: internal well-founded-convergence discipline (Lyapunov/saga), no external standard.
- **Kind:** capability (cross-cutting concern)
- **Proposed name:** Govern retry convergence
- **Goal:** Bound how many times a turn/saga may re-enter before it must roll over, with a well-founded "fuel" measure that guarantees termination, and sign a rollover receipt chain.
- **Non-goals:** Cost-budget enforcement (CR-041); model routing (CR-042).
- **Observed input and output:** In: a loop origin + current step. Out: an allow/rollover decision + a signed rollover receipt; receipt-chain verification. Non-monetary, no floats.
- **Evidence:** `src/core/systems/technical_lyapunov_governor.py` — `max_fuel_for_origin`, `evaluate_reentry_step`, `should_trigger_generation_rollover`, `create_rollover_receipt`, `verify_rollover_receipt_chain`.
- **Code quality verdict:** reuse/adapt — a termination-guaranteeing retry governor is a sound reliability primitive (pairs with the model-routing concern's retry budget); the "Lyapunov/saga" naming is heavy but the logic is clean.
- **Nearest entry in CAPABILITY_MAP.md:** concern **Model routing** (`concerns/model-routing.md`, retry-budget facet); cross-cutting, not a domain capability.
- **New terms:** well-founded fuel; generation rollover; rollover receipt chain. Not in LEXICON.

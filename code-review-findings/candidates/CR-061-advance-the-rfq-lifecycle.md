# CR-061 — Advance the RFQ lifecycle

- **Provenance (old code):**
  - Callers (path → function): `src/core/contexts/proposal_closure/aggregates.py`; `src/core/use_cases/quotation/execute_copilot_turn_use_case.py`, `fork_quote_revision_use_case.py` (validate every state transition).
  - Real Techtrol data: drives the state of real quote cases; no shipped example run.
  - Tests / fixtures: none.
  - Source each rule cites: internal lifecycle statechart (S1–S10, S8 WORM pivot); Techtrol/project practice, no external standard.
- **Kind:** capability
- **Proposed name:** Close an RFQ
- **Goal:** Enforce the legal transitions of an RFQ/quote through its lifecycle statechart (Act I→II→S8 WORM pivot→Act III), rejecting illegal transitions and classifying pre-/post-issue revision regimes.
- **Non-goals:** Drafting (CR-031) or forking (CR-035) the content; issuing bytes (CR-034).
- **Observed input and output:** In: current state + requested transition. Out: allow/reject with the reason; pin-delta disposition for forks. Pure statechart.
- **Evidence:** `src/core/systems/quotation_lifecycle_engine.py` — `validate_transition`, `validate_in_flight_preemption`, `classify_pin_delta_disposition`, `fork_revision_slot_bound`.
- **Code quality verdict:** reuse/adapt — an explicit lifecycle statechart with a WORM pivot is a sound backbone for the Follow-up module; the "chronophysics" naming is heavy but the transitions are clean. Covers workflow/04 (close) and the state guard the whole flow needs.
- **Nearest entry in CAPABILITY_MAP.md:** workflow/04 (Close an RFQ); the statechart also guards quote/03 and approval/04.
- **New terms:** lifecycle statechart; S8 WORM pivot; in-flight preemption. Not in LEXICON.

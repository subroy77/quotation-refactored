# CR-031 — Execute a synthesis turn

- **Kind:** capability
- **Proposed name:** Draft a quote revision
- **Goal:** Run one stateless quotation synthesis turn that takes a case to a drafted quote revision, in fixed beats, ending in a notarised commit.
- **Non-goals:** Issuing/sealing (CR-034); forking a revision (CR-035); the per-step engines it calls (CR-012/017/028).
- **Observed input and output:** In: `canonical_case_id` + whole-quote aggregate state. Out: an updated `WholeQuoteAggregateState` draft, with Beat-6/7 Notary/WORM commit.
- **Evidence:** `src/core/use_cases/quotation/turn_mediator.py` — `execute_synthesis_turn`, `ratify_holds_and_commit_proposal`, `load_quote_state`; driving façade `execute_copilot_turn_use_case.py` (`run_copilot_turn_async`, 20 routes).
- **Code quality verdict:** adapt — the "stateless turn → load state, synthesize, commit" shape is a good orchestration pattern and reusable; the 7-Beat framing plus the 2,868-line, 20-route `execute_copilot_turn` façade is a god-object that must be decomposed into per-verb use cases.
- **Nearest entry in CAPABILITY_MAP.md:** quote/01 (Draft a quote revision) — proposed baseline.
- **New terms:** synthesis turn; 7-beat; glassbox (turn trace). Not in LEXICON.

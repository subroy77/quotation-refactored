# CR-010 — Record a clarification answer

- **Kind:** capability
- **Proposed name:** Record a clarification answer
- **Goal:** Record a buyer's reply to a clarification request and unblock the dependent requirements so the quote can re-solve only what changed.
- **Non-goals:** Detecting gaps (CR-008); drafting the request (CR-009); full re-synthesis.
- **Observed input and output:** In: a buyer RFI reply against open questions. Out: updated requirement facts + a conflict/rebase detail for optimistic concurrency. 
- **Evidence:** `src/core/use_cases/quotation/resolve_engineer_assist_use_case.py` — `evaluate_buyer_rfi_trickle_reply`, `evaluate_occ_conflict_rebase_detail`, `submit_engineer_turn_action_async`.
- **Code quality verdict:** adapt — the trickle-reply unblocking and OCC rebase detection are reusable; they sit inside a 1,140-line "engineer assist" god-use-case that mixes steering, override re-solve and RFI reply — split per verb.
- **Nearest entry in CAPABILITY_MAP.md:** clarification/02 (Record a clarification answer) — proposed baseline.
- **New terms:** optimistic-concurrency (OCC) rebase; trickle-reply. Not in LEXICON.

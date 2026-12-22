# CR-035 — Fork a quote revision

- **Kind:** capability
- **Proposed name:** Revise a quote
- **Goal:** Create the next quote revision from an issued one — either a preemptive revision or a post-issue addendum — computing the parity and pinned deltas versus the prior revision.
- **Non-goals:** Issuing (CR-034); drafting from scratch (CR-031).
- **Observed input and output:** In: a prior (issued) revision. Out: a new revision draft + a parity/delta report; read-only preview available.
- **Evidence:** `src/core/use_cases/quotation/fork_quote_revision_use_case.py` (654 lines) — `preview_quote_revision_fork_async`, `preview_quote_revision_fork_ro_async`, `evaluate_revision_parity_and_pin_deltas`, `fork_quote_revision_async`.
- **Code quality verdict:** adapt — the parity/delta computation and the dry-run preview are reusable and align to "issued revisions never change, forks create new ones"; simplify the "dual-regime preemption / post-S8 addendum" naming.
- **Nearest entry in CAPABILITY_MAP.md:** quote/03 (Revise a quote) — proposed baseline.
- **New terms:** revision fork; parity/pin delta; addendum fork. LEXICON has Quote revision.

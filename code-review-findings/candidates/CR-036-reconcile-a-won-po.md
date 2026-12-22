# CR-036 — Reconcile a won PO

- **Kind:** capability
- **Proposed name:** Match a purchase order
- **Goal:** Reconcile a buyer purchase order against the issued quote revision it wins, including partial-PO severability, and mark the RFQ won.
- **Non-goals:** Issuing the quote (CR-034); ERP hand-off.
- **Observed input and output:** In: a PO + the frozen issued revision. Out: a reconciliation result with per-line disposition (incl. `PoSeverabilityDisposition`).
- **Evidence:** `src/core/use_cases/quotation/issue_frozen_quote_use_case.py` — `reconcile_won_po_async`; `src/core/systems/commercial_valuation_engine.py` — `evaluate_partial_po`, `PoSeverabilityDisposition`.
- **Code quality verdict:** adapt — partial-PO severability logic is reusable; it is currently co-located with issuance (CR-034) and should be its own Follow-up verb.
- **Nearest entry in CAPABILITY_MAP.md:** workflow/03 (Match a purchase order) — proposed baseline.
- **New terms:** PO severability disposition. LEXICON has Purchase order.

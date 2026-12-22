# CR-034 — Issue a frozen quote

- **Kind:** capability
- **Proposed name:** Issue a quote revision
- **Goal:** Seal a signed-off quote revision as immutable: verify the rendered bytes, freeze a snapshot pinning every version used, and record it so it can never change.
- **Non-goals:** The gate/approval (CR-033); reconciling a PO (CR-036); forking a new revision (CR-035).
- **Observed input and output:** In: a signed-off revision + rendered bytes. Out: a frozen quote snapshot (WORM) with a byte-gate verdict.
- **Evidence:** `src/core/use_cases/quotation/issue_frozen_quote_use_case.py` (963 lines) — `verify_rendered_proposal_bytes_gate`, `issue_frozen_quote_async`.
- **Code quality verdict:** adapt — the freeze-and-pin-snapshot behaviour is exactly the "issued revision never changes" invariant and is reusable; trim the bundled PO reconciliation into CR-036.
- **Nearest entry in CAPABILITY_MAP.md:** approval/04 (Issue a quote revision) — proposed baseline.
- **New terms:** frozen snapshot; bytes gate; WORM (write-once-read-many) commit. LEXICON has Quote snapshot.

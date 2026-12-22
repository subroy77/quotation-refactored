# CR-013 — List deviations

- **Kind:** capability
- **Proposed name:** List deviations
- **Goal:** Compile the technical deviation schedule — the ordered list of points where the offer does not comply with the buyer's ask — for the proposal.
- **Non-goals:** Assessing each item (CR-012); commercial term overrides (CR-030).
- **Observed input and output:** In: per-item compliance verdicts. Out: a sequential bilateral deviation schedule. Pure sub-compiler, no I/O.
- **Evidence:** `src/core/contexts/proposal_closure/bilateral_deviation_compiler.py` ("Bilateral Technical Deviation Schedule Compiler", Q-DS-22).
- **Code quality verdict:** adapt — ordering/compilation is reusable; keep it a pure function fed by CR-012 verdicts rather than embedded in the `v_proposal` writer.
- **Nearest entry in CAPABILITY_MAP.md:** compliance/03 (List deviations) — proposed baseline.
- **New terms:** deviation schedule (bilateral). LEXICON has Deviation.

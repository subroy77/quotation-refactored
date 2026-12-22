# CR-033 — Gate a proposal release

- **Kind:** capability
- **Proposed name:** Request approval
- **Goal:** Run a deterministic two-pass pre-issuance gate that blocks a proposal from release until all holds (safety, discount, compliance) are cleared.
- **Non-goals:** The human approval decision itself; issuing (CR-034).
- **Observed input and output:** In: a drafted/rendered revision + its open holds. Out: a pass/block gate verdict with the blocking reasons. Pure verifier, no I/O, no floats.
- **Evidence:** `src/core/systems/proposal_release_gate_engine.py` (742 lines, "Two-Pass Pre-Issuance Proposal Release Gate").
- **Code quality verdict:** reuse — a clean, deterministic release gate matching the governance-first intent; keep as the pre-issue invariant checked before any sign-off verb.
- **Nearest entry in CAPABILITY_MAP.md:** approval/01 (Request approval) / approval/03 (Sign off a quote revision) — proposed baselines.
- **New terms:** release gate; hold (a release-blocking condition). LEXICON has Approval, Sign-off.

# CR-008 — Detect missing data

- **Kind:** capability
- **Proposed name:** Detect missing data
- **Goal:** Find required values that are absent or conflicting across the extracted requirements, so a clarification request can be raised instead of a guess.
- **Non-goals:** Drafting the clarification itself (CR-009); recording the answer (CR-010).
- **Observed input and output:** In: extracted requirements + the family's required-attribute set. Out: a set of missing/vacuum/conflict facts, three-tier. Pure symbolic guards.
- **Evidence:** `src/core/contexts/requirements_compliance/deontic_compliance_guards.py` ("Three-Tier Missing-Fact & Vacuum Guards", Q-DS-06).
- **Code quality verdict:** adapt — the missing-fact / vacuum-guard tiers are a genuine, reusable rule core; rename out of "deontic" framing and separate it from the compliance-assessment writer it currently sits beside.
- **Nearest entry in CAPABILITY_MAP.md:** requirements/03 (Detect missing data) — proposed baseline.
- **New terms:** vacuum guard (an all-absent precondition failing closed). Not in LEXICON.

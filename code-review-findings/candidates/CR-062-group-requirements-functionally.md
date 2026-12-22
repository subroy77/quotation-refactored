# CR-062 — Group requirements functionally

- **Provenance (old code):**
  - Callers (path → function): `src/core/use_cases/quotation/intake_dossier_coordinator.py` (FunctionalGroupingAndQuotientEngine); `src/core/use_cases/quotation/deontic_compliance_mediator.py`.
  - Real Techtrol data: groups tags/lines from an admitted RFQ; no shipped example run.
  - Tests / fixtures: none.
  - Source each rule cites: internal algebraic grouping (quotient/severability) rules; Techtrol/project practice, no external standard.
- **Kind:** capability
- **Proposed name:** Freeze a requirement set
- **Goal:** Group buyer line items/tags into functional groups by a two-tier quotient (shared attributes → shared configuration), so identical requirements are configured once, and verify severability.
- **Non-goals:** Extracting the requirements (CR-006); configuring a group (CR-017).
- **Observed input and output:** In: requirement lines with attributes/tags. Out: functional groups + a two-tier quotient partition with inherited envelopes. Pure algebraic engine, no floats.
- **Evidence:** `src/core/systems/schedule_quotient_engine.py` — `evaluate`, `inherit_group_envelopes`, `build_two_tier_quotient`.
- **Code quality verdict:** reuse/adapt — quotient-based grouping is a real efficiency lever for ~2000 RFQs/month and is cleanly pure; it belongs as a requirements-side verb feeding a frozen requirement set.
- **Nearest entry in CAPABILITY_MAP.md:** requirements/04 (Freeze a requirement set); grouping precedes configuration/02.
- **New terms:** functional grouping; two-tier quotient; group envelope; severability. LEXICON has Requirement set.

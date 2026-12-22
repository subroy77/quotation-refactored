# CR-021 — Propose a catalogue edit

- **Kind:** capability
- **Proposed name:** Propose a catalogue edit
- **Goal:** Let a steward propose a change to the catalogue (rules, preferences, overrides) through a studio, held for governance before it reaches an active version.
- **Non-goals:** Activating the version (CR-022); importing a source (CR-015).
- **Observed input and output:** In: a steward edit/override nomination + reference context. Out: a staged catalogue change request through a three-lane lifecycle, WORM-notarised.
- **Evidence:** `src/core/use_cases/catalog_stewardship/catalog_studio_use_case.py` (2,568 lines) — `record_quote_override_and_settle_stage`, `promote_nomination_to_partner_or_global`, `solve_reference_desk_query_async`; `contexts/catalog_stewardship/studio_curation/steward_rule_studio.py`.
- **Code quality verdict:** adapt — the propose→govern→promote lifecycle matches the project's governance-first intent and is reusable in shape; the 2,568-line use case bundles reference-desk, drafting and lifecycle and must be split per verb.
- **Nearest entry in CAPABILITY_MAP.md:** catalogue/02 (Propose a catalogue edit) — proposed baseline.
- **New terms:** three-lane lifecycle; override nomination airlock; steward overlay rebase. LEXICON has Catalogue change request.

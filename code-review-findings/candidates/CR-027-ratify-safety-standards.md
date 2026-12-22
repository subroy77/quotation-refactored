# CR-027 — Ratify a safety-standards pack

- **Kind:** capability
- **Proposed name:** Import a reference table
- **Goal:** Import a normative/safety-standards pack, lower it to an evaluable form (AST), and ratify a version so the engineering checks read from pinned, approved tables.
- **Non-goals:** Running the checks (CR-023..026); proving a single table (CR-026).
- **Observed input and output:** In: a normative pack (JSON: physics, lexicon, safety standards, tax/KYC). Out: lowered, ratified safety ASTs per family + a pinned certificate set. WORM-notarised.
- **Evidence:** `src/core/use_cases/catalog_stewardship/safety_standards_use_case.py` (1,252 lines) — `relower_all_safety_asts`, `are_all_packs_ratified`, `ratify_stratum_beta_packs`, `pin_hydrotest_divisor`, `upsert_statutory_certificate`; packs in `cartridges/normative_packs/*`.
- **Code quality verdict:** adapt — the import→lower→ratify→pin flow and the shipped normative packs (process instrumentation, API 6D valves) are a real reference corpus and reusable; the use case is large and should be split (import vs ratify vs pin).
- **Nearest entry in CAPABILITY_MAP.md:** reference/01 (Import a reference table) + reference/02 (Activate a reference version) — proposed baselines.
- **New terms:** safety AST lowering; stratum beta pack; hydrotest divisor. LEXICON has Normative pack, Reference data.

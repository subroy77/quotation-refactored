# CR-065 — Tiebreak house preferences

- **Provenance (old code):**
  - Callers (path → function): context re-export `contexts/catalog_stewardship/studio_curation/preference_tiebreaker.py`; builds DT-06 (material track), consumed by configuration synthesis to break ties.
  - Real Techtrol data: house preferences / material-track penalties per family (`cartridges/techtrol/`); DT-06 declared in the process-instrumentation pack (`expected_decision_table_ids` includes DT-06).
  - Tests / fixtures: none.
  - Source each rule cites: Techtrol "house preference" practice (which option to prefer when several are admissible); no external standard.
- **Kind:** capability
- **Proposed name:** Apply standard values
- **Goal:** When several characteristic values are all admissible, pick the house-preferred one by a fixed lexicographic 6-tuple and a per-family DT-06 decision table, deterministically.
- **Non-goals:** Deciding admissibility (the checks, CR-023..026, CR-066); configuring the whole line (CR-017).
- **Observed input and output:** In: admissible candidate values + house-preference tuple + DT-06. Out: the chosen value + a material-track penalty score. Pure symbolic optimizer.
- **Evidence:** `src/core/systems/preference_tiebreaker.py` — `compute_material_track_penalty`, `build_canonical_dt06_material_track_table`.
- **Code quality verdict:** reuse/adapt — lexicographic house-preference tiebreaking is a clean, reusable "apply standard values" core; move the preference tuple/DT-06 into catalogue data and confirm with the product owner.
- **Nearest entry in CAPABILITY_MAP.md:** configuration/04 (Apply standard values).
- **New terms:** house preference; lexicographic tiebreak; material-track penalty. LEXICON has Standard value.

# CR-060 — Compute fabrication dimensions

- **Provenance (old code):**
  - Callers (path → function): context re-export `contexts/catalog_stewardship/safety_engineering/cad_fabrication_formulas.py`; the span/steps functions back DT-04 (connection clearance) and the `billable_length_steps` formula (CR-020).
  - Real Techtrol data: evaluates thermowell/pad/split geometry for process-instrumentation families; the `billable_length_steps` rule ships in `cartridges/normative_packs/process_instrumentation/pack_manifest.json`.
  - Tests / fixtures: none.
  - Source each rule cites: CAD/fabrication geometry — Techtrol fabrication practice (e.g. thermowell stack-up, pad tiling); no external standard cited in the code.
- **Kind:** capability
- **Proposed name:** Apply standard values
- **Goal:** Compute fabrication dimensions deterministically — side/top span, thermowell stack-up, multi-section split, pad tiling — in exact `Decimal`, as inputs to configuration and checks.
- **Non-goals:** Pricing (CR-028); the P-T / clearance verdicts themselves (CR-023, CR-066).
- **Observed input and output:** In: geometry parameters (`Decimal`). Out: computed spans/stack-ups/splits (`Decimal`). 4-operator pure solver.
- **Evidence:** `src/core/systems/cad_fabrication_formulas.py` — `evaluate_side_or_top_span`, `compute_billable_length_steps`, `decompose_multi_section_split`, `evaluate_coupled_thermowell_stackup`.
- **Code quality verdict:** reuse — a pure exact-`Decimal` geometry solver; reusable as configuration/checks support, but the fabrication formulas are Techtrol-specific and should be confirmed and moved to catalogue data.
- **Nearest entry in CAPABILITY_MAP.md:** configuration/04 (Apply standard values); feeds checks/04 and pricing/01.
- **New terms:** thermowell stack-up; pad tiler; multi-section split. Not in LEXICON.

# CR-072 — Prove brochure constraints

- **Provenance (old code):**
  - Callers (path → function): `src/core/contexts/catalog_stewardship/studio_curation/steward_rule_studio.py`; ports `guild_specialist_ports.py`; adapter `foundry_guild_specialists_adapter.py`.
  - Real Techtrol data: derives option constraints from catalogue brochures; no shipped example run.
  - Tests / fixtures: none.
  - Source each rule cites: internal constraint-DRG + dead-option prover (Check C4/C8); no external standard.
- **Kind:** capability
- **Proposed name:** Propose a catalogue edit
- **Goal:** Turn a brochure's stated option constraints into a decision-rule graph and prove no option combination is a dead end (Check C4/C8), proposing the constraints as a catalogue edit for governance.
- **Non-goals:** Building the full grammar (CR-016); proving whole-space coverage (CR-067).
- **Observed input and output:** In: brochure-stated constraints for a family. Out: a constraint DRG + a dead-option proof. Pure prover (fed by extraction).
- **Evidence:** `src/core/contexts/catalog_stewardship/safety_engineering/brochure_constraint_drg.py` — BrochureConstraintDRG v3.0 + Check C4/C8 dead-option prover.
- **Code quality verdict:** adapt — the constraint-graph + dead-option proof is reusable and feeds catalogue curation; the brochure source of constraints should pass through governance before activation (CR-021/022).
- **Nearest entry in CAPABILITY_MAP.md:** catalogue/02 (Propose a catalogue edit); constraints feed catalogue/05 and config/04.
- **New terms:** constraint DRG; dead-option prover; Check C4/C8. LEXICON has Constraint.

# CR-058 — Graduate agent autonomy

- **Provenance (old code):**
  - Callers (path → function): `src/core/use_cases/quotation/quotation_workbench.py` → `evaluate_shadow_nursery_and_canary_promotion`, `trigger_emergency_autonomy_downgrade`.
  - Real Techtrol data: evaluates measured accuracy of quote cases; no shipped example run.
  - Tests / fixtures: none.
  - Source each rule cites: internal autonomy-tier policy (Techtrol/project), no external standard.
- **Kind:** capability
- **Proposed name:** Propose a grant
- **Goal:** Decide whether an agent/capability has earned promotion between autonomy tiers (shadow → assisted → governed-autonomous) from measured accuracy, and downgrade immediately on breach.
- **Non-goals:** Measuring accuracy (CR-040) or calibrating it (CR-056); deciding authority at call time (CR-043).
- **Observed input and output:** In: measured accuracy/residency signals per capability. Out: a promotion/downgrade proposal across `AutonomyGraduationTier` (T0/T1/T2). 
- **Evidence:** `src/core/systems/shadow_nursery_and_evolution_engine.py` — `evaluate_residency`, `evaluate_promotion`, `trigger_emergency_autonomy_downgrade`.
- **Code quality verdict:** reuse/adapt — tiered, evidence-earned autonomy with an emergency downgrade is exactly the "earned autonomy" model in the intent; keep the policy, feed it from CR-040/056.
- **Nearest entry in CAPABILITY_MAP.md:** learning/03 (Propose a grant).
- **New terms:** autonomy graduation tier; shadow nursery; emergency downgrade. LEXICON has Earned autonomy, Grant.

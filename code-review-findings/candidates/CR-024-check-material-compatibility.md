# CR-024 — Check material compatibility

- **Kind:** capability
- **Proposed name:** Check material compatibility
- **Goal:** Decide whether the wetted materials are compatible with the process fluid, using tiered chemical-compatibility and isocorrosion rules across every wetted role.
- **Non-goals:** P-T rating (CR-023); hazardous-area (CR-025).
- **Observed input and output:** In: wetted-material vector + fluid + conditions. Out: `CorrosionVerdictState` per role with the governing rule/tier. Pure exact `Decimal`.
- **Evidence:** `src/core/contexts/catalog_stewardship/safety_engineering/corrosion_evaluator.py` ("3-Tier Chemical Compatibility, 2D Isocorrosion & Multi-Role Wetted Vector") — `CorrosionAuthorityTier`, `BoundaryShieldRule`, `PermeationBarrierPolicy`; related `fluid_humility_evaluator.py`.
- **Code quality verdict:** reuse — tiered-authority compatibility with explicit boundary/permeation policies is a clean, testable core; keep alongside CR-023 under an Engineering-checks module.
- **Nearest entry in CAPABILITY_MAP.md:** checks/02 (Check material compatibility) — proposed baseline.
- **New terms:** isocorrosion; wetted vector; permeation barrier; boundary shield. Not in LEXICON.

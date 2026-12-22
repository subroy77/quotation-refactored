# CR-023 — Check pressure-temperature rating

- **Kind:** capability
- **Proposed name:** Check pressure-temperature rating
- **Goal:** Decide whether a configured item's pressure is admissible across its temperature range, derating against normative P-T curves with a safety divisor and thermal-zone isolation.
- **Non-goals:** Material/corrosion compatibility (CR-024); statutory/hazardous-area (CR-025).
- **Observed input and output:** In: `NormativePTKnot` curves + process conditions + basis. Out: `EnvelopeVerdictStatus` with the governing knot; raises `InvalidSafetyDivisorError`. Pure exact `Decimal` kernel.
- **Evidence:** `src/core/contexts/catalog_stewardship/safety_engineering/pt_envelope_evaluator.py` — `evaluate_pt_envelope_admissibility`, `NormativePTKnot`, `CurveInterpolationMode`, `EnvelopeVerdictStatus`.
- **Code quality verdict:** reuse — a pure, exact-Decimal derating evaluator with explicit interpolation modes and a safety divisor; a textbook capability core. Add golden fixtures from the normative packs.
- **Nearest entry in CAPABILITY_MAP.md:** checks/01 (Check pressure-temperature rating) — proposed baseline.
- **New terms:** P-T knot; derating divisor; thermal-zone isolation. LEXICON has Pressure-temperature (P-T) rating.

# CR-066 — Check connection clearance

- **Provenance (old code):**
  - Callers (path → function): `src/core/use_cases/catalog_stewardship/safety_standards_use_case.py`; `contexts/.../safety_engineering/normative_table_prover.py`; `epoch_release/static_cartridge_linker.py`.
  - Real Techtrol data: evaluates flange/throat-bore geometry against pack tables; process-instrumentation pack provides the flange standards.
  - Tests / fixtures: none.
  - Source each rule cites (exact, as written): `ASME B16.5` (`ASME_B16_5`), `ASME B36.10M`, `ASME 150`, `EN 1092`; decision table `DT-04`.
- **Kind:** capability
- **Proposed name:** Raise a check flag
- **Goal:** Decide whether a connection physically mates: flange dimensional mating and effective-ID throat-bore clearance, against the cited flange standards and DT-04.
- **Non-goals:** P-T rating (CR-023); material compatibility (CR-024); hazardous area (CR-025).
- **Observed input and output:** In: flange class/size + bore geometry + standard tables. Out: a clearance verdict (admissible / interference). Pure exact `Decimal`.
- **Evidence:** `src/core/contexts/catalog_stewardship/safety_engineering/connection_clearance_evaluator.py` — flange mating + `ID_eff` throat-bore clearance + DT-04.
- **Code quality verdict:** reuse — a pure, standards-cited dimensional check; a fourth engineering check alongside CR-023..025, raising a check flag on interference.
- **Nearest entry in CAPABILITY_MAP.md:** checks/04 (Raise a check flag) — the clearance check that produces a flag; sits in the checks module.
- **New terms:** flange mating; effective ID (ID_eff); throat-bore clearance. LEXICON has Check flag.

# CR-019 — Evaluate a decision table

- **Kind:** capability
- **Proposed name:** Evaluate a decision table
- **Goal:** Evaluate a declarative decision table (conditions → outcome) against a context, with a stated hit policy, and verify the table is complete.
- **Non-goals:** Computing values (decision tables select, never compute — see CR-020 for formulas).
- **Observed input and output:** In: `DeclarativeDecisionTableAST` + a context map. Out: the matched rule/outcome; a completeness verification error if gaps exist. Pure stdlib, no floats, no domain strings.
- **Evidence:** `src/core/systems/decision_table_engine.py` (253 lines) — `DecisionHitPolicy`, `DeclarativeDecisionRule`, `DeclarativeDecisionTableAST`, `DecisionTableVerificationError`.
- **Code quality verdict:** reuse — a clean, generic, verifiable decision-table engine; directly matches the "decision table never computes" rule in LEXICON. Keep as shared kernel.
- **Nearest entry in CAPABILITY_MAP.md:** none exact; underpins reference/03 and checks/*. LEXICON already defines Decision table. Candidate shared-kernel capability.
- **New terms:** hit policy; completeness verifier. LEXICON has Decision table.

## RFI (11 Dec) — callers, real data, fixtures
1. **Callers (path + function):** `src/core/contexts/catalog_stewardship/safety_engineering/fluid_humility_evaluator.py` builds DT-01/02/03 (`build_canonical_dt01_wetted_role_modality_table`, `_dt02_fluid_fog_tq_table`, `_dt03_process_fouling_guard_table`; module constants at L648-650). `cad_fabrication_formulas.py` builds DT-04 (nozzle clearance); `studio_curation/preference_tiebreaker.py` builds DT-06 (material track). `epoch_release/static_cartridge_linker.py` seals the DRG tables into the epoch (`effective_drgs` loop, ~L937-989). `systems/configuration_synthesis_engine.py` consumes an `escape_drg: DeclarativeDecisionTableAST` in `synthesize_cluster`.
2. **Real Techtrol table — yes.** The process_instrumentation normative pack declares 6 tables (`declarative_decision_tables`, DT-01..DT-06). Example: **DT-01 "wetted-role modality"** — hit_policy `UNIQUE`, input axis `role`, rules DT01_R01.. → verdict `ADMISSIBLE` (`cartridges/normative_packs/process_instrumentation/pack_manifest.json`). The linker profile expects 268 total DRG states.
3. **Fixtures/tests — none.** No `test_*.py` and no pytest config anywhere in the tree. The pack manifest does carry acceptance expectations (`expected_decision_table_ids` = DT-01..06, `expected_total_drg_states` = 268) that `static_cartridge_linker` checks at seal time — an in-build invariant, not an executed test of the engine.

## RFI (11 Dec) — source of the tables
- **Standard vs Techtrol:** The 6 tables live in a **Techtrol-authored normative pack** (`cartridges/normative_packs/process_instrumentation/`). In `pack_manifest.json` each table carries **no** source/standard/clause citation — only `table_id`, `hit_policy`, `input_axes`, `rules` (e.g. DT-01 R01: `conditions {state_idx:1}` → `verdict ADMISSIBLE`). A scan of the whole `declarative_decision_tables` block finds **zero** standard references, so the tables encode **Techtrol's own admissibility logic**, not a cited standard.
- **Where the standards actually sit:** real industry/statutory standards do live in the pack, but in **separate JSON documents** and are **not wired to the tables** — `safety_standards.json` (IEC 60079, ASME B16.5 / ASME B36.10M, EN 1092, IBR), `physics_and_lexicon.json` (ASME 150/300, PESO, IBR, ATEX), `fluid_and_preferences.json` (API RP, NACE MR0175, ISO 15156, ISO 7/228/8217/6743).
- **Exact identifiers as written (sample):** `ASME B16.5` (`ASME_B16_5_2020`), `ASME B36.10M`, `EN 1092` (European), `IEC 60079`, `IEC 60529`, `ISO 15156`, `NACE MR0175`, `IBR`, `PESO`, `CCOE`, `ATEX`. DT-05 is the statutory table (per `statutory_cert_evaluator.py`), but even it carries no source field in the manifest.

# CR-059 — Decode a legacy model

- **Provenance (old code):**
  - Callers (path → function): `src/core/use_cases/quotation/intake_dossier_coordinator.py`; `src/core/systems/model_string_normalizer.py` (legacy-prefix path); context re-export `contexts/catalog_stewardship/ontology_and_morphology/legacy_obsolescence_mapper.py`.
  - Real Techtrol data: decodes legacy nameplate codes against the family ontology (`cartridges/techtrol/families_ontology.json`); no shipped example run.
  - Tests / fixtures: none.
  - Source each rule cites: Techtrol legacy→modern slot remaps and a `SAFETY_BANNED` firewall list (Techtrol practice); no external standard.
- **Kind:** capability
- **Proposed name:** Map a buyer term
- **Goal:** Decode an obsolete/legacy nameplate or model code into its modern family slots, remap discontinued options, and firewall any `SAFETY_BANNED` legacy option, proposing spare-kit codes where the product is discontinued.
- **Non-goals:** Normalising a current model string (CR-007); configuring (CR-017).
- **Observed input and output:** In: a legacy nameplate/code. Out: remapped modern slots + a safety-banned verdict + optional spare-kit code. Pure transducer.
- **Evidence:** `src/core/systems/legacy_obsolescence_mapper.py` — `slot_token_remaps`, `remapped_modern_slots`, `format_kit_code`.
- **Code quality verdict:** adapt — the legacy decoding + safety-banned firewall is a genuine Techtrol need and reusable; confirm the remap tables with the product owner and move them to catalogue data.
- **Nearest entry in CAPABILITY_MAP.md:** mapping/02 (Map a buyer term) — legacy→modern mapping; safety-banned firewall touches checks.
- **New terms:** legacy nameplate; slot remap; safety-banned firewall; spare kit. Not in LEXICON.

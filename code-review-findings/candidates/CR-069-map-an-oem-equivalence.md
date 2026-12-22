# CR-069 — Map an OEM equivalence

- **Provenance (old code):**
  - Callers (path → function): `src/core/contexts/catalog_stewardship/epoch_release/static_cartridge_linker.py`; ports `slice_extractor_ports.py`, `catalog_compilation_driving_ports.py`.
  - Real Techtrol data: partner/OEM operating tuples per family (`cartridges/techtrol/families_ontology.json`); no shipped example run.
  - Tests / fixtures: none.
  - Source each rule cites: partner-OEM operating envelopes + a safety barrier (Techtrol/partner data); no external standard cited in the code.
- **Kind:** capability
- **Proposed name:** Map a buyer term
- **Goal:** Map a competitor/partner OEM's model or operating tuple to the equivalent Techtrol family/characteristics, with a safety-barrier check that blocks unsafe equivalences.
- **Non-goals:** Decoding a Techtrol legacy code (CR-059); configuring (CR-017).
- **Observed input and output:** In: an OEM operating tuple. Out: the equivalent Techtrol characteristics + a safety-barrier verdict. Pure matrix evaluator.
- **Evidence:** `src/core/contexts/catalog_stewardship/ontology_and_morphology/oem_tuple_matrix.py` — partner OEM operating tuple matrix + safety barrier evaluator.
- **Code quality verdict:** adapt — cross-OEM equivalence is a real competitive need (win share from competitor specs) and reusable; the OEM tuples are partner data to confirm and keep in catalogue data, not code.
- **Nearest entry in CAPABILITY_MAP.md:** mapping/02 (Map a buyer term) — extended to OEM equivalences; safety barrier touches checks.
- **New terms:** OEM operating tuple; equivalence matrix; safety barrier. LEXICON has Mapping (module).

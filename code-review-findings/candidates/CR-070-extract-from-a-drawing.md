# CR-070 — Extract from a drawing

- **Provenance (old code):**
  - Callers (path → function): `src/core/use_cases/catalog_stewardship/guild_compilation_use_case.py` (S1 vision specialist); ports `guild_specialist_ports.py`; adapter `src/adapters/driven/catalog_guild/foundry_guild_specialists_adapter.py` (the live vision model).
  - Real Techtrol data: extracts from catalogue brochures/drawings during guild compilation; no shipped example run.
  - Tests / fixtures: none.
  - Source each rule cites: internal perception triggers (4-trigger sieve, Set-of-Marks binder); no external standard.
- **Kind:** capability
- **Proposed name:** Recognise text
- **Goal:** Extract structured content from a drawing/brochure page (tables, diagrams, set-of-marks regions) via multimodal vision, binding each extracted item to a page region.
- **Non-goals:** Text-layer extraction / OCR of text PDFs (CR-003); classification (CR-002).
- **Observed input and output:** In: a page image + trigger sieve. Out: extracted items bound to marks/regions. Contract is pure; the extractor is a vision-model adapter.
- **Evidence:** `src/core/contexts/catalog_stewardship/guild_extraction/vision_perception.py` — multimodal visual perception, 4-trigger sieve, SoM binder.
- **Code quality verdict:** adapt — the perception *contract* (triggers + mark binding) is reusable and a correct port boundary; the implementation is a live vision model (`foundry_guild_specialists_adapter`) to re-point to the chosen provider via config, with cost metered.
- **Nearest entry in CAPABILITY_MAP.md:** document/03 (Recognise text) — extended to drawings/diagrams, not just OCR.
- **New terms:** 4-trigger sieve; Set-of-Marks (SoM) binder; visual perception. LEXICON has OCR, Text extraction.

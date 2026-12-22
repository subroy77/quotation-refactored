# CR-068 — Build a synonym lexicon

- **Provenance (old code):**
  - Callers (path → function): consumed within grammar compilation (`catalog_ontology_engine` synonym lattice / `guild_compilation_use_case`); re-exported via `ontology_and_morphology/__init__`.
  - Real Techtrol data: builds the leaf-concept synonym graph shipped as `cartridges/techtrol/lexical_synonym_graph.json`.
  - Tests / fixtures: none.
  - Source each rule cites: internal lexical disambiguation + structural prefix alignment (Techtrol catalogue vocabulary); no external standard.
- **Kind:** capability
- **Proposed name:** Classify catalogue content
- **Goal:** Compile a weighted, disambiguated synonym lexicon for catalogue leaf concepts (alternative labels) with structural prefix alignment, so retrieval and mapping resolve buyer and catalogue wording to one concept.
- **Non-goals:** Mapping a buyer-specific term to a concept at quote time (CR-069 / mapping/02); retrieval (CR-037).
- **Observed input and output:** In: catalogue leaf concepts + surface forms. Out: a weighted synonym lexicon with disambiguation. Pure compiler.
- **Evidence:** `src/core/contexts/catalog_stewardship/ontology_and_morphology/weighted_lexicon_builder.py` — weighted leaf-C1 lexicon compiler + structural prefix alignment.
- **Code quality verdict:** adapt — the weighted-synonym build is reusable; per the screening, standard alternative labels belong in the ontology and buyer-specific terms in mapping — split accordingly.
- **Nearest entry in CAPABILITY_MAP.md:** mapping/01 (Classify catalogue content); alternative labels feed ontology.
- **New terms:** weighted lexicon; disambiguated leaf; structural prefix alignment. LEXICON has Ontology.

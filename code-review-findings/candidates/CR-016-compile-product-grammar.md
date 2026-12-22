# CR-016 — Compile the product grammar

- **Kind:** capability
- **Proposed name:** Compile the product grammar
- **Goal:** Build, from a catalogue source, the model-code grammar for a product family: its characteristics, allowed values, and the morphology that maps requirements to a model code (the configuration "heart").
- **Non-goals:** Configuring one line against the grammar (CR-017); validating a code (CR-018).
- **Observed input and output:** In: extracted catalogue slices + ontology. Out: a `GrammarMorphology` AST (slots, values, synonym lattice) per family. Domain- and tenant-agnostic, semiring resolver.
- **Evidence:** `src/core/systems/catalog_ontology_engine.py` (879 lines, "Universal Taxonomy, 3-Morphology Grammar AST, Lexical-Synonym Lattice & Semiring Resolver") — `GrammarMorphology`, `SlotKind`, `resolve_canonical_concept`, `normalize_surface`; orchestrated by `use_cases/catalog_stewardship/guild_compilation_use_case.py`.
- **Code quality verdict:** adapt — the grammar-AST + synonym-lattice engine is the strongest knowledge asset here and is cleanly domain-agnostic; the "neuro-symbolic guild / live S1..S4 specialist" orchestration around it is heavy and should be replaced by a simpler extraction pipeline.
- **Nearest entry in CAPABILITY_MAP.md:** closest is catalogue/04 (Search product families) + configuration/01 (Select a product family); the grammar build itself has no exact entry — candidate for a new catalogue capability.
- **New terms:** morphology grammar; slot grammar; synonym lattice; semiring resolver. LEXICON has Characteristic, Model code.

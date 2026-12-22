# CR-048 — Module: Catalogue stewardship (Knowledge Architect)

- **Kind:** module (bounded context)
- **Proposed name:** Catalogue stewardship
- **Goal:** The Knowledge-Architect side: turn catalogue sources into a versioned, sealed, governed product-knowledge cartridge (ingest → extract grammar → check safety → curate → seal epoch → package).
- **Non-goals:** Serving a live quote turn (that is the quotation module); pricing.
- **Observed input and output:** In: catalogue/brochure sources + normative packs. Out: a sealed, Merkle-packaged epoch (grammar, safety ASTs, preferences) consumed read-only by quoting.
- **Evidence:** `src/core/contexts/catalog_stewardship/` with SIX sub-contexts — `ingestion`, `guild_extraction`, `ontology_and_morphology`, `safety_engineering`, `studio_curation`, `epoch_release` — and 12 use cases in `use_cases/catalog_stewardship/`.
- **Code quality verdict:** adapt, but split — this one bounded context holds ~6 sub-contexts and far more than 3-4 capabilities (CR-015, 016, 018, 021, 022, 023-027, 047 all live here), violating the module size rule. Recommend splitting along the sub-contexts into Techtrol's `catalogue`, `configuration`, `checks`, `reference` modules. The underlying engines are high quality; the grouping is the problem.
- **Nearest entry in CAPABILITY_MAP.md:** spans subdomains Product (catalogue, configuration, checks, reference) and Knowledge.
- **New terms:** guild extraction; epoch release; studio curation. Not in LEXICON.

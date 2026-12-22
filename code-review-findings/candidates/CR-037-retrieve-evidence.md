# CR-037 — Retrieve evidence

- **Kind:** capability
- **Proposed name:** Retrieve evidence
- **Goal:** Retrieve candidate catalogue/precedent evidence for a query by words, meaning and relations (hybrid retrieval), each hit carrying provenance.
- **Non-goals:** Projecting the graph (CR-038); explaining a chosen value.
- **Observed input and output:** In: a query (normalised model/text) + epoch binding. Out: ranked candidates with provenance; 1536-d hybrid retrieval contract.
- **Evidence:** `src/core/contexts/catalog_stewardship/ontology_and_morphology/hybrid_retrieval_contract.py`; `CatalogRetrievalPort.retrieve_candidates` (used by `intake_dossier_coordinator.py`).
- **Code quality verdict:** adapt — the retrieval contract is defined as a port (good hexagonal boundary; vector/graph backend swappable), matching the Postgres-vector + graph intent; the contract is reusable, the concrete adapter was Azure-leaning and should be re-pointed.
- **Nearest entry in CAPABILITY_MAP.md:** knowledge/02 (Index content) + knowledge/03 (Retrieve evidence) — proposed baselines.
- **New terms:** hybrid retrieval; 1536-d embedding. LEXICON has Retrieval, Provenance.

# CR-032 — Render a proposal

- **Kind:** capability
- **Proposed name:** Render a quote document
- **Goal:** Render a drafted quote revision into the buyer-facing proposal document from fixed templates, deterministically.
- **Non-goals:** Drafting the revision (CR-031); release gating (CR-033); issuing (CR-034).
- **Observed input and output:** In: `WholeQuoteAggregateState` + output-template contract. Out: a `RenderedArtifactBundle` (document bytes + manifest).
- **Evidence:** `src/core/contexts/proposal_closure/output_template_contracts.py`; `src/core/contexts/proposal_closure/aggregates.py` (`RenderedArtifactBundle`); adapter `src/adapters/driven/proposal_renderer/`.
- **Code quality verdict:** adapt — the template-contract + rendered-bundle separation (domain decides content, adapter renders bytes) is a clean port boundary and reusable.
- **Nearest entry in CAPABILITY_MAP.md:** quote/02 (Render a quote document) — proposed baseline.
- **New terms:** rendered artifact bundle; output-template contract. LEXICON has Quote document.

# CR-051 — Route an RFQ

- **Provenance (old code):**
  - Callers (path → function): `src/core/use_cases/quotation/intake_dossier_coordinator.py` → `coordinate_intake_dossier_async` (PortfolioScopeRouter + TagConservationVerifier); `src/core/use_cases/quotation/deontic_compliance_mediator.py`.
  - Real Techtrol data: runs on tags extracted from an admitted RFQ against cartridge scope rules (`cartridges/techtrol/families_ontology.json`); no shipped example run.
  - Tests / fixtures: none (no `test_*.py` / pytest config in the tree).
  - Source each rule cites: cartridge-driven routing rules (Techtrol practice); no external standard.
- **Kind:** capability
- **Proposed name:** Route an RFQ
- **Goal:** Route each RFQ line to one of a fixed set of portfolio scopes and prove 100% of input tags are conserved (none dropped, none invented).
- **Non-goals:** Deciding no-bid; extracting requirements (CR-006); configuring.
- **Observed input and output:** In: per-line tags + cartridge scope rules. Out: a scope assignment per line + a conservation verdict. Pure stdlib, no floats.
- **Evidence:** `src/core/systems/portfolio_scope_router.py` — `route_line`, `verify_conservation`, `assert_buyer_demand_admitted`.
- **Code quality verdict:** reuse — a clean, cartridge-driven router with an explicit tag-conservation invariant; strong fit for the new qualification module.
- **Nearest entry in CAPABILITY_MAP.md:** qualification/02 (Route an RFQ); tag conservation also supports qualification/01 (Qualify an RFQ).
- **New terms:** portfolio scope; tag conservation. Not in LEXICON.

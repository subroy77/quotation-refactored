# CR-073 — Select a market lens

- **Provenance (old code):**
  - Callers (path → function): `src/core/use_cases/catalog_stewardship/catalog_studio_use_case.py` → `load_market_lenses_by_code_async`; `epoch_release/release_rollout_gate.py`, `static_cartridge_linker.py`.
  - Real Techtrol data: market/channel lenses from `cartridges/techtrol/` (e.g. `studio_governance_seed.json` / `runtime_policies.json`); no shipped example run.
  - Tests / fixtures: none.
  - Source each rule cites: Techtrol market/channel preference lenses; cites `PESO` where a lens gates statutory scope. No commercial standard.
- **Kind:** capability
- **Proposed name:** Detect a discount
- **Goal:** Select the market/channel lens for an RFQ (buyer tier, channel) that tailors which preferences, options and discount tiers apply — so important buyers get the better stack (cost-by-buyer-value).
- **Non-goals:** Multi-tenancy (outside this project — single tenant); computing the price (CR-028).
- **Observed input and output:** In: buyer/channel code + available lenses. Out: the applicable lens (preferences/discount tier). Pure lens resolver.
- **Evidence:** `src/core/contexts/catalog_stewardship/studio_curation/market_channel_lens.py` — market channel lenses (zero-code tenancy — the tenancy part is not in scope here).
- **Code quality verdict:** adapt — buyer/channel lensing is the mechanism for the intent's "tier by buyer value"; keep the lens-selection logic, remove the multi-tenant framing (single tenant), and route discount tiers through pricing.
- **Nearest entry in CAPABILITY_MAP.md:** pricing/03 (Detect a discount) — lens drives the buyer discount tier; also informs configuration preferences.
- **New terms:** market/channel lens; buyer tier. LEXICON has Discount, Q-code (discount tier).

# CR-029 — Resolve technical sourcing

- **Kind:** capability
- **Proposed name:** Record a vendor quote
- **Goal:** Resolve the bought-out technical sourcing for a line and compute its lead time as a lattice over vendor options and start conditions.
- **Non-goals:** Pricing the whole quote (CR-028); applying commercial terms (CR-030).
- **Observed input and output:** In: line sourcing options (vendor, lead time, start condition). Out: a resolved sourcing choice + lead-time lattice result. Pure symbolic resolver, no I/O, rupee-free.
- **Evidence:** `src/core/contexts/sourcing_costing/technical_sourcing_resolver.py` ("Rupee-Free Technical Sourcing & Lead-Time Lattice Resolver", Q-DS-16); `contexts/sourcing_costing/aggregates.py`.
- **Code quality verdict:** adapt — the lead-time lattice is a clean, reusable core; it is "rupee-free" (prices handled elsewhere), which matches separating sourcing from pricing — good boundary.
- **Nearest entry in CAPABILITY_MAP.md:** commercial/01 (Record a vendor quote) + commercial/02 (Determine lead time) — proposed baselines.
- **New terms:** lead-time lattice. LEXICON has Vendor quote, Lead time.

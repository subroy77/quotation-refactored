# CR-028 — Value a quote

- **Kind:** capability
- **Proposed name:** Calculate a price
- **Goal:** Compute the commercial valuation of a configured quote: per-line direct cost, shared NRE and risk pools, and margin-floor waterfall, in exact INR `Decimal`.
- **Non-goals:** Tax type (CR-030); sourcing/vendor quotes (CR-029); discount detection.
- **Observed input and output:** In: `ParametricClusterCostInput[]`, `shared_nre_pool_inr`, `working_capital_and_ld_risk_pool_inr`, `sales_engineer_margin_floor_pct` (default 25.0000), `vp_commercial_margin_floor_pct` (default 12.0000), `currency_code="INR"`. Out: `CommercialWaterfallQuoteResult` with per-line results and totals. Also `evaluate_partial_po`.
- **Evidence:** `src/core/systems/commercial_valuation_engine.py` (565 lines) — `evaluate_quote_waterfall`, `evaluate_partial_po`, `AbsorbingBottomValuationSemiring`, `ValuationLineSummary`.
- **Code quality verdict:** adapt — exact-Decimal waterfall math with margin floors is reusable; BUT note `contexts/commercial_pricing/aggregates.py` defaults scope to `OUT_OF_SCOPE_V1_TECHNICAL_ONLY` — pricing was deferred/technical-only in this attempt, so the engine is less exercised than the memory's prior-attempt fixtures. Confirm the Q-code/NR/P&F gross-up (reverse-engineered elsewhere) is wired before trusting it.
- **Nearest entry in CAPABILITY_MAP.md:** pricing/01 (Calculate a price) — proposed baseline.
- **New terms:** quote waterfall; NRE pool; absorbing-bottom semiring; margin floor. LEXICON has NR, P&F, Q-code (domain terms).

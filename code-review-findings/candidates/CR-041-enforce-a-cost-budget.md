# CR-041 — Enforce a cost budget

- **Kind:** capability
- **Proposed name:** Enforce a cost budget
- **Goal:** Govern AI/infra spend against envelopes (per tenant/service/session), metering usage and draining gracefully or hard-stopping when an envelope is exceeded.
- **Non-goals:** Model routing (CR-042); the kill switch UI action (part of CR-045).
- **Observed input and output:** In: metered usage + budget envelopes. Out: an allow/throttle/stop decision with the breached envelope. Exact-`Decimal` rupee governor.
- **Evidence:** `src/core/contexts/platform_operations/finops_budget_governor.py` ("4-Envelope Rupee Governor & Graceful Drain", Q-SS-36); `finops_calculator.py`; `demand_finops_governor.py`.
- **Code quality verdict:** reuse/adapt — a four-envelope rupee governor with graceful drain matches the INR staging/prod caps and hard-stop intent directly; keep the pure governor, re-point enforcement to Azure controls via a port.
- **Nearest entry in CAPABILITY_MAP.md:** operations/01 (Meter AI usage) + operations/02 (Enforce a cost budget) — proposed baselines.
- **New terms:** budget envelope; graceful drain. LEXICON has Cost budget, Kill switch.

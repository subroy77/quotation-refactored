# CR-042 — Route a model

- **Kind:** capability
- **Proposed name:** Evaluate a feature flag
- **Goal:** Choose which model slot serves a call by policy — India residency, quota split, and critic-diversity — so routing is config-driven, not hardcoded.
- **Non-goals:** Enforcing the budget (CR-041); metering.
- **Observed input and output:** In: a routing request + policy (residency, quotas). Out: a chosen model slot honouring a 75%/25% quota and critic-diversity. Pure policy kernel.
- **Evidence:** `src/core/contexts/platform_operations/model_routing_policy.py` ("Model Slot, India Residency, 75%/25% Quota & Critic-Diversity Policy", Q-SS-21).
- **Code quality verdict:** adapt — config-driven routing with residency + quota is exactly the "infra is a config switch" intent and reusable; the specific quota split is a parameter to confirm with the product owner.
- **Nearest entry in CAPABILITY_MAP.md:** config/03 (Evaluate a feature flag) — proposed baseline; also config-driven routing.
- **New terms:** model slot; residency policy; critic diversity. LEXICON has Feature flag, Configuration version.

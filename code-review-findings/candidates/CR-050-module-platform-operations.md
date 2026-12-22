# CR-050 — Module: Platform operations (Governance)

- **Kind:** module (bounded context)
- **Proposed name:** Platform operations
- **Goal:** First-class governance of who may act, what it costs, and how it runs: access/separation-of-duties, finops budget enforcement, model routing, SLA/QoS, kill switches.
- **Non-goals:** Domain logic of quoting or catalogue; audit event recording (separate audit context).
- **Observed input and output:** In: principals, metered usage, routing requests, policies. Out: authority decisions, budget allow/stop decisions, model-slot choices, drain/kill actions.
- **Evidence:** `src/core/contexts/platform_operations/` — `user_access_governance.py`, `finops_budget_governor.py`, `finops_calculator.py`, `model_routing_policy.py`, `turnaround_sla_governor.py`, `demand_finops_governor.py`, `fenced_job_lease_policy.py`, `demand_autonomy_and_qos_policy.py`.
- **Code quality verdict:** adapt, but split — ~8 policy kernels in one context, double the module size rule; maps to Techtrol's `access`, `operations`, and `config` (routing) modules and should split along those lines. The kernels themselves are pure and reusable (CR-041..043); this validates the "governance first-class" intent.
- **Nearest entry in CAPABILITY_MAP.md:** subdomain Governance (access, operations, config).
- **New terms:** QoS policy; fenced job lease; turnaround SLA governor. LEXICON has Performance SLO, Kill switch.

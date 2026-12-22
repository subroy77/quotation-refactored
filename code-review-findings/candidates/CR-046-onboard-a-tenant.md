# CR-046 — Onboard a tenant

- **Kind:** capability
- **Proposed name:** Version a configuration
- **Goal:** Onboard a tenant and bind it to a vertical pack and warm ring of sealed epochs, with its own policies, playbooks and formula registrations — no auto-seeding.
- **Non-goals:** The finops envelopes (CR-041); catalogue activation (CR-022).
- **Observed input and output:** In: tenant onboarding request + available vertical packs. Out: an onboarded tenant bound to sealed epochs; `LookupError('TENANT_NOT_ONBOARDED')` on unknown tenants.
- **Evidence:** `src/core/use_cases/catalog_stewardship/tenant_governance_and_finops_use_case.py` (3,024 lines) — `onboard_tenant`, `hydrate_warm_ring_from_sealed_epochs`, `list_available_vertical_packs`, `upsert_scenario_skill_playbook`, `register_or_escalate_formula_expression`.
- **Code quality verdict:** adapt — tenant-as-configuration bound to versioned packs matches "every entity is configuration, versioned and packaged"; but this is the largest module in the tree (3,024 lines) mixing onboarding, finops and playbooks — split hard. Note the project is single-tenant, so most multi-tenant machinery is likely not needed.
- **Nearest entry in CAPABILITY_MAP.md:** config/01 (Version a configuration) + config/02 (Activate a configuration version) — proposed baselines.
- **New terms:** vertical pack; warm ring; scenario skill playbook. LEXICON has Configuration version, Product pack.

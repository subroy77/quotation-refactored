# CR-063 — Run a skill playbook

- **Provenance (old code):**
  - Callers (path → function): `src/core/use_cases/quotation/execute_copilot_turn_use_case.py`, `demand_rfq_intake.py` (ContractedSkillPlaybook for a turn); `src/core/contexts/catalog_stewardship/epoch_release/static_cartridge_linker.py` (Linker Gate Check C11 on playbook budgets).
  - Real Techtrol data: scenario playbooks registered per tenant (`tenant_governance_and_finops_use_case.upsert_scenario_skill_playbook`); no shipped example run.
  - Tests / fixtures: none.
  - Source each rule cites: internal Hoare-contract token budgets (<=100/<=1200/<=400); no external standard.
- **Kind:** capability
- **Proposed name:** Run a skill playbook
- **Goal:** Verify and run an ordered, progressively-disclosed playbook of steps (a contracted skill) within token budgets, so an agent's procedure is declared configuration, not ad-hoc.
- **Non-goals:** The turn orchestration itself (CR-031, no-fit); attention-frame assembly (CR-064).
- **Observed input and output:** In: a `ContractedSkillPlaybook` (header + body slices + budgets). Out: a verified, budget-checked playbook with per-slice token counts and SHA-256. Pure verifier.
- **Evidence:** `src/core/systems/skill_playbook_engine.py` — `estimate_deterministic_subword_tokens`, `header_manifest_tokens`, `body_procedure_tokens`, slice SHA-256.
- **Code quality verdict:** reuse/adapt — declaring agent procedures as budgeted, versioned playbooks matches "every entity is configuration, versioned and packaged" and the new Playbooks section; keep the verifier, move the token-budget specifics into config.
- **Nearest entry in CAPABILITY_MAP.md:** **Playbooks** (`playbooks/README.md`) — ordered chains of MCP tool calls.
- **New terms:** contracted skill playbook; progressive disclosure; Hoare contract; token budget. LEXICON has MCP tool.

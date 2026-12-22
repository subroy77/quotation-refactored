# CR-071 — Reach safety consensus

- **Provenance (old code):**
  - Callers (path → function): `src/core/use_cases/catalog_stewardship/guild_compilation_use_case.py` (S4 safety critic / `cosign_family_safety_envelope`); ports `guild_specialist_ports.py`; adapters `foundry_guild_specialists_adapter.py`, `pg_guild_checkpoint_repository.py`.
  - Real Techtrol data: cosigns the safety envelope of a compiled family; no shipped example run.
  - Tests / fixtures: none.
  - Source each rule cites: 3-witness clean-room consensus rule; cites `IBR` among the safety standards it guards.
- **Kind:** capability
- **Proposed name:** Approve an ontology change
- **Goal:** Require independent multi-witness ("3-witness clean-room") agreement from safety critics before a compiled family's safety envelope is accepted, so no single extractor can pass unsafe safety data.
- **Non-goals:** The physical checks themselves (CR-023..026, CR-066); the human governance sign-off (that is the HITL concern).
- **Observed input and output:** In: candidate safety envelope + independent critic witnesses. Out: a consensus accept/hold verdict. Contract pure; critics are model adapters.
- **Evidence:** `src/core/contexts/catalog_stewardship/guild_extraction/safety_consensus_critic.py` — 3-witness clean-room safety consensus + Agent-5 critic.
- **Code quality verdict:** adapt — multi-witness consensus on safety is a strong governance pattern (defence in depth for the safety-critical path); keep the consensus rule, treat the critics as swappable, metered model adapters behind a port.
- **Nearest entry in CAPABILITY_MAP.md:** concern **Human-in-the-loop review** (`concerns/human-in-the-loop-review.md`) + ontology/02 (Approve an ontology change) for safety data.
- **New terms:** 3-witness consensus; clean-room critic; safety envelope cosign. Not in LEXICON.

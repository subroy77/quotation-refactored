# CR-044 — Record a WORM audit event

- **Kind:** capability
- **Proposed name:** Record an audit event
- **Goal:** Record each governed action as an append-only, notarised (write-once) audit event, so every decision is attributable and replayable.
- **Non-goals:** Tracing a call's timing/cost (a sibling verb); replay (CR-045).
- **Observed input and output:** In: an action + principal + payload. Out: an append-only notarised event via `GovernanceWormNotaryPort`.
- **Evidence:** `sidecars/guardrail_notary/`; `GovernanceWormNotaryPort` (depended on by nearly every catalogue/quote use case, e.g. `cartridge_assembly_use_case`, `epoch_release_use_case`).
- **Code quality verdict:** adapt — a single notary port used everywhere is the right shape for first-class governance; the sidecar deployment is an infra choice to revisit, but the append-only contract is reusable.
- **Nearest entry in CAPABILITY_MAP.md:** audit/01 (Record an audit event) — proposed baseline.
- **New terms:** WORM notary; guardrail sidecar. LEXICON has Audit event.

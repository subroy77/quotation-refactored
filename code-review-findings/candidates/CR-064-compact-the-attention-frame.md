# CR-064 — Compact the attention frame

- **Provenance (old code):**
  - Callers (path → function): `src/core/use_cases/quotation/execute_copilot_turn_use_case.py`, `turn_mediator.py` (builds the prompt frame for a model call).
  - Real Techtrol data: assembles frames from live case state + playbooks; no shipped example run.
  - Tests / fixtures: none.
  - Source each rule cites: internal prompt-cache / prefix-pin discipline; no external standard.
- **Kind:** capability (cross-cutting concern)
- **Proposed name:** Compact the attention frame
- **Goal:** Assemble a deterministic four-zone model-input frame with a stable cacheable prefix (prefix pin), so prompt-cache hits are maximised and token cost cut without changing the result.
- **Non-goals:** Metering spend; routing the model (CR-042); the playbook content (CR-063).
- **Observed input and output:** In: case state handles + leaf-skill/playbook SHAs. Out: a four-zone frame + a stable prefix-epoch SHA-256. Pure assembler.
- **Evidence:** `src/core/systems/attention_frame_compactor.py` — `build_four_zone_frame`, `compute_cognitive_prefix_epoch_sha256`, `build_compact_handle_wire_token`.
- **Code quality verdict:** reuse/adapt — deterministic prefix-pinned frames are a legitimate cost lever (prompt caching) and support the cost-first budgets; it is plumbing, best treated as middleware around model calls.
- **Nearest entry in CAPABILITY_MAP.md:** concern **AI usage metering / Cost budget** (`concerns/ai-usage-metering.md`) — cost-reduction plumbing, not a domain capability.
- **New terms:** attention frame; prefix pin; four-zone frame; prompt-cache epoch. Not in LEXICON.

# CR-045 — Verify offline replay

- **Kind:** capability
- **Proposed name:** Replay an RFQ
- **Goal:** Re-run an RFQ from its recorded events and cassettes with zero network calls and verify it reproduces the same result (a "courtroom" replay).
- **Non-goals:** Recording events (CR-044); live tracing.
- **Observed input and output:** In: an RFQ's event log + recorded model/retrieval cassettes. Out: a pass/fail replay verification. Zero-RPC.
- **Evidence:** `src/core/use_cases/quotation/verify_offline_replay_use_case.py` (275 lines) — `verify_offline_replay_async`.
- **Code quality verdict:** reuse/adapt — deterministic offline replay from cassettes is exactly the replay/reproducibility intent and is a compact, well-scoped verb; a strong candidate to keep.
- **Nearest entry in CAPABILITY_MAP.md:** audit/03 (Replay an RFQ) — proposed baseline.
- **New terms:** cassette; zero-RPC replay; courtroom replay. LEXICON has Replay, Cassette.

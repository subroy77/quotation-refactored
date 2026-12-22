# CR-054 — Trace a capability call

- **Provenance (old code):**
  - Callers (path → function): `src/adapters/driven/observability/otel_bootstrap.py` (W3C `traceparent` propagator + drain-exit flush); surfaced by `src/adapters/driving/web_api/ops_trace_router.py` ("Workflow Flight Recorder & Dev Trace X-Ray").
  - Real Techtrol data: traces real runtime calls; no shipped example.
  - Tests / fixtures: none.
  - Source each rule cites: W3C Trace Context + OpenTelemetry (industry observability standards).
- **Kind:** capability (cross-cutting concern, not a domain capability)
- **Proposed name:** Trace a capability call
- **Goal:** Record one call across services with timing and cost, propagating a W3C trace context, and expose it for inspection/replay.
- **Non-goals:** Recording the audit event (CR-044); metering spend (part of cost-budget).
- **Observed input and output:** In: a call + inbound `traceparent`. Out: a propagated span with timing; flushed at drain exit.
- **Evidence:** `src/adapters/driven/observability/otel_bootstrap.py`; `src/adapters/driving/web_api/ops_trace_router.py`.
- **Code quality verdict:** reuse/adapt — a lean OpenTelemetry propagator with noise filtering and a drain-exit flush; keep as middleware applied around every call.
- **Nearest entry in CAPABILITY_MAP.md:** concern **Distributed trace** (`concerns/trace.md`, formerly audit/02).
- **New terms:** traceparent; flight recorder; drain-exit flush. LEXICON has Distributed trace.

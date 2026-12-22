# CR-055 — Lease a background job

- **Provenance (old code):**
  - Callers (path → function): `src/core/systems/instant_drain_admission_guard.py` (interactive-gateway drain guard) + `src/core/contexts/platform_operations/fenced_job_lease_policy.py` (fenced queue, sliding lease, ETag poller), realised by `src/adapters/driven/queue/pg_fenced_job_queue_adapter.py`; drained by the workers in `src/adapters/driving/workers/`.
  - Real Techtrol data: governs the OCR / catalogue-ingestion worker queues; no shipped example.
  - Tests / fixtures: none.
  - Source each rule cites: internal queue/lease discipline (fencing tokens); no external standard.
- **Kind:** capability (cross-cutting concern)
- **Proposed name:** Lease a background job
- **Goal:** Admit slow work to a queue, hand a worker a fenced, progress-proved sliding lease, and let callers poll progress by ETag, so long jobs scale to zero without double-execution.
- **Non-goals:** The domain work each job performs (OCR, compile); cost metering.
- **Observed input and output:** In: a job request + lease/fencing token. Out: a leased job with progress ETags; drain-admission decision at the interactive gateway.
- **Evidence:** `src/core/systems/instant_drain_admission_guard.py`; `src/core/contexts/platform_operations/fenced_job_lease_policy.py`; `src/adapters/driven/queue/pg_fenced_job_queue_adapter.py`.
- **Code quality verdict:** reuse/adapt — fenced leases + progress ETags are the right primitive for scale-to-zero workers (matches the intent's queue-triggered workers); keep pure policy, Postgres/queue behind a port.
- **Nearest entry in CAPABILITY_MAP.md:** concern **Background job** (`concerns/background-job.md`, formerly operations/03).
- **New terms:** fenced lease; sliding lease; drain-admission guard; ETag poller. LEXICON has Background job.

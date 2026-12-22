# CR-015 — Import a catalogue source

- **Kind:** capability
- **Proposed name:** Import a catalogue source
- **Goal:** Admit a catalogue/brochure document into the knowledge pipeline: preflight, quarantine-stage by hash, and open a build session for extraction.
- **Non-goals:** Extracting the grammar (CR-016); activating a version (CR-022). This is the catalogue-side sibling of CR-001.
- **Observed input and output:** In: upload batch (files, SAS session). Out: a staged source + session; rolling build summary. Zero SQL/adapter imports in the use case.
- **Evidence:** `src/core/use_cases/catalog_stewardship/ingestion_and_session_use_cases.py` — `preflight_upload_batch`, `upload_inline_quarantine_file`, `mint_sas_upload_session`, `commit_sas_upload_session`; worker `src/adapters/driving/workers/catalog_ingestion_worker.py`.
- **Code quality verdict:** adapt — the preflight + SAS session + quarantine-staging flow is reusable and mirrors CR-001 (consolidate the two intake paths behind one shared object store).
- **Nearest entry in CAPABILITY_MAP.md:** catalogue/01 (Import a catalogue source) — proposed baseline.
- **New terms:** build session; rolling build summary. Not in LEXICON.

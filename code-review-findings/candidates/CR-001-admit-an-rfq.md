# CR-001 — Admit an RFQ

- **Kind:** capability
- **Proposed name:** Admit an RFQ
- **Goal:** Accept one inbound submission as an RFQ on record: stream it, identify each object by content hash, deduplicate, and stage it behind an intake quarantine.
- **Non-goals:** OCR, classification, extraction, party matching, pricing. (Those are separate verbs the orchestrator here also bundles — see CR-002/003.)
- **Observed input and output:** In: buyer packet artifacts (filename, bytes stream, declared SHA-256), principal + permission. Out: a quote case with a sealed epoch pin and a staged, hashed object manifest. Types: `PreOcrPacketInspectionHint`, `AuthenticatedPrincipal`, SHA-256 lowercase strings; `Decimal` sizes, no floats.
- **Evidence:** `src/core/use_cases/quotation/admit_buyer_packet_use_case.py` — `AdmitBuyerPacketUseCase.create_or_import_case_async`, `stage_quarantine_artifact_stream_async`, `check_artifact_hashes_ro_async`, `admit_buyer_packet_async`. 25 MiB direct-stream SHA-256 parity staging + 250 MiB SAS preflight; `_validate_sha256_lower`, `_sanitize_filename`, content-hash identity and dedupe.
- **Code quality verdict:** adapt — the hashing, streaming-size parity, dedupe and filename sanitisation are solid and directly reusable; the surrounding "quarantine Wall-1/Wall-5 chiral airlock" apparatus is over-engineered and should be dropped, and the 1,300-line god-class split.
- **Nearest entry in CAPABILITY_MAP.md:** rfq/01 (Admit an RFQ) — approved baseline.
- **New terms:** quarantine airlock; User Delegation SAS (Azure Blob pre-signed upload). Not in LEXICON.

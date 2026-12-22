# CR-003 — Extract document text

- **Kind:** capability
- **Proposed name:** Extract document text
- **Goal:** Produce the text and page anchors of a document, reading its text layer where present and running OCR where it is not, with deterministic page/anchor ordering.
- **Non-goals:** Classification (CR-002), requirement extraction, vision/CAD extraction (a sibling verb bundled in the same coordinator).
- **Observed input and output:** In: admitted object pages. Out: per-page text + spatial anchors keyed by `(source_doc_sha256, page_num, lexo_rank)`. Parallel read-only fan-out under `asyncio.TaskGroup`.
- **Evidence:** `src/core/use_cases/quotation/intake_dossier_coordinator.py` — `coordinate_intake_dossier_async`, `DocumentExtractionWorkerPort` + `VisionCadExtractionWorkerPort` fan-out; `src/adapters/driven/ocr/`; `src/adapters/driving/workers/ingestion_drain_handlers.py`; spatial anchors in `src/core/contexts/catalog_stewardship/ingestion/spatial_anchors.py`.
- **Code quality verdict:** adapt — deterministic ordering and the port split (text vs vision worker) are good and match the hexagonal target; the coordinator also carries scope-routing and "tri-organ severability" concerns that are separate verbs and should be lifted out.
- **Nearest entry in CAPABILITY_MAP.md:** document/02 (Extract text) and document/03 (Recognise text) — two baselines; this candidate spans both.
- **New terms:** lexo-rank (lexicographic ordering key); spatial anchor. Not in LEXICON.

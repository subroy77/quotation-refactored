# CR-002 — Classify a document

- **Kind:** capability
- **Proposed name:** Classify a document
- **Goal:** Assign each admitted document a document type, in a two-stage pre-OCR / post-OCR pass, with a confidence and the evidence used.
- **Non-goals:** Text extraction/OCR itself (CR-003), requirement extraction, redaction.
- **Observed input and output:** In: an admitted object (bytes / early text layer, page annotations). Out: a document-type label with confidence and signals. Pure symbolic adjudicators, exact `Decimal`.
- **Evidence:** `src/core/contexts/intake_triage/airlock_classifier.py` (two-stage Gate-0 pre-OCR + post-OCR title-block adjudicators); `src/core/systems/pdf_annotation_classifier.py` (four-modality PDF annotation classification); `src/core/use_cases/catalog_stewardship/corpus_triage_use_case.py` (lock-free corpus classification + non-destructive re-classification diff).
- **Code quality verdict:** adapt — the symbolic, float-free classifiers and the PDF-annotation taxonomy are reusable; strip the "airlock/chiral" framing and the CAS advisory-lock staging that belongs to the ingestion store, not the classifier.
- **Nearest entry in CAPABILITY_MAP.md:** document/05 (Classify a document, formerly rfq/02) — approved baseline.
- **New terms:** title-block adjudicator; re-classification diff. Not in LEXICON.

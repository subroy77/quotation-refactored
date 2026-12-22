# CR-004 — Redact a document

- **Kind:** capability
- **Proposed name:** Redact a document
- **Goal:** Remove or mask sensitive content (internal costing columns, buyer-identifying cells) from a document before it is used downstream, producing a wire-safe projection.
- **Non-goals:** Classification, extraction. Access-control enforcement (that is a Governance verb).
- **Observed input and output:** In: a spreadsheet/table document with typed columns. Out: a masked "structural silhouette" projection + a redacted blob URI. Exact-`Decimal` masker, column classifier.
- **Evidence:** `src/core/contexts/intake_triage/chiral_redaction.py` (exact-Decimal structural silhouette masker + column classifier; `classify_spreadsheet_columns_chiral`). Referenced by the intake coordinator's mandatory `redacted_projection_blob_uri`.
- **Code quality verdict:** adapt — the column-classification + structural masking logic is reusable and float-free; "chiral" naming is invented jargon and should become redaction/masking per LEXICON.
- **Nearest entry in CAPABILITY_MAP.md:** document/04 (Redact a document) — proposed baseline.
- **New terms:** structural silhouette mask. Not in LEXICON (LEXICON has Redaction).

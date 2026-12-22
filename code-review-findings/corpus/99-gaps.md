# Gaps, missing kinds, and open questions

## Kinds present but thin (fixture/coverage risk)
- drawing: only 2 explicitly classified + a handful of DRG scans. Fabrication-dimension extraction has little ground truth here — may need more samples before trusting that adapter.
- certificate (2), purchase_order (2): too few to generalise a parser; treat as provenance context in R1, not a parsed input.
- csv (2), ext_links (1), partial_or_sparse_text (1): single-digit edge cases — real but under-sampled; adapters must handle them, tests cannot be statistically broad.

## Kinds the pipeline will need but the corpus does NOT contain
- **Outbound issued quote / proposal document (quote module).** The corpus has prior technical offers (input), but no example of OUR final issued proposal as a generated artifact. quote/04 (send a quote) has no reference output here — flagged in memory too.
- **RFI document (request-for-information) as an outbound artifact.** Intent brief says RFI is almost always needed, but no RFI template/output object exists in this corpus.
- **Email / correspondence envelopes.** Enquiries arrive as mail-drops per the intent brief, but the corpus is the extracted documents only — no .eml/.msg headers, routing, or sender metadata. Party-match and intake-from-mail cannot be fixture-tested from this corpus.
- **Safety-approval records.** No approver sign-off artifacts present; safety-approver step (deferred to post-R1) has no reference data.

## Open questions for the Cartographer / design
1. Reading order for the 159 untagged enquiry/spec PDFs: confirm the design delegates order to the layout model (Docling/Azure) and adds a verification pass, rather than recomputing lexoblock order in code (the prior failure). 
2. Glyph-coverage probe threshold: what Unicode-coverage % flips an object from text-layer to image-first? 184 objects depend on this gate; it must be a tunable, not hard-coded.
3. External-workbook links (1 object): resolve at ingest, or flag-and-require-human? No resolver exists offline.
4. Nameplate photos: confirm vision model (not OCR) is the default for the image bucket; 72-144 dpi screenshots + skewed phone photos will defeat plain OCR.
5. Content-dedupe policy: 9 duplicate SHA sets span RFQ folders. Confirm dedupe keeps all provenance paths under one content hash (needed for cross-RFQ reuse) rather than discarding duplicates.
6. Catalogue table extraction: 87/105 catalogues are image-first; confirm document/06 (Extract tables and figures) is in R1 scope for catalogue grids, else ordering-info coverage is ~17%.

## Coverage statement
- All 612 objects profiled; 13 kinds and 15 edge-case classes identified; every edge-case class has ≥1 fixture candidate. The gaps above are objects the pipeline needs that this corpus cannot supply — they must be sourced separately before the affected adapters are built.

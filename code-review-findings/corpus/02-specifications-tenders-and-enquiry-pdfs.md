# Kind: enquiry documents, specifications, tenders (enquiry PDFs) — 188 enquiry_document + 34 specification

All under `02_enquiries_raw/7101-7200/`. These are the inbound RFQ bodies: buyer enquiry PDFs, tender requirement extracts, technical specifications, GTC / terms-and-conditions documents.

## Format mix (enquiry_document + specification)
- Mostly PDF; some DOCX (e.g. `7110 TECHNICAL.docx`, `7179 GTC CORRECTION AND UPDATE.docx`).

## Enquiry-PDF text-extractability (238 PDFs sampled across enquiry + spec)
- clean_text: **119**
- broken_glyphs: **106** (fonts_no_unicode / type3_fonts — text layer present but not decodable)
- scan: **13** (no text layer)
- **~50% of enquiry PDFs need OCR/vision.** Content-based classification (document/05 Classify a document) cannot rely on an extractable text layer alone.

## Portal / buyer-system exports seen
- GeM-Bidding PDFs (Government e-Marketplace).
- Ariba technical offer PDF (`7117-0269 TECHNICAL OFFER submitted in ariba.pdf`).
- `project_details_vendor_report` PDFs.
- `tender_requirement_...` extracts (SAP/portal timestamped filenames).

## Edge cases concentrated here
- acroform (47): fillable PDF forms — the data lives in form fields, not the content stream. Extracting only the text layer loses the answers.
- tagged_pdf (53): structure tags present (reading order may be trustworthy — the exception to RFI-001).
- type3_fonts (58) and fonts_no_unicode (184) heavily overlap enquiry PDFs.
- page_rotated (13): orthogonal rotation (90/270) — raster + bbox must honour /Rotate.

## Examples
- `02_enquiries_raw/7101-7200/7117-ENQ.pdf` [434d8df46cd3] — clean.
- `02_enquiries_raw/7101-7200/7175-ENQ.pdf` [4bedd81f3824] — type3 + no-unicode (image-first).
- `02_enquiries_raw/7101-7200/7178-SIM-17-101983-MP-3309-00005-0000-01 (1).pdf` [347d469f7874] — acroform + tagged.
- `02_enquiries_raw/7101-7200/7191-Specification.pdf` [ffcc76519ce2] — specification.
- `02_enquiries_raw/7101-7200/7179-Section-2 GTC signed c.pdf` [f6d9568facd2] — GTC / terms.
- `02_enquiries_raw/7101-7200/7109-tender_requirement_2026-07-31-...` [c6c84f9077af] — portal tender extract.

## Adapter implications
- Pipeline must: (1) try form-field extraction for acroform, (2) prefer tag-derived reading order when tagged, (3) fall to raster+vision when glyphs are broken.
- Filename is not a reliable kind signal (ENQ.pdf vs tender_requirement vs Specification all carry overlapping content) — classify by content.

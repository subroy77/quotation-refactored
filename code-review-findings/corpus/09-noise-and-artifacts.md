# Kind: noise_or_artifact (15 objects) — intake must skip or quarantine

Non-document objects that appear in the drops and must NOT be ingested as enquiry content.

## Members
- Office owner-lock artifacts `~$*.docx` / `~$*.doc` (mime octet-stream): `~$7156.docx` [d0036a5143c3], `~$79 GTC CORRECTION AND UPDATE.docx` [5c8372748198], `~$7136.docx` [d12eaf24e1dd], `~$7177.docx` [67c20a43f016], `~$94-SPECS.doc` [52641e25bc23].
- Filesystem cruft: `.DS_Store` [c1c964b951bc], `02_enquiries_raw/.DS_Store` [c776c1427850], `Thumbs.db` [8db77e17b1f0].
- These contribute the bulk of mime_ext_mismatch (12): a `.docx`/`.doc` name whose bytes are not an OOXML/OLE2 document.

## Adapter implications
- Admit-an-RFQ (rfq/01) noise-removal must exclude: any basename starting `~$`, `.DS_Store`, `Thumbs.db`, and `.db` sidecars — BEFORE hashing/manifest, or they inflate the manifest and dedupe.
- Decide noise by a sniff (magic bytes), not extension: the `~$` documents claim `.docx` but are lock stubs; `7194-SPECS.doc` claims `.doc` but is HTML. A content sniff is mandatory at intake.

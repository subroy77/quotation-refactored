# Kind: description_doc (114) — Word documents

Under `02_enquiries_raw/7101-7200/`. These are the free-text enquiry/description bodies our own team or buyers authored: scope notes, item descriptions, correspondence, correction-and-update memos.

## Format
- docx 119 (counting specification/offer docx too), legacy doc 2. Within description_doc: predominantly docx.
- 104 of the Word documents carry embedded images (embedded_images flag) — scope often includes pasted screenshots / sketches, so text extraction alone loses content.

## Filename unreliability (key signal)
- Many are opaque: `7143.docx` [f181231df0d2], `7136R1.docx` [9f4c13288d0a], `7155.docx` [c76290e056b6], `RIDDHI.docx` [e2feeafddcdc], `UNIKVERSAL.docx` [05061201e504], `7179.docx` [fdc7d5475533]. Name gives no kind — content-based classification required.

## Legacy / artifact edges
- Legacy `.doc` (OLE2): e.g. `~$94-SPECS.doc` is actually an owner-lock artifact; one real `7194-SPECS.doc` sniffs as text/html (mime_ext_mismatch) — a .doc extension that is not a Word binary.

## Adapter implications
- Word adapter must extract BOTH paragraph text AND embedded images (then vision the images), and read tables.
- Treat the embedded image stream as first-class; ~91% of these documents have images.
- Do not infer kind from filename stem.

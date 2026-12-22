# Fixture candidates (~10 per kind, covering every edge case)

Each row = a real object to use as a test fixture, by path + SHA-256 prefix, with the expected extraction result in words. No real content is copied here; the adapter test reads the object from the read-only reference folder by path and asserts the expectation. Each edge case from 90-edge-cases.md is covered by at least one fixture (marked [EC: ...]).

## Catalogue / ordering-information
- `01_catalogs_and_manuals/Catalogue/Unitrol.pdf` [fd24a633bedb] — clean text layer; expect the ordering-info grid extracted as a table with model-code columns. [EC: clean baseline]
- `01_catalogs_and_manuals/Catalogue/ULTRATROL.pdf` [261977f29b1b] — broken glyphs; expect text-layer probe to FAIL and the adapter to route to vision/OCR, then recover the grid. [EC: fonts_no_unicode]
- `01_catalogs_and_manuals/Catalogue/ALLPRONIX AL40 - AL100.pdf` [acbba2055660] — sparse text; expect partial-text detection to trigger full raster, not a half-empty parse. [EC: partial_or_sparse_text]
- `01_catalogs_and_manuals/Catalogue/Thermocouple Sensors.pdf` [3a2a768a7735] — expect family = Thermocouple Sensors, grid rows for sensor configuration.

## Enquiry PDF / specification / tender
- `7117-ENQ.pdf` [434d8df46cd3] — clean; expect readable enquiry body + buyer/RFQ fields. [EC: clean baseline]
- `7175-ENQ.pdf` [4bedd81f3824] — type3 + no-unicode; expect text probe FAIL → OCR path. [EC: type3_fonts]
- `7178-SIM-...-01 (1).pdf` [347d469f7874] — acroform + tagged; expect form-field values extracted AND tag-order honoured. [EC: acroform, tagged_pdf]
- `7139R1-ENQ.pdf` [8c78ada15478] — tagged; expect reading order from tags, not recomputed. [EC: tagged_pdf]
- `7109-tender_requirement_...` [c6c84f9077af] — portal tender extract; expect classification = specification/tender despite generic name. [EC: filename-unreliable]
- `7179-Section-2 GTC signed c.pdf` [f6d9568facd2] — terms/GTC; expect classification = terms, not enquiry body.

## Datasheet
- `7165-Datasheet -LG - 1916 Rev 0.pdf` [412207b81fe8] — tagged datasheet; expect key-value attribute grid for a level gauge.
- `7185-QA-51 PI Datasheet.pdf` [529fe6b110d9] — scan, no text; expect OCR/vision path and attribute recovery, NOT empty. [EC: no_text_layer_scan]

## Spreadsheet / tag-list / portal export
- `7154-PRICE.xlsx` [28697ddf5133] — multi-sheet; expect ALL sheets enumerated. [EC: multi_sheet]
- `7121-procol_event_rfx_technical-RFX-40108.xlsx` [ed9c82f29b48] — hidden sheets; expect hidden technical tab read. [EC: hidden_sheets]
- `7140-ENQ SPEC LEVEL SWITCH.xls` [097b4684a57b] — legacy OLE2; expect xls reader path, data recovered. [EC: legacy_ole2]
- `7112-...Callibration Pot- Rev A.xlsx` [63d69989bd99] — external link; expect link detected and flagged, not silently zero. [EC: ext_links]
- `7110-final_format_pune_techtrol...csv` [9c3ca35c90c2] — portal csv; expect header-not-at-A1 handled. [EC: csv]
- `7179R2-Price Schedule Tag Wise.xlsx` [fa9e0358abb7] — tag-wise schedule; expect per-tag rows for Group-line-items.

## Image / nameplate
- `7190-WhatsApp Image 2026-08-10 at 5.58.24 PM (1).jpeg` [0c508df73081] — phone photo portrait; expect skew/perspective handling before OCR. [EC: phone-photo]
- `7185-QA-51 DPT Specifications.png` [03bd065b80d5] — low dpi screenshot; expect upscale/vision, usable extraction. [EC: low_dpi_image]
- `7143-img.jpg` [978d00fb21e3] — nameplate/product photo; expect vision extraction of model code/serial.
- `7185-price.png` [70021293ddf7] — expect content-dedupe against `7185-cp.png` (same SHA). [EC: dedupe]

## Drawing
- `7103-DRG 2502602.000-001 R1.pdf` [ffb1a1223129] — rotated + no text; expect /Rotate honoured, bbox aligned, vision dimension read. [EC: page_rotated, no_text_layer_scan]
- `7175-FONL259009 - GAD (1) (1).pdf` [5e9e75c3d379] — GAD; expect drawing classification + callout extraction via vision.

## Offer / PO / certificate
- `7111-EUREKA OFFER 4103.pdf` [f30f9e761619] — competitor offer; expect classification = prior_offer, vendor = EUREKA.
- `7117-0269 TECHNICAL OFFER submitted in ariba.pdf` [b7c2750b1adc] — our Ariba offer (acroform); expect offer + form-field data.
- `7108-DPS-2425-PO-0260 Pune Techtrol...` [e5c0120c0792] — expect classification = purchase_order linked to RFQ 7108.

## Word document / description
- `7143.docx` [f181231df0d2] — opaque name + embedded images; expect text + vision-of-images, classify by content. [EC: embedded_images, filename-unreliable]
- `RIDDHI.docx` [e2feeafddcdc] — opaque name; expect content-based classification.

## Noise / artifact
- `~$7156.docx` [d0036a5143c3] — owner-lock stub; expect intake to EXCLUDE before hashing. [EC: mime_ext_mismatch]
- `Thumbs.db` [8db77e17b1f0] / `.DS_Store` [c1c964b951bc] — expect intake to EXCLUDE as noise.

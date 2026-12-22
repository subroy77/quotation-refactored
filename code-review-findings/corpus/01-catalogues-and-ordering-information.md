# Kind: catalogue / ordering-information (105 objects)

All under `01_catalogs_and_manuals/Catalogue/`. These are Techtrol product catalogues: each carries the ordering-information grid (model-code grammar) that drives product configuration (catalogue/05 Build a configuration model, mapping Decode a model code).

## Format
- 105 PDFs, one per product family.

## Text-extractability (decisive for the adapter)
- clean_text: **18** — text layer extracts cleanly.
- text_but_broken_glyphs: **79** — a text layer exists but glyphs carry no Unicode map (fonts_no_unicode / type3_fonts), so `pdftotext` returns mojibake. Treat as image-first.
- scan_no_text: **8** — no text layer at all; pure raster.
- **Net: only 18/105 (17%) are safe to parse as text. ~83% need OCR or vision.** This is the single biggest finding for catalogue/05 and confirms RFI-001.

## Observed families (filename-derived, not parsed content)
ULTRATROL, MVFSL, CDS, ULTRAXR, Unitrol, Thermocouple Sensors, Thermowell, TBDS, TLICP, RFS, LLT, DTL, TSC, TCCT, VRS, DRFA, ADS, CPT, RFA, G-TROL, INTROL-AQUA, HLT, FBG, TSG, FPSB, INTROL-140, ALLPRONIX AL40-AL100, Short Form_Overseas.

## Examples (path + SHA-256 prefix)
- `01_catalogs_and_manuals/Catalogue/ULTRATROL.pdf` [261977f29b1b]
- `01_catalogs_and_manuals/Catalogue/MVFSL.pdf` [c66bcd8c7d76]
- `01_catalogs_and_manuals/Catalogue/CDS.pdf` [0faef27e6670]
- `01_catalogs_and_manuals/Catalogue/ULTRAXR.pdf` [6c90457a4e93]
- `01_catalogs_and_manuals/Catalogue/Unitrol.pdf` [fd24a633bedb]
- `01_catalogs_and_manuals/Catalogue/Thermocouple Sensors.pdf` [3a2a768a7735]
- `01_catalogs_and_manuals/Catalogue/ALLPRONIX AL40 - AL100.pdf` [acbba2055660] — sparse/partial text layer (one of the broken ones).

## Adapter implications
- A catalogue adapter must sniff content, not trust the text layer. Default path = rasterise @300 DPI + vision/OCR; use the clean text layer only when a glyph-coverage probe passes.
- Ordering-info grids are tabular; table extraction (document/06 Extract tables and figures) is required, not plain text.

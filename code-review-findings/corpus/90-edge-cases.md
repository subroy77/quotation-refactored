# Edge cases (edge case x count x example x prior-attempt failure)

Deterministic probes over all 612 objects. "⚠ prior failure" = a condition the first production attempt handled poorly (per RFI-001). The adapter set must cover every row here before build, so we do not re-version adapters.

| Edge case | Count | Example (path · SHA prefix) | Prior-attempt failure? |
|---|---|---|---|
| fonts_no_unicode (text layer present, no ToUnicode CMap → mojibake) | 184 | `7175-ENQ.pdf` · 4bedd81f3824 | ⚠ yes — glyph decode produced garbage; must OCR instead |
| embedded_images (images inside docx/xlsx/pdf) | 117 | `7143.docx` · f181231df0d2 | ⚠ yes — images ignored, scope lost |
| type3_fonts (Type3/embedded glyph programs) | 58 | `7153-ENQ.pdf` · d56169a01c38 | ⚠ yes — same mojibake class |
| tagged_pdf (structure tags present) | 53 | `7139R1-ENQ.pdf` · 8c78ada15478 | no — tags are the reliable reading-order source |
| acroform (fillable form fields) | 47 | `7178-SIM-...-01 (1).pdf` · 347d469f7874 | ⚠ yes — field values not extracted |
| no_text_layer_scan (pure raster, 0 text) | 21 | `7185-QA-51 PI Datasheet.pdf` · 529fe6b110d9 | ⚠ yes — nothing extracted without OCR |
| page_rotated (orthogonal 90/270) | 13 | `7103-DRG 2502602.000-001 R1.pdf` · ffb1a1223129 | ⚠ yes — bbox/anchoring misaligned on rotated pages |
| multi_sheet (workbook >1 tab) | 13 | `7154-PRICE.xlsx` · 28697ddf5133 | ⚠ yes — only first sheet read |
| mime_ext_mismatch (bytes ≠ extension) | 12 | `~$7156.docx` · d0036a5143c3 ; `7194-SPECS.doc` (html) | ⚠ yes — trusted extension, crashed/garbaged |
| legacy_ole2 (.xls/.doc binary) | 10 | `7140-ENQ SPEC LEVEL SWITCH.xls` · 097b4684a57b | ⚠ yes — openpyxl cannot read; skipped |
| low_dpi_image (72-144 dpi screenshot) | 5 | `7185-QA-51 DPT Specifications.png` · 03bd065b80d5 | ⚠ yes — OCR accuracy poor |
| hidden_sheets (hidden workbook tabs) | 3 | `7121-procol_event_rfx_technical-RFX-40108.xlsx` · ed9c82f29b48 | ⚠ yes — hidden tabs never read |
| csv (portal flat export) | 2 | `7110-final_format_pune_techtrol...` · 9c3ca35c90c2 | no |
| ext_links (external-workbook reference) | 1 | `7112-...Callibration Pot- Rev A.xlsx` · 63d69989bd99 | unknown — value may be unresolved |
| partial_or_sparse_text (thin text layer) | 1 | `ALLPRONIX AL40 - AL100.pdf` · acbba2055660 | ⚠ yes — partial extraction mistaken for complete |

## Cross-cutting, corpus-wide
- **Reading order is NOT in the bytes** for untagged PDFs (159 of 212 enquiry/spec PDFs are untagged). Computing lexoblock order in code failed before; delegate order to the layout model and verify, do not re-derive.
- **Content dedupe needed across RFQ folders.** 9 duplicate SHA sets, e.g. GTC `6e1e97a8...` shared across RFQ 7109 and 7110; `tender_requirement`, `CQ Reply`, `GeM-Bidding` duplicated flat vs subfolder; `7185-price.png` == `7185-cp.png`. Dedupe on content hash, keep all provenance paths.
- **Filename carries no reliable kind.** ENQ.pdf, 7143.docx, RIDDHI.docx, tender_requirement all overlap. Classification must be content-based (document/05).
- **~83% of catalogues and ~50% of enquiry PDFs are not cleanly text-extractable.** Image-first is the default path, text-layer the exception gated by a glyph-coverage probe.

## Prior-failure checklist (from RFI-001, confirmed in corpus)
1. Glyph decode without a Unicode map → mojibake. ✅ present (184).
2. bbox/anchoring on rotated pages. ✅ present (13).
3. lexoblock ordering computed in code. ✅ relevant (159 untagged PDFs).
4. Rasterisation quality on low-dpi/scan. ✅ present (21 scans + 5 low-dpi).

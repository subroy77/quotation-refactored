# Kind: datasheet (8 objects)

Instrument datasheets attached to enquiries, under `02_enquiries_raw/7101-7200/`. These are per-instrument specification sheets (PI = pressure indicator, LT = level transmitter, PT = pressure transmitter, TT = temperature transmitter, LG/LC gauges).

## Format
- 8 PDFs. Several are scans with **no text layer** (no_text_layer_scan) — the 7185-QA-51 set especially.

## Examples
- `02_enquiries_raw/7101-7200/7185-QA-51 PI Datasheet.pdf` [529fe6b110d9] — scan, no text.
- `02_enquiries_raw/7101-7200/7185-QA-51 LT Datasheet.pdf` [117f8b300a21] — scan, no text.
- `02_enquiries_raw/7101-7200/7185-QA-51 PT Datasheet.pdf` [bb591839314f]
- `02_enquiries_raw/7101-7200/7185-QA-51 TT Datasheet.pdf` [2a4761b1afc3]
- `02_enquiries_raw/7101-7200/7165-Datasheet -LG - 1916 Rev 0.pdf` [412207b81fe8] — tagged.
- `02_enquiries_raw/7101-7200/7165-Datasheet -LC - 1916 Rev 0.pdf` [b6344ac68182]

## Adapter implications
- Datasheets are the richest source of required attributes for requirement extraction, but the 7185 set is image-only — attribute extraction here is OCR/vision-bound.
- Datasheets are form-like grids (label : value): table + key-value extraction, not prose.

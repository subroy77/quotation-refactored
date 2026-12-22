# Kind: spreadsheet (99) + tag_list_index (11) — 110 workbooks total

Under `02_enquiries_raw/7101-7200/`. Two sub-roles: price schedules / tag-wise schedules (commercial), and technical tag lists / deviation sheets / instrument index.

## Format
- xlsx 102, xls 6 (legacy OLE2), csv 2.

## Structure edge cases
- multi_sheet (13): several tabs per workbook (e.g. `7154-PRICE.xlsx`, `7179R2-Price Schedule Tag Wise.xlsx`, `7169-...-IDS-LG-001-R0.xlsx`). An adapter reading only the first sheet loses data.
- hidden_sheets (3): procol RFx workbooks carry hidden technical/commercial tabs — `7121-procol_event_rfx_commercial-RFX-40108.xlsx` [87f8b37a01be], `7121-procol_event_rfx_technical-RFX-40108.xlsx` [ed9c82f29b48], `7142-procol_event_rfx-34012...xlsx` [1bb1fe666395]. Hidden ≠ irrelevant; must be read.
- ext_links (1): `7112-...MEF023- Callibration Pot- Rev A.xlsx` [63d69989bd99] references an external workbook — value may be unresolved on ingest.
- legacy_ole2 (xls, 6): `7140-ENQ SPEC LEVEL GAUGE WITH CONTACT.XLS` [3adaf75f2f20], `7140-ENQ SPEC LEVEL SWITCH.xls` [097b4684a57b], `7181-ENQ_PUNE Tech_LG-62 PO-DIN00.xls` [f5346d4a5953], `7190-LEVCON_COLOURPORT_TYPE_LEVEL_GAUGE_.xls` [24c8011c84cf]. Need an OLE2 reader (xlrd/old path), not openpyxl.
- csv (2): portal `final_format` exports — `7110-final_format_pune_techtrol_-1_...` [9c3ca35c90c2] and a duplicate under `7110-NPCIL - 18.08.26/` [301d652bb9c8].

## Tag-list / deviation sub-kind (11)
- `7179R2-Price Schedule Tag Wise.xlsx` [fa9e0358abb7], `7179-Final Deviation Sheet.xlsx` [36fd5976f57f], `7179-2.1_GTC Deviations FINAL.xlsx` [49b3c699c977], `7112-2604-003-MEF023- Callibration Pot- Rev A.xlsx` [63d69989bd99]. These feed requirements Group line items and tag-wise pricing.

## Price-schedule sub-kind
- Named `*-PRICE.xlsx` / `*-Price.xlsx` — e.g. `7136-PRICE.xlsx` [93d28891732c], `7101-Price.xlsx` [216fbf831a92]. Buyer-supplied schedules to be filled; the grid shape varies per buyer.

## Adapter implications
- Workbook adapter must: enumerate ALL sheets incl. hidden; support both xlsx and legacy xls; resolve or flag external links; detect header rows that do not start at A1 (portal exports often have title banners).

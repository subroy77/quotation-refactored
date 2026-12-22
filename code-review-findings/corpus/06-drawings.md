# Kind: drawing (2 explicit) + drawing-like scans in enquiry PDFs

Engineering drawings / GADs (general-arrangement drawings) attached to enquiries. The explicitly-classified set is small, but drawing scans also hide inside enquiry/datasheet PDFs and image photos.

## Examples
- `02_enquiries_raw/7101-7200/7196-Drawing.pdf` [8342aee7ce5c]
- `02_enquiries_raw/7101-7200/7175-FONL259009 - GAD (1) (1).pdf` [5e9e75c3d379]
- Drawing scans classified elsewhere: `07129 DRG.pdf` [8cd1ef794284], `07165 DRG.pdf` [be3444902432], `7103-DRG 2502602.000-001 R1.pdf` [ffb1a1223129] (rotated + no text), `07173 DRG.pdf` [4c5100e0d4ea], `7195-DRG.jpeg` (photo).

## Edge cases
- page_rotated (many DRG pages are landscape 90/270) — must honour /Rotate for raster + bbox.
- no_text_layer_scan — drawings are overwhelmingly raster; dimensions live as vector/line art or scanned ink. Fabrication-dimension extraction (CAD fabrication dims candidate) is vision-bound.

## Adapter implications
- Drawing intake = vision extraction of dimensions/callouts; never expect a text layer. Rotation handling is mandatory here, not optional.

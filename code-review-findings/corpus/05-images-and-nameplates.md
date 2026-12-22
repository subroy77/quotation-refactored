# Kind: image (23 objects)

Under `02_enquiries_raw/7101-7200/`. Phone photos, screenshots, nameplate photos, and a drawing photo. Buyer nameplates live in this bucket.

## Format: jpeg 14, png 5, jpg 4.

## Sub-roles observed
- WhatsApp phone photos (7): portrait ~719x1600, e.g. `7190-WhatsApp Image 2026-08-10 at 5.58.24 PM (1).jpeg` [0c508df73081], `...6.00.07 PM (1).jpeg` [335fb5ac949a]. Expect perspective skew, glare, rotation, variable lighting.
- Product / nameplate photos: `7143-img.jpg` [978d00fb21e3], `7111-IMG1.jpeg` [493a9a8a1cfd], `7114-IMG2.jpeg` [f348388706c3], `7119-IMG.jpg` [31976eba8800].
- Screenshots of price / spec grids: `7185-price.png` [70021293ddf7] (== `7185-cp.png`, duplicate, 2880x1024), `7185-QA-51 DPT Specifications.png` [03bd065b80d5] (low dpi), `7185-QA-51 PS Specifications.png` [230ff244d9fa] (low dpi), `7117-Line item 2100837912.png` [a1bfdb53dd3e] (low dpi).
- Drawing photo: `7195-DRG.jpeg`; address photo `7195-Address.jpeg`.

## Edge cases
- low_dpi_image (5): screenshots at 72-144 dpi — OCR accuracy risk; upscaling or vision needed.
- Phone photos: no EXIF-reliable orientation assumption; skew/perspective correction needed before OCR.
- Duplicate screenshot pair (7185-price.png == 7185-cp.png) — same SHA, dedupe on content.

## Adapter implications
- Image intake must run a vision model (nameplate reading, screenshot grids) — plain OCR will miss skewed/low-dpi content.
- Nameplates carry crucial model-code / serial data per the intent brief; they are image-only and must be vision-extracted, never assumed text.

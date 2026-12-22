# RFI-001 — Document pipeline internals (glyphs, lexoblock ordering, sealed Merkle tree, rasterisation/bbox/anchoring)

Scope: the prior attempt's ingest path (Extract text, Recognise text/OCR, Classify, Extract tables & figures). Paths are under the reference repo `src/`. **No tests and no sample Techtrol PDFs/DOCX ship in the tree**, so no run can be replayed; "why results were poor" below is structural evidence (delegated reading order, orthogonal-only rotation, many fallbacks, explicit uncertainty tracking), **not** an explicit "known-bad" note — the code carries none.

## 1. Glyphs — how PDF text was read
- **Primary (text layer):** `pypdfium2` (PDFium) text page, cross-checked against `pypdf`. Path+function: `src/adapters/driven/catalog_ingestion/pdfium_rasterizer.py` ("Dual-Witness Extractor"); `src/adapters/driven/document_intake/multimodal_extractor.py`.
- **Glyph→text mapping:** raw-stream CMap decode — `multimodal_extractor.py` builds `font_oid_to_cmap` by regex `/ToUnicode\s+(\d+)\s+0\s+R` and decodes `TJ` arrays using the text-matrix (`Tm`) scale for effective point size (around L867–L1006). **Fonts without a `/ToUnicode` map have no reliable glyph→text** and fall through to OCR.
- **Ligatures / CID:** resolved only when a `/ToUnicode` CMap is present (CID→Unicode via that map); otherwise lost to OCR.
- **Rotated text:** only orthogonal rotations `0/90/270` are supported (`SUPPORTED_ROTATION_DEGREES`, `orthogonal_bbox_projector.py`); real skew has only a tiny tolerance (`skew_poly_threshold_bps = 35`, `catalog_ingestion/optical_policy_loader.py`).
- **Hygiene:** microscopic glyphs (`< min_font_pt`, default `Decimal("3")`) and invisible "3 Tr" ghost spans are stripped (`multimodal_extractor.py` L867; `pdfium_rasterizer.py` L1373).

## 2. Lexoblock ordering — what it is and where it broke
- **What:** each text/structural block gets a lexicographic rank **string** `block_lexorank`; blocks are keyed and ordered by `(source_doc_sha256, page_num, block_lexorank)`. Anchors are typed `PdfAnchorKind` = `PDF_ORDERING_BOX | PDF_SPEC_TABLE | PDF_FIGURE_CALLOUT | PDF_PROSE_BLOCK`. Path: `src/core/contexts/catalog_stewardship/ingestion/spatial_anchors.py` (`block_lexorank`, L85); validated in `ingestion/corpus_triage_policy.py` (`valid_block_lexoranks`, `cited_block_lexoranks`).
- **Where it broke (structural):** this code **does not compute reading order itself** — no XY-cut / column detector was found. The rank is produced by the layout models (Docling layout / Azure Document Intelligence) and only **validated and sorted** here. So multi-column, table and `BORDERLESS_KEY_VALUE` ordering is only as good as the upstream model, and a wrong reading order propagates unchanged into every downstream step. The deterministic bps store cannot repair an upstream mis-order.

## 3. Sealed Merkle tree — what and why
- **What is sealed:** the **compiled catalogue epoch / cartridge** (the Knowledge-Architect output), not document glyphs/blocks. `merkle_root_sha256` / `active_epoch_merkle_root` (`contexts/.../ontology_and_morphology/aggregates.py`), `recompute_five_leaf_merkle_root` (`epoch_release/__init__.py`), reference-pack `merkle_root_sha256` used as a weak ETag (`studio_curation/reference_pack_policy.py`), `leaf_policy_sha256` (`tenant_policy_plane.py`).
- **Documents** are identified by **object content hash (SHA-256)** at intake, not a Merkle tree; blocks hang off `source_doc_sha256`.
- **Why / constraint:** it pins *which* catalogue version a quote ran against (reproducible, versioned knowledge). It constrains the **catalogue/quote** side (a quote snapshot pins the epoch), **not** the intake OCR/ordering steps — intake does not read the Merkle root.

## 4. Rasterisation, bbox, anchoring
- **Rasterise:** `pypdfium2` at **300 DPI**, 24-bit RGB lossless PNG, `≤ 36 MP` CAD scale clamp, `may_draw_forms=True` (preserves `/Stamp` & `≤ 0.25 pt` hairlines), strict LIFO C++ handle teardown. Path+function: `pdfium_rasterizer.py` → `compute_safe_raster_scale_micros_and_dpi`, `page.render(scale=…)` (L1262–L1321).
- **Coordinate system:** integer **basis points** `NormalizedBBoxBps` (`0..10000`, `BPS_MIN..BPS_MAX`), **zero floats**; `scale = 10_000 / px` (`pdfium_rasterizer.py` L587).
- **Anchoring:** regions projected by `project_roi_local_to_page_bps` / `project_canvas_pointer_to_upright_bps` with `DEFAULT_ROI_PADDING_BPS` (`src/core/shared_kernel/spatial.py`, re-exported by `spatial_anchors.py`).
- **Uncertainty it already tracked:** `SubWordAmberHaloSpan` (optical/homoglyph/dropout) and `dual_witness_conflicts` (where `pypdf` text and the PDFium render disagree) — i.e. the system recorded where it was unsure but still had to commit a single answer.

## 5. Libraries / models (pinned in `uv.lock`)
- PDF render+parse: `pypdfium2` (PDFium), `pypdf`.
- Local/air-gapped OCR+layout: `docling 2.150.1`, `docling-core 2.107.0`, `docling-ibm-models`, RapidOCR — `src/adapters/driven/ocr/local_docling_adapter.py` ("Docling + PyPdfium + RapidOCR", `--extra offline`).
- Cloud OCR+layout (primary): `azure-ai-documentintelligence 1.0.2` (Azure DI S0) — `ocr/azure_doc_intelligence_adapter.py` (ships cassettes + deterministic fakes, not real docs).
- Vision (tables/figures/CAD): Azure AI Foundry frontier vision — `demand_vision/foundry_demand_vision_adapter.py`; slot lifting `semantic_lifter/azure_foundry_demand_slot_lifter.py`. Vector CAD: `document_intake/vector_cad_geometry_parser.py` (DXF MTEXT/DIMENSION), `local_drawing_geometry_extractor.py`.
- Imaging: `opencv-python(-headless) 5.0.0.93`, `numpy 2.5.5`, `pillow`.

## 6. Test data / real documents showing the failures
- **None in the tree.** No `test_*.py`, no pytest config, no sample PDFs/DOCX. The only real corpus is `cartridges/techtrol/ground_truth_offers_ast.json` — reference *offers* parsed by `ground_truth_parser/reference_offer_docx_parser.py` ("AirlockedGroundTruthDocxAstAdapter & HoldoutVaultGuard"), held behind a holdout guard. So the inputs that produced poor results were **not** committed and cannot be replayed from this repo.

## One-line takeaway for the redesign
The rasterise/bbox/anchor machinery is sound and deterministic (integer bps, 300 DPI, dual-witness, uncertainty halos); the weak link was **reading-order**: it was delegated to Docling/Azure and never corrected, orthogonal-only rotation handling, and glyph recovery for fonts without `/ToUnicode`. Rebuild those three with their own tests and golden fixtures (none existed).

/**
 * Human-First Plain-English Glossary & Superscript `?` Popover (`GlossaryTerm.tsx`).
 * Explains every engineering / security / FinOps / Stage W5 triage term in plain words:
 * (1) What it does and (2) How it helps the system (`0` DOM XSS, `0` Web Storage).
 */

import { useEffect, useRef, useState } from "preact/hooks";

export type GlossaryCategory =
  | "VAULT_AND_STUDIO"
  | "TRIAGE_AND_SLICING"
  | "STATIONERY_AND_RENDER"
  | "COMPILER_AND_GRAMMAR";
export type GlossaryFilterTab = "ALL" | GlossaryCategory;

export type GlossaryTermKey =
  | "300_DPI"
  | "CLEAN_GLYPHS"
  | "OPTICAL_OVERRIDE"
  | "NEEDS_REVIEW"
  | "CACHE_SAVED"
  | "PAGE_COORDINATES"
  | "BLOCK_LEXORANK"
  | "FIT_CONTENT"
  | "OVERLAYS"
  | "PDF_PROSE_BLOCK"
  | "DUPLICATE_CHECK"
  | "DUAL_LANE"
  | "REBUILD_BOXES"
  | "FIGURES_DIAGRAMS"
  | "MERGED_CELLS"
  | "CROSS_PAGE_HEADERS"
  | "ANCHOR_COVERAGE"
  | "STAGE_W5_TRIAGE"
  | "VIRTUAL_PAGE_SLICE"
  | "DENSITY_SCORE"
  | "OVERLAP_CLUSTER"
  | "SLICE_AUTHORITY_ROLE"
  | "VARIANT_PARTITION"
  | "CO_PRINTED_SELECTOR"
  | "SLICE_TOPOLOGY"
  | "ED25519_TRIAGE_PIN"
  | "BATCH_BARRIER_OUTBOX"
  | "SIBLING_C2_BADGE"
  | "CROSS_CLUSTER_GUARD"
  | "COHORT_BARRIER"
  | "SINGLE_ITEM_STP"
  | "FIVE_SPECIES_OUTBOX"
  | "THREE_WAY_DELTA"
  | "DISCOVERY_TRAY_D3"
  | "QUIET_WINDOW_DEBOUNCE"
  | "CHECK_C8_SAFETY_ANCHORS"
  | "OPENXML_AIRLOCK"
  | "WORD_RUN_COALESCER"
  | "TWO_TIER_TEMPLATE_PACK"
  | "WEASYPRINT_UTF8_PDF"
  | "BUYER_TURNAROUND_SEAM"
  | "ROLLING_BUILD_WORKSPACE"
  | "SWAPPABLE_SLICE_PORT"
  | "SEMILATTICE_REDUCER"
  | "GATE_G2_BIJECTIVE_PROOF"
  | "OEM_TUPLE_MATRIX"
  | "MUST_ATTACH_BARRIER"
  | "STRATUM_BETA_NORMATIVE_PACK"
  | "HYDROTEST_MAWP_DIVISOR"
  | "THREE_ZONE_THERMAL_MEET"
  | "CERT_EXPIRY_ZERO_CRON_BANNER"
  | "INTERVAL_FLUID_HUMILITY"
  | "SIX_TUPLE_TIEBREAKER"
  | "STATIC_LINKER_C1_C8"
  | "FIVE_LEAF_EPOCH_SEAL";

export interface GlossaryEntry {
  key: GlossaryTermKey;
  category: GlossaryCategory;
  title: string;
  plainMeaning: string;
  whyNeeded: string;
}

export const GLOSSARY_ENTRIES: Record<GlossaryTermKey, GlossaryEntry> = {
  "300_DPI": {
    key: "300_DPI",
    category: "VAULT_AND_STUDIO",
    title: "300-DPI Page Render",
    plainMeaning:
      "A print-grade page image (300 dots per inch) rendered inside a locked, zero-secret subprocess.",
    whyNeeded:
      "Keeps ultra-thin 0.11 pt table borders, small fractions (1-1/2\"), and terminal wiring pins crisp instead of blurry.",
  },
  CLEAN_GLYPHS: {
    key: "CLEAN_GLYPHS",
    category: "VAULT_AND_STUDIO",
    title: "Verified Text + Image (Clean Glyphs + 300-DPI)",
    plainMeaning:
      "Both the PDF's embedded digital font text and the 300-DPI page image were checked together inside each box.",
    whyNeeded:
      "Automatically prevents look-alike character mix-ups (such as letter 'O' vs zero '0', or '1-1/2\"' vs '11/2\"') without guessing.",
  },
  OPTICAL_OVERRIDE: {
    key: "OPTICAL_OVERRIDE",
    category: "VAULT_AND_STUDIO",
    title: "Image-Only Reading (Optical Override)",
    plainMeaning:
      "Automatic switch to pure 300-DPI image reading when a PDF has 0 digital text (outlined CAD curves) or garbled font tables.",
    whyNeeded:
      "Rescues CAD-outlined and legacy subset-font industrial brochures where copying text from the PDF produces blank or scrambled characters.",
  },
  NEEDS_REVIEW: {
    key: "NEEDS_REVIEW",
    category: "VAULT_AND_STUDIO",
    title: "Amber Checks (Dual-Witness / Optical Flags)",
    plainMeaning:
      "A highlighted token where 300-DPI pixel OCR and embedded PDF vector glyphs disagree, or word confidence is below 90%.",
    whyNeeded:
      "Enforces Wall 3 (No Silent Guessing) by routing uncertain tokens to Vision AI (#15) or Steward verification.",
  },
  CACHE_SAVED: {
    key: "CACHE_SAVED",
    category: "VAULT_AND_STUDIO",
    title: "unit_sha256 Two-Tier Page Cache (₹0 Repeat Cost)",
    plainMeaning:
      "Every rendered PDF page is cached once by its SHA-256 fingerprint (.png + Tier-1 .raw.json.zst + Tier-2 .anchors.json.zst).",
    whyNeeded:
      "Guarantees each unique page is billed once (~₹0.865/page) and costs ₹0.00 forever across re-runs or normalizer upgrades.",
  },
  PAGE_COORDINATES: {
    key: "PAGE_COORDINATES",
    category: "VAULT_AND_STUDIO",
    title: "Basis-Point Coordinates (0..10000 bps)",
    plainMeaning:
      "Integer page coordinates on a 0 to 10,000 grid (1 bps = 0.01%, 100 bps = 1% of upright CropBox width or height).",
    whyNeeded:
      "Locks every quoted specification to its exact cell or schematic panel at any zoom, rotation, or screen resolution.",
  },
  BLOCK_LEXORANK: {
    key: "BLOCK_LEXORANK",
    category: "VAULT_AND_STUDIO",
    title: "LexoRank Reading Order (0010, 0020, 0030…)",
    plainMeaning:
      "Immutable spatial reading-order keys (banner -> column band -> top-to-bottom y0_bps) stepped in increments of 10.",
    whyNeeded:
      "Keeps block identity stable when filtering layers, and leaves open gaps (e.g., 0025 or 0020.A) so Vision AI (#15) or Steward curation (#19) can insert split blocks in O(1) without renumbering existing citations.",
  },
  FIT_CONTENT: {
    key: "FIT_CONTENT",
    category: "VAULT_AND_STUDIO",
    title: "Fit Content (Dynamic Maximum Coverage)",
    plainMeaning:
      "Automatically trims blank white PDF paper margins and frames the active printed content union across the full stage width.",
    whyNeeded:
      "Eliminates wasted border whitespace and dynamically resizes both canvases to maximize readable schematic and table detail.",
  },
  OVERLAYS: {
    key: "OVERLAYS",
    category: "VAULT_AND_STUDIO",
    title: "Spatial [bbox] Overlays (ON / OFF)",
    plainMeaning:
      "Toggles color-coded 0..10000 bps bounding boxes, tilted poly8 polygons, and sub-word Amber Halos atop the 300-DPI canvas.",
    whyNeeded:
      "Lets you inspect either highlighted extraction boundaries or the unobstructed original 300-DPI brochure artwork.",
  },
  PDF_PROSE_BLOCK: {
    key: "PDF_PROSE_BLOCK",
    category: "VAULT_AND_STUDIO",
    title: "PDF_PROSE_BLOCK (Prose, Headings, Legends & Footnotes)",
    plainMeaning:
      "Canonical migration-005 anchor class for running narrative paragraphs, section headings, shared legends, and asterisk footnotes.",
    whyNeeded:
      "Distinguishes narrative engineering constraints and footnote exclusions from 2D tables (PDF_SPEC_TABLE / PDF_ORDERING_BOX) and schematics (PDF_FIGURE_CALLOUT).",
  },
  DUPLICATE_CHECK: {
    key: "DUPLICATE_CHECK",
    category: "VAULT_AND_STUDIO",
    title: "Instant Duplicate Check (SHA-256 Preflight)",
    plainMeaning:
      "Computes each file's unique digital fingerprint in a background thread before uploading any bytes.",
    whyNeeded:
      "Skips brochures already in your Source Vault in under 0.5 seconds with 0 bytes re-uploaded.",
  },
  DUAL_LANE: {
    key: "DUAL_LANE",
    category: "VAULT_AND_STUDIO",
    title: "Smart Two-Lane Upload (<= 25 MiB vs > 25 MiB)",
    plainMeaning:
      "Streams normal brochures (<= 25 MiB) directly and splits large manuals (up to 250 MiB) into parallel cloud blocks.",
    whyNeeded:
      "Lets you drop entire multi-hundred-PDF catalog folders at once without browser freezes, timeouts, or server memory spikes.",
  },
  REBUILD_BOXES: {
    key: "REBUILD_BOXES",
    category: "VAULT_AND_STUDIO",
    title: "Rebuild Boxes from Saved OCR (₹0)",
    plainMeaning:
      "A post-OCR Python step that recomputes tables, figures, and verification checks from the already-saved raw OCR file.",
    whyNeeded:
      "Applies parser improvements (like new diagram boxes or fraction alignment) in seconds without calling paid cloud OCR again.",
  },
  FIGURES_DIAGRAMS: {
    key: "FIGURES_DIAGRAMS",
    category: "VAULT_AND_STUDIO",
    title: "Figures & Diagrams (Schematics / Wiring / CAD)",
    plainMeaning:
      "Bounding boxes around dimensional drawings, schematic diagrams, and embedded wiring images on a page.",
    whyNeeded:
      "Gives downstream Vision AI (#15 Agent 2B) exact 300-DPI cropped diagrams so terminal blocks and dimensions are captured.",
  },
  MERGED_CELLS: {
    key: "MERGED_CELLS",
    category: "VAULT_AND_STUDIO",
    title: "Merged Table Grid (Row / Column Spans)",
    plainMeaning:
      "Structured table view preserving cells that span across multiple rows or columns alongside plain Markdown.",
    whyNeeded:
      "Keeps shared engineering limits (such as a temperature rating spanning 4 connection rows) attached to every row.",
  },
  CROSS_PAGE_HEADERS: {
    key: "CROSS_PAGE_HEADERS",
    category: "VAULT_AND_STUDIO",
    title: "Per-Page Table View vs Cross-Page Stitching",
    plainMeaning:
      "This studio shows the exact rows printed on the physical page (bolding headers only when printed on this page).",
    whyNeeded:
      "Multi-page tables without repeated headers are stitched with their parent headers downstream in the Slice Compiler (#09) & Vision AI (#15).",
  },
  ANCHOR_COVERAGE: {
    key: "ANCHOR_COVERAGE",
    category: "VAULT_AND_STUDIO",
    title: "Substantive Word Anchor Coverage (%)",
    plainMeaning:
      "Percentage of substantive OCR words on the page (excluding repetitive margin stationery, page numbers, and diagonal watermarks) enclosed inside at least one spatial [bbox] anchor.",
    whyNeeded:
      "Proves zero unanchored engineering specifications, installation notes, or tolerance footers were left behind on the page.",
  },
  STAGE_W5_TRIAGE: {
    key: "STAGE_W5_TRIAGE",
    category: "TRIAGE_AND_SLICING",
    title: "Stage W5 Corpus Triage (₹0 Structural Sorter)",
    plainMeaning:
      "Reads every extracted brochure's headings, ordering boxes, and page layout to assign its product family, authority role, and exact page ranges before any rule compilation begins.",
    whyNeeded:
      "Auto-stages unambiguous single-family brochures at >=95% confidence in milliseconds at ₹0, while pausing every overlap, multi-family split, or filename typo for 1-click Steward confirmation (Wall 3 — zero silent guessing).",
  },
  VIRTUAL_PAGE_SLICE: {
    key: "VIRTUAL_PAGE_SLICE",
    category: "TRIAGE_AND_SLICING",
    title: "Virtual Page-Set Slice (unit_indices)",
    plainMeaning:
      "A non-destructive bookmark pointing one product family to exact 1-based pages inside a PDF (full file, contiguous chapter, sparse non-adjacent pages, or co-printed shared pages).",
    whyNeeded:
      "Keeps the original uploaded PDF 100% intact for legal WORM audit citations while guaranteeing downstream compilers (#09 / #15) read only the exact pages belonging to each product family.",
  },
  DENSITY_SCORE: {
    key: "DENSITY_SCORE",
    category: "TRIAGE_AND_SLICING",
    title: "Generative Slot Density Score (pts)",
    plainMeaning:
      "Deterministic score counting Ordering Boxes, model-code slots, option token characters, CAD dimensional formulas, and specification tables inside a slice.",
    whyNeeded:
      "Ranks detailed engineering brochures ahead of short marketing summaries objectively (immune to page-count fluff) so the richest catalog is automatically pre-selected as the C1 Primary Master.",
  },
  OVERLAP_CLUSTER: {
    key: "OVERLAP_CLUSTER",
    category: "TRIAGE_AND_SLICING",
    title: "Overlap Cluster & 4-Mode Resolution",
    plainMeaning:
      "Groups 2 or more brochures claiming the same product family and partition so a Steward chooses once: (1) Primary + Summary, (2) Variant Partition, (3) Supersede Older Brochure, or (4) Separate Cousin Family.",
    whyNeeded:
      "Enforces the database invariant allowing only one active C1 Primary Master per (Family, Partition), stopping contradictory model-code matrices or outdated dimensions from poisoning quotations downstream.",
  },
  SLICE_AUTHORITY_ROLE: {
    key: "SLICE_AUTHORITY_ROLE",
    category: "TRIAGE_AND_SLICING",
    title: "Slice Authority Role (C1 / C2 / C3 / C4)",
    plainMeaning:
      "Defines what engineering facts a brochure may govern: C1 Master (full grammar + physics), C1 Summary (cite-only companion), C2 Supplement (accessories/switches/thermowells), C3 Partner OEM, or C4 Market Compendium (Depth Law D1: zero rule/physics authority).",
    whyNeeded:
      "Prevents short marketing overviews or companion flyers from overriding real ordering-code matrices or safety limits during automated quotation generation.",
  },
  VARIANT_PARTITION: {
    key: "VARIANT_PARTITION",
    category: "TRIAGE_AND_SLICING",
    title: "Variant Partition Key (ROOT vs Sub-Series)",
    plainMeaning:
      "Namespace label splitting sibling sub-series under one family umbrella (for example 81, 91, 140, or AQUA under INTROL), while standalone families stay on ROOT.",
    whyNeeded:
      "Lets multiple sub-series brochures coexist cleanly as independent C1 Masters under one product family name without mixing incompatible ordering slots into a single broken grammar.",
  },
  CO_PRINTED_SELECTOR: {
    key: "CO_PRINTED_SELECTOR",
    category: "TRIAGE_AND_SLICING",
    title: "Co-Printed Shared Pages & Selector Hint",
    plainMeaning:
      "Marks pages where two product families share the same physical spec tables or ordering matrices, paired with a mandatory (>= 8 char) instruction specifying which columns or rows belong to each family.",
    whyNeeded:
      "Prevents cross-family spec bleed (such as mixing pressure ratings or body materials between two models printed side-by-side) while still reusing the 300-DPI OCR cache once.",
  },
  SLICE_TOPOLOGY: {
    key: "SLICE_TOPOLOGY",
    category: "TRIAGE_AND_SLICING",
    title: "Slice Topology (FULL / CONTIGUOUS / SPARSE / CO-PRINTED)",
    plainMeaning:
      "Describes the page shape of a slice: entire PDF (FULL_ARTIFACT), single chapter (CONTIGUOUS_RANGE), non-adjacent chapters like 1-16, 23-30 (SPARSE_PAGE_SET), or shared multi-family pages (CO_PRINTED_SHARED_PAGES).",
    whyNeeded:
      "Any non-full topology automatically pauses below the 95% auto-stage bar so a Steward verifies exact page boundaries and ensures zero technical pages are silently dropped.",
  },
  ED25519_TRIAGE_PIN: {
    key: "ED25519_TRIAGE_PIN",
    category: "TRIAGE_AND_SLICING",
    title: "Ed25519 Steward Pin & Family Epoch (CAS)",
    plainMeaning:
      "Cryptographically signs your triage approval into an append-only WORM audit record while verifying the family's revision epoch (Compare-And-Swap).",
    whyNeeded:
      "Creates tamper-evident proof of who approved every brochure boundary for compliance audits and blocks two Stewards from accidentally overwriting each other's changes (HTTP 409 reload).",
  },
  BATCH_BARRIER_OUTBOX: {
    key: "BATCH_BARRIER_OUTBOX",
    category: "TRIAGE_AND_SLICING",
    title: "#07 Batch Barrier & Outbox Hold (0 Rows)",
    plainMeaning:
      "Parks all Auto-Staged and Steward-Pinned slices safely in staging with 0 downstream compiler jobs emitted until the #07 Cohort Seal is confirmed.",
    whyNeeded:
      "Gives Stewards a zero-cost, reversible safety window to inspect boxes and click Re-open / Edit on any staged brochure before downstream AI compilation spends a single Rupee.",
  },
  SIBLING_C2_BADGE: {
    key: "SIBLING_C2_BADGE",
    category: "TRIAGE_AND_SLICING",
    title: "Companion Coverage Notice (Also in: Badge)",
    plainMeaning:
      "Non-blocking indicator showing that the same C2 accessory/supplement family also appears as an embedded chapter inside another brochure.",
    whyNeeded:
      "Gives Stewards instant visibility into overlapping accessory chapters without blocking sign-off, since multiple C2 supplements cleanly coexist to enrich a parent product family.",
  },
  CROSS_CLUSTER_GUARD: {
    key: "CROSS_CLUSTER_GUARD",
    category: "TRIAGE_AND_SLICING",
    title: "Cross-Cluster Shared Brochure Guard",
    plainMeaning:
      "Detects when a multi-chapter brochure appears in two open overlap clusters and stages its embedded secondary chapter as C1 Summary whenever a dedicated brochure ranks higher in the sibling cluster.",
    whyNeeded:
      "Lets Stewards resolve overlap clusters in any order without letting a short embedded appendix steal C1 Primary Master ownership from a dedicated product catalog.",
  },
  COHORT_BARRIER: {
    key: "COHORT_BARRIER",
    category: "TRIAGE_AND_SLICING",
    title: "CS-1 Stratified Cohort Barrier & Ed25519 Seal",
    plainMeaning:
      "Holds all staged brochures behind one all-or-nothing gate until 0 amber overlaps, 0 in-flight OCR jobs, and 0 un-excluded corrupt files remain, then seals the cohort with a single Ed25519 signature.",
    whyNeeded:
      "Enforces CS-1 Cohort Completeness and Wall 3 (zero guessing) so downstream rule compilers always see the complete, non-conflicting catalog corpus at once.",
  },
  SINGLE_ITEM_STP: {
    key: "SINGLE_ITEM_STP",
    category: "TRIAGE_AND_SLICING",
    title: "Single-Item Straight-Through Processing (STP)",
    plainMeaning:
      "Once a live sealed cartridge epoch exists, dropping 1 clean single-family brochure (>= 95% green confidence) automatically uploads its manifest and emits its outbox event in 0 human clicks.",
    whyNeeded:
      "Gives Stewards effortless 1-file maintenance updates after initial cold-start while keeping multi-file batches protected by the Cohort Barrier.",
  },
  FIVE_SPECIES_OUTBOX: {
    key: "FIVE_SPECIES_OUTBOX",
    category: "TRIAGE_AND_SLICING",
    title: "5-Species Transactional Outbox (<= 32 KB)",
    plainMeaning:
      "Writes one compact (<= 32 KB) idempotent event per committed slice (SLICE_REGISTERED, TEMPLATE_ASSET_STAGED, STATUTORY_CERT_CHANGED, NORMATIVE_PACK_RATIFIED, or STEWARD_POLICY_OR_OVERLAY_PINNED) inside the same ACID database transaction as the seal.",
    whyNeeded:
      "Guarantees zero lost notifications and zero duplicate compiler runs even if a worker crashes mid-flight, while storing heavy per-page JSON maps out-of-band in WORM .manifest.json.zst blobs.",
  },
  THREE_WAY_DELTA: {
    key: "THREE_WAY_DELTA",
    category: "TRIAGE_AND_SLICING",
    title: "3-Way Deleted-Page & Reorder Delta",
    plainMeaning:
      "Compares each newly sealed slice against its superseded predecessor to report added/changed pages, deleted page hashes (removed_unit_hashes), and pure cover-page reorders (reordered_only).",
    whyNeeded:
      "Eliminates ghost SKUs left behind when pages are removed from a revised catalog and avoids paid AI re-extraction when pages are only shifted.",
  },
  DISCOVERY_TRAY_D3: {
    key: "DISCOVERY_TRAY_D3",
    category: "TRIAGE_AND_SLICING",
    title: "Door D3 External Discovery Tray (₹0)",
    plainMeaning:
      "Polls SharePoint (/delta) or Azure Blob Drop-Zone metadata into a staging inbox without spending a single Rupee on cloud OCR until a Steward explicitly clicks Admit.",
    whyNeeded:
      "Lets engineering teams drop revised brochures into shared folders while preserving strict human Entra-OID accountability and 4-class RBAC before ingestion.",
  },
  QUIET_WINDOW_DEBOUNCE: {
    key: "QUIET_WINDOW_DEBOUNCE",
    category: "TRIAGE_AND_SLICING",
    title: "120-Second Quiet-Window Debounce & WIP Sieve",
    plainMeaning:
      "Blocks admission of files modified within the last 120 seconds (active saves/syncs), silently ignores ~$ Office lock files, and pre-unchecks WIP/DRAFT filenames unless deliberately overridden.",
    whyNeeded:
      "Stops half-written PDFs and work-in-progress drafts from polluting the verified Source Vault or wasting paid OCR budget.",
  },
  CHECK_C8_SAFETY_ANCHORS: {
    key: "CHECK_C8_SAFETY_ANCHORS",
    category: "STATIONERY_AND_RENDER",
    title: "Check C8 (6 Mandatory Visible Safety Anchors)",
    plainMeaning:
      "Verifies that every corporate Word (.docx) and ISA-20 HTML template visibly includes all 6 safety, uncertainty ('Specify'/'O'), Technical Query, statutory certificate, v1 technical-only scope, and WORM audit-footer slots.",
    whyNeeded:
      "Guarantees a letterhead redesign can never silently erase a safety warning, hide it in white/tiny text, or omit the audit hash on a customer offer.",
  },
  OPENXML_AIRLOCK: {
    key: "OPENXML_AIRLOCK",
    category: "STATIONERY_AND_RENDER",
    title: "Stage W2 Template Security Airlock (₹0 OCR)",
    plainMeaning:
      "Fail-closed defusedxml inspector that rejects VBA macros, external web beacons (TargetMode=\"External\"), ZIP bombs (> 60 MiB / 100:1), XXE entities, DDE/Excel external links, and HTML scripts before storing a single byte.",
    whyNeeded:
      "Stops poisoned corporate documents or template SSRF attacks from reaching Azure Blob Storage, WeasyPrint, or customer laptops—at ₹0 cloud OCR spend.",
  },
  WORD_RUN_COALESCER: {
    key: "WORD_RUN_COALESCER",
    category: "STATIONERY_AND_RENDER",
    title: "Word <w:t> XML Run Coalescer",
    plainMeaning:
      "Re-joins placeholder tags like {{SLOT:safety_veto_or_amber_banner}} that Microsoft Word silently splits across multiple internal XML spellcheck or formatting runs.",
    whyNeeded:
      "Lets engineers edit corporate Word templates naturally without broken placeholder tags or missing safety warnings at export time.",
  },
  TWO_TIER_TEMPLATE_PACK: {
    key: "TWO_TIER_TEMPLATE_PACK",
    category: "STATIONERY_AND_RENDER",
    title: "Two-Tier Stationery Pack (Tier 1 ▷ Tier 2)",
    plainMeaning:
      "Uses Steward-uploaded immutable WORM corporate files (Tier 1) whenever bound, and seamlessly falls back to the built-in canonical letterhead pack (Tier 2) on Day 1.",
    whyNeeded:
      "Ensures quoting works immediately with zero manual setup while locking every brand change by SHA-256 so past quotes replay bit-for-bit across rebrands.",
  },
  WEASYPRINT_UTF8_PDF: {
    key: "WEASYPRINT_UTF8_PDF",
    category: "STATIONERY_AND_RENDER",
    title: "Multi-Page UTF-8 WeasyPrint PDF + SSRF Fence",
    plainMeaning:
      "Renders unlimited multi-page A4 offers and ISA-20 datasheets with full Unicode engineering symbols (°C ± ½ μm Ω ₹), repeated table headers, and an allowlist URL fetcher that blocks all internet/file/IMDS requests.",
    whyNeeded:
      "Eliminates ASCII corruption and 54-line page cutoffs on 30+ tag refinery schedules while running inside the container with ₹0 idle LibreOffice overhead.",
  },
  BUYER_TURNAROUND_SEAM: {
    key: "BUYER_TURNAROUND_SEAM",
    category: "STATIONERY_AND_RENDER",
    title: "EPC / Ariba Buyer Turnaround Sheet Filler",
    plainMeaning:
      "Writes vendor answers directly into explicitly mapped empty cells of a buyer's Excel workbook while preserving every existing buyer formula and escaping leading = + - @ formula-injection characters.",
    whyNeeded:
      "Protects customer procurement workbooks from formula corruption or OWASP spreadsheet injection during technical bid submission.",
  },
  ROLLING_BUILD_WORKSPACE: {
    key: "ROLLING_BUILD_WORKSPACE",
    category: "COMPILER_AND_GRAMMAR",
    title: "Rolling Draft Workspace (build_id)",
    plainMeaning:
      "A single live draft compilation workspace where updated brochure slices re-compile only affected product families while untouched families carry forward unchanged.",
    whyNeeded:
      "Avoids expensive full-catalog re-compiles on single-brochure edits while keeping live quoting isolated on the sealed Epoch until approved.",
  },
  SWAPPABLE_SLICE_PORT: {
    key: "SWAPPABLE_SLICE_PORT",
    category: "COMPILER_AND_GRAMMAR",
    title: "Swappable Slice Reader Plug (SupplySliceExtractorPort)",
    plainMeaning:
      "A clean adapter boundary separating how brochure slices are read (deterministic Seed+Digest at ₹0 LLM today, AI Guild in Milestone M4) from how rules merge and prove themselves.",
    whyNeeded:
      "Lets Epoch transitions upgrade extraction intelligence without rewriting core compiler math, SQL tables, or Screen 5B panels.",
  },
  SEMILATTICE_REDUCER: {
    key: "SEMILATTICE_REDUCER",
    category: "COMPILER_AND_GRAMMAR",
    title: "6-Domain Brochure Merger (Semilattice Reducer)",
    plainMeaning:
      "Deterministically merges overlapping brochures (such as Master 13p + Detail 32p) across six authority domains and opens a red Steward conflict ticket whenever same-tier numbers disagree.",
    whyNeeded:
      "Prevents silent overwrites between brochures and clamps to the conservative safety floor until a Steward resolves any printed contradiction.",
  },
  GATE_G2_BIJECTIVE_PROOF: {
    key: "GATE_G2_BIJECTIVE_PROOF",
    category: "COMPILER_AND_GRAMMAR",
    title: "Gate G2 20/20 Round-Trip Grammar Proof",
    plainMeaning:
      "Automatically encodes 20 valid configurations into model codes and parses them back into the exact starting structure (AST -> ModelCode -> Parser -> AST).",
    whyNeeded:
      "Guarantees zero ambiguous model strings and blocks fabricated fallback codes before any product grammar can enter an Epoch.",
  },
  OEM_TUPLE_MATRIX: {
    key: "OEM_TUPLE_MATRIX",
    category: "COMPILER_AND_GRAMMAR",
    title: "Partner OEM Operating Tuple Matrix (0 bar_g Law)",
    plainMeaning:
      "Stores partner OEM instruments as exact Decimal operating rows with explicit pressure basis (such as 0 bar_g atmospheric vented optical lasers vs pressurized switches).",
    whyNeeded:
      "Eliminates dangerous unit/template bugs (such as quoting a 0 bar_g atmospheric laser onto a 16 bar pressurized tank).",
  },
  MUST_ATTACH_BARRIER: {
    key: "MUST_ATTACH_BARRIER",
    category: "COMPILER_AND_GRAMMAR",
    title: "Mandatory Safety Barrier Coupling (MUST_ATTACH)",
    plainMeaning:
      "Hard safety rule automatically pairing an intrinsically safe sensor (such as ATMI SOBA - EX) with its certified safe-area Intrinsic Safety Relay.",
    whyNeeded:
      "Ensures no engineer can accidentally quote a hazardous-area sensor without the isolating barrier required by its certificate.",
  },
  STRATUM_BETA_NORMATIVE_PACK: {
    key: "STRATUM_BETA_NORMATIVE_PACK",
    category: "COMPILER_AND_GRAMMAR",
    title: "Ratified Industry Standards Pack (Stratum-β · T3)",
    plainMeaning:
      "Shared, SHA-256-verified engineering tables (ASME B16.5 / EN 1092-1 flange P-T derating, DECHEMA / NACE MR0175 / ISO 15156 2D corrosion bands, ASME B36.10M / B36.19M pipe bores, and IEC 60079 / pressure-vessel statutory rules) signed by a Safety Approver.",
    whyNeeded:
      "Supplies physics and chemistry ceilings that vendor brochures omit (such as thermowell P-T curves or acid-concentration cliffs) while keeping 0 tenant-specific assumptions hardcoded in core code.",
  },
  HYDROTEST_MAWP_DIVISOR: {
    key: "HYDROTEST_MAWP_DIVISOR",
    category: "COMPILER_AND_GRAMMAR",
    title: "Shop Test-to-Working Pressure Divisor (>= 1.500)",
    plainMeaning:
      "Requires a Safety Approver to sign an explicit safety divisor (>= 1.5x, e.g. 1.5 for metallic or 2.0 for polymer) whenever a brochure prints only 'Test Pressure at Amb Temperature' (such as 10 or 2 kgf/cm²).",
    whyNeeded:
      "Stops the engine from ever treating a one-time factory hydrostatic test pressure as a continuous safe operating pressure (Wall 3 — zero silent guessing).",
  },
  THREE_ZONE_THERMAL_MEET: {
    key: "THREE_ZONE_THERMAL_MEET",
    category: "COMPILER_AND_GRAMMAR",
    title: "3-Zone Thermal Isolation (Wetted Z1 vs Neck Z2 vs Ambient Z3)",
    plainMeaning:
      "Evaluates wetted probe/lining temperature (Z1), neck/electronics temperature (Z2, lifted only when a cooling standoff is fitted), and enclosure ambient temperature (Z3) separately instead of merging them into one number.",
    whyNeeded:
      "Prevents an accessory cooling neck (raising Z2 from 80°C to 150°C) from illegally bypassing a 120°C fluoropolymer probe lining limit (Z1).",
  },
  CERT_EXPIRY_ZERO_CRON_BANNER: {
    key: "CERT_EXPIRY_ZERO_CRON_BANNER",
    category: "COMPILER_AND_GRAMMAR",
    title: "60/30/0-Day Statutory Certificate Expiry Gate (₹0 Idle)",
    plainMeaning:
      "Computes certificate expiry status on every request against valid_until_date (< 0 days RED block, <= 30 days urgent AMBER, <= 60 days warning AMBER) with zero background cron daemons.",
    whyNeeded:
      "Automatically halts quoting on expired or revoked ATEX / IECEx / pressure-vessel statutory certificates at midnight UTC while keeping idle cloud cost at ₹0.",
  },
  INTERVAL_FLUID_HUMILITY: {
    key: "INTERVAL_FLUID_HUMILITY",
    category: "COMPILER_AND_GRAMMAR",
    title: "Interval-Proven Fluid Humility (DT-01..03 · Q-SS-07)",
    plainMeaning:
      "Uses exact Decimal interval coverage to auto-pick the cheapest safe wetted material only when it covers 100% of an unspecified chemical range (e.g. PP across 0.1–37% HCl at 40°C), while abstaining with a pinpoint split question whenever safety or 4× cost flips mid-range (e.g. H2SO4 at 55°C).",
    whyNeeded:
      "Enforces Wall 3 (No Guessing) and stops both silent CS/Neoprene corrosion failures and expensive 4× PTFE over-quoting—while blocking bare sight glass on HF mixtures even if a buyer writes their own MOC.",
  },
  SIX_TUPLE_TIEBREAKER: {
    key: "SIX_TUPLE_TIEBREAKER",
    category: "COMPILER_AND_GRAMMAR",
    title: "Service-Track 6-Tuple Tie-Breaker & Rupee-Free v2 Hooks (Q-SS-10)",
    plainMeaning:
      "Ranks engineering-admissible options by service track (Carbon Steel first on benign boiler/oil gauges, SS304 first on industrial water, Polymer first on corrosive/sump duty) with integer + LexoRank tie-breaking (0 floats, 0 ties) and symbolic Phase-2 cost keys.",
    whyNeeded:
      "Eliminates flat SS316-first over-specification while enforcing Wall 1 (zero INR/Rs/₹ currency values inside v1 rules).",
  },
  STATIC_LINKER_C1_C8: {
    key: "STATIC_LINKER_C1_C8",
    category: "COMPILER_AND_GRAMMAR",
    title: "StaticCartridgeLinker (Checks C1..C15 + Finite DRG States)",
    plainMeaning:
      "Runs deterministic pure-CPU checks (< 3 s, ₹0 LLM) proving referential closure, DAG acyclicity, exact Decimal & cross-standard disjointness (PN16 != ASME 150#, NPT != BSP), 20/20 Gate G2 round-trips, CS-1 cohort seal, 100% of finite DRG states, and Check C8 visible template safety anchors.",
    whyNeeded:
      "Blocks unratified Screen 5A brochures, dangling curves/certificates, duplicate preference ties, or currency leaks before an Epoch can ever be sealed.",
  },
  FIVE_LEAF_EPOCH_SEAL: {
    key: "FIVE_LEAF_EPOCH_SEAL",
    category: "COMPILER_AND_GRAMMAR",
    title: "5-Leaf Merkle Baseline Epoch Seal & CoW Draft Fork (CS-2)",
    plainMeaning:
      "Freezes a verified build_id into an immutable, Ed25519-signed 5-Leaf SHA-256 Merkle Cartridge Epoch (Leaves C1..C5), projects Regime 6 lexical synonyms & 4-facet retrieval cards, and opens a fresh Copy-on-Write draft build_id for future edits.",
    whyNeeded:
      "Gives Demand-Side quoting one tamper-proof, pointer-free rulebook while letting Stewards continue editing the next draft without touching sealed history.",
  },
};

export function GlossarySup(props: {
  term: GlossaryTermKey;
  darkBg?: boolean;
  align?: "left" | "right";
}) {
  const { term, darkBg, align = "left" } = props;
  const entry = GLOSSARY_ENTRIES[term];
  const [open, setOpen] = useState<boolean>(false);
  const [flipRight, setFlipRight] = useState<boolean>(align === "right");
  const [flipUp, setFlipUp] = useState<boolean>(false);
  const wrapRef = useRef<HTMLSpanElement | null>(null);

  useEffect(() => {
    if (!open) {
      return;
    }
    if (wrapRef.current) {
      const rect = wrapRef.current.getBoundingClientRect();
      const overflowsRight = rect.left + 312 > window.innerWidth - 12;
      const overflowsBottom = rect.bottom + 210 > window.innerHeight - 12;
      setFlipRight(align === "right" || overflowsRight);
      setFlipUp(overflowsBottom && rect.top > 220);
    }
    const onDocClick = (ev: MouseEvent): void => {
      if (wrapRef.current && ev.target instanceof Node && !wrapRef.current.contains(ev.target)) {
        setOpen(false);
      }
    };
    const onKeyDown = (ev: KeyboardEvent): void => {
      if (ev.key === "Escape") {
        setOpen(false);
      }
    };
    document.addEventListener("mousedown", onDocClick);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("mousedown", onDocClick);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [open, align]);

  return (
    <span
      ref={wrapRef}
      style={{
        position: "relative",
        display: "inline-flex",
        alignItems: "center",
        marginLeft: "4px",
        verticalAlign: "super",
      }}
    >
      <button
        type="button"
        aria-label={`Explain ${entry.title}`}
        title={`${entry.title} — What it does: ${entry.plainMeaning}`}
        onClick={(ev) => {
          ev.stopPropagation();
          setOpen((v) => !v);
        }}
        style={{
          width: "15px",
          height: "15px",
          borderRadius: "999px",
          border: open
            ? "1px solid #0071E3"
            : darkBg
              ? "1px solid rgba(255,255,255,0.28)"
              : "1px solid rgba(0,0,0,0.16)",
          background: open ? "#0071E3" : darkBg ? "rgba(255,255,255,0.1)" : "#F5F5F7",
          color: open ? "#FFFFFF" : darkBg ? "#F5F5F7" : "#6E6E73",
          fontSize: "10px",
          fontWeight: 600,
          lineHeight: 1,
          padding: 0,
          cursor: "pointer",
          display: "inline-flex",
          alignItems: "center",
          justifyContent: "center",
        }}
      >
        ?
      </button>

      {open && (
        <div
          role="dialog"
          aria-label={entry.title}
          class="ap-popover"
          onClick={(ev) => ev.stopPropagation()}
          style={{
            position: "absolute",
            ...(flipUp ? { bottom: "22px", top: "auto" } : { top: "22px", bottom: "auto" }),
            ...(flipRight ? { right: 0, left: "auto" } : { left: 0, right: "auto" }),
            zIndex: 92,
            width: "min(312px, calc(100vw - 24px))",
            padding: "12px 14px",
            borderRadius: "12px",
            background: "rgba(255, 255, 255, 0.97)",
            backdropFilter: "saturate(180%) blur(18px)",
            color: "#1D1D1F",
            border: "1px solid rgba(0, 0, 0, 0.10)",
            boxShadow: "0 14px 36px rgba(0, 0, 0, 0.16), 0 1px 3px rgba(0, 0, 0, 0.06)",
            fontSize: "12px",
            lineHeight: 1.48,
            fontWeight: 400,
            textTransform: "none",
            letterSpacing: "normal",
            whiteSpace: "normal",
            textAlign: "left",
          }}
        >
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: "8px" }}>
            <strong style={{ color: "#1D1D1F", fontSize: "12.5px", fontWeight: 600 }}>{entry.title}</strong>
            <button
              type="button"
              onClick={() => setOpen(false)}
              aria-label="Close explanation"
              style={{
                background: "transparent",
                border: "none",
                color: "#86868B",
                cursor: "pointer",
                fontSize: "14px",
                fontWeight: 600,
                padding: "0 2px",
                lineHeight: 1,
              }}
            >
              ×
            </button>
          </div>
          <div style={{ marginTop: "6px", color: "#424245" }}>
            <strong style={{ color: "#1D1D1F" }}>What it does:</strong> {entry.plainMeaning}
          </div>
          <div
            style={{
              marginTop: "7px",
              paddingTop: "7px",
              borderTop: "1px solid rgba(0, 0, 0, 0.06)",
              color: "#15803D",
              fontSize: "11.5px",
            }}
          >
            <strong>How it helps the system:</strong> {entry.whyNeeded}
          </div>
        </div>
      )}
    </span>
  );
}

export function GlossaryModal(props: {
  open: boolean;
  onClose: () => void;
  initialFilter?: GlossaryFilterTab;
}) {
  const { open, onClose, initialFilter = "ALL" } = props;
  const [activeFilter, setActiveFilter] = useState<GlossaryFilterTab>(initialFilter);
  const [searchQuery, setSearchQuery] = useState<string>("");

  useEffect(() => {
    if (open) {
      setActiveFilter(initialFilter);
      setSearchQuery("");
    }
  }, [open, initialFilter]);

  useEffect(() => {
    if (!open) {
      return;
    }
    const onKey = (ev: KeyboardEvent): void => {
      if (ev.key === "Escape") {
        ev.stopPropagation();
        onClose();
      }
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  if (!open) {
    return null;
  }

  const allItems = Object.values(GLOSSARY_ENTRIES);
  const triageCount = allItems.filter((i) => i.category === "TRIAGE_AND_SLICING").length;
  const vaultCount = allItems.filter((i) => i.category === "VAULT_AND_STUDIO").length;
  const stationeryCount = allItems.filter((i) => i.category === "STATIONERY_AND_RENDER").length;
  const compilerCount = allItems.filter((i) => i.category === "COMPILER_AND_GRAMMAR").length;
  const byCat = activeFilter === "ALL" ? allItems : allItems.filter((i) => i.category === activeFilter);
  const qNorm = searchQuery.trim().toLowerCase();
  const visibleItems = qNorm
    ? byCat.filter(
        (i) =>
          i.title.toLowerCase().includes(qNorm) ||
          i.plainMeaning.toLowerCase().includes(qNorm) ||
          i.whyNeeded.toLowerCase().includes(qNorm)
      )
    : byCat;

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label="Plain-English Technical Glossary"
      class="ap-sheet-backdrop"
      data-testid="glossary-modal-backdrop"
      onClick={onClose}
      style={{ zIndex: 95 }}
    >
      <div
        class="ap-confirm-sheet"
        onClick={(ev) => ev.stopPropagation()}
        style={{
          width: "min(920px, 96vw)",
          maxHeight: "86vh",
          padding: 0,
          display: "flex",
          flexDirection: "column",
          overflow: "hidden",
        }}
      >
        <div
          style={{
            padding: "16px 20px",
            background: "#FFFFFF",
            color: "#1D1D1F",
            borderBottom: "1px solid rgba(0,0,0,0.08)",
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            gap: "12px",
          }}
        >
          <div>
            <strong style={{ fontSize: "16px", fontWeight: 600, letterSpacing: "-0.015em" }}>
              Plain-English Engineering Glossary
            </strong>
            <div style={{ fontSize: "12.5px", color: "#6E6E73", marginTop: "2px" }}>
              What each control does and how it protects accuracy, cryptographic audit proof &amp; cloud spend
            </div>
          </div>
          <button type="button" onClick={onClose} class="ap-btn ap-btn-ghost ap-btn-sm">
            Done (Esc)
          </button>
        </div>

        <div
          style={{
            padding: "10px 20px",
            borderBottom: "1px solid rgba(0,0,0,0.06)",
            background: "#F5F5F7",
            display: "flex",
            flexWrap: "wrap",
            justifyContent: "space-between",
            gap: "10px",
            alignItems: "center",
          }}
        >
          <div class="ap-seg">
            {(
              [
                { id: "COMPILER_AND_GRAMMAR" as GlossaryFilterTab, label: `Compiler & OEM (${compilerCount})` },
                { id: "TRIAGE_AND_SLICING" as GlossaryFilterTab, label: `Review & Publish (${triageCount})` },
                { id: "VAULT_AND_STUDIO" as GlossaryFilterTab, label: `Library & 300-DPI (${vaultCount})` },
                { id: "STATIONERY_AND_RENDER" as GlossaryFilterTab, label: `Stationery & PDF (${stationeryCount})` },
                { id: "ALL" as GlossaryFilterTab, label: `All Terms (${allItems.length})` },
              ] as const
            ).map((tab) => {
              const active = activeFilter === tab.id;
              return (
                <button
                  key={tab.id}
                  type="button"
                  onClick={() => setActiveFilter(tab.id)}
                  class={`ap-seg-btn ap-tabular${active ? " active" : ""}`}
                  style={{ fontSize: "12px", padding: "5px 11px" }}
                >
                  {tab.label}
                </button>
              );
            })}
          </div>

          <input
            type="search"
            class="ap-input"
            value={searchQuery}
            placeholder="Filter terms…"
            onInput={(e) => setSearchQuery((e.target as HTMLInputElement).value)}
            style={{ width: "min(240px, 100%)", padding: "5px 10px", fontSize: "12.5px", background: "#FFFFFF" }}
          />
        </div>

        <div
          style={{
            padding: "16px 20px",
            overflowY: "auto",
            display: "grid",
            gridTemplateColumns: "repeat(auto-fit, minmax(350px, 1fr))",
            gap: "12px",
            background: "#FFFFFF",
          }}
        >
          {visibleItems.length === 0 ? (
            <div style={{ gridColumn: "1 / -1", padding: "24px", textAlign: "center", fontSize: "13px", color: "#6E6E73" }}>
              No glossary terms match &ldquo;{searchQuery}&rdquo;.
            </div>
          ) : (
            visibleItems.map((item) => (
              <div
                key={item.key}
                style={{
                  padding: "13px 15px",
                  borderRadius: "12px",
                  border: "1px solid rgba(0, 0, 0, 0.08)",
                  background: "#FBFBFD",
                }}
              >
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: "8px" }}>
                  <div style={{ fontWeight: 600, fontSize: "13px", color: "#1D1D1F" }}>{item.title}</div>
                  <span
                    style={{
                      fontSize: "10.5px",
                      fontWeight: 600,
                      padding: "2px 8px",
                      borderRadius: "999px",
                      whiteSpace: "nowrap",
                      background:
                        item.category === "TRIAGE_AND_SLICING"
                          ? "#FEF3C7"
                          : item.category === "STATIONERY_AND_RENDER"
                            ? "#E8F8EE"
                            : item.category === "COMPILER_AND_GRAMMAR"
                              ? "#F3E8FF"
                              : "#EBF5FF",
                      color:
                        item.category === "TRIAGE_AND_SLICING"
                          ? "#B45309"
                          : item.category === "STATIONERY_AND_RENDER"
                            ? "#15803D"
                            : item.category === "COMPILER_AND_GRAMMAR"
                              ? "#7E22CE"
                              : "#0071E3",
                    }}
                  >
                    {item.category === "TRIAGE_AND_SLICING"
                      ? "Review & Publish"
                      : item.category === "STATIONERY_AND_RENDER"
                        ? "Stationery & PDF"
                        : item.category === "COMPILER_AND_GRAMMAR"
                          ? "Compiler & OEM"
                          : "Library & 300-DPI"}
                  </span>
                </div>
                <div style={{ fontSize: "12.5px", color: "#424245", marginTop: "6px", lineHeight: 1.48 }}>
                  <strong style={{ color: "#1D1D1F" }}>What it does:</strong> {item.plainMeaning}
                </div>
                <div style={{ fontSize: "12px", color: "#15803D", marginTop: "6px", lineHeight: 1.44 }}>
                  <strong>How it helps the system:</strong> {item.whyNeeded}
                </div>
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  );
}

/**
 * Strictly Typed Demand Quotation Co-Pilot API Client (`web/src/api/demandRfqApi.ts`).
 *
 * Covers canonical `/api/v1/quotes/**` routes, native 2-Touch safety pin proposals, WORM call notes,
 * escalation & bulk triage, `3` read-only `BpsCanvasViewport` optical adapters, and zero-`any`
 * `21`-field optical mappers (`P-66`, `INV-D07-39`). Zero legacy secondary Bearer headers.
 */

import {
  ApiHttpError,
  PNG_FETCH_TIMEOUT_MS,
  apiFetchJsonWithMeta,
  apiFetchRaw,
} from "./client";
import type { ApiFetchMetaResult } from "./client";
import type {
  ArtifactOpticalManifestDto,
  CachedPagePngResult,
  NormalizedBBoxBpsDto,
  PageExtractionCacheSummaryDto,
  PdfSpatialAnchorDto,
  PersonaLensSelection,
  SinglePageOpticalAnchorsDto,
  SpotlightTargetDto,
  SubWordAmberHaloSpanDto,
  TableSpannedCellSidecarDto,
  TokenCalloutRefDto,
} from "../types/api";
import type {
  ApproveOcrOverflowRequestDto,
  AuthorityPinRecordDto,
  AuthorityPinsListResponseDto,
  CheckHashesRequestDto,
  CheckHashesResponseDto,
  CommittedTurnReceiptDto,
  CreateQuoteCaseRequestDto,
  EngineerTurnActionRequestDto,
  ExportArtifactKind,
  ForkQuoteRevisionRequestDto,
  FrozenQuoteIssuanceReceiptDto,
  GeneratedArtifactOpticalManifestDto,
  GeneratedNormalizedBBoxBpsDto,
  GeneratedPageExtractionCacheSummaryDto,
  GeneratedPdfSpatialAnchorDto,
  GeneratedSinglePageOpticalAnchorsDto,
  GeneratedSpotlightTargetDto,
  GeneratedSubWordAmberHaloSpanDto,
  GeneratedTableSpannedCellSidecarDto,
  GeneratedTokenCalloutRefDto,
  GlassboxReadResponseDto,
  IssueFrozenQuoteRequestDto,
  JobProgressResponseDto,
  OfflineReplayVerificationReportDto,
  OverrideArtifactMisfileRequestDto,
  OverrideArtifactMisfileResponseDto,
  OverrideReSolveRequestDto,
  PacketAdmissionReceiptDto,
  PoReconciliationHyperedgeResultDto,
  QuoteCaseHeadDto,
  QuoteCaseListResponseDto,
  RasterOverflowApprovalGrantDto,
  RecallRadarResponseDto,
  ReconcilePoRequestDto,
  RevisionForkReceiptDto,
  SasCommitRequestDto,
  SasMintRequestDto,
  SasMintResponseDto,
} from "../types/demandGlassbox";

export const WALL1_TECHNICAL_OFFER_SCOPE_BADGE =
  "Wall 1 — Technical Offer Only (Commercials Quoted Separately)";

function normalizeCalloutPosition(raw: string): "INLINE" | "TRAILING" | "LEADING" {
  if (raw === "LEADING" || raw === "TRAILING") {
    return raw;
  }
  return "INLINE";
}

function mapGeneratedBBoxToCanvasDto(raw: GeneratedNormalizedBBoxBpsDto): NormalizedBBoxBpsDto {
  const poly = raw.poly8_bps ?? null;
  return {
    x0_bps: raw.x0_bps,
    y0_bps: raw.y0_bps,
    x1_bps: raw.x1_bps,
    y1_bps: raw.y1_bps,
    poly8_bps: poly
      ? [poly[0], poly[1], poly[2], poly[3], poly[4], poly[5], poly[6], poly[7]]
      : null,
  };
}

function mapGeneratedSpotlightToCanvasDto(
  raw: GeneratedSpotlightTargetDto | null | undefined
): SpotlightTargetDto | null {
  if (!raw) {
    return null;
  }
  return {
    unit_index: raw.unit_index,
    anchor_id: raw.anchor_id,
    sub_span_ref: raw.sub_span_ref,
    bbox_bps: mapGeneratedBBoxToCanvasDto(raw.bbox_bps),
  };
}

function mapGeneratedAmberHaloSpan(
  raw: GeneratedSubWordAmberHaloSpanDto
): SubWordAmberHaloSpanDto {
  return {
    token_text: raw.token_text,
    native_witness_token: raw.native_witness_token ?? null,
    reason_code: raw.reason_code,
    bbox_bps: mapGeneratedBBoxToCanvasDto(raw.bbox_bps),
    word_conf_bps: raw.word_conf_bps,
  };
}

function mapGeneratedCalloutRef(raw: GeneratedTokenCalloutRefDto): TokenCalloutRefDto {
  return {
    host_span: raw.host_span,
    clean_token: raw.clean_token,
    marker: raw.marker,
    position: normalizeCalloutPosition(raw.position),
    bbox_bps: raw.bbox_bps ? mapGeneratedBBoxToCanvasDto(raw.bbox_bps) : null,
  };
}

function mapGeneratedSpannedCell(
  raw: GeneratedTableSpannedCellSidecarDto
): TableSpannedCellSidecarDto {
  const spanned = raw.spanned_from ?? null;
  return {
    row_idx: raw.row_idx,
    col_idx: raw.col_idx,
    row_span: raw.row_span,
    col_span: raw.col_span,
    content: raw.content,
    clean_content: raw.clean_content ?? undefined,
    is_header: raw.is_header,
    spanned_from: spanned ? [spanned[0], spanned[1]] : null,
    bbox_bps: mapGeneratedBBoxToCanvasDto(raw.bbox_bps),
  };
}

function mapGeneratedPageSummary(
  raw: GeneratedPageExtractionCacheSummaryDto
): PageExtractionCacheSummaryDto {
  return {
    unit_index: raw.unit_index,
    unit_sha256: raw.unit_sha256,
    engine_fingerprint: raw.engine_fingerprint,
    normalizer_version: raw.normalizer_version,
    normalizer_algo_rev: raw.normalizer_algo_rev,
    extractor_version: raw.extractor_version,
    png_blob_uri: raw.png_blob_uri,
    raw_engine_blob_uri: raw.raw_engine_blob_uri,
    anchors_blob_uri: raw.anchors_blob_uri,
    width_px: raw.width_px,
    height_px: raw.height_px,
    effective_dpi: raw.effective_dpi,
    content_angle_cdeg: raw.content_angle_cdeg,
    text_layer_corrupt: raw.text_layer_corrupt,
    gibberish_ratio_bps: raw.gibberish_ratio_bps,
    triggered_signals: raw.triggered_signals ?? [],
    optical_conf_bps: raw.optical_conf_bps,
    anchor_count: raw.anchor_count,
    word_coverage_bps: raw.word_coverage_bps,
    cache_disposition: raw.cache_disposition,
    status_watermarks: raw.status_watermarks ?? [],
  };
}

function mapGeneratedSpatialAnchor(raw: GeneratedPdfSpatialAnchorDto): PdfSpatialAnchorDto {
  return {
    anchor_id: raw.anchor_id,
    block_lexorank: raw.block_lexorank,
    anchor_kind: raw.anchor_kind,
    bbox_bps: mapGeneratedBBoxToCanvasDto(raw.bbox_bps),
    optical_conf_bps: raw.optical_conf_bps,
    content_angle_cdeg: raw.content_angle_cdeg,
    span_angle_cdeg: raw.span_angle_cdeg,
    markdown_preview: raw.markdown_preview,
    glyph_premise_sha256: raw.glyph_premise_sha256,
    row_count: raw.row_count,
    col_count: raw.col_count,
    has_merged_spans: raw.has_merged_spans,
    primary_archetype: raw.primary_archetype ?? null,
    table_facets: raw.table_facets ?? [],
    table_label: raw.table_label ?? null,
    continuation_candidate: raw.continuation_candidate ?? false,
    is_engineering_footnote: raw.is_engineering_footnote ?? false,
    is_shared_legend: raw.is_shared_legend ?? false,
    is_visual_figure: raw.is_visual_figure ?? false,
    heading_level: raw.heading_level ?? undefined,
    footnote_markers: raw.footnote_markers ?? [],
    unresolved_callout_markers: raw.unresolved_callout_markers ?? [],
    cross_ref_hints: raw.cross_ref_hints ?? [],
    watermark_flags: raw.watermark_flags ?? [],
    dual_witness_conflicts: raw.dual_witness_conflicts ?? [],
    amber_halo_spans: (raw.amber_halo_spans ?? []).map(mapGeneratedAmberHaloSpan),
    callout_refs: (raw.callout_refs ?? []).map(mapGeneratedCalloutRef),
    html_table_preview: raw.html_table_preview ?? null,
    cells: (raw.cells ?? []).map(mapGeneratedSpannedCell),
  };
}

/**
 * Zero-`any` `21`-field OpenAPI-to-Canvas optical manifest normalizer (`P-66` / `INV-D07-39`).
 */
export function mapGeneratedManifestToCanvasDto(
  raw: GeneratedArtifactOpticalManifestDto
): ArtifactOpticalManifestDto {
  const mappedAnchorsByPage: Record<string, PdfSpatialAnchorDto[]> = {};
  for (const [pageKey, rawList] of Object.entries(raw.anchors_by_page)) {
    mappedAnchorsByPage[pageKey] = rawList.map(mapGeneratedSpatialAnchor);
  }
  return {
    tenant_id: raw.tenant_id,
    artifact_id: raw.artifact_id,
    original_filename: raw.original_filename,
    file_sha256: raw.file_sha256,
    artifact_status: raw.artifact_status,
    extraction_gen: raw.extraction_gen,
    active_extractor_version: raw.active_extractor_version,
    page_count: raw.page_count,
    billed_pages_count: raw.billed_pages_count,
    cache_avoided_pages_count: raw.cache_avoided_pages_count,
    billed_micro_inr: raw.billed_micro_inr,
    avoided_micro_inr: raw.avoided_micro_inr,
    formatted_billed_inr: raw.formatted_billed_inr,
    formatted_avoided_inr: raw.formatted_avoided_inr,
    pages: raw.pages.map(mapGeneratedPageSummary),
    anchors_by_page: mappedAnchorsByPage,
    hydrated_sidecar_pages: raw.hydrated_sidecar_pages ?? [],
    spotlight_target: mapGeneratedSpotlightToCanvasDto(raw.spotlight_target),
  };
}

/**
 * Zero-`any` `21`-field OpenAPI-to-Canvas single-page anchors normalizer (`P-66` / `INV-D07-39`).
 */
export function mapGeneratedPageAnchorsToCanvasDto(
  raw: GeneratedSinglePageOpticalAnchorsDto
): SinglePageOpticalAnchorsDto {
  return {
    tenant_id: raw.tenant_id,
    artifact_id: raw.artifact_id,
    extraction_gen: raw.extraction_gen,
    unit_index: raw.unit_index,
    page: mapGeneratedPageSummary(raw.page),
    anchors: raw.anchors.map(mapGeneratedSpatialAnchor),
    hydrated_sidecar: raw.hydrated_sidecar,
    spotlight_target: mapGeneratedSpotlightToCanvasDto(raw.spotlight_target),
  };
}

// Route #1: POST /api/v1/quotes/cases
export async function postCreateQuoteCase(
  personaLens: PersonaLensSelection,
  payload: CreateQuoteCaseRequestDto
): Promise<QuoteCaseHeadDto> {
  const res = await apiFetchJsonWithMeta<QuoteCaseHeadDto>("/api/v1/quotes/cases", {
    method: "POST",
    personaLens,
    requireAuth: true,
    body: payload,
  });
  if (!res.data) {
    throw new ApiHttpError(res.status, "Empty quote case creation response.");
  }
  return res.data;
}
// Route #2: GET /api/v1/quotes/cases
export function fetchQuoteCasesList(
  personaLens: PersonaLensSelection,
  options?: {
    readonly limit?: number;
    readonly offset?: number;
    readonly minWalLsn?: string | null;
    readonly ifNoneMatch?: string | null;
    readonly signal?: AbortSignal;
  }
): Promise<ApiFetchMetaResult<QuoteCaseListResponseDto>> {
  const qs = new URLSearchParams();
  if (options?.limit !== undefined) {
    qs.set("limit", String(Math.max(1, Math.min(200, Math.floor(options.limit)))));
  }
  if (options?.offset !== undefined && options.offset > 0) {
    qs.set("offset", String(Math.floor(options.offset)));
  }
  if (options?.minWalLsn && options.minWalLsn.trim()) {
    qs.set("min_wal_lsn", options.minWalLsn.trim());
  }
  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  return apiFetchJsonWithMeta<QuoteCaseListResponseDto>(`/api/v1/quotes/cases${suffix}`, {
    method: "GET",
    personaLens,
    requireAuth: true,
    ifNoneMatch: options?.ifNoneMatch ?? undefined,
    signal: options?.signal,
  });
}

// Route #3: POST /api/v1/quotes/cases/{case_uuid}/revisions/{rev}/artifacts/check-hashes
export async function postDemandCheckHashes(
  personaLens: PersonaLensSelection,
  caseUuid: string,
  rev: string,
  payload: CheckHashesRequestDto
): Promise<CheckHashesResponseDto> {
  const res = await apiFetchJsonWithMeta<CheckHashesResponseDto>(
    `/api/v1/quotes/cases/${encodeURIComponent(caseUuid)}/revisions/${encodeURIComponent(rev)}/artifacts/check-hashes`,
    {
      method: "POST",
      personaLens,
      requireAuth: true,
      body: payload,
    }
  );
  if (!res.data) {
    throw new ApiHttpError(res.status, "Empty check-hashes preflight response.");
  }
  return res.data;
}
// Route #4: POST /api/v1/quotes/cases/{case_uuid}/revisions/{rev}/artifacts/stream
export async function postDemandStreamArtifact(
  personaLens: PersonaLensSelection,
  params: {
    readonly caseUuid: string;
    readonly rev: string;
    readonly file: File;
    readonly clientSha256: string;
    readonly relativePath: string;
    readonly isBuyerRfiTrickleReply?: boolean;
    readonly signal?: AbortSignal;
  }
): Promise<PacketAdmissionReceiptDto> {
  const qs = params.isBuyerRfiTrickleReply ? "?is_buyer_rfi_trickle_reply=true" : "";
  const url = `/api/v1/quotes/cases/${encodeURIComponent(params.caseUuid)}/revisions/${encodeURIComponent(params.rev)}/artifacts/stream${qs}`;
  const resp = await apiFetchRaw(url, {
    method: "POST",
    personaLens,
    requireAuth: true,
    accept: "application/json",
    contentType: "application/octet-stream",
    extraHeaders: {
      "X-Content-Sha256": params.clientSha256.trim().toLowerCase(),
      // Header values must be Latin-1; percent-encode so any file or folder name can be sent.
      // The path keeps its "/" separators. The server decodes and validates both.
      "X-Relative-Path": params.relativePath.split("/").map(encodeURIComponent).join("/"),
      "X-Original-Filename": encodeURIComponent(params.file.name),
      "X-Declared-Mime-Type": params.file.type || "application/octet-stream",
    },
    body: params.file,
    signal: params.signal,
    uiActionId: "demand:stream-artifact",
  });
  return (await resp.json()) as PacketAdmissionReceiptDto;
}

// Route #5: POST /api/v1/quotes/cases/{case_uuid}/revisions/{rev}/artifacts/sas-mint
export async function postDemandSasMint(
  personaLens: PersonaLensSelection,
  caseUuid: string,
  rev: string,
  payload: SasMintRequestDto
): Promise<SasMintResponseDto> {
  const res = await apiFetchJsonWithMeta<SasMintResponseDto>(
    `/api/v1/quotes/cases/${encodeURIComponent(caseUuid)}/revisions/${encodeURIComponent(rev)}/artifacts/sas-mint`,
    {
      method: "POST",
      personaLens,
      requireAuth: true,
      body: payload,
    }
  );
  if (!res.data) {
    throw new ApiHttpError(res.status, "Empty SAS mint response.");
  }
  return res.data;
}
// Route #6: POST /api/v1/quotes/cases/{case_uuid}/revisions/{rev}/artifacts/sas-commit
export async function postDemandSasCommit(
  personaLens: PersonaLensSelection,
  caseUuid: string,
  rev: string,
  payload: SasCommitRequestDto
): Promise<PacketAdmissionReceiptDto> {
  const res = await apiFetchJsonWithMeta<PacketAdmissionReceiptDto>(
    `/api/v1/quotes/cases/${encodeURIComponent(caseUuid)}/revisions/${encodeURIComponent(rev)}/artifacts/sas-commit`,
    {
      method: "POST",
      personaLens,
      requireAuth: true,
      body: payload,
    }
  );
  if (!res.data) {
    throw new ApiHttpError(res.status, "Empty SAS commit response.");
  }
  return res.data;
}
// Route #7: GET /api/v1/quotes/cases/{case_uuid}/revisions/{rev}/artifacts/{artifact_id}/pages
export async function fetchDemandArtifactPagesManifest(
  personaLens: PersonaLensSelection,
  caseUuid: string,
  rev: string,
  artifactId: string,
  options?: {
    readonly focusPage?: number;
    readonly subSpanRef?: string;
    readonly progressive?: boolean;
    readonly includeAllPageAnchors?: boolean;
    readonly ifNoneMatch?: string | null;
    readonly signal?: AbortSignal;
  }
): Promise<ApiFetchMetaResult<ArtifactOpticalManifestDto>> {
  const qs = new URLSearchParams();
  if (options?.focusPage !== undefined && options.focusPage >= 1) {
    qs.set("focus_page", String(Math.floor(options.focusPage)));
  }
  if (options?.subSpanRef) {
    qs.set("sub_span_ref", options.subSpanRef);
  }
  if (options?.progressive) {
    qs.set("progressive", "true");
  }
  if (options?.includeAllPageAnchors === false) {
    qs.set("include_all_page_anchors", "false");
  }
  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  const res = await apiFetchJsonWithMeta<GeneratedArtifactOpticalManifestDto>(
    `/api/v1/quotes/cases/${encodeURIComponent(caseUuid)}/revisions/${encodeURIComponent(rev)}/artifacts/${encodeURIComponent(artifactId)}/pages${suffix}`,
    {
      method: "GET",
      personaLens,
      requireAuth: true,
      ifNoneMatch: options?.ifNoneMatch ?? undefined,
      signal: options?.signal,
    }
  );
  return {
    status: res.status,
    etag: res.etag,
    data: res.data ? mapGeneratedManifestToCanvasDto(res.data) : null,
  };
}

// Route #8: GET /api/v1/quotes/cases/{case_uuid}/revisions/{rev}/artifacts/{artifact_id}/pages/{page_no}/anchors
export async function fetchDemandArtifactSinglePageAnchors(
  personaLens: PersonaLensSelection,
  caseUuid: string,
  rev: string,
  artifactId: string,
  pageNumber: number,
  options?: {
    readonly hydrateSidecar?: boolean;
    readonly subSpanRef?: string;
    readonly ifNoneMatch?: string | null;
    readonly signal?: AbortSignal;
  }
): Promise<SinglePageOpticalAnchorsDto> {
  const qs = new URLSearchParams();
  if (options?.hydrateSidecar === false) {
    qs.set("hydrate_sidecar", "false");
  }
  if (options?.subSpanRef) {
    qs.set("sub_span_ref", options.subSpanRef);
  }
  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  const res = await apiFetchJsonWithMeta<GeneratedSinglePageOpticalAnchorsDto>(
    `/api/v1/quotes/cases/${encodeURIComponent(caseUuid)}/revisions/${encodeURIComponent(rev)}/artifacts/${encodeURIComponent(artifactId)}/pages/${Math.max(1, Math.floor(pageNumber))}/anchors${suffix}`,
    {
      method: "GET",
      personaLens,
      requireAuth: true,
      ifNoneMatch: options?.ifNoneMatch ?? undefined,
      signal: options?.signal,
    }
  );
  if (!res.data) {
    throw new ApiHttpError(res.status, "Single-page optical anchors returned empty body.");
  }
  return mapGeneratedPageAnchorsToCanvasDto(res.data);
}

// Bounded RAM-only ETag cache for Demand 300-DPI PNG blobs (zero browser Web Storage)
const DEMAND_RAM_PAGE_PNG_CACHE_MAX = 24;
const demandRamPagePngCache = new Map<
  string,
  { readonly blob: Blob; readonly etag: string; readonly verifiedBytes: number }
>();

export function clearDemandRamPagePngCache(): void {
  demandRamPagePngCache.clear();
}

// Route #9: GET /api/v1/quotes/pages/{unit_sha256}/png
export async function fetchDemandCachedPagePngWithEtag(
  personaLens: PersonaLensSelection,
  unitSha256: string,
  options?: { readonly signal?: AbortSignal; readonly revalidateEtag?: boolean }
): Promise<CachedPagePngResult> {
  const normSha = unitSha256.trim().toLowerCase();
  const cached = demandRamPagePngCache.get(normSha);
  if (cached && !options?.revalidateEtag) {
    return {
      blob: cached.blob,
      etag: cached.etag,
      httpStatus: 304,
      verifiedBytes: cached.verifiedBytes,
      serverLatencyMs: 0,
      clientRoundtripMs: 0,
    };
  }
  const t0 = performance.now();
  const resp = await apiFetchRaw(`/api/v1/quotes/pages/${encodeURIComponent(normSha)}/png`, {
    method: "GET",
    personaLens,
    requireAuth: true,
    accept: "image/png",
    ifNoneMatch: cached?.etag,
    allowNotModified: Boolean(cached),
    timeoutMs: PNG_FETCH_TIMEOUT_MS,
    signal: options?.signal,
    uiActionId: "demand:fetch-page-png",
  });
  const clientRoundtripMs = Math.max(1, Math.round(performance.now() - t0));
  if (resp.status === 304 && cached) {
    return {
      blob: cached.blob,
      etag: resp.headers.get("ETag") ?? cached.etag,
      httpStatus: 304,
      verifiedBytes: cached.verifiedBytes,
      serverLatencyMs: 0,
      clientRoundtripMs,
    };
  }
  const blob = await resp.blob();
  const etag = resp.headers.get("ETag") ?? `"${normSha}"`;
  const serverLatencyMs = Number(resp.headers.get("X-Server-Latency-Ms") ?? "0") || 0;
  if (demandRamPagePngCache.size >= DEMAND_RAM_PAGE_PNG_CACHE_MAX) {
    const oldestKey = demandRamPagePngCache.keys().next().value;
    if (oldestKey) {
      demandRamPagePngCache.delete(oldestKey);
    }
  }
  demandRamPagePngCache.set(normSha, { blob, etag, verifiedBytes: blob.size });
  return {
    blob,
    etag,
    httpStatus: 200,
    verifiedBytes: blob.size,
    serverLatencyMs,
    clientRoundtripMs,
  };
}

// Route #10: GET /api/v1/quotes/cases/{case_uuid}/revisions/{rev}/glassbox
export function fetchDemandTurnGlassbox(
  personaLens: PersonaLensSelection,
  caseUuid: string,
  rev: string,
  options?: {
    readonly minWalLsn?: string | null;
    readonly ifNoneMatch?: string | null;
    readonly signal?: AbortSignal;
  }
): Promise<ApiFetchMetaResult<GlassboxReadResponseDto>> {
  const qs = new URLSearchParams();
  if (options?.minWalLsn && options.minWalLsn.trim()) {
    qs.set("min_wal_lsn", options.minWalLsn.trim());
  }
  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  return apiFetchJsonWithMeta<GlassboxReadResponseDto>(
    `/api/v1/quotes/cases/${encodeURIComponent(caseUuid)}/revisions/${encodeURIComponent(rev)}/glassbox${suffix}`,
    {
      method: "GET",
      personaLens,
      requireAuth: true,
      ifNoneMatch: options?.ifNoneMatch ?? undefined,
      signal: options?.signal,
    }
  );
}

// Route #11: GET /api/v1/quotes/cases/{case_uuid}/revisions/{rev}/progress
export function fetchDemandRevisionProgressWithEtag(
  personaLens: PersonaLensSelection,
  caseUuid: string,
  rev: string,
  options?: {
    readonly sinceSeq?: number;
    readonly ifNoneMatch?: string | null;
    readonly signal?: AbortSignal;
  }
): Promise<ApiFetchMetaResult<JobProgressResponseDto>> {
  const sinceSeq = Math.max(0, Math.floor(options?.sinceSeq ?? 0));
  return apiFetchJsonWithMeta<JobProgressResponseDto>(
    `/api/v1/quotes/cases/${encodeURIComponent(caseUuid)}/revisions/${encodeURIComponent(rev)}/progress?since_seq=${sinceSeq}`,
    {
      method: "GET",
      personaLens,
      requireAuth: true,
      ifNoneMatch: options?.ifNoneMatch ?? undefined,
      signal: options?.signal,
    }
  );
}

// Route #12: POST /api/v1/quotes/cases/{case_uuid}/revisions/{rev}/turns
export function postSubmitDemandCopilotTurn(
  personaLens: PersonaLensSelection,
  caseUuid: string,
  rev: string,
  ifMatch: string,
  payload: EngineerTurnActionRequestDto | OverrideReSolveRequestDto
): Promise<ApiFetchMetaResult<CommittedTurnReceiptDto>> {
  return apiFetchJsonWithMeta<CommittedTurnReceiptDto>(
    `/api/v1/quotes/cases/${encodeURIComponent(caseUuid)}/revisions/${encodeURIComponent(rev)}/turns`,
    {
      method: "POST",
      personaLens,
      requireAuth: true,
      ifMatch,
      body: payload,
    }
  );
}

// Route #13: POST /api/v1/quotes/cases/{case_uuid}/revisions/{rev}/fork
export async function postForkDemandQuoteRevision(
  personaLens: PersonaLensSelection,
  caseUuid: string,
  rev: string,
  ifMatch: string,
  payload: ForkQuoteRevisionRequestDto
): Promise<RevisionForkReceiptDto> {
  const res = await apiFetchJsonWithMeta<RevisionForkReceiptDto>(
    `/api/v1/quotes/cases/${encodeURIComponent(caseUuid)}/revisions/${encodeURIComponent(rev)}/fork`,
    {
      method: "POST",
      personaLens,
      requireAuth: true,
      ifMatch,
      body: payload,
    }
  );
  if (!res.data) {
    throw new ApiHttpError(res.status, "Empty revision fork response.");
  }
  return res.data;
}
// Route #14: POST /api/v1/quotes/cases/{case_uuid}/revisions/{rev}/issue-frozen-quote
export async function postIssueFrozenQuote(
  personaLens: PersonaLensSelection,
  caseUuid: string,
  rev: string,
  ifMatch: string,
  payload: IssueFrozenQuoteRequestDto
): Promise<FrozenQuoteIssuanceReceiptDto> {
  const res = await apiFetchJsonWithMeta<FrozenQuoteIssuanceReceiptDto>(
    `/api/v1/quotes/cases/${encodeURIComponent(caseUuid)}/revisions/${encodeURIComponent(rev)}/issue-frozen-quote`,
    {
      method: "POST",
      personaLens,
      requireAuth: true,
      ifMatch,
      body: payload,
      uiActionId: "demand:issue-frozen-quote",
    }
  );
  if (!res.data) {
    throw new ApiHttpError(res.status, "Empty frozen quote issuance receipt.");
  }
  return res.data;
}
// Route #15: POST /api/v1/quotes/cases/{case_uuid}/revisions/{rev}/reconcile-po
export async function postReconcileWonPo(
  personaLens: PersonaLensSelection,
  caseUuid: string,
  rev: string,
  ifMatch: string,
  payload: ReconcilePoRequestDto
): Promise<PoReconciliationHyperedgeResultDto> {
  const res = await apiFetchJsonWithMeta<PoReconciliationHyperedgeResultDto>(
    `/api/v1/quotes/cases/${encodeURIComponent(caseUuid)}/revisions/${encodeURIComponent(rev)}/reconcile-po`,
    {
      method: "POST",
      personaLens,
      requireAuth: true,
      ifMatch,
      body: payload,
    }
  );
  if (!res.data) {
    throw new ApiHttpError(res.status, "Empty PO reconciliation response.");
  }
  return res.data;
}
// Route #16: GET /api/v1/quotes/cases/{case_uuid}/revisions/{rev}/exports/{artifact_kind}
export async function downloadDemandWormExport(
  personaLens: PersonaLensSelection,
  caseUuid: string,
  rev: string,
  artifactKind: ExportArtifactKind,
  options?: { readonly ifNoneMatch?: string | null; readonly signal?: AbortSignal }
): Promise<{ readonly blob: Blob; readonly filename: string; readonly etag: string | null }> {
  const resp = await apiFetchRaw(
    `/api/v1/quotes/cases/${encodeURIComponent(caseUuid)}/revisions/${encodeURIComponent(rev)}/exports/${encodeURIComponent(artifactKind)}`,
    {
      method: "GET",
      personaLens,
      requireAuth: true,
      accept: "application/octet-stream",
      ifNoneMatch: options?.ifNoneMatch ?? undefined,
      signal: options?.signal,
      uiActionId: `demand:download-${artifactKind.toLowerCase()}`,
    }
  );
  const blob = await resp.blob();
  const disp = resp.headers.get("Content-Disposition") ?? "";
  const fnMatch = /filename="?([^";]+)"?/i.exec(disp);
  const extMap: Record<ExportArtifactKind, string> = {
    OFFER_DOCX: "docx",
    OFFER_PDF: "pdf",
    SCHEDULE_XLSX: "xlsx",
    TURNAROUND_XLSX: "xlsx",
    TURNAROUND_CSV: "csv",
    RFI_PACK_DOCX: "docx",
    RFI_PACK_PDF: "pdf",
    RFI_PACK_XLSX: "xlsx",
  };
  const filename =
    fnMatch?.[1]?.trim() || `${caseUuid.slice(0, 8)}_${rev}_${artifactKind.toLowerCase()}.${extMap[artifactKind]}`;
  return { blob, filename, etag: resp.headers.get("ETag") };
}

// Route #17: GET /api/v1/quotes/cases/{case_uuid}/revisions/{rev}/replay-verify
export async function fetchDemandOfflineReplayVerify(
  personaLens: PersonaLensSelection,
  caseUuid: string,
  rev: string,
  options?: { readonly signal?: AbortSignal }
): Promise<OfflineReplayVerificationReportDto> {
  const res = await apiFetchJsonWithMeta<OfflineReplayVerificationReportDto>(
    `/api/v1/quotes/cases/${encodeURIComponent(caseUuid)}/revisions/${encodeURIComponent(rev)}/replay-verify`,
    {
      method: "GET",
      personaLens,
      requireAuth: true,
      signal: options?.signal,
    }
  );
  if (!res.data) {
    throw new ApiHttpError(res.status, "Empty offline replay verification response.");
  }
  return res.data;
}
// Route #18: GET /api/v1/quotes/recall-radar
export function fetchDemandRecallRadar(
  personaLens: PersonaLensSelection,
  options?: {
    readonly windowDays?: number;
    readonly ifNoneMatch?: string | null;
    readonly signal?: AbortSignal;
  }
): Promise<ApiFetchMetaResult<RecallRadarResponseDto>> {
  const qs = new URLSearchParams();
  if (options?.windowDays !== undefined) {
    qs.set("window_days", String(Math.max(1, Math.min(365, Math.floor(options.windowDays)))));
  }
  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  return apiFetchJsonWithMeta<RecallRadarResponseDto>(`/api/v1/quotes/recall-radar${suffix}`, {
    method: "GET",
    personaLens,
    requireAuth: true,
    ifNoneMatch: options?.ifNoneMatch ?? undefined,
    signal: options?.signal,
  });
}

// Route #19: POST /api/v1/quotes/cases/{case_uuid}/revisions/{rev}/artifacts/{artifact_id}/override-misfile
export async function postOverrideArtifactMisfile(
  personaLens: PersonaLensSelection,
  caseUuid: string,
  rev: string,
  artifactId: string,
  payload: OverrideArtifactMisfileRequestDto
): Promise<OverrideArtifactMisfileResponseDto> {
  const res = await apiFetchJsonWithMeta<OverrideArtifactMisfileResponseDto>(
    `/api/v1/quotes/cases/${encodeURIComponent(caseUuid)}/revisions/${encodeURIComponent(rev)}/artifacts/${encodeURIComponent(artifactId)}/override-misfile`,
    {
      method: "POST",
      personaLens,
      requireAuth: true,
      body: payload,
    }
  );
  if (!res.data) {
    throw new ApiHttpError(res.status, "Empty misfile override response.");
  }
  return res.data;
}
// Route #20: POST /api/v1/quotes/cases/{case_uuid}/ocr-overflow/approve
export async function postApproveOcrOverflow(
  personaLens: PersonaLensSelection,
  caseUuid: string,
  payload: ApproveOcrOverflowRequestDto
): Promise<RasterOverflowApprovalGrantDto> {
  const res = await apiFetchJsonWithMeta<RasterOverflowApprovalGrantDto>(
    `/api/v1/quotes/cases/${encodeURIComponent(caseUuid)}/ocr-overflow/approve`,
    {
      method: "POST",
      personaLens,
      requireAuth: true,
      body: payload,
    }
  );
  if (!res.data) {
    throw new ApiHttpError(res.status, "Empty OCR overflow approval receipt.");
  }
  return res.data;
}

export type { AuthorityPinRecordDto, AuthorityPinsListResponseDto };

export interface CallNoteRecordDto {
  readonly note_id: string;
  readonly quote_case_uuid: string;
  readonly author_entra_oid: string;
  readonly author_display_name: string;
  readonly caller_channel: string;
  readonly note_text: string;
  readonly created_at_utc: string;
}

export async function fetchRevisionAuthorityPins(
  personaLens: PersonaLensSelection,
  caseUuid: string,
  rev: string
): Promise<AuthorityPinsListResponseDto> {
  const res = await apiFetchJsonWithMeta<AuthorityPinsListResponseDto>(
    `/api/v1/quotes/cases/${encodeURIComponent(caseUuid)}/revisions/${encodeURIComponent(rev)}/pins`,
    { method: "GET", personaLens, requireAuth: true, uiActionId: "demand:list-pins" }
  );
  return (
    res.data ?? {
      quote_case_uuid: caseUuid,
      revision_label: rev,
      pins: [],
      current_premise_constraint_hash: null,
      group_premise_hashes: [],
    }
  );
}

export async function postProposeRevisionAuthorityPin(
  personaLens: PersonaLensSelection,
  caseUuid: string,
  rev: string,
  payload: {
    readonly pin_kind:
      | "SAFETY_WAIVER_PIN"
      | "STATUTORY_DEVIATION_PIN"
      | "SENIOR_TECHNICAL_REVIEW_PIN"
      | "COMMERCIAL_HOLD_PIN";
    readonly target_spec_group_id?: string | null;
    readonly premise_constraint_hash: string;
    readonly rationale_text: string;
  }
): Promise<AuthorityPinRecordDto> {
  const res = await apiFetchJsonWithMeta<AuthorityPinRecordDto>(
    `/api/v1/quotes/cases/${encodeURIComponent(caseUuid)}/revisions/${encodeURIComponent(rev)}/pins/propose`,
    { method: "POST", personaLens, requireAuth: true, body: payload, uiActionId: "demand:propose-pin" }
  );
  if (!res.data) {
    throw new ApiHttpError(res.status, "Empty authority pin proposal response.");
  }
  return res.data;
}

export async function postCountersignRevisionAuthorityPin(
  personaLens: PersonaLensSelection,
  caseUuid: string,
  rev: string,
  pinId: string,
  payload: { readonly expected_premise_constraint_hash: string; readonly countersign_note?: string }
): Promise<AuthorityPinRecordDto> {
  const res = await apiFetchJsonWithMeta<AuthorityPinRecordDto>(
    `/api/v1/quotes/cases/${encodeURIComponent(caseUuid)}/revisions/${encodeURIComponent(rev)}/pins/${encodeURIComponent(pinId)}/countersign`,
    { method: "POST", personaLens, requireAuth: true, body: payload, uiActionId: "demand:countersign-pin" }
  );
  if (!res.data) {
    throw new ApiHttpError(res.status, "Empty authority pin countersign response.");
  }
  return res.data;
}

export async function postRejectRevisionAuthorityPin(
  personaLens: PersonaLensSelection,
  caseUuid: string,
  rev: string,
  pinId: string,
  rejectReason: string
): Promise<AuthorityPinRecordDto> {
  const res = await apiFetchJsonWithMeta<AuthorityPinRecordDto>(
    `/api/v1/quotes/cases/${encodeURIComponent(caseUuid)}/revisions/${encodeURIComponent(rev)}/pins/${encodeURIComponent(pinId)}/reject`,
    {
      method: "POST",
      personaLens,
      requireAuth: true,
      body: { reject_reason: rejectReason },
      uiActionId: "demand:reject-pin",
    }
  );
  if (!res.data) {
    throw new ApiHttpError(res.status, "Empty authority pin reject response.");
  }
  return res.data;
}

export async function fetchCaseCallNotes(
  personaLens: PersonaLensSelection,
  caseUuid: string
): Promise<{ readonly notes: readonly CallNoteRecordDto[] }> {
  const res = await apiFetchJsonWithMeta<{ readonly notes: readonly CallNoteRecordDto[] }>(
    `/api/v1/quotes/cases/${encodeURIComponent(caseUuid)}/call-notes`,
    { method: "GET", personaLens, requireAuth: true, uiActionId: "demand:list-call-notes" }
  );
  return res.data ?? { notes: [] };
}

export async function postAppendCaseCallNote(
  personaLens: PersonaLensSelection,
  caseUuid: string,
  payload: { readonly note_text: string; readonly caller_channel: "PHONE" | "EMAIL" | "WHATSAPP" | "MEETING" }
): Promise<CallNoteRecordDto> {
  const res = await apiFetchJsonWithMeta<CallNoteRecordDto>(
    `/api/v1/quotes/cases/${encodeURIComponent(caseUuid)}/call-notes`,
    { method: "POST", personaLens, requireAuth: true, body: payload, uiActionId: "demand:append-call-note" }
  );
  if (!res.data) {
    throw new ApiHttpError(res.status, "Empty call note receipt.");
  }
  return res.data;
}

export async function postEscalateQuoteCase(
  personaLens: PersonaLensSelection,
  caseUuid: string,
  payload: { readonly reason_text: string; readonly target_senior_oid?: string | null }
): Promise<{ readonly quote_case_uuid: string; readonly senior_review_required: boolean }> {
  const res = await apiFetchJsonWithMeta<{
    readonly quote_case_uuid: string;
    readonly senior_review_required: boolean;
  }>(`/api/v1/quotes/cases/${encodeURIComponent(caseUuid)}/escalate`, {
    method: "POST",
    personaLens,
    requireAuth: true,
    body: payload,
    uiActionId: "demand:escalate-case",
  });
  if (!res.data) {
    throw new ApiHttpError(res.status, "Empty escalate receipt.");
  }
  return res.data;
}

export async function postBulkTriageCases(
  personaLens: PersonaLensSelection,
  payload: {
    readonly case_uuids: readonly string[];
    readonly action: "CLAIM" | "REASSIGN" | "PARK_P3";
    readonly target_assignee_oid?: string | null;
    readonly reason_note?: string;
  }
): Promise<{ readonly action: string; readonly updated_case_uuids: readonly string[] }> {
  const res = await apiFetchJsonWithMeta<{
    readonly action: string;
    readonly updated_case_uuids: readonly string[];
  }>("/api/v1/quotes/cases/bulk-triage", {
    method: "POST",
    personaLens,
    requireAuth: true,
    body: payload,
    uiActionId: "demand:bulk-triage",
  });
  if (!res.data) {
    throw new ApiHttpError(res.status, "Empty bulk triage receipt.");
  }
  return res.data;
}

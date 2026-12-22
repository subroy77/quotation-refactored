/**
 * Apple HIG Screen 5B — Corporate Stationery Vault, Check C8 Safety-Anchor Proof &
 * Multi-Page WeasyPrint UTF-8 Offer/ISA-20 Preview Studio (`Q-SS-11` / `CA-08` / `Fork F1=A`).
 *
 * Security & Compliance Invariants:
 * - Zero new npm dependencies (`FG-15`)
 * - Zero browser Web Storage persistence (`Q-S1P-16`)
 * - Zero raw HTML string injection (`FG-15`)
 * - `100%` strict `CSP` (`img-src 'self' blob:`): `Fork F1=A` renders multi-page `WeasyPrint`
 *   PDF pages as server-rasterized `pypdfium2` PNG blobs without weakening `object-src 'none'`.
 */

import { useEffect, useRef, useState } from "preact/hooks";
import {
  AlertIcon,
  CheckCircleIcon,
  ChevronRightIcon,
  LockIcon,
  RefreshIcon,
  UploadIcon,
} from "../components/AppleIcons";
import { GlossarySup } from "../components/GlossaryTerm";
import {
  evaluateSupplyEpochOccConflict,
  SupplyOccRebaseBanner,
} from "./Screen5SupplyStudio/panels/SupplyOccRebaseBanner";
import type {
  CorporateTemplateAssetDto,
  MarketProfileScopeCode,
  OccRebaseConflictSnapshot,
  PersonaLensSelection,
  StationeryPreviewRenderDto,
  StationeryStudioApiActions,
  StationeryStudioOverviewDto,
  TemplateArtifactSlotCode,
  TemplateUploadRejectionDetailDto,
} from "../types/api";

export interface Screen5BStationeryStudioProps {
  personaLens: PersonaLensSelection;
  canCurateTemplates: boolean;
  canSafetyApprove: boolean;
  apiActions: StationeryStudioApiActions;
}

interface SlotDisplayMeta {
  slotRole: TemplateArtifactSlotCode;
  title: string;
  subtitle: string;
  acceptExt: string;
  requiresCheckC8: boolean;
}

const ACTIVE_STATIONERY_SLOTS: readonly SlotDisplayMeta[] = [
  {
    slotRole: "TECH_OFFER_LETTERHEAD_DOCX",
    title: "Technical Offer Letterhead (.docx)",
    subtitle: "Word letterhead for customer technical offers — enforced by Check C8 (6/6 visible anchors).",
    acceptExt: ".docx,.docm",
    requiresCheckC8: true,
  },
  {
    slotRole: "ISA20_DATASHEET_PAGED_HTML",
    title: "Offer & ISA-20 Datasheet Layout (.html)",
    subtitle: "CSS Paged Media template rendered by WeasyPrint into multi-page UTF-8 A4 PDFs.",
    acceptExt: ".html,.htm",
    requiresCheckC8: true,
  },
  {
    slotRole: "MASTER_SCHEDULE_AND_TQ_XLSX",
    title: "Master Tag & TQ Schedule (.xlsx)",
    subtitle: "3-tab Excel workbook template with OWASP formula-injection escaping.",
    acceptExt: ".xlsx,.xlsm",
    requiresCheckC8: false,
  },
  {
    slotRole: "STANDARD_QAP_ANNEXURE_DOCX",
    title: "Standard QAP Annexure (.docx)",
    subtitle: "Optional Quality Assurance Plan & inspection annexure template.",
    acceptExt: ".docx,.docm",
    requiresCheckC8: false,
  },
];

const MAX_TEMPLATE_UPLOAD_BYTES = 15 * 1024 * 1024; // 15 MiB (`CA-08.2` / `017.sql`)

function isOsOrWordTempLockFile(filename: string): boolean {
  const base = filename.split(/[\\/]/).pop()?.trim() ?? "";
  const low = base.toLowerCase();
  return (
    base.startsWith("~$") ||
    base.startsWith("._") ||
    low === ".ds_store" ||
    low === "thumbs.db" ||
    low === "desktop.ini" ||
    low.endsWith(".tmp")
  );
}

function formatByteSize(bytes: number): string {
  if (bytes < 1024) {
    return `${bytes} B`;
  }
  if (bytes < 1024 * 1024) {
    return `${(bytes / 1024).toFixed(1)} KB`;
  }
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export function Screen5BStationeryStudio(props: Screen5BStationeryStudioProps) {
  const { personaLens, canCurateTemplates, canSafetyApprove, apiActions } = props;

  const [marketScope, setMarketScope] = useState<MarketProfileScopeCode>("ALL_MARKETS");
  const [studio, setStudio] = useState<StationeryStudioOverviewDto | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [loadError, setLoadError] = useState<string | null>(null);

  const [uploadingSlot, setUploadingSlot] = useState<TemplateArtifactSlotCode | null>(null);
  const [bindingSlot, setBindingSlot] = useState<TemplateArtifactSlotCode | null>(null);
  const [uploadSuccessMsg, setUploadSuccessMsg] = useState<string | null>(null);
  const [occConflict, setOccConflict] = useState<OccRebaseConflictSnapshot | null>(null);
  const [rejectionCard, setRejectionCard] = useState<{
    slotRole: TemplateArtifactSlotCode;
    filename: string;
    detail: TemplateUploadRejectionDetailDto;
  } | null>(null);

  const [previewBusy, setPreviewBusy] = useState<boolean>(false);
  const [previewError, setPreviewError] = useState<string | null>(null);
  const [previewData, setPreviewData] = useState<StationeryPreviewRenderDto | null>(null);
  const [selectedPageIdx, setSelectedPageIdx] = useState<number>(0);
  const [pageCacheVersion, setPageCacheVersion] = useState<number>(0);
  const [pageImgLoading, setPageImgLoading] = useState<boolean>(false);
  const [downloadBusyFmt, setDownloadBusyFmt] = useState<string | null>(null);

  const pageBlobMapRef = useRef<Map<number, string>>(new Map());
  const cachedPreviewIdRef = useRef<string | null>(null);
  const inFlightPagesRef = useRef<Set<number>>(new Set());
  const fileInputRefs = useRef<Partial<Record<TemplateArtifactSlotCode, HTMLInputElement | null>>>({});

  function clearPageBlobCache(): void {
    for (const objUrl of pageBlobMapRef.current.values()) {
      URL.revokeObjectURL(objUrl);
    }
    pageBlobMapRef.current.clear();
    inFlightPagesRef.current.clear();
    cachedPreviewIdRef.current = null;
    setPageCacheVersion((v) => v + 1);
  }

  useEffect(() => {
    return () => {
      clearPageBlobCache();
    };
  }, []);

  async function refreshStudio(scopeToLoad: MarketProfileScopeCode = marketScope): Promise<void> {
    setLoading(true);
    setLoadError(null);
    try {
      const res = await apiActions.fetchOverview(personaLens, scopeToLoad);
      setStudio(res);
    } catch (err) {
      setLoadError(err instanceof Error ? err.message : "Failed to load Stationery Studio.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void refreshStudio(marketScope);
  }, [personaLens, marketScope]);

  // Cache fetched page `blob:` URLs per `preview_id` (`Map<pageIdx, blobUrl>`) & quietly prefetch `page + 1`
  useEffect(() => {
    const pageUrls = previewData?.page_image_urls ?? [];
    if (!previewData || pageUrls.length === 0) {
      clearPageBlobCache();
      return;
    }
    if (cachedPreviewIdRef.current !== previewData.preview_id) {
      clearPageBlobCache();
      cachedPreviewIdRef.current = previewData.preview_id;
    }

    const total = pageUrls.length;
    const safeIdx = Math.max(0, Math.min(selectedPageIdx, total - 1));
    const ctrl = new AbortController();

    async function ensurePageLoaded(idx: number, isActivePage: boolean): Promise<void> {
      const urls = previewData?.page_image_urls ?? [];
      if (!previewData || idx < 0 || idx >= urls.length) {
        return;
      }
      if (pageBlobMapRef.current.has(idx) || inFlightPagesRef.current.has(idx)) {
        return;
      }
      const pageUrl = urls[idx];
      if (!pageUrl) {
        return;
      }
      inFlightPagesRef.current.add(idx);
      if (isActivePage) {
        setPageImgLoading(true);
      }
      try {
        const blob = await apiActions.fetchPreviewPageBlob(
          personaLens,
          pageUrl,
          ctrl.signal
        );
        if (ctrl.signal.aborted || cachedPreviewIdRef.current !== previewData.preview_id) {
          return;
        }
        const objUrl = URL.createObjectURL(blob);
        pageBlobMapRef.current.set(idx, objUrl);
        setPageCacheVersion((v) => v + 1);
      } catch (err) {
        if (isActivePage && !ctrl.signal.aborted) {
          setPreviewError(err instanceof Error ? err.message : "Could not load rendered PDF page image.");
        }
      } finally {
        inFlightPagesRef.current.delete(idx);
        if (isActivePage && !ctrl.signal.aborted) {
          setPageImgLoading(false);
        }
      }
    }

    void ensurePageLoaded(safeIdx, true).then(() => {
      if (!ctrl.signal.aborted && safeIdx + 1 < total) {
        void ensurePageLoaded(safeIdx + 1, false);
      }
    });

    return () => {
      ctrl.abort();
    };
  }, [previewData, selectedPageIdx, personaLens]);

  const activePageBlobUrl = previewData
    ? (pageBlobMapRef.current.get(
        Math.max(0, Math.min(selectedPageIdx, Math.max(0, (previewData.page_image_urls ?? []).length - 1)))
      ) ?? null)
    : null;
  void pageCacheVersion;

  async function handleFileSelected(slotRole: TemplateArtifactSlotCode, file: File | null): Promise<void> {
    if (!file) {
      return;
    }
    setUploadSuccessMsg(null);
    setRejectionCard(null);

    // M1-04 Client-Side Preflight Guard: reject 0 B, > 15 MiB, and ~$ Word/OS lock files before uploading 1 byte!
    const maxBytes = studio?.limits.max_archive_bytes ?? MAX_TEMPLATE_UPLOAD_BYTES;
    if (isOsOrWordTempLockFile(file.name)) {
      setRejectionCard({
        slotRole,
        filename: file.name,
        detail: {
          error_code: "OS_OR_TEMP_LOCK_FILE_BLOCKED",
          message: "Temporary Office/OS lock file (~$*, .DS_Store, Thumbs.db) blocked before upload.",
          reasons: [
            `OS_OR_TEMP_LOCK_FILE_BLOCKED: '${file.name}' is an active Word/OS lock file; close Word and pick the saved template.`,
          ],
          ocr_spend_rupees: 0,
          saved_bytes: 0,
        },
      });
      const inp = fileInputRefs.current[slotRole];
      if (inp) {
        inp.value = "";
      }
      return;
    }
    if (file.size <= 0) {
      setRejectionCard({
        slotRole,
        filename: file.name,
        detail: {
          error_code: "TEMPLATE_EMPTY_UPLOAD",
          message: "Empty 0-byte file blocked client-side before upload.",
          reasons: ["TEMPLATE_EMPTY_UPLOAD: file has 0 bytes."],
          ocr_spend_rupees: 0,
          saved_bytes: 0,
        },
      });
      const inp = fileInputRefs.current[slotRole];
      if (inp) {
        inp.value = "";
      }
      return;
    }
    if (file.size > maxBytes) {
      setRejectionCard({
        slotRole,
        filename: file.name,
        detail: {
          error_code: "TEMPLATE_ARCHIVE_EXCEEDS_15MIB",
          message: `File (${formatByteSize(file.size)}) exceeds the 15 MiB (${formatByteSize(maxBytes)}) corporate template limit.`,
          reasons: [`TEMPLATE_ARCHIVE_EXCEEDS_15MIB: ${file.size} B > ${maxBytes} B.`],
          ocr_spend_rupees: 0,
          saved_bytes: 0,
        },
      });
      const inp = fileInputRefs.current[slotRole];
      if (inp) {
        inp.value = "";
      }
      return;
    }

    setUploadingSlot(slotRole);
    try {
      const outcome = await apiActions.uploadTemplate(personaLens, {
        slotRole,
        marketProfileScope: marketScope,
        file,
        autoBind: true,
        expectedPackSha256: studio?.active_pack.pack_sha256 ?? null,
      });
      if (!outcome.ok) {
        setRejectionCard({
          slotRole,
          filename: file.name,
          detail: outcome.rejection,
        });
        return;
      }
      const healed = outcome.data.coalesced_split_runs_count;
      setUploadSuccessMsg(
        `Verified & bound "${outcome.data.asset.original_filename}" (SHA-256 ${outcome.data.asset.asset_sha256.slice(
          0,
          12
        )}… · Check C8 6/6 · ₹0 OCR${healed > 0 ? ` · healed ${healed} split Word run(s)` : ""}).`
      );
      await refreshStudio(marketScope);
    } catch (err) {
      const occ = evaluateSupplyEpochOccConflict(err, "Stationery Upload");
      if (occ) {
        setOccConflict(occ);
      }
      setRejectionCard({
        slotRole,
        filename: file.name,
        detail: {
          error_code: "UPLOAD_ERROR",
          message: err instanceof Error ? err.message : "Upload failed.",
          reasons: [err instanceof Error ? err.message : "Unexpected upload error."],
          ocr_spend_rupees: 0,
          saved_bytes: 0,
        },
      });
    } finally {
      setUploadingSlot(null);
      const inp = fileInputRefs.current[slotRole];
      if (inp) {
        inp.value = "";
      }
    }
  }

  async function handleBindSlot(slotRole: TemplateArtifactSlotCode, assetId: string | null): Promise<void> {
    setBindingSlot(slotRole);
    setUploadSuccessMsg(null);
    setRejectionCard(null);
    try {
      const res = await apiActions.bindTemplateSlot(personaLens, {
        template_slot_role: slotRole,
        template_asset_id: assetId,
        market_profile_scope: marketScope,
        expected_pack_sha256: studio?.active_pack.pack_sha256 ?? null,
      });
      setUploadSuccessMsg(
        assetId === null
          ? `Reverted ${slotRole} to Built-In Canonical Pack (Tier 2 · Pack ${res.active_pack.pack_sha256.slice(0, 12)}…).`
          : `Bound selected WORM asset to ${slotRole} (Pack ${res.active_pack.pack_sha256.slice(0, 12)}…).`
      );
      await refreshStudio(marketScope);
    } catch (err) {
      const occ = evaluateSupplyEpochOccConflict(err, "Template Slot Bind");
      if (occ) {
        setOccConflict(occ);
      }
      setLoadError(err instanceof Error ? err.message : "Failed to update slot binding.");
    } finally {
      setBindingSlot(null);
    }
  }

  async function handleRenderPreview(): Promise<void> {
    setPreviewBusy(true);
    setPreviewError(null);
    try {
      const rendered = await apiActions.renderPreview(personaLens, {
        marketProfileScope: marketScope,
        tagCount: 30,
      });
      setPreviewData(rendered);
      setSelectedPageIdx(0);
    } catch (err) {
      setPreviewError(err instanceof Error ? err.message : "Failed to render sample multi-page PDF.");
    } finally {
      setPreviewBusy(false);
    }
  }

  async function handleDownloadStarter(slotRole: TemplateArtifactSlotCode): Promise<void> {
    try {
      await apiActions.downloadStarterTemplate(personaLens, slotRole);
    } catch (err) {
      setLoadError(err instanceof Error ? err.message : "Failed to download starter template.");
    }
  }

  async function handleDownloadPreview(fmt: "pdf" | "docx" | "xlsx"): Promise<void> {
    if (!previewData) {
      return;
    }
    setDownloadBusyFmt(fmt);
    try {
      const url = previewData.download_urls[fmt];
      const fname =
        fmt === "pdf"
          ? "sample_offer_and_isa20_multipage.pdf"
          : fmt === "docx"
            ? "sample_technical_offer_letterhead.docx"
            : "sample_master_schedule_and_tq.xlsx";
      await apiActions.downloadPreviewArtifact(personaLens, url, fname);
    } catch (err) {
      setPreviewError(err instanceof Error ? err.message : `Could not download ${fmt.toUpperCase()} artifact.`);
    } finally {
      setDownloadBusyFmt(null);
    }
  }

  const activePack = studio?.active_pack ?? null;
  const c8Report = activePack?.check_c8_report ?? null;
  const effectiveCanManage = Boolean(canCurateTemplates && (studio?.can_manage_templates ?? true));

  const uploadedBySlot = (slotRole: TemplateArtifactSlotCode): CorporateTemplateAssetDto[] =>
    (studio?.uploaded_assets ?? []).filter((a) => a.template_slot_role === slotRole);

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "18px" }} data-testid="screen-5b-stationery-studio">
      <SupplyOccRebaseBanner
        conflict={occConflict}
        isReloading={loading}
        onReloadSnapshot={() => {
          setOccConflict(null);
          void refreshStudio(marketScope);
        }}
        onDismiss={() => setOccConflict(null)}
      />
      {/* Studio Header Card */}
      <section class="ap-card" style={{ padding: "22px 24px" }}>
        <div
          style={{
            display: "flex",
            flexWrap: "wrap",
            justifyContent: "space-between",
            alignItems: "flex-start",
            gap: "14px",
          }}
        >
          <div>
            <div style={{ display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap" }}>
              <h1 style={{ margin: 0, fontSize: "20px", fontWeight: 600, letterSpacing: "-0.02em", color: "#1D1D1F" }}>
                Corporate Stationery &amp; PDF Studio
              </h1>
              <GlossarySup term="TWO_TIER_TEMPLATE_PACK" />
              {c8Report && (
                <span
                  data-testid="stationery-check-c8-pill"
                  style={{
                    display: "inline-flex",
                    alignItems: "center",
                    gap: "5px",
                    padding: "3px 10px",
                    borderRadius: "999px",
                    fontSize: "12px",
                    fontWeight: 600,
                    background: c8Report.passed ? "#E8F8EE" : "#FEF2F2",
                    color: c8Report.passed ? "#15803D" : "#D70015",
                  }}
                >
                  {c8Report.passed ? <CheckCircleIcon size={13} /> : <AlertIcon size={13} />}
                  <span>
                    Check C8: {c8Report.verified_anchor_count}/{c8Report.required_anchor_count} Anchors Verified
                  </span>
                </span>
              )}
            </div>
            <p style={{ margin: "6px 0 0 0", fontSize: "13px", color: "#6E6E73", lineHeight: 1.48 }}>
              Tamper-locked Word/Excel/HTML letterhead vault with Stage W2 security airlock{" "}
              <GlossarySup term="OPENXML_AIRLOCK" /> and multi-page UTF-8 WeasyPrint PDF preview{" "}
              <GlossarySup term="WEASYPRINT_UTF8_PDF" /> (₹0 OCR spend).
            </p>
          </div>

          <div style={{ display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap" }}>
            <select
              aria-label="Market stationery scope"
              class="ap-select"
              value={marketScope}
              onChange={(e) => setMarketScope((e.target as HTMLSelectElement).value as MarketProfileScopeCode)}
              style={{ fontSize: "12.5px", padding: "6px 10px", background: "#FFFFFF" }}
            >
              <option value="ALL_MARKETS">All Markets (Default)</option>
              <option value="DOMESTIC_INDIA">Domestic India</option>
              <option value="EXPORT_INTERNATIONAL">Export International</option>
            </select>

            <button
              type="button"
              class="ap-btn ap-btn-ghost ap-btn-sm"
              disabled={loading}
              onClick={() => void refreshStudio(marketScope)}
              title="Refresh Stationery Studio"
            >
              <RefreshIcon size={13} />
              <span>{loading ? "Loading…" : "Refresh"}</span>
            </button>

            <button
              type="button"
              data-testid="stationery-render-preview-btn"
              class="ap-btn ap-btn-primary ap-btn-sm"
              disabled={previewBusy || loading}
              onClick={() => void handleRenderPreview()}
            >
              <span>{previewBusy ? "Rendering 30-Tag PDF…" : "Render Sample Offer & ISA-20 PDF"}</span>
            </button>
          </div>
        </div>

        {loadError && (
          <div
            role="alert"
            style={{
              marginTop: "14px",
              padding: "11px 14px",
              borderRadius: "10px",
              background: "#FEF2F2",
              border: "1px solid #FECACA",
              color: "#B91C1C",
              fontSize: "12.5px",
            }}
          >
            {loadError}
          </div>
        )}

        {uploadSuccessMsg && (
          <div
            data-testid="stationery-upload-success"
            style={{
              marginTop: "14px",
              padding: "11px 14px",
              borderRadius: "10px",
              background: "#E8F8EE",
              border: "1px solid #BBF7D0",
              color: "#166534",
              fontSize: "12.5px",
              display: "flex",
              alignItems: "center",
              gap: "8px",
            }}
          >
            <CheckCircleIcon size={15} />
            <span>{uploadSuccessMsg}</span>
          </div>
        )}

        {/* Actionable Red Rejection Card (`Stage W2` Security Airlock or `Check C8` Failure) */}
        {rejectionCard && (
          <div
            role="alert"
            data-testid="stationery-rejection-card"
            style={{
              marginTop: "14px",
              padding: "14px 16px",
              borderRadius: "12px",
              background: "#FEF2F2",
              border: "1px solid #FCA5A5",
              color: "#991B1B",
            }}
          >
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: "10px" }}>
              <div style={{ display: "flex", alignItems: "center", gap: "8px" }}>
                <AlertIcon size={16} />
                <strong style={{ fontSize: "13.5px" }}>
                  Upload Blocked ({rejectionCard.detail.error_code}) — &ldquo;{rejectionCard.filename}&rdquo;
                </strong>
              </div>
              <span
                class="ap-tabular"
                style={{
                  fontSize: "11px",
                  fontWeight: 600,
                  padding: "2px 8px",
                  borderRadius: "999px",
                  background: "#FEE2E2",
                  color: "#991B1B",
                  whiteSpace: "nowrap",
                }}
              >
                {rejectionCard.detail.saved_bytes} B stored · ₹{rejectionCard.detail.ocr_spend_rupees} OCR spent
              </span>
            </div>
            <div style={{ fontSize: "12.5px", marginTop: "6px", color: "#7F1D1D" }}>{rejectionCard.detail.message}</div>
            {(rejectionCard.detail?.reasons ?? []).length > 0 && (
              <ul style={{ margin: "8px 0 0 18px", padding: 0, fontSize: "12px", lineHeight: 1.5 }}>
                {(rejectionCard.detail?.reasons ?? []).map((r, i) => (
                  <li key={i}>{r}</li>
                ))}
              </ul>
            )}
            <div style={{ marginTop: "10px", display: "flex", gap: "8px", flexWrap: "wrap" }}>
              <button
                type="button"
                class="ap-btn ap-btn-ghost ap-btn-sm"
                style={{ background: "#FFFFFF" }}
                onClick={() => void handleDownloadStarter(rejectionCard.slotRole)}
              >
                Download Clean Starter Template
              </button>
              <button
                type="button"
                class="ap-btn ap-btn-ghost ap-btn-sm"
                onClick={() => setRejectionCard(null)}
              >
                Dismiss
              </button>
            </div>
          </div>
        )}
      </section>

      {/* Live Multi-Page Preview Sheet (`Fork F1=A`, `pypdfium2` PNG pages + direct PDF/DOCX/XLSX downloads) */}
      {(previewData || previewError) && (
        <section class="ap-card" style={{ padding: "20px 24px" }} data-testid="stationery-preview-viewer">
          <div
            style={{
              display: "flex",
              flexWrap: "wrap",
              justifyContent: "space-between",
              alignItems: "center",
              gap: "12px",
              marginBottom: "14px",
            }}
          >
            <div>
              <h2 style={{ margin: 0, fontSize: "15px", fontWeight: 600, color: "#1D1D1F" }}>
                Multi-Page Offer &amp; ISA-20 PDF Preview
              </h2>
              {previewData && (
                <div
                  class="ap-tabular"
                  style={{ display: "flex", flexWrap: "wrap", gap: "8px", marginTop: "6px", fontSize: "12px" }}
                >
                  <span style={{ padding: "2px 8px", borderRadius: "999px", background: "#EBF5FF", color: "#0071E3", fontWeight: 600 }}>
                    {previewData.page_count} Pages · {previewData.render_ms} ms
                  </span>
                  <span
                    data-testid="stationery-preview-engine"
                    style={{
                      padding: "2px 8px",
                      borderRadius: "999px",
                      background: previewData.renderer_engine === "WEASYPRINT_LINUX_NATIVE" ? "#E8F8EE" : "#FEF3C7",
                      color: previewData.renderer_engine === "WEASYPRINT_LINUX_NATIVE" ? "#15803D" : "#B45309",
                      fontWeight: 600,
                    }}
                  >
                    {previewData.renderer_engine}
                  </span>
                  <span style={{ padding: "2px 8px", borderRadius: "999px", background: "#F5F5F7", color: "#1D1D1F" }}>
                    UTF-8 Verified: {(previewData.utf8_symbols_verified ?? []).join(" ") || "Standard"}
                  </span>
                  <span
                    style={{
                      padding: "2px 8px",
                      borderRadius: "999px",
                      background: previewData.zero_truncation_verified ? "#E8F8EE" : "#FEF2F2",
                      color: previewData.zero_truncation_verified ? "#15803D" : "#D70015",
                      fontWeight: 600,
                    }}
                  >
                    {previewData.zero_truncation_verified
                      ? `Zero Truncation (${previewData.last_tag_verified ?? "All Tags"} Verified)`
                      : "Truncation Alert"}
                  </span>
                </div>
              )}
            </div>

            {previewData && (
              <div style={{ display: "flex", gap: "6px", flexWrap: "wrap" }}>
                {(["pdf", "docx", "xlsx"] as const).map((fmt) => (
                  <button
                    key={fmt}
                    type="button"
                    class="ap-btn ap-btn-ghost ap-btn-sm"
                    disabled={downloadBusyFmt !== null}
                    onClick={() => void handleDownloadPreview(fmt)}
                  >
                    {downloadBusyFmt === fmt ? "Downloading…" : `Download ${fmt.toUpperCase()}`}
                  </button>
                ))}
              </div>
            )}
          </div>

          {previewError && (
            <div style={{ padding: "10px 12px", borderRadius: "10px", background: "#FEF2F2", color: "#B91C1C", fontSize: "12.5px" }}>
              {previewError}
            </div>
          )}

          {previewData && (
            <div style={{ display: "flex", flexDirection: "column", gap: "12px" }}>
              {/* Page Switcher Bar */}
              <div style={{ display: "flex", alignItems: "center", gap: "6px", flexWrap: "wrap" }}>
                <span style={{ fontSize: "12px", color: "#6E6E73", marginRight: "4px" }}>Rendered Pages:</span>
                {(previewData.page_image_urls ?? []).map((_u, idx) => {
                  const active = idx === selectedPageIdx;
                  return (
                    <button
                      key={idx}
                      type="button"
                      data-testid={`stationery-preview-page-btn-${idx + 1}`}
                      onClick={() => setSelectedPageIdx(idx)}
                      class={`ap-btn ap-btn-sm ${active ? "ap-btn-primary" : "ap-btn-ghost"}`}
                      style={{ minWidth: "66px" }}
                    >
                      Page {idx + 1}
                    </button>
                  );
                })}
              </div>

              {/* Crisp A4 Page Surface (`img-src 'self' blob:`) */}
              <div
                style={{
                  background: "#F5F5F7",
                  borderRadius: "14px",
                  padding: "18px",
                  display: "flex",
                  justifyContent: "center",
                  alignItems: "center",
                  minHeight: "420px",
                  border: "1px solid rgba(0, 0, 0, 0.06)",
                }}
              >
                {pageImgLoading && !activePageBlobUrl ? (
                  <div
                    class="ap-skeleton"
                    data-testid="stationery-preview-skeleton"
                    aria-label={`Rasterizing page ${selectedPageIdx + 1}`}
                    style={{
                      width: "min(620px, 100%)",
                      height: "520px",
                      borderRadius: "8px",
                    }}
                  />
                ) : activePageBlobUrl ? (
                  <img
                    src={activePageBlobUrl}
                    alt={`Rendered Offer & ISA-20 Preview Page ${selectedPageIdx + 1}`}
                    data-testid="stationery-preview-page-img"
                    style={{
                      maxWidth: "min(760px, 100%)",
                      width: "auto",
                      height: "auto",
                      borderRadius: "6px",
                      boxShadow: "0 10px 28px rgba(0, 0, 0, 0.12)",
                      background: "#FFFFFF",
                      display: "block",
                    }}
                  />
                ) : (
                  <div style={{ fontSize: "13px", color: "#6E6E73" }}>Select a page to preview.</div>
                )}
              </div>
            </div>
          )}
        </section>
      )}

      {/* Check C8 Mandatory Safety-Anchor Checklist (6/6) */}
      {c8Report && (
        <section class="ap-card" style={{ padding: "20px 24px" }} data-testid="stationery-check-c8-panel">
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "8px", marginBottom: "12px" }}>
            <div style={{ display: "flex", alignItems: "center", gap: "6px" }}>
              <h2 style={{ margin: 0, fontSize: "15px", fontWeight: 600, color: "#1D1D1F" }}>
                Check C8 — Mandatory Visible Safety Anchors
              </h2>
              <GlossarySup term="CHECK_C8_SAFETY_ANCHORS" />
              <GlossarySup term="WORD_RUN_COALESCER" />
            </div>
            <span class="ap-tabular" style={{ fontSize: "12px", color: "#6E6E73" }}>
              Wall 1 Pricing In Scope: <strong>{c8Report.pricing_in_scope ? "YES" : "NO (Technical-Only v1)"}</strong>
            </span>
          </div>

          <div
            style={{
              display: "grid",
              gridTemplateColumns: "repeat(auto-fit, minmax(290px, 1fr))",
              gap: "10px",
            }}
          >
            {(c8Report.items ?? []).map((item) => {
              const ok = item.status === "PASS";
              return (
                <div
                  key={item.anchor_key}
                  style={{
                    padding: "12px 14px",
                    borderRadius: "12px",
                    background: ok ? "#FBFBFD" : "#FEF2F2",
                    border: `1px solid ${ok ? "rgba(0,0,0,0.07)" : "#FCA5A5"}`,
                  }}
                >
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "8px" }}>
                    <strong style={{ fontSize: "12.5px", color: "#1D1D1F" }}>{item.display_label}</strong>
                    <span
                      style={{
                        fontSize: "10.5px",
                        fontWeight: 700,
                        padding: "2px 7px",
                        borderRadius: "999px",
                        background: ok ? "#E8F8EE" : "#FEE2E2",
                        color: ok ? "#15803D" : "#B91C1C",
                        whiteSpace: "nowrap",
                      }}
                    >
                      {item.status}
                    </span>
                  </div>
                  <div style={{ fontSize: "11.5px", color: "#6E6E73", marginTop: "4px", lineHeight: 1.42 }}>
                    {item.description}
                  </div>
                  <div
                    style={{
                      display: "flex",
                      justifyContent: "space-between",
                      alignItems: "center",
                      marginTop: "7px",
                      fontSize: "11px",
                      color: "#424245",
                    }}
                  >
                    <code style={{ fontFamily: "var(--ap-mono)", fontSize: "10.5px" }}>{`{{SLOT:${item.anchor_key}}}`}</code>
                    <span style={{ whiteSpace: "nowrap", flexShrink: 0 }}>
                      DOCX {item.present_in_docx ? "✓" : "✕"} · HTML {item.present_in_html ? "✓" : "✕"}
                    </span>
                  </div>
                </div>
              );
            })}
          </div>
        </section>
      )}

      {/* Two-Tier Stationery Slots Grid */}
      <section class="ap-card" style={{ padding: "20px 24px" }} data-testid="stationery-slots-panel">
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "8px", marginBottom: "14px" }}>
          <div>
            <h2 style={{ margin: 0, fontSize: "15px", fontWeight: 600, color: "#1D1D1F" }}>
              Active Corporate Stationery Pack (Tier 1 ▷ Tier 2)
            </h2>
            <div style={{ fontSize: "12px", color: "#6E6E73", marginTop: "2px" }}>
              Upload sanitized corporate branding anytime, or start cleanly with built-in canonical stationery.
            </div>
          </div>
          {!effectiveCanManage && (
            <span
              style={{
                display: "inline-flex",
                alignItems: "center",
                gap: "5px",
                fontSize: "11.5px",
                fontWeight: 600,
                padding: "4px 10px",
                borderRadius: "999px",
                background: "#F5F5F7",
                color: "#6E6E73",
              }}
            >
              <LockIcon size={12} />
              <span>Catalog Steward role required to upload or rebind</span>
            </span>
          )}
        </div>

        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(320px, 1fr))", gap: "12px" }}>
          {ACTIVE_STATIONERY_SLOTS.map((meta) => {
            const activeDesc = activePack?.manifest.active_slots[meta.slotRole] ?? null;
            const isTier1 = activeDesc?.tier_kind === "TIER_1_STEWARD_UPLOADED_WORM_ASSET";
            const history = uploadedBySlot(meta.slotRole);
            const busy = uploadingSlot === meta.slotRole || bindingSlot === meta.slotRole;

            return (
              <div
                key={meta.slotRole}
                data-testid={`stationery-slot-${meta.slotRole}`}
                style={{
                  padding: "16px",
                  borderRadius: "14px",
                  background: "#FBFBFD",
                  border: "1px solid rgba(0,0,0,0.08)",
                  display: "flex",
                  flexDirection: "column",
                  gap: "10px",
                }}
              >
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: "8px" }}>
                  <div>
                    <strong style={{ fontSize: "13.5px", color: "#1D1D1F" }}>{meta.title}</strong>
                    <div style={{ fontSize: "12px", color: "#6E6E73", marginTop: "2px", lineHeight: 1.4 }}>
                      {meta.subtitle}
                    </div>
                  </div>
                  <span
                    style={{
                      fontSize: "10.5px",
                      fontWeight: 600,
                      padding: "2px 8px",
                      borderRadius: "999px",
                      whiteSpace: "nowrap",
                      background: isTier1 ? "#E8F8EE" : "#EBF5FF",
                      color: isTier1 ? "#15803D" : "#0071E3",
                    }}
                  >
                    {isTier1 ? "Tier 1 · Steward WORM" : "Tier 2 · Built-In"}
                  </span>
                </div>

                {activeDesc && (
                  <div
                    style={{
                      padding: "9px 11px",
                      borderRadius: "10px",
                      background: "#F5F5F7",
                      fontSize: "11.5px",
                      color: "#424245",
                      lineHeight: 1.45,
                    }}
                  >
                    <div>
                      <strong>Active File:</strong> {activeDesc.original_filename} ({formatByteSize(activeDesc.size_bytes)})
                    </div>
                    <div>
                      <strong>SHA-256:</strong>{" "}
                      <code style={{ fontFamily: "var(--ap-mono)", fontSize: "11px" }}>
                        {activeDesc.asset_sha256.slice(0, 16)}…
                      </code>{" "}
                      · <strong>By:</strong> {activeDesc.uploaded_by_display}
                    </div>
                  </div>
                )}

                <div style={{ display: "flex", flexWrap: "wrap", gap: "8px", alignItems: "center", marginTop: "auto" }}>
                  <input
                    ref={(el) => {
                      fileInputRefs.current[meta.slotRole] = el;
                    }}
                    type="file"
                    accept={meta.acceptExt}
                    data-testid={`stationery-file-input-${meta.slotRole}`}
                    style={{ display: "none" }}
                    onChange={(e) => {
                      const files = (e.target as HTMLInputElement).files;
                      void handleFileSelected(meta.slotRole, files && files.length > 0 ? (files[0] ?? null) : null);
                    }}
                  />

                  <button
                    type="button"
                    class="ap-btn ap-btn-primary ap-btn-sm"
                    disabled={!effectiveCanManage || busy}
                    onClick={() => fileInputRefs.current[meta.slotRole]?.click()}
                  >
                    <UploadIcon size={13} />
                    <span>{uploadingSlot === meta.slotRole ? "Scanning Airlock…" : "Upload Template"}</span>
                  </button>

                  <button
                    type="button"
                    class="ap-btn ap-btn-ghost ap-btn-sm"
                    onClick={() => void handleDownloadStarter(meta.slotRole)}
                  >
                    Download Starter
                  </button>

                  {isTier1 && effectiveCanManage && (
                    <button
                      type="button"
                      class="ap-btn ap-btn-ghost ap-btn-sm"
                      disabled={busy}
                      onClick={() => void handleBindSlot(meta.slotRole, null)}
                    >
                      Revert to Built-In
                    </button>
                  )}
                </div>

                {history.length > 0 && effectiveCanManage && (
                  <div style={{ marginTop: "2px" }}>
                    <label style={{ fontSize: "11px", color: "#6E6E73", display: "block", marginBottom: "4px" }}>
                      Uploaded WORM History ({history.length})
                    </label>
                    <select
                      aria-label={`Select WORM version for ${meta.title}`}
                      class="ap-select"
                      value={isTier1 && activeDesc ? activeDesc.template_asset_id : ""}
                      disabled={busy}
                      onChange={(e) => {
                        const val = (e.target as HTMLSelectElement).value;
                        void handleBindSlot(meta.slotRole, val === "" ? null : val);
                      }}
                      style={{ width: "100%", fontSize: "11.5px", padding: "5px 8px", background: "#FFFFFF" }}
                    >
                      <option value="">Built-In Canonical Pack (Tier 2 Default)</option>
                      {history.map((item) => (
                        <option key={item.template_asset_id} value={item.template_asset_id}>
                          {item.original_filename} ({item.asset_sha256.slice(0, 10)}…)
                        </option>
                      ))}
                    </select>
                  </div>
                )}
              </div>
            );
          })}

          {/* Parked Wall 1 Commercial BoQ Slot */}
          {(studio?.parked_slots ?? []).map((parked) => (
            <div
              key={parked.template_slot_role}
              data-testid="stationery-slot-parked-wall1"
              style={{
                padding: "16px",
                borderRadius: "14px",
                background: "#F5F5F7",
                border: "1px dashed rgba(0,0,0,0.16)",
                display: "flex",
                flexDirection: "column",
                gap: "8px",
              }}
            >
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "8px" }}>
                <strong style={{ fontSize: "13.5px", color: "#424245" }}>{parked.display_name}</strong>
                <span
                  style={{
                    display: "inline-flex",
                    alignItems: "center",
                    gap: "4px",
                    fontSize: "10.5px",
                    fontWeight: 600,
                    padding: "2px 8px",
                    borderRadius: "999px",
                    background: "#E5E5EA",
                    color: "#424245",
                    whiteSpace: "nowrap",
                  }}
                >
                  <LockIcon size={11} />
                  <span>Parked · Wall 1</span>
                </span>
              </div>
              <p style={{ margin: 0, fontSize: "12px", color: "#6E6E73", lineHeight: 1.45 }}>{parked.reason}</p>
            </div>
          ))}
        </div>
      </section>

      {/* Collapsible Audit Proof & Downstream Compiler Roadmap Drawer */}
      <details class="ap-details" data-testid="stationery-audit-proof-drawer">
        <summary>
          <span>Audit Proof, WORM Pack Digest &amp; Milestone M2 Compiler Roadmap (#09–#11)</span>
          <span class="ap-chevron" style={{ color: "#6E6E73" }}>
            <ChevronRightIcon size={14} />
          </span>
        </summary>
        <div style={{ marginTop: "14px", paddingTop: "14px", borderTop: "1px solid rgba(0,0,0,0.06)", display: "flex", flexDirection: "column", gap: "12px" }}>
          {activePack && (
            <div style={{ fontSize: "12px", color: "#424245", lineHeight: 1.6 }}>
              <div>
                <strong>Active Pack Merkle SHA-256:</strong>{" "}
                <code style={{ fontFamily: "var(--ap-mono)" }}>{activePack.pack_sha256}</code>
              </div>
              <div>
                <strong>Pack Binding ID:</strong>{" "}
                <code style={{ fontFamily: "var(--ap-mono)" }}>{activePack.pack_binding_id}</code> ·{" "}
                <strong>Cartridge Epoch Seal:</strong>{" "}
                <code style={{ fontFamily: "var(--ap-mono)" }}>
                  {activePack.cartridge_epoch_sha ?? "DRAFT_UNSEALED (seals in #09/#11)"}
                </code>
              </div>
              <div>
                <strong>WeasyPrint Runtime Probe:</strong>{" "}
                <code style={{ fontFamily: "var(--ap-mono)" }}>
                  {studio?.weasyprint_probe.native_available
                    ? `NATIVE_OK (${studio.weasyprint_probe.detail})`
                    : `LOCAL_FALLBACK (${studio?.weasyprint_probe.detail ?? "checking…"})`}
                </code>
              </div>
              <div>
                <strong>Buyer Turnaround Sheet Seam:</strong>{" "}
                <span>Openpyxl value-only cell filler with OWASP escaping &amp; buyer-formula lock</span>{" "}
                <GlossarySup term="BUYER_TURNAROUND_SEAM" />
              </div>
            </div>
          )}

          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(260px, 1fr))", gap: "10px" }}>
            <div style={{ padding: "12px 14px", borderRadius: "10px", background: "#F5F5F7" }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "4px" }}>
                <strong style={{ fontSize: "12.5px" }}>Domain Compiler &amp; Grammar AST (#09)</strong>
                <span style={{ fontSize: "11px", fontWeight: 600, color: canCurateTemplates ? "#16A34A" : "#86868B" }}>
                  {canCurateTemplates ? "Steward Ready" : "Locked"}
                </span>
              </div>
              <div style={{ fontSize: "11.5px", color: "#6E6E73" }}>
                Morphology AST compilation, house defaults &amp; Static Cartridge Linker Checks C1–C8.
              </div>
            </div>
            <div style={{ padding: "12px 14px", borderRadius: "10px", background: "#F5F5F7" }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "4px" }}>
                <strong style={{ fontSize: "12.5px" }}>Safety Approver Epoch Gate (#10–#11)</strong>
                <span style={{ fontSize: "11px", fontWeight: 600, color: canSafetyApprove ? "#16A34A" : "#86868B" }}>
                  {canSafetyApprove ? "Safety Approver Ready" : "Locked"}
                </span>
              </div>
              <div style={{ fontSize: "11.5px", color: "#6E6E73" }}>
                P-T, corrosion, flange &amp; statutory cert co-signing into sealed Epoch E0.
              </div>
            </div>
          </div>
        </div>
      </details>
    </div>
  );
}

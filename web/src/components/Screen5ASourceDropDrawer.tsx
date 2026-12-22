/**
 * `Screen 5A` Apple HIG Catalogs Shell, Compact AirDrop Uploader & Virtualized Library (`CA-04` / `CA-05` / `μ M1-UI-2`).
 *
 * Implements:
 * - Looped `readEntries()` directory drop (`0` `100`-file Chromium truncation) + `<input webkitdirectory>`
 * - 4x parallel off-main-thread `sha256.worker.ts` pool (`SubtleCrypto <= 16 MiB` + `PureTsSha256Incremental > 16 MiB`)
 * - `1`-RTT `/api/v1/supply/uploads/check-hashes` (`< 500 ms` `0`-byte duplicate skip)
 * - Bounded `k = 4` file / `6`-chunk dual-lane uploader (`H1-A <= 25 MiB` stream + `H1-B > 25..250 MiB` SAS)
 * - Virtualized `ap-list` hairline rows (`~18` mounted DOM nodes at `1,000+` files) + sparse-offset jump + folder/sort filters
 * - Instant `< 250 ms` Apple Preview Quick Look (`Part 2B`) with lazy per-page anchor & 300-DPI bitmap virtualization
 * - Zero browser Web Storage and zero raw HTML injection (`FG-15`).
 */

import { useEffect, useRef, useState } from "preact/hooks";
import {
  CURRENT_NORMALIZER_ALGO_REV,
  fetchArtifactOpticalManifest,
  fetchSupplyArtifactsInventory,
  notifySupplyBatchActivityStarted,
  postCancelSupplyBatchPending,
  postSupplyCheckHashes,
  postSupplySasCommit,
  postSupplySasInit,
  postSupplyStreamH1AUpload,
  postTriggerArtifactOpticalExtract,
  postTriggerTenantOpticalExtract,
  postUnlockArtifactPassphrase,
  putBlobSasBlocksDirect,
} from "../api/client";
import { hasActiveWorkbenchAuth } from "../auth/pkceOidcClient";
import type {
  ArtifactOpticalManifestDto,
  PersonaLensSelection,
  SupplySourceArtifactDto,
} from "../types/api";
import { ChevronRightIcon, CloseIcon, HelpIcon, RefreshIcon, UploadIcon } from "./AppleIcons";
import {
  BpsCanvasViewport,
  createSharedPageBitmapLruPool,
  type DecodedPageDrawable,
  type SharedPageBitmapLruPool,
} from "./BpsCanvasViewport";
import { GlossaryModal, GlossarySup } from "./GlossaryTerm";
import type { GlossaryFilterTab } from "./GlossaryTerm";
import { Screen5ADiscoveryTray } from "./Screen5ADiscoveryTray";
import { Screen5ATriageStudio } from "./Screen5ATriageStudio";
import {
  computeFileSha256HybridHex,
  harvestDroppedEntries,
  normalizePickedFileList,
} from "../utils/supplyFolderPreflight";
import type {
  WorkerHashRequestMessage,
  WorkerHashResponseMessage,
} from "../workers/sha256.worker";

export const MAX_CONCURRENT_FILES = 4;
export const MAX_CONCURRENT_CHUNKS = 6;
export const PREFLIGHT_MAX_CANDIDATES = 500;
const VAULT_PAGE_SIZE = 50;
const ROW_HEIGHT_PX = 62;
const VIEWPORT_HEIGHT_PX = 520;
const OVERSCAN_ROWS = 4;

type VaultSortOption = "recent" | "name_asc" | "name_desc" | "size_desc" | "pages_desc";

class AsyncSemaphore {
  private permits: number;
  private readonly waiters: Array<() => void> = [];

  public constructor(maxPermits: number) {
    this.permits = maxPermits;
  }

  public async acquire(): Promise<() => void> {
    if (this.permits > 0) {
      this.permits -= 1;
      return () => this.release();
    }
    await new Promise<void>((resolve) => {
      this.waiters.push(resolve);
    });
    return () => this.release();
  }

  private release(): void {
    const next = this.waiters.shift();
    if (next) {
      next();
    } else {
      this.permits += 1;
    }
  }
}

function formatByteSize(bytes: number): string {
  if (bytes >= 1024 * 1024) {
    return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
  }
  if (bytes >= 1024) {
    return `${(bytes / 1024).toFixed(0)} KB`;
  }
  return `${bytes} B`;
}

function formatArtifactKindPlain(cls: string): string {
  switch (cls) {
    case "CATALOG_OR_IOM_PDF":
      return "Brochure";
    case "QA_STATUTORY_CERT_PDF":
      return "Certificate";
    case "CORPORATE_OUTPUT_TEMPLATE":
      return "Template";
    case "NORMATIVE_STANDARD_SEED":
      return "Standard";
    default:
      return cls;
  }
}

function formatDoorShort(doorKind: string): string {
  if (doorKind.startsWith("D1")) return "Web Drop";
  if (doorKind.startsWith("D2")) return "Sync CLI";
  if (doorKind.startsWith("D3")) return "Watched Folder";
  return doorKind;
}

/**
 * 4x parallel off-main-thread SHA-256 worker pool (`Part 2D` 1,000+-PDF preflight speed).
 */
async function hashFilesWithWorkerPool(
  items: ReadonlyArray<{ file: File; relativePath: string }>
): Promise<Array<{ file: File; relativePath: string; sha256Hex: string }>> {
  if (items.length === 0) {
    return [];
  }

  const hw = typeof navigator !== "undefined" && navigator.hardwareConcurrency ? navigator.hardwareConcurrency : 4;
  const poolSize = Math.min(4, Math.max(1, hw), items.length);
  const workers: Worker[] = [];

  for (let i = 0; i < poolSize; i += 1) {
    try {
      workers.push(
        new Worker(new URL("../workers/sha256.worker.ts", import.meta.url), {
          type: "module",
        })
      );
    } catch {
      break;
    }
  }

  if (workers.length === 0) {
    const fallbackOut: Array<{ file: File; relativePath: string; sha256Hex: string }> = [];
    for (const entry of items) {
      const sha256Hex = await computeFileSha256HybridHex(entry.file);
      fallbackOut.push({ ...entry, sha256Hex });
    }
    return fallbackOut;
  }

  const results: Array<{ file: File; relativePath: string; sha256Hex: string }> = new Array(items.length);
  let cursor = 0;

  try {
    await Promise.all(
      workers.map(
        (worker) =>
          new Promise<void>((resolveWorker, rejectWorker) => {
            let activeIdx = -1;
            let reqId = 0;

            const dispatchNext = (): void => {
              const myIdx = cursor;
              cursor += 1;
              if (myIdx >= items.length) {
                resolveWorker();
                return;
              }
              activeIdx = myIdx;
              reqId += 1;
              const entry = items[myIdx]!;
              const payload: WorkerHashRequestMessage = { id: reqId, file: entry.file };
              worker.postMessage(payload);
            };

            worker.onmessage = (ev: MessageEvent<WorkerHashResponseMessage>) => {
              const msg = ev.data;
              if (activeIdx < 0 || msg.id !== reqId) {
                return;
              }
              if (msg.ok) {
                const entry = items[activeIdx]!;
                results[activeIdx] = { ...entry, sha256Hex: msg.sha256Hex };
                dispatchNext();
              } else {
                rejectWorker(new Error(msg.error));
              }
            };
            worker.onerror = (err) => {
              rejectWorker(new Error(err.message || "SHA-256 worker failed"));
            };
            dispatchNext();
          })
      )
    );
    return results;
  } finally {
    for (const w of workers) {
      w.terminate();
    }
  }
}

interface Screen5ASourceDropDrawerProps {
  personaLens: PersonaLensSelection;
  tenantId?: string;
  canUploadCatalog: boolean;
  canUploadStatutoryCert: boolean;
  canRatifyTriagePin?: boolean;
}

export function Screen5ASourceDropDrawer(props: Screen5ASourceDropDrawerProps) {
  const { personaLens, tenantId, canUploadCatalog, canUploadStatutoryCert, canRatifyTriagePin } = props;
  const canUploadAny = canUploadCatalog || canUploadStatutoryCert;
  const canRatifyPin = canRatifyTriagePin ?? canUploadCatalog;

  const [dragActive, setDragActive] = useState<boolean>(false);
  const [phaseLabel, setPhaseLabel] = useState<string>("");
  const [busy, setBusy] = useState<boolean>(false);
  const [lastBatchId, setLastBatchId] = useState<string | null>(null);
  const [scannedCount, setScannedCount] = useState<number>(0);
  const [ignoredNoiseCount, setIgnoredNoiseCount] = useState<number>(0);
  const [dedupSkippedCount, setDedupSkippedCount] = useState<number>(0);
  const [uploadRequiredCount, setUploadRequiredCount] = useState<number>(0);
  const [uploadedDoneCount, setUploadedDoneCount] = useState<number>(0);
  const [errorCount, setErrorCount] = useState<number>(0);
  const [hashElapsedMs, setHashElapsedMs] = useState<number | null>(null);
  const [preflightElapsedMs, setPreflightElapsedMs] = useState<number | null>(null);
  const [noticeError, setNoticeError] = useState<string | null>(null);
  const [glossaryOpen, setGlossaryOpen] = useState<boolean>(false);
  const [glossaryInitialFilter, setGlossaryInitialFilter] = useState<GlossaryFilterTab>("ALL");
  const [activeSubView, setActiveSubView] = useState<"triage" | "discovery" | "vault">("triage");

  // Sparse indexed map supporting 1,000+ rows with instant virtual jump & O(1) mounted DOM nodes
  const [vaultSlots, setVaultSlots] = useState<Record<number, SupplySourceArtifactDto>>({});
  const [vaultTotalCount, setVaultTotalCount] = useState<number>(0);
  const [vaultFilteredCount, setVaultFilteredCount] = useState<number>(0);
  const [vaultStudioReadyCount, setVaultStudioReadyCount] = useState<number>(0);
  const [vaultPendingOcrCount, setVaultPendingOcrCount] = useState<number>(0);
  const [vaultCertsCount, setVaultCertsCount] = useState<number>(0);
  const [vaultTotalBytes, setVaultTotalBytes] = useState<number>(0);
  const [vaultFolders, setVaultFolders] = useState<Array<{ folder: string; count: number }>>([]);
  const [vaultFolderFilter, setVaultFolderFilter] = useState<string>("");
  const [vaultSort, setVaultSort] = useState<VaultSortOption>("recent");
  const [inventoryLoading, setInventoryLoading] = useState<boolean>(false);
  const [lastRefreshedLabel, setLastRefreshedLabel] = useState<string | null>(null);
  const [vaultScrollTop, setVaultScrollTop] = useState<number>(0);
  const [vaultScrubberPos, setVaultScrubberPos] = useState<number>(1);

  const [studioManifest, setStudioManifest] = useState<ArtifactOpticalManifestDto | null>(null);
  const [studioBusyArtifactId, setStudioBusyArtifactId] = useState<string | null>(null);
  const [studioUpgradeToast, setStudioUpgradeToast] = useState<string | null>(null);
  const [vaultSearchQuery, setVaultSearchQuery] = useState<string>("");
  const [debouncedQuery, setDebouncedQuery] = useState<string>("");
  const [vaultClassFilter, setVaultClassFilter] = useState<
    "ALL" | "STUDIO_READY" | "PENDING_OCR" | "CERTS_STANDARDS"
  >("ALL");
  const [bulkExtractBusy, setBulkExtractBusy] = useState<boolean>(false);
  const [bulkExtractStatus, setBulkExtractStatus] = useState<string | null>(null);
  const [unlockTargetArtifact, setUnlockTargetArtifact] = useState<SupplySourceArtifactDto | null>(null);
  const [ephemeralPassphrase, setEphemeralPassphrase] = useState<string>("");

  const folderInputRef = useRef<HTMLInputElement | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const abortCtrlRef = useRef<AbortController | null>(null);
  const studioContainerRef = useRef<HTMLDivElement | null>(null);
  const sharedBitmapPoolRef = useRef<SharedPageBitmapLruPool<DecodedPageDrawable> | null>(null);
  if (!sharedBitmapPoolRef.current) {
    sharedBitmapPoolRef.current = createSharedPageBitmapLruPool(3);
  }
  const vaultScrollRef = useRef<HTMLDivElement | null>(null);
  const loadedPagesRef = useRef<Set<number>>(new Set());
  const inflightPagesRef = useRef<Set<number>>(new Set());
  const queryEpochRef = useRef<number>(0);

  useEffect(() => {
    const t = window.setTimeout(() => {
      setDebouncedQuery(vaultSearchQuery.trim());
    }, 180);
    return () => window.clearTimeout(t);
  }, [vaultSearchQuery]);

  useEffect(() => {
    if (!studioUpgradeToast) {
      return;
    }
    const t = window.setTimeout(() => setStudioUpgradeToast(null), 6_000);
    return () => window.clearTimeout(t);
  }, [studioUpgradeToast]);

  useEffect(() => {
    if (!studioManifest) {
      return;
    }
    function onKeyDown(ev: KeyboardEvent): void {
      if (ev.key === "Escape") {
        setStudioManifest(null);
      }
    }
    document.addEventListener("keydown", onKeyDown);
    return () => document.removeEventListener("keydown", onKeyDown);
  }, [studioManifest]);

  async function fetchVaultPageAt(
    pageIndex: number,
    options?: { reset?: boolean; includeFolders?: boolean }
  ): Promise<void> {
    if (!hasActiveWorkbenchAuth()) {
      return;
    }
    const reset = Boolean(options?.reset);
    if (!reset && (loadedPagesRef.current.has(pageIndex) || inflightPagesRef.current.has(pageIndex))) {
      return;
    }
    const epoch = reset ? (queryEpochRef.current += 1) : queryEpochRef.current;
    if (reset) {
      loadedPagesRef.current.clear();
      inflightPagesRef.current.clear();
      setInventoryLoading(true);
    }
    inflightPagesRef.current.add(pageIndex);
    try {
      const targetOffset = pageIndex * VAULT_PAGE_SIZE;
      const inv = await fetchSupplyArtifactsInventory(personaLens, {
        limit: VAULT_PAGE_SIZE,
        offset: targetOffset,
        q: debouncedQuery,
        statusFilter: vaultClassFilter,
        sort: vaultSort,
        folder: vaultFolderFilter || undefined,
        includeFolders: Boolean(options?.includeFolders),
      });
      if (epoch !== queryEpochRef.current) {
        return;
      }
      const totalC = inv.total_count ?? inv.artifact_count;
      const filtC = inv.filtered_count ?? inv.artifact_count;
      setVaultTotalCount(totalC);
      setVaultFilteredCount(filtC);
      setVaultStudioReadyCount(inv.studio_ready_count ?? 0);
      setVaultPendingOcrCount(inv.pending_ocr_count ?? 0);
      setVaultCertsCount(inv.certs_standards_count ?? 0);
      setVaultTotalBytes(inv.total_bytes);
      if (inv.folders) {
        setVaultFolders(inv.folders);
      }
      loadedPagesRef.current.add(pageIndex);

      setVaultSlots((prev) => {
        const next: Record<number, SupplySourceArtifactDto> = reset ? {} : { ...prev };
        inv.artifacts.forEach((art, idx) => {
          next[targetOffset + idx] = art;
        });
        return next;
      });
      if (reset) {
        setVaultScrubberPos(filtC > 0 ? 1 : 0);
        setVaultScrollTop(0);
        if (vaultScrollRef.current) {
          vaultScrollRef.current.scrollTop = 0;
        }
        setLastRefreshedLabel(new Date().toLocaleTimeString([], { hour12: false }));
      }
    } catch (err) {
      if (epoch === queryEpochRef.current) {
        setNoticeError(err instanceof Error ? err.message : String(err));
      }
    } finally {
      inflightPagesRef.current.delete(pageIndex);
      if (reset && epoch === queryEpochRef.current) {
        setInventoryLoading(false);
      }
    }
  }

  async function refreshInventory(clearBanner: boolean = false): Promise<void> {
    if (clearBanner) {
      setNoticeError(null);
    }
    await fetchVaultPageAt(0, { reset: true, includeFolders: true });
  }

  function scrubVaultToPosition(targetOneBased: number): void {
    const clamped = Math.max(1, Math.min(Math.max(1, vaultFilteredCount), Math.trunc(targetOneBased)));
    setVaultScrubberPos(clamped);
    const targetTop = (clamped - 1) * ROW_HEIGHT_PX;
    if (vaultScrollRef.current) {
      vaultScrollRef.current.scrollTop = targetTop;
    }
    setVaultScrollTop(targetTop);
    const pageIdx = Math.floor((clamped - 1) / VAULT_PAGE_SIZE);
    void fetchVaultPageAt(pageIdx);
  }

  useEffect(() => {
    if (folderInputRef.current) {
      folderInputRef.current.setAttribute("webkitdirectory", "");
      folderInputRef.current.setAttribute("directory", "");
    }
  }, []);

  useEffect(() => {
    void fetchVaultPageAt(0, { reset: true, includeFolders: true });
  }, [personaLens, debouncedQuery, vaultClassFilter, vaultSort, vaultFolderFilter]);

  async function runPreflightAndDualLaneUpload(
    accepted: Array<{ file: File; relativePath: string }>,
    initialIgnoredCount: number,
    oversizeCount: number
  ): Promise<void> {
    if (!canUploadAny) {
      setNoticeError(
        "Current Role View is read-only; switch to Catalog Steward or All Roles to upload brochures."
      );
      return;
    }
    if (accepted.length === 0) {
      setIgnoredNoiseCount(initialIgnoredCount);
      setNoticeError(
        oversizeCount > 0
          ? `Rejected ${oversizeCount} file(s) exceeding the 250 MiB ceiling.`
          : `Ignored ${initialIgnoredCount} OS/temp/unsupported file(s) (~$*, Thumbs.db, .DS_Store, 0 B).`
      );
      return;
    }

    const ctrl = new AbortController();
    abortCtrlRef.current = ctrl;

    setBusy(true);
    setNoticeError(oversizeCount > 0 ? `Skipped ${oversizeCount} file(s) > 250 MiB.` : null);
    setScannedCount(accepted.length);
    setIgnoredNoiseCount(initialIgnoredCount);
    setDedupSkippedCount(0);
    setUploadRequiredCount(0);
    setUploadedDoneCount(0);
    setErrorCount(oversizeCount);
    setPhaseLabel(`Hashing ${accepted.length} file(s) in parallel…`);

    try {
      const tHash0 = performance.now();
      const hashed = await hashFilesWithWorkerPool(accepted);
      setHashElapsedMs(Math.round(performance.now() - tHash0));

      const byRelPath = new Map<string, File>();
      for (const item of hashed) {
        byRelPath.set(item.relativePath, item.file);
      }

      setPhaseLabel(`Checking ${hashed.length} fingerprint(s) against Library…`);
      const tPf0 = performance.now();
      const createdBatchIds: string[] = [];
      let totalNoiseFromServer = 0;
      let totalDedupSkipped = 0;
      let totalUploadRequired = 0;
      const neededQueue: Array<{
        batchId: string;
        jobId: string | null;
        relativePath: string;
        clientSha256: string;
        recommendedLane: string;
      }> = [];

      for (let offset = 0; offset < hashed.length; offset += PREFLIGHT_MAX_CANDIDATES) {
        if (ctrl.signal.aborted) {
          break;
        }
        const chunkItems = hashed.slice(offset, offset + PREFLIGHT_MAX_CANDIDATES);
        // One drop is one batch: every request after the first adds its files to the batch the
        // first one created, so the activity pill and the drawer follow the whole drop.
        const pfResp = await postSupplyCheckHashes(personaLens, {
          batchLabel: `Library Drop (${hashed.length} files)`,
          candidates: chunkItems.map((h) => ({
            client_sha256: h.sha256Hex,
            byte_size: h.file.size,
            relative_path: h.relativePath,
          })),
          appendToBatchId: createdBatchIds[0] ?? null,
        });
        const plan = pfResp.plan;
        if (!createdBatchIds.includes(plan.batch_id)) {
          createdBatchIds.push(plan.batch_id);
        }
        setLastBatchId(plan.batch_id);
        totalNoiseFromServer += pfResp.ignored_os_noise_count;
        totalDedupSkipped += plan.dedup_skipped_count;
        totalUploadRequired += plan.upload_required_count;

        for (const dec of plan.decisions) {
          if (dec.disposition === "UPLOAD_REQUIRED") {
            neededQueue.push({
              batchId: plan.batch_id,
              jobId: dec.job_id,
              relativePath: dec.relative_path,
              clientSha256: dec.client_sha256,
              recommendedLane: dec.recommended_lane,
            });
          }
        }
      }

      setPreflightElapsedMs(Math.round(performance.now() - tPf0));
      setIgnoredNoiseCount(initialIgnoredCount + totalNoiseFromServer);
      setDedupSkippedCount(totalDedupSkipped);
      setUploadRequiredCount(totalUploadRequired);

      if (ctrl.signal.aborted) {
        // Cancelled while the files were still being checked: the check did not finish, so
        // this is not "complete". Release whatever the server already reserved.
        await Promise.all(
          createdBatchIds.map((bid) =>
            postCancelSupplyBatchPending(personaLens, bid).catch((cancelErr: unknown) => {
              setNoticeError(cancelErr instanceof Error ? cancelErr.message : String(cancelErr));
            })
          )
        );
        setPhaseLabel("Cancelled — the file check was stopped before it finished. Nothing was uploaded.");
        await refreshInventory();
        return;
      }

      if (neededQueue.length === 0) {
        setPhaseLabel(
          `Complete — ${totalDedupSkipped}/${hashed.length} already in Library (0 B uploaded, ₹0)`
        );
        await refreshInventory();
        return;
      }

      setPhaseLabel(`Uploading ${neededQueue.length} new file(s)…`);
      if (createdBatchIds[0]) {
        notifySupplyBatchActivityStarted(createdBatchIds[0]);
      }
      const fileSem = new AsyncSemaphore(MAX_CONCURRENT_FILES);
      const chunkSem = new AsyncSemaphore(MAX_CONCURRENT_CHUNKS);

      let doneAcc = 0;
      let errAcc = oversizeCount;

      await Promise.all(
        neededQueue.map(async (item) => {
          const fileObj = byRelPath.get(item.relativePath);
          if (!fileObj || ctrl.signal.aborted) {
            return;
          }
          const releaseFile = await fileSem.acquire();
          try {
            if (ctrl.signal.aborted) {
              return;
            }
            if (item.recommendedLane === "H1A_GATEWAY_MULTIPART") {
              await postSupplyStreamH1AUpload(personaLens, {
                batchId: item.batchId,
                jobId: item.jobId,
                clientSha256: item.clientSha256,
                relativePath: item.relativePath,
                file: fileObj,
                signal: ctrl.signal,
              });
            } else {
              const initData = await postSupplySasInit(personaLens, {
                batchId: item.batchId,
                jobId: item.jobId,
                relativePath: item.relativePath,
                declaredMimeType: fileObj.type || "application/pdf",
                declaredByteSize: fileObj.size,
                clientSha256: item.clientSha256,
              });
              await putBlobSasBlocksDirect(
                initData.sas_upload_url,
                fileObj,
                initData.block_chunk_bytes,
                {
                  acquireChunkSlot: () => chunkSem.acquire(),
                  signal: ctrl.signal,
                }
              );
              await postSupplySasCommit(personaLens, initData.upload_id);
            }
            doneAcc += 1;
            setUploadedDoneCount(doneAcc);
          } catch (uploadErr) {
            if (!ctrl.signal.aborted) {
              errAcc += 1;
              setErrorCount(errAcc);
              setNoticeError(uploadErr instanceof Error ? uploadErr.message : String(uploadErr));
            }
          } finally {
            releaseFile();
          }
        })
      );

      if (ctrl.signal.aborted) {
        await Promise.all(
          createdBatchIds.map((bid) =>
            postCancelSupplyBatchPending(personaLens, bid).catch((cancelErr: unknown) => {
              setNoticeError(cancelErr instanceof Error ? cancelErr.message : String(cancelErr));
            })
          )
        );
      }

      setPhaseLabel(
        ctrl.signal.aborted
          ? "Upload cancelled."
          : `Saved ${doneAcc} new file(s) · ${totalDedupSkipped} duplicate(s) skipped at ₹0.`
      );
      await refreshInventory();
    } catch (err) {
      setPhaseLabel("Upload halted");
      setNoticeError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
      abortCtrlRef.current = null;
    }
  }

  function handleDrop(ev: { preventDefault(): void; dataTransfer?: DataTransfer | null }): void {
    ev.preventDefault();
    setDragActive(false);
    if (busy || !ev.dataTransfer) {
      return;
    }
    const items = ev.dataTransfer.items;
    if (items && items.length > 0) {
      harvestDroppedEntries(items)
        .then((res) =>
          runPreflightAndDualLaneUpload(
            res.accepted,
            res.ignoredNoiseCount,
            res.oversizeRejected.length
          )
        )
        .catch((err: unknown) => {
          setNoticeError(err instanceof Error ? err.message : String(err));
        });
    } else if (ev.dataTransfer.files && ev.dataTransfer.files.length > 0) {
      const norm = normalizePickedFileList(ev.dataTransfer.files);
      void runPreflightAndDualLaneUpload(
        norm.accepted,
        norm.ignoredNoiseCount,
        norm.oversizeRejected.length
      );
    }
  }

  function handleInputPicked(files: FileList | null): void {
    if (!files || files.length === 0 || busy) {
      return;
    }
    const norm = normalizePickedFileList(files);
    void runPreflightAndDualLaneUpload(
      norm.accepted,
      norm.ignoredNoiseCount,
      norm.oversizeRejected.length
    );
  }

  async function handleOpenOrExtractOpticalStudio(
    art: SupplySourceArtifactDto,
    forceReExtractMode?: "RENORMALIZE_FROM_RAW_CACHE" | "UPGRADE_ENGINE_DELIBERATE"
  ): Promise<void> {
    setNoticeError(null);
    setStudioBusyArtifactId(art.artifact_id);
    try {
      const needsExtract =
        forceReExtractMode !== undefined || art.active_extractor_version === "pending-stage-w4";

      if (needsExtract) {
        if (!canUploadAny) {
          throw new Error(
            "Current Role View is read-only; switch to Catalog Steward or All Roles to run extraction."
          );
        }
        const trig = await postTriggerArtifactOpticalExtract(personaLens, art.artifact_id, {
          reextractMode: forceReExtractMode ?? "NONE_SKIP_DUPLICATE",
        });
        if (trig.optical_extraction_report && trig.optical_extraction_report.halted_jobs_count > 0) {
          setUnlockTargetArtifact(art);
          await refreshInventory();
          return;
        }
        if (trig.manifest && trig.manifest.pages.length > 0) {
          setStudioManifest(trig.manifest);
        } else {
          const fresh = await fetchArtifactOpticalManifest(personaLens, art.artifact_id, {
            focusPage: 1,
            progressive: true,
            includeAllPageAnchors: false,
          });
          setStudioManifest(fresh);
        }
        if (forceReExtractMode === "RENORMALIZE_FROM_RAW_CACHE") {
          setStudioUpgradeToast(
            `Rebuilt boxes & diagrams for ${art.original_filename} (rev ${CURRENT_NORMALIZER_ALGO_REV}) from saved OCR cache at ₹0.00.`
          );
        }
        await refreshInventory();
      } else {
        // Instant `< 250 ms` read-only Quick Look open — hydrates Page 1 SQL anchors + sidecar only!
        const man = await fetchArtifactOpticalManifest(personaLens, art.artifact_id, {
          focusPage: 1,
          progressive: true,
          includeAllPageAnchors: false,
        });
        setStudioManifest(man);
        const firstPageAlgoRev = man.pages[0]?.normalizer_algo_rev ?? CURRENT_NORMALIZER_ALGO_REV;
        if (firstPageAlgoRev < CURRENT_NORMALIZER_ALGO_REV) {
          setStudioUpgradeToast(
            `Opened ${art.original_filename} (rev ${firstPageAlgoRev}; choose "Re-Normalize Boxes (₹0)" inside the ••• menu to upgrade to rev ${CURRENT_NORMALIZER_ALGO_REV}).`
          );
        }
      }
    } catch (err) {
      setNoticeError(err instanceof Error ? err.message : String(err));
    } finally {
      setStudioBusyArtifactId(null);
    }
  }

  async function handleExtractAllPendingPdfs(): Promise<void> {
    if (!canUploadAny || bulkExtractBusy) {
      return;
    }
    setNoticeError(null);
    setBulkExtractBusy(true);
    setBulkExtractStatus("Starting 300-DPI extraction across pending PDFs…");
    try {
      // Scale fix: >25 pending PDFs route cleanly to background KEDA / async worker & wake GlobalActivityPill!
      if (vaultPendingOcrCount > 25) {
        const resp = await postTriggerTenantOpticalExtract(personaLens, {
          executionMode: "AUTO",
          waitForDrain: false,
        });
        notifySupplyBatchActivityStarted(resp.batch_id ?? resp.affected_batch_ids?.[0] ?? null);
        setBulkExtractStatus(
          `Queued ${resp.enqueued_w4_jobs_count} PDF(s) for background 300-DPI extraction (${resp.execution_mode === "KEDA_ACA_JOB" ? "Cloud Worker" : "Background Drain"}). Track live progress in the bottom-right activity pill.`
        );
        await refreshInventory();
        return;
      }

      let totalCompleted = 0;
      let totalBilledPages = 0;
      let totalCacheHits = 0;
      let totalBilledMicro = 0;

      for (let round = 1; round <= 10; round += 1) {
        const resp = await postTriggerTenantOpticalExtract(personaLens, {
          executionMode: "INSTANT_DRAIN",
          waitForDrain: true,
          maxJobsCap: 8,
        });
        const rep = resp.optical_extraction_report;
        if (!rep || rep.claimed_jobs_count === 0) {
          break;
        }
        totalCompleted += rep.completed_jobs_count;
        totalBilledPages += rep.billed_pages_count;
        totalCacheHits += rep.cache_hit_pages_count + rep.renormalized_pages_count;
        totalBilledMicro += rep.billed_micro_inr;
        setBulkExtractStatus(
          `Extracted ${totalCompleted} PDF(s) · ${totalBilledPages} billed pages · ${totalCacheHits} cached pages (₹${(
            totalBilledMicro / 1_000_000
          ).toFixed(2)})`
        );
        if (rep.budget_paused_jobs_count > 0) {
          break;
        }
      }

      setBulkExtractStatus(
        `Extraction complete: ${totalCompleted} PDF(s) ready · ${totalBilledPages} billed pages · ${totalCacheHits} cached pages (₹${(
          totalBilledMicro / 1_000_000
        ).toFixed(2)}).`
      );
      await refreshInventory();
    } catch (err) {
      setNoticeError(err instanceof Error ? err.message : String(err));
      setBulkExtractStatus(null);
    } finally {
      setBulkExtractBusy(false);
    }
  }

  async function handleUpgradeAllStaleVaultBoxes(): Promise<void> {
    if (!canUploadAny || bulkExtractBusy) {
      return;
    }
    setNoticeError(null);
    setBulkExtractBusy(true);
    setBulkExtractStatus(
      `Checking Library for brochures below rev=${CURRENT_NORMALIZER_ALGO_REV} (₹0.00 saved OCR cache)…`
    );
    try {
      let totalCompleted = 0;
      let totalRenormalizedPages = 0;
      let totalBilledMicro = 0;

      for (let round = 1; round <= 30; round += 1) {
        const resp = await postTriggerTenantOpticalExtract(personaLens, {
          executionMode: "INSTANT_DRAIN",
          reextractMode: "RENORMALIZE_FROM_RAW_CACHE",
          waitForDrain: true,
          maxJobsCap: 8,
          onlyBelowAlgoRev: CURRENT_NORMALIZER_ALGO_REV,
        });
        const rep = resp.optical_extraction_report;
        if (!rep || rep.claimed_jobs_count === 0) {
          break;
        }
        totalCompleted += rep.completed_jobs_count;
        totalRenormalizedPages += rep.renormalized_pages_count + rep.cache_hit_pages_count;
        totalBilledMicro += rep.billed_micro_inr;
        setBulkExtractStatus(
          `Upgrading to rev=${CURRENT_NORMALIZER_ALGO_REV} (Round ${round}): ${totalCompleted} PDF(s) · ${totalRenormalizedPages} page(s) rebuilt from cache (₹${(
            totalBilledMicro / 1_000_000
          ).toFixed(2)})`
        );
      }

      setBulkExtractStatus(
        totalCompleted > 0
          ? `Library at rev=${CURRENT_NORMALIZER_ALGO_REV}: rebuilt ${totalCompleted} PDF(s) (${totalRenormalizedPages} pages) from saved OCR cache at ₹${(
              totalBilledMicro / 1_000_000
            ).toFixed(2)}.`
          : `All Library brochures are already at rev=${CURRENT_NORMALIZER_ALGO_REV} (0 stale pages, ₹0.00).`
      );
      await refreshInventory();
    } catch (err) {
      setNoticeError(err instanceof Error ? err.message : String(err));
      setBulkExtractStatus(null);
    } finally {
      setBulkExtractBusy(false);
    }
  }

  async function handleSubmitEphemeralUnlock(): Promise<void> {
    if (!unlockTargetArtifact || !ephemeralPassphrase) {
      return;
    }
    const target = unlockTargetArtifact;
    const pw = ephemeralPassphrase;
    setEphemeralPassphrase("");
    setStudioBusyArtifactId(target.artifact_id);
    setNoticeError(null);
    try {
      await postUnlockArtifactPassphrase(personaLens, target.artifact_id, pw);
      setUnlockTargetArtifact(null);
      await refreshInventory();
      const man = await fetchArtifactOpticalManifest(personaLens, target.artifact_id, {
        focusPage: 1,
        progressive: true,
        includeAllPageAnchors: false,
      });
      setStudioManifest(man);
    } catch (err) {
      setNoticeError(err instanceof Error ? err.message : String(err));
    } finally {
      setStudioBusyArtifactId(null);
    }
  }

  // Virtual row window calculation (`~18` mounted rows even at `1,000+` brochures!)
  const totalVirtualHeight = vaultFilteredCount * ROW_HEIGHT_PX;
  const visibleStartIdx = Math.max(0, Math.floor(vaultScrollTop / ROW_HEIGHT_PX) - OVERSCAN_ROWS);
  const visibleEndIdx = Math.min(
    Math.max(0, vaultFilteredCount - 1),
    Math.ceil((vaultScrollTop + VIEWPORT_HEIGHT_PX) / ROW_HEIGHT_PX) + OVERSCAN_ROWS
  );
  const visibleIndices: number[] = [];
  if (vaultFilteredCount > 0) {
    for (let i = visibleStartIdx; i <= visibleEndIdx; i += 1) {
      visibleIndices.push(i);
    }
  }
  const loadedItemsList = Object.values(vaultSlots);
  const showUploadStrip = busy || scannedCount > 0 || Boolean(phaseLabel);
  const expandDropZone = vaultTotalCount === 0 || dragActive || busy;

  return (
    <div
      style={{
        display: "flex",
        flexDirection: "column",
        gap: "20px",
        fontFamily: "var(--ap-font)",
        color: "var(--ap-text)",
      }}
    >
      <GlossaryModal
        open={glossaryOpen}
        initialFilter={glossaryInitialFilter}
        onClose={() => setGlossaryOpen(false)}
      />

      {/* Unified Apple Catalogs Header + Single Segmented Control */}
      <div
        data-testid="catalogs-header-bar"
        style={{
          display: "flex",
          flexWrap: "wrap",
          gap: "14px",
          alignItems: "center",
          justifyContent: "space-between",
        }}
      >
        <div>
          <h1 style={{ margin: 0, fontSize: "22px", fontWeight: 600, letterSpacing: "-0.02em", color: "#1D1D1F" }}>
            Catalogs
          </h1>
          <p style={{ margin: "3px 0 0 0", fontSize: "13px", color: "#6E6E73" }}>
            Review, verify, and publish catalog product brochures
          </p>
        </div>

        <div class="ap-seg" role="tablist" aria-label="Catalogs views">
          {(
            [
              { id: "triage" as const, testId: "review-publish-tab", label: "Review & Publish" },
              { id: "vault" as const, testId: "library-tab", label: `Library (${vaultTotalCount})` },
              { id: "discovery" as const, testId: "watched-folders-tab", label: "Watched Folders" },
            ] as const
          ).map((tab) => {
            const active = activeSubView === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                role="tab"
                data-testid={tab.testId}
                aria-selected={active}
                onClick={() => setActiveSubView(tab.id)}
                class={`ap-seg-btn ap-tabular${active ? " active" : ""}`}
              >
                {tab.label}
              </button>
            );
          })}
        </div>
      </div>

      {/* NOTE: `{noticeError &&` MUST remain before `{activeSubView === "triage"` (`test_ca06` invariant) */}
      {noticeError && (
        <div
          role="alert"
          style={{
            padding: "11px 14px",
            borderRadius: "12px",
            background: "#FEF2F2",
            border: "1px solid rgba(215, 0, 21, 0.2)",
            color: "#D70015",
            fontSize: "13px",
            display: "flex",
            justifyContent: "space-between",
            alignItems: "flex-start",
            gap: "12px",
          }}
        >
          <div>
            <strong style={{ fontWeight: 600 }}>{noticeError}</strong>
            {/\b401\b|expired|unauthorized|bearer/i.test(noticeError) && (
              <div style={{ marginTop: "4px", fontWeight: 400, color: "#991B1B" }}>
                Your Entra sign-in session expired (~60 min TTL). Click{" "}
                <strong>Sign In Again</strong> in the session banner at the top of the screen — your unsaved form work will remain intact.
              </div>
            )}
          </div>
          <button
            type="button"
            onClick={() => setNoticeError(null)}
            aria-label="Dismiss error"
            style={{
              background: "transparent",
              border: "none",
              color: "#D70015",
              cursor: "pointer",
              display: "inline-flex",
              padding: "2px",
            }}
          >
            <CloseIcon size={14} />
          </button>
        </div>
      )}

      {activeSubView === "discovery" && (
        <Screen5ADiscoveryTray
          personaLens={personaLens}
          tenantId={tenantId}
          canUploadCatalog={canUploadCatalog}
          canUploadStatutoryCert={canUploadStatutoryCert}
          onCandidatesAdmitted={() => {
            void refreshInventory();
          }}
        />
      )}

      {activeSubView === "triage" && (
        <Screen5ATriageStudio
          personaLens={personaLens}
          canRatifyTriagePin={canRatifyPin}
          busyArtifactId={studioBusyArtifactId}
          onOpenGlossary={() => {
            setGlossaryInitialFilter("TRIAGE_AND_SLICING");
            setGlossaryOpen(true);
          }}
          onInspectArtifactInStudio={(artifactId, originalFilename) => {
            const found = loadedItemsList.find((a) => a.artifact_id === artifactId) ?? {
              artifact_id: artifactId,
              tenant_id: "",
              file_sha256: "",
              original_filename: originalFilename,
              relative_path: originalFilename,
              declared_mime_type: "application/pdf",
              byte_size: 0,
              artifact_class: "CATALOG_OR_IOM_PDF",
              pipeline_target: "STAGE_W4",
              door_kind: "D1_WEB_WORKBENCH_DROP",
              quarantine_blob_uri: null,
              sanitized_blob_uri: null,
              page_or_unit_count: null,
              active_extraction_gen: 1,
              active_extractor_version: "extracted",
              artifact_status: "ACTIVE",
              requires_safety_countersign: false,
              uploaded_by_oid: "",
              uploaded_by_display: "",
              worm_sealed_at_utc: null,
              created_at_utc: "",
              updated_at_utc: "",
            };
            void handleOpenOrExtractOpticalStudio(found);
          }}
        />
      )}

      {/* LIBRARY TAB — 6 Apple HIG Cuts + Virtualized 1,000+-File Rows */}
      {activeSubView === "vault" && (
        <>
          <input
            ref={folderInputRef}
            type="file"
            multiple
            style={{ display: "none" }}
            onChange={(e) => {
              const inp = e.target as HTMLInputElement;
              handleInputPicked(inp.files);
              inp.value = "";
            }}
          />
          <input
            ref={fileInputRef}
            type="file"
            multiple
            accept=".pdf,.docx,.xlsx,.html,.json"
            style={{ display: "none" }}
            onChange={(e) => {
              const inp = e.target as HTMLInputElement;
              handleInputPicked(inp.files);
              inp.value = "";
            }}
          />

          {/* Cut 1 & Cut 2: Compact 64 px Drop Bar when populated; Centered AirDrop Card when empty */}
          <section
            class="ap-card"
            data-testid="library-drop-bar"
            onDragOver={(ev) => {
              ev.preventDefault();
              if (!busy && canUploadAny) {
                setDragActive(true);
              }
            }}
            onDragLeave={() => setDragActive(false)}
            onDrop={handleDrop}
            style={{
              padding: expandDropZone ? "24px 22px" : "12px 18px",
              border: dragActive ? "2px dashed #0071E3" : undefined,
              background: dragActive ? "rgba(0, 113, 227, 0.05)" : "#FFFFFF",
              transition: "padding 150ms ease, background 150ms ease",
            }}
          >
            {expandDropZone ? (
              <div style={{ textAlign: "center", display: "flex", flexDirection: "column", alignItems: "center", gap: "10px" }}>
                <div
                  style={{
                    width: "40px",
                    height: "40px",
                    borderRadius: "12px",
                    background: "rgba(0, 113, 227, 0.10)",
                    color: "#0071E3",
                    display: "inline-flex",
                    alignItems: "center",
                    justifyContent: "center",
                  }}
                >
                  <UploadIcon size={18} />
                </div>
                <div style={{ fontSize: "14.5px", fontWeight: 600, color: "#1D1D1F" }}>
                  {dragActive
                    ? "Release to check duplicates & upload"
                    : busy
                      ? phaseLabel || "Uploading brochures…"
                      : "Drop a catalog folder or files here"}
                </div>
                <div style={{ fontSize: "12.5px", color: "#6E6E73" }}>
                  Instant ₹0 SHA-256 duplicate check<GlossarySup term="DUPLICATE_CHECK" /> · Smart two-lane cloud upload up to 250 MiB/file<GlossarySup term="DUAL_LANE" />
                </div>
                <div style={{ display: "flex", gap: "8px", flexWrap: "wrap", justifyContent: "center", marginTop: "4px" }}>
                  <button
                    type="button"
                    disabled={busy || !canUploadAny}
                    onClick={() => folderInputRef.current?.click()}
                    class="ap-btn ap-btn-primary ap-btn-sm"
                  >
                    Choose Folder
                  </button>
                  <button
                    type="button"
                    disabled={busy || !canUploadAny}
                    onClick={() => fileInputRef.current?.click()}
                    class="ap-btn ap-btn-ghost ap-btn-sm"
                  >
                    Choose Files
                  </button>
                  {busy && (
                    <button
                      type="button"
                      onClick={() => abortCtrlRef.current?.abort()}
                      class="ap-btn ap-btn-danger-ghost ap-btn-sm"
                    >
                      Cancel
                    </button>
                  )}
                </div>
              </div>
            ) : (
              <div
                style={{
                  display: "flex",
                  flexWrap: "wrap",
                  alignItems: "center",
                  justifyContent: "space-between",
                  gap: "12px",
                  minHeight: "38px",
                }}
              >
                <div style={{ display: "flex", alignItems: "center", gap: "10px", minWidth: 0 }}>
                  <span
                    style={{
                      width: "32px",
                      height: "32px",
                      borderRadius: "9px",
                      background: "#F5F5F7",
                      color: "#0071E3",
                      display: "inline-flex",
                      alignItems: "center",
                      justifyContent: "center",
                      flexShrink: 0,
                    }}
                  >
                    <UploadIcon size={15} />
                  </span>
                  <div style={{ minWidth: 0 }}>
                    <div style={{ fontSize: "13.5px", fontWeight: 500, color: "#1D1D1F" }}>
                      Drop folder or files · Instant ₹0 duplicate check
                      <GlossarySup term="DUPLICATE_CHECK" />
                    </div>
                  </div>
                </div>
                <div style={{ display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap" }}>
                  <button
                    type="button"
                    disabled={busy || !canUploadAny}
                    onClick={() => folderInputRef.current?.click()}
                    class="ap-btn ap-btn-primary ap-btn-sm"
                  >
                    Choose Folder
                  </button>
                  <button
                    type="button"
                    disabled={busy || !canUploadAny}
                    onClick={() => fileInputRef.current?.click()}
                    class="ap-btn ap-btn-ghost ap-btn-sm"
                  >
                    Choose Files
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setGlossaryInitialFilter("VAULT_AND_STUDIO");
                      setGlossaryOpen(true);
                    }}
                    class="ap-btn ap-btn-ghost ap-btn-sm"
                    aria-label="Open Library Glossary"
                    title="Plain-English Library & 300-DPI Glossary"
                  >
                    <HelpIcon size={14} />
                  </button>
                </div>
              </div>
            )}

            {/* Cut 1: Single calm summary strip ONLY during or right after an upload (0 px at idle!) */}
            {showUploadStrip && (
              <div
                class="ap-tabular"
                style={{
                  marginTop: "12px",
                  paddingTop: "10px",
                  borderTop: "1px solid rgba(0, 0, 0, 0.06)",
                  display: "flex",
                  flexWrap: "wrap",
                  justifyContent: "space-between",
                  alignItems: "center",
                  gap: "10px",
                  fontSize: "12px",
                  color: "#424245",
                }}
              >
                <div style={{ display: "flex", flexWrap: "wrap", gap: "12px", alignItems: "center" }}>
                  <strong style={{ color: "#1D1D1F" }}>{phaseLabel}</strong>
                  {scannedCount > 0 && <span>{scannedCount} scanned</span>}
                  {dedupSkippedCount > 0 && (
                    <span style={{ color: "#15803D", fontWeight: 500 }}>{dedupSkippedCount} skipped (₹0)</span>
                  )}
                  {uploadRequiredCount > 0 && (
                    <span style={{ color: "#0071E3", fontWeight: 500 }}>
                      {uploadedDoneCount}/{uploadRequiredCount} uploaded
                    </span>
                  )}
                  {ignoredNoiseCount > 0 && <span style={{ color: "#86868B" }}>{ignoredNoiseCount} OS noise</span>}
                  {errorCount > 0 && (
                    <span style={{ color: "#D70015", fontWeight: 600 }}>{errorCount} rejected</span>
                  )}
                </div>
                <div style={{ display: "flex", alignItems: "center", gap: "8px", color: "#86868B", fontSize: "11.5px" }}>
                  {hashElapsedMs !== null && <span>Hash {hashElapsedMs} ms</span>}
                  {preflightElapsedMs !== null && <span>· Check {preflightElapsedMs} ms</span>}
                  {lastBatchId && <span>· {lastBatchId.slice(0, 8)}</span>}
                  {!busy && (
                    <button
                      type="button"
                      aria-label="Clear upload summary"
                      onClick={() => {
                        setPhaseLabel("");
                        setScannedCount(0);
                      }}
                      style={{ background: "transparent", border: "none", color: "#86868B", cursor: "pointer", display: "inline-flex", padding: "2px" }}
                    >
                      <CloseIcon size={12} />
                    </button>
                  )}
                </div>
              </div>
            )}
          </section>

          {bulkExtractStatus && (
            <div
              style={{
                padding: "10px 14px",
                borderRadius: "12px",
                background: "rgba(0, 113, 227, 0.08)",
                border: "1px solid rgba(0, 113, 227, 0.2)",
                color: "#0071E3",
                fontSize: "12.5px",
                fontWeight: 500,
                display: "flex",
                justifyContent: "space-between",
                alignItems: "center",
                gap: "12px",
              }}
            >
              <span>{bulkExtractStatus}</span>
              <button
                type="button"
                aria-label="Dismiss status"
                onClick={() => setBulkExtractStatus(null)}
                style={{ background: "transparent", border: "none", color: "#0071E3", cursor: "pointer", display: "inline-flex" }}
              >
                <CloseIcon size={14} />
              </button>
            </div>
          )}

          {studioUpgradeToast && (
            <div
              style={{
                padding: "10px 14px",
                borderRadius: "12px",
                background: "#E8F8EE",
                color: "#15803D",
                fontSize: "12.5px",
                fontWeight: 500,
                display: "flex",
                justifyContent: "space-between",
                alignItems: "center",
                gap: "12px",
              }}
            >
              <span>{studioUpgradeToast}</span>
              <button
                type="button"
                aria-label="Dismiss upgrade toast"
                onClick={() => setStudioUpgradeToast(null)}
                style={{ background: "transparent", border: "none", color: "#15803D", cursor: "pointer", display: "inline-flex" }}
              >
                <CloseIcon size={14} />
              </button>
            </div>
          )}

          {/* Calm Apple Password-Protected PDF Unlock Card (Enter submits!) */}
          {unlockTargetArtifact && (
            <div
              class="ap-card ap-card-amber"
              style={{
                padding: "14px 16px",
                display: "flex",
                flexWrap: "wrap",
                alignItems: "center",
                justifyContent: "space-between",
                gap: "10px",
              }}
            >
              <div style={{ fontSize: "13px", color: "#1D1D1F" }}>
                <strong>Password-protected PDF:</strong>{" "}
                <code style={{ fontFamily: "var(--ap-mono)", fontSize: "12px" }}>
                  {unlockTargetArtifact.original_filename}
                </code>
                <span style={{ color: "#6E6E73", fontSize: "12px" }}> (unlocked in RAM only; never stored)</span>
              </div>
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  void handleSubmitEphemeralUnlock();
                }}
                style={{ display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap" }}
              >
                <input
                  type="password"
                  class="ap-input"
                  value={ephemeralPassphrase}
                  placeholder="Enter PDF password"
                  onInput={(e) => setEphemeralPassphrase((e.target as HTMLInputElement).value)}
                  style={{ width: "200px", background: "#FFFFFF", padding: "6px 10px" }}
                />
                <button type="submit" class="ap-btn ap-btn-primary ap-btn-sm">
                  Unlock &amp; Extract
                </button>
                <button
                  type="button"
                  class="ap-btn ap-btn-ghost ap-btn-sm"
                  onClick={() => {
                    setEphemeralPassphrase("");
                    setUnlockTargetArtifact(null);
                  }}
                >
                  Dismiss
                </button>
              </form>
            </div>
          )}

          {/* Cut 3, 4, 5, 6: Quiet Library Inventory + Virtualized 3-Zone Hairline List */}
          <section class="ap-card" style={{ padding: "18px 20px", display: "flex", flexDirection: "column", gap: "14px" }}>
            <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "space-between", alignItems: "center", gap: "12px" }}>
              <div>
                <h2
                  data-testid="vault-inventory-list"
                  class="ap-tabular"
                  style={{ margin: 0, fontSize: "15.5px", fontWeight: 600, color: "#1D1D1F" }}
                >
                  Library ({vaultTotalCount} Sources · {formatByteSize(vaultTotalBytes)})
                </h2>
                <div
                  data-testid="screen5a-preadmission-rupee-and-sla-strip"
                  style={{ fontSize: "12.5px", color: "#6E6E73", marginTop: "2px" }}
                >
                  Click <strong>Quick Look</strong>
                  <GlossarySup term="300_DPI" /> on any brochure to inspect 300-DPI pages and boxes ·{" "}
                  <span>
                    Est. Pending OCR: ₹{((vaultPendingOcrCount * 4 * 865_000) / 1_000_000).toFixed(2)} (Cached Ready:{" "}
                    <strong>₹0.00</strong> · Stop-Clock SLA: ≤ 10m delta / ≤ 60m full)
                  </span>
                </div>
              </div>

              <div style={{ display: "flex", gap: "8px", alignItems: "center", flexWrap: "wrap" }}>
                {vaultPendingOcrCount > 0 && (
                  <button
                    type="button"
                    disabled={bulkExtractBusy || !canUploadAny}
                    onClick={() => void handleExtractAllPendingPdfs()}
                    class="ap-btn ap-btn-primary ap-btn-sm"
                  >
                    {bulkExtractBusy ? "Extracting…" : `Extract Pending (${vaultPendingOcrCount})`}
                  </button>
                )}
                <button
                  type="button"
                  disabled={inventoryLoading}
                  onClick={() => void refreshInventory(true)}
                  class="ap-btn ap-btn-ghost ap-btn-sm"
                  aria-label="Refresh Library"
                  title="Refresh Library"
                  style={{ display: "inline-flex", alignItems: "center", gap: "5px" }}
                >
                  <RefreshIcon size={14} />
                  <span>{inventoryLoading ? "Refreshing…" : "Refresh"}</span>
                </button>
                {lastRefreshedLabel && !inventoryLoading && (
                  <span
                    data-testid="library-last-refreshed"
                    class="ap-tabular"
                    style={{ fontSize: "11.5px", color: "#6E6E73" }}
                  >
                    Updated {lastRefreshedLabel}
                  </span>
                )}
              </div>
            </div>

            {vaultTotalCount === 0 && !inventoryLoading ? (
              <div
                style={{
                  padding: "24px 16px",
                  borderRadius: "12px",
                  background: "#F5F5F7",
                  fontSize: "13px",
                  color: "#6E6E73",
                  textAlign: "center",
                }}
              >
                No brochures uploaded yet. Drop a folder above or sync via <strong>Platform Ops · Sync Daemons &amp; CLI Kit</strong>.
              </div>
            ) : (
              <>
                {/* Cut 5: Flat Apple Segmented Control + Folder/Sort + Right-Aligned Search */}
                <div
                  style={{
                    display: "flex",
                    flexWrap: "wrap",
                    justifyContent: "space-between",
                    alignItems: "center",
                    gap: "10px",
                  }}
                >
                  <div class="ap-seg" role="tablist" aria-label="Filter Library">
                    {(
                      [
                        { id: "ALL" as const, label: `All (${vaultTotalCount})` },
                        { id: "STUDIO_READY" as const, label: `Ready (${vaultStudioReadyCount})` },
                        { id: "PENDING_OCR" as const, label: `Needs OCR (${vaultPendingOcrCount})` },
                        { id: "CERTS_STANDARDS" as const, label: `Certs (${vaultCertsCount})` },
                      ] as const
                    ).map((tab) => {
                      const active = vaultClassFilter === tab.id;
                      return (
                        <button
                          key={tab.id}
                          type="button"
                          role="tab"
                          aria-selected={active}
                          onClick={() => setVaultClassFilter(tab.id)}
                          class={`ap-seg-btn ap-tabular${active ? " active" : ""}`}
                          style={{ fontSize: "12px", padding: "5px 10px" }}
                        >
                          {tab.label}
                        </button>
                      );
                    })}
                  </div>

                  <div style={{ display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap" }}>
                    {vaultFolders.length > 1 && (
                      <select
                        aria-label="Filter by folder"
                        class="ap-select"
                        value={vaultFolderFilter}
                        onChange={(e) => setVaultFolderFilter((e.target as HTMLSelectElement).value)}
                        style={{ fontSize: "12px", padding: "5px 9px", background: "#FFFFFF", maxWidth: "170px" }}
                      >
                        <option value="">All Folders ({vaultFolders.length})</option>
                        {vaultFolders.map((f) => (
                          <option key={f.folder} value={f.folder}>
                            {f.folder} ({f.count})
                          </option>
                        ))}
                      </select>
                    )}

                    <select
                      aria-label="Sort library"
                      class="ap-select"
                      value={vaultSort}
                      onChange={(e) => setVaultSort((e.target as HTMLSelectElement).value as VaultSortOption)}
                      style={{ fontSize: "12px", padding: "5px 9px", background: "#FFFFFF" }}
                    >
                      <option value="recent">Recent</option>
                      <option value="name_asc">Name A–Z</option>
                      <option value="name_desc">Name Z–A</option>
                      <option value="size_desc">Largest</option>
                      <option value="pages_desc">Most Pages</option>
                    </select>

                    <input
                      type="search"
                      data-search-input="true"
                      class="ap-input"
                      value={vaultSearchQuery}
                      placeholder="Search brochures… (/)"
                      onInput={(e) => setVaultSearchQuery((e.target as HTMLInputElement).value)}
                      style={{ width: "min(230px, 100%)", fontSize: "12.5px", padding: "5px 10px", background: "#FFFFFF" }}
                    />
                  </div>
                </div>

                {/* Cut 4: Virtualized 3-Zone Hairline List (`~18` Mounted Rows Even at `1,000+` Files!) */}
                <div
                  ref={vaultScrollRef}
                  data-testid="library-virtual-list"
                  onScroll={(ev) => {
                    const el = ev.currentTarget as HTMLDivElement;
                    const top = el.scrollTop;
                    setVaultScrollTop(top);
                    const approxIdx = Math.min(
                      Math.max(1, vaultFilteredCount),
                      Math.max(1, Math.floor(top / ROW_HEIGHT_PX) + 1)
                    );
                    setVaultScrubberPos(approxIdx);
                    const startPage = Math.floor(Math.max(0, top / ROW_HEIGHT_PX - OVERSCAN_ROWS) / VAULT_PAGE_SIZE);
                    const endPage = Math.floor(
                      Math.min(vaultFilteredCount - 1, (top + VIEWPORT_HEIGHT_PX) / ROW_HEIGHT_PX + OVERSCAN_ROWS) /
                        VAULT_PAGE_SIZE
                    );
                    for (let pg = startPage; pg <= endPage; pg += 1) {
                      if (pg >= 0) {
                        void fetchVaultPageAt(pg);
                      }
                    }
                  }}
                  style={{
                    maxHeight: `${VIEWPORT_HEIGHT_PX}px`,
                    overflowY: "auto",
                    overscrollBehavior: "contain",
                    borderTop: "1px solid rgba(0,0,0,0.06)",
                    margin: "0 -20px",
                  }}
                >
                  {vaultFilteredCount === 0 ? (
                    <div style={{ padding: "28px 20px", textAlign: "center", fontSize: "13px", color: "#6E6E73" }}>
                      {inventoryLoading
                        ? "Loading Library…"
                        : `No files match "${vaultSearchQuery || vaultFolderFilter || vaultClassFilter}".`}
                    </div>
                  ) : (
                    <div style={{ position: "relative", height: `${totalVirtualHeight}px`, width: "100%" }}>
                      {visibleIndices.map((idx) => {
                        const art = vaultSlots[idx];
                        const topPx = idx * ROW_HEIGHT_PX;
                        if (!art) {
                          return (
                            <div
                              key={`skel-${idx}`}
                              style={{
                                position: "absolute",
                                top: `${topPx}px`,
                                left: 0,
                                right: 0,
                                height: `${ROW_HEIGHT_PX}px`,
                                padding: "12px 20px",
                                borderBottom: "1px solid rgba(0,0,0,0.05)",
                                display: "flex",
                                alignItems: "center",
                                justifyContent: "space-between",
                                gap: "14px",
                              }}
                            >
                              <div style={{ display: "flex", flexDirection: "column", gap: "6px", flex: 1 }}>
                                <div class="ap-skeleton" style={{ height: "14px", width: "42%" }} />
                                <div class="ap-skeleton" style={{ height: "11px", width: "26%" }} />
                              </div>
                              <div class="ap-skeleton" style={{ height: "26px", width: "86px" }} />
                            </div>
                          );
                        }

                        const isPdf =
                          art.artifact_class === "CATALOG_OR_IOM_PDF" ||
                          art.artifact_class === "QA_STATUTORY_CERT_PDF";
                        const isExtracted = art.active_extractor_version !== "pending-stage-w4";
                        const rowBusy = studioBusyArtifactId === art.artifact_id;
                        const activeInStudio = studioManifest?.artifact_id === art.artifact_id;
                        const subtitleParts = [
                          formatArtifactKindPlain(art.artifact_class),
                          art.page_or_unit_count ? `${art.page_or_unit_count}p` : null,
                          formatByteSize(art.byte_size),
                        ].filter(Boolean);

                        return (
                          <div
                            key={art.artifact_id}
                            data-vault-row-idx={idx}
                            class="ap-list-row"
                            style={{
                              position: "absolute",
                              top: `${topPx}px`,
                              left: 0,
                              right: 0,
                              height: `${ROW_HEIGHT_PX}px`,
                              padding: "0 20px",
                              borderTop: "none",
                              borderBottom: "1px solid rgba(0,0,0,0.055)",
                              background: activeInStudio ? "rgba(0, 113, 227, 0.05)" : undefined,
                            }}
                          >
                            <div
                              style={{ minWidth: 0, flex: 1 }}
                              title={`${art.relative_path} · ${formatDoorShort(art.door_kind)} · SHA-256 ${art.file_sha256.slice(0, 16)}…`}
                            >
                              <div
                                style={{
                                  fontSize: "13.5px",
                                  fontWeight: 500,
                                  color: "#1D1D1F",
                                  overflow: "hidden",
                                  textOverflow: "ellipsis",
                                  whiteSpace: "nowrap",
                                }}
                              >
                                {art.original_filename}
                              </div>
                              <div
                                class="ap-tabular"
                                style={{
                                  fontSize: "12px",
                                  color: "#6E6E73",
                                  marginTop: "2px",
                                  overflow: "hidden",
                                  textOverflow: "ellipsis",
                                  whiteSpace: "nowrap",
                                }}
                              >
                                {subtitleParts.join(" · ")}
                                {art.requires_safety_countersign ? " · Safety Countersign" : ""}
                              </div>
                            </div>

                            <div style={{ display: "flex", alignItems: "center", gap: "12px", flexShrink: 0 }}>
                              <span
                                style={{
                                  display: "inline-flex",
                                  alignItems: "center",
                                  gap: "5px",
                                  fontSize: "12px",
                                  fontWeight: 500,
                                  color: !isPdf ? "#86868B" : isExtracted ? "#16A34A" : "#B45309",
                                }}
                              >
                                <span
                                  class={`ap-dot ${!isPdf ? "ap-dot-gray" : isExtracted ? "ap-dot-green" : "ap-dot-amber"}`}
                                  style={{ width: "6px", height: "6px" }}
                                />
                                {!isPdf ? "Template" : isExtracted ? "Ready" : "Needs OCR"}
                              </span>

                              {isPdf && (
                                <button
                                  type="button"
                                  disabled={rowBusy || (!isExtracted && !canUploadAny)}
                                  onClick={() => void handleOpenOrExtractOpticalStudio(art)}
                                  class={
                                    isExtracted
                                      ? "ap-btn ap-btn-ghost ap-btn-sm"
                                      : "ap-btn ap-btn-primary ap-btn-sm"
                                  }
                                >
                                  {rowBusy
                                    ? isExtracted
                                      ? "Opening…"
                                      : "Extracting…"
                                    : isExtracted
                                      ? "Quick Look"
                                      : "Extract"}
                                </button>
                              )}
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  )}
                </div>

                {/* Cut 6: Subtle Borderless Footer Scrubber (Slider Only Shown When > 50 Files!) */}
                {vaultFilteredCount > 0 && (
                  <div
                    class="ap-tabular"
                    style={{
                      display: "flex",
                      flexWrap: "wrap",
                      justifyContent: "space-between",
                      alignItems: "center",
                      gap: "12px",
                      fontSize: "12px",
                      color: "#6E6E73",
                    }}
                  >
                    <span>
                      Showing {Math.min(vaultScrubberPos, vaultFilteredCount)}–
                      {Math.min(vaultFilteredCount, visibleEndIdx + 1)} of {vaultFilteredCount} source(s)
                    </span>

                    {vaultFilteredCount > 50 && (
                      <div style={{ display: "flex", alignItems: "center", gap: "10px", flex: "1 1 220px", maxWidth: "360px" }}>
                        <span style={{ whiteSpace: "nowrap" }}>Jump</span>
                        <input
                          type="range"
                          aria-label="Scrub through Library items"
                          min={1}
                          max={vaultFilteredCount}
                          value={Math.min(vaultScrubberPos, vaultFilteredCount)}
                          onInput={(e) => {
                            const nextVal = Number((e.target as HTMLInputElement).value);
                            scrubVaultToPosition(nextVal);
                          }}
                          style={{ flex: 1, cursor: "pointer", accentColor: "#0071E3" }}
                        />
                        <span style={{ minWidth: "62px", textAlign: "right", color: "#1D1D1F", fontWeight: 500 }}>
                          {Math.min(vaultScrubberPos, vaultFilteredCount)} / {vaultFilteredCount}
                        </span>
                      </div>
                    )}
                  </div>
                )}
              </>
            )}
          </section>

          {/* ₹0 Cache Box Upgrade Tucked Inside Advanced › */}
          {vaultStudioReadyCount > 0 && canUploadAny && (
            <details class="ap-details" data-testid="library-advanced-cache-disclosure">
              <summary>
                <span>Advanced · Cache Maintenance</span>
                <span class="ap-chevron" style={{ color: "#6E6E73" }}>
                  <ChevronRightIcon size={14} />
                </span>
              </summary>
              <div
                style={{
                  marginTop: "12px",
                  paddingTop: "12px",
                  borderTop: "1px solid rgba(0,0,0,0.06)",
                  display: "flex",
                  flexDirection: "column",
                  gap: "12px",
                  fontSize: "12.5px",
                  color: "#424245",
                }}
              >
                <div style={{ display: "flex", flexWrap: "wrap", gap: "8px", alignItems: "center" }}>
                  <button
                    type="button"
                    data-testid="upgrade-stale-boxes-btn"
                    disabled={bulkExtractBusy}
                    onClick={() => void handleUpgradeAllStaleVaultBoxes()}
                    class="ap-btn ap-btn-ghost ap-btn-sm"
                    title={`Re-normalizes any brochure below rev=${CURRENT_NORMALIZER_ALGO_REV} from saved .raw.json.zst cache at ₹0`}
                  >
                    {bulkExtractBusy
                      ? `Upgrading rev=${CURRENT_NORMALIZER_ALGO_REV}…`
                      : `Sync All Boxes to rev=${CURRENT_NORMALIZER_ALGO_REV} (₹0 Cache)`}
                  </button>
                </div>
              </div>
            </details>
          )}
        </>
      )}

      {/* Apple 94vh Quick Look Slide-Over Overlay (0 double scrollbars; Esc closes) */}
      {studioManifest && (
        <div
          class="ap-sheet-backdrop"
          data-testid="quicklook-overlay-sheet"
          onClick={() => setStudioManifest(null)}
        >
          <div
            ref={studioContainerRef}
            class="ap-ql-sheet"
            onClick={(e) => e.stopPropagation()}
          >
            <BpsCanvasViewport
              key={studioManifest.artifact_id}
              manifest={studioManifest}
              personaLens={personaLens}
              sharedBitmapPool={sharedBitmapPoolRef.current}
              onCloseStudio={() => setStudioManifest(null)}
              reExtractBusy={studioBusyArtifactId === studioManifest.artifact_id}
              onTriggerReExtract={(mode) => {
                const found = loadedItemsList.find((a) => a.artifact_id === studioManifest.artifact_id) ?? {
                  artifact_id: studioManifest.artifact_id,
                  tenant_id: studioManifest.tenant_id,
                  file_sha256: studioManifest.file_sha256,
                  original_filename: studioManifest.original_filename,
                  relative_path: studioManifest.original_filename,
                  declared_mime_type: "application/pdf",
                  byte_size: 0,
                  artifact_class: "CATALOG_OR_IOM_PDF",
                  pipeline_target: "STAGE_W4",
                  door_kind: "D1_WEB_WORKBENCH_DROP",
                  quarantine_blob_uri: null,
                  sanitized_blob_uri: null,
                  page_or_unit_count: studioManifest.page_count,
                  active_extraction_gen: studioManifest.extraction_gen,
                  active_extractor_version: studioManifest.active_extractor_version,
                  artifact_status: studioManifest.artifact_status,
                  requires_safety_countersign: false,
                  uploaded_by_oid: "",
                  uploaded_by_display: "",
                  worm_sealed_at_utc: null,
                  created_at_utc: "",
                  updated_at_utc: "",
                };
                void handleOpenOrExtractOpticalStudio(found, mode);
              }}
            />
          </div>
        </div>
      )}
    </div>
  );
}

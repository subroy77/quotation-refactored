/**
 * Standalone 18-Extension Demand RFQ Folder Preflight & Dual-Lane SHA-256 Worker Helper
 * (`web/src/screens/demand/demandFolderPreflight.ts`, `<= 180` LOC — `D-06 § 4.5 C`, `P-65`, `P-70`).
 *
 * Imports ONLY verified extension-agnostic exports from untouched `supplyFolderPreflight.ts`;
 * NEVER imports Supply's `5`-ext filters or phantom `SAS_UPLOAD_CHUNK_BYTES`.
 */

import {
  DIRECT_SAS_HARD_MAX_BYTES,
  MULTIPART_FAST_LANE_MAX_BYTES,
  STREAM_HASH_CHUNK_BYTES,
  SUBTLE_FAST_MAX_BYTES,
  computeFileSha256HybridHex,
  drainAllDirectoryEntries,
} from "../../utils/supplyFolderPreflight";
import type { DirectoryReaderLike, FileSystemEntryLike, HarvestedDropResult } from "../../utils/supplyFolderPreflight";
import type { UploadLaneKind } from "../../types/demandGlassbox";
import type { WorkerHashRequestMessage, WorkerHashResponseMessage } from "../../workers/sha256.worker";

export { DIRECT_SAS_HARD_MAX_BYTES, MULTIPART_FAST_LANE_MAX_BYTES, STREAM_HASH_CHUNK_BYTES, SUBTLE_FAST_MAX_BYTES };

export const DEMAND_SAS_UPLOAD_CHUNK_BYTES = STREAM_HASH_CHUNK_BYTES; // 4 MiB Azure Put-Block chunks

const DEMAND_IGNORED_EXACT_NAMES = new Set(["thumbs.db", ".ds_store", "desktop.ini"]);
const DEMAND_IGNORED_PREFIXES = ["~$", ".~", "._"] as const;
const DEMAND_IGNORED_SUFFIXES = [".tmp", ".bak", ".lnk", ".swp", ".crdownload", ".part"] as const;

export const DEMAND_ALLOWED_EXTENSIONS: ReadonlySet<string> = new Set([
  ".pdf", ".docx", ".doc", ".xlsx", ".xls", ".csv",
  ".eml", ".msg", ".txt", ".rtf", ".html", ".htm",
  ".png", ".jpg", ".jpeg", ".tif", ".tiff", ".dxf",
]);

export function selectDemandUploadLane(byteSize: number): UploadLaneKind {
  if (byteSize <= 0 || byteSize > DIRECT_SAS_HARD_MAX_BYTES) return "NONE";
  return byteSize <= MULTIPART_FAST_LANE_MAX_BYTES ? "H1A_GATEWAY_MULTIPART" : "H1B_PRESIGNED_BLOB_SAS";
}

export function isIgnoredDemandOsOrTempFile(fileName: string, byteSize: number): boolean {
  const base = (fileName.replace(/\\/g, "/").split("/").pop() ?? "").trim().toLowerCase();
  if (!base || byteSize <= 0 || DEMAND_IGNORED_EXACT_NAMES.has(base)) return true;
  if (DEMAND_IGNORED_PREFIXES.some((p) => base.startsWith(p))) return true;
  if (DEMAND_IGNORED_SUFFIXES.some((s) => base.endsWith(s))) return true;
  const dotIdx = base.lastIndexOf(".");
  return !DEMAND_ALLOWED_EXTENSIONS.has(dotIdx >= 0 ? base.slice(dotIdx) : "");
}

export async function harvestDemandDroppedEntries(items: DataTransferItemList): Promise<HarvestedDropResult> {
  const accepted: Array<{ file: File; relativePath: string }> = [];
  const oversizeRejected: Array<{ relativePath: string; byteSize: number }> = [];
  let ignoredNoiseCount = 0;

  async function walkEntry(entry: FileSystemEntryLike, prefix: string): Promise<void> {
    if (entry.isFile && entry.file) {
      const fileFn = entry.file.bind(entry);
      const file = await new Promise<File>((resolve, reject) => fileFn(resolve, reject));
      const relPath = prefix ? `${prefix}/${file.name}` : file.name;
      if (isIgnoredDemandOsOrTempFile(file.name, file.size)) {
        ignoredNoiseCount += 1;
        return;
      }
      if (file.size > DIRECT_SAS_HARD_MAX_BYTES) {
        oversizeRejected.push({ relativePath: relPath, byteSize: file.size });
        return;
      }
      accepted.push({ file, relativePath: relPath });
    } else if (entry.isDirectory && entry.createReader) {
      const reader: DirectoryReaderLike = entry.createReader();
      const children = await drainAllDirectoryEntries(reader);
      const nextPrefix = prefix ? `${prefix}/${entry.name}` : entry.name;
      for (const child of children) {
        await walkEntry(child, nextPrefix);
      }
    }
  }

  const rootEntries: FileSystemEntryLike[] = [];
  for (const item of Array.from(items)) {
    const maybeGet = (item as DataTransferItem & { webkitGetAsEntry?: () => FileSystemEntryLike | null }).webkitGetAsEntry;
    if (typeof maybeGet === "function") {
      const entry = maybeGet.call(item);
      if (entry) rootEntries.push(entry);
    }
  }
  for (const entry of rootEntries) {
    await walkEntry(entry, "");
  }
  return { accepted, ignoredNoiseCount, oversizeRejected };
}

export function normalizeDemandPickedFileList(fileList: FileList): HarvestedDropResult {
  const accepted: Array<{ file: File; relativePath: string }> = [];
  const oversizeRejected: Array<{ relativePath: string; byteSize: number }> = [];
  let ignoredNoiseCount = 0;

  for (const file of Array.from(fileList)) {
    const wkRel = (file as File & { webkitRelativePath?: string }).webkitRelativePath ?? "";
    const relPath = wkRel.trim() ? wkRel.replace(/\\/g, "/") : file.name;
    if (isIgnoredDemandOsOrTempFile(file.name, file.size)) {
      ignoredNoiseCount += 1;
      continue;
    }
    if (file.size > DIRECT_SAS_HARD_MAX_BYTES) {
      oversizeRejected.push({ relativePath: relPath, byteSize: file.size });
      continue;
    }
    accepted.push({ file, relativePath: relPath });
  }
  return { accepted, ignoredNoiseCount, oversizeRejected };
}

export async function hashDemandFilesWithWorkerPool(
  items: ReadonlyArray<{ readonly file: File; readonly relativePath: string }>,
  workerCount: number = 4
): Promise<Array<{ readonly file: File; readonly relativePath: string; readonly sha256Hex: string }>> {
  if (items.length === 0) return [];
  if (typeof Worker !== "function") {
    const out: Array<{ file: File; relativePath: string; sha256Hex: string }> = [];
    for (const item of items) {
      out.push({ file: item.file, relativePath: item.relativePath, sha256Hex: await computeFileSha256HybridHex(item.file) });
    }
    return out;
  }
  const count = Math.max(1, Math.min(workerCount, items.length));
  const workers: Worker[] = [];
  const results: Array<{ file: File; relativePath: string; sha256Hex: string }> = new Array(items.length);
  let nextIdx = 0;

  const runWorker = async (worker: Worker): Promise<void> => {
    while (nextIdx < items.length) {
      const idx = nextIdx++;
      const item = items[idx];
      if (!item) continue;
      const sha256Hex = await new Promise<string>((resolve, reject) => {
        worker.onmessage = (ev: MessageEvent<WorkerHashResponseMessage>) => {
          if (ev.data.id !== idx) return;
          if (ev.data.ok) resolve(ev.data.sha256Hex);
          else reject(new Error(ev.data.error));
        };
        worker.onerror = (ev) => reject(new Error(ev.message || "SHA-256 worker error"));
        const req: WorkerHashRequestMessage = { id: idx, file: item.file };
        worker.postMessage(req);
      });
      results[idx] = { file: item.file, relativePath: item.relativePath, sha256Hex };
    }
  };

  try {
    for (let i = 0; i < count; i += 1) {
      workers.push(new Worker(new URL("../../workers/sha256.worker.ts", import.meta.url), { type: "module" }));
    }
    await Promise.all(workers.map(runWorker));
    return results;
  } finally {
    for (const w of workers) w.terminate();
  }
}

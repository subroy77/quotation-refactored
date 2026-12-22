/**
 * Chromium-Safe `105+`-File Directory Drain, OS-Junk Sieve & Strict-CSP Hybrid `SHA-256` Engine (`Q-S1P-17`).
 *
 * Guardrails:
 * 1. `harvestDroppedEntries`: Loops `directoryReader.readEntries()` until `batch.length === 0`, defeating
 *    Chromium's silent `100`-entry cap on `105`-PDF folder drops.
 * 2. `isIgnoredOsOrTempFile`: Filters `~$*`, `.DS_Store`, `Thumbs.db`, `desktop.ini`, `0 B`, and temp files.
 * 3. `computeFileSha256HybridHex`: Uses hardware-accelerated `crypto.subtle.digest("SHA-256")` for `<= 16 MiB`
 *    and pivots to `4 MiB` `file.slice()` chunks fed into `PureTsSha256Incremental` above `16 MiB` (`0` npm bloat,
 *    `0` WebAssembly `unsafe-eval`, `< 8 MiB` worker RAM on `250 MiB` manuals).
 */

export const SUBTLE_FAST_MAX_BYTES = 16 * 1024 * 1024;      // 16 MiB
export const MULTIPART_FAST_LANE_MAX_BYTES = 25 * 1024 * 1024; // 25 MiB
export const DIRECT_SAS_HARD_MAX_BYTES = 250 * 1024 * 1024; // 250 MiB
export const STREAM_HASH_CHUNK_BYTES = 4 * 1024 * 1024;     // 4 MiB

const IGNORED_EXACT_NAMES = new Set(["thumbs.db", ".ds_store", "desktop.ini"]);
const IGNORED_PREFIXES = ["~$", ".~", "._"];
const IGNORED_SUFFIXES = [".tmp", ".bak", ".lnk", ".swp", ".crdownload", ".part"];
const ALLOWED_EXTENSIONS = new Set([".pdf", ".docx", ".xlsx", ".html", ".json"]);

export interface HarvestedDropResult {
  accepted: Array<{ file: File; relativePath: string }>;
  ignoredNoiseCount: number;
  oversizeRejected: Array<{ relativePath: string; byteSize: number }>;
}

export interface DirectoryReaderLike {
  readEntries(
    successCallback: (entries: FileSystemEntryLike[]) => void,
    errorCallback?: (err: unknown) => void
  ): void;
}

export interface FileSystemEntryLike {
  readonly isFile: boolean;
  readonly isDirectory: boolean;
  readonly name: string;
  file?: (successCallback: (file: File) => void, errorCallback?: (err: unknown) => void) => void;
  createReader?: () => DirectoryReaderLike;
}

export function isIgnoredOsOrTempFile(fileName: string, byteSize: number): boolean {
  const base = (fileName.replace(/\\/g, "/").split("/").pop() ?? "").trim().toLowerCase();
  if (!base || byteSize <= 0) {
    return true;
  }
  if (IGNORED_EXACT_NAMES.has(base)) {
    return true;
  }
  for (const pfx of IGNORED_PREFIXES) {
    if (base.startsWith(pfx)) {
      return true;
    }
  }
  for (const sfx of IGNORED_SUFFIXES) {
    if (base.endsWith(sfx)) {
      return true;
    }
  }
  const dotIdx = base.lastIndexOf(".");
  const ext = dotIdx >= 0 ? base.slice(dotIdx) : "";
  if (!ALLOWED_EXTENSIONS.has(ext)) {
    return true;
  }
  return false;
}

export async function drainAllDirectoryEntries(reader: DirectoryReaderLike): Promise<FileSystemEntryLike[]> {
  const all: FileSystemEntryLike[] = [];
  let batch: FileSystemEntryLike[];
  do {
    batch = await new Promise<FileSystemEntryLike[]>((resolve, reject) => {
      reader.readEntries(resolve, reject);
    });
    for (const child of batch) {
      all.push(child);
    }
  } while (batch.length > 0);
  return all;
}

export async function harvestDroppedEntries(items: DataTransferItemList): Promise<HarvestedDropResult> {
  const accepted: Array<{ file: File; relativePath: string }> = [];
  const oversizeRejected: Array<{ relativePath: string; byteSize: number }> = [];
  let ignoredNoiseCount = 0;

  async function walkEntry(entry: FileSystemEntryLike, prefix: string): Promise<void> {
    if (entry.isFile && entry.file) {
      const fileFn = entry.file.bind(entry);
      const file = await new Promise<File>((resolve, reject) => {
        fileFn(resolve, reject);
      });
      const relPath = prefix ? `${prefix}/${file.name}` : file.name;
      if (isIgnoredOsOrTempFile(file.name, file.size)) {
        ignoredNoiseCount += 1;
        return;
      }
      if (file.size > DIRECT_SAS_HARD_MAX_BYTES) {
        oversizeRejected.push({ relativePath: relPath, byteSize: file.size });
        return;
      }
      accepted.push({ file, relativePath: relPath });
    } else if (entry.isDirectory && entry.createReader) {
      const reader = entry.createReader();
      const children = await drainAllDirectoryEntries(reader);
      const nextPrefix = prefix ? `${prefix}/${entry.name}` : entry.name;
      for (const child of children) {
        await walkEntry(child, nextPrefix);
      }
    }
  }

  const rootEntries: FileSystemEntryLike[] = [];
  for (const item of Array.from(items)) {
    const maybeGet = (item as DataTransferItem & { webkitGetAsEntry?: () => FileSystemEntryLike | null })
      .webkitGetAsEntry;
    if (typeof maybeGet === "function") {
      const entry = maybeGet.call(item);
      if (entry) {
        rootEntries.push(entry);
      }
    }
  }

  for (const entry of rootEntries) {
    await walkEntry(entry, "");
  }
  return { accepted, ignoredNoiseCount, oversizeRejected };
}

export function normalizePickedFileList(fileList: FileList): HarvestedDropResult {
  const accepted: Array<{ file: File; relativePath: string }> = [];
  const oversizeRejected: Array<{ relativePath: string; byteSize: number }> = [];
  let ignoredNoiseCount = 0;

  for (const file of Array.from(fileList)) {
    const wkRel = (file as File & { webkitRelativePath?: string }).webkitRelativePath ?? "";
    const relPath = wkRel.trim() ? wkRel.replace(/\\/g, "/") : file.name;
    if (isIgnoredOsOrTempFile(file.name, file.size)) {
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

const SHA256_K = new Uint32Array([
  0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5,
  0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174,
  0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
  0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967,
  0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85,
  0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
  0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3,
  0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2,
]);

/**
 * Pure RFC-6234 Incremental `SHA-256` Hasher (`0` WASM / `0` external deps; `100%` CSP `script-src 'self'` safe).
 */
export class PureTsSha256Incremental {
  private h0 = 0x6a09e667;
  private h1 = 0xbb67ae85;
  private h2 = 0x3c6ef372;
  private h3 = 0xa54ff53a;
  private h4 = 0x510e527f;
  private h5 = 0x9b05688c;
  private h6 = 0x1f83d9ab;
  private h7 = 0x5be0cd19;

  private readonly block = new Uint8Array(64);
  private readonly w = new Uint32Array(64);
  private blockLen = 0;
  private totalBytes = 0;

  private compressBlock(buf: Uint8Array, offset: number): void {
    const w = this.w;
    for (let i = 0; i < 16; i += 1) {
      const j = offset + i * 4;
      w[i] =
        (((buf[j] ?? 0) << 24) |
          ((buf[j + 1] ?? 0) << 16) |
          ((buf[j + 2] ?? 0) << 8) |
          (buf[j + 3] ?? 0)) >>>
        0;
    }
    for (let i = 16; i < 64; i += 1) {
      const w15 = w[i - 15] ?? 0;
      const w2 = w[i - 2] ?? 0;
      const s0 = (((w15 >>> 7) | (w15 << 25)) ^ ((w15 >>> 18) | (w15 << 14)) ^ (w15 >>> 3)) >>> 0;
      const s1 = (((w2 >>> 17) | (w2 << 15)) ^ ((w2 >>> 19) | (w2 << 13)) ^ (w2 >>> 10)) >>> 0;
      w[i] = ((w[i - 16] ?? 0) + s0 + (w[i - 7] ?? 0) + s1) >>> 0;
    }

    let a = this.h0;
    let b = this.h1;
    let c = this.h2;
    let d = this.h3;
    let e = this.h4;
    let f = this.h5;
    let g = this.h6;
    let h = this.h7;

    for (let i = 0; i < 64; i += 1) {
      const S1 = (((e >>> 6) | (e << 26)) ^ ((e >>> 11) | (e << 21)) ^ ((e >>> 25) | (e << 7))) >>> 0;
      const ch = ((e & f) ^ (~e & g)) >>> 0;
      const temp1 = (h + S1 + ch + (SHA256_K[i] ?? 0) + (w[i] ?? 0)) >>> 0;
      const S0 = (((a >>> 2) | (a << 30)) ^ ((a >>> 13) | (a << 19)) ^ ((a >>> 22) | (a << 10))) >>> 0;
      const maj = ((a & b) ^ (a & c) ^ (b & c)) >>> 0;
      const temp2 = (S0 + maj) >>> 0;

      h = g;
      g = f;
      f = e;
      e = (d + temp1) >>> 0;
      d = c;
      c = b;
      b = a;
      a = (temp1 + temp2) >>> 0;
    }

    this.h0 = (this.h0 + a) >>> 0;
    this.h1 = (this.h1 + b) >>> 0;
    this.h2 = (this.h2 + c) >>> 0;
    this.h3 = (this.h3 + d) >>> 0;
    this.h4 = (this.h4 + e) >>> 0;
    this.h5 = (this.h5 + f) >>> 0;
    this.h6 = (this.h6 + g) >>> 0;
    this.h7 = (this.h7 + h) >>> 0;
  }

  public update(chunk: Uint8Array): void {
    let pos = 0;
    let rem = chunk.length;
    this.totalBytes += rem;

    if (this.blockLen > 0) {
      const fill = Math.min(rem, 64 - this.blockLen);
      this.block.set(chunk.subarray(0, fill), this.blockLen);
      this.blockLen += fill;
      pos += fill;
      rem -= fill;
      if (this.blockLen === 64) {
        this.compressBlock(this.block, 0);
        this.blockLen = 0;
      }
    }

    while (rem >= 64) {
      this.compressBlock(chunk, pos);
      pos += 64;
      rem -= 64;
    }

    if (rem > 0) {
      this.block.set(chunk.subarray(pos, pos + rem), 0);
      this.blockLen = rem;
    }
  }

  public digestHex(): string {
    const bitLenHi = Math.floor((this.totalBytes * 8) / 4294967296) >>> 0;
    const bitLenLo = ((this.totalBytes * 8) >>> 0);

    this.block[this.blockLen] = 0x80;
    this.blockLen += 1;

    if (this.blockLen > 56) {
      this.block.fill(0, this.blockLen, 64);
      this.compressBlock(this.block, 0);
      this.blockLen = 0;
    }

    this.block.fill(0, this.blockLen, 56);
    const dv = new DataView(this.block.buffer);
    dv.setUint32(56, bitLenHi, false);
    dv.setUint32(60, bitLenLo, false);
    this.compressBlock(this.block, 0);

    const words = [this.h0, this.h1, this.h2, this.h3, this.h4, this.h5, this.h6, this.h7];
    return words.map((v) => (v >>> 0).toString(16).padStart(8, "0")).join("");
  }
}

export async function computeFileSha256HybridHex(file: Blob): Promise<string> {
  if (file.size <= SUBTLE_FAST_MAX_BYTES && typeof crypto !== "undefined" && crypto.subtle) {
    const buf = await file.arrayBuffer();
    const digest = await crypto.subtle.digest("SHA-256", buf);
    return Array.from(new Uint8Array(digest), (b) => b.toString(16).padStart(2, "0")).join("");
  }

  const hasher = new PureTsSha256Incremental();
  for (let offset = 0; offset < file.size; offset += STREAM_HASH_CHUNK_BYTES) {
    const sliceBuf = await file.slice(offset, offset + STREAM_HASH_CHUNK_BYTES).arrayBuffer();
    hasher.update(new Uint8Array(sliceBuf));
  }
  return hasher.digestHex();
}

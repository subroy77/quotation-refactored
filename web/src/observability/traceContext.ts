/**
 * Pure RAM-only W3C Trace Context, Ring Buffer & Cross-Tab Safety Revocation Fence
 * (`web/src/observability/traceContext.ts` — Epoch 0019).
 *
 * Strictly zero browser Web Storage (`localStorage`/`sessionStorage`), zero `api/` imports,
 * zero network calls, and zero tenant brand literals (`bw03` / `FG-15` / `hb07`).
 */

import { signal } from "@preact/signals";

export interface ClientTraceRingEntry {
  readonly w3cTraceId: string;
  readonly spanId: string;
  readonly traceparent: string;
  readonly uiActionId: string;
  readonly method: string;
  readonly sanitizedPath: string;
  readonly httpStatus: number | null;
  readonly walLsn: string | null;
  readonly durationMs: number;
  readonly recordedAtIso: string;
  readonly isError: boolean;
}

const MAX_TRACE_RING_ENTRIES = 30;
const SAFETY_FENCE_CHANNEL_NAME = "quotation-safety-fence";

const REDACTED_QUERY_PARAMS = new Set([
  "sig",
  "se",
  "sp",
  "sv",
  "sr",
  "skt",
  "ske",
  "skoid",
  "sktid",
  "sks",
  "skv",
  "token",
  "access_token",
  "id_token",
  "code",
]);

export const recentClientTracesSignal = signal<readonly ClientTraceRingEntry[]>([]);
export const lastClientTraceIdSignal = signal<string | null>(null);
export const safetyRevocationSeqSignal = signal<number>(0);

let safetyFenceChannel: BroadcastChannel | null = null;

function randomHex(byteCount: number): string {
  const buf = new Uint8Array(byteCount);
  if (typeof globalThis.crypto !== "undefined" && typeof globalThis.crypto.getRandomValues === "function") {
    globalThis.crypto.getRandomValues(buf);
  } else {
    for (let i = 0; i < buf.length; i += 1) {
      buf[i] = Math.floor(Math.random() * 256) & 0xff;
    }
  }
  let nonZero = false;
  for (let i = 0; i < buf.length; i += 1) {
    if (buf[i] !== 0) {
      nonZero = true;
      break;
    }
  }
  if (!nonZero && buf.length > 0) {
    buf[buf.length - 1] = 1;
  }
  let out = "";
  for (let i = 0; i < buf.length; i += 1) {
    out += buf[i]!.toString(16).padStart(2, "0");
  }
  return out;
}

export function mintW3cTraceparent(): {
  readonly traceparent: string;
  readonly w3cTraceId: string;
  readonly spanId: string;
} {
  const w3cTraceId = randomHex(16);
  const spanId = randomHex(8);
  return {
    traceparent: `00-${w3cTraceId}-${spanId}-01`,
    w3cTraceId,
    spanId,
  };
}

export function deriveUiActionId(method: string, path: string, explicitActionId?: string): string {
  if (explicitActionId && explicitActionId.trim().length > 0) {
    return explicitActionId.trim().slice(0, 96);
  }
  const cleanPath = sanitizeUrlForTrace(path).split("?")[0] ?? path;
  const segments = cleanPath
    .split("/")
    .filter(Boolean)
    .map((seg) =>
      /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(seg) ||
      /^[0-9a-f]{32,64}$/i.test(seg)
        ? ":id"
        : seg
    );
  return `${method.toUpperCase()}:${segments.slice(-3).join("/")}`.slice(0, 96);
}

export function sanitizeUrlForTrace(rawUrl: string): string {
  const trimmed = rawUrl.trim();
  if (!trimmed) {
    return "/";
  }
  try {
    const base =
      typeof globalThis.location !== "undefined" && globalThis.location.origin
        ? globalThis.location.origin
        : "https://workbench.local";
    const parsed = new URL(trimmed, base);
    const cleanedParams = new URLSearchParams();
    parsed.searchParams.forEach((value, key) => {
      if (REDACTED_QUERY_PARAMS.has(key.toLowerCase())) {
        cleanedParams.set(key, "REDACTED");
      } else {
        cleanedParams.set(key, value);
      }
    });
    const qs = cleanedParams.toString();
    const isAbsolute = /^https?:\/\//i.test(trimmed);
    const prefix = isAbsolute ? `${parsed.origin}${parsed.pathname}` : parsed.pathname;
    return qs ? `${prefix}?${qs}` : prefix;
  } catch {
    const qIdx = trimmed.indexOf("?");
    return qIdx >= 0 ? `${trimmed.slice(0, qIdx)}?REDACTED` : trimmed;
  }
}

export function recordClientTraceEntry(entry: ClientTraceRingEntry): void {
  const prev = recentClientTracesSignal.value;
  const next = [entry, ...prev].slice(0, MAX_TRACE_RING_ENTRIES);
  recentClientTracesSignal.value = next;
  lastClientTraceIdSignal.value = entry.w3cTraceId;
}

export function getRecentClientTraceEntries(): readonly ClientTraceRingEntry[] {
  return recentClientTracesSignal.value;
}

export function clearClientTraceRingBuffer(): void {
  recentClientTracesSignal.value = [];
  lastClientTraceIdSignal.value = null;
}

function ensureSafetyFenceChannel(): BroadcastChannel | null {
  if (typeof globalThis.BroadcastChannel === "undefined") {
    return null;
  }
  if (!safetyFenceChannel) {
    safetyFenceChannel = new globalThis.BroadcastChannel(SAFETY_FENCE_CHANNEL_NAME);
    safetyFenceChannel.onmessage = (ev: MessageEvent) => {
      const payload = ev.data as { readonly type?: string; readonly seq?: number } | null;
      if (
        payload &&
        payload.type === "SAFETY_REVOCATION_FENCE" &&
        typeof payload.seq === "number" &&
        payload.seq > safetyRevocationSeqSignal.value
      ) {
        safetyRevocationSeqSignal.value = payload.seq;
      }
    };
  }
  return safetyFenceChannel;
}

export function broadcastSafetyRevocationSeq(seq: number): void {
  const safeSeq = Math.max(0, Math.trunc(seq));
  if (safeSeq > safetyRevocationSeqSignal.value) {
    safetyRevocationSeqSignal.value = safeSeq;
  }
  const ch = ensureSafetyFenceChannel();
  if (ch) {
    ch.postMessage({ type: "SAFETY_REVOCATION_FENCE", seq: safeSeq });
  }
}

export function subscribeSafetyRevocationFence(
  onRevocationBump: (seq: number) => void
): () => void {
  const ch = ensureSafetyFenceChannel();
  if (!ch) {
    return () => {};
  }
  const listener = (ev: MessageEvent): void => {
    const payload = ev.data as { readonly type?: string; readonly seq?: number } | null;
    if (payload && payload.type === "SAFETY_REVOCATION_FENCE" && typeof payload.seq === "number") {
      onRevocationBump(payload.seq);
    }
  };
  ch.addEventListener("message", listener);
  return () => {
    ch.removeEventListener("message", listener);
  };
}

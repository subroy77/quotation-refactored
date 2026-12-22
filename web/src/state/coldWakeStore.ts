/**
 * Typed `@preact/signals` Cold-Wake, Epoch-Refresh & UI Diagnostic Telemetry Store
 * (`web/src/state/coldWakeStore.ts` — `AP-16` / `FG-15`).
 *
 * Replaces ambient DOM `window.dispatchEvent` globals and silent `.catch()` drops with
 * deterministic, reactive Preact signals in module-scoped RAM (zero browser disk storage).
 */

import { signal } from "@preact/signals";

export interface UiDiagnosticNotice {
  scope: string;
  message: string;
  timestampMs: number;
}

export interface SessionExpiredNotice {
  readonly expired: boolean;
  readonly reason: string;
  readonly expiredAtMs: number;
}

export const coldWakeActiveSignal = signal<boolean>(false);
export const sessionExpiredSignal = signal<SessionExpiredNotice | null>(null);
export const epochSyncTickSignal = signal<{ seq: number; epochCode: string | null }>({
  seq: 0,
  epochCode: null,
});
export const supplyBatchStartedTickSignal = signal<{ seq: number; batchId: string | null }>({
  seq: 0,
  batchId: null,
});
export const uiDiagnosticNoticeSignal = signal<UiDiagnosticNotice | null>(null);

let activeSlowGetCount = 0;
let serverConfirmedAwake = false;

export function isServerConfirmedAwake(): boolean {
  return serverConfirmedAwake;
}

export function markServerConfirmedAwake(): void {
  serverConfirmedAwake = true;
}

export function markServerPotentiallyAsleep(): void {
  serverConfirmedAwake = false;
}

export function beginSlowColdWakeGet(): () => void {
  let released = false;
  activeSlowGetCount += 1;
  coldWakeActiveSignal.value = true;

  return () => {
    if (released) {
      return;
    }
    released = true;
    activeSlowGetCount = Math.max(0, activeSlowGetCount - 1);
    if (activeSlowGetCount === 0) {
      coldWakeActiveSignal.value = false;
    }
  };
}

export function publishEpochUpdated(epochCode?: string | null): void {
  epochSyncTickSignal.value = {
    seq: epochSyncTickSignal.value.seq + 1,
    epochCode: epochCode ?? null,
  };
}

export function publishSupplyBatchStarted(batchId?: string | null): void {
  supplyBatchStartedTickSignal.value = {
    seq: supplyBatchStartedTickSignal.value.seq + 1,
    batchId: batchId ?? null,
  };
}

export function formatErrorDetail(err: unknown, fallback = "Unexpected workbench error"): string {
  if (err instanceof Error && err.message) {
    return err.message;
  }
  const text = String(err ?? "").trim();
  return text || fallback;
}

export function reportUiDiagnosticError(
  scope: string,
  err: unknown,
  options?: { quietConsoleOnly?: boolean }
): string {
  const message = formatErrorDetail(err);
  if (typeof console !== "undefined" && typeof console.warn === "function") {
    console.warn(`[QuotationWorkbench:${scope}] ${message}`);
  }
  if (!options?.quietConsoleOnly) {
    uiDiagnosticNoticeSignal.value = {
      scope,
      message,
      timestampMs: Date.now(),
    };
  }
  return message;
}

export function tripSessionExpiredNotice(reason = "Your sign-in session expired."): void {
  if (sessionExpiredSignal.value?.expired) {
    return;
  }
  sessionExpiredSignal.value = {
    expired: true,
    reason,
    expiredAtMs: Date.now(),
  };
}

export function clearSessionExpiredNotice(): void {
  sessionExpiredSignal.value = null;
}
